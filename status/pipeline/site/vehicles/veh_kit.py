"""Modelling kit of the vehicle generators: smooth car bodies as blended profile surfaces that are cut along real curves, plus the usual solids and a GLB writer.

A body is an implicit surface F(p) = 0 put together from side, front and top profiles (`Shell`). Two charts cover it: 'w' (wall: t runs around the plan outline from the
middle of the front over the right side to the middle of the rear, z = height) and 't' (top: x, y seen from above). Every panel, window, lamp or opening is a polygon in a
chart; `Shell.skin` triangulates it on the exact surface with exact normals, so joints and openings never disturb the reflections. All parts are made for the right half
(x > 0) and mirrored.

Frame: metres, z up, front = +y, right = +x, origin on the ground between the axles. UV0 in metres, COLOR_0 = tint (linear) + ambient occlusion.
"""
import ctypes, hashlib, json, math, os, struct, subprocess, sys, tempfile
from contextlib import contextmanager
from pathlib import Path
import numpy as np
import shapely
from shapely.geometry import Polygon, MultiPolygon, LineString, Point, box as sbox
from shapely.ops import unary_union
from scipy.interpolate import PchipInterpolator
from scipy.spatial import Delaunay
import mapbox_earcut as earcut

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]                                             # status/
pi, tau = math.pi, math.tau
rad, sin, cos = math.radians, math.sin, math.cos


cross2 = lambda a, b: a[..., 0] * b[..., 1] - a[..., 1] * b[..., 0]


# ------------------------------------------------------------------ native helper (occlusion, preview pictures)
def native():
    global _lib
    if "_lib" in globals(): return _lib
    src = HERE / "vehk.c"; d = Path(os.environ.get("VEH_TMP", tempfile.gettempdir())); so = d / f"vehk_{hashlib.sha1(src.read_bytes()).hexdigest()[:12]}.so"      # one file per state of the source: runs of different copies do not disturb each other
    try:
        if not so.exists():
            d.mkdir(parents=True, exist_ok=True); tmp = d / f"vehk{os.getpid()}.so"; subprocess.run(["cc", "-O2", "-march=native", "-ffast-math", "-shared", "-fPIC", "-o", str(tmp), str(src), "-lm"], check=True); os.replace(tmp, so)
        _lib = ctypes.CDLL(str(so))
    except (OSError, subprocess.CalledProcessError) as e: print("no C compiler, occlusion is left out:", e, file=sys.stderr); _lib = None
    return _lib


_f = lambda a: np.ascontiguousarray(a, np.float32).ctypes.data_as(ctypes.POINTER(ctypes.c_float))


def occlusion(P, N, V, I, rays=40, maxd=1.2, foot=None):
    lib = native()
    if lib is None or not len(P): return np.ones(len(P))
    P, N, V = (np.ascontiguousarray(a, np.float32) for a in (P, N, V)); I = np.ascontiguousarray(I, np.int32); out = np.empty(len(P), np.float32); fo = None if foot is None else np.asarray(foot, np.float32)
    lib.ao(_f(P), _f(N), len(P), _f(V), I.ctypes.data_as(ctypes.POINTER(ctypes.c_int)), len(I), rays, ctypes.c_float(maxd), None if fo is None else fo.ctypes.data_as(ctypes.POINTER(ctypes.c_float)), out.ctypes.data_as(ctypes.POINTER(ctypes.c_float)))
    return out


def force(U, T, E):
    """puts the edges E (pairs of points) into the triangulation T of the points U -> T, which of them are there"""
    lib = native(); T = np.ascontiguousarray(T, np.int32).copy(); E = np.ascontiguousarray(E, np.int32); ok = np.zeros(len(E), np.uint8)
    if lib is None or not len(T): return T, ok.astype(bool)
    ip = ctypes.POINTER(ctypes.c_int); X = np.ascontiguousarray(U, np.float64); lib.force_edges(X.ctypes.data_as(ctypes.POINTER(ctypes.c_double)), len(X), T.ctypes.data_as(ip), len(T), E.ctypes.data_as(ip), len(E), ok.ctypes.data_as(ctypes.POINTER(ctypes.c_ubyte))); return T, ok.astype(bool)


# ------------------------------------------------------------------ small maths
def unit(v): v = np.asarray(v, float); n = np.linalg.norm(v, axis=-1, keepdims=True); return v / np.where(n < 1e-12, 1, n)
def lerp(a, b, t): return a + (b - a) * t
def sstep(a, b, x): t = np.clip((x - a) / (b - a), 0, 1); return t * t * (3 - 2 * t)
def softplus(x, k): return k * np.logaddexp(0, x / k)               # 0 below, x above, rounded over about 3 k
def srgb(h): c = [int(h[i:i + 2], 16) / 255 for i in (1, 3, 5)]; return tuple(x / 12.92 if x <= .04045 else ((x + .055) / 1.055) ** 2.4 for x in c)


class Tab(ctypes.Structure): _fields_ = [("x0", ctypes.c_double), ("dx", ctypes.c_double), ("n", ctypes.c_int), ("_", ctypes.c_int), ("y", ctypes.POINTER(ctypes.c_double))]


class curve:
    """1-D profile through points (monotone between them), rounded with a Gaussian of `sm` metres; straight on beyond the ends"""
    def __init__(s, pts, sm=.03, n=700, ext=.5, lin=False):
        p = np.array(sorted(tuple(map(float, q)) for q in pts)); x, y = p[:, 0], p[:, 1]
        if len(p) == 1: s.X, s.Y = np.array([0., 1]), np.array([y[0], y[0]]); return
        X = np.linspace(x[0] - ext, x[-1] + ext, n); Y = np.interp(X, x, y) if lin or len(p) < 3 else PchipInterpolator(x, y)(np.clip(X, x[0], x[-1]))
        s0 = (y[1] - y[0]) / (x[1] - x[0]); s1 = (y[-1] - y[-2]) / (x[-1] - x[-2]); Y = np.where(X < x[0], y[0] + (X - x[0]) * s0, np.where(X > x[-1], y[-1] + (X - x[-1]) * s1, Y))
        if sm > 0: d = X[1] - X[0]; k = int(3 * sm / d) + 1; g = np.exp(-.5 * (np.arange(-k, k + 1) * d / sm) ** 2); g /= g.sum(); Y = np.convolve(np.r_[Y[0] + np.arange(-k, 0) * (Y[1] - Y[0]), Y, Y[-1] + np.arange(1, k + 1) * (Y[-1] - Y[-2])], g, "valid")
        s.X, s.Y = X, Y
    def __call__(s, q): return np.interp(q, s.X, s.Y)
    def tab(s): s.Y = np.ascontiguousarray(s.Y, np.float64); return Tab(s.X[0], s.X[1] - s.X[0], len(s.Y), 0, s.Y.ctypes.data_as(ctypes.POINTER(ctypes.c_double)))


def smax(a, b, r, p=2.35):
    """intersection of two half-spaces with a round edge of radius r (curvature fades in: p > 2)"""
    u, v = np.maximum(r + a, 0), np.maximum(r + b, 0); return np.minimum(-r, np.maximum(a, b)) + (u ** p + v ** p) ** (1 / p)
def smin(a, b, r, p=2.35): return -smax(-a, -b, r, p)


def rrect(w, d, r=0.0, seg=3, c=(0, 0)):
    rs = [r] * 4 if np.isscalar(r) else list(r); P = []
    for k, (sx, sy) in enumerate(((1, 1), (-1, 1), (-1, -1), (1, -1))):
        q, a0 = min(rs[k], w / 2 - 1e-5, d / 2 - 1e-5), k * pi / 2
        if q < 1e-5 or seg < 1: P.append((sx * w / 2, sy * d / 2)); continue
        for i in range(seg + 1): t = a0 + pi / 2 * i / seg; P.append((sx * (w / 2 - q) + q * cos(t), sy * (d / 2 - q) + q * sin(t)))
    return np.array(P) + np.asarray(c, float)
def circle(r, seg=16, c=(0, 0), ry=None, a0=0.0): t = a0 + np.arange(seg) * tau / seg; return np.stack([c[0] + r * np.cos(t), c[1] + (ry or r) * np.sin(t)], 1)


def fillet(pts, r, seg=4, closed=False):
    """polyline (2-D or 3-D) with rounded corners; r = radius or one per point"""
    P = [np.asarray(p, float) for p in pts]; n = len(P); out = []; R = [r] * n if np.isscalar(r) else list(r)
    for i, b in enumerate(P):
        if not closed and i in (0, n - 1): out.append(b); continue
        a, c, q = P[i - 1], P[(i + 1) % n], R[i]; u, v = unit(a - b), unit(c - b); ang = math.acos(float(np.clip(u @ v, -1, 1)))
        if q <= 0 or ang > pi - .02: out.append(b); continue
        t = min(q / math.tan(ang / 2), .49 * np.linalg.norm(a - b), .49 * np.linalg.norm(c - b)); rr = t * math.tan(ang / 2); o = b + unit(u + v) * rr / sin(ang / 2); s, e = b + u * t - o, b + v * t - o; w = pi - ang; k = max(1, int(round(seg * w / (pi / 2) + .49)))
        for j in range(k + 1): f = j / k; out.append(o + (s * sin((1 - f) * w) + e * sin(f * w)) / sin(w))
    return np.array(out)


def flow(pts, r=0.0, closed=False, wide=(20, 50), step=2.0):
    """line through a few points as a smooth curve: shallow corners become arcs that reach half-way to the neighbours, corners sharper than wide[1] degrees keep their radius r
    (one value or one per point; 0 = edge), in between a mixture. A piece of an arc turns by `step` degrees"""
    P = [np.asarray(p, float) for p in pts]; P = [p for i, p in enumerate(P) if i == 0 or np.linalg.norm(p - P[i - 1]) > 1e-7] if np.isscalar(r) else P; n = len(P); out = []; R = [r] * n if np.isscalar(r) else list(r)
    for i, b in enumerate(P):
        if not closed and i in (0, n - 1): out.append(b); continue
        a, c = P[i - 1], P[(i + 1) % n]; la, lc = np.linalg.norm(a - b), np.linalg.norm(c - b); u, v = (a - b) / max(la, 1e-12), (c - b) / max(lc, 1e-12); w = pi - math.acos(float(np.clip(u @ v, -1, 1))); th = math.tan(w / 2) if w < pi - .01 else 1e3
        x = np.clip((np.degrees(w) - wide[0]) / (wide[1] - wide[0]), 0, 1); m = .5 * min(la, lc); t = max(min(R[i] * th, .49 * la, .49 * lc), m * (1 - x * x * (3 - 2 * x)))
        if w < rad(.2) or t < 1e-6: out.append(b); continue
        rr = t / th; o = b + unit(u + v) * rr / math.cos(w / 2); s, e = b + u * t - o, b + v * t - o; k = max(1, int(np.ceil(np.degrees(w) / step - 1e-6)))
        for j in range(k + 1): f = j / k; out.append(o + (s * sin((1 - f) * w) + e * sin(f * w)) / sin(w))
    q = np.array(out); d = np.linalg.norm(np.diff(q, axis=0), axis=1); return q[np.r_[True, d > 1e-6]]


