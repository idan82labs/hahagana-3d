"""Catalogue assets of the civic plots: things that stand there more than about six times -> assets/furniture/civic_*.glb + data/furniture.d/site_civic.json
front = +y, origin on the floor at the footprint centre (CONTRACT.md section 3.4)."""
import json, math, sys
from pathlib import Path
import numpy as np
from build_near_civic_lib import ROOT, Kit, Face, tidy, tube, rng

OUT = ROOT / "assets/furniture"; CAT = {}


def ring(p, mat, c, r0, r1, y, seg, col=(1, 1, 1, 1)):
    """flat ring in the xz plane, faces +y"""
    a = [2 * math.pi * i / seg for i in range(seg)]; P = lambda r: [(c[0] - r * math.cos(t), y, c[1] + r * math.sin(t)) for t in a]; o, i = P(r1), P(r0)
    for k in range(seg): j = (k + 1) % seg; p.quad(mat, o[k], o[j], i[j], i[k], color=col)


def disc(p, mat, c, r, y, seg, col=(1, 1, 1, 1), up=False):
    a = [2 * math.pi * i / seg for i in range(seg)]
    if up: P = [(c[0] + r * math.cos(t), c[1] + r * math.sin(t), y) for t in a]; n = (0, 0, 1.0)
    else: P = [(c[0] - r * math.cos(t), y, c[1] + r * math.sin(t)) for t in a]; n = (0, 1.0, 0)
    p.tris(mat, P, [(q[0], q[2]) for q in P], [[0, i, i + 1] for i in range(1, seg - 1)], np.tile(n, (seg, 1)), col)


def fan(p, c, r, y, lod):
    """axial fan behind a wire guard: dark throat, blades, rings"""
    seg = (20, 12, 8)[lod]; disc(p, "metal_black", c, r, y + .002, seg, (.8, .8, .8, .55))
    if lod == 0:
        for k in range(3):
            t = 2 * math.pi * k / 3 + .3; q = lambda rr, dt, yy: (c[0] - rr * math.cos(t + dt), yy, c[1] + rr * math.sin(t + dt)); p.quad("plastic_grey", q(.06, 0, y + .004), q(r * .92, -.05, y + .004), q(r * .92, .55, y + .006), q(.06, 1.1, y + .006), color=(.5, .5, .52, .7))
        for rr in (.35, .62, .86): ring(p, "civ_white", c, r * rr - .006, r * rr + .006, y + .012, seg)
        for k in range(8): t = math.pi * k / 4; d = np.array([math.cos(t), math.sin(t)]); e = np.array([-d[1], d[0]]) * .005; Q = [d * .05 + e, d * r + e, d * r - e, d * .05 - e]; p.quad("civ_white", *[(c[0] - a[0], y + .013, c[1] + a[1]) for a in Q])
    if lod < 2: ring(p, "civ_white", c, r * .97, r * 1.07, y + .014, seg); disc(p, "civ_white", c, r * .16, y + .016, 8 if lod else 12)


