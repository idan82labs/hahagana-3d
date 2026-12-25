"""Things that lie on the ground (build_ground.py): road markings, covers, drains, cracks, stones, bridge edges."""
import math, sys

import numpy as np
import shapely
from shapely import contains_xy
from scipy.optimize import linprog
from scipy.spatial import cKDTree
from shapely.geometry import LineString, Point

import build_ground_data as D
import build_ground_drape as drape
import build_ground_paint as paint
import build_ground_paving as paving
import build_ground_wear as wear
from build_ground_lib import cum, fbm, noise, normals2, poly_mesh, resample, rnd, smooth, unit

LIFT = dict(dashed=.0064, solid=.0064, double=.0064, stop=.0066, crosswalk=.0066, hatch=.0064, blocks=.0068, arrow=.0066, diamond=.0066); UNDER = .0008       # heights above the road; yellow lies under white
COL = dict(white=np.array([.60, .593, .565]), yellow=np.array([.60, .385, .030])); MAT = dict(white="paint_white", yellow="paint_yellow")


class Surface:
    """height of the finished ground: what decals and loose things stand on"""
    def __init__(s, W): s.W = W

    def __call__(s, x, y):
        x, y = np.asarray(x, float), np.asarray(y, float); z = np.asarray(s.W.M.top_z(x, y)); k = s.W.M.index(x, y).reshape(x.shape); road = np.array([q["group"] == "road" for q in s.W.S] + [False])[k]; return z - .010 * (1 - smooth(.05, .45, s.W.near_curb(x, y, 2.0))) * road

    def road(s, x, y): x, y = np.asarray(x, float), np.asarray(y, float); return s.W.M.f["street"](x, y) - .010 * (1 - smooth(.05, .45, s.W.near_curb(x, y, 2.0)))


def stain_points(W):
    """oil spots: drips in the middle of the lanes, dense before the stop lines -> extra mesh points; fills W.stains (x, y, radius, strength)"""
    S = []
    if W.lo: W.stains = np.zeros((0, 4)); return []
    for i, ((P, w), stops) in enumerate(zip(W.traffic.paths, W.traffic.stop)):
        c = resample(P, .5); s = cum(c); n = normals2(c)[0]
        for k in range(0, len(c), 3):
            e = min([q - s[k] for q in stops if q - s[k] > -.5] or [99]); p = .08 + .70 * math.exp(-max(e, 0) / 13); r = rnd(k, i, 21)
            if r < p: S.append((*(c[k] + n[k] * (rnd(k, i, 22) - .5) * .9), .10 + .30 * rnd(k, i, 23) ** 2, .30 + .45 * rnd(k, i, 24)))
    S = np.array(S) if S else np.zeros((0, 4)); S = S[contains_xy(W.road.buffer(-.4), S[:, 0], S[:, 1])]; d = W.plotd(S[:, 0], S[:, 1]); S = S[d < 60]; W.stains = S; out = []
    for x, y, r, _ in S[W.plotd(S[:, 0], S[:, 1]) < 45]:
        a = rnd(int(x * 100), int(y * 100), 3) * 6.28; out.append(np.array([[x, y]] + [[x + r * f * math.cos(a + 6.2832 * j / m) * (.8 + .4 * rnd(j, int(x * 10), 5)), y + r * f * math.sin(a + 6.2832 * j / m) * (.8 + .4 * rnd(j, int(x * 10), 6))] for f, m in ((.5, 5), (1.05, 8)) for j in range(m)]))
    return out


def worn(W, x, y, base, amount=1.0):
    """albedo of road paint: asphalt shows through where tyres roll, rubber and dust on top"""
    _, film, _, _, _ = W.traffic(x, y); t = np.clip(amount * (.05 + .19 * film + .22 * np.clip(fbm(x, y, 1.1, 3, 51), -.4, 1) + .15 * np.clip(fbm(x, y, .12, 2, 52), -1, 1)), .02, .80); d = np.exp(-W.near_curb(x, y, 1.0) / .25) * .28
    c = base * (1 - t[:, None]) + np.array([.088, .085, .080])[None] * t[:, None]; return c * (1 - d[:, None]) + paint.SAND * d[:, None]


