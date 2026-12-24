"""Geometry helpers of the neighbourhood generator (build_mid*.py). Frame B, metres, z up; nothing here knows a house.

Geo      triangle buckets per material with vertex colours (linear tint, ambient occlusion)
Wall     a vertical face a -> b, the outside on the right: position (s along, z), holes, dirt towards the ground, streaks below the top
Roof     lower envelope of planes: gable, hip, mono pitch
save     GLB writer: welded corners, normals as bytes (KHR_mesh_quantization), no texture coordinates where the material has no texture
"""
import json, math, struct, sys
from pathlib import Path

import mapbox_earcut as earcut
import numpy as np
import shapely
from shapely.geometry import Polygon, box as sbox

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "pipeline/lib"), str(Path(__file__).resolve().parent)]
import ground_model as gm

# mean albedo of the mid_* materials before the tint (materials.d/site_mid.json); None = no texture, the tint is the colour
AVG = dict(mid_render=.851, mid_wall=1.0, mid_tile=.475, mid_sheet=.8616, mid_membrane=.787, mid_stone=.7833, mid_slabs=.778, mid_paint=1.0, mid_wood=.56, mid_bitumen=.695, mid_concrete=.8024)
NO_UV = {"mid_paint", "mid_wall", "mid_rail_dark", "mid_rail_green", "mid_rail_brown", "window_dark", "window_lit"}
LIT_BY_DAY = np.array([.075, .115, .25, 1])                               # window_lit glows on its own at dusk; its cream base colour is toned down to dark glass for the day


# ================================================================ colour
def lin(c):
    """'#rrggbb' -> linear rgb"""
    v = np.array([int(c[k:k + 2], 16) / 255 for k in (1, 3, 5)]); return np.where(v <= .04045, v / 12.92, ((v + .055) / 1.055) ** 2.4)


_tints = {}


def tint(c, mat):
    """albedo '#rrggbb' -> vertex colour that gives this mean albedo on the material"""
    k = (c, mat)
    if k not in _tints: _tints[k] = np.clip(lin(c) / AVG[mat], 0, 1)
    return _tints[k]


def rgba(rgb, ao=1.0): return np.array([*np.clip(rgb, 0, 1), ao])


def noise(x, y, seed=0, size=3.0):
    """smooth value noise -1..1"""
    x, y = np.asarray(x, float) / size, np.asarray(y, float) / size; i, j = np.floor(x).astype(np.int64), np.floor(y).astype(np.int64); f, g = x - i, y - j; f, g = f * f * (3 - 2 * f), g * g * (3 - 2 * g)
    def h(a, b): v = (a * 374761393 + b * 668265263 + seed * 1274126177) & 0xffffffff; v = ((v ^ (v >> 13)) * 1103515245) & 0xffffffff; return ((v ^ (v >> 16)) & 0xffff) / 32767.5 - 1
    return (h(i, j) * (1 - f) + h(i + 1, j) * f) * (1 - g) + (h(i, j + 1) * (1 - f) + h(i + 1, j + 1) * f) * g


# ================================================================ polygons
def polys(g):
    """all polygons with an area in a shapely geometry"""
    if g.is_empty: return []
    return [p for p in getattr(g, "geoms", [g]) if p.geom_type == "Polygon" and p.area > 1e-5] if g.geom_type != "Polygon" else [g] if g.area > 1e-5 else []


def ring(p, ccw=True):
    q = np.array(p.coords if hasattr(p, "coords") else p, float)[:, :2]
    if np.hypot(*(q[0] - q[-1])) < 1e-9: q = q[:-1]
    keep = [i for i in range(len(q)) if np.hypot(*(q[i] - q[i - 1])) > 1e-4]; q = q[keep]; a = np.sum(q[:, 0] * np.roll(q[:, 1], -1) - np.roll(q[:, 0], -1) * q[:, 1])
    return q if (a > 0) == ccw else q[::-1]


