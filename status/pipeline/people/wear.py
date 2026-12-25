"""Garments: cut around the body in the rest pose as a distance field (ease, straight hang, sleeves, trouser legs), meshed evenly, given metric texture
coordinates along the grain, then draped by the cloth solver of kit.c while the body moves into its pose. Own patterns, no foreign garment data."""
import numpy as np
from kit import *
from body import Body, Pose, rot


def capsule(P, a, b, ra, rb):
    a, b = np.asarray(a, float), np.asarray(b, float); ab = b - a; t = np.clip((P - a) @ ab / (ab @ ab), 0, 1); return np.linalg.norm(P - a - t[..., None] * ab, axis=-1) - (ra + (rb - ra) * t)
def smin(a, b, k): h = np.clip(.5 + .5 * (b - a) / k, 0, 1); return b * (1 - h) + a * h - k * h * (1 - h)
def smax(a, b, k): return -smin(-a, -b, k)


def clip(p, f, phi, h, extra=()):
    """keep phi < 0; points close to the cut are moved onto it first, so no slivers appear. extra: arrays per point that follow"""
    p = np.array(p, float); ex = [np.array(e, float) for e in extra]; e = np.unique(np.sort(np.concatenate([f[:, [0, 1]], f[:, [1, 2]], f[:, [2, 0]]]), 1), axis=0); a, b = e.T; x = (phi[a] < 0) != (phi[b] < 0); a, b = a[x], b[x]; t = phi[a] / (phi[a] - phi[b])
    phi = phi.copy(); best = {}
    for i, j, u in zip(np.r_[a, b], np.r_[b, a], np.r_[t, 1 - t]):
        if u < .32 and (i not in best or u < best[i][0]): best[i] = (u, j)
    if best:
        i = np.array(list(best)); u = np.array([best[k][0] for k in i]); j = np.array([best[k][1] for k in i]); q = p.copy(); p[i] = q[i] + (q[j] - q[i]) * u[:, None]
        for E in ex: o = E.copy(); E[i] = o[i] + (o[j] - o[i]) * (u[:, None] if E.ndim > 1 else u)
        phi[i] = 0
    s = np.sign(np.where(np.abs(phi) < 1e-12, 0, phi)); keep = []; new, mid = [p], {}; n = len(p); nx = [[E] for E in ex]
    def cut(i, j):
        nonlocal n
        k = (min(i, j), max(i, j))
        if k not in mid:
            u = phi[i] / (phi[i] - phi[j]); new.append((p[i] + (p[j] - p[i]) * u)[None])
            for E, l in zip(ex, nx): l.append(np.asarray(E[i] + (E[j] - E[i]) * u)[None])
            mid[k] = n; n += 1
        return mid[k]
    S = s[f]; full = (S <= 0).all(1) & (S < 0).any(1); keep.append(f[full]); part = (S < 0).any(1) & (S > 0).any(1); out = []
    for T in f[part]:
        poly = []
        for k in range(3):
            i, j = T[k], T[(k + 1) % 3]
            if s[i] <= 0: poly.append(i)
            if s[i] * s[j] < 0: poly.append(cut(i, j))
        for k in range(1, len(poly) - 1): out.append((poly[0], poly[k], poly[k + 1]))
    if out: keep.append(np.array(out))
    f = np.concatenate(keep).astype(np.int64); P = np.concatenate(new); nx = [np.concatenate(l) for l in nx]; u, inv = np.unique(f, return_inverse=True); return P[u], inv.reshape(-1, 3), [E[u] for E in nx]


def border(f):
    """directed border edges of a mesh"""
    e = np.concatenate([f[:, [0, 1]], f[:, [1, 2]], f[:, [2, 0]]]); n = f.max() + 1; k = e[:, 0].astype(np.int64) * n + e[:, 1]; r = e[:, 1].astype(np.int64) * n + e[:, 0]; return e[~np.isin(k, r)]
def loops(f):
    nx = dict(border(f).tolist()); out = []
    while nx:
        a, b = next(iter(nx.items())); L = [a]; del nx[a]
        while b in nx: L.append(b); b = nx.pop(b)
        out.append(np.array(L))
    return out
