"""Modelling toolkit of the street furniture (lamps, signals, signs, shelters ...). Pure Python + numpy: no Blender needed, a model takes about a second.

    from street_kit import *
    @asset("lamp_x", he="...", en="...")
    def lamp_x(a):                       # called with a.L = 0, 1, 2; a.q(l0, l1, l2) picks a value per level of detail
        a.cyl((0, 0, 0), .1, 3, "street_bronze", seg=a.q(16, 8, 4))
    if __name__ == "__main__": run()

Frame: metres, z up, front = +y (CONTRACT.md section 1), origin at the foot. UV0: 1 uv = 1 m. COLOR_0: rgb = tint (linear, multiplies the material colour),
a = ambient occlusion (ray cast by street_fast.c, compiled on demand; without a C compiler the models get a = 1).
The geometry functions are the ones of pipeline/furniture/furniture_work_kit.py. Output: assets/street/<id>.glb (nodes LOD0, LOD1, LOD2) and a record in data/street.json.
"""
import ctypes, fcntl, json, math, os, random, struct, subprocess, sys, tempfile, time, zlib
from collections import defaultdict
from contextlib import contextmanager
from pathlib import Path
import numpy as np
import mapbox_earcut as earcut

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
GRAIN = "v"                             # axis of the tiling wood textures along which the grain runs
OUT = Path(os.environ.get("STREET_OUT") or ROOT / "assets/street")
pi, tau = math.pi, math.tau
rad, sin, cos = math.radians, math.sin, math.cos
A3 = lambda *v: np.asarray(v, float)
TEAM_MATS = json.loads((ROOT / "data/materials.d/street.json").read_text()) if (ROOT / "data/materials.d/street.json").exists() else {}
MATS = {**json.loads((ROOT / "data/materials.json").read_text()), **TEAM_MATS}


def fast():
    """the compiled helper (cached in the temp folder) or None"""
    if hasattr(fast, "lib"): return fast.lib
    src = HERE / "street_fast.c"; so = Path(os.environ.get("STREET_TMP") or tempfile.gettempdir()) / f"street_fast_{zlib.crc32(src.read_bytes()):08x}.so"
    try:
        if not so.exists(): tmp = so.with_suffix(f".{os.getpid()}"); subprocess.run(["cc", "-O2", "-ffast-math", "-march=native", "-shared", "-fPIC", "-o", str(tmp), str(src), "-lm"], check=True); os.replace(tmp, so)
        fast.lib = ctypes.CDLL(str(so))
    except (OSError, subprocess.CalledProcessError) as e: print("no compiled helper:", e, file=sys.stderr); fast.lib = None
    return fast.lib


fp = lambda a, t=ctypes.c_float: a.ctypes.data_as(ctypes.POINTER(t))


# ------------------------------------------------------------------ small maths
def unit(v):
    v = np.asarray(v, float); n = np.linalg.norm(v, axis=-1, keepdims=True); return v / np.where(n < 1e-12, 1, n)


def lerp(a, b, t): return a + (b - a) * t


def curve1(xs, ys):
    """smooth 1-D interpolation through sample points (monotone, no overshoot)"""
    from scipy.interpolate import PchipInterpolator
    return PchipInterpolator(xs, ys)


def smoothstep(a, b, x): t = np.clip((np.asarray(x, float) - a) / (b - a), 0, 1); return t * t * (3 - 2 * t)


def srgb(h):
    """'#rrggbb' -> linear rgb, for tints"""
    c = [int(h[i:i + 2], 16) / 255 for i in (1, 3, 5)]; return tuple(x / 12.92 if x <= .04045 else ((x + .055) / 1.055) ** 2.4 for x in c)


def mix(a, b, t):
    """linear blend of two '#rrggbb' colours -> linear rgb"""
    return tuple(lerp(np.array(srgb(a)), np.array(srgb(b)), t))


def xform(t=(0, 0, 0), rx=0, ry=0, rz=0, s=1):
    """4x4: scale, then rotate about x, y, z (degrees), then translate"""
    cx, sx, cy, sy, cz, sz = (f(rad(q)) for q in (rx, ry, rz) for f in (cos, sin)); s = np.ones(3) * s
    R = np.array([[cz, -sz, 0], [sz, cz, 0], [0, 0, 1]]) @ np.array([[cy, 0, sy], [0, 1, 0], [-sy, 0, cy]]) @ np.array([[1, 0, 0], [0, cx, -sx], [0, sx, cx]])
    M = np.eye(4); M[:3, :3] = R * s; M[:3, 3] = t; return M


# ------------------------------------------------------------------ 2-D outlines (CCW, N x 2)
def rrect(w, d, r=0.0, seg=3, c=(0, 0)):
    """rounded rectangle; r = radius or 4 radii (front-right, front-left, back-left, back-right) = (+x+y, -x+y, -x-y, +x-y)"""
    rs = [r] * 4 if np.isscalar(r) else list(r); P = []
    for k, (sx, sy) in enumerate(((1, 1), (-1, 1), (-1, -1), (1, -1))):
        q, a0 = min(rs[k], w / 2 - 1e-5, d / 2 - 1e-5), k * pi / 2
        if q < 1e-5 or seg < 1: P.append((sx * w / 2, sy * d / 2)); continue
        for i in range(seg + 1): t = a0 + pi / 2 * i / seg; P.append((sx * (w / 2 - q) + q * cos(t), sy * (d / 2 - q) + q * sin(t)))
    return np.array(P) + np.asarray(c, float)


def circle(r, seg=16, c=(0, 0), ry=None, a0=0.0): t = a0 + np.arange(seg) * tau / seg; return np.stack([c[0] + r * np.cos(t), c[1] + (ry or r) * np.sin(t)], 1)


def spline_ring(pts, n, mirror=False, crowd=0.0):
    """closed smooth curve through pts, resampled to n points. mirror: pts give the right half from (0,top) to (0,bottom).
    crowd > 0 puts more points where the curve bends (weight of curvature x mean radius)"""
    from scipy.interpolate import CubicSpline
    P = np.asarray(pts, float)
    if mirror: P = np.concatenate([P, (P[1:-1] * [-1, 1])[::-1]])
    P = np.concatenate([P, P[:1]]); s = np.r_[0, np.cumsum(np.sqrt(np.linalg.norm(np.diff(P, axis=0), axis=1)))]
    q = CubicSpline(s, P, bc_type="periodic")(np.linspace(0, s[-1], 2401)); d = np.diff(q, axis=0); l = np.linalg.norm(d, axis=1); w = l.copy()
    if crowd: a = np.unwrap(np.arctan2(d[:, 1], d[:, 0])); k = np.abs((np.roll(a, -1) - np.roll(a, 1) + pi) % tau - pi) / 2; ker = np.hanning(61); k = np.convolve(np.r_[k[-30:], k, k[:30]], ker / ker.sum(), "valid"); w = l / l.sum() + crowd * k / tau
    L = np.r_[0, np.cumsum(w)]; t = np.arange(n) / n * L[-1]; q = np.stack([np.interp(t, L, q[:, i]) for i in range(2)], 1); return q if area2(q) > 0 else q[::-1]


