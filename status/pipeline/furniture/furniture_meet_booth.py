"""Phone booth: rounded one-piece shell, framed glass door on the +y side, felt lined cabin with shelf, stool, light and ventilation.

    python3 status/pipeline/furniture/furniture_meet_booth.py
"""
from furniture_meet_kit import *
from furniture_meet_wall import fillet, stand, vslab, ydisc


def tube(name, rows, material, angle=40, close=True, uv=None, grain=False):
    """skin through closed x-z outlines: rows = [(outline Nx2, y)...]; outward when the outline is CCW seen from the front (+y) and y decreases"""
    G = np.array([np.c_[-P[:, 0], np.full(len(P), y), P[:, 1]] for P, y in rows]).transpose(1, 0, 2); return weight_normals(grid(name, G, material, close_u=True, angle=angle, uv=uv, flip=True))


def port(w, h, r, n, zc, d=0.): return rrect(w - 2 * d, h - 2 * d, max(.002, r - d), n, 0, zc)


def ring_frame(name, O, I, y0, y1, material, c=.0015):
    """profiled frame between two outlines (same point count), front at y1, back at y0; rounded edges"""
    m = lambda f: O * (1 - f) + I * f; w = float(np.linalg.norm((O - I), axis=1).mean()); f = c / w
    return tube(name, [(O, y0), (O, y1 - c), (m(f), y1), (m(1 - f), y1), (I, y1 - c), (I, y0), (O, y0)][::-1], material, 40)      # closed at the back as well: shadow passes draw back faces


