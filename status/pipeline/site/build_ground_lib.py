"""Helpers of the ground mesh builder (build_ground.py): noise, distances, triangulation, geometry buckets, compact GLB writer.  Frame B, metres.
numpy, scipy, shapely and pythoncdt (constrained Delaunay triangulation, MPL-2.0, `pip install pythoncdt`)."""
import json, math, struct
from collections import defaultdict
from pathlib import Path

import numpy as np
from scipy.spatial import cKDTree


# ------------------------------------------------------------------------------------------------ noise
def _hash(i, j, s):
    n = (i.astype(np.int64) * 374761393 + j.astype(np.int64) * 668265263 + int(s) * 1274126177) & 0xFFFFFFFF
    n = ((n ^ (n >> 13)) * 1274126177) & 0xFFFFFFFF
    return (n ^ (n >> 16)) & 0xFFFFFFFF


def rnd(i, j=0, s=0):
    """hash of integers -> 0..1"""
    i, j = np.broadcast_arrays(np.asarray(i), np.asarray(j)); return _hash(i, j, s) / 4294967296.0


def noise(x, y, f=1.0, s=0):
    """gradient noise, about -1..1; f = cycles per metre"""
    x, y = np.asarray(x, float) * f, np.asarray(y, float) * f; i, j = np.floor(x).astype(np.int64), np.floor(y).astype(np.int64); u, v = x - i, y - j
    def g(a, b):
        t = _hash(i + a, j + b, s) * (2 * math.pi / 4294967296.0); return np.cos(t) * (u - a) + np.sin(t) * (v - b)
    p, q = u * u * u * (u * (u * 6 - 15) + 10), v * v * v * (v * (v * 6 - 15) + 10)
    a = g(0, 0) * (1 - p) + g(1, 0) * p; b = g(0, 1) * (1 - p) + g(1, 1) * p
    return (a * (1 - q) + b * q) * 1.55


def fbm(x, y, f=1.0, o=4, s=0, gain=.5):
    a, t, n = 1.0, 0.0, 0.0
    for k in range(o): t = t + a * noise(x, y, f, s + 17 * k); n += a; a *= gain; f *= 2.03
    return t / n * 1.25


def smooth(a, b, v): t = np.clip((np.asarray(v, float) - a) / (b - a), 0, 1); return t * t * (3 - 2 * t)
def mix(a, b, t): return a + (b - a) * t


# ------------------------------------------------------------------------------------------------ polylines
def cum(P): P = np.asarray(P, float); return np.r_[0, np.cumsum(np.hypot(*np.diff(P[:, :2], axis=0).T))]


def resample(P, step, keep=False):
    """points every ~step along a polyline; keep = original corners stay"""
    P = np.asarray(P, float); s = cum(P); L = s[-1]
    if keep:
        t = [0.0]
        for a, b in zip(s, s[1:]):
            if b - a < 1e-9: continue
            n = max(1, int(math.ceil((b - a) / step - 1e-6))); t += [a + (b - a) * k / n for k in range(1, n + 1)]
        t = np.array(t)
    else: t = np.linspace(0, L, max(1, int(round(L / step))) + 1)
    return np.stack([np.interp(t, s, P[:, k]) for k in range(P.shape[1])], 1)


def along(P, t):
    P = np.asarray(P, float); s = cum(P); return np.stack([np.interp(t, s, P[:, k]) for k in range(P.shape[1])], -1)


def normals2(P, closed=False):
    """mitred left normals of a polyline (length > 1 at corners, at most 2) and unit tangents"""
    P = np.asarray(P, float)[:, :2]; Q = np.vstack([P[-1:], P, P[:1]]) if closed else np.vstack([2 * P[:1] - P[1:2], P, 2 * P[-1:] - P[-2:-1]])
    t = np.diff(Q, axis=0); t /= np.maximum(np.hypot(*t.T)[:, None], 1e-12); n = np.c_[-t[:, 1], t[:, 0]]; m = n[:-1] + n[1:]; m /= np.maximum((m ** 2).sum(1, keepdims=True) / 2, .5)
    e = t[:-1] + t[1:]; e /= np.maximum(np.hypot(*e.T)[:, None], 1e-12); return m, e


