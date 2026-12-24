"""Distance level (LOD2, <= 120 triangles): the full plant is photographed from two sides and from above into reserved atlas cells, then rebuilt as
a simple body with these pictures and 3 crossed tight cards for the outline.  Grasses, strap-leaved plants, clipped forms, trailing plants and lawn use the ordinary cells instead.
usage: python3 lod2.py [id …]   (no ids = all whose shape changed; needs atlas.py compose first, run atlas.py compose again afterwards)"""
import sys
from kit import *
from views import HEAD, VIEWS

IMP = CACHE / "imp"; IMP.mkdir(exist_ok=True)


_maps = {}
def atlas_maps():
    """half size atlas, linear colour, premultiplied nowhere (alpha is tested, never blended)"""
    if not _maps:
        import cv2
        rd = lambda k: cv2.imread(str(CACHE / "atlas" / f"half_{k}.png"), cv2.IMREAD_UNCHANGED).astype(np.float32) / 255; a = rd("albedo"); _maps.update(alb=srgb2lin(a[..., [2, 1, 0]]), a=a[..., 3], n=rd("normal")[..., ::-1] * 2 - 1, q=rd("arh")[..., ::-1])
    return _maps


def photo(lod, view, win, px, ss=4, ao_mix=.75):
    """orthographic picture of a plant (z-buffer rasteriser, ss x ss samples per pixel). view = angle in degrees around z (0 = looking along +y) or 'top'
    -> linear colour, coverage, normal (picture x, y, towards the camera), (ao, rough, trans)"""
    import cv2
    if view == "top": M = np.eye(3)
    else: a = math.radians(view); s = np.array([math.cos(a), math.sin(a), 0]); M = np.stack([s, UP, np.cross(s, UP)])      # rows: picture x, picture y, towards the camera
    X0, Y0, X1, Y1 = win; W, H = px[0] * ss, px[1] * ss; T = atlas_maps(); th, tw = T["a"].shape; zb = np.full(W * H, -np.inf); out = np.zeros((W * H, 9), np.float32)
    for P, N, U, C, _, F in lod.values():
        Q = P @ M.T; sx = (Q[:, 0] - X0) / (X1 - X0) * W; sy = (Y1 - Q[:, 1]) / (Y1 - Y0) * H; x, y, z = sx[F], sy[F], Q[:, 2][F]; den = (x[:, 1] - x[:, 0]) * (y[:, 2] - y[:, 0]) - (x[:, 2] - x[:, 0]) * (y[:, 1] - y[:, 0]); ok = np.abs(den) > 1e-6
        # tangent frame of every triangle from its uv gradient
        E1, E2 = Q[F[:, 1]] - Q[F[:, 0]], Q[F[:, 2]] - Q[F[:, 0]]; d1, d2 = U[F[:, 1]] - U[F[:, 0]], U[F[:, 2]] - U[F[:, 0]]; r = d1[:, :1] * d2[:, 1:] - d2[:, :1] * d1[:, 1:]; r = np.where(np.abs(r) < 1e-14, 1e-14, r); Tg, Bt = unit_rows((E1 * d2[:, 1:] - E2 * d1[:, 1:]) / r), unit_rows((E2 * d1[:, :1] - E1 * d2[:, :1]) / r); Ng = unit_rows(np.cross(E1, E2)); Ng *= np.where(Ng[:, 2:] < 0, -1, 1)
        x0, y0 = np.floor(x.min(1)).astype(int), np.floor(y.min(1)).astype(int); w, h = np.ceil(x.max(1)).astype(int) - x0, np.ceil(y.max(1)).astype(int) - y0; g = lambda q: 2 ** np.ceil(np.log2(np.maximum(q, 2))).astype(int); gw, gh = g(w), g(h)
        for key in {(int(a), int(b)) for a, b in zip(gw[ok], gh[ok])}:
            t = np.where(ok & (gw == key[0]) & (gh == key[1]))[0]; step = max(1, 1500000 // (key[0] * key[1])); ox, oy = np.meshgrid(np.arange(key[0]), np.arange(key[1])); ox, oy = ox.ravel(), oy.ravel()
            for c in range(0, len(t), step):
                i = t[c:c + step]; X, Y = x0[i, None] + ox, y0[i, None] + oy; fx, fy = X + .5 - x[i, :1], Y + .5 - y[i, :1]; b1 = (fx * (y[i, 2:] - y[i, :1]) - (x[i, 2:] - x[i, :1]) * fy) / den[i, None]; b2 = ((x[i, 1:2] - x[i, :1]) * fy - fx * (y[i, 1:2] - y[i, :1])) / den[i, None]; k = (b1 >= 0) & (b2 >= 0) & (b1 + b2 <= 1) & (X >= 0) & (X < W) & (Y >= 0) & (Y < H); f, q = np.where(k); f = i[f]; b1, b2 = b1[k][:, None], b2[k][:, None]; b0 = 1 - b1 - b2; id = Y[k] * W + X[k]
                L = lambda v: v[F[f, 0]] * b0 + v[F[f, 1]] * b1 + v[F[f, 2]] * b2; uv = L(U); tx, ty = np.clip((uv[:, 0] * tw).astype(int), 0, tw - 1), np.clip(((1 - uv[:, 1]) * th).astype(int), 0, th - 1); k = T["a"][ty, tx] > .5; f, b0, b1, b2, id, tx, ty = f[k], b0[k], b1[k], b2[k], id[k], tx[k], ty[k]; d = (z[f, 0] * b0[:, 0] + z[f, 1] * b1[:, 0] + z[f, 2] * b2[:, 0])
                np.maximum.at(zb, id, d); k = d >= zb[id]; f, b0, b1, b2, id, tx, ty = f[k], b0[k], b1[k], b2[k], id[k], tx[k], ty[k]; c4 = L(C); n = T["n"][ty, tx]; n = Tg[f] * n[:, :1] + Bt[f] * n[:, 1:2] + Ng[f] * np.maximum(n[:, 2:], .05); q = T["q"][ty, tx]; out[id] = np.c_[T["alb"][ty, tx] * c4[:, :3] * (1 - ao_mix + ao_mix * c4[:, 3:]), n * np.where(n[:, 2:] < 0, -1, 1), np.ones(len(id)), q[:, 1:]]
    A = np.isfinite(zb).astype(np.float32).reshape(H, W); O = out.reshape(H, W, 9); rs = lambda v: cv2.resize(v, px, interpolation=cv2.INTER_AREA); c = rs(A); dv = np.maximum(c, 1e-4)[..., None]; f = lambda a, b: rs(O[..., a:b] * A[..., None]) / dv; return f(0, 3), c, f(3, 6), f(6, 9)


def d_fill(id):
    import outdoor, indoor
    return {**outdoor.PLANTS, **indoor.PLANTS}[id].get("fill")


def solid(A, k=None):
    """alpha for the test at .5 that keeps the covered area everywhere in the picture; airy plants a little less, because several cards add up"""
    from atlas import cover_gain
    e = [(np.flatnonzero(r)[-1] - np.flatnonzero(r)[0] + 1) for r in A > .3 if r.any()]; fill = float(A.sum()) / max(1, sum(e)); return np.clip(A * np.clip(cover_gain(A, A * (k or lerp(.70, 1.04, float(smoothstep(.40, .85, fill))))), .6, 6), 0, 1)


def views_of(id, lod, force=False):
    """photographs + windows -> IMP/<id>_*.npz"""
    from leaves import bleed
    fol = {k: v for k, v in lod.items() if k.startswith("fol_")}; P = np.concatenate([a[0] for a in fol.values()])
    for n, px in VIEWS.items():
        if not n.startswith(id + "_") or n[len(id) + 1:] not in ("s0", "s1", "t"): continue
        k = n[len(id) + 1:]; v = {"s0": 0, "s1": 90, "t": "top"}[k]
        if v == "top": X, Y = P[:, 0], P[:, 1]
        else: a = math.radians(v); X, Y = P[:, 0] * math.cos(a) + P[:, 1] * math.sin(a), P[:, 2]
        lo, hi = np.array([X.min(), Y.min() if v == "top" else max(0, Y.min()) if Y.min() > -.05 else Y.min()]), np.array([X.max(), Y.max()]); e = (hi - lo) * .01; lo, hi = lo - e * [1, v == "top"], hi + e; asp = px[0] / px[1]; w, h = hi - lo
        if w / h < asp: g = h * asp - w; lo[0] -= g / 2; hi[0] += g / 2
        else: hi[1] += w / asp - h
        stamp = zlib.crc32(b"".join(np.round(q, 4).astype(np.float32).tobytes() for m in fol.values() for q in (m[0], m[3])) + json.dumps([list(px), n]).encode()); old = IMP / f"{n}.npz"
        if not force and old.exists() and "stamp" in (z := np.load(old)) and int(z["stamp"]) == stamp: continue
        rgb, A, N, Q = photo(fol, v, (*lo, *hi), px); N = N * np.array([.55, .55, 1]) + np.array([0, 0, .35]); N = N / np.maximum(np.linalg.norm(N, axis=2, keepdims=True), 1e-6); A0, A = A, solid(A, d_fill(id))
        u8 = lambda x: (np.clip(x, 0, 1) * 255 + .5).astype(np.uint8); np.savez_compressed(IMP / f"{n}.npz", rgb=u8(lin2srgb(np.clip(bleed(rgb, A), 0, 1))), a=u8(A), a0=u8(A0), n=u8(bleed(N, A) * .5 + .5), ao=np.full(A.shape, 255, np.uint8), r=u8(bleed(Q[..., 1:2], A)[..., 0]), t=u8(bleed(Q[..., 2:3], A)[..., 0]), window=np.array([*lo, *hi]), stamp=stamp); print(" ", n, px, f"cover {float((A > .5).mean()):.2f}", flush=True)


# ------------------------------------------------------------------ geometry of the distance level
def mound(id, d, lod0, n=3, k=2, seg=8, body=True, ao=(.50, 1.0), rings=(0, .36, .70), q=72, cap="top"):
    """closed body in the shape of the plant (side view wrapped around it, top view on the cap) + n crossed side cards for the loose outline.  The body hides the crossing cards, so they throw no dark lines on each other"""
    fol = [a for m, a in lod0.items() if m.startswith("fol_")]; P0 = np.concatenate([a[0] for a in fol]); lo, hi = np.percentile(P0, 1, 0), np.percentile(P0, 99.5, 0); c = (lo + hi) / 2; r = (hi - lo) / 2; H = hi[2]; mat = max((m for m in lod0 if m.startswith("fol_")), key=lambda m: len(lod0[m][5]))
    W0 = np.concatenate([a[4] for a in fol])[:, 0]; hh = P0[:, 2] / H; wt = float(np.percentile(W0[hh > .8], 60)) if (hh > .8).any() else .2; p = Plant(mat, (c[0], c[1], .25 * H), (max(r[0], .05), max(r[1], .05), .8 * H), .92, hmax=H, wind=(0, wt)); dark = lambda z: ao[0] + (ao[1] - ao[0]) * smoothstep(0, .62 * H, z)
    for i in range(n):
        a = math.pi * i / n; s = f"{id}_s{i % 2}"
        if s not in LAY or not LAY[s].get("win"): raise KeyError(f"distance view {s} (run lod2.py, then atlas.py compose)")
        x = np.array([math.cos(a), math.sin(a), 0]); p.card(s, (0, 0, 0), UP, np.cross(x, UP), 1.0, k, cols=2, ph=.37 * i, tint=(HEAD,) * 3, ao=None, ybase=None); p.mesh().C[-1][:, 3] = dark(p.mesh().P[-1][:, 2])
    if body and LAY.get(f"{id}_t", {}).get("win"):
        S3 = np.concatenate([a[0][a[5]].mean(1) for a in fol]); D = S3[:, :2] - c[:2]; rad, ang = np.hypot(*D.T), np.arctan2(D[:, 1], D[:, 0]); top = np.percentile(S3[:, 2], 97 if cap == "top" else 99.5); A = np.arange(seg) * 2 * math.pi / seg + .2; V, U = [], []
        for z in rings:
            for i, a in enumerate(A): k_ = (np.cos(ang - a) > .82) & (np.abs(S3[:, 2] - z * top) < .16 * top); R = float(np.percentile(rad[k_], q)) if k_.sum() > 5 else .4 * float(r[:2].min()); V.append((c[0] + R * math.cos(a), c[1] + R * math.sin(a), z * top)); U.append(uvmap(f"{id}_s0", c[0] + (-1) ** i * math.sin(math.pi / seg) * R, z * top))
        F = [t for j in range(len(rings) - 1) for i in range(seg) for a, b in (((j * seg + i), (j * seg + (i + 1) % seg)),) for t in ((a, b, b + seg), (a, b + seg, a + seg))]; m = len(V); tip = (c[0], c[1], float(np.percentile(S3[rad < .35 * r[:2].max(), 2], 90 if cap == "top" else 96)))
        if cap == "top": E = [*V[-seg:], tip]; V += E; U += [uvmap(f"{id}_t", x, y) for x, y, _ in E]; F += [(m + i, m + (i + 1) % seg, m + seg) for i in range(seg)]
        else: V.append(tip); U.append(uvmap(f"{id}_s0", tip[0], tip[2] * .97)); F += [(m - seg + i, m - seg + (i + 1) % seg, m) for i in range(seg)]
        V = np.array(V); N = p.outward(V); N[:, 2] = np.maximum(N[:, 2], .1); p.mesh().add(V, unit_rows(N), np.array(U), np.c_[np.full((len(V), 3), HEAD), dark(V[:, 2])], np.c_[p.sway(V), np.full(len(V), .5)], F)
    ground(p, 0.0); return p


def ground(p, z):
    for m in p.m.values():
        for P in m.P: P[:, 2] = np.maximum(P[:, 2], z)


def far(id, d, lod0):
    """LOD2 for a plant"""
    k = d.get("far")
    if k == "own": p = d["f"](2)
    elif callable(k): p = k(lod0)
    else: p = mound(d.get("lod2") or id, d, lod0, **(k or {})) if not d.get("lod2") else scaled(d["lod2"], d, lod0)
    ps = p if isinstance(p, list) else [p]; normalise_tint(ps); return merge(ps)


def scaled(src, d, lod0):
    """small sister plant: distance view of the big one, scaled to its box"""
    import outdoor
    big = outdoor.PLANTS[src]; P = np.concatenate([a[0] for a in lod0.values()]); q = merge([big["f"](1)]); p = mound(src, big, q, **(big.get("far") or {})); B = np.concatenate([a[0] for a in q.values()]); s = (np.percentile(P, 99, 0) - np.percentile(P, 1, 0)) / (np.percentile(B, 99, 0) - np.percentile(B, 1, 0))
    for m in p.m.values():
        for V in m.P: V *= s
    return p


def main(ids):
    import outdoor, indoor
    for id, d in [*outdoor.PLANTS.items(), *indoor.PLANTS.items()]:
        if (ids and id not in ids) or not any(n.startswith(id + "_s") for n in VIEWS): continue
        P = d["f"](0); normalise_tint([P]); print(id, flush=True); views_of(id, merge([P]), bool(ids))


if __name__ == "__main__": main(sys.argv[1:])
