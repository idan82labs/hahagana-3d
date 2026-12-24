"""Four tileable bark sets from CC0 scans -> assets/tex/bark_{brown,grey,palm,eucalyptus}: crop, height-guided seam blending, large stains flattened, colour graded.
usage: python3 -I bark.py [set …]      (also writes cache/bark/<set>.npz for look.py)"""
import functools, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import cv2
import numpy as np
from common import *

N = 1024
OUT = CACHE / "bark"; OUT.mkdir(exist_ok=True)
# source, crop (x, y, w, h) in 2k pixels, seams to blend (px in x, y; 0 = the scan already wraps), mean linear colour, saturation, contrast, normal strength, roughness, real width of the tile (m), flattening of stains
SETS = {
    "bark_brown": dict(src="bark_willow_02", crop=None, seam=(0, 0), mean=(.215, .170, .128), sat=.75, con=1.05, bump=1.0, rough=.93, tile=1.0, flat=.65),
    "bark_grey": dict(src="sakura_bark", crop=None, seam=(0, 0), mean=(.330, .305, .268), sat=.35, con=.62, bump=.75, rough=.86, tile=1.0, flat=.85),
    "bark_palm": dict(src="palm_tree_bark", crop=(0, 2230, 2048, 1866), seam=(0, 220), mean=(.330, .285, .228), sat=.85, con=1.0, bump=1.1, rough=.90, tile=1.0, flat=.45, heal=((.03, .03, .24, .30, .42), (.12, .80, .24, .98, .36))),
    "bark_eucalyptus": dict(src="japanese_sycamore", crop=(0, 2500, 2048, 1596), seam=(0, 260), mean=(.470, .415, .335), sat=1.05, con=.85, bump=.8, rough=.72, tile=1.1, flat=.75)}


def load(i):
    d = SRC / i; g = lambda n: next(d.glob(n + ".*")); r = lambda n, f=cv2.IMREAD_UNCHANGED: cv2.imread(str(g(n)), f); s = lambda a: a.astype(np.float32) / (65535. if a.dtype == np.uint16 else 255.)
    c = srgb2lin(s(r("col", cv2.IMREAD_COLOR))[..., ::-1]).astype(np.float32); n = s(r("nor"))[..., :3][..., ::-1] * 2 - 1; one = lambda a: a if a.ndim == 2 else a[..., 0]; ao, ro, h = (one(s(r(k))) for k in ("ao", "rough", "disp")); lo, hi = np.percentile(h, (.5, 99.5)); return c, n, ao, ro, np.clip((h - lo) / (hi - lo), 0, 1)


def seam(L, ax, n):
    """overlap the last n pixels with the first n; the higher surface wins"""
    if not n: return L
    m = [np.moveaxis(a, ax, 0) for a in L]; h = m[-1]; t = np.linspace(0, 1, n).reshape(-1, *[1] * (h.ndim - 1)); w = np.clip((t - .5) * 3 + .5 + (h[:n] - h[-n:]) * .9 * (1 - np.abs(2 * t - 1)), 0, 1).astype(np.float32); w = np.where(t < .04, 0, np.where(t > .96, 1, w)); w = cv2.GaussianBlur(w, (0, 0), 1.2)
    o = []
    for a in m: q = w if a.ndim == 2 else w[..., None]; b = a[:-n].copy(); b[:n] = a[-n:] * (1 - q) + a[:n] * q; o.append(np.moveaxis(b, 0, ax))
    return o


def wrapblur(a, s): p = int(s * 3); q = np.pad(a, ((p, p), (p, p)) + ((0, 0),) * (a.ndim - 2), mode="wrap"); return cv2.GaussianBlur(q, (0, 0), s)[p:-p, p:-p]


