"""Filled paths -> polygons, cutting to clip paths, and what later fills hide."""
import math

import numpy as np
import shapely
from shapely.geometry import LinearRing, MultiPolygon, Polygon, box
from shapely.ops import polygonize, unary_union


def parts(g):
    """polygons of any geometry"""
    if g is None or g.is_empty:
        return []
    if g.geom_type == "Polygon":
        return [g]
    return [q for p in getattr(g, "geoms", ()) for q in parts(p)]


def ring_polygons(rings, even_odd=False):
    """the area painted by a path of several rings (non-zero or even-odd rule) as polygons without overlaps"""
    R = []
    for r in rings:
        r = np.asarray(r, float)
        if len(r) > 1 and np.allclose(r[0], r[-1], atol=1e-9):
            r = r[:-1]
        if len(r) >= 3:
            r = r[np.r_[True, np.abs(np.diff(r, axis=0)).max(1) > 1e-9]]
        if len(r) >= 3:
            R.append(r)
    if not R:
        return []
    if len(R) == 1:
        p = Polygon(R[0])
        if p.is_valid:
            return [p] if p.area > 0 else []
    boxes = np.array([[*r.min(0), *r.max(0)] for r in R])
    out = []
    for g in _touching(boxes):
        if len(g) == 1:
            p = Polygon(R[g[0]])
            if p.is_valid:
                if p.area > 0:
                    out.append(p)
                continue
        elif len(g) > 600:                                # a hatch written as one path
            out += parts(unary_union([q for i in g for q in parts(Polygon(R[i]).buffer(0))]))
            continue
        try:
            net = unary_union([LinearRing(R[i]) for i in g])
        except Exception:
            continue
        keep = []
        for f in polygonize(net):
            q = f.representative_point()
            w = 0
            for i in g:
                b = boxes[i]
                if b[0] <= q.x <= b[2] and b[1] <= q.y <= b[3]:
                    w += _winding(R[i], q.x, q.y)
            if w % 2 if even_odd else w:
                keep.append(f)
        out += parts(unary_union(keep)) if keep else []
    return out


def _winding(r, x, y):
    x0, y0 = r[:, 0] - x, r[:, 1] - y
    x1, y1 = np.roll(x0, -1), np.roll(y0, -1)
    left = x0 * y1 - x1 * y0
    return int(((y0 <= 0) & (y1 > 0) & (left > 0)).sum() - ((y0 > 0) & (y1 <= 0) & (left < 0)).sum())


def _touching(B):
    """groups of boxes that overlap"""
    n = len(B)
    if n == 1:
        return [[0]]
    up = list(range(n))

    def find(i):
        while up[i] != i:
            up[i] = up[up[i]]
            i = up[i]
        return i
    G = shapely.box(B[:, 0], B[:, 1], B[:, 2], B[:, 3])
    a, b = shapely.STRtree(G).query(G, predicate="intersects")
    for i, j in zip(a[a < b].tolist(), b[a < b].tolist()):
        i, j = find(i), find(j)
        if i != j:
            up[max(i, j)] = min(i, j)
    g = {}
    for i in range(n):
        g.setdefault(find(i), []).append(i)
    return list(g.values())


def clip_lines(L, R):
    """lines (n, 4) cut to one box each (n, 4) -> (lines, mask of what is left)"""
    if not len(L):
        return L, np.zeros(0, bool)
    p, d = L[:, :2], L[:, 2:] - L[:, :2]
    t0, t1 = np.zeros(len(L)), np.ones(len(L))
    ok = np.ones(len(L), bool)
    for k in (0, 1):
        for q, s in ((R[:, k] - p[:, k], 1), (R[:, k + 2] - p[:, k], -1)):
            dd = d[:, k]
            with np.errstate(divide="ignore", invalid="ignore"):
                t = q / dd
            into = dd * s > 0
            t0 = np.where(into, np.maximum(t0, t), t0)
            t1 = np.where(dd * s < 0, np.minimum(t1, t), t1)
            ok &= ~((dd == 0) & (q * s > 0))
    ok &= t1 >= t0
    out = np.concatenate([p + d * t0[:, None], p + d * t1[:, None]], 1)
    whole = (t0 <= 0) & (t1 >= 1)
    out[whole] = L[whole]
    return out, ok


