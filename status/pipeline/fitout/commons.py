#!/usr/bin/env python3
"""commons - furniture of the rooms everybody uses (lobby, café, shops, meeting rooms, kitchens, stores, service rooms …) by rules, where the drawing has none.

    SHOWCASE_ROOT=buildings/<id> python3 commons.py [L00 …] [--seed 0] [--draw out.png]

Writes data/layouts.d/<plan>_rooms.json {room id: {"items", "extras"}}; options_merge.py puts it into data/layouts/<plan>.json: a room without drawn furniture gets the layout "plan" with "by": "rules",
a room with drawn furniture keeps every piece of it and only gets the "extras" (plants, pictures, small things). building/interior.py puts both among the fittings of the storey.

What a room is for: `use` of the plan, otherwise its kind and name. Everything is placed by the engine of the office options (options_lib.Space): nothing in the swing of a door, nothing across an open
border to the next room, every door and seat within reach. Placed first what the room lives on (desk, counter, shelves), then seats, then what makes it pleasant."""
import json, math, re, sys
import numpy as np
from shapely.geometry import LineString, Point, Polygon
from shapely.ops import unary_union

import options_groups as G
import options_lib as L
import options_merge as M
from options_dress import desks
from options_lib import BODY, CAT, CLEAR, DOOR, Edge, Group, V2, away, left, parts, plans, pt, unit

for _f in ("street", "vehicles"):                                                                # things for the back rooms from the library of the street: their id is the path of the model
    CAT.update({v["glb"]: v for k, v in plans.read(f"data/{_f}.json", {}).items() if k in ("bin_recycling", "bike_rack", "bicycle") and "glb" in v})
use = plans.use


# ---------------------------------------------------------------------------------------------------------------- a room as the engine wants it
class Common(L.Office):
    """a room of the common area: like an office, but its outline knows where there is no wall, and every door leads somewhere"""

    def __init__(s, r, P, hard):
        super().__init__({"id": r["id"], "level": P["level"], "area": Polygon(r["poly"]).area, "poly": r["poly"], "holes": r.get("holes")}, P)
        s.room, s.plan = r, P; s.edges = [q for e in s.edges for q in s._cut(e, hard, P)]; s.gaps = [e for e in s.edges if e.kind == "gap"]
        for d in s.doors: d.role = "shelter" if d.role == "shelter" else "entry"
        s.out = [d for d in s.doors if any(math.dist(d.c, f["c"]) < .8 for q in P["facade"] for f in q.get("doors") or [])]                     # doors to the outside
        s.main = max(s.out, key=lambda d: d.w, default=None) or max(s.doors, key=lambda d: d.w, default=None)
        s.lifts = []
        for e in P.get("elevators") or []:
            if not e.get("door"): continue
            a, b = (V2(*q) for q in e["door"]); c = (a + b) / 2
            for q in s.edges:
                if abs((c - q.a) @ q.n) < .5 and 0 < (c - q.a) @ q.u < q.L and abs(unit(b - a) @ q.u) > .9: s.lifts.append((q.p((c - q.a) @ q.u), q.n, math.dist(a, b))); break

    @staticmethod
    def _cut(e, hard, P):
        """pieces of an edge with and without a wall behind them"""
        if e.kind != "wall" or e.L < .05: return [e]
        g = LineString([e.p(0, -.04), e.p(e.L, -.04)]).intersection(hard); I = sorted((max(0., (V2(*q.coords[0]) - e.a) @ e.u), min(e.L, (V2(*q.coords[-1]) - e.a) @ e.u)) for q in getattr(g, "geoms", [g]) if q.length > .02); out, x = [], 0.
        glass = unary_union([pt.wall_poly(w).buffer(.03) for w in P["walls"] if w["kind"] == "partition_glass"]); I = [(min(q), max(q)) for q in I]
        for a, b in I + [(e.L, e.L)]:
            if a - x > .12: out.append(Edge(e.p(x), e.p(a), "gap"))
            else: a = x
            if b - a > .02: out.append(Edge(e.p(a), e.p(b), "pglass" if glass.contains(Point(e.p((a + b) / 2, -.04))) else "wall"))
            x = max(x, b)
        return out

    def space(s, aisle=.55):
        E = [d.c + d.n * .55 for d in s.doors] + [e.p(e.L / 2, .5) for e in s.gaps if e.L > .7] + [c + n * .7 for c, n, _ in s.lifts]; S = L.Space(s.P, s.edges, s.solids + s.fixtures, E[:1], s.axis); S.aisle = aisle
        for d in s.doors: S.block(d.swing + [d.landing(1.5 if d is s.main else 1.15)], DOOR)
        for e in s.gaps: S.block([L.seg_box(e.a, e.b, 1.1, .55, (0, 2.1))], DOOR)
        for c, n, w in s.lifts: u = left(n); p = c + n * .85; S.block([[p[0], p[1], w / 2 + .25, .85, u[0], u[1], 0, 2.1]], DOOR)
        if s.main and s.lifts and s.main in s.out:                                                # the way from the entrance to the lifts stays open and straight
            a, b = s.main.c + s.main.n * .5, np.mean([c + n * .9 for c, n, _ in s.lifts], 0); S.block([L.seg_box(a, b, 2.4, 0, (0, 2.1))], DOOR)
        w = S.walk(r=.45); S.acc += [tuple(p) for p in E if S.reached(w, [tuple(p)])]; return S


