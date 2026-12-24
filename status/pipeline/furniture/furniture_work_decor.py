"""vase_branch, books_stack, shelf_decor, wall_art_a / _b / _c, floor_lamp. Everything looks to +y (back towards the wall at -y)."""
from furniture_work_props import *

NAVY, SAND, SAGE, CLAY = "#22354a", "#e3d6bf", "#8a9a84", "#c07f58"


# ------------------------------------------------------------------ branches
def twig(a, P, rng, pairs, L=.046, w=.0105, r=.0021, tint="#d2c8b4", start=.22, leaves=("#c9d3b0", "#a9b694", "#dfe3cf", "#8f9f7c")):
    """olive twig along the points P with opposite, slender leaves (bark is no palette slot: twigs stay the same in every palette)"""
    q = catmull(P, a.q(12, 6, 3)); t = np.linspace(0, 1, len(q))
    if a.L < 2: a.sweep(q, circle(r, a.q(5, 3)), "bark_brown", up=(.31, .62, .72), scale=lerp(1, .35, t), tint=tint, angle=80, caps=(False, a.L == 0))
    else: a.tube([P[1], P[-1]], r, "bark_brown", 3, caps=(False, False), tint=tint)
    f = [catmull(P, 101)[int(round(100 * u))] for u in np.linspace(start, 1, pairs)]; g = [unit(catmull(P, 101)[min(100, int(round(100 * u)) + 2)] - catmull(P, 101)[max(0, int(round(100 * u)) - 2)]) for u in np.linspace(start, 1, pairs)]
    for i, (p, d) in enumerate(zip(f, g)):
        s = unit(np.cross(d, unit((sin(i * 1.7), cos(i * 1.7), .4)))); last = i == pairs - 1; k = lerp(1, .62, i / pairs) * rng.uniform(.85, 1.12)
        for sg in ((1, -1) if not last else (0,)): leaf(a, p, d * (.80 if sg else 1) + s * sg * .85 + np.array([0, 0, rng.uniform(-.05, .25)]), L * k, w * k * a.q(1, 1.15, 1.7), rng.uniform(.10, .40), rng.choice(leaves), n=4, fold=.30)


@asset("vase_branch", note="matt white bulbous vase with olive twigs (brochure p.11); same from all sides", ao=dict(dist=.10, rays=160, smooth=3))
def vase_branch(a):
    vessel(a, (0, 0, 0), [(.034, 0), (.060, .008), (.0835, .045), (.0850, .080), (.0690, .120), (.0390, .150), (.0265, .168), (.0250, .184), (.0285, .200)], "ceramic_matte", fine=True, wall=.0040)
    g = random.Random(12); B = [((.004, .002), (.030, .024), (.070, .040), (.098, .050), .462, 10), ((-.004, .006), (-.018, .040), (-.040, .078), (-.050, .104), .415, 9), ((-.006, -.004), (-.042, -.014), (-.080, -.020), (-.104, -.014), .380, 9), ((.006, -.006), (.020, -.040), (.044, -.082), (.062, -.108), .405, 9), ((0, 0), (-.004, -.006), (-.016, -.004), (-.010, .010), .478, 11), ((.002, .004), (.034, -.006), (.076, -.030), (.102, -.044), .325, 7)]
    for p0, p1, p2, p3, h, n in B[:a.q(6, 6, 5)]: twig(a, [(*(np.array(p0) * .6), .120), (*p0, .195), (*p1, lerp(.195, h, .42)), (*p2, lerp(.195, h, .80)), (*p3, h)], g, a.q(n, max(5, n - 3), 4), L=a.q(.046, .054, .080), start=a.q(.30, .32, .45))
    if a.L < 2:              # a few olives
        for p0, p1, p2, p3, h, n in B[::2]: q = np.array([(*p2, lerp(.195, h, .74)), (*p1, lerp(.195, h, .46))]); [a.lathe([(0, -.0085), (.0040, -.0068), (.0060, -.0020), (.0058, .0022), (.0036, .0062), (0, .0076)] if a.L == 0 else [(0, -.0085), (.0062, 0), (0, .0076)], "book_cover", a.q(10, 4), c=tuple(v + (.006, -.004, -.012)), tint=t, angle=80) for v, t in zip(q, ("#4b5230", "#3a2f3a"))]


