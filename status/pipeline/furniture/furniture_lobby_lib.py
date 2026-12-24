"""Mesh toolkit of the lobby furniture team: numpy mesh pieces -> LOD0..2 GLB (CONTRACT.md section 4).

    from furniture_lobby_lib import *
    def build(L):                      # L = 0, 1, 2 -> list of pieces for that LOD
        return [lathe([(0, .3), (.2, .3), (.2, 0)], (48, 24, 10)[L], "travertine")]
    make("lobby_table_x", build)       # measures, bakes vertex AO, writes GLB + data/furniture.d/furniture_lobby.json

Metres, z up, front = +y. A Piece is a triangle soup with welded positions, per-corner UVs in metres, one material id and
a smoothing angle; normals are area weighted (weighted-normal look on bevels). Vertex colour: rgb tint (linear), a = AO.
"""
import fcntl, json, math, os, sys, tempfile, time, zlib
from pathlib import Path
import numpy as np
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
import mapbox_earcut as earcut
from shapely.geometry import Polygon, MultiPolygon, LineString, Point, box as sbox
from shapely import affinity
from shapely.ops import unary_union
from meshkit import Kit

ROOT = Path(__file__).resolve().parents[2]
TEAM = "furniture_lobby"
OUT = ROOT / "assets/furniture"
SCRATCH = Path(os.environ.get("SCRATCH") or tempfile.gettempdir()) / TEAM
MATS = json.loads((ROOT / "data/materials.json").read_text())
GRAIN = "v"            # texture axis of the wood grain in the project's wood sets
TAU = 2 * math.pi


def rng(key):
    """deterministic random generator from a name"""
    return np.random.default_rng(zlib.crc32(str(key).encode()))


def norm(v):
    v = np.asarray(v, float); n = np.linalg.norm(v, axis=-1, keepdims=True); return v / np.where(n < 1e-12, 1, n)


def lin(h):
    """'#rrggbb' -> linear rgb"""
    if not isinstance(h, str): return np.asarray(h, float)
    c = np.array([int(h[i:i + 2], 16) / 255 for i in (1, 3, 5)]); return np.where(c <= .04045, c / 12.92, ((c + .055) / 1.055) ** 2.4)


# ------------------------------------------------------------------ piece
class Piece:
    def __init__(s, P, T, UV, mat, sa=35, w="area", C=None, pane=None, ao=None, N=None):
        s.P = np.asarray(P, float).reshape(-1, 3); s.T = np.asarray(T, np.int64).reshape(-1, 3); s.UV = np.asarray(UV, float).reshape(-1, 3, 2)
        s.mat, s.sa, s.w = mat, sa, w; s.C, s.pane, s.ao, s.N = C, pane, ao, N   # C: per vertex rgb; pane: vec4; ao: None = bake, number = fixed, array per vertex; N: per-vertex normals

    def copy(s): return Piece(s.P.copy(), s.T.copy(), s.UV.copy(), s.mat, s.sa, s.w, None if s.C is None else np.array(s.C), s.pane, s.ao, None if s.N is None else s.N.copy())

    def xf(s, M):
        M = np.asarray(M, float); s.P = s.P @ M[:3, :3].T + (M[:3, 3] if M.shape[1] > 3 else 0)
        if s.N is not None: s.N = norm(s.N @ np.linalg.inv(M[:3, :3]))
        if np.linalg.det(M[:3, :3]) < 0: s.flip()
        return s

    def move(s, x=0, y=0, z=0): s.P = s.P + np.array([x, y, z], float); return s
    def scale(s, x=1, y=None, z=None): return s.xf(np.diag([x, x if y is None else y, x if z is None else z]))
    def flip(s): s.T = s.T[:, ::-1]; s.UV = s.UV[:, ::-1]; return s

    def rot(s, axis, deg, c=(0, 0, 0)):
        s.P = s.P - np.asarray(c, float); s.xf(rotm(axis, deg)); s.P = s.P + np.asarray(c, float); return s

    def rz(s, deg, c=(0, 0, 0)): return s.rot("z", deg, c)
    def rx(s, deg, c=(0, 0, 0)): return s.rot("x", deg, c)
    def ry(s, deg, c=(0, 0, 0)): return s.rot("y", deg, c)
    def mirror(s, axis=0): d = [1, 1, 1]; d[axis] = -1; return s.xf(np.diag(d))
    def tint(s, c, var=0.0, key=0): c = lin(c); s.C = np.tile(c, (len(s.P), 1)) * (1 + var * rng(key).uniform(-1, 1)); return s
    def uvs(s, scale=1.0, off=(0, 0), rot=0.0): a = math.radians(rot); R = np.array([[math.cos(a), math.sin(a)], [-math.sin(a), math.cos(a)]]); s.UV = s.UV @ R * scale + np.asarray(off); return s
    def m(s, mat): s.mat = mat; return s
    def ghost(s): s.occ = False; return s                          # thin applied parts that must not darken their support in the vertex AO
    @property
    def tris(s): return len(s.T)


def rotm(axis, deg):
    a = math.radians(deg); c, q = math.cos(a), math.sin(a)
    if not isinstance(axis, str):
        x, y, z = norm(axis); k = 1 - c
        return np.array([[c + x * x * k, x * y * k - z * q, x * z * k + y * q], [y * x * k + z * q, c + y * y * k, y * z * k - x * q], [z * x * k - y * q, z * y * k + x * q, c + z * z * k]])
    return np.array({"x": [[1, 0, 0], [0, c, -q], [0, q, c]], "y": [[c, 0, q], [0, 1, 0], [-q, 0, c]], "z": [[c, -q, 0], [q, c, 0], [0, 0, 1]]}[axis])


def flat(*a):
    """flatten nested lists of pieces"""
    o = []
    for x in a: o += [x] if isinstance(x, Piece) else flat(*x) if x else []
    return o


def group(pieces, fn):
    """apply fn to every piece (e.g. group(p, lambda q: q.move(1)))"""
    for p in flat(pieces): fn(p)
    return pieces


def dup(pieces): return [p.copy() for p in flat(pieces)]


def weld(P, tol=1e-5):
    k = np.round(P / tol).astype(np.int64); _, i, inv = np.unique(k, axis=0, return_index=True, return_inverse=True); return i, inv.reshape(-1)


def tri_normals(P, T):
    c = np.cross(P[T[:, 1]] - P[T[:, 0]], P[T[:, 2]] - P[T[:, 0]]); return norm(c), np.linalg.norm(c, axis=1) / 2


def clean(p):
    """drop degenerate triangles"""
    _, w = weld(p.P); t = w[p.T]; _, a = tri_normals(p.P, p.T); ok = (t[:, 0] != t[:, 1]) & (t[:, 1] != t[:, 2]) & (t[:, 0] != t[:, 2]) & (a > 1e-10)
    p.T, p.UV = p.T[ok], p.UV[ok]; return p


def corner_normals(p):
    if p.N is not None: return p.N[p.T]
    P, T = p.P, p.T; n, area = tri_normals(P, T); _, inv = weld(P); W = inv[T].ravel(); cs = math.cos(math.radians(p.sa))
    ang = np.stack([np.arccos(np.clip(np.einsum("ij,ij->i", norm(P[T[:, (k + 1) % 3]] - P[T[:, k]]), norm(P[T[:, (k + 2) % 3]] - P[T[:, k]])), -1, 1)) for k in range(3)], 1)
    w = (ang * (area[:, None] if p.w == "area" else 1)).ravel(); f = np.repeat(np.arange(len(T)), 3); o = np.argsort(W, kind="stable"); st = np.r_[0, np.nonzero(np.diff(W[o]))[0] + 1, len(o)]
    out = np.empty((len(o), 3))
    for a, b in zip(st[:-1], st[1:]):
        i = o[a:b]; N = n[f[i]]; C = (N @ N.T) > cs; out[i] = (C * w[i]) @ N
    r = norm(out); bad = np.linalg.norm(out, axis=1) < 1e-9; r[bad] = n[f[bad]]; return r.reshape(-1, 3, 3)


# ------------------------------------------------------------------ uv helpers
def uv_box(p, off=(0, 0), grain=None):
    """dominant-axis projection, u to the right when looking at the face, v up. grain = 0|1|2: world axis that runs along the wood grain"""
    n, _ = tri_normals(p.P, p.T); k = np.argmax(np.abs(n) * (1, 1, 1.001), 1); q = p.P[p.T]; uv = np.empty((len(p.T), 3, 2)); s = np.sign(n[np.arange(len(n)), k]); s[s == 0] = 1
    for ax, (a, b) in enumerate(((1, 2), (0, 2), (0, 1))):
        i = k == ax; sg = s[i][:, None] * (-1 if ax == 1 else 1)
        U, V = q[i][:, :, a] * sg, q[i][:, :, b]
        if grain is not None and ((grain == b) if grain != ax else False): U, V = V, -U
        if grain is not None and GRAIN == "v": U, V = -V, U
        uv[i] = np.stack([U, V], -1)
    p.UV = uv + np.asarray(off, float); return p


def rnd_off(key): return rng(key).uniform(0, 1, 2)


