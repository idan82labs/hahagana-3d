"""Low outdoor planting -> status/assets/plants/<id>.glb  (LOD0/LOD1 are built here, LOD2 = distance views, see lod2.py)
usage: python3 outdoor.py [id …]"""
import sys
from kit import *

OUT = ROOT / "assets/plants"
PLANTS = {}


def plant(id, name_en, name_he, size, **k):
    def deco(f): PLANTS[id] = dict(f=f, name_en=name_en, name_he=name_he, size=size, **k); return f
    return deco


def rnd(*key): return np.random.default_rng([zlib.crc32(str(k).encode()) for k in key])
def seq(i, s=0): return ((.5 + (i + 1) * .7548776662466927 + s * .37) % 1, (.5 + (i + 1) * .5698402909980532 + s * .61) % 1)
def hemi(i, s=0, z0=0.0, z1=1.0): u, v = seq(i, s); z = z0 + (z1 - z0) * u; a = 2 * math.pi * v; q = math.sqrt(max(0, 1 - z * z)); return np.array([math.cos(a) * q, math.sin(a) * q, z])
def tint(r, lo=.78, hi=1.0, warm=.06): g = r.uniform(lo, hi); w = r.normal() * warm; return np.clip(np.array([g * (1 + w), g, g * (1 - w * 1.4)]), .2, 1)
def perp(d, r): return unit(np.cross(d, r.normal(size=3)))
def roll(d, up, a): return rot(d, a) @ frame(d, up)[:, 2]


# ------------------------------------------------------------------ lavender
def lavender(id, L, w, h, nsp, nfan, nleaf, sc=1.0):
    """grey-green cushion (about 45 % of the height) with upright, slightly spreading flower stems all over it"""
    p = Plant("fol_purple", (0, 0, .10 * h), (.52 * w, .52 * w, .88 * h), .70, hmax=h, wind=(.02, .8)); R, Z = .285 * w, .40 * h; big = (1, 1.35)[L]
    for i in range(nleaf[L]):
        r = rnd(id, 1, i); d = hemi(i, 1, -.12, 1); b = d * np.array([R, R, Z]) * r.uniform(.45, .92); b[2] = max(b[2], .0) + .005; g = unit(d * [1, 1, .5] + UP * r.uniform(.45, .8) + r.normal(size=3) * .10); q = sc * r.uniform(.85, 1.15); p.card(f"lav_leaf{i % 2}", b - g * .05 * q, g, roll(g, d + UP * .3, r.normal() * .7), q * big, (2, 1)[L], .3, tint=tint(r, .74, 1), ph=r.random())
    def stem(i, s, l, lean=1.0):
        r = rnd(id, s, i); u, v = seq(i, s); q = math.sqrt(u); a = 2 * math.pi * v; H = np.array([math.cos(a), math.sin(a), 0]); b = H * R * q * .92 + UP * Z * math.sqrt(1 - .78 * q * q) * r.uniform(.62, .95); th = (q ** 1.3 * .70 * lean + r.normal() * .07); g = unit(H * math.sin(th) + UP * math.cos(th) + r.normal(size=3) * .05); return r, b, g, H, q
    k0 = (h - Z * .80) / .335
    for i in range(nfan[L]):
        r, b, g, H, q = stem(i, 2, 0, 1.05); z = k0 * r.uniform(.62, .74) * (1, 1.12)[L]; p.card(f"lav_fan{i % 2}", b - g * .10 * z, g, roll(g, H + UP * .2, r.normal() * .6), z, 2, .22, fold=.25 if L == 0 else 0, tint=tint(r, .72, .95), ph=r.random())
    for i in range(nsp[L]):
        r, b, g, H, q = stem(i, 3, 0); z = k0 * r.uniform(.84, 1.04) * (1 - .10 * q); p.card(f"lav_spike{i % 4}", b - g * .02, g, roll(g, UP + H * .2, r.uniform(-1.5, 1.5)), z * (1, 1.05)[L], (2, 1)[L], r.uniform(.0, .30) * (.3 + q), tint=tint(r, .82, 1, .05), ph=r.random(), wide=(1, 1.5)[L] * 1.1 / max(1, z) ** .5)
    ground(p); occlude([p], .05, .5, .15); return p


def ground(p, z=.002):
    """nothing below the soil: parts that would dive into it are moved up as a whole (small amounts) or cut flat"""
    for m in p.m.values():
        for P in m.P:
            d = z - P[:, 2].min()
            if 0 < d < .16: P[:, 2] += d
            elif d > 0: P[:, 2] = np.maximum(P[:, 2], z)


@plant("lavender_a", "Lavender, large mound", "לבנדר, גוש גדול", (1.2, 1.2, .95), far=dict(q=86, cap="side", rings=(0, .36, .74)))
def _(L): return lavender("lavender_a", L, 1.2, .95, (470, 260), (40, 32), (170, 110))


@plant("lavender_b", "Lavender, small", "לבנדר, צמח קטן", (.7, .7, .6), lod2="lavender_a")
def _(L): return lavender("lavender_b", L, .7, .6, (280, 150), (24, 20), (110, 70), .80)


# ------------------------------------------------------------------ Mexican bush sage
@plant("salvia_a", "Mexican bush sage", "מרווה סגולה", (1.35, 1.35, 1.1), far=dict(q=86, cap="side", rings=(0, .36, .74)))
def _(L):
    p = Plant("fol_purple", (0, 0, .15), (.62, .62, .92), .65, hmax=1.1, wind=(.02, .85)); big = (1, 1.25)[L]
    for i in range((170, 100)[L]):
        r = rnd("salvia", 1, i); d = hemi(i, 1, -.05, 1); b = d * np.array([.40, .40, .44]) * r.uniform(.25, .95) + UP * .03; g = unit(d * [1, 1, .6] + UP * .75 + r.normal(size=3) * .14); p.card(f"sal_leaf{i % 2}", b, g, roll(g, d + UP * .25, r.normal() * .6), 1.05 * r.uniform(.8, 1.15) * big, (2, 1)[L], .35, fold=.2 if L == 0 else 0, tint=tint(r, .70, 1), ph=r.random())
    for i in range((190, 130)[L]):
        r = rnd("salvia", 2, i); d = hemi(i, 2, .02, 1); q = r.uniform(.95, 1.25); g0 = unit(d * [1, 1, .4] + UP * 1.15 + r.normal(size=3) * .09); c = r.uniform(.30, .85) * (1.1 - .6 * d[2]); tip = np.array([d[0] * .66, d[1] * .66, .30 + .79 * d[2]]) * r.uniform(.86, 1.03); g1 = unit(g0 + unit(d * [1, 1, 0] + 1e-6) * c * .5 - UP * c * .15); p.card(f"sal_spike{i % 3}", tip - g1 * q * .42, g0, roll(g0, UP + d * .1, r.normal() * .5), q * (1, 1.15)[L], (4, 2)[L], c, tint=tint(r, .80, 1, .05), ph=r.random(), wide=(1, 1.3)[L])
    ground(p); occlude([p], .06, .5, .15); return p


# ------------------------------------------------------------------ rosemary
@plant("rosemary_a", "Rosemary", "רוזמרין", (.95, .95, .78), far=dict(q=86, cap="side", rings=(0, .36, .74)))
def _(L):
    p = Plant("fol_green", (0, 0, .10), (.46, .46, .66), .62, hmax=.78, wind=(.02, .45)); big = (1, 1.15)[L]
    for i in range((560, 330)[L]):
        r = rnd("ros", 1, i); d = hemi(i, 1, .06, 1); inner = i % 4 == 3; skirt = i % 5 == 4; g0 = unit(d * [1, 1, .5] + UP * r.uniform(.6, 1.2) + r.normal(size=3) * .10); q = r.uniform(.85, 1.25); lump = 1 + .13 * math.sin(3 * math.atan2(d[1], d[0]) + 1.3) * (1 - d[2]) + .07 * math.sin(7 * d[0] + 5 * d[1]); tip = d * np.array([.45, .45, .74]) * r.uniform(.82, 1.05) * lump * (.7 if inner else 1)
        g0 = unit(g0 + unit(tip - UP * .03) * 1.6 * (1 - float(smoothstep(.05, .45, d[2]))))
        if skirt: h2 = unit(d * [1, 1, 0]); g0 = unit(h2 + UP * r.uniform(.45, 1.1)); q *= .85; tip = h2 * r.uniform(.18, .34) + UP * r.uniform(.12, .24)
        p.card(f"ros{(0, 2, 0, 0, 1, 0, 2, 0)[i % 8]}", tip - g0 * q * .25, g0, perp(g0, r), q * big, (2, 1)[L], r.uniform(-.1, .45), tint=tint(r, .66, 1, .08), ph=r.random(), wide=(1.1, 1.45)[L])
    for i in range((9, 0)[L]): r = rnd("ros", 2, i); a = i * 2.4; d = unit([math.cos(a), math.sin(a), r.uniform(.6, 1.6)]); p.tube("bark_wood", curve((0, 0, .0), d, .42, (0, 0, .5), 4, .15, r), [.012, .005], 4, tint=(.8, .75, .7))
    ground(p); occlude([p], .05, .55, .14); return p


