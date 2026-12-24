"""Pictures of trees for the far view (two triangles per tree) -> work/cards_rgb.npy (albedo linear, alpha), work/cards_nrm.npy (view-space normal, sky visibility).

Portraits of the detailed trees of pipeline/site/trees; species that do not exist there are grown here from leaf clusters and drawn leaf by leaf (painter's algorithm).
Columns = 8 species x 2 variants (128 px wide), rows = two more variants (256 px high), all seen from 6 to 8 deg above.
A card spans [-1, 1] crown radii horizontally (with 6 % margin) and the full height vertically.
"""
import math, sys
from pathlib import Path
import cv2, numpy as np
HERE = Path(__file__).resolve().parent; sys.path[:0] = [str(HERE)]
from far_osm import CACHE

W, H, SS, M = 128, 256, 3, 1.06
SP = {  # aspect = height / crown radius drawn; leaf colours (linear), trunk share, leaf size (radii)
    "broad": dict(asp=2.0, col=[(.040, .066, .018), (.060, .092, .026), (.030, .050, .014)], trunk=.22, leaf=.075, n=5200),
    "ficus": dict(asp=1.9, col=[(.030, .058, .014), (.046, .080, .020), (.022, .042, .012)], trunk=.18, leaf=.06, n=6500),
    "olive": dict(asp=1.8, col=[(.075, .090, .058), (.105, .120, .082), (.050, .062, .038)], trunk=.22, leaf=.05, n=5200),
    "pine": dict(asp=2.6, col=[(.036, .058, .022), (.052, .080, .030), (.026, .040, .017)], trunk=.38, leaf=.055, n=6000),
    "cypress": dict(asp=5.2, col=[(.022, .038, .014), (.034, .054, .020), (.016, .028, .011)], trunk=.05, leaf=.09, n=5200),
    "eucalyptus": dict(asp=2.9, col=[(.062, .078, .040), (.088, .106, .058), (.044, .056, .028)], trunk=.36, leaf=.055, n=5200),
    "palm": dict(asp=4.4, col=[(.052, .074, .024), (.078, .100, .036), (.110, .092, .052)], trunk=.78, leaf=.0, n=0),
    "shrub": dict(asp=1.25, col=[(.052, .072, .026), (.080, .098, .040), (.105, .098, .052)], trunk=.03, leaf=.08, n=3000),
}


def grow(name, rng):
    """leaves: position (x right, y away, z up, in crown radii; z 0..asp), normal, colour index, openness"""
    d = SP[name]; A = d["asp"]; t0 = d["trunk"] * A; C = []
    if name == "cypress": z = np.linspace(.03, .985, 34); C = [(rng.normal(0, .05), rng.normal(0, .05), q * A, max(.10, (1 - q ** 2.6) * (.55 + .45 * min(1, q * 6))) * .82) for q in z]
    elif name == "pine": C = [(rng.uniform(-1, 1) * .62 * k, rng.uniform(-1, 1) * .62 * k, t0 + (A - t0) * q, .42 * (1.1 - .4 * q)) for q, k in ((q, math.sqrt(max(0, 1 - ((q - .45) / .62) ** 2))) for q in rng.uniform(.05, .95, 20))]
    elif name == "eucalyptus": C = [(rng.uniform(-1, 1) * .66, rng.uniform(-1, 1) * .66, t0 + (A - t0) * rng.uniform(.0, .93), rng.uniform(.26, .42)) for _ in range(17)]
    elif name == "olive": C = [(rng.uniform(-1, 1) * .62, rng.uniform(-1, 1) * .62, t0 + (A - t0) * rng.uniform(.15, .82), rng.uniform(.30, .44)) for _ in range(14)]
    elif name == "shrub": C = [(rng.uniform(-1, 1) * .66, rng.uniform(-1, 1) * .66, A * rng.uniform(.2, .62), rng.uniform(.26, .42)) for _ in range(12)]
    else: C = [(math.cos(a) * r, math.sin(a) * r, t0 + (A - t0) * q, s) for a, r, q, s in zip(rng.uniform(0, 6.283, 26), .64 * np.sqrt(rng.uniform(0, 1, 26)), .14 + .68 * rng.beta(1.6, 1.4, 26), rng.uniform(.30, .44, 26))]
    C = np.array(C); C[:, 2] = np.minimum(C[:, 2], A - C[:, 3] * .92); n = d["n"]; k = rng.choice(len(C), n, p=C[:, 3] ** 2 / (C[:, 3] ** 2).sum()); u = rng.normal(size=(n, 3)); u /= np.linalg.norm(u, axis=1)[:, None]; r = C[k, 3] * rng.uniform(.62, 1.06, n); P = C[k, :3] + u * r[:, None]; P[:, 2] = np.maximum(P[:, 2], .02)
    c0 = np.array([0, 0, t0 + (A - t0) * .45]); g = (P - c0) / np.array([1, 1, (A - t0) * .55]); gl = np.linalg.norm(g, axis=1); N = u * .55 + g / np.maximum(gl, .2)[:, None] * .75 + rng.normal(size=(n, 3)) * .28 + (0, 0, .12); N /= np.linalg.norm(N, axis=1)[:, None]
    dmin = np.min(np.linalg.norm(P[:, None] - C[None, :, :3], axis=2) / C[None, :, 3], axis=1); open_ = np.clip(.25 + .85 * np.clip(gl, 0, 1) ** 1.6 * np.clip(.45 + .75 * (P[:, 2] - t0) / (A - t0), .3, 1), .12, 1) * np.clip(dmin * 1.05, .35, 1); return P, N, rng.integers(0, 3, n), open_, t0, A


