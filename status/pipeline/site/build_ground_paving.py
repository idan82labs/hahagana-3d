"""Single stones of the paving near the building (build_ground.py): crazy paving on the noses of the islands, cream blocks along the crossings, the light border behind
the curbs, T-shaped guide strips at the crossings.  The surface below is coloured as the joint."""
import math

import mapbox_earcut as earcut
import numpy as np
import shapely
from shapely import contains_xy, prepare, unary_union
from shapely.geometry import LineString, MultiPoint, Point, Polygon, box

import build_ground_data as D
import build_ground_paint as paint
from build_ground_lib import cum, fbm, noise, normals2, resample, rnd, unit

FAR = 78.0                                                                  # stones up to this distance from our plot, beyond it the texture has to do


def near_laid(W, q):
    """surface q is covered with single stones"""
    return not W.lo and q["group"] == "island" and q["kind"] in ("stone_beige_slabs", "concrete_light") and float(W.plotd(*np.mean(q["poly"], 0))) < FAR


def lay(W, SC, stones, base, vary, seed, lift=.005, mat="site_concrete", node="site/median", warm=.05, creases=()):
    """flat stones (polygons) on the surfaces below them; creases = pieces of the surface, a stone that lies on two of them is cut"""
    K = [(i, g) for i, p in enumerate(stones) for g in ([p] if len(creases) < 2 or any(c.covers(p) for c in creases) else [h for c in creases for h in _polys(p.intersection(c))]) if g.geom_type == "Polygon" and g.area > .0012 and (not W.window or W.window.contains(g.representative_point()))]
    if not K: return 0
    ids, stones = np.array([i for i, _ in K]), [g for _, g in K]
    P, T, own, n = [], [], [], 0
    for i, p in enumerate(stones):
        r = np.array(p.exterior.coords[:-1]); r = r if p.exterior.is_ccw else r[::-1]; m = len(r); t = earcut.triangulate_float64(r, np.array([m], np.uint32)).reshape(-1, 3).astype(int)
        if not len(t): continue
        a, b, d = r[t[:, 0]], r[t[:, 1]], r[t[:, 2]]; s = (b[:, 0] - a[:, 0]) * (d[:, 1] - a[:, 1]) - (b[:, 1] - a[:, 1]) * (d[:, 0] - a[:, 0]); t[s < 0] = t[s < 0][:, ::-1]; P.append(r); T.append(t + n); own.append(np.full(m, i)); n += m
    P, T, own = np.concatenate(P), np.concatenate(T), np.concatenate(own); z = W.mesh_z(P[:, 0], P[:, 1])
    q = ids; a, b, e = rnd(q, seed, 1)[own], rnd(q, seed, 2)[own], rnd(q, seed, 3)[own]; f = 1 + vary * (a - .5) * 2 + .10 * fbm(P[:, 0], P[:, 1], .3, 3, 2); col = np.asarray(base)[None] * f[:, None] * np.stack([1 + warm * (b - .5), np.ones(len(P)), 1 - 1.6 * warm * (b - .5)], 1)
    dirt = .34 * np.exp(-W.near_curb(P[:, 0], P[:, 1], 1.0) / .22) * (.4 + .6 * e); col = paint.over(col, (.235, .21, .175), np.clip(dirt, 0, .5)); tilt = (np.stack([rnd(q, seed, 5), rnd(q, seed, 6)], 1)[own] - .5) * .02
    SC(node, mat).add(np.c_[P, z + lift + .002 * (e - .5)], T, np.c_[tilt, np.ones(len(P))], P + np.stack([a, b], 1) * 7, np.c_[col / paint.MEAN[mat], np.ones(len(P))]); return len(T)


