#!/usr/bin/env python3
"""Texture sets of the ground-floor shops: status/tools/heavy python3 status/pipeline/building/l00_textures.py [set ...]

 bld_brick_tile   cream glazed 300 x 100 wall tiles in running bond (cafe)                       tile 1.2 m
 bld_zellige      hand-cut glazed 100 x 100 tiles, neutral: the colour comes from the material   tile 1.2 m
 bld_herringbone  oak boards 150 x 600 laid in herringbone, zigzag columns upright               tile 1.697 m
 bld_woodwool     coarse wood-wool boards 600 x 1200 between the beams of the lobby, neutral     tile 1.2 m
 bld_oak_boards   oak boards 64 mm with 11 mm grooves between them (lobby, meeting room)         tile 1.2 m across, 2.4 m along the grain
Uses the authoring kit of the texture team (pipeline/textures/int/texkit.py); the boards are cut from the wood_oak set."""
import sys
from pathlib import Path
import numpy as np, cv2
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "textures" / "int"))
import texkit as T
from texkit import W, blur, ao, hexlin, mix, noise, rng, sample, slopes, smooth, srgb2lin
from sets_stone import _tiles, _reprint
from sets_wood import OAK as LOG, _cut, _shade
OAK = T.WORK                                                             # PNG masters of the interior sets
T.WORK = T.SCRATCH / "building" / "l00" / "work"
OUT = T.ROOT / "assets" / "tex"


def bld_brick_tile(tile=1.2):
    """glazed cream tiles with soft, uneven edges; the glaze pools at the rim and every tile sits at its own small angle"""
    px = tile / W; c = lambda mm: tile / (mm * 1e-3); nu, nv = 4, 12; ids, lx, ly, _, (a, b) = _tiles(tile, nu, nv, "bt", .006, shift=.5); m = nu * nv; r = rng("bt")
    wx, wy = noise("btx", 6, c(60), 1.2) * .0005, noise("bty", 6, c(60), 1.2) * .00045
    dx = a / 2 - np.abs(lx + wx + r.normal(0, .0007, m)[ids]); dy = b / 2 - np.abs(ly + wy + r.normal(0, .0007, m)[ids]); q = .006                              # rounded corners
    e = np.where((dx < q) & (dy < q), q - np.hypot(np.maximum(q - dx, 0), np.maximum(q - dy, 0)), np.minimum(dx, dy)) - .0016
    face = smooth(-px * .6, px * .6, e); wv = _reprint(np.dstack([noise("bt1", 7, c(45), .8), noise("bt2", c(28), c(8), .7), noise("bt3", 5, c(30), 1.3)]), ids, m, "bt")
    pil = .0016 * (1 - np.exp(-np.maximum(e, 0) / .0030)); H = wv[..., 0] * 9e-5 + wv[..., 1] * 1.1e-5 + pil; rim = np.exp(-np.maximum(e, 0) / .0034)
    tone = r.normal(0, .035, m)[ids] - .06 * rim + .020 * wv[..., 2] + .012 * wv[..., 0]; warm = r.normal(0, 1, m)[ids] * .010 + .030 * rim
    alb = hexlin("#ece2cf") * np.exp(tone[..., None] * np.array([.92, 1, 1.15], np.float32) + warm[..., None] * np.array([.5, -.2, -1.6], np.float32))
    g = noise("btg", c(7), c(2), .4); alb = mix(hexlin("#9c8f79") * (1 + .05 * g + .05 * noise("btg2", 3, 20, 1.2))[..., None], alb, face[..., None])
    tx, ty = r.normal(0, .012, m), r.normal(0, .010, m); bow = r.normal(.010, .010, m); H = mix(-.0008 + g * 4e-5, H, face); sx, sy = slopes(H, px)
    sx = sx + (tx[ids] - bow[ids] * lx / .15) * face; sy = sy + ty[ids] * face; occ = ao(H, px, .010, 10, 10, .9)
    T.pack("bld_brick_tile", alb, mix(.88, .24 + .02 * wv[..., 1] + .05 * rim, face), H, slope=(sx, sy), occ=occ, tile=tile, alb_uastc=False, out=OUT / "bld_brick_tile", note="running bond 300 x 100")