# ------------------------------------------------------------------ general flowering shrub: lobes -> sprigs on the lobes, heads on top
def lobes(id, w, d, h, n, r0=(.30, .42)):
    """union of balls that fills a w x d x h dome: [(centre, radius)]"""
    o = [(np.array([0, 0, h * .50]), min(w, d) * .5 * .80)]
    for i in range(n): r = rnd(id, "lobe", i); a = 2 * math.pi * (i + r.uniform(-.25, .25)) / n; q = r.uniform(*r0) * min(w, d) * .9; e = r.uniform(.62, .80); o.append((np.array([math.cos(a) * (w / 2 - q) * 1.0, math.sin(a) * (d / 2 - q) * 1.0, r.uniform(.28, .60) * h]), q))
    return [(c * [1, 1, 1], min(q, h - c[2])) for c, q in o]


def on_lobes(L, n, s, z0=-.35):
    """n evenly spread points on the outside of the union, every prefix is even too -> [(P, normal, lobe)]"""
    ar = np.array([q ** 2 for _, q in L]); cum = np.cumsum(ar) / ar.sum(); cnt = [0] * len(L); o = []; i = 0
    while len(o) < n and i < 60 * n:
        k = min(int(np.searchsorted(cum, (i * .6180339887 + .31 * s) % 1)), len(L) - 1); u, v = seq(cnt[k], s + k); cnt[k] += 1; i += 1; c, q = L[k]; z = z0 + (1 - z0) * u; a = 2 * math.pi * v; e = math.sqrt(1 - z * z); m = np.array([math.cos(a) * e, math.sin(a) * e, z]); P = c + m * q
        if P[2] > .03 and all(np.linalg.norm(P - c2) > .92 * q2 for j, (c2, q2) in enumerate(L) if j != k): o.append((P, m, k))
    return o


def rockrose(p, T, nn, R, L, r, ph):
    """open flower of a rockrose, turned up to 40 degrees towards the outside: five broad petals of .55 to .7 linear, yellow at their base, and a cushion of stamens.  It has no cell of its own: the petals show an even
    piece of cell whi_head0, the stamens a piece of a petal of eur_flower1 -> axis"""
    th = math.radians(float(np.clip(.25 * math.degrees(math.acos(np.clip(nn[2], -1, 1))) + r.uniform(0, 28), 0, 40))); a = math.atan2(nn[1], nn[0]) + r.normal() * .7; ax = np.array([math.cos(a) * math.sin(th), math.sin(a) * math.sin(th), math.cos(th)]); M = frame(perp(ax, r), ax); a0, g = r.uniform(0, 6.283), r.uniform(.75, .93); V, G, U, C, F = [], [], [], [], []
    px = lambda n, x, y: ((LAY[n]["rect"][0] + x) / S, 1 - (LAY[n]["rect"][1] + y) / S)
    for i in range(5):
        a = a0 + 2 * math.pi * (i + r.uniform(-.07, .07)) / 5; e, f = np.array([math.cos(a), math.sin(a), 0]), np.array([-math.sin(a), math.cos(a), 0]); q, k, cup, n = r.uniform(.92, 1.06), g * r.uniform(.93, 1.05), r.uniform(.03, .20), len(V)
        W = [(.05, 0, 0), (.60, .43, cup + .05), (.60, -.43, cup - .05), (1.0, .25, cup + .02), (1.0, -.25, cup - .04)] if L == 0 else [(0, 0, 0), (.70, .45, cup + .05), (.70, -.45, cup - .05), (1.05, 0, cup)]      # along, across, height; one edge of every petal lies above its neighbour
        X = [(e * u + f * v + UP * z) * R * q for u, v, z in W]; N = unit(np.cross(X[2] - X[0], X[1] - X[0])); V += X; G += [N] * len(X); U += [px("whi_head0", 63 + v * 13.5, 58.2 - u * 11.8) for u, v, _ in W]; C += [np.array(c) * k for c in (((.80, .62, .14), (.85, .52, .04))[L], (1, 1, 1), (.84, .84, .84), (1.04, 1.04, 1.05), (1.04, 1.04, 1.05))][:len(X)]
        F += [(n, n + 2, n + 1), (n + 2, n + 4, n + 3), (n + 2, n + 3, n + 1)] if L == 0 else [(n, n + 2, n + 1), (n + 2, n + 3, n + 1)]
    if L == 0:      # stamens: a third of the flower wide and deep yellow, because the tone curve washes out a light yellow in the sun
        n = len(V); A = [(a0 + math.pi * j / 3, (.34, .26)[j % 2]) for j in range(6)]; V += [UP * .20 * R] + [np.array([math.cos(a) * w, math.sin(a) * w, .10]) * R for a, w in A]; G += [UP] + [unit([math.cos(a), math.sin(a), 1.2]) for a, _ in A]; U += [px("eur_flower1", 76.5, 30.5)] + [px("eur_flower1", 76.5 + 4 * math.cos(a), 30.5 + 4 * math.sin(a)) for a, _ in A]; C += [np.array((.62, .64, .8))] + [np.array((.48, .44, .5))] * 6; F += [(n, n + 1 + j, n + 1 + (j + 1) % 6) for j in range(6)]
    p._finish(p.mesh(), np.array(V) @ M.T + T, np.array(G) @ M.T, np.array(U), F, np.clip(np.array(C), 0, 1), ph, 1, .25, None); return ax


def shrub(id, L, mat, size, leaves, n, scale, *, inner=.35, nl=5, lift=.55, curl=.35, fold=.25, heads=None, nh=(0, 0), rh=.03, hh=.45, headlift=.012, stemlen=.09, wind=.35, bend=.6, tints=(.68, 1.0), k=(2, 1), occ=(.55, .18), stems=0, z0=-.35, spread=.25, clen=.2, htint=(.86, 1), r0=(.30, .42), bark="bark_wood", bloom=None):
    """leaves = cell names; scale = card scale; heads = dome cells on the surface, or bloom = function that builds a flower; clen = length of the leaf card (m)"""
    w, d, h = size; p = Plant(mat, (0, 0, .30 * h), (w / 2, d / 2, .72 * h), bend, hmax=h, wind=(.02, wind)); big = (1, 1.18)[L]; B = lobes(id, w, d, h, nl, r0)
    for i, (P, nn, _) in enumerate(on_lobes(B, n[L], 1, z0)):
        r = rnd(id, 1, i); deep = i % 100 < inner * 100; g = unit(nn + UP * lift + r.normal(size=3) * spread); q = scale * r.uniform(.82, 1.2) * big; T = P * (1 if not deep else r.uniform(.55, .85)) + nn * r.uniform(-.02, .035); T[2] = max(T[2], .05); p.card(leaves[i % len(leaves)], T - g * q * clen * .92, g, roll(g, nn + UP * .15, r.normal() * .55), q, k[L], r.uniform(-.1, curl), fold=fold if L == 0 else 0, tint=tint(r, *tints), ph=r.random(), out=unit(p.outward(T) * .5 + nn * .8))
    for i, (P, nn, _) in enumerate(on_lobes(B, nh[L], 5, -.12)):
        r = rnd(id, 2, i); ax = unit(nn + UP * .55 + r.normal(size=3) * .20); q = rh * r.uniform(.8, 1.15) * (1, 1.25)[L]; T = P + nn * (headlift + r.uniform(-.012, .012))
        if bloom: ax = bloom(p, T, nn, q, L, r, e := r.random())
        else: p.dome(heads[i % len(heads)], T, ax, q, hh, (6, 5)[L], 1, tint=tint(r, *htint, .03), ph=(e := r.random()), a0=r.uniform(0, 6), bend=.35, ao=1)
        if L == 0: j = unit(ax * .8 + nn * .5); p.tube("stem_green", [T - ax * hh * q * .3, T - j * stemlen], [.0014, .0017], 3, tint=(.8, .9, .7), ph=e, bend=.3)
    for i in range((stems, 0)[L]): r = rnd(id, 3, i); a = i * 2.4; p.tube(bark, curve((math.cos(a) * .03, math.sin(a) * .03, 0), (math.cos(a) * .7, math.sin(a) * .7, 1), .72 * h, (0, 0, .4), 5, .2, r), [.013, .004], 5, tint=(.85, .8, .75))
    ground(p); occlude([p], .05, occ[0], occ[1]); return p