def card(name, var, el):
    rng = np.random.default_rng(100 * list(SP).index(name) + var); d = SP[name]; A = d["asp"]; w, h = W * SS, H * SS; al = np.zeros((h, w, 3), np.float32); nr = np.zeros((h, w, 3), np.float32); nr[..., 2] = 1; aa = np.zeros((h, w), np.uint8); op = np.ones((h, w), np.float32); ce, se = math.cos(el), math.sin(el)
    top = A * ce + se; sx = w / (2 * M); sy = h / (top + se) if el > .3 else h / (A * 1.01); base = se if el > .3 else 0.           # a steep view needs room for the near half of the crown
    def pr(P): P = np.atleast_2d(P); return np.c_[w / 2 + P[:, 0] * sx, h - (P[:, 2] * ce + P[:, 1] * se + base) * sy], P[:, 1] * ce - P[:, 2] * se
    vn = lambda n: np.c_[n[:, 0], n[:, 2] * ce + n[:, 1] * se, -n[:, 1] * ce + n[:, 2] * se]
    def poly(q, c, n, o): q = [np.int32(np.round(q * 8))]; cv2.fillPoly(al, q, [float(v) for v in c], cv2.LINE_8, 3); cv2.fillPoly(nr, q, [float(v) for v in n], cv2.LINE_8, 3); cv2.fillPoly(op, q, float(o), cv2.LINE_8, 3); cv2.fillPoly(aa, q, 255, cv2.LINE_8, 3)
    bark = np.array((.16, .125, .09)) if name != "eucalyptus" else np.array((.34, .30, .25))
    def limb(a, b, ra, rb):
        q, _ = pr(np.array([a, b])); v = q[1] - q[0]; L = np.hypot(*v) + 1e-6; m = np.array([-v[1], v[0]]) / L
        for i in range(5): x0, x1 = -1 + i * .4, -.6 + i * .4; poly(np.array([q[0] + m * ra * sx * x0, q[0] + m * ra * sx * x1, q[1] + m * rb * sx * x1, q[1] + m * rb * sx * x0]), bark * rng.uniform(.8, 1.15), ((x0 + x1) / 2 * (1 if m[0] > 0 else -1), 0, math.sqrt(max(0, 1 - ((x0 + x1) / 2) ** 2))), .55)
    if name == "palm":
        t0 = A * .80; lean = rng.normal(0, .05, 2); topc = np.array([lean[0], lean[1], t0]); limb((0, 0, 0), topc, .075, .06); F = []
        for i in range(46):
            a = rng.uniform(0, 6.283); up = rng.uniform(-.9, 1.25); n = 13; t = np.linspace(0, 1, n); L = rng.uniform(.82, 1.0); drop_ = .95 - .35 * up; r = L * (t * math.cos(up * .75) + 0 * t); z = L * (t * math.sin(up * .9) - drop_ * t ** 2.1 * .75); c = np.c_[topc[0] + r * math.cos(a), topc[1] + r * math.sin(a), topc[2] + z]
            for j in range(1, n - 1): F.append((c[j], c[j + 1] - c[j - 1], up, t[j], a))
        q = np.array([f[0] for f in F]); uv, dep = pr(q)
        for i in np.argsort(-dep):
            c, v, up, t, a = F[i]; v = v / np.linalg.norm(v); s = np.cross(v, (0, 0, 1)); s /= np.linalg.norm(s) + 1e-6; wd = .26 * math.sin(min(1, t * 1.25 + .1) * 2.6) + .03; col = np.array(d["col"][2 if up < -.45 else rng.integers(0, 2)]) * rng.uniform(.8, 1.25); no = vn(np.array([[math.cos(a) * .35, math.sin(a) * .35, 1.]]))[0]; no /= np.linalg.norm(no)
            for sd in (-1, 1):
                for k in range(3): p0 = c + v * (.028 * k - .03); p1 = p0 + s * sd * wd + v * wd * .55 - np.array([0, 0, wd * .55]); g, _ = pr(np.array([p0 - v * .008, p1, p0 + v * .014])); poly(g, col * rng.uniform(.8, 1.2), no, np.clip(.45 + .5 * t + .2 * up, .2, 1))
    else:
        P, N, ci, o, t0, A = grow(name, rng); limb((0, 0, 0), (rng.normal(0, .04), 0, t0 + (A - t0) * .35), .07 if name != "shrub" else .03, .045 if name != "shrub" else .02)
        if name in ("eucalyptus", "pine", "olive", "broad"):
            for _ in range(7): j = rng.integers(len(P)); limb((0, 0, t0 * rng.uniform(.75, 1.15)), P[j] * (.8, .8, .92), .03, .012)
        uv, dep = pr(P); NV = vn(N); sz = d["leaf"] * rng.uniform(.6, 1.25, len(P)); tone = rng.uniform(.72, 1.28, len(P))
        for i in np.argsort(-dep):
            a = rng.uniform(0, 6.283); k = rng.integers(3, 6); t = np.sort(rng.uniform(0, 6.283, k)) + a; q = uv[i] + np.c_[np.cos(t) * sz[i] * sx, np.sin(t) * sz[i] * sx * .8]; n_ = NV[i]; n_ = np.array([n_[0], n_[1], max(.05, n_[2])]); poly(q, np.array(d["col"][ci[i]]) * tone[i], n_ / np.linalg.norm(n_), o[i])
    # colour runs into the empty pixels so that filtering and mips stay green at the edges
    m = (aa > 0).astype(np.float32); f = lambda q: cv2.resize(q, (W, H), interpolation=cv2.INTER_AREA); ms = f(m); out = []
    for q in (al, nr, op[..., None]):
        k = f(q * m[..., None]).reshape(H, W, -1); g, gm = k, ms.copy()
        full = np.where(ms[..., None] > .02, k / np.maximum(ms, .02)[..., None], 0); have = (ms > .02).astype(np.float32); s = 1.5
        while have.min() < .5 and s < 200: b = cv2.GaussianBlur(full * have[..., None], (0, 0), s).reshape(H, W, -1); bw = cv2.GaussianBlur(have, (0, 0), s); e = (have < .5) & (bw > 1e-3); full[e] = (b / np.maximum(bw, 1e-6)[..., None])[e]; have[e] = 1; s *= 1.8
        out.append(full)
    n = out[1]; n /= np.maximum(np.linalg.norm(n, axis=2, keepdims=True), .05); return np.concatenate([out[0], ms[..., None]], 2), np.concatenate([n, out[2]], 2)


