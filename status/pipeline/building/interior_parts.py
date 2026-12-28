"""Walls, skirting, floors, slab, ceilings and wall cladding of one storey (called by interior.py)."""
import json, math, zlib
import numpy as np
from shapely.geometry import LineString, MultiPolygon, Point, Polygon, box
from shapely.ops import unary_union
from interior_plan import *
from meshkit import Kit

GAP = .012           # shadow gap between ceiling boards and walls
SOFT = CEIL + .05    # upper end of the visible board edges
TOP = CEIL + .17     # closing plate above the ceilings = top of the blind pocket = top of the walls in part "walls"
POCKET = .19         # width of the blind pocket behind the glazing
MARGIN = .30         # plain gypsum margin around the acoustic field
MATS = {k: v for k, v in json.loads((ROOT / "data/materials.json").read_text()).items()}
pick = lambda *ids: next((i for i in ids if i in MATS), ids[-1])
STONE, SLATS, JOINT = pick("bld_stone_wall", "stone_beige"), pick("bld_slat_walnut", "wood_walnut"), pick("bld_joint_dark", "metal_black")      # same finishes as the lobby on the ground floor
CH = .005            # bevel of outer wall corners
Z0 = -.02            # walls and finishes start a little inside the concrete
rnd = lambda *k: zlib.crc32(repr(tuple(round(float(v), 2) if not isinstance(v, str) else v for v in k)).encode()) / 2 ** 32

# room kind -> wall material, tint, skirting (material, height, thickness)
SKIRT_OFFICE, SKIRT_COMMON = ("skirting", .08, .012), ("bronze_dark", .07, .008)
WALL = {"office": ("plaster_white", None, SKIRT_OFFICE), "corridor": ("paint_warm", None, SKIRT_COMMON), "lobby": ("paint_warm", None, SKIRT_COMMON),
        "lift_lobby": (JOINT, None, None), "mamad": ("plaster_white", None, ("skirting", .08, .01)), "stairs": ("plaster_white", None, ("terrazzo", .09, .012)),
        "wet": ("tile_wc_wall", None, None), "utility": ("plaster_white", None, None), "shaft": ("concrete_light", None, None), "lift": ("concrete_light", None, None),
        "parking": ("concrete_light", None, None)}
BARE = {"mamad": "plaster_white", "parking": "concrete_light"}      # rooms without a hung ceiling -> what the slab above them shows
FLOOR = {"office": "floor_office", "corridor": "porcelain_corridor", "lobby": "porcelain_corridor", "mamad": "vinyl_light", "stairs": "terrazzo", "wet": "tile_wc_floor", "utility": "concrete_polished", "parking": "concrete_polished",
         "balcony_shared": "deck_porcelain", "balcony_assigned": "deck_porcelain", "terrace": "deck_porcelain"}


def skew(u, v):
    """angle between two directions modulo 90 degrees"""
    return abs((math.degrees(math.atan2(u[1], u[0]) - math.atan2(v[1], v[0])) + 45) % 90 - 45)


def tile_of(mod):
    """ceiling tile that divides a facade module evenly"""
    t = mod / 2 if mod < 1.5 else mod / 4 if mod > 1.9 else .6
    return t if .45 < t < .75 else .6


def style(room):
    if room.role == "lift": return "lift_lobby"
    if getattr(room, "use", None): return room.use                       # shops, halls, meeting rooms of other buildings (interior_public.py)
    return "wet" if room.kind in WET else room.kind if room.kind in WALL else "utility"


