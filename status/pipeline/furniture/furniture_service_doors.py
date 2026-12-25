"""Doors of the service group. All doors: origin = centre of the wall opening at finished floor, y = 0 = wall centre line,
hinge at -x, leaf opens towards +y, drawn closed. w, h = opening to cut in the wall, t = wall thickness; architraves lap the wall."""
from furniture_service_kit import *
from furniture_service_parts import *

LP = .012          # architrave thickness in front of the wall face
DARK = "steel_painted_dark"


def wrap_frame(a, w, h, t, mat, A=.042, f=.030, s=.046, reb=.048, r=.002, gasket=True, lp=LP):
    """pressed steel frame around the wall end; A = lap on the wall, f = face inside the opening, s = stop, reb = rebate for the leaf (+y side). Returns y of the front face."""
    yF, yB = t / 2 + lp, -t / 2 - lp; n = (2, 1, 0)[a.L] if a.L < 2 else 0
    p = [(-A, t / 2), (0, t / 2), (0, -t / 2), (-A, -t / 2), (-A, yB), (s, yB), (s, yF - reb), (f, yF - reb), (f, yF), (-A, yF)]
    if not A: p = [(0, yF), (0, yB), (s, yB), (s, yF - reb), (f, yF - reb), (f, yF)]      # between the posts of a glazed partition: no lap
    a.sweep(mat, round2(p, r, 1 if n else 0, keep=(0, 1, 2, 3, 7) if A else (0, 1, 4)), door_path(w, h))
    if gasket and a.L == 0:
        g = yF - reb; a.sweep("rubber_black", [(s - .0085, g - .001), (s + .0012, g - .001), (s + .0012, g + .0022), (s - .0085, g + .0022)], door_path(w, h, .006), crease=30); tie(a, "rubber_black", (s - .0085 - w / 2, g - .001, h - s + .0085), (w, h, t), min(-t / 2 + .015, g - .006))
    return yF


def leaf_box(w, h, f, gap=.0035, floor=.007):
    return -w / 2 + f + gap, w / 2 - f - gap, floor, h - f - gap


def door_office(a, w=.95, h=2.12, t=.10, closer_=False, reader=False, tall_pull=False):
    f, lt = .030, .044; yF = wrap_frame(a, w, h, t, DARK, f=f); x0, x1, z0, z1 = leaf_box(w, h, f); y1 = yF - .0015; yc = y1 - lt / 2
    e = .003 if a.L == 0 else 0
    a.box("door_wood", ((x0 + x1) / 2, yc, z0), (x1 - x0 - 2 * e, lt, z1 - z0), .001, grain="z")
    if a.L == 0:
        for x in (x0 + e / 2, x1 - e / 2): a.box("alu_silver", (x, yc, z0), (e, lt + .0008, z1 - z0), .0005)
        a.box("rubber_black", ((x0 + x1) / 2, yc, z0 - .004), (x1 - x0 - .02, .012, .006), 0)   # drop seal
    xl = x1 - .062
    if tall_pull: pull(a, xl + .012, y1, .72, 1.32, 1, r=.011); lever(a, xl, y1 - lt, 1.03, -1, -1); a.L < 2 and side_cyl(a, xl + .012, y1, .60)
    else:
        for sd, y in ((1, y1), (-1, y1 - lt)): lever(a, xl, y, 1.03, sd, -1)
    for z in ((.23, 1.06, h - .26) if h < 2.2 else (.23, .85, 1.5, h - .26)): hinge(a, x0 - .0018, yF + .0035, z)
    if closer_: closer(a, x0, y1, yF, z1, 1, 1, wht=(w, h, t))
    if reader:  # access reader on the wall next to the lock side
        with a.at(w / 2 + .14, t / 2, 1.08):
            a.box("plastic_black", (0, .009, 0), (.052, .018, .115), .006, n=3)
            if a.L == 1: a.push(0, .018, .0934); flat(a, "led_status_green", rrect(.018, .0028), .002, lod=1); a.pop()
            if a.L == 0: a.box("led_status_green", (0, .0182, .092), (.018, .0012, .0028), 0); a.lathe("metal_black", [(.013, 0), (.013, .0008), (.0115, .0008), (.0115, 0)], 24, (0, .018, .045), "y", exact=True)


def side_cyl(a, x, y, z):
    with a.at(x, y, z): euro_cylinder(a)


