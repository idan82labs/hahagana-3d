"""Own paving, kerb and step stones: laying pattern + mineral body + wear, all from numpy height fields."""
from texkit import *


def _edge(k, d, chamfer, rough=.0004, joint=.004):
    """profile of a unit's edge (m, 0 on the face): chamfer, then the joint; d = distance to the edge"""
    d = d + k.band(.012) * rough + k.band(.004) * rough * .5; h = -np.maximum(0, chamfer - np.maximum(d, 0)); return d, np.where(d > 0, h, -chamfer - joint).astype(f32)


def paver_plaza():
    """1.2 x 0.6 m slabs of light grey, fine-bladed stone, half bond, 4 mm joints"""
    k = Kit("paver_plaza", 2.4, 2048); i, u, v, d = k.bond(1.2, .6, .5, .004); d, he = _edge(k, d, .0022, .0003); top = smooth(0, .002, d)
    cloud = k.shuffle(k.fbm(5, 60, 1.5), i); flow = k.shuffle(k.fbm(6, 300, 1.25, ax=1.6, ay=.5), i); vein = np.exp(-(k.shuffle(k.fbm(4, 120, 1.5, ax=1.5, ay=.6), i) / .05) ** 2) * smooth(-.2, 1.2, cloud)
    gi, gd, gp = k.grains(.0045); tone = k.r.standard_normal(len(gp)).astype(f32); g = tone[gi]; fine = k.band(.0025, .5); spark = (tone > 1.75)[gi]; dark = (tone < -1.7)[gi]
    slab = k.per(i, 0, 1, True); warm = k.per(i, 0, 1, True)
    L = .335 * np.exp(.055 * np.clip(slab, -1.6, 1.6) + .05 * cloud + .045 * flow - .10 * vein + .035 * g + .03 * fine + .16 * spark - .20 * dark)
    dust = smooth(-.4, 1.8, k.fbm(2, 40, 1.4)); rim = np.exp(-np.maximum(d, 0) / .012); L = L * (1 - .10 * rim * smooth(-1, 1.5, k.band(.05))) * (1 - .07 * dust)
    c = L[..., None] * (np.array([1.0, .985, .95], f32) + .018 * (.6 * warm + .5 * cloud)[..., None] * np.array([1, .2, -1], f32))
    sand = np.array([.20, .185, .16], f32) * np.exp(.25 * k.band(.003))[..., None]; c = mix(sand, c, top)
    h = he + top * (k.per(i, -.0004, .0004) + (u * k.per(i, -.0007, .0007) + v * k.per(i, -.0012, .0012)) + (.00006 * g + .00007 * fine - .00012 * dark) * (.7 + .5 * smooth(-1, 1, flow)) + .00025 * k.shuffle(k.fbm(6, 30, 2), i) - .0002 * vein) + (1 - top) * .0006 * k.band(.003)
    r = mix(.93, .60 + .035 * cloud + .03 * fine + .05 * dust - .04 * spark, top)
    c = fit(saturate(c / c.reshape(-1, 3).mean(0), 0), c.reshape(-1, 3).mean(0), .82)            # the render shows calm, neutral slabs
    finish("paver_plaza", c, r, h, normal=k.normal(h), ao=mix(1, k.ao(h, .012), .9))