class Build:
    def __init__(s, L):
        s.L, s.k, n = L, Kit(), L.level; s.mats = {}; f = ROOT / f"data/layouts/{L.src}.json"; s.layout = json.loads(f.read_text()) if f.exists() else {}
        s.floor, s.slab, s.walls, s.ceil, s.lights, s.core = (s.k.part(f"{n}/{q}") for q in ("floor", "slab", "walls", "ceiling", "lights", "core"))
        s.lamps = []                       # emitting surfaces for the lights file
        s.fields = []                      # acoustic fields, 8 mm higher than the gypsum around them
        s.clad = {}                        # face -> [(s0, s1, thickness)] zones covered by panels (skirting stops there, signs move out)
        s._zones()

    # ------------------------------------------------------------------------------------------------ basics
    def on(s, room_or_index):
        """following geometry belongs to this office"""
        o = room_or_index if isinstance(room_or_index, int) else room_or_index.office if room_or_index else 0
        for p in s.k.parts.values(): p.office = o

    def plane(s, part, mat, p, d, poly, uv=(0.0, 0.0), off=0.0, color=None):
        """polygon given in (s, z) on the vertical plane through p along d; the front looks to right(d)"""
        n = right(d); o = np.asarray(p, float) + n * off
        for q in polys(poly):
            v, t = tri(q)
            if not len(t): continue
            part.tris(mat, np.c_[o[0] + d[0] * v[:, 0], o[1] + d[1] * v[:, 0], v[:, 1]], np.c_[v[:, 0] + uv[0], v[:, 1] + uv[1]], t, np.tile((n[0], n[1], 0.0), (len(v), 1)), color)

    def flat(s, part, mat, g, z, up=True, uv_rot=0.0, uv_org=(0, 0), color=None, scale=1.0):
        for q in polys(g):
            if q.area < 1e-6: continue
            v, t = tri(q)
            if not len(t): continue
            c, w = math.cos(uv_rot), math.sin(uv_rot); e = (v - np.asarray(uv_org, float)) * scale
            part.tris(mat, np.c_[v, np.full(len(v), z)], np.c_[e[:, 0] * c + e[:, 1] * w, -e[:, 0] * w + e[:, 1] * c], t if up else t[:, ::-1], np.tile((0, 0, 1.0 if up else -1.0), (len(v), 1)), color)

    def edges(s, part, mat, g, z0, z1, inward=False, keep=None, color=None):
        """vertical faces around a region, looking away from it (inward: into it)"""
        for q in polys(g):
            for r in rings(q):
                r = r[::-1] if inward else r; m = len(r)
                for i in range(m):
                    a, b = np.array(r[i]), np.array(r[(i + 1) % m]); l = float(math.dist(a, b))
                    if l < 1e-4: continue
                    d = (b - a) / l
                    if keep and not keep((a + b) / 2, right(d)): continue
                    u = float(a @ d); n = right(d)
                    part.tris(mat, [(*a, z0), (*b, z0), (*b, z1), (*a, z1)], [(u, z0), (u + l, z0), (u + l, z1), (u, z1)], [[0, 1, 2], [0, 2, 3]], [(n[0], n[1], 0)] * 4, color)

    # ------------------------------------------------------------------------------------------------ regions
    def _zones(s):
        L = s.L; z, back = [], []
        for f in L.P["facade"]:
            if f["kind"] == "punched" or f.get("screen"): continue
            a, b = np.array(f["a"], float), np.array(f["b"], float); u = unit(b - a); n = left(u); D = (f.get("profile") or {}).get("inner", f.get("depth", .225))
            l = float(math.dist(a, b)); z.append(rect(a, u, -.3, l + .3, D - .06, D + POCKET)); back.append((a, u, l, D, f))
        s.pocket = unary_union(z).intersection(L.clip) if z else Polygon()
        s.back = back
        up = [r.poly for r in L.rooms if r.kind in OPEN_UP]
        s.no_lid = unary_union([mitre(p, .001) for p in up]) if up else Polygon()
        s.shelter = unary_union([r.poly for r in L.rooms if r.kind in BARE] or [Polygon()])
        s.common = [r for r in L.rooms if r.kind in COMMON and r.role != "hall"]; s.public = None

    def half_openings(s, room):
        """parts of the door openings whose floor belongs to this room"""
        out = []
        for o in s.L.open:
            if getattr(o, "glass", False): continue                      # door in a glass wall: the floor goes through under it
            for r, q, y0, y1 in ((o.rm, o.rp, -o.t / 2 - .006, 0), (o.rp, o.rm, 0, o.t / 2 + .006)):
                if r is room: out.append(rect(o.c, o.u, -o.w / 2, o.w / 2, y0, y1 if (q is not None and q.kind != "lift") else (o.t / 2 if y1 else 0) if y0 else o.t / 2))
                if r is room and (q is None or q.kind == "lift"): out.append(rect(o.c, o.u, -o.w / 2, o.w / 2, -o.t / 2 - .006 * (r is o.rm), o.t / 2 + .006 * (r is o.rp)))
        return out

    def area_of(s, rooms):
        """floor area of rooms: free of walls and columns, with their halves of the door openings and the lap under the glazing"""
        L = s.L; rooms = rooms if isinstance(rooms, (list, tuple)) else [rooms]
        g = unary_union([mitre(r.poly, .004) for r in rooms]); g = mitre(mitre(g, .006), -.010)
        rim = L.clip.difference(L.inner); g = g.union(mitre(g, LAP + .002).intersection(mitre(rim, .001)))
        g = g.difference(L.mass)
        doors = [q for r in rooms for q in s.half_openings(r)]
        if doors: g = unary_union([g] + doors)
        g = mitre(mitre(g, .001), -.001)
        return MultiPolygon([p for p in polys(g) if p.area > .004])

    # ------------------------------------------------------------------------------------------------ walls
    def corners(s):
        """bevel at every outer corner between two faces that somebody can see, {(ring, vertex): size}"""
        L = s.L; s.ch = {}; by = {}
        for f in L.faces: by.setdefault((f.ring, f.i), []).append(f)
        for v in by.values(): v.sort(key=lambda f: f.s0)
        s.face_by = by
        for k, r in enumerate(L.rings):
            m = len(r)
            for i in range(m):
                A, B = by.get((k, (i - 1) % m)), by.get((k, i))
                if not A or not B: continue
                a, b = A[-1], B[0]
                if a.room is None or b.room is None or min(a.L, b.L) < .05: continue
                if any(x.room.kind in ("shaft", "lift") or x.skip for x in (a, b)): continue
                if a.d[0] * b.d[1] - a.d[1] * b.d[0] < .3: continue
                if any(n[1] > a.L - .03 for n in a.notch) or any(n[0] < .03 for n in b.notch): continue
                s.ch[(k, i)] = CH

    def wall_faces(s):
        L = s.L; s.corners()
        for f in L.faces:
            r = f.room; m = len(L.rings[f.ring])
            if f.skip: continue
            if r is None:                                                        # ends at the glazing, seen through it from outside
                if f.L > .02 and L.ext.distance(LineString([f.p + f.d * .01, f.q - f.d * .01])) > .004: s.on(0); s.plane(s.walls, "plaster_white", f.p, f.d, box(0, Z0, f.L, TOP), (float(f.p @ f.d), 0))
                continue
            st = style(r); mat, tint, _ = WALL[st]; s.on(r)
            a = s.ch.get((f.ring, f.i), 0) if f.corner0 else 0; b = f.L - (s.ch.get((f.ring, (f.i + 1) % m), 0) if f.corner1 else 0)
            u0 = -f.L / 2 if st == "wet" else float(f.p @ f.d)
            g = box(a, Z0, b, TOP)
            for lo, hi, z0, z1, o in f.notch: g = g.difference(box(lo if lo > a + 1e-6 else a - 1, z0 - 1 if z0 <= 0 else z0, hi if hi < b - 1e-6 else b + 1, z1))
            s.plane(s.walls, mat, f.p, f.d, g, (u0, 0), color=tint)
            if r.kind in OPEN_UP or r.kind in BARE: s.plane(s.ceil, mat, f.p, f.d, box(a, TOP, b, L.top), (u0, 0), color=tint)
        # bevels, shaded round
        for (k, i), c in s.ch.items():
            r = L.rings[k]; m = len(r); A, B = s.face_by[(k, (i - 1) % m)][-1], s.face_by[(k, i)][0]; v = r[i]; p, q = v - A.d * c, v + B.d * c
            mat, tint, _ = WALL[style(A.room)]; s.on(A.room); u = float(p @ A.d)
            for part, z0, z1 in ((s.walls, Z0, TOP), (s.ceil, TOP, L.top)):
                if part is s.ceil and not (A.room.kind in OPEN_UP or A.room.kind in BARE): continue
                part.tris(mat, [(*p, z0), (*q, z0), (*q, z1), (*p, z1)], [(u, z0), (u + c * 1.4, z0), (u + c * 1.4, z1), (u, z1)], [[0, 1, 2], [0, 2, 3]], [(*A.n, 0), (*B.n, 0), (*B.n, 0), (*A.n, 0)], tint)
        s.on(0)
        # jambs and heads of the openings (behind the door frames)
        for o in L.open:
            if getattr(o, "glass", False): continue
            mat = "concrete_light" if o.kind in ("elevator", "shelter") else "plaster_white"
            for k in (-1, 1):
                c = o.c + o.u * k * o.w / 2; d = -o.n * k                    # the opening is on the right
                if L.mass.distance(Point(c + o.u * k * .01)) > .001 or any(q is not o and q.cut.covers(Point(c + o.u * k * .01)) for q in L.open): continue      # wall ends or the next opening begins here
                p = c - d * o.t / 2; s.plane(s.walls, mat, p, d, box(0, Z0, o.t, o.h), (0, 0))
            for k in (-1, 1):                                                    # a cross wall that reaches into the opening shows its end
                g = LineString([o.c - o.u * o.w / 2 + o.n * k * (o.t / 2 + .006), o.c + o.u * o.w / 2 + o.n * k * (o.t / 2 + .006)]).intersection(L.mass); d = o.u * k; p = o.c + o.n * k * o.t / 2
                for q in getattr(g, "geoms", [g]):
                    if q.geom_type == "LineString" and q.length > .003: a, b = sorted(float((np.array(c) - p) @ d) for c in (q.coords[0], q.coords[-1])); s.plane(s.walls, "plaster_white", p, d, box(a, Z0, b, o.h))
            s.flat(s.walls, mat, o.poly, o.h, up=False)
        # section through the walls (seen in the cutaway): concrete grey, light partitions white
        solid = unary_union([pt.wall_poly(w) for w in L.walls.values() if w["kind"] in ("core", "mamad", "shaft") and pt.full_height(w)] + [g for _, g in L.solids])
        cap = []
        for k0, p in enumerate(polys(L.mass)):
            cap.append(p)
        cap = unary_union(cap); s.flat(s.walls, "concrete_light", cap.intersection(solid), TOP); s.flat(s.walls, "plaster_white", cap.difference(solid), TOP)
        s.low_walls()

    def low_walls(s):
        """walls with an own height (cistern boxing, upstands); toilet cubicles are assets"""
        L = s.L
        for w in L.low:
            if w["kind"] == "parapet" or w.get("cubicle") or w.get("screen"): continue
            h = float(w.get("h", 1.15)); g = mitre(clean(pt.wall_poly(w)), .002).difference(L.mass)
            for p in polys(g):
                if p.area < .01: continue
                rm = L.room_at(p.representative_point().coords[0], .3); s.on(rm)
                mat = WALL[style(rm)][0] if rm else "plaster_white"
                see = lambda m, n: L.mass.distance(Point(m + n * .02)) > .012
                s.edges(s.walls, mat, p, Z0, h - .02, keep=see)
                t = mitre(p, .012).difference(L.mass)                          # ledge: thin stone top with a small overhang
                s.flat(s.walls, "terrazzo", t, h); s.edges(s.walls, "terrazzo", t, h - .02, h, keep=lambda m, n: L.mass.distance(Point(m + n * .02)) > .012)
                s.flat(s.walls, "terrazzo", t.difference(p), h - .02, up=False)
        s.on(0)

    # ------------------------------------------------------------------------------------------------ skirting
    def outer_skirting(s):
        """the outer walls themselves are built by the facade; skirting on their room side between the windows"""
        L = s.L
        for f in L.P["facade"]:
            if f["kind"] != "punched" or f.get("screen"): continue
            a, b = np.array(f["a"], float), np.array(f["b"], float); u = unit(b - a); n = left(u); D = f["profile"]["inner"]; l = float(math.dist(a, b)); g = LineString([a + n * (D + .02), b + n * (D + .02)]).intersection(L.inner).difference(mitre(L.mass, .021))
            for w in f.get("windows", []): g = g.difference(rect(a, u, w["s0"], w["s1"], D - .1, D + .1))
            if not OWN: g = g.difference(unary_union([Polygon(h) for h in (L.P.get("slab") or {}).get("holes", [])] or [Polygon()]))      # stairs at the outer wall: no floor there
            for q in getattr(g, "geoms", [g]):
                if q.geom_type != "LineString" or q.length < .03: continue
                m = q.interpolate(.5, normalized=True); r = L.room_at((m.x, m.y), .05); sk = WALL[style(r)][2] if r else None
                if not sk: continue
                mat, h, t = sk; s.on(r); x = sorted(float((np.array(c) - a) @ u) for c in q.coords); x0, x1 = x[0] - (.02 if x[0] > .3 else 0), x[-1]; P = lambda q_, y, z: (*(a + u * q_ + n * (D + y)), z); c = min(.004, t / 3); prof = [(t, -.003), (t, h - c), (t - c, h), (0, h)]
                near = lambda q_: L.mass.distance(Point(a + u * q_ + n * (D + .02))) < .03
                x0, x1 = x[0] - (.021 if near(x[0]) else 0), x[-1] + (.021 if near(x[-1]) else 0)
                for (y0, z0), (y1, z1) in zip(prof[:-1], prof[1:]): w = math.hypot(y1 - y0, z1 - z0); s.walls.quad(mat, P(x1, y0, z0), P(x0, y0, z0), P(x0, y1, z1), P(x1, y1, z1), [(-x1, z0), (-x0, z0), (-x0, z0 + w), (-x1, z0 + w)])
                for q_, e in ((x0, 0), (x1, 1)): R = [P(q_, 0, -.003), P(q_, t, -.003), P(q_, t, h), P(q_, 0, h)]; s.walls.quad(mat, *(R if e else R[::-1]))
        s.on(0)

    def round_columns(s):
        """metal-clad round columns: three shells with narrow joints on a dark core; plain concrete in a car park"""
        for q in s.L.round:
            c, r = q["c"], q["r"]; park = next((k for k in s.L.rooms if k.kind == "parking" and k.poly.distance(Point(c)) < r + .05), None); s.on(park or s.L.room_at((c[0] + r + .05, c[1] + r * .2), .3))
            if park: s.walls.cyl(c, r, 0, TOP, "concrete_light", seg=32, top="concrete_light"); s.ceil.cyl(c, r, TOP, s.L.top, "concrete_light", seg=32); continue
            s.walls.cyl(c, r - .010, 0, TOP, "metal_black", seg=40, top="concrete_light"); zz = [.012, 1.02, 2.02, CEIL + .02]; zz = [(0.0, .10)] + [(.106 if i == 0 else a + .003, b - .003) for i, (a, b) in enumerate(zip(zz[:-1], zz[1:]))]
            for z0, z1 in zz: s.walls.cyl(c, r, z0, z1, "steel_clad_column", seg=40, top="steel_clad_column", bottom="steel_clad_column" if z0 else None)

    def over_holes(s, f):
        """stretches of a wall foot above a hole of the slab"""
        if f.room.kind != "stairs": return []
        out = []; ln = LineString([f.p + f.n * .03, f.q + f.n * .03])
        for h in (s.L.P.get("slab") or {}).get("holes", []):
            g = ln.intersection(Polygon(h))
            for q in getattr(g, "geoms", [g]):
                if q.geom_type == "LineString" and q.length > .01: t = sorted(float((np.array(c) - f.p) @ f.d) for c in q.coords); out.append((t[0] - (.05 if t[0] < .06 else 0), t[-1] + (.05 if t[-1] > f.L - .06 else 0)))
        return out

    def skirting(s):
        L = s.L
        for v in s.face_by.values():
            for f in v:
                if f.room is None: continue
                sk = WALL[style(f.room)][2]
                if not sk: continue
                mat, h, t = sk; c = min(.004, t / 3); s.on(f.room); r = L.rings[f.ring]; m = len(r)

                def ext(end):
                    """(mitre per metre of thickness, open end?)"""
                    if (end == 0 and not f.corner0) or (end == 1 and not f.corner1): return 0.0, False
                    g = s.face_by.get((f.ring, (f.i - 1) % m if end == 0 else (f.i + 1) % m))
                    if not g: return 0.0, True
                    g = g[-1] if end == 0 else g[0]; d0, d1 = (g.d, f.d) if end == 0 else (f.d, g.d)
                    a = math.atan2(d0[0] * d1[1] - d0[1] * d1[0], float(d0 @ d1)); k = math.tan(max(-1.2, min(1.2, a / 2)))
                    if g.room is None or WALL[style(g.room)][2] is None: return (k if k < 0 else 0.0), k >= 0
                    return k, False
                cut = sorted([(lo - .046, hi + .046) for lo, hi, z0, z1, o in f.notch if z0 <= 0] + [(a - .001, b + .001) for a, b, _ in s.clad.get(id(f), [])] + s.over_holes(f))
                iv, x = [], 0.0
                for lo, hi in cut:
                    if lo - x > .02: iv.append((x, lo))
                    x = max(x, hi)
                if f.L - x > .02: iv.append((x, f.L))
                for a, b in iv:
                    (e0, o0) = ext(0) if a < 1e-6 else (0.0, True); (e1, o1) = ext(1) if b > f.L - 1e-6 else (0.0, True)
                    P = lambda q, off, z: (*(f.p + f.d * q + f.n * off), z)
                    prof = [(t, -.003), (t, h - c), (t - c, h), (0, h)]; u = float(f.p @ f.d)
                    for (y0, z0), (y1, z1) in zip(prof[:-1], prof[1:]):
                        A, B, C, D = P(a - e0 * y0, y0, z0), P(b + e1 * y0, y0, z0), P(b + e1 * y1, y1, z1), P(a - e0 * y1, y1, z1)
                        w = math.hypot(y1 - y0, z1 - z0); s.walls.quad(mat, A, B, C, D, [(u + a, z0), (u + b, z0), (u + b, z0 + w), (u + a, z0 + w)])
                    for q, op, sg in ((a, o0, 0), (b, o1, 1)):
                        if not op: continue
                        R = [P(q, y, z) for y, z in [(0, -.003)] + prof]; T = [[0, i, i + 1] for i in range(1, 4)]
                        nn = f.d * (1 if sg else -1); A = np.array(R)
                        if np.cross(A[1] - A[0], A[2] - A[0]) @ np.array([*nn, 0]) < 0: T = [x[::-1] for x in T]
                        s.walls.tris(mat, R, [(y, z) for y, z in [(0, 0)] + prof], T, np.tile((*nn, 0), (5, 1)))
        s.on(0)

    # ------------------------------------------------------------------------------------------------ floors
    def floors(s):
        L = s.L; done = []
        # corridor and lobbies as one stone floor: dark frame along the walls, brass line, tiles centred on the long axis
        C = s.area_of(s.common); C = MultiPolygon([p for p in polys(C)])
        s.on(0)
        for p in polys(C):
            big = p.area > 14
            w = .24 if big else .16
            inn = mitre(unary_union([mitre(r.poly, .004) for r in s.common]).difference(L.mass), -.010).intersection(p); inn = mitre(inn, -w + .006); inn = mitre(mitre(inn, -.25), .25)
            f0 = MultiPolygon([q for q in polys(inn) if q.area > .5]); f1 = mitre(f0, -.010)
            x0, y0, x1, y1 = p.bounds; hub = s.axis_of(p)
            s.flat(s.floor, "porcelain_corridor", f1, 0, uv_org=hub)
            s.flat(s.floor, "gold_brushed", f0.difference(f1), 0)
            s.flat(s.floor, "bld_int_border", p.difference(f0), 0, uv_org=hub)
        for r in L.rooms:
            if r in s.common or r.kind in ("shaft", "lift") or r.kind in OUT: continue
            g = s.area_of(r); s.on(r)
            holes = s.holes_of(r)
            if holes is not None: g = g.difference(holes)
            st = style(r); mat = FLOOR.get(st if st == "wet" or getattr(r, "use", None) else r.kind, "concrete_polished")
            x0, y0, x1, y1 = r.poly.bounds; org = (0, 0) if r.kind == "office" else ((x0 + x1) / 2, (y0 + y1) / 2)
            s.flat(s.floor, mat, g, 0, uv_org=org)
        s.on(0); s.thresholds()

    def axis_of(s, p):
        """origin of the tile pattern: a tile (1.2 m) is centred on the axis of the largest straight stretch"""
        R = rect_cover(p)
        if not R: return p.centroid.coords[0]
        x0, y0, x1, y1 = R[0]; cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
        return (cx, cy - .6) if x1 - x0 > y1 - y0 else (cx - .6, cy)

    def holes_of(s, r):
        h = [Polygon(q) for q in (s.L.P.get("slab") or {}).get("holes", [])]; h = [q for q in h if q.intersects(r.poly)]
        return unary_union(h) if h else None

    def thresholds(s):
        """stainless strip under the leaf where two floor finishes meet"""
        L = s.L
        fin = lambda r: None if r is None else FLOOR.get("wet" if r.kind in WET else r.kind)
        for o in L.open:
            if o.rm is None or o.rp is None or "lift" in (o.rm.kind, o.rp.kind) or fin(o.rm) == fin(o.rp) or o.d.get("leaf") == "cupboard": continue
            if "utility" in (o.rm.kind, o.rp.kind) and min(o.rm.poly.area, o.rp.poly.area) < 1.5: continue
            t, h, c = .022, .003, .002; P = lambda x, y, z: (*(o.c + o.u * x + o.n * y), z); w = o.w / 2 - .001
            for (y0, z0), (y1, z1) in (((-t, .0002), (-t + c, h)), ((-t + c, h), (t - c, h)), ((t - c, h), (t, .0002))):
                s.floor.quad("alu_silver", P(-w, y0, z0), P(w, y0, z0), P(w, y1, z1), P(-w, y1, z1))

    # ------------------------------------------------------------------------------------------------ slab
    def slabs(s):
        """concrete between the envelope faces; balconies, terrace and the zone of the glazing belong to the facade"""
        L = s.L; s.on(0); S = L.clip; H = [Polygon(h) for h in (L.P.get("slab") or {}).get("holes", [])]; body = S.difference(unary_union(H)) if H else S
        s.flat(s.slab, "concrete_light", body, -FIN); s.flat(s.slab, "ceiling_slab", body, -SLAB, up=False); s.edges(s.slab, "concrete_light", S, -SLAB, -FIN)
        for h in H:                                                            # faces of the holes look into the hole
            r = L.room_at(h.representative_point().coords[0]); h = h if OWN else unary_union([h, mitre(h, .002).difference(L.inner)])      # at an outer wall behind the plaster of the storey below, which reaches up to this floor
            s.edges(s.slab, WALL[style(r)][0] if r else "concrete_light", h, -SLAB, 0.0, inward=True)

    # ------------------------------------------------------------------------------------------------ ceilings
    def ceilings(s):
        L = s.L; s.on(0)
        lid = mitre(L.clip, 0).difference(s.no_lid).difference(s.shelter)
        bare = [] if OWN else [g for g in [s.pocket] + [r.poly for r in L.rooms if r.kind == "utility" and r.poly.area <= 3] if not g.is_empty]
        for g in [lid.intersection(g) for g in bare] + [lid.difference(unary_union(bare)) if bare else lid]:      # cut where it can be seen: only that has a place in the light map, and the rest of a face goes on into the place of other surfaces
            s.flat(s.ceil, "ceiling_gypsum", g, TOP, up=False, color=(.8, .8, .8, 1))
        s.flat(s.ceil, "ceiling_gypsum", lid, TOP + .02); s.edges(s.ceil, "ceiling_gypsum", lid, TOP, TOP + .02)
        for r in L.rooms:
            if r.kind == "office": s.on(r); s.office_ceiling(r)
        s.on(0); s.common_ceiling()
        for r in L.rooms:
            s.on(r)
            if r.kind in BARE: s.flat(s.ceil, BARE[r.kind], mitre(r.poly, .002), L.top - .004, up=False)
            elif r.kind in WET or (r.kind == "utility" and r.poly.area > 3): s.board(mitre(r.poly.difference(L.mass), -GAP), "ceiling_gypsum")
        s.on(0)
        if s.public: s.public.ceilings(s)

    def board_z(s, p):
        """underside of the ceiling boards at a plan point"""
        q = Point(p); return CEIL + .008 if any(g.covers(q) for g in s.fields) else CEIL

    def board(s, g, mat, holes=None):
        if holes is not None: g = g.difference(holes)
        s.flat(s.ceil, mat, g, CEIL, up=False); s.edges(s.ceil, mat, g, CEIL, SOFT)

    def drawn(s, r):
        """full-height partitions of the layout an office shows by default (`layout_default` in offices.json: `plan` = as drawn, another style where nothing is drawn)"""
        return [w for w in default_layout(s.L, s.layout, r.id).get("walls", []) if pt.full_height(w)]

    def grids_of(s, r):
        """facade sides of an office, the longest first, one per direction (mod 90 degrees): [(weight, origin on a mullion axis, unit along the facade, module, run)]"""
        L = s.L; G = []
        for f in L.P["facade"]:
            if f.get("screen"): continue
            a, b = np.array(f["a"], float), np.array(f["b"], float); u = unit(b - a); n = left(u); l = float(math.dist(a, b)); D = (f.get("profile") or {}).get("inner", f.get("depth", .225))
            g = r.poly.boundary.intersection(rect(a, u, 0, l, D - .1, D + .1)); w = g.length * (1.0 if f["kind"] != "punched" else .55)
            if w < .8: continue
            if f["kind"] == "punched" and f.get("windows"):
                c = [(q["s0"] + q["s1"]) / 2 for q in f["windows"]]; mod = float(np.median(np.diff(sorted(c)))) if len(c) > 1 else 2.0; st = c
            else:
                st = f.get("stations") or [0]; mod = float(np.median(np.diff(st))) if len(st) > 2 else 1.36; st = [q for q in st[1:-1]] or st
            mid = float((np.array(g.centroid.coords[0]) - a) @ u); s0 = min(st, key=lambda q: abs(q - mid))
            G.append((w, a + u * s0 + n * (D + (POCKET if f["kind"] != "punched" else 0)), u, mod, f))
        out = []
        for g in sorted(G, key=lambda g: -g[0]):
            if all(skew(g[2], h[2]) > 1.5 for h in out): out.append(g)
        return out

    def zones_of(s, r):
        """parts of an office ceiling with their own tile direction: [(polygon, origin, unit, module)]. The building axes rule; along a slanted facade runs one straight band
        in its direction: as deep as the rooms drawn there (4.6 m without any), as long as no right-angled room of the drawn layout stands in it"""
        if hasattr(r, "zones"): return r.zones
        L = s.L; G = s.grids_of(r); E1 = np.array([1.0, 0.0]); slant = [g for g in G if skew(g[2], E1) > 1.5]; main = next((g[1:4] for g in G if skew(g[2], E1) <= 1.5), None)
        if main is None:                                                        # mullions of the longest straight facade
            f = max((f for f in L.P["facade"] if skew(np.subtract(f["b"], f["a"]), E1) < 1.5 and len(f.get("stations") or []) > 2), key=lambda f: math.dist(f["a"], f["b"]), default=None); c = np.array(r.poly.centroid.coords[0]); main = (c, E1, 1.2)
            if f: a = np.array(f["a"], float); u = unit(np.subtract(f["b"], f["a"]).astype(float)); q = min(f["stations"][1:-1], key=lambda q: abs(q - (c - a) @ u)); main = (a + u * q + left(u) * ((f.get("profile") or {}).get("inner", .225) + POCKET), u, float(np.median(np.diff(f["stations"]))))
        walls = s.drawn(r); P = unary_union([pt.wall_poly(w).buffer(.01, join_style=2) for w in walls] or [Polygon()]); r.cells = cells = polys(mitre(r.poly.difference(L.mass).difference(P), -.04)); rest = r.poly; r.zones = []
        for _, org, u, mod, f in slant:
            a, v = np.array(f["a"], float), unit(np.subtract(f["b"], f["a"]).astype(float)); n = left(v); own, other = [], []
            for c in cells:
                C = ring(orient(c, 1.0).exterior.coords); q = np.array(C) - a; x, y = q @ v, q @ n; w = [0.0, 0.0]
                if c.area > 60: continue                                         # open space takes what the rooms leave
                for d, e in zip(C, C[1:] + C[:1]):
                    k = np.subtract(e, d); l = math.hypot(*k)
                    if l > .9: w[0] += l * (skew(k, v) < 4); w[1] += l * (skew(k, E1) < 4)
                (own if w[0] > w[1] else other).append((x.min(), x.max(), y.min(), y.max()))
            C = np.array(r.poly.exterior.coords) - a; lo, hi = float((C @ v).min()) - 1, float((C @ v).max()) + 1; cuts = sorted((x0, x1) for x0, x1, y0, y1 in other if y0 < 3.0); free, x = [], lo
            for x0, x1 in cuts + [(hi, hi)]:
                if x0 - x > 5: free.append((x, x0))
                x = max(x, x1)
            if not free: continue
            lo, hi = max(free, key=lambda q: (sum(min(q[1], x1) - max(q[0], x0) for x0, x1, _, _ in own if min(q[1], x1) > max(q[0], x0)), q[1] - q[0])); own = [q for q in own if q[0] > lo - .5 and q[1] < hi + .5]; far = [q[3] for q in own]
            for w in walls:                                                      # partitions parallel to the facade
                d = np.subtract(w["b"], w["a"]).astype(float); m = np.add(w["a"], w["b"]) / 2 - a
                if abs(unit(d) @ n) < .06 and np.linalg.norm(d) > 1.9 and 1.5 < m @ n < 9.5 and lo < m @ v < hi: far.append(float(m @ n) + w["t"] / 2 + .05)
            D = max(far, default=4.6); D = max([min([D] + [y0 - .05 for x0, x1, y0, y1 in other if y0 >= 3.0 and min(x1, hi) - max(x0, lo) > .3])] + [q[3] for q in own])
            z = MultiPolygon([p for p in polys(rest.intersection(rect(a, v, lo, hi, -1, D))) if p.area > 7])
            if z.area < 14: continue
            r.zones.append((z, org, u, mod)); rest = rest.difference(z)
        rest = MultiPolygon([p for p in polys(rest) if p.area > .02])
        if not r.zones: r.zones = [(r.poly, *main)]
        elif rest.area > .3: r.zones.append((rest, *main))
        return r.zones

    def office_ceiling(s, r):
        L = s.L; C = r.poly.difference(L.mass); P0 = C.intersection(s.pocket)
        b = mitre(C, -GAP).difference(s.pocket); b = MultiPolygon([p for p in polys(b) if p.area > .02])
        F = Polygon()
        for z, org, u, mod in s.zones_of(r):
            tile = tile_of(mod); fld = mitre(b.intersection(z), -MARGIN); fld = mitre(mitre(fld, -.4), .4); fld = MultiPolygon([p for p in polys(fld) if p.area > 3]); F = F.union(fld); s.fields += polys(fld)
            s.flat(s.ceil, "ceiling_acoustic", fld, CEIL + .008, up=False, uv_rot=math.atan2(u[1], u[0]), uv_org=org, scale=.6 / tile)
            s.edges(s.ceil, "ceiling_gypsum", fld, CEIL, CEIL + .008, inward=True)
        s.flat(s.ceil, "ceiling_gypsum", b.difference(F), CEIL, up=False); s.edges(s.ceil, "ceiling_gypsum", b, CEIL, SOFT)
        # blind pocket: fascia up to the closing plate and a roller
        s.edges(s.ceil, "ceiling_gypsum", b, SOFT, TOP, keep=lambda m, n: s.pocket.distance(Point(m + n * .02)) < 1e-9)
        for a, d, l, D, q in s.back:
            m = a + left(d) * (D + .085); ln = LineString([m, m + d * l]).intersection(mitre(P0, -.0))
            for g in getattr(ln, "geoms", [ln]):
                if g.geom_type == "LineString" and g.length > .5:
                    e0, e1 = (np.array(c) for c in (g.coords[0], g.coords[-1])); w = unit(e1 - e0)
                    s.ceil.tube([(*(e0 + w * .03), TOP - .055), (*(e1 - w * .03), TOP - .055)], .034, "fabric_oat", seg=8, caps=False)

    def common_ceiling(s):
        """gypsum with a flush light line on the axis of every straight stretch; lift lobby with a light joint along the walls"""
        L = s.L; lift = [r for r in s.common if r.role == "lift"]; rest = [r for r in s.common if r.role != "lift"]
        s.lines = []
        U = unary_union([mitre(r.poly, .004) for r in rest]); U = mitre(mitre(U, .006), -.010).difference(L.mass)
        glass = s.pocket
        for p in polys(U):
            if p.area < .3: continue
            g = mitre(p, -GAP).difference(glass); slots = []
            for x0, y0, x1, y1 in rect_cover(p):
                w, h = x1 - x0, y1 - y0
                if max(w, h) < 2.2 or min(w, h) < .9 or max(w, h) / min(w, h) < 1.35: continue
                c = ((x0 + x1) / 2, (y0 + y1) / 2); m = .45
                b = box(x0 + m, c[1] - .03, x1 - m, c[1] + .03) if w > h else box(c[0] - .03, y0 + m, c[0] + .03, y1 - m)
                b = max(polys(b.difference(unary_union([mitre(q, .45) for q in slots]))) or [Polygon()], key=lambda q: q.area)      # ends short of a crossing line
                if b.area < .06 * 1.5 or not g.contains(mitre(b, .1)) or b.intersection(unary_union([mitre(q, 1.6) for q in slots])).area > .6 * b.area: continue      # bays beside a line stay plain
                slots.append(b)
            for b in slots: s.light_strip(b, CEIL + .010, "lamp_common"); s.lines.append(b)
            s.board(g, "ceiling_gypsum", unary_union(slots) if slots else None)
            s.edges(s.ceil, "ceiling_gypsum", g, SOFT, TOP, keep=lambda m, n: s.pocket.distance(Point(m + n * .02)) < 1e-9)
        for r in lift:
            c = r.poly.difference(L.mass); w = .11; g = mitre(c, -w); s.board(g, "ceiling_gypsum")
            band = mitre(c, -.030).difference(mitre(c, -.075))
            s.light_strip(band, CEIL + .045, "lobby_led" if "lobby_led" in s.mats else "lamp_common", lamp=False)
            s.flat(s.ceil, "ceiling_gypsum", c.difference(g).difference(band), CEIL + .045, up=False)
            x0, y0, x1, y1 = c.bounds                                            # emitters of the joint for the lights file
            for a, b in ((np.array(p), np.array(q)) for R in (rings(o)[0] for o in polys(mitre(c, -.052))) for p, q in zip(R, R[1:] + R[:1])):      # a lobby with a narrow place falls into two pieces
                l = float(math.dist(a, b)); d = unit(b - a); s.lamps.append(dict(office=0, c=[*((a + b) / 2), CEIL + .045], size=[l, .045], rot=math.degrees(math.atan2(d[1], d[0])), klm=.6 * l, kind="joint"))

    def light_strip(s, g, z, mat, lamp=True, klm_m=1.5):
        s.flat(s.lights, mat, g, z, up=False)
        if lamp:
            for p in polys(g):
                x0, y0, x1, y1 = p.bounds; w, h = x1 - x0, y1 - y0
                s.lamps.append(dict(office=0, c=[(x0 + x1) / 2, (y0 + y1) / 2, z], size=[max(w, h), min(w, h)], rot=0 if w > h else 90, klm=klm_m * max(w, h), kind="line"))

    # ------------------------------------------------------------------------------------------------ cladding
    def free_iv(s, f, lap):
        """stretches of a face between its openings (frames lap over the edge)"""
        iv, x = [], 0.0
        for lo, hi, z0, z1, o in sorted(f.notch, key=lambda n: n[0]):
            if lo - lap - x > .01: iv.append((x, lo - lap))
            x = max(x, hi + lap)
        if f.L - x > .01: iv.append((x, f.L))
        return iv

    def slab_panel(s, f, x0, x1, z0, z1, t, mat, joint=.003, color=None, shift=True):
        """flat panel t proud of the wall with bevelled edges that form a V joint with its neighbour"""
        if x1 - x0 < .02 or z1 - z0 < .02: return
        P = lambda q, off, z: (*(f.p + f.d * q + f.n * off), z); j = joint
        u = (rnd(f.p[0], f.p[1], x0, z0) * 2.4, rnd(f.p[1], x1, z0, "v") * 2.4) if shift else (float(f.p @ f.d), 0.0); q = lambda a, b: (a + u[0], b + u[1])
        s.walls.quad(mat, P(x0 + j, t, z0 + j), P(x1 - j, t, z0 + j), P(x1 - j, t, z1 - j), P(x0 + j, t, z1 - j), [q(x0 + j, z0 + j), q(x1 - j, z0 + j), q(x1 - j, z1 - j), q(x0 + j, z1 - j)], color=color)
        o = [(x0, z0), (x1, z0), (x1, z1), (x0, z1)]; i = [(x0 + j, z0 + j), (x1 - j, z0 + j), (x1 - j, z1 - j), (x0 + j, z1 - j)]
        c4 = np.array([(.10, .09, .08, .4)] * 2 + [tuple(color or (1, 1, 1, 1))] * 2)   # the bevels run into a dark joint
        for k in range(4):
            a, b, c, d = o[k], o[(k + 1) % 4], i[(k + 1) % 4], i[k]
            s.walls.quad(mat, P(a[0], 0, a[1]), P(b[0], 0, b[1]), P(c[0], t, c[1]), P(d[0], t, d[1]), [q(*a), q(*b), q(*c), q(*d)], color=c4)

    def stone_wall(s, f, t=.010):
        """large stone panels like the lift lobby of the brochure: a course above the door heads, irregular wide and narrow panels below"""
        H = CEIL + .03; lap = .022; heads = sorted({round(n[3], 3) for n in f.notch}); head = (heads[-1] + .012) if heads else 2.30
        iv = s.free_iv(f, lap); s.clad.setdefault(id(f), []).append((0, f.L, t))
        for a, b in iv:                                                          # lower courses
            w = b - a; k = max(1, round(w / .85)); cuts = [a]
            if k == 1: cuts.append(b)
            else:
                q = [.62 + .76 * rnd(f.p[0], f.p[1], a, i) for i in range(k)]; q = np.cumsum(q) / sum(q); cuts += [a + w * v for v in q]
            for i in range(len(cuts) - 1):
                x0, x1 = cuts[i], cuts[i + 1]; r = rnd(x0, x1, f.p[0], "z")
                zz = [0.0, head] if r < .42 else [0.0, 1.17, head] if r < .72 else [0.0, 1.56, head]
                for z0, z1 in zip(zz[:-1], zz[1:]): s.slab_panel(f, x0, x1, z0, z1, t, STONE)
        k = max(1, round(f.L / 1.55)); q = [.7 + .6 * rnd(f.p[0], f.p[1], i, "t") for i in range(k)]; q = np.concatenate([[0], np.cumsum(q) / sum(q)]) * f.L
        for x0, x1 in zip(q[:-1], q[1:]):
            g = [n for n in f.notch if n[3] + .01 > head + .02 and n[0] < x1 and n[1] > x0]
            if not g: s.slab_panel(f, x0, x1, head, H, t, STONE)

    def slat_panel(s, f, x0, x1, z1=None, gaps=(), d=.022, pitch=.060, w=.040, trim=.010, base=.07):
        """walnut battens in front of a dark ground in a bronze frame with a plinth; `gaps` = [(lo, hi, z)] door openings that are left out; returns the thickness"""
        z1 = CEIL - .012 if z1 is None else z1; b0, F = .003, .003 + d; T, ch, W = F + .004, .003, s.walls; P = lambda q, off, z: (*(f.p + f.d * q + f.n * off), z)
        G = box(x0, 0, x1, z1); I = box(x0 + trim, base, x1 - trim, z1 - trim); gaps = [g for g in gaps if g[1] > x0 + .001 and g[0] < x1 - .001]
        for lo, hi, z in gaps: G = G.difference(box(lo, -1, hi, z)); I = I.difference(box(lo - trim, -1, hi + trim, z + trim))
        G, I = (MultiPolygon([q for q in polys(mitre(mitre(g, -.004), .004)) if q.area > 1e-3]) for g in (G, I)); s.plane(W, JOINT, f.p, f.d, I, off=b0, color=(1, 1, 1, .45)); s.plane(W, "bronze_dark", f.p, f.d, G.difference(I), off=T)
        for g, inward in ((G, False), (I, True)):
            for q in polys(g):
                for r in rings(q):
                    for a, b in zip(r, r[1:] + r[:1]):
                        if not inward and a[1] < 1e-6 and b[1] < 1e-6: continue
                        a, b, o = (b, a, b0) if inward else (a, b, 0); W.quad("bronze_dark", P(a[0], o, a[1]), P(b[0], o, b[1]), P(b[0], T, b[1]), P(a[0], T, a[1]))
        xs = sorted({x0 + trim, x1 - trim, *(min(max(v, x0 + trim), x1 - trim) for lo, hi, _ in gaps for v in (lo - trim, hi + trim))}); V, U, N, C = [], [], [], []
        for a, b in zip(xs[:-1], xs[1:]):                                        # own division beside and above the doors: battens end cleanly at their frames
            if b - a < .030: continue
            z0 = max([base] + [z + trim for lo, hi, z in gaps if lo < (a + b) / 2 < hi]); n = max(1, round((b - a) / pitch)); p = (b - a) / n; h = w / 2 * min(1.0, p / pitch)
            prof = np.array([(-h, b0), (-h, F - ch), (-h + ch, F), (h - ch, F), (h, F - ch), (h, b0)]); seg = np.diff(prof, axis=0); ln = np.hypot(*seg.T); per = np.r_[0, np.cumsum(ln)]
            if z1 - trim - z0 < .05: continue
            for i in range(n):
                c = a + (i + .5) * p; u, v = rnd(f.p[0], f.p[1], c, "u") * 1.2, rnd(f.p[0], f.p[1], c, "v") * 1.2; k = 1 - .12 * rnd(c, f.p[1], f.p[0], "k")
                for j in range(5):
                    (qa, oa), (qb, ob) = prof[j], prof[j + 1]; m = f.d * (-seg[j, 1] / ln[j]) + f.n * (seg[j, 0] / ln[j]); V += [P(c + qa, oa, z0), P(c + qb, ob, z0), P(c + qb, ob, z1 - trim), P(c + qa, oa, z1 - trim)]; N += [(*m, 0)] * 4
                    U += [(u + per[j], z0 + v), (u + per[j + 1], z0 + v), (u + per[j + 1], z1 + v), (u + per[j], z1 + v)]; C += [(k, k, k, q) for q in ((.4, 1, 1, .4) if j == 0 else (1, .4, .4, 1) if j == 4 else (1, 1, 1, 1))]
        if V: q = np.arange(len(V) // 4)[:, None] * 4; W.tris(SLATS, V, U, np.concatenate([q + [0, 1, 2], q + [0, 2, 3]], 1).reshape(-1, 3), N, np.array(C))
        s.clad.setdefault(id(f), []).append((x0, x1, F)); return F

    def claddings(s):
        """stone and slats in the lift lobby, a slatted portal around the way to it, slats beside the office entrances"""
        L = s.L; s.on(0); s.portal = {}; lap = .046
        for f in L.faces:
            if f.room is None or f.room.kind not in COMMON or f.L < .12: continue
            glazed = [q for q in f.notch if q[4].kind in ("double", "glass", "sliding") and q[4].h > 2.0]
            if f.room.role == "lift":
                if any(o.kind == "elevator" for *_, o in f.notch) or not glazed: s.stone_wall(f); continue
                e, w = .011, .031                                                # light line beside the stone in both corners, slats in between
                for a in (e, f.L - w): s.plane(s.walls, "lobby_led", f.p, f.d, box(a, 0, a + w - e, CEIL + .03), off=.004)
                t = s.slat_panel(f, w, f.L - w, z1=CEIL + .03, gaps=[(lo - lap, hi + lap, z1 + lap) for lo, hi, _, z1, _ in f.notch]); s.clad[id(f)] = [(0, f.L, t)]; continue
            if any(o.kind == "elevator" for *_, o in f.notch): s.stone_wall(f); continue
            for lo, hi, z0, z1, o in f.notch:
                other = o.rp if o.rm is f.room else o.rm
                if other is None: continue
                iv = s.free_iv(f, .052); lft = [q for q in iv if abs(q[1] - (lo - .052)) < .01]; rgt = [q for q in iv if abs(q[0] - (hi + .052)) < .01]
                if other.role == "lift":                                         # portal around the way to the lifts
                    a, b = (lft[0][0] if lft else lo - lap), (rgt[0][1] if rgt else hi + lap); a, b = max(a, lo - 1.25), min(b, hi + 1.25); s.slat_panel(f, a, b, gaps=[(lo - lap, hi + lap, z1 + lap)])
                elif o.kind == "single" and other.kind == "office":
                    hinge = o.d.get("hinge") or o.d["c"]; side = float((np.array(hinge) - o.c) @ f.d)          # slats on the lock side
                    q = (rgt if side < 0 else lft) or (lft if side < 0 else rgt)
                    if not q: continue
                    q = q[0]; right_side = q[0] > hi; w = min(.56, q[1] - q[0] - .06)
                    if w < .23: continue
                    a = q[0] if right_side else q[1] - w; t = s.slat_panel(f, a, a + w); s.portal[o.id] = (f, a + w / 2, t)
        if s.public: s.public.walls(s)


def rect_cover(p, minarea=1.0):
    """largest axis-parallel rectangles of a (mostly right-angled) polygon, biggest first"""
    P = p.simplify(.02); snap = lambda v: sorted({round(q, 2) for q in v}); C = np.concatenate([np.array(ring(P.exterior.coords))] + [np.array(ring(i.coords)) for i in P.interiors])
    def axis(v):
        out = []
        for q in snap(v):
            if not out or q - out[-1] > .06: out.append(q)
        return np.array(out)
    X, Y = axis(C[:, 0]), axis(C[:, 1]); out = []
    if len(X) < 2 or len(Y) < 2 or len(X) > 60 or len(Y) > 60: return out
    from shapely.prepared import prep
    g = prep(mitre(p, .065)); M = np.array([[g.contains(box(X[i], Y[j], X[i + 1], Y[j + 1])) for i in range(len(X) - 1)] for j in range(len(Y) - 1)], bool)
    for _ in range(8):
        best = (0,)
        for j0 in range(len(Y) - 1):
            row = np.ones(len(X) - 1, bool)
            for j1 in range(j0, len(Y) - 1):
                row &= M[j1]
                if not row.any(): break
                i = 0
                while i < len(row):
                    if not row[i]: i += 1; continue
                    k = i
                    while k < len(row) and row[k]: k += 1
                    a = (X[k] - X[i]) * (Y[j1 + 1] - Y[j0]); best = max(best, (a, i, k, j0, j1 + 1)); i = k
        if best[0] < minarea: break
        _, i, k, j0, j1 = best; out.append((float(X[i]), float(Y[j0]), float(X[k]), float(Y[j1]))); M[j0:j1, i:k] = False
    return out
