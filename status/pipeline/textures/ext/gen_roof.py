"""Own roof coverings; v runs up the slope."""
from texkit import *


def roof_tile_red():
    """interlocking Marseille clay tiles, 21 x 33.6 cm exposed, half bond; sun-bleached, black lichen on the lower edges"""
    k = Kit("roof_tile_red", 1.68, 2048); W, L = .21, .336; j = np.floor(k.y / L).astype(int); o = (j % 2) * W / 2; i = np.floor((k.x + o) / W).astype(int); ident = (j % 5) * 8 + i % 8; u = np.mod(k.x + o, W) + k.per(ident, -.0012, .0012); v = np.mod(k.y, L) + k.per(ident, -.0025, .0025) + .0008 * k.band(.02)
    b = lambda c, w: np.exp(-(np.abs(u - c) / w) ** 2.6); ribs = .017 * b(.012, .011) + .015 * b(.111, .0105) + .006 * b(.030, .006) + .009 * b(W - .004, .010); pan = -.010 * (np.exp(-((u - .064) / .030) ** 2) + np.exp(-((u - .160) / .030) ** 2)); lip = .006 * np.exp(-((v - .010) / .009) ** 2) * (1 - b(.012, .012)); nose = np.exp(-((np.hypot(u - .062, (v - .030) * .8)) / .016) ** 2) * .004 + np.exp(-((np.hypot(u - .160, (v - .030) * .8)) / .016) ** 2) * .004
    edge = np.minimum(u, W - u); prof = ribs + pan + lip + nose + .026 * (1 - np.clip(v / L, 0, 1)); prof = prof - .010 * (1 - smooth(.0, .0016, edge)); step = 1 - smooth(0, .003, v); prof = prof - .026 * step * (v < .003); prof = k.blur(prof.astype(f32), .0009)
    m = int(ident.max()) + 1; P = np.stack([hexlin(h) for h in ("#b0583d", "#a34f38", "#bb6547", "#96493a", "#c07254")]); base = (P[k.r.choice(5, m, p=[.36, .24, .2, .1, .1])] * np.exp(k.r.normal(0, .07, (m, 1))))[ident].astype(f32); cl = k.shuffle(k.fbm(6, 200, 1.1), ident); g = k.band(.0018, .5); st = k.fbm(5, 400, .95, ax=.35, ay=1.0)
    low = np.exp(-v / .045); lich = smooth(.55, 1.6, .75 * k.fbm(9, 380, .9) + .9 * low + .5 * k.per(ident, -1, 1)); pale = smooth(.1, 1.9, st + .4 * unit(ribs)); c = base * np.exp(.07 * cl + .035 * g)[..., None]; c = mix(c, np.array([.50, .33, .235], f32), .26 * pale); c = mix(c, np.array([.060, .052, .046], f32), .55 * lich); occ = k.ao(prof, .035, steps=9); c *= (.55 + .45 * occ)[..., None]
    h = prof + .00012 * g + .0003 * cl; finish("roof_tile_red", c, .80 + .10 * lich + .03 * g, h, normal=k.normal(h), ao=occ, height=rng01(prof), rdo=5)


