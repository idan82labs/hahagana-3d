"""Curves of drawings: Bezier curves and chains of short lines that are circular arcs become arcs again.
Door swings, round columns and revolving doors are read from these."""
import math

import numpy as np
from scipy.spatial import cKDTree


def circle3(a, b, c):
    """circles through three points each: arrays (n, 2) -> centres (n, 2), radii (n); straight ones get an infinite radius"""
    ax, ay = a[:, 0], a[:, 1]
    bx, by, cx, cy = b[:, 0] - ax, b[:, 1] - ay, c[:, 0] - ax, c[:, 1] - ay
    d = 2 * (bx * cy - by * cx)
    with np.errstate(divide="ignore", invalid="ignore"):
        ux = (cy * (bx * bx + by * by) - by * (cx * cx + cy * cy)) / d
        uy = (bx * (cx * cx + cy * cy) - cx * (bx * bx + by * by)) / d
        r = np.hypot(ux, uy)
    bad = ~np.isfinite(r)
    r[bad] = np.inf
    return np.stack([ux + ax, uy + ay], 1), r


def bezier_at(P, t):
    """cubic curves (n, 4, 2) at parameters t (m) -> (n, m, 2)"""
    t = np.asarray(t, float)
    w = np.stack([(1 - t) ** 3, 3 * t * (1 - t) ** 2, 3 * t * t * (1 - t), t ** 3], 1)
    return np.einsum("mk,nkd->nmd", w, P)


def bezier_arcs(P, tol=.01):
    """cubic curves (n, 4, 2) -> kind (n) 0 free curve, 1 arc, 2 straight; arcs (n, 5) cx cy r a0 a1 (degrees CCW)"""
    n = len(P)
    kind, out = np.zeros(n, int), np.zeros((n, 5))
    if not n:
        return kind, out
    Q = bezier_at(P, [0, .12, .3, .5, .7, .88, 1])
    chord = np.hypot(*(Q[:, 6] - Q[:, 0]).T)
    size = np.maximum(np.ptp(Q[:, :, 0], axis=1), np.ptp(Q[:, :, 1], axis=1))
    closed = chord < 1e-6 * np.maximum(size, 1e-9)
    c, r = circle3(Q[:, 0], Q[:, 3], np.where(closed[:, None], Q[:, 4], Q[:, 6]))
    with np.errstate(invalid="ignore"):
        d = np.abs(np.hypot(Q[:, :, 0] - c[:, None, 0], Q[:, :, 1] - c[:, None, 1]) - r[:, None])
    # distance of the inner points from the chord: a straight line written as a curve
    with np.errstate(divide="ignore", invalid="ignore"):
        u = (Q[:, 6] - Q[:, 0]) / chord[:, None]
        off = np.abs((Q[:, :, 0] - Q[:, :1, 0]) * u[:, None, 1] - (Q[:, :, 1] - Q[:, :1, 1]) * u[:, None, 0]).max(1)
    straight = ~closed & (off < np.maximum(tol, .001 * chord))
    arc = ~straight & np.isfinite(r) & (np.nan_to_num(d.max(1), nan=1e9) < np.maximum(tol, .006 * r)) & (r < 1e5 * np.maximum(size, 1e-9))
    kind[straight], kind[arc] = 2, 1
    a = np.degrees(np.arctan2(Q[:, [0, 3, 6], 1] - c[:, None, 1], Q[:, [0, 3, 6], 0] - c[:, None, 0]))
    m, e = Q[:, 3], Q[:, 6]
    ccw = (m[:, 0] - Q[:, 0, 0]) * (e[:, 1] - m[:, 1]) - (m[:, 1] - Q[:, 0, 1]) * (e[:, 0] - m[:, 0]) > 0
    a0, a1 = np.where(ccw, a[:, 0], a[:, 2]), np.where(ccw, a[:, 2], a[:, 0])
    a0 = np.nan_to_num(a0) % 360
    out[:, 0:2], out[:, 2], out[:, 3] = np.nan_to_num(c), np.where(np.isfinite(r), r, 0), a0
    out[:, 4] = a0 + (np.nan_to_num(a1) - a0) % 360
    return kind, out


