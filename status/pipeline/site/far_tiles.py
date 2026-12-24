"""Facade tiles of the far city -> work/facades.npy (layers, 256, 256, 4) uint8, bottom row first.

One layer per style (order of far_city.STYLE), 8 bays x 8 storeys.  Channels: r = brightness of the surface / 1.6, g = glass, b = height over the wall plane (128 = 0, +-1.5 m),
a = share of the building's wall colour (0 = own neutral colour: shutters, frames, rails).  Everything is drawn here, nothing is taken from pictures.
"""
import sys
from pathlib import Path
import cv2, numpy as np
HERE = Path(__file__).resolve().parent; sys.path[:0] = [str(HERE)]
from far_osm import CACHE

S = 128                                                       # pixels per bay / storey while drawing
class Sheet:
    def __init__(s, seed): n = 8 * S; s.c = np.ones((n, n), np.float32); s.g = np.zeros((n, n), np.float32); s.h = np.zeros((n, n), np.float32); s.a = np.ones((n, n), np.float32); s.r = np.random.default_rng(seed)
    def box(s, b, f, x, y, w, h, c=None, g=None, z=None, a=None):
        """bay b, storey f (0 = bottom), x y w h in fractions of the cell from its lower left corner"""
        X0, X1 = int(round((b + x) * S)), int(round((b + x + w) * S)); Y0, Y1 = int(round((f + y) * S)), int(round((f + y + h) * S)); sl = np.s_[max(0, Y0):Y1, max(0, X0):X1]
        if c is not None: s.c[sl] = c
        if g is not None: s.g[sl] = g
        if z is not None: s.h[sl] = z
        if a is not None: s.a[sl] = a
    def window(s, b, f, x, y, w, h, shut=None, depth=-.14, mull=1):
        r = s.r; s.box(b, f, x - .02, y - .025, w + .04, h + .05, c=1.12, a=0, z=.02); s.box(b, f, x, y, w, h, c=.30, g=1, a=0, z=depth)
        for i in range(1, mull + 1): s.box(b, f, x + w * i / (mull + 1) - .008, y, .016, h, c=1.0, g=0, a=0, z=depth + .05)
        k = r.random() if shut is None else shut                # roller shutter, down to a different height in every window
        if k > .35: d = h * min(1, (k - .35) / .55); s.box(b, f, x, y + h - d, w, d, c=.98 + .12 * r.random(), g=0, a=0, z=depth + .06)
        s.box(b, f, x - .03, y - .05, w + .06, .03, c=1.05, a=.4, z=.08)
    def balcony(s, b, f, x, w, rail=.36, deep=-1.3, solid=True, closed=.35):
        r = s.r; s.box(b, f, x, .04, w, .88, c=.55, z=deep, a=1); s.box(b, f, x + .08 * w, .06, w * .84, .70, c=.28, g=1, a=0, z=deep - .05)
        for i in range(1, 3): s.box(b, f, x + .08 * w + .84 * w * i / 3 - .01, .06, .02, .70, c=.95, g=0, a=0, z=deep)
        if r.random() < closed: d = .25 + .5 * r.random(); s.box(b, f, x, .92 - d, w, d, c=1.05 + .15 * r.random(), g=0, a=0, z=-.05)
        s.box(b, f, x, .0, w, .06, c=1.05, a=.8, z=.1, g=0); s.box(b, f, x, .04, w, rail, c=1.02 if solid else .62, a=1 if solid else 0, z=.08, g=0 if solid else .35)
    def ac(s, b, f, x, y): s.box(b, f, x, y, .26, .17, c=1.15, a=0, z=.35, g=0); s.box(b, f, x + .03, y + .03, .12, .11, c=.6, a=0, z=.35)
    def stains(s, amount=.10):
        n = 8 * S; q = cv2.resize(s.r.standard_normal((24, 24)).astype(np.float32), (n, n), interpolation=cv2.INTER_CUBIC); v = cv2.resize(s.r.standard_normal((10, 260)).astype(np.float32), (n, n), interpolation=cv2.INTER_CUBIC); s.c *= np.clip(1 + amount * .35 * q + amount * .2 * v * (s.a > .5), .6, 1.3)
    def out(s):
        ao = np.clip(1 + .28 * np.minimum(0, s.h - cv2.GaussianBlur(np.roll(np.pad(s.h, 0), 0), (0, 0), S * .10)), .35, 1); q = np.stack([s.c * ao / 1.6, s.g, s.h / 3 + .5, s.a], -1); return (np.clip(cv2.resize(q, (256, 256), interpolation=cv2.INTER_AREA), 0, 1) * 255 + .5).astype(np.uint8)


def slab(seed=1, tower=False):
    s = Sheet(seed); kinds = "WBwWBwBW" if not tower else "wW.Bw.WB"
    for f in range(8):
        s.box(0, f, 0, .965, 8, .035, c=.9, z=.03)
        for b, k in enumerate(kinds):
            if k == "W": s.window(b, f, .26, .32, .46, .38) if not tower else s.window(b, f, .3, .32, .36, .40)
            elif k == "w": s.window(b, f, .16, .36, .22, .30, mull=0); s.window(b, f, .64, .47, .15, .19, mull=0); (s.r.random() < .55) and not tower and s.ac(b, f, .1, .08)
            elif k == "B": s.balcony(b, f, .10, .78, rail=.38, solid=not tower or s.r.random() < .6, closed=.5 if not tower else .3)
    for b in (2, 5): s.box(b, 0, .47, 0, .05, 8, c=.93, z=.12)
    s.stains(.13 if not tower else .06); return s.out()


