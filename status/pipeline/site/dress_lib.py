"""Common parts of the dressing scripts (dress*.py): sizes of the models, ground, forbidden areas, writing of the instance lists.  Frame B, metres, z absolute (plaza = 0)."""
import json, math, os, struct, sys, zlib
from functools import lru_cache
from pathlib import Path

import numpy as np
from shapely import STRtree, points
from shapely.geometry import LineString, Point, Polygon

HERE = Path(__file__).resolve().parent; sys.path.insert(0, str(HERE))
import ground_model as GM

ROOT = HERE.parents[1]; OUT = Path(os.environ.get("DRESS_OUT") or ROOT)                                             # DRESS_OUT = a draft folder like status/ (STATUS_OVERLAY of tools/serve.mjs): results go there, its files are read first
find = lambda p: OUT / p if (OUT / p).exists() else ROOT / p; SITE = ROOT / "data/site"; CENTRE = (35.0, 14.0)                                       # same centre as the far view
load = lambda p: json.loads(find(p).read_text()); opt = lambda p, d=None: load(p) if find(p).exists() else d
O = load("data/site/objects.json"); G = load("data/site/ground.json"); NEAR = opt("data/site/far.json", {}).get("tree_near", 160); ZONE = G["zone"]
dist = lambda x, y: math.hypot(x - CENTRE[0], y - CENTRE[1])
in_zone = lambda x, y, m=0.0: ZONE[0] + m < x < ZONE[1] - m and ZONE[2] + m < y < ZONE[3] - m
wrap = lambda d: (d + 180) % 360 - 180


def rng(x, y, salt=0): return np.random.default_rng(zlib.crc32(f"{round(x, 1)},{round(y, 1)},{salt}".encode()))      # the same object always gets the same numbers, whatever else changes


# ---- models ------------------------------------------------------------------------------------------------------------------------------------------------
def _glb_json(p): b = Path(p).read_bytes()[:20]; n = struct.unpack("<I", b[12:16])[0]; return json.loads(Path(p).read_bytes()[20:20 + n])


@lru_cache(None)
def box_of(path):
    """bounding box of LOD0 in the frame of the asset (z up, front +y): [[x0, y0, z0], [x1, y1, z1]] or None if the file does not exist"""
    f = find(path)
    if not f.exists(): return None
    j = _glb_json(f); N = j["nodes"]; lo, hi = np.full(3, 9e9), np.full(3, -9e9)
    def mat(n):
        if "matrix" in n: return np.array(n["matrix"], float).reshape(4, 4).T
        M = np.eye(4); q = n.get("rotation", [0, 0, 0, 1]); x, y, z, w = q; R = np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)], [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)], [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]])
        M[:3, :3] = R * np.array(n.get("scale", [1, 1, 1])); M[:3, 3] = n.get("translation", [0, 0, 0]); return M
    lods = any(n.get("name") == "LOD0" for n in N)
    def walk(i, M, on):
        n = N[i]; name = n.get("name", ""); on = on or name == "LOD0" or not lods
        if name.startswith("LOD") and name != "LOD0": return
        M = M @ mat(n)
        if on and "mesh" in n:
            for p in j["meshes"][n["mesh"]]["primitives"]:
                a = j["accessors"][p["attributes"]["POSITION"]]; s = 1.0
                if a.get("normalized"): s = {5120: 127., 5121: 255., 5122: 32767., 5123: 65535.}[a["componentType"]]
                c = np.array([[(a["min"], a["max"])[k >> d & 1][d] / s for d in range(3)] + [1] for k in range(8)]) @ M.T; lo[:] = np.minimum(lo, c[:, :3].min(0)); hi[:] = np.maximum(hi, c[:, :3].max(0))
        for c in n.get("children", []): walk(c, M, on)
    for r in j["scenes"][j.get("scene", 0)]["nodes"]: walk(r, np.eye(4), False)
    return [[round(float(lo[0]), 3), round(float(-hi[2]), 3), round(float(lo[1]), 3)], [round(float(hi[0]), 3), round(float(-lo[2]), 3), round(float(hi[1]), 3)]]      # glTF y up -> z up


def exists(path): return find(path).exists()


# ---- ground and forbidden areas ------------------------------------------------------------------------------------------------------------------------------
top_z = lambda x, y: float(GM.drawn_z(x, y)); street_z = lambda x, y: float(GM.street_z(x, y)); surface_at = GM.surface_at
SURF = [(s, Polygon(s["poly"], s["holes"])) for s in G["surfaces"]]
ROADS = [(s["id"], p) for s, p in SURF if s["group"] == "road" and s["id"] not in ("ss_bays", "amb_drive", "road_ne_apron")]
OURS = Polygon(G["plots"]["status"]) if isinstance(G["plots"]["status"][0], list) else Polygon(G["plots"]["status"]["poly"])                                              # our own plot: dressed by the plaza team
HOUSES = [(b["id"], Polygon(b["poly"]).buffer(0)) for b in O["buildings"]] + [("status", p) for s, p in SURF if s["id"] == "under_building"]
PATHS = {k["id"]: LineString([q[:2] for q in k["path"]]) for k in O["traffic_paths"]}
FENCE = [(f["id"], LineString([q[:2] for q in f["path"]])) for f in O["fences"] + O["walls"] if len(f["path"]) > 1]


