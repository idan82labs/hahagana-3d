"""Packs all cells into atlas_low and encodes it.  Cells = big single leaves (LEAF), baked sprigs (CELL), stem strips (made here) and distance views (IMP, see lod2.py).
usage: python3 atlas.py layout            -> CACHE/layout.json (+ png previews with the distance views left empty)
       python3 atlas.py compose           -> CACHE/atlas/{albedo,normal,arh}.npy + png
       python3 atlas.py encode            -> status/assets/plants/atlas_low_{albedo,normal,arh}.ktx2
uv convention = pipeline/textures/encode.py: picture row 0 (top) is stored last, v points up in the picture, normal +Y = +v."""
import json, struct, subprocess, sys
import cv2
import numpy as np
from common import *
from leaves import bleed
from views import HEAD, VIEWS

S, PAD = 4096, 6
ATL = CACHE / "atlas"; IMP = CACHE / "imp"; ATL.mkdir(exist_ok=True); IMP.mkdir(exist_ok=True)
J = json.loads((LEAF / "leaves.json").read_text())

# single leaves mapped directly: name -> (height px in the atlas, real length m, gain colour or None)
BIG = {"lyrata0": (640, .34), "lyrata1": (560, .30), "monstera0": (640, .42), "monstera1": (576, .40), "monstera2": (352, .26), "snake0": (1000, .80), "snake1": (900, .70), "snake2": (760, .60), "kentia0": (704, .55), "kentia1": (640, .50),
       "pothos0": (320, .14), "pothos1": (300, .13), "pothos2": (260, .11), "phorm0": (900, .95), "phorm1": (820, .85), "strap0": (820, .55), "strap2": (760, .50), "reed0": (760, .55), "reed2": (700, .50)}
GAIN = {"strap0": "#5c7f36", "strap2": "#4f7230", "reed0": "#7f9455", "reed2": "#8c9a5c"}

# distance views: reserved boxes (filled by lod2.py).  name -> (w px, h px)


def strips():
    """periodic (in u) stem / bark strips"""
    from leaves_proc import fbm
    out = {}; rng = np.random.default_rng(5)
    def per(w, h, sx, sy, seed, oct=4):
        """fbm periodic in x"""
        x = np.linspace(0, 2 * np.pi, w, endpoint=False); y = np.arange(h); a = np.zeros((h, w)); amp = 1; r = np.random.default_rng(seed)
        for o in range(oct):
            for _ in range(10): k = r.integers(1, max(2, int(sx * 2 ** o)) + 1); q = r.normal() * sy * 2 ** o; a += amp * np.sin(k * x[None] + q * y[:, None] / h * 6.283 + r.uniform(0, 6.283)) / 10 ** .5
            amp *= .55
        return a / 1.2
    def mk(name, w, h, c1, c2, sx, sy, rough, trans, bump=1.0, rings=0, seed=0, spots=0):
        n = per(w, h, sx, sy, seed); f = per(w, h, sx * 5, sy * 3, seed + 1); t = np.clip(.5 + .28 * n + .16 * f, 0, 1)[..., None]; c = srgb2lin(hexrgb(c1)) * (1 - t) + srgb2lin(hexrgb(c2)) * t; H = .6 * n + .5 * f
        if rings:
            y = np.arange(h)[:, None] / h * rings + .06 * n; d = np.abs(y - np.round(y)); k = np.exp(-(d / .030) ** 2); c = c * (1 - .55 * k[..., None]) + srgb2lin(hexrgb("#8a7a58")) * .35 * k[..., None]; H = H * .3 - 2.2 * k + .9 * np.exp(-((d - .06) / .03) ** 2)
        for _ in range(spots):
            cx, cy, a, b = rng.uniform(0, w), rng.uniform(4, h - 4), rng.uniform(1.6, 4.2), rng.uniform(.8, 1.7); X, Y = np.meshgrid(np.arange(w), np.arange(h)); dx = (X - cx + w / 2) % w - w / 2; q = np.exp(-((dx / a) ** 2 + ((Y - cy) / b) ** 2)); c = c * (1 - .5 * q[..., None]) + srgb2lin(hexrgb("#c9b596")) * .5 * q[..., None]; H = H + 1.4 * q
        gx = (np.roll(H, -1, 1) - np.roll(H, 1, 1)) * bump * .5; gy = np.gradient(H, axis=0) * bump; N = np.dstack([-gx, gy, np.ones_like(H)]); N /= np.linalg.norm(N, axis=2, keepdims=True)
        out[name] = dict(rgb=lin2srgb(np.clip(c, 0, 1)), a=np.ones((h, w)), n=N, ao=np.clip(.86 + .2 * H, .4, 1), r=np.full((h, w), rough) + .05 * f, t=np.full((h, w), trans), win=(0, 0, 1, 1), wrap=True)
    mk("bark_fig", 96, 512, "#6f6455", "#a39782", 3, 5, .82, 0, 1.1, 0, 11, 70); mk("bark_wood", 64, 448, "#4f4234", "#8a7660", 7, 2.2, .9, 0, 1.5, 0, 12); mk("stem_green", 48, 448, "#6d8a3f", "#93ab5c", 7, 1.2, .55, .25, .5, 0, 13); mk("stem_pale", 48, 320, "#8e9668", "#b3b78a", 8, 1.2, .8, .2, .6, 0, 14)
    mk("cane", 64, 512, "#5b7a3a", "#86a052", 3, 2.0, .45, .1, .8, 7, 15); mk("petiole", 48, 320, "#5a8138", "#7c9e4c", 5, .8, .42, .3, .3, 0, 16)
    return out


