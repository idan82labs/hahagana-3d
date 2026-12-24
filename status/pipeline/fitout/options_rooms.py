#!/usr/bin/env python3
"""options_rooms - a layout under construction: rooms with their partitions and doors, and the furniture of each kind of room.

A room is given by its net polygon.  Sides that lie on an existing wall need no partition; the others get one, shared with the neighbour.  Partition
lines follow the conventions of the drawn plans (centre lines; an L-corner runs to the far face, a T-joint to the centre line, a facade end stops on the
inner line of the facade); they may meet a facade only at a mullion or inside a pier (Edge.at)."""
import math

import numpy as np
from shapely.geometry import LineString, Point, Polygon
from shapely.geometry.polygon import orient
from shapely.ops import unary_union

import options_groups as G
from options_lib import DOOR, Edge, Space, V2, away, left, parts, pose, pt, unit

T = {"partition": .10, "partition_glass": .05}
FACE = {"partition": "part", "partition_glass": "pglass"}
DOORS = {"partition": ("single", 2.12), "partition_glass": ("glass", 2.35)}
ZONE = {"private": "private", "ceo": "private", "focus": "private", "assist": "private", "meeting": "meeting", "board": "meeting", "huddle": "meeting", "consult": "clinic", "treat": "clinic", "dental": "clinic",
        "treat2": "clinic", "dental2": "clinic", "dental3": "clinic", "imaging": "clinic", "control": "clinic", "lab": "clinic", "sterile": "storage", "store": "storage", "staff": "kitchen", "lounge": "lounge", "waiting": "lounge", "recovery": "clinic"}


def clean(g):
    """biggest part of a polygon, counter-clockwise, without needless points"""
    g = parts(g)
    if not g:
        return None
    return orient(Polygon(g[0].exterior).simplify(.004), 1.)


class Room:
    def __init__(s, net, type, front, kind):
        s.net, s.type, s.front, s.kind = net, type, front, kind       # front = Edge (floor on its left) with the door, kind of its partition
        s.zone, s.S, s.door, s.edges = ZONE[type], None, None, []
        f = front
        c = np.array(net.exterior.coords)[:-1] - f.a
        s.x0, s.x1, s.D = (c @ f.u).min(), (c @ f.u).max(), (c @ f.n).max()
        s.W = f.L

    def loc(s, P):
        """poses in the frame of the room: x to the right along the front, y away from it, turn"""
        P = np.atleast_2d(P)
        q = P[:, :2] - s.front.a
        r = np.degrees(np.arctan2(P[:, 3], P[:, 2])) - s.front.rot
        return q @ s.front.u, q @ s.front.n, (r + 180.5) % 360 - 180.5

    def P(s, x, y, r=0):
        q = s.front.p(x, y)
        return pose(q[0], q[1], s.front.rot + r)