def door_glass(a, w=.95, h=2.35, t=.08):
    """slim aluminium framed glass leaf for glazed partitions"""
    f, lt = .024, .040; thin = t < .065; yF = wrap_frame(a, w, h, t, "alu_dark", A=0 if thin else .022, f=f, s=.036, reb=.044, r=.0015, lp=.002 if thin else .008); x0, x1, z0, z1 = leaf_box(w, h, f); y1 = yF - .001; yc = y1 - lt / 2
    st, br = .048, .085
    if a.L == 2:
        for x in (x0 + st / 2, x1 - st / 2): a.box("alu_dark", (x, yc, z0), (st, lt, z1 - z0), 0)
        a.box("alu_dark", (0, yc, z0), (x1 - x0 - 2 * st, lt, br), 0, skip="xX"); a.box("alu_dark", (0, yc, z1 - st), (x1 - x0 - 2 * st, lt, st), 0, skip="xX")
    else:
        b = .0012
        for x in (x0 + st / 2, x1 - st / 2): a.box("alu_dark", (x, yc, z0), (st, lt, z1 - z0), b)
        for z, q in ((z0, br), (z1 - st, st)): a.box("alu_dark", (0, yc, z), (x1 - x0 - 2 * st - .0006, lt - .0006, q), b, sharp="xX")
        if a.L == 0:   # glazing gaskets
            for sd in (1, -1): a.sweep("rubber_black", [(0, -.0015), (.0045, -.0015), (.0025, .0025), (0, .0025)] if sd > 0 else [(0, -.0025), (.0025, -.0025), (.0045, .0015), (0, .0015)], rect_path(x0 + st, x1 - st, z0 + br, z1 - st, yc + sd * .0075), closed=True, crease=30)
            a.box("rubber_black", (0, yc, z0 - .004), (x1 - x0 - .034, .010, .006), 0)
    gx0, gx1, gz0, gz1 = x0 + st - .004, x1 - st + .004, z0 + br - .004, z1 - st + .004
    a.pane("glass_door", gx0, gx1, gz0, gz1, yc, kind=5)
    if a.L < 2:   # manifestation dots, both faces
        n = 14
        for z in (.98, 1.48):
            for i in range(n):
                x = lerp(gx0 + .035, gx1 - .035, (i + .5) / n)
                for sd in (1, -1):
                    with side_frame(a, x, yc + sd * .0022, z, sd): a.quad("label_white", [(.006, 0, -.006), (-.006, 0, -.006), (-.006, 0, .006), (.006, 0, .006)])
    for sd, y in ((1, y1), (-1, y1 - lt)): lever(a, x1 - st / 2, y, 1.03, sd, -1, L=.118, plate=(.034, .225, -.040))
    for z in (.24, h / 2, h - .27): hinge(a, x0 - .0018, yF + .003, z, .095, .007, "alu_dark" if a.L else "metal_black")


def door_double(a, w=1.7, h=2.3, t=.10):
    """glazed double door (lift lobby / corridor smoke door)"""
    f, lt = .032, .050; yF = wrap_frame(a, w, h, t, DARK, A=.045 if t > .065 else 0, f=f, s=.050, reb=.054); x0, x1, z0, z1 = leaf_box(w, h, f); y1 = yF - .0015; yc = y1 - lt / 2; g = .002
    st, tr, br = .105, .110, .245
    for sd, (l, r) in ((-1, (x0, -g)), (1, (g, x1))):
        c, W = (l + r) / 2, r - l; b = .0015 if a.L == 0 else 0
        for x in (l + st / 2, r - st / 2): a.box(DARK, (x, yc, z0), (st, lt, z1 - z0), b)
        for z, q in ((z0, br), (z1 - tr, tr)): a.box(DARK, (c, yc, z), (W - 2 * st - .0006, lt - .0006, q), b, sharp="xX", skip="xX" if a.L else "")
        X0, X1, Z0, Z1 = l + st, r - st, z0 + br, z1 - tr
        if a.L < 2:    # glazing beads
            for q in (1, -1):
                pr = [(0, 0), (.014, 0), (.014, .010), (.010, .014), (0, .014)]; a.sweep(DARK, [(u, q * (v + .0055)) for u, v in pr], rect_path(X0, X1, Z0, Z1, yc), closed=True, crease=30)
        a.pane("glass_door", X0 + .001, X1 - .001, Z0 + .001, Z1 - .001, yc, kind=5, rnd=.3 + .2 * sd)
        m = sd * -1; xl = (r if sd < 0 else l) + sd * st * .5   # meeting stile
        pull(a, xl, y1, .78, 1.38, 1, r=.0125, off=.06); pull(a, xl, y1 - lt, .78, 1.38, -1, r=.0125, off=.06)
        if a.L < 2:
            for q, y in ((1, y1), (-1, y1 - lt)):
                with side_frame(a, c, y, z0 + .012, q): a.box(STEEL, (0, .0007, 0), (W - .02, .0014, .2), .0006 if a.L == 0 else 0)
            for z in (.23, 1.1, h - .28): hinge(a, (x0 - .0018) if sd < 0 else (x1 + .0018), yF + .004, z, .12, .0085)
            if a.L == 0:
                side = [(xl, y1, .62, 1)] if sd > 0 else []
                for x, y, z, q in side: side_cyl(a, x, y, z)
                a.box("rubber_black", (c, yc, z0 - .004), (W - .02, .012, .006), 0)
        else:
            for q, y in ((1, y1), (-1, y1 - lt)): patch(a, STEEL, c, y, z0 + .112, W - .02, .2, q)
        closer(a, x0 if sd < 0 else x1, y1, yF, z1, 1, -sd, wht=(w, h, t))
    if a.L == 0: a.box("rubber_black", (0, yc, z0), (.0045, .012, z1 - z0), 0)   # brush seal in the meeting gap


