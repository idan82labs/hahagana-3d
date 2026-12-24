"""Traffic signals of the junction, as parts (pole, arm, crook, heads) that street_place.py puts together for every surveyed pole, plus one complete signal
(traffic_light), pedestrian signals and push buttons. Israeli layout: black heads with 200 mm lenses, red over amber over green, deep visors, back boards with a
white edge on the mast arms, galvanised poles. Run: python3 street_signals.py [name ...]"""
from street_parts import *

GV, BK = "street_galv", "street_black"
POLES = [3.3, 3.7, 4.6, 5.1, 5.6, 6.2, 6.8]                    # heights of the pole models, the survey asks for 3.2 ... 6.8
ARMS = [2.7, 3.0, 3.5, 3.8, 4.1, 4.55, 5.0, 5.6]               # reaches of the arm models
CROOKS = [1.5, 1.9]                                            # far side poles with a curved top
SLOPE = 8.0                                                    # rise of the arms in degrees
LENS = ("green", "amber", "red")
ARROW = {"left": 90, "right": -90, "ahead": 0}


def lens(a, z, on, sym=None, r=.100, k=.0):
    """one signal lens in the local frame of the head face (x right, y up, z out): domed, with a symbol cut out of a black mask"""
    s = a.q(14, 10, 4) if a.lite else a.q(20, 10, 6); m = f"signal_{on[0]}" + ("" if on[1] else "_off")
    if a.L == 2: a.flat(circle(r * (.45 if sym and on[1] else .88), s, (0, k)), m, z); return            # as much light as the lens shows under its visor
    if sym is None or not on[1] or a.L == 1 and False:
        a.lathe([(r, 0), (r * .72, .010), (r * .38, .017), (0, .019)] if a.L == 0 else [(r, 0), (r * .55, .012), (0, .016)], m, seg=s, c=(0, k, z), angle=80); return
    with a.at((0, k, z)):
        a.lathe([(r, 0), (r, .004), (0, .004)], BK, seg=s)
        for q in sym(r): shape(a, q, m, .0055) if len(q) > 1 else a.flat(q[0], m, .0055)


def sym_arrow(d):
    def f(r): w = rad(ARROW[d]); R = np.array([[cos(w), -sin(w)], [sin(w), cos(w)]]); return [[arrow((0, -.78 * r), (0, .82 * r), .24 * r, .95 * r, .62 * r) @ R.T]]
    return f


def man_red(r):
    """standing figure"""
    s = r / .1; body = np.array([(-.019, .034), (-.026, .026), (-.027, -.018), (-.0205, -.0185), (-.0185, .012), (-.0165, .012), (-.0165, -.075), (-.003, -.075), (-.0018, -.018), (.0018, -.018), (.003, -.075), (.0165, -.075), (.0165, .012), (.0185, .012), (.0205, -.0185), (.027, -.018), (.026, .026), (.019, .034)]) * s; return [[circle(.0125 * s, 12, (0, .055 * s))], [body[::-1]]]


def man_green(r):
    """walking figure, to the left"""
    s = r / .1; torso = np.array([(.010, .036), (-.006, .036), (-.021, .018), (-.034, .002), (-.028, -.004), (-.012, .012), (-.0085, .016), (-.009, -.012), (-.022, -.038), (-.040, -.066), (-.030, -.075), (-.009, -.044), (.002, -.022), (.013, -.044), (.021, -.076), (.034, -.074), (.027, -.038), (.012, -.008), (.013, .012), (.020, .002), (.034, -.004), (.037, .004), (.026, .012), (.018, .028)]) * s; return [[circle(.0125 * s, 12, (-.002 * s, .055 * s))], [torso]]


def visor(a, z, k, r=.108, L=.205, m=BK):
    """tunnel visor, open at the bottom, front edge cut at a slant"""
    if a.L == 2:
        if a.lite: return
        # three flat plates: roof and cheeks
        for x0, y0, x1, y1 in ((-r, k - .02, -r * .62, k + r * .86), (-r * .62, k + r * .86, r * .62, k + r * .86), (r * .62, k + r * .86, r, k - .02)):
            l0 = lambda y: L * (.55 + .45 * (y - k + .02) / (r + .02)); a.add([(x0, y0, z), (x1, y1, z), (x1, y1, z + l0(y1)), (x0, y0, z + l0(y0))], [(0, 1, 2, 3)], m)                     # seen from outside only, enough for a distance at which a visor is five pixels long
        return
    n = a.q(12 if a.lite else 16, 7); t = np.radians(np.linspace(-38, 218, n + 1)); l = L * (.36 + .64 * ((np.sin(t) + .62) / 1.62) ** .8); P = np.array([[(r * cos(q), k + r * sin(q), zz) for zz in (z, z + e)] for q, e in zip(t, l)])
    a.grid(P, m, thick=.003, flip=False, angle=50)