# ------------------------------------------------------------------ boxes
def cbox(c, size, mat, b=.003, rot=0.0, grain=None, key=None, sa=50, faces="xXyYzZ"):
    """chamfered box (44 tris). c = centre-xy + underside z. grain: None = plain metres; 'auto' = grain along the longest side; key = random texture offset"""
    x, y, z = [s / 2 for s in size]; b = min(b, x * .9, y * .9, z * .9); V, F = [], []; idx = {}
    def v(a, q): k = (a, q); idx.setdefault(k, len(idx)); (V.append(None) if len(V) < len(idx) else None); return idx[k]
    S = np.array([x, y, z]); sg = [(i, j, k) for i in (-1, 1) for j in (-1, 1) for k in (-1, 1)]
    if b <= 0:
        V = [np.array(s) * S for s in sg]; id0 = {s: i for i, s in enumerate(sg)}
        for ax in range(3):
            for s in (-1, 1):
                if "xyz"[ax] not in faces and s < 0 or "XYZ"[ax] not in faces and s > 0: continue
                u, w = (ax + 1) % 3, (ax + 2) % 3
                def P(a, c_): t = [0, 0, 0]; t[ax] = s; t[u] = a; t[w] = c_; return id0[tuple(t)]
                q = [P(-1, -1), P(1, -1), P(1, 1), P(-1, 1)]; F.append(q if s > 0 else q[::-1])
    else:
        pos = lambda s, ax: np.array([s[i] * (S[i] - (0 if i == ax else b)) for i in range(3)]); id0 = {}
        for s in sg:
            for ax in range(3): id0[s, ax] = len(V); V.append(pos(s, ax))
        for ax in range(3):
            for s in (-1, 1):
                if "xyz"[ax] not in faces and s < 0 or "XYZ"[ax] not in faces and s > 0: continue
                u, w = (ax + 1) % 3, (ax + 2) % 3
                def P(a, c_): t = [0, 0, 0]; t[ax] = s; t[u] = a; t[w] = c_; return id0[tuple(t), ax]
                q = [P(-1, -1), P(1, -1), P(1, 1), P(-1, 1)]; F.append(q if s > 0 else q[::-1])
        for ax in range(3):
            u, w = (ax + 1) % 3, (ax + 2) % 3
            for su in (-1, 1):
                for sw in (-1, 1):
                    if any(("xyz"[a] if g < 0 else "XYZ"[a]) not in faces for a, g in ((u, su), (w, sw))): continue
                    def Q(t, a): r = [0, 0, 0]; r[ax] = t; r[u] = su; r[w] = sw; return id0[tuple(r), a]
                    q = [Q(-1, u), Q(1, u), Q(1, w), Q(-1, w)]; F.append(q if su * sw < 0 else q[::-1])
        for s in sg:
            if all(("xyz"[i] if s[i] < 0 else "XYZ"[i]) in faces for i in range(3)): q = [id0[s, 0], id0[s, 1], id0[s, 2]]; F.append(q if s[0] * s[1] * s[2] > 0 else q[::-1])
    T = [t for f in F for t in ([f] if len(f) == 3 else [[f[0], f[1], f[2]], [f[0], f[2], f[3]]])]
    V = np.array(V); n, _ = tri_normals(V, np.array(T)); cen = V[np.array(T)].mean(1); bad = np.einsum("ij,ij->i", n, cen) < 0; T = np.array(T); T[bad] = T[bad][:, ::-1]
    p = Piece(V + (0, 0, z), T, np.zeros((len(T), 3, 2)), mat, sa); g = int(np.argmax(size)) if grain == "auto" else grain
    uv_box(p, rnd_off(key) if key is not None else (0, 0), g)
    if rot: p.rz(rot)
    return p.move(*c)


def rbox(c, size, r, mat, seg=3, bulge=(0, 0, 0), core=1, sa=60, uv=True, rot=0.0, taper=None):
    """box with fully rounded edges (radius r or (rxy, rz)) - upholstery blocks, soft plastics. bulge = extra crown per axis at the face centre, core = subdivisions of the flat part (number or per axis)"""
    S = np.asarray(size, float) / 2; r = min(r, *(S * .999)); th = np.linspace(0, math.pi / 4, seg + 1)
    core = (core,) * 3 if np.isscalar(core) else core
    def line(ax):  # grid parameter on one axis -> (core position, direction tangent)
        h = S[ax]; n = core[ax]; a = [(-(h - r), -math.tan(t)) for t in th[::-1]]; mid = [(-(h - r) + 2 * (h - r) * k / n, 0) for k in range(1, n)]; b = [((h - r), math.tan(t)) for t in th]; return a + mid + b
    P, T = [], []
    for ax in range(3):
        u, w = (ax + 1) % 3, (ax + 2) % 3; LU, LW = line(u), line(w)
        for s in (-1, 1):
            o = len(P)
            for cu, du in LU:
                for cw, dw in LW:
                    q = np.zeros(3); d = np.zeros(3); q[ax] = s * (S[ax] - r); q[u] = cu; q[w] = cw; d[ax] = s; d[u] = du; d[w] = dw
                    P.append(q + d / np.linalg.norm(d) * r)
            nu, nw = len(LU), len(LW)
            for i in range(nu - 1):
                for j in range(nw - 1):
                    a, b, c_, e = o + i * nw + j, o + (i + 1) * nw + j, o + (i + 1) * nw + j + 1, o + i * nw + j + 1
                    T += [[a, b, c_], [a, c_, e]] if s > 0 else [[a, c_, b], [a, e, c_]]
    P = np.array(P); R = np.clip(P / S, -1, 1); g = 1 - R ** 2
    for ax in range(3): P[:, ax] += np.sign(R[:, ax]) * bulge[ax] * g[:, (ax + 1) % 3] * g[:, (ax + 2) % 3] * np.abs(R[:, ax]) ** 1.5
    P = P + (0, 0, S[2])
    if taper is not None: k = P[:, 2] / size[2]; P[:, 0] *= 1 + (taper[0] - 1) * k; P[:, 1] *= 1 + (taper[1] - 1) * k
    p = clean(Piece(P, T, np.zeros((len(T), 3, 2)), mat, sa, "angle" if max(bulge) > 0 else "area"))
    if uv: uv_box(p)
    if rot: p.rz(rot)
    return p.move(*c)


# ------------------------------------------------------------------ 2-D profiles
def fillet(pts, r, seg=4, closed=False):
    """round the corners of a 2-D polyline; r = number or list per point (0 = keep)"""
    P = [np.asarray(q, float) for q in pts]; n = len(P); R = [r] * n if np.isscalar(r) else list(r); S = [seg] * n if np.isscalar(seg) else list(seg); out = []
    for i in range(n):
        if (not closed and i in (0, n - 1)) or R[i] <= 0: out.append(P[i]); continue
        a, b, c = P[(i - 1) % n], P[i], P[(i + 1) % n]; d0, d1 = norm(a - b), norm(c - b); cosv = float(np.clip(d0 @ d1, -1, 1)); th = math.acos(cosv)
        if abs(math.pi - th) < 1e-3: out.append(b); continue
        t = min(R[i] / math.tan(th / 2), np.linalg.norm(a - b) * .499 if (closed or i > 1) else np.linalg.norm(a - b) * .999, np.linalg.norm(c - b) * .499 if (closed or i < n - 2) else np.linalg.norm(c - b) * .999); rr = t * math.tan(th / 2)
        cen = b + norm(d0 + d1) * rr / math.sin(th / 2); p0, p1 = b + d0 * t, b + d1 * t; a0 = math.atan2(*(p0 - cen)[::-1]); a1 = math.atan2(*(p1 - cen)[::-1]); da = (a1 - a0 + math.pi) % TAU - math.pi
        out += [cen + rr * np.array([math.cos(a0 + da * k / S[i]), math.sin(a0 + da * k / S[i])]) for k in range(S[i] + 1)]
    return np.array(out)


def arc(c, r, a0, a1, n): t = np.radians(np.linspace(a0, a1, n + 1)); return np.stack([c[0] + r * np.cos(t), c[1] + r * np.sin(t)], 1)


def spline(pts, n, closed=False):
    """Catmull-Rom (centripetal-ish, uniform arc sampling) through points -> n samples"""
    P = np.asarray(pts, float); m = len(P)
    Q = np.concatenate([P[-1:], P, P[:2]]) if closed else np.concatenate([2 * P[:1] - P[1:2], P, 2 * P[-1:] - P[-2:-1]]); o = []; seg = m if closed else m - 1
    for i in range(seg):
        a, b, c, d = Q[i:i + 4]; t = np.linspace(0, 1, 24, endpoint=False)[:, None]; o.append(.5 * (2 * b + (c - a) * t + (2 * a - 5 * b + 4 * c - d) * t ** 2 + (3 * b - a - 3 * c + d) * t ** 3))
    o = np.concatenate(o + [P[:1] if closed else P[-1:]]); return resample(o, n, closed)


def resample(P, n, closed=False, at=None):
    """arc-length resampling; `at` = explicit parameters 0..1"""
    P = np.asarray(P, float); s = np.r_[0, np.cumsum(np.linalg.norm(np.diff(P, axis=0), axis=1))]; t = (np.linspace(0, 1, n, endpoint=not closed) if at is None else np.asarray(at, float)) * s[-1]
    return np.stack([np.interp(t, s, P[:, k]) for k in range(P.shape[1])], 1)


def seglen(P, closed=False): P = np.asarray(P, float); d = np.linalg.norm(np.diff(np.concatenate([P, P[:1]]) if closed else P, axis=0), axis=1); return np.r_[0, np.cumsum(d)]


