"""All cards of atlas_low that are baked from modelled sprigs, flower heads and grass clumps.
@card(name, window=(x0,y0,x1,y1) metres, ppm=pixels per metre, n=variants) def f(s, i): builds into Scene s.
usage: python3 sprigs.py [prefix …]     (cells already in the cache are skipped unless named)"""
import sys, time
from bake import *

CARDS = {}
def card(name, window, ppm, n=1, ao=.04, cavity=.45, fixed=False, stem=False):
    """window = first guess (x range and top are fitted afterwards unless fixed); stem = cell starts below y = 0 on purpose"""
    def deco(f):
        for i in range(n): CARDS[name if n == 1 else f"{name}{i}"] = dict(f=f, i=i, window=window, ppm=ppm, ao=ao, cavity=cavity, fixed=fixed, stem=stem)
        return f
    return deco


C = lambda h: srgb2lin(hexrgb(h)).astype(float)
Z = np.array([0, 0, 1.0])


def jit(rng, a): return rng.normal(size=3) * a


def shoot(s, pts, r, col, col2=None, seg=6): s.tube(pts, r, col, col2, seg)


# ------------------------------------------------------------------ lavender
def lav_floret(s, p, out, up, k=1.0, open_=True):
    rng = s.rng; d = unit(out * .75 + up * .65); cal = C("#6a4686") * rng.uniform(.75, 1.15); L = .0062 * k; F = frame(d, up); s.tube(np.array([p, p + d * L * .5, p + d * L]), [.0008 * k, .00145 * k, .0011 * k], C("#75798a") * .9, cal, 5, trans=.35)
    if open_:
        base = p + d * L * .9; c = C(rng.choice(["#8a56b2", "#7d4aa4", "#9a68c2", "#6d4096"])) * rng.uniform(.85, 1.15)
        for a in (-1.9, -.65, .65, 1.9, 3.1): dd = unit(d * .55 + F[:, 0] * math.sin(a) + F[:, 2] * math.cos(a)); s.petal(base, dd, d, .0036 * k, .0030 * k, c * .9, c * 1.12, curl=.5, shape=(.5, 1, .9, .5), nx=2)


def lav_spike(s, p0, d0, length, head, bend=(0, 0, 0), k=1.0, leaves=2):
    rng = s.rng; pts = curve(p0, d0, length, bend, 10, .05, rng); s.tube(pts, [.0013, .0010, .0009], C("#7f8a68"), C("#8a8a86"), 5); t0 = 1 - head / length; n = max(4, int(head / .0072)); ts = list(np.linspace(t0, .985, n)); ts = [t0 - .022 / length * rng.uniform(1, 1.6)] + ts
    for j, t in enumerate(ts):
        p, d = along(pts, t); F = frame(d, Z); m = 8 if j < n - 1 else 6; taper = (1 - .45 * max(0, (j / n - .55) / .45)) * (.85 if j == 0 else 1)
        for q in range(m): a = 2 * math.pi * (q + .5 * (j % 2)) / m + rng.normal() * .2; o = F[:, 0] * math.cos(a) + F[:, 2] * math.sin(a); lav_floret(s, p + o * .001 + d * rng.normal() * .001, o, d, k * taper * rng.uniform(.85, 1.15), rng.random() < .72)
    for j in range(leaves):
        t = rng.uniform(.03, t0 * .55); p, d = along(pts, t); F = frame(d, Z)
        for sd in (-1, 1): s.blade(curve(p, unit(d * .9 + F[:, 0] * sd * .7 + F[:, 2] * rng.normal() * .4), rng.uniform(.022, .038), d * .35, 5), .0030, C("#76866a"), C("#8b997f"), rough=.85, trans=.4, taper=3, fold=.1)


@card("lav_spike", (-.018, 0, .018, .335), 1700, 4, ao=.012)
def _(s, i): lav_spike(s, ((.003, .002, 0, 0)[i], 0, 0), (0, 1, 0), .325 - .012 * i, (.062, .075, .055, .085)[i], ((-.02, -.02, .02, 0)[i], 0, 0), 1.18)


@card("lav_leaf", (-.090, 0, .090, .225), 1250, 2, ao=.03)
def _(s, i):
    rng = s.rng
    for k in range(17):
        x = rng.uniform(-1, 1); p = np.array([x * .02, rng.uniform(0, .02), rng.uniform(-.02, .02)]); pts = curve(p, (x * .42, 1, rng.normal() * .18), rng.uniform(.12, .20) * (1 - .25 * abs(x)), (x * .1, .2, 0), 8, .1, rng); s.tube(pts, [.0014, .0008], C("#7c7a5c"), C("#87946f"), 5)
        for t in np.linspace(.12, .99, 10):
            q, d = along(pts, t); F = frame(d, Z); a0 = rng.uniform(0, math.pi); n = 2 if t < .9 else 5
            for m in range(n * 2 if t < .9 else n): a = a0 + m * 2 * math.pi / (n * 2 if t < .9 else n); o = F[:, 0] * math.cos(a) + F[:, 2] * math.sin(a); g = rng.uniform(.8, 1.15); s.blade(curve(q, unit(d * (.95 if t < .9 else 1.7) + o), rng.uniform(.022, .040) * (1 - .3 * t), d * .4, 5), .0030, C("#6f8063") * g, C("#93a285") * g, up=o * -1 + d, rough=.88, trans=.4, taper=3, fold=.12)


@card("lav_fan", (-.21, 0, .21, .42), 780, 2, ao=.03)
def _(s, i):
    rng = s.rng
    for k in range(26):
        x = (k / 25 - .5) * 2 + rng.normal() * .06; lav_spike(s, (x * .035, 0, rng.uniform(-.03, .03)), (x * .46, 1, rng.normal() * .1), rng.uniform(.30, .415) * (1 - .18 * x * x), rng.uniform(.05, .08), (x * .08, 0, 0), 1.35, 2)
    for k in range(26):
        x = rng.uniform(-1, 1); s.blade(curve((x * .04, 0, rng.uniform(-.04, .04)), (x * .8, 1, rng.normal() * .2), rng.uniform(.10, .19), (0, .1, 0), 6), .0038, C("#66775a"), C("#8d9c80"), rough=.88, taper=3)


# ------------------------------------------------------------------ box (topiary, hedge)
BOXY, BOXD = ["box1", "box2", "box3", "box5"], ["box0", "box4", "box4", "box1"]


