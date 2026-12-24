"""Small shared parts of the work/decor furniture: books, binders, boxes, cables, locks, feet, pots, keyboards ..."""
from furniture_work_kit import *

# muted cover colours that sit well next to oak, white and graphite
CLOTH = ["#e9e3d6", "#cdbfa8", "#b0654a", "#22354a", "#8a9a84", "#3a3d40", "#c39a48", "#7d94a6", "#6b3138", "#efe8d9", "#54665a", "#a98f73", "#d8d3c8", "#2d4a52"]
GOLD, PAGE = "#c5a466", "#f1ead9"


def pages(tint, t, shade, boards=.0052):
    """far version of a page block between two cover boards: colour share of the boards + shadow of the recessed paper"""
    return "paper", tuple(shade * x for x in mix(PAGE, tint, min(.6, boards / t)))


_o = lambda cx, cy, rx, ry, a0, a1, n=9: [(cx + rx * cos(rad(t)), cy + ry * sin(rad(t))) for t in np.linspace(a0, a1, n)]
DIGITS = {"0": _o(.3, .5, .25, .46, 90, 450, 17), "1": [(.10, .76), (.34, .96), (.34, .04)], "2": _o(.3, .70, .24, .26, 165, -35, 9) + [(.06, .04), (.56, .04)], "3": _o(.29, .73, .22, .23, 150, -75, 8) + _o(.29, .27, .25, .24, 80, -155, 10),
          "4": [(.44, .04), (.44, .96), (.05, .28), (.60, .28)], "5": [(.52, .96), (.14, .96), (.10, .55)] + _o(.29, .32, .25, .28, 118, -150, 10), "6": [(.46, .94), (.22, .70)] + _o(.3, .30, .24, .26, 150, 510, 14), "7": [(.05, .96), (.55, .96), (.22, .04)],
          "8": _o(.3, .73, .20, .22, 270, -90, 13) + _o(.3, .27, .24, .24, 90, -270, 13), "9": [(.14, .06), (.38, .30)] + _o(.3, .70, .24, .26, -30, 330, 14)}


def numerals(a, text, h, m, tint=None, c=(0, 0), z=0.0, sw=.13):
    """text of digits, h metres high, centred at c, as flat ribbons in the local xy plane (normal +z)"""
    adv = .74 * h; x0 = c[0] - (adv * len(text) - .14 * h) / 2; y0 = c[1] - h / 2
    for ch in text:
        P = np.array(DIGITS[ch]) * h; e = unit(np.diff(P, axis=0)); n = np.stack([-e[:, 1], e[:, 0]], 1); N = np.zeros_like(P); N[0], N[-1] = n[0], n[-1]; b = n[:-1] + n[1:]; N[1:-1] = b / np.maximum(1 + np.sum(n[:-1] * n[1:], 1), .45)[:, None]
        w = sw * h / 2; V = np.concatenate([P + N * w, P - N * w]) + (x0, y0); k = len(P); a.add(np.c_[V, np.full(2 * k, z)], [(i, i + k, i + k + 1, i + 1) for i in range(k - 1)], m, V, np.tile((0, 0, 1.), (2 * k, 1)), tint=tint); x0 += adv


