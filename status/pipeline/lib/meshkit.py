"""Small numpy mesh builder + GLB writer for architecture and site geometry (CONTRACT.md section 4).

    k = Kit()
    p = k.part("L05/walls")
    p.prism(poly, z0, z1, side="plaster_white", top="plaster_white")
    p.wall((0,0),(5,0), t=.1, z0=0, z1=2.95, mat="plaster_white", openings=[(s0,s1,sill,head)])
    k.save("out.glb")

Input is the B frame (z up); the writer converts to glTF Y-up. UV0 is in metres.
"""
import json, math, struct
from collections import defaultdict
import numpy as np
import mapbox_earcut as earcut


def _norm(v):
    n = np.linalg.norm(v, axis=-1, keepdims=True)
    return v / np.where(n < 1e-12, 1, n)


def signed_area(p):
    p = np.asarray(p, float)
    x, y = p[:, 0], p[:, 1]
    return 0.5 * float(np.sum(x * np.roll(y, -1) - np.roll(x, -1) * y))


def ccw(p):
    p = [tuple(q[:2]) for q in p]
    if len(p) > 1 and np.hypot(p[0][0] - p[-1][0], p[0][1] - p[-1][1]) < 1e-9:
        p = p[:-1]
    return p if signed_area(p) > 0 else p[::-1]


def triangulate(outer, holes=()):
    """-> (verts Nx2, tris Mx3 CCW)"""
    rings = [np.asarray(ccw(outer), float)] + [np.asarray(ccw(h)[::-1], float) for h in holes]
    v = np.concatenate(rings)
    ends = np.cumsum([len(r) for r in rings]).astype(np.uint32)
    t = earcut.triangulate_float64(v, ends).reshape(-1, 3).astype(np.int64)
    if len(t):
        a, b, c = v[t[:, 0]], v[t[:, 1]], v[t[:, 2]]
        s = (b[:, 0] - a[:, 0]) * (c[:, 1] - a[:, 1]) - (b[:, 1] - a[:, 1]) * (c[:, 0] - a[:, 0])
        t[s < 0] = t[s < 0][:, ::-1]
    return v, t


