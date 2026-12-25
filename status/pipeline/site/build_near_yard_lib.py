"""Helpers of build_near_yard.py: weathered vertex colours, ribbed sheets, wall skins, windows, rubble, railings, fences, proxies.

Everything works in frame B (metres, z up).  Colour lives in COLOR_0 (linear rgb = tint and dirt, a = ambient occlusion): the materials
(data/materials.d/site_near_yard.json) are neutral white, so one draw call carries many paints.
"""
import json, math, sys
from pathlib import Path

import numpy as np

ST = Path(__file__).resolve().parents[2]
for _q in ("pipeline/lib", "pipeline/site"): sys.path.insert(0, str(ST / _q)) if str(ST / _q) not in sys.path else None
import frames as F, ground_model as GM
from meshkit import Kit, _norm, ccw, triangulate

OBJ = json.loads((ST / "data/site/objects.json").read_text())
HOUSE = {b["id"]: b for b in OBJ["buildings"]}
LINE = {f["id"]: f for f in OBJ["fences"] + OBJ["walls"]}
MATS = {k: v for k, v in json.loads((ST / "data/materials.d/site_near_yard.json").read_text()).items() if not k.startswith("_")}
gz, tz = GM.ground_z, GM.top_z


# ---------------------------------------------------------------- colour
def lin(h):
    if not isinstance(h, str): return np.asarray(h, float)
    c = np.array([int(h.lstrip("#")[i:i + 2], 16) / 255 for i in (0, 2, 4)]); return np.where(c <= .04045, c / 12.92, ((c + .055) / 1.055) ** 2.4)


def col(mat, hx, k=1.0, ao=1.0):
    """vertex colour that makes `mat` look like the sRGB colour hx (k = brightness)"""
    return np.r_[np.minimum(1, lin(hx) * k / MATS.get(mat, {}).get("_avg", .86)), ao]


def K(p, mat, hx, k=1.0, ao=1.0):
    """set the default colour of part p, return the material: p.box(c, size, K(p, "yard_sheet", "#2f6fa8"))"""
    p.color = col(mat, hx, k, ao); return mat


def vn(x, y, seed=0.0):
    """value noise 0..1"""
    x, y = np.asarray(x, float), np.asarray(y, float); i, j = np.floor(x), np.floor(y); a, b = x - i, y - j; a, b = a * a * (3 - 2 * a), b * b * (3 - 2 * b)
    h = lambda i, j: np.modf(np.abs(np.sin(i * 127.1 + j * 311.7 + seed * 74.7)) * 43758.5453)[0]
    return (h(i, j) * (1 - a) + h(i + 1, j) * a) * (1 - b) + (h(i, j + 1) * (1 - a) + h(i + 1, j + 1) * a) * b


def fbm(x, y, seed=0.0, o=3):
    x, y = np.asarray(x, float), np.asarray(y, float); return sum(vn(x * 2 ** i, y * 2 ** i, seed + i * 7.3) * .5 ** i for i in range(o)) / sum(.5 ** i for i in range(o))


def ss(a, b, x): t = np.clip((np.asarray(x, float) - a) / (b - a), 0, 1); return t * t * (3 - 2 * t)
def rnd(*q): return float(np.modf(abs(math.sin(sum(v * k for v, k in zip(q, (12.9898, 78.233, 37.719, 9.151))))) * 43758.5453)[0])
def mix(a, b, t): t = np.asarray(t, float)[..., None]; return a * (1 - t) + b * t


def weather(mat, base, seed=0, foot=.45, foot_h=.5, foot_c="#7d7567", top=.3, top_h=.7, top_c="#6f6b64", streak=.35, var=.10, patches=(), rust=()):
    """colour function for skin(): f(s, z, h0, h1) with h0 = height above the ground, h1 = distance below the upper edge.
    patches = (s0, s1, z0, z1, colour), rust = (s, z_top, length, strength): brown runs"""
    b, fc, tc = lin(base), lin(foot_c), lin(top_c)

    def f(s, z, h0, h1):
        n = fbm(s * .9, z * .9, seed); c = b * (1 + var * 2 * (n[..., None] - .5))
        for s0, s1, z0, z1, h in patches: c = np.where(((s > s0) & (s < s1) & (z > z0) & (z < z1))[..., None], lin(h) * (1 + .08 * (n[..., None] - .5)), c)
        w = foot * np.exp(-np.maximum(h0, 0) / (foot_h * (.5 + 1.0 * vn(s * 1.7, 0, seed + 3)))); c = mix(c, fc, w)
        st = vn(s * 3.1, z * .25, seed + 9) ** 2; w = top * np.exp(-np.maximum(h1, 0) / (top_h * (.3 + 1.6 * vn(s * 2.3, 0, seed + 5)))) * (1 - streak + streak * 2 * st); c = mix(c, tc, np.clip(w, 0, .9))
        for s0, zt, l, k in rust: c = mix(c, lin("#7a4526"), np.clip(k * np.exp(-((s - s0) / .07) ** 2) * (z < zt + .02) * np.clip(1 - (zt - z) / l, 0, 1), 0, 1))
        ao = 1 - .42 * np.exp(-np.maximum(h0, 0) / .28) - .30 * np.exp(-np.maximum(h1, 0) / .30)
        return np.concatenate([np.clip(c / MATS[mat]["_avg"], 0, 1), np.clip(ao, .2, 1)[..., None]], -1)
    return f


# ---------------------------------------------------------------- surfaces
def _smooth(P):
    """vertex normals of a grid patch; where the surface shrinks to a point or an edge (poles, folds) the normals of the neighbours count"""
    N = np.cross(np.gradient(P, axis=1), np.gradient(P, axis=0)); L = np.linalg.norm(N, axis=-1); bad = L < 1e-9 + 1e-5 * L.max(); N = N / np.where(bad, 1, L)[..., None]; N[bad] = 0
    for _ in range(max(P.shape[:2])):
        if not bad.any(): break
        Q = np.pad(N, ((1, 1), (1, 1), (0, 0))); S = Q[1:-1, :-2] + Q[1:-1, 2:]; S = np.where(np.linalg.norm(S, axis=-1, keepdims=True) > 1e-6, S, Q[:-2, 1:-1] + Q[2:, 1:-1]); l = np.linalg.norm(S, axis=-1); ok = bad & (l > 1e-6)
        if not ok.any(): N[bad] = (0, 0, 1.0); break
        N[ok] = S[ok] / l[ok][:, None]; bad = bad & ~ok
    for j in range(P.shape[1]):                                                                                                          # a pole: one common normal
        if np.ptp(P[:, j], axis=0).max() < 1e-6: v = N[:, j].sum(0); N[:, j] = v / np.linalg.norm(v) if np.linalg.norm(v) > 1e-6 else (0, 0, 1.0)
    return N


