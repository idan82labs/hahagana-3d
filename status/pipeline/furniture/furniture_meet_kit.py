"""Shared modelling helpers of the furniture_meet team (visitor/meeting chairs, tables, lounge, walls, booth).

An asset is a function `f(L)` (L = LOD 0, 1, 2) registered with `@asset(id, ...)`; it returns the Blender objects of that LOD.
Every LOD is modelled with its own resolution (no blind decimation of hard surfaces); soft parts are cloth-simulated once, then
reduced per LOD with the normals of the dense mesh.  `run()` builds assets, bakes vertex AO into COLOR_0.a and writes
assets/furniture/<id>.glb + data/furniture.d/furniture_meet.json.

Metres, z up, front = +y, origin on the floor at the footprint centre.
UV0 in metres.  Wood: grain runs along +U (GRAIN_U); every wooden part gets its own offset so boards never share the same figure.
"""
import fcntl, json, math, os, sys, time, zlib
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
import numpy as np
import bpy, bmesh
from mathutils import Matrix, Quaternion, Vector
from mathutils.bvhtree import BVHTree
import bpykit
from bpykit import ROOT, apply_mods, bevel, box, cylinder, join, link, mat, reset, smooth, subsurf, tri_count, tube, uv_box
from meshkit import Kit, triangulate

GRAIN_U = True
MATS = bpykit._M
ASSETS = {}
DATA = ROOT / "data/furniture.d/furniture_meet.json"
rad = math.radians


# ------------------------------------------------------------------ small maths
def norm(v):
    v = np.asarray(v, float); n = np.linalg.norm(v, axis=-1, keepdims=True)
    return v / np.where(n < 1e-12, 1, n)


def sstep(a, b, x):
    t = np.clip((np.asarray(x, float) - a) / (b - a), 0, 1); return t * t * (3 - 2 * t)


def lerp(a, b, t): return a + (b - a) * t


def spline(pts, n=None, closed=False, t=None, tension=.5):
    """centripetal-ish Catmull-Rom through points; n samples (or explicit parameters t in 0..len-1)"""
    P = np.asarray(pts, float); m = len(P)
    if t is None: t = np.linspace(0, m if closed else m - 1, n, endpoint=not closed)
    t = np.asarray(t, float); i = np.floor(t).astype(int)
    if not closed: i = np.clip(i, 0, m - 2)
    f = (t - i)[:, None]
    g = (lambda k: P[k % m]) if closed else (lambda k: np.where((k < 0)[:, None], 2 * P[0] - P[1], np.where((k > m - 1)[:, None], 2 * P[-1] - P[-2], P[np.clip(k, 0, m - 1)])))
    a, b, c, d = g(i - 1), g(i), g(i + 1), g(i + 2)
    m1, m2 = (c - a) * tension, (d - b) * tension
    return (2 * f**3 - 3 * f**2 + 1) * b + (f**3 - 2 * f**2 + f) * m1 + (-2 * f**3 + 3 * f**2) * c + (f**3 - f**2) * m2


def arclen(P, closed=False):
    P = np.asarray(P, float); d = np.linalg.norm(np.diff(np.vstack([P, P[:1]]) if closed else P, axis=0), axis=1)
    return np.concatenate([[0], np.cumsum(d)])


def resample(P, n=None, closed=False, step=None, s=None):
    """points at equal arc length (or at explicit normalised positions s)"""
    P = np.asarray(P, float); Q = np.vstack([P, P[:1]]) if closed else P; L = arclen(Q)
    if s is None:
        if n is None: n = max(2, int(round(L[-1] / step)) + (0 if closed else 1))
        s = np.linspace(0, 1, n, endpoint=not closed)
    return np.stack([np.interp(np.asarray(s) * L[-1], L, Q[:, k]) for k in range(Q.shape[1])], 1)


def rrect(w, d, r, n=6, cx=0., cy=0.):
    """rounded rectangle, CCW, 4*(n+1) points"""
    r = min(r, w / 2 - 1e-6, d / 2 - 1e-6); out = []
    for k, (sx, sy) in enumerate(((1, 1), (-1, 1), (-1, -1), (1, -1))):
        for a in np.linspace(k * math.pi / 2, (k + 1) * math.pi / 2, n + 1): out.append((cx + sx * (w / 2 - r) + r * math.cos(a), cy + sy * (d / 2 - r) + r * math.sin(a)))
    return np.array(out)


def rrect_dense(w, d, r, n=6, step=.25):
    """rounded rectangle whose straight sides are also split (for bending / AO)"""
    P = rrect(w, d, r, n); out = []
    for a, b in zip(P, np.roll(P, -1, 0)):
        k = max(1, int(round(np.linalg.norm(b - a) / step)))
        out += [a + (b - a) * i / k for i in range(k)]
    return np.array(out)


def circle(r, n, phase=0.): return np.array([(r * math.cos(2 * math.pi * i / n + phase), r * math.sin(2 * math.pi * i / n + phase)) for i in range(n)])


def superellipse(w, d, p, n):
    t = np.linspace(0, 2 * math.pi, n, endpoint=False); c, s = np.cos(t), np.sin(t)
    return np.stack([w / 2 * np.sign(c) * np.abs(c)**(2 / p), d / 2 * np.sign(s) * np.abs(s)**(2 / p)], 1)


def offset(poly, d):
    """inward offset of a smooth CCW outline by vertex normals (d may be per vertex)"""
    P = np.asarray(poly, float); e = norm(np.roll(P, -1, 0) - P); n = np.stack([-e[:, 1], e[:, 0]], 1); m = norm(n + np.roll(n, 1, 0))
    k = 1 / np.clip(np.sum(m * n, 1), .35, 1); return P + m * (np.broadcast_to(d, len(P)) * k)[:, None]


def rng(*key): return np.random.default_rng(zlib.crc32(repr(key).encode()))


def fbm(x, y, seed, octaves=3, f=1.):
    """cheap smooth deterministic noise (sum of rotated sines), about -1..1"""
    g = rng("fbm", seed); out = np.zeros(np.broadcast(x, y).shape); a = 1.; s = 0
    for o in range(octaves):
        for _ in range(3):
            t, p, q = g.uniform(0, 2 * math.pi, 3); k = 2 * math.pi * f * 2**o * g.uniform(.7, 1.3)
            out = out + a * np.sin(k * (x * math.cos(t) + y * math.sin(t)) + p) * np.sin(k * .7 * (y * math.cos(t) - x * math.sin(t)) + q); s += a * .5
        a *= .5
    return out / s


# ------------------------------------------------------------------ mesh builders
def mesh(name, V, F, material, uv=None, angle=None):
    """V Nx3, F list of index tuples, uv per vertex (Nx2) or per corner (sum(len(f)) x 2).  angle = auto-sharp angle (None = all smooth)"""
    me = bpy.data.meshes.new(name); me.from_pydata([tuple(map(float, v)) for v in V], [], [tuple(int(i) for i in f) for f in F]); me.update()
    o = link(name, me, material); l = me.uv_layers.new(name="UVMap")
    if uv is not None:
        uv = np.asarray(uv, float); vi = np.empty(len(me.loops), "i4"); me.loops.foreach_get("vertex_index", vi)
        if len(uv) == len(V) and len(uv) != len(me.loops): uv = uv[vi]
        l.data.foreach_set("uv", uv.astype("f4").ravel())
    else: uv_box(o)
    if angle is None: me.shade_smooth()
    else: smooth(o, angle)
    return o