def soften(q, s=.04, h=.006, tol=.0001):
    """evens out the curvature of a line that begins at the middle of the car (first point x = 0): mean along its length under a bell curve of width s, which narrows to nothing at the far end; the line is continued on the other side of the car"""
    from shapely.geometry import LineString
    l = LineString(q); n = max(8, int(l.length / h)); d = np.linspace(0, l.length, n + 1); P = np.array([l.interpolate(a).coords[0] for a in d]); h = d[1]; Q = np.concatenate([P[:0:-1] * (-1, 1), P, 2 * P[-1] - P[-2::-1]]); out = P.copy()
    for i in range(n):
        w = min(s, (l.length - d[i]) / 2.5); k = min(int(3 * w / h), n - 1)
        if k > 0: j = np.arange(-k, k + 1); g = np.exp(-.5 * (j * h / w) ** 2); out[i] = g @ Q[n + i + j] / g.sum()
    out[0, 0] = q[0][0]; return np.array(LineString(out).simplify(tol).coords)


def spline(pts, n=24, closed=False):
    """smooth curve through points"""
    from scipy.interpolate import CubicSpline
    P = np.asarray(pts, float); P = np.concatenate([P, P[:1]]) if closed else P; s = np.r_[0, np.cumsum(np.sqrt(np.linalg.norm(np.diff(P, axis=0), axis=1)))]; q = CubicSpline(s, P, bc_type="periodic" if closed else "natural")(np.linspace(0, s[-1], n + (1 if closed else 0))); return q[:-1] if closed else q


def polys(g):
    if g is None or g.is_empty: return []
    return [p for p in (g.geoms if hasattr(g, "geoms") else [g]) if p.geom_type == "Polygon" and p.area > 2e-6]


def frames(P, up=(0, 0, 1), closed=False):
    P = np.asarray(P, float); T = unit(np.roll(P, -1, 0) - np.roll(P, 1, 0)) if closed else unit(np.gradient(P, axis=0)); m = len(P)
    if not closed and m > 1:
        d = unit(np.diff(P, axis=0)); T[0], T[-1] = d[0], d[-1]
        if m > 2: T[1:-1] = unit(d[:-1] + d[1:])
    U = np.zeros_like(P); up = np.broadcast_to(np.asarray(up, float), P.shape); prev = up[0]
    for i in range(m):
        u = up[i] - T[i] * (up[i] @ T[i])
        if np.linalg.norm(u) < .15: u = prev - T[i] * (prev @ T[i])
        if np.linalg.norm(u) < 1e-6: u = np.cross(T[i], (1, 0, 0)) if abs(T[i][0]) < .9 else np.cross(T[i], (0, 1, 0))
        U[i] = prev = unit(u)
    return T, np.cross(T, U), U


def xform(t=(0, 0, 0), rx=0, ry=0, rz=0, s=1):
    cx, sx, cy, sy, cz, sz = (f(rad(q)) for q in (rx, ry, rz) for f in (cos, sin)); R = np.array([[cz, -sz, 0], [sz, cz, 0], [0, 0, 1]]) @ np.array([[cy, 0, sy], [0, 1, 0], [-sy, 0, cy]]) @ np.array([[1, 0, 0], [0, cx, -sx], [0, sx, cx]]); M = np.eye(4); M[:3, :3] = R * (np.ones(3) * s); M[:3, 3] = t; return M


# ------------------------------------------------------------------ normals of ordinary solids
def soft(V, I, angle=40.0):
    """normal per triangle corner: mean of the faces around the vertex that are less than `angle` off (weighted by area x corner angle)"""
    A, B, C = V[I[:, 0]], V[I[:, 1]], V[I[:, 2]]; fn = np.cross(B - A, C - A); ar = np.linalg.norm(fn, axis=1); fn = fn / np.maximum(ar, 1e-20)[:, None]; nt = len(I); e = [unit(B - A), unit(C - B), unit(A - C)]
    w = np.stack([np.arccos(np.clip(np.sum(-e[k - 1] * e[k], 1), -1, 1)) for k in range(3)], 1) * np.sqrt(np.maximum(ar, 1e-12))[:, None]; key = np.unique(np.round(V / 1e-6).astype(np.int64), axis=0, return_inverse=True)[1].reshape(-1)[I]     # same place = same vertex
    c = key.reshape(-1); o = np.argsort(c, kind="stable"); cs = c[o]; st = np.r_[0, np.nonzero(np.diff(cs))[0] + 1, len(cs)]; cnt = np.diff(st); g = np.repeat(np.arange(len(cnt)), cnt); m = cnt[g]; i = np.repeat(np.arange(len(cs)), m); j = np.concatenate([np.arange(a, a + k) for a, k in zip(st[:-1][g], m)]) if len(cs) else i
    fi, fj = o[i] // 3, o[j] // 3; ok = np.sum(fn[fi] * fn[fj], 1) > cos(rad(angle)) - 1e-9; S = np.zeros((nt * 3, 3)); np.add.at(S, o[i][ok], fn[fj][ok] * w.reshape(-1)[o[j][ok]][:, None]); return unit(S).reshape(nt, 3, 3)


def tri_faces(F):
    """index tuples (quads and larger, convex) -> triangles"""
    return np.array([(f[0], f[k], f[k + 1]) for f in F for k in range(1, len(f) - 1)], int).reshape(-1, 3)


# ------------------------------------------------------------------ nodes and model
class Node:
    def __init__(s, name, at=(0, 0, 0), extras=None): s.name, s.at, s.b, s.extras, s.kids = name, np.asarray(at, float), {}, extras or {}, []


