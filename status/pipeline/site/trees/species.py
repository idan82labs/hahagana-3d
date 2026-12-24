"""All trees: shape, foliage and levels of detail.  Every function returns dict(lods=[{material: Mesh}], size=(height, crown width), …).
usage: python3 species.py [--look out.jpg [mode]] id …"""
import math, sys, time
import cv2
import numpy as np
from common import *
from skeleton import Skeleton, clumps, cloud, ellipsoid, resample, spline, wander
from treekit import CE, Cards, Field, Mesh, foliage, occlude_bark, rdp, tube

TREES = {}


def tree(name, **k):
    def deco(f): TREES[name] = dict(f=f, **k); return f
    return deco


def blend_normals(C, R, cc, cr, wc=.65, squash=(1, 1, .85)):
    """bent normal = mix of clump and crown ellipsoid; k = clump index (-1: crown only)"""
    C, R, cc, cr = (np.asarray(v, float) for v in (C, R, cc, cr))
    def f(P, k):
        a = unit((P - cc) / cr ** 2); k = np.asarray(k); b = unit((P - C[k]) / np.asarray(squash) ** 2); return unit(a * (1 - wc) + b * np.where(k >= 0, wc, 0)[:, None])
    return f


def branches(sk, m, tile, budget, sides=(16, 3), rmin=.0045, flare=None, bumps=None, bumps_r=.06, wind=None, tint=None, r=None, v_jit=True, sag=0.0, trunk_tag=0, collar=.28):
    """tubes for a whole skeleton with about `budget` triangles: tolerance found by bisection"""
    ch = [c for c in sk.chains() if len(c) > 1]; rad = sk.R; H = sk.P[:, 2].max(); wd = wind or (lambda i: np.zeros(len(i)))
    def sides_of(q): return int(np.clip(round(3 + (sides[0] - 3) * (q / rad.max()) ** .55), sides[1], sides[0]))
    def plan(tol):
        o, n = [], 0
        for c in ch:
            c = np.array(c); q = rad[c].copy()
            if c[0] != 0 and sk.par[c[0]] >= -1 and len(c) > 1: q[0] = min(q[0], q[1] * 1.12)
            big = np.nonzero(q > rmin)[0]
            if len(big) < 2: continue
            c = c[:big[-1] + 1]; q = q[:big[-1] + 1]; k = rdp(np.column_stack([sk.P[c], q * 1.5]), np.maximum(tol * (q * .5 + .012), 1e-4)); k = np.union1d(k, np.nonzero(sk.tag[c] == 7)[0]); s = sides_of(q.max()); n += (len(k) - 1) * s * 2; o.append((c[k], q[k], s))
        return o, n
    a, b = .02, 60.
    for _ in range(22):
        t = math.sqrt(a * b); o, n = plan(t)
        if n > budget: a = t
        else: b = t
    o, n = plan(b); r = r or np.random.default_rng(1)
    for c, q, s in o:
        P = sk.P[c]; trunk = sk.par[c[0]] < 0; tube(m, P, q, s, (tile, tile), flare if trunk else None, bumps if q.max() > bumps_r else None, (1, 1, 1) if tint is None else tint(c), wd(c), sk.phase[c[-1]] if hasattr(sk, "phase") else 0, 0 if trunk else r.uniform(0, 3), 1.0, 0 if trunk else collar)
    return m


def twig_points(sk, rmax, spacing, r, z0=0.0):
    """places along the thin wood where twigs may sit -> node index, tip flag"""
    thin = np.nonzero((sk.R <= rmax) & (sk.P[:, 2] > z0) & (sk.par >= 0))[0]; o = []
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


def wind_of(sk, amp=.6, pw=1.6): H = sk.P[:, 2].max(); Lm = sk.L.max(); return lambda c: amp * np.clip(sk.P[c, 2] / H, 0, 1) ** pw * np.clip(1 - sk.R[c] / sk.R.max(), 0, 1) ** .8


def set_phase(sk, C, R): sk.phase = (np.argmin(((sk.P[:, None] - C[None]) ** 2).sum(-1) / R[None] ** 2, 1) * .618) % 1