def grid(name, P, material, close_u=False, close_v=False, uv=None, flip=False, angle=None, swap_uv=False, uv_off=(0, 0), center=True):
    """surface from a grid of points P[i,j]; outward normal = d/di x d/dj.  Metric UV: u = arc length along i, v = along j"""
    P = np.asarray(P, float); nu, nv = P.shape[:2]; idx = np.arange(nu * nv).reshape(nu, nv)
    I = list(range(nu)) + ([0] if close_u else []); J = list(range(nv)) + ([0] if close_v else [])
    if uv is None:
        Q = P[I][:, J]; du = np.linalg.norm(np.diff(Q, axis=0), axis=2); dv = np.linalg.norm(np.diff(Q, axis=1), axis=2)
        U = np.concatenate([np.zeros((1, len(J))), np.cumsum(du, 0)]); W = np.concatenate([np.zeros((len(I), 1)), np.cumsum(dv, 1)], 1)
        if center and not close_u: U = U - U[len(I) // 2]
        elif close_u: U = np.repeat(U.mean(1, keepdims=True), len(J), 1)
        if close_v: W = np.repeat(W.mean(0, keepdims=True), len(I), 0)
        uv = np.stack([U, W], 2)
    if swap_uv: uv = uv[..., ::-1]
    F, T = [], []
    for a in range(len(I) - 1):
        for b in range(len(J) - 1):
            q = [(a, b), (a + 1, b), (a + 1, b + 1), (a, b + 1)]
            if flip: q = q[::-1]
            f = [idx[I[x], J[y]] for x, y in q]; k = [t for t in range(4) if np.linalg.norm(P.reshape(-1, 3)[f[t]] - P.reshape(-1, 3)[f[t - 1]]) > 1e-7]
            if len(k) < 3: continue
            F.append([f[t] for t in k]); T += [uv[q[t]] for t in k]
    o = mesh(name, P.reshape(-1, 3), F, material, np.array(T) + uv_off, angle); weld(o, 1e-6); return o


def weld(o, d=1e-5):
    bm = bmesh.new(); bm.from_mesh(o.data); bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=d)
    bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context="VERTS"); bm.to_mesh(o.data); bm.free(); return o


def frames(path, up=(0, 0, 1), closed=False):
    """tangent, side, up frames along a polyline; fixed up hint"""
    P = np.asarray(path, float); d = (np.roll(P, -1, 0) - np.roll(P, 1, 0)) if closed else np.gradient(P, axis=0); T = norm(d)
    u = np.broadcast_to(np.asarray(up, float), P.shape); S = norm(np.cross(T, u)); return T, S, np.cross(S, T)


def transport(path, start=None, closed=False):
    """rotation-minimising frames"""
    P = np.asarray(path, float); T = norm((np.roll(P, -1, 0) - np.roll(P, 1, 0)) if closed else np.gradient(P, axis=0)); s = np.array(start if start is not None else ((0, 0, 1) if abs(T[0][2]) < .9 else (1, 0, 0)), float)
    S = []
    for t in T: s = norm(s - t * (s @ t)); S.append(s)
    S = np.array(S)
    if closed:   # distribute the closing twist
        a = S[-1] - T[0] * (S[-1] @ T[0]); a = norm(a); tw = math.atan2(np.cross(a, S[0]) @ T[0], a @ S[0]); k = np.linspace(0, tw, len(P))
        S = np.array([s * math.cos(q) + np.cross(t, s) * math.sin(q) for s, t, q in zip(S, T, k)])
    return T, S, np.cross(T, S)


def sweep(name, path, section, material, up=None, start=None, closed=False, scale=None, caps=True, angle=40, grain="u", uv_off=None):
    """closed section (CCW in side/up plane, metres) along a path.  scale: per-station factor (scalar or (su, sv)).
    grain 'u': u runs along the path (wood grain), v around"""
    P = np.asarray(path, float); S2 = np.asarray(section, float); n, m = len(P), len(S2)
    T, S, U = frames(P, up, closed) if up is not None else transport(P, start, closed)
    if up is None: S, U = S, U
    sc = np.ones((n, 2)) if scale is None else np.broadcast_to(np.asarray(scale, float).reshape(n, -1), (n, 2)) if np.ndim(scale) else np.full((n, 2), scale)
    G = np.array([[P[i] + S[i] * q[0] * sc[i, 0] + U[i] * q[1] * sc[i, 1] for q in S2] for i in range(n)])
    # orientation: section CCW around T => outward normals need (around, along) ordering
    ln = arclen(P, closed); lm = arclen(S2 * sc.mean(0), True); I = list(range(n)) + ([0] if closed else []); V = G.reshape(-1, 3); F, W = [], []
    ccw_ = np.dot(np.cross(S[0], U[0]), T[0]) > 0
    for a in range(len(I) - 1):
        for b in range(m):
            q = [(a, b), (a, b + 1), (a + 1, b + 1), (a + 1, b)]
            if not ccw_: q = q[::-1]
            F.append([I[x] * m + y % m for x, y in q]); W += [(ln[x], lm[y]) for x, y in q]
    if caps and not closed:
        c = list(range(m)); e = [(n - 1) * m + k for k in range(m)]
        F.append(c[::-1] if ccw_ else c); W += [tuple(S2[k] * sc[0]) for k in (c[::-1] if ccw_ else c)]
        F.append(e if ccw_ else e[::-1]); W += [tuple(S2[k - (n - 1) * m] * sc[-1]) for k in (e if ccw_ else e[::-1])]
    W = np.array(W)
    if grain == "v": W = W[:, ::-1]
    r = rng(name, "uv"); W = W + (np.asarray(uv_off) if uv_off is not None else r.uniform(0, 1, 2))
    return mesh(name, V, F, material, W, angle)


def rsec(w, h, r, n=3):
    """rounded rectangular section for sweeps (CCW)"""
    return rrect(w, h, r, n)


def lathe(name, prof, material, seg=32, angle=40, c=(0, 0, 0), close_top=True, close_bottom=True, arc=None, grain="v", wob=None):
    """profile [(r, z)...] bottom to top (outer side), revolved about z.  Radii of 0 are welded into poles; open ends are capped flat"""
    pr = [tuple(map(float, p)) for p in prof]
    if close_bottom and pr[0][0] > 1e-6: pr = [(0., pr[0][1])] + pr
    if close_top and pr[-1][0] > 1e-6: pr = pr + [(0., pr[-1][1])]
    A = np.linspace(0, 2 * math.pi, seg, endpoint=False); pr = np.array(pr); L = arclen(pr); V, F, W = [], [], []; ring = []
    for k, (r, z) in enumerate(pr):
        if r < 1e-6: ring.append([len(V)] * (seg + 1)); V.append((0, 0, z))
        else:
            b = len(V); ring.append([b + i for i in range(seg)] + [b]); V += [((r + (wob(a, z) if wob else 0)) * math.cos(a), (r + (wob(a, z) if wob else 0)) * math.sin(a), z) for a in A]
    rm = max(p[0] for p in pr)
    for k in range(len(pr) - 1):
        flat = abs(pr[k][1] - pr[k + 1][1]) < 1e-9 or abs(pr[k][1] - pr[k + 1][1]) < .35 * abs(pr[k][0] - pr[k + 1][0])
        for i in range(seg):
            q = [(k, i), (k, i + 1), (k + 1, i + 1), (k + 1, i)]; f = [ring[a][b] for a, b in q]; keep = [t for t in range(4) if f[t] != f[t - 1]]
            if len(keep) < 3: continue
            F.append([f[t] for t in keep])
            for t in keep:
                a, b = q[t]; th = 2 * math.pi * b / seg; r = pr[a][0]
                if flat: W.append((r * math.cos(th), r * math.sin(th)))
                else: W.append((th * max(r, .15 * rm), L[a]) if grain == "v" else (L[a], th * max(r, .15 * rm)))
    W = np.array(W) + rng(name, "uv").uniform(0, 1, 2); o = mesh(name, V, F, material, W, angle)
    o.data.transform(Matrix.Translation(c)); return o


