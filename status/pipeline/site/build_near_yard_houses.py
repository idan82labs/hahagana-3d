"""The houses of the building-materials yard next door and the old cemetery houses: shop, canopy, vaulted hall, office, store, container, prayer house, mausoleum, ruin.

Places and heights come from data/site/objects.json (survey, frame B); lengths along a wall (s) were read from the same pictures as the survey.
The ground of ground_model.py can lie higher or lower than the survey assumed: walls start 0.35 m below it, openings keep their place in the wall.
"""
from build_near_yard_lib import *
from build_near_yard_lib import _norm
import build_near_yard_data as D
from build_near_yard_fences import border

WHITE, OLD = "#f3f4f2", "#dddad1"


def cr2(a, b): return float(a[0] * b[1] - a[1] * b[0])
def part(h, i): return next(q for q in HOUSE[h]["parts"] if q["id"] == i)
def feats(h, *kinds): return [f for f in HOUSE[h]["features"] if f["kind"] in kinds]
def foot(w, s0, s1, t=0.0): q = w.xy(np.linspace(s0, s1, 9), t); return float(gz(q[:, 0], q[:, 1]).min()) - .35
def low(w, d=.35): return lambda s: gz(*w.xy(s, .15).T) - d


def fit(f, w, eave, z0s, top_gap=.22, t=0.0):
    """surveyed opening -> (s0, s1, z0, z1) on the present ground: keeps its share of the wall height, its size and a gap below the eaves"""
    s0, s1 = f["s"]; a, b = f["z"]; g = float(tz(*w.xy((s0 + s1) / 2, t + .2))); k = (eave - g) / (eave - z0s); c = g + ((a + b) / 2 - z0s) * k; h = min(b - a, eave - g - top_gap)
    if a <= z0s + .15: return s0, s1, g + .02, min(eave - top_gap, max(g + 1.95, b))
    z1 = min(c + h / 2, eave - top_gap); return s0, s1, z1 - h, z1


def inner_dark(p, w, s0, s1, z0, z1, d=1.6, floor="#4b4843"):
    """dark room behind an open door"""
    m = "yard_render"; g = lambda k: K(p, m, "#55524c", k, .28); w.quad(p, g(.55), s0 - .4, s1 + .4, z0, z1 + .1, -d); q = w.P
    s0, s1, z1 = s0 - .004, s1 + .004, z1 + .004      # behind a reveal of the same opening, never in its plane
    p.quad(g(.7), q(s0, 0, z0), q(s0, -d, z0), q(s0, -d, z1), q(s0, 0, z1)); p.quad(g(.7), q(s1, -d, z0), q(s1, 0, z0), q(s1, 0, z1), q(s1, -d, z1)); p.quad(g(.4), q(s0, 0, z1), q(s0, -d, z1), q(s1, -d, z1), q(s1, 0, z1)); p.quad(K(p, "yard_concrete", floor, 1, .4), q(s0, 0, z0), q(s1, 0, z0), q(s1, -d, z0), q(s0, -d, z0))


def ac_unit(p, x, y, z, rot, size=(.80, .30, .62), legs=.12):
    """outdoor unit: box, dark fan ring with guard, feet; the fan looks to local -y"""
    ca, sa = math.cos(math.radians(rot)), math.sin(math.radians(rot)); W, D, H = size; T = lambda a, b, c: np.array([x + a * ca - b * sa, y + a * sa + b * ca, z + c]); m = K(p, "yard_sheet", "#e4e4de", 1, 1); p.box((x, y, z + legs), size, m, rot, .02); s = -D / 2 - .004; r = H * .39; cx = -W * .12; n = 18; a = np.linspace(0, 2 * math.pi, n + 1)[:-1]
    ring = np.array([T(cx + r * math.cos(q), s, legs + H / 2 + r * math.sin(q)) for q in a]); nn = T(0, -1, 0) - T(0, 0, 0); p.tris(K(p, "yard_steel", "#23262a", 1, .55), ring, ring[:, :2], [[0, i, i + 1] for i in range(1, n - 1)], np.tile(nn, (n, 1)))
    for q in range(6): t = math.pi * q / 6; v = np.array([math.cos(t), math.sin(t)]) * r; p.beam(T(cx - v[0], s - .01, legs + H / 2 - v[1]), T(cx + v[0], s - .01, legs + H / 2 + v[1]), .008, .008, K(p, "yard_sheet", "#c9c9c3", 1, .9))
    for q in (-1, 1): p.box((*T(q * W * .36, 0, 0)[:2], z - .02), (.05, D + .06, legs + .03), K(p, "yard_steel", "#6d6f70"), rot)
    for q in range(5): p.beam(T(W * .5 + .004, -D * .4, legs + .1 + q * .1), T(W * .5 + .004, D * .4, legs + .1 + q * .1), .006, .03, K(p, "yard_sheet", "#a9aaa5", 1, .7))


def camera(p, w, s, z, yaw=20, t=.28):
    """small white CCTV camera on a bracket"""
    a, b = w.P(s, 0, z), w.P(s, t, z + .02); p.beam(a, b, .03, .03, K(p, "yard_sheet", "#dfe0dc")); d = math.radians(w.rot - 90 + yaw); v = np.array([math.cos(d), math.sin(d), -.25]); p.beam(b - v * .06, b + v * .16, .07, .07, K(p, "yard_sheet", "#ecece8")); p.beam(b + v * .16, b + v * .165, .05, .05, K(p, "yard_steel", "#15171a"))


