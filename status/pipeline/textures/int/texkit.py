"""Texture authoring kit: periodic noise, strands, height field -> normal / AO / roughness with filtered mips, KTX2 packing.

Image space while authoring: row 0 = top, normal +Y = up. `pack()` flips the rows, so in the KTX2 row 0 is v = 0 and +Y points to +v
(CONTRACT 3.5 / 4: walls use v = height, so textures stand upright and normal.y is the slope along +v).
Wood grain, brushing, slats, yarns run along +v in every shipped set (same rule as textures/ext).
All heights and pixel sizes are metres, all colours linear RGB, roughness is perceptual (alpha = r*r).
Roughness mips carry the slope variance lost by filtering the normal map (alpha'^2 = alpha^2 + var(sx) + var(sy)), so gloss does not sparkle or
sharpen with distance.
"""
import ctypes, hashlib, json, os, struct, subprocess, sys, time
from pathlib import Path
import numpy as np, cv2
from scipy import fft as sfft
from scipy.spatial import cKDTree
sys.path.insert(0, str(Path(__file__).resolve().parent))

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]                                                    # status/
SCRATCH = Path(os.environ.get("SCRATCH", "/tmp/claude-0/s/725425805060/scratchpad"))
TEXCACHE = Path(os.environ.get("TEXCACHE", SCRATCH / "texcache"))
WORK = SCRATCH / "textures_int" / "work"
N = 1024                                                                  # delivered size
SS = 1 if os.environ.get("DRAFT") else 2                                    # generators work at N*SS
W = N * SS
WORKERS = 1 if os.environ.get("DRAFT") else 2; cv2.setNumThreads(WORKERS)


def srgb2lin(x): x = np.asarray(x, np.float32); return np.where(x <= .04045, x / 12.92, ((x + .055) / 1.055) ** 2.4).astype(np.float32)
def lin2srgb(x): x = np.clip(np.asarray(x, np.float32), 0, 1); return np.where(x <= .0031308, x * 12.92, 1.055 * x ** (1 / 2.4) - .055).astype(np.float32)
def hexlin(h): return srgb2lin(np.array([int(h[i:i + 2], 16) / 255 for i in (1, 3, 5)], np.float32))
def linhex(c): return "#" + "".join(f"{int(round(float(x) * 255)):02x}" for x in lin2srgb(np.asarray(c, np.float32)))
def lum(a): return a[..., 0] * .2126 + a[..., 1] * .7152 + a[..., 2] * .0722
def rng(*k): return np.random.default_rng(int.from_bytes(hashlib.sha256(repr(k).encode()).digest()[:8], "little"))
def smooth(a, b, x): t = np.clip((x - a) / (b - a), 0, 1); return t * t * (3 - 2 * t)
def mix(a, b, t): return a + (b - a) * t
def norm01(x, lo=.5, hi=99.5): a, b = np.percentile(x[::4, ::4] if x.ndim == 2 and x.shape[0] > 512 else x, [lo, hi]); return np.clip((x - a) / (b - a + 1e-12), 0, 1).astype(np.float32)
def colour_ramp(t, stops):
    """stops = [(pos, '#hex' | linear rgb), ...]; interpolation in linear light"""
    p = np.array([s[0] for s in stops], np.float32); c = np.array([hexlin(s[1]) if isinstance(s[1], str) else s[1] for s in stops], np.float32)
    return np.stack([np.interp(t, p, c[:, i]).astype(np.float32) for i in range(3)], -1)


# ---------------------------------------------------------------- periodic noise
_K = {}
def _freq(n):
    if n not in _K: _K[n] = (sfft.rfftfreq(n, 1 / n).astype(np.float32)[None, :], sfft.fftfreq(n, 1 / n).astype(np.float32)[:, None])
    return _K[n]