@asset("books_stack", note="stack of five books with a small bowl, spines +y", ao=dict(dist=.08, rays=96, smooth=2))
def books_stack(a):
    z = 0
    for w, d, t, tn, rz, x, y in ((.298, .222, .031, NAVY, 180, 0, 0), (.280, .210, .024, SAND, 178.2, .003, .002), (.262, .200, .027, CLAY, 182.5, -.004, .001), (.240, .178, .018, "#3a3d40", 177, .004, .003), (.212, .150, .016, SAGE, 184, -.002, .000)):
        with a.at((x, y, z), rz=rz):
            book_flat(a, w, d, t, tn, title=((0, .16, .42, .035, GOLD), (0, .08, .26, .018, GOLD)) if tn == "none" else None)
            if a.L < 2:                     # title fields on the spine (local -y)
                with a.face((0, -d / 2 - .00015, t / 2), "-y"): fg = GOLD if tn in (NAVY, "#3a3d40", SAGE) else NAVY; a.flat(rrect(w * .34, t * .26, c=(-w * .10, 0)), "book_cover", .0002, fg); a.flat(rrect(w * .11, t * .22, c=(w * .33, 0)), "book_cover", .0002, fg)
        z += t + .0002
    vessel(a, (.030, .012, z), [(.014, 0), (.030, .0035), (.0405, .012), (.0440, .0235)], "ceramic_matte", fine=True, wall=.0026, inner=.8, tint="#f2ece0")


@asset("shelf_decor", note="styling set for a cabinet top or a shelf, 0.30 high; looks to +y", ao=dict(dist=.14, rays=160, smooth=3))
def shelf_decor(a):
    if a.L == 2:
        with a.at((.290, -.085, .002), rx=10): a.box((0, -.004, 0), (.205, .017, .262), "metal_black", r=0); a.brick((-.093, 0, .012), (.093, .0052, .250), front="paper"); a.brick((-.042, 0, .070), (.042, .0060, .196), front=("art_paint", "#c08a62"))
        a.brick((-.033, -.091, 0), (.203, .081, .030), left=pages(NAVY, .03, .72), right=pages(NAVY, .03, .72), front=("book_cover", NAVY), back=pages(NAVY, .03, .72)); a.brick((-.020, -.084, .030), (.190, .074, .0522), all=pages(SAND, .022, .72), front=("book_cover", SAND), top=("book_cover", SAND))
        [a.brick((x, -.170, 0), (x + w, .001, h), all=("book_cover", t), back=pages(t, w, .82), top=pages(t, w, .66)) for x, w, h, t in ((-.398, .030, .245, "#54665a"), (-.3675, .024, .225, SAND), (-.343, .034, .260, NAVY), (-.3085, .022, .215, CLAY), (-.286, .028, .240, "#3a3d40"), (-.2575, .020, .222, "#d8d3c8"))]
        pot_plant(a, (.090, -.005, .0520), .044, .070, 6, .185, seed=8); a.lathe([(.030, 0), (.060, .055), (.056, .115), (.018, .200), (.021, .245), (0, .240)], "ceramic_matte", 6, c=(-.105, -.020, 0), tint="#c98f6b"); a.cyl((-.012, .070, 0), .030, .064, "ceramic_matte", 5, tint="#8a9a84"); a.box((-.198, .078, 0), (.075, .020, .110), "gold_brushed", r=0); return
    picture(a, (.290, -.085, .002), .205, .262, 3, 10)
    with a.at((.085, -.005, 0)): book_flat(a, .235, .172, .030, NAVY, 181, 0); book_flat(a, .210, .158, .022, SAND, 176, .0302)
    pot_plant(a, (.090, -.005, .0524), .044, .070, a.q(9, 7, 6), .185, seed=8)
    vessel(a, (-.105, -.020, 0), [(.026, 0), (.044, .006), (.0600, .055), (.0585, .110), (.0380, .160), (.0185, .195), (.0165, .225), (.0215, .245)], "ceramic_matte", tint="#c98f6b", fine=True)
    vessel(a, (-.012, .070, 0), [(.018, 0), (.030, .005), (.0380, .030), (.0350, .054), (.0290, .064)], "ceramic_matte", tint="#8a9a84", fine=False)
    with a.at((0, .062, 0)):
        x = -.398
        for t, h, d, tn, bd in ((.030, .245, .175, "#54665a", GOLD), (.024, .225, .165, SAND, NAVY), (.034, .260, .180, NAVY, GOLD), (.022, .215, .160, CLAY, None), (.028, .240, .170, "#3a3d40", "#f1ece0"), (.020, .222, .160, "#d8d3c8", None)): book(a, t, h, d, tn, bd, x); x += t + .0005
    sculpture(a, (x + .036, .018, 0), .120)


