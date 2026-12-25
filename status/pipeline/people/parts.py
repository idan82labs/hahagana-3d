"""Everything of a figure that is not simulated cloth: head, eyes, hands, limbs, hair, shoes (CC0 meshes bound to the body), and the sewing details that are laid on the draped garments: collars, plackets, cuffs, belts, seams, hems; small props."""
import numpy as np
from kit import *
from body import bound, rot, frame
from wear import loops, border
import atlas

SKIN, HAIRM, ACC = "people_skin", "people_hair", "people_acc"
vd = lambda uv: np.stack([uv[:, 0], 1 - uv[:, 1]], 1)


# ================================================================ body
def charts(b):
    """chart of every triangle of the body mesh: 0 head, 1 hand, 2 trunk and limbs, 3 foot, -1 inside (mouth, eye sockets). The rectangles overlap a little, so every island of the texture goes as a whole to the chart that most of it lies in"""
    if hasattr(b, "chart"): return b.chart
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import connected_components
    c = vd(b.uv)[b.fw].mean(1); x, y = c.T; k = np.full(len(c), 2); k[(x > .63) & (y > .137) & (y < .86)] = 0; k[(y > .795) & (x > .355) & (x < .775)] = 1; k[(y > .825) & (x < .365)] = 3; k[(x < .158) & (y > .355) & (y < .465)] = -1; k[(x > .75) & (y > .855)] = -1
    e = np.concatenate([b.fw[:, :2], b.fw[:, 1:]]); l = connected_components(coo_matrix((np.ones(len(e)), (e[:, 0], e[:, 1])), shape=(len(b.uv),) * 2))[1][b.fw[:, 0]]
    for i in np.unique(l): k[l == i] = np.bincount(k[l == i] + 1).argmax() - 1
    b.chart = k; return k


def skin(b, P, face, mask, tint=(1, 1, 1)):
    """visible part of the body, texture coordinates in the atlas"""
    p = P.points()[:b.nb]; k = charts(b); uv = vd(b.uv); U = np.zeros((len(b.f), 3, 2), F32); f, w = b.f, b.fw
    for c, n in ((0, "head_"), (1, "hand_"), (2, "limb_"), (3, "limb_")):
        t = np.flatnonzero(k == c); q = uv[w[t]].reshape(-1, 2)
        if c == 1: q = q.copy(); q[:, 0] = np.where(q[:, 0] > .5665, 1.133 - q[:, 0], q[:, 0])
        if c == 3: # the picture ends at the ankle: each foot gets the skin found there
            left = np.repeat(b.p[f[t], 0].mean(1) > 0, 3); ring = np.isin(f[k == 2], f[t]); a, x = uv[w[k == 2][ring]], b.p[f[k == 2][ring], 0]; q = np.where(left[:, None], a[x > 0].mean(0), a[x < 0].mean(0)) + (q - q.mean(0)) * .05
        U[t] = atlas.cell(n + face)(q).reshape(-1, 3, 2)
        if c == 0: x = np.zeros((len(uv), 2)); x[w[t].ravel()] = U[t].reshape(-1, 2); U[t] = inside(x, f[t], w[t], 5)[w[t]]
    m = mask & (k >= 0); q = np.round(U.reshape(-1, 2), 6); _, i, inv = np.unique(np.concatenate([w.reshape(-1, 1), np.repeat(k, 3)[:, None]], 1), axis=0, return_index=True, return_inverse=True); r = Mesh(p, f, q[i], inv.reshape(-1, 3), SKIN); r.keep = np.ones(len(p), F32); L = rims(b)
    for c in [b.p[L["mouth"]]] + [b.p[e] for e in L["eyes"]]: r.keep += 5 * np.exp(-(np.linalg.norm(b.p[:b.nb, None] - c[None, ::3], axis=2).min(1) / .007) ** 2).astype(F32) # lips and lids keep their shape longest
    r = r.faces(m); r.c[:, :3] = tint; return r


def inside(uv, f, w, by):
    """a picture that is cut open (down the back of the head, along a parting) fades at the cut or is transparent there: the texture points on both sides move `by` pixels inwards"""
    e = np.sort(np.concatenate([f[:, [0, 1]], f[:, [1, 2]], f[:, [2, 0]]]), 1); g = np.sort(np.concatenate([w[:, [0, 1]], w[:, [1, 2]], w[:, [2, 0]]]), 1); k = np.unique(np.concatenate([e, g], 1), axis=0); _, i, n = np.unique(k[:, :2], axis=0, return_counts=True, return_inverse=True); k, i = k[n[i.ravel()] > 1], i.ravel()[n[i.ravel()] > 1]; c = uv[k[:, 2:]].mean(1); lo, hi = np.full((len(n), 2), 9.), np.full((len(n), 2), -9.); np.minimum.at(lo, i, c); np.maximum.at(hi, i, c)
    cut = np.unique(k[(hi - lo).max(1)[i] > 2 / atlas.N][:, 2:]); m = np.zeros(len(uv), bool); m[cut] = True; s, c = np.zeros((len(uv), 2)), np.zeros(len(uv)) # sides that show the same spot are no cut
    for i in range(3):
        for j in ((i + 1) % 3, (i + 2) % 3): q = m[w[:, i]] & ~m[w[:, j]]; np.add.at(s, w[q, i], uv[w[q, j]]); np.add.at(c, w[q, i], 1)
    q = m & (c > 0); r = np.array(uv, float); r[q] += unit(s[q] / c[q][:, None] - r[q]) * by / atlas.N; return r.astype(F32)


def rims(b):
    """edges of the openings of the face: mouth, both eyes"""
    if not hasattr(b, "rims"): L = [l for l in loops(b.f[charts(b) == 0]) if len(l) > 12]; m = max((l for l in L if abs(b.p[l, 0].mean()) < .01), key=lambda l: b.p[l, 1].mean()); b.rims = dict(mouth=m, eyes=[l for l in L if abs(b.p[l, 0].mean()) > .015 and b.p[l, 2].mean() > b.p[m, 2].mean() + .03 and b.p[l, 1].mean() > .08])
    return b.rims


