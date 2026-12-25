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
