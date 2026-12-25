"""All trees: shape, foliage and levels of detail.  Every function returns dict(lods=[{material: Mesh}], size=(height, crown width), …).
usage: python3 species.py [--look out.jpg [mode]] id …"""
import math, sys, time
import cv2
import numpy as np
from scipy.spatial import cKDTree
from common import *
from skeleton import Skeleton, clumps, cloud, ellipsoid, heads, resample, spline, wander
from treekit import CE, Cards, Field, Mesh, fan, foliage, frond, occlude_bark, rdp_rank, tube

TREES = {}


def tree(name, **k):
    def deco(f): TREES[name] = dict(f=f, **k); return f
    return deco


def blend_normals(C, R, cc, cr, wc=.65, squash=(1, 1, .85), HC=None):
    """bent normal = mix of clump and crown ellipsoid; k = clump index (-1: crown only)"""
    C, R, cc, cr = (np.asarray(v, float) for v in (C, R, cc, cr))
    def f(P, k):
        a = unit((P - cc) / cr ** 2); k = np.asarray(k); b = unit((P - C[k]) / np.asarray(squash) ** 2); b = b if HC is None else unit(b * .5 + unit(P - HC[k]) * .6); return unit(a * (1 - wc) + b * np.where(k >= 0, wc, 0)[:, None])
    return f


def rounded(P, q, W, A, deg=9., rmin=.03, most=6):
    """soft bends: the axis between two rings of a thick stem becomes a cubic with as many new rings as its turn needs (above eye level fewer)"""
    k = [0]
    for i in range(1, len(P)):
        if i == len(P) - 1 or P[i, 2] < .6 or np.linalg.norm(P[i] - P[k[-1]]) > .35 * q[i]: k.append(i)      # two rings close together would take the whole turn between them
    P, q, W, A = P[k], q[k], W[k], A[k]
    e = np.diff(P, axis=0); h = np.linalg.norm(e, axis=1); a = unit(e); t = np.vstack([a[:1], unit(a[:-1] * h[1:, None] + a[1:] * h[:-1, None]), a[-1:]]); ang = lambda u, v: np.degrees(np.arccos(np.clip((u * v).sum(1), -1, 1)))
    k = np.where(np.maximum(q[1:], q[:-1]) > rmin, np.clip(np.ceil((ang(t[:-1], a) + ang(a, t[1:])) / np.where(np.minimum(P[1:, 2], P[:-1, 2]) < 2.8, deg, 2.5 * deg)), 1, most), 1).astype(int); i = np.repeat(np.arange(len(k)), k); u = np.concatenate([np.arange(1, n + 1) / n for n in k]); U, H = u[:, None], h[i][:, None]
    Q = (2 * U ** 3 - 3 * U ** 2 + 1) * P[i] + (U ** 3 - 2 * U ** 2 + U) * H * t[i] + (3 * U ** 2 - 2 * U ** 3) * P[i + 1] + (U ** 3 - U ** 2) * H * t[i + 1]; f = lambda x: np.r_[x[:1], lerp(x[i], x[i + 1], u)]
    return np.vstack([P[:1], Q]), f(q), f(W), f(A)


def socket(sk, on, c, P, q, W, wd, reach=2.0, deg=8.5):
    """a thick limb starts further down in the middle of its parent, along its axis, and bends out of it, getting thicker only as it leaves: a flat angle and a long seam like grown wood, not a pipe put on"""
    R = sk.R[c[0]]; A = np.ones(len(P)); i = c[0]; p = P[0]; d = 0.; g = max(q[1], q[0] / 1.12)                                       # g = thickness of the limb where it starts (the next ring may be far out)
    if R < .045 or g < .3 * R: return P, q, W, A, False
    while sk.par[i] >= 0 and d < reach * R and sk.P[sk.par[i], 2] > .08: i = sk.par[i]; n = on.get(i, sk.P[i]); d += np.linalg.norm(n - p); p = n
    if d < .5 * R: return P, q, W, A, False
    e = P[1] - P[0]; l = np.linalg.norm(e); s = min(.75 * l, 2.2 * R) / l; E = P[0] + e * s; a, b = unit(P[0] - p), e / l; h = np.linalg.norm(E - p); n = int(np.clip(np.ceil(np.degrees(np.arccos(np.clip(a @ b, -1, 1))) / deg), 4 if deg < 12 else 3, 8)); t = np.arange(n + 1)[:, None] / n; u = smoothstep(.15, 1, t[:, 0])
    H = (2 * t ** 3 - 3 * t ** 2 + 1) * p + (t ** 3 - 2 * t ** 2 + t) * h * a + (3 * t ** 2 - 2 * t ** 3) * E + (t ** 3 - t ** 2) * h * b
    return np.vstack([H, P[1:]]), np.r_[lerp(.62 * R, lerp(g * 1.06, q[1], s), u), q[1:]], np.r_[lerp(wd(np.array([i]))[0], lerp(W[0], W[1], s), t[:, 0]), W[1:]], np.r_[lerp(.85, 1, u), A[1:]], True


def weld(blocks, V, R):
    """where a limb leaves its parent its shading runs into the parent's: no edge on the outer side (V = positions and normals of the parent)"""
    t = cKDTree(V[:, :3])
    for a in blocks:
        d, j = t.query(a[:, :3], k=4); w = 1 / np.maximum(d, 1e-4) ** 2; w = (w / w.sum(1, keepdims=True))[..., None]; n = unit((V[j, 3:6] * w).sum(1)); h = ((a[:, :3] - (V[j, :3] * w).sum(1)) * n).sum(1)
        g = np.exp(-(np.maximum(h, 0) / (.5 * R)) ** 2) * smoothstep(-.1, .45, (a[:, 3:6] * n).sum(1)); a[:, 3:6] = unit(lerp(a[:, 3:6], n, g[:, None]))


def branches(sk, m, tile, budget, sides=(16, 3), rmin=.0045, flare=None, bumps=None, bumps_r=.06, wind=None, tint=None, r=None, v_jit=True, sag=0.0, trunk_tag=0, collar=.28, rings=True, foot=0.0, fine=False):
    """tubes for a whole skeleton with about `budget` triangles: tolerance found by bisection; foot = height up to which the trunk has twice as many sides; fine = degrees of turn per ring, for close views: soft bends, limbs that grow out of their parent, flat rings on the ground (adds rings to the budget); rings = "foot": of the trunk rings only every other one near the ground is kept in any case"""
    fine = 9. if fine is True else fine
    ch = [c for c in sk.chains() if len(c) > 1]; rad = sk.R; H = sk.P[:, 2].max(); wd = wind or (lambda i: np.zeros(len(i)))
    def sides_of(q): return int(np.clip(round(3 + (sides[0] - 3) * (q / rad.max()) ** .55), sides[1], sides[0]))
    pre = []
    for c in ch:
        c = np.array(c); q = rad[c].copy()
        if c[0] != 0 and len(c) > 1: q[0] = min(q[1] * 1.12, q[0] * .55)                         # starts inside the parent: no cut edge at the fork
        else:
            for i in range(1, len(c)): q[i] = max(q[i], q[i - 1] - .09 * np.linalg.norm(sk.P[c[i]] - sk.P[c[i - 1]]))      # the trunk flows into its main limb: no ledge where the others leave
        big = np.nonzero(q > rmin)[0]
        if len(big) < 2: continue
        c = c[:big[-1] + 1]; q = q[:big[-1] + 1]; v = rdp_rank(np.column_stack([sk.P[c], q * 1.5]), q * .5 + .012)
        if rings == "foot": v[np.nonzero((sk.tag[c] == 7) & (sk.P[c, 2] < .6))[0][::2]] = np.inf
        elif rings: v[sk.tag[c] == 7] = np.inf
        pre.append((c, q, sides_of(q.max()), v))
    def plan(tol):
        o, n = [], 0
        for c, q, s, v in pre: k = np.nonzero(v > tol)[0]; n += (len(k) - 1 + (int((sk.P[c[k], 2] < foot).sum()) if c[0] == 0 else 0)) * s * 2; o.append((c[k], q[k], s, c, k))
        return o, n
    a, b = .02, 60.
    for _ in range(20):
        t = math.sqrt(a * b); o, n = plan(t)
        if n > budget: a = t
        else: b = t
    o, n = plan(b); r = r or np.random.default_rng(1); on = {}
    for c, q, s, full, k in o:                                                                           # where the nodes lie on the simplified axis: branches start exactly there
        for i, j in zip(k[:-1], k[1:]):
            for e in range(i, j + 1):
                if e: on[full[e]] = lerp(sk.P[full[i]], sk.P[full[j]], (e - i) / (j - i))
    own = {}
    for c, q, s, full, _ in o:
        P = sk.P[c].copy(); trunk = sk.par[c[0]] < 0; P[0] = P[0] if trunk else on.get(c[0], P[0]); W = wd(c); A = 1.0; T = False; at = len(m.a); b = bumps if q.max() > bumps_r else None
        if fine: P, q, W, A, T = (P, q, W, np.ones(len(P)), False) if trunk else socket(sk, on, c, P, q, W, wd, deg=fine * .95); P, q, W, A = rounded(P, q, W, A, fine, most=6 if fine < 12 else 2)
        tube(m, P, q, s, (tile, tile), flare if trunk else None, b, (1, 1, 1) if tint is None else tint(c), W, sk.phase[c[-1]] if hasattr(sk, "phase") else 0, 0 if trunk else r.uniform(0, 3), A, 0 if trunk or T else collar, foot=foot if trunk else 0, level=(foot if trunk else 0) if fine else None)
        if fine and q.max() > .03:
            new = m.a[at:]; own.update(dict.fromkeys(full[0 if trunk else 1:], np.vstack([a[:, :6] for a in new])))
            if T and c[0] in own: weld(new, own[c[0]], sk.R[c[0]])
    return m


def twig_points(sk, rmax, spacing, r, z0=0.0):
    """places along the thin wood where twigs may sit -> node index, tip flag"""
    thin = np.nonzero((sk.R <= rmax) & (sk.R > 0) & (sk.P[:, 2] > z0) & (sk.par >= 0))[0]; o = []
    for i in thin:
        l = np.linalg.norm(sk.P[i] - sk.P[sk.par[i]]); tip = not sk.kids[i]; n = r.poisson(l / spacing); o += [(i, 0)] * n + ([(i, 1)] * 1 if tip else [])
    return o


