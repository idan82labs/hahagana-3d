"""Clinic pieces: examination couch with paper roll, doctor's stool, drawer trolley, glass-door cabinet, examination lamp, beam bench,
hand-wash basin, column scale. The dental unit lives in furniture_outdoor_dental.py."""
from furniture_outdoor_kit import *

UPH, WHITE, PW, PG, PB, SS, CH = "vinyl_medical", "metal_white", "plastic_white", "plastic_grey", "plastic_black", "steel_brushed", "chrome"


def box(size, mat, c, **k): return rbox(size, mat, c, seg=0, **k)
YEL = (.74, .36, .012)      # sharps box yellow on plastic_white


def turn(P, q, mat, a, b, c, **k): return lathe(P, mat, seg=S(q, a, b, c), **k)


# ------------------------------------------------------------------------------------------------ examination couch
def exam_bed(q):
    """two-section couch, back raised 17 degrees; the paper runs from the roll under the head end over the whole pad"""
    g = Geo(41); W, h, zb, yh, L1, L2, A = .640, .066, .548, -.300, 1.245, .628, 17; X = .272; back = lambda p: p.rx(-A).move(0, yh, zb); ca, sa = math.cos(math.radians(A)), math.sin(math.radians(A)); w2 = lambda y, z: (yh + y * ca + z * sa, zb - y * sa + z * ca)
    if q == 2:
        g.add(box((W, L1, h + .012), UPH, (0, yh + L1 / 2, zb)), back(box((W, L2, h + .012), UPH, (0, -L2 / 2, 0))), box((.50, 1.08, .006), "paper", (0, yh + .54, zb + h + .012)), back(box((.50, L2 - .01, .006), "paper", (0, -L2 / 2, h + .012))))
        g.add([box((.034, .034, .52), WHITE, (sx * X, y, 0)) for sx in (1, -1) for y in (-.735, .735)]); g.add(box((2 * X, 1.72, .04), WHITE, (0, 0, zb - .042)), box((2 * X, 1.45, .02), WHITE, (0, 0, .150))); return g
    for m in (1, -1):
        g.add(flatbar([(m * X, -.862, zb - .0215), (m * X, .862, zb - .0215)], .030, .040, WHITE, q))
        g.add(flatbar([(m * X, -.720, .160), (m * X, .720, .160)], .022, .030, WHITE, q))
        g.add(flatbar([(m * (X + .034), -.560, zb - .0215), (m * (X + .034), .560, zb - .0215)], .010, .025, SS, q, r=.002))          # accessory rail
        g.add([tube([(m * (X + .013), y, zb - .0215), (m * (X + .031), y, zb - .0215)], .0065, SS, seg=S(q, 8, 5, 3), caps=None) for y in (-.44, 0, .44)])
        for y in (-.735, .735):
            g.add(flatbar([(m * X, y, .030), (m * X, y, zb - .040)], .034, .034, WHITE, q, up=(0, 1, 0)))
            g.add(turn([(0, 0), (.0200, 0), (.0225, .003), (.0225, .011), (.0150, .016), (.0080, .018), (.0080, .032), (0, .032)] if q == 0 else [(0, 0), (.022, 0), (.022, .012), (.008, .016), (.008, .032)], q, PB, 14, 7, 4).move(m * X, y, 0))
            if q == 0: g.add(screw((m * (X + .0171), y, .160), (m, 0, 0), .0055, SS, q))
    for y, z, w, hh in ((-.8455, zb - .0215, .030, .038), (.8455, zb - .0215, .030, .038), (-.330, zb - .0215, .030, .036), (-.735, .160, .022, .030), (.735, .160, .022, .030)): g.add(flatbar([(-X + .012, y, z), (X - .012, y, z)], w, hh, WHITE, q, caps=False))
    # shelf: folded sheet
    sw, sl = X - .012, .722; lip = np.array([(-sw, .188), (-sw, .1755), (sw, .1755), (sw, .188), (sw - .0012, .188), (sw - .0012, .1767), (-sw + .0012, .1767), (-sw + .0012, .188)]); g.add(prism(lip, -sl, sl, WHITE, r=0, seg=0).xf(np.array([[1, 0, 0], [0, 0, -1], [0, 1, 0]], float)))
    # upholstery
    g.add(rbox((W - .050, L1 - .040, .012), PB, (0, yh + L1 / 2 + .006, zb), r=.002, seg=S(q, 1, 0, 0))); g.add(cushion(W, L1 - .004, h, UPH, crown=.005, rad=(.014, .080), edge=.017, q=q, seed=3, noise=.0011, piping=UPH, pr=.0024, c=(0, yh + L1 / 2 + .002, zb + .012)))
    g.add(back(rbox((W - .050, L2 - .040, .012), PB, (0, -L2 / 2, 0), r=.002, seg=S(q, 1, 0, 0)))); g.add([back(p) for p in cushion(W, L2 - .004, h, UPH, crown=.005, rad=(.080, .014), edge=.017, q=q, seed=4, noise=.0011, piping=UPH, pr=.0024, c=(0, -L2 / 2 - .002, .012))])
    for m in (1, -1):
        g.add(back(flatbar([(m * .205, -.010, -.0105), (m * .205, -L2 + .035, -.0105)], .024, .018, WHITE, q))); p0, p1 = w2(-.400, -.020), (-.500, zb - .030); g.add(tube([(m * .205, *p0), (m * .205, *p1)], .0060, SS, seg=S(q, 8, 5, 3), caps="flat"))
        if q == 0: g.add(tube([(m * .188, *w2(-.400, -.020)), (m * .222, *w2(-.400, -.020))], .0085, PB, seg=10, caps="flat")); g.add(tube([(m * .185, -.012 + yh, zb - .012), (m * .235, -.012 + yh, zb - .012)], .0100, SS, seg=10, caps="flat"))
    g.add(tube([(-.235, -.500, zb - .030), (.235, -.500, zb - .030)], .0065, SS, seg=S(q, 8, 5, 3), caps="flat"))
    # paper roll on its rod
    yr, zr, rr = -.9040, .6420, .0470; g.add(tube([(-.250, yr, zr), (.250, yr, zr)], rr, "paper", seg=S(q, 28, 12, 5), caps="flat", tint=.97)); g.add(tube([(-.306, yr, zr), (.306, yr, zr)], .0055, SS, seg=S(q, 8, 5, 3), caps="flat"))
    if q == 0: g.add([tube([(m * .2492, yr, zr), (m * .2515, yr, zr)], .0195, "paper", seg=16, caps="flat", tint=(.62, .47, .32)) for m in (1, -1)])
    for m in (1, -1):
        a = w2(-L2 + .060, -.004); g.add(flatbar([(m * .2880, a[0], a[1]), (m * .2880, a[0] - .012, a[1] - .045), (m * .2880, yr, zr - .010)], .003, .022, SS, q, up=(0, 1, .3), r=.001)); g.add(turn([(0, 0), (.0105, 0), (.0125, .003), (.0125, .012), (.0100, .015), (0, .0155)], q, PB, 12, 6, 4).aim((m, 0, 0), (m * .2905, yr, zr)))
        if q == 0: g.add(tube([(m * .235, a[0], a[1]), (m * .290, a[0], a[1])], .0050, SS, seg=6, caps="flat"))
    # paper: roll -> over the head edge -> down the back -> along the seat
    t0 = .0020; top = lambda y: .012 + h + .005 * (1 - (abs(y + L2 / 2) / (L2 / 2)) ** 2.2) + t0; path = [(yr - rr - .0002, zr + .004), (yr - rr + .004, zr + .062)] + [w2(-L2 - .012, .030), w2(-L2 - .008, .062), w2(-L2 + .010, top(-L2 + .010) + .001)] + [w2(y, top(y) + .0015) for y in np.linspace(-L2 + .045, -.035, S(q, 9, 3, 2))]
    zs = zb + .012 + h + .005 + t0; path += [(yh + .0065, zs + .0015)] + [(y, zs + .0005) for y in np.linspace(yh + .050, .690, S(q, 13, 3, 2))] + [(.765, zs + .001), (.800, zs + .006)]; g.add(strip(path, .500, "paper", q, amp=.0011, seed=8, nx=S(q, 9, 2, 1)))
    if q < 2:   # elastic band that keeps the paper down, spare rolls on the shelf
        band = np.array([(-W / 2 - .0035, zb + .004), (-W / 2 - .0035, zb + .062), (-W / 2 + .014, zs + .0024), (-.255, zs + .0042), (0, zs + .0048), (.255, zs + .0042), (W / 2 - .014, zs + .0024), (W / 2 + .0035, zb + .062), (W / 2 + .0035, zb + .004)])[slice(None) if q == 0 else [0, 1, 2, 4, 6, 7, 8]]; g.add(tube(np.c_[band[:, 0], np.full(len(band), .600), band[:, 1]], None, PW, sec=rrect(.0016, .026, 0), up=(0, 1, 0), caps="flat", tint=.86).ghost())
        for x, y, r in ((-.100, .480, 4), (-.095, .582, -3), (.118, .515, 80)): g.add(tube([(-.120, 0, .0470), (.120, 0, .0470)], .0468, "paper", seg=S(q, 20, 9, 3), caps="flat", tint=(.95, .96, .98)).rz(r).move(x, y, .1768)); g.add([] if q else [tube([(m * .1192, 0, .0470), (m * .1212, 0, .0470)], .0190, "paper", seg=12, caps="flat", tint=(.60, .45, .30)).rz(r).move(x, y, .1768) for m in (1, -1)])
    return g


