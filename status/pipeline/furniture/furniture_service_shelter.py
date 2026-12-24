"""Shelter window, NBC filtration unit, fire hose cabinet."""
from furniture_service_kit import *
from furniture_service_parts import *

WHT, RED, BLK, GRV = "door_white", "door_red", "metal_black", "steel_galv"


def mamad_window(a, w=1.1, h=1.1, t=.30, z0=1.0):
    """shelter window: steel frame through the wall, side-hung inner sash (room side = +y), sliding blast shutter parked in its pocket"""
    A, lp = .045, .008; yF, yB = t / 2 + lp, -t / 2 - .002; P = rect_path(-w / 2, w / 2, z0, z0 + h); n = 1 if a.L < 2 else 0
    s, st = .040, .062; ys = yF - .060       # stop, rebate for the sash
    pr = [(-A, t / 2), (0, t / 2), (0, yB), (.012, yB), (.012, ys - .030), (s, ys - .030), (s, ys), (.012, ys), (.012, yF), (-A, yF)]
    a.sweep(WHT, round2(pr, .002, n, keep=(0, 1, 2, 3, 4)), P, closed=True)
    if a.L == 0: a.sweep("rubber_black", [(.018, ys - .001), (.034, ys - .001), (.032, ys + .0045), (.020, ys + .0045)], P, closed=True, crease=30)
    # blast shutter: steel leaf showing 70 mm out of the pocket at -x, with edge pull
    ysh = -.030; xs0 = -w / 2 + .012; a.box("door_steel", (xs0 + .035, ysh, z0 + .013), (.070, .030, h - .026), .003, skip="x"); a.box(BLK, (xs0 + .0005, ysh, z0 + .012), (.001, .046, h - .024), 0) if a.L < 2 else None
    if a.L < 2:
        for z in (z0 + .0121, z0 + h - .0201): a.box(GRV, (0, ysh, z), (w - .026, .040, .008), 0)
        a.box(BLK, (xs0 + .046, ysh + .0152, z0 + h / 2 - .06), (.018, .0012, .12), 0); a.tube(STEEL, fillet([(xs0 + .058, ysh + .014, z0 + h / 2 - .05), (xs0 + .058, ysh + .036, z0 + h / 2 - .05), (xs0 + .058, ysh + .036, z0 + h / 2 + .05), (xs0 + .058, ysh + .014, z0 + h / 2 + .05)], .010, 3), .0045, 10)
    # inner sash
    g = .015; x0, x1, zz0, zz1 = -w / 2 + g, w / 2 - g, z0 + g, z0 + h - g; d0, d1 = ys + .003, yF + .010
    sp = [(0, d0), (0, d1 - .004), (.004, d1), (st - .010, d1), (st, d1 - .010), (st, d1 - .020), (st - .012, d1 - .020), (st - .012, d0)]
    a.sweep(WHT, round2(sp, [.001, 0, 0, 0, 0, 0, 0, .001], n), rect_path(x0, x1, zz0, zz1), closed=True, crease=30)
    if a.L == 0: a.sweep("rubber_black", [(st - .0005, d1 - .0195), (st + .0045, d1 - .0195), (st + .0025, d1 - .015), (st - .0005, d1 - .0135)], rect_path(x0, x1, zz0, zz1), closed=True, crease=30)
    q = st - .010; a.pane("glass_partition", x0 + q, x1 - q, zz0 + q, zz1 - q, d1 - .024, kind=0, rnd=.4)
    if a.L < 2:   # hinges at -x, two cam levers at +x
        for z in (zz0 + .16, zz1 - .16): hinge(a, x0 - .006, d1 + .002, z, .11, .0085, WHT if a.L else STEEL, 3)
        for z in (zz0 + .22, zz1 - .22):
            with a.at(x1 - .030, d1, z):
                a.extrude_y(STEEL, rrect(.034, .090, .008, a.seg(4, 2)), 0, .008, b=.0015); a.cyl(STEEL, (0, .008, 0), .0115, .022, 20, b=.0015, axis="y"); a.extrude_y(BLK, round2([(-.011, .012), (.011, .012), (.0085, -.118), (-.0085, -.118)], .006, 3 if a.L == 0 else 1), .022, .036, b=.004)
                if a.L == 0: a.screw((0, .008, .035)); a.box(STEEL, (.030, -.004, -.014), (.022, .010, .028), .002)
    else:
        for z in (zz0 + .22, zz1 - .22): patch(a, STEEL, x1 - .030, d1, z, .034, .090); a.box(BLK, (x1 - .030, d1 + .029, z - .118), (.020, .014, .130), 0)
    if a.L == 0:   # instruction label on the sash, drain slot
        with a.at(x0 + .20, d1, zz0 + .031): a.box("alu_silver", (0, .0004, -.014), (.105, .0008, .028), 0, skip="y"); [flat(a, "panel_dark", [(-.046, v), (.046 - .02 * (i % 2), v), (.046 - .02 * (i % 2), v + .0024), (-.046, v + .0024)], .0012) for i, v in enumerate((.006, .000, -.006))]


