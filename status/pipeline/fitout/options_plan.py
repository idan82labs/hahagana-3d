#!/usr/bin/env python3
"""options_plan - the layouts open, exec, clinic, studio and shell of one office.

Every layout is built several times with different seeds and the best one is kept (score()).  One attempt:
  1. rooms along the facades (strip): partitions at mullions or inside piers, one common front line, corner rooms where two facades meet
  2. rooms in the depth of the floor (inner): in corners and beside other rooms, never in front of the glass
  3. the open floor: what belongs to the entrance, to the water connection and to the daylight first, then storage, booths, plants, pictures
  4. what is still empty gets seats and plants (fill)
Nothing may stand in a door swing, and every door, desk, cabinet and seat must stay within reach by a passage of 0.90 m (rooms 1.0-1.1 m)."""
import math

import cv2
import numpy as np
from shapely.geometry import LineString, Point, Polygon
from shapely.geometry.polygon import orient
from shapely.ops import unary_union

import options_groups as G
import options_rooms as R
from options_merge import numbers
from options_lib import DOOR, OWN, RES, Group, V2, away, corners, left, parts, rad
from options_rooms import Layout, T, furnish

INF = 1e9
#          net width: least, wanted, most
WIDTH = {"private": (2.52, 2.85, 3.75), "ceo": (3.40, 4.05, 5.40), "meeting": (3.15, 4.0, 4.7), "board": (3.9, 5.4, 6.8), "huddle": (2.5, 2.7, 3.3), "focus": (2.5, 2.7, 3.4),
         "consult": (2.58, 2.9, 3.75), "treat": (2.85, 3.4, 4.6), "dental": (2.85, 3.3, 4.4), "lounge": (3.3, 4.0, 6.0), "staff": (2.6, 3.4, 5.0), "sterile": (2.4, 2.8, 4.2), "store": (1.8, 2.6, 3.6), "imaging": (3.6, 4.4, 5.6),
         "control": (1.9, 2.5, 3.0), "lab": (2.9, 3.8, 5.6), "treat2": (3.0, 3.6, 4.6), "dental2": (2.85, 3.3, 4.4), "dental3": (2.85, 3.3, 4.4), "recovery": (4.4, 5.6, 7.2), "assist": (3.4, 4.2, 5.6), "bay": (3.2, 4.2, 5.8)}      # bay = open piece of the facade between rooms


# ------------------------------------------------------------------ rooms along a facade
def outline(lay):
    g = parts(lay.free)
    return lay.outline(orient(g[0], 1.)) if g else []


def cut_positions(e, step=.05):
    out = []
    for a, b in e.at:
        n = max(0, int((b - a) / step))
        out += [a + (b - a) * i / n for i in range(n + 1)] if n else [(a + b) / 2]
    return np.array(sorted(out))


def corner_angle(E, i, end):
    """interior angle in degrees between edge i and its neighbour at the start (0) or end (1)"""
    a, b = (E[i - 1], E[i]) if end == 0 else (E[i], E[(i + 1) % len(E)])
    t = math.degrees(math.atan2(a.u[0] * b.u[1] - a.u[1] * b.u[0], a.u @ b.u))
    return 180 - t


def columns_in(lay, e, D):
    """columns in the frame of an edge: (s0, s1, h0, h1)"""
    out = []
    for g in lay.o.columns:
        c = np.array(g.exterior.coords) - e.a
        s, h = c @ e.u, c @ e.n
        if h.min() < D and h.max() > 0 and s.max() > 0 and s.min() < e.L:
            out.append((s.min(), s.max(), h.min(), h.max()))
    return out


def divide(lay, e, D, seq, start=None, end=None):
    """partition positions (centre lines) for a sequence of rooms along edge e; start / end: None = the room reaches the end of the facade,
    otherwise the range in which the first / last partition may stand.  -> (cost, [n + 1 positions]) or None"""
    P = cut_positions(e)
    cols = columns_in(lay, e, D)
    pc = np.zeros(len(P))
    for a, b, h0, h1 in cols:
        gap = np.maximum(a - P, P - b) - .05
        pc += np.where((P > a - .03) & (P < b + .03), .01, np.where((P > a - .40) & (P < b + .40), .22, 0)) + np.where((gap > .006) & (gap < .105), .9, 0)
    t2 = .05
    first = (np.array([-t2]), np.zeros(1)) if start is None else (P[(P >= start[0]) & (P <= start[1])], pc[(P >= start[0]) & (P <= start[1])])
    last = (np.array([e.L + t2]), np.zeros(1)) if end is None else (P[(P >= end[0]) & (P <= end[1])], pc[(P >= end[0]) & (P <= end[1])])
    if not len(first[0]) or not len(last[0]):
        return None
    pos, cost, back = first[0], first[1], []
    for i, ty in enumerate(seq):
        q, qc = last if i == len(seq) - 1 else (P, pc)
        w = q[None, :] - pos[:, None] - 2 * t2
        lo, ta, hi = WIDTH[ty]
        c = np.where((w < lo - .003) | (w > hi + .003), INF, ((w - ta) / ta) ** 2 * 6)
        for a, b, h0, h1 in cols:                       # a column in the middle of a room costs more than one at its side
            mid = (a + b) / 2
            inn = (pos[:, None] + t2 < mid) & (q[None, :] - t2 > mid)
            off = np.minimum(np.abs(mid - pos[:, None]), np.abs(q[None, :] - mid))
            c = c + np.where(inn, .10 + .12 * np.minimum(off, 1.5), 0)
        tot = cost[:, None] + c + qc[None, :]
        k = tot.argmin(0)
        back.append((pos, k))
        pos, cost = q, tot[k, np.arange(len(q))]
        if not len(cost) or cost.min() >= INF:
            return None
    j = int(cost.argmin())
    cc = float(cost[j])
    cut = [pos[j]]
    for p, k in back[::-1]:
        j = int(k[j])
        cut.append(p[j])
    return cc, [float(c) for c in cut[::-1]]


def front_depths(E, i, lo, hi, t, to_start, to_end, step=.1, want=None):
    """net depths for a strip along edge i: where its front meets another facade it has to end at one of the mullions there"""
    e, out = E[i], None
    for j, g in enumerate(E):
        if j == i or not g.glazed:
            continue
        near0, near1 = math.dist(g.b, e.a) < .6, math.dist(g.a, e.b) < .6
        if (near0 and to_start) or (near1 and to_end):
            k = .05 + .5 * t * (1 / max(.35, abs(g.u @ e.n)) - 1)
            q = [(g.p(x) - e.a) @ e.n - t / 2 for a, b in g.at for x in ((a + k, (a + b) / 2, b - k) if b > a + 2 * k else ((a + b) / 2,))]
            q = [d for d in q if lo <= d <= hi]
            out = q if out is None else [d for d in out if any(abs(d - p) < .02 for p in q)]
    if out is None:
        out = list(np.arange(lo, hi + .01, step))
    return sorted(out, key=lambda d: abs(d - (want or (lo + hi) / 2)))


def cells(lay, E, i, D, cut):
    """net polygons of the rooms between the cuts"""
    e, out = E[i], []
    g = parts(lay.free)[0]
    for k, (a, b) in enumerate(zip(cut[:-1], cut[1:])):
        s0, s1 = a + .05, b - .05
        if k == 0 and a < 0:                            # slanted neighbour: the room takes the wedge as well
            w = corner_angle(E, i, 0)
            s0 = -(D * math.tan(rad(min(w, 150) - 90)) + .3 if w > 91 else .0) - .02
        if k == len(cut) - 2 and b > e.L:
            w = corner_angle(E, i, 1)
            s1 = e.L + (D * math.tan(rad(min(w, 150) - 90)) + .3 if w > 91 else .0) + .02
        q = Polygon([e.p(s0, -.1), e.p(s1, -.1), e.p(s1, D), e.p(s0, D)])
        c = Point(e.p((max(s0, 0) + min(s1, e.L)) / 2, min(D * .5, 1.5)))
        p = [x for x in parts(q.intersection(g)) if x.distance(c) < .3]
        if not p:
            return None
        out.append(p[0])
    return out


def strip(lay, side, D, seq, kind, start=None, end=None):
    """rooms along the facade `side` (index of the edge in outline(lay)); returns the rooms or None"""
    E = outline(lay)
    e = E[side]
    d = divide(lay, e, D, seq, start, end)
    if not d:
        return None
    N = cells(lay, E, side, D, d[1])
    if not N:
        return None
    out = []
    for ty, net in zip(seq, N):
        if ty == "bay":
            continue
        k = kind[ty] if isinstance(kind, dict) else kind
        r = lay.room(net, ty, e.n, k)
        if r is None:
            return None
        r.facade = e.side
        out.append(r)
    return out