def front(P): return np.stack([-np.asarray(P)[:, 3], np.asarray(P)[:, 2]], 1)                    # direction the front of a pose looks


def facing(P, c):
    """0 = looks at c, 2 = looks away"""
    v = np.asarray(c)[None] - np.asarray(P)[:, :2]; return 1 - (front(P) * v).sum(1) / np.maximum(np.hypot(*v.T), 1e-6)


def edge_light(S): return [e for e in S.edges if e.glazed]


def rnd(rng, a, b): return float(rng.uniform(a, b))


def pictures(S, rng, n, kinds=("gallery_painting_c", "gallery_painting", "gallery_painting_b"), apart=3.2, avoid=None):
    """pictures on free pieces of wall"""
    at = []
    for i in range(n):
        g = G.art(rng, kinds[i % len(kinds)]); f = S.place(g, S.along(("wall",), .2, .001, ends=.25), lambda P, q: 9 * (away(P, at) < apart) - np.minimum(away(P, at), 9) * .2 + (0 if avoid is None else 3 * (away(P, avoid) < 1.5)), tries=6, reach=False)
        if not f: break
        at.append(f[1][:2])
    return len(at)


def greens(S, rng, n, kinds=("plant_ficus", "plant_palm", "plant_monstera", "plant_snake"), near="wall", apart=3.):
    """plants in corners, beside walls and glass"""
    C = [e.a for e in S.edges]; at = []
    for i in range(n):
        g = G.plant(rng, kinds[i % len(kinds)])
        f = S.place(g, S.along(("wall", "glass", "punched"), .2, .06), lambda P, q: np.minimum(away(P, C), 2.) + 4 * (away(P, at) < apart), tries=8)
        if not f: break
        at.append(f[1][:2])
    return len(at)


