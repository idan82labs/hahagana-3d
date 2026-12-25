"""Small branches of every species, modelled leaf by leaf and photographed into card pictures (cache/cell/<name>.npz).
usage: python3 twigs.py [name-prefix …]        + python3 twigs.py sheet out.jpg [prefix …]"""
import math, sys
import cv2
import numpy as np
from common import *
from twigkit import LEAVES, Twig, at, bleed, curve, leafkind, photograph, save

leafkind("ficus", .62, .60, "#43662b", "#5b8037", "#88a262", "#97ad69", rough=.34, trans=.75, nv=9, vs=.22, mid=.055, tip=.45, spots=.35)
leafkind("ficus_new", .62, .60, "#86a63f", "#a0b954", "#a9bd74", "#c3d08c", rough=.32, trans=1.0, nv=9, vs=.2, mid=.055, tip=.45)
leafkind("olive", .50, .60, "#7b8a5f", "#949f78", "#c6ccb6", "#b4bb98", rough=.48, trans=.45, nv=1, vs=0, mid=.12, spots=.25)
leafkind("carob", .46, .40, "#384e32", "#486141", "#7a8a6c", "#748c56", rough=.33, trans=.6, nv=6, vs=.16, mid=.05, notch=.03, spots=.12)
leafkind("carob_new", .46, .40, "#506d3e", "#627f48", "#83966a", "#8aa062", rough=.30, trans=.75, nv=6, vs=.16, mid=.05, notch=.03)
leafkind("euc", .40, .95, "#7c9155", "#9aa869", "#8a9d66", "#bdb27a", rough=.45, trans=.75, nv=11, vs=.16, mid=.10, slope=.5, spots=.5, spotcol="#9a5f3a")
leafkind("street", .58, .78, "#6a9437", "#86ad47", "#a6bf78", "#bcd088", rough=.46, trans=1.0, nv=8, vs=.3, mid=.055, tip=.3, spots=.2)
CELLS = {}


def cell(name, ppm, **k):
    def deco(f): CELLS[name] = dict(f=f, ppm=ppm, **k); return f
    return deco


def sd(d, ang, s, lift=0.0):
    """direction that leaves d by ang degrees to the side s (+1 right, -1 left) in the card plane, lifted towards the viewer"""
    d = np.asarray(d, float); p = np.array([d[1], -d[0], 0]) * s; a = math.radians(ang); return unit(d * math.cos(a) + unit(p) * math.sin(a) + np.array([0, 0, lift]))


def tone(r, lo, hi, warm=.05): g = r.uniform(lo, hi); w = r.normal() * warm; return np.array([g * (1 + w), g, g * (1 - 1.5 * w)])


def leafy(T, pts, kind, step, L, W, ang=50, t0=.08, arr="alt", tilt=.4, curl=(.15, .5), fold=(.2, .5), side=0.0, stalk=.10, tuft=3, shrink=.2, bright=(.82, 1.12), flat=.55, flip=0.0, dirs=None, grav=0.0, new=None):
    """leaves along a shoot: alternate, opposite or spiral"""
    r = T.r; tot = np.linalg.norm(np.diff(pts, axis=0), axis=1).sum(); n = max(1, int(tot * (1 - t0) / step))
    for i in range(n + tuft):
        end = i >= n; t = 1.0 if end else t0 + (1 - t0) * (i + r.uniform(.2, .8)) / n; p, d = at(pts, t); q = 2 if arr == "opp" and not end else 1
        for j in range(q):
            s = (1 if (i + j) % 2 else -1); f = i * 2.39996 + r.normal() * .3 if arr == "spiral" else (0 if s > 0 else math.pi) + r.normal() * .45; X, Y, Z = ortho(d, UP); a = math.radians((ang if not end else ang * r.uniform(.1, .8)) * r.uniform(.8, 1.2)); dd = unit(Y * math.cos(a) + (X * math.cos(f) + Z * math.sin(f) * flat) * math.sin(a) + np.array([0, grav, 0]))
            up = unit(UP + r.normal(size=3) * tilt); up = -up if r.random() < flip else up; g = L * r.uniform(.78, 1.15) * (1 - shrink * t) * (.75 if end else 1); k = new if new and (end or t > .86) and r.random() < .7 else kind
            T.leaf(k, p, dd, up, g, W * g / L * r.uniform(.9, 1.1), curl=r.uniform(*curl), fold=r.uniform(*fold), twist=r.normal() * .25, side=side * r.uniform(.5, 1.3) * (1 if r.random() < .5 else -1), tint=tone(r, *bright), stalk=stalk * g)


