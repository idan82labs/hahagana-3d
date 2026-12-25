"""Soft surfaces knitted, woven and tufted yarn by yarn with a small strand rasteriser (strands.c): carpet tiles, upholstery, rug, mesh, rope;
plus leather grain, needle felt and cork. Colour-neutral sets are tinted through `color` in materials.json."""
from texkit import *


def _occ(H, px, r, k): return 1 - (1 - ao(blur(H, .6), px, r, 10, 10)) * k
def _fib(k, tile, hi=.35, lo=1.6): return noise(k, tile / (lo * 1e-3), min(tile / (hi * 1e-3), W * .48), 0)
def _along(S, ID, n, step, seed, k=512):
    """smooth random value along every yarn: S arc length (px), step (px) between nodes"""
    t = rng("al", seed).standard_normal((n, k)).astype(np.float32); u = S / step; i = np.floor(u).astype(int); f = u - i; f = f * f * (3 - 2 * f); a = np.maximum(ID, 0); return t[a, i % k] * (1 - f) + t[a, (i + 1) % k] * f


def carpet_loop(tile=1.0):
    """solution dyed loop pile carpet tiles 500 x 500 mm, laid quarter turned: 1/10 gauge rows, two pile levels, three yarn tones, tight seams"""
    px = tile / W; r = rng("cl"); nx, ny = int(round(tile / .00254)), int(round(tile / .0033)); gx, gy = W / nx, W / ny; I, J = np.meshgrid(np.arange(nx), np.arange(ny)); I, J = I.ravel(), J.ravel(); m = len(I)
    cx = (I + .5) * gx + r.normal(0, .07, m) * gx; cy = (J + .5 + .5 * (I % 2)) * gy + r.normal(0, .10, m) * gy
    at = lambda f: f[np.mod(cy, W).astype(int), np.mod(cx, W).astype(int)]; pat = at(noise("cl1", 14, 90, .7, (1, 5))) + .55 * r.normal(0, 1, m) + .35 * at(noise("cl2", 5, 20, 1.0)); lev = smooth(-.25, .35, pat); lum_ = np.choose(np.digitize(pat + .5 * r.normal(0, 1, m), [-.75, .55]), [-.17, .0, .11]) + r.normal(0, .05, m)
    top = (.0011 + .0009 * lev) / px + r.normal(0, .06, m) * .001 / px; rad = (.00118 + r.normal(0, .00008, m)) / px; t = np.array([-1.0, -.62, -.2, .2, .62, 1.0]); z = np.array([0, .72, 1, 1, .72, 0]); lean = r.normal(0, .05, (m, 1)) * gx
    P = np.stack([cx[:, None] + lean * t, cy[:, None] + t * gy * .62, top[:, None] * z - .0006 / px], -1); S = Strands(base=-.0012 / px).draw(P, np.broadcast_to(rad[:, None], (m, 6)), flat=.85, pw=.5)
    tone = lum_[np.maximum(S.ID, 0)] * (S.ID >= 0) - .55 * (S.ID < 0) - .10 * np.abs(S.V) ** 3 + .055 * np.sin(S.S * px / .0011 * 6.283 + S.V * 2.2) + .05 * _fib("clf", tile, .9, 2.2); H = S.H * px
    q = W // 2; out = []; field = np.dstack([tone, H]); 
    for k in range(4): o = r.integers(0, W, 2); f = np.roll(field, tuple(o), (0, 1))[:q, :q]; out.append(np.rot90(f, 1).copy() if k in (1, 2) else f)
    F = np.concatenate([np.concatenate(out[:2], 1), np.concatenate(out[2:], 1)]); x, y = grid(); e = np.minimum(np.minimum(np.mod(x + .5, q), q - np.mod(x + .5, q)), np.minimum(np.mod(y + .5, q), q - np.mod(y + .5, q))) * px; seam = np.exp(-(e / .0011) ** 2)
    tone, H = F[..., 0] - .16 * seam, F[..., 1] - .0006 * seam; tone += np.repeat(np.repeat(r.normal(0, .012, (2, 2)), q, 0), q, 1); occ = _occ(H, px, .004, .75); alb = np.exp(tone + .012 * noise("clo", 3, 14, 1.2))[..., None] * np.array([1, .995, .985]); alb = alb / alb.mean() * .66
    pack("carpet_loop", alb, np.full((W, W), .95, np.float32), H, tile=tile, occ=occ, rough_nom=.95, neutral=True, mono=True, note="500 mm tiles, seams at multiples of 0.5", soft=0.6)