# ---------------------------------------------------------------------------------------------------------------- rules by use: rule(o, S, rng, drawn) puts things into S
def lobby(o, S, rng):
    big = o.P.area; m = o.main; c, n = (m.c, m.n) if m else (np.array(o.P.centroid.coords[0]), V2(0, 1)); goal = c + n * 1.5
    lift = [p for p, *_ in o.lifts]

    def desk(id, w=None):
        g = Group("desk"); d = CAT[id]["size"][1]; W = w or CAT[id]["size"][0]; g.it(id, 0, 1.15 + d / 2, 0, w)
        for x in ((-.7, .7) if W > 2.7 else (0,)): g.it("chair_task", x, 1.15 - .28, rnd(rng, -15, 15))
        g.body(0, .02, W, .04, z1=2.6).clear(0, .6, W, 1.1, z1=1.05).clear(0, 1.15 + d + .8, W + .6, 1.6).reach((0, 1.15 + d + .9)).reach_any((-W / 2 - .45, .6), (W / 2 + .45, .6)); return g
    cost = lambda P, g: 1.6 * facing(P, goal) + .10 * abs(away(P, [goal]) - (6. if big > 80 else 4.)) + 2. * (np.abs(((P[:, :2] - c) @ left(n))) < .4) * 0 + (3. * (away(P, lift) < 2.6) if lift else 0)
    f = S.place([desk("lobby_desk") if big > 70 else desk("reception_desk", 2.8), desk("reception_desk", 2.8), desk("reception_desk_s")], S.along(("wall",), .15, .0), cost, tries=40, r=.6)
    at = [f[1][:2]] if f else []

    def seats(kind):
        g = Group("seats")
        if kind == 2: g.it("rug_rect", 0, 1.55, 0, 3.6, 2.7).it("lobby_sofa", 0, .56).it("lobby_table_l", 0, 1.95).it("lobby_table_s", .72, 2.35, solid=False).it("lobby_armchair", -1.05, 3.15, 180 + rnd(rng, 8, 24)).it("lobby_armchair", 1.05, 3.15, 180 - rnd(rng, 8, 24)).it("vase_branch", .1, 1.95, rnd(rng, 0, 360), z=.4, solid=False)
        elif kind == 1: g.it("rug_round", 0, 1.35).it("lobby_sofa", 0, .56).it("lobby_table_l", 0, 1.85).it("books_stack", .2, 1.8, rnd(rng, 0, 360), z=.4, solid=False)
        else: g.it("lobby_armchair", -.8, .5, -12).it("lobby_armchair", .8, .5, 12).it("lobby_table_s", 0, .6).it("vase_branch", 0, .6, rnd(rng, 0, 360), z=.28, solid=False)
        g.reach_any((-1.7, 2.), (1.7, 2.), (0, 3.9 if kind == 2 else 2.9)); return g
    for i in range(1 + (big > 90) + (big > 170)):
        near = lambda P, g: -.25 * np.minimum(away(P, at or [c]), 8) + .5 * np.minimum(S.dist(P, ("glass", "punched")), 5) + 2. * (away(P, [goal]) < 2.8) + (2 * (away(P, lift) < 2.5) if lift else 0)
        for k in (2, 1, 0):
            f = S.place(seats(k), lambda g: np.concatenate([S.along(("glass", "punched", "wall"), .25, .32)(g), S.grid(.35)(g)]), near, tries=10, r=.6)
            if f: at.append(f[1][:2]); break
    P0 = []
    for i in range(2 + (big > 90) + (big > 150)):
        g = G.single(["lobby_planter_round", "lobby_planter_palm", "plant_palm", "lobby_planter_round"][i % 4]); f = S.place(g, S.along(("wall", "glass", "punched"), .2, .12), lambda P, q: np.minimum(away(P, [e.a for e in S.edges]), 2.5) + 5 * (away(P, P0) < 3.5) + .4 * np.minimum(S.dist(P, ("glass",)), 4), tries=10, r=.6)
        if f: P0.append(f[1][:2])
    pictures(S, rng, 1 + (big > 110), avoid=lift)


def landing(o, S, rng):
    """lift lobby of an office storey"""
    if o.P.area < 7: return
    lift = [p for p, *_ in o.lifts]
    if o.P.area > 14: S.place(G.single("waiting_bench", clear=.6, reach=.7), S.along(("wall",), .1, .03), lambda P, g: away(P, [o.P.centroid.coords[0]]), tries=10, r=.55)
    S.place(G.plant(rng, "plant_ficus"), S.along(("wall", "punched", "glass"), .1, .05), lambda P, g: np.minimum(away(P, [e.a for e in S.edges]), 2), tries=8, r=.55)
    pictures(S, rng, 1, ("gallery_painting_c",), avoid=lift)


