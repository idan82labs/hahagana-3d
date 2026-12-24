"""Quick software preview of tree meshes (no browser): visibility buffer with cut-out, sun with shadow map, sky light x occlusion, translucent leaves.
usage: python3 look.py out.jpg [clay|ao|albedo|normal|wind] asset[:lod] …        assets = names in species.py (cache/glb/*.npz)"""
import math, sys
import cv2
import numpy as np
from common import *
from atlas import ATL, SETS, lay
from treekit import CE

_atl = {}
BARK = {"bark_brown": "#6f5c46", "bark_grey": "#8f887b", "bark_palm": "#8a775d", "bark_eucalyptus": "#c9bda6", "wood_stake": "#b59a6e", "rubber_black": "#1c1c1c", "palm_petiole": "#827c46"}
ALIAS = {"bark_olive": ("bark_brown", "#c9c4bb"), "bark_pine": ("bark_brown", "#f5d2ba"), "bark_cypress": ("bark_brown", "#fff6ea")}                  # materials that tint another set
TR = {}


def atlas(kind="near"):
    if kind not in _atl: z = np.load(ATL / f"{SETS[kind]['name']}.npz"); _atl[kind] = {k: z[k] for k in z.files} | {"lay": lay(kind), "alpha": np.ascontiguousarray(z["albedo"][..., 3])}
    return _atl[kind]


def flat(meshes, kind="near", off=(0, 0, 0)):
    """{material: Mesh | (a, f)} -> one array: P N U C W kind, faces, per-triangle leaf flag, material index"""
    L = atlas(kind)["lay"]; W, H = L["size"]; A, F, fl, mi, n = [], [], [], [], 0; mats = sorted(meshes)
    for i, m in enumerate(mats):
        a, f = meshes[m].done() if hasattr(meshes[m], "done") else meshes[m]; a = a.copy(); id_ = np.round(a[:, 14]).astype(int); fol = id_[0] >= 0
        if fol: R = np.array([L["cells"][c]["rect"] if c in L["cells"] else (0, 0, 1, 1) for c in CE.ids], float)[id_]; a[:, 6] = (R[:, 0] + a[:, 6] * R[:, 2]) / W; a[:, 7] = 1 - (R[:, 1] + (1 - a[:, 7]) * R[:, 3]) / H
        a[:, :3] += off; A.append(a); F.append(f + n); fl.append(np.full(len(f), fol)); mi.append(np.full(len(f), i)); n += len(a)
    return np.concatenate(A), np.concatenate(F), np.concatenate(fl), np.concatenate(mi), mats


def direct(M):
    """like flat() for rows that already have atlas uv (treekit.read_glb)"""
    A, F, fl, mi, n = [], [], [], [], 0; mats = sorted(M)
    for i, m in enumerate(mats): a, f = M[m]; A.append(a); F.append(f + n); fl.append(np.full(len(f), a[0, 14] >= 0)); mi.append(np.full(len(f), i)); n += len(a)
    return np.concatenate(A), np.concatenate(F), np.concatenate(fl), np.concatenate(mi), mats


def ground(size=60, z=0.0, n=90):
    g = np.linspace(-1, 1, n + 1); g = np.sign(g) * np.abs(g) ** 1.8 * size; X, Y = np.meshgrid(g, g); a = np.zeros(((n + 1) ** 2, 15)); a[:, 0], a[:, 1], a[:, 2] = X.ravel(), Y.ravel(), z; a[:, 5] = 1; a[:, 6:8] = a[:, :2]; a[:, 8:12] = 1; a[:, 14] = -1; j, i = np.meshgrid(np.arange(n), np.arange(n), indexing="ij"); b = (j * (n + 1) + i).ravel(); return a, np.concatenate([np.stack([b, b + 1, b + n + 2], 1), np.stack([b, b + n + 2, b + n + 1], 1)])