def ac(p, lod):
    """outdoor unit of a split air conditioner, 0.95 x 0.36 x 0.86"""
    W, D, H = .95, .34, .78; z = .08
    p.color = (.96, .96, .95, 1); p.box((0, 0, z), (W, D, H), "civ_white", 0, .012 if lod == 0 else 0, "xXyYzZ" if lod == 0 else "xXyYZ"); p.color = None
    fan(p, (-.13, z + H * .5), .3, D / 2, lod); f = Face((W / 2, -D / 2), (-W / 2, -D / 2)); b = Face((-W / 2, -D / 2), (W / 2, -D / 2))
    p.quad("civ_coil", (-W / 2 + .03, -D / 2 - .003, z + .05), (W / 2 - .2, -D / 2 - .003, z + .05), (W / 2 - .2, -D / 2 - .003, z + H - .05), (-W / 2 + .03, -D / 2 - .003, z + H - .05), color=(.9, .9, .9, .75))
    if lod == 2: return
    p.quad("civ_coil", (-W / 2 - .003, D / 2 - .04, z + .05), (-W / 2 - .003, -D / 2 + .02, z + .05), (-W / 2 - .003, -D / 2 + .02, z + H - .05), (-W / 2 - .003, D / 2 - .04, z + H - .05), color=(.9, .9, .9, .75))
    for x in (-.3, .3): p.box((x, 0, 0), (.05, D + .06, z), "steel_galv", 0, 0, "xXyYZ")
    p.quad("metal_black", (W / 2 - .195, D / 2 + .002, z + .02), (W / 2 - .2, D / 2 + .002, z + .02), (W / 2 - .2, D / 2 + .002, z + H - .02), (W / 2 - .195, D / 2 + .002, z + H - .02), color=(.7, .7, .7, .7))
    if lod: return
    n = 9
    for i in range(n): x = -W / 2 + .05 + (W - .27) * i / (n - 1); p.quad("civ_white", (x - .004, -D / 2 - .008, z + .05), (x + .004, -D / 2 - .008, z + .05), (x + .004, -D / 2 - .008, z + H - .05), (x - .004, -D / 2 - .008, z + H - .05))
    for i in range(5): y0 = z + .12 + i * .15; p.quad("civ_white", (-W / 2 + .03, -D / 2 - .009, y0), (W / 2 - .2, -D / 2 - .009, y0), (W / 2 - .2, -D / 2 - .009, y0 + .008), (-W / 2 + .03, -D / 2 - .009, y0 + .008))
    p.box((W / 2 + .02, -.05, z + .08), (.05, .12, .2), "civ_white", 0, .008)                                   # valve cover, pipes in white lagging
    for k, r in ((0, .02), (1, .014)): tube(p, [(W / 2 + .03, -.08 + .05 * k, z + .1), (W / 2 + .05, -.08 + .05 * k, .05), (W / 2 + .05, -D / 2 - .06, .035), (W / 2 - .2 + .1 * k, -D / 2 - .12, .03)], r, "plastic_white", 6)


def vrf(p, lod):
    """roof-top heat pump of a VRF system, 1.25 x 0.76 x 1.7, two axial fans on top"""
    W, D, H = 1.24, .75, 1.52; z = .12
    p.color = (.97, .97, .96, 1); p.box((0, 0, z), (W, D, H), "civ_white", 0, .012 if lod == 0 else 0, "xXyYZ"); p.color = None
    for sx in ((-1, 1) if lod < 2 else ()): p.box((sx * .45, 0, 0), (.1, D, z), "steel_galv", 0, 0, "xXyYZ")
    q = lambda s, x0, x1, z0, z1, m="civ_coil", c=(.95, .95, .95, .8), e=.004: p.quad(m, (x0 * s, s * (D / 2 + e), z0), (x1 * s, s * (D / 2 + e), z0), (x1 * s, s * (D / 2 + e), z1), (x0 * s, s * (D / 2 + e), z1), color=c)
    zc = z + .52                                                                                                # upper two thirds: coil behind a wire guard on three sides
    q(-1, -W / 2 + .05, W / 2 - .05, zc - .42, z + H - .1); q(1, W / 2 - .05, -W / 2 + .05, zc, z + H - .1)
    for s in (-1, 1): p.quad("civ_coil", *[(s * (W / 2 + .004), y * s, h) for y, h in ((-D / 2 + .05, zc - .42), (D / 2 - .05, zc - .42), (D / 2 - .05, z + H - .1), (-D / 2 + .05, z + H - .1))], color=(.95, .95, .95, .8))
    if lod == 0:
        for s in (-1, 1):
            for i in range(1, 12): x = -W / 2 + .05 + (W - .1) * i / 12; q(s, x + .003 * s * s, x - .003, zc, z + H - .1, "civ_white", (.75, .77, .75, 1), .008) if s > 0 else q(s, x - .003, x + .003, zc, z + H - .1, "civ_white", (.75, .77, .75, 1), .008)
            for i in range(1, 7): h = zc + (z + H - .1 - zc) * i / 7; (q(s, W / 2 - .05, -W / 2 + .05, h, h + .006, "civ_white", (.75, .77, .75, 1), .009) if s > 0 else q(s, -W / 2 + .05, W / 2 - .05, h, h + .006, "civ_white", (.75, .77, .75, 1), .009))
        q(1, .004, -.004, z + .02, zc, "metal_black", (.7, .7, .7, .7)); q(1, W / 2 - .02, -W / 2 + .02, zc - .012, zc - .006, "metal_black", (.7, .7, .7, .7))
    for x in (-.31, .31):
        s = (18, 12, 8)[lod]; h = z + H
        if lod < 2: p.cyl((x, 0), .29, h, h + .07, "civ_white", seg=s)
        disc(p, "metal_black", (x, 0), .27 if lod < 2 else .29, h + (.02 if lod < 2 else .012), s, (.8, .8, .8, .5), True)
        if lod == 0:
            for r in (.09, .16, .22, .28):
                a = [2 * math.pi * i / s for i in range(s)]
                for i in range(s): j = (i + 1) % s; g = lambda rr, t: (x + rr * math.cos(t), rr * math.sin(t), h + .072); p.quad("civ_white", g(r - .006, a[i]), g(r + .006, a[i]), g(r + .006, a[j]), g(r - .006, a[j]), color=(.8, .8, .8, 1))
            for k in range(4): t = math.pi * k / 4; p.beam((x - .29 * math.cos(t), -.29 * math.sin(t), h + .066), (x + .29 * math.cos(t), .29 * math.sin(t), h + .066), .01, .01, "civ_white")
        elif lod == 1: disc(p, "civ_white", (x, 0), .06, h + .045, 6, up=True)