def corridor(o, S, rng):
    d = sum(e.L for e in S.edges if e.kind == "wall")
    if o.P.area < 9 or d < 8: return
    w = 2 * o.P.area / max(o.P.length, 1)                                                        # mean width of a long room
    pictures(S, rng, min(6, int(d / 9)), ("gallery_painting_b", "wall_art_a", "gallery_painting", "wall_art_c"), apart=4.5)
    if w > 1.5: greens(S, rng, 2, ("plant_snake", "plant_ficus"), apart=7)


def cafe(o, S, rng):
    A = o.P.area; c = o.main.c if o.main else np.array(o.P.centroid.coords[0]); back = [d.c for d in o.doors if d not in o.out]

    def bar(w, fridge):
        g = Group("bar"); W = w + (1.5 if fridge else 0); x = -W / 2 + w / 2; g.it("cafe_backbar", x, .235, 0, w).it("cafe_counter", x, .47 + 1.15 + .4, 0, w)
        if fridge: g.it("display_fridge", W / 2 - .72, .47 + 1.15 + .4)
        g.clear(0, .47 + .57, W, 1.1).clear(0, 2.45 + .75, W, 1.5).reach((0, 3.3)).reach_any((-W / 2 - .4, 1.0), (W / 2 + .4, 1.0)); return g
    cost = lambda P, g: -.35 * np.minimum(S.dist(P, ("glass", "punched")), 7) + .8 * facing(P, c) + (.18 * away(P, back) if back else 0)
    f = S.place([bar(4.6, True), bar(4., True), bar(4., False)], S.along(("wall",), .15, .0), cost, tries=40, r=.55) or S.place(G.kitchen(rng, 2.4), S.along(("wall",), .15), cost, tries=20)
    at = [f[1][:2] + front(f[1][None])[0] * 2.4] if f else [c]
    if A > 45:
        g = G.high_table(rng, 2.4, 3, laptops=False); S.place(g, S.grid(.3), lambda P, q: .6 * np.minimum(S.dist(P, ("glass", "punched")), 4) + .2 * abs(away(P, at) - 4), tries=12, r=.5)
    seats, n = 0, 0
    for i in range(int(A / 2.6)):
        k = "wood" if i % 3 == 2 else "sq"; near = lambda P, q: S.dist(P, ("glass", "punched")) * (1. if i % 3 != 2 else .35) + 2. * (away(P, at) < 1.2) + .02 * away(P, [c])
        f = S.place([G.cafe(rng, k, 2 + 2 * (i % 5 == 4)), G.cafe(rng, "sq", 2)], lambda g: np.concatenate([S.along(("glass", "punched"), .25, .45)(g), S.grid(.3, (0, 90))(g)]), near, tries=160, r=.42)
        n = 0 if f else n + 1; seats += f[0].meta["seats"] if f else 0
        if n > 3 or seats > A * .75: break
    greens(S, rng, 2 + (A > 70), ("plant_ficus", "plant_monstera", "plant_palm")); pictures(S, rng, 2, ("gallery_painting", "gallery_painting_b"))


def rows(S, id, pitch, top, cost=None, most=60, kinds=("wall",), gap=.01, ends=.05, ok=None, clear=1.):
    """as many of a piece side by side along the walls as there is room for"""
    n = 0
    for e in sorted((e for e in S.edges if e.kind in kinds), key=lambda e: -e.L):
        k = int((e.L - 2 * ends) / pitch)
        if k < 1 or ok and not ok(e): continue
        w = CAT[id]["size"][0]; x0 = (e.L - k * pitch) / 2
        for i in range(k):
            g = G.single(id); g.clear(0, CAT[id]["size"][1] + clear / 2, pitch * .8, clear); q = e.p(x0 + (i + .5) * pitch, gap); P = np.array([[q[0], q[1], e.u[0], e.u[1]]])
            if n < most and S.place(g, P, reach=True, r=.5): n += 1
    return n


