"""Street cafe pieces after brochure page 14: slatted steel chair, plank table on twin posts, marble bistro table."""
from furniture_outdoor_kit import *

STEEL, WOOD = "metal_black", "wood_walnut"


def bar_x(L, w, h, mat, at, tilt=0, r=.004, q=0, bow=0.0, g=None, **k):
    """slat along x: w across (y), h thick (z); bow = how far the middle sinks along local -z; tilt about x"""
    n = S(q, 6, 3, 1) if bow else 1; x = np.linspace(-L / 2, L / 2, n + 1); sec = rrect(w, h, r, S(q, 2, 1, 1)) if q < 2 else rrect(w, h, 0)
    path = np.stack([x, 0 * x, -bow * (1 - (2 * x / L) ** 2)], 1)
    p = tube(path, None, mat, sec=sec, up=(0, 0, 1), caps=S(q, "bevel", "flat", "flat"), e=.0022, grain=True, uvo=g.off() if g else (0, 0), tint=g.vary(.16, .03) if g else 1.0, **k)
    return p.rx(tilt).move(*at)


def glide(at, r, q, h=.012, d=(0, 0, 1)):
    """plastic end cap of a tube leg, standing on the floor"""
    return lathe([(0, 0), (r * .82, 0), (r * 1.12, h * .25), (r * 1.14, h), (r * .98, h * 1.08)], "plastic_black", seg=S(q, 10, 6, 4)).move(*at) if q < 2 else None


def cafe_chair(q):
    g = Geo(14); r = .0110; X = .2115; n = S(q, 5, 3, 1); sg = S(q, 12, 7, 3)
    # one continuous front leg + seat rail per side, one bent rear leg + back upright
    front = [(X, .248, .004), (X, .2190, .4335), (X, -.172, .4215)]; rear = [(X, -.247, .004), (X, -.166, .5000), (X, -.2325, .8110)]
    for m in (1, -1):
        s = np.array([m, 1, 1])
        g.add(tube(fillet(np.array(front) * s, .058, n), r, STEEL, seg=sg, caps=S(q, "bevel", "flat", None), up=(1, 0, 0)))
        g.add(tube(fillet(np.array(rear) * s, .16, S(q, 14, 6, 1)) if q < 2 else np.array(rear) * s, r, STEEL, seg=sg, caps=S(q, "bevel", "flat", None), up=(1, 0, 0)))
        for y in (.248, -.247): g.add(glide((m * X, y, 0), r, q))
    # seat: rails fall 1.8 deg to the back, slats lie on them, the front one is tilted down (waterfall)
    zr = lambda y: .4335 + (y - .219) * (.0120 / .391) + r
    if q < 2:
        for y in (.150, -.120): g.add(tube([(-X + r * .5, y, zr(y) - r - .001), (X - r * .5, y, zr(y) - r - .001)], .0075, STEEL, seg=S(q, 8, 5, 3), caps=None))
    t, w, gap = .0145, .0560, .0120; y = -.1580; L = .436
    if q == 2: g.add(rbox((L, .385, t), WOOD, (0, .030, zr(.03)), seg=0, grain="x", tint=.86).rx(1.8, (0, .03, zr(.03))))
    else:
        for i in range(5):
            yc = y + w / 2 + i * (w + gap); g.add(bar_x(L, w, t, WOOD, (0, yc, zr(yc) + t / 2 - .0006), 1.8, .0042, q, g=g))
            for m in (1, -1):
                for d in (-.016, .016): g.add(screw((m * X, yc + d, zr(yc) + t - .0008 + d * .031), (0, -.03, 1), .0042, "steel_brushed", q))
        # the sixth slat follows the bend of the front leg (waterfall edge)
        P = resample(fillet(front, .058, 24), 600); T = nrm(np.gradient(P, axis=0)); i = int(np.argmin(np.abs(np.degrees(np.arctan2(T[:, 2], -T[:, 1])) - 33)))
        nf = np.array([0, T[i][2], -T[i][1]]); c = P[i] + nf * (r + t / 2 - .0008); c[0] = 0; g.add(bar_x(L, .040, t, WOOD, c, -33, .0042, q, g=g))
        for m in (1, -1): g.add(screw(c + nf * (t / 2 - .0002) + np.array([m * X, 0, 0]), nf, .0042, "steel_brushed", q))
    # back: four slats on the front of the uprights
    a, b = np.array(rear[1]), np.array(rear[2]); d = nrm(b - a); nf = np.array([0, d[2], -d[1]]); tl = math.degrees(math.atan2(-d[1], d[2]))
    for i, s in enumerate((.0215, .0935, .1655, .2375)):
        c = b - d * s + nf * (r + .0062); c[0] = 0; p = bar_x(L + .002, .0440, .0135, WOOD, (0, 0, 0), 0, .0045, q, bow=.0085 if q < 2 else 0, g=g); g.add(p.rx(-90).rx(tl).move(*c))
        for m in (1, -1): g.add(screw(c + nf * .0064 + np.array([m * X, 0, 0]), nf, .0042, "steel_brushed", q))
    return g


