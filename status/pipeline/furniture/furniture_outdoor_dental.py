"""Dental unit: patient chair, water unit with cuspidor and suction on the patient's left, doctor's table with five instruments swung in over the
lap from the left, operating light, foot control on the doctor's side (patient's right). Lying patient looks to +y, head at -y."""
from furniture_outdoor_kit import *
from furniture_outdoor_kit import _offset

UPH, WHITE, PW, PG, PB, SS, CH, RB = "vinyl_medical", "metal_white", "plastic_white", "plastic_grey", "plastic_black", "steel_brushed", "chrome", "rubber_black"


def hose(a, da, b, db, r, mat, q, k=.28, k2=None, tint=1.0):
    """slack hose: leaves a along da, arrives at b from the side db"""
    a, b = np.array(a, float), np.array(b, float); t = np.linspace(0, 1, S(q, 11, 7, 4))[:, None]; c, d = a + nrm(da) * k, b + nrm(db) * (k2 or k); P = (1 - t) ** 3 * a + 3 * (1 - t) ** 2 * t * c + 3 * (1 - t) * t * t * d + t ** 3 * b
    return tube(P, r, mat, seg=S(q, 5, 3, 3), caps=None, tint=tint)


def stack(L, mat, q, n=5, ang=50, caps=True, tint=1.0):
    """solid through rounded rectangles (w, d, r, z, cx, cy)"""
    k = S(q, n, 2, 1); return loft(np.stack([np.c_[rrect(w, d, r, k, (x, y)), np.full(4 * (k + 1), z)] for w, d, r, z, x, y in L]), mat, caps=caps, ang=ang, tint=tint).solid()


def smooth_spine(P, vals, n):
    """resample a (y, z) polyline as a smooth curve together with per-point values"""
    P = np.asarray(P, float); C = catmull(P, 8); u = np.linspace(0, 1, len(C)); L = np.r_[0, np.cumsum(np.linalg.norm(np.diff(C, axis=0), axis=1))]; s = np.linspace(0, L[-1], n); X = np.stack([np.interp(s, L, C[:, k]) for k in range(2)], 1); t = np.interp(s, L, u) * (len(P) - 1)
    return X, [np.interp(t, np.arange(len(P)), v) for v in vals]


SEAT = [(-.172, .492), (-.105, .464), (-.020, .450), (.080, .448), (.200, .455), (.330, .466), (.450, .466), (.580, .448), (.720, .424), (.850, .402), (.935, .388)]
W_SEAT, T_SEAT = [.455, .490, .515, .520, .510, .485, .450, .420, .390, .365, .340], [.070, .080, .084, .084, .080, .074, .068, .062, .057, .052, .048]
BACK = [(-.700, .985), (-.620, .917), (-.520, .826), (-.420, .730), (-.330, .642), (-.258, .570), (-.206, .520)]
W_BACK, T_BACK = [.335, .405, .462, .488, .488, .468, .440], [.050, .057, .062, .064, .066, .064, .058]
HEAD = [(-.868, 1.140), (-.826, 1.100), (-.778, 1.056), (-.738, 1.018)]


def offs(P, d):
    e = nrm(np.gradient(P, axis=0)); return P + np.stack([-e[:, 1], e[:, 0]], 1) * d


