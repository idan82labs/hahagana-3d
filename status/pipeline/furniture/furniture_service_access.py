"""Items the floor plans draw in the accessible WC and in the shelters: level shower, shower set, folding seat, wall bar, fold-down bar,
changing station, emergency toilet booth.  Wall items: wall plane at y = -depth/2, origin on the floor below."""
from furniture_service_kit import *
from furniture_service_parts import *

CH, W0 = "chrome", "plastic_white"


def flange(a, x, y, z, r=.036, t=.009, mat=STEEL):
    """round wall flange, y = wall plane"""
    a.cyl(mat, (x, y, z), r, t, 28, b=.002, axis="y")


def grab_bar(a, L=.62, z=.85, d=.08):
    """horizontal wall bar, 32 mm tube on two flanges"""
    y0, r = -d / 2, .016; yb, x = y0 + d - r, L / 2 - .036
    if a.L == 2: a.tube(STEEL, [(-x, y0, z), (-x, yb, z), (x, yb, z), (x, y0, z)], r, 5, exact=True); return
    a.tube(STEEL, fillet([(-x, y0 + .004, z), (-x, yb, z), (x, yb, z), (x, y0 + .004, z)], .034, 7 if a.L == 0 else 3), r, 18); [flange(a, s * x, y0, z) for s in (-1, 1)]


def shower_tray(a, w=1.18, d=1.18):
    """level-access shower floor with a linear drain along the wall (-y): 5 mm above the finished floor"""
    t, y0 = .005, -d / 2; T = "tile_wc_floor"; dw, dd, dy = w - .16, .070, y0 + .11
    if a.L == 2: a.box(T, (0, 0, 0), (w, d, t), 0, skip="z"); a.box(STEEL, (0, dy, t), (dw, dd, .001), 0, skip="z"); return
    e = .012; a.extrude(T, rrect(w - 2 * e, d - 2 * e, 0), 0, t - .0006, holes=[rrect(dw, dd, 0, c=(0, dy))], b=0, bot=False)
    for s in (-1, 1): a.box(STEEL, (s * (w / 2 - e / 2), 0, 0), (e, d, t), .001, skip="z"); a.box(STEEL, (0, s * (d / 2 - e / 2), 0), (w - 2 * e, e, t), .001, skip="zxX")
    # drain: dark channel bottom just above the building floor, slotted cover
    a.box("metal_black", (0, dy, .0004), (dw, dd, .0008), 0, skip="zxXyY"); a.box(STEEL, (0, dy, t - .0045), (dw - .012, dd - .012, .004), .0008)
    if a.L == 0:
        n = int(dw / .030)
        for i in range(n): a.box("metal_black", ((i - (n - 1) / 2) * .030, dy, t - .0006), (.0055, dd - .032, .0003), 0, skip="z")


def shower_set(a, d=.16):
    """thermostatic bar mixer with riser rail, hand shower, hose and shelf; mixer z = 1.05"""
    y0 = -d / 2; zm = 1.05; ym = y0 + .062
    if a.L == 2: a.cyl(CH, (-.14, ym, zm), .020, .28, 6, axis="x", exact=True); a.tube(CH, [(0, y0 + .05, zm + .05), (0, y0 + .05, zm + .92)], .010, 4, exact=True); a.tube(CH, [(0, y0 + .080, zm + .698), (.02, y0 + .090, zm + .50), (.125, y0 + .10, zm + .05), (.10, y0 + .10, zm - .33), (.03, y0 + .085, zm - .36), (0, ym, zm - .02)], .008, 3, exact=True)
    if a.L == 2:
        with a.at(0, y0 + .126, zm + .862, rx=-38): a.cyl(CH, (0, 0, -.0065), .052, .020, 8, exact=True)
        return
    a.cyl(CH, (-.092, ym, zm), .0205, .184, 26, b=.002, axis="x")
    for s in (-1, 1):
        a.cyl(CH, (s * .0915, ym, zm), .0235, .046, 26, b=.004, axis="x" if s > 0 else "-x"); a.cyl(CH, (s * .075, y0, zm), .031, .006, 26, b=.0015, axis="y"); a.cyl(CH, (s * .075, y0 + .005, zm), .0135, ym - y0 - .012, 18, axis="y")
        if a.L == 0: a.box(CH, (s * .122, ym, zm + .021), (.010, .010, .012), .002)
    xr, yr = 0.0, y0 + .050
    for z in (zm + .10, zm + .90): a.cyl(CH, (xr, y0, z), .019, .040, 20, b=.002, axis="y")
    a.tube(CH, [(xr, yr, zm + .06), (xr, yr, zm + .94)], .0105, 16, caps="round")
    a.box(CH, (xr, yr + .010, zm + .755), (.034, .050, .042), .006); hs = [(xr, yr + .030, zm + .700), (xr, yr + .042, zm + .790), (xr, yr + .066, zm + .850)]; a.tube(CH, spline(hs, 4), [.0105] * 3 + [.0125] * 6, 14, caps="round")
    with a.at(xr, yr + .076, zm + .862, rx=-38):
        a.lathe(CH, [(0, -.0065), (.049, -.0065), (.052, -.003), (.052, .003), (.045, .011), (.020, .017), (0, .018)], 32, crease=40); a.lathe("plastic_grey", [(0, -.0085), (.043, -.0085), (.044, -.0065)], 28)
        if a.L == 0:
            for k, n in ((.012, 6), (.024, 12), (.036, 18)): [a.cyl("rubber_black", (k * cos(2 * PI * i / n), k * sin(2 * PI * i / n), -.0098), .0016, .0014, 6, caps="bot") for i in range(n)]
    ho = spline([(xr, yr + .030, zm + .698), (xr + .02, yr + .040, zm + .50), (xr + .125, yr + .050, zm + .05), (xr + .10, yr + .050, zm - .33), (xr + .03, yr + .035, zm - .36), (xr, ym + .002, zm - .12), (0, ym, zm - .018)], 8 if a.L == 0 else 3); a.tube(CH, ho, .0068, 10)
    a.cyl(CH, (0, ym, zm - .040), .0095, .024, 14, b=.001)
    a.box("alu_silver", (0, y0 + .052, zm + .058), (.19, .078, .006), .0025)   # shelf on the mixer rail


