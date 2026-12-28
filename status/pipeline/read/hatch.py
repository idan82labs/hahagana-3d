"""Hatched areas that were drawn as many parallel lines -> one filled area.

A family of hatch lines has one pen, one direction and even distances. Which area is hatched follows from the outlines
around it: a closed cell of the other lines counts as hatched when the length of the family's lines inside it times their
distance is about its area (that holds for thick walls and for partitions with a single stroke every now and then).
Hatches without outlines get the area between neighbouring strokes."""
import numpy as np
import shapely
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components
from scipy.spatial import cKDTree
from shapely.ops import polygonize

import shapes


def axes(L, w=None):
    """main directions of the drawing in degrees 0..90, by length"""
    d = L[:, 2:4] - L[:, :2]
    ln = np.hypot(d[:, 0], d[:, 1])
    a = np.degrees(np.arctan2(d[:, 1], d[:, 0])) % 90
    h = np.bincount(np.round(a).astype(int) % 90, ln, 90)
    h = h + np.roll(h, 1) + np.roll(h, -1)
    return [i for i in range(90) if h[i] > .06 * ln.sum() and h[i] >= max(h[i - 1], h[(i + 1) % 90])]


def links(L, S, q=.02):
    """which lines are pieces of a curve: at both ends goes on one other line of the same pen that turns a little. Five equal WC pans in a row have even families of
    such pieces, but no hatch has"""
    n = len(L)
    P = np.round(np.concatenate([L[:, :2], L[:, 2:4]]) / q).astype(np.int64)
    P -= P.min(0)
    code = (P[:, 0] * (int(P[:, 1].max()) + 2) + P[:, 1]) * (int(S.max()) + 1) + np.concatenate([S, S])
    o = np.argsort(code, kind="stable")
    c = code[o]
    first = np.flatnonzero(np.r_[True, c[1:] != c[:-1]])
    two = first[np.diff(np.r_[first, len(c)]) == 2]
    i, j = o[two], o[two + 1]                             # the two ends that meet
    d = L[:, 2:4] - L[:, :2]
    d = d / np.maximum(np.hypot(d[:, 0], d[:, 1]), 1e-12)[:, None]
    away = np.concatenate([d, -d])                        # from the end into its line
    cos = -(away[i] * away[j]).sum(1)                     # 1 = goes straight on
    bent = (cos > np.cos(np.radians(40))) & (cos < np.cos(np.radians(2)))
    at = np.zeros(2 * n, bool)
    at[i[bent]] = at[j[bent]] = True
    return at[:n] & at[n:]


def _even(L, idx, u, n, ln, most):
    """the most frequent distance between neighbours among lines of one direction -> (distance, which have it, (place along, place across, half length), which have it or meet others) or None"""
    M = (L[idx, :2] + L[idx, 2:4]) / 2
    s, y, half = M @ u, M @ n, ln[idx] / 2
    q, j = cKDTree(np.stack([s, y], 1)).query(np.stack([s, y], 1), k=min(9, len(idx)))
    dy = np.abs(y[j] - y[:, None])
    apart = np.abs(s[j] - s[:, None]) - half[j] - half[:, None]          # negative: side by side
    ok = (dy > 1e-3) & (dy < most) & (apart < 1.5 * dy)
    g = np.where(ok, dy, np.inf).min(1)
    fin = np.isfinite(g)
    if fin.sum() < 10:
        return None
    lg = np.log(g[fin])
    b = np.round(lg / .03).astype(int)
    v, c = np.unique(b, return_counts=True)
    top = v[np.argmax(c)]
    gap = float(np.exp(np.median(lg[np.abs(b - top) <= 1])))
    even = fin & (np.abs(g / gap - 1) < .06)
    if even.sum() < 10 or even.sum() < .4 * len(idx):
        return None
    # where two walls meet, the nearest stroke belongs to the other one: any neighbour at this distance will do
    return gap, even, (s, y, half), even | (ok & (np.abs(dy / gap - 1) < .06)).any(1)


