"""Rooms that an office storey of STATUS does not have: entrance hall, café, shops, meeting rooms, kitchens, stores, plant rooms, and glass walls between common rooms.
Called by interior.py for every other building (the ground floor of STATUS is made by l00_*.py). What a room is for comes from plans.use(); where the desk and the bar stand from the layout
file (fitout/commons.py), so the stage `fitout` builds a storey once more after the furniture is known."""
import math
import numpy as np
from shapely.affinity import rotate
from shapely.geometry import LineString, MultiPolygon, Point, Polygon, box
from shapely.ops import unary_union
import interior_fit, interior_parts
import letters
from interior_plan import *
from interior_parts import CEIL, GAP, SKIRT_COMMON, SKIRT_OFFICE, SOFT, TOP, rect_cover
from l00_kit import Loc, baffles, block, drop, planks
from plans import building, style as facade_style, use

WARM = facade_style()["interior"] == "warm"
SLAT, FEATURE, BOARD = ("bld_slat_walnut", "wood_walnut", "bld_plank_smoked") if WARM else ("bld_slat_oak", "wood_oak", "bld_plank_oak")
#          walls: material, tint, skirting                                                  floor
FINISH = {"lobby": (("bld_paint_cream" if WARM else "plaster_white", None, SKIRT_COMMON), "bld_stone_floor" if WARM else "porcelain_lobby"),
          "cafe": (("paint_warm", None, SKIRT_COMMON), "bld_floor_oak"), "shop": (("plaster_white", None, SKIRT_COMMON), "bld_floor_polished"), "gallery": (("bld_paint_gallery", None, SKIRT_COMMON), "bld_floor_oak"),
          "office": (("plaster_white", None, SKIRT_OFFICE), "floor_office"), "meeting": (("plaster_white", None, SKIRT_OFFICE), "floor_office"),
          "kitchen": (("tile_wc_wall", None, None), "tile_wc_floor"), "pantry": (("plaster_white", None, SKIRT_OFFICE), "vinyl_light"), "changing": (("tile_wc_wall", None, None), "tile_wc_floor"), "it": (("plaster_white", None, None), "vinyl_light")}
OPEN = ("lobby", "cafe", "shop", "gallery")                       # rooms with a ceiling of their own kind
DESK, BAR = ("lobby_desk", "reception_desk"), ("cafe_backbar",)
deg = lambda v: math.degrees(math.atan2(v[1], v[0]))


def safely(L, what, f, *a):
    """what the rules cannot build is left out with a note: a plain room, never a stop"""
    try: return f(*a)
    except Exception as e: L.problems.append(f"{what}: left out, {e.__class__.__name__}: {e}")


def prepare(L):
    """use of every room; doors in glass walls become openings like the others"""
    for r in L.rooms:
        if r.kind in ("lift", "office"): continue
        u = use(r.d, L.role); r.use = "pantry" if u == "kitchen" and not r.d.get("part_of") else u if u in FINISH else None
        if r.use == "lobby": r.role, r.big = "hall", False
        if r.use: interior_parts.WALL[r.use], interior_parts.FLOOR[r.use] = FINISH[r.use]
    W = {w["id"]: w for w in L.glass}; rest = []
    for p in L.problems:
        i = p.split(" ")[1].rstrip(":") if p.startswith("door ") and "no wall at" in p else None; d = next((d for d in L.P["doors"] if d["id"] == i and d["wall"] in W), None)
        if d is None: rest.append(p); continue
        w = W[d["wall"]]; a, b = np.array(w["a"], float), np.array(w["b"], float); u = unit(b - a); n = left(u); o = Opening()
        o.d, o.id, o.kind, o.w, o.h, o.sill, o.wall, o.u, o.n, o.t, o.glass = d, d["id"], "glass", float(d["w"]), min(float(d["h"]), CEIL - .12), 0.0, w, u, n, float(w["t"]), True
        o.c = a + u * float((np.array(d["c"], float) - a) @ u); o.poly = rect(o.c, u, -o.w / 2, o.w / 2, -o.t / 2, o.t / 2); o.cut = o.poly; o.rm, o.rp = (L.room_at(o.c + n * k * (o.t / 2 + .12), .12) for k in (-1, 1)); L.open.append(o)
    L.problems = rest