def mouth(b, P):
    """dark surface behind the lips: nobody looks through the head when they part a little"""
    l = rims(b)["mouth"]; q = b.p[l].astype(float); l = np.roll(l, -int(np.argmin(q[:, 0]))); q = b.p[l].astype(float); e = int(np.argmax(q[:, 0])); A, B = list(range(e + 1)), [0] + list(range(len(l) - 1, e - 1, -1)); f = []; i = j = 0
    while i < len(A) - 1 or j < len(B) - 1:
        if j == len(B) - 1 or i < len(A) - 1 and q[A[i + 1], 0] <= q[B[j + 1], 0]: f.append((A[i], A[i + 1], B[j])); i += 1
        else: f.append((A[i], B[j + 1], B[j])); j += 1
    f = np.array([t for t in f if len(set(t)) == 3]); c = q.mean(0); q[:, 2] += np.sign(q[:, 2] - np.interp(q[:, 0], [q[0, 0], q[e, 0]], [q[0, 2], q[e, 2]])) * .0050; q[:, 0] += (q[:, 0] - c[0]) * .07; q[:, 1] -= .0032; p = P.skin(q, b.W[l]); m = Mesh(p, f, np.tile(atlas.spot("white"), (len(p), 1)), mat=ACC)
    if (m.n @ P.bone("head")[0][:, 1]).sum() < 0: m.f = m.f[:, ::-1].copy(); m.w = m.w[:, ::-1].copy(); m.renormal()
    m.c[:, :3] = (.085, .028, .024); return m


def eyes(b, P, color="brown", tint=.92):
    out = []; ring = [(0, 0), (14, .053), (30, .114), (48, .165), (74, .195)]; n = 12
    for k, g in (("L", "helper-l-eye"), ("R", "helper-r-eye")):
        ids = b.group(g); q = b.p[ids]; c = (q.max(0) + q.min(0)) / 2; r = float((q.max(0) - q.min(0)).mean() / 2) * 1.004; R, o = P.bone(f"eye.{k}"); pts, uv = [np.array([0, 1.0, 0])], [(.703, .295)]
        for a, rho in ring[1:]:
            for j in range(n): t = 2 * np.pi * j / n; s = np.sin(np.radians(a)); pts.append(np.array([s * np.cos(t), np.cos(np.radians(a)), s * np.sin(t)])); uv.append((.703 + rho * np.cos(t), .295 - rho * np.sin(t)))
        f = [(0, 1 + (j + 1) % n, 1 + j) for j in range(n)]
        for a in range(len(ring) - 2):
            for j in range(n): u, v = 1 + a * n + j, 1 + a * n + (j + 1) % n; f += [(u, v, v + n), (u, v + n, u + n)]
        p = np.array(pts) * r + c; p = (p - b.head[f"eye.{k}"]) @ R.T + o; f = np.array(f); m = Mesh(p, f, atlas.cell("eye_" + color)(np.clip(np.array(uv), .504, .902) if False else np.array(uv)), mat=ACC); cc = (c - b.head[f"eye.{k}"]) @ R.T + o
        if (m.n * (m.p - cc)).sum() < 0: m.f = m.f[:, ::-1]; m.w = m.w[:, ::-1]; m.renormal()
        m.c[:, :3] = tint; out.append(m)
    return merge(out)


def pieces(e, n):
    """number of the connected piece every point belongs to; e: pairs of points"""
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import connected_components
    return connected_components(coo_matrix((np.ones(len(e)), (e[:, 0], e[:, 1])), shape=(n, n)))[1]


def comb(q, f, uv, W, rows=29):
    """points of a bob as a table: one column per strand from the left temple around the back to the right one, one row per step from the parting to the tips. A strand keeps its place across the picture, the picture runs down along it"""
    v = uv[W]; y0, dy = uv[:, 1].min(), np.ptp(uv[:, 1]) / (rows - 1); r = np.round((v[..., 1] - y0) / dy).astype(int); ok = (np.ptp(v[..., 0], axis=1) > 2e-3) & (np.ptp(r, axis=1) > 0); f, v, r = f[ok], v[ok], r[ok]; a, z = np.arange(3), (np.arange(3) + 1) % 3 # without the lip along the open edges
    e = np.stack([f[:, a], f[:, z]], 2).reshape(-1, 2); du = np.abs(v[:, a, 0] - v[:, z, 0]).ravel(); dr = np.abs(r[:, a] - r[:, z]).ravel(); l = pieces(e[(du < 2e-3) & (dr == 1)], len(q)); S = np.unique(l[f]); T = np.full((len(S), rows), -1); T[np.searchsorted(S, l[f]).ravel(), r.ravel()] = f.ravel(); S = S[(T >= 0).sum(1) > rows * .7]; T = T[(T >= 0).sum(1) > rows * .7]
    g = np.searchsorted(S, l[e[dr == 0]]).clip(0, len(S) - 1); g = g[(S[g] == l[e[dr == 0]]).all(1) & (g[:, 0] != g[:, 1])]; g, n = np.unique(np.sort(g, 1), axis=0, return_counts=True); g = g[n > 4]; way = [int(np.flatnonzero((np.bincount(g.ravel(), minlength=len(S)) == 1))[0])]
    while len(way) < len(S): i = way[-1]; way.append(int(next(k for k in g[(g == i).any(1)].ravel() if k != i and k not in way)))
    T = T[way]; T = T if q[T[0][T[0] >= 0], 0].mean() < q[T[-1][T[-1] >= 0], 0].mean() else T[::-1]; X_ = np.stack([[np.interp(np.arange(rows), np.flatnonzero(t >= 0), q[t[t >= 0], k]) for k in range(3)] for t in T]).transpose(0, 2, 1); return X_, y0 + dy * np.arange(rows)


