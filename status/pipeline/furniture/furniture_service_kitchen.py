"""Reception desk, kitchenette and appliances."""
from furniture_service_kit import *
from furniture_service_parts import *
from furniture_service_wc import bowl, soap_pump, bez, sup

LAM, OAK, BLK, DRK = "laminate_white", "wood_oak", "metal_black", "panel_dark"


def cup(a, x, y, z, r=.040, h=.075, mat="ceramic_white", handle=0.0, fill=None):
    """thin-walled cup, handle = direction in degrees (None = without)"""
    if a.L == 2: a.cyl(mat, (x, y, z), r * .8, h, 8, r2=r, exact=True); return
    t = .003; pr = [(0, 0), (r * .58, 0), (r * .62, .002), (r * .90, h * .42), (r, h - .001), (r - t * .5, h), (r - t, h - .001), (r * .90 - t, h * .42), (r * .58, .006), (0, .005)]
    a.lathe(mat, pr if a.L == 0 else [pr[i] for i in (0, 1, 3, 4, 6, 8, 9)], 24, (x, y, z), crease=50)
    if fill: a.cyl(fill, (x, y, z + h * .80), r * .95 - t, .0008, 24, caps="top")
    if handle is not None and a.L == 0:
        with a.at(x, y, z, rz=handle): a.tube(mat, fillet([(r * .84, 0, h * .24), (r * 1.55, 0, h * .30), (r * 1.62, 0, h * .78), (r * .95, 0, h * .84)], .012, 3), .0036, 8, caps=None)


def plates(a, x, y, z, n=5, r=.115, mat="ceramic_white"):
    k = .0065 * (n - 1)
    if a.L == 2: a.cyl(mat, (x, y, z), r * .94, k + .0165, 8, r2=r, exact=True); return
    if a.L == 1: a.lathe(mat, [(r * .62, 0), (r, .0145), (r, k + .0165), (r * .62, k + .0055), (0, k + .0050)], 28, (x, y, z), crease=30); return     # outline of the whole stack
    for i in range(n): a.lathe(mat, [(r * .55, .000), (r * .62, .0015), (r, .0145), (r - .001, .0165), (r * .62, .0055), (0, .0050)], 28, (x, y, z + .0065 * i), crease=40)


def glass_cup(a, x, y, z, r=.034, h=.09):
    a.lathe("plastic_grey" if a.L == 2 else "alu_silver", [(0, 0), (r * .85, 0), (r, h), (r - .002, h), (r * .8, .006), (0, .006)], 18 if a.L == 0 else 10, (x, y, z))