def items(B, r):
    q = (B.layout.get(r.id) or {}).get("plan") or {}; return q.get("items", []) + q.get("extras", [])


def behind(B, r, ids):
    """[(item, wall face behind it, position along the face, free stretch of that face)]"""
    out = []
    for i in items(B, r):
        if i["id"] not in ids and not any(i["id"].startswith(k) for k in ids): continue
        a = math.radians(i.get("rot", 0) + 90); n = np.array([math.cos(a), math.sin(a)]); p = np.array(i["p"], float); best = None
        for f in B.L.faces_of(r):
            s, d = float((p - f.p) @ f.d), float((p - f.p) @ f.n)
            if float(f.n @ n) > .95 and 0 < s < f.L and 0 < d < 4.6 and (best is None or d < best[0]): best = (d, f, s)
        if best:
            iv = next(((x, y) for x, y in B.free_iv(best[1], .06) if x - .01 < best[2] < y + .01), None)
            if iv: out.append((i, best[1], best[2], iv))
    return out


def largest(p, inset):
    """largest rectangle in a room, in the direction of its longest wall, `inset` away from the walls -> (polygon, centre, unit along, length, width) or None"""
    p = max(polys(p), key=lambda q: q.area, default=None)
    if p is None: return None
    e = max(zip(ring(p.exterior.coords), ring(p.exterior.coords)[1:] + ring(p.exterior.coords)[:1]), key=lambda q: math.dist(*q)); u = unit(np.subtract(e[1], e[0])); a = deg(u); q = rotate(mitre(p, -inset), -a, origin=(0, 0)); best = None
    for k in polys(q):
        for x0, y0, x1, y1 in rect_cover(k)[:1]:
            if best is None or (x1 - x0) * (y1 - y0) > best[0]: best = ((x1 - x0) * (y1 - y0), x0, y0, x1, y1)
    if best is None: return None
    _, x0, y0, x1, y1 = best; R = rotate(box(x0, y0, x1, y1), a, origin=(0, 0)); v = u if x1 - x0 >= y1 - y0 else left(u); return R, np.array(R.centroid.coords[0]), v, max(x1 - x0, y1 - y0), min(x1 - x0, y1 - y0)


# ------------------------------------------------------------------------------------------------ walls
def walls(B):
    """before the plain walls are drawn: what is clad"""
    L = B.L
    for r in L.rooms:
        u = getattr(r, "use", None); B.on(r)
        if u == "lobby":
            for i, f, s, (x0, x1) in behind(B, r, DESK)[:1]:
                w = min(x1 - x0 - .1, max(4.6, (i.get("wd") or interior_fit.CAT[i["id"]]["size"])[0] + 1.8)); c = min(max(s, x0 + .05 + w / 2), x1 - .05 - w / 2); name_wall(B, f, c - w / 2, c + w / 2)
            lifts = [f for f in L.faces_of(r) if any(n[4].kind == "elevator" for n in f.notch)]
            for f in L.faces_of(r):                                              # the niche in front of the lifts: stone on its cheeks as well
                if f in lifts or id(f) in B.clad or not .25 < f.L < 3.6: continue
                if any(f.ring == g.ring and (np.hypot(*(f.p - g.q)) < .02 or np.hypot(*(f.q - g.p)) < .02) and abs(f.d @ g.d) < .1 and float((g.p + g.q - f.p - f.q) @ f.n) > 0 for g in lifts): B.stone_wall(f)
        elif u == "cafe":
            for i, f, s, (x0, x1) in behind(B, r, BAR)[:1]: tiles(B, f, x0, x1, "bld_zellige_olive" if WARM else "bld_zellige_white")
        elif u == "pantry":
            for i, f, s, (x0, x1) in behind(B, r, ("kitchen_counter",))[:0]: pass
    B.on(0)


