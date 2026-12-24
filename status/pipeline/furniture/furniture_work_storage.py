"""cabinet_low, cabinet_tall, shelf_wall, lockers. Doors / open side look to +y, the back stands against the wall (-y)."""
from furniture_work_props import *

T = .019            # board thickness


def handle(a, c, L=.160, vertical=True, off=.028, s=.0085, m="metal_black"):
    """square D-pull on a front at height c = (x, y of the front plane, z centre)"""
    x, y, z = c
    if a.L == 2: a.box((x, y + off * .5, z - (L / 2 if vertical else s / 2)), (s, off, L) if vertical else (L, off, s), m, r=0); return
    p = [(x, y - .001, z - L / 2), (x, y + off - s / 2, z - L / 2), (x, y + off - s / 2, z + L / 2), (x, y - .001, z + L / 2)] if vertical else [(x - L / 2, y - .001, z), (x - L / 2, y + off - s / 2, z), (x + L / 2, y + off - s / 2, z), (x + L / 2, y - .001, z)]
    a.sweep(fillet(p, .0050, a.q(3, 1)), rrect(s, s, .0012, a.q(1, 0)), m, up=(1, 0, 0) if vertical else (0, 0, 1), caps=(False, False), angle=40)


def front(a, x0, x1, z0, z1, y, m="laminate_white", t=T, gap=.003, grain="z"):
    """door / drawer front between the grid lines, outer plane at y"""
    w, h = x1 - x0 - gap, z1 - z0 - gap
    with a.face(((x0 + x1) / 2, y, (z0 + z1) / 2), "+y"): a.slab(rrect(w, h), [(.0008, -t), (0, -t + .0008), (0, -.0010), (.0010, 0)] if a.L == 0 else [(0, -t), (0, -.001), (.001, 0)] if a.L == 1 else [(0, -t), (0, 0)], m, caps=(False, True), grain="y" if grain == "z" else "x")


def carcass(a, W, D, z0, z1, xs, yf, m="laminate_white", back=True):
    """sides, bottom, top and uprights at the inner grid lines xs; front edge at yf - T"""
    r = a.q(.0010, 0, 0); y0, y1 = -D / 2, yf - T - .0020; yc, d = (y0 + y1) / 2, y1 - y0
    if a.L == 2: a.box((0, yc, z0), (W, d, z1 - z0), m, r=0); return
    for s in (-1, 1): a.box((s * (W / 2 - T / 2), yc, z0), (T, d, z1 - z0), m, r=r, grain="z")
    for z in (z0, z1 - T): a.box((0, yc, z), (W - 2 * T, d, T), m, r=r)
    for x in xs: a.box((x, yc + .0085, z0 + T), (T, d - .017, z1 - z0 - 2 * T), m, r=r, grain="z")
    if back: a.box((0, y0 + .012, z0 + T), (W - 2 * T, .008, z1 - z0 - 2 * T), m, r=0)


def plinth(a, W, D, h, yf, inset=.045):
    y0, y1 = -D / 2 + .010, yf - inset; a.box((0, (y0 + y1) / 2, .002), (W - .040, y1 - y0, h), "metal_black", r=a.q(.0015, 0, 0))
    if a.L == 0: [a.cyl((sx * (W / 2 - .08), y, 0), .018, .006, "plastic_black", 14) for sx in (-1, 1) for y in (y0 + .05, y1 - .05)]


def dark(a, x0, x1, z0, z1, y):
    """black plane behind the door gaps"""
    a.box(((x0 + x1) / 2, y - T - .0075, z0), (x1 - x0, .004, z1 - z0), "plastic_black", r=0)


@asset("cabinet_low", stretch="w", note="two-door sideboard, oak top at z = 0.75, doors +y")
def cabinet_low(a):
    W, D, H, zp = 1.2, .45, .750, .062; yf = D / 2 - .0040; zt = H - .024
    plinth(a, W, D, zp, yf); carcass(a, W, D, zp, zt - .0060, (0,), yf)
    a.box((0, -.004, zt - .0070), (W - .030, D - .034, .0080), "metal_black", r=0)                     # shadow gap
    a.slab(rrect(W, D, .002, a.q(1, 0, 0)), [(.0010, zt), (0, zt + .0010), (0, H - .0016), (.0016, H)] if a.L == 0 else [(0, zt), (0, H - .001), (.001, H)] if a.L == 1 else [(0, zt), (0, H)], "wood_oak", grain="x")
    if a.L < 2: dark(a, -W / 2 + T, W / 2 - T, zp + .010, zt - .012, yf)
    for x0, x1 in ((-W / 2, 0), (0, W / 2)): front(a, x0, x1, zp, zt - .0045, yf)
    for s in (-1, 1): handle(a, (s * .034, yf, zt - .150), .190)
    if a.L == 0:
        lock(a, (-.034, yf, zt - .290))


