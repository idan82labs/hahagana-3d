"""Parametric modelling kit of the 'service' furniture group (doors, lights, sanitary, kitchen, shelter ...).

Every asset is a function `build(a)` that is executed three times (a.L = 0, 1, 2) and draws real parts with the
primitives below; detail, bevels and segment counts depend on a.L, so LODs are modelled, not decimated.
Geometry goes through pipeline/lib/meshkit.py (one primitive per material id, UV0 in metres, `_PANE` on glass).

Frame: metres, z up, front = +y, origin per CONTRACT.md 3.4.
"""
import json, math, sys
from contextlib import contextmanager
from pathlib import Path
import numpy as np
import mapbox_earcut as earcut

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "pipeline/lib"))
from meshkit import Kit  # noqa: E402

TEAM = "furniture_service"
WOOD = ("wood_", "door_wood")
GRAIN_UV = "v"           # texture axis along which wood grain / brushing runs in the shipped texture sets
PI, cos, sin, rad = math.pi, math.cos, math.sin, math.radians
V3 = lambda *a: np.array(a, float)


def materials():
    return json.loads((ROOT / "data/materials.json").read_text())


def unit(v):
    v = np.asarray(v, float); n = np.linalg.norm(v, axis=-1, keepdims=True)
    return v / np.where(n < 1e-14, 1, n)


# ------------------------------------------------------------------ 2-D shapes (CCW rings)
def rrect(w, h, r=0.0, n=4, c=(0, 0)):
    """rounded rectangle; r may be a 4-tuple (+x+y, -x+y, -x-y, +x-y); n = segments per corner"""
    R = (r,) * 4 if np.isscalar(r) else r; x, y = w / 2, h / 2; out = []
    for k, (sx, sy, a0) in enumerate(((1, 1, 0), (-1, 1, 90), (-1, -1, 180), (1, -1, 270))):
        q = min(R[k], x, y)
        if q < 1e-6 or n < 1: out.append((c[0] + sx * x, c[1] + sy * y)); continue
        for i in range(n + 1):
            t = rad(a0 + 90 * i / n); out.append((c[0] + sx * (x - q) + q * cos(t), c[1] + sy * (y - q) + q * sin(t)))
    return out


def circle(r, n=24, c=(0, 0), a0=0.0, ry=None):
    ry = r if ry is None else ry
    return [(c[0] + r * cos(a0 + 2 * PI * i / n), c[1] + ry * sin(a0 + 2 * PI * i / n)) for i in range(n)]


def round2(poly, r, n=2, keep=()):
    """round the corners of a 2-D polygon; r scalar or list per corner (order of `poly`), keep = corner indices that stay sharp"""
    P = np.array([q[:2] for q in poly], float); m = len(P); out = []
    for i in range(m):
        q = r if np.isscalar(r) else r[i]
        if q <= 1e-6 or n < 1 or i in keep: out.append(tuple(P[i])); continue
        a, b, c = P[i - 1], P[i], P[(i + 1) % m]; la, lc = np.linalg.norm(a - b), np.linalg.norm(c - b); u, v = (a - b) / la, (c - b) / lc; th = math.acos(float(np.clip(u @ v, -1, 1)))
        if th > PI - 1e-3: out.append(tuple(b)); continue
        t = min(q / math.tan(th / 2), la * .49, lc * .49); R = t * math.tan(th / 2); w = u + v; ctr = b + w / np.linalg.norm(w) * (R / sin(th / 2)); p0, p1 = b + u * t - ctr, b + v * t - ctr; g = PI - th
        for k in range(n + 1): f = k / n; out.append(tuple(ctr + (sin((1 - f) * g) * p0 + sin(f * g) * p1) / sin(g)))
    return out


def arc(c, r, a0, a1, n):
    """points on an arc, degrees, inclusive"""
    return [(c[0] + r * cos(rad(a0 + (a1 - a0) * i / n)), c[1] + r * sin(rad(a0 + (a1 - a0) * i / n))) for i in range(n + 1)]


def area2(p):
    p = np.asarray(p, float); x, y = p[:, 0], p[:, 1]
    return .5 * float(np.sum(x * np.roll(y, -1) - np.roll(x, -1) * y))


def _ring(p, ccw=True):
    p = [tuple(map(float, q[:2])) for q in p]; q = [p[0]]
    for a in p[1:]:
        if math.hypot(a[0] - q[-1][0], a[1] - q[-1][1]) > 1e-7: q.append(a)
    if math.hypot(q[0][0] - q[-1][0], q[0][1] - q[-1][1]) < 1e-7: q.pop()
    return np.array(q if (area2(q) > 0) == ccw else q[::-1])


def _miter(r):
    """outward mitre vectors of a CCW ring (outside = right of the walking direction)"""
    d = unit(np.roll(r, -1, 0) - r); n = np.stack([d[:, 1], -d[:, 0]], 1); p = np.roll(n, 1, 0)
    return (n + p) / np.maximum(1 + np.sum(n * p, 1, keepdims=True), .25)


def inset(ring, d):
    r = _ring(ring); return r - d * _miter(r)


