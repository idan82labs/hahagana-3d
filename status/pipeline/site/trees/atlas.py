"""Packs cards into an atlas and encodes it (KTX2 with own mip levels that keep the gaps between the leaves).
atlas_trees = twigs + foliage clumps (near), atlas_trees_far = distance pictures.
usage: python3 atlas.py layout|compose|proof|encode [near|far] …      uv: v points up in the picture; pictures are stored bottom-up."""
import json, math, os, shutil, struct, subprocess, sys
import cv2
import numpy as np
from common import *
from twigkit import bleed

SETS = {"near": dict(name="atlas_trees", size=(4096, 2048), pad=5, dirs=(CELL,), sub=(0, 1, 1), ao=.5, scale=.86), "far": dict(name="atlas_trees_far", size=(2048, 2048), pad=4, dirs=(FAR,), sub=(0, 1, 1), ao=1, scale=1)}

# shade between the leaves of a card, by the start of its name: (gain of the occlusion, how much of it also goes into the colour: the renderer dims only sky light with the occlusion, but in the sun leaves shade each other too, spread of the pattern in the small levels or None).
# Pictures with a floor of .35 under the occlusion (twigkit.photograph) get the true visibility back with 1 / .65: .4 to .6 where leaves lie over each other
SHADE = {"carob": (1, 0, (0, .30, .38, .40, .36, .32, .28)), **{k: (1.54, .10, None) for k in ("ficus", "olive", "street", "euc", "jac")}}


def shade_of(kind, n): return next((v for k, v in SHADE.items() if kind == "near" and n.startswith(k)), (SETS[kind]["ao"], 0, None))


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
        z = small(np.load(F[n]), *l["rect"][2:]); g, k, _ = shade_of(kind, n); o = np.clip(1 - (1 - z["ao"] / 255.) * g, 0, 1); z["rgb"] = z["rgb"] if not k else (lin2srgb(srgb2lin(z["rgb"] / 255.) * (1 - k * (1 - o))[..., None]) * 255 + .5).astype(np.uint8); x, y, w, h = l["rect"]; s = np.s_[y - P:y + h + P, x - P:x + w + P]; e = lambda q: np.pad(q, ((P, P), (P, P)) + ((0, 0),) * (q.ndim - 2), mode="edge")
        A[s] = np.dstack([e(z["rgb"]), np.pad(z["a"], P)]); N[s] = e(z["n"]); M[s] = e(np.dstack([o * 255, z["r"], z["t"]]).astype(np.uint8))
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


