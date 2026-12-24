"""desk_bench, desk_sitstand, desk_exec, desk_return, desk_divider, pedestal. The user sits at -y and looks to +y (rot = 0)."""
from furniture_work_props import *


def top_white(a, W=1.6, D=.8, H=.740, t=.025, holes=()):
    """25 mm board: white laminate face, solid oak lipping all round"""
    r = rrect(W, D, .005 if a.L < 2 else 0, a.q(3, 1, 0)); p = [(.0014, H - t), (0, H - t + .0014), (0, H - .0016), (.0016, H)] if a.L == 0 else [(0, H - t), (0, H - .0016), (.0016, H)] if a.L == 1 else [(0, H - t), (0, H)]
    a.slab(r, p, "wood_oak", top="laminate_white", bottom="laminate_white", holes=holes, hm="plastic_black", grain="x", angle=50)


def flap(a, c, w=.252, d=.092, H=.740):
    """cable flap set flush into the desk top: the pocket is cut by top_white, this adds an aluminium frame and lid + the brush on the user side"""
    x, y = c; e = .0040 if a.L == 0 else .0010; y0, y1 = y - d / 2 + .0160, y + d / 2 - e - .0008
    if a.L == 0: r = rrect(w, d, .006, 3, c); a.loft([np.c_[inset(r, i), np.full(len(r), H + z)] for i, z in ((.0003, -.004), (.0003, .0006), (e, .0006), (e, -.006))], "alu_satin", caps=(False, False), angle=30)
    a.box((x, (y0 + y1) / 2, H - .0040), (w - 2 * e - .0016, y1 - y0, .0043), "alu_satin", r=.0007); a.box((x, y - d / 2 + .0095, H - .0070), (w - 2 * e, .0110, .0055), "plastic_black", r=0)


ENTRY = (0, .297)          # every desk takes the leads in here (brush of the flap or a round grommet)


def grommet(a, c, H, m):
    """round cable outlet: flange, open centre (the pocket under it is cut by the top)"""
    a.lathe([(.0362, -.0080), (.0362, .0001), (.0400, .0001), (.0400, .0010), (.0392, .0016), (.0296, .0016), (.0286, .0008), (.0286, -.0080)] if a.L == 0 else [(.0400, 0), (.0395, .0016), (.0290, .0016), (.0286, -.0080)], m, a.q(32, 12), c=(*c, H), angle=40)


def portal(a, x, H=.707, ys=.285, yf=.352, w=.025, h=.045, m="metal_white"):
    """trestle leg: one bent rectangular tube, feet slightly splayed, on levellers"""
    f = .016; z = H - h / 2
    if a.L == 2: P = np.array([(x, -yf, 0), (x, -ys, z), (x, ys, z), (x, yf, 0)]); a.sweep(P, rrect(h * .9, w * 1.3), m, up=(1, 0, 0), caps=(False, False), angle=20); return
    P = fillet([(x, -yf, f), (x, -ys, z), (x, ys, z), (x, yf, f)], .042, a.q(5, 2)); a.sweep(P, rrect(h, w, .0045, a.q(2, 1)), m, up=(1, 0, 0), angle=50)
    for s in (-1, 1): leveller(a, x, s * yf, f)


def beams(a, L, ys, z0, h=.040, w=.020, m="metal_white"):
    for y in ys:
        a.box((0, y, z0), (L, w, h), m, r=a.q(.0025, .0025, 0))
        if a.L == 0:
            for s in (-1, 1):            # welded end plates with two screws
                a.box((s * (L / 2 - .002), y, z0 - .006), (.004, .058, h + .010), m, r=.001)
                for q in (-1, 1): a.cyl((s * (L / 2 - .004), y + q * .021, z0 + h / 2), .0042, .003 , "steel_brushed", 8, axis="x") if s < 0 else a.cyl((L / 2 - .0075, y + q * .021, z0 + h / 2), .0042, .003, "steel_brushed", 8, axis="x")