def head(a, state, board=False, sym=None, n=3, W=.31, D=.13, back=.0):
    """signal head in its face frame: centre at (0, 0), back at z = 0. state = burning lens; sym = arrow symbol"""
    P = PITCH; H = n * P; names = LENS if n == 3 else ("green", "red"); top = .0
    if board:
        bw, bh, e = .52, H + .26, .028; o, i = rrect(bw, bh, .07, a.q(4, 2, 0)), rrect(bw - 2 * e, bh - 2 * e, .07 - e, a.q(4, 2, 0))
        a.slab(o, [(0, -.004), (0, 0)], BK, caps=(True, False)); shape(a, [o, i], "street_sign_white"); a.flat(i, BK)
    if a.L == 2:
        a.slab(rrect(W, H, 0), [(0, 0), (0, D)], BK, caps=(not board, True))
    else:
        if a.L == 0: a.slab(rrect(W - .05, H - .03, .02, 1), [(0, 0), (0, D - .03)], "street_cable", caps=(not board, True))
        for i in range(n):
            z = (i - (n - 1) / 2) * P
            if a.L == 0:
                a.slab(rrect(W, P - .007, .045, 2 if a.lite else 3, (0, z)), [(.012, .002), (0, .014), (0, D - .030), (.004, D - .024), (.004, D - .021), (0, D - .018), (0, D - .008), (.010, D)], BK, angle=30)
                a.lathe([(.119, D - .001), (.117, D + .009), (.1015, D + .010), (.100, D - .004)], BK, seg=20, c=(0, z, 0)); [a.box((-W / 2 - .003, z + q, D - .032), (.014, .034, .018), BK, r=.002) for q in (() if a.lite else (-.09, .09))]; a.cyl((W / 2 + .002, z, D - .034), .008, .024, BK, seg=8)
            else: a.slab(rrect(W, P - .005, .04, 1, (0, z)), [(0, 0), (0, D - .01), (.01, D)], BK)
    for i, c in enumerate(names):
        z = (i - (n - 1) / 2) * P; on = c == state; lens(a, D + (.001 if a.L else -.003) + (.002 if a.L == 2 else 0), (c, on), sym, k=z); visor(a, D, z)
    return H


def bracket(a, zc, H, y0, r):
    """two tube brackets that carry a head in front of a pole (axis z at the origin, radius r)"""
    if a.L == 2: a.brick((-.025, 0, zc - .02), (.025, y0, zc + .02), left=GV, right=GV, top=GV); return
    for s in (-1, 1):
        z = zc + s * (H / 2 + .035)
        a.tube([(0, r * .5, z), (0, y0 + .055, z), (0, y0 + .055, z - s * .05)], .017, GV if a.L else BK, a.q(10, 5), bend=.03, bseg=a.q(4, 1))
        if a.L == 0: a.lathe([(r + .001, z - .026), (r + .006, z - .024), (r + .006, z + .024), (r + .001, z + .026)], BK, seg=20); a.box((0, r + .012, z - .022), (.055, .03, .044), BK, r=.004); [a.cyl((q * .02, r + .024, z), .005, .008, GV, seg=6, axis="y") for q in (-1, 1)]


def pole(a, h, foot=True):
    """galvanised signal pole: 0.16 m up to 2.6 m, 0.11 m above; short poles are straight"""
    R0, R1 = .080, .055; tall = h > 4
    if not tall: R0 = R1 = .057
    footing(a, .5, .03) if foot else None; z = flange(a, R0, GV, .36 if tall else .28, .03, .018, .10); zr = 2.6
    p = [(R0, z), (R0, zr), (R1, zr + .10), (R1, h - .004), (R1 - .004, h), (0, h + .002)] if tall else [(R0, z), (R0, h - .004), (R0 - .004, h), (0, h + .002)]
    if a.L == 2: p = [(R0, 0), (R1, h), (0, h)] if a.lite else [(R0, 0), (R0, zr), (R1, zr + .1), (R1, h), (0, h)] if tall else [(R0, 0), (R0, h), (0, h)]
    a.lathe(p, GV, seg=a.q(20, 9, 4 if a.lite else 5), angle=50); hatch(a, R0, .50, .86, GV, 74, 180)
    if a.L == 0:
        for q in ((zr - .012, R0),) if tall else (): a.lathe([(q[1] + .0002, q[0] - .01), (q[1] + .004, q[0] - .007), (q[1] + .004, q[0] + .005), (q[1] - .002, q[0] + .012)], GV, seg=20)      # weld seam
        a.lathe([(R1 + .004, h - .03), (R1 + .004, h + .004), (R1 - .008, h + .016), (0, h + .020)], BK, seg=20)