# ------------------------------------------------------------------ rooms in the depth of the floor
def inner(lay, type, sizes, kind, cost, r=.50, top=7, aisle=1.15, lean=.6):
    """room against a wall away from the facades; sizes = [(width along the wall, depth)], cost(P: middle points, w, d) -> array.  Adds the best one"""
    S = lay.S or lay.open_space()
    E = S.edges
    cand = []
    for i, e in enumerate(E):
        if e.glazed or e.L < 1.0:
            continue
        a0, a1 = [q if q < 155 else 270 for q in (corner_angle(E, i, 0), corner_angle(E, i, 1))]     # 180 = the wall goes on: nothing to lean on
        for w, d in sizes:
            xs = []
            if e.L >= w - .02 or a0 > 181 or a1 > 181:
                if e.L >= w + .1 - .02:
                    xs += [(0. if a0 < 181 else .10, 0), (e.L - w - (0. if a1 < 181 else .10), 1)]
                    if e.L > 2 * w + 3:
                        xs += [(x, 2) for x in np.arange(w + .1, e.L - 2 * w, .5)]
            if abs(e.L - w) < .75 and a0 < 181 and a1 < 181:
                xs = [(0., 3)]
            for x, how in xs:
                ww = e.L if how == 3 else w
                f0, f1 = (how in (0, 3) and a0 < 181), (how in (1, 3) and a1 < 181)
                x0, x1 = x - (0 if f0 else .1), x + ww + (0 if f1 else .1)
                cand.append((e, x, ww, d, f0, f1, x0, x1, a0, a1))
    if not cand:
        return None
    ok = []
    for c in cand:
        e, x, w, d, f0, f1, x0, x1, a0, a1 = c
        t = T[kind]
        g = Group("block", hull=True).body(0, 0, x1 - x0 - .004, d + t - .004, z1=2.95).clear(0, d / 2 + t / 2 + aisle / 2, min(1.3, w), aisle)
        q = e.p((x0 + x1) / 2, (d + t) / 2)
        P = V2(q[0], q[1], e.u[0], e.u[1])
        if not S.fits(g, P[None])[0]:
            continue
        m = V2(*e.p(x + w / 2, d / 2))
        v = float(cost(m[None], w, d)[0]) - .5 * (f0 + f1) + lean * (e.kind != "wall")
        ok.append((v, c, g, P))
    ok.sort(key=lambda o: o[0])
    best = None
    for v, c, g, P in ok[:top]:
        if v > 1e6 or not S.reachable(g, P, r):
            continue
        e, x, w, d, f0, f1, x0, x1, a0, a1 = c
        L2 = lay.copy()
        ex0 = d * math.tan(rad(min(a0, 140) - 90)) + .02 if f0 and a0 > 91 else (.02 if f0 else 0)
        ex1 = d * math.tan(rad(min(a1, 140) - 90)) + .02 if f1 and a1 > 91 else (.02 if f1 else 0)
        net = Polygon([e.p(x - ex0, -.02), e.p(x + w + ex1, -.02), e.p(x + w + ex1, d), e.p(x - ex0, d)]).intersection(lay.free)
        if not parts(net) or any(q.glazed and net.distance(LineString([q.a, q.b])) < .30 for q in E):      # never at the glass: partitions would miss the mullions
            continue
        rm = L2.room(net, type, e.n, kind)
        if rm is None or rm.net.area < .93 * w * d or rm.W < min(w, 2.4) * .93 or not parts(L2.free):
            continue
        S2 = doors_first(L2, [rm], r, bool(len(L2.rooms) % 2))
        if S2 is None or L2.lost > 1.2 or in_door(L2, len(lay.walls)) > .028:
            continue
        wk = S2.walk(r=r)
        v += dead(S2, wk) * .8 + L2.lost + 1.5 * slits(L2, len(lay.walls))
        if best is None or v < best[0]:
            best = (v, L2, rm)
    if best:
        lay.__dict__.update(best[1].__dict__)
        return best[2]
    return None


def in_door(lay, first=0):
    """m2 of the walls from `first` on that stand in front of a door of the building (a wall beside a door may touch its zone)"""
    o = lay.o
    if not hasattr(o, "_front"):
        o._front = unary_union([Polygon([d.c - left(d.n) * d.w / 2, d.c + left(d.n) * d.w / 2, d.c + left(d.n) * d.w / 2 + d.n * .7, d.c - left(d.n) * d.w / 2 + d.n * .7]) for d in o.doors])
    g = unary_union([LineString([w["a"], w["b"]]).buffer(w["t"] / 2, cap_style=2) for w in lay.walls[first:] if math.dist(w["a"], w["b"]) > .03])
    return max((q.area for q in parts(g.intersection(o._front))), default=0)


def slits(lay, first=0):
    """how many of the walls from `first` on run beside a wall or a column with a gap of 6 to 100 mm"""
    n = 0
    F = [(e.a, e.b) for e in lay.o.edges if not e.glazed] + [(p, q) for c in lay.o.columns if len(c.exterior.coords) < 8 for p, q in zip(np.array(c.exterior.coords)[:-1], np.array(c.exterior.coords)[1:])]
    F = [(np.asarray(p, float), np.asarray(q, float)) for p, q in F]
    for w in lay.walls[first:]:
        L = math.dist(w["a"], w["b"])
        if L < .3:
            continue
        u = (w["b"] - w["a"]) / L
        m = left(u)
        for p, q in F:
            v = q - p
            k = math.hypot(*v)
            if k < .15 or abs(v @ m) > .03 * k:
                continue
            s = sorted(((p - w["a"]) @ u, (q - w["a"]) @ u))
            g = abs(((p + q) / 2 - w["a"]) @ m) - w["t"] / 2
            n += min(s[1], L) - max(s[0], 0) > .12 and (.006 < g < .10 or w["kind"] == "partition_glass" and g <= .006 and abs(g + w["t"] / 2) < .06)      # glass along the face of a column
    return n


def dead(S, walk=None, r=.45):
    """floor (m2) that nobody can get to"""
    w = S.walk(r=r) if walk is None else walk
    d = cv2.distanceTransform((~w).astype(np.uint8), cv2.DIST_L2, 3)
    return float(((S.free > 0) & (d > (r + .06) / RES)).sum()) * RES * RES


