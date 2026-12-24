"""Numpy toolkit for our own tileable height fields and materials. Pictures: row 0 = top, x right; heights in metres; everything periodic.

    k = Kit("stucco", tile=1.5)            # seed comes from the name -> deterministic
    h = k.fbm(4, 9, .55) * .0006 ...       # noise is unit variance
    n = k.normal(h); ao = k.ao(h)
"""
import json, os, sys, zlib
from pathlib import Path
import cv2, numpy as np
from scipy.spatial import cKDTree
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from encode import ROOT, SCRATCH, decode, encode_set, lin2srgb, mips, srgb2lin
f32 = np.float32; OUT = Path(SCRATCH) / "textures_ext/out"


def hexlin(h): return srgb2lin(np.array([int(h[i:i + 2], 16) for i in (1, 3, 5)], f32) / 255)
def lum(c): return (np.asarray(c)[..., :3] @ np.array([.2126, .7152, .0722], f32)).astype(f32)
def sat(x): return np.clip(x, 0, 1)
def smooth(a, b, x): t = sat((x - a) / (b - a)); return t * t * (3 - 2 * t)
def mix(a, b, t):
    a, b, t = np.asarray(a, f32), np.asarray(b, f32), np.asarray(t, f32)
    if t.ndim == 2 and (a.ndim == 3 or b.ndim == 3 or a.shape == (3,) or b.shape == (3,)): t = t[..., None]
    return a + (b - a) * t
def unit(x): x = x - x.mean(); return (x / max(x.std(), 1e-9)).astype(f32)
def rng01(x, lo=.5, hi=99.5): a, b = np.percentile(x, (lo, hi)); return sat((x - a) / max(b - a, 1e-9)).astype(f32)
def saturate(c, s): l = lum(c)[..., None]; return np.maximum(0, l + (c - l) * s)


