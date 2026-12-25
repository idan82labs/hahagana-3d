"""Tree meshes: bark tubes with trunk flare, bent foliage cards, normals bent to clump and crown, occlusion through a voxel field of the leaves, wind weights, GLB writer.
Local frame z up, metres, origin on the ground at the trunk; glTF X = x, Y = z, Z = -y."""
import json, math, struct
import numpy as np
from common import *
from atlas import lay

_out = {}


class Cells:
    """card geometry data from the picture files (window metres, tight outline); uv stay local (0..1 of the window, v up) until the export"""
    def __init__(s): s.c, s.ids = {}, []
    def __getitem__(s, n):
        if n not in s.c:
            f = next(d / f"{n}.npz" for d in (CELL, FAR) if (d / f"{n}.npz").exists()); z = np.load(f); s.c[n] = dict(name=n, a=z["a"], win=z["win"].astype(float), id=len(s.ids)); s.ids.append(n)
        return s.c[n]
    def outline(s, n, ny, thr=60, levels=None):
        """tight strip around the opaque pixels -> y[ny+1], xl, xr (metres, from the lowest to the highest row)"""
        c = s[n]; key = (n, ny, None if levels is None else tuple(levels))
        if key in _out: return _out[key]
        a = c["a"] > thr; h, w = a.shape; x0, y0, x1, y1 = c["win"]; rows = np.nonzero(a.any(1))[0]; L = np.argmax(a[rows], 1) - .8; R = w - np.argmax(a[rows][:, ::-1], 1) + .8; top, bot = rows[0] - .8, rows[-1] + 1.8; yy = rows + .5
        def fit(lv):
            j = np.clip(np.searchsorted(lv, yy, side="right") - 1, 0, len(lv) - 2); t = (yy - lv[j]) / np.maximum(lv[j + 1] - lv[j], 1e-6); o = []
            for e, sg in ((L, -1.), (R, 1.)):
                v = np.full(len(lv), -1e9); q = e * sg
                for k in range(len(lv)): m = np.abs(yy - lv[k]) <= max(1.5, .10 * (bot - top) / (len(lv) - 1)); v[k] = q[m].max() if m.any() else -1e9
                v = np.where(v < -1e8, np.interp(lv, yy, q), v)
                lim = 2.5 if sg < 0 else w + 2.5; v = np.minimum(v, lim)                         # never into the neighbour in the atlas
                for _ in range(160):
                    d = q - (v[j] * (1 - t) + v[j + 1] * t); k = int(np.argmax(d))
                    if d[k] <= .05: break
                    n2 = (1 - t[k]) ** 2 + t[k] ** 2; v[j[k]] += d[k] * (1 - t[k]) / n2; v[j[k] + 1] += d[k] * t[k] / n2; v = np.minimum(v, lim)
                o.append(v * sg)
            return o, float(np.trapezoid(o[1] - o[0], lv))
        if levels is None:
            lv = np.linspace(top, bot, ny + 1); best = (*fit(lv), lv); g = rng_of("outline", n, ny)
            for i in range(0 if ny == 1 else 60 * (ny - 1)):
                l = best[2].copy(); q = g.integers(1, ny); l[q] = np.clip(l[q] + g.normal() * .15 * (bot - top), l[q - 1] + 3, l[q + 1] - 3); f = fit(l)
                if f[1] < best[1]: best = (*f, l)
        else: lv = top + (bot - top) * (1 - np.asarray(levels, float))[::-1]; best = (*fit(lv), lv)
        (xl, xr), _, lv = best; f = lambda q: x0 + q / w * (x1 - x0); _out[key] = tuple(v[::-1].copy() for v in (y1 - lv / h * (y1 - y0), f(xl), f(xr))); return _out[key]
    def share(s, n, ny=2):
        """opaque share inside the tight outline and leaf area of the card (m2)"""
        c = s[n]; y, a, b = s.outline(n, ny); x0, y0, x1, y1 = c["win"]; m = float((c["a"] > 127).mean()) * (x1 - x0) * (y1 - y0); return m / max(1e-9, float(np.trapezoid(b - a, y))), m


CE = Cells()


