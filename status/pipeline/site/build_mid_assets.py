"""Things that stand on every second house: solar water heaters, split air conditioners, roof units, dishes, railing panels.
-> assets/furniture/mid_*.glb (LOD0-2) and data/furniture.d/site_mid.json;  python3 build_mid_assets.py ; node tools/merge-catalog.mjs
Asset frame: metres, z up, front +y, origin on the roof (or on the wall face for mid_ac: wall at y = 0, the unit in front of it)."""
import json, math

import numpy as np

from build_mid_lib import ROOT, Geo, lin, rgba, save

WHITE, GALV, GREY, BLACK = lin("#ecebe5"), lin("#a9adad"), lin("#8d9091"), lin("#1d2126")


def tube(g, a, b, r, seg, mat, c, caps=False, r1=None):
    """round bar between two points with smooth normals"""
    a, b = np.asarray(a, float), np.asarray(b, float); d = (b - a) / np.linalg.norm(b - a); e = np.cross(d, (0, 0, 1.)); e = np.array([1., 0, 0]) if e @ e < 1e-6 else e / np.linalg.norm(e); f = np.cross(d, e); r1 = r if r1 is None else r1; t = np.linspace(0, 2 * np.pi, seg + 1); n = np.cos(t)[:, None] * e + np.sin(t)[:, None] * f
    P = np.concatenate([a + n * r, b + n * r1]); k = seg + 1; I = [[i, i + 1, k + i + 1] for i in range(seg)] + [[i, k + i + 1, k + i] for i in range(seg)]; g.add(mat, P, np.concatenate([n, n]), None, c, I)
    if caps:
        for o, q, s in ((a, r, -1), (b, r1, 1)): g.add(mat, np.concatenate([[o], o + n[:-1] * q]), d * s, None, c, [[0, 1 + i, 1 + (i + 1) % seg] if s > 0 else [0, 1 + (i + 1) % seg, 1 + i] for i in range(seg)])


def tank(g, c, h, r, lod, col=WHITE):
    """standing white cylinder with domed ends"""
    seg = (18, 9, 5)[lod]; w = rgba(col, .95); lo = rgba(col * np.array([.9, .87, .82]), .6); x, y, z = c; t = np.linspace(0, 2 * np.pi, seg + 1); N = np.c_[np.cos(t), np.sin(t), 0 * t]; k = seg + 1
    P = np.concatenate([N * r + [x, y, z], N * r + [x, y, z + h]]); g.add("mid_paint", P, np.concatenate([N, N]), None, np.concatenate([np.tile(lo, (k, 1)), np.tile(w, (k, 1))]), [[i, i + 1, k + i + 1] for i in range(seg)] + [[i, k + i + 1, k + i] for i in range(seg)])
    rings = [(1, 0, 0), (.82, .1, .6), (0, .17, 1)] if lod == 0 else [(1, 0, .3), (0, .15, 1)]
    for (r0, z0, n0), (r1, z1, n1) in zip(rings, rings[1:]):
        m0, m1 = [np.c_[N[:, :2] * math.sqrt(1 - q * q), 0 * t + q] for q in (n0, n1)]; Q = np.concatenate([N * r * r0 + [x, y, z + h + z0], N * r * r1 + [x, y, z + h + z1]]); g.add("mid_paint", Q, np.concatenate([m0, m1]), None, w, [[i, i + 1, k + i + 1] for i in range(seg)] + ([[i, k + i + 1, k + i] for i in range(seg)] if r1 > 0 else []))
    if lod == 0:
        for q in (.12, .5, .88): tube(g, (x, y, z + h * q - .02), (x, y, z + h * q + .02), r + .008, seg, "mid_paint", rgba(GALV))


