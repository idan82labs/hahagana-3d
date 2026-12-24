"""Mineral surfaces: polished concrete, travertine, beige slab stone, marble, terrazzo, porcelain, ceramic tiles."""
from texkit import *


def _trowel(seed, tile, count, r0, r1, freq):
    """sweeping arcs of a power trowel: short sectors of concentric streaks; mean 0, about +-1"""
    r = rng("trowel", seed); px = tile / W; o = np.zeros((W, W), np.float32); wsum = np.full((W, W), .6, np.float32)
    for _ in range(count):
        cx, cy, R, a0, span = r.random() * W, r.random() * W, r.uniform(r0, r1) / px, r.uniform(-np.pi, np.pi), r.uniform(.5, 1.5); q = int(R * 1.1) + 2; ix, iy = int(cx), int(cy)
        dx, dy = np.meshgrid(np.arange(-q, q, dtype=np.float32), np.arange(-q, q, dtype=np.float32)); d = np.sqrt(dx * dx + dy * dy); a = (np.arctan2(dy, dx) - a0 + np.pi) % (2 * np.pi) - np.pi
        w = smooth(R * .45, R * .8, d) * (1 - smooth(R * .9, R * 1.08, d)) * (1 - smooth(span * .5, span, np.abs(a)))
        k = np.convolve(r.standard_normal(4096), np.hanning(9) / 3, "same").astype(np.float32); s = np.interp(d * px * freq + r.random() * 500, np.arange(4096), k).astype(np.float32)
        ii = np.ix_(np.arange(iy - q, iy + q) % W, np.arange(ix - q, ix + q) % W); o[ii] += s * w; wsum[ii] += w * .7
    return o / wsum


def _specks(seed, tile, per_m2, r0, r1, arc=0.0, bed=.6):
    """small crisp inclusions: discs (arc = 0) or curved shell fragments of radius `arc` mm; r in mm. Coverage 0..1 and a random number per inclusion"""
    r = rng("sp", seed); px = tile / W; n = int(per_m2 * tile * tile); p = r.random((n, 2)) * W; q = np.exp(r.uniform(np.log(r0), np.log(r1), n)) * 1e-3 / px
    if arc:
        R = r.uniform(.35, 1.6, n) * arc * 1e-3 / px; sp = r.uniform(.5, 1.25, n); th = r.normal(0, bed, n) + np.where(r.random(n) < .5, 0, np.pi) + np.pi / 2; a = th[:, None] + np.linspace(-1, 1, 7)[None] * sp[:, None]
        P = np.stack([p[:, :1] + R[:, None] * (np.cos(a) - np.cos(th)[:, None]), p[:, 1:] + R[:, None] * (np.sin(a) - np.sin(th)[:, None]), np.zeros_like(a)], -1); rad = q[:, None] * (1 - .75 * np.abs(np.linspace(-1, 1, 7)[None]) ** 2)
    else: d = r.normal(0, .35, (n, 2)) * q[:, None]; P = np.stack([np.stack([p[:, 0] - d[:, 0], p[:, 1] - d[:, 1], np.zeros(n)], -1), np.stack([p[:, 0] + d[:, 0], p[:, 1] + d[:, 1], np.zeros(n)], -1)], 1); rad = np.repeat(q[:, None], 2, 1)
    S = Strands(base=0).draw(P, np.maximum(rad, .3).astype(np.float32)); return np.clip(S.H / .55, 0, 1).astype(np.float32), r.random(n).astype(np.float32)[np.maximum(S.ID, 0)]