@card("box", (-.075, 0, .075, .150), 2050, 4, ao=.018, cavity=.55)
def _(s, i):
    rng = s.rng; young = (.35, .65, .15, .85)[i]
    for k in range(21):
        x = ((k * .618) % 1 - .5) * 1.8; z = rng.uniform(-.03, .03); L = rng.uniform(.054, .076); lay = k % 3; y0 = (.052, .026, .004)[lay] * rng.uniform(.7, 1.15) * (1 - .30 * x * x); nm = rng.choice(BOXY if rng.random() < young + .15 * (lay == 0) else BOXD); g = C("#647f38") if nm in BOXY and nm != "box1" else C("#4a642b") if nm == "box1" else C("#3a5326")
        s.leaf(nm, (x * (.040 + .010 * (lay == 1)), y0, z - .012 * lay), (x * .50 + rng.normal() * .10, 1, rng.uniform(-.2, .5)), (rng.normal() * .5, 0, 1), L, curl=rng.uniform(-.3, .3), fold=rng.uniform(-.2, .35), twist=rng.normal() * .3, gain=g, var=.10, seg=(6, 10))
    for x in (-.02, 0, .02): s.tube(curve((x * .2, 0, -.02), (x * 14, 1, 0), .05, (0, 0, 0), 4, .1, rng), [.0016, .001], C("#6d6442"), None, 5)


def fill(s, w, names, gains, size, n, lean=.8, back="#1d2a12"):
    """opaque wall of leaves seen from outside (cores of clipped hedges)"""
    rng = s.rng; q = w / 2 + .02; s.mesh([(-q, -q, -.05), (q, -q, -.05), (q, q, -.05), (-q, q, -.05)], [(0, 1, 2, 3)], C(back), .9, .1)
    for k in range(n):
        p = np.r_[rng.uniform(-q, q, 2), -.045 + .045 * k / n]; a = rng.uniform(0, 2 * math.pi); j = rng.integers(len(names)); s.leaf(names[j], p - np.array([math.cos(a), math.sin(a), 0]) * size * .3, (math.cos(a), math.sin(a), rng.uniform(.1, lean)), (0, 0, 1), size * rng.uniform(.75, 1.25), curl=rng.uniform(-.2, .5), fold=rng.uniform(-.1, .3), gain=C(gains[j]) * rng.uniform(.8, 1.2), seg=(5, 8))


@card("fill_box", (-.13, -.13, .13, .13), 1900, 1, ao=.03, cavity=.75, fixed=True)
def _(s, i): fill(s, .26, ["box1", "box2", "box3", "box5", "box0", "box4"], ["#4a642b", "#647f38", "#647f38", "#5d7833", "#3a5326", "#3a5326"], .072, 420)


# ------------------------------------------------------------------ Mexican bush sage
def sal_floret(s, p, out, up, k, white):
    rng = s.rng; d = unit(out + up * rng.uniform(.1, .6)); F = frame(d, up); L = .0105 * k; c = C(rng.choice(["#7d4394", "#8b50a4", "#6d3984"])) * rng.uniform(.85, 1.2); s.tube(np.array([p, p + d * L * .45, p + d * L]), [.0014 * k, .0027 * k, .0021 * k], c * .8, c * 1.1, 6, rough=.95, trans=.5, noise=.14)
    if rng.random() < .6:
        c2 = C("#d9c9e4") if white else C("#a065b8"); q = p + d * L * .8; e = q + d * .0085 * k + up * .0015; s.tube(np.array([q, (q + e) / 2 + up * .0008, e]), [.0011 * k, .0015 * k, .0018 * k], c2 * .85, c2, 5, trans=.8)
        for a in (-1, 1): s.petal(e, unit(d + F[:, 0] * a * .5 + F[:, 2] * .5 * a), d, .0052 * k, .0036 * k, c2, c2 * 1.1, curl=.8, shape=(.6, 1, 1, .5), nx=2)


def sal_spike(s, p0, d0, length, head, bend, k=1.0, white=False, leaves=3):
    rng = s.rng; pts = curve(p0, d0, length, bend, 14, .04, rng); s.tube(pts, [.0021, .0016, .0011], C("#7c8465"), C("#7a5b92"), 6, rough=.95); t0 = 1 - head / length; n = int(head / .0125)
    for j in range(n):
        t = t0 + (1 - t0) * (j + .3) / n; p, d = along(pts, t); F = frame(d, Z); kk = k * (1.12 - .62 * j / n); m = 7
        for q in range(m): a = 2 * math.pi * (q + .5 * (j % 2)) / m + rng.normal() * .15; sal_floret(s, p + d * rng.normal() * .0015, F[:, 0] * math.cos(a) + F[:, 2] * math.sin(a), d, kk * rng.uniform(.85, 1.15), white)
    for j in range(leaves):
        t = t0 * (j + .55) / leaves; p, d = along(pts, t); F = frame(d, Z); L = rng.uniform(.045, .065) * (1.15 - .5 * t / t0)
        for sd in (-1, 1): s.leaf(rng.choice(["lanc0", "lanc1"]), p, unit(d * .75 + F[:, 0] * sd + F[:, 2] * rng.normal() * .25), F[:, 2] + d * .3, L, curl=rng.uniform(.2, .7), fold=.3, wide=.85, gain=C("#76855c"), var=.08)


@card("sal_spike", (-.060, 0, .060, .46), 1300, 3, ao=.02, cavity=.55)
def _(s, i): sal_spike(s, (-.010 if i == 0 else .006, 0, 0), (-.03 + .03 * i, 1, 0), .44 - .02 * i, (.25, .22, .27)[i], ((.14, .10, -.10)[i], 0, 0), 1.25, i == 1, 3)


@card("sal_leaf", (-.125, 0, .125, .30), 1000, 2, ao=.04)
def _(s, i):
    rng = s.rng
    for k in range(6):
        x = (k / 5 - .5) * 2; pts = curve((x * .02, 0, rng.uniform(-.03, .03)), (x * .40, 1, rng.normal() * .15), rng.uniform(.19, .255) * (1 - .15 * abs(x)), (x * .05, .1, 0), 8, .08, rng); s.tube(pts, [.0026, .0015], C("#8a8b68"), C("#93a07c"), 6, rough=.95)
        for j, t in enumerate(np.linspace(.18, .97, 7)):
            p, d = along(pts, t); F = frame(d, Z); L = rng.uniform(.065, .092) * (1.0 - .55 * t ** 2); ax = F[:, 0] if j % 2 == 0 else unit(F[:, 0] * .45 + F[:, 2])
            for sd in (-1, 1): s.leaf(rng.choice(["lanc0", "lanc1"]), p, unit(d * (.55 + .9 * t * t) + ax * sd), d * .5 + Z * .9, L, curl=rng.uniform(.3, .9), fold=.35, wide=.9, gain=C(rng.choice(["#76865a", "#6b7c50", "#82906a"])), var=.08)


