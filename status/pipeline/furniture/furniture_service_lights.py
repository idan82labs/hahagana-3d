"""Ceiling fittings: origin on the ceiling plane (z = 0), everything hangs below; long axis = x."""
from furniture_service_kit import *
from furniture_service_parts import *


def lamp_linear(a, L=1.5, lamp="lamp_office", drop=0.0, body="metal_white"):
    """extruded 70 x 70 profile with a slightly proud opal lens; drop > 0 = suspended on two steel wires"""
    H, W, z0 = .070, .070, -drop; e = .003; w = W / 2
    if a.L == 2:
        a.extrude_x(body, [(-w, z0), (w, z0), (w, z0 - H), (-w, z0 - H)], -L / 2, L / 2); a.quad(lamp, [(-L / 2, w - .003, z0 - H - .002), (L / 2, w - .003, z0 - H - .002), (L / 2, -w + .003, z0 - H - .002), (-L / 2, -w + .003, z0 - H - .002)])
    else:
        t = .0025; pr = [(-w, z0), (w, z0), (w, z0 - H), (w - t, z0 - H), (w - t, z0 - H + .009), (-w + t, z0 - H + .009), (-w + t, z0 - H), (-w, z0 - H)]
        a.extrude_x(body, round2(pr, [.0015, .0015, .0008, .0008, 0, 0, .0008, .0008], 1 if a.L == 0 else 0), -L / 2 + e, L / 2 - e, crease=30)
        n = a.seg(8, 2); lens = [(u, z0 - H - .0022 * (1 - (u / (w - .0035)) ** 2) + .0006) for u in np.linspace(w - .0035, -w + .0035, n + 1)]
        a.extrude_x(lamp, [(-w + .0035, z0 - H + .0085), (w - .0035, z0 - H + .0085)] + lens, -L / 2 + e + .0006, L / 2 - e - .0006, crease=40)
        for s in (-1, 1):
            a.extrude_x(body, rrect(W, H + .0006, .002, 1 if a.L == 0 else 0, c=(0, z0 - H / 2 - .0003)), s * (L / 2 - e / 2) - e / 2, s * (L / 2 - e / 2) + e / 2, b=.0006)
            if a.L == 0:
                for q in (-1, 1): a.screw((s * L / 2, q * .024, z0 - .012), .0028, "x" if s > 0 else "-x", h=.0009)
    if drop:
        for s in (-1, 1):
            x = s * L * .36
            if a.L < 2: a.cyl("steel_brushed", (x, 0, -.022), .016, .022, 20, b=.002); a.cyl("steel_brushed", (x, 0, z0), .0055, .022, 12, b=.001)
            a.cyl("steel_brushed", (x, 0, z0), .0009 if a.L < 2 else .0015, drop, 5, caps="none", exact=True)
        if a.L < 2:
            a.box("metal_white", (-L * .36 + .10, 0, -.028), (.14, .055, .028), .004); a.tube("plastic_white", spline([(-L * .36 + .10, 0, -.028), (-L * .36 + .085, .004, -drop * .5), (-L * .36 + .06, 0, z0 - .001)], 4), .0026, 6)


def lamp_panel(a, W=.6, D=.6, lamp="lamp_panel", body="alu_white"):
    """600 x 600 LED panel: slim frame 11 mm below the ceiling, opal diffuser set back"""
    f, h = .013, .011
    if a.L == 2:
        a.box(body, (0, 0, -h), (W, D, h), 0, skip="Z"); z = -h - .002
        a.quad(lamp, [(-W / 2 + f, D / 2 - f, z), (W / 2 - f, D / 2 - f, z), (W / 2 - f, -D / 2 + f, z), (-W / 2 + f, -D / 2 + f, z)]); return
    P = [(-W / 2, -D / 2, 0), (W / 2, -D / 2, 0), (W / 2, D / 2, 0), (-W / 2, D / 2, 0)]     # closed path seen from above
    pr = [(0, 0), (0, -h), (f - .003, -h), (f, -h + .0045), (f, 0)]
    a.sweep(body, round2(pr, [0, .0022, .0012, .0012, 0], 2 if a.L == 0 else 0), P, nrm=(0, 0, 1), closed=True)
    z = -h + .0042; i = f - .0005; a.quad(lamp, [(-W / 2 + i, D / 2 - i, z), (W / 2 - i, D / 2 - i, z), (W / 2 - i, -D / 2 + i, z), (-W / 2 + i, -D / 2 + i, z)])
    if a.L == 0:   # mitre lines in the frame corners
        for sx in (-1, 1):
            for sy in (-1, 1):
                with a.at(sx * (W / 2 - f / 2), sy * (D / 2 - f / 2), -h - .0002, rz=math.degrees(math.atan2(sy, sx))): a.box("plastic_grey", (0, 0, 0), (f * 1.18, .0005, .0004), 0, skip="Z")