def leafcards(sk, C, R, names, r, n, cc, rmax=.012, spacing=.12, scale=(.95, 1.25), w=dict(branch=.55, out=.75, rand=.5, up=.1), curl=(-.1, .5), fold=(.05, .35), tints=None, top=None, tip_n=2, prob=None, wind=(.1, .6), lift=.0, z0=0.0, squash=(1, 1, .85)):
    """twigs on the thin branches.  tints(P, k, r) -> rgb; top = (z, vector) extra direction"""
    pts = twig_points(sk, rmax, spacing, r, z0); r.shuffle(pts); tips = [p for p in pts if p[1]] * tip_n; rest = [p for p in pts if not p[1]]; pts = (tips + rest)
    if len(pts) > n: pts = tips[:n] + rest[:max(0, n - len(tips))]
    cd = Cards(); H = sk.P[:, 2].max(); i = np.array([p[0] for p in pts]); tip = np.array([p[1] for p in pts]); P0 = sk.P[i]; q = sk.P[sk.par[i]]; t = np.where(tip, 1.0, r.random(len(i))); P0 = q + (P0 - q) * t[:, None]; d = sk.dir[i]; k = np.argmin(((P0[:, None] - C[None]) ** 2).sum(-1) / R[None] ** 2, 1); out = unit((P0 - C[k]) / np.asarray(squash)); crown = unit(P0 - cc)
    for j in range(len(i)):
        o = unit(out[j] * .7 + crown[j] * .5); rn = unit(r.normal(size=3)); D = unit(d[j] * w["branch"] + o * w["out"] + rn * w["rand"] + UP * w["up"]); u = unit(o * .8 + UP * .45 + r.normal(size=3) * .45); s = r.uniform(*scale); c = names[int(r.integers(len(names)))]
        wb = wind[0] + (wind[1] - wind[0]) * (P0[j, 2] / H) ** 1.5; cd.add(c, P0[j] + o * lift, D, u, s, r.uniform(*curl), r.uniform(*fold), r.normal() * .2, tints(P0[j], k[j], r) if tints else (1, 1, 1), (k[j] * .618) % 1 + r.normal() * .03, wb, k[j])
    return cd


def fill(cd, C, R, cc, names, r, n, scale, tints, wind=(.1, .6), H=1.0):
    """larger cards deep inside the clumps: they close the crown and stay dark"""
    for _ in range(n):
        k = int(r.integers(len(C))); o = unit(C[k] - cc + r.normal(size=3) * .3); p = C[k] + r.normal(size=3) * R[k] * .28 - o * R[k] * .35; d = unit(r.normal(size=3) + UP * .4 + o * .5); cd.add(names[int(r.integers(len(names)))], p, d, unit(o + r.normal(size=3) * .3), r.uniform(*scale), r.uniform(0, .5), r.uniform(.1, .4), 0, tints(p, k, r) * .82, (k * .618) % 1, wind[0] + (wind[1] - wind[0]) * (max(p[2], 0) / H) ** 1.5, k)


def rootfoot(r, n, reach, h, base):
    """root ridges as part of the trunk surface: relative radius change for tube(bumps=…); reach (m) at ground level, h = height over which they fade (they end softly, wide enough for the sides of the tube), base = trunk radius there"""
    a0 = r.uniform(0, 6.283); q = [(a0 + 6.283 * i / n + r.normal() * .22, .72 * reach * r.uniform(.5, 1.2) / base, r.uniform(.26, .42), 2.7 * h * r.uniform(.75, 1.3)) for i in range(n)]
    def f(th, L, P): z = np.maximum(P[:, 2:], -.05); return sum(a * np.clip(1 - np.maximum(z, 0) / hh, 0, 1) ** 3 * (1 - .35 * np.minimum(z, 0) / .05) * np.exp(-(np.angle(np.exp(1j * (th - t))) / (w * (1 + 1.2 * np.maximum(z, 0)))) ** 2) for t, a, w, hh in q) - .05 * np.exp(-np.maximum(z, 0) / h)
    return f


def taper(sk, nt, k):
    """trunk gets thinner towards the fork, limbs follow"""
    z = sk.P[:nt, 2]; sk.R[:nt] *= 1 - k * np.clip(z / max(z.max(), .1), 0, 1)
    for i in sk.order:
        if sk.par[i] >= 0: sk.R[i] = min(sk.R[i], sk.R[sk.par[i]] * .995)


def thin(cd, n, r, limit=9., grow=1.0, out=None, H=1.0, sx=1.0, pull=.80, big=None):
    """fewer, larger cards with the same total area; they move inwards so that the outline of the crown stays.  out(P) = outward direction, sx = extra width instead of length, big = {card: larger twig that takes its place} keeps the leaves small"""
    D = cd.done() if isinstance(cd, Cards) else cd; N = len(D["p"])
    if n >= N: return D
    q = np.round((D["p"] - D["p"].min(0)) / np.ptp(D["p"], axis=0).max() * 63).astype(int); m = sum(((q[:, a] >> b & 1) << (3 * b + a)) for a in range(3) for b in range(6)); o = np.lexsort((m, D["k"])); o = o[(np.arange(n) + r.random(n)).__mul__(N / n).astype(int).clip(0, N - 1)]; E = {k: v[o].copy() for k, v in D.items()}
    q = [str(c) for c in E["cell"]]; g = [(big or {}).get(c, c) for c in q]; dim = lambda v: (np.array([CE[c]["win"][3] for c in v]), np.array([CE[c]["win"][2] - CE[c]["win"][0] for c in v]) * .8, np.array([CE.share(c)[1] for c in v])); (L0, B0, A0), (L, B, A) = dim(q), dim(g); E["cell"] = np.array(g); s0 = E["s"]; s1 = np.minimum(s0 * math.sqrt(N / n / sx) * grow * np.sqrt(A0 / A), limit); d = unit(E["d"]); x = np.cross(d, ortho(d, E["u"])[2]); c = E["p"] + d * (L0 * s0 * .5)[:, None]
    if out is not None: q = out(c); half = lambda v: ((s1 * L - s0 * L0) * .5 * np.abs((d * v).sum(1)) + (s1 * sx * B - s0 * B0) * .5 * np.abs((x * v).sum(1)))[:, None]; c = c - q * half(q) * pull - UP * half(np.broadcast_to(UP, q.shape)) * (np.clip(c[:, 2:] / H, 0, 1) ** 3) * (1 - np.abs(q[:, 2:])) * pull
    E["p"] = c - d * (L * s1 * .5)[:, None]; E["s"] = s1; E["sx"] = E["sx"] * sx; E["curl"] = E["curl"] * .7; return E


def tone_down(l, mat, k):
    """multiplies the leaf tint of a mesh by k (rgb); what would pass 1 goes into the occlusion"""
    m = l[mat]; top = max(a[:, 8:11].max() for a in m.a) * float(np.max(k)); q = np.asarray(k, float) / max(1, top)
    for a in m.a: a[:, 8:11] *= q
    if top > 1:
        for a in m.a: a[:, 11] = np.clip(a[:, 11] * min(top, 1.25), 0, 1)


def lower(T, mat, bark, tile, n1=(1150, 1700), n2=(120, 270), bend=.74, ao=(.13, 1.0, .9), shade=.18, tall=None, sx=(1.0, 1.0), axis=None, big=None):
    """LOD1 (<= 5000 triangles) and LOD2 (<= 700) from the same cards and the same skeleton.  Card size and tint are fitted until covered area and mean light are those of LOD0"""
    from look import weigh
    r, sk, fd, bn = T["r"], T["sk"], T["field"], T["normals"]; h, d = T["size"]; cc = T["crown"][0]; out = (lambda P: unit((P - axis(P[:, 2])) * (1, 1, 0))) if axis else (lambda P: unit(P - cc)); c0, a0 = weigh(T["lods"][0], h, d); T["match"] = []
    for (w, n), sides, rmin, res, wx in ((n1, (9, 3), .011, (1, 1), sx[0]), (n2, (6, 3), .030, (1, 1), sx[1])):
        if T.get("near") and w > 500:                                                    # the nearest level on phones: roots, soft bends and grown forks as far as 5000 triangles go
            for k in (1000, 860, 740, 640, 550, 470, 400, 330):
                B = Mesh(); branches(sk, B, tile, k, (11, 3), rmin=rmin, flare=T["flare"], wind=wind_of(sk), r=np.random.default_rng(7), rings="foot", foot=.3, fine=20., **T["near"])
                if B.tris <= 1540: break
        else: B = Mesh(); branches(sk, B, tile, w, sides, rmin=rmin, flare=T.get("flare") if w > 500 else None, wind=wind_of(sk), r=r, rings=False)
        occlude_bark(B, fd); st = r.bit_generator.state; g = 1.0
        for i in range(3):
            r.bit_generator.state = st; L = Mesh(); foliage(L, thin(T["cards"], n, r, grow=g, out=out, H=h, sx=wx, big=big), bn, res, bend, fd, ao=ao, shade=shade); l = {mat: L, bark: B}; c1, a1 = weigh(l, h, d)
            if abs(a1 / a0 - 1) < .04 or i == 2: break
            g = float(np.clip(g * (a0 / a1) ** 1.1, .75, 1.5))
        tone_down(l, mat, np.clip((c0 / c1) ** 1.15, .5, 1.6)); T["match"].append((round(g, 2), round(float(a1 / a0), 3), *(round(float(v), 3) for v in c1 / c0))); T["lods"].append(l)
    return T


def even(T, *mats):
    """palms: mean light of LOD1 and LOD2 = LOD0 (tint of the leaves), measures the covered area"""
    from look import weigh
    h, d = T["size"]; c0, a0 = weigh(T["lods"][0], h, d); T["match"] = []
    for l in T["lods"][1:]:
        c1, a1 = weigh(l, h, d); [tone_down(l, m, np.clip((c0 / c1) ** 1.1, .6, 1.5)) for m in mats if m in l]; T["match"].append((round(float(a1 / a0), 3), *(round(float(v), 3) for v in c1 / c0)))
    return T


def wind_of(sk, amp=.6, pw=1.6): H = sk.P[:, 2].max(); Lm = sk.L.max(); return lambda c: amp * np.clip(sk.P[c, 2] / H, 0, 1) ** pw * np.clip(1 - sk.R[c] / sk.R.max(), 0, 1) ** .8


def bare(sk, ends, nt):
    """first limbs that found no crown to grow into stay away (else a leafless wire sticks out of the trunk): radius 0 = no wood, no twigs"""
    for i in ends:
        if not sk.kids[i]:
            while i >= nt and len(sk.kids[i]) < 2: sk.R[i] = 0; i = sk.par[i]


def straighten(sk, nt, ratio=.62):
    """a limb that shot past its part of the crown and came back (no side shoot on the way, ends closer than `ratio` x path) takes the direct way: an even curve with as many nodes"""
    for c in sk.chains():
        n = next((k for k in range(1, len(c)) if len(sk.kids[c[k]]) != 1), len(c) - 1); c = np.array(c[:n + 1]); q = sk.P[c]; d = q[-1] - q[0]; h = np.linalg.norm(d)
        if n < 5 or c[1] < nt or sk.R[c[-1]] < .012 or h > ratio * np.linalg.norm(np.diff(q, axis=0), axis=1).sum(): continue
        a, b = unit(unit(q[2] - q[0]) * .5 + unit(d)) * h, unit(unit(q[-1] - q[-3]) + unit(d)) * h; t = np.linspace(0, 1, n + 1)[1:-1, None]; sk.P[c[1:-1]] = (2 * t ** 3 - 3 * t ** 2 + 1) * q[0] + (t ** 3 - 2 * t ** 2 + t) * a + (3 * t ** 2 - 2 * t ** 3) * q[-1] + (t ** 3 - t ** 2) * b
        for i in sk.order:
            if sk.par[i] >= 0: v = sk.P[i] - sk.P[sk.par[i]]; sk.L[i] = sk.L[sk.par[i]] + np.linalg.norm(v); sk.dir[i] = unit(v)