def bld_zellige(tile=1.2):
    """100 x 100 hand-cut glazed tiles: chipped edges, strong tilt from tile to tile, glaze thin on the arris; grey values only"""
    px = tile / W; c = lambda mm: tile / (mm * 1e-3); nu = 12; ids, lx, ly, _, (a, b) = _tiles(tile, nu, nu, "ze", .002); m = nu * nu; r = rng("ze")
    rag = noise("zer", c(14), c(3), .9) * .0004; dx = a / 2 - np.abs(lx + noise("zex", 8, c(50), 1.2) * .0008 + r.normal(0, .0007, m)[ids]); dy = b / 2 - np.abs(ly + noise("zey", 8, c(50), 1.2) * .0008 + r.normal(0, .0007, m)[ids]); e = np.minimum(dx, dy) - .0010 + rag
    chip = smooth(1.9, 2.6, noise("zec", c(26), c(7), .6)) * np.exp(-np.maximum(e, 0) / .006); face = smooth(-px * .6, px * .6, e - chip * .0022)
    wv = _reprint(np.dstack([noise("ze1", 9, c(35), .9), noise("ze2", c(20), c(6), .5), noise("ze3", 5, c(22), 1.2)]), ids, m, "ze"); rim = np.exp(-np.maximum(e, 0) / .0026)
    H = wv[..., 0] * 1.9e-4 + wv[..., 1] * 1.4e-5 + .0011 * (1 - np.exp(-np.maximum(e, 0) / .0024)); tone = r.normal(0, .115, m)[ids] + .055 * wv[..., 2] - .05 * wv[..., 0] + .16 * rim
    alb = np.repeat((.62 * np.exp(tone))[..., None], 3, -1).astype(np.float32); alb = mix(np.full(3, .50, np.float32) * (1 + .05 * noise("zeg", c(8), c(2), .4))[..., None], alb, face[..., None])
    tx, ty = r.normal(0, .026, m), r.normal(0, .024, m); H = mix(-.0006, H, face); sx, sy = slopes(H, px); sx = sx + tx[ids] * face; sy = sy + ty[ids] * face; occ = ao(H, px, .006, 10, 10, .8)
    T.pack("bld_zellige", alb, mix(.9, .17 + .02 * wv[..., 1] + .10 * rim, face), H, slope=(sx, sy), occ=occ, tile=tile, mono=True, out=OUT / "bld_zellige", note="100 x 100, neutral")