# ------------------------------------------------------------------------------------------------ doctor's stool
def exam_stool(q):
    g = Geo(42); zs = .474; R = .1835; g.add(star(q, .228, CH, zh=.100, ze=.070, w=.034, h=.026, hub=.031, a0=90))
    if q == 2: g.add(lathe([(0, zs), (R - .01, zs), (R, zs + .04), (.16, zs + .078), (0, zs + .082)], UPH, seg=10, ang=60), box((.034, .034, .37), CH, (0, 0, .11))); return g
    g.add(turn([(.0255, .118), (.0255, .285), (.0235, .288), (.0140, .289)], q, CH, 20, 9, 4)); g.add(turn([(.0140, .286), (.0140, zs - .040)], q, CH, 14, 7, 4)); g.add(turn([(.0258, .262), (.0290, .264), (.0290, .284), (.0250, .290), (.0145, .291)], q, PB, 20, 9, 4))
    g.add(turn([(0, zs - .052), (.0190, zs - .052), (.0220, zs - .049), (.0290, zs - .018), (.0290, zs - .014)], q, PB, 16, 7, 4)); g.add(rbox((.150, .150, .014), PB, (0, 0, zs - .015), r=.003, seg=1))
    g.add(tube(fillet([(.020, 0, zs - .030), (.120, .004, zs - .030), (.196, .008, zs - .044)], .03, S(q, 4, 1, 1)), .0042, SS, seg=S(q, 8, 5, 3), caps="flat"))
    if q == 0: g.add(loft(np.stack([np.c_[np.full(16, x), (R_ := rrect(w, h, min(w, h) * .45, 3))[:, 0] + .008, R_[:, 1] + z] for x, z, w, h in ((.186, zs - .042, .010, .007), (.192, zs - .0435, .020, .0085), (.206, zs - .0465, .025, .0085), (.216, zs - .0485, .022, .007), (.219, zs - .049, .012, .004))]), PB, caps=True, ang=60).solid())
    g.add(turn([(0, zs), (.156, zs), (.162, zs + .003), (.162, zs + .013), (0, zs + .013)], q, PB, 40, 18, 8)); a = zs + .012
    prof = [(0, a), (.168, a), (.1765, a + .004), (.1815, a + .014), (R, a + .030), (.1825, a + .046), (.1770, a + .057), (.1660, a + .0645), (.145, a + .069), (.105, a + .072), (.055, a + .0735), (0, a + .074)] if q == 0 else [(0, a), (.170, a), (R, a + .022), (.180, a + .052), (.160, a + .067), (.09, a + .073), (0, a + .074)]
    g.add(turn(prof, q, UPH, 40, 18, 8, ang=80))
    if q == 0: th = np.linspace(0, 2 * PI, 40, endpoint=False); g.add([tube(np.stack([r * np.cos(th), r * np.sin(th), np.full(40, z)], 1), .0019, UPH, seg=4, closed=True, tint=.9) for r, z in ((.1805, a + .0085), (.1758, a + .0605))])
    return g


# ------------------------------------------------------------------------------------------------ trolley
def bean(a, b, k, n):
    """kidney outline"""
    t = np.linspace(0, 2 * PI, n, endpoint=False); x = a * np.cos(t); return np.stack([x, b * np.sin(t) + k * (1 - (x / a) ** 2)], 1)


def tray(poly, z, h, t, mat, q, flare=.006, rim=.004):
    """pressed steel dish: thin wall, flared side, rolled rim"""
    from furniture_outdoor_kit import _offset; P = np.asarray(poly, float); lev = [(flare + .004, 0), (flare, .004), (0, h - .0015), (-rim, h - .0015), (-rim, h), (t, h), (flare + t, .004 + t), (flare + .004 + t, t)] if q == 0 else [(flare, 0), (0, h), (t, h), (flare + t, t)]
    rr = [np.c_[_offset(P, e) if e else P, np.full(len(P), z + dz)] for e, dz in lev]; return loft(rr, mat, caps=True, ang=50).solid()