class Kit:
    def __init__(self, name, tile, n=1024):
        n = int(os.environ.get("TEXRES", n)); self.name, self.tile, self.n, self.px = name, tile, n, tile / n        # TEXRES=1024 for quick drafts
        self.r = np.random.default_rng(zlib.crc32(name.encode())); i = np.arange(n, dtype=f32) + .5
        self.x, self.y = np.meshgrid(i * self.px, (n - i) * self.px)      # metres; y grows upwards (picture top = max y)
        f = np.fft.fftfreq(n) * n; self.fx, self.fy = np.meshgrid(np.fft.rfftfreq(n) * n, f); self.fr = np.hypot(self.fx, self.fy)

    # ---- noise (unit variance, periodic)
    def white(self): return self.r.standard_normal((self.n, self.n)).astype(f32)
    def shape(self, w, H): return np.fft.irfft2(np.fft.rfft2(w) * H, s=(self.n, self.n)).astype(f32)
    def fbm(self, lo, hi=512, beta=1.0, ax=1.0, ay=1.0):
        """band-limited 1/f^beta noise; lo..hi = cycles per tile; ax, ay = elongation of the features along x / y (ax=1, ay=.1: streaks along x)"""
        f = np.hypot(self.fx * ax, self.fy * ay); H = np.where(f > 0, np.maximum(f, 1e-6) ** -beta, 0) * np.exp(-(lo / np.maximum(f, 1e-6)) ** 4 * .7) * np.exp(-(f / hi) ** 4 * .7)
        return unit(self.shape(self.white(), H))
    def band(self, size, spread=.45, ax=1.0, ay=1.0):
        """noise with one dominant feature size in metres"""
        f0 = self.tile / size / 2; f = np.hypot(self.fx * ax, self.fy * ay); H = np.exp(-(np.log(np.maximum(f, 1e-6) / f0) / spread) ** 2) * (f > 0); return unit(self.shape(self.white(), H))
    def streak(self, wmin, wmax, length, beta=.5, tail=1.5):
        """lines along y: widths wmin..wmax (m), typical length (m); tail = how softly strokes end"""
        lo, hi = self.tile / 2 / wmax, min(self.tile / 2 / wmin, self.n / 2); f = np.maximum(self.fx, 1e-6); fc = self.tile / 2 / length; H = f ** -beta * np.exp(-(lo / f) ** 4 * .7) * np.exp(-(f / hi) ** 4 * .7) * (self.fx > 0) / (1 + (self.fy / fc) ** 2) ** tail
        return unit(self.shape(self.white(), H))
    def blur(self, a, s, sy=None):
        """gaussian, s in metres (sy: along y)"""
        sx, sy = s / self.px, (s if sy is None else sy) / self.px; G = np.exp(-2 * (np.pi / self.n) ** 2 * ((self.fx * sx) ** 2 + (self.fy * sy) ** 2))
        return self.shape(a, G) if a.ndim == 2 else np.dstack([self.shape(a[..., i], G) for i in range(a.shape[2])])
    def warp(self, a, dx, dy, order=cv2.INTER_LINEAR):
        """a sampled at +(dx, dy) metres (y up), wrapping"""
        i = np.arange(self.n, dtype=f32); X, Y = np.meshgrid(i, i); X = np.mod(X + dx / self.px, self.n).astype(f32); Y = np.mod(Y - dy / self.px, self.n).astype(f32); p = 4
        b = np.pad(a, ((p, p), (p, p)) + ((0, 0),) * (a.ndim - 2), mode="wrap"); return cv2.remap(b.astype(f32), X + p, Y + p, order)

    # ---- points and cells
    def points(self, size, jitter=1.0, relax=0):
        """~evenly spread periodic points, spacing `size` metres"""
        m = max(2, int(round(self.tile / size))); g = (np.stack(np.meshgrid(np.arange(m), np.arange(m)), -1).reshape(-1, 2) + .5 + (self.r.random((m * m, 2)) - .5) * jitter) * (self.tile / m); g = np.mod(g, self.tile)
        for _ in range(relax):
            d, i = cKDTree(g, boxsize=self.tile).query(g, 7); v = g[:, None] - g[i[:, 1:]]; v -= np.round(v / self.tile) * self.tile; dd = np.maximum(np.linalg.norm(v, axis=2, keepdims=True), 1e-6); g = np.mod(g + (v / dd * np.maximum(0, size - dd)).sum(1) * .25, self.tile)
        return g
    def cells(self, p, k=2, dx=None, dy=None, ax=1.0, workers=2):
        """distances (m) to and indices of the k nearest points; dx, dy warp the lookup"""
        X, Y = self.x if dx is None else self.x + dx, self.y if dy is None else self.y + dy; q = np.stack([np.mod(X, self.tile), np.mod(Y, self.tile)], -1).reshape(-1, 2)
        d, i = cKDTree(np.mod(p, self.tile * (1 - 1e-9)), boxsize=self.tile).query(q, k, workers=workers); s = (self.n, self.n, k); return d.reshape(s).astype(f32), i.reshape(s)
    def edge(self, p, i, dx=0, dy=0):
        """distance (m) to the border between the two nearest cells (same warp as in cells)"""
        v = p[i[..., 1]] - p[i[..., 0]]; v -= np.round(v / self.tile) * self.tile; m = np.stack([self.x + dx, self.y + dy], -1) - p[i[..., 0]]; m -= np.round(m / self.tile) * self.tile
        L = np.maximum(np.linalg.norm(v, axis=2), 1e-9); return (L / 2 - (m * v).sum(2) / L).astype(f32)

    # ---- laying patterns: (unit id, local x, local y from the unit centre, distance to the unit edge in m)
    def bond(self, L, W, shift=.5, joint=.004, upright=False):
        """running bond of L x W units, long side along x (along y when upright): id, position in the unit along / across, distance to the edge"""
        X, Y = (self.y, self.x) if upright else (self.x, self.y); nr, nc = round(self.tile / W), round(self.tile / L); j = np.floor(Y / W).astype(int); o = np.mod(j * shift, 1) * L; i = np.floor((X + o) / L).astype(int)
        u = (X + o - (i + .5) * L).astype(f32); v = (Y - (j + .5) * W).astype(f32); return (j % nr) * nc + i % nc, u, v, np.minimum(L / 2 - np.abs(u), W / 2 - np.abs(v)) - joint / 2
    def herringbone(self, a, joint=.003):
        """90 degree herringbone of a x 2a units; tile must be a multiple of 4a"""
        n = round(self.tile / a); i = np.floor(self.x / a).astype(int); j = np.floor(self.y / a).astype(int); m = (i - j) % 4; H = m < 2
        i0 = np.where(m == 1, i - 1, i); j0 = np.where(m == 2, j - 1, j); cx = (i0 + np.where(H, 1., .5)) * a; cy = (j0 + np.where(H, .5, 1.)) * a; x, y = (self.x - cx).astype(f32), (self.y - cy).astype(f32)
        u, v = np.where(H, x, y), np.where(H, y, -x); return ((j0 % n) * n + i0 % n), u, v, np.minimum(a - np.abs(u), a / 2 - np.abs(v)) - joint / 2, H
    def per(self, ident, lo=0., hi=1., normal=False):
        """one random value per unit"""
        m = int(ident.max()) + 1; return (self.r.standard_normal(m) * hi + lo if normal else self.r.uniform(lo, hi, m)).astype(f32)[ident]
    def shuffle(self, a, ident):
        """same texture, but every unit shows another part of it"""
        return self.warp(a, self.per(ident, 0, self.tile), self.per(ident, 0, self.tile))

    # ---- mineral bodies
    def grains(self, size, jitter=1.0, warp=.35, relax=0):
        """irregular crystal / aggregate cells: id per pixel, distance to the cell border (m), points"""
        p = self.points(size, jitter, relax); b = self.band(size * 1.3) * size * warp * .35; c = self.band(size * 1.3) * size * warp * .35; d, i = self.cells(p, 2, b, c); return i[..., 0], (d[..., 1] - d[..., 0]) * .5, p
    def pits(self, spacing, rmin, rmax, share=1.0, soft=.35, power=2.0):
        """round air voids: 0..1 depth mask; radii in m, power > 1 = mostly small ones"""
        p = self.points(spacing, 1.0); d, i = self.cells(p, 1, *(self.band(rmax * 2) * rmax * .12 for _ in (0, 1))); r = rmin + (rmax - rmin) * self.r.random(len(p)) ** power; r[self.r.random(len(p)) > share] = -1; R = r[i[..., 0]].astype(f32); d = d[..., 0]
        return np.where(R > 0, 1 - smooth(1 - soft * 2, 1, d / np.maximum(R, 1e-6)), 0).astype(f32)

    # ---- height -> shading
    def normal(self, h, k=1.0):
        gx = (np.roll(h, -1, 1) - np.roll(h, 1, 1)) / (2 * self.px) * k; gy = (np.roll(h, 1, 0) - np.roll(h, -1, 0)) / (2 * self.px) * k      # y up
        n = np.dstack([-gx, -gy, np.ones_like(gx)]).astype(f32); return n / np.linalg.norm(n, axis=2, keepdims=True)
    def ao(self, h, radius=.02, dirs=8, steps=7, k=1.0):
        """horizon-based, cosine weighted"""
        o = np.zeros_like(h); R = max(1.5, radius / self.px); st = np.unique(np.round(np.geomspace(1, R, steps)).astype(int))
        for a in range(dirs):
            c, s = np.cos(2 * np.pi * (a + .5) / dirs), np.sin(2 * np.pi * (a + .5) / dirs); m = np.zeros_like(h)
            for t in st:
                dx, dy = int(round(c * t)), int(round(s * t))
                if dx or dy: m = np.maximum(m, (np.roll(h, (dy, -dx), (0, 1)) - h) * k / (np.hypot(dx, dy) * self.px))
            o += 1 / (1 + m * m)                                  # cos^2 of the horizon
        return (o / dirs).astype(f32)