# ------------------------------------------------------------------ desks in rows
def field(S, e, rng, want, axis=None, kmax=4, gaps=(.9, .75, 1.1), head=.5, lengths=(1.6, 1.5, 1.4), pitch=3.35):
    """rows of double benches at right angles to the facade edge e, each as long as the floor behind it allows; axis = direction of the facade in degrees or
    None (its own).  Puts them down, returns the number of desks"""
    th = e.rot if axis is None else axis
    u = V2(math.cos(rad(th)), math.sin(rad(th)))
    n = left(u)
    step = .05
    s = np.arange(.4, e.L * (e.u @ u) - .4, step)
    if len(s) < 3 or want < 2:
        return 0
    base = e.a + u * s[:, None]                         # foot points; the glass may recede from them when the rows are not at right angles to it
    if abs(e.n @ n) < .999:
        t = ((e.a - base) @ e.n) / (n @ e.n)
        base = base + n * t[:, None]
    dirs = np.tile([n[0], n[1]], (len(s), 1))
    m, N, best = int(round(pitch / step)), len(s), None
    for L in lengths:
        for h in gaps:
            K = np.zeros(N, int)                        # longest row that fits at every position
            for k in range(kmax, 0, -1):
                i = np.nonzero(K == 0)[0]
                if len(i):
                    K[i[S.fits(G.bench_hull(k, L), np.concatenate([base[i] + n * (h + k * L / 2), dirs[i]], 1))]] = k
            if not K.any():
                continue
            val = np.where(K > 0, 2 * K - .8, 0).tolist()   # best set of rows at least one pitch apart
            F, take = [0.] * (N + 1), [False] * N
            for i in range(N):
                q = val[i] + (F[i - m + 1] if i >= m else 0)
                take[i] = val[i] > 0 and q > F[i] + 1e-9
                F[i + 1] = q if take[i] else F[i]
            J, i = [], N - 1
            while i >= 0:
                if take[i]:
                    J.append(i)
                    i -= m
                else:
                    i -= 1
            J = J[::-1]
            ks = [int(K[j]) for j in J]
            while len(J) > 1 and 2 * (sum(ks) - min(ks)) >= want - 1:     # more than needed: the shortest rows go
                q = ks.index(min(ks))
                del J[q], ks[q]
            while 2 * sum(ks) > want + 1 and max(ks) > 1:
                ks[ks.index(max(ks))] -= 1
            for _ in range(3):                          # spread them evenly
                for q in range(len(J)):
                    lo = J[q - 1] + m if q else 0
                    hi = J[q + 1] - m if q < len(J) - 1 else N - 1
                    ok = [i for i in range(lo, hi + 1) if K[i] >= ks[q]]
                    if not ok:
                        continue
                    x0 = J[q - 1] if q else None
                    x1 = J[q + 1] if q < len(J) - 1 else None
                    if x0 is not None and x1 is not None:
                        J[q] = min(ok, key=lambda i: abs(i - (x0 + x1) / 2))
                    else:                               # end row: a comfortable pitch, otherwise the middle of its place
                        run = [i for i in ok if abs(i - J[q]) <= len(ok)]
                        if x0 is None and x1 is None:
                            J[q] = run[len(run) // 2]
                        else:
                            J[q] = min(run, key=lambda i: abs(abs(i - (x0 if x0 is not None else x1)) - 4.08 / step))
            c = 2 * sum(ks)
            gap = min([b - a for a, b in zip(J[:-1], J[1:])], default=80) * step
            v = -min(c, want) + max(0, c - want) * .75 - .3 * min(gap, 4.08) + abs(h - .9) * .4 - (L - 1.4) * 3 + .15 * len(J) + .25 * (max(ks) - min(ks))
            if best is None or v < best[0]:
                best = (v, L, h, list(J), ks)
    if best is None:
        return 0
    _, L, h, J, ks = best
    got = 0
    hd = rng.choice(["low", "plant"]) if rng.random() < head else None
    for j, k0 in zip(J, ks):
        for k, hh in [(k0, hd)] * bool(hd) + [(k, None) for k in range(k0, 0, -1)]:
            g = G.bench(k, rng, L, head=hh)
            q = base[j] + n * (h + k * L / 2)
            P = V2(q[0], q[1], n[0], n[1])
            if S.fits(g, P[None])[0] and S.reachable(g, P):
                S.add(g, P)
                got += 2 * k
                break
    return got


def fields(S, rng, want, **k):
    """desks at all facades, best facade first, until there are enough"""
    got = 0
    E = sorted([e for e in S.edges if e.glazed and e.L > 2.4], key=lambda e: -e.L * rng.uniform(.75, 1.25))
    for e in E:
        if got >= want - 1:
            break
        opts = [None]
        r = (e.rot - S.axis) % 90
        if .5 < min(r, 90 - r) < 30:
            opts = [None, e.rot + ((90 - r) if r > 45 else -r)]
            if rng.random() < .5 or e.L < 8:
                opts = opts[::-1]
        for a in opts[:1]:
            got += field(S, e, rng, want - got, a, **k)
    return got


# ------------------------------------------------------------------ the open floor
def near_door(o, P, d0):
    """how far a pose is from the wanted distance to the entrance"""
    return np.abs(np.hypot(*(P[:, :2] - o.main.c).T) - d0) if o.main else np.zeros(len(P))


def looks_at(P, p):
    """0 = the front of the pose looks at point p ... 1 = away from it"""
    v = np.asarray(p, float) - P[:, :2]
    v = v / np.maximum(np.hypot(*v.T), 1e-6)[:, None]
    return (1 - (-P[:, 3] * v[:, 0] + P[:, 2] * v[:, 1])) / 2


def put_kitchen(S, o, rng, w=2.4, table=None, dry=True):
    """kitchenette at the drawn water connection; far from water a dry coffee point"""
    if o.water:
        best = None
        W = [w] + [x for x in (2.4, 1.8, 1.5, 1.2) if x < w]
        for ww in W:
            for v in (0, 1, 2) if ww >= 1.7 else (0,):
                for sd in (1, -1):
                    for fr in ((True, False) if ww > 1.3 else (False,)):
                        g = G.kitchen(rng, ww, fr, v, True, sd)
                        P = S.along(("wall", "part"), .1)(g)
                        if not len(P):
                            continue
                        X = g.items[0]["sink"][0]
                        q = P[:, :2] + P[:, 2:4] * X - np.stack([-P[:, 3], P[:, 2]], 1) * .33       # the sink on the wall
                        c = np.full(len(P), INF * 2)
                        for p, lim in o.water:
                            d = np.hypot(q[:, 0] - p[0], q[:, 1] - p[1])
                            c = np.minimum(c, np.where(d < lim + .35, d * .3, INF * 2))
                        ok = c < INF
                        if not ok.any():
                            continue
                        P, c = P[ok], c[ok] + S.dist(P[ok], ("glass", "punched")) * -.12 + (0 if fr else .8) + (w - ww) * .9
                        f = S.best(g, P, lambda a, b: c[[int(np.nonzero((P == x).all(1))[0][0]) for x in a]], tries=6)
                        if f and (best is None or f[2] < best[2]):
                            best = f
            if best:
                break
        if best:
            S.add(best[0], best[1])
            return "wet"
    if not dry:
        return None
    for ww in (min(w, 2.0), 1.4, 1.2):
        for g in (G.kitchen(rng, ww, True, 0, False, 1), G.kitchen(rng, ww, False, 0, False, 1)):
            if S.place(g, S.along(("wall", "part"), .1), lambda P, q: near_door(o, P, 3.5) * .3 - S.dist(P, ("glass", "punched")) * .15, tries=12):
                return "dry"
    return None


def fill(S, o, rng, kinds, limit, least=1.35, most=6, r=.55):
    """seats for the empty places: the biggest free circle gets the first group that fits near its middle.  kinds(radius, middle) -> [(function that makes a
    group, 'wall' | 'grid')]; limit = {tag: how many of a kind there may be on the whole floor}"""
    n, dead_pts = 0, []
    m = np.ones_like(S.free)
    for c in corners(S.obs[(S.typ & DOOR) > 0]):
        cv2.fillConvexPoly(m, S.px(c), 0, shift=4)
    for _ in range(most * 2):
        d = cv2.distanceTransform(S.free & m, cv2.DIST_L2, 3) * RES
        for p in dead_pts:
            i, j = S.cell(p)
            k = int(1.2 / RES)
            d[max(0, i - k):i + k, max(0, j - k):j + k] = 0
        i, j = np.unravel_index(d.argmax(), d.shape)
        if d[i, j] < least or n >= most:
            break
        c = S.o + (np.array((j, i)) + .5) * RES
        rr, done = d[i, j], False
        have = [q[0] for q in S.groups]
        for f, mode in kinds(rr, c):
            g = f()
            if have.count(g.tag) >= limit.get(g.tag, 99) or g.tag == "plant" and any(t == "plant" and math.dist(p[:2], c) < 3.2 for t, p, _ in S.groups):
                continue
            P = (S.along(("wall", "part", "pglass"), .1) if mode == "wall" else S.grid(.15, (0, 90)))(g)
            if len(P):
                P = P[np.hypot(P[:, 0] - c[0], P[:, 1] - c[1]) < rr + (1.6 if mode == "wall" else .5)]
            if len(P) and S.place(g, P, lambda a, b: np.hypot(a[:, 0] - c[0], a[:, 1] - c[1]), tries=8, r=r):
                done, n = True, n + 1
                break
        if not done:
            dead_pts.append(c)
    return n


def where(S, c):
    """distance of a point to the glass and to the kitchen"""
    k = [p[:2] for t, p, _ in S.groups if t == "kitchen"]
    return float(S.dist(np.array([c]), ("glass", "punched"))[0]), (math.dist(k[0], c) if k else 9.)


def dress(S, o, rng, plants=3, arts=3, kinds=("plant_ficus", "plant_monstera", "plant_palm", "plant_snake")):
    """plants in corners and at the glass, pictures on free walls"""
    seen = [V2(*e) for e in o.eyes]
    for i in range(plants):
        k = [kinds[(i + int(rng.integers(4))) % len(kinds)], "plant_snake"]
        for q in k:
            g = G.plant(rng, q)
            used = [p[:2] for t, p, _ in S.groups if t == "plant"]

            def cost(P, _):
                w = S.dist(P, ("wall", "part", "pglass"))
                gl = S.dist(P, ("glass", "punched"))
                return np.minimum(w, 2) + np.minimum(gl, 2) * .5 + np.where(away(P, used) < 2.5, 4, 0) + np.where(away(P, seen) < 1.1, 3, 0) + rng.random(len(P)) * .15
            b = S.best(g, S.grid(.12, (0,)), cost, tries=10)
            if b and b[2] < 2.5:                         # in a corner, at a wall or at the glass, not in the middle of the floor
                S.add(b[0], b[1])
                break
    for i in range(arts):
        g = G.art(rng)
        used = [p[:2] for t, p, _ in S.groups if t == "art"]
        if not S.place(g, S.along(("wall", "part"), .15, gap=0, ends=.15), lambda P, q: np.where(away(P, used) < 2.2, 50, 0) + S.dist(P, ("glass", "punched")) * .02 + rng.random(len(P)), reach=False):
            break


def storage_walls(S, o, rng, n, kinds=("tall", "low", "lockers", "shelf"), most=4, cost=None):
    """n running groups of cabinets along the walls"""
    got = 0
    for i in range(n):
        k = kinds[i % len(kinds)]
        w = {"tall": 1.0, "low": 1.2, "lockers": 1.2, "shelf": 1.4, "credenza": 1.6}[k]
        for m in range(most, 0, -1):
            g = G.storage(rng, m, k, w)
            half = m * w / 2
            c = cost or (lambda P, q: -.10 * S.dist(P, ("glass", "punched")) + (S.dist(P, ("glass", "punched")) < half + .5) * 3 + rng.random(len(P)) * .3)
            if S.place(g, S.along(("wall", "part"), .1), c, tries=8):
                got += m
                break
    return got


# ------------------------------------------------------------------ the layouts
def open_plan(o, rng, v):
    A = o.area
    lay = Layout(o)
    lay.rng = rng
    want = A / 8.8
    nm = 0 if A < 50 or (A < 64 and v % 2) else 1 if A < 105 else 2 if A < 215 else 3 if A < 330 else 4 + max(0, int((A - 330) / 130))
    nb = 1 if A < 105 else 2 if A < 240 else 3 + max(0, int((A - 330) / 120))
    lay.open_space()
    gl = lambda P: lay.S.dist(P, ("glass", "punched"))
    door = lambda P: np.hypot(*(P[:, :2] - o.main.c).T)
    sizes = [(4.2, 3.35), (3.35, 4.2), (4.8, 3.4), (3.4, 4.8)] if A > 90 else [(3.2, 3.3), (3.5, 3.2), (3.2, 3.9), (3.9, 3.2)]
    small = [(3.2, 3.3), (3.3, 3.2), (3.2, 3.9), (3.9, 3.2)]
    tiny = [(2.6, 2.6), (2.6, 3.0), (3.0, 2.6)]
    made = 0
    for i in range(nm):
        sz = [(6.2, 4.2), (4.2, 6.2)] + sizes if i == 0 and A > 480 else sizes if i == 0 or (A > 215 and i < max(3, nm / 2)) else small
        r = None
        if v % 3 != 2 or made:
            r = inner(lay, "meeting", sz, "partition_glass", lambda P, w, d: -.30 * np.minimum(gl(P), 8) + .06 * door(P) + rng.random(len(P)) * .9)
        if r is None:                                    # shallow floor: a room at the end of the facade
            r = end_room(lay, "meeting", rng, D=(3.2, 4.4))
        if r is None and A < 105:
            r = inner(lay, "huddle", tiny, "partition_glass", lambda P, w, d: -.30 * np.minimum(gl(P), 8) + rng.random(len(P)) * .5)
        if r is None:
            continue
        made += 1
    if lay.rooms and not furnish_all(lay, rng, lay.rooms):
        return None
    return open_floor(lay, lay.open_space(), o, rng, v, A, want, nb)


def open_floor(lay, S, o, rng, v, A, want, nb):
    """what stands outside the rooms: kitchenette, lounge, rows of desks, booths, storage, plants"""
    kw = 1.8 if A < 60 else 2.4 if A < 215 else 3.0
    lay.water = put_kitchen(S, o, rng, kw)
    if v % 2 == 0:
        lounges(S, o, rng, A)
    d = fields(S, rng, want, kmax=4 if A > 90 else 3)
    if d < want * .8:
        d += more_desks(S, rng, want - d)
    if v % 2:
        lounges(S, o, rng, A)
    for i in [2] * max(1, nb // 2) + [1] * (nb % 2):
        used = [p[:2] for t, p, _ in S.groups if t == "booth"]
        for j in range(i, 0, -1):
            if nb >= j and S.place(G.booths(rng, j), S.along(("wall", "part", "pglass"), .1), lambda P, q: -.25 * np.minimum(S.dist(P, ("glass", "punched")), 6) + np.where(away(P, used) < 7, 2, 0) + rng.random(len(P)) * .4, tries=10):
                break
    S.place([G.printer(rng), G.printer(rng, 0)], S.along(("wall", "part"), .1), lambda P, q: -.2 * S.dist(P, ("glass", "punched")) + rng.random(len(P)) * .4, tries=10)
    storage_walls(S, o, rng, 2 if A < 105 else 4 if A < 240 else 6 + int(A / 200), ("tall", "lockers", "low", "shelf"))
    S.place(G.single("coat_stand"), S.along(("wall", "part"), .1), lambda P, q: near_door(o, P, 1.6), tries=10)
    lay.desks = d

    def kinds(r, c):
        g, k = where(S, c)
        L = lambda x: (lambda: G.lounge(rng, x))
        if k < 5.0:
            return [(lambda: G.high_table(rng, 2.4, 3), "grid"), (lambda: G.cafe(rng, "wood"), "grid"), (lambda: G.cafe(rng, "sq", 2), "grid"), (L("pair"), "wall")]
        if d < want - 1 and g < 7:
            return [(lambda: G.sitstand(rng), "grid"), (lambda: G.round_table(rng, 1.2, 4), "grid"), (L("sofa2"), "wall"), (L("pair"), "wall")]
        free = [(L("face"), "grid"), (lambda: G.high_table(rng, 2.4, 3), "grid")] if r > 1.9 else []
        return free + [(lambda: G.round_table(rng, 1.2, 4), "grid"), (L("corner"), "wall"), (L("sofa2"), "wall"), (L("pair"), "wall"), (lambda: _divider(rng), "grid")]
    fill(S, o, rng, kinds, {"high": 1 if A < 250 else 2 + int(A / 450), "cafe": 1 if A < 110 else 2 + int(A / 300), "round": 1 + int(A / 110), "lounge": 1 + int(A / 90), "sitstand": 1 + int(A / 60)}, most=2 + int(A / 45))
    dress(S, o, rng, 2 + int(A / 45), 2 + int(A / 60))
    return lay


def more_desks(S, rng, want):
    """single rows with their back to the room along side walls, then pairs of desks anywhere with daylight"""
    got = 0
    for k, both in ((4, False), (3, False), (2, True), (2, False), (1, True), (1, False)):
        for L in (1.6, 1.4):
            while got < want - .5:
                g = G.bench(k, rng, L, both=both, divider=both)
                P = (S.along(("wall", "part"), .1, gap=.02) if not both else S.grid(.2, (0, 90)))(_back(g) if not both else g)
                f = S.place(_back(g) if not both else g, P, lambda a, b: S.dist(a, ("glass", "punched")) + np.where(S.dist(a, ("glass", "punched")) > 6.5, INF * 2, 0), tries=8)
                if not f:
                    break
                got += g.meta["desks"]
        if got >= want - .5:
            break
    return got


def _back(g):
    """single row turned so that the rear edge of the desks is the back of the group"""
    return Group(g.tag, g.hull).put(g, 0, 0, 180)


def lounge(S, o, rng, A, d0=None):
    ks = ["sofa", "pair"] if A < 45 else ["sofa2", "sofa", "pair"] if A < 105 else ["sofa3", "corner", "sofa2", "sofa"] if A < 215 else ["face", "sofa3", "corner", "sofa2"]
    if A >= 105 and rng.random() < .5:
        ks[0], ks[1] = ks[1], ks[0]
    return S.place([q for k in ks for q in ((lambda g: (g, g.mirror()))(G.lounge(rng, k)))], S.along(("wall", "part", "pglass"), .1, gap=.03), lambda P, q: near_door(o, P, d0 or 3.6) * .4 + rng.random(len(P)) * .5, tries=10)


def lounges(S, o, rng, A):
    """one lounge near the entrance, on large floors more of them elsewhere"""
    lounge(S, o, rng, A)
    for i in range(0 if A < 480 else int(A / 300)):
        used = [p[:2] for t, p, _ in S.groups if t == "lounge"]
        S.place([G.lounge(rng, k) for k in ("face", "sofa3", "corner", "sofa2")], S.along(("wall", "part", "pglass"), .1, gap=.03), lambda P, q: np.where(away(P, used) < 9, 5, 0) + rng.random(len(P)), tries=10)


def end_room(lay, type, rng, D=(3.2, 4.4), kind="partition_glass"):
    """one room at the end of a facade, its side wall at a mullion"""
    E = outline(lay)
    best = None
    for i, e in enumerate(E):
        if not e.glazed or e.L < 5.5:
            continue
        lo, ta, hi = WIDTH[type]
        for end in (0, 1):
            for d in front_depths(E, i, D[0], D[1], T[kind], end == 0, end == 1, .1, (D[0] + D[1]) / 2)[:4]:
                q = divide(lay, e, d, [type], None if end == 0 else (e.L - hi - .2, e.L - lo), (lo, hi + .2) if end == 0 else None)
                if not q:
                    continue
                L2 = lay.copy()
                rs = strip(L2, i, d, [type], kind, None if end == 0 else (e.L - hi - .2, e.L - lo), (lo, hi + .2) if end == 0 else None)
                if not rs or not parts(L2.free):
                    continue
                if not .8 * ta * d < rs[0].net.area < 1.45 * hi * d or rs[0].W > hi * 1.35:
                    continue
                S2 = doors_first(L2, rs, .5, end == 1)
                if S2 is None:
                    continue
                w = S2.walk(r=.5)
                c = q[0] + dead(S2, w) * .8 + L2.lost + 1.5 * slits(L2, len(lay.walls)) + rng.random() * .4 + (0 if lay.o.main is None else -.04 * math.dist(rs[0].net.centroid.coords[0], lay.o.main.c))
                if best is None or c < best[0]:
                    best = (c, L2, rs[0])
    if best:
        lay.__dict__.update(best[1].__dict__)
        return best[2]


def across(lay, type, rng, D, kind="partition_glass"):
    """a small office with one short facade: the room takes all of it, the entrance side stays open (STATUS has no such office)"""
    if OWN:
        return None
    main, best = lay.o.main, None
    for e in (e for e in outline(lay) if e.glazed and e.L > 2.6):
        for d in np.arange(D[1], D[0] - .01, -.2):
            q = Polygon([e.p(-9, -.05), e.p(e.L + 9, -.05), e.p(e.L + 9, d), e.p(-9, d)]).intersection(lay.free)
            if not q.area or main is not None and q.distance(Point(main.c + main.n * 1.3)) < .4:
                continue
            L2 = lay.copy()
            r = L2.room(q, type, e.n, kind)
            if r is None or r.W > 7 or r.net.area > 30 or not parts(L2.free) or max(g.area for g in parts(L2.free)) < 9:
                continue
            c = abs(d - (D[0] + D[1]) / 2) + .02 * r.net.area + rng.random()
            if best is None or c < best[0]:
                best = (c, L2, r)
    if best:
        lay.__dict__.update(best[1].__dict__)
        return best[2]


def finish(lay):
    """walls, doors, items, zones and numbers of a layout"""
    W, D = lay.partitions()
    items = [i for r in lay.rooms for i in r.S.items] + (lay.S.items if lay.S else [])
    zones = [(r.zone, list(r.net.exterior.coords)[:-1]) for r in lay.rooms]
    if lay.S:
        zones += [(k, q) for k, z in lay.S.zones for q in [_clip(z, lay.S.P)] if q]
        zones.append(("open", list(lay.S.P.exterior.coords)[:-1]))
    return W, D, items, zones


def _clip(z, P):
    g = parts(Polygon(z).buffer(0).intersection(P))
    return list(g[0].exterior.coords)[:-1] if g and g[0].area > .5 else None


# ------------------------------------------------------------------ rooms at the facades: which and how many
def sequences(L, n, extra, rng):
    """sequences of rooms for a facade of length L: n = wanted number of small rooms `extra[0]`, with up to one of the other types at an end or a side"""
    small, others = extra[0], extra[1:]
    lo, ta, hi = WIDTH[small]
    out = []
    for k in range(0, min(n + 1, int((L + .1) / (lo + .1))) + 1):
        if k:
            out.append([small] * k)
        for j in ({k // 2} if k == 5 else {k // 2, k // 2 - 1, k // 2 + 1} if k > 5 else ()):       # daylight for the corridor
            out.append([small] * j + ["bay"] + [small] * (k - j))
        if k >= 9:
            for j in range(3, k // 2):
                out.append([small] * j + ["bay"] + [small] * (k - 2 * j) + ["bay"] + [small] * j)
                out.append([small] * j + ["bay"] + [small] * (k - 2 * j - 1) + ["bay"] + [small] * (j + 1))
        for ty in others if k > 4 else ():
            out += [[ty] + [small] * (j - 1) + ["bay"] + [small] * (k - j) for j in {k // 2, k // 2 + 1}] + [[small] * j + ["bay"] + [small] * (k - j - 1) + [ty] for j in {k // 2, k // 2 - 1}]
        for ty in others:
            out += [[ty] + [small] * k, [small] * k + [ty]]
            if k >= 4:
                out.append([small] * (k // 2) + [ty] + [small] * (k - k // 2))
            if k >= 6:
                out += [[ty] + [small] * (k // 2) + ["bay"] + [small] * (k - k // 2), [small] * (k // 2) + ["bay"] + [small] * (k - k // 2) + [ty]]
            for t2 in others:
                if t2 != ty and k >= 2:
                    out += [[ty] + [small] * k + [t2]]
    return out


def centre_sequences(L, n, extra, rng, tries=70):
    """rooms for the long facades of a medical centre: blocks of consultation rooms, larger rooms at their ends, waiting bays with daylight between them"""
    small, others = extra[0], extra[1:]
    out = []
    for i in range(tries):
        bays = 0 if L < 13 else int(rng.integers(0, 2)) if L < 17 else 1 if L < 30 else 2 if L < 45 or rng.random() < .6 else 3
        sp = list(rng.permutation(others)[:int(rng.integers(0, 1 + min(len(others), 1 + int(L / 14))))])
        w = sum(WIDTH[q][1] + .1 for q in sp) + bays * (WIDTH["bay"][1] + .1)
        k = min(n, int((L + .1 - w) / (WIDTH[small][1] + .1) + rng.random() * .9))
        if k < 1 or k < bays + 1 - len(sp):
            continue
        cut = [0] + sorted(rng.choice(np.arange(1, k), bays, replace=False)) + [k] if k > bays else None
        if cut is None or bays and min(np.diff(cut)) < min(2, k // (bays + 1)):
            continue
        blocks = [[small] * int(b - a) for a, b in zip(cut[:-1], cut[1:])]
        for q in sp:
            b = blocks[int(rng.integers(len(blocks)))]
            b.insert(0 if rng.random() < .5 else len(b), str(q))
        s = blocks[0]
        for b in blocks[1:]:
            s = s + ["bay"] + b
        if s not in out:
            out.append(s)
    return out


def facade_rooms(lay, rng, n, extra, kind, D, need=None, keep=0., tries=8, r=.5, light=None):
    """the best strip along one of the facades: sequence, depth and partition positions are chosen together.  extra = [small room, larger types ...];
    D = usual depth of the rooms where the floor is deep, shallow parts get shallower rooms; need = {type: how much it is worth}; keep = metres of facade
    that should stay open; light = point (reception) that should get an open piece of facade.  Returns the rooms or None"""
    E = outline(lay)
    need = need or {}
    t = T[kind if isinstance(kind, str) else kind[extra[0]]]
    g = parts(lay.free)[0]
    cand = []
    for i, e in enumerate(E):
        if not e.glazed or e.L < WIDTH[extra[0]][0] - .02:
            continue
        deep = max(1.0, _depth(lay, e))
        lo, hi = D if deep > 8.2 else (min(D[0], 3.3), min(D[1], 4.2)) if deep > 6.6 else (min(D[0], 3.0), min(D[1], 3.9))
        hi = min(hi, deep - 1.35)
        if hi < lo:
            continue
        want = min((lo + hi) / 2 + rng.uniform(-.2, .3), hi)
        ps, pd = np.arange(.25, e.L, .5), None
        pd = np.array([_free_depth(g, e, s) for s in ps])
        slim = pd < lo + t + .95                         # no way in front of a room here
        for seq in sequences(e.L, n, extra, rng) if light is None or e.L < 7 else centre_sequences(e.L, n, extra, rng):
            small = seq.count(extra[0])
            c0 = 1.1 * abs(small - n) if light is None else 1.1 * max(0, small - n) - .16 * small
            c0 += rng.random() - sum(need.get(ty, 0) for ty in set(seq))
            span = sum(WIDTH[ty][1] + .1 for ty in seq)
            for mode in ("full", "start", "end"):
                if mode == "full" and (sum(WIDTH[ty][0] + .1 for ty in seq) > e.L + .15 or sum(WIDTH[ty][2] + .1 for ty in seq) < e.L - .1):
                    continue
                if mode != "full" and span > e.L - 1.6:
                    continue
                c = c0 + .5 * (mode != "full" and keep < 1) + .3 * max(0, keep - (0 if mode == "full" else e.L - span))
                if light is not None and "bay" in seq:
                    x = np.cumsum([0.] + [WIDTH[ty][1] + .1 for ty in seq]) * (e.L / span if mode == "full" else 1.) + (e.L - span if mode == "end" else 0.)
                    q = (light - e.a) @ e.u
                    c += min(1.5, .12 * min(abs((x[j] + x[j + 1]) / 2 - q) for j, ty in enumerate(seq) if ty == "bay")) - 1.
                if slim.any():
                    x = np.cumsum([0.] + [WIDTH[ty][1] + .1 for ty in seq]) * (e.L / span if mode == "full" else 1.) + (e.L - span if mode == "end" else 0.)
                    for j, ty in enumerate(seq):
                        if ty != "bay":
                            m = .5 * np.count_nonzero(slim & (ps > x[j]) & (ps < x[j + 1]))
                            last = j == 0 and mode != "end" or j == len(seq) - 1 and mode != "start"
                            c += .9 * max(0., m - (x[j + 1] - x[j] - 1.2 if last else 0.))
                cand.append((c, i, seq, mode, span, lo, hi, want))
    cand.sort(key=lambda q: q[0])
    best, flip, n1 = None, rng.random() < .5, 0
    for c, i, seq, mode, span, lo, hi, want in cand[:90]:
        if n1 >= tries or best and c > best[0] + 1.0:
            break
        e = E[i]
        kw = {"full": {}, "start": {"end": (span * .86, min(span * 1.2, e.L - 1.5))}, "end": {"start": (max(1.5, e.L - span * 1.2), e.L - span * .86)}}[mode]
        ds = front_depths(E, i, lo, hi, t, mode in ("full", "start"), mode in ("full", "end"), .15, want)
        ok = None
        ds = list(dict.fromkeys(ds[:2] + ds[-1:] + [min(ds)] + ds[2:3])) if ds else []
        for d0 in ds[:4]:
            q = divide(lay, e, d0, seq, kw.get("start"), kw.get("end"))
            if not q:
                continue
            N = cells(lay, E, i, d0, q[1])               # cheap look before the rooms are built: nothing cut off, a way to all doors
            if N and all(ty == "bay" or p.area > .78 * d0 * (b - a - .1) and not any(p.distance(Point(d.c + d.n * .4)) < .05 for d in shared(lay.o)) for ty, p, a, b in zip(seq, N, q[1][:-1], q[1][1:])) \
                    and passable(lay, g, [p for p, ty in zip(N, seq) if ty != "bay"], [LineString([e.p(max(a, 0) + .2, d0 + t + r + .05), e.p(min(b, e.L) - .2, d0 + t + r + .05)]) for ty, a, b in zip(seq, q[1][:-1], q[1][1:]) if ty != "bay"], t, r - .03):
                ok = d0, q
                break
        if not ok:
            continue
        n1 += 1
        d0, q = ok
        c += q[0] * .8 + abs(d0 - want) * .5
        L2 = lay.copy()
        rs = strip(L2, i, d0, seq, kind, **kw)
        if not rs or not parts(L2.free):
            continue
        S2 = doors_first(L2, rs, r, flip)
        if S2 is None:
            continue
        if L2.lost > 1.2 or in_door(L2, len(lay.walls)) > .028:      # a corner cut off from the rest of the office, a wall in front of a door
            continue
        w = S2.walk(r=r)
        c += dead(S2, w) * .5 + L2.lost + 1.5 * slits(L2, len(lay.walls))
        if best is None or c < best[0]:
            best = (c, L2, rs)
    if not best:
        return None
    lay.__dict__.update(best[1].__dict__)
    return best[2]


def passable(lay, g, rooms, fronts, t, r=.47):
    """are all entrances and a place in front of every room on one floor that is wide enough, if these rooms are taken out of the free floor g?"""
    f = g.difference(unary_union([p.buffer(t, join_style=2) for p in rooms] + lay.o.columns)).buffer(-r)
    m = lay.o.main
    f = min(parts(f), key=lambda q: q.distance(Point(m.c + m.n * .75)), default=None) if m else None
    if f is None:
        return False
    ent = [d for d in shared(lay.o) if d.role != "shelter"]
    return all(f.distance(Point(d.c + d.n * .75)) < .35 for d in ent) and all(f.distance(s) < .15 for s in fronts)


def shared(o):
    """doors of the building that have to stay on the open floor: all entrances, and the way out to a terrace unless there are several of them"""
    n = sum(d.role == "terrace" for d in o.doors)
    return [d for d in o.doors if d.role != "terrace" or n < 3]


def doors_first(lay, rooms, r=.5, flip=False):
    """gives new rooms their doors (in pairs beside each other where possible), so that later rooms keep the way free.  Returns the open floor or None"""
    for q in rooms:
        q.door = None
    S = lay.open_space()
    if S is None or any(S.P.distance(Point(d.c + d.n * .4)) > .05 for d in shared(lay.o)):     # a room swallowed a door of the building
        return None
    w = S.walk(r=r)
    for i, q in enumerate(rooms):
        for p in (("a", "b") if (i % 2 == 0) == flip else ("b", "a")) + (q.front.L / 2,):
            if lay.door(q, p) and S.reached(w, [tuple(q.front.p(q.door["t"], -T[q.kind] - .62))], .25) and not any(c.distance(Point(q.front.p(q.door["t"], -.65))) < .50 for c in lay.o.columns):
                q.pos = p
                break
        else:
            return None
    S = lay.open_space()
    return S if S.reached(S.walk(r=r), S.acc) else None


def _free_depth(g, e, s):
    q = LineString([e.p(s, .02), e.p(s, 30)]).intersection(g)
    q = min((x for x in getattr(q, "geoms", [q]) if x.length > .05), key=lambda x: x.distance(Point(e.p(s, .02))), default=None)
    return q.length if q is not None else 0.


def _depth(lay, e):
    """free depth in front of a facade edge (median over its length)"""
    g = parts(lay.free)[0]
    return float(np.median([_free_depth(g, e, s) for s in np.linspace(.15, .85, 7) * e.L]))


SIMPLER = {"ceo": "private", "board": "meeting", "meeting": "huddle", "dental": "treat", "dental2": "treat", "dental3": "treat", "treat2": "treat", "treat": "consult", "imaging": "treat", "control": "store", "lab": "sterile", "recovery": "treat", "assist": "private", "huddle": "focus", "staff": "store", "sterile": "store", "lounge": "huddle", "private": "focus",
           "consult": "store"}


def furnish_all(lay, rng, rooms):
    """doors and furniture; a room that does not work gets the next simpler type"""
    S = lay.open_space()
    if S is None:
        return False
    w = S.walk(r=.5)
    free = lambda p: S.reached(w, [tuple(p)], .33)
    for r in rooms:
        first = getattr(r, "pos", None)
        pos = ([first] if first is not None else []) + [p for p in (("a", "b") if rng.random() < .5 else ("b", "a")) if p != first]
        while True:
            r.zone = R.ZONE[r.type]
            if furnish(lay, r, rng, pos, free=free):
                break
            if r.type not in SIMPLER:
                return False
            r.type = SIMPLER[r.type]
    return True


def hidden(S, P, p, n=24):
    """share of the straight line from the front of each pose to point p that does not run over the open floor"""
    q = P[:, :2] + np.stack([-P[:, 3], P[:, 2]], 1) * 2.4
    X = q[:, None] + (np.asarray(p, float) - q)[:, None] * np.linspace(0, 1, n)[None, :, None]
    ij = np.clip(((X - S.o) / RES).astype(int), 0, np.array(S.free.shape)[::-1] - 1)
    return 1 - (S.free[ij[..., 1], ij[..., 0]] > 0).mean(1)


def put_reception(S, o, rng, w=None, staff=1, far=3.2, r=None):
    """counter that faces the entrance, with a feature wall behind it"""
    p = o.main.c + o.main.n * .4
    W = [w] if w else []
    W += [x for x in (3.4, 2.8, 2.4, 2.1, 1.8, 1.6) if not w or x < w]
    walls = ["slats", "art", "slats"][int(rng.integers(3))]

    def cost(P, g):
        q = P[:, :2] + np.stack([-P[:, 3], P[:, 2]], 1) * 2.2
        d = np.hypot(*(q - p).T)
        return looks_at(P, p) * 3.0 + np.abs(d - far) * .35 + np.where(hidden(S, P, p) > .12, 5, 0) + (S.dist(P, ("glass", "punched")) < .6) * 6 + rng.random(len(P)) * .3
    for near in (9., 99.):                              # a smaller counter near the entrance is better than a large one far away
        for x in W:
            g = G.reception(rng, x, staff if x > 2.5 else 1, wall=walls)
            if S.place(g, S.along(("wall", "part"), .1), lambda P, g: cost(P, g) + (np.hypot(*(P[:, :2] - p).T) > near) * 1e7, tries=10, r=r):
                return x
    return put_reception(S, o, rng, w, staff, far) if r else 0


def put_waiting(S, o, rng, n, soft=False, at=None):
    """waiting seats near the entrance; returns the number of seats"""
    got = 0
    p = at if at is not None else o.main.c
    while got < n:
        opts = [G.waiting(rng, 4, "chairs"), G.waiting(rng, 3, "chairs"), G.waiting(rng, 2, "chairs")] if soft else [G.waiting(rng, 2), G.waiting(rng, 1), G.waiting(rng, 2, "chairs")]
        if n - got <= 3 and not soft:
            opts = opts[1:]
        f = S.place(opts, S.along(("wall", "part", "pglass"), .1, gap=.03), lambda P, g: np.hypot(*(P[:, :2] - p).T) * .4 + (S.dist(P, ("pglass",)) < .7) * .4 + rng.random(len(P)) * .4, tries=12)
        if not f:
            break
        got += f[0].meta["seats"]
    return got


def facade(lay):
    """metres of glazed facade and the usual depth of the floor behind it"""
    E = [e for e in outline(lay) if e.glazed and e.L > 2.4]
    return sum(e.L for e in E), max((_depth(lay, e) for e in E if e.L > 3.9), default=6.)


def exec_plan(o, rng, v):
    A = o.area
    lay = Layout(o)
    lay.rng = rng
    lay.open_space()
    Lg, deep = facade(lay)
    want = max(2, A / 14)
    keep = 0 if deep < 8 or v % 3 == 0 else 3.6 if A < 160 else 4.6        # open facade for the assistants
    board = "board" if A > 85 else "meeting"
    shallow = deep < 9.8                                                     # no depth for a boardroom behind the private offices
    n = int(max(1, min(round(want * (.6 if A < 300 else .45)), (Lg - keep + .3 - (5.6 if A > 85 else 4.) * (shallow and Lg > 9)) / 2.8)))
    inboard = 45 < A and (v % 2 == 0 or shallow) and Lg - keep > n * 2.8 + 3.5
    D = (3.4, 4.4) if A < 120 else (3.7, 4.9)
    rooms, left_n = [], n
    for k in range(3 + int(A / 300) if A > 100 else 2 if A > 70 else 1):
        if left_n < 1 and k:
            break
        have = [r.type for r in rooms]
        extra = ["private"] + [board] * (inboard and board not in have) + ["ceo"] * (A > 75 and "ceo" not in have) + [q for q in ("meeting", "huddle") if A > 300 and q not in have]
        rs = facade_rooms(lay, rng, max(1, left_n), extra, "partition_glass", D, need={board: 2.6 if shallow else 1.4, "ceo": .5, "meeting": .6, "huddle": .3}, keep=keep if not k else 0,
                          light=o.main.c + o.main.n * 3 if A > 300 else None)
        if rs is None and not rooms and "ceo" not in extra:                   # a short facade, wider than an ordinary office
            rs = facade_rooms(lay, rng, 1, ["private", "ceo"], "partition_glass", D)
        if rs is None:
            break
        rooms += rs
        left_n -= sum(r.type in ("private", "ceo") for r in rs)
    if not rooms:
        r = end_room(lay, "private", rng, D=(3.0, 4.2)) or across(lay, "private", rng, (3.0, 4.2))
        if r is None:
            return None
        rooms.append(r)
    gl = lambda P: lay.S.dist(P, ("glass", "punched"))
    lay.open_space()
    big = [(6.4, 4.3), (4.3, 6.4), (5.6, 4.1), (4.1, 5.6), (5.0, 3.6), (3.6, 5.0)]
    mid = [(4.2, 3.4), (3.4, 4.2), (3.6, 3.3), (3.3, 3.6), (3.2, 3.2)]
    deepest = lambda P, w, d: -.2 * np.minimum(gl(P), 6) + rng.random(len(P)) * .6
    if A > (76 if v % 2 else 58) and not any(r.type in ("board", "meeting") for r in rooms):
        for sz in ((big, mid) if board == "board" else (mid,)):
            r = inner(lay, "board" if sz is big else "meeting", sz, "partition_glass", lambda P, w, d: deepest(P, w, d) - w * d * .06)
            if r:
                rooms.append(r)
                break
    if A > 165:
        r = inner(lay, "meeting", mid, "partition_glass", deepest)
        if r:
            rooms.append(r)
    if A > 260:
        r = inner(lay, "huddle", [(2.7, 3.2), (3.2, 2.7), (2.7, 2.7)], "partition_glass", deepest)
        if r:
            rooms.append(r)
    if not furnish_all(lay, rng, rooms):
        return None
    S = lay.open_space()
    if S is None:
        return None
    lay.rec = put_reception(S, o, rng, 3.4 if A > 180 else 2.8 if A > 85 else 1.8, 2 if A > 220 else 1) if A > 40 else 0
    lay.water = put_kitchen(S, o, rng, 1.8 if A < 90 else 2.4)
    if A > 66 or v % 2:
        lounge(S, o, rng, A * .8 if A > 90 else 40, 4.5)
    team = want - sum(r.type in ("private", "ceo") for r in rooms)
    if team > 3:
        team -= fields(S, rng, team, kmax=2 if A < 160 else 3, lengths=(1.6,), pitch=3.6)
    for _ in range(8 + int(A / 60)):
        if team < 1:
            break
        used = [p[:2] for t, p, _ in S.groups if t == "sitstand"]
        f = S.place([G.sitstand(rng), G.sitstand(rng, False)] if team > 1.5 else [G.sitstand(rng, False)], S.grid(.15, (0, 90)), lambda P, q: np.minimum(S.dist(P, ("glass", "punched")), 7) * .3 - np.where(away(P, used) < 4, .8, 0) + rng.random(len(P)) * .8, tries=24)
        if not f:
            break
        team -= f[0].meta["desks"]
    lay.assist = team
    if not S.zones or not any(z[0] == "lounge" for z in S.zones):
        put_waiting(S, o, rng, 2 if A < 120 else 4, True)
    S.place([G.printer(rng), G.printer(rng, 0)], S.along(("wall", "part"), .1), lambda P, q: -.1 * S.dist(P, ("glass", "punched")) + rng.random(len(P)) * .4, tries=10)
    storage_walls(S, o, rng, 1 + int(A / 45), ("credenza", "tall", "shelf", "low"), 3)
    L = lambda x: (lambda: G.lounge(rng, x))
    fill(S, o, rng, lambda r, c: ([(L("face"), "grid"), (L("sofa3"), "wall")] if r > 2.1 else []) + [(L("sofa2"), "wall"), (lambda: G.round_table(rng, 1.2, 4), "grid"), (L("pair"), "wall"), (lambda: G.plant(rng, "plant_palm"), "grid")],
         {"lounge": 2 + int(A / 90), "round": 1 + int(A / 150), "plant": 2}, least=1.4, most=1 + int(A / 50))
    S.place(G.single("coat_stand"), S.along(("wall", "part"), .1), lambda P, q: near_door(o, P, 1.6), tries=10)
    dress(S, o, rng, 2 + int(A / 50), 2 + int(A / 50), ("plant_ficus", "plant_palm", "plant_monstera", "plant_snake"))
    return lay


def clinic_plan(o, rng, v, centre=False):
    """consultation rooms at the facades, treatment, sterile store, reception and waiting; floors over 300 m2: day clinic with several dental and treatment
    rooms, or (centre) a medical centre with imaging, laboratory and recovery rooms"""
    A = o.area
    lay = Layout(o)
    lay.rng = rng
    large = A > 300
    lay.aisle, wide = (.56, .6) if large else (.45, .5)
    lay.open_space()
    Lg, deep = facade(lay)
    kind = "partition"
    want = 1 if A < 62 and v % 4 == 1 else max(1, round(A / 27)) if A < 60 else max(2, round(A / 25))        # rooms for patients
    keep = 0 if deep < 8 or v % 3 == 0 else 3.2
    n = int(max(1, min(want, (Lg - keep + .3) / 2.95)))
    D = (3.6, 4.5)
    ntreat = 0 if want < 2 else 1 if want < 5 else 2 if want < 9 else 3
    special = ["dental", "treat"] if v % 2 else ["treat", "dental"]
    if large:
        special = ([special[0], "staff", special[1], "assist", "recovery", "treat2", "meeting"] if A > 600 else ["imaging", special[0], "staff", special[1], "recovery", "assist"]) if centre else ["dental", "treat", "dental2", "staff", "dental3", "assist", "treat2"]
        want = round(A / 32)
        n = int(max(1, min(want, (Lg - 4 * round(Lg / 26)) / 3.0)))
        ntreat = 5 + int(A / 450)
    deepwant = want - n                                                      # rooms that find no place at the facade
    rooms, left_n = [], n
    for k in range(3 + int(A / 300) if A > 100 else 2 if A > 70 else 1):
        if left_n < 1 and k:
            break
        have = [r.type for r in rooms]
        ex = [t for t in special if t not in have][:max(0, ntreat - max(0, deepwant) * (not large) - sum(t in special for t in have))]
        rs = facade_rooms(lay, rng, max(1, left_n - (1 if ex else 0)), ["consult"] + ex[:2 if large else 9], kind, D, need={t: .9 for t in special}, keep=keep if not k else 0, r=wide, light=o.main.c + o.main.n * 3 if large else None)
        if rs is None and "treat" not in ex:            # a short facade that is too wide for a consultation room
            rs = facade_rooms(lay, rng, 1, ["consult", "treat"], kind, D)
        if rs is None:
            break
        rooms += rs
        left_n -= len(rs)
    if not rooms:
        r = end_room(lay, "consult", rng, D=(3.2, 4.4), kind=kind) or across(lay, "consult", rng, (3.0, 4.2), kind)
        if r is None:
            return None
        rooms.append(r)
    lay.open_space()
    if large or v % 4 < 3:                              # the counter gets its place at the entrance before the inner rooms are set
        S = lay.S
        if put_reception(S, o, rng, 3.4 if A > 150 else 2.4 if A > 75 else 1.8, 2 if A > 150 else 1, 4.2 if large else 3.2, .8 if large else None):
            lay.reserve = [q[:6] + [0, 2.1] for q in S.world(S.groups[-1][2], S.groups[-1][1])[0].tolist()]
            lay.open_space()
    gl = lambda P: lay.S.dist(P, ("glass", "punched"))
    door = lambda P: np.hypot(*(P[:, :2] - o.main.c).T)
    wet = lambda P: np.min([np.hypot(*(P[:, :2] - V2(*p)).T) for p, _ in o.water], 0) if o.water else np.zeros(len(P))
    noise = lambda P, k=.5: rng.random(len(P)) * k
    prog = []
    left_n = want - len(rooms)
    have = [r.type for r in rooms]
    tr = [t for t in special if t not in have and t in ("treat", "dental")] + ["treat", "consult", "treat", "consult", "consult"]
    sz = {"treat": [(3.4, 4.0), (4.0, 3.4), (3.2, 3.8), (3.8, 3.2), (3.0, 3.6), (3.6, 3.0)], "consult": [(2.8, 4.0), (3.0, 3.8), (4.0, 2.9), (3.8, 3.0), (2.7, 3.6)]}
    sz["dental"] = sz["treat"]
    room = lambda ty: (ty, sz[ty], lambda P, w, d: .05 * np.minimum(gl(P), 8) - .10 * np.minimum(door(P), 9) + noise(P))
    if left_n > 0:
        prog.append(room(tr[0]))
    labs = ("lab", [(4.4, 3.8), (3.8, 4.4), (4.0, 3.4), (3.4, 4.0)], lambda P, w, d: -.15 * np.minimum(gl(P), 6) + .05 * door(P) + noise(P))
    if large and not centre:
        prog = [labs] + prog
    if large and centre:
        im = [(4.4, 4.4), (4.2, 4.8), (4.8, 4.0), (4.0, 4.2), (4.2, 3.8)]
        inn = lambda P, w, d: -.25 * np.minimum(gl(P), 6) + noise(P)
        prog = [("imaging", im, inn)] * ("imaging" not in have) + [("control", [(2.6, 3.0), (3.0, 2.6), (2.6, 2.6)], lambda P, w, d: noise(P) + (_near(rooms, "imaging", P) > d / 2 + .5) * 1e7), labs] + prog
        if A > 600:
            prog.append(("imaging", im, inn))
            more = {"recovery": [(5.6, 4.2), (4.4, 4.2), (4.2, 5.6)], "assist": [(4.2, 4.0), (4.0, 4.2), (3.6, 3.6)], "meeting": [(4.2, 3.4), (3.4, 4.2), (3.6, 3.3)]}
            prog += [(ty, s, lambda P, w, d: .12 * np.minimum(gl(P), 8) + noise(P)) for ty, s in more.items() if ty not in have]
    if A > 48 and not (A < 80 and v % 3 == 2):
        prog.append(("sterile", [(2.6, 2.6), (2.6, 3.2), (3.2, 2.6), (2.6, 2.0), (2.0, 2.6)] if A < 110 else [(3.0, 3.4), (3.4, 3.0), (2.6, 3.2), (3.2, 2.6), (2.6, 2.4)], lambda P, w, d: -.25 * np.minimum(gl(P), 6) + .15 * np.minimum(wet(P), 9) + noise(P)))
    if A > 125 and not any(r.type == "staff" for r in rooms):
        prog.append(("staff", [(3.4, 3.4), (3.6, 3.0), (3.0, 3.6), (2.8, 3.2), (3.2, 2.8)], lambda P, w, d: -.2 * np.minimum(gl(P), 6) + .25 * np.minimum(wet(P), 9) + noise(P)))
    prog += [room(t) for t in tr[1:max(1, left_n)]]
    if A > 210:
        prog.append(("store", [(2.6, 3.0), (3.0, 2.6), (2.4, 2.4)], lambda P, w, d: -.2 * np.minimum(gl(P), 6) + noise(P)))
    for ty, s, c in prog:
        r = inner(lay, ty, s, kind, c, wide, lean=2.5 if large else .6)      # the hall in front of the facade rooms stays open
        if r:
            rooms.append(r)
    lay.reserve = []
    if not furnish_all(lay, rng, rooms):
        return None
    S = lay.open_space()
    if S is None:
        return None
    lay.rec = put_reception(S, o, rng, 3.4 if A > 150 else 2.4 if A > 75 else 1.8, 2 if A > 150 else 1, far=4.2 if large else 3.2, r=.8 if large else None)
    pat = sum(r.type.startswith(("consult", "treat", "dental", "imaging", "lab")) for r in rooms)
    seats = max(3, round(pat * 1.6))
    lay.wait = 0
    if seats > 7:                                       # benches back to back in the middle of the waiting area
        p = S.groups[-1][1] if lay.rec else None
        at = p[:2] + left(p[2:]) * 5. if p is not None else o.main.c + o.main.n * 4
        for n in (2, 1):
            g = G.waiting_island(rng, n)
            if S.place(g, S.grid(.15, (0, 90)), lambda P, _: np.hypot(*(P[:, :2] - at).T) + rng.random(len(P)) * .3, tries=12, r=.62 if large else .5):
                lay.wait += 6 * n
                break
    lay.wait += put_waiting(S, o, rng, seats - lay.wait) if seats > lay.wait else 0
    if not any(r.type == "staff" for r in rooms):
        lay.water = put_kitchen(S, o, rng, 1.2 if A < 90 else 1.8)
    else:
        lay.water = "room"
        S.place(_waterpoint(rng), S.along(("wall", "part"), .1), lambda P, q: near_door(o, P, 4.), tries=8)
    storage_walls(S, o, rng, 1 + int(A / 70), ("low", "tall", "shelf"), 3)
    S.place([G.printer(rng), G.printer(rng, 0)], S.along(("wall", "part"), .1), lambda P, q: -.1 * S.dist(P, ("glass", "punched")) + rng.random(len(P)) * .4, tries=10)
    L = lambda x: (lambda: G.lounge(rng, x))
    isle = [(lambda: G.waiting_island(rng, 2), "grid"), (lambda: G.waiting_island(rng, 1), "grid")] if large else []
    fill(S, o, rng, lambda r, c: (isle * (rng.random() < .45) + [(L("face"), "grid"), (L("sofa3"), "wall")] if r > 2.1 else isle[1:] if r > 1.7 else []) + [(lambda: G.waiting(rng, 2), "wall"), (L("sofa2"), "wall"), (L("pair"), "wall"), (lambda: G.waiting(rng, 1), "wall"), (lambda: G.plant(rng, "plant_ficus"), "grid")],
         {"waiting": 2 + int(A / 45), "lounge": 1 + int(A / 100), "plant": 2}, least=1.4, most=1 + int(A / 60))
    S.place(G.single("coat_stand"), S.along(("wall", "part"), .1), lambda P, q: near_door(o, P, 1.8), tries=10)
    dress(S, o, rng, 2 + int(A / 60), 3 + int(A / 50), ("plant_ficus", "plant_monstera", "plant_snake", "plant_palm"))
    return lay


def _near(rooms, type, P):
    """distance to the next room of a type"""
    c = [r.net for r in rooms if r.type == type]
    return np.array([min(q.distance(Point(p[:2])) for q in c) for p in P]) if c else np.full(len(P), 99.)


def _waterpoint(rng):
    g = G.Group("water")
    g.it("cabinet_low", 0, .235, 0, 1.0).it("water_bar", -.25, .25, z=.75, solid=False).it("plant_pothos", .22, .23, z=.75, solid=False)
    return g.clear(0, .5 + .4, 1.0, .8).reach((0, 1.0))


def studio_plan(o, rng, v):
    A = o.area
    lay = Layout(o)
    lay.rng = rng
    S = lay.open_space()
    gl = lambda P: lay.S.dist(P, ("glass", "punched"))
    if A > 150 or (A > 85 and v % 2):
        r = inner(lay, "meeting", [(4.2, 3.4), (3.4, 4.2), (3.6, 3.3), (3.3, 3.6)], "partition_glass", lambda P, w, d: -.3 * np.minimum(gl(P), 7) + rng.random(len(P)) * .6)
        if r and not furnish_all(lay, rng, [r]):
            return None
        S = lay.open_space()
    lay.water = put_kitchen(S, o, rng, 1.8 if A < 60 else 2.4)
    glass = [e for e in S.edges if e.glazed and e.L > 2.4]
    axes = sorted({round(e.rot, 1) for e in glass})
    # the large shared table at right angles to the glass, sofas and work islands beside it
    big = [(4.4, 1.2, 6), (4.0, 1.2, 5), (3.4, 1.2, 4), (2.8, 1.1, 4), (2.4, 1.0, 3)]
    big = big[0 if A > 120 else 1 if A > 75 else 2 if A > 48 else 3:]
    nt = 1 if A < 170 else 2 if A < 300 else 3 + max(0, int((A - 300) / 170))
    for i in range(nt):
        for w, d, k in big:
            g = G.table(rng, w, d, k, 0 if A < 60 else 1, "cafe_chair" if rng.random() < .35 else "chair_meeting")
            for j in range(k):
                if rng.random() < .35:
                    g.it("desk_lamp", (j - (k - 1) / 2) * min(.74, (w - .12) / k) + .34, .02, 0, z=.746, solid=False)
            used = [p[:2] for t, p, _ in S.groups if t == "table"]
            P = np.concatenate([S.grid(.12, (90,), a)(g) for a in axes]) if axes else S.grid(.12, (0, 90))(g)
            if S.place(g, P, lambda P, q: np.abs(gl(P) - (w / 2 + 1.25)) * .5 + np.where(away(P, used) < 6, 4, 0) + rng.random(len(P)) * .8, tries=12):
                break
    for i in range(1 if A < 150 else 2 if A < 300 else 3 + max(0, int((A - 300) / 150))):
        ks = ["sofa2", "sofa", "pair"] if A < 60 else (["corner", "sofa3", "sofa2"] if (i + v) % 2 else ["face", "sofa3", "corner", "sofa2"])
        used = [p[:2] for t, p, _ in S.groups if t == "lounge"]
        S.place([q for k in ks for q in (lambda g: (g, g.mirror()))(G.lounge(rng, k))], S.along(("wall", "part", "pglass"), .1, gap=.03), lambda P, q: np.abs(gl(P) - 1.8) * .25 + np.where(away(P, used) < 5, 4, 0) + rng.random(len(P)) * .9, tries=12)
    want = max(2, round(A / 17))
    got = 0
    for it in range(12 + int(A / 60)):
        if got >= want:
            break
        used = [p[:2] for t, p, _ in S.groups if t == "sitstand"]
        g = [_quad(rng), G.sitstand(rng), G.sitstand(rng, False)] if want - got >= 4 else [G.sitstand(rng), G.sitstand(rng, False)]
        f = None
        for q in g:
            P = np.concatenate([S.grid(.15, (0, 90), a)(q) for a in axes] or [S.grid(.15, (0, 90))(q)])
            f = S.place(q, P, lambda P, q: gl(P) * .45 - np.where(away(P, used) < 5, .6, 0) + rng.random(len(P)) * .8 + np.where(gl(P) > 6.5, 9, 0), tries=10)
            if f:
                break
        if not f:
            break
        got += f[0].meta["desks"]
    if A > 48:
        used = [p[:2] for t, p, _ in S.groups if t == "kitchen"]
        S.place([G.high_table(rng, 2.4, 3), G.high_table(rng, 1.8, 2), G.high_table(rng, 1.8, 2, both=False)], S.grid(.12, (0, 90)), lambda P, q: (np.abs(away(P, used) - 2.4) if used else -gl(P) * .3) + rng.random(len(P)) * .4, tries=12)
    for i in range(1 if A < 110 else 2 + int(A / 400)):
        S.place(G.booths(rng, 1 if A < 110 or i else 2), S.along(("wall", "part", "pglass"), .1), lambda P, q: -.25 * np.minimum(gl(P), 6) + rng.random(len(P)) * .6, tries=10)
    S.place(G.single("whiteboard", tag="board", w=1.8, clear=1.2), S.along(("wall", "part"), .1, gap=0), lambda P, q: rng.random(len(P)) + away(P, [p[:2] for t, p, _ in S.groups if t in ("table", "sitstand")]) * .15, reach=False)
    storage_walls(S, o, rng, 1 + int(A / 60), ("shelf", "low", "credenza", "lockers"), 2)
    S.place([G.printer(rng, 0)], S.along(("wall", "part"), .1), lambda P, q: -.1 * gl(P) + rng.random(len(P)) * .4, tries=10)

    def kinds(r, c):
        g, k = where(S, c)
        L = lambda x: (lambda: G.lounge(rng, x))
        if k < 5.0:
            return [(lambda: G.cafe(rng, "wood"), "grid"), (lambda: G.cafe(rng, "sq", 2), "grid"), (L("pair"), "wall")]
        q = [(L("corner"), "wall"), (L("sofa2"), "wall"), (lambda: G.round_table(rng, 1.2, 4, "cafe_chair"), "grid"), (lambda: _divider(rng), "grid"), (L("pair"), "wall")]
        i = int(rng.integers(0, 3))
        free = [(L("face"), "grid"), (lambda: G.high_table(rng, 2.4, 3), "grid")] if r > 1.9 else []
        return free[::int(rng.integers(2)) * 2 - 1] + q[i:] + q[:i]
    fill(S, o, rng, kinds, {"cafe": 1 + int(A / 90), "round": 1 + int(A / 90), "high": 1 + int(A / 130), "lounge": 2 + int(A / 60)}, least=1.3, most=2 + int(A / 36))
    S.place(G.single("coat_stand"), S.along(("wall", "part"), .1), lambda P, q: near_door(o, P, 1.6), tries=10)
    dress(S, o, rng, 4 + int(A / 25), 2 + int(A / 45))
    return lay


def _quad(rng):
    """four height adjustable desks: two pairs beside each other"""
    g = Group("sitstand")
    for x in (-.82, .82):
        g.put(G.sitstand(rng), x, 0)
    g.meta["desks"] = 4
    return g


def _divider(rng):
    """green divider: two troughs in a row"""
    g = Group("plant")
    for x in (-.68, .68):
        g.it("plant_trough", x, 0, 0, 1.35)
    return g.clear(0, .65, 2.7, .7).clear(0, -.65, 2.7, .7)


def shell_plan(o, rng, v):
    return Layout(o)


# ------------------------------------------------------------------ judging
def void(S, r=1.55):
    """m2 of floor further than r from any furniture or wall"""
    return float((cv2.distanceTransform(S.free, cv2.DIST_L2, 5) * RES > r).sum()) * RES * RES


def score(o, kind, lay):
    """smaller is better"""
    if lay is None:
        return INF
    W, D, items, zones = finish(lay)
    A = o.area
    q = numbers(items, zones, A)
    s = dead(lay.S) * .5 + lay.lost * .5 + void(lay.S) * .12
    if kind == "open":
        w = A / 9
        s += abs(q["desks"] - w) / w * 9 + max(0, w * .8 - q["desks"]) * 1.5 + (1.5 if not q["zones"].get("kitchen") else 0) + (1. if not q["zones"].get("lounge") else 0) + (2 if A > 58 and not q["rooms"] else 0)
    elif kind == "exec":
        w = A / 14
        s += abs(q["desks"] - w) / w * 8 + max(0, w * .7 - q["desks"]) + (5 if A > 76 and not any(r.type in ("board", "meeting") for r in lay.rooms) else 0) + (2 if not lay.rec else 0) + (1 if not q["zones"].get("kitchen") else 0) - .4 * sum(r.type in ("private", "ceo") for r in lay.rooms)
    elif kind in ("clinic", "plan"):
        w = max(1, A / 30)
        s += abs(q["treat"] - w) / w * 6 + (5 if not lay.rec else 0) + (2 if lay.wait < 3 else 0) + (1 if A > 60 and not any(r.type in ("sterile", "store") for r in lay.rooms) else 0) - .3 * min(len(lay.rooms), A / 26)
        if A > 300:
            ty = {r.type for r in lay.rooms}
            s += 2. * sum(k not in ty for k in (("imaging", "control", "lab", "staff", "recovery", "dental", "sterile") if kind == "plan" else ("dental", "dental2", "lab", "staff", "sterile"))) + max(0, q["treat"] * 1.1 - lay.wait) * .15
    elif kind == "studio":
        w = A / 17
        s += abs(q["desks"] - w) / w * 4 + (2 if q["zones"].get("lounge", 0) < 4 else 0) + (2 if not any(t == "table" for t, _, _ in lay.S.groups) else 0) + (1 if not q["zones"].get("kitchen") else 0)
    return s


PLANS = {"open": open_plan, "exec": exec_plan, "clinic": clinic_plan, "studio": studio_plan, "shell": shell_plan, "plan": lambda o, rng, v: clinic_plan(o, rng, v, True)}      # plan: only for floor 1, which has no drawn furniture

