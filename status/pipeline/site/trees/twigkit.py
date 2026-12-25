"""Models small branches leaf by leaf (numpy meshes) and photographs them straight from above into card pictures: colour, alpha, normal, occlusion, roughness, translucency.
Card frame: x right, y = growth direction, z towards the viewer; the stem starts at (0, 0)."""
import json, math
import cv2
import numpy as np
from common import *

# leaf kinds: outline half width w(t) ~ t^p (1-t)^q; colours are linear reflectances (top, second top tone, underside, veins)
LEAVES = {}


def leafkind(name, p, q, top, top2, under, vein, rough=.45, trans=1.0, nv=7, vs=.35, mid=.05, slope=.8, tip=0.0, notch=0.0, spots=.0, edge=.12, spotcol="#7a5c34"):
    LEAVES[name] = dict(id=len(LEAVES) + 10, p=p, q=q, top=hexlin(top), top2=hexlin(top2), under=hexlin(under), vein=hexlin(vein), rough=rough, trans=trans, nv=nv, vs=vs, mid=mid, slope=slope, tip=tip, notch=notch, spots=spots, edge=edge, spotcol=hexlin(spotcol))


def width(k, t):
    p, q = k["p"], k["q"]; m = p / (p + q); w = np.maximum(t, 0) ** p * np.maximum(1 - t, 0) ** q / (m ** p * (1 - m) ** q)
    if k["tip"]: w = np.maximum(w * (1 - smoothstep(.80, .93, t) * k["tip"]), .10 * smoothstep(1.0, .9, t))
    return w


def vnoise(x, y, seed=0):
    """value noise 0..1"""
    def h(i, j): v = np.sin(i * 127.1 + j * 311.7 + seed * 74.7) * 43758.5453; return v - np.floor(v)
    i, j = np.floor(x), np.floor(y); f, g = x - i, y - j; f, g = f * f * (3 - 2 * f), g * g * (3 - 2 * g); return (h(i, j) * (1 - f) + h(i + 1, j) * f) * (1 - g) + (h(i, j + 1) * (1 - f) + h(i + 1, j + 1) * f) * g


def curve(p0, d0, L, bend=(0, 0, 0), n=8, wob=0.0, r=None):
    """polyline that starts in direction d0 and turns towards `bend`"""
    p, d = np.asarray(p0, float), unit(d0); o = [p]; b = np.asarray(bend, float) / n
    for _ in range(n): d = unit(d + b + (r.normal(size=3) * wob / n ** .5 if wob else 0)); p = p + d * L / n; o.append(p)
    return np.array(o)


def at(pts, t):
    n = len(pts) - 1; f = min(max(t, 0), 1) * n; i = min(int(f), n - 1); return pts[i] + (pts[i + 1] - pts[i]) * (f - i), unit(pts[i + 1] - pts[i])