class Mesh:
    """one material; K = per triangle: cell id (foliage) or -1"""
    def __init__(s): s.a, s.f, s.k, s.n = [], [], [], 0
    def add(s, P, N, U, C, W, F, cell=-1):
        n = len(P); s.a.append(np.column_stack([P, N, U, np.broadcast_to(C, (n, 4)), np.broadcast_to(W, (n, 2)), np.full(n, float(cell))])); s.f.append(np.asarray(F, np.int64).reshape(-1, 3) + s.n); s.k.append(np.full(len(s.f[-1]), cell)); s.n += n; return s
    def done(s): return np.concatenate(s.a), np.concatenate(s.f)
    @property
    def tris(s): return sum(len(f) for f in s.f)


# ---------------------------------------------------------------- bark
def rdp_rank(P, w):
    """Ramer-Douglas-Peucker for every tolerance at once: the largest t with which a point is still needed when the line may stray by t * w"""
    v = np.zeros(len(P)); v[[0, -1]] = np.inf; st = [(0, len(P) - 1, np.inf)]
    while st:
        a, b, top = st.pop()
        if b - a < 2: continue
        d = P[b] - P[a]; l = np.linalg.norm(d); q = P[a + 1:b] - P[a]; h = np.linalg.norm(q - np.outer(np.clip(q @ d / max(l * l, 1e-12), 0, 1), d), axis=1) / w[a + 1:b]; k = int(np.argmax(h)); t = min(top, float(h[k])); k += a + 1; v[k] = t
        if t > 1e-3: st += [(a, k, t), (k, b, t)]
    return v