def crazy(poly, seed, size=.30):
    """irregular flat stones of very different size, narrow joints"""
    x0, y0, x1, y1 = poly.bounds; rng = np.random.default_rng(seed); A = (x1 - x0 + 1) * (y1 - y0 + 1); c = np.c_[rng.uniform(x0 - .5, x1 + .5, int(A * 90)), rng.uniform(y0 - .5, y1 + .5, int(A * 90))]; r = size * (.52 + .62 * rng.random(len(c)) ** 1.6); acc, rad = np.zeros((0, 2)), np.zeros(0)
    for p, q in zip(c, r):                                                       # dart throwing with a radius of its own per stone
        if not len(acc) or (np.hypot(*(acc - p).T) > (rad + q) / 2).all(): acc, rad = np.vstack([acc, p]), np.r_[rad, q]
    out = []
    for c in shapely.voronoi_polygons(MultiPoint(acc), extend_to=poly.buffer(1)).geoms:
        g = c.intersection(poly)
        if not g.is_empty: out += [h for h in _polys(g.simplify(.05).buffer(-.014, join_style="mitre").buffer(.006, quad_segs=1).simplify(.003))]
    return out


def blocks(poly, angle, lx, ly, gap, bond=.5):
    """rows of rectangular blocks in running bond, long side along `angle` (radians)"""
    c = np.array(poly.centroid.coords[0]); R = np.array([[math.cos(angle), -math.sin(angle)], [math.sin(angle), math.cos(angle)]]); q = shapely.transform(poly, lambda v: (v - c) @ R); x0, y0, x1, y1 = q.bounds; out = []; ny = max(1, int(round((y1 - y0) / ly))); h = (y1 - y0) / ny; prepare(q)
    for j in range(ny):
        o = x0 - lx * (1 + bond * (j % 2))
        for i in range(int((x1 - x0) / lx) + 3):
            b = box(o + i * lx + gap / 2, y0 + j * h + gap / 2, o + (i + 1) * lx - gap / 2, y0 + (j + 1) * h - gap / 2)
            if q.contains(b): out.append(b)
            elif q.intersects(b): out += [g for g in _polys(b.intersection(q.buffer(-gap / 2))) if g.area > .004]
    return [shapely.transform(b, lambda v: v @ R.T + c) for b in out]


def _polys(g): return [g] if g.geom_type == "Polygon" else [h for h in getattr(g, "geoms", []) if h.geom_type == "Polygon"]


def along_curb(C, s0, s1, o0, o1, pitch, gap):
    """blocks that follow a curb line: from arc length s0 to s1, offsets o0..o1 behind the curb face"""
    A, N = C["A"], C["N"]; s = cum(A); n = max(1, int(round((s1 - s0) / pitch))); t = s0 + (s1 - s0) * np.arange(n + 1) / n; f = lambda q: (np.stack([np.interp(q, s, A[:, k]) for k in (0, 1)], 1), np.stack([np.interp(q, s, N[:, k]) for k in (0, 1)], 1)); g = gap / 2
    (a, na), (b, nb) = f(t[:-1] + g), f(t[1:] - g); return [Polygon(q) for q in np.stack([a + na * o0, b + nb * o0, b + nb * o1, a + na * o1], 1)]