def fillet(pts, r, n=4, closed=False):
    """3-D polyline with rounded corners (r scalar or per interior point)"""
    P = [np.asarray(p, float) for p in pts]; m = len(P); out = []
    for i in range(m):
        ri = r if np.isscalar(r) else r[i]
        if (not closed and i in (0, m - 1)) or ri <= 0: out.append(P[i]); continue
        a, b, c = P[i - 1], P[i], P[(i + 1) % m]; u, v = unit(a - b), unit(c - b); ca = float(np.clip(u @ v, -1, 1)); th = math.acos(ca)
        if th > PI - 1e-3: out.append(b); continue
        t = min(ri / math.tan(th / 2), .499 * np.linalg.norm(a - b), .499 * np.linalg.norm(c - b)); R = t * math.tan(th / 2)
        ctr = b + unit(u + v) * (R / math.sin(th / 2)); p0, p1 = b + u * t - ctr, b + v * t - ctr; w = PI - th
        for k in range(n + 1):
            s = k / n; out.append(ctr + (math.sin((1 - s) * w) * p0 + math.sin(s * w) * p1) / math.sin(w))
    return np.array(out)


def spline(pts, n=8, closed=False):
    """Catmull-Rom through points, n samples per span"""
    P = np.asarray(pts, float); m = len(P); out = []
    g = (lambda i: P[i % m]) if closed else (lambda i: P[i] if 0 <= i < m else (2 * P[0] - P[1] if i < 0 else 2 * P[-1] - P[-2]))
    for i in range(m if closed else m - 1):
        a, b, c, d = g(i - 1), g(i), g(i + 1), g(i + 2)
        for k in range(n):
            t = k / n; out.append(.5 * (2 * b + (c - a) * t + (2 * a - 5 * b + 4 * c - d) * t * t + (3 * b - a - 3 * c + d) * t ** 3))
    if not closed: out.append(P[-1])
    return np.array(out)


def tri2(p, counts):
    """ear clipping of a ring + holes -> CCW triangles"""
    p = np.ascontiguousarray(np.asarray(p, float)); t = earcut.triangulate_float64(p, np.cumsum(counts).astype(np.uint32)).reshape(-1, 3).astype(np.int64)
    c = np.cross(np.c_[p[t[:, 1]] - p[t[:, 0]], np.zeros(len(t))], np.c_[p[t[:, 2]] - p[t[:, 0]], np.zeros(len(t))])[:, 2]
    return np.where((c > 0)[:, None], t, t[:, ::-1])


def door_path(w, h, z0=0.0):
    """jamb up (-x), head, jamb down (+x): with nrm=+y the profile's a axis points into the opening"""
    return [(-w / 2, 0, z0), (-w / 2, 0, h), (w / 2, 0, h), (w / 2, 0, z0)]


def rect_path(x0, x1, z0, z1, y=0.0):
    """closed rectangle in the xz plane, same orientation as door_path (a points inwards with nrm=+y)"""
    return [(x0, y, z0), (x0, y, z1), (x1, y, z1), (x1, y, z0)]


def lerp(a, b, t): return a + (b - a) * t
def smoothstep(t): t = np.clip(t, 0, 1); return t * t * (3 - 2 * t)