def blend_n(a, b):
    """detail normal b on top of a (reoriented)"""
    t = a + np.array([0, 0, 1], f32); u = b * np.array([-1, -1, 1], f32); r = t * (t * u).sum(2, keepdims=True) / t[..., 2:] - u; return r / np.linalg.norm(r, axis=2, keepdims=True)


def flat_light(a, sigma_px, keep=0.0):
    """remove slow brightness and colour drifts (baked light, visible repeats) from a tileable image; keep = remaining share"""
    n = a.shape[0]; fx, fy = np.meshgrid(np.fft.rfftfreq(n), np.fft.fftfreq(n)); G = np.exp(-2 * (np.pi * sigma_px) ** 2 * (fx ** 2 + fy ** 2)); out = np.empty_like(a)
    for c in range(a.shape[2] if a.ndim == 3 else 1):
        q = a[..., c] if a.ndim == 3 else a; b = np.fft.irfft2(np.fft.rfft2(q) * G, s=q.shape); m = q.mean(); r = q * (m / np.maximum(b, 1e-4)) ** (1 - keep)
        if a.ndim == 3: out[..., c] = r
        else: out = r
    return out.astype(f32)


def fit(a, mean, contrast=1.0, lo=.0, hi=1.0):
    """set the mean linear colour of an albedo and scale its contrast around it (in log space, keeps hue relations)"""
    mean = np.asarray(mean, f32); m = a.reshape(-1, 3).mean(0); l = np.log(np.maximum(a / m, 1e-3)) * contrast; r = np.exp(l); r *= mean / np.maximum(r.reshape(-1, 3).mean(0), 1e-6); return np.clip(r, lo, hi).astype(f32)