def noise3(P, freq=1.0, seed=0, octaves=1):
    """smooth value noise -1..1 at points (N,3)"""
    out = np.zeros(len(P)); a, f = 1.0, freq; tot = 0
    for k in range(octaves):
        q = np.asarray(P, float) * f + 17.31 * (seed + k); i = np.floor(q).astype(np.int64); t = q - i; t = t * t * t * (t * (t * 6 - 15) + 10); v = 0
        for dx in (0, 1):
            for dy in (0, 1):
                for dz in (0, 1):
                    h = ((i[:, 0] + dx) * 73856093) ^ ((i[:, 1] + dy) * 19349663) ^ ((i[:, 2] + dz) * 83492791) ^ ((seed + k) * 2654435761); h = (h ^ (h >> 13)) * 1274126177 & 0x7fffffff; h = ((h ^ (h >> 16)) & 0xffff) / 32767.5 - 1
                    v = v + h * np.where(dx, t[:, 0], 1 - t[:, 0]) * np.where(dy, t[:, 1], 1 - t[:, 1]) * np.where(dz, t[:, 2], 1 - t[:, 2])
        out += a * v; tot += a; a *= .5; f *= 2.03
    return out / tot


def displace(p, fn):
    """move vertices along their smooth normals by fn(P, N) metres (welded, so no cracks)"""
    first, inv = weld(p.P); n, a = tri_normals(p.P, p.T); acc = np.zeros((len(first), 3))
    for k in range(3): np.add.at(acc, inv[p.T[:, k]], n * a[:, None])
    N = norm(acc)[inv]; d = fn(p.P, N)[inv.argsort(kind="stable")] if False else fn(p.P[first], norm(acc))[inv]; p.P = p.P + N * d[:, None]; return p


def curve(xs, ys): return lambda t: np.interp(t, xs, ys)


def smoothstep(a, b, x): t = np.clip((np.asarray(x, float) - a) / (b - a), 0, 1); return t * t * (3 - 2 * t)


# ------------------------------------------------------------------ surfaces
def grid(P, mat, cu=False, cv=False, U=None, V=None, sa=60, w="angle", flip=False, C=None, swap=False, convex=0):
    """parametric surface P[i,j] (i along u, j along v); cu/cv = closed; convex = 1 / -1: split twisted quads so that they bulge to the front / back. Front side: dP/du x dP/dv. U, V = metric coordinates (default: mean arc lengths)"""
    P = np.asarray(P, float); nu, nv = P.shape[:2]
    Q = P if not cu else np.concatenate([P, P[:1]], 0); Q = Q if not cv else np.concatenate([Q, Q[:, :1]], 1); mu, mv = Q.shape[:2]
    if U is None: U = np.r_[0, np.cumsum(np.linalg.norm(np.diff(Q, axis=0), axis=2).mean(1))]
    if V is None: V = np.r_[0, np.cumsum(np.linalg.norm(np.diff(Q, axis=1), axis=2).mean(0))]
    U, V = np.asarray(U, float), np.asarray(V, float); U = np.broadcast_to(U[:, None], (mu, mv)) if U.ndim == 1 else U; V = np.broadcast_to(V[None, :], (mu, mv)) if V.ndim == 1 else V
    i, j = np.meshgrid(np.arange(mu - 1), np.arange(mv - 1), indexing="ij"); i, j = i.ravel(), j.ravel(); k = lambda a, b: a * mv + b
    a, b, c, d = k(i, j), k(i + 1, j), k(i + 1, j + 1), k(i, j + 1)
    X = Q.reshape(-1, 3); s = np.linalg.norm(X[a] - X[c], axis=1) <= np.linalg.norm(X[b] - X[d], axis=1) * 1.03   # split along the shorter diagonal (consistent when equal)
    if convex: n = np.cross(X[c] - X[a], X[d] - X[b]); e = ((X[a] + X[c] - X[b] - X[d]) * n).sum(1) * convex / np.maximum(np.linalg.norm(n, axis=1), 1e-12); s = np.where(np.abs(e) > 2e-4, e > 0, s)
    T = np.concatenate([np.where(s[:, None], np.stack([a, b, c], 1), np.stack([a, b, d], 1)), np.where(s[:, None], np.stack([a, c, d], 1), np.stack([b, c, d], 1))])
    uv = np.stack([V if swap else U, U if swap else V], -1).reshape(-1, 2); p = Piece(X, T, uv[T], mat, sa, w, None if C is None else np.asarray(C, float).reshape(-1, 3) if not (cu or cv) else None)
    if C is not None and (cu or cv): C = np.asarray(C, float); C = np.concatenate([C, C[:1]], 0) if cu else C; C = np.concatenate([C, C[:, :1]], 1) if cv else C; p.C = C.reshape(-1, 3)
    if flip: p.flip()
    return clean(p)


def lathe(prof, seg, mat, a0=0.0, a1=360.0, sa=35, uref=None, planar=.75, w="area", rot=0.0, vflip=False):
    """surface of revolution about z. prof = [(r,z)…]; outside is on the RIGHT when walking the profile upwards (r = outer wall, z rising).
    Steep parts get (circumference, arc length) UVs, flat parts planar (x, y) UVs, all in metres."""
    prof = np.asarray(prof, float); full = abs(a1 - a0) > 359.9; t = np.radians(np.linspace(a0, a1, seg + 1)) + math.radians(rot); n = len(prof); s = seglen(prof); d = np.diff(prof, axis=0); L = np.maximum(np.linalg.norm(d, axis=1), 1e-9); nz = np.abs(d[:, 0]) / L
    P = np.stack([prof[None, :, 0] * np.cos(t)[:, None], prof[None, :, 0] * np.sin(t)[:, None], np.broadcast_to(prof[None, :, 1], (seg + 1, n))], -1)
    if full: P[-1] = P[0]
    flatp = nz > planar; ref = np.empty(n - 1); i = 0
    while i < n - 1:                                              # constant reference radius per contiguous steep run (no shear)
        j = i
        while j < n - 1 and flatp[j] == flatp[i]: j += 1
        ref[i:j] = uref or float(np.average((prof[i:j, 0] + prof[i + 1:j + 1, 0]) / 2, weights=L[i:j])); i = j
    X = P.reshape(-1, 3); T, UV = [], []
    for j in range(n - 1):
        a = np.arange(seg) * n + j; b = a + n; c, e = b + 1, a + 1; th = t - t[0]
        if flatp[j]: q = X[:, :2] * (1, 1 if d[j, 0] < 0 else -1); f = lambda k, tj: q[k]
        else: rr = ref[j]; f = lambda k, tj: np.stack([th[tj] * rr, s[k % n]], 1)
        ia, ib = np.arange(seg), np.arange(seg) + 1
        T += [np.stack([a, b, c], 1), np.stack([a, c, e], 1)]; UV += [np.stack([f(a, ia), f(b, ib), f(c, ib)], 1), np.stack([f(a, ia), f(c, ib), f(e, ia)], 1)]
    p = clean(Piece(X, np.concatenate(T), np.concatenate(UV), mat, sa, w)); return p.flip() if vflip else p


def stations(path, joints=(), depth=.002, half=.0015):
    """insert V-groove stations into a 2-D polyline at arc lengths `joints` -> (points, side offsets)"""
    P = np.asarray(path, float); s = seglen(P); J = [(j + d, 0.0 if d else -depth) for j in joints for d in (-half, 0, half)]; keep = [(v, 0.0) for v in s if all(abs(v - j) > half * 1.5 for j in joints)]; q = sorted(keep + J); v = np.array([a for a, _ in q]); return np.stack([np.interp(v, s, P[:, k]) for k in range(P.shape[1])], 1), np.array([b for _, b in q])


def frames(path, closed=False, up=None):
    """tangent, side, up' per point. up = fixed vector or None (rotation-minimising)"""
    P = np.asarray(path, float); n = len(P); d = norm(np.roll(P, -1, 0) - P); dp = np.roll(d, 1, 0)
    if not closed: d[-1] = d[-2]; dp[0] = d[0]
    T = norm(d + dp); miter = 1 / np.clip(np.einsum("ij,ij->i", T, d), .35, 1)
    if up is not None: S = norm(np.cross(T, np.asarray(up, float))); return T, S, np.cross(S, T), miter
    r = np.array([0, 0, 1.0]) if abs(T[0][2]) < .9 else np.array([1.0, 0, 0]); s = norm(np.cross(T[0], r)); S = []
    for t in T: s = norm(s - t * (s @ t)); S.append(s)
    S = np.array(S); return T, S, np.cross(S, T), miter


def sweep(path, sec, mat, closed=False, sec_closed=True, up=(0, 0, 1), sa=35, caps=True, scale=None, w="area", swap=False, u0=0.0, key=None, off=None):
    """2-D section [(side, up)…] (CCW when looking against the walking direction … checked automatically) along a 3-D path. UV u = along, v = around"""
    P = np.asarray(path, float); P = P if P.shape[1] == 3 else np.c_[P, np.zeros(len(P))]; Q = np.asarray(sec, float); T, S, U, mi = frames(P, closed, up); k = np.ones((len(P), 1)) if scale is None else np.asarray(scale, float).reshape(-1, 1)
    X = P[:, None] + (S * (mi[:, None] * k))[:, None] * Q[None, :, :1] + (U * k)[:, None] * Q[None, :, 1:]
    if off is not None: X = X + (S * np.asarray(off, float)[:, None])[:, None]        # extra side offset per station (V-grooves)
    u = seglen(P, closed) + u0; v = seglen(Q, sec_closed)
    a = 0.5 * float(np.sum(Q[:, 0] * np.roll(Q[:, 1], -1) - np.roll(Q[:, 0], -1) * Q[:, 1])) if sec_closed else 1.0
    p = grid(X, mat, cu=closed, cv=sec_closed, U=u if closed else u[:len(P)], V=v if sec_closed else v[:len(Q)], sa=sa, w=w, swap=swap)
    if a < 0: p.flip()                                             # CCW sections in (side, up) face outwards; open sections: front = right of the walking direction
    o = [p]
    if caps and not closed and sec_closed:
        q = Q if a > 0 else Q[::-1]; vv, tt = triangulate(q)
        for i, sg in ((0, -1), (len(P) - 1, 1)):
            Y = P[i] + S[i] * vv[:, :1] * mi[i] * k[i] + U[i] * vv[:, 1:] * k[i]; c = Piece(Y, tt, vv[tt], mat, sa, w); n, _ = tri_normals(c.P, c.T)
            if (n @ T[i]).sum() * sg < 0: c.flip()
            o.append(c)
    r = merge(o); r.UV = r.UV + (rnd_off(key) if key is not None else 0); return r


