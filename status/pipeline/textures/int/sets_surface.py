"""Coated and manufactured surfaces: roller paint, ceilings, brushed metal, laminate / powder coat micro texture, wiped gloss, book spines."""
from texkit import *
from sets_stone import _tiles, _trowel


def paint_roller(tile=1.0):
    """two coats of matt emulsion put on with a short pile roller: soft stipple, hardly any tone. neutral"""
    px = tile / W; c = lambda mm: tile / (mm * 1e-3); a = noise("pr1", c(8), c(2.6), .5); b = noise("pr2", c(3.2), c(2.0), 0); st = np.tanh(.8 * a + .35 * b) ; low = noise("pr3", 3, 14, 1.0)
    alb = .90 * np.exp(.006 * low + .008 * st)[..., None] * np.ones(3); pack("paint_roller", alb, .85 + .02 * st + .01 * low, 3.6e-5 * st, tile=tile, occ=1 - .03 * (1 - st), rough_nom=.85, neutral=True, height=.5 + .12 * st)

def microtex(tile=.4):
    """fine pearl structure of HPL laminate, powder coat and moulded plastic. neutral"""
    px = tile / W; c = lambda mm: tile / (mm * 1e-3); a = noise("mt1", c(1.7), c(.85), .2); b = noise("mt2", c(6), c(2), .6); h = np.tanh(a) + .25 * b; alb = .94 * np.exp(.006 * a + .004 * b)[..., None] * np.ones(3)
    pack("microtex", alb, .50 + .018 * a + .01 * b, 7.5e-6 * h, tile=tile, rough_nom=.5, neutral=True, flat=True)

def smudge(tile=1.0):
    """clean but used gloss: wipe arcs, a few hand marks and dust in the roughness only. neutral"""
    px = tile / W; r = rng("sm"); w = _trowel("sm", tile, 46, .10, .30, 260); lo = noise("sm1", 2, 9, 1.4); ha = smooth(.9, 2.2, noise("sm2", 4, 30, 1.2)); y, x = np.mgrid[-24 * SS:24 * SS, -24 * SS:24 * SS].astype(np.float32) / (24 * SS); fp = np.zeros((W, W), np.float32)
    for _ in range(26):
        a = r.uniform(0, 6.28); X, Y = x * np.cos(a) - y * np.sin(a), x * np.sin(a) + y * np.cos(a); m = np.exp(-((X / .30) ** 2 + (Y / .42) ** 2) ** 2); m = m * (.6 + .4 * np.sin(np.hypot(X * 1.2, Y - .3) * 42)) * r.uniform(.4, 1); i, j = r.integers(0, W, 2); ii = np.ix_((np.arange(m.shape[0]) + i) % W, (np.arange(m.shape[1]) + j) % W); fp[ii] = np.maximum(fp[ii], m)
    k = 1 + .10 * w + .10 * lo + .28 * ha + .38 * fp; pack("smudge", np.full((W, W, 3), .95, np.float32) * np.exp(-.010 * ha - .008 * fp)[..., None], np.clip(.30 * k, .2, .6), np.zeros((W, W), np.float32), tile=tile, rough_nom=.30, neutral=True, flat=True, lod_rough=False)

def metal_brushed(tile=.6):
    """long grain brushed sheet (240 grit): streaks along v in normal and roughness. neutral"""
    px = tile / W; s1, s2, s3 = noise("mb1", 60, None, .15, (1, 130)), noise("mb2", 30, 500, .5, (1, 40)), noise("mb3", 8, 90, .8, (1, 14)); scr = smooth(2.2, 3.4, noise("mb4", 150, None, 0, (1, 60))); sx = .055 * s1 + .022 * s2 + .010 * s3; sy = .004 * noise("mb5", 40, 400, .3)
    alb = .93 * np.exp(.018 * s1 + .014 * s2 + .010 * s3 + .03 * scr)[..., None] * np.ones(3); pack("metal_brushed", alb, np.clip(.30 * (1 + .10 * s1 + .10 * s2 + .06 * s3), .16, .5), slope=(sx, sy), H=None, tile=tile, rough_nom=.30, neutral=True, flat=True, note="brushing along v; use with aniso > 0 (highlight stretched along u)")


