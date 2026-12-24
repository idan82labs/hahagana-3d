"""Road signs, name plates and boards of the junction in the Israeli layout. Lettering = outlines of an open font (street_parts.text), Hebrew set right to left.
Real advertising texts and unknown destinations are replaced by neutral wording (data/gaps/street.json). Run: python3 street_signs.py [name ...]"""
from street_parts import *

GV, WH, BL, RD, YE, GN, BK, DK = "street_galv", "street_sign_white", "street_sign_blue", "street_sign_red", "street_sign_yellow", "street_sign_green", "street_sign_black", "street_dark"
F = .012                                                       # depth of a folded sign blank
P = F + .0009                                                  # level of the prints on it


@contextmanager
def on_post(a, h, zc, r=.03, m=GV, gap=.012, clamps=(-.15, .15), foot=True):
    """post of height h; inside the context: face frame of the plate, centre (0, 0) at height zc, z = 0 at the back of the plate"""
    post(a, h, r, m, foot=foot); y0 = r + gap; [clamp(a, r, zc + c, y0) for c in clamps]
    with a.face((0, y0, zc), "+y"): yield


@contextmanager
def on_pole(a, zc, r=.092, w=.30, clamps=(-.3, .3)):
    """board fixed with steel straps to an existing pole whose axis is the origin"""
    y0 = r + .03
    for c in clamps:
        if a.L == 0: a.lathe([(r, zc + c - .01), (r + .0025, zc + c - .01), (r + .0025, zc + c + .01), (r, zc + c + .01)], GV, seg=20); a.box((0, r + .013, zc + c - .02), (.05, .034, .04), GV, r=.003)
        if a.L < 2: a.box((0, y0 - .008, zc + c - .015), (w, .015, .03), GV, r=0)
    with a.face((0, y0, zc), "+y"): yield


def disc(a, r, m, edge=None, ew=.012):
    s = a.q(36, 18, 8); sign_plate(a, circle(r, s), edge or m)
    if edge: a.flat(circle(r - ew, s), m, P if a.L < 2 else .0125)


def panel(a, w, h, m, border=None, bw=.012, r=.03, gap=.0, back=GV):
    """rectangular sign: field colour m with an optional border line (gap = distance of the line from the edge)"""
    sign_plate(a, rrect(w, h, r, a.q(4, 2, 0)), m, back=back)
    if border and a.L < 2:
        q = lambda d: rrect(w - 2 * d, h - 2 * d, max(r - d, .004), a.q(4, 2)); shape(a, [q(gap), q(gap + bw)], border, P)


def words(a, s, h, m, y, **k):
    """text, or a bar of its mean width at the lowest level"""
    if a.L < 2: return text(a, s, h, m, y=y, z=P, **k)
    w = text_width(s, h); a.flat(rrect(w * .92, h * .33, 0, 0, (k.get("x", 0), y + h * .36)), m, .0128)


def keep_right_disc(a, r=.30):
    disc(a, r, BL, WH, .014); a.flat(arrow((-.52 * r, .52 * r), (.56 * r, -.56 * r), .24 * r, .78 * r, .48 * r), WH, P + .0006 if a.L < 2 else .0132)


@asset("sign_keep_right", "Keep right sign, low post, 1.2 m", "תמרור עבור מימין, 1.2 מ'", h=1.2)
def sign_keep_right(a):
    with on_post(a, 1.16, .88, .038, clamps=(-.12, .12)): keep_right_disc(a)


@asset("sign_keep_right_pole", "Keep right sign fixed to a pole", "תמרור עבור מימין על עמוד", of="sign_keep_right", h=2.0, mount="pole")
def sign_keep_right_pole(a):
    with on_pole(a, 1.68, .094, .2, (-.14, .14)): keep_right_disc(a)


@asset("sign_keep_right_disc", "Keep right disc on top of a pedestrian signal", "תמרור עבור מימין על רמזור", of="ped_signal", part="disc")
def sign_keep_right_disc(a):
    with on_pole(a, .0, .047, .2, (-.14, .14)): keep_right_disc(a, .25)