# ---------------------------------------------------------------- shop, open shed, annex
def shop(k):
    H = "yard_shop"; a, b, c = part(H, "shop"), part(H, "open_shed"), part(H, "annex"); z0s = a["z0"]; zf, up = shed_plane(a); (W0, E0), (E1, W1) = a["roof"]["low_edge"], a["poly"][2:4]; zl, zh = a["roof"]["z_low"], a["roof"]["z_high"]
    r = k.part("site/yard_shop/roof"); front = WF(W0, E0); nw = WF(W1, W0); se = WF(E0, E1); L = front.L
    ribs(r, "yard_sheet", a["poly"], up, zf, WHITE, rows=2, segs=1, seed=1, dirt=.10, rust=.25)
    m = K(r, "yard_sheet", "#eceeec"); front.box(r, m, -.04, L + .02, .015, .05, zl - .27, zl + .035); r.beam((*nw.xy(-.05, .02), zh + .0), (*nw.xy(nw.L + .03, .02), zl - .02), .05, .17, m); r.beam((*se.xy(-.03, .02), zl - .02), (*se.xy(se.L, .02), zh), .05, .17, m)
    ridge = WF(E1, W1)                                                                                                                  # flashing over the ridge: old silver pieces, one wide new one at the SE end
    for i in range(7): s0 = ridge.L * i / 7; w = .62 if i == 6 else .30; q0, q1 = ridge.P(s0, -w, zh - .22 * w + .05), ridge.P(s0 + ridge.L / 7 + .03, -w, zh - .22 * w + .05); m = K(r, "yard_sheet", "#8fa1a8" if i == 6 else ("#c6cccd", "#dfe1e0", "#cfd4d5")[i % 3], 1); r.quad(m, ridge.P(s0, .06, zh + .058), ridge.P(s0 + ridge.L / 7 + .03, .06, zh + .058), q1, q0); r.quad(m, ridge.P(s0, .06, zh - .10), ridge.P(s0 + ridge.L / 7, .06, zh - .10), ridge.P(s0 + ridge.L / 7, .06, zh + .058), ridge.P(s0, .06, zh + .058))
    for q in feats(H, "sign"): front.box(r, K(r, "yard_sheet", q["colour"], .95), *q["s"], .05, .06, *q["z"])
    # NW gable: blue-grey render, grey repair round the window, pink box at the corner
    p = k.part("site/yard_shop/walls"); sb = 1.5; se_ = nw.L - sb; top = lambda s: zf(*nw.xy(s).T) - .02; win = fit(feats(H, "window")[0], nw, float(top(np.array([4.0]))[0]) + .2, z0s); base = "#b9c6cc"; g = float(gz(*nw.xy(4, .3)))
    skin(p, "yard_render", nw, 0, se_, low(nw), top, [win], ds=.26, dz=.28, c=weather("yard_render", base, 3, foot=.35, foot_h=.35, top=.18, patches=[(3.25, 6.3, g + .42, win[3] + .12, "#8d999f"), (4.95, 6.3, g + .1, g + .75, "#a4aeb3"), (.15, 1.9, g - .4, g + .42, "#d3d4cf"), (2.6, 3.3, g - .4, g + .25, "#cfd0ca")]))
    window(p, nw, *win, ("yard_render", "#8d999f"), "#4c3a2c", 2, .12, sill_c="#7d868b"); nw.box(p, K(p, "yard_sheet", "#5a4636"), win[0] - .06, win[1] + .06, .005, .05, win[3] + .01, win[3] + .20)
    nw.box(p, K(p, "yard_concrete", "#6b3630", 1, .7), .15, se_, 0, .05, foot(nw, 0, se_), g + .17, "oltr"); q = feats(H, "panel")[0]; nw.box(p, K(p, "yard_render", "#cf93a0"), q["s"][0] + .55, se_ + .015, 0, .035, g + .30, g + .92); nw.box(p, K(p, "yard_render", "#76828a"), q["s"][0] + .62, se_ - .05, 0, .03, g + .95, g + 1.25)
    d = K(p, "yard_sheet", "#e9ebea"); x = q["s"][0] - .15; nw.box(p, d, x, x + .05, 0, .05, g + .55, float(top(np.array([x]))[0]) - .05); nw.box(p, d, x, x + .65, 0, .04, g + .52, g + .56)                              # white pipe duct of the AC
    for s, z, w_, h_, cl in ((.35, 1.52, .26, .22, "#eef0ef"), (4.98, .78, .28, .24, "#eef0ef"), (.12, .92, .24, .34, "#d5d6d2")): nw.box(p, K(p, "yard_sheet", cl), s, s + w_, 0, .03 if h_ < .3 else .12, g + z, g + z + h_)
    s = 2.45; z = g + 2.1; nw.box(p, K(p, "yard_sheet", "#c9a13a"), s, s + .10, .0, .16, z, z + .06); p.cyl((*nw.xy(s + .05, .17), 0), .085, z - .16, z + .02, K(p, "yard_plastic", "#e6d9a8"), 10, "yard_plastic", "yard_plastic", .06)
    camera(p, nw, 5.35, float(top(np.array([5.35]))[0]) - .22, 30); camera(p, nw, 6.0, float(top(np.array([6.0]))[0]) - .30, -40)
    q = feats(H, "ac_unit")[0]; x, y = nw.xy(sum(q["s"]) / 2 - .1, -.95); ac_unit(k.part("site/yard_shop/roof"), x, y, float(zf(x, y)) + .03, front.rot)
    # front under the eaves: doors, windows, handrail, step
    fw = WF(front.xy(0, -sb), front.xy(L, -sb)); top = lambda s: zf(*fw.xy(s).T) - .02; ev = float(top(np.array([3.0]))[0]); D = [fit(q, fw, ev + .1, z0s) for q in feats(H, "opening")]; w2 = fit(feats(H, "window")[1], fw, ev + .1, z0s); w1 = (.55, 2.35, w2[2] + .1, w2[3] + .15); g = float(gz(*fw.xy(5, .3)))
    skin(p, "yard_render", fw, 0, L, low(fw), top, [*D, w1, w2], ds=.5, dz=.4, c=weather("yard_render", "#dedad0", 5, foot=.55, top=.35))
    for q in (w1, w2): window(p, fw, *q, ("yard_render", "#dedad0"), "#4c3a2c", 2, .1, glass="window_lit" if q is w2 else "window_dark")
    for i, q in enumerate(D):
        reveal(p, K(p, "yard_render", "#c9c4b9", .8, .6), fw, *q, .15, False); inner_dark(p, fw, *q); f = K(p, "yard_sheet", "#3d3a36")
        for a_, b_, lo, hi in ((q[0], q[0] + .06, q[2], q[3]), (q[1] - .06, q[1], q[2], q[3]), (q[0], q[1], q[3] - .06, q[3]), (*((q[0] + q[1]) / 2 + v for v in (-.03, .03)), q[2], q[3])): fw.box(p, f, a_, b_, -.12, -.06, lo, hi, "olrb")
        p.color = None; fw.quad(p, "window_dark", q[0] + .06, (q[0] + q[1]) / 2 - .03, q[2] + .05, q[3] - .06, -.09)
    fw.box(p, K(p, "yard_concrete", "#a39e94", .9), 2.6, 11.2, 0, 1.15, g - .4, g + .13, "olrt"); f = K(p, "yard_steel", "#1d1e20"); s = np.linspace(.3, 3.7, 4)
    for q in s: p.beam(fw.P(q, 1.2, g - .3), fw.P(q, 1.2, g + .95), .04, .04, f)
    for z in (.5, .95): p.beam(fw.P(.3, 1.2, g + z), fw.P(3.7, 1.2, g + z), .04, .04, f)
    # open shed: old sheets, sheeted back, open NW end with a white header
    zs, us = shed_plane(b); zs2 = lambda x, y: zs(x, y) - .0; ribs(r, "yard_sheet", b["poly"], us, zs2, OLD, rows=2, segs=2, seed=7, dirt=.24, old=.45, rust=.5, zones=((0, 3.4, "#e3e8ea"),)); N0, S0 = np.array(b["poly"][4]), np.array(b["poly"][0]); E2, E3 = np.array(b["poly"][2]), np.array(b["poly"][3]); end = WF(N0, S0); ne = WF(E3, N0); sew = WF(E2, E3); m = K(r, "yard_sheet", "#e3e2dc")
    ztop = lambda w, d=.06: (lambda s: zs(*w.xy(s).T) - d); t0, t1 = float(zs(*N0)), float(zs(*S0)); r.beam((*end.xy(-.05, .03), t0 - .12), (*end.xy(end.L, .03), t1 - .12), .03, .42, m); r.beam((*ne.xy(-.02, .02), t0 - .03), (*ne.xy(ne.L + .05, .02), t0 - .03), .03, .14, m)
    p = k.part("site/yard_shop/shed"); [corr(p, w_, 0, w_.L, low(w_), ztop(w_), c_, sd, i_, -.02 * i_, ao=1 - .45 * i_) for w_, c_, sd in ((ne, "#c9ccc8", 3), (sew, "#cfd2cf", 4)) for i_ in (0, 1)]
    back = WF(E1, W1); skin(p, "yard_render", back, 0, back.L, foot(back, 0, back.L), lambda s: zf(*back.xy(s).T) - .05, ds=1.5, dz=.8, c=weather("yard_render", "#a9aaa6", 8, foot=.6)); inn = WF(end.xy(0, -7.5), end.xy(end.L, -7.5)); skin(p, "yard_render", inn, 0, inn.L, foot(inn, 0, inn.L), lambda s: zs(*inn.xy(s).T) - .06, ds=1.2, dz=.8, c=K(p, "yard_render", "#6d6b66", .6, .35) and p.color)
    for s in np.linspace(0, inn.L, 14): p.beam(inn.P(s, .06, foot(inn, 0, 1) + .4), inn.P(s, .06, float(zs(*inn.xy(s))) - .3), .02, .02, K(p, "yard_rust", "#3e342c", 1, .5))
    for q in np.linspace(.3, 2.9, 7): p.beam(inn.P(0, .07, foot(inn, 0, 1) + .4 + q), inn.P(inn.L, .07, foot(inn, 0, 1) + .4 + q), .02, .02, K(p, "yard_rust", "#3e342c", 1, .5))
    f = "yard_rust"
    for s in (.08, end.L - .1): x = end.xy(s, -.06); p.box((*x, foot(end, 0, end.L)), (.10, .10, float(zs(*x)) - .1 - foot(end, 0, end.L)), K(p, f, "#5b4334"), end.rot)
    for t in (2.5, 5.0): p.beam(end.P(0, -t, float(zs(*end.xy(0, -t))) - .12), end.P(end.L, -t, float(zs(*end.xy(end.L, -t))) - .12), .08, .14, K(p, f, "#4f443b", 1, .5))
    # orange door leaves folded to the N corner
    o = np.array(HOUSE[H]["free"][0]["poly"], float).mean(0); gg = float(tz(*o)); z1 = float(zs(*N0)) - .25; m = K(p, "yard_sheet", "#e0561f"); leaf = WF(end.xy(-1.0, .95), end.xy(-.85, .05))
    for s in (.02, .47, .90): leaf.box(p, m, s - .025, s + .025, -.025, .025, gg + .1, z1 - .15)
    for z in (gg + .12, gg + .95, z1 - .2): leaf.box(p, m, 0, .92, -.02, .02, z, z + .05)
    for s in np.linspace(.12, .8, 6): leaf.box(p, m, s - .008, s + .008, -.008, .008, gg + .12, z1 - .2, "oilr")
    n = 26; A = np.linspace(0, 2 * math.pi, n + 1); Z = np.linspace(0, 1, 7); aa, zz = np.meshgrid(A, Z, indexing="ij"); q = 1 + .22 * np.sin(aa * 7 + 1) * (1 - .35 * zz); rx, ry = (.46 - .24 * zz) * q, (.24 - .13 * zz) * q; c0 = end.xy(-.02, .30); u, v = end.d, end.n; P = np.stack([c0[0] + np.cos(aa) * rx * u[0] + np.sin(aa) * ry * v[0], c0[1] + np.cos(aa) * rx * u[1] + np.sin(aa) * ry * v[1], gg - .02 + zz * (z1 - gg + .05)], -1); s = np.sin(aa * 7 + 1); C = lin("#9f4c30") * (1 + .35 * s * .5 + .15 * (fbm(aa * 2, zz * 5, 4) - .5))[..., None]; grid(p, "yard_fabric", P, np.stack([aa * .4, zz * 2.6], -1), np.concatenate([np.clip(C / .84, 0, 1), (.75 + .25 * s)[..., None]], -1))
    p.beam(end.P(-.32, .62, gg - .1), end.P(-.28, .12, z1 + .1), .03, .03, K(p, "yard_sheet", "#d9d9d4")); p.beam(end.P(.52, .42, gg - .1), end.P(.40, .1, z1), .05, .05, K(p, f, "#2f2a26"))
    # annex, flue
    za, ua = shed_plane(c); ribs(r, "yard_sheet", c["poly"], front.d, za, "#ecedea", rows=1, segs=2, seed=11, dirt=.16); (A0, A1), A2, A3 = c["roof"]["low_edge"], c["poly"][2], c["poly"][3]; af = WF(A0, A1); zl2 = c["roof"]["z_low"]; af.box(r, K(r, "yard_sheet", "#eceeec"), -.02, af.L + .03, .01, .05, zl2 - .22, zl2 + .03); r.beam((*A1, zl2 - .02), (*A2, float(za(*A2)) - .02), .05, .15, K(r, "yard_sheet", "#e4e5e2"))
    p = k.part("site/yard_shop/walls"); aw = WF(fw.xy(L), af.xy(af.L, -1.35)); top = lambda s: za(*aw.xy(s).T) - .02; q = feats(H, "window_rows")[0]; ev = float(top(np.array([1.0]))[0]); W = [fit({"s": (s, s + 1.05), "z": q["z"]}, aw, ev + .1, z0s) for s in (.25, 1.45)]; skin(p, "yard_render", aw, 0, aw.L, low(aw), top, W, ds=.5, dz=.4, c=weather("yard_render", "#e3e0d8", 15, foot=.5))
    for w_ in W: window(p, aw, *w_, ("yard_render", "#e3e0d8"), "#eeeeea", 2, .09)
    skin(p, "yard_render", se, sb - .02, se.L, lambda s: za(*se.xy(s).T) - .12, lambda s: zf(*se.xy(s).T) - .04, ds=.8, dz=.5, c=weather("yard_render", "#dedad0", 18, foot=.2, top=.35), zg=-9)     # gable of the shop over the lower annex
    aw = WF(aw.xy(aw.L), A2); skin(p, "yard_render", aw, 0, aw.L, low(aw), lambda s: za(*aw.xy(s).T) - .02, ds=.6, dz=.45, c=weather("yard_render", "#d6d3ca", 16, foot=.6)); aw = WF(A2, A3); skin(p, "yard_render", aw, 0, aw.L, low(aw), lambda s: za(*aw.xy(s).T) - .02, ds=.8, dz=.6, c=weather("yard_render", "#c9c6bd", 17, foot=.6))
    for q in HOUSE[H]["roof_details"]: x, y = q["p"]; z = float(zs(x, y)); r.cyl((x, y), .055, z - .1, z + q["h"] * .75, K(r, "yard_galv", "#aeb3b4"), 10); r.cyl((x, y), .10, z + q["h"] * .75 + .04, z + q["h"] * .75 + .12, K(r, "yard_sheet", "#e8e8e4"), 10, "yard_sheet", "yard_sheet", .03)
    # ray tracing
    x = k.part("site/yard_shop/rt", rt="proxy"); C = lambda h: col("yard_render", h); x.color = C("#c4d0d4"); g = foot(fw, 0, L); solid(x, [nw.xy(0), nw.xy(se_), fw.xy(L), E1], g, lambda X, Y: zf(X, Y) - .03, "yard_render", "yard_render", C("#c4d0d4"), C(WHITE))
    q0, q1, q2, q3 = [np.r_[q, float(zf(*q)) + .02] for q in (W0, E0, E1, W1)]; x.quad("yard_sheet", q0, q1, q2, q3, color=C(WHITE)); x.quad("yard_sheet", q3, q2, q1, q0, color=C("#b9bab8")); front.box(x, K(x, "yard_sheet", "#eceeec"), 0, L, .0, .04, zl - .25, zl + .03, "oilrb")
    solid(x, [S0, E1, E2, E3, N0], g - .2, lambda X, Y: zs(X, Y) + .01, "yard_sheet", "yard_sheet", C("#c9ccc8"), C(OLD)); solid(x, c["poly"], g, lambda X, Y: za(X, Y) + .01, "yard_render", "yard_sheet", C("#dedad0"), C("#ecedea"))
    for w_, q in ((nw, win), (fw, w1), (fw, w2), *((fw, q) for q in D)): x.color = None; w_.quad(x, "window_lit" if q is w2 else "window_dark", *q, .03)


# ---------------------------------------------------------------- open canopy with the board stacks
def curtain(p, c, z0, z1, rot, seed=0, w=.52, d=.24, colour="#985740"):
    """heavy tarpaulin gathered to a bundle and tied at a third of its height"""
    n = 34; A = np.linspace(0, 2 * math.pi, n + 1); Z = np.r_[0, .06, .14, .22, .27, .31, .36, .5, .66, .82, .94, 1]; aa, zz = np.meshgrid(A, Z, indexing="ij"); tie = np.exp(-((zz - .28) / .10) ** 2); wd = (1.05 - .30 * zz) * (1 - .52 * tie); f = np.sin(aa * 9 + 1.5 * np.sin(zz * 5 + seed)) * .5 + .5 * np.sin(aa * 5 + seed * 2 + zz * 2.0); q = 1 + .20 * f; rx, ry = w * wd * q, d * (1.5 - .75 * zz) * (1 - .45 * tie) * q
    ca, sa = math.cos(math.radians(rot)), math.sin(math.radians(rot)); lx, ly = np.cos(aa) * rx + .10 * (1 - zz) * math.sin(seed), np.sin(aa) * ry; P = np.stack([c[0] + lx * ca - ly * sa, c[1] + lx * sa + ly * ca, z0 + zz * (z1 - z0)], -1); P[-1] = P[0]; b = lin(colour) * (.82 + .30 * f + .25 * (fbm(aa * 1.5, zz * 6, seed) - .5))[..., None]; b = mix(b, lin("#5d2a18"), .55 * np.exp(-zz / .05)); b = mix(b, lin("#cfa08a"), .38 * ss(.45, .85, fbm(aa, zz * 3, seed + 2)))
    grid(p, "yard_fabric", P, np.stack([aa * w, zz * (z1 - z0)], -1), np.concatenate([np.clip(b / .84, 0, 1), np.clip(.62 + .38 * f, .25, 1)[..., None]], -1), flip=True); a = np.linspace(0, 2 * math.pi, 13); zt = z0 + .28 * (z1 - z0); p.color = col("yard_fabric", "#d8cdb8"); p.tube([(c[0] + math.cos(q) * w * .52 * ca - math.sin(q) * d * .78 * sa, c[1] + math.cos(q) * w * .52 * sa + math.sin(q) * d * .78 * ca, zt) for q in a[:-1]], .013, "yard_fabric", 5, closed=True)