def stiffen(sk, k, rmin=.05, hold=.02, reach=.6):
    """no bend of the main stem tighter than its thickness allows: where curvature x radius passes `k` the axis is evened out (from 1 on the inner side of the bend folds over itself); what grows on it follows, less and less over `reach` metres"""
    c = np.array(sk.chains()[0]); q = sk.P[c].copy(); r = sk.R[c]; free = (q[:, 2] > hold) & (r > rmin); free[[0, -1]] = False; old = sk.P.copy(); limb = (sk.tag[c] != 7)[:, None]
    for _ in range(4000):
        a, b = q[1:-1] - q[:-2], q[2:] - q[1:-1]; la, lb = np.linalg.norm(a, axis=1), np.linalg.norm(b, axis=1); th = np.arccos(np.clip((a * b).sum(1) / np.maximum(la * lb, 1e-9), -1, 1)); m = np.zeros(len(q), bool); m[1:-1] = th / ((la + lb) / 2) * r[1:-1] > k; m &= free
        if not m.any(): break
        w = np.r_[0, lb / (la + lb), 0][:, None]; t = np.zeros_like(q); t[1:-1] = q[:-2] * w[1:-1] + q[2:] * (1 - w[1:-1]); t = (t - q) * .3; t[1:-1] -= (t[1:-1] * (u := unit(q[2:] - q[:-2]))).sum(1, keepdims=True) * u * limb[1:-1]; t[:, 2:] *= limb; q[m] += t[m]      # level (trunk) or square to the axis (limb): nodes that slide along the axis would meet
    sk.P[c] = q; d = np.zeros_like(old); d[c] = q - old[c]; main = np.zeros(len(old), bool); main[c] = True
    for i in sk.order:
        if sk.par[i] >= 0:
            if not main[i]: d[i] = d[sk.par[i]] * math.exp(-np.linalg.norm(old[i] - old[sk.par[i]]) / reach); sk.P[i] = old[i] + d[i]
            v = sk.P[i] - sk.P[sk.par[i]]; sk.L[i] = sk.L[sk.par[i]] + np.linalg.norm(v); sk.dir[i] = unit(v)


def set_phase(sk, C, R): sk.phase = (np.argmin(((sk.P[:, None] - C[None]) ** 2).sum(-1) / R[None] ** 2, 1) * .618) % 1


