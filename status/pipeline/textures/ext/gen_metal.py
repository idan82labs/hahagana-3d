"""Own metal finishes, ribbed sheet and PV modules. Ribs run along v. (Brushed steel uses the interior team's set metal_brushed.)"""
from texkit import *
G1 = np.ones(3, f32)


def metal_coated():
    """powder coat / PVDF: orange peel of a few microns, hardly any tone variation, a breath of dust. Near-white, tinted per profile colour"""
    k = Kit("metal_coated", .6, 2048); a, b, c0 = k.band(.0010, .5), k.band(.0035, .5), k.fbm(2, 40, 1.2); d = smooth(-.2, 2.2, k.fbm(4, 300, .9)); fl = k.pits(.03, .0002, .0005, .35)
    h = 2.0e-6 * a + 3.2e-6 * b + 4.0e-6 * k.fbm(4, 14, 1); c = .875 * np.exp(.005 * c0 - .012 * d + .004 * a - .10 * fl)[..., None] * mix(G1, np.array([1, .985, .955], f32), d * .5); finish("metal_coated", c, .42 * (1 + .035 * c0 + .10 * (d - .3) + .02 * a), h, normal=k.normal(h), ao=np.ones_like(a), r0=.42, soft=.5, height=rng01(b))


def metal_galv():
    """hot-dip galvanised, weathered: spangles, dull white oxide"""
    k = Kit("metal_galv", 1.0, 2048); p = k.points(.015, 1.0); d, i = k.cells(p, 2, .0011 * k.band(.012), .0011 * k.band(.012)); q = k.r.random(len(p)).astype(f32); t = q[i[..., 0]]; q2 = k.r.random(len(p)).astype(f32)[i[..., 0]]; an = (k.r.random(len(p)) * np.pi).astype(f32)[i[..., 0]]; feather = np.sin((k.x * np.cos(an) + k.y * np.sin(an)) * 2 * np.pi / .0030 + 1.6 * k.band(.005)); e = smooth(0, .0014, d[..., 1] - d[..., 0]); cl = k.fbm(2, 60, 1.2); ox = smooth(.6, 2.4, k.fbm(4, 260, 1.0)); run = smooth(1.0, 2.6, k.streak(.004, .05, .25, .8))
    c = .68 * np.exp(.24 * (t - .5) + .02 * cl + .035 * feather * q2 - .05 * (1 - e))[..., None] * np.array([.985, 1.0, 1.015], f32); c = mix(c, .74 * G1 * np.array([1, .995, .975], f32), .35 * ox); c *= (1 - .08 * run)[..., None]
    h = 6e-6 * cl + 2.5e-6 * feather + 3e-6 * k.band(.0012) - 6e-6 * (1 - e); finish("metal_galv", c, .45 * (.96 + .26 * (t - .5) + .16 * ox + .03 * cl), h, normal=k.normal(h), ao=np.ones_like(t), r0=.45, height=rng01(t))