def book(a, t, h, d, tint, band=None, x=0.0, lean=0.0, m="book_cover"):
    """hardcover standing on a shelf: x .. x + t, spine at y = 0 looking to +y, fore-edge towards -y. lean = degrees about y"""
    with a.at((x, 0, 0), ry=lean):
        if a.L >= 1:
            a.brick((0, -d, 0), (t, 0, h), all=(m, tint), back=pages(tint, t, .82), top=pages(tint, t, .66))
            if band is not None and a.L == 1: [a.brick((t / 2 - t * w / 2, 0, z0), (t / 2 + t * w / 2, .0006, z1), front=(m, band)) for z0, z1, w in ((h * .13, h * .15, .98), (h * .70, h * .88, .76))]
            return
        c, r = .0024, min(.004, t * .22); outer = [(0, -d), (0, -r), (t * .18, -.0006), (t * .5, .0010), (t * .82, -.0006), (t, -r), (t, -d)]; inner = [(t - c, -d), (t - c, -.005), (c, -.005), (c, -d)]
        U = np.array(outer + inner)[::-1]; bands = [0, h] if band is None else [0, h * .13, h * .16, h * .72, h * .80, h]
        a.slab(U, [(0, 0), (0, h)], m, caps=(False, True), tint=tint, angle=50)
        if band is not None:       # printed bands / title field on the spine, a hair proud of the cloth
            for z0, z1, w in ((h * .13, h * .15, 1), (h * .70, h * .88, .78)):
                P = np.array(outer[1:6]) * [1, 1]; P[:, 0] = t / 2 + (P[:, 0] - t / 2) * w; a.grid([[(p[0], p[1] + .0005, z) for z in (z0, z1)] for p in P[::-1]], "book_cover", tint=band, angle=60)
        a.box((t / 2, -d / 2 - .0005, .002), (t - 2 * c, d - .006, h - .0055), "paper", r=0)


def books_row(a, x0, x1, hmax, rng, depth=(.16, .22), dense=1.0, lean_end=True):
    """fills x0..x1 with books of varying size; the last one leans"""
    x = x0; i = 0
    while x < x1 - .012:
        t = rng.uniform(.016, .046); h = min(hmax, rng.choice((.21, .235, .255, .285, .30)) * rng.uniform(.95, 1.03)); d = rng.uniform(*depth); tint = rng.choice(CLOTH); band = rng.choice((None, GOLD, "#f1ece0", "#1d2126", None))
        if x + t > x1: break
        with a.at((0, rng.uniform(-.012, 0), 0)): book(a, t, h, d, tint, band, x)
        x += t + .0006; i += 1
    if lean_end and x1 - x > .06: t, h = .024, min(hmax * .92, .235); ang = -math.degrees(math.asin(min(.35, (x1 - x) / h * .55))); a_ = rad(-ang); book(a, t, h, .17, rng.choice(CLOTH), None, x + h * sin(a_) + .001, ang)
    return x


def book_flat(a, w, d, t, tint, rz=0.0, z=0.0, c=(0, 0), title=None):
    """hardcover lying on its back, w x d x t, spine at local y = -d / 2. title = [(cx, cy, sx, sy, tint), ...] printed blocks on the cover (fractions of w, d)"""
    with a.at((c[0], c[1], z), rz=rz):
        if a.L == 2: a.brick((-w / 2, -d / 2, 0), (w / 2, d / 2, t), all=pages(tint, t, .72, .0070), back=("book_cover", tint), top=("book_cover", tint)); return
        if a.L == 1:
            for z0, tp in ((0, None), (t - .0030, ("book_cover", tint))): a.brick((-w / 2, -d / 2 + .0005, z0), (w / 2, d / 2, z0 + .0030), all=("book_cover", tint), top=tp or ("book_cover", tint))
            a.brick((-w / 2 + .004, -d / 2, .0030), (w / 2 - .004, d / 2 - .004, t - .0030), left=("paper", PAGE), right=("paper", PAGE), front=("paper", PAGE)); a.brick((-w / 2, -d / 2, 0), (w / 2, 0, t), back=("book_cover", tint)); return
        o, r, y0 = .0028, t / 2, -d / 2 + .0035       # boards + rounded spine = one C-section in the y-z plane, page block inside
        C = [(d / 2, 0), (d / 2, o), (y0 + .004, o), (y0 + .004, t - o), (d / 2, t - o), (d / 2, t)] + [(y0 - .0035 * cos(q), r + r * sin(q)) for q in np.linspace(pi / 2, -pi / 2, 6)]
        with a.face((-w / 2, 0, 0), "+x"): a.slab(C, [(0, 0), (0, w)], "book_cover", tint=tint, angle=40)
        a.box((0, .0020, o), (w - .008, d - .010, t - 2 * o), "paper", r=0, tint="#f6f1e4")
        for cx, cy, sx, sy, tn in title or (): a.box((cx * w, cy * d, t - .0002), (sx * w, sy * d, .0007), "book_cover", r=0, tint=tn)


