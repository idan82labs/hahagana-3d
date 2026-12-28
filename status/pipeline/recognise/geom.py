"""geom - plane geometry of the recogniser: metres, y up, polygons counter-clockwise."""
import math

import numpy as np
import shapely
from shapely.geometry import LineString, MultiPolygon, Point, Polygon, box
from shapely.geometry.base import BaseGeometry
from shapely.ops import unary_union
from shapely.validation import make_valid

EMPTY = Polygon()
HOUSE = []          # directions of the building on the sheet at work (degrees 0..180): what lies nearly along one of them lies along it


def settle(E, least=8.0):
    """the directions a sheet has, from all its lines, once and for all. Every wing has its own two: without this one wall has 75.001 degrees and
    the pier in it 75.002, and what stands in one line is not found to do so. -> the list (set it again with HOUSE[:] = ...)"""
    HOUSE.clear()
    out = []
    for c, n in directions(E, tol=.3, least=.4)[0] if len(E) else []:
        if n < least or any(abs((c - h + 45) % 90 - 45) < .1 for h in out[::2]):
            continue
        c = round(c, 1) if abs(c - round(c, 1)) < .006 else c      # draughtsmen turn by round numbers
        out += [c % 180, (c + 90) % 180]
    HOUSE[:] = out
    return out


def along(deg, tol=.03):
    """deg (0..180), or the direction of the building it nearly has"""
    for h in HOUSE:
        if abs((deg - h + 90) % 180 - 90) < tol:
            return h
    return deg


def unit(v):
    v = np.asarray(v, float)
    return v / max(1e-12, math.hypot(*v))


left = lambda d: np.array([-d[1], d[0]])


def polys(g, least=0.0):
    """the polygons of any geometry"""
    if g is None or g.is_empty:
        return []
    if g.geom_type == "Polygon":
        return [g] if g.area > least else []
    return [q for h in getattr(g, "geoms", []) for q in polys(h, least)]


def width(p):
    """mean width of a long thin shape, bent or branched"""
    h = p.length / 4
    return h - max(0.0, h * h - p.area) ** .5


def _firm(name):
    """GEOS gives up on some coordinates ("side location conflict"); on a grid of .01 mm it never does. What works without the grid stays as it is"""
    plain, grid = getattr(BaseGeometry, name), getattr(shapely, name)

    def f(self, other, *a, **k):
        try:
            return plain(self, other, *a, **k)
        except shapely.errors.GEOSException:
            return grid(*(g if g.is_valid else MultiPolygon(polys(make_valid(g))) if "Polygon" in g.geom_type else make_valid(g) for g in (self, other)), grid_size=1e-5)
    setattr(BaseGeometry, name, f)


for _n in ("difference", "intersection", "union"):
    _firm(_n)


def multi(gs):
    return MultiPolygon([q for g in gs for q in polys(g)])


def mitre(g, d):
    return g.buffer(d, join_style=2, mitre_limit=4)


def opened(g, d):
    """g without what is thinner than 2 d"""
    return mitre(mitre(g, -d), d)


def closed(g, d):
    """g with gaps up to 2 d filled"""
    return mitre(mitre(g, d), -d)


def rect(a, b, t, more=0.0):
    """rectangle around the centre line a-b, thickness t, longer by `more` at both ends"""
    a, b = np.asarray(a, float), np.asarray(b, float)
    u = unit(b - a)
    v = left(u) * t / 2
    a, b = a - u * more, b + u * more
    return Polygon([a - v, b - v, b + v, a + v])


def oriented(p):
    """(length, width, direction in degrees, centre) of the smallest box around a polygon"""
    r = np.asarray(p.minimum_rotated_rectangle.exterior.coords)[:4]
    a, b = r[1] - r[0], r[2] - r[1]
    if np.hypot(*a) < np.hypot(*b):
        a, b = b, a
    L = float(np.hypot(*a))
    return L, float(np.hypot(*b)), along(math.degrees(math.atan2(a[1], a[0])) % 180, max(.03, min(.3, .06 / max(L, 1e-6)))), r.mean(0)


def even_odd(rings):
    """polygon of several rings by the even-odd rule"""
    P = []
    for r in rings:
        if len(r) >= 3:
            q = Polygon(r)
            q = q if q.is_valid else make_valid(q)
            P += [p for p in polys(q)]
    if not P:
        return EMPTY
    if len(P) == 1:
        return P[0]
    P.sort(key=lambda p: -p.area)
    if len(P) > 60 or not any(P[0].intersects(q) for q in P[1:]):
        big = unary_union([p for p in P if not any(o is not p and o.contains(p) for o in P[:40])]) if len(P) <= 400 else unary_union(P)
        holes = [p for p in P if big.contains(p.representative_point()) and any(o is not p and o.area > p.area and o.contains(p) for o in P[:40])] if len(P) <= 400 else []
        return big.difference(unary_union(holes)) if holes else big
    g = P[0]
    for p in P[1:]:
        g = g.symmetric_difference(p)
    return g if g.is_valid else make_valid(g)


def ring_edges(g):
    """[n, 4] directed edges of all rings, the material on the left"""
    out = []
    for p in polys(g):
        for k, r in enumerate((p.exterior, *p.interiors)):
            c = np.asarray(r.coords)[:, :2]
            if r.is_ccw != (k == 0):
                c = c[::-1]
            out.append(np.hstack([c[:-1], c[1:]]))
    return np.vstack(out) if out else np.zeros((0, 4))