# ---------------------------------------------------------------- pictures of the detailed trees of the trees team (pipeline/site/trees), as soon as a species exists there
TEAM = {  # species: [(tree, bearing, crown only, tint of the leaves)] x 4: upper left, upper right, lower left, lower right. Cypress and palm: left the slim form, right the wide one (far_build.py picks by the shape of the tree)
    "broad": [("carob_a", 30, 0, (1, 1, 1)), ("ficus_b", 150, 0, (1.24, 1.08, .95)), ("jacaranda_a", 230, 0, (1, 1, 1)), ("carob_b", 310, 0, (1.06, 1.02, .95))],
    "ficus": [("ficus_a", 0, 0, (.92, .95, .95)), ("ficus_b", 90, 0, (.92, .95, .95)), ("ficus_b", 200, 0, (.96, .97, .92)), ("ficus_a", 270, 0, (.92, .95, .95))],
    "olive": [("olive_a", 10, 0, (1, 1, 1)), ("olive_b", 100, 0, (1, 1, 1)), ("olive_b", 200, 0, (1, 1, 1)), ("olive_a", 290, 0, (1, 1, 1))], "pine": [("pine_aleppo_a", a, 0, (1, 1, 1)) for a in (20, 110, 200, 300)],
    "cypress": [("cypress_a", 0, 0, (1, 1, 1)), ("broad_cypress_a", 0, 0, (1, 1, 1)), ("cypress_b", 90, 0, (1, 1, 1)), ("broad_cypress_b", 90, 0, (1, 1, 1))], "eucalyptus": [("eucalyptus_b", 0, 0, (1, 1, 1)), ("eucalyptus_a", 80, 0, (1, 1, 1)), ("eucalyptus_a", 200, 0, (1, 1, 1)), ("eucalyptus_b", 260, 0, (1, 1, 1))],
    "palm": [("washingtonia_a", 0, 0, (.74, .64, .80)), ("date_palm_a", 90, 0, (.9, .9, .95)), ("washingtonia_b", 180, 0, (.74, .64, .80)), ("date_palm_b", 270, 0, (.9, .9, .95))],
    "shrub": [("olive_a", 60, 1, (.95, .92, .80)), ("carob_a", 60, 1, (1.1, 1.05, .95)), ("olive_b", 240, 1, (1.05, .98, .72)), ("ficus_a", 200, 1, (1.05, .98, .9))]}