def med_trolley(q):
    """five accent drawers to the front, worktop with rim, push bar on one side, bin and sharps box on the other"""
    g = Geo(43); D, Wb, z0, z1 = .400, .440, .150, .795; fr = "paint_accent"; yf = D / 2
    H = np.array([.095, .095, .115, .135, .175]); H = H / H.sum() * (z1 - z0 - .030)
    if q == 2:
        g.add(box((Wb, D - .012, z1 - z0), WHITE, (0, -.006, z0)), box((Wb - .024, .016, z1 - z0 - .03), fr, (0, yf - .006, z0 + .015)), box((.50, .44, .035), PW, (0, 0, z1)), box((.49, .43, .03), PG, (0, 0, .115)), box((.055, .34, .02), SS, (.266, 0, .845)), box((.24, .12, .084), "paper", (-.105, -.125, .826), tint=(.60, .77, .92)), box((.12, .05, .125), PW, (.135, -.135, .83)), box((.075, .19, .31), PG, (-.262, -.07, .34)).cut((1, 0, 0), (0, 0, -1)), box((.075, .104, .140), PW, (-.259, .095, .56), tint=YEL).cut((1, 0, 0), (0, 0, -1)).split((0, 0, 1), "hose_red")); z = z0 + .013
        for hh in H[::-1]: z += hh; g.add(quad((-.150, yf + .0045, z - .0345), (.150, yf + .0045, z - .0345), (.150, yf + .0045, z - .0225), (-.150, yf + .0045, z - .0225), "alu_silver", (0, 1, 0)))
        g.add([box((.03, .06, .115), "rubber_black", (sx * .205, sy * .175, 0)) for sx in (1, -1) for sy in (1, -1)]); return g
    for sx in (1, -1):
        for sy in (1, -1): g.add([p.move(sx * .205, sy * .175, 0) for p in caster(q, .040, .017, .012, .024, .118, yaw=float(g.rng.uniform(-40, 220)))]); g.add(turn([(0, .100), (.018, .100), (.020, .103), (.020, .117), (0, .117)], q, PB, 12, 6, 4).move(sx * .205, sy * .175, 0))
    g.add(prism(rrect(.500, .440, .045, S(q, 6, 2, 1)), .114, .146, PG, r=.007, seg=S(q, 2, 1, 0))); g.add(prism(rrect(.470, .410, .035, S(q, 4, 1, 1)), .145, .151, PB, r=0, seg=0))
    g.add(rbox((Wb, D - .018, z1 - z0), WHITE, (0, -.009, z0), r=.004, seg=S(q, 2, 1, 0))); g.add(box((Wb - .016, .006, z1 - z0 - .016), PB, (0, yf - .0165, z0 + .008)))
    z = z0 + .013
    for i, hh in enumerate(H[::-1]):
        w = Wb - .022; g.add(rbox((w, .018, hh - .0045), fr, (0, yf - .006, z), r=.0025, seg=S(q, 2, 1, 0), tint=.97)); ht = z + hh - .0045
        g.add(prism(np.array([(yf + .002, ht - .030), (yf + .017, ht - .026), (yf + .019, ht - .020), (yf + .016, ht - .019), (yf + .014, ht - .0225), (yf + .002, ht - .0255)]) if q == 0 else np.array([(yf + .002, ht - .030), (yf + .018, ht - .024), (yf + .002, ht - .022)]), -.150, .150, "alu_silver", r=0, seg=0, ang=30).xf(YZ))   # folded grip
        if q == 0: g.add(rbox((.060, .0026, .020), PG, (.150, yf + .0040, ht - .0590), r=.0008, seg=1))
        yl = yf + S(q, .0058, .0045, 0); g.add(quad((.123, yl, ht - .0570), (.177, yl, ht - .0570), (.177, yl, ht - .0412), (.123, yl, ht - .0412), "paper", (0, 1, 0)))
        z += hh
    if q == 0: g.add(turn([(.0085, 0), (.0085, .003), (.006, .0042), (0, .0042)], q, CH, 12, 6, 4).aim((0, 1, 0), (-.180, yf + .0028, z - .030)))   # lock
    # worktop with raised rim on three sides
    P = rrect(.500, .440, .030, S(q, 5, 2, 1)); g.add(prism(P, z1, z1 + .026, PW, r=.006, seg=S(q, 2, 1, 0)))
    rim = np.array([p for p in rrect(.482, .422, .024, S(q, 5, 2, 1))]); i0 = int(np.argmax(rim[:, 1] - .001 * rim[:, 0])); zt = z1 + .026
    path = fillet([(.241, .196, zt + .012), (.241, -.211, zt + .012), (-.241, -.211, zt + .012), (-.241, .196, zt + .012)], (0, .024, .024, 0), S(q, 5, 2, 1)); g.add(tube(path, None, PW, sec=rrect(.007, .028, .003 if q == 0 else 0, 1), up=(0, 0, 1), caps="flat"))
    # push bar
    hz = .872; g.add(tube(fillet([(.236, .158, hz - .075), (.262, .158, hz - .055), (.286, .158, hz), (.286, -.158, hz), (.262, -.158, hz - .055), (.236, -.158, hz - .075)], .026, S(q, 4, 2, 1)), .0105, SS, seg=S(q, 12, 6, 3), caps="flat")); g.add([rbox((.010, .034, .050), PG, (.224, m * .158, hz - .102), r=.003, seg=1) for m in (1, -1)])
    # accessory rail, bin, sharps box
    xs = -Wb / 2; g.add(flatbar([(xs - .020, -.180, .640), (xs - .020, .170, .640)], .008, .024, SS, q, r=.002)); g.add([tube([(xs + .002, y, .640), (xs - .018, y, .640)], .006, SS, seg=S(q, 8, 5, 3), caps=None) for y in (-.14, .13)])
    B = [np.c_[rrect(w, d, .016, S(q, 3, 1, 1), (cx, -.070)), np.full(4 * (S(q, 3, 1, 1) + 1), zz)] for w, d, cx, zz in (((.062, .150, xs - .060, .340), (.070, .160, xs - .061, .346), (.0835, .1815, xs - .066, .646), (.091, .189, xs - .066, .646), (.091, .189, xs - .066, .655), (.080, .178, xs - .066, .655)) if q == 0 else ((.066, .156, xs - .060, .340), (.088, .186, xs - .066, .655)))]
    g.add(loft(B, PG, caps=True, ang=45).solid()); g.add(quad((xs - .104, -.156, .6556), (xs - .028, -.156, .6556), (xs - .028, .016, .6556), (xs - .104, .016, .6556), PB, (0, 0, 1)))
    y = .095; g.add(rbox((.072, .100, .125), PW, (xs - .062, y, .560), r=.007, seg=S(q, 2, 1, 0), tint=YEL)); g.add(rbox((.078, .106, .016), "hose_red", (xs - .062, y, .684), r=.004, seg=S(q, 2, 1, 0))); 
    if q == 0: g.add(turn([(0, 0), (.022, 0), (.022, .008), (.017, .010), (0, .010)], q, "hose_red", 14, 6, 4, tint=.85).move(xs - .062, y - .018, .699)); g.add(quad((xs - .0985, y - .034, .585), (xs - .0985, y + .034, .585), (xs - .0985, y + .034, .650), (xs - .0985, y - .034, .650), "paper", (-1, 0, 0)))
    if q == 0: top_props(g, zt)
    else: g.add(box((.240, .120, .084), "paper", (-.105, -.125, zt), tint=(.60, .77, .92))); g.add(tray(bean(.105, .048, .022, 10), zt, .036, .001, SS, 1).move(.100, .060, 0)); g.add([lathe([(r, zt), (r, zt + h * .76), (r * .5, zt + h * .88), (r * .5, zt + h * 1.02), (0, zt + h * 1.02)], m, seg=7).move(x, y, 0) for x, y, r, h, m in ((.105, -.135, .029, .135, PW), (.172, -.140, .024, .110, "bronze_dark"))])
    return g