def ribbon(W, SC, c, w, color, lift, wear=1.0, node="site/markings", mat=None, col=None, ragged=.006, ends=True, off=0.0):
    """painted line along a polyline; borders slightly uneven"""
    c = np.asarray(c, float); q = [int(c[0, 0] * 31), int(c[0, 1] * 37)]
    for _ in range(2 if W.lo else 0):                                                                                   # long pieces follow a dip or a crest
        m = (c[1:] + c[:-1]) / 2; z = W.mesh_z(c[:, 0], c[:, 1]); i = np.flatnonzero((abs(W.mesh_z(m[:, 0], m[:, 1]) - (z[1:] + z[:-1]) / 2) > .010) & (np.hypot(*(c[1:] - c[:-1]).T) > 1)); c = np.insert(c, i + 1, m[i], 0)
    n = normals2(c)[0]; k = np.arange(len(c)); s = cum(c)
    a = w / 2 + off + ragged * noise(c[:, 0], c[:, 1], 3.1, q[0] % 91); b = -w / 2 + off + ragged * noise(c[:, 0], c[:, 1], 3.3, q[1] % 83); L, R = c + n * a[:, None], c + n * b[:, None]
    P = np.stack([L, R], 1).reshape(-1, 2); i = np.arange(len(c) - 1) * 2; T = np.concatenate([np.c_[i, i + 1, i + 3], np.c_[i, i + 3, i + 2]]); decal(W, SC, P, T, color, lift, wear, node, mat, col)


def decal(W, SC, P, T, color, lift, wear=1.0, node="site/markings", mat=None, col=None, tone=1.0, relative=False):
    """flat piece on the road; colours and heights of all pieces are worked out together in flush().  relative: col = factor on the colour of the ground below, or albedo + share of it"""
    P = np.asarray(P, float); T = np.asarray(T, np.int64)
    if W.window and not W.window.contains(Point(*P.mean(0))): return
    a, b, c = P[T[:, 0]], P[T[:, 1]], P[T[:, 2]]; A = (b[:, 0] - a[:, 0]) * (c[:, 1] - a[:, 1]) - (b[:, 1] - a[:, 1]) * (c[:, 0] - a[:, 0]); T = np.where((A < 0)[:, None], T[:, ::-1], T)[abs(A) > 1e-7]
    k = (node, mat or MAT[color]); D = W.decals.setdefault(k, dict(P=[], T=[], c=[], z=[], w=[], r=[], n=0)); D["P"].append(P); D["r"].append(np.full(len(P), contains_xy(W.driven, *P[T].mean(1).T).any())); D["T"].append(T + D["n"]); D["n"] += len(P); c = np.asarray(COL[color] * tone if col is None else col, float); mixed = relative and c.shape[-1] == 4; D["c"].append(np.broadcast_to(c[..., :3], (len(P), 3))); D["z"].append(np.full(len(P), lift - UNDER * (color == "yellow"))); D["w"].append(np.full(len(P), wear if col is None else 0.0) if not relative else -2 - c[:, 3] if mixed else np.full(len(P), -1.0))


def flush(W, SC):
    G = {}; z = W.G["zone"]; f = W.M.f["street"]; e = .05
    for k, D in W.decals.items():
        P, T, c, lift, w, r = (np.concatenate(D[q]) for q in ("P", "T", "c", "z", "w", "r")); P = np.c_[P[:, 0].clip(z[0], z[1]), P[:, 1].clip(z[2], z[3])]; lift = lift * (2 if W.lo else 1); h = W.mesh_z(*P.T); h[r] = W.road_z(*P[r].T)
        if not k[1].startswith("paint"): top = np.maximum(W.H.road(*P.T), h); h = np.minimum(top, h + .012) if W.lo else top
        G[k] = dict(P=P, T=T, c=c.astype(float), lift=lift, w=w, z=h + lift)
    drape.lay(W, G); A = np.concatenate([np.c_[D["P"], D["z"]][D["T"]] for k, D in G.items() if not k[1].startswith("paint")] or [np.zeros((0, 3, 3))]); W.wear = A, shapely.STRtree(shapely.polygons(A[:, [0, 1, 2, 0], :2]))
    for (node, mat), D in G.items():
        P, T, c, w = D["P"], D["T"], D["c"].copy(), D["w"]; u, j = np.unique(T, return_inverse=True); P, T, c, w, z = P[u], j.reshape(-1, 3), c[u], w[u], D["z"][u]; x, y = P.T; n = unit(np.stack([f(x - e, y) - f(x + e, y), f(x, y - e) - f(x, y + e), np.full(len(x), 2 * e)], 1)); m = w > 0
        if m.any(): c[m] = worn(W, x[m], y[m], c[m], w[m])
        if (w < 0).any():
            m = w < 0; g = W.mesh_z.color(x[m], y[m]); k = np.maximum(-2 - w[m], 0)[:, None]; q = c[m]; c[m] = np.where((w[m] <= -2)[:, None], g * (1 - k) + q * k, g * q)
        SC(node, mat).add(np.c_[x, y, z], T, n, P, np.c_[c / paint.MEAN[mat], np.ones(len(x))])


