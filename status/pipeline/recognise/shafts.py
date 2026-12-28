"""shafts - lifts (a box with two diagonals), stairs (equal steps) and their direction."""
import math

import numpy as np
from shapely.geometry import LineString, Point, Polygon
from shapely.ops import unary_union

from geom import Frame, angle180, group, join, left, length, polys, unit


def crosses(L, lo=.7, hi=4.2):
    """boxes with two diagonals: [dict(c, size, deg, poly)] in metres. Diagonals may be drawn in several pieces (dashed, or broken in the middle)"""
    n = length(L)
    a = angle180(L)
    # pieces on one line are put together first
    off = (np.abs(a % 90 - 45) < 40)
    E, A = L[off & (n > .03)], a[off & (n > .03)]
    if not len(E):
        return []
    out = []
    o = np.argsort(A)
    E, A = E[o], A[o]
    v = np.empty(len(E))
    key = np.round(A, 0).astype(int)
    lines = []
    seen = np.zeros(len(E), bool)
    order = np.argsort(-length(E))
    for i in order:
        if seen[i] or length(E[i:i + 1])[0] < .12:
            continue
        p, q = E[i, :2], E[i, 2:]
        u = unit(q - p)
        m = np.flatnonzero(~seen & (np.abs((A - A[i] + 90) % 180 - 90) < 1.2))
        d = np.stack([(E[m, :2] - p) @ left(u), (E[m, 2:] - p) @ left(u)])
        m = m[np.abs(d).max(0) < .02]
        s = np.sort(np.stack([(E[m, :2] - p) @ u, (E[m, 2:] - p) @ u], 1), 1)
        iv = join(s.tolist(), .75)
        s0 = next((x for x in iv if x[0] - 1e-6 <= 0 <= x[1] + 1e-6), None)
        if s0 is None:
            continue
        inside = (s[:, 0] >= s0[0] - 1e-6) & (s[:, 1] <= s0[1] + 1e-6)
        seen[m[inside]] = True
        c = sum(b - a for a, b in join(s[inside].tolist(), 1e-3))
        if lo * 1.2 < s0[1] - s0[0] < hi * 1.45 and c > .28 * (s0[1] - s0[0]):
            lines.append((p + u * s0[0], p + u * s0[1], c / (s0[1] - s0[0])))
    used = set()
    for i, (a0, a1, f) in enumerate(lines):
        for j in range(i + 1, len(lines)):
            b0, b1, g = lines[j]
            if i in used or j in used:
                continue
            la, lb = math.dist(a0, a1), math.dist(b0, b1)
            if abs(la - lb) > .06 * la + .02 or math.dist((a0 + a1) / 2, (b0 + b1) / 2) > .04 + .02 * la:
                continue
            Q = sorted([a0, a1, b0, b1], key=lambda p: math.atan2(*(p - (a0 + a1) / 2)[::-1]))
            e = [math.dist(Q[k], Q[(k + 1) % 4]) for k in range(4)]
            if min(e) < lo or max(e) > hi:
                continue
            used |= {i, j}
            u = unit(Q[1] - Q[0])
            out.append(dict(c=(a0 + a1) / 2, poly=Polygon(Q), size=(e[0], e[1]), deg=math.degrees(math.atan2(u[1], u[0])) % 180))
    return out


def shell(L, b, most=.16):
    """the walls of a lift car are often a second box close around the one with the diagonals -> the outer one, else the box itself"""
    fr = Frame(b["deg"])
    u0, u1, v0, v1 = fr.local(b["poly"])
    A, B = fr.to(L[:, :2]), fr.to(L[:, 2:])
    d = []
    for i, lo, hi, at, side in ((0, u0, u1, v0, -1), (0, u0, u1, v1, 1), (1, v0, v1, u0, -1), (1, v0, v1, u1, 1)):      # i: along the side
        m = (np.abs(A[:, 1 - i] - B[:, 1 - i]) < .004) & (np.minimum(A[:, i], B[:, i]) < lo + .1 * (hi - lo)) & (np.maximum(A[:, i], B[:, i]) > hi - .1 * (hi - lo))
        e = (A[m, 1 - i] - at) * side
        d.append(float(min(e[(e > .01) & (e < most)], default=0)))
    on = [x for x in d if x]
    return fr.box(u0 - d[2], u1 + d[3], v0 - d[0], v1 + d[1]) if len(on) >= 3 and max(on) - min(on) < .03 else b["poly"]