def team(tree, bearing, crown, tint, el=math.radians(8)):
    sys.path.insert(0, str(HERE / "trees")); import far as T
    if not (T.GLB / f"{tree}.npz").exists(): return None
    try: S = T.scene(tree)
    except (KeyError, FileNotFoundError, ValueError) as e: print(tree, "not ready:", repr(e)[:90]); return None
    A, F, leaf, _ = S; a = math.radians(bearing); X = np.array([math.cos(a), math.sin(a), 0]); Zh = np.array([X[1], -X[0], 0]); up = np.array([0, 0, 1.]); Z = Zh * math.cos(el) + up * math.sin(el); Y = up * math.cos(el) - Zh * math.sin(el)
    q = A[np.unique(F[leaf]), :3]; x, y = q @ X, q @ Y; x0, x1 = np.percentile(x, [.6, 99.4]); xc, R = (x0 + x1) / 2, (x1 - x0) / 2 * M; y0 = 0. if not crown else float(np.percentile(y, 6)); y1 = float(y.max()); win = (xc - R, y0, xc + R, y1); ppm = max(512 / (y1 - y0), 256 / (2 * R)); c = T.portrait(S, X, Y, Z, win, ppm, 2)
    m = c["a"][..., None]; f = lambda k: cv2.resize((k * m).astype(np.float32), (W, H), interpolation=cv2.INTER_AREA).reshape(H, W, -1); ms = cv2.resize(c["a"].astype(np.float32), (W, H), interpolation=cv2.INTER_AREA); out = []
    rgb = c["rgb"] * np.where((c["rgb"][..., 1:2] > c["rgb"][..., 0:1] * 1.04), np.array(tint), 1.)
    for k in (rgb, c["n"], c["ao"][..., None]):                # colour runs into the empty pixels so that filtering and mips stay green at the edges
        v = f(k); full = np.where(ms[..., None] > .02, v / np.maximum(ms, .02)[..., None], 0); have = (ms > .02).astype(np.float32); s = 1.5
        while have.min() < .5 and s < 200: b = cv2.GaussianBlur(full * have[..., None], (0, 0), s).reshape(H, W, -1); bw = cv2.GaussianBlur(have, (0, 0), s); e = (have < .5) & (bw > 1e-3); full[e] = (b / np.maximum(bw, 1e-6)[..., None])[e]; have[e] = 1; s *= 1.8
        out.append(full)
    n = out[1]; n /= np.maximum(np.linalg.norm(n, axis=2, keepdims=True), .05); cov = np.clip(ms * 1.25, 0, 1); return np.concatenate([out[0], cov[..., None]], 2), np.concatenate([n, np.clip(out[2], .1, 1)], 2)


