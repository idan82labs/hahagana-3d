"""What the plans say about the house, seen from the street, and the small tools of the stages `site` and `views`: seeds, sizes of library models, lists of things.

Frame B: metres, x along the main façade, y up the plan, z up, ground floor = 0. Sides are those of the plan: S = bottom (-y), E = right (+x), N = top (+y), W = left (-x).
Angles in degrees, counter-clockwise from +x; a thing with rot = 0 faces +y, so rot = angle - 90. Compass bearing = bearing of +x - angle.
"""
import json, math, re, struct, sys, zlib
from pathlib import Path

import numpy as np
import shapely
from shapely.geometry import LineString, MultiPolygon, Point, Polygon, box
from shapely.ops import unary_union

HERE = Path(__file__).resolve().parent
for p in (HERE.parent / "site", HERE.parent / "lib"):
    if str(p) not in sys.path: sys.path.insert(0, str(p))
from root import HOME, ROOT, WORK, building, levels, read                                    # noqa: E402,F401

SIDES = {"S": (0, -1), "E": (1, 0), "N": (0, 1), "W": (-1, 0)}; OPPOSITE = dict(S="N", N="S", E="W", W="E")
G = .001                                                                                      # grid of all plan geometry: 1 mm


# ------------------------------------------------------------------------------------------------ numbers
def seed(*a): return zlib.crc32("|".join(str(round(v, 2) if isinstance(v, float) else v) for v in a).encode())
def rng(*a):
    """random numbers that depend only on the words given (the building's id first): the same building always gets the same surroundings"""
    return np.random.default_rng(seed(*a))
def ang(v): return math.degrees(math.atan2(v[1], v[0]))
def unit(v): l = math.hypot(*v) or 1.0; return v[0] / l, v[1] / l
def vec(a): a = math.radians(a); return math.cos(a), math.sin(a)
def smooth(a, b, v): t = np.clip((np.asarray(v, float) - a) / (b - a), 0, 1); return t * t * (3 - 2 * t)


# ------------------------------------------------------------------------------------------------ polygons
def polys(g, least=1e-3):
    """polygons of any geometry, largest first"""
    if g is None or g.is_empty: return []
    out = [g] if g.geom_type == "Polygon" else [q for h in getattr(g, "geoms", []) for q in polys(h, least)]
    return sorted([q for q in out if q.area > least], key=lambda q: (-q.area, q.bounds))


def lines(g):
    if g is None or g.is_empty: return []
    if g.geom_type in ("LineString", "LinearRing"): return [LineString(g.coords)]
    if g.geom_type == "Polygon": return [LineString(r.coords) for r in (g.exterior, *g.interiors)]
    return [l for h in getattr(g, "geoms", []) for l in lines(h)]


def poly(p): g = Polygon(p); return g if g.is_valid else max(polys(g.buffer(0)), key=lambda q: q.area, default=Polygon())
def areas(g):
    """only the polygons of a geometry: overlays also leave points and lines behind"""
    P = polys(g, 1e-6); return P[0] if len(P) == 1 else MultiPolygon(P) if P else Polygon()
def merge(L): L = [areas(shapely.set_precision(g, G)) for g in L]; return areas(shapely.union_all([g for g in L if not g.is_empty], grid_size=G)) if L else Polygon()
def cut(a, b): return areas(shapely.difference(a, b, grid_size=G))
def rect(x, y, rot, w, l, mid=0.0):
    """footprint of a thing with its front along +y at rot = 0: width w, length l; mid = how far its middle lies in front of the origin"""
    c, s = math.cos(math.radians(rot)), math.sin(math.radians(rot)); return Polygon([(x + u * c - v * s, y + u * s + v * c) for u, v in ((-w / 2, mid - l / 2), (w / 2, mid - l / 2), (w / 2, mid + l / 2), (-w / 2, mid + l / 2))])


# ------------------------------------------------------------------------------------------------ the house
CAFE = re.compile(r"קפה|בית\s*אוכל|מסעד|caf|coffee|restau|bistro|bakery", re.I)