def flatten(P, tol=.02):
    """one cubic curve (4, 2) -> points after the first one, no farther than tol from the curve"""
    P = np.asarray(P, float)
    dd = max(np.hypot(*(P[0] - 2 * P[1] + P[2])), np.hypot(*(P[1] - 2 * P[2] + P[3])))
    n = int(min(64, max(1, math.ceil(math.sqrt(.75 * dd / max(tol, 1e-9))))))
    return bezier_at(P[None], np.linspace(0, 1, n + 1)[1:])[0]


def arc_points(cx, cy, r, a0, a1, tol=.02):
    """points along an arc (degrees CCW), both ends included"""
    step = math.degrees(2 * math.acos(max(-1, 1 - min(tol / max(r, 1e-9), 1)))) or 1
    n = max(2, int(math.ceil((a1 - a0) / min(max(step, 1.5), 15))) + 1)
    t = np.radians(np.linspace(a0, a1, n))
    return np.stack([cx + r * np.cos(t), cy + r * np.sin(t)], 1)


def merge_arcs(A, tol=.02):
    """arcs (cx, cy, r, a0, a1, style) that continue each other on the same circle become one; whole circles 0..360"""
    groups = {}
    for a in A:
        q = max(tol, .012 * a[2])
        groups.setdefault((a[5], round(a[2] / q / 2)), []).append(a)
    out = []
    done = set()
    for (st, k), g in groups.items():
        for i, a in enumerate(g):
            if id(a) in done:
                continue
            same = [a]
            done.add(id(a))
            q = max(tol, .012 * a[2])
            for kk in (k - 1, k, k + 1):
                for b in groups.get((st, kk), ()):
                    if id(b) not in done and abs(a[0] - b[0]) < q and abs(a[1] - b[1]) < q and abs(a[2] - b[2]) < q:
                        same.append(b)
                        done.add(id(b))
            if len(same) == 1:
                out.append(a if a[4] - a[3] < 359.5 else (*a[:3], 0.0, 360.0, a[5]))
                continue
            eps = max(1.0, math.degrees(2 * q / max(a[2], 1e-9)))
            S = sorted((b[3] % 360, b[3] % 360 + b[4] - b[3], b) for b in same)
            runs = [[S[0][0], S[0][1], [S[0][2]]]]
            for s, e, b in S[1:]:
                if s <= runs[-1][1] + eps:
                    runs[-1][1] = max(runs[-1][1], e)
                    runs[-1][2].append(b)
                else:
                    runs.append([s, e, [b]])
            if len(runs) > 1 and runs[-1][1] - 360 >= runs[0][0] - eps:
                last = runs.pop()
                runs[0] = [last[0] - 360, max(runs[0][1], last[1] - 360), last[2] + runs[0][2]]
            for s, e, bs in runs:
                w = np.array([max(b[4] - b[3], 1e-6) for b in bs])
                m = (np.array([b[:3] for b in bs]) * w[:, None]).sum(0) / w.sum()
                if e - s >= 359:
                    s, e = 0.0, 360.0
                out.append((float(m[0]), float(m[1]), float(m[2]), s % 360, s % 360 + e - s, st))
    return join_ends(out, tol)