class Area:
    """fast test against many shapes"""
    def __init__(self, items): self.id = [i for i, _ in items]; self.g = [g for _, g in items]; self.t = STRtree(self.g)
    def hit(self, shape, d=0.0):
        """id of the first shape nearer than d (0 = overlapping), else None"""
        for k in (self.t.query(shape, predicate="dwithin", distance=d) if d else self.t.query(shape, predicate="intersects")):
            return self.id[k]
        return None
    def dist(self, shape): k = self.t.nearest(shape); return (float(self.g[k].distance(shape)), self.id[k])


ROAD, HOUSE, FENCES = Area(ROADS), Area(HOUSES), Area(FENCE); LANE = Area([(k, l) for k, l in PATHS.items()])
kerbless = lambda x, y: ROAD.hit(Point(x, y)) or (None if in_zone(x, y) else LANE.hit(Point(x, y), 2.6))                                                                  # id of the carriageway that covers the point


def rect(x, y, rot, w, l, grow=0.0):
    """outline of a thing w wide (x) and l long (y), turned by rot"""
    c, s = math.cos(math.radians(rot)), math.sin(math.radians(rot)); a, b = w / 2 + grow, l / 2 + grow
    return Polygon([(x + u * c - v * s, y + u * s + v * c) for u, v in ((-a, -b), (a, -b), (a, b), (-a, b))])


LENS = [(s["eye"], s["look"], 14 if k == "sw_facade" else 2.4) for k, s in opt("data/shots.json", {}).items() if k in ("sw_facade", "dusk_corner", "entrance", "cafe")]


def before_lens(x, y):
    """no plants right in front of the architect's cameras; the one of sw_facade lies below the slope behind the pavement, whose plants would hang in the sky there"""
    for e, l, reach in LENS:
        dx, dy = x - e[0], y - e[1]; h = math.atan2(l[1] - e[1], l[0] - e[0]); f, r = dx * math.cos(h) + dy * math.sin(h), dx * math.sin(h) - dy * math.cos(h)
        if math.hypot(dx, dy) < reach and f > -.5 and abs(r) < 1.25 * f + .8: return True
    return False


@lru_cache(None)
def cloud(path, n=2600):
    """points spread evenly over the leaves and the trunk of a plant (LOD1, else LOD0) in the frame of the asset, and the area that each of them stands for"""
    b = find(path).read_bytes(); k = struct.unpack("<I", b[12:16])[0]; j = json.loads(b[20:20 + k]); N = j["nodes"]; T = []
    def arr(i): a = j["accessors"][i]; v = j["bufferViews"][a["bufferView"]]; w = {"SCALAR": 1, "VEC3": 3}[a["type"]]; d = np.dtype({5121: "u1", 5123: "<u2", 5125: "<u4", 5126: "<f4"}[a["componentType"]]); return np.ndarray((a["count"], w), d, b, 28 + k + v.get("byteOffset", 0) + a.get("byteOffset", 0), (v.get("byteStride") or d.itemsize * w, d.itemsize)).astype(float)
    def walk(i, on, lod):
        q = N[i]; on = on or q.get("name", "").endswith(lod)
        if on and "mesh" in q:
            for p in j["meshes"][q["mesh"]]["primitives"]: P = arr(p["attributes"]["POSITION"]) * q.get("scale", 1) + q.get("translation", 0); T.append(P[arr(p["indices"]).astype(int).ravel() if "indices" in p else np.arange(len(P))].reshape(-1, 3, 3))
        for c in q.get("children", []): walk(c, on, lod)
    for lod in ("LOD1", "LOD0", ""):
        for r in j["scenes"][j.get("scene", 0)]["nodes"]: T or walk(r, False, lod)
    T = np.concatenate(T); a = np.linalg.norm(np.cross(T[:, 1] - T[:, 0], T[:, 2] - T[:, 0]), axis=1) / 2; g = np.random.default_rng(1); t = T[g.choice(len(T), n, p=a / a.sum())]; u, v = g.random((2, n, 1)); u, v = np.where(u + v > 1, 1 - u, u), np.where(u + v > 1, 1 - v, v); P = t[:, 0] + u * (t[:, 1] - t[:, 0]) + v * (t[:, 2] - t[:, 0])
    return np.stack([P[:, 0], -P[:, 2], P[:, 1]], 1), float(a.sum()) / n


