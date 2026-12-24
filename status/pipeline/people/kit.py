"""Shared tools of the people pipeline: bindings of kit.c, a small mesh class with corner attributes, implicit shapes, GLB output, pictures.

All scripts here run with plain numpy / scipy / pillow (no Blender). Source data and results in between live in $PEOPLE_TMP (default: the team's scratch
folder), see fetch.py. Frame: metres, z up, a figure looks along +y (its right hand is at +x), feet at z = 0.
"""
import ctypes as C, hashlib, json, os, struct, subprocess, sys
from pathlib import Path
import numpy as np

HERE = Path(__file__).resolve().parent; ROOT = HERE.parents[1]
TMP = Path(os.environ.get("PEOPLE_TMP", "/tmp/claude-0/s/725425805060/scratchpad/people")); MH = TMP / "anny/anny/data/mpfb2"; PACK = TMP / "data"
F32, I32 = np.float32, np.int32


def _lib():
    src = (HERE / "kit.c").read_bytes(); so = TMP / "lib" / f"kit_{hashlib.sha1(src).hexdigest()[:12]}.so"
    if not so.exists():
        so.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(["gcc", "-O3", "-march=native", "-ffast-math", "-fopenmp", "-shared", "-fPIC", "-w", str(HERE / "kit.c"), "-o", str(so), "-lm"], check=True)
    lib = C.CDLL(str(so)); lib.bvh_new.restype = C.c_void_p; return lib


L = _lib()
fp = lambda a: a.ctypes.data_as(C.POINTER(C.c_float))
ip = lambda a: a.ctypes.data_as(C.POINTER(C.c_int))
up = lambda a: a.ctypes.data_as(C.POINTER(C.c_ubyte))
f32 = lambda a: np.ascontiguousarray(a, F32)
i32 = lambda a: np.ascontiguousarray(a, I32)


class Bvh:
    """rays, closest points and occlusion against a triangle mesh"""
    def __init__(s, p, f): s.p, s.f = f32(p), i32(f); s.h = C.c_void_p(L.bvh_new(fp(s.p), ip(s.f), len(s.f)))
    def __del__(s):
        try: L.bvh_free(s.h)
        except Exception: pass
    def closest(s, q, maxd=1.0):
        q = f32(q); n = len(q); t = np.empty(n, I32); b = np.empty((n, 2), F32); d = np.empty(n, F32); L.bvh_closest(s.h, fp(q), n, C.c_float(maxd), ip(t), fp(b), fp(d)); return t, b, d
    def rays(s, o, d, tmax=1e4):
        o, d = f32(o), f32(d); n = len(o); t = np.empty(n, I32); b = np.zeros((n, 2), F32); r = np.empty(n, F32); L.bvh_rays(s.h, fp(o), fp(d), n, C.c_float(tmax), ip(t), fp(b), fp(r)); return t, b, r
    def ao(s, p, n, rays=64, maxd=.6, ground=-1e9):
        p, n = f32(p), f32(n); a = np.empty(len(p), F32); L.bvh_ao(s.h, fp(p), fp(n), len(p), rays, C.c_float(maxd), C.c_float(ground), fp(a)); return a
    def at(s, t, b, attr):
        """attribute of the mesh points at hits (triangle, barycentric)"""
        f = s.f[t]; u, w = b[:, :1], b[:, 1:2]; return attr[f[:, 0]] * (1 - u - w) + attr[f[:, 1]] * u + attr[f[:, 2]] * w
    def signed(s, q, maxd=1.0):
        q = f32(q); t, b, d = s.closest(q, maxd); ok = t >= 0; out = np.full(len(q), maxd, F32); n = normals(s.p, s.f); c = s.at(t[ok], b[ok], s.p); m = s.at(t[ok], b[ok], n)
        out[ok] = np.where(((q[ok] - c) * m).sum(1) < 0, -d[ok], d[ok]); return out


def normals(p, f):
    c = np.cross(p[f[:, 1]] - p[f[:, 0]], p[f[:, 2]] - p[f[:, 0]]); n = np.zeros((len(p), 3))
    for k in range(3):
        for a in range(3): n[:, a] += np.bincount(f[:, k], c[:, a], len(p))
    return (n / np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-20)).astype(F32)