def bob(q, f, uv, W, name, tint, c):
    """the shell of a bob woven anew from its strands: parting closed (the picture starts below its transparent edge there), both halves with their own part of the picture (one seam down the middle of the back). m.table: numbers of points and texture points"""
    X_, y = comb(q, f, uv, W); y[0] = y[0] * .4 + y[1] * .6; n, k = X_.shape[:2]; h = n // 2; mid = (X_[:h, 0] + X_[:h:-1, 0]) / 2; X_[:h, 0] = mid; X_[:h:-1, 0] = mid; I = np.arange(n * k).reshape(n, k); I[:h:-1, 0] = I[:h, 0]; x0, x1 = uv[:, 0].min(), uv[:, 0].max(); side = lambda s: np.stack(np.broadcast_arrays(np.linspace(x0, x1, h + 1)[:, None], y), 2); U = np.concatenate([side(0), side(1)]).reshape(-1, 2); J = np.arange((2 * h + 2) * k).reshape(2 * h + 2, k); m = Mesh(X_.reshape(-1, 3), np.zeros((0, 3), int), atlas.cell(name)(U), None, HAIRM); m.table = (I, J); f, w = weave(m, range(h + 1), range(k)); nn = normals(m.p, f)
    if (nn * (m.p - c))[np.unique(f)].sum() < 0: m.table = (I[::-1], J[::-1]); f, w = weave(m, range(h + 1), range(k))
    m.f, m.w = np.asarray(f, I32), np.asarray(w, I32); m.n = unit(normals(m.p, m.f) * .55 + unit(m.p - c) * .6).astype(F32); m.c = np.ones((len(m.p), 4), F32); m.c[:, :3] = tint; return m


def weave(m, C, R):
    """triangles between the columns C (of one half, the other one follows) and the rows R of a table"""
    I, J = m.table; h = len(I) // 2; C, R = np.asarray(C), np.asarray(R); f, w = [], []
    for A, B in ((C, C), ((2 * h - C)[::-1], (2 * h + 1 - C)[::-1])):
        a, b = [t[np.ix_(A, R)] for t in (I,)][0], J[np.ix_(B, R)]; Q = [np.stack([t[:-1, :-1], t[1:, :-1], t[1:, 1:], t[:-1, 1:]], 2).reshape(-1, 4) for t in (a, b)]; p = m.p[Q[0]]; s = np.linalg.norm(p[:, 0] - p[:, 2], axis=1) <= np.linalg.norm(p[:, 1] - p[:, 3], axis=1)
        for o, q in zip((f, w), Q): o.append(np.where(s[:, None, None], q[:, [[0, 1, 2], [0, 2, 3]]], q[:, [[0, 1, 3], [1, 2, 3]]]).reshape(-1, 3))
    f, w = np.concatenate(f), np.concatenate(w); ok = (f[:, 0] != f[:, 1]) & (f[:, 1] != f[:, 2]) & (f[:, 2] != f[:, 0]); return f[ok], w[ok]


def thin(m, n, **kw):
    """fewer triangles. A shell with a table loses whole strands and rows, where they are missed least: its edges keep running along the hair, and so does the picture"""
    if getattr(m, "table", None) is None or m.tris <= n: return m.decimate(n, **kw)
    I = m.table[0]; h = len(I) // 2; P = m.p[I].astype(float); P = np.stack([P[:h + 1], P[:h - 1 if h else None:-1]]); C, R = list(range(h + 1)), list(range(P.shape[2]))
    def lost(L, i, ax): # squared distance of the skipped points from the straight line between the neighbours that stay
        a, b = L[i - 1], L[i + 1]; Q = np.moveaxis(P, ax, 0); d = Q[b] - Q[a]; t = np.clip(((Q[a + 1:b] - Q[a]) * d).sum(-1) / np.maximum((d * d).sum(-1), 1e-12), 0, 1); return ((Q[a + 1:b] - Q[a] - d * t[..., None]) ** 2).sum()
    while (now := 4 * (len(C) - 1) * (len(R) - 1)) > n: # the last step takes what brings it closest to the number asked for
        best = [(lost(L, i, ax) / (len(O) - 1), now - 4 * (len(O) - 1), L, i) for L, O, ax in ((C, R, 1), (R, C, 2)) for i in range(1, len(L) - 1)]; end = [z for z in best if z[1] <= n]; _, _, L, i = min(end, key=lambda z: (-z[1], z[0])) if len({z[1] for z in end}) == 2 or end and len(end) == len(best) else min(best, key=lambda z: z[0]); del L[i]
    r = m.copy(); r.f, r.w = [np.asarray(x, I32) for x in weave(m, C, R)]; return r.faces(np.ones(len(r.f), bool))


def hair(b, P, style, color, target=900, lift=0.0):
    p, F, uv, W, w = bound(b, PACK / "hair" / style); c0 = b.head["eye.L"] * [0, 1, 1] + [0, -.085, .015]; q = P.skin(p, w); R, o = P.bone("head"); c = (c0 - b.head["head"]) @ R.T + o; f = F; uv = vd(uv); pic = "hair_" + atlas.SAME.get(style, style); tint = np.asarray(color) / .46
    if "bob" in style: return bob((p - b.head["head"]) @ R.T + o, f, uv, W, pic, tint, c) # turns with the head as a whole: tied to the neck, the tips stayed behind and bent every strand sideways
    if style == "long01": l = pieces(np.concatenate([f[:, :2], f[:, 1:]]), len(q))[f[:, 0]]; k = l == np.bincount(l).argmax(); f, W = f[k], W[k] # only the closed shell: the 17 thin strips over it break into slits and shards when they lose triangles
    n = normals(q, f); fn = np.cross(q[f[:, 1]] - q[f[:, 0]], q[f[:, 2]] - q[f[:, 0]]); out = unit(q - c); l = pieces(np.concatenate([f[:, :2], f[:, 1:]]), len(q))[f[:, 0]]; flip = np.bincount(l, (fn * out[f].mean(1)).sum(1))[l] < 0; f = np.where(flip[:, None], f[:, ::-1], f); W2 = np.where(flip[:, None], W[:, ::-1], W); m = Mesh(q, f, atlas.cell(pic)(uv), W2, HAIRM)
    if style == "long01": m.uv = inside(m.uv, m.f, m.w, 4)
    # pieces are turned as a whole: face by face, neighbours faced opposite ways where long hair falls inwards. Then: inner layers that nobody sees
    B = Bvh(q, f); ce = q[f].mean(1); nn = unit(np.cross(q[f[:, 1]] - q[f[:, 0]], q[f[:, 2]] - q[f[:, 0]])); seen = np.zeros(len(f)); rng = np.random.default_rng(3); D = unit(rng.standard_normal((40, 3)))
    for d in D: s = np.sign(nn @ d); o_ = ce + nn * (s * 8e-4)[:, None]; t, _, _ = B.rays(o_, np.tile(d, (len(f), 1)), .5); seen += (t < 0)
    m = m.faces(seen > 2); n, r = normals(m.p, m.f), unit(m.p - c); m.n = unit(n * .55 + r * .6 * (smoothstep(0, .6, (n * r).sum(1))[:, None] if style == "long01" else 1)).astype(F32); m.c[:, :3] = tint; m = m.decimate(target, kn=5e-4, border=6.0) if m.tris > target else m; return m