def tube(path, r, mat, seg=10, closed=False, caps=True, sa=60, up=None, key=None, w="angle"):
    """round bar; r = number or per-point radii"""
    a = np.linspace(0, TAU, seg, endpoint=False); P = np.asarray(path, float); R = np.ones(len(P)) * r; return sweep(P, np.stack([np.cos(a), np.sin(a)], 1) * R.max(), mat, closed, True, up, sa, caps, R / R.max(), w, key=key)


def triangulate(outer, holes=()):
    rings = [np.asarray(outer, float)] + [np.asarray(h, float) for h in holes]; v = np.concatenate(rings); t = earcut.triangulate_float64(v, np.cumsum([len(r) for r in rings]).astype(np.uint32)).reshape(-1, 3).astype(np.int64)
    if len(t): a, b, c = v[t[:, 0]], v[t[:, 1]], v[t[:, 2]]; s = (b[:, 0] - a[:, 0]) * (c[:, 1] - a[:, 1]) - (b[:, 1] - a[:, 1]) * (c[:, 0] - a[:, 0]); t[s < 0] = t[s < 0][:, ::-1]
    return v, t


def rings_of(poly):
    """shapely polygon -> (outer CCW, [holes CW]) arrays without closing point"""
    f = lambda c, ccw: (lambda a: a if (np.sum(a[:, 0] * np.roll(a[:, 1], -1) - np.roll(a[:, 0], -1) * a[:, 1]) > 0) == ccw else a[::-1])(np.asarray(c, float)[:-1, :2])
    return f(poly.exterior.coords, True), [f(h.coords, False) for h in poly.interiors]


def inset(r, d):
    """miter offset of a closed ring to its left (inwards for CCW)"""
    a = norm(r - np.roll(r, 1, 0)); b = norm(np.roll(r, -1, 0) - r); na = np.stack([-a[:, 1], a[:, 0]], 1); nb = np.stack([-b[:, 1], b[:, 0]], 1); return r + (na + nb) / np.maximum(.3, 1 + np.einsum("ij,ij->i", na, nb))[:, None] * d


def prism(poly, levels, side, top=None, bottom=None, sa=35, w="area", smooth_u=True, uv_off=(0, 0), swap=False):
    """extruded polygon (shapely / ring / list). levels = [(inset, z)…] from bottom to top; caps where a material is given"""
    polys = [poly] if isinstance(poly, Polygon) else list(poly.geoms) if isinstance(poly, MultiPolygon) else [Polygon(poly)]; o = []
    for g in polys:
        out, holes = rings_of(g); lv = [(float(a), float(b)) for a, b in levels]; vs = np.r_[0, np.cumsum([math.hypot(lv[i + 1][0] - lv[i][0], lv[i + 1][1] - lv[i][1]) for i in range(len(lv) - 1)])] + lv[0][1]
        for r in [out] + holes:
            X = np.stack([np.c_[inset(r, d) if d else r, np.full(len(r), z)] for d, z in lv], 1)
            if side and len(lv) > 1: o.append(grid(X, side, cu=True, U=seglen(r, True), V=vs, sa=sa, w=w, swap=swap))
        for mat, (d, z), up in ((top, lv[-1], True), (bottom, lv[0], False)):
            if not mat: continue
            v, t = triangulate(inset(out, d) if d else out, [inset(h, d) if d else h for h in holes]); c = Piece(np.c_[v, np.full(len(v), z)], t if up else t[:, ::-1], (v * (1 if up else -1, 1))[t if up else t[:, ::-1]], mat, sa, w); o.append(c)
    by = {}
    for p in o: by.setdefault(p.mat, []).append(p)
    r = [merge(v) for v in by.values()]; [q.uvs(1, uv_off) for q in r] if any(uv_off) else None; return r if len(r) != 1 else r[0]


def merge(ps):
    """concatenate pieces of one material"""
    ps = flat(ps); k = np.cumsum([0] + [len(p.P) for p in ps]); q = ps[0]; hasC = any(p.C is not None for p in ps)
    return Piece(np.concatenate([p.P for p in ps]), np.concatenate([p.T + o for p, o in zip(ps, k)]), np.concatenate([p.UV for p in ps]), q.mat, q.sa, q.w,
                 np.concatenate([p.C if p.C is not None else np.ones((len(p.P), 3)) for p in ps]) if hasC else None, q.pane, q.ao)


def quad(a, b, c, d, mat, uv=None, pane=None, **k):
    """a,b,c,d CCW seen from the front"""
    P = np.array([a, b, c, d], float)
    if uv is None: W, H = np.linalg.norm(P[1] - P[0]), np.linalg.norm(P[3] - P[0]); uv = [(0, 0), (W, 0), (W, H), (0, H)]
    uv = np.asarray(uv, float); return Piece(P, [[0, 1, 2], [0, 2, 3]], uv[[[0, 1, 2], [0, 2, 3]]], mat, pane=pane, **k)


def pane(a, b, z0, z1, mat="glass_partition", kind=4, rnd=0.0):
    """vertical glass sheet from a to b (plan points or curved polyline), outside = right of a->b, UV 0..1 over the pane, _PANE attribute set"""
    R = np.asarray([a, b] if b is not None else a, float); s = seglen(R); X = np.stack([np.c_[R, np.full(len(R), z0)], np.c_[R, np.full(len(R), z1)]], 1); p = grid(X, mat, U=s / s[-1], V=[0, 1], sa=60); p.pane = (float(s[-1]), float(z1 - z0), float(rnd), float(kind)); p.ao = 1.0; return p


def hglass(poly, z, mat="glass_partition", kind=4, rnd=0.0, t=.008, edge="lobby_glass_edge"):
    """horizontal glass shelf: sheet at mid height + visible polished edge"""
    out, _ = rings_of(poly if isinstance(poly, Polygon) else Polygon(poly)); lo, hi = out.min(0), out.max(0); v, tt = triangulate(out); uv = (v - lo) / (hi - lo); g = Piece(np.c_[v, np.full(len(v), z + t)], tt, uv[tt], mat, pane=(*(hi - lo), rnd, kind), ao=1.0)
    e = grid(np.stack([np.c_[out, np.full(len(out), z)], np.c_[out, np.full(len(out), z + t)]], 1), edge, cu=True, sa=35); return [g, e, e.copy().flip()]          # polished edges are seen from both sides


# ------------------------------------------------------------------ text and logo
_fonts = {}
def text_poly(txt, font, h, track=0.0, tol=.0015, align="l", weight=None):
    """string -> shapely MultiPolygon, cap height = h metres, baseline y=0. Hebrew text is laid out right-to-left"""
    from fontTools.ttLib import TTFont
    from fontTools.pens.recordingPen import DecomposingRecordingPen
    if font not in _fonts: _fonts[font] = TTFont(font, fontNumber=0)
    f = _fonts[font]; gs = f.getGlyphSet(location={"wght": weight} if weight else None); cm = f.getBestCmap(); cap = getattr(f["OS/2"], "sCapHeight", 0) or f["head"].unitsPerEm * .7; k = h / cap; x = 0; out = []
    for ch in (txt[::-1] if any("\u0590" <= c <= "\u05ff" for c in txt) else txt):
        g = cm.get(ord(ch), ".notdef"); pen = DecomposingRecordingPen(gs); gs[g].draw(pen); cs, cur = [], []
        for op, a in pen.value:
            if op == "moveTo": cur = [a[0]]
            elif op == "lineTo": cur.append(a[0])
            elif op == "curveTo": p0 = np.array(cur[-1], float); p1, p2, p3 = map(np.array, a); cur += [tuple((1 - t) ** 3 * p0 + 3 * (1 - t) ** 2 * t * p1 + 3 * (1 - t) * t * t * p2 + t ** 3 * p3) for t in np.linspace(0, 1, 9)[1:]]
            elif op == "qCurveTo":
                q = [np.array(cur[-1], float)] + [np.array(v, float) for v in a]
                for i in range(1, len(q) - 1):
                    p2 = q[i + 1] if i == len(q) - 2 else (q[i] + q[i + 1]) / 2; p0 = np.array(cur[-1], float); cur += [tuple((1 - t) ** 2 * p0 + 2 * (1 - t) * t * q[i] + t * t * p2) for t in np.linspace(0, 1, 7)[1:]]
            elif op in ("closePath", "endPath") and len(cur) > 2: cs.append(cur)
        sh = Polygon()
        for c in sorted((Polygon(c).buffer(0) for c in cs), key=lambda q: -q.area): sh = sh.symmetric_difference(c)
        if not sh.is_empty: out.append(affinity.translate(affinity.scale(sh, k, k, origin=(0, 0)), x, 0))
        x += gs[g].width * k + track
    g = unary_union(out).simplify(tol * h / .1, True); b = g.bounds; dx = -b[0] if align == "l" else -(b[0] + b[2]) / 2 if align == "c" else -b[2]; return affinity.translate(g, dx, 0)