# ------------------------------------------------------------------ rosemary
@card("ros", (-.036, 0, .036, .275), 1750, 3, ao=.014, cavity=.6)
def _(s, i):
    rng = s.rng; pts = curve((0, 0, 0), (.05 * (1 - i), 1, 0), .245, (.10 * (i - 1), 0, 0), 12, .08, rng); s.tube(pts, [.0020, .0011], C("#7b6a4e"), C("#8c8a66"), 6); N = 46
    for j in range(N):
        t = .04 + .96 * j / (N - 1); p, d = along(pts, t); F = frame(d, Z); m = 7
        for q in range(m):
            a = 2 * math.pi * (q + .5 * (j % 2)) / m + rng.normal() * .2; o = F[:, 0] * math.cos(a) + F[:, 2] * math.sin(a); L = rng.uniform(.020, .029) * (1 - .45 * t ** 4); g = rng.uniform(.75, 1.2); s.blade(curve(p, unit(o + d * rng.uniform(.75, 1.25) * (1 + .8 * t ** 5)), L, d * .35 - o * .1, 4), .0026, C("#4c6138") * g, C("#6b8050") * g, up=d - o, rough=.62, trans=.25, taper=5, fold=-.35)
        if i > 0 and .35 < t < .93 and rng.random() < (.9 if i == 1 else .4):
            for q in range(3):
                a = rng.uniform(0, 2 * math.pi); o = F[:, 0] * math.cos(a) + F[:, 2] * abs(math.sin(a)); q0 = p + o * .008; c = C(rng.choice(["#9db0de", "#8ea0d6", "#b4c2e8"])); s.tube(np.array([p, q0]), [.0008, .0013], C("#6d6f86"), c, 5)
                for b in (-1.2, -.4, .5, 1.3): s.petal(q0, unit(o + F[:, 0] * math.sin(b) * .8 + d * math.cos(b) * .8), o, .0065, .0042, c, c * 1.15, curl=.5, shape=(.5, 1, .9, .4), nx=2)


# ------------------------------------------------------------------ flower heads
def daisy(s, c, axis, r, n, col, col2, disc, k=1.0, droop=.15):
    rng = s.rng; F = frame(np.cross(axis, (.2, .9, .3)), axis); a0 = rng.uniform(0, 6)
    for j in range(n): a = a0 + 2 * math.pi * j / n + rng.normal() * .06; o = F[:, 0] * math.cos(a) + F[:, 1] * math.sin(a); s.petal(np.asarray(c) + o * r * .16, unit(o + F[:, 2] * rng.uniform(.0, .22)), F[:, 2], r * .86 * rng.uniform(.93, 1.05), r * .36, col, col2, curl=droop + rng.normal() * .1, cup=.25, shape=(.42, .85, 1, .92, .62, .2), stripe=np.asarray(col) * .86, var=.05)
    s.ball(np.asarray(c) - F[:, 2] * r * .02, r * .27, C(disc) * .55, .35, axis, 14); m = 42
    for j in range(m): a = 2.39996 * j; q = math.sqrt((j + .5) / m) * r * .235; s.ball(np.asarray(c) + F[:, 0] * math.cos(a) * q + F[:, 1] * math.sin(a) * q + F[:, 2] * r * .10 * (1 - (q / (r * .235)) ** 2), r * .030, C(disc) * (1.15 - .4 * (j / m)), seg=5)


@card("eur_flower", (-.0245, -.0245, .0245, .0245), 2700, 2, ao=.008)
def _(s, i): daisy(s, (0, 0, 0), (.10 * i, .12, 1), .0232, 13 + i, C("#e3a90e"), C("#f0bd1c"), "#c47a10")


@card("eur_side", (-.028, 0, .028, .155), 1600, 1, ao=.012)
def _(s, i):
    pts = curve((0, 0, 0), (.05, 1, 0), .128, (-.12, 0, .1), 8, .04, s.rng); s.tube(pts, [.0013, .0011], C("#7f9058"), C("#8a9a5e"), 6); p, d = along(pts, 1); s.ball(p + d * .002, .0052, C("#7e9152"), .8, d, 10); daisy(s, p + d * .0055, unit(d + Z * .55), .0232, 13, C("#e3a90e"), C("#f0bd1c"), "#c47a10", droop=.05)


@card("eur_leaf", (-.075, 0, .075, .165), 1450, 2, ao=.02, cavity=.6)
def _(s, i):
    rng = s.rng; pts = curve((0, 0, -.01), (0, 1, 0), .085, (0, 0, 0), 6, .1, rng); s.tube(pts, [.0026, .0018], C("#8a8a64"), None, 6)
    for k in range(17):
        t = .15 + .85 * k / 16; p, d = along(pts, t); a = k * 2.39996; o = np.array([math.cos(a), 0, math.sin(a) * .8]); s.leaf(rng.choice(["ursl0", "ursl0", "ursl1"]), p, unit(o * (1.15 - .75 * t) + d * (.45 + .8 * t)), unit(d * 1.0 - o * .4 + Z * .5), rng.uniform(.058, .078), curl=rng.uniform(.1, .6), fold=.2, gain=C(rng.choice(["#7b8a5f", "#6f8056", "#8a986e"])), var=.07, seg=(6, 10))


def umbel(s, c, axis, r, n, cols, petal, width, npet=5, dome=.55, shape=(.35, .8, 1, .85, .35), centre="#e9c64a", bud=.30, stem=True, curl=.35):
    """rounded head of small salver-shaped flowers. cols = list of (radius fraction, colour, tip colour)"""
    rng = s.rng; F = frame(np.cross(axis, (.2, .9, .3)), axis); c = np.asarray(c, float); base = c - F[:, 2] * r * 1.1; s.ball(c - F[:, 2] * r * .10, r * .60, C(cols[0][1]) * np.array([.42, .40, .25]), .62, axis, 14)
    for j in range(n):
        f = math.sqrt((j + .5) / n); a = 2.39996 * j; th = f * 1.25; o = F[:, 0] * math.cos(a) * math.sin(th) + F[:, 1] * math.sin(a) * math.sin(th) + F[:, 2] * math.cos(th) * dome; p = c + o * r * .86 + (rng.normal(size=3) * r * .02); d = unit(o + F[:, 2] * .25 + rng.normal(size=3) * .14)
        if stem: s.tube(np.array([base, base + (p - base) * .55, p]), [.0006, .0005], C("#7e8f52"), None, 4)
        k = [q for q in cols if f <= q[0]][0]; cc, ct = C(k[1]), C(k[2])
        if f < bud: s.ball(p, petal * .50, cc * .85, 1.25, d, 7); continue
        G = frame(np.cross(d, (.3, .2, .9)), d); a1 = rng.uniform(0, 6); g = rng.uniform(.88, 1.1)
        for q in range(npet): b = a1 + 2 * math.pi * q / npet; e = G[:, 0] * math.cos(b) + G[:, 1] * math.sin(b); s.petal(p + e * petal * .08, unit(e + d * .12), d, petal, width, cc * g, ct * g, curl=curl, shape=shape, nx=2, var=.04)
        s.ball(p + d * petal * .05, petal * .13, C(centre), seg=5)


