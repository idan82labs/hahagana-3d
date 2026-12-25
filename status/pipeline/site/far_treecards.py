"""Pictures of trees for the far view (two triangles per tree) -> work/cards_rgb.npy (albedo linear, alpha), work/cards_nrm.npy (view-space normal, sky visibility).

Portraits of the detailed trees of pipeline/site/trees; species that do not exist there are grown here from leaf clusters and drawn leaf by leaf (painter's algorithm).
Columns = 8 species x 2 variants (128 px wide), rows = two more variants (256 px high), all seen from 6 to 8 deg above.
A card spans [-1, 1] crown radii horizontally (with 6 % margin) and the full height vertically; the crown ends 2 texels before the sides and 3 before the top. Alpha = share of the texel that is leaf (stored() turns it into the alpha of the file).
"""
import functools, math, os, sys
from multiprocessing import Pool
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
TEAM = {  # species: share of the crown that is leaf, share of the twigs left out, trunk shown below the crown (in crown heights, None = all of it), usual width / height, [(tree, bearing, tint of the leaves)] x 4: upper left, upper right, lower left, lower right. Cypress and palm: left the slim form, right the wide one (far_build.py picks by the shape of the tree)
    "broad": (.83, .34, .13, .91, [("carob_a", 30, (1, 1, 1)), ("ficus_b", 150, (1.24, 1.08, .95)), ("jacaranda_a", 230, (1, 1, 1)), ("carob_b", 310, (1.06, 1.02, .95))]),
    "ficus": (.84, .30, .13, .85, [("ficus_a", 0, (.92, .95, .95)), ("ficus_b", 90, (.92, .95, .95)), ("ficus_b", 200, (.96, .97, .92)), ("ficus_a", 270, (.92, .95, .95))]),
    "olive": (.83, .34, .13, .93, [("olive_a", 10, (1, 1, 1)), ("olive_b", 100, (1, 1, 1)), ("olive_b", 200, (1, 1, 1)), ("olive_a", 290, (1, 1, 1))]), "pine": (.80, .05, .40, .71, [("pine_aleppo_a", a, (1, 1, 1)) for a in (320, 220, 260, 0)]),
    "cypress": (.84, .25, None, .23, [("cypress_a", 0, (1, 1, 1)), ("broad_cypress_a", 0, (1, 1, 1)), ("cypress_b", 90, (1, 1, 1)), ("broad_cypress_b", 90, (1, 1, 1))]), "eucalyptus": (.78, .18, None, .64, [("eucalyptus_b", 0, (1, 1, 1)), ("eucalyptus_a", 80, (1, 1, 1)), ("eucalyptus_a", 200, (1, 1, 1)), ("eucalyptus_b", 260, (1, 1, 1))]),
    "palm": (.86, 0., None, .40, [("washingtonia_a", 0, (.74, .64, .80)), ("date_palm_a", 90, (.9, .9, .95)), ("washingtonia_b", 180, (.74, .64, .80)), ("date_palm_b", 270, (.9, .9, .95))]),
    "shrub": (.84, .32, 0., 1.37, [("olive_a", 60, (.95, .92, .80)), ("carob_a", 60, (1.1, 1.05, .95)), ("olive_b", 240, (1.05, .98, .72)), ("ficus_a", 200, (1.05, .98, .9))])}
REACH, TOP = .955, 3.5                                        # outermost leaf in half widths of the cell, free rows above the tree


def outline(m, r=9):
    """closed shape around the opaque texels"""
    p = cv2.copyMakeBorder(np.uint8(m), r + 2, r + 2, r + 2, r + 2, cv2.BORDER_CONSTANT); c = cv2.morphologyEx(p, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r + 1, 2 * r + 1))); _, l = cv2.connectedComponents(1 - c, connectivity=4); return (l != l[0, 0])[r + 2:-r - 2, r + 2:-r - 2]