def binder(a, x, tint, t=.078, h=.318, d=.285, label=True):
    """lever arch file, spine at y = 0 looking to +y"""
    with a.at((x, 0, 0)):
        if a.L >= 1:
            a.brick((0, -d, 0), (t, 0, h), all=("book_cover", tint), back=("paper", "#c9c3b4"), top=("paper", "#a8a294"))
            if a.L == 1 and label: a.brick((t * .15, 0, h * .50), (t * .85, .0010, h * .84), front="paper")
            return
        a.slab([(0, -d), (.0035, -d), (.0035, -.004), (t - .0035, -.004), (t - .0035, -d), (t, -d), (t, -.0025), (t - .0025, 0), (.0025, 0), (0, -.0025)], [(0, 0), (0, h)], "book_cover", tint=tint, caps=(False, True), angle=50)
        a.box((t * .45, -d * .5, .004), (t * .62, d * .90, h - .024), "paper", r=0)
        if label: a.box((t / 2, .0002, h * .50), (t * .70, .0010, h * .34), "paper", r=0); a.brick((t * .25, 0, h * .72), (t * .75, .0009, h * .742), front=("book_cover", "#4a4f55")); a.brick((t * .31, 0, h * .66), (t * .69, .0009, h * .674), front=("book_cover", "#8d9197"))
        with a.at((t / 2, -.0016, h * .27)): a.lathe([(.0125, 0), (.0135, .0020), (.0125, .0030), (.0095, .0026), (.0085, 0)], "steel_brushed", 12, axis="y"); a.lathe([(.0088, .0019), (0, .0019)], "plastic_black", 12, axis="y")


def lock(a, c, axis="y", r=.0095):
    """cylinder lock with key slot, looking along +axis"""
    x, y, z = c; a.lathe([(r, -.004), (r, .0014), (r - .0014, .0024), (r * .62, .0024), (r * .56, .0016), (0, .0016)], "steel_brushed", a.q(16, 8), c=c, axis=axis, angle=35)
    if a.L == 0: a.box((x, y + .0015, z - .0030), (.0014, .0006, .0060), "plastic_black", r=0)


def leveller(a, x, y, h=.014, r=.019):
    """adjustable foot: pad on the floor + threaded pin"""
    if a.L == 2: return
    a.lathe([(0, 0), (r - .001, 0), (r, .0015), (r - .002, .0055), (.007, .0085), (.0048, .0090), (.0048, h + .006)] if a.L == 0 else [(r, 0), (r - .002, .0055), (.005, h + .004)], "plastic_black", a.q(14, 6), c=(x, y, 0), angle=40)


def cable_tray(a, y0, z1, L=1.10, m="metal_white", strip=True):
    """folded sheet tray that hangs on a beam (inner face y0, upper edge z1), with power strip and leads"""
    pr = [(0, 0), (0, -.066), (.007, -.073), (.111, -.073), (.118, -.066), (.118, -.030), (.126, -.030)] if a.L == 0 else [(0, 0), (0, -.073), (.118, -.073), (.118, -.030)]
    if a.L == 2: a.box((0, y0 + .059, z1 - .073), (L, .118, .045), m, r=0); return
    a.grid([[(x, y0 + p, z1 + q) for p, q in pr] for x in ((-L / 2, L / 2) if a.L else np.linspace(-L / 2, L / 2, 5))], m, angle=35, thick=.0016)
    if a.L or not strip: return
    a.box((-.12, y0 + .055, z1 - .0700), (.46, .054, .040), "plastic_black", r=.004)
    for i in range(6): a.lathe([(.0205, 0), (.0195, .0012), (.0180, -.0050), (0, -.0050)], "plastic_grey", 10, c=(-.305 + i * .074, y0 + .055, z1 - .0300), angle=40)
    for x, w in ((-.231, .036), (-.009, .040)): a.box((x, y0 + .055, z1 - .0335), (w, .036, .034), "plastic_black", r=.005)                       # plugs / adapters