@asset("desk_bench", stretch="wd", note="white laminate with oak lipping on a steel trestle; user at -y; desk top z = 0.740; cable flap at |x| < 0.13, y = 0.28..0.38 (keep free), leads enter at (0, 0.297)")
def desk_bench(a):
    H = .740; fl = (0, .330)
    top_white(a, holes=[(rrect(.252, .092, .006, a.q(3, 1), fl), .014, a.q(.0006, 0))] if a.L < 2 else ())
    if a.L < 2: flap(a, fl)
    for x in (-.7635, .7635): portal(a, x)
    beams(a, 1.502, (-.190, .190), .6655)
    if a.L == 0:
        for x in (-.7635, -.25, .25, .7635):
            for y in (-.190, .190): a.cyl((x, y, .7055 if abs(x) < .5 else .7070), .013, .0095 if abs(x) < .5 else .0080, "plastic_black", 12)
    elif a.L == 1: a.box((0, 0, .706), (1.50, .012, .009), "metal_black", r=0)
    cable_tray(a, .2015, .700)
    cable_spine(a, .44, .262, .630)
    if a.L == 0:
        cable(a, [(-.045, .322, .726), (-.05, .318, .700), (-.07, .30, .672), (-.09, .27, .655)]); cable(a, [(.03, .322, .726), (.04, .315, .690), (.02, .29, .668), (-.02, .262, .660)])
        cable(a, [(.40, .262, .640), (.33, .268, .640), (.22, .262, .632), (.10, .262, .640)], .0042)


@asset("desk_sitstand", note="electric sit-stand desk at 0.74; user at -y; desk top z = 0.740; handset under the front edge right of the user; leads enter at (0, 0.297)")
def desk_sitstand(a):
    H = .740; top_white(a, holes=[(circle(.0365, a.q(32, 12), ENTRY), .016, 0)] if a.L < 2 else ())
    if a.L < 2:
        grommet(a, ENTRY, H, "plastic_white")
    xl = .565
    for s in (-1, 1):
        # foot: low cast profile, tapering to both ends
        S = [(-.350, .062, .018), (-.342, .068, .022), (-.200, .076, .029), (-.050, .082, .036), (.090, .082, .036), (.210, .076, .029), (.312, .068, .022), (.320, .062, .018)]; S = S if a.L == 0 else [S[0], S[3], S[4], S[7]]
        a.skin([[(s * xl + px * w, y, .008 + pz * h) for px, pz in ((.5, 0), (.5, .62), (.43, .93), (.36, 1), (-.36, 1), (-.43, .93), (-.5, .62), (-.5, 0))] for y, w, h in S] if a.L < 2 else [[(s * xl + px * .08, y, pz * h) for px, pz in ((.5, 0), (.5, 1), (-.5, 1), (-.5, 0))] for y, h in ((-.35, .024), (.02, .046), (.32, .024))], "metal_white", caps=(True, True), angle=42)
        if a.L < 2:
            for y in (-.325, .295): a.cyl((s * xl, y, 0), .016, .012, "plastic_black", a.q(14, 6))
        # three-stage column
        for (w, d, z0, z1) in ((.080, .050, .040, .585), (.0735, .0435, .580, .632), (.067, .037, .628, .690)) if a.L < 2 else ((.08, .05, .03, .70),):
            a.slab(rrect(d, w, .006 if a.L == 0 else .004, a.q(3, 1, 0), (s * xl, .02)), [(0, z0), (0, z1 - .0015), (.0015, z1)] if a.L == 0 else [(0, z0), (0, z1)], "metal_white", caps=(False, a.L == 0), angle=40)
        a.box((s * xl, .02, .683), (.072, .600, .030), "metal_white", r=a.q(.003, .003, 0))                  # arm under the top
        if a.L == 0:
            a.box((s * (xl + .002), .02, .640), (.092, .115, .043), "plastic_black", r=.006, k=1)               # motor housing
            for y in (-.24, .28): a.cyl((s * xl, y, .6815), .006, .002, "steel_brushed", 10)
    a.box((0, .02, .652), (.72, .030, .030), "metal_white", r=a.q(.002, .002, 0)); a.box((0, .02, .648), (1.06, .042, .038), "metal_white", r=a.q(.002, .002, 0)) if a.L < 2 else None
    if a.L < 2: a.box((-.12, .16, .686), (.290, .090, .029), "plastic_black", r=a.q(.004, .003))              # control box
    cable_tray(a, .2215, .713, .90)
    cable_spine(a, .36, .282, .640)
    # handset
    with a.at((.555, -.372, .7135), rx=-14):
        a.box((0, 0, -.0165), (.124, .052, .0165), "plastic_black", r=a.q(.005, .003, 0), k=a.q(1, 0))
        if a.L == 0:
            with a.face((0, -.0262, -.0085), "-y"): a.box((-.034, -.0045, 0), (.030, .009, .0006), "screen_ui_ink", r=0); [a.cyl((x, 0, 0), .0042, .0012, "plastic_grey", 10) for x in (-.006, .008, .022, .036, .050)]
    if a.L == 0:
        cable(a, [(.555, -.345, .705), (.52, -.20, .708), (.30, .02, .706), (.05, .14, .706)]); cable(a, [(.52, .05, .66), (.40, .13, .690), (.22, .16, .700), (.02, .16, .700)], .0036); cable(a, [(-.52, .05, .66), (-.44, .13, .690), (-.34, .16, .700), (-.26, .16, .700)], .0036)


