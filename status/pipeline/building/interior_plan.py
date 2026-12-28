"""Topology of one storey for the interior shell: wall mass, openings, wall faces with the room they look at.

Everything comes from data/plan (merged by plantools.load_level), data/offices.json and data/levels.json; nothing is copied into code.
Rings are oriented with the solid on the left, so the room is on the right of every face (same rule as meshkit.Part.sides).
"""
import json, math, os, struct, sys
from pathlib import Path
import numpy as np
from shapely.geometry import LineString, MultiPolygon, Point, Polygon, box
from shapely.geometry.polygon import orient
from shapely.ops import unary_union

for q in ("lib", "plan", "building", "shell"):
    if str(Path(__file__).resolve().parents[1] / q) not in sys.path: sys.path.insert(0, str(Path(__file__).resolve().parents[1] / q))
from plain import plain  # noqa: E402
from plans import HOME, OWN, ROOT, ceiling, levels, plans, pt  # noqa: E402        ROOT = the building (SHOWCASE_ROOT), HOME = status/: code and library
from meshkit import triangulate  # noqa: E402

LEVELS = json.loads((ROOT / "data/levels.json").read_text())
LV = {l["id"]: l for l in levels()}
ORDER = [l["id"] for l in LEVELS["levels"]]
SLAB, CEIL = LEVELS["slab"], LEVELS["ceiling"] if OWN or not os.environ.get("SHOWCASE_LEVEL") else ceiling(os.environ["SHOWCASE_LEVEL"])      # other buildings: every storey has a process and a ceiling of its own (interior.py)
LAP = .002          # everything ends at the polygon P["inner"], the room side of the envelope; 2 mm more keep faces of both sides from being coplanar
FIN = .012          # floor finish on top of the concrete (concrete top lies 12 mm lower)
OUT = ("balcony_shared", "balcony_assigned", "terrace")
COMMON = ("corridor", "lobby")
WET = ("wc_m", "wc_f", "wc_acc")
OPEN_UP = ("stairs", "shaft", "lift")      # rooms without a ceiling
WALL_KINDS = ("core", "mamad", "demising", "partition", "partition_glass", "wc", "ext_solid", "parapet", "shaft")

unit = lambda v: np.asarray(v, float) / max(1e-12, float(np.hypot(*v)))
right = lambda d: np.array([d[1], -d[0]])
left = lambda d: np.array([-d[1], d[0]])


def polys(g):
    if g is None or g.is_empty: return []
    if g.geom_type == "Polygon": return [g]
    return [q for q in getattr(g, "geoms", []) if q.geom_type == "Polygon" and q.area > 1e-9]


def mitre(g, d):
    return g.buffer(d, join_style=2, mitre_limit=4)


def clean(g, tol=.004, close=.008):
    """closes gaps up to 2 x `close`, drops slivers and removes steps below `tol`; corners keep their place"""
    g = mitre(mitre(mitre(g, close), -close - tol), tol)
    out = []
    for p in polys(g):
        s = orient(p.simplify(tol, preserve_topology=True), 1.0)
        out.append(s)
    return MultiPolygon(out) if len(out) != 1 else out[0]


def tri(poly):
    """triangles of a polygon without empty ones -> vertices, indices (counter-clockwise)"""
    v, t = triangulate(ring(poly.exterior.coords), [ring(h.coords) for h in poly.interiors])
    if not len(t): return v, t
    a = (v[t[:, 1], 0] - v[t[:, 0], 0]) * (v[t[:, 2], 1] - v[t[:, 0], 1]) - (v[t[:, 1], 1] - v[t[:, 0], 1]) * (v[t[:, 2], 0] - v[t[:, 0], 0]); t = t.copy(); t[a < 0] = t[a < 0][:, ::-1]; e = np.max([np.hypot(*(v[t[:, i]] - v[t[:, (i + 1) % 3]]).T) for i in range(3)], 0); return v, t[np.abs(a) > 3e-5 * e]      # thinner than 30 um: nothing left in single precision