def noise(seed, lo=1, hi=None, slope=1.5, stretch=(1, 1), ang=0.0, n=W):
    """Periodic Gaussian field, mean 0, std 1. Band lo..hi in cycles per tile (measured after `stretch`), amplitude ~ f^-slope.
    stretch=(20,1): features 20x longer along x. ang (degrees) rotates the stretch axes; exact periodicity is kept."""
    kx, ky = _freq(n); a = np.radians(ang); u = kx * np.cos(a) - ky * np.sin(a); v = kx * np.sin(a) + ky * np.cos(a)
    f = np.sqrt((u * stretch[0]) ** 2 + (v * stretch[1]) ** 2); hi = hi or n / 2
    amp = np.where(f > 0, np.maximum(f, 1e-3) ** -slope, 0) * smooth(lo * .6, lo, f) * (1 - smooth(hi, hi * 1.35, f)); amp[0, 0] = 0
    r = rng("noise", seed); w = sfft.rfft2(r.standard_normal((n, n), dtype=np.float32), workers=WORKERS); x = sfft.irfft2(w * amp, s=(n, n), workers=WORKERS).astype(np.float32)
    return x / (x.std() + 1e-12)

def ridged(seed, **k): x = noise(seed, **k); return 1 - np.minimum(np.abs(x), 2) / 2
def blur(x, s, sy=None):
    """periodic Gaussian blur, sigma in pixels"""
    sy = s if sy is None else sy; n = x.shape[0]; kx, ky = _freq(n); g = np.exp(-2 * (np.pi / n) ** 2 * ((kx * s) ** 2 + (ky * sy) ** 2)).astype(np.float32)
    if x.ndim == 3: return np.stack([blur(x[..., i], s, sy) for i in range(x.shape[2])], -1)
    return sfft.irfft2(sfft.rfft2(x, workers=WORKERS) * g, s=x.shape, workers=WORKERS).astype(np.float32)

def grid(n=W): y, x = np.mgrid[0:n, 0:n].astype(np.float32); return x, y
def sample(img, x, y, interp=cv2.INTER_LINEAR):
    """periodic lookup at pixel coordinates (x right, y down)"""
    h, w = img.shape[:2]; p = np.pad(img, [(2, 3), (2, 3)] + [(0, 0)] * (img.ndim - 2), mode="wrap").astype(np.float32); sh = np.asarray(x).shape
    X = np.mod(x, w).astype(np.float32) + 2; Y = np.mod(y, h).astype(np.float32) + 2
    if X.ndim == 1: X = X[None]; Y = Y[None]
    return cv2.remap(p, X, Y, interp).reshape(sh + img.shape[2:])