def corrugated(a, mat, path, r, pitch=.016, amp=.0055, seg=18, lod2=5):
    """flexible hose: ring corrugation along a smooth path"""
    P = np.asarray(path, float); s = np.r_[0, np.cumsum(np.linalg.norm(np.diff(P, axis=0), axis=1))]; L = s[-1]
    if a.L == 2: k = np.linspace(0, L, 7); a.tube(mat, np.stack([np.interp(k, s, P[:, i]) for i in range(3)], 1), r, lod2, caps=None, exact=True); return
    if a.L == 1: k = np.linspace(0, L, max(8, int(L / .05))); a.tube(mat, np.stack([np.interp(k, s, P[:, i]) for i in range(3)], 1), r, 14, caps=None); return
    n = int(round(L / pitch)); k = np.linspace(0, L, 2 * n + 1); R = np.where(np.arange(len(k)) % 2, r + amp * .5, r - amp * .5); a.tube(mat, np.stack([np.interp(k, s, P[:, i]) for i in range(3)], 1), R, seg, caps=None)


def star_knob(a, p, axis, r=.020, mat="plastic_black"):
    with a.at(*p, rx={"y": -90, "z": 0}[axis]):
        a.cyl(mat, (0, 0, 0), r * .45, .010, 14); n = 60 if a.L == 0 else 20; t = 2 * PI * np.arange(n) / n; a.extrude(mat, [(r * (1 - .13 * (1 + cos(5 * i)) * .9) * cos(i), r * (1 - .13 * (1 + cos(5 * i)) * .9) * sin(i)) for i in t], .010, .026, b=.004 if a.L == 0 else 0, crease=60)


def band(a, p, r, axis, w=.014, mat="door_red"):
    """hose clamp ring with bolt lug"""
    a.lathe(mat, [(r, 0), (r + .0035, .001), (r + .0035, w - .001), (r, w)], 28, p, axis, crease=40)


