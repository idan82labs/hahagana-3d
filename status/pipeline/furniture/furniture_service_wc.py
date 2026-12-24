"""Sanitary ware and WC fittings. Floor origin (z = 0) at the footprint centre; wall items hang on the wall plane y = -depth/2."""
from furniture_service_kit import *
from furniture_service_parts import *

CER = "ceramic_white"
bez = lambda a, b, c, d, t: (1 - t) ** 3 * a + 3 * (1 - t) ** 2 * t * b + 3 * (1 - t) * t * t * c + t ** 3 * d


def sup(th, e):
    """unit superellipse direction, exponent e"""
    c, s = np.cos(th), np.sin(th); return np.sign(c) * np.abs(c) ** (2 / e), np.sign(s) * np.abs(s) ** (2 / e)


def dshape(w, y0, y1, straight, n, e=2.3, m=3):
    """D-shaped section (CCW from above): back edge at y0, straight sides up to y0 + straight, rounded front at y1"""
    ys = y0 + straight; th = np.linspace(0, PI, n + 1); c, s = sup(th, e); x, y = w / 2 * c, ys + (y1 - ys) * s; side = np.linspace(y0, ys, m + 1)[:-1]
    return np.r_[np.c_[np.full(m, w / 2), side], np.c_[x, y], np.c_[np.full(m, -w / 2), side[::-1]]]