def join_ends(A, tol=.02):
    """arcs that go on where another one ends, though their centres and radii differ a little -> one arc

    Files round their numbers: the two halves of a small door swing then have circles that differ by some per cent, but one
    circle runs through all their points. A = [(cx, cy, r, a0, a1, style)]"""
    at = lambda a, t: (a[0] + a[2] * math.cos(math.radians(t)), a[1] + a[2] * math.sin(math.radians(t)))
    A = [tuple(a) for a in A]
    for _ in range(4):
        open_ = [i for i, a in enumerate(A) if a[4] - a[3] < 359.5]
        if len(open_) < 1:
            break
        S = cKDTree(np.array([at(A[i], A[i][3]) for i in open_]))
        E = np.array([at(A[i], A[i][4]) for i in open_])
        reach = np.array([max(2.5 * tol, min(.03 * A[i][2], 12 * tol)) for i in open_])
        gone, new = set(), []
        for k, near in enumerate(S.query_ball_point(E, reach)):
            i = open_[k]
            a = A[i]
            best = None
            for j in (open_[q] for q in near):
                b = A[j]
                if i in gone or j in gone or b[5] != a[5] or i == j and a[4] - a[3] < 300 or not .8 < a[2] / b[2] < 1.25:
                    continue
                if abs((a[4] - b[3] + 180) % 360 - 180) > 14 or a[4] - a[3] + (b[4] - b[3] if i != j else 0) > 366:
                    continue                              # a corner, or more than one turn
                P = np.vstack([arc_points(*c[:5]) for c in ((a, b) if i != j else (a,))])
                f = fit_circle(P)
                if f and f[3] < max(1.6 * tol, .0075 * f[2]) and (best is None or f[3] < best[1][3]):
                    best = j, f
            if best:
                j, (cx, cy, r, _) = best
                b = A[j]
                sweep = a[4] - a[3] + (b[4] - b[3] if i != j else 0)
                p, q = at(a, a[3]), at(b, b[4])
                a0, a1 = (math.degrees(math.atan2(v[1] - cy, v[0] - cx)) for v in (p, q))
                s = (a1 - a0) % 360                       # the exact ends, the turn as it was drawn
                s += 360 * round((sweep - s) / 360)
                gone |= {i, j}
                whole = s > 352 or i == j or s < 8
                new.append((cx, cy, r, 0.0, 360.0, a[5]) if whole else (cx, cy, r, a0 % 360, a0 % 360 + s, a[5]))
        if not gone:
            break
        A = [a for i, a in enumerate(A) if i not in gone] + new
    return A


def chain_arcs(V, tol):
    """a chain of points (n, 2) -> [(first index, last index, cx, cy, r, a0, a1)] of the parts that are drawn arcs:
    at least four short lines (three when they turn far) that turn the same way by similar steps on one circle"""
    n = len(V)
    if n < 4:
        return []
    d = np.diff(V, axis=0)
    ln = np.hypot(d[:, 0], d[:, 1])
    ang = np.arctan2(d[:, 1], d[:, 0])
    turn = (np.diff(ang) + math.pi) % (2 * math.pi) - math.pi
    res, i = [], 0
    while i < n - 3:
        t0 = turn[i]
        if not .004 < abs(t0) < .62:
            i += 1
            continue
        j = i + 1                                         # points i .. j+1 so far
        while j < n - 2 and turn[j] * t0 > 0 and abs(turn[j]) < .62 and .2 < abs(turn[j] / t0) < 5 and ln[j + 1] < 6 * ln[i:j + 1].max():
            j += 1
        best = None
        k = j + 1
        while k - i >= 3:                                 # longest part from i on that lies on one circle
            f = fit_circle(V[i:k + 1])
            if f is not None:
                cx, cy, r, err = f
                mid = (V[i:k] + V[i + 1:k + 1]) / 2       # the lines are chords: their middles lie inside by the sagitta
                sag = np.abs(r - np.hypot(mid[:, 0] - cx, mid[:, 1] - cy))
                sweep = abs(turn[i:k - 1].sum()) + (abs(turn[i]) + abs(turn[k - 2])) / 2
                if err < max(tol, .004 * r) and sag.max() < max(2 * tol, .05 * r) and (sweep > .2 and k - i >= 4 or sweep > .6):
                    best = (k, cx, cy, r)
                    break
            k = i + 3 + (k - i - 3) * 3 // 4 if k - i > 8 else k - 1
        if best is None:
            i += 1
            continue
        k, cx, cy, r = best
        while k < n - 1 and abs(math.hypot(V[k + 1][0] - cx, V[k + 1][1] - cy) - r) < max(tol, .004 * r) and k - 1 < len(turn) and turn[k - 1] * t0 > 0:
            k += 1
        a0 = math.degrees(math.atan2(V[i][1] - cy, V[i][0] - cx))
        a1 = math.degrees(math.atan2(V[k][1] - cy, V[k][0] - cx))
        total = 0.0
        for q in range(i, k):
            u, v = V[q] - (cx, cy), V[q + 1] - (cx, cy)
            total += math.degrees(math.atan2(u[0] * v[1] - u[1] * v[0], u @ v))
        if total < 0:
            a0, total = a1, -total
        res.append((i, k, cx, cy, r, a0 % 360, a0 % 360 + min(total, 360.0)))
        i = k
    return res