def logo_poly(width, part="mark", tol=.0008):
    """STATUS mark or tagline as shapely polygons; width = mark width in metres, x centred, y = 0 at the baseline of the lower row"""
    d = json.loads((ROOT / "data/brand/logo.json").read_text())[part]; g = MultiPolygon([Polygon(s["outer"], s["holes"]).buffer(0) for s in d if len(s["outer"]) > 2] if tol <= 0 else [q for s in d for q in [Polygon(s["outer"], s["holes"]).buffer(0).simplify(tol, True)] if not q.is_empty])
    return affinity.scale(g, width, width, origin=(0, 0))


def tag_bold(width, tol):
    """tagline of the reception desk on brochure p11: the same letters set 8 % wider and bolder, for a mark of 0.56 m 37 mm high with stems of 14 mm and arms of 8 mm (the thin drawing cannot be read from the entrance)"""
    k, o, q = width / .56, [], .29                                         # q: letters are squeezed while they grow, so stems gain more than arms
    for p in logo_poly(width, "tagline", tol * .5).geoms:
        a, b, c, d = p.bounds; x, y = (a + c) / 2, (b + d) / 2; g = affinity.scale(p, 1.18 * q, 1.18, origin=(x, y)).buffer(.0011 * k, join_style=2, mitre_limit=2); o.append(affinity.translate(affinity.scale(g, 1 / q, 1, origin=(x, y)), x * .086, .0046 * k).simplify(tol * width, True))
    return MultiPolygon([g for p in o for g in getattr(p, "geoms", [p])])


def logo(width, depth, mat="gold_brushed", L=0, tagline=True, bevel=.0012, tone=None, bold=False):
    """raised logo in the x-z plane facing +y (reads correctly from +y), back at y=0, baseline of the lower row at z=0. LOD0: outline within 0.3 mm of the drawing at any width, curves smooth (only bends of 45 degrees and more are edges)"""
    lv = [(0, 0), (0, depth - bevel), (bevel, depth)] if L == 0 else [(0, 0), (0, depth)] if L == 1 else [(0, depth)]; o = [prism(logo_poly(width, "mark", (.00022 / width, .003, .016)[L]), lv, mat, top=mat, sa=44, swap=True)]
    if tagline and L < 2: o.append(prism((tag_bold if bold else lambda w, t: logo_poly(w, "tagline", t))(width, (.00015 / width, .004)[L]), [(0, 0), (0, depth * .6)] if L == 0 else [(0, depth * .6)], mat, top=mat, sa=44, swap=True))
    if tone: [p.tint(tone) for p in flat(o)]                                 # darker shade of the same metal
    return group(flat(o), lambda p: p.xf(np.array([[-1, 0, 0], [0, 0, 1], [0, 1, 0]], float)))     # x -> -x, y -> z, z -> +y


# ------------------------------------------------------------------ blender bridge
def _bpy():
    import bpy
    return bpy


def to_obj(p, name="o"):
    bpy = _bpy(); _, inv = weld(p.P); u, first = np.unique(inv, return_index=True); me = bpy.data.meshes.new(name); me.from_pydata([tuple(v) for v in p.P[first]], [], [tuple(int(i) for i in t) for t in inv[p.T]]); o = bpy.data.objects.new(name, me); bpy.context.scene.collection.objects.link(o)
    uv = me.uv_layers.new(name="UVMap"); uv.data.foreach_set("uv", p.UV.reshape(-1).astype("f4")); return o


def from_obj(o, mat, sa=60, w="angle", remove=True):
    bpy = _bpy(); me = o.data; me.calc_loop_triangles(); P = np.empty(len(me.vertices) * 3, "f4"); me.vertices.foreach_get("co", P); T = np.empty(len(me.loop_triangles) * 3, "i4"); me.loop_triangles.foreach_get("vertices", T); Lp = np.empty(len(me.loop_triangles) * 3, "i4"); me.loop_triangles.foreach_get("loops", Lp)
    uv = np.zeros(len(me.loops) * 2, "f4"); (me.uv_layers.active.data.foreach_get("uv", uv) if me.uv_layers.active else None); M = np.array(o.matrix_world); p = Piece(P.reshape(-1, 3), T, uv.reshape(-1, 2)[Lp], mat, sa, w); p.xf(M)
    if remove: bpy.data.objects.remove(o)
    return p


def modify(p, *mods, seams=None, sa=None):
    """run Blender modifiers on a piece: modify(p, ('SUBSURF', dict(levels=2, render_levels=2)), …)"""
    bpy = _bpy(); o = to_obj(p)
    for t, kw in mods:
        m = o.modifiers.new(t, t)
        for k, v in kw.items(): setattr(m, k, v)
    dg = bpy.context.evaluated_depsgraph_get(); me = bpy.data.meshes.new_from_object(o.evaluated_get(dg), preserve_all_data_layers=True, depsgraph=dg); o.modifiers.clear(); o.data = me; return from_obj(o, p.mat, sa or p.sa, p.w)


def unwrap(p, seam=None, grain=(0, 0, 1), iters=60):
    """low-stretch unwrap in metres (Blender minimum-stretch solver). seam(a, b) -> bool array for edges given their end points (K,3); islands are turned so that `grain` runs along +v"""
    bpy = _bpy(); import bmesh
    o = to_obj(p); me = o.data; bm = bmesh.new(); bm.from_mesh(me); bm.edges.ensure_lookup_table()
    if seam is not None:
        A = np.array([e.verts[0].co for e in bm.edges]); B = np.array([e.verts[1].co for e in bm.edges]); k = seam(A, B)
        for e, s in zip(bm.edges, k): e.seam = bool(s)
    bm.to_mesh(me); bm.free(); vl = bpy.context.view_layer; [x.select_set(False) for x in vl.objects]; vl.objects.active = o; o.select_set(True)
    bpy.ops.object.mode_set(mode="EDIT"); bpy.ops.mesh.select_all(action="SELECT")
    try: bpy.ops.uv.unwrap(method="MINIMUM_STRETCH", fill_holes=False, correct_aspect=True, margin=0.0, iterations=iters)
    except Exception: bpy.ops.uv.unwrap(method="ANGLE_BASED", margin=0.0)
    bpy.ops.object.mode_set(mode="OBJECT"); q = from_obj(o, p.mat, p.sa, p.w); return uv_metric(q, grain)


def uv_metric(q, grain=(0, 0, 1)):
    """scale every UV island to metres and align `grain` with +v"""
    P, T, UV = q.P, q.T, q.UV; _, w = weld(P); key = np.c_[w[T].reshape(-1, 1), np.round(UV.reshape(-1, 2) * 1e6)].astype(np.int64); _, inv = np.unique(key, axis=0, return_inverse=True); C = inv.reshape(-1, 3); par = np.arange(C.max() + 1)
    def find(a):
        while par[a] != a: par[a] = par[par[a]]; a = par[a]
        return a
    for a, b, c in C: ra, rb, rc = find(a), find(b), find(c); par[rb] = ra; par[find(rc)] = ra
    isl = np.array([find(a) for a in C[:, 0]]); g = norm(grain)
    for k in np.unique(isl):
        i = isl == k; t = P[T[i]]; u = UV[i]; e1, e2 = t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]; A3 = np.linalg.norm(np.cross(e1, e2), axis=1).sum(); d1, d2 = u[:, 1] - u[:, 0], u[:, 2] - u[:, 0]; det = d1[:, 0] * d2[:, 1] - d1[:, 1] * d2[:, 0]; A2 = np.abs(det).sum(); s = math.sqrt(A3 / max(A2, 1e-12)); sg = 1 if det.sum() >= 0 else -1
        ok = np.abs(det) > 1e-12; gu = np.stack([(e1[ok] @ g) * d2[ok, 1] - (e2[ok] @ g) * d1[ok, 1], (e2[ok] @ g) * d1[ok, 0] - (e1[ok] @ g) * d2[ok, 0]], 1) / det[ok, None] * (np.abs(det[ok]))[:, None]; v = gu.sum(0); a = math.pi / 2 - math.atan2(v[1], v[0]) if np.linalg.norm(v) > 1e-9 else 0
        R = np.array([[math.cos(a), math.sin(a)], [-math.sin(a), math.cos(a)]]); UV[i] = (u @ R) * s * ((1, 1) if sg > 0 else (-1, 1)) if sg > 0 else (u @ R) * s
    q.UV = UV; return q


def subdivide(P, step, closed=True):
    """insert points on the long edges only; corner points stay where they are"""
    P = np.asarray(P, float); Q = np.concatenate([P, P[:1]]) if closed else P; o = []
    for a, b in zip(Q[:-1], Q[1:]): n = max(1, int(math.ceil(np.linalg.norm(b - a) / step - 1e-6))); o += [a + (b - a) * i / n for i in range(n)]
    return np.array(o if closed else o + [Q[-1]])


def snap(path, pieces, off=0.0):
    """project points onto the nearest surface of the pieces, then lift them by `off`"""
    _bpy(); from mathutils.bvhtree import BVHTree; from mathutils import Vector
    ps = flat(pieces); k = np.cumsum([0] + [len(p.P) for p in ps]); P = np.concatenate([p.P for p in ps]); T = np.concatenate([p.T + o for p, o in zip(ps, k)]); b = BVHTree.FromPolygons([Vector(v) for v in P], [tuple(int(i) for i in t) for t in T]); r = [b.find_nearest(Vector(q)) for q in np.asarray(path, float)]; return np.array([np.array(h[0]) + np.array(h[1]) * off for h in r])