@asset("phone_booth", note="single phone booth, glass door on +y (hinged at -x, handle at +x), shelf at the rear wall, stool inside; outer size 1.00 x 1.00 x 2.25", ao=dict(dist=.30, floor=.3, lo=.34))
def phone_booth(L):
    W, D, H, z0 = 1.000, .985, 2.250, .035; yf, yb = .4950, -.4900; h = H - z0; zc = z0 + h / 2; R, t = .085, .058; n = (6, 3, 1)[L]; objs = []; skin = "laminate_white"
    O = lambda d=0.: port(W, h, R, n, zc, d); iw, ih = W - 2 * t, h - 2 * t; zf = z0 + t; I = lambda d=0.: port(iw, ih, R - t + .012, n, zc, d)
    if L == 2:
        objs += [tube("shell", [(O(), yf), (O(), yb)], skin), tube("front", [(I(), yf - .03), (I(), yf), (O(), yf)], skin), tube("in", [(I(), yb + .06), (I(), yf - .03)], "acoustic_felt")]; b = O(); m = len(b)
        objs.append(mesh("rear", np.c_[-b[:, 0], np.full(m, yb), b[:, 1]], [list(range(m))[::-1]], skin, np.c_[-b[:, 0], b[:, 1]], 30)); b = I(); objs.append(mesh("rin", np.c_[-b[:, 0], np.full(m, yb + .06), b[:, 1]], [list(range(m))], "acoustic_felt", np.c_[-b[:, 0], b[:, 1]], 30))
        g = I(.030); x, za, zb = iw / 2 - .030, zf + .030, zf + ih - .030; objs.append(ring_frame("frame", I(), I(.040), yf - .045, yf - .012, "metal_black", .001)); objs.append(glass_pane("glass", (x, yf - .030, za), (-x, yf - .030, za), (-x, yf - .030, zb), (x, yf - .030, zb)))
        return objs + [box("shelf", (0, yb + .20, .985), (iw - .02, .28, .03), "wood_oak", 0), box("seat", (0, .10, .60), (.34, .34, .07), "fabric_a", 0), box("post", (0, .10, zf), (.05, .05, .52), "metal_black", 0), box("base", (0, 0, 0), (W - .12, D - .12, z0), "plastic_black", 0)]
    # shell: front lip, outer skin with two joints, rounded rear edge
    lip = .010 if L == 0 else .006; rows = [(I(), yf - .055), (I(), yf - lip)] + ([(I(-lip * .29), yf - lip * .29)] if L == 0 else []) + [(I(-lip), yf), (O(lip), yf)] + ([(O(lip * .29), yf - lip * .29)] if L == 0 else []) + [(O(), yf - lip)]
    if L == 0:
        for y in (.165, -.165): rows += [(O(), y + .0022), (O(.0035), y + .0008), (O(.0035), y - .0008), (O(), y - .0022)]     # panel joints
    rb = .022; rows += [(O(), yb + rb), (O(rb * .29), yb + rb * .29), (O(rb), yb)] if L == 0 else [(O(), yb + rb), (O(rb), yb)]
    objs.append(tube("shell", rows, skin, 35)); b = O(rb); m = len(b)
    if L == 0:    # rear cover: set in, with a vent at the top
        c = O(.055); d = O(.0575); objs.append(tube("rearrim", [(b, yb), (c, yb), (c, yb + .004), (d, yb + .004), (d, yb + .0010)], skin, 35)); b = d; m = len(b); objs.append(mesh("rear", np.c_[-b[:, 0], np.full(m, yb + .0010), b[:, 1]], [list(range(m))[::-1]], skin, np.c_[-b[:, 0], b[:, 1]], 30))
        for i in range(9): objs.append(bar(f"rvent{i}", (0, yb + .0004, 1.98 - i * .013), (.46, .0040, .0060), "metal_black", 0))
        objs.append(bar("inlet", (.36, yb - .0010, .150), (.066, .012, .046), "plastic_black", .002))
    else: objs.append(mesh("rear", np.c_[-b[:, 0], np.full(m, yb), b[:, 1]], [list(range(m))[::-1]], skin, np.c_[-b[:, 0], b[:, 1]], 30))
    # cabin: felt lining with sewn panel joints, carpeted floor
    yr = yb + .060; J = [.20, -.06, -.30] if L == 0 else []; rows = [(I(.012), yf - .075)]
    for y in J: rows += [(I(.012), y + .0050), (I(.0085), y), (I(.012), y - .0050)]
    rows += [(I(.012), yr + .012), (I(.018), yr + .003), (I(.026), yr)] if L == 0 else [(I(.012), yr)]; objs.append(tube("lining", rows[::-1], "acoustic_felt", 40)); b = I(.026 if L == 0 else .012); m = len(b)
    for k, (z1, z2) in enumerate(((b[:, 1].min(), 1.02), (1.02, b[:, 1].max()))):      # rear lining in two panels
        P = np.array([p for p in clip_band(b, z1 + (.003 if k and L == 0 else 0), z2 - (.003 if not k and L == 0 else 0))]); objs.append(mesh(f"rearin{k}", np.c_[-P[:, 0], np.full(len(P), yr + (.0005 if L == 0 else 0)), P[:, 1]], [list(range(len(P)))], "acoustic_felt", np.c_[-P[:, 0], P[:, 1]], 30))
    if L == 0: objs.append(bar("seam", (0, yr - .002, 1.016), (iw - .05, .002, .008), "plastic_black", 0))
    objs.append(bar("carpet", (0, (yr + yf - .075) / 2, zf + .0115), (iw - .030, yf - .075 - yr - .004, .006), "carpet_grey", .002 if L == 0 else 0, grain="x"))
    # fixed frame, door leaf, glass
    fy = yf - .012; objs.append(ring_frame("frame", I(-.001), I(.020), fy - .060, fy - .002, "metal_black")); a0, a1 = .0232, .0600; objs.append(ring_frame("sash", I(a0), I(a1), fy - .042, fy, "metal_black")); x, za, zb = iw / 2 - a1 + .008, zf + a1 - .008, zf + ih - a1 + .008; yg = fy - .021
    objs.append(glass_pane("glass", (x, yg, za), (-x, yg, za), (-x, yg, zb), (x, yg, zb), t=.008))
    if L < 2:
        objs.append(tube("rebate", [(I(.010), fy - .050), (I(.010), fy - .0435), (I(.036), fy - .0435), (I(.036), fy - .050), (I(.010), fy - .050)][::-1], "rubber_black", 40))      # closes the slit between frame and leaf
    if L == 0:
        objs.append(tube("gasket", [(I(a1 - .001), yg - .010), (I(a1 + .0045), yg - .0085), (I(a1 + .0045), yg + .0065), (I(a1 - .001), yg + .008), (I(a1 - .001), yg - .010)], "rubber_black", 40))
        for z in (zf + .22, zf + ih / 2, zf + ih - .22):   # hinges at -x (seen from the front: right)
            objs.append(cylinder(f"hinge{z:.2f}", (-iw / 2 + .0216, fy + .0025, z - .045), .0075, .090, "metal_black", 14)); objs.append(bar(f"hleaf{z:.2f}", (-iw / 2 + .0216, fy - .001, z - .042), (.040, .0036, .084), "metal_black", .0008))
    xh = iw / 2 - .042; pts = [(xh, fy - .002, .90), (xh, fy + .046, .90), (xh, fy + .046, 1.26), (xh, fy - .002, 1.26)]
    objs.append(sweep("handle", fillet(np.array(pts), .016, (4, 1)[L]), circle(.0095, (12, 5)[L]), "metal_white", start=(1, 0, 0), angle=50)); objs.append(cylinder("handlecore", (xh, fy + .046, .945), .0128, .270, "wood_oak", (18, 6)[L])); uv_grain(objs[-1], "z")
    # shelf with radiused front corners, upstand rail, socket module
    zs = .985; sw = iw - .030; sh = np.array([(-sw / 2, yr + .002), (sw / 2, yr + .002), *arc2(sw / 2 - .06, yr + .290 - .06, .06, 0, 90, (5, 2)[L]), *arc2(-sw / 2 + .06, yr + .290 - .06, .06, 90, 180, (5, 2)[L])]); objs.append(slab("shelf", sh, [(.002, zs), (0, zs + .002), (0, zs + .020), (.002, zs + .022)] if L == 0 else [(0, zs), (0, zs + .022)], "wood_oak", grain="x"))
    if L == 0:
        for s in (-1, 1): objs.append(prism(f"brk{s}", np.array([(0, 0), (.20, 0), (.20, .014), (.02, .10), (0, .10)]), -.002, .002, "metal_black", .0005)); q = objs[-1]; q.data.transform(Matrix(((0, 0, -1, s * .30), (1, 0, 0, yr + .003), (0, -1, 0, zs - .0005), (0, 0, 0, 1))))
        objs.append(bar("socket", (.225, yr + .008, zs + .080), (.165, .014, .080), "plastic_white", .003, 2)); 
        for i in (0, 1):      # two sockets with three round pin holes
            sx = .225 + (i - .5) * .072; objs.append(ydisc(f"so{i}", sx, zs + .120, yr + .0152, [(.0215, 0), (.0215, .0008), (.0200, .0010), (.0190, .0003)], "plastic_grey", 20)); objs += [ydisc(f"pin{i}{q}", sx + a, zs + .120 + b, yr + .0155, [(.0024, 0), (.0024, .0003)], "plastic_black", 6) for q, (a, b) in enumerate(((-.0085, .0045), (.0085, .0045), (0, -.0085)))]
        objs.append(bar("switch", (-.27, yr + .006, zs + .110), (.056, .010, .056), "plastic_white", .002)); objs.append(bar("rocker", (-.27, yr + .0112, zs + .118), (.036, .004, .040), "plastic_white", .0012)); objs.append(bar("hookp", (iw / 2 - .0170, .02, 1.70), (.010, .030, .060), "metal_white", .002)); objs.append(sweep("hook", spline([(iw / 2 - .022, .02, 1.728), (iw / 2 - .052, .02, 1.724), (iw / 2 - .062, .02, 1.746)], 8), circle(.0045, 8), "metal_white", angle=60))
    # ceiling: light ring, ventilation slots
    zt = zf + ih - .012
    if L == 0:
        objs.append(tubez("lampring", [(.165, zt + .001), (.165, zt - .014), (.160, zt - .018), (.150, zt - .018), (.146, zt - .014)], "metal_white", 40)); objs.append(lathe("lamp", [(.1465, zt - .0150), (.1465, zt - .0140)], "lamp_office", 40, 30))
        for i in range(10): objs.append(bar(f"cv{i}", (0, .235 + i * .0105, zt - .0030), (.36, .0052, .0045), "metal_black", 0))
    else: objs.append(lathe("lamp", [(.150, zt - .016), (.150, zt - .001)], "lamp_office", 10, 30))
    # stool: weighted disc, column, foot ring, padded round seat
    c = (.02, .115); fz = zf + .0175; s = (36, 12)[L]
    objs.append(lathe("sbase", [(.186, 0), (.190, .003), (.190, .0065), (.184, .0095), (.050, .0165), (.030, .024), (.0262, .034)] if L == 0 else [(.19, 0), (.187, .009), (.0265, .026)], "metal_black", s, 45, (*c, fz), close_top=False)); objs.append(lathe("scol", [(.0255, .020), (.0255, .300), (.0180, .302), (.0180, .555)] if L == 0 else [(.024, .02), (.020, .555)], "metal_black", (18, 6)[L], 40, (*c, fz), close_top=False))
    if L == 0:
        a = np.linspace(0, 2 * math.pi, 40, endpoint=False); objs.append(sweep("footring", np.c_[c[0] + .150 * np.cos(a), c[1] + .150 * np.sin(a), np.full(40, fz + .215)], circle(.0085, 8), "metal_black", closed=True, start=(0, 0, 1), angle=60)); [objs.append(sweep(f"spoke{k}", np.array([(c[0] + r * math.cos(k * 2.0944), c[1] + r * math.sin(k * 2.0944), fz + .215) for r in (.02, .148)]), circle(.006, 8), "metal_black", start=(0, 0, 1), angle=60)) for k in range(3)]
        objs.append(lathe("splate", [(.030, .535), (.125, .552), (.150, .556)], "metal_black", 24, 40, (*c, fz), close_bottom=False)); seam = lambda q, z: .0012 * float(fbm(np.array([math.cos(q)]), np.array([math.sin(q)]), "stool", 2, 1.2)[0])
        objs.append(lathe("seat", [(.158, .554), (.170, .560), (.1765, .572), (.1775, .600), (.1745, .614)], "fabric_a", s, None, (*c, fz), close_top=False, wob=seam)); objs.append(lathe("seattop", [(.1745, .614), (.160, .6255), (.130, .6345), (.085, .6390), (.040, .6400)], "fabric_a", s, None, (*c, fz), close_bottom=False)); a = np.linspace(0, 2 * math.pi, 36, endpoint=False); objs.append(cord("seatw", np.c_[c[0] + .1755 * np.cos(a), c[1] + .1755 * np.sin(a), np.full(36, fz + .6145)], .0036, "fabric_a", 5))
    else: objs.append(lathe("seat", [(.165, .552), (.177, .580), (.174, .614), (.120, .636)], "fabric_a", s, 60, (*c, fz)))
    # plinth, levelling feet, roof vents and fan cover
    objs.append(bar("plinth", (0, (yf + yb) / 2, .012 if L == 0 else 0), (W - .150, D - .120, z0 - .0115 if L == 0 else z0 + .001), "plastic_black", 0))
    if L == 0:
        for x in (-1, 1):
            for y in (-1, 1): objs.append(lathe(f"foot{x}{y}", [(.024, 0), (.024, .008), (.010, .012), (.010, .020)], "metal_black", 14, 40, (x * .375, (yf + yb) / 2 + y * .385, 0)))
        objs.append(bar("roofbox", (0, -.15, H - .001), (.56, .36, .022), "metal_white", .004, 2))
        for i in range(14): objs.append(bar(f"rv{i}", (0, -.15 + (i - 6.5) * .021, H + .0204), (.44, .0085, .0016), "metal_black", 0))
    return objs


def tubez(name, prof, material, seg):
    """open turned ring (radius, z), outward for a profile running down on the outside and up on the inside"""
    a = np.linspace(0, 2 * math.pi, seg, endpoint=False); return grid(name, np.array([[(r * math.cos(q), r * math.sin(q), z) for r, z in prof[::-1]] for q in a]), material, close_u=True, angle=40)


def arc2(cx, cy, r, a0, a1, n): return [(cx + r * math.cos(rad(a)), cy + r * math.sin(rad(a))) for a in np.linspace(a0, a1, n + 1)]


def clip_band(P, z1, z2):
    """part of a convex x-z outline between two heights"""
    for z, s in ((z1, 1), (z2, -1)):
        out = []
        for a, b in zip(P, np.roll(P, -1, 0)):
            da, db = s * (a[1] - z), s * (b[1] - z)
            if da >= 0: out.append(a)
            if da * db < 0: out.append(a + (b - a) * da / (da - db))
        P = np.array(out)
    return P


if __name__ == "__main__": run()
