"""desk_clutter_a, desk_clutter_b, waste_bin, coat_stand."""
from furniture_work_props import *

INK = "#22354a"


def mug(a, c, rz=0, m="ceramic_matte", tint=None, r=.0410, h=.0930, fill=True):
    """cylindrical mug with ear, coffee inside"""
    with a.at(c, rz=rz):
        n = a.q(32, 12, 8); w = .0036
        P = [(0, .0020), (r * .72, .0020), (r * .76, 0), (r * .88, 0), (r * .97, .0040), (r, .0110), (r, h - .0020), (r - w * .5, h), (r - w, h - .0020), (r - w, h * .74)] if a.L == 0 else [(r * .8, 0), (r, .008), (r, h), (r - w, h), (r - w, h * .74)] if a.L == 1 else [(r, 0), (r, h), (0, h * .8)]
        a.lathe(P, m, n, tint=tint, angle=45, mats=[None, "coffee"] if a.L == 2 else None)
        if a.L < 2: a.lathe([(r - w, h * .74), (0, h * .74)] if fill else [(r - w, h * .74), (r - w, .006), (0, .006)], "coffee" if fill else m, n, tint=None if fill else tint)
        if a.L < 2: p = catmull([(r - .003, 0, h * .80), (r + .017, 0, h * .80), (r + .0265, 0, h * .55), (r + .018, 0, h * .29), (r - .003, 0, h * .24)], a.q(14, 6)); a.sweep(p, rrect(.0062, .0105, .0030, a.q(2, 0)), m, up=(0, 1, 0), caps=(False, False), tint=tint, angle=80)
        elif a.L == 2: a.box((r + .012, 0, h * .25), (.024, .010, h * .55), m, r=0, tint=tint)


def pen(a, p, q, m="plastic_black", tint=None, r=.0044):
    """ballpoint between two points, tip at p"""
    if a.L == 2: a.tube([p, q], r, m, 3, caps=(False, False), tint=tint); return
    p, q = np.asarray(p, float), np.asarray(q, float); t = np.array([0, .035, .10, .13, .92, .95, 1.0]) if a.L == 0 else np.array([0, .12, 1]); s = np.array([.18, .50, .92, 1, 1, .80, .62]) if a.L == 0 else np.array([.2, 1, .9])
    a.sweep(p + (q - p) * t[:, None], circle(r, a.q(10, 5)), m, up=(.21, .34, .91), scale=s, tint=tint, angle=60)
    if a.L == 0: d = unit(q - p); u = unit(np.cross(d, (.3, .5, .81))); u = u if u[2] > 0 else -u; a.sweep([p + (q - p) * .70 + u * (r + .0006), p + (q - p) * .985 + u * (r + .0010)], rrect(.0030, .0009), "steel_brushed", up=u); a.sweep([q, q + d * .0070], circle(r * .5, 8), "steel_brushed", up=(.21, .34, .91))


def notebook(a, c, rz, w=.148, d=.210, t=.015, tint=INK, band="#b0654a"):
    """soft cover notebook, rounded corners, elastic band and ribbon"""
    with a.at(c, rz=rz):
        if a.L == 2: a.box((0, 0, 0), (w, d, t), "book_cover", r=0, tint=tint); return
        n = a.q(5, 1); a.slab(rrect(w, d, (.009, .0010, .0010, .009), n), [(.0004, 0), (0, .0008), (0, .0017), (.0004, .0021)] if a.L == 0 else [(0, 0), (0, .002)], "book_cover", tint=tint)
        a.slab(rrect(w - .004, d - .005, (.008, .001, .001, .008), n, (-.0012, 0)), [(0, .0020), (0, t - .0020)], "paper", caps=(False, False), tint="#f4efe0")
        a.slab(rrect(w, d, (.009, .0010, .0010, .009), n), [(.0004, t - .0021), (0, t - .0016), (0, t - .0008), (.0006, t)] if a.L == 0 else [(0, t - .002), (0, t)], "book_cover", tint=tint)
        a.box((-w / 2 + .0008, 0, .0004), (.0016, d - .0006, t - .0008), "book_cover", r=0, tint=tint)
        if a.L == 1: a.brick((w / 2 - .0188, -d / 2 - .0004, 0), (w / 2 - .0132, d / 2 + .0004, t + .0004), all=("book_cover", band))
        if a.L == 0: a.box((w / 2 - .016, 0, -.0002), (.0055, d + .0016, t + .0008), "book_cover", r=.0004, tint=band); a.slab(rrect(.0045, .030, c=(-.030, -d / 2 - .012)), [(0, .0060), (0, .0064)], "book_cover", tint=band)