def tiles(B, f, x0, x1, mat, z1=None, t=.012):
    """tiled wall with a metal trim on its free ends"""
    z1 = CEIL + .03 if z1 is None else z1; P = lambda q, off, z: (*(f.p + f.d * q + f.n * off), z); B.plane(B.walls, mat, f.p, f.d, box(x0, 0, x1, z1), off=t); B.clad.setdefault(id(f), []).append((x0, x1, t))
    for x, s in ((x0, -1), (x1, 1)): q = [P(x, 0, 0), P(x, t, 0), P(x, t, z1), P(x, 0, z1)]; B.walls.quad("bronze_dark", *(q if s > 0 else q[::-1]))


def name_wall(B, f, x0, x1):
    """wall behind the reception: battens on both sides of a smooth panel that carries the name of the building in metal letters"""
    N = building().get("name") or {}; text = N.get("en") or N.get("he") or ""; P, w, _ = letters.line(text) if text else ([], 0, []); H = CEIL + .03; W = x1 - x0; cap = min(.26, (W * .62) / w) if w else 0; m = max(1.5, w * cap + .7) if w else 0; m = min(m, W - 1.2) if W > 3 else W; a, b = (x0 + x1 - m) / 2, (x0 + x1 + m) / 2
    if a - x0 > .3: B.slat_panel(f, x0, a, z1=H - .04); B.slat_panel(f, b, x1, z1=H - .04)
    t = .026; n = max(1, round(m / 1.25)); zz = [0, 1.02, 2.02, H] if H > 3.2 else [0, 1.02, H]
    for i in range(n):
        for p, q in zip(zz[:-1], zz[1:]): B.slab_panel(f, a + m * i / n, a + m * (i + 1) / n, p, q, t, FEATURE, joint=.004)
    B.clad.setdefault(id(f), []).append((a, b, t))
    if not w: return
    z = min(H - .75, 2.45) if H > 3 else 2.08; k = Loc(B.walls, f.p + f.n * t, deg(f.d) , 0); x = (a + b) / 2 - w * cap / 2
    for q in P:                                                                  # letters 22 mm thick, 12 mm off the panel, their light on the wood behind them
        q = Polygon([(x + u * cap, z + v * cap) for u, v in q.exterior.coords], [[(x + u * cap, z + v * cap) for u, v in h.coords] for h in q.interiors]); B.plane(B.walls, "gold_brushed" if WARM else "alu_silver", f.p, f.d, q, off=t + .034)
        for r in rings(q):
            for c, d in zip(r, r[1:] + r[:1]): T = lambda e, o: (*(f.p + f.d * e[0] + f.n * o), e[1]); B.walls.quad("gold_brushed" if WARM else "alu_silver", T(c, t + .012), T(d, t + .012), T(d, t + .034), T(c, t + .034))
    B.lamps.append(dict(office=0, c=[*(f.p + f.d * (a + b) / 2 + f.n * .35), CEIL - .01], size=[m, .05], rot=deg(f.d), klm=1.1 * m, kind="line")); g = rect(f.p + f.d * (a + b) / 2, f.d, -m / 2, m / 2, -.39, -.33) if left(f.d) @ f.n < 0 else rect(f.p + f.d * (a + b) / 2, f.d, -m / 2, m / 2, .33, .39); B.wash = [*getattr(B, "wash", []), g]