class Kit:
    """one level of detail of a vehicle. k.L = level (0 fine .. 2 coarse), k.q(a, b, c) picks by level"""
    def __init__(s, lod=0): s.L = lod; s.nodes = {}; s.cur = s.node("body"); s.M = [np.eye(4)]; s._both = False; s.fixed = None; s.alias = {}; s.small = False; s.gaps = 0
    def q(s, *v): return v[min(s.L, len(v) - 1)]
    def node(s, name, at=(0, 0, 0), extras=None):
        if name not in s.nodes: s.nodes[name] = Node(name, at, extras)
        return s.nodes[name]
    @contextmanager
    def into(s, name, at=(0, 0, 0), extras=None):
        o, s.cur = s.cur, s.node(name, at, extras)
        try: yield s
        finally: s.cur = o
    @contextmanager
    def at(s, t=(0, 0, 0), rx=0, ry=0, rz=0, sc=1):
        s.M.append(s.M[-1] @ xform(t, rx, ry, rz, sc))
        try: yield s
        finally: s.M.pop()
    @contextmanager
    def both(s):
        """everything inside is made twice: as given and mirrored to the other side (x -> -x)"""
        o, s._both = s._both, True
        try: yield s
        finally: s._both = o
    @contextmanager
    def ao(s, v):
        o, s.fixed = s.fixed, v
        try: yield s
        finally: s.fixed = o

    @contextmanager
    def ghost(s):
        """small parts that do not darken what is behind them (occlusion is stored per vertex, a number plate would shade half a tailgate)"""
        o, s.small = s.small, True
        try: yield s
        finally: s.small = o

    # ---- input
    def raw(s, m, P, N, I, uv=None, tint=None, ao=None):
        """vertices with normals, triangles I"""
        P, N, I = np.asarray(P, float).reshape(-1, 3), np.asarray(N, float).reshape(-1, 3), np.asarray(I, int).reshape(-1, 3)
        if not len(I): return s
        M = s.M[-1]; m = s.alias.get(m, m)
        if len(s.M) > 1: R = M[:3, :3]; P = P @ R.T + M[:3, 3]; N = unit(N @ np.linalg.inv(R)); I = I[:, ::-1] if np.linalg.det(R) < 0 else I
        if uv is None: uv = _boxuv(P, N)
        t = np.ones(3) if tint is None else np.asarray(srgb(tint) if isinstance(tint, str) else tint, float); a = s.fixed if ao is None else ao
        for mir in ((1, -1) if s._both else (1,)):
            q = np.array([mir, 1, 1.]); s.cur.b.setdefault(m, []).append(dict(P=P * q, N=N * q, I=I if mir > 0 else I[:, ::-1], uv=np.asarray(uv, float), t=np.broadcast_to(t, (len(P), 3)), ao=a, small=s.small))
        return s
    def tris(s, m, V, I, angle=40, tint=None, uv=None):
        """solid given by vertices and triangles (or polygons), normals by angle"""
        V = np.asarray(V, float); I = tri_faces(I) if isinstance(I, list) else np.asarray(I, int); A, B, C = V[I[:, 0]], V[I[:, 1]], V[I[:, 2]]; ok = np.linalg.norm(np.cross(B - A, C - A), axis=1) > 1e-12; I = I[ok]
        if not len(I): return s
        N = soft(V, I, angle).reshape(-1, 3); c = I.reshape(-1); u = None if uv is None else np.asarray(uv, float)[c]; return s.raw(m, V[c], N, np.arange(len(c)).reshape(-1, 3), u, tint)

    # ---- solids (local frame of the current transform)
    def box(s, c, size, m, r=.004, seg=1, tint=None, rx=0, ry=0, rz=0, taper=None):
        """c = centre of the box. Edges rounded with r (seg faces). taper = (kx, ky): size of the top relative to the bottom"""
        h = np.asarray(size, float) / 2; r = min(r, h.min() * .98); seg = 0 if r <= 0 else seg; V, I = _rbox(h, r, seg)
        if taper: f = (V[:, 2] / h[2] + 1) / 2; V = V * np.stack([lerp(1, taper[0], f), lerp(1, taper[1], f), np.ones(len(V))], 1)
        with s.at(c, rx, ry, rz): s.tris(m, V, I, 50, tint)
        return s
    def lathe(s, prof, m, seg=24, angle=40, c=(0, 0, 0), axis="z", tint=None, arc=None):
        """profile [(r, h), ...] turned about an axis; listed so that the outside lies to the right of the direction of travel (h upwards: bottom to top)"""
        P = np.asarray(prof, float); full = arc is None; a = np.linspace(0, tau, seg + 1)[:-1] if full else np.radians(np.linspace(arc[0], arc[1], seg + 1)); n = len(a); V = np.concatenate([np.stack([r * np.cos(a), r * np.sin(a), np.full(n, z)], 1) for r, z in P]); F = []
        for b in range(len(P) - 1):
            for i in range(seg): j = (i + 1) % n; F.append((b * n + i, b * n + j, (b + 1) * n + j, (b + 1) * n + i))
        V = V[:, [2, 0, 1]] if axis == "x" else V[:, [1, 2, 0]] if axis == "y" else V; return s.tris(m, V + np.asarray(c, float), F, angle, tint)
    def cyl(s, a, b, r, m, seg=16, r2=None, ch=0.0, caps=True, tint=None, angle=40):
        """cylinder / cone from point a to point b"""
        a, b = np.asarray(a, float), np.asarray(b, float); h = float(np.linalg.norm(b - a)); r2 = r if r2 is None else r2; T, R, U = frames([a, b], (.12, .33, .9)); p = ([(0, 0)] if caps else []) + ([(r - ch, 0), (r, ch)] if ch else [(r, 0)]) + ([(r2, h - ch), (r2 - ch, h)] if ch else [(r2, h)]) + ([(0, h)] if caps else [])
        s.M.append(s.M[-1] @ np.r_[np.c_[R[0], np.cross(T[0], R[0]), T[0], a], [[0, 0, 0, 1]]])
        try: s.lathe(p, m, seg, angle, tint=tint)
        finally: s.M.pop()
        return s
    def loft(s, loops, m, closed=True, caps=(True, True), angle=40, tint=None, ring=False, smooth_caps=False):
        """skin over loops of equal length"""
        P = np.asarray(loops, float); k, n = P.shape[:2]; V = P.reshape(-1, 3); F = []; c0 = [p.mean(0) for p in P]
        for b in range(k if ring else k - 1):
            c = (b + 1) % k
            for i in range(n if closed else n - 1): j = (i + 1) % n; F.append((b * n + i, b * n + j, c * n + j, c * n + i))
        if closed and not ring:                                    # find out which way round the loops run
            v = sum(float(np.cross(P[b] - c0[b], np.roll(P[b], -1, 0) - c0[b]).sum(0) @ (c0[min(b + 1, k - 1)] - c0[max(b - 1, 0)])) for b in range(k)); flip = v < 0
            if caps[0]: F.append(tuple(range(n - 1, -1, -1)))
            if caps[1]: F.append(tuple((k - 1) * n + i for i in range(n)))
            if flip: F = [tuple(reversed(f)) for f in F]
        elif ring:
            v = 0
            for b in range(k): d = c0[(b + 1) % k] - c0[b - 1]; v += float(np.cross(P[b] - c0[b], np.roll(P[b], -1, 0) - c0[b]).sum(0) @ d)
            if v < 0: F = [tuple(reversed(f)) for f in F]
        big = [f for f in F if len(f) > 4]; I = tri_faces([f for f in F if len(f) <= 4])
        for f in big: I = np.concatenate([I, _cap(V, f)])
        return s.tris(m, V, I, angle, tint)
    def sweep(s, path, prof, m, up=(0, 0, 1), closed=False, caps=(True, True), scale=None, angle=40, tint=None, shut=True):
        """profile (x = right, y = up) carried along a path; shut=False: open profile, listed from the left over the top to the right"""
        P = np.asarray(path, float); T, R, U = frames(P, up, closed); q = np.asarray(prof, float); L = []
        for i in range(len(P)): p = q * (1 if scale is None else np.ones(2) * scale[i]); L.append(P[i] + p[:, :1] * R[i] + p[:, 1:] * U[i])
        return s.loft(L, m, shut, caps, angle, tint, ring=closed)
    def tube(s, pts, r, m, seg=8, bend=0.0, bseg=4, closed=False, tint=None, caps=(True, True), scale=None): return s.sweep(fillet(pts, bend, bseg, closed) if bend else np.asarray(pts, float), circle(r, seg), m, (.123, .456, .881), closed, caps, scale, 60, tint)
    def slab(s, ring, z0, z1, m, r=.0, holes=(), tint=None, seg=1, angle=40):
        """outline extruded along z, edges rounded with r"""
        p = Polygon(ring, holes); return s.solid(p, z0, z1, m, r, tint, seg, angle)
    def solid(s, g, z0, z1, m, r=0.0, tint=None, seg=1, angle=40, bottom=True):
        for p in polys(g):
            p = shapely.geometry.polygon.orient(p, 1); prof = [(0, z0), (0, z1)] if r <= 0 else [(r * (1 - cos(a)), z0 + r * (1 - sin(a))) for a in np.linspace(0, pi / 2, seg + 1)] + [(r * (1 - cos(a)), z1 - r * (1 - sin(a))) for a in np.linspace(pi / 2, 0, seg + 1)]
            if r > 0: prof = [(r * (1 - sin(a)), z0 + r * (1 - cos(a))) for a in np.linspace(0, pi / 2, seg + 1)] + [(r * (1 - sin(a)), z1 - r * (1 - cos(a))) for a in np.linspace(pi / 2, 0, seg + 1)]
            V, F, caps = [], [], [[], []]
            for q in [p.exterior, *p.interiors]:
                c = np.array(q.coords)[:-1]; n = len(c); e = unit(np.roll(c, -1, 0) - c); nn = np.stack([e[:, 1], -e[:, 0]], 1); pn = np.roll(nn, 1, 0); mi = (nn + pn) / np.maximum(1 + np.sum(nn * pn, 1), .3)[:, None]; b0 = len(V)
                for d, z in prof: V += [(*xy, z) for xy in c - mi * d]
                for b in range(len(prof) - 1): F += [(b0 + b * n + i, b0 + b * n + (i + 1) % n, b0 + (b + 1) * n + (i + 1) % n, b0 + (b + 1) * n + i) for i in range(n)]
                caps[0].append((b0, n)); caps[1].append((b0 + (len(prof) - 1) * n, n))
            V = np.array(V); I = [tri_faces(F)]
            for k in ((0, 1) if bottom else (1,)): ids = np.concatenate([np.arange(a, a + n) for a, n in caps[k]]); t = ids[earcut.triangulate_float64(V[ids, :2], np.cumsum([n for _, n in caps[k]]).astype(np.uint32)).reshape(-1, 3).astype(int)]; a = cross2(V[t[:, 1], :2] - V[t[:, 0], :2], V[t[:, 2], :2] - V[t[:, 0], :2]); t = np.where(((a > 0) == (k == 1))[:, None], t, t[:, ::-1]); I.append(t)
            s.tris(m, V, np.concatenate(I), angle, tint)
        return s
    def flat(s, g, z, m, tint=None, up=True):
        """printed shape in the local xy plane"""
        for p in polys(g):
            p = shapely.geometry.polygon.orient(p, 1); r = [np.array(q.coords)[:-1] for q in [p.exterior, *p.interiors]]; V = np.concatenate(r); t = earcut.triangulate_float64(V, np.cumsum([len(q) for q in r]).astype(np.uint32)).reshape(-1, 3).astype(int); a = cross2(V[t[:, 1]] - V[t[:, 0]], V[t[:, 2]] - V[t[:, 0]]); t = np.where(((a > 0) == up)[:, None], t, t[:, ::-1]); s.raw(m, np.c_[V, np.full(len(V), z)], np.tile((0, 0, 1. if up else -1.), (len(V), 1)), t, tint=tint)
        return s
    def grid(s, P, m, flip=False, angle=179, tint=None, N=None):
        """surface through nu x nv points, normal = dP/du x dP/dv"""
        P = np.asarray(P, float); nu, nv = P.shape[:2]; I = np.array([(i * nv + j, (i + 1) * nv + j, (i + 1) * nv + j + 1, i * nv + j, (i + 1) * nv + j + 1, i * nv + j + 1) for i in range(nu - 1) for j in range(nv - 1)]).reshape(-1, 3); I = I[:, ::-1] if flip else I
        return s.tris(m, P.reshape(-1, 3), I, angle, tint) if N is None else s.raw(m, P.reshape(-1, 3), np.asarray(N).reshape(-1, 3) * (-1 if flip else 1), I, tint=tint)

    # ---- totals
    def merged(s, name):
        out = {}
        for m, L in s.nodes[name].b.items():
            k = np.cumsum([0] + [len(q["P"]) for q in L[:-1]]); out[m] = dict(P=np.concatenate([q["P"] for q in L]), N=unit(np.concatenate([q["N"] for q in L])), uv=np.concatenate([q["uv"] for q in L]), t=np.concatenate([q["t"] for q in L]), ao=np.concatenate([np.full(len(q["P"]), np.nan if q["ao"] is None else q["ao"]) if np.ndim(q["ao"]) == 0 else q["ao"] for q in L]), I=np.concatenate([q["I"] + o for q, o in zip(L, k)]))
        return out
    def ntris(s): return sum(len(q["I"]) for n in s.nodes.values() for L in n.b.values() for q in L)


def _cap(V, f):
    p = V[list(f)]; n = np.zeros(3); n += np.cross(p, np.roll(p, -1, 0)).sum(0); n = unit(n); a = unit(np.cross(n, (1, 0, 0) if abs(n[0]) < .8 else (0, 1, 0))); b = np.cross(n, a); q = np.stack([p @ a, p @ b], 1); t = earcut.triangulate_float64(q, np.array([len(q)], np.uint32)).reshape(-1, 3).astype(int); ar = cross2(q[t[:, 1]] - q[t[:, 0]], q[t[:, 2]] - q[t[:, 0]]); t = np.where((ar > 0)[:, None], t, t[:, ::-1]); return np.asarray(f, int)[t]