def _weave(n, over, seed, r, amp, flat, wob, z=None):
    """n x n yarns; over(i, j) -> True where warp i passes over weft j. Returns warp and weft polylines (px)"""
    g = W / n; k = 4; t = (np.arange(n * k + 1)) / k; idx = np.arange(n); O = np.array([[1. if over(i, j) else -1. for j in range(n)] for i in range(n)], np.float32)   # O[warp, weft]
    def prof(row): v = np.interp(t, np.concatenate([[-.5], idx + .5, [n + .5]]), np.concatenate([[row[-1]], row, [row[0]]])); return np.tanh(v * 1.7) / np.tanh(1.7)
    q = rng("wv", seed); lat = q.normal(0, wob, (n, n + 1)); lat[:, -1] = lat[:, 0]; lat2 = q.normal(0, wob, (n, n + 1)); lat2[:, -1] = lat2[:, 0]
    warp_ = np.stack([np.stack([np.interp(t, np.arange(n + 1), lat[i]) * g + (i + .5) * g, t * g, prof(O[i]) * amp], -1) for i in range(n)]); weft = np.stack([np.stack([t * g, np.interp(t, np.arange(n + 1), lat2[j]) * g + (j + .5) * g, -prof(O[:, j]) * amp], -1) for j in range(n)]); return warp_, weft

def _cloth(name, tile, n, over, rad, amp, flat, tones, twist, fuzz, mean, wob=.05, occ_k=.7, mel=.12, slub=0., rough=.93, ply=.05):
    px = tile / W; g = W / n; r = rng(name); a, b = _weave(n, over, name, rad, amp * g, flat, wob); thick = lambda k: rad * g * (1 + slub * np.convolve(rng(name, k).normal(0, 1, a.shape[1] + 24), np.hanning(25) / 3.6, "valid")[:a.shape[1]])
    R = np.stack([thick(("a", i)) for i in range(n)] + [thick(("b", i)) for i in range(n)]).astype(np.float32); R[:, -1] = R[:, 0]; S = Strands(base=-1.6 * rad * g).draw(np.concatenate([a, b]), R, flat=flat, pw=.55); ID = np.maximum(S.ID, 0); isw = ID < n
    yt = np.where(np.arange(2 * n) < n, tones[0], tones[1]) + r.normal(0, tones[2], 2 * n); tw = np.sin(6.2832 * (S.S * px / twist + S.V * .55 * np.where(isw, 1, -1))); tone = yt[ID] + mel * _along(S.S, ID, 2 * n, .004 / px, name) + .5 * mel * _along(S.S, ID, 2 * n, .0011 / px, (name, 2)) + ply * tw - .16 * np.abs(S.V) ** 3 + fuzz * _fib((name, "f"), tile, px * 2200, .9) - .8 * (S.ID < 0)
    H = S.H * px + 2.0e-5 * tw + fuzz * 1.5e-4 * _fib((name, "g"), tile, px * 2200, .8); occ = _occ(H, px, 1.6 * tile / n, occ_k); alb = np.exp(tone)[..., None] * np.ones(3); alb = alb / alb.mean() * mean; pack(name, alb, np.full((W, W), rough, np.float32), H, tile=tile, occ=occ, rough_nom=rough, neutral=True, soft=.7)

def fabric_melange(tile=.24):
    """fine wool blend plain weave with strong melange yarns - task chairs, office sofas"""
    _cloth("fabric_melange", tile, 224, lambda i, j: (i + j) % 2 == 0, .56, .30, .8, (.0, -.05, .07), .0016, .07, .64, wob=.05, mel=.17, slub=.10)