def grid(p, mat, P, uv, c=None, flip=False, N=None, skip=None):
    """parametric patch: P (n, m, 3); normal = d/dm x d/dn unless flip; shared smooth vertices"""
    P = np.asarray(P, float); n, m = P.shape[:2]
    if N is None: N = _smooth(P) * (-1 if flip else 1); flip = not flip                                                                  # with given normals `flip` only turns the winding
    i = np.arange(n * m).reshape(n, m); a, b, d, e = i[:-1, :-1], i[:-1, 1:], i[1:, 1:], i[1:, :-1]; ok = np.ones((n - 1, m - 1), bool) if skip is None else ~skip; a, b, d, e = a[ok], b[ok], d[ok], e[ok]
    T = np.concatenate([np.stack([a, b, d], 1), np.stack([a, d, e], 1)]) if flip else np.concatenate([np.stack([a, d, b], 1), np.stack([a, e, d], 1)])
    Q = P.reshape(-1, 3); ar = np.linalg.norm(np.cross(Q[T[:, 1]] - Q[T[:, 0]], Q[T[:, 2]] - Q[T[:, 0]]), axis=1); T = T[ar > 1e-6]; u, inv = np.unique(T, return_inverse=True)
    C = None if c is None else np.broadcast_to(np.asarray(c, float), (n, m, 4)).reshape(-1, 4)[u]; p.tris(mat, Q[u], np.asarray(uv, float).reshape(-1, 2)[u], inv.reshape(-1, 3), np.broadcast_to(np.asarray(N, float), (n, m, 3)).reshape(-1, 3)[u], C)


class WF:
    """frame of a wall a -> b (left to right seen from outside): s along it, t outward, z up"""
    def __init__(s, a, b): s.a, s.b = np.asarray(a[:2], float), np.asarray(b[:2], float); s.L = float(np.hypot(*(s.b - s.a))); s.d = (s.b - s.a) / s.L; s.n = np.array([s.d[1], -s.d[0]]); s.rot = math.degrees(math.atan2(s.d[1], s.d[0]))
    def xy(w, s, t=0.0): s, t = np.asarray(s, float), np.asarray(t, float); return w.a + s[..., None] * w.d + t[..., None] * w.n
    def P(w, s, t, z): s, t, z = np.broadcast_arrays(np.asarray(s, float), t, z); return np.concatenate([w.xy(s, t), np.asarray(z, float)[..., None]], -1)
    def quad(w, p, mat, s0, s1, z0, z1, t=0.0, uv=None): p.quad(mat, w.P(s0, t, z0), w.P(s1, t, z0), w.P(s1, t, z1), w.P(s0, t, z1), uv or [(s0, z0), (s1, z0), (s1, z1), (s0, z1)])
    def box(w, p, mat, s0, s1, t0, t1, z0, z1, faces="oilrtb"):
        """box in wall coordinates; faces: o(ut) i(n) l(eft) r(ight) t(op) b(ottom)"""
        q = lambda s, t, z: w.P(s, t, z); S, T, Z = s1 - s0, t1 - t0, z1 - z0; f = {"o": ((s0, t1, z0), (s1, t1, z0), (s1, t1, z1), (s0, t1, z1), S, Z), "i": ((s1, t0, z0), (s0, t0, z0), (s0, t0, z1), (s1, t0, z1), S, Z), "l": ((s0, t0, z0), (s0, t1, z0), (s0, t1, z1), (s0, t0, z1), T, Z),
             "r": ((s1, t1, z0), (s1, t0, z0), (s1, t0, z1), (s1, t1, z1), T, Z), "t": ((s0, t1, z1), (s1, t1, z1), (s1, t0, z1), (s0, t0, z1), S, T), "b": ((s0, t0, z0), (s1, t0, z0), (s1, t1, z0), (s0, t1, z0), S, T)}
        for k in faces: a, b, c, d, W, H = f[k]; p.quad(mat, q(*a), q(*b), q(*c), q(*d), [(s0, z0), (s0 + W, z0), (s0 + W, z0 + H), (s0, z0 + H)])


def skin(p, mat, w, s0, s1, z0, z1, holes=(), t=0.0, ds=.5, dz=.5, c=None, inside=False, zg=None):
    """outer face of a wall with openings; z0, z1 numbers or functions of s; c = colour function (weather)"""
    f0 = z0 if callable(z0) else lambda s: np.full(np.shape(s), float(z0)); f1 = z1 if callable(z1) else lambda s: np.full(np.shape(s), float(z1))
    S = np.unique(np.round(np.r_[np.linspace(s0, s1, max(2, int(math.ceil((s1 - s0) / ds)) + 1)), [q for h in holes for q in h[:2] if s0 < q < s1]], 4)); a, b = float(f0(S).min()), float(f1(S).max())
    Z = np.unique(np.round(np.r_[np.linspace(a, b, max(2, int(math.ceil((b - a) / dz)) + 1)), [q for h in holes for q in h[2:4] if a < q < b]], 4)); s, z = np.meshgrid(S, Z, indexing="ij"); lo, hi = f0(S)[:, None], f1(S)[:, None]; z = np.clip(z, lo, hi)
    ms, mz = (s[:-1, :-1] + s[1:, 1:]) / 2, (z[:-1, :-1] + z[1:, 1:] + z[1:, :-1] + z[:-1, 1:]) / 4; sk = np.zeros(ms.shape, bool)
    for h in holes: sk |= (ms > h[0]) & (ms < h[1]) & (mz > h[2]) & (mz < h[3])
    P = w.P(s, t, z); g = (gz(P[..., 0] + w.n[0] * .3, P[..., 1] + w.n[1] * .3) if zg is None else zg); C = c(s, z, z - g, hi - z) if callable(c) else c if c is not None else p.color
    grid(p, mat, P, np.stack([s, z], -1), C, flip=inside, N=np.r_[w.n, 0] * (-1 if inside else 1), skip=sk)


def reveal(p, mat, w, s0, s1, z0, z1, d, sill=True):
    """four inner faces of an opening, depth d behind the wall face"""
    q = w.P; Q = [(q(s0, 0, z0), q(s0, -d, z0), q(s0, -d, z1), q(s0, 0, z1)), (q(s1, -d, z0), q(s1, 0, z0), q(s1, 0, z1), q(s1, -d, z1)), (q(s0, 0, z1), q(s0, -d, z1), q(s1, -d, z1), q(s1, 0, z1))]
    for x in Q + ([(q(s0, -d, z0), q(s0, 0, z0), q(s1, 0, z0), q(s1, -d, z0))] if sill else []): p.quad(mat, *x)