def slab(name, outline, profile, material, edge=None, grain="x", angle=30, holes=(), uv_off=None, bottom=True, weighted=True, skip=()):
    """horizontal board: `outline` CCW polygon, `profile` [(inset, z)...] from the bottom to the top.  Planar metric UV on caps, edge band u = perimeter.
    edge = material of the rim (default same)"""
    O = np.asarray(outline, float); R = [np.c_[offset(O, i) if abs(i) > 1e-9 else O, np.full(len(O), z)] for i, z in profile]
    return slab_rings(name, R, material, edge, grain, angle, holes, uv_off, bottom, weighted, skip)


def slab_rings(name, R, material, edge=None, grain="x", angle=30, holes=(), uv_off=None, bottom=True, weighted=True, skip=()):
    """board from explicit rings (lists of n points, bottom to top, same topology).  skip = ring edge indices without side faces"""
    R = [np.asarray(r, float) for r in R]; n = len(R[0]); O = R[int(np.argmax([np.ptp(r[:, 0]) for r in R]))][:, :2]; per = arclen(O, True); m0 = np.concatenate([[0], np.cumsum([np.linalg.norm(b - a, axis=1).mean() for a, b in zip(R, R[1:])])])
    V = list(np.concatenate(R)); F, W, M = [], [], []; r = rng(name, "uv").uniform(0, 2, 2) if uv_off is None else np.asarray(uv_off, float)
    for k in range(len(R) - 1):
        for i in range(n):
            if i in skip: continue
            j = (i + 1) % n; F.append([k * n + i, k * n + j, (k + 1) * n + j, (k + 1) * n + i]); M.append(1 if edge else 0)
            for a, b in ((i, k), (i + 1, k), (i + 1, k + 1), (i, k + 1)): W.append((per[a] + r[0], m0[b] + r[1]))
    def cap(k, up):
        hs = [np.asarray(h, float) for h in holes]; v, t = triangulate(R[k][:, :2], hs); ids = []
        for q in v:
            d = np.hypot(*(R[k][:, :2] - q).T); m_ = int(np.argmin(d))
            if d[m_] < 1e-7: ids.append(k * n + m_)
            else: ids.append(len(V)); V.append(np.array([q[0], q[1], R[k][0][2]]))
        for a in t:
            a = a if up else a[::-1]; F.append([ids[i] for i in a]); M.append(0)
            for i in a: q = V[ids[i]]; W.append((q[0] + r[0], q[1] + r[1]) if grain == "x" else (q[1] + r[0], -q[0] + r[1]))
    cap(len(R) - 1, True)
    if bottom: cap(0, False)
    o = mesh(name, V, F, [material] + ([edge] if edge else []), W, angle); o.data.polygons.foreach_set("material_index", M)
    if weighted:
        weight_normals(o); N = corner_normals(o)
        for f in o.data.polygons:      # caps shade perfectly flat
            if abs(f.normal.z) > .9999: N[f.loop_start:f.loop_start + f.loop_total] = (0, 0, math.copysign(1, f.normal.z))
        o.data.normals_split_custom_set(N.tolist())
    return o


def weight_normals(o):
    w = o.modifiers.new("w", "WEIGHTED_NORMAL"); w.keep_sharp = True; w.weight = 100; apply_mods(o); return o


def prism(name, outline, z0, z1, material, ch=.003, grain="x", angle=50, seg=1):
    """extruded outline with chamfered/rounded top and bottom edges"""
    ch = min(ch, (z1 - z0) * .45)
    if ch <= 0: pr = [(0, z0), (0, z1)]
    elif seg == 1: pr = [(ch, z0), (0, z0 + ch), (0, z1 - ch), (ch, z1)]
    else:
        a = np.linspace(0, math.pi / 2, seg + 1); pr = [(ch * (1 - math.sin(t)), z0 + ch * (1 - math.cos(t))) for t in a] + [(ch * (1 - math.cos(t)), z1 - ch * (1 - math.sin(t))) for t in a]
    return slab(name, outline, pr, material, grain=grain, angle=angle)


def uv_grain(o, axis="x", off=None):
    """box projection with u along the grain axis (object space, metres) and a per-part offset"""
    k = "xyz".index(axis); me = o.data; uv = me.uv_layers.active; co = me.vertices; r = rng(o.name, "g").uniform(0, 2, 2) if off is None else off
    for p in me.polygons:
        n = p.normal; m = max(range(3), key=lambda i: abs(n[i])); ax = [i for i in range(3) if i != m]
        if k in ax: ax = [k] + [i for i in ax if i != k]
        for li in p.loop_indices: v = co[me.loops[li].vertex_index].co; uv.data[li].uv = (v[ax[0]] + r[0], v[ax[1]] + r[1])
    return o


def bar(name, c, size, material, bev=.003, seg=1, rot=0., grain=None):
    """box() with grain aware UVs; c = xy centre + z of the underside"""
    o = box(name, (0, 0, 0), size, material, bev, seg); g = grain or "xyz"[int(np.argmax(size))]; uv_grain(o, g)
    o.data.transform(Matrix.Translation(c) @ Matrix.Rotation(rad(rot), 4, "Z")); return o


def move(o, t=(0, 0, 0), rx=0., ry=0., rz=0., pivot=(0, 0, 0)):
    p = Vector(pivot); m = Matrix.Translation(Vector(t) + p) @ Matrix.Rotation(rad(rz), 4, "Z") @ Matrix.Rotation(rad(ry), 4, "Y") @ Matrix.Rotation(rad(rx), 4, "X") @ Matrix.Translation(-p)
    N = corner_normals(o) if o.data.has_custom_normals else None; o.data.transform(m)
    if N is not None: o.data.normals_split_custom_set((N @ np.array(m.to_3x3().transposed())).tolist())
    return o


def dup(o, t=(0, 0, 0), rz=0., name=None, pivot=(0, 0, 0)):
    q = o.copy(); q.data = o.data.copy(); q.name = name or o.name; bpy.context.scene.collection.objects.link(q); return move(q, t, rz=rz, pivot=pivot)


def mirror(o, axis=0, name=None):
    """mirrored copy with correct winding and normals"""
    N = corner_normals(o); q = o.copy(); q.data = o.data.copy(); q.name = name or o.name; bpy.context.scene.collection.objects.link(q); s = [1, 1, 1]; s[axis] = -1
    me = q.data; me.transform(Matrix.Diagonal((*s, 1))); custom = o.data.has_custom_normals; me.flip_normals()
    if custom:
        N = N * np.array(s); out = np.empty_like(N)
        for p in me.polygons:
            a, n = p.loop_start, p.loop_total; out[a] = N[a]; out[a + 1:a + n] = N[a + 1:a + n][::-1]
        me.normals_split_custom_set(out.tolist())
    return q


def corner_normals(o):
    me = o.data; n = np.empty(len(me.loops) * 3, "f4"); me.corner_normals.foreach_get("vector", n); return n.reshape(-1, 3).astype(float)


def verts(o):
    v = np.empty(len(o.data.vertices) * 3, "f4"); o.data.vertices.foreach_get("co", v); return v.reshape(-1, 3).astype(float)


def set_verts(o, V): o.data.vertices.foreach_set("co", np.asarray(V, "f4").ravel()); o.data.update(); return o