def cover(m):
    """share of leaf inside the outline of the crown (rows of the bare trunk do not count)"""
    o = outline(m); w = o.sum(1); q = o & (w > .38 * np.percentile(w[w > 0], 90))[:, None]; return float(m[q].mean())


def loose(m):
    """mask of the parts that hang in the air, away from the tree"""
    _, l, st, _ = cv2.connectedComponentsWithStats(cv2.dilate(np.uint8(m), np.ones((3, 3), np.uint8)), connectivity=8); a = st[1:, 4]; return np.isin(l, 1 + np.nonzero(a < .10 * a.sum())[0])


def lattice(p, cell, rng):
    """smooth noise 0..1 at points in space"""
    q = p / cell; q = q - q.min(0); i = np.floor(q).astype(int); f = q - i; f = f * f * (3 - 2 * f); G = rng.random(tuple(i.max(0) + 2)); o = 0
    for k in range(8): a = [(k >> j) & 1 for j in range(3)]; o = o + np.prod([f[:, j] if a[j] else 1 - f[:, j] for j in range(3)], 0) * G[i[:, 0] + a[0], i[:, 1] + a[1], i[:, 2] + a[2]]
    return o


def blur(q, s, w=None, a=1.):
    """a = height / width of the kernel in texels"""
    g = lambda k: cv2.GaussianBlur(k.astype(np.float32), (0, 0), s / a ** .5, sigmaY=s * a ** .5); return g(q) if w is None else g(q * w) / np.maximum(g(w), 1e-3)


@functools.lru_cache(4)
def model(tree):
    """detailed tree: vertices, triangles, leaf flag, bark colour, twig of every triangle (the number after the last = bark), twig of the leaf triangles, branch of the bark triangles and its thickness"""
    sys.path.insert(0, str(HERE / "trees")); import far as T
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import connected_components
    if not (T.GLB / f"{tree}.npz").exists(): return None
    A, F, leaf, bark, _ = T.scene(tree); f = F[leaf]; g = coo_matrix((np.ones(len(f) * 2), (np.r_[f[:, 0], f[:, 1]], np.r_[f[:, 1], f[:, 2]])), shape=(len(A),) * 2); _, lab = connected_components(g, directed=False); _, pl = np.unique(lab[f[:, 0]], return_inverse=True); piece = np.full(len(F), pl.max() + 1); piece[leaf] = pl
    b = F[~leaf]; V, w = np.unique(np.round(A[:, :3], 4), axis=0, return_inverse=True); b = w.ravel()[b]; g = coo_matrix((np.ones(len(b) * 2), (np.r_[b[:, 0], b[:, 1]], np.r_[b[:, 1], b[:, 2]])), shape=(len(V),) * 2); _, lab = connected_components(g, directed=False); _, tube = np.unique(lab[b[:, 0]], return_inverse=True); e = V[b]; area = np.bincount(tube, np.linalg.norm(np.cross(e[:, 1] - e[:, 0], e[:, 2] - e[:, 0]), axis=1) / 2)
    lo, hi = np.full((len(area), 3), 9e9), np.full((len(area), 3), -9e9); [(np.minimum.at(lo, tube, e[:, i]), np.maximum.at(hi, tube, e[:, i])) for i in range(3)]; thick = area / np.maximum(np.linalg.norm(hi - lo, axis=1), .05) / (2 * math.pi); return A, F, leaf, bark, piece, pl, tube, thick