class Twig:
    STEM, BLADE, PETAL = 0, 1, 2

    def __init__(s, *key): s.r = rng_of("twig", *key); s.a, s.f, s.n = [], [], 0

    def add(s, P, N, U, C, K, F, seed=None):
        n = len(P); s.a.append(np.column_stack([P, N, U, np.broadcast_to(C, (n, 3)), np.full(n, float(K)), np.full(n, s.r.uniform(0, 1) if seed is None else seed)])); s.f.append(np.asarray(F, np.int64) + s.n); s.n += n

    def leaf(s, kind, p, d, up, L, W, curl=.3, fold=.35, twist=0.0, side=0.0, wave=0.0, tint=1.0, ny=8, nx=2, stalk=0.0, stalkcol="#7d8a4a"):
        """curl = bend along the leaf (rad, + = tip away from up), fold = V along the midrib, side = sickle"""
        k = LEAVES[kind]; X, Y, Z = (np.asarray(v, float) for v in ortho(d, up)); p = np.asarray(p, float)
        if stalk: s.tube([p, p + Y * stalk * .5 + Z * stalk * .1, p + Y * stalk], .0008 + L * .008, .0006 + L * .005, stalkcol, 4); p = p + Y * stalk
        t = np.linspace(0, 1, ny + 1); q = np.linspace(-1, 1, 2 * nx + 1); T, Q = np.meshgrid(t, q, indexing="ij"); w = width(k, np.clip(t, .004, .996))[:, None] * W / 2; w[0] = max(.0006, .12 * W / 2); w[-1] = .0004 if not k["notch"] else w[-2] * .6
        l = T * L - k["notch"] * L * (T > .99) * (1 - np.abs(Q)); a = curl * T; R = L / curl if abs(curl) > 1e-3 else 0; y, z = (R * np.sin(a), -R * (1 - np.cos(a))) if R else (l, np.zeros_like(l)); x = Q * w; lift = np.abs(x) * math.sin(fold) + wave * L * np.sin(T * 9 + s.r.uniform(0, 6)) * np.abs(Q); x = x * math.cos(fold) + side * L * T ** 2
        y, z = y + lift * np.sin(a), z + lift * np.cos(a)
        if twist: c, n = np.cos(twist * T), np.sin(twist * T); x, z = x * c - z * n, x * n + z * c
        G = p + x[..., None] * X + y[..., None] * Y + z[..., None] * Z; N = unit(np.cross(np.gradient(G, axis=1), np.gradient(G, axis=0))); m = 2 * nx + 1; F = [t for j in range(ny) for i in range(2 * nx) for b in [j * m + i] for t in ((b, b + 1, b + m + 1), (b, b + m + 1, b + m))]
        s.add(G.reshape(-1, 3), N.reshape(-1, 3), np.stack([Q, T], -1).reshape(-1, 2), np.asarray(tint, float) * np.ones(3), k["id"], F)

    def tube(s, pts, r0, r1, col, seg=6, col2=None, kind=0, noise=.10):
        pts = np.asarray(pts, float); n = len(pts); T = np.gradient(pts, axis=0); t = np.linspace(0, 1, n); r = r0 + (r1 - r0) * t; c = hexlin(col) if isinstance(col, str) else np.asarray(col, float); c2 = c if col2 is None else hexlin(col2) if isinstance(col2, str) else np.asarray(col2, float); A, Y, B = ortho(T, np.where(np.abs(unit(T)[:, 2:]) < .9, [[.05, .03, 1.]], [[1., .1, 0.]])); a = np.arange(seg) * 2 * math.pi / seg
        d = np.cos(a)[None, :, None] * A[:, None] + np.sin(a)[None, :, None] * B[:, None]; P = pts[:, None] + r[:, None, None] * d; C = (c + (c2 - c) * t[:, None])[:, None] * (1 + s.r.normal(size=(n, seg, 1)) * noise); U = np.stack(np.broadcast_arrays(a[None] / 6.283, t[:, None]), -1)
        F = [q for i in range(n - 1) for j in range(seg) for a_, b_ in [(i * seg + j, i * seg + (j + 1) % seg)] for q in ((a_, b_, b_ + seg), (a_, b_ + seg, a_ + seg))]; s.add(P.reshape(-1, 3), d.reshape(-1, 3), U.reshape(-1, 2), C.reshape(-1, 3), kind, F)

    def blades(s, p, d, up, L, W, col, bend=None, seg=3, var=.12, taper=.6):
        """many thin blades at once (needles, scale shoots, leaflets): p, d, up (n,3), L, W (n,), col (3,) or (n,3)"""
        p, d = np.asarray(p, float), unit(d); n = len(p); X, Y, Z = ortho(d, up); L = np.broadcast_to(np.asarray(L, float), n); W = np.broadcast_to(np.asarray(W, float), n); t = np.linspace(0, 1, seg + 1); b = np.zeros((n, 3)) if bend is None else np.broadcast_to(np.asarray(bend, float), (n, 3))
        w = np.minimum(1, .55 + 2 * t) * np.maximum(1 - t ** (1 / max(taper, 1e-3)), .06); C = (np.broadcast_to(np.asarray(col, float), (n, 3)) * (1 + s.r.normal(size=(n, 1)) * var)); G = p[:, None] + (Y * L[:, None])[:, None] * t[None, :, None] + (b * L[:, None])[:, None] * t[None, :, None] ** 2; o = (X * W[:, None] / 2)[:, None] * w[None, :, None]
        P = np.stack([G - o, G + (Z * W[:, None] * .22)[:, None] * w[None, :, None], G + o], 2); N = np.stack([unit(Z - X * .6), Z, unit(Z + X * .6)], 1)[:, None] * np.ones((1, seg + 1, 1, 1)); U = np.stack(np.broadcast_arrays(np.array([-1., 0, 1])[None, None], t[None, :, None] * np.ones((n, 1, 1))), -1)
        q = np.array([v for j in range(seg) for i in (0, 1) for a in [j * 3 + i] for v in ((a, a + 1, a + 4), (a, a + 4, a + 3))]); m = 3 * (seg + 1); F = (q[None] + (np.arange(n) * m)[:, None, None]).reshape(-1, 3); s.add(P.reshape(-1, 3), N.reshape(-1, 3), U.reshape(-1, 2), np.repeat(C, m, 0), s.BLADE, F)

    def petal(s, p, d, up, L, W, col, col2=None, curl=.6, cup=.5, ny=4):
        X, Y, Z = (np.asarray(v, float) for v in ortho(d, up)); t = np.linspace(0, 1, ny + 1); q = np.array([-1., 0, 1]); T, Q = np.meshgrid(t, q, indexing="ij"); w = np.interp(t, [0, .35, .7, 1], [.25, .85, 1, .35])[:, None] * W / 2; a = curl * T; R = L / max(curl, 1e-3); x = Q * w; z = -R * (1 - np.cos(a)) + cup * np.abs(x); G = np.asarray(p, float) + x[..., None] * X + (R * np.sin(a))[..., None] * Y + z[..., None] * Z
        N = unit(np.cross(np.gradient(G, axis=1), np.gradient(G, axis=0))); c = np.asarray(col, float); c2 = c if col2 is None else np.asarray(col2, float); C = (c + (c2 - c) * T[..., None]).reshape(-1, 3) * (1 + s.r.normal() * .08); s.add(G.reshape(-1, 3), N.reshape(-1, 3), np.stack([Q, T], -1).reshape(-1, 2), C, s.PETAL, [v for j in range(ny) for i in (0, 1) for b in [j * 3 + i] for v in ((b, b + 1, b + 4), (b, b + 4, b + 3))])

    def move(s, k0, M=None, off=(0, 0, 0)):
        """rotate / shift everything added since index k0 of the part list"""
        for a in s.a[k0:]:
            if M is not None: a[:, :3] = a[:, :3] @ M.T; a[:, 3:6] = a[:, 3:6] @ M.T
            a[:, :3] += off

    def arrays(s): return np.concatenate(s.a), np.concatenate(s.f)