def ring(cs):
    r = [tuple(map(float, c[:2])) for c in cs]
    return r[:-1] if len(r) > 1 and math.dist(r[0], r[-1]) < 1e-9 else r


def rings(p):
    p = orient(p, 1.0)
    return [ring(p.exterior.coords)] + [ring(i.coords) for i in p.interiors]


def rect(c, u, x0, x1, y0, y1):
    """rectangle in the frame (u, left(u)) around c"""
    n = left(u)
    return Polygon([c + u * x + n * y for x, y in ((x0, y0), (x1, y0), (x1, y1), (x0, y1))])


def asset_tris(id, lod, root=ROOT):
    """[(material, corners [n, 3, 3] in glTF axes)] of a door or furniture model (catalogue id or path below the root) in one level of detail"""
    f = next((p for p in (Path(root) / id, ROOT / id, ROOT / f"assets/furniture/{id}.glb") if p.is_file()), None); out = []
    if f is None: return out
    b = plain(f).read_bytes(); n = struct.unpack("<I", b[12:16])[0]; g = json.loads(b[20:20 + n]); bin = b[28 + n:]; A = g["accessors"]
    get = lambda i, t, k: np.frombuffer(bin, t, A[i]["count"] * k, g["bufferViews"][A[i]["bufferView"]].get("byteOffset", 0) + A[i].get("byteOffset", 0)).reshape(-1, k)
    for nd in g["nodes"]:
        if "mesh" not in nd or lod not in (nd.get("name") or lod): continue
        for p in g["meshes"][nd["mesh"]]["primitives"]:
            v = p["attributes"]["POSITION"]
            if A[v]["componentType"] == 5126: out.append((g["materials"][p["material"]]["name"], get(v, "<f4", 3)[get(p["indices"], {5121: "<u1", 5123: "<u2", 5125: "<u4"}[A[p["indices"]]["componentType"]], 1).ravel()].reshape(-1, 3, 3)))
    return out


def offices():
    """{office id: index}, provisional numbering (level by level, room by room) until data/offices.json exists"""
    f = ROOT / "data/offices.json"
    if f.exists():
        O = json.loads(f.read_text()); O = O if isinstance(O, list) else O.get("offices", list(O.values()))
        return {o["id"]: int(o["index"]) for o in O}, {o["id"]: o for o in O}, True
    ix, k = {}, 0
    for lv in ORDER:
        src = LV[lv]["plan"]
        if LV[lv]["role"] not in ("office", "ground"): continue
        try: P = pt.load_level(src)
        except Exception: continue
        for r in sorted((r for r in P["rooms"] if r["kind"] == "office"), key=lambda r: r["id"]):
            k += 1; ix[r["id"].replace(src, lv, 1)] = k
    return ix, {}, False


def default_layout(L, layouts, key):
    """layout that office `key` shows by default, out of the contents of data/layouts/Lxx.json"""
    return (layouts.get(key) or {}).get((L.off.get(key) or {}).get("layout_default") or "plan") or {}


class Room:
    def __init__(s, r, poly, office):
        s.id, s.kind, s.poly, s.office, s.d = r["id"], r["kind"], poly, office, r
        s.role = None

    def __repr__(s): return f"<{s.id} {s.kind} {s.role or ''} {s.poly.area:.1f}m2>"


class Opening:
    """hole in a wall: c = centre on the wall's middle, u = along, n = left(u), w, t (as built), h, sill, rooms at the -n and the +n side"""
    pass


class Face:
    """vertical wall face p -> q (room on the right) with notches [(s0, s1, z0, z1, opening)] that looks at `room` (None = outside)"""
    __slots__ = ("p", "q", "d", "n", "L", "room", "notch", "s0", "ring", "i", "corner0", "corner1", "skip")