def area2(p): p = np.asarray(p, float); x, y = p[:, 0], p[:, 1]; return .5 * float(np.sum(x * np.roll(y, -1) - np.roll(x, -1) * y))


def inset(P, d):
    """move a CCW ring inwards by d (scalar or per-vertex), mitred. Where d is larger than a corner radius the arc collapses into the sharp corner
    (all its points coincide, the builders weld them) instead of folding over"""
    P = np.asarray(P, float); e = unit(np.roll(P, -1, 0) - P); n = np.stack([e[:, 1], -e[:, 0]], 1); q = np.roll(n, 1, 0)
    m = (n + q) / np.maximum(1 + np.sum(n * q, 1), .25)[:, None]; Q = P - m * np.reshape(d, (-1, 1))
    return _unfold(P, Q, e, n, float(d)) if np.ndim(d) == 0 and d > 0 else Q


def _unfold(P, Q, e, n, d):
    k = len(P); dead = np.zeros(k, bool); A = P - n * d; X = Q.copy()           # A, e = offset line of every edge
    for _ in range(k):
        bad = dead | (np.sum((np.roll(X, -1, 0) - X) * e, 1) < 1e-9)
        if (bad == dead).all(): break
        dead = bad; X = Q.copy()
        if dead.sum() > k - 2: return np.repeat(Q.mean(0)[None], k, 0)
        for i in np.nonzero(dead & ~np.roll(dead, 1))[0]:                       # runs of flipped edges i .. j -> crossing of the lines before and after
            j = i
            while dead[(j + 1) % k]: j += 1
            a, b = (i - 1) % k, (j + 1) % k; det = e[a, 0] * e[b, 1] - e[a, 1] * e[b, 0]; ids = np.arange(i, j + 2) % k; w = A[b] - A[a]
            X[ids] = A[a] + e[a] * (w[0] * e[b, 1] - w[1] * e[b, 0]) / det if abs(det) > 1e-6 else Q[ids].mean(0)
    return X


def unroll(L, ring, m):
    """uv of an upholstered top for loft(): loops from number m inwards lie flat (x, y), the ones before hang down from them at true length, so the weave
    runs on without a turn"""
    uv = np.array(L[:, :, :2]); out = unit(ring - inset(ring, .01))
    for b in range(m - 1, -1, -1): uv[b] = uv[b + 1] + out * np.linalg.norm(L[b] - L[b + 1], axis=1)[:, None]
    uv = uv.reshape(-1, 2); return uv if GRAIN == "v" else uv[:, ::-1]


def fillet(pts, r, seg=4):
    """3-D (or 2-D) polyline with rounded corners; r scalar or list per inner corner"""
    P = [np.asarray(p, float) for p in pts]; out = [P[0]]; rs = [r] * (len(P) - 2) if np.isscalar(r) else r
    for a, b, c, q in zip(P, P[1:], P[2:], rs):
        u, v = unit(a - b), unit(c - b); ang = math.acos(np.clip(u @ v, -1, 1))
        if q <= 0 or ang > pi - .02: out.append(b); continue
        t = min(q / math.tan(ang / 2), .49 * np.linalg.norm(a - b), .49 * np.linalg.norm(c - b)); R = t * math.tan(ang / 2); o = b + unit(u + v) * R / sin(ang / 2)
        s, e = b + u * t - o, b + v * t - o; w = pi - ang
        for i in range(seg + 1): k = i / seg; out.append(o + (s * sin((1 - k) * w) + e * sin(k * w)) / sin(w))
    return np.array(out + [P[-1]])


def catmull(pts, n):
    """smooth open curve through the points, n samples"""
    from scipy.interpolate import CubicSpline
    P = np.asarray(pts, float); s = np.r_[0, np.cumsum(np.sqrt(np.linalg.norm(np.diff(P, axis=0), axis=1)))]; return CubicSpline(s, P, bc_type="natural")(np.linspace(0, s[-1], n))


# ------------------------------------------------------------------ mesh topology helpers
def weld(V, F, *per_corner):
    """merge vertices that coincide along a face edge (collapsed insets, leaf tips); returns F, kept face ids and the per-corner arrays"""
    m = np.array([len(f) for f in F]); k0 = np.r_[0, np.cumsum(m)]; ci = np.fromiter((i for f in F for i in f), int, k0[-1]); pos = np.arange(k0[-1]); fi = np.repeat(np.arange(len(F)), m); nx = np.where(pos + 1 == k0[fi + 1], k0[fi], pos + 1)
    z = np.nonzero((np.abs(V[ci] - V[ci[nx]]).max(1) < 2e-7) & (ci != ci[nx]))[0]
    if not len(z): return F, range(len(F)), per_corner
    par = {}
    def find(x):
        while par.get(x, x) != x: x = par[x]
        return x
    for a, b in zip(ci[z].tolist(), ci[nx[z]].tolist()): a, b = find(a), find(b); par[max(a, b)] = min(a, b)
    G, keep, sel = [], [], []
    for i, f in enumerate(F):
        g, s = [], []
        for c, v in enumerate(f):
            r = find(v)
            if r not in g: g.append(r); s.append(k0[i] + c)
        if len(g) > 2: G.append(tuple(g)); keep.append(i); sel += s
    return G, keep, [None if p is None else np.asarray(p)[sel] for p in per_corner]


def newell(V, F):
    n = np.zeros((len(F), 3)); by = defaultdict(list)
    for i, f in enumerate(F): by[len(f)].append(i)
    for k, ids in by.items(): p = V[np.array([F[i] for i in ids])]; n[ids] = np.cross(p, np.roll(p, -1, 1)).sum(1)
    return n