def door_steel(a, w=1.0, h=2.12, t=.20, mat="door_steel"):
    """steel fire door: lipped 62 mm leaf, panic bar on the push side (-y), closer and lever on the pull side (+y)"""
    f, lt, lip = .034, .060, .0035; yF = wrap_frame(a, w, h, t, mat, A=.045, f=f, s=.052, reb=.066, r=.0025); x0, x1, z0, z1 = leaf_box(w, h, f, .005, .008); y1 = yF + .0005
    a.box(mat, ((x0 + x1) / 2, y1 - lt / 2, z0), (x1 - x0, lt, z1 - z0), .002)
    a.box(mat, ((x0 + x1) / 2, y1 + lip / 2 + .0002, z0), (x1 - x0 + .034, lip, z1 - z0 + .017), .0015 if a.L == 0 else 0)  # overlapping edge
    yo = y1 + lip + .0002; yi = y1 - lt; xl = x1 - .066
    lever(a, xl, yo, 1.03, 1, -1, plate=(.040, .24, -.040))
    # panic device
    L = x1 - x0 - .13
    if a.L == 2:
        xm = (x0 + x1) / 2; a.box("alu_silver", (xm, yi - .030, .970), (L + .090, .06, .06), 0); patch(a, "metal_black", xm - .05, yi - .060, 1.0, L - .20, .038, -1)
        for q in (-1, 1): patch(a, "metal_black", xm + q * (L / 2 + .022), yi - .060, 1.0, .046, .060, -1)
        patch(a, STEEL, xm, yi, z0 + .124, x1 - x0 - .12, .22, -1)                                     # kick plate; hinge plates on the pull side
        for z in (.22, 1.08, h - .27): patch(a, STEEL, x0 + .020, yo, z, .074, .15)
    else:
        with a.at((x0 + x1) / 2, yi, 1.0, rz=180):
            c = a.seg(5, 2); a.extrude_x("alu_silver", round2([(0, -.031), (.034, -.031), (.040, -.024), (.040, .024), (.034, .031), (0, .031)], .003, 1 if a.L else 2), -L / 2, L / 2)
            a.extrude_x("metal_black", round2([(.036, -.021), (.058, -.017), (.062, -.010), (.062, .010), (.058, .017), (.036, .021)], .003, 1 if a.L else 2), -L / 2 + .15, L / 2 - .05)
            for q in (-1, 1): a.box("metal_black", (q * (L / 2 + .022), .033, -.036), (.046, .066, .072), .006)
            if a.L == 0:
                for q in (-1, 1): a.screw((q * (L / 2 + .022), .066, .018)); a.screw((q * (L / 2 + .022), .066, -.018))
                a.box("sign_exit_green", (-.02, .0628, -.009), (.17, .0016, .018), 0)
            else: patch(a, "sign_exit_green", -.02, .062, 0, .17, .018)
    if a.L < 2:
        for z in (.22, 1.08, h - .27):
            hinge(a, x0 - .012, yo + .007, z, .16, .0105, STEEL, 3); a.box(STEEL, (x0 + .026, yo + .0015, z - .075), (.062, .003, .15), .001)
            if a.L == 0:
                for dz in (-.05, 0, .05): a.screw((x0 + .034 + .008 * (abs(dz) > .01), yo + .003, z + dz), .005)
        a.box(STEEL, ((x0 + x1) / 2, yi - .0007, z0 + .014), (x1 - x0 - .12, .0014, .22), .0006 if a.L == 0 else 0)
    closer(a, x0, yo, yF, z1 - .004, 1, 1, zrail=z1 + .026, wht=(w, h, t))
    fire_disc(a, 0.0, yo, 1.55)       # "keep shut", approval plate
    if a.L == 1: patch(a, "alu_silver", x0 + .10, yo, h - .482, .052, .076)
    if a.L == 0:
        a.box("alu_silver", (x0 + .10, yo + .0006, h - .52), (.052, .0012, .076), 0)
        a.box("rubber_black", ((x0 + x1) / 2, y1 - lt / 2, z0 - .005), (x1 - x0 - .02, .014, .007), 0)


def fire_disc(a, x, y, z, r=.04):
    """blue mandatory disc: white closed-door symbol"""
    if a.L:
        with a.at(x, y, z): flat(a, "sign_blue", circle(r, 16 if a.L == 1 else 6), .002, lod=2); flat(a, "label_white", rrect(.026, .042), .0036, lod=1); flat(a, "sign_blue", rrect(.020, .036), .0052, lod=1)
        return
    a.cyl("sign_blue", (x, y, z), r, .0014, 40, axis="y", exact=True)
    with a.at(x, y + .0014, z):
        a.box("label_white", (0, .0006, -.021), (.026, .0012, .042), 0, skip="y"); a.box("sign_blue", (0, .0014, -.0185), (.020, .0008, .036), 0, skip="y"); a.cyl("label_white", (.0055, .0018, -.001), .0021, .0006, 10, axis="y", exact=True)