class Layout:
    """rooms, partitions, doors and furniture of one office"""

    def __init__(s, office, seed=0):
        s.o, s.rng = office, np.random.default_rng(seed)
        s.free, s.faces, s.rooms, s.walls, s.S, s.lost = office.P, list(office.edges), [], [], None, 0.

    def copy(s):
        q = Layout.__new__(Layout)
        q.o, q.rng, q.free, q.faces, q.rooms, q.walls, q.S, q.lost = s.o, s.rng, s.free, list(s.faces), list(s.rooms), list(s.walls), s.S and s.S.copy(), s.lost
        q.aisle, q.reserve = s.aisle, s.reserve
        return q

    _fa = None                                         # the faces as arrays

    aisle = .45                                        # see Space
    reserve = ()                                       # boxes on the open floor that have to stay free of rooms

    # -- outline
    def classify(s, a, b):
        """a piece of an outline -> Edges by what stands behind it; kind 'gap' where there is nothing yet"""
        a, b = np.asarray(a, float), np.asarray(b, float)
        L = math.dist(a, b)
        u = (b - a) / L
        n = left(u)
        cov = []
        if s._fa is None or s._fa[0] != len(s.faces):
            s._fa = len(s.faces), np.array([f.u for f in s.faces]), np.array([f.a for f in s.faces]), np.array([f.b for f in s.faces])
        _, U, A, Z = s._fa
        for k in np.nonzero((U @ u > .9998) & (np.abs((A - a) @ n) < .02) & (np.abs((Z - a) @ n) < .02))[0][::-1]:
            f = s.faces[k]
            if True:
                p, q = max(0., (f.a - a) @ u), min(L, (f.b - a) @ u)
                for x, y, _ in cov:                   # newest face wins
                    if p < y and q > x:
                        p, q = (y, q) if p >= x else (p, x)
                if q - p > .004:
                    cov.append((p, q, f))
        out, t = [], 0.
        for p, q, f in sorted(cov, key=lambda e: e[0]) + [(L, L, None)]:
            if p - t > .012:
                out.append(Edge(a + u * t, a + u * p, "gap"))
            elif f is not None:
                p = t
            if f is not None:
                q = L if L - q < .012 else q
                o = (f.a - a) @ u - p
                e = Edge(a + u * p, a + u * q, f.kind, [(x + o, y + o) for x, y in f.at if y + o > .02 and x + o < q - p - .02], [(x + o, y + o) for x, y in f.win if y + o > .02 and x + o < q - p - .02], f.side)
                out.append(e)
                t = q
        return out

    def outline(s, g):
        c = list(g.exterior.coords)
        E = [e for a, b in zip(c[:-1], c[1:]) if math.dist(a, b) > .003 for e in s.classify(a, b)]
        for h in g.interiors:
            c = list(h.coords)
            E += [e for a, b in zip(c[:-1], c[1:]) if math.dist(a, b) > .003 for e in s.classify(a, b)]
        return E

    # -- rooms
    def room(s, net, type, toward, kind="partition_glass", sides="partition"):
        """add a room; toward = direction in which its door looks (out of the room).  Returns the Room or None if no wall towards that side is free"""
        net = clean(net)
        if net is None or net.area < 2:
            return None
        E = s.outline(net)
        fr = [e for e in E if e.kind == "gap" and -e.n @ np.asarray(toward, float) > .9]
        if not fr:
            fr = [e for e in E if e.kind in ("part", "pglass") and -e.n @ np.asarray(toward, float) > .9]
            if not fr:
                return None
        front = max(fr, key=lambda e: e.L)
        new, k = [], len(E)
        for i, e in enumerate(E):
            if e.kind != "gap":
                continue
            kd = kind if (-e.n @ np.asarray(toward, float) > .9) else sides
            t = T[kd]
            w = [e.a - e.n * t / 2, e.b - e.n * t / 2]
            for j, (q, sg) in enumerate(((E[i - 1], -1), (E[(i + 1) % k], 1))):   # an open corner is closed by both walls
                if q.kind == "gap" and abs(q.u @ e.u) < .97 and (q.u[0] * e.u[1] - q.u[1] * e.u[0]) * -sg > 0:
                    tq = T[kind if (-q.n @ np.asarray(toward, float) > .9) else sides]
                    w[j] = w[j] + e.u * sg * tq / max(.3, abs(q.n @ e.u))
            new.append({"a": w[0], "b": w[1], "t": t, "kind": kd})
        solid = [net.buffer(2e-4, join_style=2)]
        for w in new:
            s.walls.append(w)
            u = unit(w["b"] - w["a"])
            o = left(u) * w["t"] / 2
            s.faces += [Edge(w["a"] + o, w["b"] + o, FACE[w["kind"]]), Edge(w["b"] - o, w["a"] - o, FACE[w["kind"]])]
            solid.append(pt.rect(w["a"], w["b"], w["t"]).buffer(2e-4, join_style=2))
        s.free = s.free.difference(unary_union(solid))
        s.free = unary_union([q for q in parts(s.free) if q.area > .03])
        r = Room(net, type, front, kind)
        r.edges = s.outline(net)
        s.rooms.append(r)
        s.S = None
        return r

    def door(s, r, pos="a", w=.9, off=.13):
        """put the door of a room next to the left (a) or right (b) end of its front, or at a distance from the left end"""
        f = r.front
        t = off + w / 2 if pos == "a" else f.L - off - w / 2 if pos == "b" else float(pos)
        if t - w / 2 < .08 or t + w / 2 > f.L - .08:
            return False
        q = LineString([f.p(t - w / 2 - .06, -T[r.kind] / 2), f.p(t + w / 2 + .06, -T[r.kind] / 2)])
        if any(c.distance(q) < .01 for c in s.o.columns):       # a column stands in this piece of the front
            return False
        k, h = DOORS[r.kind]
        g = -1 if t < f.L / 2 else 1                  # hinge on the side of the nearer end
        hinge = f.p(t + g * w / 2)
        r.door = {"kind": k, "c": f.p(t, -T[r.kind] / 2), "w": w, "h": h, "hinge": hinge, "open_to": hinge + f.n * w, "t": t}
        if w > 1.3:
            r.door.update(kind="double", h=2.3, hinge=f.p(t - w / 2), open_to=f.p(t - w / 2, w / 2), hinge2=f.p(t + w / 2), open_to2=f.p(t + w / 2, w / 2))
        return True

    def room_space(s, r):
        """empty Space of a room with its door"""
        f, d = r.front, r.door
        sol = [b for b in s.o.solids + s.o.fixtures if r.net.distance(Point(b[:2])) < 1.5]
        S = Space(r.net, r.edges, sol, [f.p(d["t"], .50)], f.rot)
        w = d["w"]
        S.block([[*f.p(d["t"], .475), w / 2 + .06, .475, *f.u, 0, 2.1]], DOOR)
        S.acc.append(tuple(f.p(d["t"], .55)))
        for q in s.o.doors:                             # a room with its own way out to the terrace
            if r.net.distance(Point(q.c + q.n * .4)) < .05:
                S.block(q.swing + [q.landing(1.0)], DOOR)
                S.acc.append(tuple(q.c + q.n * .6))
        r.S = S
        return S

    # -- the open floor
    def open_space(s):
        """the floor outside the rooms, with the landings of all doors"""
        g = parts(s.free)
        s.lost = 0.
        if not g:
            return None
        main = s.o.main
        k = max(range(len(g)), key=lambda i: (main is not None and g[i].distance(Point(main.c + main.n * .5)) < .05, g[i].area))
        s.lost = sum(q.area for i, q in enumerate(g) if i != k)
        P = orient(g[k], 1.)
        E = s.outline(P)
        S = Space(P, E, s.o.solids + s.o.fixtures, s.o.entries(P), s.o.axis)
        S.aisle = s.aisle
        for d in s.o.doors:
            if P.distance(Point(d.c + d.n * .5)) < .05:
                S.block(d.swing + [d.landing({"entry": 1.5, "shelter": 1.25, "other": 1.2, "terrace": 1.2}[d.role])], DOOR)
                S.acc.append(tuple(d.c + d.n * .6))
        if len(s.reserve):
            S.block(s.reserve, DOOR)
        for r in s.rooms:
            if r.door:
                f, d = r.front, r.door
                S.block([[*f.p(d["t"], -T[r.kind] - .55), d["w"] / 2 + .05, .55, *f.u, 0, 2.1]], DOOR)
                S.acc.append(tuple(f.p(d["t"], -T[r.kind] - .60)))
        s.S = S
        return S

    # -- result
    def partitions(s):
        """walls and doors in the form of the plan files"""
        W = [dict(w, a=np.array(w["a"]), b=np.array(w["b"])) for w in s.walls]
        k = 0
        while k < len(W):                              # pieces on one line become one wall
            w = W[k]
            u, n = unit(w["b"] - w["a"]), None
            n = left(u)
            for j in range(len(W) - 1, k, -1):
                q = W[j]
                if q["kind"] == w["kind"] and abs(unit(q["b"] - q["a"]) @ n) < .002 and abs((q["a"] - w["a"]) @ n) < .012 and abs((q["b"] - w["a"]) @ n) < .012:
                    x = sorted(((q["a"] - w["a"]) @ u, (q["b"] - w["a"]) @ u))
                    L = (w["b"] - w["a"]) @ u
                    if x[0] < L + .02 and x[1] > -.02:
                        a = w["a"]
                        w["a"], w["b"] = a + u * min(0, x[0]), a + u * max(L, x[1])
                        del W[j]
                        k = -1
                        break
            k += 1
        W = [w for w in W if math.dist(w["a"], w["b"]) > .03]
        W = pt.tidy_walls([dict(w, id=f"w{i}") for i, w in enumerate(W)], s.level)
        out = []
        for w in W:                                    # a column interrupts a partition
            g = [LineString([w["a"], w["b"]])]
            for c in s.o.columns:
                if c.distance(g[0]) < 1e-6 and c.buffer(-.02).intersects(LineString([w["a"], w["b"]])):
                    g = [p for q in g for p in getattr(q.difference(c), "geoms", [q.difference(c)]) if p.length > .02]
            for q in g:
                p = np.array(q.coords)
                if (p[-1] - p[0]) @ (np.array(w["b"]) - w["a"]) < 0:
                    p = p[::-1]
                out.append({"kind": w["kind"], "a": p[0].tolist(), "b": p[-1].tolist(), "t": w["t"]})
        D = []
        for r in s.rooms:
            if r.door:
                d = r.door
                for i, w in enumerate(out):
                    a, b = np.array(w["a"]), np.array(w["b"])
                    u = unit(b - a)
                    x = (d["c"] - a) @ u
                    if w["kind"] == r.kind and abs((d["c"] - a) @ left(u)) < .012 and d["w"] / 2 < x < math.dist(a, b) - d["w"] / 2:
                        D.append({**{k: np.asarray(v).tolist() if k in ("c", "hinge", "open_to", "hinge2", "open_to2") else v for k, v in d.items() if k != "t"}, "wall": i})
                        break
                else:
                    raise RuntimeError(f"{s.o.id}: door without a wall")
        return out, D

    level = None                                       # plan of the floor, set by options.py