def top_oak(a, W, D, H, t=.034, holes=(), under=.022, edge=.012):
    """solid-looking oak top with an undercut (knife) edge"""
    r = rrect(W, D, .010 if a.L < 2 else 0, a.q(4, 1, 0)); p = [(under, H - t), (.0010, H - edge - .0012), (0, H - edge), (0, H - .0018), (.0018, H)] if a.L == 0 else [(under, H - t), (0, H - edge), (0, H - .0018), (.0018, H)] if a.L == 1 else [(under, H - t), (0, H - edge), (0, H)]
    a.slab(r, p, "wood_oak", holes=holes, grain="x", angle=28)


def drawers(a, x0, x1, y, zs, m="wood_oak", side="-y", gap=.003, t=.019, grain="x"):
    """row of push-to-open fronts between the heights zs, plane at y"""
    w = x1 - x0 - 2 * gap
    for z0, z1 in zip(zs, zs[1:]):
        h = z1 - z0 - gap; s = -1 if side == "-y" else 1
        with a.face(((x0 + x1) / 2, y, z0 + gap / 2 + h / 2), side): a.slab(rrect(w, h), [(0, -t), (0, -.0012), (.0012, 0)] if a.L < 2 else [(0, -t), (0, 0)], m, caps=(False, True), grain=grain)