# ------------------------------------------------------------------ asset builder
class Asset:
    def __init__(self, aid):
        self.id, self.L = aid, 0
        self.buf = [{}, {}, {}]; self.M = [np.eye(4)]; self.warn = []

    # ---- state
    def push(self, x=0, y=0, z=0, rz=0, rx=0, ry=0, s=1.0, m=None):
        """enter a local frame: translate * Rz * Ry * Rx * scale (s may be a 3-tuple, negative = mirror); leave it with pop()"""
        if m is None:
            c, d = np.cos(np.radians([rx, ry, rz])), np.sin(np.radians([rx, ry, rz]))
            X = np.array([[1, 0, 0], [0, c[0], -d[0]], [0, d[0], c[0]]]); Y = np.array([[c[1], 0, d[1]], [0, 1, 0], [-d[1], 0, c[1]]]); Z = np.array([[c[2], -d[2], 0], [d[2], c[2], 0], [0, 0, 1]])
            m = np.eye(4); m[:3, :3] = Z @ Y @ X @ np.diag((s,) * 3 if np.isscalar(s) else s); m[:3, 3] = (x, y, z)
        self.M.append(self.M[-1] @ m)

    def pop(self): self.M.pop()

    @contextmanager
    def at(self, *p, **k):
        """push / pop as a with-block"""
        self.push(*p, **k)
        try: yield self
        finally: self.pop()

    def seg(self, n, lo=6):
        """segment count for the current LOD (n = LOD0)"""
        k = (1, .6, .28)[self.L]; return max(lo if self.L else 3, int(round(n * k / 2)) * 2) if n > 3 else n

    def bev(self, b):
        return b if self.L == 0 else (b if self.L == 1 and b >= .0025 else 0.0)

    # ---- sink
    def add(self, mat, P, N, UV, I, pane=None):
        P, N, UV, I = np.asarray(P, float), np.asarray(N, float), np.asarray(UV, float), np.asarray(I, np.int64)
        m = self.M[-1]; A = m[:3, :3]; P = P @ A.T + m[:3, 3]; N = unit(N @ np.linalg.inv(A))
        if np.linalg.det(A) < 0: I = I[:, ::-1]
        a = np.linalg.norm(np.cross(P[I[:, 1]] - P[I[:, 0]], P[I[:, 2]] - P[I[:, 0]]), axis=1); I = I[a > 1e-11]
        if len(I): self.buf[self.L].setdefault(mat, []).append((P, N, UV, I, np.broadcast_to(np.asarray((0, 0, 0, 0) if pane is None else pane, float), (len(P), 4))))

    def mesh(self, mat, V, Q=None, T=None, crease=40, uv="box", w=None, grain=None, pane=None):
        """indexed quads/tris -> smooth corner normals (area weighted, limited by `crease`), UVs in metres.
        uv: 'box' | (quad uv Mx4x2, tri uv Kx3x2); w: per-face normal weight (small for bevel strips)"""
        V = np.asarray(V, float); Q = np.zeros((0, 4), int) if Q is None or not len(Q) else np.asarray(Q, int); T = np.zeros((0, 3), int) if T is None or not len(T) else np.asarray(T, int)
        nq, nt = len(Q), len(T)
        cq = np.cross(V[Q[:, 2]] - V[Q[:, 0]], V[Q[:, 3]] - V[Q[:, 1]]) if nq else np.zeros((0, 3)); ct = np.cross(V[T[:, 1]] - V[T[:, 0]], V[T[:, 2]] - V[T[:, 0]]) if nt else np.zeros((0, 3))
        c = np.concatenate([cq, ct]); ar = np.linalg.norm(c, axis=1); fn = unit(c); wt = ar * (1 if w is None else np.asarray(w, float))
        wt = np.maximum(wt, 1e-16)
        cv = np.concatenate([Q.reshape(-1), T.reshape(-1)]); cf = np.concatenate([np.repeat(np.arange(nq), 4), nq + np.repeat(np.arange(nt), 3)])
        # weld by position so that seams of the index grid are smooth as well
        _, inv = np.unique(np.round(V, 7) + 0.0, axis=0, return_inverse=True); cw = inv.reshape(-1)[cv]
        o = np.argsort(cw, kind="stable"); g, st, cnt = np.unique(cw[o], return_index=True, return_counts=True)
        cp, sp = np.repeat(cnt, cnt), np.repeat(st, cnt); i = np.repeat(np.arange(len(o)), cp); j = np.repeat(sp, cp) + np.arange(len(i)) - np.repeat(np.cumsum(cp) - cp, cp)
        fi, fj = cf[o[i]], cf[o[j]]; ok = np.einsum("ij,ij->i", fn[fi], fn[fj]) >= cos(rad(crease)) - 1e-9
        N = np.stack([np.bincount(i[ok], fn[fj[ok], k] * wt[fj[ok]], len(o)) for k in range(3)], 1); NN = np.empty_like(N); NN[o] = unit(N)
        bad = np.linalg.norm(NN, axis=1) < .5; NN[bad] = fn[cf[bad]]
        P = V[cv]
        if isinstance(uv, str):
            if grain is None and mat.startswith(WOOD): grain = "xyz"[int(np.argmax(np.ptp(V[np.unique(cv)], axis=0)))]
            k = np.argmax(np.abs(fn) + np.array([0, 1e-4, 2e-4]), axis=1)[cf]; a, b = np.array([1, 0, 0])[k], np.array([2, 2, 1])[k]; r = np.arange(len(P)); UV = np.stack([P[r, a], P[r, b]], 1)
            if grain is not None:
                gi = "xyz".index(grain); along = P[:, gi]; cross = np.where(a == gi, P[r, b], P[r, a]); hit = k != gi
                UV[hit] = np.stack([cross, along] if GRAIN_UV == "v" else [along, cross], 1)[hit]
        else:
            UV = np.concatenate([np.asarray(uv[0], float).reshape(-1, 2) if nq else np.zeros((0, 2)), np.asarray(uv[1], float).reshape(-1, 2) if nt else np.zeros((0, 2))])
            if (grain is None and mat.startswith(WOOD) or grain == "path") and GRAIN_UV == "u": UV = UV[:, ::-1]
        q = np.arange(nq * 4).reshape(-1, 4); sh = np.linalg.norm(P[q[:, 0]] - P[q[:, 2]], axis=1) <= np.linalg.norm(P[q[:, 1]] - P[q[:, 3]], axis=1) + 1e-9
        I = np.concatenate([q[sh][:, [0, 1, 2]], q[sh][:, [0, 2, 3]], q[~sh][:, [0, 1, 3]], q[~sh][:, [1, 2, 3]], np.arange(nt * 3).reshape(-1, 3) + nq * 4])
        self.add(mat, P, NN, UV, I, pane)

    # ---- boxes
    def box(self, mat, c, s, b=.002, n=None, grain=None, rz=0, rx=0, ry=0, skip="", sharp=""):
        """rounded box, c = (x, y, z of the underside), s = size, b = edge radius, n = segments per edge.
        skip = faces to leave out, sharp = faces without a bevel (for butting modules); 'x' = negative side, 'X' = positive side"""
        b = min(self.bev(b), min(s) * .49); n = (n or (3 if b >= .012 else 2 if b >= .005 else 1)) if self.L == 0 else 1
        h = np.array(s, float) / 2; Vs, Ns, Us, Is, k0, E = [], [], [], [], 0, np.eye(3); nm = lambda k, sg: ("xyz" if sg < 0 else "XYZ")[k]
        if grain is None and mat.startswith(WOOD): grain = "xyz"[int(np.argmax(h))]
        gi = None if grain is None else "xyz".index(grain); e = {(k, sg): 0.0 if nm(k, sg) in skip + sharp else b for k in range(3) for sg in (-1, 1)}
        lim = lambda k, sg: sg * (h[k] - e[k, sg])
        def put(P, N, k, I, U=None):  # k = projection axis
            nonlocal k0
            P = np.asarray(P, float); U = P if U is None else np.asarray(U, float); a, d = ((1, 2), (0, 2), (0, 1))[k]; uv = U[:, [a, d]]
            if gi is not None and gi != k: x = U[:, gi]; y = U[:, d if a == gi else a]; uv = np.stack([y, x] if GRAIN_UV == "v" else [x, y], 1)
            I = np.asarray(I); N = np.asarray(N, float); f = np.cross(P[I[:, 1]] - P[I[:, 0]], P[I[:, 2]] - P[I[:, 0]]); I = np.where((np.einsum("ij,ij->i", f, N[I].sum(1)) < 0)[:, None], I[:, ::-1], I)
            Vs.append(P); Ns.append(N); Us.append(uv); Is.append(I + k0); k0 += len(P)
        for k in range(3):
            u, v = (k + 1) % 3, (k + 2) % 3
            for sg in (-1, 1):
                if nm(k, sg) in skip: continue
                if nm(k, sg) in sharp and b > 0:  # full section with the neighbours' rounding
                    q = []
                    for i, j, a0 in ((1, 1, 0), (-1, 1, 90), (-1, -1, 180), (1, -1, 270)):
                        if e[u, i] and e[v, j]: q += [E[u] * (i * (h[u] - b) + b * cos(rad(a0 + 90 * t / n))) + E[v] * (j * (h[v] - b) + b * sin(rad(a0 + 90 * t / n))) for t in range(n + 1)]
                        else: q.append(E[u] * i * h[u] + E[v] * j * h[v])
                    P = [E[k] * sg * h[k] + x for x in q]; put(P, [E[k] * sg] * len(P), k, [[0, i, i + 1] for i in range(1, len(P) - 1)]); continue
                P = [E[k] * sg * h[k] + E[u] * lim(u, i) + E[v] * lim(v, j) for i, j in ((-1, -1), (1, -1), (1, 1), (-1, 1))]; put(P, [E[k] * sg] * 4, k, [[0, 1, 2], [0, 2, 3]])
        if b > 0:
            for k in range(3):
                u, v = (k + 1) % 3, (k + 2) % 3
                for su in (-1, 1):
                    for sv in (-1, 1):
                        if not (e[u, su] and e[v, sv]): continue
                        P, N, U, I = [], [], [], []
                        for i in range(n + 1):
                            f = PI / 2 * i / n; m = E[u] * su * cos(f) + E[v] * sv * sin(f); q = E[u] * su * (h[u] - b) + E[v] * sv * (h[v] - b)
                            for t in (-1, 1): P.append(q + m * b + E[k] * lim(k, t)); N.append(m); U.append(E[k] * lim(k, t) + E[v] * sv * (h[v] - b + b * f))
                        for i in range(n): I += [[2 * i, 2 * i + 1, 2 * i + 3], [2 * i, 2 * i + 3, 2 * i + 2]]
                        put(P, N, u, I, U)
            o = lambda i, j: i * (i + 1) // 2 + j
            for sx in (-1, 1):
                for sy in (-1, 1):
                    for sz in (-1, 1):
                        if not (e[0, sx] and e[1, sy] and e[2, sz]): continue
                        sg = np.array([sx, sy, sz]); q = sg * (h - b); P, N, U, I = [q + E[2] * sz * b], [E[2] * sz], [q], []
                        for i in range(1, n + 1):
                            th = PI / 2 * i / n
                            for j in range(i + 1): ph = PI / 2 * j / i; m = sg * np.array([sin(th) * cos(ph), sin(th) * sin(ph), cos(th)]); P.append(q + m * b); N.append(m); U.append(q + sg * b * th * np.array([cos(ph), sin(ph), 0]))
                        for i in range(n):
                            for j in range(i + 1):
                                I.append([o(i, j), o(i + 1, j), o(i + 1, j + 1)])
                                if j < i: I.append([o(i, j), o(i + 1, j + 1), o(i, j + 1)])
                        put(P, N, 2, I, U)
        with self.at(c[0], c[1], c[2] + h[2], rz=rz, rx=rx, ry=ry): self.add(mat, np.concatenate(Vs), np.concatenate(Ns), np.concatenate(Us), np.concatenate(Is))

    # ---- extruded polygon
    def extrude(self, mat, poly, z0, z1, holes=(), b=0.0, n=None, crease=35, top=True, bot=True, b_bot=None, mat_top=None, mat_bot=None, mat_hole=None, grain=None, hole_b=None):
        """prism along local z with rounded edges at both ends (exact normals); holes = rings, hole_b = edge radius at the holes"""
        nb = lambda q: (n or (3 if q >= .01 else 2 if q >= .005 else 1)) if self.L == 0 else 1; lim = (z1 - z0) * .49
        rings = [_ring(poly)] + [_ring(h, False) for h in holes]; tops, bots = [], []
        if grain is None and mat.startswith(WOOD): grain = "xyz"[int(np.argmax([*np.ptp(rings[0], axis=0), z1 - z0]))]
        for ri, r in enumerate(rings):
            bt = min(self.bev(b if ri == 0 or hole_b is None else hole_b), lim); bb = min(self.bev(b_bot), lim) if b_bot is not None else bt; lv = []  # (inset, z, tilt of the normal)
            if bb > 0: q = nb(bb); lv += [(bb * (1 - sin(PI / 2 * i / q)), z0 + bb * (1 - cos(PI / 2 * i / q)), 90 * i / q - 90) for i in range(q)]
            lv += [(0, z0 + bb, 0), (0, z1 - bt, 0)]
            if bt > 0: q = nb(bt); lv += [(bt * (1 - cos(PI / 2 * i / q)), z1 - bt + bt * sin(PI / 2 * i / q), 90 * i / q) for i in range(1, q + 1)]
            m, k = _miter(r), len(r); j = np.arange(k); ln = np.linalg.norm(np.roll(r, -1, 0) - r, axis=1); s = np.r_[0, np.cumsum(ln)]; d = unit(np.roll(r, -1, 0) - r); f = np.stack([d[:, 1], -d[:, 0]], 1)
            pv, nx, cc = np.roll(f, 1, 0), np.roll(f, -1, 0), cos(rad(crease))
            na = unit(np.where((np.sum(f * pv, 1) >= cc)[:, None], f * ln[:, None] + pv * np.roll(ln, 1)[:, None], f)); nbn = unit(np.where((np.sum(f * nx, 1) >= cc)[:, None], f * ln[:, None] + nx * np.roll(ln, -1)[:, None], f))
            P, N, U, I, t, off = [], [], [], [], 0.0, 0; rg = [np.c_[r - a * m, np.full(k, z)] for a, z, _ in lv]
            for l in range(len(lv) - 1):
                dt = math.hypot(lv[l + 1][0] - lv[l][0], lv[l + 1][1] - lv[l][1]); a0, a1 = rad(lv[l][2]), rad(lv[l + 1][2])
                for g, i, hn, a, u, v in ((rg[l], j, na, a0, s[j], t), (rg[l], (j + 1) % k, nbn, a0, s[j + 1], t), (rg[l + 1], (j + 1) % k, nbn, a1, s[j + 1], t + dt), (rg[l + 1], j, na, a1, s[j], t + dt)):
                    P.append(g[i]); N.append(np.c_[hn * cos(a), np.full(k, sin(a))]); U.append(np.stack([u, np.full(k, v)], 1))
                I += [np.stack([off + j, off + k + j, off + 2 * k + j], 1), np.stack([off + j, off + 2 * k + j, off + 3 * k + j], 1)]; off += 4 * k; t += dt
            U = np.concatenate(U)
            if grain is not None and (grain == "z") != (GRAIN_UV == "v"): U = U[:, ::-1]
            self.add(mat_hole if ri and mat_hole else mat, np.concatenate(P), np.concatenate(N), U, np.concatenate(I)); tops.append(rg[-1]); bots.append(rg[0])
        for on, rs, up, mt in ((top, tops, 1, mat_top or mat), (bot, bots, -1, mat_bot or mat)):
            if not on: continue
            P = np.concatenate(rs); T = tri2(P[:, :2], [len(q) for q in rs]); T = T if up > 0 else T[:, ::-1]; uv = P[:, :2].copy()
            if grain in ("x", "y") and (grain == "y") != (GRAIN_UV == "v"): uv = uv[:, ::-1]
            self.add(mt, P, np.tile((0, 0, float(up)), (len(P), 1)), uv, T)

    def extrude_x(self, mat, poly, x0, x1, **k):
        """polygon in (y, z) extruded along x"""
        with self.at(m=np.array([[0, 0, 1, 0], [1, 0, 0, 0], [0, 1, 0, 0], [0, 0, 0, 1.0]])): self.extrude(mat, poly, x0, x1, **k)

    def extrude_y(self, mat, poly, y0, y1, **k):
        """polygon in (x, z) extruded along y; b_bot / top / bot refer to -y .. mirrored: 'top' = -y face"""
        with self.at(m=np.array([[1, 0, 0, 0], [0, 0, -1, 0], [0, 1, 0, 0], [0, 0, 0, 1.0]])): self.extrude(mat, poly, -y1, -y0, **k)

    # ---- surfaces of revolution
    def lathe(self, mat, prof, seg=32, c=(0, 0, 0), axis="z", crease=35, a0=0.0, a1=360.0, exact=False, flip=False):
        """prof = [(r, z), ...] with the outside to the right when walking along it (bottom -> top on the outside)"""
        n = seg if exact else self.seg(seg, 8); full = abs(a1 - a0) >= 359.99; pr = np.array([(max(0.0, r), z) for r, z in prof], float); m = len(pr)
        th = np.radians(a0 + (a1 - a0) * np.arange(n + 1) / n); C, S = np.cos(th), np.sin(th)
        V = np.concatenate([np.stack([r * C, r * S, np.full(n + 1, z)], 1) for r, z in pr]); w = n + 1
        d = np.r_[0, np.cumsum(np.linalg.norm(np.diff(pr, axis=0), axis=1))]; R = max(1e-6, float(pr[:, 0].max())); Q, U = [], []
        j = np.arange(n)
        for i in range(m - 1):
            if pr[i, 0] < 1e-9 and pr[i + 1, 0] < 1e-9: continue
            Q.append(np.stack([i * w + j, i * w + j + 1, (i + 1) * w + j + 1, (i + 1) * w + j], 1)); dr, dz = pr[i + 1] - pr[i]
            if abs(dr) > 1.5 * abs(dz): U.append(V[Q[-1]][:, :, :2])
            else: U.append(np.stack([np.stack([th[j + a] * R, np.full(n, d[i + b])], 1) for a, b in ((0, 0), (1, 0), (1, 1), (0, 1))], 1))
        Q, U = np.concatenate(Q), np.concatenate(U)
        if flip: Q, U = Q[:, ::-1], U[:, ::-1]
        rx, ry = {"x": (0, 90), "-x": (0, -90), "y": (-90, 0), "-y": (90, 0), "z": (0, 0), "-z": (180, 0)}[axis]
        with self.at(*c, rx=rx, ry=ry): self.mesh(mat, V, Q, crease=max(crease, 360 / n * abs(a1 - a0) / 360 + 3), uv=(U, []), grain="none" if not mat.startswith(WOOD) else None)

    def cyl(self, mat, c, r, h, seg=24, b=0.0, r2=None, axis="z", n=None, caps="both", exact=False):
        """cylinder/cone from c along the axis; b = edge radius"""
        r2 = r if r2 is None else r2; b = min(self.bev(b), r * .49, r2 * .49 if r2 > 0 else 1, abs(h) * .49); n = (n or (3 if b >= .008 else 2 if b >= .003 else 1)) if self.L == 0 else 1; p = []
        if caps in ("both", "bot"): p.append((0, 0))
        if b > 0 and caps in ("both", "bot"): p += [(r - b + b * sin(PI / 2 * i / n), b - b * cos(PI / 2 * i / n)) for i in range(n + 1)]
        else: p.append((r, 0))
        if b > 0 and caps in ("both", "top"): p += [(r2 - b + b * cos(PI / 2 * i / n), h - b + b * sin(PI / 2 * i / n)) for i in range(n + 1)]
        else: p.append((r2, h))
        if caps in ("both", "top"): p.append((0, h))
        self.lathe(mat, p, seg, c, axis, crease=50 if b > 0 else 35, exact=exact)

    # ---- tubes and sweeps
    def tube(self, mat, path, r, seg=12, caps="flat", closed=False, exact=False, up=None):
        """round bar along a polyline; r scalar or per point"""
        P = np.asarray(path, float); n = len(P); s = seg if exact else self.seg(seg, 5); R = np.full(n, float(r)) if np.isscalar(r) else np.asarray(r, float)
        e = unit(np.diff(np.r_[P, P[:1]] if closed else P, axis=0))
        if closed: T = unit(e + np.roll(e, 1, 0))
        else: T = np.r_[e[:1], unit(e[1:] + e[:-1]), e[-1:]]
        ref = np.asarray(up, float) if up is not None else (V3(0, 0, 1) if abs(T[0][2]) < .9 else V3(1, 0, 0)); x = unit(np.cross(T[0], ref)); X = []
        for i in range(n):
            v = x - T[i] * (x @ T[i])
            if np.linalg.norm(v) < .2: k = e[i - 1]; x = unit(x - k * (x @ k)); v = x - T[i] * (x @ T[i])    # two sharp corners in a row: carry the frame along the straight piece, otherwise the ring collapses
            x = unit(v); X.append(x)
        if closed:  # distribute the twist
            y = unit(X[-1] - T[0] * (X[-1] @ T[0])); tw = math.atan2(np.cross(y, X[0]) @ T[0], y @ X[0])
            X = [X[i] * cos(tw * i / n) + np.cross(T[i], X[i]) * sin(tw * i / n) for i in range(n)]
        A = 2 * PI * np.arange(s + 1) / s; rings = []
        for i in range(n + (1 if closed else 0)):
            k = i % n; y = np.cross(T[k], X[k]); f = np.outer(np.cos(A), X[k]) + np.outer(np.sin(A), y)
            if 0 < i < n - 1 or closed:  # keep the bar thickness in mitred corners
                a = e[k - 1]; ct = max(.5, float(a @ T[k])); d = unit(np.cross(np.cross(a, T[k]), T[k])) if ct < .9999 else np.zeros(3); f = f + np.outer(f @ d, d) * (1 / ct - 1)
            rings.append(P[k] + f * R[k])
        V = np.concatenate(rings); w = s + 1; L = np.r_[0, np.cumsum(np.linalg.norm(np.diff(np.r_[P, P[:1]] if closed else P, axis=0), axis=1))]; Q, U = [], []; j = np.arange(s); rm = float(R.max())
        for i in range(len(rings) - 1):
            Q.append(np.stack([i * w + j, i * w + j + 1, (i + 1) * w + j + 1, (i + 1) * w + j], 1)); U.append(np.stack([np.stack([A[j + a] * rm, np.full(s, L[i + b])], 1) for a, b in ((0, 0), (1, 0), (1, 1), (0, 1))], 1))
        self.mesh(mat, V, np.concatenate(Q), crease=max(50, 360 / s + 5), uv=(np.concatenate(U), []), grain="path" if mat.startswith(WOOD) else "none")
        if caps and not closed:
            for i, sg in ((0, -1), (n - 1, 1)):
                if R[i] < 1e-6: continue
                t = T[i] * sg; ring = rings[i][:-1]
                if caps == "round" and self.L < 2:
                    m = 3 if self.L == 0 else 1; vv = [ring]
                    for q in range(1, m + 1): f = PI / 2 * q / m; vv.append(P[i] + (ring - P[i]) * cos(f) + t * R[i] * sin(f))
                    G = np.concatenate([np.r_[z, z[:1]] for z in vv]); q = np.concatenate([np.stack([l * w + j, l * w + j + 1, (l + 1) * w + j + 1, (l + 1) * w + j], 1) for l in range(m)]); q = q if sg > 0 else q[:, ::-1]
                    self.mesh(mat, G, q, crease=80)
                else:
                    I = np.array([[0, k, k + 1] for k in range(1, s - 1)]); I = I if sg > 0 else I[:, ::-1]; uv = np.stack([(ring - P[i]) @ X[i], (ring - P[i]) @ np.cross(T[i], X[i])], 1)
                    self.add(mat, ring, np.tile(t, (s, 1)), uv, I)

    def sweep(self, mat, prof, path, nrm=(0, 1, 0), closed=False, crease=50, caps=True, soft=.0045):
        """closed profile polygon [(a, b)] along a planar path with mitred corners.
        a = nrm x direction (points into the opening for the path jamb-up, head, jamb-down with nrm=+y), b = nrm;
        profile edges shorter than `soft` are treated as edge rounding (flat faces keep flat normals)"""
        pr = _ring(prof); K = len(pr); w = np.where(np.linalg.norm(np.roll(pr, -1, 0) - pr, axis=1) < soft, 1e-3, 1.0); P = np.asarray(path, float); nr = unit(np.asarray(nrm, float)); n = len(P); pts = np.r_[P, P[:1]] if closed else P; e = unit(np.diff(pts, axis=0)); A = np.cross(nr, e); R = []
        for i in range(n):
            a0 = A[i - 1] if (i > 0 or closed) else A[0]; a1 = A[i] if i < len(A) else A[-1]; m = (a0 + a1) / max(.2, 1 + a0 @ a1); R.append(P[i] + np.outer(pr[:, 0], m) + np.outer(pr[:, 1], nr))
        s = np.r_[0, np.cumsum(np.linalg.norm(np.roll(pr, -1, 0) - pr, axis=1))]; j = np.arange(K); j1 = (j + 1) % K; Q, U = [], []; V = np.concatenate(R)
        for i in range(len(e)):
            i1 = (i + 1) % n; q = np.stack([i * K + j, i * K + j1, i1 * K + j1, i1 * K + j], 1); Q.append(q); al = V[q] @ e[i]
            U.append(np.stack([np.stack([s[j], s[j + 1], s[j + 1], s[j]], 1), al], -1))
        self.mesh(mat, V, np.concatenate(Q), crease=crease, uv=(np.concatenate(U), []), w=np.tile(w, len(e)), grain="path" if mat.startswith(WOOD) else "none")
        if caps and not closed:
            T = tri2(pr, [K])
            self.add(mat, R[0], np.tile(-e[0], (K, 1)), pr, T[:, ::-1]); self.add(mat, R[-1], np.tile(e[-1], (K, 1)), pr, T)

    # ---- free-form
    def loft(self, mat, rings, crease=60, cap0=True, cap1=True, uv="loft", flip=False, closed=True):
        """rings M x K x 3 (CCW seen from the end, i.e. from outside at the last ring) -> skin with planar caps"""
        G = np.asarray(rings, float); M, K = G.shape[:2]; V = G.reshape(-1, 3); kk = K if closed else K - 1; j = np.arange(kk); j1 = (j + 1) % K; Q, U = [], []
        L = np.r_[0, np.cumsum(np.linalg.norm(np.diff(G, axis=0), axis=2).mean(1))]; mid = G[np.argmax([np.linalg.norm(np.diff(g, axis=0), axis=1).sum() for g in G])]; s = np.r_[0, np.cumsum(np.linalg.norm(np.roll(mid, -1, 0) - mid, axis=1))]
        for i in range(M - 1):
            Q.append(np.stack([i * K + j, i * K + j1, (i + 1) * K + j1, (i + 1) * K + j], 1)); U.append(np.stack([np.stack([s[j + a], np.full(kk, L[i + b])], 1) for a, b in ((0, 0), (1, 0), (1, 1), (0, 1))], 1))
        Q = np.concatenate(Q); U = np.concatenate(U); T = []
        for on, i, sg in ((cap0, 0, -1), (cap1, M - 1, 1)):
            if not on or np.ptp(G[i], axis=0).max() < 1e-7: continue
            c = G[i]; nn = unit(np.sum(np.cross(c, np.roll(c, -1, 0)), 0)); ax = unit(c[0] - c.mean(0)); ay = np.cross(nn, ax); p2 = np.stack([(c - c.mean(0)) @ ax, (c - c.mean(0)) @ ay], 1)
            t = tri2(p2, [K]); T.append((t if sg > 0 else t[:, ::-1]) + i * K)
        T = np.concatenate(T) if T else np.zeros((0, 3), int)
        if flip: Q, U, T = Q[:, ::-1], U[:, ::-1], T[:, ::-1]
        if uv == "loft": UT = np.stack([V[T][:, :, 0], V[T][:, :, 1]], -1) if len(T) else []; uv = (U, UT)
        self.mesh(mat, V, Q, T, crease=crease, uv=uv, grain="path" if mat.startswith(WOOD) and not isinstance(uv, str) else None)

    def grid(self, mat, G, crease=70, thick=0.0, uv=None, flip=False, grain=None):
        """M x N x 3 patch (normal = dM x dN); thick > 0 adds a back side offset along -normal and a rim"""
        G = np.asarray(G, float); M, N = G.shape[:2]; i, j = np.meshgrid(np.arange(M - 1), np.arange(N - 1), indexing="ij"); i, j = i.ravel(), j.ravel(); id_ = lambda a, b: a * N + b
        Q = np.stack([id_(i, j), id_(i + 1, j), id_(i + 1, j + 1), id_(i, j + 1)], 1); V = G.reshape(-1, 3)
        if uv is None:
            lu = np.r_[0, np.cumsum(np.linalg.norm(np.diff(G, axis=0), axis=2).mean(1))]; lv = np.r_[0, np.cumsum(np.linalg.norm(np.diff(G, axis=1), axis=2).mean(0))]; W = np.stack(np.broadcast_arrays(lu[:, None], lv[None, :]), -1).reshape(-1, 2)
        else: W = np.asarray(uv, float).reshape(-1, 2)
        U = W[Q]
        if flip: Q, U = Q[:, ::-1], U[:, ::-1]
        if thick:
            fn = np.cross(V[Q[:, 2]] - V[Q[:, 0]], V[Q[:, 3]] - V[Q[:, 1]]); vn = np.zeros_like(V)
            for k in range(4): np.add.at(vn, Q[:, k], fn)
            B = V - unit(vn) * thick; o = len(V); rim = [id_(a, 0) for a in range(M)] + [id_(M - 1, b) for b in range(1, N)] + [id_(a, N - 1) for a in range(M - 2, -1, -1)] + [id_(0, b) for b in range(N - 2, 0, -1)]
            r = np.array(rim); r1 = np.roll(r, -1); R = np.stack([r, r + o, r1 + o, r1], 1); s = np.r_[0, np.cumsum(np.linalg.norm(V[r1] - V[r], axis=1))]; k = np.arange(len(r))
            UR = np.stack([np.stack([s[k], np.zeros(len(r))], 1), np.stack([s[k], np.full(len(r), thick)], 1), np.stack([s[k + 1], np.full(len(r), thick)], 1), np.stack([s[k + 1], np.zeros(len(r))], 1)], 1)
            if flip: R, UR = R[:, ::-1], UR[:, ::-1]
            Q = np.concatenate([Q, Q[:, ::-1] + o, R]); U = np.concatenate([U, U[:, ::-1], UR]); V = np.r_[V, B]
        self.mesh(mat, V, Q, crease=crease, uv=(U, []), grain=grain or ("path" if mat.startswith(WOOD) else "none"))

    def quad(self, mat, p, uv=None, pane=None):
        """flat quad, CCW seen from the front"""
        p = np.asarray(p, float); n = unit(np.cross(p[1] - p[0], p[2] - p[0]))
        if uv is None: w, h = np.linalg.norm(p[1] - p[0]), np.linalg.norm(p[3] - p[0]); uv = [(0, 0), (w, 0), (w, h), (0, h)]
        self.add(mat, p, np.tile(n, (4, 1)), uv, [[0, 1, 2], [0, 2, 3]], pane)

    def pane(self, mat, x0, x1, z0, z1, y=0.0, kind=4, rnd=.5, back=False):
        """glass pane / mirror in a vertical plane facing +y (uv 0..1 over the pane, `_PANE` = width, height, random, kind)"""
        P = [(x1, y, z0), (x0, y, z0), (x0, y, z1), (x1, y, z1)]
        if back: P = [(x0, y, z0), (x1, y, z0), (x1, y, z1), (x0, y, z1)]
        m = self.M[-1][:3, :3]; self.quad(mat, P, [(0, 0), (1, 0), (1, 1), (0, 1)], (abs(x1 - x0) * np.linalg.norm(m[:, 0]), abs(z1 - z0) * np.linalg.norm(m[:, 2]), rnd, kind))

    # ---- small hardware
    def screw(self, p, r=.004, axis="y", mat="steel_brushed", h=None):
        if self.L: return
        h = h or r * .5; self.lathe(mat, [(r, 0), (r, h * .4), (r * .75, h), (r * .42, h), (r * .36, h * .35), (0, h * .35)], 12, p, axis, exact=True)

    # ---- output
    def welded(self, L):
        out = {}
        for mat, parts in self.buf[L].items():
            P = np.concatenate([q[0] for q in parts]); N = np.concatenate([q[1] for q in parts]); U = np.concatenate([q[2] for q in parts]); X = np.concatenate([q[4] for q in parts])
            o = np.cumsum([0] + [len(q[0]) for q in parts[:-1]]); I = np.concatenate([q[3] + k for q, k in zip(parts, o)])
            key = np.c_[np.round(P * 2e5), np.round(N * 500), np.round(U * 2e4), np.round(X * 1e4)].astype(np.int64); _, first, inv = np.unique(key, axis=0, return_index=True, return_inverse=True); inv = inv.reshape(-1); I = inv[I]
            I = I[(I[:, 0] != I[:, 1]) & (I[:, 1] != I[:, 2]) & (I[:, 0] != I[:, 2])]; use, I = np.unique(I, return_inverse=True); I = I.reshape(-1, 3); first = first[use]
            r = np.argsort(I.min(1), kind="stable"); out[mat] = (P[first], N[first], U[first], I[r], X[first])
        return out

    def tris(self, L): return sum(len(q[3]) for p in self.buf[L].values() for q in p)

    def bbox(self, L=0):
        P = np.concatenate([q[0] for p in self.buf[L].values() for q in p]); return P.min(0), P.max(0)

    def save(self, path=None):
        k = Kit(); path = Path(path) if path else ROOT / f"assets/furniture/{self.id}.glb"; path.parent.mkdir(parents=True, exist_ok=True)
        for L in range(3):
            p = k.part(f"LOD{L}")
            for mat, (P, N, U, I, X) in sorted(self.welded(L).items()):
                p.tris(mat, P, U, I, N, pane=None); p.b[mat]["pane"][-1] = X
        k.save(str(path), quiet=True); return path


def build(aid, fn, **kw):
    """run fn(a, **kw) for the three LODs"""
    a = Asset(aid)
    for L in range(3): a.L = L; a.M = [np.eye(4)]; fn(a, **kw)
    a.L = 0; return a
