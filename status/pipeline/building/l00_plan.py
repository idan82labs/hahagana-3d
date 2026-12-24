"""Ground-floor plan as the interior generator needs it: rooms, wall mass, door openings and wall faces with the room they look at.

Input: data/plan/L00.json, data/layouts/L00.json, data/levels.json (paths can be replaced for tests). No coordinate is copied into code.
A Face runs left to right for somebody who stands in the room and looks at the wall; its local frame is x = along the wall, y = into the wall, z = up
(so everything in front of the wall has y < 0). Problems are collected in `problems`, nothing is skipped silently."""
import json, math
from pathlib import Path
import numpy as np
from shapely.geometry import LineString, Point, Polygon
from shapely.geometry.polygon import orient
from shapely.ops import unary_union

ROOT = Path(__file__).resolve().parents[2]
LEVELS = json.loads((ROOT / "data/levels.json").read_text())
L0 = next(l for l in LEVELS["levels"] if l["id"] == "L00")
H, SLAB = L0["h"], LEVELS["slab"]
TOP = round(H - SLAB, 4)                                    # underside of the slab above
FAC = LEVELS["facade"]
GAP = .16

unit = lambda v: np.asarray(v, float) / max(1e-12, float(np.hypot(*v)))
left = lambda d: np.array([-d[1], d[0]])
right = lambda d: np.array([d[1], -d[0]])
mitre = lambda g, d: g.buffer(d, join_style=2, mitre_limit=4)


def polys(g):
    if g is None or g.is_empty: return []
    return [g] if g.geom_type == "Polygon" else [p for q in getattr(g, "geoms", []) for p in polys(q)]


def ring(c):
    r = [(float(q[0]), float(q[1])) for q in c]
    return r[:-1] if len(r) > 1 and math.dist(r[0], r[-1]) < 1e-9 else r


def cells(p, step=.2):
    """a long strip in short pieces: the viewer scatters the light of a triangle over a map of 0.16 m, long thin ones would leave a wall striped"""
    r = p.minimum_rotated_rectangle; c = np.array(r.exterior.coords)[:4]; e = [c[1] - c[0], c[3] - c[0]]; n = [max(1, round(float(np.hypot(*q)) / step)) for q in e]
    if max(n) < 2: return [p]
    return [g for i in range(n[0]) for j in range(n[1]) for g in polys(Polygon([tuple(c[0] + e[0] * (i + a) / n[0] + e[1] * (j + b) / n[1]) for a, b in ((0, 0), (1, 0), (1, 1), (0, 1))]).intersection(p)) if g.area > 1e-7]


def box_at(c, u, x0, x1, y0, y1):
    """rectangle in the frame (u, left(u)) around c"""
    n = left(u); return Polygon([tuple(c + u * x + n * y) for x, y in ((x0, y0), (x1, y0), (x1, y1), (x0, y1))])


def strip(w):
    a, b = np.array(w["a"], float), np.array(w["b"], float)
    return box_at(a, unit(b - a), 0, float(np.hypot(*(b - a))), -w["t"] / 2, w["t"] / 2)


def solid(s):
    return Point(s["c"]).buffer(s["r"], 24) if "r" in s else Polygon(s["poly"])


def tidy(g, tol=.004):
    """closes hairline gaps and drops slivers without moving corners"""
    return unary_union([orient(p.simplify(tol), 1.0) for p in polys(mitre(mitre(mitre(g, tol), -2 * tol), tol))])


class Room:
    def __init__(s, d, poly): s.d, s.id, s.kind, s.poly, s.style, s.ceil, s.doors = d, d["id"], d["kind"], poly, None, None, []
    @property
    def label(s): return " ".join(str(s.d.get(k) or "") for k in ("id", "kind", "name_en", "name", "sign", "tenant", "unit", "use", "name_he")).lower()
    def __repr__(s): return f"<{s.id} {s.kind} {s.style} {s.poly.area:.1f} m2>"


class Door:
    """opening: c = centre in the middle of the wall as built, u = along the wall, t = real depth; rooms at the left(u) and the right(u) side"""


class Face:
    """a -> b as seen from the room, t = direction, n = towards the room, room, wall (plan entry), openings [(x0, x1, z0, z1, door)], ends: +1 convex, -1 concave, 0 open"""
    def P(s, x, y=0.0): q = s.a + s.t * x - s.n * y; return (float(q[0]), float(q[1]))
    @property
    def rot(s): return math.degrees(math.atan2(s.t[1], s.t[0]))
    def x_of(s, p): return float((np.asarray(p[:2], float) - s.a) @ s.t)
    def dist(s, p): return float((np.asarray(p[:2], float) - s.a) @ s.n)