# ------------------------------------------------------------------ furniture of the rooms
def _corner_plant(r, rng, kinds=("plant_ficus", "plant_monstera", "plant_snake"), glass=True):
    S = r.S
    kinds = list(kinds)
    rng.shuffle(kinds)
    for k in kinds:
        g = G.plant(rng, k)

        def cost(P, _):
            x, y, _r = r.loc(P)
            wall = S.dist(P, ("wall", "part", "pglass"))
            gl = S.dist(P, ("glass", "punched"))
            return wall + np.minimum(gl, 3) * (.6 if glass else -.3) + rng.random(len(P)) * .02
        if S.place(g, S.grid(.1, (0,)), cost, tries=12, r=.38):
            return True
    return False


def _art(r, rng, n=1, avoid=()):
    S = r.S
    for _ in range(n):
        g = G.art(rng)
        used = [q[1][:2] for q in S.groups if q[0] in ("art", "tv", "board")]
        S.place(g, S.along(("wall", "part"), .1, gap=0, ends=.12), lambda P, _g: np.where(away(P, used) < 1.5, 9, 0) + np.abs(r.loc(P)[1] - r.D * .5) * .3 + (r.loc(P)[1] < .2) * 2, reach=False)


def _tv(r, rng, at=None, w=1.65):
    """screen on the wall that the long axis of the table (point `at`, turn `ax`) looks at"""
    S = r.S
    g = G.single("tv_wall", tag="tv")
    p, d = at

    def cost(P, _):
        v = P[:, :2] - p
        n = np.stack([-P[:, 3], P[:, 2]], 1)            # the way the screen looks
        along = np.abs(v @ d)
        off = np.abs(v @ left(d))
        return off * 2 + np.where(np.abs(n @ d) > .7, 0, 1.2) + along * .1
    return S.place(g, S.along(("wall", "part"), .1, gap=0), cost, reach=False)