def _lent(L, more, u, n, ln, idx, f):
    """strokes that an earlier distance has taken by chance, but that stand in the row of this one: a neighbour at the right distance on both sides"""
    gap, _, x, even = f
    if len(more) and even.any():
        M = (L[more, :2] + L[more, 2:4]) / 2
        s, y, half = M @ u, M @ n, ln[more] / 2
        tree, side = cKDTree(np.stack([x[0], x[1]], 1)[even]), []
        for k in (1, -1):                                 # the next stroke lies anywhere along the line, but overlaps
            q, j = tree.query(np.stack([s, y + k * gap], 1), k=min(4, int(even.sum())))
            j = np.minimum(np.atleast_2d(j.reshape(len(more), -1)), even.sum() - 1)
            side.append(((np.abs(x[1][even][j] - y[:, None] - k * gap) < .06 * gap) & (np.abs(x[0][even][j] - s[:, None]) < half[:, None] + x[2][even][j])).any(1))
        t = side[0] & side[1]
        idx, even, x = np.concatenate([idx, more[t]]), np.concatenate([even, t[t]]), tuple(np.concatenate([a, b[t]]) for a, b in zip(x, (s, y, half)))
    return idx, gap, even, x


def _families(L, S, widths, most):
    """[(numbers of the lines, angle, distance, dense?)]"""
    d = L[:, 2:4] - L[:, :2]
    ln = np.hypot(d[:, 0], d[:, 1])
    ang = np.degrees(np.arctan2(d[:, 1], d[:, 0])) % 180
    key = S.astype(np.int64) * 360 + np.round(ang * 2).astype(np.int64) % 360
    key[links(L, S)] = -999
    out = []
    ks, cnt = np.unique(key[key >= 0], return_counts=True)
    done = set()
    for k in ks[np.argsort(-cnt)].tolist():
        if k in done:
            continue
        st, a = divmod(k, 360)
        near = [st * 360 + (a + i) % 360 for i in (-1, 0, 1)]
        done.update(near)
        idx = np.nonzero(np.isin(key, near) & (ln > 1e-6))[0]
        if len(idx) < 12:
            continue
        t = np.radians(np.median(ang[idx]) if a not in (0, 359, 1) else 0)
        # the last strokes in the corner of a wall are so short that rounded coordinates turn them
        idx = np.union1d(idx, np.nonzero((S == st) & (key >= 0) & (ln > .4) & (np.abs(np.radians((ang - np.degrees(t) + 90) % 180 - 90)) * ln < .05) & (ln < 1.2 * np.median(ln[idx])))[0])
        u, n = np.array([np.cos(t), np.sin(t)]), np.array([-np.sin(t), np.cos(t)])
        got, every = [], idx
        while len(idx) >= 12 and len(got) < 4:            # one pen and one direction, but walls of concrete and of blocks have strokes of different distance
            f = _even(L, idx, u, n, ln, most)
            if f is None:
                break
            got.append(_lent(L, np.setdiff1d(every, idx), u, n, ln, idx, f))
            idx = idx[~f[1]]
        for i, (idx, gap, even, x) in enumerate(got):
            dense = gap <= max(2.2 * widths[st], .3)
            fam = idx if even.sum() > .6 * len(idx) and not dense and i == len(got) - 1 else idx[even]
            out.append((fam, float(np.degrees(t)), gap, dense, (*x, idx, even)))
    if not out:
        return out
    # treads of stairs, tiles and mullions are even families, too, but they run along the walls
    other = np.ones(len(L), bool)
    for f in out:
        other[f[0]] = False
    main = axes(L[other]) if other.sum() > 10 else []
    off = lambda a: min((min(abs(a % 90 - m), 90 - abs(a % 90 - m)) for m in main), default=45)
    return [f for f in out if f[3] or off(f[1]) >= 8]