def mamad_filter(a):
    """collective NBC filtration unit: blower with hand crank on the wall, filter drum on a dolly, pre-filter and hoses. Wall at y = -0.225"""
    yw = -.225; D = V3(-.075, .005, 0); R = .200; z0, z1 = .125, .845
    # drum on its dolly
    if a.L == 2:
        c = (D[0], D[1], 0); a.lathe("panel_white", [(R, z0), (R, z1 - .012)], 10, c, exact=True); a.lathe(RED, [(R + .010, z1 - .013), (R + .010, z1 + .009)], 10, c, exact=True); a.lathe("panel_white", [(R + .009, z1 + .009), (.070, z1 + .034), (0, z1 + .036)], 10, c, exact=True)
        a.lathe(BLK, [(R * .97, z0 - .026), (R * .97, z0)], 8, c, exact=True); h = _hose1(D, z1, yw); a.tube("rubber_black", [h[int(i * (len(h) - 1) / 4)] for i in range(5)], .054, 4, caps=None, exact=True)
        for q in (45, 135, 225, 315): a.box(GRV, (D[0] + R * .78 * cos(rad(q)), D[1] + R * .78 * sin(rad(q)), 0), (.030, .050, z0 - .026), 0, skip="zZ")
        a.box("panel_white", (-.135, yw + .005, 1.01), (.300, .010, .520), 0, skip="y"); a.cyl("steel_painted_green", (-.135, yw + .02, 1.255), .116, .095, 8, axis="y", exact=True, caps="top"); a.cyl("steel_painted_green", (-.245, yw + .078, 1.46), .062, .235, 6, axis="x", exact=True)
        a.cyl("panel_white", (.185, yw, 1.415), .097, .125, 8, axis="y", exact=True, caps="top"); a.box("panel_white", (.150, yw + .040, 1.03), (.135, .080, .170), 0, skip="y"); return
    a.lathe("panel_white", [(0, z0), (R - .012, z0), (R - .003, z0 + .003), (R, z0 + .012)] + [q for zc in (.33, .60) for q in ((R, z0 + zc - .020), (R + .0055, z0 + zc - .010), (R + .0075, z0 + zc), (R + .0055, z0 + zc + .010), (R, z0 + zc + .020))] + [(R, z1 - .006), (R - .003, z1)], 48, (D[0], D[1], 0), crease=32)
    a.lathe("panel_white", [(R + .006, z1 - .010), (R + .007, z1 + .014), (R + .003, z1 + .020), (R - .020, z1 + .022), (R - .034, z1 + .014), (R - .060, z1 + .014), (.075, z1 + .034), (.058, z1 + .036), (0, z1 + .036)], 48, (D[0], D[1], 0), crease=32)     # lid
    a.lathe(RED, [(R + .0065, z1 - .013), (R + .0125, z1 - .010), (R + .0125, z1 + .006), (R + .0065, z1 + .009)], 48, (D[0], D[1], 0), crease=40)
    with a.at(D[0], D[1], z1 - .002, rz=62): a.box(RED, (0, R + .021, -.013), (.030, .022, .024), .002); a.cyl(STEEL, (-.028, R + .024, -.001), .0045, .056, 10, axis="x"); a.box(STEEL, (.034, R + .024, -.0065), (.008, .013, .013), .001)
    for q in (20, 140, 260):   # lifting handles
        with a.at(D[0], D[1], .60, rz=q): a.tube(STEEL, fillet([(-.045, R - .002, 0), (-.045, R + .030, 0), (.045, R + .030, 0), (.045, R - .002, 0)], .010, 3 if a.L == 0 else 1), .005, 10) if q != 260 else None
    a.extrude(BLK, circle(R * .97, 28 if a.L == 0 else 14, c=(D[0], D[1])), z0 - .026, z0 - .001, b=.003)
    for q in (45, 135, 225, 315):   # castors
        x, y = D[0] + R * .78 * cos(rad(q)), D[1] + R * .78 * sin(rad(q)); a.cyl(GRV, (x, y, .082), .018, .017, 14); a.box(GRV, (x, y, .050), (.034, .030, .034), .002) if a.L == 0 else None; a.cyl("rubber_black", (x - .010, y, .031), .031, .020, 22, b=.004, axis="x"); a.cyl(GRV, (x - .0145, y, .031), .012, .029, 14, axis="x")
    # drum outlet, hose to the blower
    a.cyl("panel_white", (D[0], D[1], z1 + .034), .056, .040, 30, b=.002); h1 = _hose1(D, z1, yw); corrugated(a, "rubber_black", h1, .053, seg=13); band(a, (D[0], D[1], z1 + .050), .0565, "z"); e = h1[-1]; band(a, (e[0] - .016, e[1], e[2]), .0565, "x")
    # blower: back plate, volute, motor, crank
    zc = 1.255; xb = -.135
    a.extrude_y("panel_white", rrect(.300, .520, .012, a.seg(4, 2), c=(xb, 1.270)), yw, yw + .010, b=.002)
    th = np.linspace(rad(-90), rad(270), 40 if a.L == 0 else 20); spiral = [(xb + (.098 + .032 * i / (len(th) - 1)) * cos(-t_), zc - (.098 + .032 * i / (len(th) - 1)) * sin(-t_)) for i, t_ in enumerate(th)]
    a.extrude_y("steel_painted_green", spiral, yw + .030, yw + .112, b=.004, crease=30); a.lathe("steel_painted_green", [(.105, 0), (.107, .004), (.085, .010), (.050, .013), (.046, .020), (0, .020)], 36, (xb, yw + .1115, zc), "y", crease=40)
    for q in range(6): th_ = rad(60 * q + 15); a.screw((xb + .096 * cos(th_), yw + .1155, zc + .096 * sin(th_)), .0055)
    a.box(BLK, (xb, yw + .020, zc - .070), (.10, .024, .14), .002)
    # crank with folding handle
    xk, zk = xb, zc; a.cyl(STEEL, (xk, yw + .130, zk), .0135, .034, 20, b=.002, axis="y")
    with a.at(xk, yw + .150, zk, ry=-128): a.extrude_y(STEEL, rrect(.198, .026, .0129, a.seg(8, 3), c=(.086, 0)), 0, .009, b=.0015); a.cyl(STEEL, (.172, .008, 0), .006, .016, 12, axis="y"); a.lathe("plastic_black", [(0, 0), (.012, 0), (.0150, .006), (.0160, .040), (.0140, .078), (.010, .088), (0, .090)], 22, (.172, .022, 0), "y", crease=50)
    # motor above the volute with cooling ribs, terminal box
    zm = 1.460; a.cyl("steel_painted_green", (xb - .110, yw + .078, zm), .058, .205, 36, b=.006, axis="x"); a.cyl(BLK, (xb + .094, yw + .078, zm), .060, .034, 36, b=.008, axis="x"); a.box("steel_painted_green", (xb, yw + .0155, zm - .045), (.12, .030, .09), .003)
    if a.L == 0:
        for i in range(18):
            q = rad(20 * i); a.box("steel_painted_green", (xb - .010, yw + .078 + .0605 * cos(q), zm + .0605 * sin(q) - .0012), (.170, .0085, .0024), 0, rx=math.degrees(q))
    a.box("plastic_black", (xb - .030, yw + .140, zm - .032), (.085, .030, .064), .004); a.box("alu_silver", (xb - .030, yw + .1558, zm - .012), (.060, .0012, .028), 0) if a.L == 0 else None
    # control box with switch, lamp and flow gauge
    with a.at(.150, yw, 1.115):
        a.box("panel_white", (0, .040, -.085), (.135, .080, .170), .005); a.lathe(BLK, [(.036, 0), (.036, .010), (.033, .012), (.031, .012), (.031, .0065)], 32, (0, .0795, .035), "y", crease=40); a.cyl("paper", (0, .0795, .035), .0315, .0062, 28, axis="y")
        a.cyl(RED, (-.034, .0795, -.050), .0125, .012, 20, b=.002, axis="y"); a.cyl("sign_exit_green", (.034, .0795, -.050), .0125, .012, 20, b=.002, axis="y"); a.cyl("led_status_green", (0, .0795, -.050), .0065, .006, 14, b=.0015, axis="y")
        if a.L == 0:
            t = np.linspace(rad(210), rad(-30), 12); flat(a, "sign_exit_green", [(.027 * cos(i), .035 + .027 * sin(i)) for i in t[3:9]] + [(.022 * cos(i), .035 + .022 * sin(i)) for i in t[3:9][::-1]], .0862); flat(a, RED, [(.027 * cos(i), .035 + .027 * sin(i)) for i in t[:4]] + [(.022 * cos(i), .035 + .022 * sin(i)) for i in t[:4][::-1]], .0862); flat(a, BLK, [(-.0015, .031), (.0015, .031), (.0085, .057), (.0070, .0575)], .0866)
        a.tube("rubber_black", spline([(-.030, .040, .085), (-.034, .046, .17), (-.120, .055, .30), (-.200, .100, .345)], 5 if a.L == 0 else 2), .0045, 8)
    # pre-filter canister on the wall pipe
    xp, zp = .185, 1.415; a.cyl("panel_white", (xp, yw, zp), .052, .030, 28, axis="y"); a.cyl(GRV, (xp, yw, zp), .072, .006, 30, b=.001, axis="y")
    a.lathe("panel_white", [(.070, .020), (.094, .022), (.098, .027), (.098, .118), (.095, .123), (.070, .126), (.040, .123), (0, .123)], 40, (xp, yw, zp), "y", crease=35); band(a, (xp, yw + .070, zp), .0985, "y", .012, STEEL)
    a.box(STEEL, (xp, yw + .1305, zp - .009), (.178, .006, .018), .0015); star_knob(a, (xp, yw + .133, zp), "y", .024)
    # flexible hose from the pre-filter down to the volute inlet
    h2 = spline([(xp - .02, yw + .060, zp - .088), (xp - .03, yw + .064, zp - .125), (xp - .085, yw + .070, zp - .160), (xb + .150, yw + .070, zc + .006), (xb + .110, yw + .070, zc)], 6); corrugated(a, "hose_grey", h2, .030, .011, .004, 14)
    # signs
    if a.L < 2:
        with a.at(D[0], D[1], .40), a.at(rz=-20): k = 1 + a.L; _wrap(a, "label_yellow", R + .0010 * k, .150, .088, 0); _wrap(a, "panel_dark", R + .0018 * k, .130, .006, .024); _wrap(a, "door_red", R + .0018 * k, .130, .008, -.032)
    if a.L == 0:
        with a.at(D[0], D[1], .40):
            with a.at(rz=-20): _wrap(a, "panel_dark", R + .0018, .130, .003, .008); _wrap(a, "panel_dark", R + .0018, .100, .003, -.004, -.015); _wrap(a, "panel_dark", R + .0018, .118, .003, -.016, -.006)
    with a.at(.150, yw, .925): a.extrude_y("sign_exit_green", rrect(.150, .075, .004, 2), 0, .002, top=False); text(a, "label_white", "מערכת סינון", .0165, 0, .008, .0026); text(a, "label_white", "AIR FILTRATION", .0095, 0, -.017, .0026)


