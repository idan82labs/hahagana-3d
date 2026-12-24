"""Things that lie on the ground (build_ground.py): road markings, covers, drains, cracks, stones, bridge edges."""
import math

import numpy as np
import shapely
from shapely import contains_xy
from shapely.geometry import LineString, Point, Polygon

import build_ground_data as D
import build_ground_paint as paint
from build_ground_lib import cum, fbm, noise, normals2, poly_mesh, resample, rnd, smooth, unit

LIFT = dict(crack=.0022, dashed=.005, solid=.005, double=.005, stop=.0054, crosswalk=.0054, hatch=.0046, blocks=.0056, arrow=.0054, diamond=.0054)
COL = dict(white=np.array([.60, .593, .565]), yellow=np.array([.56, .335, .035])); MAT = dict(white="paint_white", yellow="paint_yellow")


class Surface:
    """height of the finished ground: what decals and loose things stand on"""
    def __init__(s, W): s.W = W

    def __call__(s, x, y):
        x, y = np.asarray(x, float), np.asarray(y, float); z = np.asarray(s.W.M.top_z(x, y)); k = s.W.M.index(x, y).reshape(x.shape); road = np.array([q["group"] == "road" for q in s.W.S] + [False])[k]; return z - .010 * (1 - smooth(.05, .45, s.W.near_curb(x, y, 2.0))) * road

    def road(s, x, y): x, y = np.asarray(x, float), np.asarray(y, float); return s.W.M.f["street"](x, y) - .010 * (1 - smooth(.05, .45, s.W.near_curb(x, y, 2.0)))


def stain_points(W):
    """oil spots: drips in the middle of the lanes, dense before the stop lines -> extra mesh points; fills W.stains (x, y, radius, strength)"""
    S = []
    for i, ((P, w), stops) in enumerate(zip(W.traffic.paths, W.traffic.stop)):
        c = resample(P, .5); s = cum(c); n = normals2(c)[0]
        for k in range(0, len(c), 3):
            p = .06; e = min([q - s[k] for q in stops if q - s[k] > -.5] or [99]); p = p + .55 * math.exp(-max(e, 0) / 7); r = rnd(k, i, 21)
            if r < p: S.append((*(c[k] + n[k] * (rnd(k, i, 22) - .5) * .9), .10 + .30 * rnd(k, i, 23) ** 2, .30 + .45 * rnd(k, i, 24)))
    S = np.array(S) if S else np.zeros((0, 4)); S = S[contains_xy(W.road.buffer(-.4), S[:, 0], S[:, 1])]; d = W.plotd(S[:, 0], S[:, 1]); S = S[d < 60]; W.stains = S; out = []
    for x, y, r, _ in S[W.plotd(S[:, 0], S[:, 1]) < 45]:
        a = rnd(int(x * 100), int(y * 100), 3) * 6.28; out.append(np.array([[x, y]] + [[x + r * f * math.cos(a + 6.2832 * j / m) * (.8 + .4 * rnd(j, int(x * 10), 5)), y + r * f * math.sin(a + 6.2832 * j / m) * (.8 + .4 * rnd(j, int(x * 10), 6))] for f, m in ((.5, 5), (1.05, 8)) for j in range(m)]))
    return out


def worn(W, x, y, base, amount=1.0):
    """albedo of road paint: asphalt shows through where tyres roll"""
    _, tr, ce, _, st = W.traffic(x, y); t = np.clip(amount * (.10 + .20 * tr + .22 * np.clip(fbm(x, y, 1.1, 3, 51), -.4, 1) + .16 * np.clip(fbm(x, y, .12, 2, 52), -1, 1)), 0, .72); d = np.exp(-W.near_curb(x, y, 1.0) / .25) * .25
    c = base[None] * (1 - t[:, None]) + np.array([.12, .115, .105])[None] * t[:, None]; return c * (1 - d[:, None]) + paint.DUST * d[:, None]