@card("lan_head", (-.0235, -.0235, .0235, .0235), 2700, 3, ao=.006, cavity=.6)
def _(s, i):
    cols = [[(.36, "#f2b51d", "#f4c435"), (.68, "#ec8a1c", "#f09a2a"), (1, "#d9541a", "#e2692a")], [(.4, "#f1a41c", "#f3b52e"), (1, "#e2701c", "#ea8428")], [(.5, "#f3c93a", "#f5d95c"), (1, "#edb21f", "#f2c238")]][i]; umbel(s, (0, 0, 0), (0, .15, 1), .0225, 34, cols, .0046, .0050, 4, shape=(.5, .95, 1, .8, .4))


@card("pen_head", (-.040, -.040, .040, .040), 1750, 2, ao=.01, cavity=.55)
def _(s, i): umbel(s, (0, 0, 0), (0, .15, 1), .0375, 30, [[(.45, "#e36f9d", "#f3a9c4"), (1, "#d85b8e", "#f2a0bf")], [(.5, "#dd6397", "#efa2bf"), (1, "#c94a80", "#e58fb2")]][i], .0088, .0062, 5, shape=(.42, .9, 1, .7, .12), centre="#f6e3a8")


@card("whi_head", (-.036, -.036, .036, .036), 1750, 2, ao=.01, cavity=.5)
def _(s, i): umbel(s, (0, 0, 0), (0, .15, 1), .032, 13, [(1, "#ecebe2", "#f6f5ef")], .0125, .0105, 5, shape=(.35, .85, 1, .95, .5), centre="#d9c25a", bud=0)


# ------------------------------------------------------------------ leafy shoots of shrubs
def leafy(s, n_shoot, spread, length, names, gains, leaf_len, *, pairs=5, opposite=True, curl=(.2, .7), fold=.25, stem="#7d8050", stem2=None, wide=1.0, droop=0.0, lift=.55, tipk=.5, depth=.035, var=.08, r=.0020, whorl=1, base=.02, zf=.9):
    rng = s.rng
    for k in range(n_shoot):
        x = 0 if n_shoot == 1 else (k / (n_shoot - 1) - .5) * 2; x += rng.normal() * .08; pts = curve((x * base, 0, rng.uniform(-depth, depth)), (x * spread, 1, rng.normal() * .15), length * rng.uniform(.82, 1.0) * (1 - .22 * abs(x)), (x * .08, -droop, 0), 8, .08, rng); s.tube(pts, [r, r * .55], C(stem), C(stem2 or stem) * 1.1, 6); a0 = rng.uniform(0, 1.2)
        for j, t in enumerate(np.linspace(.16, .98, pairs)):
            p, d = along(pts, t); F = frame(d, Z); a = a0 + j * (math.pi / 2 if opposite else 2.39996); o = F[:, 0] * math.cos(a) + F[:, 2] * math.sin(a) * .8
            for w in range(whorl):
                for sd in ((-1, 1) if opposite else (1,)):
                    b = rng.integers(len(names)); g = gains[rng.integers(len(gains))]; L = rng.uniform(*leaf_len) * (1 - tipk * t ** 2.2); s.leaf(names[b], p + rng.normal(size=3) * .001, unit(d * (lift + .9 * t ** 3) + o * sd + rng.normal(size=3) * .12), unit(d * .6 + Z * zf + rng.normal(size=3) * .15), L, curl=rng.uniform(*curl), fold=fold, wide=wide, gain=C(g), var=var, wave=.012)


@card("lan_leaf", (-.115, 0, .115, .235), 1200, 2, ao=.04)
def _(s, i): leafy(s, 5, .55, .20, ["lant0", "lant1", "lant3"], ["#5c7a35", "#527030", "#6b873f"], (.046, .066), pairs=5, stem="#8a8a5a", curl=(.2, .8), wide=.82)


@card("pen_leaf", (-.115, 0, .115, .235), 1200, 2, ao=.04)
def _(s, i): leafy(s, 5, .50, .20, ["rhod0", "rhod1", "rhod2", "vinl0"], ["#4a6b31", "#3f5f2a", "#5b7a3a"], (.055, .080), pairs=5, stem="#7c8a50", curl=(.3, .9), wide=.85)


@card("rnd", (-.115, 0, .115, .245), 1250, 3, ao=.04, cavity=.5)
def _(s, i): leafy(s, 7, .62, .21, ["vinl0", "vinl1", "vinl2", "vinl3"], [["#48662f", "#3d5a28", "#587838"], ["#4f7033", "#6d8c42", "#42602b"], ["#3a5526", "#456230", "#506f35"]][i], (.040, .062), pairs=7, opposite=False, whorl=2, stem="#6f6a45", curl=(.1, .6))


@card("gol", (-.095, 0, .095, .275), 1150, 2, ao=.035)
def _(s, i): leafy(s, 6, .42, .245, ["vinl0", "vinl1", "beech0", "beech2"], ["#9fa83c", "#b0b24a", "#879a3a", "#bdb855"], (.026, .042), pairs=8, stem="#a3a052", curl=(.0, .5), wide=.85, lift=.8)


@card("brd", (-.165, 0, .165, .30), 950, 2, ao=.07, cavity=.6)
def _(s, i): leafy(s, 5, .75, .20, ["lant0", "lant1", "lant3", "lilac1"], ["#6b8f3c", "#5f8335", "#7c9e49"], (.095, .135), pairs=4, stem="#87994f", curl=(.4, 1.1), fold=.3, wide=1.0, tipk=.35, depth=.05, r=.003, zf=1.2)


@card("sil", (-.095, 0, .095, .205), 1350, 2, ao=.03, cavity=.55)
def _(s, i): leafy(s, 7, .60, .175, ["silver0", "silver1", "silver2"], ["#9aa692", "#8a977f", "#a9b3a2"], (.030, .046), pairs=6, opposite=True, stem="#a2a894", curl=(.0, .5), fold=.3, wide=.9, lift=.65)


@card("scr", (-.13, 0, .13, .27), 1150, 3, ao=.035, cavity=.55)
def _(s, i):
    """mastic-like scrub: pinnate leathery leaves on woody twigs"""
    rng = s.rng; dry = (.04, .10, .20)[i]
    for k in range(6):
        x = (k / 5 - .5) * 2; pts = curve((x * .02, 0, rng.uniform(-.03, .03)), (x * .60, 1, rng.normal() * .2), .235 * rng.uniform(.8, 1) * (1 - .18 * abs(x)), (0, 0, 0), 8, .22, rng); s.tube(pts, [.0028, .0014], C("#6e5a45"), C("#8a6a4c"), 6)
        for j, t in enumerate(np.linspace(.22, 1, 8)):
            p, d = along(pts, t); F = frame(d, Z); a = j * 2.39996 + k; o = F[:, 0] * math.cos(a) + F[:, 2] * math.sin(a) * .8; L = rng.uniform(.045, .065) * (1 - .25 * t); rp = curve(p, unit(o + d * (.5 + t)), L, (0, -.25, 0), 6); s.tube(rp, [.0008, .0005], C("#8a7a50"), None, 4); up = unit(d * .5 + Z); n = 4
            for m in range(n):
                q, e = along(rp, .25 + .72 * m / (n - 1)); G = frame(e, up); g = C("#8a7650") if rng.random() < dry else C(rng.choice(["#5a6b38", "#4e6032", "#687a44", "#707c4c"]))
                for sd in (-1, 1): s.leaf(rng.choice(["pist0", "pist1", "pist2", "pist3", "pist4"]), q, unit(G[:, 0] * sd + e * .55), G[:, 2], rng.uniform(.018, .026), curl=rng.uniform(-.1, .4), fold=.25, wide=.72, gain=g, var=.08, seg=(3, 5))


