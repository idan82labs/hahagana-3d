"""openings - what stands in the gaps of the walls: swing doors from their arcs, sliding and lift doors, windows, plain passages.

A gap is known by its line: frame of the wall direction, band v0..v1, ua..ub from jamb to jamb."""
import math

import numpy as np
from shapely.geometry import LineString, Point, Polygon
from shapely.ops import unary_union

from geom import EMPTY, Frame, left, mitre, polys, unit

R_MIN, R_MAX = .26, 1.75          # length of a door leaf


def first(M, p, d, half=.08, far=.6):
    """distance from p along d to the first material in a band of half width `half`; `far` if there is none"""
    d = unit(d)
    fr = Frame(math.degrees(math.atan2(d[1], d[0])))
    u, v = fr.to(p)
    b = fr.box(u, u + far, v - half, v + half)
    out = far
    for q in polys(M.intersection(b)):
        if q.area > 2e-5:
            out = min(out, fr.local(q)[0] - u)
    return max(0.0, out)


class Leaf:
    """one swinging leaf: hinge c, length r, closed tip p, open tip q"""

    def __init__(s, c, r, p, q, cost, sweep, src):
        s.c, s.r, s.p, s.q, s.cost, s.sweep, s.src = c, r, p, q, cost, sweep, src
        s.d = unit(p - c)
        s.side = 1 if s.d[0] * (q - c)[1] - s.d[1] * (q - c)[0] > 0 else -1      # +1: opens to the left of hinge -> strike


def turned(v, deg):
    c, s = math.cos(math.radians(deg)), math.sin(math.radians(deg))
    return np.array([v[0] * c - v[1] * s, v[0] * s + v[1] * c])


def overshoot(S, c, p, q, sweep):
    """many draw the arc on into the wall, to its far face: angles by which the end p has to go back so that the closed leaf lies along the wall it hangs in"""
    if sweep < 80:
        return []
    d = unit(p - c)
    back = 1 if d[0] * (q - c)[1] - d[1] * (q - c)[0] > 0 else -1
    out = set()
    a = math.degrees(math.atan2(d[1], d[0]))
    for s in S:
        t = (s["deg"] - a + 90) % 180 - 90
        if 3 < abs(t) < 24 and (t > 0) == (back > 0):
            v = Frame(s["deg"]).to(c)[1]
            if s["v0"] - .06 < v < s["v1"] + .06:
                out.add(round(t, 3))
    return sorted(out)


def leaves(sheet, M, S, use=None):
    """door leaves from the arcs of the sheet. M material, S wall pieces"""
    A = []
    ok = lambda i: sheet.role[sheet.as_[i]] in (None, "door", "wall", "window", "hatch", "stair")
    for i, (cx, cy, r, a0, a1) in enumerate(sheet.arcs):
        w = a1 - a0
        if not (R_MIN <= r <= R_MAX and 22 <= w <= 200) or not ok(i) or (use is not None and not use[i]):
            continue
        c = np.array([cx, cy])
        e = [c + r * np.array([math.cos(math.radians(a)), math.sin(math.radians(a))]) for a in (a0, a1)]
        A.append((c, r, e, w, i))
    ends = np.array([p for a in A for p in a[2]]).reshape(-1, 2)
    hinges = np.array([a[0] for a in A]).reshape(-1, 2)
    who = np.repeat(np.arange(len(A)), 2)
    D = [(s, Frame(s["deg"])) for s in S]
    ways = np.array([s["deg"] for s in S])
    out = []
    for k, (c, r, e, w, i) in enumerate(A):
        best = None
        for j, bend in [(0, 0), (1, 0)] + [(j, t) for j in (0, 1) for t in overshoot(S, c, e[j], e[1 - j], w)]:
            p, q = e[j], e[1 - j]
            if bend:
                p = c + r * turned(unit(p - c), bend)
            d = unit(p - c)
            ln = LineString([c + d * min(.12, .2 * r), p - d * min(.12, .2 * r)])
            if ln.intersection(M).length > .2 * ln.length:
                continue
            gh = first(M, c + d * .02, -d, .08, .5)
            gs = first(M, p - d * .02, d, .08, .5)
            twin = False
            if len(ends):
                m = (np.minimum(np.hypot(*(ends - e[j]).T), np.hypot(*(ends - p).T)) < .10) & (who != k)      # as drawn (both arcs may run on into the wall) or closed
                for h in who[m]:
                    if abs(np.hypot(*(A[h][0] - c)) - r - A[h][1]) < .14 and unit(A[h][0] - c) @ d > .985:
                        twin, gs = True, 0.0
            line = .3
            for s, fr in D:
                if abs(abs(fr.u @ d) - 1) > .0015:
                    continue
                (uc, vc), (up, vp) = fr.to(c), fr.to(p)
                if not s["v0"] - .14 < vc < s["v1"] + .14:
                    continue
                for x in (uc, up):
                    line = min(line, .3 * min(1, min(abs(s["f0"] - x), abs(s["f1"] - x)) / .4))
            skew = len(ways) and np.abs((ways - math.degrees(math.atan2(d[1], d[0])) + 90) % 180 - 90).min() > 4      # a closed leaf lies parallel to some wall
            cost = gh + gs + line
            key = cost + (.03 if bend else 0) + (.1 if skew else 0) - (.4 if twin else 0)      # two swings that meet in the middle say most, also in glass where no wall is near
            if best is None or key < best[4]:
                best = (cost, p, q, twin, key)
        if best:
            out.append(Leaf(c, r, best[1], best[2], best[0], w, i))
            out[-1].twin = best[3]
    return out