def warp(img, dx, dy, interp=cv2.INTER_LINEAR): x, y = grid(img.shape[0]); return sample(img, x + dx, y + dy, interp)
def resize(img, n): return cv2.resize(img, (n, n), interpolation=cv2.INTER_AREA if n < img.shape[0] else cv2.INTER_CUBIC) if img.shape[0] != n else img
def periodic_resize(img, n):
    """resize keeping the wrap-around seamless"""
    if img.shape[0] == n: return img
    if n < img.shape[0] and img.shape[0] % n == 0: return down(img, img.shape[0] // n)
    s = img.shape[0] / n
    if s > 1: img = blur(img.astype(np.float32), .42 * s)
    x, y = grid(n); return sample(img, (x + .5) * s - .5, (y + .5) * s - .5, cv2.INTER_CUBIC)

def bluenoise(m, seed, it=12):
    """m periodic, evenly spread points in [0,1)^2"""
    r = rng("pts", seed); p = r.random((m, 2)); d0 = 1 / np.sqrt(m)
    for _ in range(it):
        t = cKDTree(p, boxsize=1); d, i = t.query(p, 7, workers=WORKERS); v = p[:, None] - p[i[:, 1:]]; v -= np.round(v); w = np.maximum(0, 1.25 * d0 - d[:, 1:])[..., None] / (d[:, 1:, None] + 1e-9)
        p = np.mod(p + (v * w).sum(1) * .32, 1)
    return p

def voronoi(p, k=2, n=W, dx=None, dy=None, sx=1.0):
    """distances (tile units) and ids of the k nearest periodic points; dx, dy = domain warp in tile units; sx stretches the metric in x"""
    x, y = np.meshgrid((np.arange(n) + .5) / n, (np.arange(n) + .5) / n)
    if dx is not None: x = np.mod(x + dx, 1); y = np.mod(y + dy, 1)
    box = np.array([sx, 1.0]); q = np.stack([x.ravel() * sx, y.ravel()], 1); t = cKDTree(np.mod(p, 1) * box, boxsize=box)
    d, i = t.query(np.minimum(q, box * (1 - 1e-9)), k, workers=WORKERS); return d.reshape(n, n, k).astype(np.float32), i.reshape(n, n, k).astype(np.int32)


# ---------------------------------------------------------------- strands and occlusion (native)
_so = None
def _lib():
    global _so
    if _so is None: _so = ctypes.CDLL(str(TEXCACHE / "bin/strands.so"))
    return _so
_f = lambda a: a.ctypes.data_as(ctypes.POINTER(ctypes.c_float)); _i = lambda a: a.ctypes.data_as(ctypes.POINTER(ctypes.c_int32))

class Strands:
    """z-buffered yarn layer. Coordinates in pixels of the working canvas, heights in pixels too (multiply by px to get metres)."""
    def __init__(s, n=W, base=-1e6):
        s.n = n; s.H = np.full((n, n), base, np.float32); s.ID = np.full((n, n), -1, np.int32); s.S = np.zeros((n, n), np.float32); s.V = np.zeros((n, n), np.float32); s.A = np.zeros((n, n), np.float32)
    def draw(s, paths, r, ids=None, flat=1.0, pw=.5):
        """paths: (m, k, 3) array of m polylines (x, y, z) or list of (k, 3); r: scalar, (m,) or (m, k)"""
        P = [np.asarray(p, np.float32) for p in paths]; seg = []; ident = []
        for j, p in enumerate(P):
            rr = np.broadcast_to(np.asarray(r if np.isscalar(r) or getattr(r, "ndim", 1) == 0 else r[j], np.float32), (len(p),)); d = np.hypot(*(p[1:, :2] - p[:-1, :2]).T); a = np.concatenate([[0], np.cumsum(d)])
            seg.append(np.column_stack([p[:-1], rr[:-1], p[1:], rr[1:], a[:-1], a[1:]])); ident.append(np.full(len(p) - 1, j if ids is None else ids[j]))
        q = np.ascontiguousarray(np.concatenate(seg), np.float32); i = np.ascontiguousarray(np.concatenate(ident), np.int32)
        _lib().strands(ctypes.c_int(s.n), ctypes.c_int(len(q)), _f(q), _i(i), ctypes.c_float(flat), ctypes.c_float(pw), _f(s.H), _i(s.ID), _f(s.S), _f(s.V), _f(s.A)); return s

def ao(H, px, radius, dirs=12, steps=14, strength=1.0):
    """ambient occlusion of the periodic height field H (m); px = pixel size (m), radius (m)"""
    H = np.ascontiguousarray(H, np.float32); o = np.zeros_like(H); h, w = H.shape
    _lib().ao(ctypes.c_int(w), ctypes.c_int(h), _f(H), ctypes.c_float(px), ctypes.c_int(dirs), ctypes.c_int(steps), ctypes.c_float(max(2., min(radius / px, min(w, h) / 2 - 2))), _f(o))
    return np.clip(1 - (1 - o) * strength, 0, 1)

def slopes(H, px): return (np.roll(H, -1, 1) - np.roll(H, 1, 1)) / (2 * px), (np.roll(H, 1, 0) - np.roll(H, -1, 0)) / (2 * px)   # dH/dx, dH/dy_up
def slopes_from_normal(nm): z = np.maximum(nm[..., 2], .05); return -nm[..., 0] / z, -nm[..., 1] / z
def down(a, k=2):
    if k == 1: return a
    h, w = a.shape[:2]; return a.reshape(h // k, k, w // k, k, *a.shape[2:]).mean((1, 3)).astype(np.float32)


# ---------------------------------------------------------------- scans
def flatten(alb, sigma, keep=.0):
    """remove large scale shading / exposure drift of a scan (log domain high-pass), keeps `keep` of it"""
    l = np.log(np.maximum(alb, 1e-4)); b = blur(l, sigma); return np.exp(l - (b - b.mean((0, 1), keepdims=True)) * (1 - keep)).astype(np.float32)
def recolour(alb, target, sat=1.0, contrast=1.0):
    """map the mean colour to `target` (linear rgb or hex), contrast in log space, saturation of the variation"""
    t = hexlin(target) if isinstance(target, str) else np.asarray(target, np.float32); l = np.log(np.maximum(alb, 1e-4)); m = l.mean((0, 1)); d = (l - m) * contrast; g = d @ np.array([.3, .55, .15], np.float32)
    d = g[..., None] + (d - g[..., None]) * sat; o = np.exp(d); return (o / o.mean((0, 1)) * t).astype(np.float32)


# ---------------------------------------------------------------- output
def _raw(path, levels):
    with open(path, "wb") as f:
        f.write(b"TXR1" + struct.pack("<I", len(levels)))
        for a in levels:
            h, w = a.shape[:2]; f.write(struct.pack("<II", w, h)); b = np.full((h, w, 4), 255, np.uint8); b[..., :a.shape[2]] = a; f.write(b.tobytes())
def read_raw(path):
    d = open(path, "rb").read(); L = struct.unpack("<I", d[4:8])[0]; o = 8; r = []
    for _ in range(L): w, h = struct.unpack("<II", d[o:o + 8]); o += 8; r.append(np.frombuffer(d, np.uint8, w * h * 4, o).reshape(h, w, 4)); o += w * h * 4
    return r
def q8(x): return np.clip(np.rint(x * 255), 0, 255).astype(np.uint8)

def pack(name, albedo, rough, H=None, px=None, slope=None, occ=None, height=None, relief=None, tile=1.0, rough_nom=None, alpha=None, var_scale=1.0,
         q_alb=255, q_arh=255, rdo=1.0, alb_uastc=False, arh_uastc=False, out=None, encode=True, lod_rough=True, note="", src="own", turn=False, neutral=False, hq=False, soft=0., mono=False, flat=False, extra=None):
    """Write status/assets/tex/<name>/{albedo,normal,arh}.ktx2 + PNG previews + metrics.
    albedo HxWx3 linear, rough HxW absolute perceptual, H height in metres (or slope=(sx, sy) already), occ HxW, height HxW 0..1 (default: normalised H). turn=True: authored with the grain along x, stored with the grain along v.
    soft (px) = low-pass of the normal map for yarn and pile: pixel noise costs a lot of data and is only visible below 0.3 m; its variance goes into the roughness.
    mono = store grey values only and hand the mean colour to `color` (ETC1S base colours have 5 bits per channel: near-neutral stone, tiles and wood would break up into pink and green patches).
    flat = the set has no usable relief: AO and height follow the gloss map, which then survives ETC1S without block halos (three unrelated channels do not)."""
    UA = ["--uastc", "--plain", "--rdo", str(max(rdo, 2.) if soft else rdo)] + (["--skip", "60"] if soft else []) + (["--level", "2", "--dict", "4096"] if hq else ["--level", "1", "--dict", "1024"])                                    # hq: calmer normals for mirror-like floors, 5x slower
    t0 = time.time(); n0 = albedo.shape[0]; px = px or tile / n0
    sx, sy = (np.clip(q, -3, 3) for q in (slope if slope is not None else slopes(H, px)))
    if turn: T = lambda a: None if a is None else np.swapaxes(a, 0, 1); sx, sy = -T(sy), -T(sx); albedo, rough, occ, height, H, alpha = map(T, (albedo, rough, occ, height, H, alpha))
    if height is None: height = norm01(H, .1, 99.9) if H is not None else np.full((n0, n0), .5, np.float32)
    if relief is None: relief = float(np.percentile(H, 99.9) - np.percentile(H, .1)) if H is not None else 0.0
    occ = np.ones((n0, n0), np.float32) if occ is None else occ
    albedo = np.clip(albedo, .03, 1. if neutral else .88).astype(np.float32);    # neutral sets only modulate `color`, the product stays below .88
    target = None
    if mono: Y = lum(albedo); m = albedo.mean((0, 1)); Y = Y / Y.mean(); g = max(min(1., .98 / float(np.percentile(Y, 99.95))), float(m.max()) / .995); albedo = np.minimum(Y * g, 1)[..., None] * np.ones(3, np.float32); target = [round(float(v), 4) for v in m]
    a2 = np.clip(rough, .02, 1).astype(np.float32) ** 4
    k = n0 // N; M = [albedo, sx.astype(np.float32), sy.astype(np.float32), (sx * sx + sy * sy).astype(np.float32), a2, occ.astype(np.float32), height.astype(np.float32)] + ([alpha.astype(np.float32)] if alpha is not None else [])
    M = [down(m, k) for m in M]; L = [M]
    if soft: M[1], M[2] = blur(M[1], soft), blur(M[2], soft)
    while M[0].shape[0] > 1: M = [down(m, 2) for m in M]; L.append(M)
    rs = []
    for m in L: v = np.maximum(m[3] - m[1] ** 2 - m[2] ** 2, 0) * var_scale if lod_rough else 0; rs.append(np.clip(m[4] + np.minimum(v, .5), 0, 1) ** .25)
    nom = rough_nom or float(rs[0].mean()); A, Nn, R = [], [], []
    for m, r in zip(L, rs):
        a = q8(lin2srgb(m[0])); a = np.dstack([a, q8(m[7])]) if alpha is not None else a; A.append(a[::-1])
        z = 1 / np.sqrt(1 + m[1] ** 2 + m[2] ** 2); Nn.append(q8(np.dstack([-m[1] * z, -m[2] * z, z]) * .5 + .5)[::-1]); g = np.clip(.5 * r / nom, 0, 1); d = g - .5
        R.append(q8(np.dstack([np.clip(.96 + .5 * d, 0, 1), g, np.clip(.5 + d, 0, 1)] if flat else [m[5], g, m[6]]))[::-1])
    WORK.mkdir(parents=True, exist_ok=True); d = Path(out) if out else Path(os.environ.get("TEXOUT") or ROOT / "assets/tex") / name; d.mkdir(parents=True, exist_ok=True); size = {}
    for nm, lv in (("albedo", A), ("normal", Nn), ("arh", R)): cv2.imwrite(str(WORK / f"{name}_{nm}.png"), np.ascontiguousarray(lv[0][::-1])[..., [2, 1, 0] + ([3] if lv[0].shape[2] == 4 else [])])
    if "t.z < .25" in (ROOT / "src/render/glsl/uber_surface.glsl.js").read_text():
        for l in Nn: l[..., 2] = 0                                                                                                                 # x and y only, the shader works out z: a tenth less data and a little more precise
    if encode:
        # --plain clears the bits in which a block says how it looks best in ETC, the format colours take on phones without ASTC for sRGB arrays: fine for normals, which nobody turns into ETC; colours came out coarse and partly black
        for nm, lv, opt in (("albedo", A, ["--srgb"] + ([u for u in UA if u != "--plain"] if alb_uastc else ["--q", str(q_alb)]) + (["--alpha"] if alpha is not None else [])),
                            ("normal", Nn, UA), ("arh", R, UA if arh_uastc else ["--q", str(q_arh)])):
            p = WORK / f"{name}_{nm}.raw"; _raw(p, lv); r = subprocess.run([str(TEXCACHE / "bin/ktxenc"), "enc", str(p), str(d / f".{nm}.tmp"), *opt, "--clevel", os.environ.get("CLEVEL", "2"), "--threads", "2"], capture_output=True, text=True)
            if r.returncode: raise RuntimeError(f"{name}/{nm}: {r.stderr}")
            size[nm] = int(r.stdout.strip()); p.unlink()
        for nm in size: os.replace(d / f".{nm}.tmp", d / f"{nm}.ktx2")                                                                             # a set changes in one go, readers never see half a file
    mean = L[-1][0][0, 0]; meta = dict(set=name, tile=tile, mean=[round(float(x), 4) for x in mean], rough=round(nom, 4), relief=round(relief, 5), src=src, bytes=size, note=note, neutral=neutral, target=target, height=not flat, **(extra or {}))
    if out is None:
        f = HERE / "sets.json"; import fcntl
        with open(TEXCACHE / "sets.lock", "w") as lk:
            fcntl.flock(lk, fcntl.LOCK_EX); j = json.loads(f.read_text()) if f.exists() else {}; j[name] = meta; f.write_text("{\n" + ",\n".join(f"{json.dumps(q)}: {json.dumps(j[q])}" for q in sorted(j)) + "\n}\n")
    lp = np.percentile(lum(L[0][0]), [1, 50, 99]).round(3); print(f"{name}: mean {np.round(mean, 3)} lum1/50/99 {lp} rough {nom:.3f} [{rs[0].min():.2f}..{rs[0].max():.2f}; far {float(rs[-1][0, 0]):.2f}] relief {relief * 1000:.2f} mm, AO min {float(L[0][5].min()):.2f}, {sum(size.values()) / 1024:.0f} kB {size} {time.time() - t0:.0f}s", flush=True)
    return meta
