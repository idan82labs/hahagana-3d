"""Own facade and wall finishes: cast concrete, cladding panels, stone sign band, mineral render, GRC planters, painted sheet, boards, parasol canvas."""
from texkit import *
from cc0 import scan
from gen_ground import _amp, _grade


def _concrete(k, cloudk=1.0, pore=1.0, big=.0045):
    """in-situ concrete skin (log-albedo modulation, height, void mask)"""
    patch = smooth(-.8, 1.4, k.fbm(2, 14, 1.2)); cloud = k.fbm(2, 90, 1.35); mott = k.fbm(9, 360, .95) * (.35 + .75 * patch); fine = k.fbm(40, 800, .5); milk = smooth(.5, 2.2, k.fbm(4, 260, 1.0)); drip = k.fbm(5, 300, .95, ax=.35, ay=1.8)
    pit = np.maximum(k.pits(.060, .0012, big, .75, power=3.0), k.pits(.017, .0004, .0012, .55, power=2.0)) * pore; halo = k.blur(pit, .004) * 1.2
    l = cloudk * (.040 * cloud + .040 * mott + .026 * fine + .045 * (milk - .3) + .018 * drip) - .06 * sat(halo); h = .0003 * k.fbm(3, 16, 1.6) + .00006 * fine + .00004 * mott + .00003 * k.band(.002) + .00006 * milk - .0022 * pit; return l, h, pit, cloud


def concrete_light():
    """light in-situ / precast concrete without joints: retaining walls, columns, kerb walls"""
    k = Kit("concrete_light", 3.0, 2048); l, h, pit, cloud = _concrete(k, cloudk=.8); c = .50 * np.exp(l)[..., None] * np.array([1.02, .99, .925], f32); st = smooth(.9, 2.4, k.fbm(3, 160, 1.0, ay=2.5)); c *= (1 - .07 * st)[..., None]; c = mix(c, c * .38, sat(pit * .9)); finish("concrete_light", c, .82 + .025 * cloud + .05 * pit, h, normal=k.normal(h), ao=k.ao(h, .008))


def concrete_fair():
    """fair-faced concrete, film-faced ply: 1.2 x 1.2 m panel grid with hairline seams, four sealed tie holes per panel (0.6 m grid)"""
    k = Kit("concrete_fair", 2.4, 2048); l, h, pit, cloud = _concrete(k, cloudk=1.0, pore=.8, big=.0035); a = 1.2; i = (np.floor(k.x / a).astype(int) + 2 * np.floor(k.y / a).astype(int)); u = np.mod(k.x, a) - a / 2; v = np.mod(k.y, a) - a / 2
    e = a / 2 - np.maximum(np.abs(u), np.abs(v)) + .0004 * k.band(.03) + .0003 * k.band(.008); e2 = a / 2 - np.minimum(np.abs(u), np.abs(v)); seam = 1 - smooth(.0008, .0026, e); leak = np.exp(-np.maximum(e, 0) / .010) * smooth(-.3, 1.4, k.fbm(6, 120, 1.0))
    r = np.hypot(np.abs(u) - .3, np.abs(v) - .3); hole = 1 - smooth(.0118, .0128, r); ring = np.exp(-((r - .0145) / .0016) ** 2); plug = hole * smooth(.0, .0118, .0118 - r + .003)
    l = l + k.per(i, -.022, .022) - .22 * seam - .13 * leak - .10 * ring - .34 * hole; c = .43 * np.exp(l)[..., None] * np.array([1.02, 1.0, .94], f32); c = mix(c, c * .36, sat(pit * .9))
    h = h + k.per(i, -.0005, .0005) - .0011 * seam - .0075 * hole + .0002 * ring + .0004 * leak * np.maximum(k.band(.006), 0); finish("concrete_fair", c, .74 + .03 * cloud + .10 * hole + .08 * leak, h, normal=k.normal(h), ao=k.ao(h, .015))