def doubles(L):
    """pairs of leaves that meet in the middle. -> [(leaf, leaf | None)]"""
    used, out = set(), []
    cand = []
    for i, a in enumerate(L):
        for j in range(i + 1, len(L)):
            b = L[j]
            g = math.dist(a.p, b.p)
            miss = abs(math.dist(a.c, b.c) - a.r - b.r)
            run_on = a.twin and b.twin and g < .3 and miss < .08 and a.side != b.side      # an arc that runs on into a wall that was taken for a column
            if a.d @ b.d < -.985 and g < .14 and miss < .16 or a.d @ b.d < -.94 and run_on:
                cand.append((round(g, 4) + (0 if a.side != b.side else .1), i, j))
    for g, i, j in sorted(cand):
        if i not in used and j not in used:
            used |= {i, j}
            a, b = L[i], L[j]
            u = unit(b.c - a.c)
            for l, v in ((a, u), (b, -u)):                         # closed, both lie on the line between the hinges
                if l.d @ v < .9986:
                    l.d, l.p = v, l.c + v * l.r
            out.append((a, b))
    return out + [(a, None) for i, a in enumerate(L) if i not in used]


# ------------------------------------------------------------------------------------------------ doors into walls
def near(S, fr0, hv, ua, ub, tol=.14, end=.45):
    """wall pieces on the line of a door: (left, right) = nearest piece that ends at ua / begins at ub, None if there is none"""
    out = [None, None]
    for i, s in enumerate(S):
        fr = Frame(s["deg"])
        if abs(abs(fr.u @ fr0.u) - 1) > 6e-4:
            continue
        flip = fr.u @ fr0.u < 0
        u0, u1, v0, v1 = (-s["f1"], -s["f0"], -s["v1"], -s["v0"]) if flip else (s["f0"], s["f1"], s["v0"], s["v1"])
        off = max(0, v0 - hv, hv - v1)
        if off > tol:
            continue
        for k, x in ((0, ua - u1), (1, u0 - ub)):
            if -.22 < x < end:
                c = (abs(x) + 2 * off + (0 if s["own"] > .12 else .05), i)
                if out[k] is None or c < out[k]:
                    out[k] = c
    return [None if q is None else q[1] for q in out]


def place(D, M, S, t_new=.10):
    """doors (pairs of leaves) -> [dict(line=(deg, v0, v1), ua, ub (jamb to jamb), left, right (numbers of pieces), leaves)]"""
    out = []
    for a, b in D:
        deg = math.degrees(math.atan2(a.d[1], a.d[0])) % 180
        best = min((s["deg"] for s in S), key=lambda x: abs((x - deg + 90) % 180 - 90), default=deg)
        if abs((best - deg + 90) % 180 - 90) < 4:                    # an arc that runs on a little too far turns its closed leaf
            deg = best
        fr = Frame(deg)
        pts = fr.to([a.c, b.c if b else a.p])
        ua, ub, hv = pts[:, 0].min(), pts[:, 0].max(), float(pts[0, 1])
        i, j = near(S, fr, hv, ua, ub)
        P, Q = (S[i] if i is not None else None), (S[j] if j is not None else None)
        band = lambda s: (s["v0"], s["v1"])
        if P and Q and max(abs(P["v0"] - Q["v0"]), abs(P["v1"] - Q["v1"])) > .035:        # different walls: the door belongs to the one whose face carries the hinge
            miss = lambda s: min(abs(s["v0"] - hv), abs(s["v1"] - hv)) + .2 * max(0, s["v1"] - s["v0"] - .3)
            host = P if miss(P) <= miss(Q) else Q
        else:
            host = P or Q
        if host:
            v0, v1 = band(host)
        else:
            up = (a.q - a.c) @ fr.n > 0
            v0, v1 = (hv - t_new, hv) if up else (hv, hv + t_new)
        m = fr.back([[(ua + ub) / 2, (v0 + v1) / 2]])[0]
        half = max(.02, (v1 - v0) / 2 * .8)
        w = (ub - ua) / 2
        g0, g1 = first(M, m, -fr.u, half, w + .5), first(M, m, fr.u, half, w + .5)
        ga = (ua + ub) / 2 - g0 if g0 < w + .45 else ua
        gb = (ua + ub) / 2 + g1 if g1 < w + .45 else ub
        out.append(dict(deg=deg, v0=v0, v1=v1, ua=ga, ub=gb, left=i, right=j, host=None if host is None else (i if host is P else j), leaves=(a, b), hv=hv,
                        jambs=(g0 < w + .45, g1 < w + .45), cost=a.cost + (b.cost if b else 0)))
    # doors side by side in one gap (a post between them, or nothing): each gets its share
    for k, d in enumerate(out):
        for e in out[k + 1:]:
            if abs(d["deg"] - e["deg"]) < .01 and abs(d["hv"] - e["hv"]) < .12 and min(d["ub"], e["ub"]) - max(d["ua"], e["ua"]) > .02:
                fr = Frame(d["deg"])
                span = lambda x: sorted(float(fr.to(q)[0]) for q in ([x["leaves"][0].c, x["leaves"][1].c] if x["leaves"][1] else [x["leaves"][0].c, x["leaves"][0].p]))
                p, q = span(d), span(e)
                lo, hi = (d, e) if p[0] + p[1] < q[0] + q[1] else (e, d)
                p, q = (p, q) if lo is d else (q, p)
                if p[1] <= q[0] + .06:
                    mid = (p[1] + q[0]) / 2
                    lo["ub"], hi["ua"] = min(lo["ub"], max(p[1], mid - .02)), max(hi["ua"], min(q[0], mid + .02))
    return out
