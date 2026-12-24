"""Branch skeletons: space colonisation towards clouds of attraction points, pipe-model radii, chains for meshing."""
import math
import numpy as np
from scipy.spatial import cKDTree
from common import *


def resample(pts, step):
    pts = np.asarray(pts, float); d = np.r_[0, np.cumsum(np.linalg.norm(np.diff(pts, axis=0), axis=1))]; n = max(1, int(round(d[-1] / step))); s = np.linspace(0, d[-1], n + 1); return np.stack([np.interp(s, d, pts[:, k]) for k in range(3)], 1)


def spline(ctrl, step):
    """Catmull-Rom through control points, even steps"""
    c = np.asarray(ctrl, float); c = np.vstack([2 * c[0] - c[1], c, 2 * c[-1] - c[-2]]); o = []
    for i in range(1, len(c) - 2):
        t = np.linspace(0, 1, 13)[:-1, None]; a, b, d, e = c[i - 1:i + 3]; o.append(.5 * (2 * b + (d - a) * t + (2 * a - 5 * b + 4 * d - e) * t ** 2 + (3 * b - a - 3 * d + e) * t ** 3))
    return resample(np.vstack(o + [c[-2:-1]]), step)


def wander(p, d, L, step, wob, r, bend=(0, 0, 0)):
    """irregular limb: direction does a damped random walk"""
    n = max(2, int(L / step)); p, d = np.array(p, float), unit(d); o = [p]; v = np.zeros(3)
    for _ in range(n): v = v * .75 + r.normal(size=3) * wob * step ** .5; d = unit(d + v * step ** .5 + np.asarray(bend, float) * step); p = p + d * step; o.append(p)
    return np.array(o)


class Skeleton:
    def __init__(s): s.P, s.par, s.tag = [], [], []

    def path(s, pts, parent=-1, tag=0):
        """adds a polyline; its first point is dropped when it continues an existing node"""
        for p in (pts if parent < 0 else pts[1:]): s.P.append(np.asarray(p, float)); s.par.append(parent); s.tag.append(tag); parent = len(s.P) - 1
        return parent

    def nearest(s, p): return int(np.argmin(np.linalg.norm(np.array(s.P) - p, axis=1)))

    def grow(s, A, r, step=.18, di=1.6, dk=.36, inertia=.45, trop=(0, 0, .06), jitter=.12, iters=260, first=0, maxn=9000, fork=0., reach=.6):
        """space colonisation; nodes before index `first` do not sprout.  fork (m) = least distance between two side shoots that still have more than `reach` to go: no rows of parallel sticks"""
        A = np.asarray(A, float); P = [np.array(p) for p in s.P]; par = list(s.par); D = [unit(P[i] - P[q]) if q >= 0 else UP for i, q in enumerate(par)]; alive = np.ones(len(A), bool); trop = np.asarray(trop, float); side, quiet = [], set(); kids = np.zeros(len(P), int)
        for i, q in enumerate(par):
            if q >= 0: kids[q] += 1
        kids = list(kids); stall = 0
        for _ in range(iters):
            if not alive.any() or len(P) > maxn: break
            X = np.array(P); X[:first] = 1e6; X[list(quiet)] = 1e6; d, i = cKDTree(X).query(A[alive]); al = np.nonzero(alive)[0]; ok = d < di
            if not ok.any(): di *= 1.35; stall += 1; continue
            G = {}
            for a, n in zip(al[ok], i[ok]): G.setdefault(int(n), []).append(a)
            new = []
            for n, l in G.items():
                if fork and kids[n] and np.linalg.norm(A[l] - P[n], axis=1).min() > reach:
                    if side and np.linalg.norm(np.array(side) - P[n], axis=1).min() < fork: quiet.add(n); continue
                    side.append(P[n])
                v = unit(A[l] - P[n]).mean(0); q = np.linalg.norm(v)
                if q < .08: v = v + r.normal(size=3) * .3
                w = unit(unit(v) + D[n] * inertia + trop + r.normal(size=3) * jitter); new.append((n, P[n] + w * step, w))
            k0 = len(P); T = cKDTree(np.array(P))
            for n, p, w in new:
                if kids[n] > 3 or T.query(p)[0] < step * .45: alive[G[n][int(r.integers(len(G[n])))]] = False; continue
                P.append(p); par.append(n); D.append(w); kids.append(0); kids[n] += 1; s.tag.append(s.tag[n])
            if len(P) > k0: q = cKDTree(np.array(P[k0:])).query(A)[0]; alive &= q > dk
        s.P, s.par = P, par; return s

    def finish(s, r_tip, r_base, smooth=6, droop=0.0, exp=None, keep=None):
        """arrays, smoothing, pipe-model radii: r = r_tip * tips^(1/e), e chosen so that the trunk gets r_base"""
        n = len(s.P); P = np.array(s.P); par = np.array(s.par); kids = [[] for _ in range(n)]
        for i, q in enumerate(par):
            if q >= 0: kids[q].append(i)
        order = np.argsort([0] * 0) if n == 0 else s._order(par); tips = np.zeros(n)
        for i in order[::-1]: tips[i] = tips[kids[i]].sum() if kids[i] else 1
        root = int(np.nonzero(par < 0)[0][0]); e = math.log(max(2, tips[root])) / math.log(r_base / r_tip) if exp is None else exp; R = r_tip * tips ** (1 / e); fix = np.zeros(n, bool); fix[root] = True
        if keep is not None: fix[:keep] = True
        for _ in range(smooth):
            Q = P.copy(); m = np.nonzero((par >= 0) & ~fix)[0]; main = np.array([max(kids[i], key=lambda j: tips[j]) if kids[i] else -1 for i in m]); h = main >= 0; Q[m[h]] = P[m[h]] * .5 + .25 * P[par[m[h]]] + .25 * P[main[h]]; P = Q
        L = np.zeros(n)
        for i in order:
            if par[i] >= 0: L[i] = L[par[i]] + np.linalg.norm(P[i] - P[par[i]])
        s.P, s.par, s.kids, s.tips, s.R, s.L, s.order, s.tag = P, par, kids, tips, R, L, order, np.array(s.tag)
        # slow growth of radius along a chain (no jumps at forks)
        for i in order:
            if par[i] >= 0: R[i] = min(R[i], R[par[i]] * .995)
        s.dir = np.array([unit(P[i] - P[par[i]]) if par[i] >= 0 else UP for i in range(n)]); return s

    @staticmethod
    def _order(par):
        """parents before children"""
        n = len(par); dep = np.full(n, -1); dep[par < 0] = 0
        while (dep < 0).any(): m = (dep < 0) & (dep[np.maximum(par, 0)] >= 0); dep[m] = dep[par[m]] + 1
        return np.argsort(dep, kind="stable")

    def chains(s):
        """lists of node indices; every chain follows the thickest child, side chains start with their parent node"""
        o = []; stack = [int(i) for i in np.nonzero(s.par < 0)[0]]; first = set(stack)
        while stack:
            i = stack.pop(); c = [i] if i in first else [int(s.par[i]), i]
            while s.kids[i]:
                k = sorted(s.kids[i], key=lambda j: -s.tips[j] * (1 + .8 * max(0, float(s.dir[j] @ s.dir[i])))); i = k[0]; stack += k[1:]; c.append(i)
            o.append(c)
        return o