unit = lambda v: np.asarray(v, float) / np.maximum(np.linalg.norm(np.asarray(v, float), axis=-1, keepdims=True), 1e-12)


def smoothstep(a, b, x): t = np.clip((x - a) / (b - a), 0, 1); return t * t * (3 - 2 * t)


class Mesh:
    """points p, triangles f; per corner a wedge number w into uv (texture coordinates may differ at one point); per point n, c (rgb tint + occlusion); one material"""
    def __init__(s, p, f, uv=None, w=None, mat="people_far", c=None, n=None, name=""):
        s.p = np.asarray(p, F32).reshape(-1, 3); s.f = np.asarray(f, I32).reshape(-1, 3); s.uv = np.zeros((len(s.p), 2), F32) if uv is None else np.asarray(uv, F32); s.w = s.f.copy() if w is None else np.asarray(w, I32).reshape(-1, 3)
        s.mat = mat; s.c = np.ones((len(s.p), 4), F32) if c is None else np.asarray(c, F32); s.n = normals(s.p, s.f) if n is None else np.asarray(n, F32); s.name = name; s.keep = None; s.lock = None; s.part = None
    def _extra(s, m, pick=None):
        for k in ("keep", "lock", "part"): a = getattr(s, k); setattr(m, k, None if a is None else a.copy() if pick is None else a[pick])
        return m
    def copy(s): return s._extra(Mesh(s.p.copy(), s.f.copy(), s.uv.copy(), s.w.copy(), s.mat, s.c.copy(), s.n.copy(), s.name))
    @property
    def tris(s): return len(s.f)
    def renormal(s): s.n = normals(s.p, s.f); return s
    def tint(s, rgb): s.c[:, :3] *= np.asarray(rgb, F32); return s
    def move(s, R=None, t=(0, 0, 0)):
        if R is not None: s.p = (s.p @ np.asarray(R).T).astype(F32); s.n = (s.n @ np.asarray(R).T).astype(F32)
        s.p = (s.p + np.asarray(t, F32)).astype(F32); return s
    def faces(s, mask):
        """keep a part of the triangles, drop unused points"""
        f, w = s.f[mask], s.w[mask]; u, fi = np.unique(f, return_inverse=True); uw, wi = np.unique(w, return_inverse=True)
        return s._extra(Mesh(s.p[u], fi.reshape(-1, 3), s.uv[uw], wi.reshape(-1, 3), s.mat, s.c[u], s.n[u], s.name), u)
    def decimate(s, target, kn=2e-3, border=30.0):
        """fewer triangles; the points that remain keep their exact attributes. s.keep: weight per point, s.lock: 1 = never removed; s.part: which limb of a garment, only carried along"""
        if s.tris <= target: return s.copy()
        f, w = i32(s.f.copy()), i32(s.w.copy()); lock = np.zeros(len(s.p), np.uint8) if s.lock is None else np.ascontiguousarray(s.lock, np.uint8); keep = f32(np.ones(len(s.p)) if s.keep is None else s.keep); p, uv, n = f32(s.p), f32(s.uv), f32(s.n)
        m = L.decimate(fp(p), len(p), ip(f), ip(w), len(f), fp(uv), up(lock), fp(keep), fp(n), C.c_float(kn), C.c_float(border), int(target)); q = s.copy(); q.f, q.w = f[:m], w[:m]; return q.faces(np.ones(m, bool))


def merge(ms, mat=None):
    """meshes of one material -> one mesh"""
    o = np.cumsum([0] + [len(m.p) for m in ms]); ow = np.cumsum([0] + [len(m.uv) for m in ms])
    return Mesh(np.concatenate([m.p for m in ms]), np.concatenate([m.f + a for m, a in zip(ms, o)]), np.concatenate([m.uv for m in ms]), np.concatenate([m.w + a for m, a in zip(ms, ow)]), mat or ms[0].mat, np.concatenate([m.c for m in ms]), np.concatenate([m.n for m in ms]))


def weld(p, f, eps=1e-5):
    q = np.round(np.asarray(p) / eps).astype(np.int64); _, i, inv = np.unique(q, axis=0, return_index=True, return_inverse=True); f = inv.reshape(-1)[f]; ok = (f[:, 0] != f[:, 1]) & (f[:, 1] != f[:, 2]) & (f[:, 2] != f[:, 0]); return np.asarray(p)[i], f[ok]