def door_shelter(a, w=.91, h=2.05, t=.25):
    """floor shelter (mamak) blast door: cast-in steel frame lining the opening, the leaf overlaps it by 38 mm on the outside (+y = corridor), two-point lever on both faces"""
    M = "door_white"; lp = .010; yF = t / 2 + lp; f, sx, FL = -.038, .008, .072     # leaf edge (outside the opening), lining thickness, flange on the wall
    n = 0 if a.L == 2 else 1
    p = [(-FL, t / 2), (0, t / 2), (0, -t / 2), (-.035, -t / 2), (-.035, -yF), (sx, -yF), (sx, yF), (-FL, yF)]
    a.sweep(M, round2(p, .003, n, keep=(0, 1, 2, 3)), door_path(w, h)); hw, hh = w / 2 - f, h - f          # leaf outline
    z0, lt = .014, .040; yb = yF + .004; yf = yb + lt
    # leaf: outer plate with a wide soft edge, inner body entering the frame, pressed perimeter line
    ring = rrect(2 * hw, hh - z0, .012, a.seg(4, 2), c=(0, (hh + z0) / 2))
    a.extrude_y(M, ring, yb, yf, b=.006, b_bot=.006, n=3 if a.L == 0 else 1)
    ix, iz = w / 2 - sx - .006, h - sx - .006; a.box(M, (0, yF - .024 / 2 + .002, z0 + .010), (2 * ix, .030, iz - z0 - .010), .002)
    if a.L == 0:
        a.sweep("rubber_black", [(0, 0), (.014, 0), (.014, .0045), (0, .0045)], [(-hw + .012, yF - .0004, z0 + .01), (-hw + .012, yF - .0004, hh - .012), (hw - .012, yF - .0004, hh - .012), (hw - .012, yF - .0004, z0 + .01)], closed=True, crease=30)
    if a.L < 2:     # pressed bead on the outer face
        a.sweep(M, [(0, -.001), (.012, -.001), (.0095, .0026), (.0025, .0026)], rect_path(-hw + .055, hw - .055, z0 + .060, hh - .055, yf), closed=True, crease=30)
    # threshold
    a.box(STEEL, (0, 0, 0), (w, 2 * yF - .004, .012), .003, skip="z", grain="x")
    # hinges: welded lugs + heavy barrels
    if a.L < 2:
        for z in (.30, h - .34):
            x = -hw - .013; a.box(M, (-hw + .030, yf + .003, z - .055), (.060, .010, .110), .002); a.box(M, (x - .006, yF + .006, z - .075), (.030, .014, .150), .002)
            k = 3 if a.L == 0 else 1
            for i in range(k): a.cyl(M if i % 2 == 0 or k == 1 else STEEL, (x, yf - .006, z - .075 + .15 * i / k + .0008), .0145, .15 / k - .0016, 20, b=.0015)
            if a.L == 0: a.cyl(STEEL, (x, yf - .006, z + .0752), .008, .006, 14, b=.0015); a.box(M, (x + .012, yf - .003, z - .055), (.026, .012, .110), .002)
    # blast levers, both faces (closed = horizontal, pointing to the hinge)
    xl, zl = hw - .140, 1.02; yi = yF - .024 / 2 + .002 - .015
    for sd, y in ((1, yf), (-1, yi)):
        tq = -1 * sd
        with side_frame(a, xl, y, zl, sd):
            if a.L == 2: a.box("metal_black", (tq * .180, .043, -.014), (.120, .028, .028), 0); a.box(STEEL, (tq * .065, .036, -.009), (.115, .018, .018), 0); flat(a, STEEL, circle(.044, 6), .010, lod=2); continue
            a.cyl(STEEL, (0, 0, 0), .044, .010, 32, b=.002, axis="y"); a.cyl(STEEL, (0, .010, 0), .021, .024, 24, b=.003, axis="y")
            a.tube(STEEL, fillet([(0, .030, 0), (tq * .035, .040, 0), (tq * .235, .046, 0)], .02, 3 if a.L == 0 else 1), .0095, 14, caps="round"); a.lathe("metal_black", [(0, 0), (.011, 0), (.0135, .004), (.0145, .03), (.0145, .095), (.0125, .112), (.008, .118), (0, .118)], 20, (tq * .122, .0427, 0), "x" if tq > 0 else "-x", crease=45)
            if a.L < 2:  # open / closed scale
                for a0, a1, m in ((8, 82, "sign_exit_green"), (98, 172, "door_red")):
                    q = [(cos(rad(t_)), sin(rad(t_))) for t_ in np.linspace(a0, a1, 10 if a.L == 0 else 4)]; flat(a, m, [(c * .068, s * .068) for c, s in q] + [(c * .054, s * .054) for c, s in q[::-1]], .0012 if a.L == 0 else .002, lod=1)
                for i in range(4): th = rad(45 + 90 * i); a.screw((.034 * cos(th), .010, .034 * sin(th)), .0042)
            # everyday lever below
        lever(a, xl, y, .80, sd, -1, cyl=True, L=.115)
    if a.L == 2: patch(a, "sign_exit_green", -.03, yf, 1.52, .30, .15); patch(a, "label_white", -.03, yf + .002, 1.549, .17, .017)
    else:
        with a.at(-.03, yf, 1.52):   # sign plate
            a.extrude_y("sign_exit_green", rrect(.30, .15, .008, a.seg(4, 2)), 0, .0018, top=False); flat(a, "label_white", rrect(.284, .134, .005, 3), .0024, [rrect(.278, .128, .004, 3)[::-1]])
            text(a, "label_white", "מרחב מוגן", .034, 0, .012, .0024, lod=1); text(a, "label_white", "PROTECTED SPACE", .0155, 0, -.032, .0024)
    if a.L == 0:
        with a.at(-hw + .10, yf, .74): a.box("alu_silver", (0, .0007, 0), (.075, .0014, .050), 0, skip="y"); [flat(a, "panel_dark", [(-.03, .036 - i * .009), (.03 - .012 * (i % 2), .036 - i * .009), (.03 - .012 * (i % 2), .039 - i * .009), (-.03, .039 - i * .009)], .0020) for i in range(4)]