@card("twg", (-.16, 0, .16, .33), 800, 1, ao=.03)
def _(s, i):
    rng = s.rng
    for k in range(7): x = (k / 6 - .5) * 2; s.leaf(["twig1", "twig2"][k % 2], (x * .02, -.004, rng.uniform(-.03, .03)), (x * .62, 1, rng.normal() * .15), (rng.normal() * .6, 0, 1), rng.uniform(.24, .33) * (1 - .15 * abs(x)), seg=(10, 14), gain=C("#7c6a57"))


# ------------------------------------------------------------------ agapanthus
def aga_floret(s, p, d, up, k=1.0, open_=1.0, ped=.045):
    rng = s.rng; d = unit(d); q = p + d * ped * k; s.tube(curve(p, d, ped * k, jit(rng, .05), 5), [.0009, .0011], C("#7b9152"), C("#7d86a8"), 5); F = frame(np.cross(d, (.31, .2, .9)), d); c = C(rng.choice(["#7079cc", "#6570c4", "#7f86d2"])) * rng.uniform(.9, 1.1); a0 = rng.uniform(0, 6)
    for j in range(6): a = a0 + j * math.pi / 3; o = F[:, 0] * math.cos(a) + F[:, 1] * math.sin(a); s.petal(q, unit(d + o * (.16 + .08 * (j % 2)) * open_), unit(d * .3 - o), .036 * k, .0125 * k, c * .85, c * 1.18, curl=1.15 * open_, cup=.2, shape=(.24, .5, .85, 1, .85, .30), stripe=C("#4a55ae"), var=.04)
    for j in range(5): a = a0 + j * 1.25; o = F[:, 0] * math.cos(a) + F[:, 1] * math.sin(a); e = q + d * .030 * k + o * .006 * k; s.tube(np.array([q + d * .008, e]), [.0004, .0004], C("#b9bce6"), None, 4); s.ball(e, .0011, C("#5a4a6a"), seg=5)


@card("aga_floret", (-.022, 0, .022, .092), 1650, 3, ao=.01)
def _(s, i): aga_floret(s, np.array([0, 0, 0.0]), (.04 * (i - 1), 1, .12), Z, (1.0, .95, .85)[i], (1.0, .8, .32)[i])


@card("aga_umbel", (-.11, -.115, .11, .105), 950, 1, ao=.03, stem=True)
def _(s, i):
    rng = s.rng; s.tube(np.array([(0, -.115, 0), (0, 0, 0)]), [.005, .005], C("#7f9654"), None, 8)
    for k in range(46): z = 1 - 1.5 * (k + .5) / 46; a = 2.39996 * k; r = math.sqrt(max(0, 1 - z * z)); aga_floret(s, np.zeros(3), np.array([r * math.cos(a), z, r * math.sin(a)]) + jit(rng, .06), Z, rng.uniform(.95, 1.1), rng.uniform(.4, 1.0), ped=.052)


# ------------------------------------------------------------------ grasses
def clump(s, n, height, spread, width, cols, *, base=.02, bend=.35, zspread=.6, taper=1.6, hvar=.45, rough=.55, trans=.6, npt=12):
    rng = s.rng
    for k in range(n):
        x = rng.uniform(-1, 1); L = height * rng.uniform(1 - hvar, 1); c, c2 = cols[rng.integers(len(cols))]; pts = curve((x * base, 0, rng.uniform(-.02, .02)), (x * spread, 1, rng.normal() * .10), L, (x * bend + rng.normal() * .12, -abs(x) * bend * .4, 0), npt, .03, rng); s.blade(pts, width * rng.uniform(.7, 1.2), C(c), C(c2), (rng.normal() * zspread, 0, 1), taper, rough, trans)


@card("pns_blade", (-.15, 0, .15, .92), 760, 3, ao=.05)
def _(s, i): clump(s, (24, 24, 22)[i], .90, .10, .0078, [("#7c8f4c", "#a3ad66"), ("#6b8142", "#93a258"), ("#8c9a58", "#b9b67a"), ("#5f773a", "#8a9c52")] if i < 2 else [("#b39c62", "#d0bd86"), ("#a08a52", "#c6b078"), ("#8f9355", "#c0b57a")], base=.030, bend=.22)


def plume(s, pts, t0, r, cols, n=760, k=1.0):
    rng = s.rng
    for j in range(n):
        t = t0 + (1 - t0) * (j + rng.random()) / n; p, d = along(pts, t); u = (t - t0) / (1 - t0); F = frame(d, Z); a = rng.uniform(0, 2 * math.pi); o = F[:, 0] * math.cos(a) + F[:, 2] * math.sin(a); L = r * rng.uniform(.8, 1.45) * (min(1, .45 + u * 4) * (1 - .55 * u ** 3)); c = C(cols[rng.integers(len(cols))]) * rng.uniform(.8, 1.2); q = curve(p, unit(o + d * rng.uniform(.7, 1.5)), L, d * .4, 3); s.blade(q, .0012 * k, c * .85, c * 1.2, o + d, 3.5, .9, .8, 0)
        if j % 3 == 0: s.ball(p + o * r * .20, .0011 * k, c * .72, 2.2, unit(o + d * 1.4), 5)


@card("pns_plume", (-.032, 0, .032, .37), 1300, 3, ao=.012, cavity=.55)
def _(s, i):
    pts = curve((0, 0, 0), (.02 - .03 * i, 1, 0), .345, ((-.10, .14, .05)[i], 0, 0), 14, .02, s.rng); s.tube(pts, [.0013, .0008], C("#a39c62"), C("#c4b286"), 5); plume(s, pts, (.44, .40, .5)[i], .0235, [["#d9c6a2", "#cdb592", "#c2a184", "#e4d6b8"], ["#d3bd98", "#c8a78c", "#b98f7c", "#dfcfae"], ["#dccaa4", "#e6d9ba", "#cdb68c"]][i])


@card("fes", (-.085, 0, .085, .40), 1150, 2, ao=.03, cavity=.55)
def _(s, i): clump(s, 60, .385, .32, .0024, [("#7f908c", "#a7b5b0"), ("#71837f", "#96a7a2"), ("#8f9d96", "#b9c4bb"), ("#62756f", "#8c9f99")], base=.028, bend=.10, taper=4, rough=.7, trans=.4, hvar=.35)