def drape(x, tri, rest, body, btri, thick, pin, scale=1.0, mass=1.0, settle=50, sub=14, stretch=2e-8, bend=4e-6, damp=6.0, mu=.35, g=9.81, selfd=0.0, step=1 / 50):
    """cloth x on a body that moves: body (K, nb, 3) from the rest pose to the pose; returns the draped points"""
    n = len(x); x = f32(np.array(x)); full = lambda a: f32(np.array(np.broadcast_to(np.asarray(a, F32), (n,)))); body = f32(body); par = f32([settle, sub, stretch, bend, damp, mu, g, selfd, step, 0]); th = f32(np.array(np.broadcast_to(np.asarray(thick, F32), (body.shape[1],))))
    tri, rest, btri, sc, pi, ms = i32(tri), f32(rest), i32(btri), full(scale), full(pin), full(mass)
    key = hashlib.sha1((HERE / "kit.c").read_bytes())
    for a in (x, tri, rest, sc, body, btri, th, pi, ms, par): key.update(a.tobytes())
    keep = TMP / "cache/drape" / (key.hexdigest()[:20] + ".npy") # the same cloth on the same movement: only computed once
    if keep.exists(): return np.load(keep)
    bad = L.drape(fp(x), n, ip(tri), len(tri), fp(rest), fp(sc), fp(body), body.shape[1], body.shape[0], ip(btri), len(btri), fp(th), fp(pi), fp(ms), fp(par))
    if bad: print("drape: points reset", bad, file=sys.stderr)
    keep.parent.mkdir(parents=True, exist_ok=True); np.save(keep, x); return x


def trilinear(F, p):
    p = np.asarray(p); i = np.clip(np.floor(p).astype(int), 0, np.array(F.shape) - 2); t = np.clip(p - i, 0, 1); r = 0
    for a in (0, 1):
        for b in (0, 1):
            for c in (0, 1): r = r + F[i[:, 0] + a, i[:, 1] + b, i[:, 2] + c] * (t[:, 0] if a else 1 - t[:, 0]) * (t[:, 1] if b else 1 - t[:, 1]) * (t[:, 2] if c else 1 - t[:, 2])
    return r


def surface(field, lo, h, relax=2):
    """surface nets: zero level of a sampled field (negative inside) -> points, triangles (normals outwards), evenly spaced"""
    s = field < 0; nx, ny, nz = field.shape; idx = np.full((nx - 1, ny - 1, nz - 1), -1, np.int64); cor = [(a, b, d) for a in (0, 1) for b in (0, 1) for d in (0, 1)]
    k = sum(s[a:nx - 1 + a, b:ny - 1 + b, d:nz - 1 + d].astype(np.int8) for a, b, d in cor); mix = (k > 0) & (k < 8); I = np.argwhere(mix); idx[mix] = np.arange(len(I))
    acc = np.zeros((len(I), 3)); cnt = np.zeros(len(I)); val = np.stack([field[I[:, 0] + a, I[:, 1] + b, I[:, 2] + d] for a, b, d in cor], 1)
    for i, A in enumerate(cor):
        for j, B in enumerate(cor):
            if j <= i or sum(abs(x - y) for x, y in zip(A, B)) != 1: continue
            u, v = val[:, i], val[:, j]; m = (u < 0) != (v < 0); t = np.where(m, u / np.where(m, u - v, 1), 0); acc += m[:, None] * (np.array(A) + t[:, None] * (np.array(B) - np.array(A))); cnt += m
    p = I + acc / cnt[:, None]; q = []
    for ax in range(3):
        a, b = [(1, 2), (2, 0), (0, 1)][ax]; s0, s1 = [slice(None)] * 3, [slice(None)] * 3; s0[ax] = slice(0, -1); s1[ax] = slice(1, None); E = np.argwhere(s[tuple(s0)] != s[tuple(s1)])
        E = E[(E[:, a] > 0) & (E[:, b] > 0) & (E[:, a] < field.shape[a] - 1) & (E[:, b] < field.shape[b] - 1)]; ea, eb = np.zeros(3, int), np.zeros(3, int); ea[a] = 1; eb[b] = 1; g = lambda e: idx[e[:, 0], e[:, 1], e[:, 2]]
        Q = np.stack([g(E - ea - eb), g(E - eb), g(E), g(E - ea)], 1); inside = s[E[:, 0], E[:, 1], E[:, 2]]; q.append(np.where(inside[:, None], Q, Q[:, ::-1]))
    q = np.concatenate(q)
    for _ in range(relax): # even spacing: towards the mean of the neighbours, then back to the surface along the gradient
        acc = np.zeros_like(p); cnt = np.zeros(len(p))
        for i in range(4):
            a, b = q[:, i], q[:, (i + 1) % 4]
            for k in range(3): acc[:, k] += np.bincount(a, p[b, k], len(p)) + np.bincount(b, p[a, k], len(p))
            cnt += np.bincount(a, minlength=len(p)) + np.bincount(b, minlength=len(p))
        p = p * .3 + .7 * acc / np.maximum(cnt, 1)[:, None]
        for _ in range(2):
            v = trilinear(field, p); gr = np.stack([trilinear(field, p + e) - trilinear(field, p - e) for e in np.eye(3) * .5], 1); p = p - gr * np.clip(v / np.maximum((gr ** 2).sum(1), 1e-9), -.5, .5)[:, None]
    m = np.linalg.norm(p[q[:, 0]] - p[q[:, 2]], axis=1) <= np.linalg.norm(p[q[:, 1]] - p[q[:, 3]], axis=1) # shorter diagonal
    f = np.concatenate([q[m][:, [0, 1, 2]], q[m][:, [0, 2, 3]], q[~m][:, [0, 1, 3]], q[~m][:, [1, 2, 3]]]); return p * h + np.asarray(lo), f