# ------------------------------------------------------------------ reception
def reception_desk(a, w=3.4, d=.9, h=1.1, low=.95, led="led_office_warm"):
    """folded white ribbon (counter, step, accessible desk) over a reeded oak body. Visitors at +y, staff at -y"""
    t, zl, zw = .040, .78, .74; X0, X1 = -w / 2, w / 2; xs = X1 - low if low else X1; yf, yb, yc = d / 2, -d / 2, .10; b = .003
    # high ribbon (counter with both cheeks) and end panel(s) closing the staff side
    zr = zl + .0003 if low else 0; P = [(X0, 0), (X0 + t, 0), (X0 + t, h - t), (xs - t, h - t), (xs - t, zr), (xs, zr), (xs, h), (X0, h)]
    a.extrude_y(LAM, round2(P, [0, 0, .001, .001, 0, 0, .004, .004], 2 if a.L == 0 else 0), yc, yf, b=b)
    for l, r in [(X0, X0 + t)] + ([] if low else [(X1 - t, X1)]): a.extrude_x(LAM, round2([(yb, 0), (yc - .0008, 0), (yc - .0008, h), (yc - .06, h), (yb, zw + .02)], [0, 0, 0, .05, .03], 4 if a.L == 0 else 1), l, r, b=b)
    if low:   # accessible desk: one folded slab over the full depth
        a.extrude_y(LAM, round2([(xs - t, zl - t), (X1 - t, zl - t), (X1 - t, 0), (X1, 0), (X1, zl), (xs - t, zl)], [0, .001, 0, 0, .004, 0], 2 if a.L == 0 else 0), yb, yf, b=b)
        a.box(LAM, (xs - t / 2, (yb + .02 + yc) / 2, 0), (t, yc - yb - .02, zl - t - .0006), b, sharp="Z")
    # reeded front of the high part, plinth, light lines
    bx0, bx1 = X0 + t + .0015, xs - t - .0015; yr = yf - .035; reeded(a, OAK, bx0, bx1, yr, .10, h - t - .014, .0318, .011, .014)
    a.box(BLK, ((bx0 + bx1) / 2, yr - .085, 0), (bx1 - bx0, .018, .118), 0, skip="xX"); a.box(BLK, ((bx0 + bx1) / 2, yr - .045, .100 - .002), (bx1 - bx0, .066, .002), 0, skip="xX") if a.L == 0 else None
    a.box(led, ((bx0 + bx1) / 2, yr - .020, h - t - .0095), (bx1 - bx0 - .004, .010, .0065), 0, skip="xX"); a.box(led, ((bx0 + bx1) / 2, yr - .0345, .0905), (bx1 - bx0 - .004, .010, .0075), 0, skip="xX")
    a.box(BLK, ((bx0 + bx1) / 2, yr - .030, h - t - .013), (bx1 - bx0, .009, .013), 0, skip="xX") if a.L == 0 else None
    # inner lining, pigeonholes between worktop and counter
    yi = yr - .027; a.box(LAM, ((bx0 + bx1) / 2, yi - .006, .02), (bx1 - bx0, .012, h - t - .022), 0, skip="xXY")
    n = max(2, round((bx1 - bx0) / .47))
    if a.L < 2:
        a.box(OAK, ((bx0 + bx1) / 2, (yc + .012 + yi - .012) / 2, .895), (bx1 - bx0, yi - .012 - yc - .012, .016), .001, sharp="xXY")
        for i in range(1, n): x = lerp(bx0, bx1, i / n); [a.box(OAK, (x, (yc + .010 + yi - .012) / 2, z0), (.016, yi - .012 - yc - .010, z1 - z0), .001, sharp="YzZ", grain="z") for z0, z1 in ((zw, .895), (.911, h - t))]
    # staff worktop with cable grommets
    a.box(OAK, ((bx0 + bx1) / 2, (yb + .004 + yi - .012) / 2, zw - .026), (bx1 - bx0, yi - .012 - yb - .004, .026), .002, sharp="xXY")
    if a.L < 2:
        for q in (-1, 1): a.lathe("plastic_black", [(.026, .0005), (.0305, 0), (.0310, .0012), (.0295, .0028), (.026, .0028)], 28, (lerp(bx0, bx1, .5 + .22 * q), .02, zw), crease=40); a.cyl("plastic_black", (lerp(bx0, bx1, .5 + .22 * q), .02, zw + .0004), .0262, .0014, 24, caps="top")
        a.box("steel_galv", ((bx0 + bx1) / 2, .12, zw - .085), (bx1 - bx0 - 1.2 if bx1 - bx0 > 1.6 else .5, .10, .003), 0); a.box("steel_galv", ((bx0 + bx1) / 2, .17, zw - .085), (bx1 - bx0 - 1.2 if bx1 - bx0 > 1.6 else .5, .003, .058), 0)
    # drawer pedestals facing the staff
    for x in ([bx0 + .235, bx1 - .235] if bx1 - bx0 > 1.5 else [bx1 - .235]):
        pw, py0, py1, pz0, pz1 = .43, yb + .045, yc + .09, .055, zw - .030; a.box(LAM, (x, (py0 + .020 + py1) / 2, pz0), (pw, py1 - py0 - .020, pz1 - pz0), .0015); H = [.135, .235, .275]; z = pz1
        for i, q in enumerate(H):
            z -= q + (.003 if i else 0)
            if a.L == 2: continue
            a.box(LAM, (x, py0 + .009, z), (pw - .001, .018, q - (.016 if a.L == 0 else 0)), .0015)
            if a.L == 0: a.box(BLK, (x, py0 + .013, z + q - .015), (pw - .004, .010, .014), 0)
        if a.L == 2: a.box(LAM, (x, py0 + .009, z), (pw, .018, pz1 - z), 0)
        for u in (-1, 1):
            for v in (0, 1): a.cyl(BLK, (x + u * .18, lerp(py0 + .07, py1 - .06, v), 0), .018, pz0, 14, caps="none") if a.L < 2 else None
    if low:   # recessed front of the accessible desk, leaves knee space for a wheelchair user
        lx0, lx1 = xs + .001, X1 - t - .001; reeded(a, OAK, lx0, lx1, .02, .10, zl - t - .001, .0318, .011, .014); a.box(LAM, ((lx0 + lx1) / 2, .02 - .0315, .02), (lx1 - lx0, .012, zl - t - .021), 0, skip="xXY"); a.box(BLK, ((lx0 + lx1) / 2, -.022, 0), (lx1 - lx0, .018, .10), 0, skip="xXZ")
        a.box(LAM, (xs - t / 2, (yc + yr - .02) / 2, .10), (t - .002, yr - .02 - yc, zl - t - .1005), .002, sharp="Z"); a.box(BLK, (xs - t / 2 - .01, (yc + yr - .09) / 2, 0), (.018, yr - .09 - yc, .10), 0, skip="Z") if a.L < 2 else None
        a.box(led, ((lx0 + lx1) / 2, .02 - .0345, .0905), (lx1 - lx0 - .004, .010, .0075), 0, skip="xX")


# ------------------------------------------------------------------ kitchenette
def tap_arc(a, x, y, z, mat=BLK, h=.33, reach=.20):
    """high-arc single lever kitchen tap, spout to +y"""
    if a.L == 2: a.tube(mat, [(x, y, z), (x, y, z + h), (x, y + reach, z + h), (x, y + reach, z + h - .10)], .012, 4, exact=True); return
    a.cyl(mat, (x, y, z), .0265, .005, 28, b=.0015); a.cyl(mat, (x, y, z + .004), .0225, .078, 28, b=.003)
    n = 14 if a.L == 0 else 6; r = reach / 2; a.tube(mat, [(x, y, z + .07), (x, y, z + h - r)] + [(x, y + r - r * cos(PI * i / n), z + h - r + r * sin(PI * i / n)) for i in range(1, n + 1)] + [(x, y + reach, z + h - r - .035)], .0118, 16)
    a.cyl(mat, (x, y + reach, z + h - r - .070), .0142, .040, 20, b=.0015); a.cyl("plastic_grey", (x, y + reach, z + h - r - .0712), .0105, .002, 14) if a.L == 0 else None
    a.cyl(mat, (x + .018, y, z + .050), .0125, .028, 18, b=.002, axis="x"); a.tube(mat, [(x + .038, y, z + .050), (x + .046, y + .008, z + .080), (x + .060, y + .012, z + .122)], [.0052, .0050, .0044] if a.L == 0 else .005, 10, caps="round")