def shoes(b, P, kind, tint=(1, 1, 1), target=560):
    f, t, s = atlas.SHOES[kind]; p, F, uv, W, w = bound(b, PACK / "clothes" / f); q = P.skin(p, w); m = Mesh(q, F, atlas.cell("shoe_" + kind)(vd(uv)), W, ACC); m.c[:, :3] = tint; return m


# ================================================================ laying things on the draped garment
class Lay:
    """points found on a garment in the rest pose follow it into the drape"""
    def __init__(s, g): s.g = g; s.B = Bvh(g.p, g.f); s.n = normals(g.x, g.f)
    def rays(s, o, d, tmax=1.0): o = np.atleast_2d(o).astype(float); d = np.broadcast_to(np.asarray(d, float), o.shape); t, b, r = s.B.rays(o, unit(d), tmax); return t, b
    def near(s, q): t, b, d = s.B.closest(q, .2); return t, b
    def at(s, h, off=0.0):
        t, b = h; ok = t >= 0; f = s.g.f[np.maximum(t, 0)]; u, v = b[:, :1], b[:, 1:2]; mix = lambda a: a[f[:, 0]] * (1 - u - v) + a[f[:, 1]] * u + a[f[:, 2]] * v; p, n = mix(s.g.x), unit(mix(s.n)); p = p + n * np.reshape(off, (-1, 1)) if np.ndim(off) else p + n * off
        if not ok.all() and ok.any(): i = np.arange(len(t)); j = i[ok][np.abs(i[:, None] - i[ok][None]).argmin(1)]; p, n = p[j], n[j]
        return p, n
    def strip(s, line, width, off, mat, side=(1, 0, 0), look=(0, -1, 0), edge=True, uv=1.0, start=.5, tint=1.0, sink=.0015, normal_out=True):
        """raised band along a line of points before the garment (rest pose), seen along `look`; side: direction of its width"""
        line = np.asarray(line, float); sd = np.broadcast_to(np.asarray(side, float), line.shape); lk = np.broadcast_to(np.asarray(look, float), line.shape); a = s.rays(line - sd * width / 2 - lk * start, lk); b = s.rays(line + sd * width / 2 - lk * start, lk); pa, na = s.at(a, off); pb, nb = s.at(b, off); la, _ = s.at(a, -sink); lb, _ = s.at(b, -sink); n = len(line); rows = [la, pa, pb, lb] if edge else [pa, pb]; k = len(rows); P = np.concatenate(rows); L = np.r_[0, np.cumsum(np.linalg.norm(np.diff((pa + pb) / 2, axis=0), axis=1))]; x = [0, off, off + width, 2 * off + width] if edge else [0, width]; f = []
        U = np.concatenate([np.stack([np.full(n, x[i]) * uv, L * uv], 1) for i in range(k)])
        for r in range(k - 1):
            for i in range(n - 1): q = (r * n + i, r * n + i + 1, (r + 1) * n + i + 1, (r + 1) * n + i); f += [(q[0], q[1], q[2]), (q[0], q[2], q[3])]
        f = np.array(f); m = Mesh(P, f, U, mat=mat)
        if (np.cross(P[f[:, 1]] - P[f[:, 0]], P[f[:, 2]] - P[f[:, 0]]) * np.tile(na, (k, 1))[f[:, 0]]).sum() < 0: m.f = m.f[:, ::-1].copy(); m.w = m.w[:, ::-1].copy()
        # flat top, hard edges: own normals
        m.n = np.concatenate([unit(na - unit(pb - pa) * .8), na, nb, unit(nb + unit(pb - pa) * .8)] if edge else [na, nb]).astype(F32); m.c[:, :3] = tint; return m
    def ring(s, center, axis, front, heights, offs, mat, n=32, uv=1.0, tint=1.0, start=0.0, close=True, span=None, rows_uv=None):
        """band around an axis; heights along the axis (rest pose), offs: distance from the cloth per row; rays run from the axis outwards"""
        ax = unit(axis); fr = unit(np.asarray(front, float) - ax * (np.asarray(front, float) @ ax)); sd = np.cross(ax, fr); T = np.linspace(0, 2 * np.pi, n + 1) if span is None else np.radians(np.linspace(span[0], span[1], n + 1)); D = np.cos(T)[:, None] * fr + np.sin(T)[:, None] * sd; rows, N_, U = [], [], []; pr = None; L = 0
        for h, o in zip(heights, offs):
            t = s.rays(np.asarray(center) + ax * h + D * start, D, .5); p, nn = s.at(t, o); L = L + (np.linalg.norm(p - pr, axis=1).mean() if pr is not None else 0); pr = p; rows.append(p); N_.append(nn); U.append(np.stack([T * .16 * uv if span is None else T * .16 * uv, np.full(len(T), L * uv)], 1))
        k = n + 1; P = np.concatenate(rows); f = []
        for r in range(len(rows) - 1):
            for i in range(n): a, b, c, d = r * k + i, r * k + i + 1, (r + 1) * k + i + 1, (r + 1) * k + i; f += [(a, b, c), (a, c, d)]
        f = np.array(f); m = Mesh(P, f, np.concatenate(U), mat=mat); q = np.concatenate(N_)
        if (np.cross(P[f[:, 1]] - P[f[:, 0]], P[f[:, 2]] - P[f[:, 0]]) * q[f[:, 0]]).sum() < 0: m.f = m.f[:, ::-1].copy(); m.w = m.w[:, ::-1].copy()
        g = normals(m.p, m.f)
        for r in range(len(rows)): a, b = r * k, r * k + n; s_ = unit(g[a] + g[b]) if span is None else None; g[a], g[b] = (s_, s_) if span is None else (g[a], g[b])
        m.n = g; m.c[:, :3] = tint; return m