def clumps(r, n, env, rad, inner=.0, gap=.8, tries=6000, squash=1.0, weight=None):
    """clump centres inside an envelope: env(p rows) -> signed depth (m, > 0 inside).  Poisson-like spacing `gap` x mean radius; most of them close to the surface"""
    lo, hi, f = env; C, R = [], []
    for _ in range(tries):
        if len(C) >= n: break
        p = lo + (hi - lo) * r.random(3); d = f(p[None])[0]; q = r.uniform(*rad)
        if d < q * .55 or (d > q * 1.9 and r.random() > inner): continue
        if weight is not None and r.random() > weight(p): continue
        if C and (np.linalg.norm((np.array(C) - p) / (1, 1, squash), axis=1) < gap * (np.array(R) + q) * .5 * 2 * .5).any(): continue
        C.append(p); R.append(q)
    return np.array(C), np.array(R)


def ellipsoid(c, rx, ry, rz, low=None, power=2.0, rag=0.0, seed=0):
    """envelope; `low` = different half height below the centre, rag = uneven outline (share of the radius)"""
    c = np.asarray(c, float); low = rz if low is None else low; m = min(rx, ry); g = rng_of("rag", seed); W = [(unit(g.normal(size=3)), g.uniform(1.5, 4), g.uniform(0, 6.283)) for _ in range(5)]
    def f(p):
        q = p - c; u = unit(q); q = q / (1 + rag * sum(np.sin(u @ a * k + b) for a, k, b in W) / 2.2)[:, None]; z = np.where(q[:, 2] > 0, q[:, 2] / rz, q[:, 2] / low); h = np.hypot(q[:, 0] / rx, q[:, 1] / ry); return (1 - (h ** power + np.abs(z) ** power) ** (1 / power)) * m
    return c - (rx, ry, low), c + (rx, ry, rz), f


def heads(r, n, env, rad, per, sub, inner=.0, gap=1.1, squash=1.0, sgap=.8):
    """two levels: big separate heads, each made of `per` smaller clumps -> clump centres, radii, head centre and radius of every clump"""
    H, Q = clumps(r, n, env, rad, inner, gap, squash=squash); C, R, I = [], [], []
    for i, (h, q) in enumerate(zip(H, Q)):
        k0 = len(C)
        for _ in range(500):
            if len(C) - k0 >= per: break
            a = r.uniform(*sub); d = unit(r.normal(size=3) + (0, 0, .25)); c = h + d * (1, 1, squash) * max(0, q - a) * r.uniform(.75, 1.05)
            if len(C) > k0 and (np.linalg.norm(np.array(C[k0:]) - c, axis=1) < sgap * (np.array(R[k0:]) + a) * .5).any(): continue
            C.append(c); R.append(a); I.append(i)
    return np.array(C), np.array(R), H[I], Q[I]


def cloud(C, R, r, per=60, shell=.55, squash=(1, 1, .85)):
    """attraction points inside clumps, denser near their outside; returns points and clump index"""
    A, I = [], []
    for k, (c, q) in enumerate(zip(C, R)): n = max(6, int(per * (q / R.mean()) ** 2)); d = unit(r.normal(size=(n, 3))); A.append(c + d * (q * (shell + (1 - shell) * r.random(n)) ** 1)[:, None] * squash); I += [k] * n
    return np.concatenate(A), np.array(I)
