#!/usr/bin/env python3
"""Fast CPU look at the PNG work images (no browser): left 3x3 repeat under soft light, middle day-lit 2 m room corner floor view, right 1:1 texel crop in raking light.
usage: look.py <set>[:tile[:rough[:#tint[:metal]]]] ... --out x.png [--wall]"""
import json, sys, warnings; warnings.filterwarnings("ignore")
from pathlib import Path
import numpy as np, cv2
sys.path.insert(0, str(Path(__file__).resolve().parent)); from sources import srgb2lin, lin2srgb
import os
WORK = Path(os.environ.get("SCRATCH", "/tmp/claude-0/s/725425805060/scratchpad")) / "textures_int/work"
def agx(x): x = x / (1 + .35 * x); return lin2srgb(np.clip(x, 0, 1))
def load(s):
    a = cv2.imread(str(WORK / f"{s}_albedo.png"), cv2.IMREAD_UNCHANGED)[..., [2, 1, 0]] / 255.; n = cv2.imread(str(WORK / f"{s}_normal.png"))[..., ::-1] / 127.5 - 1; o = cv2.imread(str(WORK / f"{s}_arh.png"))[..., ::-1] / 255.
    return srgb2lin(a), n.astype(np.float32), o.astype(np.float32)
def lum(a): return a[..., 0] * .2126 + a[..., 1] * .7152 + a[..., 2] * .0722
def pyr(x): L = [x]; [L.append(L[-1].reshape(L[-1].shape[0] // 2, 2, L[-1].shape[1] // 2, 2, -1).mean((1, 3))) for _ in range(int(np.log2(x.shape[0])))]; return L
def samp(P, u, v, lod):
    n = P[0].shape[0]; out = 0; l0 = np.clip(np.floor(lod), 0, len(P) - 2).astype(int); f = np.clip(lod - l0, 0, 1)[..., None]
    def at(l):
        r = np.zeros(u.shape + (P[0].shape[2],), np.float32)
        for k in np.unique(l): m = l == k; I = P[k]; s = I.shape[0]; J = np.pad(I, [(1, 1), (1, 1), (0, 0)], mode="wrap").astype(np.float32); x = np.mod(u[m] * s - .5, s) + 1; y = np.mod(v[m] * s - .5, s) + 1; w = 8192; X = x.astype(np.float32); Y = y.astype(np.float32); k2 = len(X); pad = -k2 % w; X = np.pad(X, (0, pad)).reshape(-1, w); Y = np.pad(Y, (0, pad)).reshape(-1, w); r[m] = cv2.remap(J, X, Y, cv2.INTER_LINEAR).reshape(-1, I.shape[2] if I.ndim == 3 else 1)[:k2]
        return r
    return at(l0) * (1 - f) + at(l0 + 1) * f
def env(d, p, r):                                                        # window wall at y = 4, soft ceiling
    t = (4 - p[..., 1]) / np.maximum(d[..., 1], 1e-3); x = p[..., 0] + t * d[..., 0]; z = p[..., 2] + t * d[..., 2]; b = .03 + r * r * np.minimum(t, 9) * 1.1
    s = lambda a, c, q: 1 / (1 + np.exp(-(q - a) / b * 2.2)) * 1 / (1 + np.exp((q - c) / b * 2.2)); X = np.mod(x, 1.5); w = s(.35, 2.75, z) * np.clip(1 - np.exp(-((X - .75) / .75) ** 20 * 0) * 0, 0, 1) * (1 - .8 * np.exp(-(np.minimum(X, 1.5 - X) / (.05 + b * .5)) ** 2)) * (d[..., 1] > 0)
    return .42 * (1 - .4 * (d[..., 2] < 0)) + w * np.where(z > 1.1, 6.5, 3.2)
def shade(p, N, V, a, r, m, occ, sun=None, si=2.4):
    F0 = .04 * (1 - m) + a * m; nv = np.clip((N * V).sum(-1), .02, 1)[..., None]; F = F0 + (1 - F0) * (1 - nv) ** 5 * np.clip(1 - r[..., None], 0, 1); R = 2 * (N * V).sum(-1, keepdims=True) * N - V
    E = (.75 + .25 * N[..., 2]) * .9 + np.clip(N[..., 1], 0, 1) * 1.6; o = a * (1 - m) * E[..., None] * occ[..., None] + F * env(R, p, r)[..., None] * (occ[..., None] ** .5)
    if sun is not None:
        L = np.asarray(sun, np.float32); L = L / np.linalg.norm(L); nl = np.clip(N @ L, 0, 1); h = L + V; h /= np.linalg.norm(h, axis=-1, keepdims=True); nh = np.clip((N * h).sum(-1), 0, 1); al = np.maximum(r, .05) ** 2; D = al * al / np.maximum(np.pi * ((nh * nh) * (al * al - 1) + 1) ** 2, 1e-7); o = o + (a * (1 - m) / np.pi * 3.1 + F0 * np.minimum(D * .25 / np.maximum(nv[..., 0], .15), 60)[..., None]) * (nl * si)[..., None]
    return o
def board(spec, wall=False):
    f = spec.split(":"); s = f[0]; J = json.loads((Path(__file__).parent / "sets.json").read_text()) if (Path(__file__).parent / "sets.json").exists() else {}; j = J.get(s, {}); tile = float(f[1]) if len(f) > 1 and f[1] else j.get("tile", 1); rn = float(f[2]) if len(f) > 2 and f[2] else j.get("rough", .5); tint = srgb2lin([int(f[3][i:i + 2], 16) / 255 for i in (1, 3, 5)]) if len(f) > 3 and f[3] else np.ones(3); met = float(f[4]) if len(f) > 4 else 0.
    A, Nn, O = load(s); A = A * (np.array(j["target"]) / np.array(j["mean"]) if j.get("target") and np.allclose(tint, 1) else tint); C = 640
    n = cv2.resize(np.tile(A, (3, 3, 1)).astype(np.float32), (C, C), interpolation=cv2.INTER_AREA); nn = cv2.resize(np.tile(Nn, (3, 3, 1)), (C, C), interpolation=cv2.INTER_AREA); nn /= np.linalg.norm(nn, axis=2, keepdims=True); oo = cv2.resize(np.tile(O, (3, 3, 1)), (C, C), interpolation=cv2.INTER_AREA)
    L = np.array([-.62, .5, .6]); L /= np.linalg.norm(L); p1 = agx(n * (.55 + 1.0 * np.clip(nn @ L, 0, 1))[..., None] * oo[..., :1])
    # perspective floor, 2 spp
    w, h = 860, C; ss = 2; X, Y = np.meshgrid((np.arange(w * ss) + .5) / ss, (np.arange(h * ss) + .5) / ss); e = np.array([0, -1.9, 1.45], np.float32); look = np.array([.1, .5, 0]); fw = look - e; fw /= np.linalg.norm(fw); rt = np.cross(fw, [0, 0, 1]); rt /= np.linalg.norm(rt); up = np.cross(rt, fw); fl = .5 * h / np.tan(np.radians(27)); d = fw + ((X - w / 2) / fl)[..., None] * rt - ((Y - h / 2) / fl)[..., None] * up; d /= np.linalg.norm(d, axis=2, keepdims=True); d = d.astype(np.float32)
    t = -e[2] / np.minimum(d[..., 2], -1e-3); hit = (d[..., 2] < -.02) & (t < 12); P = e + t[..., None] * d; u = P[..., 0] / tile; v = -P[..., 1] / tile; lod = np.log2(np.maximum(t / fl / ss / tile * 1024 * np.clip(1 / np.maximum(-d[..., 2], .05), 1, 4) ** .5, .5)); z = [samp(pyr(q), u, v, np.where(hit, lod, 9)) for q in (A, Nn, O)]
    N = np.stack([z[1][..., 0], z[1][..., 1], np.maximum(z[1][..., 2], .05)], -1); N /= np.linalg.norm(N, axis=2, keepdims=True); ro = np.clip(rn * 2 * z[2][..., 1], .04, 1); sunm = ((P[..., 0] * .9 + P[..., 1] * .35) % 2.2) < .9
    c = shade(P, N, -d, z[0], ro, met, z[2][..., 0], (.35, .8, .62), 2.2 * sunm); ex = .30 / max(.10, float(lum(np.median(c[hit], axis=0)))) ; c = np.where(hit[..., None], c * ex, .3); p2 = agx(cv2.resize(c.astype(np.float32), (w, h), interpolation=cv2.INTER_AREA))
    # 1:1 crop in raking light
    k = C; a, q, o = A[:k, :k], Nn[:k, :k], O[:k, :k]; N = q / np.linalg.norm(q, axis=2, keepdims=True); V = np.zeros_like(N); V[..., 2] = 1; yy, xx = np.mgrid[0:k, 0:k] / 1024 * tile; P = np.stack([xx, -yy, xx * 0], -1); Lr = np.array([-.86, .3, .42]); z3 = shade(P, N, V, a, np.clip(rn * 2 * o[..., 1], .04, 1), met, o[..., 0], Lr, 3.2); p3 = agx(z3 * min(1.6, .62 / np.percentile(lum(z3), 60)))
    g = np.full((C, 6, 3), .1, np.float32); im = np.concatenate([p1, g, p2, g, p3], 1); im = (np.clip(im, 0, 1) * 255).astype(np.uint8).copy(); cv2.putText(im, f"{spec}  tile {tile} m  rough {rn}", (8, 20), cv2.FONT_HERSHEY_SIMPLEX, .55, (255, 255, 0), 1, cv2.LINE_AA); return im
if __name__ == "__main__":
    a = sys.argv[1:]; out = a[a.index("--out") + 1]; sp = [x for i, x in enumerate(a) if not x.startswith("--") and (i == 0 or a[i - 1] != "--out")]; b = [board(x) for x in sp]; im = np.concatenate([np.concatenate([x, np.full((6, x.shape[1], 3), 30, np.uint8)]) for x in b]); cv2.imwrite(out, im[..., ::-1]); print(out, im.shape)