def canopy(k):
    H = "yard_canopy"; a = part(H, "canopy"); zf, up = shed_plane(a); A, Bq = a["roof"]["low_edge"]; f = WF(A, Bq); C2, D2 = np.array(a["poly"][2]), np.array(a["poly"][3]); zl, zh = a["roof"]["z_low"], a["roof"]["z_high"]; L = f.L; r = k.part("site/yard_canopy/roof"); ribs(r, "yard_sheet", a["poly"], up, zf, "#f1f2f1", rows=1, segs=3, seed=21, dirt=.17, rust=.2, h=.045, pitch=.247, cut=(.56, .10, .24, .10), per=4)
    g = K(r, "yard_sheet", "#dfe3e4"); f.box(r, g, -.06, L + .06, .15, .165, zl - .20, zl + .015, "oilrt"); f.box(r, g, -.06, L + .06, -.02, .15, zl - .20, zl - .185, "ob"); f.box(r, g, -.06, L + .06, -.02, -.005, zl - .20, zl - .01, "oi"); f.quad(r, K(r, "yard_sheet", "#6f7274", 1, .5), -.06, L + .06, zl - .15, zl - .149, .02)
    for s in (-.06, L + .06): f.box(r, g, s - .006, s + .006, -.02, .165, zl - .20, zl + .015)
    r.quad(K(r, "yard_sheet", "#77797a", 1, .45), f.P(-.05, .15, zl - .12), f.P(L + .05, .15, zl - .12), f.P(L + .05, 0, zl - .12), f.P(-.05, 0, zl - .12))
    for s in np.arange(1.3, L, 2.72): f.box(r, K(r, "yard_sheet", "#e9ebea"), s - .02, s + .02, -.35, .17, zl + .045, zl + .06); f.box(r, g, s - .02, s + .02, .165, .172, zl - .20, zl + .06, "olr")
    ne, sw = WF(D2, A), WF(Bq, C2); m = K(r, "yard_sheet", "#e6e8e7")
    for w, s0, s1 in ((ne, 0, ne.L), (sw, 0, sw.L)): z = [float(zf(*w.xy(q))) for q in (s0, s1)]; r.beam((*w.xy(s0, .02), z[0] - .03), (*w.xy(s1, .02), z[1] - .03), .035, .17, m)
    p = k.part("site/yard_canopy/frame"); st = K(p, "yard_steel", "#46474a"); tb = -2.35; S = np.linspace(.35, L - .35, 5); zb = lambda t: float(zf(*f.xy(5, t))) - .06; back = WF(D2, C2)
    for s in S: x = f.xy(s, tb); g0 = float(gz(*x)); p.box((*x, g0 - .4), (.12, .12, zb(tb) - .22 - g0 + .4), st, f.rot); p.box((*x, g0 - .05), (.24, .24, .07), K(p, "yard_steel", "#3a3530"), f.rot); p.beam(f.P(s, .0, zb(0) - .06), f.P(s, -3.95, zb(-3.95) - .06), .08, .14, st)
    p.beam(f.P(.1, tb, zb(tb) - .24), f.P(L - .1, tb, zb(tb) - .24), .10, .18, st)
    for t in (-.12, -2.6, -3.7): p.beam(f.P(0, t, zb(t) - .0), f.P(L, t, zb(t) - .0), .05, .10, st)
    p = k.part("site/yard_canopy/walls"); bz = lambda s: gz(*back.xy(s, .2).T) - .35; zt = float(part("yard_hall", "hall")["roof"]["z_eave"]); lou = [(11.2 - .62, 11.2 + .62), (17.95 - .62, 17.95 + .62)]; g0 = float(gz(*back.xy(11, .2))); lz = (zl - 1.35, zl - .28); skin(p, "yard_concrete", back, 0, back.L, bz, zt - .2, [(*q, *lz) for q in lou], ds=.8, dz=.6, c=weather("yard_concrete", "#a19d94", 23, foot=.4, top=.45, patches=[(2.4, 5.2, g0 + .3, g0 + 2.0, "#b3b0a8"), (13.0, 15.6, g0 - 1, g0 + 1.4, "#8f8c85")]))
    e = float((np.array(part("yard_hall", "hall")["poly"][0]) - back.a) @ back.d) + .3; rv = WF(back.xy(e, -.16), back.xy(0, -.16)); skin(p, "yard_concrete", rv, 0, rv.L, low(rv), zt - .2, ds=.8, dz=.6, c=weather("yard_concrete", "#a6a298", 24, foot=.5, top=.5)); back.box(p, K(p, "yard_concrete", "#9c988f"), 0, e, -.16, 0, float(bz(np.array([.0]))[0]), zt - .2, "lt")
    for q in lou:
        reveal(p, K(p, "yard_concrete", "#7a776f", 1, .5), back, *q, *lz, .10); back.quad(p, K(p, "yard_steel", "#17181a", 1, .4), *q, *lz, -.10)
        for z in np.arange(lz[0] + .05, lz[1] - .03, .105): p.quad(K(p, "yard_steel", "#34363a", 1, .7), back.P(q[0], -.01, z), back.P(q[1], -.01, z), back.P(q[1], -.085, z + .085), back.P(q[0], -.085, z + .085))
    for w, s0, s1, seed in ((ne, .05, ne.L - 1.25, 25), (sw, 1.25, sw.L - .05, 26)):
        sheet_wall(p, "yard_sheet", w, s0, s1, low(w), lambda s, w=w: zf(*w.xy(s).T) - .05, "#cfd6d8" if seed == 25 else "#e3e6e6", seed=seed, both=True, rust=.4, inner="#c2c8c9"); g0 = float(gz(*w.xy(1.5)))
        for z in (g0 + .25, g0 + 1.35, g0 + 2.5): p.beam(w.P(s0, -.05, z), w.P(s1, -.05, z), .05, .07, K(p, "yard_steel", "#3d3e40"))
        for s in (s0 + .04, (s0 + s1) / 2, s1 - .04): p.beam(w.P(s, -.07, g0 - .3), w.P(s, -.07, zl - .1), .06, .06, K(p, "yard_steel", "#3d3e40"))
    for i, q in enumerate(HOUSE[H]["free"][:2]): c = np.array(q["poly"], float).mean(0); curtain(k.part("site/yard_canopy/curtains"), c, float(tz(*c)) - .02, zl - .12, f.rot + (8 if i else -6), i + 1.0)
    c = np.array(HOUSE[H]["free"][0]["poly"], float).mean(0); p = k.part("site/yard_canopy/frame"); g0 = float(tz(*c))
    for i in range(9): u = f.xy(-.35 - .06 * i, .0 - .14 * (i % 4)); p.beam((*u, g0 - .05), (*(u + np.array([.05 * (i % 3), .16 + .04 * i])), g0 + 1.3 + .45 * rnd(i, 3)), .035, .05, K(p, "yard_wood", ("#a98f6c", "#8f8372", "#6d5f50")[i % 3], 1))             # laths leaning at the corner
    x = k.part("site/yard_canopy/rt", rt="proxy"); C = lambda h: col("yard_sheet", h); z = lambda q, d=.0: np.r_[q, float(zf(*q)) + d]; Q = [z(np.array(q), .02) for q in (A, Bq, C2, D2)]; x.quad("yard_sheet", *Q, color=C("#f1f2f1")); x.quad("yard_sheet", *Q[::-1], color=C("#9b9c9a")); f.box(x, K(x, "yard_sheet", "#dfe3e4"), 0, L, .0, .15, zl - .2, zl, "oblr"); back.quad(x, K(x, "yard_concrete", "#a19d94"), 0, back.L, foot(back, 0, back.L), zt, .01)
    for w, s0, s1 in ((ne, .05, ne.L - 1.25), (sw, 1.25, sw.L - .05)): w.box(x, K(x, "yard_sheet", "#cfd6d8"), s0, s1, -.03, .03, foot(w, 0, w.L), zl, "oilr")


# ---------------------------------------------------------------- vaulted hall
PROFILE = ([0, .7, 1.4, 2.5, 3.2, 4.0, 5.9, 7.2, 20], [0, .36, .80, 1.80, 2.22, 2.45, 2.88, 2.95, 2.95])                                      # metres from the eaves -> height above them (survey, from the N corner of the gable)


def vault(a):
    """surface function S(u, v): u 0..1 from the NW to the SE eaves, v 0..1 from the bowed NE edge to the SW gable"""
    from scipy.interpolate import PchipInterpolator
    P = np.array(a["poly"], float); ze = a["roof"]["z_eave"]; f = PchipInterpolator(*PROFILE); g = _norm(P[3] - P[0]); g = np.array([-g[1], g[0]]); ne = curve([P[0], P[6], P[5] - g * .75, P[4] - g * .55, P[3]], 8); w = Path2(ne); nwl, sel = (P[0], P[1]), (P[3], P[2])

    def S(u, v, lumps=True):
        u, v = np.broadcast_arrays(np.asarray(u, float), np.asarray(v, float)); A = w.at(u * w.L); Bq = P[1] + (P[2] - P[1]) * u[..., None]; xy = A + (Bq - A) * v[..., None]; W = np.hypot(*(P[0] - P[3])) * (1 - v) + np.hypot(*(P[1] - P[2])) * v; d = np.minimum(u, 1 - u) * W; z = ze + f(d); z = z + .3 * ss(.75, 1, v) * np.exp(-d / 1.5)
        if lumps: L = v * 20; z = z + ss(0, .05, u) * ss(0, .05, 1 - u) * (.10 * (fbm(L * .45, d * .6 + (u > .5) * 30, 31) - .5) + .055 * (vn(L * 1.7, d * 1.5 + (u > .5) * 30, 33) - .5) + .02 * (vn(L * 3.4, d * 3.1, 35) - .5))
        return np.concatenate([xy, z[..., None]], -1)
    return S, w


