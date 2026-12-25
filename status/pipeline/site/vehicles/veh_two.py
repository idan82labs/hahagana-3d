"""Two-wheelers: scooter with top box, kick scooter, bicycle. Wheels are nodes wheel_f / wheel_r with the axle as origin."""
from veh_parts import *


def ring(k, R, r, m, seg, sec, sq=1.0, a0=0, a1=360, c=(0, 0, 0)):
    """torus (or a part of it) round the x axis"""
    a = np.radians(np.linspace(a0, a1, seg + 1)); full = a1 - a0 >= 360; a = a[:-1] if full else a; s = circle(1, sec); L = [np.c_[s[:, 0] * r * sq, (R + s[:, 1] * r) * cos(q), (R + s[:, 1] * r) * sin(q)] + np.asarray(c) for q in a]; k.loft(L, m, True, (not full, not full), 60, ring=full)


def guard(k, R, w, m, a0, a1, y, z, seg, th=.004):
    """mudguard: curved strip round the axle at (y, z), angles from the front (0) over the top (90)"""
    L = []
    for q in np.radians(np.linspace(a0, a1, seg + 1)): L.append([(x, y + (R + h) * cos(q), z + (R + h) * sin(q)) for x, h in ((-w / 2, -.012), (-w * .38, 0), (w * .38, 0), (w / 2, -.012), (w / 2, -.012 + th), (w * .38, th), (-w * .38, th), (-w / 2, -.012 + th))])
    k.loft(L, m, angle=40)


