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
            ring(k, R - .017, .017, "veh_tyre", q(44, 20, 12), q(9, 5, 3))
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
            k.lathe([(.068, -.022), (.094, -.023), (R - .002, -.014), (R, -.005), (R, .005), (R - .002, .014), (.094, .023), (.068, .022)] if k.L < 2 else [(0, -.022), (R, -.02), (R, .02), (0, .022)], "veh_tyre", q(28, 14, 8), axis="x")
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


def scooter(k):
    q = k.q; R = .262; yf, yr = .660, -.640; m = "car_paint"; n = q(5, 2, 0); sec = lambda w, h, r, y, z, tilt=0: (lambda p: np.c_[p[:, 0], y - p[:, 1] * sin(rad(tilt)), z + p[:, 1] * cos(rad(tilt))])(rrect(w, h, min(r, w * .48, h * .48), n))
    for nm, y, w in (("f", yf, .10), ("r", yr, .115)):
        with k.into("wheel_" + nm, (0, y, R)), k.at((0, y, R)):
            k.lathe([(R - .085, -.032), (R - .072, -w / 2 + .006), (R - .040, -w / 2), (R - .012, -w * .36), (R, -w * .14), (R, w * .14), (R - .012, w * .36), (R - .040, w / 2), (R - .072, w / 2 - .006), (R - .085, .032)] if k.L < 2 else [(0, -w / 2), (R - .02, -w / 2), (R, 0), (R - .02, w / 2), (0, w / 2)], "veh_tyre", q(34, 16, 8), axis="x")
            if k.L < 2:
                k.lathe([(R - .080, -.040), (R - .092, -.036), (R - .096, 0), (R - .092, .036), (R - .080, .040)], "veh_alloy_dark", q(34, 16), axis="x"); k.cyl((-.05, 0, 0), (.05, 0, 0), .038, "veh_alloy_dark", q(16, 8), ch=.004)
                for i in range(5): a = tau * i / 5 + .3; k.sweep([(0, .03 * cos(a), .03 * sin(a)), (0, (R - .093) * cos(a), (R - .093) * sin(a))], rrect(.036, .024, .006, 1), "veh_alloy_dark", up=(1, 0, 0), scale=[1.3, .9])
                k.lathe([(.105, .050), (.105, .054), (.060, .054), (.060, .050)][::-1], "veh_disc", q(24, 10), axis="x")
    # fork, front guard
    for x in (-1, 1): k.tube([(x * .062, yf, R), (x * .062, .545, .60)], .018, "veh_disc", q(10, 6, 3))
    L = [[(x * .066, yf + (R + .03) * cos(a) + 0, R + (R + .03) * sin(a) - abs(x) ** 2 * .035) for x in np.linspace(-1, 1, 7)] + [(x * .060, yf + (R + .018) * cos(a), R + (R + .018) * sin(a) - abs(x) ** 2 * .035) for x in np.linspace(1, -1, 7)] for a in np.radians(np.linspace(28, 150, q(9, 5, 3)))]; k.loft(L, m, angle=50)
    # leg shield with the headlamp apron, floor, tail section
    k.loft([sec(.20, .10, .045, .565, .42, 0), sec(.34, .11, .05, .555, .50), sec(.41, .12, .055, .520, .66), sec(.40, .12, .055, .480, .82), sec(.27, .13, .055, .450, .945), sec(.17, .08, .04, .440, .985)] if False else [np.c_[(p := rrect(w, d, min(w, d) * .42, n))[:, 0], yy + p[:, 1] - (p[:, 0] / .22) ** 2 * .045, np.full(len(p), zz)] for zz, w, d, yy in ((.355, .20, .10, .500), (.45, .34, .115, .520), (.60, .415, .120, .505), (.76, .405, .135, .475), (.90, .310, .165, .445), (.975, .20, .13, .425))], m, angle=50)
    k.loft([np.c_[(p := rrect(w, h, .03, n))[:, 0], np.full(len(p), y), zz + p[:, 1]] for y, w, h, zz in ((.50, .24, .10, .315), (.30, .33, .095, .305), (.02, .34, .095, .305), (-.18, .30, .13, .33))], "car_trim", angle=40)
    k.loft([np.c_[(p := rrect(w, h, min(w, h) * .33, n))[:, 0] * (1 - .10 * np.clip(-(p[:, 1]) / h, 0, 1)), np.full(len(p), y), zz + p[:, 1]] for y, w, h, zz in ((-.13, .26, .34, .47), (-.26, .335, .36, .55), (-.50, .345, .27, .625), (-.74, .285, .19, .695), (-.93, .185, .11, .745), (-.965, .12, .06, .752))], m, angle=50)
    k.loft([np.c_[(p := rrect(w, h, min(w, h) * .42, n))[:, 0], np.full(len(p), y), zz + p[:, 1]] for y, w, h, zz in ((-.075, .20, .06, .735), (-.12, .27, .085, .752), (-.33, .30, .095, .765), (-.46, .28, .11, .792), (-.72, .235, .10, .820), (-.80, .18, .05, .818))], "veh_seat", angle=50)
    # engine and swing arm
    k.box((-.105, -.50, .285), (.11, .52, .15), "veh_alloy_dark", .045, q(2, 0, 0)); k.cyl((.125, -.36, .27), (.135, -.86, .36), .055, "car_trim", q(14, 7, 5), ch=.012); k.box((0, -.30, .24), (.20, .22, .14), "veh_chassis", .03, q(1, 0, 0))
    # handlebar, mirrors, screen
    k.loft([np.c_[(p := rrect(w, h, min(w, h) * .4, n))[:, 0], np.full(len(p), y), zz + p[:, 1]] for y, w, h, zz in ((.515, .15, .10, 1.005), (.47, .24, .14, 1.01), (.39, .24, .13, 1.015), (.345, .15, .08, 1.02))], m, angle=50); k.tube([(-.335, .330, 1.045), (-.20, .385, 1.04), (.20, .385, 1.04), (.335, .330, 1.045)], .0125, "veh_chassis", q(8, 5, 3))
    for x in (-1, 1):
        if k.L < 2: k.cyl((x * .205, .383, 1.040), (x * .34, .328, 1.045), .0185, "rubber_black", q(12, 6))
        k.tube([(x * .19, .39, 1.05), (x * .235, .40, 1.17), (x * .265, .395, 1.215)], .006, "veh_chassis", q(6, 4, 3), .03 if k.L == 0 else 0); k.box((x * .290, .392, 1.235), (.12, .025, .075), "veh_chassis", .012, q(2, 0, 0)); k.box((x * .290, .378, 1.235), (.10, .004, .058), "mirror_silver", 0, 0) if k.L < 2 else None
    k.cyl((0, .515, 1.000), (0, .537, 1.000), .060, "headlight", q(20, 10, 6), r2=.052, ch=.004 if k.L < 2 else 0); k.box((0, -.965, .765), (.13, .02, .045), "taillight", .008, q(1, 0, 0))
    if k.L < 2:
        W = [[(x * w, .530 - .10 * v - (x * w) ** 2 * 1.4, 1.055 + .33 * v) for x in np.linspace(-1, 1, q(9, 5))] for v, w in ((0, .13), (.35, .185), (.7, .175), (1, .12))]; W = np.array(W); k.grid(W, "veh_lens", flip=True); k.grid(W - (0, .004, 0), "veh_lens", flip=False)
        for x in (-1, 1): k.box((x * .125, .545, .80), (.055, .03, .022), "veh_amber", .006, 1, rz=-x * 18); k.box((x * .095, -.955, .72), (.05, .025, .022), "veh_amber", .006, 1)
        with k.at((0, -1.0, .50), rx=-18): plate(k, (0, 0, 0), 180, 0, w=.17, h=.14) if False else k.box((0, 0, 0), (.17, .008, .13), "veh_plate_yellow", .003, 1); k.box((0, .02, .10), (.10, .02, .16), "car_trim", .006, 0)
        k.tube([(-.10, -.30, .20), (-.20, -.36, .012)], .011, "veh_chassis", q(7, 4)); guard(k, R + .03, .12, "car_trim", 95, 175, yr, R, q(6, 3))
    # carrier and top box
    k.box((0, -.86, .855), (.20, .26, .022), "veh_chassis", .006, q(1, 0, 0)); y = -.905; k.box((0, y, 1.005), (.40, .40, .27), "veh_gloss_black", .045, q(3, 1, 0), taper=(1.04, 1.04)); k.box((0, y, 1.175), (.425, .425, .085), "veh_gloss_black", .038, q(3, 1, 0), taper=(.88, .88)); k.box((0, y - .212, 1.10), (.20, .012, .05), "veh_red", .005, q(1, 0, 0)) if k.L < 2 else None


TWO = dict(scooter=scooter, kick_scooter=kick_scooter, bicycle=bicycle)