def step(W, p): return 6.0 if W.lo else .55 if float(W.plotd(p[0], p[1])) < 40 else 1.1 if float(W.plotd(p[0], p[1])) < 80 else 2.5


def markings(W, SC):
    G = W.G["glyphs"]
    for m in W.G["markings"]:
        k, color = m["kind"], m["color"]
        if "quads" in m:
            for i, q in enumerate(m["quads"]):
                q = np.array(q, float)
                if len(q) == 4 and k != "hatch": bar(W, SC, q, color, LIFT.get(k, .0064), old=k == "crosswalk", seed=i)
                else: V, T = poly_mesh(q, step=None if W.lo else min(step(W, q[0]), 1.5)); decal(W, SC, V, T, color, LIFT[k])
        elif "path" in m:
            P = np.array(m["path"], float)[:, :2]; w = m["w"]; h = step(W, P[len(P) // 2])
            if k == "dashed":
                s = cum(P); on, gap = m["dash"]; a = 0
                while a < s[-1] - .15:
                    b = min(a + on, s[-1]); t = np.unique(np.r_[np.linspace(a, b, max(2, int((b - a) / h) + 1)), s[(s > a + .05) & (s < b - .05)]]); ribbon(W, SC, np.c_[np.interp(t, s, P[:, 0]), np.interp(t, s, P[:, 1])], w, color, LIFT[k]); a += on + gap
            elif k == "double":
                for o in (-m["sep"] / 2, m["sep"] / 2): ribbon(W, SC, resample(P, h, True), w, color, LIFT[k], off=o)
            else: ribbon(W, SC, resample(P, h, True), w, color, LIFT.get(k, .0064))
        else:
            g = np.array(G[k], float) * m.get("size", 1.0); a = math.radians(m["rot"]); g = np.c_[g[:, 0] * math.cos(a) - g[:, 1] * math.sin(a), g[:, 0] * math.sin(a) + g[:, 1] * math.cos(a)] + np.array(m["p"][:2]); V, T = poly_mesh(g, step=None if W.lo else .45 if step(W, m["p"]) < 1 else 1.2); decal(W, SC, V, T, color, LIFT["arrow" if k.startswith("arrow") else k])


def bar(W, SC, q, color, lift, old=False, seed=0):
    """four-sided bar (stripe of a crossing), divided along its length; brushed ends, one half freshly painted, older paint peeps out below"""
    e = np.hypot(*(np.roll(q, -1, 0) - q).T)
    if e[0] + e[2] < e[1] + e[3]: q = np.roll(q, -1, 0)
    L = max(np.hypot(*(q[1] - q[0])), np.hypot(*(q[2] - q[3]))); w = np.hypot(*(q[3] - q[0])); near = float(W.plotd(*q[0])) < 62 and not W.lo; n = max(1, int(round(L / (.3 if near and L > 1 else step(W, q[0]))))); half = old and near
    if W.lo and n < 3:                                                                                                 # a long bar follows a dip or a crest
        a, b = (q[0] + q[3]) / 2, (q[1] + q[2]) / 2; z = W.mesh_z(*np.array([a, (a + b) / 2, b]).T); n = 3 if abs(z[1] - (z[0] + z[2]) / 2) > .012 else n
    t = np.linspace(0, 1, n + 1); u = np.array([0, .5, 1.0]) if w > .3 and near else np.array([0, 1.0]); jt = lambda a, k, f=2.7: a * noise(t * L * f + seed * 3.1, np.full(n + 1, k + seed * .7), 1, 33)
    A, B = q[0] + (q[1] - q[0]) * t[:, None], q[3] + (q[2] - q[3]) * t[:, None]; d = unit(B - A); a = .012 if near else .006; A, B = A + d * jt(a, 1.3)[:, None], B + d * jt(a, 5.9)[:, None]; P = A[:, None] * (1 - u[None, :, None]) + B[:, None] * u[None, :, None]; l = unit(q[1] - q[0]); P[0] -= l * (.012 * rnd(np.arange(len(u)), seed, 71))[:, None]; P[-1] += l * (.012 * rnd(np.arange(len(u)), seed, 72))[:, None]
    i = np.arange((n + 1) * len(u)).reshape(n + 1, len(u)); T = np.concatenate([np.stack([i[:-1, :-1], i[1:, :-1], i[1:, 1:]], -1).reshape(-1, 3), np.stack([i[:-1, :-1], i[1:, 1:], i[:-1, 1:]], -1).reshape(-1, 3)])
    if half:
        m = (np.clip(t, 0, 1) > .5) if seed % 2 else (t < .5); k = int(np.argmin(abs(t - .5))); cells = np.repeat(np.arange(n), len(u) - 1); fresh = np.r_[cells, cells] >= k
        for f, dz, br in ((fresh, 0.0, 1.0), (~fresh, 0.0, .86)): decal(W, SC, P.reshape(-1, 2), T[f], color, lift + dz, 1.0 if br == 1 else 1.6, tone=br)
        o = .025 + .03 * rnd(seed, 0, 73); g = q + np.array([-l * o - d[0] * o * .5, l * o - d[0] * o * .3, l * o * .6 + d[0] * o * .6, -l * o * .7 + d[0] * o]); tt = np.linspace(0, 1, max(2, n // 2) + 1)[:, None]; A, B = g[0] + (g[1] - g[0]) * tt, g[3] + (g[2] - g[3]) * tt; r = .02 * noise(tt[:, 0] * L * 3, np.full(len(tt), seed * 1.7), 1, 35)[:, None]; P = np.stack([A + d[0] * r, B - d[0] * r], 1).reshape(-1, 2); i = np.arange(len(tt) - 1) * 2; decal(W, SC, P, np.concatenate([np.c_[i, i + 2, i + 3], np.c_[i, i + 3, i + 1]]), color, lift - .0014, 3.2, tone=.8)
    else: decal(W, SC, P.reshape(-1, 2), T, color, lift)


# ------------------------------------------------------------------------------------------------ covers, cracks
class MeshHeight:
    """height (relief included) and colour of the finished mesh, or of the triangles in only"""
    def __init__(s, xyz, T, C=None, only=None):
        if only is not None: u, j = np.unique(T[only], return_inverse=True); xyz, T, C = xyz[u], j.reshape(-1, 3), C[only]
        s.X, s.T, s.C, s.t, s.v = xyz, T, C, cKDTree(xyz[T].mean(1)[:, :2]), cKDTree(xyz[:, :2])

    def find(s, x, y):
        """triangle (-1: none) and barycentric coordinates"""
        p = np.c_[np.ravel(x), np.ravel(y)]; _, k = s.t.query(p, k=48); f, w = np.full(len(p), -1), np.zeros((len(p), 3))
        for j in range(k.shape[1]):
            m = np.flatnonzero(f < 0)
            if not len(m): break
            a, b, c = (s.X[s.T[k[m, j], i]] for i in range(3)); d = (b[:, 0] - a[:, 0]) * (c[:, 1] - a[:, 1]) - (b[:, 1] - a[:, 1]) * (c[:, 0] - a[:, 0]); d = np.where(abs(d) < 1e-12, 1e-12, d); u = ((p[m, 0] - a[:, 0]) * (c[:, 1] - a[:, 1]) - (p[m, 1] - a[:, 1]) * (c[:, 0] - a[:, 0])) / d; v = ((b[:, 0] - a[:, 0]) * (p[m, 1] - a[:, 1]) - (b[:, 1] - a[:, 1]) * (p[m, 0] - a[:, 0])) / d; ok = (u > -1e-4) & (v > -1e-4) & (u + v < 1.0001); f[m[ok]] = k[m[ok], j]; w[m[ok]] = np.stack([1 - u - v, u, v], 1)[ok]
        return p, f, w

    def __call__(s, x, y): p, f, w = s.find(x, y); z = (s.X[s.T[f], 2] * w).sum(1); m = f < 0; z[m] = s.X[s.v.query(p[m])[1], 2] if m.any() else 0; return z.reshape(np.shape(x))

    def color(s, x, y):
        p, f, w = s.find(x, y); c = (s.C[f] * w[..., None]).sum(1); m = f < 0
        if m.any(): c[m] = s.C[s.t.query(p[m])[1]].mean(1)
        return c


class Plane:
    """slope of the ground below a cover: height of the middle, gradient; k = how much of the relief of the cover is left"""
    def __init__(s, z, g=(0, 0), k=1.0): s.z, s.g, s.k = float(z), np.asarray(g, float), k
    def __add__(s, d): return Plane(s.z + d, s.g, s.k)
    def __call__(s, q, d): return s.z + (d * s.k if d > 0 else d) + np.asarray(q) @ s.g


def top(W):
    """height of the ground with the rubber, oil and bitumen that lie on it"""
    A, tree = W.wear
    def f(x, y):
        z = np.array(W.mesh_z(x, y), float); i, j = tree.query(shapely.points(x, y), predicate="intersects"); a, b, c = A[j, 0], A[j, 1], A[j, 2]; d = (b[:, 0] - a[:, 0]) * (c[:, 1] - a[:, 1]) - (b[:, 1] - a[:, 1]) * (c[:, 0] - a[:, 0]); k = abs(d) > 1e-9; d = np.where(k, d, 1)
        u = ((x[i] - a[:, 0]) * (c[:, 1] - a[:, 1]) - (y[i] - a[:, 1]) * (c[:, 0] - a[:, 0])) / d; v = ((b[:, 0] - a[:, 0]) * (y[i] - a[:, 1]) - (b[:, 1] - a[:, 1]) * (x[i] - a[:, 0])) / d; np.maximum.at(z, i[k], (a[:, 2] + u * (b[:, 2] - a[:, 2]) + v * (c[:, 2] - a[:, 2]))[k]); return z
    return f


def rest(f, p, R, square=0):
    """plane that rests on the ground f within R around p: touches it from above, with the smallest mean gap"""
    a = np.arange(24) * math.pi / 12; q = np.concatenate([np.c_[np.cos(a), np.sin(a)] * R * t for t in np.linspace(0, 1, 9)])
    if square: q = np.c_[[v.ravel() for v in np.meshgrid(*[np.linspace(-R, R, 13)] * 2)]].T @ np.array([[math.cos(square), math.sin(square)], [-math.sin(square), math.cos(square)]])
    A = np.c_[q, np.ones(len(q))]; x = linprog(A.mean(0), -A, -f(p[0] + q[:, 0], p[1] + q[:, 1]), bounds=[(None, None)] * 3).x; return Plane(x[2], x[:2])


def disc(SC, p, zc, r0, r1, z0, z1, mat, col, n=20, ao=(1, 1), node="site/details"):
    """ring between two radii (r0 = 0: full disc) on the plane zc"""
    a = np.arange(n) * 2 * math.pi / n; c = np.c_[np.cos(a), np.sin(a)]; B = SC(node, mat); col = np.asarray(col, float) / paint.MEAN[mat]; i = np.arange(n); j = (i + 1) % n
    if r0 <= 0: V = np.vstack([[*p, zc(np.zeros(2), z1)], np.c_[p + c * r1, zc(c * r1, z1)]]); B.add(V, np.c_[0 * i, 1 + i, 1 + j], [0, 0, 1], V[:, :2], np.r_[col, ao[0]]); return
    A, C = np.c_[p + c * r0, zc(c * r0, z0)], np.c_[p + c * r1, zc(c * r1, z1)]; B.quads(np.stack([A[i], C[i], C[j], A[j]], 1), np.stack([A[i][:, :2], C[i][:, :2], C[j][:, :2], A[j][:, :2]], 1), np.broadcast_to(np.stack([np.r_[col, ao[0]], np.r_[col, ao[1]], np.r_[col, ao[1]], np.r_[col, ao[0]]])[None], (n, 4, 4)))


def lid(SC, p, zc, r, col, mat, n=20):
    """round lid with two rings and a dark gap around it"""
    c = np.array(col, float); G = lambda r0, r1, z0, z1, f=1.0, ao=(1, 1): disc(SC, p, zc, r0, r1, z0, z1, mat, c * f, n, ao)
    if n < 20: G(r, r + .012, .001, .010, .4, (.35, .6)); G(r * .80, r, .010, .010); G(r * .72, r * .80, .010, .010, .74); G(0, r * .72, 0, .010, 1.02); return
    G(r, r + .012, .001, .010, .4, (.35, .6)); G(r * .82, r, .010, .008); G(r * .76, r * .82, .005, .010, .72, (.7, .9)); G(r * .40, r * .76, .010, .010, 1.06); G(r * .34, r * .40, .005, .010, .72, (.7, .9)); G(0, r * .34, 0, .010, .96)


def frame(SC, p, zc, half, r, angle, col, node="site/details", mat="site_concrete"):
    """square concrete collar around a round opening"""
    a = math.radians(angle); R = np.array([[math.cos(a), -math.sin(a)], [math.sin(a), math.cos(a)]]); sq = np.array([[-1, -1], [1, -1], [1, 1], [-1, 1]]) * half; h = np.arange(20)[::-1] * 2 * math.pi / 20; V, T = poly_mesh(sq, [np.c_[np.cos(h), np.sin(h)] * (r + .012)]); V, sq = V @ R.T + p, sq @ R.T + p; c = np.r_[np.array(col) / paint.MEAN[mat], 1]; B = SC(node, mat); B.add(np.c_[V, zc(V - p, .010)], T, [0, 0, 1], V, c)
    q = np.roll(sq, -1, 0); f = lambda v, d: np.c_[v, zc(v - p, d)]; B.quads(np.stack([f(sq, -.03), f(q, -.03), f(q, .010), f(sq, .010)], 1), np.stack([sq, q, q, sq], 1), np.r_[c[:3] * .8, .7])


def covers(W, SC):
    conc, tint = np.array((.45, .425, .385)), dict(iron=(.200, .150, .125), rust=(.205, .128, .090), ring=(.185, .145, .125))
    for e, n, r, kind, half, ang in D.COVERS:
        p = np.array(D.b([(e, n)])[0])
        if W.window and not W.window.contains(Point(*p)): continue
        a = np.arange(8) * math.pi / 4; o = np.r_[0, np.cos(a) * r], np.r_[0, np.sin(a) * r]; z = W.mesh_z(p[0] + o[0], p[1] + o[1]); soil = W.soft[W.M.index(*p)[0]]; G = np.c_[o[0], o[1], np.ones(9)]; g = np.linalg.lstsq(G, z, rcond=None)[0]; g = g[:2] if kind != "shaft" else np.zeros(2); d = z - G[:, :2] @ g; zc = Plane((d.max() if kind == "shaft" else d.max() - .004 if soil else np.median(d)) + .002, g)      # covers lie in the slope, shaft heads stand level
        far = float(W.plotd(*p))
        if not (W.lo or soil or kind == "shaft"): zc = rest(top(W), p, half or r + (.108 if kind == "ring" else .02), math.radians(ang + 27.7) if half else 0) + (.005 if paving.near_laid(W, W.S[W.M.index(*p)[0]]) else 0); zc.k = .25      # in paving and asphalt they lie flush: 2.5 mm above it, among single stones as well
        if far > 55 or not W.close(*p): disc(SC, p, zc, 0, r, 0, .010, "site_concrete" if kind == "shaft" else "site_iron", conc * .9 if kind == "shaft" else tint[kind], 8 if W.lo else 12); continue
        m = 20 if far < 26 and not W.lo else 12
        if kind == "shaft":                                                                                    # concrete shaft head that stands a little out of the soil
            disc(SC, p, zc, r + .10, r + .11, .035, -.08, "site_concrete", conc * .72, m, ao=(1, .45)); disc(SC, p, zc, r + .012, r + .10, .040, .035, "site_concrete", conc, m); lid(SC, p, zc + .030, r, conc * .93, "site_concrete", m); continue
        if half: frame(SC, p, zc, half, r, ang + 27.7, (.375, .285, .245))                                      # headings of the picture: east = 0
        elif kind == "ring" or soil: disc(SC, p, zc, r + .10, r + .108, .009, -.05, "site_concrete", conc * .6, m, ao=(1, .5)); disc(SC, p, zc, r + .012, r + .10, .010, .009, "site_concrete", conc * (.78, .72, .69), m)
        else: disc(SC, p, zc, r + .012, r + .05, .010, -.01, "site_iron", np.array(tint[kind]) * .8, m, ao=(1, .6))
        lid(SC, p, zc, r, tint[kind], "site_iron", m)


def drains(W, SC):
    """gully grates in the gutter: (E, N) of the middle, length; they turn with the curb"""
    for e, n, L in D.DRAINS:
        p = np.array(D.b([(e, n)])[0])
        if W.window and not W.window.contains(Point(*p)): continue
        best = min(((np.hypot(*(resample(C["A"], .1) - p).T).min(), i) for i, C in enumerate(W.chains))); C = W.chains[best[1]]; q = resample(C["A"], .1); k = int(np.argmin(np.hypot(*(q - p).T))); t = unit(q[min(k + 2, len(q) - 1)] - q[max(k - 2, 0)]); nn = np.array([-t[1], t[0]]); o = q[k] - nn * .02; w = .36; f = lambda a, b: o + t * a - nn * b; zc = float(W.H.road(*o)) + .003; iron = np.array([.10, .088, .078]) / paint.MEAN["site_iron"]; B = SC("site/details", "site_iron")
        def rect(a0, a1, b0, b1, z, c, ao=1.0): v = np.array([f(a0, b1), f(a1, b1), f(a1, b0), f(a0, b0)]); B.quads(np.c_[v, np.full(4, zc + z)][None], v[None], np.r_[c, ao])
        if not W.close(*p): rect(-L / 2, L / 2, 0, w, .009, iron * .5, .8); continue
        rect(-L / 2, L / 2, 0, w, .0005, iron * .16, .4)
        for a0, a1, b0, b1 in ((-L / 2, L / 2, 0, .035), (-L / 2, L / 2, w - .035, w), (-L / 2, -L / 2 + .035, .035, w - .035), (L / 2 - .035, L / 2, .035, w - .035)): rect(a0, a1, b0, b1, .009, iron)
        m = int((L - .07) / .052)
        for i in range(m): a = -L / 2 + .035 + (i + .5) * (L - .07) / m; rect(a - .013, a + .013, .035, w - .035, .007, iron * 1.05)


def stones(W, SC):
    """loose stones on natural ground near the building"""
    rng = np.random.default_rng(5); idx = [i for i, q in enumerate(W.S) if W.own[i] and q["kind"] in ("soil_dry", "scrub", "gravel", "grass_dry", "mulch")]; reg = shapely.unary_union([W.polys[i] for i in idx]).buffer(-.12); shapely.prepare(reg); x0, y0, x1, y1 = W.plot.bounds; p = np.c_[rng.uniform(x0 - 55, x1 + 55, 26000), rng.uniform(y0 - 60, y1 + 60, 26000)]; d = W.plotd(p[:, 0], p[:, 1]); m = contains_xy(reg, p[:, 0], p[:, 1]) & (rng.random(len(p)) < .16 * np.exp(-d / 28)) & (fbm(p[:, 0], p[:, 1], .22, 3, 81) > -.15); p = p[m][:900]
    phi = (1 + 5 ** .5) / 2; v = unit(np.array([[-1, phi, 0], [1, phi, 0], [-1, -phi, 0], [1, -phi, 0], [0, -1, phi], [0, 1, phi], [0, -1, -phi], [0, 1, -phi], [phi, 0, -1], [phi, 0, 1], [-phi, 0, -1], [-phi, 0, 1]], float)); f = np.array([[0, 11, 5], [0, 5, 1], [0, 1, 7], [0, 7, 10], [0, 10, 11], [1, 5, 9], [5, 11, 4], [11, 10, 2], [10, 7, 6], [7, 1, 8], [3, 9, 4], [3, 4, 2], [3, 2, 6], [3, 6, 8], [3, 8, 9], [4, 9, 5], [2, 4, 11], [6, 2, 10], [8, 6, 7], [9, 8, 1]])
    z = W.mesh_z(p[:, 0], p[:, 1]); B = SC("site/details", "site_gravel")
    for i, (q, h) in enumerate(zip(p, z)):
        r = .018 + .07 * rng.random() ** 3; s = np.array([1, .8, .55]) * r * rng.uniform(.75, 1.25, 3); a = rng.random() * 6.28; V = v * s * rng.uniform(.8, 1.15, (12, 1)); V = np.c_[V[:, 0] * math.cos(a) - V[:, 1] * math.sin(a), V[:, 0] * math.sin(a) + V[:, 1] * math.cos(a), V[:, 2]] + [*q, h + s[2] * .35]; F = f[V[f][:, :, 2].max(1) > h - .004]; t = V[F]; n = unit(np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])); c = np.array([.44, .39, .31]) * rng.uniform(.7, 1.05); B.add(t.reshape(-1, 3), np.arange(len(F) * 3).reshape(-1, 3), np.repeat(n, 3, 0), t.reshape(-1, 3)[:, :2] + i, np.c_[np.broadcast_to(c / paint.MEAN["site_gravel"], (len(F) * 3, 3)), np.where(t.reshape(-1, 3)[:, 2] < h + .01, .55, 1)])


def bridge(W, SC):
    """edges of the deck, parapets, abutment and the ground below"""
    b = W.G["bridge"]; z = W.G["zone"]; clip = shapely.box(z[0], z[2], z[1], z[3]); node = "site/bridge"; SC(node, "concrete_fair", rt="self"); C = lambda c: np.r_[np.array(c) / paint.MEAN["concrete_fair"], 1]
    for p in b["parapets"]:
        g = LineString(p["path"]).intersection(clip)
        if g.is_empty: continue
        c = resample(np.array(g.coords), 1.5, True); n = normals2(c)[0]; w, h = p["w"], p["h"]; inner = n if p["id"].endswith("s") else n; zt = np.asarray(W.M.top_z(*(c - n * .0).T)); zt = np.where(np.isfinite(zt), zt, b["z_road"]); zd = np.interp(c[:, 0], c[np.argsort(c[:, 0]), 0], zt[np.argsort(c[:, 0])]); s = cum(c); zd = np.maximum(zd, np.asarray(W.M.f["street"](c[:, 0], c[:, 1])) + .1)
        sec = [(0, -b["deck_thickness"]), (0, h - .02), (.02, h), (w - .02, h), (w, h - .02), (w, -b["deck_thickness"])]; R = np.stack([np.c_[c + n * o, zd + v] for o, v in sec], 1); v = np.r_[0, np.cumsum([np.hypot(a[0] - d[0], a[1] - d[1]) for a, d in zip(sec, sec[1:])])]
        Q = np.stack([R[:-1, :-1], R[1:, :-1], R[1:, 1:], R[:-1, 1:]], 2).reshape(-1, 4, 3); U = np.stack([np.stack(np.broadcast_arrays(s[:-1, None], v[None, :-1]), -1), np.stack(np.broadcast_arrays(s[1:, None], v[None, :-1]), -1), np.stack(np.broadcast_arrays(s[1:, None], v[None, 1:]), -1), np.stack(np.broadcast_arrays(s[:-1, None], v[None, 1:]), -1)], 2).reshape(-1, 4, 2); SC(node, "concrete_fair").quads(Q, U, C((.40, .38, .34)))
        for e, f in ((0, 1), (-1, -1)): r = R[e]; i = np.arange(1, 5); SC(node, "concrete_fair").add(r, np.c_[0 * i, i + 1, i] if f < 0 else np.c_[0 * i, i, i + 1], np.r_[(c[0] - c[1]) if e == 0 else (c[-1] - c[-2]), 0], np.c_[r[:, 0] + r[:, 1], r[:, 2]], C((.36, .34, .30)))
    # underside of the deck, abutment, ground below
    N, S = (np.array(p["path"], float) for p in b["parapets"]); A = np.array(b["abutment"]["path"], float); xs = np.linspace(max(A[:, 0].max(), b["x0"]), z[1], 12); f = lambda P, x: np.interp(x, P[np.argsort(P[:, 0]), 0], P[np.argsort(P[:, 0]), 1]); yn, ys = f(N, xs) - .02, f(S, xs) + .02; zu = np.asarray(W.M.f["street"](xs, (yn + ys) / 2)) - b["deck_thickness"]
    Q = [[[xs[i], ys[i], zu[i]], [xs[i], yn[i], zu[i]], [xs[i + 1], yn[i + 1], zu[i + 1]], [xs[i + 1], ys[i + 1], zu[i + 1]]] for i in range(len(xs) - 1)]; Q = np.array(Q); SC(node, "concrete_fair").quads(Q, Q[..., :2], np.r_[C((.33, .31, .28))[:3], .45])
    ny = 9; t = np.linspace(-.12, 1.12, ny); X = np.repeat(xs[:, None], ny, 1); Y = ys[:, None] * (1 - t) + yn[:, None] * t; Z = np.asarray(W.M.f["terrain"](X, Y)) - .03; G = np.stack([X, Y, Z], -1); Q = np.stack([G[:-1, :-1], G[1:, :-1], G[1:, 1:], G[:-1, 1:]], 2).reshape(-1, 4, 3); SC("site/soil", "site_soil").quads(Q, Q[..., :2], np.r_[np.array([.32, .26, .185]) / paint.MEAN["site_soil"], .6])
    a = resample(A[A[:, 1].argsort()], 1.5, True); zt = np.asarray(W.M.f["street"](a[:, 0], a[:, 1])) - .02; zb = np.asarray(W.M.f["terrain"](a[:, 0], a[:, 1])) - .3; Q = np.stack([np.c_[a[1:], zb[1:]], np.c_[a[1:], zt[1:]], np.c_[a[:-1], zt[:-1]], np.c_[a[:-1], zb[:-1]]], 1); n = np.cross(Q[0, 1] - Q[0, 0], Q[0, 2] - Q[0, 0]); Q = Q if n[0] > 0 else Q[:, ::-1]; SC(node, "concrete_fair").quads(Q, np.stack([Q[..., 1], Q[..., 2]], -1), np.r_[C((.36, .335, .30))[:3], .8])


def build(W, SC):
    W.decals = {}; markings(W, SC)
    (wear.seals if W.lo else wear.build)(sys.modules[__name__], W, SC)
    flush(W, SC); covers(W, SC); drains(W, SC); paving.build(W, SC)
    if not W.lo: stones(W, SC)
    if not W.window: bridge(W, SC)