MW, ML = 1.134, 2.278                                                         # 2.28 x 1.13 m half-cut module
def module(p, w, d, tilt, z0, lod, portrait):
    """solar module; rises from the low edge at +y (front, z0) to the back; texture shows one module per 1.148 x 1.722"""
    s, c = math.sin(math.radians(tilt)), math.cos(math.radians(tilt)); T = lambda x, y, h: (x, y * c + h * s, z0 + (d / 2 - y) * s + h * c)
    t = .034; q = lambda x0, y0, x1, y1, h: (T(x0, y0, h), T(x1, y0, h), T(x1, y1, h), T(x0, y1, h)); X, Y = w / 2, d / 2
    uv = [(0, 0), (1.148, 0), (1.148, 1.722), (0, 1.722)] if portrait else [(1.148, 0), (1.148, 1.722), (0, 1.722), (0, 0)]
    p.quad("solar_panel", *q(-X, -Y, X, Y, t), uv=uv)
    B = [(-X, -Y), (X, -Y), (X, Y), (-X, Y)]
    for a, b in zip(B, B[1:] + B[:1]): p.quad("alu_silver", T(*a, 0), T(*b, 0), T(*b, t), T(*a, t))
    if lod: return
    f = .011; e = .0025                                                       # frame lip on the glass
    for a, b, g, h in ((-X, -Y, X, -Y + f), (-X, Y - f, X, Y), (-X, -Y + f, -X + f, Y - f), (X - f, -Y + f, X, Y - f)): p.quad("alu_silver", *q(a, b, g, h, t + e))
    p.quad("alu_silver", *reversed(q(-X, -Y, X, Y, -.001)), color=(.5, .5, .5, .5))