def chair(g, q):
    contour = lambda k, y0, y1: (lambda P: P + np.stack([0 * P[:, 0], 0 * P[:, 0], k * np.clip(np.abs(P[:, 0]) / .25, 0, 1) ** 2.6 * np.clip((y1 - P[:, 1]) / (y1 - y0), 0, 1)], 1))
    sp, (w, t) = smooth_spine(SEAT, (W_SEAT, T_SEAT), S(q, 14, 8, 4)); g.add([p.bend(contour(.022, -.05, .42)) for p in pad(sp, w, t, UPH, q, edge=.021, crown=.007, end=.050, nc=S(q, 2, 2, 1), ps=4, nw=S(q, 4, 2, 2), noise=.0010 if q == 0 else 0, seed=5, piping=UPH, pr=.0026)])
    bp, (wb, tb) = smooth_spine(BACK, (W_BACK, T_BACK), S(q, 10, 6, 3)); wrap = lambda P: P + np.clip(np.abs(P[:, :1]) / .24, 0, 1) ** 2.4 * np.array([[0, .69, .72]]) * .020
    g.add([p.bend(wrap) for p in pad(bp, wb, tb, UPH, q, edge=.020, crown=.007, end=.050, nc=S(q, 2, 2, 1), ps=4, nw=S(q, 4, 2, 2), noise=.0010 if q == 0 else 0, seed=6, piping=UPH, pr=.0026, nu=2)])
    hp, (wh, th) = smooth_spine(HEAD, ([.215, .268, .275, .245], [.046, .054, .056, .050]), S(q, 6, 4, 3)); hollow = lambda P: P + (np.clip(np.abs(P[:, :1]) / .13, 0, 1) ** 2 - .55) * np.array([[0, .69, .72]]) * .014 * (((P[:, 1:2] + .803) * .69 + (P[:, 2:3] - 1.078) * .72) > 0)
    g.add([p.bend(hollow) for p in pad(hp, wh, th, UPH, q, edge=.020, crown=.004, end=.036, nc=S(q, 2, 2, 1), ps=4, nw=S(q, 4, 2, 2), piping=UPH, pr=.0024, nu=2)])
    # quilting seams across the pads
    if q == 0:
        for P, ww, tt, ks, f in ((sp, w, t, (4, 7, 10), contour(.022, -.05, .42)), (bp, wb, tb, (3, 6), wrap)):
            top = offs(P, 0) + (offs(P, 1) - P) * (tt / 2)[:, None]
            for i in ks: x = np.linspace(-1, 1, 7); xs = x * (ww[i] / 2 - .017); n_ = (offs(P, 1) - P)[i]; crown = .007 * (1 - (x) ** 2); L = np.stack([xs, top[i, 0] + n_[0] * (crown + .0002), top[i, 1] + n_[1] * (crown + .0002)], 1); g.add(tube(f(L), .0015, UPH, seg=3, caps=None, tint=.72, phase=PI / 2).ghost())
    # shells
    k = slice(1, -1) if q == 0 else slice(0, None); g.add(pad(offs(sp, -(.0))[k] - np.stack([0 * t, t / 2 + .0135], 1)[k], w[k] - .030, .030, PW, q, edge=.013, crown=0, end=.040, nc=1, nw=1))
    m_ = offs(bp, -1) - bp; kb = slice(0, None); g.add([p.bend(wrap) for p in pad((bp + m_ * (tb / 2 + .0125)[:, None])[kb], wb[kb] - .026, .028, PW, q, edge=.012, crown=0, end=.044, nc=S(q, 2, 1, 1), nw=1, nu=S(q, 4, 2, 1))])
    o_ = bp + m_ * (tb / 2 + .0125 + .014 + .0035)[:, None]; at = lambda y: np.array([y, np.interp(y, o_[:, 0], o_[:, 1])])
    for m in (1, -1): g.add(flatbar([(m * .112, -.120, .4015), (m * .112, -.200, .4240)] + [(m * .112, *at(y)) for y in S(q, (-.262, -.330, -.400, -.468), (-.270, -.460), (-.46,))], .034, .009, SS, q, up=(0, -.6, .8), r=0).bend(wrap))
    g.add(tube([(-.150, -.206, .4335), (.150, -.206, .4335)], .0195, PG, seg=S(q, 12, 6, 4), caps="bevel" if q == 0 else "flat", e=.003))
    mh = offs(hp, -1) - hp; g.add(pad(hp + mh * (th / 2 + .009)[:, None], wh - .034, .020, PW, q, edge=.009, crown=0, end=.030, nc=S(q, 1, 1, 1), nw=1))
    # headrest linkage
    n = np.array([-.69, -.72]); a = np.array([-.640, .935]) + n * .062; b = np.array([-.735, 1.010]) + n * .070; c = np.array([-.802, 1.078]) + n * .048
    for m in (1, -1): g.add(flatbar([(m * .034, *a), (m * .034, *b)], .008, .026, SS, q, up=(0, .7, .7), r=0)); g.add(flatbar([(m * .022, *b), (m * .022, *c)], .008, .024, SS, q, up=(0, .7, .7), r=0))
    for p, l, r in ((a, .050, .017), (b, .050, .0185), (c, .042, .016)): g.add(tube([(-l, *p), (l, *p)], r, PB if p is b else PG, seg=S(q, 10, 6, 4), caps="bevel" if q == 0 else "flat", e=.003))
    # armrests
    for m in (1, -1):
        g.add([p.move(m * .3140, 0, 0) for p in pad([(-.250, .664), (-.170, .669), (-.060, .669), (.062, .655)], .060, .034, UPH, q, edge=.0145, crown=.003, end=.024, nc=S(q, 2, 1, 1), nw=S(q, 2, 1, 1))]); g.add(tube(fillet([(m * .205, -.070, .408), (m * .310, -.074, .418), (m * .314, -.100, .652)], .045, S(q, 3, 2, 1)), .0125, SS, seg=S(q, 9, 5, 3), caps="flat"))
        g.add(rbox((.030, .150, .008), PG, (m * .314, -.100, .645), r=.002, seg=S(q, 1, 0, 0)))
        if q == 0: g.add(turn0([(0, 0), (.0215, 0), (.0215, .012), (.0185, .016), (0, .016)], PG, 12).aim((m, 0, 0), (m * .2280, -.0705, .4095)))