def tower_new(seed=2):
    s = Sheet(seed)
    for f in range(8):
        s.box(0, f, 0, .0, 8, .10, c=1.12, a=.6, z=.05)
        for b, k in enumerate("GBGWWGBG"):
            if k == "G": s.window(b, f, .12, .2, .76, .60, shut=.55 * s.r.random(), mull=2)
            elif k == "B": s.balcony(b, f, 0, 1.0, rail=.34, solid=False, closed=.1)
            else: s.window(b, f, .28, .28, .40, .44)
    s.stains(.03); return s.out()


def villa(seed=3, row=False):
    s = Sheet(seed)
    for f in range(8):
        for b in range(8):
            u = s.r.random()
            if u < .24: continue
            if u < .34: s.balcony(b, f, .05, .9, solid=False, closed=.05)
            elif u < .58: s.window(b, f, .33, .30, .32, .38)
            elif u < .8: s.window(b, f, .22, .24, .52, .46, mull=2)
            else: s.window(b, f, .4, .42, .22, .3, mull=0)
            if s.r.random() < .15: s.ac(b, f, .02, .05)
        if row: s.box(0, f, 0, .95, 8, .05, c=1.1, z=.05)
    s.stains(.07); return s.out()


def office(seed=4):
    s = Sheet(seed)
    for f in range(8):
        s.box(0, f, 0, .30, 8, .56, c=.26, g=1, a=0, z=-.12)
        for b in range(8):
            for i in range(3): s.box(b, f, i / 3 - .012, .30, .024, .56, c=.75, g=0, a=0, z=.0)
            if s.r.random() < .3: d = .1 + .3 * s.r.random(); s.box(b, f, .02, .86 - d, .96, d, c=1.0, g=.15, a=0, z=-.1)
    s.stains(.03); return s.out()


def industrial(seed=5):
    s = Sheet(seed); n = 8 * S; x = np.arange(n) / S; s.c *= (1 + .05 * np.sign(np.sin(x * 2 * np.pi * 9)))[None].astype(np.float32)
    for f in range(8):
        for b in range(8):
            if b % 2 == 0: s.box(b, f, -.02, 0, .04, 1, c=.86, z=.06)
            if f % 2 == 1: s.box(b, f, .06, .45, .88, .30, c=.45, g=.7, a=0, z=-.05)
            elif s.r.random() < .33: s.box(b, f, .15, .0, .7, .85, c=[.7, .95, 1.1, .6][s.r.integers(4)], a=0, z=-.1)
    s.stains(.12); return s.out()


def public(seed=6):
    s = Sheet(seed)
    for f in range(8):
        s.box(0, f, 0, .93, 8, .07, c=1.08, z=.15)
        for b in range(8):
            s.box(b, f, -.05, 0, .1, 1, c=1.05, z=.12); s.window(b, f, .16, .30, .68, .44, mull=2)
    s.stains(.08); return s.out()


def shed(seed=7): s = Sheet(seed); x = np.arange(8 * S) / S; s.c *= (1 + .10 * np.sin(x * 2 * np.pi * 10))[None].astype(np.float32); s.box(1, 0, .1, 0, .7, .75, c=.6, a=0, z=-.05); s.box(5, 1, .2, .3, .5, .4, c=.4, g=.8, a=0); s.stains(.16); return s.out()


def old(seed=8):
    s = Sheet(seed)
    for f in range(8):
        for b in range(8):
            u = s.r.random()
            if u < .3: s.window(b, f, .26, .22, .42, .52)
            elif u < .55: s.window(b, f, .3, .3, .36, .38, mull=0)
            elif u < .72: s.balcony(b, f, .08, .84, solid=s.r.random() < .5, closed=.5)
            if s.r.random() < .3: s.ac(b, f, .66, .1)
    s.stains(.2); return s.out()


def plant(seed=9):
    s = Sheet(seed)
    for f in range(8):
        s.box(0, f, 0, .0, 8, .07, c=.7, a=0, z=.3)
        for b in range(8):
            s.box(b, f, -.03, 0, .06, 1, c=.75, a=0, z=.3); u = s.r.random()
            if u < .5: s.box(b, f, .08, .1, .84, .8, c=.25 + .3 * s.r.random(), z=-1.2, a=.3)
            if u < .3: s.box(b, f, .2 + .3 * s.r.random(), .0, .2, 1, c=1.2, a=0, z=-.2)
    s.stains(.15); return s.out()


if __name__ == "__main__":
    L = [slab(), slab(11, True), villa(), villa(12, True), office(), industrial(), public(), shed(), tower_new(), old(), plant()]; A = np.stack(L); np.save(CACHE / "work/facades.npy", A); print(A.shape)
    def show(t): c = t[..., 0:1] / 255 * 1.6; a = t[..., 3:] / 255; k = c * (a * np.array([.68, .76, .80]) + (1 - a) * .8); g = t[..., 1:2] / 255; return np.clip((k * (1 - g) + np.array([.42, .36, .30]) * g) * 255, 0, 255).astype(np.uint8)[::-1]
    P = [cv2.resize(show(t), None, fx=2, fy=2, interpolation=cv2.INTER_CUBIC) for t in L]; P.append(np.zeros_like(P[0])); cv2.imwrite(str(CACHE / "work/facades.jpg"), np.concatenate([np.concatenate(P[i:i + 4], 1) for i in (0, 4, 8)]), [1, 92])