def private(r, rng, big=False):
    """office for one: desk with visitor chairs, storage, plant, picture"""
    S = r.S
    W, D = r.W, r.D
    big = big or W > 3.6
    right = r.door["t"] < W / 2                         # door on the left: the desk goes to the right
    L = 1.8 if big and W > 3.3 else 1.6
    opts = []
    order = ["back", "side"] if rng.random() < .55 or big else ["side", "back"]
    if D < 3.55:
        order = ["side", "back"]
    if W < 2.5:
        order = ["back", "side"]
    for form in order:
        for vis, ret in ((2, 1), (2, 0), (1, 1), (1, 0), (0, 0)):
            opts.append((form, vis, ret, L))
        if L > 1.6:
            opts += [(form, 2, 1, 1.6), (form, 2, 0, 1.6)]
    opts.sort(key=lambda o: (o[1] < 1) * 2)
    for form, vis, ret, w in opts:
        sd = 1 if right else -1
        if form == "back":                             # the user has the window behind him and looks at the door
            # rot 180: his left (-x of the group) lies to the right in the room
            g = G.executive(rng, w, .8, vis, ret=(-1 if right else 1) * ret)
            rots = (180,)

            def cost(P, q, sd=sd):
                x, y, _ = r.loc(P)
                gl = r.D - y
                return np.abs(gl - 1.60) * 2 + (-sd * (x - W / 2)) * 1.0 + 4
        else:                                          # desk across the window, back to the wall away from the door
            g = G.executive(rng, w, .8, vis, ret=(1 if right else -1) * ret)
            rots = (90,) if right else (-90,)

            def cost(P, q, sd=sd):
                x, y, _ = r.loc(P)
                return np.abs(r.D - y - (.95 if not ret else .95)) * 1.5 + np.abs((W - x if sd > 0 else x) - 1.50)
        if S.place(g, S.grid(.05, rots, r.front.rot), cost, tries=25, r=.40):
            r.style = form
            break
    else:
        return False
    # storage on a solid wall
    st = [("credenza", 1.6), ("credenza", 1.3), ("shelf", 1.2), ("tall", .9), ("low", 1.0)]
    if rng.random() < .4:
        st = [st[2], st[0], st[3], st[1], st[4]]
    for k, w in st:
        g = G.storage(rng, 1, k, w)
        if S.place(g, S.along(("wall", "part"), .1), lambda P, q: S.dist(P, ("glass", "punched")) * -.2 + rng.random(len(P)) * .05 + (r.loc(P)[1] < .3) * .8, tries=20, r=.40):
            break
    if big and W * D > 15.5:                            # corner office: small meeting table or armchairs
        for g in (G.round_table(rng, 1.2, 4), G.round_table(rng, 1.2, 3, free=.8), G.lounge(rng, "pair")):
            if g.tag == "round":
                ok = S.place(g, S.grid(.1, (0,), r.front.rot), lambda P, q: S.dist(P, ("glass", "punched")) * .3 + np.abs(S.dist(P, ("wall", "part", "pglass", "glass", "punched")) - 1.5), tries=20, r=.40)
            else:
                ok = S.place(g, S.along(("wall", "part"), .1), lambda P, q: S.dist(P, ("glass", "punched")), tries=20, r=.40)
            if ok:
                break
    _corner_plant(r, rng)
    if rng.random() < .8:
        _art(r, rng)
    if rng.random() < .55:
        S.place(G.single("coat_stand"), S.grid(.1, (0,), r.front.rot), lambda P, q: S.dist(P, ("wall", "part", "pglass")) + r.loc(P)[1] * .5, tries=8, r=.38)
    S.place(G.single("waste_bin"), S.grid(.1, (0,), r.front.rot), lambda P, q: S.dist(P, ("wall", "part")) + np.abs(r.loc(P)[1] - r.D + 1.2) * .3, tries=8, r=.38)
    return True