def _hairlines(seed, tile, n, long=(.35, 1.2), branch=.9, turn=.16, wide=1.0):
    """hairline cracks: paths that wander, branch and end as nothing; coverage 0..1 of a pixel, seamless. long: length in m, branch: branches per metre, wide: width in delivered texels"""
    r = rng("hair", seed); px = tile / W; o = np.zeros(W * W, np.float32); step = .35; todo = [(*(r.random(2) * W), r.uniform(0, 6.283), r.uniform(*long) / px, 1., 0) for _ in range(n)]
    while todo:
        x, y, a, L, s, depth = todo.pop(); k = max(8, int(L / step)); seg = max(3, int(L * px / .012)); bend = np.interp(np.arange(k), np.linspace(0, k, seg), np.cumsum(r.normal(0, turn, seg)) + r.normal(0, .22, seg)); t = np.linspace(0, 1, k)
        X, Y = x + np.cumsum(np.cos(a + bend)) * step, y + np.cumsum(np.sin(a + bend)) * step; w = s * smooth(0, .12, t if depth == 0 else t + .12) * (1 - smooth(.55, 1, t)) * np.clip(np.interp(np.arange(k), np.linspace(0, k, seg), r.uniform(.45, 1.1, seg)), 0, 1)
        for ix, iy in ((0, 0), (1, 0), (0, 1), (1, 1)):
            fx, fy = X - .5, Y - .5; i, j = np.floor(fx).astype(int), np.floor(fy).astype(int); u, v = fx - i, fy - j; np.add.at(o, np.mod(j + iy, W) * W + np.mod(i + ix, W), (w * step * (u if ix else 1 - u) * (v if iy else 1 - v)).astype(np.float32))
        if depth < 2:
            for _ in range(r.poisson(branch * L * px)): q = int(r.uniform(.12, .8) * k); todo.append((X[q], Y[q], a + bend[q] + r.choice((-1, 1)) * r.uniform(.5, 1.15), L * r.uniform(.15, .45), s * .75, depth + 1))
    c = np.clip(o.reshape(W, W), 0, 1); return np.clip(blur(c, .35 * wide * W / 1024) * 1.6 * wide, 0, 1)


def concrete_polished(tile=2.0):
    """power-trowelled, densified and polished lobby slab: mottled cement with burnished edges, arcs of the trowel, sand salt-and-pepper, ghosted aggregate, pits and a few hairline cracks"""
    px = tile / W; c = lambda mm: tile / (mm * 1e-3)                                                                        # wavelength in mm -> cycles per tile
    cl = noise("pc1", 2, 9, 1.35); w1, w2 = noise("pcw", 2, 9, 1.8), noise("pcw2", 2, 9, 1.8); md = warp(noise("pc2", 8, c(28), 1.15), w1 * .02 / px, w2 * .02 / px)
    tr = _trowel("pc", tile, 95, .35, .8, 90); fine = noise("pc3", c(26), c(7), .4); sand = noise("pc4", c(10), None, .35); agg = smooth(1.05, 1.9, noise("pc6", c(22), c(10), .2))
    bleed = smooth(.5, 2.0, noise("pc5", 3, c(60), 1.35)); f = warp(noise("pc7", 4, c(16), 1.05), w2 * .03 / px, w1 * .03 / px); patch = smooth(-.10, .10, f - .35) - .5; rim = np.exp(-(np.abs(f - .35) / .055) ** 1.3)        # cement paste that dried in puddles: flat spots with a darker rim
    l = .078 * cl + .062 * md + .046 * tr + .040 * fine - .065 * bleed - .06 * agg + .036 * patch - .046 * rim * smooth(-.6, .8, cl)
    r = rng("pcp"); m = int(48 * tile * tile); p = r.random((m, 2)) * W; k = 1024 / W; S = Strands(base=0).draw([np.array([[x, y, 0], [x + r.normal(0, .6), y + r.normal(0, .6), 0]]) for x, y in p], np.minimum(r.lognormal(-.45, .5, m), 1.9) / k); pit = np.clip(S.H * k / .75, 0, 1)
    crack = _hairlines("pc", tile, 4)
    base = hexlin("#a5a19a"); t = np.clip(sand, -2.5, 2.5); g1, q1 = _specks("pcg1", tile, 9000, .7, 1.7); g2, q2 = _specks("pcg2", tile, 900, 1.6, 4.2); wear = smooth(-1.6, 1.4, cl + .6 * md)
    alb = base * np.exp(l + (.075 * t + .30 * g1 * (q1 - .55) + .20 * g2 * (q2 - .6)) * wear)[..., None]; alb = alb * (1 + (.006 * noise("pcc", 3, 14, 1.2) + .008 * bleed)[..., None] * np.array([1, .15, -1.1], np.float32)) * (1 - .78 * pit[..., None]) * (1 - .62 * crack[..., None])
    rough = np.clip(.262 + .022 * cl + .018 * md - .026 * tr + .045 * bleed + .012 * fine - .03 * agg + .02 * rim, .17, .42); rough = mix(rough, .7, np.maximum(pit * .9, crack * .8))
    Hh = fine * 1.2e-5 + sand * .5e-5 + tr * 1.6e-5 + md * 3e-5 - pit * 4e-4 - crack * 1.5e-4; pack("concrete_polished", alb, rough, Hh, tile=tile, mono=True, flat=True)