def turn0(P, mat, seg, **k): return lathe(P, mat, seg=seg, **k)


def base(g, q):
    """floor plate, lift with bellows, carriage under the seat"""
    g.add(prism(rrect(.440, .800, .120, S(q, 6, 3, 1), (0, .060)), 0, .018, PG, r=.005, seg=S(q, 1, 1, 0)))
    g.add(stack([(.330, .520, .085, .017, 0, .040), (.322, .512, .085, .040, 0, .040), (.290, .450, .080, .105, 0, .050), (.262, .400, .075, .138, 0, .058), (.240, .370, .070, .146, 0, .060)], PW, q, n=4))
    if q < 2:
        N = S(q, 5, 2, 1); L = []
        for i in range(N + 1):
            f = i / N; z = .142 + .165 * f; L += [(.226, .340, .060, z, 0, .060 + .02 * f)] + ([(.252, .366, .066, z + .165 / N / 2, 0, .060 + .02 * (f + .5 / N))] if i < N else [])
        g.add(stack(L, RB, q, n=3, ang=40, tint=.9, caps=False))
    else: g.add(stack([(.24, .35, .06, .14, 0, .06), (.24, .35, .06, .31, 0, .08)], RB, q))
    g.add(stack([(.250, .380, .070, .300, 0, .080), (.268, .400, .075, .308, 0, .080), (.285, .470, .080, .350, 0, .090), (.300, .560, .080, .392, 0, .095), (.290, .545, .078, .410, 0, .095)], PW, q, n=4))
    if q == 0:
        g.add(rbox((.060, .0030, .030), PB, (0, 0, -.015), r=.001, seg=0).rx(17.9).move(0, .2857, .0745)); g.add([turn0([(.0125, 0), (.0115, .0035), (0, .004)], SS, 8).move(x, y, .0178) for x, y in ((.165, .330), (-.165, .330), (.165, -.215), (-.165, -.215))])


X0, Y0, ZT = -.395, .255, .806