def _table_options(w, d, rng, most=14):
    """tables for a room of net size w (long) x d, largest first: (seats, width, depth, n, ends)"""
    o = []
    for tw, td in ((4.8, 1.2), (4.4, 1.2), (4.0, 1.2), (3.6, 1.2), (3.2, 1.1), (2.8, 1.1), (2.4, 1.1), (2.4, 1.0), (2.1, 1.0), (2.0, .9), (1.8, .9), (1.7, .85)):
        n = int((tw - .1) / .66)
        for ends in (2, 1, 0):
            s = 2 * n + ends
            if s <= most and tw + 1.0 < max(w, d) and td + 2 * G.FREE <= min(w, d) + .02:
                o.append((s, tw, td, n, ends))
    return sorted(o, key=lambda q: (-q[0], q[1]))


def meeting(r, rng, most=10):
    """table in the middle, screen on the end wall, sideboard, plant"""
    S = r.S
    W, D = r.x1 - r.x0, r.D
    for s, tw, td, n, ends in _table_options(W, D, rng, most):
        ax = 0 if W > D else 90
        done = False
        for a in (ax, 90 - ax):
            g = G.table(rng, tw, td, n, ends)
            c = r.net.representative_point() if r.net.centroid is None else r.net.centroid

            def cost(P, q):
                return np.hypot(P[:, 0] - c.x, P[:, 1] - c.y) + .25 * (S.dist(P, ("wall", "part", "pglass", "glass", "punched")) < td / 2 + G.FREE - .02)
            f = S.place(g, S.grid(.05, (a, a + 180) if ends == 1 else (a,), r.front.rot), cost, tries=25, r=.38)
            if f:
                done = True
                break
        if done:
            break
    else:
        if min(W, D) < 2.55:
            return False
        for D0, n in ((1.5, 6), (1.2, 5), (1.2, 4), (1.2, 3)):
            g = G.round_table(rng, D0, n, free=G.FREE if n > 3 else .95)
            c = r.net.centroid
            f = S.place(g, S.grid(.05, (0, 45), r.front.rot), lambda P, q: np.hypot(P[:, 0] - c.x, P[:, 1] - c.y), tries=20, r=.38)
            if f:
                break
        else:
            return False
    p = f[1]
    _tv(r, rng, (p[:2], V2(p[2], p[3])))
    if W * D > 13:
        for k, w, m in (("credenza", 1.6, 2), ("credenza", 1.6, 1), ("credenza", 1.2, 1)):
            if S.place(G.storage(rng, m, k, w), S.along(("wall", "part"), .1), lambda P, q: away(P, [p[:2]]) * -.1 + rng.random(len(P)) * .02, tries=20, r=.38):
                break
    if rng.random() < .75:
        S.place(G.single("whiteboard", tag="board", w=rng.choice([1.5, 1.8])), S.along(("wall", "part"), .1, gap=0), lambda P, q: np.abs(np.abs((P[:, :2] - p[:2]) @ V2(p[2], p[3])) - .2), reach=False)
    _corner_plant(r, rng)
    _art(r, rng)
    return True


def huddle(r, rng):
    """small room for two to four: round table or two sofas"""
    S, W = r.S, r.W
    c = r.net.centroid
    if rng.random() < .5:
        f = S.place(G.round_table(rng, 1.2, 4), S.grid(.05, (0,), r.front.rot), lambda P, q: np.hypot(P[:, 0] - c.x, P[:, 1] - c.y), r=.38)
        if f:
            _tv(r, rng, (f[1][:2], r.front.n))
            _corner_plant(r, rng)
            return True
    f = S.place([G.lounge(rng, "sofa", rug=False), G.lounge(rng, "pair")], S.along(("wall", "part"), .05), lambda P, q: np.abs(r.loc(P)[1] - r.D * .55), r=.38)
    if not f:
        return meeting(r, rng, 4)
    n = left(V2(f[1][2], f[1][3]))                     # the way the sofa looks: the screen hangs over there
    S.place(G.single("tv_wall", tag="tv"), S.along(("wall", "part"), .1, gap=0), lambda P, _: np.where(((P[:, :2] - f[1][:2]) @ n > 1.) & (np.abs((np.stack([-P[:, 3], P[:, 2]], 1)) @ n + 1) < .3), 0, 9) + np.abs((P[:, :2] - f[1][:2]) @ left(n)), tries=1, reach=False)
    if W * r.D > 9:
        S.place([G.lounge(rng, "sofa", rug=False), G.single("armchair_lounge", clear=.5), G.single("pouf")], S.along(("wall", "part"), .05), lambda P, q: away(P, [f[1][:2]]), r=.38)
    _corner_plant(r, rng)
    _art(r, rng)
    return True