def _tiles(tile, nu, nv, seed, joint, shift=0.0):
    """grid of nu * nv tiles: id map, local coordinates (m, from the tile centre), distance to the joint edge (m, < 0 inside the joint), tile size"""
    x, y = grid(); a, b = tile / nu, tile / nv; X, Y = (x + .5) * tile / W, (y + .5) * tile / W; j = np.floor(Y / b).astype(int); X = np.mod(X + shift * a * (j % 2), tile); i = np.floor(X / a).astype(int)
    lx, ly = X - (i + .5) * a, Y - (j + .5) * b; e = np.minimum(a / 2 - np.abs(lx), b / 2 - np.abs(ly)) - joint / 2; return j * nu + i, lx, ly, e, (a, b)

def _reprint(img, ids, n, seed, flip=True):
    """every tile shows another piece of the same stone: random offset and half turn"""
    r = rng("rp", seed); x, y = grid(); o = r.random((n, 2)) * W; f = np.where(r.random(n) < .5, -1., 1.) if flip else np.ones(n); return sample(img, x * f[ids] + o[ids, 0], y * f[ids] + o[ids, 1])


def travertine(tile=1.2):
    """vein cut classico, honed and unfilled: warped beds, fine laminae (u = bedding direction); voids strung along the porous beds with hard edges, warm walls and dark floors, worm channels between them, pin holes"""
    px = tile / W; c = lambda mm: tile / (mm * 1e-3); w = noise("tvw", 1, 5, 2.0, (1.6, 1)) * .008 / px + noise("tvw2", 5, c(45), 1.5, (2.5, 1)) * .0024 / px + noise("tvw3", c(40), c(9), 1.1, (2, 1)) * .0007 / px
    beds = noise("tv1", 2, 16, .7, (13, 1)); lam = noise("tv2", 14, c(7), .45, (24, 1)); fine = noise("tv3", c(9), c(2.4), .2, (12, 1)); dark = smooth(1.0, 2.3, noise("tv4", 6, c(6), .5, (18, 1)))
    beds, lam, fine, dark = (warp(q, 0, w) for q in (beds, lam, fine, dark)); cloud = noise("tv5", 2, 14, 1.4); grain = noise("tv6", c(6), c(1.8), .2)
    por = .75 * lam + .6 * beds + .45 * noise("tv7", 2, 9, 1.0) + .5 * dark; v = warp(noise("tvp", c(30), c(5), .8, (3.4, 1)), 0, w) + .30 * noise("tvr", c(9), c(3), .3); v2 = warp(noise("tvq", c(9), c(3), .2, (1.7, 1)), 0, w)
    wide = smooth(.2, 1.5, por)                                                                                             # beds that let the gas through
    big = smooth(2.42, 2.56, v + .66 * por); mid = smooth(2.72, 2.95, v2 + .62 * por); worm = np.abs(warp(noise("tvn", c(19), c(6), .7, (1.6, 1)), 0, w))
    worm = (1 - smooth(.24, .36, worm)) * smooth(1.62, 1.82, warp(noise("tvg", c(30), c(8), .4, (1.8, 1)), 0, w) * .8 + .75 * por); pin, q = _specks("tvh", tile, 17000, .26, .75); pin = pin * (q < .04 + .92 * wide ** 2)
    pit = np.maximum(np.maximum(big, mid), .9 * worm); deep = smooth(.62, .98, blur(pit, .0011 / px)); hole = np.maximum(pit, .8 * pin); rim = np.clip(blur(pit, .0016 / px) - pit, 0, 1)
    t = .34 * beds + .42 * lam + .20 * fine + .16 * cloud; tone = .088 * np.tanh(t) * 1.25 - .13 * dark - .05 * rim + .016 * grain
    red = np.clip(-t * .5 + dark * 1.4, -1, 2.2)[..., None] * np.array([.004, -.012, -.060], np.float32)
    alb = hexlin("#e2d6c2") * np.exp(tone[..., None] * np.array([.85, 1, 1.25], np.float32) + red); f = np.array
    alb = alb * mix(1, f([.50, .39, .28], np.float32), pit[..., None]) * mix(1, f([.42, .38, .34], np.float32), deep[..., None]) * mix(1, f([.40, .32, .25], np.float32), (pin * (1 - pit))[..., None])
    H = -.0018 * pit * (.75 + .25 * deep) - .0007 * pin * (1 - pit) + 6e-6 * fine; rough = mix(.42 + .035 * np.tanh(-t) + .02 * grain, .84, hole)
    pack("travertine", alb, rough, H, tile=tile, flat=True, alb_uastc=True, note="veins along u")