def displace(o, fn):
    """fn(V, N) -> new V, N = smooth vertex normals"""
    n = np.empty(len(o.data.vertices) * 3, "f4"); o.data.vertices.foreach_get("normal", n); return set_verts(o, fn(verts(o), n.reshape(-1, 3).astype(float)))


class Spine:
    """side profile (y, z) of a sheet; b = arc length from its first point.  Normal = left of the walking direction (rotated by `side`)"""
    def __init__(self, pts, n=400, side=1):
        P = resample(spline(pts, 40 * len(pts)), n); T = norm(np.gradient(P, axis=0)); self.P, self.T, self.N, self.s = P, T, np.stack([-T[:, 1], T[:, 0]], 1) * side, arclen(P); self.L = self.s[-1]
    def _i(self, A, b): return np.stack([np.interp(b, self.s, A[:, k]) for k in (0, 1)], -1)
    def pos(self, b): return self._i(self.P, b)
    def nrm(self, b): return norm(self._i(self.N, b))
    def tan(self, b): return norm(self._i(self.T, b))
    def map(self, a, b, h):
        """(lateral, along, height above the sheet) -> xyz"""
        b = np.asarray(b, float); q = self.pos(b) + self.nrm(b) * np.asarray(h, float)[..., None]; return np.stack([np.broadcast_to(a, q.shape[:-1]), q[..., 0], q[..., 1]], -1)


def bull(e, R): return np.sqrt(np.clip(1 - (1 - np.clip(np.asarray(e, float) / R, 0, 1))**2, 0, 1))


def simplify(P, tol=.0008, longest=.09, closed=False):
    """fewest points of a polyline that stay within tol (Douglas-Peucker), no gap longer than `longest`"""
    P = np.asarray(P, float); P = P[np.r_[True, np.linalg.norm(np.diff(P, axis=0), axis=1) > 1e-6]]
    if closed: P = np.vstack([P, P[:1]]) if np.linalg.norm(P[0] - P[-1]) > 1e-6 else P
    keep = {0, len(P) - 1}; todo = [(0, len(P) - 1)]
    if closed: k = int(np.argmax(np.linalg.norm(P - P[0], axis=1))); keep.add(k); todo = [(0, k), (k, len(P) - 1)]
    while todo:
        a, b = todo.pop()
        if b - a < 2: continue
        q = P[a + 1:b] - P[a]; d = P[b] - P[a]; l = np.linalg.norm(d); t = np.clip(q @ d / max(l * l, 1e-12), 0, 1); e = np.linalg.norm(q - t[:, None] * d, axis=1); m = int(np.argmax(e))
        if e[m] > tol or l > longest: m = m if e[m] > tol else (b - a) // 2 - 1; m += a + 1; keep.add(m); todo += [(a, m), (m, b)]
    k = sorted(keep); return P[k[:-1] if closed else k]


# ------------------------------------------------------------------ upholstery
def cord(name, path, r, material, sides=5, closed=True, step=None, tol=None, L=0):
    """piping / welt cord along a polyline (already on the seam)"""
    P = np.asarray(path, float)
    if step: P = resample(P, closed=closed, step=step)
    if tol: P = simplify(P, tol, .09, closed)
    return sweep(name, P, circle(r, sides, math.pi / sides), material, closed=closed, angle=None, caps=not closed, uv_off=(0, 0))


def square_to_rrect(A, B, w, d, r):
    """(A, B) in metres on a w x d rectangle -> same grid squeezed into a rectangle with corner radius r (elliptical corner map); r = scalar or (rear -y, front +y)"""
    X, Y = A.copy(), B.copy(); r = np.where(B > 0, r[1], r[0]) if np.ndim(r) else r; a = (np.abs(A) - (w / 2 - r)) / r; b = (np.abs(B) - (d / 2 - r)) / r; k = (a > 0) & (b > 0)
    u, v = np.clip(a, 0, 1), np.clip(b, 0, 1)
    X = np.where(k, np.sign(A) * (w / 2 - r + r * u * np.sqrt(1 - v * v / 2)), X); Y = np.where(k, np.sign(B) * (d / 2 - r + r * v * np.sqrt(1 - u * u / 2)), Y); return X, Y


def stations(a, b, step, edge=()):
    """positions from a to b with extra support lines at the given distances from both ends"""
    e = sorted(edge); s = [a + x for x in e] + [b - x for x in e]; lo = a + (e[-1] if e else 0); hi = b - (e[-1] if e else 0); n = max(1, int(round((hi - lo) / step)))
    return np.array(sorted(set(np.round([a, b, *s, *np.linspace(lo, hi, n + 1)], 6))))


def cushion_mesh(name, w, d, h, r=.04, step=.024, material="fabric_a", edge=(.008,), border=None, taper=None):
    """rest shape of a box cushion: top + bottom panel and a boxing strip; returns object and the two seam loops (vertex ids, CCW).
    taper(x, y) -> (dz_bottom, dz_top) optional.  UV: panels planar, strip u = perimeter"""
    xs, ys = stations(-w / 2, w / 2, step, edge), stations(-d / 2, d / 2, step, edge); A, B = np.meshgrid(xs, ys, indexing="ij"); X, Y = square_to_rrect(A, B, w, d, r); nx, ny = X.shape
    per = [(i, 0) for i in range(nx)] + [(nx - 1, j) for j in range(1, ny)] + [(i, ny - 1) for i in range(nx - 2, -1, -1)] + [(0, j) for j in range(ny - 2, 0, -1)]
    zb, zt = np.zeros_like(X), np.full_like(X, h)
    if taper: lo, hi = taper(X, Y); zb, zt = zb + lo, zt + hi
    V = [(X[i, j], Y[i, j], zt[i, j]) for i in range(nx) for j in range(ny)]; nb = len(V); V += [(X[i, j], Y[i, j], zb[i, j]) for i in range(nx) for j in range(ny)]
    tid = lambda i, j: i * ny + j; F, W, S = [], [], []
    for i in range(nx - 1):
        for j in range(ny - 1):
            q = [(i, j), (i + 1, j), (i + 1, j + 1), (i, j + 1)]; F.append([tid(*k) for k in q]); W += [(X[k], Y[k]) for k in q]; S.append(0)
            q = q[::-1]; F.append([nb + tid(*k) for k in q]); W += [(X[k] + 3, -Y[k]) for k in q]; S.append(1)
    m = len(per); Pp = np.array([(X[k], Y[k]) for k in per]); lp = arclen(Pp, True); ns = border or max(2, int(round(h / step))); rows = [[nb + tid(*k) for k in per]]
    for s in range(1, ns):
        b = len(V); V += [(X[k], Y[k], zb[k] + (zt[k] - zb[k]) * s / ns) for k in per]; rows.append([b + i for i in range(m)])
    rows.append([tid(*k) for k in per])
    for s in range(ns):
        for i in range(m):
            j = (i + 1) % m; F.append([rows[s][i], rows[s][j], rows[s + 1][j], rows[s + 1][i]]); W += [(lp[i], h * s / ns + 5), (lp[i + 1], h * s / ns + 5), (lp[i + 1], h * (s + 1) / ns + 5), (lp[i], h * (s + 1) / ns + 5)]; S.append(2)
    o = mesh(name, V, F, material, np.array(W)); top, bot = rows[-1], rows[0]; seam_edges(o, top); seam_edges(o, bot)
    g = o.vertex_groups.new(name="seam"); g.add(sorted(set(top + bot)), 1., "REPLACE"); o["strip"] = 2 * nx * ny; o["grid"] = [nx, ny, ns]; o["X"] = X.ravel().tolist(); o["Y"] = Y.ravel().tolist(); return o, top, bot


