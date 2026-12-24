"""Packs cards into an atlas and encodes it (KTX2 with own mip levels that keep the gaps between the leaves).
atlas_trees = twigs + foliage clumps (near), atlas_trees_far = distance pictures.
usage: python3 atlas.py layout|compose|encode [near|far] …      uv: v points up in the picture; pictures are stored bottom-up."""
import json, os, shutil, struct, subprocess, sys
import cv2
import numpy as np
from common import *
from twigkit import bleed

SETS = {"near": dict(name="atlas_trees", size=(4096, 2048), pad=5, dirs=(CELL,), sub=(0, 1, 1), ao=.5, scale=.86), "far": dict(name="atlas_trees_far", size=(2048, 2048), pad=4, dirs=(FAR,), sub=(0, 1, 1), ao=1, scale=1)}


def files(kind): return {f.stem: f for d in SETS[kind]["dirs"] for f in sorted(d.glob("*.npz"))}


def pack(sizes, W, H):
    """MaxRects, best short side fit; {name: (w, h)} -> {name: (x, y)}"""
    free, pos = [(0, 0, W, H)], {}
    for n, (w, h) in sorted(sizes.items(), key=lambda q: (-max(q[1]), -min(q[1]), q[0])):
        best = min(((min(fw - w, fh - h), max(fw - w, fh - h), y, x) for x, y, fw, fh in free if fw >= w and fh >= h), default=None)
        if best is None: raise SystemExit(f"atlas full at {n} {w}x{h}: {sum(a * b for a, b in sizes.values()) / W / H:.2f} of the area wanted")
        y, x = best[2:]; pos[n] = (x, y); new = []
        for fx, fy, fw, fh in free:
            if x >= fx + fw or x + w <= fx or y >= fy + fh or y + h <= fy: new.append((fx, fy, fw, fh)); continue
            if x > fx: new.append((fx, fy, x - fx, fh))
            if x + w < fx + fw: new.append((x + w, fy, fx + fw - x - w, fh))
            if y > fy: new.append((fx, fy, fw, y - fy))
            if y + h < fy + fh: new.append((fx, y + h, fw, fy + fh - y - h))
        free = []
        for r in sorted(set(new), key=lambda r: -r[2] * r[3]):
            if not any(r[0] >= q[0] and r[1] >= q[1] and r[0] + r[2] <= q[0] + q[2] and r[1] + r[3] <= q[1] + q[3] for q in free): free.append(r)
    return pos