def _front(a, x0, x1, z0, z1, y, mat, t=.019, g=.0015): a.box(mat, ((x0 + x1) / 2, y - t / 2, z0), (x1 - x0 - 2 * g, t, z1 - z0), .0012, grain="z")


def kitchen_counter(a, w=2.4, d=.65, h=.92, sink=0, props=True, sink_x=None):
    """handleless base units with black finger channels, terrazzo top, undermounted steel sink; wall at y = -d/2.
    sink 0 left / 1 centre / 2 right as seen by the user in front of it (left = local +x)"""
    n = max(2, round(w / .6)); m = w / n; y0, y1 = -d / 2, d / 2; yf = y1 - .020; zt, th = h - .020, .030; zp = .10; xs = (1 - sink) * (w / 2 - m if n > 2 else m / 2 - .02) if sink_x is None else sink_x
    T, zc = "terrazzo", zt - th; rx, ry, rr = .250, .190, .022; cy = .015
    # worktop
    hole = rrect(2 * rx, 2 * ry, rr, a.seg(5, 2), c=(xs, cy))
    a.extrude(T, rrect(w, d, 0), zc, zt, holes=[hole] if a.L < 2 else (), b=.0025, hole_b=.002)
    a.box(T, (0, y0 + .008, zt), (w, .016, .020), .0015, skip="z")
    # sink bowl
    if a.L == 2: a.quad(STEEL, [(xs - rx, cy - ry, zt + .002), (xs + rx, cy - ry, zt + .002), (xs + rx, cy + ry, zt + .002), (xs - rx, cy + ry, zt + .002)])
    else:
        dep = .185; q = a.seg(5, 2); sec = lambda i, z, r: [(x, y, z) for x, y in rrect(2 * (rx - i), 2 * (ry - i), r, q, c=(xs, cy))]; zb = zc - .0006; G = [sec(-.006, zb, rr), sec(-.003, zb, rr), sec(-.001, zb - .002, rr), sec(.004, zb - dep + .030, rr), sec(.0075, zb - dep + .012, rr), sec(.017, zb - dep + .003, .03), sec(.035, zb - dep, .03)]
        a.loft(STEEL, G, crease=50, cap0=False, cap1=True); a.lathe("chrome", [(.046, -.0002), (.044, .002), (.036, .0026), (.034, .0008), (.012, -.0002), (0, -.0002)], 28, (xs, cy, zb - dep + .0006), crease=50); a.lathe(STEEL, [(.030, .0006), (.027, .0052), (.012, .0072), (0, .0074)], 24, (xs, cy, zb - dep + .0006), crease=50)
    tap_arc(a, xs, cy - ry - .045, zt)
    # carcass, plinth, finger channel
    a.box(LAM, (0, (y0 + yf - .021) / 2, zp), (w - .001, yf - .021 - y0, zc - zp - .001), 0, skip="Z"); a.box(DRK, (0, (y0 + yf - .070) / 2, 0), (w - .03, yf - .070 - y0, zp), 0, skip="zZ")
    ch = .034; a.box(BLK, (0, yf - .012, zc - ch), (w - .002, .018, ch), 0); z1 = zc - ch + .012   # door tops overlap the channel
    dr = 0 if xs > 0 else n - 1      # drawer unit away from the sink
    for i in range(n):
        l = -w / 2 + m * i; r = l + m
        if a.L == 2:
            _front(a, l, r, zp + .004, z1, yf, LAM); [patch(a, BLK, (l + r) / 2, yf, z1 - q - .011, m - .004, .022) for q in ((.145, .442) if i == dr else ())]; continue
        if i == dr:
            z = z1
            for k, q in enumerate((.145, .275, None)):
                zz = zp + .004 if q is None else z - q; _front(a, l, r, zz, z, yf, LAM); z = zz - .022
                if q is not None: a.box(BLK, ((l + r) / 2, yf - .014, zz - .022), (m - .004, .010, .024), 0)
        else: _front(a, l, r, zp + .004, z1, yf, LAM)
    for s in (-1, 1): a.box(LAM, (s * (w / 2 - .0005), (y0 + yf) / 2, zp), (.001, d - .020, zc - zp - .001), 0) if a.L == 0 else None
    if props and a.L < 2: soap_pump(a, xs + .16, cy - ry - .045, zt, BLK)


def kitchen_splash(a, w=2.4, h=.53, z0=.92):
    """splash back from the upstand of the counter (0.92) to the wall units (1.45), wall at y = -0.006; silicone joint of 3 mm above the upstand"""
    j = .003 if a.L == 0 else 0; a.box("terrazzo", (0, 0, z0 + j), (w, .012, h - j), .0012)
    if j: a.box("plastic_grey", (0, -.0012, z0 - .0004), (w, .0092, j + .0010), 0, skip="yxXzZ")