def pv_flat(p, lod): module(p, ML, MW, 3, .0, lod, False)
def pv_t10(p, lod):
    module(p, MW, ML, 10, .12, lod, True)
    if lod < 2:
        for x in (-.36, .36):                                                 # rail, front foot and back leg on ballast blocks
            p.beam((x, ML / 2 * .97, .1), (x, -ML / 2 * .97, .1 + ML * .17), .04, .04, "alu_silver"); p.box((x, .85, 0), (.12, .3, .1), "concrete_light", 0, 0, "xXyYZ", ); p.box((x, -.85, 0), (.12, .3, .1), "concrete_light", 0, 0, "xXyYZ")
            if lod == 0: p.beam((x, -.85, .1), (x, -.85, .4), .035, .035, "alu_silver")


def picket(p, lod, W=2.0, H=1.9, mat="civ_picket", post=.06, bar=.02, n=16, z0=.08, spear=.09, rails=(.2, 1.62)):
    """steel picket field of a fence, posts at both ends shared with the neighbours"""
    bars = [(-W / 2 + W * (i + .5) / n) for i in range(n)]
    for x in bars:
        zt = H
        if lod == 2: p.quad(mat, (x + bar * .8, 0, z0), (x - bar * .8, 0, z0), (x - bar * .8, 0, zt), (x + bar * .8, 0, zt)); continue
        p.box((x, 0, z0), (bar, bar, zt - z0 - (.03 if lod == 0 else 0)), mat, 0, 0, "xXyY")
        if lod == 0:                                                          # pressed tip
            a, b, h = bar / 2, zt - .03, zt; R = [(x - a, -a, b), (x + a, -a, b), (x + a, a, b), (x - a, a, b)]
            for i in range(4): p.tris(mat, [R[i], R[(i + 1) % 4], (x, 0, h)], [(0, 0), (.02, 0), (.01, .03)])
    for h in rails: p.box((0, -.016, h), (W, .03, .045), mat, 0, 0, "yYZz" if lod < 2 else "yYZ")
    for x in (-W / 2, W / 2): p.box((x, 0, -.35), (post, post, H + .35), mat, 0, 0, "xXyYZ" if lod < 2 else "xXyY")


def rail(p, lod): picket(p, lod, 2.0, 1.0, "civ_rail_dark", .05, .016, 15, .1, 0, (.1, .95))


def scallop(p, lod, W=2.0, H=1.0):
    """dark guard rail with upright bars whose tops follow a hanging arc below the hand rail"""
    m = "civ_rail_dark"; n = 14; zb = .12
    for x in (-W / 2, W / 2): p.box((x, 0, -.35), (.06, .06, H + .39), m, 0, 0, "xXyYZ" if lod < 2 else "xXyY")
    p.box((0, 0, H - .04), (W, .05, .04), m, 0, 0, "yYZz" if lod < 2 else "yYZ"); p.box((0, 0, zb), (W, .04, .03), m, 0, 0, "yYZz" if lod < 2 else "yYZ"); arc = lambda x: H - .07 - .2 * (1 - (2 * x / W) ** 2)
    for i in range(n):
        x = -W / 2 + W * (i + .5) / n; zt = arc(x)
        if lod == 2: p.quad(m, (x + .012, 0, zb), (x - .012, 0, zb), (x - .012, 0, zt), (x + .012, 0, zt))
        else: p.box((x, 0, zb), (.016, .016, zt - zb), m, 0, 0, "xXyY")
    k = (12, 6, 4)[lod]
    for i in range(k): a, b = -W / 2 + W * i / k, -W / 2 + W * (i + 1) / k; p.beam((a, 0, arc(a)), (b, 0, arc(b)), .03, .025, m) if lod < 2 else p.quad(m, (b, .012, arc(b)), (a, .012, arc(a)), (a, .012, arc(a) + .025), (b, .012, arc(b) + .025))


# ---------------------------------------------------------------- rough limestone blocks of the dry-laid row
ROCKS = {"a": (1.30, .74, .82), "b": (1.02, .70, .78), "c": (.80, .66, .76), "d": (1.14, .68, .72), "e": (.68, .62, .68)}


