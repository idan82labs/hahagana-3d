"""Shared hardware of the service furniture group: door furniture, hinges, closers, taps, screws, icons."""
from furniture_service_kit import *

STEEL = "steel_brushed"


def side_frame(a, x, y, z, side):
    """local frame on a vertical face: +y points away from the face; side = +1 (faces +y) / -1 (faces -y)"""
    return a.at(x, y, z, rz=0 if side > 0 else 180)


def euro_cylinder(a, mat=STEEL, r=.026, h=.0085):
    """round escutcheon with a profile cylinder (face local +y)"""
    a.cyl(mat, (0, 0, 0), r, h, 28, b=.0016, axis="y")
    if a.L == 0:
        a.cyl("chrome", (0, h - .0005, .004), .0085, .003, 16, b=.0005, axis="y"); a.box("chrome", (0, h + .0005, -.0145), (.0098, .003, .013), .0008); a.box("plastic_black", (0, h + .0026, .0002), (.0016, .0008, .0078), 0)


def lever(a, x, y, z, side=1, to=-1, mat=STEEL, cyl=True, L=.128, plate=None):
    """return-to-door lever handle on a rose (or a long plate); `to` = world x direction of the grip"""
    t = to * side
    with side_frame(a, x, y, z, side):
        if a.L == 2:
            a.box(mat, (t * L / 2, .045, -.009), (L, .018, .018), 0); return
        if plate:
            w, h, dz = plate
            with a.at(0, 0, dz, rx=90): a.extrude(mat, rrect(w, h, w * .22, a.seg(6, 2)), -.008, 0, b=.0015)
            y0 = .008
        else: a.cyl(mat, (0, 0, 0), .026, .0085, 28, b=.0016, axis="y"); y0 = .0085
        if a.L == 0: a.cyl(mat, (0, y0 - .0005, 0), .0125, .006, 20, b=.001, axis="y")
        a.tube(mat, fillet([(0, y0 - .002, 0), (0, .054, 0), (t * L, .054, 0), (t * L, .0165, 0)], .0145, 5 if a.L == 0 else 3), .0095, 14, caps="round")
        if cyl:
            with a.at(0, 0, -.085):
                if plate: a.cyl("chrome", (0, .0075, .004), .0085, .0035, 16, b=.0005, axis="y"); a.box("chrome", (0, .0092, -.0145), (.0098, .0035, .013), .0008); a.box("plastic_black", (0, .0113, .0002), (.0016, .0006, .0078), 0) if a.L == 0 else None
                else: euro_cylinder(a, mat)


def pull(a, x, y, z0, z1, side=1, mat=STEEL, r=.0125, off=.058, inset_=.09, square=False):
    """vertical bar handle on two posts"""
    with side_frame(a, x, y, 0, side):
        if a.L == 2: a.box(mat, (0, off, z0), (2 * r, 2 * r, z1 - z0), 0); return
        if square: a.box(mat, (0, off, z0), (2 * r, 2 * r, z1 - z0), .002)
        else: a.cyl(mat, (0, off, z0), r, z1 - z0, 20, b=.0015)
        for z in (z0 + inset_, z1 - inset_):
            a.cyl(mat, (0, 0, z), r * .62, off - r * .6, 14, axis="y", caps="none")
            if a.L == 0: a.cyl(mat, (0, 0, z), r * 1.15, .004, 18, b=.0008, axis="y")


def hinge(a, x, y, z, h=.1, r=.0075, mat=STEEL, n=3, finial=True):
    """barrel hinge, vertical axis at (x, y), centred on z"""
    if a.L == 2: return
    for i in range(n): a.cyl(mat, (x, y, z - h / 2 + i * h / n + .0004), r, h / n - .0008, 14, b=.0007)
    if a.L == 0 and finial:
        for s, ax in ((1, "z"), (-1, "-z")): a.lathe(mat, [(r * .55, 0), (r * .8, .0015), (r * .7, .0045), (r * .35, .0065), (0, .007)], 12, (x, y, z + s * h / 2 - s * .0006), ax, crease=60)


