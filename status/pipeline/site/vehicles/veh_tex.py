#!/usr/bin/env python3
"""Texture set "veh_tyre": status/tools/heavy python3 status/pipeline/site/vehicles/veh_tex.py   (--draft = half resolution, PNG previews only)

One tile is 0.5 x 0.5 m of a tyre 200 mm wide; veh_parts.tyre_skin() scales it with the width of the tyre and lays it round the wheel in whole repeats. Rows of v, from below:
  0.000 .. 0.200  tread: four main grooves, slanted sipes, shoulder slots; the blocks have five different lengths, as on a real tyre (it keeps them from humming)
  0.205 .. 0.325  side wall of a car tyre from the rim to the shoulder: rim protector, raised lettering, serrated ring
  0.335 .. 0.455  side wall of a lorry or bus tyre
The lettering gives sizes and load figures only, no maker's name. Letters are drawn as strokes (Hershey), no font file is needed.
Uses the authoring kit of the texture team (pipeline/textures/int/texkit.py)."""
import os, sys
from pathlib import Path
if "--draft" in sys.argv: os.environ["DRAFT"] = "1"
import cv2, numpy as np
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "textures" / "int"))
import texkit as T
from texkit import W, ao, blur, mix, noise, rng, smooth
T.WORK = T.SCRATCH / "vehicles" / "tex"
TILE = .5; PX = TILE / W; MM = 1e-3
U, V = np.meshgrid((np.arange(W) + .5) * PX, (W - np.arange(W) - .5) * PX); U, V = U.astype(np.float32), V.astype(np.float32)      # metres, v upwards (row 0 = top)


def band(x, a, b, e=.0006): return smooth(a - e / 2, a + e / 2, x) * (1 - smooth(b - e / 2, b + e / 2, x))


def pitches(n=17, seed="tyre"):
    """borders of the tread blocks round the tile: five lengths in a random order"""
    k = np.array([.84, .92, 1., 1.09, 1.18]); q = np.resize(k, n); rng(seed).shuffle(q); return np.r_[0, np.cumsum(q) / q.sum()] * TILE


def tread(s):
    """height (m, 0 = running surface) of the tread; s = distance from the middle of the tyre"""
    B = pitches(); a = np.abs(s); sg = np.sign(s); H = np.zeros_like(s); wall = .0007
    near = lambda x, off=0.: np.min([np.abs(np.mod(x - b - off + TILE / 2, TILE) - TILE / 2) for b in B[:-1]], 0)                # distance from the nearest block border
    mid = (B[1:] + B[:-1]) / 2; nearmid = lambda x: np.min([np.abs(np.mod(x - b + TILE / 2, TILE) - TILE / 2) for b in mid], 0)
    def cut(d, w, depth, keep): nonlocal H; H = np.minimum(H, -depth * (1 - smooth(w / 2 - wall / 2, w / 2 + wall / 2, d)) * keep)
    # shoulder blocks: open slots, a little bent, and a blind sipe in the middle of every block
    x = U + sg * (.010 * (a - .055) / .045 + 9. * (a - .055) ** 2); cut(near(x), .0040 + .02 * np.clip(a - .066, 0, .03), .0068, band(a, .0560, .0970, .003)); cut(nearmid(x), .0011, .0045, band(a, .0620, .0830, .002))
    # ribs between the grooves: slanted notches from the outer groove, sipes through the rest of the rib
    x = U - sg * .55 * (a - .0335); f = np.clip((a - .0215) / .0245, 0, 1); cut(near(x, .006), .0012 + .0026 * smooth(.45, .75, f), .0060, band(a, .0200, .0470, .002)); cut(nearmid(x - .004), .0010, .0050, band(a, .0225, .0400, .002))
    # middle rib: short sipes from both sides, offset against each other
    x = U - .45 * s - .009 * (sg > 0); cut(near(x), .0011, .0050, band(a, .0055, .0150, .002))
    G = [(.0175, .0086), (.0500, .0096)]
    for c, w in G: cut(np.abs(a - c), w, .0076, 1.)
    bar = np.abs(np.mod(U - .21 + TILE / 2, TILE) - TILE / 2); H = np.where(np.max([np.abs(a - c) < w / 2 for c, w in G], 0) & (H < -.0060), np.maximum(H, mix(-.0060, -.0076, smooth(.0050, .0062, bar))), H)      # wear indicator
    edge = np.minimum(np.abs(np.abs(a - .0175) - .0043), np.abs(np.abs(a - .0500) - .0048)); return H - .0007 * np.exp(-edge / .0012) * (H > -.001)          # the edges of the ribs are rounded