# mean colour of a sunlit crown with its own small shadows in it (linear), read off the drone panoramas; the leaves of the detailed trees are lighter because there the shadows are computed
CROWN = dict(broad=(.062, .094, .031), ficus=(.048, .081, .025), olive=(.104, .121, .078), pine=(.054, .076, .032), cypress=(.042, .063, .028), eucalyptus=(.088, .104, .056), palm=(.098, .112, .052), shrub=(.074, .088, .038))


def balance(A):
    """leaves of every picture to the mean colour of the species (three quarters of the difference between the pictures stay), bark to a darker brown grey"""
    for i, s in enumerate(SP):
        c = A[:, i * 2 * W:(i * 2 + 2) * W]; leaf = c[..., 1] > c[..., 0] * 1.04; m = (c[..., 3] > .5) & leaf; b = (c[..., 3] > .5) & ~leaf; c[leaf, :3] *= np.array(CROWN[s]) / c[m][:, :3].mean(0)
        if b.any(): c[~leaf, :3] *= np.array((.135, .115, .088) if s not in ("eucalyptus", "palm") else (.185, .165, .130)) / c[b][:, :3].mean(0)
    return A


def slim(A, N, k=.58):
    """the detailed palms stand on trunks of almost a metre: slimmer below the crown"""
    x = np.arange(W, dtype=np.float32)
    for v in range(4):
        sl = np.s_[(v // 2) * H:(v // 2 + 1) * H, (12 + v % 2) * W:(13 + v % 2) * W]; a, n = A[sl], N[sl]; w = (a[..., 3] > .5).sum(1)
        for r in range(H // 4, H):
            if not 0 < w[r] < .42 * W: continue
            c = float((a[r, :, 3] * x).sum() / a[r, :, 3].sum()); q = np.clip(c + (x - c) / k, 0, W - 1); i = np.minimum(q.astype(int), W - 2); f = (q - i)[:, None]; a[r], n[r] = a[r][i] * (1 - f) + a[r][i + 1] * f, n[r][i] * (1 - f) + n[r][i + 1] * f


if __name__ == "__main__":                                    # four pictures per species: two columns, two rows
    A = np.zeros((2 * H, 16 * W, 4), np.float32); N = np.zeros_like(A)
    for i, s in enumerate(SP):
        for k in range(4): q = team(*TEAM[s][k]); a, n = q if q is not None else card(s, k, math.radians(6)); sl = np.s_[(k // 2) * H:(k // 2 + 1) * H, (2 * i + k % 2) * W:(2 * i + k % 2 + 1) * W]; A[sl], N[sl] = a, n; print(s, k, "team" if q is not None else "own", a[a[..., 3] > .5][:, :3].mean(0).round(3), flush=True)
    balance(A); slim(A, N); np.save(CACHE / "work/cards_rgb.npy", A); np.save(CACHE / "work/cards_nrm.npy", N)
    L = np.array([.45, .65, .6]); L /= np.linalg.norm(L); sh = np.clip((N[..., :3] * L).sum(-1), 0, 1) * 2.6 + N[..., 3] * .9; c = A[..., :3] * sh[..., None]; bg = np.array([.5, .55, .62]); c = c * 2.2 * A[..., 3:] + bg * (1 - A[..., 3:]); cv2.imwrite(str(CACHE / "work/cards.jpg"), (np.clip(c, 0, 1) ** (1 / 2.2) * 255).astype(np.uint8)[..., ::-1], [1, 93]); print("cards", A.shape)