def shade(A, front, view_n):
    """A = interpolated vertex rows (n, 13), front = seen from the top side -> colour, rough, translucency"""
    U, V, C, K, S = A[:, 6], A[:, 7], A[:, 8:11], np.round(A[:, 11]).astype(int), A[:, 12]; col = C.copy(); rough = np.full(len(A), .78); tr = np.full(len(A), .04)
    m = K == Twig.STEM; col[m] *= (.82 + .36 * vnoise(U[m] * 9 + S[m] * 91, V[m] * 60, 3))[:, None]
    m = K == Twig.BLADE; col[m] *= (1 + .18 * np.exp(-(U[m] / .35) ** 2) - .10 * V[m] * 0)[:, None]; rough[m] = .55; tr[m] = .55
    m = K == Twig.PETAL; col[m] *= (1 - .16 * np.exp(-(U[m] / .25) ** 2))[:, None]; rough[m] = .72; tr[m] = .9
    for k in LEAVES.values():
        m = K == k["id"]
        if not m.any(): continue
        u, v, s, c, f = U[m], V[m], S[m], C[m], front[m]; n1 = vnoise(u * 1.6 + s * 71, v * 3.2 + s * 33, 1); n2 = vnoise(u * 7 + s * 17, v * 15 + s * 51, 2); b = k["top"] + (k["top2"] - k["top"]) * np.clip(n1 * .75 + n2 * .35 - .05, 0, 1)[:, None]; b = np.where(f[:, None], b, k["under"] * (.9 + .2 * n2)[:, None])
        mid = np.exp(-(u / (k["mid"] * (1.5 - v))) ** 2) * (1 - .5 * v); ph = v * k["nv"] - np.abs(u) * k["slope"] * width(k, np.clip(v, .01, .99)); d = np.abs(ph - np.round(ph)); vein = np.exp(-(d / .13) ** 2) * k["vs"] * (1 - .6 * np.abs(u)); g = np.clip(mid * .8 + vein * .5, 0, 1)[:, None]
        b = b + (k["vein"] - b) * g; b = b * (1 - k["edge"] * np.abs(u) ** 5)[:, None]
        if k["spots"]: q = smoothstep(.74, .86, vnoise(u * 3 + s * 7, v * 6 + s * 91, 5)) * (s % .13 < .13 * k["spots"]) + smoothstep(.86, 1.0, v + .1 * n2) * (s % .07 < .07 * k["spots"]); b = b + (k["spotcol"] - b) * np.clip(q, 0, 1)[:, None] * .8
        col[m] = b * c; rough[m] = np.where(f, k["rough"] + .12 * (n2 - .5), k["rough"] + .22); tr[m] = k["trans"] * (1 - .45 * mid)
    return np.clip(col, 0, 1), np.clip(rough, .05, 1), np.clip(tr, 0, 1)