def envbrdf(x, r):
    """split-sum terms of GGX, the fit of src/render/glsl/brdf.glsl.js"""
    a = r * r; y, b, c = x * x, a * a, a * r; n = .945802 - 2.08773 * x - 90.3627 * a - 862.474 * x * a + 434.113 * y + 510.708 * c - 825.795 * y * a + 2406.25 * x * c - 295.084 * b - 1407.26 * x * b + 338.887 * y * b; d = 1 - 3.16406 * x - 92.6581 * a - 748.26 * x * a + 434.384 * y + 517.537 * c - 886.682 * y * a + 2154.95 * x * c - 295.398 * b - 873.289 * x * b + 485.231 * y * b
    m = .931705 - 2.17168 * x + 4.78968 * a - 10.8761 * x * a + 1.24158 * y - 2.20575 * b + 6.2837 * y * a + 4.7335 * x * b - 2.68501 * y * b; e = 1 + .254455 * x + 19.0502 * a - 68.733 * x * a + 15.386 * y + 72.2423 * b + 83.4224 * y * a + 407.699 * x * b - 489.953 * y * b; B = np.clip(m / e, 0, 1); return np.maximum(np.clip(n / d, .02, 1) - B, 0), B


def camera(eye, look, fov, W, H):
    eye, look = np.asarray(eye, float), np.asarray(look, float); f = unit(look - eye); r = unit(np.cross(f, UP)) if abs(f[2]) < .999 else np.array([1., 0, 0]); u = np.cross(r, f); k = H / 2 / math.tan(math.radians(fov) / 2)
    def proj(P): q = P - eye; z = q @ f; w = 1 / np.maximum(z, .05); return np.stack([W / 2 + q @ r * k * w, H / 2 - q @ u * k * w, np.where(z > .05, w, -1e9)], 1), z
    return proj, eye


def casts(A, F, fl, mi, mats, L, P, shadow, at):
    """sun shadow map: share of light at the points P"""
    X, _, Y_ = ortho(L, UP); q = np.stack([A[:, :3] @ X, A[:, :3] @ np.cross(L, X), A[:, :3] @ L], 1); lf = np.unique(F[mi != (mats.index("ground") if "ground" in mats else -1)]); lo, hi = q[lf].min(0), q[lf].max(0); k = (shadow - 8) / max(hi[0] - lo[0], hi[1] - lo[1]); q2 = np.stack([(q[:, 0] - lo[0]) * k + 4, (q[:, 1] - lo[1]) * k + 4, q[:, 2]], 1); g = mi != (mats.index("ground") if "ground" in mats else -1); zs = zraster(shadow, shadow, q2, F[g], A[:, 6:8], at["alpha"], fl[g])[2]; pl = np.stack([P @ X, P @ np.cross(L, X), P @ L], 1); sx, sy = (pl[:, 0] - lo[0]) * k + 4, (pl[:, 1] - lo[1]) * k + 4; sh = np.zeros(len(P))
    for dx, dy in ((-.7, -.4), (.4, -.7), (.7, .4), (-.4, .7), (0, 0)): xx, yy = (sx + dx * 1.6).astype(int), (sy + dy * 1.6).astype(int); o = (xx >= 0) & (yy >= 0) & (xx < shadow) & (yy < shadow); v = np.ones(len(P)); v[o] = zs[yy[o], xx[o]] < pl[o, 2] + .05; sh += v / 5
    return sh