def _limestone(k, tile, contrast=1.0):
    """fine grained beige limestone: clouds, shell fragments and oolites, sparse calcite threads"""
    c = lambda mm: tile / (mm * 1e-3); px = tile / W; cl = noise((k, 1), 2, 9, 1.3); md = noise((k, 2), 8, c(35), 1.0); w = noise((k, 3), 6, c(20), 1.4) * .006 / px; cx = warp(noise((k, 4), c(60), c(6), .75, (1.8, 1)), w, w * .6); fl = noise((k, 5), c(9), c(2.6), .15); fd = noise((k, 6), c(12), c(3.4), .15, (1.7, 1), 30)
    lightf = smooth(1.25, 2.3, fl); darkf = smooth(1.5, 2.6, fd); f = warp(noise((k, 7), 3, c(70), 1.2), w * 2, w); th = np.exp(-(np.abs(f) / .018) ** 1.5) * smooth(.3, 1.5, noise((k, 8), 2, 9, 1.0))
    sh, qs = _specks((k, "sh"), tile, 300, .9, 2.0, arc=4.5); oo, qo = _specks((k, "oo"), tile, 6500, .9, 3.0); pit = _specks((k, "pt"), tile, 90, .7, 1.6)[0]; bio = .8 * sh * np.where(qs < .7, .4 + .7 * qs, -.8) + .85 * oo * (qo - .45) * 1.6
    tone = contrast * (.030 * cl + .026 * md + .030 * cx + .040 * lightf - .060 * darkf + .10 * th + .038 * np.clip(noise((k, 9), c(20), None, .5), -2.8, 2.8) + .15 * bio - .34 * pit); return tone, cl, md, lightf, np.maximum(darkf, pit), th

def stone_beige(tile=1.6):
    """honed beige limestone for the big wall slabs of the lobbies; joints belong to the geometry"""
    tone, cl, md, lf, df, th = _limestone("sb", tile); alb = hexlin("#cbb69c") * np.exp(tone[..., None] * np.array([.9, 1, 1.2], np.float32) + (.35 * cl + .5 * md)[..., None] * np.array([.006, 0, -.012], np.float32))
    pack("stone_beige", alb, .52 + .03 * md + .05 * df - .05 * lf, 1e-5 * md - 6e-5 * df + 3e-5 * lf, tile=tile, mono=True, flat=True)