def water_unit(g, q):
    """column on the patient's left: bowl, rinse and cup-filler spouts, suction holder"""
    w, d = .185, .340; g.add(stack([(w - .040, d - .050, .040, 0, X0, Y0), (w - .040, d - .050, .040, .072, X0, Y0)], PB, q, n=3)); 
    g.add(stack([(w - .024, d - .024, .046, .066, X0, Y0), (w - .004, d - .004, .055, .074, X0, Y0), (w, d, .056, .090, X0, Y0), (w, d, .056, .500, X0, Y0)] + ([(w, d, .056, .772, X0, Y0), (w - .003, d - .003, .055, .786, X0, Y0), (w - .012, d - .012, .052, .798, X0, Y0), (w - .034, d - .034, .046, ZT, X0, Y0)] if q == 0 else [(w, d, .056, .785, X0, Y0), (w - .026, d - .026, .048, ZT, X0, Y0)]), PW, q, n=4))
    if q == 0:   # panel joint, service door, water bottle window
        j = np.c_[_offset(rrect(w, d, .056, 4, (X0, Y0)), -.0003), np.full(20, .560)]; g.add(tube(j, None, PB, sec=np.array([(.0006, -.0015), (.0006, .0015), (-.0010, 0)]), closed=True, up=(0, 0, 1), tint=.8)); g.add(prism(rrect(.200, .420, .022, 4), 0, .0026, WHITE, r=.0012, seg=1).ry(-90).rx(0).xf(np.array([[1, 0, 0], [0, 0, -1], [0, 1, 0]], float)).move(X0 - w / 2 - .0004, Y0, .310)) if False else None
    g.add(tube([(X0 + .070, .060, .040), (X0 + .230, .060, .040)], None, PW, sec=rrect(.200, .068, .020 if q < 2 else 0, S(q, 3, 1, 1)), up=(0, 0, 1), caps="flat"))      # duct to the chair base
    # bowl: thick rim, funnel, chrome strainer
    bx, by, bz = -.340, .235, .802; R = .118; out = [(.050, bz - .001), (.070, bz + .006), (.100, bz + .027), (R - .002, bz + .056), (R, bz + .064), (R - .004, bz + .0675), (R - .009, bz + .063), (.094, bz + .037), (.062, bz + .018), (.022, bz + .009)] if q == 0 else [(.050, bz), (.100, bz + .028), (R, bz + .066), (R - .008, bz + .066), (.085, bz + .032), (0, bz + .010)]
    g.add(lathe(out, "ceramic_white", seg=S(q, 26, 12, 8), ang=60).move(bx, by, 0))
    if q == 0: g.add(turn0([(.0230, bz + .0098), (.0220, bz + .0125), (.0150, bz + .0130), (0, bz + .0125)], CH, 12).move(bx, by, 0))
    # spouts
    g.add(tube(fillet([(-.4625, .280, ZT - .005), (-.4625, .280, bz + .118), (-.428, .264, bz + .124), (-.404, .253, bz + .086)], (0, .018, .016, 0), S(q, 3, 1, 1)), .0060, CH, seg=S(q, 7, 4, 3), caps="flat"))
    cx, cy = -.366, .392; g.add(tube(fillet([(-.4120, .3600, ZT - .010), (-.4120, .3600, ZT + .150), (cx, cy, ZT + .152), (cx, cy, ZT + .112)], (0, .030, .016, 0), S(q, 3, 1, 1)), .0060, CH, seg=S(q, 7, 4, 3), caps="flat")); g.add(lathe([(0, ZT - .004), (.036, ZT - .004), (.038, ZT), (.038, ZT + .006), (.034, ZT + .007), (0, ZT + .005)], SS, seg=S(q, 14, 7, 4)).move(cx, cy, 0))
    cup = [(.0232, 0), (.0325, .074), (.0342, .0758), (.0318, .0765), (.0225, .004), (0, .004)] if q == 0 else [(0, 0), (.0235, 0), (.033, .076), (.0315, .076), (0, .004)]; g.add(lathe(cup, "paper", seg=S(q, 14, 7, 5), ang=50, tint=(.94, .97, 1)).move(cx, cy, ZT + .0062))
    # assistant's holder with two suction handles and a syringe
    ax, ay = -.392, -.265; g.add(tube(fillet([(X0, .110, .690), (ax, .020, .704), (ax, ay + .06, .706)], .05, 3), None, PW, sec=rrect(.026, .030, .009 if q < 2 else 0, S(q, 3, 1, 1)), up=(0, 0, 1), caps="flat")); g.add(rbox((.046, .175, .030), PW, (ax, ay, .690), r=.009, seg=S(q, 2, 1, 0)))
    for i, (r, h, m, rr) in enumerate(((.0115, .120, PG, .0085), (.0085, .110, PG, .0062), (.0090, .105, CH, .0052))):
        y = ay - .055 + .055 * i; T = lambda p: p.rx(-8).move(ax + .012, y, .705)
        g.add(T(lathe([(r * .78, -.056), (r, -.020), (r * 1.18, .016), (r * 1.18, .026), (r, .034), (r * .92, h * .72), (r * .62, h), (0, h)] if q == 0 else [(r * .8, -.055), (r * 1.1, .02), (r * .7, h), (0, h)], m, seg=S(q, 9, 5, 4)))); tipm = PW if i < 2 else CH
        if q == 0: g.add(T(tube(catmull([(0, 0, h - .004), (0, 0, h + .030), (0, .014, h + .062)], 3), .0052 if i == 0 else .0030, tipm, seg=6, caps="flat"))); g.add(T(rbox((.0065, .010, .032), PB, (r * .95, 0, .048), r=.002, seg=1)))
        s = T(tube([(0, 0, -.056), (0, 0, -.057)], .001, PG, seg=3)); e = s.P.mean(0); g.add(hose(e, (0, -.10, -1), (X0 + .010 - .028 * (i - 1), Y0 - d / 2 + .010, .300 + .035 * i), (0, -1, -.28), rr, "hose_grey" if i < 2 else PG, q, .30 - .03 * i, .20))