def window(p, w, s0, s1, z0, z1, wall=("yard_render", "#d9d2c3"), frame="#e9e9e6", n=2, d=.10, bar=.05, glass="window_dark", sill=.04, slide=True, sill_c=None):
    """window set back d behind the wall face: reveals, frame, n sashes, glass, projecting sill"""
    reveal(p, K(p, wall[0], wall[1], .82, .75), w, s0, s1, z0, z1, d); m = K(p, "yard_sheet", frame, 1, .85)
    for a, b, lo, hi in ((s0, s1, z0, z0 + bar), (s0, s1, z1 - bar, z1), (s0, s0 + bar, z0 + bar, z1 - bar), (s1 - bar, s1, z0 + bar, z1 - bar)): w.box(p, m, a, b, -d - .02, -d + .035, lo, hi, "olrtb")
    W = (s1 - s0 - 2 * bar) / n
    for i in range(n):
        a = s0 + bar + i * W; t = -d + (.015 if i % 2 and slide else 0)
        for q0, q1, lo, hi in ((a, a + bar * .8, z0 + bar, z1 - bar), (a + W - bar * .8, a + W, z0 + bar, z1 - bar), (a, a + W, z0 + bar, z0 + bar * 1.8), (a, a + W, z1 - bar * 1.8, z1 - bar)): w.box(p, m, q0, q1, t - .02, t + .012, lo, hi, "olrtb")
        p.color = None; w.quad(p, glass, a + bar * .5, a + W - bar * .5, z0 + bar, z1 - bar, t - .005)
    if sill: w.box(p, K(p, "yard_concrete", sill_c or wall[1], .95), s0 - .05, s1 + .05, -.02, sill, z0 - .05, z0, "olrtb")


def boards(p, w, s0, s1, z0, z1, t, side=1, base="#d9dad4", seed=0, joint=1.25, ds=.0625, rows=12, foot=.75, top=.70, rust=.7, strip="#868b8a", screws=True, zg=None):
    """flat painted sheets of `joint` m side by side (the last one is cut), seen from the side `side` (1 = outward): every sheet with its own shade and lean, rain marks from the upper edge, dirt at the foot, rust beside
    some joints; a cover strip on every joint, a row of screws above, in the middle and below"""
    m = "yard_sheet"; av = MATS[m]["_avg"]; J = [s0 + i * joint for i in range(int(math.ceil((s1 - s0) / joint - .12)))] + [s1]; H = z1 - z0; zg = z0 if zg is None else zg; b0, dirt, wash, brown = lin(base), lin("#6f6656"), lin("#77746a"), lin("#7a4526"); fr = np.unique(np.r_[0, .02, .055, .11, .19, np.linspace(.3, .8, max(2, rows - 9)), .88, .945, .98, 1])
    for i, (a, b) in enumerate(zip(J[:-1], J[1:])):
        e = np.array([0, .022, .032, .055]); S = np.unique(np.round(np.r_[a + e, b - e, np.linspace(a + .055, b - .055, max(2, int(round((b - a - .11) / ds)) + 1))], 4)); s, f = np.meshgrid(S, fr, indexing="ij"); z = z0 + f * H; h0, h1 = z - zg, z1 - z; r = lambda k: rnd(i, seed, k); near = np.minimum(s - a, b - s)
        c = b0 * (1 + .20 * (r(1) - .5) + .20 * (fbm(s * .9 + 9 * r(2), z * 1.2, seed)[..., None] - .5)) * (1 + np.array([.02, 0, -.03]) * (r(3) - .4))                      # shade and tint of the sheet
        run = ss(.30, .92, vn(s * 11, z * .35, seed + 5)) * (.30 + .90 * vn(s * 2.1, 0, seed + 6)); c = mix(c, wash, np.clip(1.25 * top * run * np.exp(-h1 / (.25 + 1.9 * vn(s * 5, 0, seed + 7))) + .30 * top * np.exp(-h1 / .05), 0, .8))
        c = mix(c, dirt, np.clip(foot * np.exp(-h0 / (.10 + .34 * vn(s * 2.7, 0, seed + 8))) * (.55 + .7 * vn(s * 17, z * 2, seed + 9)), 0, .85)); g = [ss(.45, .9, rnd(i + q, seed, 11)) for q in (0, 1)]; c = mix(c, brown, np.clip(rust * np.where(s - a < b - s, g[0], g[1]) * np.exp(-np.maximum(near - .022, 0) / .022) * vn(s * 0, z * 2.6, seed + 12 + i) * 1.4, 0, .8))
        c = c * (1 - .55 * np.exp(-((near - .024) / .008) ** 2))[..., None]; ao = 1 - .30 * np.exp(-h0 / .12) - .25 * np.exp(-h1 / .05); N = _norm(np.r_[w.n * side + w.d * .020 * (r(4) - .5), .020 * (r(5) - .5)]); grid(p, m, w.P(s, t, z), np.stack([s, z], -1), np.concatenate([np.clip(c / av, 0, 1), np.clip(ao, .2, 1)[..., None]], -1), flip=side < 0, N=N)
        if screws:
            for v in (.07, H / 2, H - .07):
                for q in np.linspace(a + .09, b - .09, 4): x = t + .003 * side; o = .011; k = [w.P(q - o, x, z0 + v - o), w.P(q + o, x, z0 + v - o), w.P(q + o, x, z0 + v + o), w.P(q - o, x, z0 + v + o)]; p.quad(K(p, m, ("#6d6f6e", "#7b5a44")[rnd(q, v, seed) < .35 * rust]), *(k if side > 0 else k[::-1]))
    for i, q in enumerate(J[1:-1]): a, b = sorted((t, t + .010 * side)); w.box(p, K(p, m, strip, .9 + .2 * rnd(i, seed, 21)), q - .022, q + .022, a, b, z0, z1, "olrtb" if side > 0 else "ilrtb")


# ---------------------------------------------------------------- ribbed sheets
def _span(poly, U, V, u):
    """interval of the convex polygon along V at the stations u"""
    q = np.asarray(poly, float); a, b = q @ U, q @ V; lo, hi = np.full(len(u), np.inf), np.full(len(u), -np.inf)
    for i in range(len(q)):
        j = (i + 1) % len(q); u0, u1 = a[i], a[j]
        if abs(u1 - u0) < 1e-9: continue
        k = (u >= min(u0, u1) - 1e-9) & (u <= max(u0, u1) + 1e-9); v = b[i] + (b[j] - b[i]) * (u - u0) / (u1 - u0); lo[k] = np.minimum(lo[k], v[k]); hi[k] = np.maximum(hi[k], v[k])
    return lo, hi