def arm(a, L):
    """straight mast arm: starts at the axis of the pole (0, 0, 0), goes to +y, rises; the head hangs at (0, L, L tan 8)"""
    t = math.tan(rad(SLOPE)); e = np.array([0, L, L * t]); r = .045
    a.tube([(0, .03, .03 * t), e], r, GV, a.q(16, 8, 4), up=(1, 0, 0))
    if a.L < 2:
        with a.at((0, 0, 0), rx=0):
            for s in ((-1, 1) if a.L == 0 else (0,)):                                       # triangular gusset, two cheeks
                with a.at((s * .03 + .003, 0, 0), ry=-90, rz=0): plate(a, np.array([(-.26, .052), (.05, .052), (.05 + .02, .34), (.0, .34)]) @ np.eye(2), .006, GV)
    if a.L == 0:
        a.lathe([(.056, -.30), (.063, -.297), (.063, .075), (.056, .078)], GV, seg=20); [a.cyl((q * .045, .055, z), .007, .012, GV, seg=6, axis="y") for q in (-1, 1) for z in (-.24, -.08)]
        a.cyl((0, L - .012, e[2] - .0017), r + .003, .016, BK, seg=16, ch=.004, axis="y")


def crook(a, L):
    """pole top bent into a half circle: starts straight up from (0, 0, 0), the head hangs at (0, L, 0.05)"""
    R = L * .5; n = a.q(16, 7, 4); t = np.linspace(pi, .12, n + 1); P = np.array([(0, R + R * cos(q), .0 + (R * .82) * sin(q)) for q in t]); P = np.r_[[(0, 0, -.35)], P]
    a.tube(P, .0605, GV, a.q(16, 8, 4), up=(1, 0, 0), scale=np.linspace(1, .78, len(P)))
    if a.L == 0: a.lathe([(.0565, -.36), (.0675, -.355), (.0675, -.12), (.0565, -.115)], GV, seg=20)


def arm_mount(a, dz):
    """hanger behind an arm head: the arm axis ends at (0, 0, 0), the head is centred dz above it"""
    if a.L == 2: a.brick((-.025, .01, min(dz, 0) - .1), (.025, .115, max(dz, 0) + .1), left=GV, right=GV, back=GV, top=GV, bottom=GV); return
    a.tube([(0, .075, dz - .42), (0, .075, dz + .42)], .022, GV, a.q(10, 5), up=(0, 1, 0)); a.box((0, .035, -.05), (.10, .07, .10), GV, r=.004 if a.L == 0 else 0)
    for s in (-1, 1): a.box((0, .098, dz + s * .36 - .02), (.10, .03, .04), GV if a.L else BK, r=.004 if a.L == 0 else 0)


def head_on_arm(a, state, sym=None):
    dz = DZ_ARM; arm_mount(a, dz)
    with a.face((0, Y_ARM, dz), "+y"): head(a, state, True, sym)


def head_on_pole(a, state, sym=None, r=.055, zc=.0):
    y0 = Y_POLE; bracket(a, zc, 3 * PITCH, y0, r)
    with a.face((0, y0, zc), "+y"): head(a, state, False, sym)


for h in POLES:
    asset(f"signal_pole_{round(h * 100)}", f"Signal pole, {h} m", f"עמוד רמזור, {h} מ'", of="traffic_light", h=h, part="pole")(lambda a, h=h: pole(a, h))
for L in ARMS:
    asset(f"signal_arm_{round(L * 100)}", f"Signal mast arm, {L} m", f"זרוע רמזור, {L} מ'", of="traffic_light", arm=L, part="arm")(lambda a, L=L: arm(a, L))
for L in CROOKS:
    asset(f"signal_crook_{round(L * 100)}", f"Curved signal pole top, {L} m", f"ראש עמוד רמזור מעוגל, {L} מ'", of="traffic_light", arm=L, part="crook")(lambda a, L=L: crook(a, L))
