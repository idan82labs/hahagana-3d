"""Automatic checks of the outdoor and clinic furniture: python3 furniture_outdoor_qa.py [ids...]

On the modelled parts: every part hangs together with the floor (no floating pieces), closed solids point outwards, no two faces of different parts
lie in the same plane (z-fighting), no face is seen from behind, no contents stick through a panel, UV0 is metric. On the written GLB files: LOD nodes, known materials, unit normals, triangle budgets, size against
the catalogue, matching LOD boxes, feet on z = 0, tall side at the back (-y)."""
import json, math, struct, sys
import numpy as np
import bpy  # noqa: F401  (brings mathutils)
from mathutils import Vector
from mathutils.bvhtree import BVHTree
from furniture_outdoor_kit import *
import furniture_outdoor_cafe as A, furniture_outdoor_roof as B, furniture_outdoor_terrace as C, furniture_outdoor_clinic as D, furniture_outdoor_dental as E

MODS = (A, B, C, D, E); ALL = {i: getattr(m, i) for m in MODS for i in m.META}
SEED = json.loads((ROOT / "data/furniture_catalog.json").read_text()); TALL = {"roof_bar", "basin_clinic", "dental_chair", "roof_sofa"}   # taller than the seed on purpose: beer tower, tap, operating light, cushions
BACKED = {"cafe_chair", "roof_rope_chair", "roof_sofa", "waiting_bench", "exam_bed", "dental_chair", "scale_med", "basin_clinic"}


def tree(p): F = [[int(i) for i in f if i >= 0] for f in p.F]; return BVHTree.FromPolygons(p.P.tolist(), F, epsilon=0.0)


def contacts(parts, tol=.0022):
    """parts that do not hang together with the floor; two parts touch when a shift of `tol` in one of six directions makes them intersect"""
    T = [tree(p) for p in parts]; lo = np.array([p.P[np.unique(p.F[p.F >= 0])].min(0) for p in parts]); hi = np.array([p.P[np.unique(p.F[p.F >= 0])].max(0) for p in parts]); n = len(parts); adj = [set() for _ in parts]; sh = {}
    def shifted(i):
        if i not in sh: sh[i] = [tree(parts[i].copy().move(*d)) for d in np.r_[np.eye(3), -np.eye(3)] * tol]
        return sh[i]
    for i in range(n):
        for j in np.nonzero(np.all((lo[i] <= hi + tol) & (hi[i] >= lo - tol), 1))[0]:
            if j <= i: continue
            a, b = (i, j) if len(parts[i].F) <= len(parts[j].F) else (j, i); hit = bool(T[a].overlap(T[b])) or any(t.overlap(T[b]) for t in shifted(a))
            for u, v in ((i, j), (j, i)):      # flat labels: look for the other surface right behind them
                if hit or len(parts[u].F) > 60: continue
                nn = nrm(parts[u].fn()); hit = any(T[v].ray_cast(Vector(parts[u].P[f[f >= 0]].mean(0) + s * 1e-4 * nn[k]), Vector(-s * nn[k]), tol)[0] is not None for k, f in enumerate(parts[u].F) for s in (1, -1))
            for u, v in ((i, j), (j, i)):
                if not hit and np.all(lo[u] >= lo[v]) and np.all(hi[u] <= hi[v]) and parts[v].vol() > 0:      # fully inside
                    d = Vector((0.3, .5, .81)); r = T[v].ray_cast(Vector(parts[u].P[parts[u].F[0][0]]), d); hit = r[0] is not None and r[1].dot(d) > 0
            hit = hit or tol > .02 and bool(np.all((lo[i] <= hi[j] + .004) & (hi[i] >= lo[j] - .004)))      # LOD2: boxes that meet
            if hit: adj[i].add(j); adj[j].add(i)
    seen = {i for i in range(n) if lo[i][2] < .0015}; todo = list(seen)
    while todo:
        for k in adj[todo.pop()]:
            if k not in seen: seen.add(k); todo.append(k)
    return [i for i in range(n) if i not in seen], T, lo, hi