@plant("shrub_yellow_a", "Euryops, yellow daisies", "אוריופס צהוב", (.95, .9, .8))
def _(L): return shrub("yellow", L, "fol_yellow", (.95, .9, .8), ["eur_leaf0", "eur_leaf1"], (470, 370), 1.12, clen=.15, heads=["eur_flower0", "eur_flower1"], nh=(135, 100), rh=.027, hh=.25, headlift=.030, stemlen=.11, stems=6, curl=.4)


@plant("shrub_orange_a", "Lantana, orange", "לנטנה כתומה", (1.05, .95, .7))
def _(L): return shrub("orange", L, "fol_orange", (1.05, .95, .70), ["lan_leaf0", "lan_leaf1"], (270, 260), .82, clen=.21, heads=["lan_head0", "lan_head1", "lan_head2", "lan_head0"], nh=(150, 100), rh=.0245, hh=.6, headlift=.022, stems=6)


@plant("shrub_pink_a", "Pentas, pink", "פנטס ורודה", (.9, .85, .65))
def _(L): return shrub("pink", L, "fol_pink", (.9, .85, .65), ["pen_leaf0", "pen_leaf1"], (260, 230), .72, clen=.21, heads=["pen_head0", "pen_head1", "pen_head0"], nh=(110, 76), rh=.037, hh=.55, headlift=.022, stems=5)


@plant("shrub_white_a", "White-flowering shrub", "שיח פורח לבן", (1.3, 1.2, 1.15))
def _(L): return shrub("white", L, "fol_green", (1.3, 1.2, 1.15), ["pen_leaf1", "rnd0", "pen_leaf0"], (390, 340), .92, clen=.22, heads=["whi_head0"], nh=(140, 104), rh=.034, hh=.5, headlift=.027, stems=7, nl=6, bloom=rockrose)


@plant("shrub_round_a", "Round evergreen shrub", "שיח ירוק-עד עגול", (1.4, 1.35, 1.3))
def _(L): return shrub("round", L, "fol_green", (1.4, 1.35, 1.3), ["rnd0", "rnd1", "rnd2"], (620, 560), .92, clen=.23, stems=7, nl=7, inner=.30, tints=(.62, 1))


@plant("shrub_gold_a", "Golden duranta", "דורנטה זהובה", (1.0, .95, .85))
def _(L): return shrub("gold", L, "fol_yellow", (1.0, .95, .85), ["gol0", "gol1"], (400, 370), .74, clen=.26, stems=6, lift=.8, tints=(.72, 1))


@plant("silver_shrub_a", "Silver-leaved shrub", "שיח כסוף", (1.0, .95, .8))
def _(L): return shrub("silver", L, "fol_silver", (1.0, .95, .8), ["sil0", "sil1"], (400, 370), .95, clen=.19, stems=6, tints=(.72, 1), lift=.6)


@plant("broadleaf_a", "Broad-leaved perennial", "צמח רחב-עלים", (1.1, 1.05, .7))
def _(L):
    p = Plant("fol_green", (0, 0, .05), (.55, .53, .62), .55, hmax=.7, wind=(.02, .35)); big = (1, 1.22)[L]
    for i in range((290, 170)[L]):      # leaves lie like roof tiles, tips hang outwards
        r = rnd("broad", i); d = hemi(i, 1, .02, 1); inner = i % 5 < 2; q = r.uniform(.80, 1.10) * big; R = r.uniform(.50, .78) if inner else r.uniform(.88, 1.04); P = d * np.array([.50, .48, .60]) * R + UP * .06; n = unit(d * [1, 1, .8] + UP * .50 + r.normal(size=3) * .28); b = r.uniform(0, 6.283); fall = unit(d * [1, 1, 0]) * (1 - .4 * d[2]) - UP * .55 + np.array([math.cos(b), math.sin(b), 0]) * .8 * d[2] + r.normal(size=3) * .42; g = unit(fall - n * (fall @ n)); p.card(f"brd{i % 2}", P - g * q * .12 - n * .02, g, n, q, (3, 2)[L], r.uniform(.25, .95), fold=.22 if L == 0 else 0, tint=tint(r, .44, .72) * [.88, 1, .95], ph=r.random(), out=unit(p.outward(P) * .6 + d * .4 + UP * .15))
    ground(p); occlude([p], .05, .5, .18); return p


@plant("scrub_a", "Mediterranean scrub (mastic)", "שיח חורש (אלת מסטיק)", (1.4, 1.25, 1.0))
def _(L): return shrub("scrub", L, "fol_green", (1.4, 1.25, 1.0), ["scr0", "scr1", "scr2", "twg", "scr0", "scr1", "scr1", "scr2"], (440, 400), .95, clen=.26, stems=9, nl=7, tints=(.62, 1), lift=.45, spread=.4, r0=(.26, .40))


# ------------------------------------------------------------------ clipped forms
def quad(p, name, P4, n, r, ao=.34, tnt=(.92, .92, .92), bend=0.0, wind=0.0):
    """patch of the opaque leaf wall with a random quarter turn"""
    x0, y0, x1, y1 = LAY[name]["win"]; e = .004; c = np.array([(x0 + e, y0 + e), (x1 - e, y0 + e), (x1 - e, y1 - e), (x0 + e, y1 - e)]); k = r.integers(4); c = np.roll(c, k, 0); c = c[[1, 0, 3, 2]] if r.random() < .5 else c; p.mesh().add(P4, n, uvmap(name, c[:, 0], c[:, 1]), np.r_[tnt, ao], (wind, r.random()), [(0, 1, 2), (0, 2, 3)])


@plant("topiary_ball_a", "Clipped ball, boxwood", "כדור גזום, תאשור", (1.5, 1.5, 1.45))
def _(L):
    R = .75; c = np.array([0, 0, .70]); p = Plant("fol_green", c, (R, R, R), .55, hmax=1.45, wind=(0, .06)); n = (5, 3)[L]; ax = [np.eye(3)[[0, 1, 2]], np.eye(3)[[1, 2, 0]], np.eye(3)[[2, 0, 1]]]
    for f in range(6):
        M = ax[f % 3] * (1 if f < 3 else -1); t = np.tan(np.linspace(-1, 1, n + 1) * math.pi / 4)
        for i in range(n):
            for j in range(n):
                q = np.array([M[0] + M[1] * t[i + a] + M[2] * t[j + b] for a, b in ((0, 0), (1, 0), (1, 1), (0, 1))]); q /= np.linalg.norm(q, axis=1, keepdims=True); P4 = c + q * (.675, .70)[L]
                if P4[:, 2].max() < .0: continue
                if np.cross(P4[1] - P4[0], P4[2] - P4[0]) @ q[0] < 0: P4, q = P4[::-1], q[::-1]
                P4 = P4.copy(); P4[:, 2] = np.maximum(P4[:, 2], .0); quad(p, "fill_box", P4, q, rnd("tc", f, i, j), .60 + .22 * float(np.clip(q[:, 2].mean(), -.5, 1)))
    for i in range((2050, 520)[L]):
        r = rnd("tb", i); d = hemi(i, 1, -.90, 1); b = c + d * (.655 + r.uniform(-.012, .018)); t = unit(np.cross(d, r.normal(size=3))); t = unit(t + UP * .35 * (1 - abs(d[2]))); g = unit(t * r.uniform(.55, .95) + d * r.uniform(.55, .95)); q = r.uniform(.80, 1.08) * (.66, 1.32)[L]; T = b + g * q * .13; e = np.linalg.norm(T - c); b = b - d * max(0, e - (.752 + r.uniform(-.01, .008))); u = .5 + .5 * d[2]
        if (b + g * .05)[2] < .02: continue
        p.card(f"box{i % 4}", b, g, d + r.normal(size=3) * .25, q, 1, r.uniform(-.2, .5), tint=tint(r, .74, 1, .07), ph=r.random(), ao=(.62 + .38 * u) * r.uniform(.86, 1), out=unit(d + r.normal(size=3) * .12))
    p.tube("bark_wood", [(0, 0, 0), (0, 0, .12)], [.045, .04], 6, tint=(.8, .75, .7)); ground(p, 0); return p