def tris(p):
    """shapely polygon -> corners Nx2, triangles Mx3 (CCW)"""
    r = [ring(p.exterior)] + [ring(h, False) for h in p.interiors]; v = np.concatenate(r); t = earcut.triangulate_float64(v, np.cumsum([len(q) for q in r]).astype(np.uint32)).reshape(-1, 3).astype(np.int64)
    a, b, c = v[t[:, 0]], v[t[:, 1]], v[t[:, 2]]; s = (b[:, 0] - a[:, 0]) * (c[:, 1] - a[:, 1]) - (b[:, 1] - a[:, 1]) * (c[:, 0] - a[:, 0]); t[s < 0] = t[s < 0][:, ::-1]; return v, t[np.abs(s) > 1e-7]


def grid(p, size, u=(1, 0)):
    """polygon -> pieces of a square grid aligned with u, for soft colour changes"""
    if size <= 0: return [p]
    c = p.centroid; a = math.degrees(math.atan2(u[1], u[0])); q = shapely.affinity.rotate(p, -a, origin=c); x0, y0, x1, y1 = q.bounds; nx, ny = max(1, round((x1 - x0) / size)), max(1, round((y1 - y0) / size)); out = []
    for i in range(nx):
        for j in range(ny): out += polys(q.intersection(sbox(x0 + (x1 - x0) * i / nx, y0 + (y1 - y0) * j / ny, x0 + (x1 - x0) * (i + 1) / nx, y0 + (y1 - y0) * (j + 1) / ny)))
    return [shapely.affinity.rotate(k, a, origin=c) for k in out]


def half(p, o, n, big=500):
    """part of the polygon on the side n of the line through o"""
    o, n = np.asarray(o, float), np.asarray(n, float); n = n / np.hypot(*n); t = np.array([-n[1], n[0]]); q = Polygon([o + t * big, o - t * big, o - t * big + n * big, o + t * big + n * big]); return p.intersection(q)


ZERO_UV = ((0, 0),) * 4