def fights(parts, T, lo, hi, d=.00025):
    """same-facing coplanar faces of two different parts that overlap"""
    out = []
    for i, p in enumerate(parts):
        n = nrm(p.fn()); c = []
        for k, f in enumerate(p.F): q = p.P[f[f >= 0]]; m = q.mean(0); c += [(k, m)] + [(k, m + (x - m) * .82) for x in q]
        K = np.array([a for a, _ in c]); X = np.array([b for _, b in c]); area = np.linalg.norm(p.fn(), axis=1)
        for j in np.nonzero(np.all((lo[i] <= hi + d) & (hi[i] >= lo - d), 1))[0]:
            if j == i: continue
            s = np.nonzero(np.all((X >= lo[j] - d) & (X <= hi[j] + d), 1))[0]; bad = {}
            for a in s:
                h = T[j].find_nearest(Vector(X[a]), d)
                if h[0] is not None and float(np.dot(np.array(h[1]), n[K[a]])) > .9995: bad[K[a]] = bad.get(K[a], 0) + 1
            t = sum(area[k] for k, v in bad.items() if v >= 2)
            if t > (1e-4 if p.mat == parts[j].mat else 2e-5): out.append((round(t * 1e4, 2), p.mat, parts[j].mat, np.round(X[s[0]], 3).tolist() if not bad else np.round(p.P[p.F[max(bad, key=lambda k: area[k])][:3]].mean(0), 3).tolist()))
    return sorted(out, reverse=True)


VIEWS = [(.68, .8, .42), (-.7, -.8, .38), (.75, -.7, .5), (-.75, .7, .5), (.6, .8, -.45), (-.6, -.8, -.45), (.1, .15, 1), (0, 1, .1), (1, .1, .1), (-1, .1, .1), (0, -1, .1)]