def grain(J, T, e):
    """thresholds of one level (uniform in 0..1).  The noise is smeared along the leaf edges (J = structure tensor of the full picture), so that what stays open or closed reads as thin leaves and not as a cloud of dots"""
    h, w = J.shape[:2]; j = cv2.GaussianBlur(J, (0, 0), .8); d = j[..., 0] - j[..., 1]; c = np.sqrt(d * d + 4 * j[..., 2] ** 2) / (j[..., 0] + j[..., 1] + 1e-7); f = .5 * np.arctan2(2 * j[..., 2], d); ux, uy = -np.sin(f), np.cos(f)
    t = np.roll(np.tile(T, (h // len(T) + 1, w // len(T) + 1))[:h, :w], (17 * e, 29 * e), (0, 1)).astype(np.float32) - .5; y, x = np.mgrid[:h, :w].astype(np.float32); S, V = t.copy(), np.ones_like(t)
    for q in (1, 2, 3):
        g = (c * np.exp(-(q / 2.4) ** 2)).astype(np.float32); V += 2 * g * g
        for o in (q, -q): S += g * cv2.remap(t, x + (ux * o).astype(np.float32), y + (uy * o).astype(np.float32), cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT)
    z = (S / np.sqrt(V)).ravel(); r = np.empty(z.size, np.float32); r[np.argsort(z)] = (np.arange(z.size) + .5) / z.size; return r.reshape(h, w)


def leaves(cov, J, k, cells, T):
    """alpha of a small level.  A plain mean would close every gap of a twig (the viewer cuts at .5) and turn it into one big leaf, so the cover is kept as a grain: texels are open or closed in the right proportion, `cells` get the gain that shows their true cover"""
    e = int(np.log2(k)); t = grain(J, T, e); q = np.clip((cov + .6 * (cov - cv2.blur(cov, (3, 3))) - .5) * {1: 1.6, 2: 1.25}.get(e, 1.) + .5, 0, 1); G = np.ones_like(cov); c = [m for m in cells if cov[m].size and cov[m].mean() > .002]
    for _ in range(4):
        s = shown((q * G > t).astype(np.float32))
        for m in c: G[m] = np.clip(G[m] * (cov[m].mean() / max(float(s[m].mean()), 1e-4)) ** .9, .5, 3.)
    return (q * G > t).astype(np.float32)


def tensor(a): x, y = cv2.Sobel(a, cv2.CV_32F, 1, 0) / 8, cv2.Sobel(a, cv2.CV_32F, 0, 1) / 8; return np.dstack([x * x, y * y, x * y])


def rects(L, k): return [np.s_[y // k:max(y // k + 1, -(-(y + h) // k)), x // k:max(x // k + 1, -(-(x + w) // k))] for x, y, w, h in (l["rect"] for l in L.values())]


half = lambda x: (x[::2, ::2] + x[1::2, ::2] + x[::2, 1::2] + x[1::2, 1::2]) / 4


def relief(z, a):
    """light and shade between the leaves of a twig (mean 1): what the normal map and the occlusion show close by and lose in the small levels"""
    n = z["normal"].astype(np.float32) / 127.5 - 1; s = (z["arh"][..., 0].astype(np.float32) / 255) ** 2 * (.25 + .75 * np.clip(n @ np.array([-.42, .55, .72], np.float32), 0, 1)); return s / max(float((s * a).sum() / max(a.sum(), 1)), 1e-3)


def contrast(Y, w, amount, own=()):
    """factor per texel: the pattern Y (light x colour of the leaves) against its surroundings, brought to a spread of `amount`.  Averaging would leave one flat tone per card, and a card would read as one big leaf.  own = (part of the picture, amount) for cards with a spread of their own"""
    b = lambda q: cv2.GaussianBlur(q, (0, 0), 2.2, borderType=cv2.BORDER_REPLICATE); c = Y * b(w) / np.maximum(b(Y * w), 1e-6) - 1; gain = lambda c, w, a: np.clip(a / (math.sqrt(float((c * c * w).sum() / max(w.sum(), 1e-6))) + 1e-6), .6, 4); g = np.full_like(c, gain(c, w, amount))
    for s, a in own: g[s] = gain(c[s], w[s], a)
    f = np.clip(1 + c * g, .42, 2.0); return f * b(w) / np.maximum(b(f * w), 1e-6)


def rougher(r, n, e, base=.62):
    """roughness picture (.5 = value of the material, `base`) of level e whose normals n were averaged: the spread they lost goes into the lobe, and what the flat twig picture cannot know (leaves of a real twig look everywhere) comes on top"""
    q = np.clip(np.linalg.norm(n, axis=2), .2, 1); a = (2 * base * r) ** 4 + 2 * (1 - q) / q + (0, .06, .25, .6)[min(e, 3)]; return r if not e else np.clip(np.clip(a, 0, 1) ** .25 / (2 * base), r, 1)


def chain(z, L, m, first=0, near=True, spread=(0, .10, .19, .26, .28, .28, .25)):
    """mip levels of an atlas z = {albedo, normal, arh} with the cells L: colour weighted by alpha and with the light between the leaves, alpha as grain with the true cover, roughness raised by lost normal detail"""
    a = z["albedo"][..., 3].astype(np.float32) / 255; nor = lambda: z["normal"].astype(np.float32) / 127.5 - 1
    X = [srgb2lin(z["albedo"][..., :3].astype(np.float32) / 255).astype(np.float32)] if m == "albedo" else [nor()] if m == "normal" else [z["arh"].astype(np.float32) / 255, nor()]; k, o = 1, []; cov = (a > .5).astype(np.float32) if near else a.copy()
    if m == "albedo": T, J = blue(), tensor(cov); X.append((relief(z, cov) * (X[0] @ np.array([.2126, .7152, .0722], np.float32)))[..., None])
    while True:
        if k >= 1 << first:
            if m == "albedo":
                b, e, c = a, int(np.log2(k)), X[0]
                if k > 1 or not near: q = rects(L, k); b = leaves(cov, J, k, q, T); s = shown(b); print(f"level {k}: cover {cov.mean():.3f}, shown {s.mean():.3f}, single cards {np.round(np.percentile([s[t].mean() / max(cov[t].mean(), 1e-3) for t in q], [5, 50, 95]), 2)}", flush=True)
                if e: at = lambda v: v[min(e, len(v) - 1)]; own = [(s, at(v)) for n, s in zip(L, rects(L, k)) if near and (v := shade_of("near", n)[2]) and min(cov[s].shape) > 1]; c = c * contrast(X[1][..., 0], np.maximum(cov, .004), at(spread), own)[..., None]
                o.append(np.dstack([lin2srgb(np.clip(c, 0, 1)), np.clip(b, 0, 1)]))
            elif m == "normal": o.append(X[0] / np.maximum(np.linalg.norm(X[0], axis=2, keepdims=True), 1e-6) * .5 + .5)
            else: Q = X[0]; o.append(np.clip(np.dstack([Q[..., 0], rougher(Q[..., 1], X[1], int(np.log2(k)), .62 if near else LEAFMAT["tree_far"][0]), Q[..., 2]]), 0, 1))
        if min(a.shape) <= 4: return o
        w = np.maximum(a, .02)[..., None]; W = half(w); X = [half(x * w) / W for x in X]; a, cov = half(a), half(cov); k *= 2
        if m == "albedo": J = half(J)


def proof(kind="near", *names):
    """picture for the eye: cards on three levels, exact cover above, what the viewer shows below -> cache/atlas/proof_<kind>.png"""
    near = kind == "near"; L = lay(kind)["cells"]; A = np.load(ATL / f"{SETS[kind]['name']}.npz")["albedo"][..., 3].astype(np.float32) / 255; A = (A > .5).astype(np.float32) if near else A; T = blue(); R = []
    for n in names or (("carob0", "ficus1", "olive0", "pine0", "eucb0", "cypress0", "date0", "syag0", "wash0", "jac1") if near else sorted(L)[::max(1, len(L) // 8)][:8]):
        x, y, w, h = L[n]["rect"]; H, W = (h + 95) // 64 * 64, (w + 95) // 64 * 64; c = np.zeros((H, W), np.float32); oy, ox = (H - h) // 2, (W - w) // 2; c[oy:oy + h, ox:ox + w] = A[y:y + h, x:x + w]; J = tensor(c); r = []; f = 300 / max(H, W)
        for e in range(5 if near else 3):
            k = 1 << e
            if e >= (2 if near else 0): q = c.shape; r.append(np.concatenate([np.pad(cv2.resize(v, (int(W * f), int(H * f)), interpolation=cv2.INTER_NEAREST), ((0, 300 - int(H * f)), (0, 300 - int(W * f)))) for v in (c, shown(leaves(c, J, k, [np.s_[oy // k:-(-(oy + h) // k), ox // k:-(-(ox + w) // k)]], T)).astype(np.float32))]))
            c, J = half(c), half(J)
        r = (255 - 235 * np.concatenate(r, 1)).astype(np.uint8).copy(); cv2.putText(r, n, (6, 292), 0, .5, 0, 1); R.append(r)
    R += [np.full_like(R[0], 255)] * (len(R) % 2); f = ATL / f"proof_{kind}.png"; cv2.imwrite(str(f), np.concatenate([np.concatenate(R[i:i + 2], 1) for i in range(0, len(R), 2)])); print(f)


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
        M = chain(np.load(ATL / f"{S['name']}.npz"), lay(kind)["cells"], m, first, kind == "near"); t = ATL / f"{S['name']}_{m}.{os.getpid()}.dds"; _dds(t, [l[::-1] for l in M]); f = ATL / f"{S['name']}_{m}.ktx2"; f.unlink(missing_ok=True); p = subprocess.run([str(B), "-ktx2", "-max_threads", os.environ.get("JOBS", "2"), *map(str, OPT[m]), "-file", str(t), "-output_file", str(f)], capture_output=True, text=True); t.unlink()
        if p.returncode or not f.exists(): sys.exit(p.stdout[-3000:] + p.stderr[-3000:])
        g = out / f.name; shutil.copy(f, g.with_suffix(".part")); g.with_suffix(".part").replace(g); f = g                 # never a half written file in the product
        print(f.name, M[0].shape, f"{f.stat().st_size / 1048576:.2f} MB", flush=True)


if __name__ == "__main__":
    c, *a = sys.argv[1:]; {"layout": layout, "compose": compose, "proof": proof, "encode": encode}[c](*a)