class Part:
    """Geometry buckets keyed by material id. Coordinates in B (z up)."""

    def __init__(self, name, extras=None):
        self.name, self.extras = name, dict(extras or {})
        self.b = defaultdict(lambda: dict(p=[], n=[], uv=[], c=[], o=[], pane=[], i=[], k=0))
        self.office = 0
        self.color = None  # (r,g,b,ao) applied to new geometry

    # ---- low level -------------------------------------------------------
    def tris(self, mat, p, uv, idx=None, n=None, color=None, pane=None):
        """p Nx3, uv Nx2, idx Mx3 (default: consecutive), n Nx3 (default: flat face normals, un-indexed)"""
        p, uv = np.asarray(p, float).reshape(-1, 3), np.asarray(uv, float).reshape(-1, 2)
        idx = np.arange(len(p)).reshape(-1, 3) if idx is None else np.asarray(idx, np.int64).reshape(-1, 3)
        if n is None:
            f = idx.reshape(-1)
            p, uv = p[f], uv[f]
            fn = _norm(np.cross(p[1::3] - p[0::3], p[2::3] - p[0::3]))
            n = np.repeat(fn, 3, axis=0)
            if color is not None and np.ndim(color) == 2:
                color = np.asarray(color)[f]
            idx = np.arange(len(p)).reshape(-1, 3)
        b = self.b[mat]
        b["p"].append(p); b["n"].append(np.asarray(n, float).reshape(-1, 3)); b["uv"].append(uv)
        c = color if color is not None else self.color
        c = np.broadcast_to(np.asarray((1, 1, 1, 1) if c is None else c, float), (len(p), 4))
        b["c"].append(c); b["o"].append(np.full(len(p), float(self.office)))
        b["pane"].append(np.broadcast_to(np.asarray((0, 0, 0, 0) if pane is None else pane, float), (len(p), 4)))
        b["i"].append(idx + b["k"]); b["k"] += len(p)

    def quad(self, mat, a, b, c, d, uv=None, pane=None, color=None):
        """a,b,c,d CCW seen from the front"""
        P = np.array([a, b, c, d], float)
        if uv is None:
            w, h = np.linalg.norm(P[1] - P[0]), np.linalg.norm(P[3] - P[0])
            uv = [(0, 0), (w, 0), (w, h), (0, h)]
        n = _norm(np.cross(P[1] - P[0], P[2] - P[0]) if np.linalg.norm(np.cross(P[1] - P[0], P[2] - P[0])) > 1e-12 else np.cross(P[2] - P[0], P[3] - P[0]))
        self.tris(mat, P, uv, [[0, 1, 2], [0, 2, 3]], np.tile(n, (4, 1)), color, pane)

    # ---- plan-based solids ----------------------------------------------
    def flat(self, mat, outer, holes=(), z=0.0, up=True, uv_rot=0.0, uv_org=(0, 0), color=None):
        v, t = triangulate(outer, holes)
        c, s = math.cos(uv_rot), math.sin(uv_rot)
        d = v - np.asarray(uv_org, float)
        uv = np.stack([d[:, 0] * c + d[:, 1] * s, -d[:, 0] * s + d[:, 1] * c], 1)
        self.tris(mat, np.c_[v, np.full(len(v), z)], uv, t if up else t[:, ::-1], np.tile((0, 0, 1.0 if up else -1.0), (len(v), 1)), color)

    def sides(self, mat, ring, z0, z1, closed=True, u0=0.0, smooth_deg=0.0, color=None):
        """vertical faces along a ring; outside is to the right of the walking direction (CCW ring -> outward)"""
        r = np.asarray([q[:2] for q in ring], float)
        n = len(r); u = u0
        segs = range(n if closed else n - 1)
        if smooth_deg > 0:
            d = np.array([_norm(r[(i + 1) % n] - r[i]) for i in segs]); fn = np.stack([d[:, 1], -d[:, 0]], 1)
            cs = math.cos(math.radians(smooth_deg))
        for j, i in enumerate(segs):
            a, b = r[i], r[(i + 1) % n]
            L = float(np.linalg.norm(b - a))
            if L < 1e-6: continue
            P = [(*a, z0), (*b, z0), (*b, z1), (*a, z1)]
            uv = [(u, z0), (u + L, z0), (u + L, z1), (u, z1)]
            if smooth_deg > 0:
                f = fn[j]; pj, nj = (j - 1) % len(fn), (j + 1) % len(fn)
                na = _norm(f + fn[pj]) if (closed or j > 0) and f @ fn[pj] > cs else f
                nb = _norm(f + fn[nj]) if (closed or j < len(fn) - 1) and f @ fn[nj] > cs else f
                N = [(*na, 0), (*nb, 0), (*nb, 0), (*na, 0)]
            else:
                f = ((b - a) / L); N = [(f[1], -f[0], 0)] * 4
            self.tris(mat, P, uv, [[0, 1, 2], [0, 2, 3]], N, color)
            u += L

    def prism(self, outer, z0, z1, side, top=None, bottom=None, holes=(), smooth_deg=0.0, chamfer=0.0):
        """extruded polygon; chamfer = small 45 deg bevel around the top edge (metres)"""
        o = ccw(outer); hs = [ccw(h)[::-1] for h in holes]
        zt = z1 - chamfer
        self.sides(side, o, z0, zt, smooth_deg=smooth_deg)
        for h in hs: self.sides(side, h, z0, z1, smooth_deg=smooth_deg)
        oi = o
        if chamfer > 0:
            from shapely.geometry import Polygon
            q = Polygon(o).buffer(-chamfer, join_style=2)
            r = [] if q.is_empty else ccw(list(q.exterior.coords))
            if len(r) == len(o):
                k = int(np.argmin([np.hypot(x - o[0][0], y - o[0][1]) for x, y in r])); r = r[k:] + r[:k]
                for i in range(len(o)):
                    j = (i + 1) % len(o)
                    self.quad(top or side, (*o[i], zt), (*o[j], zt), (*r[j], z1), (*r[i], z1))
                oi = r
            else:
                self.sides(side, o, zt, z1)
        if top: self.flat(top, oi, holes, z1, True)
        if bottom: self.flat(bottom, o, holes, z0, False)

    def wall(self, a, b, t, z0, z1, mat, mat_b=None, openings=(), reveal=None, cap="top", ends=True):
        """straight wall, centre line a->b. openings = (s0, s1, sill_z, head_z) along the centre line, z absolute.
        `mat` faces left of a->b, `mat_b` right; reveal = material of jambs/head/sill"""
        a, b = np.asarray(a[:2], float), np.asarray(b[:2], float)
        L = float(np.linalg.norm(b - a))
        if L < 1e-6: return
        d = (b - a) / L; nl = np.array([-d[1], d[0]]); mat_b = mat_b or mat; reveal = reveal or mat
        ops = sorted((max(0, s0), min(L, s1), max(z0, lo), min(z1, hi)) for s0, s1, lo, hi in openings if s1 > 0 and s0 < L)
        P = lambda s, off, z: (*(a + d * s + nl * off), z)
        ss = sorted({0.0, L, *[q for o in ops for q in o[:2]]})
        h = t / 2
        for s0, s1 in zip(ss[:-1], ss[1:]):
            if s1 - s0 < 1e-6: continue
            m = (s0 + s1) / 2; cur = z0; spans = []
            for o in [o for o in ops if o[0] < m < o[1]]:
                if o[2] > cur + 1e-6: spans.append((cur, o[2]))
                cur = max(cur, o[3])
            if cur < z1 - 1e-6: spans.append((cur, z1))
            for lo, hi in spans:
                uv = lambda q0, q1: [(q0, lo), (q1, lo), (q1, hi), (q0, hi)]
                self.quad(mat, P(s1, h, lo), P(s0, h, lo), P(s0, h, hi), P(s1, h, hi), uv(-s1, -s0))
                self.quad(mat_b, P(s0, -h, lo), P(s1, -h, lo), P(s1, -h, hi), P(s0, -h, hi), uv(s0, s1))
        for s0, s1, lo, hi in ops:
            self.quad(reveal, P(s0, h, lo), P(s0, -h, lo), P(s0, -h, hi), P(s0, h, hi)) if s0 > 1e-6 else None
            self.quad(reveal, P(s1, -h, lo), P(s1, h, lo), P(s1, h, hi), P(s1, -h, hi)) if s1 < L - 1e-6 else None
            if hi < z1 - 1e-6: self.quad(reveal, P(s0, h, hi), P(s0, -h, hi), P(s1, -h, hi), P(s1, h, hi))
            if lo > z0 + 1e-6: self.quad(reveal, P(s0, -h, lo), P(s0, h, lo), P(s1, h, lo), P(s1, -h, lo))
        if ends:
            self.quad(mat, P(0, h, z0), P(0, -h, z0), P(0, -h, z1), P(0, h, z1))
            self.quad(mat, P(L, -h, z0), P(L, h, z0), P(L, h, z1), P(L, -h, z1))
        if "top" in cap: self.quad(mat, P(0, -h, z1), P(L, -h, z1), P(L, h, z1), P(0, h, z1))
        if "bottom" in cap: self.quad(mat, P(0, h, z0), P(L, h, z0), P(L, -h, z0), P(0, -h, z0))

    def box(self, c, size, mat, rot=0.0, bevel=0.0, faces="xXyYzZ"):
        """box centred in xy at c, z from c[2] to c[2]+size[2]; rot degrees CCW; bevel chamfers all edges"""
        sx, sy, sz = [s / 2 for s in size]; e = min(bevel, sx * .9, sy * .9, sz * .9)
        ca, sa = math.cos(math.radians(rot)), math.sin(math.radians(rot))
        def T(x, y, z): return (c[0] + x * ca - y * sa, c[1] + x * sa + y * ca, c[2] + sz + z)
        ax = {"X": (0, 1), "x": (0, -1), "Y": (1, 1), "y": (1, -1), "Z": (2, 1), "z": (2, -1)}; S = (sx, sy, sz)
        for f in faces:
            k, s = ax[f]; u, v = (k + 1) % 3, (k + 2) % 3
            def pt(a, b):
                q = [0, 0, 0]; q[k] = s * S[k]; q[u] = a * (S[u] - e); q[v] = b * (S[v] - e); return q
            loc = [pt(-1, -1), pt(1, -1), pt(1, 1), pt(-1, 1)]
            if s < 0: loc = loc[::-1]
            if k == 2: uv = [(q[0], q[1]) for q in loc]
            elif k == 0: uv = [(q[1], q[2] + sz) for q in loc]
            else: uv = [(q[0], q[2] + sz) for q in loc]
            self.quad(mat, *[T(*q) for q in loc], uv=uv)
        if e > 0:
            for k in range(3):
                u, v = (k + 1) % 3, (k + 2) % 3
                for su in (-1, 1):
                    for sv in (-1, 1):
                        def q(t, a):
                            r = [0, 0, 0]; r[k] = t * (S[k] - e)
                            r[u] = su * (S[u] if a else S[u] - e); r[v] = sv * (S[v] - e if a else S[v]); return r
                        Q = [q(-1, 1), q(1, 1), q(1, 0), q(-1, 0)]
                        nrm = [0, 0, 0]; nrm[u], nrm[v] = su, sv
                        A = np.array(Q, float)
                        if np.cross(A[1] - A[0], A[2] - A[0]) @ np.array(nrm) < 0: Q = Q[::-1]
                        self.quad(mat, *[T(*w) for w in Q])
            for a in (-1, 1):
                for b in (-1, 1):
                    for g in (-1, 1):
                        Q = [[a * S[0], b * (S[1] - e), g * (S[2] - e)], [a * (S[0] - e), b * S[1], g * (S[2] - e)], [a * (S[0] - e), b * (S[1] - e), g * S[2]]]
                        A = np.array(Q, float)
                        if np.cross(A[1] - A[0], A[2] - A[0]) @ np.array([a, b, g]) < 0: Q = Q[::-1]
                        self.tris(mat, [T(*w) for w in Q], [(0, 0), (e, 0), (0, e)])

    def beam(self, a, b, w, h, mat, up=(0, 0, 1), bevel=0.0):
        """rectangular bar between two 3-D points (w across, h along `up`)"""
        a, b = np.asarray(a, float), np.asarray(b, float); L = float(np.linalg.norm(b - a))
        if L < 1e-6: return
        d = (b - a) / L; s = np.cross(d, up)
        s = np.array([1.0, 0, 0]) if np.linalg.norm(s) < 1e-6 else _norm(s); u = np.cross(s, d)
        e = min(bevel, w * .45, h * .45); x, y = w / 2, h / 2
        ring = [(-x, -y), (x, -y), (x, y), (-x, y)] if e <= 0 else [(-x + e, -y), (x - e, -y), (x, -y + e), (x, y - e), (x - e, y), (-x + e, y), (-x, y - e), (-x, -y + e)]
        ring = ring[::-1]  # s x u = -d: this order runs counter-clockwise seen from the end b
        R0 = [a + s * p + u * q for p, q in ring]; R1 = [q + d * L for q in R0]; n = len(ring); k = 0.0
        for i in range(n):
            j = (i + 1) % n; wd = float(np.linalg.norm(R0[j] - R0[i]))
            self.quad(mat, R0[i], R0[j], R1[j], R1[i], [(k, 0), (k + wd, 0), (k + wd, L), (k, L)]); k += wd
        for R, flip in ((R0, True), (R1, False)):
            t = [[0, i + 1, i] if flip else [0, i, i + 1] for i in range(1, n - 1)]
            self.tris(mat, R, ring, t, np.tile(-d if flip else d, (n, 1)))

    def tube(self, path, r, mat, seg=12, caps=True, closed=False):
        """round tube along a 3-D polyline, smooth normals"""
        P = np.asarray(path, float); n = len(P)
        T = _norm(np.roll(P, -1, 0) - np.roll(P, 1, 0)) if closed else _norm(np.gradient(P, axis=0))
        ref = np.array([0, 0, 1.0]) if abs(T[0][2]) < .9 else np.array([1.0, 0, 0]); V, N, UV = [], [], []; L = 0
        s = _norm(np.cross(T[0], ref)); m = n + 1 if closed else n
        for i in range(m):
            q, t = P[i % n], T[i % n]; s = _norm(s - t * (s @ t)); u = np.cross(s, t)
            if i: L += np.linalg.norm(q - P[(i - 1) % n])
            for j in range(seg + 1):
                a = 2 * math.pi * j / seg; o = s * math.cos(a) + u * math.sin(a)
                V.append(q + o * r); N.append(o); UV.append((r * a, L))
        w = seg + 1; I = []
        for i in range(m - 1):
            for j in range(seg):
                a, b = i * w + j, i * w + j + 1; I += [[a, a + w, b], [b, a + w, b + w]]
        V, N, I = np.array(V), np.array(N), np.array(I)
        c = np.cross(V[I[0][1]] - V[I[0][0]], V[I[0][2]] - V[I[0][0]])
        if c @ N[I[0][0]] < 0: I = I[:, ::-1]
        self.tris(mat, V, UV, I, N)
        if caps and not closed:
            for i, sg in ((0, -1), (n - 1, 1)):
                R = V[i * w:i * w + seg]; nn = T[i] * sg; t = [[0, j, j + 1] for j in range(1, seg - 1)]
                if np.cross(R[1] - R[0], R[2] - R[0]) @ nn < 0: t = [x[::-1] for x in t]
                self.tris(mat, R, [(q[0], q[1]) for q in R], t, np.tile(nn, (seg, 1)))

    def cyl(self, c, r, z0, z1, mat, seg=32, top=None, bottom=None, r1=None):
        """vertical cylinder / cone"""
        r1 = r if r1 is None else r1; V, N, UV, I = [], [], [], []; sl = (r - r1) / max(1e-9, z1 - z0)
        for j in range(seg + 1):
            a = 2 * math.pi * j / seg; ca, sa = math.cos(a), math.sin(a); nn = _norm(np.array([ca, sa, sl]))
            V += [(c[0] + r * ca, c[1] + r * sa, z0), (c[0] + r1 * ca, c[1] + r1 * sa, z1)]; N += [nn, nn]; UV += [(a * r, z0), (a * r, z1)]
        for j in range(seg): I += [[2 * j, 2 * j + 2, 2 * j + 3], [2 * j, 2 * j + 3, 2 * j + 1]]
        self.tris(mat, V, UV, I, N)
        ring = lambda q: [(c[0] + q * math.cos(2 * math.pi * j / seg), c[1] + q * math.sin(2 * math.pi * j / seg)) for j in range(seg)]
        if top: self.flat(top, ring(r1), z=z1)
        if bottom: self.flat(bottom, ring(r), z=z0, up=False)

    def pane(self, a, b, z0, z1, mat="glass_facade", kind=0, rnd=0.0, t=0.0):
        """glass pane from a to b (outside = right of a->b)"""
        w = math.hypot(b[0] - a[0], b[1] - a[1])
        self.quad(mat, (*a[:2], z0), (*b[:2], z0), (*b[:2], z1), (*a[:2], z1), [(0, 0), (1, 0), (1, 1), (0, 1)], pane=(w, z1 - z0, rnd, kind))

    def tri_count(self):
        return sum(sum(len(i) for i in b["i"]) for b in self.b.values())