def ceiling_acoustic(tile=1.2):
    """600 x 600 mineral fibre tiles with tegular edges in a 24 mm T grid: sanded face with pin holes, reveal 15 mm wide and 8 mm deep"""
    px = tile / W; c = lambda mm: tile / (mm * 1e-3); ids, lx, ly, e, _ = _tiles(tile, 2, 2, "ca", .015); r = rng("ca"); m = 21000; p = r.random((m, 2)) * W; rad = np.clip(r.lognormal(-.75, .35, m), .3, 1.1) * .001 / px; S = Strands(base=0).draw(np.stack([np.column_stack([p, 0 * p[:, 0]]), np.column_stack([p + r.normal(0, .0012 / px, (m, 2)) * (r.random((m, 1)) < .3), 0 * p[:, 0]])], 1), rad.astype(np.float32), flat=1.0)
    pin = np.clip(S.H / (.0007 / px), 0, 1); sand = noise("ca1", c(4), c(1.3), .2); md = noise("ca2", 10, c(12), .9); face = smooth(-px * .5, px * .5, e); bev = np.clip(e / .0022, 0, 1); rot = r.normal(0, .006, 4)[ids]
    alb = hexlin("#e9e7e2") * np.exp(.010 * sand + .006 * md + rot)[..., None]; alb = alb * (1 - .42 * pin)[..., None]; alb = mix(hexlin("#e4e3df"), alb, face[..., None]); H = np.where(e > 0, -.0011 * (1 - bev), -.0011) + (2.2e-5 * sand - 5e-4 * pin) * face
    occ = mix(.58 + .22 * np.clip(-e / .0075, 0, 1), 1 - .35 * pin - .05 * (1 - bev), face); pack("ceiling_acoustic", alb, mix(.42, .95, face), H, tile=tile, occ=occ, rough_nom=.95, height=face * (1 - .12 * (1 - bev)), relief=.008, mono=True, note="grid lines at multiples of 0.6 m")


def ceiling_woodwool(tile=1.2):
    """cement bonded wood wool board: tens of thousands of curly 2-3 mm wood ribbons, natural cream, 600 x 1200 boards with 5 mm bevels"""
    px = tile / W; r = rng("ww"); k = 14
    m = 30000; p = r.random((m, 2)) * W; a0 = r.uniform(0, 6.283, m)[:, None]; cur = r.normal(0, .34, (m, 1)) + np.cumsum(r.normal(0, .13, (m, k)), 1); a = a0 + np.cumsum(cur, 1); st = r.uniform(.0045, .0085, (m, 1)) / px; z0 = np.sort(r.beta(1.6, 1.3, m))[:, None] * .0095; Z = z0 + .0016 * np.sin(np.linspace(0, 1, k)[None] * r.uniform(3, 9, (m, 1)) + r.uniform(0, 6.28, (m, 1)))
    P = np.stack([p[:, :1] + np.cumsum(np.cos(a), 1) * st, p[:, 1:] + np.cumsum(np.sin(a), 1) * st, Z / px], -1); w = r.uniform(.0010, .0017, m) / px; R = np.repeat(w[:, None], k, 1) * (1 + .18 * np.sin(np.linspace(0, 1, k)[None] * 9 + r.uniform(0, 6.28, (m, 1)))); S = Strands(base=-.002 / px).draw(P, R.astype(np.float32), flat=.28, pw=.35); ID = np.maximum(S.ID, 0); H = S.H * px
    lo = smooth(-.001, .0085, H); vt = r.choice([-.30, -.10, .0, .08, .16], m, p=[.07, .20, .33, .27, .13]) + r.normal(0, .03, m); hue = r.normal(0, 1, m); tone = vt[ID] + .03 * noise("ww1", 5, 22, .8) + .05 * noise("ww2", 300, None, 0) + .05 * np.sin(S.V * 5 + hue[ID] * 9) - .55 * (1 - lo) ** 1.5
    alb = hexlin("#d9cfba") * np.exp(tone[..., None] * np.array([.92, 1, 1.12], np.float32) + (hue[ID] * .5)[..., None] * np.array([.02, 0, -.045], np.float32)); ids, lx, ly, e, _ = _tiles(tile, 2, 1, "ww", 0.0); bev = np.clip(e / .005, 0, 1); H = np.minimum(H, bev * .0095 + .0002) ; occ = 1 - (1 - ao(blur(H, .7), px, .012, 10, 10)) * .85; alb = alb * (1 - .25 * (1 - bev))[..., None]
    pack("ceiling_woodwool", alb, np.full((W, W), .95, np.float32), H, tile=tile, occ=occ, rough_nom=.95, mono=True, note="board joints at u = n * 0.6, v = n * 1.2", soft=.6)


