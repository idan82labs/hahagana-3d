"""Pictures of drawings (scans, exported PNG and JPG, pages that are one photograph) -> drawing/1.

straighten - clean - tell paper, coloured floors and ink apart - take texts out and read them - solid areas become fills -
thin ink is traced to lines and arcs - hatches become fills like in vector files. Works in pixels, y down, until the end."""
import math

import cv2
import numpy as np
import shapely

import hatch
import ocr
import shapes
import trace
from drawing import Drawing

WORK = 9000                                               # longest side in pixels that is worth the time


def grey(im):
    """0 black .. 1 white; coloured lines count as dark"""
    if im.ndim == 2:
        return im.astype(np.float32) / 255
    b, g, r = cv2.split(im[:, :, :3])
    return cv2.addWeighted(cv2.min(cv2.min(b, g), r), .5, cv2.cvtColor(im[:, :, :3], cv2.COLOR_BGR2GRAY), .5, 0).astype(np.float32) / 255


def plain(im):
    """a picture without colours as one channel"""
    if im.ndim == 3:
        s = im[::7, ::7, :3].astype(np.int16)
        if (np.ptp(s, axis=2) > 14).mean() < 2e-4:
            return cv2.cvtColor(im[:, :, :3], cv2.COLOR_BGR2GRAY)
    return im


def skew(g, most=7.0):
    """angle (degrees) by which the lines of the picture are turned against the edges of the paper, and how sure"""
    k = max(1.0, max(g.shape) / 2600)
    s = cv2.resize(g, None, fx=1 / k, fy=1 / k, interpolation=cv2.INTER_AREA) if k > 1 else g
    s = np.clip(s / max(float(np.quantile(s, .9)), .2), 0, 1)
    q = cv2.createLineSegmentDetector(0).detect((s * 255).astype(np.uint8))[0]
    if q is None or len(q) < 10:
        return 0.0, 0.0
    q = q.reshape(-1, 4)
    d = q[:, 2:] - q[:, :2]
    ln = np.hypot(d[:, 0], d[:, 1])
    a = (np.degrees(np.arctan2(d[:, 1], d[:, 0])) + 45) % 90 - 45
    m = (np.abs(a) < most) & (ln > .012 * max(s.shape))
    if m.sum() < 6:
        return 0.0, 0.0
    a, w = a[m], ln[m] ** 1.5
    b = np.arange(-most, most + .01, .05)
    h = np.histogram(a, b, weights=w)[0]
    h = np.convolve(h, np.ones(5), "same")
    c = b[int(np.argmax(h))] + .025
    n = np.abs(a - c) < .2
    c = float((a[n] * w[n]).sum() / w[n].sum())
    n = np.abs(a - c) < .15
    return float((a[n] * w[n]).sum() / w[n].sum()), float(w[n].sum() / w.sum())


def turned(im, deg):
    """picture turned by deg (its paper grows, nothing is cut off) and the matrix old pixel -> new pixel"""
    h, w = im.shape[:2]
    M = cv2.getRotationMatrix2D(((w - 1) / 2, (h - 1) / 2), deg, 1)
    c, s = abs(M[0, 0]), abs(M[0, 1])
    W, H = math.ceil(h * s + w * c), math.ceil(h * c + w * s)
    M[0, 2] += (W - w) / 2
    M[1, 2] += (H - h) / 2
    edge = [int(v) for v in np.median(im.reshape(-1, im.shape[2] if im.ndim == 3 else 1)[::997], 0)]
    return cv2.warpAffine(im, M, (W, H), flags=cv2.INTER_CUBIC, borderValue=edge if len(edge) > 1 else edge[0]), M