def team(tree, bearing, tint, want, out, foot, wide_, seed, el=math.radians(8), k=6):
    """portrait that fits its cell. Seen from one side the detailed crown is a closed wall: some twigs are left out in clumps, the outside first, and light passes where little leaf lies behind each other (Beer-Lambert with patchy noise, so the gaps
    grow towards the outline) until `want` of the crown is leaf; around the gaps, below the hull and in the hollows between the twigs colour and sky visibility get darker; the normals carry the form of the clumps"""
    S = model(tree)
    if S is None: return None
    import far as T
    from common import zraster, srgb2lin, unit
    from scipy.spatial import cKDTree
    ta = 2 * M * wide_; A, F, leaf, bark_col, piece, pl, tube, thick = S; a = math.radians(bearing); X = np.array([math.cos(a), math.sin(a), 0]); Zh = np.array([X[1], -X[0], 0]); up = np.array([0, 0, 1.]); Z = Zh * math.cos(el) + up * math.sin(el); Y = up * math.cos(el) - Zh * math.sin(el); P = A[:, :3]; x, y, z = P @ X, P @ Y, P @ Z; rng = np.random.default_rng(1000 + seed); f = F[leaf]
    cnt = np.bincount(pl); n = len(cnt); mean = lambda q: np.bincount(pl, q[f].mean(1), n) / cnt; C = np.stack([mean(P[:, j]) for j in range(3)], 1); cx, cy = C @ X, C @ Y
    palm = "palm" in tree or "washingtonia" in tree
    if palm: e = float(np.percentile(cx, [6, 94]).mean()); x = x - e * np.clip(y / np.median(cy), 0, 1) ** 1.6; cx = mean(x)    # a leaning palm is set upright: crown above the foot
    if "washingtonia" in tree: q = np.unique(F[~leaf][tube == np.argmax(thick)]); i = np.digitize(y[q], np.linspace(y[q].min(), y[q].max(), 25)); c = (np.bincount(i, x[q]) / np.maximum(np.bincount(i), 1))[i]; x = x.copy(); x[q] = c + (x[q] - c) * .6     # its trunk is almost a metre thick in the detailed model
    by = np.argsort(pl, kind="stable"); at = np.r_[0, np.cumsum(cnt)[:-1]]; x0, x1, y1_ = np.minimum.reduceat(x[f].min(1)[by], at), np.maximum.reduceat(x[f].max(1)[by], at), np.maximum.reduceat(y[f].max(1)[by], at)
    R = float(np.percentile(np.abs(cx), 96)); al = T.near()["a"]; b = np.nonzero(~leaf)[0]; bc = P[F[b]].mean(1); c = C - C.mean(0); size = np.percentile(np.linalg.norm(c[:, :2], axis=1), 95); rank = lambda q: np.argsort(np.argsort(q)) / len(q)
    # twigs that stay
    r = np.linalg.norm(c / np.maximum(np.percentile(np.abs(c), 95, axis=0), .3), axis=1); flat = np.stack([cx / R, cy / R, 0 * cx], 1); on = rank(.45 * rank(lattice(flat, .26, rng)) + .30 * rank(lattice(C, .30 * size, rng)) + .15 * rng.random(n) + .12 * np.clip(r, 0, 1.25) ** 3) < 1 - out
    # the trunk stands in the middle; each side is fitted to its own reach; the outermost twigs are pressed together a little, so that the body of the crown keeps its size
    lv = x[np.unique(f[on[pl]])]; side = [float(np.percentile(sg * lv[sg * lv > 0], 100 if palm else 98)) for sg in (-1, 1)]; side = [max(e, .72 * max(side)) for e in side]; fx = np.zeros(len(x))
    for sg, e in zip((-1, 1), side): m = max(float((sg * (x1 if sg > 0 else x0)[on]).max()), e * 1.05); fx += sg * np.interp(np.maximum(sg * x, 0), [0, e, m, 3 * m], [0, .92, REACH, REACH + .005]) * (1 - .11 * lattice(np.stack([y / R, 0 * y, 0 * y], 1), .42, rng))    # and the outline is nowhere straight
    y1 = float(y1_[on].max()); y0 = float(np.percentile(cy[on], 4)); y0 = 0. if foot is None else max(0., y0 - foot * (y1 - y0)); height = y1 - y0; fy = (y - y0) / height * (1 - TOP / H); keep = np.r_[on, True][piece]; dn, _ = cKDTree(C[on]).query(bc); keep[b] = palm | (dn < .11 * size) | (thick[tube] > .22 * thick.max()) & (bc @ Y < np.percentile(cy, 40)); tr = np.nonzero(keep)[0]    # bare ends go with their leaves
    Q = np.column_stack([(fx * .5 + .5) * W * k, (1 - fy) * H * k, z / R * 100]); I, B, D = zraster(W * k, H * k, Q, F[tr], A[:, 6:8], al, leaf[tr]); bt = tr[~leaf[tr]]; Ib, Bb, Db = zraster(W * k, H * k, Q, F[bt], A[:, 6:8], al, leaf[bt])
    # leaf behind each other in every pixel -> chance of a gap -> gaps of 2 to 6 texels until the cover is right; branches behind them stay
    big = lambda e: cv2.resize(e, (W * k, H * k), interpolation=cv2.INTER_LINEAR); sm = lambda e: cv2.resize(e, (W, H), interpolation=cv2.INTER_AREA); lt = F[tr[leaf[tr]]]; ar = np.linalg.norm(np.cross(P[lt[:, 1]] - P[lt[:, 0]], P[lt[:, 2]] - P[lt[:, 0]]), axis=1); L, _, _ = np.histogram2d(Q[lt, 1].mean(1) / k, Q[lt, 0].mean(1) / k, (H, W), ((0, H), (0, W)), weights=ar); L = blur(L, 3.); L = big((np.clip(L / np.percentile(L[L > .05 * L.max()], 85), 0, 1.3) ** .5).astype(np.float32))
    g = lambda s: (lambda q: q / q.std())(cv2.resize(blur(rng.normal(size=(H * 2, W * 2)), s * 2, a=ta), (W * k, H * k), interpolation=cv2.INTER_CUBIC)); q = g(1.7) + .55 * g(.75) + .35 * g(4.); u = np.float32(np.interp(q, np.quantile(q[::7, ::7], np.linspace(0, 1, 257)), np.linspace(0, 1, 257))); hit = I >= 0; lf_ = np.zeros_like(hit); lf_[hit] = leaf[tr[I[hit]]]; lo, hi = 0., 12.
    for _ in range(9):
        q = (lo + hi) / 2; gap = lf_ & (u < np.exp(-q * L)); m = sm(np.float32(hit & ~gap | gap & (Ib >= 0))) > .47; m &= ~loose(m); lo, hi = (q, hi) if cover(m) < want else (lo, q)
    p_ = np.exp(-(lo + hi) / 2 * L); gap = lf_ & (u < p_); near_ = np.float32(np.clip((u - p_) / (.10 + .45 * p_), 0, 1)); see = gap & (Ib >= 0); T_ = np.where(hit, np.r_[tr, -1][I], -1); T_[gap] = -1; T_[see] = bt[Ib[see]]; B = np.where(see[..., None], Bb, B); D = np.where(see, Db, D); hit = T_ >= 0; hit[:3 * k] = False; hit[:, :3 * k] = False; hit[:, -3 * k:] = False
    t = T_[hit]; g = F[t]; b = B[hit]; b = np.column_stack([1 - b.sum(1), b]); q = A[g[:, 0]] * b[:, :1] + A[g[:, 1]] * b[:, 1:2] + A[g[:, 2]] * b[:, 2:]; h_, w_ = al.shape; u, v = np.clip((q[:, 6] * w_).astype(int), 0, w_ - 1), np.clip(((1 - q[:, 7]) * h_).astype(int), 0, h_ - 1); lf = leaf[t]
    # depth in crown radii: below the hull of the crown, and against the surroundings on three scales
    zz = np.where(hit, D / 100, 0).astype(np.float32); hf = hit.astype(np.float32); s = np.where(hit, D / 100, -9.).reshape(H, k, W, k).max((1, 3)).astype(np.float32); hull = cv2.dilate(s, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (23, 23))); hs = np.float32(hull > -8); hull = blur(np.where(hs > 0, hull, 0), 6, hs)
    zs, hm = sm(zz), sm(hf); wide = lambda sg: big(blur(zs, sg, a=ta) / np.maximum(blur(hm, sg, a=ta), 1e-3)); hollow = sum(w * np.clip((e - zz) / d, -1, 1) for w, d, e in ((.30, .055, blur(zz, 1.3 * k, hf)), (.40, .11, wide(3.)), (.30, .20, wide(7.)))); op = (np.exp(-1.25 * np.clip(big(hull) - zz, 0, 3)) * np.clip(.70 - .72 * hollow, .08, 1.3) * np.where(lf_, .42 + .58 * near_, 1) * np.where(see, .6, 1))[hit]; op = np.clip(op / np.percentile(op[lf], 86), .06, 1.15)
    form = blur(zz, 2.2 * k, hf); gy, gx = np.gradient(form); gx, gy = gx / (2 * M / (W * k)), -gy / (height / R / (H * k)); nd = np.stack([-gx[hit], -gy[hit], np.ones(len(t))], 1); nd /= np.linalg.norm(nd, axis=1)[:, None]; nw = unit(q[:, 3:6]); nm = np.stack([nw @ X, nw @ Y, np.abs(nw @ Z)], 1); turn = np.r_[rng.normal(size=(n, 3)) * (.42, .42, .2), np.zeros((1, 3))][piece[t]]
    nn = np.where(lf[:, None], .50 * nm + .75 * nd + turn, nm); nn[:, 2] = np.maximum(nn[:, 2], .12); nn = unit(nn); own = np.r_[np.exp(rng.normal(0, .24, n)), 1.][piece[t]]; warm = np.r_[rng.normal(0, .07, n), 0.][piece[t]]
    rgb = np.where(lf[:, None], srgb2lin(T.near()["rgb"][v, u] / 255.) * np.array(tint) * own[:, None] * np.stack([1 + warm, 0 * warm + 1, 1 - warm], 1), bark_col[t]) * q[:, 8:11] * (.28 + .72 * np.clip(op, 0, 1.1))[:, None]
    def down(e): g = np.zeros((H * k, W * k, e.shape[1]), np.float32); g[hit] = e; return cv2.resize(g, (W, H), interpolation=cv2.INTER_AREA).reshape(H, W, -1)
    ms = down(np.ones((len(t), 1)))[..., 0]; av = np.clip((ms - .20) / .5, 0, 1); av[loose(av > .3)] = 0; out = []
    for e in (rgb, nn, np.clip(op, .08, 1)[:, None], np.float32(lf)[:, None]):         # colour runs into the empty pixels so that filtering stays green at the edges
        have = np.float32(ms > .06); full = np.where(have[..., None] > 0, down(e) / np.maximum(ms, 1e-6)[..., None], 0).astype(np.float32); s = 1.2
        while have.min() < .5 and s < 200: bw = blur(have, s); c_ = cv2.GaussianBlur(full * have[..., None], (0, 0), s).reshape(H, W, -1); e_ = (have < .5) & (bw > 1e-3); full[e_] = (c_ / np.maximum(bw, 1e-6)[..., None])[e_]; have[e_] = 1; s *= 1.8
        out.append(full)
    nn = out[1]; nn /= np.maximum(np.linalg.norm(nn, axis=2, keepdims=True), .05); return np.concatenate([out[0], av[..., None]], 2), np.concatenate([nn, np.clip(out[2], .08, 1)], 2), out[3][..., 0] > .5