@asset("desk_exec", stretch="wd", note="oak executive desk, inset writing pad, drawers towards the user (-y, right side), slatted modesty panel towards the visitors (+y); desk top z = 0.750; leads enter at (0, 0.297)")
def desk_exec(a):
    H = .750; pad = (0, -.165)
    top_oak(a, 1.6, .8, H, holes=[(rrect(.720, .400, .012, a.q(4, 1), pad), .0040, a.q(.0006, 0)), (circle(.0365, a.q(32, 12), ENTRY), .016, 0)] if a.L < 2 else ())
    if a.L < 2: grommet(a, ENTRY, H, "metal_black"); a.lathe([(.0364, -.0158), (0, -.0157)], "plastic_black", a.q(32, 12), c=(*ENTRY, H))
    else: a.flat(rrect(.720, .400, c=pad), "leather_black", H + .0008)
    if a.L < 2: a.slab(rrect(.7176, .3976, .0110, a.q(4, 1), pad), [(0, H - .0038), (0, H - .0012), (.0009, H - .0004)], "leather_black", caps=(False, True))
    # left: steel loop leg
    x = -.700; Y, zt = .315, H - .034
    if a.L < 2:
        P = np.array([(x, y, z) for y, z in rrect(2 * Y, zt - .0175, .030, a.q(5, 2), (0, .0115 + (zt - .0175) / 2))]); a.sweep(P, rrect(.012, .060, .002, 1), "metal_black", up=(1, 0, 0), closed=True, angle=50)
        for y in (-.24, .24): a.box((x, y, 0), (.045, .030, .0058), "plastic_black", r=.001)
    else:
        for y in (-Y, Y): a.box((x, y, 0), (.06, .012, zt), "metal_black", r=0)
        a.box((x, 0, 0), (.06, 2 * Y, .012), "metal_black", r=0)
    # right: drawer pedestal, floating 14 mm below the top
    x0, x1, yf, yb, z0, z1 = .330, .755, -.330, .300, .045, .700
    a.box(((x0 + x1) / 2, (yf + yb) / 2 + .012, 0), (x1 - x0 - .05, yb - yf - .06, z0 + .002), "metal_black", r=0)
    a.box(((x0 + x1) / 2, (yf + yb) / 2, z1 - .002), (x1 - x0 - .08, yb - yf - .08, .020), "metal_black", r=0)
    if a.L < 2:
        for xx in (x0 + .0095, x1 - .0095): a.box((xx, (yf + yb) / 2, z0), (.019, yb - yf, z1 - z0), "wood_oak", r=.0012, grain="z")
        a.box(((x0 + x1) / 2, (yf + yb) / 2, z1 - .019), (x1 - x0 - .038, yb - yf, .019), "wood_oak", r=.0010, grain="x"); a.box(((x0 + x1) / 2, yb - .0095, z0), (x1 - x0 - .038, .017, z1 - z0 - .019), "wood_oak", r=.0010, grain="z")
        a.box(((x0 + x1) / 2, yf + .040, z0), (x1 - x0 - .038, .034, z1 - z0 - .019), "metal_black", r=0)           # dark reveal behind the fronts
        zs = [z0, z0 + .300, z0 + .468, z1 - .019]; drawers(a, x0 + .019, x1 - .019, yf + .0015, zs)
        for z in zs[1:]:                                        # slim bar pulls let into the upper edge
            a.box(((x0 + x1) / 2, yf - .0075, z - .0215), (.150, .0080, .0080), "metal_black", r=.0018)
            for s in (-1, 1): a.box(((x0 + x1) / 2 + s * .062, yf - .0020, z - .0208), (.008, .0110, .0066), "metal_black", r=0)
        with a.at(((x1 - .048), yf + .0016, z1 - .040), rz=180): lock(a, (0, 0, 0))
    else: a.box(((x0 + x1) / 2, (yf + yb) / 2, z0), (x1 - x0, yb - yf, z1 - z0), "wood_oak", r=0, grain="z")
    # modesty panel: vertical oak slats on a dark board
    ym, zb, zh, xa, xb = .262, .270, .425, x + .012, x0
    a.box(((xa + xb) / 2, ym - .010, zb), (xb - xa, .010, zh), "metal_black", r=0)
    n = a.q(27, 27, 0); p = (xb - xa) / max(n, 1)
    if a.L == 0: t = a.box((0, 0, 0), (p - .012, .016, zh + .006), "wood_oak", r=.0018, grain="z", ret=True)
    for i in range(n):
        with a.at((xa + (i + .5) * p, ym + .0032, zb - .003)):
            if a.L == 0: a.add(t["V"], t["F"], "wood_oak", t["uv"] + (i * .137 % 1, i * .311 % 1), t["N"])
            else: a.slab(rrect(p - .012, .016), [(0, 0), (0, zh + .006)], "wood_oak", caps=(False, False), grain="z")
    if a.L == 2: a.brick((xa, ym - .009, zb), (xb, ym + .011, zb + zh), front=("wood_oak", (.66, .66, .66)), top="wood_oak", left="wood_oak")
    a.box(((x + x1) / 2 - .03, .12, H - .034 - .014), (x1 - x - .10, .040, .014), "metal_black", r=0)               # stiffener