def collector(g, x0, x1, p0, p1, lod):
    """glazed collector between the lower edge p0 = (y, z) and the upper edge p1"""
    (y0, z0), (y1, z1) = p0, p1; d = np.array([y1 - y0, z1 - z0]); d /= np.hypot(*d); n = np.array([-d[1], d[0]]) * (1 if d[0] < 0 else -1); n = n if n[1] > 0 else -n; th = .09; fr, bk = rgba(GALV * .95), rgba(GREY * .5, .7); K = lambda x, p, o=0.: (x, p[0] + n[0] * o, p[1] + n[1] * o)
    g.quad("mid_paint", K(x1, p0, th), K(x0, p0, th), K(x0, p1, th), K(x1, p1, th), fr); m = .045; a, b = np.array(p0) + d * m, np.array(p1) - d * m; g.quad("window_dark", K(x1 - m, a, th + .006), K(x0 + m, a, th + .006), K(x0 + m, b, th + .006), K(x1 - m, b, th + .006), rgba([1, 1, 1]))
    if lod < 2: g.quad("mid_paint", K(x1, p0), K(x0, p0), K(x0, p0, th), K(x1, p0, th), fr); g.quad("mid_paint", K(x0, p1), K(x1, p1), K(x1, p1, th), K(x0, p1, th), fr); g.quad("mid_paint", K(x0, p0), K(x0, p1), K(x0, p1, th), K(x0, p0, th), fr); g.quad("mid_paint", K(x1, p1), K(x1, p0), K(x1, p0, th), K(x1, p1, th), fr)
    g.quad("mid_paint", K(x0, p0), K(x1, p0), K(x1, p1), K(x0, p1), bk)


def boiler(n):
    def make(lod):
        g = Geo(); w = 1.02; x = np.arange(n) * (w + .06) - (n - 1) * (w + .06) / 2; lo, hi = (.82, .22), (-.66, 1.52); L = [collector(g, q - w / 2, q + w / 2, lo, hi, lod) for q in x]; tank(g, (x[0] if n > 1 else 0, -1.02, .82), 1.22, .29, lod); q = rgba(GALV * .8, .8); X0, X1 = x[0] - w / 2 + .05, x[-1] + w / 2 - .05
        if lod < 2:
            t = .04; B = lambda a, b: g.bar(a, b, t, t, "mid_paint", q, 4 if lod == 0 else 3)
            for a in (X0, X1): B((a, -.62, 0), (a, -.62, 1.46)); B((a, .72, 0), (a, .72, .3)); B((a, .72, .04), (a, -.62, .04))
            c = x[0] if n > 1 else 0
            for a, b in ((-.24, -1.24), (.24, -1.24), (-.24, -.8), (.24, -.8)): B((c + a, b, 0), (c + a, b, .84))
            if lod == 0:
                B((X0, -.62, 1.44), (X1, -.62, 1.44)); B((c - .24, -1.24, .8), (c + .24, -1.24, .8)); B((c - .24, -.8, .8), (c + .24, -.8, .8)); tube(g, (c + .2, -.62, 1.56), (c + .2, -.86, 1.7), .02, 6, "mid_paint", rgba(BLACK * 2)); tube(g, (X1 - .1, .8, .26), (X1 - .1, -.9, .86), .02, 6, "mid_paint", rgba(BLACK * 2))
        return g
    return make


def tank_only(lod):
    g = Geo(); tank(g, (0, 0, .3), 1.22, .29, lod)
    if lod < 2:
        for a in (0, 2.1, 4.2): g.bar((.22 * math.cos(a), .22 * math.sin(a), -.35), (.22 * math.cos(a), .22 * math.sin(a), .32), .035, .035, "mid_paint", rgba(GALV * .8, .8), 4 if lod == 0 else 3)
    if lod == 0: tube(g, (0, .28, .42), (0, .62, .1), .02, 6, "mid_paint", rgba(BLACK * 2)); tube(g, (.1, .27, 1.3), (.1, .75, .15), .02, 6, "mid_paint", rgba(BLACK * 2))
    return g