def tube(m, P, R, sides, tile=(1, 1), flare=None, bumps=None, tint=(1, 1, 1), wind=None, ph=0.0, v0=0.0, ao=1.0, collar=0.0, close=False, rough_ring=0.0, r=None, foot=0.0, level=None):
    """bark along a polyline.  flare = (amount, height, [(lobes, strength, phase)…]) for the foot, bumps(theta, length, point) -> relative radius change; whole texture repeats round the stem, v keeps the texture square; up to the height `foot` twice as many sides (round outline on the ground); level = None: as it always was, a number: slopes by true length (rings need no even spacing) and rings that lie flat on the ground and follow the axis from this height on (long roots of tilted rings would cross)"""
    P, R = np.asarray(P, float), np.asarray(R, float).copy(); n = len(P); T = np.empty_like(P); T[1:-1] = unit(P[2:] - P[1:-1]) + unit(P[1:-1] - P[:-2]); T[0] = P[1] - P[0]; T[-1] = P[-1] - P[-2]; T = unit(T); T = T if not level else unit(lerp(UP, T, smoothstep(0, level, np.maximum(P[:, 2], 0))[:, None])); L = np.r_[0, np.cumsum(np.linalg.norm(np.diff(P, axis=0), axis=1))]
    if collar: R = R * (1 + collar * np.exp(-L / np.maximum(R[0] * 2.2, 1e-4)))
    X = np.empty_like(P); x = ortho(T[0], (.2, .9, .1) if abs(T[0][2]) > .6 else UP)[0]
    for i in range(n): x = unit(x - T[i] * (x @ T[i])); X[i] = x
    Y = np.cross(T, X); W = np.zeros((n, 2)) if wind is None else np.column_stack([np.clip(wind, 0, 1), np.full(n, ph % 1)]); k = max(1, round(2 * math.pi * float(np.average(R, weights=np.gradient(L) + 1e-6)) / tile[0])); f = k * tile[0] / np.maximum(2 * np.pi * R, 1e-4); f = np.minimum(f, f.min() * 3); v = v0 + np.r_[0, np.cumsum(np.diff(L) * (f[1:] + f[:-1]) / 2)]
    def shell(q):
        """positions, normals, uv, colour of all rings with q sides"""
        th = np.arange(q + 1) / q * 2 * np.pi; c, s = np.cos(th), np.sin(th); rad = np.repeat(R[:, None], q + 1, 1)
        if flare:
            a, h, lob = flare; z = np.maximum(P[:, 2], 0); e = np.exp(-z / h)[:, None]; e2 = np.exp(-z / (h * 2.6))[:, None]; w = sum(k[1] * np.cos(k[0] * th + k[2] + .25 * z[:, None]) for k in lob); rad = rad * (1 + a * e * (1 + w) + .16 * e2 * w)
        if bumps: rad = rad * (1 + bumps(th[None], L[:, None], P))
        rad[:, -1] = rad[:, 0]; Q = P[:, None] + rad[..., None] * (c[None, :, None] * X[:, None] + s[None, :, None] * Y[:, None])
        du = (np.roll(Q[:, :-1], -1, 1) - np.roll(Q[:, :-1], 1, 1)); du = np.concatenate([du, du[:, :1]], 1); dv = (np.gradient(Q, axis=0) if level is None else np.gradient(Q, L + np.arange(n) * 1e-6, axis=0)) if n > 2 else np.repeat((Q[1] - Q[0])[None], 2, 0); N = unit(np.cross(du, dv)); sg = (N * (Q - P[:, None])).sum(-1); sg = np.sign(sg if level is None else np.broadcast_to(sg.sum(), sg.shape)); N = N * np.where(sg == 0, 1, sg)[..., None]
        C = np.concatenate([np.broadcast_to(np.asarray(tint, float).reshape(-1, 1, 3) if np.ndim(tint) == 2 else np.asarray(tint, float), (n, q + 1, 3)), np.broadcast_to(np.asarray(ao, float).reshape(-1, 1, 1) if np.ndim(ao) else ao, (n, q + 1, 1))], 2); return [Q, N, np.dstack([np.broadcast_to(th / (2 * np.pi) * k * tile[0], (n, q + 1)), np.repeat(v[:, None], q + 1, 1)]), C]
    def put(S, a, b):
        """rings a..b"""
        Q, N, uv, C = (x[a:b + 1] for x in S); w = Q.shape[1]; i, j = np.meshgrid(np.arange(b - a), np.arange(w - 1), indexing="ij"); i = (i * w + j).ravel(); F = np.concatenate([np.stack([i, i + 1, i + w + 1], 1), np.stack([i, i + w + 1, i + w], 1)]); q = Q.reshape(-1, 3); g = np.cross(q[F[0, 1]] - q[F[0, 0]], q[F[0, 2]] - q[F[0, 0]])
        if g @ N.reshape(-1, 3)[F[0, 0]] < 0: F = F[:, ::-1]
        m.add(q, N.reshape(-1, 3), uv.reshape(-1, 2), C.reshape(-1, 4), np.repeat(W[a:b + 1], w, 0), F)
    S = shell(sides); j = min(int(np.searchsorted(P[:, 2], foot)), n - 1) if foot else 0
    if j:
        D = shell(sides * 2)
        for a, b in zip(D, S): a[j, ::2] = b[j]; a[j, 1::2] = (b[j, 1:] + b[j, :-1]) / 2         # the last fine ring lies on the first coarse one: no gap
        D[1][j] = unit(D[1][j]); put(D, 0, j)
    put(S, j, n - 1); Q = S[0]
    if close: th = np.arange(sides + 1) / sides * 2 * np.pi; m.add(np.vstack([P[-1:], Q[-1]]), np.repeat(T[-1:], sides + 2, 0), np.vstack([[0, 0], np.column_stack([np.cos(th), np.sin(th)]) * R[-1]]), np.r_[np.asarray(tint, float).ravel()[-3:], 1.], W[-1], [(0, q + 1, q + 2) for q in range(sides)])
    return m


# ---------------------------------------------------------------- foliage cards
class Cards:
    """list of cards of one material"""
    def __init__(s): s.d = {k: [] for k in ("cell", "p", "d", "u", "s", "curl", "fold", "twist", "tint", "ph", "w", "k", "sx")}
    def add(s, cell, p, d, u, scale=1.0, curl=0.0, fold=0.0, twist=0.0, tint=(1, 1, 1), ph=0.0, w=0.0, k=0, sx=1.0):
        for a, v in zip(s.d.values(), (cell, p, d, u, scale, curl, fold, twist, tint, ph, w, k, sx)): a.append(v)
    def done(s): return {k: np.array(v) if k == "cell" else np.array(v, float) for k, v in s.d.items()}
    def __len__(s): return len(s.d["p"])