def lamp_downlight(a, r=.055, lamp="lamp_down", body="alu_white"):
    """shallow round downlight: rounded ring, satin cone, recessed lens"""
    if a.L == 2:
        a.lathe(body, [(r * .8, -.012), (r, -.010), (r, 0)], 16, exact=True, crease=50); a.lathe("steel_brushed", [(r * .71, -.003), (r * .8, -.012)], 16, exact=True); a.lathe(lamp, [(0, -.003), (r * .71, -.003)], 16, exact=True); return   # seen from about 5 m on
    a.lathe(body, [(r * .800, -.0120), (r * .93, -.0120), (r * .985, -.0100), (r, -.0065), (r, 0)], 40, crease=50)
    a.lathe("steel_brushed", [(r * .70, -.0022), (r * .735, -.0060), (r * .800, -.0120)], 40, crease=50)
    a.lathe(lamp, [(0, -.0030), (r * .45, -.0028), (r * .71, -.0022)], 40, crease=50)


def pendant_cable(a, z, cable="rubber_black", canopy="metal_black", r=.05):
    a.cyl(canopy, (0, 0, -.026), r, .026, 32, b=.004); a.cyl(cable, (0, 0, z), .0032, -z - .02, 8, caps="none")
    if a.L == 0: a.cyl(canopy, (0, 0, -.034), .007, .010, 14, b=.0015)


def lamp_pendant_dome(a, lamp="lamp_bulb_retail", body="metal_black", inner="lamp_shade_retail"):
    """enamelled factory pendant, dia 0.42, 1.0 m overall"""
    R, zb = .21, -1.0; zt = zb + .235
    prof = [(R, zb), (R + .004, zb + .004), (R + .0035, zb + .009), (R - .004, zb + .012), (R - .008, zb + .032), (R - .022, zb + .066), (R - .048, zb + .102), (R - .088, zb + .134), (.098, zb + .153), (.074, zb + .163), (.062, zb + .172), (.058, zb + .184), (.058, zb + .214), (.054, zb + .220), (.034, zb + .224), (.031, zb + .230)]
    if a.L == 2: prof = [(R, zb), (R - .02, zb + .06), (R - .09, zb + .135), (.058, zb + .175), (.05, zb + .235), (0, zb + .24)]
    elif a.L == 1: prof = prof[::2] + [prof[-1]]
    a.lathe(body, prof, 56 if a.L < 2 else 12, crease=42, exact=a.L == 2)
    ins = [(.0, zb + .172), (.052, zb + .170), (.090, zb + .150), (R - .090, zb + .131), (R - .050, zb + .099), (R - .025, zb + .063), (R - .011, zb + .031), (R - .006, zb + .010), (R, zb)]
    a.lathe(inner, [(q, z) for q, z in (ins if a.L == 0 else ins[::2] if a.L == 1 else [ins[0], ins[3], ins[5], ins[8]])], 56 if a.L < 2 else 12, crease=60, exact=a.L == 2)
    if a.L < 2:
        a.lathe(body, [(.031, zt - .006), (.031, zt + .028), (.026, zt + .034), (.018, zt + .036), (.018, zt + .062), (.014, zt + .066), (.0055, zt + .068), (.0055, zt + .082), (0, zt + .083)], 28, crease=35)
        a.cyl("ceramic_white", (0, 0, zb + .118), .021, .054, 20, b=.002); a.cyl("gold_brushed", (0, 0, zb + .104), .0135, .016, 18)
        a.lathe(lamp, [(0, zb + .018), (.014, zb + .020), (.0255, zb + .028), (.0305, zb + .044), (.0285, zb + .062), (.0205, zb + .080), (.0145, zb + .094), (.0132, zb + .106)], 20, crease=70)
    else: a.lathe(lamp, [(0, zb + .02), (.03, zb + .045), (.014, zb + .1)], 8, exact=True, crease=80)
    if a.L == 0:   # shade bolts and rib
        for i in range(3): a.cyl("steel_brushed", (.0585 * cos(2.1 * i), .0585 * sin(2.1 * i), zb + .199), .004, .004, 8)
    pendant_cable(a, zt + .06 if a.L < 2 else zt) if a.L < 2 else (a.cyl("rubber_black", (0, 0, zt), .004, -zt, 4, caps="none", exact=True), a.cyl(body, (0, 0, -.026), .05, .026, 8, exact=True))