def roof_membrane():
    """light grey-white single-ply membrane, 2 m sheets welded along v, end laps, soft wrinkles, dust and dried puddles"""
    k = Kit("roof_membrane", 4.0, 2048); x = k.x + .004 * k.fbm(1, 8, 1.6); s = np.mod(x, 2.0); d = np.minimum(s, 2.0 - s); lap = smooth(.0, .003, s) ; col = np.floor(x / 2.0).astype(int) % 2; y0 = np.array([1.1, 3.05], f32)[col]; dy = np.mod(k.y - y0 + .003 * k.fbm(1, 10, 1.5) + 2, 4) - 2
    weld = np.exp(-((s - .012) / .010) ** 2) + np.exp(-((dy - .012) / .010) ** 2); ed = np.minimum(np.abs(s - 0), np.abs(s - 2.0)); edge = np.exp(-(np.minimum(ed, np.abs(dy)) / .0045) ** 2); wr = k.fbm(3, 40, 1.2, ax=.6, ay=1.4); rid = np.maximum(0, 1 - np.abs(k.fbm(2, 16, 1.5)) / .10) ** 2 * smooth(.3, 1.4, k.fbm(2, 10, 1.2))
    p = k.fbm(1, 26, 1.6); pud = smooth(.55, .75, p); ring = np.exp(-((p - .66) / .055) ** 2) + .6 * np.exp(-((p - .92) / .04) ** 2); dust = sat(.30 + .20 * k.fbm(3, 200, 1.0) + .35 * pud * (.6 + .4 * unit(k.fbm(8, 200, 1))) + .40 * np.exp(-np.abs(s - .02) / .05) * smooth(-.5, 1.2, k.fbm(4, 120, 1)))
    scuff = smooth(1.7, 2.3, k.fbm(8, 500, .8)); c = np.array([.68, .675, .65], f32) * np.exp(.018 * k.fbm(2, 60, 1.1) + .02 * k.band(.009, .5))[..., None]; c = mix(c, np.array([.36, .31, .245], f32), .42 * dust); c = mix(c, np.array([.22, .195, .165], f32), .34 * ring * smooth(-.8, .8, k.fbm(5, 60, 1))); c = mix(c, np.array([.20, .19, .18], f32), .30 * edge + .22 * scuff)
    h = .0016 * (s < .05) * lap + .0011 * wr * .35 + .0028 * rid - .0007 * weld + .0010 * smooth(-.003, 0, dy) * (dy < .05) + .00008 * k.band(.009); finish("roof_membrane", c, .74 + .16 * dust - .10 * weld, h, normal=k.normal(k.blur(h, .002)), ao=mix(1, k.ao(h, .02), .9))


def roof_bitumen():
    """torch-on bitumen with light mineral granules, 1 m rolls along v, bleed-out at the laps, patched and dusty"""
    k = Kit("roof_bitumen", 4.0, 2048); x = k.x + .006 * k.fbm(1, 10, 1.5); s = np.mod(x, 1.0); col = np.floor(x).astype(int) % 4; y0 = np.array([.6, 2.9, 1.5, 3.6], f32)[col]; dy = np.mod(k.y - y0 + .004 * k.fbm(1, 10, 1.5) + 2, 4) - 2; bw = .009 + .007 * np.maximum(0, k.fbm(6, 160, .8)); a = np.minimum(np.where(s > .5, 1 - s, 9), np.where(dy < 0, -dy, 9)); bleed = 1 - smooth(bw * .7, bw, a)
    g = k.white() * .8 + k.band(.006, .6) * .6; bald = smooth(1.45, 2.3, k.fbm(6, 420, .9)); cl = k.fbm(2, 160, 1.1); dirt = sat(.35 * smooth(-.4, 1.8, k.fbm(2, 120, 1.1)) + .4 * smooth(.45, 1.1, k.fbm(1, 20, 1.6))); batch = np.array([.03, -.05, .02, -.02], f32)[col]
    c = np.array([.335, .325, .305], f32) * np.exp(.13 * g + .05 * cl + batch)[..., None]; c = mix(c, np.array([.30, .255, .195], f32), .45 * dirt); c = mix(c, np.array([.075, .072, .070], f32), .60 * bald); c = mix(c, np.array([.030, .029, .029], f32), .93 * bleed); wr = k.fbm(3, 30, 1.2)
    h = .0042 * smooth(1.0, .992, s) * (s > .9) + .0030 * smooth(0, .006, dy) * (dy < .1) * (dy > 0) + .0028 * bleed * (.7 + .3 * k.band(.02)) + .0007 * wr + .00035 * g * (1 - bleed) * (1 - .7 * bald); finish("roof_bitumen", c, mix(.91 + .02 * g, .42, bleed), h, normal=k.normal(h), ao=mix(1, k.ao(h, .02), .9), noisy=True)