def top_props(g, zt):
    """glove box, kidney dish with instruments, bottles, gauze"""
    g.add(rbox((.240, .120, .084), "paper", (-.105, -.125, zt), r=.0015, seg=1, tint=(.60, .77, .92))); g.add(quad((-.225, -.0644, zt + .010), (.015, -.0644, zt + .010), (.015, -.0644, zt + .030), (-.225, -.0644, zt + .030), "paper", (0, 1, 0)))
    c = np.array([-.105, -.125, zt + .0848]); g.add(Part(np.c_[np.stack([.062 * np.cos(t := np.linspace(0, 2 * PI, 14, endpoint=False)), .026 * np.sin(t)], 1), np.zeros(14)] + c, [[0, i, i + 1, -1] for i in range(1, 13)], np.zeros((12, 4, 2)), PB, ao=False))
    th = np.linspace(0, 2 * PI, 12, endpoint=False); G = np.stack([np.stack([r * 1.5 * np.cos(th) * (1 + .22 * np.sin(3 * th + k)), r * .7 * np.sin(th) * (1 + .18 * np.cos(4 * th + 2 * k)), np.full(12, z)], 1) for k, (r, z) in enumerate(((.026, .0), (.024, .010), (.019, .020), (.010, .027), (.003, .026)))]); g.add(loft(G, "paper", caps=True, ang=80, tint=(.50, .66, .90)).solid().move(-.108, -.123, zt + .083))   # glove tip
    g.add(tray(bean(.110, .050, .024, 28), zt, .038, .0010, SS, 0).move(.105, .055, 0))
    for (x0, y0, x1, y1, r) in ((.045, .036, .165, .081, .0016), (.050, .058, .168, .090, .0016), (.060, .092, .150, .050, .0021)): g.add(tube([(x0, y0, zt + .006), ((x0 + x1) / 2, (y0 + y1) / 2 + .002, zt + .0085), (x1, y1, zt + .013)], [r, r * 1.3, r * .5], CH, seg=6, caps="flat").move(0, 0, r * .4))
    for x, y, r, h, m, cap in ((.105, -.135, .0290, .135, PW, "sign_blue"), (.172, -.140, .0240, .110, "bronze_dark", PW)): g.add(lathe([(0, zt), (r * .92, zt), (r, zt + .003), (r, zt + h * .72), (r * .86, zt + h * .80), (r * .46, zt + h * .86), (r * .46, zt + h * .90)], m, seg=18).move(x, y, 0)); g.add(lathe([(r * .42, zt + h * .885), (r * .56, zt + h * .885), (r * .56, zt + h), (r * .50, zt + h * 1.02), (0, zt + h * 1.02)], cap, seg=14).move(x, y, 0)); g.add(sheet(np.array([[(x + (r + .0004) * math.sin(a), y + (r + .0004) * math.cos(a), zt + h * f) for a in np.radians(np.linspace(62, -62, 7))] for f in (.18, .60)]), "paper", two=False, ang=60)); 
    for p in g.parts[-1:]: p.F = p.F if p.fn()[0][1] > 0 else p.flip().F
    for i in range(3): g.add(rbox((.076, .076, .0055), "paper", (-.170 + .003 * i, .070 - .002 * i, zt + .0058 * i), r=.0015, seg=1).rz(3 * i - 4, (-.17, .07, 0)))


# ------------------------------------------------------------------------------------------------ cabinet
def med_cabinet(q):
    """steel cabinet: two glass doors with frames above, two solid doors below, front +y"""
    g = Geo(44); W, D, H, t = .900, .400, 1.900, .020; zm = .800; zp = .080; yb, yf = -D / 2, D / 2 - .021; fy = yf + .0004
    if q == 2:
        g.add(box((W, .012, H - zp), WHITE, (0, yb + .006, zp)), box((W, D - .03, zm - zp), WHITE, (0, -.015, zp)), box((W - .01, .02, zm - zp - .01), "laminate_white", (0, D / 2 - .012, zp + .005)), box((W, D - .02, .022), WHITE, (0, -.01, H - .022)), box((W - .06, D - .06, zp), "panel_dark", (0, -.01, 0)))
        g.add([box((.036, D - .005, H - zm), WHITE, (m * (W / 2 - .018), 0, zm)) for m in (1, -1)]); g.add([box((W - .07, .20, .16), "paper", (0, -.03, z), tint=t) for z, t in ((.83, (.90, .93, .95)), (1.17, (.95, .92, .88)), (1.47, (.88, .93, .97)))]); g.add(box((.05, .012, H - zm - .03), WHITE, (0, D / 2 - .010, zm + .01))); return g
    g.add([rbox((t, D - .022, H - zp), WHITE, (m * (W / 2 - t / 2), -.011, zp), r=.002, seg=1) for m in (1, -1)]); iw = W - 2 * t
    for z, h in ((zp, .020), (zm - .010, .020), (H - .024, .024)): g.add(box((iw + .001, D - .026, h), WHITE, (0, -.011, z)))
    g.add(box((iw + .001, .006, H - zp - .01), WHITE, (0, yb + .003, zp + .005), tint=.97)); g.add(rbox((W - .050, D - .070, zp + .001), "panel_dark", (0, -.018, 0), r=.002, seg=0)); 
    dw = (W - .009) / 2
    for m in (1, -1):
        xc = m * (dw / 2 + .0015); g.add(rbox((dw, .020, zm - zp - .006), "laminate_white", (xc, fy + .010, zp + .003), r=.0025, seg=S(q, 2, 1, 0))); hx = m * .052
        for z0, z1 in ((zm - .230, zm - .070), (1.200, 1.360)): g.add(tube(fillet([(hx if z0 < zm else m * .020, fy + .019, z0), (hx if z0 < zm else m * .020, fy + .047, z0), (hx if z0 < zm else m * .020, fy + .047, z1), (hx if z0 < zm else m * .020, fy + .019, z1)], .008, S(q, 3, 1, 1)), .0050, SS, seg=S(q, 10, 5, 3), caps=None))
        # framed glass door
        z0, z1, f = zm + .003, H - .003, .038; g.add([rbox((f, .020, z1 - z0), WHITE, (xc + s * (dw / 2 - f / 2), fy + .010, z0), r=.0025, seg=S(q, 2, 1, 0)) for s in (1, -1)]); g.add([rbox((dw - 2 * f + .001, .020, f), WHITE, (xc, fy + .010, z), r=.0025, seg=S(q, 2, 1, 0)) for z in (z0, z1 - f)])
        a, b = xc + dw / 2 - f, xc - dw / 2 + f; g.add(pane((a, fy + .010, z0 + f), (b, fy + .010, z0 + f), (b, fy + .010, z1 - f), (a, fy + .010, z1 - f), "glass_door", 5, .3 + .2 * m))
        if q == 0:
            for s in (1, -1): g.add(box((.0025, .004, z1 - z0 - 2 * f), PB, (xc + s * (dw / 2 - f - .0011), fy + .0105, z0 + f)))
            g.add([box((dw - 2 * f, .004, .0025), PB, (xc, fy + .0105, z)) for z in (z0 + f - .0002, z1 - f - .0023)])
            g.add([lathe([(0, 0), (.0052, 0), (.0052, .044), (0, .044)], SS, seg=8).move(m * (W / 2 - .0010), fy + .0045, z) for z in (.150, .690, .880, 1.780)])
    if q == 0: g.add([turn([(.009, 0), (.009, .0032), (.0065, .0046), (0, .0046)], q, CH, 14, 6, 4).aim((0, 1, 0), (x, fy + .0198, z)) for x, z in ((-.052, zm - .040), (-.0205, 1.170))])
    shelves = (1.155, 1.455); g.add([box((iw - .004, D - .075, .0060), WHITE, (0, -.030, z)) for z in shelves]); fill(g, q, [(zm + .010, shelves[0] - zm - .02), (shelves[0] + .006, shelves[1] - shelves[0] - .02), (shelves[1] + .006, H - .03 - shelves[1] - .02)], iw)
    return g