def closer(a, x, yl, yf, ztop, side=1, to=1, mat="alu_silver", zrail=None):
    """overhead closer with slide rail. x = hinge edge of the leaf, yl/yf = y of the leaf face / frame face, ztop = top of the leaf, to = x direction towards the lock"""
    t = to * side
    zr = (ztop + .014) if zrail is None else zrail
    with side_frame(a, x, 0, 0, side):
        yl, yf = yl * side, yf * side; bx = t * .185
        if a.L == 2: a.box(mat, (bx, yl + .024, ztop - .075), (.25, .048, .06), 0); return
        with a.at(bx, yl, ztop - .045, rx=90): a.extrude(mat, rrect(.25, .06, .008, a.seg(4, 2)), -.046, 0, b=.004, top=False)
        if a.L == 0:
            for q in (-1, 1): a.box("alu_dark", (bx + q * .1272, yl + .0215, ztop - .0755), (.0045, .041, .061), .0015)
        rx = t * .33; a.box(mat, (rx, yf + .0105, zr), (.44, .021, .021), .0025); a.box("metal_black", (rx, yf + .0105, zr - .0006), (.41, .008, .002), 0) if a.L == 0 else None
        sx, ex, za = bx + t * .075, rx + t * .11, (ztop - .015 + zr) / 2 - .0015  # spindle, slider
        a.cyl(mat, (sx, yl + .023, ztop - .016), .009, zr - ztop + .013, 14, b=.001)
        d = V3(ex - sx, yf + .0105 - yl - .023, 0); l = np.linalg.norm(d)
        with a.at(sx, yl + .023, za - .0035, rz=math.degrees(math.atan2(d[1], d[0]))): a.extrude(mat, rrect(l + .02, .02, .0099, a.seg(6, 2), c=(l / 2, 0)), 0, .007, b=.001)
        if a.L == 0: a.cyl(mat, (ex, yf + .0105, za), .0065, zr - za, 12)


def panel_xz(a, mat, ring, y, t, side=1, holes=(), **k):
    """plate parallel to the xz plane: ring in (x, z), back face at y, thickness t towards `side`"""
    if side > 0:
        with a.at(0, y, 0, rx=90): a.extrude(mat, ring, -t, 0, holes=holes, **k)   # local z = -y
    else:
        with a.at(0, y, 0, rx=90): a.extrude(mat, ring, 0, t, holes=holes, **k)


def reeded(a, mat, x0, x1, yf, z0, z1, pitch=.032, depth=.011, back=.012, side=1, gap=.0022, caps=True):
    """reeded (half-round fluted) timber front as one closed board; yf = tips of the reeds, facing +y (side=1) or -y"""
    n = max(1, int(round((x1 - x0) / pitch))); q = (x1 - x0) / n; r = (q - gap) / 2; m = (5, 2, 0)[a.L]; yb = yf - side * depth; P = []
    if m == 0: a.box(mat, ((x0 + x1) / 2, (yf + yb - side * back) / 2, z0), (x1 - x0, depth + back, z1 - z0), 0, grain="z"); return
    for i in range(n):
        c = x0 + q * (i + .5); P.append((c - q / 2, yb))
        for k in range(m + 1): t = PI * (1 - k / m); P.append((c + r * cos(t), yb + side * (.0006 + (depth - .0006) * sin(t))))
    P += [(x1, yb), (x1, yb - side * back), (x0, yb - side * back)]
    a.extrude(mat, P, z0, z1, b=.001 if a.L == 0 else 0, crease=50, top=caps, bot=caps, grain="z")


# ------------------------------------------------------------------ flat graphics (viewer coordinates: u = right, v = up; the plane faces local +y)
from furniture_service_glyphs import CAP, G as _G  # noqa: E402  own stroke alphabet


def flat(a, mat, ring, y=0.0, holes=(), u=0.0, v=0.0, s=1.0, lod=0):
    """flat polygon on a local xz plane, readable from +y; stays readable in mirrored (right-hand) assets"""
    if a.L > lod: return
    rs = [np.array(ring, float)[:, :2] * s + (u, v)] + [np.array(h, float)[:, :2] * s + (u, v) for h in holes]; P = np.concatenate(rs)
    if np.linalg.det(a.M[-1][:3, :3]) < 0: P = P * (-1, 1)
    T = tri2(P, [len(r) for r in rs])
    a.add(mat, np.c_[-P[:, 0], np.full(len(P), y), P[:, 1]], np.tile((0, 1.0, 0), (len(P), 1)), P, T)


def text(a, mat, s, h, u=0.0, v=0.0, y=0.0, align="c", track=0.0, lod=0):
    """lettering with cap height h, baseline v; Hebrew strings are given in logical order"""
    if a.L > lod: return
    if any("א" <= c <= "ת" for c in s): s = s[::-1]
    k = h / CAP; w = [_G[c]["adv"] * k + track for c in s]; W = sum(w) - track; p = u - (W / 2 if align == "c" else 0 if align == "l" else W)
    for c, q in zip(s, w):
        for o, hs in _G[c]["p"]: flat(a, mat, o, y, hs, p, v, k, lod)
        p += q
    return W