def plank_top(g, L, W, t, z, mat, n, q, r=.0030, gap=.0008, seg=None, tone=(1, 1, 1)):
    """solid boards along x with a fine joint between them, slightly different tint and grain offset each"""
    if q == 2: return g.add(rbox((L, W, t), mat, (0, 0, z), seg=0, grain="x", tint=np.array(tone) * .90))
    wv = g.rng.uniform(.88, 1.12, n); wv = wv / wv.sum() * W; y = -W / 2
    for w in wv:
        g.add(rbox((L, w - gap, t), mat, (0, y + w / 2, z), r=r, seg=S(q, seg or 2, 1, 0), grain="x", uvo=g.off(3), tint=np.array(g.vary(.20, .035)) * tone)); y += w
    return g


def cafe_table_wood(q):
    g = Geo(141); L, W, H, t = 1.40, .75, .74, .038; plank_top(g, L, W, t, H - t, "wood_oak", 6, q, tone=(.86, .63, .555))      # oiled oak, golden brown as on page 14
    if q < 2:
        for m in (1, -1): g.add(rbox((.050, W - .11, .0060), STEEL, (m * .56, 0, H - t - .0055), r=.001, seg=1))   # flat bars that keep the boards together
        for m in (1, -1): g.add(rbox((1.07, .030, .030), STEEL, (0, m * .235, H - t - .0305), r=.003, seg=1))
    for m in (1, -1):
        x = m * .43
        g.add(tube([(x, 0, .012), (x, 0, H - t - (.006 if q < 2 else 0))], None, STEEL, sec=rrect(.080, .080, .009 if q < 2 else 0, S(q, 3, 1, 1)), up=(0, 1, 0), caps=S(q, "flat", "flat", None)))
        foot = np.array([(-.31, -.045), (.31, -.045), (.31, .045), (-.31, .045)]) if q == 2 else rrect(.62, .090, .030, S(q, 5, 2, 1)); g.add(prism(foot[:, ::-1][::-1] + np.array([x, 0]), .005, .0165, STEEL, r=.0025, seg=S(q, 2, 1, 0)))
        if q < 2:
            g.add(prism(rrect(.096, .096, .016, S(q, 4, 1, 1), (x, 0)), .0160, .0215, STEEL, r=.002, seg=1))           # weld collar
            g.add(rbox((.10, .46, .0070), STEEL, (x, 0, H - t - .0375), r=.0015, seg=1))                                # top plate
            for y in (-.275, .275): g.add(lathe([(0, 0), (.0165, 0), (.0185, .0025), (.0165, .0062), (0, .0062)], "plastic_black", seg=S(q, 12, 6, 4)).move(x, y, 0))
        if q == 0:
            for y in (-.255, .255): g.add(screw((x, y, .0160), (0, 0, 1), .0075, "steel_brushed", q))
            for y in (-.19, .19): g.add(screw((x + m * .02, y, H - t - .0375), (0, 0, -1), .0065, "steel_brushed", q))
    return g