def ramify(T, L, n, side_len, ang=(38, 55), t=(.12, .88), bend=(.0, .0, .0), wob=.22, r0=.0035, r1=.0012, col="#7f7355", col2="#8d9458", lift=.35, taper=.55, alt=True, sub=0, d0=(0, 1, .05)):
    """main stem with side shoots -> list of polylines (first = main)"""
    r = T.r; m = curve((0, 0, 0), d0, L, bend, 10, wob, r); T.tube(m, r0, r1, col, 6, col2); out = [m]
    for i in range(n):
        q = t[0] + (t[1] - t[0]) * (i + r.uniform(.25, .75)) / n; p, d = at(m, q); s = (1 if i % 2 else -1) if alt else r.choice((-1, 1)); l = side_len * (1 - taper * q) * r.uniform(.8, 1.2); c = curve(p, sd(d, r.uniform(*ang), s, r.normal() * lift), l, (0, .35, 0), 7, wob, r); T.tube(c, r0 * .55, r1 * .8, col, 5, col2); out.append(c)
        for j in range(sub): p2, d2 = at(c, r.uniform(.25, .75)); c2 = curve(p2, sd(d2, r.uniform(*ang), 1 if j % 2 else -1, r.normal() * lift), l * .5, (0, .3, 0), 5, wob, r); T.tube(c2, r0 * .4, r1 * .7, col, 4, col2); out.append(c2)
    return out


def ball(T, c, rad, col, bump=.12, seg=9, squash=1.0):
    r = T.r; a = np.arange(seg) / seg * 2 * math.pi; b = np.linspace(0, math.pi, 6); D = np.stack([np.sin(b)[:, None] * np.cos(a), np.sin(b)[:, None] * np.sin(a), np.cos(b)[:, None] * np.ones(seg) * squash], -1); D = D * (1 + bump * r.normal(size=(6, seg, 1))); F = [q for i in range(5) for j in range(seg) for x, y in [(i * seg + j, i * seg + (j + 1) % seg)] for q in ((x, x + seg, y + seg), (x, y + seg, y))]
    T.add((np.asarray(c, float) + D * rad).reshape(-1, 3), unit(D).reshape(-1, 3), np.zeros((6 * seg, 2)), hexlin(col) * (1 + r.normal(size=(6 * seg, 1)) * .16), 0, F)


# ------------------------------------------------------------------ broad leaves
for _i, (_L, _n, _s) in enumerate(((.40, 7, .20), (.36, 6, .22), (.27, 6, .17))):
    @cell(f"ficus{_i}", 900)
    def _(T, L=_L, n=_n, s=_s, i=_i):
        for c in ramify(T, L, n, s, bend=(.25 * (-1) ** i, 0, .1)): leafy(T, c, "ficus", .019, .070, .032, ang=52, tuft=4, new="ficus_new", tilt=.42)

for _i, (_L, _n, _s) in enumerate(((.46, 9, .21), (.40, 7, .23), (.32, 7, .18))):
    @cell(f"olive{_i}", 900)
    def _(T, L=_L, n=_n, s=_s, i=_i):
        for c in ramify(T, L, n, s, ang=(30, 48), bend=(.4 * (-1) ** i, 0, .1), wob=.3, r0=.003, r1=.0009, col="#8d8a76", col2="#a3a88a"): leafy(T, c, "olive", .0155, .055, .0118, ang=42, arr="opp", tuft=3, tilt=.65, curl=(-.1, .4), fold=(.05, .3), flip=.24, stalk=.05, shrink=.3, flat=.8)