def ac(lod):
    """outdoor unit 0.86 x 0.32 x 0.62 on two brackets, fan at the front"""
    g = Geo(); w, d, h, y0 = .43, .32, .62, .1; c, s = rgba(WHITE * .97), rgba(WHITE * .85, .9); g.quad("mid_paint", (w, y0 + d, .06), (-w, y0 + d, .06), (-w, y0 + d, h), (w, y0 + d, h), c); g.quad("mid_paint", (w, y0, .06), (w, y0 + d, .06), (w, y0 + d, h), (w, y0, h), s); g.quad("mid_paint", (-w, y0 + d, .06), (-w, y0, .06), (-w, y0, h), (-w, y0 + d, h), s); g.quad("mid_paint", (w, y0 + d, h), (-w, y0 + d, h), (-w, y0, h), (w, y0, h), rgba(WHITE)); g.quad("mid_paint", (-w, y0, .06), (w, y0, .06), (w, y0, h), (-w, y0, h), rgba(GREY * .6, .6))
    n = (20, 9, 0)[lod]; cx, cz, r, y = -.13, .34, .235, y0 + d
    if n:
        t = np.linspace(0, 2 * np.pi, n + 1)[:-1]; P = np.c_[cx - r * np.cos(t), 0 * t + y + .006, cz + r * np.sin(t)]; g.add("mid_paint", np.concatenate([[[cx, y + .006, cz]], P]), (0, 1, 0), None, rgba(BLACK * 1.6, .7), [[0, 1 + i, 1 + (i + 1) % n] for i in range(n)])
        for a in ([-.35, .35] if lod == 0 else []): g.box((a, .05 + d / 2, 0), (.04, d + .1, .05), "mid_paint", rgba(GALV * .8, .7), 0, "xXyYZz"); g.box((a, .015, -.28), (.04, .03, .3), "mid_paint", rgba(GALV * .8, .7), 0, "xXY")
        if lod == 0:
            for i in range(5): z = .16 + i * .09; q = math.sqrt(max(0, r * r - (z - cz) ** 2)); g.quad("mid_paint", (cx + q, y + .014, z), (cx - q, y + .014, z), (cx - q, y + .014, z + .012), (cx + q, y + .014, z + .012), rgba(WHITE * .8))
            for i in range(6): z = .14 + i * .07; g.quad("mid_paint", (.4, y + .004, z), (.17, y + .004, z), (.17, y + .004, z + .02), (.4, y + .004, z + .02), rgba(GREY * .7))
            tube(g, (w + .02, y0 + .08, .12), (w + .02, .02, .3), .022, 6, "mid_paint", rgba(WHITE * .8)); tube(g, (w + .02, .03, .28), (w + .02, .03, .95), .022, 6, "mid_paint", rgba(WHITE * .8))
    else: g.quad("mid_paint", (cx + r * .85, y + .01, cz - r * .85), (cx - r * .85, y + .01, cz - r * .85), (cx - r * .85, y + .01, cz + r * .85), (cx + r * .85, y + .01, cz + r * .85), rgba(BLACK * 2, .8))
    return g


def hvac(lod):
    """air handling unit 1.3 x 1.0 x 1.2: coil on the sides, two fans on top"""
    g = Geo(); x, y, h = .65, .5, 1.15; c = rgba(lin("#cfd0cb")); k = rgba(GREY * .45, .7); z0 = .12
    g.box((0, 0, z0), (2 * x, 2 * y, h), "mid_paint", dict(x=c, X=c, y=c, Y=c, Z=rgba(lin("#d9dad5")), z=c)); m = .07
    for f in (1, -1): Y = f * (y + .008); g.quad("mid_paint", (f * (x - m), Y, z0 + .1), (-f * (x - m), Y, z0 + .1), (-f * (x - m), Y, z0 + h - .22), (f * (x - m), Y, z0 + h - .22), k)
    g.quad("mid_paint", (x + .008, -y + m, z0 + .1), (x + .008, y - m, z0 + .1), (x + .008, y - m, z0 + h - .22), (x + .008, -y + m, z0 + h - .22), k); n = (18, 8, 0)[lod]; Z = z0 + h
    for cx in (-.31, .31):
        if n:
            tube(g, (cx, 0, Z), (cx, 0, Z + .13), .27, n, "mid_paint", rgba(GREY)); t = np.linspace(0, 2 * np.pi, n + 1)[:-1]; g.add("mid_paint", np.concatenate([[[cx, 0, Z + .1]], np.c_[cx + .26 * np.cos(t), .26 * np.sin(t), 0 * t + Z + .1]]), (0, 0, 1), None, rgba(BLACK * 1.4, .6), [[0, 1 + i, 1 + (i + 1) % n] for i in range(n)])
            if lod == 0: tube(g, (cx, 0, Z + .1), (cx, 0, Z + .125), .07, 10, "mid_paint", rgba(GREY), True)
        else: g.quad("mid_paint", (cx - .23, -.23, Z + .02), (cx + .23, -.23, Z + .02), (cx + .23, .23, Z + .02), (cx - .23, .23, Z + .02), rgba(BLACK * 2, .8))
    if lod < 2:
        for a in (-.55, .55): g.box((a, 0, 0), (.08, 2 * y, z0), "mid_paint", rgba(GALV * .6, .6), 0, "xXyY")
    return g


