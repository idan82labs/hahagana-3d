"""Shared helpers of the plaza generators (build_plaza.py = geometry, build_plaza_assets.py = own street furniture, build_plaza_plants.py = instances).

All positions come from data/site/ground.json + plot.json (survey, already in the building frame B) and data/photogrammetry.json (design as drawn);
`Fit` moves the drawn design onto the surveyed plot.  GROUND_SITE_DIR = other data/site folder, PLAZA_OUT = other status/ folder for the results.
"""
import json, math, os, sys, zlib
from bisect import bisect_right
from pathlib import Path

import numpy as np
from shapely import STRtree, make_valid
from shapely.geometry import LineString, MultiPolygon, Point, Polygon, box
from shapely.ops import unary_union

HERE = Path(__file__).resolve().parent; ROOT = HERE.parents[1]
sys.path[:0] = [str(ROOT / "pipeline/lib"), str(HERE)]
import ground_model as gm                                                      # noqa: E402
from meshkit import Kit, ccw, triangulate                                      # noqa: E402,F401

OUT = Path(os.environ.get("PLAZA_OUT") or ROOT)
M = gm.model(); G = json.loads((gm.SITE / "ground.json").read_text()); PH = json.loads((ROOT / "data/photogrammetry.json").read_text()); PZ = PH["plaza"]
PLOT = json.loads((gm.SITE / "plot.json").read_text()) if (gm.SITE / "plot.json").exists() else None
DESIGNED = str(G["registration"].get("plaza", "")).startswith("as designed")
NOTES = []


def note(m):
    if m not in NOTES: NOTES.append(m); print("  ! " + m)


def rnd(*key): return (zlib.crc32("|".join(map(str, key)).encode()) % 1000003) / 1000002
def lerp(a, b, t): return a + (b - a) * t
def smooth(a, b, x): t = np.clip((np.asarray(x, float) - a) / (b - a), 0, 1); return t * t * (3 - 2 * t)


def surf(i): return M.by_id.get(i)
def poly(i): s = surf(i); return make_valid(Polygon(s["poly"], s["holes"])) if s else Polygon()
def wall(i): return next((w for w in G["walls"] if w["id"] == i), None)
def curb(i): return next((c for c in G["curbs"] if c["id"] == i), None)
def stair(i): return next((s for s in G["stairs"] if s["id"] == i), None)
def anchor(i): return next((a for a in G["anchors"] if a["id"] == i), None)


# ------------------------------------------------------------------ noise
def vnoise(x, y, seed=0):
    """smooth value noise 0..1"""
    x, y = np.broadcast_arrays(np.asarray(x, float), np.asarray(y, float)); i, j = np.floor(x).astype(np.int64), np.floor(y).astype(np.int64); u, v = x - i, y - j; u, v = u * u * (3 - 2 * u), v * v * (3 - 2 * v)
    def h(a, b):
        k = (a * 374761393 + b * 668265263 + seed * 982451653) & 0xFFFFFFFF; k = ((k ^ (k >> 13)) * 1274126177) & 0xFFFFFFFF; return ((k ^ (k >> 16)) & 0xFFFFFF) / 16777215.0
    return (h(i, j) * (1 - u) + h(i + 1, j) * u) * (1 - v) + (h(i, j + 1) * (1 - u) + h(i + 1, j + 1) * u) * v


# ------------------------------------------------------------------ the design as drawn -> surveyed plot
class Fit:
    """registration.fit_to_map of photogrammetry.json: outer edges go to the surveyed plot edge, parts at the facade stay"""
    f = PH["registration"]["fit_to_map"]; _m = sorted((q["near_y"], q["dx"], q["dy"]) for q in f["moves_xy"])

    @classmethod
    def nw(c, p):
        a = np.array(c._m); return (p[0] + float(np.interp(p[1], a[:, 0], a[:, 1])), p[1] + float(np.interp(p[1], a[:, 0], a[:, 2])))

    @classmethod
    def corner(c, p): d = c.f["junction_steps"]["move"]; return (p[0] + d[0], p[1] + d[1])

    @classmethod
    def se(c, p): d = c.f["se_wall"]["move"]; return (p[0] + d[0], p[1] + d[1])