def carob_leaf(T, p, d, l, g, kind="carob", vee=0.0):
    """pinnate leaf without an end leaflet; vee = how far its two rows of leaflets are folded up (+) or hang (-)"""
    r = T.r; q = curve(p, d, l, (0, .25, 0), 7, .12, r); T.tube(q, .0014, .0008, "#6d5b3a", 4, "#788046"); k = int(r.integers(3, 6))
    for e in range(k):
        u = .28 + .72 * (e + .5) / k; a, b = at(q, u)
        for w in (-1, 1): T.leaf(kind, a, sd(b, r.uniform(55, 74), w, vee + r.normal() * .3), unit(UP + r.normal(size=3) * .5), r.uniform(.036, .050) * (1 - .15 * abs(u - .6)), r.uniform(.024, .030), curl=r.uniform(0, .7), fold=r.uniform(.10, .55), wave=.02, tint=g * r.uniform(.83, 1.17), stalk=.002, ny=6)


# fixed windows: balcony and roof plants use the same atlas, no picture may move in it
for _i, _w in enumerate(((-.26504, -.004452, .211223, .4508), (-.286041, -.004514, .16089, .41045), (-.251255, -.004484, .219852, .442664))):
    @cell(f"carob{_i}", 860, win=_w, back=.0, ao_albedo=.10, rim=.80, bump=1.3)
    def _(T, i=_i):
        r = T.r; young = rng_of("carob young", i); S = ramify(T, (.34, .30, .27)[i], (3, 3, 2)[i], (.19, .20, .20)[i], ang=(34, 60), t=(.2, .8), bend=(.35 * (-1) ** i, 0, 0), r0=.0045, r1=.0016, col="#64543f", col2="#75683f", lift=.6, taper=.35)
        for c in S:
            n = max(3, int(np.linalg.norm(np.diff(c, axis=0), axis=1).sum() / .050))
            for j in range(n + 1): t = min(1, .22 + .78 * (j + .5) / n); p, d = at(c, t); new = t > .8 and young.random() < .2; carob_leaf(T, p, sd(d, r.uniform(38, 72) * (1 if j < n else .3), 1 if j % 2 else -1, r.normal() * .6 + .1), r.uniform(.11, .17) * (1 - .15 * t) * (.8 if new else 1), tone(r, .76, 1.12), "carob_new" if new else "carob", young.uniform(-.35, .65))


for _i in range(3):
    @cell(f"street{_i}", 860)
    def _(T, i=_i):
        for c in ramify(T, (.42, .36, .30)[i], (7, 7, 6)[i], (.21, .22, .19)[i], bend=(.3 * (-1) ** i, 0, 0), r0=.003, col="#76684e", col2="#8a8f58"): leafy(T, c, "street", .021, .058, .030, ang=56, tuft=3, tilt=.45, curl=(.1, .5), stalk=.15)

for _i in range(3):
    @cell(f"euc{_i}", 640)
    def _(T, i=_i):
        for c in ramify(T, (.62, .54, .46)[i], (8, 7, 7)[i], (.34, .32, .26)[i], ang=(18, 42), t=(.05, .8), bend=(.25 * (-1) ** i, .2, 0), r0=.0032, r1=.001, col="#93704f", col2="#a98a52", lift=.4, sub=1): leafy(T, c, "euc", .034, .145, .0185, ang=30, arr="spiral", tuft=3, tilt=.9, curl=(-.15, .45), fold=(.0, .25), side=.10, stalk=.12, flat=.9, shrink=.25, grav=.35, bright=(.78, 1.15))


for _i in range(2):
    @cell(f"eucb{_i}", 430)
    def _(T, i=_i):
        for c in ramify(T, (1.15, 1.0)[i], (11, 10)[i], (.62, .58)[i], ang=(20, 46), t=(.04, .86), bend=(.3 * (-1) ** i, .2, 0), r0=.006, r1=.0012, col="#93704f", col2="#a98a52", lift=.5, sub=3): leafy(T, c, "euc", .036, .150, .0190, ang=30, arr="spiral", tuft=3, tilt=.9, curl=(-.15, .45), fold=(.0, .25), side=.10, stalk=.12, flat=.9, shrink=.25, grav=.35, bright=(.72, 1.15))