def dish(lod):
    """satellite dish 0.8 m on a pole"""
    g = Geo(); q = rgba(GALV * .8); n = (18, 9, 6)[lod]; tube(g, (0, 0, -.3), (0, 0, 1.05), .025, (8, 5, 3)[lod], "mid_paint", q); c = np.array([0, .12, 1.05]); el = math.radians(47); d = np.array([0, math.cos(el), math.sin(el)]); u = np.array([1., 0, 0]); v = np.cross(d, u); R = .41; t = np.linspace(0, 2 * np.pi, n + 1); rr = [0, .5, 1] if lod == 0 else [0, 1]; P, N = [], []
    for r in rr: P.append(c + d * (.14 * r * r) + (np.cos(t)[:, None] * u + np.sin(t)[:, None] * v) * r * R); m = d - (np.cos(t)[:, None] * u + np.sin(t)[:, None] * v) * .6 * r; N.append(m / np.linalg.norm(m, axis=1, keepdims=True))
    k = n + 1; I = [[j * k + i, (j + 1) * k + i, (j + 1) * k + i + 1] for j in range(len(rr) - 1) for i in range(n)] + [[j * k + i, (j + 1) * k + i + 1, j * k + i + 1] for j in range(1, len(rr) - 1) for i in range(n)]; P, N = np.concatenate(P), np.concatenate(N); I = np.array(I); g.add("mid_paint", P, N, None, rgba(WHITE * .92), I); g.add("mid_paint", P - d * .006, -N, None, rgba(WHITE * .7, .8), I[:, ::-1])
    if lod < 2: f = c + d * .5; g.bar(c - v * .36, f, .02, .02, "mid_paint", q, 4 if lod == 0 else 3); g.box((*(f - [0, .03, 0])[:2], f[2] - .03), (.06, .1, .06), "mid_paint", rgba(WHITE * .85))
    return g


def railing(mat, waves=False):
    """steel railing of the medians, one field of 2 m along x: posts at both ends (shared with the neighbours), double hand rail, pickets every 12 cm; waves = flat bars going up and down between the two rails.
    Single faces are seen from both sides (material flag two_sided)"""
    def make(lod):
        g = Geo(); c = rgba([1, 1, 1]); n, w = 17, .018
        for x in (-1, 1): g.box((x, 0, -.3), (.05, .05, 1.4), mat, c, 0, "xXyYZ" if lod < 2 else "xXyY")
        for z, h, d in ((1.02, .035, .045), (.86, .03, .035), (.08, .03, .035)): g.box((0, 0, z), (2, d, h), mat, c, 0, "yYZz" if lod < 2 else "yYZ" if z > 1 else "yY")
        for i in range(1, n):
            x = -1 + 2 * i / n
            if lod == 0: g.box((x, 0, .1), (w, w, .77), mat, c, 0, "xXyY")
            elif lod == 1: g.bar((x, 0, .1), (x, 0, .87), w, w, mat, c, 3)
            else: k = w * .6; g.quad(mat, (x + k, 0, .1), (x - k, 0, .1), (x - k, 0, .87), (x + k, 0, .87), c)
        for i in range(12 if waves and lod < 2 else 0): x0, x1 = -1 + i / 6, -1 + (i + 1) / 6; a, b = (.89, 1.01) if i % 2 else (1.01, .89); g.quad(mat, (x1, 0, b), (x0, 0, a), (x0, 0, a + .012), (x1, 0, b + .012), c)
        return g
    return make