def _hose1(D, z1, yw):
    """drum outlet -> blower inlet"""
    x, y, _ = D; return spline([(x, y, z1 + .060), (x, y, z1 + .100), (x + .045, y - .010, z1 + .165), (x + .090, y - .050, z1 + .215), (x + .105, yw + .080, z1 + .300), (x + .075, yw + .070, 1.215), (x + .030, yw + .070, 1.215)], 8)


def _wrap(a, mat, r, w, h, z, dx=0.0):
    """label wrapped around a vertical cylinder, centred on +y"""
    n = 8; t = [(-(w / 2) + w * i / n + dx) / r for i in range(n + 1)]
    for i in range(n):
        p = [(-r * sin(t[i]), r * cos(t[i])), (-r * sin(t[i + 1]), r * cos(t[i + 1]))]; a.add(mat, [(*p[0], z - h / 2), (*p[1], z - h / 2), (*p[1], z + h / 2), (*p[0], z + h / 2)], [(-sin(t[i]), cos(t[i]), 0), (-sin(t[i + 1]), cos(t[i + 1]), 0)] + [(-sin(t[i + 1]), cos(t[i + 1]), 0), (-sin(t[i]), cos(t[i]), 0)], [(t[i] * r, 0), (t[i + 1] * r, 0), (t[i + 1] * r, h), (t[i] * r, h)], [[0, 1, 2], [0, 2, 3]])