@card("dry", (-.17, 0, .17, .62), 850, 3, ao=.04)
def _(s, i):
    rng = s.rng; P = [("#b49a5f", "#d6c28f"), ("#a48a52", "#c9b47c"), ("#c3ab72", "#e0cf9f"), ("#8f8350", "#bfae74")]; clump(s, 40, .56, .30, .0046, P + ([("#8c9350", "#b9b070")] if i == 1 else []), base=.035, bend=.35, zspread=.9, taper=1.3, hvar=.6, rough=.8)
    for k in range(6): x = rng.uniform(-1, 1); s.leaf(["dryb0", "dryb2"][k % 2], (x * .03, 0, rng.uniform(-.02, .03)), (x * .45, 1, .05), (0, 0, 1), rng.uniform(.22, .40), gain=C("#b39c68"), seg=(4, 14), wide=.6)
    for k in range(5 + 2 * (i == 2)): x = rng.uniform(-1, 1); seeded(s, (x * .03, 0, .02), (x * .20, 1, 0), rng.uniform(.48, .60), ["seed0", "seed1", "seed2", "seed3", "brome1", "brome3", "brome2"][rng.integers(7)], rng.uniform(.20, .26))


def seeded(s, p, d, length, name, head, bend=None):
    """thin culm with a scanned seed head"""
    rng = s.rng; pts = curve(p, d, length - head * .8, (rng.normal() * .12, 0, 0), 8, .03, rng); s.tube(pts, [.0010, .0006], C("#a8925c"), C("#bda877"), 4); q, e = along(pts, 1); s.leaf(name, q - e * head * (.12 if name.startswith("brome") else 0), e, (0, 0, 1), head, gain=C("#ad9468" if name.startswith("seed") else "#b5a06a"), seg=(8, 14), side=rng.normal() * .10, var=.12)


@card("oat", (-.075, 0, .075, .80), 850, 2, ao=.03)
def _(s, i):
    rng = s.rng
    for k in range(5): x = (k - 2) / 2; seeded(s, (x * .012, 0, x * .01), (x * .075, 1, 0), (.62, .74, .80, .68, .56)[k], [["seed0", "brome3", "seed3", "brome1", "seed1"], ["brome1", "brome3", "brome2", "seed2", "brome3"]][i][k], (.24, .25, .27, .24, .22)[k])
    clump(s, 5, .40, .10, .0042, [("#a48f58", "#cbb680")], base=.01, bend=.2)


def panicle(s, L, col):
    rng = s.rng; pts = curve((0, 0, 0), (0, 1, 0), L, (.45, -.15, 0), 14, .03, rng); s.tube(pts, [.0022, .0008], C("#a3946a"), C("#ab9a78"), 6)
    for j in range(74):
        t = .10 + .89 * j / 73; p, d = along(pts, t); a = j * 2.39996; o = np.array([math.cos(a) + .35, 0, math.sin(a) * .7]); l = .095 * (1 - .72 * t) * rng.uniform(.7, 1.15) + .012; br = curve(p, unit(o * .55 + d), l, (.30, -.45, 0), 7, .05, rng); s.tube(br, [.0006, .0004], C("#a08f6c"), None, 4)
        for q in range(int(7 + l * 130)): b, e = along(br, rng.uniform(.15, 1)); c = C(col[rng.integers(len(col))]) * rng.uniform(.75, 1.2); s.blade(curve(b, unit(e + rng.normal(size=3) * .45 + np.array([.1, -.25, 0])), rng.uniform(.010, .018), (0, -.2, 0), 3), .0021, c * .85, c * 1.1, Z, 2.2, .9, .8, .1)


@card("reed_plume", (-.075, 0, .125, .43), 950, 2, ao=.03, cavity=.55)
def _(s, i): panicle(s, .40, [["#a08a6c", "#b7a180", "#8c7159", "#c6b492"], ["#8b6f5d", "#a38a6e", "#77594c", "#b39c7c"]][i])


@card("lawn", (-.065, 0, .065, .072), 1900, 3, ao=.012, cavity=.5)
def _(s, i):
    rng = s.rng; G = ["#5f7d2e", "#6f8c38", "#527026", "#7f9743"]
    for k in range(9): x = (k / 8 - .5) * 2; s.leaf(f"berm{[2, 0, 4, 5, 3, 7, 8, 1, 6][(k + 3 * i) % 9]}", (x * .040, -.003, rng.uniform(-.02, .02)), (x * .22 + rng.normal() * .12, 1, .1), (rng.normal() * .4, 0, 1), rng.uniform(.046, .066), gain=C(G[k % 4]), var=.12, seg=(6, 8), wide=1.15)
    clump(s, 46, .062, .45, .0030, [("#5a7a2c", "#86a045"), ("#6a8a34", "#9aae55"), ("#4c6a24", "#76923c")] + ([("#9a8f52", "#c0b071")] if i == 2 else []), base=.045, bend=.5, zspread=.9, taper=1.4, hvar=.5, npt=7)


# ------------------------------------------------------------------ ground cover (seen from above), trailing plants
@card("gcv", (-.12, -.12, .12, .12), 1350, 3, ao=.035, cavity=.65)
def _(s, i):
    rng = s.rng
    for k in range(13):
        a = 2 * math.pi * (k + rng.uniform(-.3, .3)) / 13; L = rng.uniform(.07, .112); pts = curve(np.array([math.cos(a), math.sin(a), 0]) * rng.uniform(0, .03) + Z * rng.uniform(-.02, .01), (math.cos(a), math.sin(a), .15), L, (0, 0, -.2), 8, .2, rng); s.tube(pts, [.0012, .0008], C("#7a7a4a"), None, 5)
        for j, t in enumerate(np.linspace(.08, 1, 9)):
            p, d = along(pts, t); F = frame(d, Z)
            for sd in (-1, 1): s.leaf(rng.choice(["vinl2", "vinl3", "glau2"]), p, unit(F[:, 0] * sd + d * (.4 + t) + Z * rng.uniform(0, .5)), Z + F[:, 0] * sd * -.2, rng.uniform(.018, .027) * (1 - .3 * t), curl=rng.uniform(0, .5), fold=.2, gain=C(rng.choice(["#5f7d38", "#54722f", "#6f8d44", "#7f9a4e"])), var=.09, seg=(3, 5))
    for k in range((9, 16, 0)[i]):
        a, r = rng.uniform(0, 6.28), rng.uniform(.01, .10); p = np.array([r * math.cos(a), r * math.sin(a), .022 + rng.uniform(0, .01)]); d = unit(Z + jit(rng, .3)); G = frame(np.cross(d, (.3, .2, .9)), d); c = C("#eceaf0") if i == 0 else C(rng.choice(["#a583c9", "#9670bf", "#b596d4"])); a1 = rng.uniform(0, 6)
        for q in range(5): b = a1 + q * 1.2566; e = G[:, 0] * math.cos(b) + G[:, 1] * math.sin(b); s.petal(p, unit(e + d * .2), d, .0072, .0066, c * .9, c, curl=.3, shape=(.4, .9, 1, .8, .35), nx=2)
        s.ball(p + d * .0012, .0013, C("#dcc04a"), seg=5)