def doctor_table(g, q):
    """bracket table over the lap: post on the water unit, two-part arm, console with five instruments, tray"""
    px, py = -.440, .392; zt = .862; g.add(tube([(px, py, ZT - .02), (px, py, 1.030)], .0170, PW, seg=S(q, 14, 7, 4), caps="flat")); el = np.array([-.075, .520, 1.008])
    g.add(tube([(px, py, 1.008), tuple(el)], None, PW, sec=rrect(.050, .040, .014 if q < 2 else 0, S(q, 3, 1, 1)), up=(0, 0, 1), caps="flat")); J = lambda c, r, h, m=PG: g.add(lathe([(0, -h / 2), (r - .003, -h / 2), (r, -h / 2 + .003), (r, h / 2 - .003), (r - .003, h / 2), (0, h / 2)] if q == 0 else [(0, -h / 2), (r, -h / 2), (r, h / 2), (0, h / 2)], m, seg=S(q, 14, 8, 5)).move(*c))
    J((px, py, 1.010), .0300, .056); J(el, .0300, .060); T = np.array([.235, .285, zt]); e2 = np.array([.150, .372, zt - .010])
    g.add(tube([el + [.004, -.004, -.034], e2 + [0, 0, .045], e2], None, PW, sec=rrect(.044, .040, .014 if q < 2 else 0, S(q, 4, 1, 1)), up=(0, 0, 1), caps="flat") if q == 2 else tube(fillet([el + [0, 0, -.050], el + [.030, -.022, -.058], e2 + [-.040, .030, .004], e2 + [.02, -.02, -.012]], (0, .02, .03, 0), 2), None, PW, sec=rrect(.044, .040, .014, S(q, 3, 1, 1)), up=(0, 0, 1), caps="flat")); J(e2 + [0, 0, -.004], .0290, .050)
    # console
    w, d = .345, .235; g.add(stack([(w - .070, d - .070, .030, zt, *T[:2]), (w - .022, d - .022, .042, zt + .008, *T[:2]), (w, d, .046, zt + .026, *T[:2]), (w, d, .046, zt + .040, *T[:2]), (w - .008, d - .008, .043, zt + .046, *T[:2])] if q == 0 else [(w - .05, d - .05, .034, zt, *T[:2]), (w, d, .046, zt + .026, *T[:2]), (w, d, .046, zt + .044, *T[:2])], PW, q, n=5)); zc = zt + .046 if q == 0 else zt + .044
    tx, ty = T[0] - .056, T[1] + .028; g.add(prism(rrect(.212, .160, .020, S(q, 4, 2, 1), (tx, ty)), zc - .001, zc + .0028, PG, r=.0012, seg=S(q, 1, 0, 0)))
    from furniture_outdoor_clinic import tray
    g.add(tray(rrect(.194, .142, .016, S(q, 2, 1, 1), (tx, ty)), zc + .0028, .013, .0010, SS, q, flare=.004, rim=.003))
    if q == 0:
        zi = zc + .0062
        for i, (x, ang, k) in enumerate(((-.060, 3, 0), (-.036, -2, 1), (-.012, 1, 2), (.014, -1, 1), (.040, 4, 0))): p = [tube([(0, -.052, 0), (0, .030, 0)], .0022, CH, seg=5, caps="flat")] + ([tube([(0, .030, 0), (0, .046, 0), (0, .054, .008)], [.0014, .0011, .0008], CH, seg=4, caps=None)] if k else [tube([(0, .030, 0), (0, .044, .002)], .0012, CH, seg=5, caps=None), lathe([(0, 0), (.0078, 0), (.0082, .0010), (.0078, .0018), (0, .0018)], CH, seg=10).aim((0, -.35, 1), (0, .052, .001))]); g.add([y.rz(ang).move(tx + x, ty - .004, zi) for y in p])
        g.add([tube([(tx + .070, ty - .03 + .012 * i, zi + .003), (tx + .070, ty - .021 + .012 * i, zi + .003)], .0045, "paper", seg=6, caps="flat") for i in range(5)])      # cotton rolls
    # control pad on the doctor's side
    cx, cy = T[0] + .108, T[1] - .004; P = lambda p: p.rx(0).ry(8).move(cx, cy, zc + .006); g.add(P(prism(rrect(.092, .172, .012, S(q, 4, 1, 1)), -.008, .0045, PG, r=.003, seg=S(q, 1, 0, 0), tint=.6))); g.add(P(prism(rrect(.080, .160, .008, S(q, 3, 1, 1)), .0040, .0052, "screen_off", r=0, seg=0)))
    if q == 0:
        for j in range(5):
            for i in range(2): m = "screen_ui_blue" if (i, j) == (0, 3) else "screen_ui_green" if (i, j) == (1, 0) else "screen_ui_white"; c = np.array([-.018 + .036 * i, -.060 + .024 * j]); th = np.linspace(0, 2 * PI, 7)[:-1]; r = .0062; ring = np.r_[np.c_[c + r * np.stack([np.cos(th), np.sin(th)], 1), np.full(6, .0055)], np.c_[c + r * .72 * np.stack([np.cos(th), np.sin(th)], 1), np.full(6, .0055)]]; F = [[a, (a + 1) % 6, 6 + (a + 1) % 6, 6 + a] for a in range(6)]; p = Part(ring, F, boxuv(ring, np.array(F)), m, ao=False); g.add(P(p if p.fn()[0][2] > 0 else p.flip()))
        g.add([P(p) for p in [quad((-.024, .060, .0055), (.024, .060, .0055), (.024, .064, .0055), (-.024, .064, .0055), "screen_ui_white", (0, 0, 1)), quad((-.024, .068, .0055), (.006, .068, .0055), (.006, .072, .0055), (-.024, .072, .0055), "screen_ui_blue", (0, 0, 1))]])
    # grip along the doctor's edge
    xh = T[0] + w / 2; g.add(tube(fillet([(xh - .010, T[1] + .080, zt + .024), (xh + .030, T[1] + .080, zt + .026), (xh + .030, T[1] - .080, zt + .026), (xh - .010, T[1] - .080, zt + .024)], .022, S(q, 3, 2, 1)), .0070, SS, seg=S(q, 8, 4, 3), caps=None))
    # instruments along the edge that faces the head end
    ye = T[1] - d / 2; g.add(rbox((.300, .030, .024), PG, (T[0] - .012, ye - .006, zt + .012), r=.008, seg=S(q, 2, 1, 0), tint=.75)); kinds = ((CH, .0078, .098), (CH, .0085, .092), (PW, .0092, .104), (SS, .0088, .100), (PB, .0095, .112))
    for i, (m, r, h) in enumerate(kinds):
        x = T[0] - .012 + (i - 2) * .056; Q = lambda p: p.rx(20).move(x, ye - .016, zt + .026); g.add(Q(lathe([(.0140, -.030), (.0150, -.026), (.0150, .010), (.0125, .013), (0, .013)] if q == 0 else [(0, -.03), (.015, -.03), (.015, .012), (0, .012)], PB, seg=S(q, 10, 5, 4))))
        g.add(Q(lathe([(r * .84, -.052), (r, -.044), (r * 1.05, .020), (r, .034), (r * .86, h * .70), (r * .80, h)] if q == 0 else [(r * .9, -.05), (r, .02), (r * .8, h), (0, h)], m, seg=S(q, 9, 5, 3))))
        if q == 0:
            g.add(Q(tube(catmull([(0, 0, h - .004), (0, .004, h + .016), (0, .015, h + .032)], 2), [r * .78, r * .74, r * .70, r * .64, r * .60], m, seg=8, caps="flat"))); g.add(Q(lathe([(0, -.0065), (r * .56, -.0065), (r * .60, .0065), (0, .0065)], m, seg=10).aim((0, .8, -.55), (0, .0180, h + .034)))) if i < 3 else None; g.add(Q(tube([(0, .021, h + .031), (0, .031, h + .022)], .0012, CH, seg=3, caps="flat"))) if i < 3 else None
        e = np.array([x, ye - .016, zt + .026]) + rotm("x", 20) @ np.array([0, 0, -.050]); g.add(hose(e, (0, .10, -1), (T[0] - .012 + (i - 2) * .044, T[1] + .010, zt + .012), (0, -.18, -1), .0043 if i != 2 else .0050, "hose_grey", q, .245 + .012 * (i % 3), .215, tint=.95 if i % 2 else .82))