@asset("sign_no_left", "No left turn disc for a signal arm", "תמרור אסורה פנייה שמאלה", of="traffic_light", part="disc")
def sign_no_left(a):
    with a.face((0, .05, 0), "+y"):
        r = .25; disc(a, r, WH, RD, .045); z = P + .0006 if a.L < 2 else .0132; t = np.radians(np.linspace(0, 90, a.q(7, 4, 2))); R, w = .085, .028; c = np.array([-.02, -.02])
        o = [(.065 + w / 2, -.13), (.065 + w / 2, -.02)] + [tuple(c + (R + w / 2) * np.array([cos(q), sin(q)])) for q in t[1:]] + [(-.06, .065 + w / 2), (-.06, .115), (-.145, .065), (-.06, .015), (-.06, .065 - w / 2)] + [tuple(c + (R - w / 2) * np.array([cos(q), sin(q)])) for q in t[::-1][:-1]] + [(.065 - w / 2, -.02), (.065 - w / 2, -.13)]
        a.flat(np.array(o), BK, z); a.flat(rrect(.036, .42, 0, 0) @ np.array([[cos(pi / 4), sin(pi / 4)], [-sin(pi / 4), cos(pi / 4)]]), RD, z + .0006)
    if a.L < 2: a.box((0, .03, -.03), (.06, .04, .06), GV, r=0)


@asset("sign_diamond_blue", "Blue diamond plate for a signal arm", "שלט מעוין כחול לזרוע רמזור", of="traffic_light", part="disc")
def sign_diamond_blue(a):
    with a.face((0, .05, 0), "+y"):
        w = .62; R = np.array([[cos(pi / 4), sin(pi / 4)], [-sin(pi / 4), cos(pi / 4)]]); sign_plate(a, rrect(w, w, .03, a.q(3, 1, 0)) @ R, "street_paint"); [p.__setitem__("c", np.tile(srgb("#14286e"), (len(p["c"]), 1))) for p in a.parts if p["m"] == "street_paint"]
        z = P if a.L < 2 else .0128
        if a.L < 2: shape(a, [rrect(w - .04, w - .04, .02, a.q(3, 1)) @ R, rrect(w - .06, w - .06, .015, a.q(3, 1)) @ R], YE, z); text(a, "נתיב", .150, YE, y=.06, z=z); text(a, "תחבורה", .125, YE, y=-.06, z=z); text(a, "ציבורית", .115, YE, y=-.17, z=z)
        else: [a.flat(rrect(q, .05, 0, 0, (0, y)), YE, z) for q, y in ((.26, .10), (.40, -.02), (.32, -.13))]
    if a.L < 2: a.box((0, .03, -.03), (.06, .04, .06), GV, r=0)


def street_name(a, h, heb, lat, cross=None, r=.03):
    post(a, h, r, GV); W, H = .90, .18
    for k, (t, l) in enumerate(((heb, lat), cross) if cross else ((heb, lat),)):
        z = h - .13 - k * (H + .025)
        with a.at((0, 0, z), rz=90 * k):
            if a.L == 0: a.lathe([(r + .001, -.05), (r + .010, -.047), (r + .010, .047), (r + .001, .05)], GV, seg=16); [a.cyl((s * (r + .012), 0, q), .004, .012, GV, seg=6, axis="x") for s in (1,) for q in (-.03, .03)]
            off = r + .012 + W / 2 - .02
            with a.at((-off, 0, 0)):                                       # blade to one side of the post, printed on both faces
                t2 = .016; o = rrect(W, H, .012, a.q(3, 1, 0))
                if a.L == 0: a.slab(rrect(.06, H - .03, 0, 0, (W / 2 - .02, 0)), [(0, -.014), (0, .014)], GV) if False else None
                with a.at((0, -t2 / 2, 0), rx=90): a.slab(o, [(.003, -t2), (0, -t2 + .003), (0, -.003), (.003, 0)] if a.L == 0 else [(0, -t2), (0, 0)], BL)
                for sd, yy in (("+y", t2 / 2), ("-y", -t2 / 2)):
                    with a.face((0, yy, 0), sd):
                        if a.L < 2: shape(a, [rrect(W - .012, H - .012, .009, a.q(3, 1)), rrect(W - .022, H - .022, .006, a.q(3, 1))], WH, .0009)
                        if a.L == 2: a.flat(rrect(text_width(t, .118) * .9, .045, 0, 0, (0, .02)), WH, .0008)
                        else: text(a, t, .104, WH, y=.004, z=.0009); text(a, l, .046, WH, y=-.066, z=.0009)
                if a.L < 2: a.box((off - r - .02, 0, -.045), (.06, .022, .09), GV, r=.002 if a.L == 0 else 0)


