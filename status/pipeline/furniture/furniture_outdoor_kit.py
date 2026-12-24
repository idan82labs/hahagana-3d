"""Modelling kit of the furniture_outdoor team (catalogue groups "outdoor" and "clinic").

numpy solids with metric UV0, face-weighted normals, per-piece tint and baked vertex AO (COLOR_0 = rgb tint, a = ambient occlusion),
written by the shared GLB writer (pipeline/lib/meshkit.py) as nodes LOD0, LOD1, LOD2.

    def stool(q):                      # q = 0, 1, 2 = level of detail
        g = Geo(1)
        g.add(lathe([(0, .43), (.18, .43), (.18, .47), (0, .47)], "fabric_a", seg=S(q, 32, 16, 8)))
        return g
    save_asset("stool", stool)

Conventions: metres, z up, origin on the floor at the footprint centre, front = +y (a seated person looks +y, drawers open to +y).
Every builder returns a Part = one connected solid with one material. Parts can be moved, turned, mirrored, bent, dyed.
"""
import json, math, sys
from pathlib import Path
import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "pipeline/lib"))
from meshkit import Kit, triangulate  # noqa: E402

OUT = ROOT / "assets/furniture"
FRAG = ROOT / "data/furniture.d/furniture_outdoor.json"
GRAIN = "v"          # texture axis along which wood grain, brushing and yarns run (rule of pipeline/textures); all directional UVs follow this switch
BRUSHED = ("steel_brushed", "alu_", "bronze_")   # without an explicit grain the brushing follows the longest edge
PI = math.pi


def S(q, a, b, c):
    """pick a value by level of detail"""
    return (a, b, c)[q]


def nrm(v):
    v = np.asarray(v, float); n = np.linalg.norm(v, axis=-1, keepdims=True)
    return v / np.where(n < 1e-12, 1, n)


def rotm(axis, deg):
    a = math.radians(deg); c, s = math.cos(a), math.sin(a)
    if isinstance(axis, str):
        return np.array({"x": [[1, 0, 0], [0, c, -s], [0, s, c]], "y": [[c, 0, s], [0, 1, 0], [-s, 0, c]], "z": [[c, -s, 0], [s, c, 0], [0, 0, 1]]}[axis], float)
    x, y, z = nrm(axis); K = np.array([[0, -z, y], [z, 0, -x], [-y, x, 0]])
    return np.eye(3) + s * K + (1 - c) * K @ K


def guv(along, across):
    return np.stack([along, across] if GRAIN == "u" else [across, along], -1)


# ------------------------------------------------------------------------------------------------ parts
R3, R4 = [0, 2, 1, 3], [0, 3, 2, 1]      # reversed corner order of a triangle (4th = -1) and a quad


class Part:
    """P (N,3) points; F (K,4) faces, 4th index -1 for triangles; UV (K,4,2); one material"""

    def __init__(s, P, F, UV, mat, ang=45, tint=1.0, w=None, wmode="area", ao=True, two=False):
        s.P = np.asarray(P, float).reshape(-1, 3); s.F = np.asarray(F, np.int64).reshape(-1, 4); s.UV = np.asarray(UV, float).reshape(-1, 4, 2)
        s.mat, s.ang, s.tint, s.w, s.wmode, s.ao, s.two = mat, ang, tint, w, wmode, ao, two
        s.pane = None; s.C = None; s.N = None; s.Q = None   # Q: where the vertex AO is sampled (default: P)
        s.occl = True   # False: casts no baked occlusion (a sheet lying on a cushion)

    def copy(s):
        q = Part(s.P.copy(), s.F.copy(), s.UV.copy(), s.mat, s.ang, s.tint, None if s.w is None else s.w.copy(), s.wmode, s.ao, s.two)
        q.pane = s.pane; q.C = None if s.C is None else s.C.copy(); q.Q = None if s.Q is None else s.Q.copy(); q.N = None if s.N is None else s.N.copy(); q.occl = s.occl; return q

    def flip(s):      # vertex 0 stays first: both sides of a sheet are split along the same diagonal
        t = s.F[:, 3] < 0
        F, U = s.F.copy(), s.UV.copy()
        F[t], U[t] = s.F[t][:, R3], s.UV[t][:, R3]; F[~t], U[~t] = s.F[~t][:, R4], s.UV[~t][:, R4]
        if s.N is not None:
            N = s.N.copy(); N[t], N[~t] = s.N[t][:, R3], s.N[~t][:, R4]; s.N = -N
        s.F, s.UV = F, U; return s

    def xf(s, R, t=(0, 0, 0)):
        R = np.asarray(R, float); s.P = s.P @ R.T + np.asarray(t, float); s.Q = None if s.Q is None else s.Q @ R.T + np.asarray(t, float)
        if s.N is not None: s.N = s.N @ np.linalg.inv(R)
        if np.linalg.det(R) < 0:
            n = s.N; s.N = None; s.flip()
            if n is not None:
                t3 = s.F[:, 3] < 0; m = n.copy(); m[t3], m[~t3] = n[t3][:, R3], n[~t3][:, R4]; s.N = nrm(m)
        return s

    def move(s, x=0, y=0, z=0): d = np.array([x, y, z], float); s.P = s.P + d; s.Q = None if s.Q is None else s.Q + d; return s

    def rot(s, axis, deg, about=(0, 0, 0)):
        a = np.asarray(about, float); R = rotm(axis, deg); return s.xf(R, a - R @ a)

    def rx(s, d, about=(0, 0, 0)): return s.rot("x", d, about)
    def ry(s, d, about=(0, 0, 0)): return s.rot("y", d, about)
    def rz(s, d, about=(0, 0, 0)): return s.rot("z", d, about)
    def scale(s, x=1, y=1, z=1): return s.xf(np.diag([x, y, z]))
    def mx(s): return s.copy().xf(np.diag([-1, 1, 1]))
    def my(s): return s.copy().xf(np.diag([1, -1, 1]))

    def aim(s, d, at=(0, 0, 0), spin=0):
        """turn local +z towards d, then move to `at`"""
        d = nrm(d); z = np.array([0, 0, 1.0]); v = np.cross(z, d); c = float(z @ d)
        R = np.eye(3) if c > 1 - 1e-12 else rotm("x", 180) if c < -1 + 1e-12 else rotm(v, math.degrees(math.acos(max(-1, min(1, c)))))
        return s.xf(R @ rotm("z", spin), at)

    def bend(s, fn): s.P = np.asarray(fn(s.P), float); s.Q = None if s.Q is None else np.asarray(fn(s.Q), float); return s
    def dye(s, t): s.tint = t; return s
    def ghost(s): s.occl = False; return s
    def vol(s): c = np.stack([s.P[f[f >= 0]].mean(0) for f in s.F]); return float(np.sum(s.fn() * c) / 3)
    def solid(s): return s if s.vol() > 0 else s.flip()
    def both(s): return [s, s.copy().flip()]      # thin sheet seen from both sides on a one-sided material
    def cut(s, *dirs):
        """drop the faces that look along dirs (coarse LODs)"""
        for d in dirs:
            k = nrm(s.fn()) @ np.asarray(d, float) <= .9; s.F, s.UV = s.F[k], s.UV[k]
            if s.w is not None: s.w = s.w[k]
            if s.N is not None: s.N = s.N[k]
        return s
    def split(s, d, mat):
        """faces that look along d get another material (coarse LODs)"""
        k = nrm(s.fn()) @ np.asarray(d, float) > .9; q = s.copy(); q.mat = mat; q.F, q.UV, s.F, s.UV = s.F[k].copy(), s.UV[k].copy(), s.F[~k], s.UV[~k]
        if s.w is not None: q.w, s.w = s.w[k], s.w[~k]
        return [s, q]
    def uvo(s, u=0.0, v=0.0): s.UV = s.UV + np.array([u, v]); return s
    def uvswap(s): s.UV = s.UV[..., ::-1].copy(); return s

    # geometry ------------------------------------------------------------
    def fn(s):
        P, F = s.P, s.F; a, b, c = P[F[:, 0]], P[F[:, 1]], P[F[:, 2]]; d = np.where((F[:, 3] < 0)[:, None], a, P[F[:, 3]])
        return .5 * np.cross(c - a, d - b)

    def tris(s): return int((s.F[:, 3] < 0).sum() + 2 * (s.F[:, 3] >= 0).sum())

    def normals(s):
        """per-corner normals (K,4,3): faces within `ang` of the corner's own face are averaged, weighted by area (or corner angle)"""
        if s.N is not None: return s.N
        A = s.fn(); area = np.linalg.norm(A, axis=1); n = nrm(A); K = len(s.F); m = s.F >= 0
        fi, ci = np.nonzero(m); vi = s.F[fi, ci]
        if s.wmode == "angle":
            cnt = np.where(s.F[:, 3] < 0, 3, 4)[fi]; p = s.P[vi]; q0 = s.P[s.F[fi, (ci + 1) % cnt]]; q1 = s.P[s.F[fi, (ci - 1) % cnt]]
            w = np.arccos(np.clip(np.sum(nrm(q0 - p) * nrm(q1 - p), 1), -1, 1))
        else:
            w = (area if s.w is None else np.where(np.isnan(s.w), area, s.w))[fi]
        w = np.where(area[fi] < 1e-14, 0, w)
        o = np.argsort(vi, kind="stable"); sv = vi[o]; val = np.bincount(vi, minlength=len(s.P)); start = np.r_[0, np.cumsum(val)[:-1]]
        rep = val[vi]; I = np.repeat(np.arange(len(vi)), rep); off = np.arange(rep.sum()) - np.repeat(np.r_[0, np.cumsum(rep)[:-1]], rep)
        J = o[start[vi[I]] + off]; ok = np.sum(n[fi[I]] * n[fi[J]], 1) > math.cos(math.radians(s.ang)) - 1e-9
        acc = np.zeros((len(vi), 3)); np.add.at(acc, I[ok], n[fi[J[ok]]] * w[J[ok]][:, None])
        bad = np.linalg.norm(acc, axis=1) < 1e-12; acc[bad] = n[fi[bad]]
        N = np.zeros((K, 4, 3)); N[fi, ci] = nrm(acc); return N