def paver_brick():
    """20 x 10 cm red concrete pavers in running bond (as in the entrance render), long side along v, faded by the sun, sand joints"""
    k = Kit("paver_brick", 1.6, 2048); i, u, v, d = k.bond(.2, .1, .5, .0035, True); d, he = _edge(k, d, .0042, .0006, .003); top = smooth(0, .0015, d)
    P = np.stack([hexlin(h) for h in ("#965f54", "#875248", "#a56e5e", "#8f5b55", "#7a4a44", "#9d675d")]); m = int(i.max()) + 1; pick = P[k.r.choice(6, m, p=[.3, .2, .14, .16, .1, .1])] * np.exp(k.r.normal(0, .06, (m, 1)))
    c = pick[i].astype(f32); cloud = k.shuffle(k.fbm(6, 80, 1.4), i); gi, gd, gp = k.grains(.0022); g = k.r.standard_normal(len(gp)).astype(f32)[gi]; fine = k.band(.0018, .5); pit = k.shuffle(k.pits(.011, .0005, .0014, .8), i)
    wear = smooth(-.3, 1.4, k.shuffle(k.fbm(4, 50, 1.3), i) + k.per(i, -.8, .8)) * smooth(.004, .012, d)
    c = c * np.exp(.07 * cloud + .075 * g + .05 * fine)[..., None]; stone = np.array([.30, .235, .20], f32) * np.exp(.22 * g)[..., None]; c = mix(c, stone, sat(wear * (.20 + .30 * smooth(.6, 1.8, g))))
    dust = smooth(-.2, 1.8, k.fbm(2, 60, 1.3)); c = mix(c, np.array([.30, .25, .205], f32), .14 * dust); c *= (1 - .45 * pit)[..., None]; rim = np.exp(-np.maximum(d, 0) / .005); c *= (1 - .22 * rim)[..., None]
    sand = np.array([.235, .19, .145], f32) * np.exp(.3 * k.band(.0022))[..., None] * (.75 + .3 * smooth(-1, 1, k.fbm(4, 40, 1.3)))[..., None]; c = mix(sand, c, top)
    h = he + top * (k.per(i, -.0007, .0007) + u * k.per(i, -.006, .006) + v * k.per(i, -.008, .008) + (.00013 * g + .0001 * fine) * (1.15 - .5 * wear) - .0011 * pit) + (1 - top) * (.0008 * k.band(.0025) + .0012 * k.band(.04))
    r = mix(.95, .80 + .03 * fine + .03 * cloud - .07 * wear + .05 * dust, top); finish("paver_brick", c, r, h, normal=k.normal(h), ao=k.ao(h, .012), rdo=8)


def paver_grey():
    """20 x 10 cm grey pavers, 90 degree herringbone (drive-over bond), mixed batches, years of dust"""
    k = Kit("paver_grey", 1.6, 2048); i, u, v, d, H = k.herringbone(.1, .003); d, he = _edge(k, d, .0045, .0006, .003); top = smooth(0, .0015, d); m = int(i.max()) + 1
    P = np.stack([hexlin(h) for h in ("#9b978f", "#8d8a84", "#a6a198", "#838079", "#98928a")]); c = (P[k.r.choice(5, m, p=[.34, .24, .18, .12, .12])] * np.exp(k.r.normal(0, .05, (m, 1))))[i].astype(f32)
    cloud = k.shuffle(k.fbm(6, 80, 1.4), i); gi, gd, gp = k.grains(.0024); g = k.r.standard_normal(len(gp)).astype(f32)[gi]; fine = k.band(.0018, .5); pit = k.shuffle(k.pits(.011, .0005, .0015, .8), i); wear = smooth(-.4, 1.3, k.shuffle(k.fbm(4, 50, 1.3), i) + k.per(i, -.7, .7)) * smooth(.004, .012, d)
    c = c * np.exp(.065 * cloud + .07 * g + .05 * fine)[..., None]; c = mix(c, np.array([.33, .31, .27], f32) * np.exp(.35 * g)[..., None], sat(wear * (.2 + .32 * smooth(.6, 1.8, g)))); c *= (1 - .45 * pit)[..., None]
    dust = smooth(-.3, 1.8, k.fbm(2, 60, 1.3)); c = mix(c, np.array([.34, .295, .235], f32), .13 * dust); c *= (1 - .22 * np.exp(-np.maximum(d, 0) / .005))[..., None]; stain = smooth(1.0, 2.2, k.fbm(3, 60, 1.5)); c *= (1 - .16 * stain)[..., None]
    sand = np.array([.215, .185, .145], f32) * np.exp(.3 * k.band(.0022))[..., None]; c = mix(sand, c, top)
    h = he + top * (k.per(i, -.0007, .0007) + u * k.per(i, -.006, .006) + v * k.per(i, -.008, .008) + (.00013 * g + .0001 * fine) * (1.15 - .5 * wear) - .0011 * pit) + (1 - top) * (.0008 * k.band(.0025) + .0012 * k.band(.04))
    r = mix(.95, .79 + .03 * fine + .03 * cloud - .07 * wear + .04 * dust, top); finish("paver_grey", c, r, h, normal=k.normal(h), ao=k.ao(h, .012), rdo=8)