# ------------------------------------------------------------------ joints between upholstered parts
def signed(pieces, reach=.09):
    """fn(points) -> (signed distance to the pieces, + outside, limited to `reach`; normal of the nearest face). A point whose nearest place is an open border counts as outside"""
    _bpy(); from mathutils.bvhtree import BVHTree; from mathutils import Vector
    ps = flat(pieces); k = np.cumsum([0] + [len(p.P) for p in ps]); P = np.concatenate([p.P for p in ps]); T = np.concatenate([p.T + o for p, o in zip(ps, k)]); b = BVHTree.FromPolygons([Vector(v) for v in P], [tuple(int(i) for i in t) for t in T])
    def f(Q):
        Q = np.asarray(Q, float).reshape(-1, 3); d = np.full(len(Q), reach); n = np.zeros((len(Q), 3))
        for i, q in enumerate(Q):
            v = Vector(q); c, m, _, r = b.find_nearest(v, reach)
            if c is not None: d[i] = -r if (v - c).dot(m) < -.8 * r else r; n[i] = m
        return d, n
    return f


def relax(P, T, N, locked=(), rounds=60000):
    """turn inner edges of a triangulated surface until the angles opposite to them are small (Delaunay in space instead of in the plane of the triangulation). N = point normals, locked = edges {(a, b), a < b} that stay"""
    T = [tuple(int(i) for i in t) for t in T]; E = {}; ang = lambda a, c, b: math.acos(max(-1., min(1., float(np.dot(P[a] - P[c], P[b] - P[c]) / max(1e-12, np.linalg.norm(P[a] - P[c]) * np.linalg.norm(P[b] - P[c]))))))
    for i, (a, b, c) in enumerate(T): E[a, b] = E[b, c] = E[c, a] = i
    todo = [e for e in E if e[0] < e[1]]
    while todo and rounds:
        a, b = todo.pop(); rounds -= 1; i, j = E.get((a, b)), E.get((b, a))
        if i is None or j is None or (min(a, b), max(a, b)) in locked: continue
        c, d = (next(v for v in T[k] if v != a and v != b) for k in (i, j)); m = N[a] + N[b] + N[c] + N[d]
        if (c, d) in E or (d, c) in E or ang(a, c, b) + ang(a, d, b) <= math.pi + 1e-3 or min(np.dot(np.cross(P[d] - P[a], P[c] - P[a]), m), np.dot(np.cross(P[b] - P[d], P[c] - P[d]), m)) <= 0: continue
        del E[a, b], E[b, a]; T[i], T[j] = (a, d, c), (d, b, c); E[a, d] = E[d, c] = E[c, a] = i; E[d, b] = E[b, c] = E[c, d] = j; todo += [(a, d), (d, b), (b, c), (c, a)]
    return np.array(T)


def soup(p, N=None, C=None):
    """piece with separate corners: normals and colours may differ between the triangles of one point"""
    q = Piece(p.P[p.T].reshape(-1, 3), np.arange(len(p.T) * 3).reshape(-1, 3), p.UV, p.mat, p.sa, p.w); q.N = (corner_normals(p) if N is None else N).reshape(-1, 3); q.C = (np.ones((len(p.T), 3, 3)) if p.C is None else p.C[p.T]).reshape(-1, 3) if C is None else C.reshape(-1, 3); q.joint = True; return q


def cut(p, fn, levels, tone, drop, step=None):
    """cut a piece along the lines fn = level (texture, normals and colours go on unchanged across the cuts), remove what lies below `drop`; tone = (levels, factors) darkens the walls of a joint; step = one factor for everything below the last line (coarse LOD)"""
    q = soup(p); A = np.c_[q.P, q.N, q.UV.reshape(-1, 2), q.C].reshape(-1, 3, 11); F = fn(A[:, :, :3])[0].reshape(-1, 3)
    for lv in levels:
        s = F > lv; m = s.any(1) & ~s.all(1)
        if not m.any(): continue
        a, g, one = A[m], F[m], s[m]; one = np.where((one.sum(1) == 1)[:, None], one, ~one); r = np.argmax(one, 1); i = (np.arange(3)[None] + r[:, None]) % 3; a = np.take_along_axis(a, i[..., None], 1); g = np.take_along_axis(g, i, 1); X, G = [], []      # corner 0 stands alone on its side
        for k in (1, 2):
            d = a[:, 0, :3] - a[:, k, :3]; sw = np.where(np.abs(d[:, 0]) > 1e-9, d[:, 0] > 0, np.where(np.abs(d[:, 1]) > 1e-9, d[:, 1] > 0, d[:, 2] > 0)); A0, A1 = np.where(sw[:, None], a[:, k], a[:, 0]), np.where(sw[:, None], a[:, 0], a[:, k])      # same direction in both triangles of an edge: no cracks
            lo, hi, u, v = np.zeros(len(a)), np.ones(len(a)), np.where(sw, g[:, k], g[:, 0]) - lv, np.where(sw, g[:, 0], g[:, k]) - lv; t = u / (u - v)
            for _ in range(3): w = fn(A0[:, :3] + (A1[:, :3] - A0[:, :3]) * t[:, None])[0] - lv; same = np.sign(w) == np.sign(u); lo, u, hi, v = np.where(same, t, lo), np.where(same, w, u), np.where(same, hi, t), np.where(same, v, w); t = lo + (hi - lo) * np.clip(u / np.where(np.abs(u - v) < 1e-12, 1, u - v), .02, .98)
            t = np.clip(t, .004, .996); X.append(A0 + (A1 - A0) * t[:, None]); G.append(np.full(len(a), float(lv)))
        x, y = X; tri = lambda *c: np.stack(c, 1); A = np.concatenate([A[~m], tri(a[:, 0], x, y), tri(x, a[:, 1], a[:, 2]), tri(x, a[:, 2], y)]); F = np.concatenate([F[~m], tri(g[:, 0], *G), tri(G[0], g[:, 1], g[:, 2]), tri(G[0], g[:, 2], G[1])])
    k = F.min(1) > drop; k |= F.max(1) > drop + .004; A, F = A[k], F[k]; o = Piece(A[:, :, :3].reshape(-1, 3), np.arange(len(A) * 3).reshape(-1, 3), A[:, :, 6:8], p.mat, p.sa, p.w); o.N = norm(A[:, :, 3:6].reshape(-1, 3)); o.C = A[:, :, 8:].reshape(-1, 3) * (np.interp(F, *tone) if step is None else np.where(F.mean(1, keepdims=True) < levels[-1], step, 1.0) * np.ones(3)).reshape(-1, 1); o.joint = True; return o