def _boxuv(P, N): k = np.argmax(np.abs(N) + (1e-6, 0, 2e-6), 1); return np.where((k == 0)[:, None], P[:, [1, 2]], np.where((k == 1)[:, None], P[:, [0, 2]], P[:, [0, 1]]))


_rb = {}
def _rbox(h, r, seg):
    """rounded box as a grid of (2 seg + 2)^2 points per side"""
    if seg not in _rb:
        if seg == 0: a = np.array([-1., 1]); off = np.zeros(2)
        else: t = np.linspace(-pi / 4, 0, seg + 1); off = np.r_[np.tan(t), -np.tan(t)[::-1]]; a = np.r_[-np.ones(seg + 1), np.ones(seg + 1)]
        n = len(a); V, D, F = [], [], []
        for k in range(3):
            for sg in (-1, 1):
                b = len(V)
                for i in range(n):
                    for j in range(n): q = np.zeros(3); d = np.zeros(3); q[k] = sg; d[k] = sg; q[(k + 1) % 3] = a[i]; q[(k + 2) % 3] = a[j]; d[(k + 1) % 3] = off[i]; d[(k + 2) % 3] = off[j]; V.append(q); D.append(unit(d))
                for i in range(n - 1):
                    for j in range(n - 1): f = (b + i * n + j, b + (i + 1) * n + j, b + (i + 1) * n + j + 1, b + i * n + j + 1); F.append(f if sg > 0 else f[::-1])
        _rb[seg] = np.array(V), np.array(D), tri_faces(F)
    S, D, I = _rb[seg]; V = S * (h - r) + D * r if seg else S * h; A, B, C = V[I[:, 0]], V[I[:, 1]], V[I[:, 2]]; return V, I[np.linalg.norm(np.cross(B - A, C - A), axis=1) > 1e-12]


# ------------------------------------------------------------------ smooth bodies
class Lattice:
    """mesh lines of a chart that flow with the body: lines a = const (a = t on the walls, y on top) and lines that run between guide curves b(a). Spacing follows the change of the
    normals, so that reflections stay smooth with few triangles; `uv` turns chart coordinates into line numbers"""
    def __init__(s, sh, ch, a0, a1, guides, tol=.0012, ang=1.0, big=(.35, .20), small=(.02, .008), q=.88, n=(300, 170)):
        s.ch, s.g, s.own, s.bend, s.edge, s.turn, s.fine, s.dull, s.calm = ch, guides, None, None, tol, 4, None, -9, (); m = len(guides) - 1; A, V = np.linspace(a0, a1, n[0]), np.linspace(0, m, n[1]); C = s.pt(np.repeat(A, n[1]), np.tile(V, n[0])); P, N = sh.eval(ch, C); P, N = P.reshape(*n, 3), N.reshape(*n, 3)
        def lines(X, ax, big, small):
            h = X[1] - X[0]; Q, M = np.moveaxis(P, ax, 0), np.moveaxis(N, ax, 0); d = lambda F: F[2:] - 2 * F[1:-1] + F[:-2]; eN = np.linalg.norm(d(M), axis=-1) / h ** 2 / (8 * rad(ang)); eP = np.abs(np.sum(d(Q) * M[1:-1], -1)) / h ** 2 / (8 * tol); L = np.linalg.norm(np.diff(Q, axis=0), axis=-1); ok = np.median(L, 1) / h; e = np.maximum(np.quantile(np.minimum(eN, 1 / (h * .5) ** 2 * 50), q, axis=1), np.quantile(eP, q, axis=1)); r = np.sqrt(np.r_[e[0], e, e[-1]]); r = np.convolve(np.pad(r, 3, mode="edge"), np.array([1, 2, 3, 4, 3, 2, 1]) / 16, "valid"); sp = np.r_[ok, ok[-1]]; r = np.clip(r, np.maximum(sp / big, 1e-6), sp / small); c = np.r_[0, np.cumsum((r[1:] + r[:-1]) / 2 * h)]; k = max(1, int(np.ceil(c[-1]))); return np.interp(np.linspace(0, c[-1], k + 1), c, X)
        s.A = lines(A, 0, big[0], small[0]); s.V = np.unique(np.r_[lines(V, 1, big[1], small[1]), np.arange(m + 1)]); keep = [0]
        for i in range(1, len(s.V)):                                # guides are always lines; drop lines that stand too close to one
            if s.V[i] - s.V[keep[-1]] > .38 * (np.median(np.diff(s.V))) or s.V[i] == round(s.V[i]):
                if s.V[i] == round(s.V[i]) and len(keep) > 1 and s.V[i] - s.V[keep[-1]] < .38 * np.median(np.diff(s.V)) and s.V[keep[-1]] != round(s.V[keep[-1]]): keep.pop()
                keep.append(i)
        s.V = s.V[keep]
    def pt(s, a, v):
        """line parameters -> chart point"""
        a, v = np.asarray(a, float), np.asarray(v, float); G = np.stack([g(a) for g in s.g]); i = np.clip(v.astype(int), 0, len(s.g) - 2); f = v - i; j = np.arange(len(a)); b = G[i, j] * (1 - f) + G[i + 1, j] * f; return np.stack([a, b], 1) if s.ch == "w" else np.stack([b, a], 1)
    def uv(s, c):
        """chart -> continuous line numbers"""
        a, b = (c[:, 0], c[:, 1]) if s.ch == "w" else (c[:, 1], c[:, 0]); G = np.stack([g(a) for g in s.g]); j = np.arange(len(a)); i = np.clip(np.sum(G <= b[None], 0) - 1, 0, len(s.g) - 2); v = i + (b - G[i, j]) / np.maximum(G[i + 1, j] - G[i, j], 1e-6); ex = lambda x, X: np.interp(x, X, np.arange(len(X))) + np.minimum((x - X[0]) / (X[1] - X[0]), 0) + np.maximum((x - X[-1]) / (X[-1] - X[-2]), 0); return np.stack([ex(a, s.A), ex(v, s.V)], 1)
    def arcs(s, at, r, d=(.020, .048, .084, .130), step=.15):
        """round the points `at` (wheels) the net consists of arcs with the radii r + d: the bulge of the wheel arches runs in circles"""
        X = []
        for a, b in at:
            for i, q in enumerate(d): w = np.arange(-.40 + (i % 2) * step / 2, pi + .40, step); X.append(np.stack([a + (r + q) * np.cos(w), b + (r + q) * np.sin(w)], 1))
        s.own = np.array(at, float), r + d[-1] + .022, np.concatenate(X)
    def nodes(s):
        G, I = s._nodes()
        if s.own is None: return G, I
        c, r, X = s.own; ok = np.linalg.norm(G[:, None] - c[None], axis=2).min(1) > r; return np.concatenate([G[ok], X]), np.concatenate([I[ok], s.uv(X)])
    def _nodes(s): return s.pt(np.repeat(s.A, len(s.V)), np.tile(s.V, len(s.A))), np.stack([np.repeat(np.arange(len(s.A)), len(s.V)), np.tile(np.arange(len(s.V)), len(s.A))], 1).astype(float)


def mend(Q, T, P, N, sg):
    """triangles that face the wrong way in space or have no area in the chart: swap the diagonal with the neighbour across their longest edge; slivers that no swap turns round are dropped"""
    T = T.copy(); A2 = lambda t: cross2(Q[t[:, 1]] - Q[t[:, 0]], Q[t[:, 2]] - Q[t[:, 0]]); G = lambda t: np.cross(P[t[:, 1]] - P[t[:, 0]], P[t[:, 2]] - P[t[:, 0]]) * sg; ok = lambda t: np.sum(G(t) * N[t].sum(1), 1)
    for _ in range(12):
        flat = A2(T) <= 1e-10; bad = np.nonzero((ok(T) <= 0) | flat)[0]
        if not len(bad): return T
        own = {}
        for i, t in enumerate(T.tolist()):
            for a, b in ((0, 1), (1, 2), (2, 0)): own[t[a], t[b]] = i
        used, n = set(), 0
        for i in bad.tolist():
            if i in used: continue
            t = T[i]; l = np.linalg.norm(P[t] - P[np.roll(t, -1)], axis=1); best = None
            for j in np.argsort(-l).tolist():
                a, b, c = int(t[j]), int(t[(j + 1) % 3]), int(t[(j + 2) % 3]); o = own.get((b, a))
                if o is None or o in used or o == i: continue
                d = next(x for x in T[o].tolist() if x != a and x != b); new = np.array([[a, d, c], [d, b, c]])
                if (A2(new) > 1e-12).all():
                    v = ok(new); q = v.min()
                    if (flat[i] or q > min(ok(T[[i, o]]))) and (best is None or q > best[0]): best = q, o, new
            if best: T[i], T[best[1]] = best[2]; used |= {i, best[1]}; n += 1
        if not n: break
    f = np.linalg.norm(G(T), axis=1) / np.maximum(np.linalg.norm(P[T] - P[np.roll(T, -1, 1)], axis=2).max(1), 1e-9); return T[~((ok(T) <= 0) & (f < .0012))]