# ================================================================ triangle buckets
class Geo:
    def __init__(s): s.b, s.q = {}, {}

    def add(s, mat, P, N, UV, C, I):
        P = np.asarray(P, float).reshape(-1, 3); n = len(P); C = np.asarray(C, float) * LIT_BY_DAY if mat == "window_lit" else C; q = s.b.setdefault(mat, dict(p=[], n=[], u=[], c=[], i=[], k=0))
        q["p"].append(P); q["n"].append(np.broadcast_to(np.asarray(N, float), (n, 3))); q["u"].append(np.asarray(UV, float).reshape(-1, 2) if UV is not None else np.zeros((n, 2))); q["c"].append(np.broadcast_to(np.asarray(C, float), (n, 4)))
        q["i"].append(np.asarray(I, np.int64).reshape(-1, 3) + q["k"]); q["k"] += n

    def quad(s, mat, a, b, c, d, C, uv=None, off=(0, 0)):
        """corners CCW seen from the front"""
        ax, ay, az = map(float, a); bx, by, bz = map(float, b); cx, cy, cz = map(float, c); dx, dy, dz = map(float, d)
        px, py, pz, qx, qy, qz, rx, ry, rz = bx - ax, by - ay, bz - az, cx - ax, cy - ay, cz - az, dx - ax, dy - ay, dz - az
        nx, ny, nz = py * qz - pz * qy + qy * rz - qz * ry, pz * qx - px * qz + qz * rx - qx * rz, px * qy - py * qx + qx * ry - qy * rx; l = math.sqrt(nx * nx + ny * ny + nz * nz)
        if l < 1e-9: return
        if mat in NO_UV: uv = ZERO_UV
        elif uv is None: w, h = math.sqrt(px * px + py * py + pz * pz), math.sqrt(rx * rx + ry * ry + rz * rz); uv = ((off[0], off[1]), (off[0] + w, off[1]), (off[0] + w, off[1] + h), (off[0], off[1] + h))
        s.q.setdefault(mat, []).append(((ax, ay, az, bx, by, bz, cx, cy, cz, dx, dy, dz), (nx / l, ny / l, nz / l), uv, C))

    def flush(s):
        """single quads -> buckets"""
        for m, Q in s.q.items():
            if Q: n = len(Q); s.add(m, np.array([r[0] for r in Q]), np.repeat(np.array([r[1] for r in Q]), 4, 0), np.array([r[2] for r in Q], float), np.array([np.broadcast_to(np.asarray(r[3], float), (4, 4)) for r in Q]).reshape(-1, 4), (np.arange(n)[:, None] * 4 + [0, 1, 2, 0, 2, 3]).reshape(-1, 3))
        s.q = {}

    def face(s, mat, p, z, C, up=True, u=(1, 0), uvo=(0, 0)):
        """horizontal or sloping polygon: z = number or function(x, y); C = colour or function(xy) -> Nx4"""
        v, t = tris(p); x, y = v[:, 0], v[:, 1]; Z = z(x, y) if callable(z) else np.full(len(v), float(z)); P = np.c_[v, Z]; C = C(v) if callable(C) else C
        if not len(t): return
        n = np.cross(P[t[:, 1]] - P[t[:, 0]], P[t[:, 2]] - P[t[:, 0]]).sum(0); n = n / np.linalg.norm(n); u = np.asarray(u, float); w = np.array([-u[1], u[0]])
        g = np.array([-n[0], -n[1]]) / max(n[2], .05); up_v = g @ w; UV = np.c_[(v - uvo) @ u, ((v - uvo) @ w) * (math.sqrt(1 + up_v * up_v) if abs(up_v) > 1e-6 else 1)]
        s.add(mat, P, n if up else -n, UV, C, t if up else t[:, ::-1])

    def box(s, c, size, mat, C, rot=0.0, faces="xXyYZ"):
        """centre in plan, z from c[2] up; faces as in meshkit, bottom left out by default"""
        sx, sy, sz = size[0] / 2, size[1] / 2, size[2]; a, b = math.cos(math.radians(rot)), math.sin(math.radians(rot)); T = lambda x, y, z: (c[0] + x * a - y * b, c[1] + x * b + y * a, c[2] + z)
        Q = dict(X=[(sx, -sy, 0), (sx, sy, 0), (sx, sy, sz), (sx, -sy, sz)], x=[(-sx, sy, 0), (-sx, -sy, 0), (-sx, -sy, sz), (-sx, sy, sz)], Y=[(sx, sy, 0), (-sx, sy, 0), (-sx, sy, sz), (sx, sy, sz)], y=[(-sx, -sy, 0), (sx, -sy, 0), (sx, -sy, sz), (-sx, -sy, sz)],
                 Z=[(-sx, -sy, sz), (sx, -sy, sz), (sx, sy, sz), (-sx, sy, sz)], z=[(-sx, sy, 0), (sx, sy, 0), (sx, -sy, 0), (-sx, -sy, 0)])
        for f in faces: s.quad(mat, *[T(*q) for q in Q[f]], C[f] if isinstance(C, dict) else C)

    def bar(s, a, b, w, h, mat, C, sides=4):
        """bar between two points; sides 4 = tube, 3 = without the underside, 1 = only the face looking up or outwards"""
        a, b = np.asarray(a, float), np.asarray(b, float); d = b - a; l = math.sqrt(d @ d)
        if l < 1e-4: return
        d /= l; e = np.array([d[1], -d[0], 0.0]); e = np.array([1., 0, 0]) if e @ e < 1e-6 else e / math.sqrt(e @ e); u = np.array([e[1] * d[2] - e[2] * d[1], e[2] * d[0] - e[0] * d[2], e[0] * d[1] - e[1] * d[0]]); x, y = e * w / 2, u * h / 2
        R = [(x + y, -x + y), (-x + y, -x - y), (x - y, x + y), (-x - y, x - y)][:sides]
        for p, q in R: s.quad(mat, a + p, b + p, b + q, a + q, C)

    def plain(s, names=("mid_render", "mid_concrete")):
        """far houses: walls without a texture (no texture coordinates to store), same mean colour"""
        s.flush()
        for m in names:
            q = s.b.pop(m, None)
            if q and q["i"]: s.add("mid_wall", np.concatenate(q["p"]), np.concatenate(q["n"]), None, np.concatenate(q["c"]) * np.array([AVG[m]] * 3 + [1]), np.concatenate(q["i"]))

    def count(s): s.flush(); return sum(len(i) for q in s.b.values() for i in q["i"])