def glass_walls(B):
    """glazed walls between common rooms: slim metal posts and rails, one pane per bay, a door leaf from the catalogue; floor and ceiling go through under and above them"""
    L = B.L; F, G = (B.k.part(f"{L.level}/{q}") for q in ("frames", "glass")) if L.glass else (None, None); M = "metal_black" if WARM else "alu_dark"; own = unary_union([mitre(r.poly, .004) for r in L.rooms])
    for w in L.glass:
        a, b = np.array(w["a"], float), np.array(w["b"], float); u = unit(b - a); n = left(u); l = float(math.dist(a, b)); H = min(float(w.get("h") or 99), CEIL); full = H > CEIL - .02; t = min(float(w["t"]) * .6, .06); g = pt.wall_poly(w)
        gap = MultiPolygon(polys(mitre(g, .03).intersection(L.clip).difference(own).difference(L.mass))); B.on(0); B.flat(B.floor, "bld_int_border", gap, 0)
        if full: B.flat(B.ceil, "ceiling_gypsum", gap, CEIL, up=False)
        K = Loc(F, a, deg(u), 0); D = sorted((float((o.c - a) @ u), o) for o in L.open if getattr(o, "glass", False) and o.wall is w); s = .045; h = .05; cuts = [0.0] + [q for c, o in D for q in (c - o.w / 2, c + o.w / 2)] + [l]
        block(K, M, 0, l, -t / 2, t / 2, H - h, H, .003, "x", skip="u")
        for i, (x0, x1) in enumerate(zip(cuts[:-1], cuts[1:])):
            door = i % 2 == 1
            if x1 - x0 < .02: continue
            if door: o = D[i // 2][1]; z0 = o.h; block(K, M, x0, x1, -t / 2, t / 2, z0, z0 + h, .003, "x"); z0 += h
            else:
                z0 = h; block(K, M, x0, x1, -t / 2, t / 2, 0, h, .003, "x", skip="d")
                for x in {x0, x1 - s}: block(K, M, x, x + s, -t / 2, t / 2, h, H - h, .003, "z", skip="du")
            k = 1 if door else max(1, round((x1 - x0) / 1.25))
            for j in range(k):
                p, q = x0 + (x1 - x0) * j / k, x0 + (x1 - x0) * (j + 1) / k
                if j: block(K, M, p - .016, p + .016, -t / 2, t / 2, h, H - h, .003, "z", skip="du")
                if H - h - z0 > .08: G.pane(a + u * (p + .01), a + u * (q - .01), z0 - .005, H - h + .005, "glass_partition", 4, interior_parts.rnd(*a, p))


# ------------------------------------------------------------------------------------------------ ceilings
def ring_of(c, u, w, d, t):
    """four strips of width t around a rectangle"""
    n = left(u); return [(c + n * d / 2, u, w + t), (c - n * d / 2, u, w + t), (c + u * w / 2, n, d - t), (c - u * w / 2, n, d - t)]


def light_line(B, c, u, l, w, z, mat="lamp_common", klm=1.5, kind="line"):
    B.flat(B.lights, mat, rect(c, u, -l / 2, l / 2, -w / 2, w / 2), z, up=False); B.lamps.append(dict(office=0, c=[float(c[0]), float(c[1]), z], size=[l, w], rot=deg(u), klm=klm * l, kind=kind))


def ceiling(B, r):
    """hall: battens in a ring of light; café: a lower field of boards; shops: plain, with lamps on tracks"""
    L = B.L; C = r.poly.difference(L.mass); b = MultiPolygon([p for p in polys(mitre(C, -GAP).difference(B.pocket)) if p.area > .05]); r.raft = None; holes = []; B.on(r)
    if r.use in ("lobby", "cafe"):
        R = largest(C.difference(B.pocket), 1.05 if r.use == "lobby" else .55)
        if R and R[4] > 1.6 and R[3] > 2.2:
            P, c, u, w, d = R; r.raft = R
            if r.use == "lobby":
                z = CEIL - .03 - min(.24, .06 * CEIL); baffles(B.ceil, P, z, CEIL - .022, deg(left(u)), .165, .042, FEATURE, seed=3)
                for m, v, l in ring_of(c, u, w + .34, d + .34, .05): holes.append(rect(m, v, -l / 2, l / 2, -.025, .025)); light_line(B, m, v, l, .05, CEIL + .010)
            else:
                z = CEIL - .16; drop(B.ceil, "metal_black", P, z + .012, CEIL + .001, ch=0, bottom="bld_joint_dark"); planks(B.ceil, P, z, deg(u), .14, BOARD, seed=5, bz=.011)
                for m, v, l in ring_of(c, u, w + .14, d + .14, .035): holes.append(rect(m, v, -l / 2, l / 2, -.0175, .0175)); light_line(B, m, v, l, .035, CEIL + .010, klm=.7)
    for g in getattr(B, "wash", []):
        if g.intersects(C) and not any(h.intersects(g) for h in holes): holes.append(g); B.flat(B.lights, "lamp_common", g, CEIL + .010, up=False)
    B.board(b, "ceiling_gypsum", unary_union(holes) if holes else None); B.edges(B.ceil, "ceiling_gypsum", b, SOFT, TOP, keep=lambda m, n: B.pocket.distance(Point(m + n * .02)) < 1e-9)


def ceilings(B):
    for r in B.L.rooms:
        u = getattr(r, "use", None); B.on(r)
        if u in ("office", "meeting"): B.office_ceiling(r)
        elif u in OPEN:
            n = len(B.L.problems); safely(B.L, f"ceiling of {r.id}", ceiling, B, r)
            if len(B.L.problems) > n: B.board(mitre(r.poly.difference(B.L.mass), -GAP), "ceiling_gypsum")
        elif u in ("pantry", "kitchen", "changing", "it") and r.kind != "utility": B.board(mitre(r.poly.difference(B.L.mass), -GAP), "ceiling_gypsum")
    B.on(0)


# ------------------------------------------------------------------------------------------------ lamps
def spread(F, g, want, id, edge=.4, gap=1.2, z=CEIL, avoid=()):
    """lamps on an even raster over a region, `want` m2 each, clear of what hangs there already"""
    for p in polys(g):
        q = max(p.minimum_rotated_rectangle.exterior.coords[:2], key=lambda c: 0); E = ring(p.minimum_rotated_rectangle.exterior.coords); u = unit(np.subtract(E[1], E[0])); s = math.sqrt(want); G = F.lattice(mitre(p, -edge), s, np.array(p.centroid.coords[0]) + (0, 0), u)
        if not len(G) and p.area > want * .4: G = np.array([p.representative_point().coords[0]])
        for c in G:
            if all(math.dist(c, a) > gap for a in avoid): F.lamp(id, c, deg(u) % 180, z, 0)


def lamps(F):
    B, L = F.B, F.L
    for r in L.rooms:
        u = getattr(r, "use", None); r.lamps = []
        if u in ("office", "meeting"): F.office_lamps(r); F.ceiling_kit(r); continue
        if u not in OPEN:
            if r.kind == "parking": spread(F, r.poly.difference(L.mass), 28, "lamp_linear_120", .8, 2.0, z=L.top - .006)
            elif r.kind != "utility" and u: spread(F, r.poly, 8, "lamp_panel_common", .5)
            elif r.kind == "utility" and r.poly.area > 12: done = [i["p"] for i in F.items if i.get("ref") == r.id and i["id"].startswith("lamp_")]; spread(F, r.poly.difference(L.mass), 11, "lamp_linear_120", 1., 2.0, avoid=done)
            continue
        C = r.poly.difference(L.mass).difference(B.pocket); hang = []; low = max((k for k in ("lamp_cafe", "lamp_pendant_dome") if CEIL - F_size(k) > 1.9), key=F_size, default=None); z0 = CEIL - .16 if u == "cafe" and r.raft else CEIL
        if u == "cafe":
            for i in items(B, r):
                p = np.array(i["p"], float); a = math.radians(i.get("rot", 0)); v = np.array([math.cos(a), math.sin(a)])
                if i["id"].startswith(("cafe_table", "table_high", "bar_table")) and low: spots = [p]
                elif i["id"] == "cafe_counter" and low: w = (i.get("wd") or [4.5])[0]; spots = [p + v * w * k for k in (-.33, 0, .33)]
                else: continue
                for q in spots:
                    if all(math.dist(q, h) > .75 for h in hang) and C.covers(Point(q)): F.lamp(low, q, 0, z0 if r.raft and r.raft[0].covers(Point(q)) else CEIL, 0, ref=r.id); hang.append(q)
        if u in ("shop", "gallery"):
            for f in L.faces_of(r):                                              # tracks that light the walls
                if f.L < 1.8 or f.room is not r: continue
                k = max(1, round(f.L / 2.3))
                for j in range(k):
                    q = f.p + f.d * f.L * (j + .5) / k + f.n * 1.25
                    if C.buffer(-.7).covers(Point(q)) and all(math.dist(q, h) > 1.35 for h in hang): F.lamp("lamp_track_retail", q, deg(-f.n) - 90, CEIL, 0, ref=r.id); hang.append(q)
            spread(F, C, 5.2, "lamp_downlight_retail", .7, 1.5, avoid=hang)
        else:
            rest = C.difference(mitre(r.raft[0], .35)) if r.raft else C; spread(F, rest, 3.4 if u == "lobby" else 4.2, "lamp_downlight", .35, 1.0, avoid=hang)
            if u == "lobby" and r.raft:                                          # between the battens, and a group of large lamps above the seats
                P, c, v, w, d = r.raft; spread(F, P, 5.0, "lamp_downlight", .5, 1.4, z=CEIL)
        T = MultiPolygon(polys(C.difference(mitre(r.raft[0], .5)) if r.raft else C)); r.q = []
        for id, want in (("smoke_detector", 45), ("sprinkler", 12), ("diffuser_ac", 22)):
            G = F.lattice(mitre(T, -.45), .6, np.array(r.poly.centroid.coords[0]) + .3, np.array([1.0, 0])); D = [i["p"] for i in F.items if i["id"].startswith("lamp_") and Point(i["p"]).distance(r.poly) < .3] + [i["p"] for i in F.items if i["part"] == "ceiling"]
            for _ in range(max(1, round(r.poly.area / want))):
                if not len(G): break
                m = np.min([np.hypot(*(G - np.array(p)).T) for p in D], 0) if D else np.full(len(G), 9.0); same = [i["p"] for i in F.items if i["id"] == id]; e = np.min([np.hypot(*(G - np.array(p)).T) for p in same], 0) if same else np.full(len(G), 9.0); k = int(np.argmax(np.where(m > (.62 if id == "diffuser_ac" else .3), np.minimum(e, 6), -1)))
                if m[k] <= .3: break
                F.add(id, G[k], rot=0, z=CEIL, part="ceiling"); D.append(G[k])


def F_size(id): return interior_fit.CAT[id]["size"][2]


# ------------------------------------------------------------------------------------------------ floors
def mats(B):
    """clean-off mat inside the main entrances"""
    L = B.L; seen = []
    for f in L.P["facade"]:
        a, b = np.array(f["a"], float), np.array(f["b"], float); u = unit(b - a); n = left(u); D = (f.get("profile") or {}).get("inner", f.get("depth", .225))
        for d in f.get("doors") or []:
            c = a + u * float((np.array(d["c"], float) - a) @ u) + n * (D + .16); r = L.room_at(c + n * .5, .1)
            if r is None or getattr(r, "use", None) != "lobby": continue
            w = float(d["w"]) + .3; g = MultiPolygon(polys(rect(c, u, -w / 2, w / 2, 0, 1.6).intersection(mitre(r.poly.difference(L.mass), -.1)))); i = mitre(g, -.012); B.on(r)
            B.flat(B.floor, "alu_dark", g.difference(i), .004); B.edges(B.floor, "alu_dark", g, 0, .004); B.flat(B.floor, "fabric_charcoal", i, .0035)
    B.on(0)


def guarded(what, f): return lambda B: safely(B.L, what, f, B)


walls, lamps, glass_walls = guarded("wall finishes", walls), guarded("lamps", lamps), guarded("glass walls", glass_walls)