# ------------------------------------------------------------------ feathers
def jac_leaf(T, base, d, L, up=UP, g=1.0, n=15):
    r = T.r; m = curve(base, d, L, (0, .15, -.45), 12, .10, r); T.tube(m, .0018, .0006, "#7f8f45", 4, "#8fa04c"); P, D, U_, Ln, C = [], [], [], [], []
    for j in range(n):
        t = .16 + .84 * (j + .5) / n; p, dd = at(m, t); l = L * .24 * math.sin(math.pi * (.16 + .74 * t) ** .85) ** .8
        for s in (-1, 1):
            q = curve(p, sd(dd, r.uniform(58, 74) - 22 * t, s, r.normal() * .15), l, (0, .25, -.2), 5, .06, r); T.tube(q, .0006, .0004, "#8a9a48", 3); k = max(4, int(l / .0044))
            for e in range(k):
                u = (e + .6) / k; a, b = at(q, u)
                for w in (-1, 1): P.append(a); D.append(sd(b, 58, w, r.normal() * .2)); U_.append(unit(up + r.normal(size=3) * .35)); Ln.append(.0092 * (1 - .45 * u ** 3))
    c = hexlin("#7fae3c") * g; T.blades(P, D, U_, Ln, .0036, c, seg=2, var=.10, taper=.9)


@cell("jac0", 900)
def _(T): jac_leaf(T, (0, 0, 0), (0, 1, .12), .42)
@cell("jac1", 700)
def _(T):
    r = T.r; T.tube(curve((0, 0, 0), (0, 1, 0), .13, (0, 0, 0), 5, .1, r), .006, .004, "#7d705c", 6, "#7f8248")
    for j in range(9): a = (j - 4) * 21 + r.normal() * 7; jac_leaf(T, (0, .06 + .065 * r.random(), 0), (math.sin(math.radians(a)), math.cos(math.radians(a)), r.uniform(-.1, .5)), r.uniform(.34, .43) * (1 - .10 * abs(j - 4) / 4), g=r.uniform(.85, 1.1), n=13)
@cell("jac2", 700)
def _(T):
    r = T.r; T.tube(curve((0, 0, 0), (0, 1, 0), .20, (.1, 0, 0), 5, .2, r), .005, .003, "#7d705c", 6, "#7f8248")
    for j in range(7): a = (-1) ** j * (24 + 8 * j) * r.uniform(.8, 1.1) if j < 6 else 0; jac_leaf(T, (0, .05 + .025 * j, 0), (math.sin(math.radians(a)), math.cos(math.radians(a)), r.uniform(-.1, .45)), r.uniform(.30, .38), g=r.uniform(.82, 1.12), n=13)


def spray(T, base, d, L, col, w0=.0024, dens=1.0, plane=UP, arch=(0, 0, 0), wide=.36):
    """cypress: cord-like shoots, three times branched"""
    r = T.r; m = curve(base, d, L, arch, 12, .15, r); T.tube(m, .0018, .0008, "#6e5a41", 5, col); P, D, Ln = [], [], []; n = int(L / .0085 * dens)
    for j in range(n):
        t = .06 + .94 * (j + .5) / n; p, dd = at(m, t); l = L * wide * (math.sin(math.pi * min(1, .25 + .70 * t)) ** .7) * r.uniform(.6, 1.15) + .012; f = j * 2.4 + r.normal() * .4; X, Y, Z = ortho(dd, plane); a = math.radians(r.uniform(28, 48)); q = curve(p, unit(Y * math.cos(a) + (X * math.cos(f) + Z * math.sin(f) * .75) * math.sin(a)), l, unit(dd) * .5, 6, .16, r); T.tube(q, .0013, .0007, col, 4, noise=.15); k = max(3, int(l / .0052 * dens))
        for e in range(k):
            u = .10 + .9 * (e + .5) / k; a_, b = at(q, u); X2, Y2, Z2 = ortho(b, plane); g = e * 2.6 + r.normal() * .5; ln = (.026 * (1 - .55 * u) + .008) * r.uniform(.7, 1.25); h = math.radians(r.uniform(25, 45)); dv = unit(Y2 * math.cos(h) + (X2 * math.cos(g) + Z2 * math.sin(g) * .8) * math.sin(h)); P.append(a_); D.append(dv); Ln.append(ln)
            for s in range(2): h2 = h * r.uniform(.2, 1.7); P.append(a_ + dv * ln * r.uniform(.25, .75)); D.append(unit(dv + (X2 * math.cos(g + 2 * s + 1) + Z2 * math.sin(g + 2 * s + 1)) * .55)); Ln.append(ln * .5)
    P, D, Ln = np.array(P), np.array(D), np.array(Ln); T.blades(P, D, unit(np.array([0, 0, 1.]) + r.normal(size=P.shape) * .5), Ln, w0, col * (1 + .35 * smoothstep(.0, 1., Ln / Ln.max())[:, None] * np.array([1.0, 1.1, .5])), seg=2, var=.16, taper=.9)