def shade(scene, cam, look, fov=40, W=900, H=900, sun=(.45, -.62, .64), mode="", ss=2, kind="near", sky=.62, power=3.6, shadow=2048, bg=True, barktex=None, raw=False, cast=True):
    A, F, fl, mi, mats = scene; at = atlas(kind); proj, eye = camera(cam, look, fov, W * ss, H * ss); S, dep = proj(A[:, :3]); ok = (dep[F] > .06).all(1); F, fl, mi = F[ok], fl[ok], mi[ok]; I, B, Z = zraster(W * ss, H * ss, S, F, A[:, 6:8], at["alpha"], fl); hit = I >= 0; t = I[hit]; b = B[hit]; f = F[t]; w = 1 / dep[f]; b = np.column_stack([1 - b.sum(1), b]) * w; b = (b / b.sum(1, keepdims=True)).astype(np.float32)
    A32 = A.astype(np.float32); a = A32[f[:, 0]] * b[:, :1] + A32[f[:, 1]] * b[:, 1:2] + A32[f[:, 2]] * b[:, 2:]; P = a[:, :3]; N = unit(a[:, 3:6]); G = np.cross(A[f[:, 1], :3] - A[f[:, 0], :3], A[f[:, 2], :3] - A[f[:, 0], :3]); V = unit(eye - P); back = (G * V).sum(1) < 0; N = np.where(back[:, None], -N, N); leaf = fl[t]; alb = np.ones((len(t), 3)); tr = np.zeros(len(t)); ro = np.full(len(t), .9); f0 = np.full(len(t), .03); aoT = np.ones(len(t))
    H_, W_ = at["alpha"].shape; x = np.clip((a[:, 6] * W_).astype(int), 0, W_ - 1); y = np.clip(((1 - a[:, 7]) * H_).astype(int), 0, H_ - 1); q = leaf; T = srgb2lin(at["albedo"][y[q], x[q], :3] / 255.); alb[q] = T; m = at["arh"][y[q], x[q]] / 255.; aoT[q] = m[:, 0]; ro[q] = m[:, 1]; tr[q] = m[:, 2]
    n = at["normal"][y[q], x[q]] / 127.5 - 1; g = unit(G[q]) * np.where(back[q], -1, 1)[:, None]; e1 = (A[f[q, 1], :3] - A[f[q, 0], :3]); e2 = (A[f[q, 2], :3] - A[f[q, 0], :3]); d1 = A[f[q, 1], 6:8] - A[f[q, 0], 6:8]; d2 = A[f[q, 2], 6:8] - A[f[q, 0], 6:8]; det = d1[:, 0] * d2[:, 1] - d1[:, 1] * d2[:, 0]; det = np.where(np.abs(det) < 1e-14, 1e-14, det)[:, None]; tu = unit((e1 * d2[:, 1:] - e2 * d1[:, 1:]) / det); tv = unit((e2 * d1[:, :1] - e1 * d2[:, :1]) / det); nz = np.maximum(n[:, 2:], .12); N[q] = unit(N[q] - 0 * g + .9 * (n[:, :1] * tu + n[:, 1:2] * tv) / nz)
    for i, k in enumerate(mats):
        if k in LEAF: alb[(mi[t] == i) & leaf] *= LEAF[k]
        if k in LEAFMAT: q = (mi[t] == i) & leaf; ro[q] *= 2 * LEAFMAT[k][0]; tr[q] *= LEAFMAT[k][1]; f0[q] = .08 * LEAFMAT[k][2]
        s = (mi[t] == i) & ~leaf
        if s.any(): alb[s] = hexlin(BARK.get(k, "#8d8d86")) if not k.startswith("ground") else hexlin("#8f8c80")
        if s.any() and barktex and k in barktex: X = barktex[k]; h = X["rgb"].shape[0]; tl = X.get("tile", 1.0); xx = (a[s, 6] / tl * h).astype(int) % h; yy = (-a[s, 7] / tl * h).astype(int) % h; alb[s] = X["rgb"][yy, xx]; nn = X["n"][yy, xx]; fs = f[s]; e1 = A[fs[:, 1], :3] - A[fs[:, 0], :3]; e2 = A[fs[:, 2], :3] - A[fs[:, 0], :3]; d1 = A[fs[:, 1], 6:8] - A[fs[:, 0], 6:8]; d2 = A[fs[:, 2], 6:8] - A[fs[:, 0], 6:8]; det = d1[:, 0] * d2[:, 1] - d1[:, 1] * d2[:, 0]; det = np.where(np.abs(det) < 1e-12, 1e-12, det)[:, None]; tu = unit((e1 * d2[:, 1:] - e2 * d1[:, 1:]) / det); tv = unit((e2 * d1[:, :1] - e1 * d2[:, :1]) / det); N[s] = unit(N[s] + (nn[:, :1] * tu + nn[:, 1:2] * tv) / np.maximum(nn[:, 2:], .2)); aoT[s] = X["ao"][yy, xx]
    alb = alb * a[:, 8:11]; ao = a[:, 11] * aoT; L = unit(np.array(sun, float))
    if mode == "albedo": c = alb
    elif mode == "ao": c = np.repeat(ao[:, None], 3, 1) ** 2.2
    elif mode == "normal": c = (N * .5 + .5) ** 2.2
    elif mode == "vn": c = (unit(a[:, 3:6]) * .5 + .5) ** 2.2
    elif mode == "wind": c = np.column_stack([a[:, 12], a[:, 13], np.zeros(len(a))])
    else:
        sh = casts(A, F, fl, mi, mats, L, P, shadow, at) if cast else np.ones(len(P))
        if mode == "clay": alb = np.full_like(alb, .5); tr = tr * 0
        # the same terms as src/render/glsl (brdf, uber_light): normals of back faces are turned, grazing views count as such, the lobe leans towards the normal
        dome = lambda D: (np.array([.42, .56, .82]) * (D[:, 2:] * .5 + .5) + np.array([.24, .21, .17]) * (.5 - D[:, 2:] * .5)) * sky; ro = np.clip(ro, .15, 1); al = ro * ro; nl = (N * L).sum(1); np_ = np.maximum(nl, 0); nv = np.clip((N * V).sum(1), .001, 1); f90 = np.clip(50 * f0, 0, 1); h = unit(L + V); nh = np.maximum((N * h).sum(1), 0)
        es, eb = envbrdf(nv, ro); Fr = (f0 * es + f90 * eb)[:, None]; q = 1 - ro; q = (q * (np.sqrt(q) + ro))[:, None]; R = unit(N * (1 - q) + (2 * (N * V).sum(1)[:, None] * N - V) * q); amb2 = dome(R) * Fr * (np.clip(1 + (R * N).sum(1), 0, 1) ** 2 * ao)[:, None]
        sp = al * al / (np.pi * ((nh * al * al - nh) * nh + 1) ** 2) * .5 / np.maximum(np_ * np.sqrt(nv * nv * (1 - al * al) + al * al) + nv * np.sqrt(np_ * np_ * (1 - al * al) + al * al), 1e-5) * (f0 + (f90 - f0) * (1 - np.clip((V * h).sum(1), 0, 1)) ** 5) * np_
        th = tr[:, None] * np.maximum(alb, .001) ** .72 * np.array([1.05, 1.1, .55]); c = alb * (1 - Fr) * dome(N) * ao[:, None] + amb2 + (alb * (1 - Fr) / np.pi * np_[:, None] + sp[:, None] + th / np.pi * (np.clip(.25 - .75 * nl, 0, 1) + .9 * np.clip(-(V * L).sum(1), 0, 1) ** 6)[:, None]) * sh[:, None] * power * np.array([1, .93, .82]) + th * .7 * dome(-N) * ao[:, None]
    if raw: g = np.zeros((H * ss, W * ss, 4), np.float32); g[hit] = np.column_stack([c, np.ones(len(c))]); return cv2.resize(g, (W, H), interpolation=cv2.INTER_AREA)
    o = np.zeros((H * ss, W * ss, 3), np.float32); yy = np.linspace(0, 1, H * ss)[:, None, None]; o[:] = (np.array([.30, .47, .78]) * (1 - yy) + np.array([.74, .83, .92]) * yy) if not mode or mode == "clay" else .25; o[hit] = c; o = cv2.resize(o, (W, H), interpolation=cv2.INTER_AREA)
    if not mode or mode == "clay": o = o * 1.35; o = o * (2.51 * o + .03) / (o * (2.43 * o + .59) + .14)
    return (np.clip(lin2srgb(o), 0, 1) * 255 + .5).astype(np.uint8)[..., ::-1]