def bridge_railing(lod):
    """railing on the parapets of the road bridge, one field of 2 m: wide posts, closed sheet below, lattice above"""
    g = Geo(); m, c = "mid_rail_green", rgba([1, 1, 1]); z0, z1, X = .48, .9, .94
    for x in (-1, 1): g.box((x, 0, -.25), (.14, .09, 1.2), m, c, 0, "xXyYZ")
    g.box((0, 0, .1), (2, .04, .38), m, c, 0, "yYZz" if lod < 2 else "yYZ"); g.box((0, 0, z1), (2, .05, .04), m, c, 0, "yYZz" if lod < 2 else "yYZ")
    p, w = ((.1, .012), (.2, .024), (.4, .048))[lod]; k = w * .71; H = z1 - z0; n = math.ceil((2 * X + H) / p)
    for i in range(n):
        x0 = -X - H + (i + .5) * p; a, b = max(x0, -X), min(x0 + H, X)
        if b - a > .03:
            for s in (1, -1): g.quad(m, (s * (b + k), 0, z0 + b - x0), (s * (a + k), 0, z0 + a - x0), (s * (a - k), 0, z0 + a - x0), (s * (b - k), 0, z0 + b - x0), c)
    return g


ASSETS = dict(
    mid_boiler_1=(boiler(1), "solar water heater for flat roofs: one collector tilted 41 degrees, white standing tank behind it; the collector looks to +y"),
    mid_boiler_2=(boiler(2), "the same with two collectors"),
    mid_tank=(tank_only, "white water tank on three legs, stands beside collectors that lie on roof tiles; legs reach 0.35 m below the origin"),
    mid_ac=(ac, "outdoor unit of a split air conditioner on brackets; wall face at y = 0, fan looks to +y; also stands on roofs"),
    mid_hvac=(hvac, "roof unit 1.3 x 1.0 x 1.4 m with two fans on top"),
    mid_dish=(dish, "satellite dish 0.82 m on a pole, looks to +y, 47 degrees up"),
    mid_railing=(railing("mid_rail_dark", True), "dark steel railing of the road medians, field of 2 m, posts 1.1 m high at both ends, 0.3 m below the ground; stretch w to the length of the field"),
    mid_railing_green=(bridge_railing, "dark green railing of the road bridge, field of 2 m, 0.95 m high, wide posts, closed sheet below, lattice above; stands on the parapet"),
    mid_railing_brown=(railing("mid_rail_brown"), "brown steel railing with pickets, field of 2 m, 1.1 m high"),
)

if __name__ == "__main__":
    out, rows = {}, []
    for k, (f, note) in ASSETS.items():
        L = [f(i) for i in range(3)]; [g.flush() for g in L]; P = np.concatenate([np.concatenate(q["p"]) for q in L[0].b.values()]); lo, hi = P.min(0), P.max(0); st = save(ROOT / f"assets/furniture/{k}.glb", [(f"LOD{i}", {}, g) for i, g in enumerate(L)])
        out[k] = dict(size=[round(float(v), 3) for v in (hi - lo)[:2]] + [round(float(hi[2]), 3)], lods=[g.count() for g in L], slots=[], **(dict(stretch="w") if "railing" in k else {}), materials=sorted(L[0].b), note=note); print(k, out[k]["size"], out[k]["lods"], st["mb"], "MB")
    (ROOT / "data/furniture.d/site_mid.json").write_text("{\n" + ",\n".join(json.dumps(k) + ": " + json.dumps(v) for k, v in out.items()) + "\n}\n")