def bicycle(k):
    q = k.q; R = .345; yf, yr = .530, -.530; m = "car_paint"; T = lambda p, r, mm=m, s=(9, 5, 3), **a: k.tube(p, r, mm, q(*s), **a); z = R
    for n, y in (("f", yf), ("r", yr)):
        with k.into("wheel_" + n, (0, y, z)), k.at((0, y, z)):
            ring(k, R - .017, .017, "rubber_black", q(44, 20, 12), q(9, 5, 3))
            if k.L < 2: ring(k, R - .040, .011, "alu_silver", q(44, 20), q(6, 4), 1.1)
            k.cyl((-.05, 0, 0), (.05, 0, 0), .018 if n == "f" else .024, "alu_silver", q(12, 6, 4))
            if k.L == 0:
                for i in range(28): a = tau * i / 28; b = a + (.42 if i % 4 < 2 else -.42); x = .028 * (1 if i % 2 else -1); k.cyl((x, .022 * cos(b), .022 * sin(b)), (x * .15, (R - .045) * cos(a), (R - .045) * sin(a)), .0011, "veh_disc", 3, caps=False)
            elif k.L == 1:
                for i in range(12): a = tau * i / 12; k.cyl((0, .02 * cos(a), .02 * sin(a)), (0, (R - .045) * cos(a), (R - .045) * sin(a)), .0014, "veh_disc", 3, caps=False)
    bb, st, ht, hb = np.array((0, -.105, .290)), np.array((0, -.275, .800)), np.array((0, .322, .842)), np.array((0, .372, .650))
    T([bb, st], .0155); T([lerp(bb, st, .90), lerp(hb, ht, .72)], .0140); T([bb, lerp(hb, ht, .12)], .0175); T([hb, ht], .0195)
    for x in (-1, 1):
        T([bb + (x * .02, -.02, 0), (x * .045, -.24, .30), (x * .062, yr, z)], .0095, s=(7, 4, 3), bend=.05 if k.L == 0 else 0); T([lerp(bb, st, .88) + (x * .012, 0, 0), (x * .05, -.38, .60), (x * .062, yr, z)], .0075, s=(7, 4, 3)); T([hb + (x * .035, .008, -.02), (x * .050, .440, .50), (x * .052, yf, z)], .0115, s=(8, 4, 3), bend=.06 if k.L == 0 else 0)
    k.box(hb + (0, .008, -.018), (.095, .045, .030), m, .010, q(2, 0, 0)); T([ht, ht + (0, -.018, .075)], .0135, "veh_chassis"); T([ht + (0, -.018, .070), ht + (0, .045, .095)], .015, "veh_chassis"); H = ht + (0, .045, .100)
    T([H + (-.30, -.085, .035), H + (-.17, -.02, .03), H + (-.05, 0, 0), H + (.05, 0, 0), H + (.17, -.02, .03), H + (.30, -.085, .035)], .0112, "alu_silver", bend=.05 if k.L == 0 else 0)
    for x in (-1, 1):
        if k.L < 2: k.cyl(H + (x * .20, -.032, .0315), H + (x * .305, -.087, .0355), .0165, "rubber_black", q(10, 5))
        if k.L == 0: k.tube([H + (x * .165, .005, .022), H + (x * .22, .030, .010), H + (x * .28, .005, .012)], .0045, "veh_chassis", 5, .02)
    T([st - (0, -.012, .03), st + (0, -.045, .125)], .0135, "alu_silver"); s = st + (0, -.055, .150); L = [[(x * w, s[1] + y, s[2] + h + dz) for x, dz in ((-1, -.018), (-.8, .004), (0, .010), (.8, .004), (1, -.018), (.6, -.034), (-.6, -.034))] for y, w, h in ((-.115, .068, .012), (-.075, .082, .010), (-.01, .060, .0), (.07, .026, -.002), (.145, .017, -.008))]; k.loft(L, "veh_seat", angle=60)
    # crank, chain, pedals
    if k.L < 2:
        k.lathe([(.088, .038), (.088, .043), (.074, .044), (.070, .040)][::1], "veh_disc", q(28, 12), axis="x", c=bb); k.cyl(bb - (.06, 0, 0), bb + (.06, 0, 0), .019, "veh_chassis", q(12, 6))
        for sg in (-1, 1): e = bb + (sg * .068, sg * .165 * cos(rad(20)), -sg * .165 * sin(rad(20))); k.sweep([bb + (sg * .058, 0, 0), e], rrect(.022, .012, .004, 1), "alu_silver", up=(1, 0, 0)); k.box(e + (sg * .055, 0, 0), (.095, .085, .020), "veh_chassis", .005, q(1, 0))
        for a, b in (((.041, bb[1], bb[2] + .087), (.041, yr, z + .037)), ((.041, bb[1], bb[2] - .087), (.041, yr, z - .037))): k.sweep([a, b], rrect(.009, .006, .0, 1), "veh_chassis", up=(1, 0, 0))
        k.lathe([(.038, .037), (.038, .045)], "veh_disc", q(16, 8), axis="x", c=(0, yr, z)); guard(k, R + .012, .046, "veh_gloss_black", 20, 135, yf, z, q(12, 5)); guard(k, R + .012, .046, "veh_gloss_black", 55, 190, yr, z, q(14, 6))
        # carrier, lamps, stand
        for x in (-.055, .055): T([(x, -.33, .735), (x, -.70, .725)], .005, "veh_chassis", (6, 4)); T([(x * 1.15, -.66, .725), (x * 1.2, yr, z + .02)], .0045, "veh_chassis", (6, 4))
        for y in (-.38, -.47, -.56, -.68): T([(-.055, y, .73), (.055, y, .73)], .0045, "veh_chassis", (6, 4))
        k.cyl((0, .395, .80), (0, .440, .80), .030, "veh_chassis", q(14, 6), ch=.004); k.cyl((0, .441, .80), (0, .444, .80), .025, "veh_white_lens", q(14, 6)); k.box((0, -.722, .725), (.075, .012, .032), "veh_red", .004, q(1, 0)); T([(-.05, -.42, .33), (-.17, -.36, .008)], .0085, "veh_chassis", (7, 4)); k.box((-.175, -.36, .006), (.035, .025, .012), "rubber_black", .003, 0)


