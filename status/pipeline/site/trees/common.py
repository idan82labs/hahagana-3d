"""Shared paths, colour helpers and the small C library of the tree pipeline (trees.c is compiled into the cache on first use)."""
import ctypes, hashlib, os, subprocess, sys
from pathlib import Path
import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]                                  # status/
SCRATCH = Path(os.environ.get("SCRATCH", "/tmp/claude-0/s/725425805060/scratchpad"))
CACHE = Path(os.environ.get("TREES_CACHE", SCRATCH / "trees" / "cache"))
SRC, CELL, ATL, FAR, GLB = (CACHE / d for d in ("src", "cell", "atlas", "far", "glb"))
for d in (SRC, CELL, ATL, FAR, GLB): d.mkdir(parents=True, exist_ok=True)
sys.path.insert(0, str(ROOT / "pipeline/textures"))
UP = np.array([0., 0., 1.])
# colour of the leaf materials (linear): brings the bright cards down to what real leaves reflect (luminance .08 - .16); used by materials, previews and distance pictures
LEAF = {"leaf_ficus": (.92, .88, 1), "leaf_olive": (.69, .69, .72), "leaf_eucalyptus": (.76, .78, .96), "leaf_pine": (.63, .63, .76), "leaf_jacaranda": (.66, .56, 1), "leaf_street": (.68, .63, .88), "leaf_date": (.57, .59, .62), "leaf_syagrus": (.60, .55, .70), "leaf_washingtonia": (.45, .45, .66), "leaf_palm_dead": (.80, .80, .82)}
# roughness, light through the leaf, reflectance (F0 = .08 x): thick evergreen leaves let little light through; a crown hides most of the sky that its leaves would mirror
LEAFMAT = {"leaf_ficus": (.62, .30, .34), "leaf_olive": (.62, .22, .30), "leaf_carob": (.62, .27, .32), "leaf_eucalyptus": (.64, .34, .28), "leaf_cypress": (.66, .20, .20), "leaf_pine": (.66, .20, .20), "leaf_jacaranda": (.60, .72, .25), "leaf_street": (.62, .42, .28), "petal_blossom": (.60, .65, .18),
           "leaf_date": (.60, .28, .28), "leaf_syagrus": (.60, .36, .28), "leaf_washingtonia": (.60, .36, .28), "leaf_palm_dead": (.75, .20, .18), "tree_far": (.75, .40, .22)}


def srgb2lin(c):
    c = np.asarray(c, np.float32); return np.where(c <= .04045, c / 12.92, ((np.maximum(c, 0) + .055) / 1.055) ** 2.4)


def lin2srgb(c):
    c = np.asarray(c, np.float32); return np.where(c <= .0031308, c * 12.92, 1.055 * np.maximum(c, 1e-9) ** (1 / 2.4) - .055)


def hexlin(h): return srgb2lin(np.array([int(h[i:i + 2], 16) / 255 for i in (1, 3, 5)], np.float32)).astype(float)
def unit(v): v = np.asarray(v, float); return v / np.maximum(np.linalg.norm(v, axis=-1, keepdims=True), 1e-12)
def lerp(a, b, t): return a + (b - a) * t
def smoothstep(a, b, x): t = np.clip((x - a) / (b - a), 0, 1); return t * t * (3 - 2 * t)
def rng_of(*key): return np.random.default_rng(int.from_bytes(hashlib.sha256("|".join(map(str, key)).encode()).digest()[:8], "little"))


def ortho(d, up):
    """row-wise frames: side, along, normal (normal = up made perpendicular to d)"""
    y = unit(d); z = np.asarray(up, float) - y * np.sum(np.asarray(up, float) * y, -1, keepdims=True); bad = np.linalg.norm(z, axis=-1, keepdims=True) < 1e-5
    z = unit(np.where(bad, np.cross(y, np.broadcast_to((.31, .17, .93), y.shape)), z)); return np.cross(y, z), y, z