def rock(p, lod, key):
    """split block with worn edges: rounded box, cut by random planes, roughened by two noises; every level samples the same shape"""
    size = np.array(ROCKS[key]) / 2; R = np.random.default_rng(411 + ord(key) * 7); n = (7, 4, 2)[lod]; T = R.uniform(-.09, .09, 4); G = [R.random((9, 9, 9)) for _ in range(3)]
    def noise(q, f, g):
        x = (np.asarray(q) * f + 37.3) % 8; i = x.astype(int); t = x - i; t = t * t * (3 - 2 * t); r = 0
        for a in (0, 1):
            for b in (0, 1):
                for c in (0, 1): r = r + G[g][i[:, 0] + a, i[:, 1] + b, i[:, 2] + c] * np.where(a, t[:, 0], 1 - t[:, 0]) * np.where(b, t[:, 1], 1 - t[:, 1]) * np.where(c, t[:, 2], 1 - t[:, 2])
        return r * 2 - 1
    cuts = []
    for _ in range(13):
        d = R.normal(size=3) * (1, 1, .8); d[np.argmax(abs(d))] *= 1.7; d /= np.linalg.norm(d); cuts.append((d, (abs(d) * size).sum() * R.uniform(.66, .88)))
    def radial(c):                                                            # distance of the surface along a ray from the middle: box and cutting planes, joined by a soft minimum (worn edges, nothing can fold over)
        q = c * size; u = q / np.linalg.norm(q, axis=1)[:, None]; w = ((abs(u / size) ** 10).sum(1)) ** 1.8
        for d, h in cuts: w = w + (np.clip(u @ d, 0, None) / h) ** 18
        r = w ** (-1 / 18); q = u * r[:, None]; return q * np.stack([1 + T[0] * q[:, 2] / size[2] + T[1] * q[:, 1] / size[1], 1 + T[2] * q[:, 2] / size[2] + T[3] * q[:, 0] / size[0], np.ones_like(r)], 1), u
    t = np.linspace(-1, 1, 15); X, Y = (k.ravel() for k in np.meshgrid(t, t)); E = np.ones_like(X); D = np.concatenate([np.stack(k, 1) for k in ((X, Y, E), (X, Y, -E), (E, X, Y), (-E, X, Y), (X, E, Y), (X, -E, Y))]); fit = size / abs(radial(D)[0]).max(0)
    def shape(c): q, u = radial(c); q = q * fit; return q + u * (.026 * noise(q, 3.1, 0) + .011 * noise(q, 8.3, 1))[:, None]
    g = np.linspace(-1, 1, n + 1); U, V = (a.ravel() for a in np.meshgrid(g, g, indexing="ij")); O = np.ones_like(U); F = [(i * (n + 1) + j, (i + 1) * (n + 1) + j, (i + 1) * (n + 1) + j + 1, i * (n + 1) + j + 1) for i in range(n) for j in range(n)]; F = np.array([t for a, b, c, d in F for t in ((a, b, c), (a, c, d))])
    side = [(np.stack([U, V, O], 1), 0), (np.stack([O, U, V], 1), 1), (np.stack([-O, -U, V], 1), 1), (np.stack([-U, O, V], 1), 2), (np.stack([U, -O, V], 1), 2)]; P, I, UV = [], [], []
    for c, k in side: q = shape(c); I.append(F + sum(map(len, P))); P.append(q); UV.append({0: q[:, [0, 1]], 1: q[:, [1, 2]], 2: q[:, [0, 2]]}[k] + (.31 * k + ord(key) * .17, .23 * k))
    P, I, UV = np.concatenate(P), np.concatenate(I), np.concatenate(UV); fn = np.cross(P[I[:, 1]] - P[I[:, 0]], P[I[:, 2]] - P[I[:, 0]]); un = fn / np.linalg.norm(fn, axis=1)[:, None]; near = {}
    for t, tri in enumerate(I):
        for v in tri: near.setdefault(tuple(np.round(P[v], 4)), []).append(t)
    N = np.array([[(lambda s: s / np.linalg.norm(s))(sum(fn[k] for k in near[tuple(np.round(P[v], 4))] if un[k] @ un[t] > .90)) for v in tri] for t, tri in enumerate(I)]).reshape(-1, 3)
    j = I.reshape(-1); P, UV = P[j], UV[j]; och, gry, dent = np.clip(noise(P, 1.7, 2) * 1.5 - .25 + R.uniform(-.25, .2), 0, 1), np.clip(noise(P, 2.6, 1) + P[:, 2] / size[2] * .35 - .25, 0, 1), noise(P, 3.1, 0)
    col = R.uniform(.9, 1) * (1 - och[:, None] * np.array([.05, .20, .36])) * (1 - gry[:, None] * np.array([.30, .29, .27])); ends = np.clip((abs(P[:, 0]) / size[0] - .72) / .28, 0, 1) * np.clip(1.15 - P[:, 2] / size[2], 0, 1)
    ao = np.clip(.42 + .58 * np.clip((P[:, 2] / size[2] + 1) / 1.35, 0, 1), 0, 1) * (1 - .4 * ends) * (.93 + .07 * dent); P = P + (0, 0, size[2]); p.tris("civ_boulder", P, UV, np.arange(len(P)).reshape(-1, 3), N, np.column_stack([np.clip(col, 0, 1), np.clip(ao, 0, 1)]))