def elevator_door(a, w=1.50, h=2.30, t=.25, digit="0", arrow=0, indicator=True):
    """two-panel centre-opening landing door in a steel lined reveal, landing side = +y"""
    A, lp, li = .036, .014, .014; yF = t / 2 + lp; yR = -t / 2 - .004; F, D = "steel_brushed", "elevator_steel"; n = 0 if a.L == 2 else 1
    a.sweep(F, round2([(-A, t / 2), (0, t / 2), (0, yR), (li, yR), (li, yF), (-A, yF)], .002, n, keep=(0, 1, 2, 3)), door_path(w, h))
    yd = yR - .010; th = .032; W = w - 2 * li
    for sd in (-1, 1):
        x0, x1 = (-W / 2 - .02, -.0012) if sd < 0 else (.0012, W / 2 + .02); a.box(D, ((x0 + x1) / 2, yd - th / 2, .006), (x1 - x0, th, h + .010), .0018, n=2, skip="Zy" if a.L else "Z")
    a.box("metal_black", (0, yd - th - .0035, 0), (w + .05, .006, h + .03), 0, skip="yz")
    # landing sill with running grooves, reveal floor
    a.box(F, (0, (yF + yd + .014) / 2, 0), (W, yF - yd - .014, .003), .001 if a.L == 0 else 0, skip="z", grain="x")
    if a.L < 2:
        g = [(0, 0)]; y = 0.0
        for q in range(3): g += [(y + .010, 0), (y + .010, -.006), (y + .015, -.006), (y + .015, 0)] if a.L == 0 else []; y += .015
        prof = [(yd + .013 - u, .0042 + v) for u, v in g + [(.050, 0), (.050, -.010), (0, -.010)]]; a.extrude_x("alu_silver", prof, -w / 2, w / 2, crease=20)
    if a.L == 0: a.box("steel_dark_mirror", (0, yd + .004, h - li - .010), (W - .004, .008, .010), 0)   # head track shadow
    if indicator:
        with a.at(0, t / 2, h + .20):
            if a.L == 2: a.box("screen_off", (0, .010, -.045), (.21, .020, .09), 0); seg7(a, "led_status_blue", digit, .046, .030, -.023, .022, lod=2); return
            a.extrude_y("panel_white", rrect(.215, .098, .008, a.seg(4, 2)), 0, .016, b=.002, b_bot=.002); a.extrude_y("screen_off", rrect(.196, .079, .005, a.seg(3, 1)), .0162, .0182, b=0)
            seg7(a, "led_status_blue", digit, .046, .030, -.023, .0194, lod=1)
            if arrow and a.L == 0: s = arrow; flat(a, "led_status_blue", [(-.052, -.016 * s), (-.018, -.016 * s), (-.035, .018 * s)] if s > 0 else [(-.052, .016), (-.035, -.018), (-.018, .016)], .0194)


def star_key(a, u, v, y, r=.0047, w=.0010):
    """six-pointed star of a keypad: three strokes of 2 mm in one outline"""
    ring = []
    for i in range(6):
        q = PI / 2 + i * PI / 3; e, n = (cos(q), sin(q)), (-sin(q), cos(q)); ring += [(u + e[0] * r - n[0] * w, v + e[1] * r - n[1] * w), (u + e[0] * r + n[0] * w, v + e[1] * r + n[1] * w), (u + 2 * w * cos(q + PI / 6), v + 2 * w * sin(q + PI / 6))]
    flat(a, "led_status_white", ring, y)


def hash_key(a, u, v, y, r=.0047, c=.0018, w=.0010):
    """hash of a keypad: two and two strokes of 2 mm in one outline with the small square open"""
    q = [(-c - w, -r), (-c + w, -r), (-c + w, -c - w), (c - w, -c - w), (c - w, -r), (c + w, -r), (c + w, -c - w), (r, -c - w), (r, -c + w), (c + w, -c + w), (c + w, c - w), (r, c - w), (r, c + w), (c + w, c + w), (c + w, r), (c - w, r), (c - w, c + w), (-c + w, c + w), (-c + w, r), (-c - w, r), (-c - w, c + w), (-r, c + w), (-r, c - w), (-c - w, c - w), (-c - w, -c + w), (-r, -c + w), (-r, -c - w), (-c - w, -c - w)]
    k = c - w; flat(a, "led_status_white", [(u + x, v + z) for x, z in q], y, [[(u - k, v - k), (u - k, v + k), (u + k, v + k), (u + k, v - k)]])