def nest(G, UV, shell, mat, gap=.005, r=.020, z0=.0135, step=.034, chord=.0007, size=(.022, .075), rows=(60, 30, 0), seams=(), key=1):
    """soft cushion that lies in a shell without touching it. G[i, j] = dense surface of the cushion (outside: dG/di x dG/dj), UV[i, j] = plane coordinates for the triangulation, shell = pieces around it.
    Along the shell the cushion ends `gap` before it with a lip of radius r and runs under it at the bottom of the joint (nothing shines through). seams = [(plane coordinate u, half width, depth)] sewn lines u = constant.
    -> piece with exact normals; colours are darker in the joint"""
    from scipy.ndimage import map_coordinates, gaussian_filter; from scipy.spatial import cKDTree; from skimage.measure import find_contours, points_in_poly; _bpy(); from mathutils.geometry import delaunay_2d_cdt
    UV = np.asarray(UV, float); M, K = G.shape[:2]; n = norm(np.cross(np.gradient(G, axis=0), np.gradient(G, axis=1))); fn = signed(shell); A, nA = fn(G); A = A.reshape(M, K); nA = nA.reshape(M, K, 3); at = lambda F, q: np.stack([map_coordinates(F[..., c], q.T, order=1, mode="nearest") for c in range(F.shape[2])], 1) if F.ndim == 3 else map_coordinates(F, q.T, order=1, mode="nearest")
    H = np.minimum(A - gap - r, (G[..., 2] - z0) * 3); C = [c for c in find_contours(np.pad(H, 1, constant_values=-1.0), 0.0) if len(c) > 40 and np.allclose(c[0], c[-1])]; c = max(C, key=lambda c: abs(np.sum(c[:-1, 0] * c[1:, 1] - c[1:, 0] * c[:-1, 1])))[:-1] - 1; c = np.clip(c, 0, (M - 1, K - 1))
    lip = np.abs(at(A, c) - gap - r) < .0025; lip &= at(G[..., 2], c) > z0 + .0008; e = np.nonzero(lip & ~np.roll(lip, 1))[0]; run = [next(l for l in range(1, len(c) + 1) if not lip[(s + l) % len(c)]) if not lip.all() else len(c) for s in e]; s, l = int(e[np.argmax(run)]), int(max(run)); c = np.roll(c, -s, 0); lipc, flo = c[:l], c[l - 1:]
    def sample(c, h, turn=14):                                    # even steps, closer together in bends
        P = at(G, c); d = np.linalg.norm(np.diff(P, axis=0), axis=1); S = np.r_[0, np.cumsum(d)]; m = max(8, int(S[-1] / .006)); Q = np.stack([np.interp(np.linspace(0, S[-1], m), S, P[:, k]) for k in range(3)], 1); Q = gaussian_filter(Q, (2, 0), mode="nearest"); t = norm(np.gradient(Q, axis=0)); a = np.degrees(np.arccos(np.clip((t[1:] * t[:-1]).sum(1), -1, 1))); w = np.r_[0, np.cumsum(np.hypot(S[-1] / (m - 1) / h, gaussian_filter(a, 2) / turn))]; q = max(3, int(round(w[-1])))
        return np.stack([np.interp(np.interp(np.interp(np.linspace(0, w[-1], q + 1), w, np.linspace(0, S[-1], m)), S, np.arange(len(c))), np.arange(len(c)), c[:, k]) for k in (0, 1)], 1)
    B = sample(lipc, step); F = np.concatenate([sample(np.concatenate([flo, lipc[:1]]), step * 1.5)])[1:-1]; gr = np.stack(np.gradient(A), -1)
    # lip: columns that run from the end of the rounding towards the shell
    q = B.copy(); X, N, D, un = [at(G, q)], [norm(at(n, q))], [np.ones(len(q))], [q.copy()]
    for ph in rows:
        co, si = math.cos(math.radians(ph)), math.sin(math.radians(ph)); goal = gap + r * (1 - co)
        for _ in range(6): g_ = at(gr, q); q = np.clip(q - g_ * np.clip((at(A, q) - goal) / np.maximum((g_ * g_).sum(1), 1e-9), -6, 6)[:, None], 0, (M - 1, K - 1))
        nS = norm(at(n, q)); x = at(G, q) - nS * (r * (1 - si)); d, m = fn(x); x = x + m * np.clip(goal - d, -.02, .02)[:, None]; w = norm(m - nS * (m * nS).sum(1, keepdims=True)); X.append(x); N.append(norm(-w * co + nS * si)); D.append(np.full(len(q), np.interp(ph, (0, 30, 60, 90), (.34, .72, 1, 1)))); un.append(q.copy())
    x = X[-1] - nS * .007; d, m = fn(x); X.append(x - m * np.clip(d + .003, 0, .02)[:, None]); N.append(N[-1]); D.append(np.full(len(q), .15)); nb = len(B); R = len(X); T = []
    for a in range(R - 1): i = np.arange(nb - 1); u0, u1, v0, v1 = a * nb + i, a * nb + i + 1, (a + 1) * nb + i, (a + 1) * nb + i + 1; T += [np.stack([u0, u1, v1], 1), np.stack([u0, v1, v0], 1)]
    # field: free points, denser where the surface bends
    ring = np.concatenate([B, F]); pl = lambda q: at(UV, q); bend = np.zeros((M, K)); w = max(1, int(round(.012 / max(1e-6, np.median(np.linalg.norm(np.diff(G[:, K // 2], axis=0), axis=1))))))
    for ax in (0, 1): a, b = np.roll(n, -w, ax), np.roll(n, w, ax); pa, pb = np.roll(G, -w, ax), np.roll(G, w, ax); bend = np.maximum(bend, np.linalg.norm(a - b, axis=2) / np.maximum(np.linalg.norm(pa - pb, axis=2), .004))
    h = np.clip(np.sqrt(8 * chord / np.maximum(gaussian_filter(np.minimum(bend, 60), w), 1e-3)), *size); g = rng(f"nest{key}"); ins = points_in_poly(np.stack(np.meshgrid(np.arange(M), np.arange(K), indexing="ij"), -1).reshape(-1, 2), ring).reshape(M, K); ar = np.linalg.norm(np.cross(np.gradient(G, axis=0), np.gradient(G, axis=1)), axis=2)
    lines = []
    for u, hw, dep in seams:                                      # three lines per seam: shoulder, stitch line, shoulder
        i = np.interp(u, UV[:, K // 2, 0], np.arange(M)); jj = np.nonzero(ins[int(round(i))])[0]; J = np.linspace(jj[0] - .5, jj[-1] + .5, 400); S = np.r_[0, np.cumsum(np.linalg.norm(np.diff(at(G, np.c_[np.full(400, i), J]), axis=0), axis=1))]; J = np.interp(np.linspace(0, S[-1], max(6, int(S[-1] / (step * 1.1)))), S, J); di = np.interp(u + hw, UV[:, K // 2, 0], np.arange(M)) - i; lines.append([np.c_[np.full(len(J), i + o * di), J] for o in (-1, 0, 1)])
    sl = np.concatenate([l for L_ in lines for l in L_]) if lines else np.zeros((0, 2)); w = (ins * ar / h ** 2).ravel(); cand = g.choice(M * K, min(26000, int((w > 0).sum())), False, w / w.sum()); cq = np.stack(np.unravel_index(cand, (M, K)), 1) + g.uniform(-.5, .5, (len(cand), 2)); q = points_in_poly(cq, ring); cq, cand = cq[q], cand[q]; cp, ch = at(G, cq), h.ravel()[cand]; fixed = at(G, np.concatenate([ring, (ring + np.roll(ring, -1, 0)) / 2, sl])); keep = cKDTree(fixed).query(cp)[0] > np.minimum(ch, step) * .72; cq, cp, ch = cq[keep], cp[keep], ch[keep]; acc = np.empty((len(cp), 3)); ah = np.empty(len(cp)); ids = []
    for i in range(len(cp)):
        k = len(ids)
        if k and (((acc[:k] - cp[i]) ** 2).sum(1) < (.86 * np.minimum(ah[:k], ch[i])) ** 2).any(): continue
        acc[k], ah[k] = cp[i], ch[i]; ids.append(i)
    free = cq[ids]; pts = np.concatenate([ring, sl, free]); edges = [(i, (i + 1) % len(ring)) for i in range(len(ring))]; o = len(ring)
    for L_ in lines:
        for l in L_: edges += [(o + i, o + i + 1) for i in range(len(l) - 1)]; o += len(l)
    V, _, tf, vo, _, _ = delaunay_2d_cdt([tuple(map(float, v)) for v in pl(pts)], edges, [], 1, 1e-7); assert len(V) == len(pts), f"nest: crossing lines ({len(V)} of {len(pts)} points)"; src = np.array([v[0] for v in vo]); tf = src[np.array(tf)]
    P = at(G, pts); Np = norm(at(n, pts)); up = np.einsum("ij,ij->i", np.cross(P[tf[:, 1]] - P[tf[:, 0]], P[tf[:, 2]] - P[tf[:, 0]]), Np[tf].sum(1)); tf = tf if np.median(up) > 0 else tf[:, ::-1]; tf = relax(P, tf, Np, {(min(e), max(e)) for e in edges}); Dp = np.ones(len(pts)); side = np.zeros(len(tf), int); mid = {}; o = len(ring)
    for k, ((u, hw, dep), L_) in enumerate(zip(seams, lines)):
        m = len(L_[0]); c_ = np.arange(o + m, o + 2 * m); P[c_] -= Np[c_] * dep; Dp[c_] = .60; side += (pl(pts[tf].mean(1))[:, 0] > u); mid.update({int(i): k for i in c_}); o += 3 * m
    fl = np.einsum("ij,ij->i", np.cross(P[tf[:, 1]] - P[tf[:, 0]], P[tf[:, 2]] - P[tf[:, 0]]), Np[tf].sum(1)) < 0; tf[fl] = tf[fl][:, ::-1]; idx = np.where(np.arange(len(pts)) < nb, np.arange(len(pts)), np.arange(len(pts)) - nb + R * nb); T = np.concatenate(T + [idx[tf]]); P = np.concatenate(X + [P[nb:]]); N = np.concatenate(N + [Np[nb:]]); D = np.concatenate(D + [Dp[nb:]])
    f2 = np.einsum("ij,ij->i", np.cross(P[T[:, 1]] - P[T[:, 0]], P[T[:, 2]] - P[T[:, 0]]), N[T].sum(1)) < 0; T[f2] = T[f2][:, ::-1]; CN = N[T].copy(); CD = D[T].copy(); nt = len(T) - len(tf)
    for i, k in mid.items():                                      # both cloths roll into the seam
        j = i - nb + R * nb; t, cc = np.nonzero(T == j); du = norm(at(np.gradient(G, axis=0), pts[i:i + 1]))[0]; right = pl(pts[tf[t - nt]].mean(1))[:, 0] > seams[k][0]; CN[t, cc] = norm(.75 * N[j] + np.where(right, -1, 1)[:, None] * du * .66)
    p = Piece(P, T, np.zeros((len(T), 3, 2)), mat, 75, "angle"); p.CN, p.CD = CN, CD; k = int(np.nonzero(np.median(G[..., 2], axis=0) > z0 + .012)[0].max()) + 2; p.fn = signed([grid(G[:, :k], mat, U=np.arange(M), V=np.arange(min(k, K)))]); return p      # fn without the underside: the feet of the shell stay as they are


# ------------------------------------------------------------------ ambient occlusion
_dirs = None
def _hemi(n=72):
    """cosine-weighted directions about +z"""
    global _dirs
    if _dirs is None: i = np.arange(n) + .5; r = np.sqrt(i / n); a = i * math.pi * (3 - math.sqrt(5)); _dirs = np.stack([r * np.cos(a), r * np.sin(a), np.sqrt(1 - r * r)], 1)
    return _dirs


def bake_ao(V, N, cen, tris, planes=(), dist=.55, floor=.55, spread=()):
    """vertex AO 0..1 (distance limited). V, N, cen = positions, normals, mean centroid of the adjacent triangles; planes = [(point, normal)…] extra occluders weighted by `floor`;
    spread = further sample points on the way to the centroid (0 … 1): large faces of the coarse LODs are not judged by their corners alone"""
    if spread: e = cen - V; e = e - N * np.minimum((e * N).sum(1, keepdims=True), 0); return np.mean([bake_ao(V, N, cen, tris, planes, dist, floor)] + [bake_ao(V + e * s, N, cen + e * s, tris, planes, dist, floor) for s in spread], axis=0)
    _bpy()
    from mathutils.bvhtree import BVHTree
    from mathutils import Vector
    P, T = tris; bvh = BVHTree.FromPolygons([Vector(v) for v in P], [tuple(int(i) for i in t) for t in T], epsilon=0.0); D = _hemi(); out = np.empty(len(V))
    d = cen - V; l = np.linalg.norm(d, axis=1, keepdims=True); d = d * np.minimum(.18, .03 / np.maximum(l, 1e-6)); S = V + d + N * (.0015 - np.minimum((d * N).sum(1, keepdims=True), 0))      # convex corners of coarse shapes: lift the sample to the tangent plane
    a = np.where(np.abs(N[:, 2:3]) < .9, [[0, 0, 1.0]], [[1.0, 0, 0]]); X = norm(np.cross(a, N)); Y = np.cross(N, X); rc = bvh.ray_cast
    for b in range(0, len(V), 800):
        e = slice(b, b + 800); W = np.einsum("kj,ijl->ikl", D, np.stack([X[e], Y[e], N[e]], 1)); Q = np.zeros(W.shape[:2])
        for pt, pn in planes: c = W @ pn; t = ((np.asarray(pt) - S[e]) @ pn)[:, None] / np.where(c < -1e-3, c, -1.0); Q = np.maximum(Q, np.where((c < -1e-3) & (t >= 0) & (t < dist), (1 - t / dist) * floor, 0))
        H = np.array([[dist if (h := rc(o, w, dist)[3]) is None else h for w in ws] for o, ws in zip(S[e].tolist(), W.tolist())]); out[e] = 1 - (np.maximum(Q, 1 - H / dist) ** .8).mean(1)
    return np.clip(out, .12, 1)


def unbury(a, T, thr=.17, k=.72):
    """vertices buried in a neighbouring part take over the shading of their visible neighbours: no black wedges along the joint"""
    known = a >= thr
    if known.all() or not known.any(): return a
    a = a.copy(); E = np.concatenate([T[:, [0, 1]], T[:, [1, 2]], T[:, [2, 0]]]); E = np.concatenate([E, E[:, ::-1]])
    for _ in range(2):
        e = E[known[E[:, 0]] & ~known[E[:, 1]]]
        if not len(e): break
        n = np.bincount(e[:, 1], minlength=len(a)); h = n > 0; a[h] = np.maximum(a[h], k * np.bincount(e[:, 1], a[e[:, 0]], len(a))[h] / n[h]); known = known | h
    return a


# ------------------------------------------------------------------ export
PLANES = {"floor": [((0, 0, 0), (0, 0, 1.0))], "wall": [], "ceiling": [((0, 0, 0), (0, 0, -1.0))], "table": [((0, 0, 0), (0, 0, 1.0))]}


def compile_lod(pieces, planes, ao=True, ao_dist=.55, coarse=False):
    """pieces -> {(mat, pane): arrays}, deduplicated vertices, baked AO in colour alpha"""
    ps = [clean(p) for p in flat(pieces) if len(p.T)]; occ = [p for p in ps if getattr(p, "occ", True) and not (p.mat.startswith("glass") or MATS.get(p.mat, {}).get("atlas") or "foliage" in MATS.get(p.mat, {}).get("flags", []))]
    k = np.cumsum([0] + [len(p.P) for p in occ]); tri = (np.concatenate([p.P for p in occ]), np.concatenate([p.T + o for p, o in zip(occ, k)])) if occ else None; res = {}
    for p in ps:
        n = corner_normals(p); q = p.P[p.T]; cen = np.repeat(q.mean(1), 3, 0); c = np.ones((len(p.T) * 3, 3)) if p.C is None else p.C[p.T].reshape(-1, 3); row = np.c_[np.round(q.reshape(-1, 3), 5), np.round(n.reshape(-1, 3), 3), np.round(p.UV.reshape(-1, 2), 5), np.round(c, 3)]
        extra = p.ao[p.T].reshape(-1, 1) if isinstance(p.ao, np.ndarray) else None
        u, first, inv = np.unique(row if extra is None else np.c_[row, extra], axis=0, return_index=True, return_inverse=True); inv = inv.reshape(-1); cnt = np.bincount(inv)
        V, Nn = q.reshape(-1, 3)[first], n.reshape(-1, 3)[first]; cm = np.stack([np.bincount(inv, cen[:, j]) / cnt for j in range(3)], 1)
        if extra is not None: a = u[:, -1]
        elif p.ao is not None: a = np.full(len(V), float(p.ao))
        elif MATS.get(p.mat, {}).get("emit") or not ao or tri is None: a = np.ones(len(V))
        else: a = bake_ao(V, Nn, cm, tri, planes, ao_dist, spread=(.4, .75) if coarse else ()); a = a if getattr(p, "joint", False) else unbury(a, inv.reshape(-1, 3))
        d = res.setdefault((p.mat, tuple(np.round(p.pane, 4)) if p.pane is not None else None), []); d.append((V, Nn, p.UV.reshape(-1, 2)[first], np.c_[np.clip(c[first], 0, 1), a], inv.reshape(-1, 3)))
    return res


def save_glb(path, lods, extras=None):
    k = Kit()
    for i, res in enumerate(lods):
        part = k.part(f"LOD{i}", **(extras or {}))
        for (mat, pn), items in sorted(res.items(), key=lambda x: (x[0][0], str(x[0][1]))):
            for V, N, UV, C, I in items: part.tris(mat, V, UV, I, N, C, pn)
    Path(path).parent.mkdir(parents=True, exist_ok=True); k.save(path, quiet=True)


def check(p):
    """closed pieces must have a positive volume; returns a warning string or None"""
    _, w = weld(p.P); T = w[p.T]; E = np.sort(np.concatenate([T[:, [0, 1]], T[:, [1, 2]], T[:, [2, 0]]]), 1); _, c = np.unique(E, axis=0, return_counts=True); a, b, d = p.P[p.T[:, 0]], p.P[p.T[:, 1]], p.P[p.T[:, 2]]; o = p.P.mean(0); vol = float(np.einsum("ij,ij->", np.cross(a - o, b - o), d - o)) / 6; ext = float(np.prod(np.maximum(np.ptp(p.P, 0), 1e-4)))
    if (c == 2).all(): return f"inside out ({p.mat}, {len(T)} tris, vol {vol:.2e}, at {o.round(2).tolist()})" if vol < 0 else None
    return f"probably inside out ({p.mat}, {len(T)} tris, open, at {o.round(2).tolist()})" if vol < -.08 * ext and len(T) > 6 else None


SLOT = {m: d.get("slot") for m, d in MATS.items() if d.get("slot")}


def make(aid, build, mount="floor", note="", stretch=None, ao=True, ao_dist=.55, planes=None, extra=None, limit=15500, size=None, out=None):
    """build(L) for L = 0, 1, 2 -> GLB + catalogue entry"""
    t0 = time.time(); pl = PLANES[mount] if planes is None else planes; pl = [(np.asarray(a, float), np.asarray(b, float)) for a, b in pl]; lods, n, box0 = [], [], None; mats = set(); pn = 0
    for L in (0, 1, 2):
        ps = flat(build(L)); [print(f"  LOD{L} {w}") for w in map(check, ps) if w]; r = compile_lod(ps, pl, ao, ao_dist, L > 0); lods.append(r); n.append(int(sum(len(i[4]) for v in r.values() for i in v))); mats |= {m for m, _ in r}
        P = np.concatenate([i[0] for v in r.values() for i in v]); b = np.stack([P.min(0), P.max(0)]); box0 = b if L == 0 else box0
        if L and np.abs(b - box0).max() > .06: print(f"  note: LOD{L} box differs from LOD0 by {np.abs(b - box0).max():.3f} m")
    path = Path(out) if out else OUT / f"{aid}.glb"; save_glb(path, lods); sz = [round(float(v), 3) for v in (box0[1] - box0[0])]
    miss = [m for m in mats if m not in MATS]; print(f"{aid}: tris {n}, box {np.round(box0, 3).tolist()}, {path.stat().st_size / 1024:.0f} kB, {time.time() - t0:.1f} s, {len(mats)} materials{' MISSING ' + ','.join(miss) if miss else ''}{' OVER BUDGET' if n[0] > limit or n[2] > 260 else ''}", flush=True)
    if not out: register(aid, {"size": size or sz, "bbox": np.round(box0, 3).tolist(), "lods": n, "slots": sorted({SLOT[m] for m in mats if m in SLOT}), "materials": sorted(mats), "mount": mount, "stretch": stretch, **({"note": note} if note else {}), **(extra or {})})
    return n


def register(aid, d):
    f = ROOT / f"data/furniture.d/{TEAM}.json"; f.parent.mkdir(parents=True, exist_ok=True)
    with open(SCRATCH / "register.lock", "w") as lk:
        fcntl.flock(lk, fcntl.LOCK_EX); j = json.loads(f.read_text()) if f.exists() else {}; j[aid] = {"group": "lobby", "glb": f"assets/furniture/{aid}.glb", **d}
        f.write_text("{\n" + ",\n".join(f"{json.dumps(k)}: {json.dumps(v, ensure_ascii=False)}" for k, v in sorted(j.items())) + "\n}\n")


def run(assets):
    """command line of the generator scripts: no arguments = everything, or a list of ids"""
    SCRATCH.mkdir(parents=True, exist_ok=True); want = [a for a in sys.argv[1:] if not a.startswith("-")]
    for aid, fn in assets.items():
        if not want or aid in want: fn()


SCRATCH.mkdir(parents=True, exist_ok=True)
