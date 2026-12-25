"""Cafe and shop fittings (p13, p14): service counter, back bar, pastry display, shop shelf.   usage: python status/pipeline/furniture/furniture_lobby_cafe.py [ids]
Crockery, pastries and goods come from furniture_lobby_props.py and are part of the models. At LOD1 they use their coarsest form, at LOD2 simple blocks."""
from furniture_lobby_lib import *
from furniture_lobby_props import *
OAK, ST, BLK, STONE = "wood_oak", "steel_brushed", "metal_black", "terrazzo"


def block(x0, x1, y, d, z, h, col, mat="lobby_prop_matte"): return cbox(((x0 + x1) / 2, y, z), (x1 - x0, d, h), mat, 0, faces="xXYZ").tint(col)


def batten_wall(x0, x1, y, z0, z1, L, pitch=.045, r=.0185, key="bw", mat=OAK):
    """half-round vertical battens on a panel, facing +y"""
    if L == 2: return [quad((x1, y + r * .6, z0), (x0, y + r * .6, z0), (x0, y + r * .6, z1), (x1, y + r * .6, z1), mat)]
    n = max(1, round((x1 - x0) / pitch)); p = (x1 - x0) / n; o = [quad((x1, y, z0), (x0, y, z0), (x0, y, z1), (x1, y, z1), "wood_smoked")]; a = np.radians(np.linspace(0, 180, (6, 3)[L]))
    for i in range(n):
        c = x0 + (i + .5) * p; X = np.stack([c + r * np.cos(a), y + r * np.sin(a)], 1); g = grid(np.stack([np.c_[X, np.full(len(a), z0)], np.c_[X, np.full(len(a), z1)]], 1), mat, U=seglen(X), V=[z0, z1], sa=70); nn, _ = tri_normals(g.P, g.T); g = g.flip() if nn[:, 1].mean() < 0 else g; o.append(g.uvs(1, rnd_off((key, i))).tint("#ffffff", .07, (key, i)))
    return o


def slab(poly_yz, x, t, mat, L, b=.003):
    """upright slab, outline in the y-z plane, thickness t from x towards +x"""
    p = prism(poly_yz, [(b, 0), (0, b), (0, t - b), (b, t)] if L == 0 else [(0, 0), (0, t)], mat, mat, mat, sa=30); return group(flat(p), lambda q: q.xf(np.array([[0, 0, 1], [1, 0, 0], [0, 1, 0]], float)).move(x))