# ------------------------------------------------------------------ polylines
class Line:
    """plan polyline; left of the walking direction = inside (d > 0)"""
    def __init__(self, pts, closed=False):
        P = [np.asarray(p[:2], float) for p in pts]; Q = [P[0]]
        for p in P[1:]:
            if np.linalg.norm(p - Q[-1]) > 1e-4: Q.append(p)
        if closed and np.linalg.norm(Q[0] - Q[-1]) < 1e-4: Q.pop()
        self.P = np.array(Q); self.closed = closed; R = np.vstack([self.P, self.P[:1]]) if closed else self.P
        d = np.diff(R, axis=0); self.l = np.linalg.norm(d, axis=1); self.t = d / self.l[:, None]; self.s = np.r_[0, np.cumsum(self.l)]; self.L = float(self.s[-1]); self.R = R; self.sl = self.s.tolist()

    def seg(self, s): return min(max(bisect_right(self.sl, s) - 1, 0), len(self.sl) - 2)
    def at(self, s, d=0.0): i = self.seg(s); return self.R[i] + self.t[i] * (s - self.s[i]) + self.n(s) * d
    def dir(self, s): return self.t[self.seg(s)]

    def n(self, s):
        """left normal, mitred (length 1/cos) at the corners"""
        i = self.seg(s); L = lambda t: np.array([-t[1], t[0]]); k = len(self.l)
        for j in (i, i + 1):
            if abs(s - self.s[j]) < 1e-5:
                a, b = j - 1, j
                if self.closed: a %= k; b %= k
                if a < 0 or b >= k: break
                m = L(self.t[a]) + L(self.t[b]); return m / max(.3, float(m @ L(self.t[b])))
        return L(self.t[i])

    def project(self, p):
        """(s, d) of a point: d > 0 inside"""
        p = np.asarray(p[:2], float); best = (1e9, 0, 0)
        for i in range(len(self.l)):
            q = p - self.R[i]; s = float(np.clip(q @ self.t[i], 0, self.l[i])); v = q - self.t[i] * s; r = float(np.hypot(*v)); c = self.t[i][0] * v[1] - self.t[i][1] * v[0]
            if r < best[0]: best = (r, self.s[i] + s, r if c >= 0 else -r)
        return best[1], best[2]

    def offset(self, d): return [tuple(self.at(s, d)) for s in (self.s[:-1] if self.closed else self.s)]

    def stations(self, step=1.5, extra=()):
        """arc lengths: all corners, `extra`, and points in between so that no piece is longer than step"""
        k = sorted({0.0, self.L, *[float(q) for q in self.s], *[float(e) for e in extra if 0 < e < self.L]}); o = [k[0]]
        for a, b in zip(k, k[1:]):
            if b - o[-1] < 1e-3: continue
            n = max(1, math.ceil((b - a) / step - 1e-6)); o += [a + (b - a) * i / n for i in range(1, n + 1)]
        return o