# ------------------------------------------------------------------ framed relief prints
def frame(a, W, H, face=.017, dp=.036, m="wood_oak", paper=SAND):
    """mitred frame, local frame = a.face() with z = 0 on the wall side; returns the clear size and the height of the picture plane"""
    P = [(0, 0), (face, 0), (face, dp - .0012), (face - .0012, dp), (.0012, dp), (0, dp - .0012)] if a.L == 0 else [(0, 0), (face, 0), (face, dp), (0, dp)]
    for i, (x0, y0, x1, y1) in enumerate(((-1, -1, 1, -1), (1, -1, 1, 1), (1, 1, -1, 1), (-1, 1, -1, -1))):       # four mitred bars, grain along each
        A, B = A3(x0 * W / 2, y0 * H / 2, 0), A3(x1 * W / 2, y1 * H / 2, 0); d = unit(B - A); n = A3(-d[1], d[0], 0); L = np.linalg.norm(B - A)
        a.loft([[A + n * u + d * u + A3(0, 0, v) for u, v in P], [A + n * u + d * (L - u) + A3(0, 0, v) for u, v in P]], m, caps=(False, False), angle=30)
    w, h = W - 2 * face, H - 2 * face; zp = dp - .0140; a.slab(rrect(w + .002, h + .002), [(0, .002), (0, zp)], "art_paint", caps=(a.L == 0, True), tint=paper); return w, h, zp


def layer(a, ring, z, t, tint, m="art_paint"):
    """cut-paper layer with a real edge"""
    with a.fixed_ao(.94): a.slab(_ccwr(ring), [(0, z), (0, z + t - .0003), (.0003, z + t)] if a.L == 0 else [(0, z), (0, z + t)], m, caps=(False, True), tint=tint, angle=30)


def _ccwr(r): r = np.asarray(r, float); return r if area2(r) > 0 else r[::-1]


def hill(w, h, f, n): X = np.linspace(-w / 2, w / 2, n); return np.concatenate([[(-w / 2, -h / 2), (w / 2, -h / 2)], np.array([(x, f(x)) for x in X[::-1]])])


@asset("wall_art_a", note="hangs on a wall behind it (-y): centre z = 1.55 is built in, back at y = -0.02, front +y; layered paper relief of the Carmel ridge in an oak frame", ao=dict(dist=.05, rays=72, floor=0))
def wall_art_a(a):
    W, H = 1.0, .70
    with a.at((0, -.020, 1.55)), a.face((0, 0, 0), "+y"):
        w, h, z = frame(a, W, H, dp=.040, paper="#ece3d2"); n = a.q(40, 14, 6); c = (.165, .090); R = .148; t = .0024
        layer(a, circle(R, a.q(56, 20, 10), c), z, t, "#cf9158")
        if a.L == 0: a.sweep(np.c_[circle(R + .030, 64, c), np.full(64, z + .0012)], rrect(.0022, .0022), "gold_brushed", up=(0, 0, 1), closed=True); a.sweep(np.c_[circle(R + .046, 64, c), np.full(64, z + .0012)], rrect(.0012, .0022), "gold_brushed", up=(0, 0, 1), closed=True)
        for i, (tn, f) in enumerate((("#c9cfc6", lambda x: .035 + .050 * sin(4.2 * x + .8) + .018 * sin(11 * x)), ("#93a59a", lambda x: -.045 + .058 * sin(3.6 * x + 2.5) + .014 * sin(13 * x + 1)), ("#54685f", lambda x: -.120 + .046 * sin(5.0 * x + 4.1) + .012 * sin(15 * x)), (NAVY, lambda x: -.205 + .040 * sin(4.4 * x + .3) + .010 * sin(12 * x + 2)))): layer(a, hill(w, h, f, n), z + t * (i + 1) - t * .2, t, tn)
        if a.L == 0: X = np.linspace(-w / 2 + .002, w / 2 - .002, 48); a.sweep([(x, -.150 + .046 * sin(5.0 * x + 4.1) + .012 * sin(15 * x), z + t * 3.85) for x in X], rrect(.0016, .0014), "gold_brushed", up=(0, 0, 1))