def concrete_board():
    """board-marked concrete: vertical rough-sawn boards ~12 cm, offset 0-3 mm, saw and grain print, fins and grout runs in the joints"""
    k = Kit("concrete_board", 2.4, 2048); l, h, pit, cloud = _concrete(k, cloudk=1.05, pore=1.0); w = np.array([.118, .124, .115, .121, .126, .113, .120, .117, .125, .119, .122, .116, .121, .114, .127, .118, .123, .119, .122, .120]); w = np.cumsum(w * k.tile / w.sum()); x = np.mod(k.x + .0008 * k.fbm(1, 8, 1.5, ax=.2, ay=1), k.tile)
    i = np.searchsorted(w, x[0] * 0 + x).clip(0, len(w) - 1); lo = np.concatenate([[0], w[:-1]])[i]; wd = np.diff(np.concatenate([[0], w]))[i]; t = (x - lo) / wd; e = (np.minimum(t, 1 - t) * wd).astype(f32)
    # butt joints: boards 2.4 m long, staggered
    yj = k.per(i, 0, k.tile); dy = np.abs(np.mod(k.y - yj + k.tile / 2, k.tile) - k.tile / 2); seg = i; eb = np.minimum(e, dy + .0004 * k.band(.01))
    q = k.points(.45, 1.0); kd = k.cells(q, 1)[0][..., 0]; kn = np.exp(-(kd / .030) ** 2)          # grain: growth rings, long and slightly wavy, bent around knots
    ph = k.shuffle(k.fbm(1, 9, 1.7, ax=.7, ay=1.8), i); g = np.sin(2 * np.pi * (k.per(i, 45, 95) * (x - lo) + 1.5 * ph + 2.2 * kn)); grain = .75 * (.5 + .5 * g) ** 2 + .22 * k.shuffle(k.streak(.0010, .006, .5, .3), i)
    saw = k.shuffle(k.fbm(60, 260, .3, ax=1.0, ay=.06), i); joint = 1 - smooth(.0006, .0026, eb); fin = np.exp(-((eb - .0004) / .0011) ** 2) * smooth(.1, 1.0, k.fbm(4, 40, 1.0, ax=.3)); leak = np.exp(-e / .007) * smooth(-.3, 1.4, k.fbm(5, 120, 1.0, ax=.4))
    l = l + k.per(seg, -.10, .10) - .16 * joint - .13 * leak + .075 * (grain - .5) + .016 * saw; run = smooth(.8, 2.4, k.fbm(5, 200, 1.0, ax=.12, ay=1.0)); l -= .16 * run; c = .385 * np.exp(l)[..., None] * np.array([1.02, 1.0, .935], f32); c = mix(c, c * .36, sat(pit * .9))
    h = h + k.per(seg, -.0022, .0022) + (x - lo - wd / 2) * k.per(i, -.016, .016) + .00055 * grain + .00008 * saw - .0009 * joint + .0024 * fin; finish("concrete_board", c, .84 + .025 * cloud + .03 * leak, h, normal=k.normal(h), ao=k.ao(h, .015), white="level")          # true colours: other teams tint this set themselves


def clad_rear():
    """large solid panels, warm off-white, through-coloured mineral board: sanded face, faint vertical clouding. Joints are geometry"""
    k = Kit("clad_rear", 3.0, 2048); cl = k.fbm(2, 40, 1.3); v = k.fbm(3, 300, 1.05, ax=.14, ay=1.4); f = k.band(.0022, .5); fib = k.fbm(60, 900, .4, ax=.12, ay=1.0); fl = k.pits(.024, .0005, .0014, .6)
    l = .010 * cl + .016 * v + .008 * f + .008 * fib - .05 * fl; dust = smooth(.4, 2.4, k.fbm(4, 220, 1.0, ax=.18, ay=1.5)); l -= .035 * dust; c = .735 * np.exp(l)[..., None] * (np.array([1.02, .985, .915], f32) + .006 * cl[..., None] * np.array([1, .3, -1], f32))
    h = .000018 * f + .00002 * fib + .00012 * k.fbm(2, 8, 1.5) - .00008 * fl; finish("clad_rear", c, .60 + .02 * v + .015 * f + .06 * dust, h, normal=k.normal(h), ao=np.ones_like(l) - .15 * fl)