def find(L, S, widths, sheet, fills=()):
    """L (n, 4), styles (n), pen width of every style -> (mask of lines that stay, [(polygon, style, solid?, angle, distance)])"""
    n = len(L)
    keep = np.ones(n, bool)
    if n < 20:
        return keep, []
    F = _families(L, S, widths, .012 * sheet)
    if not F:
        return keep, []
    fam = np.zeros(n, bool)
    for f in F:
        fam[f[0]] = True
    G = shapely.linestrings(L[:, :4].reshape(-1, 2, 2))
    rest = np.nonzero(~fam)[0]
    tree = shapely.STRtree(G[rest]) if len(rest) else None
    out = []
    cells = []
    if tree is not None and any(not f[3] for f in F):
        E = np.concatenate([np.concatenate([L[f[0], :2], L[f[0], 2:4]]) for f in F if not f[3]])
        reach = max(f[2] for f in F if not f[3]) * 1.5
        a, b = tree.query(shapely.points(E), predicate="dwithin", distance=reach)
        near = rest[np.unique(b)]
        if len(near):
            net = shapely.union_all(shapely.set_precision(G[near], 1e-3))
            cells = [c for c in polygonize(net) if c.area > 1e-3]
    hatched = np.zeros(len(cells), bool)
    owner = np.full(len(cells), -1)
    ctree = shapely.STRtree(cells) if cells else None
    for fi, (idx, ang, gap, dense, extra) in enumerate(F):
        left = idx
        if ctree is not None and not dense:
            i, c = ctree.query(G[idx], predicate="intersects")
            ln = shapely.length(shapely.intersection(G[idx][i], np.array(cells, object)[c]))
            tot = np.bincount(c, ln, len(cells))
            A = np.array([q.area for q in cells])
            cover = tot * gap / A
            good = (cover > .55) & (cover < 1.6) & (A > .5 * gap * gap)
            hatched |= good
            owner[good] = fi
            inside = np.bincount(i, np.where(good[c], ln, 0), len(idx))
            whole = shapely.length(G[idx])
            eaten = inside > .5 * whole
            keep[idx[eaten]] = False
            left = idx[~eaten]
        # strokes without outlines around them
        s, y, half, group, even = extra
        mine = np.isin(group, left) & even
        k = np.nonzero(mine)[0]
        if len(k) >= 5:
            polys, used = _between(L[group[k]], s[k], y[k], half[k], gap, ang)
            for p in polys:
                if p.area > 3 * gap * gap:
                    out.append((p, int(S[idx[0]]), dense, ang, gap))
            if polys:
                U = shapely.union_all([p for p, *_ in out[-len(polys):]] or polys).buffer(gap * .2)
                gone = group[k][used]
                gone = gone[shapely.intersects(U, G[gone])]
                keep[gone] = False
    if hatched.any():
        # slivers between hatched cells belong to them
        C = np.array(cells, object)
        small = np.nonzero(~hatched)[0]
        for fi, (idx, ang, gap, dense, _) in enumerate(F):
            U = shapely.union_all(C[owner == fi]) if (owner == fi).any() else None
            if U is None:
                continue
            for c in small.tolist():
                if C[c].area < 1.5 * gap * gap and shapely.intersects(C[c], U):
                    if shapely.length(shapely.intersection(C[c].exterior, U)) > .45 * C[c].exterior.length:
                        owner[c] = fi
            U = shapely.union_all(C[owner == fi])
            out += [(p, int(S[idx[0]]), dense, ang, gap) for p in shapes.parts(U) if p.area > .5 * gap * gap]
    return keep, out