def kitchen_wall_units(a, w=2.4, d=.35, z0=1.45, h=.75, props=True, led="lamp_office"):
    """wall units with an open oak shelf bay and under-cabinet light; wall at y = -d/2"""
    n = max(2, round(w / .6)); m = w / n; y0, y1 = -d / 2, d / 2; z1 = z0 + h; op = n - 2 if n > 2 else n - 1; tk = .018
    if a.L == 2:
        for i in range(n):
            l = -w / 2 + m * i
            if i != op: a.box(LAM, (l + m / 2, 0, z0), (m - .002, d, h), 0, skip="y")
            else: a.box(OAK, (l + m / 2, y0 + .01, z0), (m, .02, h), 0, skip="y"); [a.box(OAK, (l + m / 2, 0, z), (m, d - .02, tk), 0, skip="yxX") for z in (z0, z0 + h / 2, z1 - tk)]
        return
    for i in range(n):
        l = -w / 2 + m * i; r = l + m; c = l + m / 2
        if i == op:   # open oak bay
            for x in (l + tk / 2, r - tk / 2): a.box(OAK, (x, 0, z0), (tk, d - .002, h), .0012, grain="z")
            for z in (z0, z0 + .245, z0 + .49, z1 - tk): a.box(OAK, (c, -.002, z), (m - 2 * tk, d - .006, tk), .0012, sharp="xX", grain="x")
            a.box(OAK, (c, y0 + .005, z0 + tk), (m - 2 * tk, .008, h - 2 * tk), 0, skip="yxXzZ", grain="x")
            if props:
                z = z0 + tk; plates(a, c - .13, .02, z, 6); plates(a, c + .11, .03, z, 5, .085, "ceramic_matte"); z = z0 + .245 + tk
                for k, (x, y) in enumerate(((-.20, .06), (-.10, .055), (0, .06), (-.15, -.045), (-.05, -.05))): cup(a, c + x, y, z, handle=[-60, -35, -80, 200, 160][k] if a.L == 0 else None, mat="ceramic_white" if k % 2 else "ceramic_matte")
                a.cyl("ceramic_matte", (c + .17, .02, z), .052, .130, 28, b=.006); a.cyl(OAK, (c + .17, .02, z + .1302), .050, .014, 28, b=.003, exact=False)
                z = z0 + .49 + tk
                for k, (x, y, q) in enumerate(((-.19, .02, .165), (-.10, .02, .14), (.02, .01, .11))): a.cyl(["ceramic_matte", BLK, "ceramic_white"][k], (c + x, y, z), .040, q, 24, b=.005); a.cyl(OAK if k != 1 else "gold_brushed", (c + x, y, z + q + .0004), .037, .012, 24, b=.002)
        else:
            a.box(LAM, (c, (y0 + y1 - .022) / 2, z0 + .012), (m - .0008, d - .022, h - .012), .0010, skip="Y" if a.L == 0 else ""); a.box(DRK, (c, y1 - .0213, z0 + .014), (m - .006, .002, h - .018), 0, skip="xXzZy"); _front(a, l, r, z0, z1, y1, LAM)
    # light strip in an aluminium profile under the units
    for l, r in ((-w / 2, -w / 2 + m * op), (-w / 2 + m * (op + 1), w / 2)):
        if r - l < .1: continue
        a.box("alu_silver", ((l + r) / 2, y1 - .055, z0 + .0045), (r - l - .03, .018, .0080), .0006); a.box(led, ((l + r) / 2, y1 - .055, z0 + .0030), (r - l - .034, .012, .0030), 0, skip="Z")


def bar_stool(a, h=.78):
    """upholstered round stool on splayed black steel legs with a brass foot ring"""
    zs = h - .050; r0, r1 = .118, .190; leg = lambda t, z: ((r1 + (r0 - r1) * z / (zs - .012)) * cos(t), (r1 + (r0 - r1) * z / (zs - .012)) * sin(t), z)
    A = [rad(45 + 90 * i) for i in range(4)]
    pad = [(0, 0), (.150, 0), (.168, .003), (.179, .011), (.184, .022), (.183, .034), (.174, .044), (.155, .0495), (.11, .0520), (.05, .0500), (0, .0490)]
    if a.L == 2:
        a.lathe("fabric_a", [(0, 0), (.175, .003), (.184, .022), (.16, .05), (0, .05)], 12, (0, 0, zs), exact=True, crease=50)
        for t in A: a.tube(BLK, [leg(t, 0), leg(t, zs)], .010, 4, caps=None, exact=True)
        a.tube("gold_brushed", [(.166 * cos(q), .166 * sin(q), .27) for q in np.linspace(0, 2 * PI, 13)[:-1]], .009, 4, closed=True, exact=True); return
    a.lathe("fabric_a", pad if a.L == 0 else pad[::2], 48, (0, 0, zs), crease=65)
    if a.L == 0: a.tube("fabric_a", [(.1835 * cos(q), .1835 * sin(q), zs + .0165) for q in np.linspace(0, 2 * PI, 49)[:-1]], .0032, 6, closed=True)   # piping
    a.cyl(OAK, (0, 0, zs - .0135), .158, .013, 44, b=.0025)
    for t in A:
        a.tube(BLK, [leg(t, .012), leg(t, zs - .016)], .0095, 14, caps="flat"); x, y, _ = leg(t, 0); a.cyl("plastic_black", (x, y, 0), .0125, .016, 14, b=.002)
        x, y, _ = leg(t, zs - .017); a.box(BLK, (x * .86, y * .86, zs - .0175), (.066, .026, .004), .001, rz=math.degrees(t))
    zr = .27; R = math.hypot(*leg(0, zr)[:2]); a.tube("gold_brushed", [(R * cos(q), R * sin(q), zr) for q in np.linspace(0, 2 * PI, (64 if a.L == 0 else 32) + 1)[:-1]], .0085, 12, closed=True)