def lamp_track(a, L=1.5, lamp="lamp_spot", body="metal_black", aims=((-.56, 22, 38), (-.19, -8, 30), (.19, 12, 36), (.56, -20, 32))):
    """three-phase track with four spots aimed towards +y (azimuth off +y, tilt from vertical)"""
    w, h = .034, .032
    if a.L == 2: a.box(body, (0, 0, -h), (L, w, h), 0, skip="Z")
    else:
        g = .005; pr = [(-w / 2, 0), (w / 2, 0), (w / 2, -h), (g, -h), (g, -h + .012), (g + .006, -h + .012), (g + .006, -h + .022), (-g - .006, -h + .022), (-g - .006, -h + .012), (-g, -h + .012), (-g, -h), (-w / 2, -h)] if a.L == 0 else [(-w / 2, 0), (w / 2, 0), (w / 2, -h), (-w / 2, -h)]
        a.extrude_x(body, pr[::-1], -L / 2 + .003, L / 2 - .003, crease=20); [a.box(body, (s * (L / 2 - .0015), 0, -h - .0005), (.003, w + .001, h + .0005), .0008) for s in (-1, 1)]
    for x, az, tl in aims:
        zc = -.112
        if a.L < 2:
            a.box(body, (x, 0, -h - .0165), (.112, .031, .0165), .003); a.cyl(body, (x, 0, zc + .018), .0062, .060, 14); a.box(body, (x, 0, zc + .008), (.020, .020, .016), .003)
        with a.at(x, 0, zc, rz=-az):
            with a.at(0, 0, 0, rx=tl):   # local -z = beam, tilted towards +y
                if a.L == 2: a.cyl(body, (0, 0, -.058), .032, .116, 7, exact=True); a.cyl(lamp, (0, 0, -.0605), .0205, .002, 7, exact=True); continue
                n = 36; r = .0325
                a.lathe(body, [(r - .0035, -.0600), (r, -.0585), (r, .030)] + ([(r - .0025, .031), (r - .0025, .0345), (r, .0355), (r, .0395), (r - .0025, .0405), (r - .0025, .044), (r, .045), (r, .049), (r - .0025, .050), (r - .0025, .0535), (r, .0545)] if a.L == 0 else []) + [(r, .056), (r - .003, .0585), (0, .0585)], n, crease=40)
                a.lathe("plastic_black", [(.0205, -.0360), (r - .0045, -.0560), (r - .0035, -.0600)], n, crease=60); a.lathe(lamp, [(0, -.0385), (.012, -.0378), (.0207, -.0358)], n, crease=60)