def cafe_table_sq(q):
    g = Geo(142); H, t, W = .74, .020, .70
    g.add(prism(rrect(W, W, .045, S(q, 8, 3, 1)), H - t, H, "marble_white", r=S(q, .005, .004, 0), seg=S(q, 3, 1, 0), rb=S(q, .003, .003, 0), uvo=(.31, .17)))
    zt = H - t; col = .030
    if q < 2:   # cast spider under the top
        for a in (45, 135):
            sec = lambda s, w, h: np.array([(s, -w / 2, zt - h), (s, w / 2, zt - h), (s, w / 2 + .004, zt - .0005), (s, -w / 2 - .004, zt - .0005)])
            g.add(loft([sec(s, w, h) for s, w, h in ((-.235, .030, .008), (-.05, .042, .030), (.05, .042, .030), (.235, .030, .008))], STEEL, caps=True, ang=30, wmode="area").rz(a))
        if q == 0:
            for a in range(4): b = math.radians(45 + 90 * a); g.add(screw((.215 * math.cos(b), .215 * math.sin(b), zt - .0088), (0, 0, -1), .005, "steel_brushed", q))
    g.add(lathe([(col, .055), (col, .690)] if q else [(0, .040), (.041, .040), (.041, .072), (.0375, .078), (col, .083), (col, .668), (.036, .674), (.039, .682), (.039, .694)], STEEL, seg=S(q, 24, 12, 5)))
    # four-arm cast base with a rounded back and lifted belly
    def arm(s, w, h, z0, n):
        if q == 2: return np.array([(s, -w / 2, z0), (s, w / 2, z0), (s, w * .3, z0 + h), (s, -w * .3, z0 + h)])
        a = np.radians(np.linspace(0, 180, n)); top = np.stack([np.full(n, s), w / 2 * np.cos(a) * (1 - .12 * np.sin(a)), z0 + .30 * h + .70 * h * np.sin(a) ** .8], 1); return np.r_[[(s, -w / 2, z0 + .002), (s, -w / 2 + .003, z0), (s, w / 2 - .003, z0), (s, w / 2, z0 + .002)], top]
    prof = S(q, ((.010, .066, .064, .010), (.050, .062, .058, .012), (.110, .054, .044, .014), (.170, .050, .034, .012), (.225, .052, .027, .009), (.262, .058, .023, .007), (.284, .058, .020, .006), (.296, .050, .017, .006), (.302, .034, .012, .008)), ((.010, .066, .064, .010), (.110, .054, .044, .014), (.225, .052, .027, .009), (.284, .058, .020, .006), (.302, .040, .012, .007)), ((.0, .066, .064, .006), (.300, .05, .018, .006)))
    for a in range(4):
        g.add(loft([arm(*p, S(q, 9, 5, 2)) for p in prof], STEEL, caps=True, ang=50).rz(45 + 90 * a))
        if q < 2: b = math.radians(45 + 90 * a); g.add(lathe([(0, 0), (.013, 0), (.0155, .002), (.0145, .0085), (0, .0085)], "plastic_black", seg=S(q, 10, 5, 4)).move(.274 * math.cos(b), .274 * math.sin(b), 0))
    if q == 0: g.add(lathe([(0, .010), (.060, .010), (.060, .040), (.054, .056), (.042, .066), (.036, .068)], STEEL, seg=28))
    return g


META = {
    "cafe_chair": {"note": "p14: black steel tube, dark slats; seat height 0.455, stackable; front +y"},
    "cafe_table_wood": {"note": "p14: 38 mm boards on twin black posts; long side along x, seats 4 (chairs at +-y) + 1 per end"},
    "cafe_table_sq": {"note": "white marble bistro table on a four-arm cast base; seats 2-4"},
}

if __name__ == "__main__":
    ids = sys.argv[1:] or list(META)
    for i in ids: save_asset(i, globals()[i], META[i])