# ================================================================ walls
class Wall:
    """vertical face from a to b, outside on the right hand. top = [(s, z), …], ground = heights at gs"""

    def __init__(s, a, b, base, top, ground=None, seed=0):
        s.a, s.b = np.asarray(a[:2], float), np.asarray(b[:2], float); s.L = float(np.hypot(*(s.b - s.a))); s.d = (s.b - s.a) / s.L; s.n = np.array([s.d[1], -s.d[0]]); s.base = base; s.top = top; s.seed = seed; s.holes = []
        k = np.linspace(0, s.L, max(2, int(s.L / 2.5) + 1)); s.gs = k; q = s.a + s.d * k[:, None] + s.n * .25; s.g = np.asarray(gm.top_z(q[:, 0], q[:, 1])) if ground is None else np.full(len(k), float(ground))

    def p(s, t, off, z): q = s.a + s.d * t + s.n * off; return (q[0], q[1], z)
    def gz(s, t): return np.interp(t, s.gs, s.g)
    def tz(s, t): return np.interp(t, [q[0] for q in s.top], [q[1] for q in s.top])
    @property
    def rot(s): return math.degrees(math.atan2(s.n[1], s.n[0])) - 90
    @property
    def mid(s): return (s.a + s.b) / 2

    def quad(s, geo, mat, s0, s1, z0, z1, off, C):
        """rectangle parallel to the wall, off = distance in front of it"""
        geo.quad(mat, s.p(s0, off, z0), s.p(s1, off, z0), s.p(s1, off, z1), s.p(s0, off, z1), C, None if mat in NO_UV else [(s0, z0), (s1, z0), (s1, z1), (s0, z1)])

    def shelf(s, geo, mat, s0, s1, z0, z1, d, C, faces="ftblr"):
        """box in front of the wall: front, top, bottom, left, right"""
        q, P = geo.quad, s.p
        if "f" in faces: q(mat, P(s0, d, z0), P(s1, d, z0), P(s1, d, z1), P(s0, d, z1), C)
        if "t" in faces: q(mat, P(s0, d, z1), P(s1, d, z1), P(s1, 0, z1), P(s0, 0, z1), C)
        if "b" in faces: q(mat, P(s0, 0, z0), P(s1, 0, z0), P(s1, d, z0), P(s0, d, z0), C * np.array([1, 1, 1, .6]))
        if "l" in faces: q(mat, P(s0, 0, z0), P(s0, d, z0), P(s0, d, z1), P(s0, 0, z1), C)
        if "r" in faces: q(mat, P(s1, d, z0), P(s1, 0, z0), P(s1, 0, z1), P(s1, d, z1), C)

    def build(s, geo, mat, rgb, dirt=.3, streak=.25, step=0.9, foot=.55, eave=.55, eave_ao=.7, level=0, z0=None):
        """the face with its holes. dirt / streak = how much darker the foot and the top edge get; step = width of a streak; level 2 = few triangles"""
        base = s.base if z0 is None else z0; rng = np.random.default_rng(abs(hash((round(s.a[0], 1), round(s.a[1], 1), s.seed))) % 2 ** 32); T = np.array([1.0, .93, .82])
        n = max(1, int(s.L / (2.6 if level else 1.6))); fs = np.linspace(0, s.L, n + 1); fh = foot * (.5 + rng.random(n + 1)) * (1 if level < 2 else 1.2); fd = dirt * (.55 + .9 * rng.random(n + 1))
        m = max(1, int(s.L / (step if level == 0 else step * 2 if level == 1 else 4))); ts = np.unique(np.r_[np.linspace(0, s.L, m + 1), [q[0] for q in s.top]]); td = streak * rng.random(len(ts)) ** 1.6 * 1.6
        def col(v):
            t, z = v[:, 0], v[:, 1]; h = z - s.gz(t); fhh = np.interp(t, fs, fh); a = np.clip(h / fhh, 0, 1); k = np.clip((s.tz(t) - z) / eave, 0, 1); f = (1 - np.interp(t, fs, fd) * (1 - a))[:, None] * (1 - (1 - T) * (1 - a)[:, None] * min(1, dirt * 1.6)) * (1 - np.interp(t, ts, td) * (1 - k))[:, None]
            return np.c_[np.clip(rgb * f, 0, 1), (.62 + .38 * a) * (eave_ao + (1 - eave_ao) * k)]
        g = [(t, s.gz(t)) for t in fs]; up = [(t, s.gz(t) + h) for t, h in zip(fs, fh)]; lo = [(t, max(s.tz(t) - eave, base + .02)) for t in ts]; tp = [(t, s.tz(t)) for t in ts]; bt = [(0, base), (s.L, base)]
        if max(h for _, h in up) > min(h for _, h in lo) - .05: lines = [bt, tp]                                                      # low wall: one band
        elif level >= 2: lines = [bt, up, tp] if streak < .12 else [bt, up, lo, tp]
        else: lines = [bt, g, up, lo, tp] if min(h for _, h in g) > base + .04 else [bt, up, lo, tp]
        H = shapely.unary_union([h if isinstance(h, Polygon) else sbox(h[0], h[2], h[1], h[3]) for h in s.holes]) if s.holes else None
        N = (*s.n, 0)
        for q, r in zip(lines, lines[1:]):
            try: B = Polygon(q + r[::-1])
            except Exception: continue
            if not B.is_valid: B = B.buffer(0)
            if H is not None: B = B.difference(H)
            for p in polys(B):
                v, t = tris(p)
                if len(t): P = np.c_[s.a + s.d * v[:, :1], v[:, 1]]; geo.add(mat, P, N, v, col(v), t)