def fill(g, q, rows, iw):
    """medicine boxes, bottles, bandage tins and one first-aid case; rows = [(z, clear height)]"""
    r = g.rng; tone = [(.96, .97, .98), (.92, .95, .99), (.98, .97, .93), (.90, .96, .94), (.97, .92, .91)]; band = [(.16, .34, .62), (.10, .47, .42), (.72, .22, .18), (.83, .55, .14), (.33, .28, .52), (.20, .52, .74)]
    for k, (z, ch) in enumerate(rows):
        x = -iw / 2 + .030
        while x < iw / 2 - .06:
            kind = r.integers(0, 10)
            if k == 1 and -.03 < x < .12 and q < 2:   # first-aid case
                g.add(rbox((.230, .110, .170), PW, (x + .115, -.010, z), r=.010, seg=S(q, 2, 1, 0))); c = np.array([x + .115, .0456, z + .080]); g.add([quad(c + [-a, 0, -b], c + [a, 0, -b], c + [a, 0, b], c + [-a, 0, b], "book_cover", (0, 1, 0), tint=(.03, .36, .17)) for a, b in ((.040, .0135), (.0135, .040))]); g.add(tube(fillet([(x + .080, -.010, z + .168), (x + .080, -.010, z + .186), (x + .150, -.010, z + .186), (x + .150, -.010, z + .168)], .008, 2), .0045, PG, seg=6, caps=None)) if q == 0 else None; x += .245; continue
            if kind < 7:   # a stack or a row of boxes
                w, h = r.uniform(.055, .105), min(ch, r.uniform(.080, .175)); d = r.uniform(.05, .10); n = min(int(r.integers(1, 4)), int(.262 / (d + .004))); t0, b0 = tone[int(r.integers(0, 5))], band[int(r.integers(0, 6))]
                if x + w > iw / 2 - .02: break
                for j in range(n if q == 0 else 1):
                    y = .075 - j * (d + .004) - d / 2; g.add(box((w, d, h), "paper", (x + w / 2, y, z), tint=t0))
                    if j == 0: zz = z + h * r.uniform(.12, .5); g.add(quad((x + .0005, y + d / 2 + .0006, zz), (x + w - .0005, y + d / 2 + .0006, zz), (x + w - .0005, y + d / 2 + .0006, zz + h * .26), (x + .0005, y + d / 2 + .0006, zz + h * .26), "book_cover", (0, 1, 0), tint=b0))
                x += w + r.uniform(.004, .016)
            else:          # bottles
                rr, h = r.uniform(.021, .030), min(ch, r.uniform(.095, .150)); m = (PW, "bronze_dark", PW)[int(r.integers(0, 3))]
                for j in range(int(r.integers(1, 4))):
                    if x + 2 * rr > iw / 2 - .02: break
                    y = .045 + r.uniform(-.008, .010); sg = S(q, 12, 6, 4); g.add(lathe([(0, z), (rr, z), (rr, z + h * .70), (rr * .55, z + h * .82), (rr * .55, z + h * .86)] if q == 0 else [(rr, z), (rr, z + h * .72), (rr * .55, z + h * .86)], m, seg=sg).move(x + rr, y, 0)); g.add(lathe([(rr * .50, z + h * .84), (rr * .64, z + h * .84), (rr * .64, z + h), (0, z + h)][0 if q == 0 else 1:], PW if m != PW else "sign_blue", seg=sg).move(x + rr, y, 0)); x += 2 * rr + .006
                x += r.uniform(.004, .014)


# ------------------------------------------------------------------------------------------------ examination lamp
def exam_lamp(q):
    g = Geo(45); g.add(star(q, .262, PG, zh=.098, ze=.069, w=.038, h=.026, hub=.034)); zp = 1.060; hd = np.array([0, .300, 1.545]); d = nrm([0, .42, -.91])
    if q == 2: g.add(tube([(0, 0, .1), (0, 0, .85)], .019, WHITE, seg=4, caps=None), tube([(0, 0, .85), (0, 0, zp), (0, -.02, 1.35), (0, .07, 1.60), tuple(hd - d * .04)], .012, PG, seg=3, caps=None, tint=.7), box((.076, .058, .150), PW, (0, -.012, .800)), lathe([(0, -.058), (.03, -.055), (.086, -.02), (.088, .0)], PW, seg=8).aim(d, hd), lathe([(.084, 0), (0, .001)], "lamp_office", seg=8).aim(d, hd)); return g
    g.add(turn([(.0190, .115), (.0190, .640), (.0165, .646), (.0110, .647)], q, WHITE, 18, 8, 4)); g.add(tube([(0, 0, .640), (0, 0, zp)], .0110, SS, seg=S(q, 14, 7, 4), caps="flat")); g.add(turn([(.0192, .600), (.0245, .602), (.0245, .645), (.0205, .652), (.0112, .653)], q, PB, 18, 8, 4))
    if q == 0: g.add(tube([(.0240, 0, .625), (.0400, 0, .625)], .0040, SS, seg=8)); g.add(turn([(0, 0), (.0100, 0), (.0135, .004), (.0135, .013), (.0100, .016), (0, .016)], q, PB, 10, 6, 4, ang=30).aim((1, 0, 0), (.036, 0, .625)))
    # supply box with switch, loop handle
    g.add(rbox((.076, .058, .150), PW, (0, -.012, .800), r=.010, seg=S(q, 4, 1, 0))); g.add(tube(fillet([(-.0105, 0, .995), (-.062, 0, .995), (-.062, 0, 1.060), (.062, 0, 1.060), (.062, 0, .995), (.0105, 0, .995)], .024, S(q, 4, 2, 1)), .0062, PG, seg=S(q, 8, 5, 3), caps=None))
    if q == 0: g.add(rbox((.022, .004, .030), PB, (0, .0165, .880), r=.0015, seg=1)); g.add(quad((-.004, .0187, .845), (.004, .0187, .845), (.004, .0187, .849), (-.004, .0187, .849), "led_status_green", (0, 1, 0))); g.add(turn([(.0118, .980), (.0165, .983), (.0165, 1.075), (.0140, 1.082), (.0080, 1.084)], q, PB, 16, 8, 4))
    # gooseneck: ribbed flexible tube
    neck = catmull([(0, 0, zp + S(q, .015, -.008, 0)), (0, -.020, zp + .150), (0, -.022, zp + .300), (0, .035, zp + .450), (0, .150, zp + .540), tuple(hd - d * .115), tuple(hd - d * .058)], S(q, 9, 3, 1))
    g.add(wraps(neck, .0080, .0170, PG, amp=.0009, seg=7, noise=0, tint=.62) if q == 0 else tube(neck, .0082, PG, seg=5, caps=None, tint=.62))
    # head: shell with cooling ribs, bezel, lens plate with seven LEDs (light goes along d, slightly to the front)
    M = lambda p: p.aim(d, hd, 90)
    g.add(M(turn([(0, -.064), (.016, -.064), (.019, -.060), (.021, -.046), (.040, -.040), (.066, -.030), (.0815, -.016), (.0860, .000), (.0860, .010), (.0835, .013), (.0790, .013), (.0780, .0095)] if q == 0 else [(0, -.063), (.022, -.044), (.070, -.028), (.086, 0), (.085, .013), (.078, .0095)], q, PW, 30, 14, 8, ang=40))); g.add(M(turn([(.0782, .0095), (0, .0095)], q, PG, 30, 14, 8, tint=.55)))
    if q == 0:
        g.add([M(rbox((.0022, .052, .010), PG, (x, 0, -.0465 - abs(x) * .06), r=.0008, seg=1)) for x in np.linspace(-.030, .030, 7)])
        for i in range(7): a = PI / 3 * i; c = (0, 0) if i == 6 else (.0485 * math.cos(a), .0485 * math.sin(a)); g.add(M(lathe([(.0205, .0092), (.0205, .0112), (.0185, .0118)], CH, seg=14).move(*c, 0))); g.add(M(lathe([(.0186, .0116), (.012, .0128), (0, .0134)], "lamp_office", seg=14, ang=60).move(*c, 0)))
        g.add(M(tube(fillet([(-.050, .058, -.007), (-.050, .125, -.002), (.050, .125, -.002), (.050, .058, -.007)], .022, 4), .0055, PG, seg=8, caps=None)))
        cab = catmull([(.012, -.020, .802), (.040, -.030, .700), (.030, -.030, .560), (.022, -.004, .420), (.021, .004, .250), (.026, .010, .140)], 4); g.add(tube(cab, .0032, PB, seg=5, caps=None))
    else: g.add(M(lathe([(.070, .0100), (0, .0104)], "lamp_office", seg=10)))
    return g