def fabric_hopsack(tile=.30):
    """chunky 2 x 2 basket weave (hopsack) of twisted wool yarn - lounge chairs, cushions"""
    _cloth("fabric_hopsack", tile, 160, lambda i, j: (i // 2 + j // 2) % 2 == 0, .57, .36, .85, (.05, -.07, .05), .0032, .06, .66, wob=.045, mel=.12, slub=.08, ply=.075)


def _loops(seed, tile, m, rad, yr, z, arc=(4.2, 7.0), k=15, ell=(.6, 1.0), wig=.12):
    r = rng("loops", seed); px = tile / W; p = bluenoise(m, seed, 3) * W; R = r.uniform(*rad, m) / px; a0 = r.uniform(0, 6.283, m); arc = r.uniform(*arc, m); e = r.uniform(*ell, m); th = r.uniform(0, 3.1416, m); t = np.linspace(0, 1, k)[None, :]; a = a0[:, None] + arc[:, None] * t
    rr = R[:, None] * (1 + wig * np.sin(a * 2 + r.uniform(0, 6.283, (m, 1))) + (t - .5) * r.uniform(-.5, .5, (m, 1))); X, Y = rr * np.cos(a), rr * np.sin(a) * e[:, None]; c, s = np.cos(th)[:, None], np.sin(th)[:, None]
    Z = r.uniform(*z, m)[:, None] / px + r.uniform(.15, .55, (m, 1)) * R[:, None] * np.sin(a + r.uniform(0, 6.283, (m, 1))) * .6; return np.stack([p[:, :1] + X * c - Y * s, p[:, 1:] + X * s + Y * c, Z], -1), np.broadcast_to((r.uniform(*yr, m) / px)[:, None], (m, k)).astype(np.float32)

def boucle_cream(tile=.36, cells=112, more=1.35, k=.2, n=13):
    """bouclé: knots of thick soft yarn in loose rows, curls that stick out of them, and narrow gaps where one looks down on more knots"""
    px = tile / W; r = rng("bcl4"); a, b = np.meshgrid(np.arange(cells), np.arange(cells)); base = np.stack([a, b], -1).reshape(-1, 2).astype(np.float32); base[:, 0] += .5 * (base[:, 1] % 2); extra = r.random((int(more * cells * cells), 2)) * cells; under = r.random((int(1.8 * cells * cells), 2)) * cells; C = (np.concatenate([base + r.normal(0, .27, base.shape), extra, under])) * tile / cells; m = len(C); low = np.arange(m) >= m - len(under); curl = np.concatenate([np.zeros(len(base), bool), r.random(len(extra)) < .04, np.zeros(len(under), bool)])
    u = np.linspace(0, 1, n)[None]; rad = np.where(curl, .00135, .00090) * np.exp(r.normal(0, .26, m)); arc = np.where(curl, r.uniform(4.2, 6.6, m), r.uniform(2.2, 4.6, m)); a0 = r.uniform(0, 6.2832, m); el = r.uniform(.7, 1.15, (m, 2)); th = a0[:, None] + arc[:, None] * (u - .5); dome = np.sin(np.pi * u)
    x = C[:, :1] + rad[:, None] * el[:, :1] * np.cos(th); y = C[:, 1:] + rad[:, None] * el[:, 1:] * np.sin(th); z = np.where(curl, .0016, np.where(low, -.0008, .0004))[:, None] + r.normal(0, .00052, (m, 1)) + (.0015 * dome - .0006); R = np.where(curl, .00062, .00112)[:, None] * np.exp(r.normal(0, .14, (m, 1))) * (.62 + .38 * dome)
    S = Strands(base=-.0021 / px).draw((np.stack([x, y, z], -1) / px).astype(np.float32), (R / px).astype(np.float32), flat=.85, pw=.62); ID = np.maximum(S.ID, 0); H = S.H * px; fuzz = _fib("bcf", tile, .36, 1.0); fine = _fib("bcg", tile, .4, 1.1); ply = np.sin(6.2832 * (S.S * px / .0010 + S.V * .55)); H = H + 1.1e-4 * fine + 5e-5 * ply
    occ = ao(blur(H, .6), px, .0042, 12, 12); crease = np.clip((blur(H, .00055 / px) - H) / .00022, 0, 1.2); occ = occ * (1 - .35 * crease)
    tone = r.normal(0, .05, m)[ID] - .13 * crease + .06 * ply + .09 * fuzz - k * (1 - occ) + .05 * noise("bcm", 9, 30, .7); alb = np.exp(tone[..., None] * np.array([.9, 1, 1.15], np.float32)); alb *= np.array([.7952, .7507, .6595]) / alb.mean((0, 1)); pack("boucle_cream", alb, np.full((W, W), .96, np.float32), H, tile=tile, occ=occ, rough_nom=.96, soft=0.8, mono=True)


def velvet_taupe(tile=.6):
    """short dense mohair velvet: clustered pile tips, soft hand marks where the pile lies the other way"""
    px = tile / W; c = lambda mm: tile / (mm * 1e-3); crush = .8 * noise("vv", 2, 9, 1.9, (1, 1.5)); tuft = noise("vv2", c(5.5), c(1.5), .35, (1, 1.25)); fine = noise("vv3", c(1.6), None, 0); lay = noise("vv4", c(16), c(5), .6, (1, 2.5))
    tone = .03 * crush + .10 * tuft + .05 * fine + .035 * lay; alb = np.exp(tone)[..., None] * np.ones(3); alb = alb / alb.mean() * .66; H = 9e-5 * tuft + 3e-5 * fine
    pack("velvet", alb, np.clip(.90 - .012 * crush, .8, .97), H, tile=tile, occ=np.clip(1 + .10 * tuft + .04 * fine - .1, .6, 1), rough_nom=.9, neutral=True, soft=0.7)


def rug_beige(tile=1.0):
    """tufted loop rug: single loops of soft wool 5 to 6 mm wide that lie in all directions, over a second layer 1.6 mm lower that shows in the gaps (bare ground under 1 %); cream with a few darker loops.
    Quiet on purpose: seen from 1 m the darkest 1 % has half of the light of the median, local contrast .15 (one layer over a dark ground read as spots)"""
    px = tile / W; r = rng("rug", 2); nx, ny = 178, 164; m = nx * ny; n = 2 * m; low = np.arange(n) >= m; w = lambda k, a: noise(k, 3, 18, 1.0) * a / px; at = lambda f, x, y: f[np.mod(y, W).astype(int), np.mod(x, W).astype(int)]
    I, J = np.meshgrid(np.arange(nx), np.arange(ny)); I, J = I.ravel(), J.ravel(); bx, by = (I + .5) * W / nx, (J + .5 + .5 * (I % 2)) * W / ny; bx, by = np.concatenate([bx, bx + .5 * W / nx]), np.concatenate([by, by + .25 * W / ny])
    cx = bx + at(w("rgx", .0016), bx, by) + r.normal(0, .175, n) * W / nx; cy = by + at(w("rgy", .0016), bx, by) + r.normal(0, .2125, n) * W / ny
    t = np.linspace(-1, 1, 7); th = r.normal(1.5708, .95, n)[:, None]; L = r.uniform(.0030, .0040, (n, 1)) / px; top = (np.where(low, .0030, .0046) + r.normal(0, .0005, n) + .0004 * at(noise("rgh", 5, 40, .7), cx, cy))[:, None] / px; bow = r.normal(0, .0007, (n, 1)) / px * (1 - t * t)
    P = np.stack([cx[:, None] + np.cos(th) * t * L - np.sin(th) * bow, cy[:, None] + np.sin(th) * t * L + np.cos(th) * bow, top * np.sqrt(1 - (t * .97) ** 2) - .0012 / px], -1); R = np.broadcast_to((r.uniform(.0022, .0027, n) / px)[:, None], (n, 7)) * (1 + .10 * np.cos(t * 5))
    S = Strands(base=-.0004 / px).draw(P, R.astype(np.float32), flat=.8, pw=.5); ID = np.maximum(S.ID, 0); H = S.H * px + 1.1e-4 * _fib("rgf", tile, 1.0, 3.2); occ = ao(blur(H, .7), px, .0045, 10, 10); lo = smooth(.0004, .0036, blur(H, 1.0))
    lt = r.normal(0, .045, n) - .15 * (r.random(n) < .05) * ~low + .025 * at(noise("rgt", 5, 40, .8), cx, cy); tone = lt[ID] - .20 * (1 - lo) - .12 * (1 - occ) - .05 * np.abs(S.V) ** 3 + .05 * _fib("rgg", tile, 1.0, 2.6) - .10 * (S.ID < 0)
    alb = np.exp(tone)[..., None] * np.ones(3); alb = alb * (np.array([.5692, .5055, .425]) / alb.mean((0, 1))); o = 1 - (1 - occ) * .50
    pack("rug_beige", alb, np.full((W, W), .96, np.float32), H, tile=tile, occ=o, rough_nom=.96, soft=0.7, mono=True)


def leather(tile=.45):
    """semi-aniline cowhide: pebble grain cells of mixed size, creases, follicles, faint tone pull-up. neutral"""
    px = tile / W; c = lambda mm: tile / (mm * 1e-3); wx, wy = noise("lt1", c(14), c(3), 1.2) * .0006 / tile, noise("lt2", c(14), c(3), 1.2) * .0006 / tile; dens = noise("lt3", 3, 12, 1.2); p = bluenoise(36000, "lt", 3); p2 = bluenoise(5200, "ltb", 3); d, i = voronoi(p, 2, dx=wx, dy=wy); D, I = voronoi(p2, 2, dx=wx * 3, dy=wy * 3)
    s = 1 / np.sqrt(36000); e = (d[..., 1] - d[..., 0]) / s; E = (D[..., 1] - D[..., 0]) * np.sqrt(5200); r = rng("lt"); cell = smooth(0, .42, e) * (.75 + .25 * smooth(0, .9, e)); big = smooth(0, .30, E); w = smooth(-1.0, 1.4, dens); hc = r.normal(0, 1, len(p))[i[..., 0]]
    H = 1.35e-4 * cell * (.55 + .45 * w) + 6e-5 * big + 1.1e-5 * blur(hc.astype(np.float32), 1.2) * cell + 4e-6 * noise("lt4", c(.9), None, 0) + 4e-5 * noise("lt5", 8, 40, 1.1); crease = 1 - np.minimum(cell, .35 + .65 * big)
    tone = -.24 * crease + .035 * noise("lt6", 2, 10, 1.5) + .02 * noise("lt7", 10, c(6), 1.0) + .012 * hc * cell; alb = np.exp(tone)[..., None] * np.ones(3); alb = alb / alb.mean() * .70; pack("leather", alb, np.clip(.42 + .16 * crease + .025 * noise("lt8", 3, 30, 1.2), .3, .7), H, tile=tile, rough_nom=.44, neutral=True, flat=True)


def mesh_black(tile=.12):
    """3D knit seat mesh of task chairs: zig-zag ribs with open eyelets, light yarn over a dark core (stays opaque; read as see-through holes)"""
    px = tile / W; nx, ny = 40, 30; gx, gy = W / nx, W / ny; t = np.arange(ny * 6 + 1) / 6; r = rng("mk"); tri = lambda u: np.clip(np.cos(np.pi * u) * 1.5, -1, 1); P, R = [], []
    for i in range(nx):
        for o, z in ((-.17, 0), (.17, .10)): P.append(np.stack([(i + .5 + .30 * tri(t) * (1 if i % 2 else -1) + o) * gx, t * gy, z * gx + .10 * gx * np.sin(t * 6.283 * 1.5 + o * 9)], -1)); R.append(np.full(len(t), .185 * gx))
    u = np.linspace(-1, 1, 5)
    for i in range(nx):
        for j in range(ny):
            if (i + j) % 2 == 1: P.append(np.stack([(i + 1 + .34 * u) * gx, (j + .10 * u) * gy, .16 * gx * (1 - u * u)], -1)); R.append(np.full(5, .15 * gx))          # stitch that ties two ribs together
    S = Strands(base=-.9 * gx).draw(P, R, flat=.9, pw=.5); hole = S.ID < 0; H = S.H * px; tw = np.sin(6.2832 * (S.S * px / .0007 + S.V * .6)); tone = .12 * tw - .25 * np.abs(S.V) ** 3 + .07 * _fib("mkf", tile, .25, .6); alb = np.exp(tone) * .72; alb = np.where(hole, .03, alb).astype(np.float32); alb = blur(alb, .5)
    pack("mesh_knit", alb[..., None] * np.ones(3), np.where(hole, .97, .72).astype(np.float32), H, tile=tile, occ=np.where(hole, .30, _occ(H, px, .002, .7)).astype(np.float32), rough_nom=.8, neutral=True, soft=0.6)


def rope_beige(tile=.12):
    """sixteen plait braided polyester rope: flat carriers of three yarns, two over two under, so the plaits line up as V columns along v"""
    px = tile / W; n = 30; g = W / n; r = rng("rp"); u = np.arange(2 * n * 4 + 1) / 4; P, ids = [], []; f = lambda x: np.tanh(2.0 * np.cos(np.pi / 2 * (x - .5))) * .16 * g
    for i in range(n):
        for q in (-1, 0, 1):
            o = q * .236 * g * .7071 * 1.02; j = i + u; P.append(np.stack([(i + j + 1) / 2 * g + o, (j - i) / 2 * g - o, f(i + j) + (.02 * g if q == 0 else 0)], -1)); ids.append(len(ids))
            j = i - u; P.append(np.stack([(i + j + 1) / 2 * g + o, (i - j) / 2 * g + o, -f(i + j) + (.02 * g if q == 0 else 0)], -1)); ids.append(len(ids))
    S = Strands(base=-.4 * g).draw(P, .132 * g, ids=ids, flat=.8, pw=.5); ID = np.maximum(S.ID, 0); tw = np.sin(6.2832 * (S.S * px / .0010 + S.V * .5)); H = S.H * px + 1.0e-5 * tw; low = smooth(-.12 * g, .16 * g, S.H); tone = r.normal(0, .03, len(ids))[ID] + .05 * tw - .13 * np.abs(S.V) ** 3 - .22 * (1 - low) + .05 * _fib("rpf", tile, .25, .7) - .5 * (S.ID < 0)
    pack("rope_beige", hexlin("#c9bba3") * np.exp(tone)[..., None], np.full((W, W), .88, np.float32), H, tile=tile, occ=_occ(H, px, .003, .75), rough_nom=.88, soft=0.6, mono=True)


def felt(tile=.8):
    """pressed PET felt panel: matted fibres, heather mix of three greys, very flat. neutral"""
    px = tile / W; c = lambda mm: tile / (mm * 1e-3); r = rng("fe"); H = np.zeros((W, W), np.float32); T = np.zeros((W, W), np.float32); cov = np.zeros((W, W), np.float32)
    for k in range(3):
        m = 26000; p = r.random((m, 2)) * W; a = r.uniform(0, 6.283, m)[:, None] + np.cumsum(r.normal(0, .22, (m, 9)), 1); st = r.uniform(.9, 1.9, (m, 1)) * .001 / px * 1.1; Q = np.stack([p[:, :1] + np.cumsum(np.cos(a) * st, 1), p[:, 1:] + np.cumsum(np.sin(a) * st, 1), np.broadcast_to(r.uniform(0, 3, (m, 1)), (m, 9))], -1); S = Strands(base=-1).draw(Q, max(.75, .00022 / px), flat=.3); v = r.choice([-.20, -.06, .05, .17], m, p=[.22, .28, .30, .20]); on = S.ID >= 0; T += np.where(on, v[np.maximum(S.ID, 0)], 0); cov += on; H += S.H * .4
    tone = T / np.maximum(cov, 1) * .9 + .022 * noise("fe1", 4, 40, 1.1) + .035 * noise("fe2", c(5), None, .2); alb = np.exp(blur(tone, .4))[..., None] * np.ones(3); alb = alb / alb.mean() * .70; h = blur(H, .7); pack("felt", alb, np.full((W, W), .96, np.float32), 2.5e-5 * (h - h.mean()) + 1.6e-5 * noise("fe3", c(9), c(2), .5), tile=tile, occ=np.clip(1 + .05 * (h - h.mean()) / h.std() - .06, .7, 1), rough_nom=.96, neutral=True, soft=0.6)


def cork(tile=.6):
    """agglomerated cork: granules 2-7 mm, dark lenticels and binder lines, fine sanded"""
    px = tile / W; c = lambda mm: tile / (mm * 1e-3); r = rng("ck"); w1, w2 = noise("ck1", c(9), c(1.6), 1.0) * .0006 / tile, noise("ck2", c(9), c(1.6), 1.0) * .0006 / tile; p = np.concatenate([bluenoise(9000, "cka", 2), rng("ckb").random((9000, 2))]); d, i = voronoi(p, 2, dx=w1, dy=w2); s = 1 / np.sqrt(len(p)); e = (d[..., 1] - d[..., 0]) / s; i = i[..., 0]
    q = r.choice([-.42, -.16, 0, .10, .22], len(p), p=[.07, .22, .33, .25, .13]) + r.normal(0, .04, len(p)); ang = r.uniform(0, 6.28, len(p)); inner = noise("ck3", c(3), c(1.2), .3); spot = smooth(1.9, 2.5, noise("ck4", c(3.5), c(1.3), .2)); edge = 1 - smooth(.02, .22, e); tone = blur(q[i].astype(np.float32), .6) + .07 * inner - .20 * edge - .45 * spot
    alb = hexlin("#b48e60") * np.exp(tone[..., None] * np.array([.8, 1, 1.35], np.float32)); H = -4e-5 * edge - 1.2e-4 * spot + 1e-5 * inner; pack("cork", alb, np.clip(.88 + .05 * edge, .8, .95), H, tile=tile, occ=1 - .25 * edge - .3 * spot, rough_nom=.9)