def gaps(T, R):
    """edges inside of a panel that have a triangle on one side only (0 = the skin is closed); R = its rims"""
    K = 2 ** 31; T = T.astype(np.int64); d = np.unique(np.concatenate([T[:, a] * K + T[:, b] for a, b in ((0, 1), (1, 2), (2, 0))])); r = np.concatenate([[a * K + np.roll(a, -1), np.roll(a, -1) * K + a] for a in map(np.asarray, R)], 1).reshape(-1); d = np.setdiff1d(d, r); return len(np.setdiff1d(d, d % K * K + d // K))


def align(Q, T, P, N, sg, err, rounds=16):
    """swaps diagonals until the edges run along the lines of equal normals, so that a mirrored line bends evenly instead of in teeth; err(a, b) = how far the edge a-b strays from the skin"""
    if len(T) < 2: return T
    T = T.copy(); K = len(Q); key = np.zeros(0, np.int64); val = np.zeros(0); A2 = lambda t: cross2(Q[t[:, 1]] - Q[t[:, 0]], Q[t[:, 2]] - Q[t[:, 0]]); G = lambda t: np.cross(P[t[:, 1]] - P[t[:, 0]], P[t[:, 2]] - P[t[:, 0]]) * sg; long = lambda t: np.linalg.norm(P[t] - P[np.roll(t, -1, 1)], axis=2).max(1)
    for _ in range(rounds):
        n = len(T); a, b, c = T.T.reshape(-1), T[:, [1, 2, 0]].T.reshape(-1), T[:, [2, 0, 1]].T.reshape(-1); f = np.tile(np.arange(n), 3); k = a.astype(np.int64) * K + b; o = np.argsort(k); w = b.astype(np.int64) * K + a; j = np.minimum(np.searchsorted(k[o], w), len(k) - 1); j = o[j]; e = np.nonzero((k[j] == w) & (a < b))[0]
        i, g, d = f[e], f[j[e]], c[j[e]]; a, b, c = a[e], b[e], c[e]; X, Y = np.stack([a, d, c], 1), np.stack([d, b, c], 1); gx, gy = G(X), G(Y); hx, hy = np.linalg.norm(gx, axis=1) / long(X), np.linalg.norm(gy, axis=1) / long(Y); H = np.linalg.norm(G(T), axis=1) / long(T)
        ok = (A2(X) > 1e-10) & (A2(Y) > 1e-10) & (np.sum(gx * N[X].sum(1), 1) > 0) & (np.sum(gy * N[Y].sum(1), 1) > 0) & (np.minimum(hx, hy) > np.minimum(.0015, .5 * np.minimum(H[i], H[g]))) & (c != d)
        i, g, a, b, c, d, X, Y = (q[ok] for q in (i, g, a, b, c, d, X, Y)); pair = lambda x, y: np.minimum(x, y).astype(np.int64) * K + np.maximum(x, y); u = np.setdiff1d(np.concatenate([pair(a, b), pair(c, d)]), key)
        if len(u): key = np.r_[key, u]; val = np.r_[val, err(u // K, u % K)]; z = np.argsort(key); key, val = key[z], val[z]
        if not len(a): break
        now, new = val[np.searchsorted(key, pair(a, b))], val[np.searchsorted(key, pair(c, d))]; gain = np.where(new < .93 * now, now ** 2 - new ** 2, 0); best = np.zeros(n); np.maximum.at(best, i, gain); np.maximum.at(best, g, gain); m = np.nonzero((gain > .004) & (gain >= best[i]) & (gain >= best[g]))[0]
        _, q = np.unique(i[m], return_index=True); m = m[q]; _, q = np.unique(g[m], return_index=True); m = m[q]; m = m[~np.isin(i[m], g[m])]
        if not len(m): break
        T[i[m]], T[g[m]] = X[m], Y[m]
    return T


class Shell:
    """F: object with solve(origins, directions, length, sign) and normal(points) (veh_car.Surface). The wall chart shoots horizontal rays outwards from a rounded rectangle (half width xc, front yf, rear yr) inside the body; its corners count as arcs of radius R"""
    def __init__(s, F, xc, yf, yr, R=.4, reach=1.5, ztop=3.0): s.F, s.xc, s.yf, s.yr, s.R, s.reach, s.ztop = F, xc, yf, yr, R, reach, ztop; s.t1 = xc; s.t2 = s.t1 + R * pi / 2; s.t3 = s.t2 + yf - yr; s.t4 = s.t3 + R * pi / 2; s.t5 = s.t4 + xc
    # chart coordinates
    def tf(s, x): return x                                          # on the front face
    def ts(s, y): return s.t2 + s.yf - y                            # on the side
    def tr(s, x): return s.t5 - x                                   # on the rear face
    def of(s, P):
        """plan position (outside of the inner rectangle) -> t"""
        P = np.asarray(P, float); x, y = P[..., 0], P[..., 1]; a = np.arctan2(np.maximum(x - s.xc, 0), np.maximum(y - s.yf, 0)); b = np.arctan2(np.maximum(s.yr - y, 0), np.maximum(x - s.xc, 0))
        return np.where(y > s.yf, np.where(x < s.xc, x, s.t1 + a * s.R), np.where(y < s.yr, np.where(x < s.xc, s.t5 - x, s.t3 + b * s.R), s.ts(y)))
    def ray(s, t):
        t = np.asarray(t, float); a = np.clip((t - s.t1) / s.R, 0, pi / 2); b = np.clip((t - s.t3) / s.R, 0, pi / 2); ang = pi / 2 - a - b; d = np.stack([np.cos(ang), np.sin(ang)], -1); o = np.stack([np.where(t < s.t1, t, np.where(t > s.t4, s.t5 - t, s.xc)), np.clip(s.yf - (t - s.t2), s.yr, s.yf)], -1); return o, d
    def pos(s, ch, uv):
        """points of the surface from chart coordinates"""
        uv = np.asarray(uv, float).reshape(-1, 2); n = len(uv)
        if ch == "w": o, d = s.ray(uv[:, 0]); return s.F.solve(np.c_[o, uv[:, 1]], np.c_[d, np.zeros(n)], s.reach, 1)
        return s.F.solve(np.c_[uv, np.full(n, s.ztop)], np.tile((0, 0, -1.), (n, 1)), s.ztop - .1, -1)
    def nrm(s, P): return s.F.normal(P)
    def eval(s, ch, uv): P = s.pos(ch, uv); return P, s.nrm(P)
    def on(s, ch, uv, off=0.0): P, N = s.eval(ch, uv); return P + N * off

    # ---- adaptive points
    def points(s, ch, box, tol=6e-4, ang=2.5, big=.22, small=.004, levels=12, k=1.0):
        """corner points of rectangles that are split (across the direction of the larger error) until the surface is flat enough inside"""
        u0, v0, u1, v1 = box; nu, nv = max(1, int((u1 - u0) / big)), max(1, int((v1 - v0) / big)); U, V = np.meshgrid(np.linspace(u0, u1, nu + 1), np.linspace(v0, v1, nv + 1), indexing="ij"); C = np.stack([U[:-1, :-1], V[:-1, :-1], U[1:, 1:], V[1:, 1:]], -1).reshape(-1, 4); done = []; an = rad(ang)
        for _ in range(levels):
            if not len(C): break
            m = (C[:, :2] + C[:, 2:]) / 2; a, b, c, d = C.T; g = np.stack([np.stack(p, 1) for p in ((a, b), (m[:, 0], b), (c, b), (a, m[:, 1]), (m[:, 0], m[:, 1]), (c, m[:, 1]), (a, d), (m[:, 0], d), (c, d))], 1); P, N = s.eval(ch, g.reshape(-1, 2)); P, N = P.reshape(-1, 9, 3), N.reshape(-1, 9, 3)
            def err(tr):
                e = 0
                for i, j, l in tr: q = (P[:, i] + P[:, l]) / 2; n = unit(N[:, i] + N[:, l]); dn = np.arccos(np.clip(np.sum(n * N[:, j], 1), -1, 1)); dp = np.abs(np.sum((P[:, j] - q) * n, 1)); e = np.maximum(e, np.maximum(dp / tol, dn / an))
                return e
            eu, ev = err(((0, 1, 2), (3, 4, 5), (6, 7, 8))), err(((0, 3, 6), (1, 4, 7), (2, 5, 8))); su, sv = C[:, 2] - C[:, 0] > small * 2, C[:, 3] - C[:, 1] > small * 2; eu, ev = np.where(su, eu, 0), np.where(sv, ev, 0); sp = np.maximum(eu, ev) > 1; done.append(C[~sp]); C = C[sp]; hu = (eu > ev)[sp]; m = m[sp]
            A, B = C.copy(), C.copy(); A[hu, 2] = B[hu, 0] = m[hu, 0]; A[~hu, 3] = B[~hu, 1] = m[~hu, 1]; C = np.concatenate([A, B])
        C = np.concatenate(done + [C]); Q = np.concatenate([C[:, [0, 1]], C[:, [2, 1]], C[:, [0, 3]], C[:, [2, 3]]]); return np.unique(np.round(Q, 6), axis=0)

    def along(s, ch, at, L, fix, tol, bend=5.0, ang=None, lmax=.35, step=.0025, short=.005):
        """points on a curve at(d), 0 <= d <= L, between the fixed places `fix` (sorted, first 0, last L): no piece turns by more than `bend` degrees or leaves the curve by more than `tol` (pieces shorter
        than `short` are not split), ang = the same for the normals. The pieces are longer where the curve is straighter"""
        n = max(16, int(L / step)); d = np.linspace(0, L, n + 1); P, N = s.eval(ch, at(d)); e = np.diff(P, axis=0); l = np.maximum(np.linalg.norm(e, axis=1), 1e-9); u = e / l[:, None]; w = np.r_[0, np.arccos(np.clip(np.sum(u[1:] * u[:-1], 1), -1, 1)), 0]
        for f in fix: w[max(0, int(round(f / L * n)) - 1):int(round(f / L * n)) + 2] *= .5 if f in (0, L) else 1
        for f in fix[1:-1]:                                         # a corner is a point anyway
            i = int(round(f / L * n)); j = slice(max(0, i - 1), i + 2)
            if w[j].max() > rad(14): w[j] = 0
        g = np.ones(9) / 9; k = np.convolve(np.pad((w[:-1] + w[1:]) / 2, 4, mode="edge"), g, "valid") / l; q = np.maximum(np.sqrt(k / (8 * tol)), np.minimum(k / rad(bend), 1 / short)); q = np.maximum(q, 1 / lmax)
        if ang: a = np.arccos(np.clip(np.sum(N[1:] * N[:-1], 1), -1, 1)); q = np.maximum(q, np.minimum(np.convolve(np.pad(a, 4, mode="edge"), g, "valid") / l / rad(ang), 1 / short))
        c = np.r_[0, np.cumsum(q * l)]; out = []
        for a, b in zip(fix[:-1], fix[1:]): ca, cb = np.interp([a, b], d, c); m = max(1, int(np.ceil(cb - ca - .15))); out += np.interp(ca + (cb - ca) * np.arange(m) / m, c, d).tolist()
        return np.array(out)

    def ring(s, ch, c, h, tol, ang=8.0, lmax=.25, bend=None):
        """chart polyline (closed) -> points that are close enough together for the surface"""
        if bend:
            c = np.asarray(c, float); e = np.roll(c, -1, 0) - c; l = np.linalg.norm(e, axis=1); c, e, l = c[l > 1e-7], e[l > 1e-7], l[l > 1e-7]; u = e / l[:, None]; turn = np.arccos(np.clip(np.sum(u * np.roll(u, 1, 0), 1), -1, 1)); a0 = int(np.argmax(turn)); c, turn, l = np.roll(c, -a0, 0), np.roll(turn, -a0), np.roll(l, -a0); st = np.r_[0, np.cumsum(l)]; L = st[-1]; at = lambda d: np.stack([np.interp(d, st, np.r_[c[:, k], c[0, k]]) for k in (0, 1)], 1); fix = [0.0, *st[1:-1][turn[1:] > rad(14)].tolist(), L]
            q = s.along(ch, at, L, fix, tol, bend, ang, lmax); return at(q if len(q) > 2 else np.array([0, L / 3, 2 * L / 3]))
        c = np.asarray(c, float); n = len(c); e = np.roll(c, -1, 0) - c; k = np.maximum(1, np.ceil(np.linalg.norm(e, axis=1) / h).astype(int)); D = np.concatenate([c[i] + e[i] * (np.arange(k[i]) / k[i])[:, None] for i in range(n)]); st = np.r_[0, np.cumsum(k)][:-1]; u = unit(e); turn = np.arccos(np.clip(np.sum(u * np.roll(u, 1, 0), 1), -1, 1)); fix = sorted(st[turn > rad(9)].tolist())
        if len(D) < 5: return D
        P, N = s.eval(ch, D); m = len(D); fix = fix if len(fix) > 1 else sorted({0, m // 2, *fix}); keep = set(fix); X = np.concatenate([D, D[:1]]); P, N = np.concatenate([P, P]), np.concatenate([N, N]); st = [(a, b) for a, b in zip(fix, fix[1:] + [fix[0] + m])]
        while st:
            a, b = st.pop()
            if b - a < 2: continue
            i = np.arange(a + 1, b); d = P[b] - P[a]; l = np.linalg.norm(d); w = np.clip((P[i] - P[a]) @ d / max(l * l, 1e-12), 0, 1); q = np.linalg.norm(P[i] - P[a] - w[:, None] * d, axis=1); nn = unit(N[a] * (1 - w[:, None]) + N[b] * w[:, None]); dn = np.arccos(np.clip(np.sum(nn * N[i], 1), -1, 1)); er = np.maximum(q / tol, dn / rad(ang))
            if er.max() > 1 or l > lmax: j = int(i[np.argmax(er)]) if er.max() > 1 else (a + b) // 2; keep.add(j % m); st += [(a, j), (j, b)]
        return D[sorted(keep)]

    def lring(s, lat, c, tol, step=.02):
        """closed chart polyline -> points at its corners, where it crosses the mesh lines and where the surface needs them"""
        c = np.asarray(c, float); e = np.roll(c, -1, 0) - c; l = np.linalg.norm(e, axis=1); c, e, l = c[l > 1e-7], e[l > 1e-7], l[l > 1e-7]; u = e / l[:, None]; turn = np.arccos(np.clip(np.sum(u * np.roll(u, 1, 0), 1), -1, 1)); st = np.r_[0, np.cumsum(l)]; L = st[-1]; at = lambda d: np.stack([np.interp(d, st, np.r_[c[:, k], c[0, k]]) for k in (0, 1)], 1); cor = st[:-1][turn > rad(14)]; d = np.unique(np.r_[np.linspace(0, L, max(8, int(L / step)) + 1)[:-1], st[:-1]]); w = lat.uv(at(np.r_[d, L])); X = []
        for k in (0, 1):
            f = w[:, k]; a, b = f[:-1], f[1:]; lo, hi = np.minimum(a, b), np.maximum(a, b); n = np.ceil(lo - 1e-9); ok = (n <= hi) & (hi - lo > 1e-9)
            while ok.any(): i = np.nonzero(ok)[0]; g = (n[i] - a[i]) / (b[i] - a[i]); X.append((d[i] + g * (np.r_[d, L][i + 1] - d[i])) % L); n = n + 1; ok = (n <= hi) & (hi - lo > 1e-9)
        X = np.sort(np.concatenate(X)) if X else np.zeros(0); fix = np.sort(cor) if len(cor) else np.array([0.]); D = [(q, True) for q in fix] + [(q, False) for q in X]; D.sort(); W = lat.uv(at(np.array([q for q, _ in D]))); out = []
        for i, (q, f) in enumerate(D):                              # thin out crossings that lie close together
            near = lambda j: np.linalg.norm(W[i] - W[j])
            if f or ((not out or near(out[-1]) > .34) and all(near(j) > .34 for j in (np.nonzero([g for _, g in D])[0] if len(cor) else [0]) if abs(j - i) < 14 or abs(j - i) > len(D) - 14)): out.append(i)
        q = [D[i][0] for i in out]; q = q if len(q) > 2 else sorted({*q, L / 3, 2 * L / 3, 0.}); Q = []
        if lat.bend: q0 = q[0]; return at((s.along(lat.ch, lambda d: at((d + q0) % L), L, [*(x - q0 for x in q), L], lat.edge, lat.bend, lat.turn) + q0) % L)
        for a, b in zip(q, q[1:] + [q[0] + L]):                     # accuracy of the edge itself
            Q.append(a); t = np.linspace(a, b, 9)[1:-1]; P = s.pos(s_ch := lat.ch, at(np.r_[a, t, b] % L)); g = P[-1] - P[0]; l2 = max(float(g @ g), 1e-14); f = np.clip((P[1:-1] - P[0]) @ g / l2, 0, 1); er = np.linalg.norm(P[1:-1] - P[0] - f[:, None] * g, axis=1).max(); n = int(np.ceil(np.sqrt(er / tol))) if er > tol else 1; Q += [a + (b - a) * j / n for j in range(1, min(n, 8))]
        return at(np.array(Q) % L)

    def stray(s, ch, Q, P, N, a, b):
        """error of the edges a-b at their middle: degrees between interpolated and true normal, plus one degree per 1.5 mm from the skin"""
        P1, N1 = s.eval(ch, (Q[a] + Q[b]) / 2); return np.degrees(np.arccos(np.clip(np.sum(unit(N[a] + N[b]) * N1, 1), -1, 1))) + np.linalg.norm(P1 - (P[a] + P[b]) / 2, axis=1) / .0015

    def lmesh(s, lat, p, tol):
        """polygon -> chart points, triangles, rings; the inside consists of the crossings of the mesh lines"""
        p = shapely.geometry.polygon.orient(p.simplify(5e-5), 1); R = [s.lring(lat, np.array(q.coords)[:-1], tol) for q in [p.exterior, *p.interiors]]; R = [r for r in R if len(r) > 2]; G, I = lat.nodes(); ok = shapely.contains_xy(p, G[:, 0], G[:, 1]); G, I = G[ok], I[ok]; sk = np.array([[1, .0], [.03, 1.0]])
        W = [lat.uv(r) for r in R]; E = shapely.MultiLineString([np.r_[w, w[:1]] for w in W])
        if len(G): ok = shapely.distance(shapely.points(I), E) > .30; G, I = G[ok], I[ok]
        def fill(R, W, G, I):
            for t in range(16):
                Q, U = np.concatenate([*R, G]), np.concatenate([*W, I]) @ sk; T = np.array([[0, 1, 2]]) if len(Q) == 3 else Delaunay(U, qhull_options="QJ Pp" if len(Q) < 5 else "Qbb Qc Qz Q12").simplices; o = np.cumsum([0] + [len(r) for r in R]); T, there = force(U, T, np.concatenate([np.stack([np.arange(a, b), np.r_[np.arange(a + 1, b), a]], 1) for a, b in zip(o[:-1], o[1:])])); bad = False; NR = []
                for r, a, b in zip(R, o[:-1], o[1:]):               # an edge that still is not there (two outlines touch) is split, down to 1.5 mm
                    miss = ~there[a:b] & (np.linalg.norm(np.roll(r, -1, 0) - r, axis=1) > .0015)
                    if miss.any(): bad = True; m = (r + np.roll(r, -1, 0)) / 2; NR.append(np.concatenate([[x, y] if z else [x] for x, y, z in zip(r, m, miss)]))
                    else: NR.append(r)
                if bad and t < 15: R = NR; W = [lat.uv(r) for r in R]; continue
                A, B, C = U[T[:, 0]], U[T[:, 1]], U[T[:, 2]]; ar = cross2(B - A, C - A); c = (A + B + C) / 3; k = Polygon(W[0] @ sk, [w @ sk for w in W[1:]]); k = k if k.is_valid else k.buffer(0); T = np.where((ar >= 0)[:, None], T, T[:, ::-1])[(np.abs(ar) > 1e-9) & shapely.contains_xy(k, c[:, 0], c[:, 1])]; A, B, C = Q[T[:, 0]], Q[T[:, 1]], Q[T[:, 2]]; ar = cross2(B - A, C - A); turn = np.sum(ar) < 0; T = T[:, ::-1] if turn else T; flat = (-ar if turn else ar) <= 1e-10; o = np.cumsum([0] + [len(r) for r in R])      # all triangles keep the sense they have on the mesh lines; flat = three points on (nearly) one line of the chart: no area there, but one on the curved skin; mend() swaps them away
                # triangles that face the wrong way in space (long and thin, where the chart sees the surface at a flat angle): split their longest edge, drop what stays thin
                P, N = s.eval(lat.ch, Q); f = np.cross(P[T[:, 1]] - P[T[:, 0]], P[T[:, 2]] - P[T[:, 0]]) * (-1 if lat.ch == "w" else 1); E3 = np.linalg.norm(P[T] - P[np.roll(T, -1, 1)], axis=2); hgt = np.linalg.norm(f, axis=1) / np.maximum(E3.max(1), 1e-9); fl = (np.sum(f * N[T].sum(1), 1) <= 0) & ~flat; w = np.nonzero(fl & (hgt > 2 * tol))[0]
                if not len(w) or t > 6:
                    T = mend(Q, T, P, N, -1 if lat.ch == "w" else 1)
                    if lat.fine: T = align(Q, T, P, N, -1 if lat.ch == "w" else 1, lambda a, b: s.stray(lat.ch, Q, P, N, a, b))
                    break
                add = [{} for _ in R]; new = []
                for q in w:
                    j = int(np.argmax(E3[q])); a, b = sorted((int(T[q, j]), int(T[q, (j + 1) % 3]))); i = int(np.searchsorted(o, a, "right")) - 1
                    if i < len(R) and b < o[i + 1] and (b - a == 1 or (a == o[i] and b == o[i + 1] - 1)): add[i][(a if b - a == 1 else b) - o[i]] = (Q[a] + Q[b]) / 2
                    else:                                           # beside the edge, away from the third corner: three points on one line of the chart would leave a hole in the curved skin
                        e = Q[b] - Q[a]; m = (Q[a] + Q[b]) / 2; h = m + np.array((-e[1], e[0])) * (.01 if cross2(e, Q[int(T[q, (j + 2) % 3])] - Q[a]) <= 0 else -.01); new.append(h if shapely.contains_xy(p, *h) else m)
                R = [np.array([z for x, y in enumerate(r) for z in ([y, d[x]] if x in d else [y])]) for r, d in zip(R, add)]; W = [lat.uv(r) for r in R]
                if new: new = np.unique(np.round(new, 6), axis=0); G = np.concatenate([G, new]); I = np.concatenate([I, lat.uv(new)])
            return Q, T, o, R, W, G, I
        Q, T, o, R, W, G, I = fill(R, W, G, I)
        if lat.fine:                                                # more points where the normals between the corners stray from the true ones (creases, pressed edges)
            thr, small, rounds, off, shift, low = (*lat.fine, 0, 1)[:6]      # shift: a mirrored line may move by so many metres on the panel; flat panels therefore need better normals than bends (down to low x thr)
            for _ in range(rounds):
                P, N = s.eval(lat.ch, Q); e = np.sort(np.concatenate([T[:, [0, 1]], T[:, [1, 2]], T[:, [2, 0]]]), 1); u, inv, cnt = np.unique(e, axis=0, return_inverse=True, return_counts=True); inv = inv.reshape(3, -1); m = (Q[u[:, 0]] + Q[u[:, 1]]) / 2; er = np.degrees(np.arccos(np.clip(np.sum(unit(N[u[:, 0]] + N[u[:, 1]]) * s.eval(lat.ch, m)[1], 1), -1, 1))); l = np.linalg.norm(P[u[:, 0]] - P[u[:, 1]], axis=1); er *= np.where(P[u[:, 0], 2] + P[u[:, 1], 2] < 2 * lat.dull, .4, 1) * np.clip(l / .035, .3, 1)
                if shift: be = np.degrees(np.arccos(np.clip(np.sum(N[u[:, 0]] * N[u[:, 1]], 1), -1, 1))) / np.maximum(l, 1e-6); bt = be[inv].max(0); bo = np.zeros(len(u)); np.maximum.at(bo, inv.reshape(-1), np.tile(bt, 3)); er /= np.clip(bo * shift / thr, low, 1)
                er = np.maximum(er, thr * 1.01 * (np.linalg.norm(s.pos(lat.ch, m) - (P[u[:, 0]] + P[u[:, 1]]) / 2, axis=1) > off * np.where(P[u[:, 0], 2] + P[u[:, 1], 2] < 2 * lat.dull, 2, 1)))      # and where the face itself strays from the skin
                for x0, z0, x1, z1 in lat.calm: er[(m[:, 0] > x0) & (m[:, 0] < x1) & (m[:, 1] > z0) & (m[:, 1] < z1)] *= .5      # pressed recesses
                er[(cnt < 2) | (l < small)] = 0        # small features may be coarser than large smooth faces
                w = np.argmax(er[inv], 0); j = np.unique(inv[w, np.arange(len(w))][er[inv].max(0) > thr])
                if not len(j): break
                new = m[j]; G = np.concatenate([G, new]) if len(G) else new; I = np.concatenate([I, lat.uv(new)]) if len(I) else lat.uv(new); Q, T, o, R, W, G, I = fill(R, W, G, I)
        return Q, T, [np.arange(a, b) for a, b in zip(o[:-1], o[1:])]

    def mesh(s, ch, p, pts, h=.03, tol=6e-4, margin=.4, k=2.0, ang=8.0, lmax=.25, bend=None):
        """polygon with holes -> chart points, triangles (CCW in the chart) and rings of boundary indices"""
        p = shapely.geometry.polygon.orient(p.simplify(5e-5), 1); R = [s.ring(ch, np.array(q.coords)[:-1], h, tol, ang, lmax, bend) for q in [p.exterior, *p.interiors]]; R = [r for r in R if len(r) > 2]; S = np.array([1, k]) if ch == "w" else np.array([1.5, 1])
        if len(pts):
            ins = pts[shapely.contains_xy(p, pts[:, 0], pts[:, 1])]; A = np.concatenate([r for r in R]); B = np.concatenate([np.roll(r, -1, 0) for r in R]); A, B = A * S, B * S
            if len(ins): # keep out of the circles over the boundary edges, so that these edges become part of the triangulation
                q = ins * S; c, rr = (A + B) / 2, np.linalg.norm(A - B, axis=1) / 2; ok = np.ones(len(q), bool)
                for i in range(0, len(q), 400): dd = np.linalg.norm(q[i:i + 400, None] - c[None], axis=2); ok[i:i + 400] = (dd > rr[None] * 1.02 + margin * .006).all(1)
                pts = ins[ok]
            else: pts = ins
        for _ in range(9):
            Q = np.concatenate([*R, pts]) if len(pts) else np.concatenate(R); T = np.array([[0, 1, 2]]) if len(Q) == 3 else Delaunay(Q * S, qhull_options="QJ Pp" if len(Q) < 5 else "Qbb Qc Qz Q12").simplices; o = np.cumsum([0] + [len(r) for r in R]); T, there = force(Q * S, T, np.concatenate([np.stack([np.arange(a, b), np.r_[np.arange(a + 1, b), a]], 1) for a, b in zip(o[:-1], o[1:])])); bad = False; NR = []
            for r, a, b in zip(R, o[:-1], o[1:]):
                miss = ~there[a:b]
                if miss.any(): bad = True; m = (r + np.roll(r, -1, 0)) / 2; NR.append(np.concatenate([[x, y] if z else [x] for x, y, z in zip(r, m, miss)]))
                else: NR.append(r)
            if not bad or _ == 8: break
            R = NR
        A, B, C = Q[T[:, 0]], Q[T[:, 1]], Q[T[:, 2]]; ar = (B - A)[:, 0] * (C - A)[:, 1] - (B - A)[:, 1] * (C - A)[:, 0]; c = (A + B + C) / 3; flat = np.abs(ar) <= 1e-10; ok = flat | shapely.contains_xy(p, c[:, 0], c[:, 1]); T = np.where((ar > -1e-10)[:, None], T, T[:, ::-1])[ok]; o = np.cumsum([0] + [len(r) for r in R])
        if flat.any(): P, N = s.eval(ch, Q); T = mend(Q, T, P, N, -1 if ch == "w" else 1); T = T[np.abs(cross2(Q[T[:, 1]] - Q[T[:, 0]], Q[T[:, 2]] - Q[T[:, 0]])) > 1e-10]
        return Q, T, [np.arange(a, b) for a, b in zip(o[:-1], o[1:])]

    def skin(s, k, ch, g, m, pts=None, off=0.0, lip=None, lipm=None, open_=None, flip=False, tint=None, h=.03, tol=6e-4, ang=8.0, lmax=.25, out=False, bend=None):
        """panel(s) g (shapely, chart coordinates) of material m, `off` metres above the surface. lip = (r, d): edge rounded with r and turned in by d; open_(uv of edge middles) -> edges that stay open; out = rim stands up from the surface below (raised part)"""
        for p in polys(g):
            Q, T, R = s.lmesh(pts, p, tol) if isinstance(pts, Lattice) else s.mesh(ch, p, np.zeros((0, 2)) if pts is None else pts, h, tol, ang=ang, lmax=lmax, bend=bend); k.gaps += gaps(T, R) if len(T) else 0; P, N = s.eval(ch, Q); P = P + N * off; fl = (ch == "w") != flip    # the wall chart is left-handed seen from outside
            k.raw(m, P, -N if flip else N, T[:, ::-1] if fl else T, uv=Q, tint=tint)
            if lip is None: continue
            r, d = lip
            for a in R:
                b = np.roll(a, -1); go = np.ones(len(a), bool) if open_ is None else ~open_((Q[a] + Q[b]) / 2); A = P[a]; nn = N[a] * (-1 if flip else 1); e = unit(P[b] - A); pe = np.roll(e, 1, 0); si = np.cross(unit(e + pe), nn) * (1 if ch == "t" else -1); si = unit(si - nn * np.sum(si * nn, 1)[:, None]); co = np.clip(np.sum(unit(e + pe) * e, 1), .5, 1)[:, None]; B = A + si * r / co - nn * r; C = B - nn * d; n = len(a); i = np.arange(n); j = np.roll(i, -1); i, j = i[go], j[go]
                if not len(i): continue
                V = np.concatenate([A, C]); NN = np.concatenate([nn, unit(si + nn * .25)]); F = np.concatenate([np.stack([i, i + n, j + n], 1), np.stack([i, j + n, j], 1)]); k.raw(lipm or m, V, NN, F[:, ::-1] if (ch == "w") != flip else F, tint=tint)
        return s

    def strip(s, k, ch, line, w, m, off, h=.04, tol=8e-4, tint=None, lmax=.3, ang=8.0):
        """band of width w along a chart polyline, `off` above the surface"""
        c = np.asarray(line, float); e = np.diff(c, axis=0); n = np.maximum(1, np.ceil(np.linalg.norm(e, axis=1) / h).astype(int)); D = np.concatenate([c[i] + e[i] * (np.arange(n[i]) / n[i])[:, None] for i in range(len(e))] + [c[-1:]]); P, N = s.eval(ch, D); keep = {0, len(D) - 1}; st = [(0, len(D) - 1)]
        while st:
            a, b = st.pop()
            if b - a < 2: continue
            i = np.arange(a + 1, b); d = P[b] - P[a]; l = np.linalg.norm(d); v = np.clip((P[i] - P[a]) @ d / max(l * l, 1e-12), 0, 1); q = np.linalg.norm(P[i] - P[a] - v[:, None] * d, axis=1)
            if q.max() > tol or l > lmax: j = int(i[np.argmax(q)]) if q.max() > tol else (a + b) // 2; keep.add(j); st += [(a, j), (j, b)]
        i = sorted(keep); D = D[i]; t = unit(np.gradient(D, axis=0)); o = np.stack([-t[:, 1], t[:, 0]], 1) * w / 2; X = np.concatenate([D + o, D - o]); P, N = s.eval(ch, X); P = P + N * off; n = len(D); a = np.arange(n - 1); F = np.concatenate([np.stack([a, a + n, a + n + 1], 1), np.stack([a, a + n + 1, a + 1], 1)]); k.raw(m, P, N, F[:, ::-1] if ch == "w" else F, uv=X, tint=tint); return s


# ------------------------------------------------------------------ export
SKIN = ("car_paint", "bus_", "veh_box", "veh_tipper_grey", "veh_crane", "alu_")          # light outer skins


def bake(k, foot, rays=40, maxd=1.0, skip=("glass", "veh_lens")):
    """ambient occlusion of all nodes together"""
    M = [(n, m, q) for n in k.nodes for m, q in k.merged(n).items()]; opa = [q for n in k.nodes for m, L in k.nodes[n].b.items() if not m.startswith(skip) and not (k.L and m == "veh_gap") for q in L if not q["small"]]          # joints are bands on the paint from LOD1 on
    if not opa: return M
    o = np.cumsum([0] + [len(q["P"]) for q in opa[:-1]]); V = np.concatenate([q["P"] for q in opa]); I = np.concatenate([q["I"] + a for q, a in zip(opa, o)])
    for n, m, q in M:
        need = np.isnan(q["ao"])
        if m.startswith(skip): q["ao"][need] = 1; continue
        if need.any(): q["ao"][need] = np.clip(occlusion(q["P"][need], q["N"][need], V, I, rays, maxd, foot), .03, 1)
        if need.any() and m.startswith(SKIN): spread(q, need, lambda P, N: np.clip(occlusion(P, N, V, I, rays, maxd, foot), .03, 1), (.03, .05, .10)[min(k.L, 2)])
        if k.L > 1: q["ao"][:] = .45 + .55 * q["ao"]                # few corners stand for large faces there: softer
    return M


def spread(q, need, shade, size, diff=.12, own=2e-4):
    """occlusion is stored per corner: where the edge of a panel lies under a frame, a large face would carry the dark corner far over the panel. Corners of faces longer than `size` whose values differ by more than `diff`
    get the mean of the faces around them (each measured at a point a third of the way in, weighted by area; the corner itself counts as `own` m2)"""
    P, N, T, a = q["P"], q["N"], q["I"], q["ao"]; X = P[T]; e = np.linalg.norm(X - np.roll(X, 1, 1), axis=2).max(1); s = (np.ptp(a[T], axis=1) > diff) & (e > size)
    if not s.any(): return
    key = np.unique(np.round(P * 1e5).astype(np.int64), axis=0, return_inverse=True)[1].reshape(-1); hit = np.zeros(key.max() + 1, bool); hit[key[T[s]]] = True; c = hit[key[T]] & need[T]; f, j = np.nonzero(c)      # every corner that sits at one of these places
    w = np.full((len(f), 3), .2); w[np.arange(len(f)), j] = .6; R = np.einsum("ij,ijk->ik", w, P[T[f]]); D = unit(np.einsum("ij,ijk->ik", w, N[T[f]])); m = shade(R, D); area = np.linalg.norm(np.cross(X[f, 1] - X[f, 0], X[f, 2] - X[f, 0]), axis=1) / 2; v = T[f, j]
    # corners with the same place and nearly the same normal belong together, those across a sharp edge do not
    k2 = np.unique(np.c_[key[v], np.round(N[v] * 200)].astype(np.int64), axis=0, return_inverse=True)[1].reshape(-1); up, dn = np.bincount(k2, area * m), np.bincount(k2, area); n = np.bincount(k2); a0 = np.bincount(k2, a[v]) / n; a[v] = ((own * a0 + up) / (own + dn))[k2]


def weld(q):
    """merge identical vertices, drop empty and needle triangles, repair normals without length"""
    P, N, I = q["P"], q["N"], q["I"]; fn = np.cross(P[I[:, 1]] - P[I[:, 0]], P[I[:, 2]] - P[I[:, 0]]); ar = np.linalg.norm(fn, axis=1); fn = fn / np.maximum(ar, 1e-20)[:, None]; flip = np.einsum("ij,ij->i", fn, N[I].sum(1)) < 0; ok = (ar > 4e-9) & ~(flip & (ar < 4e-6)); I, fn = I[ok], fn[ok]; N = N.copy(); l = np.linalg.norm(N, axis=1); bad = ~(l > .5)
    if bad.any():
        for c in range(3): m = bad[I[:, c]]; N[I[m, c]] = fn[m]
    N = N / np.maximum(np.linalg.norm(N, axis=1), 1e-12)[:, None]; X = np.c_[np.round(P * 1e5), np.round(N * 900), np.round(q["uv"] * 4e3), np.round(q["t"] * 255), np.round(q["ao"] * 128)[:, None]].astype(np.int64); u = np.unique(I); _, f, inv = np.unique(X[u], axis=0, return_index=True, return_inverse=True); inv = inv.reshape(-1); re = np.full(len(X), -1); re[u] = inv; I = re[I]; I = I[(I[:, 0] != I[:, 1]) & (I[:, 1] != I[:, 2]) & (I[:, 0] != I[:, 2])]; f = u[f]; return dict(P=P[f], N=N[f], uv=q["uv"][f], t=q["t"][f], ao=q["ao"][f], I=I)


class Glb:
    def __init__(s): s.j = dict(asset=dict(version="2.0", generator="status vehicles"), scene=0, scenes=[dict(nodes=[])], nodes=[], meshes=[], materials=[], accessors=[], bufferViews=[], buffers=[]); s.bin = bytearray(); s.mats = {}
    def acc(s, a, t, ct, target, mm=False, norm=False):
        while len(s.bin) % 4: s.bin.append(0)
        o = len(s.bin); s.bin += a.tobytes(); s.j["bufferViews"].append(dict(buffer=0, byteOffset=o, byteLength=a.nbytes, target=target)); d = dict(bufferView=len(s.j["bufferViews"]) - 1, componentType=ct, count=len(a) if t != "SCALAR" else a.size, type=t)
        if mm: d["min"], d["max"] = a.min(0).tolist(), a.max(0).tolist()
        if norm: d["normalized"] = True
        s.j["accessors"].append(d); return len(s.j["accessors"]) - 1
    def mat(s, m):
        if m not in s.mats:
            d = MAT.get(m, {"color": "#ff00ff"}); s.mats[m] = len(s.j["materials"]); e = dict(name=m, pbrMetallicRoughness=dict(baseColorFactor=[*[round(x, 4) for x in srgb(d.get("color", "#cccccc"))], 1], metallicFactor=d.get("metal", 0), roughnessFactor=d.get("rough", .7)))
            if d.get("emit"): e["emissiveFactor"] = [round(x, 4) for x in srgb(d["emit"]["color"])]
            s.j["materials"].append(e)
        return s.mats[m]
    def node(s, name, parent=None, at=None, prims=None, extras=None, base=(0, 0, 0)):
        """at = origin of the node, base = origin of its parent, both in the vehicle's frame"""
        n = dict(name=name); y = lambda p: [round(float(v), 6) for v in (p[0], p[2], -p[1])]
        if at is not None and np.abs(np.subtract(at, base)).max() > 0: n["translation"] = y(np.subtract(at, base))
        if extras: n["extras"] = extras
        if prims:
            L = []
            for m, q in prims:
                P, N = q["P"] - (0 if at is None else at), q["N"]; P, N = np.stack([P[:, 0], P[:, 2], -P[:, 1]], 1).astype("<f4"), np.stack([N[:, 0], N[:, 2], -N[:, 1]], 1).astype("<f4"); C = np.round(np.clip(np.c_[q["t"], q["ao"]], 0, 1) * 255).astype(np.uint8); I = q["I"].astype("<u2" if len(P) < 65535 else "<u4")
                L.append(dict(attributes=dict(POSITION=s.acc(P, "VEC3", 5126, 34962, True), NORMAL=s.acc(N, "VEC3", 5126, 34962), TEXCOORD_0=s.acc(q["uv"].astype("<f4"), "VEC2", 5126, 34962), COLOR_0=s.acc(C, "VEC4", 5121, 34962, norm=True)), indices=s.acc(I.reshape(-1), "SCALAR", 5123 if I.dtype == "<u2" else 5125, 34963), material=s.mat(m)))
            s.j["meshes"].append(dict(name=name, primitives=L)); n["mesh"] = len(s.j["meshes"]) - 1
        s.j["nodes"].append(n); i = len(s.j["nodes"]) - 1; (s.j["scenes"][0]["nodes"] if parent is None else s.j["nodes"][parent].setdefault("children", [])).append(i); return i
    def save(s, path):
        while len(s.bin) % 4: s.bin.append(0)
        s.j["buffers"] = [dict(byteLength=len(s.bin))]; t = json.dumps(s.j, separators=(",", ":"), ensure_ascii=False).encode(); t += b" " * (-len(t) % 4); path = Path(path); path.parent.mkdir(parents=True, exist_ok=True); tmp = path.with_suffix(f".{os.getpid()}.tmp"); tmp.write_bytes(struct.pack("<4sII", b"glTF", 2, 28 + len(t) + len(s.bin)) + struct.pack("<I4s", len(t), b"JSON") + t + struct.pack("<I4s", len(s.bin), b"BIN\0") + bytes(s.bin)); os.replace(tmp, path); return path.stat().st_size


def _mats():
    m = json.loads((ROOT / "data/materials.json").read_text()); f = ROOT / "data/materials.d/vehicles.json"
    if f.exists(): m = {**{k: v for k, v in json.loads(f.read_text()).items() if k[0] != "_"}, **m}
    return m
MAT = _mats()