def flat(L):
    out = []
    for x in L:
        if x is None: continue
        out += flat(x) if isinstance(x, (list, tuple)) else [x]
    return out


class Geo:
    def __init__(s, seed=1): s.parts = []; s.rng = np.random.default_rng(seed)

    def add(s, *p): s.parts += flat(p); return s
    def tris(s): return sum(p.tris() for p in s.parts)

    def bbox(s):
        P = np.concatenate([p.P[np.unique(p.F[p.F >= 0])] for p in s.parts]); return P.min(0), P.max(0)

    def vary(s, a=.06, hue=.02):
        """random linear tint <= 1 for one board / slat / strap"""
        b = 1 - a * s.rng.random(); h = hue * (s.rng.random() - .5) * 2
        return tuple(np.clip([b * (1 + h), b, b * (1 - h)], 0, 1))

    def off(s, k=1.0): return tuple(s.rng.random(2) * k)


# ------------------------------------------------------------------------------------------------ UV helpers
def boxuv(P, F, grain=None, uvo=(0, 0)):
    """dominant-axis projection, 1 uv = 1 m; `grain` = 'x' | 'y' | 'z' keeps the wood grain along that axis"""
    a, b, c = P[F[:, 0]], P[F[:, 1]], P[F[:, 2]]; d = np.where((F[:, 3] < 0)[:, None], a, P[F[:, 3]]); n = np.abs(np.cross(c - a, d - b))
    k = np.argmax(n + np.array([0, 1e-9, 2e-9]), 1); Q = P[np.where(F < 0, F[:, :1], F)]; UV = np.zeros((len(F), 4, 2)); g = None if grain is None else "xyz".index(grain)
    for ax, (u, v) in enumerate(((1, 2), (0, 2), (0, 1))):
        m = k == ax
        if g is not None and g != ax: al, ac = g, (u if v == g else v); UV[m] = guv(Q[m][..., al], Q[m][..., ac])
        else: UV[m] = np.stack([Q[m][..., u], Q[m][..., v]], -1)
    return UV + np.asarray(uvo, float)