def blob(parts):
    """union of circles (c, r) and tapered limbs (p, q, r0, r1) -> list of rings"""
    from shapely.geometry import Point; from shapely.ops import unary_union
    g = []
    for q in parts:
        if len(q) == 2: g.append(Point(q[0]).buffer(q[1], 6))
        else: g.append(Point(q[0]).buffer(q[2], 5).union(Point(q[1]).buffer(q[3], 5)).convex_hull)
    m = unary_union(g).simplify(.004); return [list(p.exterior.coords)[:-1] for p in (m.geoms if hasattr(m, "geoms") else [m])]


def running_man():
    """original pictogram in a unit box, runs to the right"""
    n, hp = (.40, .73), (.31, .47)
    return blob([((.47, .89), .082), (n, hp, .088, .080), (n, (.57, .60), .044, .038), ((.57, .60), (.68, .71), .038, .032), (n, (.20, .69), .044, .038), ((.20, .69), (.13, .53), .038, .032),
                 (hp, (.51, .38), .068, .052), ((.51, .38), (.50, .13), .050, .040), ((.50, .13), (.60, .11), .038, .028), (hp, (.24, .25), .068, .052), ((.24, .25), (.03, .19), .050, .038), ((.03, .19), (-.01, .10), .036, .026)])


def flame():
    return [[(.50, 0), (.74, .06), (.90, .24), (.90, .46), (.80, .64), (.70, .56), (.72, .74), (.60, .92), (.44, 1.0), (.50, .84), (.42, .70), (.28, .56), (.24, .66), (.12, .50), (.08, .28), (.22, .08)]]


def hose_sign(a, s=.20, t=.003):
    """fire hose sign, white on red: square plate with its back on y = 0, centred on the local origin; the pictogram stays at LOD1"""
    if a.L == 2: a.box("door_red", (0, t / 2, -s / 2), (s, t, s), 0, skip="y"); return
    a.extrude_y("door_red", rrect(s, s, .04 * s, a.seg(4, 1)), 0, t, b=.0006 if t > .002 else 0)
    k, q, n, m = s / .20, *((3, 32, 24) if a.L == 0 else (1, 14, 8)); w = lambda ring, holes=(), u=0, v=0, z=k: flat(a, "label_white", ring, t + (.0008 if a.L == 0 else .0020), holes, u, v, z, lod=1); ring = lambda r, n: np.array(circle(r, n)) + (.038, .010)
    w(rrect(.186, .186, .005, q), [rrect(.178, .178, .004, q)[::-1]]); [w(f, u=-.080 * k, v=-.055 * k, z=.080 * k) for f in flame()]
    w(ring(.040, n), [ring(.029, n)[::-1]]); w(ring(.014, m)); w([(.067, .010), (.078, .010), (.078, -.055), (.067, -.055)]); w([(.060, -.055), (.085, -.055), (.078, -.072), (.067, -.072)])


def seg7(a, mat, ch, h, u=0.0, v=0.0, y=0.0, lod=0):
    """seven-segment digit, width = .55 h"""
    if a.L > lod: return
    on = {"0": "abcdef", "1": "bc", "2": "abged", "3": "abgcd", "4": "fgbc", "5": "afgcd", "6": "afgedc", "7": "abc", "8": "abcdefg", "9": "abcdfg", "-": "g"}[ch]; w, t = .55 * h, .075 * h
    H = lambda z: [(t * .7, z), (t * 1.5, z + t * .8), (w - t * 1.5, z + t * .8), (w - t * .7, z), (w - t * 1.5, z - t * .8), (t * 1.5, z - t * .8)]
    V = lambda x, z: [(x, z + t * .7), (x + t * .8, z + t * 1.5), (x + t * .8, z + h / 2 - t * 1.5), (x, z + h / 2 - t * .7), (x - t * .8, z + h / 2 - t * 1.5), (x - t * .8, z + t * 1.5)]
    S = dict(a=H(h), g=H(h / 2), d=H(0), b=V(w, h / 2), c=V(w, 0), e=V(0, 0), f=V(0, h / 2))
    for k in on: flat(a, mat, S[k], y, (), u - w / 2, v, 1, lod)