def ribs(p, mat, poly, V, zf, base="#f2f3f2", pitch=.337, h=.030, cut=(.74, .06, .14, .06), rows=2, segs=2, seed=0, dirt=.16, dirt_c="#8f887a", rust=.0, under=True, old=.0, step=.004, zones=(), per=3):
    """trapezoidal roof sheets over the convex plan polygon.  Ribs run along the plan vector V, zf(x, y) = roof plane.  Sheets are `per` ribs wide, every
    sheet has its own lap height; zones = ((u0, u1, colour), ...) in metres across; dirt: streaks and valleys, rust: brown lower edge, old: patchy age"""
    V = np.asarray(V, float) / np.hypot(*V); U = np.array([V[1], -V[0]]); q = np.asarray(ccw(poly), float); a = q @ U; u0, u1 = a.min() + 1e-6, a.max() - 1e-6; n = int(math.ceil((u1 - u0) / pitch)); B0 = lin(base); D = lin(dirt_c); av = MATS[mat]["_avg"]
    e = np.r_[0, np.cumsum(cut)][:4]; X = np.array([u0 + (i + e[j]) * pitch for i in range(n) for j in range(4)] + [u0 + n * pitch]); HH = np.array([0, 0, h, h] * n + [0], float); X = np.minimum(X, u1); L, Rr = _span(q, U, V, X); gx = 1e-3; G = np.array([zf(*(q[0] + (gx, 0))) - zf(*q[0]), zf(*(q[0] + (0, gx))) - zf(*q[0])]) / gx; N0 = _norm(np.r_[-G, 1.0]); U3 = _norm(np.r_[U, G @ U])
    f = np.nonzero(X[1:] - X[:-1] > 1e-5)[0]; m = len(f); du, dh = X[f + 1] - X[f], HH[f + 1] - HH[f]; nr = _norm(N0[None] * du[:, None] - U3[None] * dh[:, None]); r01 = np.linspace(0, 1, segs + 1); PP, NN, UV, CC, II = [], [], [], [], []; k0 = 0; sheet = np.floor(f / (4 * per)); kind = f % 4
    hs = lambda k: np.modf(np.abs(np.sin(sheet * 12.9898 + k * 78.233 + seed)) * 43758.5453)[0]; cutv = [np.zeros(m)] + [(r + .18 + .64 * hs(r + 5)) / rows for r in range(rows - 1)] + [np.ones(m)]; bc = np.tile(B0, (m, 1)); lift = np.array([.86, .93, 1, .93])[kind]
    for z0, z1, c in zones: bc[(X[f] - u0 >= z0) & (X[f] - u0 < z1)] = lin(c)
    for r in range(rows):
        t = cutv[r][:, None] + (cutv[r + 1] - cutv[r])[:, None] * r01[None]
        for s in (0, 1):
            u, lo, hi, hh = X[f + s], L[f + s], Rr[f + s], HH[f + s]; v = lo[:, None] + (hi - lo)[:, None] * t; x = u[:, None] * U[0] + v * V[0]; y = u[:, None] * U[1] + v * V[1]; P = np.stack([x, y, zf(x, y) + hh[:, None] + r * step], -1); PP.append(P); NN.append(np.broadcast_to(nr[:, None], P.shape)); UV.append(np.stack([np.broadcast_to(u[:, None], v.shape), v], -1))
            g = fbm(x * .35, y * .35, seed + 1); sk = vn(u[:, None] * 2.2, v * .16, seed + 2); w = dirt * (.35 + 1.3 * sk * (1 - .55 * t)) * np.array([1.3, 1.2, .5, 1.0])[kind][:, None] + old * ss(.45, .75, g) * .5; c = bc[:, None] * (1 + (hs(r + 1) - .5)[:, None, None] * .06 + (g[..., None] - .5) * .08); c = mix(c, D, np.clip(w, 0, .85))
            if rust: c = mix(c, lin("#7c4a2a"), np.clip(rust * ss(.10, 0, t) * (.2 + 1.3 * vn(u[:, None] * 1.3, 0, seed + 4)), 0, .8))
            CC.append(np.concatenate([np.clip(c / av, 0, 1), np.broadcast_to(lift[:, None, None], c.shape[:2] + (1,))], -1))
        i = np.arange(2 * m * (segs + 1)).reshape(2, m, segs + 1) + k0; a, b, c_, d = i[0, :, :-1].ravel(), i[1, :, :-1].ravel(), i[1, :, 1:].ravel(), i[0, :, 1:].ravel(); II += [np.stack([a, b, c_], 1), np.stack([a, c_, d], 1)]; k0 += 2 * m * (segs + 1)
    I = np.concatenate(II); P = np.concatenate([x.reshape(-1, 3) for x in PP]); N = np.concatenate([x.reshape(-1, 3) for x in NN]); I = I if np.cross(P[I[0, 1]] - P[I[0, 0]], P[I[0, 2]] - P[I[0, 0]])[2] > 0 else I[:, ::-1]
    p.tris(mat, P, np.concatenate([x.reshape(-1, 2) for x in UV]), I, N, np.concatenate([x.reshape(-1, 4) for x in CC]))
    ii = np.arange(n) * 4; ii = ii[ii + 4 < len(X)]; E, IE, NE = [], [], []; k = 0                                                     # open rib ends
    for end, sg in ((L, -1), (Rr, 1)):
        s = np.stack([ii + 1, ii + 2, ii + 3, ii + 4], 1); x = X[s][..., None] * U + end[s][..., None] * V; z = zf(x[..., 0], x[..., 1]) + HH[s] + (0 if sg < 0 else step * (rows - 1)); Q = np.concatenate([x, z[..., None]], -1).reshape(-1, 3); j = np.arange(len(s))[:, None] * 4; T = np.concatenate([j + [[0, 1, 2]], j + [[0, 2, 3]]]); nn = np.r_[V * sg, 0]
        if len(s): a = Q[T[0]]; T = T if np.cross(a[1] - a[0], a[2] - a[0]) @ nn > 0 else T[:, ::-1]; E.append(Q); IE.append(T + k); NE.append(np.tile(nn, (len(Q), 1))); k += len(Q)
    if E: E = np.concatenate(E); p.tris(mat, E, E[:, :2], np.concatenate(IE), np.concatenate(NE), np.r_[np.clip(B0 * .75 / av, 0, 1), .7])
    if under: v, t = triangulate(poly); p.tris(mat, np.c_[v, zf(v[:, 0], v[:, 1]) - .012], v, t[:, ::-1], np.tile(-N0, (len(v), 1)), np.r_[np.clip(B0 * .62 / av, 0, 1), .55])