def diffuser_ac(a, W=.595, body="alu_white"):
    """four-way louvre ceiling diffuser"""
    sq = lambda w, z=0: [(-w / 2, -w / 2, z), (w / 2, -w / 2, z), (w / 2, w / 2, z), (-w / 2, w / 2, z)]
    if a.L == 2:
        a.sweep(body, [(0, 0), (0, -.005), (.034, -.0145), (.034, 0)], sq(W), nrm=(0, 0, 1), closed=True); i = W / 2 - .03; a.quad("metal_black", [(-i, i, -.0012), (i, i, -.0012), (i, -i, -.0012), (-i, -i, -.0012)]); a.box(body, (0, 0, -.0190), (.118, .118, .0178), 0, skip="Z")
        for w in (.505, .405, .305, .205):      # the same four blades as single sloping faces, so that the brightness does not change with the level
            for k in range(4):
                with a.at(rz=90 * k): a.quad(body, [(-w / 2, w / 2, -.0025), (w / 2, w / 2, -.0025), (w / 2 - .029, w / 2 - .029, -.0185), (-w / 2 + .029, w / 2 - .029, -.0185)])
        return
    a.sweep(body, round2([(0, 0), (0, -.005), (.020, -.0075), (.030, -.0145), (.0325, -.0145), (.034, 0)], [0, .002, .003, .001, .001, 0], 1 if a.L == 0 else 0), sq(W), nrm=(0, 0, 1), closed=True, crease=55)
    a.quad("metal_black", [(-W / 2 + .03, W / 2 - .03, -.0012), (W / 2 - .03, W / 2 - .03, -.0012), (W / 2 - .03, -W / 2 + .03, -.0012), (-W / 2 + .03, -W / 2 + .03, -.0012)])
    for i, w in enumerate((.505, .405, .305, .205)):   # angled blades: thin top edge hidden, lower lip visible
        pr = [(.0, -.0015), (.0012, -.0015), (.0245, -.0165), (.0300, -.0175), (.0300, -.0190), (.0235, -.0182)]
        a.sweep(body, pr, sq(w), nrm=(0, 0, 1), closed=True, crease=45)
    a.box(body, (0, 0, -.0190), (.118, .118, .0178), .002)
    if a.L == 0: a.screw((0, 0, -.0190), .004, "-z")


def diffuser_slot(a, L=1.2, body="alu_white"):
    """two-slot linear diffuser, flush trim"""
    w, h = .098, .006; g = .5
    if a.L == 2: a.box(body, (0, 0, -h), (L, w, h), 0, skip="Z"); [a.box("metal_black", (0, y, -h - .002), (L - .03, .0150, .003), 0, skip="Z") for y in (-.021, .021)]; return
    slots = [(-.030, -.012), (.012, .030)]; ys = [-w / 2] + [q for s in slots for q in s] + [w / 2]
    for i in range(0, len(ys), 2): a.box(body, (0, (ys[i] + ys[i + 1]) / 2, -h), (L, ys[i + 1] - ys[i], h), .0012, skip="Z")
    for s in slots: a.box("metal_black", (0, sum(s) / 2, -.0014), (L - .02, s[1] - s[0], .0010), 0, skip="Z"); a.box("plastic_black", (0, sum(s) / 2, -h + .0008), (L - .024, .0035, h - .0025), .0005, skip="Z")
    for x in (-L / 2 + .006, L / 2 - .006): a.box(body, (x, 0, -h + .0002), (.012, .061, h - .0002), 0, skip="Z")


def duct_spiral(a, L=3.0, R=.225, mat="steel_galv", hang=True):
    """spiral lock-seam duct along x, top at z = 0, axis z = -R; coupling collar at each end, two strap hangers"""
    pitch, rb, hb = .137, .007, .002; n = a.seg(36, 10); r = R - .004; e = .0005; k = 36 if a.L == 0 else 48      # flat lock seam: 7 mm wide, 2 mm high, steep on both sides
    if a.L == 0:   # helicoidal skin: per turn  flat | seam up | seam top | seam down
        f = [(0, 0), (pitch - rb, 0), (pitch - rb + e, hb), (pitch - e, hb), (pitch, 0)]; m = int(math.ceil(L / pitch)) + 1; V, N, U, I = [], [], [], []; xs = np.array([k * pitch + q[0] for k in range(-1, m) for q in f[:-1]]); hs = np.array([q[1] for _ in range(-1, m) for q in f[:-1]]); th = 2 * PI * np.arange(n + 1) / n
        G = np.zeros((len(xs), n + 1, 3))
        for j, t in enumerate(th): x = np.clip(xs + pitch * t / (2 * PI), 0, L) - L / 2; G[:, j] = np.stack([x, (r + hs) * cos(t), (r + hs) * sin(t) - R], 1)
        a.grid(mat, G, crease=32, flip=True)
    else: a.lathe(mat, [(r, 0), (r, L)], 48, (-L / 2, 0, -R), "x")
    for s in (-1, 1):   # collars with bead and closing rim
        if a.L < 2: a.lathe(mat, [(r, 0), (R - .0005, .0006), (R, .004), (R, .018), (R + .0022, .021), (R + .0022, .026), (R, .029), (R, .064), (R - .0005, .0675), (r, .068)] if a.L == 0 else [(r, 0), (R, .001), (R, .066), (r, .067)], k, (s * (L / 2 - .034) - .034, 0, -R), "x", crease=40)
        with a.at(s * (L / 2 - (.0 if a.L == 2 else .010)), 0, -R): a.cyl("metal_black", (0, 0, 0), r, .001, k, axis="x" if s > 0 else "-x")
    if hang:
        for s in (-1, 1):
            x = s * L * .27
            if a.L < 2: a.lathe("steel_galv", [(R - .0035, 0), (R + .0005, 0), (R + .0005, .030), (R - .0035, .030)], k, (x - .015, 0, -R), "x", crease=30)
            for q in (-1, 1):
                if a.L < 2: a.box("steel_galv", (x, q * (R + .013), -R - .002), (.030, .026, .0035), .0008); a.cyl("steel_galv", (x, q * (R + .015), -R + .0015), .0062, .006, 6, exact=True)
                a.cyl("steel_galv", (x, q * (R + .015), -R), .004, R + .25, 8 if a.L < 2 else 4, caps="none", exact=True)