# ------------------------------------------------------------------------------------------------ beam bench
def waiting_bench(q):
    """three seats on a steel beam: bent shells with upholstered pads, armrests between and at the ends; backs at -y"""
    g = Geo(46); P0 = .6150; zb = .3300; n = 3; xs = [(i - 1) * P0 for i in range(3)]; ax = [(i - 1.5) * P0 for i in range(4)]
    prof = np.array([(-.292, .816), (-.276, .740), (-.255, .640), (-.236, .550), (-.214, .480), (-.170, .436), (-.105, .420), (-.010, .420), (.090, .428), (.170, .436), (.222, .432), (.250, .412)]); wid = np.array([.470, .490, .505, .510, .508, .504, .506, .510, .512, .508, .500, .492])
    def dish(P):
        P = P.copy(); u = np.abs(P[:, 0]) / .255; b = 1 / (1 + np.exp(-(P[:, 2] - .485) / .030)); P[:, 1] += .034 * u ** 2.2 * b; P[:, 2] += .016 * u ** 2.4 * (1 - b); return P
    if q == 2:
        for x in xs: g.add(box((.50, .51, .034), "fabric_a", (x, -.010, .415)).split((0, 0, -1), PW), [p.rx(9, (x, -.245, .455)) for p in box((.50, .034, .36), "fabric_a", (x, -.245, .455)).split((0, -1, 0), PW)])
        post = lambda w, d, x, y, z0, z1: tube([(x, y, z0), (x, y, z1)], None, WHITE, sec=rrect(w, d, 0), up=(0, 1, 0), caps=None); g.add(box((1.86, .08, .04), WHITE, (0, -.02, zb))); g.add([[post(.05, .05, m * .5 * P0, -.02, .01, zb + .01), box((.045, .56, .03), WHITE, (m * .5 * P0, -.02, 0))] for m in (1, -1)], [post(.26, .08, x, -.03, zb + .03, .425) for x in xs])
        for x in ax: g.add(box((.042, .30, .022), PB, (x, -.02, .619)), post(.012, .24, x, -.02, .345, .625))
        return g
    s = np.r_[0, np.cumsum(np.linalg.norm(np.diff(prof, axis=0), axis=1))]; u = np.linspace(0, s[-1], S(q, 20, 10, 5)); sp = catmull(prof, 8); L = np.r_[0, np.cumsum(np.linalg.norm(np.diff(sp, axis=0), axis=1))]; L = L / L[-1]; C = np.stack([np.interp(u / s[-1], L, sp[:, 0]), np.interp(u / s[-1], L, sp[:, 1])], 1); Wd = np.interp(u, s, wid)
    d = nrm(np.gradient(C, axis=0)); N = np.stack([-d[:, 1], d[:, 0]], 1)
    under = dish(np.c_[np.full(len(C), .130), C - N * .0042])[:, 1:]; bt = under[(C[:, 0] < .165) & (C[:, 1] < .500)][::-1]; b1 = bt[-1] + [-.007, -.004]; bt = np.r_[bt, [b1, (-.196, .418)]]
    for i, x in enumerate(xs):
        g.add([p.bend(dish).move(x, 0, 0) for p in pad(C, Wd, .010, PW, q, edge=.0048, crown=0, end=.050, nc=1, nw=S(q, 6, 4, 2), nu=S(q, 6, 4, 2), ang=60)])
        cu = np.linspace(1 / 19, 18 / 19, S(q, 18, 9, 5)); c2 = np.stack([np.interp(cu, L, sp[:, 0]), np.interp(cu, L, sp[:, 1])], 1); d2 = nrm(np.gradient(c2, axis=0)); c2 = c2 + np.stack([-d2[:, 1], d2[:, 0]], 1) * .0185
        g.add([p.bend(dish).move(x, 0, 0) for p in pad(c2, np.interp(cu * s[-1], s, wid) - .030, .027, "fabric_a", q, edge=.0125, crown=.007, end=.036, nc=S(q, 2, 1, 1), nw=S(q, 6, 4, 2), nu=S(q, 6, 4, 2), noise=.0012 if q == 0 else 0, seed=i, piping="fabric_a", pr=.0022)])
        for m in (1, -1):   # seat brackets
            g.add(prism(np.r_[[(-.075, zb + .012), (.045, zb + .012), (.158, .4180)], bt], -.003, .003, WHITE, r=0, seg=0, ang=30).xf(YZ).move(x + m * .130, 0, 0))
    g.add(flatbar([(-1.5 * P0 - .010, -.020, zb + .020), (1.5 * P0 + .010, -.020, zb + .020)], .080, .040, WHITE, q, r=.006)); 
    if q == 0: g.add([rbox((.006, .074, .034), PB, (m * (1.5 * P0 + .0115), -.020, zb + .003), r=.002, seg=1) for m in (1, -1)])
    for x in ax:        # armrests: flat bar loops with a soft pad
        loop = fillet([(x, -.150, zb + .036), (x, -.165, .628), (x, .128, .628), (x, .112, zb + .036)], (0, .034, .034, 0), S(q, 5, 2, 1)); g.add(tube(loop, None, WHITE, sec=rrect(.034, .009, .002 if q == 0 else 0, 1), up=(0, 1, 0), caps=None, ang=50)); g.add(rbox((.046, .262, .020), PB, (x, -.018, .6315), r=.008, seg=S(q, 4, 1, 0)))
        g.add(rbox((.050, .290, .008), WHITE, (x, -.019, zb + .038), r=.002, seg=S(q, 1, 0, 0)))
    for m in (1, -1):   # legs under the gaps between the seats
        x = m * .5 * P0; g.add(tube([(x, -.020, .030), (x, -.020, zb + .002)], None, WHITE, sec=rrect(.056, .034, .010, S(q, 3, 1, 1)), up=(0, 1, 0), caps=None)); yy = np.array([-.300, -.285, -.180, -.060, .020, .140, .245, .260]); hh = np.array([.016, .019, .026, .040, .040, .026, .019, .016])
        G = np.stack([np.c_[np.full(4 * (S(q, 2, 1, 1) + 1), 0) + (R := rrect(w, h, min(w, h) * .3, S(q, 2, 1, 1)))[:, 0] + x, np.full(len(R), y), R[:, 1] + .012 + h / 2] for y, h, w in zip(yy, hh, (.030, .040, .046, .054, .054, .046, .040, .030))]); g.add(loft(G, WHITE, caps=True, ang=50).solid()); g.add([turn([(0, 0), (.0170, 0), (.0190, .003), (.0190, .010), (.0060, .013)], q, PB, 14, 6, 4).move(x, y, 0) for y in (-.268, .228)])
        g.add(rbox((.090, .100, .008), WHITE, (x, -.020, zb - .007), r=.002, seg=S(q, 1, 0, 0)))
    return g


