"""Texture set -> assets/tex/<set>/{albedo,normal,arh}.ktx2 with Basis Universal (CLI from build_basisu.sh).

    from encode import mips, encode_set
    L = mips(albedo, normal, ao, rough, height, r0)         # numpy float32, square power of two >= 1024, tileable
    encode_set("asphalt", L)

Conventions (CONTRACT.md 3.5)
- arrays are pictures: row 0 = top. They are stored bottom-up, so file row 0 is v = 0. KTX2 is uploaded without a flip, therefore with the
  metric UVs (u right, v up) the picture stands upright and normal +Y (OpenGL) = direction of increasing v. No sign tricks in shaders.
- albedo: LINEAR reflectance in, sRGB ETC1S out. `color` in materials.json multiplies it (in linear space).
- arh: R ambient occlusion, G roughness relative to the material (0.5 = `rough`), B height 0..1.
- own mip chain (periodic Kaiser): albedo averaged in linear light, normals renormalised, and the normal variance lost in each reduction is moved
  into the roughness of that level (alpha'^2 = alpha^2 + 2 / kappa), so distant asphalt, gravel or corrugated sheet neither sparkles nor turns glossy.
"""
import glob, os, struct, subprocess, sys, tempfile
from pathlib import Path
import cv2, numpy as np

ROOT = Path(__file__).resolve().parents[2]
SCRATCH = os.environ.get("SCRATCH", "/tmp/claude-0/s/725425805060/scratchpad")
CACHE = Path(os.environ.get("TEXCACHE", SCRATCH + "/texcache")); BASISU = CACHE / "bin/basisu"; SIZE = 1024


def lin2srgb(x):
    x = np.clip(np.asarray(x, np.float32), 0, 1); return np.where(x <= .0031308, x * 12.92, 1.055 * np.maximum(x, 1e-9) ** (1 / 2.4) - .055).astype(np.float32)


def srgb2lin(x):
    x = np.asarray(x, np.float32); return np.where(x <= .04045, x / 12.92, ((x + .055) / 1.055) ** 2.4).astype(np.float32)


def _kaiser(width=2.0, a=4.0):
    x = (np.arange(-4, 4) + .5) / 2                     # 8 taps, distances in destination pixels
    w = np.where(np.abs(x) < width, np.sinc(x) * np.i0(a * np.sqrt(np.maximum(0, 1 - (x / width) ** 2))) / np.i0(a), 0); return (w / w.sum()).astype(np.float32)


_K = _kaiser()


def half(a):
    """2:1 reduction with wrap-around borders"""
    for ax in (0, 1):
        n = a.shape[ax]; i = np.arange(0, n, 2); a = sum(w * np.take(a, (i + k - 3) % n, axis=ax) for k, w in enumerate(_K))
    return a


def mips(albedo, normal, ao, rough, height, r0, spec_aa=1.0, soft=0.0):
    """rough = absolute perceptual roughness, r0 = the material's `rough`; soft = low-pass of the 1024 normal map in pixels (smaller files, less shimmer)"""
    f = lambda a: np.asarray(a, np.float32) if np.ndim(a) == 3 else np.asarray(a, np.float32)[..., None]
    A, N, a2, O, H = f(albedo), f(normal), np.clip(f(rough), .03, 1) ** 4, f(ao), f(height); N = N / np.maximum(np.linalg.norm(N, axis=2, keepdims=True), 1e-6); out = []; k = 0
    while True:
        if A.shape[0] == SIZE and soft > 0: p = 8; N = cv2.GaussianBlur(np.pad(N, ((p, p), (p, p), (0, 0)), mode="wrap"), (0, 0), soft)[p:-p, p:-p]
        if A.shape[0] <= SIZE:
            L = np.linalg.norm(N, axis=2, keepdims=True); r = np.clip(a2 + spec_aa * 2 * np.clip(1 - L, 0, .6), 0, 1) ** .25 * .5 / r0
            out.append((np.clip(A, 0, 1), N / np.maximum(L, 1e-6), np.clip(np.concatenate([O, r, H], 2), 0, 1)))
        if A.shape[0] == 1: return out
        A, N, a2, O, H = half(A), half(N), np.clip(half(a2), 1e-6, 1), half(O), half(H)