def ceiling_slab(tile=2.4):
    """fair faced soffit cast on film ply: panel tone shifts, fine fins at the joints, blow holes, faint water marks"""
    px = tile / W; c = lambda mm: tile / (mm * 1e-3); ids, lx, ly, e, _ = _tiles(tile, 2, 1, "cs", 0.0); r = rng("cs"); cl, md, fi, sa = noise("cs1", 2, 10, 1.4), warp(noise("cs2", 8, c(40), 1.1), noise("csw", 4, 20, 1.5) * .02 / px, 0), noise("cs3", c(30), c(8), .5), noise("cs4", c(7), c(4.8), 0); m = 1500; p = r.random((m, 2)) * W; rad = np.clip(r.lognormal(-.1, .55, m), .5, 5) * .001 / px * r.uniform(.6, 1.3, m); S = Strands(base=0).draw(np.stack([np.column_stack([p, 0 * p[:, 0]]), np.column_stack([p + r.normal(0, .0009 / px, (m, 2)), 0 * p[:, 0]])], 1), rad.astype(np.float32))
    pit = smooth(0, .6, S.H / (.0014 / px)); tide = smooth(.8, 2.4, noise("cs5", 3, 18, 1.4)); fin = np.exp(-(e / .0016) ** 2); tone = .05 * cl + .05 * md + .02 * fi + .02 * sa + np.array([.03, -.03])[ids] - .09 * tide - .16 * fin
    alb = hexlin("#a19e98") * np.exp(tone[..., None] * np.array([.96, 1, 1.07], np.float32)) * (1 - .45 * pit)[..., None]; H = 1.2e-4 * md + 2e-5 * fi + 6e-4 * fin - .0011 * pit; pack("ceiling_slab", alb, np.clip(.80 + .04 * md + .1 * pit, .6, .95), H, tile=tile, rough_nom=.8, mono=True, flat=True, note="form panel joints at u = n * 1.2")