def flights(L, lo=.235, hi=.345, wide=(.7, 3.6), least=4):
    """equally spaced equal lines: [dict(deg (direction of the steps), u0, u1, v (positions), going)]"""
    n = length(L)
    E = L[(n > wide[0] * .45) & (n < wide[1] * 1.6)]
    if not len(E):
        return []
    a = angle180(E)
    out = []
    k = np.round(a / .5).astype(int) % 360
    for d in np.unique(k):
        m = np.abs((a - d * .5 + 90) % 180 - 90) < .4
        if m.sum() < least:
            continue
        deg = float(np.average((a[m] - d * .5 + 90) % 180 - 90, weights=n[(n > wide[0] * .45) & (n < wide[1] * 1.6)][m]) + d * .5) % 180
        deg = 0. if min(deg, 180 - deg) < .05 else 90. if abs(deg - 90) < .05 else deg
        fr = Frame(deg)
        A, B = fr.to(E[m][:, :2]), fr.to(E[m][:, 2:])
        v = (A[:, 1] + B[:, 1]) / 2
        u0, u1 = np.minimum(A[:, 0], B[:, 0]), np.maximum(A[:, 0], B[:, 0])
        # lines of one flight share their span: begin with the spans that occur most often
        done = []
        span = np.round(np.stack([u0, u1], 1) / .06).astype(int)
        _, inv, cnt = np.unique(span, axis=0, return_inverse=True, return_counts=True)
        inv = inv.ravel()
        tried = set()
        for i in np.lexsort((-(u1 - u0), -cnt[inv])):
            w = u1[i] - u0[i]
            if not wide[0] <= w <= wide[1] or inv[i] in tried:
                continue
            tried.add(inv[i])
            o = np.minimum(u1, u1[i]) - np.maximum(u0, u0[i])
            s = (o > .55 * w) & (np.abs(u0 - u0[i]) < .12) & (np.abs(u1 - u1[i]) < .12)
            if s.sum() >= 3:                                   # steps that the break line cuts off
                s |= (o > .25 * w) & ((np.abs(u0 - u0[i]) < .05) & (u1 < u1[i] + .05) | (np.abs(u1 - u1[i]) < .05) & (u0 > u0[i] - .05))
            x = np.sort(v[s])
            if len(x) < least:
                continue
            g = group(x, .03)
            x = np.array([x[g == q].mean() for q in np.unique(g)])
            best = None
            D = np.unique(np.round(np.diff(x), 3))
            D = np.unique(np.r_[D, np.round(x[2:] - x[:-2], 3) if len(x) > 2 else []])
            for t in D[(D >= lo) & (D <= hi)]:
                for z in x:
                    r = [z]
                    while True:
                        j = np.argmin(np.abs(x - r[-1] - t))
                        if abs(x[j] - r[-1] - t) > .02:
                            break
                        r.append(float(x[j]))
                    if best is None or len(r) > len(best):
                        best = r
            if best and len(best) >= least:
                done.append((len(best), float(u0[i]), float(u1[i]), best))
        done.sort(key=lambda q: -q[0])
        kept = []
        for c, p, q, r in done:
            if any(min(q, k[2]) - max(p, k[1]) > .3 * min(q - p, k[2] - k[1]) and min(r[-1], k[3][-1]) - max(r[0], k[3][0]) > .3 * (r[-1] - r[0]) for k in kept):
                continue
            kept.append((c, p, q, r))
        for c, p, q, r in kept:
            box = fr.box(p, q, r[0], r[-1])
            if any(box.intersection(f["poly"]).area > .3 * box.area for f in out):
                continue
            out.append(dict(deg=deg, u0=p, u1=q, v=r, going=float(np.median(np.diff(r))), poly=box))
    return out


def arrow(sheet, f):
    """the walking line of a flight: a line across its steps with a head at one end. -> (+1 | -1 along +v of the flight's frame, foot) or None"""
    fr, E = Frame(f["deg"]), sheet.lines
    v0, v1, w = f["v"][0], f["v"][-1], f["u1"] - f["u0"]
    A, B = fr.to(E[:, :2]), fr.to(E[:, 2:])
    m = (np.abs(A[:, 0] - B[:, 0]) < .012) & (A[:, 0] > f["u0"] + .18 * w) & (A[:, 0] < f["u1"] - .18 * w) & (np.maximum(A[:, 1], B[:, 1]) > v0 - .9) & (np.minimum(A[:, 1], B[:, 1]) < v1 + .9) & (np.abs(A[:, 1] - B[:, 1]) > .05)
    best = None
    for x in np.unique(np.round(A[m, 0], 2)):
        k = m & (np.abs(A[:, 0] - x) < .015)
        for a, b in join(np.sort(np.stack([A[k, 1], B[k, 1]], 1), 1).tolist(), .12):
            if b - a < 2.2 * f["going"] or min(b, v1) - max(a, v0) < 1.6 * f["going"]:
                continue
            tips = fr.back([[x, a], [x, b]])
            head = [0.0, 0.0]
            for g in sheet.fills:                                   # a small filled triangle
                if 5e-4 < g["poly"].area < .06 and g["poly"].area < .72 * g["poly"].minimum_rotated_rectangle.area:
                    for i in (0, 1):
                        if g["poly"].distance(Point(tips[i])) < .12:
                            head[i] += 2
            for i, v in ((0, a), (1, b)):                          # or two short lines that meet there
                for P, Q in ((A, B), (B, A)):
                    t = (np.hypot(P[:, 0] - x, P[:, 1] - v) < .05) & (np.hypot(*(Q - P).T) < .45) & (np.hypot(*(Q - P).T) > .04)
                    d = Q[t] - P[t]
                    c = d[:, 1] * (1 if i == 0 else -1) / np.maximum(1e-9, np.hypot(*d.T))
                    head[i] += .5 * int(((c > .6) & (c < .995)).sum())
            for cx, cy, r, a0, a1 in sheet.arcs:                    # a ring marks the foot
                if r < .16 and a1 - a0 > 300:
                    for i in (0, 1):
                        if math.dist((cx, cy), tips[i]) < r + .06:
                            head[1 - i] += 1
            if max(head) >= 1 and head[0] != head[1] and (best is None or max(head) * (b - a) > best[0]):
                i = int(head[1] > head[0])
                best = (max(head) * (b - a), 1 if i else -1, tips[1 - i])
    return best and best[1:]