class Near:
    """distance to a set of polylines through a k-d tree of dense samples; every line may carry values"""
    def __init__(s, lines, step=.05, values=None):
        P, V = [], []
        for k, L in enumerate(lines):
            q = resample(np.asarray(L, float)[:, :2], step); P.append(q); V.append(np.full(len(q), k if values is None else values[k], float))
        s.P = np.concatenate(P) if P else np.zeros((1, 2)) + 1e9; s.v = np.concatenate(V) if P else np.zeros(1); s.t = cKDTree(s.P)

    def __call__(s, x, y, far=50.0, value=False):
        d, i = s.t.query(np.c_[np.ravel(x), np.ravel(y)], distance_upper_bound=far); m = np.isinf(d); d[m] = far
        if not value: return d.reshape(np.shape(x))
        i[m] = 0; return d.reshape(np.shape(x)), np.where(m, np.nan, s.v[i]).reshape(np.shape(x))


# ------------------------------------------------------------------------------------------------ triangulation
def triangulate(V, E):
    """constrained Delaunay triangulation: points Nx2, edges Mx2 -> (points, triangles CCW)"""
    import pythoncdt as C
    t = C.Triangulation(C.VertexInsertionOrder.AUTO, C.IntersectingConstraintEdges.TRY_RESOLVE, 0.0)
    t.insert_vertices(np.ascontiguousarray(V, np.float64))
    if len(E): t.insert_edges(np.ascontiguousarray(E, np.uint32))
    t.erase_super_triangle(); W = np.array(t.vertices_array()); W = np.stack([W["x"], W["y"]], 1) if W.dtype.names else W.astype(float).reshape(-1, 2); T = np.array(t.triangles_array()); T = (T["vertices"] if T.dtype.names else T).astype(np.int64).reshape(-1, 3)
    a, b, c = W[T[:, 0]], W[T[:, 1]], W[T[:, 2]]; A = (b[:, 0] - a[:, 0]) * (c[:, 1] - a[:, 1]) - (b[:, 1] - a[:, 1]) * (c[:, 0] - a[:, 0]); T[A < 0] = T[A < 0][:, ::-1]
    return W, T[np.abs(A) > 1e-9]


def weld(V, tol=1e-4):
    """-> unique points, index of every input point"""
    k = np.round(np.asarray(V, float) / tol).astype(np.int64); _, i, j = np.unique(k, axis=0, return_index=True, return_inverse=True); return np.asarray(V, float)[i], j.ravel()


def poly_mesh(ring, holes=(), inner=None, step=None):
    """triangulate a polygon with extra inner points"""
    P, E, n = [], [], 0
    for r in [ring, *holes]:
        r = np.asarray(r, float)
        if step: r = resample(np.vstack([r, r[:1]]), step, True)[:-1]
        P.append(r); E.append(np.c_[np.arange(len(r)), np.roll(np.arange(len(r)), -1)] + n); n += len(r)
    if inner is not None and len(inner): P.append(np.asarray(inner, float))
    V, j = weld(np.concatenate(P)); E = j[np.concatenate(E)]; E = E[E[:, 0] != E[:, 1]]; V, T = triangulate(V, E)
    from shapely import contains_xy, prepare
    from shapely.geometry import Polygon
    g = Polygon(ring, holes); g = g if g.is_valid else g.buffer(0); prepare(g); c = V[T].mean(1); return V, T[contains_xy(g, c[:, 0], c[:, 1])]


# ------------------------------------------------------------------------------------------------ geometry buckets
def unit(v): return v / np.maximum(np.linalg.norm(v, axis=-1, keepdims=True), 1e-12)


def vertex_normals(P, T, crease=None):
    """area weighted normals of an indexed mesh"""
    f = np.cross(P[T[:, 1]] - P[T[:, 0]], P[T[:, 2]] - P[T[:, 0]]); n = np.zeros_like(P)
    for k in range(3): np.add.at(n, T[:, k], f)
    return unit(n)