# ================================================================ roofs made of planes
class Roof:
    """z(x, y) = smallest of the planes; planes = [(origin xy, z there, uphill unit vector, slope)]"""

    def __init__(s, planes): s.pl = [(np.asarray(o, float)[:2], z, np.asarray(g, float) / np.hypot(*g), k) for o, z, g, k in planes]
    def one(s, i, x, y): o, z, g, k = s.pl[i]; return z + ((np.asarray(x) - o[0]) * g[0] + (np.asarray(y) - o[1]) * g[1]) * k
    def z(s, x, y): return np.min([s.one(i, x, y) for i in range(len(s.pl))], 0)

    def parts(s, p):
        """[(plane number, polygon)] of the roof over polygon p"""
        out = []
        for i in range(len(s.pl)):
            q = p
            for j in range(len(s.pl)):
                if j == i or q.is_empty: continue
                oi, zi, gi, ki = s.pl[i]; oj, zj, gj, kj = s.pl[j]; d = gj * kj - gi * ki; l = np.hypot(*d); c = (zi - oi @ gi * ki) - (zj - oj @ gj * kj)     # plane j above i  <=>  d.p >= c
                if l < 1e-9:
                    if c > 1e-9 or (abs(c) <= 1e-9 and j < i): q = Polygon()
                    continue
                q = half(q, d / l * (c / l), d / l)
            out += [(i, k) for k in polys(q)]
        return out

    def profile(s, a, b, drop=0.0):
        """[(s, z)] of the roof along a -> b, with the breaks where the plane changes"""
        a, b = np.asarray(a, float), np.asarray(b, float); L = np.hypot(*(b - a)); t = {0.0, 1.0}
        for i in range(len(s.pl)):
            for j in range(i):
                f = lambda p: s.one(i, *p) - s.one(j, *p); u, v = f(a), f(b)
                if u * v < 0: t.add(u / (u - v))
        t = sorted(t); q = [(k * L, float(s.z(*(a + (b - a) * k))) - drop) for k in t]
        return [r for i, r in enumerate(q) if i in (0, len(q) - 1) or abs(np.interp(r[0], [q[i - 1][0], q[i + 1][0]], [q[i - 1][1], q[i + 1][1]]) - r[1]) > .01]