def build(W, SC):
    n, sets = 0, {}; round_ = unary_union([Point(D.b([c[:2]])[0]).buffer(c[2] + (.110 if c[3] in ("ring", "shaft") else .052), quad_segs=6) for c in D.COVERS])      # stones end at the covers
    for i, (q, p) in enumerate(zip(W.S, W.polys)):                               # islands: the pieces of one paving (flat part, ramps) together
        if W.own[i] and near_laid(W, q): sets.setdefault((q["id"].split(".r")[0], q["kind"]), []).append(p)
    for i, ((name, kind), g) in enumerate(sorted(sets.items())):
        pieces = [c.buffer(.0005, join_style="mitre") for c in g]
        for h in _polys(unary_union([c.buffer(.002, join_style="mitre") for c in g]).difference(W.strips.buffer(.004)).difference(round_)):
            if h.area < .05: continue
            if kind == "stone_beige_slabs": n += lay(W, SC, crazy(h, 100 + i), paint.BASE["stone_beige_slabs"], .08, 7 + i, warm=.05, creases=pieces)
            else: r = np.array(h.minimum_rotated_rectangle.exterior.coords); e = np.diff(r, axis=0)[:2]; e = e[np.argmax(np.hypot(*e.T))]; n += lay(W, SC, blocks(h, math.atan2(e[1], e[0]), .30, .20, .008), (.495, .462, .425), .08, 7 + i, warm=.04, creases=pieces)
    border = unary_union([p for p, q in zip(W.polys, W.S) if q["id"].startswith("sw_border")]); prepare(border); walk = unary_union([p for p, q, o in zip(W.polys, W.S, W.own) if o and q["group"] == "sidewalk"]).buffer(-.01); prepare(walk); ramps = {}
    for r in W.G["ramps"]: ramps.setdefault(r["curb"], []).append(r)
    T = []
    for C in W.chains:                                                           # T-shaped guide strips where the curb is dropped
        s = cum(C["A"])
        for c, a, b in C["ranges"]:
            if c["h"] > .03 or "h1" in c or C["id"] not in ("k_plot", "k_nout", "k_s_by", "k_w_by"): continue
            s0, s1 = s[a], s[b]; m = (s0 + s1) / 2; x, y = np.interp(m, s, C["A"][:, 0]), np.interp(m, s, C["A"][:, 1])
            if float(W.plotd(x, y)) > FAR or not 1.5 < s1 - s0 < 6: continue
            w = C["w"] + .004; T += along_curb(C, s0, s1, w, w + .6, 1.2, 0) if W.lo else []
            for j in range(0 if W.lo else 3): T += along_curb(C, s0, s1, w + j * .2 + .003, w + (j + 1) * .2 - .003, .2, .007)
    L = []
    for name, a, b, w in D.GUIDES:                                               # their legs across the sidewalk
        p, q = np.array(D.b([a, b])); d = unit(q - p); v = np.array([-d[1], d[0]]); near = float(W.plotd(*p)) < FAR; k = int(round(np.hypot(*(q - p)) / .2)) + 1; m = max(1, int(round(w / .2)))
        if W.lo and near: L.append(Polygon([p - v * w / 2, q - v * w / 2, q + v * w / 2, p + v * w / 2]))
        for i in range(k if near and not W.lo else 0):
            for j in range(m): o = p + d * i * .2 + v * (j - m / 2) * w / m; L.append(Polygon([o + d * .003 + v * .003, o + d * .197 + v * .003, o + d * .197 + v * (w / m - .003), o + d * .003 + v * (w / m - .003)]))
    band = unary_union([g.buffer(.02) for g in T]) if T else Polygon(); T += [g for g in L if walk.contains(g) and not band.intersects(g)]
    T = [g for g in T if walk.contains(g.centroid)]; n += lay(W, SC, T, (.425, .395, .355), .08, 900, lift=.012 if W.lo else .007, node="site/sidewalks")
    if W.lo: return n + edges(W, SC)
    cover = unary_union([g.buffer(.02) for g in T]) if T else Polygon(); prepare(cover)
    for ci, C in enumerate(W.chains):                                            # light border behind the curb
        if C["id"] not in ("k_plot", "k_nout", "k_s_by", "k_w_by"): continue
        s = cum(C["A"]); q = along_curb(C, 0, s[-1], C["w"] + .004, .347, .105, .007); c = np.array([g.centroid.coords[0] for g in q]); m = contains_xy(border, c[:, 0], c[:, 1]) & ~contains_xy(cover, c[:, 0], c[:, 1]) & (W.plotd(c[:, 0], c[:, 1]) < 40); n += lay(W, SC, [g for g, k in zip(q, m) if k], (.375, .350, .312), .09, 1000 + ci, node="site/sidewalks")
    for ci, (_, _, _, L) in enumerate(D.REPAVED):                                # flush kerb stones where a car crossing meets the road
        c = resample(np.array(D.b(L)), .25, True); m = normals2(c)[0]; k = cum(c); q = [Polygon(np.vstack([(c + m * .075)[i:j + 1], (c - m * .075)[i:j + 1][::-1]])) for i, j in ((int(np.searchsorted(k, a)), int(np.searchsorted(k, a + .97))) for a in np.arange(0, k[-1] - .3, .97)) if min(j, len(c) - 1) > i]; n += lay(W, SC, [g.buffer(-.004, join_style="mitre") for g in q], (.30, .285, .26), .08, 1100 + ci, lift=.008, mat="curb_stone", node="site/curbs")
    return n + domes(W, SC, band) + edges(W, SC) + hoses(W, SC)