def fridge(a, w=.60, d=.65, h=1.80):
    """bottom-freezer refrigerator in brushed steel, back at y = -d/2"""
    y0, y1 = -d / 2, d / 2; dt = .058; B, F = "plastic_grey", STEEL; zf = .635; yb = y1 - dt - .010; e = .0
    if a.L == 2: a.box(B, (0, (y0 + yb) / 2, .02), (w, yb - y0, h - .02), 0); [a.box(F, (0, y1 - dt / 2, z), (w, dt, q), 0) for z, q in ((.06, zf - .066), (zf, h - zf))]; [a.box(BLK, (-w / 2 + .045, y1 + .035, z), (.018, .018, q), 0) for z, q in ((.30, .29), (.72, .55))]; patch(a, "screen_off", 0, y1, 1.439, .110, .038); return
    a.box(B, (0, (y0 + yb) / 2, .028), (w, yb - y0, h - .030), .006); a.box(BLK, (0, yb + .004, .064), (w - .020, .013, h - .076), 0)      # cabinet, magnetic gasket
    for z, q in ((.060, zf - .066), (zf, h - zf)): a.box(F, (0, y1 - dt / 2, z), (w, dt, q), .007, n=3)
    a.box("plastic_black", (0, yb - .012, .010), (w - .03, .030, .046), .002)
    if a.L == 0:
        for i in range(11): a.box(BLK, (0, yb + .0036, .016 + .0034 * i), (w - .08, .0014, .0014), 0)
    for sx in (-1, 1):
        for sy in (y0 + .06, yb - .06): a.cyl("plastic_black", (sx * (w / 2 - .055), sy, 0), .019, .030, 16)
    a.box(B, (w / 2 - .050, y1 - .055, h - .001), (.085, .090, .016), .004); a.box("plastic_black", (w / 2 - .050, y1 - .030, zf - .0062), (.06, .04, .0064), 0)     # top and middle hinge covers
    for z0, z1 in ((.300, .590), (.720, 1.270)):    # bar handles
        x = -w / 2 + .045; a.cyl(BLK, (x, y1 + .040, z0), .0095, z1 - z0, 20, b=.002)
        for z in (z0 + .035, z1 - .035): a.cyl(BLK, (x, y1 - .001, z), .0070, .037, 14, axis="y", caps="none"); a.cyl(BLK, (x, y1 - .0005, z), .0105, .003, 16, b=.0008, axis="y") if a.L == 0 else None
    if a.L == 1: patch(a, "alu_silver", w / 2 - .075, y1, h - .080, .070, .0095); patch(a, "screen_off", 0, y1, 1.439, .110, .038)
    for c, u in (("4", -.018), ("1", .022), ("8", .034)): seg7(a, "led_status_white", c, .014, u, 1.432, y1 + (.0022 if a.L == 0 else .0036), lod=1)
    if a.L == 0: a.box("alu_silver", (w / 2 - .075, y1 + .0008, h - .085), (.070, .0016, .0095), .0004); a.box("screen_off", (.0, y1 + .0008, 1.42), (.110, .0016, .038), 0); flat(a, "led_status_white", [(.008, 1.4385), (.013, 1.4385), (.013, 1.4398), (.008, 1.4398)], y1 + .0022)


