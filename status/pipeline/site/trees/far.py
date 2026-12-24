"""Distance trees: portraits of LOD0 from three sides and from above -> atlas_trees_far, crossed cards with at most 16 triangles -> assets/plants/trees_far.glb.
The light of the crown lives in the normals: a round share in the corners of the cards, the rest in the normal map, so a card shades like the tree it shows; meant to be drawn without sun shadow."""
import math
import cv2
import numpy as np
from common import *
from atlas import ATL, SETS, lay
from treekit import CE, Mesh, read_glb, write_glb
from twigkit import bleed

BARKS = {"bark_brown": (.205, .150, .105), "bark_grey": (.262, .235, .188), "bark_palm": (.285, .235, .172), "bark_eucalyptus": (.47, .415, .335), "bark_olive": (.212, .169, .130), "bark_pine": (.198, .113, .064), "bark_cypress": (.217, .160, .108), "palm_petiole": (.223, .202, .061), "wood_stake": (.376, .254, .125), "rubber_black": (.01, .01, .01)}
AZ = (0., 60., 120.)
MESH = CACHE / "farmesh"; MESH.mkdir(exist_ok=True)
# pictures that cross each other fill the gaps of an open crown: share of their cover that keeps the distance tree as open as LOD0 (measured on the finished trees, the tree 50 pixels high)
OPEN = {"date_palm_a": .84, "date_palm_b": .79, "canary_palm_a": .87, "queen_palm_a": .81, "washingtonia_a": .91, "pine_aleppo_a": .80, "jacaranda_a": .905, "blossom_pink_a": .91, "street_young_a": .91, "eucalyptus_a": .906, "eucalyptus_b": .88}


def thinner(a, share):
    """cover with less weight on the texels that are only partly leaf; what is opaque stays opaque"""
    lo, hi = 1., 5.
    for _ in range(16): p = (lo + hi) / 2; lo, hi = (p, hi) if (a ** p).mean() > share * a.mean() else (lo, p)
    return a ** p


def scene(n):
    """LOD0 of a tree: vertex rows (atlas uv resolved), faces, leaf flag, base colour per triangle, factors for the light through the leaves: 1 in the atlas = a leaf that lets T0 through.  The material tree_far lets less through (common.LEAFMAT), as these cards get no shadow of their own crown; with .33 front and back differ like those of LOD2"""
    z = np.load(GLB / f"{n}.npz"); L = lay()["cells"]; W, H = lay()["size"]; ids = [str(i) for i in z["ids"]]; A, F, fl, col, rt, k = [], [], [], [], [], 0; T0 = .5
    for m in sorted({q.split("|")[0] for q in z.files if "|" in q}):
        a, f = z[f"{m}|a"].astype(float).copy(), z[f"{m}|f"]; id_ = np.round(a[:, 14]).astype(int); leaf = id_[0] >= 0
        if leaf: R = np.array([L[c]["rect"] if c in L else (0, 0, 1, 1) for c in ids], float)[id_]; a[:, 6] = (R[:, 0] + a[:, 6] * R[:, 2]) / W; a[:, 7] = 1 - (R[:, 1] + (1 - a[:, 7]) * R[:, 3]) / H
        if leaf: a[:, 8:11] *= LEAF.get(m, (1, 1, 1))
        A.append(a); F.append(f + k); fl.append(np.full(len(f), leaf)); col.append(np.tile(BARKS.get(m, (.3, .3, .3)), (len(f), 1))); rt.append(np.full(len(f), LEAFMAT[m][1] / T0 if leaf else 0.)); k += len(a)
    return np.concatenate(A), np.concatenate(F), np.concatenate(fl), np.concatenate(col), np.concatenate(rt)


_at = {}
def near():
    if not _at: z = np.load(ATL / "atlas_trees.npz"); _at.update(rgb=z["albedo"][..., :3], a=np.ascontiguousarray(z["albedo"][..., 3]), arh=z["arh"])
    return _at