def panel_dark():
    """dark slate-like stone of the shop sign band (entrance render): mottled body, thin cleft layers with crisp edges, soft water marks running down, a few hairlines, light flecks. 3.6 m, so a panel never shows the same part twice"""
    k = Kit("panel_dark", 3.6, 1024); cl = k.fbm(1.8, 26, 1.4); wob = k.fbm(2, 40, 1.5, ax=.7, ay=1) * .014; W = lambda x: k.warp(x, wob, 0 * wob); part = lambda: smooth(-.4, .9, k.fbm(2.5, 16, 1.0)); busy = smooth(-.5, 1.3, k.fbm(2, 10, 1.0, ay=.6)); mo = k.fbm(9, 200, 1.1, ax=1.2, ay=.8)
    s1 = W(k.streak(.03, .20, .9, .7, 1.0)) * (.15 + busy); s2 = W(k.streak(.006, .04, .45, .5, 1.0)) * (.1 + .9 * busy); light = smooth(.8, 2.6, W(k.streak(.014, .09, .8, .7, 1.1)) + .35 * mo) * part(); dark = smooth(.8, 2.6, W(k.streak(.02, .11, .9, .7, 1.1)) + .3 * mo) * part()
    q = k.fbm(3, 120, 1.45, ax=1.1, ay=.75); seen = smooth(-.3, 1.0, k.fbm(2, 14, 1.0)); lay = sum(smooth(-.02, .02, q - a) for a in (-1.3, -.45, .4, 1.25)); rim = sum(np.exp(-((q - a - .02) / .022) ** 2) for a in (-1.3, -.45, .4, 1.25)) * seen
    m = k.fbm(60, 900, .5); vein = np.maximum(*(np.exp(-(k.fbm(3, 160, 1.5, ax=.6, ay=1.3) / .006) ** 2) * smooth(.7, 1.7, k.fbm(3, 30, 1.0)) for _ in (0, 1))); scr = smooth(2.5, 3.1, k.fbm(14, 700, .6, ax=.10, ay=1.6)) + smooth(2.6, 3.2, k.fbm(14, 700, .6, ax=1.5, ay=.14))
    fl = k.pits(.045, .0024, .0060, .40, soft=.5); pt = k.pits(.06, .0024, .0050, .35)
    l = .10 * cl + .095 * mo + .075 * s1 + .04 * s2 + .05 * m + .075 * (lay - 2) * (.3 + .7 * seen) - .30 * dark; L = .057 * np.exp(l) + .010 * rim + .030 * light + .026 * vein + .022 * scr + .040 * fl; c = np.repeat((L * (1 - .3 * pt))[..., None], 3, 2) * np.array([1.0, .985, .975], f32)
    h = .00035 * k.blur(lay * seen, .002) + .00005 * m + .00006 * mo - .0003 * pt - .00006 * (vein + scr); r = .50 + .02 * cl + .025 * mo + .02 * s1 + .02 * m + .10 * pt + .05 * (vein + scr) + .07 * light - .03 * dark; finish("panel_dark", c, r, h, normal=k.normal(h), ao=1 - .4 * pt)


def stucco():
    """coloured mineral render, 1.5 mm grain, float-rubbed; faint day joints of the trowel, dust streaks. Neutral, tinted per building"""
    k = Kit("stucco", 2.0, 2048); p = k.points(.0031, .9); d, i = k.cells(p, 1); s = k.r.random(len(p)).astype(f32); keep = (s > .25)[i[..., 0]]; bump = np.sqrt(np.maximum(0, 1 - (d[..., 0] / .0019) ** 2)) * keep * (.55 + .6 * s[i[..., 0]]); drag = k.fbm(50, 500, .4); wv = k.fbm(3, 24, 1.4); gr = k.pits(.013, .0006, .0016, .55, soft=.8)
    rub = k.warp(k.fbm(60, 420, .5, ay=.22), wv * .02, np.roll(wv, 512, 1) * .02); h = .0009 * bump + .00025 * drag + .00026 * wv + .00020 * rub - .0012 * gr; cl = k.fbm(2, 60, 1.2); st = smooth(.3, 2.2, k.fbm(6, 320, .95, ax=.10, ay=1.0))
    c = .80 * np.exp(.020 * cl + .035 * (bump - .4) + .015 * drag - .10 * gr - .065 * st)[..., None] * mix(np.array([1, 1, 1], f32), np.array([1.0, .975, .93], f32), st); finish("stucco", c, .90 + .02 * cl, h, normal=k.normal(h), ao=k.ao(h, .004), noisy=True)