@asset("desk_return", stretch="wd", note="side return / credenza next to desk_exec; drawers and open niche towards the user (-y), back panel finished; desk top z = 0.740")
def desk_return(a):
    H, W, D = .740, 1.0, .45; top_oak(a, W, D, H, .030, under=.018, edge=.012); z0, z1 = .110, .698; x0, xm, x1, yf, yb = -.480, .035, .480, -.200, .205; t = .019
    a.box(((x0 + x1) / 2, (yf + yb) / 2, z1 - .002), (x1 - x0 - .06, yb - yf - .06, .016), "metal_black", r=0)       # shadow gap
    # steel base
    if a.L < 2:
        q = rrect(.024, .024, .003, a.q(2, 1))
        for y in (yf + .020, yb - .020): a.sweep(fillet([(x0 + .045, y, .006), (x0 + .045, y, z0 - .012), (x1 - .045, y, z0 - .012), (x1 - .045, y, .006)], .018, a.q(4, 1)), q, "metal_black", up=(0, 1, 0), angle=50)
        for xx in (x0 + .045, x1 - .045): a.box((xx, (yf + yb) / 2, z0 - .024), (.024, yb - yf - .04, .024), "metal_black", r=.002); [a.cyl((xx, y, 0), .011, .007, "plastic_black", a.q(12, 6)) for y in (yf + .020, yb - .020)]
    else: [a.box((xx, (yf + yb) / 2, 0), (.024, yb - yf - .04, z0), "metal_black", r=0) for xx in (x0 + .045, x1 - .045)]
    if a.L == 2:            # closed drawer block, niche as a shell, one even sheet at the back
        L = "laminate_white"; a.brick((x0, yf, z0), (xm, yb, z1), back=L, left=L, right=L, bottom=L); a.brick((x1 - t, yf, z0), (x1, yb, z1), back=L, left=L, right=L); a.brick((xm, yf, z1 - t), (x1 - t, yb, z1), back=L, bottom=L)
        a.brick((xm, yf, z0), (x1 - t, yb, z0 + t), back=L, top=L, bottom=L); a.brick((xm, yb - .008, z0), (x1, yb, z1), back=L); a.brick((x0, yf, z0), (x1, yb, z1), front=L, top=L)
    w = lambda *s, **k: a.box(*s, "laminate_white", r=a.q(.0012, .0010, 0), **k)
    if a.L < 2:
        for x in (x0 + t / 2, x1 - t / 2): w((x, (yf + yb) / 2, z0), (t, yb - yf, z1 - z0))
        for z in (z0, z1 - t): w(((x0 + x1) / 2, (yf + yb) / 2, z), (x1 - x0 - 2 * t, yb - yf, t))
        w(((x0 + x1) / 2, yb - .006, z0 + .0005), (x1 - x0 - 2 * t, .010, z1 - z0 - .001))
        w((xm, (yf + yb) / 2, z0 + t), (t, yb - yf - .004, z1 - z0 - 2 * t)); a.box(((x0 + xm) / 2, yf + .040, z0 + t), (xm - x0 - .03, .030, z1 - z0 - 2 * t), "metal_black", r=0)
        zs = [z0, z0 + .295, z1]; drawers(a, x0 - .0015, xm + .0095, yf - .0015, zs, "laminate_white")
        for z in zs[1:]: a.box(((x0 + xm) / 2, yf - .0105, z - .030), (.150, .0080, .0080), "metal_black", r=.0018); [a.box(((x0 + xm) / 2 + s * .062, yf - .0045, z - .0292), (.008, .0110, .0066), "metal_black", r=0) for s in (-1, 1)]
    a.box(((xm + x1) / 2 + .002, (yf + yb) / 2 + .010, .408), (x1 - xm - .032 if a.L < 2 else x1 - xm - .02, yb - yf - .034, .018), "wood_oak", r=a.q(.001, 0, 0), grain="x")       # shelf
    # binders and a letter tray in the niche; spines look to the user
    with a.at((0, yf + .030, z0 + t), rz=180):
        for i, (tn, dx) in enumerate((("#2d3a48", 0), ("#2d3a48", .079), ("#c9c2b4", .158))): binder(a, -(x1 - t - .010) + dx, tn, h=.268 if a.L < 9 else .3, d=.26)
    if a.L < 2:
        with a.at(((xm + x1) / 2 + .02, .015, .4262)):
            for i in range(a.q(3, 1)): book_flat(a, .300, .215, (.022, .028, .018)[i] if a.L == 0 else .066, ("#d8d3c8", "#54665a", "#b0654a")[i], rz=180 + (4, -3, 7)[i], z=(0, .0222, .0504)[i])


@asset("desk_divider", stretch="w", note="felt desk screen; z = 0 is the desk top, stands on two flat steel brackets (place it on the rear edge or on the seam of two benches)")
def desk_divider(a):
    W, z0, z1, t = 1.596, .012, .450, .028; h = z1 - z0; r = rrect(W, h, .045, a.q(7, 3, 1))
    with a.face((0, -t / 2, z0 + h / 2), "-y"):
        P = [(.0075, -t), (.0020, -t + .0022), (0, -t + .0075), (0, -.0075), (.0020, -.0022), (.0075, 0)] if a.L == 0 else [(.006, -t), (0, -t + .006), (0, -.006), (.006, 0)] if a.L == 1 else [(0, -t), (0, 0)]
        if a.L == 0: P[3:3] = [(0, -t / 2 - .0022), (.0016, -t / 2 - .0008), (.0016, -t / 2 + .0008), (0, -t / 2 + .0022)]       # closing seam around the edge
        a.slab(r, P, "acoustic_felt", grain="y", angle=60)
    for s in (-1, 1):
        x = s * .56; a.box((x, 0, 0), (.075, .100, .0030), "metal_white", r=a.q(.0010, 0, 0))
        for q in (-1, 1): a.box((x, q * (t / 2 + .0016), .002), (.060, .0030, .074), "metal_white", r=a.q(.0010, 0, 0))
        if a.L == 0: a.lathe([(.0062, 0), (.0066, .0012), (.0050, .0036), (0, .0040)], "steel_brushed", 12, c=(x, t / 2 + .0030, .052), axis="y"); a.cyl((x, -t / 2 - .0062, .052), .0060, .0034, "steel_brushed", 12, axis="y"); [a.cyl((x + u * .026, v * .040, .0028), .0038, .0010, "steel_brushed", 8) for u in (-1, 1) for v in (-1, 1)]