@plant("hedge_module_a", "Clipped hedge, 1 m module", "גדר חיה גזומה, מודול 1 מ׳", (1.0, .6, .9), stretch="x")
def _(L):
    W, D, H = 1.0, .60, .90; c = np.array([0, 0, .5]); p = Plant("fol_green", c, (.5, .3, .45), .45, hmax=.9, wind=(0, .06)); e = .055; cr = .05
    def box_n(q):
        """point on / normal of the rounded prism, u along the profile"""
    prof = [(-D / 2 + e, .0), (-D / 2 + e, H - e - cr), (-D / 2 + e + cr, H - e), (D / 2 - e - cr, H - e), (D / 2 - e, H - e - cr), (D / 2 - e, .0)]; seg = [(0, 1), (1, 2), (2, 3), (3, 4), (4, 5)]; nx = (4, 2)[L]
    for a, b in seg:
        A, B = np.array(prof[a]), np.array(prof[b]); l = np.linalg.norm(B - A); m = max(1, round(l / (.26, .5)[L])); dn = np.array([-(B - A)[1], (B - A)[0]]) / l
        for j in range(m):
            for i in range(nx):
                y0, z0 = A + (B - A) * j / m; y1, z1 = A + (B - A) * (j + 1) / m; x0, x1 = -W / 2 + W * i / nx, -W / 2 + W * (i + 1) / nx; P4 = np.array([(x0, y0, z0), (x0, y1, z1), (x1, y1, z1), (x1, y0, z0)]); N = np.tile([0, dn[0], dn[1]], (4, 1))
                if np.cross(P4[1] - P4[0], P4[2] - P4[0]) @ N[0] < 0: P4 = P4[::-1]
                quad(p, "fill_box", P4, N, rnd("hc", a, i, j), .52 + .24 * max(0, dn[1]) + .10 * (z0 + z1) / 2)
    for s in (-1, 1):       # end faces
        for j in range((3, 2)[L]):
            for i in range((2, 1)[L]):
                n1, n2 = (3, 2)[L], (2, 1)[L]; y0, y1 = -D / 2 + e + (D - 2 * e) * i / n2, -D / 2 + e + (D - 2 * e) * (i + 1) / n2; z0, z1 = (H - e) * j / n1, (H - e) * (j + 1) / n1; xe = s * (W / 2 - .045); P4 = np.array([(xe, y0, z0), (xe, y1, z0), (xe, y1, z1), (xe, y0, z1)]); N = np.tile([s, 0, 0], (4, 1)); P4 = P4 if s > 0 else P4[::-1]; quad(p, "fill_box", P4, N, rnd("he", s, i, j), .55)
    per = np.array([0, H, D - .06, H, 0]); tot = 2 * H + D
    for i in range((1450, 400)[L]):
        r = rnd("hb", i); u, v = seq(i, 2); s = u * tot; x = (v - .5) * W
        if s < H: P, d = np.array([x, -D / 2 + e, s]), np.array([0, -1, 0.])
        elif s < H + D: P, d = np.array([x, -D / 2 + (s - H), H - e]), UP
        else: P, d = np.array([x, D / 2 - e, s - H - D]), np.array([0, 1., 0])
        if d[2] == 0 and P[2] > H - .10: d = unit(d + UP * (P[2] - H + .10) * 8)
        elif d[2] > .5 and abs(P[1]) > D / 2 - .10: d = unit(UP + np.array([0, np.sign(P[1]), 0]) * (abs(P[1]) - D / 2 + .10) * 8)
        P = P - d * .02; P[1] = np.clip(P[1], -D / 2 + e - .01, D / 2 - e + .01); P[2] = min(P[2], H - e); t = unit(np.cross(d, r.normal(size=3))); t = unit(t + UP * .5 * (1 - abs(d[2]))); g = unit(t * r.uniform(.6, .95) + d * r.uniform(.45, .8)); q = r.uniform(.78, 1.05) * (.66, 1.32)[L]; tip = P + g * q * .135; hw = .045 * q; ov = max(0, abs(tip[1]) + hw * abs(d[1]) * .4 - (D / 2 + .008)) * (abs(d[1]) > .3), max(0, tip[2] - (H + .008)); P = P - np.array([0, np.sign(tip[1]) * ov[0], ov[1]])
        if P[2] + g[2] * .06 < .015: P[2] = .02
        p.card(f"box{i % 4}", P, g, d + r.normal(size=3) * .25, q, 1, r.uniform(-.2, .45), tint=tint(r, .74, 1, .07), ph=r.random(), ao=(.66 + .34 * smoothstep(0, .8, P[2])) * r.uniform(.84, 1), out=unit(d + r.normal(size=3) * .14))
    for i in range((560, 90)[L]):      # shoots of the ends (hidden when modules are lined up)
        r = rnd("hn", i); u, v = seq(i // 2, 3); s = 1 if i % 2 else -1; y, z = (u - .5) * (D - 2 * e + .02), .02 + v * (H - e - .02); ry, rz = max(0, abs(y) - D / 2 + .11) * 9, max(0, z - H + .13) * 7; d = unit(np.array([s, np.sign(y) * ry, rz])); P = np.array([s * (W / 2 - .050), y, z]); t = unit(np.cross(d, r.normal(size=3))); t = unit(t + UP * .5 * (1 - abs(d[2]))); g = unit(t * r.uniform(.6, .95) + d * r.uniform(.5, .9)); q = r.uniform(.78, 1.05) * (.68, 1.45)[L]; tip = P + g * q * .135; P = P - np.array([max(0, abs(tip[0]) - W / 2 - .03) * s, np.sign(tip[1]) * max(0, abs(tip[1]) - D / 2 - .005), max(0, tip[2] - H - .005)])
        if P[2] + g[2] * .06 < .015: P[2] = .02
        p.card(f"box{i % 4}", P, g, d + r.normal(size=3) * .25, q, 1, r.uniform(-.2, .45), tint=tint(r, .74, 1, .07), ph=r.random(), ao=(.66 + .34 * smoothstep(0, .8, P[2])) * r.uniform(.84, 1), out=unit(d + r.normal(size=3) * .14))
    ground(p); return p


# ------------------------------------------------------------------ strap-leaved perennials
@plant("agapanthus_a", "Agapanthus, blue", "אגפנטוס כחול", (.95, .95, .95), far=dict(body=False))
def _(L):
    p = Plant("fol_purple", (0, 0, .10), (.45, .45, .55), .45, hmax=.95, wind=(.02, .55))
    for i in range((112, 92, 22)[L]):
        r = rnd("aga", 1, i); a = i * 2.39996; e = .06 + .70 * ((i * .75488) % 1) * r.uniform(.8, 1.15); d = unit([math.cos(a) * e, math.sin(a) * e, 1]); b = np.array([math.cos(a), math.sin(a), 0]) * r.uniform(.01, .09); l = r.uniform(.50, .70); pts = curve(b, d, l, np.array([math.cos(a) * .75, math.sin(a) * .75, -.62 - 1.05 * e * r.uniform(.6, 1.2)]), (5, 3, 2)[L], .02, r); pts[:, 2] = np.maximum(pts[:, 2], .015 + .01 * r.random()); p.ribbon(("strap0", "strap2")[i % 2], pts, r.uniform(.026, .036) * (1, 1.05, 2.0)[L], UP + np.array([math.cos(a), math.sin(a), 0]) * -.2, tint(r, .70, 1), r.random(), fold=.28 if L == 0 else 0, roll=r.normal() * .5, straight=True)
    for i in range(13):
        r = rnd("aga", 2, i); a = i * 2.39996 + .5; e = r.uniform(.08, .34); d = unit([math.cos(a) * e, math.sin(a) * e, 1]); b = np.array([math.cos(a), math.sin(a), 0]) * r.uniform(.02, .07); pts = curve(b, d, r.uniform(.62, .84), (0, 0, .12), (4, 3, 3)[L], .02, r); L < 2 and p.tube("stem_green", pts, [.0055, .0042], (5, 3)[L], tint=(.85, .95, .8), ph=r.random(), rep=.5); c = pts[-1]; ph = r.random(); W = float(p.sway(c[None])[0])
        if L == 0:
            for j in range(38): q = rnd("aga", 3, i, j); z = 1 - 1.6 * (j + .5) / 38; th = 2.39996 * j; s = math.sqrt(max(0, 1 - z * z)); g = unit(np.array([s * math.cos(th), s * math.sin(th), z]) + q.normal(size=3) * .08); p.card(f"aga_floret{(0, 0, 1, 0, 2)[j % 5]}", c - UP * .002, g, perp(g, q), q.uniform(1.08, 1.32), 2, .15, tint=tint(q, .82, 1, .03), ph=ph, out=g, bend=.6, ao=.62 + .38 * max(0, z), wind=W)
        else:
            for j in range((2, 2, 1)[L]): t = math.pi * j / 2 + a; p.card("aga_umbel", c - UP * .108, UP, (math.cos(t), math.sin(t), 0), (1, .94, 1.0)[L], 1, tint=tint(r, .90, 1, .03), ph=ph, ao=.85, wind=W, ybase=None)
    occlude([p], .05, .5, .18, keep=.5); return p


@plant("phormium_a", "New Zealand flax", "פורמיום", (1.25, 1.25, 1.05), far="own")
def _(L):
    p = Plant("fol_green", (0, 0, .15), (.6, .6, .85), .35, hmax=1.05, wind=(.01, .35))
    for i in range((62, 60, 29)[L]):
        r = rnd("pho", i); a = i * 2.39996; e = .06 + .70 * ((i * .75488) % 1) ** .8 * r.uniform(.8, 1.2); d = unit([math.cos(a) * e, math.sin(a) * e, 1]); b = np.array([math.cos(a), math.sin(a), 0]) * (.02 + .06 * e); l = r.uniform(.78, 1.05) * (1 - .18 * e); pts = curve(b, d, l, np.array([math.cos(a), math.sin(a), -.9]) * r.uniform(.10, .70) * (.35 + e), (7, 3, 2)[L], .015, r); p.ribbon(f"phorm{i % 2}", pts, r.uniform(.036, .050) * (1, 1.1, 1.8)[L], -np.array([math.cos(a), math.sin(a), 0]) + UP * .3, tint(r, .74, 1), r.random(), fold=.42 if L == 0 else 0, roll=r.normal() * .4)
    ground(p); occlude([p], .05, .5, .16); return p


# ------------------------------------------------------------------ ornamental grasses
def pennisetum(id, L, mat, blades, plumes):
    p = Plant(mat, (0, 0, .10), (.55, .55, .85), .6, hmax=1.2, wind=(.02, 1.0))
    for i in range((96, 64, 24)[L]):
        r = rnd(id, 1, i); a = i * 2.39996; e = .08 + .80 * math.sqrt((i * .75488) % 1) * r.uniform(.8, 1.1); d = unit([math.cos(a) * e, math.sin(a) * e, 1]); b = np.array([math.cos(a), math.sin(a), 0]) * r.uniform(.01, .07); q = r.uniform(.78, 1.02) * (1.0 - .12 * e); p.card(blades[i % len(blades)], b, d, roll(d, UP - np.array([math.cos(a), math.sin(a), 0]) * .05, r.normal() * .45), q, (4, 2, 1)[L], r.uniform(.5, 1.15) * (.42 + .75 * e), tint=tint(r, .72, 1, .05), ph=r.random(), wide=(1, 1.7, 2.6)[L] * r.uniform(.85, 1.15))
    for i in range((86, 60, 34)[L]):
        r = rnd(id, 2, i); a = i * 2.39996 + 1; e = .06 + .62 * math.sqrt((i * .75488 + .3) % 1); h = np.array([math.cos(a), math.sin(a), 0]); d = unit(h * e + UP); l = r.uniform(.52, .74); s = curve(h * .03, d, l, h * .25 * e - UP * .1, 4, .02, r); q = r.uniform(.95, 1.25); t, g = along(s, 1); b = t - g * .02 * 0
        if L == 0:
            u, cu, tn, ph = roll(g, UP - h * .1, r.normal() * .8), r.uniform(.25, .75) * (.5 + .6 * e), tint(r, .88, 1, .04), r.random(); p.card(plumes[i % 3], b, g, u, q, 2, cu, tint=tn, ph=ph, wide=1.15, bend=.45); p.card(plumes[(i + 1) % 3], b, g, rot(g, 1.45) @ u, q * .97, 2, 0, side=-cu * .5, tint=tn, ph=ph, wide=1.15, bend=.45); p.tube("stem_pale", s[[0, 2, 4]], [.0016, .0013], 3, tint=(.95, .92, .8), ph=ph)
        else: p.card(plumes[i % 3], b - g * .10, g, roll(g, UP - h * .1, r.normal() * .8), q * 1.15, (2, 2, 1)[L], r.uniform(.25, .75) * (.5 + .6 * e), tint=tint(r, .80, 1, .04), ph=r.random(), wide=(1, 1.75, 2.6)[L])
    ground(p); occlude([p], .06, .45, .20); return p


@plant("pennisetum_a", "Fountain grass", "זיפנוצה, ירוקה", (1.35, 1.35, 1.2), far="own")
def _(L): return pennisetum("pa", L, "fol_grass", ["pns_blade0", "pns_blade1"], ["pns_plume0", "pns_plume2", "pns_plume1"])


@plant("pennisetum_b", "Fountain grass, golden", "זיפנוצה, זהובה", (1.35, 1.35, 1.2), far="own")
def _(L): return pennisetum("pb", L, "fol_straw", ["pns_blade2", "pns_blade2", "pns_blade0"], ["pns_plume2", "pns_plume0", "pns_plume2"])


@plant("fescue_blue_a", "Blue fescue", "פסטוקה כחולה", (.62, .62, .36), far="own")
def _(L):
    p = Plant("fol_silver", (0, 0, .02), (.30, .30, .34), .6, hmax=.36, wind=(.02, .5))
    for i in range((380, 200, 58)[L]):
        r = rnd("fes", i); d = hemi(i, 1, .02, 1); g = unit(d + UP * .22 + r.normal(size=3) * .10); q = r.uniform(.62, .86) * (1, 1.1, 1.15)[L]; b = d * [1, 1, 0] * r.uniform(0, .05); p.card(f"fes{i % 2}", b, g, roll(g, UP + d * .3, r.normal() * .9), q, (2, 1, 1)[L], r.uniform(.05, .6), tint=tint(r, .74, 1, .04), ph=r.random(), wide=(.8, .86, 1.7)[L])
    ground(p); occlude([p], .035, .45, .20); return p


# ------------------------------------------------------------------ wild
def drygrass(id, L, size, mix, nb):
    w, h = size; p = Plant("fol_straw", (0, 0, .05), (w / 2, w / 2, h * .8), .6, hmax=h, wind=(.02, 1.0))
    for i in range((44, 40, 34)[L]):
        r = rnd(id, 1, i); a = i * 2.39996; rr = w * .30 * math.sqrt((i + .5) / 44); b = np.array([math.cos(a), math.sin(a), 0]) * rr * r.uniform(.6, 1.1); e = r.uniform(.05, .55); d = unit(np.array([math.cos(a), math.sin(a), 0]) * e + UP + r.normal(size=3) * .10); p.card(mix[i % len(mix)], b, d, roll(d, UP, r.normal() * 1.2), r.uniform(.72, 1.05) * h / .62 * (1, 1.05, 1.05)[L], (3, 2, 1)[L], r.uniform(.1, .7), tint=tint(r, .74, 1, .05), ph=r.random(), wide=(.8, .95, 1.2)[L])
    for i in range((nb, nb // 3, 14)[L]):
        r = rnd(id, 2, i); a = r.uniform(0, 6.283); rr = w * .36 * math.sqrt(r.random()); b = np.array([math.cos(a), math.sin(a), 0]) * rr; a += r.normal() * .8; e = r.uniform(.05, .65); H = np.array([math.cos(a), math.sin(a), 0]); d = unit(H * e + UP); l = r.uniform(.22, .52) * h / .62; p.ribbon("reed2", curve(b, d, l, H * .5 - UP * r.uniform(.2, 1.5), (4, 2, 1)[L], .04, r), r.uniform(.003, .0055) * (1, 1.8, 3)[L], UP, np.array([1.0, .82, .60]) * r.uniform(.62, 1), r.random(), roll=r.normal())
    for i in range((9, 8, 7)[L]):
        r = rnd(id, 3, i); a = i * 2.39996 + .7; b = np.array([math.cos(a), math.sin(a), 0]) * w * .22 * math.sqrt((i + .5) / 9); d = unit(np.array([math.cos(a), math.sin(a), 0]) * r.uniform(0, .25) + UP); p.card(f"oat{i % 2}", b, d, perp(d, r), r.uniform(.85, 1.08) * h / .72, (4, 2, 1)[L], r.uniform(.1, .5), tint=tint(r, .82, 1, .04), ph=r.random())
    ground(p); occlude([p], .06, .45, .22); return p


@plant("grass_dry_a", "Dry wild grass", "עשב בר יבש", (.85, .85, .72), far="own")
def _(L): return drygrass("ga", L, (.85, .72), ["dry0", "dry1", "dry2"], 150)


@plant("grass_dry_b", "Dry wild grass, green at the base", "עשב בר יבש, בסיס ירוק", (.7, .7, .55), far="own")
def _(L): return drygrass("gb", L, (.70, .55), ["dry1", "pns_blade0", "dry1", "dry2"], 150)


@plant("reeds_a", "Reeds", "קנה", (1.6, 1.4, 2.9), far=dict(body=False), fill=.8)
def _(L):
    p = Plant("fol_grass", (0, 0, .9), (.75, .65, 1.6), .5, hmax=2.8, wind=(.0, 1.0)); n = (24, 21)[L]
    for i in range(n):
        r = rnd("reed", i); u, v = seq(i, 4); a = 2 * math.pi * v; b = np.array([math.cos(a) * .48, math.sin(a) * .42, 0]) * math.sqrt(u); lean = unit(b * .35 + UP + r.normal(size=3) * .045); l = r.uniform(1.9, 2.45) * (1 - .12 * u); s = curve(b, lean, l, r.normal(size=3) * [.10, .10, 0], (7, 4)[L], .01, r); ph = r.random(); p.tube("cane", s, [.0085, .0065, .0035], (5, 3)[L], tint=(.95, .95, .72), ph=ph, rep=1.6); a0 = r.uniform(0, 6.283); m = (10, 8)[L]
        for j in range(m):
            t = .22 + .76 * (j + r.uniform(-.2, .2)) / m; q, d = along(s, t); a = a0 + (j % 2) * math.pi + r.normal() * .45; H = np.array([math.cos(a), math.sin(a), 0]); g = unit(H * .55 + d); ll = r.uniform(.34, .55) * (1 - .30 * abs(t - .55)); p.ribbon(("reed0", "reed2")[j % 2], curve(q, g, ll, H * .5 - UP * r.uniform(.9, 1.9), (4, 2)[L], .02, r), r.uniform(.024, .034) * (1, 1.6)[L], UP, tint(r, .70, 1, .07) * (np.array([1, .93, .72]) if t < .4 and r.random() < .6 else 1), ph, fold=.2 if L == 0 else 0, roll=r.normal() * .5)
        if i % 3 != 2:
            q, d = along(s, 1)
            for k in range((2, 1)[L]): p.card(f"reed_plume{i % 2}", q - d * .02, d, rot(d, k * 1.6 + a0) @ perp(d, r), r.uniform(.85, 1.1), (3, 2)[L], .25, tint=tint(r, .82, 1, .04), ph=ph)
    occlude([p], .10, .40, .20); return p


# ------------------------------------------------------------------ lawn, ground cover
def lawn(p, n, scale, wide, th, tn, key="lawn"):
    """n tufts, each a narrow tent of two cards that lean against each other: from every side one looks at a front face, whose normal points up (single upright cards show half of their backs, dark in renderers that flip normals); th = lean of the cards"""
    for i in range(n):
        r = rnd(key, i); u, v = seq(i, 1); a = r.uniform(0, 6.283); f = np.array([math.cos(a), math.sin(a), 0]); s = np.array([-f[1], f[0], 0]) * r.uniform(-.32, .32); q = r.uniform(*scale); c = np.array(tint(r, *tn)); ph = r.random()
        for k, g in enumerate((f, -f)): p.card(f"lawn{(i + k) % 3}", np.array([u - .5, v - .5, -.004]) + g * .058 * q * th, unit(UP + s - g * th), g + UP * .2, q, 1, tint=np.minimum(1, c * r.uniform(.94, 1.06)), ph=ph, ao=None, wide=wide)
    m = p.mesh()
    for P, C in zip(m.P, m.C): C[:, 3] = .42 + .58 * smoothstep(.0, .055, P[:, 2])
    return p


@plant("lawn_tuft_a", "Lawn patch (3D blades)", "משטח דשא", (1.0, 1.0, .07))
def _(L): return lawn(Plant("fol_green", (0, 0, -3), (3, 3, 3), .8, hmax=.07, wind=(0, .12)), (700, 225)[L], ((.74, 1.05), (.94, 1.28))[L], (1, 1.3)[L], (.20, .28)[L], (.50, .82, .07))


@plant("groundcover_a", "Ground cover, 1 m patch", "צמח כיסוי, משטח 1 מ׳", (1.0, 1.0, .16))
def _(L):
    p = Plant("fol_green", (0, 0, -1.2), (1.1, 1.1, 1.35), .5, hmax=.16, wind=(0, .15)); H = lambda x, y: .055 + .035 * math.sin(x * 9 + 1) * math.sin(y * 8 + 2) + .025 * math.sin(x * 17 + y * 13)
    for i in range((210, 80)[L]):
        r = rnd("gc", 1, i); u, v = seq(i, 1); x, y = (u - .5) * .93, (v - .5) * .93; z = max(.018, H(x, y) * r.uniform(.6, 1.15)); ax = unit(UP + r.normal(size=3) * .28 + np.array([x, y, 0]) * .55); p.dome(f"gcv{i % 3}", (x, y, z), ax, r.uniform(.095, .125) * (1, 1.35)[L], r.uniform(.15, .55), (7, 5)[L], tint=tint(r, .54, .84, .08), ph=r.random(), a0=r.uniform(0, 6))
    for i in range((190, 50)[L]):
        r = rnd("gc", 2, i); u, v = seq(i, 4); x, y = (u - .5) * .95, (v - .5) * .95; a = r.uniform(0, 6.283); d = unit([math.cos(a) * .8 + x * .6, math.sin(a) * .8 + y * .6, r.uniform(.4, 1.3)]); p.card(f"rnd{i % 3}", (x, y, H(x, y) * .5), d, UP + r.normal(size=3) * .3, r.uniform(.34, .52) * (1, 1.4)[L], (2, 1)[L], r.uniform(0, .5), tint=tint(r, .72, 1, .08), ph=r.random())
    occlude([p], .03, .5, .22, ground=-.01); return p


# ------------------------------------------------------------------ bougainvillea
@plant("bougainvillea_a", "Bougainvillea, magenta", "בוגנוויליאה", (1.8, 1.7, 1.4))
def _(L):
    p = Plant("fol_pink", (0, 0, .40), (.88, .84, 1.0), .55, hmax=1.4, wind=(.02, .55)); B = lobes("bou", 1.55, 1.45, 1.05, 7, (.26, .40)); big = (1, 1.2)[L]
    for i, (P, nn, _) in enumerate(on_lobes(B, (330, 270)[L], 1, -.30)):
        r = rnd("bou", 1, i); deep = i % 100 < 30; low = P[2] < .35; leaf = deep or r.random() < (.62 if low else .24); g = unit(nn + UP * .45 + r.normal(size=3) * .35); q = r.uniform(.85, 1.15) * big; T = P * (r.uniform(.60, .86) if deep else 1) + nn * r.uniform(-.02, .06); p.card(f"bou_leaf{i % 2}" if leaf else f"bou_bract{i % 3}", T - g * q * .15, g, roll(g, nn + UP * .3, r.normal() * .5), q, (2, 1)[L], r.uniform(0, .5), fold=.22 if L == 0 else 0, tint=tint(r, .72, 1, .05), ph=r.random(), out=unit(p.outward(T) * .5 + nn * .8))
    C = []
    for i in range(11): r = rnd("bou", 0, i); a = 2 * math.pi * (i + r.uniform(-.3, .3)) / 11; e = r.uniform(.25, .80) * (1 if i % 3 else .35); H = np.array([math.cos(a), math.sin(a) * .95, 0]); C.append(curve(H * .04, unit(H * e + UP * 1.1), r.uniform(1.05, 1.32), H * r.uniform(.35, .65) - UP * r.uniform(.5, 1.0), 10, .06, r))
    for i, c in enumerate(C): p.tube("bark_wood", c[::(2, 5)[L]], [.011, .006, .0022], (4, 3)[L], tint=(.85, .78, .72), ph=i * .37, rep=.9)
    for i in range((230, 170)[L]):      # flowering shoots
        r = rnd("bou", 2, i); c = C[i % 11]; t = .26 + .74 * ((i // 11 + r.random()) / ((230, 170)[L] / 11)) ** .8; q, d = along(c, min(t, 1)); s = perp(d, r); s = unit(s + UP * .35); g = unit(d * r.uniform(.4, 1.0) + s * r.uniform(.4, .9)); q = q + s * r.uniform(0, .03); z = r.uniform(.62, .95) * (1.12 - .35 * t) * big; p.card(f"bou_bract{i % 3}" if r.random() < .84 else f"bou_leaf{i % 2}", q, g, roll(g, UP * .6 + p.outward(q[None])[0], r.normal() * .5), z, (2, 1)[L], r.uniform(0, .6), tint=tint(r, .76, 1, .05), ph=r.random())
    ground(p); occlude([p], .07, .5, .17); return p


# ------------------------------------------------------------------ trailing plants for planter edges: origin = top outer edge of the planter, wall face y = 0, plant hangs towards +y
@plant("ivy_trail_a", "Ivy, hanging over a planter edge (1 m)", "קיסוס נשפך, 1 מ׳", (1.15, .5, .9), origin="top outer edge of the planter; hangs down on +y", stretch="x")
def _(L):
    p = Plant("fol_green", (0, -.25, -.30), (.9, .42, .75), .5, hmax=1, wind=(0, 0)); big = (1, 1.15)[L]; sw = lambda z: float(np.clip(.04 + .45 * max(0, -z), 0, .4))
    for i in range((46, 32)[L]):
        r = rnd("ivy", 1, i); u, v = seq(i, 1); b = np.array([(u - .5) * 1.02, -.34 + .30 * v, .035 + .05 * r.random()]); d = unit([r.normal() * .45, .7, r.uniform(-.26, .02)]); p.card(f"ivy{i % 2}", b, d, UP + r.normal(size=3) * .14, r.uniform(.62, .85) * big, (2, 1)[L], r.uniform(.0, .5), fold=.15 if L == 0 else 0, tint=tint(r, .68, 1, .07), ph=r.random(), wind=.05, out=unit(UP + np.array([0, .3, 0])))
    for i in range((30, 22)[L]):
        r = rnd("ivy", 2, i); u, v = seq(i, 2); b = np.array([(u - .5) * 1.0, -.10 - .05 * v, .035 + .03 * r.random()]); d = unit([r.normal() * .2, 1, .25]); p.card(f"ivy{i % 2}", b, d, UP, r.uniform(.85, 1.05) * (1, 1.2)[L], (4, 3)[L], r.uniform(1.5, 1.9), tint=tint(r, .72, 1, .07), ph=r.random(), wind=.10, out=unit([0, .8, .6]))
    for i in range((84, 60)[L]):
        r = rnd("ivy", 3, i); u, v = seq(i, 3); dr = .50 + .22 * math.sin(u * 9.5 + .6) + .10 * math.sin(u * 23); z = -v * dr * .85; b = np.array([(u - .5) * 1.0, .035 + .035 * r.random(), .02 + z]); d = unit([r.normal() * .22, .10, -1]); p.card(f"ivy{i % 2}", b, d, np.array([r.normal() * .25, 1, .35]), r.uniform(.66, .95) * big, (2, 1)[L], r.uniform(-.15, .25), fold=.15 if L == 0 else 0, tint=tint(r, .66, 1, .07), ph=r.random(), wind=sw(z - .15), out=unit([r.normal() * .1, 1, .35]))
    for i in range((40, 30)[L]):
        r = rnd("ivy", 4, i); u, v = seq(i, 5); dr = .50 + .22 * math.sin(u * 9.5 + .6) + .10 * math.sin(u * 23); b = np.array([(u - .5) * 1.0, .04 + .03 * r.random(), -.05 - dr * .45 * (1 + .35 * v)]); d = unit([r.normal() * .10, .03, -1]); p.card(f"ivy_strand{i % 2}", b, d, np.array([r.normal() * .4, 1, .1]), r.uniform(.72, 1.0) * (1, 1.1)[L], (3, 1)[L], r.uniform(-.1, .12), tint=tint(r, .74, 1, .07), ph=r.random(), wind=sw(b[2] - .25), out=unit([0, 1, .3]), wide=(1, 1.4)[L])
    occlude([p], .045, .5, .20, ground=-9); return p


@plant("dichondra_trail_a", "Silver dichondra, hanging (1 m)", "דיכונדרה כסופה נשפכת, 1 מ׳", (1.1, .4, 1.0), origin="top outer edge of the planter; hangs down on +y", stretch="x")
def _(L):
    p = Plant("fol_silver", (0, -.2, -.35), (.9, .35, .85), .5, hmax=1, wind=(0, 0)); sw = lambda z: float(np.clip(.04 + .55 * max(0, -z), 0, .5))
    for i in range((60, 22)[L]):
        r = rnd("dic", 1, i); u, v = seq(i, 1); b = np.array([(u - .5) * 1.02, -.30 + .20 * v, .02 + .03 * r.random()]); d = unit([r.normal() * .6, .8, r.uniform(-.06, .06)]); p.card(f"dic{i % 2}", b, d, UP + np.array([0, .25, 0]) + r.normal(size=3) * .12, r.uniform(.40, .62), (2, 1)[L], .3, tint=tint(r, .52, .74, .04), ph=r.random(), wind=.04, wide=(1.25, 2)[L], out=UP)
    dr = lambda u: .60 + .24 * math.sin(u * 8.2 + 2.1) + .12 * math.sin(u * 21); X = []
    for i in range((104, 60)[L]):      # strands that come over the edge
        r = rnd("dic", 2, i); u, v = seq(i, 2); x = (u - .5) * 1.0; X.append(u); l = min(.60, dr(u) * (.55 + .50 * v)) * (.92 + .08 * v); o = .022 + .045 * r.random(); w = r.normal() * .05; K = np.array([(0, -.105, .020), (w * .1, -.04, .038 + o * .3), (w * .2, .008 + o * .5, .030 + o * .2), (w * .3, .016 + o, -.035), (w * .4, .014 + o * .8, -.12), (w, .010 + o * .5, -l)]) + [x, 0, 0]
        d = np.r_[0, np.cumsum(np.linalg.norm(np.diff(K, axis=0), axis=1))]; m = (8, 4)[L]; q = np.linspace(0, d[-1], m + 1); Q = np.stack([np.interp(q, d, K[:, j]) for j in range(3)], 1); p.ribbon(f"dic{i % 2}", Q, r.uniform(.066, .084) * (1, 1.6)[L], unit([0, .7, .7]), tint(r, .52, .74, .04), r.random(), wind=np.repeat(np.clip(.05 + .35 * np.maximum(0, -Q[:, 2]), 0, .45), 2), out=unit([0, .9, .5]))
    for i in range((78, 42)[L]):       # second layer: makes the long tails, tops hidden behind the first
        r = rnd("dic", 3, i); u = X[i % len(X)] + r.normal() * .012; l = dr(u); z = -.05 - max(.10, l - .48) * r.random() ** .7; p.card(f"dic{(i + 1) % 2}", ((u - .5) * 1.0, .016 + .022 * r.random(), z), unit([r.normal() * .07, .02, -1]), np.array([r.normal() * .5, 1, .1]), r.uniform(.80, 1.12) * min(1, (l + .06) / .5), (2, 1)[L], r.uniform(-.08, .08), tint=tint(r, .46, .70, .04), ph=r.random(), wind=sw(z - .3), out=unit([0, 1, .3]), wide=(1.1, 1.7)[L])
    occlude([p], .045, .5, .24, ground=-9); return p


# ------------------------------------------------------------------ distance level of plants that do not use the photographed views (lod2.py)
def topiary_far(_):
    R = .735; c = np.array([0, 0, .70]); p = Plant("fol_green", c, (R, R, R), .55, hmax=1.45); n, m = 12, 5
    for j in range(m):
        t0, t1 = math.pi * (.04 if j == 0 else j / m), math.pi * min(.93, (j + 1) / m)
        for i in range(n):
            a0, a1 = 2 * math.pi * (i + .5 * (j % 2)) / n, 2 * math.pi * (i + 1 + .5 * (j % 2)) / n; q = np.array([(math.sin(t) * math.cos(a), math.sin(t) * math.sin(a), math.cos(t)) for t, a in ((t1, a0), (t1, a1), (t0, a1), (t0, a0))]); P4 = c + q * R; P4[:, 2] = np.maximum(P4[:, 2], 0); quad(p, "fill_box", P4, q, rnd("tf", i, j), .78 + .22 * float(np.clip(q[:, 2].mean() + .4, 0, 1)), (1, 1, 1))
    return p


def hedge_far(_):
    W, D, H = 1.0, .585, .89; p = Plant("fol_green", (0, 0, .5), (.5, .3, .45), .45, hmax=.9); f = lambda P, n, k: quad(p, "fill_box", np.array(P if np.cross(np.subtract(P[1], P[0]), np.subtract(P[2], P[0])) @ np.array(n) > 0 else P[::-1], float), np.tile(n, (4, 1)).astype(float), rnd("hf", *k), .74 if n[2] == 0 else 1.0, (1, 1, 1))
    for i in range(2):
        x0, x1 = -W / 2 + i * W / 2, -W / 2 + (i + 1) * W / 2; f([(x0, -D / 2, H), (x1, -D / 2, H), (x1, D / 2, H), (x0, D / 2, H)], (0, 0, 1), (i, 9))
        for j in range(2):
            for s in (-1, 1): f([(x0, s * D / 2, j * H / 2), (x1, s * D / 2, j * H / 2), (x1, s * D / 2, (j + 1) * H / 2), (x0, s * D / 2, (j + 1) * H / 2)], (0, s, 0), (i, j, s))
    for s in (-1, 1): f([(s * W / 2, -D / 2, 0), (s * W / 2, D / 2, 0), (s * W / 2, D / 2, H), (s * W / 2, -D / 2, H)], (s, 0, 0), (7, s))
    return p


def lawn_far(_):
    p = Plant("fol_green", (0, 0, -3), (3, 3, 3), .85, hmax=.07, wind=(0, .12)); lawn(p, 26, (1.1, 1.2), 2.1, 1.0, (.54, .82, .05), "lawnf")
    for i in range(4):       # closed base: the softly mottled, matt fig bark in the mean colour of LOD0 seen from above; grass or box pictures lying flat are too coarse, too glossy or let the soil through, fissured bark looks woven
        x, y = i % 2 * .5 - .5, i // 2 * .5 - .5; q = np.array([(0, 0), (1, 0), (1, 1), (0, 1)]); q = 1 - q if i in (1, 2) else q
        p.mesh().add(np.array([(x, y, .022), (x + .5, y, .022), (x + .5, y + .5, .022), (x, y + .5, .022)]), np.tile(UP, (4, 1)), uvmap("bark_fig", .03 + .94 * q[:, 0], .02 + .25 * i + .176 * q[:, 1]), (.266, .483, .11, .9), (0, 0), [(0, 1, 2), (0, 2, 3)])
    return p


def groundcover_far(_):
    p = Plant("fol_green", (0, 0, -1.2), (1.1, 1.1, 1.35), .6, hmax=.16, wind=(0, .15))
    for i in range(23): r = rnd("gcf", i); u, v = seq(i, 1); x, y = (u - .5) * .78, (v - .5) * .78; p.dome(f"gcv{i % 3}", (x, y, .09 + .03 * r.random()), unit(UP + r.normal(size=3) * .15 + np.array([x, y, 0]) * .7), .26, .4, 5, tint=tint(r, .54, .78, .06), ph=r.random(), a0=r.uniform(0, 6), ao=.82)
    return p


def trail_far(cell, strand, mat, drop, sz, wd, tn=(.70, .95), n=(8, 9, 5), k=3):
    def f(_):
        p = Plant(mat, (0, -.25, -.30), (.9, .42, .75), .6, hmax=1, wind=(0, 0))
        for i in range(n[0]): r = rnd("trf", cell, 1, i); p.card(f"{cell}{i % 2}", ((i + .5) / n[0] * 1.0 - .5, -.17, .055), unit([r.normal() * .1, 1, .12]), UP, sz * 1.15, k, 1.75, tint=tint(r, *tn, .05), ph=r.random(), wind=.1, wide=wd, ao=.8, out=unit([0, .8, .6]))
        for i in range(n[1]): r = rnd("trf", cell, 2, i); u, v = seq(i, 2); p.card(f"{strand}{i % 2}", ((i + .5) / n[1] - .5, .045 + .03 * (i % 2), -.04 - drop * .3 * v), unit([r.normal() * .05, .02, -1]), (0, 1, .1), drop * r.uniform(.8, 1.05), 1, tint=tint(r, *tn, .05), ph=r.random(), wind=.3, wide=wd, ao=.7, out=unit([0, 1, .3]))
        for i in range(n[2]): r = rnd("trf", cell, 3, i); p.card(f"{cell}{i % 2}", ((i + .5) / n[2] - .5, -.33, .05), unit([r.normal() * .3, 1, .1]), UP, sz * .8, 1, .2, tint=tint(r, *tn, .05), ph=r.random(), wind=.05, wide=wd * 1.4, ao=.8, out=UP)
        return p
    return f


for k, f in (("topiary_ball_a", topiary_far), ("hedge_module_a", hedge_far), ("lawn_tuft_a", lawn_far), ("groundcover_a", groundcover_far), ("ivy_trail_a", trail_far("ivy", "ivy", "fol_green", 1.55, 1.05, 1.25)), ("dichondra_trail_a", trail_far("dic", "dic", "fol_silver", 1.35, .72, 2.5, (.50, .70), (11, 24, 8), 2))): PLANTS[k]["far"] = f


# planting distance in metres for a closed bed (hint for the scatter scripts)
for k, v in dict(lavender_a=1.0, lavender_b=.55, salvia_a=1.0, rosemary_a=.75, shrub_yellow_a=.8, shrub_orange_a=.8, shrub_pink_a=.7, shrub_white_a=1.05, shrub_round_a=1.2, shrub_gold_a=.8, silver_shrub_a=.8, broadleaf_a=.85, scrub_a=1.2, topiary_ball_a=2.0, hedge_module_a=1.0, agapanthus_a=.8, phormium_a=1.1, pennisetum_a=1.0, pennisetum_b=1.0, fescue_blue_a=.45, grass_dry_a=.6, grass_dry_b=.5, reeds_a=1.1, lawn_tuft_a=1.0, groundcover_a=.95, bougainvillea_a=1.6, ivy_trail_a=1.0, dichondra_trail_a=1.0).items(): PLANTS[k]["spacing"] = v


def tune(id, lods):
    """colour of LOD1 / LOD2 matched to LOD0 in sun light; gain.json is measured by calibrate.py"""
    f = HERE / "gain.json"; g = json.loads(f.read_text()).get(id, {}) if f.exists() else {}
    for l in range(1, len(lods)):
        for m, a in lods[l].items():
            if m.startswith("fol_"): a[3][:, :3] = np.clip(a[3][:, :3] * np.array(g.get(str(l), (1, 1, 1))), 0, 1)


def build(ids=None, lod2=True):
    out = {}
    for id, d in PLANTS.items():
        if ids and id not in ids: continue
        P = [d["f"](L) for L in (0, 1)]; normalise_tint(P); lods = [merge([p]) for p in P]
        if lod2:
            try: from lod2 import far; lods.append(far(id, d, lods[0]))
            except (KeyError, FileNotFoundError) as e: print("  no LOD2 yet:", type(e).__name__, e)
        tune(id, lods); n = write_glb(OUT / f"{id}.glb", lods); t = [sum(len(a[5]) for a in L.values()) for L in lods]; A = np.concatenate([a[0] for a in lods[0].values()]); s = A.max(0) - A.min(0); out[id] = dict(lods=t, size=[round(float(v), 2) for v in s], lo=A.min(0).round(3).tolist(), hi=A.max(0).round(3).tolist(), kb=round(n / 1024)); print(id, t, "size", out[id]["size"], "z", round(float(A[:, 2].min()), 3), round(float(A[:, 2].max()), 3), out[id]["kb"], "kB", flush=True)
    return out


if __name__ == "__main__": build(sys.argv[1:])