class Level:
    def __init__(s, level):
        s.level, s.src = level, LV[level]["plan"]
        s.P = P = pt.load_level(s.src)
        s.role = LV[level]["role"]; s.ffl, s.h = LV.get(s.src, LV[level])["ffl"], LV.get(s.src, LV[level])["h"]
        s.top = s.h - SLAB                              # underside of the slab above
        s.problems, s.notes = [], []
        s.shell = not (ROOT / f"data/plan/{s.src}.json").exists()
        if s.shell: s.problems.append(f"data/plan/{s.src}.json is missing: only the shell shared by floors 2-10 was built")
        s.ix, s.off, s.final_ix = offices()
        s.inner = Polygon(P.get("inner") or P["outline"]); s.outline = Polygon(P["outline"])
        s._rooms(); s._mass(); s._openings(); s._faces()

    # ------------------------------------------------------------------ rooms
    def office_of(s, r):
        o = r["id"] if r["kind"] == "office" else r.get("office")
        if not o: return 0
        o = o.replace(s.src, s.level, 1)                      # a storey that shares the plan of another one has offices of its own
        if o not in s.ix: s.problems.append(f"office {o} has no index in data/offices.json"); return 0
        return s.ix[o]

    def _rooms(s):
        s.rooms = []
        for r in s.P["rooms"]:
            p = Polygon(r["poly"], r.get("holes") or [])
            if not p.is_valid: s.problems.append(f"room {r['id']}: polygon repaired"); p = max(polys(p.buffer(0)), key=lambda q: q.area)
            s.rooms.append(Room(r, orient(p, 1.0), s.office_of(r)))
        for e in s.P.get("elevators", []):
            s.rooms.append(Room({"id": e["id"], "kind": "lift", "lift": e}, orient(Polygon(e["shaft"]), 1.0), 0))
        s.by_id = {r.id: r for r in s.rooms}
        lift_doors = [Point(np.mean(e["door"], 0)) for e in s.P.get("elevators", []) if e.get("door")]
        for r in s.rooms:
            if r.kind == "lobby":
                n = sum(r.poly.distance(q) < .35 for q in lift_doors)
                x0, y0, x1, y1 = r.poly.bounds
                r.role = "lift" if n >= 2 else "lift1" if n == 1 and r.poly.area < 12 else None
            r.big = r.kind in COMMON and (r.role is None) and r.poly.area > 20

    def room_at(s, p, tol=0.0):
        q = Point(p)
        for r in s.rooms:
            if r.poly.covers(q): return r
        if tol:
            r = min(s.rooms, key=lambda r: r.poly.distance(q))
            if r.poly.distance(q) <= tol: return r
        return None

    # ------------------------------------------------------------------ mass
    def _mass(s):
        P, W, S = s.P, [], []
        s.walls = {}; s.low = []; s.glass = []
        for w in P["walls"]:
            if w["kind"] not in WALL_KINDS: s.problems.append(f"wall {w['id']}: unknown kind {w['kind']}, built as partition")
            g = pt.wall_poly(w)
            if g.is_empty or g.area < 1e-4: s.problems.append(f"wall {w['id']}: no length or thickness, not built"); continue
            s.walls[w["id"]] = w
            if w["kind"] in ("ext_solid", "parapet"): continue                       # envelope: facade team
            if not pt.full_height(w): s.low.append(w); continue
            if w["kind"] == "partition_glass": s.glass.append(w); continue
            W.append(g)
        for q in P["solids"]:
            if q.get("clad"): continue                                               # metal frame of the balcony slot: facade team
            S.append(pt.solid_poly(q))
        s.ext = unary_union([pt.wall_poly(w) for w in P["walls"] if w["kind"] == "ext_solid"] or [Polygon()])
        s.clip = mitre(s.inner, LAP)
        s.mass = clean(unary_union(W + S).intersection(s.clip))
        gap = [p for p in polys(mitre(mitre(s.mass, .0249), -.0249).difference(s.mass)) if p.area > 5e-4]     # no slits below 5 cm between two walls
        for p in gap: b = p.bounds; s.notes.append(f"slit of {2e3 * p.area / p.length:.0f} mm between two walls closed at {[round(v, 2) for v in b[:2]]}")
        if gap: s.mass = clean(unary_union([s.mass] + [mitre(p, .001) for p in gap]))
        s.solids = [(q, pt.solid_poly(q)) for q in P["solids"] if not q.get("clad")]
        s.piers = unary_union([g for q, g in s.solids if q["kind"] == "pier"] or [Polygon()])      # slot piers: all their faces belong to the facade
        s.round = [q for q, g in s.solids if q.get("r") and s.clip.covers(g)]                      # round columns: modelled as cylinders

    # ------------------------------------------------------------------ openings
    def _openings(s):
        s.open = []; s.cubicle_doors = []
        for d in s.P["doors"]:
            w = s.walls.get(d.get("wall"))
            if d.get("leaf") == "cubicle" or (w and w.get("cubicle")): s.cubicle_doors.append(d); continue
            if not w:
                s.problems.append(f"door {d['id']}: wall {d.get('wall')} does not exist, door not built"); continue
            if w["kind"] == "ext_solid": continue
            a, b = np.array(w["a"], float), np.array(w["b"], float); u = unit(b - a); n = left(u)
            c = a + u * float((np.array(d["c"], float) - a) @ u); off = float((np.array(d["c"], float) - a) @ n)
            if abs(off) > .12: s.problems.append(f"door {d['id']}: centre is {off:+.2f} m beside the axis of {w['id']}")
            t, y0, y1 = w["t"], -w["t"] / 2, w["t"] / 2
            g = [q for q in polys(rect(c, u, -d["w"] / 2 + .03, d["w"] / 2 - .03, y0 - .16, y1 + .16).intersection(s.mass))]
            if not g: s.problems.append(f"door {d['id']}: no wall at {np.round(c, 2).tolist()}"); continue
            g = min(g, key=lambda q: q.distance(Point(c)))
            loc = np.array([((np.array(v[:2]) - c) @ u, (np.array(v[:2]) - c) @ n) for v in g.exterior.coords]); lo, hi = loc.min(0), loc.max(0)
            if g.area > .97 * (hi[0] - lo[0]) * (hi[1] - lo[1]): y0, y1 = float(lo[1]), float(hi[1])
            o = Opening(); o.d, o.id, o.kind, o.w, o.h, o.sill, o.wall = d, d["id"], d["kind"], float(d["w"]), float(d["h"]), 0.0, w
            o.u, o.n, o.t = u, n, y1 - y0; o.c = c + n * (y0 + y1) / 2
            if o.h > CEIL - .05: s.problems.append(f"door {o.id}: height {o.h} does not fit under the ceiling"); o.h = CEIL - .05
            o.poly = rect(o.c, u, -o.w / 2, o.w / 2, -o.t / 2, o.t / 2); o.cut = rect(o.c, u, -o.w / 2, o.w / 2, -o.t / 2 - .012, o.t / 2 + .012)
            o.rm, o.rp = (s.room_at(o.c + n * k * (o.t / 2 + .12), .12) for k in (-1, 1))
            if o.rm is o.rp and o.rm is not None and not o.rm.kind == "lift": s.notes.append(f"door {o.id}: {o.rm.id} on both sides")
            s.open.append(o)
        # two openings that touch leave a sliver of wall between them: join them on the shared line
        for i, o in enumerate(s.open):
            for q in s.open[i + 1:]:
                if q.wall is o.wall and o.w and abs(float((q.c - o.c) @ o.u)) - (o.w + q.w) / 2 < -.004: s.problems.append(f"doors {o.id} and {q.id} overlap")

    # ------------------------------------------------------------------ faces
    def _split(s, p, d, L):
        """[(s0, s1, room | None)] along the face, 12 mm in front of it"""
        n = right(d); a, b = p + n * .012, p + n * .012 + d * L; ln = LineString([a, b]); iv = []
        for r in s.rooms:
            if r.poly.distance(ln) > 1e-6: continue
            g = ln.intersection(r.poly)
            for q in getattr(g, "geoms", [g]):
                if q.geom_type != "LineString" or q.length < 1e-3: continue
                t = sorted(float((np.array(c) - a) @ d) for c in q.coords); iv.append([t[0], t[-1], r])
        iv.sort(key=lambda t: t[0]); out = []
        for q in iv:                                                                 # no overlaps
            if out and q[0] < out[-1][1]: q[0] = out[-1][1]
            if q[1] - q[0] > 1e-3: out.append(q)
        if not out: return [[0.0, L, None]]
        out2 = []; cur = 0.0
        for k, q in enumerate(out):
            gap = q[0] - cur
            if gap > .05: out2.append([cur, q[0], None])
            else: q[0] = cur if not out2 else (cur + q[0]) / 2
            if out2 and gap <= .05: out2[-1][1] = q[0]
            out2.append(q); cur = q[1]
        if L - cur > .05: out2.append([cur, L, None])
        else: out2[-1][1] = L
        return out2

    def _faces_again(s):
        s.problems = [p for p in s.problems if "looks at no room" not in p]; s._faces()
        for o in s.open: o.rm, o.rp = (s.room_at(o.c + o.n * k * (o.t / 2 + .12), .12) for k in (-1, 1))

    def _faces(s):
        s.faces = []; miss = 0
        s.rings = []
        for p in polys(s.mass):
            for r in rings(p): s.rings.append(np.array(r))
        inside = s.inner.buffer(-.02); own = mitre(s.piers, .004); rnd = unary_union([mitre(Point(q["c"]).buffer(q["r"] + .002), 0) for q in s.round] or [Polygon()])
        for k, r in enumerate(s.rings):
            m = len(r)
            for i in range(m):
                a, b = r[i], r[(i + 1) % m]; L = float(math.dist(a, b))
                if L < 1e-4: continue
                d = (b - a) / L; ln = LineString([a, b])
                cuts = []
                for o in s.open:
                    if abs(d @ o.u) < .999 or o.cut.distance(ln) > 1e-6: continue
                    q0 = float((o.c - a) @ d)
                    if abs(abs(float((o.c - a) @ right(d))) - o.t / 2) > .011: continue
                    lo, hi = max(0.0, q0 - o.w / 2), min(L, q0 + o.w / 2)
                    if hi - lo > .005: cuts.append((lo, hi, o.sill, o.h, o))
                for s0, s1, rm in s._split(a, d, L):
                    f = Face(); f.p, f.q, f.d, f.n, f.L, f.s0 = a + d * s0, a + d * s1, d, right(d), s1 - s0, s0
                    m2 = Point((f.p + f.q) / 2 - f.n * .001); f.skip = own.covers(m2) or rnd.covers(m2)
                    f.room, f.ring, f.i = rm, k, i; f.corner0, f.corner1 = s0 < 1e-6, s1 > L - 1e-6
                    f.notch = [(max(lo, s0) - s0, min(hi, s1) - s0, z0, z1, o) for lo, hi, z0, z1, o in cuts if min(hi, s1) - max(lo, s0) > .005]
                    if rm is None and f.L > .08 and inside.contains(m3 := Point((f.p + f.q) / 2 + f.n * .03)) and (OWN or not any(pt.wall_poly(w).distance(m3) < .03 for w in s.glass)): miss += 1; s.problems.append(f"wall face {np.round(f.p, 2).tolist()} -> {np.round(f.q, 2).tolist()} looks at no room")
                    s.faces.append(f)

    # ------------------------------------------------------------------ helpers for the generators
    def faces_of(s, room): return [f for f in s.faces if f.room is room]

    def group(s, rooms, grow=.004):
        """free floor area of several rooms joined over their open sides, without columns and walls, including the half of the door openings between them"""
        g = mitre(unary_union([mitre(r.poly, grow) for r in rooms]), -grow)
        return g.difference(s.mass)