def shower_seat(a, w=.415, d=.355, z=.48):
    """folding shower seat, opened: slatted white seat on a steel frame with two wall plates"""
    y0, y1 = -d / 2, d / 2; r = .0125
    if a.L == 2: a.box(W0, (0, .01, z - .022), (w, d - .02, .022), 0); [a.box(STEEL, (s * .15, y0 + .005, z - .16), (.05, .01, .18), 0, skip="y") for s in (-1, 1)]; return
    n = 5; g = .008; p = (w - g * (n - 1)) / n
    for i in range(n): a.extrude(W0, rrect(p, d - .035, [.006, .006, .022 if i == n - 1 else .006, .022 if i == 0 else .006][::1], a.seg(4, 1), c=((i - (n - 1) / 2) * (p + g), .0175)), z - .020, z, b=.004)
    for s in (-1, 1):
        x = s * .15; a.extrude_y(STEEL, rrect(.055, .20, .008, a.seg(4, 1), c=(x, z - .065)), y0, y0 + .006, b=.0015)
        a.tube(STEEL, fillet([(x, y0 + .020, z - .033), (x, y1 - .045, z - .033), (0, y1 - .045, z - .033)], .03, 4), r, 14); a.cyl(STEEL, (x - .024, y0 + .022, z - .033), .0145, .048, 16, b=.0015, axis="x")
        for q in (-1, 1): a.box(STEEL, (x + q * .021, y0 + .020, z - .058), (.004, .034, .048), .001)
        a.tube(STEEL, [(x, y0 + .010, z - .145), (x, y0 + .19, z - .038)], .0085, 12); a.cyl(STEEL, (x - .016, y0 + .014, z - .143), .010, .032, 14, b=.001, axis="x")
        if a.L == 0: [a.screw((x + q * .016, y0 + .006, z - .065 + v * .082), .0048) for q in (-1, 1) for v in (-1, 1)]