@card("gaz", (-.13, -.13, .13, .13), 1150, 1, ao=.04, cavity=.6)
def _(s, i):
    rng = s.rng
    for k in range(26): a = k * 2.39996; s.leaf("gazl0" if k % 3 else "glau1", (0, 0, -.02 + .0012 * k), (math.cos(a), math.sin(a), .25 + .02 * k), (0, 0, 1), rng.uniform(.085, .12), curl=.5, fold=.2, gain=C(rng.choice(["#6d8250", "#5d7343", "#7d9160"])), seg=(5, 8))
    for k, (x, y, r) in enumerate(((-.05, .045, .036), (.055, .02, .033), (-.005, -.06, .035))): s.leaf(["gaz0", "gaz1"][k % 2], (x, y - r, .045), (rng.normal() * .2, 1, .05), (rng.normal() * .15, 0, 1), 2 * r, seg=(8, 8))


@card("bou_bract", (-.115, 0, .115, .235), 1250, 3, ao=.03, cavity=.5)
def _(s, i):
    rng = s.rng; cols = ["#c92b86", "#b81f78", "#d8429a", "#a81a72"]
    for k in range(4):
        x = (k / 3 - .5) * 2; pts = curve((x * .012, 0, rng.uniform(-.02, .02)), (x * .55, 1, rng.normal() * .15), .20 * rng.uniform(.8, 1), (0, 0, 0), 8, .15, rng); s.tube(pts, [.0017, .0009], C("#7a5a45"), C("#8d5a60"), 5)
        for j, t in enumerate(np.linspace(.30, 1, 6)):
            p, d = along(pts, t); F = frame(d, Z); a = j * 2.39996 + k; o = F[:, 0] * math.cos(a) + F[:, 2] * abs(math.sin(a)); ax = unit(o * .9 + d * .5 + Z * .4); c = p + ax * .016; s.tube(np.array([p, c]), [.0007, .0006], C("#9c4a6c"), None, 4); G = frame(np.cross(ax, (.2, .8, .4)), ax); a1 = rng.uniform(0, 6); g = C(cols[rng.integers(4)])
            for q in range(3): b = a1 + q * 2.0944; e = G[:, 0] * math.cos(b) + G[:, 1] * math.sin(b); s.leaf(f"lilac{q}", c - ax * .002, unit(e + ax * .75), unit(ax * .9 - e * .5), rng.uniform(.034, .043), curl=-.35, fold=.12, gain=g, var=.05, wide=.92, seg=(4, 6))
            for q in range(2): b = a1 + 1 + q * 2.4; e = G[:, 0] * math.cos(b) + G[:, 1] * math.sin(b); z = c + ax * .016 + e * .005; s.tube(np.array([c, z]), [.0009, .0013], C("#c97a9c"), C("#efe3c0"), 5); s.ball(z, .0026, C("#f3ecd0"), .5, ax, 6)
        for j in range(3): t = rng.uniform(.12, .55); p, d = along(pts, t); a = rng.uniform(0, 6); s.leaf("lilac1", p, unit(np.array([math.cos(a), .5, abs(math.sin(a)) * .6])), Z, rng.uniform(.035, .05), curl=.4, fold=.2, wide=.85, gain=C("#5b7a38"), seg=(4, 6))


@card("bou_leaf", (-.115, 0, .115, .265), 1100, 2, ao=.04)
def _(s, i): leafy(s, 5, .50, .235, ["lilac0", "lilac1", "lilac2", "beech1"], ["#587a34", "#4a6a2b", "#6c8c40"], (.040, .060), pairs=7, opposite=False, whorl=1, stem="#7a6148", curl=(.1, .7), wide=.88)


@card("ivy", (-.125, 0, .125, .30), 1200, 2, ao=.035, cavity=.6)
def _(s, i):
    rng = s.rng; dark = ["ivyd0", "ivyd0", "ivyd2"]; lite = ["ivyl0", "ivyl1", "ivyl2", "ivyl3"]
    for k in range(6):
        x = (k / 5 - .5) * 2; pts = curve((x * .060, 0, rng.uniform(-.012, .004)), (x * .10 + rng.normal() * .1, 1, 0), .275 * rng.uniform(.75, 1), (0, 0, 0), 9, .15, rng); s.tube(pts, [.0015, .0010], C("#7c6a4c"), C("#8c8a5c"), 5)
        for j, t in enumerate(np.linspace(.04, .98, 9)):
            p, d = along(pts, t); F = frame(d, Z); sd = 1 if j % 2 else -1; young = rng.random() < .30 + .5 * (t > .8) + .15 * i; q = p + F[:, 0] * sd * .010 + Z * rng.uniform(.004, .018); s.tube(np.array([p, q]), [.0007, .0006], C("#8d8f58"), None, 4)
            s.leaf(rng.choice(lite if young else dark), q, unit(d + F[:, 0] * sd * rng.uniform(.3, 1.0)), unit(Z + d * -.25 + F[:, 0] * sd * .25 + rng.normal(size=3) * .12), rng.uniform(.040, .060) * (1 - .4 * t ** 3), curl=rng.uniform(.0, .5), fold=.12, gain=C(rng.choice(["#6d8f3d", "#7d9f49"] if young else ["#3f5b2e", "#4a6836", "#365027"])), var=.07, seg=(6, 6))


@card("ivy_strand", (-.055, 0, .055, .44), 1200, 2, ao=.025, cavity=.55)
def _(s, i):
    rng = s.rng; pts = curve((0, 0, 0), (.05 * (1 - 2 * i), 1, 0), .415, (0, 0, 0), 12, .22, rng); s.tube(pts, [.0015, .0008], C("#7c6a4c"), C("#93945f"), 5)
    for j, t in enumerate(np.linspace(.02, 1, 19)):
        p, d = along(pts, t); F = frame(d, Z); sd = 1 if j % 2 else -1; young = rng.random() < .25 + .6 * (t > .7); q = p + F[:, 0] * sd * .009 + Z * rng.uniform(.002, .012); s.tube(np.array([p, q]), [.0007, .0006], C("#8d8f58"), None, 4)
        s.leaf(rng.choice(["ivyl0", "ivyl1", "ivyl2", "ivyl3"] if young else ["ivyd0", "ivyd2", "ivyd0"]), q, unit(d * .9 + F[:, 0] * sd * rng.uniform(.4, .9)), unit(Z + rng.normal(size=3) * .18), rng.uniform(.034, .046) * (1 - .5 * t ** 2), curl=rng.uniform(0, .5), fold=.12, gain=C("#7d9f49" if young else rng.choice(["#3f5b2e", "#4a6836"])), var=.07, seg=(6, 6))