def stone_beige_slabs(tile=2.4):
    """floor of 2400 x 1200 slabs of the same stone: joints of 3 mm, filled with grout a tone darker, half a millimetre low; hardly duller than the stone, because the shader takes what is dull in a flat set for a deep pore"""
    tone, cl, md, lf, df, th = _limestone("sb", tile); ids, lx, ly, e, _ = _tiles(tile, 1, 2, "sbs", .003); d = _reprint(np.dstack([tone, cl, md, lf, df]), ids, 2, "sbs"); tone, cl, md, lf, df = np.moveaxis(d, 2, 0); px = tile / W; face = smooth(-px * .6, px * .6, e)
    tone = tone + rng("sbt").normal(0, .02, 2)[ids]; alb = hexlin("#cbb69c") * np.exp(tone[..., None] * np.array([.9, 1, 1.2], np.float32) + (.35 * cl + .5 * md)[..., None] * np.array([.006, 0, -.012], np.float32)); grout = hexlin("#cbb69c") * np.array([.64, .62, .59], np.float32) * np.exp(.09 * noise("sbg", 300, 900, .2))[..., None]; alb = mix(grout, alb, face[..., None])
    H = np.minimum(smooth(-.0008, .0016, e), 1) * .0006 + 1e-5 * md - 6e-5 * df; pack("stone_beige_slabs", alb, mix(.60, .52 + .03 * md + .05 * df - .05 * lf, face), H, tile=tile, mono=True, flat=True)


def _open(f, px, max_m2=.075):
    """0..1 weight that removes the small closed rings of a level set (veins run through a slab, they do not form islands)"""
    q = 4; n = W // q; g = f[::q, ::q]; keep = np.zeros((n, n), np.uint8)
    for m in (g > 0, g <= 0):
        k, L, st, _ = cv2.connectedComponentsWithStats(np.tile(m, (3, 3)).astype(np.uint8), connectivity=4); small = st[:, 4] * (q * px) ** 2 < max_m2; small[0] = False; keep |= small[L[n:2 * n, n:2 * n]].astype(np.uint8)
    r = max(1, int(.012 / (q * px))); d = cv2.dilate(np.tile(keep, (3, 3)), cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r + 1, 2 * r + 1)))[n:2 * n, n:2 * n]
    return 1 - np.clip(blur(cv2.resize(d.astype(np.float32), (W, W), interpolation=cv2.INTER_LINEAR), .006 / px), 0, 1)