def whiten(c, top=.92, level=False):
    """split an albedo into neutral, bright modulation x mean colour (goes to `color`): the 5-bit block colours of ETC1S then neither band nor tint smooth surfaces.
    Hue variation too faint for that code (it would come out as patches of 3 %) is dropped. Sets with very different hues (red paint over concrete) stay as they are.
    level: keep the brightness of the original, only the hue moves (sets that others use with a colour of their own). Returns (texture, colour factor)"""
    m = c.reshape(-1, 3).mean(0); w = c / m; grey = lum(w)[..., None]; k = float(m.max()) if level else min(.85, top / float(np.percentile(w[::2, ::2], 99.8)))
    if np.percentile(np.abs(w / np.maximum(grey, 1e-4) - 1)[::2, ::2].max(2), 90) < .022: w = np.repeat(grey, 3, 2)
    if k >= m.max(): return np.clip(w * k, 0, top), m / k
    return np.clip(w * (lum(m) if np.ptp(w[0, 0]) == 0 and np.ptp(m) < .03 else m), 0, 1), np.ones(3, f32)


def finish(name, albedo, rough, h=None, px=None, normal=None, ao=None, height=None, r0=None, soft=None, rdo=None, q=None, relief=None, encode=None, own=True, noisy=None, white=True, spec_aa=1.0):
    """albedo linear, rough absolute, h metres (or a ready normal map). Writes drafts (PNG) and, unless DRAFT=1, the KTX2 files; stats.json feeds materials.py"""
    d = OUT / name; d.mkdir(parents=True, exist_ok=True)
    noisy = not own if noisy is None else noisy; soft = (1.0 if noisy else .65) if soft is None else soft; rdo = (10 if noisy else 3) if rdo is None else rdo; q = q or ((205, 130) if noisy else (225, 155))      # noise hides coding errors
    if height is None: height = rng01(h, .1, 99.9) if h is not None else np.full(rough.shape, .5, f32)
    if relief is None: relief = float(np.percentile(h, 99.9) - np.percentile(h, .1)) if h is not None else 0
    albedo = np.clip(albedo, .008, .9); albedo, tint = whiten(albedo, level=white == "level") if white else (albedo, np.ones(3, f32)); r0 = float(r0 or np.clip(rough, 0, 1).mean()); L = mips(albedo, normal, np.ones_like(rough) if ao is None else ao, rough, height, r0, spec_aa, soft)
    for k, a in zip(("albedo", "normal", "arh"), (lin2srgb(L[0][0]), L[0][1] * .5 + .5, L[0][2])): cv2.imwrite(str(d / f"{k}.png"), np.round(a * 255).astype(np.uint8)[..., ::-1])
    s = dict(mean=[round(float(x), 4) for x in albedo.reshape(-1, 3).mean(0)], tint=[round(float(x), 4) for x in tint], rough=round(r0, 4), relief=round(relief, 5), own=own, rdo=rdo, q=list(q)); _encode(name, L, s, not os.environ.get("DRAFT") if encode is None else encode)


def _encode(name, L, s, do=True, only=None):
    p = OUT / name / "stats.json"; p.write_text(json.dumps(s)); f = ROOT / "assets/tex" / name / "albedo.ktx2"
    if do: s["bytes"] = encode_set(name, L, q=s["q"], rdo=s["rdo"], comp=1, only=only)
    if do and f.exists(): s["mean"] = [round(float(x), 4) for x in srgb2lin(decode(f) / 255.).reshape(-1, 3).mean(0)]       # colour factors and `avg` follow what really ships
    p.write_text(json.dumps(s)); print(name, s, flush=True)


def encode_draft(name, only=None):
    """approved PNG draft -> KTX2 (all maps, or only some of them), without computing the set again"""
    d = OUT / name; s = json.loads((d / "stats.json").read_text()); a, n, m = (cv2.imread(str(d / f"{k}.png"))[..., ::-1].astype(f32) / 255 for k in ("albedo", "normal", "arh")); s.pop("bytes", None)
    _encode(name, mips(srgb2lin(a), n * 2 - 1, m[..., 0], np.clip(m[..., 1] * 2 * s["rough"], 0, 1), m[..., 2], s["rough"], soft=s.get("resoft", 0)), s, only=only)
