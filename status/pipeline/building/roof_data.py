"""Inputs of the roof garden (level L11): plan, photogrammetry, levels, own design data; formulas; asset choice; ray casts into the exterior.

roof_design.json holds what no shared file knows. A string that starts with "=" is a formula over the shared files, so nothing is copied:
  w('A-lift-W').x1    faces of a plan wall (x0 x1 y0 y1)          d('A-d-stairs').c .w .h .t   plan door
  st('A-stairs').x0   stair well box      el('E1').x0  lift shaft   ph.canopies.A.outline         photogrammetry.json -> roof
  lv.balustrade       levels.json         V('blocks.top')           another value of the design file
"""
import json, math, re, struct, sys
from pathlib import Path
import numpy as np
from shapely.geometry import LineString, MultiPolygon, Point, Polygon, box
from shapely.geometry.polygon import orient
from shapely.ops import unary_union

ROOT = Path(__file__).resolve().parents[2]
for q in ("pipeline/lib", "pipeline/plan"):
    if str(ROOT / q) not in sys.path: sys.path.insert(0, str(ROOT / q))
import plantools as pt  # noqa: E402

HERE = Path(__file__).resolve().parent
PROBLEMS, NOTES = [], []
PLAN, LAYOUT = ROOT / "data/plan/L11.json", ROOT / "data/layouts/L11.json"          # roof.py --plan / --layout replace them for tests


def problem(s):
    if s not in PROBLEMS: PROBLEMS.append(s)


def note(s):
    if s not in NOTES: NOTES.append(s)


class Box:
    """attribute view of a dict"""
    def __init__(s, d): s.__dict__.update({k: wrap(v) for k, v in d.items()})
    def __getitem__(s, k): return s.__dict__[k]


def wrap(v): return Box(v) if isinstance(v, dict) else [wrap(q) for q in v] if isinstance(v, list) else v


def bbox(pts):
    a = np.asarray([q[:2] for q in pts], float)
    return Box(dict(x0=float(a[:, 0].min()), x1=float(a[:, 0].max()), y0=float(a[:, 1].min()), y1=float(a[:, 1].max())))


def polys(g):
    if g is None or g.is_empty: return []
    return [g] if g.geom_type == "Polygon" else [q for q in getattr(g, "geoms", []) if q.geom_type == "Polygon" and q.area > 1e-7]


def ring(cs):
    r = [(float(c[0]), float(c[1])) for c in cs]
    return r[:-1] if len(r) > 1 and math.dist(r[0], r[-1]) < 1e-9 else r


def rect(x0, y0, x1, y1): return box(min(x0, x1), min(y0, y1), max(x0, x1), max(y0, y1))