def angle180(E):
    """direction of segments [n, 4] in degrees 0..180"""
    return np.degrees(np.arctan2(E[:, 3] - E[:, 1], E[:, 2] - E[:, 0])) % 180


def length(E):
    return np.hypot(E[:, 2] - E[:, 0], E[:, 3] - E[:, 1])


def directions(E, tol=.3, least=.3, noise=.004):
    """main directions of segments: [(angle, total length)] with the longest first, and for every segment the number of its
    direction (-1: none). `noise` = how far the end of a segment may lie beside the direction (m)"""
    a, L = angle180(E), length(E)
    free = L > 1e-6
    out, who = [], np.full(len(E), -1)
    order = np.argsort(-L)
    for i in order:
        if who[i] >= 0 or L[i] < least:
            continue
        c = a[i]
        for _ in range(3):
            d = (a - c + 90) % 180 - 90
            m = (np.abs(d) < tol) & (who < 0) & (L >= least * .5)
            if not m.any():
                break
            c = (c + float((d[m] * L[m] ** 2).sum() / (L[m] ** 2).sum())) % 180
        c = 0.0 if min(c, 180 - c) < .02 else 90.0 if abs(c - 90) < .02 else along(c)
        d = np.radians((a - c + 90) % 180 - 90)
        m = (who < 0) & free & ((np.abs(np.degrees(d)) < tol) | (np.abs(np.sin(d)) * L < noise) & (np.abs(np.degrees(d)) < 8))
        who[m] = len(out)
        out.append([c, float(L[m].sum())])
    k = sorted(range(len(out)), key=lambda j: -out[j][1])
    back = np.argsort(k) if k else np.array([], int)
    who = np.where(who >= 0, back[np.maximum(who, 0)] if len(k) else -1, -1)
    return [tuple(out[j]) for j in k], who


class Frame:
    """a turned coordinate system: u along the direction, v to its left"""

    def __init__(s, deg):
        s.deg = deg
        r = math.radians(deg)
        s.u = np.array([math.cos(r), math.sin(r)])
        s.n = np.array([-math.sin(r), math.cos(r)])
        if deg == 0: s.u, s.n = np.array([1., 0.]), np.array([0., 1.])
        if deg == 90: s.u, s.n = np.array([0., 1.]), np.array([-1., 0.])

    def to(s, p):
        p = np.asarray(p, float)
        return np.stack([p @ s.u, p @ s.n], -1)

    def back(s, q):
        q = np.asarray(q, float)
        return q[..., :1] * s.u + q[..., 1:] * s.n

    def box(s, u0, u1, v0, v1):
        return Polygon(s.back([(u0, v0), (u1, v0), (u1, v1), (u0, v1)]))

    def local(s, g):
        """bounds of a geometry in this system"""
        c = np.vstack([np.asarray(r.coords)[:, :2] for p in polys(g) for r in (p.exterior,)])
        q = s.to(c)
        return q[:, 0].min(), q[:, 0].max(), q[:, 1].min(), q[:, 1].max()


def join(iv, gap=1e-3):
    """union of intervals [(a, b)], gaps up to `gap` closed"""
    out = []
    for a, b in sorted(iv):
        if out and a <= out[-1][1] + gap:
            out[-1][1] = max(out[-1][1], b)
        else:
            out.append([a, b])
    return out


def group(x, tol):
    """numbers of clusters of sorted-together values: neighbours closer than tol belong together"""
    x = np.asarray(x, float)
    o = np.argsort(x, kind="stable")
    k = np.zeros(len(x), int)
    if len(x):
        k[o[1:]] = np.cumsum(np.diff(x[o]) > tol)
    return k


def ccw(g, nd=3, tol=.002):
    """ring of a polygon: counter-clockwise, no repeated end point, no points on straight lines, a stable first point"""
    g = Polygon(g.exterior).simplify(tol) if hasattr(g, "exterior") else Polygon(g)
    c = list(g.exterior.coords)[:-1]
    if not g.exterior.is_ccw:
        c = c[::-1]
    n, out = len(c), []
    for i in range(n):
        (ax, ay), (bx, by), (cx, cy) = c[i - 1][:2], c[i][:2], c[(i + 1) % n][:2]
        if abs((bx - ax) * (cy - by) - (by - ay) * (cx - bx)) > 1e-3 * max(1e-9, math.hypot(cx - ax, cy - ay)):
            out.append([round(bx, nd), round(by, nd)])
    if len(out) < 3:
        out = [[round(x, nd), round(y, nd)] for x, y, *_ in c]
    if len(out) > 3 and tol < .02 and not Polygon(out).is_valid:   # it touches itself in a point or along a slit: these go
        P = polys(Polygon(out).buffer(0))
        q = max(P, key=lambda p: p.area) if P else EMPTY
        q = Polygon(q.exterior) if tol < .004 and P else closed(opened(q, .004), .03)
        P = polys(q)
        if P and .9 * abs(g.area) < max(P, key=lambda p: p.area).area < 1.1 * abs(g.area):
            return ccw(max(P, key=lambda p: p.area), nd, max(2 * tol, .004))
    k = min(range(len(out)), key=lambda i: (round(out[i][0] + out[i][1], 2), out[i][0]))
    return out[k:] + out[:k]


def width_of(p):
    """mean width of a long thin polygon: from area and perimeter"""
    h = p.length / 4
    q = h * h - p.area
    return h - math.sqrt(q) if q > 0 else math.sqrt(p.area)