def focus(r, rng):
    """two desks side by side or one, for concentrated work"""
    S = r.S
    for n in (2, 1):
        g = G.bench(n, rng, 1.4, .8, both=False, divider=False)
        if S.place(g, S.grid(.05, (0, 90, 180, 270), r.front.rot), lambda P, q: S.dist(P, ("wall", "part")) + S.dist(P, ("glass", "punched")) * .2, r=.38):
            _corner_plant(r, rng)
            _art(r, rng)
            return True
    return False


def consult(r, rng):
    """consultation room: doctor's desk by the window, examination bed along the other wall, basin and cabinet near the door"""
    S = r.S
    W, D = r.W, r.D
    left_door = r.door["t"] < W / 2
    # the bed stands along the side away from the door, the desk along the other wall, both can change sides
    for bs in ((1, -1) if left_door else (-1, 1)):
        T0 = S.copy()
        ok = False
        for w, d in ((1.5, .75), (1.4, .7), (1.2, .7)):
            ds = -bs
            # patient chair towards the door: on the left wall (rot -90) this is the group's +x ... see doctor()
            g = G.doctor(rng, w, d, side=1 if ds < 0 else -1)
            rot = -90 if ds < 0 else 90

            def cost(P, q):
                x, y, _ = r.loc(P)
                return np.abs(r.D - y - w / 2 - .35) + (x if ds < 0 else W - x) * 2
            if S.place(g, S.grid(.05, (rot,), r.front.rot), cost, tries=25, r=.38):
                ok = True
                break
        if ok:
            g = G.exam(rng, side=1 if bs < 0 else -1)
            rot = 90 if bs > 0 else -90
            # head towards the window
            f = S.place([g, G.exam(rng, stool=False, side=1 if bs < 0 else -1)], S.grid(.05, (rot,), r.front.rot), lambda P, q: (W - r.loc(P)[0] if bs > 0 else r.loc(P)[0]) * 2 + np.abs(r.D - r.loc(P)[1] - 1.25), tries=25, r=.36)
            if not f:
                f = S.place(G.exam(rng, stool=False), S.along(("wall", "part"), .1), None, tries=30, r=.36)
            if f:
                break
        S = r.S = T0
    else:
        return False
    S.place(G.basin(rng), S.along(("wall", "part"), .05), lambda P, q: r.loc(P)[1] + (np.abs(r.loc(P)[2]) < 10) * .1, tries=25, r=.36)
    S.place([G.storage(rng, 1, "med", .9), G.storage(rng, 1, "med", .7), G.storage(rng, 1, "low", .9)], S.along(("wall", "part"), .1), lambda P, q: S.dist(P, ("glass", "punched")) * -.3, tries=25, r=.36)
    if rng.random() < .5:
        S.place(G.single("scale_med"), S.along(("wall", "part"), .1), lambda P, q: r.loc(P)[1], tries=10, r=.36)
    _art(r, rng)
    if rng.random() < .6:
        _corner_plant(r, rng, ("plant_snake", "plant_monstera"))
    return True


def treat(r, rng, dental=False):
    """treatment room: bed or dental chair free on both sides, trolley, lamp, worktop with cabinets"""
    S = r.S
    c = r.net.centroid
    done = False
    for g in ([G.exam_free(rng, dental=True)] if dental else []) + [G.exam_free(rng), G.exam_free(rng, lamp=False), G.exam_free(rng, False, False)]:
        f = S.place([g, g.mirror()], S.grid(.05, (0, 180) if r.D >= r.W * .9 else (90, 270, 0, 180), r.front.rot), lambda P, q: np.hypot(P[:, 0] - c.x, P[:, 1] - c.y) + (np.abs(r.loc(P)[2]) < 90) * .15, tries=25, r=.38)
        if f:
            done = True
            break
    if not done:
        return False
    S.place(G.basin(rng), S.along(("wall", "part"), .05), lambda P, q: r.loc(P)[1], tries=25, r=.36)
    for n, w in ((3, .9), (2, .9), (1, .9)):
        if S.place(G.storage(rng, n, "med", w), S.along(("wall", "part"), .1), lambda P, q: S.dist(P, ("glass", "punched")) * -.2, tries=25, r=.36):
            break
    S.place(G.storage(rng, 1, "low", 1.2, top=False), S.along(("wall", "part"), .1), None, tries=25, r=.36)
    if rng.random() < .6:
        S.place(G.single("chair_visitor"), S.along(("wall", "part"), .1, gap=.06), lambda P, q: r.loc(P)[1], tries=15, r=.36)
    _art(r, rng)
    return True