def auto_normals(V, F, angle=35.0, weight="area"):
    """per-corner normals (flattened): smooth across edges flatter than `angle`; area weighting keeps big faces flat next to bevels"""
    n = newell(V, F); ar = np.linalg.norm(n, axis=1); fn = n / np.maximum(ar, 1e-20)[:, None]; c = cos(rad(min(angle, 179.9))); m = np.array([len(f) for f in F]); k0 = np.r_[0, np.cumsum(m)]; ci = np.fromiter((i for f in F for i in f), int, k0[-1]); fi = np.repeat(np.arange(len(F)), m)
    pos = np.arange(k0[-1]); nxt = np.where(pos + 1 == k0[fi + 1], k0[fi], pos + 1); prv = np.where(pos == k0[fi], k0[fi + 1] - 1, pos - 1)
    if weight == "area": W = ar[fi]
    else: u, v = unit(V[ci[nxt]] - V[ci]), unit(V[ci[prv]] - V[ci]); W = np.arccos(np.clip(np.sum(u * v, 1), -1, 1))
    lo, hi = np.minimum(ci, ci[nxt]), np.maximum(ci, ci[nxt]); edges = defaultdict(list)
    for a, b, f in zip(lo.tolist(), hi.tolist(), fi.tolist()): edges[(a, b)].append(f)
    link, inc = defaultdict(list), defaultdict(list)
    for (a, b), fs in edges.items():
        if len(fs) == 2 and (angle >= 179 or fn[fs[0]] @ fn[fs[1]] > c): link[a].append(fs); link[b].append(fs)
    for k, (v, f) in enumerate(zip(ci.tolist(), fi.tolist())): inc[v].append((f, k))
    G = np.zeros(k0[-1], int); g = 0      # smoothing group of every corner
    for v, lst in inc.items():
        par = {f: f for f, _ in lst}
        def find(x):
            while par[x] != x: x = par[x]
            return x
        for f, h in link.get(v, ()): par[find(f)] = find(h)
        ids = {}
        for f, k in lst:
            r = find(f)
            if r not in ids: ids[r] = g; g += 1
            G[k] = ids[r]
    S = np.zeros((g, 3)); np.add.at(S, G, fn[fi] * W[:, None]); return unit(S)[G]


def box_uv(V, F, grain="x", off=(0, 0)):
    """dominant-axis projection; the wood grain (texture axis GRAIN) follows world axis `grain` wherever the face contains it"""
    n = np.abs(newell(V, F)); g = "xyz".index(grain); uv = []
    for f, m in zip(F, n):
        k = int(np.argmax(m + (1e-9, 0, 2e-9))); ax = [i for i in range(3) if i != k]; al = g if g in ax else ax[1]; ac = ax[0] if al == ax[1] else ax[1]; p = V[list(f)]
        uv.append(np.stack([p[:, ac] + off[0], p[:, al] + off[1]], 1))
    uv = np.concatenate(uv); return uv if GRAIN == "v" else uv[:, ::-1]


def orient(V, F):
    """flip faces of a convex, origin-centred solid so that they point outwards"""
    n = newell(V, F); return [f if V[list(f)].mean(0) @ m >= 0 else tuple(reversed(f)) for f, m in zip(F, n)]


def frames(P, up=(0, 0, 1), closed=False):
    """tangent T, right R, up U at each path point (up = one vector or one per point, projected; parallel transport where it degenerates)"""
    P = np.asarray(P, float); T = unit(np.roll(P, -1, 0) - np.roll(P, 1, 0)) if closed else unit(np.gradient(P, axis=0)); m = len(P)
    if not closed:
        d = unit(np.diff(P, axis=0)); T[0], T[-1] = d[0], d[-1]
        if m > 2: T[1:-1] = unit(d[:-1] + d[1:])
    U = np.zeros_like(P); up = np.broadcast_to(np.asarray(up, float), P.shape); prev = up[0]
    for i in range(m):
        u = up[i] - T[i] * (up[i] @ T[i])
        if np.linalg.norm(u) < .15: u = prev - T[i] * (prev @ T[i])
        if np.linalg.norm(u) < 1e-6: u = np.cross(T[i], (1, 0, 0)) if abs(T[i][0]) < .9 else np.cross(T[i], (0, 1, 0))
        U[i] = prev = unit(u)
    return T, np.cross(T, U), U