@asset("cabinet_tall", stretch="w", note="tall cabinet: full-height door on one side, oak-lined niche with files on the other; doors and niche +y")
def cabinet_tall(a):
    W, D, H, zp = 1.0, .45, 2.100, .062; yf = D / 2 - .0040; xm = 0; za, zb = .772, 1.532
    plinth(a, W, D, zp, yf); y1 = yf - T - .002; y0 = -D / 2
    if a.L == 2: a.box((-.25, (y0 + y1) / 2, zp), (.5, y1 - y0, H - zp), "laminate_white", r=0); [a.box((.25, (y0 + y1) / 2, p), (.5, y1 - y0, q - p), "laminate_white", r=0) for p, q in ((zp, za), (zb, H))]; a.brick((0, y0, za), (.5, y0 + .040, zb), back="laminate_white", front="wood_oak"); a.brick((0, y0, za), (W / 2, yf, zb), right="laminate_white"); a.brick((W / 2 - .016, y0, za), (W / 2, yf, zb), left="wood_oak", front="wood_oak"); a.brick((0, y0, za), (.018, yf, zb), right="wood_oak", front="wood_oak"); a.brick((0, y0, za - .01), (W / 2, yf, za + .016), top="wood_oak", front="wood_oak"); a.brick((0, y0, zb - .016), (W / 2, yf, zb), bottom="wood_oak", front="wood_oak")
    else: carcass(a, W, D, zp, H, (xm,), yf); dark(a, -W / 2 + T, xm, zp + .01, H - .01, yf); [dark(a, xm, W / 2 - T, p, q, yf) for p, q in ((zp + .01, za - .02), (zb + .02, H - .01))]
    front(a, -W / 2, xm, zp, H - .0015, yf); front(a, xm, W / 2, zp, za, yf); front(a, xm, W / 2, zb, H - .0015, yf)
    handle(a, (xm - .036, yf, 1.060), .260); handle(a, (xm + .036, yf, za - .150), .190); handle(a, (xm + .036, yf, zb + .140), .190)
    if a.L == 0: lock(a, (xm - .036, yf, .880))
    # niche: 15 mm oak lining flush with the doors, one shelf
    t = .015; x0, x1 = xm + .0025, W / 2 - .0015; w, h = x1 - x0, zb - za - .003; z0 = za + .0015; yb = y0 + .030
    if a.L < 2:
        for x in (x0 + t / 2, x1 - t / 2): a.box((x, (yb + yf) / 2, z0), (t, yf - yb, h), "wood_oak", r=a.q(.001, 0), grain="z")
        for z in (z0, z0 + h - t): a.box(((x0 + x1) / 2, (yb + yf) / 2, z), (w - 2 * t, yf - yb, t), "wood_oak", r=a.q(.001, 0))
        a.box(((x0 + x1) / 2, yb + .004, z0 + t), (w - 2 * t, .008, h - 2 * t), "wood_oak", r=0)
    zs = z0 + t + .352; a.box(((x0 + x1) / 2, (yb + yf) / 2 - .008, zs), (w - (2 * t if a.L < 2 else .02), yf - yb - .018, .018), "wood_oak", r=a.q(.001, 0, 0))
    with a.at((0, yf - .034, z0 + t)): [binder(a, x0 + t + .006 + i * .0785, tn) for i, tn in enumerate(("#22354a", "#22354a", "#22354a", "#cfc8ba", "#cfc8ba"))]
    if a.L < 2:
        with a.at((0, yf - .050, zs + .018)): books_row(a, x0 + t + .004, x0 + t + .225, .30, random.Random(21), lean_end=True)
        box_file(a, (x1 - t - .098, .070, zs + .018), .150, .230, .165)
    else: a.box((x0 + .13, .08, zs + .018), (.21, .18, .25), "book_cover", r=0, tint="#8d8779")