def portrait(S, X, Y, Z, win, ppm, ss=4):
    """orthographic picture along -Z: colour, cover, normal in card axes, occlusion, roughness, translucency"""
    A, F, fl, col, rt = S; at = near(); x0, y0, x1, y1 = win; W, H = int(round((x1 - x0) * ppm)), int(round((y1 - y0) * ppm)); k = ppm * ss; P = np.column_stack([(A[:, :3] @ X - x0) * k, (y1 - A[:, :3] @ Y) * k, A[:, :3] @ Z * k]); I, B, _ = zraster(W * ss, H * ss, P, F, A[:, 6:8], at["a"], fl); hit = I >= 0; t = I[hit]; f = F[t]; b = B[hit]; b = np.column_stack([1 - b.sum(1), b]); a = A[f[:, 0]] * b[:, :1] + A[f[:, 1]] * b[:, 1:2] + A[f[:, 2]] * b[:, 2:]
    h, w = at["a"].shape; u, v = np.clip((a[:, 6] * w).astype(int), 0, w - 1), np.clip(((1 - a[:, 7]) * h).astype(int), 0, h - 1); leaf = fl[t][:, None]; rgb = np.where(leaf, srgb2lin(at["rgb"][v, u] / 255.), col[t]) * a[:, 8:11]; m = at["arh"][v, u] / 255.; ao = a[:, 11] * np.where(leaf[:, 0], m[:, 0], 1); ro = np.full(len(a), .5); tr = np.clip(np.where(leaf[:, 0], m[:, 2], 0) * rt[t], 0, 1)
    N = unit(a[:, 3:6]); n = np.stack([N @ X, N @ Y, N @ Z], 1); n[:, 2] = np.where(n[:, 2] < 0, -n[:, 2] * .3, n[:, 2]); n[:, 2] = np.maximum(n[:, 2], .15); n = unit(n)
    def down(q): g = np.zeros((H * ss, W * ss, q.shape[1]), np.float32); g[hit] = q; return cv2.resize(g, (W, H), interpolation=cv2.INTER_AREA).reshape(H, W, -1)
    cov = down(np.ones((len(a), 1)))[..., 0]; c = np.maximum(cov, 1e-6)[..., None]; q = np.clip(cov * 8, 0, 1); o = {k_: bleed((down(v_) / c), q) for k_, v_ in dict(rgb=rgb, n=n, m=np.column_stack([ao, ro, tr])).items()}
    return dict(rgb=np.clip(o["rgb"], 0, 1), a=cov, n=unit(o["n"]), ao=o["m"][..., 0], r=o["m"][..., 1], t=o["m"][..., 2], win=np.array(win, float))


def crown(S): A, F, fl = S[:3]; P = A[np.unique(F[fl]), :3]; lo, hi = np.percentile(P, 2, 0), np.percentile(P, 98, 0); return (lo + hi) / 2, np.maximum((hi - lo) / 2, .3)


def corner(P, X, Y, Z, cc, cr, up):
    """normal at a card corner: half card, half round crown (never below the horizon at the foot)"""
    o = (P - cc) / cr; o[:, 2] = np.maximum(o[:, 2], -.35); o = o * 1.; q = o - Z * (o @ Z)[:, None]; q = q / np.maximum(np.linalg.norm(q, axis=1, keepdims=True), 1) ; return unit(Z * .75 + q * .62 + UP * (.12 if not up else 0))


def make(n, area=33000):
    S = scene(n); A = S[0]; cc, cr = crown(S); H = A[S[1].ravel(), 2].max(); V = []
    for i, az in enumerate(AZ): a = math.radians(az); X = np.array([math.cos(a), math.sin(a), 0]); Z = np.array([X[1], -X[0], 0]); V.append((f"{n}_v{i}", X, UP, Z))
    V.append((f"{n}_v3", np.array([1., 0, 0]), np.array([0, 1., 0]), UP)); C = []
    for name, X, Y, Z in V:
        x, y = A[S[1].ravel(), :3] @ X, A[S[1].ravel(), :3] @ Y; top = Z is UP; win = (x.min(), max(y.min(), 0) if not top else y.min(), x.max(), y.max()); ppm = min(64, math.sqrt(area * (.7 if top else 1) / ((win[2] - win[0]) * (win[3] - win[1])))); c = portrait(S, X, Y, Z, win, ppm); q = c["a"] > .35; ys, xs = np.nonzero(q); h, w = q.shape                # crop to the opaque part
        x0, x1, y0, y1 = max(0, xs.min() - 2), min(w, xs.max() + 3), max(0, ys.min() - 2), min(h, ys.max() + 3); c = {k: (v[y0:y1, x0:x1] if k != "win" else v) for k, v in c.items()}; c["win"] = np.array([win[0] + x0 / ppm, win[3] - y1 / ppm, win[0] + x1 / ppm, win[3] - y0 / ppm]); C.append((name, X, Y, Z, c))
    for name, X, Y, Z, c in C:
        q8 = lambda v: (np.clip(v, 0, 1) * 255 + .5).astype(np.uint8); np.savez(FAR / f"{name}.npz", rgb=q8(lin2srgb(c["rgb"])), a=q8(c["a"]), n=q8(c["n"] * .5 + .5), ao=q8(c["ao"]), r=q8(c["r"]), t=q8(c["t"]), win=c["win"]); CE.c.pop(name, None)
    M = Mesh()
    for name, X, Y, Z, c in C:                                                                              # cards, then the normal map keeps what the corners do not say
        top = Z is UP; lv = [None] if not top else ([cc[2] + .15 * cr[2]] if cr[2] < cr[0] * .5 else [cc[2] - .25 * cr[2], cc[2] + .42 * cr[2]]); y, xl, xr = CE.outline(name, 2 if not top else 1); w = c["win"]; Q = np.stack([np.stack([xl, y], 1), np.stack([xr, y], 1)], 1).reshape(-1, 2); F = [t for j in range(len(y) - 1) for b in [2 * j] for t in ((b, b + 1, b + 3), (b, b + 3, b + 2))]; U = np.stack([(Q[:, 0] - w[0]) / (w[2] - w[0]), (Q[:, 1] - w[1]) / (w[3] - w[1])], 1)
        for k, z in enumerate(lv): P = X * Q[:, :1] + Y * Q[:, 1:] + (0 if z is None else UP * z); f = 1 if not top else (.60 if k else .84); P = P if f == 1 else cc * (1, 1, 0) + (P - cc * (1, 1, 0)) * (f, f, 1); N = corner(P, X, Y, Z, cc, cr, top); M.add(P, N, U, (1, 1, 1, 1), np.column_stack([np.clip(P[:, 2] / H, 0, 1) ** 1.6 * .5, np.full(len(P), .3)]), F, CE[name]["id"])
        h_, w_ = c["a"].shape; Nv = corner(X * Q[:, :1] + Y * Q[:, 1:] + (UP * lv[0] if top else 0), X, Y, Z, cc, cr, top); nv = np.stack([Nv @ X, Nv @ Y, Nv @ Z], 1); I, B, _ = zraster(w_, h_, np.column_stack([U[:, 0] * w_, (1 - U[:, 1]) * h_, np.zeros(len(U))]), np.array(F)); g = np.array(F)[np.maximum(I, 0)]; v = nv[g[..., 0]] * (1 - B.sum(-1))[..., None] + nv[g[..., 1]] * B[..., :1] + nv[g[..., 2]] * B[..., 1:]; v = np.where((I >= 0)[..., None], unit(v), (0, 0, 1)); t = c["n"]; s = v[..., 2] / np.maximum(t[..., 2], .15); d = np.stack([s * t[..., 0] - v[..., 0], s * t[..., 1] - v[..., 1]], -1) / .9; d = d * np.minimum(1, 2.4 / np.maximum(np.linalg.norm(d, axis=-1), 1e-6))[..., None]; nm = unit(np.dstack([d, np.ones(d.shape[:2])]))
        z = dict(np.load(FAR / f"{name}.npz")); z["n"] = (nm * 127.5 + 128).clip(0, 255).astype(np.uint8)
        if n in OPEN: z["a"] = q8(thinner(z["a"] / 255., OPEN[n]))
        np.savez(FAR / f"{name}.npz", **z)
    return M