# ------------------------------------------------------------------ the asset builder
class Asset:
    def __init__(self, lod=0, seed=7):
        self.L = lod; self.rng = random.Random(seed); self.T = [np.eye(4)]; self.parts = []; self._uvk = 0; self.ao_min = .22; self._ao = None; self.lite = False      # lite = fewer details, for assemblies of several parts

    # ---- context
    def q(self, *v):
        """pick a value by LOD"""
        return v[min(self.L, len(v) - 1)]

    @contextmanager
    def at(self, t=(0, 0, 0), rx=0, ry=0, rz=0, s=1):
        self.T.append(self.T[-1] @ xform(t, rx, ry, rz, s))
        try: yield self
        finally: self.T.pop()

    @contextmanager
    def fixed_ao(self, v):
        """parts added inside get this ambient occlusion instead of the baked one (thin layers on top of each other)"""
        o, self._ao = self._ao, v
        try: yield self
        finally: self._ao = o

    def face(self, t, side="+y"):
        """local frame of a surface seen from outside: x = right and y = up for a viewer who looks at it, z = towards the viewer.
        side = direction the surface faces: '+y' (front of a cabinet), '-y' (monitor screen), '+x', '-x'"""
        return self.at(t, rx=90, rz={"-y": 0, "+x": 90, "+y": 180, "-x": -90}[side])

    def off(self):
        """a different piece of the texture for every board (deterministic)"""
        self._uvk += 1; return ((self._uvk * .6180339887) % 1.0 * 2.0, (self._uvk * .7548776662) % 1.0 * 2.0)

    # ---- generic input
    def add(self, V, F, m, uv=None, nrm=None, angle=35, weight="area", tint=None, grain="x", uvo=None):
        """V Nx3; F index tuples, CCW seen from outside; uv per corner (flattened) / per vertex / None = box projection; nrm per corner / None = auto"""
        V = np.asarray(V, float); F = [tuple(int(i) for i in f) for f in F]; ci = np.concatenate([np.array(f) for f in F])
        corner = lambda q: q if q is None else (lambda x: x[ci] if len(x) == len(V) and len(x) != len(ci) else x)(np.asarray(q, float))
        F, _, (uv, N) = weld(V, F, corner(uv), corner(nrm)); ci = np.concatenate([np.array(f) for f in F])
        if N is None: N = auto_normals(V, F, angle, weight)
        if uv is None: uv = box_uv(V, F, grain, self.off() if uvo is None else uvo)
        M = self.T[-1]; R = M[:3, :3]; P = V @ R.T + M[:3, 3]; N = unit(N @ np.linalg.inv(R))
        col = np.ones((len(ci), 3)) if tint is None else np.broadcast_to(np.asarray(srgb(tint) if isinstance(tint, str) else tint, float), (len(ci), 3)).copy()
        if np.linalg.det(R) < 0:     # mirrored instance: keep faces outward
            idx, k = [], 0
            for f in F: idx.extend(range(k + len(f) - 1, k - 1, -1)); k += len(f)
            F = [tuple(reversed(f)) for f in F]; N, uv, col = N[idx], uv[idx], col[idx]
        self.parts.append(dict(V=P, F=F, N=N, uv=uv, c=col, m=m, ao=self._ao)); return self

    def mesh(self, V, F, uv=None, angle=35, weight="area", grain="x"):
        """template for `inst` (normals and UVs computed once)"""
        V = np.asarray(V, float); F = [tuple(int(i) for i in f) for f in F]; return dict(V=V, F=F, N=auto_normals(V, F, angle, weight), uv=box_uv(V, F, grain) if uv is None else uv)

    def inst(self, t, m, tint=None): return self.add(t["V"], t["F"], m, t["uv"], t["N"], tint=tint)

    # ---- flat parts
    def flat(self, ring, m, z=0.0, tint=None, up=True):
        """print, label, slot: one polygon in the local xy plane at height z, facing +z (up=False: -z)"""
        r = _ccw(ring); r = r if up else r[::-1]; n = len(r); V = np.c_[r, np.full(n, z)]; return self.add(V, [tuple(range(n))], m, V[:, :2], np.tile((0, 0, 1. if up else -1.), (n, 1)), tint=tint)

    def brick(self, lo, hi, **sides):
        """low-poly box between two corners with a material per side: front (+y), back (-y), left (-x), right (+x), top, bottom, or all = every side but the
        bottom; value = material or (material, tint). Sides that are not named do not exist"""
        (x0, y0, z0), (x1, y1, z1) = lo, hi; al = sides.pop("all", None)
        if al: sides = {**{k: al for k in ("front", "back", "left", "right", "top")}, **sides}
        Q = dict(front=[(x1, y1, z0), (x0, y1, z0), (x0, y1, z1), (x1, y1, z1)], back=[(x0, y0, z0), (x1, y0, z0), (x1, y0, z1), (x0, y0, z1)], right=[(x1, y0, z0), (x1, y1, z0), (x1, y1, z1), (x1, y0, z1)], left=[(x0, y1, z0), (x0, y0, z0), (x0, y0, z1), (x0, y1, z1)], top=[(x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1)], bottom=[(x0, y1, z0), (x1, y1, z0), (x1, y0, z0), (x0, y0, z0)])
        for k, v in sides.items():
            if v: m, t = v if isinstance(v, tuple) else (v, None); self.add(np.array(Q[k], float), [(0, 1, 2, 3)], m, tint=t)
        return self

    # ---- solids
    def box(self, c, s, m, r=.002, k=0, grain="x", tint=None, angle=60, ret=False):
        """c = (x, y, z of the underside), s = size. r = edge radius; k = 0 one chamfer face per edge, k >= 1: 2k faces per edge. r = 0 sharp"""
        h = np.asarray(s, float) / 2; r = min(r, h.min() * .98); V, F = _box(tuple(h), r, k); V = V + (0, 0, h[2])
        t = self.mesh(V, F, box_uv(V, F, grain, self.off()), angle)
        if ret: return t
        with self.at(c): self.inst(t, m, tint)
        return self

    def slab(self, ring, prof, m, mats=None, top=None, bottom=None, holes=(), caps=(True, True), grain="x", angle=35, tint=None, uvo=None, hm=None):
        """extruded outline. ring CCW (N x 2); prof = [(inset, z), ...] from bottom to top (first/last = cap rings).
        mats = material per band (default m); top/bottom = cap materials; holes = [(ring, depth, chamfer)] pockets cut into the top (depth >= thickness: through),
        hm = material of the pocket walls and floor"""
        ring = _ccw(ring); n = len(ring); R = [inset(ring, d) if abs(d) > 1e-9 else ring for d, _ in prof]; Z = [z for _, z in prof]; o = self.off() if uvo is None else uvo; gx = "xyz".index(grain)
        V = [(*p, z) for r, z in zip(R, Z) for p in r]; s = np.r_[0, np.cumsum(np.linalg.norm(np.roll(ring, -1, 0) - ring, axis=1))]; zz = np.r_[0, np.cumsum([math.hypot(prof[i + 1][0] - prof[i][0], Z[i + 1] - Z[i]) for i in range(len(prof) - 1)])]
        F, U, M = [], [], []; g = lambda ac, al: (ac + o[0], al + o[1]) if GRAIN == "v" else (al + o[0], ac + o[1])     # across, along the grain
        side = lambda u, z: g(z, u) if gx < 2 else g(u, z); cap = lambda p: g(p[1], p[0]) if gx == 0 else g(p[0], p[1])
        def face(f, uv, mm): F.append(tuple(int(i) for i in f)); U.extend(uv); M.append(mm)
        for b in range(len(prof) - 1):
            for i in range(n): j = (i + 1) % n; face((b * n + i, b * n + j, (b + 1) * n + j, (b + 1) * n + i), [side(s[i], zz[b]), side(s[i + 1], zz[b]), side(s[i + 1], zz[b + 1]), side(s[i], zz[b + 1])], (mats or [m] * 99)[b] or m)
        def lid(k, up, mm, hs):
            if not hs: f = [k * n + i for i in range(n)]; f = f if up else f[::-1]; face(f, [cap(V[i]) for i in f], mm); return
            lo, hi = R[k].min(0), R[k].max(0); assert all((h.min(0) > lo).all() and (h.max(0) < hi).all() for h in hs), "pocket reaches the edge of the slab"
            rings = [R[k]] + [h[::-1] for h in hs]; q = np.concatenate(rings); base = len(V); V.extend((*p, Z[k]) for p in q[n:])
            for a, b, c in earcut.triangulate_float64(q, np.cumsum([len(x) for x in rings]).astype(np.uint32)).reshape(-1, 3):
                e, h = q[b] - q[a], q[c] - q[a]; cw = e[0] * h[1] - e[1] * h[0] < 0; f = (a, c, b) if cw == up else (a, b, c); face([k * n + i if i < n else base + i - n for i in f], [cap(q[i]) for i in f], mm)
        H = [(_ccw(h), dep, ch) for h, dep, ch in holes]; T = Z[-1] - Z[0] - 1e-9
        if caps[1]: lid(len(prof) - 1, True, top or m, [inset(h, -ch) for h, _, ch in H])
        if caps[0]: lid(0, False, bottom or m, [h for h, dep, _ in H if dep >= T])
        for h, dep, ch in H:          # pocket walls look into the pocket
            hn = len(h); L = ([(inset(h, -ch), Z[-1])] if ch > 0 else []) + [(h, Z[-1] - ch), (h, max(Z[0], Z[-1] - dep))]; hs = np.r_[0, np.cumsum(np.linalg.norm(np.roll(h, -1, 0) - h, axis=1))]; base = len(V); V.extend((*p, z) for r, z in L for p in r)
            for b in range(len(L) - 1):
                for i in range(hn): j = (i + 1) % hn; hi, lo = base + b * hn, base + (b + 1) * hn; face((lo + j, lo + i, hi + i, hi + j), [side(hs[i + 1], L[b + 1][1]), side(hs[i], L[b + 1][1]), side(hs[i], L[b][1]), side(hs[i + 1], L[b][1])], hm or m)
            if dep < T: face([base + (len(L) - 1) * hn + i for i in range(hn)], [cap(p) for p in h], hm or m)
        return self._multi(np.array(V, float), F, np.array(U), M, angle, "area", tint)

    def _multi(self, V, F, U, M, angle, weight, tint, N=None):
        """add a mesh whose faces carry different materials, with normals smoothed across the material borders"""
        F, keep, (U, N) = weld(V, F, U, N); M = [M[i] for i in keep]; N = auto_normals(V, F, angle, weight) if N is None else N; k = np.cumsum([0] + [len(f) for f in F])
        for mm in dict.fromkeys(M):
            ids = [i for i, x in enumerate(M) if x == mm]; ci = np.concatenate([np.arange(k[i], k[i + 1]) for i in ids]); f = [F[i] for i in ids]; used = sorted({v for x in f for v in x}); re = {v: i for i, v in enumerate(used)}
            t = tint.get(mm) if isinstance(tint, dict) else tint; self.add(V[used], [tuple(re[v] for v in x) for x in f], mm, U[ci], N[ci], tint=t)
        return self

    def lathe(self, prof, m, seg=24, angle=40, c=(0, 0, 0), axis="z", tint=None, arc=(0, 360), mats=None, flip=False):
        """profile [(r, z), ...] from bottom to top along the OUTSIDE turns around z (or x / y); r = 0 closes the shape; the profile may fold back for an inner wall"""
        P = np.asarray(prof, float); full = arc[1] - arc[0] >= 359.9; n = seg if full else seg + 1; t = np.radians(arc[0] + (arc[1] - arc[0]) * np.arange(n) / seg); s = np.r_[0, np.cumsum(np.linalg.norm(np.diff(P, axis=0), axis=1))]; rm, flat = _lathe_scale(P)
        V, idx = [], []
        for r, z in P:
            if r < 1e-7 and full: idx.append([len(V)] * n); V.append((0, 0, z))
            else: idx.append(list(range(len(V), len(V) + n))); V += [(r * cos(a), r * sin(a), z) for a in t]
        F, U, M = [], [], []; o = self.off()
        for b in range(len(P) - 1):
            for i in range(seg):
                j = (i + 1) % n; f = [idx[b][i], idx[b][j], idx[b + 1][j], idx[b + 1][i]]; u = [(i, b), (i + 1, b), (i + 1, b + 1), (i, b + 1)]; g, w = [], []
                for a, q in zip(f, u):
                    if a not in g: g.append(a); w.append((V[a][0] + o[0], V[a][1] + o[1]) if flat[b] else (q[0] / seg * rad(arc[1] - arc[0]) * rm[b] + o[0], s[q[1]] + o[1]))
                if len(g) > 2: F.append(tuple(g)); U += [x if GRAIN == "v" else x[::-1] for x in w]; M.append((mats or [m] * 999)[b] or m)
        V = np.array(V, float)
        if axis == "x": V = V[:, [2, 0, 1]]
        if axis == "y": V = V[:, [1, 2, 0]]
        V, U = V + c, np.array(U)
        if flip: V, F, U = V, [tuple(reversed(f)) for f in F], _flipc(U, F)
        return self._multi(V, F, U, M, angle, "angle", tint)

    def cyl(self, c, r, h, m, seg=20, r2=None, ch=.0, axis="z", angle=40, tint=None, caps=(True, True)):
        """closed cylinder / cone with chamfered rims; c = centre of the lower cap"""
        r2 = r if r2 is None else r2; ch = min(ch, h * .45, min(r, r2) * .9) if ch else 0
        p = ([(0, 0)] if caps[0] else []) + ([(r - ch, 0), (r, ch)] if ch else [(r, 0)]) + ([(r2, h - ch), (r2 - ch, h)] if ch else [(r2, h)]) + ([(0, h)] if caps[1] else []); return self.lathe(p, m, seg, angle, c, axis, tint)

    def loft(self, loops, m, closed=True, caps=(True, True), angle=40, weight="angle", tint=None, mats=None, uv=None, ring=False):
        """skin over loops of equal point count, listed so that (around x along) points outwards: loops CCW seen from the END of the loft. ring = loft closes on itself"""
        P = np.asarray(loops, float); k, n = P.shape[:2]; V = P.reshape(-1, 3); m2 = n if closed else n - 1; o = self.off(); du = np.linalg.norm(np.roll(P, -1, 1) - P, axis=2); u = np.c_[np.zeros(k), np.cumsum(du, 1)].mean(0); dv = np.linalg.norm(np.diff(np.concatenate([P, P[:1]]) if ring else P, axis=0), axis=2).mean(1); v = np.r_[0, np.cumsum(dv)]
        F, U, M = [], [], []
        for b in range(k if ring else k - 1):
            c = (b + 1) % k
            for i in range(m2):
                j = (i + 1) % n; f = (b * n + i, b * n + j, c * n + j, c * n + i); F.append(f); M.append((mats or [m] * 999)[b] or m)
                U += [uv[x] for x in f] if uv is not None else [w if GRAIN == "v" else w[::-1] for w in ((u[i] + o[0], v[b] + o[1]), (u[i + 1] + o[0], v[b] + o[1]), (u[i + 1] + o[0], v[b + 1] + o[1]), (u[i] + o[0], v[b + 1] + o[1]))]
        if closed and not ring:
            for on, b, rev in ((caps[0], 0, True), (caps[1], k - 1, False)):
                if not on: continue
                f = [b * n + i for i in range(n)]; p = P[b]; c0 = p.mean(0); nn = unit(np.cross(p - c0, np.roll(p, -1, 0) - c0).sum(0)); ax = unit(p[0] - c0); ay = np.cross(nn, ax); f = f[::-1] if rev else f
                F.append(tuple(f)); U += [uv[i] for i in f] if uv is not None else [((V[i] - c0) @ ax + o[0], (V[i] - c0) @ ay + o[1]) for i in f]; M.append((mats or [m] * 999)[0 if rev else k - 2] or m)
        return self._multi(V, F, np.array(U), M, angle, weight, tint)

    def skin(self, loops, m, **k):
        """loft that finds the winding by itself: closed loops (any orientation) listed along the body"""
        L = np.asarray(loops, float); T = [L[-1].mean(0) - L[0].mean(0)]; return self.loft(L[:, ::-1] if _loop_dir(L, T) else L, m, **k)

    def sweep(self, path, prof, m, up=(0, 0, 1), closed=False, caps=(True, True), scale=None, angle=40, tint=None, twist=None, weight="angle"):
        """profile (CCW, x = right, y = up) carried along a 3-D path. scale = per-point factor or (sx, sy)"""
        P = np.asarray(path, float); T, R, U = frames(P, up, closed); q = np.asarray(prof, float); L = []
        for i in range(len(P)):
            s = np.ones(2) if scale is None else np.ones(2) * scale[i]; p = q * s
            if twist is not None: w = rad(twist[i]); p = p @ np.array([[cos(w), sin(w)], [-sin(w), cos(w)]])
            L.append(P[i] + p[:, :1] * R[i] + p[:, 1:] * U[i])
        L = np.array(L); return self.loft(L[:, ::-1] if _loop_dir(L, T) else L, m, True, caps, angle, weight, tint, ring=closed)

    def tube(self, pts, r, m, seg=8, bend=0.0, bseg=4, closed=False, tint=None, up=None, caps=(True, True), scale=None):
        """round bar through points with bend radius"""
        P = fillet(pts, bend, bseg) if bend else np.asarray(pts, float); return self.sweep(P, circle(r, seg), m, (.123, .456, .881) if up is None else up, closed, caps, scale, 60, tint)

    def grid(self, P, m, uv=None, angle=180, tint=None, thick=0.0, flip=False):
        """surface through a (nu x nv x 3) point grid (normal = dP/du x dP/dv); thick > 0 makes a solid sheet of that thickness behind it"""
        P = np.asarray(P, float); nu, nv = P.shape[:2]; V = P.reshape(-1, 3); F = [(i * nv + j, (i + 1) * nv + j, (i + 1) * nv + j + 1, i * nv + j + 1) for i in range(nu - 1) for j in range(nv - 1)]
        if uv is None:
            su = np.r_[0, np.cumsum(np.linalg.norm(np.diff(P, axis=0), axis=2).mean(1))]; sv = np.r_[0, np.cumsum(np.linalg.norm(np.diff(P, axis=1), axis=2).mean(0))]; o = self.off(); uv = np.stack([np.repeat(su, nv) + o[0], np.tile(sv, nu) + o[1]], 1)
        if flip: F = [tuple(reversed(f)) for f in F]
        if thick > 0:
            N = np.zeros((len(V), 3)); np.add.at(N, np.concatenate([np.array(f) for f in F]), auto_normals(V, F, 180, "angle")); N = unit(N); W = V - N * thick; k = len(V); B = [tuple(k + i for i in reversed(f)) for f in F]
            rim = [i * nv for i in range(nu)] + [(nu - 1) * nv + j for j in range(1, nv)] + [i * nv + nv - 1 for i in range(nu - 2, -1, -1)] + [j for j in range(nv - 2, 0, -1)]; rim = rim if not flip else rim[::-1]
            S = [(a, a + k, b + k, b) for a, b in zip(rim, rim[1:] + rim[:1])]; return self.add(np.r_[V, W], F + B + S, m, np.r_[uv, uv], angle=min(angle, 50), weight="angle", tint=tint)
        return self.add(V, F, m, uv, angle=angle, weight="angle", tint=tint)

    # ---- finishing
    def tris(self): return sum(len(f) - 2 for p in self.parts for f in p["F"])

    def soup(self):
        """triangles of all parts: P, N (n x 3 x 3), UV (n x 3 x 2), tint (n x 3 x 3), fixed ao (n x 3, nan = bake), material name per triangle"""
        P, N, U, C, A, M = [], [], [], [], [], []
        for p in self.parts:
            k = 0; T, V = [], []
            for f in p["F"]:
                n = len(f)
                if n < 5: T += [(k, k + i, k + i + 1) for i in range(1, n - 1)]; V += [(f[0], f[i], f[i + 1]) for i in range(1, n - 1)]
                else:                                   # polygons may be concave
                    q = p["V"][list(f)]; nn = np.cross(q, np.roll(q, -1, 0)).sum(0); ax = int(np.argmax(np.abs(nn))); r = q[:, [i for i in range(3) if i != ax]]; r = r - r.mean(0)
                    for a, b, c in earcut.triangulate_float64(np.ascontiguousarray(r), np.array([n], np.uint32)).reshape(-1, 3).tolist():
                        if np.cross(q[b] - q[a], q[c] - q[a]) @ nn < 0: b, c = c, b
                        T.append((k + a, k + b, k + c)); V.append((f[a], f[b], f[c]))
                k += n
            if not T: continue
            T, V = np.array(T), np.array(V); P.append(p["V"][V]); N.append(p["N"][T]); U.append(p["uv"][T]); C.append(p["c"][T]); A.append(np.full(T.shape, np.nan if p["ao"] is None else p["ao"])); M += [p["m"]] * len(T)
        P, N, U, C, A = (np.concatenate(x) for x in (P, N, U, C, A)); ok = np.linalg.norm(np.cross(P[:, 1] - P[:, 0], P[:, 2] - P[:, 0]), axis=1) > 1e-10; return P[ok], N[ok], U[ok], C[ok], A[ok], [m for m, k in zip(M, ok) if k]

    def bake(self, P, N, A, M, dist=.35, rays=64, floor=.18):
        """ambient occlusion per corner; corners buried in other parts take the mean of the open corners of their triangle"""
        lib = fast(); out = np.where(np.isnan(A), 1.0, A)
        if lib is None or not np.isnan(A).any(): return out
        cen = P.mean(1, keepdims=True); Q = (P + (cen - P) * .03).reshape(-1, 3); n = N.reshape(-1, 3); key = np.c_[np.round(P.reshape(-1, 3) * 5e3), np.round(n * 16)].astype(np.int64); uq, first, inv = np.unique(key, axis=0, return_index=True, return_inverse=True); inv = inv.ravel()
        tri = np.ascontiguousarray(P.reshape(-1, 9), np.float32); p = np.ascontiguousarray(Q[first], np.float32); q = np.ascontiguousarray(n[first], np.float32); o = np.zeros(len(first), np.float32); b = np.zeros(len(first), np.uint8)
        lib.st_ao(fp(tri), len(tri), fp(p), fp(q), len(p), rays, ctypes.c_float(dist), ctypes.c_float(0), ctypes.c_float(floor), fp(o), fp(b, ctypes.c_ubyte)); v = o[inv].reshape(-1, 3); bad = b[inv].reshape(-1, 3) > 0
        m = np.where(bad, np.nan, v); any_ = ~bad.all(1); mean = np.where(any_, np.nansum(np.where(bad, 0, v), 1) / np.maximum((~bad).sum(1), 1), .6); v = np.where(bad, mean[:, None], v); return np.where(np.isnan(A), np.clip(v, self.ao_min, 1), A)