def ribbon(W, SC, c, w, color, lift, wear=1.0, node="site/markings", mat=None, col=None, ragged=.006, ends=True, off=0.0):
    """painted line along a polyline; borders slightly uneven"""
    c = np.asarray(c, float); n = normals2(c)[0]; k = np.arange(len(c)); s = cum(c); q = [int(c[0, 0] * 31), int(c[0, 1] * 37)]
    a = w / 2 + off + ragged * noise(c[:, 0], c[:, 1], 3.1, q[0] % 91); b = -w / 2 + off + ragged * noise(c[:, 0], c[:, 1], 3.3, q[1] % 83); L, R = c + n * a[:, None], c + n * b[:, None]
    P = np.stack([L, R], 1).reshape(-1, 2); i = np.arange(len(c) - 1) * 2; T = np.concatenate([np.c_[i, i + 1, i + 3], np.c_[i, i + 3, i + 2]]); decal(W, SC, P, T, color, lift, wear, node, mat, col)


def decal(W, SC, P, T, color, lift, wear=1.0, node="site/markings", mat=None, col=None):
    if W.window and not W.window.contains(Point(*P.mean(0))): return
    x, y = P.T; z = W.H.road(x, y) + lift; e = .05; nx = np.stack([W.M.f["street"](x - e, y) - W.M.f["street"](x + e, y), W.M.f["street"](x, y - e) - W.M.f["street"](x, y + e), np.full(len(x), 2 * e)], 1)
    mat = mat or MAT[color]; rgb = worn(W, x, y, COL[color], wear) if col is None else np.broadcast_to(np.asarray(col, float), (len(x), 3)); ao = np.ones(len(x)); SC(node, mat).add(np.c_[x, y, z], T, unit(nx), P, np.c_[rgb / paint.MEAN[mat], ao])


def step(W, p): return .55 if float(W.plotd(p[0], p[1])) < 40 else 1.1 if float(W.plotd(p[0], p[1])) < 80 else 2.5