# ------------------------------------------------------------------ fire point
def extinguisher(a, x, y, z, h=.50, r=.072, far=False):
    """6 kg powder extinguisher"""
    if a.L == 2:
        a.lathe(RED, [(r, 0), (r, h * .69), (r * .50, h * .805), (.020, h * .815)], 8, (x, y, z), exact=True, a0=22.5, a1=382.5); w = r * .383 * 1.9
        a.quad("label_white", [(x + w / 2, y + r * .924 + .002, z + h * .27), (x - w / 2, y + r * .924 + .002, z + h * .27), (x - w / 2, y + r * .924 + .002, z + h * .53), (x + w / 2, y + r * .924 + .002, z + h * .53)]); zt = z + h * .81
        if not far: a.box(BLK, (x, y + .040, zt + .010), (.024, .105, h * .11), 0, skip="z"); return       # inside the cabinet
        a.box("gold_brushed", (x, y, zt - .002), (.030, .030, .032), 0, skip="zZ"); a.box(BLK, (x, y + .036, zt + .029), (.022, .110, .015), 0); a.box(BLK, (x, y + .044, zt + .052), (.022, .112, .009), 0)
        a.tube("rubber_black", [(x - .012, y, zt + .036), (x - r - .012, y + .016, zt - .050), (x - r - .012, y + .022, z + h * .20)], .0115, 3, caps=None, exact=True); return
    a.cyl("plastic_black", (x, y, z), r + .002, .022, 32, b=.003); a.lathe(RED, [(r - .002, .020), (r, .026), (r, h * .68), (r * .96, h * .725), (r * .80, h * .775), (r * .50, h * .805), (.020, h * .815)], 36, (x, y, z), crease=50); a.cyl("gold_brushed", (x, y, z + h * .81), .017, .030, 20, b=.001)
    zt = z + h * .81 + .028; a.box(BLK, (x, y, zt), (.026, .040, .020), .003)
    a.box(BLK, (x, y + .048, zt + .011), (.022, .096, .006), .002); a.cyl(STEEL, (x - .0145, y + .008, zt + .021), .0042, .029, 12, axis="x")
    with a.at(x, y + .008, zt + .018, rx=13): a.box(BLK, (0, .046, 0), (.022, .112, .006), .002)
    a.cyl("chrome", (x + .012, y - .004, zt + .008), .0125, .008, 18, b=.001, axis="x"); a.cyl("paper", (x + .0202, y - .004, zt + .008), .0105, .0006, 16, axis="x") if a.L == 0 else None
    a.tube("rubber_black", spline([(x - .012, y, zt + .010), (x - .050, y + .010, zt + .004), (x - r - .012, y + .020, zt - .09), (x - r - .012, y + .022, z + h * .36)], 6 if a.L == 0 else 3), .0085, 12); a.cyl("plastic_black", (x - r - .012, y + .022, z + h * .20), .0085, h * .17, 14, r2=.0115)
    if a.L == 1:
        with a.at(x, y, z + h * .40): _wrap(a, "label_white", r + .0020, .120, .135, 0); _wrap(a, RED, r + .0040, .108, .020, .050); _wrap(a, "sign_blue", r + .0040, .100, .022, -.006)
    if a.L == 0:
        with a.at(x, y, z + h * .40): _wrap(a, "label_white", r + .0008, .120, .135, 0); _wrap(a, RED, r + .0015, .108, .020, .050); _wrap(a, "panel_dark", r + .0015, .100, .003, .026); _wrap(a, "panel_dark", r + .0015, .100, .003, .016); _wrap(a, "sign_blue", r + .0015, .100, .022, -.006); _wrap(a, "panel_dark", r + .0015, .100, .003, -.030); _wrap(a, "panel_dark", r + .0015, .080, .003, -.040, -.01); _wrap(a, "panel_dark", r + .0015, .100, .003, -.050)