def _shrink(a, k, how):
    """every k x k block becomes one value"""
    h, w = a.shape[0] // k * k, a.shape[1] // k * k
    return how(a[:h, :w].reshape(h // k, k, w // k, k), (1, 3)) if k > 1 else a


def background(g, wide):
    """brightness of the paper or floor behind the ink: what is left when everything thinner than `wide` pixels is filled up"""
    k = max(1, int(wide // 14))
    s = _shrink(cv2.blur(g, (3, 3)), k, lambda a, ax: a.max(ax))
    n = max(3, int(wide / k) | 1)
    e = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (n, n))
    b = cv2.morphologyEx(s, cv2.MORPH_CLOSE, e, borderType=cv2.BORDER_REPLICATE)
    b = cv2.resize(b, (s.shape[1] * k, s.shape[0] * k), interpolation=cv2.INTER_LINEAR) if k > 1 else b
    out = np.ones_like(g)
    out[:b.shape[0], :b.shape[1]] = b
    if b.shape[0] < g.shape[0]:
        out[b.shape[0]:] = out[b.shape[0] - 1]
    if b.shape[1] < g.shape[1]:
        out[:, b.shape[1]:] = out[:, b.shape[1] - 1:b.shape[1]]
    return np.maximum(out, .05)


def floors_of(im, g, wide):
    """colours that fill wide areas (paper, coloured floors): [(b, g, r)]"""
    k = max(1, round(max(g.shape) / 1600))
    s = im[k // 2::k, k // 2::k]
    s = s[:, :, None].repeat(3, 2) if s.ndim == 2 else s[:, :, :3]
    r = max(2, round(wide / k / 2.2))
    q = (s >> 3).astype(np.int32)
    code = q[:, :, 0] * 1024 + q[:, :, 1] * 32 + q[:, :, 2]
    v, n = np.unique(code, return_counts=True)
    out = []
    for c in v[np.argsort(-n)][:40].tolist():
        if n[v == c][0] < .004 * code.size:
            continue
        m = (code == c)
        col = np.median(s[m], 0)
        if any(np.abs(col - o).max() < 7 for o in out):
            continue
        near = cv2.inRange(s, np.clip(col - 8, 0, 255), np.clip(col + 8, 0, 255)) & 1
        near = cv2.morphologyEx(near, cv2.MORPH_CLOSE, np.ones((3, 3), np.uint8))
        d = cv2.distanceTransform(near, cv2.DIST_L2, 3)
        if (d > r).sum() > .02 * near.sum():
            out.append(col)
    return out


def ink_of(im, g, wide, cols=()):
    """-> ink mask, contrast 0..1. `cols`: colours of floors"""
    b = background(g, wide)
    c = np.clip((b - g) / b, 0, 1)
    noise = float(np.median(np.abs(c - np.median(c)))) * 1.5
    lo, hi = max(.13, 5 * noise), max(.27, 8 * noise)
    # half as dark as the darkest pixel nearby: two lines a pixel apart stay two
    near = cv2.dilate(cv2.GaussianBlur(c, (0, 0), .6), np.ones((5, 5), np.uint8))
    weak, strong = (c > np.maximum(lo, .5 * near)).astype(np.uint8), c > hi
    n, lab, st, _ = cv2.connectedComponentsWithStats(weak, connectivity=8)
    long = np.maximum(st[:, cv2.CC_STAT_WIDTH], st[:, cv2.CC_STAT_HEIGHT])
    ok = (long > .02 * max(g.shape)) & (st[:, cv2.CC_STAT_AREA] < 8 * long)       # a pale line is known by its length, everything else by a dark spot
    ok[np.unique(lab[strong])] = True
    ok[0] = False
    ink = ok[lab]
    if im.ndim == 3:                                      # not where the colour is that of a floor
        for col in cols:
            if col.min() < 236:
                same = cv2.inRange(im[:, :, :3], np.clip(col - 13, 0, 255), np.clip(col + 13, 0, 255))
                ink &= cv2.morphologyEx(same, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8)) == 0
    return ink, c


def floors(im, cols, w, axes, texts=()):
    """areas painted in one light colour: rooms, tenants -> [(polygon, colour r g b 0..1)]. Lines, letters and furniture on them are filled up"""
    h, W = im.shape[:2]
    out = []
    size = max(h, W)
    s = cv2.resize(im, (W // 2, h // 2), interpolation=cv2.INTER_NEAREST)
    k = max(3, round(w) + 2) | 1
    b = max(4, size // 300)
    edge = np.concatenate([s[:b].reshape(-1, 3), s[-b:].reshape(-1, 3), s[:, :b].reshape(-1, 3), s[:, -b:].reshape(-1, 3)])
    paper = np.median(edge, 0)
    for col in cols:
        if np.abs(col - paper).max() < 7 or col.max() < 110:              # paper, or as dark as a wall
            continue
        m = cv2.inRange(s, np.clip(col - 7, 0, 255), np.clip(col + 7, 0, 255))
        for t in texts:                                   # what is written on the floor does not cut it
            x0, y0, x1, y1 = (int(v / 2) for v in t["box"])
            x0, y0, x1, y1 = max(0, x0 - 2), max(0, y0 - 2), x1 + 3, y1 + 3
            q = m[max(0, y0 - 3):y1 + 3, max(0, x0 - 3):x1 + 3]
            if q.size and (q > 0).sum() - (m[y0:y1, x0:x1] > 0).sum() > .6 * (q.size - (y1 - y0) * (x1 - x0)):
                m[y0:y1, x0:x1] = 255
        m = cv2.morphologyEx(m, cv2.MORPH_CLOSE, np.ones((k, k), np.uint8))
        m = cv2.morphologyEx(m, cv2.MORPH_OPEN, np.ones((k + 2, k + 2), np.uint8))
        n, lab, st, _ = cv2.connectedComponentsWithStats(m, connectivity=4)
        ok = st[:, cv2.CC_STAT_AREA] > (.011 * size) ** 2
        ok[0] = False
        for p in outline(ok[lab], axes, 1.6):
            p = shapely.Polygon(p.exterior, [r for r in p.interiors if shapely.Polygon(r).area > .02 * p.area])
            out.append((shapely.transform(p, lambda a: a * 2 + .5), tuple(round(float(v) / 255, 3) for v in col[::-1])))
    return out


def pen(ink):
    """usual width of the thin lines in pixels"""
    d = cv2.distanceTransform(ink.astype(np.uint8), cv2.DIST_L2, 5)
    k = (d > 0) & (d >= cv2.dilate(d, np.ones((3, 3), np.uint8)) - 1e-6)
    w = 2 * d[k] - 1
    if len(w) < 50:
        return 2.0
    h = np.bincount(np.clip(np.round(w).astype(int), 0, 60), minlength=61).astype(float)
    h[0] = 0
    h = np.convolve(h, [.5, 1, .5], "same")
    return float(max(1.0, np.argmax(h[:16])))


def solids(ink, w, least=None):
    """areas that are clearly thicker than a pen line"""
    r = max(1, math.ceil(.55 * w + .8))
    e = np.ones((2 * r + 1, 2 * r + 1), np.uint8)
    core = cv2.erode(ink.astype(np.uint8), e, borderValue=0)
    s = cv2.dilate(core, np.ones((2 * r + 3, 2 * r + 3), np.uint8)) & ink.astype(np.uint8)
    s = cv2.morphologyEx(s, cv2.MORPH_OPEN, np.ones((2 * r, 2 * r), np.uint8))
    n, lab, st, _ = cv2.connectedComponentsWithStats(s, connectivity=4)
    least = least or (3.2 * w) ** 2 + 20
    ok = st[:, cv2.CC_STAT_AREA] >= least
    ok[0] = False
    return ok[lab]


def outline(mask, axes, eps=1.1):
    """areas of a mask -> polygons with straight edges, corners where the edges meet"""
    m = cv2.copyMakeBorder(mask.astype(np.uint8), 1, 1, 1, 1, cv2.BORDER_CONSTANT)
    big = cv2.resize(m, None, fx=2, fy=2, interpolation=cv2.INTER_NEAREST)       # contours run through pixel middles: at twice the size they are half a small pixel off, not half a big one
    C, H = cv2.findContours(big, cv2.RETR_CCOMP, cv2.CHAIN_APPROX_NONE)
    out = []
    if H is None:
        return out
    H = H[0]
    for i, c in enumerate(C):
        if H[i][3] >= 0:
            continue
        ring = _edges(c[:, 0, :], axes, eps, 1)
        if ring is None:
            continue
        holes = []
        j = H[i][2]
        while j >= 0:
            q = _edges(C[j][:, 0, :], axes, eps, -1)
            if q is not None:
                holes.append(q)
            j = H[j][0]
        p = shapely.Polygon(ring, holes)
        if not p.is_valid:
            p = p.buffer(0)
        out += [q for q in shapes.parts(p) if q.area > 6]
    return out


def _edges(c, axes, eps, side):
    """one contour (at twice the size) -> corners in pixels: straight pieces fitted to its points, main directions exact"""
    n = len(c)
    if n < 8:
        return None
    P = c.astype(float)
    a = cv2.approxPolyDP(c.reshape(-1, 1, 2), 2 * eps, True)[:, 0, :]
    if len(a) < 3:
        return None
    # places of the corners on the contour
    where = []
    k = 0
    pos = {}
    for t, q in enumerate(map(tuple, c.tolist())):
        pos.setdefault(q, []).append(t)
    for q in map(tuple, a.tolist()):
        w = [t for t in pos.get(q, [0])]
        t = min(w, key=lambda t: (t - k) % n)
        where.append(t)
        k = t
    E = []
    m = len(where)
    for i in range(m):
        s, e = where[i], where[(i + 1) % m]
        ln = (e - s) % n
        if ln < 1:
            continue
        idx = np.arange(s, s + ln + 1) % n
        cut = min(3, ln // 5)
        q = P[idx[cut:len(idx) - cut]]
        if len(q) < 2:
            q = P[idx]
        mid = q.mean(0)
        d = q - mid
        t = .5 * math.atan2(2 * (d[:, 0] * d[:, 1]).sum(), (d[:, 0] ** 2).sum() - (d[:, 1] ** 2).sum())
        chord = P[e] - P[s]
        size = math.hypot(*chord)
        deg = math.degrees(t) % 180
        for ax, _ in axes:
            if abs((deg - ax + 90) % 180 - 90) < max(.6, min(14, math.degrees(math.atan2(2.2, size / 2)))):
                t = math.radians(ax)
                break
        u = np.array([math.cos(t), math.sin(t)])
        if u @ chord < 0:
            u = -u
        # contour points are the middles of the outermost small pixels: the edge lies half of one further out
        nrm = np.array([u[1], -u[0]])
        E.append([mid, u, size, nrm])
    # short steps between two edges that go on in the same direction belong to noise
    if len(E) < 3:
        return None
    area = float((P[:, 0] * np.roll(P[:, 1], -1) - np.roll(P[:, 0], -1) * P[:, 1]).sum())
    out = 1 if area > 0 else -1
    for q in E:                                           # half a small pixel outwards (of the ink: holes the other way)
        q[0] = q[0] + q[3] * out * .5 * side
    R = []
    m = len(E)
    for i in range(m):
        p, u, _, _ = E[i]
        q, v, _, _ = E[(i + 1) % m]
        cr = u[0] * v[1] - u[1] * v[0]
        corner = P[where[(i + 1) % m]]
        if abs(cr) > .2:
            t = ((q - p)[0] * v[1] - (q - p)[1] * v[0]) / cr
            x = p + u * t
            if math.hypot(*(x - corner)) < 8:
                R.append(x)
                continue
        for z, d in ((p, u), (q, v)):                     # nearly parallel: a small step
            R.append(z + d * ((corner - z) @ d))
    R = np.array(R)
    return ((R + .5) / 2 - 1 - .5 + .0).tolist() if len(R) >= 3 else None


def vectorise(im, opt, px=1.0, wide=None):
    """picture -> {"lines": [x0 y0 x1 y1 width dash gap], "arcs": […], "fills": [(polygon, grey or colour, hatch or None)], "texts": […], "pen": width}
    in pixels, y down. px: how much the picture was enlarged"""
    g = grey(im)
    wide = wide or max(24.0, .016 * max(g.shape))
    cols = floors_of(im, g, wide) if im.ndim == 3 else []
    ink, _ = ink_of(im, g, wide, cols)
    w = pen(ink)
    R = ocr.rows(ink, w)
    whole = ink
    ink = ink & ~R.mask([r for r in R.rows if r.sure])    # writing for certain; the rest is traced and looked at later
    n, lab, st, _ = cv2.connectedComponentsWithStats(ink.astype(np.uint8), connectivity=8)
    speck = st[:, cv2.CC_STAT_AREA] < max(4, 1.2 * w * w)
    ink &= ~speck[lab]
    sol = solids(ink, w)
    thin = ink & ~cv2.dilate(sol.astype(np.uint8), np.ones((3, 3), np.uint8)).astype(bool)
    d = cv2.distanceTransform(ink.astype(np.uint8), cv2.DIST_L2, 5)
    L, M, W, A = trace.trace(thin, d, tol=max(.8, .3 * w, .75 * px), rmax=.12 * max(g.shape), small=2.2 * w)
    G, arcs, axes, areas = np.zeros((0, 2)), [], [], []
    if len(L):
        L = trace.fine(L, M)
        L, M, W, G = trace.join(L, M, W, gap=4 + 1.5 * w, ink=ink)
        axes = trace.main_axes(L)
        keep, areas = hatch.in_picture(L, W, ink, axes, .025 * max(g.shape))
        L, W, G = L[keep], W[keep], G[keep]
        A, keep = trace.swings(A, L, W, 5 + 1.5 * w, max(1.3, .45 * w, .95 * px), .12 * max(g.shape))
        L, W, G = L[keep], W[keep], G[keep]
        arcs, keep = trace.join_arcs(A, L, W, tol=max(1.3, .45 * w, .9 * px))
        L, W, G = L[keep], W[keep], G[keep]
        L, W, G = trace.dashes(L, W, G, 9 + 4 * w)
    texts, L, W, G, arcs, sol = letters(g, whole, w, R, L, W, G, arcs, sol, opt)
    L = trace.straighten(L, axes)
    P = outline(sol, axes)
    L = trace.corners(L, 2.5 + 1.2 * w)
    L = to_solids(L, P, 3.5 + 1.5 * w)
    k = ~along(L, sol, 1.5 + w)
    L, W, G = L[k], W[k], G[k]
    ln = np.hypot(L[:, 2] - L[:, 0], L[:, 3] - L[:, 1]) if len(L) else np.zeros(0)
    ok = ln > max(3.0, 1.2 * w)
    L, W, G, ln = L[ok], W[ok], G[ok], ln[ok]
    broken = (G[:, 0] >= 3) & (G[:, 0] > ln / (90 * w)) if len(L) else np.zeros(0, bool)
    m = np.maximum(G[:, 0], 1)
    dash = np.stack([np.where(broken, (ln - G[:, 1]) / (m + 1), 0), np.where(broken, G[:, 1] / m, 0)], 1) if len(L) else np.zeros((0, 2))
    fills = [(p, c, None) for p, c in floors(im, cols, w, axes, texts)] if cols else []
    fills += [(p, v, None) for p, v in zip(P, shades(g / background(g, wide), sol, P))]
    for m, ang, gap in areas:
        fills += [(p, 0.0, (ang, gap)) for p in outline(m, axes)]
    return {"lines": np.column_stack([L, W, dash]) if len(L) else np.zeros((0, 7)), "arcs": arcs, "fills": fills, "texts": texts, "pen": w, "axes": axes, "ink": ink}


def letters(g, ink, w, R, L, W, G, arcs, sol, opt):
    """reads the texts; what they are made of leaves the lines, arcs and solid areas"""
    hs = [r.h for r in R.rows if r.sure]
    usual = float(np.median(hs)) if hs else 12 * w
    rest = _without(ink, sol, L, W, arcs, 3.5 * usual)    # words that a line runs through or touches
    boxes = np.array([r.box for r in R.rows], float).reshape(-1, 4)

    def others(m):
        S = ocr.rows(m, w)
        S.rows = [r for r in S.rows if len(r.ids) > 1 and .45 * usual < r.h < 3 * usual and not (len(boxes) and (np.abs(boxes - r.box).max(1) < 2 + .12 * r.h).any())]
        return S
    dark = _darker(g, ink, L, W, w, 2.2 * usual)
    sets = [R] + ([others(dark)] if dark is not None else []) + [others(rest)]
    circles = [a[:3] for a in arcs if a[4] - a[3] >= 200]
    T = ocr.read(g, sets, circles, rest) if opt.get("ocr", True) else []
    old = R.mask([r for S, r, _ in T if S is R and not r.sure])
    for S in sets[1:]:
        more = [r for q, r, _ in T if q is S]
        if more:
            old |= cv2.dilate(S.mask(more).astype(np.uint8), np.ones((3, 3), np.uint8)) > 0 if S.lab is not sets[-1].lab else S.mask(more)
    if old.any() and len(L):
        fat = cv2.dilate(old.astype(np.uint8), np.ones((3, 3), np.uint8)) > 0
        f = np.linspace(.06, .94, 9)[None, :, None]
        X = np.round(L[:, None, :2] * (1 - f) + L[:, None, 2:4] * f).astype(int)
        on = fat[np.clip(X[:, :, 1], 0, ink.shape[0] - 1), np.clip(X[:, :, 0], 0, ink.shape[1] - 1)].mean(1)
        k = (on < .6) | (np.hypot(L[:, 2] - L[:, 0], L[:, 3] - L[:, 1]) > 3.5 * usual)       # no letter has a stroke like that
        L, W, G = L[k], W[k], G[k]
        keep = []
        for a in arcs:
            t = np.radians(np.linspace(a[3], a[4], 9))
            q = np.round(np.stack([a[0] + a[2] * np.cos(t), a[1] + a[2] * np.sin(t)], 1)).astype(int)
            if fat[np.clip(q[:, 1], 0, ink.shape[0] - 1), np.clip(q[:, 0], 0, ink.shape[1] - 1)].mean() < .6:
                keep.append(a)
        arcs = keep
        sol = sol & ~fat
    return [t for *_, t in T if t], L, W, G, arcs, sol


def _darker(g, ink, L, W, w, long):
    """the ink that is darker than thin lines are: names that stand on furniture come free of it. None when the picture
    does not tell the two apart (one bit deep, or everything drawn with one pen)"""
    ln = np.hypot(L[:, 2] - L[:, 0], L[:, 3] - L[:, 1]) if len(L) else np.zeros(0)
    k = np.nonzero((ln > long) & (W < 1.25 * w))[0]
    if len(k) < 10:
        return None
    k = k[::max(1, len(k) // 1500)]
    f = np.linspace(.1, .9, 25)[None, :, None]
    X = np.round(L[k, None, :2] * (1 - f) + L[k, None, 2:4] * f).astype(int)
    core = cv2.erode(g, np.ones((3, 3), np.uint8))[np.clip(X[..., 1], 0, g.shape[0] - 1), np.clip(X[..., 0], 0, g.shape[1] - 1)]
    paper, black = float(np.median(g[::7, ::7])), float(np.quantile(g[ink][::11], .03))
    t = float(np.median(core)) - .07 * (paper - black)
    m = ink & (g < t)
    if not .08 < m.sum() / max(ink.sum(), 1) < .85:
        return None
    n, lab = cv2.connectedComponents(m.astype(np.uint8), connectivity=8)
    keep = np.zeros(n, bool)                              # scraps of the pale lines have no dark core
    keep[np.unique(lab[m & (g < t - .09 * (paper - black))])] = True
    keep[0] = False
    return keep[lab]


def _without(ink, sol, L, W, arcs, long):
    """the ink without solid areas and long lines; strokes that a line cuts are mended"""
    m = cv2.dilate(sol.astype(np.uint8), np.ones((5, 5), np.uint8))
    ln = np.hypot(L[:, 2] - L[:, 0], L[:, 3] - L[:, 1]) if len(L) else np.zeros(0)
    for i in np.nonzero(ln > long)[0].tolist():
        a = np.round(L[i] * 16).astype(int).tolist()
        cv2.line(m, a[:2], a[2:], 1, max(1, round(W[i] + 2)), cv2.LINE_8, 4)
    for a in arcs:
        if a[2] * math.radians(a[4] - a[3]) > long:
            t = np.radians(np.linspace(a[3], a[4], 40))
            q = np.round(np.stack([a[0] + a[2] * np.cos(t), a[1] + a[2] * np.sin(t)], 1) * 16).astype(np.int32)
            cv2.polylines(m, [q], False, 1, max(1, round(a[5] + 2)), cv2.LINE_8, 4)
    m = m > 0
    rest = ink & ~m
    k = max(3, round(float(np.median(W)) + 5) | 1) if len(W) else 5
    mend = np.zeros(ink.shape, np.uint8)
    for e in (np.ones((k, 1), np.uint8), np.ones((1, k), np.uint8)):
        mend |= cv2.morphologyEx(rest.astype(np.uint8), cv2.MORPH_CLOSE, e)
    return rest | (mend > 0) & m & ink


def shades(g, sol, P):
    """how dark the solid areas are, 0 black .. 1 white; areas of about the same grey get the same value"""
    if not P:
        return []
    core = cv2.erode(sol.astype(np.uint8), np.ones((3, 3), np.uint8)) > 0
    v, a = [], np.array([p.area for p in P])
    for p in P:
        x0, y0, x1, y1 = (int(q) for q in p.bounds)
        x0, y0 = max(0, x0), max(0, y0)
        q = np.zeros((y1 - y0 + 2, x1 - x0 + 2), np.uint8)
        cv2.fillPoly(q, [np.round(np.asarray(r.coords) - (x0, y0)).astype(np.int32) for r in (p.exterior, *p.interiors)], 1)
        s = g[y0:y0 + q.shape[0], x0:x0 + q.shape[1]]
        q = q[:s.shape[0], :s.shape[1]] > 0
        c = q & core[y0:y0 + s.shape[0], x0:x0 + s.shape[1]]
        v.append(float(s[c].mean()) if c.sum() > 8 else float(s[q].mean()) if q.any() else 0.0)
    v = np.array(v)
    o = np.argsort(v)
    out, i = np.zeros(len(v)), 0
    while i < len(o):                                     # neighbours in brightness, no wider than an eighth
        j = i
        while j + 1 < len(o) and v[o[j + 1]] - v[o[j]] < .05 and v[o[j + 1]] - v[o[i]] < .14:
            j += 1
        k = o[i:j + 1]
        out[k] = round(float(np.average(v[k], weights=a[k])) * 32) / 32
        i = j + 1
    return out.tolist()


def along(L, sol, near):
    """lines that only follow the edge of a solid area: the blurred rim of it"""
    if not len(L) or not sol.any():
        return np.zeros(len(L), bool)
    k = 2 * math.ceil(near) + 1
    e = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (k, k))
    s = sol.astype(np.uint8)
    rim = cv2.dilate(s, e) > cv2.erode(s, e)
    ln = np.hypot(L[:, 2] - L[:, 0], L[:, 3] - L[:, 1])
    f = np.linspace(.02, .98, 25)[None, :, None]
    X = np.round(L[:, None, :2] * (1 - f) + L[:, None, 2:4] * f).astype(int)
    on = rim[np.clip(X[:, :, 1], 0, sol.shape[0] - 1), np.clip(X[:, :, 0], 0, sol.shape[1] - 1)].mean(1)
    return on * ln > np.maximum(.85 * ln, ln - 2 * near)


def to_solids(L, P, reach):
    """ends of thin lines that stop just short of a solid area are drawn up to it"""
    if not len(L) or not P:
        return L
    edges = shapely.boundary(np.array(P, object))
    tree = shapely.STRtree(edges)
    N = L.copy()
    d = L[:, 2:] - L[:, :2]
    ln = np.maximum(np.hypot(d[:, 0], d[:, 1]), 1e-9)
    u = d / ln[:, None]
    for e, s in ((0, -1), (1, 1)):
        E = L[:, 2 * e:2 * e + 2]
        ray = shapely.linestrings(np.stack([E - u * s * 1.0, E + u * s * reach], 1))
        a, b = tree.query(ray, predicate="intersects")
        if not len(a):
            continue
        X = shapely.intersection(ray[a], edges[b])
        dist = shapely.distance(shapely.points(E[a]), X)
        best = {}
        for i, x, q in zip(a.tolist(), X.tolist(), dist.tolist()):
            if i not in best or q < best[i][0]:
                best[i] = (q, x)
        for i, (_, x) in best.items():
            p = shapely.get_coordinates(x)
            p = p[np.argmin(np.hypot(*(p - E[i]).T))]
            N[i, 2 * e:2 * e + 2] = p
    return N


def to_drawing(D, V, k, to, layer="picture"):
    """adds what was found to a drawing: k = sheet units per pixel, to = function (n, 2) pixels -> sheet"""
    lines = V["lines"]
    step = max(.5, .5 * round(V["pen"]))
    if len(lines):
        w = np.maximum(1, np.round(lines[:, 4] / step)) * step
        a, b = to(lines[:, :2]), to(lines[:, 2:4])
        for l, v, (p, q) in zip(np.concatenate([a, b], 1).tolist(), w.tolist(), lines[:, 5:7].tolist()):
            dash = [float(f"{p * k:.1g}"), float(f"{q * k:.1g}")] if q else None
            D.lines.append((*l, D.style(layer, round(v * k, 3), "#000000", None, dash)))
    for cx, cy, r, a0, a1, w in V["arcs"]:
        c, e = to(np.array([[cx, cy], [cx + r, cy]]))
        turn = math.degrees(math.atan2(e[1] - c[1], e[0] - c[0]))
        q = math.hypot(*(e - c))
        s = D.style(layer, round(max(1, round(w / step)) * step * k, 3), "#000000")
        a, b = (turn - a1) % 360, a1 - a0
        D.arcs.append((float(c[0]), float(c[1]), q, a if b < 359.5 else 0.0, a + b if b < 359.5 else 360.0, s))
    for p, v, hat in V["fills"]:
        q = shapely.transform(p, to)
        f = {"rings": shapes.rings_of(q), "style": D.style(layer, 0, None, v if isinstance(v, tuple) else (v, v, v))}
        c = shapes.as_circle(f["rings"][0], 1.6 * k) if len(f["rings"]) == 1 else None
        if c:
            f["circle"] = c
        if hat:
            f["hatch"], f["strokes"] = True, [[round(-hat[0] % 180, 1), hat[1] * k]]
        D.fills.append(f)
    for t in V["texts"]:
        q = to(np.array([[t["box"][0], t["box"][1]], [t["box"][2], t["box"][3]]]))
        x0, y0, x1, y1 = q[:, 0].min(), q[:, 1].min(), q[:, 0].max(), q[:, 1].max()
        D.texts.append({"s": t["s"], "at": (float((x0 + x1) / 2), float((y0 + y1) / 2)), "h": t["h"] * k, "rot": t["rot"], "box": (float(x0), float(y0), float(x1), float(y1)),
                        "conf": t["conf"]})


def is_drawing(im):
    """line work of a plan, not a photograph or a rendering: nearly all straight lines run in one or two pairs of directions"""
    g = grey(im)
    k = max(1.0, max(g.shape) / 1600)
    s = cv2.resize(g, None, fx=1 / k, fy=1 / k, interpolation=cv2.INTER_AREA) if k > 1 else g
    q = cv2.createLineSegmentDetector(0).detect((s * 255).astype(np.uint8))[0]
    if q is None:
        return False
    q = q.reshape(-1, 4)
    d = q[:, 2:] - q[:, :2]
    ln = np.hypot(d[:, 0], d[:, 1])
    m = ln > .012 * max(s.shape)
    if ln[m].sum() < 3 * max(s.shape):
        return False
    h = np.bincount((np.degrees(np.arctan2(d[m, 1], d[m, 0])) % 90 * 2).astype(int) % 180, ln[m], 180)
    h3 = h + np.roll(h, 1) + np.roll(h, -1)
    i = int(np.argmax(h3))
    first = h3[i] / h.sum()
    h[[(i + v) % 180 for v in (-2, -1, 0, 1, 2)]] = 0
    second = (h + np.roll(h, 1) + np.roll(h, -1)).max() / ln[m].sum()
    b = background(s, 24)
    return bool((first > .72 or first + second > .84) and ((b - s) / b > .3).mean() < .25)


def upright(im, opt):
    """quarter turns (counter-clockwise) that put most writing upright"""
    h, w = im.shape[:2]
    a, b = (h // 6, h - h // 6), (w // 6, w - w // 6)
    q = im[a[0]:a[1], b[0]:b[1]]
    g = grey(q)
    ink, _ = ink_of(q, g, max(24.0, .016 * max(h, w)))
    R = ocr.rows(ink, pen(ink))
    R.rows = [r for r in R.rows if r.sure and len(r.ids) >= 3]
    n = [sum(len(r.ids) for r in R.rows if r.turns == t) for t in ([0], [1, 3])]
    if sum(n) < 24:
        return 0
    side = n[1] > 1.6 * n[0]                              # most rows run up or down
    R.rows = sorted((r for r in R.rows if r.turns == ([1, 3] if side else [0])), key=lambda r: -len(r.ids))[:45]
    if not opt.get("ocr", True) or not ocr.available():
        return 3 if side else 0                           # only a guess which side is up: most sheets are filed with their head to the left
    way = ocr.direction(g, R, (1, 3) if side else (0, 2))
    return {None: 0, 0: 0, 1: 3, 2: 2, 3: 1}[way]


def read_picture(im, sheet, opt, unit=1.0):
    """a whole picture -> Drawing in units of `unit` per pixel (1 = pixels), the straightened picture"""
    im = plain(im)
    turn = upright(im, opt)
    im = np.ascontiguousarray(np.rot90(im, turn))
    k = WORK / max(im.shape[:2])
    if k < 1:
        im = cv2.resize(im, None, fx=k, fy=k, interpolation=cv2.INTER_AREA)
        unit /= k
    g = grey(im)
    a, sure = skew(g)
    if abs(a) > .03 and sure > .25:
        im, _ = turned(im, a)
    else:
        a = 0.0
    h, w = im.shape[:2]
    q = im[h // 4:h // 4 * 3, w // 4:w // 4 * 3]          # the middle says how fine the lines are
    small = pen(ink_of(q, grey(q), max(24.0, .016 * max(h, w)))[0])
    up = min(2.0, 6600 / max(h, w))
    if small >= 2.4 or up <= 1.2:
        up = 1.0
    else:                                                 # lines of two pixels are traced better when enlarged
        im = cv2.resize(im, (round(w * up), round(h * up)), interpolation=cv2.INTER_CUBIC)
        unit *= w / im.shape[1]
    h, w = im.shape[:2]
    D = Drawing(sheet, "raster", (w * unit, h * unit))
    V = vectorise(im, opt, up)
    to_drawing(D, V, unit, lambda p: np.stack([(np.asarray(p)[:, 0] + .5) * unit, (h - .5 - np.asarray(p)[:, 1]) * unit], 1))
    D.meta["skew"] = round(a, 3)
    D.meta["ocr"] = bool(opt.get("ocr", True) and ocr.available())
    if not is_drawing(im):
        D.meta["pictures"] = "photo"
    D.meta["turn"] = 90 * turn
    D.meta["pixel"] = round(unit, 6)
    return D, im


def on_page(page, D, opt):
    """pictures that lie on a PDF page and carry (part of) its drawing. `page` is not turned, D = its vectors.
    -> "" nothing there, "photo", "vectors" (they show the drawing already), "whole" (the page is one scan), "mixed" (added to D)
    and the picture of the page with its pixels per point"""
    W, H = page.rect.width, page.rect.height
    info = []
    for i in page.get_image_info(xrefs=True):
        x0, y0, x1, y1 = i["bbox"]
        w, h = min(x1, W) - max(x0, 0), min(y1, H) - max(y0, 0)
        if w > 0 and h > 0:
            info.append((w * h, (max(x0, 0), max(y0, 0), min(x1, W), min(y1, H)), i))
    if not info or shapely.union_all([shapely.box(*b) for _, b, _ in info]).area < .2 * W * H:
        return "", None, 0
    im, z = _paint(page, [i for *_, i in info], max(a for a, *_ in info))
    if not is_drawing(im):
        return "photo", None, 0
    x0, y0 = (min(b[k] for _, b, _ in info) for k in (0, 1))
    x1, y1 = (max(b[k] for _, b, _ in info) for k in (2, 3))
    L = np.array([l[:4] for l in D.lines], float).reshape(-1, 4)
    m = (L[:, [0, 2]].mean(1) > x0) & (L[:, [0, 2]].mean(1) < x1) & (L[:, [1, 3]].mean(1) > H - y1) & (L[:, [1, 3]].mean(1) < H - y0)
    ink = float(np.hypot(L[m, 2] - L[m, 0], L[m, 3] - L[m, 1]).sum()) / math.sqrt((x1 - x0) * (y1 - y0))
    if ink > 30:
        return "vectors", None, 0
    if ink < 1.5 and (x1 - x0) * (y1 - y0) > .75 * W * H and len(D.texts) < 40:
        return "whole", im, z
    up = min(2.0, 6600 / max(im.shape[:2]))
    if up > 1.2:
        im = cv2.resize(im, None, fx=up, fy=up, interpolation=cv2.INTER_CUBIC)
    elif up < .73:
        im = cv2.resize(im, None, fx=up / .73, fy=up / .73, interpolation=cv2.INTER_AREA)
        up /= .73
    else:
        up = 1.0
    z *= up
    V = vectorise(im, opt, max(1.0, up))
    taken = [t["box"] for t in D.texts]                   # what is written on the page as text need not be read
    n, over = len(D.texts), D.fills
    D.fills = []
    to_drawing(D, V, 1 / z, lambda p: np.stack([(np.asarray(p)[:, 0] + .5) / z, H - (np.asarray(p)[:, 1] + .5) / z], 1))
    D.texts[n:] = [t for t in D.texts[n:] if not any(min(t["box"][2], b[2]) > max(t["box"][0], b[0]) and min(t["box"][3], b[3]) > max(t["box"][1], b[1]) for b in taken)]
    D.fills += over                                       # what the page draws lies over its pictures
    D.source = "mixed"
    D.meta["pixel"] = round(1 / z, 6)
    D.meta["ocr"] = bool(opt.get("ocr", True) and ocr.available())
    return "mixed", im, z


def _paint(page, info, largest):
    """the pictures of a page in their places on white, at the resolution of the finest big one -> picture, pixels per point"""
    import pymupdf
    doc = page.parent
    W, H = page.rect.width, page.rect.height
    size = lambda i: (i["bbox"][2] - i["bbox"][0]) * (i["bbox"][3] - i["bbox"][1])
    fine = lambda i: i["width"] / max(math.hypot(i["transform"][0], i["transform"][1]), 1e-9)
    z = max(fine(i) for i in info if size(i) > .1 * largest)
    z = min(max(z, 1.0), WORK / max(W, H))
    w, h = max(1, round(W * z)), max(1, round(H * z))
    im = np.full((h, w, 3), 255, np.uint8)
    for i in info:
        p = pymupdf.Pixmap(doc, i["xref"]) if i["xref"] else None
        if p is None:                                     # written into the page itself: MuPDF paints it
            continue
        if p.colorspace is None:                          # a stencil: black where it is set
            a = np.frombuffer(p.samples, np.uint8).reshape(p.h, p.w, p.n)[:, :, :1]
            a = 255 - a.repeat(3, 2)
        else:
            if p.colorspace.n != 3 or p.alpha:
                p = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.Pixmap(p, 0) if p.alpha else p)
            a = np.frombuffer(p.samples, np.uint8).reshape(p.h, p.w, p.n)[:, :, 2::-1]
        al = None
        k, v = doc.xref_get_key(i["xref"], "SMask")
        if k == "xref":
            m = pymupdf.Pixmap(doc, int(v.split()[0]))
            al = np.frombuffer(m.samples, np.uint8).reshape(m.h, m.w, m.n)[:, :, 0]
            if al.shape != a.shape[:2]:
                al = cv2.resize(al, (a.shape[1], a.shape[0]))
        t = i["transform"]                                # the unit square on the page
        M = np.array([[t[0] / p.w, t[2] / p.h, t[4]], [t[1] / p.w, t[3] / p.h, t[5]]]) * z
        shrink = 1 / max(math.hypot(M[0, 0], M[1, 0]), 1e-9)
        if shrink > 1.5:                                  # a finer picture is made smaller first, so thin lines survive
            q = (max(1, round(p.w / shrink)), max(1, round(p.h / shrink)))
            M[:, 0] *= p.w / q[0]
            M[:, 1] *= p.h / q[1]
            a = cv2.resize(a, q, interpolation=cv2.INTER_AREA)
            al = cv2.resize(al, q, interpolation=cv2.INTER_AREA) if al is not None else None
        M[:, 2] += (M[:, 0] + M[:, 1]) * .5 - .5
        x0, y0, x1, y1 = i["bbox"]
        x0, y0, x1, y1 = max(0, int(x0 * z) - 2), max(0, int(y0 * z) - 2), min(w, int(x1 * z) + 3), min(h, int(y1 * z) + 3)
        if x1 <= x0 or y1 <= y0:
            continue
        M[:, 2] -= (x0, y0)
        n = (x1 - x0, y1 - y0)
        how = cv2.INTER_LINEAR if abs(np.linalg.det(M[:, :2]) - 1) > .02 else cv2.INTER_NEAREST
        c = cv2.warpAffine(np.ascontiguousarray(a), M, n, flags=how, borderMode=cv2.BORDER_REPLICATE).astype(np.float32)
        al = cv2.warpAffine(al if al is not None else np.full(a.shape[:2], 255, np.uint8), M, n, flags=cv2.INTER_LINEAR, borderValue=0).astype(np.float32)[:, :, None] / 255
        im[y0:y1, x0:x1] = np.clip(im[y0:y1, x0:x1] * (1 - al) + c * al + .5, 0, 255).astype(np.uint8)
    return im, z


def read_file(path, opt):
    """PNG, JPG, TIF -> its drawings"""
    import parts
    from PIL import Image
    Image.MAX_IMAGE_PIXELS = None
    q = Image.open(path)
    dpi = q.info.get("dpi", (0, 0))[0]
    im = np.asarray(q.convert("L" if q.mode in ("1", "L", "I;16", "I") else "RGB"))
    im = im[:, :, ::-1].copy() if im.ndim == 3 else im.copy()
    known = dpi and 100 <= float(dpi) <= 1300             # 72 and 96 are only written when nobody knew
    D, im = read_picture(im, path.name, opt, 72 / float(dpi) if known else 1.0)
    D.meta["paper"] = bool(known)
    if known:
        D.meta["page_size"] = [round(v, 2) for v in D.size]
    return pictured(parts.split(D), D, im)


def pictured(out, D, im):
    """gives every part the function that writes its piece of the straightened picture"""
    h, w = im.shape[:2]
    u = D.size[0] / w

    def write(q, f, k):
        x, y = q.origin[0] - D.origin[0], q.origin[1] - D.origin[1]
        W, H = max(1, round(q.size[0] * k)), max(1, round(q.size[1] * k))
        s = 1 / (k * u)                                   # pixels of the picture per pixel of the file
        M = np.array([[s, 0, x / u + .5 * s - .5], [0, s, h - (y + q.size[1]) / u + .5 * s - .5]])
        o = cv2.warpAffine(im, M, (W, H), flags=(cv2.INTER_AREA if s > 1.5 else cv2.INTER_LINEAR) | cv2.WARP_INVERSE_MAP, borderValue=(255, 255, 255))
        cv2.imwrite(f, o)
    for q in out:
        q.picture = lambda f, k, q=q: write(q, f, k)
    return out