def buttons(lay, line, r, mat, uv, tint, off=.0035, look=(0, -1, 0)):
    out = []
    h = lay.rays(np.asarray(line) - np.asarray(look) * .5, look); p, n = lay.at(h, off)
    for q, m_ in zip(p, n):
        a = unit(np.cross(m_, (0, 0, 1))); b = np.cross(m_, a); T = np.linspace(0, 2 * np.pi, 7)[:-1]; e = q + r * (np.cos(T)[:, None] * a + np.sin(T)[:, None] * b); P = np.concatenate([[q + m_ * .0012], e, e - m_ * .003]); f = [(0, 1 + i, 1 + (i + 1) % 6) for i in range(6)] + [t for i in range(6) for t in ((1 + i, 7 + i, 7 + (i + 1) % 6), (1 + i, 7 + (i + 1) % 6, 1 + (i + 1) % 6))]; m = Mesh(P, f, np.tile(uv, (13, 1)), mat=mat); f = m.f
        if (np.cross(P[1] - P[0], P[2] - P[0]) @ m_) < 0: m.f = f[:, ::-1].copy(); m.w = m.w[:, ::-1].copy()
        m.n = np.concatenate([[m_], unit(m_ + .5 * unit(e - q)), unit(e - q)]).astype(F32); m.c[:, :3] = tint; out.append(m)
    return merge(out)


def hems(m, depth=.030, thick=.0042, even=False):
    """inner side of every open edge of a (decimated) garment. even: for an edge with many points, whose inner side would cross itself in a crease and hang out below"""
    out = []; B = Bvh(m.p, m.f); N_ = normals(m.p, m.f)
    for L in loops(m.f):
        if len(L) < 6: continue
        p, n = m.p[L].astype(float), m.n[L].astype(float); t = unit(np.roll(p, -1, 0) - np.roll(p, 1, 0)); inn = unit(np.cross(n, t)); k = len(L)
        # inn points into the garment: border edges run with the surface on their left
        r1, r2 = p - n * thick + inn * .0006, p - n * thick * 1.7 + inn * depth; c, bc, _ = B.closest(r2, .05); out_ = np.where(c >= 0, B.signed(r2, .05) + thick, 0).clip(0, .03); r2 = r2 - B.at(np.maximum(c, 0), bc, N_) * out_[:, None]; o = r2 - p
        for _ in range(8 if even else 0): o = o * .5 + (np.roll(o, 1, 0) + np.roll(o, -1, 0)) * .25
        if even: o += inn * np.maximum(0, depth * .4 - (o * inn).sum(1))[:, None]; o -= n * np.maximum(0, (o * n).sum(1) + thick)[:, None]; r2 = p + o
        P = np.concatenate([p, r1, r2]); l = np.r_[0, np.cumsum(np.linalg.norm(np.diff(p, axis=0), axis=1))]; U = np.concatenate([np.stack([l, np.full(k, v)], 1) for v in (0, thick, thick + depth)]); f = []
        for r in (0, 1):
            for i in range(k): a, b = r * k + i, r * k + (i + 1) % k; f += [(b, a, a + k), (b, a + k, b + k)]
        q = Mesh(P, f, U, mat=m.mat); q.n = np.concatenate([unit(-inn + n * .3), unit(-inn - n * .4), -n]).astype(F32); q.c = np.concatenate([m.c[L]] * 3); q.c[k:2 * k, 3] *= .7; q.c[2 * k:, 3] *= .22; out.append(q)
    return out