def sheet(a, c, w, d, rz=0, z=.0004, tint=None, lift=0.0, m="paper"):
    """paper with an optionally curled front-right corner"""
    n = a.q(7, 3, 2); X, Y = np.linspace(-w / 2, w / 2, n), np.linspace(-d / 2, d / 2, n)
    with a.at((c[0], c[1], 0), rz=rz): a.grid([[(x, y, z + lift * max(0, (x / w + .5) - (y / d + .5) - .1) ** 2) for y in Y] for x in X], m, tint=tint, angle=180, thick=.0003 if a.L < 2 else 0)


def greek(a, x0, x1, y0, n, lh, z, rng, tint="#7d848b", m="book_cover"):
    """printed text lines on a flat sheet"""
    if a.L: return
    for i in range(n): L = (x1 - x0) * (rng.uniform(.86, 1) if i < n - 1 else .55); a.flat(rrect(L, lh * .34, c=(x0 + L / 2, y0 - i * lh)), m, z + .00012, tint)


@asset("desk_clutter_a", note="z = 0 is the desk top; user at -y. Middle |x| < 0.26 stays free, so it shares the origin with laptop / pc_monitor: notebook, pen, sticky notes left; phone, mug, pen pot right", ao=dict(dist=.10, rays=96, smooth=2))
def desk_clutter_a(a):
    g = random.Random(9)
    # left: note pad with pen, sticky notes
    notebook(a, (-.369, -.060, 0), 4); pen(a, (-.340, -.125, .0190), (-.351, .012, .0190), "metal_black")
    with a.at((-.362, .125, 0), rz=-9):
        a.box((0, 0, 0), (.076, .076, .010), "paper", r=0, tint="#f2d770")
        if a.L == 0: a.grid([[(x, y, .0103 + .10 * max(0, -y + .010) ** 2 + .35 * max(0, -y + .010) * max(0, x + .010)) for y in np.linspace(-.038, .038, 6)] for x in np.linspace(-.038, .038, 6)], "paper", tint="#f4dc7c", thick=.0002); greek(a, -.026, .026, .022, 3, .010, .0106, g, INK)
    # right: phone, mug on a cork coaster, pen pot
    with a.at((.340, -.104, 0), rz=-8):
        a.slab(rrect(.0735, .1520, .0105, a.q(6, 2, 0)), [(.0022, 0), (.0004, .0014), (0, .0030), (0, .0052), (.0004, .0068), (.0018, .0080)] if a.L == 0 else [(0, 0), (0, .0080)], "alu_dark", top="screen_off", angle=60)
        if a.L == 0: a.box((.0370, .022, .0032), (.0008, .016, .0022), "alu_dark", r=0); a.box((-.0370, .034, .0032), (.0008, .010, .0022), "alu_dark", r=0); a.box((-.0370, .016, .0032), (.0008, .010, .0022), "alu_dark", r=0)
    if a.L < 2: a.lathe([(0, 0), (.0470, 0), (.0480, .0010), (.0480, .0044), (.0470, .0054), (0, .0054)] if a.L == 0 else [(.048, 0), (.048, .0054), (0, .0054)], "cork", a.q(28, 12), c=(.392, .046, 0), angle=40)
    mug(a, (.392, .046, .0054), 28)
    x, y, r, h = .368, .155, .0400, .1020; n = a.q(28, 12, 6)
    a.lathe([(0, 0), (r - .0010, 0), (r, .0012), (r, h - .0010), (r - .0010, h), (r - .0026, h - .0008), (r - .0026, .0040), (0, .0040)] if a.L == 0 else [(r, 0), (r, h), (r - .003, h), (r - .003, .01), (0, .01)] if a.L == 1 else [(r, 0), (r, h), (0, h * .8)], "wood_oak", n, c=(x, y, 0), angle=40, mats=[None, "plastic_black"] if a.L == 2 else None)
    for (dx, dy, tx, ty, L, m, tn) in ((.016, .012, .030, .018, .150, "metal_black", None), (-.018, .010, -.036, .012, .158, "book_cover", INK), (.004, -.018, .012, -.032, .148, "gold_brushed", None), (-.010, -.014, -.022, -.022, .172, "book_cover", "#c8a24a"), (.020, -.006, .034, -.014, .165, "wood_oak", None))[:a.q(5, 4, 2)]:
        b, t = A3(x + dx * .9, y + dy * .9, .0045), A3(x + tx, y + ty, L)
        if m in ("metal_black", "gold_brushed") or a.L: pen(a, b, t, m, tn, .0042)
        else: a.sweep([b, b + (t - b) * .94, t], circle(.0037, 6, a0=.3), m, up=(0, 1, 0), scale=np.array([1, 1, .18]), tint=tn, angle=35)        # pencils, point up