def smoke_detector(a):
    if a.L == 2:    # small ceiling items are seen at this level from 3 m on: keep the dark ring
        for m, p in (("plastic_white", [(0, -.050), (.026, -.047), (.029, -.036)]), ("plastic_black", [(.029, -.036), (.038, -.030)]), ("plastic_white", [(.038, -.030), (.050, -.018), (.051, 0)])): a.lathe(m, p, 16, exact=True, crease=50)
        return
    a.lathe("plastic_white", [(0, -.050), (.018, -.050), (.026, -.047), (.029, -.041), (.029, -.036)], 36, crease=50); a.lathe("plastic_black", [(.029, -.036), (.036, -.036), (.038, -.030)], 36); a.lathe("plastic_white", [(.038, -.030), (.046, -.026), (.050, -.018), (.051, -.010), (.051, 0)], 36, crease=50)
    if a.L == 0:
        for i in range(12): t = rad(30 * i); a.box("plastic_white", (.0325 * cos(t), .0325 * sin(t), -.0405), (.0085, .0022, .0085), 0, rz=30 * i)
    a.cyl("led_status_red", (.044, 0, -.0285), .0018, .003, 10)


def sprinkler(a, body="chrome"):
    """pendent sprinkler with escutcheon"""
    if a.L == 2:
        a.lathe(body, [(.012, -.012), (.036, -.006), (.038, 0)], 14, exact=True, crease=50); a.cyl(body, (0, 0, -.024), .0090, .014, 6, exact=True, caps="none"); a.lathe(body, [(0, -.0555), (.0150, -.0547), (0, -.052)], 10, exact=True)
        for s in (-1, 1): a.tube(body, [(s * .007, 0, -.020), (s * .0135, 0, -.034), (0, 0, -.052)], .0024, 3, caps=None, exact=True)
        a.cyl("door_red", (0, 0, -.050), .0030, .028, 4, exact=True, caps="none"); return
    a.lathe(body, [(.012, -.012), (.030, -.0095), (.037, -.004), (.038, 0)], 32, crease=60); a.cyl(body, (0, 0, -.022), .0095, .012, 6 if a.L == 0 else 6, exact=True)
    for s in (-1, 1): a.tube(body, fillet([(s * .007, 0, -.020), (s * .0135, 0, -.034), (0, 0, -.052)], .008, 3), .0022, 8)
    a.cyl("door_red", (0, 0, -.048), .0022, .026, 10); a.lathe(body, [(0, -.0555), (.013, -.0550), (.0132, -.0538), (.004, -.0520), (0, -.0520)], 24, crease=30)
    if a.L == 0:
        for i in range(12): a.box(body, (.0155 * cos(rad(30 * i)), .0155 * sin(rad(30 * i)), -.0549), (.007, .0042, .0010), 0, rz=30 * i)


def cctv_dome(a):
    if a.L == 2: a.lathe("plastic_white", [(.045, -.054), (.0565, -.050), (.060, -.040), (.060, 0)], 16, exact=True, crease=50); a.lathe("screen_off", [(0, -.0955), (.024, -.0890), (.041, -.0690), (.0445, -.054)], 16, exact=True, crease=60); return
    a.lathe("plastic_white", [(.047, -.054), (.054, -.052), (.0585, -.046), (.060, -.038), (.060, 0)], 40, crease=50)
    a.lathe("screen_off", [(0, -.0955), (.012, -.0940), (.024, -.0890), (.034, -.0805), (.041, -.0690), (.0445, -.0560), (.0445, -.050)], 40, crease=60)
    if a.L == 0: a.lathe("steel_brushed", [(.0445, -.0545), (.047, -.0545)], 40)