# ================================================================ GLB
FLIP_V = {"people_skin", "people_hair", "people_acc"} # atlas pictures are stored bottom-up here: v points up in the picture, while all scripts count from the top


def write_glb(path, lods):
    """lods: lists of Mesh -> nodes LOD0, LOD1 … with one primitive per material (world of the viewer: x, z, -y)"""
    blob, views, acc, mats, meshes, nodes = bytearray(), [], [], [], [], []
    def put(a, target, typ, ct, mm=False, norm=False):
        while len(blob) % 4: blob.append(0)
        o = len(blob); b = np.ascontiguousarray(a).tobytes(); blob.extend(b); views.append({"buffer": 0, "byteOffset": o, "byteLength": len(b), "target": target}); d = {"bufferView": len(views) - 1, "componentType": ct, "count": len(a) if a.ndim > 1 else a.size, "type": typ}
        if norm: d["normalized"] = True
        if mm: d["min"] = [float(x) for x in a.min(0)]; d["max"] = [float(x) for x in a.max(0)]
        acc.append(d); return len(acc) - 1
    tw = lambda a: np.stack([a[:, 0], a[:, 2], -a[:, 1]], 1).astype(F32)
    for i, ms in enumerate(lods):
        by, prims = {}, []
        for m in ms:
            if m.tris: by.setdefault(m.mat, []).append(m)
        for name, group in by.items():
            m = merge(group); u, inv = np.unique(np.stack([m.f.reshape(-1), m.w.reshape(-1)], 1), axis=0, return_inverse=True); P, N, U, K = m.p[u[:, 0]], m.n[u[:, 0]], m.uv[u[:, 1]], m.c[u[:, 0]]
            if name not in mats: mats.append(name)
            U = np.stack([U[:, 0], 1 - U[:, 1]], 1).astype(F32) if name in FLIP_V else U.astype(F32)
            at = {"POSITION": put(tw(P), 34962, "VEC3", 5126, True), "NORMAL": put(unit(tw(N)).astype(F32), 34962, "VEC3", 5126), "TEXCOORD_0": put(U, 34962, "VEC2", 5126), "COLOR_0": put(np.round(np.clip(K, 0, 1) * 255).astype(np.uint8), 34962, "VEC4", 5121, norm=True)}
            idx = inv.reshape(-1).astype(np.uint16 if len(u) < 65535 else np.uint32); prims.append({"attributes": at, "indices": put(idx, 34963, "SCALAR", 5123 if idx.dtype == np.uint16 else 5125), "material": mats.index(name), "mode": 4})
        meshes.append({"name": f"LOD{i}", "primitives": prims}); nodes.append({"name": f"LOD{i}", "mesh": i})
    blob.extend(b"\0" * (-len(blob) % 4)); g = {"asset": {"version": "2.0", "generator": "status people pipeline"}, "scene": 0, "scenes": [{"nodes": list(range(len(nodes)))}], "nodes": nodes, "meshes": meshes, "materials": [{"name": n, "pbrMetallicRoughness": {"metallicFactor": 0}} for n in mats], "accessors": acc, "bufferViews": views, "buffers": [{"byteLength": len(blob)}]}
    j = json.dumps(g, separators=(",", ":")).encode(); j += b" " * (-len(j) % 4); path = Path(path); path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(struct.pack("<III", 0x46546C67, 2, 28 + len(j) + len(blob)) + struct.pack("<II", len(j), 0x4E4F534A) + j + struct.pack("<II", len(blob), 0x004E4942) + bytes(blob)); return path.stat().st_size