class Kit:
    def __init__(self):
        self.parts = {}

    def part(self, name, **extras):
        if name not in self.parts: self.parts[name] = Part(name, extras)
        self.parts[name].extras.update(extras)
        return self.parts[name]

    def tri_count(self):
        return sum(p.tri_count() for p in self.parts.values())

    def save(self, path, quiet=False):
        buf, views, accs, meshes, nodes, mats = bytearray(), [], [], [], [], {}

        def acc(arr, ctype, atype, target, mm=False, norm=False):
            while len(buf) % 4: buf.append(0)
            raw = arr.tobytes(); views.append({"buffer": 0, "byteOffset": len(buf), "byteLength": len(raw), "target": target}); buf.extend(raw)
            a = {"bufferView": len(views) - 1, "componentType": ctype, "count": len(arr), "type": atype}
            if norm: a["normalized"] = True
            if mm: a["min"], a["max"] = arr.min(0).tolist(), arr.max(0).tolist()
            accs.append(a); return len(accs) - 1

        for name, part in self.parts.items():
            prims = []
            for mat, b in part.b.items():
                if not b["i"]: continue
                p, n, uv = np.concatenate(b["p"]), np.concatenate(b["n"]), np.concatenate(b["uv"])
                c, o, pn, idx = np.concatenate(b["c"]), np.concatenate(b["o"]), np.concatenate(b["pane"]), np.concatenate(b["i"])
                q = p[idx]; idx = idx[np.linalg.norm(np.cross(q[:, 1] - q[:, 0], q[:, 2] - q[:, 0]), axis=1) > 1e-9]      # what has no area has no normal either, and nobody sees it
                if not len(idx): continue
                yup = lambda q: np.stack([q[:, 0], q[:, 2], -q[:, 1]], 1).astype("<f4")
                at = {"POSITION": acc(yup(p), 5126, "VEC3", 34962, True), "NORMAL": acc(_norm(yup(n)).astype("<f4"), 5126, "VEC3", 34962),
                      "TEXCOORD_0": acc(uv.astype("<f4"), 5126, "VEC2", 34962)}
                if np.abs(c - 1).max() > 1e-6: at["COLOR_0"] = acc((np.clip(c, 0, 1) * 255 + .5).astype("u1"), 5121, "VEC4", 34962, norm=True)
                if np.abs(o).max() > 0: at["_OFFICE"] = acc(o.astype("<f4"), 5126, "SCALAR", 34962)
                if np.abs(pn).max() > 0: at["_PANE"] = acc(pn.astype("<f4"), 5126, "VEC4", 34962)
                big = len(p) > 65535
                i = acc(idx.reshape(-1).astype("<u4" if big else "<u2"), 5125 if big else 5123, "SCALAR", 34963)
                mi = mats.setdefault(mat, len(mats)); prims.append({"attributes": at, "indices": i, "material": mi})
            if not prims: continue
            meshes.append({"name": name, "primitives": prims}); nd = {"name": name, "mesh": len(meshes) - 1}
            if part.extras: nd["extras"] = part.extras
            nodes.append(nd)
        g = {"asset": {"version": "2.0", "generator": "status meshkit"}, "scene": 0, "scenes": [{"nodes": list(range(len(nodes)))}], "nodes": nodes, "meshes": meshes,
             "materials": [{"name": m, "pbrMetallicRoughness": {}} for m in mats], "accessors": accs, "bufferViews": views, "buffers": [{"byteLength": len(buf)}]}
        js = json.dumps(g, separators=(",", ":")).encode(); js += b" " * (-len(js) % 4); buf += b"\0" * (-len(buf) % 4)
        with open(path, "wb") as f:
            f.write(struct.pack("<III", 0x46546C67, 2, 12 + 8 + len(js) + 8 + len(buf)) + struct.pack("<II", len(js), 0x4E4F534A) + js + struct.pack("<II", len(buf), 0x004E4942) + bytes(buf))
        if not quiet: print(f"{path}: {len(nodes)} nodes, {self.tri_count()} tris, {len(mats)} materials, {(len(js)+len(buf))/1e6:.2f} MB")


if __name__ == "__main__":
    import sys
    k = Kit(); p = k.part("test/all")
    p.prism([(0, 0), (4, 0), (4, 3), (0, 3)], 0, .3, "concrete_light", "paver_plaza", "concrete_light", holes=[[(1, 1), (2, 1), (2, 2), (1, 2)]], chamfer=.02)
    p.wall((0, 4), (5, 4), .2, 0, 2.95, "plaster_white", openings=[(1, 1.9, 0, 2.1), (3, 4.2, .9, 2.2)])
    p.box((6, 1, 0), (1, .6, .75), "wood_oak", rot=30, bevel=.01); p.cyl((8, 1), .35, 0, 3, "steel_brushed", top="steel_brushed")
    p.tube([(9, 0, 0), (9, 0, 2), (9.5, 0, 2.5), (11, 0, 2.6)], .05, "steel_brushed"); p.beam((6, 3, 0), (9, 4, 2), .1, .06, "alu_white", bevel=.005)
    p.pane((0, -1), (1.355, -1), 0, 3); k.save(sys.argv[1] if len(sys.argv) > 1 else "/tmp/claude-0/s/725425805060/scratchpad/meshkit_test.glb")