def collar(t, lay, P, mat, open_=0.0, stand=.030, leaf=.038, point=.060, n=26, gap=11, tint=1.0):
    """shirt collar: stand around the neck, folded leaf with points; built in the rest pose around the neck, carried by the skin of the neck base"""
    b = t.b; k = b.k; nk = t.neck; back = np.array([0, nk[1] - .055 * k, nk[2] + .012 * k]); front = np.array([0, nk[1] + .058 * k, nk[2] - .052 * k]); e = unit(front - back); up_ = unit(np.cross((1, 0, 0), e)); up_ = up_ if up_[2] > 0 else -up_; c = (back + front) / 2 + up_ * .004; x = np.array([1.0, 0, 0]); g = gap + open_ * 160; T = np.radians(np.linspace(-180 + 180 - (180 - 0), 180, 3)); A = np.radians(np.linspace(g, 360 - g, n + 1)); D = np.cos(A)[:, None] * e + np.sin(A)[:, None] * x; fr = np.clip((np.cos(A) + .15) / 1.15, 0, 1) # 0 behind, 1 in front
    def reach(h, lo=.045, hi=.12):
        o = c + up_ * h; _, _, r = t.bv.rays(np.tile(o, (n + 1, 1)), D, .3); r = np.where(np.isfinite(r) & (r < .25), r, .07); r = np.clip(r, lo, hi); return np.convolve(np.r_[r[:2][::-1], r, r[-2:][::-1]], [.1, .2, .4, .2, .1], "same")[2:-2]
    r0, r1 = reach(0), reach(stand); sp = fr ** 3 * (.006 + open_ * .10); hs = stand * (1 - .25 * fr); pt = lambda r, h: c + D * r[:, None] + up_ * np.reshape(h, (-1, 1)); a0 = pt(r0 + .005, np.full(n + 1, -.004)); a1 = pt(np.maximum(r1 + .007, r0 - .004) + sp, hs); a2 = pt(np.maximum(r1 + .007, r0 - .004) + sp + .0045, hs + .0035); tip = smoothstep(math_cos(100), math_cos(12), np.cos(A)); drop = leaf + (point - leaf) * tip ** 2; sw = np.radians(1) * 0
    def out_(h, extra): # on the outside of shirt and shoulder at height h below the roll
        o = c + up_ * np.reshape(h, (-1, 1)); _, _, r = lay.B.rays(o, D, .3); r2 = np.where(np.isfinite(r) & (r < .22) & (r > .02), r, r0 + .012); return np.maximum(np.minimum(r2, r0 + .020 + .022 * tip), r0 + .010) + extra
    h3 = hs - drop * .5; r3 = np.maximum(out_(np.minimum(h3, -.002), .005) * .35 + (np.maximum(r1 + .007, r0 - .004) + sp + .012) * .65, r0 + .012); h4 = hs - drop * .97; r4 = out_(h4, .004); a3 = pt(r3, h3); a4 = pt(r4, h4)
    # the points of the collar swing towards the front
    a4 = a4 - np.outer(np.sign(np.sin(A)) * tip ** 3 * .012, x); rows = [a0, a1, a2, a3, a4]; w = t.bv.closest(pt(r0, np.zeros(n + 1)), .2); wt = np.einsum("nk,nkb->nb", np.stack([1 - w[1].sum(1), w[1][:, 0], w[1][:, 1]], 1), b.W[b.f[w[0]]]); Q = [P.skin(r, wt) for r in rows]; S = Bvh(lay.g.x, lay.g.f)
    for i, d in ((2, .003), (3, .006), (4, .0045)): # the leaf lies on the shirt; without ripples along the edge
        v = push(S, Q[i], d) - Q[i]; e_ = np.pad(v, ((2, 2), (0, 0)), mode="edge"); v = np.where(np.abs(v).sum(1, keepdims=True) > 0, np.maximum(1, 0), 0) * v + 0; m_ = sum(e_[j:j + len(v)] for j in range(5)) / 5; Q[i] = push(S, Q[i] + m_, d)
    nS = normals(S.p, S.f)
    for i, d in ((4, .0045), (3, .011)): # and does not float above the shoulder either
        tt, bb, dd = S.closest(Q[i], .08); s_ = S.signed(Q[i], .08); far_ = np.where((tt >= 0) & (s_ > d), np.minimum(s_ - d, .035), 0); e_ = np.pad(far_, 2, mode="edge"); far_ = sum(e_[j:j + len(far_)] for j in range(5)) / 5; Q[i] = push(S, Q[i] - S.at(np.maximum(tt, 0), bb, nS) * far_[:, None], d * .8)
    Q = np.concatenate(Q); L = np.cumsum([0, stand, .006, leaf / 2, leaf / 2]); al = np.r_[0, np.cumsum(np.linalg.norm(np.diff(a1, axis=0), axis=1))]; U = np.concatenate([np.stack([al, np.full(n + 1, l)], 1) for l in L]); f = []; m1 = n + 1
    for r in range(4):
        for i in range(n): q = (r * m1 + i, r * m1 + i + 1, (r + 1) * m1 + i + 1, (r + 1) * m1 + i); f += [(q[0], q[1], q[2]), (q[0], q[2], q[3])]
    f = np.array(f); o = P.skin(np.tile(c, (1, 1)), wt[n // 2:n // 2 + 1])[0]; m = Mesh(Q, f, U, mat=mat); lf = Q[f[-4 * n:]].mean(1); fn = np.cross(Q[f[:, 1]] - Q[f[:, 0]], Q[f[:, 2]] - Q[f[:, 0]])
    if (fn[-4 * n:] * (lf - o)).sum() < 0: m.f = m.f[:, ::-1].copy(); m.w = m.w[:, ::-1].copy(); m.renormal()
    m.c[:, :3] = tint; m.name = "collar"; return m


def yoke(g, L, coll, n=26, side=4):
    """cloth between the neck opening of a shirt (border points L) and the stand of its collar, at the back and the sides: nobody looks in below the leaf"""
    m = n + 1; a, b = (coll.p[i * m:(i + 1) * m][side:-side].astype(float) for i in (0, 1)); q = np.concatenate([g.x[L], g.x[L[:1]]]).astype(float); d = np.diff(q, axis=0); t = np.clip(((a[:, None] - q[None, :-1]) * d[None]).sum(2) / (d * d).sum(1).clip(1e-12)[None], 0, 1); c = q[None, :-1] + t[..., None] * d[None]; e = c[np.arange(len(a)), np.linalg.norm(c - a[:, None], axis=2).argmin(1)]
    o = a - a.mean(0); o[:, 2] = 0; o = unit(o); e = np.where(((e - a) * o).sum(1, keepdims=True) > 0, e, a); S = Bvh(g.x, g.f); N_ = normals(S.p, S.f)
    def under_(p): k, u, _ = S.closest(p, .05); return np.where((k >= 0)[:, None], S.at(np.maximum(k, 0), u, S.p) - S.at(np.maximum(k, 0), u, N_) * .0014, p)
    rows = [a + (b - a) * .35, e - unit(b - a) * .0006, under_(e + o * .007), under_(e + o * .016)]; k = len(a); s = np.r_[0, np.cumsum(np.linalg.norm(np.diff(a, axis=0), axis=1))]; f = []
    for r in range(3):
        for i in range(k - 1): f += [(r * k + i, r * k + i + 1, (r + 1) * k + i + 1), (r * k + i, (r + 1) * k + i + 1, (r + 1) * k + i)]
    m = Mesh(np.concatenate(rows), np.array(f), np.concatenate([np.stack([s, np.full(k, h)], 1) for h in (.03, .02, .01, .0)]), mat=coll.mat)
    if (m.n @ unit(b - a).mean(0)).sum() < 0: m.f = m.f[:, ::-1].copy(); m.w = m.w[:, ::-1].copy(); m.renormal()
    m.c[:, :3] = coll.c[0, :3]; m.name = "collar"; return m


def push(B, q, gap, reach=.06):
    """points at least `gap` outside of a surface"""
    s = B.signed(q, reach); t, b_, d = B.closest(q, reach); m = (t >= 0) & (s < gap); n = normals(B.p, B.f); q = np.array(q, float); q[m] += B.at(t[m], b_[m], n) * (gap - s[m])[:, None]; return q


def rib(g, L, width, off=.0016, mat=None, n=36, tint=1.0):
    """band along an open edge: neck rib, cuff, turned hem"""
    p, nn = g.x[L], normals(g.x, g.f)[L].astype(float); p = np.concatenate([p, p[:1]]); nn = np.concatenate([nn, nn[:1]]); l = np.r_[0, np.cumsum(np.linalg.norm(np.diff(p, axis=0), axis=1))]; s = np.linspace(0, l[-1], n + 1)[:-1]; at = lambda a: np.stack([np.interp(s, l, a[:, k]) for k in range(3)], 1); q = at(p); no = unit(at(nn)); B = Bvh(g.x, g.f); N_ = normals(g.x, g.f)
    t = unit(np.roll(q, -1, 0) - np.roll(q, 1, 0)); inn = unit(np.cross(no, t)); r = q + inn * width; f, b, d = B.closest(r, .05); r = np.where((f >= 0)[:, None], B.at(np.maximum(f, 0), b, g.x), r); rn = unit(np.where((f >= 0)[:, None], B.at(np.maximum(f, 0), b, N_), no)); rows = [q - no * .001, q + no * off, r + rn * off, r - rn * .001]; P = np.concatenate(rows); U = np.concatenate([np.stack([s, np.full(n, w)], 1) for w in (0, off, off + width, 2 * off + width)]); F = []
    for a in range(3):
        for i in range(n): j = (i + 1) % n; F += [(a * n + i, a * n + j, (a + 1) * n + j), (a * n + i, (a + 1) * n + j, (a + 1) * n + i)]
    F = np.array(F); m = Mesh(P, F, U, mat=mat or g.mat); w = m.w.copy(); m.n = np.concatenate([unit(no - inn * .8), no, rn, unit(rn + inn * .8)]).astype(F32)
    if (np.cross(P[F[:, 1]] - P[F[:, 0]], P[F[:, 2]] - P[F[:, 0]]) * m.n[F[:, 0]]).sum() < 0: m.f = m.f[:, ::-1].copy(); m.w = m.w[:, ::-1].copy()
    m.c[:, :3] = tint; return m


def band(g, idx, width, off=.0022, mat=None, n=44, tint=1.0, mid=True):
    """like rib along an open line of border points; width: function of the share of the way 0..1 (collar and lapels)"""
    p = g.x[idx]; N_ = normals(g.x, g.f); nn = N_[idx].astype(float); l = np.r_[0, np.cumsum(np.linalg.norm(np.diff(p, axis=0), axis=1))]; s = np.linspace(0, l[-1], n); at = lambda a: np.stack([np.interp(s, l, a[:, k]) for k in range(3)], 1); q, no = at(p), unit(at(nn)); t = unit(np.gradient(q, axis=0)); inn = unit(np.cross(no, t)); B = Bvh(g.x, g.f); w = np.array([width(x) for x in s / l[-1]]); c, _, _ = B.closest(q + inn * .02, .05); inn = inn if np.linalg.norm(B.at(c, np.full((n, 2), 1 / 3, F32), g.x) - (q + inn * .02), axis=1).mean() < .012 else -inn
    def lay(d, o):
        r = q + inn * (w * d)[:, None]
        for _ in range(2): f, b, _ = B.closest(r, .08); r = np.where((f >= 0)[:, None], B.at(np.maximum(f, 0), b, g.x), r)
        m = unit(np.where((f >= 0)[:, None], B.at(np.maximum(f, 0), b, N_), no)); return r + m * o, m
    rows = [(q - no * .002, unit(no - inn * .8)), (q + no * off * 1.6, no)] + ([lay(.5, off * 1.9)] if mid else []) + [lay(1.0, off * 1.1)]; e, m = lay(1.0, -.001); rows.append((e, unit(m + inn * .8))); k = len(rows); P = np.concatenate([r[0] for r in rows]); d = [0, off] + ([.5] if mid else []) + [1, 1.05]; U = np.concatenate([np.stack([s, w * x if x > .01 or x == 0 else np.full(n, x)], 1) for x in d]); F = []
    for a in range(k - 1):
        for i in range(n - 1): F += [(a * n + i, a * n + i + 1, (a + 1) * n + i + 1), (a * n + i, (a + 1) * n + i + 1, (a + 1) * n + i)]
    F = np.array(F); m = Mesh(P, F, U, mat=mat or g.mat); m.n = np.concatenate([r[1] for r in rows]).astype(F32)
    if (np.cross(P[F[:, 1]] - P[F[:, 0]], P[F[:, 2]] - P[F[:, 0]]) * m.n[F[:, 0]]).sum() < 0: m.f = m.f[:, ::-1].copy(); m.w = m.w[:, ::-1].copy()
    m.c[:, :3] = tint; return m


def front_line(g, zmin):
    """border points of an open front in order: up one side, around the neck, down the other, above the height zmin of the rest pose"""
    best = max(loops(g.f), key=lambda L: (g.nl[L] > -.004).sum()); ok = (g.p[best, 2] > zmin) & ((g.fr[best] > -.006) | (g.nl[best] > -.006))
    if ok.all(): i = int(np.argmin(g.p[best, 2])); return np.r_[np.roll(best, -i), best[i]]
    n = len(ok); run = []
    for i in np.flatnonzero(ok & ~np.roll(ok, 1)): # longest piece of the closed line
        j = i
        while ok[j % n]: j += 1
        run = max(run, [best[q % n] for q in range(i, j)], key=len)
    return np.array(run)


def ribbon(path, S, width, thick, uv, tint, mat=ACC, off=.001):
    """strap that lies flat on a surface S (Bvh): four sides, turned towards the surface"""
    p = np.asarray(path, float); k = len(p); t = unit(np.gradient(p, axis=0)); c, b, _ = S.closest(p, .4); n = S.at(np.maximum(c, 0), b, normals(S.p, S.f)); n = np.pad(n, ((2, 2), (0, 0)), mode="edge"); n = unit(sum(n[j:j + k] for j in range(5))); w = unit(np.cross(n, t)); n = unit(np.cross(t, w)); n = np.where(((S.at(np.maximum(c, 0), b, normals(S.p, S.f)) * n).sum(1) < 0)[:, None], -n, n); q = p + n * off
    P = np.concatenate([q - w * width / 2, q - w * width * .42 + n * thick, q + w * width * .42 + n * thick, q + w * width / 2]); f = []
    for i in range(4):
        for j in range(k - 1): a, e = i * k + j, ((i + 1) % 4) * k + j; f += [(a, e, e + 1), (a, e + 1, a + 1)]
    m = Mesh(P, np.array(f), np.tile(uv, (len(P), 1)), mat=mat, n=np.concatenate([unit(n - w), unit(n * 2 - w), unit(n * 2 + w), unit(n + w)])); m.c[:, :3] = tint; f = m.f
    if (np.cross(P[f[:, 1]] - P[f[:, 0]], P[f[:, 2]] - P[f[:, 0]]) * m.n[f[:, 0]])[2 * (k - 1):4 * (k - 1)].sum() < 0: m.f = f[:, ::-1].copy(); m.w = m.w[:, ::-1].copy()
    return m


def math_cos(d): return float(np.cos(np.radians(d)))


# ================================================================ props (own simple shapes, plain cells of the atlas tinted by vertex colour)
def box(size, uv, tint, mat=ACC, bevel=.12, tex=None):
    """box with one bevel, centred; tex: (axis, sign, cell) puts a picture on one face"""
    s = np.asarray(size, float) / 2; bv = min(s) * bevel * 2; P, f, n, u = [], [], [], []
    for ax in range(3):
        for sg in (-1, 1):
            a, b = [(1, 2), (2, 0), (0, 1)][ax]; N_ = np.zeros(3); N_[ax] = sg; q = []
            for i, j in ((-1, -1), (1, -1), (1, 1), (-1, 1)): v = np.zeros(3); v[ax] = sg * s[ax]; v[a] = i * (s[a] - bv); v[b] = j * (s[b] - bv); q.append(v)
            q = q if sg > 0 else q[::-1]; o = len(P); P += q; n += [N_] * 4; f += [(o, o + 1, o + 2), (o, o + 2, o + 3)]; u += [uv] * 4
            if tex and tex[0] == ax and tex[1] == sg: U = atlas.cell(tex[2])(np.array([[(v[tex[3]] * tex[5] / s[tex[3]] + 1) / 2, (v[tex[4]] * tex[6] / s[tex[4]] + 1) / 2] for v in q])); u[-4:] = list(U)
    P = np.array(P); key = {}
    for i, v in enumerate(P): key.setdefault(tuple(np.sign(np.round(v, 6))), []).append(i)
    f2 = []
    for ax in range(3): # bevels along the edges
        a, b = [(1, 2), (2, 0), (0, 1)][ax]
        for i in (-1, 1):
            for j in (-1, 1):
                q = []
                for face, sgn in ((a, i), (b, j)):
                    for e in (-1, 1): k = [m for m in range(len(P)) if abs(n[m][face] - sgn) < .1 and np.sign(P[m][ax]) == e and np.sign(P[m][b if face == a else a]) == (j if face == a else i)]; q.append(k[0])
                t = [(q[0], q[1], q[3]), (q[0], q[3], q[2])]; d = np.zeros(3); d[a], d[b] = i, j
                if np.cross(P[q[1]] - P[q[0]], P[q[3]] - P[q[0]]) @ d < 0: t = [x[::-1] for x in t]
                f2 += t
    m = Mesh(P, np.array(f + f2), np.array(u), mat=mat, n=np.array(n)); m.c[:, :3] = tint; return m


def lathe(profile, uv, tint, mat=ACC, n=14, center=(0, 0, 0), axis=(0, 0, 1)):
    """turned shape: profile [(radius, height)]"""
    R = frame(axis, (1, .1, 0) if abs(axis[0]) < .9 else (0, 1, 0)); T = np.linspace(0, 2 * np.pi, n + 1)[:-1]; pr = np.array(profile, float); P = np.concatenate([h * R[:, 0] + r * (np.cos(T)[:, None] * R[:, 1] + np.sin(T)[:, None] * R[:, 2]) for r, h in pr]); f = []
    for a in range(len(pr) - 1):
        for i in range(n): p, q = a * n + i, a * n + (i + 1) % n; f += [(p, q, q + n), (p, q + n, p + n)]
    f = np.array(f); ok = np.linalg.norm(np.cross(P[f[:, 1]] - P[f[:, 0]], P[f[:, 2]] - P[f[:, 0]]), axis=1) > 1e-10; m = Mesh(P + np.asarray(center), f[ok], np.tile(uv, (len(P), 1)), mat=mat); m.c[:, :3] = tint; return m


def tube(path, r, uv, tint, mat=ACC, n=6, flat=1.0, close=False):
    """strap, cable, frame of glasses; flat < 1: a band"""
    p = np.asarray(path, float); k = len(p); t = unit(np.gradient(p, axis=0)); a = unit(np.cross(t, (0.03, .02, 1))); b = np.cross(t, a); T = np.linspace(0, 2 * np.pi, n + 1)[:-1]; P = np.concatenate([p + r * (np.cos(x) * a + flat * np.sin(x) * b) for x in T]); f = []
    for i in range(n):
        for j in range(k - 1): q, s = i * k + j, ((i + 1) % n) * k + j; f += [(q, s, s + 1), (q, s + 1, q + 1)]
    m = Mesh(P, np.array(f), np.tile(uv, (len(P), 1)), mat=mat); m.c[:, :3] = tint; c = p[np.tile(np.arange(k), n)]
    if (m.n * (m.p - c)).sum() < 0: m.f = m.f[:, ::-1].copy(); m.w = m.w[:, ::-1].copy(); m.renormal()
    return m