def grc_smooth():
    """planters: smooth glass-fibre concrete, tiny pinholes, soft clouds. Neutral light, tinted"""
    k = Kit("grc_smooth", 1.6, 2048); cl = k.fbm(2, 50, 1.25); m = k.fbm(16, 400, .8); pit = k.pits(.019, .0004, .0013, .5, power=2.5); f = k.band(.0014, .5); l = .035 * cl + .022 * m + .018 * f - .30 * pit; c = .72 * np.exp(l)[..., None] * (np.array([1.01, .995, .965], f32) + .008 * cl[..., None] * np.array([1, .3, -1], f32))
    h = .00003 * f + .00003 * m + .0002 * k.fbm(2, 10, 1.5) - .0008 * pit; finish("grc_smooth", c, .68 + .03 * cl + .015 * f, h, normal=k.normal(h), ao=1 - .5 * pit)


def hoarding():
    """site fence of painted micro-rib steel sheet: ribs every 10 cm along v, fixings, splashed dust and rub marks"""
    k = Kit("hoarding", 2.0, 2048); P = .1; u = np.mod(k.x, P) - P / 2; prof = smooth(.017, .010, np.abs(u)) * .005; half = np.mod(k.x, 1.0); lap = np.exp(-((half - .002) / .0012) ** 2); X = np.abs(np.mod(k.x + P / 2, .2) - .1); Y = np.abs(np.mod(k.y, 1.0) - .5); r = np.hypot(X, Y); hd = np.sqrt(np.maximum(0, 1 - (r / .0055) ** 2)); ws = 1 - smooth(.0072, .0080, r)
    oil = k.fbm(2, 12, 1.3); peel = k.band(.0016, .5); dust = sat(.35 * smooth(-.2, 2, k.fbm(3, 300, 1.0)) + .45 * smooth(.6, 2.4, k.fbm(5, 420, .95, ax=.12, ay=1.0)) + .10 * smooth(.012, .018, np.abs(u))); scr = smooth(2.0, 2.5, k.fbm(20, 600, .6, ay=.10)) * smooth(.3, 1.4, k.fbm(2, 12, 1))
    c = np.array([.76, .765, .755], f32) * (1 + .006 * oil)[..., None]; c = mix(c, np.array([.42, .36, .28], f32), .30 * dust); c = mix(c, np.array([.42, .42, .42], f32), .35 * scr); c = mix(c, np.array([.55, .55, .54], f32), ws * .6); c *= (1 - .35 * lap)[..., None]
    h = prof + .0004 * oil * .5 + .0000035 * peel + .0009 * ws + .0032 * hd - .0008 * lap; finish("hoarding", c, .42 + .30 * dust + .15 * scr, h, normal=k.normal(h), ao=k.ao(h, .02), height=rng01(prof))


def wood_fence():
    """weathered softwood boards, vertical (scan), greyed by the sun"""
    s = scan("old_planks_02"); k = Kit("wood_fence", 2.0, 2048); c = _grade(s, "#8a7158", .95, .72, 160, .5); up = rng01(s["height"]); c = mix(c, lum(c)[..., None] * np.array([1.06, 1.0, .92], f32), .30 * smooth(-.8, 1.6, k.fbm(3, 200, 1.0, ax=.2, ay=1))); finish("wood_fence", c, .80 + .08 * (1 - up), normal=_amp(s["normal"], 1.0), ao=s["ao"], height=up, relief=.012, own=False)