def books(tile=1.0):
    """row of book spines, each running the full tile height; title blocks repeat every 250 mm, so a box of any height shows a plausible row"""
    px = tile / W; r = rng("bk"); w = []
    while sum(w) < tile - .02: w.append(float(np.clip(r.lognormal(np.log(.026), .34), .012, .052)))
    w = np.array(w); e = np.round(np.concatenate([[0], np.cumsum(w / w.sum())]) * W).astype(int); n = len(w); A = np.zeros((W, W, 3), np.float32); H, RO, OC = (np.zeros((W, W), np.float32) for _ in range(3)); pal = ["#ece7dc", "#e4dccb", "#d8cdb8", "#f0eee9", "#23344a", "#3b5168", "#6f8595", "#7c2f2a", "#a4553c", "#c78a4e", "#d9b36c", "#3f5444", "#6e7f68", "#2a2a2c", "#4b4a48", "#8d8a85", "#b9b2a6", "#5b3f36"]; pw = np.array([9, 8, 7, 9, 6, 5, 4, 4, 4, 4, 3, 4, 4, 6, 5, 6, 6, 3.]); last = -1; q = W // 4
    y = np.arange(W)[:, None]
    for i in range(n):
        while True:
            k = r.choice(len(pal), p=pw / pw.sum())
            if k != last: break
        last = k; nx = e[i + 1] - e[i]; base = hexlin(pal[k]) * np.exp(r.normal(0, .06)); x = (np.arange(nx) + .5) / nx; rnd = r.random() < .45; C = np.tile(base, (W, nx, 1)).astype(np.float32); light = lum(base) > .3; ink = hexlin(["#2b2a29", "#3c4a58", "#7c2f2a"][r.integers(3)]) if light else hexlin(["#e9dfc6", "#cfae6a", "#dcdcd8"][r.integers(3)]); im = np.zeros((q, nx), np.uint8)
        for _ in range(r.integers(0, 3)): b = int(r.uniform(.06, .94) * q); h = max(1, int(r.choice([.0012, .002, .006]) / px)); im[b:b + h] = 255
        th = min(nx * .5, .007 / px) * r.uniform(.7, 1.1); x0 = nx * .5 - th * .5 + r.normal(0, .03) * nx; y0 = int(r.uniform(.12, .3) * q); L = int(r.uniform(.28, .5) * q); yy = y0
        while yy < y0 + L:                                                                 # lettering runs down the spine
            g = max(1, int(th * r.uniform(.32, .62))); s = r.integers(4)
            if r.random() > .14:
                xa, xb = int(x0), int(x0 + th * (1 if r.random() < .35 else .72)); st = max(1, int(th * .16)); cv2.rectangle(im, (xa, yy), (max(xa, xb), yy + st - 1), 255, -1)
                if s > 0: cv2.rectangle(im, (xa, yy), (xa + st - 1, yy + g - 1), 255, -1)
                if s > 1: cv2.rectangle(im, (max(xa, xb) - st, yy), (max(xa, xb), yy + g - 1), 255, -1)
                if s > 2: cv2.rectangle(im, (xa, yy + g - st), (max(xa, xb), yy + g - 1), 255, -1)
            yy += g + max(1, int(th * .22))
        if r.random() < .6: ya = int(r.uniform(.72, .85) * q); cv2.circle(im, (nx // 2, ya), max(1, int(min(nx * .22, .005 / px))), 255, -1 if r.random() < .5 else 1)
        if r.random() < .3: lb = hexlin(pal[r.integers(len(pal))]); a = int(r.uniform(.03, .3) * q); b = a + int(r.uniform(.3, .5) * q); lab = np.zeros((W, 1, 1), np.float32); [lab.__setitem__(slice(a + z * q, b + z * q), 1.) for z in range(4)]; C = C * (1 - lab) + lb * lab; ink = hexlin("#2b2a29") if lum(lb) > .3 else hexlin("#e9dfc6")
        T = np.tile(im, (4, 1))[..., None].astype(np.float32) / 255; C = C * (1 - .85 * T) + ink * .85 * T; cloth = r.random() < .5; ed = np.minimum(x, 1 - x) * nx * px; prof = (.0022 * np.sqrt(np.clip(1 - (2 * x - 1) ** 2, 0, 1)) if rnd else .0011 * np.sqrt(np.clip(1 - (1 - np.clip(ed / .0011, 0, 1)) ** 2, 0, 1))) - r.uniform(0, .003); sl = slice(e[i], e[i + 1])
        A[:, sl] = C * np.exp(-.5 * np.exp(-(ed / .0010) ** 2))[None, :, None]; H[:, sl] = prof[None, :]; RO[:, sl] = (.82 if cloth else r.uniform(.38, .6)) - .25 * T[..., 0] * (r.random() < .4); OC[:, sl] = (1 - .62 * np.exp(-ed / .0018))[None, :] * r.uniform(.85, 1)
    A *= np.exp(.05 * noise("bk1", 200, None, .1) + .02 * noise("bk2", 3, 40, 1.0))[..., None]; pack("books", A, RO, H + 1.2e-5 * noise("bk3", 300, None, 0), tile=tile, occ=OC, rough_nom=.62, note="spines along v")