def card_grid(cell, D, ny, nx, levels=None):
    """vertices (n, ny+1, nx+1, 3), geometric normals, local uv for the cards D (dict of rows) of one cell"""
    y, xl, xr = CE.outline(cell, ny, levels=levels); q = np.linspace(0, 1, nx + 1); X = xl[:, None] * (1 - q) + xr[:, None] * q; Yy = np.repeat(y[:, None], nx + 1, 1); x0, y0, x1, y1 = CE[cell]["win"]; U = np.stack([(X - x0) / (x1 - x0), (Yy - y0) / (y1 - y0)], -1)
    n = len(D["p"]); S = D["s"][:, None, None]; L = max(y[-1], 1e-6); t = np.clip(Yy / L, 0, 1)[None]; cu, fo, tw = (D[k][:, None, None] for k in ("curl", "fold", "twist")); x = X[None] * S * D["sx"][:, None, None]; z = np.abs(x) * np.sin(fo); x = x * np.cos(fo) * np.ones_like(z); a = cu * t; sm = np.abs(cu) < 1e-3; Rr = L * S / np.where(sm, 1, cu); yb = np.where(sm | (Yy[None] < 0), Yy[None] * S, Rr * np.sin(a)); zb = np.where(sm | (Yy[None] < 0), 0, -Rr * (1 - np.cos(a)))
    ny_, nz_ = np.sin(a) * np.ones_like(z), np.cos(a) * np.ones_like(z); nx_ = -np.sign(X)[None] * np.sin(fo) * np.ones_like(z); yb, zb = yb + z * ny_, zb + z * nz_; c, w = np.cos(tw * t), np.sin(tw * t); x, zb = x * c - zb * w, x * w + zb * c; nx_, nz_ = nx_ * c - nz_ * w, nx_ * w + nz_ * c
    A, B, C = (v[:, None, None] for v in ortho(D["d"], D["u"])); P = D["p"][:, None, None] + x[..., None] * A + yb[..., None] * B + zb[..., None] * C; G = unit(nx_[..., None] * A + ny_[..., None] * B + nz_[..., None] * C); return P, G, np.broadcast_to(U, P.shape[:3] + (2,)), t


def grid_faces(ny, nx): j, i = np.meshgrid(np.arange(ny), np.arange(nx), indexing="ij"); a = (j * (nx + 1) + i).ravel(); w = nx + 1; return np.stack([np.stack([a, a + 1, a + w + 1], 1), np.stack([a, a + w + 1, a + w], 1)], 1).reshape(-1, 3)


def foliage(m, cards, outward, res=(2, 1), bend=.75, field=None, tipwind=.12, ao=(.12, 1.0, 1.0), ao_w=None, shade=.0, cell_res=None):
    """cards -> mesh.  outward(P, k) = bent normal; ao = (floor, ceiling, gamma) applied to the mean transmittance through `field`"""
    D = cards.done() if isinstance(cards, Cards) else cards
    for cell in sorted(set(D["cell"])):
        ny, nx = (cell_res or {}).get(cell, res); q = {k: v[D["cell"] == cell] for k, v in D.items()}; P, G, U, t = card_grid(cell, q, ny, nx); n, h, w = P.shape[:3]; O = outward(P.reshape(-1, 3), np.repeat(q["k"].astype(int), h * w)).reshape(P.shape); s = np.sign((G * O).sum(-1).mean((1, 2))); s[s == 0] = 1; G = G * s[:, None, None, None]; N = unit(G * (1 - bend) + O * bend)
        g = (N * G).sum(-1, keepdims=True); N = unit(N + G * np.maximum(0, .06 - g))                                             # never past the edge of the card: the renderer flips normals of back faces
        A = np.ones((n, h, w)) if field is None else field.light(P.reshape(-1, 3)).reshape(n, h, w); A = np.clip(ao[0] + (ao[1] - ao[0]) * A ** ao[2], 0, 1); T = np.broadcast_to(q["tint"][:, None, None], P.shape) * (1 - shade * (1 - A))[..., None]; W = np.stack([np.clip(q["w"][:, None, None] + tipwind * t * q["s"][:, None, None], 0, 1) * np.ones((n, h, w)), np.broadcast_to(q["ph"][:, None, None] % 1, (n, h, w))], -1)
        F = grid_faces(ny, nx); F = np.concatenate([(F if e > 0 else F[:, ::-1]) + i * h * w for i, e in enumerate(s)]); m.add(P.reshape(-1, 3), N.reshape(-1, 3), U.reshape(-1, 2), np.concatenate([T, A[..., None]], -1).reshape(-1, 4), W.reshape(-1, 2), F, CE[cell]["id"])
    return m