def hall(k):
    H = "yard_hall"; a = part(H, "hall"); P = np.array(a["poly"], float); ze = a["roof"]["z_eave"]; S, w = vault(a); r = k.part("site/yard_hall/vault"); U = np.r_[np.linspace(0, .5, 21) ** 1.12 * .5 ** -.12]; U = np.r_[U, 1 - U[-2::-1]]; V = np.linspace(0, 1, 43); u, v = np.meshgrid(U, V, indexing="ij"); X = S(u, v); W = 13.2 + 2.9 * v; d = np.minimum(u, 1 - u) * W; L = v * 20
    st = vn(L * 2.6, d * .22 + (u > .5) * 9, 41); n = fbm(L * .5, d * .5 + (u > .5) * 9, 42); c = mix(np.broadcast_to(lin("#efeee9"), X.shape), lin("#b4b1a8"), np.clip(.62 * ss(4.6, .6, d) * ss(.30, .85, st) + .30 * ss(.5, .8, n) + .16 * np.exp(-((d - 3.5) / .28) ** 2), 0, 1)); c = mix(c, lin("#8d897e"), np.clip(.5 * np.exp(-d / .22) + .35 * np.exp(-L / .25) + .3 * np.exp(-(20 - L) / .3), 0, .8)); c = mix(c, lin("#cdb79f"), .20 * ss(.62, .85, fbm(L * .8, d * .8, 44)))
    grid(r, "yard_spray", X, np.stack([d + (u > .5) * 40, L], -1), np.concatenate([np.clip(c / MATS["yard_spray"]["_avg"], 0, 1), np.ones(u.shape + (1,))], -1))
    # edges: lumpy rim at both ends, grey concrete beam along the eaves
    for v0, sg in ((0, 1), (1, -1)): E = S(U, v0); lo = E - np.array([0, 0, .16]); q = np.stack([E, lo], 1); grid(r, "yard_spray", q, np.stack([np.repeat(U[:, None] * 14, 2, 1), q[..., 2]], -1), K(r, "yard_spray", "#a9a69c", 1, .8) and r.color, flip=sg > 0)
    p = k.part("site/yard_hall/walls"); nwb, seb = WF(P[0], P[1]), WF(P[2], P[3])
    for q in (nwb, seb):
        skin(p, "yard_concrete", q, -.1, q.L + .1, ze - .28, ze + .06, t=.22, ds=.4, dz=.17, c=weather("yard_concrete", "#a49f93", 51, foot=0, top=.55, top_h=.2, top_c="#5b574c"), zg=-9); p.quad(K(p, "yard_concrete", "#8f8a7e", 1, .9), q.P(-.1, .22, ze + .06), q.P(q.L + .1, .22, ze + .06), q.P(q.L + .1, -.15, ze + .10), q.P(-.1, -.15, ze + .10)); p.quad(K(p, "yard_concrete", "#77736a", 1, .5), q.P(q.L + .1, .22, ze - .28), q.P(-.1, .22, ze - .28), q.P(-.1, 0, ze - .28), q.P(q.L + .1, 0, ze - .28))
        q.box(p, K(p, "yard_concrete", "#908b80"), -.1, -.099, 0, .22, ze - .28, ze + .06, "l"); q.box(p, K(p, "yard_concrete", "#908b80"), q.L + .1, q.L + .101, 0, .22, ze - .28, ze + .06, "r")
    skin(p, "yard_render", seb, 0, seb.L, low(seb), ze - .2, ds=.8, dz=.5, c=weather("yard_render", "#b9b5aa", 52, foot=.6, top=.6))
    gate = feats(H, "gate")[0]; ne, sw = WF(P[3], P[0]), WF(P[1], P[2]); arch = lambda w_, v0: (lambda s: S(1 - np.asarray(s) / w_.L if v0 == 0 else np.asarray(s) / w_.L, v0, False)[..., 2] - .10); gq = fit(gate, ne, ze, a["z0"], .5); skin(p, "yard_render", ne, 0, ne.L, low(ne), arch(ne, 0), [gq], ds=.5, dz=.5, c=weather("yard_render", "#c3c4c0", 53, foot=.5, top=.5, top_h=1.0)); inner_dark(p, ne, *gq, 3.0); reveal(p, K(p, "yard_steel", "#5a4a3e", 1, .6), ne, *gq, .2, False)
    ne.box(p, K(p, "yard_steel", "#5a3a30"), gq[0] - 1.9, gq[1] + .1, .02, .12, gq[3] + .05, gq[3] + .2); ne.box(p, K(p, "yard_sheet", "#a9b0b2"), gq[0] - 1.85, gq[0] + .3, .04, .09, gq[2] + .06, gq[3] + .06); skin(p, "yard_render", sw, 0, sw.L, low(sw), arch(sw, 1), ds=.6, dz=.6, c=weather("yard_render", "#b5b1a6", 54, foot=.3, top=.7, top_h=1.2))
    s = np.linspace(0, 1, 33); E = S(1 - s, 0, False); Q = np.stack([np.c_[ne.xy(s * ne.L, .0), E[:, 2] - .14], E - np.array([0, 0, .14])], 1); grid(p, "yard_render", Q, Q[..., :2], K(p, "yard_render", "#8f8b81", 1, .45) and p.color, flip=True)
    # bent vents, banner sheet without print
    from scipy.spatial import cKDTree
    uu, vv = np.meshgrid(np.linspace(.1, .9, 161), np.linspace(0, 1, 161), indexing="ij"); G = S(uu, vv); T = cKDTree(G[..., :2].reshape(-1, 2)); zat = lambda q: G.reshape(-1, 3)[T.query(q)[1], 2]
    for i, q in enumerate(HOUSE[H]["roof_details"]):
        if q["kind"] == "roof_vent":
            x, y = q["p"]; z = float(zat(np.array([x, y]))); d = np.array([-.35, .94]) if i % 3 else np.array([-.6, .8]); h = q["h"]; pts = [(x, y, z - .05), (x, y, z + h * .55), (x + d[0] * .05, y + d[1] * .05, z + h * .85), (x + d[0] * .16, y + d[1] * .16, z + h * .98), (x + d[0] * .30, y + d[1] * .30, z + h * .92)]; r.color = col("yard_galv", "#9ea19f"); r.tube(pts, .06, "yard_galv", 8, caps=False); r.tris(K(r, "yard_steel", "#1c1d1f", 1, .4), np.array(pts[-1]) + .056 * np.array([[-d[1] * math.cos(t), d[0] * math.cos(t), math.sin(t)] for t in np.arange(8) * math.pi / 4]), np.zeros((8, 2)), [[0, j, j + 1] for j in range(1, 7)], np.tile(np.r_[d, 0], (8, 1))); r.cyl((x, y), .11, z - .06, z + .035, K(r, "yard_spray", "#cfccc3"), 8, "yard_spray", r1=.075)
        elif q["kind"] == "banner":
            b = np.array(q["poly"], float); s, t = np.meshgrid(np.linspace(0, 1, 15), np.linspace(0, 1, 11), indexing="ij"); s4, t4 = s[..., None], t[..., None]; XY = (b[0] * (1 - s4) + b[1] * s4) * (1 - t4) + (b[3] * (1 - s4) + b[2] * s4) * t4; Z = zat(XY) + .035 + .012 * vn(s * 9, t * 7, 3); c = mix(np.broadcast_to(lin("#cfdbe2"), XY.shape[:2] + (3,)), lin("#9fb4c2"), .5 * ss(.35, .8, fbm(s * 3, t * 2, 61))); c = mix(c, lin("#7f9bb0"), .75 * ((t > .72) & (t < .9) & (s > .45) & (s < .92))); grid(r, "yard_film", np.concatenate([XY, Z[..., None]], -1), np.stack([s * 3.4, t * 2.4], -1), np.concatenate([c / .94, np.ones(s.shape + (1,))], -1), flip=cr2(b[1] - b[0], b[3] - b[0]) > 0); r.color = col("yard_fabric", "#8a8f92")
            for e in (XY[0], XY[-1], XY[:, 0], XY[:, -1]): i_ = np.arange(0, len(e), 2); r.tube(np.c_[e, zat(e) + .05][i_], .010, "yard_fabric", 4, caps=False)
    # blue-grey lean-to roof on a red-brown frame in front of the NE gable
    q = next(f for f in HOUSE[H]["free"] if f["kind"] == "canopy"); b = np.array(q["poly"], float); g = float(gz(*b.mean(0))); zc = max(q["z"] + q["h"], g + 2.6); hi = WF(b[1], b[2]); vdir = _norm((b[1] + b[2]) / 2 - (b[0] + b[3]) / 2); zz = lambda x, y: zc - .30 * np.clip(((np.asarray(x) - b[1][0]) * -vdir[0] + (np.asarray(y) - b[1][1]) * -vdir[1]) / 3.4, 0, 1.4); p = k.part("site/yard_hall/lean_to"); ribs(p, "yard_sheet", b, vdir, zz, "#b3c3cd", rows=1, segs=3, seed=61, dirt=.25, rust=.4); m = K(p, "yard_rust", "#6a3428")
    for x, y in (b[0], b[3], b[1]): g = float(gz(x, y)); p.box((x, y, g - .4), (.09, .09, float(zz(x, y)) - .05 - g + .4), m, hi.rot)
    for i, j in ((0, 1), (1, 2), (2, 3), (3, 0)): p.beam((*b[i], float(zz(*b[i])) - .09), (*b[j], float(zz(*b[j])) - .09), .07, .12, m)
    for t in (.33, .66): p.beam((*(b[0] + (b[3] - b[0]) * t), float(zz(*b[0])) - .07), (*(b[1] + (b[2] - b[1]) * t), float(zz(*b[1])) - .07), .05, .08, m)
    p.beam((*b[0], float(zz(*b[0])) - 1.2), (*(b[0] + (b[1] - b[0]) * .4), float(zz(*b[0])) - .12), .06, .06, m)
    for i in range(7): x = b[1] + (b[0] - b[1]) * (.12 + .07 * i); g = float(gz(*x)); p.beam((*x, g - .05), (*(x + np.array([.55, .10 + .05 * i])), g + 2.1 + .5 * rnd(i, 1)), .04, .10, K(p, "yard_wood", ("#8f7a60", "#a58d6d", "#6f6152")[i % 3]))
    x = k.part("site/yard_hall/rt", rt="proxy"); us = np.r_[0, .055, .12, .2, .3, .5]; us = np.r_[us, 1 - us[-2::-1]]; uu, vv = np.meshgrid(us, [0, .5, 1], indexing="ij"); Q = S(uu, vv, False); c = col("yard_spray", "#e9e7e1"); grid(x, "yard_spray", Q, Q[..., :2], c); g = foot(nwb, 0, nwb.L)
    for w_, v0 in ((ne, 0), (sw, 1)):
        o = us[::-1] if v0 == 0 else us; e = S(o, v0, False); lo = np.c_[w_.xy((1 - o if v0 == 0 else o) * w_.L), np.full(len(o), g)]; q_ = np.stack([lo, np.c_[lo[:, :2], e[:, 2]]], 1); grid(x, "yard_render", q_, q_[..., :2], col("yard_render", "#bfbcb2"), N=np.r_[w_.n, 0])
    for w_ in (nwb, seb): w_.quad(x, K(x, "yard_concrete", "#b0aca1"), 0, w_.L, g, ze, .02)
    x.color = None; ne.quad(x, "window_dark", *gq, .03); q0 = [np.r_[q, float(zz(*q)) + .03] for q in b]; o = 1 if cr2(b[1] - b[0], b[2] - b[0]) > 0 else -1; x.quad("yard_sheet", *q0[::o], color=col("yard_sheet", "#b3c3cd")); x.quad("yard_sheet", *q0[::-o], color=col("yard_sheet", "#7f8b92"))