# ------------------------------------------------------------------------------------------------ hand-wash basin
def basin_clinic(q):
    """vanity with a moulded top: bowl, upstand, long elbow lever; wall side at -y"""
    g = Geo(47); W, D, zt, th = .600, .480, .860, .034; yc = 0.0; z0 = zt - th
    cab = (W - .030, D - .040, z0 - .100); cy = -.016
    if q == 2:
        g.add(box(cab, "laminate_white", (0, cy, .100)), box((W - .08, D - .13, .10), "panel_dark", (0, cy - .02, 0)), box((W, D, th), "ceramic_white", (0, 0, z0)), box((W, .018, .090), "ceramic_white", (0, -D / 2 + .009, zt)), box((.022, .17, .022), CH, (0, -.08, zt + .238)), box((.024, .024, .25), CH, (0, -.164, zt)))
        G = np.stack([np.c_[rrect(w, d, 0, 1, (0, .030)), np.full(4, z)] for w, d, z in ((.40, .28, zt + .001), (.30, .18, zt - .02))]); p = loft(G, "ceramic_white", caps=False, tint=.6); g.add(quad((-.20, -.11, zt + .001), (.20, -.11, zt + .001), (.20, .17, zt + .001), (-.20, .17, zt + .001), "ceramic_white", (0, 0, 1), tint=.62)); return g
    t = .018; x1 = cab[0] / 2; yb, yf = cy - cab[1] / 2, cy + cab[1] / 2 - .020; L = "laminate_white"
    g.add([box((t, cab[1] - .020, cab[2]), L, (m * (x1 - t / 2), cy - .010, .100)) for m in (1, -1)]); g.add(box((cab[0] - 2 * t + .001, cab[1] - .024, t), L, (0, cy - .010, .100)), box((cab[0] - 2 * t + .001, .010, cab[2] - .001), L, (0, yb + .005, .101)), box((cab[0] - .050, cab[1] - .090, .101), "panel_dark", (0, cy - .025, 0)))
    dw = (cab[0] - .003) / 2
    for m in (1, -1):
        g.add(rbox((dw, .019, cab[2] - .012), L, (m * (dw / 2 + .0015), yf + .0105, .1015), r=.0015, seg=S(q, 2, 1, 0))); x = m * .040; g.add(tube(fillet([(x, yf + .019, z0 - .205), (x, yf + .046, z0 - .205), (x, yf + .046, z0 - .045), (x, yf + .019, z0 - .045)], .008, S(q, 3, 1, 1)), .0050, SS, seg=S(q, 10, 5, 3), caps=None))
    # moulded top: deck ring, soft edge into the bowl
    nc = S(q, 7, 3, 1); B = lambda w, d, r, z, c=(0, .026): np.c_[rrect(w, d, r, nc, c), np.full(4 * (nc + 1), z)]; bw, bd, br = .440, .274, .080; zb = zt - .125
    out = [B(bw + .020, bd + .020, br, z0 + .0005), B(W - .010, D - .010, .010, z0, (0, 0)), B(W, D, .012, z0 + .004, (0, 0)), B(W, D, .012, zt - .005, (0, 0)), B(W - .003, D - .003, .012, zt - .0014, (0, 0)), B(W - .010, D - .010, .012, zt, (0, 0))] if q == 0 else [B(bw + .020, bd + .020, br, z0 + .0005), B(W, D, .012, z0, (0, 0)), B(W, D, .012, zt - .003, (0, 0)), B(W - .008, D - .008, .012, zt, (0, 0))]
    e = .014; inn = [B(bw + 2 * e * (1 - math.sin(a)), bd + 2 * e * (1 - math.sin(a)), br + e * (1 - math.sin(a)), zt - e * (1 - math.cos(a))) for a in np.radians(np.linspace(0, 90, S(q, 5, 2, 2)))] + [B(bw - .012, bd - .012, br - .004, zt - .060), B(bw - .030, bd - .030, br - .010, zb + .030), B(bw - .056, bd - .056, br - .018, zb + .010), B(bw - .110, bd - .110, .060, zb + .001), B(.180, .110, .040, zb - .003), B(.050, .050, .0245, zb - .0055)]; inn = inn if q == 0 else [inn[0], inn[1], inn[-5], inn[-3], inn[-1]]
    p = loft(np.stack(out + inn), "ceramic_white", caps=False, ang=50); k0 = 4 * (nc + 1); g.add(p if p.fn()[k0][:2] @ p.P[p.F[k0][0]][:2] > 0 else p.flip()); und = [B(bw + .020, bd + .020, br, z0 + .001), B(bw + .008, bd + .008, br, zt - .062), B(bw - .036, bd - .036, br - .018, zb - .008), B(.170, .110, .040, zb - .016)]; u = loft(np.stack(und), "ceramic_white", caps=False, ang=50); g.add(u if (u.fn()[0][:2] @ (u.P[u.F[0][0]][:2] - [0, .026])) > 0 else u.flip()); g.add(quad((-.085, -.029, zb - .016), (.085, -.029, zb - .016), (.085, .081, zb - .016), (-.085, .081, zb - .016), "ceramic_white", (0, 0, -1)))
    g.add(turn([(.0305, -.0052), (.0290, -.0030), (.0225, -.0022), (.0215, -.0040), (.0, -.0010)] if q == 0 else [(.030, -.0062), (0, -.0042)], q, CH, 24, 10, 6).move(0, .026, zb)); g.add(rbox((W, .018, .092), "ceramic_white", (0, -D / 2 + .009, zt - .002), r=.005, seg=S(q, 4, 1, 0)))
    if q == 0: g.add(turn([(.0115, 0), (.0115, .002), (.0085, .0028), (.0060, .0008), (0, .0004)], q, CH, 16, 8, 4).aim((0, 1, .12), (0, .026 - bd / 2 + .0036, zt - .038)))
    # tap: body, swan neck, long elbow lever on the right-hand side
    ty = -.164; g.add(turn([(0, 0), (.0265, 0), (.0265, .0035), (.0235, .0055), (.0230, .080), (.0215, .086), (.0110, .089)] if q == 0 else [(.026, 0), (.023, .006), (.022, .088), (.011, .089)], q, CH, 24, 10, 5).move(0, ty, zt - .0005))
    g.add(tube(fillet([(0, ty, zt + .080), (0, ty, zt + .240), (0, ty + .165, zt + .250), (0, ty + .172, zt + .172)], (0, .070, .045, 0), S(q, 8, 3, 1)), .0105, CH, seg=S(q, 14, 7, 3), caps="flat", up=(1, 0, 0))); g.add(turn([(.0088, .004), (.0125, .003), (.0128, 0), (.0128, -.018)][::-1], q, CH, 14, 7, 4).move(0, ty + .1722, zt + .184))
    g.add(tube([(-.020, ty, zt + .045), (-.040, ty, zt + .046)], .0105, CH, seg=S(q, 14, 6, 3), caps="flat")); lev = np.array([(-.040, ty, zt + .046), (-.052, ty + .020, zt + .056), (-.058, ty + .090, zt + .078), (-.058, ty + .180, zt + .092)]); sec = rrect(.018, .008, .0035, S(q, 3, 1, 1)); g.add(tube(catmull(lev, S(q, 5, 2, 1)), np.interp(np.linspace(0, 1, 3 * S(q, 5, 2, 1) + 1), [0, .3, 1], [.9, .8, 1.15]), CH, sec=sec, up=(0, 0, 1), caps="round" if q == 0 else "flat"))
    if q < 2:   # soap dispenser with pump head
        x, y, r, h = .215, -.182, .0300, .130
        g.add(lathe([(0, 0), (r * .93, 0), (r, .003), (r, h * .84), (r * .84, h * .94), (r * .42, h), (r * .42, h + .010)] if q == 0 else [(r, 0), (r, h * .86), (r * .42, h), (r * .42, h + .006)], PW, seg=S(q, 22, 9, 3)).move(x, y, zt))
        g.add(lathe([(r * .40, h + .004), (r * .52, h + .004), (r * .52, h + .020), (r * .30, h + .022), (r * .17, h + .023), (r * .17, h + .044), (r * .44, h + .045), (r * .44, h + .055), (0, h + .057)] if q == 0 else [(r * .52, h + .004), (r * .52, h + .021), (r * .18, h + .024), (r * .18, h + .044), (r * .44, h + .045), (r * .44, h + .056), (0, h + .057)], PG, seg=S(q, 14, 6, 3)).move(x, y, zt))
        g.add(tube(fillet([(x, y, zt + h + .050), (x, y + .044, zt + h + .050), (x, y + .050, zt + h + .040)], .006, 2) if q == 0 else [(x, y, zt + h + .050), (x, y + .046, zt + h + .049), (x, y + .050, zt + h + .040)], .0042, PG, seg=S(q, 7, 4, 3), caps="flat"))
        t = np.radians(np.linspace(65, -65, 8) if q == 0 else (50, 10, -30, -70)); lab = np.array([[(x + (r + .0004) * math.sin(a), y + (r + .0004) * math.cos(a), zt + h * f) for a in t] for f in (.18, .66)]); p = sheet(lab, "paper", two=False, tint=(.55, .74, .82)); g.add(p if p.fn()[0][1] > 0 else p.flip())
    return g