def layout(kind="near"):
    S = SETS[kind]; P = S["pad"]; W, H = S["size"]; sz, win = {}, {}
    for n, f in files(kind).items(): z = np.load(f); h, w = (max(4, round(q * S["scale"])) for q in z["a"].shape); sz[n] = (w, h); win[n] = [float(v) for v in z["win"]]
    box = {n: ((w + 2 * P + 3) // 4 * 4, (h + 2 * P + 3) // 4 * 4) for n, (w, h) in sz.items()}; pos = pack(box, W, H); print(f"{S['name']}: {len(sz)} cells, {sum(a * b for a, b in box.values()) / W / H:.3f} of the atlas")
    L = dict(size=[W, H], cells={n: dict(rect=[x + P, y + P, *sz[n]], win=win[n]) for n, (x, y) in pos.items()}); (ATL / f"{S['name']}.json").write_text(json.dumps(L)); return L


def lay(kind="near"): return json.loads((ATL / f"{SETS[kind]['name']}.json").read_text())


def small(z, w, h):
    """card picture at atlas size: colour, normal and surface weighted by the cover"""
    z = {k: z[k] for k in ("rgb", "a", "n", "ao", "r", "t")}
    if z["a"].shape == (h, w): return z
    a = z["a"].astype(np.float32) / 255; g = np.maximum(a, .004)[..., None]; f = lambda q: cv2.resize(q, (w, h), interpolation=cv2.INTER_AREA).reshape(h, w, -1); W = f(g); q8 = lambda v: (np.clip(v, 0, 1) * 255 + .5).astype(np.uint8); n = f((z["n"].astype(np.float32) / 127.5 - 1) * g) / W; n = n / np.maximum(np.linalg.norm(n, axis=2, keepdims=True), 1e-6)
    m = f(np.dstack([z[k] for k in ("ao", "r", "t")]).astype(np.float32) / 255 * g) / W; return dict(rgb=q8(lin2srgb(f(srgb2lin(z["rgb"] / 255.).astype(np.float32) * g) / W)), a=q8(np.clip((f(a[..., None])[..., 0] - .5) * 1.3 + .5, 0, 1)), n=q8(n * .5 + .5), ao=q8(m[..., 0]), r=q8(m[..., 1]), t=q8(m[..., 2]))


def compose(kind="near"):
    S = SETS[kind]; L = lay(kind); P = S["pad"]; W, H = S["size"]; F = files(kind); A = np.zeros((H, W, 4), np.uint8); N = np.zeros((H, W, 3), np.uint8); M = np.zeros((H, W, 3), np.uint8); A[..., :3] = (70, 84, 46); N[:] = (128, 128, 255); M[:] = (255, 128, 0)
    for n, l in L["cells"].items():
        z = small(np.load(F[n]), *l["rect"][2:]); x, y, w, h = l["rect"]; s = np.s_[y - P:y + h + P, x - P:x + w + P]; e = lambda q: np.pad(q, ((P, P), (P, P)) + ((0, 0),) * (q.ndim - 2), mode="edge")
        A[s] = np.dstack([e(z["rgb"]), np.pad(z["a"], P)]); N[s] = e(z["n"]); M[s] = e(np.dstack([255 - (255 - z["ao"].astype(float)) * S["ao"], z["r"], z["t"]]).astype(np.uint8))
    np.savez(ATL / f"{S['name']}.npz", albedo=A, normal=N, arh=M)


def blue(n=64, sigma=1.9):
    """n x n thresholds in (0, 1) without clumps (void and cluster), tileable"""
    g = np.minimum(np.arange(n), n - np.arange(n)); G = np.exp(-(g[:, None] ** 2 + g[None] ** 2) / (2 * sigma ** 2)); k = n * n // 10; m, E, o = np.zeros((n, n), bool), np.zeros((n, n)), np.zeros((n, n), int); R = lambda i: np.roll(G, divmod(int(i), n), (0, 1))
    for i in rng_of("blue", n).choice(n * n, k, replace=False): m.flat[i] = True; E += R(i)
    while True:
        a = np.argmax(np.where(m, E, -1)); m.flat[a] = False; E -= R(a); b = np.argmin(np.where(m, 1e9, E)); m.flat[b] = True; E += R(b)
        if a == b: break
    M, F = m.copy(), E.copy()
    for q in range(k - 1, -1, -1): a = np.argmax(np.where(M, F, -1)); M.flat[a] = False; F -= R(a); o.flat[a] = q
    for q in range(k, n * n): b = np.argmin(np.where(m, 1e9, E)); m.flat[b] = True; E += R(b); o.flat[b] = q
    return (o + .5) / (n * n)


def shown(l):
    """share of a level that the viewer lets stand at one texel per pixel: cut at .5, sharpened by the slope of the alpha, dithered (mean of four shifts)"""
    s = 0
    for x, y in ((.25, .25), (.75, .25), (.25, .75), (.6, .6)):
        a = l * (1 - x) + np.roll(l, -1, 1) * x; a = a * (1 - y) + np.roll(a, -1, 0) * y; s = s + np.clip((a - .5) / np.maximum(np.abs(np.roll(a, -1, 1) - a) + np.abs(np.roll(a, -1, 0) - a), 1e-4) + .5, 0, 1)
    return s / 4


def leaves(cov, k, cells, T):
    """alpha of a small level.  A plain mean would close every gap of a twig (the viewer cuts at .5) and turn it into one big leaf, so the cover is kept as a fine grain: texels are open or closed in the right proportion, `cells` get the gain that shows their true cover"""
    h, w = cov.shape; e = int(np.log2(k)); t = np.roll(np.tile(T, (h // len(T) + 1, w // len(T) + 1))[:h, :w], (17 * e, 29 * e), (0, 1)); q = np.clip((cov + .6 * (cov - cv2.blur(cov, (3, 3))) - .5) * {1: 1.6, 2: 1.25}.get(e, 1.) + .5, 0, 1); G = np.ones_like(cov); c = [m for m in cells if cov[m].size and cov[m].mean() > .002]
    for _ in range(4):
        s = shown((q * G > t).astype(np.float32))
        for m in c: G[m] = np.clip(G[m] * (cov[m].mean() / max(float(s[m].mean()), 1e-4)) ** .9, .5, 3.)
    return (q * G > t).astype(np.float32)


def chain(kind, m, first=0):
    """mip levels: colour weighted by alpha, alpha as grain with the true cover, roughness raised by lost normal detail"""
    S = SETS[kind]; z = np.load(ATL / f"{S['name']}.npz"); L = lay(kind)["cells"]; a = z["albedo"][..., 3].astype(np.float32) / 255; nor = lambda: z["normal"].astype(np.float32) / 127.5 - 1; half = lambda x: (x[::2, ::2] + x[1::2, ::2] + x[::2, 1::2] + x[1::2, 1::2]) / 4
    X = [srgb2lin(z["albedo"][..., :3].astype(np.float32) / 255).astype(np.float32)] if m == "albedo" else [nor()] if m == "normal" else [z["arh"].astype(np.float32) / 255, nor()]; k, o = 1, []; near = kind == "near"; cov = (a > .5).astype(np.float32) if near else a.copy(); T = blue() if m == "albedo" else None
    while True:
        if k >= 1 << first:
            if m == "albedo":
                b = a
                if k > 1 or not near:
                    c = [np.s_[y // k:max(y // k + 1, -(-(y + h) // k)), x // k:max(x // k + 1, -(-(x + w) // k))] for x, y, w, h in (l["rect"] for l in L.values())]; b = leaves(cov, k, c, T); s = shown(b); print(f"level {k}: cover {cov.mean():.3f}, shown {s.mean():.3f}, single cards {np.round(np.percentile([s[q].mean() / max(cov[q].mean(), 1e-3) for q in c], [5, 50, 95]), 2)}", flush=True)
                o.append(np.dstack([lin2srgb(np.clip(X[0], 0, 1)), np.clip(b, 0, 1)]))
            elif m == "normal": o.append(X[0] / np.maximum(np.linalg.norm(X[0], axis=2, keepdims=True), 1e-6) * .5 + .5)
            else: Q = X[0]; o.append(np.clip(np.dstack([Q[..., 0], np.sqrt(np.clip(Q[..., 1] ** 2 + .35 * (1 - np.minimum(1, np.linalg.norm(X[1], axis=2))), 0, 1)), Q[..., 2]]), 0, 1))
        if min(a.shape) <= 4:
            if m == "albedo": proof(kind, o, L)
            return o
        w = np.maximum(a, .02)[..., None]; W = half(w); X = [half(x * w) / W for x in X]; a, cov = half(a), half(cov); k *= 2


def proof(kind, o, L):
    """picture for the eye: a few cards on three levels, exact cover above, what the viewer shows below"""
    R = []; near = kind == "near"; pick = [n for n in (("carob0", "ficus1", "olive0", "pine0", "eucb0", "cypress0") if near else sorted(L)[::max(1, len(L) // 6)][:6]) if n in L]; a0 = o[0][..., 3]; a0 = (a0 > .5).astype(np.float32) if near else np.load(ATL / f"{SETS[kind]['name']}.npz")["albedo"][..., 3].astype(np.float32) / 255
    for n in pick:
        x, y, w, h = L[n]["rect"]; r = []
        for e in (2, 3, 4) if near else (0, 1, 2): k = 1 << e; s = np.s_[y // k:(y + h) // k + 1, x // k:(x + w) // k + 1]; t = cv2.resize(a0, a0.shape[::-1] if k == 1 else (a0.shape[1] // k, a0.shape[0] // k), interpolation=cv2.INTER_AREA)[s]; r.append(np.concatenate([cv2.resize(q.astype(np.float32), (200, 260), interpolation=cv2.INTER_NEAREST) for q in (t, shown(o[e][..., 3])[s])]))
        R.append(np.concatenate(r, 1))
    cv2.imwrite(str(ATL / f"proof_{kind}.png"), 255 - 235 * np.concatenate([np.concatenate(R[i:i + 3], 1) for i in range(0, len(R) - len(R) % 3, 3)]))


def _dds(path, levels):
    h, w = levels[0].shape[:2]; pf = struct.pack("<8I", 32, 0x41, 0, 32, 0xFF, 0xFF00, 0xFF0000, 0xFF000000)
    with open(path, "wb") as f:
        f.write(b"DDS " + struct.pack("<7I", 124, 0x2100F, h, w, w * 4, 0, len(levels)) + b"\0" * 44 + pf + struct.pack("<5I", 0x401008, 0, 0, 0, 0))
        for l in levels: l = l if l.shape[2] == 4 else np.dstack([l, np.ones(l.shape[:2])]); f.write((np.clip(l, 0, 1) * 255 + .5).astype(np.uint8).tobytes())


OPT = {"albedo": ("-etc1s", "-force_alpha", "-q", 235, "-comp_level", 1), "normal": ("-uastc", "-linear", "-no_alpha", "-uastc_level", 1, "-uastc_rdo_l", 2.0, "-uastc_rdo_d", 2048, "-ktx2_zstandard_level", 18), "arh": ("-etc1s", "-linear", "-no_alpha", "-q", 190, "-comp_level", 1)}


def encode(kind="near", *maps):
    B = Path(os.environ.get("BASISU", SCRATCH / "texcache/bin/basisu")); S = SETS[kind]; out = ROOT / "assets/plants"
    if not B.exists(): sys.exit("run pipeline/textures/build_basisu.sh first")
    for m, first in zip(OPT, S["sub"]):
        if maps and m not in maps: continue
        M = chain(kind, m, first); t = ATL / f"{S['name']}_{m}.{os.getpid()}.dds"; _dds(t, [l[::-1] for l in M]); f = ATL / f"{S['name']}_{m}.ktx2"; f.unlink(missing_ok=True); p = subprocess.run([str(B), "-ktx2", "-max_threads", os.environ.get("JOBS", "2"), *map(str, OPT[m]), "-file", str(t), "-output_file", str(f)], capture_output=True, text=True); t.unlink()
        if p.returncode or not f.exists(): sys.exit(p.stdout[-3000:] + p.stderr[-3000:])
        g = out / f.name; shutil.copy(f, g.with_suffix(".part")); g.with_suffix(".part").replace(g); f = g                 # never a half written file in the product
        print(f.name, M[0].shape, f"{f.stat().st_size / 1048576:.2f} MB", flush=True)


if __name__ == "__main__":
    c, *a = sys.argv[1:]; {"layout": layout, "compose": compose, "encode": encode}[c](*a)