def levels(A, N):
    """mip levels, every cell on its own. Alpha here is the share of the texel that shows leaf; averaged as it is, a tree covers the same area on every level. Colour and normals are weighted with it"""
    out = []
    while True:
        out.append((A.copy(), N.copy())); h, w = A.shape[:2]
        if h == 1 and w == 1: return out
        q = lambda v: v.reshape(max(h // 2, 1), 2 if h > 1 else 1, max(w // 2, 1), 2 if w > 1 else 1, -1).mean((1, 3)); a = A[..., 3:]; g = a + 2e-3; A = np.concatenate([q(A[..., :3] * g) / q(g), q(a)], -1); n = q(N[..., :3] * g) / q(g); N = np.concatenate([n / np.maximum(np.linalg.norm(n, axis=-1, keepdims=True), .05), q(N[..., 3:] * g) / q(g)], -1)


def stored(p):
    """alpha in the file: the shader shows a texel where alpha > .22 + .5 * noise, that is with the probability p; a little below .22 where there is nothing"""
    return np.where(p > .004, .22 + .5 * p, .18)


# mean colour of a sunlit crown with its own small shadows in it (linear), read off the drone panoramas; the leaves of the detailed trees are lighter because there the shadows are computed
CROWN = dict(broad=(.062, .094, .031), ficus=(.048, .081, .025), olive=(.104, .121, .078), pine=(.054, .076, .032), cypress=(.042, .063, .028), eucalyptus=(.088, .104, .056), palm=(.098, .112, .052), shrub=(.074, .088, .038))


def balance(A, leaves, names=SP):
    """leaves of every picture to the mean colour of the species (three quarters of the difference between the pictures stay), bark to a darker brown grey"""
    for i, s in enumerate(SP):
        if s not in names: continue
        sl = np.s_[:, i * 2 * W:(i * 2 + 2) * W]; c = A[sl]; leaf = leaves[sl]; m = (c[..., 3] > .5) & leaf; b = (c[..., 3] > .5) & ~leaf; c[leaf, :3] *= np.array(CROWN[s]) / c[m][:, :3].mean(0)
        if b.any(): c[~leaf, :3] *= np.array((.135, .115, .088) if s not in ("eucalyptus", "palm") else (.185, .165, .130)) / c[b][:, :3].mean(0)
    return A


def one(j):
    s = list(SP)[j // 4]; k = j % 4; *a, q = TEAM[s]; r = team(*q[k], *a, j)
    if r is None: a, n = card(s, k, math.radians(6)); r = a, n, a[..., 1] > a[..., 0] * 1.04
    a = r[0][..., 3]; a[:2] = a[:, :2] = a[:, -2:] = 0; print(f"{s:10s} {k} {q[k][0]:16s} cover {cover(a > .5):.2f}, rows with leaf in the outer two columns {int((a[:, [0, 1, -2, -1]] > .02).any(1).sum())}, texels in the top two rows {int((a[:2] > .02).sum())}", flush=True); return r


if __name__ == "__main__":                                    # four pictures per species: two columns, two rows. Arguments: only these species, the others stay as they are
    names = sys.argv[1:] or list(SP); f, g = CACHE / "work/cards_rgb.npy", CACHE / "work/cards_nrm.npy"; cv2.setNumThreads(1); A, N = (np.load(f), np.load(g)) if sys.argv[1:] else (np.zeros((2 * H, 16 * W, 4), np.float32), np.zeros((2 * H, 16 * W, 4), np.float32)); G = np.zeros(A.shape[:2], bool); todo = [j for j in range(32) if list(SP)[j // 4] in names]
    with Pool(int(os.environ.get("JOBS", 2))) as pool:
        for j, r in zip(todo, pool.imap(one, todo, chunksize=1)): k = j % 4; sl = np.s_[(k // 2) * H:(k // 2 + 1) * H, (2 * (j // 4) + k % 2) * W:(2 * (j // 4) + k % 2 + 1) * W]; A[sl], N[sl], G[sl] = r
    balance(A, G, names); np.save(f, A); np.save(g, N)
    L = np.array([.45, .65, .6]); L /= np.linalg.norm(L); sh = np.clip((N[..., :3] * L).sum(-1), 0, 1) * 2.6 + N[..., 3] * .9; c = A[..., :3] * sh[..., None]; bg = np.array([.5, .55, .62]); c = c * 2.2 * A[..., 3:] + bg * (1 - A[..., 3:]); cv2.imwrite(str(CACHE / "work/cards.jpg"), (np.clip(c, 0, 1) ** (1 / 2.2) * 255).astype(np.uint8)[..., ::-1], [1, 93]); print("cards", A.shape)
