"""Foliage atlas of the lobby plants, painted leaf by leaf: albedo + alpha, normal, ambient occlusion, roughness, translucency -> assets/plants/atlas_lobby_{albedo,normal,arh}.ktx2 (CONTRACT 3.5).
usage: status/tools/heavy python status/pipeline/furniture/furniture_lobby_foliage.py [--png]
CELLS gives the pixel boxes (row 0 = top, 2048 atlas), cell(name) the uv rectangle, SIZE the real size of a cell in metres (width, height). Twigs and fronds grow from the bottom centre of the cell upwards."""
import math, struct, subprocess, sys
from pathlib import Path
import cv2, numpy as np
HERE = Path(__file__).resolve().parent; sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE.parents[0] / "textures"))
from furniture_lobby_textures import srgb, lin, noise, S, ROOT
N = 2048
CELLS = {"olive0": (0, 0, 508, 600), "olive1": (512, 0, 1020, 600), "olive2": (1024, 0, 1532, 600), "olive3": (1536, 0, 2044, 600),
         "frond0": (0, 608, 700, 1632), "frond1": (708, 608, 1300, 1504), "monstera0": (1308, 608, 1756, 1080), "monstera1": (1764, 608, 2044, 912), "box0": (1308, 1088, 1756, 1504), "vine0": (1764, 920, 1900, 1504), "vine1": (1908, 920, 2044, 1504),
         "cover0": (0, 1640, 600, 2044), "cover1": (608, 1640, 1208, 2044), "box1": (1216, 1512, 1664, 1928), "blade0": (1672, 1512, 1736, 2044), "blade1": (1744, 1512, 1808, 2044), "blade2": (1816, 1512, 1880, 2044), "cane": (1888, 1512, 1960, 2044), "stem": (1968, 1512, 2044, 2044)}
SIZE = {"olive0": (.33, .39), "olive1": (.33, .39), "olive2": (.33, .39), "olive3": (.33, .39), "frond0": (.75, 1.10), "frond1": (.63, .96), "monstera0": (.36, .38), "monstera1": (.24, .26), "box0": (.26, .24), "box1": (.26, .24), "vine0": (.085, .365), "vine1": (.085, .365), "cover0": (.36, .2424), "cover1": (.36, .2424), "blade0": (.030, .34), "blade1": (.030, .34), "blade2": (.030, .34), "cane": (.09, .665), "stem": (.05, .35)}


def cell(n, pad=1.0): x0, y0, x1, y1 = CELLS[n]; return (x0 + pad) / N, 1 - (y1 - pad) / N, (x1 - pad) / N, 1 - (y0 + pad) / N