for _i, _L in enumerate((.42, .36, .30)):
    @cell(f"cypress{_i}", 900)
    def _(T, L=_L, i=_i):
        c = hexlin("#4f6b38"); spray(T, (0, 0, 0), (0, 1, .05), L, c, arch=(.35 * (-1) ** i, 0, 0))
        for j in range(4): a = (-1) ** j * T.r.uniform(18, 34); spray(T, (0, L * (.05 + .13 * j), 0), (math.sin(math.radians(a)), math.cos(math.radians(a)), T.r.normal() * .3), L * (.62 - .06 * j), c * T.r.uniform(.85, 1.15), dens=.8)
for _i, _L in enumerate((.62, .54)):
    @cell(f"cypold{_i}", 620)
    def _(T, L=_L, i=_i):
        r = T.r; c = hexlin("#66774c"); m = curve((0, 0, 0), (0, 1, .05), L * .86, (.5 * (-1) ** i, 0, .1), 10, .3, r); T.tube(m, .007, .002, "#7a6a55", 6)
        for j in range(12): t = .10 + .9 * (j + .5) / 12; p, d = at(m, t); spray(T, p, sd(d, r.uniform(28, 58) * (1 - .4 * t), (-1) ** j, r.normal() * .4 + .1), L * r.uniform(.30, .42) * (1 - .3 * t), c * r.uniform(.82, 1.18), w0=.0034, dens=.72, arch=(0, .5, 0), wide=.42)
        for _ in range(9): p, d = at(m, r.uniform(.15, .85)); q = p + np.array([r.normal() * .022, r.normal() * .02, r.uniform(.012, .03)]); T.tube([p, (p + q) / 2, q], .0022, .0018, "#7a6a55", 4); ball(T, q, r.uniform(.011, .016), "#8a7a62", .10)


def needles(T, pts, t0, n, L, col, w=.0016, ang=(22, 62)):
    r = T.r; P, D = [], []
    for i in range(n):
        t = t0 + (1 - t0) * (i / n) ** .8; p, d = at(pts, t); X, Y, Z = ortho(d, UP); f = r.uniform(0, 6.283); a = math.radians(r.uniform(*ang) * (1.05 - .55 * t))
        for k in range(2): b = a + r.normal() * .06; g = f + (k - .5) * .25; P.append(p); D.append(unit(Y * math.cos(b) + (X * math.cos(g) + Z * math.sin(g)) * math.sin(b)))
    n2 = len(P); T.blades(P, D, unit(np.array([0, 0, 1.]) + r.normal(size=(n2, 3)) * .4), L * r.uniform(.75, 1.15, n2), w, col, bend=r.normal(size=(n2, 3)) * .06, seg=3, var=.16, taper=.45)


def puff(T, p, d, R, n, c, w, per=34):
    """needle tuft: shoots in all directions of the front half, long thin needles with air between them"""
    r = T.r; X, Y, Z = ortho(unit(d), UP)
    for i in range(n):
        a = math.acos(1 - (i + .5) / n * 1.05); f = i * 2.39996 + r.normal() * .35; q = curve(p, unit(Y * math.cos(a) + (X * math.cos(f) + Z * math.sin(f) * .8) * math.sin(a)), R * r.uniform(.42, .74) * (1 - .14 * a), (0, .3, .1), 5, .25, r); T.tube(q, .0022, .0014, "#a08a5c", 4, "#a8a25e"); needles(T, q, .16, per, R * r.uniform(.42, .58), c * r.uniform(.76, 1.18), w=w, ang=(26, 72))