def inside_out(parts, n=84, views=VIEWS):
    """one-sided faces that a viewer outside sees from behind: parallel rays from eleven directions, first hit = back face -> (share of the hits, part, material, place)"""
    P, F, own, k = [], [], [], 0
    for i, p in enumerate(parts):
        if p.pane is not None or p.mat.startswith("glass"): continue
        F += [[int(a) + k for a in f if a >= 0] for f in p.F]; own += [i] * len(p.F); P.append(p.P); k += len(p.P)
    P = np.concatenate(P); T = BVHTree.FromPolygons(P.tolist(), F, epsilon=0.0); c = (P.min(0) + P.max(0)) / 2; R = np.linalg.norm(np.ptp(P, axis=0)); hits, bad = 0, {}
    for v in views:
        f = nrm(np.array(v, float)); r = nrm(np.cross([0, 0, 1.0], f)); u = np.cross(f, r); a, b = (P - c) @ r, (P - c) @ u
        for s in np.linspace(a.min(), a.max(), n + 2)[1:-1] + .00037:
            for t in np.linspace(b.min(), b.max(), n + 2)[1:-1] + .00029:
                loc, nn, idx, _ = T.ray_cast(Vector(c + r * s + u * t + f * R), Vector(-f))
                if idx is None: continue
                hits += 1; j = own[idx]
                if nn.dot(Vector(f)) < -.03 and "two_sided" not in materials()[parts[j].mat].get("flags", []) and not any(b.dot(Vector(f)) > 1e-3 for _, b, _, _ in T.find_nearest_range(loc, 2e-4)): bad.setdefault(j, []).append(loc)      # thin sheets carry a flipped copy in the same place
    return sorted(((round(100 * len(v) / hits, 2), j, parts[j].mat, np.round(v[len(v) // 2], 3).tolist()) for j, v in bad.items() if len(v) > 2), reverse=True)


def uvscale(p):
    tri = []
    for f, u in zip(p.F, p.UV):
        for t in ((0, 1, 2),) if f[3] < 0 else ((0, 1, 2), (0, 2, 3)): tri.append((p.P[f[list(t)]], u[list(t)]))
    P = np.array([t[0] for t in tri]); U = np.array([t[1] for t in tri]); a = np.linalg.norm(np.cross(P[:, 1] - P[:, 0], P[:, 2] - P[:, 0]), axis=1); b = np.abs(np.cross(np.c_[U[:, 1] - U[:, 0], np.zeros(len(U))], np.c_[U[:, 2] - U[:, 0], np.zeros(len(U))])[:, 2]); ok = a > 1e-10
    return a[ok], np.sqrt(b[ok] / a[ok])


CONTENT = {"paper", "glass_partition", "book_cover", "bronze_dark"}


def pokes(parts, lo, hi):
    """contents (boxes, bottles, glasses) that go right through a thin panel of the furniture"""
    out = []; e = hi - lo
    for j, p in enumerate(parts):
        k = int(np.argmin(e[j])); o = [i for i in range(3) if i != k]
        if p.mat in CONTENT or p.mat.startswith("glass") or e[j, k] > .03 or e[j, o].min() < .12: continue
        full = np.linalg.norm(p.fn(), axis=1).sum() / np.prod(e[j, o]) if e[j, k] < 1e-6 else abs(p.vol()) / np.prod(e[j])
        if full < .6: continue      # an open bracket or frame, not a panel
        for i in np.nonzero((lo[:, k] < lo[j, k] - 6e-4) & (hi[:, k] > hi[j, k] + 6e-4))[0]:
            if parts[i].mat not in CONTENT: continue
            P = parts[i].P; P = P[np.all((P[:, o] > lo[j, o] + .002) & (P[:, o] < hi[j, o] - .002), axis=1)][:, k]
            if len(P) and P.min() < lo[j, k] - 6e-4 and P.max() > hi[j, k] + 6e-4: out.append(f"{parts[i].mat} through {p.mat} at {np.round((lo[i] + hi[i]) / 2, 3).tolist()}")
    return out


def read_glb(path):
    b = path.read_bytes(); n = struct.unpack("<I", b[12:16])[0]; J = json.loads(b[20:20 + n]); D_ = b[28 + n:]; ct = {5126: ("f4", 4), 5125: ("u4", 4), 5123: ("u2", 2), 5121: ("u1", 1), 5122: ("i2", 2), 5120: ("i1", 1)}; w = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4}
    def acc(i):
        a = J["accessors"][i]; v = J["bufferViews"][a["bufferView"]]; t, s = ct[a["componentType"]]; k = w[a["type"]]; o = v.get("byteOffset", 0) + a.get("byteOffset", 0); st = v.get("byteStride") or s * k
        r = np.ndarray((a["count"], k), t, D_, o, (st, s)).astype(float); return r / {"i2": 32767, "u2": 65535, "i1": 127, "u1": 255}.get(t, 1) if a.get("normalized") else r
    out = {}
    for nd in J["nodes"]:
        if "mesh" in nd: out[nd["name"]] = [(J["materials"][p["material"]]["name"], {k: acc(v) for k, v in p["attributes"].items()}, acc(p["indices"])[:, 0].astype(int)) for p in J["meshes"][nd["mesh"]]["primitives"]]
    return out, J


def check(aid):
    bad, info = [], []; L = {}
    for q in (0, 1, 2):
        g = ALL[aid](q); L[q] = ground(g) if q else g
        fl, T, lo, hi = contacts(g.parts, S(q, .0022, .005, .03))
        if fl: bad.append(f"LOD{q} floating {len(fl)}: " + "; ".join(f"{g.parts[i].mat} {np.round((lo[i] + hi[i]) / 2, 3).tolist()} size {np.round(hi[i] - lo[i], 3).tolist()}" for i in fl[:6]))
        if q < 2:
            z = pokes(g.parts, lo, hi)
            if z: bad.append(f"LOD{q} contents stick through a panel {len(z)}: " + "; ".join(z[:6]))
            z = fights(g.parts, T, lo, hi)
            if z: bad.append(f"LOD{q} coplanar {len(z)}: " + "; ".join(f"{a} cm2 {m}/{k} at {c}" for a, m, k, c in z[:6]))
        io = [x for x in inside_out(g.parts, S(q, 84, 64, 64), VIEWS if q == 0 else [v for v in VIEWS if v[2] > 0]) if x[0] >= S(q, .02, .04, .06)]
        if io: bad.append(f"LOD{q} inside-out {len(io)}: " + "; ".join(f"{a}% {m} (part {j}) at {c}" for a, j, m, c in io[:6]))
        neg = [(p.mat, np.round(p.P.mean(0), 3).tolist(), round(p.vol() * 1e6, 2)) for p in g.parts if not p.two and p.pane is None and p.vol() < -1e-8 and len(p.F) > 5]
        if neg: info.append(f"LOD{q} negative volume (open sheets are fine): {neg[:4]}")
        a, r = map(np.concatenate, zip(*[uvscale(p) for p in g.parts if p.pane is None])); off = float(a[(r < .55) | (r > 1.8)].sum() / a.sum()); info.append(f"LOD{q} uv median {np.average(r, weights=a):.3f} off-scale area {off * 100:.1f}%")
        if q == 0 and off > .04: bad.append(f"LOD0 uv off scale {off * 100:.1f}%")
    G, J = read_glb(OUT / f"{aid}.glb"); box_, tris = {}, []
    for n in ("LOD0", "LOD1", "LOD2"):
        if n not in G: bad.append(f"{n} missing"); continue
        P = np.concatenate([a["POSITION"] for _, a, _ in G[n]]); box_[n] = (P.min(0), P.max(0)); tris.append(sum(len(i) // 3 for *_, i in G[n]))
        for m, a, i in G[n]:
            if m not in materials(): bad.append(f"unknown material {m}")
            if "COLOR_0" not in a: bad.append(f"{n} {m}: no COLOR_0")
            N = a["NORMAL"]; l = np.linalg.norm(N, axis=1)
            if not np.all(np.isfinite(a["POSITION"])) or abs(l - 1).max() > .02: bad.append(f"{n} {m}: normals {l.min():.3f}..{l.max():.3f}")
            t = i.reshape(-1, 3); fn = np.cross(a["POSITION"][t[:, 1]] - a["POSITION"][t[:, 0]], a["POSITION"][t[:, 2]] - a["POSITION"][t[:, 0]]); w = np.linalg.norm(fn, axis=1); d = np.sum(nrm(fn)[:, None] * N[t], 2).min(1); f = float(w[d < 0].sum() / max(1e-12, w.sum()))
            if f > .004: bad.append(f"{n} {m}: {f * 100:.1f}% of the area has a normal on the wrong side")
        if abs(P[:, 1].min()) > .0012: bad.append(f"{n} stands at {P[:, 1].min():.4f}")
    size = (box_["LOD0"][1] - box_["LOD0"][0])[[0, 2, 1]]; s0 = SEED[aid]["size"]; dl = size - s0; info.append(f"size {np.round(size, 3).tolist()} seed {s0} tris {tris}")
    if aid in TALL: dl[2] = 0
    if np.any(np.abs(dl) > np.maximum(.066, .04 * np.array(s0))): bad.append(f"size differs from the seed by {np.round(dl, 3).tolist()}")
    if tris[0] > 15000: bad.append(f"LOD0 {tris[0]} > 15000")
    if tris[2] > 260: bad.append(f"LOD2 {tris[2]} > 260")
    for n in ("LOD1", "LOD2"):
        e = np.abs(np.r_[box_[n][0] - box_["LOD0"][0], box_[n][1] - box_["LOD0"][1]]).max()
        if e > (.031 if n == "LOD1" else .06): bad.append(f"{n} box differs {e:.3f} m")
    if aid in BACKED:
        P = np.concatenate([p.P[np.unique(p.F[p.F >= 0])] for p in L[0].parts]); top = P[P[:, 2] > .80 * P[:, 2].max()]; y = top[:, 1].mean() - (P[:, 1].min() + P[:, 1].max()) / 2; info.append(f"upper 20% sits at y {y:+.3f}")
        if y > -.02: bad.append("back side is not at -y")
    return bad, info


if __name__ == "__main__":
    ids = [a for a in sys.argv[1:] if not a.startswith("-")] or list(ALL); n = 0
    for aid in ids:
        b, i = check(aid); n += len(b); print(("FAIL " if b else "ok   ") + aid + "  " + " | ".join(i if "-v" in sys.argv else i[-1:] if aid not in BACKED else i[-2:]))
        for x in b: print("      -", x)
    print(f"{len(ids)} assets, {n} findings")