@asset("sign_street_name", "Street name sign, Derech Moshe", "שלט רחוב, דרך משה", h=2.5, text="דרך משה")
def sign_street_name(a): street_name(a, 2.5, "דרך משה", "Derech Moshe", ("דרך בר יהודה", "Derech Bar Yehuda"))


@asset("sign_street_name_hashalom", "Street name sign, Derech HaShalom", "שלט רחוב, דרך השלום", of="sign_street_name", h=2.5, text="דרך השלום")
def sign_street_name_hashalom(a): street_name(a, 2.5, "דרך השלום", "Derech HaShalom")


@asset("sign_plate", "Lane sign: left lane merges", "תמרור מספר נתיבים: נתיב שמאלי מסתיים", h=2.9, variant="lanes")
def sign_plate_lanes(a):
    with on_post(a, 2.9, 2.57):
        panel(a, .60, .60, BL, WH, .012, .035, .012); z = P if a.L < 2 else .0128; w = .035
        a.flat(arrow((.09, -.23), (.09, .23), w, .105, .10), WH, z); q = np.array([(-.13, -.23), (-.13, -.10), (-.09, -.03), (.00, .045), (.07, .085)]); d = unit(np.gradient(q, axis=0)); n = np.stack([-d[:, 1], d[:, 0]], 1) * w / 2; q[-1] = (.0725, .088)
        a.flat(np.r_[q - n, (q + n)[::-1]], WH, z)
        if a.L < 2: [a.flat(rrect(.012, .055, 0, 0, (-.02, y)), WH, z) for y in (-.205, -.115)]


def bus_icon(a, s, m, z, x=0.0, y=0.0, body=None):
    """front view of a bus, s = height"""
    b = rrect(.80 * s, .86 * s, (.14 * s, .14 * s, .05 * s, .05 * s), a.q(4, 2, 1), (x, y + .03 * s)); w = rrect(.62 * s, .36 * s, .04 * s, a.q(2, 1, 0), (x, y + .12 * s)); L = [circle(.052 * s, a.q(10, 6, 5), (x + q * .25 * s, y - .235 * s)) for q in (-1, 1)]; d = rrect(.36 * s, .05 * s, 0, 0, (x, y + .385 * s))
    shape(a, [b, w, d, *L], m, z); [a.flat(rrect(.13 * s, .13 * s, 0, 0, (x + q * .27 * s, y - .45 * s)), m, z) for q in (-1, 1)]
    if a.L < 2: [a.flat(rrect(.07 * s, .24 * s, .02 * s, 1, (x + q * .47 * s, y + .15 * s)), m, z) for q in (-1, 1)]


@asset("sign_bus_lane", "Bus lane sign", "תמרור נתיב תחבורה ציבורית", h=3.0)
def sign_bus_lane(a):
    with on_post(a, 3.0, 2.67):
        panel(a, .60, .60, BL, WH, .012, .035, .012); z = P if a.L < 2 else .0128; bus_icon(a, .36, WH, z, -.10, .02); a.flat(arrow((.17, .22), (.17, -.22), .04, .13, .12), WH, z)


@asset("sign_no_stopping", "No stopping sign", "תמרור אין עצירה", of="sign_plate", h=2.9, variant="no_stopping")
def sign_no_stopping(a):
    with on_post(a, 2.9, 2.58):
        r = .30; disc(a, r, BL, RD, .045); z = P + .0006 if a.L < 2 else .0132
        for w in (45, -45):
            c, s = cos(rad(w)), sin(rad(w)); a.flat(rrect(.045, 2 * (r - .04), 0, 0) @ np.array([[c, s], [-s, c]]), RD, z + (0 if w > 0 else .0004))


@asset("sign_parking", "Parking sign", "תמרור חניה", of="sign_plate", h=2.7, variant="parking")
def sign_parking(a):
    with on_post(a, 2.7, 2.42, clamps=(-.12, .12)):
        panel(a, .40, .50, WH, None, r=.03); z = P if a.L < 2 else .0128; a.flat(rrect(.37, .33, .02, a.q(3, 1, 0), (0, .07)), BL, z)
        if a.L < 2: text(a, "P", .33, WH, y=-.045, z=z + .0006)
        else: a.flat(rrect(.09, .22, 0, 0, (0, .07)), WH, z + .0008)
        if a.L < 2: text(a, "חניה", .105, BK, y=-.195, z=z)