def pack(sizes, W=S, H=S):
    """MaxRects, best short side fit; sizes = {name: (w,h)} -> {name: (x,y)}"""
    free = [(0, 0, W, H)]; pos = {}
    for n, (w, h) in sorted(sizes.items(), key=lambda q: (-max(q[1]), -min(q[1]), q[0])):
        best = min(((min(fw - w, fh - h), max(fw - w, fh - h), y, x) for x, y, fw, fh in free if fw >= w and fh >= h), default=None)
        if best is None: raise SystemExit(f"atlas full at {n} {w}x{h}: {sum(a * b for a, b in sizes.values()) / W / H:.2f} of the area wanted")
        x, y = best[3], best[2]; pos[n] = (x, y); nf = []
        for fx, fy, fw, fh in free:
            if x >= fx + fw or x + w <= fx or y >= fy + fh or y + h <= fy: nf.append((fx, fy, fw, fh)); continue
            if x > fx: nf.append((fx, fy, x - fx, fh))
            if x + w < fx + fw: nf.append((x + w, fy, fx + fw - x - w, fh))
            if y > fy: nf.append((fx, fy, fw, y - fy))
            if y + h < fy + fh: nf.append((fx, y + h, fw, fy + fh - y - h))
        nf = sorted(set(nf), key=lambda r: -r[2] * r[3]); free = []
        for r in nf:
            if not any(r[0] >= q[0] and r[1] >= q[1] and r[0] + r[2] <= q[0] + q[2] and r[1] + r[3] <= q[1] + q[3] for q in free): free.append(r)
    return pos


class Cell(dict):
    """lazy: every map is only read when it is used"""
    def __init__(s, f, get): s.f, s.get_ = f, get
    def __missing__(s, k): s[k] = v = s.get_(s.f, k); return v


def _big(n, k):
    h, L = BIG[n]; z = np.load(LEAF / f"{n}.npz"); hh, ww = z["a"].shape; f = h / hh; w = max(8, int(round(ww * f))); rs = lambda x: cv2.resize(x.astype(np.float32) / 255, (w, h), interpolation=cv2.INTER_AREA if f < 1 else cv2.INTER_CUBIC)
    if k == "rgb":
        lin = srgb2lin(np.clip(rs(z["rgb"]), 0, 1))
        if n in GAIN: lin = lin * (srgb2lin(hexrgb(GAIN[n])) / np.maximum(J[n]["mean"], 1e-4))
        return lin2srgb(np.clip(lin, 0, 1))
    if k == "n": N = rs(z["n"]) * 2 - 1; return N / np.maximum(np.linalg.norm(N, axis=2, keepdims=True), 1e-6)
    if k == "win": bx, by = J[n]["base"]; W = ww * L / hh; return (-bx * W, -by * L, (1 - bx) * W, (1 - by) * L)
    if k == "size": return w, h
    if k == "wrap": return False
    return np.ones((h, w), np.float32) if k == "ao" else np.clip(rs(z[k]), 0, 1)


def _baked(f, k):
    if k == "wrap": return False
    z = np.load(f); return z["n"] / 127.5 - 1 if k == "n" else tuple(z["window"]) if k == "win" else z["a"].shape[::-1] if k == "size" else z[k] / 255.


def cells():
    """name -> maps rgb (sRGB float), a, n, ao, r, t + win, size   (everything except distance views)"""
    o = {n: Cell(n, _big) for n in BIG}; o.update({f.stem: Cell(f, _baked) for f in sorted(CELL.glob("*.npz"))}); o.update({n: dict(c, size=c["a"].shape[::-1]) for n, c in strips().items()}); return o