@asset("wall_art_b", note="portrait print, arches; centre z = 1.55 built in, back at y = -0.02, front +y", group="decor", name_en="Framed art, arches", name_he="תמונה, קשתות", glb="assets/furniture/wall_art_b.glb", ao=dict(dist=.05, rays=72, floor=0))
def wall_art_b(a):
    W, H = .60, .80; arch = lambda cx, y0, r, top, n: np.concatenate([[(cx - r, y0), (cx + r, y0)], np.array([(cx + r * cos(q), top + r * sin(q)) for q in np.linspace(0, pi, n)])])
    with a.at((0, -.020, 1.55)), a.face((0, 0, 0), "+y"):
        w, h, z = frame(a, W, H, dp=.040, m="metal_black", paper="#f1ebdf"); n = a.q(28, 12, 6); t = .0024; b = -h / 2 + .085
        for i, (r, tn) in enumerate(((.185, "#d9b48c"), (.145, "#b96f4a"), (.105, "#f1ebdf"), (.065, NAVY))): layer(a, arch(-.030, b, r, .060, n), z + i * t * .9, t, tn)
        layer(a, arch(.175, b, .062, -.120, n), z + t * 3.6, t, SAGE); layer(a, circle(.046, a.q(36, 16, 8), (.160, .265)), z, t, "#cf9f4e")
        layer(a, rrect(w * .84, .0060, c=(0, b - .003)), z + t * 4.5, .0012, NAVY)
        if a.L == 0: [a.sweep(np.c_[np.array([(-.030 + r * cos(q), .060 + r * sin(q)) for q in np.linspace(0, pi, 40)]), np.full(40, z + .0010)], rrect(.0014, .0018), "gold_brushed", up=(0, 0, 1)) for r in (.205, .215)]