def merged(*parts):
    """several flat() results -> one scene (same materials list)"""
    mats = sorted({m for p in parts for m in p[4]}); A, F, fl, mi, n = [], [], [], [], 0
    for a, f, l, m, k in parts: A.append(a); F.append(f + n); fl.append(l); mi.append(np.array([mats.index(x) for x in k])[m]); n += len(a)
    return np.concatenate(A), np.concatenate(F), np.concatenate(fl), np.concatenate(mi), mats


def barks():
    o = {}
    for f in (CACHE / "bark").glob("*.npz"): z = np.load(f); o[f.stem] = dict(rgb=z["rgb"].astype(np.float32), n=z["n"].astype(np.float32), ao=z["ao"].astype(np.float32), tile=float(z["tile"]))
    for k, (b, c) in ALIAS.items(): o[k] = o[b] | {"rgb": (o[b]["rgb"] * hexlin(c)).astype(np.float32)}
    return o


def weigh(meshes, h, d, px=72, az=(20, 140, 260), sun=(.45, -.62, .64)):
    """how a tree looks from afar: mean light of its covered part (linear rgb) and covered area (m2), over four sides"""
    sc = flat(meshes); r = max(h * .62, d * .72); D = r / math.tan(math.radians(6)); t = np.zeros(4)
    for a in az: a = math.radians(a); g = shade(sc, (D * math.cos(a), D * math.sin(a), h * .5 + D * .08), (0, 0, h * .5), 12, px, px, sun, ss=4, shadow=256, raw=True); t += g.sum((0, 1))
    return t[:3] / t[3], t[3] / len(az) * (2 * r / px) ** 2