def shop(o, S, rng, gallery=False):
    A = o.P.area; c, m = (o.main.c, o.main.n) if o.main else (np.array(o.P.centroid.coords[0]), V2(0, 1))

    def till(w):
        g = Group("till"); g.it("reception_desk", 0, 1.1 + .45, 0, w).it("chair_task", -.4, .72, rnd(rng, -20, 20)); return g.body(0, .02, w, .04, z1=.1).clear(0, .55, w, 1.05, z1=1.05).clear(0, 2.6, w, 1.1).reach((0, 2.7)).reach_any((-w / 2 - .4, .6), (w / 2 + .4, .6))
    S.place([till(2.6), G.reception(rng, 1.9, wall="none")], S.along(("wall",), .15, .02), lambda P, g: .8 * facing(P, c) + .12 * abs(away(P, [c]) - 6.) + .5 * (S.dist(P, ("glass",)) < 1.5), tries=40, r=.45)
    if gallery:
        pictures(S, rng, 9, apart=2.2)
        for i in range(int(A / 13)): S.place(G.single(["gallery_plinth", "gallery_sculpture"][i % 2], reach=.7), S.grid(.4), lambda P, g: -np.minimum(away(P, [q[1][:2] for q in S.groups if q[0].startswith("gallery_")] or [c]), 3.) + abs(S.dist(P, ("glass", "wall")) - 1.6) * .4, tries=8, r=.6)
        S.place(G.single("waiting_bench", reach=.6), S.grid(.3), lambda P, g: away(P, [o.P.centroid.coords[0]]), tries=10, r=.6)
    else:
        rows(S, "retail_shelf", 1.2, 2.3); free = o.P.buffer(-1.9); lines = 0
        for k in (5, 4, 3, 2):                                                                    # shelves back to back in the middle, along the way from the door
            g = Group("gondola", hull=True)
            for i in range(k):
                for s in (0, 180): g.it("retail_shelf", (i - (k - 1) / 2) * 1.2, .23 if s == 0 else -.23, s)
            g.body(0, 0, 1.2 * k, .92, z1=2.3).clear(0, 0, 1.2 * k, .92 + 2.2).reach_any((-.6 * k - .7, 0), (.6 * k + .7, 0)); turn = math.degrees(math.atan2(m[1], m[0])) - S.axis
            while lines < 6 and S.place(g, S.grid(.3, (turn, turn + 90)), lambda P, q: .3 * away(P, [o.P.centroid.coords[0]]) - .5 * abs(P[:, 2:] @ m), tries=10, r=.55): lines += 1
        for i in range(2): S.place(G.single(["gallery_plinth", "gallery_sculpture"][i % 2]), S.along(("glass",), .3, .5), lambda P, g: abs(away(P, [c]) - 2.4) + 3 * (away(P, [q[1][:2] for q in S.groups if q[0].startswith("gallery_")] or [(1e3, 1e3)]) < 1.5), tries=8)
    greens(S, rng, 2, ("plant_ficus", "plant_monstera"))


def office(o, S, rng):
    A = o.P.area; n = max(1, min(6, int(A / 9)))
    S.place([G.bench(k, rng, both=b) for k, b in ((3, True), (2, True), (1, True), (1, False)) if k * (1 + b) <= n + 1], S.grid(.2), lambda P, g: .3 * np.minimum(S.dist(P, ("glass", "punched")), 3) + .1 * away(P, [o.P.centroid.coords[0]]), tries=20, r=.45)
    S.place([G.storage(rng, k, "tall") for k in (3, 2, 1)], S.along(("wall",), .1), None, tries=12); S.place(G.printer(rng, 0), S.along(("wall",), .1), None, tries=10); greens(S, rng, 1); pictures(S, rng, 1)