def layout():
    C = cells(); sz = {n: (c["size"][0] + 2 * PAD, c["size"][1] + 2 * PAD) for n, c in C.items()}
    sz.update({n: (w + 2 * PAD, h + 2 * PAD) for n, (w, h) in VIEWS.items()}); sz = {n: ((w + 3) // 4 * 4, (h + 3) // 4 * 4) for n, (w, h) in sz.items()}; print(f"{len(sz)} cells, {sum(a * b for a, b in sz.values()) / S / S:.3f} of the atlas"); pos = pack(sz); L = {}
    for n, (x, y) in pos.items():
        if n in C: w, h = C[n]["size"]; L[n] = dict(rect=[x + PAD, y + PAD, w, h], win=[float(v) for v in C[n]["win"]])
        else: L[n] = dict(rect=[x + PAD, y + PAD, *VIEWS[n]], win=None)
    (CACHE / "layout.json").write_text(json.dumps(L)); return L


def compose(maps=("albedo", "normal", "arh")):
    """one map after the other (each also alone: compose:albedo)"""
    L = json.loads((CACHE / "layout.json").read_text()); C = cells(); P = PAD
    for n, l in L.items():
        if n not in C and (IMP / f"{n}.npz").exists(): C[n] = c = Cell(IMP / f"{n}.npz", lambda f, k: tuple(np.load(f)["window"]) if k == "win" else _baked(f, k)); l["win"] = [float(v) for v in c["win"]]
    (CACHE / "layout.json").write_text(json.dumps(L))
    for k in maps:
        O = np.zeros((S, S, 4 if k == "albedo" else 3), np.float32); O[..., :3] = lin2srgb(np.array([.06, .09, .03])) if k == "albedo" else (0, 0, 1) if k == "normal" else (1, .5, 0)
        for n, l in L.items():
            if n not in C: continue
            c = C[n]; x, y, w, h = l["rect"]; wr = bool(c["wrap"]) if "wrap" in c or isinstance(c, Cell) else False
            def pw(q): z = ((0, 0),) * (q.ndim - 2); return np.pad(np.pad(q, ((0, 0), (P, P)) + z, mode="wrap" if wr else "edge"), ((P, P), (0, 0)) + z, mode="edge")
            s = np.s_[y - P:y + h + P, x - P:x + w + P]
            if k == "albedo": rgb = lin2srgb(np.clip(srgb2lin(c["rgb"]) / HEAD, 0, 1)) if n in VIEWS else c["rgb"]; O[s] = np.dstack([pw(rgb), pw(c["a"]) if wr else np.pad(c["a"], P)])
            elif k == "normal": O[s] = pw(c["n"])
            else: O[s] = pw(np.dstack([1 - .5 * (1 - c["ao"]), c["r"], c["t"]]))
        np.save(ATL / f"{k}.npy", O.astype(np.float16)); v = np.clip(O[..., [2, 1, 0, 3]] if k == "albedo" else O[..., ::-1] * .5 + .5 if k == "normal" else O[..., ::-1], 0, 1); v = (v * 255 + .5).astype(np.uint8); cv2.imwrite(str(ATL / f"{k}.png"), v, [cv2.IMWRITE_PNG_COMPRESSION, 1]); cv2.imwrite(str(ATL / f"half_{k}.png"), cv2.resize(v, (S // 2, S // 2), interpolation=cv2.INTER_AREA), [cv2.IMWRITE_PNG_COMPRESSION, 1])


def cover_gain(q, mask, cap=8.0):
    """factor for the alpha q of a smaller picture, so that every part of it keeps the opaque share it has in `mask` (test at .5); thin outer blades survive like the dense middle"""
    import cv2
    h, w = q.shape; ny, nx = max(1, min(6, h // 5)), max(1, min(6, w // 5)); C = cv2.resize(mask.astype(np.float32), (nx, ny), interpolation=cv2.INTER_AREA).reshape(ny, nx); T = np.ones((ny, nx), np.float32); y, x = np.linspace(0, h, ny + 1).round().astype(int), np.linspace(0, w, nx + 1).round().astype(int)
    for j in range(ny):
        for i in range(nx):
            if C[j, i] > .003: T[j, i] = np.quantile(q[y[j]:y[j + 1], x[i]:x[i + 1]], 1 - min(1, C[j, i]))
    return np.clip(.5 / np.maximum(cv2.resize(T, (w, h), interpolation=cv2.INTER_LINEAR).reshape(h, w), .02), .8, cap)


def chain(m, first=0):
    """mip levels of one map (levels above `first` are skipped); colour weighted by alpha, alpha rescaled so that the opaque share stays the same (thin leaves do not dissolve), roughness raised by lost normal detail"""
    L = json.loads((CACHE / "layout.json").read_text()); load = lambda k: np.load(ATL / f"{k}.npy").astype(np.float32); a = load("albedo"); X = [srgb2lin(np.clip(a[..., :3], 0, 1)).astype(np.float32)] if m == "albedo" else [load("normal")] if m == "normal" else [load("arh"), load("normal")]; a = a[..., 3].copy(); o = []; half = lambda x: (x[::2, ::2] + x[1::2, ::2] + x[::2, 1::2] + x[1::2, 1::2]) / 4; k = 1
    msk = {n: a[y:y + h, x:x + w] > .5 for n, (x, y, w, h) in ((n, l["rect"]) for n, l in L.items())} if m == "albedo" else {}
    while True:
        if k >= 1 << first:
            if m == "albedo":
                b = a.copy()
                for n, l in L.items() if k > 1 else ():
                    if not .002 < msk[n].mean() < .985: continue
                    x, y, w, h = l["rect"]; s = np.s_[y // k:max(y // k + 1, -(-(y + h) // k)), x // k:max(x // k + 1, -(-(x + w) // k))]; b[s] = np.clip(a[s] * cover_gain(a[s], msk[n]), 0, 1)
                o.append(np.dstack([lin2srgb(np.clip(X[0], 0, 1)), np.clip(b, 0, 1)]))
            elif m == "normal": o.append(X[0] / np.maximum(np.linalg.norm(X[0], axis=2, keepdims=True), 1e-6) * .5 + .5)
            else: Q = X[0]; o.append(np.clip(np.dstack([Q[..., 0], np.sqrt(np.clip(Q[..., 1] ** 2 + .35 * (1 - np.minimum(1, np.linalg.norm(X[1], axis=2))), 0, 1)), Q[..., 2]]), 0, 1))
        if a.shape[0] <= 4: return o
        w = np.maximum(a, .02)[..., None]; W = half(w); X = [half(x * w) / W for x in X]; a = half(a); k *= 2


def preview():
    """albedo with its final mip levels, 2048 px, uncompressed: view.mjs with atlas "half" (no encoder needed)"""
    with open(ATL / "half.bin", "wb") as f:
        for l in chain("albedo", 1): f.write((np.clip(l[::-1], 0, 1) * 255 + .5).astype(np.uint8).tobytes())


def _dds(path, levels):
    h, w = levels[0].shape[:2]; pf = struct.pack("<8I", 32, 0x41, 0, 32, 0xFF, 0xFF00, 0xFF0000, 0xFF000000)
    with open(path, "wb") as f:
        f.write(b"DDS " + struct.pack("<7I", 124, 0x2100F, h, w, w * 4, 0, len(levels)) + b"\0" * 44 + pf + struct.pack("<5I", 0x401008, 0, 0, 0, 0))
        for l in levels: l = l if l.shape[2] == 4 else np.dstack([l, np.ones(l.shape[:2])]); f.write((np.clip(l, 0, 1) * 255 + .5).astype(np.uint8).tobytes())


# level -> (first mip level, encoder options).  Albedo with comp_level 0: a third of the time of level 2; 2.35 instead of 2.11 % of the edge pixels of the leaf masks differ from the source, colour error 6.8 instead of 6.6 of 255
MAPS = {"albedo": (0, "-etc1s", "-force_alpha", "-q", 255, "-comp_level", 0), "normal": (1, "-uastc", "-linear", "-no_alpha", "-uastc_level", 2, "-uastc_rdo_l", 1.6, "-uastc_rdo_d", 4096, "-ktx2_zstandard_level", 20), "arh": (1, "-etc1s", "-linear", "-no_alpha", "-q", 220, "-comp_level", 2)}


def encode(maps=tuple(MAPS)):
    """-> assets/plants/atlas_low_*.ktx2 (own mip levels, pictures stored bottom-up); first number = level that becomes the top one"""
    import os, shutil
    B = Path(os.environ.get("BASISU", str(CACHE.parent.parent / "texcache/bin/basisu")))
    if not B.exists(): sys.exit("run pipeline/textures/build_basisu.sh first")
    out = ROOT / "assets/plants"; out.mkdir(parents=True, exist_ok=True)
    for m in maps:
        d, *opt = MAPS[m]; M = chain(m, d); t = ATL / f"{m}.dds"; _dds(t, [l[::-1] for l in M]); f = out / f"atlas_low_{m}.ktx2"; n = ATL / f.name; p = subprocess.run([str(B), "-ktx2", "-max_threads", os.environ.get("JOBS", "2"), *map(str, opt), "-file", str(t), "-output_file", str(n)], capture_output=True, text=True); t.unlink()
        if p.returncode or not n.exists(): sys.exit(p.stdout[-3000:] + p.stderr[-3000:])
        shutil.move(n, f.with_suffix(".tmp")); f.with_suffix(".tmp").replace(f)      # never a half-written file in assets
        print(f.name, M[0].shape[0], f"{f.stat().st_size / 1048576:.2f} MB", flush=True)


if __name__ == "__main__":
    for c in sys.argv[1:] or ["layout", "compose"]: f, _, a = c.partition(":"); globals()[f](*([a.split(",")] if a else []))