class House:
    """outline of the ground floor (`foot`), of everything above it (`over`), both together (`all`), doors to the outside, height"""
    def __init__(s, B=None):
        s.B = B or building(); s.id = s.B.get("id") or ROOT.name; s.levels = levels(); ground = [l for l in s.levels if l["role"] == "ground"] or s.levels[:1]; s.ground = ground[0]; s.plans = {}
        for l in s.levels:
            if l["plan"] not in s.plans: s.plans[l["plan"]] = read(f"data/plan/{l['plan']}.json", {})
        s.plan = s.plans[s.ground["plan"]]; s.foot = shapely.set_precision(poly(s.plan["outline"]), G); up = [l for l in s.levels if l["ffl"] > s.ground["ffl"] + .1]
        s.over = merge([s.slab(l) for l in up if s.plans[l["plan"]]]); s.all = merge([s.foot, s.over]); s.box = s.all.bounds
        L = read("data/levels.json"); top = s.levels[-1]; s.top = float(L.get("tower_top") or (top["ffl"] + (1.2 if top["role"] == "roof" else top["h"]))); s.first = min((l["ffl"] for l in up), default=s.top) - float(L.get("slab", .35))
        F = read("data/frames.json", {}); s.bearing = float((F.get("building_frame") or {}).get("x_bearing_deg", (s.B.get("place") or {}).get("bearing", 90.0))); s.doors = s.entrances(); s.main = next((d for d in s.doors if d["main"]), None); s.sides()

    def said(s, k):
        """sides of the plan that somebody has written into building.json ("site"), else none"""
        return [q for q in (s.B.get("site") or {}).get(k) or [] if q in SIDES]

    def sides(s):
        """street, parking: sides of the plan. Not said: the street runs where the main door is; the cars stand beside the house, where its façade shows less ("parking": null; without the word there is no lot)"""
        s.show = dict.fromkeys(SIDES, 0.0); s.street = s.said("street") or [s.main["side"] if s.main else "S"]; s.parking = s.said("parking")
        for l in s.levels:
            for f in s.plans[l["plan"]].get("facade", []):
                if l["role"] in ("office", "ground"): a, b = f["a"], f["b"]; s.show[s.side((b[1] - a[1], a[0] - b[0]))] += math.dist(a, b) * dict(curtain=1.0, recessed=.8, punched=.6).get(f.get("kind"), .6)
        if not s.parking and (s.B.get("site") or {}).get("parking", 0) is None: free = [k for k in SIDES if k not in s.street]; s.parking = sorted([k for k in free if k != OPPOSITE[s.street[0]]] or free, key=lambda k: (round(s.show[k], 1), k))[:1]

    def slab(s, l):
        p = s.plans[l["plan"]]; o = (p.get("slab") or {}).get("outer") or p.get("outline") or []; return merge([poly(r) for r in ([o] if o and not isinstance(o[0][0], (list, tuple)) else o)] + ([poly(p["outline"])] if p.get("outline") else []))

    def compass(s, a):
        """plan angle -> compass bearing"""
        return (s.bearing - a) % 360

    def side(s, n):
        """name of the plan side towards which a vector looks"""
        return max(SIDES, key=lambda k: SIDES[k][0] * n[0] + SIDES[k][1] * n[1])

    def entrances(s):
        """doors of the ground floor that lead outside: {c, n (outwards), w, room, main, cafe}; the main one leads to the lobby and lies, if possible, on a street"""
        P = s.plan; E = LineString(list(s.foot.exterior.coords)); D = [q for f in P.get("facade", []) for q in f.get("doors", [])] + P.get("doors", []); rooms = [(r, poly(r["poly"])) for r in P.get("rooms", []) if r.get("poly") and len(r["poly"]) > 2]; street = s.said("street"); out = []
        for d in D:
            c = d.get("c")
            if not c or d.get("kind") in ("elevator", "wc") or E.distance(Point(c)) > .75 or any(math.dist(c, o["c"]) < .5 for o in out): continue
            t = E.project(Point(c)); a, b = np.array(E.interpolate(max(t - .3, 0)).coords[0]), np.array(E.interpolate(min(t + .3, E.length)).coords[0]); n = unit((b[1] - a[1], a[0] - b[0])); q = E.interpolate(t); n = n if not s.foot.contains(Point(q.x + n[0] * .2, q.y + n[1] * .2)) else (-n[0], -n[1])
            i = Point(q.x - n[0] * 1.1, q.y - n[1] * 1.1); r = min(rooms, key=lambda k: k[1].distance(i), default=None); r = r[0] if r and r[1].distance(i) < .8 else {}
            out.append(dict(c=(round(q.x, 3), round(q.y, 3)), n=n, w=float(d.get("w", .9)), kind=d.get("kind", ""), room=r.get("kind", ""), side=s.side(n), cafe=bool(CAFE.search(f"{r.get('kind', '')} {r.get('name_he') or ''} {r.get('name') or ''} {r.get('name_en') or ''}")), main=False))
        rank = lambda d: (3 * (d["room"] == "lobby") + 1.6 * (d["side"] in street) + 1.2 * bool(re.search("revolv|slid|double|glass", d["kind"])) + .4 * min(d["w"], 3) - 2 * bool(re.search("shelter|service|steel|fire", d["kind"])) - 2 * (d["room"] in ("utility", "shaft", "stairs", "mamad", "retail")) - 1.5 * d["cafe"], -d["c"][0])
        said = (s.B.get("site") or {}).get("entrance"); order = sorted(out, key=rank, reverse=True); s.main_sure = .3 if not order else .95 if len(order) < 2 else float(np.clip(.45 + .2 * (rank(order[0])[0] - rank(order[1])[0]), .3, .9))
        if out: (min(out, key=lambda d: math.dist(d["c"], said)) if said else order[0])["main"] = True; s.main_sure = 1.0 if said else s.main_sure
        return out