def marble_white(tile=2.0):
    """Carrara / Calacatta type: milky ground, feathered grey clouds, a few crisp veins with branching threads, polished"""
    px = tile / W; c = lambda mm: tile / (mm * 1e-3); s = 1 / px; w1x, w1y, w2x, w2y = noise("mw1", 1, 6, 1.9) * .085 * s, noise("mw2", 1, 6, 1.9) * .085 * s, noise("mw3", 6, c(30), 1.4) * .012 * s, noise("mw4", 6, c(30), 1.4) * .012 * s
    def vein(k, lo, hi, w, st, a, sl=1.5): f = warp(noise(k, lo, hi, sl, (st, 1), a), w1x + w2x, w1y + w2y); g = np.abs(f) / (np.hypot(*slopes(f, px)) + 2.0); return np.exp(-(g / w) ** 1.15) * _open(f, px), f, g
    m1, m2, m3 = (smooth(a, b, noise(("mm", i), 1, 5, 1.2)) for i, (a, b) in enumerate(((-.5, 1.2), (-.1, 1.4), (0., 1.6)))); v1, f1, g1 = vein("mv1", 1, 4, .0030, 2.6, 38); v2, f2, g2 = vein("mv2", 3, 9, .0016, 2.0, 25); v3, f3, g3 = vein("mv3", 7, 22, .0011, 1.5, 48)
    halo = np.exp(-(g1 / .035)) * (.4 + .6 * m1); halo2 = np.exp(-(g2 / .014)) * m2; cloud = warp(noise("mc", 2, 12, 1.5, (2.2, 1), 38), w1x, w1y); fea = warp(noise("mc2", 8, c(12), 1.1, (3.0, 1), 38), w1x + w2x, w1y + w2y); cr = noise("mg", c(5), c(2.2), .1)
    v1, halo = np.minimum(blur(v1, .5), .8) * (1 - .6 * smooth(.12, .3, blur(v1, .02 * s))), np.minimum(halo, .75); t = .055 * np.clip(cloud, -1.2, 3) + .18 * halo * (1 + .45 * fea) + .40 * v1 * (.35 + .65 * m1) + .10 * halo2 * (1 + .4 * fea) + .26 * v2 * m2 + .15 * v3 * m3 + .02 * fea * (.4 + m1) + .008 * cr
    warm = (.5 * v1 * m2 + .25 * halo * m3)[..., None] * np.array([.0, -.035, -.10], np.float32); alb = hexlin("#efede9") * np.exp(-np.maximum(t, -.06)[..., None] * np.array([1.0, .985, .955], np.float32) + warm)
    pack("marble_white", alb, np.clip(.17 + .02 * np.clip(v1 + v2, 0, 1) + .012 * fea, .1, .3), -1.2e-5 * v1 + 4e-6 * cloud, tile=tile, mono=True, flat=True)


def _chips(seed, px, classes, gap=0.0, asp=(.62, 1.0)):
    """dart-thrown angular stone chips; classes = [(r0_mm, r1_mm, tries)], big ones first. id map (0 = binder)"""
    r = rng("chips", seed); occ = np.zeros((W, W), bool); idm = np.zeros((W, W), np.int32); n = 0; rad = [0.]
    for r0, r1, tries in classes:
        R = np.sort(np.exp(r.uniform(np.log(r0), np.log(r1), tries)))[::-1] * 1e-3 / px
        for q in R:
            cx, cy = r.random(2) * W; k = r.integers(5, 10); a = np.sort(r.random(k) + np.arange(k)) * 2 * np.pi / k; m = q * r.uniform(.78, 1.12, k); th, s = r.random() * np.pi, r.uniform(*asp); X, Y = m * np.cos(a), m * np.sin(a) * s; X, Y = X * np.cos(th) - Y * np.sin(th), X * np.sin(th) + Y * np.cos(th)
            h = int(q * 1.15) + 3; ix, iy = int(cx), int(cy); M = np.zeros((2 * h + 1, 2 * h + 1), np.uint8); P = np.stack([X + cx - ix + h, Y + cy - iy + h], 1); cv2.fillPoly(M, [np.round(P * 16).astype(np.int32)], 1, cv2.LINE_8, 4); T = M
            if gap: T = cv2.dilate(M, np.ones((2 * int(gap / px) + 1,) * 2, np.uint8))
            ii = np.ix_(np.arange(iy - h, iy + h + 1) % W, np.arange(ix - h, ix + h + 1) % W)
            if (occ[ii] & (T > 0)).any(): continue
            n += 1; b = M > 0; o = occ[ii]; o |= b; occ[ii] = o; d = idm[ii]; d[b] = n; idm[ii] = d; rad.append(q)
    return idm, n, np.array(rad)