def meeting(o, S, rng):
    q = np.array(o.P.minimum_rotated_rectangle.exterior.coords)[:4]; a, b = q[1] - q[0], q[2] - q[1]; u, Lg, W = (unit(a), np.hypot(*a), np.hypot(*b)) if np.hypot(*a) > np.hypot(*b) else (unit(b), np.hypot(*b), np.hypot(*a)); c = o.P.centroid.coords[0]
    for free in (1.1, .95, .8):
        w, d = float(min(4.8, Lg - 2 * free)), float(max(.9, min(1.4, W - 2 * free)))
        if w < 1.4: continue
        f = S.place(G.table(rng, round(w, 1), round(d, 1), max(1, int((w - .1) / .74)), 1, free=min(1.05, free)), S.grid(.1, (0, 180), math.degrees(math.atan2(u[1], u[0]))), lambda P, g: away(P, [c]), tries=25, r=.40)
        if f: break
    S.place(Group("tv").it("tv_wall", 0, .031), S.along(("wall",), .1, .001), lambda P, g: 3 * (1 - abs(front(P) @ u)) + away(P, [c]) * .2, reach=False); S.place(G.single("whiteboard"), S.along(("wall",), .1, .001), None, reach=False, tries=5); greens(S, rng, 1, ("plant_snake",))


def kitchen(o, S, rng):
    wet = [p for p, _ in o.water]; near = lambda P, g: (.4 * away(P, wet) if wet else 0) + .3 * (S.dist(P, ("glass", "punched")) < .8)
    if o.room.get("part_of"):                                                                     # kitchen of a café or restaurant: counters round the walls, a table in the middle
        for i in range(3): S.place(G.kitchen(rng, 2.4, fridge=i == 0, upper=i < 2), S.along(("wall",), .1), near, tries=12)
        g = Group("table"); g.it("kitchen_counter", 0, 0, 0, 2.4, .8).clear(0, 0, 2.6, 2.7); S.place(g, S.grid(.2), lambda P, q: away(P, [o.P.centroid.coords[0]]), tries=10); S.place([G.storage(rng, k, "shelf", 1.6) for k in (2, 1)], S.along(("wall",), .1), None, tries=10); return
    S.place([G.kitchen(rng, w, fridge=True) for w in (3., 2.4, 1.8, 1.2)] + [G.kitchen(rng, 1.2, fridge=False)], S.along(("wall",), .1), near, tries=20, r=.42)
    for i in range(3 if o.P.area > 14 else 1): S.place([G.cafe(rng, "sq", 2)], S.grid(.15, (0, 90)), lambda P, g: .3 * S.dist(P, ("glass", "punched")), tries=10, r=.40)


def store(o, S, rng): rows(S, "shelf_wall", 1.6, 2.1, clear=.9)


def waste(o, S, rng): rows(S, "assets/street/bin_recycling.glb", 1.55, 1.4, gap=.08, clear=1.2, most=8)


def bikes(o, S, rng):
    """hoops with their long side along the walls, a bicycle or two in each"""
    g = Group("bikes", hull=True); g.it("assets/street/bike_rack.glb", 0, 0).body(0, 0, 3.2, 1.8, z1=1.).clear(0, 1.4, 3.2, 1.).reach_any((0, 1.4), (0, -1.4))
    for i in range(8):
        q = Group("bikes", hull=True); q.put(g)
        for x in (-1.16, -.58, 0., .58, 1.16):
            if rng.random() < .45: q.it("assets/vehicles/bicycle.glb", x + .12, rnd(rng, -.1, .1), 0 if rng.random() < .5 else 180)
        if not S.place(q, lambda g: np.concatenate([S.along(("wall",), .2, .1)(g), S.grid(.3, (0, 90))(g)]), lambda P, g: S.dist(P, ("wall",)), tries=20, r=.45): break


def changing(o, S, rng):
    rows(S, "lockers", 1.2, 1.8, most=4)
    S.place(G.single("waiting_bench", clear=.5), S.grid(.2), lambda P, g: away(P, [o.P.centroid.coords[0]]), tries=8, r=.40)