class Data:
    def __init__(s):
        s._glow = {}; s.levels = json.loads((ROOT / "data/levels.json").read_text()); s.LV = {l["id"]: l for l in s.levels["levels"]}
        s.ffl = float(s.LV["L11"]["ffl"]); s.slab = float(s.levels["slab"]); s.ceiling = float(s.levels["ceiling"])
        s.ph = json.loads((ROOT / "data/photogrammetry.json").read_text())["roof"]
        s.files = [HERE / "roof_design.json", ROOT / "data/levels.json", ROOT / "data/photogrammetry.json", ROOT / "data/plan/common.json", ROOT / "data/furniture.json"]
        s.core = pt.load_level("L06"); s.common = json.loads((ROOT / "data/plan/common.json").read_text()); s.own = None
        f = PLAN
        if f.exists(): s.own = pt.load_level("L11", own=json.loads(f.read_text())); s.files.append(f); s._overlay()
        else: note("data/plan/L11.json does not exist: walls, doors and rooms come from photogrammetry.json, the top-floor cores and roof_design.json")
        f = LAYOUT; s.layout = json.loads(f.read_text()) if f.exists() else None
        if s.layout is not None: s.files.append(f)
        s.cat = json.loads((ROOT / "data/furniture.json").read_text()); s.cat = s.cat.get("items", s.cat)
        s.walls = {w["id"]: w for w in s.core["walls"]}; s.doors = {q["id"]: q for q in s.core["doors"]}
        s.raw = json.loads((HERE / "roof_design.json").read_text()); s.D = s._resolve()
        s.inner = Polygon(s.common.get("inner") or s.common["outline"]); s.outline = Polygon(s.common["outline"])
        s.ext = None; s._plants = {}

    def _overlay(s):
        """plan/L11.json wins over the cores of the top floor wherever both name the same thing"""
        need = {"walls": ("a", "b", "t"), "doors": ("c", "w", "h"), "stairs": ("poly",), "elevators": ("shaft",), "rooms": ("poly",)}; moved, n = [], 0
        pts = lambda q: np.array([p[:2] for p in ([q["a"], q["b"]] if "a" in q else [q["c"]] if "c" in q else q.get("poly") or q["shaft"])], float)
        for k, keys in need.items():
            at = {q["id"]: i for i, q in enumerate(s.core.get(k, []))}; good = []
            for q in s.own.get(k, []):
                miss = [t for t in ("id", *keys) if q.get(t) is None]
                if miss: problem(f"plan/L11.json: entry {q.get('id', '?')} of {k} has no {', '.join(miss)} and is left out"); continue
                good.append(q)
                if q["id"] in at:
                    p = s.core[k][at[q["id"]]]; A, B = pts(p), pts(q); d = float(np.abs(A - B).max()) if A.shape == B.shape else 9.0; s.core[k][at[q["id"]]] = q; n += 1
                    if d > .02: moved.append((d, q["id"]))
            s.own[k] = good
        note(f"plan/L11.json: {n} walls, doors, wells and rooms replace those of the top floor" + (f", {len(moved)} of them moved: " + ", ".join(f"{i} {'other shape' if d == 9.0 else f'{d:.2f} m'}" for d, i in sorted(moved, reverse=True)[:8]) if moved else ""))

    # ---------------------------------------------------------------- formulas
    def wall_rect(s, id):
        w = s.walls[id]; a, b = np.array(w["a"][:2], float), np.array(w["b"][:2], float); u = (b - a) / np.linalg.norm(b - a); n = np.array([-u[1], u[0]]) * w["t"] / 2
        return bbox([a + n, b + n, b - n, a - n])

    def door(s, id):
        q = dict(s.doors[id]); q["t"] = float(s.walls[q["wall"]]["t"]) if q.get("wall") in s.walls else .2; return Box(q)

    def _resolve(s):
        stairs = {q["id"]: q for q in s.core["stairs"]}; lifts = {q["id"]: q for q in s.core["elevators"]}
        rooms = {q["id"]: q for q in s.core["rooms"]}; inner = [tuple(q[:2]) for q in (s.common.get("inner") or s.common["outline"])]; k = max(range(len(inner)), key=lambda i: inner[i][0] + inner[(i + 1) % len(inner)][0]); p0, p1 = inner[k], inner[(k + 1) % len(inner)]
        nx = abs(p1[1] - p0[1]) / math.dist(p0, p1); poly = Polygon(inner)

        def SE(y, off=0.0):      # x on the slanted SE edge of the slab, `off` inside it
            return p0[0] + (p1[0] - p0[0]) * (y - p0[1]) / (p1[1] - p0[1]) - off / nx

        def N(x):                # y of the northern edge of the slab at x
            g = LineString([(x, -5), (x, 80)]).intersection(poly); return g.bounds[3]
        ns = {"SE": SE, "N": N, "rm": lambda i: bbox(rooms[i]["poly"]), "w": s.wall_rect, "d": s.door, "st": lambda i: bbox(stairs[i]["poly"]), "el": lambda i: bbox(lifts[i]["shaft"]), "ph": wrap(s.ph), "lv": wrap(s.levels),
              "ffl": s.ffl, "slab": s.slab, "ceil": s.ceiling, "math": math, "min": min, "max": max, "abs": abs, "round": round}
        busy = set()

        def at(path):
            v = s.raw
            for k in path.split("."): v = v[int(k)] if isinstance(v, list) else v[k]
            return ev(v, path)

        def ev(v, path):
            if isinstance(v, str) and v.startswith("="):
                if path in busy: raise ValueError(f"roof_design.json: {path} refers to itself")
                busy.add(path)
                try: r = eval(v[1:], {"__builtins__": {}}, {**ns, "V": at})
                except Exception as e: raise ValueError(f"roof_design.json: {path}: formula {v!r} fails: {type(e).__name__} {e}") from e
                busy.discard(path); return unwrap(r)
            if isinstance(v, dict): return {k: ev(q, f"{path}.{k}" if path else k) for k, q in v.items()}
            if isinstance(v, list): return [ev(q, f"{path}.{i}") for i, q in enumerate(v)]
            return v

        def unwrap(r):
            if isinstance(r, Box): return {k: unwrap(q) for k, q in r.__dict__.items()}
            return [unwrap(q) for q in r] if isinstance(r, (list, tuple)) else r
        return ev(s.raw, "")

    # ---------------------------------------------------------------- number lists of the photogrammetry ("32.42+0.711k, k=0..35", "9.2 .. 15.5, pitch 0.711")
    def series(s, t, where=""):
        if isinstance(t, (int, float)): return [float(t)]
        if isinstance(t, list): return [float(q) for q in t]
        pitch = s.ph["canopies"]["louvres"]["pitch"]; m = re.search(r"pitch\s*([\d.]+)", t); pitch = float(m.group(1)) if m else pitch
        t = re.sub(r",?\s*pitch\s*[\d.]+", "", t.replace("(", ", ").replace(")", "")); out = []
        for part in re.split(r"\band\b|\bthen\b", t):
            part = part.strip(" ,"); m = re.match(r"^([-\d.]+)\s*([+-]\s*[\d.]+)\s*k[\s,]*k\s*=\s*(\d+)\s*\.\.\s*(\d+)$", part); r = re.match(r"^([-\d.]+)\s*([+-]\s*[\d.]+)\s*k\s*to\s*([-\d.]+)$", part); q = re.match(r"^([-\d.]+)\s*\.\.\s*([-\d.]+)$", part)
            f = lambda x: float(x.replace(" ", ""))
            if m: out += [f(m[1]) + f(m[2]) * k for k in range(int(m[3]), int(m[4]) + 1)]
            elif r: out += list(np.arange(f(r[1]), f(r[3]) + .01, f(r[2])))
            elif q: n = max(1, round((f(q[2]) - f(q[1])) / pitch)); out += list(np.linspace(f(q[1]), f(q[1]) + n * pitch, n + 1)) if abs(f(q[1]) + n * pitch - f(q[2])) < pitch * .4 else list(np.arange(f(q[1]), f(q[2]) + 1e-6, pitch))
            elif part and all(re.fullmatch(r"[-\d.]+", p.strip()) for p in part.split(",") if p.strip()): out += [float(p) for p in part.split(",") if p.strip()]
            elif part: problem(f"photogrammetry.json: cannot read the series {part!r} ({where})")
        return [float(q) for q in out]

    # ---------------------------------------------------------------- assets
    def pick(s, base, w, h, t, hand="l"):
        """door asset for an opening w x h in a wall of thickness t"""
        best = None
        for k, v in s.cat.items():
            if not isinstance(v, dict) or "opening" not in v or not (k == base or k.startswith(base + "_")) or (k.endswith("_r") != (hand == "r") and base in ("door_steel", "door_glass", "door_office", "door_entry", "door_shelter")): continue
            ow, oh = v["opening"]; lo, hi = v["wall_fit"]; dt = max(lo - t, t - hi, 0.0); cost = abs(ow - w) + 1.5 * abs(oh - h) + 1.2 * dt
            if best is None or cost < best[0]: best = (cost, k, v)
        if best is None: problem(f"no asset of the family {base} in data/furniture.json"); return None
        return best[1]

    def opening(s, id): return tuple(s.cat[id]["opening"])

    def has(s, id):
        return (ROOT / f"assets/furniture/{id}.glb").exists() or s.plant(id) is not None

    def glow(s, id, mats):
        """glowing surface of a catalogue luminaire that can be seen from outside: (area m2, material, height of its centre, footprint).
        Closed light profiles have faces towards the fixture itself; a ray along the normal finds them."""
        from roof_check import load
        if id not in s._glow:
            f = ROOT / f"assets/furniture/{id}.glb"; tri, own, m0 = [], [], None
            for _, m, P, _, _, _, I in load(f, 0) if f.exists() else []:
                lit = bool((mats.get(m) or {}).get("emit")); m0 = m if lit else m0; tri.append(P[I].astype(float)); own.append(np.full(len(I), lit))
            if m0 is None: s._glow[id] = (0.0, None, 0.0, (0.0, 0.0)); return s._glow[id]
            T, lit = np.concatenate(tri), np.concatenate(own); E1, E2 = T[:, 1] - T[:, 0], T[:, 2] - T[:, 0]; A = 0.0
            for t in T[lit]:
                n = np.cross(t[1] - t[0], t[2] - t[0]); l = float(np.linalg.norm(n))
                if l < 1e-10: continue
                n = n / l; o = t.mean(0) + n * 4e-4; h = np.cross(n, E2); d = (E1 * h).sum(1); d = np.where(np.abs(d) < 1e-12, 1e-12, d); q = o - T[:, 0]; u = (q * h).sum(1) / d; k = np.cross(q, E1); v = (k @ n) / d; w = (E2 * k).sum(1) / d
                if not ((u >= 0) & (v >= 0) & (u + v <= 1) & (w > 0) & (w < 4)).any(): A += l / 2
            P = T[lit].reshape(-1, 3); s._glow[id] = (A, m0, float((P[:, 2].min() + P[:, 2].max()) / 2), tuple(np.round(np.ptp(P, 0)[:2], 3).tolist()))
        return s._glow[id]

    def plant(s, id):
        """size (w, d, h, z0) of assets/plants/<id>.glb or None"""
        if id not in s._plants:
            f = ROOT / f"assets/plants/{id}.glb"; s._plants[id] = None
            if f.exists():
                b = f.open("rb").read(1 << 20); n = struct.unpack("<I", b[12:16])[0]; j = json.loads(b[20:20 + n]); lo, hi = np.full(3, 9e9), np.full(3, -9e9)
                for m in j["meshes"]:
                    for p in m["primitives"]: a = j["accessors"][p["attributes"]["POSITION"]]; lo = np.minimum(lo, a["min"]); hi = np.maximum(hi, a["max"])
                s._plants[id] = (float(hi[0] - lo[0]), float(hi[2] - lo[2]), float(hi[1]), float(lo[1]))
        return s._plants[id]

    # ---------------------------------------------------------------- what the exterior colleague offers under a point
    def exterior_top(s, pts, zmin, zmax):
        """highest surface of assets/geo/bld_exterior.glb between zmin and zmax (absolute) at every point; nan = nothing there"""
        f = ROOT / "assets/geo/bld_exterior.glb"; pts = np.asarray(pts, float).reshape(-1, 2); out = np.full(len(pts), np.nan)
        if not f.exists(): note("assets/geo/bld_exterior.glb does not exist: heights of kerbs under the balustrade are taken from photogrammetry.json"); return out
        if f not in s.files: s.files.append(f)
        if s.ext is None: s.ext = read_glb(f)
        for P, I in s.ext:
            T = P[I]; z = T[:, :, 2]; ok = (z.max(1) >= zmin) & (z.min(1) <= zmax); T = T[ok]
            if not len(T): continue
            a, b, c = T[:, 0], T[:, 1], T[:, 2]; den = (b[:, 1] - c[:, 1]) * (a[:, 0] - c[:, 0]) + (c[:, 0] - b[:, 0]) * (a[:, 1] - c[:, 1]); g = np.abs(den) > 1e-9; a, b, c, den = a[g], b[g], c[g], den[g]
            for i, (x, y) in enumerate(pts):
                l0 = ((b[:, 1] - c[:, 1]) * (x - c[:, 0]) + (c[:, 0] - b[:, 0]) * (y - c[:, 1])) / den; l1 = ((c[:, 1] - a[:, 1]) * (x - c[:, 0]) + (a[:, 0] - c[:, 0]) * (y - c[:, 1])) / den; l2 = 1 - l0 - l1
                m = (l0 >= -1e-6) & (l1 >= -1e-6) & (l2 >= -1e-6)
                if m.any():
                    h = l0[m] * a[m, 2] + l1[m] * b[m, 2] + l2[m] * c[m, 2]; h = h[(h >= zmin) & (h <= zmax)]
                    if len(h): out[i] = np.nanmax([out[i], h.max()])
        return out


    def exterior_cover(s, z0, z1):
        """plan area covered by upward faces of bld_exterior.glb between two absolute heights (empty if the file is missing)"""
        f = ROOT / "assets/geo/bld_exterior.glb"; out = []
        if not f.exists(): return Polygon()
        if s.ext is None: s.ext = read_glb(f)
        for P, I in s.ext:
            T = P[I].astype(float); n = np.cross(T[:, 1] - T[:, 0], T[:, 2] - T[:, 0]); l = np.linalg.norm(n, axis=1); m = (l > 1e-7) & (n[:, 2] > .99 * l) & (T[:, :, 2].min(1) >= z0) & (T[:, :, 2].max(1) <= z1); out += [Polygon(t[:, :2]) for t in T[m]]
        return unary_union([q for q in out if q.area > 1e-7]) if out else Polygon()

    def exterior_section(s, z):
        """2-D segments of bld_exterior.glb at the absolute height z, None if the file is missing"""
        f = ROOT / "assets/geo/bld_exterior.glb"
        if not f.exists(): return None
        if s.ext is None: s.ext = read_glb(f)
        out = []
        for P, I in s.ext:
            T = P[I]; h = T[:, :, 2] - z; m = (h.min(1) < 0) & (h.max(1) > 0)
            for t, k in zip(T[m], h[m]):
                q = [t[i][:2] + (t[(i + 1) % 3][:2] - t[i][:2]) * (k[i] / (k[i] - k[(i + 1) % 3])) for i in range(3) if (k[i] < 0) != (k[(i + 1) % 3] < 0)]
                if len(q) == 2: out.append(q)
        return np.array(out).reshape(-1, 2, 2)

    @staticmethod
    def first_hit(seg, o, n, reach):
        """distance from o along n to the first segment"""
        a, b = seg[:, 0], seg[:, 1]; v = b - a; den = n[0] * v[:, 1] - n[1] * v[:, 0]; g = np.abs(den) > 1e-9; a, v, den = a[g], v[g], den[g]; w = a - o
        t = (w[:, 0] * v[:, 1] - w[:, 1] * v[:, 0]) / den; k = (w[:, 0] * n[1] - w[:, 1] * n[0]) / den; m = (t > 1e-6) & (t < reach) & (k >= -1e-6) & (k <= 1 + 1e-6); return float(t[m].min()) if m.any() else None