def cable_spine(a, x, y, z1, m="plastic_white"):
    """vertebrae cable guide from a tray down to the floor"""
    if a.L == 2: return
    a.lathe([(0, 0), (.058, 0), (.060, .0020), (.056, .0060), (.024, .0100), (.020, .0180), (0, .0180)] if a.L == 0 else [(.060, 0), (.054, .006), (0, .012)], m, a.q(24, 10), c=(x, y, 0), angle=30)
    if a.L == 1: a.box((x, y, .012), (.040, .026, z1 - .012), m, r=0); return
    n = int((z1 - .020) / .0420); p = (z1 - .020) / n; t = a.box((0, 0, 0), (.046, .028, p - .0085), m, r=.0050, ret=True)
    for i in range(n):
        with a.at((x + .003 * sin(i * .9), y, .020 + i * p), rz=4 * sin(i * 1.7)): a.inst(t, m)
    for dx in (-.009, .009): a.tube([(x + dx, y, .012), (x + dx, y, z1 + .02)], .0042, "rubber_black", 6, caps=(False, False))


def cable(a, pts, r=.0032, m="rubber_black", n=14, seg=6):
    if a.L == 2: return
    a.tube(catmull(pts, a.q(n, max(4, n // 3))), r, m, a.q(seg, 3), caps=(a.L == 0, a.L == 0))


def box_file(a, c, w, d, h, m="acoustic_felt"):
    """fabric covered storage box with a label holder, front +y"""
    x, y, z = c; a.slab(rrect(w, d, .006, a.q(2, 0), (x, y)), [(.002, z), (0, z + .002), (0, z + h * .74), (-.0018, z + h * .745), (-.0018, z + h - .003), (.001, z + h)] if a.L == 0 else [(0, z), (0, z + h)], m, caps=(False, True), angle=40)
    if a.L == 0:
        with a.face((x, y + d / 2, z + h * .36), "+y"): a.slab(rrect(.062, .034), [(0, -.0005), (0, .0010), (.0006, .0016)], "steel_brushed", caps=(False, True), holes=[(rrect(.052, .024), .0009, 0)], hm="paper")


def vessel(a, c, prof, m, tint=None, wall=.0035, inner=.35, fine=False):
    """turned bowl / vase: outer profile from the foot to the lip, open at the top with a real wall"""
    P = curve_profile(prof, a.q(22 if fine else 12, 7, 5)); o = np.array(P); top = o[-1]; k = int(len(o) * (1 - inner)); i = [(max(r - wall, .001), z) for r, z in o[k:][::-1]] if a.L < 2 else [(0, top[1])]
    a.lathe([(0, prof[0][1])] + P + [(top[0] - wall * .5, top[1] + wall * .28)] * (a.L == 0) + i + [(0, i[-1][1])] * (a.L < 2), m, a.q(40 if fine else 22, 12, 8), c=c, tint=tint, angle=50)


def curve_profile(prof, n):
    q = catmull(prof, n); return [(float(max(r, 0)), float(z)) for r, z in q]


def leaf(a, base, d, L, w, droop=.4, tint=None, m="leaf_decor", n=5, fold=.25):
    """single leaf: arched, folded along the midrib. base point, unit direction d, length, width"""
    d = unit(np.asarray(d, float)); s = unit(np.cross(d, (0, 0, 1)) + 1e-6); n = a.q(n, 3, 2); t = np.linspace(0, 1, n + 1); P = []
    for u in t:
        c = np.asarray(base) + d * L * u + np.array([0, 0, -droop * L * u * u]); q = w / 2 * (sin(pi * min(1, u ** .75 * .97 + .03)) ** .85 if u < 1 else 0); tv = unit(d + np.array([0, 0, -2 * droop * u])); nv = np.cross(s, tv); P.append([c - s * q + nv * q * fold, c, c + s * q + nv * q * fold] if a.L < 2 else [c - s * q, c + s * q])
    a.grid(np.array(P), m, tint=tint, angle=180)


def pot_plant(a, c, r, h, n, size, trail=False, pot="ceramic_matte", seed=4, tints=("#ffffff", "#d9e0c8", "#b9c7a4")):
    """small potted foliage plant with single modelled leaves"""
    x, y, z = c; g = random.Random(seed)
    with a.at((x, y, z)):
        a.lathe([(0, 0), (r * .80, 0), (r * .84, .003), (r, h - .004), (r * .985, h), (r * .92, h), (r * .90, h - .012), (0, h - .012)] if a.L == 0 else [(r * .8, 0), (r, h), (0, h - .010)], pot, a.q(28, 12, 6), angle=40)
        a.lathe([(r * .90, h - .0115), (r * .5, h - .008), (0, h - .006)], "soil", a.q(16, 8)) if a.L == 0 else None
        for k in range(n * a.q(2, 2, 1)):
            t = k * 2.39996 + g.uniform(-.3, .3); f = k / (n * 2); up = lerp(1.9, .35, f) if not trail else lerp(1.1, -.05, f); b = A3(cos(t) * r * .35, sin(t) * r * .35, h - .010); d = unit((cos(t), sin(t) * .8, up)); L = size * g.uniform(.45, .62) * (1.15 - .4 * f)
            if a.L == 0: a.tube([b, b + d * L * .45], .0014, "leaf_decor", 4, caps=(False, False), tint="#a9b58c")
            leaf(a, b + d * L * .42, d * (1, 1, .8), L * .75, L * .34, .35 if not trail else .75, g.choice(tints))


def picture(a, c, w, h, seed=1, lean=9):
    """small framed print leaning backwards, looks to +y"""
    with a.at(c, rx=lean * 1.0), a.face((0, 0, h / 2), "+y"):
        a.slab(rrect(w, h), [(0, -.012), (0, .0040), (.0008, .0050)] if a.L == 0 else [(0, -.012), (0, .005)], "metal_black", holes=[(rrect(w - .018, h - .018), .0060, 0)] if a.L == 0 else (), hm="paper"); a.L and a.flat(rrect(w - .018, h - .018), "paper", .0053)
        z = -.0006 if a.L == 0 else .0055; a.slab(rrect(w * .40, h * .50, w * .1999, a.q(8, 3), (0, -.02 * h)), [(0, z - .0002), (0, z)], "art_paint", caps=(False, True), tint="#c08a62"); a.slab(circle(w * .085, a.q(18, 8), (w * .13, h * .17)), [(0, z + .0001), (0, z + .0004)], "art_paint", caps=(False, True), tint="#22354a")


def sculpture(a, c, h, m="gold_brushed"):
    """two interlocked rings on a small stone foot"""
    x, y, z = c; r = h * .36; w = h * .060
    a.box((x, y, z), (h * .52, h * .36, h * .12), "ceramic_matte", r=a.q(.0025, 0), tint="#8d8a84")
    n = a.q(24, 12); t = np.arange(n) / n * tau; zc = z + h * .12 + r + w * .55
    a.sweep(np.stack([x - r * .20 + r * np.cos(t), np.full(n, y), zc + r * np.sin(t)], 1), circle(w, a.q(8, 5)), m, up=(0, 1, 0), closed=True, angle=80)
    r2 = r * .72; a.sweep(np.stack([x + r * .62 + r2 * np.cos(t) * .55, y + r2 * np.cos(t) * .83, z + h * .12 + r2 + w * .5 + r2 * np.sin(t)], 1), circle(w * .9, a.q(8, 5)), m, up=(.83, -.55, 0), closed=True, angle=80)