# ---------------------------------------------------------------- broadleaf trees grown into clouds
def broadleaf(key, H, W, trunk, r_base, n_limb, env, nclump, rad, names, mat, bark, tile, cards, per=46, step=.17, di=1.5, dk=.33, spread=(28, 58), limb=1.5, exp_tip=.0042, inner=.12, gap=.95, squash=.85, scale=(1.0, 1.35), wood=5200, flare=(.55, .30), lobes=((3, .35), (5, .25), (7, .12)), bend=.74, tint=None, w=None, curl=(-.1, .55), rmax=.012, spacing=.11, lean=.10, bumps=None, ao=(.13, 1.0, .9), rotate=0, wob=.45, center_z=None, cells=2, trop=(0, 0, .05), weight=None, field=.28, droop=0, wc=.65, sides=18, tip_n=2, z0=0.0, smooth=6, trunk_wob=.10):
    r = rng_of(key); lo, hi, f = env; C, R = clumps(r, nclump, env, rad, inner, gap, squash=squash, weight=weight); sk = Skeleton(); top = np.array([r.normal() * lean, r.normal() * lean, trunk]); base = np.array([0, 0, -.22]); mid = np.array([[r.normal() * trunk_wob * .6, r.normal() * trunk_wob * .6, trunk * q] for q in (.38, .7)]); tp = spline([base, (0, 0, .02), *mid, top], step); zz = np.unique(np.r_[-.22, 0, .05, .12, .22, .36, np.arange(.52, trunk, max(.2, trunk / 9)), trunk]); zz = zz[zz <= trunk]; tp = np.column_stack([np.interp(zz, tp[:, 2], tp[:, k]) for k in (0, 1)] + [zz]); fork = sk.path(tp, tag=7); nt = len(sk.P); a0 = r.uniform(0, 6.283)
    for i in range(n_limb):
        a = a0 + 6.283 * i / n_limb + r.normal() * .25; t = math.radians(r.uniform(*spread)); d = np.array([math.cos(a) * math.sin(t), math.sin(a) * math.sin(t), math.cos(t)]); j = max(1, fork - int(r.integers(0, max(1, min(4, nt // 6))))); sk.path(wander(sk.P[j], d, limb * r.uniform(.75, 1.2), step, wob, r, (0, 0, .25)), j)
    if n_limb == 0: pass
    A, I = cloud(C, R, r, per, squash=(1, 1, squash)); A = A[A[:, 2] > z0 + .1]; nl = len(sk.P); sk.grow(A, r, step, di, dk, first=max(1, nt - 3), trop=trop); sk.tag[nt:] = [0] * (len(sk.P) - nt); sk.finish(exp_tip, r_base, keep=nt, smooth=smooth); cc = (lo + hi) / 2; cc[2] = cc[2] - .12 * (hi - lo)[2] if center_z is None else center_z; cr = (hi - lo) / 2; set_phase(sk, C, R)
    tg = {k: r.normal() for k in range(len(C))}; tn = tint or (lambda P, k, r, h, g: np.array([.86 + .10 * h + .06 * g, .86 + .08 * h + .04 * g, .80]) * r.uniform(.82, 1.08))
    tints = lambda P, k, r: np.clip(tn(P, k, r, float(np.clip(((P - cc) / cr)[2] * .5 + .5, 0, 1)), tg[int(k)]), 0, 1); cd = leafcards(sk, C, R, names, r, cards, cc, rmax, spacing, scale, w or dict(branch=.5, out=.8, rand=.5, up=.1), curl, tints=tints, tip_n=tip_n, z0=z0, squash=(1, 1, squash)); fd = Field(cd, field)
    bn = blend_normals(C, R, cc, cr * (1, 1, 1.0), wc, (1, 1, squash)); L = Mesh(); foliage(L, cd, bn, (cells, 1), bend, fd, ao=ao, shade=.18); B = Mesh(); ph = [(k, s, r.uniform(0, 6.283)) for k, s in lobes]; branches(sk, B, tile, wood, (sides, 3), flare=(*flare, ph), bumps=bumps, wind=wind_of(sk), r=r); occlude_bark(B, fd)
    return dict(lods=[{mat: L, bark: B}], size=(H, W), sk=sk, cards=cd, clumps=(C, R), field=fd, normals=bn, r=r, crown=(cc, cr))


@tree("ficus_a")
def _(): return broadleaf("ficus_a", 7.2, 6.2, 1.75, .20, 5, ellipsoid((0, 0, 4.35), 3.05, 2.95, 2.85, 2.35, 2.3), 62, (.62, 1.0), ["ficus0", "ficus1", "ficus2"], "leaf_ficus", "bark_grey", 1.0, 3300)


def look(ids, out, mode=""):
    from look import views
    rows = []
    for n in ids:
        n, _, l = n.partition(":"); t = time.time(); T = TREES[n]["f"](); M = T["lods"][int(l or 0)]; print(n, {k: m.tris for k, m in M.items()}, "clumps", len(T["clumps"][0]) if "clumps" in T else "-", f"area {T['field'].area:.0f} m2" if "field" in T else "", f"{time.time() - t:.1f} s", flush=True); rows.append(views(M, T["size"], mode=mode)); print(f"{time.time() - t:.1f} s")
    w = max(r.shape[1] for r in rows); cv2.imwrite(out, np.concatenate([np.pad(r, ((0, 0), (0, w - r.shape[1]), (0, 0))) for r in rows]), [cv2.IMWRITE_JPEG_QUALITY, 90])


if __name__ == "__main__":
    a = sys.argv[1:]
    if a[0] == "--look": o = a[1]; m = a[2] if a[2] in ("clay", "ao", "albedo", "normal", "vn", "wind") else ""; look(a[3 if m else 2:], o, m)