# ------------------------------------------------------------------ surfaces swept along a line
def loft(p, mat, line, st, prof, smooth_deg=38, v0=None, mats=None, ends=(False, False), us=1.0, z_as_v=False):
    """st = arc lengths, prof(s) -> [(d, z, colour)] from the outer foot over the top to the inner side; colour = ao or (r, g, b, ao).
    mats = material per profile piece (None = leave out). ends = close the profile at start / end"""
    rows = [prof(s) for s in st]; n, k = len(st), len(rows[0]); C = [[c if np.ndim(c) else (1, 1, 1, c) for _, _, c in r] for r in rows]
    X = np.zeros((n, k, 3)); D = np.array([[q[0] for q in r] for r in rows]); Z = np.array([[q[1] for q in r] for r in rows])
    for i, s in enumerate(st):
        b, nn = line.at(s), line.n(s)
        for j in range(k): X[i, j, :2] = b + nn * D[i, j]
        X[i, :, 2] = Z[i]
    V = np.zeros((n, k)); V[:, 0] = Z[:, 0] if v0 is None else v0; V[:, 1:] = V[:, :1] + np.cumsum(np.hypot(np.diff(D, axis=1), np.diff(Z, axis=1)), axis=1); U = np.asarray(st)[:, None] * us
    fn = np.cross(X[1:, :-1] - X[:-1, :-1], X[:-1, 1:] - X[:-1, :-1]); w = np.linalg.norm(fn, axis=2, keepdims=True); fn = fn / np.where(w < 1e-12, 1, w); cs = math.cos(math.radians(smooth_deg))
    ip, iN, iu, ic = {}, {}, {}, {}
    for j in range(k - 1):
        m = mats[j] if mats else mat
        if m is None: continue
        for i in range(n - 1):
            f = fn[i, j]
            if w[i, j, 0] < 1e-10: continue
            def nv(q):                                                         # smooth along the line only
                if 0 <= q < n - 1 and w[q, j, 0] > 1e-10 and f @ fn[q, j] > cs: v = f + fn[q, j]; return v / np.linalg.norm(v)
                return f
            a, b = nv(i - 1), nv(i + 1); ip.setdefault(m, []).append([X[i, j], X[i + 1, j], X[i + 1, j + 1], X[i, j + 1]]); iN.setdefault(m, []).append([a, b, b, a])
            v = (Z if z_as_v else V); iu.setdefault(m, []).append([(U[i, 0], v[i, j]), (U[i + 1, 0], v[i + 1, j]), (U[i + 1, 0], v[i + 1, j + 1]), (U[i, 0], v[i, j + 1])]); ic.setdefault(m, []).append([C[i][j], C[i + 1][j], C[i + 1][j + 1], C[i][j + 1]])
    for m in ip:
        q = len(ip[m]); I = np.concatenate([np.array([[0, 1, 2], [0, 2, 3]]) + 4 * i for i in range(q)]); p.tris(m, np.array(ip[m]).reshape(-1, 3), np.array(iu[m]).reshape(-1, 2), I, np.array(iN[m]).reshape(-1, 3), np.array(ic[m], float).reshape(-1, 4))
    for on, i, sg in ((ends[0], 0, -1), (ends[1], n - 1, 1)):
        if not on: continue
        r = [(D[i, j], Z[i, j]) for j in range(k)]; v, t = triangulate(r); s = st[i]; b, nn = line.at(s), line.n(s); T = np.array([nn[1], -nn[0]]); T = T / np.linalg.norm(T) * sg; q = np.array([(*(b + nn * a), z) for a, z in v]); g = np.cross(q[t[:, 1]] - q[t[:, 0]], q[t[:, 2]] - q[t[:, 0]]) @ np.r_[T, 0]; t = np.where((g < 0)[:, None], t[:, ::-1], t)[np.abs(g) > 1e-9]
        col = np.array([min(((a - r[j][0]) ** 2 + (z - r[j][1]) ** 2, j) for j in range(k))[1] for a, z in v]); p.tris(mats[0] if mats and mats[0] else mat, q, v, t, np.tile((*T, 0), (len(v), 1)), np.array([C[i][j] for j in col], float))


def panels(L, pitch, gap, s0=0.0, s1=None, fixed=()):
    """[(a, b)] pieces of about `pitch` between s0 and s1 with `gap` between them; fixed = places where a joint has to be"""
    s1 = L if s1 is None else s1; k = [s0, *sorted(f for f in fixed if s0 + .3 < f < s1 - .3), s1]; o = []
    for a, b in zip(k, k[1:]):
        n = max(1, round((b - a) / pitch)); o += [(a + (b - a) * i / n, a + (b - a) * (i + 1) / n) for i in range(n)]
    return [(a + (gap / 2 if i else 0), b - (gap / 2 if i < len(o) - 1 else 0)) for i, (a, b) in enumerate(o)]


# ------------------------------------------------------------------ areas
def polys(g): return [q for q in (g.geoms if hasattr(g, "geoms") else [g]) if q.geom_type == "Polygon" and q.area > 1e-5] if not g.is_empty else []