def terrazzo(tile=1.2):
    """cement terrazzo, ground and polished: marble chips 2-18 mm in a warm light binder"""
    px = tile / W; c = lambda mm: tile / (mm * 1e-3); k = 1 if SS > 1 else .8; idm, n, rad = _chips("tz", px, [(6.5, 10, 900), (4, 6.5, 2600), (2.2, 4, 9000), (1.1, 2.2, 26000)], gap=.0004); r = rng("tzc")
    pal = [("#efebe3", .30), ("#dcd6cb", .18), ("#c9bba6", .14), ("#b39d82", .09), ("#a6a29b", .11), ("#8a857e", .07), ("#5b544d", .045), ("#c8a27c", .035), ("#98a096", .03)]; q = r.choice(len(pal), n + 1, p=np.array([p for _, p in pal]) / sum(p for _, p in pal))
    col = np.array([hexlin(h) for h, _ in pal])[q] * np.exp(r.normal(0, .07, (n + 1, 1))) * np.exp(r.normal(0, .018, (n + 1, 3))); col[0] = hexlin("#cdc6ba"); inner = _reprint(np.dstack([noise("tzv", c(40), c(3), 1.0, (2.2, 1)), noise("tzg", c(5), c(1.6), .2)]), idm, n + 1, "tz")
    chip = (idm > 0).astype(np.float32); sandn = noise("tzs", c(2.6), c(1.4), 0); binder = .02 * noise("tzb", 3, c(30), 1.3) + .035 * sandn + .10 * smooth(1.5, 2.3, sandn) - .08 * smooth(1.6, 2.4, -sandn)
    tone = np.where(idm > 0, .055 * inner[..., 0] + .02 * inner[..., 1], binder); alb = col[idm].astype(np.float32) * np.exp(tone)[..., None]; alb = blur(alb, .55); e = blur(chip, 1.0); pin = smooth(2.7, 3.2, noise("tzp", c(8), c(2), .1)) * (1 - e)
    alb *= (1 - .4 * pin)[..., None]; H = 1.2e-5 * e - 3e-4 * pin; pack("terrazzo", alb, .30 - .07 * e + .4 * pin + .012 * noise("tzr", 3, 20, 1.2), H, tile=tile, flat=True, alb_uastc=True)


def porcelain_corridor(tile=2.4):
    """rectified 1200 x 1200 porcelain with a calm limestone print, satin, 2 mm joints"""
    tone, cl, md, lf, df, th = _limestone("pc", tile, .8); px = tile / W; c = lambda mm: tile / (mm * 1e-3); ids, lx, ly, e, _ = _tiles(tile, 2, 2, "pc", .0022); st = noise("pcs", 3, c(16), 1.0, (5, 1)); d = _reprint(np.dstack([tone + .022 * st, md, df, cl]), ids, 4, "pc3"); tone, md, df, cl = np.moveaxis(d, 2, 0); r = rng("pct")
    face = smooth(-px * .55, px * .55, e); tone = tone + r.normal(0, .014, 4)[ids]; alb = hexlin("#bfb5a7") * np.exp(tone[..., None] * np.array([.93, 1, 1.12], np.float32)); alb = mix(hexlin("#8f877b"), alb, face[..., None]); wv = noise("pcw", 4, c(120), .8) * 2.0e-5
    H = wv + 4e-6 * md + (smooth(-.0007, .0011, e) - 1) * 6e-4; pack("porcelain_corridor", alb, mix(.8, .34 + .02 * md + .03 * df, face), H, tile=tile, mono=True, flat=True)