def _lathe_scale(P):
    """per band: radius used to unroll the texture (bands of similar diameter share one, so it runs through) and whether the band is a flat disc (planar mapping)"""
    d = np.abs(np.diff(P, axis=0)); hi = np.maximum(P[1:, 0], P[:-1, 0]); mid = (P[1:, 0] + P[:-1, 0]) / 2; ln = np.linalg.norm(d, axis=1) + 1e-9; flat = d[:, 1] < .2 * d[:, 0]; g, ref = [], None
    for h, fl in zip(hi, flat):
        if ref is None: ref = h; g.append(0); continue
        new = not fl and max(h, ref) > 1.6 * max(min(h, ref), 1e-6); g.append(g[-1] + new); ref = h if new else ref
    g = np.array(g); w = ln * np.where(flat, 1e-3, 1); return np.array([max((mid * w)[g == k].sum() / w[g == k].sum(), 1e-3) for k in g]), flat


def _ccw(h): h = np.asarray(h, float); return h if area2(h) > 0 else h[::-1]


def _flipc(U, F):
    idx, k = [], 0
    for f in F: idx.extend(range(k + len(f) - 1, k - 1, -1)); k += len(f)
    return U[idx]


def _loop_dir(L, T):
    """True when the swept loops run clockwise around the travel direction and must be reversed"""
    a = L[0]; c = a.mean(0); return float(np.cross(a - c, np.roll(a, -1, 0) - c).sum(0) @ T[0]) < 0