def adjacency(n, f):
    from scipy.sparse import coo_matrix
    e = np.concatenate([f[:, [0, 1]], f[:, [1, 2]], f[:, [2, 0]]]); m = coo_matrix((np.ones(len(e) * 2), (np.r_[e[:, 0], e[:, 1]], np.r_[e[:, 1], e[:, 0]])), shape=(n, n)).tocsr(); m.data[:] = 1; return m
def smooth(p, f, it=1, k=.5, fix=None, taubin=True):
    A = adjacency(len(p), f); d = np.maximum(np.asarray(A.sum(1)).ravel(), 1)[:, None]; p = np.array(p, float); o = p.copy()
    for _ in range(it):
        for s in ((k, -k * 1.04) if taubin else (k,)):
            p = p + s * (A @ p / d - p)
            if fix is not None: p[fix] = o[fix]
    return p


class Tailor:
    """distance field of the body in the rest pose, and the patterns cut from it"""
    def __init__(s, b, h=.0125):
        s.b, s.h = b, h; H = b.head; k = b.k; s.sh = H["upperarm01.L"] * [-1, 1, 1]; s.el = H["lowerarm01.L"] * [-1, 1, 1]; s.wr = H["wrist.L"] * [-1, 1, 1]; s.hip = H["upperleg01.L"] * [-1, 1, 1]; s.kn = H["lowerleg01.L"] * [-1, 1, 1]; s.an = H["foot.L"] * [-1, 1, 1]; s.neck = H["neck01"]
        top = s.neck[2] + .08; n = np.ceil(np.array([.66, .66, top + .03]) / h).astype(int); s.n = n; s.lo = np.array([-h / 2, -.30, -.03]); g = np.stack(np.meshgrid(*[np.arange(m) for m in n], indexing="ij"), -1) * h + s.lo; f = b.f; p = b.p[:b.nb]; bv = Bvh(p, f); s.F = bv.signed(g.reshape(-1, 3), .16).reshape(n).astype(np.float64); s.G = g; s.bv = bv # half body x >= 0: the figure is symmetric in the rest pose
    def _mesh(s, F):
        """field of the half x >= 0 -> mesh of the whole garment"""
        F = np.pad(np.concatenate([F[:0:-1], F[1:]], 0), 1, constant_values=.2); return surface(F, (-(s.n[0] - .5) * s.h, s.lo[1] - s.h, s.lo[2] - s.h), s.h)

    # ------------------------------------------------------------ patterns
    def top(s, ease=(.010, .016, .022), hang=.12, slim=.0, sleeve=(.074, .057, .040), length=1.0, hem=-.10, neck="shirt", open_=0.0, flare=0.0, deep=.0, front=None):
        """ease: at the shoulders, chest, waist; hang: how fast the cloth below the chest returns to the body (0 straight down); sleeve radii at shoulder, elbow, wrist; length of the sleeves 0..1; hem: height relative to the hip joint;
        neck: shirt | crew | v | boat | layer, open_: how far a shirt is unbuttoned (m), deep: lower neckline; front: open front of a jacket: half widths at neck, button, hem (negative at the button = closed there) and the height of the button above the hip joint"""
        b, h, G, F = s.b, s.h, s.G, s.F; z, x, y = G[..., 2], G[..., 0], G[..., 1]; zs, zh = s.sh[2], s.hip[2]; chest = zs - .13 * b.k; waist = zh + .13 * b.k; e = np.interp(z, [zh - .2, waist, chest, zs], [ease[2] * .9, ease[2], ease[1], ease[0]]); T = F - e; T = np.where(x > s.sh[0] + .012 + np.clip(zs - .13 - z, 0, 1) * .25, .16, T) # torso only
        q = T.copy(); K = int((chest - s.lo[2]) / h)
        for i in range(K, -1, -1): d = np.interp(s.lo[2] + i * h, [zh, chest], [hang - flare, hang]); q[:, :, i] = np.minimum(q[:, :, i], q[:, :, i + 1] + d * h)
        a, c, w = s.sh, s.el, s.wr; A = np.minimum(capsule(G, a, c, sleeve[0], sleeve[1]), capsule(G, c, w + (w - c) * .25, sleeve[1], sleeve[2] - (sleeve[1] - sleeve[2]) * .25)); A = np.minimum(A, np.where((G - a) @ unit(c - a) > .02, F - ease[0], .16)); arm = A
        R = smin(q, arm, .035); p, f = s._mesh(R); part = s.parts(p, (q, arm)); neckline = s.neckline(p, neck, open_, deep); X = np.abs(p[:, 0]); d1, d2 = unit(c - a), unit(w - c); l1, l2 = np.linalg.norm(c - a), np.linalg.norm(w - c); t = length * (l1 + l2 + .012); q3 = np.stack([X, p[:, 1], p[:, 2]], 1); cutp, cutd = (a + d1 * t, d1) if t < l1 - .03 else (c + d2 * (t - l1), d2); cuff = np.where(part > 0, (q3 - cutp) @ cutd, -1); hemz = zh + hem; phi = np.maximum(np.maximum(neckline, cuff), hemz - p[:, 2]); fr = np.full(len(p), -1.0)
        if front: zb = zh + front[3]; fr = np.where(p[:, 1] > s.neck[1] - .02, np.interp(p[:, 2], [hemz, zb - .02, zb + .02, s.neck[2] - .055 * b.k], [front[2], front[1], front[1], front[0]]) - np.abs(p[:, 0]), -1.0); phi = np.maximum(phi, fr)
        p, f, (part, nl, cu, fr) = clip(p, f, phi, h, (part.astype(float), neckline, cuff, fr)); part = np.round(part).astype(int); g = Garment(s, p, f, part, "top"); g.nl, g.cu, g.fr, g.hem = nl, cu, fr, p[:, 2] - hemz; g.zb = zh + front[3] if front else None; return g
    def neckline(s, p, kind, open_, deep):
        n = s.neck; k = s.b.k; back = np.array([0, n[1] - .055 * k, n[2] + .012 * k]); front = np.array([0, n[1] + .058 * k, n[2] - .052 * k - deep]); up_ = {"shirt": .006, "crew": -.004, "v": -.004, "boat": -.012, "layer": .002}[kind]; d = front - back; nn = unit(np.cross((1, 0, 0), d)); nn = nn if nn[2] > 0 else -nn; phi = (p - back) @ nn - up_; r = np.hypot(p[:, 0], p[:, 1] - n[1]); wide = {"shirt": .075, "crew": .085, "v": .083, "boat": .118, "layer": .088}[kind] * k; phi = np.minimum(phi, (wide + (.03 if kind == "shirt" else 0) - np.abs(p[:, 0])) * .8)
        if kind == "boat": phi = np.maximum(phi, np.minimum(wide - np.abs(p[:, 0]), p[:, 2] - (n[2] - .035 * k)))
        o = open_ if kind == "shirt" else {"v": .11 * k + deep}.get(kind, 0)
        if o: z0 = front[2] - o; w = np.where(p[:, 1] > n[1], (p[:, 2] - z0) * ((.050 if kind == "shirt" else .072) * k / (o + .01)) - np.abs(p[:, 0]), -1); phi = np.maximum(phi, w)
        return phi
    def parts(s, p, fields):
        """0 torso, 1 right side (+x) limb, 2 left side limb: the nearer of the two fields"""
        q = np.stack([np.abs(p[:, 0]), p[:, 1], p[:, 2]], 1); i = (q - s.lo) / s.h; a, b = trilinear(fields[0], i), trilinear(fields[1], i); return np.where(b < a - .004, np.where(p[:, 0] > 0, 1, 2), 0)
    def bottom(s, ease=(.006, .010), leg=(.092, .070, .061), waist=.095, length=.04, crotch=-.075):
        """trousers. ease: waist, seat; leg radii at thigh, knee, hem; waist: height of the band above the hip joint; length: height of the hem above the ground"""
        G, F, h, b = s.G, s.F, s.h, s.b; z, x = G[..., 2], G[..., 0]; zh = s.hip[2]; e = np.interp(z, [zh - .1, zh + .02, zh + waist], [ease[1], ease[1], ease[0]]); F = np.where(x > .30 * b.k, .16, F); T = np.where(z > zh + crotch * b.k - .02, F - e, .16); hp = s.hip + [.0, -.005, 0]; an = np.array([s.an[0], s.an[1] - .012, .02]); kn = s.kn + [0, -.012, 0]; th = hp + (kn - hp) * .22
        L = np.minimum(capsule(G, th, kn, leg[0], leg[1]), capsule(G, kn, an, leg[1], leg[2])); L = np.minimum(L, np.where(z < zh + crotch * b.k + .02, F - ease[1], .16)); L = smax(L, .006 - x, .012); R = smin(T, L, .03); p, f = s._mesh(R); part = np.where(p[:, 2] < zh + crotch * b.k, np.where(p[:, 0] > 0, 1, 2), 0); top_ = zh + waist + np.clip(p[:, 1] * -.12, -.02, .02); phi = np.maximum(p[:, 2] - top_, length - p[:, 2]); p, f, (part, w) = clip(p, f, phi, h, (part.astype(float), p[:, 2] - top_)); g = Garment(s, p, f, np.round(part).astype(int), "bottom"); g.band = -w; g.hem = p[:, 2] - length; return g
    def skirt(s, ease=(.005, .012), waist=.12, length=.45, flare=.10, ):
        """skirt (also the lower part of a dress); length: height of the hem above the ground, flare: metres per metre"""
        G, F, h = s.G, s.F, s.h; z, x, y = G[..., 2], G[..., 0], G[..., 1]; zh = s.hip[2]; e = np.interp(z, [zh, zh + waist], [ease[1], ease[0]]); q = np.where((x > .26) , .16, F - e); K = int((zh + .06 - s.lo[2]) / h); q0 = q.copy()
        for i in range(K, -1, -1): q[:, :, i] = np.minimum(q[:, :, i], q[:, :, i + 1] - flare * h) if s.lo[2] + i * h < zh else np.minimum(q[:, :, i], q[:, :, i + 1] + .02 * h)
        p, f = s._mesh(q); phi = np.maximum(p[:, 2] - (zh + waist), length - p[:, 2]); p, f, (w,) = clip(p, f, phi, h, (zh + waist - p[:, 2],)); g = Garment(s, p, f, np.zeros(len(p), int), "skirt"); g.band = w; g.hem = p[:, 2] - length; return g