# ------------------------------------------------------------------ counter
def counter():
    W, D = 4.5, .80; T = .04; ZL, ZW, ZA = 1.15, .92, .80; xr, xs, xl = -W / 2, W / 2 - 1.0, W / 2      # xr = viewer's right end, xs = step down to the accessible part, xl = viewer's left end
    def b(L):
        o = []; be = (.003, .002, 0)[L]; yf = .335
        # stone: ledge with waterfall end, low part with its own leg
        o += slab([(-.40, 0), (.40, 0), (.40, ZL), (.06, ZL), (.06, ZW), (-.40, ZW)], xr, T, STONE, L); o.append(cbox(((xr + T + xs) / 2, .23, ZL - T), (xs - xr - T, .34, T), STONE, be))
        o.append(cbox(((xs + xl - T) / 2, 0, ZA - T), (xl - T - xs, D, T), STONE, be)); o += slab([(-.40, 0), (.40, 0), (.40, ZA), (-.40, ZA)], xl - T, T, STONE, L)
        # customer front
        x0, x1 = xr + T + .004, xs - .022; xm = (x0 + xs) / 2
        o += batten_wall(x0, x1, yf, .105, ZL - T - .026, L); o.append(cbox((xm, yf - .035, 0), (xs - x0, .02, .105), BLK, 0, faces="YZ"))
        if L < 2: o += [cbox((xm, yf + .004, .098), (xs - x0, .044, .008), "bronze_dark", 0), cbox((xm, yf + .002, ZL - T - .028), (xs - x0, .012, .028), BLK, 0, faces="Y"), cbox((xm, yf + .005, ZL - T - .028), (xs - x0, .032, .006), BLK, 0, faces="YzZ")]
        o.append(quad((xs - .02, yf + .016, ZL - T - .0015), (x0, yf + .016, ZL - T - .0015), (x0, yf + .034, ZL - T - .0015), (xs - .02, yf + .034, ZL - T - .0015), "lobby_led0") if L == 2 else cbox((xm, yf + .018, ZL - T - .009), (xs - x0 - .03, .014, .009), "lobby_led0", 0, faces="xXyYz"))
        o += slab([(-.38, 0), (yf + .012, 0), (yf + .012, ZL - T), (.10, ZL - T), (.10, ZW - .03), (-.38, ZW - .03)], xs - .020, .020, OAK, L, .002)
        # low part: apron and back panel leave knee space towards the customer
        o.append(cbox(((xs + xl - T) / 2, -.17, 0), (xl - T - xs, .02, ZA - T), OAK, 0, grain="z", key="lowback", faces="yY"))
        if L < 2: o.append(cbox(((xs + xl - T) / 2, -.156, .0), (xl - T - xs, .008, .08), BLK, 0, faces="YZ")); o.append(cbox(((xs + xl - T) / 2, .352, ZA - T - .008), (xl - T - xs - .04, .012, .008), "lobby_led0", 0, faces="xXyYz"))
        # staff side: steel worktop, upstand, modules
        xa, xb = xr + T, xs - .02; o.append(cbox(((xa + xs) / 2 - .001, -.1475, ZW - .03), (xs - xa + .006, .505, .03), ST, be)); o.append(cbox(((xa + xb) / 2, .105, ZW), (xb - xa, .010, ZL - T - ZW), ST, 0, faces="yY" if L else "xXyYz")); o.append(cbox(((xa + xb) / 2, -.30, 0), (xb - xa, .02, .10), BLK, 0, faces="yZ")); n = 5; w = (xb - xa) / n
        if L == 2: o.append(quad((xa, -.375, .10), (xb, -.375, .10), (xb, -.375, ZW - .03), (xa, -.375, ZW - .03), "laminate_dark"))
        else:
            o.append(cbox(((xa + xb) / 2, -.355, .10), (xb - xa, .004, ZW - .13), BLK, 0, faces="y"))
            for i, kind in enumerate(("open", "drawer", "cool", "cool", "door")):
                c = xa + (i + .5) * w; f = lambda z, h, m, k=0: cbox((c, -.367, z), (w - .004, .020, h), m, .0015 if L == 0 else 0, faces="xXyzZ" if L else "xXyYzZ", key=(i, k))
                if kind == "door": o += [f(.105, .745, "laminate_dark"), cbox((c, -.366, .855), (w - .004, .010, .012), "alu_dark", 0)]
                elif kind == "drawer": o += [f(.105 + k * .250, .232, "laminate_dark", k) for k in range(3)] + [cbox((c, -.366, .105 + k * .250 + .235), (w - .004, .010, .010), "alu_dark", 0) for k in range(3)]
                elif kind == "cool": o.append(f(.215, .650, ST)); o.append(cbox((c, -.366, .105), (w - .004, .018, .100), BLK, 0)); o.append(cbox((c + (w / 2 - .06) * (1 if i == 2 else -1), -.386, .40), (.018, .020, .32), "alu_dark", .003 if L == 0 else 0)); o += [cbox((c, -.3765, .118 + k * .016), (w - .10, .003, .006), "alu_dark", 0, faces="y") for k in range(5)] if L == 0 else []
                else:
                    q = [quad((c + w / 2, -.12, .10), (c - w / 2, -.12, .10), (c - w / 2, -.12, .89), (c + w / 2, -.12, .89), "laminate_dark").flip(), cbox((c - w / 2 + .01, -.24, .10), (.02, .25, .79), "laminate_dark", 0), cbox((c + w / 2 - .01, -.24, .10), (.02, .25, .79), "laminate_dark", 0), cbox((c, -.24, .10), (w, .25, .02), "laminate_dark", 0), cbox((c, -.24, .48), (w - .04, .25, .02), "laminate_dark", 0)]; o = [p for p in o if not (p.mat == BLK and abs(p.P[:, 1].min() + .357) < 1e-6)] + [cbox((c + w / 2 + (xb - c - w / 2) / 2, -.355, .10), (xb - c - w / 2, .004, ZW - .13), BLK, 0, faces="y")]; o += q + at(plates(1 + L, 6), c - .16, -.25, .50) + at(plates(1 + L, 5, .085), c + .12, -.25, .50) + at(paper_cups(1 + L, 7), c - .20, -.25, .12) + at(paper_cups(1 + L, 5), c - .08, -.24, .12) + at(boxes(1, [(.24, .20, .12), (.22, .18, .10)], ["#b98f61", "#e8e1d3"]), c + .16, -.24, .12)
        # on the worktop: espresso machine, grinders, jugs
        o += at(espresso(L, lean=L > 0), -1.02, -.135, ZW, 180) + (at(grinder(min(2, L * 2)), -1.56, -.10, ZW, 180) + at(grinder(.5 if L == 0 else 1 + L), -1.76, -.10, ZW, 180) if L < 2 else [block(-1.84, -1.48, -.10, .17, ZW, .46, "#1f1c1a")])
        P = min(2, L * 2)                                                     # LOD of the small things
        if L < 2: o += at(pitcher(P), -.52, -.22, ZW, 200) + at(cups(P, 3, .036, .05, "ct"), -.30, -.08, ZW) + at(cups(1 + L, 2, .036, .05, "cu"), -.20, -.16, ZW)
        # on the ledge: till, card reader, cake, croissants, take-away cups
        o += at(pos(L), .80, .22, ZL) + at(card_reader(L), .52, .30, ZL, 8) + (at(cake(L), -.02, .23, ZL, 8) + at(dome(L), -.40, .235, ZL) if L < 2 else at([lathe([(.142, .0), (.115, .085), (.115, .165), (0, .165)], 7, "lobby_prop_matte").tint("#e9dfcc")], -.02, .23, ZL) + at([lathe([(.165, 0), (.160, .020), (.075, .072), (0, .095)], 6, "lobby_prop_matte").tint("#c39b68")], -.40, .235, ZL))
        if L < 2:
            for i, (x, y, r, h) in enumerate(((-.055, -.03, 20, 0), (.05, .035, 75, 0), (.040, -.060, -30, 0), (-.040, .052, 140, 0), (.0, .0, 50, .048))): o += at(croissant((0 if i in (1, 3, 4) else .5) if L == 0 else 1, ("k", i), .125), -.40 + x, .235 + y, ZL + .02 + h, r)
            o += at(tag(L), -.170, .345, ZL, -3) + at(tag(L, "card_choc"), .15, .345, ZL, 4)
        for i, (x, y, k) in enumerate(((-1.62, .25, 9), (-1.72, .20, 6), (-1.83, .26, 10))): o += at(paper_cups(P, k), x, y, ZL) if L < 2 or i == 2 else []
        # low part: menu card, tulips in a vase
        if L < 2: o += at(group(card("open", .16, .098, "#2a2c2e", 15), lambda p: p.move(0, 0, .004)) + [cbox((0, -.012, 0), (.11, .05, .008), BLK, .001 if L == 0 else 0)], 1.52, .22, ZA, 0)
        return o + (at(pot_plant(L, .055, .095, 0, "cp"), 1.98, .05, ZA) if L < 2 else [])
    make("cafe_counter", b, stretch="w", ao_dist=.35, note="customer side +y, staff side -y; ledge 1.15 m, worktop 0.92 m, accessible part 0.80 m high at the +x end (left for the customer); till, espresso machine and goods are part of the model, stretch only within about +/-15 %", extra=dict(name_en="Cafe counter", name_he="דלפק בית קפה"))