@asset("wall_art_c", note="set of three small botanical prints; centre z = 1.55 built in, back at y = -0.02, front +y", group="decor", name_en="Framed art, set of three", name_he="שלישיית תמונות", glb="assets/furniture/wall_art_c.glb", ao=dict(dist=.05, rays=64, floor=0))
def wall_art_c(a):
    g = random.Random(2)
    for k, x in enumerate((-.38, 0, .38)):
        with a.at((x, -.020, 1.55)), a.face((0, 0, 0), "+y"):
            w, h, z = frame(a, .32, .42, face=.013, dp=.030, paper="#f3eee2"); z += .0002; t = .0016
            if a.L == 2: a.slab(rrect(.10, .24, .05, 1), [(0, z), (0, z + .001)], "art_paint", caps=(False, True), tint=("#54685f", CLAY, NAVY)[k]); continue
            tn = (("#54685f", "#93a59a"), (CLAY, "#dcae8a"), (NAVY, "#7d94a6"))[k]; bend = (.030, -.022, .012)[k]; S = np.array([(bend * sin(pi * u * .9) - bend * .4, -.150 + .275 * u) for u in np.linspace(0, 1, 9)])
            a.sweep(np.c_[S, np.full(9, z + .0008)], rrect(.0024, .0016), "art_paint", up=(0, 0, 1), tint=tn[0])
            for i in range(a.q(13, 9)):
                u = .16 + .84 * i / a.q(12, 8); p = np.array([np.interp(u, np.linspace(0, 1, 9), S[:, j]) for j in (0, 1)]); last = i == a.q(12, 8); sg = 1 if i % 2 else -1; an = 90 if last else 90 - sg * lerp(62, 34, u); L = lerp((.074, .060, .088)[k], .040, u); q = np.linspace(0, 1, a.q(9, 5)); wd = (.30, .52, .20)[k] * L
                e = np.array([cos(rad(an)), sin(rad(an))]); m = np.array([-e[1], e[0]]); up = [p + e * L * v + m * wd / 2 * sin(pi * v ** .8) for v in q]; dn = [p + e * L * v - m * wd / 2 * sin(pi * v ** .8) for v in q[1:-1][::-1]]; layer(a, np.array(up + dn), z + t * .5 * (i % 2), t, tn[(i // 2) % 2])


@asset("floor_lamp", note="oak tripod with brass hub and linen drum shade, shade and bulb glow (channel office); same from all sides, cable leaves towards -y", ao=dict(dist=.22, rays=96, smooth=2))
def floor_lamp(a):
    n = a.q(56, 22, 10); zt, zb, r0, r1 = 1.640, 1.370, .2230, .1750; hub = 1.225
    for k in range(3):
        an = 90 + 120 * k; e = np.array([cos(rad(an)), sin(rad(an)), 0]); p, q = e * .2080 + (0, 0, .006), e * .0300 + (0, 0, hub + .045); f = np.array([0, .5, 1]) if a.L == 0 else np.array([0, 1])
        a.sweep(p + (q - p) * f[:, None], circle(1, a.q(14, 6, 3)), "wood_oak", up=e, scale=np.interp(f, [0, 1], [.0085, .0135]), angle=60, caps=(False, a.L < 2))
        if a.L == 0: a.lathe([(0, 0), (.0080, 0), (.0092, .0015), (.0095, .0120), (.0088, .0135)], "rubber_black", 14, c=tuple(e * .2090)); d = unit(q - p); a.sweep([p + d * .012, p + d * .030], circle(.0096, 14), "gold_brushed", up=e)
    a.lathe([(0, hub - .012), (.0380, hub - .012), (.0400, hub - .009), (.0400, hub + .009), (.0380, hub + .012), (.0110, hub + .014), (.0085, hub + .018), (.0085, 1.440), (.0170, 1.442), (.0170, 1.480), (.0150, 1.482)] if a.L == 0 else [(0, hub - .012), (.040, hub - .012), (.040, hub + .012), (.0085, hub + .016), (.0085, 1.440)], "gold_brushed", a.q(28, 10, 5), angle=35)
    # shade: cloth drum with wall thickness, rolled hems, spider and bulb
    Z = np.linspace(0, 1, a.q(5, 2, 2)); o = [(lerp(r0, r1, u) - .0025 * sin(pi * u), lerp(zb, zt, u)) for u in Z]; a.lathe(o, "lampshade_linen", n, angle=60)
    if a.L < 2: a.lathe([(r - .0016, z) for r, z in o][::-1], "lampshade_linen", n, angle=60)
    for z, r in ((zb, r0), (zt, r1)):
        if a.L == 0: a.lathe([(r - .0026, z - .0012), (r + .0010, z - .0012), (r + .0016, z + .0010), (r + .0014, z + .0090), (r + .0004, z + .0096)] if z == zb else [(r + .0004, z - .0096), (r + .0014, z - .0090), (r + .0016, z - .0010), (r + .0010, z + .0012), (r - .0026, z + .0012)], "lampshade_linen", n, angle=50, tint="#d9c8a8")
    if a.L < 2:
        a.lathe([(0, 1.480), (.0140, 1.482), (.0150, 1.495), (.0265, 1.520), (.0300, 1.542), (.0260, 1.565), (.0140, 1.578), (0, 1.581)] if a.L == 0 else [(.014, 1.482), (.030, 1.540), (0, 1.581)], "lamp_office", a.q(24, 8), angle=80)
        for k in range(3): e = np.array([cos(rad(30 + 120 * k)), sin(rad(30 + 120 * k)), 0]); a.tube([e * .016 + (0, 0, 1.470), e * .050 + (0, 0, 1.600), e * (r1 - .003) + (0, 0, zt - .006)], .0016, "gold_brushed", a.q(6, 3), .020, 3)
    if a.L == 0: cable(a, [(0, -.004, hub - .010), (.004, -.012, 1.10), (.002, -.055, .60), (.006, -.075, .20), (.030, -.105, .010), (.060, -.150, .0040), (.045, -.200, .0040), (.040, -.222, .0040)], .0027, n=34); a.box((.062, -.150, .0), (.034, .068, .017), "plastic_black", r=.005, k=1)


if __name__ == "__main__": run()