def elevator_call(a):
    """destination call panel between two lifts: black glass slab on a steel back plate; origin = floor, z centre 1.12"""
    with a.at(0, 0, 1.12):
        if a.L == 2:
            a.box("steel_brushed", (0, .003, -.156), (.122, .006, .312), 0, skip="y"); a.box("screen_off", (0, .011, -.151), (.112, .010, .302), 0, skip="y"); y = .0185
            seg7(a, "led_status_blue", "0", .030, .012, .100, y, lod=2); flat(a, "led_status_blue", [(-.034, .104), (-.012, .104), (-.023, .124)], y, lod=2)
            for i in (*range(9), 10): flat(a, "led_status_white", rrect(.0052, .0085, c=((i % 3 - 1) * .029, .060 - (i // 3) * .030)), y, lod=2)
            for r, m, k in ((.0168, "led_status_blue", 0), (.0138, "steel_brushed", .0020)): flat(a, m, np.array(circle(r, 8)) + (0, -.088), y + k, lod=2)
            return
        a.extrude_y("steel_brushed", rrect(.122, .312, .012, a.seg(5, 2)), 0, .006, b=.0015); a.extrude_y("screen_off", rrect(.112, .302, .009, a.seg(5, 2)), .006, .016, b=.002)
        y = .0172; K = 25 if a.L == 0 else 11; seg7(a, "led_status_blue", "0", .030, .012, .100, y, lod=1); flat(a, "led_status_blue", [(-.034, .104), (-.012, .104), (-.023, .124)], y, lod=1)
        for i, c in enumerate("123456789-0-"):
            u, v = (i % 3 - 1) * .029, .060 - (i // 3) * .030
            if c != "-": text(a, "led_status_white", c, .0085, u, v - .004, y, lod=1)
            elif a.L == 0: (star_key if i == 9 else hash_key)(a, u, v, y)
            flat(a, "plastic_grey", [(u + .0115 * cos(q), v + .0115 * sin(q)) for q in np.linspace(0, 2 * PI, K)[:-1]], y, [[(u + .0109 * cos(q), v + .0109 * sin(q)) for q in np.linspace(0, 2 * PI, K)[:-1]][::-1]], lod=1)
        a.lathe("led_status_blue", [(.0165, 0), (.0165, .0012), (.0150, .0012), (.0150, 0)], 28 if a.L == 0 else 16, (0, .016, -.088), "y", exact=True); a.cyl("steel_brushed", (0, .016, -.088), .0138, .0022, 28, b=.0008, axis="y")
        for q in range(3) if a.L == 0 else (): flat(a, "plastic_grey", [(-.012 + .008 * q, -.126), (-.010 + .008 * q, -.126), (-.010 + .008 * q, -.118 + .004 * q), (-.012 + .008 * q, -.118 + .004 * q)], y)


def door_entry(a, w=1.10, h=2.12, t=.15): door_office(a, w, h, t, closer_=True, reader=True, tall_pull=True)


def door_pair(a, w=.80, h=2.05, t=.10):
    """narrow pair of timber leaves in a steel frame (toilet pocket beside the stairs): lever on the +x leaf, cover strip on the meeting edge"""
    f, lt, g = .030, .040, .0016; yF = wrap_frame(a, w, h, t, DARK, f=f); x0, x1, z0, z1 = leaf_box(w, h, f); y1 = yF - .0015; yc = y1 - lt / 2; e = .003 if a.L == 0 else 0
    for sd, (l, r) in ((-1, (x0, -g)), (1, (g, x1))):
        a.box("door_wood", ((l + r) / 2, yc, z0), (r - l - 2 * e, lt, z1 - z0), .001, grain="z")
        if a.L == 0:
            for x in (l + e / 2, r - e / 2): a.box("alu_silver", (x, yc, z0), (e, lt + .0008, z1 - z0), .0005)
            a.box("rubber_black", ((l + r) / 2, yc, z0 - .004), (r - l - .02, .012, .006), 0)
        for z in (.23, 1.06, h - .26): hinge(a, (x0 - .0018) if sd < 0 else (x1 + .0018), yF + .0035, z)
    if a.L < 2: a.box("alu_silver", (0, y1 + .0014, z0 + .004), (.022, .0036, z1 - z0 - .008), .0008)
    else: patch(a, "alu_silver", 0, y1, (z0 + z1) / 2, .022, z1 - z0 - .008)
    for q, y in ((1, y1), (-1, y1 - lt)): lever(a, .056, y, 1.03, q, 1, L=.115)


def door_shaft(a, w=.90, h=2.10, t=.15, vents=True, sign=None):
    """flush doors of the service cupboards along the corridors: two leaves as drawn, one (hinge -x) below 0.45 m; sign = None, "e" electricity, "f" fire hose behind the doors"""
    M, f, lt = "door_white", .016, .022; yF = wrap_frame(a, w, h, t, M, A=.028, f=f, s=.030, reb=.026, r=.0015, lp=.006, gasket=False); z0, z1 = .010, h - f - .0025
    y1 = yF - .001; one = w < .45; e0, e1 = -w / 2 + f + .0025, w / 2 - f - .0025
    for sd in (-1,) if one else (-1, 1):
        x0, x1 = (e0, e1) if one else (e0, -.0014) if sd < 0 else (.0014, e1); c = (x0 + x1) / 2; W = x1 - x0; holes = []
        if vents and a.L == 0: holes = [rrect(W * .62, .010, .0049, 4, c=(c, z)) for z in np.arange(.16, .30, .024)] + [rrect(W * .62, .010, .0049, 4, c=(c, z)) for z in np.arange(z1 - .28, z1 - .14, .024)]
        a.extrude_y(M, [(x0, z0), (x1, z0), (x1, z1), (x0, z1)], y1 - lt, y1, holes=holes, b=.0012, b_bot=.0012, hole_b=0)
        if holes: [a.box("metal_black", (c, y1 - .0048, z), (W * .7, .004, .20), 0) for z in (.13, z1 - .31)]     # dark lining 3 mm behind the face: slots read as punched sheet
        if vents and a.L:
            for z in [*np.arange(.16, .30, .024), *np.arange(z1 - .28, z1 - .14, .024)]: flat(a, "metal_black", rrect(W * .62, .010, 0, 0, c=(-c, z)), y1 + .002, lod=2)
        if a.L < 2:
            for z in (.24, h / 2, h - .27): hinge(a, x0 - .001 if sd < 0 else x1 + .001, y1 + .0015, z, .062, .0042, "alu_silver", 2, False)
    with a.at(e1 - .034 if one else .032, y1, 1.05):
        if a.L < 2:
            a.cyl(STEEL, (0, 0, 0), .0135, .0035, 24, b=.001, axis="y")
            if a.L == 0: a.extrude_y("metal_black", [(-.0052, -.003), (.0052, -.003), (0, .006)], .0034, .0040)
            a.box(STEEL, (0, .0135, -.085), (.012, .005, .050), .0015); a.box(STEEL, (0, .0065, -.083), (.010, .013, .006), .001); a.box(STEEL, (0, .0065, -.045), (.010, .013, .006), .001)
    if sign == "f":
        with a.at(-w / 4, y1, 1.62): hose_sign(a, .15, .0014)
    if sign == "e" and a.L == 2:
        with a.at(-.02 if one else -w / 4, y1, 1.62): [flat(a, m, [(-.075 * r, -.045 * r), (.075 * r, -.045 * r), (0, .085 * r)], y, lod=2) for r, m, y in ((1, "metal_black", .002), (.84, "label_yellow", .004))]
    if sign == "e" and a.L < 2:
        with a.at(-.02 if one else -w / 4, y1, 1.62):
            a.extrude_y("label_yellow", round2([(-.075, -.045), (.075, -.045), (0, .085)], .010, a.seg(4, 1)), 0, .0012, top=False)
            for r, m, y in ((.90, "metal_black", .0016), (.80, "label_yellow", .0020)): flat(a, m, round2([(-.075 * r, -.045 * r - .004 * (1 - r)), (.075 * r, -.045 * r - .004 * (1 - r)), (0, .085 * r)], .008, 3), y)
            flat(a, "metal_black", [(.006, .046), (-.016, .004), (-.001, .006), (-.006, -.030), (.017, .014), (.002, .012), (.014, .046)], .0024)


def exit_sign(a, both=True):
    """edge-lit emergency exit sign, 0.36 x 0.19, hanging from the ceiling (top z = 0); readable from +y and -y"""
    H = .36; a.box("metal_white", (0, 0, -.030), (.30, .055, .030), .004); zc = -.030 - .012 - .095
    if a.L < 2:
        for q in (-1, 1): a.cyl("steel_brushed", (q * .10, 0, -.045), .003, .02, 10)
    a.box("sign_exit_lit", (0, 0, zc - .095), (H, .012, .19), .0015 if a.L == 0 else 0)
    for sd in ((1, -1) if both else (1,)):
        with side_frame(a, 0, sd * (.0068 if a.L < 2 else .0085), zc, sd):
            m = "sign_exit_white"; dr = 1   # man and arrow point to the viewer's right on +y, mirrored on the back so both show the same way
            k = 1 if sd > 0 else -1; fl = lambda r: [(k * u, v) for u, v in r][:: k]
            for r in running_man(): flat(a, m, fl([(-.150 + x * .125, -.070 + y * .125) for x, y in (r if a.L < 2 else few(r, .022))]), 0, lod=2)
            flat(a, m, fl([(-.055, -.075), (-.049, -.075), (-.049, .056), (.002, .056), (.002, -.075), (.008, -.075), (.008, .062), (-.055, .062)]), 0, lod=2)
            flat(a, m, fl([(.030, -.012), (.085, -.012), (.085, -.040), (.135, .004), (.085, .048), (.085, .020), (.030, .020)]), 0, lod=2)
            text(a, m, "יציאה", .026, k * .083, -.080, 0, lod=2)


# ------------------------------------------------------------------ registry
def _hand(fn):
    """right-hand version: hinge at +x, still opens towards +y"""
    def f(a, **k):
        with a.at(s=(-1, 1, 1)): fn(a, **k)
    f.__name__ = fn.__name__ + "_r"; return f


def _door(i, fn, w, h, t, extra, sx=None, walls=(), hands=False, fit=.02, sizes=(), signs=(), one=0, **m):
    """base asset, wall-thickness variants <id>_tNN (cm), plan sizes <id>_wNNN_tNN (w, h, (t, ...)[, other generator]), right-hand versions <...>_r and versions with a sign <...>_e / _f"""
    out, kw, size, base = [], m.pop("kw", {}), [], fn
    for W, H, q, fn in [(w, h, q, base) for q in sorted({t, *walls})] + [(W, H, q, *(o or (base,))) for W, H, T, *o in sizes for q in T]:
        n = i if (W, H, q) == (w, h, t) else i + (f"_w{round(W * 100):03d}" if W != w else "") + (f"_h{round(H * 100)}" if H != h else "") + f"_t{round(q * 100):02d}"; size.append([W, H, q, n])
        for r in ((False, True) if hands else (False,)):
            out.append(dict(id=n + ("_r" if r else ""), fn=_hand(fn) if r else fn, kw=dict(w=W, h=H, t=q, **kw), size=[W, round(q + extra, 3), H], opening=[W, H], wall=q, wall_fit=[round(q - fit, 3), round(q + fit, 3)], hinge=("+x" if r else "-x") if hands or W < one else None, stretch="w", slice=[round(sx * W / w, 3), None], **m, **({} if n == i and not r else dict(variant_of=i)), **(dict(names=("Narrow pair of timber doors", "דלת עץ דו־כנפית צרה")) if fn is door_pair else {})))
    out.sort(key=lambda e: "variant_of" in e); out[0].update(sizes=size, right_hand="append _r" if hands else None)
    for s, nm, T in signs:      # only for openings that also exist without a sign
        for k in T: e = next(e for e in out if e["opening"] == [k[0], k[1]] and e["wall"] == k[2]); out.append({**{q: v for q, v in e.items() if q not in ("sizes", "right_hand")}, "id": e["id"] + "_" + s, "kw": {**e["kw"], "sign": s}, "sign": s, "variant_of": i, "names": nm})
    return out


O = "origin = centre of the wall opening on the finished floor, y=0 = wall centre line; cut the opening exactly w x h; "
ASSETS = [
    *_door("door_office", door_office, .95, 2.12, .10, .024, .28, (.15, .20), True, sizes=((.80, 2.12, (.10,)), (.90, 2.12, (.10, .15)), (1.0, 2.12, (.10, .15))), note=O + "timber leaf in a dark steel frame, lever handles, clear floor gap 7 mm; also the doors of WC rooms"),
    *_door("door_entry", door_entry, 1.10, 2.12, .15, .024, .20, (.10, .20, .25), True, note=O + "office entrance: timber leaf with closer, bar pull and card reader (reader sits on the +y wall face, lock side)"),
    *_door("door_glass", door_glass, .95, 2.35, .08, .016, .28, (.10,), True, fit=.013, sizes=((.80, 2.35, (.05,)),), note=O + "slim aluminium framed glass leaf for glazed partitions; _t05 = frame between the posts of a 5 cm partition, no lap"),
    *_door("door_double", door_double, 1.80, 2.30, .20, .024, .55, (.10, .15, .25), sizes=((1.35, 2.30, (.10,)), (1.56, 2.30, (.05, .15)), (1.60, 2.30, (.15, .20)), (1.74, 2.30, (.10, .15, .20, .25))), note=O + "glazed double door of lift lobbies, corridors and large offices, both leaves open to +y"),
    *_door("door_steel", door_steel, 1.10, 2.12, .25, .024, .25, (.10, .15, .20, .30), True, sizes=((.96, 2.12, (.25,)), (1.0, 2.12, (.25,)), (1.16, 2.12, (.25,)), (1.20, 2.12, (.25,))), note=O + "fire door: closer and lever on the pull side +y, panic bar on the push side -y (escape direction = towards +y)"),
    *_door("door_shelter", door_shelter, .91, 2.05, .25, .020, .20, (.20, .30, .35), True, sizes=((.80, 2.05, (.25,)),), note=O + "shelter door: +y = corridor side, -y = protected space; w x h is the clear concrete opening (lined by an 8 mm cast-in frame), the leaf is 76 mm wider and lies on the +y face"),
    *_door("elevator_door", elevator_door, 1.50, 2.30, .25, .06, .35, (.20, .30), sizes=((1.10, 2.30, (.20, .25)),), note=O + "landing side +y, shaft at -y; closed panels sit behind the wall (y = -t/2 - 0.014 ... -0.052); floor indicator on the wall above, centre z = h + 0.20"),
    *_door("door_shaft", door_shaft, .90, 2.10, .15, .012, .25, (.10,), one=.45,
           sizes=((.30, 2.10, (.10,)), (.40, 2.10, (.10,)), (.50, 2.10, (.10,)), (.56, 2.10, (.10,)), (.60, 2.10, (.10, .15)), (.70, 2.10, (.10,)), (.80, 2.10, (.10, .25, .30)), (.86, 2.10, (.10,)), (1.0, 2.10, (.10, .15)), (1.20, 2.10, (.10, .15)), (.76, 2.05, (.10,), door_pair), (.80, 2.05, (.10,), door_pair)),
           signs=(("e", ("Electrical cupboard doors", "דלתות ארון חשמל"), [(w, 2.10, .10) for w in (.40, .60, .90, 1.0, 1.20)]), ("f", ("Hose cupboard doors", "דלתות ארון כיבוי"), [(w, 2.10, .10) for w in (.86, .90, 1.0)])),
           note=O + "flush cupboard doors of the service shafts, two leaves (one below 0.45 m); _e = electricity sign, _f = fire hose sign; the 2.05 high sizes are the pair of timber leaves of the toilet beside the stairs"),
    dict(id="elevator_call", fn=elevator_call, mount="wall", note="call panel between two lifts; origin on the floor, y=0 = wall face, faces +y; centre z=1.12"),
    dict(id="exit_sign", fn=exit_sign, mount="ceiling", note="top z=0 = ceiling plane; double sided, arrow points to -x seen from both sides (rot 180 for the other direction)"),
]