def corrugated():
    """trapezoidal roof / wall sheet: 30 mm ribs every 20 cm along v, bead in the pan, screws every metre, faded coil coat with streaks. Neutral, tinted"""
    k = Kit("corrugated", 1.0, 2048); P = .2; u = np.mod(k.x, P) - P / 2; a = np.abs(u); rib = smooth(.058, .034, a); rib = np.clip((.058 - a) / .024, 0, 1); rib = k.blur(rib.astype(f32), .0022, 1e-6); bead = k.blur((np.abs(a - .080) < .0035).astype(f32), .0018, 1e-6); prof = .030 * rib + .0026 * bead
    X = np.abs(np.mod(k.x, P) - P / 2); Y = np.mod(k.y, 1.0) - .5; r = np.hypot(X, Y); ws = 1 - smooth(.0082, .0092, r); hd = (1 - smooth(.0040, .0050, r)); lap = np.exp(-((np.mod(k.x, 1.0) - .052) / .0016) ** 2)
    st = k.fbm(4, 420, .95, ax=.09, ay=1.0); cl = k.fbm(2, 50, 1.2); dust = sat(.22 * smooth(-1, 2, cl) + .45 * smooth(.3, 2.3, st) + .18 * (1 - rib) * smooth(-.6, 1.6, k.fbm(3, 200, 1.0))); run = np.exp(-(X / .007) ** 2) * smooth(-.36, -.01, Y) * (Y < 0) * .5
    c = np.array([.78, .785, .775], f32) * (1 + .008 * cl)[..., None]; c = mix(c, np.array([.40, .345, .27], f32), .30 * dust); c = mix(c, np.array([.36, .22, .13], f32), .28 * run * smooth(-.5, 1, st)); c = mix(c, .50 * G1, .75 * ws); c *= (1 - .45 * lap)[..., None]
    h = prof + .0011 * ws + .0040 * hd - .0010 * lap + 5e-5 * k.fbm(2, 10, 1.3) + 1e-6 * k.band(.0014); finish("corrugated", c, .47 * (1 + .50 * dust - .1 * ws + .02 * cl), h, normal=k.normal(h), ao=k.ao(h, .08, steps=10), height=rng01(prof))


def solar_panel():
    """3 x 2 PV modules of 1148 x 1722 mm (portrait, 6 x 18 half-cut mono cells) with 2 cm gaps and anodised frames; uv 0,0 = corner of a module"""
    k = Kit("solar_panel", 3.444, 2048); W, H = 1.148, 1.722; mi = np.floor(k.x / W).astype(int) + 3 * np.floor(k.y / H).astype(int); u = np.mod(k.x, W) - W / 2; v = np.mod(k.y, H) - H / 2; e = np.minimum(W / 2 - .010 - np.abs(u), H / 2 - .010 - np.abs(v)); fr = (e > 0) & (e < .012); gap = e <= 0
    cu, cv = .1842, .0925; x = u + 3 * cu; y = np.abs(v) - .008; ix = np.floor(x / cu); iy = np.floor(y / cv); inn = (ix >= 0) & (ix < 6) & (iy >= 0) & (iy < 9); a, b = np.mod(x, cu) - cu / 2, np.mod(y, cv) - cv / 2; cell = inn & (np.abs(a) < .0910) & (np.abs(b) < .0455) & (np.abs(a) + np.abs(b) < .1290); bus = np.abs(np.mod(a, .0182) - .0091) < .00045
    ident = (mi * 200 + np.clip(ix, 0, 5) * 20 + np.clip(iy, 0, 9) + (v > 0) * 100).astype(int); tone = k.per(ident, -.10, .10) + k.per(mi, -.07, .07); dust = smooth(-.8, 2.0, k.fbm(2, 200, 1.0)) * .6 + .7 * np.exp(-np.maximum(e, 0) / .02) * (v < 0)
    blue = np.array([.0075, .0125, .032], f32) * np.exp(tone)[..., None]; c = np.broadcast_to(np.array([.16, .165, .17], f32), blue.shape); c = mix(c, blue, cell.astype(f32)); c = mix(c, np.array([.22, .22, .225], f32), (cell & bus) * .35); c = mix(c, np.array([.30, .26, .20], f32), .055 * dust * ~gap); c = mix(c, np.array([.56, .565, .57], f32), fr.astype(f32)); c = mix(c, np.array([.05, .048, .045], f32), gap.astype(f32))
    h = np.where(gap, -.012, np.where(fr, .0015, 0)).astype(f32) + 2e-5 * k.fbm(2, 30, 1.2); r = np.where(fr, .40, np.where(gap, .9, .11 + .10 * dust)).astype(f32); finish("solar_panel", np.maximum(c, .004), r, h, normal=k.normal(k.blur(h, .0012)), ao=mix(1, k.ao(h, .03), .8), r0=.16, relief=.0135)