def bld_herringbone(tile=2 * .6 * 2 ** .5, w=.15, L=.6):
    """boards w x L under 45 degrees; period sqrt(2) w across, sqrt(2) L up"""
    n = T.N * T.SS; px = tile / n; x, y = np.meshgrid((np.arange(n) + .5) * px, (n - np.arange(n) - .5) * px); s = 2 ** -.5; X, Y = (x - y) * s, (x + y) * s                    # board frame, X and Y along the two board directions
    k = np.floor(Y / w); X1 = X - k * w; t = np.mod(X1, 2 * L); horiz = t < L; u = np.where(horiz, t, 0)
    kx = np.floor(X / w); Y1 = Y - kx * w                                                                                                     # upright boards fill the rest: column kx, each starts one board width above the lying one
    v0 = np.mod(Y1 - w + 1e-9, 2 * L); a = np.where(horiz, u, v0); b = np.where(horiz, Y - k * w, X - kx * w)                                  # position along and across the board; its centre, wrapped to one tile, is the seamless id
    cx = np.where(horiz, X - a + L / 2, X - b + w / 2); cy = np.where(horiz, Y - b + w / 2, Y - a + L / 2); mu, mv = np.mod((cx + cy) * s + 1e-4, tile), np.mod((cy - cx) * s + 1e-4, tile)
    ids = (np.rint(mu / (w * s)).astype(int) * 97 + np.rint(mv / (w * s)).astype(int) * 3 + horiz) % 4096; uq, ids = np.unique(ids, return_inverse=True); ids = ids.reshape(n, n); m = len(uq); r = rng("hb")
    load = lambda q: cv2.imread(str(OAK / f"wood_oak_{q}.png"), cv2.IMREAD_COLOR)[..., ::-1].astype(np.float32) / 255
    A, R = load("albedo"), load("arh")[..., 1]; S = A.shape[0] / 1.2; off = r.random((m, 2)) * A.shape[0]; fl = np.where(r.random(m) < .5, -1., 1.)
    gx, gy = b * S * fl[ids] + off[ids, 0], a * S + off[ids, 1]                                                                                                              # grain runs along v in the source
    alb = srgb2lin(sample(A, gx, gy)); alb = alb / alb.mean() * hexlin("#c19a6b"); rgh = sample(R, gx, gy); e = np.minimum(np.minimum(a, L - a), np.minimum(b, w - b)); gap = smooth(.0004, .0011, e)
    tone = r.normal(0, .115, m)[ids]; red = r.normal(0, .035, m)[ids]; alb = alb * np.exp(tone[..., None] + red[..., None] * np.array([1, .1, -1.2], np.float32)) * (.30 + .70 * gap)[..., None]
    H = -.0012 * np.exp(-np.maximum(e - .0004, 0) / .0009) + r.normal(0, .00012, m)[ids] - 4e-5 * (rgh - rgh.mean()) / (rgh.std() + 1e-6); occ = ao(H, px, .006, 8, 8, .8)
    T.pack("bld_herringbone", alb, np.clip(.46 * rgh / rgh.mean(), .3, .75) + .3 * (1 - gap), H, occ=occ, tile=tile, mono=False, alb_uastc=False, out=OUT / "bld_herringbone", note="150 x 600 boards at 45 degrees")
    return ids, horiz


def bld_woodwool(tile=1.2):
    """cement-bound wood wool, coarse grade as in the brochure: shredded spruce, flat curled ribbons 3-9 mm wide and 60-190 mm long, laid over each other in all directions, with dark holes between them"""
    n = W; px = tile / n; r = rng("ww2"); H = np.full((n, n), -.0063, np.float32); tone = np.full((n, n), -.7, np.float32); q = np.linspace(0, 1, 13)
    for g, k in enumerate((2700, 2500, 2000, 1300, 580)):                                                                                      # from the bottom to the top; every layer has fewer strands than the one below it
        L = np.exp(r.uniform(np.log(.056), np.log(.19), k)); w = np.exp(r.normal(np.log(.0026), .32, k)).clip(.0014, .0047); st = (L / 12)[:, None]
        a = r.uniform(0, 2 * np.pi, k)[:, None] + (r.normal(0, 8, k)[:, None] * q + r.normal(0, 13, k)[:, None] * (q * q / 2 - q ** 3 / 3)) * L[:, None]; a = (a[:, 1:] + a[:, :-1]) / 2; o = np.zeros((k, 1)); p = r.random((k, 2)) * tile
        X, Y = p[:, :1] + np.concatenate([o, np.cumsum(np.cos(a) * st, 1)], 1), p[:, 1:] + np.concatenate([o, np.cumsum(np.sin(a) * st, 1)], 1)
        z = .0015 * g + r.uniform(-.0006, .0013, k)[:, None] + r.uniform(.0003, .0015, k)[:, None] * np.sin(q * np.pi * r.uniform(.7, 2.2, k)[:, None] + r.uniform(0, 6.28, k)[:, None])
        R = w[:, None] * (.62 + .38 * np.abs(np.cos(q * r.uniform(1, 5, k)[:, None] + r.uniform(0, 3.14, k)[:, None]))) * np.minimum(1, 6 * np.minimum(q, 1 - q) + .55)                                                      # a ribbon that turns shows its narrow side
        S = T.Strands(base=-1e3).draw(np.stack([X, Y, z], -1) / px, (R / px).astype(np.float32), flat=.42, pw=.36); ID = np.maximum(S.ID, 0); up = S.H * px > H; tone = np.where(up, (r.normal(0, .13, k) - .02 * (4 - g))[ID] + .05 * np.sin(S.V * 7 + ID * 1.7) + .04 * np.sin(S.V * 13 + ID), tone); H = np.where(up, S.H * px, H)
    H = blur(H, .7) + 8e-5 * noise("wwf", tile / .0044, tile / .0016, .3)
    u, v = (np.arange(n) + .5) * px, (n - np.arange(n) - .5) * px; e = np.minimum(np.abs(np.mod(u + .3, .6) - .3)[None], np.minimum(v, tile - v)[:, None]); edge = smooth(.0012, .0075, e); H = np.where(edge < 1, mix(np.minimum(H, -.004), H, edge), H).astype(np.float32)                              # joint between two boards: a shallow V
    occ = ao(H, px, .014, 14, 14, 1.0); level = np.clip((H + .0035) / .0105, 0, 1); board = np.where(np.floor(u / .6) % 2 < 1, .025, -.025)[None]
    g = .80 * np.exp(tone + board + .05 * noise("wwc", tile / .024, tile / .004, .9) + .03 * noise("ww1", 3, 40, 1.0)) * (.34 + .66 * level ** .8) * (.40 + .60 * occ) * (.45 + .55 * edge)
    T.pack("bld_woodwool", np.repeat(g[..., None], 3, -1).astype(np.float32), np.full((n, n), .92, np.float32), H, occ=occ, tile=tile, mono=True, out=OUT / "bld_woodwool", note="strands 3-9 mm, boards 600 x 1200, neutral")