def cells(area, h, org=(0.0, 0.0)):
    """pieces of an area cut by a square grid (no T-junctions between them)"""
    out = []
    for g in polys(area):
        x0, y0, x1, y1 = g.bounds; i0, i1 = math.floor((x0 - org[0]) / h), math.ceil((x1 - org[0]) / h); j0, j1 = math.floor((y0 - org[1]) / h), math.ceil((y1 - org[1]) / h)
        for i in range(i0, i1):
            col = g.intersection(box(org[0] + i * h, y0 - 1, org[0] + (i + 1) * h, y1 + 1))
            if col.is_empty: continue
            for j in range(j0, j1): out += polys(col.intersection(box(org[0] + i * h - 1, org[1] + j * h, org[0] + (i + 1) * h + 1, org[1] + (j + 1) * h)))
    return out


BODIES = None                                                                  # plan of the walls and kerbs; a hem must not come out on their far side


def ground(p, mat, area, z, h=1.0, col=None, bands=(), edge=None, uv_rot=0.0, uv_org=(0, 0), up=True, hem=(.04, .12)):
    """area covered by a height function z(x, y) (arrays) or a constant.  bands = distances from `edge` (default: outline) where extra vertices are needed;
    col(x, y, dist) -> ao array or Nx4 colours;  hem = (outwards, down[, material]): border that dives under the neighbour, so that no joint can be looked through (None = open edge)"""
    area = MultiPolygon(polys(area)) if area.geom_type == "GeometryCollection" else area; edge = area.boundary if edge is None else edge; zf = z if callable(z) else (lambda x, y: np.full(np.shape(x), float(z))); prev = None; zones = []
    if bands:
        rest = area
        for b in sorted(bands): q = edge.buffer(b, quad_segs=2, join_style=2, cap_style=2); zones += [rest.intersection(q)]; rest = rest.difference(q)
        zones.append(rest)
    else: zones = [area]
    V, T, k = [], [], 0; del prev
    for g in zones:
        for c in cells(g, h):
            v, t = triangulate(list(c.exterior.coords)[:-1], [list(r.coords)[:-1] for r in c.interiors]); V.append(v); T.append(t + k); k += len(v)
    if not V: return
    V, T = np.concatenate(V), np.concatenate(T); x, y = V[:, 0], V[:, 1]; Z = zf(x, y); e = .12
    if callable(z): nx, ny = -(zf(x + e, y) - zf(x - e, y)) / (2 * e), -(zf(x, y + e) - zf(x, y - e)) / (2 * e); N = np.stack([nx, ny, np.ones(len(x))], 1); N /= np.linalg.norm(N, axis=1, keepdims=True)
    else: N = np.tile((0, 0, 1.0), (len(x), 1))
    c = None
    if col is not None:
        from shapely import distance, points
        c = np.asarray(col(x, y, distance(points(x, y), edge)), float)
        if c.ndim == 1: c = np.c_[np.ones((len(x), 3)), c]
    a, b = math.cos(uv_rot), math.sin(uv_rot); X, Y = x - uv_org[0], y - uv_org[1]
    uv = np.c_[X * a + Y * b, -X * b + Y * a]; p.tris(mat, np.c_[V, Z], uv, T if up else T[:, ::-1], N if up else -N, c)
    if not (hem and up): return
    key = np.unique(np.round(V / 2e-4).astype(np.int64), axis=0, return_inverse=True)[1].reshape(-1); n = int(key.max()) + 1; E = np.concatenate([T[:, [0, 1]], T[:, [1, 2]], T[:, [2, 0]]]); q = key[E]; E = E[~np.isin(q[:, 0] * n + q[:, 1], q[:, 1] * n + q[:, 0]) & (q[:, 0] != q[:, 1])]      # edges without a partner, the area on their left
    d = V[E[:, 1]] - V[E[:, 0]]; d /= np.linalg.norm(d, axis=1, keepdims=True); f = np.c_[d[:, 1], -d[:, 0]]; S = np.zeros((n, 2)); [np.add.at(S, key[E[:, k]], f) for k in (0, 1)]; r = np.linalg.norm(S, axis=1); S /= np.maximum(r, 1e-9)[:, None]; r = r < .5              # < .5: two borders face each other there, each keeps its own direction
    o = [np.where(r[key[E[:, k]], None], f, S[key[E[:, k]]] / np.clip((S[key[E[:, k]]] * f).sum(1), .5, 1)[:, None]) for k in (0, 1)]; w, dn, hm = (*hem, mat)[:3]; m = len(E); i = np.arange(m); r = math.hypot(w, dn); A, B = E[:, 0], E[:, 1]; w = np.full(m, float(w)); r = np.full(m, r)
    if BODIES is not None and hem[0] > 0:                                      # border below a wall or kerb: lean inwards where the band would show in front of it
        from shapely import contains_xy
        c0 = (V[A] + V[B]) / 2; c1 = c0 + f * hem[0]; k = contains_xy(BODIES.buffer(.004), c0[:, 0], c0[:, 1]) & ~contains_xy(BODIES, c1[:, 0], c1[:, 1]); w[k] = -.03; r[k] = math.hypot(.03, dn)
    qa, qb = V[A] + o[0] * w[:, None], V[B] + o[1] * w[:, None]; k = ((qb - qa) * d).sum(1) < 1e-5; qa[k] = qb[k] = (qa[k] + qb[k]) / 2                    # short edges in inner corners: the band ends in a point
    turn = lambda q: np.c_[q[:, 0] * a + q[:, 1] * b, -q[:, 0] * b + q[:, 1] * a] * r[:, None]; low = None if c is None else c * (1, 1, 1, .5)
    p.tris(hm, np.concatenate([np.c_[V[A], Z[A]], np.c_[V[B], Z[B]], np.c_[qb, Z[B] - dn], np.c_[qa, Z[A] - dn]]), np.concatenate([uv[A], uv[B], uv[B] + turn(o[1]), uv[A] + turn(o[0])]), np.concatenate([np.c_[i, i + 3 * m, i + 2 * m], np.c_[i, i + 2 * m, i + m]]), np.tile(np.c_[f * dn, w] / r[:, None], (4, 1)), None if c is None else np.concatenate([c[A], c[B], low[B], low[A]]))