class Leafs:
    """layered painter; units: metres of the cell, origin bottom centre, y up; painted at SS times the atlas resolution"""
    def __init__(s, name, ss=2, seed=0):
        x0, y0, x1, y1 = CELLS[name]; s.w, s.h = (x1 - x0) * ss, (y1 - y0) * ss; s.k = s.h / SIZE[name][1]; s.ss = ss; s.r = np.random.default_rng(seed); z = lambda *c: np.zeros((s.h, s.w) + c, np.float32); s.A, s.C, s.N, s.O, s.R, s.T = z(), z(3), z(3), z() + 1, z() + .5, z(); s.N[..., 2] = 1; s.n = noise(max(s.w, s.h), 40, seed + 1, 4)[:s.h, :s.w]; s.f = noise(max(s.w, s.h), 260, seed + 2, 3)[:s.h, :s.w]

    def _box(s, pts, m):
        p = np.asarray(pts, float); x = p[:, 0] * s.k + s.w / 2; y = s.h - p[:, 1] * s.k; a, b = int(max(0, x.min() - m)), int(min(s.w, x.max() + m + 1)); c, d = int(max(0, y.min() - m)), int(min(s.h, y.max() + m + 1))
        if b <= a or d <= c: return None
        X, Y = np.meshgrid((np.arange(a, b) + .5 - s.w / 2) / s.k, (s.h - np.arange(c, d) - .5) / s.k); return np.s_[c:d, a:b], X.astype(np.float32), Y.astype(np.float32)

    def _put(s, q, a, col, nrm, rough, trans, shade, reach):
        if a.max() <= 0: return
        if shade: s.O[q] *= 1 - shade * np.clip(cv2.GaussianBlur(a, (0, 0), reach * s.k), 0, 1)
        e = a[..., None]; s.C[q] = s.C[q] * (1 - e) + col * e; s.N[q] = s.N[q] * (1 - e) + nrm * e; s.O[q] = s.O[q] * (1 - a) + a; s.R[q] = s.R[q] * (1 - a) + rough * a; s.T[q] = s.T[q] * (1 - a) + trans * a; s.A[q] = s.A[q] + a * (1 - s.A[q])

    def leaf(s, p, ang, L, W, prof, c0, c1, under=None, pitch=0.0, roll=0.0, bend=0.0, fold=.35, rib=(1.3, .0011), rough=.45, trans=1.0, shade=.5, veins=0, vk=.10, edge=0.0, cut=None, var=.12, wav=0.0):
        """p base, ang direction (deg, 90 = up), L length, W half width, prof(s) -> 0..1; pitch / roll = tilt out of the picture (deg); bend = sideways curvature (rad over the length); c0 base colour, c1 tip colour (sRGB hex)"""
        cp, sp, cr, sr = math.cos(math.radians(pitch)), math.sin(math.radians(pitch)), math.cos(math.radians(roll)), math.sin(math.radians(roll)); L2, W2 = L * max(.25, cp), W * max(.3, abs(cr)); a = math.radians(ang); d = np.array([math.cos(a), math.sin(a)]); n = np.array([-d[1], d[0]]); tip = np.asarray(p) + d * L2 + n * bend * L2 / 2; mid = np.asarray(p) + d * L2 / 2 + n * bend * L2 / 8
        g = s._box([p, tip, mid], (W2 + .004) * s.k + 14)
        if g is None: return
        q, X, Y = g; x, y = X - p[0], Y - p[1]; u, v = x * d[0] + y * d[1], x * n[0] + y * n[1]; t = np.clip(u / L2, 0, 1); v = v - bend * L2 / 2 * t * t; hw = W2 * prof(t); hw = hw * (1 + wav * np.sin(t * 23 + s.r.uniform(0, 6))) if wav else hw; ins = np.where((u >= 0) & (u <= L2), hw - np.abs(v), -1.0); k = v / np.maximum(hw, 1e-5)
        if cut is not None: ins = np.minimum(ins, cut(t, k, hw))
        al = np.clip(ins * s.k + .5, 0, 1).astype(np.float32)
        base = lin(srgb(c0)) * (1 - t[..., None] ** 1.3) + lin(srgb(c1)) * t[..., None] ** 1.3; base = base * (1 + var * s.r.normal()); nn = s.n[q]; base = base * (1 + .07 * nn[..., None] + .05 * s.f[q][..., None]); ribm = np.exp(-(np.abs(v) / (rib[1] * (1.15 - .8 * t))) ** 2) if rib else 0
        if veins: ph = (t - .33 * np.abs(k)) * veins; vv = np.abs(ph - np.round(ph)); vm = np.exp(-(vv / .085) ** 2) * (1 - ribm); base = base * (1 + vk * vm[..., None]); dv = np.sign(ph - np.round(ph)) * vm * .5
        else: dv = 0
        if rib: base = base * (1 + (rib[0] - 1) * ribm[..., None])
        if edge: base = base * (1 + edge * np.clip(np.abs(k) - .75, 0, 1)[..., None] * 4)
        if under and (cp < 0 or cr < 0): pass
        cross = np.tanh(k * 5) * fold * (1 - .3 * np.abs(k)) + .22 * k; a1 = -cross * (1 if cr >= 0 else -1) + sr * 1.0; a0 = -sp * 1.0 + .35 * (t - .5) + (dv if veins else 0) * .35; nx, ny = d[0] * a0 + n[0] * -a1, d[1] * a0 + n[1] * -a1; nz = np.full_like(nx, max(.3, abs(cp * cr))); N_ = np.stack([nx, ny, nz], -1); N_ /= np.linalg.norm(N_, axis=-1, keepdims=True)
        s._put(q, al, base.astype(np.float32), N_.astype(np.float32), np.full_like(al, rough) + .04 * nn, trans, shade, .0045)

    def stem(s, pts, r0, r1, col, rough=.75, trans=.1, shade=.35):
        P = np.asarray(pts, float); g = s._box(P, max(r0, r1) * s.k + 12)
        if g is None: return
        q, X, Y = g; D = np.full(X.shape, 1e9); K = np.zeros(X.shape); Z = np.zeros(X.shape); H = np.zeros(X.shape + (2,)); m = len(P) - 1
        for i in range(m):
            a, b = P[i], P[i + 1]; ab = b - a; l2 = ab @ ab + 1e-12; t = np.clip(((X - a[0]) * ab[0] + (Y - a[1]) * ab[1]) / l2, 0, 1); dx, dy = X - a[0] - t * ab[0], Y - a[1] - t * ab[1]; dd = np.hypot(dx, dy); w = dd < D; D[w] = dd[w]; K[w] = (i + t[w]) / m; sg = np.sign(ab[0] * dy - ab[1] * dx); Z[w] = (sg * dd)[w]; nn = np.array([-ab[1], ab[0]]) / math.sqrt(l2); H[w] = nn
        R = r0 + (r1 - r0) * K; al = np.clip((R - D) * s.k + .5, 0, 1).astype(np.float32); e = np.clip(Z / np.maximum(R, 1e-6), -1, 1) * .85; N_ = np.dstack([H[..., 0] * e, H[..., 1] * e, np.sqrt(1 - e * e)]); c = lin(srgb(col)) * (1 + .12 * s.n[q][..., None] + .10 * s.f[q][..., None]); s._put(q, al, c.astype(np.float32), N_.astype(np.float32), np.full_like(al, rough), trans, shade, .004)

    def out(s):
        k = s.ss; f = lambda x: cv2.resize(x, (s.w // k, s.h // k), interpolation=cv2.INTER_AREA); a = f(s.A); d = np.maximum(a, 1e-4); c = f(s.C * s.A[..., None]) / d[..., None]; n = f(s.N * s.A[..., None]) / d[..., None]; return a, c, n, f(s.O), f(s.R), f(s.T)


prof_olive = lambda t: np.sin(np.pi * np.clip(t, 0, 1) ** .82) ** .82 * (1 - .12 * t)
prof_box = lambda t: np.sin(np.pi * np.clip(t, 0, 1) ** .9) ** .6
prof_blade = lambda t: np.minimum(1, (t / .10) ** .6) * np.clip((1 - t) / .62, 0, 1) ** .62
def prof_mon(t): a = np.sqrt(np.clip(1 - (1 - t / .30) ** 2, 0, 1)); b = np.clip(1 - (np.clip(t - .30, 0, 1) / .70) ** 1.75, 0, 1) ** .92; return np.where(t < .30, a, b)
prof_heart = lambda t: np.clip(np.sin(np.pi * np.clip((t + .10) / 1.10, 0, 1) ** .66), 0, 1) ** .62


def olive(name, seed):
    c = Leafs(name, 2, seed); r = c.r; H = SIZE[name][1]
    def path(p, ang, L):
        n = 12; pts = [np.array(p, float)]; a = ang; cv = r.normal(0, 1.6)
        for i in range(n): a += cv + r.normal(0, 1.6); pts.append(pts[-1] + L / n * np.array([math.cos(math.radians(a)), math.sin(math.radians(a))]))
        return np.array(pts)
    def shoot(P, L, r0, lv):
        n = 12; seg = np.r_[0, np.cumsum(np.linalg.norm(np.diff(P, axis=0), axis=1))]; at = lambda q: np.array([np.interp(q, seg, P[:, 0]), np.interp(q, seg, P[:, 1])]); dr = lambda q: math.degrees(math.atan2(*(at(q + .004) - at(q - .004))[::-1])); jobs = []; q = .035 if lv == 0 else .012; f = 0
        while q < L * .985:
            for sd in (-1, 1):
                if r.random() < .06: continue
                t = q / L; ln = r.uniform(.046, .070) * (1 - .38 * t ** 3) * (1 if lv == 0 else .86); jobs.append((q, sd, ln, 34 + r.normal(0, 13) + 14 * (1 - t)))
            q += r.uniform(.0125, .019)
        jobs.append((L * .992, 0, .046, 0)); c.stem(P, r0, r0 * .35, "#8b8a6b" if lv else "#857c62"); order = r.permutation(len(jobs))
        for i in order:
            q, sd, ln, an = jobs[i]; t = q / L; un = r.random() < .24; pit = r.uniform(-48, 48); ro = r.uniform(-50, 50); y = r.random()
            if un: a0, a1 = "#a3ab8d", "#b1b79b"
            else: a0, a1 = [("#5c6b45", "#6b794f"), ("#67764b", "#7a8657"), ("#54633f", "#65734a"), ("#788552", "#8f985f")][int(r.choice(4, p=[.34, .34, .2, .12] if t < .7 else [.2, .3, .1, .4]))]
            c.leaf(at(q), dr(min(q, L - .005)) + sd * an, ln, ln * r.uniform(.092, .118), prof_olive, a0, a1, None, pit, ro, r.normal(0, .22), .30, (1.32 if not un else .9, .0007), .42 if not un else .62, .75, .48)
        return P
    L = H * .83; a0 = 90 + r.normal(0, 2); M = path((0.0, 0.0), a0, L); xm = SIZE[name][0] / 2 - .016
    for k in range(4 + seed % 2):
        q = (.09 + .17 * (k + r.uniform(.1, .7)) / 4.5) / L * 12; i = int(q); p = M[i] + (M[i + 1] - M[i]) * (q - i); sd = 1 if k % 2 else -1; l = r.uniform(.12, .175) * (1 - .06 * k)
        for _ in range(12):
            P = path(p, a0 - sd * r.uniform(30, 46), l)
            if np.abs(P[:, 0]).max() < xm and P[:, 1].max() < H - .02: break
            l *= .93
        shoot(P, l, .0012, 1)
    shoot(M, L, .0022, 0); return c.out()


def frond(name, seed):
    """areca frond, flat, rachis from bottom to top"""
    c = Leafs(name, 1, seed); r = c.r; H = SIZE[name][1]; L = H * .90; W = SIZE[name][0] / 2; n = 46; P = np.array([(.012 * math.sin(2.2 * t), t * L) for t in np.linspace(0, 1, 24)]); jobs = []
    for i in range(n):
        t = .055 + .915 * (i / (n - 1)) ** .94
        for sd in (-1, 1): ln = min(W * .87 / max(.35, math.sin(math.radians(62 - 40 * t))), (.40 * math.sin(math.pi * min(1, (t + .16) / 1.12) ** .8) ** .55 + .02) * (1 - .62 * np.clip((t - .80) / .20, 0, 1) ** 1.5)) * r.uniform(.92, 1.03); jobs.append((t, sd, ln, 62 - 44 * t ** 1.3 + r.normal(0, 3)))
    for i in r.permutation(len(jobs)): t, sd, ln, an = jobs[i]; y = r.random(); c.leaf((np.interp(t, np.linspace(0, 1, 24), P[:, 0]) + sd * .002, t * L + r.normal(0, .003)), 90 - sd * an, ln, .0125 * (1 - .35 * t), prof_blade, "#4f7a27" if y < .6 else "#5a862d", "#6f9836" if y < .7 else "#86a543", None, r.uniform(-22, 22), sd * 18 + r.uniform(-22, 22), -sd * r.uniform(.05, .30), .42, (1.25, .0009), .38, .9, .34, 0)
    c.stem(P, .0052, .0014, "#9fae4e", .4, .3); return c.out()


def monstera(name, seed, splits):
    c = Leafs(name, 2, seed); r = c.r; w, h = SIZE[name]; L = h * .955
    sl = [(.18 + .66 * i / max(1, splits - 1) + r.normal(0, .008), r.uniform(.40, .52), r.uniform(.030, .042)) for i in range(splits)]; ho = [(.24 + .52 * i / 3, .22 + r.uniform(-.02, .03), r.uniform(.028, .040)) for i in range(4)] if splits > 3 else []
    def cut(t, k, hw):
        z = np.full(t.shape, 1.0); a = np.abs(k); lean = t - .20 * a
        for i, (s0, k0, ww) in enumerate(sl): d = np.abs(lean - s0 * .92) - ww * (.32 + .68 * smooth((a - k0) / (1 - k0))) ; z = np.minimum(z, np.where(a > k0, np.maximum(d, (k0 + .02 - a)), 1.0) * L)
        z = np.minimum(z, np.where(t < .15, a * hw - .050 * L * (1 - t / .15) ** .8, 1.0))
        for s0, k0, rr in ho: z = np.minimum(z, (np.hypot((lean - s0 * .92 - .04) * 1.9, (a - k0) * .42) - rr) * L)
        return z
    smooth = lambda x: np.clip(x, 0, 1) ** 1.4
    c.leaf((0, h * .02), 90, L, w * .485, prof_mon, "#2c5325", "#3d6a2d", None, 0, 0, 0, .16, (1.75, .0032 * h / .38), .30, .8, 0, 9, .26, .05, cut, 0, .008); c.stem([(0, 0), (0, h * .16)], .0032, .0024, "#7c9a4f"); return c.out()


def cluster(name, seed, cols, ln, wd, n, dome=.92, prof=prof_box, rough=.38):
    """bushy tuft of small leaves (boxwood, ground cover): dense in the middle, loose outline"""
    c = Leafs(name, 2, seed); r = c.r; w, h = SIZE[name]
    for i in range(int(n / 9)): a = r.uniform(0, 360); d = r.uniform(.1, .40); p = np.array([w * d * math.cos(math.radians(a)), h / 2 + h * d * math.sin(math.radians(a))]); c.stem([p * .2 + np.array([0, h * .4]), p], .0010, .0007, "#6d6b40")
    for i in range(n):
        q = (i + .5) / n; d = (1 - q) ** .55 * dome / 2; a = r.uniform(0, 360); x, y = w * d * math.cos(math.radians(a)) * r.uniform(.9, 1.02), h / 2 + h * d * math.sin(math.radians(a)) * r.uniform(.9, 1.02); L = ln * r.uniform(.7, 1.15); o = a + r.normal(0, 46); m = L * .55; x, y = np.clip(x, -w / 2 + m + .004, w / 2 - m - .004), np.clip(y, m + .004, h - m - .004); cc = cols[int(r.integers(len(cols)))]; dark = .62 + .42 * (1 - q) ** .5 if False else 1
        c.leaf((x - .5 * L * math.cos(math.radians(o)), y - .5 * L * math.sin(math.radians(o))), o, L, wd * r.uniform(.8, 1.1), prof, cc[0], cc[1], None, r.uniform(-42, 42), r.uniform(-42, 42), r.normal(0, .25), .28, (1.28, .0005), rough, .8, .46)
    return c.out()


def vine(name, seed):
    """trailing shoot, hangs from the TOP of the cell downwards"""
    c = Leafs(name, 2, seed); r = c.r; w, h = SIZE[name]; P = np.array([(.010 * math.sin(3.1 * t + seed) + .006 * math.sin(7 * t), h - .004 - t * h * .93) for t in np.linspace(0, 1, 20)]); c.stem(P, .0011, .0006, "#7a7f45"); q = .02
    while q < .985:
        for sd in (-1, 1):
            t = q; p = (np.interp(t, np.linspace(0, 1, 20), P[:, 0]), h - .004 - t * h * .93); ln = r.uniform(.018, .027) * (1 - .45 * t ** 2); y = r.random(); c.leaf(p, -90 + sd * r.uniform(35, 75), ln, ln * .40, prof_heart, "#43702c" if y < .6 else "#567f35", "#5f8c3a" if y < .7 else "#83a64f", None, r.uniform(-40, 40), r.uniform(-40, 40), r.normal(0, .2), .25, (1.35, .0005), .36, .85, .4)
        q += r.uniform(.035, .055)
    return c.out()


def strip(name, seed, kind):
    """opaque material strips: palm blade, cane, petiole (v along)"""
    x0, y0, x1, y1 = CELLS[name]; w, h = x1 - x0, y1 - y0; r = np.random.default_rng(seed); t = np.linspace(1, 0, h, dtype=np.float32)[:, None] * np.ones((1, w), np.float32); u = np.linspace(-1, 1, w, dtype=np.float32)[None] * np.ones((h, 1), np.float32); n1 = noise(max(w, h), 12, seed, 4)[:h, :w]; st = cv2.GaussianBlur(r.standard_normal((h, w)).astype(np.float32), (0, 0), sigmaX=1.1, sigmaY=60); st /= st.std(); N_ = np.zeros((h, w, 3), np.float32); N_[..., 2] = 1; one = np.ones((h, w), np.float32)
    if kind == "blade":
        c0, c1 = [("#4d7826", "#6d9735"), ("#588430", "#7fa240"), ("#456f22", "#618c2f")][seed % 3]; c = lin(srgb(c0)) * (1 - t[..., None]) + lin(srgb(c1)) * t[..., None]; rib = np.exp(-(u / .075) ** 2); f2 = np.exp(-((np.abs(u) - .42) / .05) ** 2); c = c * (1 + .045 * st + .06 * n1 + .30 * rib + .10 * f2 - .10 * (np.abs(u) > .93))[..., None]; tip = np.clip((t - .93) / .07, 0, 1)[..., None]; c = c * (1 - .55 * tip) + lin(srgb("#a8955a")) * .55 * tip; N_[..., 0] = -np.sign(u) * .22 + .05 * st; o, ro, tr = 1 - .18 * np.exp(-((np.abs(u) - .10) / .05) ** 2), .36 * one, .9 * one
    elif kind == "cane":
        y = t * 7 + .02 * n1; d = np.abs(y - np.round(y)); rg = np.exp(-(d / .035) ** 2); c = lin(srgb("#8a9a45")) * (1 - t[..., None] * .0) * (1 + .10 * n1 + .05 * st)[..., None]; k = np.clip((np.mod(y, 1) - .1) / .9, 0, 1)[..., None]; c = c * (1 - .35 * k) + lin(srgb("#5d7a2e")) * .35 * k; c = c * (1 - .6 * rg[..., None]) + lin(srgb("#b9a878")) * .6 * rg[..., None]; N_[..., 1] = np.sign(y - np.round(y)) * rg * .6; o, ro, tr = 1 - .25 * rg, .45 * one, 0 * one
    else: c = lin(srgb("#6f8f3d")) * (1 + .10 * n1 + .07 * st)[..., None]; c = c * (1 - .4 * (1 - t[..., None])) + lin(srgb("#9aa35c")) * .4 * (1 - t[..., None]); N_[..., 0] = .08 * st; o, ro, tr = one, .42 * one, .2 * one
    N_ /= np.linalg.norm(N_, axis=2, keepdims=True); return one, np.clip(c, 0, 1).astype(np.float32), N_, o.astype(np.float32), ro, tr


def bleed(c, a):
    """fill the transparent area with the colours of the nearest leaves (no dark fringes in the mips)"""
    m = (a > .35).astype(np.float32); w = m.copy(); acc = c * m[..., None]; out = acc.copy(); done = m > 0
    for s in (2, 5, 12, 30, 80): b, k = cv2.GaussianBlur(acc, (0, 0), s), cv2.GaussianBlur(w, (0, 0), s); f = (~done) & (k > 1e-3); out[f] = b[f] / k[f][:, None]; done |= f
    if (~done).any(): out[~done] = (acc.sum((0, 1)) / max(1, w.sum()))
    e = np.clip(a / .35, 0, 1)[..., None]; return out * (1 - e) + np.where(m[..., None] > 0, c, out) * e


def compose():
    A = np.zeros((N, N), np.float32); C = np.ones((N, N, 3), np.float32) * lin(srgb("#4f6b34")); Nn = np.zeros((N, N, 3), np.float32); Nn[..., 2] = 1; O, R, T = np.ones((N, N), np.float32), np.full((N, N), .5, np.float32), np.zeros((N, N), np.float32); G = [("#4f7f33", "#6a9845"), ("#5b8a39", "#7fa551"), ("#446f2c", "#5d8a3a")]; B = [("#46642a", "#5f7c37"), ("#53722f", "#738f41"), ("#3c5925", "#506f2f"), ("#6b8238", "#8a9c4a")]
    jobs = {**{f"olive{i}": (olive, 11 + i) for i in range(4)}, "frond0": (frond, 21), "frond1": (frond, 22), "monstera0": (monstera, 31, 6), "monstera1": (monstera, 32, 3), "box0": (cluster, 41, B, .024, .0078, 520), "box1": (cluster, 42, B, .024, .0078, 520), "cover0": (cluster, 51, G, .026, .0098, 620, .97), "cover1": (cluster, 52, G, .026, .0098, 620, .97), "vine0": (vine, 61), "vine1": (vine, 62), "blade0": (strip, 0, "blade"), "blade1": (strip, 1, "blade"), "blade2": (strip, 2, "blade"), "cane": (strip, 5, "cane"), "stem": (strip, 6, "stem")}
    for n, (f, *a) in jobs.items():
        x0, y0, x1, y1 = CELLS[n]; al, c, nr, o, ro, tr = f(n, *a); op = f is strip; c = c if op else bleed(c, al); q = np.s_[y0:y1, x0:x1]; A[q], C[q], O[q], R[q], T[q] = al, c, o, ro, tr; Nn[q] = nr; print(n, round(float((al > .5).mean()), 3), flush=True)
    Nn /= np.maximum(np.linalg.norm(Nn, axis=2, keepdims=True), 1e-6); C = np.clip(C * (.55 + .45 * O[..., None]), 0, 1); return A, C, Nn, O, R, T


def write_dds(path, levels):
    """levels = list of uint8 RGBA pictures"""
    h, w = levels[0].shape[:2]
    with open(path, "wb") as f:
        f.write(b"DDS " + struct.pack("<7I", 124, 0x2100F, h, w, w * 4, 0, len(levels)) + b"\0" * 44 + struct.pack("<8I", 32, 0x41, 0, 32, 0xFF, 0xFF00, 0xFF0000, 0xFF000000) + struct.pack("<5I", 0x401008, 0, 0, 0, 0)); [f.write(l.tobytes()) for l in levels]


def encode(A, C, Nn, O, R, T):
    from encode import BASISU, lin2srgb
    d = ROOT / "assets/plants"; d.mkdir(parents=True, exist_ok=True); tmp = S / "tex"; tmp.mkdir(parents=True, exist_ok=True); half = lambda x: cv2.resize(x, (x.shape[1] // 2, x.shape[0] // 2), interpolation=cv2.INTER_AREA); u8 = lambda x: np.round(np.clip(x, 0, 1) * 255).astype(np.uint8); cov = {n: float((A[c[1]:c[3], c[0]:c[2]] > .5).mean()) for n, c in CELLS.items()}
    def boost(a, lv):
        """keep the share of opaque texels of every cell constant through the mip chain, so crowns do not thin out with distance"""
        a = a.copy(); k = 2 ** lv
        for n, (x0, y0, x1, y1) in CELLS.items():
            q = np.s_[y0 // k:max(y1 // k, y0 // k + 1), x0 // k:max(x1 // k, x0 // k + 1)]; v = np.sort(a[q].ravel()); t = v[min(len(v) - 1, int((1 - cov[n]) * len(v)))] if cov[n] < .98 else 0
            if t > 1e-3: a[q] = np.clip(a[q] * min(4, .5 / t), 0, 1)
        return a
    alb = []; a, c = A, C; lv = 0
    while True:
        alb.append(np.dstack([u8(lin2srgb(c)), u8(boost(a, lv) if 0 < lv < 7 else a)])[::-1].copy())
        if a.shape[0] == 1: break
        a, c = half(a), half(c); lv += 1
        a, c = np.atleast_2d(a), c.reshape(a.shape + (3,)) if c.ndim == 2 else c
    nr, ar = [], []; n, q = half(Nn), half(np.dstack([O, R, T]))
    while True:
        m = n / np.maximum(np.linalg.norm(n, axis=2, keepdims=True), 1e-6); one = np.full(n.shape[:2], 255, np.uint8); nr.append(np.dstack([u8(m * .5 + .5), one])[::-1].copy()); ar.append(np.dstack([u8(q), one])[::-1].copy())
        if n.shape[0] == 1: break
        n, q = half(n).reshape(n.shape[0] // 2, n.shape[1] // 2, 3), half(q).reshape(q.shape[0] // 2, q.shape[1] // 2, 3)
    for k, l, o in (("albedo", alb, ("-etc1s", "-q", "255", "-comp_level", "2")), ("normal", nr, ("-no_alpha", "-uastc", "-linear", "-uastc_level", "2", "-uastc_rdo_l", "2.5", "-uastc_rdo_d", "4096", "-ktx2_zstandard_level", "20")), ("arh", ar, ("-no_alpha", "-etc1s", "-linear", "-q", "200", "-comp_level", "2"))):
        write_dds(tmp / f"{k}.dds", l); f = d / f"atlas_lobby_{k}.ktx2"; p = subprocess.run([str(BASISU), "-ktx2", "-max_threads", "2", *o, "-file", str(tmp / f"{k}.dds"), "-output_file", str(f)], capture_output=True, text=True)
        if p.returncode: sys.exit(p.stdout[-2000:] + p.stderr[-2000:])
        (tmp / f"{k}.dds").unlink(); print(f.name, f.stat().st_size // 1024, "kB")


if __name__ == "__main__":
    from encode import lin2srgb
    D = compose(); (S / "tex").mkdir(parents=True, exist_ok=True); A, C, Nn, *_ = D; bg = np.ones((N, N, 3), np.float32) * .86; v = lin2srgb(C); cv2.imwrite(str(S / "tex/atlas.png"), np.round((v * A[..., None] + bg * (1 - A[..., None]))[:, :, ::-1] * 255).astype(np.uint8)); cv2.imwrite(str(S / "tex/atlas_n.png"), np.round(((Nn * .5 + .5) * A[..., None])[:, :, ::-1] * 255).astype(np.uint8))
    if "--png" not in sys.argv: encode(*D)