def finish(m, P, G, U, F, outward, bend, tint, ao, wind, ph, cell):
    """one free-form leaf surface (n, 3): faces and normals turned outwards, normals bent"""
    O = outward if np.ndim(outward) == 2 else np.broadcast_to(outward, P.shape); g = np.sign((G * O).sum(-1).mean()) or 1.0; G = G * g; F = np.asarray(F) if g > 0 else np.asarray(F)[:, ::-1]; N = unit(G * (1 - bend) + O * bend); N = unit(N + G * np.maximum(0, .06 - (N * G).sum(-1, keepdims=True))); m.add(P, N, U, np.column_stack([np.broadcast_to(tint, P.shape), np.broadcast_to(ao, len(P))]), np.column_stack([np.clip(np.broadcast_to(wind, len(P)), 0, 1), np.full(len(P), ph % 1)]), F, CE[cell]["id"])


def frond(m, cell, pts, up, fold=.4, wide=1.0, outward=None, bend=.35, tint=(1, 1, 1), ao=1.0, wind=None, ph=0.0, t0=0.0, roll=0.0, cols=2):
    """feather leaf along the polyline pts (k+1 points); fold = V angle of the two halves against the plane (rad), roll = twist at the tip"""
    pts = np.asarray(pts, float); k = len(pts) - 1; lv = np.linspace(t0, 1, k + 1); y, xl, xr = CE.outline(cell, k, levels=lv) if t0 == 0 else cut(cell, lv); x0, y0, x1, y1 = CE[cell]["win"]; T = np.gradient(pts, axis=0); X, Y, Z = ortho(T, up)
    if roll: a = roll * np.linspace(0, 1, k + 1) ** 1.5; X, Z = X * np.cos(a)[:, None] + Z * np.sin(a)[:, None], Z * np.cos(a)[:, None] - X * np.sin(a)[:, None]
    q = np.stack([xl, np.zeros(k + 1), xr], 1) if cols == 2 else np.stack([xl, xr], 1); f = np.broadcast_to(fold, k + 1)[:, None]; P = pts[:, None] + (q * wide * np.cos(f))[..., None] * X[:, None] + (np.abs(q) * wide * np.sin(f))[..., None] * Z[:, None]; G = unit(Z[:, None] * np.cos(f)[..., None] - (np.sign(q) * np.sin(f))[..., None] * X[:, None]); U = np.stack([(q - x0) / (x1 - x0), np.repeat(((y - y0) / (y1 - y0))[:, None], q.shape[1], 1)], -1)
    n = q.shape[1]; O = Z if outward is None else outward(pts); O = np.repeat(O[:, None], n, 1).reshape(-1, 3); w = np.repeat((np.linspace(.1, .7, k + 1) if wind is None else np.asarray(wind, float))[:, None], n, 1).ravel(); a = ao(P.reshape(-1, 3)) if callable(ao) else ao; finish(m, P.reshape(-1, 3), G.reshape(-1, 3), U.reshape(-1, 2), grid_faces(k, n - 1), O, bend, tint, a, w, ph, cell)


def cut(cell, lv):
    """outline of the part of a frond above lv[0]"""
    k = len(lv) - 1; y, a, b = CE.outline(cell, 24, levels=np.linspace(0, 1, 25)); q = y[0] + (y[-1] - y[0]) * np.asarray(lv); f = lambda v, g: np.array([g(v[(y >= q[max(i - 1, 0)] - 1e-6) & (y <= q[min(i + 1, k)] + 1e-6)].tolist() + [np.interp(q[i], y, v)]) if i < k else np.interp(q[i], y, v) for i in range(k + 1)]); return q, f(a, min), f(b, max)