def wood_ipe():
    """oiled ipe, one continuous flitch, grain along v (boards and gaps are geometry): long interlocked stripes, fine vessel lines"""
    k = Kit("wood_ipe", 1.2, 2048); wob = k.fbm(1, 5, 1.8, ax=.6, ay=1.0) * .006; R = lambda a: k.warp(a, wob, 0 * wob); band = R(k.fbm(4, 150, 1.0, ax=.12, ay=9.)); fine = R(k.fbm(40, 1000, .3, ax=.05, ay=3.)); fl = R(k.fbm(8, 300, .7, ax=.09, ay=6.)); por = smooth(1.35, 2.3, R(k.fbm(120, 1000, .1, ax=.12, ay=3.4))); chat = k.fbm(4, 40, 1.0, ay=.5) * smooth(-.2, 1.4, R(k.fbm(3, 30, 1.0, ax=.3, ay=4.)))
    t = .46 + .20 * band + .11 * fl + .035 * chat; c = mix(mix(hexlin("#4a2d1c"), hexlin("#7f5033"), sat(t * 1.25)), hexlin("#a27549"), sat(t * 1.3 - .72) * .8); c = c * np.exp(.055 * fine + .045 * chat)[..., None] * (1 - .40 * por)[..., None]; c = mix(c, lum(c)[..., None] * np.array([1.18, 1.0, .78], f32), .16)
    h = -.00013 * por + .00003 * fine + .00005 * band; finish("wood_ipe", c, .52 + .08 * por + .03 * fine - .02 * band, h, normal=k.normal(h), ao=1 - .35 * por)


def _canvas(k, yarn):
    """solution-dyed acrylic in plain weave: (height, over/under, thread shade)"""
    n = round(k.tile / yarn / 2) * 2; y = k.tile / n; wx = .10 * y * k.fbm(8, 60, 1.0); wy = .10 * y * k.fbm(8, 60, 1.0); X, Y = k.x + wx, k.y + wy; i = np.floor(X / y).astype(int) % n; j = np.floor(Y / y).astype(int) % n; u = np.mod(X, y) / y - .5; v = np.mod(Y, y) / y - .5; over = (i + j) % 2 == 0
    warp = np.sqrt(np.maximum(0, 1 - (u / .56) ** 2)) * (.62 + .38 * np.cos(np.pi * v)) ; weft = np.sqrt(np.maximum(0, 1 - (v / .56) ** 2)) * (.62 + .38 * np.cos(np.pi * u)); s = np.where(over, warp, weft); a = k.r.normal(0, 1, n).astype(f32)[i]; b = k.r.normal(0, 1, n).astype(f32)[j]; tw = np.where(over, np.sin(2 * np.pi * (v * 2.2 + u * 1.1)), np.sin(2 * np.pi * (u * 2.2 - v * 1.1))); return (s * .00026 + tw * .00001).astype(f32), over, np.where(over, a, b), s, y


def canvas():
    """parasol fabric (tint)"""
    k = Kit("canvas", .32, 2048); h, over, th, s, y = _canvas(k, .00125); c = .85 * np.exp(.022 * th + .02 * k.fbm(3, 60, 1.0) + .16 * (s - .8))[..., None] * np.ones(3, f32); finish("canvas", c, .86 + .03 * (1 - s), h, normal=k.normal(h), ao=sat(.55 + .5 * s), soft=.5, rdo=5)


def canvas_stripe():
    """block-striped parasol: 8 cm natural white / 8 cm sand, stripes along v"""
    k = Kit("canvas_stripe", .32, 2048); h, over, th, s, y = _canvas(k, .00125); i = np.floor(k.x / y); w = (np.mod(i * y + y / 2, .16) < .08); m = np.where(over, w, np.mod(k.x, .16) < .08)[..., None]; a, b = np.array([.80, .775, .715], f32), np.array([.50, .385, .255], f32); c = np.where(m, a, b) * np.exp(.022 * th + .02 * k.fbm(3, 60, 1.0) + .16 * (s - .8))[..., None]
    finish("canvas_stripe", c, .86 + .03 * (1 - s), h, normal=k.normal(h), ao=sat(.55 + .5 * s), soft=.5, rdo=5)