def kick_scooter(k):
    q = k.q; R = .108; yf, yr = .425, -.440
    for n, y in (("f", yf), ("r", yr)):
        with k.into("wheel_" + n, (0, y, R)), k.at((0, y, R)):
            k.lathe([(.068, -.022), (.094, -.023), (R - .002, -.014), (R, -.005), (R, .005), (R - .002, .014), (.094, .023), (.068, .022)] if k.L < 2 else [(0, -.022), (R, -.02), (R, .02), (0, .022)], "rubber_black", q(28, 14, 8), axis="x")
            if k.L < 2: k.lathe([(0, -.024), (.046, -.024), (.055, -.016), (.069, -.020)], "veh_alloy_dark", q(24, 12), axis="x"); k.lathe([(.069, .020), (.055, .016), (.046, .024), (0, .024)], "veh_alloy_dark", q(24, 12), axis="x")
    k.slab(fillet([(-.082, -.31), (.082, -.31), (.082, .24), (.05, .31), (-.05, .31), (-.082, .24)], .03, q(3, 1, 0), True), .100, .158, "veh_chassis", .012, seg=q(2, 1, 1) if k.L < 2 else 1)
    if k.L < 2: k.slab(fillet([(-.066, -.29), (.066, -.29), (.066, .22), (.04, .28), (-.04, .28), (-.066, .22)], .025, q(3, 1), True), .1575, .1610, "rubber_black", 0)
    for x in (-1, 1): k.sweep([(x * .055, -.27, .130), (x * .052, yr, R)], rrect(.012, .045, .003, 1), "veh_chassis", up=(0, 0, 1)) if k.L < 2 else None
    a, b = np.array((0, .385, .205)), np.array((0, .292, 1.095)); k.tube([a, b], .0225, "veh_chassis", q(14, 8, 5)); k.sweep([(0, .27, .140), (0, .340, .185), (0, .392, .30)], rrect(.055, .050, .012, q(2, 0)), "veh_chassis", up=(0, 1, 0), scale=[1.1, 1, .8])
    for x in (-1, 1): k.sweep([(x * .040, .388, .235), (x * .042, .410, .20), (x * .040, yf, R)], rrect(.030, .012, .003, 1), "veh_chassis", up=(1, 0, 0)) if k.L < 2 else None
    H = b + (0, -.004, .03); k.box(H, (.075, .060, .055), "veh_chassis", .015, q(2, 0, 0)); k.tube([H + (-.225, -.035, .012), H + (-.09, 0, .008), H + (.09, 0, .008), H + (.225, -.035, .012)], .0125, "veh_chassis", q(10, 6, 3), .05 if k.L == 0 else 0)
    for x in (-1, 1): k.cyl(H + (x * .125, -.010, .0095), H + (x * .235, -.038, .0125), .0175, "rubber_black", q(12, 6, 3))
    if k.L < 2:
        guard(k, R + .010, .062, "veh_chassis", 60, 200, yr, R, q(10, 5)); guard(k, R + .010, .062, "veh_chassis", -5, 95, yf, R, q(8, 4)); k.cyl(b + (0, .022, -.06), b + (0, .042, -.062), .020, "veh_white_lens", q(14, 6)); k.box((0, yr - .115, .185), (.045, .012, .020), "veh_red", .004, q(1, 0)); k.tube([(-.05, -.06, .10), (-.115, -.10, .008)], .007, "veh_disc", q(6, 4)); k.tube([H + (.05, .02, 0), (0.02, .40, .92), (0.012, .425, .40)], .0035, "veh_chassis", q(5, 3), .06 if k.L == 0 else 0)
        k.box((0, a[1] - .012, .62), (.052, .010, .30), "veh_drl" if False else "veh_alloy_dark", .003, 0, rx=6)


def spl(rows, n):
    """rows of numbers -> n rows on a smooth curve through them, evenly spaced along the way of the first two columns"""
    R = np.array(rows, float); t = np.r_[0, np.cumsum(np.maximum(np.linalg.norm(np.diff(R[:, :2], axis=0), axis=1), 1e-6))]; return PchipInterpolator(t, R, axis=0)(np.linspace(0, t[-1], n))