def shelter(o, S, rng):
    """a protected room is used every day: a table to meet at"""
    if o.P.area > 9: meeting(o, S, rng)


def racks(o, S, rng): rows(S, "cabinet_tall", 1., 2.1, most=8)


def nothing(o, S, rng): pass


RULE = {"lobby": lobby, "landing": landing, "corridor": corridor, "cafe": cafe, "shop": shop, "gallery": lambda o, S, rng: shop(o, S, rng, True), "office": office, "meeting": meeting, "kitchen": kitchen, "store": store, "waste": waste, "changing": changing,
        "shelter": shelter, "it": racks, "electric": nothing, "pumps": nothing, "bikes": bikes, "mail": racks, "cleaning": nothing, "wc": nothing}


def dress(o, S, rng, u, items):
    """what a drawing leaves out: plants and pictures beside the drawn furniture"""
    green = sum(i["id"].startswith(("plant", "lobby_planter")) for i in items); A = o.P.area
    if u in ("lobby", "cafe", "shop", "office", "gallery"): greens(S, rng, max(0, {"lobby": 3, "cafe": 3, "shop": 1, "gallery": 1, "office": 1}[u] - green), ("lobby_planter_round", "plant_ficus") if u == "lobby" else ("plant_ficus", "plant_monstera", "plant_palm"))
    if u in ("lobby", "cafe", "office", "meeting", "corridor", "landing"): pictures(S, rng, {"lobby": 1 + (A > 110), "cafe": 2, "office": 1, "meeting": 1, "corridor": 2, "landing": 1}[u])


def solid_of(P):
    """what stands behind the outline of a room: walls (also low ones and glass), columns, the outer walls"""
    return unary_union([pt.wall_poly(w).buffer(.03) for w in P["walls"]] + [pt.solid_poly(q).buffer(.03) for q in P["solids"]])


def put(S, items):
    """drawn furniture becomes obstacles"""
    n = len(S.items)
    for i in items:
        if i["id"] not in CAT: continue
        g = Group("drawn").it(i["id"], 0, 0, 0, *(i.get("wd") or (None, None))[:2], z=i.get("z", 0)); S.add(g, L.pose(*i["p"], i.get("rot", 0)))
    del S.items[n:]


def rooms(level, seed=0, say=print):
    """{room id: {"items": …} or {"extras": …}} of a storey"""
    P = pt.load_level(level); role = plans.level(level)["role"]; hard = solid_of(P); out = {}; f = L.DATA / f"layouts/{level}.json"; Y = json.loads(f.read_text()) if f.exists() else {}; k = 0
    for r in P["rooms"]:
        u = use(r, role)
        if u is None: continue
        have = (Y.get(r["id"]) or {}).get("plan") or {}; drawn = have.get("items") if have.get("by") != "rules" else None
        if any(Polygon(r["poly"]).contains(Point(q["p"])) and q["id"].startswith(("chair", "table", "desk", "kitchen", "shelf")) for q in P["fixtures"]) and not drawn: continue       # furnished in the plan itself
        k += 1
        try: S = furnish(level, r, P, hard, u, k, seed, drawn)
        except Exception as e: say(f"{r['id']}: {u}, stays empty, {e.__class__.__name__}: {e}"); continue
        if S: out[r["id"]] = {"extras" if drawn else "items": S}; say(f"{r['id']}: {u}, {len(S)} {'things added to the drawing' if drawn else 'pieces by rule'}")
    return out


def furnish(level, r, P, hard, u, k, seed, drawn):
    """pieces for one room: by rule, or small things for drawn ones"""
    o = Common(r, P, hard); o.water = [(tuple(i["p"]), 9.) for i in P["fixtures"] if i["id"].startswith(("wc_pan", "basin", "kitchen", "urinal"))]
    if u == "shop" and not r.get("use") and k % 3 == 0: u = "gallery"                          # not every shop sells from shelves
    rng = np.random.default_rng([seed, k]); S = o.space(.6 if u in ("lobby", "landing", "corridor") else .45)
    if drawn: put(S, drawn); dress(o, S, rng, u, drawn)
    else: RULE[u](o, S, rng)
    return S.items