# ---------------------------------------------------------------- broadleaf trees grown into clouds
def broadleaf(key, H, W, trunk, r_base, n_limb, env, nclump, rad, names, mat, bark, tile, cards, per=46, step=.17, di=1.5, dk=.33, spread=(28, 58), limb=1.5, exp_tip=.0042, inner=.12, gap=.95, squash=.85, scale=(1.0, 1.35), wood=5200, flare=(.55, .30), lobes=((3, .35), (5, .25), (7, .12)), bend=.74, tint=None, w=None, curl=(-.1, .55), rmax=.012, spacing=.11, lean=.10, bumps=None, ao=(.13, 1.0, .9), rotate=0, wob=.45, center_z=None, cells=2, trop=(0, 0, .05), weight=None, field=.28, droop=0, wc=.65, sides=18, tip_n=2, z0=0.0, smooth=12, trunk_wob=.10, fork=99., nfill=0, fscale=(1.6, 2.2), nroot=0, stems=None, shade=.18, bumps_r=.06, head=None, ring=.2, lod=None, fill_names=None, stiff=None, fine=9., fold=(.05, .35)):
    r = rng_of(key); lo, hi, f = env; HC = None; (C, R, HC, HR) = heads(r, *head[:1], env, *head[1:], inner=inner, gap=gap, squash=squash) if head else (*clumps(r, nclump, env, rad, inner, gap, squash=squash, weight=weight), None, None); sk = Skeleton(); top = np.array([r.normal() * lean, r.normal() * lean, trunk]); base = np.array([0, 0, -.22]); mid = np.array([[top[0] * q ** 1.4 + r.normal() * trunk_wob * .6, top[1] * q ** 1.4 + r.normal() * trunk_wob * .6, trunk * q] for q in (.38, .7)]); tp = spline([base, (0, 0, .02), *mid, top], step); zz = np.unique(np.r_[-.22, 0, .04, .09, .16, .25, .37, .52, np.arange(.22 + ring, trunk, max(ring, trunk / 16)), trunk]); zz = zz[zz <= trunk]; tp = np.column_stack([np.interp(zz, tp[:, 2], tp[:, k]) for k in (0, 1)] + [zz]); at = sk.path(tp, tag=7); nt = len(sk.P); a0 = r.uniform(0, 6.283); limbs = []
    for i in range(n_limb):
        a = a0 + 6.283 * i / n_limb + r.normal() * .25; t = math.radians(r.uniform(*spread)); d = np.array([math.cos(a) * math.sin(t), math.sin(a) * math.sin(t), math.cos(t)]); j = max(1, at - int(r.integers(0, max(1, min(4, nt // 6))))); sk.path(wander(sk.P[j], d, limb * r.uniform(.75, 1.2), step, wob, r, (0, 0, .25)), j); limbs.append(len(sk.P) - 1)
    A, I = cloud(C, R, r, per, squash=(1, 1, squash)); A = A[A[:, 2] > z0 + .1]; nl = len(sk.P); sk.grow(A, r, step, di, dk, first=max(1, nt - 3), trop=trop, fork=fork); sk.tag[nt:] = [0] * (len(sk.P) - nt); sk.finish(exp_tip, r_base, keep=nt, smooth=smooth); taper(sk, nt, .22); bare(sk, limbs, nt); straighten(sk, nt); stiffen(sk, stiff) if stiff else None; cc = (lo + hi) / 2; cc[2] = cc[2] - .12 * (hi - lo)[2] if center_z is None else center_z; cr = (hi - lo) / 2; set_phase(sk, C, R)
    tg = {k: r.normal() for k in range(len(C))}; tn = tint or (lambda P, k, r, h, g: np.array([.86 + .10 * h + .06 * g, .86 + .08 * h + .04 * g, .80]) * r.uniform(.82, 1.08))
    tints = lambda P, k, r: np.clip(tn(P, k, r, float(np.clip(((P - cc) / cr)[2] * .5 + .5, 0, 1)), tg[int(k)]), 0, 1); cd = leafcards(sk, C, R, names, r, cards, cc, rmax, spacing, scale, w or dict(branch=.5, out=.8, rand=.5, up=.1), curl, tints=tints, tip_n=tip_n, z0=z0, squash=(1, 1, squash), fold=fold); fill(cd, C, R, cc, fill_names or names, r, nfill, fscale, tints, H=H); fd = Field(cd, field)
    bn = blend_normals(C, R, cc, cr * (1, 1, 1.0), wc, (1, 1, squash), HC); L = Mesh(); foliage(L, cd, bn, cells if isinstance(cells, tuple) else (cells, 1), bend, fd, ao=ao, shade=shade); B = Mesh(); ph = [(k, s, r.uniform(0, 6.283)) for k, s in lobes]; rf = rootfoot(r, nroot, min(.34, r_base * 1.15), min(.30, .06 + r_base * .75), r_base * (1 + flare[0])) if nroot else None; bf = (lambda th, L, P: bumps(th, L, P) + rf(th, L, P)) if bumps and rf else rf or bumps; branches(sk, B, tile, wood, (max(sides, 24) if nroot else sides, 3), flare=(*flare, ph), bumps=bf, bumps_r=min(bumps_r, r_base * .8) if nroot else bumps_r, wind=wind_of(sk), r=r, foot=.5, fine=fine); occlude_bark(B, fd)
    return lower(dict(lods=[{mat: L, bark: B}], size=(H, W), sk=sk, cards=cd, clumps=(C, R), field=fd, normals=bn, r=r, crown=(cc, cr), flare=(*flare, ph), near=dict(bumps=bf, bumps_r=min(bumps_r, r_base * .8) if nroot else bumps_r)), mat, bark, tile, bend=bend, ao=ao, shade=shade, **(lod or {}))


def flutes(lobes, amp, z1=2.0, twist=.4, knobs=0.0, seed=0):
    """fluted, knobbly trunk: lobes that fade out upwards"""
    q = rng_of("flute", seed); ph = [(k, a, q.uniform(0, 6.283)) for k, a in lobes]; kn = [(q.uniform(0, 6.283), q.uniform(.1, z1), q.uniform(.12, .3), q.uniform(.5, 1)) for _ in range(9)]
    def f(th, L, P): w = np.exp(-np.maximum(P[:, 2:], 0) / z1); v = amp * w * sum(a * np.cos(k * th + p + twist * k * L) for k, a, p in ph); return v + knobs * sum(a * np.exp(-((np.angle(np.exp(1j * (th - t)))) / .55) ** 2 - ((L - z) / s) ** 2) for t, z, s, a in kn)
    return f


def tone_of(base, h, g, rnd=(.84, 1.06)):
    """leaf tint: base colour, h x lighter tops, g x clump tone (all <= 1)"""
    base, h, g = (np.array(v, float) for v in (base, h, g)); return lambda P, k, r, hh, gg: (base + h * hh + g * gg) * r.uniform(*rnd)


FICUS = ["ficus0", "ficus1", "ficus2"]
@tree("ficus_a")
def _(): return broadleaf("ficus_a", 7.2, 6.2, 1.85, .19, 5, ellipsoid((0, 0, 4.30), 3.0, 2.95, 2.85, 2.30, 2.5), 74, (.62, .95), FICUS, "leaf_ficus", "bark_grey", 1.0, 3650, scale=(1.15, 1.5), nfill=330, fscale=(1.5, 1.95), nroot=7, flare=(.34, .16), bumps=flutes(((3, .5), (5, .35), (8, .2)), .16, 2.2, .5, .05, 1), bumps_r=.12, rmax=.014, spacing=.085, tint=tone_of((.70, .74, .66), (.16, .12, .06), (.06, .04, .02)), wood=4300, gap=.9)
@tree("ficus_b")
def _(): return broadleaf("ficus_b", 6.2, 5.6, 2.05, .165, 4, ellipsoid((0, 0, 4.0), 2.75, 2.65, 2.1, 1.95, 2.8), 62, (.55, .9), FICUS, "leaf_ficus", "bark_grey", 1.0, 3500, scale=(1.1, 1.45), nfill=300, fscale=(1.45, 1.9), nroot=6, flare=(.30, .15), bumps=flutes(((2, .5), (5, .35), (7, .2)), .16, 2.2, .5, .05, 2), bumps_r=.11, rmax=.014, spacing=.085, tint=tone_of((.72, .74, .62), (.14, .12, .05), (.07, .04, .02)), wood=4300, gap=.9, spread=(34, 62))


OLIVE = ["olive0", "olive1", "olive2"]
@tree("olive_a")
def _(): return broadleaf("olive_a", 4.7, 4.8, 1.10, .225, 3, ellipsoid((0, 0, 3.0), 2.35, 2.2, 1.65, 1.35, 2.2), 30, (.42, .74), OLIVE, "leaf_olive", "bark_olive", .8, 3900, z0=1.45, step=.12, di=1.2, dk=.25, scale=(1.05, 1.5), nfill=70, fscale=(1.7, 2.2), nroot=7, flare=(.26, .20), bumps=flutes(((2, .6), (3, .6), (5, .5)), .21, 2.2, .75, .05, 3), bumps_r=.055, rmax=.013, spacing=.034, tint=tone_of((.72, .73, .70), (.18, .17, .16), (.05, .05, .05)), wood=6200, ring=.075, gap=1.0, spread=(28, 58), limb=1.25, wob=.95, trunk_wob=.11, sides=26, lean=.20, trop=(0, 0, .08), exp_tip=.0038, w=dict(branch=.7, out=.7, rand=.5, up=.25), wc=.72, stiff=.45)
@tree("olive_b")
def _(): return broadleaf("olive_b", 4.0, 4.1, .70, .195, 3, ellipsoid((0, 0, 2.55), 2.0, 1.95, 1.4, 1.15, 2.2), 28, (.38, .66), OLIVE, "leaf_olive", "bark_olive", .8, 3700, step=.12, di=1.15, dk=.24, scale=(1.0, 1.45), nfill=60, fscale=(1.6, 2.1), nroot=7, flare=(.28, .18), bumps=flutes(((2, .6), (3, .6), (5, .5)), .21, 2.0, .8, .05, 5), bumps_r=.055, rmax=.013, spacing=.034, tint=tone_of((.74, .75, .72), (.16, .15, .14), (.05, .05, .05)), wood=6200, ring=.075, gap=1.0, spread=(18, 44), limb=1.5, wob=1.0, trunk_wob=.09, sides=26, lean=.14, trop=(0, 0, .08), exp_tip=.0038, w=dict(branch=.7, out=.7, rand=.5, up=.25), wc=.72, stiff=.45)


CAROB = ["carob0", "carob1", "carob2"]
@tree("carob_a")
def _(): return broadleaf("carob_a", 5.4, 7.4, 1.15, .25, 6, ellipsoid((0, 0, 2.85), 3.7, 3.5, 2.5, 1.45, 2.4), 70, (.68, 1.08), CAROB, "leaf_carob", "bark_brown", 1.0, 3950, scale=(1.05, 1.5), nfill=380, fscale=(1.45, 1.9), nroot=6, flare=(.35, .2), bumps=flutes(((3, .5), (4, .4)), .13, 1.9, .5, .05, 7), bumps_r=.09, ring=.09, curl=(-.1, .9), w=dict(branch=.45, out=.38, rand=.72, up=.30), rmax=.015, spacing=.06, tint=tone_of((.70, .74, .66), (.16, .12, .08), (.06, .05, .03)), wood=2300, gap=.95, spread=(38, 70), limb=2.0, wob=.6, trunk_wob=.22, center_z=2.2, ao=(.40, 1.0, .9), stiff=.30, cells=(1, 2), fold=(.25, .75))
@tree("carob_b")
def _(): return broadleaf("carob_b", 4.3, 5.2, .80, .18, 5, ellipsoid((0, 0, 2.15), 2.6, 2.45, 2.1, 1.3, 2.3), 52, (.52, .88), CAROB, "leaf_carob", "bark_brown", 1.0, 3500, scale=(.92, 1.3), nfill=280, fscale=(1.3, 1.7), nroot=5, flare=(.35, .2), bumps=flutes(((3, .5), (4, .4)), .13, 1.7, .5, .05, 8), bumps_r=.09, ring=.08, w=dict(branch=.45, out=.38, rand=.72, up=.30), rmax=.014, spacing=.09, tint=tone_of((.72, .74, .62), (.16, .12, .06), (.07, .05, .03)), wood=3900, gap=.95, spread=(34, 70), limb=1.5, wob=.6, trunk_wob=.16, center_z=1.6, ao=(.40, 1.0, .9), stiff=.30, cells=(1, 2), fold=(.25, .75))


EUC = ["euc0", "euc1", "euc0", "euc2", "euc1", "eucb1"]; EUCB = dict(big={"euc0": "eucb0", "euc1": "eucb1", "euc2": "eucb1"})
HANG = dict(branch=.30, out=.42, rand=.36, up=-1.0)
@tree("eucalyptus_a")
def _(): return broadleaf("eucalyptus_a", 16.6, 8.2, 5.4, .30, 3, ellipsoid((0, 0, 11.0), 4.3, 4.0, 5.7, 6.3, 2.1, .26, 3), 0, None, EUC, "leaf_eucalyptus", "bark_eucalyptus", 1.1, 5700, head=(15, (1.05, 1.85), 6, (.50, .90)), per=26, step=.30, di=2.6, dk=.52, scale=(.95, 1.35), cells=1, lod=EUCB, ao=(.22, 1.0, .9), nroot=5, flare=(.38, .35), lobes=((3, .3), (4, .2)), rmax=.022, spacing=.031, tint=tone_of((.62, .68, .62), (.22, .24, .14), (.07, .06, .04)), wood=4900, gap=1.62, squash=1.0, spread=(14, 30), limb=4.2, wob=.30, trunk_wob=.22, lean=.35, exp_tip=.0062, w=HANG, curl=(-.2, .35), sides=20, wc=.78, field=.45, trop=(0, 0, .10), bend=.72, center_z=9.6, inner=.25)
@tree("eucalyptus_b")
def _(): return broadleaf("eucalyptus_b", 13.8, 9.0, 3.4, .27, 4, ellipsoid((0, 0, 8.6), 4.6, 4.2, 5.2, 6.0, 2.2, .28, 8), 0, None, EUC, "leaf_eucalyptus", "bark_eucalyptus", 1.1, 5700, head=(13, (1.0, 1.8), 6, (.50, .90)), per=26, step=.28, di=2.5, dk=.50, scale=(.95, 1.35), cells=1, lod=EUCB, ao=(.22, 1.0, .9), nroot=5, flare=(.42, .32), lobes=((2, .35), (5, .2)), rmax=.022, spacing=.031, tint=tone_of((.63, .68, .60), (.22, .24, .12), (.07, .06, .04)), wood=4900, gap=1.62, squash=1.0, spread=(16, 38), limb=3.8, wob=.34, trunk_wob=.2, lean=.3, exp_tip=.0062, w=HANG, curl=(-.2, .35), sides=20, wc=.78, field=.45, trop=(0, 0, .10), bend=.72, center_z=7.6, inner=.25)


@tree("jacaranda_a")
def _(): return broadleaf("jacaranda_a", 8.0, 7.6, 2.2, .15, 4, ellipsoid((0, 0, 5.4), 3.7, 3.5, 2.6, 2.2, 2.3), 44, (.55, .95), ["jac1", "jac2", "jac1", "jac2", "jac0"], "leaf_jacaranda", "bark_grey", 1.0, 3300, per=26, step=.20, di=1.9, dk=.42, scale=(.95, 1.35), nfill=0, nroot=4, flare=(.34, .22), bumps=flutes(((3, .5), (5, .3)), .10, 2.0, .3, .03, 9), bumps_r=.10, rmax=.012, spacing=.085, tint=tone_of((.72, .76, .62), (.18, .16, .10), (.08, .05, .03)), wood=5600, gap=1.12, squash=.7, spread=(22, 50), limb=2.2, wob=.40, trunk_wob=.06, lean=.22, smooth=26, exp_tip=.0050, w=dict(branch=.7, out=.55, rand=.6, up=.15), curl=(.1, .8), wc=.7, tip_n=4, bend=.70, inner=.2)


PINE = ["pine0", "pine1", "pine2"]
@tree("pine_aleppo_a")
def _(): return broadleaf("pine_aleppo_a", 10.8, 7.8, 3.3, .19, 5, ellipsoid((.35, .2, 7.35), 3.9, 3.6, 3.4, 3.3, 2.1, .24, 4), 0, None, PINE, "leaf_pine", "bark_pine", 1.0, 6500, z0=3.7, head=(24, (.62, 1.10), 5, (.28, .50)), per=30, step=.20, di=2.0, dk=.30, scale=(.74, 1.08), cells=1, nfill=170, fill_names=["pineb0", "pineb1"], lod=dict(big={"pine0": "pineb0", "pine1": "pineb1", "pine2": "pineb0"}), fscale=(.70, .95), nroot=4, flare=(.26, .30), lobes=((3, .14), (5, .08)), smooth=30, rmax=.016, spacing=.020, tint=tone_of((.72, .74, .66), (.20, .18, .12), (.08, .06, .04), (.76, 1.06)), wood=6200, gap=1.16, squash=.72, spread=(30, 66), limb=1.7, wob=.32, trunk_wob=.13, lean=.6, exp_tip=.0056, w=dict(branch=.45, out=.65, rand=.6, up=.5), curl=(-.3, .3), wc=.75, bend=.60, inner=.25, center_z=6.6, ao=(.12, 1.0, 1.0), shade=.22)


@tree("blossom_pink_a")
def _(): return broadleaf("blossom_pink_a", 3.7, 3.7, .85, .075, 5, ellipsoid((0, 0, 2.45), 1.8, 1.75, 1.2, 1.1, 2.3), 34, (.30, .52), ["blossom0", "blossom1", "blossom2"], "petal_blossom", "bark_brown", 1.0, 3000, per=30, step=.10, di=1.0, dk=.20, scale=(.72, 1.0), nfill=0, nroot=5, flare=(.40, .12), bumps=flutes(((2, .5), (3, .4)), .16, 1.0, .8, .06, 11), bumps_r=.03, rmax=.0090, spacing=.030, tint=tone_of((.76, .70, .74), (.16, .18, .16), (.05, .06, .05)), wood=5200, gap=1.0, spread=(22, 52), limb=1.0, wob=.7, trunk_wob=.10, sides=16, lean=.08, exp_tip=.0032, w=dict(branch=1.0, out=.45, rand=.45, up=.25), curl=(-.2, .4), wc=.6, field=.18, bend=.70, inner=.25, squash=.8, lod=dict(n1=(1250, 1700), n2=(150, 260)))


@tree("street_young_a")
def _():
    T = broadleaf("street_young_a", 3.6, 1.8, 1.95, .036, 4, ellipsoid((0, 0, 2.78), .92, .88, .82, .85, 2.2), 16, (.26, .44), ["street0", "street1", "street2"], "leaf_street", "bark_grey", 1.0, 1250, per=30, step=.09, di=.8, dk=.18, scale=(.75, 1.1), nfill=20, fscale=(1.0, 1.3), nroot=0, flare=(.22, .06), rmax=.0075, spacing=.05, tint=tone_of((.74, .76, .66), (.16, .14, .08), (.06, .05, .03)), wood=2600, gap=1.0, spread=(18, 42), limb=.7, wob=.5, trunk_wob=.03, sides=12, lean=.02, exp_tip=.0030, w=dict(branch=.8, out=.55, rand=.45, up=.15), wc=.6, field=.16, cells=3, bend=.68, inner=.3, lod=dict(n1=(420, 840), n2=(60, 130)))
    S = Mesh()
    for sx in (-1, 1):                                                                                   # two round stakes, a rubber tie at 1.35 m
        x = sx * .30; tube(S, [(x, 0, -.3), (x, .004, .6), (x, 0, 1.70)], [.030, .029, .028], 12, (.3, .3), close=True, v0=sx * .3); a = [(x * .97, -.031, 1.36), (x * .5, -.044, 1.36), (0, -.046, 1.355), (-.030 * sx, -.020, 1.355), (-.033 * sx, .012, 1.35), (0, .046, 1.345), (x * .5, .044, 1.36), (x * .97, .031, 1.36), (x * 1.1, 0, 1.36), (x * .97, -.031, 1.36)]; tube(T.setdefault("tie", Mesh()), a, [.0075] * len(a), 5, (.2, .2))
    T["lods"][0]["wood_stake"] = S; T["lods"][0]["rubber_black"] = T.pop("tie")
    for l, n in ((1, 6), (2, 4)):
        S = Mesh(); [tube(S, [(sx * .30, 0, -.1), (sx * .30, 0, 1.70)], [.030, .028], n, (.3, .3), close=True) for sx in (-1, 1)]; T["lods"][l]["wood_stake"] = S
    return T


# ---------------------------------------------------------------- conifers with a leader
def column(key, H, prof, names, mat, bark, ncards, r_base, bare=.25, tuft=(.20, .34), tall=2.3, ntuft=185, lean=.10, scale=(1.0, 1.5), out=.28, tint=None, tips=1, bend=.72, inner=.16, field=.16, core=460):
    """narrow cypress: upright flame-shaped tufts packed round the stem; prof = [(height share, half width)…]"""
    r = rng_of(key); z_, w_ = np.array(prof).T; wid = lambda z: np.interp(z / H, z_, w_); C, R = [], []; ax = lambda z: np.array([math.sin(z / H * 2.6 + 1) * lean * z / H, math.cos(z / H * 2.1) * lean * z / H, 0]); ga = 2.39996; zs = bare + (H - bare) * np.linspace(.01, .985, ntuft) ** .92
    for i, z in enumerate(zs): q = r.uniform(*tuft) * (.55 + .45 * min(1, wid(z) / max(w_))); a = i * ga + r.normal() * .26; w = max(0, wid(z) - q * .55) * r.uniform(.78, 1.12); C.append(ax(z) + np.array([math.cos(a) * w, math.sin(a) * w, z])); R.append(q)
    C, R = np.array(C), np.array(R); sk = Skeleton(); n = 26; zt = np.linspace(0, .95 * H, n); sk.path(np.array([(0, 0, -.2)] + [ax(z) + np.array([0, 0, z]) for z in zt]), tag=7); nt = len(sk.P)
    for i in range(0, len(C), 3): j = int(np.clip(np.searchsorted(zt, C[i][2] - .35), 1, n - 1)); d = C[i] - sk.P[j]; sk.path(np.array([sk.P[j], sk.P[j] + d * .5 + UP * .05, C[i]]), j)
    sk.finish(.006, r_base, smooth=0); sk.R[:nt] = np.interp(np.array(sk.P)[:nt, 2], [0, .12 * H, .95 * H], [r_base, r_base * .86, .012]); sk.R[nt:] = np.minimum(sk.R[nt:], .016); set_phase(sk, C, R); tg = r.normal(size=len(C)); tn = tint; cd = Cards(); wt = R ** 1.6; wt /= wt.sum(); cc = np.array([0, 0, H * .45]); cr = np.array([max(w_), max(w_), H * .62]); kk = r.choice(len(C), ncards, p=wt)
    out_ = {n: [(float(np.interp(t, np.linspace(0, 1, 9), CE.outline(n, 8)[i])) * v) for t in (.4, .7, .97) for i, v in ((1, -1), (2, 1))] for n in set(names)}
    def fit(c, p, d, s):
        """shortens a spray near the top until it stays inside the outline: pointed tip"""
        l = CE[c]["win"][3]
        for _ in range(16):
            ok = p[2] + d[2] * l * s < H
            for j, t in enumerate((.4, .7, .97)): e = p + d * (l * s * t); z = e[2]; hw = max(out_[c][2 * j:2 * j + 2]) * s; ok &= math.hypot(*(e - ax(z))[:2]) + hw * .8 < 1.12 * float(wid(z)) + .035 + .30 * (1 - float(smoothstep(.76 * H, .90 * H, z)))
            if ok: break
            s *= .9
        return s
    for k in kk:
        q = R[k]; u = r.random(); o = unit(np.array([C[k][0], C[k][1], 0]) - ax(C[k][2]) + r.normal(size=3) * (.05, .05, 0)); a = r.normal() * .9; o = np.array([o[0] * math.cos(a) - o[1] * math.sin(a), o[0] * math.sin(a) + o[1] * math.cos(a), 0]); ins = r.random() < inner; z = (u ** .8 * 2 - 1.05) * q * tall * .62; p = C[k] + o * q * (.75 * math.sqrt(max(0, 1 - (z / (q * tall)) ** 2)) - (.55 if ins else 0) - .30) + UP * z; t = max(0, z / (q * tall)); d = unit(UP + o * r.uniform(.5, 1.6) * out * (1 - .6 * t) + r.normal(size=3) * .13); s = r.uniform(*scale) * (.75 + .25 * min(1, q / tuft[1])) * (1.25 if ins else 1)
        if p[2] < bare * .6: p[2] = bare * .6 + r.random() * .2
        c = names[int(r.integers(len(names)))]; s = fit(c, p, d, s) if p[2] > .70 * H else s; cd.add(c, p, d, unit(o + r.normal(size=3) * .30), s, r.uniform(-.25, .15), r.uniform(.1, .4), r.normal() * .25, np.clip(tn(p, k, r, np.clip(p[2] / H, 0, 1), tg[k]), 0, 1) * (.8 if ins else 1), (k * .618) % 1, .04 + .5 * (p[2] / H) ** 2, k)
    zz = np.sort(r.random(core)) ** .85 * (H * .93 - bare) + bare                                                       # dark core: no sky and no stem through the gaps
    for i, z in enumerate(zz): a = i * ga + r.normal() * .4; o = np.array([math.cos(a), math.sin(a), 0]); w = wid(z); p = ax(z) + UP * (z - .16) + o * w * r.uniform(.22, .46); k = int(np.argmin(((C - p) ** 2).sum(1))); cd.add(names[i % len(names)], p, unit(UP + o * .18 + r.normal(size=3) * .1), o, scale[1] * r.uniform(.95, 1.25) * min(1, .45 + w), 0, .3, 0, np.clip(tn(p, k, r, z / H, tg[k]), 0, 1) * .72, (k * .618) % 1, .04 + .5 * (z / H) ** 2, k)
    for i in range(44): v = i / 44; z = H * (.86 + .125 * v); a = i * ga; o = np.array([math.cos(a), math.sin(a), 0]); k = len(C) - 1; c = names[i % len(names)]; p = ax(z) + UP * z + o * .02; d = unit(UP + o * .16 * (1 - v)); cd.add(c, p, d, o, fit(c, p, d, scale[0]), 0, .3, 0, np.clip(tn(ax(z) + UP * z, k, r, 1., 0.), 0, 1), .3, .5, k)
    fd = Field(cd, field); bn0 = blend_normals(C, R, cc, cr, .5, (1, 1, tall))
    def bn(P, k): a = P - np.stack([np.sin(P[:, 2] / H * 2.6 + 1) * lean * P[:, 2] / H, np.cos(P[:, 2] / H * 2.1) * lean * P[:, 2] / H, P[:, 2]], 1); return unit(bn0(P, k) * .55 + unit(a + UP * .18 * np.linalg.norm(a, axis=1, keepdims=True)) * .6)
    L = Mesh(); foliage(L, cd, bn, (2, 1), bend, fd, ao=(.12, 1.0, .85), shade=.2); B = Mesh(); branches(sk, B, 1.0, 1500, (12, 3), flare=(.35, .16, [(3, .3, 1.), (5, .2, 2.)]), wind=wind_of(sk, .5), r=r, rmin=.004, foot=.4); occlude_bark(B, fd); return lower(dict(lods=[{mat: L, bark: B}], size=(H, 2 * max(w_)), sk=sk, cards=cd, clumps=(C, R), field=fd, normals=bn, r=r, crown=(cc, cr)), mat, bark, 1.0, (160, 2290), (24, 320), bend, (.12, 1.0, .85), .2, sx=(1.5, 1.7), axis=lambda z: np.stack([np.sin(z / H * 2.6 + 1) * lean * z / H, np.cos(z / H * 2.1) * lean * z / H, z], 1))


CYP = ["cypress0", "cypress1", "cypress2"]
@tree("cypress_a")
def _(): return column("cypress_a", 10.6, [(0, .34), (.03, .50), (.12, .64), (.35, .74), (.55, .68), (.75, .48), (.88, .27), (.95, .13), (1, .02)], CYP, "leaf_cypress", "bark_brown", 4150, .13, tint=tone_of((.70, .72, .68), (.14, .14, .08), (.05, .05, .03)))
@tree("cypress_b")
def _(): return column("cypress_b", 8.8, [(0, .40), (.04, .60), (.15, .80), (.38, .90), (.58, .78), (.76, .56), (.9, .34), (1, .06)], CYP, "leaf_cypress", "bark_brown", 4150, .13, tint=tone_of((.72, .72, .64), (.14, .14, .08), (.06, .05, .03)), tuft=(.24, .42), ntuft=145, lean=.18, out=.38)


def conifer(key, H, prof, clear, nclump, rad, names, mat, bark, ncards, r_base, tall=1.5, lean=.3, scale=(1.0, 1.4), tint=None, twin=0.0, w=None, step=.24, per=30, wood=5200, bend=.72, nfill=60, curl=(-.4, .2), field=.34, gap=.95):
    """old broad cypress: leader with rising limbs, separate tufts, ragged outline"""
    r = rng_of(key); z_, w_ = np.array(prof).T; ws = {k: r.normal() for k in range(12)}; wid = lambda z: float(np.interp(z / H, z_, w_)); C, R = [], []; fl = [r.uniform(0, 6.283) for _ in range(4)]; rag = lambda a, z: 1 + .16 * math.sin(2 * a + fl[0] + z * .9) + .14 * math.sin(3 * a + fl[1] - z * 1.3) + .10 * math.sin(z * 2.7 + fl[2])
    for _ in range(9000):
        if len(C) >= nclump: break
        z = clear + (H - clear) * r.random() ** 1.25; q = r.uniform(*rad) * (.6 + .4 * wid(z) / max(w_)); a = r.uniform(0, 6.283); m = max(0, wid(z) * rag(a, z) - q * .6); w0 = m * (r.uniform(.72, 1.05) if r.random() < .8 else r.uniform(.15, .7)); c = np.array([math.cos(a) * w0, math.sin(a) * w0, z])
        if C and (np.linalg.norm((np.array(C) - c) / (1, 1, tall), axis=1) < gap * (np.array(R) + q) * .5).any(): continue
        C.append(c); R.append(q)
    C, R = np.array(C), np.array(R); sk = Skeleton(); zz = np.unique(np.r_[-.22, 0, .04, .09, .16, .25, .37, .52, np.arange(.75, .93 * H, step)]); L0 = lambda z: np.array([math.sin(z / H * 3 + fl[3]) - math.sin(fl[3]), math.cos(z / H * 2.4) - 1, 0]) * lean * z / H; sk.path(np.array([L0(max(z, 0)) + UP * z for z in zz]), tag=7); nt = len(sk.P)
    if twin: j = int(np.searchsorted(zz, H * .34)); p0 = sk.P[j]; sk.path(spline([p0, p0 + np.array([twin * .5, twin * .2, H * .09]), p0 + np.array([twin * .9, twin * .45, H * .26]), p0 + np.array([twin * .95, twin * .5, H * .50])], step), j)
    first = int(np.searchsorted(zz, clear * .75)); A, _ = cloud(C, R, r, per, squash=(1, 1, tall)); A = A[A[:, 2] > clear * .7]; sk.grow(A, r, step, 2.6, .42, trop=(0, 0, .10), first=first, inertia=.5); sk.tag[nt:] = [0] * (len(sk.P) - nt); sk.finish(.0062, r_base, keep=nt, smooth=5); sk.R[:nt] = np.minimum(sk.R[:nt], np.interp(zz, [0, H * .93], [r_base, .02])); set_phase(sk, C, R); cc = np.array([0, 0, clear + (H - clear) * .36]); cr = np.array([max(w_), max(w_), (H - clear) * .66]); tg = r.normal(size=len(C)); tints = lambda P, k, r: np.clip(tint(P, k, r, float(np.clip((P[2] - clear) / (H - clear), 0, 1)), tg[int(k)]), 0, 1)
    cd = leafcards(sk, C, R, names, r, ncards, cc, .020, .10, scale, w or dict(branch=.45, out=.55, rand=.35, up=.65), curl, tints=tints, squash=(1, 1, tall), z0=clear * .55, tip_n=2); fill(cd, C, R, cc, names, r, nfill, (1.3, 1.8), tints, H=H); fd = Field(cd, field); bn = blend_normals(C, R, cc, cr, .72, (1, 1, tall)); L = Mesh(); foliage(L, cd, bn, (2, 1), bend, fd, ao=(.12, 1.0, .9), shade=.2); B = Mesh(); rf = rootfoot(r, 5, r_base * .9, .22, r_base * 1.3); fl_ = flutes(((3, .5), (5, .3)), .12, 3., .3, .04, key); branches(sk, B, 1.0, wood, (24, 3), flare=(.30, .28, [(3, .35, 1.), (5, .25, 2.), (7, .1, 0.)]), wind=wind_of(sk, .5), r=r, bumps=lambda th, L, P: fl_(th, L, P) + rf(th, L, P), bumps_r=.10, foot=.5); occlude_bark(B, fd)
    return lower(dict(lods=[{mat: L, bark: B}], size=(H, 2 * max(w_)), sk=sk, cards=cd, clumps=(C, R), field=fd, normals=bn, r=r, crown=(cc, cr)), mat, bark, 1.0, (1100, 1790), (90, 290), bend, (.12, 1.0, .9), .2, sx=(1.25, 1.35), axis=lambda z: np.stack([0 * z, 0 * z, z], 1))


OLD = ["cypold0", "cypold1", "cypress0", "cypold0", "cypold1"]
@tree("broad_cypress_a")
def _(): return conifer("broad_cypress_a", 14.2, [(0, 1.2), (.18, 1.9), (.30, 2.5), (.45, 2.35), (.65, 1.7), (.82, .95), (1, .12)], 2.4, 74, (.42, .80), OLD, "leaf_cypress", "bark_cypress", 4100, .205, tint=tone_of((.70, .70, .66), (.16, .16, .12), (.07, .06, .05)))
@tree("broad_cypress_b")
def _(): return conifer("broad_cypress_b", 12.0, [(0, 1.1), (.15, 1.7), (.30, 2.3), (.48, 2.3), (.68, 1.8), (.84, 1.15), (1, .25)], 1.7, 66, (.42, .78), OLD, "leaf_cypress", "bark_cypress", 4000, .19, tint=tone_of((.72, .70, .60), (.16, .16, .10), (.07, .06, .04)), twin=1.0, lean=.4)


# ---------------------------------------------------------------- palms
def arc(p, az, el, L, drop, n, side=0.0, pw=1.6):
    """arching leaf stalk: starts at elevation el (rad), bends down by `drop` (rad) towards the tip"""
    t = (np.arange(n) + .5) / n; e = el - drop * t ** pw; a = az + side * t; d = np.stack([np.cos(a) * np.cos(e), np.sin(a) * np.cos(e), np.sin(e)], 1) * L / n; return np.vstack([np.asarray(p, float), np.asarray(p, float) + np.cumsum(d, 0)])


def frond_up(pts): T = np.gradient(pts, axis=0); h = np.array([T[0][0], T[0][1], 0]); h = unit(h) if np.linalg.norm(h) > 1e-4 else np.array([1., 0, 0]); u = np.cross(np.cross(h, UP), T); return unit(np.where((u @ UP)[:, None] < -.2, u, u))


def trunk(m, H, r_of, r, lean=.15, sides=16, step=.28, flare=None, bumps=None, z1=None, wind=.35, tile=1.0, top=None, tint=(1, 1, 1), foot=0.0):
    z = np.unique(np.r_[-.2, 0, .07, .16, .3, .5, np.arange(.75, H, step), H]); a, b = r.uniform(0, 6.283), r.uniform(0, 6.283); ax = lambda q: np.stack([np.sin(q / H * 2.2 + a) - math.sin(a), np.cos(q / H * 1.9 + b) - math.cos(b), 0 * q], -1) * lean * (np.maximum(q, 0) / H)[..., None]; P = ax(z) + z[:, None] * UP; tube(m, P, r_of(np.maximum(z, 0)), sides, (tile, tile), flare, bumps, tint=tint, wind=wind * (np.maximum(z, 0) / H) ** 2, ph=.1, close=True, foot=foot); return lambda q: ax(np.asarray(q, float)) + np.asarray(q, float)[..., None] * UP


def boots(m, axis, r_of, z0, z1, r, dz=.021, w=.16, h=.17, out=.035, tint=lambda u, r: np.array([1, .92, .8]), k=.30, up=.6, closed=True):
    """old leaf bases in spirals: cut wedges (7 triangles each), or only their front and top (4)"""
    n = int((z1 - z0) / dz)
    for i in range(n):
        z = z0 + (i + .5) * dz; a = i * 2.39996 + r.normal() * .06; u = (z - z0) / (z1 - z0); c = axis(z); R = float(r_of(np.array(z))); o = np.array([math.cos(a), math.sin(a), 0]); s = np.array([-o[1], o[0], 0]); q = (.75 + .25 * r.random()); W, Hh, O = w * q, h * q, out * r.uniform(.7, 1.3) * (1 + 1.2 * u ** 6); p = c + o * R * .97; V = np.array([p - s * W * .5, p + s * W * .5, p + o * O + UP * Hh * up + s * W * k, p + o * O + UP * Hh * up - s * W * k, p - o * R * .1 + UP * Hh, p + o * O * .5 - UP * .02, p - o * R * .06 + UP * Hh - s * W * k * .9, p - o * R * .06 + UP * Hh + s * W * k * .9]); F = [(0, 5, 3), (5, 2, 3), (5, 1, 2)] + ([(3, 2, 7), (3, 7, 6), (0, 3, 6), (1, 7, 2)] if closed else [(3, 2, 4)])
        P = np.concatenate([V[list(f)] for f in F]); N = np.repeat([unit(np.cross(V[f[1]] - V[f[0]], V[f[2]] - V[f[0]])) for f in F], 3, 0); N = unit(N * .65 + o * .5); m.add(P, N, np.stack([(P - p) @ s * 1.5 + i * .37, (P - p) @ UP * 1.5 + i * .11], 1), np.append(tint(u, r) * r.uniform(.8, 1.0), .82), (0, 0), np.arange(len(F) * 3).reshape(-1, 3))


def stumps(m, axis, r_of, z0, z1, r, dz=.021, w=.16, h=.17, out=.035, tint=lambda u, r: np.array([1, .92, .8]), up=.6, nu=4, nv=2):
    """the same leaf bases for the nearest level: rounded shields that wrap round the trunk, lean outwards and end in a slanting cut (20 triangles each)"""
    t = np.linspace(-1, 1, nu + 1); v = np.linspace(0, 1, nv + 1)[:, None]; arch = 1 - np.abs(t) ** 2.6; g = np.arange(nv * (nu + 1)).reshape(nv, nu + 1)[:, :-1].ravel(); F = np.concatenate([np.stack([g, g + 1, g + nu + 2], 1), np.stack([g, g + nu + 2, g + nu + 1], 1)]); K = np.stack([np.arange(nu), np.arange(1, nu + 1), np.full(nu, nu + 1)], 1)
    for i in range(int((z1 - z0) / dz)):
        z = z0 + (i + .5) * dz; a = i * 2.39996 + r.normal() * .05; u = (z - z0) / (z1 - z0); c = axis(z); R = float(r_of(np.array(z))); q = r.uniform(.80, 1.08); W, Hh, O = w * q * .56, h * up * r.uniform(.82, 1.12), out * r.uniform(.75, 1.25) * (1 + 1.2 * u ** 6); lean, cut = r.normal() * .10, r.normal() * .10
        wd = W * (1.12 - .44 * v ** 1.4) * t; ht = (v * (1 + .16 * (1 - t * t) + cut * t)) * Hh - .015; th = a + (wd + lean * W * v) / R; d = R * .985 + O * (.10 + .90 * v ** .85) * arch; P = c + np.stack([np.cos(th) * d, np.sin(th) * d, np.broadcast_to(ht, d.shape)], -1); o = np.array([math.cos(a), math.sin(a), 0]); tn = np.append(tint(u, r) * r.uniform(.74, 1.04), 1)
        N = unit(np.cross(np.gradient(P, axis=1), np.gradient(P, axis=0))); N = unit(N * np.sign((N * o).sum(-1, keepdims=True)) + o * .15); uv = np.stack([wd * 1.6 + i * .37, ht * 1.6 + i * .11 + 0 * wd], -1); C = np.empty(d.shape + (4,)); C[..., :3] = tn[:3] * (.86 + .14 * v[..., None]); C[..., 3] = (.34 + .62 * v) * (1 - .30 * np.abs(t) ** 2); m.add(P.reshape(-1, 3), N.reshape(-1, 3), uv.reshape(-1, 2), C.reshape(-1, 4), (0, 0), F)
        top = np.vstack([P[-1], (P[-1, 0] + P[-1, -1]) / 2 - o * R * .02 - UP * .012]); nt = unit(UP + o * .35); q = np.column_stack([np.repeat((np.clip(tn[:3] * (1.16, 1.10, .98), 0, 1))[None], nu + 2, 0), np.r_[np.full(nu + 1, .95), .45]]); m.add(top, np.repeat(nt[None], nu + 2, 0), np.stack([(top - c) @ np.cross(UP, o) * 1.6 + i * .23, (top - c) @ o * 1.6], 1), q, (0, 0), K if np.cross(top[1] - top[0], top[-1] - top[0]) @ UP > 0 else K[:, ::-1])


def sphere_out(c, k=.55): c = np.asarray(c, float); return lambda P: unit(unit(P - c) + UP * k)


def washingtonia(key, H, r0, r1, nfan, ndead, skirt, petiole=(.80, 1.20), size=(.98, 1.20), lean=.35, base=.62):
    r = rng_of(key); B, L, D, S = Mesh(), Mesh(), Mesh(), Mesh(); zt = H - 1.75; rad = lambda z: np.interp(z, [0, .12 * zt, .5 * zt, zt], [r0 * 1.18, r0, (r0 + r1) / 2, r1]); ax = trunk(B, zt, rad, r, lean, 20, .22, (base, .30, [(3, .10, 1.), (7, .06, 2.), (12, .035, .5)]), wind=.30, foot=.5); T = ax(zt); cc = T + UP * .55; out = sphere_out(cc - UP * .5, .35)
    fans = []
    for i in range(nfan):
        u = (i + .5) / nfan; az = i * 2.39996 + r.normal() * .12; el = math.radians(np.interp(u, [0, .25, .6, 1], [84, 58, 14, -48]) + r.normal() * 7); l = r.uniform(*petiole) * (.72 + .28 * min(1, u * 3)); p0 = T + UP * (.42 - .50 * u) + np.array([math.cos(az), math.sin(az), 0]) * r1 * .55; q = arc(p0, az, el, l, math.radians(np.interp(u, [0, 1], [14, 46])), 5, r.normal() * .15); d = unit(q[-1] - q[-2]); up = frond_up(q)[-1]; X = np.cross(d, up); hang = math.radians(np.interp(u, [0, .10, .35, .75, 1], [4, 22, 46, 54, 34]) + r.normal() * 9); tl = r.normal() * .30; d = unit(turn(d[None], X[None], np.array([-hang]))[0]); up = unit(np.cross(X, d)); up = turn(up[None], d[None], np.array([tl]))[0]; s = r.uniform(*size) * (.80 + .20 * min(1, u * 3)); fans.append((q, d, up, s, u, i))
    cd = Cards(); [cd.add("wash0", q[-1], d, up, s) for q, d, up, s, u, i in fans]; dead = []
    for i in range(ndead):
        u = (i + .5) / ndead; z = zt + .05 - skirt * u ** 1.05; az = i * 2.39996 + r.normal() * .2; o = np.array([math.cos(az), math.sin(az), 0]); fl = r.uniform(.14, .40) * (1 - .45 * u) + (.35 if u < .08 else 0); d = unit(-UP + o * fl + r.normal(size=3) * .06); s = r.uniform(.85, 1.15) * (1 - .15 * u); p = ax(z) + o * (rad(z) * .9 + .06 * (1 - u)); dead.append((p, d, unit(o + UP * .15), s, u, i)); cd.add("wash_dead0", p, d, o, s)
    fd = Field(cd, .22); ao = lambda P: np.clip(.15 + .85 * fd.light(P) ** .8, 0, 1)
    for q, d, up, s, u, i in fans:
        t = np.clip(np.array([.86, .90, .84]) + np.array([.10, .06, -.05]) * (1 - u) + np.array([.10, .02, -.12]) * (u > .82), 0, 1) * r.uniform(.84, 1.0); fan(L, "wash0" if i % 3 else "wash1", q[-1], d, up, s, r.uniform(.05, .28), r.uniform(.30, .75) + .25 * u, 9, 3, 118 if i % 3 else 108, out, .32, t, ao, (.30, .75), (i * .618) % 1, -r.uniform(.05, .32)); tube(S, q, np.interp(np.linspace(0, 1, 6), [0, .12, 1], [.030, .017, .010]) * s, 4, (.5, .5), tint=(1, 1, 1), wind=np.linspace(.08, .30, 6), ph=(i * .618) % 1, ao=ao(q))
    m2 = Cards()
    for p, d, o, s, u, i in dead: c = np.clip(np.array([1, .94, .86]) * (1 - .30 * u) * r.uniform(.72, 1.0), 0, 1); m2.add("wash_dead0" if r.random() < .6 else "wash_dead1", p, d, o, s, r.uniform(-.35, .25), r.uniform(.15, .55), r.normal() * .3, c, (i * .618) % 1, .06 + .18 * (1 - u))
    foliage(D, m2, lambda P, k: unit((P - ax(P[:, 2])) * (1, 1, 0) + UP * .15), (3, 2), .55, fd, ao=(.16, 1.0, .8), tipwind=.14, shade=.15); boots(B, ax, rad, zt - .15, zt + .42, r, .016, .15, .20, .05, tint=lambda u, r: np.array([1, .86, .70])); cone(B, T, r1 * .9, .55); occlude_bark(B, fd, .2)
    lods = [{"leaf_washingtonia": L, "leaf_palm_dead": D, "palm_petiole": S, "bark_palm": B}]
    for lv in (1, 2):
        L, D, S, B = Mesh(), Mesh(), Mesh(), Mesh(); trunk(B, zt, rad, rng_of(key), lean, (18, 8, 5)[lv], (.22, 1.1, 4.)[lv], (base, .30, []), wind=.30)
        for q, d, up, s, u, i in fans:
            t = np.array([.90, .92, .82]) * (.86 + .1 * ((i * .37) % 1))
            if lv == 1: fan(L, "wash0" if i % 3 else "wash1", q[-1], d, up, s, .16, .55 + .3 * u, 5, 2, 118 if i % 3 else 108, out, .35, t, ao, (.30, .75), (i * .618) % 1, -.18); tube(S, q[[0, 2, 5]], np.array([.026, .015, .010]) * s, 3, (.5, .5), wind=np.array([.08, .18, .30]), ph=(i * .618) % 1, ao=ao(q[[0, 2, 5]])) if i % 4 != 3 else None
            else: fan(L, "wash0", q[-1], d, up, s * 1.05, .12, .6, 4, 1, 118, out, .4, t, ao, (.30, .75), (i * .618) % 1, -.15)
        k = (0, 3, 5)[lv]; m2 = Cards(); g = (1, 1.36, 1.62)[lv]; [m2.add("wash_dead0", p + o * .01 - d * CE["wash_dead0"]["win"][3] * s * (g - 1) * .85, d, o, s * g, 0, .3, 0, np.array([1, .94, .86]) * (1 - .30 * u) * .70, (i * .618) % 1, .1) for p, d, o, s, u, i in dead[::k]]; foliage(D, m2, lambda P, k: unit((P - ax(P[:, 2])) * (1, 1, 0) + UP * .15), (2, 1) if lv == 1 else (1, 1), .6, fd, ao=(.16, 1.0, .8), shade=.15); occlude_bark(B, fd, .2); lods.append({"leaf_washingtonia": L, "leaf_palm_dead": D, "bark_palm": B, **({"palm_petiole": S} if lv == 1 else {})})
    return even(dict(lods=lods, size=(H, 2 * (petiole[1] + 1.0)), cards=cd, field=fd, r=r, crown=(cc, np.array([1.9, 1.9, 1.7]))), "leaf_washingtonia")


def cone(m, T, r1, h): tube(m, [T - UP * .05, T + UP * h * .5, T + UP * h], [r1, r1 * .7, r1 * .18], 8, (1, 1), close=True)


def feather_palm(key, H, zt, r_of, nf, L, cells, mat, el, drop, strips, sides=20, lean=.25, boot=None, dead=0, wide=1.0, bend=.35, tint=None, rach=(.026, .006), rach_mat="palm_petiole", pw=1.6, base=.30, lift=.30, size=4.0, seg=9, flare_h=.25, step=.22, side=.12, roll=.6, barkid="bark_palm", out_k=.6, bumps=None):
    """date palms, queen palm.  el / drop: tables over the age u (0 = youngest, upright); strips = [(V angle, width)…] planes of leaflets per frond"""
    r = rng_of(key); B, S, M, D = Mesh(), Mesh(), Mesh(), Mesh(); ax = trunk(B, zt, r_of, r, lean, sides, step, (base, flare_h, [(4, .10, 1.), (7, .06, 2.), (12, .035, .5)]), bumps, wind=.25, tint=(.50, .46, .42) if boot else (1, 1, 1), foot=.5); r_foot = lambda z: r_of(z) * (1 + base * np.exp(-z / flare_h)); T = ax(zt); fr = []; cd = Cards(); R1 = float(r_of(np.array(zt))); cc = T + UP * .3; out = sphere_out(cc - UP * 1.2, out_k)
    for i in range(nf):
        u = (i + .5) / nf; az = i * 2.39996 + r.normal() * .10; e = math.radians(np.interp(u, *el) + r.normal() * 4); dr = math.radians(np.interp(u, *drop) * r.uniform(.85, 1.15)); l = L * r.uniform(.90, 1.06) * np.interp(u, [0, .12, .3, 1], [.62, .85, 1, .94]); p0 = T + UP * (lift * (1 - u) - .12 * u) + np.array([math.cos(az), math.sin(az), 0]) * R1 * (.25 + .6 * u); q = arc(p0, az, e, l, dr, seg, r.normal() * side, pw); q[:, 2] = np.where(q[:, 2] < .53, .18 + .35 * np.exp((q[:, 2] - .53) / .35), q[:, 2]); fr.append((q, u, i, cells[int(r.integers(len(cells)))], r.normal() * roll))       # low fronds come to lie on the ground
        for j in range(1, seg, 2): cd.add("ficus0", q[j], unit(q[j + 1] - q[j]), UP, 1.6)
    fd = Field(cd, .32); ao = lambda P: np.clip(.18 + .82 * fd.light(P) ** .8, 0, 1)
    for q, u, i, c, ro in fr:
        up = frond_up(q); t = np.clip(tint(u, r), 0, 1) if tint else np.ones(3); ph = (i * .618) % 1; W = CE[c]["win"]; sc = np.linalg.norm(np.diff(q, axis=0), axis=1).sum() / W[3]
        for k, (f, w) in enumerate(strips): frond(M, c, q, up, f * r.uniform(.8, 1.2), wide * w * sc, out, bend, t * (1 - .10 * k), ao, np.linspace(.06, .85, seg + 1) ** 1.2, ph, roll=ro)
        n = seg - 1; tube(S, q[:n + 1] - up[:n + 1] * .004, np.interp(np.linspace(0, 1, n + 1), [0, .08, .3, 1], [rach[0] * 1.7, rach[0], rach[0] * .62, rach[1]]), 4, (.5, .5), wind=(np.linspace(.06, .85, seg + 1) ** 1.2)[:n + 1], ph=ph, ao=ao(q[:n + 1]))
    for i in range(dead):
        az = i * 2.39996 * 1.7 + 1; q = arc(T + np.array([math.cos(az), math.sin(az), 0]) * R1 * .9 - UP * .15, az, math.radians(-28), L * .72, math.radians(58), 6, 0, .7); frond(D, "date_dead", q, frond_up(q), .5, 1.0, out, .3, np.array([1, .95, .9]) * r.uniform(.75, 1), ao, np.linspace(.05, .5, 7), (i * .37) % 1)
    for zz, kw in boot or (): stumps(B, ax, r_foot, *zz, r, **kw)
    cone(B, T, R1 * .95, lift + .15); occlude_bark(B, fd, .2); lods = [{mat: M, barkid: B, rach_mat: S, **({"leaf_palm_dead": D} if dead else {})}]
    def level(lv, wf=1.0):
        B, S, M, D = Mesh(), Mesh(), Mesh(), Mesh(); trunk(B, zt, (lambda z: np.asarray(r_of(z)) * 1.07) if boot else r_of, rng_of(key), lean, (sides, 9, 5)[lv], (step, .8, 3.)[lv], (base, flare_h, []), wind=.25, tint=((.58, .54, .49), (.77, .72, .65))[lv - 1] if boot else (1, 1, 1)); k = 1 if lv == 1 else max(1, round(nf / 34)); idx = [0, 2, 4, 6, 7, 9] if lv == 1 else [0, 3, 6, 9]
        for q, u, i, c, ro in fr[::k]:
            up = frond_up(q); t = np.clip(tint(u, r), 0, 1) if tint else np.ones(3); ph = (i * .618) % 1; W = CE[c]["win"]; sc = np.linalg.norm(np.diff(q, axis=0), axis=1).sum() / W[3]; w = np.linspace(.06, .85, seg + 1) ** 1.2; p = q[idx]
            for f, wd in (strips if lv == 1 and len(strips) > 2 else strips[:1]): frond(M, c, p, up[idx], f * .8, wide * wd * sc * (1, 1.05, 1.15 + .15 * (k > 1))[lv] * wf, out, bend, t * .95, ao, w[idx], ph, roll=ro)
            if lv == 1: tube(S, p[[0, 1, 3]], [rach[0] * 1.5, rach[0] * .8, rach[1]], 3, (.5, .5), wind=w[idx][[0, 1, 3]], ph=ph, ao=ao(p[[0, 1, 3]]))
        for zz, kw in (boot or ()) if lv == 1 else (): boots(B, ax, r_foot, *zz, r, **{**kw, "dz": kw["dz"] * 2.6, "w": kw["w"] * 1.5, "h": kw["h"] * 1.5, "closed": False})
        for i in range(dead if lv == 1 else 0): az = i * 2.39996 * 1.7 + 1; q = arc(T + np.array([math.cos(az), math.sin(az), 0]) * R1 * .9 - UP * .15, az, math.radians(-28), L * .72, math.radians(58), 3, 0, .7); frond(D, "date_dead", q, frond_up(q), .5, 1.0, out, .3, np.array([1, .95, .9]) * .85, ao, np.linspace(.05, .5, 4), (i * .37) % 1)
        occlude_bark(B, fd, .2); return {mat: M, barkid: B, **({rach_mat: S} if lv == 1 else {}), **({"leaf_palm_dead": D} if lv == 1 and dead else {})}
    from look import weigh
    a0 = weigh(lods[0], H, size)[1]
    for lv in (1, 2):                                                                                    # leaflets wide enough to cover as much as LOD0
        l = level(lv); q = a0 / weigh(l, H, size)[1]; lods.append(l if abs(q - 1) < .05 else level(lv, float(np.clip(q ** 1.3, .7, 2.0))))
    return even(dict(lods=lods, size=(H, size), cards=cd, field=fd, r=r, crown=(cc, np.array([size / 2, size / 2, size / 2]))), mat)


@tree("washingtonia_a")
def _(): return washingtonia("washingtonia_a", 12.4, .21, .16, 50, 170, 2.1, petiole=(.92, 1.32))
@tree("washingtonia_b")
def _(): return washingtonia("washingtonia_b", 8.2, .27, .21, 50, 250, 3.3, petiole=(1.0, 1.45), size=(1.05, 1.3), lean=.12, base=.5)


@tree("date_palm_a")
def _():
    rad = lambda z: np.interp(z, [0, .5, 4.6, 5.6], [.215, .195, .185, .215]); gr = lambda u, r: np.array([.86, .82, .75]) * (1 - .10 * u); br = lambda u, r: np.array([.92, .80, .64])
    return feather_palm("date_palm_a", 8.9, 5.6, rad, 58, 3.75, ["date0", "date1"], "leaf_date", ([0, .15, .5, .85, 1], [86, 72, 44, 10, -10]), ([0, .3, 1], [22, 62, 74]), ((.55, 1.0), (.12, 1.0)), lean=.35, boot=[((.02, 4.7), dict(dz=.0140, w=.19, h=.190, out=.032, tint=gr)), ((4.7, 5.75), dict(dz=.0135, w=.15, h=.24, out=.085, tint=br, up=.8))], tint=lambda u, r: np.array([.84, .88, .84]) + np.array([.10, .08, .02]) * (1 - u) * r.uniform(.4, 1), size=7.0, bend=.30)


@tree("date_palm_b")
def _():
    rad = lambda z: np.interp(z, [0, .5, 2.9, 3.9], [.235, .215, .205, .235]); gr = lambda u, r: np.array([.84, .80, .73]) * (1 - .10 * u); br = lambda u, r: np.array([.92, .80, .64])
    return feather_palm("date_palm_b", 7.1, 3.9, rad, 50, 3.6, ["date1", "date0"], "leaf_date", ([0, .15, .5, .85, 1], [86, 70, 40, 4, -22]), ([0, .3, 1], [26, 66, 76]), ((.55, 1.0), (.12, 1.0)), lean=.22, boot=[((.02, 3.0), dict(dz=.0135, w=.20, h=.200, out=.040, tint=gr)), ((3.0, 4.05), dict(dz=.0130, w=.16, h=.26, out=.10, tint=br, up=.8))], tint=lambda u, r: np.array([.82, .88, .86]) + np.array([.10, .08, .02]) * (1 - u) * r.uniform(.4, 1), size=6.8, bend=.30, dead=6)


@tree("canary_palm_a")
def _():
    rad = lambda z: np.interp(z, [0, .3, 1.0, 1.7], [.36, .33, .33, .40]); br = lambda u, r: np.array([.88, .77, .62])
    return feather_palm("canary_palm_a", 5.2, 1.7, rad, 84, 3.55, ["date0", "date1"], "leaf_date", ([0, .12, .45, .8, 1], [88, 74, 46, 12, -16]), ([0, .3, 1], [24, 70, 92]), ((.60, 1.0), (.14, 1.0)), lean=.05, boot=[((.02, 1.85), dict(dz=.0095, w=.215, h=.25, out=.060, tint=br))], tint=lambda u, r: np.array([.62, .72, .50]) + np.array([.12, .10, .03]) * (1 - u) * r.uniform(.4, 1), size=6.8, bend=.35, rach=(.030, .007))


@tree("queen_palm_a")
def _():
    rad = lambda z: np.interp(z, [0, .4, 3.0, 5.0], [.165, .145, .135, .115]); rg = lambda th, Lz, P: .018 * np.exp(-((Lz % .19) / .02) ** 2)
    return feather_palm("queen_palm_a", 7.6, 5.0, rad, 21, 3.15, ["syag0"], "leaf_syagrus", ([0, .2, .6, 1], [86, 66, 40, 4]), ([0, .3, 1], [40, 92, 104]), ((.45, 1.0), (-.10, 1.15), (-.75, 1.1)), lean=.30, tint=lambda u, r: np.array([.82, .86, .80]) + np.array([.10, .08, .0]) * (1 - u) * r.uniform(.4, 1), size=5.2, bend=.35, lift=.9, pw=1.35, rach=(.024, .006), roll=.5, step=.095, base=.35)


LK = {}
def look(ids, out, mode=""):
    from look import views
    rows = []
    for n in ids:
        n, _, l = n.partition(":"); t = time.time(); T = TREES[n]["f"](); M = T["lods"][int(l or 0)]; print(n, {k: m.tris for k, m in M.items()}, "clumps", len(T["clumps"][0]) if "clumps" in T else "-", f"area {T['field'].area:.0f} m2" if "field" in T else "", f"{time.time() - t:.1f} s", flush=True); rows.append(views(M, T["size"], mode=mode, W=int(LK.get("w", 560)), H=int(LK.get("h", 700)), pick=LK.get("v", "0123"))); print(f"{time.time() - t:.1f} s")
    w = max(r.shape[1] for r in rows); cv2.imwrite(out, np.concatenate([np.pad(r, ((0, 0), (0, w - r.shape[1]), (0, 0))) for r in rows]), [cv2.IMWRITE_JPEG_QUALITY, 90])


def lods(ids, out):
    """LOD0 | LOD1 | LOD2 from the same place"""
    from look import atlas, barks, flat, ground, merged, shade
    R = []
    for n in ids:
        T = TREES[n]["f"](); h, d = T["size"]; g = ground(); D = max(h * .62, d * .72) / math.tan(math.radians(17)); w, H = int(LK.get("w", 420)), int(LK.get("h", 520)); k = float(LK.get("ss", 2)); R.append(np.concatenate([shade(merged(flat(l), (g[0], g[1], np.zeros(len(g[1]), bool), np.zeros(len(g[1]), int), ["ground"])), (D * .77, -D * .64, h * .25 + 1), (0, 0, h * .47), 34, w, H, ss=int(k), barktex=barks()) for l in T["lods"]], 1)); print(n, [sum(m.tris for m in l.values()) for l in T["lods"]], T.get("match"), flush=True)
    cv2.imwrite(out, np.concatenate(R), [cv2.IMWRITE_JPEG_QUALITY, 90])


if __name__ == "__main__":
    a = [q for q in sys.argv[1:] if "=" not in q]; LK.update(q.split("=") for q in sys.argv[1:] if "=" in q)
    if a and a[0] == "--lods": lods(a[2:], a[1])
    if a and a[0] == "--look": o = a[1]; m = a[2] if a[2] in ("clay", "ao", "albedo", "normal", "vn", "wind") else ""; look(a[3 if m else 2:], o, m)