def read_glb(f, skip=("glass",)):
    """[(points in B, triangles)] of all visible meshes"""
    b = Path(f).read_bytes(); n = struct.unpack("<I", b[12:16])[0]; j = json.loads(b[20:20 + n]); B = b[28 + n:]; T = {5121: "u1", 5123: "<u2", 5125: "<u4", 5126: "<f4"}; W = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4}; out = []

    def arr(i):
        a = j["accessors"][i]; v = j["bufferViews"][a["bufferView"]]; o = v.get("byteOffset", 0) + a.get("byteOffset", 0); w = W[a["type"]]; dt = np.dtype(T[a["componentType"]]); st = v.get("byteStride") or dt.itemsize * w
        if st == dt.itemsize * w: return np.frombuffer(B, dt, a["count"] * w, o).reshape(-1, w)
        raw = np.frombuffer(B, "u1", st * (a["count"] - 1) + dt.itemsize * w, o); return np.stack([np.frombuffer(raw[k * st:k * st + dt.itemsize * w].tobytes(), dt) for k in range(a["count"])])
    for nd in j["nodes"]:
        if "mesh" not in nd or nd.get("extras", {}).get("rt") == "proxy": continue
        for p in j["meshes"][nd["mesh"]]["primitives"]:
            if "indices" not in p or j["materials"][p.get("material", 0)]["name"].startswith(skip): continue
            q = arr(p["attributes"]["POSITION"]).astype(float) + np.array(nd.get("translation", (0, 0, 0)), float); out.append((np.stack([q[:, 0], -q[:, 2], q[:, 1]], 1), arr(p["indices"]).reshape(-1, 3).astype(np.int64)))
    return out