def wc_pan(a, plate=True, sh=0.0, dz=0.0):
    """wall-hung pan with slim closed seat; wall at y = -(0.56 + sh) / 2. sh lengthens the neck (0.70 m accessible pan), dz raises the pan"""
    y0 = -.28 - sh / 2; W0 = "steel_brushed"; a.push(0, 0, dz)
    R = np.array([[.17, .066, .215], [.205, .072, .235], [.285, .102, .262], [.375, .160, .292], [.455, .235, .320], [.512, .312, .342], [.540, .378, .354]])   # reach from the wall, z, width
    n, m = (26, 13) if a.L == 0 else (14, 7) if a.L == 1 else (6, 3); pr = spline(R, 4)[:: 24 // (m - 1) if a.L else 2]
    pr = np.r_[pr[:-1], R[-1:]] if not np.allclose(pr[-1], R[-1]) else pr
    ring = lambda d, z, w: np.c_[dshape(w, y0, y0 + d + sh * d / .54, d * .46 + sh * d / .54, n), np.full(n + 7, z)]
    G = [ring(d, z, w) for d, z, w in pr]; d, z, w = R[-1]
    G += [ring(d - .001, .391, w - .002), ring(d - .004, .3955, w - .008), ring(d - .012, .397, w - .024)] if a.L == 0 else [ring(d - .004, .397, w - .008)]
    a.loft(CER, G, crease=48)
    if a.L < 2: a.loft(CER, [np.c_[dshape(.20, y0, y0 + .155, .07, n), np.full(n + 7, z)] for z in (.058, .068)], crease=50)   # raised foot of the pan
    # seat and lid
    def pad(d0, d1, w, zs, mat):   # rounded back corners
        o = np.r_[dshape(w, y0 + d0 + sh, y0 + d1 + sh, (d1 - d0) * .42, n)]; o = np.array(round2(o, [.018 if i in (0, len(o) - 1) else 0 for i in range(len(o))], 3 if a.L == 0 else 1)); c = o.mean(0); return [np.c_[o if q == 0 else inset(o, q) if q <= .013 else c + (inset(o, .013) - c) * (1 - (q - .013) / (w / 2 - .013)), np.full(len(o), z)] for q, z in zs]
    if a.L == 2: a.loft("plastic_white", pad(.085, .546, .362, ((0, .400), (0, .430), (.012, .437)), 0), crease=50)
    else:
        a.loft("plastic_white", pad(.088, .543, .356, ((.006, .4005), (0, .404), (0, .412), (.004, .4155)) if a.L == 0 else ((0, .4005), (0, .4155)), 0), crease=50)
        a.loft("plastic_white", pad(.082, .548, .364, ((.004, .4178), (0, .4205), (0, .4275), (.0015, .4310), (.005, .4335), (.013, .4350), (.05, .4368), (.10, .4374)) if a.L == 0 else ((0, .4178), (0, .4290), (.006, .4345), (.06, .437)), 0), crease=50)
        for s in (-1, 1):
            a.cyl("chrome", (s * .078 - .021, y0 + sh + .070, .4135), .0105, .042, 18, b=.0015, axis="x"); a.cyl("chrome", (s * .078, y0 + sh + .070, .396), .0085, .012, 14)
            if a.L == 0: a.cyl("rubber_black", (s * .11, y0 + sh + .41, .3965), .006, .0045, 10); w_ = np.interp(.215, pr[:, 1], pr[:, 2]); a.cyl("chrome", (s * (w_ / 2 - .004), y0 + .055, .215), .0085, .007, 16, b=.0015, axis="x" if s > 0 else "-x")
    a.pop()
    if plate:   # dual flush plate on the wall / cistern boxing
        z = 1.0
        if a.L == 2: a.box(W0, (0, y0 + .006, z - .082), (.246, .012, .164), 0, skip="y"); return
        a.extrude_y(W0, rrect(.246, .164, .010, a.seg(4, 2), c=(0, z)), y0, y0 + .010, b=.0025, bot=True)
        for x0, x1 in ((-.103, .018), (.021, .103)): a.extrude_y(W0, rrect(x1 - x0, .112, .005, a.seg(3, 1), c=((x0 + x1) / 2, z)), y0 + .0085, y0 + .0135, b=.0016)
        a.box("metal_black", (0, y0 + .0102, z - .058), (.210, .0008, .116), 0, skip="y") if a.L == 0 else patch(a, "metal_black", 0, y0 + .010, z, .210, .116, off=.0018)      # joint around the two keys


def urinal(a):
    """egg-shaped wall urinal, lip at 0.64, sensor plate above; wall at y = -0.175"""
    yw = -.175; K = (44, 24, 12)[a.L]; th = np.linspace(0, 2 * PI, K + 1)[:-1] - PI / 2
    c, s = sup(th, 2.35); up = (s + 1) / 2
    S = np.stack([.166 * c * (1 - .10 * up), np.full(K, yw), .835 + .315 * s], 1)                      # outline on the wall
    c2, s2 = sup(th, 2.15); u2 = (s2 + 1) / 2; L = np.stack([.156 * c2 * (1 - .16 * u2 ** 1.4), -.108 + .272 * (1 - u2) ** 1.55, .640 + .485 * u2], 1)   # lip line
    r = .0085; T = unit(np.roll(L, -1, 0) - np.roll(L, 1, 0)); ctr = np.stack([np.zeros(K), L[:, 1], lerp(.80, .92, u2)], 1); I = ctr - L; I = unit(I - np.sum(I * T, 1, keepdims=True) * T); N = np.cross(T, I); N *= np.where((N[:, 1] + N[:, 2]) < 0, -1, 1)[:, None]
    no, nl, ni = ((9, 5, 11), (5, 2, 6), (2, 1, 3))[a.L]; G = []
    P1 = S + np.stack([S[:, 0] * .04, .58 * (L[:, 1] - yw), -.018 * (1 - up)], 1); P2 = np.stack([lerp(L[:, 0], S[:, 0], .95), L[:, 1] - .016 - .050 * (1 - up), lerp(L[:, 2], S[:, 2], .72)], 1)
    for t in np.linspace(0, 1, no + 1)[:-1]: G.append(bez(S, P1, P2, L, t))
    C = L + I * r
    for q in np.linspace(0, PI, nl + 1): G.append(C - I * r * cos(q) + N * r * sin(q))
    Li = G[-1]; dc = V3(0, -.052, .598); D = np.stack([.030 * np.cos(th), dc[1] - .030 * np.sin(th) * .55, dc[2] + .030 * np.sin(th) * .45], 1); D = np.stack([.032 * np.cos(th), dc[1] - .032 * np.sin(th), np.full(K, dc[2])], 1)
    Q1 = Li - N * np.where(u2 > .5, .045, .040)[:, None] + I * .004; Q2 = np.stack([D[:, 0] * 3.2, lerp(.055, -.158, smoothstep(u2 * 1.6)), lerp(.600, .665, u2)], 1)
    for t in np.linspace(0, 1, ni + 1)[1:]: G.append(bez(Li, Q1, Q2, D, t))
    a.loft(CER, np.array(G), crease=70, cap0=False, cap1=True, flip=_flip(G))
    if a.L < 2:
        a.lathe("chrome", [(.030, 0), (.029, .003), (.020, .0065), (.007, .008), (0, .008)], 24, (0, dc[1], dc[2] - .001), "z", crease=50)
        if a.L == 0:
            for i in range(6): q = rad(60 * i); a.cyl("metal_black", (.016 * cos(q), dc[1] + .016 * sin(q), dc[2] + .0068), .0034, .0008, 8)
        with a.at(0, yw, 1.30): a.extrude_y("steel_brushed", rrect(.10, .10, .008, a.seg(4, 2)), 0, .009, b=.002); a.extrude_y("screen_off", rrect(.052, .022, .0105, a.seg(8, 3), c=(0, .006)), .0088, .0100, b=0)
        if a.L == 0: a.cyl("led_status_red", (.016, yw + .0098, 1.306), .0013, .0007, 8, axis="y")
    else: a.box("steel_brushed", (0, yw + .005, 1.25), (.10, .010, .10), 0, skip="y")


def _flip(G):
    """orientation of a ring loft: make the first skin point away from the body axis"""
    G = np.asarray(G); m = len(G) // 3; c = G[m].mean(0); n = np.cross(G[m, 1] - G[m, 0], G[m + 1, 0] - G[m, 0]); return bool(n @ (G[m, 0] - c) < 0)


def tap(a, x, y, z, reach=.125, h=.15, mat=STEEL, sensor=True):
    """deck-mounted sensor tap, spout towards +y"""
    if a.L == 2: a.box(mat, (x, y, z), (.036, .036, h), 0, skip="z"); a.box(mat, (x, y + reach / 2, z + h - .026), (.026, reach, .022), 0); return
    a.cyl(mat, (x, y, z), .0245, .004, 28, b=.0012); a.cyl(mat, (x, y, z + .0035), .0195, h - .0035, 28, b=.003)
    a.tube(mat, fillet([(x, y + .008, z + h - .024), (x, y + reach - .012, z + h - .034), (x, y + reach, z + h - .052)], .014, 4 if a.L == 0 else 2), .0118, 16)
    if a.L == 0:
        a.cyl("plastic_grey", (x, y + reach + .0006, z + h - .0534), .0085, .004, 14); a.cyl("screen_off", (x, y + .0188, z + .062), .0068, .0016, 14, axis="y") if sensor else None


def soap_pump(a, x, y, z, mat=STEEL):
    if a.L == 2: a.box(mat, (x, y, z), (.02, .04, .085), 0, skip="z"); return
    a.cyl(mat, (x, y, z), .020, .004, 24, b=.001); a.cyl(mat, (x, y, z + .003), .0085, .052, 16); a.cyl(mat, (x, y, z + .052), .0135, .030, 20, b=.003); a.tube(mat, [(x, y, z + .066), (x, y + .060, z + .066), (x, y + .070, z + .058)], .0052, 10)


def bowl(a, cx, cy, zt, rx, ry, depth, mat=CER, e=2.35, rim=0.0, dr=.023):
    """inside of a basin: superellipse rings from the rim down to the waste"""
    K = (48, 28, 12)[a.L]; th = np.linspace(0, 2 * PI, K + 1)[:-1]; c, s = sup(th, e); prof = [(1.0, 0), (.985, .10), (.955, .30), (.90, .52), (.80, .72), (.64, .86), (.42, .945), (.2, .985)] if a.L == 0 else [(1.0, 0), (.95, .32), (.80, .72), (.45, .94)] if a.L == 1 else [(1, 0), (.75, .8)]
    G = [np.stack([cx + rx * k * c, cy + ry * k * s, np.full(K, zt - depth * q)], 1) for k, q in prof]; G.append(np.stack([cx + dr * np.cos(th), cy + dr * np.sin(th), np.full(K, zt - depth)], 1))
    a.loft(mat, G, crease=70, cap0=False, cap1=True)
    if a.L < 2:   # outer shell (closes the body for shadows and low view points)
        q = .010; a.loft(mat, [np.stack([cx + (rx * k + q) * c, cy + (ry * k + q) * s, np.full(K, zt - z)], 1) for k, z in ((.30, depth + q), (.74, depth * .86 + q), (.93, depth * .55), (1.0, .0004))], crease=70, cap0=True, cap1=False)
    if a.L < 2: a.lathe("chrome", [(dr * 1.18, 0), (dr * 1.12, .0025), (dr * .8, .0032), (dr * .74, .001)], 24, (cx, cy, zt - depth - .0002), crease=60); a.lathe("chrome", [(dr * .70, .0008), (dr * .66, .0052), (dr * .4, .0070), (0, .0074)], 20, (cx, cy, zt - depth), crease=50)


def basin_counter(a, w=.80, d=.44):
    """terrazzo vanity module with an undermounted ceramic bowl; modules butt seamlessly in x; wall at y = -d/2, counter top z = 0.86"""
    y0, y1, zt = -d / 2, d / 2, .86; ap, th = .110, .020; T = "terrazzo"; rx, ry = .225, min(.150, d / 2 - .080); cy = y1 - .044 - ry
    K = (48, 28, 12)[a.L]; c, s = sup(np.linspace(0, 2 * PI, K + 1)[:-1], 2.35); e = .0025 if a.L < 2 else 0
    # top plate (ends sharp), mitred front apron, upstand
    a.extrude(T, [(-w / 2, y0), (w / 2, y0), (w / 2, y1 - e), (-w / 2, y1 - e)], zt - th, zt, holes=[np.c_[rx * c, cy + ry * s]] if a.L < 2 else (), b=0, hole_b=.003, bot=a.L < 2)
    a.extrude_x(T, round2([(y1 - .018, zt - ap), (y1, zt - ap), (y1, zt - .00001), (y1 - e, zt - .00001), (y1 - e, zt - th), (y1 - .018, zt - th)], 0) if a.L == 2 else [(y1 - .018, zt - ap), (y1 - .0015, zt - ap), (y1, zt - ap + .0015), (y1, zt - .0025), (y1 - .0007, zt - .0007), (y1 - e, zt), (y1 - e, zt - th), (y1 - .018, zt - th)], -w / 2, w / 2, crease=50)
    a.box(T, (0, y0 + .008, zt), (w, .016, .020), .0015, skip="z", sharp="xXy")
    if a.L == 2: a.extrude("ceramic_white", np.c_[rx * c, cy + ry * s], zt + .001, zt + .002, bot=False)
    else: bowl(a, 0, cy, zt - th - .0015, rx + .004, ry + .004, .112); a.lathe("chrome", [(.0085, 0), (.0085, .002), (.006, .0024), (.0055, .0005)], 18, (0, cy - ry * .965, zt - .062), "y", exact=True) if a.L == 0 else None
    # oak service panel below, set back
    pz0, pz1 = .30, zt - ap - .008; yp = y1 - .036; reeded(a, "wood_oak", -w / 2 + .001, w / 2 - .001, yp, pz0, pz1, .0267, .009, .014)     # clears the bowl by more than 20 mm
    if a.L < 2:
        for q in (-1, 1): a.box("metal_black", (q * (w / 2 - .06), (y0 + yp - .026) / 2, zt - th - .040), (.030, yp - .026 - y0, .038), .0015); a.box("metal_black", (q * (w / 2 - .06), yp - .031, pz0 + .03), (.030, .016, pz1 - pz0 - .03), 0)
        a.cyl("chrome", (0, cy, zt - .245), .022, .10, 18); a.tube("chrome", fillet([(0, cy, zt - .24), (0, cy, zt - .33), (0, cy - .12, zt - .33), (0, y0, zt - .33)], .03, 3), .016, 14)
    tap(a, 0, y0 + .062, zt); soap_pump(a, .175, y0 + .058, zt)


def mirror_wall(a, w=1.0, h=1.1, z0=1.0, led="lamp_common"):
    """framed mirror with a frosted LED band; wall at y = -0.015"""
    f, d = .010, .030; M = "metal_black"
    a.sweep(M, round2([(0, -d / 2), (f, -d / 2), (f, d / 2 - .004), (f - .002, d / 2), (0, d / 2)], [0, 0, 0, .001, .002], 1 if a.L == 0 else 0), rect_path(-w / 2, w / 2, z0, z0 + h), closed=True)
    a.pane("mirror", -w / 2 + f - .001, w / 2 - f + .001, z0 + f - .001, z0 + h - f + .001, d / 2 - .0065, kind=0)
    zl = z0 + h - .075; a.box(led, (0, d / 2 - .0050, zl), (w - .12, .003, .022), 0, skip="y")
    if a.L == 0: a.sweep("alu_silver", [(0, 0), (.0016, 0), (.0016, .0042), (0, .0042)], rect_path(-w / 2 + .0584, w / 2 - .0584, zl - .0016, zl + .0236, d / 2 - .0065), closed=True, crease=30)
    a.box("panel_dark", (0, -d / 2 + .003, z0 + .004), (w - .012, .004, h - .008), 0, skip="xXzZ") if a.L == 0 else None


def basin_acc(a):
    """accessible wall-hung basin: concave front, flat underside for knee space, long lever tap; rim z = 0.85, wall at y = -0.225"""
    y0, W, D, zt = -.225, .55, .45, .85; K = (56, 28, 14)[a.L]; th = np.linspace(0, 2 * PI, K + 1)[:-1] + PI / K; c, s = sup(th, 5.0)
    def O(k, dy=0.0, conc=1.0):
        x = W / 2 * k * c; y = D / 2 * k * s; y = np.where(s > 0, y - conc * .024 * np.clip(1 - (x / (.21 * k)) ** 2, 0, 1) ** 2, y); return x, np.maximum(y + dy, y0)
    G = []; ring = lambda xy, z: G.append(np.stack([xy[0], xy[1], np.full(K, z)], 1))
    und = [(.16, -.05, .700), (.36, -.045, .704), (.60, -.03, .716), (.80, -.016, .738), (.925, -.006, .770), (.975, -.002, .800), (.992, 0, .826)] if a.L == 0 else [(.16, -.05, .700), (.60, -.03, .716), (.925, -.006, .770), (.992, 0, .826)] if a.L == 1 else [(.5, -.03, .705), (.96, -.002, .79)]
    for k, dy, z in und: ring(O(k, dy, k), z)
    if a.L < 2:
        for k, z in ((1.0, .842), (.997, .8475), (.985, .850)) if a.L == 0 else ((1.0, .846), (.985, .850)): ring(O(k), z)
    else: ring(O(1), zt)
    # bowl: superellipse, deck for the tap at the back
    b, q = sup(th, 2.9); B = lambda k, z, y=.026: G.append(np.stack([.212 * k * b, y + .142 * k * q, np.full(K, z)], 1))
    for k, z in ((1.03, .8497), (1.0, .8478), (.985, .842), (.965, .825), (.93, .800), (.86, .776), (.72, .760), (.50, .752), (.28, .749)) if a.L == 0 else ((1.03, .8497), (.985, .842), (.93, .800), (.72, .760), (.28, .749)) if a.L == 1 else ((1.0, .8497), (.80, .765)): B(k, z)
    G.append(np.stack([.022 * np.cos(th), .026 + .022 * np.sin(th), np.full(K, .7475)], 1)); a.loft(CER, G, crease=62)
    if a.L == 2: a.box("chrome", (0, y0 + .05, zt), (.03, .03, .10), 0, skip="z"); a.box("chrome", (0, y0 + .11, zt + .07), (.022, .12, .018), 0); return
    dr = .022; a.lathe("chrome", [(dr * 1.18, 0), (dr * 1.12, .0025), (dr * .8, .0032), (dr * .74, .001)], 24, (0, .026, .7474), crease=60); a.lathe("chrome", [(dr * .70, .0008), (dr * .66, .0052), (dr * .4, .0070), (0, .0074)], 20, (0, .026, .7474), crease=50)
    a.tube("chrome", fillet([(0, .01, .705), (0, -.01, .640), (0, -.13, .628), (0, y0, .628)], .04, 4 if a.L == 0 else 2), .016, 16); a.cyl("chrome", (0, y0, .628), .034, .006, 26, b=.0015, axis="y")
    # lever tap
    M = "chrome"; yt = y0 + .058; a.cyl(M, (0, yt, zt - .001), .0265, .005, 28, b=.0015); a.cyl(M, (0, yt, zt + .003), .0215, .072, 28, b=.002, r2=.0205)
    a.tube(M, fillet([(0, yt + .006, zt + .040), (0, yt + .125, zt + .074), (0, yt + .140, zt + .060)], .012, 3), .0115, 16); a.lathe(M, [(.0205, 0), (.0215, .004), (.0215, .016), (.018, .024), (.009, .028), (0, .0285)], 28, (0, yt, zt + .0755), crease=50)
    a.tube(M, fillet([(0, yt, zt + .092), (0, yt + .070, zt + .106), (0, yt + .195, zt + .112)], .03, 3), [.0062] * 1 + [.0062] * 4 + [.0085], 12, caps="round") if a.L == 0 else a.tube(M, [(0, yt, zt + .092), (0, yt + .070, zt + .106), (0, yt + .195, zt + .112)], .0075, 10)
    for x in (-.10, .10):   # stop valves and braided hoses
        a.cyl(M, (x, y0, .555), .009, .035, 14, axis="y"); a.cyl(M, (x, y0, .555), .021, .004, 20, b=.001, axis="y"); a.cyl(M, (x, y0 + .030, .555), .0125, .022, 12, b=.002, axis="y"); a.cyl(M, (x, y0 + .022, .555), .0065, .026, 12)
        a.tube("chrome", spline([(x, y0 + .022, .578), (x, y0 + .022, .63), (x * .55, y0 + .040, .70), (x * .12, y0 + .056, .765)], 5 if a.L == 0 else 2), .0052, 10)


def grab_bars(a, x=.35, reach=.70, sides=(-1, 1)):
    """pair of fold-down support rails next to the accessible WC; wall at y = -0.35, top of rail 0.85"""
    y0, r = -.35, .016; zt, zb = .85 - r, .70; M = STEEL
    for s in sides:
        X = s * x
        if a.L == 2:
            a.box(M, (X, y0 + .006, .64), (.10, .012, .25), 0, skip="y"); a.tube(M, [(X, y0 + .02, zt), (X, y0 + reach - r, zt), (X, y0 + reach - r, zb), (X, y0 + .02, zb)], r, 5, exact=True); continue
        with a.at(X, y0, .765): a.extrude_y(M, rrect(.10, .25, .012, a.seg(5, 2)), -.015, .008, b=.002)   # spacer reaches 15 mm into the wall
        for q in (-1, 1): a.box(M, (X + q * .0245, y0 + .034, .655), (.005, .054, .222), .0015)
        a.cyl(M, (X - .031, y0 + .044, zb), .0075, .062, 14, axis="x", b=.001); a.box(M, (X, y0 + .046, .672), (.040, .034, .186), .004)
        a.tube(M, fillet([(X, y0 + .052, zt), (X, y0 + reach - r, zt), (X, y0 + reach - r, zb), (X, y0 + .052, zb)], .058, 9 if a.L == 0 else 4), r, 18)
        if a.L == 0:
            for dz in (-.098, .098):
                for dx in (-.036, .036): a.screw((X + dx, y0 + .008, .765 + dz), .0055)
            a.box("plastic_black", (X, y0 + .064, zt - .0165), (.026, .004, .033), 0)
    # roll holder clipped on the left rail
    X = -x; Y = y0 + .50
    if a.L == 2 and len(sides) == 2: a.cyl("paper", (X + .042, Y, zb - .032), .0555, .10, 8, axis="x", exact=True)
    if a.L < 2 and len(sides) == 2:
        a.box(M, (X + .010, Y, zb - .026), (.044, .030, .044), .003); a.cyl(M, (X + .02, Y, zb - .020), .0085, .135, 14, axis="x", b=.002)
        a.lathe("paper", [(.020, 0), (.054, 0), (.0555, .002), (.0555, .098), (.054, .100), (.020, .100)], 36, (X + .042, Y, zb - .032), "x", crease=40); a.lathe("cork", [(.020, .100), (.020, 0)], 24, (X + .042, Y, zb - .032), "x")
        if a.L == 0: a.box("paper", (X + .092, Y - .0550, zb - .032 - .085), (.098, .0007, .085), 0)


HPL = .013


def _plate(a, ring, y0, y1, face="door_wood", core="laminate_dark"):
    """compact laminate board parallel to xz with a dark core edge"""
    a.extrude_y(core, ring, y0, y1, b=.0012, mat_top=face, mat_bot=face, grain="z")


def wc_partition(a, w=.9, d=1.5, h=2.05, open_=0.0, vacant=True, side=True):
    """one cubicle: side wall at -x, front with door at +y (opens inwards, hinge at -x), wall behind at y = -d/2"""
    F, S, C = "door_wood", "laminate_white", "laminate_dark"; z0, z1 = .15, h - .030; yf = d / 2 - HPL / 2; pl, pr = .070, .056; g = .003; x0, x1 = -w / 2, w / 2; j = .0008
    b0, b1 = yf - HPL / 2, yf + HPL / 2; R = lambda l, r: [(l, z0), (r, z0), (r, z1), (l, z1)]
    a.push(s=(-1, 1, 1))     # the front is drawn with the hinge at +x and mirrored
    _plate(a, R(x0 + j, x0 + pl), b0, b1); _plate(a, R(x1 - pr, x1 - j), b0, b1)
    L, D = x0 + pl + g, x1 - pr - g; lw = D - L
    with a.at(D + g / 2, yf - HPL / 2, 0, rz=open_):       # leaf, pivot at the hinge line (inner face)
        X0, X1 = -g / 2 - lw, -g / 2; _plate(a, R(X0, X1), 0, HPL)
        xk = X0 + .055
        if a.L < 2:
            for q in (0, 1):   # knob set and indicator / thumb turn
                with side_frame(a, xk, HPL if q == 0 else 0, 1.02, 1 if q == 0 else -1):
                    a.cyl(STEEL, (0, 0, 0), .026, .004, 28, b=.001, axis="y")
                    if q == 0 and a.L == 0:
                        t = np.linspace(rad(25), rad(155), 11); flat(a, "sign_exit_green" if vacant else "door_red", [(.019 * cos(i), .019 * sin(i)) for i in t] + [(.0095 * cos(i), .0095 * sin(i)) for i in t[::-1]], .0046); a.cyl(STEEL, (0, .004, 0), .0065, .0012, 14, axis="y"); a.box("metal_black", (0, .0054, -.0007), (.0085, .0006, .0014), 0)
                    elif q: a.cyl(STEEL, (0, .004, 0), .010, .012, 18, b=.001, axis="y"); a.box(STEEL, (0, .020, -.017), (.010, .010, .034), .002)
                    with a.at(0, 0, -.095): a.cyl(STEEL, (0, 0, 0), .011, .020, 16, axis="y"); a.cyl(STEEL, (0, .018, 0), .0175, .013, 26, b=.0025, axis="y")
            with a.at(X0 + lw / 2, 0, 1.66, rz=180):        # coat hook on the inside
                a.box(STEEL, (0, .002, -.03), (.022, .004, .060), .001); a.tube(STEEL, fillet([(0, .003, -.012), (0, .034, -.018), (0, .042, .010)], .012, 3), .0045, 10, caps="round")
        for z in (.36, 1.74):
            if a.L < 2:
                a.box(STEEL, (X1 - .030, -.0022, z - .045), (.052, .004, .090), .001)
                for q in (-.028, .028): a.cyl(STEEL, (X1 - .034, HPL, z + q), .0075, .0025, 16, b=.0008, axis="y")
    if a.L < 2:
        for z in (.36, 1.74):
            a.cyl(STEEL, (D + g / 2, b0 - .0075, z - .045), .0075, .090, 14, b=.0008); a.box(STEEL, (x1 - pr + .029, b0 - .0022, z - .045), (.050, .004, .090), .001)
            for q in (-.028, .028): a.cyl(STEEL, (x1 - pr + .034, b1, z + q), .0075, .0025, 16, b=.0008, axis="y")
        a.box("alu_silver", (x0 + pl - .006, b0 - .006, z0), (.026, .012, z1 - z0), .001); a.box("rubber_black", (x0 + pl + .0075, b0 - .0015, z0 + .02), (.004, .003, z1 - z0 - .04), 0)   # strike profile inside
    a.pop()
    # side wall
    sy0, sy1 = -d / 2 + .003, b0 - .0005
    if side:
      with a.at(x0, 0, 0, rz=90): _plate(a, [(sy0, z0), (sy1, z0), (sy1, z1), (sy0, z1)], -HPL / 2, HPL / 2, S)
    if a.L < 2 and side:
        for q in (-1, 1):   # wall channel and front angle
            a.box("alu_silver", (x0 + q * (HPL / 2 + .0011), -d / 2 + .013, z0), (.0022, .026, z1 - z0), .0005); a.box("alu_silver", (x0 + q * (HPL / 2 + .0011), sy1 - .011, z0), (.0022, .022, z1 - z0), .0005)
    # head rail over the front and the side wall
    hr = [(-.017, 0), (.017, 0), (.017, .034), (.011, .040), (-.011, .040), (-.017, .034)]; q = .0015 if a.L == 0 else 0
    a.extrude_x("alu_silver", [(yf + u, z1 - .010 + v) for u, v in round2(hr, q, 1)], x0 + j, x1 - j, crease=30); side and a.box("alu_silver", (x0, (sy0 + b0 - .012) / 2, z1 - .010), (.022, b0 - .012 - sy0, .030), .002)
    # adjustable feet
    for x, y in ((x0 + pr * .5, yf), (x1 - pl * .5, yf), *(((x0, -.30),) if side else ())):
        if a.L == 2: a.box(STEEL, (x, y, 0), (.022, .022, z0), 0, skip="zZ"); continue
        a.lathe(STEEL, [(.030, 0), (.030, .004), (.026, .007), (.011, .010), (.011, .080)], 28, (x, y, 0), crease=40); a.cyl(STEEL, (x, y, .078), .0135, z0 - .090, 22, b=.001); side = (.05, HPL + .008) if y > 0 else (HPL + .008, .05); a.box(STEEL, (x, y, z0 - .013), (side[0], side[1], .034), .0015)
    # roll holder on the side wall (the caller's wall if side = False)
    if a.L < 2:
        with a.at(x0 + HPL / 2, -.18, .72, rz=-90):    # local +y = into the cubicle (+x)
            a.box(STEEL, (0, .004, -.02), (.060, .008, .050), .0015); a.tube(STEEL, fillet([(0, .006, .010), (0, .068, .010)], .01, 2), .006, 10); a.cyl(STEEL, (-.072, .068, .010), .0065, .144, 14, axis="x", b=.001)
            a.lathe("paper", [(.020, 0), (.054, 0), (.0555, .002), (.0555, .098), (.054, .100), (.020, .100)], 36, (-.050, .068, -.003), "x", crease=40); a.lathe("cork", [(.020, .100), (.020, 0)], 24, (-.050, .068, -.003), "x")
            if a.L == 0: a.box("paper", (0, .068 - .0555, -.003 - .10), (.098, .0007, .10), 0)
            if a.L == 0: a.extrude_x(STEEL, [(.012 + .061 * cos(rad(t)) + .056, -.003 + .061 * sin(rad(t))) for t in np.linspace(200, 80, 10)] + [(.012 + .0595 * cos(rad(t)) + .056, -.003 + .0595 * sin(rad(t))) for t in np.linspace(80, 200, 10)], -.055, .055, crease=40)


def wc_partition_end(a, d=1.5, h=2.05):
    """closing side wall for the last cubicle: x = 0 is the panel centre line, same y as wc_partition"""
    z0, z1 = .15, h - .030; b0 = d / 2 - HPL; sy0, sy1 = -d / 2 + .003, d / 2
    with a.at(rz=90): _plate(a, [(sy0, z0), (sy1, z0), (sy1, z1), (sy0, z1)], -HPL / 2, HPL / 2, "laminate_white")
    if a.L < 2:
        for q in (-1, 1): a.box("alu_silver", (q * (HPL / 2 + .0011), -d / 2 + .013, z0), (.0022, .026, z1 - z0), .0005)
    a.box("alu_silver", (0, (sy0 + sy1 + .010) / 2, z1 - .010), (.022, sy1 + .010 - sy0, .030), .002)
    for y in (-.30, d / 2 - .10):
        if a.L == 2: a.box(STEEL, (0, y, 0), (.022, .022, z0), 0, skip="zZ"); continue
        a.lathe(STEEL, [(.030, 0), (.030, .004), (.026, .007), (.011, .010), (.011, .080)], 28, (0, y, 0), crease=40); a.cyl(STEEL, (0, y, .078), .0135, z0 - .090, 22, b=.001); a.box(STEEL, (0, y, z0 - .013), (HPL + .008, .05, .034), .0015)


def urinal_divider(a, d=.42, h=.90, z0=.50):
    """compact laminate screen between urinals; wall at y = -d/2"""
    with a.at(rz=90): _plate(a, rrect(d, h, (.10, 0, 0, .10), a.seg(8, 2), c=(0, z0 + h / 2)), -HPL / 2, HPL / 2, "door_wood")
    if a.L < 2:
        for z in (z0 + .12, z0 + h - .12):
            a.box(STEEL, (0, -d / 2 + .003, z - .03), (.060, .006, .060), .0015); [a.box(STEEL, (q * (HPL / 2 + .003), -d / 2 + .026, z - .025), (.006, .046, .050), .0015) for q in (-1, 1)]
            if a.L == 0: a.cyl(STEEL, (HPL / 2 + .005, -d / 2 + .030, z), .006, .003, 14, b=.001, axis="x"); a.cyl(STEEL, (-HPL / 2 - .005, -d / 2 + .030, z), .006, .003, 14, b=.001, axis="-x")


def hand_dryer(a, w=.30, d=.23, h=.70, z0=.35):
    """hands-in air blade dryer, wall at y = -d/2"""
    y0 = -d / 2; zt = z0 + h; M, K = "metal_white", "plastic_black"
    P = [(y0, z0 + .030), (y0 + .020, z0), (y0 + .110, z0), (y0 + .165, z0 + .10), (y0 + .222, z0 + .40), (y0 + .230, z0 + .505), (y0 + .222, z0 + .560), (y0 + .196, z0 + .572), (y0 + .172, z0 + .545), (y0 + .150, z0 + .400), (y0 + .112, z0 + .345), (y0 + .092, z0 + .400), (y0 + .104, z0 + .600), (y0 + .098, z0 + .672), (y0 + .070, zt), (y0, zt)]
    r = [.010, .015, .06, .12, .10, .04, .018, .014, .016, .05, .022, .05, .06, .022, .030, 0]
    a.extrude_x(M, round2(P, r, 5 if a.L == 0 else 2 if a.L == 1 else 0), -w / 2, w / 2, b=.010 if a.L < 2 else 0, crease=40, n=4 if a.L == 0 else None)
    if a.L == 2: return
    # black nozzle lips inside the slot
    for y, z, t in ((y0 + .1655, z0 + .515, 11), (y0 + .1005, z0 + .560, -5)):
        with a.at(0, y, z, rx=t): a.box(K, (0, 0, -.008), (w - .040, .006, .016), .002)
        if a.L == 0: a.box("steel_brushed", (0, y + (-.0032 if t > 0 else .0032), z - .0012), (w - .060, .0012, .0024), 0)
    if a.L == 0:
        with a.at(0, y0 + .1035, z0 + .655, rx=0): a.box("led_status_blue", (0, -.0006, -.0015), (.055, .0030, .0030), 0)
        for i in range(9): a.box(K, (0, y0 + .045 + .0075 * i, z0 - .0004), (w - .08, .0036, .002), 0)
        a.box("alu_silver", (0, y0 + .2126, z0 + .335), (.050, .0016, .012), .0003, rx=-10.6)


def towel_dispenser(a, w=.28, d=.115, h=.36, z0=1.10):
    """folded paper towel dispenser, wall at y = -d/2"""
    y0 = -d / 2; M = STEEL
    if a.L == 2: a.extrude_x(M, [(y0, z0), (y0 + d, z0), (y0 + d, z0 + h - .050), (y0 + d - .032, z0 + h), (y0, z0 + h)], -w / 2, w / 2, b=0, crease=30, grain="y"); a.box("metal_black", (0, y0 + d + .0010, z0 + .13), (.012, .002, .085), 0, skip="y"); a.box("paper", (0, y0 + .078, z0 - .068), (.15, .003, .068), 0, skip="Z"); return
    a.extrude_x(M, round2([(y0, z0 + .012), (y0 + .030, z0), (y0 + d, z0), (y0 + d, z0 + h - .045), (y0 + d - .035, z0 + h), (y0, z0 + h)], [0, .004, .010, .02, .02, 0], 4 if a.L == 0 else 1), -w / 2, w / 2, b=.0025, grain="y")      # vertical satin finish
    a.box("metal_black", (0, y0 + .072, z0 - .0006), (.17, .046, .002), 0)
    n, m = (9, 7) if a.L == 0 else (4, 4); a.grid("paper", [[(x, y0 + .072 + .010 * sin(5 * v) * v, z0 + .004 - .075 * v + .004 * cos(x * 40) * v) for x in np.linspace(-.075, .075, n)] for v in np.linspace(0, 1, m)], thick=.0006); a.box("metal_black", (0, y0 + d + .0003, z0 + .13), (.012, .0012 if a.L == 0 else .002, .085), 0)
    if a.L == 0:
        a.cyl("chrome", (0, 0, z0 + h - .0006), .006, .002, 14, b=.0006)


W = "origin on the floor at the footprint centre; wall plane at y = -depth/2 (y = {}); faces +y; "
P0 = "one cubicle: side wall centre line at x=-w/2, front (door 0.77 clear, opens inwards, hinge at -x) at y=+0.75, wall behind at y=-0.75; repeat at pitch w, close the row with wc_partition_end or a wall; "
ASSETS = [
    dict(id="wc_pan", fn=wc_pan, size=[.37, .56, .42], mount="wall+floor", note=W.format("-0.28") + "wall hung with closed lid; dual flush plate on the wall behind at z 0.92-1.08 (needs a wall or cistern boxing at least 1.12 high)"),
    dict(id="wc_pan_noplate", fn=wc_pan, kw=dict(plate=False), size=[.37, .56, .42], mount="wall+floor", variant_of="wc_pan", note="wc_pan without the flush plate"),
    dict(id="wc_pan_acc", fn=wc_pan, kw=dict(sh=.14, dz=.045), size=[.37, .70, .48], mount="wall+floor", variant_of="wc_pan", note=W.format("-0.35") + "accessible pan: 0.70 projection, seat 0.48 high; use where the plan gives a depth of 0.70, together with grab_bars"),
    dict(id="urinal", fn=urinal, size=[.35, .35, .65], mount="wall", z0=.52, note=W.format("-0.175") + "lip at z=0.64, ceramic z 0.52-1.15, sensor plate at z=1.30; pitch >= 0.75"),
    dict(id="urinal_divider", fn=urinal_divider, mount="wall", note=W.format("-0.21") + "screen between urinals, x = 0 is the panel centre line"),
    dict(id="basin_counter", fn=basin_counter, size=[.80, .44, .88], stretch="w", slice=[.30, None], mount="wall", note=W.format("-0.22") + "modules butt seamlessly at x = +-w/2; counter top z=0.86; scale w only within 0.72-0.90 (one bowl per module)"),
    dict(id="basin_acc", fn=basin_acc, size=[.55, .45, .85], mount="wall", note=W.format("-0.225") + "accessible basin, rim z=0.85, clear knee height 0.70"),
    dict(id="grab_bars", fn=grab_bars, size=[.8, .7, .85], mount="wall", note=W.format("-0.35") + "pair of fold-down rails at x = +-0.35, centred on the accessible WC pan"),
    dict(id="grab_bar_fold", fn=grab_bars, kw=dict(x=0, sides=(1,)), size=[.10, .70, .85], mount="wall", names=("Fold-down grab bar", "מאחז מתקפל"), note=W.format("-0.35") + "single fold-down rail, lowered"),
    dict(id="mirror_wall", fn=mirror_wall, size=[1.0, .03, 1.1], stretch="w", slice=[.40, None], mount="wall", z0=1.0, note=W.format("-0.015") + "bottom z=1.0, top z=2.1; frosted LED band = lamp_common"),
    dict(id="wc_partition", fn=wc_partition, size=[.9, 1.5, 2.05], stretch="w", slice=[.28, None], note=P0 + "closed"),
    dict(id="wc_partition_open", fn=wc_partition, kw=dict(open_=68.0), size=[.9, 1.5, 2.05], stretch="w", slice=[.28, None], variant_of="wc_partition", note=P0 + "door ajar (68 deg inwards)"),
    dict(id="wc_partition_front", fn=wc_partition, kw=dict(side=False), size=[.9, 1.5, 2.05], stretch="w", slice=[.28, None], variant_of="wc_partition", note=P0 + "without the side wall, for the first cubicle next to a masonry wall"),
    dict(id="wc_partition_w92", fn=wc_partition, kw=dict(w=.92), size=[.92, 1.5, 2.05], stretch="w", slice=[.28, None], variant_of="wc_partition", note=P0 + "pitch 0.92"),
    dict(id="wc_partition_w92_front", fn=wc_partition, kw=dict(w=.92, side=False), size=[.92, 1.5, 2.05], stretch="w", slice=[.28, None], variant_of="wc_partition", note=P0 + "pitch 0.92, without the side wall"),
    dict(id="wc_partition_end", fn=wc_partition_end, note="closing side wall of a cubicle row: x = 0 is the panel centre line, y as wc_partition"),
    dict(id="hand_dryer", fn=hand_dryer, size=[.3, .23, .7], mount="wall", z0=.35, note=W.format("-0.115") + "hands-in dryer, z 0.35-1.05"),
    dict(id="towel_dispenser", fn=towel_dispenser, mount="wall", z0=1.10, note=W.format("-0.0575") + "paper towel dispenser, z 1.10-1.46"),
]