# ================================================================ writer
def save(path, nodes):
    """nodes = [(name, extras, Geo)]"""
    buf, views, accs, meshes, out, mats = bytearray(), [], [], [], [], {}
    def acc(a, ct, ty, tgt, stride=None, mm=False, norm=False):
        while len(buf) % 4: buf.append(0)
        raw = a.tobytes(); v = dict(buffer=0, byteOffset=len(buf), byteLength=len(raw), target=tgt)
        if stride: v["byteStride"] = stride
        views.append(v); buf.extend(raw); q = dict(bufferView=len(views) - 1, componentType=ct, count=len(a), type=ty)
        if norm: q["normalized"] = True
        if mm: q["min"], q["max"] = a.min(0).tolist(), a.max(0).tolist()
        accs.append(q); return len(accs) - 1
    stat = {}
    for name, extras, g in nodes:
        pr = []; bare = extras.get("rt") == "proxy"
        g.flush()
        for m, q in g.b.items():
            if not q["i"]: continue
            p, n, u, c, i = np.concatenate(q["p"]), np.concatenate(q["n"]), np.concatenate(q["u"]), np.concatenate(q["c"]), np.concatenate(q["i"]).reshape(-1); uvs = m not in NO_UV and not bare
            r = np.zeros(len(p), dtype=[("p", "<f4", 3), ("n", "i1", 4), ("u", "<f4", 2), ("c", "u1", 4)]); r["p"] = np.round(np.stack([p[:, 0], p[:, 2], -p[:, 1]], 1), 4); nn = np.stack([n[:, 0], n[:, 2], -n[:, 1]], 1); r["n"][:, :3] = np.round(nn / np.maximum(np.linalg.norm(nn, axis=1, keepdims=True), 1e-9) * 127); r["u"] = np.round(u, 3) if uvs else 0; r["c"] = np.round(np.clip(c, 0, 1) * 255)
            _, first, inv = np.unique(np.frombuffer(r.tobytes(), dtype=np.dtype((np.void, r.dtype.itemsize))), return_index=True, return_inverse=True); order = np.argsort(first); rank = np.empty_like(order); rank[order] = np.arange(len(order)); r = r[first[order]]; i = rank[inv.reshape(-1)[i]].reshape(-1, 3); i = i[(i[:, 0] != i[:, 1]) & (i[:, 1] != i[:, 2]) & (i[:, 0] != i[:, 2])].reshape(-1)
            if not len(i): continue
            at = dict(POSITION=acc(np.ascontiguousarray(r["p"]), 5126, "VEC3", 34962, mm=True), NORMAL=acc(np.ascontiguousarray(r["n"]), 5120, "VEC3", 34962, stride=4, norm=True), COLOR_0=acc(np.ascontiguousarray(r["c"]), 5121, "VEC4", 34962, norm=True))
            if uvs: at["TEXCOORD_0"] = acc(np.ascontiguousarray(r["u"]), 5126, "VEC2", 34962)
            big = len(r) > 65535; pr.append(dict(attributes=at, indices=acc(i.astype("<u4" if big else "<u2"), 5125 if big else 5123, "SCALAR", 34963), material=mats.setdefault(m, len(mats)))); stat[m] = stat.get(m, 0) + len(i) // 3
        if pr: meshes.append(dict(name=name, primitives=pr)); out.append(dict(name=name, mesh=len(meshes) - 1, **({"extras": extras} if extras else {})))
    j = dict(asset=dict(version="2.0", generator="status build_mid"), extensionsUsed=["KHR_mesh_quantization"], extensionsRequired=["KHR_mesh_quantization"], scene=0, scenes=[dict(nodes=list(range(len(out))))], nodes=out, meshes=meshes, materials=[dict(name=m, pbrMetallicRoughness={}) for m in mats], accessors=accs, bufferViews=views, buffers=[dict(byteLength=len(buf))])
    js = json.dumps(j, separators=(",", ":")).encode(); js += b" " * (-len(js) % 4); buf += b"\0" * (-len(buf) % 4); Path(path).parent.mkdir(parents=True, exist_ok=True)
    with open(path, "wb") as f: f.write(struct.pack("<III", 0x46546C67, 2, 28 + len(js) + len(buf)) + struct.pack("<II", len(js), 0x4E4F534A) + js + struct.pack("<II", len(buf), 0x004E4942) + bytes(buf))
    return dict(nodes=len(out), tris=sum(stat.values()), mb=round((28 + len(js) + len(buf)) / 1e6, 2), mats=stat)