class _SiteEdge:
    """common line with site_ground.glb: heights of the ground just outside and inside of the plot (plot.json)"""
    def __init__(self, e):
        self.E = np.array(e, float); self.L = Line(self.E[:, :2], closed=True); self.s = np.r_[self.L.s[:-1], self.L.L]; self.zo = np.r_[self.E[:, 2], self.E[0, 2]]; self.zi = np.r_[self.E[:, 3], self.E[0, 3]]

    def _z(self, z, x, y):
        q = np.array([self.L.project(p)[0] for p in zip(np.atleast_1d(x), np.atleast_1d(y))]); r = np.interp(q, self.s, z); return r if np.ndim(x) else float(r[0])

    def z_out(self, x, y): return self._z(self.zo, x, y)
    def z_in(self, x, y): return self._z(self.zi, x, y)

    def runs(self, sid):
        """stretches of the plot edge (inside on the left) along which surface `sid` lies, with all shared points"""
        g = poly(sid).buffer(.03); n = len(self.E); on = [LineString([self.L.R[i], self.L.R[i + 1]]).interpolate(.5, normalized=True).within(g) for i in range(n)]; out = []
        if all(on): return [[tuple(q) for q in self.L.R]]
        k = next(i for i in range(n) if not on[i]); cur = None
        for i in [(k + j) % n for j in range(n + 1)]:
            if on[i]: cur = cur or [tuple(self.L.P[i])]; cur.append(tuple(self.L.P[(i + 1) % n]))
            elif cur: out.append(cur); cur = None
        return out


_site_edge = _SiteEdge(PLOT["edge"]) if PLOT else None


# ------------------------------------------------------------------ height of soil and lawn (shared by mesh and plants)
def _dist(area, x, y):
    from shapely import distance, points
    return distance(points(np.asarray(x, float), np.asarray(y, float)), area.boundary)