def fan(m, cell, hinge, d, up, scale=1.0, cone=.35, droop=.6, ns=7, nr=2, spread=118, outward=None, bend=.3, tint=(1, 1, 1), ao=1.0, wind=(.4, .8), ph=0.0, vfold=.25):
    """palmate leaf: polar grid round the hinge; cone = rise of the rays, droop = bend of the tips, vfold = fold along the middle ray"""
    x0, y0, x1, y1 = CE[cell]["win"]; a = CE[cell]["a"]; h, w = a.shape; ppm = w / (x1 - x0); X, Y, Z = (np.asarray(v, float) for v in ortho(d, up)); th = np.radians(np.linspace(-spread, spread, ns + 1)); key = ("fan", cell, ns, spread)
    if key not in _out:
        yy, xx = np.nonzero(a > 90); px, py = x0 + (xx + .5) / ppm, y1 - (yy + .5) / ppm; R, A = np.hypot(px, py), np.arctan2(px, py); r = np.zeros(ns + 1); j = np.clip(np.searchsorted(th, A) - 1, 0, ns - 1); dt = th[1] - th[0]; u = (A - th[j]) / dt
        for _ in range(60):
            # radius of the chord polygon at this angle
            ra, rb = r[j], r[j + 1]; lim = ra * rb * math.sin(dt) / np.maximum(ra * np.sin(u * dt) + rb * np.sin((1 - u) * dt), 1e-6) if r.max() > 0 else np.zeros(len(R)); e = R - lim; k = int(np.argmax(e))
            if e[k] < .004: break
            r[j[k]] = max(r[j[k]], min(R[k] / math.cos(dt / 2) * (1 if r.max() == 0 else .5) + .5 * r[j[k]], R[k] * 1.12)); r[j[k] + 1] = max(r[j[k] + 1], min(R[k] / math.cos(dt / 2) * (1 if r.max() == 0 else .5) + .5 * r[j[k] + 1], R[k] * 1.12))
        ex = np.stack([np.sin(th), np.cos(th)], 1); mx = np.min(np.stack([np.where(ex[:, 0] > 0, x1 / np.maximum(ex[:, 0], 1e-6), -x0 / np.maximum(-ex[:, 0], 1e-6)), np.where(ex[:, 1] > 0, y1 / np.maximum(ex[:, 1], 1e-6), -y0 / np.maximum(-ex[:, 1], 1e-6))]), 0); _out[key] = np.minimum(r, mx)
    r = _out[key]; q = np.array([0, *np.linspace(.52, 1, nr)]) if nr > 1 else np.array([0, 1.]); L = r[:, None] * q[None, 1:] * scale; c, s = np.cos(th)[:, None], np.sin(th)[:, None]; b = droop * q[None, 1:] ** 2; up_ = cone * (1 - np.abs(th) / math.pi * .5)[:, None]; hor = L * np.cos(up_) * (1 - .30 * b ** 2); ver = L * (np.sin(up_) - .55 * b) + np.abs(s) * L * vfold
    P = np.concatenate([np.asarray(hinge, float)[None], (np.asarray(hinge, float) + (hor * s)[..., None] * X + (hor * c)[..., None] * Y + ver[..., None] * Z).reshape(-1, 3)]); uv = np.concatenate([[[0, 0]], np.stack([r[:, None] * q[None, 1:] * s, r[:, None] * q[None, 1:] * c], -1).reshape(-1, 2)]); U = np.stack([(uv[:, 0] - x0) / (x1 - x0), (uv[:, 1] - y0) / (y1 - y0)], 1); F = [(0, 1 + i * nr, 1 + (i + 1) * nr) for i in range(ns)] + [t for i in range(ns) for k in range(nr - 1) for e in [1 + i * nr + k] for t in ((e, e + 1, e + nr + 1), (e, e + nr + 1, e + nr))]
    F = np.array(F); G = np.zeros_like(P); fn = np.cross(P[F[:, 1]] - P[F[:, 0]], P[F[:, 2]] - P[F[:, 0]]); [np.add.at(G, F[:, k], fn) for k in range(3)]; G = unit(G); sg = np.sign((G @ Z).mean()) or 1; G = G * sg; F = F if (fn @ Z).mean() > 0 else F[:, ::-1]
    O = np.broadcast_to(Z, P.shape) if outward is None else outward(P); wd = wind[0] + (wind[1] - wind[0]) * np.r_[0, np.tile(q[1:], ns + 1)]; finish(m, P, G, U, F, O, bend, tint, ao(P) if callable(ao) else ao, wd, ph, cell)