# ------------------------------------------------------------------------------------------------ library
_box = {}
def box_of(name):
    """size of the finest level of a library model from the head of its file: ((x0, y0, z0), (x1, y1, z1)) in frame B; None if it is not there"""
    if name not in _box:
        f = ROOT / name; f = f if f.exists() else HOME / name; _box[name] = None
        if f.exists():
            with open(f, "rb") as h: n = struct.unpack("<5I", h.read(20))[3]; g = json.loads(h.read(n))
            N = g["nodes"]; up = {c: i for i, q in enumerate(N) for c in q.get("children", [])}; lo, hi = np.full(3, 9e9), np.full(3, -9e9)
            def place(i):
                p, k = np.zeros(3), np.ones(3)
                while i is not None: q = N[i]; t = np.array(q.get("translation", (0, 0, 0)), float); z = np.array(q.get("scale", (1, 1, 1)), float); p, k = p * z + t, k * z; i = up.get(i)
                return p, k
            for i, q in enumerate(N):
                m = q.get("name", ""); j = i
                while "LOD" not in m and j in up: j = up[j]; m = N[j].get("name", "")
                if "mesh" not in q or ("LOD" in m and "LOD0" not in m): continue
                p, k = place(i)
                for r in g["meshes"][q["mesh"]]["primitives"]: a = g["accessors"][r["attributes"]["POSITION"]]; d = {5120: 127, 5122: 32767}.get(a["componentType"], 1) if a.get("normalized") else 1; u, v = np.array(a["min"]) / d * k + p, np.array(a["max"]) / d * k + p; lo, hi = np.minimum(lo, np.minimum(u, v)), np.maximum(hi, np.maximum(u, v))
            if lo[0] < 9e8: _box[name] = ((lo[0], -hi[2], lo[1]), (hi[0], -lo[2], hi[1]))
    return _box[name]


def size(name): b = box_of(name); return (b[1][0] - b[0][0], b[1][1] - b[0][1], b[1][2]) if b else (0.0, 0.0, 0.0)
def there(name): return (ROOT / name).exists() or (HOME / name).exists()


# ------------------------------------------------------------------------------------------------ files
def item(name, x, y, z, rot=0.0, s=1.0, v=0, **more):
    d = {"id": name, "p": [round(float(x), 2), round(float(y), 2)], "z": round(float(z), 3), "rot": round(float(rot) % 360, 1)}
    if abs(s - 1) > 1e-3: d["s"] = round(float(s), 3)
    if v: d["v"] = int(v)
    return {**d, **more}


def other():
    """the stages `site` and `views` are for other buildings: without SHOWCASE_ROOT they would write over the surroundings, views and texts of STATUS"""
    if ROOT == HOME: raise SystemExit("SHOWCASE_ROOT is not set: this stage is for another building (showcase.py new ID); nothing was written")


def save(name, text):
    """write only what changed, in one go; work/… goes where the driver keeps its working files"""
    other(); f = WORK / name[5:] if name.startswith("work/") else ROOT / name; f.parent.mkdir(parents=True, exist_ok=True)
    if f.is_symlink(): raise SystemExit(f"{f} is a link to the library; the stage must not write there")
    if not f.exists() or f.read_text() != text: t = f.with_name(f".{f.name}.new"); t.write_text(text); t.replace(f)
    return f


def ask(name, Q):
    """open questions of a stage, the least certain first: work/<stage>/ask.json (PIPELINE.md 3.7)"""
    save(f"work/{name}/ask.json", json.dumps([{"id": f"{name}-{q['id']}", "level": q.get("level"), "what": q["what"], "at": q.get("at"), "assumed": q.get("assumed"), "sure": round(float(q.get("sure", .5)), 2), "answer": q.get("answer", "")} for q in sorted(Q, key=lambda q: q.get("sure", .5))], ensure_ascii=False, indent=1) + "\n"); return len(Q)


def dump(v): return json.dumps(v, ensure_ascii=False, separators=(",", ":"))
def write_list(name, doc, items, **more):
    head = {"schema": "status-instances/1", "frame": "B, z absolute", "_doc": f"{doc} Written by pipeline/plot; do not edit, run the stage again.", "asset": None, **more}
    save(f"data/instances/{name}.json", json.dumps(head, ensure_ascii=False)[:-1] + ', "items": [\n' + ",\n".join(dump(i) for i in items) + "\n]}\n")