class Ground:
    def __init__(s, plan=None, layout=None):
        f, g = Path(plan or ROOT / "data/plan/L00.json"), Path(layout or ROOT / "data/layouts/L00.json")
        s.P = P = json.loads(f.read_text()); s.problems, s.notes = [], []
        s.layout = json.loads(g.read_text()) if g.exists() else {}
        if not s.layout: s.problems.append(f"{g.name}: no furniture layout for the ground floor")
        for k, v in s.layout.items():                                                                                         # partitions drawn in the layout join the plan
            q = (v.get("plan") or next(iter(v.values()), {})) if isinstance(v, dict) and not k.startswith("_") else {}
            if not isinstance(q, dict): continue
            for n, w in enumerate(q.get("walls") or []): P["walls"].append(dict(w, id=f"{k}:{w.get('id', n)}", kind=w.get("kind", "partition"), layout=k))
            for n, d in enumerate(q.get("doors") or []): P["doors"].append(dict(d, id=f"{k}:{d.get('id', f'd{n}')}", wall=f"{k}:{d.get('wall')}", kind=d.get("kind", "single")))
        s.outline = Polygon(P["outline"]); s.inner = orient(Polygon(P.get("inner") or P["outline"]), 1.0)
        s.rooms = []
        for r in P["rooms"]:
            q = Polygon(r["poly"], r.get("holes") or [])
            if not q.is_valid: s.problems.append(f"room {r['id']}: polygon repaired"); q = max(polys(q.buffer(0)), key=lambda p: p.area)
            s.rooms.append(Room(r, orient(q, 1.0)))
        for e in P.get("elevators", []): s.rooms.append(Room(dict(id=e["id"], kind="lift", lift=e), orient(Polygon(e["shaft"]), 1.0)))
        s.by = {r.id: r for r in s.rooms}; s.structures = {}
        for q in P.get("structures") or []: s.structures.setdefault(q.get("kind"), []).append(q)
        s._mass(); s._doors(); s._faces()

    # ---------------------------------------------------------------- mass
    def _mass(s):
        W, s.walls, s.low, s.glass, s.envelope, s.screens = [], {}, [], [], [], []; drawn = [strip(w) for w in s.P["walls"] if w.get("layout")]
        for q in s.structures.get("free_wall", []):                                                                           # drawn as a structure only
            g = Polygon(q["poly"]); m = list(g.minimum_rotated_rectangle.exterior.coords); e = max(range(2), key=lambda i: math.dist(m[i], m[i + 1])); a, b, c = np.array(m[e]), np.array(m[e + 1]), np.array(m[(e + 2) % 4]); n = (c - b) / 2
            if not any(g.intersection(k).area > .5 * g.area for k in drawn): s.P["walls"].append(dict(id=q["id"], kind="partition", a=(a + n).tolist(), b=(b + n).tolist(), t=2 * float(np.hypot(*n)), h=q["z1"], layout=q.get("room")))
        for w in s.P["walls"]:
            if math.dist(w["a"], w["b"]) < 1e-3 or w["t"] < 1e-3: s.problems.append(f"wall {w['id']}: no size, not built"); continue
            s.walls[w["id"]] = w
            if w["kind"] in ("ext_solid", "parapet"): s.envelope.append(w)
            elif w.get("h") and w["h"] < 2.4 or w.get("cubicle"): s.low.append(w)
            elif w["kind"] == "partition_glass": s.glass.append(w)
            elif w.get("h") and w["h"] < FAC["sign_band"][0] - .1 and w["kind"] == "partition": s.screens.append(w)         # stands free in the room
            else: W.append(w)
        s.framed = {}                                                                                                        # glazed partition in line with thicker walls: a window in one continuous wall
        for w in s.glass:
            a, b = np.array(w["a"], float), np.array(w["b"], float); u = unit(b - a); ends = []
            for e, d in ((a, -u), (b, u)):
                ends.append(next((q for q in W if q["t"] > w["t"] + .04 for p, o in ((q["a"], q["b"]), (q["b"], q["a"])) if math.dist(p, e) < .06 and unit(np.subtract(o, p)) @ d > .999 and abs(float((np.array(p) - e) @ left(u))) < .02), None))
            if not w.get("h") or None in ends or abs(ends[0]["t"] - ends[1]["t"]) > .01: continue
            v = dict(ends[0], id=w["id"] + ":wall", a=w["a"], b=w["b"]); W.append(v); s.walls[v["id"]] = v; s.framed[w["id"]] = v; s.P["doors"].append(dict(id=w["id"] + ":opening", kind="glazing", wall=v["id"], c=((a + b) / 2).tolist(), w=math.dist(a, b), h=float(w["h"])))
        s.columns = [dict(q, g=solid(q)) for q in s.P["solids"] if q["kind"] == "column"]; fc = s.P.get("facade") or []; tips = [np.array(f["a"], float) for f in fc for h in fc if f is not h and f["kind"] == h["kind"] == "curtain" and math.dist(f["a"], h["b"]) < .8]
        for c in s.columns: c["facade"] = "r" in c and any(math.dist(c["c"], t) < 3.5 for t in tips)                          # round column behind a glass corner: built by the facade team
        S = [solid(q) for q in s.P["solids"] if q["kind"] != "column"]; s.clip = mitre(s.inner, .008)                       # laps 8 mm into the envelope: no open joint
        s.wall_mass = tidy(unary_union([strip(w) for w in W] + S).intersection(s.clip)); s.wall_list = W
        s.col_mass = unary_union([c["g"] for c in s.columns]).intersection(s.clip) if s.columns else Polygon()
        s.mass = tidy(unary_union([s.wall_mass, s.col_mass]))
        if S and unary_union([strip(w) for w in s.envelope] or [Polygon()]).intersection(s.inner).area > .3: s.notes.append("some envelope walls reach inside the `inner` line")

    def room_at(s, p, tol=.0):
        q = Point(p); hit = [r for r in s.rooms if r.poly.covers(q)]
        if hit: return min(hit, key=lambda r: r.poly.area)
        r = min(s.rooms, key=lambda r: r.poly.distance(q), default=None)
        return r if r is not None and r.poly.distance(q) <= tol else None

    # ---------------------------------------------------------------- doors
    def _doors(s):
        s.doors, s.facade_doors, s.cubicle_doors = [], [], []
        for f in s.P.get("facade", []):
            a, b = np.array(f["a"], float), np.array(f["b"], float); u = unit(b - a)
            for d in f.get("doors", []) or []:
                if "s0" in d: s.facade_doors.append(dict(d, facade=f["id"], p=tuple(a + u * (d["s0"] + d["s1"]) / 2), n=tuple(left(u)), w=d["s1"] - d["s0"]))
        for d in s.P["doors"]:
            w = s.walls.get(d.get("wall"))
            if d.get("leaf") == "cubicle" or (w and w.get("cubicle")): s.cubicle_doors.append(d); continue
            if not w or w in s.envelope:
                if any(d.get("wall") == f["id"] for f in s.P.get("facade", [])) or w: s.facade_doors.append(dict(d, p=tuple(d["c"]), n=None)); continue
                s.problems.append(f"door {d['id']}: wall {d.get('wall')} does not exist, not built"); continue
            a, b = np.array(w["a"], float), np.array(w["b"], float); u = unit(b - a); c = a + u * float((np.array(d["c"], float) - a) @ u); n = left(u)
            o = Door(); o.d, o.id, o.kind, o.w, o.h, o.wall, o.u, o.n = d, d["id"], d["kind"], float(d["w"]), float(d.get("h") or 2.1), w, u, n
            y0, y1 = -w["t"] / 2, w["t"] / 2
            if w["kind"] != "partition_glass":                                                                                # depth of the masonry as built (walls may be doubled)
                g = polys(box_at(c, u, -o.w / 4, o.w / 4, y0 - .4, y1 + .4).intersection(s.wall_mass)); g = [q for q in g if q.distance(Point(c)) < .05]
                if not g: s.problems.append(f"door {o.id}: no wall at {np.round(c, 2).tolist()}, not built"); continue
                loc = np.array([((np.array(q) - c) @ u, (np.array(q) - c) @ n) for q in g[0].exterior.coords]); y0, y1 = float(loc[:, 1].min()), float(loc[:, 1].max())
            o.t = y1 - y0; o.c = c + n * (y0 + y1) / 2; o.poly = box_at(o.c, u, -o.w / 2, o.w / 2, -o.t / 2, o.t / 2)
            o.left, o.right = (s.room_at(o.c + n * k * (o.t / 2 + .15), .2) for k in (1, -1))
            for r in {o.left, o.right} - {None}: r.doors.append(o)
            s.doors.append(o)

    # ---------------------------------------------------------------- faces
    def _wall_of(s, p, d):
        """plan wall whose long side carries the point p of a face with direction d"""
        best = None
        for w in s.wall_list:
            a, b = np.array(w["a"], float), np.array(w["b"], float); u = unit(b - a)
            if abs(u @ d) < .999: continue
            x, y = float((p - a) @ u), float((p - a) @ left(u))
            if -.02 < x < math.dist(a, b) + .02 and abs(abs(y) - w["t"] / 2) < .012 and (best is None or w["t"] > best["t"]): best = w
        return best

    def _faces(s):
        s.faces, s.tips = [], []; inside = s.inner.buffer(-.015); edges = []; glazed = [LineString([tuple(a), tuple(b)]) for a, b, f in s.glazing() if f is not None and f["kind"] == "curtain"]
        for p in polys(s.mass):
            p = orient(p, 1.0); edges += [ring(p.exterior.coords)] + [ring(c.coords) for c in p.interiors]
        for r in edges:                                                                                                      # solid on the left of p -> q
            m = len(r); V = [np.array(q) for q in r]
            for i in range(m):
                p, q = V[i], V[(i + 1) % m]; Ln = float(np.hypot(*(q - p)))
                if Ln < 2e-3: continue
                d = (q - p) / Ln; n = right(d); pd, nd = unit(p - V[i - 1]), unit(V[(i + 2) % m] - q)
                cp, cq = float(pd[0] * d[1] - pd[1] * d[0]), float(d[0] * nd[1] - d[1] * nd[0])                               # > 0 convex corner of the solid
                iv = []; ln = LineString([p + n * .012, q + n * .012])
                for rm in s.rooms:
                    g = ln.intersection(rm.poly) if rm.poly.distance(ln) < 1e-6 else None
                    for h in getattr(g, "geoms", [g] if g is not None else []):
                        if h.geom_type == "LineString" and h.length > 2e-3: t = sorted(float((np.array(c) - p) @ d) for c in h.coords); iv.append([t[0], t[-1], rm])
                iv.sort(key=lambda v: (v[0], -v[1])); out = []
                for v in iv:
                    if out and v[0] < out[-1][1]: v[0] = out[-1][1]
                    if v[1] - v[0] > 2e-3: out.append(v)
                if not out: out = [[0.0, Ln, None]]
                for k, v in enumerate(out):                                                                                   # narrow gaps (a glass partition meets the wall) go to the neighbours, wide ones become faces of their own
                    lo = 0.0 if k == 0 else out[k - 1][1]
                    if v[0] - lo < GAP: v[0] = lo
                if Ln - out[-1][1] < GAP: out[-1][1] = Ln
                full = []; cur = 0.0
                for v in out:
                    if v[0] - cur > 1e-6: full.append([cur, v[0], None])
                    full.append(v); cur = v[1]
                if Ln - cur > 1e-6: full.append([cur, Ln, None])
                for lo, hi, rm in full:
                    mid = p + d * (lo + hi) / 2 + n * .03
                    if not inside.contains(Point(mid)):                                                                       # turned to the envelope; tips = walls that end at the glass
                        if hi - lo > .04 and min([g.distance(Point(p + d * (lo + hi) / 2)) for g in glazed] or [9]) < .03: s.tips.append((p + d * lo, p + d * hi))
                        continue
                    f = Face(); f.a, f.b, f.t, f.n, f.L, f.room = p + d * lo, p + d * hi, d, n, hi - lo, rm; f.openings = []
                    f.ends = [(1 if cp > .05 else -1 if cp < -.05 else 0) if lo < 1e-6 else 0, (1 if cq > .05 else -1 if cq < -.05 else 0) if hi > Ln - 1e-6 else 0]
                    f.wall = s._wall_of(f.a + d * f.L / 2, d); f.column = next((c for c in s.columns if c["g"].distance(Point(f.a + d * f.L / 2)) < .004), None)
                    if rm is None and f.L > .1:
                        f.room = rm = s.room_at(mid, .25)
                        if rm is None: s.problems.append(f"wall face {np.round(f.a, 2).tolist()} -> {np.round(f.b, 2).tolist()} looks at no room")
                    s.faces.append(f)
        for f in s.faces: f.h = None
        for w in s.screens:
            c = ring(orient(strip(w), 1.0).exterior.coords)
            for i in range(4):
                p, q = np.array(c[i]), np.array(c[(i + 1) % 4]); f = Face(); f.a, f.b, f.L = p, q, float(np.hypot(*(q - p))); f.t = (q - p) / f.L; f.n = right(f.t); f.openings, f.ends, f.wall, f.column, f.h = [], [1, 1], w, None, float(w["h"]); f.room = s.room_at((p + q) / 2 + f.n * .05, .2); s.faces.append(f)
        for o in s.doors:                                                                                                    # cut the openings
            hit = 0
            for f in s.faces:
                if abs(f.t @ o.u) < .999: continue
                x = float((o.c - f.a) @ f.t)
                if abs(abs(float((o.c - f.a) @ f.n)) - o.t / 2) > .012: continue
                x0, x1 = max(0.0, x - o.w / 2), min(f.L, x + o.w / 2)
                if x1 - x0 > .01: f.openings.append((x0, x1, 0.0, o.h, o)); hit += 1
            if hit < 2 and o.wall["kind"] != "partition_glass": s.problems.append(f"door {o.id}: opening found on {hit} side(s) of {o.wall['id']}")

    # ---------------------------------------------------------------- zones and envelope
    def split_room(s, room, parts):
        """replaces a room by zones [(suffix, style, polygon)]; doors and faces look at the zones afterwards"""
        i = s.rooms.index(room); new = []
        for k, st, g in parts:
            for n, p in enumerate(sorted(polys(g), key=lambda p: -p.area)): r = Room(dict(room.d, id=f"{room.id}/{k}{n or ''}", parent=room.id), orient(p, 1.0)); r.style = st; new.append(r)
        s.rooms[i:i + 1] = new; s.by = {r.id: r for r in s.rooms}
        for r in s.rooms: r.doors = []
        s.problems = [p for p in s.problems if not p.startswith(("door ", "wall face "))]; s._doors(); s._faces(); return new

    def envelope_faces(s, kind=None):
        """room side of the envelope as faces: openings = windows (x0, x1, sill, head, window), facade = plan entry"""
        out = []
        for a, b, f in s.glazing():
            if f is None or (kind and f["kind"] != kind): continue
            q = Face(); d = unit(b - a); q.a, q.b, q.t, q.n, q.L = b, a, -d, left(d), float(np.hypot(*(b - a))); q.facade, q.wall, q.column, q.ends, q.room = f, None, None, [0, 0], None
            fa = np.array(f["a"], float); u = unit(np.array(f["b"], float) - fa); q.openings = []
            for w in f.get("windows") or []:
                x = sorted((q.x_of(fa + u * w["s0"]), q.x_of(fa + u * w["s1"])))
                if x[1] > .02 and x[0] < q.L - .02: q.openings.append((x[0], x[1], w.get("sill", 0.0), w.get("head", FAC["n_window_L00"][1]), w))
            q.openings.sort(key=lambda o: o[0]); out.append(q)
        return out

    # ---------------------------------------------------------------- queries
    def faces_of(s, room): return [f for f in s.faces if f.room is room]
    def free(s, rooms):
        """floor area of some rooms without walls and columns"""
        g = unary_union([r.poly.buffer(.002, join_style=2) for r in rooms]); return g.intersection(s.clip).difference(s.mass)
    def items(s, room=None):
        """furniture of the drawn layout: [(layout key, item)]"""
        for k, v in s.layout.items():
            if k.startswith("_") or not isinstance(v, dict): continue
            p = v.get("plan") or next(iter(v.values()), {})
            for i in p.get("items", []): yield k, i

    def glazing(s):
        """segments of the `inner` polygon: [(a, b, facade entry, inside on the left)]"""
        r = ring(s.inner.exterior.coords); out = []
        for i in range(len(r)):
            a, b = np.array(r[i]), np.array(r[(i + 1) % len(r)]); m, d = (a + b) / 2, unit(b - a); best = None
            for f in s.P.get("facade", []):
                fa, fb = np.array(f["a"], float), np.array(f["b"], float); u = unit(fb - fa)
                if abs(u @ d) < .995: continue
                q = abs(float((m - fa) @ left(u))); x = float((m - fa) @ u)
                if q < .8 and -.5 < x < math.dist(fa, fb) + .5 and (best is None or q < best[0]): best = (q, f)
            out.append((a, b, best[1] if best else None))
        return out