def in_picture(L, W, ink, axes_, most):
    """the same for lines traced from a picture, where ends do not meet exactly: which white cells between the strokes are
    hatched area? -> (mask of lines that stay, [(mask of the area, angle, distance)]). `axes_`: main directions of the drawing"""
    import cv2
    keep = np.ones(len(L), bool)
    if len(L) < 12:
        return keep, []
    d = L[:, 2:4] - L[:, :2]
    ln = np.hypot(d[:, 0], d[:, 1])
    ang = np.degrees(np.arctan2(d[:, 1], d[:, 0])) % 180
    off = np.full(len(L), 90.0)
    for a, _ in axes_[:4]:
        off = np.minimum(off, np.abs((ang - a + 90) % 180 - 90))
    cand = (off > 14) & (ln < most) & (ln > 3)
    if cand.sum() < 8:
        return keep, []
    _, cells, st, _ = cv2.connectedComponentsWithStats((~ink).astype(np.uint8), connectivity=4)
    area = st[:, cv2.CC_STAT_AREA].astype(float)
    out = []
    h = np.bincount(np.round(ang[cand]).astype(int) % 180, ln[cand], 180)
    s = sum(np.roll(h, k) for k in range(-5, 6))
    for _ in range(4):
        top = int(np.argmax(s))
        if s[top] < .12 * h.sum() or s[top] < 60:
            break
        s[[(top + k) % 180 for k in range(-16, 17)]] = 0
        idx = np.nonzero(cand & (np.abs((ang - top + 90) % 180 - 90) < 11) & keep)[0]
        if len(idx) < 6:
            continue
        big = idx[ln[idx] >= np.quantile(ln[idx], .5)]
        q = (ang[big] - top + 90) % 180 - 90
        ang0 = top + float(np.average(q, weights=ln[big]))
        t = np.radians(ang0)
        u, n = np.array([np.cos(t), np.sin(t)]), np.array([-np.sin(t), np.cos(t)])
        M = (L[idx, :2] + L[idx, 2:4]) / 2
        x, y, half = M @ u, M @ n, ln[idx] / 2
        k = min(9, len(idx))
        _, j = cKDTree(np.stack([x, y], 1)).query(np.stack([x, y], 1), k=k)
        dy = np.abs(y[j] - y[:, None])
        side = np.abs(x[j] - x[:, None]) - .8 * (half[j] + half[:, None])
        like = np.maximum(half[j], half[:, None]) < 2.2 * np.minimum(half[j], half[:, None]) + 3
        ok = (dy > 2.5) & (dy < .5 * most) & (side < .25 * dy) & like
        g = np.where(ok, dy, np.inf).min(1)
        fin = np.isfinite(g)
        for _ in range(3):                                # patterns of different width in one direction
            if fin.sum() < 6:
                break
            lg = np.log(g[fin])
            v = np.arange(lg.min(), lg.max() + .1, .05)
            votes = [(np.abs(lg - z) < .16).sum() for z in v]
            z = v[int(np.argmax(votes))]
            gap = float(np.exp(np.median(lg[np.abs(lg - z) < .16])))
            even = fin & (np.abs(np.log(np.where(fin, g, 1)) - np.log(gap)) < .22)
            if even.sum() < 6:
                break
            pair = ok & (np.abs(np.log(np.maximum(dy, 1e-3) / gap)) < .3) & even[:, None] & even[j]
            up = np.arange(len(idx))                      # strokes in a row, at least four

            def find(i):
                while up[i] != i:
                    up[i] = up[up[i]]
                    i = up[i]
                return i
            for a, b in zip(*np.nonzero(pair)):
                p, q = find(a), find(j[a, b])
                if p != q:
                    up[max(p, q)] = min(p, q)
            root = np.array([find(i) for i in range(len(idx))])
            size = np.bincount(root, minlength=len(idx))
            row = even & (size[root] >= 4)
            if row.sum() >= 6:
                m = _cells(L[idx[row]], n, gap, cells, area, ink)
                if m is not None:
                    keep[idx[row]] = False
                    out.append((m, ang0 % 180, gap))
            fin &= ~even
    return keep, out