def shed_plane(part):
    """z(x, y) of a survey roof {"kind": "shed", "low_edge", "z_low", "z_high"} and the plan vector up the slope"""
    r = part["roof"]; a, b = (np.array(q, float) for q in r["low_edge"]); d = (b - a) / np.hypot(*(b - a)); n = np.array([-d[1], d[0]]); q = np.asarray(part["poly"], float); h = (q - a) @ n; n, h = (n, h) if abs(h.max()) > abs(h.min()) else (-n, -h); H = h.max()
    return (lambda x, y: r["z_low"] + (r["z_high"] - r["z_low"]) * ((np.asarray(x, float) - a[0]) * n[0] + (np.asarray(y, float) - a[1]) * n[1]) / H), n


def sheet_wall(p, mat, w, s0, s1, z0, z1, base, t=0.0, pitch=.25, h=.028, cut=(.56, .10, .24, .10), dz=(0, .12, .45, 1), seed=0, both=False, var=.06, rust=.35, foot=.4, holes=(), blocks=1.0, colours=None, inner="#b9bdbb", ao_top=0.0):
    """vertical ribbed sheets in the frame of a wall; z0, z1 = numbers or functions of s; sheets `blocks` m wide with their own shade; both = also the back"""
    f0 = z0 if callable(z0) else lambda s: np.full(np.shape(s), float(z0)); f1 = z1 if callable(z1) else lambda s: np.full(np.shape(s), float(z1)); n = max(1, int(round((s1 - s0) / pitch))); pt = (s1 - s0) / n; e = np.r_[0, np.cumsum(cut)][:4]; X, H = [], []
    for i in range(n): X += [s0 + (i + q) * pt for q in e]; H += [0, 0, h, h]
    X.append(s1); H.append(0); X, H = np.array(X), np.array(H, float); fr = np.asarray(dz, float); m = len(X) - 1; sh = np.floor((.5 * (X[1:] + X[:-1]) - s0) / blocks).astype(int); up = colours if colours else [base]
    BC = np.array([lin(up[int(rnd(i, seed, 3) * len(up)) % len(up)]) * (1 + var * 2 * (rnd(i, seed, 1) - .5)) for i in range(sh.max() + 1)])[sh]; zt_j = np.array([(rnd(i, seed, 8) - .5) for i in range(sh.max() + 1)])[sh]
    dv, dhh = X[1:] - X[:-1], H[1:] - H[:-1]; nn = _norm(np.stack([-dhh, dv], 1))                                                          # in (s, t)
    for side in ((1, -1) if both else (1,)):
        P, C, UV = [], [], []
        for j in (0, 1):
            x, hh = X[j:m + j], H[j:m + j]; lo, hi = f0(x), f1(x) + .03 * zt_j * (1 if both else 0); z = lo[:, None] + (hi - lo)[:, None] * fr[None]; P.append(w.P(np.broadcast_to(x[:, None], z.shape), t + hh[:, None] - (.004 if side < 0 else 0), z)); UV.append(np.stack([np.broadcast_to(x[:, None], z.shape), z], -1))
            gq = P[-1]; h0 = z - gz(gq[..., 0], gq[..., 1]); q = vn(x[:, None] * 1.9, z * .4, seed + 5 + side); c = BC[:, None] if side > 0 else (BC * 0 + lin(inner))[:, None]; c = c * (1 + .10 * (fbm(x[:, None] * .7, z, seed + 1) - .5))[..., None]; c = mix(np.broadcast_to(c, z.shape + (3,)), lin("#80786b"), np.clip(foot * np.exp(-np.maximum(h0, 0) / .35) * (.4 + 1.2 * q), 0, .9))
            c = mix(c, lin("#7a4a2b"), np.clip(rust * np.exp(-np.maximum(h0, 0) / .10) * ss(.35, .8, vn(x[:, None] * .8, 0, seed + 2)) + rust * .6 * np.exp(-np.maximum(hi[:, None] - z, 0) / .06) * ss(.6, .9, vn(x[:, None] * 1.1, 3, seed + 2)), 0, .85)); ao = 1 - .35 * np.exp(-np.maximum(h0, 0) / .3) - ao_top * np.exp(-np.maximum(hi[:, None] - z, 0) / .4)
            C.append(np.concatenate([np.clip(c / MATS[mat]["_avg"], 0, 1), (ao * np.array([.9, .95, 1, .95])[np.arange(m) % 4][:, None])[..., None]], -1))
        k = len(fr); i = np.arange(2 * m * k).reshape(2, m, k); ok = np.broadcast_to((dv > 1e-5)[:, None], (m, k - 1)).copy(); xm = .5 * (X[1:] + X[:-1]); zm = .5 * (P[0][:, 1:, 2] + P[0][:, :-1, 2])
        for q in holes: ok &= ~((xm > q[0]) & (xm < q[1]))[:, None] | ~((zm > q[2]) & (zm < q[3]))
        a, b, c_, d = i[0, :, :-1][ok], i[1, :, :-1][ok], i[1, :, 1:][ok], i[0, :, 1:][ok]; T = np.concatenate([np.stack([a, b, c_], 1), np.stack([a, c_, d], 1)]); N = np.concatenate([nn[:, :1] * w.d + nn[:, 1:] * w.n, np.zeros((m, 1))], 1) * side
        p.tris(mat, np.concatenate([q.reshape(-1, 3) for q in P]), np.concatenate([q.reshape(-1, 2) for q in UV]), T if side > 0 else T[:, ::-1], np.tile(np.repeat(N, k, 0), (2, 1)), np.concatenate([q.reshape(-1, 4) for q in C]))


def corr(p, w, s0, s1, z0, z1, base, seed=0, inside=False, t=0.0, foot=.5, rust=.6, holes=(), ds=1.0, dz=.7, ao=1.0):
    """ribbed sheets as a flat skin (material yard_corr, ribs in the texture) with dirt and rust in the vertex colours"""
    b = lin(base)

    def f(s, z, h0, h1):
        c = b * (1 + .10 * (rnd(seed) - .5) + .12 * (vn(np.floor(s), 0, seed) - .5) + .12 * (fbm(s * .6, z * .7, seed) - .5))[..., None]; c = mix(c, lin("#7d766a"), np.clip(foot * np.exp(-np.maximum(h0, 0) / .4) * (.4 + 1.2 * vn(s * 1.7, 0, seed + 2)), 0, .9)); c = mix(c, lin("#7a4a2b"), np.clip(rust * np.exp(-np.maximum(h0, 0) / .14) * ss(.3, .8, vn(s * .8, 1, seed + 4)), 0, .85)); return np.concatenate([np.clip(c / MATS["yard_corr"]["_avg"], 0, 1), (ao * (1 - .35 * np.exp(-np.maximum(h0, 0) / .3)))[..., None]], -1)
    skin(p, "yard_corr", w, s0, s1, z0, z1, holes, t, ds, dz, f, inside)