class Garment:
    def __init__(s, t, p, f, part, kind): s.t, s.kind, s.part = t, kind, part; s.p = np.asarray(p, float); s.f = f; s.x = s.p.copy(); s.uvs()
    def uvs(s):
        """metric coordinates along the grain: around x along the axis of torso, sleeve or leg; the seam lies at the back, under the arm, at the inner leg"""
        t, p, f = s.t, s.p, s.f; fp_ = np.sort(s.part[f], 1)[:, 1]; U = np.zeros((len(f), 3, 2)); m = np.array([-1, 1, 1])
        for k in (0, 1, 2):
            T = np.flatnonzero(fp_ == k)
            if not len(T): continue
            q = p[f[T]]
            if k == 0: a, ax, front, r = np.array([0, t.neck[1] - .0, 0]), np.array([0, 0, 1.0]), np.array([0, 1.0, 0]), .165
            else:
                e0, e1 = (t.sh, t.wr) if s.kind == "top" else (t.hip, t.an); e0, e1 = (e0, e1) if k == 1 else (e0 * m, e1 * m); a, ax = e0, unit(e1 - e0); front = np.array([0, 0, 1.0]) if s.kind == "top" else np.array([1.0 if k == 1 else -1.0, 0, 0]); r = .062 if s.kind == "top" else .088
            front = unit(front - ax * (front @ ax)); side = np.cross(ax, front); d = q - a; th = np.arctan2(d @ side, d @ front); th[:, 1:] += np.round((th[:, :1] - th[:, 1:]) / (2 * np.pi)) * 2 * np.pi; U[T, :, 0] = th * r + k * .37; U[T, :, 1] = d @ ax
        uv = np.round(U.reshape(-1, 2), 5); key = np.concatenate([f.reshape(-1, 1), np.round(uv * 1e4)], 1); _, i, inv = np.unique(key, axis=0, return_index=True, return_inverse=True); s.uv = uv[i].astype(F32); s.w = inv.reshape(-1, 3)
    def drape(s, frames, tris, thick, pin, scale=1.0, **kw): s.x = drape(s.p, s.f, s.p, frames, tris, thick, pin, scale=scale, **kw).astype(float); return s
    def mesh(s, mat): m = Mesh(s.x, s.f, s.uv, s.w, mat); m.part = np.asarray(s.part); m.lock = getattr(s, "lock", None); return m