def coffee_machine(a, w=.32, d=.42, h=.40, with_cup=True):
    """fully automatic bean-to-cup machine; stands on the counter (z = 0)"""
    y0, y1 = -d / 2, d / 2; K, S = "plastic_black", STEEL
    if a.L == 2:
        a.box(K, (0, y0 + .135, .012), (w, .27, h - .05), 0); a.box(K, (0, y0 + .30, .205), (w * .92, .12, .155), 0); a.box(K, (0, y1 - .085, 0), (w * .92, .17, .040), 0, skip="z"); a.box(S, (0, y1 - .083, .040), (w * .82, .14, .003), 0, skip="z"); a.box(S, (0, y0 + .2725, .050), (w * .82, .004, .150), 0, skip="y")
        a.box("screen_ui_navy", (0, y0 + .362, .245), (.155, .002, .085), 0, skip="y"); a.box(K, (0, y0 + .318, .140), (.074, .062, .066), 0, skip="Z"); a.box("plastic_grey", (0, y0 + .135, h - .038), (.218, .178, .036), 0, skip="z"); cup(a, 0, y0 + .325, .044, .037, .062) if with_cup else None; return
    c = a.seg(6, 2)
    # rear tower with rounded vertical edges, overhanging head
    a.extrude(K, rrect(w, .270, (.022, .022, .014, .014), c, c=(0, y0 + .135)), .012, h - .038, b=.004)
    side = round2([(y0 + .262, .205), (y0 + .345, .205), (y0 + .368, .222), (y0 + .350, .352), (y0 + .335, h - .038), (y0 + .262, h - .038)], [0, .010, .012, .012, .010, 0], 4 if a.L == 0 else 1); a.extrude_x(K, side, -w * .47, w * .47, b=.006)
    # touch screen on the inclined front
    p, q = V3(0, y0 + .3655, .238), V3(0, y0 + .3522, .335); tl = math.degrees(math.atan2(p[1] - q[1], q[2] - p[2]))
    with a.at(0, p[1] + .0008, p[2], rx=tl):
        a.extrude_y("screen_off", rrect(.176, .096, .006, a.seg(4, 1), c=(0, .049)), -.001, .0026, b=.0008); a.extrude_y("screen_ui_navy", rrect(.158, .080, .003, 1, c=(0, .049)), .0024, .0031, b=0)
        for i in range(6):
            u, v = (i % 3 - 1) * .047, .068 - (i // 3) * .036; m_ = ["screen_ui_gold", "screen_ui_white", "screen_ui_mid"][i % 3]; flat(a, m_, [(u - .011, v + .007), (u - .008, v - .008), (u + .008, v - .008), (u + .011, v + .007)], .0040 if a.L == 0 else .0052, lod=1); flat(a, m_, [(u - .010, v - .0125), (u + .010, v - .0125), (u + .010, v - .0110), (u - .010, v - .0110)], .0040)
    # coffee outlet
    a.extrude(K, rrect(.074, .062, .012, c, c=(0, y0 + .318)), .150, .2055, b=.003, top=False)
    for u in (-1, 1): a.cyl("chrome", (u * .017, y0 + .325, .1385), .0062, .013, 14, b=.001)
    if a.L == 0: a.box("chrome", (0, y0 + .3494, .176), (.050, .0014, .004), 0); a.cyl("steel_brushed", (.105, y0 + .315, .128), .0045, .078, 12, b=.001); a.cyl("plastic_black", (.105, y0 + .315, .150), .0085, .032, 14, b=.002)
    a.box(S, (0, y0 + .2715, .050), (w * .82, .003, .150), .0008)
    # drip tray and grid
    a.extrude(K, rrect(w * .92, .165, (.020, .020, .004, .004), c, c=(0, y1 - .0825)), .004, .040, b=.003, top=True); a.extrude("panel_dark", rrect(w * .86, .148, .014, c, c=(0, y1 - .083)), .0402, .0410, b=0, bot=False)
    if a.L == 0: [a.box(S, (0, y1 - .0205 - .0098 * i, .0408), (w * .84, .0042, .0032), .0004) for i in range(14)]; [a.box(S, (x, y1 - .083, .0402), (.004, .140, .0022), 0) for x in (-.09, 0, .09)]
    else: a.box(S, (0, y1 - .083, .0412), (w * .84, .136, .0026), 0)
    # bean hopper with smoked lid
    a.extrude("coffee_bean", rrect(.196, .156, .022, c, c=(0, y0 + .135)), h - .0385, h - .013, b=.003)
    a.sweep("plastic_grey", [(0, 0), (.006, 0), (.006, .0265), (0, .0265)], [(x, y, h - .038) for x, y in rrect(.214, .174, .027, c, c=(0, y0 + .135))], nrm=(0, 0, 1), closed=True, crease=40)
    a.extrude("steel_dark_mirror", rrect(.218, .178, .028, c, c=(0, y0 + .135)), h - .0112, h - .002, b=.003); a.cyl(K, (0, y0 + .135, h - .0022), .016, .012, 20, b=.003)
    for x in (-1, 1):
        for y in (y0 + .03, y1 - .03): a.cyl("rubber_black", (x * .12, y, 0), .013, .013, 14)
    if with_cup: cup(a, 0, y0 + .325, .0440, .037, .062, fill="coffee", handle=-35)


def water_bar(a, w=.30, d=.36, h=.45):
    """counter-top chilled / hot water dispenser; stands on the counter (z = 0)"""
    y0, y1 = -d / 2, d / 2; M, K = "plastic_white", "plastic_black"
    P = [(y0, .010), (y1 - .004, .010), (y1, .016), (y1, .036), (y1 - .012, .044), (y0 + .165, .044), (y0 + .150, .060), (y0 + .150, h - .150), (y0 + .172, h - .120), (y1 - .030, h - .112), (y1 - .006, h - .090), (y1 - .038, h - .004), (y1 - .058, h), (y0 + .012, h), (y0, h - .012)]
    r = [.0065, .0065, .0065, .0065, .008, .0065, .016, .022, .030, .016, .018, .014, .02, .010, .010]
    a.extrude_x(M, round2(P, r, 4 if a.L == 0 else 1 if a.L == 1 else 0), -w / 2, w / 2, b=(.0055, .0030, 0)[a.L], n=2 if a.L == 0 else None, crease=40)
    p, q = V3(0, y1 - .0085, h - .080), V3(0, y1 - .0352, h - .012); tl = math.degrees(math.atan2(p[1] - q[1], q[2] - p[2]))
    if a.L == 2:
        a.box(K, (0, y0 + .154, .07), (w * .62, .004, .20), 0, skip="y"); a.box(STEEL, (0, y1 - .096, .044), (.180, .130, .003), 0, skip="z")
        with a.at(0, p[1] + .0020, p[2], rx=tl): a.quad("screen_off", [(.118, 0, .003), (-.118, 0, .003), (-.118, 0, .065), (.118, 0, .065)]); [flat(a, m_, circle(.0088, 4, c=(u, .034)), .002, lod=2) for u, m_ in ((-.068, "led_status_red"), (0, "led_status_white"), (.068, "led_status_blue"))]
        return
    with a.at(0, p[1] + .0004, p[2], rx=tl):      # glass touch panel with three round keys
        a.extrude_y("screen_off", rrect(.236, .062, .010, a.seg(5, 2), c=(0, .034)), -.0006, .0014, b=.0006)
        if a.L == 1: [flat(a, m_, np.array(circle(.0095, 10)) + (u, .034), .0034, lod=1) for u, m_ in ((-.068, "led_status_red"), (0, "led_status_white"), (.068, "led_status_blue"))]
        if a.L == 0:
            for u, m_ in ((-.068, "led_status_red"), (0, "led_status_white"), (.068, "led_status_blue")):
                t = np.linspace(0, 2 * PI, 29)[:-1]; flat(a, m_, [(u + .0165 * cos(i), .034 + .0165 * sin(i)) for i in t], .0022, [[(u + .0150 * cos(i), .034 + .0150 * sin(i)) for i in t][::-1]]); flat(a, m_, [(u + .0048 * cos(i), .031 + .0048 * sin(i)) for i in np.linspace(-1.25 * PI, .25 * PI, 11)] + [(u, .0425)], .0022)
    a.extrude_y(K, rrect(.186, .215, .012, a.seg(4, 2), c=(0, .160)), y0 + .148, y0 + .1525, b=.001)       # splash plate
    a.cyl(K, (0, y0 + .232, h - .1305), .0265, .020, 26, b=.003); a.cyl("chrome", (0, y0 + .232, h - .1450), .0105, .016, 18, b=.0015)
    a.extrude(K, rrect(.206, .150, .018, a.seg(5, 2), c=(0, y1 - .096)), .0438, .0452, b=0, bot=False)
    if a.L == 0: [a.extrude(STEEL, rrect(.176 - .010 * abs(i - 6) * (abs(i - 6) > 4), .0046, .0022, 2, c=(0, y1 - .096 + (i - 6) * .0102)), .0450, .0478, b=.0003, bot=False) for i in range(13)]; a.box("led_status_blue", (0, y1 - .0332, h - .1128), (.050, .003, .0016), 0)
    else: a.extrude(STEEL, rrect(.176, .128, .012, 2, c=(0, y1 - .096)), .0450, .0474, b=0, bot=False)
    for x in (-1, 1):
        for y in (y0 + .03, y1 - .03): a.cyl("rubber_black", (x * .115, y, 0), .012, .0115, 14)


def microwave(a, w=.48, d=.36, h=.28):
    """solo microwave oven on the counter (z = 0), back at y = -d/2 + 0.02"""
    y0, y1 = -d / 2, d / 2; K, S = "screen_off", STEEL
    a.box("plastic_black", (0, (y0 + y1 - .030) / 2, .012), (w, d - .030, h - .012), .004 if a.L < 2 else 0)
    xd = -w / 2 + .115
    if a.L == 2:
        c = (xd + w / 2) / 2; a.box(S, (c, y1 - .0145, .014), (w / 2 - xd - .002, .029, h - .016), 0, skip="y"); a.box(K, ((-w / 2 + xd) / 2, y1 - .0145, .014), (.113, .029, h - .016), 0, skip="y"); a.box(S, (xd + .022, y1 + .026, .040), (.012, .012, h - .068), 0)
        z = .014 + (h - .016) / 2; a.quad(K, [(c + .158, y1 + .002, z - .088), (c - .134, y1 + .002, z - .088), (c - .134, y1 + .002, z + .088), (c + .158, y1 + .002, z + .088)]); x = (-w / 2 + xd) / 2
        with a.at(x, y1, .066): flat(a, S, circle(.0225, 6), .004, lod=2)
        with a.at(x, y1 + .002, h - .055): [seg7(a, "led_status_white", c, .016, u, -.008, 0, lod=2) for c, u in (("1", -.024), ("2", -.011), ("3", .011), ("0", .024))]
        for i in range(3): patch(a, "plastic_grey", x, y1, .118 + .022 * i, .062, .012)
        return
    a.box(S, ((xd + w / 2) / 2, y1 - .0145, .014), (w / 2 - xd - .002, .029, h - .016), .003); a.box(K, ((-w / 2 + xd) / 2, y1 - .0145, .014), (.113, .029, h - .016), .003)     # door hinge at +x, controls at -x
    a.extrude_y(K, rrect(.292, .176, .010, a.seg(4, 1), c=((xd + w / 2) / 2 + .012, .014 + (h - .016) / 2)), y1 - .0008, y1 + .0014, b=.0006); a.cyl(S, (xd + .022, y1 + .026, .040), .0068, h - .068, 16, b=.0015)
    for z in (.062, h - .050): a.cyl(S, (xd + .022, y1 - .001, z), .0050, .026, 12, axis="y", caps="none")
    x = (-w / 2 + xd) / 2; a.lathe(S, [(.0225, 0), (.0225, .014), (.0210, .0155), (0, .0155)] if a.L == 0 else [(.0225, 0), (.0220, .0155), (0, .0155)], 32, (x, y1 + .0002, .066), "y", crease=40)
    with a.at(x, y1 + (.0008 if a.L == 0 else .0024), h - .055): [seg7(a, "led_status_white", c, .016, u, -.008, .0004, lod=1) for c, u in (("1", -.024), ("2", -.011), ("3", .011), ("0", .024))]; [flat(a, "led_status_white", [(-.0008, v), (.0008, v), (.0008, v + .0016), (-.0008, v + .0016)], .0004) for v in (-.004, .002)]
    for i in range(3): a.box("plastic_grey", (x, y1 + (.0006 if a.L == 0 else .0012), .112 + .022 * i), (.062, .0012 if a.L == 0 else .0024, .012), .0003 if a.L == 0 else 0, skip="" if a.L == 0 else "yxXzZ")
    if a.L: return
    for q in (-1, 1): [a.cyl("rubber_black", (q * .19, y, 0), .012, .013, 12) for y in (y0 + .05, y1 - .06)]


def dish_rack(a, w=.42, d=.30):
    """wire dish rack with a few plates and cups, stands on the counter (z = 0)"""
    M = BLK
    if a.L == 2:
        for z in (.026, .111): [a.box(M, (0, s * d / 2, z), (w, .0075, .0075), 0, skip="xX") for s in (-1, 1)]; [a.box(M, (s * w / 2, 0, z), (.0075, d, .0075), 0, skip="yY") for s in (-1, 1)]
        for sx in (-1, 1): [a.box(M, (sx * (w / 2 - .004), sy * (d / 2 - .004), 0), (.010, .010, .111), 0, skip="zZ") for sy in (-1, 1)]
        for i in range(4): a.box(M, (lerp(-.15, .15, i / 3), 0, .027), (.005, d, .005), 0, skip="yYz")
        for i in range(4):
            with a.at(-.135 + .045 * i, -.01, .125, ry=82): a.cyl("ceramic_white", (0, 0, 0), .068, .015, 8, r2=.098, exact=True)
        return
    r = .0032; q = 3 if a.L == 0 else 1
    for z in (.030, .115): a.tube(M, [(x, y, z) for x, y in rrect(w, d, .03, a.seg(4, 2))], r * 1.2, 8, closed=True)
    for i in range(15 if a.L == 0 else 8): x = lerp(-w / 2 + .035, w / 2 - .035, i / (14 if a.L == 0 else 7)); a.tube(M, fillet([(x, -d / 2, .115), (x, -d / 2, .030), (x, d / 2, .030), (x, d / 2, .115)], .012, q), r * .75, 6)
    for sx in (-1, 1):
        for sy in (-1, 1): a.cyl("rubber_black", (sx * (w / 2 - .02), sy * (d / 2 - .02), 0), .008, .030, 10)
    for i in range(4):
        with a.at(-.135 + .045 * i, -.01, .125, ry=82): a.lathe("ceramic_white" if i % 2 else "ceramic_matte", [(.058, 0), (.066, .0015), (.098, .0145), (.097, .0165), (.064, .0055), (0, .0050)], 28, crease=40)
    for k, (x, y) in enumerate(((.115, -.07), (.120, .045))):
        with a.at(x, y, .112, rx=180): cup(a, 0, 0, 0, handle=[20, -50][k] if a.L == 0 else None)


CT = "stands on the counter: z=0 is the counter top (kitchen_counter z=0.90); front +y"
K0 = "wall plane at y=-0.325, fronts face +y; counter top z=0.90, upstand to 0.92; sink centre at x="
ASSETS = [
    dict(id="reception_desk", fn=reception_desk, size=[3.4, .9, 1.1], stretch="w", slice=[.55, None], note="visitors at +y, staff at -y; high counter 1.10 at -x, accessible part (0.95 wide, z=0.78, knee space 0.43 deep) at +x; staff worktop z=0.74, pigeonholes and two drawer units; warm light lines use led_office_warm (office channel); put 1-2 task chairs at y=-0.75"),
    dict(id="reception_desk_s", fn=reception_desk, kw=dict(w=1.9, low=0), size=[1.9, .9, 1.1], stretch="w", slice=[.30, None], variant_of="reception_desk", note="compact version without the accessible part, for small offices"),
    dict(id="kitchen_counter", fn=kitchen_counter, size=[2.4, .65, .92], stretch="w", slice=[.36, None], mount="wall", variants=["kitchen_counter", "kitchen_counter_c", "kitchen_counter_r"], sink_x=.60, note=K0 + "+0.60 (v=0: left as seen by the user = local +x)"),
    dict(id="kitchen_counter_c", fn=kitchen_counter, kw=dict(sink=1), size=[2.4, .65, .92], stretch="w", mount="wall", variant_of="kitchen_counter", sink_x=0, note=K0 + "0 (v=1)"),
    dict(id="kitchen_counter_r", fn=kitchen_counter, kw=dict(sink=2), size=[2.4, .65, .92], stretch="w", slice=[.36, None], mount="wall", variant_of="kitchen_counter", sink_x=-.60, note=K0 + "-0.60 (v=2: right as seen by the user = local -x)"),
    dict(id="kitchen_counter_s", fn=kitchen_counter, kw=dict(w=1.2, sink=0), size=[1.2, .65, .92], stretch="w", mount="wall", variant_of="kitchen_counter", sink_x=.28, note=K0 + "+0.28; 1.2 m version for small offices"),
    dict(id="kitchen_splash", fn=kitchen_splash, stretch="w", mount="wall", note="optional terrazzo splash back between counter and wall units, z 0.92-1.45 (3 mm silicone joint on the upstand), wall plane y=-0.006"),
    dict(id="kitchen_wall_units", fn=kitchen_wall_units, size=[2.4, .35, .75], stretch="w", mount="wall", z0=1.45, note="origin on the floor below, wall plane at y=-0.175; units z 1.45-2.20, open oak bay with crockery, light strip lamp_office"),
    dict(id="kitchen_wall_units_s", fn=kitchen_wall_units, kw=dict(w=1.2), size=[1.2, .35, .75], stretch="w", mount="wall", z0=1.45, variant_of="kitchen_wall_units", note="1.2 m version"),
    dict(id="bar_stool", fn=bar_stool, size=[.4, .4, .78], note="round upholstered stool, seat height 0.78, rotation free"),
    dict(id="fridge", fn=fridge, size=[.6, .65, 1.8], note="back at y=-0.325, doors face +y, handles at -x side (hinge +x)"),
    dict(id="coffee_machine", fn=coffee_machine, size=[.32, .42, .40], mount="counter", note=CT + "; bean-to-cup machine with a filled cup"),
    dict(id="water_bar", fn=water_bar, size=[.30, .36, .45], mount="counter", note=CT),
    dict(id="microwave", fn=microwave, size=[.48, .36, .28], mount="counter", note=CT),
    dict(id="dish_rack", fn=dish_rack, mount="counter", note=CT),
]