def op_light(g, q):
    """pole on the water unit, two arms, LED head aimed at the mouth"""
    px, py = -.444, .136; zp = 1.700; g.add(tube([(px, py, ZT - .03), (px, py, zp)], .0165, PW, seg=S(q, 14, 7, 4), caps="flat")); e1 = np.array([-.300, -.165, zp + .010]); hd = np.array([-.010, -.300, 1.560]); d = nrm(np.array([0, -.735, 1.110]) - hd)
    J = lambda c, r, h, m=PG: g.add(lathe([(0, -h / 2), (r - .003, -h / 2), (r, -h / 2 + .003), (r, h / 2 - .003), (r - .003, h / 2), (0, h / 2)] if q == 0 else [(0, -h / 2), (r, -h / 2), (r, h / 2), (0, h / 2)], m, seg=S(q, 14, 8, 4)).move(*c))
    J((px, py, zp + .006), .0250, .052); g.add(tube([(px, py, zp + .010), tuple(e1)], None, PW, sec=rrect(.036, .030, .011 if q < 2 else 0, S(q, 3, 1, 1)), up=(0, 0, 1), caps="flat")); J(e1, .0240, .060); e2 = hd - d * .098
    g.add(tube(fillet([e1 + [0, 0, -.034], e1 + [.050, -.018, -.052], e2 + [-.040, .012, .024], e2], (0, .02, .02, 0), 2) if q < 2 else [e1, e2], None, PW, sec=rrect(.028, .026, .010 if q < 2 else 0, S(q, 3, 1, 1)), up=(0, 0, 1), caps="flat"))
    R = np.stack([np.array([1.0, 0, 0]), np.cross(d, [1.0, 0, 0]), d], 1); M = lambda p: p.xf(R, hd)      # local: x = patient's right, z = light direction
    g.add(M(lathe([(0, -.110), (.014, -.108), (.0195, -.098), (.0195, -.086), (.0150, -.074), (.0170, -.050)] if q == 0 else [(0, -.11), (.019, -.095), (.016, -.05)], PG, seg=S(q, 12, 6, 4))))
    k = S(q, 5, 2, 1); sec = [(.090, .056, .024, -.056), (.150, .082, .034, -.044), (.206, .106, .044, -.020), (.228, .118, .048, .000), (.230, .120, .048, .008), (.224, .114, .045, .0135), (.214, .104, .041, .0135), (.212, .102, .040, .0095)] if q == 0 else [(.090, .056, .024, -.056), (.206, .106, .044, -.020), (.230, .120, .048, .004), (.216, .106, .041, .012)]
    g.add(M(stack([(w, h, r, z, 0, 0) for w, h, r, z in sec], PW, q, n=5))); g.add(M(prism(rrect(.212, .102, .040 if q < 2 else 0, k), .008, .0098 if q == 0 else .0124, PG, r=0, seg=0, tint=.45)))
    if q == 0:
        for i in range(3):
            for j in range(2): c = ((i - 1) * .062, (j - .5) * .046); g.add(M(lathe([(.0212, .0095), (.0212, .0120), (.0190, .0126)], CH, seg=12).move(*c, 0))); g.add(M(lathe([(.0191, .0123), (.012, .0138), (0, .0144)], "lamp_office", seg=12, ang=60).move(*c, 0)))
        for m in (1, -1): g.add(M(tube(fillet([(m * .100, -.034, -.012), (m * .162, -.034, -.004), (m * .162, .034, -.004), (m * .100, .034, -.012)], .020, 2), .0065, PG, seg=7, caps=None)))
    else:
        g.add(M(rbox((.176, .080, .002), "lamp_office", (0, 0, .0120), seg=0)))
        if q == 1: g.add([M(tube([(m * .100, -.034, -.012), (m * .160, -.030, -.004), (m * .160, .030, -.004), (m * .100, .034, -.012)], .0065, PG, seg=4, caps=None)) for m in (1, -1)])