def thin_line(p, most):
    """a filled polygon that is only a drawn line: (x0, y0, x1, y1, width) or None"""
    A, P = p.area, p.length
    if P <= 0 or 2 * A / P > most:
        return None
    r = np.asarray(p.exterior.coords)[:-1]
    if p.interiors or len(r) > 8:
        return None
    m = r.mean(0)
    _, _, vt = np.linalg.svd(r - m, full_matrices=False)
    s, t = (r - m) @ vt[0], (r - m) @ vt[1]
    ln, w = np.ptp(s), np.ptp(t)
    if ln <= 0 or w > most * 1.3 or ln < 6 * w or A < .6 * ln * w:
        return None
    k = (t.max() + t.min()) / 2
    a, b = m + vt[0] * s.min() + vt[1] * k, m + vt[0] * s.max() + vt[1] * k
    return float(a[0]), float(a[1]), float(b[0]), float(b[1]), float(max(w, A / ln))


def hide_lines(L, seq, covers, cseq, inset=.05):
    """lines that later opaque polygons cover are cut: L (n, 4), seq (n), polygons, their order -> (lines, index of the source)"""
    n = len(L)
    if not n or not covers:
        return L, np.arange(n)
    C = shapely.buffer(np.array(covers, object), -inset)
    ok = ~shapely.is_empty(C)
    C, cs = C[ok], np.asarray(cseq)[ok]
    if not len(C):
        return L, np.arange(n)
    G = shapely.linestrings(L.reshape(-1, 2, 2))
    tree = shapely.STRtree(C)
    a, b = tree.query(G, predicate="intersects")
    m = cs[b] > np.asarray(seq)[a]
    a, b = a[m], b[m]
    if not len(a):
        return L, np.arange(n)
    out, src = [], []
    hit = {}
    for i, j in zip(a.tolist(), b.tolist()):
        hit.setdefault(i, []).append(j)
    keep = np.ones(n, bool)
    for i, js in hit.items():
        g = G[i]
        for j in js:
            g = shapely.difference(g, C[j])
            if g.is_empty:
                break
        keep[i] = False
        for q in ([g] if g.geom_type == "LineString" else getattr(g, "geoms", ())):
            if not q.is_empty and q.geom_type == "LineString" and q.length > inset:
                c = q.coords
                out.append((*c[0], *c[-1]))
                src.append(i)
    idx = np.nonzero(keep)[0]
    if not out:
        return L[idx], idx
    return np.concatenate([L[idx], np.array(out)]), np.concatenate([idx, np.array(src)])


def rings_of(p):
    """shapely polygon -> rings without repeated end point, outer one CCW, holes CW"""
    p = shapely.geometry.polygon.orient(p, 1)
    return [np.asarray(p.exterior.coords)[:-1].tolist()] + [np.asarray(h.coords)[:-1].tolist() for h in p.interiors]


def as_circle(ring, tol):
    """a ring with many corners that is a circle -> (cx, cy, r) or None"""
    r = np.asarray(ring, float)
    if len(r) < 10:
        return None
    a, b = r.min(0), r.max(0)
    w, h = b - a
    if min(w, h) <= 0 or abs(w - h) > .03 * max(w, h):
        return None
    c, q = (a + b) / 2, (w + h) / 4
    d = np.hypot(*(r - c).T)
    return (float(c[0]), float(c[1]), float(q)) if np.abs(d - q).max() < max(tol, .02 * q) else None


__all__ = ["parts", "ring_polygons", "clip_lines", "thin_line", "hide_lines", "rings_of", "as_circle", "box", "Polygon", "MultiPolygon", "unary_union", "math"]