LIST = {
    "civic_ac": (ac, "Split air conditioner, outdoor unit", "יחידת מזגן חיצונית", [.95, .36, .86], None, "fan side = front (+y), coil at the back"),
    "civic_vrf": (vrf, "VRF heat pump, roof unit", "יחידת VRF לגג", [1.25, .76, 1.71], None, "two fans on top"),
    "civic_pv": (pv_flat, "Solar module 2.28 x 1.13 m, 3 degrees", "פנל סולארי", [2.278, 1.134, .09], None, "lies in a field, long side along x, low edge at +y; z = underside of the low edge"),
    "civic_pv_t10": (pv_t10, "Solar module 1.13 x 2.28 m on a 10 degree frame", "פנל סולארי על מעמד", [1.134, 2.278, .56], None, "stands on ballast blocks, low edge at +y"),
    "civic_picket": (picket, "Steel picket fence, 2 m field, 1.9 m high", "גדר סורגים אפורה", [2.06, .06, 1.9], "w", "posts at both ends; stretch w to the length of the field"),
    "civic_rail": (rail, "Dark picket railing, 2 m field, 1 m high", "מעקה סורגים כהה", [2.05, .05, 1.0], "w", "posts at both ends"),
    "civic_rail_arc": (scallop, "Dark guard rail with hanging arcs, 2 m field", "מעקה כהה עם קשתות", [2.06, .06, 1.04], "w", "posts at both ends"),
    **{f"civic_rock_{k}": ((lambda p, l, k=k: rock(p, l, k)), f"Limestone block, {v[0]:.2f} m", "סלע גיר", list(v), None, "row of blocks along the slope; open underside, stands at least 0.1 m in the ground or on other blocks") for k, v in ROCKS.items()},
}


def build():
    for k, (fn, en, he, size, st, note) in LIST.items():
        kit = Kit()
        for l in range(3): fn(kit.part(f"LOD{l}"), l)
        tidy(kit); kit.save(OUT / f"{k}.glb", quiet=True); lods = [kit.parts[f"LOD{l}"].tri_count() for l in range(3)]; mats = sorted({m for q in kit.parts.values() for m in q.b})
        CAT[k] = {"name_en": en, "name_he": he, "group": "site", "size": size, "glb": f"assets/furniture/{k}.glb", "lods": lods, "slots": [], "stretch": st, "note": note, "materials": mats}; print(k, lods, f"{(OUT / f'{k}.glb').stat().st_size / 1e3:.0f} kB")
    (ROOT / "data/furniture.d/site_civic.json").write_text(json.dumps(CAT, ensure_ascii=False, indent=1))


if __name__ == "__main__": build()