def domes(W, SC, band):
    """warning studs in the band behind the two dropped curbs next to our plot: 3 x 3 per block, 5 mm high"""
    n = 0; M, B = W.M, SC("site/sidewalks", "site_concrete")
    for g in _polys(band):
        if float(W.plotd(*g.centroid.coords[0])) > 14: continue
        r = np.array(g.minimum_rotated_rectangle.exterior.coords); e = np.diff(r, axis=0)[:2]; e = unit(e[np.argmax(np.hypot(*e.T))]); f = np.array([-e[1], e[0]]); c = np.array(g.centroid.coords[0]); i, j = np.meshgrid(np.arange(-40, 41), np.arange(-8, 9)); p = c + np.outer(i.ravel() * .0667, e) + np.outer(j.ravel() * .0667, f); p = p[contains_xy(g.buffer(-.035), p[:, 0], p[:, 1])]
        if not len(p): continue
        z = W.mesh_z(p[:, 0], p[:, 1]) + .007; a = np.arange(6) * math.pi / 3; ring = np.c_[np.cos(a), np.sin(a)] * .0165; k = len(p); V = np.concatenate([np.c_[p, z + .005][:, None], np.concatenate([p[:, None] + ring[None], np.repeat(z[:, None, None] - .001, 6, 1)], 2)], 1); N = np.concatenate([[[0, 0, 1.0]], np.c_[ring / .0165 * .75, np.full(6, .66)]]); t = np.array([[0, 1 + q, 1 + (q + 1) % 6] for q in range(6)]); col = np.array((.46, .43, .39)) / paint.MEAN["site_concrete"]
        B.add(V.reshape(-1, 3), (t[None] + np.arange(k)[:, None, None] * 7).reshape(-1, 3), np.tile(N, (k, 1)), V[..., :2].reshape(-1, 2), np.r_[col, 1]); n += k * 6
    return n