def _dds(path, levels):
    h, w = levels[0].shape[:2]; pf = struct.pack("<8I", 32, 0x41, 0, 32, 0xFF, 0xFF00, 0xFF0000, 0xFF000000)
    with open(path, "wb") as f:
        f.write(b"DDS " + struct.pack("<7I", 124, 0x2100F, h, w, w * 4, 0, len(levels)) + b"\0" * 44 + pf + struct.pack("<5I", 0x401008, 0, 0, 0, 0))
        for l in levels: f.write(np.dstack([np.round(l * 255).astype(np.uint8), np.full(l.shape[:2], 255, np.uint8)]).tobytes())


def _run(src, dst, *opt):
    p = subprocess.run([str(BASISU), "-ktx2", "-no_alpha", "-max_threads", os.environ.get("JOBS", "2"), *map(str, opt), "-file", str(src), "-output_file", str(dst)], capture_output=True, text=True)
    if p.returncode or not Path(dst).exists(): sys.exit(p.stdout[-3000:] + p.stderr[-3000:])


def encode_set(name, L, q=(230, 170), rdo=2.5, out=None, comp=2, level=1, only=None):
    """q = ETC1S quality of (albedo, arh); rdo = UASTC lambda of the normal map (level 1 is as good as 2 once RDO is on, in 40 % of the time). only = e.g. ("normal",). Returns bytes per file."""
    if not BASISU.exists(): sys.exit("run pipeline/textures/build_basisu.sh first")
    d = Path(out or ROOT / "assets/tex") / name; d.mkdir(parents=True, exist_ok=True); t = CACHE / "dds" / name; t.mkdir(parents=True, exist_ok=True)
    for i, (k, f, o) in enumerate((("albedo", lin2srgb, ("-etc1s", "-q", q[0], "-comp_level", comp)), ("normal", lambda x: x * .5 + .5, ("-uastc", "-linear", "-uastc_level", level, "-uastc_rdo_l", rdo, "-uastc_rdo_d", 4096, "-ktx2_zstandard_level", 20)), ("arh", lambda x: x, ("-etc1s", "-linear", "-q", q[1], "-comp_level", comp)))):
        if only and k not in only: continue
        _dds(t / f"{k}.dds", [f(m[i])[::-1] for m in L]); _run(t / f"{k}.dds", d / f"{k}.ktx2", *o); (t / f"{k}.dds").unlink()
    s = {k: (d / f"{k}.ktx2").stat().st_size for k in ("albedo", "normal", "arh") if (d / f"{k}.ktx2").exists()}; print(f"{name}: " + ", ".join(f"{k} {v / 1024:.0f}" for k, v in s.items()) + f" = {sum(s.values()) / 1024:.0f} kB", flush=True); return s


def decode(path, level=0):
    """KTX2 -> uint8 picture (row 0 = top again), for checks"""
    with tempfile.TemporaryDirectory(dir=str(CACHE)) as t:
        fast = CACHE / "bin/ktxenc"                                        # RGBA transcoder of the interior pipeline, if it is built
        if fast.exists():
            subprocess.run([str(fast), "dec", str(Path(path).resolve()), t + "/o"], check=True, capture_output=True); d = open(t + "/o", "rb").read(); o = 8
            for l in range(struct.unpack("<I", d[4:8])[0]):
                w, h = struct.unpack("<II", d[o:o + 8]); o += 8
                if l == level: return np.frombuffer(d, np.uint8, w * h * 4, o).reshape(h, w, 4)[::-1, :, :3]
                o += w * h * 4
        subprocess.run([str(BASISU), "-unpack", "-no_ktx", "-file", str(Path(path).resolve())], capture_output=True, text=True, cwd=t)
        c = sorted(glob.glob(f"{t}/*unpacked_rgb_BC7*level_{level}_*.png")) or sorted(glob.glob(f"{t}/*.png"))
        if not c: raise RuntimeError(f"cannot unpack {path}")
        return cv2.imread(c[0])[::-1, :, 2::-1]