# ------------------------------------------------------------------------------------------------ scale
def scale_med(q):
    """column scale with height rod; the platform is in front of the column (+y), the readout faces the room"""
    g = Geo(48); W, D = .365, .400; yc = -.172; cy = .035; zc = .965; tilt = 26
    if q == 2:
        g.add(box((W, D, .070), WHITE, (0, cy, 0)), box((W - .04, D - .07, .006), "rubber_black", (0, cy + .02, .070)), box((.050, .034, 1.44), "alu_silver", (0, yc, .06)), box((.215, .050, .115), PW, (0, yc + .030, zc - .03)).rx(tilt, (0, yc + .03, zc)), box((.055, .180, .012), PW, (0, yc + .080, 1.440)), quad((-.070, yc + .0565, zc - .002), (.070, yc + .0565, zc - .002), (.070, yc + .0565, zc + .046), (-.070, yc + .0565, zc + .046), PB, (0, 1, 0), tint=1.0).rx(tilt, (0, yc + .03, zc))); return g
    g.add(prism(rrect(W, D, .045, S(q, 6, 2, 1), (0, cy)), .014, .062, WHITE, r=.012, seg=S(q, 3, 1, 0), rb=.006)); g.add(prism(rrect(W - .044, D - .076, .028, S(q, 5, 2, 1), (0, cy + .016)), .0615, .0675, "rubber_black", r=.0022, seg=S(q, 1, 1, 0)))
    if q == 0:   # ribs of the mat, spirit level
        g.add([rbox((W - .076, .0050, .0026), "rubber_black", (0, y, .0672), r=.0012, seg=1, tint=.8) for y in np.linspace(cy + .016 - .128, cy + .016 + .128, 17)]); g.add(turn([(.0105, .0610), (.0105, .0632), (.0085, .0640), (.0080, .0632), (0, .0632)], q, SS, 14, 8, 4).move(.128, yc + .020, 0)); g.add(turn([(.0080, .0637), (0, .0641)], q, PW, 12, 8, 4, tint=YEL).move(.128, yc + .020, 0))
    g.add([turn([(0, 0), (.0150, 0), (.0170, .003), (.0170, .008), (.0100, .010), (.0090, .018)], q, PB, 12, 6, 4).move(sx * .135, cy + sy, 0) for sx in (1, -1) for sy in (.150, -.140)])
    for m in (1, -1): g.add(turn([(0, -.0085), (.0200, -.0085), (.0240, -.0050), (.0240, .0050), (.0200, .0085), (0, .0085)], q, "rubber_black", 16, 8, 5).aim((1, 0, 0), (m * .125, yc - .022, .026))); g.add(rbox((.010, .040, .034), PG, (m * .1125, yc - .012, .020), r=.002, seg=S(q, 1, 0, 0)))
    # column: extruded profile with a groove on each side, foot bracket, telescopic rod
    foot = rrect(.100, .066, .012, S(q, 4, 1, 1), (0, yc + .004)); g.add(prism(foot, .058, .092, PG, r=.005, seg=S(q, 2, 1, 0)))
    w, d = .025, .017; col = np.array([(-w, -d), (w, -d), (w, -.004), (w - .004, -.004), (w - .004, .004), (w, .004), (w, d), (-w, d), (-w, .004), (-w + .004, .004), (-w + .004, -.004), (-w, -.004)]) if q == 0 else rrect(2 * w, 2 * d, 0); g.add(prism(col + [0, yc], .088, 1.040, "alu_silver", r=0, seg=0, grain="z", ang=30)); g.add(rbox((.056, .040, .026), PG, (0, yc, 1.030), r=.004, seg=S(q, 2, 1, 0)))
    g.add(prism(rrect(.030, .014, .002, 1, (0, yc)), 1.050, 1.492, "alu_silver", r=.001, seg=S(q, 1, 0, 0), grain="z")); g.add(rbox((.034, .018, .012), PG, (0, yc, 1.488), r=.003, seg=S(q, 1, 0, 0)))
    if q == 0:
        for i in range(43): z = 1.066 + .010 * i; l = .0125 if i % 10 == 4 else .0090 if i % 5 == 4 else .0055; g.add(quad((.0135, yc + .0073, z), (.0135 - l, yc + .0073, z), (.0135 - l, yc + .0073, z + .0011), (.0135, yc + .0073, z + .0011), PB, (0, 1, 0)))
    zf = 1.436; g.add(rbox((.048, .036, .044), PG, (0, yc + .002, zf - .012), r=.004, seg=S(q, 2, 1, 0))); g.add(prism(np.array([(-.024, yc + .018), (.024, yc + .018), (.030, yc + .150)] + [(.030 * math.cos(a), yc + .150 + .030 * math.sin(a)) for a in np.linspace(0.35, PI - .35, S(q, 7, 3, 1))] + [(-.030, yc + .150)]), zf, zf + .009, PW, r=.003, seg=S(q, 2, 1, 0)))
    # readout head, tilted up
    H = lambda p: p.rx(tilt).move(0, yc + .046, zc); g.add(H(prism(rrect(.216, .118, .016, S(q, 5, 2, 1)), -.018, .018, PW, r=.007, seg=S(q, 3, 1, 0)).rx(90).rz(180))); g.add(rbox((.057, .040, .060), PG, (0, yc + .020, zc - .035), r=.004, seg=S(q, 1, 0, 0)))
    g.add(H(prism(rrect(.150, .056, .005, S(q, 3, 1, 1), (0, .018)), .0165, .0186, PB, r=0, seg=0).rx(90).rz(180)))
    if q == 0:
        g.add(H(prism(rrect(.138, .044, .003, 2, (0, .018)), .0170, .0192, PG, r=0, seg=0, tint=(.80, .90, .76)).rx(90).rz(180))); g.add([H(p.move(.030, .0197, .002)) for p in digits("72.4", .032, PB)]); g.add([H(quad((x, .0197, z), (x - w, .0197, z), (x - w, .0197, z + .0022), (x, .0197, z + .0022), PB, (0, 1, 0))) for x, z, w in ((-.050, .006, .008), (-.050, .011, .011), (.062, .028, .014), (.062, .006, .010))])
        g.add([H(prism(rrect(.026, .015, .004, 3, (x, -.034)), .0170, .0200, m, r=.001, seg=1).rx(90).rz(180)) for x, m in ((-.055, "sign_exit_green"), (-.018, PG), (.018, PG), (.055, PG))]); g.add(tube(catmull([(-.020, yc + .036, zc - .050), (-.026, yc + .030, zc - .090), (-.012, yc + .018, zc - .120)], 5), .0026, PB, seg=6, caps=None))
    return g


META = {
    "exam_bed": {"note": "head end (raised back, paper roll) at -y; lying patient's feet point to +y"},
    "exam_stool": {"note": "seat height 0.56"},
    "med_trolley": {"note": "drawers open to +y; push bar at +x"},
    "med_cabinet": {"stretch": "w", "note": "doors open to +y; wall side at -y"},
    "exam_lamp": {"note": "head leans to +y and shines down; lens material lamp_office"},
    "waiting_bench": {"note": "three seats, seat height 0.45; front +y"},
    "basin_clinic": {"note": "wall side at -y; rim 0.86, tap 1.11"},
    "scale_med": {"note": "platform in front (+y) of the column, readout faces +y; height rod up to 1.50"},
}

if __name__ == "__main__":
    ids = sys.argv[1:] or list(META)
    for i in ids: save_asset(i, globals()[i], META[i])