def edges(W, SC):
    """thin raised edges between soil and paving"""
    n = 0
    for L, w, h in D.EDGES:
        c = resample(np.array(D.b(L)), 1.5 if W.lo else .5); m = normals2(c)[0]
        if W.window and not W.window.contains(LineString(c)): continue
        z = np.maximum(W.mesh_z(*(c + m * (w / 2 + .03)).T), W.mesh_z(*(c - m * (w / 2 + .03)).T)); zt = np.minimum(z, np.median(z) + .05) + h; A, B, s = c + m * w / 2, c - m * w / 2, cum(c); Q, U = [], []
        for a, za, b, zb in ((B, zt - .30, B, zt), (B, zt, A, zt), (A, zt, A, zt - .30)) if W.lo else ((B, zt - .30, B, zt - .008), (B, zt - .008, c - m * (w / 2 - .008), zt), (c - m * (w / 2 - .008), zt, c + m * (w / 2 - .008), zt), (c + m * (w / 2 - .008), zt, A, zt - .008), (A, zt - .008, A, zt - .30)):
            a, b = np.c_[a, za], np.c_[b, zb]; Q.append(np.stack([a[:-1], a[1:], b[1:], b[:-1]], 1)); U.append(np.stack([np.c_[s[:-1], a[:-1, 2]], np.c_[s[1:], a[1:, 2]], np.c_[s[1:], b[1:, 2] + .1], np.c_[s[:-1], b[:-1, 2] + .1]], 1))
        Q = np.concatenate(Q); k = np.tile(np.arange(len(c) - 1) // (1 if W.lo else 2) % 2, len(Q) // (len(c) - 1))
        for v, mat, col in ((0, "curb_white", (.50, .485, .45)), (1, "site_curb_dark", (.075, .073, .07))): SC("site/curbs", mat).quads(Q[k == v], np.concatenate(U)[k == v], np.r_[np.array(col) / paint.MEAN[mat], 1])
        for e, f in ((0, -1), (-1, 1)):
            r = np.array([np.r_[B[e], zt[e] - .3], np.r_[A[e], zt[e] - .3], np.r_[A[e], zt[e] - .008], np.r_[B[e], zt[e] - .008]]); r = r if f > 0 else r[::-1]; SC("site/curbs", "curb_white").quads(r[None], np.stack([r[:, 0] + r[:, 1], r[:, 2]], 1)[None], np.r_[np.array((.45, .43, .40)) / paint.MEAN["curb_white"], .8])
        n += len(Q) * 2
    return n


def hoses(W, SC):
    """brown watering lines that lie on the bare soil of the islands"""
    n = 0; col = np.array((.075, .048, .036)) / paint.MEAN["site_iron"]
    for name, head, pitch, bx in D.HOSES:
        g = unary_union([p for p, q, o, f in zip(W.polys, W.S, W.own, W.soft) if o and f and q["id"].split(".")[0].split("~")[0] == name]).buffer(-.16)
        if W.window: g = g.intersection(W.window)
        if g.is_empty: continue
        a, b = np.array(D.b([(bx[0], bx[1]), (bx[0] + math.sin(math.radians(head)), bx[1] + math.cos(math.radians(head)))])); d = unit(b - a); v = np.array([-d[1], d[0]]); corners = np.array(D.b([(bx[0], bx[1]), (bx[2], bx[1]), (bx[2], bx[3]), (bx[0], bx[3])])); g = g.intersection(Polygon(corners)); prepare(g); o = (corners - a) @ v; u = (corners - a) @ d
        for k, y in enumerate(np.arange(o.min(), o.max(), pitch)):
            t = np.arange(u.min(), u.max(), .45); c = a + np.outer(t, d) + np.outer(y + .10 * noise(t, np.full(len(t), k * 1.7), .32, 7) + .05 * noise(t, np.full(len(t), k * 2.9), 1.1, 8), v); m = contains_xy(g, c[:, 0], c[:, 1]) & (rnd(k, 0, 5) > .06); cut = np.flatnonzero(np.diff(m.astype(int))) + 1
            for q in np.split(np.arange(len(c)), cut):
                if len(q) < 3 or not m[q[0]]: continue
                p = c[q]; e = normals2(p)[0] * .010; z = W.mesh_z(p[:, 0], p[:, 1]); s = cum(p); A, T, B = np.c_[p + e, z - .002], np.c_[p, z + .014], np.c_[p - e, z - .002]; uv = lambda w0, w1: np.stack([np.c_[s[:-1], np.full(len(s) - 1, w0)], np.c_[s[1:], np.full(len(s) - 1, w0)], np.c_[s[1:], np.full(len(s) - 1, w1)], np.c_[s[:-1], np.full(len(s) - 1, w1)]], 1)
                K = SC("site/details", "site_iron")
                if float(W.plotd(*p[len(p) // 2])) > 30: k2 = np.r_[0:len(p) - 1:2, len(p) - 1]; A, B = A[k2] + [0, 0, .010], B[k2] + [0, 0, .010]; s = s[k2]; K.quads(np.stack([B[:-1], B[1:], A[1:], A[:-1]], 1), uv(0, .03), np.r_[col, .8]); n += 2 * (len(k2) - 1); continue      # further away a flat band
                K.quads(np.stack([B[:-1], B[1:], T[1:], T[:-1]], 1), uv(0, .015), np.r_[col, .8]); K.quads(np.stack([T[:-1], T[1:], A[1:], A[:-1]], 1), uv(.015, .03), np.r_[col, .8]); n += 4 * (len(p) - 1)
    return n