Y_POLE, Y_ARM, DZ_ARM, PITCH, DOME = .150, .115, -.18, .322, .13 - .003 + .019
LENSES = lambda y, zc, n=3, pitch=PITCH, r=.100: dict(r=r, **{c: [0, round(y, 4), round(zc + (k - (n - 1) / 2) * pitch, 4)] for k, c in enumerate(LENS if n == 3 else ("green", "red"))})      # centres of the lens surfaces
for st, he in (("red", "אדום"), ("green", "ירוק"), ("off", "כבוי")):
    for sy, sh in ((None, ""), ("left", " חץ שמאלה"), ("right", " חץ ימינה"), ("ahead", " חץ ישר")):
        if sy and st == "off" or sy == "ahead" and st == "red": continue
        k = f"_{sy}" if sy else ""; f = sym_arrow(sy) if sy else None; on = None if st == "off" else st; t = f"{'all lenses dark' if st == 'off' else st + ' light'}{', arrow ' + sy if sy else ''}"
        asset(f"signal_head{k}_{st}", f"Signal head on a pole, {t}", f"פנס רמזור על עמוד, {he}{sh}", of="traffic_light", part="head", state=on, sym=sy, lens=LENSES(Y_POLE + DOME, 0))(lambda a, st=on, f=f: head_on_pole(a, st, f))
        asset(f"signal_head_arm{k}_{st}", f"Signal head on an arm, {t}", f"פנס רמזור על זרוע, {he}{sh}", of="traffic_light", part="head_arm", state=on, sym=sy, lens=LENSES(Y_ARM + DOME, DZ_ARM))(lambda a, st=on, f=f: head_on_arm(a, st, f))


@asset("traffic_light", "Traffic signal with mast arm, complete", "רמזור עם זרוע, מכלול שלם", h=5.2, arm=3.5)
def traffic_light(a):
    a.lite = True; h, L = 5.2, 3.5; pole(a, h); t = math.tan(rad(SLOPE)); z = h - .12
    with a.at((0, 0, z), rz=-90): arm(a, L)
    with a.at((L, .0, z + L * t)): head_on_arm(a, "green")
    head_on_pole(a, "green", zc=2.95, r=.057)


def push_box(a, z, r):
    """yellow push button box on a post: arrow plate, button, lens"""
    if a.L == 2: a.brick((-.045, r - .01, z - .09), (.045, r + .05, z + .09), front="street_sign_yellow", left="street_sign_yellow", right="street_sign_yellow", top="street_sign_yellow"); return
    with a.face((0, r - .004, z), "+y"):
        a.slab(rrect(.09, .18, .012, a.q(3, 1)), [(.003, 0), (0, .003), (0, .046), (.005, .052)] if a.L == 0 else [(0, 0), (0, .05)], "street_paint", tint="#f0b400")
        if a.L == 0:
            a.slab(rrect(.07, .075, .006, 2, (0, .042)), [(0, .052), (.001, .0545)], "street_sign_blue", caps=(False, True)); a.flat(arrow((0, .012), (0, .071), .012, .036, .024), "street_sign_white", .0552)
            a.lathe([(.029, .052), (.029, .060), (.025, .063), (.0235, .058), (.0235, .055)], BK, seg=20, c=(0, -.038, 0)); a.lathe([(.0232, .055), (.0232, .064), (.017, .070), (0, .072)], "street_paint", seg=20, c=(0, -.038, 0), tint="#c9ced2")
        else: a.flat(rrect(.07, .075, 0, 0, (0, .042)), "street_sign_blue", .0508); a.flat(rrect(.016, .05, 0, 0, (0, .042)), "street_sign_white", .0514); a.flat(circle(.028, 8, (0, -.038)), BK, .0508); a.flat(circle(.021, 8, (0, -.038)), "street_paint", .0514, tint="#c9ced2")