def egg(n, w, h, e=2.6, top=1.0):
    """closed outline of n points with the half sizes w and h: e = 2 ellipse, 4 almost a box; top = width of the upper edge relative to the lower one"""
    a = np.arange(n) * tau / n + pi / n; c, s = np.cos(a), np.sin(a); f = (np.abs(c) ** e + np.abs(s) ** e) ** (-1 / e); x, z = c * f, s * f; return np.c_[x * w * lerp(1, top, (z + 1) / 2), z * h]
def hull(k, rows, m, ny, n, e=2.6, x=0.0, caps=(True, True)):
    """smooth body along y: rows (y, z of the middle, half width, half height[, upper width])"""
    L = []
    for r in spl(rows, ny): p = egg(n, r[2], r[3], e, r[4] if len(r) > 4 else 1.0); L.append(np.c_[x + p[:, 0], np.full(n, r[0]), r[1] + p[:, 1]])
    k.loft(L, m, angle=75, caps=caps); return L
def cup(k, loops, m, angle=40, tint=None):
    """inside of a bowl or a flat disc through closed loops, listed from the edge to the middle, that looks towards the edge's side"""
    V = np.array(loops, float); V = np.concatenate([V, V[:, :1]], 1); f = np.cross(V[1, 0] - V[0, 0], V[0, 1] - V[0, 0]) @ (V[1:].mean((0, 1)) - V[0, 0]); k.grid(V, m, flip=bool(f > 0), angle=angle, tint=tint)