def text(H, s, u, q, h, high=.0006, squeeze=.82, thick=.15):
    """raised letters: s = words, u = start, q = foot line, h = height of the capitals; all in metres of the tile"""
    k = h / PX; f = k / 21. * 1.; t = max(1, int(round(k * thick))); (w, b), _ = cv2.getTextSize(s, cv2.FONT_HERSHEY_DUPLEX, f, t)[0], 0; pad = 2 * t + 2; I = np.zeros((int(k * 1.7) + 2 * pad, w + 2 * pad), np.uint8); base = int(k * 1.25) + pad
    cv2.putText(I, s, (pad, base), cv2.FONT_HERSHEY_DUPLEX, f, 255, t, cv2.LINE_AA); I = cv2.resize(I, (max(2, int(I.shape[1] * squeeze)), I.shape[0]), interpolation=cv2.INTER_AREA).astype(np.float32) / 255
    y0 = int(round(W - q / PX)) - base; x0 = int(round(u / PX)) - pad; ys = np.arange(I.shape[0]) + y0; xs = (np.arange(I.shape[1]) + x0) % W; H[np.ix_(ys, xs)] = np.maximum(H[np.ix_(ys, xs)], I * high); return u + I.shape[1] * PX


def wall(v0, lorry):
    """side wall, q = height above the rim (0 .. 0.120 m)"""
    q = V - v0; H = np.zeros_like(q); r = lambda a, b, h, e=.0012: h * band(q, a, b, e); m = lambda c, w, h: h * np.exp(-((q - c) / w) ** 2)
    H += .0024 * np.clip(1 - ((q - .0145) / .0068) ** 2, 0, None) ** .5 * (np.abs(q - .0145) < .0068) + m(.0258, .0004, .0004) + m(.0278, .0004, .0004)              # rim protector and two fine lines
    ring = band(q, .0950, .1035, .0005); H += ring * .00035 * (.5 + .5 * np.sin(2 * np.pi * U / (TILE / 216))) + r(.0936, .0946, .0005, .0004) + r(.1040, .1050, .0005, .0004)
    B = pitches(); d = np.min([np.abs(np.mod(U - b - .010 + TILE / 2, TILE) - TILE / 2) for b in B[:-1]], 0); H -= .0030 * (1 - smooth(.0016, .0024, d)) * smooth(.1085, .1125, q)                     # the shoulder slots run out over the edge
    L = np.zeros_like(q)
    if lorry:
        e = text(L, "295/80 R22.5", .015, v0 + .054, .0125, squeeze=1.02); text(L, "152/148 M", e + .014, v0 + .054, .0105, squeeze=1.02); text(L, "REGROOVABLE", .315, v0 + .057, .0070, squeeze=1.02); text(L, "TUBELESS", .315, v0 + .044, .0070, squeeze=1.02)
        text(L, "SINGLE 3550 KG 850 KPA   DUAL 3150 KG 850 KPA   ALL STEEL RADIAL", .020, v0 + .034, .0038, .0004, .95, .13); text(L, "TREAD 4 PLIES STEEL   SIDEWALL 1 PLY STEEL", .150, v0 + .083, .0038, .0004, .95, .13)
    else:
        e = text(L, "205/55 R16", .012, v0 + .054, .0125); text(L, "91V", e + .012, v0 + .054, .0125); text(L, "RADIAL", .285, v0 + .058, .0072); text(L, "TUBELESS", .285, v0 + .045, .0072); mark(L, .430, v0 + .058, .0105)
        text(L, "MAX. LOAD 615 KG (1356 LBS)   MAX. PRESS. 350 KPA (51 PSI)", .018, v0 + .034, .0040, .0004, .80, .13); text(L, "TREAD 1 PLY POLYESTER 2 PLIES STEEL 1 PLY POLYAMIDE   SIDEWALL 1 PLY POLYESTER", .060, v0 + .083, .0038, .0004, .78, .13)
        text(L, "TREADWEAR 300  TRACTION A  TEMPERATURE A", .300, v0 + .034, .0040, .0004, .78, .13)
    return H + L, L