@asset("sign_warning", "Warning board with exclamation mark", "שלט אזהרה עם סימן קריאה", h=3.0)
def sign_warning(a):
    with on_post(a, 3.0, 2.58, clamps=(-.25, .25)):
        panel(a, .60, .80, WH, BK, .014, .03, .014); z = P if a.L < 2 else .0128; a.flat([(-.030, -.085), (.030, -.085), (.052, .26), (.040, .285), (-.040, .285), (-.052, .26)], BK, z); a.flat(circle(.042, a.q(20, 10, 6), (0, -.165)), BK, z)
        if a.L < 2: text(a, "האט", .13, BK, y=-.335, z=z)


def two_posts(a, w, h, r, m=GV, z0=0): [(a.T.append(a.T[-1] @ xform((s * w / 2, 0, 0))), post(a, h, r, m, seg=(16, 7, 4)), a.T.pop()) for s in (-1, 1)]


def dest_rows(a, W, H, rows, h=.17, m=WH):
    """direction board rows: arrow on its side, Hebrew over Latin"""
    n = len(rows); z = P if a.L < 2 else .0128
    for i, (heb, lat, d) in enumerate(rows):
        y = H / 2 - (i + .5) * H / n; x = {"l": -W / 2 + .19, "r": W / 2 - .19, "u": -W / 2 + .19}[d]; q = dict(l=((.11, 0), (-.13, 0)), r=((-.11, 0), (.13, 0)), u=((0, -.13), (0, .13)))[d]; a.flat(arrow(*q, .045, .17, .13) + (x, y), m, z); cx = {"l": .12, "u": .12, "r": -.12}[d]
        words(a, heb, h, m, y + .03, x=cx); words(a, lat, h * .62, m, y - h * .72, x=cx)
        if i and a.L < 2: a.flat(rrect(W - .10, .010, 0, 0, (0, H / 2 - i * H / n)), m, z)


@asset("sign_direction", "Direction board on two posts, 5.2 m", "שלט הכוונה על שני עמודים, 5.2 מ'", h=5.2, size_board=[1.9, 1.3])
def sign_direction(a):
    two_posts(a, 1.3, 5.2, .055); W, H = 1.9, 1.3; zc = 5.2 - .06 - H / 2
    for z in (-.42, .42): a.box((0, .068, zc + z - .025), (W - .1, .024, .05), GV, r=.003 if a.L == 0 else 0) if a.L < 2 else None
    with a.face((0, .082, zc), "+y"): panel(a, W, H, GN, WH, .020, .06, .018); dest_rows(a, W, H, [("מרכז העיר", "City centre", "u"), ("חיפה", "Haifa", "l")], .22)


def lattice(a, p, q, w, m, n, r=.025, up=(0, 0, 1), seg=4, chord=None, d=None):
    """square lattice girder from p to q: four chords and zigzag bracing in the four faces; w, d = width and depth"""
    p, q = np.asarray(p, float), np.asarray(q, float); T, R, U = frames(np.array([p, q]), up); R, U = R[0], U[0]; d = d or w; c = [(sx * R * w / 2 + sy * U * d / 2) for sx, sy in ((1, 1), (-1, 1), (-1, -1), (1, -1))]; t = np.linspace(0, 1, n + 1)[:, None]; ax = p + (q - p) * t
    if a.L == 2: a.loft(np.array([[e + k for k in c] for e in (p, q)])[:, ::(1 if np.cross(R, U) @ (q - p) > 0 else -1)], m); return
    for k in c: a.tube([p + k, q + k], chord or r * 1.3, m, seg, up=U + .01 * R)
    for i in range(4):
        A, B = c[i], c[(i + 1) % 4]; Z = [ax[j] + (A if j % 2 == 0 else B) for j in range(n + 1)]
        if a.L == 0: [a.tube([Z[j], Z[j + 1]], r * .55, m, seg, up=U + .01 * R) for j in range(n)]
        else: a.tube(Z[::2] if len(Z) > 5 else Z, r * .55, m, 3)