def run(level, seed=0, say=print):
    from options import item                                                                       # the same way to write an item down
    R = {k: {q: [item(e) for e in desks(v, 0, "open")] if q == "items" else [item(e) for e in v] for q, v in d.items()} for k, d in rooms(level, seed, say).items()}
    f = M.SRC / f"{level}_rooms.json"; M.write(f, M.dumps(R)); return R


def picture(level, path, layout=None, ppm=45):
    """a whole storey from above: walls, doors, furniture of all common rooms and of one layout of every office (default: the one that is shown first)"""
    import options_draw as D
    P = pt.load_level(level); Y = json.loads((L.DATA / f"layouts/{level}.json").read_text()); first = {o["id"]: o.get("layout_default") or "plan" for o in plans.read("data/offices.json", [])}; x0, y0, x1, y1 = Polygon(P["slab"]["outer"]).bounds
    c = D.Canvas(x0 - .6, y0 - .6, x1 + .6, y1 + .6, ppm, f"{level}")
    for q in parts(Polygon(P["slab"]["outer"])): c.fill(q.exterior.coords, (246, 244, 238))
    for w in P["walls"]: c.fill(np.array(pt.wall_poly(w).exterior.coords), (20, 170, 230) if w["kind"] == "partition_glass" else (120, 120, 120) if pt.full_height(w) else (190, 190, 190))
    for q in P["solids"]: c.fill(np.array(pt.solid_poly(q).exterior.coords), (90, 90, 90))
    for f in P["facade"]:
        a, b = V2(*f["a"]), V2(*f["b"]); u = unit(b - a); n = left(u)
        for q in f["windows"] if f["kind"] == "punched" else [{"s0": 0, "s1": math.dist(a, b)}]: c.line(a + u * q["s0"] + n * .1, a + u * q["s1"] + n * .1, (40, 120, 230), 2)
    for d in P["doors"] + [d for f in P["facade"] for d in f["doors"]]:
        for h, tip, op in pt.door_swing(d): c.line(h, op, (0, 150, 0), 2)
        if not pt.door_swing(d): q = V2(*d["c"]); cv2_dot(c, q)
    I = [i for i in P["fixtures"] if i["id"] in CAT]
    for k, v in Y.items():
        if isinstance(v, dict) and (q := v.get(layout or first.get(k, "plan")) or v.get("plan")): I += q.get("items", []) + q.get("extras", []); [c.fill(np.array(pt.wall_poly(w).exterior.coords), (235, 120, 20) if w["kind"] == "partition" else (20, 170, 230)) for w in q.get("walls", [])]
    D.draw_items(c, [i for i in I if i["id"] in CAT])
    for r in P["rooms"]:
        if r["kind"] not in ("shaft",): q = Polygon(r["poly"]).representative_point(); c.text((q.x - .6, q.y), r["id"], (150, 0, 0), .32)
    import cv2; cv2.imwrite(str(path), c.im); return c.im.shape


def cv2_dot(c, p): import cv2; q = c.px([p])[0]; cv2.circle(c.im, tuple(map(int, q)), 50, (0, 140, 0), -1, cv2.LINE_AA, 4)


if __name__ == "__main__":
    a = sys.argv[1:]; seed = int(a[a.index("--seed") + 1]) if "--seed" in a else 0
    if "--draw" in a: print(a[0], picture(a[0], a[a.index("--draw") + 1], a[a.index("--layout") + 1] if "--layout" in a else None)); sys.exit()
    for v in [x for x in a if x in plans.plans()] or plans.plans("ground", "office", "basement"): run(v, seed); M.merge(v)