# ---------------------------------------------------------------- office block with the billboards
def billboard(p, w, z0, z1, zf, posts, front="plain", strut=1.6, foot_t=0.0, rust=(), fields=(4, 2), back="#c9ced0", thick=.10, post=.13, near=False):
    """advertising board without print: front of weathered sheets 1.25 m wide in a steel frame between two posts, framed sheets at the back, black posts with raking struts behind; near = seen from a few metres"""
    L = w.L; boards(p, w, 0, L, z0, z1, thick / 2, 1, "#d3d4ce", 301 + int(L * 10), ds=.0625 if near else .125, rows=14 if near else 11, screws=near); t = thick / 2 + .012; bl = K(p, "yard_steel", "#1f2022")
    for q in ((0, L, z1 - .05, z1), (0, L, z0, z0 + .05), (0, .05, z0 + .05, z1 - .05), (L - .05, L, z0 + .05, z1 - .05)): w.box(p, K(p, "yard_steel", "#3a3b3c"), q[0], q[1], thick / 2, t + .004, q[2], q[3], "olrtb")      # angle profile round the sheets
    for s0 in (-.12, L + .03): x = w.xy(s0 + .045, 0); w.box(p, K(p, "yard_steel", "#262729"), s0, s0 + .09, -.045, .055, float(zf(*x)) - .10, z1 + .12, "oilrt")                                                  # the two posts that hold it
    if front == "words":                                                                                                               # layout of the real board, without its words: frame on the right half, pale field on the left, line below
        H = z1 - z0; m = K(p, "yard_sheet", "#2a2b2d"); a, b, lo, hi = L * .50, L * .93, z0 + H * .38, z1 - H * .10
        for q in ((a, b, hi - .08, hi), (a, b, lo, lo + .08), (a, a + .08, lo, hi), (b - .08, b, lo, hi)): w.quad(p, m, *q, t)
        w.quad(p, K(p, "yard_sheet", "#d9c39a"), L * .08, L * .46, lo, hi, t); w.quad(p, K(p, "yard_sheet", "#4a4b4e"), L * .08, L * .93, z0 + H * .16, z0 + H * .25, t)
    nx, nz = fields; dx, dz = L / nx, (z1 - z0) / nz
    for i in range(nx):
        for j in range(nz): c = "#80543a" if (i, j) in rust else back; q = K(p, "yard_sheet", c, 1 + .10 * (rnd(i, j, 5) - .5), .95); w.box(p, q, i * dx + .012, (i + 1) * dx - .012, -thick / 2, -thick / 2 + .02, z0 + j * dz + .012, z0 + (j + 1) * dz - .012, "i")
    p.quad(K(p, "yard_steel", "#2b2c2e"), w.P(L, -thick / 2 + .025, z0), w.P(0, -thick / 2 + .025, z0), w.P(0, -thick / 2 + .025, z1), w.P(L, -thick / 2 + .025, z1)); bl = K(p, "yard_steel", "#1f2022")
    for s in np.linspace(0, L, nx + 1): w.box(p, bl, s - .025, s + .025, -thick / 2 - .05, -thick / 2 + .01, z0 - .02, z1 + .02)
    for z in np.linspace(z0, z1, nz + 1): w.box(p, bl, 0, L, -thick / 2 - .05, -thick / 2 + .01, z - .025, z + .025)
    for s0, s1 in ((-.03, 0), (L, L + .03)): w.box(p, bl, s0, s1, -thick / 2, thick / 2 + .01, z0, z1)
    w.box(p, bl, -.03, L + .03, -thick / 2, thick / 2 + .01, z1, z1 + .03); w.box(p, bl, -.03, L + .03, -thick / 2, thick / 2 + .01, z0 - .03, z0)
    for s in posts:
        x = w.xy(s, -thick / 2 - .12); g = zf(*x); p.beam((*x, g - .05), (*x, z1 + .06), post, post, bl); st = strut(x) if callable(strut) else strut; y = w.xy(s, -thick / 2 - .12 - st)
        if st: p.beam((*y, zf(*y) - .02), (*x, z0 + (z1 - z0) * .62), .06, .06, bl); post > .11 and p.beam((*w.xy(s, -thick / 2 - .12 - st * .55), zf(*w.xy(s, -thick / 2 - .5)) + (z1 - z0) * .33 + .25), (*x, z0 - .1), .05, .05, bl)


def office(k):
    H = "yard_office"; R, St, Up, Le = (part(H, i) for i in ("rounded", "strip", "upper", "lean_to")); p = k.part("site/yard_office/walls"); r = k.part("site/yard_office/roofs"); B0, STAIN = "#d9d2c3", "#a9a69d"; wc = ("yard_render", B0)
    # rounded single-storey part
    q = np.array(R["poly"], float); zt = R["z1"]; w = WF(q[0], q[1]); win = feats(H, "window")[0]; g = float(tz(*w.xy(.8, .4))); wq = list(fit(win, w, zt, R["z0"], .3)); wx = [(wq[0], wq[1], wq[2], wq[3])]; f = weather("yard_render", B0, 71, foot=.5, top=.55, top_h=.9, streak=.8, var=.14, patches=[(.1, .32, -9, 9, "#c3bcae")]); skin(p, "yard_render", w, 0, w.L, low(w), zt, wx, ds=.3, dz=.3, c=f)
    window(p, w, *wx[0], wc, "#f0f0ec", 1, .14, glass="window_lit"); z0, z1 = wx[0][2:]; m = K(p, "yard_sheet", "#f0f0ec")
    for s0, s1, a in ((wq[0] - .47, wq[0] - .02, 0), (wq[1] + .02, wq[1] + .47, 0)):                                                    # open shutters
        w.box(p, m, s0, s1, .012, .045, z0 - .02, z1 + .02)
        for z in np.arange(z0 + .08, z1 - .05, .09): w.box(p, K(p, "yard_sheet", "#d3d4d0", 1, .8), s0 + .05, s1 - .05, .045, .052, z, z + .05, "ot")
    pts = curve(np.vstack([q[1:8]]), 5); wall_curve(p, "yard_render", pts, lambda x, y: gz(x, y) - .35, zt, weather("yard_render", B0, 72, foot=.5, top=.55, top_h=1.0, streak=.8, var=.14), .24)
    sg = feats(H, "sign")[0]; ws = WF(sg["a"], sg["b"]); ws.box(p, K(p, "yard_sheet", "#e6e4dd"), *sg["s"], .03, .05, *sg["z"]); lm = feats(H, "lamp")[0]; wl = WF(lm["a"], lm["b"]); x = wl.P(sum(lm["s"]) / 2, .18, lm["z"][0] + .1); p.beam(wl.P(sum(lm["s"]) / 2, .0, lm["z"][1]), x, .03, .03, K(p, "yard_steel", "#1c1d1f")); p.box((*x[:2], x[2] - .12), (.17, .17, .22), K(p, "yard_steel", "#1c1d1f"), 20, .02)
    ring = np.vstack([q[:1], pts, q[8:]]); patch_flat(r, "yard_roof", ring, R["roof"]["z"], roof_dirt("yard_roof", "#d8cdbb", 73, edge=ring), .55); e = Path2(np.vstack([q[:1], pts])); top = np.stack([np.c_[e.p, np.full(len(e.p), zt)], np.c_[e.p + 0, np.full(len(e.p), zt)]], 1); T = _norm(np.gradient(e.p, axis=0)); top[:, 1, :2] -= np.stack([T[:, 1], -T[:, 0]], 1) * .16; grid(p, "yard_render", top, top[..., :2], K(p, "yard_render", "#c4bcad", 1, .95) and p.color, flip=False)
    lo = top[:, 1].copy(); lo[:, 2] = R["roof"]["z"]; q2 = np.stack([top[:, 1], lo], 1); grid(p, "yard_render", q2, q2[..., :2], K(p, "yard_render", "#a49d90", 1, .8) and p.color)
    r.box((*F.en2b(111.1, -58.2), R["roof"]["z"] + .03), (1.65, .9, .07), K(r, "yard_sheet", "#e9e8e2"), 24); r.box((*F.en2b(111.1, -58.2), R["roof"]["z"] + .10), (1.45, .75, .06), K(r, "yard_sheet", "#dcdad2"), 21); q = HOUSE[H]["roof_details"][0]; ac_unit(r, *q["p"], R["roof"]["z"] + .02, q["rot"] + 90, (.85, .35, .62))
    p.beam((*F.en2b(113.6, -57.9), zt - .1), (*F.en2b(112.7, -57.3), zt + .75), .05, .05, K(p, "yard_rust", "#5a4030")); p.box((*F.en2b(112.6, -57.2), zt + .68), (.34, .12, .24), K(p, "yard_steel", "#25272a"), 35)              # floodlight on an arm
    # strip along the road side: porch under a rounded slab, long wall
    q = np.array(St["poly"], float); zs, zr = St["z1"], St["roof"]["z"]; a, b, c = q[0], q[1], q[2]; wl = WF(b, c); wn = WF(a, b); g = float(tz(*wn.xy(1.8, .4))); po = feats(H, "porch")[0]; d_in = 2.2
    skin(p, "yard_render", wl, 0, wl.L, low(wl), zs, [(1.0, 1.9, g + .95, g + 1.75), (5.4, 6.3, g + 1.0, g + 1.7)], ds=.3, dz=.25, c=weather("yard_render", "#cfc8b9", 75, foot=.6, top=.6, top_h=.9, streak=.8, rust=[(3.1, zs - .3, 1.6, .5), (6.9, zs - .2, 1.9, .6)])); [window(p, wl, s0, s0 + .9, g + lo_, g + lo_ + h_, ("yard_render", "#cfc8b9"), "#5a5a58", 1, .1) for s0, lo_, h_ in ((1.0, .95, .8), (5.4, 1.0, .7))]
    we = WF(c, q[3]); skin(p, "yard_render", we, 0, we.L, low(we), zs, ds=.5, dz=.3, c=weather("yard_render", "#c6bfb0", 76, foot=.6, top=.5)); white = ("yard_render", "#eeece4"); s0, s1 = po["s"]; hd = min(po["z"][1], zs - .35)
    m = K(p, *white, .95, .8); wi = WF(wn.xy(s0, -d_in), wn.xy(s1, -d_in)); dr = (.25, 1.15, g, min(hd - .25, g + 2.05)); skin(p, "yard_render", wi, 0, wi.L, g - .2, zs - .1, [dr, (1.55, 2.3, dr[3] - .62, dr[3])], ds=.4, dz=.4, c=lambda s, z, h0, h1: np.concatenate([np.clip(lin("#eeece4") / .851 * (1 - .10 * np.exp(-h0 / .3))[..., None], 0, 1), np.full(s.shape + (1,), .55)], -1)); window(p, wi, 1.55, 2.3, dr[3] - .62, dr[3], white, "#ecece8", 1, .06); wi.box(p, K(p, "yard_sheet", "#6f6a62", 1, .6), dr[0] + .03, dr[1] - .03, -.08, -.03, dr[2], dr[3] - .03, "oilrt")
    for s, sd in ((s0, 1), (s1, -1)): x = [wn.P(s, 0, g - .2), wn.P(s, -d_in, g - .2), wn.P(s, -d_in, zs - .1), wn.P(s, 0, zs - .1)]; p.quad(K(p, *white, .92, .7), *(x if sd > 0 else x[::-1]))
    skin(p, "yard_render", wn, 0, s0, low(wn), zs, ds=.3, dz=.3, c=weather("yard_render", "#eeece4", 77, foot=.35, top=.25)); p.quad(K(p, "yard_concrete", "#bdb8ac", 1, .8), wn.P(0, .9, g + .06), wn.P(wn.L, .9, g + .06), wn.P(wn.L, -d_in, g + .06), wn.P(0, -d_in, g + .06)); wn.box(p, K(p, "yard_concrete", "#a9a498", 1, .8), 0, wn.L, .0, .9, g - .35, g + .06, "olr")
    px = F.en2b(111.0, -63.6); p.cyl(px, .15, g - .35, zs - .34, K(p, *white, 1, .9), 18); m = K(p, *white)
    slab = curve(np.array([wn.xy(-.15, -1.2), wn.xy(-.12, .35), wn.xy(.7, 1.05), wn.xy(2.2, 1.15), wn.xy(wn.L + .05, .75), wn.xy(wn.L + .35, -.2), wn.xy(wn.L + .25, -1.2)]), 5); sl = ccw([tuple(v) for v in slab] + [tuple(wn.xy(wn.L, -2.6)), tuple(wn.xy(0, -2.6))]); p.sides("yard_render", sl, zs - .34, zs, smooth_deg=40); p.flat("yard_render", sl, z=zs - .34, up=False, color=col("yard_render", "#dcd9d0", 1, .6)); patch_flat(r, "yard_roof", sl, zs, roof_dirt("yard_roof", "#e2dccf", 78, edge=sl), .5)
    q5 = np.vstack([q[1:4], q[4:], q[:1]]); patch_flat(r, "yard_roof", q5, zr, roof_dirt("yard_roof", "#dbd0be", 79, amt=.55, edge=q5), .55); wl.box(p, K(p, "yard_render", "#c3bcad"), 0, wl.L, -.14, .03, zs - .02, zs + .05)
    # two-storey block: stained render, one window with bars, brackets, thin roof edge
    q = np.array(Up["poly"], float); z0, z1, zr = Up["z0"], Up["z1"], Up["roof"]["z"]; W = [WF(q[i], q[(i + 1) % len(q)]) for i in range(len(q))]; wn, wsw, wsw2, wse = W[1], W[2], W[3], W[4]; win = feats(H, "window")[1]; o = (*win["s"], *win["z"]); wr = feats(H, "window_rows")[0]; hs = [(wr["s"][0], wr["s"][0] + wr["size"][0], *wr["z"]), (wr["s"][0] + wr["pitch"], wr["s"][0] + wr["pitch"] + wr["size"][0], *wr["z"])]
    st = dict(foot=.55, foot_h=.8, foot_c="#7f7a70", top=.85, top_h=1.5, streak=.9, var=.22, top_c="#56534d"); skin(p, "yard_render", wn, 0, wn.L, z0 - .5, z1, [o], ds=.28, dz=.28, c=weather("yard_render", "#c9c2b2", 81, patches=[(o[0] - .28, o[1] + .30, o[2] - .28, o[3] + .30, "#b7b09f")], **st), zg=z0 + .1); window(p, wn, *o, ("yard_render", "#b7b09f"), "#eceeec", 2, .10); wn.box(p, K(p, "yard_render", "#a39c8c"), o[0] - .35, o[1] + .35, 0, .09, o[3] + .16, o[3] + .23)
    for s in np.linspace(o[0] + .10, o[1] - .10, 6): p.beam(wn.P(s, .03, o[2]), wn.P(s, .03, o[3]), .014, .014, K(p, "yard_steel", "#d9dad6"))
    skin(p, "yard_render", wsw, 0, wsw.L, z0 - .5, z1, hs, ds=.36, dz=.34, c=weather("yard_render", "#c6bfb0", 82, rust=[(hs[0][0] + .1, hs[0][2], 1.0, .8), (hs[1][0] + .45, hs[1][2], 1.1, .8), (6.6, z1 - .4, 1.8, .6)], **st), zg=z0 + .1); [window(p, wsw, *h_, ("yard_render", "#b7b09f"), "#4a4038", 1, .12) for h_ in hs]
    for s in (1.1, 4.9, 7.0): wsw.box(p, K(p, "yard_rust", "#4b3a30"), s, s + .05, 0, .55, z1 - .75, z1 - .70); p.beam(wsw.P(s + .025, .02, z1 - 1.2), wsw.P(s + .025, .5, z1 - .74), .03, .03, K(p, "yard_rust", "#4b3a30"))
    for w_, sd in ((wsw2, 83), (wse, 84)): skin(p, "yard_render", w_, 0, w_.L, z0 - .5 if w_ is wsw2 else lambda s, w_=w_: gz(*w_.xy(s, .2).T) - .35, z1, ds=.5, dz=.4, c=weather("yard_render", "#bfb8a9", sd, **st), zg=z0 + .1 if w_ is wsw2 else None)
    for w_, sd, lo_ in ((W[0], 85, z0 - .5), (W[5], 86, 3.7)): skin(p, "yard_render", w_, 0, w_.L, lo_, z1, ds=.8, dz=.5, c=weather("yard_render", "#bdb6a7", sd, **st), zg=z0 + .1)
    ed = np.vstack([q[1:5]]); cc = [(*(wn.xy(-.02, .07)),), (*(wn.xy(wn.L + .05, .07)),), (*(wsw.xy(wsw.L, .07)),), (*(wsw2.xy(wsw2.L + .06, .07)),), (*(wse.xy(wse.L, .07)),), tuple(q[0])]; p.color = col("yard_render", "#b4ad9e", 1, .95); p.sides("yard_render", ccw(cc), z1 - .10, z1 + .04); p.flat("yard_render", cc, z=z1 - .10, up=False, color=col("yard_render", "#8d877b", 1, .5)); patch_flat(r, "yard_roof", cc, z1 + .04, roof_dirt("yard_roof", "#d9ccb6", 85, amt=.5, edge=cc), .6)
    for s in (.35, 2.0, 3.8): p.beam(wn.P(s, .10, z1 - .85), wn.P(s, .10, z1 + .35), .045, .045, K(p, "yard_rust", "#3b2d26"))
    # small upper room at the SE end
    q = np.array(Le["poly"], float); zl, ul = shed_plane(Le); ribs(r, "yard_sheet", q, ul, zl, "#e2e0d8", rows=1, segs=2, seed=87, dirt=.35, rust=.5); dr = feats(H, "door")[0]
    for i in range(4):
        w_ = WF(q[i], q[(i + 1) % 4]); ho = [(*dr["s"], *dr["z"])] if i == 3 else []; skin(p, "yard_render", w_, 0, w_.L, lambda s, w_=w_: gz(*w_.xy(s, .2).T) - .35, lambda s, w_=w_: zl(*w_.xy(s).T) - .02, ho, ds=.5, dz=.4, c=weather("yard_render", "#cbc4b5", 88 + i, foot=.5, top=.6), zg=None if i < 3 else zs)
        if ho: w_.quad(p, K(p, "yard_steel", "#17181a", 1, .4), *ho[0], -.12); reveal(p, K(p, "yard_render", "#b0a999", .8, .6), w_, *ho[0], .12)
    # billboards: two on the roof, one at the road corner
    bb = [f for f in HOUSE[H]["free"] if f["kind"] == "billboard"]; s = k.part("site/yard_office/billboards"); zr_ = lambda x, y: zr + .04; b = bb[0]; w_ = WF(b["a"], b["b"]); billboard(s, w_, *b["z"], zr_, (.4, 2.6, 5.0, 7.3), "words", 1.9, fields=(6, 2)); b = bb[1]; w_ = WF(b["a"], b["b"]); inside = lambda x, y: zr + .04; billboard(s, w_, *b["z"], inside, np.arange(.35, w_.L, 1.9)[:4], "plain", 1.7, rust=((7, 0), (7, 1)), fields=(8, 2))
    c = dict(D.CORNER_BOARD); v = np.array(F.bearing2b(152.0)) * D.INTO_YARD["board"]; c["a"], c["b"] = (np.array(F.en2b(*c[i])) + v for i in "ab"); bb[2] = c; w_ = WF(c["a"], c["b"]); g2 = lambda x, y: float(gz(x, y)); P = (.12, w_.L / 2, w_.L - .12)      # at the road corner: struts end 0.2 m before our fence
    from shapely.geometry import LineString, Point; line_ = LineString(border().p); billboard(s, w_, *c["z"], g2, P, "plain", lambda x: float(np.clip(line_.distance(Point(x)) - .22, .30, 2.0)), fields=(6, 3), back="#aebcc4", post=.09, near=True)
    for sg_ in P: x = w_.xy(sg_, -.17); s.box((*x, g2(*x) - .45), (.40, .40, .50), K(s, "yard_concrete", "#a8a398"), w_.rot)
    # ray tracing
    x = k.part("site/yard_office/rt", rt="proxy"); C = lambda h: col("yard_render", h); q = np.array(R["poly"], float); solid(x, q, foot(w, 0, 1), zt - .02, "yard_render", "yard_roof", C(B0), C("#d8cdbb")); solid(x, St["poly"], foot(w, 0, 1), zs - .04, "yard_render", "yard_roof", C("#cfc8b9"), C("#dbd0be")); solid(x, Up["poly"], z0 - .3, z1, "yard_render", "yard_roof", C("#b5afa1"), C("#d9ccb6")); solid(x, Le["poly"], foot(w, 0, 1), lambda X, Y: zl(X, Y) - .02, "yard_render", "yard_sheet", C("#cbc4b5"), C("#e2e0d8")); x.color = None; w.quad(x, "window_lit", *wx[0], .03); wn.quad(x, "window_dark", *o, .03); [wsw.quad(x, "window_dark", *h_, .03) for h_ in hs]
    for b, bk in zip(bb, ("#c9ced0", "#c9ced0", "#9fb4c2")): w_ = WF(b["a"], b["b"]); w_.box(x, K(x, "yard_sheet", "#eef0ee"), 0, w_.L, -.05, .05, *b["z"], "olrtb"); w_.box(x, K(x, "yard_sheet", bk), 0, w_.L, -.05, .05, *b["z"], "i")