@asset("pedestal", note="mobile pedestal with seat pad; drawers open towards +y (turn by 180 to use it under a desk)")
def pedestal(a):
    W, D, zb, zt = .420, .545, .048, .535; yf = D / 2; t = .016
    # castors
    for sx in (-1, 1):
        for sy in (-1, 1):
            x, y = sx * .165, sy * .220
            if a.L == 0:
                with a.at((x, y, 0), rz=(25, 160, 80, 300)[(sx > 0) * 2 + (sy > 0)]):
                    a.lathe([(0, -.0130), (.0170, -.0130), (.0200, -.0100), (.0200, .0100), (.0170, .0130), (0, .0130)], "plastic_black", 14, axis="y", c=(-.010, 0, .020), angle=35)
                    a.box((-.004, 0, .026), (.030, .034, .016), "plastic_black", r=.004); a.cyl((0, 0, .040), .0080, .010, "steel_brushed", 10, caps=(False, False))
            else: a.box((x, y, 0), (.040, .026, zb + .002), "plastic_black", r=0)
    body = lambda *s, **k: a.box(*s, "metal_white", r=a.q(.0018, .0012, 0), **k)
    if a.L < 2:
        for s in (-1, 1): body((s * (W / 2 - t / 2), 0, zb), (t, D, zt - zb))
        body((0, 0, zt - t), (W - 2 * t + .001, D, t)); body((0, 0, zb), (W - 2 * t + .001, D, t)); body((0, -D / 2 + .006, zb + .001), (W - 2 * t + .001, .010, zt - zb - .002))
        a.box((0, yf - .046, zb + .010), (W - .030, .040, zt - zb - .020), "plastic_black", r=0)
        x0, x1 = -W / 2 + t, W / 2 - t; zs = [zb + t, zb + t + .268, zb + t + .268 + .092, zt - t - .001]; grip = .017
        for z0, z1 in zip(zs, zs[1:]):       # fronts with a full-width finger rail under the upper edge
            with a.face((0, yf - .0015, (z0 + z1 - grip) / 2), "+y"): a.slab(rrect(x1 - x0 - .005, z1 - z0 - grip - .001, .0016, a.q(2, 0)), [(0, -.018), (0, -.0014), (.0014, 0)], "metal_white", caps=(True, True))
            a.grid([[(x, yf - .0170 + q, z1 - grip - .0010 + p) for q, p in (((.0135, .0002), (.0100, .0080), (.0030, .0105), (0, .0105)) if a.L == 0 else ((.0140, 0), (0, .0110)))] for x in (x0 + .003, x1 - .003)], "metal_white", thick=.0012 if a.L == 0 else 0, flip=a.L == 1, angle=40)
        lock(a, (x1 - .030, yf - .0015, (zs[2] + zs[3] - grip) / 2 + .006))
    else: body((0, 0, zb), (W, D, zt - zb))
    # seat pad
    r = rrect(W - .004, D - .004, .022, a.q(5, 2, 1)); P = [(.0060, zt - .001), (.0010, zt + .0040), (0, zt + .0120), (0, zt + .0260), (.0035, zt + .0370), (.0120, zt + .0435), (.0300, zt + .0460), (.0900, zt + .0480)] if a.L == 0 else [(.003, zt), (0, zt + .010), (0, zt + .028), (.012, zt + .0435), (.060, zt + .0475)] if a.L == 1 else [(0, zt), (0, zt + .034), (.02, zt + .047)]
    if a.L == 0: P[4:4] = [(.0003, zt + .0285), (.0022, zt + .0296), (.0008, zt + .0310)]
    if a.L == 2: a.slab(r, P, "fabric_b", angle=60, caps=(False, True)); return
    k = a.q(6, 2); L = np.array([np.c_[inset(r, i) if i else r, np.full(len(r), z)] for i, z in P[k:]]); a.slab(r, P[:k + 1], "fabric_b", angle=60, caps=(False, False)); a.loft(L, "fabric_b", caps=(False, True), angle=60, uv=unroll(L, r, a.q(2, 1)))      # border + top panel meet in the seam; flat from the ring behind the rounding


if __name__ == "__main__": run()