def views(meshes, size, shots=None, W=640, H=820, mode="", kind="near", pick="0123", **k):
    """default: front, side, close-up, from above"""
    g = ground(); sc = merged(flat(meshes, kind), (g[0], g[1], np.zeros(len(g[1]), bool), np.zeros(len(g[1]), int), ["ground"])); h, d = size; bt = barks(); r = max(h * .62, d * .72); D = r / math.tan(math.radians(17)); o = []
    for s in shots or [q for i, q in enumerate([((D * .77, -D * .64, h * .25 + 1), (0, 0, h * .47), 34), ((-D * .5, -D * .87, h * .25 + 1), (0, 0, h * .47), 34), ((max(d * .9, 2.8), -max(d * .75, 2.2), 1.6), (0, 0, h * .42), 60), ((D * .55, D * .5, h * 1.5), (0, 0, h * .5), 36)]) if str(i) in pick]: o.append(shade(sc, *s, W=W, H=H, mode=mode, kind=kind, barktex=bt, **k))
    return np.concatenate(o, 1)


def sheet(T, name, H=520, short=False):
    """review picture of one tree: front, side, under the crown, trunk at 1.5 m; below LOD0..2 at the size where they change (short: front, crown and trunk only)"""
    h, d = T["size"]; g = ground(); G = (g[0], g[1], np.zeros(len(g[1]), bool), np.zeros(len(g[1]), int), ["ground"]); bt = barks(); S = [merged(flat(l), G) for l in T["lods"]]; r = max(h * .60, d * .66); D = r / math.tan(math.radians(17)); u = np.array([.77, -.64]); W = int(H * .78); e = d / 2 + 1.5
    V = [((D * .77, -D * .64, h * .25 + 1), (0, 0, h * .48), 34), ((-D * .5, -D * .87, h * .25 + 1), (0, 0, h * .48), 34), ((*(u * e), 1.65), (*(u * d * .15), max(1.75, h * .36)), 58), ((*(np.array([-.35, -.94]) * 1.7), 1.5 if h > 6 else .7), (0, 0, .75 if h > 6 else .45), 50)]
    if short: return np.concatenate([shade(S[0], *V[k], W, H, barktex=bt, ss=2) for k in (0, 2, 3)], 1)
    a = [shade(S[0], *v, W, H, barktex=bt) for v in V]; b = []
    for i, px in ((0, 230), (1, 230), (1, 60), (2, 60)): q = shade(S[i], (D * 4 * .77, -D * 4 * .64, h * .25 + 6), (0, 0, h * .48), 2 * math.degrees(math.atan(math.tan(math.radians(17)) / 4)), int(px * .78), px, barktex=bt); b.append(cv2.resize(q, (W, 230 * W // 180), interpolation=cv2.INTER_NEAREST if px < 100 else cv2.INTER_CUBIC)[: 230 * W // 180])
    P = np.concatenate([np.concatenate(a, 1), np.concatenate(b, 1)]); cv2.putText(P, f"{name}  {[sum(m.tris for m in l.values()) for l in T['lods']]}  {T.get('match')}", (8, 18), cv2.FONT_HERSHEY_SIMPLEX, .42, (20, 20, 20), 1, cv2.LINE_AA); return P