# fixed windows: the places in the atlas must not move
for _i, _w in enumerate(((-.21, -.0446, .238, .4035), (-.2655, -.0508, .2097, .3599), (-.1842, -.0048, .2058, .3622))):
    @cell(f"pine{_i}", 820, win=_w)
    def _(T, i=_i):
        r = T.r; c = hexlin("#8fa658"); m = curve((0, 0, 0), (0, 1, .05), (.20, .17, .16)[i], (.3 * (-1) ** i, 0, 0), 6, .2, r); T.tube(m, .0042, .0024, "#8a7355", 5, "#a08a5c"); puff(T, m[-1], (.1 * (-1) ** i, 1, .25), .20, 8, c, .0017)
        for j in range((3, 2, 2)[i]): p, d = at(m, r.uniform(.2, .6)); s = (-1) ** j; q = curve(p, sd(d, r.uniform(46, 72), s, r.normal() * .3), r.uniform(.08, .13), (0, .3, 0), 4, .2, r); T.tube(q, .003, .002, "#8a7355", 4); puff(T, q[-1], q[-1] - q[-2], .165, 6, c * r.uniform(.85, 1.1), .0017)
        if i == 1: ball(T, m[2] + np.array([.012, 0, .03]), .021, "#8c6a48", .10)


for _i, _w in enumerate(((-.2817, -.0053, .3354, .7368), (-.4079, -.0049, .3575, .8057))):
    @cell(f"pineb{_i}", 470, win=_w)
    def _(T, i=_i):
        r = T.r; c = hexlin("#8fa658"); S = ramify(T, (.58, .56)[i], (7, 7)[i], (.27, .30)[i], ang=(34, 62), t=(.18, .9), r0=.008, r1=.0026, col="#8a7355", col2="#a08a5c", lift=.6, sub=1, wob=.3)
        for q in S: puff(T, q[-1], q[-1] - q[-2], .17, 6, c * r.uniform(.78, 1.14), .0024, 30)


# ------------------------------------------------------------------ blossom (Judas tree): flowers sit directly on the bare wood
def flower(T, p, d, s, col):
    r = T.r; X, Y, Z = ortho(d, unit(r.normal(size=3))); T.tube([p, p + Y * s * .5], .0006, .0005, "#8a3f6a", 3); b = p + Y * s * .5
    for a, l, w, q in ((0, 1.0, .95, .75), (75, .85, .62, .5), (-75, .85, .62, .5), (150, .8, .5, .25), (-150, .8, .5, .25)): g = math.radians(a); T.petal(b, Y * q + (Z * math.cos(g) + X * math.sin(g)) * .8, Y, s * l, s * w, col * r.uniform(.9, 1.1), col * np.array([1.12, 1.25, 1.12]), curl=r.uniform(.2, .9), cup=.35)


for _i in range(3):
    @cell(f"blossom{_i}", 1000)
    def _(T, i=_i):
        r = T.r; S = ramify(T, (.44, .38, .30)[i], (5, 5, 4)[i], (.21, .20, .17)[i], ang=(30, 52), bend=(.35 * (-1) ** i, 0, 0), wob=.35, r0=.0045, r1=.0014, col="#5c4a42", col2="#7a5a52", lift=.4); a, b = hexlin("#d06fb4"), hexlin("#e49ccf")
        for c in S:
            l = np.linalg.norm(np.diff(c, axis=0), axis=1).sum(); n = int(l / .017)
            for j in range(n):
                p, d = at(c, .06 + .94 * (j + r.random()) / n)
                for _ in range(r.integers(3, 6)): f = r.uniform(0, 6.283); X, Y, Z = ortho(d, UP); g = unit(X * math.cos(f) + Z * math.sin(f) + Y * r.normal() * .5); flower(T, p + g * .003, g, r.uniform(.010, .0145), a + (b - a) * r.random())
                if r.random() < .10: T.leaf("ficus_new", p, sd(d, r.uniform(30, 70), r.choice((-1, 1)), .3), unit(UP + r.normal(size=3) * .5), .028, .026, stalk=.02, tint=(1.0, .85, .8))