@asset("shelf_wall", stretch="w", note="open shelving, black steel frame with oak shelves, styled with books, files, boxes and a plant; open side +y, back to the wall", ao=dict(dist=.28, rays=72))
def shelf_wall(a):
    W, D, H = 1.6, .35, 2.1; s = .025; Z = [.095, .500, .905, 1.310, 1.700, 2.072]; t = .024; X = [-W / 2 + s / 2, 0, W / 2 - s / 2]; Y = [-D / 2 + s / 2, D / 2 - s / 2]; rg = random.Random(5)
    for x in X:
        for y in Y:
            if a.L == 2: a.brick((x - s / 2, y - s / 2, 0), (x + s / 2, y + s / 2, H), front="metal_black", back="metal_black", left="metal_black", right="metal_black"); continue
            a.box((x, y, .006 if a.L == 0 else 0), (s, s, H - (.006 if a.L == 0 else 0)), "metal_black", r=a.q(.0015, 0)); a.cyl((x, y, 0), .010, .007, "plastic_black", 12) if a.L == 0 else None
        if a.L < 2: [a.box((x, 0, z - .020), (s * .8, D - 2 * s, .020), "metal_black", r=0) for z in Z]
    for z in Z:
        if a.L == 2: a.brick((-W / 2 + .002, -D / 2 + .003, z), (W / 2 - .002, D / 2 - .003, z + t), front="wood_oak", back="wood_oak", top="wood_oak", bottom="wood_oak")
        else: a.box((0, 0, z), (W - .004, D - .006, t) if a.L else (W - 2 * s - .002, D - .004, t), "wood_oak", r=a.q(.0012, 0), grain="x")
    if a.L == 0: [a.box((x, 0, z), (s * .9, D - 2 * s - .001, t - .002), "wood_oak", r=0) for x in X[1:2] for z in Z]
    x0, xm, x1 = -W / 2 + s, 0, W / 2 - s; L, R = (x0 + .004, xm - s / 2 - .004), (xm + s / 2 + .004, x1 - .004); yb = .118; at = lambda i, y=yb: a.at((0, y, Z[i] + t))
    if a.L == 2:         # contents as bricks: (shelf, x from, x to, height, material, tint)
        for i, p, q, h, m, tn in ((0, -.771, -.455, .318, "book_cover", "#22354a"), (0, -.455, -.297, .318, "book_cover", "#5c6f62"), (0, .025, .528, .250, "acoustic_felt", None), (1, -.770, -.340, .250, "book_cover", "#8d7f6e"), (1, .459, .774, .318, "book_cover", "#c4b9a8"),
                                  (2, -.765, -.560, .250, "book_cover", "#6f6a62"), (2, -.465, -.335, .175, "ceramic_matte", None), (2, -.285, -.020, .260, "book_cover", "#7a7468"), (2, .020, .370, .260, "book_cover", "#83705f"), (2, .470, .710, .185, "metal_black", None), (3, -.755, -.280, .190, "acoustic_felt", None), (3, .330, .770, .255, "book_cover", "#746e66"),
                                  (4, -.770, -.420, .260, "book_cover", "#8a8478"), (4, .030, .345, .318, "book_cover", "#3a3d40"), (4, .475, .725, .210, "acoustic_felt", None)): a.brick((p, -.075, Z[i] + t), (q, .105, Z[i] + t + h), all=(m, tn), back=("paper", "#c9c3b4") if m == "book_cover" else (m, tn))
        return
    B = ("#22354a", "#22354a", "#22354a", "#22354a", "#5c6f62", "#5c6f62", "#5c6f62")
    with at(0): [binder(a, L[0] + .004 + i * .0790, B[i]) for i in range(6)]; box_file(a, (-.120, -.060, 0), .190, .270, .200)
    with at(0): [box_file(a, (R[0] + .135 + i * .262, -.060, 0), .250, .280, .250) for i in range(2)]; 
    with at(1): e = books_row(a, L[0] + .002, -.330, .30, rg); book_flat(a, .245, .180, .030, "#b0654a", 180, 0, (-.165, -.030), title=((0, .1, .5, .12, GOLD),)); book_flat(a, .225, .165, .022, "#e9e3d6", 176, .0302, (-.168, -.028))
    with at(1): [binder(a, R[1] - .083 - i * .0790, ("#cfc8ba", "#cfc8ba", "#cfc8ba", "#8b2f2f")[i]) for i in range(4)]; pot_plant(a, (.175, -.030, 0), .062, .110, 9, .25)
    with at(2): books_row(a, L[0] + .010, -.560, .28, rg, lean_end=False); vessel(a, (-.400, -.030, 0), [(.030, 0), (.058, .012), (.072, .060), (.066, .110), (.034, .150), (.026, .168), (.032, .182)], "ceramic_matte"); books_row(a, -.285, L[1], .29, rg, lean_end=False)
    with at(2): books_row(a, R[0] + .002, .380, .30, rg); picture(a, (.590, -.070, 0), .240, .190, 9)
    with at(3): box_file(a, (-.640, -.040, 0), .230, .260, .190); box_file(a, (-.395, -.040, 0), .230, .260, .190); sculpture(a, (-.140, -.020, 0), .150)
    with at(3): books_row(a, .330, R[1] - .002, .28, rg); book_flat(a, .260, .195, .034, "#22354a", 180, 0, (.170, -.030)); book_flat(a, .230, .170, .026, "#c39a48", 185, .0342, (.172, -.030)); vessel(a, (.168, -.030, .0604), [(.022, 0), (.034, .006), (.040, .030), (.037, .055), (.030, .062)], "bronze_dark")
    with at(4): books_row(a, L[0] + .002, -.420, .29, rg); pot_plant(a, (-.215, -.020, 0), .070, .120, 11, .20, trail=True)
    with at(4): [binder(a, R[0] + .010 + i * .0790, "#3a3d40") for i in range(4)]; box_file(a, (.600, -.050, 0), .250, .270, .210)


