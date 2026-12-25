"""Lobby reception desks: the curved stone desk of p11 (bronze logo, LED plinth, lit top edge, equipped staff side) and the straight desk of p12 (brown marble, bronze frame, large gold logo)."""
from furniture_lobby_lib import *

W, D, H = 4.2, 1.1, 1.12            # overall
R, RB = .50, .15                    # front / rear corner radius
CX, CY = 1.62, .17                  # staff cut-out: half width, front limit above the worktop


def outline(L, d=0.0):
    """outer line from the right rear return around the front (+y) to the left rear return, inset by d"""
    x, y = W / 2 - d, D / 2 - d; return fillet([(CX, -y), (x, -y), (x, y), (-x, y), (-x, -y), (-CX, -y)], [0, RB - d, R - d, R - d, RB - d, 0], [0, (8, 4, 1)[L], (18, 9, 3)[L], (18, 9, 3)[L], (8, 4, 1)[L], 0])


def u_plate(L, d, cy, cx=CX):
    """plan of a U-shaped plate: outline inset by d minus the staff cut-out"""
    o = Polygon(outline(L, d)); r = .06; c = Polygon(fillet([(-cx, -1), (cx, -1), (cx, cy), (-cx, cy)], [0, 0, r, r], (6, 3, 1)[L], True)); return o.difference(c)


def workplace(L, key="wp"):
    """24 inch monitor with a silver back, keyboard and mouse; origin on the worktop under the screen, the user sits at -y"""
    A = "alu_silver"; w, h, z0 = .545, .322, .165; tilt = lambda p: p.rx(-5, (0, 0, z0)); face = lambda x0, x1, za, zb, m, y: quad((x0, y, z0 + za), (x1, y, z0 + za), (x1, y, z0 + zb), (x0, y, z0 + zb), m)
    if L == 2: return group([face(-w / 2, w / 2, 0, h, "screen_ui_navy", -.008), cbox((0, 0, z0), (w, .012, h), A, 0, faces="Y")], tilt)
    o = [cbox((0, 0, z0), (w, .011, h), A, (.003, 0)[L]), cbox((0, .013, z0 + .055), (.34, .018, .21), A, (.007, 0)[L], faces="xXYzZ"), face(-w / 2 + .003, w / 2 - .003, .003, h - .003, "screen_off", -.0060), face(-w / 2 + .011, w / 2 - .011, .017, h - .011, "screen_ui_navy", -.0064)]
    if L == 0:                                                                 # visitor list on the screen
        y = -.0068; o += [face(-.245, .080, .035, .285, "screen_ui_white", y), face(-.245, .080, .268, .285, "screen_ui_gold", y - .0004), face(.100, .245, .160, .285, "screen_ui_mid", y), face(.100, .245, .035, .145, "screen_ui_grey", y), face(.112, .165, .085, .133, "screen_ui_green", y - .0004)]
        o += [face(-.232, -.232 + g, .248 - .024 * i, .255 - .024 * i, "screen_ui_grey" if i % 3 else "screen_ui_blue", y - .0004) for i, g in enumerate((.21, .27, .18, .25, .23, .29, .16, .24))]
    group(o, tilt); o += [cbox((0, .030, .004), (.060, .010, z0 + .13), A, (.003, 0)[L]), cbox((0, .012, 0), (.215, .175, .007), A, (.0025, 0)[L], faces="xXyYZ" if L else "xXyYzZ")]
    ky = -.215; o.append(cbox((0, ky, 0), (.428, .118, .010), A, (.003, 0)[L], faces="xXyYZ" if L else "xXyYzZ"))
    if L: return o + [cbox((0, ky, .010), (.410, .102, .003), "plastic_white", 0, faces="xXyYZ")]
    for j, n in enumerate((14, 14, 13, 12, 8)):                                # keys, one thin block each
        ws = np.ones(n); ws[-1] += 14.4 - n - (4.4 if n == 8 else 0); ws[3 if n == 8 else 0] += 4.4 if n == 8 else 0; e = np.r_[0, np.cumsum(ws)] / ws.sum() * .410 - .205
        o += [cbox(((a + b) / 2, ky + .0415 - .0207 * j, .0095), (b - a - .0025, .0182, .0035), "plastic_white", 0, faces="xXyYZ") for a, b in zip(e[:-1], e[1:])]
    o.append(rbox((-.292, ky, 0), (.060, .106, .031), .0145, "plastic_white", 3)); return o