def _granite(k, sizes=(.0036, .0021, .0012)):
    """medium-grained grey granite: feldspar, quartz, biotite. Returns colour, darkness of biotite, relief id tones"""
    a, ad, ap = k.grains(sizes[0], warp=.8); b, bd, bp = k.grains(sizes[1], warp=.8); e, ed, ep = k.grains(sizes[2], warp=.8); ra, rb, re = (k.r.random(len(p)).astype(f32) for p in (ap, bp, ep)); mica = k.fbm(10, 90, 1.0)
    feld = np.array([.60, .585, .555], f32); quartz = np.array([.36, .355, .345], f32); bio = np.array([.045, .044, .046], f32)
    c = mix(quartz, feld, (ra[a] > .42).astype(f32)) * (.82 + .36 * rb[b])[..., None]; c = mix(c, feld * 1.12, ((rb[b] > .8) & (ra[a] > .3)).astype(f32) * .7); bi = ((re[e] + .06 * mica > .86) | ((rb[b] < .085 + .03 * mica))).astype(f32); bi = k.blur(bi, .00025); return mix(c, bio, sat(bi * 1.1) * .9), bi, ra[a] * .5 + rb[b] * .5


def granite_flamed():
    """light grey granite, flamed: crystals popped, crisp but not sharp"""
    k = Kit("granite_flamed", .8, 2048); c, bi, t = _granite(k); cloud = k.fbm(3, 40, 1.3); c = c * np.exp(.05 * cloud + .05 * k.band(.0015))[..., None]; c = fit(c, np.array([.355, .35, .335], f32), .78)
    h = .00026 * k.blur(t, .0004) + .00012 * k.band(.003, .6) + .00012 * k.band(.0012, .5) - .00012 * bi + .00014 * k.band(.012, .5); r = .66 + .1 * (t - .5) - .16 * bi + .03 * cloud; finish("granite_flamed", c, r, h, normal=k.normal(h), ao=k.ao(h, .004), r0=.65, noisy=True, white="level")          # true colours: also used with other tints by the facade team


def deck_porcelain():
    """1.2 x 0.6 m outdoor porcelain, sand-beige with a rose cast, linear vein-cut travertine print, 3 mm grout"""
    k = Kit("deck_porcelain", 2.4, 2048); i, u, v, d = k.bond(1.2, .6, .5, .003); d, he = _edge(k, d, .0010, .0001, .0012); top = smooth(0, .0014, d)
    wob = k.fbm(2, 14, 2) * .012; S = lambda a: k.shuffle(a, i); w = lambda a: S(k.warp(a, 0 * wob, wob)); band = w(k.fbm(5, 160, 1.1, ay=.06)); thin = w(k.fbm(40, 700, .6, ay=.05)); cloud = S(k.fbm(3, 50, 1.5, ay=.7)); hair = w(k.fbm(12, 500, .9, ay=.07))
    slit = smooth(1.5, 2.3, thin) * smooth(-.2, .8, S(k.fbm(20, 200, .9, ay=.35)))                     # travertine pores, printed and slightly pressed
    L = np.exp(.075 * band + .035 * thin + .045 * cloud + .045 * k.per(i, 0, 1, True).clip(-1.5, 1.5) - .16 * slit - .10 * np.exp(-(hair / .06) ** 2)); a, b = np.array([.585, .475, .368], f32), np.array([.52, .428, .342], f32)
    c = mix(a, b, smooth(-1.4, 1.4, band * .7 + cloud * .5)) * L[..., None]; c *= (1 + .012 * k.band(.0025))[..., None]; dirt = smooth(0, 2, k.fbm(2, 40, 1.4)); c *= (1 - .05 * dirt)[..., None]
    grout = np.array([.36, .315, .265], f32) * np.exp(.10 * k.band(.004) + .10 * k.fbm(3, 30, 1.3))[..., None]; c = mix(grout, c, top)
    h = he + top * (k.per(i, -.0002, .0002) + v * k.per(i, -.0006, .0006) + .00005 * thin + .00006 * band - .00022 * slit + .00003 * k.band(.003, .5) + .00015 * S(k.fbm(5, 40, 1.8))) + (1 - top) * .0002 * k.band(.003)
    r = mix(.9, .56 + .02 * band + .06 * slit + .05 * dirt + .015 * k.band(.0025), top); finish("deck_porcelain", c, r, h, normal=k.normal(h), ao=mix(1, k.ao(h, .008), .85))