def _cells(S, n, gap, cells, area, ink):
    """mask of the white cells beside the strokes S, with the strokes and half of the lines around them"""
    import cv2
    H, W = cells.shape
    touch = {}
    for f in (.25, .5, .75):
        P = S[:, :2] * (1 - f) + S[:, 2:4] * f
        for side in (-1, 1):
            q = np.round(P + n * side * .45 * gap).astype(int)
            ok = (q[:, 0] >= 0) & (q[:, 1] >= 0) & (q[:, 0] < W) & (q[:, 1] < H)
            for i, c in zip(np.nonzero(ok)[0].tolist(), cells[q[ok, 1], q[ok, 0]].tolist()):
                if c:                                     # 0 = ink
                    touch.setdefault(c, set()).add(i)
    ln = np.hypot(S[:, 2] - S[:, 0], S[:, 3] - S[:, 1])
    room = {c: area[c] / (gap * max(ln[i] for i in t) + 2 * gap) for c, t in touch.items()}       # against the space between two strokes
    two = [c for c, t in touch.items() if len(t) >= 2]
    good = [c for c, t in touch.items() if room[c] < (1.7 if len(t) >= 2 else 1.1)]
    if len(two) < 3 or sum(room[c] < 1.7 for c in two) < .5 * len(two):       # the space between the strokes is open: no hatch
        return None
    ok = np.zeros(len(area), bool)
    ok[good] = True
    m = ok[cells].astype(np.uint8)
    for a in S:
        cv2.line(m, tuple(np.round(a[:2]).astype(int).tolist()), tuple(np.round(a[2:4]).astype(int).tolist()), 1, 1)
    m = cv2.morphologyEx(m, cv2.MORPH_CLOSE, np.ones((3, 3), np.uint8))
    k = int(2.6 * gap) | 1                                # a line that crosses the wall leaves a slit in the pattern
    m = cv2.morphologyEx(m, cv2.MORPH_CLOSE, np.ones((1, k), np.uint8)) | cv2.morphologyEx(m, cv2.MORPH_CLOSE, np.ones((k, 1), np.uint8))
    near = cv2.dilate(m, np.ones((5, 5), np.uint8)) > 0
    m = (m > 0) | near & ink                              # grows into the lines around it, not beyond
    m = cv2.morphologyEx(m.astype(np.uint8), cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
    return m > 0


def _between(L, s, y, half, gap, ang):
    """area between neighbouring strokes: quadrilaterals from one stroke to the next, joined"""
    q, j = cKDTree(np.stack([s, y], 1)).query(np.stack([s, y], 1), k=min(9, len(s)))
    quads, used, pair = [], np.zeros(len(s), bool), []
    for i in range(len(s)):
        for m in j[i][1:].tolist():
            if m >= len(s) or y[m] <= y[i] or abs(y[m] - y[i] - gap) > .08 * gap:
                continue
            if min(s[i] + half[i], s[m] + half[m]) - max(s[i] - half[i], s[m] - half[m]) <= 0:
                continue
            a, b = L[i, :4], L[m, :4]
            if (a[2] - a[0]) * (b[2] - b[0]) + (a[3] - a[1]) * (b[3] - b[1]) < 0:
                b = b[[2, 3, 0, 1]]
            quads.append(shapely.Polygon([a[:2], a[2:], b[2:], b[:2]]))
            pair.append((i, m))
    if pair:                                              # at least four strokes in a row: two lines side by side are a door leaf or a board
        a, b = np.array(pair).T
        row = connected_components(coo_matrix((np.ones(len(a)), (a, b)), (len(s), len(s))), directed=False)[1]
        size = np.bincount(row)
        ok = size >= 4
        if ok.any():                                      # two or three beside a longer row, or between the same two faces: the skin of a wall in front of a column, a short pier
            G = shapely.linestrings(L[:, :4].reshape(-1, 2, 2))
            near = shapely.distance(G, shapely.multilinestrings(G[ok[row]])) < 1.6 * gap
            more = (size >= 2) & (np.bincount(row, near & ~ok[row], len(size)) > 0)
            more[_piers(L, gap, a, b, row, size, ok)] = True
            ok |= more
        quads = [p for p, i in zip(quads, a.tolist()) if ok[row[i]]]
        used[a[ok[row[a]]]] = used[b[ok[row[b]]]] = True
        quads += _corners(L, gap, ang, a, b, row, ok)
    quads = [p if p.is_valid else p.buffer(0) for p in quads]
    if len(quads) < 3:
        return [], used & False
    U = shapely.union_all(quads).buffer(gap * .02, join_style="mitre").buffer(-gap * .02, join_style="mitre").simplify(gap * .02)      # rounded ends of the strokes leave no steps
    return shapes.parts(U), used


def _piers(L, gap, a, b, row, size, ok):
    """rows of two or three strokes that end on the same two faces as longer rows not far off along the wall"""
    ends = lambda i: np.concatenate([L[i, :2], L[i, 2:4]])
    flip = ((L[a, 2:4] - L[a, :2]) * (L[b, 2:4] - L[b, :2])).sum(1) < 0
    E = np.where(flip[:, None], L[b, 2:4], L[b, :2]) - L[a, :2]
    E = E[ok[row[a]]]
    v = np.bincount(np.round(np.degrees(np.arctan2(E[:, 1], E[:, 0]))).astype(int) % 180, np.hypot(E[:, 0], E[:, 1]), 180)
    v = v + np.roll(v, 1) + np.roll(v, -1)
    dirs = [i for i in np.argsort(-v)[:12].tolist() if v[i] > .04 * v.sum()]
    W, out = ends(np.nonzero(ok[row])[0]), []
    for r in np.nonzero((size >= 2) & (size < 4))[0].tolist():
        P = ends(np.nonzero(row == r)[0])
        c = P.mean(0)
        for t in dirs:
            A = np.radians(np.degrees(np.arctan2(E[:, 1], E[:, 0])) % 180)
            A = A[np.abs((A - np.radians(t) + np.pi / 2) % np.pi - np.pi / 2) < .02]
            if not len(A):
                continue
            t = float(np.median(A))
            d, e = np.array([np.cos(t), np.sin(t)]), np.array([-np.sin(t), np.cos(t)])
            x, (lo, hi) = (P - c) @ e, (float(((P - c) @ e).min()), float(((P - c) @ e).max()))
            q = W[np.abs((W - c) @ d) < 45 * gap]
            q = (q - c) @ e
            if hi - lo > .8 * gap and (np.abs(q - lo) < .05 * gap).sum() >= 3 and (np.abs(q - hi) < .05 * gap).sum() >= 3:
                out.append(r)
                break
    return np.array(out, int)


def _corners(L, gap, ang, a, b, row, ok):
    """strokes leave out the corners of a wall: beyond the last one, and between two of which one ends at the side and the next at the end of the wall.
    Such a corner is a triangle less than about one distance high, with one side along the wall and one across"""
    out = []
    t = np.radians(ang)
    nv = np.array([-np.sin(t), np.cos(t)])
    flip = ((L[a, 2:4] - L[a, :2]) * (L[b, 2:4] - L[b, :2])).sum(1) < 0
    p, q = L[b, :2].copy(), L[b, 2:4].copy()
    p[flip], q[flip] = L[b[flip], 2:4], L[b[flip], :2]
    P, Q = np.concatenate([L[a, :2], L[a, 2:4]]), np.concatenate([p, q])     # from the end of one stroke to that of the next: along the faces of the wall
    E = Q - P
    face = np.degrees(np.arctan2(E[:, 1], E[:, 0])) % 180
    far = np.hypot(E[:, 0], E[:, 1])
    who = np.concatenate([row[a], row[a]])
    mid = np.concatenate([(L[a, :2] + L[a, 2:4]) / 2] * 2)
    up, down = np.zeros(len(L), bool), np.zeros(len(L), bool)
    up[a] = down[b] = True
    at = lambda c: tuple(np.round(c, 2).tolist())
    for r in np.nonzero(ok)[0].tolist():
        k = np.nonzero(who == r)[0]
        v = np.bincount(np.round(face[k]).astype(int) % 180, far[k], 180)
        t = np.radians(float(np.median(face[k][np.abs((face[k] - np.argmax(v) + 90) % 180 - 90) < 2])))
        d = np.array([np.cos(t), np.sin(t)])
        e = np.array([-d[1], d[0]])
        along, across = np.abs(E[k] @ e) < .06 * far[k] + .02, np.abs(E[k] @ d) < .06 * far[k] + .02
        side = {}                                         # end of a stroke -> which face of the wall goes on there
        for m, x, z in zip(k.tolist(), along.tolist(), across.tolist()):
            if x != z:
                side[at(P[m])] = side[at(Q[m])] = x
        for m, x, z in zip(k.tolist(), along.tolist(), across.tolist()):
            if x or z or not .1 * gap < far[m] < 1.9 * gap:
                continue
            f = side.get(at(P[m]))
            f = (not side[at(Q[m])] if at(Q[m]) in side else None) if f is None else f
            C = [P[m] + d * (E[m] @ d), P[m] + e * (E[m] @ e)]              # first along the wall, or first across
            o = [np.sign(E[m][0] * (c - P[m])[1] - E[m][1] * (c - P[m])[0]) != np.sign(E[m][0] * (mid[m] - P[m])[1] - E[m][1] * (mid[m] - P[m])[0]) for c in C]
            c = next((c for c, w in zip(C, o) if w), None) if f is None else C[0 if f else 1] if o[0 if f else 1] else None
            if c is not None:
                out.append(shapely.Polygon([P[m], Q[m], c]))
        for i in np.nonzero(row == r)[0].tolist():
            if up[i] and down[i]:
                continue
            A, B = L[i, :2], L[i, 2:4]
            c = A + d * ((B - A) @ d)                     # the two corners of the box whose diagonal the stroke is
            for C in (c, A + B - c):
                h = float((C - A) @ nv)
                if .02 * gap < abs(h) < 1.1 * gap and not (up[i] if h > 0 else down[i]):
                    out.append(shapely.Polygon([A, B, C]))
    return out