VIEWS = {}                                                                                                   # fixed views outside: eye, axes and half size of the picture (at least 16 : 9 wide)
for _k, _s in opt("data/shots.json", {}).items():
    if _k == "_doc" or _s["eye"][2] > 40 or HOUSE.hit(Point(_s["eye"][:2])) == "status": continue
    _e, _d, _t = np.array(_s["eye"], float), np.subtract(_s["look"], _s["eye"]).astype(float), math.tan(math.radians(_s["fov"]) / 2); _d /= np.linalg.norm(_d); _r = np.cross(_d, (0, 0, 1)); _r /= np.linalg.norm(_r); _w, _h = _s.get("size", (16, 9)); _g = top_z(*_e[:2])
    if _e[2] < _g + .6: _e[2] = _g + 1.5                                                                      # raised like in the application (world.footing in src/nav/world.js)
    VIEWS[_k] = dict(e=_e, d=_d, r=_r, u=np.cross(_r, _d), t=(_t * max(_w / _h, 16 / 9), _t), pp=_s.get("pp", (.5, .5)))


def picture(path, x, y, z, rot, s, v, reach=8.0, size=(80, 45)):
    """how near the leaves of a plant come to the eye of a view, and the cells of the picture that those nearer than `reach` cover"""
    P, a = cloud(path); c, q = math.cos(math.radians(rot)), math.sin(math.radians(rot)); W = np.stack([x + s * (P[:, 0] * c - P[:, 1] * q), y + s * (P[:, 0] * q + P[:, 1] * c), z + s * P[:, 2]], 1) - v["e"]; D = np.linalg.norm(W, axis=1); m = np.zeros(size, bool); f = W @ v["d"]; k = (D < reach) & (f > .05); W, f = W[k], f[k]
    at = [(p + o * (W @ ax) / f / (2 * t)) * n for p, o, ax, t, n in zip(v["pp"], (1, -1), (v["r"], v["u"]), v["t"], size)]; r = math.sqrt(a) * s * .5 / f / (2 * v["t"][1]) * size[1]
    for i, j, h in zip(*at, r):
        (i0, i1), (j0, j1) = ((max(0, math.floor(p - h + .5)), min(n, max(math.floor(p + h + .5), math.floor(p - h + .5) + 1))) for p, n in ((i, size[0]), (j, size[1])))
        if i0 < i1 and j0 < j1: m[i0:i1, j0:j1] = True
    return float(D.min()), m


def in_view(path, x, y, z, rot=0, s=1):
    """name of the fixed view in whose way this plant would stand: a leaf nearer than 1.5 m to the eye, or more than 5 % of the picture covered within the first 8 m; else None"""
    b = box_of(path); r = 0 if b is None else s * max(math.hypot(u, w) for u in (b[0][0], b[1][0]) for w in (b[0][1], b[1][1]))
    for k, v in VIEWS.items():
        if b and math.hypot(x - v["e"][0], y - v["e"][1]) < 8 + r:
            d, m = picture(path, x, y, z, rot, s, v)
            if d < 1.5 or m.mean() > .05: return k
    return None


def free_spot(x, y, ok, reach=3.0, step=.25):
    """nearest point at which ok(x, y) holds, None if there is none within reach"""
    if ok(x, y): return x, y
    for r in np.arange(step, reach + 1e-6, step):
        n = max(8, int(2 * math.pi * r / step)); a0 = (x * 7 + y * 3) % 1
        for k in range(n):
            a = 2 * math.pi * (k + a0) / n; q = x + r * math.cos(a), y + r * math.sin(a)
            if ok(*q): return q
    return None


# ---- output --------------------------------------------------------------------------------------------------------------------------------------------------
def item(id, x, y, z, rot=0, s=1, v=0, **k):
    o = {"id": id, "p": [round(float(x), 2), round(float(y), 2)], "z": round(float(z), 3), "rot": round(float(rot) % 360, 1)}
    if abs(s - 1) > 1e-3: o["s"] = round(float(s), 3)
    if v: o["v"] = int(v)
    o.update(k); return o


def write(path, head, items, key="items"):
    f = OUT / path; f.parent.mkdir(parents=True, exist_ok=True); body = ",\n".join(json.dumps(i, separators=(",", ":"), ensure_ascii=False) for i in items)
    t = json.dumps(head, separators=(",", ":"), ensure_ascii=False)[:-1] + (',"' if head else '"') + key + '":[\n' + body + "\n]}\n"
    if not f.exists() or f.read_text() != t: f.write_text(t)
    return len(items)


def write_list(name, doc, items):
    return write(f"data/instances/{name}.json", {"schema": "status-instances/1", "frame": "B, z absolute", "_doc": doc + " Written by pipeline/site/dress.py; do not edit, run the script again.", "asset": None}, items)