@asset("sign_gantry", "Sign gantry, 18 m", "גשר שילוט, 18 מ'", h=7.5)
def sign_gantry(a):
    W, h = 18.0, 7.5; n = a.q(22, 11, 1)
    for s in (-1, 1):
        x = s * W / 2
        if a.L < 2: a.slab(rrect(1.0, 1.0, .04, 2, (x, 0)), [(0, -.2), (0, .17), (.03, .20)], CONC)
        lattice(a, (x, 0, .2 if a.L < 2 else 0), (x, 0, 6.6), .5, GV, a.q(9, 4, 1), .032, (0, 1, 0))
    lattice(a, (-W / 2 - .25, 0, 6.95), (W / 2 + .25, 0, 6.95), .6, GV, n, .036, (0, 0, 1), d=.7)
    for x, rows, w in ((-4.4, [("חיפה", "Haifa", "u")], 3.6), (4.4, [("נשר", "Nesher", "u"), ("אצטדיון", "Stadium", "r")], 3.6)):
        with a.face((x, .42, 6.45), "+y"): panel(a, w, 2.1, GN, WH, .035, .10, .03); dest_rows(a, w, 2.1, rows, .34 if len(rows) == 2 else .5)
        if a.L < 2: [a.box((x + s * w * .32, .38, 5.6), (.08, .07, 1.75), GV, r=0) for s in (-1, 1)]


# ---- boards on lamp poles
def ad(a, w, h, m, lines, ink=WH, zc=None, back=GV):
    panel(a, w, h, m, ink, .010, .012, .035, back)
    for t, hh, y in lines: words(a, t, hh, ink, y)


@asset("sign_board_red", "Red board on a lamp pole, 0.9 x 1.2 m", "שלט אדום על עמוד תאורה, 0.9x1.2 מ'", h=3.0, mount="pole", size_board=[.9, 1.2])
def sign_board_red(a):
    with on_pole(a, 2.4, .090, .7): ad(a, .9, 1.2, RD, [("סעו", .33, .14), ("בזהירות", .205, -.16), ("Drive carefully", .088, -.40)])


@asset("sign_board_red_large", "Dark red board on a lamp pole, 1.2 x 1.5 m", "שלט אדום כהה על עמוד תאורה, 1.2x1.5 מ'", of="sign_board_red", h=3.2, mount="pole", size_board=[1.2, 1.5])
def sign_board_red_large(a):
    with on_pole(a, 2.45, .090, .9, (-.45, .45)):
        w, h = 1.2, 1.5; panel(a, w, h, "street_paint", None, r=.012); z = P if a.L < 2 else .0128
        a.parts[-1]["c"][:] = 1.0; [p.__setitem__("c", np.tile(srgb("#7c1420"), (len(p["c"]), 1))) for p in a.parts[-1:] if p["m"] == "street_paint"]
        if a.L < 2: shape(a, [rrect(w - .08, h - .08, .01, 1), rrect(w - .10, h - .10, .01, 1)], WH, z)
        words(a, "שטח", .42, WH, .22); words(a, "לפרסום", .275, WH, -.16); words(a, "Advertising space", .100, WH, -.50)


@asset("sign_board_red_rail", "Low red board at a railing, 1.4 x 0.35 m", "שלט אדום נמוך במעקה, 1.4x0.35 מ'", of="sign_board_red", h=1.0, size_board=[1.4, .35])
def sign_board_red_rail(a):
    for s in (-1, 1):
        if a.L < 2: a.tube([(s * .5, 0, -.05), (s * .5, 0, .98)], .02, GV, a.q(10, 5), up=(0, 1, 0))
        if a.L == 0: a.lathe([(.05, 0), (.045, .01), (.021, .016)], CONC, seg=12, c=(s * .5, 0, 0)); [a.box((s * .5, .022, .70 + q), (.05, .012, .02), GV, r=0) for q in (.03, .20)]
    with a.face((0, .028, .815), "+y"): panel(a, 1.4, .35, RD, WH, .008, .012, .02); words(a, "שטח לפרסום", .195, WH, -.068)


@asset("sign_board_yellow", "Yellow board on a lamp pole", "שלט צהוב על עמוד תאורה", h=3.2, mount="pole", size_board=[.9, 1.1])
def sign_board_yellow(a):
    with on_pole(a, 2.65, .090, .7): ad(a, .9, 1.1, YE, [("לוח", .33, .13), ("מודעות", .205, -.14), ("Notice board", .085, -.36)], BK)


@asset("sign_board_dark", "Dark board on a lamp pole", "שלט כהה על עמוד תאורה", h=3.0, mount="pole", size_board=[1.2, 1.4])
def sign_board_dark(a):
    with on_pole(a, 2.3, .090, .9, (-.4, .4)): ad(a, 1.2, 1.4, BK, [("שטח", .42, .18), ("לפרסום", .27, -.18), ("Advertising space", .098, -.48)], back=BK)