def hose_reel(a, x, y, z, R=.255, wd=.105, hose="rubber_black"):
    """30 m semi-rigid hose reel, axis along y, wound hose visible behind the smaller front disc"""
    y0, y1 = y - wd / 2, y + wd / 2; Rf, Rh, r = .128, R - .014, .0118
    if a.L == 2: a.cyl(hose, (x, y0, z), Rh, wd, 12, axis="y", exact=True, caps="top"); a.cyl(RED, (x, y1 + .003, z), Rf, .002, 10, axis="y", exact=True, caps="top"); return
    disc = lambda R_: [(0, .004), (.050, .004), (.058, .010), (.098, .010), (.108, .003), (R_ - .016, .003), (R_ - .009, .0065), (R_ - .003, .0070), (R_, .003), (R_ - .003, -.001), (R_ - .010, -.001), (R_ - .020, -.0020), (.050, -.0020), (0, -.0020)][::-1] if a.L == 0 else [(0, .006), (.098, .010), (.108, .003), (R_ - .012, .003), (R_ - .002, .007), (R_ - .010, -.001), (0, -.0020)][::-1]
    a.lathe(RED, disc(R), 52, (x, y0, z), "-y", crease=45); a.lathe(RED, disc(Rf), 44, (x, y1 + .004, z), "y", crease=45)
    # wound hose: front face shows the layers, rim shows the turns
    n = int((Rh - Rf + .012) / (2 * r)); m = 4 if a.L == 0 else 2; pr = []
    for k in range(int((wd - .012) / (2 * r))): c = y0 + .008 + r * (2 * k + 1) - y; pr += [(Rh - r + r * sin(PI * q / m), c - r * cos(PI * q / m)) for q in range(m + (0 if k < int((wd - .012) / (2 * r)) - 1 else -(m // 2) + 1))]
    ce = pr[-1][1]
    for k in range(n): c = Rh - r - 2 * r * k; pr += [(c + r * cos(PI * q / m), ce + r * sin(PI * q / m)) for q in range(1 if k else (1 if m == 2 else 1), m + 1)]
    pr.append((pr[-1][0] - .01, ce)); a.lathe(hose, pr, 52, (x, y, z), "y", crease=70)
    a.cyl("gold_brushed", (x, y1 + .006, z), .021, .022, 24, b=.003, axis="y"); a.cyl(STEEL, (x, y1 + .027, z), .011, .007, 6, axis="y", exact=True)
    for i in range(5 if a.L == 0 else 0): q = rad(72 * i + 90); a.cyl(BLK, (x + .078 * cos(q), y1 + .0138, z + .078 * sin(q)), .0105, .0010, 18, axis="y")


def fire_cabinet(a, w=.90, d=.25, h=.90, z0=.70, hang_sign=True):
    """red steel cabinet with glazed door: hose reel, valve, extinguisher; wall at y = -d/2"""
    y0, y1 = -d / 2, d / 2; t = .0016; x0, x1, z1 = -w / 2, w / 2, z0 + h; yb = y1 - .024     # body front
    # body: outer tray with return flanges, light inside
    k = .010 if a.L < 2 else 0; pr = [(0, y0), (0, yb - .002), (.002, yb), (.020, yb), (.020, yb - t), (t, yb - t), (t, y0)]
    a.sweep(RED, pr if a.L < 2 else [(0, y0), (0, yb), (.020, yb), (.020, y0)], rect_path(x0, x1, z0, z1), closed=True, crease=30)
    a.box("panel_white", (0, y0 + .002, z0 + t), (w - 2 * t, .002, h - 2 * t), 0, skip="xXzZy")
    # contents
    zr = z0 + .455; xr = w / 2 - .285; ym = y0 + .125; yn = ym + .075; zn = z0 + .170     # reel axis, nozzle in front of its lower edge
    hose_reel(a, xr, ym, zr); extinguisher(a, -w / 2 + .125, y0 + .115, z0 + .012)
    if a.L < 2:   # reel bracket, supply pipe, brass ball valve, nozzle
        a.box(BLK, (xr, y0 + .012, zr - .05), (.06, .020, .10), .002); a.cyl(BLK, (xr, y0 + .010, zr), .016, .060, 18, axis="y"); M = "gold_brushed"; xv, zv = x1 - .055, z0 + .815
        a.cyl(GRV, (xv, y0 + .085, zv + .012), .0135, .072, 18); a.cyl(M, (xv, y0 + .085, zv - .036), .0185, .050, 20, b=.002); a.cyl(M, (xv, y0 + .085, zv - .052), .0205, .017, 6, exact=True); a.cyl(M, (xv, y0 + .085, zv + .010), .0205, .015, 6, exact=True)
        a.cyl(STEEL, (xv, y0 + .100, zv - .012), .0065, .024, 12, axis="y"); a.box("door_red", (xv - .034, y0 + .126, zv - .018), (.090, .004, .014), .0015)
        a.tube("rubber_black", spline([(xv, y0 + .085, zv - .052), (xv, y0 + .085, zv - .11), (xv - .012, y0 + .07, zv - .20), (xr + .17, y0 + .045, zr + .02), (xr + .03, y0 + .040, zr)], 6 if a.L == 0 else 3), .0118, 12)
        a.lathe("plastic_black", [(0, 0), (.009, 0), (.0105, .004), (.0105, .050), (.0145, .056), (.0145, .094), (.0125, .098), (0, .098)], 20, (xr - .095, yn, zn), "x", crease=40); a.cyl(M, (xr + .003, yn, zn), .0125, .024, 18, b=.0015, axis="x")
        a.tube("rubber_black", spline([(xr + .025, yn, zn), (xr + .075, yn, zn + .001), (xr + .147, yn - .013, zn + .026), (xr + .185, yn - .035, zn + .095), (xr + .216, yn - .060, zr - .02)], 6 if a.L == 0 else 3), .0118, 12); a.box(STEEL, (xr - .040, (y0 + yn) / 2 + .010, zn - .0178), (.016, yn - y0 + .016, .003), .0008); a.box(STEEL, (xr - .040, yn + .0165, zn - .0178), (.016, .003, .016), .0008)     # shelf bracket of the nozzle
        a.box(STEEL, (xr - .040, y0 + .0045, zn - .040), (.016, .003, .045), .0008)
    # door: pressed frame with glass, lettering on the lower rail
    g = .0025; dx0, dx1, dz0, dz1 = x0 + g, x1 - g, z0 + g, z1 - g; fr, br = .055, .125; yd0, yd1 = yb + .0025, y1; W0, W1, Z0, Z1 = dx0 + fr, dx1 - fr, dz0 + br, dz1 - fr
    a.extrude_y(RED, rrect(dx1 - dx0, dz1 - dz0, 0, c=(0, (dz0 + dz1) / 2)), yd1 - .0165, yd1, holes=[rrect(W1 - W0, Z1 - Z0, .016, a.seg(5, 2), c=((W0 + W1) / 2, (Z0 + Z1) / 2))], b=.0025, hole_b=.0025)
    if a.L < 2: a.sweep(RED, [(0, yd0), (t, yd0), (t, yd1 - .016), (0, yd1 - .016)], rect_path(dx0 + .001, dx1 - .001, dz0 + .001, dz1 - .001), closed=True, crease=30)
    if a.L == 0: a.sweep("rubber_black", [(-.004, yd1 - .0205), (.006, yd1 - .0205), (.006, yd1 - .0160), (-.004, yd1 - .0160)], rect_path(W0, W1, Z0, Z1), closed=True, crease=30)
    a.pane("glass_door", W0 - .003, W1 + .003, Z0 - .003, Z1 + .003, yd1 - .0150, kind=5, rnd=.7)
    if a.L < 2:
        for z in (z0 + .13, z1 - .13): hinge(a, x0 - .003, yb + .004, z, .070, .0050, RED if a.L else STEEL, 2, False)
        with a.at(x1 - .031, y1, z0 + .52): a.cyl("chrome", (0, 0, 0), .0145, .0035, 26, b=.001, axis="y"); a.cyl("chrome", (0, .003, 0), .0085, .004, 18, b=.001, axis="y"); a.extrude_y(BLK, [(-.0045, -.0026), (.0045, -.0026), (0, .0052)], .0068, .0074) if a.L == 0 else None; a.extrude_y(STEEL, rrect(.022, .072, .006, a.seg(4, 2), c=(0, -.072)), 0, .012, b=.003)
        with a.at(0, y1 + .0008, z0 + g + br / 2): text(a, "label_white", "כיבוי אש", .046, -.005, -.018, 0, lod=1); text(a, "label_white", "FIRE HOSE", .020, .235, -.005, 0); flat(a, "label_white", (fl := flame(5 if a.L == 0 else 2))[0], 0, fl[1], -.335, -.038, .076, lod=1)
    if hang_sign:   # flag sign on the wall above
        zs = z1 + .055
        with a.at(0, y0, zs + .10): hose_sign(a)


ASSETS = [
    dict(id="mamad_window", fn=mamad_window, size=[1.1, .30, 1.1], opening=[1.1, 1.1], wall=.30, mount="wall", z0=1.0, note="origin = floor below the centre of the wall opening, y=0 = wall centre line; opening 1.10 x 1.10, sill z=1.00; +y = room side; for other walls use the thickness variants"),
    dict(id="mamad_window_t25", fn=mamad_window, kw=dict(t=.25), size=[1.1, .25, 1.1], opening=[1.1, 1.1], wall=.25, mount="wall", z0=1.0, variant_of="mamad_window", note="wall 0.25"),
    dict(id="mamad_window_t40", fn=mamad_window, kw=dict(t=.40), size=[1.1, .40, 1.1], opening=[1.1, 1.1], wall=.40, mount="wall", z0=1.0, variant_of="mamad_window", note="wall 0.40"),
    dict(id="mamad_filter", fn=mamad_filter, size=[.6, .45, 1.6], mount="wall+floor", note="origin on the floor, wall plane at y=-0.225; blower and pre-filter hang on the wall, drum stands on castors"),
    dict(id="fire_cabinet", fn=fire_cabinet, size=[.9, .25, .9], mount="wall", z0=.70, note="0.90 wide as drawn in the plans; origin on the floor, wall plane at y=-0.125; cabinet z 0.70-1.60, door faces +y (hinge -x), sign on the wall above up to z=1.86"),
    dict(id="extinguisher", fn=lambda a: extinguisher(a, 0, 0, 0, far=True), size=[.17, .17, .50], mount="floor", note="6 kg extinguisher, free standing or on a bracket"),
]