def ped(a, h, state, disc=False):
    r = .045; post(a, h if not disc else h, r, GV, seg=(18, 8, 4)); zc = h - (.42 if not disc else 1.02); y0 = .125; H = 2 * .272
    if a.L == 0: a.lathe([(r + .012, .018), (r + .002, .03)], GV, seg=18)
    if a.L < 2:
        for s in (-1, 1):
            z = zc + s * (H / 2 + .022); a.tube([(0, r * .5, z), (0, y0 + .05, z), (0, y0 + .05, z - s * .035)], .014, BK, a.q(8, 4), bend=.025, bseg=a.q(3, 1))
            if a.L == 0: a.lathe([(r + .001, z - .02), (r + .005, z - .018), (r + .005, z + .018), (r + .001, z + .02)], BK, seg=18)
    else: a.brick((-.02, 0, zc - .02), (.02, .125, zc + .02), left=BK, right=BK, top=BK)
    with a.face((0, y0, zc), "+y"):
        W, D, P = .25, .11, .272
        if a.L == 0: a.slab(rrect(W - .04, H - .02, .01, 1), [(0, 0), (0, D - .02)], "street_cable")
        for i, (c, f) in enumerate((("green", man_green), ("red", man_red))):
            z = (i - .5) * P
            if a.L == 0: a.slab(rrect(W, P - .006, .035, 3, (0, z)), [(.01, .002), (0, .012), (0, D - .024), (.004, D - .019), (0, D - .014), (0, D - .007), (.008, D)], BK, angle=30); a.lathe([(.108, D - .001), (.106, D + .008), (.0965, D + .009), (.095, D - .004)], BK, seg=20, c=(0, z, 0))
            elif a.L == 1: a.slab(rrect(W, P - .004, .03, 1, (0, z)), [(0, 0), (0, D - .01), (.01, D)], BK)
            lens(a, D + (.001 if a.L else -.003) + (.002 if a.L == 2 else 0), (c, c == state), f, .095, z); visor(a, D, z, .102, .15)
        if a.L == 2: a.slab(rrect(W, H, 0), [(0, 0), (0, D)], BK)
    push_box(a, 1.1, r)
    if disc:
        from street_signs import keep_right_disc, clamp
        [clamp(a, r, h - .28 + q, r + .012) for q in (-.12, .12)]
        with a.face((0, r + .012, h - .28), "+y"): keep_right_disc(a, .25)


@asset("signal_camera", "Traffic camera box for the top of a signal pole", "מצלמת תנועה לראש עמוד", of="traffic_light", part="top")
def signal_camera(a):
    if a.L < 2: a.cyl((0, 0, -.06), .064, .14, "street_grey", seg=a.q(18, 8)); a.cyl((0, 0, .08), .022, .07, "street_grey", seg=a.q(10, 5))
    with a.at((0, .02, .15), rx=-9):
        a.box((0, 0, 0), (.13, .36, .13), "street_paint", r=.012 if a.L == 0 else 0, k=1 if a.L == 0 else 0, tint="#e9e9e5")
        if a.L < 2: a.box((0, .03, .134), (.15, .44, .008), "street_paint", r=.002 if a.L == 0 else 0, tint="#e9e9e5")
        if a.L == 0:
            with a.face((0, .18, .065), "+y"): a.flat(rrect(.10, .10, .008, 2), "street_black", .0008); a.lathe([(.034, .001), (.034, .008), (.028, .008), (.026, .002), (0, .004)], "signal_green_off", seg=20)


for h, disc in ((2.7, False), (3.2, False), (3.6, False), (3.5, True)):
    for st, he in (("red", "אדום"), ("green", "ירוק"), ("off", "כבוי")):
        k = ("_disc" if disc else "" if h == 3.2 else f"_{round(h * 100)}") + ("" if st == "red" else "_" + st); zc = h - (1.02 if disc else .42)
        asset(f"ped_signal{k}", f"Pedestrian signal, {h} m{', keep right disc' if disc else ''}, {st}", f"רמזור להולכי רגל, {h} מ', {he}", of="ped_signal", h=h, part="ped", state=None if st == "off" else st, lens=LENSES(.125 + .11 - .003 + .019, zc, 2, .272, .095))(lambda a, h=h, st=st, disc=disc: ped(a, h, None if st == "off" else st, disc))


def button_post(a, h): post(a, h, .035, GV, seg=(18, 8, 5)); push_box(a, h - .14 if h < 1.6 else 1.1, .035)


@asset("ped_button", "Push button post, 1.2 m", "עמוד לחצן להולכי רגל, 1.2 מ'", h=1.2)
def ped_button(a): button_post(a, 1.2)


@asset("ped_button_180", "Push button post, 1.8 m", "עמוד לחצן להולכי רגל, 1.8 מ'", of="ped_button", h=1.8)
def ped_button_180(a): button_post(a, 1.8)


if __name__ == "__main__": run()