def changing_table(a, w=.90, d=.11, h=.56, z0=.80):
    """fold-down baby changing station, closed; wall at y = -d/2"""
    y0 = -d / 2; zc = z0 + h / 2
    if a.L == 2: a.box(W0, (0, 0, z0), (w, d, h), 0, skip="y"); patch(a, "sign_blue", 0, d / 2, zc - .025, .150, .150); patch(a, "plastic_grey", 0, d / 2, z0 + h - .060, .150, .034); return
    k = a.seg(8, 3); a.extrude_y(W0, rrect(w, h, .040, k, c=(0, zc)), y0, y0 + .030, b=.006)
    a.extrude_y("plastic_grey", rrect(w - .030, h - .030, .032, k, c=(0, zc)), y0 + .0295, y0 + .0345, b=0); a.extrude_y(W0, rrect(w - .016, h - .016, .036, k, c=(0, zc)), y0 + .034, y0 + d, b=.014, b_bot=.003)
    with a.at(0, y0 + d, 0):   # recessed look of the handle, pictogram, straps slot
        a.extrude_y("plastic_grey", rrect(.150, .034, .015, a.seg(6, 2), c=(0, z0 + h - .060)), -.001, .0006, b=0); a.box(W0, (0, .006, z0 + h - .052), (.136, .013, .010), .003)
        with a.at(0, .0008, zc - .10):
            flat(a, "sign_blue", rrect(.150, .150, .012, 4, c=(0, .075)), 0, lod=1)
            B = blob([((-.036, .092), .0145), ((-.036, .066), (-.030, .040), .0150, .0135), ((-.030, .040), (-.002, .032), .0085, .0070), ((-.034, .072), (-.006, .060), .0068, .0060)]) + blob([((.034, .050), .0105), ((.022, .034), (-.004, .034), .0100, .0085)]); [flat(a, "label_white", r, .0008, lod=1) for r in B]
            flat(a, "label_white", rrect(.112, .0065, 0, 0, c=(0, .0205)), .0008, lod=1); [flat(a, "label_white", rrect(.0065, .012, 0, 0, c=(s * .044, .0125)), .0008, lod=1) for s in (-1, 1)]
    for s in (-1, 1): a.cyl("plastic_grey", (s * (w / 2 - .11) - .03, y0 + .040, z0 + .012), .011, .060, 16, b=.002, axis="x")


def curtain(a, p, q, z0, z1, mat, amp=.017, pitch=.130, seed=0):
    """hanging curtain between two plan points: pleated double-sided sheet, pleats soften towards the hem"""
    p, q = np.array(p, float), np.array(q, float); L = np.linalg.norm(q - p); u = (q - p) / L; n = np.array([-u[1], u[0]]); m = max(3, round(L / pitch)); K = m * (12 if a.L == 0 else 6); H = 4 if a.L == 0 else 1
    s = np.linspace(0, 1, K + 1); rnd = np.random.default_rng(seed); ph = np.interp(s, np.linspace(0, 1, 6), rnd.uniform(-.5, .5, 6)); g = []
    for i in range(H + 1):
        t = i / H; am = amp * (1.0 - .35 * t) * (1 + .25 * np.sin(5 * s + seed)); w = am * np.sin(2 * PI * m * s + ph * (1 + t)); xy = p + np.outer(s * L, u) + np.outer(w, n); g.append(np.c_[xy, np.full(K + 1, z1 + (z0 - z1) * t)])
    G = np.array(g); du = np.r_[0, np.cumsum(np.linalg.norm(np.diff(G[0], axis=0), axis=1))]; UV = np.stack([np.tile(du, (H + 1, 1)), G[..., 2]], -1); V = G.reshape(-1, 3); w = K + 1; i, j = np.meshgrid(np.arange(H), np.arange(K), indexing="ij"); A = (i * w + j).ravel(); Q = np.stack([A, A + w, A + w + 1, A + 1], 1); U = UV.reshape(-1, 2)[Q]
    # front and back skin share the same points: culling always hides one of them; any gap between them shows as dark slivers at the pleats
    a.mesh(mat, V, Q, crease=75, uv=(U, [])); a.mesh(mat, V, Q[:, ::-1], crease=75, uv=(U[:, ::-1], []))