def cache_order(T, nv, k=24):
    """order of the triangles that reuses the vertices the graphics card has just worked out (tipsify, Sander et al. 2007): .65 instead of 2.1 runs of the vertex shader per triangle"""
    o = (np.argsort(T.ravel(), kind="stable") // 3).tolist(); n = np.bincount(T.ravel(), minlength=nv); off = np.r_[0, np.cumsum(n)].tolist(); live, tri, stamp, done, out, dead = n.tolist(), T.tolist(), [0] * nv, bytearray(len(T)), [], []; f, now, cur = 0, k + 1, 0
    while f >= 0:
        ring = []
        for t in o[off[f]:off[f + 1]]:
            if done[t]: continue
            for v in tri[t]:
                dead.append(v); ring.append(v); live[v] -= 1
                if now - stamp[v] > k: stamp[v] = now; now += 1
            done[t] = 1; out.append(t)
        f, best = -1, -1
        for v in ring:
            if live[v] > 0:
                p = now - stamp[v]; p = p if p + 2 * live[v] <= k else 0
                if p > best: best, f = p, v
        while f < 0 and dead:
            v = dead.pop(); f = v if live[v] > 0 else -1
        if f < 0:
            while cur < nv and live[cur] <= 0: cur += 1
            f = cur if cur < nv else -1
    return np.array(out, int)


class Bucket:
    """triangles of one material: positions, normals, uv (metres), colour (tint rgb linear, ao)"""
    def __init__(s): s.p, s.n, s.uv, s.c, s.i, s.k = [], [], [], [], [], 0

    def add(s, p, t, n, uv, c):
        p = np.asarray(p, float).reshape(-1, 3); c = np.broadcast_to(np.asarray(c, float), (len(p), 4)); n = np.broadcast_to(np.asarray(n, float), p.shape)
        s.p.append(p); s.n.append(n); s.uv.append(np.asarray(uv, float).reshape(-1, 2)); s.c.append(c); s.i.append(np.asarray(t, np.int64).reshape(-1, 3) + s.k); s.k += len(p)

    def quads(s, Q, uv, c, n=None):
        """Q (m,4,3) CCW seen from the front, uv (m,4,2), c broadcastable to (m,4,4), n (m,4,3) or flat"""
        Q = np.asarray(Q, float); m = len(Q)
        if not m: return
        if n is None: n = np.repeat(unit(np.cross(Q[:, 2] - Q[:, 0], Q[:, 3] - Q[:, 1]))[:, None], 4, 1)
        i = np.arange(m)[:, None] * 4; s.add(Q.reshape(-1, 3), np.concatenate([i + [0, 1, 2], i + [0, 2, 3]]), np.broadcast_to(n, Q.shape).reshape(-1, 3), np.broadcast_to(uv, (m, 4, 2)).reshape(-1, 2), np.broadcast_to(c, (m, 4, 4)).reshape(-1, 4))

    def merged(s): return [np.concatenate(v) for v in (s.p, s.n, s.uv, s.c, s.i)]


class Scene:
    def __init__(s): s.nodes, s.extras = defaultdict(lambda: defaultdict(Bucket)), {}

    def __call__(s, node, mat, **extras):
        if extras: s.extras[node] = extras
        return s.nodes[node][mat]

    def tris(s): return sum(len(i) for m in s.nodes.values() for b in m.values() for i in b.i)

    def pieces(s, grid=None, whole=()):
        """[(node, [(material, p, n, uv, colour, triangles)])] in glTF axes (Y up), equal vertices merged.  grid = (x0, y0, size, nx, ny, (cx, cy)): every node that is
        not in `whole` is cut into tiles `<node>@ix_iy`, those near (cx, cy) first.  Triangles stay whole, so both sides of a seam have the same vertices"""
        out = defaultdict(list)
        for name, M in s.nodes.items():
            for mat, b in M.items():
                if not b.i: continue
                p, n, uv, c, t = b.merged(); p = np.stack([p[:, 0], p[:, 2], -p[:, 1]], 1).astype("<f4"); n = np.stack([n[:, 0], n[:, 2], -n[:, 1]], 1); n = np.round(unit(n) * 127).astype("i1")
                c = np.round(np.clip(c, 0, 1) * 255).astype("u1"); uv = np.round(uv, 4).astype("<f4")
                rec = np.concatenate([np.round(p * 1e4).astype("<i4").view("u1").reshape(len(p), -1), n.view("u1"), uv.view("u1").reshape(len(p), -1), c], 1); rec = np.ascontiguousarray(rec).view(f"V{rec.shape[1]}").ravel()
                _, i, j = np.unique(rec, return_index=True, return_inverse=True); t = i[j.ravel()][t]; t = t[(t[:, 0] != t[:, 1]) & (t[:, 1] != t[:, 2]) & (t[:, 0] != t[:, 2])]; q = p[t].astype(float); t = t[np.linalg.norm(np.cross(q[:, 1] - q[:, 0], q[:, 2] - q[:, 0]), axis=1) > 2e-7]; k = np.zeros(len(t), int)
                if grid and name not in whole: x0, y0, q, nx, ny, _ = grid; m = p[t].mean(1); k = np.clip((m[:, 0] - x0) // q, 0, nx - 1).astype(int) * 100 + np.clip((-m[:, 2] - y0) // q, 0, ny - 1).astype(int)
                for v in np.unique(k):
                    u, w = np.unique(t[k == v], return_inverse=True); w = w.reshape(-1, 3); w = w[cache_order(w, len(u))]; _, f, w = np.unique(w.ravel(), return_index=True, return_inverse=True); o = np.argsort(f); r = np.empty_like(o); r[o] = np.arange(len(o)); i = u[o]      # vertices in the order of their first use
                    out[f"{name}@{v // 100}_{v % 100}" if grid and name not in whole else name].append((mat, p[i], n[i], uv[i], c[i], r[w].reshape(-1, 3)))
        def far(name):
            if "@" not in name: return 0.0
            i, j = map(int, name.split("@")[1].split("_")); return math.hypot(grid[0] + (i + .5) * grid[2] - grid[5][0], grid[1] + (j + .5) * grid[2] - grid[5][1])
        return sorted(out.items(), key=lambda q: far(q[0])) if grid else list(out.items())

    def save(s, path, grid=None, whole=()):
        """glTF 2.0 binary; normals i8 (KHR_mesh_quantization), colours u8, everything else float -> [(node, triangles, vertices, materials)], MB"""
        buf, views, accs, meshes, nodes, mats, rep = bytearray(), [], [], [], [], {}, []

        def acc(a, ctype, atype, target, mm=False, norm=False, stride=None):
            while len(buf) % 4: buf.append(0)
            v = {"buffer": 0, "byteOffset": len(buf), "byteLength": a.nbytes, "target": target}
            if stride: v["byteStride"] = stride
            views.append(v); buf.extend(a.tobytes()); d = {"bufferView": len(views) - 1, "componentType": ctype, "count": len(a), "type": atype}
            if norm: d["normalized"] = True
            if mm: d["min"], d["max"] = ([float(str(v)) for v in f(0)] for f in (a.min, a.max))
            accs.append(d); return len(accs) - 1

        for name, P in s.pieces(grid, whole):
            prims, nt, nv = [], 0, 0
            for mat, p, n, uv, c, t in P:
                at = {"POSITION": acc(p, 5126, "VEC3", 34962, True), "NORMAL": acc(np.ascontiguousarray(np.c_[n, np.zeros(len(n), "i1")]), 5120, "VEC3", 34962, norm=True, stride=4), "TEXCOORD_0": acc(uv, 5126, "VEC2", 34962), "COLOR_0": acc(c, 5121, "VEC4", 34962, norm=True)}
                big = len(p) > 65535; prims.append({"attributes": at, "indices": acc(t.reshape(-1).astype("<u4" if big else "<u2"), 5125 if big else 5123, "SCALAR", 34963), "material": mats.setdefault(mat, len(mats))}); nt += len(t); nv += len(p)
            meshes.append({"name": name, "primitives": prims}); d = {"name": name, "mesh": len(meshes) - 1}; e = s.extras.get(name.split("@")[0])
            if e: d["extras"] = e
            nodes.append(d); rep.append((name, nt, nv, len(prims)))
        g = {"asset": {"version": "2.0", "generator": "status build_ground"}, "extensionsUsed": ["KHR_mesh_quantization"], "extensionsRequired": ["KHR_mesh_quantization"], "scene": 0, "scenes": [{"nodes": list(range(len(nodes)))}], "nodes": nodes, "meshes": meshes,
             "materials": [{"name": m, "pbrMetallicRoughness": {}} for m in mats], "accessors": accs, "bufferViews": views, "buffers": [{"byteLength": len(buf)}]}
        js = json.dumps(g, separators=(",", ":")).encode(); js += b" " * (-len(js) % 4); buf += b"\0" * (-len(buf) % 4); path = Path(path); part = path.with_name(f".{path.name}.new")
        with open(part, "wb") as f: f.write(struct.pack("<III", 0x46546C67, 2, 28 + len(js) + len(buf)) + struct.pack("<II", len(js), 0x4E4F534A) + js + struct.pack("<II", len(buf), 0x004E4942) + bytes(buf))
        part.replace(path); return rep, (28 + len(js) + len(buf)) / 1e6