def mark(H, u, v, r):
    """round mark with a tread symbol"""
    d = np.hypot((U - u) / .82, V - v); H[:] = np.maximum(H, .0006 * band(d, r - .0012, r, .0004)); a, b = (U - u) / .82, V - v
    for i in (-1, 0, 1): H[:] = np.maximum(H, .0006 * band(np.abs(a - i * .0045 - .35 * np.abs(b)), -1, .0008, .0004) * (d < r - .003))


def tyre():
    s = V - .100; t = band(V, -.01, .2025, .0004); t = np.where(V > .4775, 1., t); s = np.where(V > .4775, V - .600, s); HT = tread(s); car, L1 = wall(.205, False); lorry, L2 = wall(.335, True); C, D = band(V, .2025, .330, .0004), band(V, .330, .4775, .0004)
    H = HT * t + car * C + lorry * D; letters = L1 * C + L2 * D; H = blur(H, .30 * MM / PX); g = noise("tyre0", TILE / .012, TILE / .0012, .7); H = H + 4e-6 * g * (1 + t)
    occ = ao(H, PX, .007, 10, 10, 1.); face = t * smooth(-.0016, -.0006, HT); q = np.where(C > .5, V - .205, V - .335)
    # linear grey values: the running surface is worn and dusty, grooves are dark with some grit, the side wall has a thin film of dust that the raised parts have lost
    film = noise("tyre1", 2, TILE / .010, 1.4); spots = noise("tyre2", TILE / .020, TILE / .002, .8); grit = smooth(1.1, 2.0, noise("tyre3", TILE / .004, TILE / .0010, .3)); streak = noise("tyre4", 3, TILE / .004, 1.1, stretch=(14, 1))
    a_t = mix(.0125 + .008 * grit, .0290 + .0035 * film + .0030 * spots + .0030 * streak, face) * (1 - .20 * np.exp(-((np.abs(s) - .090) / .012) ** 2)); up = smooth(.00012, .00045, letters)
    a_s = .0165 + .0013 * film + .0012 * streak + .0010 * spots + .0070 * smooth(.088, .118, q) + .0040 * np.exp(-((q - .024) / .006) ** 2) - .0025 * np.exp(-((q - .0145) / .005) ** 2); a_s = a_s * mix(1., 1.16, up)
    alb = np.clip(mix(a_s, a_t, t) * (.55 + .45 * occ), .004, .08); rough = np.clip(mix(.80 + .035 * film + .02 * spots - .05 * up, mix(.95, .88 + .03 * film, face), t), .55, .98)
    k = .8 / np.percentile(alb, 99.9); print("mean grey (linear)", float(alb.mean()), "scale", k)
    tex = np.repeat((alb * k)[..., None], 3, -1).astype(np.float32); m = float(tex.mean()); out = None if "--draft" not in sys.argv else T.WORK / "draft"
    if "--draft" in sys.argv: T.WORK.mkdir(parents=True, exist_ok=True); np.savez_compressed(T.WORK / "draft.npz", H=H.astype(np.float32), alb=alb.astype(np.float32), occ=occ.astype(np.float32), rough=rough.astype(np.float32)); return
    M = T.pack("veh_tyre", tex, rough.astype(np.float32), H.astype(np.float32), tile=TILE, occ=occ.astype(np.float32), rough_nom=.86, neutral=True, rdo=1.5, out=T.ROOT / "assets/tex/veh_tyre" if "--out" not in sys.argv else sys.argv[sys.argv.index("--out") + 1], note="tyre 200 mm wide: tread, side wall of a car, side wall of a lorry")
    print("colour of the material (linear)", 1 / k, T.linhex([1 / k, 1 / k, 1.08 / k]), M)


if __name__ == "__main__": tyre()