def _box(h, r, k, cache={}):
    key = (tuple(round(x, 7) for x in h), round(r, 7), k)
    if key in cache: return cache[key]
    h = np.asarray(h); S = [(x, y, z) for x in (-1, 1) for y in (-1, 1) for z in (-1, 1)]; vid, V, F = {}, [], []
    def vert(p):
        q = tuple(np.round(p, 8))
        if q not in vid: vid[q] = len(V); V.append(p)
        return vid[q]
    if r <= 0:
        for ax in range(3):
            b = min(i for i in range(3) if i != ax)
            for s in (-1, 1): F.append(tuple(vert(h * [s if i == ax else (x if i == b else y) for i in range(3)]) for x, y in ((-1, -1), (1, -1), (1, 1), (-1, 1))))
    elif k == 0:
        c = lambda s, ax: vert(np.array([s[i] * (h[i] if i == ax else h[i] - r) for i in range(3)]))
        for ax in range(3):
            b, d = [i for i in range(3) if i != ax]
            for s in (-1, 1): F.append(tuple(c([s if i == ax else (x if i == b else y) for i in range(3)], ax) for x, y in ((-1, -1), (1, -1), (1, 1), (-1, 1))))
            for x in (-1, 1):          # edges parallel to ax
                for y in (-1, 1): e = lambda t: [t if i == ax else (x if i == b else y) for i in range(3)]; F.append((c(e(-1), b), c(e(1), b), c(e(1), d), c(e(-1), d)))
        for s in S: F.append(tuple(c(s, ax) for ax in range(3)))
    else:
        t = [math.tan(pi / 4 * i / k) for i in range(k + 1)]; A = [(-1, x) for x in reversed(t)] + [(1, x) for x in t]
        for ax in range(3):
            b, d = [i for i in range(3) if i != ax]
            for s in (-1, 1):
                def P(a, e): q = np.zeros(3); q[ax] = s * (h[ax] - r); q[b] = a[0] * (h[b] - r); q[d] = e[0] * (h[d] - r); w = np.zeros(3); w[ax] = s; w[b] = a[0] * a[1]; w[d] = e[0] * e[1]; return vert(q + r * unit(w))
                for i in range(len(A) - 1):
                    for j in range(len(A) - 1): f = (P(A[i], A[j]), P(A[i + 1], A[j]), P(A[i + 1], A[j + 1]), P(A[i], A[j + 1])); F.append(f) if len(set(f)) == 4 else None
    V = np.array(V); cache[key] = (V, orient(V, F)); return cache[key]