# ---------------------------------------------------------------- polylines
class Path2:
    """polyline with arc length"""
    def __init__(s, pts, z=None): s.p = np.asarray(pts, float)[:, :2]; s.l = np.hypot(*(s.p[1:] - s.p[:-1]).T); s.s = np.r_[0, np.cumsum(s.l)]; s.L = float(s.s[-1]); s.z = None if z is None else np.asarray(z, float)
    def at(s, q): return np.stack([np.interp(q, s.s, s.p[:, 0]), np.interp(q, s.s, s.p[:, 1])], -1)
    def zat(s, q): return np.interp(q, s.s, s.z)
    def dir(s, q): i = np.clip(np.searchsorted(s.s, q, side="right") - 1, 0, len(s.l) - 1); d = (s.p[i + 1] - s.p[i]) / s.l[i][..., None]; return d


def bars(p, mat, A, B, r, c, lower=None, n=4):
    """many thin bars A -> B (N x 3) with n sides: 2 n shared vertices, 2 n triangles each, no caps"""
    A, B = np.asarray(A, float), np.asarray(B, float); d = _norm(B - A); ref = np.where(np.abs(d[:, 2:3]) < .9, [[0, 0, 1.0]], [[1.0, 0, 0]]); s = _norm(np.cross(d, ref)); u = np.cross(s, d); R = np.broadcast_to(np.asarray(r, float), (len(A),))[:, None]; P, N = [], []
    for q in (A, B):
        for a, b in ((math.cos(t), math.sin(t)) for t in np.arange(n) * 2 * math.pi / n): o = s * a + u * b; P.append(q + o * R); N.append(o)
    P, N = np.stack(P, 1), np.stack(N, 1); i = np.arange(len(A))[:, None] * 2 * n; T = []
    for j in range(n): k = (j + 1) % n; T += [i + [[j, k, k + n]], i + [[j, k + n, j + n]]]
    T = np.concatenate(T); Q = P.reshape(-1, 3); a = Q[T[0]]; T = T if np.cross(a[1] - a[0], a[2] - a[0]) @ (N.reshape(-1, 3)[T[0]].sum(0)) > 0 else T[:, ::-1]; L = np.linalg.norm(B - A, axis=1); uv = np.zeros((len(A), 2 * n, 2)); uv[:, n:, 1] = L[:, None]; uv[:, :, 0] = np.tile(np.arange(n) * .02, 2)
    C = np.broadcast_to(np.asarray(c, float), (len(A), 4))[:, None].repeat(2 * n, 1).copy()
    if lower is not None: C[:, :n, :3] *= lower
    p.tris(mat, Q, uv.reshape(-1, 2), T, N.reshape(-1, 3), C.reshape(-1, 4))


def pickets(p, path, foot, h=1.1, post=2.0, gap=.11, c="#26292d", seed=0):
    """flat steel railing on a coping: posts, double top rail, bottom rail, pickets; foot(s) = height of the coping"""
    m = "yard_steel"; n = max(1, int(round(path.L / post))); S = np.linspace(0, path.L, n + 1); X = path.at(S); Z = foot(S); C = col(m, c)
    q = lambda s, z: np.c_[path.at(s), foot(s) + z]
    for s, x, z in zip(S, X, Z): d = path.dir(np.array([s]))[0]; p.box((*x, z - .05), (.04, .04, h + .10), K(p, m, c, 1 + .3 * rnd(s, seed)), math.degrees(math.atan2(d[1], d[0])), faces="xXyYZ")
    for z, r in ((h, .02), (h - .12, .016), (.10, .016)): bars(p, m, q(S[:-1], z), q(S[1:], z), r * 1.2, C)
    a = np.concatenate([np.linspace(s0, s1, int(round((s1 - s0) / gap)) + 1)[1:-1] for s0, s1 in zip(S[:-1], S[1:])]); bars(p, m, q(a, .10), q(a, h - .12), .010, C, n=3)