def bleed(rgb, w):
    """fill colour under transparent pixels from the nearest covered ones (push-pull)"""
    ch = rgb.shape[2]; size = lambda v, wh, m: cv2.resize(v, wh, interpolation=m).reshape(wh[1], wh[0], -1); lv = [(rgb * w[..., None], w[..., None])]
    while min(lv[-1][1].shape[:2]) > 2: c, a = lv[-1]; wh = ((c.shape[1] + 1) // 2, (c.shape[0] + 1) // 2); lv.append((size(c, wh, cv2.INTER_AREA), size(a, wh, cv2.INTER_AREA)))
    c, a = lv[-1]; o = c / np.maximum(a, 1e-6)
    for c, a in lv[-2::-1]: u = size(o, (a.shape[1], a.shape[0]), cv2.INTER_LINEAR); k = np.clip(a * 4, 0, 1); o = np.where(k > 0, c / np.maximum(a, 1e-6) * k + u * (1 - k), u)
    return o.reshape(rgb.shape[0], rgb.shape[1], ch)


def photograph(T, ppm, win=None, ss=4, pad=.004, ao_dirs=96, ao_res=448, ao_albedo=.22, back=.35, soft=.35, rim=0.0, bump=1.0):
    """T = Twig -> dict of float pictures; win = (x0, y0, x1, y1) metres (default: bounds); back = floor of the occlusion; rim = how dark a leaf gets close under the edge of the one above it (light from the front only, so it shows in the sun too); bump = gain of the slopes in the normal picture"""
    A, F = T.arrays() if isinstance(T, Twig) else T; P = A[:, :3]
    if win is None: win = (P[:, 0].min() - pad, P[:, 1].min() - pad, P[:, 0].max() + pad, P[:, 1].max() + pad)
    x0, y0, x1, y1 = win; W, H = max(8, int(round((x1 - x0) * ppm))), max(8, int(round((y1 - y0) * ppm))); k = ppm * ss; S = np.column_stack([(P[:, 0] - x0) * k, (y1 - P[:, 1]) * k, P[:, 2] * k]); I, B, Z = zraster(W * ss, H * ss, S, F); hit = I >= 0; f = F[I[hit]]; b = B[hit]; w = np.column_stack([1 - b.sum(1), b]).astype(np.float32)
    A32 = A.astype(np.float32); a = A32[f[:, 0]] * w[:, :1] + A32[f[:, 1]] * w[:, 1:2] + A32[f[:, 2]] * w[:, 2:]; a[:, 11] = A32[f[:, 0], 11]; a[:, 12] = A32[f[:, 0], 12]; N = unit(a[:, 3:6]); front = N[:, 2] >= 0; N = np.where(front[:, None], N, -N); col, ro, tr = shade(a.astype(float), front, N)
    # occlusion at full pixel resolution (one position per pixel is enough)
    q = np.zeros((H * ss, W * ss), bool); q[ss // 2::ss, ss // 2::ss] = True; pick = q[hit]; o = occlusion(a[pick, :3], N[pick], P, F, ao_dirs, ao_res, .0012, .0008); yy, xx = np.nonzero(hit & q); wa = np.zeros((H, W), np.float32); wa[yy // ss, xx // ss] = 1
    def spread(v): g = np.ones((H, W), np.float32); g[yy // ss, xx // ss] = v; return bleed(g[..., None], wa)[..., 0]
    ao = spread(back + (1 - back) * o); near = 1 - rim * (1 - spread(occlusion(a[pick, :3], np.broadcast_to(UP, N[pick].shape), P, F, ao_dirs // 2, ao_res, .0012, .0008, .55))) if rim else 1.0
    def down(v): g = np.zeros((H * ss, W * ss, v.shape[1]), np.float32); g[hit] = v; return cv2.resize(g, (W, H), interpolation=cv2.INTER_AREA).reshape(H, W, -1)
    cov = down(np.ones((len(a), 1)))[..., 0]; c = np.maximum(cov, 1e-6)[..., None]; rgb = down(col) / c; n = down(N) / c; rt = down(np.column_stack([ro, tr])) / c; m = np.clip(cov * 8, 0, 1); ao = np.clip(ao, 0, 1); rgb = bleed(rgb, m) * ((1 - ao_albedo * (1 - ao)) * near)[..., None]; n = unit(bleed(n, m) * (bump, bump, 1)); rt = bleed(rt, m)
    if soft: cov = np.clip(cov * (1 - soft) + cv2.GaussianBlur(cov, (0, 0), .8) * soft, 0, 1)
    return dict(rgb=rgb.astype(np.float32), a=cov.astype(np.float32), n=n.astype(np.float32), ao=ao.astype(np.float32), r=rt[..., 0], t=rt[..., 1], win=np.array(win, float))


def save(name, c):
    q = lambda v: (np.clip(v, 0, 1) * 255 + .5).astype(np.uint8); np.savez(CELL / f"{name}.npz", rgb=q(lin2srgb(c["rgb"])), a=q(c["a"]), n=q(c["n"] * .5 + .5), ao=q(c["ao"]), r=q(c["r"]), t=q(c["t"]), win=c["win"]); h, w = c["a"].shape; print(f"{name}: {w}x{h} px, {c['win'].round(3).tolist()} m, cover {(c['a'] > .5).mean():.2f}, colour {np.average(c['rgb'], axis=(0, 1), weights=c['a']).round(3).tolist()}", flush=True)