# ------------------------------------------------------------------ back bar
def tiles(x0, x1, z0, z1, y, L, tw=.200, th=.075, g=.003, d=.006):
    """white glazed brick tiles in running bond, real relief and slightly uneven setting"""
    if L == 2: return [quad((x1, y + d, z0), (x0, y + d, z0), (x0, y + d, z1), (x1, y + d, z1), "ceramic_white").tint("#efeee9")]
    o = [quad((x1, y, z0), (x0, y, z0), (x0, y, z1), (x1, y, z1), "lobby_prop_matte").tint("#cfcbc2")]; r = rng("tiles"); V, T = [], []; rows = int((z1 - z0 + g) / (th + g) + 1e-6); th = (z1 - z0 + g) / rows - g; N = []
    for i in range(rows):
        z = z0 + i * (th + g); x = x0 - (tw + g) / 2 * (i % 2)
        while x < x1 - .004:
            a, e = max(x, x0), min(x + tw, x1); x += tw + g
            if e - a < .012: continue
            k = len(V); s = .0028 if L == 0 else 0; dy = r.normal(0, .00035, 4) if L == 0 else np.zeros(4); base = [(e, z), (a, z), (a, z + th), (e, z + th)]; top = [(e - s, z + s), (a + s, z + s), (a + s, z + th - s), (e - s, z + th - s)]
            if L == 0: V += [(px, y, pz) for px, pz in base]; k2 = len(V); V += [(px, y + d + q, pz) for (px, pz), q in zip(top, dy)]; T += [(k2, k2 + 1, k2 + 2), (k2, k2 + 2, k2 + 3)] + [t for j in range(4) for t in ((k + j, k + (j + 1) % 4, k2 + (j + 1) % 4), (k + j, k2 + (j + 1) % 4, k2 + j))]
            else: V += [(px, y + d, pz) for px, pz in base]; T += [(k, k + 1, k + 2), (k, k + 2, k + 3)]
    p = Piece(np.array(V), np.array(T), np.zeros((len(T), 3, 2)), "ceramic_white", 30); uv_box(p); f = noise3(p.P, 9, 4, 1); p.C = np.repeat((.97 + .03 * f)[:, None], 3, 1); return o + [p]