# ------------------------------------------------------------------ GLB writer
def write_glb(path, nodes):
    """nodes = [(name, P, N, U, C, A, M)] triangle soups (z up) -> one mesh per node, one indexed primitive per material"""
    buf, views, accs, meshes, mats = bytearray(), [], [], [], {}
    def acc(arr, ct, at, target, mm=False, norm=False):
        while len(buf) % 4: buf.append(0)
        views.append(dict(buffer=0, byteOffset=len(buf), byteLength=arr.nbytes, target=target)); buf.extend(arr.tobytes()); a = dict(bufferView=len(views) - 1, componentType=ct, count=len(arr), type=at)
        if norm: a["normalized"] = True
        if mm: a["min"], a["max"] = [float(x) for x in arr.min(0)], [float(x) for x in arr.max(0)]
        accs.append(a); return len(accs) - 1
    yup = lambda v: np.stack([v[:, 0], v[:, 2], -v[:, 1]], 1).astype("<f4")
    for name, P, N, U, C, A, M in nodes:
        prims = []; M = np.array(M)
        for m in dict.fromkeys(M.tolist()):
            s = M == m; p, n, u = P[s].reshape(-1, 3), unit(N[s].reshape(-1, 3)), U[s].reshape(-1, 2); c = np.clip(np.round(np.c_[C[s].reshape(-1, 3), A[s].reshape(-1)] * 255), 0, 255).astype("u1")
            key = np.concatenate([np.round(p * 1e5), np.round(n * 500), np.round(u * 2e3), c // 2], 1).astype(np.int64); _, first, inv = np.unique(key, axis=0, return_index=True, return_inverse=True); inv = inv.ravel(); T = inv.reshape(-1, 3); T = T[(T[:, 0] != T[:, 1]) & (T[:, 1] != T[:, 2]) & (T[:, 0] != T[:, 2])]
            at = dict(POSITION=acc(yup(p[first]), 5126, "VEC3", 34962, True), NORMAL=acc(yup(n[first]), 5126, "VEC3", 34962), TEXCOORD_0=acc(u[first].astype("<f4"), 5126, "VEC2", 34962), COLOR_0=acc(c[first], 5121, "VEC4", 34962, norm=True)); big = len(first) > 65535
            prims.append(dict(attributes=at, indices=acc(T.reshape(-1).astype("<u4" if big else "<u2"), 5125 if big else 5123, "SCALAR", 34963), material=mats.setdefault(m, len(mats))))
        meshes.append(dict(name=f"{Path(path).stem}_{name}", primitives=prims))
    g = dict(asset=dict(version="2.0", generator="status street_kit"), scene=0, scenes=[dict(nodes=list(range(len(nodes))))], nodes=[dict(name=n[0], mesh=i) for i, n in enumerate(nodes)], meshes=meshes,
             materials=[dict(name=m, pbrMetallicRoughness=dict(baseColorFactor=[*srgb(MATS.get(m, {}).get("color", "#ff00ff")), 1], metallicFactor=MATS.get(m, {}).get("metal", 0), roughnessFactor=MATS.get(m, {}).get("rough", .6))) for m in mats], accessors=accs, bufferViews=views, buffers=[dict(byteLength=len(buf) + (-len(buf) % 4))])
    js = json.dumps(g, separators=(",", ":")).encode(); js += b" " * (-len(js) % 4); buf += b"\0" * (-len(buf) % 4); Path(path).parent.mkdir(parents=True, exist_ok=True); tmp = f"{path}.{os.getpid()}"
    with open(tmp, "wb") as f: f.write(struct.pack("<III", 0x46546C67, 2, 28 + len(js) + len(buf)) + struct.pack("<II", len(js), 0x4E4F534A) + js + struct.pack("<II", len(buf), 0x004E4942) + bytes(buf))
    os.replace(tmp, path); return [sum(accs[p["indices"]]["count"] // 3 for p in m["primitives"]) for m in meshes]      # triangles per level


# ------------------------------------------------------------------ dust at the foot
CLEAN = ("glass", "street_led", "signal_", "street_sign", "street_poster", "street_reflector", "street_cable", "soil", "grass", "gravel", "tyre", "street_rock")
DUST = np.array([.46, .37, .27])


def cut_z(S, z, least=.12):
    """split the triangles that cross the height z, so that the vertex colours can change there. S = P, N, U, C, A, M of soup()"""
    P, N, U, C, A, M = S; d = P[:, :, 2] - z; d = np.where(np.abs(d) < 1e-5, 0, d); up = d >= 0; x = up.any(1) & ~up.all(1) & (np.ptp(P[:, :, 2], axis=1) > least) & np.array([not m.startswith(CLEAN) for m in M])
    if not x.any(): return S
    k = np.where(up[x].sum(1) == 1, up[x].argmax(1), up[x].argmin(1)); i = (k[:, None] + np.arange(3)) % 3; r = np.arange(len(k))[:, None]; e = d[x][r, i]; t = e[:, :1] / (e[:, :1] - e[:, 1:]); out = []
    for q in (P, N, U, C, A[:, :, None]):
        v = q[x][r, i]; a, b, c = v[:, 0], v[:, 1], v[:, 2]; ab, ac = a + (b - a) * t[:, :1], a + (c - a) * t[:, 1:]; out.append(np.concatenate([q[~x], np.stack([a, ab, ac], 1), np.stack([ab, b, c], 1), np.stack([ab, c, ac], 1)]))
    P, N, U, C, A = out; mx = [m for m, y in zip(M, x) if y]; M = [m for m, y in zip(M, x) if not y] + mx * 3; ok = np.linalg.norm(np.cross(P[:, 1] - P[:, 0], P[:, 2] - P[:, 0]), axis=1) > 1e-10
    return P[ok], N[ok], U[ok], C[ok], A[ok, :, 0], [m for m, y in zip(M, ok) if y]


def dusty(S, k, lod, seed, budget=6000):
    """splash water and dust on the lowest 40 cm of whatever stands on the ground: the tint gets darker and browner towards the foot, unevenly around it"""
    if k <= 0 or lod == 2: return S
    for cuts in ((.05, .17, .42), (.10, .36), (.30,)) if lod == 0 else ((.30,),):        # as fine as a few more triangles allow
        T = S
        for z in cuts: T = cut_z(T, z)
        if len(T[0]) < len(S[0]) * 1.16 + (260 if lod == 0 else 30) and (lod or len(T[0]) <= max(budget, len(S[0]) + 60)): S = T; break
    else: return S
    P, N, U, C, A, M = S; w = (seed % 628) / 100; n = .5 + .5 * np.sin(P[..., 0] * 23.1 + w) * np.cos(P[..., 1] * 19.7 + 2 * w); h = lerp(.14, .42, n) if lod == 0 else .30; d = np.clip(1 - P[..., 2] / h, 0, 1) ** 1.4
    base = np.array([max(MATS.get(m, {}).get("avg") or srgb(MATS.get(m, {}).get("color", "#888888"))) for m in M])[:, None] * C.max(2); q = np.array([not m.startswith(CLEAN) for m in M])[:, None] * k * np.clip((base - .02) / .2, .25, 1)
    return P, N, U, C * (1 - (d * q)[..., None] * (1 - DUST)), A, M


# ------------------------------------------------------------------ registry, build, record in data/street.json
REG = {}
DOC = "Street furniture models (pipeline/street). size = bounding box [x, y, z] in metres of LOD0, bbox = [min, max]; origin at the foot, front = +y; lods = triangles per level; id = survey id of data/site/objects.json, for = what a variant stands for. Placement of every survey object with the right variant: data/street_items.json."


def asset(name, en, he, of=None, ao=None, budget=6000, dust=None, **meta):
    """name = file name; of = survey id it belongs to (default: the name itself); dust = strength of the dirt at the foot (0 for parts that hang on a pole); meta goes into the record"""
    def deco(fn): REG[name] = dict(fn=fn, en=en, he=he, of=of or name, ao=ao or {}, budget=budget, dust=dust, meta=meta); return fn
    return deco


def build(name):
    t0 = time.time(); R = REG[name]; nodes, n = [], []
    for lod in range(3):
        a = Asset(lod, seed=zlib.crc32(name.encode())); R["fn"](a); S = a.soup(); z0 = S[0][..., 2].min(); k = R["dust"] if R["dust"] is not None else .75 * (-.21 < z0 < .06 and R["meta"].get("part") not in ("head", "head_arm", "arm", "crook", "top", "disc"))
        P, N, U, C, A, M = dusty(S, k, lod, zlib.crc32(name.encode()), min(R["budget"], 6000)); unknown = {m for m in M if m not in MATS}
        if unknown: raise SystemExit(f"{name}: unknown materials {unknown}")
        A = a.bake(P, N, A, M, **({} if lod < 2 else dict(rays=32)) | R["ao"]); nodes.append((f"LOD{lod}", P, N, U, C, A, M)); n.append(len(P))
        if lod == 0: lo, hi = P.reshape(-1, 3).min(0), P.reshape(-1, 3).max(0); used = list(dict.fromkeys(M))
    n = write_glb(OUT / f"{name}.glb", nodes); rec = dict(name_en=R["en"], name_he=R["he"], id=R["of"], size=[round(float(x), 3) for x in hi - lo], lods=n, glb=f"assets/street/{name}.glb", bbox=[[round(float(x), 3) for x in q] for q in (lo, hi)], materials=used, **R["meta"])
    if OUT == ROOT / "assets/street": record({name: rec})
    flag = "" if n[0] <= R["budget"] and n[2] <= 100 and n[1] < .55 * n[0] + 60 else "  <-- budget"; print(f"{name}: tris {n}{flag}, size {rec['size']}, {(OUT / f'{name}.glb').stat().st_size / 1024:.0f} kB, {time.time() - t0:.1f}s", flush=True); return rec


def record(new, drop=()):
    f = ROOT / "data/street.json"
    with open(f, "a+") as h:                            # several generators may run at the same time
        fcntl.flock(h, fcntl.LOCK_EX); h.seek(0); d = json.loads(h.read() or "{}"); d.pop("_doc", None); d.update(new); [d.pop(k, None) for k in drop]; h.seek(0); h.truncate(); h.write("{\n" + ",\n".join(f"{json.dumps(k)}: {json.dumps(v, ensure_ascii=False)}" for k, v in [("_doc", DOC), *sorted(d.items())]) + "\n}\n"); h.flush()


def run(argv=None):
    """build the models of the running script, or the names / prefixes* given on the command line"""
    want = [x for x in (sys.argv[1:] if argv is None else argv) if not x.startswith("-")]; names = [n for n in REG if (not want and REG[n]["fn"].__module__ == "__main__") or any(n == w or (w.endswith("*") and n.startswith(w[:-1])) for w in want)]
    for n in names: build(n)