def markings(W, SC):
    G = W.G["glyphs"]
    for m in W.G["markings"]:
        k, color = m["kind"], m["color"]
        if "quads" in m:
            for q in m["quads"]: bar(W, SC, np.array(q), color, LIFT.get(k, .005))
        elif "path" in m:
            P = np.array(m["path"], float)[:, :2]; w = m["w"]; h = step(W, P[len(P) // 2])
            if k == "dashed":
                s = cum(P); on, gap = m["dash"]; a = 0
                while a < s[-1] - .15:
                    b = min(a + on, s[-1]); t = np.unique(np.r_[np.linspace(a, b, max(2, int((b - a) / h) + 1)), s[(s > a + .05) & (s < b - .05)]]); ribbon(W, SC, np.c_[np.interp(t, s, P[:, 0]), np.interp(t, s, P[:, 1])], w, color, LIFT[k]); a += on + gap
            elif k == "double":
                for o in (-m["sep"] / 2, m["sep"] / 2): ribbon(W, SC, resample(P, h, True), w, color, LIFT[k], off=o)
            else: ribbon(W, SC, resample(P, h, True), w, color, LIFT.get(k, .005))
        else:
            g = np.array(G[k], float) * m.get("size", 1.0); a = math.radians(m["rot"]); g = np.c_[g[:, 0] * math.cos(a) - g[:, 1] * math.sin(a), g[:, 0] * math.sin(a) + g[:, 1] * math.cos(a)] + np.array(m["p"][:2]); V, T = poly_mesh(g, step=.45 if step(W, m["p"]) < 1 else 1.2); decal(W, SC, V, T, color, LIFT["arrow" if k.startswith("arrow") else k])


def bar(W, SC, q, color, lift):
    """four-sided bar (stripe of a crossing, stroke of a hatch), divided along its length"""
    e = np.hypot(*(np.roll(q, -1, 0) - q).T)
    if e[0] + e[2] < e[1] + e[3]: q = np.roll(q, -1, 0)
    L = max(np.hypot(*(q[1] - q[0])), np.hypot(*(q[2] - q[3]))); w = np.hypot(*(q[3] - q[0])); n = max(1, int(round(L / step(W, q[0])))); t = np.linspace(0, 1, n + 1)[:, None]; A, B = q[0] + (q[1] - q[0]) * t, q[3] + (q[2] - q[3]) * t; m = 3 if w > .4 and n > 2 else 2
    u = np.linspace(0, 1, m)[None, :, None]; P = A[:, None] * (1 - u) + B[:, None] * u; j = .010 * noise(P[..., 0], P[..., 1], 2.7, 33); d = unit(B - A)[:, None]; P = P + d * (j * np.array([1] + [0] * (m - 2) + [1])[None])[..., None]; i = np.arange((n + 1) * m).reshape(n + 1, m)
    T = np.concatenate([np.stack([i[:-1, :-1], i[1:, :-1], i[1:, 1:]], -1).reshape(-1, 3), np.stack([i[:-1, :-1], i[1:, 1:], i[:-1, 1:]], -1).reshape(-1, 3)]); P = P.reshape(-1, 2); a = P[T]
    if ((a[:, 1, 0] - a[:, 0, 0]) * (a[:, 2, 1] - a[:, 0, 1]) - (a[:, 1, 1] - a[:, 0, 1]) * (a[:, 2, 0] - a[:, 0, 0])).sum() < 0: T = T[:, ::-1]
    decal(W, SC, P, T, color, lift)


# ------------------------------------------------------------------------------------------------ covers, cracks
def disc(W, SC, p, r0, r1, z0, z1, mat, col, n=20, ao=(1, 1), node="site/details"):
    a = np.arange(n) * 2 * math.pi / n; c = np.c_[np.cos(a), np.sin(a)]; x, y = p; zc = float(W.H(np.array([x]), np.array([y]))[0]); B = SC(node, mat); col = np.asarray(col, float) / paint.MEAN[mat]
    if r0 <= 0: V = np.vstack([[x, y, zc + z1], np.c_[p + c * r1, np.full(n, zc + z1)]]); i = np.arange(n); T = np.c_[0 * i, 1 + i, 1 + (i + 1) % n]; B.add(V, T, [0, 0, 1], V[:, :2], np.r_[col, ao[0]]); return
    A, C = np.c_[p + c * r0, np.full(n, zc + z0)], np.c_[p + c * r1, np.full(n, zc + z1)]; i = np.arange(n); j = (i + 1) % n; B.quads(np.stack([A[i], C[i], C[j], A[j]], 1), np.stack([A[i][:, :2], C[i][:, :2], C[j][:, :2], A[j][:, :2]], 1), np.broadcast_to(np.stack([np.r_[col, ao[0]], np.r_[col, ao[1]], np.r_[col, ao[1]], np.r_[col, ao[0]]])[None], (n, 4, 4)))


def covers(W, SC):
    for e, n, r, k in D.COVERS:
        p = np.array(D.b([(e, n)])[0])
        if k == "concrete":
            c = (.36, .335, .29); disc(W, SC, p, r + .012, r + .012, .014, -.03, "site_concrete", np.array(c) * .8, ao=(1, .5)); disc(W, SC, p, r, r + .012, .024, .014, "site_concrete", c); disc(W, SC, p, r * .62 + .01, r, .024, .024, "site_concrete", c); disc(W, SC, p, r * .62, r * .62 + .01, .008, .024, "site_concrete", (.08, .07, .06), ao=(.4, .6)); disc(W, SC, p, 0, r * .62, 0, .021, "site_iron" if r > .5 else "site_concrete", (.09, .062, .045) if r > .5 else (.30, .28, .24))
        else:
            c = (.105, .070, .050); disc(W, SC, p, r + .07, r + .08, .010, -.02, "site_concrete", (.25, .235, .21), ao=(1, .5)); disc(W, SC, p, r + .008, r + .07, .010, .010, "site_iron", np.array(c) * .9); disc(W, SC, p, r, r + .008, .003, .010, "site_iron", (.03, .025, .02), ao=(.4, .6)); disc(W, SC, p, r * .8, r, .011, .009, "site_iron", c); disc(W, SC, p, r * .74, r * .8, .006, .011, "site_iron", np.array(c) * .7); disc(W, SC, p, 0, r * .74, 0, .010, "site_iron", c)


def cracks(W, SC):
    """bitumen joints between the paving strips of the road and wandering sealed cracks"""
    SEAL = (.030, .029, .028)
    for i, (P, w) in enumerate(W.traffic.paths[:len(W.G["lanes"])]):
        if rnd(i, 0, 61) > .62: continue
        c = resample(P, .8); n = normals2(c)[0]; o = (w / 2 - .22) * (1 if rnd(i, 1, 61) > .5 else -1); c = c + n * (o + .05 * noise(c[:, 0], c[:, 1], .35, 8))[:, None]; s = cum(c); a = rnd(i, 2, 61) * 6
        while a < s[-1] - 3:
            L = 4 + 16 * rnd(i, int(a * 10), 62); m = (s >= a) & (s <= a + L)
            if m.sum() > 3 and float(W.plotd(*c[m].mean(0))) < 75: ribbon(W, SC, c[m], .022, "white", LIFT["crack"], node="site/details", mat="site_asphalt", col=SEAL, ragged=.007)
            a += L + 2 + 9 * rnd(i, int(a * 10), 63)
    for i, (e, n, h, L, w) in enumerate(D.CRACKS):
        p = np.array(D.b([(e, n), (e + math.sin(math.radians(h)), n + math.cos(math.radians(h)))])); d = p[1] - p[0]; Q = [p[0]]; a = math.atan2(d[1], d[0])
        for k in range(int(L / .35)): b = a + .9 * float(noise(k * .35, i * 7.7, .9, 71)); Q.append(Q[-1] + .35 * np.array([math.cos(b), math.sin(b)]))
        Q = np.array(Q); m = contains_xy(W.road.buffer(-.15), Q[:, 0], Q[:, 1]); Q = Q[:np.argmin(m) if not m.all() else len(Q)]
        if len(Q) > 3: ribbon(W, SC, Q, w, "white", LIFT["crack"] + .0004 * (i % 3), node="site/details", mat="site_asphalt", col=SEAL, ragged=.012)


def stones(W, SC):
    """loose stones on natural ground near the building"""
    from build_ground import SOFT
    rng = np.random.default_rng(5); idx = [i for i, q in enumerate(W.S) if W.own[i] and q["kind"] in ("soil_dry", "scrub", "gravel", "grass_dry", "mulch")]; reg = shapely.unary_union([W.polys[i] for i in idx]).buffer(-.12); shapely.prepare(reg); x0, y0, x1, y1 = W.plot.bounds; p = np.c_[rng.uniform(x0 - 55, x1 + 55, 26000), rng.uniform(y0 - 60, y1 + 60, 26000)]; d = W.plotd(p[:, 0], p[:, 1]); m = contains_xy(reg, p[:, 0], p[:, 1]) & (rng.random(len(p)) < .16 * np.exp(-d / 28)) & (fbm(p[:, 0], p[:, 1], .22, 3, 81) > -.15); p = p[m][:900]
    phi = (1 + 5 ** .5) / 2; v = unit(np.array([[-1, phi, 0], [1, phi, 0], [-1, -phi, 0], [1, -phi, 0], [0, -1, phi], [0, 1, phi], [0, -1, -phi], [0, 1, -phi], [phi, 0, -1], [phi, 0, 1], [-phi, 0, -1], [-phi, 0, 1]], float)); f = np.array([[0, 11, 5], [0, 5, 1], [0, 1, 7], [0, 7, 10], [0, 10, 11], [1, 5, 9], [5, 11, 4], [11, 10, 2], [10, 7, 6], [7, 1, 8], [3, 9, 4], [3, 4, 2], [3, 2, 6], [3, 6, 8], [3, 8, 9], [4, 9, 5], [2, 4, 11], [6, 2, 10], [8, 6, 7], [9, 8, 1]])
    z = W.mesh_z(p) if hasattr(W, "mesh_z") else W.H(p[:, 0], p[:, 1]); B = SC("site/details", "site_gravel")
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


def build(W, SC): markings(W, SC); covers(W, SC); cracks(W, SC); stones(W, SC); bridge(W, SC)