def tile_wc_wall(tile=1.2):
    """glazed 100 x 300 wall tiles, stacked upright: pillowed edges, glaze waviness, every tile set at its own tiny angle"""
    px = tile / W; c = lambda mm: tile / (mm * 1e-3); nu, nv = 12, 4; ids, lx, ly, e, _ = _tiles(tile, nu, nv, "tw", .0022); r = rng("tw"); m = nu * nv; face = smooth(-px * .5, px * .5, e); tx, ty = r.normal(0, .011, m), r.normal(0, .005, m); bow = r.normal(.012, .010, m)
    wv = _reprint(np.dstack([noise("tw1", 9, c(38), .6), noise("tw2", c(30), c(9), .8)]), ids, m, "tw"); pil = .0009 * (1 - np.exp(-np.maximum(e, 0) / .0016)); H = wv[..., 0] * 5e-5 + wv[..., 1] * 7e-6 + pil
    edge = np.exp(-np.maximum(e, 0) / .0022); tone = r.normal(0, .016, m)[ids] - .035 * edge + .006 * wv[..., 0]; alb = hexlin("#e9e5dd") * np.exp(tone[..., None] * np.array([.9, 1, 1.15], np.float32)); g = noise("twg", c(6), c(2), .3); alb = mix(hexlin("#c9c4ba") * (1 + .04 * g[..., None]), alb, face[..., None])
    H = mix(-.0002 + g * 2e-5, H, face); sx, sy = slopes(H, px); sx = sx + (tx[ids] - bow[ids] * lx / .05) * face; sy = sy + ty[ids] * face   # set angle and bow as slopes: no lippage steps
    pack("tile_wc_wall", alb, mix(.85, .20 + .015 * wv[..., 1], face), H, slope=(sx, sy), tile=tile, mono=True, flat=True)


def tile_wc_floor(tile=1.2):
    """600 x 600 matt greige porcelain, R10 micro structure"""
    px = tile / W; c = lambda mm: tile / (mm * 1e-3); ids, lx, ly, e, _ = _tiles(tile, 2, 2, "tf", .0025); r = rng("tf"); cl, md, sp, st = noise("tf1", 3, 14, 1.2), noise("tf2", 12, c(14), .9), noise("tf3", c(12), None, .4), noise("tf4", c(7), c(2.4), .2); d = _reprint(np.dstack([cl, md, sp]), ids, 4, "tf"); cl, md, sp = np.moveaxis(d, 2, 0); face = smooth(-px * .55, px * .55, e)
    gr, qg = _specks("tfg", tile, 4200, .6, 1.6); tone = .035 * cl + .030 * md + .24 * gr * (qg - .5) + .050 * np.clip(sp, -2.5, 2.5) + .10 * smooth(1.6, 2.4, sp) - .08 * smooth(1.8, 2.6, -sp) + r.normal(0, .014, 4)[ids]; alb = hexlin("#8f8a81") * np.exp(tone[..., None] * np.array([.96, 1, 1.06], np.float32)); alb = mix(hexlin("#6d6860"), alb, face[..., None])
    H = 2.2e-5 * st + (smooth(-.0007, .0013, e) - 1) * 7e-4; pack("tile_wc_floor", alb, mix(.88, .50 + .03 * st, face), H, tile=tile, mono=True, flat=True)


def vinyl_light(tile=1.5):
    """homogeneous sheet vinyl: tone-on-tone chips stretched in the rolling direction, PUR satin finish"""
    px = tile / W; c = lambda mm: tile / (mm * 1e-3); w1, w2 = noise("vw", 20, c(8), 1.0) * .0016, noise("vw2", 20, c(8), 1.0) * .0016; p = bluenoise(26000, "vl", 4); d, i = voronoi(p, 1, dx=w1 / tile, dy=w2 / tile, sx=1.0); r = rng("vl"); v = r.choice([-1.6, -.7, 0, .6, 1.3], len(p), p=[.08, .22, .36, .24, .10]) + r.normal(0, .15, len(p)); t = blur(v[i[..., 0]].astype(np.float32), .5); t = .75 * t + .4 * noise("vl3", c(22), c(3), .5)
    pk = noise("vl2", c(1.4) * .7, None, 0); alb = hexlin("#cbc8c0") * np.exp((.075 * t + .008 * noise("vl4", 2, 12, 1.2))[..., None] * np.array([.95, 1, 1.12], np.float32)); pack("vinyl_light", alb, .44 + .012 * t + .015 * pk, 7e-6 * noise("vl5", c(9), c(2.4), .4), tile=tile, mono=True, flat=True)