def backbar():
    W, D = 4.5, .45; yb = -D / 2; ZW = .92
    def b(L):
        o = []; be = (.002, .001, 0)[L]; yf = .198
        # base units
        o.append(cbox((0, .02, 0), (W - .02, .35, .10), BLK, 0, faces="xXY")); o.append(cbox((0, (yb + yf) / 2, .10), (W, yf - yb, ZW - .13), "laminate_dark", 0, faces="xXY")); o.append(cbox((0, 0, ZW - .03), (W, D, .03), STONE, .003 if L == 0 else 0)); n = 6; w = W / n
        if L == 2: o.append(quad((W / 2, yf + .019, .10), (-W / 2, yf + .019, .10), (-W / 2, yf + .019, .85), (W / 2, yf + .019, .85), OAK))
        else:
            o.append(cbox((0, yf + .006, ZW - .058), (W - .004, .008, .012), "alu_dark", 0, faces="YzZ"))
            for i in range(n):
                c = -W / 2 + (i + .5) * w
                if i == 1:                                                    # glazed under-counter fridge
                    f = .035; o = [p for p in o]; o += [cbox((c - w / 2 + f / 2 + .002, yf + .012, .105), (f, .022, .745), BLK, be), cbox((c + w / 2 - f / 2 - .002, yf + .012, .105), (f, .022, .745), BLK, be), cbox((c, yf + .012, .105), (w - 2 * f, .022, .06), BLK, be), cbox((c, yf + .012, .850 - f), (w - 2 * f, .022, f), BLK, be), quad((c + w / 2 - f, yf + .003, .165), (c - w / 2 + f, yf + .003, .165), (c - w / 2 + f, yf + .003, .815), (c + w / 2 - f, yf + .003, .815), "screen_off"), cbox((c + w / 2 - .022, yf + .032, .36), (.012, .022, .26), "alu_silver", .002 if L == 0 else 0)]
                    o.append(cbox((c, yf + .0035, .806), (w - 2 * f - .02, .004, .004), "led_status_white", 0, faces="Yz"))
                    for z in (.175, .50): o.append(cbox((c, yf + .005, z), (w - 2 * f, .003, .006), "alu_silver", 0, faces="YZ"))
                    continue
                o.append(cbox((c, yf + .010, .105), (w - .004, .019, .745), OAK, be, grain="z", key=("d", i), faces="xXYzZ").tint("#ffffff", .05, ("d", i)))
        # tiled splash, uprights, shelves
        o += tiles(-W / 2, W / 2, ZW, 1.495, yb + .004, L)
        ux = [-W / 2 + .018, -W / 6, W / 6, W / 2 - .018]; yu = yb + .016
        for x in ux: o.append(cbox((x, yu, ZW if L else ZW), (.030, .030, 2.60 - ZW), BLK, .002 if L == 0 else 0, faces="xXYZ" if L else "xXyYzZ"))
        o.append(cbox((0, yu, 2.57), (W - .036, .026, .030), BLK, 0, faces="yYzZ"))
        for s in (-1, 1):
            cx, sw = s * (W / 3 + .0), W / 3 - .05
            for k, z in enumerate((1.50, 1.88, 2.26)):
                o.append(cbox((cx, yb + .165, z), (sw, .270, .032), OAK, .002 if L == 0 else 0, grain="x", key=("s", s, k), faces="YzZ" if L == 2 else "xXyYzZ"))
                if L < 2: o.append(cbox((cx, yb + .260, z - .007), (sw - .04, .012, .007), "lobby_led0", 0, faces="xXyYz"))
                if L == 0: o += [cbox((cx + q * (sw / 2 + .0032), yb + .15, z - .010), (.006, .24, .046), BLK, 0) for q in (-1, 1)]
        # chalk board in the middle with a picture light
        bw, bh = 1.40, .853; z0 = 1.585
        if L < 2:
            from furniture_lobby_walls import frame
            o.append(frame(bw + .06, bh + .06, .034, .030, OAK, L, 0, .0015).move(0, yb + .030, z0 - .03)); o.append(tube([(-.50, yb + .10, z0 + bh + .062), (.50, yb + .10, z0 + bh + .062)], .013, BLK, (10, 6)[L])); o.append(quad((.47, yb + .098, z0 + bh + .0485), (-.47, yb + .098, z0 + bh + .0485), (-.47, yb + .106, z0 + bh + .0495), (.47, yb + .106, z0 + bh + .0495), "lobby_led0").flip()); o += [tube([(x, yb + .046, z0 + bh + .026), (x, yb + .046, z0 + bh + .062), (x, yb + .10, z0 + bh + .062)], .006, BLK, (6, 4)[L]) for x in (-.40, .40)]     # arms stand on the frame
            o.append(cbox((0, yb + .024, z0 - .02), (W / 3 - .03, .010, .03), BLK, 0)); o.append(cbox((0, yb + .024, z0 + bh - .02), (W / 3 - .03, .010, .03), BLK, 0))
        o.append(pic(-bw / 2, bw / 2, z0, z0 + bh, yb + (.0425 if L < 2 else .05), "chalk_wide", "lobby_chalk"))
        # goods; viewer's left = +x
        y = yb + .165; Z = [1.532, 1.912, 2.292]; g = rng("bb"); P = min(2, L * 2); Q = 1 + L      # P = eye level, Q = top row and back row
        if L == 2:
            o += [block(1.20, 2.14, y, .10, Z[0], .15, "#efece4"), block(.90, 1.14, y, .07, Z[0], .26, "#5a2a0c"), block(1.30, 2.14, y, .06, Z[1], .20, "#5a4a3c"), block(.92, 1.22, y, .13, Z[1], .09, "#c5c8bd"), block(1.45, 1.80, y, .20, Z[2], .20, "#c9a981"), block(1.02, 1.32, y, .10, Z[2], .20, "#9a907f"), block(-1.85, -.90, y, .12, Z[0], .11, "#f1efe9"), block(-2.08, -.94, y, .16, Z[1], .10, "#efece4"), block(-1.36, -.90, y, .10, Z[2], .18, "#e4dfd3"), block(-2.08, -1.40, y, .16, Z[2], .17, "#cdb898")] + [block(.32, .52, -.03, .28, ZW, .43, "#3a3a3c"), block(1.84, 2.00, -.05, .18, ZW, .47, "#1f1c1a")] + at(pot_plant(2, .075, .12, 0, "bbp"), 1.98, y + .01, Z[2]); return o
        for i in range(6): x = 2.08 - i * .150; o += at(jar(Q if i in (1, 4, 5) else P, .054, .155 if i % 2 else .130, label=("label", "label_coffee", "label_sugar")[i % 3]), x, y + .02 * (i % 2 - .5), Z[0], g.uniform(-8, 8))
        for i in range(3): o += at(bottle(P if i % 2 == 0 else Q, .034, .27, ("#5a2a0c", "#7d5a17", "#3a1420")[i]), 1.12 - i * .085, y, Z[0], 0)
        for i in range(7): o += at(coffee_bag(Q if i % 2 else L, .088, .056, .205, i % 3 != 1, ("b", i)), 2.08 - i * .112, y + g.uniform(-.01, .01), Z[1], g.uniform(-7, 7))
        o += at(bowl_stack(P, 3, .072), 1.17, y, Z[1]) + at(bowl_stack(Q, 3, .072, col="#8a9a8c"), .98, y, Z[1]) + at(pot_plant(L, .075, .12, 11, "bbp"), 1.98, y + .01, Z[2]) + at(boxes(L, [(.30, .20, .11), (.27, .18, .10)], ["#b98f61", "#e8e1d3"], "bb1"), 1.62, y, Z[2]) + at(vase(Q, 0, .24, "#c8b59a"), 1.26, y, Z[2]) + at(vase(Q, 2, .19, "#4a4f4b"), 1.08, y - .01, Z[2])
        for i in range(7): o += at(cups(P if i in (0, 3) else Q, 3 if i % 2 else 2, .040, .056, ("bc", i)), -.94 - i * .140, y + (.030 if i % 2 else -.026), Z[0])
        for i in range(3): o += at(plates(Q if i else P, (6, 5, 7)[i], (.105, .085, .105)[i]), -1.02 - i * .225, y, Z[1])
        for i in range(4): o += at(jar(Q, .048, .115, label=("label_coffee", "label", "label_sugar", "label")[i]), -1.66 - i * .118, y, Z[1], g.uniform(-9, 9))
        o += at(takeaway(Q), -.95, y + .03, Z[2]) + at(takeaway(Q), -1.055, y - .02, Z[2], 30) + at(paper_cups(Q, 10), -1.18, y, Z[2]) + at(paper_cups(Q, 8), -1.28, y + .01, Z[2]) + at(boxes(L, [(.26, .19, .14)], ["#c3a077"], "bb2"), -1.52, y, Z[2]) + at(jar(Q, .070, .19, "ceramic_matte", OAK, tint="#d9cbb4"), -1.80, y, Z[2]) + at(vase(Q, 3, .21, "#efe9dd"), -2.00, y, Z[2])
        # worktop: sink with tap, filter machine, kettle, boards, buns
        sx = -.35; o.append(cbox((sx, .01, ZW + .0004), (.44, .30, .0012), ST, 0, faces="xXyYZ")); r = fillet([(-.20, -.13), (.20, -.13), (.20, .13), (-.20, .13)], .03, (4, 1)[L], True); o += group([prism(r, [(0, .0018)], None, top="screen_off")], lambda p: p.move(sx, .01, ZW)); o += at(faucet(L), sx, -.155, ZW)
        o += at(brewer(P), .42, -.03, ZW) + at(kettle(P), .78, .02, ZW, 160) + at(grinder(Q), 1.92, -.05, ZW) + at(cups(P, 4, .041, .058, "w1"), 1.60, -.06, ZW) + at(cup(1 + L, saucer=True, fill="#b98a5a"), 1.42, .09, ZW, 40)
        o.append(cbox((-1.35, -.172, ZW + .004), (.36, .022, .27), "wood_walnut", .004 if L == 0 else 0, grain="z", key="cb").rx(9, (0, -.183, ZW + .004))); o.append(cbox((-1.16, -.145, ZW + .004), (.26, .020, .21), OAK, .004 if L == 0 else 0, grain="z", key="cc").rx(10, (0, -.155, ZW + .004))); o += at(tray(L, .40, .28), -1.70, .03, ZW) + [w for i in range(5) for w in at(bun(Q, .046, .052, key=("bb", i)), -1.70 + (-.11, .0, .11, -.055, .055)[i], .03 + (-.06, -.05, -.06, .055, .055)[i], ZW + .002, i * 70)] + at(jar(P, .06, .17, "ceramic_white", OAK, True), -2.05, -.08, ZW); return o
    make("cafe_backbar", b, stretch="w", ao_dist=.3, note="stands against a wall (back at y=-0.225, rear side open, never place it free-standing), faces +y; menu board, crockery and goods are part of the model, stretch only within about +/-15 %", extra=dict(name_en="Cafe back bar", name_he="בר אחורי לבית קפה"))