# ================================================================ pictures
SUN = dict(dir=(-.55, .55, .62), sun=(5.2, 4.75, 4.1), zen=(.62, .95, 1.55), hor=(1.35, 1.45, 1.55), gnd=(.52, .48, .43), ex=.42)


def picture(meshes, look, eye, height, W, H, mats, textures, spp=4, light=None, ground=0.0):
    """mats: id -> dict(rgb, rough, tile, nrm, alpha, spec, trans, sheen, set (name or None), atlas); height: metres of the picture plane at `look`; textures(name) -> (albedo, normal, arh) as uint8 arrays"""
    from PIL import Image
    ids = sorted({m.mat for m in meshes}); names = sorted({mats[i].get("set") for i in ids if mats[i].get("set")}); P, N, U, K, F, M, o = [], [], [], [], [], [], 0
    for m in meshes:
        i, w = m.f.reshape(-1), m.w.reshape(-1); P.append(m.p[i]); N.append(m.n[i]); U.append(m.uv[w]); K.append(m.c[i]); F.append(np.arange(len(i)).reshape(-1, 3) + o); o += len(i); M.append(np.full(len(m.f), ids.index(m.mat)))
    P, N, U, K, F, M = f32(np.concatenate(P)), f32(np.concatenate(N)), f32(np.concatenate(U)), f32(np.concatenate(K)), i32(np.concatenate(F)), i32(np.concatenate(M)); T = np.zeros((len(ids), 12), F32)
    for k, i in enumerate(ids):
        d = mats[i]; T[k, :10] = [*d["rgb"], d.get("rough", .8), d.get("tile", 1), d.get("nrm", 1), d.get("alpha", 0), d.get("spec", .5), d.get("trans", 0), d.get("sheen", 0)]; T[k, 10:].view(I32)[:] = [names.index(d["set"]) if d.get("set") else -1, 1 if d.get("atlas") else 0]
    ptr = (C.POINTER(C.c_ubyte) * (3 * max(1, len(names))))(); sz = i32([1] * max(1, len(names))); hold = []
    for k, n in enumerate(names):
        t = textures(n); sz[k] = t[0].shape[0]
        for j, a in enumerate(t): a = np.ascontiguousarray(a, np.uint8); hold.append(a); ptr[k * 3 + j] = up(a)
    eye, look = np.asarray(eye, float), np.asarray(look, float); D = unit(look - eye); R = unit(np.cross(D, (0, 0, 1))); Up = np.cross(R, D); l = {**SUN, **(light or {})}; cam = f32([*eye, *R, *Up, *D, height / 2 / np.linalg.norm(look - eye)])
    li = f32([*l["dir"], *l["sun"], *l["zen"], *l["hor"], *l["gnd"], l["ex"]]); out = np.zeros((H, W, 3), np.uint8)
    L.picture(fp(P), fp(N), fp(U), fp(K), len(P), ip(F), len(F), ip(M), fp(f32(T)), len(ids), ptr, ip(sz), len(names), fp(cam), fp(li), W, H, spp, C.c_float(ground), up(out)); return Image.fromarray(out)