def rubble(p, path, top, bot, size=(.40, .25), seed=0, out=1, depth=.05, tints=("#d8c7a6", "#c9b38c", "#e0d6c0", "#b98f63", "#cdbfa6", "#a88a68"), s_range=None, mortar="#c8bda8", dirt=.35, base=.0, var=(.78, 1.12)):
    """squared rubble on one face of a wall along a path (out = +1: right of the walking direction).  Pillow stones, 8 vertices each, before a mortar skin that reaches `base` deeper"""
    r = np.random.default_rng(int(seed * 97 + 5)); a, b = s_range or (0, path.L); m = "yard_stone"; S = np.linspace(a, b, max(2, int((b - a) / 1.2) + 1)); d = path.dir(S); n = np.stack([d[:, 1], -d[:, 0]], 1) * out; t0, b0 = top(S), bot(S); X = path.at(S)
    fr = np.linspace(0, 1, 5); P = np.stack([np.c_[X, b0 - base * (f == 0) + (t0 - b0) * f] for f in fr], 1); c = np.concatenate([np.tile(lin(mortar) * .95 / MATS[m]["_avg"], (len(S), 5, 1)), np.full((len(S), 5, 1), .85)], -1); c[:, 0, 3] = .4; grid(p, m, P, np.stack([np.broadcast_to(S[:, None], P.shape[:2]), P[..., 2]], -1), c, N=np.concatenate([n, np.zeros((len(n), 1))], 1)[:, None], flip=out < 0)
    H = float((t0 - b0).max()); rows = max(1, int(round(H / size[1]))); hs = r.uniform(.75, 1.25, rows); zz = np.r_[0, np.cumsum(hs / hs.sum())] * H; Q, NN, CC, UV = [], [], [], []; tl = [lin(q) for q in tints]
    wob = lambda q, j: 0.0 if j in (0, rows) else 1.0 * size[1] * float(vn(q / size[0] * .62, j * 3.7, seed) - .5)                              # courses run in waves, corners are uneven
    for j in range(rows):
        s = a - r.uniform(0, size[0])
        while s < b:
            l = size[0] * r.uniform(.55, 1.5); s0, s1 = max(a, s) + .014, min(b, s + l) - .014; s += l
            if s1 - s0 < .07: continue
            sm = np.array([(s0 + s1) / 2]); zt, zb = float(top(sm)[0]), float(bot(sm)[0]); hh = zt - zb; lo_ = [zb + zz[j] + wob(q, j) + .012 for q in (s0, s1)]; hi_ = [min(zt - .004, zb + zz[j + 1] + wob(q, j + 1) - .012) for q in (s0, s1)]; z0, z1 = min(lo_), max(hi_)
            if min(hi_[0] - lo_[0], hi_[1] - lo_[1]) < .06: continue
            dd = path.dir(sm)[0]; nn = np.r_[np.array([dd[1], -dd[0]]) * out, 0]; k = .022 + .25 * .05; dep = depth * r.uniform(.6, 1.3); e = np.r_[dd, 0]; up = np.array([0, 0, 1.0]); x = path.at(np.array([s0, s1])); jt = r.uniform(-.10, .10, (4, 2)) * [size[0] * .55, size[1] * .55]; ring = [(x[0], lo_[0]), (x[1], lo_[1]), (x[1], hi_[1]), (x[0], hi_[0])]; sg = ((1, 1), (-1, 1), (-1, -1), (1, -1)); tint_ = tl[int(r.integers(len(tl)))] * r.uniform(*var)
            for (xy, z), (i1, i2), jj in zip(ring, sg, jt): Q.append(np.r_[xy, z] + e * jj[0] + up * jj[1]); NN.append(-e * i1 - up * i2 + nn * .9); CC.append(np.r_[tint_ * .86, .74]); UV.append((s0, z))
            for (xy, z), (i1, i2), jj in zip(ring, sg, jt): Q.append(np.r_[xy, z] + e * (jj[0] + i1 * k) + up * (jj[1] + i2 * k) + nn * dep); NN.append(-e * i1 * .25 - up * i2 * .25 + nn); g = (1 - dirt * (.5 if z > zb + .4 else 1) * r.uniform(.2, .9)); CC.append(np.r_[tint_ * g, 1]); UV.append((s0 + (.3 if i1 < 0 else 0), z))
    if Q:
        Q, NN, CC, UV = np.array(Q), _norm(np.array(NN)), np.array(CC), np.array(UV); CC[:, :3] = np.clip(CC[:, :3] / MATS[m]["_avg"], 0, 1); i = np.arange(len(Q) // 8)[:, None] * 8; T = [i + [[4, 5, 6]], i + [[4, 6, 7]]]
        for j in range(4): k = (j + 1) % 4; T += [i + [[j, k, k + 4]], i + [[j, k + 4, j + 4]]]
        T = np.concatenate(T); p.tris(m, Q, UV, T if out > 0 else T[:, ::-1], NN, CC)


def stones(p, X, size, seed=0, tints=("#cfc4ae", "#bfb39b", "#ddd5c4", "#a99b84"), sink=.25, mat="yard_stone", flat=.7):
    """loose field stones at the points X (N x 3, z = ground): rough cubes, 8 shared vertices, 10 triangles"""
    r = np.random.default_rng(int(seed * 31 + 7)); n = len(X); R = np.asarray(size, float) * np.ones(n); c8 = np.array([(-1, -1, 0), (1, -1, 0), (1, 1, 0), (-1, 1, 0), (-1, -1, 1), (1, -1, 1), (1, 1, 1), (-1, 1, 1)], float); c8[4:, :2] *= .66; V = c8[None] * np.stack([r.uniform(.7, 1.3, n), r.uniform(.6, 1.0, n), flat * r.uniform(.7, 1.4, n) * 1.3], 1)[:, None] * R[:, None, None] / 2 + r.uniform(-.13, .13, (n, 8, 3)) * R[:, None, None]
    a = r.uniform(0, 6.283, n); ca, sa = np.cos(a), np.sin(a); V = np.stack([V[..., 0] * ca[:, None] - V[..., 1] * sa[:, None], V[..., 0] * sa[:, None] + V[..., 1] * ca[:, None], V[..., 2] - sink * R[:, None]], -1); N = _norm(V - V.mean(1, keepdims=True)); T = [[4, 5, 6], [4, 6, 7]]
    for j in range(4): k = (j + 1) % 4; T += [[j, k, k + 4], [j, k + 4, j + 4]]
    T = (np.arange(n)[:, None, None] * 8 + np.array(T)[None]).reshape(-1, 3); t = np.array([lin(q) for q in tints])[r.integers(len(tints), size=n)] * r.uniform(.75, 1.1, (n, 1)); C = np.concatenate([np.clip(np.repeat(t[:, None], 8, 1) * np.r_[np.full(4, .72), np.ones(4)][None, :, None] / MATS[mat]["_avg"], 0, 1), np.broadcast_to(np.r_[np.full(4, .5), np.ones(4)][None, :, None], (n, 8, 1))], -1)
    P = V + np.asarray(X, float)[:, None]; p.tris(mat, P.reshape(-1, 3), (P[..., :2] + P[..., 2:]).reshape(-1, 2), T, N.reshape(-1, 3), C.reshape(-1, 4))


# ---------------------------------------------------------------- ray tracing proxies
def solid(p, poly, z0, top, mat, mtop, c, ct):
    """closed box over a plan polygon with a flat or sloped top (number or function): walls, roof, floor"""
    f = top if callable(top) else lambda x, y: np.full(np.shape(x), float(top)); q = np.array(ccw(poly), float); z = f(q[:, 0], q[:, 1]); p.color = c
    for i in range(len(q)): j = (i + 1) % len(q); p.quad(mat, (*q[i], z0), (*q[j], z0), (*q[j], z[j]), (*q[i], z[i]))
    v, t = triangulate(q); n = _norm(np.cross(np.r_[1, 0, float(f(q[0, 0] + 1, q[0, 1]) - f(*q[0]))], np.r_[0, 1, float(f(q[0, 0], q[0, 1] + 1) - f(*q[0]))])); p.tris(mtop, np.c_[v, f(v[:, 0], v[:, 1])], v, t, np.tile(n, (len(v), 1)), ct)


def slab_path(p, path, bot, top, t, mat, c, step=6.0):
    """thin closed wall along a path (proxy of a fence): both faces and the top"""
    n = max(1, int(math.ceil(path.L / step))); S = np.unique(np.r_[np.linspace(0, path.L, n + 1)]); X = path.at(S); d = path.dir(np.clip(S, 0, path.L - 1e-6)); nn = np.stack([d[:, 1], -d[:, 0]], 1) * t / 2; b, tt = bot(S), top(S); p.color = c
    for i in range(len(S) - 1):
        A, B = X[i] + nn[i], X[i + 1] + nn[i]; Cc, D = X[i] - nn[i], X[i + 1] - nn[i]; p.quad(mat, (*A, b[i]), (*B, b[i + 1]), (*B, tt[i + 1]), (*A, tt[i])); p.quad(mat, (*D, b[i + 1]), (*Cc, b[i]), (*Cc, tt[i]), (*D, tt[i + 1])); p.quad(mat, (*A, tt[i]), (*B, tt[i + 1]), (*D, tt[i + 1]), (*Cc, tt[i]))


# ---------------------------------------------------------------- roofs, slabs, soft things
def patch_flat(p, mat, poly, z, c, ds=1.0, up=True):
    """horizontal (or z(x, y)) surface cut into cells of ds so that the vertex colours c(x, y) can show dirt"""
    from shapely.geometry import Polygon, box
    from shapely.prepared import prep
    P = Polygon(poly).buffer(0); x0, y0, x1, y1 = P.bounds; f = z if callable(z) else lambda x, y: np.full(np.shape(x), float(z)); pp = prep(P); V, T, k = [], [], 0; idx = {}
    def vid(q):
        q = (round(q[0], 4), round(q[1], 4))
        if q not in idx: idx[q] = len(V); V.append(q)
        return idx[q]
    nx, ny = max(1, int(math.ceil((x1 - x0) / ds))), max(1, int(math.ceil((y1 - y0) / ds)))
    for i in range(nx):
        for j in range(ny):
            b = box(x0 + i * ds, y0 + j * ds, x0 + (i + 1) * ds, y0 + (j + 1) * ds)
            if not pp.intersects(b): continue
            for g in [b] if pp.contains(b) else getattr(P.intersection(b), "geoms", [P.intersection(b)]):
                if g.geom_type != "Polygon" or g.area < 1e-5: continue
                v, t = triangulate(list(g.exterior.coords)); m = [vid(q) for q in v]; T += [[m[q] for q in r] for r in t]
    V, T = np.array(V), np.array(T); zz = f(V[:, 0], V[:, 1]); C = c(V[:, 0], V[:, 1]) if callable(c) else np.broadcast_to(np.asarray(c, float), (len(V), 4)); e = .5; G = np.stack([(f(V[:, 0] + e, V[:, 1]) - f(V[:, 0] - e, V[:, 1])), (f(V[:, 0], V[:, 1] + e) - f(V[:, 0], V[:, 1] - e))], 1); N = _norm(np.c_[-G, np.ones(len(V))])
    p.tris(mat, np.c_[V, zz], V, T if up else T[:, ::-1], N if up else -N, C)


def roof_dirt(mat, base, seed=0, dark="#8b8273", amt=.45, spots="#c9a98a", edge=None):
    """colour function for patch_flat: dusty roof with puddle stains, darker towards the edge polygon"""
    from shapely.geometry import Polygon
    from shapely import distance, points
    R = Polygon(edge).exterior if edge is not None else None

    def f(x, y):
        n, m = fbm(x * .55, y * .55, seed), fbm(x * 1.7, y * 1.7, seed + 4); c = mix(np.broadcast_to(lin(base), np.shape(x) + (3,)), lin(dark), np.clip(amt * ss(.35, .8, n) + .12 * (m - .5), 0, 1)); c = mix(c, lin(spots), .35 * ss(.6, .85, m)); ao = np.ones(np.shape(x))
        if R is not None: d = distance(points(x, y), R); c = mix(c, lin(dark), .35 * np.exp(-d / .35)); ao = ao - .12 * np.exp(-d / .25)
        return np.concatenate([np.clip(c / MATS[mat]["_avg"], 0, 1), ao[..., None]], -1)
    return f


def curve(pts, n=4):
    """Catmull-Rom through the points, n pieces per span, ends kept"""
    P = np.asarray(pts, float); Q = np.vstack([2 * P[0] - P[1], P, 2 * P[-1] - P[-2]]); out = []
    for i in range(1, len(Q) - 2):
        for t in np.arange(n) / n: a, b, c, d = Q[i - 1:i + 3]; out.append(.5 * ((2 * b) + (c - a) * t + (2 * a - 5 * b + 4 * c - d) * t * t + (3 * b - a - 3 * c + d) * t ** 3))
    return np.array(out + [P[-1]])


def wall_curve(p, mat, pts, z0, z1, c, dz=.4, closed=False):
    """smooth curved outer wall (outside = right of the walking direction)"""
    w = Path2(pts); f0 = z0 if callable(z0) else (lambda x, y: np.full(np.shape(x), float(z0))); lo = f0(w.p[:, 0], w.p[:, 1]); n = max(2, int(math.ceil((z1 - lo.min()) / dz)) + 1); fr = np.linspace(0, 1, n); z = lo[:, None] + (z1 - lo)[:, None] * fr; P = np.concatenate([np.repeat(w.p[:, None], n, 1), z[..., None]], -1)
    T = _norm(np.gradient(w.p, axis=0)); N = np.stack([T[:, 1], -T[:, 0], 0 * T[:, 0]], -1)[:, None]; s = np.repeat(w.s[:, None], n, 1); g = gz(P[..., 0] + N[..., 0] * .3, P[..., 1] + N[..., 1] * .3); grid(p, mat, P, np.stack([s, z], -1), c(s, z, z - g, z1 - z), N=N)


def heap(p, mat, c, rx, ry, h, rot=0, base="#dfe3e5", seed=0, n=14, m=6, rough=.28, var=.25, shade="#5e6468", foot=.0, sharp=1.0):
    """crumpled heap (film, tarp, rubble, sacks): noisy dome on the ground at c = (x, y, z)"""
    a = np.linspace(0, 2 * math.pi, n + 1); r = np.linspace(1, 0, m + 1); A, R = np.meshgrid(a, r, indexing="ij"); q = vn(np.cos(A) * 1.6 * (.4 + R) + 9, np.sin(A) * 1.6 * (.4 + R) + 9, seed) - .5; q2 = vn(np.cos(A) * 4.2 * (.3 + R) + 3, np.sin(A) * 4.2 * (.3 + R), seed + 3) - .5
    k = 1 + rough * (q * 1.6 + q2) * (R > 0); z = h * np.clip(1 - R ** (2.4 * sharp), 0, 1) * (1 + rough * 1.6 * (q + .8 * q2)) + foot; x, y = A * 0 + np.cos(A) * R * rx * k, np.sin(A) * R * ry * k; ca, sa = math.cos(math.radians(rot)), math.sin(math.radians(rot)); P = np.stack([c[0] + x * ca - y * sa, c[1] + x * sa + y * ca, c[2] + z], -1); P[-1] = P[0]
    C = lin(base) * (1 + var * (q2 + q))[..., None]; C = mix(C, lin(shade), np.clip(.7 * ss(.05, -.35, q2), 0, 1)); C = np.concatenate([np.clip(C / MATS[mat]["_avg"], 0, 1), np.clip(.35 + .65 * (1 - R) ** .5 + .1, 0, 1)[..., None]], -1); grid(p, mat, P, P[..., :2] + P[..., 2:], C, flip=True)


def clip3(p, mat, path, r, c, seg=5):
    p.color = c; p.tube(path, r, mat, seg, caps=False)