def seam_edges(o, loop, sharp=True):
    s = {tuple(sorted((a, b))) for a, b in zip(loop, loop[1:] + loop[:1])}
    for e in o.data.edges:
        if tuple(sorted(e.vertices)) in s: e.use_seam = True; e.use_edge_sharp = sharp


def pillow_mesh(name, w, h, step=.022, material="fabric_b", r=.03, ears=.0):
    """rest shape of a knife-edge scatter cushion in the xy plane: two panels sewn along the outline"""
    xs, ys = stations(-w / 2, w / 2, step), stations(-h / 2, h / 2, step); A, B = np.meshgrid(xs, ys, indexing="ij"); X, Y = square_to_rrect(A, B, w, h, r); nx, ny = X.shape
    pinch = 1 - ears * (1 - (2 * B / h)**2); X = X * pinch; pinch = 1 - ears * (1 - (2 * A / w)**2); Y = Y * pinch
    V, ids = [], np.zeros((2, nx, ny), int)
    for s in (0, 1):
        for i in range(nx):
            for j in range(ny):
                e = i in (0, nx - 1) or j in (0, ny - 1)
                if s and e: ids[1, i, j] = ids[0, i, j]; continue
                ids[s, i, j] = len(V); d = min(1, min(i, nx - 1 - i, j, ny - 1 - j) / 3); V.append((X[i, j], Y[i, j], (.012 if s == 0 else -.012) * d))
    F, W = [], []
    for i in range(nx - 1):
        for j in range(ny - 1):
            q = [(i, j), (i + 1, j), (i + 1, j + 1), (i, j + 1)]; F.append([ids[0][k] for k in q]); W += [(X[k], Y[k]) for k in q]; q = q[::-1]; F.append([ids[1][k] for k in q]); W += [(X[k] + 3, Y[k]) for k in q]
    per = [ids[0, i, 0] for i in range(nx)] + [ids[0, nx - 1, j] for j in range(1, ny)] + [ids[0, i, ny - 1] for i in range(nx - 2, -1, -1)] + [ids[0, 0, j] for j in range(ny - 2, 0, -1)]
    o = mesh(name, V, F, material, np.array(W)); per = [int(p) for p in per]; seam_edges(o, per); g = o.vertex_groups.new(name="seam"); g.add(per, 1., "REPLACE"); o["pillow"] = [nx, ny]; o["ids"] = ids.ravel().tolist(); o["X"] = X.ravel().tolist(); o["Y"] = Y.ravel().tolist(); return o, per