class Field:
    """voxel field of leaf area: how much of the sky is seen from a point"""
    def __init__(s, cards, cell=.28, G=.5, extra=None, dirs=48, up=.35):
        D = cards.done() if isinstance(cards, Cards) else cards; s.c, s.dirs, s.up = cell, dirs, up; Q, A = [], []
        for c in sorted(set(D["cell"])): q = {k: v[D["cell"] == c] for k, v in D.items()}; P = card_grid(c, q, 3, 2)[0]; M = (P[:, :-1, :-1] + P[:, 1:, 1:]) / 2; Q.append(M.reshape(-1, 3)); A.append(np.repeat(CE.share(c)[1] * q["s"] ** 2 * q["sx"] / 6, 6))
        if extra is not None: Q.append(extra[0]); A.append(extra[1])
        Q, A = np.concatenate(Q), np.concatenate(A); s.lo = Q.min(0) - 2 * cell; n = np.ceil((Q.max(0) + 2 * cell - s.lo) / cell).astype(int); g = np.zeros(n); f = (Q - s.lo) / cell - .5; i = np.floor(f).astype(int); f -= i
        for k in range(8): o = np.array([k & 1, k >> 1 & 1, k >> 2]); w = np.prod(np.where(o, f, 1 - f), 1); np.add.at(g, tuple((i + o).T), w * A * G / cell ** 3)
        s.g = g; s.area = A.sum()
    def light(s, P): return transmit(P, s.g, s.lo, s.c, s.dirs, .6, lambda D: np.maximum(0, s.up + (1 - s.up) * D[:, 2]) + .06)


# ---------------------------------------------------------------- output
def occlude_bark(m, field, floor=.10, ground=.35):
    """multiplies the bark occlusion with the light that comes through the crown"""
    for a in m.a: z = np.maximum(a[:, 2], 0); a[:, 11] = np.clip(a[:, 11] * (floor + (1 - floor) * field.light(a[:, :3] + a[:, 3:6] * .12)) * (1 - ground * np.exp(-z / .35)), 0, 1)
    return m


def lift(a):
    """occlusion as the renderer needs it.  The field knows only the leaves above a point; the light from the open sides and from the ground is missing, and the renderer multiplies with the occlusion of the leaf picture and of the screen: without this, shaded crowns and trunks are black"""
    return .22 + .78 * np.clip(a, 0, 1) ** .75


def read_glb(path, lod=0):
    """a level of a finished GLB -> {material: (vertex rows with atlas uv, faces)}, the format of look.direct"""
    b = Path(path).read_bytes(); k = int.from_bytes(b[12:16], "little"); J = json.loads(b[20:20 + k]); B = b[28 + k:]; T = {5126: np.float32, 5123: np.uint16, 5125: np.uint32, 5121: np.uint8, 5122: np.int16, 5120: np.int8}; W = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4}; top = {np.uint8: 255, np.uint16: 65535, np.int16: 32767, np.int8: 127}; o = {}
    def acc(i): a = J["accessors"][i]; v = J["bufferViews"][a["bufferView"]]; d = np.dtype(T[a["componentType"]]); w = W[a["type"]]; r = np.lib.stride_tricks.as_strided(np.frombuffer(B, np.uint8, offset=v.get("byteOffset", 0) + a.get("byteOffset", 0)), (a["count"], d.itemsize * w), (v.get("byteStride", 0) or d.itemsize * w, 1)).copy().view(d).reshape(a["count"], w).astype(float); return r / top[d.type] if a.get("normalized") else r
    for q in J["meshes"][next(n for n in J["nodes"] if n.get("name") == f"LOD{lod}")["mesh"]]["primitives"]:
        g = q["attributes"]; X, N, U, C = (acc(g[n]) for n in ("POSITION", "NORMAL", "TEXCOORD_0", "COLOR_0")); a = np.zeros((len(X), 15)); a[:, 0], a[:, 1], a[:, 2] = X[:, 0], -X[:, 2], X[:, 1]; a[:, 3], a[:, 4], a[:, 5] = N[:, 0], -N[:, 2], N[:, 1]; a[:, 6:8] = U[:, :2]; a[:, 8:12] = C; m = J["materials"][q["material"]]["name"]; a[:, 14] = 0 if m.startswith(("leaf", "petal", "tree_far")) else -1; o[m] = (a, acc(q["indices"]).astype(int).reshape(-1, 3))
    return o