def soil_z(sid, x, y):
    """top of the mulch: beds are mounded so that they look planted, not flat"""
    s = surf(sid); x, y = np.asarray(x, float), np.asarray(y, float); z = M.surface_z(s, x, y); d = _dist(poly(sid), x, y); n = (vnoise(x * 1.3, y * 1.3, 1) - .5) * .05 + (vnoise(x * 3.1, y * 3.1, 2) - .5) * .02
    if sid.startswith("bed_front"): return z + .045 + .20 * smooth(.1, 1.7, d) + n * smooth(0, .3, d)
    if sid == "bed_hedge_nw": return z + .01 + n * .6 * smooth(0, .3, d)
    return z + .02 + .05 * smooth(0, .4, d) + n * .4


def lawn_z(x, y): s = surf("plot_lawn"); x, y = np.asarray(x, float), np.asarray(y, float); d = _dist(poly("plot_lawn"), x, y); return M.surface_z(s, x, y) + (vnoise(x / 2.7, y / 2.7, 9) - .5) * .09 * smooth(.2, 1.5, d)


def ramp():
    """car-park ramp: dict with the axis (s along the neighbour's boundary from the plot edge under the plaza, d < 0 = into the plot), heights and areas"""
    if not (surf("plot_lawn") and _site_edge and wall("balustrade_plaza")): return None
    b = Line(wall("balustrade_plaza")["path"]); c1 = b.at(b.s[2]); E = _site_edge.E; P = [q for q in E if q[0] > c1[0] - 6 and c1[1] + 1 < q[1] < E[:, 1].max() - 1.8]     # straight piece of the boundary next to the lawn
    if len(P) < 4: return None
    P = sorted(P, key=lambda q: -q[1]); p0, p1 = np.array(P[0][:2]), np.array(P[min(len(P) - 1, 17)][:2]); t = (p1 - p0) / np.linalg.norm(p1 - p0); L = Line([p0 - t * 5, p0 + t * 32]); T, W0, W1 = .25, .60, 6.20                                                # wall thickness; inner faces of the side walls
    g = poly("plot_lawn").union(poly("plaza")); strip = lambda s0, s1, w0, w1: Polygon([tuple(L.at(s0, -w1)), tuple(L.at(s0, -w0)), tuple(L.at(s1, -w0)), tuple(L.at(s1, -w1))])
    mouth = max(L.project(q)[0] for q in (_first(g, L, w) for w in (W0 - T, (W0 + W1) / 2, W1 + T)) if q is not None); start = mouth + 1.4                                                                     # level landing with the barrier, then the slope
    s_c = L.project(c1)[0]; portal = s_c - 2.4; z0 = float(np.mean([_site_edge.z_in(*L.at(mouth, -w)) for w in (W0, W1)])) - .03
    soffit = min(float(lawn_z(np.array([L.at(portal, d)[0]]), np.array([L.at(portal, d)[1]]))[0]) for d in (-W0, -W1)) - .55; ks = [start, start + 3.2, portal - 1.2, portal + 1.8]; g1 = .075; za, zb = z0 - 3.2 * g1, soffit - 2.50 + 1.2 * g1
    z = lambda s: float(np.interp(s, ks, [z0, za, zb, zb - 3 * g1]))          # half slope at both ends, 2.5 m clear height at the portal
    area = strip(-1, start, W0 - T, W1 + T).intersection(poly("plot_lawn")); zo = lambda x, y: max(_site_edge.z_in(x, y), _site_edge.z_out(x, y)) + .005             # meets the road, 5 mm proud of it
    def z_xy(x, y): x, y = np.atleast_1d(x), np.atleast_1d(y); q = np.array([[*L.project(p)] for p in zip(x, y)]); u = smooth(0, 1, np.clip((start - q[:, 0]) / 2.6, 0, 1)); return z0 * (1 - u) + np.array([zo(a, b) for a, b in zip(x, y)]) * u
    return dict(axis=L, z=z, z_xy=z_xy, w=(W0, W1), wall=T, start=start, portal=portal, end=portal + 7.5, soffit=soffit, landing=area, hole=strip(-1, portal + .02, W0 - T, W1 + T))