def dental(r, rng):
    return treat(r, rng, True)


def store(r, rng, kinds=("tall", "shelf"), n0=6):
    """shelves along the walls, clear floor in the middle"""
    S, k = r.S, 0
    seq = [(n, kinds[i % len(kinds)]) for i in range(4) for n in (4, 3, 2, 1)]
    placed = 0
    for q in range(4):
        for n in (4, 3, 2, 1):
            kind = kinds[q % len(kinds)]
            w = {"tall": 1.0, "shelf": 1.2, "med": .9, "lockers": 1.2, "low": 1.2}[kind]
            if S.place(G.storage(rng, n, kind, w), S.along(("wall", "part"), .1), lambda P, g: S.dist(P, ("glass", "punched")) * -.2 + (np.abs(r.loc(P)[2]) < 10) * .5, tries=20, r=.36):
                placed += n
                break
        if placed >= n0:
            break
    return placed > 0


def sterile(r, rng):
    """sterile store and preparation: medical cabinets, worktop, trolleys"""
    ok = store(r, rng, ("med",), 5)
    S = r.S
    S.place(G.storage(rng, 1, "low", 1.4, top=False), S.along(("wall", "part"), .1), None, tries=25, r=.36)
    for i in range(2):
        S.place(G.single("med_trolley", clear=.5), S.along(("wall", "part"), .1, gap=.04), None, tries=20, r=.36)
    return ok


def staff(r, rng, wet=False, v=0):
    """staff room: kitchenette, table, lockers"""
    S = r.S
    ks = [G.kitchen(rng, w, True, 0, wet) for w in (2.4, 1.8, 1.2)]
    ks += [k.mirror() for k in ks]
    ok = S.place(ks, S.along(("wall", "part"), .1), lambda P, q: r.loc(P)[1] * .1, tries=25, r=.38)
    c = r.net.centroid
    S.place([G.round_table(rng, 1.2, 4, "cafe_chair"), G.cafe(rng, "wood"), G.cafe(rng, "sq", 2)], S.grid(.1, (0, 90), r.front.rot), lambda P, q: np.hypot(P[:, 0] - c.x, P[:, 1] - c.y), tries=25, r=.38)
    S.place([G.storage(rng, 2, "lockers", 1.2), G.storage(rng, 1, "lockers", 1.2), G.storage(rng, 1, "lockers", .9)], S.along(("wall", "part"), .1), None, tries=25, r=.38)
    S.place([G.lounge(rng, "sofa", False)], S.along(("wall", "part", "glass", "punched"), .1, gap=.12), None, tries=20, r=.38)
    _corner_plant(r, rng)
    _art(r, rng)
    return bool(ok)


def loungeroom(r, rng):
    S = r.S
    ok = S.place([G.lounge(rng, k) for k in ("sofa3", "corner", "sofa2", "sofa", "pair")], S.along(("wall", "part"), .1), lambda P, q: S.dist(P, ("glass", "punched")) * .1, tries=25, r=.38)
    _corner_plant(r, rng)
    _art(r, rng)
    return bool(ok)


def imaging(r, rng):
    """ultrasound or small diagnostics: bed free on both sides, the unit (screen on a trolley) at its head, worktop, cabinets"""
    S = r.S
    c = r.net.centroid
    for lamp in (False, None):
        g = G.exam_free(rng, False, False) if lamp is None else G.scanner(rng)
        if S.place([g, g.mirror()], S.grid(.05, (0, 180, 90, 270), r.front.rot), lambda P, q: np.hypot(P[:, 0] - c.x, P[:, 1] - c.y) + (np.abs(r.loc(P)[2]) < 90) * .1, tries=30, r=.38):
            break
    else:
        return False
    for w, d in ((1.4, .7), (1.2, .7)):
        g = G.doctor(rng, w, d, 1, 0)
        if S.place([g, g.mirror()], S.along(("wall", "part"), .05, gap=0), lambda P, q: np.abs(r.loc(P)[1] - r.D * .7) * .2, tries=25, r=.36):
            break
    S.place(G.basin(rng), S.along(("wall", "part"), .05), lambda P, q: r.loc(P)[1], tries=25, r=.36)
    S.place([G.storage(rng, 2, "med", .9), G.storage(rng, 1, "med", .9)], S.along(("wall", "part"), .1), None, tries=25, r=.36)
    _art(r, rng)
    return True