def heal(L, x0, y0, x1, y1, dx):
    """covers a scar (all in shares of the tile): fine detail of the surface dx further round, tone from left and right of the scar at the same height, ragged wide edge"""
    X0, Y0, X1, Y1 = (int(v * N) for v in (x0, y0, x1, y1)); s = (N // 2 - (Y0 + Y1) // 2, N // 2 - (X0 + X1) // 2); h, w = (Y1 - Y0) / 2, (X1 - X0) / 2; y, x = np.mgrid[:N, :N] - N / 2.; g = rng_of("heal", x0, y0); q = sum(cv2.resize(g.normal(size=(k, k)).astype(np.float32), (N, N), interpolation=cv2.INTER_CUBIC) * a for k, a in ((12, 14), (40, 9), (128, 5)))
    d = np.minimum(w - np.abs(x), h - np.abs(y)); m = smoothstep(-6, 34, d + q).astype(np.float32) * (d > -26); keep = (m < .02).astype(np.float32); B = lambda a, sx, sy: cv2.GaussianBlur(a, (0, 0), sigmaX=sx, sigmaY=sy, borderType=cv2.BORDER_REFLECT); o = []
    for a in L:
        t = np.roll(a, s, (0, 1)); f = np.roll(t, -int(dx * N), 1); e = (lambda v: v) if a.ndim == 2 else (lambda v: v[..., None]); low = B(t * e(keep), 75, 7) / e(np.maximum(B(keep, 75, 7), 1e-4)); o.append(np.roll(t * (1 - e(m)) + (low + f - B(f, 18, 7)) * e(m), (-s[0], -s[1]), (0, 1)).astype(np.float32))
    return o


def build(name):
    from encode import encode_set, mips
    k = SETS[name]; L = load(k["src"]); H, W = L[0].shape[:2]
    if k["crop"]: x, y, w, h = k["crop"]; L = [a[y:min(H, y + h), x:x + w] for a in L]
    L = seam(L, 1, k["seam"][0]); L = seam(L, 0, k["seam"][1]); sy, sx = N / L[0].shape[0], N / L[0].shape[1]; L = [cv2.resize(a, (N, N), interpolation=cv2.INTER_AREA) for a in L]; L = functools.reduce(lambda l, q: heal(l, *q), k.get("heal", ()), L); c, n, ao, ro, h = L; c = np.maximum(c, .002)
    n = n * (1, 1, 1); n[..., :2] *= k["bump"]; n = unit(n).astype(np.float32); m = c.mean((0, 1)); y = c @ np.array([.2126, .7152, .0722], np.float32); lo = wrapblur(y, 90); g = (y.mean() / np.maximum(lo, 1e-3)) ** k["flat"]; c = c * g[..., None]; y = y * g; c = y[..., None] * (1 + (c / np.maximum(y, 1e-4)[..., None] - 1) * k["sat"]); q = np.maximum(c / c.mean((0, 1)), 1e-4) ** k["con"]; c = q / q.mean((0, 1)) * np.array(k["mean"]); c = np.clip(c * (.55 + .45 * ao)[..., None] / np.mean(.55 + .45 * ao), .004, .85).astype(np.float32)
    ro = np.clip(k["rough"] + (ro - ro.mean()) * .6, .3, 1); h = np.clip((h - h.min()) / np.ptp(h), 0, 1); np.savez(OUT / f"{name}.npz", rgb=c, n=n, ao=ao, tile=k["tile"]); (encode_set(name, mips(c, n, ao, ro, h, k["rough"], soft=.5))); print(name, "mean", c.mean((0, 1)).round(3).tolist(), "scale", round(sx, 2), round(sy, 2), flush=True)
    b = np.tile(lin2srgb(c), (2, 2, 1)); e = np.tile(n * .5 + .5, (2, 2, 1)); return cv2.resize(np.concatenate([b, e], 1), (1600, 800), interpolation=cv2.INTER_AREA)


if __name__ == "__main__":
    R = [build(n) for n in sys.argv[1:] or SETS]; cv2.imwrite(str(CACHE.parent / "out/bark_sets.jpg"), (np.clip(np.concatenate(R), 0, 1)[..., ::-1] * 255).astype(np.uint8), [cv2.IMWRITE_JPEG_QUALITY, 90])