def turn(v, axis, a):
    """rotate rows v about unit rows axis by angle a (Rodrigues)"""
    a = np.asarray(a, float)[..., None]; k = unit(axis); return v * np.cos(a) + np.cross(k, v) * np.sin(a) + k * np.sum(k * v, -1, keepdims=True) * (1 - np.cos(a))


# ---------------------------------------------------------------- C library
_f, _i, _b = (np.ctypeslib.ndpointer(t, flags="C") for t in (np.float32, np.int32, np.uint8))


def _lib():
    src = HERE / "trees.c"; so = CACHE / f"trees_{hashlib.sha256(src.read_bytes()).hexdigest()[:12]}.so"
    if not so.exists(): t = so.with_suffix(f".{os.getpid()}.tmp"); subprocess.run(["gcc", "-O3", "-ffast-math", "-shared", "-fPIC", str(src), "-o", str(t), "-lm"], check=True); t.replace(so)
    L = ctypes.CDLL(str(so)); I, F = ctypes.c_int, ctypes.c_float
    L.zraster.argtypes = [I, I, I, _f, _i, _f, _b, I, I, _b, _f, _i, _f]; L.occlusion.argtypes = [I, _f, _f, I, _f, _i, I, _f, _f, I, F, F, _f]
    L.transmit.argtypes = [I, _f, I, I, I, _f, _f, F, I, _f, _f, F, _f]; return L


LIB = _lib()


def zraster(W, H, P, F, UV=None, alpha=None, flag=None):
    """triangles in pixel coordinates (x right, y down, z to the viewer) -> triangle id (-1 = nothing), barycentrics (b1, b2), z.  alpha = uint8 picture for the cut-out test at .5, flag = per triangle 1 when it uses it"""
    P = np.ascontiguousarray(P, np.float32); F = np.ascontiguousarray(F, np.int32); UV = np.zeros((len(P), 2), np.float32) if UV is None else np.ascontiguousarray(UV, np.float32); a = np.zeros((1, 1), np.uint8) if alpha is None else np.ascontiguousarray(alpha, np.uint8)
    fl = np.zeros(len(F), np.uint8) if flag is None else np.ascontiguousarray(flag, np.uint8); z = np.full((H, W), -1e30, np.float32); i = np.full((H, W), -1, np.int32); b = np.zeros((H, W, 2), np.float32)
    LIB.zraster(W, H, len(F), P, F, UV, a, a.shape[1], a.shape[0], fl, z, i, b); return i, b, z


def sphere_dirs(n, z0=-1.0):
    """n directions, even over the part of the sphere above height z0"""
    k = np.arange(n) + .5; z = 1 - k / n * (1 - z0); a = np.pi * (1 + 5 ** .5) * k; r = np.sqrt(np.maximum(0, 1 - z * z)); return np.stack([np.cos(a) * r, np.sin(a) * r, z], 1)


def occlusion(Q, N, P, F, n=96, res=384, bias=.002, lift=.001, z0=-1.0, w=None):
    """cosine weighted visibility 0..1 of points Q with normals N among the triangles"""
    D = sphere_dirs(n, z0).astype(np.float32); W = np.ones(n, np.float32) if w is None else np.asarray(w(D), np.float32); o = np.zeros(len(Q), np.float32); c = np.ascontiguousarray
    LIB.occlusion(len(Q), c(Q, np.float32), c(N, np.float32), len(F), c(P, np.float32), c(F, np.int32), n, c(D), c(W), res, bias, lift, o); return o


def transmit(Q, grid, lo, cell, n=48, step=.5, w=None, start=.0):
    """mean transmittance from points Q through a voxel field of extinction (1/m) over n directions with weights w(D)"""
    D = sphere_dirs(n).astype(np.float32); W = np.ones(n, np.float32) if w is None else np.asarray(w(D), np.float32); o = np.zeros(len(Q), np.float32); g = np.ascontiguousarray(grid, np.float32); c = np.ascontiguousarray
    LIB.transmit(len(Q), c(Q, np.float32), *g.shape, g, c(lo, np.float32), cell, n, D, W, step * cell, o); return o