def bld_oak_boards(tile=1.2, n=16, gap=.011, depth=.010):
    """narrow oak boards with shallow grooves, every board its own cut, 2.4 m long (stored at half resolution along the grain). In a texture the grooves fade evenly with the distance; modelled ones of one pixel break into dashes"""
    px = tile / W; r = rng("ob"); e = np.round(np.arange(n + 1) * W / n).astype(int); A, B, C = [], [], []; pitch = tile / n; half = lambda a: (a[:, ::2] + a[:, 1::2]) / 2
    for j in range(n): t, p, c, _ = _cut(2 * W, e[j + 1] - e[j], px, ("ob", j), LOG, ("rift", "quarter", "rift", "crown", "quarter")[j % 5], .8); A.append(half(t - t.mean()) + r.normal(0, .075)); B.append(half(p)); C.append(half(c) + r.normal(0, .4))
    t, p, c = (np.concatenate(q) for q in (A, B, C)); a = _shade(t, c, "#c39c6e"); y = np.mod((np.arange(W) + .5) * px, pitch)[:, None] - pitch / 2 + np.zeros((1, W)); d = ((pitch - gap) / 2 - np.abs(y)).astype(np.float32); face = smooth(-px * .5, px * .5, d); q = .0020
    lip = (np.sqrt(np.clip(1 - (1 - np.clip(d / q, 0, 1)) ** 2, 0, 1)) - 1) * q; near = np.exp(-np.maximum(d, 0) / .0030)
    occ = mix(.34 - .10 * np.clip(-d / (gap / 2), 0, 1), 1 - .2 * p - .20 * near, face); alb = a * mix(.44, 1 - .16 * near, face)[..., None]; H = np.where(d > 0, lip, -q) - 5e-5 * p * face
    T.pack("bld_oak_boards", alb, mix(.75, np.clip(.50 + .16 * p, .35, .8), face), H.astype(np.float32), tile=tile, occ=occ.astype(np.float32), height=face * (1 + lip / depth), relief=depth, turn=True, mono=True, out=OUT / "bld_oak_boards", note="16 boards, pitch 75 mm, half resolution along the grain")


if __name__ == "__main__":
    for q in sys.argv[1:] or ("bld_brick_tile", "bld_zellige", "bld_herringbone", "bld_woodwool", "bld_oak_boards"): globals()[q]()