def staff(L, CX=CX, yb=-.545):
    """equipped rear side for a desk front at y = +0.55: pigeon holes under the transaction top, worktop, drawer pedestals; CX = half inner width, yb = rear edge of the side linings"""
    N, G = "wood_walnut", "gold_brushed"; o = []
    o.append(cbox((0, .33, .745), (2 * CX, .012, .340), N, 0, grain=0, faces="yY"))                      # rear wall of the pigeon holes
    o.append(cbox((0, .25, 1.0835), (2 * CX, .17, .024), N, .001, grain=0, key="sof"))
    n = 6 if L == 0 else 3
    for i in range(n + 1): x = -CX + .011 + (2 * CX - .022) * i / n; o.append(cbox((x, .245, .77), (.018, .172, .3135), N, .0012 if L == 0 else 0, grain=2, key=f"dv{i}"))
    o.append(cbox((0, .245, .765), (2 * CX, .172, .014), N, .0012 if L == 0 else 0, grain=0, key="bs"))
    if L == 0:
        o.append(cbox((0, .25, .925), (2 * CX, .15, .012), N, .001, grain=0, key="sh"))
        q = rng("desk-props"); cols = ["#d9d4c8", "#e9e6df", "#8c98a2", "#c9a27a", "#f2efe8", "#59636b"]
        for i in range(6):
            x = -CX + .28 + .54 * i
            for z in (.779, .937):
                if q.random() < .3: continue
                h = q.uniform(.012, .05); w = q.uniform(.21, .3); o.append(cbox((x + q.uniform(-.08, .08), .252, z), (w, .14, h), "lobby_prop_matte", .001).tint(cols[q.integers(6)]))
    # end blocks: inner cheeks and rear stiles
    for sx in (-1, 1): o.append(cbox((sx * (CX + .009), (yb + .336) / 2, .0), (.018, .336 - yb, 1.108), N, .001, grain=2, key=f"ck{sx}", faces="xXyZ"))
    # worktop with front lip, legs-free knee space, modesty panel
    o.append(cbox((0, -.105, .71), (2 * CX, .60, .032), N, .003, grain=0, key="wt")); o.append(cbox((0, .40, .0), (2 * CX, .02, .75), N, 0, grain=2, faces="y")); o.append(cbox((0, .30, .742), (2 * CX, .22, .012), N, 0, grain=0, faces="yZ"))
    for sx in (-1, 1):                                                                                                # drawer pedestals
        x = sx * (CX - .227); o.append(cbox((x, -.03, .06), (.45, .62, .648), "laminate_dark", .002, faces="xXyzZ")); o.append(cbox((x, -.0, .0), (.40, .52, .06), "metal_black", 0, faces="xXy"))
        for i, (z, h) in enumerate(((.066, .298), (.368, .164), (.536, .164)) if L == 0 else ((.066, .634),)): o.append(cbox((x, -.349, z), (.444, .018, h), N, .002, grain=0, key=f"dr{sx}{i}")); o.append(cbox((x, -.3635, z + h - .034), (.16, .012, .012), G, .002)) if L == 0 else None
    if L == 0:
        for x in (-.47, .47): o.append(lathe([(.033, .742), (.031, .7455), (.022, .7455), (.021, .7435), (0, .7435)], 20, "metal_black").move(x, .10))
    o.append(sweep([(CX - .02, .175, 1.074), (-CX + .02, .175, 1.074)], [(-.004, -.004), (.004, -.004), (.004, .004), (-.004, .004)], "lobby_led0"))   # task light under the shelf edge
    for x in (-.75, .75): o += group(workplace(L), lambda p: p.move(x, .050, .742))
    return o


def panels(p, joints, half, key, grout="#6f6252"):
    """split a stone sweep at its V-joints (arc lengths): every panel shows another part of the slab, the joints get a dark filler"""
    u = p.UV[:, :, 0].mean(1); J = np.asarray(joints); k = np.searchsorted(J, u); g = np.abs(u[:, None] - J[None]).min(1) < half; off = np.stack([rnd_off(f"{key}{i}") * (1.6, 1.6) for i in range(len(J) + 1)]); part = lambda m: Piece(p.P, p.T[m], p.UV[m], p.mat, p.sa, p.w)
    p.UV = p.UV + off[k][:, None]; return [part(~g), part(g).tint(grout)]


