"""Thin ink of a picture -> straight lines and arcs with pen widths (pixels, y down)."""
import math

import cv2
import numpy as np
from scipy.spatial import cKDTree

import curves

_K = np.array([[1, 1, 1], [1, 0, 1], [1, 1, 1]], np.uint8)


def skeleton(ink):
    from skimage.morphology import skeletonize
    return skeletonize(ink)


def chains(skel):
    """skeleton -> ordered pixel chains between its crossings: [(points (n, 2) x y, closed?)]"""
    s = skel.astype(np.uint8)
    n = cv2.filter2D(s, cv2.CV_8U, _K, borderType=cv2.BORDER_CONSTANT)
    cross = (s > 0) & (n >= 3)
    b = s.copy()
    b[cross] = 0
    C, _ = cv2.findContours(b, cv2.RETR_LIST, cv2.CHAIN_APPROX_NONE)
    out = []
    for c in C:
        c = c[:, 0, :]
        m = len(c)
        if m < 3:
            if m:
                out.append((c.astype(float), False))
            continue
        # the outline of a curve one pixel wide runs along it and back: it turns round at the two ends
        turn = np.nonzero((np.roll(c, 1, 0) == np.roll(c, -1, 0)).all(1))[0]
        if len(turn) >= 2:
            i, j = int(turn[0]), int(turn[-1]) if len(turn) == 2 else int(turn[np.argmax(np.minimum(turn - turn[0], m - turn + turn[0]))])
            p = c[i:j + 1] if j > i else c[j:i + 1]
            if len(p) < m // 2:                           # the longer way round belongs to a spur
                p = np.concatenate([c[j:], c[:i + 1]])
            out.append((p.astype(float), False))
        elif len(turn) == 1:
            c = np.roll(c, -int(turn[0]), 0)
            out.append((c[:m // 2 + 1].astype(float), False))
        else:
            out.append((c.astype(float), True))
    return out, cross


class _Sums:
    """running sums of a chain: straight and circle fits of any part in constant time"""

    def __init__(self, P):
        self.o = P.mean(0)
        x, y = (P - self.o).T
        q = x * x + y * y
        self.P = P - self.o
        self.S = np.vstack([np.zeros(9), np.cumsum(np.stack([np.ones(len(x)), x, y, x * x, x * y, y * y, x * q, y * q, q], 1), 0)])

    def line(self, i, j):
        """points i..j-1 -> centre, direction, largest distance"""
        n, sx, sy, sxx, sxy, syy, *_ = self.S[j] - self.S[i]
        mx, my = sx / n, sy / n
        a, b, c = sxx / n - mx * mx, sxy / n - mx * my, syy / n - my * my
        t = .5 * math.atan2(2 * b, a - c)
        u = (math.cos(t), math.sin(t))
        d = np.abs((self.P[i:j, 0] - mx) * u[1] - (self.P[i:j, 1] - my) * u[0])
        return (mx, my), u, float(d.max())

    def circle(self, i, j):
        n, sx, sy, sxx, sxy, syy, sxq, syq, sq = self.S[j] - self.S[i]
        A = np.array([[sxx, sxy, sx], [sxy, syy, sy], [sx, sy, n]])
        try:
            a, b, c = np.linalg.solve(A, [sxq, syq, sq])
        except np.linalg.LinAlgError:
            return None
        r2 = c + a * a / 4 + b * b / 4
        if r2 <= 0:
            return None
        r = math.sqrt(r2)
        d = np.abs(np.hypot(self.P[i:j, 0] - a / 2, self.P[i:j, 1] - b / 2) - r)
        return a / 2, b / 2, r, float(d.max()), float(math.sqrt((d * d).mean()))


def primitives(P, tol, rmax, small=0.0):
    """one chain -> [('l', i, j) | ('a', i, j, cx, cy, r)]: the longest straight pieces one after the other, then what bends
    evenly over several of them becomes an arc. Arcs smaller than `small` are corners and stay lines"""
    n = len(P)
    S = _Sums(P)
    if n < 2 or S.line(0, n)[2] <= tol:
        return [("l", 0, n)]

    def bend(i, j, most=1.6):
        """circle of the points i..j, if they lie on one and it really bends"""
        if j - i < 8:
            return None
        c = S.circle(i, j)
        if not c or not small <= c[2] < rmax or c[3] > most * tol:
            return None
        sweep = min((j - i) / c[2], 2 * math.pi)
        if sweep < .3 or c[2] * (1 - math.cos(min(sweep, math.pi) / 2)) < 2.4 * tol or c[4] > .62 * tol:
            return None
        return c

    def reach(i):
        """largest j for which i..j is straight"""
        lo, step = min(i + 3, n), 6
        while lo < n:
            j = min(n, lo + step)
            if S.line(i, j)[2] <= tol:
                lo, step = j, step * 2
            else:
                hi = j
                while hi - lo > 1:
                    m = (lo + hi) // 2
                    lo, hi = (m, hi) if S.line(i, m)[2] <= tol else (lo, m)
                break
        return lo
    cut, i = [0], 0
    while i < n - 1:
        j = reach(i)
        i = j - 1 if j > i + 1 else j
        cut.append(i)
    if cut[-1] < n - 1:
        cut.append(n - 1)
    out, i, m = [], 0, len(cut) - 1
    if m > 60:                                            # a scribble
        return [("l", cut[i], cut[i + 1] + 1) for i in range(m)]
    while i < m:
        best = None
        for j in range(m, i + 1, -1):                     # the longest run of pieces on one circle
            c = bend(cut[i], cut[j] + 1)
            if c:
                # pieces much longer than the others are straight parts beside a round corner
                ln = [cut[k + 1] - cut[k] for k in range(i, j)]
                if j - i > 2 and max(ln) > 3.2 * sorted(ln)[len(ln) // 2] and max(ln) > 14:
                    continue
                if any(S.line(cut[k], cut[k + 1] + 1)[2] * 8 * c[2] < .25 * (cut[k + 1] - cut[k]) ** 2 and (cut[k + 1] - cut[k]) ** 2 > 20 * c[2] * tol for k in range(i, j)):
                    continue                              # one of them is straighter than the circle would be there
                best = (j, c)
                break
        if best:
            j, c = best
            out.append(("a", cut[i], cut[j] + 1, c[0] + S.o[0], c[1] + S.o[1], c[2]))
            i = j
        else:
            out.append(("l", cut[i], cut[i + 1] + 1))
            i += 1
    return out


def trace(ink, dist, tol=.9, rmax=600, small=0.0):
    """thin ink (bool) and distance to its edge -> lines (n, 4), their moments and widths, arc pieces [(points, cx, cy, r, width)]"""
    sk = skeleton(ink)
    C, cross = chains(sk)
    L, M, W, A = [], [], [], []
    for P, closed in C:
        n = len(P)
        if n < 2:
            continue
        w = max(1.0, 2 * float(np.median(dist[P[:, 1].astype(int), P[:, 0].astype(int)])) - .7)
        Q = np.vstack([P, P[:1]]) if closed else P
        for p in primitives(Q, tol, rmax, small):
            q = Q[p[1]:p[2]]
            if len(q) < 2:
                continue
            if p[0] == "l":
                L.append((*q[0], *q[-1]))
                M.append(moments(q))
                W.append(w)
            else:
                A.append((q, *p[3:6], w))
    return np.array(L, float).reshape(-1, 4), np.array(M, float).reshape(-1, 6), np.array(W), A


def moments(q):
    x, y = q.T
    return len(q), x.sum(), y.sum(), (x * x).sum(), (x * y).sum(), (y * y).sum()


def refit(M, ends):
    """moments and rough ends -> straight line through the points with these ends projected onto it"""
    n, sx, sy, sxx, sxy, syy = M
    mx, my = sx / n, sy / n
    a, b, c = sxx / n - mx * mx, sxy / n - mx * my, syy / n - my * my
    t = .5 * math.atan2(2 * b, a - c)
    u = np.array([math.cos(t), math.sin(t)])
    s = (np.asarray(ends).reshape(-1, 2) - (mx, my)) @ u
    return np.array([mx + u[0] * s.min(), my + u[1] * s.min(), mx + u[0] * s.max(), my + u[1] * s.max()])


def join(L, M, W, gap=7.0, side=1.3, ink=None):
    """pieces of one straight line on both sides of a crossing (or of a small hole in the ink) become one line
    -> lines, moments, widths, white gaps [(number, length)] that were bridged"""
    n = len(L)
    G = np.zeros((n, 2))
    if n < 2:
        return L, M, W, G
    for turn in range(3):
        n = len(L)
        d = L[:, 2:] - L[:, :2]
        ln = np.maximum(np.hypot(d[:, 0], d[:, 1]), 1e-6)
        u = d / ln[:, None]
        E = np.concatenate([L[:, :2], L[:, 2:]])
        out = np.concatenate([-u, u])                     # direction in which a line leaves its end
        own = np.tile(np.arange(n), 2)
        pairs = cKDTree(E).query_pairs(gap * (1 + .5 * turn), output_type="ndarray")
        if not len(pairs):
            break
        i, j = pairs.T
        a, b = own[i], own[j]
        ok = a != b
        i, j, a, b = i[ok], j[ok], a[ok], b[ok]
        v = E[j] - E[i]
        dv = np.hypot(v[:, 0], v[:, 1])
        long = np.where(ln[a] >= ln[b], a, b)
        short = np.where(ln[a] >= ln[b], b, a)
        cosa = -(out[i] * out[j]).sum(1)                  # they leave in opposite directions
        # how far the far end of the shorter one lies beside the longer one
        far = np.where((ln[a] >= ln[b])[:, None], E[(j + n) % (2 * n)], E[(i + n) % (2 * n)])
        near = np.where((ln[a] >= ln[b])[:, None], E[j], E[i])
        o = L[long, :2]
        lat = lambda p: np.abs((p[:, 0] - o[:, 0]) * u[long, 1] - (p[:, 1] - o[:, 1]) * u[long, 0])
        ahead = (v * out[i]).sum(1) >= -1.5
        limit = np.maximum(.97, np.cos(np.radians(2) + side / np.maximum(ln[short], 2)))
        ok = (cosa > np.minimum(limit, .999)) & (lat(near) < side) & (lat(far) < side + .012 * ln[short]) & ahead
        ok &= (np.abs(W[a] - W[b]) < np.maximum(1.6, .5 * np.maximum(W[a], W[b])))
        if not ok.any():
            break
        a, b, sc = a[ok], b[ok], dv[ok] - cosa[ok]
        white = _white(E[i[ok]], E[j[ok]], ink)
        G2 = np.zeros((n, 2))
        up = np.arange(n)
        used = set()

        def find(k):
            while up[k] != k:
                up[k] = up[up[k]]
                k = up[k]
            return k
        ei, ej = i[ok], j[ok]
        for k in np.argsort(sc).tolist():
            if int(ei[k]) in used or int(ej[k]) in used:
                continue
            p, q = find(int(a[k])), find(int(b[k]))
            if p != q:
                up[q] = p
                used.add(int(ei[k]))
                used.add(int(ej[k]))
                if white[k] > 1.5:
                    G2[int(a[k])] += (1, white[k])
        root = np.array([find(k) for k in range(n)])
        r, inv = np.unique(root, return_inverse=True)
        if len(r) == n:
            break
        M2 = np.zeros((len(r), 6))
        np.add.at(M2, inv, M)
        W2 = np.zeros(len(r))
        np.add.at(W2, inv, W * M[:, 0])
        G3 = np.zeros((len(r), 2))
        np.add.at(G3, inv, G + G2)
        G = G3
        W = W2 / M2[:, 0]
        order = np.argsort(inv, kind="stable")
        cut = np.searchsorted(inv[order], np.arange(len(r) + 1))
        N = np.empty((len(r), 4))
        for k in range(len(r)):
            m = order[cut[k]:cut[k + 1]]
            N[k] = refit(M2[k], L[m]) if len(m) > 1 or M2[k, 0] > 2 else L[m[0]]
        L, M = N, M2
    return L, M, W, G


def _white(P, Q, ink):
    """pixels without ink on the way from P to Q"""
    if ink is None:
        return np.zeros(len(P))
    f = np.linspace(0, 1, 24)[None, :, None]
    X = np.round(P[:, None] * (1 - f) + Q[:, None] * f).astype(int)
    x, y = np.clip(X[:, :, 0], 0, ink.shape[1] - 1), np.clip(X[:, :, 1], 0, ink.shape[0] - 1)
    return (~ink[y, x]).mean(1) * np.hypot(*(Q - P).T)


def dashes(L, W, G, reach):
    """dashed and dash-dotted lines whose pieces are still single -> lines, widths, white gaps, one long line each.
    `reach`: the longest gap. Collinear walls beside a door are no dashes: their gaps are few and uneven"""
    n = len(L)
    if n < 4:
        return L, W, G
    d = L[:, 2:] - L[:, :2]
    ln = np.maximum(np.hypot(d[:, 0], d[:, 1]), 1e-6)
    u = d / ln[:, None]
    E = np.concatenate([L[:, :2], L[:, 2:]])
    out = np.concatenate([-u, u])
    own = np.tile(np.arange(n), 2)
    pairs = cKDTree(E).query_pairs(reach, output_type="ndarray")
    if not len(pairs):
        return L, W, G
    i, j = pairs.T
    v = E[j] - E[i]
    dv = np.hypot(v[:, 0], v[:, 1])
    a, b = own[i], own[j]
    lat = np.abs(v[:, 0] * u[a, 1] - v[:, 1] * u[a, 0])
    lat2 = np.abs(v[:, 0] * u[b, 1] - v[:, 1] * u[b, 0])
    ok = (a != b) & ((out[i] * out[j]).sum(1) < -.96) & ((v * out[i]).sum(1) > .9 * dv) & (np.maximum(lat, lat2) < 1.6 + .04 * dv)
    ok &= (np.abs(W[a] - W[b]) < 2.2) & (np.minimum(ln[a], ln[b]) < 12 * reach)
    near = {}
    for p, q, z in zip(i[ok].tolist(), j[ok].tolist(), dv[ok].tolist()):
        for s, t in ((p, q), (q, p)):
            if s not in near or z < near[s][1]:
                near[s] = (t, z)
    seen, rows = np.zeros(n, bool), []
    nxt = lambda e: near[e][0] if e in near and near.get(near[e][0], (None,))[0] == e else None
    for s in range(n):
        if seen[s]:
            continue
        seen[s] = True
        row, gaps = [s], []
        for e0 in (s, s + n):
            e = e0
            while True:
                t = nxt(e)
                if t is None or seen[own[t]]:
                    break
                k = int(own[t])
                seen[k] = True
                gaps.append(near[e][1])
                row = row + [k] if e0 != s else [k] + row
                e = t - n if t >= n else t + n
        rows.append((row, gaps))
    keep, L2, W2, G2 = np.ones(n, bool), [], [], []
    for row, gaps in rows:
        if len(row) < 4:
            continue
        g = np.array(gaps)
        if np.median(np.abs(g - np.median(g))) > .3 * np.median(g) + 1:
            continue
        P = L[row].reshape(-1, 2)
        far = P[np.argmax(((P - P[0]) ** 2).sum(1))]
        far2 = P[np.argmax(((P - far) ** 2).sum(1))]
        keep[row] = False
        L2.append((*far2, *far))
        W2.append(float(np.average(W[row], weights=ln[row])))
        G2.append((G[row, 0].sum() + len(g), G[row, 1].sum() + g.sum()))
    if not L2:
        return L, W, G
    return np.concatenate([L[keep], np.array(L2)]), np.concatenate([W[keep], W2]), np.concatenate([G[keep], np.array(G2)])


def fine(L, M):
    """every line through the middle of its pixels"""
    return np.array([refit(m, l) for l, m in zip(L, M)]).reshape(-1, 4) if len(L) else L


def main_axes(L, least=.03):
    """directions (degrees 0..180) in which much of the drawing runs, exact to some hundredths"""
    d = L[:, 2:] - L[:, :2]
    ln = np.hypot(d[:, 0], d[:, 1])
    a = np.degrees(np.arctan2(d[:, 1], d[:, 0])) % 180
    h = np.bincount(np.round(a * 4).astype(int) % 720, ln ** 1.5, 720)
    s = sum(np.roll(h, k) for k in range(-3, 4))
    out = []
    while len(out) < 8:
        i = int(np.argmax(s))
        if s[i] < least * h.sum():
            break
        off = (a - i / 4 + 90) % 180 - 90
        m = (np.abs(off) < 1) & (ln > np.quantile(ln, .5))
        if m.any():
            o = np.argsort(off[m])
            c = np.cumsum((ln[m] ** 1.5)[o])
            out.append(((i / 4 + off[m][o][np.searchsorted(c, c[-1] / 2)]) % 180, float(s[i])))
        for k in range(-10, 11):
            s[(i + k) % 720] = 0
    return out


def straighten(L, axes, px=.8):
    """lines that run along a main direction, within what a pixel allows, run exactly along it"""
    if not len(L) or not axes:
        return L
    d = L[:, 2:] - L[:, :2]
    ln = np.maximum(np.hypot(d[:, 0], d[:, 1]), 1e-9)
    a = np.degrees(np.arctan2(d[:, 1], d[:, 0])) % 180
    best, off = np.full(len(L), np.nan), np.full(len(L), 99.0)
    for ax, _ in axes:
        q = np.abs((a - ax + 90) % 180 - 90)
        m = q < off
        best[m], off[m] = ax, q[m]
    ok = off < np.maximum(.35, np.minimum(9, np.degrees(np.arctan2(px, ln / 2))))
    t = np.radians(best[ok])
    u = np.stack([np.cos(t), np.sin(t)], 1)
    c = (L[ok, :2] + L[ok, 2:]) / 2
    s = (d[ok] * u).sum(1) / 2
    L = L.copy()
    L[ok] = np.concatenate([c - u * s[:, None], c + u * s[:, None]], 1)
    return L


def corners(L, reach):
    """ends that nearly touch another line are put onto it: rooms and outlines close"""
    n = len(L)
    if n < 2:
        return L
    import shapely
    G = shapely.linestrings(L.reshape(-1, 2, 2))
    tree = shapely.STRtree(G)
    N = L.copy()
    d = L[:, 2:] - L[:, :2]
    ln = np.maximum(np.hypot(d[:, 0], d[:, 1]), 1e-9)
    u = d / ln[:, None]
    for e in (0, 1):
        P = L[:, 2 * e:2 * e + 2]
        a, b = tree.query(shapely.points(P), predicate="dwithin", distance=reach)
        ok = a != b
        a, b = a[ok], b[ok]
        cr = u[a, 0] * u[b, 1] - u[a, 1] * u[b, 0]
        ok = np.abs(cr) > .3
        a, b, cr = a[ok], b[ok], cr[ok]
        w = L[b, :2] - P[a]
        t = (w[:, 0] * u[b, 1] - w[:, 1] * u[b, 0]) / cr  # way along the line to the crossing
        X = P[a] + u[a] * t[:, None]
        s = ((X - L[b, :2]) * u[b]).sum(1)
        ok = (np.abs(t) <= reach) & (s > -reach) & (s < ln[b] + reach) & (np.abs(t) < .45 * ln[a] + 1)
        for i, x, tt in sorted(zip(a[ok].tolist(), X[ok].tolist(), np.abs(t[ok]).tolist()), key=lambda q: -q[2]):
            N[i, 2 * e:2 * e + 2] = x                     # the nearest crossing comes last and stays
    return N


def swings(A, L, W, reach, tol, rmax):
    """bows that came out in several pieces, lines and arcs, end to end and all bending the same way -> whole arc pieces.
    -> arc pieces, mask of the lines that stay"""
    keep = np.ones(len(L), bool)
    ln = np.hypot(L[:, 2] - L[:, 0], L[:, 3] - L[:, 1]) if len(L) else np.zeros(0)
    small = np.nonzero((ln < .7 * rmax) & (ln > 2))[0]
    E = []                                                # pieces: points in order, width, number (lines first)
    for i in small.tolist():
        k = max(2, int(ln[i] / 2) + 1)
        f = np.linspace(0, 1, k)[:, None]
        E.append((L[i, :2] * (1 - f) + L[i, 2:] * f, W[i], i))
    for i, a in enumerate(A):
        E.append((a[0], a[4], -1 - i))
    n = len(E)
    if n < 2:
        return A, keep
    P = np.array([e[0][0] for e in E] + [e[0][-1] for e in E], float)
    U = np.empty((2 * n, 2))                              # direction in which a piece leaves its end
    for i, (p, *_) in enumerate(E):
        k = min(len(p) - 1, max(2, len(p) // 3), 12)
        for e, v in ((i, p[0] - p[k]), (i + n, p[-1] - p[-1 - k])):
            U[e] = v / max(math.hypot(*v), 1e-9)
    pairs = cKDTree(P).query_pairs(reach, output_type="ndarray")
    if not len(pairs):
        return A, keep
    i, j = pairs.T
    v = P[j] - P[i]
    dv = np.hypot(v[:, 0], v[:, 1])
    cosa = -(U[i] * U[j]).sum(1)
    ok = (i % n != j % n) & (cosa > .7) & (((v * U[i]).sum(1) > .6 * dv) | (dv < 2.5))
    cost = dv + 14 * (1 - cosa)
    near = {}
    for p, q, z in zip(i[ok].tolist(), j[ok].tolist(), cost[ok].tolist()):
        for s, t in ((p, q), (q, p)):
            if s not in near or z < near[s][1]:
                near[s] = (t, z)
    seen, out, gone = np.zeros(n, bool), [], np.zeros(len(A), bool)
    nxt = lambda e: near[e][0] if e in near and near.get(near[e][0], (None,))[0] == e else None
    for s in range(n):
        if seen[s]:
            continue
        seen[s] = True
        row = [(s, False)]
        for e0 in (s + n, s):                             # onwards from the last point, then backwards from the first
            e = e0
            while True:
                t = nxt(e)
                if t is None or seen[t % n]:
                    break
                k = t % n
                seen[k] = True
                back = t >= n                             # it is entered at its last point
                row = row + [(k, back)] if e0 >= n else [(k, not back)] + row
                e = k if back else k + n
        if len(row) < 2:
            continue
        Q = [E[k][0][::-1] if back else E[k][0] for k, back in row]
        cut = np.cumsum([0] + [len(q) for q in Q])
        S = _Sums(np.vstack(Q))
        a, m = 0, len(row)
        while a < m - 1:
            best = None
            for b in range(m, a + 1, -1):
                c = S.circle(cut[a], cut[b])
                if not c or not 2.5 * tol < c[2] < rmax or c[3] > 1.7 * tol + .006 * c[2] or c[4] > .62 * tol + .002 * c[2]:
                    continue
                X = S.P[cut[a]:cut[b]]
                w = np.unwrap(np.arctan2(X[:, 1] - c[1], X[:, 0] - c[0]))
                h = np.array([w[cut[k + 1] - cut[a] - 1] - w[cut[k] - cut[a]] for k in range(a, b)])
                if not (h > -.03).all() and not (h < .03).all() or abs(w[-1] - w[0]) < .6 or abs(w[-1] - w[0]) > 6.5:
                    continue                              # turns back on itself, or hardly bends
                if c[2] * (1 - math.cos(min(abs(w[-1] - w[0]), math.pi) / 2)) < 3 * tol:
                    continue
                best = b, c
                break
            if best is None:
                a += 1
                continue
            b, c = best
            who = [E[row[k][0]] for k in range(a, b)]
            out.append((np.vstack(Q[a:b]), c[0] + S.o[0], c[1] + S.o[1], c[2], float(np.median([e[1] for e in who]))))
            for e in who:
                if e[2] >= 0:
                    keep[e[2]] = False
                else:
                    gone[-1 - e[2]] = True
            a = b
    return [a for a, g in zip(A, gone) if not g] + out, keep


def _same_circle(A, tol):
    """arc pieces of one circle side by side, though none of them alone tells its centre well enough to find the others"""
    A = sorted(A, key=lambda a: -len(a[0]))
    i = 0
    while i < len(A):
        P, cx, cy, r, w = A[i]
        if len(P) / r > .3:
            C = np.array([(a[1], a[2], a[3], len(a[0]) / a[3]) for a in A])
            near = (np.hypot(C[:, 0] - cx, C[:, 1] - cy) < .2 * r) & (np.abs(C[:, 2] / r - 1) < .16) & (C[:, 3] > .15)
            near[i] = False
            for j in np.nonzero(near)[0].tolist():
                Q = A[j][0]
                if cKDTree(P[::2]).query(Q[::2])[0].min() > max(12.0, .16 * r):      # how far apart they are
                    continue
                f = curves.fit_circle(np.vstack([P, Q]))
                if f and f[3] < 1.5 * tol + .008 * r and .8 * r < f[2] < 1.25 * r:
                    A[i] = (np.vstack([P, Q]), *f[:3], w)
                    del A[j]
                    i = min(i, j) - 1
                    break
        i += 1
    return A


def join_arcs(A, L, W, tol=1.6):
    """arc pieces (and short straight ones that the tracer made of them) on one circle -> whole swings
    -> arcs [(cx, cy, r, a0, a1, width)] with angles as in a picture (y down), mask of the lines that stay"""
    keep = np.ones(len(L), bool)
    if not A:
        return [], keep
    A = _same_circle(A, tol)
    order = sorted(range(len(A)), key=lambda i: -len(A[i][0]))
    mid = np.array([a[0][len(a[0]) // 2] for a in A])
    used = np.zeros(len(A), bool)
    ln = np.hypot(L[:, 2] - L[:, 0], L[:, 3] - L[:, 1]) if len(L) else np.zeros(0)
    lm = (L[:, :2] + L[:, 2:]) / 2 if len(L) else np.zeros((0, 2))
    out = []
    for i in order:
        if used[i]:
            continue
        used[i] = True
        P, cx, cy, r, w = A[i]
        sweep = len(P) / r
        for _ in range(3 if sweep > .45 else 0):
            grown = False
            for j in np.nonzero(~used & (np.abs(np.hypot(mid[:, 0] - cx, mid[:, 1] - cy) - r) < 2 * tol))[0].tolist():
                q = A[j][0]
                if np.abs(np.hypot(q[:, 0] - cx, q[:, 1] - cy) - r).max() < tol:
                    P = np.vstack([P, q])
                    used[j] = grown = True
            f = curves.fit_circle(P)
            if f is None or f[3] > 1.5 * tol:
                break
            cx, cy, r = f[:3]
            if not grown:
                break
        t = np.degrees(np.arctan2(P[:, 1] - cy, P[:, 0] - cx)) % 360
        t = np.sort(t)
        g = np.diff(np.append(t, t[0] + 360))
        k = int(np.argmax(g))
        if g[k] < max(4, math.degrees(8 / r)):
            a0, a1 = 0.0, 360.0
        else:
            a0, a1 = t[(k + 1) % len(t)], t[k]
            a1 = a0 + (a1 - a0) % 360
        # short straight pieces along the circle, and at its ends
        near = np.nonzero(keep & (ln < .5 * r) & (np.abs(np.hypot(lm[:, 0] - cx, lm[:, 1] - cy) - r) < tol))[0]
        for j in near.tolist():
            q = L[j].reshape(2, 2)
            if np.abs(np.hypot(q[:, 0] - cx, q[:, 1] - cy) - r).max() > tol or ln[j] > 14 and ln[j] ** 2 / 8 / r > tol:
                continue
            u = lm[j] - (cx, cy)
            d = L[j, 2:] - L[j, :2]
            if abs(u @ d) > .35 * np.hypot(*u) * ln[j]:   # it crosses the circle
                continue
            m = math.degrees(math.atan2(u[1], u[0])) % 360
            h = math.degrees(ln[j] / 2 / r)
            v = (m - a0) % 360
            if v <= a1 - a0:
                keep[j] = False
            elif v - (a1 - a0) < h + 5:
                a1 = a0 + v + h
                keep[j] = False
            elif 360 - v < h + 5:
                a0, a1 = a0 - (360 - v) - h, a1
                a1 = a1 if a1 - a0 < 360 else a0 + 360
                keep[j] = False
        out.append((cx, cy, r, a0, min(a1, a0 + 360), w))
    return out, keep