def _first(g, L, w):
    """first point of the area on the line parallel to the axis"""
    q = g.intersection(LineString([L.at(0, -w), L.at(L.L, -w)])); return None if q.is_empty else min((p for l in (q.geoms if hasattr(q, "geoms") else [q]) for p in l.coords), key=lambda p: L.project(p)[0])


def car_mouth():
    """zone around the stretch of the plot edge where cars cross it: there the ground outside lies at the level of the plot"""
    c = ramp()
    if not c or not PLOT: return None
    E = np.array(PLOT["edge"]); n = len(E); l = [LineString([E[i, :2], E[(i + 1) % n, :2]]) for i in range(n) if abs(E[i, 2] - E[i, 3]) < 1.5e-3 and abs(E[(i + 1) % n, 2] - E[(i + 1) % n, 3]) < 1.5e-3]
    return unary_union([c["landing"].buffer(.06), *[q.buffer(.06) for q in l if q.distance(c["landing"]) < .7]])


def lawn_area(): c = ramp(); g = poly("plot_lawn"); return g.difference(c["hole"]) if c else g


def doors(depth=2.5, side=.30):
    """areas in front of the entrances that stay free of furniture (data/plan/L00.json)"""
    f = ROOT / "data/plan/L00.json"; out = []
    if not f.exists(): note("data/plan/L00.json is missing: 2.5 m along the façade stay free"); return [box(-2.5, -2.5, 80, 45).intersection(BUILDING_HOLE.buffer(2.5, join_style=2))]
    for w in json.loads(f.read_text())["facade"]:
        a, b = np.array(w["a"], float), np.array(w["b"], float); t = (b - a) / np.linalg.norm(b - a); n = np.array([t[1], -t[0]])
        for d in w.get("doors") or []: c = np.array(d["c"], float); h = d["w"] / 2 + side; k = depth + (d.get("r") or 0); out.append(Polygon([tuple(c - t * h - n * .3), tuple(c + t * h - n * .3), tuple(c + t * h + n * k), tuple(c - t * h + n * k)]))
    return out


BUILDING_HOLE = Polygon(surf("plaza")["holes"][0])


def contact(d, lo=.45, r=.22): return 1 - (1 - lo) * np.exp(-np.maximum(np.asarray(d, float), 0) / r)


def tidy(kit, sliver=3e-4):
    """leave out triangles thinner than `sliver` (left over from cutting outlines) and tell about faces that are wound against their normals: back-face culling would hide them"""
    for name, part in kit.parts.items():
        for m, b in part.b.items():
            P, N, k = [np.concatenate([np.asarray(x, float).reshape(-1, 3) for x in b[q]]) for q in "pn"] + [0]
            for q, i in enumerate(b["i"]):
                i = np.asarray(i).reshape(-1, 3); e = P[i]; g = np.cross(e[:, 1] - e[:, 0], e[:, 2] - e[:, 0]); a = np.linalg.norm(g, axis=1); thin = a < sliver * np.max(np.linalg.norm(e - np.roll(e, 1, 1), axis=2), axis=1); bad = ~thin & ((g * N[i].sum(1)).sum(1) < 0)
                if bad.any(): note(f"{name} {m}: {int(bad.sum())} faces wound against their normals, {a[bad].sum() * 5e3:.0f} cm2, e.g. at {np.round(e[bad][0].mean(0), 2).tolist()}")
                b["i"][q] = i[~thin]


def save(kit, rel, quiet=False):
    tidy(kit); f = OUT / rel; f.parent.mkdir(parents=True, exist_ok=True); kit.save(str(f), quiet); return f


def write_json(rel, obj, rows=None):
    """rows = key of a list that is written one entry per line"""
    f = OUT / rel; f.parent.mkdir(parents=True, exist_ok=True); d = lambda v: json.dumps(v, ensure_ascii=False, separators=(",", ":"))
    f.write_text("{" + ",\n".join(f"{d(k)}:" + ("[\n" + ",\n".join(d(r) for r in v) + "\n]" if k == rows else d(v)) for k, v in obj.items()) + "}\n"); return f