def slab_top(poly, z, cuts, half, key, mat, grout="#6f6252"):
    """upper face of a stone plate laid in pieces: cuts = [((x, y), (x, y))…] straight joints along x or y; V-joints of width 2 * half with dark filler, veins break at every joint"""
    o = []; gaps = [Polygon([(min(a[0], b[0]) - (half if a[0] == b[0] else 0), min(a[1], b[1]) - (half if a[1] == b[1] else 0)), (max(a[0], b[0]) + (half if a[0] == b[0] else 0), min(a[1], b[1]) - (half if a[1] == b[1] else 0)), (max(a[0], b[0]) + (half if a[0] == b[0] else 0), max(a[1], b[1]) + (half if a[1] == b[1] else 0)), (min(a[0], b[0]) - (half if a[0] == b[0] else 0), max(a[1], b[1]) + (half if a[1] == b[1] else 0))]) for a, b in cuts]
    rest = poly
    for g in gaps: rest = rest.difference(g)
    for i, q in enumerate(sorted(getattr(rest, "geoms", [rest]), key=lambda q: (round(q.centroid.x, 2), q.centroid.y))):
        v, t = triangulate(*rings_of(q)); o.append(Piece(np.c_[v, np.full(len(v), z)], t, (v + rnd_off(f"{key}{i}") * 1.6)[t], mat, 30))
    for g in gaps:
        q = g.intersection(poly); x0, y0, x1, y1 = q.bounds; w = x1 - x0 < y1 - y0; d = z - 3 * half; xm, ym = (x0 + x1) / 2, (y0 + y1) / 2
        a, b, c, e = [(x0, y0, z), (x1, y0, z), (x1, y1, z), (x0, y1, z)]; m, n = ((xm, y0, d), (xm, y1, d)) if w else ((x1, ym, d), (x0, ym, d)); T = [(a, m, n), (a, n, e), (m, b, c), (m, c, n), (a, b, m), (n, c, e)] if w else [(b, m, n), (b, n, a), (m, c, e), (m, e, n), (b, c, m), (n, e, a)]
        P = np.array(T, float).reshape(-1, 3); o.append(Piece(P, np.arange(len(P)).reshape(-1, 3), P[:, :2].reshape(-1, 3, 2), mat, 10).tint(grout))
    return o


def lobby_desk():
    def b(L):
        T, N, G = "stone_beige", "wood_walnut", "gold_brushed"; o = []; mark = dict(tone="#918773", bold=True)      # letters in old brass: seven times darker than the stone, as in the brochure
        P = outline(L); s = seglen(P); tot = s[-1]; mid = tot / 2; xs = W / 2 - R; J0, J1 = .64, 1.44; k = (mid - J1) / 3; joints = sorted({mid + q * v for q in (-1, 1) for v in (0, J0, J1, J1 + k, J1 + 2 * k)})        # stone panels of 640 and 800 mm in front (the logo with its line of text, x = 0.68 to 1.40, sits in one of them) and 654 mm around the corners
        # stone shell: underside return, face, eased top edge, narrow ledge, drop into the light groove
        if L < 2:
            Q, off = stations(P, joints if L == 0 else [], .0016, .0005); sec = fillet([(-.05, .058), (0, .058), (0, 1.1), (-.024, 1.1), (-.024, 1.082)], [0, .003, .004, .0015, 0], (3, 1)[L]); st = sweep(Q, sec, T, sec_closed=False, sa=35, off=off); o += panels(st, joints, .0005, "dk") if L == 0 else [st]
        else: o += [sweep(P, [(0, .055), (0, 1.1), (-.03, 1.1)], T, sec_closed=False), sweep(P, [(-.02, .010), (-.02, .056)], "lobby_led0", sec_closed=False)]
        if L == 2:
            o += flat(prism(u_plate(L, .036, CY), [(0, 1.1), (0, H)], T, T)); o.append(cbox((0, -.12, .70), (2 * CX, .6, .04), N, 0)); o.append(cbox((0, .30, 0), (2 * CX, .3, 1.09), N, 0, faces="y")); o += group(logo(.56, .014, L=2, **mark), lambda p: p.move(1.04, D / 2, .5)); return o + [q for x in (-.75, .75) for q in group(workplace(2), lambda p: p.move(x, .050, .742))]
        # light line under the top, brass trim, LED band in the shadow gap, brass foot
        o.append(sweep(P, [(-.036, 1.084), (-.036, 1.1115)], "lobby_led0", sec_closed=False)); o.append(sweep(P, [(-.024, 1.084), (-.036, 1.084)], T, sec_closed=False).flip() if 0 else sweep(P, [(-.022, 1.0835), (-.038, 1.0835)], T, sec_closed=False))
        o.append(sweep(P, fillet([(-.06, .0455), (-.003, .0455), (-.003, .0585)], [0, .001, 0], 1), G, sec_closed=False)); o.append(sweep(P, [(-.028, .012), (-.028, .0415)], "lobby_led0", sec_closed=False))
        o.append(sweep(P, fillet([(-.013, 0), (-.013, .012), (-.05, .012)], [0, .0015, 0], (2, 1)[L]), G, sec_closed=False)); o.append(sweep(P, [(-.028, .0415), (-.05, .0458)], "metal_black", sec_closed=False))
        # transaction top (stone, eased edge, overhangs the light groove by 6 mm)
        o += flat(prism(u_plate(L, .030, CY), [(.002, 1.1085), (0, 1.1105), (0, H - .003), (.003, H)] if L == 0 else [(0, 1.1085), (0, H)], T, T if L else None, T, sa=30))
        if L == 0:                                                                # joints of the top in line with those of the front
            e, _ = rings_of(u_plate(0, .030, CY)); ya = D / 2 - R - (J1 + 2 * k - xs - (math.pi / 2) * R); o += slab_top(Polygon(inset(e, .003)), H, [((x, 0), (x, D)) for x in (-J1, -J0, 0, J0, J1)] + [((q * (CX - .1), ya), (q * W, ya)) for q in (-1, 1)], .0005, "dt", T)
        o += staff(L)
        # ---- logo
        o += group(logo(.56, .018, L=L, **mark), lambda p: p.move(1.04, D / 2 - .0005, .50)); return o
    make("lobby_desk", b, note="visitor side with bronze logo = +y, staff sit at -y (worktop z=0.74, transaction top z=1.12); LED plinth and lit top edge; two workplaces with monitors are part of the model")