def emergency_toilet(a, w=.90, d=.90, h=2.05):
    """privacy booth of the shelter: steel posts, curtains on three sides (front partly drawn) and a portable toilet facing +y"""
    S, C = "metal_white", "fabric_oat"; r = .0125; x, y = w / 2 - .02, d / 2 - .02
    if a.L == 2:
        for sx in (-1, 1): a.box(C, (sx * x, 0, .12), (.02, 2 * y, h - .14), 0)
        a.box(C, (-.16, y, .12), (.56, .02, h - .14), 0); a.box("plastic_grey", (0, -.16, 0), (.38, .42, .40), 0, skip="z"); a.box(W0, (0, -.16, .40), (.36, .40, .03), 0, skip="z"); return
    for sx in (-1, 1):
        for sy in (-1, 1): a.cyl(S, (sx * x, sy * y, .004), r, h - .004, 14, b=.002); a.cyl("rubber_black", (sx * x, sy * y, 0), .019, .022, 16, b=.002)
    zr = h - .030
    for sy in (-1, 1): a.tube(S, [(-x, sy * y, zr), (x, sy * y, zr)], .010, 12)
    for sx in (-1, 1): a.tube(S, [(sx * x, -y, zr), (sx * x, y, zr)], .010, 12)
    if a.L == 0:
        for sx in (-1, 1): a.tube(S, [(sx * x, -y, .20), (sx * x, y, .20)], .0075, 10)
        for sx in (-1, 1):
            for sy in (-1, 1): a.box("plastic_grey", (sx * x, sy * y, zr - .018), (.034, .034, .036), .005)
    curtain(a, (-x, -y + .03), (-x, y - .03), .12, zr - .012, C, seed=1); curtain(a, (x, y - .03), (x, -y + .03), .12, zr - .012, C, seed=2); curtain(a, (.13, y), (-x + .03, y), .12, zr - .012, C, amp=.022, pitch=.105, seed=3)
    # portable toilet: waste tank, latch seam, bowl unit, seat with lid
    with a.at(0, -.165, 0):
        k = a.seg(6, 2); O = lambda q: rrect(.385 - 2 * q, .430 - 2 * q, .055 - q * .6, k)
        a.loft("plastic_grey", [np.c_[O(q), np.full(len(O(0)), z)] for q, z in ((.022, 0), (.010, .010), (.006, .030), (0, .165), (.004, .178), (.010, .182))], crease=45)
        a.loft(W0, [np.c_[O(q), np.full(len(O(0)), z)] for q, z in ((.012, .186), (.004, .190), (.004, .300), (.010, .352), (.016, .364), (.030, .368))], crease=45); a.extrude("rubber_black", O(.014), .181, .187, top=False, bot=False)
        a.loft(W0, [np.c_[rrect(.345 - 2 * q, .372 - 2 * q, .11, k + 2, c=(0, .012)), np.full(4 * (k + 3), z)] for q, z in ((.004, .3685), (0, .372), (0, .380), (.004, .3835))], crease=45); a.loft(W0, [np.c_[rrect(.352 - 2 * q, .380 - 2 * q, .115 - q, k + 2, c=(0, .012)), np.full(4 * (k + 3), z)] for q, z in ((.004, .3862), (0, .390), (0, .400), (.006, .407), (.030, .4095))], crease=45)
        for s in (-1, 1): a.cyl(W0, (s * .075 - .022, -.180, .386), .011, .044, 14, b=.002, axis="x"); a.box("plastic_black", (s * .1905, .04, .160), (.008, .060, .052), .002)
        a.cyl("plastic_black", (.120, -.170, .366), .022, .016, 18, b=.003)
    if a.L == 0:   # paper roll on the post
        a.tube(S, fillet([(x - .012, -.05, .72), (x - .075, -.05, .72), (x - .075, .08, .72)], .01, 3), .004, 8); a.lathe("paper", [(.020, 0), (.054, 0), (.0555, .002), (.0555, .098), (.054, .100), (.020, .100)], 32, (x - .075, -.030, .703), "y", crease=40); a.lathe("cork", [(.020, .100), (.020, 0)], 20, (x - .075, -.030, .703), "y")


WN = "wall plane at y=-{}, faces +y, origin on the floor below; "
ASSETS = [
    dict(id="grab_bar", fn=grab_bar, size=[.62, .08, .07], mount="wall", stretch="w", slice=[.24, None], names=("Wall grab bar", "מאחז קיר"), note=WN.format("0.04") + "bar axis z=0.85"),
    dict(id="shower_tray", fn=shower_tray, size=[1.18, 1.18, .005], stretch="wd", names=("Level shower floor", "רצפת מקלחון"), note="walls at y=-0.59 (drain side) and at one x side; surface 5 mm above the finished floor"),
    dict(id="shower_set", fn=shower_set, size=[.28, .16, 1.34], mount="wall", names=("Shower set", "מערכת מקלחת"), note=WN.format("0.08") + "mixer z=1.05, rail up to 1.99"),
    dict(id="shower_seat", fn=shower_seat, size=[.415, .355, .48], mount="wall", names=("Folding shower seat", "מושב מקלחת מתקפל"), note=WN.format("0.1775") + "opened, seat z=0.48"),
    dict(id="changing_table", fn=changing_table, size=[.90, .11, .56], mount="wall", z0=.80, names=("Baby changing station", "משטח החתלה מתקפל"), note=WN.format("0.055") + "folded, z 0.80-1.36; needs 0.60 clear in front when opened"),
    dict(id="emergency_toilet", fn=emergency_toilet, size=[.90, .90, 2.05], names=("Shelter toilet booth", "תא שירותים לחירום"), note="booth with curtains and a portable toilet facing +y, back (open side) at y=-0.45 against a wall"),
]