# ---------------------------------------------------------------- metal store and its additions
def store(k):
    H = "yard_store"; a, b, c, d = (part(H, i) for i in ("store", "store_back", "box", "north_lean_to")); r = k.part("site/yard_store/roof"); p = k.part("site/yard_store/walls"); zf, up = shed_plane(a); (A, Bq) = a["roof"]["low_edge"]; ea = WF(A, Bq); L = ea.L; zl = a["roof"]["z_low"]; zh = a["roof"]["z_high"]
    ribs(r, "yard_sheet", a["poly"], up, zf, "#eeefeb", rows=2, segs=1, seed=101, dirt=.26, old=.35, rust=.6); zb, ub = shed_plane(b); ribs(r, "yard_sheet", b["poly"], ub, zb, "#e3e1da", rows=2, segs=1, seed=102, dirt=.45, old=.6, rust=.9, dirt_c="#7f7463")
    ea.box(r, K(r, "yard_sheet", "#6f7a80"), -.05, L + .05, -.02, .05, zl - .20, zl + .0); ri = WF(a["poly"][3], a["poly"][2]); rp = WF(a["poly"][2], a["poly"][3]); r.beam((*rp.xy(0), zh + .05), (*rp.xy(rp.L), zh + .05), .42, .02, K(r, "yard_sheet", "#dcdcd5"))
    for s in np.arange(.8, L, 1.55): w = .035 + .05 * rnd(s, 2); x = WF(b["roof"]["low_edge"][0], b["roof"]["low_edge"][1]); r.box((*x.xy(min(s, x.L - .3), .05 + .10 * rnd(s, 7)), zl - .06), (.5 + .5 * rnd(s, 1), .5, .03), K(r, "yard_rust", ("#7d5236", "#a88a6d", "#c9c4b8")[int(rnd(s, 4) * 3)]), x.rot + 8 * (rnd(s, 5) - .5))
    q = HOUSE[H]["roof_details"][0]; v = np.array(q["poly"], float); r.tris(K(r, "yard_film", "#5d5138", 1, 1), np.c_[v, [float(zf(*u)) + .045 for u in v]], v, [[0, 1, 2], [0, 2, 3]] if cr2(v[1] - v[0], v[2] - v[0]) > 0 else [[2, 1, 0], [3, 2, 0]], np.tile([0, 0, 1.0], (4, 1)))
    for t in (.33, .66): e0, e1 = v[0] + (v[1] - v[0]) * t, v[3] + (v[2] - v[3]) * t; r.beam((*e0, float(zf(*e0)) + .055), (*e1, float(zf(*e1)) + .055), .03, .03, K(r, "yard_sheet", "#b9b39f"))
    # front, 1.2 m behind the eaves
    sb = 1.2; f = WF(ea.xy(0, -sb), ea.xy(L, -sb)); gate = feats(H, "gate")[0]; top = lambda s: zf(*f.xy(s).T) - .05; go = fit(gate, f, zl, a["z0"], .3)
    zt = float(top(np.array([1.0]))[0])
    for s0, s1, z0 in ((0, go[0], None), (go[1], L, None), (go[0], go[1], go[3])): sheet_wall(p, "yard_sheet", f, s0, s1, low(f) if z0 is None else z0, top, "#bcc6cc", seed=103 + int(s0), pitch=.25, cut=(.62, .08, .22, .08), rust=.45, foot=.45, dz=(0, .10, .4, 1) if z0 is None else (0, 1), ao_top=.4)
    inner_dark(p, f, *go, 3.0); g = go[2]; rl = feats(H, "rail")[0]; rz = max(rl["z"][0], go[3] + .02); f.box(p, K(p, "yard_rust", "#3b2f2b"), *rl["s"], .03, .16, min(rz, zt - .28), min(rz + .16, zt - .1))
    m = K(p, "yard_sheet", "#ccd2d5"); f.box(p, m, go[0] - 2.35, go[0] + .05, .06, .11, g + .06, go[3] + .02); f.box(p, m, go[1] - .05, go[1] + 1.95, .06, .11, g + .06, go[3] + .02)                                 # door leaves pushed aside
    for s0, s1 in ((go[0] - 2.35, go[0] + .05), (go[1] - .05, go[1] + 1.95)):
        for q0, q1, lo_, hi_ in ((s0, s1, g + .06, g + .16), (s0, s1, go[3] - .08, go[3] + .02), (s0, s0 + .08, g + .06, go[3]), (s1 - .08, s1, g + .06, go[3])): f.box(p, K(p, "yard_sheet", "#aeb7bc"), q0, q1, .11, .125, lo_, hi_, "olrtb")
    ps = feats(H, "poster")[0]; z = min(go[3] - .25, ps["z"][1] + .2); s0 = go[1] + .75; f.box(p, K(p, "yard_sheet", "#e3c11f"), s0, s0 + .62, .125, .135, z - 1.35, z, "olrtb"); f.box(p, K(p, "yard_sheet", "#f1f0ea"), s0 + .02, s0 + .60, .135, .14, z - .32, z - .03, "o"); f.box(p, K(p, "yard_sheet", "#2b2a28"), s0 + .12, s0 + .5, .135, .14, z - .95, z - .62, "o"); f.box(p, K(p, "yard_sheet", "#8f7a1c"), s0 + .08, s0 + .54, .135, .14, z - 1.22, z - 1.08, "o")
    for i, (s, zz, w_, h_) in enumerate(((.18, .62, .21, .29), (.42, .55, .21, .29), (.2, 1.0, .21, .25), (-2.0, 1.3, .3, .2))): f.box(p, K(p, "yard_sheet", "#f0f0ec"), go[1] + s, go[1] + s + w_, .11, .13, z - zz - h_, z - zz, "olrtb")
    sr = feats(H, "shelf_rack")[0]; s0, s1 = sr["s"]; t0, t1 = .35, 1.05
    for s in (s0, (s0 + s1) / 2, s1):
        for t in (t0, t1): f.box(p, K(p, "yard_steel", "#8d9497"), s - .03, s + .03, t - .03, t + .03, g - .1, g + 2.15)
    for j, z in enumerate((.35, 1.15, 1.95)):
        f.box(p, K(p, "yard_steel", "#9aa1a4"), s0, s1, t0, t1, g + z - .06, g + z)
        for i in range(9): u = s0 + .05 + .12 * rnd(i, j); le = (s1 - s0) * (.55 + .4 * rnd(i, j, 2)); w_ = .10 + .08 * rnd(j, i); h_ = .05 + .16 * rnd(i, j, 5); tt = t0 + .02 + (i % 4) * .17; f.box(p, K(p, "yard_wood", ("#a88c66", "#8a5a3c", "#c9b48e", "#7e6a55", "#b7bcbd")[(i + 2 * j) % 5]), u, u + le, tt, tt + w_, g + z + (i // 4) * .10, g + z + (i // 4) * .10 + h_ * .8)
    # white bundles on trestles, blue frame trolley, sacks
    for q in HOUSE[H]["free"]:
        x, y = q["p"]; gg = float(tz(x, y)); ro = math.radians(q["rot"])
        if q["size"][1] > 3:
            ax = np.array([-math.sin(ro), math.cos(ro)]); cr = np.array([math.cos(ro), math.sin(ro)]); o = np.array([x, y])
            for s in (-1.9, -.7, .6, 1.8):
                for t in (-.38, .38): p.beam((*(o + ax * s + cr * t * 1.25), gg - .02), (*(o + ax * s + cr * t * .2), gg + .78), .035, .035, K(p, "yard_steel", "#3f7a5a"))
                p.beam((*(o + ax * s - cr * .5), gg + .78), (*(o + ax * s + cr * .5), gg + .78), .05, .05, K(p, "yard_steel", "#3f7a5a"))
            for i in range(4):
                le = 2.05 - .1 * i; off = .25 * (i - 1); path = [(*(o + ax * s + cr * ((i - 1.5) * .21 + .03 * math.sin(s * 2 + i))), gg + .92 + .10 * (i % 2) + .015 * math.sin(s * 3 + i) - .04 * (abs(s) > 1.9)) for s in np.linspace(-le + off, le + off, 11)]; p.color = col("yard_film", "#eceeee", .97); p.tube(path, .115, "yard_film", 9)
                for s in (-1.4, -.3, .9, 1.7): u = o + ax * (s + off) + cr * ((i - 1.5) * .21); p.beam((*(u - ax * .03), gg + .92 + .10 * (i % 2)), (*(u + ax * .03), gg + .92 + .10 * (i % 2)), .245, .245, K(p, "yard_film", "#9c8f8a"))
        else: heap(p, "yard_film", (x, y, gg - .05), .85, .7, 1.25, q["rot"], "#dfe5ea", 6, 18, 7, .3); heap(p, "yard_plastic", (x + .8, y - .7, gg - .04), .65, .5, .7, 30, "#3f74ad", 7, 14, 6, .3); heap(p, "yard_film", (x - .5, y + .9, gg - .04), .6, .5, .6, 70, "#c9d2da", 8, 14, 6, .3)
    s = 12.6; gg = float(tz(*f.xy(s, .7)))                                                                                               # welded steel trolley beside the door
    for a_, b_ in (((s, .3), (s, 1.1)), ((s + 1.0, .3), (s + 1.0, 1.1))):
        p.beam(f.P(*a_, gg), f.P(*a_, gg + 1.55), .05, .05, K(p, "yard_steel", "#2b2d30")); p.beam(f.P(*b_, gg), f.P(*b_, gg + .55), .05, .05, K(p, "yard_steel", "#2b2d30"))
    f.box(p, K(p, "yard_steel", "#34373b"), s, s + 1.0, .3, 1.1, gg + .45, gg + .55); f.box(p, K(p, "yard_steel", "#3a3e42"), s, s + 1.0, .27, .30, gg + .55, gg + 1.5); f.box(p, K(p, "yard_sheet", "#2f5f9a"), s - .05, s + 1.05, .35, 1.25, gg + .02, gg + .42); camera(p, f, .6, zt - .25, 10); camera(p, f, L - .4, zt - .3, -20)
    # end walls and rear
    for w_, zz, sd in ((WF(a["poly"][3], A), zf, 105), (WF(b["poly"][3], b["poly"][0]), zb, 106), (WF(b["poly"][2], b["poly"][3]), zb, 107)): corr(p, w_, 0, w_.L, low(w_), lambda s, w_=w_, zz=zz: zz(*w_.xy(s).T) - .05, "#b9c1c4", sd)
    V = [f.xy(L), *(np.array(v) for v in a["poly"][1:3]), np.array(b["poly"][2])]; [corr(p, w_, 0, w_.L, low(w_), lambda s, w_=w_, zz=zz: zz(*w_.xy(s).T) - .05, "#b9c1c4", sd) for w_, zz, sd in ((WF(V[0], V[1]), zf, 111), (WF(V[1], V[2]), zf, 112), (WF(V[2], V[3]), zb, 113))]
    # taller lean-to between store and hall: sheets above, open and dark below
    zc, uc = shed_plane(c); q = np.array(c["poly"], float); ribs(r, "yard_sheet", c["poly"], up, zc, "#f1f2ef", rows=2, segs=2, seed=108, dirt=.16, rust=.3); w = [WF(q[i], q[(i + 1) % 4]) for i in range(4)]
    for i in range(4):
        w_ = w[i]; tp = lambda s, w_=w_: zc(*w_.xy(s).T) - .04; r.beam((*w_.xy(0, .02), float(zc(*w_.xy(0))) - .02), (*w_.xy(w_.L, .02), float(zc(*w_.xy(w_.L))) - .02), .035, .16, K(r, "yard_sheet", "#e4e6e4"))
        if i == 0: g0 = float(tz(*w_.xy(w_.L / 2, .3))); sheet_wall(p, "yard_sheet", w_, 0, w_.L, max(g0 + 2.35, 1.0), tp, "#ccd6dc", seed=109, pitch=.25, rust=.2, foot=0, both=True, ao_top=.3); inner_dark(p, w_, .05, w_.L - .05, g0 + .02, max(g0 + 2.35, 1.0) + .05, 3.0, "#5c5850"); [p.box((*w_.xy(s, -.06), g0 - .35), (.1, .1, 2.9), K(p, "yard_steel", "#4d4a46"), w_.rot) for s in (.1, w_.L * .55, w_.L - .1)]; heap(p, "yard_film", (*w_.xy(1.6, -.6), g0 - .04), 1.0, .7, 1.0, 20, "#d5dcdf", 12, 18, 7, .35); heap(p, "yard_film", (*w_.xy(3.6, -.5), g0 - .04), .9, .6, .75, 60, "#a9bfc9", 13, 16, 6, .35)
        else: corr(p, w_, 0, w_.L, low(w_), tp, "#cfd3d3", 110 + i)
    zd, ud = shed_plane(d); q = np.array(ccw(d["poly"]), float); ribs(r, "yard_sheet", d["poly"], ud, zd, "#e4e3dc", rows=1, segs=2, seed=115, dirt=.4, rust=.5); [skin(p, "yard_render", w_, 0, w_.L, low(w_), lambda s, w_=w_: zd(*w_.xy(s).T) - .03, ds=.7, dz=.6, c=weather("yard_render", "#dedcd4", 116 + i, foot=.6, top=.5)) for i, w_ in enumerate(WF(q[i], q[(i + 1) % 4]) for i in range(4))]
    x = k.part("site/yard_store/rt", rt="proxy"); C = lambda h: col("yard_sheet", h); g = foot(f, 0, L); P = a["poly"]; solid(x, [f.xy(0), f.xy(L), *P[2:4]], g, lambda X, Y: zf(X, Y) - .06, "yard_sheet", "yard_sheet", C("#bcc6cc"), C("#eeefeb")); R4 = [np.r_[u, float(zf(*u)) + .03] for u in (A, Bq, *P[2:4])]; o = 1 if cr2(R4[1] - R4[0], R4[2] - R4[0]) > 0 else -1; x.quad("yard_sheet", *R4[::o], color=C("#eeefeb")); x.quad("yard_sheet", *R4[::-o], color=C("#8d9091")); solid(x, b["poly"], g, lambda X, Y: zb(X, Y) + .03, "yard_sheet", "yard_sheet", C("#b9c1c4"), C("#e3e1da")); solid(x, c["poly"], g, lambda X, Y: zc(X, Y) + .03, "yard_sheet", "yard_sheet", C("#ccd6dc"), C("#f1f2ef")); solid(x, d["poly"], g - .3, lambda X, Y: zd(X, Y) + .03, "yard_render", "yard_sheet", C("#dedcd4"), C("#e4e3dc")); x.color = None; f.quad(x, "window_dark", *go, .13)


# ---------------------------------------------------------------- container, cemetery houses, ruin
def container(k):
    H = "container_white"; q = np.array(ccw(part(H, "box")["poly"]), float); h = HOUSE[H]["h"]; g = float(np.mean(tz(q[:, 0], q[:, 1]))) + .15; p = k.part("site/container_white/box"); W = [WF(q[i], q[(i + 1) % 4]) for i in range(4)]; m = K(p, "yard_sheet", "#dfe1dd")
    for i, w in enumerate(W):
        lng = w.L > 3.5; front = lng and w.n[0] > 0; ho = [(.55, 1.45, g + .06, g + 2.1), (2.8, 3.6, g + 1.1, g + 1.8)] if front else []; sheet_wall(p, "yard_sheet", w, .10, w.L - .10, g + .12, g + h - .14, "#ecece7", pitch=.24, cut=(.34, .16, .34, .16), h=.03, t=-.035, holes=ho, seed=120 + i, rust=.8, foot=.35, dz=sorted({0.0, 1.0, *(round(min(max((v - g - .12) / (h - .26), 0), 1), 4) for o in ho for v in o[2:])}) if ho else (0, .08, .5, 1), var=.0)
        for s in (0, w.L - .10): w.box(p, m, s, s + .10, -.10, 0, g, g + h)
        w.box(p, m, 0, w.L, -.10, 0, g, g + .13); w.box(p, m, 0, w.L, -.10, 0, g + h - .15, g + h)
        for o in ho:
            for e in ((o[0] - .09, o[0] + .01, o[2], o[3]), (o[1] - .01, o[1] + .09, o[2], o[3]), (o[0] - .09, o[1] + .09, o[3] - .01, o[3] + .06)): w.box(p, m, *e[:2], -.05, .004, *e[2:], "olrtb")                                  # trim round the openings
            if o[3] - o[2] > 1.5: w.box(p, K(p, "yard_sheet", "#d9dbd8"), o[0], o[1], -.05, -.015, o[2], o[3]); w.box(p, K(p, "yard_steel", "#2b2c2e"), o[0] + .08, o[0] + .2, -.015, .03, o[2] + .95, o[2] + 1.0)
            else:
                window(p, WF(w.xy(0, -.01), w.xy(w.L, -.01)), *o, ("yard_sheet", "#dfe1dd"), "#c9ccca", 2, .05); [p.beam(w.P(u, .02, o[2]), w.P(u, .02, o[3]), .012, .012, K(p, "yard_steel", "#d5d7d3")) for u in np.linspace(o[0] + .1, o[1] - .1, 6)]
    patch_flat(p, "yard_sheet", q, g + h - .02, roof_dirt("yard_sheet", "#e6e6e0", 125, amt=.5, edge=q), .6)
    [p.beam((*w.xy(0, -.03), g + h), (*w.xy(w.L, -.03), g + h), .06, .05, K(p, "yard_sheet", "#e6e7e2")) for w in W]                          # narrow raised rim
    for w in (W[0], W[2]):
        for s in (.3, w.L - .3): x = w.xy(s, -.25); z = float(gz(*x)); p.box((*x, z - .3), (.4, .25, g - z + .3), K(p, "yard_concrete", "#a8a398"), w.rot)
    x = k.part("site/container_white/rt", rt="proxy"); solid(x, q, g - .4, g + h, "yard_sheet", "yard_sheet", col("yard_sheet", "#e6e6e0"), col("yard_sheet", "#e6e6e0"))


def cemetery(k):
    H = "cemetery_house"; a = part(H, "house"); q = np.array(ccw(a["poly"]), float); g = tz(q[:, 0], q[:, 1]); ops = feats(H, "opening"); nw = WF(ops[0]["a"], ops[0]["b"]); zr = a["roof"]["z"]; p = k.part("site/cemetery_house/walls"); n = len(q)
    for i in range(n):
        w = WF(q[i], q[(i + 1) % n]); lg = np.hypot(*(w.a - nw.a)) < .5 and np.hypot(*(w.b - nw.b)) < .5; ho = [(*f["s"], *(float(tz(*w.xy(np.mean(f["s"]), .3))) + v for v in (0, 2.0))) for f in ops] if lg else []; pa = Path2([w.a, w.b]); hi = zr - .16; rg = [(0, w.L)]
        if ho: e = sorted(ho); rg = [(0, e[0][0]), (e[0][1], e[1][0]), (e[1][1], w.L)]
        for s0, s1 in rg: rubble(p, pa, lambda s: np.full(np.shape(s), hi), lambda s: gz(*pa.at(s).T) - .35, (.82, .46), 130 + i, 1, .05, ("#c3b9a6", "#b1a690", "#cfc7b6", "#a3977f", "#d9d2c4"), (s0, s1), "#bdb3a0", .45)
        for o in ho: rubble(p, pa, lambda s: np.full(np.shape(s), hi), lambda s, o=o: np.full(np.shape(s), min(o[3], hi - .2)), (.6, .22), 137, 1, .06, ("#c9c0ae", "#b8ae99"), (o[0], o[1])); w.quad(p, K(p, "yard_render", "#1f1d1a", 1, .3), *o, -.45); reveal(p, K(p, "yard_stone", "#a59a86", .8, .5), w, o[0], o[1], o[2] - .3, min(o[3], hi - .2), .45, False)
    r = k.part("site/cemetery_house/roof"); from_ = [tuple(v) for v in q]; from shapely.geometry import Polygon; big = ccw(list(Polygon(q).buffer(.22, join_style=2).exterior.coords)); r.color = col("yard_concrete", "#aaa397"); r.sides("yard_concrete", big, zr - .16, zr); r.flat("yard_concrete", big, z=zr - .16, up=False, color=col("yard_concrete", "#7c766b", 1, .5)); patch_flat(r, "yard_concrete", big, zr, roof_dirt("yard_concrete", "#c2bbb0", 141, "#79705f", .7, edge=big), .9)
    for f in HOUSE[H]["roof_details"]:
        for u, v in zip(f["path"], f["path"][1:]): r.beam((*u, zr + f["h"] / 2 - .01), (*v, zr + f["h"] / 2 - .01), f["w"], f["h"] + .02, K(r, "yard_render", "#e9e6de" if f["mat"] != "concrete_light" else "#c4beb2", .95 + .1 * rnd(u[0])))
    x = k.part("site/cemetery_house/rt", rt="proxy"); solid(x, q, float(g.min()) - .4, zr, "yard_stone", "yard_concrete", col("yard_stone", "#b1a690"), col("yard_concrete", "#b9b2a6")); x.color = None; [nw.quad(x, "window_dark", *f["s"], float(tz(*nw.xy(np.mean(f["s"]), .3))), float(tz(*nw.xy(np.mean(f["s"]), .3))) + 1.9, .03) for f in ops]
    H = "cemetery_box"; a = part(H, "box"); q = np.array(ccw(a["poly"]), float); g = float(tz(q[:, 0], q[:, 1]).max()); o = feats(H, "opening")[0]; z1 = max(a["z1"], g + 2.2); p = k.part("site/cemetery_box/all"); w0 = WF(o["a"], o["b"])
    for i in range(4):
        w = WF(q[i], q[(i + 1) % 4]); lg = np.hypot(*(w.a - w0.a)) < .5; ho = [(*o["s"], g, g + 1.95)] if lg else []; skin(p, "yard_stone", w, 0, w.L, lambda s, w=w: gz(*w.xy(s, .2).T) - .35, z1 - .16, ho, ds=.5, dz=.35, c=weather("yard_stone", "#ddd2bd", 145 + i, foot=.45, top=.4))
        for z in np.arange(g + .35, z1 - .3, .38): w.quad(p, K(p, "yard_stone", "#8f8470", 1, .7), 0, w.L, z, z + .012, .003) if not lg else [w.quad(p, K(p, "yard_stone", "#8f8470", 1, .7), s0, s1, z, z + .012, .003) for s0, s1 in ((0, o["s"][0]), (o["s"][1], w.L))]
        for h_ in ho: w.quad(p, K(p, "yard_render", "#1d1b18", 1, .3), *h_, -.35); reveal(p, K(p, "yard_stone", "#c9bea9", .8, .5), w, h_[0], h_[1], h_[2] - .3, h_[3], .35, False)
    big = ccw(list(Polygon(q).buffer(.28, join_style=2).exterior.coords)); p.color = col("yard_concrete", "#c9c4b9"); p.sides("yard_concrete", big, z1 - .16, z1); p.flat("yard_concrete", big, z=z1 - .16, up=False, color=col("yard_concrete", "#8d8779", 1, .5)); patch_flat(p, "yard_concrete", big, z1, roof_dirt("yard_concrete", "#d5d0c5", 149, amt=.6, edge=big), .8); x = k.part("site/cemetery_box/rt", rt="proxy"); solid(x, q, g - .5, z1, "yard_stone", "yard_concrete", col("yard_stone", "#ddd2bd"), col("yard_concrete", "#cbc6bb")); x.color = None; w0.quad(x, "window_dark", *o["s"], g, g + 1.95, .03)


def ruin(k):
    """old concrete shed in the scrub: flat slab with a pale upstand, dust and rubble on it, a roofless court in the SE side"""
    from shapely.geometry import Polygon
    H = "ruin_ne"; a = part(H, "ruin"); q = np.array(ccw(a["poly"]), float); z1 = a["z1"]; W = [WF(q[i], q[(i + 1) % 4]) for i in range(4)]; p = k.part("site/ruin_ne/all"); D_ = {d["kind"]: d for d in HOUSE[H]["roof_details"]}; ct = Polygon(D_["open_court"]["poly"]).intersection(Polygon(q).buffer(-.22, join_style=2)); ct = np.array(ccw(list(ct.exterior.coords)[:-1]), float); kw, kh = D_["kerb"]["w"], D_["kerb"]["h"]
    c = lambda sd, foot=.6, top=.8: weather("yard_concrete", "#a9a497", sd, foot=foot, foot_c="#5d6248", top=top, top_h=1.0, streak=.9, var=.2); pale = lambda i: K(p, "yard_concrete", "#d3cabb", .94 + .1 * rnd(i, 7))
    for i, w in enumerate(W):                                                                                                            # small window holes to the SW and NW as the survey assumes them
        g = float(tz(*w.xy(w.L * .6, .2))); ho = [(w.L * .6 - .3, w.L * .6 + .3, g + 1.25, g + 1.85)] if min(w.n) < -.8 else []; skin(p, "yard_concrete", w, 0, w.L, low(w), z1 + kh, ho, ds=.6, dz=.5, c=c(153 + i))
        for o in ho: w.quad(p, K(p, "yard_render", "#1d1b18", 1, .3), *o, -.25); reveal(p, K(p, "yard_concrete", "#8c8779", .8, .6), w, *o, .25)
        p.beam((*w.xy(0, .004 - kw / 2), z1 + kh / 2 + .004), (*w.xy(w.L, .004 - kw / 2), z1 + kh / 2 + .004), kw, kh, pale(i))
    patch_flat(p, "yard_concrete", Polygon(q).difference(Polygon(ct)), z1, roof_dirt("yard_concrete", "#aba294", 158, "#7b7365", .6, "#d2c8b6", edge=q), .8); g = max(float(tz(*v)) for v in ct) + .03; patch_flat(p, "yard_concrete", ct, g, roof_dirt("yard_concrete", "#d8cdba", 159, amt=.3, edge=ct), .8)
    for i, (u, v) in enumerate(zip(ct, np.roll(ct, -1, 0))):                                                                             # walls of the court, one door hole into the front room
        w = WF(v, u); o = (w.L / 2 - .45, w.L / 2 + .45, g, g + 2.0); ho = [o] if w.n[1] > .8 else []; skin(p, "yard_concrete", w, 0, w.L, g - .1, z1 + .06, ho, ds=.7, dz=.6, c=c(160 + i, .3, .5)); p.beam((*w.xy(-.1, -.09), z1 + .03), (*w.xy(w.L + .1, -.09), z1 + .03), .18, .07, pale(i + 4))
        if ho: w.quad(p, K(p, "yard_render", "#1d1b18", 1, .3), *o, -.25); reveal(p, K(p, "yard_concrete", "#8c8779", .8, .5), w, *o, .25, False)
    r = np.random.default_rng(5); w = min(W, key=lambda w: w.n[1]); stones(p, np.c_[w.xy(r.uniform(.5, w.L - .5, 26), -(.5 + 3.4 * r.random(26) ** 1.5)), np.full(26, z1)], r.uniform(.08, .26, 26), 5, ("#dcd4c5", "#c7bdab", "#b5aa98"), .15, "yard_concrete")
    x = k.part("site/ruin_ne/rt", rt="proxy"); solid(x, q, min(float(gz(*v)) for v in q) - .4, z1 + .05, "yard_concrete", "yard_concrete", col("yard_concrete", "#a39e91"), col("yard_concrete", "#b3aa9b"))