def _cast(k, L0, contrast=1.0, pitk=1.0):
    """steel-mould cast concrete with sand skin and small air voids: (albedo, height, pits, cloud)"""
    cloud = k.fbm(2, 40, 1.2); mott = k.fbm(12, 200, .9); gi, gd, gp = k.grains(.0021); g = k.r.standard_normal(len(gp)).astype(f32)[gi]; pit = np.maximum(k.pits(.034, .0008, .0026, .6, power=2.5), k.pits(.012, .0004, .0010, .5)) * pitk
    L = L0 * np.exp(contrast * (.028 * cloud + .028 * mott + .055 * g + .04 * k.band(.0015, .5))); c = L[..., None] * (np.array([1.02, .99, .925], f32) + .012 * cloud[..., None] * np.array([1, .2, -1], f32)); c *= (1 - .5 * pit)[..., None]
    h = .00008 * g + .00006 * k.band(.0015, .5) + .0003 * k.fbm(3, 14, 1.6) + .00007 * mott - .0013 * pit; return c, h, pit, cloud


def curb_concrete():
    """pressed kerb stone, weathered: dust in the skin, a few rubbed-off spots with fine aggregate"""
    k = Kit("curb_concrete", 1.7, 2048); c, h, pit, cloud = _cast(k, .37); w = smooth(.3, 2.2, k.fbm(4, 260, 1.05)); c *= (1 - .10 * w)[..., None]; e = smooth(1.75, 2.1, k.fbm(7, 340, 1.0)); gi, gd, gp = k.grains(.005); a = k.r.standard_normal(len(gp)).astype(f32)[gi]
    h = h - e * (.0007 + .0002 * a); c = mix(c, c * np.array([.80, .78, .74], f32) * np.exp(.16 * a)[..., None], e); finish("curb_concrete", c, .80 + .02 * cloud + .05 * e, h, normal=k.normal(h), ao=k.ao(h, .008))


def _curb_paint(name, paint, fade=1.0, gain=1.0):
    """road paint brushed on a kerb: two coats, scuffs down to the concrete, tyre dirt. 1.7 m, so 1 m stones of one colour never show the same part"""
    k = Kit("curb_paint", 1.7, 2048); c0, h0, pit, cloud = _cast(k, .33, 1.2, .8); w = .8 * k.fbm(6, 480, .95) + .75 * k.fbm(1.5, 8, 1.0) + .12 * k.band(.004); s = k.fbm(5, 420, .95, ay=.3); chip = smooth(2.22, 2.34, w + .25 * np.maximum(s, 0)); thin = smooth(1.1, 2.3, w + .25 * np.maximum(s, 0)) * (1 - chip)
    brush = k.fbm(20, 420, .7, ay=.08); p = hexlin(paint); q = p * np.exp(.035 * cloud + .02 * brush)[..., None]; q = mix(q, p * .7 + .045, thin * .5); dirt = sat(.55 * smooth(-.2, 2.4, k.fbm(2, 160, 1.15)) + .40 * smooth(.8, 2.4, s) * smooth(-.5, 1.5, w)); q = mix(q, np.array([.135, .12, .105], f32), dirt * .42); c = mix(q, c0 * .86, chip)
    step = k.blur(1 - chip, .0005) * .0004; h = h0 * (.55 + .45 * chip) + step + .00004 * brush * (1 - chip); r = mix(.50 + .08 * thin + .20 * dirt + .02 * brush, .82, chip); finish(name, saturate(c, fade) * gain, r, h, normal=k.normal(h), ao=k.ao(h, .008))


def curb_red(): _curb_paint("curb_red", "#a8372c", .66, 1.12)
def curb_white(): _curb_paint("curb_white", "#dedbd2")