@asset("lockers", stretch="w", note="eight lockers in four columns, digital locks, oak top; doors +y")
def lockers(a):
    W, D, H, zp = 1.2, .45, 1.8, .082; yf = D / 2 - .0040; zt = H - .024; n = 4; X = [-W / 2 + i * W / n for i in range(n + 1)]; Z = [zp, zp + (zt - .0045 - zp) / 2, zt - .0045]
    plinth(a, W, D, zp, yf); carcass(a, W, D, zp, zt - .006, X[1:-1], yf); a.box((0, -.004, zt - .0070), (W - .030, D - .034, .0080), "metal_black", r=0)
    a.slab(rrect(W, D, .002, a.q(1, 0, 0)), [(.0010, zt), (0, zt + .0010), (0, H - .0016), (.0016, H)] if a.L == 0 else [(0, zt), (0, H)], "wood_oak", grain="x")
    if a.L < 2: dark(a, -W / 2 + T, W / 2 - T, zp + .01, zt - .012, yf)
    acc = {(3, 1), (1, 1), (2, 0)}; k = 0
    for j in (1, 0):
        for i in range(n - 1, -1, -1):               # numbered from the viewer's left (+x) to the right, top row first
            k += 1; ac = (i, j) in acc; front(a, X[i], X[i + 1], Z[j], Z[j + 1], yf, "paint_accent" if ac else "laminate_white")
            if a.L == 2: continue
            xh = X[i] + .046; zh = Z[j + 1] - .300 if j == 0 else Z[j] + .330
            with a.face((xh, yf, zh), "+y"):          # digital lock: rounded plate, knob, status light
                a.slab(rrect(.044, .118, .010, a.q(4, 1)), [(0, -.001), (0, .0060), (.0014, .0078)] if a.L == 0 else [(0, 0), (0, .0078)], "plastic_black", caps=(False, True), angle=45)
                if a.L == 0: a.lathe([(.0152, .0074), (.0152, .0190), (.0136, .0208), (.0040, .0204), (0, .0204)], "steel_brushed", 22, c=(0, -.030, 0), angle=38); a.box((0, -.030 + .0050, .0202), (.0016, .0080, .0008), "plastic_black", r=0); a.box((0, .044, .0076), (.0050, .0024, .0006), "screen_ui_green" if k % 3 else "screen_ui_red", r=0); [a.cyl((u * .0115, .024 - v * .0095, .0077), .0033, .0006, "plastic_grey", 8) for u in (-1, 0, 1) for v in range(3)]
            with a.face((X[i + 1] - .046, yf, Z[j + 1] - .056), "+y"):
                if a.L == 0: numerals(a, f"{k:02d}", .030, *(("plastic_white", None) if ac else ("plastic_grey", "#ececec")), z=.0005)      # no palette slot: grey reads on white and on dark laminate
            if a.L == 0:                              # ventilation slots at the foot of the door
                with a.face(((X[i] + X[i + 1]) / 2, yf, Z[j] + .046), "+y"): [a.flat(rrect(.0560, .0040, .0019, 3, (0, q * .0095)), "plastic_black", .0004) for q in (-1, 0, 1)]


if __name__ == "__main__": run()