def scooter(k):
    """125 cc scooter with leg shield, screen and top box"""
    q = k.q; R = .262; yf, yr = .660, -.640; m = "car_paint"; lo = k.L > 1
    for nm, y, w in (("f", yf, .10), ("r", yr, .115)):
        with k.into("wheel_" + nm, (0, y, R)), k.at((0, y, R)):
            h = [(R - .086, .30), (R - .074, .43), (R - .050, .50), (R - .028, .47), (R - .012, .36)]; mid = [(R - .003, .20), (R, .08)] if k.L == 0 else [(R, .10)]
            pr = [(r, -x) for r, x in h + mid] + [(r, x) for r, x in (h + mid)[::-1]] if not lo else [(0, -.5), (R - .02, -.5), (R, 0), (R - .02, .5), (0, .5)]; tyre_rings(k, [(x * w, circle(r, q(56, 18, 8))) for r, x in pr], R, R - .086, w, "car", angle=50)
            if not lo:
                k.lathe([(R - .078, -.042), (R - .088, -.040), (R - .098, -.022), (R - .100, 0), (R - .098, .022), (R - .088, .040), (R - .078, .042)], "veh_alloy_dark", q(40, 16), 50, axis="x"); k.cyl((-.062, 0, 0), (.062, 0, 0), .034, "veh_alloy_dark", q(20, 8), ch=.004); k.cyl((-.075, 0, 0), (.075, 0, 0), .012, "veh_disc", 6)
                for i in range(5):
                    for d in (-.13, .13) if k.L == 0 else (0,): a = tau * i / 5 + .3; b = a + d; k.sweep([(0, .028 * cos(a), .028 * sin(a)), (0, (R - .15) * cos(a + d * .55), (R - .15) * sin(a + d * .55)), (0, (R - .096) * cos(b), (R - .096) * sin(b))], rrect(.034, .017 if k.L == 0 else .028, .005, q(2, 0)), "veh_alloy_dark", up=(1, 0, 0), scale=[1.15, .92, 1.0], angle=50)
                k.lathe([(.108, -.050), (.108, -.054), (.066, -.054), (.066, -.050)], "veh_disc", q(30, 10), axis="x")
                if k.L == 0: [k.box((-.052, .087 * cos(a), .087 * sin(a)), (.0044, .009, .009), "veh_gap", 0, 0) for a in np.arange(12) * tau / 12]
    # fork, brake, front guard
    for x in (-1, 1): k.tube([(x * .064, yf, R), (x * .064, .548, .60)], .0165, "veh_disc", q(12, 6, 3)); k.tube([(x * .064, yf + .006, R - .02), (x * .064, .606, .44)], .023, "veh_chassis", q(12, 6, 3)) if not lo else None
    if not lo: k.box((-.062, yf - .088, R + .045), (.036, .045, .080), "veh_alloy_dark", .010, q(2, 0), rx=28)
    L = []
    for a, w in zip(np.radians(np.linspace(30, 116, q(13, 7, 3))), np.interp(np.linspace(0, 1, q(13, 7, 3)), [0, .12, .3, 1], [.55, .86, 1, .95])):
        u = np.linspace(-1, 1, q(11, 5, 3)); o = [(x * .062 * w, R + .030 - abs(x) ** 2.4 * .040) for x in u]; L.append([(x, yf + r * cos(a), R + r * sin(a)) for x, r in o] + [(x * .94, yf + (r - .006) * cos(a), R + (r - .006) * sin(a)) for x, r in o[::-1]])
    k.loft(L, m, angle=60)
    # leg shield: painted outside, black inside
    S = spl([(.345, .505, .085, .020), (.42, .553, .150, .036), (.52, .574, .196, .060), (.63, .570, .206, .072), (.75, .548, .200, .070), (.86, .515, .172, .058), (.93, .490, .140, .045), (.985, .468, .105, .034)], q(17, 8, 4)); u = np.sin(np.linspace(-1, 1, q(17, 7, 4)) * pi / 2); A = np.abs(u)
    F = np.array([[(x * w, y - b * a ** 2.2, z) for x, a in zip(u, A)] for z, y, w, b in S]); B = np.array([[(x * w, y - b * a ** 2.2 - .052 * (1 - a ** 5), z) for x, a in zip(u, A)] for z, y, w, b in S]); k.grid(F, m, flip=False, angle=80); k.grid(B, "car_trim", flip=True, angle=80)
    if not lo: e = F[0]; k.tris(m, np.concatenate([e, B[0][::-1]]), [tuple(range(2 * len(e)))], 30)
    at = lambda x, z: np.array([x, (r := np.array([np.interp(z, S[:, 0], S[:, i]) for i in (1, 2, 3)]))[0] - r[2] * abs(x / r[1]) ** 2.2, z])
    if k.L == 0:
        for z in (.470, .484, .498, .512): k.sweep([at(x, z) + (0, .002, 0) for x in np.linspace(-.062, .062, 5)], rrect(.004, .006, .001, 1), "veh_gap", up=(0, 0, 1))
        k.box((.0, .430, .845), (.055, .030, .016), "car_trim", .006, 2, rx=20); k.cyl((.095, .448, .86), (.095, .428, .858), .014, "veh_disc", 14, ch=.002)
    # floor, body under the seat, seat
    hull(k, [(.525, .362, .085, .035), (.47, .338, .125, .042), (.34, .318, .150, .040), (.05, .314, .158, .042), (-.10, .322, .152, .052), (-.19, .350, .120, .075)], "car_trim", q(14, 6, 3), q(20, 10, 6), 5)
    if k.L == 0: [k.box((x, .17, .3575), (.012, .36, .006), "rubber_black", .002, 1) for x in np.linspace(-.105, .105, 8)]
    hull(k, [(-.108, .520, .085, .125, .95), (-.135, .522, .125, .152, .94), (-.22, .530, .146, .165, .92), (-.36, .575, .160, .140, .90), (-.55, .632, .160, .112, .86), (-.74, .690, .138, .086, .80), (-.90, .736, .100, .060, .74), (-.975, .758, .070, .040, .74)], m, q(20, 9, 4), q(28, 12, 6), 2.9)
    hull(k, [(-.035, .738, .050, .012, .8), (-.050, .742, .090, .030, .82), (-.12, .752, .118, .046, .84), (-.26, .760, .143, .052, .86), (-.40, .766, .150, .053, .86), (-.50, .784, .146, .058, .86), (-.60, .806, .138, .058, .86), (-.74, .822, .116, .048, .86), (-.83, .826, .086, .032, .84), (-.855, .824, .060, .014, .84)], "veh_seat", q(22, 10, 4), q(26, 12, 6), 3.0)
    # engine with belt case on the left, exhaust on the right
    hull(k, [(-.205, .300, .022, .040), (-.23, .300, .040, .078), (-.36, .292, .050, .092), (-.52, .280, .050, .084), (-.66, .264, .042, .066), (-.715, .260, .024, .040)], "veh_alloy_dark", q(12, 6, 3), q(18, 10, 5), 3.4, x=-.112); k.box((0, -.36, .27), (.18, .30, .17), "veh_chassis", .03, q(1, 0, 0))
    hull(k, [(-.44, .262, .030, .036), (-.47, .268, .042, .050), (-.60, .296, .046, .055), (-.82, .345, .046, .054), (-.90, .362, .040, .046), (-.915, .366, .030, .036)], "car_trim", q(12, 6, 3), q(20, 10, 5), 2.4, x=.142)
    if not lo:
        k.tube([(.06, -.22, .20), (.12, -.30, .185), (.142, -.40, .245), (.142, -.47, .268)], .017, "veh_disc", q(10, 5), .05 if k.L == 0 else 0); k.cyl((.142, -.905, .365), (.142, -.925, .369), .017, "veh_alloy", q(14, 6), caps=False); k.cyl((.142, -.918, .3675), (.142, -.9185, .3676), .0165, "veh_gap", q(14, 6)); k.box((.1885, -.66, .312), (.006, .26, .062), "veh_alloy", .002, q(1, 0), rx=-12)
        k.cyl((-.125, -.36, .29), (-.168, -.36, .29), .054, "veh_alloy_dark", q(24, 8), ch=.006); k.cyl((-.115, -.60, .265), (-.160, -.60, .265), .040, "veh_alloy_dark", q(20, 8), ch=.005)
        k.tube([(-.112, -.625, .335), (-.108, -.560, .640)], .010, "veh_disc", q(8, 4)); a = np.linspace(0, tau * 6, q(61, 2)); d = np.linspace(.18, .86, len(a)); c0, c1 = np.array((-.112, -.625, .335)), np.array((-.108, -.560, .640))
        if k.L == 0: k.tube([lerp(c0, c1, t) + (.024 * cos(v), .024 * sin(v), 0) for t, v in zip(d, a)], .0042, "veh_alloy", 5)
        else: k.tube([lerp(c0, c1, .18), lerp(c0, c1, .86)], .026, "veh_alloy", 6)
    # handlebar cowl with the lamp, bar, levers, mirrors, dials
    C = [(.300, 1.018, .060, .022), (.312, 1.018, .092, .042), (.36, 1.022, .118, .062), (.43, 1.022, .128, .074), (.50, 1.014, .120, .072), (.540, 1.008, .108, .065), (.552, 1.006, .100, .060)]; n = q(32, 14, 8)
    if lo: hull(k, C, m, 3, 6); k.box((0, .556, 1.006), (.15, .006, .085), "headlight", 0, 0)
    else:
        hull(k, C, m, q(14, 6), n, 2.7, caps=(True, False)); rim = lambda f, y: (lambda p: np.c_[p[:, 0], np.full(n, y), 1.006 + p[:, 1]])(egg(n, .100 * f, .060 * f, 2.7))
        with k.ao(.5): cup(k, [rim(1.0, .552), rim(.955, .5525), rim(.93, .546), rim(.80, .508), rim(.0, .507)], "veh_gloss_black")
        projector(k, (0, .541, 1.010), (0, 1, -.03), .036, deep=.030)
        with k.ao(.7):
            for x in (-1, 1): k.sweep([(x * .050, .528, .972), (x * .072, .527, .985), (x * .083, .525, 1.006), (x * .076, .523, 1.030)] if k.L == 0 else [(x * .055, .528, .974), (x * .078, .525, 1.02)], circle(.0052, q(8, 4)), "veh_drl", tint=(.70, .73, .76))
        r = np.linspace(1, 0, q(6, 3)); V = np.array([rim(.965 * f + .001, .5535 + .015 * (1 - f * f)) for f in r]); V = np.concatenate([V, V[:, :1]], 1); k.grid(V, "veh_lens", flip=False, angle=80)
    k.tube([(-.335, .318, 1.046), (-.215, .375, 1.034), (0, .39, 1.03), (.215, .375, 1.034), (.335, .318, 1.046)], .0125, "veh_chassis", q(10, 5, 3), .04 if k.L == 0 else 0)
    for x in (-1, 1):
        if not lo:
            a, b = np.array((x * .205, .380, 1.0345)), np.array((x * .345, .3135, 1.0465)); k.cyl(a, b, .0175, "rubber_black", q(14, 6), ch=.002); k.cyl(b, b + unit(b - a) * .016, .0195, "veh_disc", q(14, 6), ch=.003); k.box(lerp(a, b, -.16), (.045, .045, .042), "car_trim", .010, q(2, 0), rz=x * -25)
            k.tube([(x * .195, .405, 1.030), (x * .250, .412, 1.024), (x * .325, .372, 1.030)], .0058, "veh_disc", q(7, 4), .02 if k.L == 0 else 0)
        k.tube([(x * .185, .385, 1.045), (x * .225, .395, 1.150), (x * .262, .392, 1.205)], .0058, "veh_chassis", q(8, 4, 3), .04 if k.L == 0 else 0); g = lambda s, y: (lambda p: np.c_[x * .292 + p[:, 0], np.full(len(p), y), 1.232 + p[:, 1]])(egg(q(22, 10, 6), .066 * s, .043 * s, 2.7))
        k.loft([g(.35, .418), g(.72, .412), g(.95, .400), g(1.0, .388), g(.97, .381)] if k.L == 0 else [g(.6, .415), g(1, .390), g(.97, .381)], "veh_chassis", angle=70)
        if not lo: V = np.array([g(.90, .3803), g(0, .3803)]); V = np.concatenate([V, V[:, :1]], 1); k.grid(V, "mirror_silver", flip=True, angle=40)
        if not lo: P = at(x * .135, .815); k.box(P + (0, -.004, 0), (.080, .024, .030), "veh_amber", .010, q(2, 0), rz=-x * 27, rx=16)
    if not lo:
        with k.at((0, .345, 1.0735), rx=-22): k.box((0, 0, 0), (.124, .062, .016), "car_trim", .006, q(2, 0)); k.box((0, 0, .0080), (.104, .044, .002), "screen_off", .0008, 0)
        W = np.array([[(u_ * w, y - (u_ * w) ** 2 * 1.5, z) for u_ in np.linspace(-1, 1, q(13, 6))] for z, y, w in spl([(1.050, .555, .120), (1.13, .530, .165), (1.24, .492, .180), (1.35, .448, .168), (1.42, .416, .130), (1.445, .404, .085)], q(9, 5))]); k.grid(W, "veh_lens", flip=False, angle=80); k.grid(W - (0, .004, 0), "veh_lens", flip=True, angle=80)
        for x in (-.070, .070): k.box((x, .527, 1.098), (.018, .007, .046), "car_trim", .002, 0, rx=11); k.cyl((x, .520, 1.106), (x, .538, 1.109), .006, "veh_disc", q(10, 5))
    # tail: lamp with a light bar, indicators, guard with the plate, carrier, top box
    if lo: k.box((0, -.982, .762), (.115, .016, .046), "taillight", 0, 0)
    else:
        n = q(26, 12); T = lambda f, y, dz=0.0: (lambda p: np.c_[p[:, 0], np.full(n, y), .760 + dz + p[:, 1]])(egg(n, .068 * f, .034 * f, 2.9)); cup(k, [T(1.0, -.9745), T(.96, -.9755), T(.90, -.962), T(.0, -.9615)], "veh_tail"); k.sweep([(-.046, -.970, .762), (0, -.9725, .762), (.046, -.970, .762)], rrect(.012, .012, .003, 1), "veh_tail_guide", up=(0, 0, 1))
        r = np.linspace(1, 0, q(5, 3)); V = np.array([T(.97 * f + .001, -.9765 - .012 * (1 - f * f)) for f in r]); V = np.concatenate([V, V[:, :1]], 1); k.grid(V, "veh_lens_red", flip=True, angle=80)
        for x in (-1, 1): k.tube([(x * .062, -.955, .705), (x * .112, -.968, .702)], .006, "car_trim", q(8, 4)); k.box((x * .140, -.972, .702), (.062, .026, .030), "veh_amber", .010, q(2, 0))
        G = [np.c_[(p := rrect(w, .012, .004, 1))[:, 0], y + p[:, 1] * .9, z + p[:, 1] * .3] for y, z, w in spl([(-.93, .715, .11), (-.985, .640, .15), (-1.015, .54, .16), (-1.028, .435, .15)], q(9, 4))]; k.loft(G, "car_trim", angle=50)
        with k.at((0, -1.0345, .520), rz=180), k.at(rx=90 - 9, rz=180):
            k.solid(Polygon(rrect(.182, .132, .008, 2)), 0, .004, "car_trim", 0, bottom=False); k.flat(Polygon(rrect(.176, .126, .007, 2)), .0052, "veh_plate_yellow")
            from shapely.affinity import translate as Tr
            for s_, dy, ox in (("00-0", .030, .012), ("00-00", -.030, 0)):
                adv = [.021 if c == "-" else .034 for c in s_]; x0 = ox - sum(adv) / 2
                for c, a_ in zip(s_, adv): g_ = DASH if c == "-" else Z1 if k.L else Z0; k.flat(Tr(shapely.affinity.scale(g_, .62, .62, origin=(0, 0)), x0 + a_ / 2, dy), .0060, "veh_plate_ink"); x0 += a_
            k.flat(sbox(-.084, .006, -.056, .058), .0058, "veh_plate_blue")
        k.box((0, -1.022, .600), (.060, .020, .022), "car_trim", .005, q(1, 0)); k.tube([(-.055, -.30, .205), (-.150, -.40, .150), (-.185, -.43, .012)], .0105, "veh_chassis", q(8, 4))
        for x in (-1, 1): k.tube([(x * .125, -.52, .770), (x * .150, -.66, .815), (x * .120, -.86, .852), (x * .05, -.955, .858)], .010, "veh_chassis", q(9, 4), .06 if k.L == 0 else 0)
    y = -.915; k.box((0, y, .868), (.24, .28, .018), "veh_chassis", .006, q(1, 0, 0)); z_ = lambda z, w, d, r: (lambda p: np.c_[p[:, 0], y + p[:, 1], np.full(len(p), z)])(rrect(w, d, r, q(6, 2, 0)))
    k.loft([z_(.878, .33, .33, .05), z_(.884, .355, .355, .06), z_(.92, .385, .385, .07), z_(1.055, .400, .400, .075), z_(1.058, .392, .392, .07)] if not lo else [z_(.878, .36, .36, .06), z_(1.08, .40, .40, .07)], "car_trim", angle=48); k.loft([z_(1.060, .392, .392, .07), z_(1.063, .404, .404, .075), z_(1.095, .404, .404, .075), z_(1.160, .380, .380, .085), z_(1.188, .330, .330, .09), z_(1.200, .22, .22, .08)] if not lo else [z_(1.08, .40, .40, .07), z_(1.19, .33, .33, .07)], "veh_gloss_black", angle=48)
    if not lo: k.box((0, y - .2035, 1.085), (.17, .008, .032), "veh_red", .003, q(1, 0)); k.box((0, y - .2035, 1.045), (.045, .010, .045), "veh_chassis", .004, q(1, 0))


TWO = dict(scooter=scooter, kick_scooter=kick_scooter, bicycle=bicycle)