def keep(n, M):
    """card mesh -> cache; the GLB can only be written when the layout of the far atlas is known"""
    a, f = M.done(); np.savez(MESH / f"{n}.npz", a=a, f=f, cells=np.array([CE.ids[i] for i in np.round(a[:, 14]).astype(int)]))


def tone(n, M):
    """colour factor (rgb) for the distance cards of a tree: mean light of its LOD2 over four sides.  The cards get no sun shadow (they stand in the middle of the crown, its own shadow would fall on them), so the share of the crown that shades itself must be in their colour"""
    from look import direct, flat, shade
    a, b = direct(read_glb(ROOT / f"assets/plants/{n}.glb", 2)), flat({"tree_far": M}, "far"); P = a[0][:, :3]; h = P[:, 2].max(); d = 2 * np.hypot(P[:, 0], P[:, 1]).max(); r = max(h * .62, d * .62); D = r / math.tan(math.radians(6)); t = np.zeros((2, 4))
    for az, up in ((20, .08), (110, .40), (200, .08), (290, .40)):
        q = math.radians(az); cam = np.array([math.cos(q), math.sin(q), up]); cam = cam / np.linalg.norm(cam) * D + (0, 0, h * .5)
        for i, (S, k) in enumerate(((a, "near"), (b, "far"))): t[i] += shade(S, cam, (0, 0, h * .5), 12, 72, 72, ss=3, kind=k, shadow=256, raw=True, cast=not i).sum((0, 1))
    k = (t[0, :3] / t[0, 3]) / (t[1, :3] / t[1, 3]); g = float(k @ (.2126, .7152, .0722)); return np.clip(g * (k / g) ** .5, .35, 1.), t[1, 3] / t[0, 3]                 # half of the hue only: the trunk on the same card is not in the shade of leaves


def glb(ids):
    """one file with a node per tree: the fourth level of detail, same convention as assets/vehicles/far.glb"""
    L = []
    for n in ids: z = np.load(MESH / f"{n}.npz"); a = z["a"].copy(); a[:, 14] = [CE[c]["id"] for c in z["cells"]]; k, q = tone(n, (a, z["f"])); a[:, 8:11] *= k; print(f"{n}: tone {k.round(2).tolist()}, cover {q:.2f} of LOD2", flush=True); M = Mesh(); M.a, M.f, M.n = [a], [z["f"]], len(a); L.append({"tree_far": M})
    return write_glb(ROOT / "assets/plants/trees_far.glb", L, "far", roots=ids)[0]