# ------------------------------------------------------------------ pastry display
def fridge():
    W, D, H = 1.4, .80, 1.35; yf, yr = .385, -.385; zd = .45; zt = 1.31; f = .022
    def b(L):
        o = []; be = (.002, .001, 0)[L]
        o.append(cbox((0, 0, 0), (W - .10, D - .12, .09), BLK, 0, faces="xXyY")); x1 = W / 2 - .012
        o.append(cbox((0, -.004, .09), (W - .02, D - .05, zd - .09 - .03), BLK, be if L == 0 else 0, faces="xXyYz")); o += batten_wall(-W / 2 + .012, W / 2 - .012, D / 2 - .028, .095, zd - .035, L, key="fr")
        o.append(cbox((0, 0, zd - .03), (W, D, .03), BLK, .003 if L == 0 else 0)); o.append(cbox((0, .02, zd), (W - .06, .64, .006), ST, 0, faces="XxYyZ"))
        if L == 0: o += [cbox((0, -D / 2 + .0195, .13 + i * .022), (W - .30, .003, .010), "alu_dark", 0, faces="yzZ") for i in range(9)]
        # top slab on posts at the back, glass on three sides
        o.append(cbox((0, 0, zt), (W, D, .012), BLK, 0)); o.append(cbox((0, 0, zt + .012), (W, D, H - zt - .012), STONE, .003 if L == 0 else 0))
        for s in (-1, 1): o.append(cbox((s * (W / 2 - f / 2 - .001), yr + f / 2 - .004, zd), (f, f, zt - zd), BLK, be))
        q = .006; x = W / 2 - .010
        o += [pane((x, yf), (-x, yf), zd, zt, "glass_retail", 2, .3), pane((-x, yf), (-x, yr + f), zd, zt, "glass_retail", 2, .5), pane((x, yr + f), (x, yf), zd, zt, "glass_retail", 2, .7)]
        if L == 0: o += [cbox((s * x, yf, zd), (.007, .007, zt - zd), "lobby_glass_edge", .001) for s in (-1, 1)]
        # sliding doors for the staff
        for s in (-1, 1):
            y = yr + (.012 if s > 0 else .026) - .008; w = W / 2 - .01; c = s * (W / 4 - .012)
            if L < 2: o += [cbox((c, y, zd + .008), (w, .012, .026), BLK, 0), cbox((c, y, zt - .034), (w, .012, .026), BLK, 0), cbox((c - w / 2 + .013, y, zd + .034), (.026, .012, zt - zd - .068), BLK, 0, faces="xXyY"), cbox((c + w / 2 - .013, y, zd + .034), (.026, .012, zt - zd - .068), BLK, 0, faces="xXyY")]
            o.append(pane((c - w / 2 + .013, y), (c + w / 2 - .013, y), zd + .03, zt - .03, "glass_retail", 2, .1))
        # shelves with price rail and light
        S_ = [(.735, .50, -.085), (1.015, .42, -.125)]
        for z, d, c in S_:
            r = [(-W / 2 + .03, c - d / 2), (W / 2 - .03, c - d / 2), (W / 2 - .03, c + d / 2), (-W / 2 + .03, c + d / 2)]; o += hglass(r, z, "glass_retail", 2, .2) if L < 2 else [cbox((0, c, z - .006), (W - .06, d, .008), "lobby_glass_edge", 0)]
            if L < 2: o.append(cbox((0, c + d / 2 + .004, z - .012), (W - .06, .008, .030), "alu_silver", .001 if L == 0 else 0)); o.append(cbox((0, c + d / 2 - .010, z - .017), (W - .10, .012, .006), "lobby_led0", 0, faces="xXyYz")); o.append(cbox((0, c + d / 2 - .010, z - .011), (W - .10, .016, .002), "alu_silver", 0, faces="xXyYzZ" if L == 0 else "yYzZ")); o += [cbox((s * (W / 2 - .020), c, z - .020), (.012, d, .012), BLK, 0) for s in (-1, 1)]
        o.append(cbox((0, yf - .045, zt - .010), (W - .08, .020, .010), "lobby_led0", 0, faces="xXyYz"))
        # goods: deck = cakes and tarts, middle = croissants and muffins, top = sandwiches and cookies
        if L == 2:                                                                # mean colours of tray and pastries, so that nothing jumps when the level changes
            for x_, r, h, c in ((.46, .115, .088, "#5a3320"), (.14, .115, .072, "#efe7d4")): o += at([lathe([(r, 0), (r, h), (0, h)], 7, "lobby_prop_matte", sa=50).tint(c), lathe([(.142, .002), (0, .002)], 7, "ceramic_white")], x_, .10, zd + .010)
            o += [cbox((x_, y_, z), (w_, d_, .034), "lobby_prop_matte", 0, faces="xXYZ").tint(c) for x_, y_, z, w_, d_, c in ((-.36, .11, zd + .006, .50, .36, "#c6a98c"), (.33, -.085, .7435, .60, .38, "#bb9468"), (-.32, -.085, .7435, .52, .38, "#a08672"), (.30, -.125, 1.0235, .62, .30, "#bd946a"), (-.35, -.125, 1.0235, .46, .32, "#c4a88a"))]
            return o
        d0 = zd + .006; hi = lambda i: (0 if i == 0 else .5) if L == 0 else 1 + L
        o += at(cake(L, .115, .088, ("#4a2817", "#efe0c4"), "#5a3320", 62, "c1", "#a51226", False), .46, .10, d0 + .012, -12) + at(cake(L, .115, .072, ("#e9cf9b", "#fbf4e4"), "#f6efe0", 62, "c2", "#7a1b22", False), .14, .10, d0 + .012, 14); o += [w for x_ in (.46, .14) for w in at([lathe([(0, 0), (.135, 0), (.142, .010), (.139, .012), (0, .010)] if L == 0 else [(.14, 0), (.14, .012), (0, .012)], S(L, 28, 14), "ceramic_white", sa=40)], x_, .10, d0)]
        o += at(tray(L, .52, .38), -.36, .11, d0)
        for i in range(12): o += at(tart(hi(i % 3), ("t", i), (("#a51226", "#c22236", "#2c2350"), ("#e8a22c", "#d98a1f", "#f0c04a"))[i % 4 // 2]), -.55 + (i // 3) * .125, .225 - (i % 3) * .115, d0 + .002, i * 50)
        c = S_[0][2]; z = S_[0][0] + .0085; o += at(tray(L, .62, .42), .33, c, z) + at(tray(L, .56, .42), -.32, c, z)
        for i in range(12): r = i % 3; o += at(croissant(hi(r), ("c", i), .142), .33 + (i // 3 - 1.5) * .148, c + .128 - r * .128, z + .002, 34 + (i * 37 % 13 - 6))
        for i in range(12): r = i % 3; o += at(muffin(hi(r), i // 3 % 2 == 1, ("m", i)), -.32 + (i // 3 - 1.5) * .130, c + .125 - r * .125, z + .002, i * 40)
        c = S_[1][2]; z = S_[1][0] + .0085; o += at(tray(L, .66, .36), .30, c, z) + at(tray(L, .50, .36), -.35, c, z)
        for i in range(5): o += at(baguette((0 if i % 2 else .5) if L == 0 else 1 + L, ("s", i), .22), .30 + (i - 2) * .125, c + .02, z + .002, 78)
        for i in range(12): r = i % 3; o += at(cookie(hi(r), ("k", i)), -.35 + (i // 3 - 1.5) * .108, c + .11 - r * .11, z + .002 + (0 if (i % 5) else .0), i * 33)
        if L == 0:
            for x_, y, z, k in ((.46, .30, d0, "choc"), (.14, .30, d0, "vanilla"), (-.36, .335, d0, "tart"), (.33, .1755, .7215, ""), (-.32, .1755, .7215, "muffin"), (.30, .0955, 1.0015, "sandwich"), (-.35, .0955, 1.0015, "cookie")): t = tag(L, f"card_{k}" if k else "card"); o += at(t if z < .5 else [p.rx(-14) for p in t if p.mat != BLK], x_, y, z)   # on the shelves the cards are clipped to the front rail
        return o
    make("display_fridge", b, ao_dist=.25, limit=15500, note="customer side +y, sliding doors for the staff at -y; pastries are part of the model", extra=dict(name_en="Pastry display", name_he="ויטרינת מאפים"))


# ------------------------------------------------------------------ shop shelf
def shop_shelf():
    W, D, H = 1.2, .45, 2.3; t = .025; Z = (.10, .56, 1.00, 1.42, 1.82)
    def b(L):
        o = []; be = (.002, 0, 0)[L]; X = W / 2 - t / 2; Y = D / 2 - t / 2; ff = "xXyYzZ" if L < 2 else "xXyY"
        for s in (-1, 1):
            for q in (-1, 1): o.append(cbox((s * X, q * Y, 0), (t, t, H), BLK, be, faces=ff))
            if L < 2:
                o += [cbox((s * X, 0, z), (t, D - 2 * t, t), BLK, 0, faces="xXzZ") for z in (.045, H - t)]; o += [lathe([(.011, 0), (.012, .003), (0, .003)], 8, "plastic_black").move(s * X, q * Y, -.0) for q in (-1, 1)] if 0 else []
        o += [cbox((0, q * Y, H - t), (W - 2 * t, t, t), BLK, 0, faces="yYzZ") for q in (-1, 1)]
        if L < 2: o.append(cbox((0, -Y, .045), (W - 2 * t, t, t), BLK, 0, faces="yYzZ")); o.append(cbox((0, Y - .022, H - .031), (W - .08, .012, .007), "lobby_led0", 0, faces="xXyYz"))
        for i, z in enumerate(Z):
            o.append(cbox((0, 0, z), (W - 2 * t - .002, D - .012, .028), OAK, .002 if L == 0 else 0, grain="x", key=("rs", i)))
            if L < 2 and i: o.append(cbox((0, D / 2 - .040, z - .007), (W - .10, .012, .007), "lobby_led0", 0, faces="xXyYz"))
        z = [v + .028 for v in Z]; P = min(2, L * 2)
        if L == 2: o += [block(.19, .53, 0, .27, z[0], .26, "#c0aa86"), block(-.32, .08, 0, .20, z[0], .27, "#b3aa96"), block(-.55, -.31, 0, .26, z[0], .16, "#e8e1d3"), block(.22, .52, .02, .26, z[1], .17, "#b9ad98"), block(-.13, .17, .02, .26, z[1], .14, "#a39a8b"), block(-.50, -.20, .02, .26, z[1], .20, "#a98a72"), block(.16, .52, .03, .15, z[2], .08, "#a9ab97"), block(-.36, .11, .03, .16, z[2], .09, "#ddd8cb"), block(-.52, -.39, .0, .12, z[2], .24, "#b5673f"), block(.28, .53, .02, .17, z[3], .24, "#6d6558"), block(-.13, .10, .02, .30, z[3], .04, "#d9d2c4"), block(-.52, -.19, .02, .12, z[3], .11, "#8a7a66"), block(.05, .26, .02, .19, z[4], .25, "#dcd5c8"), block(-.47, -.17, -.09, .05, z[4], .36, "#8d8577")] + at(pot_plant(2, .075, .13, 0, "rp"), .43, .05, z[4]); return o
        # viewer's left = +x
        o += at(boxes(L, [(.34, .28, .15), (.31, .25, .12)], ["#c9b38c", "#2a2d30"], "r1"), .36, 0, z[0]) + at(vase(L, 1, .32, "#d9cdb8"), -.02, .0, z[0]) + at(vase(P, 3, .24, "#5a6158"), -.22, .05, z[0], 0) + at(boxes(L, [(.24, .26, .16)], ["#e8e1d3"], "r2"), -.43, 0, z[0])
        o += at(textiles(L, 5, .30, .27, ("#c9b79c", "#8d9a8a", "#e6dfd2", "#7c4a34"), "t1"), .37, .02, z[1]) + at(textiles(L, 4, .30, .27, ("#e6dfd2", "#3f4a52", "#b9a78c"), "t2"), .02, .02, z[1]) + at(textiles(L, 6, .30, .27, ("#7c4a34", "#d9b98f", "#e9e2d6", "#5f6b5a"), "t3"), -.35, .02, z[1])
        o += at(bowl_stack(P, 3, .085, "ceramic_matte", "#8a9a8c"), .44, .03, z[2]) + at(bowl_stack(P, 2, .075, "ceramic_matte", "#d8c4a4"), .24, .05, z[2]) + at(plates(P, 6, .115, "ceramic_matte"), .0, .02, z[2]) + at(cups(P, 2, .042, .070, "rc", "ceramic_matte"), -.20, .07, z[2]) + at(cups(P, 2, .042, .070, "rd", "ceramic_matte"), -.31, .02, z[2]) + at(vase(P, 0, .26, "#b5673f"), -.45, .0, z[2])
        r, w = books_row(L, 9, "rb"); o += at(r, .53 - w / 2, .10, z[3]) + at(cover_book(L, "cover_a", .23, None, .024, "#e8e1d3"), -.02, .02, z[3], 6) + at(cover_book(L, "cover_c", .20, None, .018, "#2c2f33"), -.015, .03, z[3] + .024, -5)
        o += at(candle(P), -.22, .06, z[3]) + at(candle(P, .034, .075, "#8a5a3c"), -.31, .09, z[3]) + at(candle(P, .034, .11, "#c9bba3"), -.30, -.03, z[3]) + at(vase(P, 3, .20, "#2f3437"), -.46, .0, z[3])
        o += at(pot_plant(L, .075, .13, 11, "rp"), .43, .05, z[4]) + at(vase(P, 2, .27, "#e9e2d4"), .16, .02, z[4]) + at(vase(P, 0, .20, "#8d8f83"), .02, .06, z[4])
        u = reg("art_b"); k = (u[2] - u[0]) - (u[3] - u[1]) * .83; o += group([cbox((0, 0, 0), (.30, .018, .36), "bronze_dark", be), pic(-.138, .138, .012, .348, .0095, "art_b", "lobby_art", rect=(u[0] + k / 2, u[1], u[2] - k / 2, u[3]))], lambda p: p.rx(7).move(-.32, -.10, z[4]))
        o += at(candle(P, .036, .10, "#3d4a3c"), -.16, .09, z[4]); return o
    make("retail_shelf", b, stretch="w", ao_dist=.25, note="faces +y; goods are part of the model, stretch only within about +/-15 %")


if __name__ == "__main__": run({"cafe_counter": counter, "cafe_backbar": backbar, "display_fridge": fridge, "retail_shelf": shop_shelf})