def lab(r, rng):
    """taking blood and small tests: chairs with trolleys, worktop with cabinets, basin, refrigerator, desk"""
    S = r.S
    n = 0
    for _ in range(3 if r.net.area > 15 else 2):
        used = [p[:2] for t, p, _ in S.groups if t == "blood"]
        n += bool(S.place(G.blood(rng), S.along(("wall", "part", "glass"), .1, gap=.04), lambda P, q: np.abs(away(P, used) - 1.9) * .5 if used else S.dist(P, ("glass", "punched")) * .1, tries=20, r=.36))
    if not n:
        return False
    S.place(G.basin(rng), S.along(("wall", "part"), .05), lambda P, q: r.loc(P)[1], tries=25, r=.36)
    for k in (3, 2, 1):
        if S.place(G.storage(rng, k, "low", 1.2, top=False), S.along(("wall", "part"), .1), None, tries=25, r=.36):
            break
    S.place(G.single("fridge", clear=.8), S.along(("wall", "part"), .1, gap=.02), None, tries=15, r=.36)
    for w in (1.4, 1.2):
        g = G.doctor(rng, w, .7, 1, 0)
        if S.place([g, g.mirror()], S.along(("wall", "part"), .05, gap=0), None, tries=20, r=.36):
            break
    S.place([G.storage(rng, 2, "med", .9), G.storage(rng, 1, "med", .9)], S.along(("wall", "part"), .1), None, tries=20, r=.36)
    _art(r, rng)
    return True


def recovery(r, rng):
    """beds side by side with screens between them, a chair for whoever comes along, a place for the nurse"""
    S = r.S
    for n in (4, 3, 2):
        f = S.place([G.beds(rng, n), G.beds(rng, n, 1.95)], S.along(("wall", "part"), .1), lambda P, q: r.loc(P)[1] * -.1, tries=25, r=.38)
        if f:
            break
    else:
        return treat(r, rng)
    g = G.doctor(rng, 1.4, .7, 1, 0)
    S.place([g, g.mirror()], S.along(("wall", "part"), .05, gap=0), lambda P, q: r.loc(P)[1], tries=25, r=.36)
    S.place(G.basin(rng), S.along(("wall", "part"), .05), lambda P, q: r.loc(P)[1], tries=25, r=.36)
    S.place([G.storage(rng, 2, "med", .9), G.storage(rng, 1, "med", .9)], S.along(("wall", "part"), .1), None, tries=20, r=.36)
    _corner_plant(r, rng, ("plant_snake", "plant_monstera"))
    _art(r, rng)
    return True


def assist(r, rng):
    """administration: two to four desks, cabinets"""
    S = r.S
    c = r.net.centroid
    got = 0
    for n, both, L in ((2, True, 1.6), (2, True, 1.4), (1, True, 1.6), (1, True, 1.4), (2, False, 1.6), (2, False, 1.4), (1, False, 1.6), (1, False, 1.4)):
        g = G.bench(n, rng, L, both=both, divider=both)
        if S.place(g, S.grid(.05, (0, 90, 180, 270), r.front.rot), (lambda P, q: np.hypot(P[:, 0] - c.x, P[:, 1] - c.y)) if both else (lambda P, q: S.dist(P, ("wall", "part"))), tries=20, r=.38):
            got = g.meta["desks"]
            break
    if not got:
        return False
    for k, kind in ((3, "tall"), (2, "tall"), (2, "low"), (1, "tall")):
        if S.place(G.storage(rng, k, kind, 1.0), S.along(("wall", "part"), .1), lambda P, q: S.dist(P, ("glass", "punched")) * -.1, tries=25, r=.38):
            break
    _corner_plant(r, rng)
    _art(r, rng)
    return True


FURNISH = {"imaging": imaging, "control": focus, "lab": lab, "recovery": recovery, "assist": assist, "private": private, "ceo": lambda r, g: private(r, g, True), "meeting": meeting, "board": lambda r, g: meeting(r, g, 16), "huddle": huddle, "focus": focus, "consult": consult, "treat": treat, "treat2": treat, "dental": dental, "dental2": dental, "dental3": dental,
           "store": store, "sterile": sterile, "staff": staff, "lounge": loungeroom}


def furnish(lay, r, rng, pos=("a", "b"), w=.9, free=None, **k):
    """door + furniture: tries the door positions in the given order, keeps the first that works; free(point) tells whether one can stand outside"""
    for p in (*pos, r.front.L / 2):
        if not lay.door(r, p, w):
            continue
        d = r.door
        out = Point(r.front.p(d["t"], -.65))
        if lay.free.distance(out) > .01 or any(c.distance(out) < .50 for c in lay.o.columns) or (free and not free(out.coords[0])):
            continue
        lay.room_space(r)
        if FURNISH[r.type](r, rng, **k):
            r.S.zones.append((r.zone, list(r.net.exterior.coords)[:-1]))
            return True
    return False