@card("dic", (-.040, 0, .040, .50), 1300, 2, ao=.015, cavity=.55)
def _(s, i):
    rng = s.rng
    for k in range(2 + i):
        x = (k - .5 * (1 + i)) * .016; pts = curve((x, 0, 0), (rng.normal() * .04, 1, 0), .485 * rng.uniform(.82, 1), (0, 0, 0), 16, .12, rng); s.tube(pts, [.0009, .0007], C("#a4ad98"), None, 5); n = 30
        for j in range(n):
            t = .01 + .99 * j / (n - 1); p, d = along(pts, t); F = frame(d, Z); sd = 1 if j % 2 else -1; o = unit(F[:, 0] * sd + d * rng.uniform(-.1, .5) + Z * rng.uniform(.1, .7)); q = p + o * rng.uniform(.005, .011); s.tube(np.array([p, q]), [.0005, .0005], C("#a4ad98"), None, 4); r = rng.uniform(.013, .019) * (1 - .35 * t ** 2); c = C(rng.choice(["#a8b4a4", "#98a693", "#b5bfb0"])) * rng.uniform(.88, 1.1)
            s.petal(q - o * r * .12, unit(o + d * .4), unit(Z + rng.normal(size=3) * .25), r * .92, r * 1.18, c * .92, c * 1.05, curl=rng.uniform(-.3, .3), cup=.35, shape=(.72, .97, 1, .93, .72, .30), rough=.85, trans=.5, nx=4)


@card("pebbles", (-.20, -.20, .20, .20), 1300, 1, ao=.012, cavity=.55, fixed=True)
def _(s, i):
    """natural round pebbles as pot cover, seen from above"""
    rng = s.rng; pal = ["#d8cfbf", "#c9bda8", "#e2dccf", "#b7a78f", "#a99c8a", "#d2c3a6", "#c4b9ab", "#efe9dd", "#9c9184"]; s.mesh([(-.3, -.3, -.013), (.3, -.3, -.013), (.3, .3, -.013), (-.3, .3, -.013)], [(0, 1, 2, 3)], C("#5a4a3a"), .95, 0)
    for lay, (z0, dim) in enumerate(((-.0075, .80), (0.0, 1.0))):       # two layers, dense random packing, big stones first
        P, R, k0 = np.zeros((2000, 2)), np.zeros(2000), 0
        for q in range(7000):
            r = (.0128 - .0074 * min(1, q / 4500) ** .5) * rng.uniform(.85, 1.1); p = rng.uniform(-.215, .215, 2)
            if (np.hypot(*(P[:k0] - p).T) > (R[:k0] + r) * .89).all(): P[k0], R[k0] = p, r; k0 += 1
        for p, r in zip(P[:k0], R[:k0]):
            n, m = 18, 10; u, v = np.meshgrid(np.arange(n) * 2 * math.pi / n, np.linspace(0, math.pi, m + 1)); d = np.stack([np.sin(v) * np.cos(u), np.sin(v) * np.sin(u), np.cos(v)], -1).reshape(-1, 3); k = rng.normal(size=(3, 3)) * 1.1; ph = rng.uniform(0, 6.283, 3); w = 1 + .055 * np.sin(d @ k.T + ph).sum(1) / 1.7; V = d * w[:, None] * r * np.array([1.12, rng.uniform(.74, 1.0), rng.uniform(.55, .78)]) @ rot(Z, rng.uniform(0, 6.283)).T; V = V @ rot(unit(rng.normal(size=3)), rng.normal() * .18).T
            c = C(pal[rng.integers(len(pal))]) * rng.uniform(.82, 1.08) * dim; g = np.sin(d @ (k.T * 3.1) + ph).sum(1) / 3; col = c * (1 + .10 * g + rng.normal(size=len(d)) * .05)[:, None]; F = [(j * n + i, (j + 1) * n + i, (j + 1) * n + (i + 1) % n, j * n + (i + 1) % n) for j in range(m) for i in range(n)]; s.mesh(V + np.r_[p, z0 + rng.uniform(-.002, .003)], F, col, rng.uniform(.52, .78), 0)


def coverage(a): return float((a > .5).mean())


def finish(name, d, win):
    """cavity shading + colour bleed, store"""
    from leaves import bleed
    c = CARDS[name]; o = d["r_raw"]; a = o["a"]; ao = np.clip(cv2.GaussianBlur(o["ao"], (0, 0), .7), 0, 1); rgb = o["rgb"] * (1 - c["cavity"] * (1 - ao))[..., None]
    np.savez_compressed(CELL / f"{name}.npz", rgb=(np.clip(lin2srgb(bleed(rgb, a)), 0, 1) * 255 + .5).astype(np.uint8), a=(np.clip(a, 0, 1) * 255 + .5).astype(np.uint8), n=((bleed(o["n"], a) * .5 + .5).clip(0, 1) * 255 + .5).astype(np.uint8), ao=(bleed(ao[..., None], a)[..., 0].clip(0, 1) * 255 + .5).astype(np.uint8), r=(bleed(o["r"][..., None], a)[..., 0].clip(0, 1) * 255 + .5).astype(np.uint8), t=(bleed(o["t"][..., None], a)[..., 0].clip(0, 1) * 255 + .5).astype(np.uint8), window=np.array(win))


def main(pref):
    for name, c in CARDS.items():
        if pref and not any(name.startswith(p) for p in pref): continue
        if not pref and (CELL / f"{name}.npz").exists(): continue
        t = time.time(); s = Scene(name); c["f"](s, c["i"]); x0, y0, x1, y1 = c["window"]
        if not c["fixed"]: lo, hi = bounds(s); e = 2.5 / c["ppm"]; x0, x1, y1 = lo[0] - e, hi[0] + e, hi[1] + e; y0 = y0 if y0 >= 0 or c["stem"] else lo[1] - e
        px = (int(round((x1 - x0) * c["ppm"])), int(round((y1 - y0) * c["ppm"]))); o = render(s, (x0, y0, x1, y1), px, c["ao"]); win = [x0, y0, x1, y1]
        if not c["fixed"]:      # trim the empty border
            m = o["a"] > .04; r, q = np.where(m.any(1))[0], np.where(m.any(0))[0]; a, b, d, g = max(r[0] - 2, 0), min(r[-1] + 3, px[1]), max(q[0] - 2, 0), min(q[-1] + 3, px[0]); b = px[1] if y0 >= 0 or c["stem"] else b; o = {k: v[a:b, d:g] for k, v in o.items()}; win = [x0 + d / c["ppm"], y1 - b / c["ppm"], x0 + g / c["ppm"], y1 - a / c["ppm"]]
        finish(name, {"r_raw": o}, win); print(f"{name} {o['a'].shape[::-1]} cover {coverage(o['a']):.2f} {time.time() - t:.1f}s", flush=True); continue


if __name__ == "__main__": main(sys.argv[1:])