def wheelchair(a, s, m, z, x=0.0, y=0.0):
    """wheelchair symbol, s = height"""
    k = s / 1.0; o = np.array([x, y]); R = lambda q: np.array(q, float) * k + o; n = a.q(22, 12, 8); t = np.radians(np.linspace(118, 378, n)); c = np.array([-.03, -.19]); a.flat(R(np.r_[c + .29 * np.stack([np.cos(t), np.sin(t)], 1), (c + .225 * np.stack([np.cos(t), np.sin(t)], 1))[::-1]]), m, z)
    a.flat(circle(.075 * k, a.q(14, 8, 6), (x - .10 * k, y + .43 * k)), m, z); a.flat(R([(-.15, .32), (-.045, .32), (-.035, .20), (.17, .20), (.17, .135), (-.03, .135), (-.025, .02), (.17, .02), (.27, -.26), (.35, -.225), (.36, -.29), (.235, -.345), (.12, -.05), (-.105, -.05)]), m, z)


@asset("sign_parking_disabled", "Disabled parking sign", "תמרור חניית נכים", h=2.2)
def sign_parking_disabled(a):
    with on_post(a, 2.2, 1.95, clamps=(-.12, .12)): panel(a, .30, .45, BL, WH, .008, .02, .010); wheelchair(a, .30, WH, P if a.L < 2 else .0128, 0, .02)


@asset("sign_totem", "Direction totem with letter A", "שלט הכוונה עומד, אות A", h=2.2)
def sign_totem(a):
    c = "#14284f"; w, d, h = .5, .2, 2.2; a.slab(rrect(w, d, .02, a.q(3, 1, 0)), [(.02, 0), (.02, .05), (0, .055), (0, h - .004), (.004, h)] if a.L == 0 else [(0, 0), (0, h)], "street_paint", tint=c, caps=(a.L == 2, True)); footing(a, .7, .02, .4)
    for sd, y in (("+y", d / 2), ("-y", -d / 2)):
        with a.face((0, y, 0), sd):
            z = .001 if a.L < 2 else .002; a.flat(rrect(.34, .34, .02, a.q(3, 1, 0), (0, 1.88)), RD, z)
            if a.L < 2: text(a, "A", .34, WH, y=1.76, z=z + .0007); text(a, "כניסה", .125, WH, y=1.50, z=z); text(a, "Entrance", .075, WH, y=1.40, z=z); a.flat(arrow((.12, 1.20), (-.13, 1.20), .035, .13, .10), WH, z)
            else: a.flat(rrect(.07, .22, 0, 0, (0, 1.88)), WH, z + .001)


@asset("billboard_pole", "Pylon sign of an event hall, 13 m", "שלט פיילון של אולם אירועים, 13 מ'", h=13.0)
def billboard_pole(a):
    h, W, H = 13.0, 5.0, 2.5; footing(a, 1.4, .08); z = flange(a, .20, DK, .8, .08, .03, .25)
    a.lathe([(.20, z), (.20, h - H - .1), (.20, h - .3), (0, h - .3)] if a.L < 2 else [(0, 0), (.2, 0), (.2, h - .3), (0, h - .3)], DK, seg=a.q(24, 10, 6)); d = .50
    a.box((0, 0, h - H), (W, d, H), BK, r=.012 if a.L == 0 else 0)
    if a.L == 0: a.tube([(-W / 2 + .3, -d / 2 - .25, h + .12), (-W / 2 + .3, -d / 2 - .25, h - H + .1)], .02, DK, 6) if False else None
    for sd, y in (("+y", d / 2), ("-y", -d / 2)):
        with a.face((0, y, h - H / 2), sd):
            if a.L < 2: shape(a, [rrect(W - .16, H - .16, .02, 1), rrect(W - .22, H - .22, .02, 1)], "street_sign_yellow", .0012); text(a, "אולם אירועים", .70, "sign_white", y=.02, z=.004); text(a, "EVENT HALL", .46, "sign_white", y=-.78, z=.004)
            else: a.flat(rrect(3.9, .5, 0, 0, (0, .28)), "sign_white", .004); a.flat(rrect(2.5, .3, 0, 0, (0, -.6)), "sign_white", .004)


if __name__ == "__main__": run()