def write_glb(path, lods, kind="near", extras=None, roots=None):
    """lods = [{material: Mesh}] under one node; with roots = [names] every entry is a model of its own"""
    L = lay(kind); W, H = L["size"]; names = CE.ids; B, V, A, G = bytearray(), [], [], []; mats = sorted({m for l in lods for m in l})
    def view(b, tgt, stride=None):
        while len(B) % 4: B.append(0)
        v = dict(buffer=0, byteOffset=len(B), byteLength=len(b), target=tgt); v.update({"byteStride": stride} if stride else {}); B.extend(b); V.append(v); return len(V) - 1
    def acc(v, ct, typ, n, norm=False, lo=None, hi=None): a = dict(bufferView=v, componentType=ct, count=n, type=typ); a.update({"normalized": True} if norm else {}); a.update({"min": lo, "max": hi} if lo else {}); A.append(a); return len(A) - 1
    nodes, meshes, tris, box = [], [], [], []
    for i, l in enumerate(lods):
        prims, nt = [], 0
        for mat in sorted(l):
            a, f = l[mat].done(); id_ = np.round(a[:, 14]).astype(int); U = a[:, 6:8].copy(); fol = id_[0] >= 0
            if fol:
                R = np.array([L["cells"][n]["rect"] if n in L["cells"] else (0, 0, 1, 1) for n in names], float)[id_]; U = np.column_stack([(R[:, 0] + U[:, 0] * R[:, 2]) / W, 1 - (R[:, 1] + (1 - U[:, 1]) * R[:, 3]) / H])
            P = np.column_stack([a[:, 0], a[:, 2], -a[:, 1]]).astype(np.float32); N = unit(np.column_stack([a[:, 3], a[:, 5], -a[:, 4]])); n = len(P); box.append((P.min(0), P.max(0))); q = lambda v, k, t: np.clip(np.round(v * k), -k, k).astype(t); C = q(np.clip(a[:, 8:12], 0, 1), 255, np.uint8); w2 = q(np.clip(a[:, 12:14], 0, 1), 255, np.uint8)
            at = dict(POSITION=acc(view(P.tobytes(), 34962, 12), 5126, "VEC3", n, lo=P.min(0).tolist(), hi=P.max(0).tolist()), NORMAL=acc(view(np.column_stack([q(N, 127, np.int8), np.zeros(n, np.int8)]).tobytes(), 34962, 4), 5120, "VEC3", n, True))
            at["TEXCOORD_0"] = acc(view(np.clip(np.round(U * 65535), 0, 65535).astype(np.uint16).tobytes(), 34962, 4), 5123, "VEC2", n, True) if fol else acc(view(U.astype(np.float32).tobytes(), 34962, 8), 5126, "VEC2", n)
            at["COLOR_0"] = acc(view(C.tobytes(), 34962, 4), 5121, "VEC4", n, True); at["_WIND"] = acc(view(np.column_stack([w2, np.zeros((n, 2), np.uint8)]).tobytes(), 34962, 4), 5121, "VEC2", n, True); big = n > 65535; ix = acc(view(f.astype(np.uint32 if big else np.uint16).tobytes(), 34963), 5125 if big else 5123, "SCALAR", f.size)
            prims.append(dict(attributes=at, indices=ix, material=mats.index(mat))); nt += len(f)
        meshes.append(dict(name=roots[i] if roots else f"{path.stem}_LOD{i}", primitives=prims)); nodes.append(dict(name=roots[i] if roots else f"LOD{i}", mesh=i)); tris.append(int(nt))
    lo, hi = np.min([b[0] for b in box], 0), np.max([b[1] for b in box], 0)
    J = dict(asset=dict(version="2.0", generator="status trees"), extensionsUsed=["KHR_mesh_quantization"], extensionsRequired=["KHR_mesh_quantization"], scene=0, scenes=[dict(nodes=list(range(len(nodes))) if roots else [len(nodes)])], nodes=nodes if roots else nodes + [dict(name=path.stem, children=list(range(len(nodes))), extras=extras or {})], meshes=meshes, materials=[dict(name=m, doubleSided=not m.startswith("bark"), pbrMetallicRoughness=dict(metallicFactor=0)) for m in mats], accessors=A, bufferViews=V, buffers=[dict(byteLength=len(B))])
    j = json.dumps(J, separators=(",", ":")).encode(); j += b" " * (-len(j) % 4); B.extend(b"\0" * (-len(B) % 4)); path.write_bytes(struct.pack("<III", 0x46546C67, 2, 28 + len(j) + len(B)) + struct.pack("<II", len(j), 0x4E4F534A) + j + struct.pack("<II", len(B), 0x004E4942) + bytes(B)); return tris, [float(v) for v in (lo[0], -hi[2], lo[1], hi[0], -lo[2], hi[1])]