# ------------------------------------------------------------------ palms
def feather(T, L, n, half, w, col, col2, ang=(66, 24), t0=.14, zt=.30, rach="#a7a55c", limp=0.0, base=.016, spine=True, jit=.08, brown=0.0):
    r = T.r; m = curve((0, 0, 0), (0, 1, 0), L, (0, 0, 0), 24, .015, r); T.tube(m, base, .002, rach, 6, "#9aa552", noise=.05); P, D, U_, Ln, W_, B = [], [], [], [], [], []
    for j in range(n):
        t = t0 + (1 - t0) * ((j + .5) / n); p, d = at(m, t); q = (t - t0) / (1 - t0); l = half * (np.interp(q, [0, .06, .2, .45, .8, 1], [.28, .55, .88, 1, .82, .52]) if spine else np.interp(q, [0, .1, .4, .8, 1], [.6, .9, 1, .85, .5]))
        for s in (-1, 1): a = np.interp(q, [0, 1], ang) + r.normal() * 5; dd = sd(d, a, s, zt * ((-1) ** (j // 2)) * r.uniform(.3, 1.2)); P.append(p + np.array([s * base * .4 * (1 - q), 0, .002])); D.append(dd); U_.append(unit(UP + np.array([-s * .25, 0, 0]) + r.normal(size=3) * .22)); Ln.append(l * r.uniform(1 - jit, 1 + jit)); W_.append(w * (.6 + .4 * min(1, q * 6)) * (1 - .35 * q)); B.append((0, -limp * r.uniform(.6, 1.3), -limp * .3))
    n2 = len(P); c = col + (col2 - col) * r.random((n2, 1)); T.blades(P, D, U_, Ln, W_, c, bend=B, seg=5, var=.10, taper=.42)
    if brown: P, D = np.array(P), unit(D); k = r.random(n2) < brown; T.blades((P + D * np.array(Ln)[:, None] * .86)[k], D[k], np.array(U_)[k], np.array(Ln)[k] * .16, np.array(W_)[k] * .5, hexlin("#a58a55"), seg=2)
    T.blades(m[1:-1], np.tile([0, 1., 0], (len(m) - 2, 1)), UP, L / 23, .006, hexlin("#c3bd78"), seg=1)


@cell("date0", 440, win=(-.36, -.02, .36, 3.62))
def _(T): feather(T, 3.45, 92, .40, .027, hexlin("#7f9160"), hexlin("#93a16e"), brown=.10)
@cell("date1", 440, win=(-.36, -.02, .36, 3.62))
def _(T): feather(T, 3.40, 84, .41, .028, hexlin("#74885a"), hexlin("#a0a874"), ang=(60, 20), zt=.5, jit=.14, brown=.18)
@cell("date_dead", 300, win=(-.30, -.02, .30, 3.0))
def _(T): feather(T, 2.8, 70, .36, .020, hexlin("#a88c5c"), hexlin("#7f6644"), ang=(38, 14), zt=.6, limp=-.25, rach="#94784c", jit=.25)
@cell("syag0", 360, win=(-.44, -.02, .44, 2.9))
def _(T):
    for k in range(2): feather(T, 2.75, 95, .46, .026, hexlin("#6d9440"), hexlin("#88a850"), ang=(80, 32), zt=.9, limp=.45, base=.013, spine=False, jit=.2, brown=.08)


def fan(T, R, n, spread, col, col2, split=.46, droop=.25, w=1.0, tips="#b59a5e", thread=26, hub="#b5b060"):
    """costapalmate leaf: pleated segments joined to `split`, then free"""
    r = T.r
    for j in range(n):
        a = math.radians((j + .5) / n * 2 * spread - spread) + r.normal() * .010; l = R * (1 - .22 * (abs(a) / math.radians(spread)) ** 2.2) * r.uniform(.94, 1.04); d = np.array([math.sin(a), math.cos(a), 0]); X = np.array([d[1], -d[0], 0]); t = np.linspace(0, 1, 13); hw = math.radians(spread) / n * 1.06; q = np.minimum(t, split) * l * math.tan(hw) * np.where(t < split, 1, np.maximum(0, 1 - (np.maximum(0, t - split) / (1 - split)) ** 1.25)) * w; sag = r.normal() * .05
        z = -.10 * l * t ** 2 + .05 * (-1) ** j * np.maximum(0, t - split) * l * r.uniform(0, 2); side = np.maximum(0, t - split) ** 2 * l * sag * 4; m = d * (t * l)[:, None] + X * side[:, None] + UP * z[:, None]; ridge = q * .55; P = np.stack([m - X * q[:, None] - UP * ridge[:, None] * .5, m + UP * ridge[:, None] * .5, m + X * q[:, None] - UP * ridge[:, None] * .5], 1); N = np.stack([unit(UP - X * .75), UP, unit(UP + X * .75)]) * np.ones((13, 1, 1)); g = r.uniform(.86, 1.12); c = (col + (col2 - col) * r.random()) * g; C = c * (1 + .25 * np.exp(-(t / .12) ** 2))[:, None]; C = C + (hexlin(tips) - C) * (smoothstep(.90, 1.0, t) * r.uniform(.3, 1))[:, None]
        C = np.repeat(C[:, None], 3, 1) * np.array([.94, 1.22, .94])[None, :, None]; F = [v for i in range(12) for k in (0, 1) for b in [i * 3 + k] for v in ((b, b + 1, b + 4), (b, b + 4, b + 3))]; T.add(P.reshape(-1, 3), N.reshape(-1, 3), np.stack(np.broadcast_arrays(np.array([-1., 0, 1])[None], t[:, None]), -1).reshape(-1, 2), C.reshape(-1, 3), 1, F)
        if thread and r.random() < thread / n: p = d * l * r.uniform(split, .8); T.tube(curve(p, d + X * r.normal() * .6, r.uniform(.08, .22), (0, -1.2, 0), 6, .5, r), .0011, .0008, "#d8cfae", 3)
    ball(T, (0, .0, .004), .018, hub, .05)


@cell("wash0", 430)
def _(T): fan(T, .82, 44, 118, hexlin("#6f9a3c"), hexlin("#8bb04c"))
@cell("wash1", 430)
def _(T): fan(T, .78, 40, 108, hexlin("#7a9a40"), hexlin("#a2b354"), split=.40, droop=.4, tips="#a5844c", thread=34)
@cell("wash_dead0", 360)
def _(T):
    r = T.r; T.tube([(0, 0, 0), (0, .5, .0)], .012, .008, "#8f7650", 6); k = len(T.a); fan(T, .78, 34, 26, hexlin("#a3855a"), hexlin("#c0a273"), split=.5, w=1.5, tips="#8a6a45", thread=20, hub="#8f7650"); T.move(k, off=(0, .42, 0))
@cell("wash_dead1", 360)
def _(T):
    r = T.r; T.tube([(0, 0, 0), (.03, .45, .0)], .012, .008, "#836b4a", 6); k = len(T.a); fan(T, .74, 30, 38, hexlin("#8d7049"), hexlin("#ad8f63"), split=.42, w=1.3, tips="#75593a", thread=24, hub="#836b4a"); T.move(k, off=(.03, .38, 0))


def main(names):
    for n, c in CELLS.items():
        if names and not any(n.startswith(q) for q in names): continue
        T = Twig(n); c["f"](T); save(n, photograph(T, **{k: v for k, v in c.items() if k != "f"}))


def sheet(out, names, h=560, maps=("rgb", "n", "ao")):
    R = []
    for n in CELLS:
        if names and not any(n.startswith(q) for q in names): continue
        z = np.load(CELL / f"{n}.npz"); a = z["a"][..., None] / 255.; k = min(1.6, h / a.shape[0]); col = [np.where(a > .5, z["rgb"], 205), np.where(a > .5, z["n"], 60), np.where(a > .5, np.repeat(z["ao"][..., None], 3, 2), 60)][:len(maps)]; col = [cv2.resize(c.astype(np.uint8), (max(1, int(c.shape[1] * k)), int(c.shape[0] * k)), interpolation=cv2.INTER_AREA) for c in col]; c = np.concatenate(col, 1); c = np.pad(c, ((26, h - c.shape[0]), (4, 4), (0, 0)), constant_values=235).copy(); cv2.putText(c, n, (6, 18), 0, .5, (0, 0, 0), 1); R.append(c)
    W = 1900; rows, cur, w = [], [], 0
    for c in R:
        if w + c.shape[1] > W and cur: rows.append(cur); cur, w = [], 0
        cur.append(c); w += c.shape[1]
    rows.append(cur); W = max(sum(c.shape[1] for c in r) for r in rows); S = np.concatenate([np.pad(q, ((0, 0), (0, W - q.shape[1]), (0, 0)), constant_values=235) for q in (np.concatenate(r, 1) for r in rows)]); cv2.imwrite(out, S[..., ::-1], [cv2.IMWRITE_JPEG_QUALITY, 90]); print(out, S.shape)


if __name__ == "__main__":
    a = sys.argv[1:]
    if a and a[0] == "sheet": sheet(a[1], a[2:])
    else: main(a)