def lobby_desk_dark():
    W, D, T, YF = 3.3, .96, .08, .475; xi = W / 2 - T; ZP = .095             # cheeks 80 mm, front plane, lower edge of the stone
    def b(L):
        B, M, N = "bronze_dark", "lobby_marble", "wood_walnut"; o = [cbox((sx * (W / 2 - T / 2), YF - D / 2, 0), (T, D, H), B, (.0025, .002, 0)[L], grain=2, key=f"chk{sx}", faces="xXyYZ") for sx in (-1, 1)]
        P = [(xi, 0, 0), (-xi, 0, 0)]; r = (.0025, .002, 0)[L]                                                              # folded bronze top: 50 mm front rail, 12 mm plate behind it
        o.append(sweep(P, fillet([(YF, 1.07), (YF, H), (.075, H), (.075, H - .0115), (YF - .04, H - .0115), (YF - .04, 1.07)], [r, r, r, 0, 0, r], (2, 1, 1)[L], True) if L < 2 else [(YF, 1.07), (YF, H), (.075, H), (.075, 1.07)], B, caps=False))
        slab = cbox((0, YF - .045, ZP), (2 * xi - .010, .020, 1.064 - ZP), M, (.0015, 0, 0)[L], key="slab", faces="xXYzZ" if L < 2 else "Y"); o.append(slab)
        if L == 2:
            o.append(cbox((0, YF - .05, .0), (2 * xi, .02, .05), B, 0, faces="Y")); o.append(cbox((0, YF - .05, .05), (2 * xi, .02, .035), "lobby_led0", 0, faces="Y")); o.append(cbox((0, -.195, .70), (2 * xi, .57, .04), N, 0)); o.append(cbox((0, .225, 0), (2 * xi, .3, 1.07), N, 0, faces="y")); o += group(logo(.80, .014, L=2), lambda p: p.move(0, YF - .035, .29)); return o + [q for x in (-.75, .75) for q in group(workplace(2), lambda p: p.move(x, -.025, .742))]
        o.append(cbox((0, YF - .064, 0), (2 * xi, .014, 1.075), "metal_black", 0, faces="Y"))                                # dark recess around the slab
        o.append(cbox((0, YF - .0515, .050), (2 * xi - .02, .011, .034), "lobby_led0", 0, faces="YzZ")); o.append(cbox((0, YF - .043, 0), (2 * xi, .020, .036), B, (.002, 0)[L], faces="YZ" if L else "xXyYzZ"))
        o += group(staff(L, xi - .018, -.408), lambda p: p.move(0, -.075, 0))
        o += group(logo(.80, .020, L=L), lambda p: p.move(0, YF - .0355, .29)); return o
    make("lobby_desk_dark", b, note="extra: straight desk of brochure p12, brown marble in a bronze frame; visitor side with gold logo = +y, staff sit at -y (worktop z=0.74, top z=1.12); warm light line under the stone; two workplaces with monitors are part of the model", extra=dict(name_en="Reception desk, brown marble", name_he="דלפק קבלה, שיש חום"))


if __name__ == "__main__": run({"lobby_desk": lobby_desk, "lobby_desk_dark": lobby_desk_dark})