@asset("desk_clutter_b", note="z = 0 is the desk top; user at -y. Middle |x| < 0.26 stays free: document tray and headphones left; bottle, plant and calendar right", ao=dict(dist=.12, rays=96, smooth=2))
def desk_clutter_b(a):
    g = random.Random(4)
    # two-tier letter tray (metal mesh look simplified to folded sheet) with papers, long side along y, open to the user
    x, y, w, d = -.366, .078, .180, .235
    for z in (.006, .066):
        if a.L == 2: a.brick((x - w / 2, y - d / 2, z), (x + w / 2, y + d / 2, z + .024), all="metal_black", back=("paper", (.45, .45, .45))); a.brick((x - .074, y - .110, z), (x + .076, y + .102, z + .0246), top="paper"); continue
        a.box((x, y, z), (w, d, .0022), "metal_black", r=a.q(.0006, 0))
        if a.L < 2:
            for s in (-1, 1): a.box((x + s * (w / 2 - .0011), y, z), (.0022, d, .024), "metal_black", r=a.q(.0006, 0))
            a.box((x, y + d / 2 - .0011, z), (w, .0022, .024), "metal_black", r=a.q(.0006, 0))
        a.box((x + .001, y - .004, z + .0022), (.150, .212, .0080), "paper", r=0)
    for sx in (-1, 1):
        for sy in (-1, 1): a.box((x + sx * (w / 2 - .005), y + sy * (d / 2 - .012), 0), (.0060, .0060, .090), "metal_black", r=a.q(.0010, 0, 0)) if a.L < 2 else None
    if a.L == 0:
        with a.at((x + .004, y - .010, 0)): sheet(a, (0, 0), .148, .210, 3, .0768); greek(a, -.055, .055, .080, 15, .0095, .0772, g); a.flat(rrect(.045, .007, c=(-.032, .093)), "book_cover", .0773, INK)
        with a.at((x + .004, y - .010, 0)): sheet(a, (-.004, .004), .148, .210, -4, .0162)
    # headphones lying flat in front of the tray
    with a.at((-.398, -.120, 0), rz=10):
        n = a.q(26, 10, 5); R = .0780; t = np.linspace(rad(-8), rad(188), n); P = np.stack([R * np.cos(t), .000 + R * 1.08 * np.sin(t) - .030, .0200 + .010 * np.sin(t)], 1)
        a.sweep(P, rrect(.0230, .0062, .0026, a.q(2, 0)), "plastic_black", up=np.stack([np.cos(t), np.sin(t), 0 * t], 1), angle=60)
        if a.L == 0: k = slice(7, 19); a.sweep(P[k] - np.stack([np.cos(t), np.sin(t), 0 * t], 1)[k] * .0062, rrect(.0260, .0080, .0035, 2), "leather_black", up=np.stack([np.cos(t), np.sin(t), 0 * t], 1)[k], angle=60)
        for s in (-1, 1):
            with a.at((s * .0760, -.052, .0220), rz=0), a.face((0, 0, 0), "+x" if s > 0 else "-x"):
                q = rrect(.0720, .0420, .0205, a.q(6, 2, 0)); a.slab(q, [(.0080, .0110), (.0020, .0085), (0, .0040), (0, -.0060), (.0020, -.0080)][::-1] if a.L == 0 else [(0, -.008), (0, .010)], "plastic_black", angle=50); a.L < 2 and a.slab(inset(q, .002), [(.0120, -.0190), (.0040, -.0205), (.0004, -.0170), (0, -.0120), (.0010, -.0080)] if a.L == 0 else [(0, -.02), (0, -.008)], "leather_black", caps=(True, False), angle=60)
    # right: steel bottle
    n = a.q(32, 12, 6); a.lathe([(0, .0010), (.0290, .0010), (.0310, 0), (.0335, .0015), (.0345, .0045), (.0345, .1500), (.0335, .1600), (.0290, .1700), (.0235, .1765), (.0220, .1790), (.0220, .1815)] if a.L == 0 else [(.0345, 0), (.0345, .152), (.0220, .1790)], "book_cover", n, c=(.426, .022, 0), tint="#54665a", angle=40)
    a.lathe([(.0232, .1815), (.0240, .1825), (.0240, .2080), (.0225, .2105), (.0060, .2115), (0, .2115)] if a.L == 0 else [(.0235, .1790), (.0240, .2100), (0, .2115)], "steel_brushed", n, c=(.426, .022, 0), angle=35)
    # succulent in a concrete cube
    x, y, s = .345, .118, .078
    a.slab(rrect(s, s, .008, a.q(4, 1, 0), (x, y)), [(.0030, 0), (0, .0030), (0, s - .0020), (.0020, s)] if a.L == 0 else [(0, 0), (0, s)], "planter_concrete", holes=[(rrect(s - .016, s - .016, .005, 2, (x, y)), .010, .0005)] if a.L == 0 else (), hm="soil", angle=45)
    for k in range(a.q(26, 14, 5)):
        t = k * 2.39996; f = k / a.q(26, 14, 5); up = lerp(2.6, .30, f ** .8); d = unit((cos(t), sin(t), up)); L = lerp(.028, .052, f) * (1 if a.L < 2 else 1.2); b = A3(x + cos(t) * .006 * f, y + sin(t) * .006 * f, s - .008 + .010 * (1 - f))
        fleshy(a, b, d, L, L * .40, (("#c9d6b4", "#aebf98", "#e0d9c0")[k % 3]))
    # tent calendar, faces the user
    with a.at((.378, -.092, 0), rz=8):
        w, h, dp = .170, .118, .062; t = math.degrees(math.atan2(dp / 2, h))
        for q in (1, -1):
            with a.at((0, -q * dp / 2, 0), rx=-q * t), a.face((0, 0, 0), "-y" if q > 0 else "+y"):
                a.slab(rrect(w, h * 1.03, c=(0, h * .515)), [(0, -.0014), (0, 0)], "paper")
                if q > 0 and a.L < 2:
                    a.flat(rrect(w * .92, .020, c=(0, h * .90)), "book_cover", .0002, INK)
                    if a.L == 0:
                        for i in range(35):
                            cx, cy = -w * .39 + (i % 7) * w * .13, h * .72 - (i // 7) * .0155
                            if 0 <= i - 3 < 30: numerals(a, str(i - 2), .0070, "book_cover", "#b0482f" if i % 7 == 6 else "#3a4047", (cx, cy), .0003, sw=.17)
                    else: a.flat(rrect(w * .80, .072, c=(0, h * .42)), "book_cover", .0002, "#c9c8c3")
        if a.L == 0: [a.sweep([(-w * .40 + i * w * .10, .0048 * cos(t), h * 1.005 + .0048 * sin(t)) for t in np.linspace(0, tau, 9)[:-1]], circle(.0006, 4), "steel_brushed", up=(1, 0, 0), closed=True) for i in range(9)]


def fleshy(a, b, d, L, w, tint):
    """thick succulent leaf"""
    s = unit(np.cross(d, (0, 0, 1)) + 1e-6); n = np.cross(s, d); T = [(0, .50, .50), (.35, .85, 1), (.68, 1, .85), (.90, .60, .45), (1, .06, .06)] if a.L == 0 else [(0, .6, .6), (.6, 1, 1), (1, .06, .06)]; k = a.q(6, 4, 3); q = np.arange(k) / k * tau
    a.skin([np.array([b + d * L * t + s * cos(x) * w / 2 * u + n * sin(x) * w * .17 * v for x in q]) for t, u, v in T], "leaf_decor", tint=tint, caps=(False, False), angle=150)


@asset("waste_bin", note="steel waste-paper bin with liner", ao=dict(dist=.16, rays=72))
def waste_bin(a):
    n = a.q(48, 18, 8); r0, r1, h = .1080, .1360, .3480
    if a.L == 2: a.lathe([(r0, 0), (r1 - .003, h - .046), (r1 + .006, h - .046), (r1 + .006, h), (r1 - .006, h), (r1 - .014, h - .060), (r0 - .020, .080), (0, .080)], "plastic_white", n, angle=40, mats=["metal_black"] + [None] * 9); return
    a.lathe([(0, .0030), (r0 - .006, .0030), (r0 - .004, 0), (r0, .0015), (r0 + .0015, .0060)] + [(lerp(r0 + .0015, r1 - .0030, t), lerp(.006, h - .012, t)) for t in (.25, .5, .75, 1)] + [(r1 - .0010, h - .0100), (r1 + .0035, h - .0070), (r1 + .0040, h - .0030), (r1 + .0015, h), (r1 - .0020, h - .0010), (r1 - .0042, h - .0060), (r1 - .0060, h - .040)] if a.L == 0 else [(r0, 0), (r1 - .002, h - .010), (r1 + .003, h - .005), (r1 - .001, h), (r1 - .006, h - .040)], "metal_black", n, angle=32)
    a.lathe([(r1 - .0060, h - .040), (r0 - .002, .012), (0, .010)], "metal_black", n, angle=50)
    # liner: thin wavy film folded over the rim, crumpled paper inside
    m = a.q(72, 24); t = np.arange(m) / m * tau; wob = lambda k, s: 1 + s * np.sin(t * k + s * 90) + s * .7 * np.sin(t * (k * 1.7) // 1 + 1.3); L = [(r1 + .0052, h - .046, .010, 17), (r1 + .0058, h - .022, .005, 13), (r1 + .0056, h - .001, .001, 9), (r1 + .0010, h + .0014, 0, 9), (r1 - .0050, h - .002, .001, 9), (r1 - .0130, h - .060, .008, 7), (r0 - .0040, .110, .024, 7), (r0 - .030, .072, .050, 5)] if a.L == 0 else [(r1 + .006, h - .046, .008, 7), (r1 + .006, h - .001, 0, 9), (r1 - .005, h - .001, 0, 9), (r1 - .014, h - .060, .006, 5), (r0 - .02, .080, .03, 5)]
    a.loft([np.stack([r * wob(k, s) * np.cos(t), r * wob(k, s) * np.sin(t), z + (.004 * np.sin(t * 11) + .003 * np.sin(t * 5)) * (i == 0)], 1) for i, (r, z, s, k) in enumerate(L)], "plastic_white", caps=(False, True), angle=150)
    if a.L == 0:
        for i, (x, y, z, s) in enumerate(((.030, .024, .112, .046), (-.040, .012, .106, .042), (.004, -.044, .110, .044), (.002, .000, .168, .040))): crumple(a, (x, y, z), s, i)


def crumple(a, c, r, seed):
    """crumpled sheet of paper"""
    g = np.random.default_rng(seed + 3); n, m = 9, 12; V = [(0, 0, -1)]; 
    for i in range(1, n - 1):
        for j in range(m): th, ph = pi * i / (n - 1), tau * (j + .5 * (i % 2)) / m; V.append((sin(th) * cos(ph), sin(th) * sin(ph), -cos(th)))
    V.append((0, 0, 1)); V = np.array(V); D = g.normal(size=(9, 3)); D = D / np.linalg.norm(D, axis=1)[:, None]; k = 1 - .20 * np.abs(np.sin(V @ D[:5].T * 5.5)).mean(1) - .22 * g.random(len(V)); F = [(0, 1 + (j + 1) % m, 1 + j) for j in range(m)]
    for i in range(n - 3):
        for j in range(m): p, q = 1 + i * m + j, 1 + i * m + (j + 1) % m; F += [(p, q, q + m), (p, q + m, p + m)]
    b = 1 + (n - 3) * m; F += [(b + j, b + (j + 1) % m, len(V) - 1) for j in range(m)]; a.add(np.asarray(c) + V * (k * r)[:, None], F, "paper", angle=25)


@asset("coat_stand", note="black steel pole on a weighted disc, oak pegs in three tiers (upper pegs 1.65 m, lower 1.13 m)", ao=dict(dist=.12, rays=64))
def coat_stand(a):
    n = a.q(48, 18, 8); m = "metal_black"; H = 1.745; r = .0125
    a.lathe([(0, 0), (.1930, 0), (.1950, .0020), (.1950, .0110), (.1935, .0130), (.0320, .0155), (.0200, .0190), (.0165, .0300), (.0165, .0420), (.0130, .0440)] if a.L == 0 else [(0, 0), (.195, 0), (.195, .012), (.030, .0155), (.0165, .040)] if a.L == 1 else [(.195, 0), (.195, .012), (0, .016)], m, n, angle=35)
    a.lathe([(r, .02), (r, H - .012), (r - .0015, H - .0100)] if a.L == 0 else [(a.q(0, r, .018), .015), (a.q(0, r, .018), H - .010)], m, a.q(18, 8, 4)); a.lathe([(r - .0015, H - .0102), (r + .0040, H - .0090), (r + .0055, H - .0030), (r + .0020, H), (0, H)] if a.L == 0 else [(a.q(0, r, .018), H - .010), (0, H)], "wood_oak", a.q(18, 8, 4), angle=40)
    for z, k, L, a0 in ((1.655, 4, .172, 45), (1.505, 4, .192, 0), (1.110, 3, .125, 30)):
        for i in range(k):
            with a.at((0, 0, z), rz=a0 + i * 360 / k), a.at(ry=-28):       # peg points outwards and up: local x = axis
                R = .0098; a.lathe([(R * .80, r * .7), (R * .80, .0220), (R, .0230), (R, L - .0140), (R * 1.25, L - .0100), (R * 1.30, L - .0050), (R * .95, L - .0008), (0, L)] if a.L == 0 else [(.0145, r * .5), (.0145, L)] if a.L == 2 else [(R, r * .7), (R, L - .012), (R * 1.25, L - .006), (0, L)], "wood_oak", a.q(16, 8, 3), axis="x", angle=45)
                if a.L == 0: a.lathe([(R * 1.02, .0205), (R * 1.12, .0212), (R * 1.12, .0236), (R * 1.02, .0243)], "gold_brushed", 16, axis="x")


if __name__ == "__main__": run()