def pedal(g, q):
    x, y = .378, -.350; g.add(lathe([(0, 0), (.094, 0), (.098, .004), (.098, .015), (.092, .021), (.080, .025)] + [(.074, .040), (.055, .047), (0, .0485)] if q == 0 else [(0, 0), (.098, 0), (.098, .018), (.078, .030), (.060, .046), (0, .048)], PG, seg=S(q, 16, 10, 6), tint=.7).move(x, y, 0))
    if q < 2: g.add(rbox((.052, .118, .010), SS, (x, y + .010, .046), r=.004, seg=S(q, 2, 1, 0))); g.add(tube(fillet([(x - .072, y - .045, .020), (x - .072, y - .062, .098), (x + .072, y - .062, .098), (x + .072, y - .045, .020)], .030, S(q, 3, 2, 1)), .0050, SS, seg=S(q, 6, 4, 3), caps=None))
    if q < 2: g.add(tube(catmull([(x - .070, y + .060, .010), (x - .115, y + .105, .0055), (.190, -.165, .0055), (.172, -.120, .010)], S(q, 4, 2, 1)), .0045, PB, seg=S(q, 5, 3, 3), caps=None))


def dental_chair(q):
    g = Geo(49)
    if q == 2:
        def slab(P, w0, w1, t, m): P = np.array(P, float); return loft(np.stack([np.array([(-w / 2, p[0], p[1] - t / 2), (w / 2, p[0], p[1] - t / 2), (w / 2, p[0], p[1] + t / 2), (-w / 2, p[0], p[1] + t / 2)]) for p, w in zip(P, (w0, w1))]), m, caps=False).solid()
        for P, w0, w1, t, m in ((((-.17, .465), (.35, .455)), .48, .48, .090, UPH), (((.35, .455), (.935, .385)), .48, .34, .070, UPH), (((-.70, .975), (-.19, .505)), .36, .46, .085, UPH), (((-.865, 1.13), (-.717, .992)), .24, .25, .070, UPH)): g.add(slab(P, w0, w1, t, m))
        
        for j, c in ((-2, [[0, 3, 2, 1], [4, 5, 6, 7]]), (-1, [[0, 3, 2, 1], [4, 5, 6, 7]]), (-3, [[4, 5, 6, 7]]), (-4, [[0, 3, 2, 1]])):      # end caps that can be seen
            p = g.parts[j]; F_ = np.r_[p.F, c]; n_ = nrm(Part(p.P, F_, np.zeros((len(F_), 4, 2)), UPH).fn()); o_ = np.stack([p.P[f].mean(0) for f in F_]) - p.P.mean(0); F_ = np.array([f if a @ b > 0 else f[::-1] for f, a, b in zip(F_, n_, o_)]); g.parts[j] = Part(p.P, F_, boxuv(p.P, F_), UPH)
        b = lambda s, m, c, **k: g.add(rbox(s, m, c, seg=0, **k).cut(*(((0, 0, -1),) if c[2] < .03 else ()))); b((.44, .80, .02), PG, (0, .06, 0)); b((.29, .46, .40), PW, (0, .05, .015)); b((.185, .34, .80), PW, (X0, Y0, 0)); b((.22, .22, .055), "ceramic_white", (-.34, .235, .806)); b((.045, .165, .05), PG, (-.392, -.265, .68))
        b((.345, .235, .05), PW, (.235, .285, .86)); b((.30, .05, .13), CH, (.223, .155, .86), tint=.75); b((.28, .015, .23), "hose_grey", (.223, .20, .64)); b((.19, .14, .012), SS, (.18, .313, .91)); b((.20, .10, .045), PG, (.378, -.35, 0)); [(b((.06, .31, .035), UPH, (m * .314, -.095, .65)), g.add(tube([(m * .225, -.070, .420), (m * .314, -.100, .660)], .014, SS, seg=3, caps=None))) for m in (1, -1)]
        g.add(tube([(-.44, .392, .78), (-.44, .392, 1.01), (-.075, .52, 1.0), (.15, .372, .86)], .02, PW, seg=3, caps=None), tube([(-.444, .136, .78), (-.444, .136, 1.70), (-.30, -.165, 1.70), (-.03, -.27, 1.61)], .017, PW, seg=3, caps=None)); hd, d = np.array([-.01, -.30, 1.56]), nrm(np.array([0, -.735, 1.11]) - np.array([-.01, -.30, 1.56])); R = np.stack([np.array([1.0, 0, 0]), np.cross(d, [1.0, 0, 0]), d], 1)
        g.add(rbox((.23, .12, .06), PW, seg=0, mid=True).xf(R, hd - d * .02), rbox((.18, .08, .004), "lamp_office", seg=0, mid=True).xf(R, hd + d * .012)); return g
    chair(g, q); base(g, q); water_unit(g, q); doctor_table(g, q); op_light(g, q); pedal(g, q); return g


META = {"dental_chair": {"note": "head at -y, feet to +y; doctor works on the patient's right (+x), water unit and suction on the left; patient seat 0.50, operating light up to 1.74"}}

if __name__ == "__main__":
    for i in sys.argv[1:] or list(META): save_asset(i, globals()[i], META[i])