# ------------------------------------------------------------------------------------------------ solids
def rbox(size, mat, c=(0, 0, 0), r=.004, seg=1, grain=None, uvo=(0, 0), tint=1.0, mid=False, ang=50):
    """box with rounded edges; c = centre of the underside (mid=True: centre). seg 0 = sharp (12 tris), 1 = chamfer (44), 2 (108), 4 (300)"""
    h = np.asarray(size, float) / 2; r = min(r, .49 * 2 * h.min()); grain = "xyz"[int(np.argmax(h))] if grain is None and mat.startswith(BRUSHED) else grain
    if seg == 0 or r <= 0:
        P = np.array([[x, y, z] for x in (-1, 1) for y in (-1, 1) for z in (-1, 1)], float) * h
        F = np.array([[0, 1, 3, 2], [4, 6, 7, 5], [0, 4, 5, 1], [2, 3, 7, 6], [0, 2, 6, 4], [1, 5, 7, 3]])
    elif seg == 1:
        P, ix = [], {}
        for s in [(x, y, z) for x in (-1, 1) for y in (-1, 1) for z in (-1, 1)]:
            for k in range(3): ix[s, k] = len(P); e = np.zeros(3); e[k] = r; P.append(np.array(s) * (h - r + e))
        F = []; sg = (-1, 1)
        def sv(ax, val):
            s = [0, 0, 0]
            for a_, v_ in zip(ax, val): s[a_] = v_
            return tuple(s)
        for k in range(3):
            u, v = (k + 1) % 3, (k + 2) % 3
            for a in sg: F.append([ix[sv((k, u, v), (a, x, y)), k] for x, y in ((-1, -1), (1, -1), (1, 1), (-1, 1))])
            for a in sg:
                for b in sg: F.append([ix[sv((k, u, v), (-1, a, b)), u], ix[sv((k, u, v), (1, a, b)), u], ix[sv((k, u, v), (1, a, b)), v], ix[sv((k, u, v), (-1, a, b)), v]])
        for s in {k[0] for k in ix}: F.append([ix[s, 0], ix[s, 1], ix[s, 2], -1])
        P = np.array(P); F = np.array(sorted(F))
    else:
        m = max(1, seg // 2); t = np.tan(np.radians(45 * np.arange(m + 1) / m)) * r; g = [np.r_[-(q - r) - t[::-1], (q - r) + t] for q in h]; V, F, key = [], [], {}
        def vid(p):
            k = tuple(np.round(p, 7) + 0.0)
            if k not in key: key[k] = len(V); i = np.clip(p, -(h - r), h - r); V.append(i + r * nrm(p - i))
            return key[k]
        n = 2 * m + 2
        for k in range(3):
            u, v = (k + 1) % 3, (k + 2) % 3
            for s in (-1, 1):
                def pt(i, j): p = np.zeros(3); p[k] = s * h[k]; p[u] = g[u][i]; p[v] = g[v][j]; return p
                I = [[vid(pt(i, j)) for j in range(n)] for i in range(n)]
                for i in range(n - 1):
                    for j in range(n - 1): F.append([I[i][j], I[i + 1][j], I[i + 1][j + 1], I[i][j + 1]])
        P, F = np.array(V), np.array(F)
    q = Part(P, F, np.zeros((len(F), 4, 2)), mat, ang, tint); fc = np.stack([P[f[f >= 0]].mean(0) for f in q.F]); bad = np.sum(q.fn() * fc, 1) < 0
    for i in np.nonzero(bad)[0]: m = (q.F[i] >= 0).sum(); q.F[i, :m] = q.F[i, :m][::-1].copy()
    q.UV = boxuv(q.P, q.F, grain, uvo); return q.move(c[0], c[1], c[2] + (0 if mid else h[2]))


def _offset(R, e):
    """inset a closed ring by e (outside is to the right of the walking direction)"""
    d0 = nrm(R - np.roll(R, 1, 0)); d1 = nrm(np.roll(R, -1, 0) - R); n0 = np.stack([d0[:, 1], -d0[:, 0]], 1); n1 = np.stack([d1[:, 1], -d1[:, 0]], 1)
    return R - e * (n0 + n1) / np.maximum(.35, 1 + np.sum(n0 * n1, 1))[:, None]


def prism(poly, z0, z1, mat, r=.003, seg=1, holes=(), grain=None, uvo=(0, 0), tint=1.0, ang=50, top=True, bottom=True, rb=None):
    """polygon (CCW) extruded along z with rounded top and bottom edges"""
    def ccw(p, s):
        p = np.asarray(p, float); x, y = p[:, 0], p[:, 1]; A = np.sum(x * np.roll(y, -1) - np.roll(x, -1) * y); return p if A * s > 0 else p[::-1]
    rings = [ccw(poly, 1)] + [ccw(h, -1) for h in holes]; rb = r if rb is None else rb; lev = []
    if grain is None and mat.startswith(BRUSHED): grain = "xyz"[int(np.argmax(np.r_[np.ptp(rings[0], axis=0), z1 - z0]))]
    a = np.radians(90 * np.arange(seg + 1) / max(1, seg)) if seg else np.array([0.0])
    if rb > 0 and seg: lev += [(rb * (1 - math.sin(t)), z0 + rb * (1 - math.cos(t))) for t in a]
    else: lev.append((0, z0))
    if r > 0 and seg: lev += [(r * (1 - math.sin(t)), z1 - r * (1 - math.cos(t))) for t in a[::-1]]
    else: lev.append((0, z1))
    P, F, UV, W, k0 = [], [], [], [], 0; caps = {0: [], len(lev) - 1: []}
    for R in rings:
        n = len(R); L = np.r_[0, np.cumsum(np.linalg.norm(np.roll(R, -1, 0) - R, axis=1))]
        for i, (e, z) in enumerate(lev):
            q = _offset(R, e) if e > 0 else R; P.append(np.c_[q, np.full(n, z)])
            if i in caps: caps[i].append((q, k0 + i * n))
        for i in range(len(lev) - 1):
            for j in range(n):
                jj = (j + 1) % n; F.append([k0 + i * n + j, k0 + i * n + jj, k0 + (i + 1) * n + jj, k0 + (i + 1) * n + j])
                q = np.array([[L[j], lev[i][1]], [L[j + 1], lev[i][1]], [L[j + 1], lev[i + 1][1]], [L[j], lev[i + 1][1]]])
                UV.append(q if grain is None else guv(q[:, 1], q[:, 0]) if grain == "z" else guv(q[:, 0], q[:, 1])); W.append(np.nan)
        k0 += n * len(lev)
    P = np.concatenate(P)
    for i, up in ((0, False), (len(lev) - 1, True)):
        if not (top if up else bottom): continue
        v, t = triangulate(caps[i][0][0], [c[0] for c in caps[i][1:]]); # triangulate() keeps ring order for CCW outer / flips holes itself
        ids = _match(v, np.concatenate([c[0] for c in caps[i]]), np.concatenate([np.arange(len(c[0])) + c[1] for c in caps[i]])); T = ids[t]; T = T if up else T[:, ::-1]
        F2 = np.c_[T, np.full(len(T), -1)]; e1, e2 = v[t[:, 1]] - v[t[:, 0]], v[t[:, 2]] - v[t[:, 0]]; A = float(np.sum(np.abs(e1[:, 0] * e2[:, 1] - e1[:, 1] * e2[:, 0]))) / 2; F += F2.tolist(); UV += list(boxuv(P, F2, grain if grain != "z" else None)); W += [A] * len(T)
    return Part(P, F, np.asarray(UV) + np.asarray(uvo, float), mat, ang, tint, np.array(W, float))


def _match(v, ref, ids):
    from scipy.spatial import cKDTree
    return ids[cKDTree(ref).query(v)[1]]


def circle(r, n=24, c=(0, 0), a0=0.0): a = np.linspace(0, 2 * PI, n, endpoint=False) + a0; return np.stack([c[0] + r * np.cos(a), c[1] + r * np.sin(a)], 1)


def rrect(w, h, r, n=4, c=(0, 0)):
    """rounded rectangle, CCW, n segments per corner"""
    if r <= 0: return np.array([(-w / 2, -h / 2), (w / 2, -h / 2), (w / 2, h / 2), (-w / 2, h / 2)]) + np.asarray(c, float)
    r = min(r, w / 2 - 1e-6, h / 2 - 1e-6); P = []
    for sx, sy, a0 in ((1, -1, -90), (1, 1, 0), (-1, 1, 90), (-1, -1, 180)):
        for i in range(n + 1): a = math.radians(a0 + 90 * i / n); P.append((sx * (w / 2 - r) + r * math.cos(a), sy * (h / 2 - r) + r * math.sin(a)))
    return np.array(P) + np.asarray(c, float)


def fillet(pts, rad, n=4, closed=False):
    """round the corners of a 3-D polyline; rad = scalar or one radius per point"""
    P = np.asarray(pts, float); m = len(P); R = np.broadcast_to(np.asarray(rad, float), (m,)); out = []
    for i in range(m):
        if (not closed and i in (0, m - 1)) or R[i] <= 0: out.append(P[i]); continue
        a, b, c = P[i - 1], P[i], P[(i + 1) % m]; u, v = nrm(a - b), nrm(c - b); cs = float(u @ v); phi = PI - math.acos(max(-1, min(1, cs)))
        if phi < 1e-3: out.append(b); continue
        lim = .499 * min(np.linalg.norm(a - b), np.linalg.norm(c - b)); t = min(R[i] * math.tan(phi / 2), lim); r = t / math.tan(phi / 2); ctr = b + nrm(u + v) * (r / math.cos(phi / 2))
        p0, p1 = b + u * t, b + v * t; e0, e1 = nrm(p0 - ctr), nrm(p1 - ctr); k = max(1, round(n * phi / (PI / 2)))
        for j in range(k + 1): f = j / k; out.append(ctr + r * (math.sin((1 - f) * phi) * e0 + math.sin(f * phi) * e1) / math.sin(phi))
    return np.array(out)


def catmull(pts, n=6, closed=False):
    """smooth curve through points, n steps per span"""
    P = np.asarray(pts, float); m = len(P); out = []
    for i in range(m if closed else m - 1):
        g = (lambda k: P[k % m]) if closed else (lambda k: P[k] if 0 <= k < m else (2 * P[0] - P[1] if k < 0 else 2 * P[-1] - P[-2])); a, b, c, d = g(i - 1), g(i), g(i + 1), g(i + 2)
        for j in range(n): t = j / n; out.append(.5 * (2 * b + (c - a) * t + (2 * a - 5 * b + 4 * c - d) * t * t + (3 * b - a - 3 * c + d) * t ** 3))
    if not closed: out.append(P[-1])
    return np.array(out)


def frames(P, closed=False, up=None):
    """tangent, side, up vectors along a polyline (parallel transport); also the mitre direction and stretch"""
    n = len(P); d = nrm(np.diff(np.r_[P, P[:1]] if closed else P, axis=0)); T = np.zeros((n, 3)); B = np.zeros((n, 3)); K = np.ones(n)
    for i in range(n):
        a = d[i - 1] if (closed or i > 0) else d[0]; b = d[i] if (closed or i < n - 1) else d[-1]; T[i] = nrm(a + b); cs = max(-1, min(1, float(a @ b)))
        if cs < 1 - 1e-9: B[i] = nrm(b - a); K[i] = 1 / max(.3, math.sqrt((1 + cs) / 2))
    ref = np.asarray(up, float) if up is not None else np.array([0, 0, 1.0]) if abs(T[0][2]) < .9 else np.array([1.0, 0, 0]); u = nrm(ref - T[0] * (ref @ T[0])); U = [u]
    for i in range(1, n):
        v = np.cross(T[i - 1], T[i]); s = np.linalg.norm(v)
        if s > 1e-9: u = rotm(v, math.degrees(math.atan2(s, float(T[i - 1] @ T[i])))) @ u
        u = nrm(u - T[i] * (u @ T[i])); U.append(u)
    U = np.array(U)
    if closed:
        v = np.cross(T[-1], T[0]); s = np.linalg.norm(v); e = rotm(v, math.degrees(math.atan2(s, float(T[-1] @ T[0])))) @ U[-1] if s > 1e-9 else U[-1]
        a = math.atan2(float(np.cross(e, U[0]) @ T[0]), float(e @ U[0]))
        for i in range(n): U[i] = rotm(T[i], math.degrees(a * i / n)) @ U[i]
    return T, np.cross(U, T), U, B, K


def tube(path, r, mat, seg=10, closed=False, caps="bevel", sec=None, up=None, ang=50, grain=False, uvo=(0, 0), tint=1.0, phase=0.0, e=None, ne=2):
    """sweep a circle (radius r, scalar or per point) or a section polygon `sec` ((side, up) metres, scaled by r) along a polyline.
    caps: None | 'flat' | 'bevel' | 'round'"""
    P = np.asarray(path, float); n0 = len(P); rr = np.broadcast_to(np.asarray(1.0 if (r is None) else r, float), (n0,)).astype(float).copy()
    C = np.stack([np.cos(2 * PI * np.arange(seg) / seg + phase), np.sin(2 * PI * np.arange(seg) / seg + phase)], 1) if sec is None else np.asarray(sec, float); m = len(C)
    ext = 1.0 if sec is None else np.abs(C).max(0).min()
    if not closed and caps in ("bevel", "round"):
        t0, t1 = nrm(P[1] - P[0]), nrm(P[-1] - P[-2]); L0, L1 = np.linalg.norm(P[1] - P[0]), np.linalg.norm(P[-1] - P[-2])
        def end(p, t, R, L):
            w = R * ext; b = min(e if e is not None else min(.3 * w, .003) if caps == "bevel" else w, w * .98, L * .45); k = 1 if caps == "bevel" else ne; A = np.radians(90 * np.arange(k + 1) / k)
            return [p + t * b * (1 - math.cos(a)) for a in A], [(w - b + b * math.sin(a)) / ext for a in A]
        a, ra = end(P[0], t0, rr[0], L0); b, rb = end(P[-1], -t1, rr[-1], L1); P = np.r_[np.array(a), P[1:-1], np.array(b[::-1])]; rr = np.r_[ra, rr[1:-1], rb[::-1]]
    n = len(P); T, Sd, U, B, K = frames(P, closed, up); O = (C[None, :, 0, None] * Sd[:, None] + C[None, :, 1, None] * U[:, None]) * rr[:, None, None]
    O += B[:, None] * (np.sum(O * B[:, None], -1) * (K[:, None] - 1))[..., None]; V = (P[:, None] + O).reshape(-1, 3)
    pl = np.r_[0, np.cumsum(np.linalg.norm(np.roll(C, -1, 0) - C, axis=1))] * (float(np.mean(rr)) if sec is None else 1.0); L = np.r_[0, np.cumsum(np.linalg.norm(np.diff(np.r_[P, P[:1]] if closed else P, axis=0), axis=1))]
    i, j = np.meshgrid(np.arange(n if closed else n - 1), np.arange(m), indexing="ij"); i, j = i.ravel(), j.ravel(); i1, j1 = (i + 1) % n, (j + 1) % m
    F = np.stack([i * m + j, i * m + j1, i1 * m + j1, i1 * m + j], 1); al = np.stack([L[i], L[i], L[i + 1], L[i + 1]], 1); ac = np.stack([pl[j], pl[j + 1], pl[j + 1], pl[j]], 1)
    UV = guv(al, ac) if grain else np.stack([ac, al], -1); W = np.full(len(F), np.nan)
    if caps and not closed:
        for ring, rev, k in ((0, True, 0), (n - 1, False, -1)):
            t = np.array([[0, a, a + 1] for a in range(1, m - 1)]) + ring * m; t = t[:, ::-1] if rev else t; F2 = np.c_[t, np.full(len(t), -1)]; c2 = np.stack([C[(t - ring * m)][..., 0], C[(t - ring * m)][..., 1]], -1) * rr[k]
            U2 = np.zeros((len(t), 4, 2)); U2[:, :3] = c2; A = np.linalg.norm(np.sum(np.cross(V[t[:, 1]] - V[t[:, 0]], V[t[:, 2]] - V[t[:, 0]]), 0)) / 2
            F, UV, W = np.r_[F, F2], np.r_[UV, U2], np.r_[W, np.full(len(t), A)]
    q = Part(V, F, UV + np.asarray(uvo, float), mat, ang, tint, W)
    if not closed:   # joints: the end rings sit in another piece, look at the light a little further along
        h = min(3.0 * float(np.mean(rr)) * ext if sec is None else 2.0 * float(np.abs(C).max()), .3 * L[-1]); D = L - L[0]; sh = np.maximum(0, h - D) - np.maximum(0, h - (L[-1] - D)); q.Q = q.P + np.repeat(T * sh[:, None], m, 0)
    return q


def lathe(prof, mat, seg=24, ang=38, uvo=(0, 0), tint=1.0, a0=0.0, sweep=360.0, wood=False):
    """revolve (r, z) points about z; list them bottom-centre -> outside -> top-centre for outward normals"""
    pr = np.asarray(prof, float); full = sweep >= 359.99; m = seg if full else seg + 1; th = math.radians(a0) + np.radians(sweep) * np.arange(seg + 1) / seg; V, idx = [], []
    for r, z in pr:
        if r < 1e-7: idx.append([len(V)] * (seg + 1)); V.append((0, 0, z))
        else: b = len(V); idx.append([b + (j % m if full else j) for j in range(seg + 1)]); V += [(r * math.cos(t), r * math.sin(t), z) for t in th[:m]]
    V = np.array(V); F, UV = [], []; L = np.r_[0, np.cumsum(np.linalg.norm(np.diff(pr, axis=0), axis=1))]; rm = pr[:, 0].max()
    for i in range(len(pr) - 1):
        (r0, z0), (r1, z1) = pr[i], pr[i + 1]
        if r0 < 1e-7 and r1 < 1e-7: continue
        side = abs(z1 - z0) > abs(r1 - r0) * .8; rr = max(r0, r1) if side else rm
        for j in range(seg):
            f = [idx[i][j], idx[i][j + 1], idx[i + 1][j + 1], idx[i + 1][j]]; g = [(i, j), (i, j + 1), (i + 1, j + 1), (i + 1, j)]
            if r0 < 1e-7: f, g = [f[0], f[2], f[3], -1], [g[0], g[2], g[3], g[3]]
            elif r1 < 1e-7: f, g = [f[0], f[1], f[2], -1], [g[0], g[1], g[2], g[2]]
            uv = [(th[b] * rr, L[a]) for a, b in g] if side else [(pr[a][0] * math.cos(th[b]), pr[a][0] * math.sin(th[b])) for a, b in g]
            F.append(f); UV.append([guv(np.array(q[1] if side else q[0]), np.array(q[0] if side else q[1])) for q in uv] if wood else uv)
    return Part(V, F, np.asarray(UV, float) + np.asarray(uvo, float), mat, ang, tint)


def arc(cx, cz, r, a0, a1, n):
    """profile points on a circle (degrees)"""
    return [(cx + r * math.cos(math.radians(a0 + (a1 - a0) * i / n)), cz + r * math.sin(math.radians(a0 + (a1 - a0) * i / n))) for i in range(n + 1)]


def loft(sec, mat, closed=True, caps=False, ang=60, uvo=(0, 0), tint=1.0, wmode="angle", swap=False, two=False, ao=True):
    """skin a stack of sections (m, n, 3); CCW sections seen against the stacking direction give outward normals"""
    G = np.asarray(sec, float); m, n = G.shape[:2]; V = G.reshape(-1, 3); nn = n if closed else n - 1
    dl = np.linalg.norm(np.diff(np.concatenate([G, G[:, :1]], 1) if closed else G, axis=1), axis=2); pl = np.c_[np.zeros(m), np.cumsum(dl, 1)]; pl = np.broadcast_to(pl.max(0) * 0 + np.median(pl, 0), pl.shape)
    al = np.r_[0, np.cumsum(np.max(np.linalg.norm(np.diff(G, axis=0), axis=2), 1))]
    i, j = np.meshgrid(np.arange(m - 1), np.arange(nn), indexing="ij"); i, j = i.ravel(), j.ravel(); j1 = (j + 1) % n
    F = np.stack([i * n + j, i * n + j1, (i + 1) * n + j1, (i + 1) * n + j], 1); UV = np.stack([np.stack([pl[i, j], pl[i, j + 1], pl[i + 1, j + 1], pl[i + 1, j]], 1), np.stack([al[i], al[i], al[i + 1], al[i + 1]], 1)], -1); W = None
    if caps:
        for ring, rev in ((0, True), (m - 1, False)):
            c = G[ring].mean(0); V = np.r_[V, [c]]; k = len(V) - 1; t = np.stack([np.full(n, k), ring * n + np.arange(n), ring * n + (np.arange(n) + 1) % n], 1); t = t[:, ::-1] if rev else t
            F2 = np.c_[t, np.full(n, -1)]; F = np.r_[F, F2]; UV = np.r_[UV, boxuv(V, F2)]
    if swap: UV = UV[..., ::-1]
    return Part(V, F, UV + np.asarray(uvo, float), mat, ang, tint, W, wmode, ao, two)


def sheet(G, mat, ang=60, two=True, tint=1.0, uv=None, ao=False, uvo=(0, 0)):
    """open grid surface (m, n, 3), normal = d/dn x d/dm"""
    p = loft(G, mat, closed=False, ang=ang, tint=tint, two=two, ao=ao, uvo=uvo)
    if uv is not None: uv = np.asarray(uv, float).reshape(-1, 2); p.UV = uv[p.F]
    return p


def wobble(P, amp, freq=9.0, seed=0):
    """smooth pseudo noise in [-amp, amp] (sum of sines, deterministic)"""
    r = np.random.default_rng(1000 + seed); P = np.asarray(P, float); v = np.zeros(P.shape[:-1])
    for k in range(5): d = nrm(r.normal(size=3)) * freq * (.6 + .35 * k); v = v + np.sin(P @ d + r.random() * 6.28) / (1 + .5 * k)
    return amp * v / 2.6


def rings_rect(w, d, rad, prof, nc=4, bow=0.0, nb=0):
    """stack of rounded rectangles: prof = [(inset, z)]; rad = corner radius or (back, front); radii shrink with the inset; nb extra points per side, bow = outward bow"""
    rb, rf = (rad, rad) if np.isscalar(rad) else rad; out = []
    for ins, z in prof:
        W, D = w / 2 - ins, d / 2 - ins; rr = lambda r: min(max(r - ins, .15 * min(W, D) if ins > 0 else r), W - 1e-5, D - 1e-5); p = []; C = ((1, -1, -90, rb), (1, 1, 0, rf), (-1, 1, 90, rf), (-1, -1, 180, rb))
        for c, ((sx, sy, a0, r), (tx, ty)) in enumerate(zip(C, ((0, 1), (-1, 0), (0, -1), (1, 0)))):
            R = rr(r)
            for i in range(nc + 1): a = math.radians(a0 + 90 * i / nc); p.append((sx * (W - R) + R * math.cos(a), sy * (D - R) + R * math.sin(a)))
            L = 2 * (D if tx == 0 else W) - R - rr(C[(c + 1) % 4][3]); q = p[-1]
            for k in range(1, nb + 1): f = k / (nb + 1); b = bow * 4 * f * (1 - f); p.append((q[0] + tx * L * f + (ty * b), q[1] + ty * L * f - (tx * b)))
        out.append(np.c_[np.array(p), np.full(len(p), z)])
    return np.array(out)


def cushion(w, d, h, mat, crown=.02, rad=.035, edge=.018, q=0, seed=0, noise=.003, piping=None, pr=.0045, tint=1.0, dish=0.0, c=(0, 0, 0), bottom=True):
    """box cushion with crowned top, softly bulging sides, optional piping cord. Origin = centre of the underside."""
    nc, nb = S(q, 6, 2, 1), S(q, 4, 1, 0); half = min(w, d) / 2; ins = [i for i in S(q, (.02, .05, .1, .17, .26, .36), (.05, .17, .3), (.12,)) if i < half - .02]
    e = edge; top = [(e * (1 - math.cos(math.radians(a))), h - e + e * math.sin(math.radians(a))) for a in S(q, (0, 30, 60, 90), (0, 45, 90), (0, 90))]; bz = lambda i: h + crown * (1 - (1 - (i - e) / (half - e)) ** 2.2) if i > e else h
    prof = ([(e, 0.0)] if bottom else []) + [(e * .3, e * .3), (0, e)] + [(-.35 * noise - .004, h * .5)] * (q == 0) + top + [(e + i, bz(e + i)) for i in ins if e + i < half - .01]
    G = rings_rect(w, d, rad, prof, nc, .0, nb)
    if noise: G[..., 2] += wobble(G, noise, 11, seed) * np.clip((G[..., 2] - .3 * h) / (.7 * h), 0, 1); k = wobble(G, noise * .6, 14, seed + 7); r = nrm(G[..., :2]); G[..., :2] += r * k[..., None]
    if dish: rr = np.clip(1 - (G[..., 0] / (w * .42)) ** 2, 0, 1) * np.clip(1 - (G[..., 1] / (d * .42)) ** 2, 0, 1); G[..., 2] -= dish * rr * (G[..., 2] > h * .8)
    p = loft(G, mat, caps=True, ang=75, tint=tint); p.UV = boxuv(p.P, p.F); out = [p]
    if piping and q < 2:
        for ii in ([len(prof) - len([i for i in ins if e + i < half - .01]) - len(top) + 1, 2 if bottom else 1][: S(q, 2, 1, 0)]):
            R = G[min(ii, len(G) - 1)]; o = nrm(R - R.mean(0)) * np.array([1, 1, 0]); out.append(tube(R + nrm(o) * pr * .55, pr, piping, seg=S(q, 5, 4, 3), closed=True, tint=tint))
    return [x.move(*c) for x in out]


def pillow(w, h, t, mat, q=0, seed=0, piping=None, pr=.004, pinch=.030, noise=.004, tint=1.0, power=.40, rc=.030, crease=.22, slump=0.0):
    """knife-edge scatter cushion in the xy plane (w along x, h along y, thickness t along z), centred: concave seams, soft ears, creases that
    run out of the corners; slump pushes the filling towards -y"""
    nc, nb, nr = S(q, 4, 2, 1), S(q, 6, 2, 1), S(q, 6, 3, 2); R = rings_rect(w, h, rc, [(0, 0)], nc, -pinch * min(w, h), nb)[0][:, :2]; n = len(R); rho = np.r_[1, 1 - (np.arange(1, nr) / nr) ** 1.35 * .985]; rho = rho if q < 2 else np.array([1, .55]); out = []
    for s in (1, -1):
        G = np.stack([R * r for r in rho]); X, Y = G[..., 0] / (w / 2), G[..., 1] / (h / 2); b = np.clip((1 - np.clip(np.abs(X), 0, 1) ** 2.7) * (1 - np.clip(np.abs(Y), 0, 1) ** 2.7), 0, 1) ** power; b = b * (1 - slump * Y); b[0] = 0
        if crease and q == 0:
            for sx in (-1, 1):
                for sy in (-1, 1): dx, dy = w / 2 - sx * G[..., 0], h / 2 - sy * G[..., 1]; d = np.hypot(dx, dy); ph = np.arctan2(dy, dx); b = b * (1 - crease * np.exp(-(d / .085) ** 2) * (.5 + .5 * np.cos(ph * 13 + seed + sx)))
        Z = s * t / 2 * b; P = np.stack([G[..., 0], G[..., 1], Z], -1); P[1:, :, 2] += s * (wobble(P * [1, 1, .2], noise, 12, seed + (s > 0)) * b)[1:]
        P = P if s > 0 else P[:, ::-1]; m = len(rho); V = np.r_[P.reshape(-1, 3), [[0, 0, s * t / 2]]]; i, j = np.meshgrid(np.arange(m - 1), np.arange(n), indexing="ij"); i, j = i.ravel(), j.ravel(); j1 = (j + 1) % n
        F = np.r_[np.stack([i * n + j, i * n + j1, (i + 1) * n + j1, (i + 1) * n + j], 1), np.stack([(m - 1) * n + np.arange(n), (m - 1) * n + (np.arange(n) + 1) % n, np.full(n, m * n), np.full(n, -1)], 1)]; out.append(Part(V, F, boxuv(V, F), mat, 80, tint, None, "angle"))
    m = _weld(out)
    if piping and q < 2: return [m, tube(np.c_[R * (1 + pr * .5 / (min(w, h) / 2)), np.zeros(n)], pr, piping, seg=S(q, 5, 4, 3), closed=True, tint=tint, ang=80)]
    return [m]


def _weld(parts, tol=1e-6):
    P = np.concatenate([p.P for p in parts]); k = np.cumsum([0] + [len(p.P) for p in parts]); F = np.concatenate([np.where(p.F < 0, -1, p.F + o) for p, o in zip(parts, k)]); u, inv = np.unique(np.round(P / tol).astype(np.int64), axis=0, return_inverse=True)
    inv = inv.ravel(); first = np.full(len(u), -1); first[inv[::-1]] = np.arange(len(P))[::-1]; F = np.where(F < 0, -1, inv[F]); a = parts[0]
    return Part(P[first], F, np.concatenate([p.UV for p in parts]), a.mat, a.ang, a.tint, None, a.wmode, a.ao, a.two)


def pad(spine, width, thick, mat, q=0, edge=.02, crown=.006, end=None, nc=None, nw=None, ang=75, tint=1.0, noise=0.0, seed=0, piping=None, pr=.004, nu=1, ps=5):
    """upholstered pad: a rounded-rectangle section swept along a spine in the yz plane ((y, z) points, seat side = left of the walking direction seen from +x ... = `up`).
    width / thick = scalar or per point; nu = subdivisions of the underside (needed when the pad is dished afterwards); ps = sides of the piping"""
    Y = np.asarray(spine, float); n = len(Y); W = np.broadcast_to(np.asarray(width, float), (n,)).astype(float); H = np.broadcast_to(np.asarray(thick, float), (n,)).astype(float); nc = nc or S(q, 3, 2, 1); nw = nw or S(q, 4, 2, 1)
    d = np.gradient(Y, axis=0); d = nrm(d); N = np.stack([-d[:, 1], d[:, 0]], 1); ed = edge if end is None else end; ne = S(q, 3, 2, 1); A = np.radians(90 * np.arange(ne) / ne); rows = []
    for a in A: rows.append((Y[0] + d[0] * ed * (1 - math.cos(a)), N[0], W[0] - 2 * ed * (1 - math.sin(a)), H[0] - 2 * min(ed, H[0] * .49) * (1 - math.sin(a))))
    ss = np.r_[0, np.cumsum(np.linalg.norm(np.diff(Y, axis=0), axis=1))]
    for i in range(n):
        if ed * .999 < ss[i] < ss[-1] - ed * .999: rows.append((Y[i], N[i], W[i], H[i]))
    i0 = len(A); rows.insert(i0, (Y[0] + d[0] * ed, N[0], W[0], H[0])); rows.append((Y[-1] - d[-1] * ed, N[-1], W[-1], H[-1]))
    for a in A[::-1]: rows.append((Y[-1] - d[-1] * ed * (1 - math.cos(a)), N[-1], W[-1] - 2 * ed * (1 - math.sin(a)), H[-1] - 2 * min(ed, H[-1] * .49) * (1 - math.sin(a))))
    G = []
    for p, nn, w, h in rows:
        r = min(edge, h * .49, w * .49); s = []
        for sx, sy, a0 in ((1, -1, -90), (1, 1, 0)):
            for k in range(nc + 1): a = math.radians(a0 + 90 * k / nc); s.append((sx * (w / 2 - r) + r * math.cos(a), sy * (h / 2 - r) + r * math.sin(a)))
        x0 = w / 2 - r; f = min(1, h / max(1e-6, H.max()))
        for k in range(1, nw): x = x0 - 2 * x0 * k / nw; s.append((x, h / 2 + crown * f * (1 - (x / x0) ** 2)))
        for sx, sy, a0 in ((-1, 1, 90), (-1, -1, 180)):
            for k in range(nc + 1): a = math.radians(a0 + 90 * k / nc); s.append((sx * (w / 2 - r) + r * math.cos(a), sy * (h / 2 - r) + r * math.sin(a)))
        for k in range(1, nu): s.append((-x0 + 2 * x0 * k / nu, -h / 2))
        s = np.array(s); G.append(np.stack([s[:, 0], p[0] + nn[0] * s[:, 1], p[1] + nn[1] * s[:, 1]], 1))
    G = np.array(G)[:, ::-1]
    if noise: k = wobble(G, noise, 12, seed); c = G.mean(1, keepdims=True); G = G + nrm(G - c) * k[..., None]
    p = loft(G, mat, ang=ang, tint=tint); m = G.shape[1]; lad = []; i = j = 0
    # end caps: strip between underside and top, matched across the width, so that it follows a pad that is dished afterwards
    lo = [*range(nc, -1, -1), *range(m - 1, m - nu, -1), *range(m - nu, m - nu - nc - 1, -1)]; hi = list(range(nc + 1, 3 * nc + nw + 2)); xl, xh = s[lo, 0], s[hi, 0]
    while i < len(lo) - 1 or j < len(hi) - 1:
        if j == len(hi) - 1 or (i < len(lo) - 1 and xl[i + 1] >= xh[j + 1]): t = (lo[i], lo[i + 1], hi[j]); i += 1
        else: t = (lo[i], hi[j + 1], hi[j]); j += 1
        lad.append([m - 1 - a for a in t] + [-1])
    L0 = np.array(lad); L1 = np.where(L0 < 0, -1, L0 + (len(G) - 1) * m); rv = lambda L: np.array([[*[x for x in f if x >= 0][::-1], *[-1] * int((f < 0).sum())] for f in L]); c0, c1 = G[0].mean(0) - G[2].mean(0), G[-1].mean(0) - G[-3].mean(0)
    face = lambda L, c: L if np.sum(Part(p.P, L, np.zeros((len(L), 4, 2)), mat).fn().sum(0) * c) > 0 else rv(L)
    p.F = np.r_[p.F, face(L0, c0), face(L1, c1)]; p.UV = boxuv(p.P, p.F); out = [p]
    if piping and q < 2:
        m = G.shape[1]; j = [m - 1 - (nc + 1 + nc // 2), m - 1 - (nc + 1 + nc + nw + (nc - nc // 2))]
        path = np.r_[G[1:-1, j[0]], G[1:-1, j[1]][::-1]]; out.append(tube(path, pr, piping, seg=S(q, ps, min(ps, 4), 3), closed=True, tint=tint))
    return out


def screw(at, d, r=.004, mat="steel_brushed", q=0, h=None):
    """domed screw head"""
    if q: return None
    h = h or r * .42; return lathe([(r, -.001), (r * .94, h * .5), (r * .62, h * .94), (0, h * 1.04)], mat, seg=7, ang=70).aim(d, at)


def wraps(path, r, pitch, mat, amp=.0013, seg=6, tint=1.0, caps=None, closed=False, up=None, seed=0, noise=.0002):
    """rail wound with cord: one ridge per turn (real geometry)"""
    P = np.asarray(path, float); L = np.r_[0, np.cumsum(np.linalg.norm(np.diff(P, axis=0), axis=1))]; n = max(2, int(round(L[-1] / pitch))); s = np.linspace(0, L[-1], 2 * n + 1); Q = np.stack([np.interp(s, L, P[:, k]) for k in range(3)], 1)
    R = np.where(np.arange(len(s)) % 2 == 1, r + amp, r - amp); rn = np.random.default_rng(seed); R = R + rn.normal(size=len(R)) * noise
    return tube(Q, R, mat, seg=seg, caps=caps, closed=closed, tint=tint, up=up, ang=179)


def ropes(A, B, r, mat, seg=5, nseg=2, rng=None, bulge=0.0, out=None, var=.12, ang=179, jitter=0.0):
    """many cords at once: straight or slightly bowed round bars from A[i] to B[i] (open ends, hide them inside the rails)"""
    A, B = np.asarray(A, float), np.asarray(B, float); k = len(A); rng = rng or np.random.default_rng(5); d = nrm(B - A); ref = np.where(np.abs(d[:, 2:3]) < .9, [[0, 0, 1.0]], [[1.0, 0, 0]]); s = nrm(np.cross(ref, d)); u = np.cross(d, s)
    t = np.linspace(0, 1, nseg + 1); a = 2 * PI * np.arange(seg) / seg; o = (out if out is not None else np.zeros((k, 3))) * bulge; J = rng.normal(size=(k, nseg + 1, 3)) * jitter; J[:, 0] = J[:, -1] = 0
    C = A[:, None] + (B - A)[:, None] * t[None, :, None] + o[:, None] * (4 * t * (1 - t))[None, :, None] + J
    V = (C[:, :, None] + r * (np.cos(a)[None, None, :, None] * s[:, None, None] + np.sin(a)[None, None, :, None] * u[:, None, None])).reshape(-1, 3); i, j, m = np.meshgrid(np.arange(k), np.arange(nseg), np.arange(seg), indexing="ij"); i, j, m = i.ravel(), j.ravel(), m.ravel(); m1 = (m + 1) % seg; W = nseg + 1; ix = lambda i, j, m: (i * W + j) * seg + m
    F = np.stack([ix(i, j, m), ix(i, j, m1), ix(i, j + 1, m1), ix(i, j + 1, m)], 1); L = np.linalg.norm(B - A, axis=1); w = 2 * PI * r / seg; ou, ov = rng.random(k), rng.random(k); v0, v1 = L[i] * t[j] + ov[i], L[i] * t[j + 1] + ov[i]
    UV = np.stack([np.stack([m * w + ou[i], v0], 1), np.stack([(m + 1) * w + ou[i], v0], 1), np.stack([(m + 1) * w + ou[i], v1], 1), np.stack([m * w + ou[i], v1], 1)], 1); p = Part(V, F, UV, mat, ang); p.C = np.repeat(1 - var * rng.random(k), W * seg)[:, None] * np.ones(3)
    e = np.clip(t, min(.2, .016 / float(np.min(L))), 1 - min(.2, .016 / float(np.min(L)))) - t; p.Q = p.P + (np.repeat((B - A)[:, None] * e[None, :, None], seg, 1)).reshape(-1, 3); return p


def along(path, s):
    """points at the arc-length fractions s of a polyline"""
    P = np.asarray(path, float); L = np.r_[0, np.cumsum(np.linalg.norm(np.diff(P, axis=0), axis=1))]; return np.stack([np.interp(np.asarray(s) * L[-1], L, P[:, k]) for k in range(P.shape[1])], 1)


def resample(path, n, closed=False):
    P = np.asarray(path, float); Q = np.r_[P, P[:1]] if closed else P; L = np.r_[0, np.cumsum(np.linalg.norm(np.diff(Q, axis=0), axis=1))]; s = np.linspace(0, L[-1], n + (1 if closed else 0)); s = s[:-1] if closed else s
    return np.stack([np.interp(s, L, Q[:, k]) for k in range(Q.shape[1])], 1)


def pane(a, b, c, d, mat="glass_partition", kind=4, rnd=.37, t=0.0):
    """glass quad(s): corners CCW seen from the front, uv 0..1 + _PANE attribute; t > 0 adds the back face t behind"""
    A = np.array([a, b, c, d], float); w, h = np.linalg.norm(A[1] - A[0]), np.linalg.norm(A[3] - A[0]); uv = np.array([[(0, 0), (1, 0), (1, 1), (0, 1)]], float); p = Part(A, [[0, 1, 2, 3]], uv, mat, ao=False, two=True); p.pane = (w, h, rnd, kind); return p


def caster(q, r=.025, w=.016, gap=.012, off=.018, h=None, tyre="rubber_black", body="plastic_black", hub="plastic_grey", stem=True, yaw=0.0):
    """twin-wheel swivel caster; stem axis at the origin, floor at z=0, trailing towards -y before yaw. Returns parts, top of the hood = h"""
    h = h or 2.35 * r; out = []; sg = S(q, 14, 8, 6)
    if q == 2: return [rbox((2 * w + gap, 1.7 * r, h - r * .25), tyre, (0, -off, 0), seg=0).cut((0, 0, -1)).rz(yaw)]
    for s in (-1, 1):
        x = s * (gap / 2 + w / 2); prof = [(r * .36, -w / 2), (r * .80, -w / 2), (r, -w * .26), (r, w * .26), (r * .80, w / 2), (r * .36, w / 2)] if q == 0 else [(0, -w / 2), (r, -w / 2), (r, w / 2), (0, w / 2)]
        out.append(lathe(prof, tyre, seg=sg, ang=35).aim((1, 0, 0), (x, -off, r)))
        if q == 0: out.append(lathe([(0, -w * .56), (r * .34, -w * .56), (r * .41, -w * .42), (r * .41, w * .42), (r * .34, w * .56), (0, w * .56)][(0 if s < 0 else 2):(4 if s < 0 else 6)], hub, seg=9, ang=40).aim((1, 0, 0), (x, -off, r)))
    a = np.radians(np.linspace(-20, 200, S(q, 8, 5, 3))); R = r * 1.16; hood = [(-off + R * math.cos(t), r + R * math.sin(t)) for t in a]; sec = np.array([(p[0], p[1]) for p in hood])
    inner = np.array([(-off + r * .2 * math.cos(t), r + r * .2 * math.sin(t)) for t in a]); poly = np.r_[sec, inner[::-1]]
    out.append(prism(poly, -gap * .36, gap * .36, body, r=.0006 if q == 0 else 0, seg=1 if q == 0 else 0).xf(np.array([[0, 0, 1.0], [1, 0, 0], [0, 1, 0]])))
    if q == 0:
        b = np.radians(np.linspace(20, 150, 6)); xe = w + gap / 2 + .001      # hood: a closed 2 mm shell over both wheels
        out.append(loft(np.array([[(x, -off + e * math.cos(t), r + e * math.sin(t)) for x, e in ((-xe, R), (-w * .8, R + .0007), (w * .8, R + .0007), (xe, R), (xe, R - .0018), (-xe, R - .0018))] for t in b]), body, caps=True, ang=50).solid())
    if stem: out.append(lathe([(0, r * 1.5), (.0075, r * 1.5), (.0075, h - .002), (.0055, h), (0, h)], "steel_galv" if q == 0 else body, seg=S(q, 8, 5, 4)))
    return [p.rz(yaw) for p in out]


YZ = np.array([[0, 0, 1.0], [1, 0, 0], [0, 1, 0]])   # prism(poly = (y, z) points, x0, x1).xf(YZ) extrudes a side profile along x


def flatbar(path, w, h, mat, q, up=(0, 0, 1), r=.004, caps=True, **k):
    """rectangular tube along a polyline: h along `up`, w across"""
    return tube(path, None, mat, sec=rrect(w, h, min(r, .45 * min(w, h)) if q < 2 else 0, S(q, 2, 1, 1)), up=up, caps=S(q, "bevel", "flat", None) if caps else None, e=.0012, ang=50, **k)


def strip(path, w, mat, q, t=.0007, amp=.0012, seed=0, nx=None, tint=1.0, freq=16):
    """thin sheet (paper, cloth) along a (y, z) path, lying on the left of the walking direction; closed, both sides visible"""
    P = np.asarray(path, float); d = nrm(np.gradient(P, axis=0)); N = np.stack([-d[:, 1], d[:, 0]], 1); nx = nx or S(q, 8, 2, 1); X = np.linspace(-w / 2, w / 2, nx + 1); G = np.stack([np.c_[X, np.full(nx + 1, p[0]), np.full(nx + 1, p[1])] for p in P])
    a = amp + wobble(G, amp, freq, seed) if q == 0 else 0 * G[..., 0]; o = np.stack([np.zeros(len(P)), N[:, 0], N[:, 1]], 1)[:, None]; T, B = G + o * (a[..., None] + t), G + o * a[..., None]
    return loft(np.concatenate([T, B[:, ::-1]], 1), mat, caps=True, ang=50, tint=tint).solid().ghost()


def quad(a, b, c, d, mat, n=None, tint=1.0):
    """one flat facet; n = side it has to face"""
    P = np.array([a, b, c, d], float); F = np.array([[0, 1, 2, 3]]); p = Part(P, F, boxuv(P, F), mat, tint=tint, ao=False); return p if n is None or p.fn()[0] @ np.asarray(n, float) > 0 else p.flip()


SEG7 = {"0": "abcdef", "1": "bc", "2": "abged", "3": "abgcd", "4": "fgbc", "5": "afgcd", "6": "afgedc", "7": "abc", "8": "abcdefg", "9": "abcdfg", ".": "p", " ": "", "-": "g"}


def digits(txt, h, mat):
    """seven-segment readout in the xz plane, facing +y, starting at the viewer's left (= +x); origin at its lower left"""
    w, t, u, out = h * .5, h * .10, 0.0, []; H = {"a": (0, h - t, w, h), "g": (0, h / 2 - t / 2, w, h / 2 + t / 2), "d": (0, 0, w, t), "f": (0, h / 2, t, h), "b": (w - t, h / 2, w, h), "e": (0, 0, t, h / 2), "c": (w - t, 0, w, h / 2), "p": (0, 0, t, t)}
    for c in txt:
        for k in SEG7[c]: x0, z0, x1, z1 = H[k]; out.append(quad((-u - x0, 0, z0), (-u - x1, 0, z0), (-u - x1, 0, z1), (-u - x0, 0, z1), mat, (0, 1, 0)))
        u += h * (.22 if c == "." else .68)
    return out


def star(q, R, mat, zh=.098, ze=.068, n=5, a0=90, w=.036, h=.028, cr=.025, hub=.032, hh=.046, rng=None):
    """cast star base on twin casters: the arms taper and drop towards the wheels"""
    out = []; rng = rng or np.random.default_rng(3); rr = np.linspace(hub * .55, R, S(q, 6, 4, 2)); f = rr / R; sec = rrect(w, h, .010 if q < 2 else 0, S(q, 2, 1, 1))
    for i in range(n):
        a = a0 + 360 * i / n; out.append(tube(np.stack([rr, 0 * rr, zh + (ze - zh) * f ** 1.6], 1), 1.0 - .36 * f, mat, sec=sec, up=(0, 0, 1), caps=S(q, "round", "flat", "flat"), ne=3, e=.009, ang=60).rz(a)); c, s_ = math.cos(math.radians(a)), math.sin(math.radians(a))
        if q == 0: out.append(lathe([(0, ze - .0125), (.0115, ze - .0125), (.0125, ze - .0110), (.0125, ze + .0085), (.0090, ze + .0110), (0, ze + .0112)], mat, seg=12).move(R * .985 * c, R * .985 * s_, 0))
        out += [p.move(R * .985 * c, R * .985 * s_, 0) for p in caster(q, cr, .016, .011, .017, ze - .010, yaw=float(rng.uniform(0, 360)))]
    out.append(lathe([(0, zh - hh * .55), (hub * .92, zh - hh * .55), (hub, zh - hh * .45), (hub, zh + hh * .35), (hub * .90, zh + hh * .5), (0, zh + hh * .5)] if q == 0 else [(0, zh - hh * .5), (hub, zh - hh * .5), (hub, zh + hh * .5), (0, zh + hh * .5)], mat, seg=S(q, 24, 10, 5))); return out


# ------------------------------------------------------------------------------------------------ baking and export
_DIRS = None


def _dirs(n=64):
    """cosine-weighted hemisphere directions (Fibonacci)"""
    global _DIRS
    if _DIRS is None or len(_DIRS) != n:
        i = np.arange(n) + .5; r = np.sqrt(i / n); a = i * 2.399963229728653; _DIRS = np.stack([r * np.cos(a), r * np.sin(a), np.sqrt(np.maximum(0, 1 - i / n))], 1)
    return _DIRS


class Occluder:
    def __init__(s, geo, dist=.45, rays=48, floor=False):
        import bpy  # noqa: F401  (mathutils ships with it)
        from mathutils.bvhtree import BVHTree
        P, T, k, s.two = [], [], 0, []
        for p in geo.parts:
            if p.mat.startswith("glass") or not p.occl: continue
            for f in p.F: T.append([int(i) + k for i in f if i >= 0]); s.two.append(p.two)
            P += p.P.tolist(); k += len(p.P)
        s.t = BVHTree.FromPolygons(P, T, all_triangles=False, epsilon=0.0); s.dist, s.D = dist, _dirs(rays)

    def ao(s, p, n, D=None, spin=0.0):
        """visibility 0..1, or None when the point lies inside another solid"""
        from mathutils import Vector
        n = nrm(n); sg = 1.0 if n[2] >= 0 else -1.0; a = -1 / (sg + n[2]); b = n[0] * n[1] * a; t1 = np.array([1 + sg * n[0] ** 2 * a, sg * b, -sg * n[0]]); t2 = np.array([b, sg + n[1] ** 2 * a, -n[1]])
        D = s.D if D is None else D; c, i = math.cos(spin), math.sin(spin); W = (D[:, :1] * c - D[:, 1:2] * i) * t1 + (D[:, :1] * i + D[:, 1:2] * c) * t2 + D[:, 2:] * n; o = Vector(p + n * .0012); occ = 0.0; back = 0
        for w in W:
            loc, nn, idx, d = s.t.ray_cast(o, Vector(w), s.dist)
            if idx is None: continue
            if nn.dot(Vector(w)) > 0 and not s.two[idx]: back += 1; continue
            occ += 1 - d / s.dist
        m = len(W); return None if back > m * .5 else 1 - occ / max(1, m - back)


class Pair:
    """occlusion of a coarse LOD: against LOD0, and against the LOD itself where its surface lies inside the LOD0 solids"""
    def __init__(s, a, b): s.a, s.b = a, b
    def ao(s, *k): v = s.a.ao(*k); return s.b.ao(*k) if v is None else v


def _fit(occ, P, N, T, v, big=.055, cell=.032, kmax=18):
    """least-squares vertex baking: the corners of a large face often sit in a joint, their own occlusion would darken the whole face. Take samples all over the
    large faces and solve for the corner values whose interpolation comes closest; hardly visible (occluded) spots count less"""
    E = np.stack([np.linalg.norm(P[T[:, a]] - P[T[:, a - 1]], axis=1) for a in range(3)], 1).max(1); A = np.linalg.norm(np.cross(P[T[:, 1]] - P[T[:, 0]], P[T[:, 2]] - P[T[:, 0]]), axis=1) / 2; big_ = E > big
    if not big_.any(): return v
    T, A = T[big_], A[big_]; n = np.clip(np.ceil(A / cell ** 2), 3, kmax).astype(int); k = np.repeat(np.arange(len(T)), n); j = np.arange(len(k)); r1, r2 = np.mod(.5 + j * .7548776662, 1), np.mod(.5 + j * .5698402910, 1); f = r1 + r2 > 1; r1[f], r2[f] = 1 - r1[f], 1 - r2[f]
    B = np.stack([1 - r1 - r2, r1, r2], 1); X = np.einsum("ij,ijk->ik", B, P[T[k]]); M = nrm(np.einsum("ij,ijk->ik", B, N[T[k]])); D = _dirs(24); a = np.array([np.nan if (x := occ.ao(p, m, D, i * 2.399963)) is None else x for i, (p, m) in enumerate(zip(X, M))])
    ok = np.isfinite(a); u, inv = np.unique(T, return_inverse=True); inv = inv.reshape(T.shape)[k][ok]; B, a = B[ok], a[ok]; w = (A[k] / n[k])[ok] * (a + .05); m = len(u); x0 = v[u]
    if not len(a): return v
    m0 = np.bincount(inv.ravel(), (w[:, None] * B).ravel(), m); g = .06 * m0 + 1e-9; mul = lambda x: np.bincount(inv.ravel(), ((w * (B * x[inv]).sum(1))[:, None] * B).ravel(), m) + g * x
    x = x0.copy(); r = np.bincount(inv.ravel(), ((w * a)[:, None] * B).ravel(), m) + g * x0 - mul(x); C = 1 / (m0 + g); z = C * r; p = z.copy(); rz = r @ z      # conjugate gradients
    for _ in range(60):
        if rz < 1e-14: break
        q = mul(p); t = rz / (p @ q); x += t * p; r -= t * q; z = C * r; rn = r @ z; p = z + rn / rz * p; rz = rn
    v = v.copy(); v[u] = np.clip(x, 0, 1); return v


def _tris(p, cid):
    """faces -> corner triangles, quads split along the shorter diagonal"""
    q3 = p.F[:, 3] < 0; T = [cid[q3, :3]]; Q = cid[~q3]
    if len(Q):
        fq = p.F[~q3]; d0 = np.linalg.norm(p.P[fq[:, 0]] - p.P[fq[:, 2]], axis=1); d1 = np.linalg.norm(p.P[fq[:, 1]] - p.P[fq[:, 3]], axis=1); a = d0 <= d1 + 1e-9
        T += [Q[a][:, [0, 1, 2]], Q[a][:, [0, 2, 3]], Q[~a][:, [0, 1, 3]], Q[~a][:, [1, 2, 3]]]
    return np.concatenate(T)


def bake(geo, occ=None, strength=.85, floor=.12):
    """-> {material: (P, N, UV, C, I, pane)} welded, triangulated"""
    out = {}
    for p in geo.parts:
        N = p.normals(); m = p.F >= 0; fi, ci = np.nonzero(m); vi = p.F[fi, ci]; pos, nn, uv = p.P[vi], N[fi, ci], p.UV[fi, ci]
        key = np.c_[vi, np.round(nn * 200).astype(np.int64), np.round(uv * 2e5).astype(np.int64)]; u, first, inv = np.unique(key, axis=0, return_index=True, return_inverse=True); inv = inv.ravel()
        cid = np.full(p.F.shape, -1); cid[fi, ci] = inv; Pv, Nv, Uv, Vi = pos[first], nn[first], uv[first], vi[first]; ao = np.ones(len(first)); Qv = Pv if p.Q is None else p.Q[Vi]
        T = _tris(p, cid); A = np.linalg.norm(np.cross(Pv[T[:, 1]] - Pv[T[:, 0]], Pv[T[:, 2]] - Pv[T[:, 0]]), axis=1); T = T[A > 1e-12]
        if occ is not None and p.ao:
            k2 = np.c_[np.round(Qv * 5e3).astype(np.int64), np.round(Nv * 24).astype(np.int64)]; w, f2, i2 = np.unique(k2, axis=0, return_index=True, return_inverse=True); i2 = i2.ravel(); val = [occ.ao(Qv[i], Nv[i]) for i in f2]
            v = np.array([np.nan if x is None else x for x in val])[i2]
            if np.isnan(v).any():  # points buried in a joint take the value of their nearest visible neighbour in the piece
                good = ~np.isnan(v)
                if good.any():
                    E = _edges(cid); v2 = v.copy()
                    for _ in range(12):
                        bad = np.isnan(v2)
                        if not bad.any(): break
                        s_, c_ = np.zeros(len(v2)), np.zeros(len(v2)); a, b = E[:, 0], E[:, 1]; ok = ~np.isnan(v2[b]); np.add.at(s_, a[ok], v2[b][ok]); np.add.at(c_, a[ok], 1); f = bad & (c_ > 0); v2[f] = s_[f] / c_[f]
                    v = np.where(np.isnan(v2), np.nanmean(v), v2)
                else: v = np.full(len(v), .5)
            v = _fit(occ, Pv, Nv, T, v)
            ao = np.clip(1 - strength * (1 - v), floor, 1)
        t = np.asarray(p.tint, float); t = np.full(3, float(t)) if t.ndim == 0 else t; C = np.c_[np.broadcast_to(t, (len(first), 3)), ao]
        if p.C is not None: C[:, :3] *= p.C[Vi]
        d = out.setdefault(p.mat, [[], [], [], [], [], [], 0]); d[0].append(Pv); d[1].append(Nv); d[2].append(Uv); d[3].append(C); d[4].append(T + d[6]); d[5].append(np.broadcast_to(np.asarray(p.pane or (0, 0, 0, 0), float), (len(Pv), 4))); d[6] += len(Pv)
    return {k: [np.concatenate(x) for x in v[:6]] for k, v in out.items()}


def _edges(cid):
    E = []
    for a, b in ((0, 1), (1, 2), (2, 3), (3, 0), (2, 0)): m = (cid[:, a] >= 0) & (cid[:, b] >= 0); E.append(cid[m][:, [a, b]])
    E = np.concatenate(E); return np.r_[E, E[:, ::-1]]


_MAT = None


def materials():
    global _MAT
    if _MAT is None:
        _MAT = json.loads((ROOT / "data/materials.json").read_text()); f = ROOT / "data/materials.d/furniture_outdoor.json"
        if f.exists(): _MAT = {**json.loads(f.read_text()), **_MAT}
    return _MAT


def ground(g):
    """simplified legs reach the floor without their glides"""
    z = g.bbox()[0][2]
    for p in g.parts if abs(z) < .012 else (): p.P[p.P[:, 2] < max(z, 0) + (.003 if z > 0 else 0), 2] = 0
    return g


def save_asset(aid, fn, meta=None, ao=True, out=None, quiet=False, lods=(0, 1, 2)):
    """build all LODs, bake vertex AO against LOD0, write the GLB and the catalogue fragment"""
    meta = dict(meta or {}); G = {q: fn(q) for q in lods}; lo, hi = G[lods[0]].bbox()
    for q in lods[1:]: ground(G[q])
    if meta.pop("centre", True):   # origin = footprint centre
        c = (lo + hi) / 2; c[2] = 0
        for g in G.values():
            for p in g.parts: p.move(*-c)
        lo, hi = lo - c, hi - c
    for p in G[2].parts if 2 in G else ():      # a flat mirror face shows one single direction: far away a mid grey is closer to the look of a round chrome tube
        if p.mat == "chrome": p.mat, p.tint = "plastic_white", np.asarray(p.tint, float) * .55
    ad = meta.pop("ao_dist", .45); occ = Occluder(G[lods[0]], ad) if ao else None; k = Kit(); used = []
    for q in lods:
        part = k.part(f"LOD{q}")
        for m, (P, N, UV, C, I, pn) in bake(G[q], occ if q == lods[0] or not ao else Pair(occ, Occluder(G[q], ad))).items():
            if m not in materials(): print("WARNING unknown material", m, file=sys.stderr)
            C[0, 3] = min(C[0, 3], .996)      # meshkit leaves COLOR_0 out when everything is 1; a viewer that expects it then reads black
            part.tris(m, P, UV, I, N, C, pn if pn.any() else None); used.append(m)
    path = Path(out) if out else OUT / f"{aid}.glb"; path.parent.mkdir(parents=True, exist_ok=True); tmp = path.with_suffix(".tmp"); k.save(str(tmp), quiet=True); tmp.replace(path)
    tris = [k.parts[f"LOD{q}"].tri_count() for q in lods]; size = [round(float(v), 3) for v in hi - lo]; ctr = [round(float(v), 3) for v in (lo + hi) / 2]
    slots = sorted({materials()[m]["slot"] for m in used if materials().get(m, {}).get("slot")})
    if not quiet: print(f"{aid:18s} size {size} centre {ctr[:2]} z0 {lo[2]:.4f} tris {tris} {path.stat().st_size / 1024:.0f} kB mats {sorted(set(used))}")
    if out is None and not meta.get("_skip"): write_meta(aid, {"size": size, "lods": tris, "slots": slots, "materials": sorted(set(used)), **meta})
    return tris


def write_meta(aid, d):
    FRAG.parent.mkdir(parents=True, exist_ok=True); J = json.loads(FRAG.read_text()) if FRAG.exists() else {}; J[aid] = d
    FRAG.write_text("{\n" + ",\n".join(f"{json.dumps(k)}: {json.dumps(v, ensure_ascii=False)}" for k, v in sorted(J.items())) + "\n}\n")