def fit_circle(P):
    """least squares circle -> cx, cy, r, largest distance of a point from it (or None)"""
    P = np.asarray(P, float)
    m = P.mean(0)
    x, y = (P - m).T
    s = max(np.abs(x).max(), np.abs(y).max())
    if s <= 0:
        return None
    x, y = x / s, y / s
    A = np.stack([x, y, np.ones(len(x))], 1)
    try:
        q, *_ = np.linalg.lstsq(A, x * x + y * y, rcond=None)
    except np.linalg.LinAlgError:
        return None
    cx, cy = q[0] / 2, q[1] / 2
    v = q[2] + cx * cx + cy * cy
    if v <= 0:
        return None
    r = math.sqrt(v)
    if r > 1e4:
        return None
    err = np.abs(np.hypot(x - cx, y - cy) - r).max()
    return cx * s + m[0], cy * s + m[1], r * s, err * s


def lines_to_arcs(L, S, tol, longest):
    """single lines L (n, 4) with styles S, in any order -> (mask of lines that stay, arcs). Lines that touch end to end
    are joined to chains first; only lines shorter than `longest` can be part of an arc"""
    n = len(L)
    keep = np.ones(n, bool)
    if n < 4:
        return keep, []
    ln = np.hypot(L[:, 2] - L[:, 0], L[:, 3] - L[:, 1])
    idx = np.nonzero((ln < longest) & (ln > tol * .02))[0]
    if len(idx) < 4:
        return keep, []
    q = max(tol * .5, 1e-9)
    ends = np.concatenate([L[idx, :2], L[idx, 2:]])
    key = np.round(ends / q).astype(np.int64)
    key -= key.min(0)
    code = key[:, 0] * (int(key[:, 1].max()) + 2) + key[:, 1]
    st = np.asarray(S)[idx]
    code = code * (int(st.max()) + 1) + np.concatenate([st, st])
    _, node = np.unique(code, return_inverse=True)
    m = len(idx)
    A, B = node[:m], node[m:]
    deg = np.bincount(node)
    at = {}                                               # node with exactly two lines -> these lines
    two = deg == 2
    for i in np.nonzero(two[A])[0].tolist():
        at.setdefault(int(A[i]), []).append(i)
    for i in np.nonzero(two[B])[0].tolist():
        at.setdefault(int(B[i]), []).append(i)
    used = np.zeros(m, bool)
    arcs = []
    for s in range(m):
        if used[s]:
            continue
        used[s] = True
        chain = [(s, False)]                              # (line, turned round)
        for end in (0, 1):                                # forward from B, then backward from A
            i, rev = chain[-1] if end == 0 else chain[0]
            while True:
                nd = int((A if rev else B)[i]) if end == 0 else int((B if rev else A)[i])
                nx = [j for j in at.get(nd, ()) if not used[j]]
                if not nx:
                    break
                j = nx[0]
                used[j] = True
                rev = bool(B[j] == nd) if end == 0 else bool(A[j] == nd)
                if end == 0:
                    chain.append((j, rev))
                else:
                    chain.insert(0, (j, rev))
                i = j
        if len(chain) < 3:
            continue
        P = [L[idx[i]][[2, 3]] if r else L[idx[i]][[0, 1]] for i, r in chain]
        i, r = chain[-1]
        P.append(L[idx[i]][[0, 1]] if r else L[idx[i]][[2, 3]])
        V = np.array(P)
        for a, b, cx, cy, rad, a0, a1 in chain_arcs(V, tol):
            arcs.append((cx, cy, rad, a0, a1, int(st[chain[0][0]])))
            for i, _ in chain[a:b]:
                keep[idx[i]] = False
    return keep, arcs