def subsample(src, ni, nj, name, rows=3, rear=True):
    """coarse LOD of a simulated cushion straight from its panel grids: seams stay exact, normals come from the full resolution panels.
    rear = keep the hidden panel: True, False or "rim" (only its outer ring of cells: closes the slit over a rounded deck edge)"""
    V = verts(src); mat = src.data.materials[0].name; objs = []
    def panel(tag, P, I, J, uv, flip=False, closed=False, rim=False):
        Q = np.concatenate([P[-1:], P, P[:1]]) if closed else P; du = np.gradient(Q, axis=0); du = du[1:-1] if closed else du; N = norm(np.cross(du, np.gradient(P, axis=1))) * (-1 if flip else 1); U = uv if uv.ndim == 3 and uv.shape[0] != P.shape[0] else uv[I][:, J]
        o = grid(name + tag, P[I][:, J], mat, close_u=closed, uv=U, flip=flip); n = N[I][:, J].reshape(-1, 3)
        if rim:
            bm = bmesh.new(); bm.from_mesh(o.data); inner = [f for f in bm.faces if all(0 < v.index // len(J) < len(I) - 1 and 0 < v.index % len(J) < len(J) - 1 for v in f.verts)]; bmesh.ops.delete(bm, geom=inner, context="FACES_ONLY"); bm.to_mesh(o.data); bm.free()
        if len(o.data.vertices) == len(n): o.data.normals_split_custom_set_from_vertices(n.tolist())
        objs.append(o)
    pick = lambda n, k: np.unique(np.round(np.linspace(0, n - 1, k)).astype(int))
    if "pillow" in src:
        nx, ny = src["pillow"]; ids = np.array(src["ids"]).reshape(2, nx, ny); uv = np.stack([np.array(src["X"]), np.array(src["Y"])], 1).reshape(nx, ny, 2); I, J = pick(nx, ni), pick(ny, nj)
        for k in (0, 1)[:2 if rear else 1]: panel(f"p{k}", V[ids[k]], I, J, uv + 3 * k, bool(k))
        return objs
    nx, ny, ns = src["grid"]; nb = nx * ny; uv = np.stack([np.array(src["X"]), np.array(src["Y"])], 1).reshape(nx, ny, 2); I, J = pick(nx, ni), pick(ny, nj); panel("t", V[:nb].reshape(nx, ny, 3), I, J, uv)
    if rear: panel("b", V[nb:2 * nb].reshape(nx, ny, 3), I, J, uv + 3, True, rim=rear == "rim")
    per = [(i, 0) for i in range(nx)] + [(nx - 1, j) for j in range(1, ny)] + [(i, ny - 1) for i in range(nx - 2, -1, -1)] + [(0, j) for j in range(ny - 2, 0, -1)]; m = len(per); t = np.array([i * ny + j for i, j in per])
    P = np.stack([V[nb + t]] + [V[2 * nb + (k - 1) * m + np.arange(m)] for k in range(1, ns)] + [V[t]], 1); K = np.array([q for q, (i, j) in enumerate(per) if (i in I and j in (0, ny - 1)) or (j in J and i in (0, nx - 1))]); R = pick(ns + 1, rows); l = arclen(P[:, -1], True); h = arclen(P[0])
    L_ = np.append(l[K], l[-1]); panel("s", P, K, R, np.stack([np.repeat(L_[:, None], len(R), 1), np.repeat(h[R][None], len(L_), 0) + 5], -1), closed=True); return objs


def soft_box(name, lo, hi, r, material, L=0, step=.12, bulge=.006, noise=.0010, seed=None, skip="", deform=None, uv_off=(0, 0)):
    """upholstered block: rounded edges, slightly crowned faces, uneven by a millimetre.  Returns object and the edge loops of the +-x/+-y/+-z panels (for welts)"""
    lo, hi = np.array(lo, float), np.array(hi, float); c, h = (lo + hi) / 2, (hi - lo) / 2; r = np.broadcast_to(np.asarray(r, float), 3); near = ((.36, 1.), (1.,), ())[L]; S = []
    for k in range(3):
        rk = min(r[(k + 1) % 3], r[(k + 2) % 3], h[k] * .98) if L < 2 else 0; S.append(stations(-h[k], h[k], step if L < 2 else 9, [q * rk for q in near]) if L < 2 else np.array([-h[k], h[k]]))
    rr = float(min(r.min(), h.min() * .98)); V, F, W, loops = [], [], [], {}; seed = seed or name
    for k in range(3):
        a, b = (k + 1) % 3, (k + 2) % 3
        for sg in (-1, 1):
            key = "-+"[sg > 0] + "xyz"[k]
            A, B = np.meshgrid(S[a], S[b], indexing="ij"); P = np.zeros((*A.shape, 3)); P[..., k] = sg * h[k]; P[..., a] = A; P[..., b] = B
            q = np.clip(P, -(h - rr), h - rr); d = P - q; ln = np.linalg.norm(d, axis=-1, keepdims=True); n = d / np.maximum(ln, 1e-9); Q = q + n * rr if L < 2 else P
            if L < 2:
                e = np.minimum(h[a] - np.abs(A), h[b] - np.abs(B)); w = sstep(0, min(h[a], h[b], .16), e); Q = Q + n * (bulge * w + noise * w * fbm(A + k, B + sg, seed, 2, 2.6))[..., None]
            m0 = len(V); nx, ny = A.shape; V += list(Q.reshape(-1, 3)); idx = m0 + np.arange(nx * ny).reshape(nx, ny)
            ring = [idx[i, 0] for i in range(nx)] + [idx[nx - 1, j] for j in range(1, ny)] + [idx[i, ny - 1] for i in range(nx - 2, -1, -1)] + [idx[0, j] for j in range(ny - 2, 0, -1)]; loops[key] = (np.array([V[i] for i in ring]) + c, np.array([n.reshape(-1, 3)[i - m0] for i in ring]))
            if key in skip.split(): continue
            for i in range(nx - 1):
                for j in range(ny - 1):
                    f = [(i, j), (i + 1, j), (i + 1, j + 1), (i, j + 1)]; f = f if sg > 0 else f[::-1]; F.append([idx[t] for t in f])
                    for t in f: x, y = A[t] + c[a], B[t] + c[b]; W.append((x, y) if k == 2 else (x, y) if k == 0 else (y, x))
    V = np.array(V) + c; V = deform(V) if deform else V
    if deform: loops = {k: (deform(p), n) for k, (p, n) in loops.items()}
    o = mesh(name, V, F, material, np.array(W) + uv_off, None if L < 2 else 40); weld(o, 2e-5); return o, loops


def turned_leg(name, x, y, h, L, r0=.021, r1=.0125, splay=(0, 0), material="wood_oak", tip="metal_black", top=.012, seg=16):
    """tapered round leg from z = h down to the floor, splayed by (dx, dy), black tip and glide"""
    t = np.array([0, .04, .5, .86, .861, .985, 1.]) if L == 0 else np.array([0, 1.]); objs = []; seg = (seg, 8, 4)[L]; P0 = np.array([x, y, h + top]); d = np.array([splay[0], splay[1], -(h + top)])
    if L == 0:
        a = sweep(name, P0 + d * np.array([0, .3, .7, .88])[:, None], circle(1, seg), material, start=(1, 0, 0), scale=np.interp([0, .3, .7, .88], [0, 1], [r0, r1]), angle=50); b = sweep(name + "tip", P0 + d * np.array([.88, .985, 1.])[:, None], circle(1, seg), tip, start=(1, 0, 0), scale=np.array([np.interp(.88, [0, 1], [r0, r1]) + .0006, r1 + .0006, r1 - .001]), angle=50); objs = [a, b]
    else: objs = [sweep(name, P0 + d * t[:, None], circle(1, seg), material, start=(1, 0, 0), scale=np.array([r0, r1]), angle=60)]
    for o in objs: V = verts(o); V[:, 2] = np.maximum(V[:, 2], 0); set_verts(o, V)
    return objs


def collider(o, thick=.004, friction=20):
    m = o.modifiers.new("col", "COLLISION"); o.collision.thickness_outer = thick; o.collision.thickness_inner = .02; o.collision.cloth_friction = friction; return o


def inflate(o, pressure=1., frames=30, tension=25., bend=1.5, shear=10., gravity=0., gdir=(0, 0, -1), shrink=0., colliders=(), quality=6, mass=.25, pin=None, target=None, damp=4., self_col=False, collide_quality=3, internal=0., settle=None):
    """cloth simulation with inner pressure (kPa-ish Blender units); shrink = seam thread shortening (puckers).  Result replaces the mesh."""
    sc = bpy.context.scene; sc.frame_start = 1; sc.frame_end = frames; sc.frame_set(1); sc.use_gravity = True; sc.gravity = Vector(gdir) * 9.81
    m = o.modifiers.new("cloth", "CLOTH"); s = m.settings; s.quality = quality; s.mass = mass; s.air_damping = damp; s.tension_stiffness = s.compression_stiffness = tension; s.shear_stiffness = shear; s.bending_stiffness = bend
    s.tension_damping = s.compression_damping = 10; s.shear_damping = 8; s.bending_damping = 1.; s.use_pressure = True; s.uniform_pressure_force = pressure; s.effector_weights.gravity = gravity
    if target: s.use_pressure_volume = True; s.target_volume = target
    if shrink: s.vertex_group_shrink = "seam"; s.shrink_min = 0.; s.shrink_max = shrink
    if pin: s.vertex_group_mass = pin; s.pin_stiffness = 1.
    if internal: s.use_internal_springs = True; s.internal_spring_max_length = 0.; s.internal_tension_stiffness = internal; s.internal_compression_stiffness = internal
    c = m.collision_settings; c.use_collision = bool(colliders); c.distance_min = .004; c.collision_quality = collide_quality; c.use_self_collision = self_col; c.self_distance_min = .004
    m.point_cache.frame_start = 1; m.point_cache.frame_end = frames
    for f in range(1, frames + 1):
        sc.frame_set(f)
    V = np.empty(len(o.data.vertices) * 3, "f4"); e = o.evaluated_get(bpy.context.evaluated_depsgraph_get()); e.data.vertices.foreach_get("co", V)
    o.modifiers.clear(); sc.frame_set(1); return set_verts(o, V.reshape(-1, 3))


def soft_clamp(d, k): return np.where(d > k, d, k * np.exp(np.minimum(d, k) / k - 1))


def press(V, p, n, k=.010, w=None):
    """push points softly out of the half space behind the plane (p, n): what would penetrate is squeezed into the last k metres"""
    n = norm(np.asarray(n, float)); d = (V - np.asarray(p, float)) @ n; q = soft_clamp(d, k) - d; return V + (q if w is None else q * w)[:, None] * n


def crumple(o, seed, a=.0018, f=2.5):
    """uneven rest shape, so that no two cushions inflate alike"""
    V = verts(o); return set_verts(o, V + np.stack([fbm(V[:, 0], V[:, 1] + V[:, 2], (seed, k), 2, f) for k in range(3)], 1) * a)


def upright(V, lean=0., rz=0., roll=0., t=(0, 0, 0)):
    """cushion plane (x width, y up, z front) -> standing, front to +y, leaning back by `lean` degrees, turned by rz"""
    M = Matrix.Translation(t) @ Matrix.Rotation(rad(rz), 4, "Z") @ Matrix.Rotation(rad(lean), 4, "X") @ Matrix.Rotation(rad(180), 4, "Z") @ Matrix.Rotation(rad(90), 4, "X") @ Matrix.Rotation(rad(roll), 4, "Z"); M = np.array(M); return V @ M[:3, :3].T + M[:3, 3]


def relax(o, it=2, f=.5, keep=()):
    """Laplacian smoothing of vertex positions; `keep` vertex ids are only smoothed along themselves"""
    me = o.data; E = np.empty(len(me.edges) * 2, "i4"); me.edges.foreach_get("vertices", E); E = E.reshape(-1, 2); V = verts(o); n = len(V); k = np.zeros(n, bool); k[list(keep)] = True
    m = ~(k[E[:, 0]] ^ k[E[:, 1]]); D = E[m]; D2 = E[~m]; D2 = np.where(k[D2[:, :1]], D2[:, ::-1], D2)   # free vertices also see seam neighbours
    for _ in range(it):
        s, c = np.zeros((n, 3)), np.zeros(n)
        for a, b in ((0, 1), (1, 0)): np.add.at(s, D[:, a], V[D[:, b]]); np.add.at(c, D[:, a], 1)
        np.add.at(s, D2[:, 0], V[D2[:, 1]]); np.add.at(c, D2[:, 0], 1); V = V + (s / np.maximum(c, 1)[:, None] - V) * (f * (c > 0))[:, None]
    return set_verts(o, V)


def refine(o, levels=1):
    """Catmull-Clark once more for a smooth dense source"""
    s = o.modifiers.new("s", "SUBSURF"); s.levels = s.render_levels = levels; s.boundary_smooth = "PRESERVE_CORNERS"; s.uv_smooth = "PRESERVE_BOUNDARIES"; apply_mods(o); return o


def reduce(dense, tris, name=None, drop=None, sharp=True):
    """decimated copy (about `tris` triangles) that keeps the shading normals of the dense mesh.  drop(center, normal) -> True removes hidden faces first"""
    o = dense.copy(); o.data = dense.data.copy(); o.name = name or dense.name; bpy.context.scene.collection.objects.link(o)
    if drop:
        bm = bmesh.new(); bm.from_mesh(o.data); bmesh.ops.delete(bm, geom=[f for f in bm.faces if drop(f.calc_center_median(), f.normal)], context="FACES"); bm.to_mesh(o.data); bm.free()
    n = tri_count(o)
    if tris < n: d = o.modifiers.new("d", "DECIMATE"); d.ratio = tris / n; d.use_collapse_triangulate = True; apply_mods(o)
    own = corner_normals(o); t = o.modifiers.new("t", "DATA_TRANSFER"); t.object = dense; t.use_loop_data = True; t.data_types_loops = {"CUSTOM_NORMAL"}; t.loop_mapping = "POLYINTERP_NEAREST"; t.max_distance = 0.; apply_mods(o)
    N = norm(corner_normals(o)); me = o.data; f = np.empty(len(me.polygons) * 3, "f4"); me.polygons.foreach_get("normal", f); n_ = np.empty(len(me.polygons), "i4"); me.polygons.foreach_get("loop_total", n_); f = np.repeat(f.reshape(-1, 3), n_, 0)
    q = (N * own).sum(1); w = np.clip((q - .45) / .3, 0, 1)[:, None]; N = norm(N * w + own * (1 - w)); q = (N * f).sum(1); N = np.where(q[:, None] < .15, norm(N + f * .9), N); me.normals_split_custom_set(N.tolist()); return o     # thin edges must not pick up the far side


# ------------------------------------------------------------------ AO, assembly, export
def hemi(n):
    i = np.arange(n) + .5; r = np.sqrt(i / n); t = math.pi * (1 + 5**.5) * i; return np.stack([r * np.cos(t), r * np.sin(t), np.sqrt(1 - r * r)], 1)


def bake_ao(o, rays=48, dist=.45, floor=.45, lo=.18, power=1., wall=None, inner=0.):
    """ambient occlusion per corner -> float array 0..1.  floor = weight of floor hits, wall = y of a wall plane behind the object;
    inner = weight of samples inside the adjoining triangles (coarse LODs: keeps a dark crevice corner from smearing over a whole triangle)"""
    me = o.data; me.calc_loop_triangles(); V = verts(o); mats = [m.name for m in me.materials]; T, P = np.empty(len(me.loop_triangles) * 3, "i4"), np.empty(len(me.loop_triangles), "i4")
    me.loop_triangles.foreach_get("vertices", T); me.loop_triangles.foreach_get("material_index", P); T = T.reshape(-1, 3); T = T[[not mats[p].startswith("glass") for p in P]]
    N = corner_normals(o); vi = np.empty(len(me.loops), "i4"); me.loops.foreach_get("vertex_index", vi); key = np.c_[vi, np.round(N * 12).astype(int)]; K, inv = np.unique(key, axis=0, return_inverse=True); inv = inv.ravel()
    first = np.full(len(K), -1); first[inv[::-1]] = np.arange(len(inv))[::-1]; H = hemi(rays); bvh = BVHTree.FromPolygons(V.tolist(), T.tolist()); ao = np.ones(len(K)); bad = np.zeros(len(K), bool)
    def sample(p, n):
        n = n / max(1e-9, np.linalg.norm(n)); a = np.array((0, 0, 1.) if abs(n[2]) < .9 else (1., 0, 0)); s = np.cross(a, n); s /= np.linalg.norm(s); u = np.cross(n, s); D = H[:, :1] * s + H[:, 1:2] * u + H[:, 2:] * n; p = p + n * .0015; org = Vector(p); occ = 0.; back = 0
        for d in D:
            h = bvh.ray_cast(org, Vector(d), dist); t = h[3] if h[0] is not None else 1e9
            if t < dist and h[1].dot(Vector(d)) > 0 and t < .06: back += 1
            q = p[2] / -d[2] if d[2] < -1e-3 else 1e9
            if wall is not None and d[1] < -1e-3:
                w = (p[1] - wall) / -d[1]
                if w < t and w < q: q = max(0, w)
            if t < dist and t <= q: occ += (1 - t / dist)**.7
            elif q < dist: occ += floor * (1 - q / dist)**.7
        return 1 - occ / rays, back > rays * .45
    around = {}
    if inner:
        L_ = np.empty(len(me.loop_triangles) * 3, "i4"); me.loop_triangles.foreach_get("loops", L_); L_ = L_.reshape(-1, 3); X = V[vi[L_]]; ar = np.linalg.norm(np.cross(X[:, 1] - X[:, 0], X[:, 2] - X[:, 0]), axis=1); mid = X.mean(1)
        for t in np.argsort(-ar):
            for j in range(3):
                q = around.setdefault(int(inv[L_[t, j]]), [])
                if len(q) < 4: q.append((ar[t], X[t, j] * .45 + mid[t] * .55))
    for k, c in enumerate(first):
        ao[k], bad[k] = sample(V[vi[c]], N[c])
        if inner and k in around:
            r = [(w, *sample(p, N[c])) for w, p in around[k]]; r = [(w, v) for w, v, x in r if not x]
            if r: m = sum(w * v for w, v in r) / sum(w for w, _ in r); ao[k] = m if bad[k] else ao[k] * (1 - inner) + m * inner; bad[k] = False
    A = ao[inv]; B = bad[inv]
    if B.any():   # buried corners take the value of visible corners of the same face
        for p in me.polygons:
            a = slice(p.loop_start, p.loop_start + p.loop_total); b = B[a]
            if b.any() and not b.all(): A[a] = np.where(b, np.maximum(.35, A[a][~b].min()), A[a])
    return np.clip(lo + (1 - lo) * np.clip(A, 0, 1)**power, 0, 1)


GRAINED = ("wood", "steel_brushed", "gold_brushed")      # texture sets with a direction; the library runs it along +v


def arrays(o, ao=None):
    """-> {material: (P, N, UV, C, pane, idx)} de-duplicated.  Parts are authored with the grain along +u, grained materials are turned to +v here"""
    me = o.data; me.calc_loop_triangles(); nt = len(me.loop_triangles); L, M = np.empty(nt * 3, "i4"), np.empty(nt, "i4"); me.loop_triangles.foreach_get("loops", L); me.loop_triangles.foreach_get("material_index", M); L = L.reshape(-1, 3)
    vi = np.empty(len(me.loops), "i4"); me.loops.foreach_get("vertex_index", vi); P = verts(o)[vi]; N = norm(corner_normals(o)); uv = np.empty(len(me.loops) * 2, "f4"); me.uv_layers.active.data.foreach_get("uv", uv); uv = uv.reshape(-1, 2).astype(float)
    C = np.ones((len(vi), 4)); C[:, 3] = 1 if ao is None else ao
    if "tint" in me.attributes: t = np.empty(len(me.attributes["tint"].data) * 4, "f4"); me.attributes["tint"].data.foreach_get("color", t); C[:, :3] = t.reshape(-1, 4)[:, :3]
    pane = None
    if "_PANE" in me.attributes: pane = np.empty(len(vi) * 4, "f4"); me.attributes["_PANE"].data.foreach_get("color", pane); pane = pane.reshape(-1, 4).astype(float)
    out = {}
    for m, name in enumerate(x.name for x in me.materials):
        t = L[M == m]
        if not len(t): continue
        if name.startswith(GRAINED): f = np.unique(t.ravel()); uv[f] = np.stack([-uv[f, 1], uv[f, 0]], 1)
        a, b, c = P[t[:, 0]], P[t[:, 1]], P[t[:, 2]]; t = t[np.linalg.norm(np.cross(b - a, c - a), axis=1) > 1e-12]; f = t.ravel()
        cols = [np.round(P[f] * 1e5), np.round(N[f] * 500), np.round(uv[f] * 1e4), np.round(C[f] * 255)] + ([np.round(pane[f] * 1e3)] if pane is not None else [])
        _, first, inv = np.unique(np.concatenate(cols, 1), axis=0, return_index=True, return_inverse=True); order = np.argsort(first); rank = np.empty_like(order); rank[order] = np.arange(len(order)); s = f[first[order]]
        g = (P[s], N[s], uv[s], C[s], pane[s] if pane is not None and name.startswith("glass") else None, rank[inv.ravel()].reshape(-1, 3))
        if name in out: raise RuntimeError("duplicate material " + name)
        out[name] = g
    return out


def set_tint(o, rgb):
    """linear tint multiplier for a whole part (COLOR_0.rgb)"""
    a = o.data.attributes.new("tint", "FLOAT_COLOR", "CORNER"); a.data.foreach_set("color", np.tile([*rgb, 1.], len(o.data.loops)).astype("f4")); return o


def glass_pane(name, a, b, c, d, material="glass_door", kind=5, t=.0, rnd=.5):
    """one quad (a, b, c, d CCW from the front) with pane uv 0..1 and _PANE; t > 0 adds the rear face"""
    P = [np.array(q, float) for q in (a, b, c, d)]; w, h = np.linalg.norm(P[1] - P[0]), np.linalg.norm(P[3] - P[0]); V, F, W = list(P), [(0, 1, 2, 3)], [(0, 0), (1, 0), (1, 1), (0, 1)]
    if t: n = norm(np.cross(P[1] - P[0], P[3] - P[0])); V += [q - n * t for q in P]; F.append((5, 4, 7, 6)); W += [(1, 0), (0, 0), (0, 1), (1, 1)]
    o = mesh(name, V, F, material, np.array(W), 30); q = o.data.attributes.new("_PANE", "FLOAT_COLOR", "CORNER"); q.data.foreach_set("color", np.tile([w, h, rnd, kind], len(o.data.loops)).astype("f4")); return o


def even_attrs(objs):
    """joined meshes need the same optional attributes"""
    for name, val in (("tint", (1, 1, 1, 1)), ("_PANE", (0, 0, 0, 0))):
        if any(name in o.data.attributes for o in objs):
            for o in objs:
                if name not in o.data.attributes: a = o.data.attributes.new(name, "FLOAT_COLOR", "CORNER"); a.data.foreach_set("color", np.tile(val, len(o.data.loops)).astype("f4"))


def asset(id_, **meta):
    def deco(fn): ASSETS[id_] = (fn, meta); return fn
    return deco


MEMO = {}
def memo(key, fn):
    """simulate once, reuse for the other LODs (stored outside the scene collection)"""
    if key not in MEMO: MEMO[key] = fn()
    return MEMO[key]


def stash(o):
    """keep an object as a hidden source (not part of the LOD)"""
    for c in list(o.users_collection): c.objects.unlink(o)
    return o


def unstash(o, name=None):
    q = o.copy(); q.data = o.data.copy(); q.name = name or o.name; bpy.context.scene.collection.objects.link(q); return q


def build(id_, out_dir="assets/furniture", ao_rays=48, log=True):
    t0 = time.time(); reset(); MEMO.clear(); fn, meta = ASSETS[id_]; kit = Kit(); lods, box_, mats = [], None, set(); meta = dict(meta); ao_kw = meta.pop("ao", {})
    for L in (0, 1, 2):
        for o in list(bpy.context.scene.objects): bpy.data.objects.remove(o)
        objs = [o for o in fn(L) if o]
        for o in list(bpy.context.scene.objects):
            if o not in objs: bpy.context.scene.collection.objects.unlink(o)
        for o in objs: o.modifiers.clear()
        even_attrs(objs); o = join(objs, f"LOD{L}"); ao = bake_ao(o, rays=ao_rays if L == 0 else 24, inner=0. if L == 0 else .85, **ao_kw); A = arrays(o, ao); p = kit.part(f"LOD{L}"); n = 0
        for m, (P, N, uv, C, pane, idx) in sorted(A.items()): p.tris(m, P, uv, idx, N, C, pane); n += len(idx); mats.add(m)
        lods.append(n)
        if L == 0: V = verts(o); box_ = (V.min(0), V.max(0))
    out = ROOT / out_dir / f"{id_}.glb"; out.parent.mkdir(parents=True, exist_ok=True); kit.save(str(out), quiet=True); size = [round(float(x), 3) for x in box_[1] - box_[0]]
    unknown = sorted(m for m in mats if m not in MATS); slots = sorted({MATS[m]["slot"] for m in mats if m in MATS and MATS[m].get("slot")})
    rec = {"size": size, "lods": lods, "slots": slots, **meta, "materials": sorted(mats), "bbox": [[round(float(x), 3) for x in b] for b in box_]}
    if log: print(f"{id_:22s} tris {lods} size {size} z0 {box_[0][2]:.4f} centre {(box_[0] + box_[1])[0] / 2:+.3f} {(box_[0] + box_[1])[1] / 2:+.3f} slots {slots} {out.stat().st_size / 1024:.0f} kB {time.time() - t0:.1f}s" + (f"  UNKNOWN MATERIALS {unknown}" if unknown else ""), flush=True)
    if out_dir == "assets/furniture": record(id_, rec)
    return rec


def record(id_, rec):
    """merge one entry into data/furniture.d/furniture_meet.json (several builds may run at once)"""
    DATA.parent.mkdir(parents=True, exist_ok=True)
    with open(str(DATA) + ".lock", "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX); d = json.loads(DATA.read_text()) if DATA.exists() else {}; seed = json.loads((ROOT / "data/furniture_catalog.json").read_text()).get(id_, {})
        e = {"glb": f"assets/furniture/{id_}.glb", "group": seed.get("group", "meet"), "stretch": seed.get("stretch"), "mount": "floor", **rec}; d[id_] = e      # wall pieces: mount "wall", wall_y = y of the wall face
        DATA.write_text("{\n" + ",\n".join(f'{json.dumps(k)}: {json.dumps(v, ensure_ascii=False)}' for k, v in sorted(d.items())) + "\n}\n")
    os.path.exists(str(DATA) + ".lock") and os.remove(str(DATA) + ".lock")


def run(argv=None):
    """python3 furniture_meet_<x>.py [id ...]"""
    ids = [a for a in (argv or sys.argv[1:]) if not a.startswith("-")]
    for i in ids or [k for k, (fn, _) in ASSETS.items() if fn.__module__ == "__main__"]:
        if i in ASSETS: build(i)
        else: print("not in this script:", i, "| have", " ".join(ASSETS))