# nominal light output of the real product: total lumens, beam angle, colour temperature. What the model really emits stands in data/materials.d/00_light.json, one row per kind of fitting
LIGHT = {lamp_linear: dict(lm=3600, beam=110, cct=4000), lamp_panel: dict(lm=3600, beam=100, cct=4000), lamp_downlight: dict(lm=1000, beam=70, cct=3000), lamp_pendant_dome: dict(lm=1100, beam=110, cct=2700),
         lamp_track: dict(lm=6000, beam=36, cct=3000, spots=[[-.56, 22, 38], [-.19, -8, 30], [.19, 12, 36], [.56, -20, 32]])}   # spots: x, azimuth off +y, tilt from vertical


def _l(i, fn, note, **m): return dict(id=i, fn=fn, note=note, mount="ceiling", **m, **({"light": LIGHT[fn]} if fn in LIGHT else {}))


TOP = "ceiling fitting: z=0 is the ceiling plane, geometry hangs below"
ASSETS = [
    _l("lamp_linear", lamp_linear, TOP + "; surface profile, long axis x, emissive lamp_office", stretch="w"),
    _l("lamp_linear_common", lamp_linear, TOP + "; same as lamp_linear with lamp_common (corridors, lobbies)", stretch="w", kw=dict(lamp="lamp_common")),
    _l("lamp_linear_120", lamp_linear, TOP + "; 1.2 m batten with lamp_common (shelters, stairs, service rooms)", stretch="w", kw=dict(L=1.2, lamp="lamp_common")),
    _l("lamp_linear_sus", lamp_linear, TOP + "; suspended 0.45 m on wires, black body, lamp_office", stretch="w", kw=dict(drop=.45, body="metal_black")),
    _l("lamp_panel", lamp_panel, TOP + "; 600x600, 11 mm visible frame, lamp_panel"),
    _l("lamp_panel_common", lamp_panel, TOP + "; lamp_panel_common, for corridors and lobbies", kw=dict(lamp="lamp_panel_common")),
    _l("lamp_panel_120", lamp_panel, TOP + "; 1200x300, long axis x, lamp_panel", kw=dict(W=1.2, D=.3)),
    _l("lamp_downlight", lamp_downlight, TOP + "; dia 110, lamp_down"),
    _l("lamp_downlight_office", lamp_downlight, TOP + "; dia 110, lamp_down_office", kw=dict(lamp="lamp_down_office")),
    _l("lamp_downlight_retail", lamp_downlight, TOP + "; dia 140, black ring, lamp_down_retail", kw=dict(lamp="lamp_down_retail", r=.07, body="metal_black")),
    _l("lamp_pendant_dome", lamp_pendant_dome, TOP + "; hangs to -1.0, lamp_bulb_retail, white inside lamp_shade_retail"),
    _l("lamp_pendant_dome_office", lamp_pendant_dome, TOP + "; hangs to -1.0, lamp_bulb_office (kitchenettes, lounges)", kw=dict(lamp="lamp_bulb_office", inner="lamp_shade_office")),
    _l("lamp_track", lamp_track, TOP + "; four spots aim to +y, lamp_spot", stretch="w"),
    _l("lamp_track_retail", lamp_track, TOP + "; four spots aim to +y, lamp_spot_retail", stretch="w", kw=dict(lamp="lamp_spot_retail")),
    _l("diffuser_ac", diffuser_ac, TOP + "; four-way louvre"),
    _l("diffuser_slot", diffuser_slot, TOP + "; two-slot linear diffuser, long axis x", stretch="w"),
    _l("duct_spiral", duct_spiral, "z=0 is the top of the duct (axis z=-0.225), axis along x; hanger rods reach up to z=+0.25 into the slab", stretch="w"),
    _l("smoke_detector", smoke_detector, TOP), _l("sprinkler", sprinkler, TOP), _l("cctv_dome", cctv_dome, TOP),
]
