"""Entrance hardware: swing-gate lane and three-wing revolving door.   usage: python status/pipeline/furniture/furniture_lobby_doors.py [ids]"""
from furniture_lobby_lib import *


def vglass(poly, M, mat="glass_door", kind=5, rnd=0.0, t=.010, edge=True):
    """upright glass sheet from a 2-D outline (x, z), thickness t, polished edge; M maps (x, y, z) to the model"""
    r, _ = rings_of(poly if isinstance(poly, Polygon) else Polygon(poly)); lo, hi = r.min(0), r.max(0); v, tt = triangulate(r); uv = (v - lo) / (hi - lo); g = Piece(np.c_[v[:, 0], np.full(len(v), 0.0), v[:, 1]], tt, uv[tt], mat, pane=(*(hi - lo), rnd, kind), ao=1.0); o = [g]
    if edge: o.append(grid(np.stack([np.c_[r[:, 0], np.full(len(r), t / 2), r[:, 1]], np.c_[r[:, 0], np.full(len(r), -t / 2), r[:, 1]]], 1), "lobby_glass_edge", cu=True, sa=35)); q = o[-1]; o.append(Piece(q.P.copy(), q.T[:, ::-1].copy(), q.UV[:, ::-1].copy(), q.mat, 35))      # polished edges glow from both sides
    return group(o, M)


def glyph(poly, mat, M, tol=0): return group(flat(prism(poly, [(0, 0)], None, top=mat)), M)


# ------------------------------------------------------------------ swing gate
def turnstile():
    W, D, H, pw = 1.4, .30, 1.0, .118
    arrow = Polygon([(-.018, -.022), (0, -.004), (.018, -.022), (.018, -.010), (0, .010), (-.018, -.010)]); waves = unary_union([Point(0, 0).buffer(r + .0022, 24).difference(Point(0, 0).buffer(r - .0022, 24)).intersection(Polygon([(0, 0), (.06, .06), (-.06, .06)])) for r in (.010, .019, .028)] + [Point(0, .001).buffer(.0045, 10)])
    def b(L):
        o = []; seg = (6, 3, 1)[L]; R0 = fillet([(-pw / 2, -D / 2), (pw / 2, -D / 2), (pw / 2, D / 2), (-pw / 2, D / 2)], .040, seg, True)
        for sx in (-1, 1):
            x = sx * (W / 2 - pw / 2); T = lambda p, x=x: p.move(x)
            if L < 2:
                o += [T(q) for q in flat(prism(inset(R0, -.0), [(0, 0), (0, .005), (.0015, .0065)] if L == 0 else [(0, 0), (0, .006)], "steel_brushed", top="steel_brushed"))]
                o.append(T(prism(inset(R0, .006), [(0, .006), (0, .013)], "plastic_black"))); o += [T(q) for q in flat(prism(R0, [(.0015, .012), (0, .0135), (0, .8925), (.0015, .894)] if L == 0 else [(0, .012), (0, .894)], "bronze_dark", top="bronze_dark", sa=30))]
                o.append(T(prism(inset(R0, .003), [(0, .894), (0, .900)], "led_status_white"))); o += [T(q) for q in flat(prism(R0, [(.001, .900), (0, .901), (0, .988), (.0025, .996), (.008, 1.0)] if L == 0 else [(0, .900), (0, 1.0)], "screen_off", top="screen_off", sa=40))]
            else: o += [T(q) for q in flat(prism(R0, [(0, 0), (0, .897)], "bronze_dark"))] + [T(q) for q in flat(prism(R0, [(0, .897), (0, H)], "screen_off", top="screen_off"))]
            if L == 0:
                for sy in (-1, 1):                                               # direction arrow at both ends, card reader on top
                    o += glyph(affinity.translate(arrow, 0, .948), "led_status_green", lambda p: p.xf(np.array([[-sy, 0, 0], [0, 0, sy], [0, 1, 0]], float)).move(x, sy * (D / 2 + .0008), 0))
                o += glyph(waves, "led_status_white", lambda p: p.move(x, .030, 1.0008)); o.append(cbox((x - sx * (pw / 2 + .0006), 0, .02), (.0022, .012, .872), "metal_black", 0, faces="xXyY"))           # slot the wing pivots in
            # wing: 10 mm glass on a pivot tube
            xi = W / 2 - pw - .016; xg = .016; R = fillet([(xg, .115), (xi, .115), (xi, .885), (xg, .885)], [.045, .004, .004, .045], (6, 2, 1)[L], True); R = R if L < 2 else [(xg, .115), (xi, .115), (xi, .885), (xg, .885)]
            o += vglass(R if sx > 0 else np.asarray(R) * (-1, 1), lambda p: p, rnd=.2 + .3 * (sx > 0), edge=L < 2)
            if L < 2:
                o.append(tube([(sx * (xi + .006), 0, .085), (sx * (xi + .006), 0, .890)], .0105, "steel_brushed", (12, 6)[L]))
                for z in (.20, .745):
                    for sy in (-1, 1): o.append(cbox((sx * (xi - .024), sy * .0115, z), (.058, .012, .055), "steel_brushed", .003 if L == 0 else 0))
                    if L == 0: o += [lathe([(.0055, 0), (.0055, .0015), (0, .0018)], 10, "steel_brushed").rx(-90 * sy).move(sx * (xi - .038), sy * .0176, z + .0275) for sy in (-1, 1)]
            if L == 0: o.append(cbox((sx * (xi - .24), 0, .905 - .0195), (.0, .0, .0), "lobby_glass_edge", 0)) if 0 else None
        return o
    make("turnstile", b, ao_dist=.25, note="one complete swing-gate lane 1.16 m clear, walking direction +y/-y; place lanes side by side along x at 1.4 m pitch")


# ------------------------------------------------------------------ revolving door
def revolving():
    R, Rg, zc, H = 1.40, 1.352, 2.24, 2.60; M = "bronze_dark"
    def b(L):
        o = []; N = (72, 32, 12)[L]
        # floor ring and entrance mat
        o.append(lathe([(R, 0), (R, .003), (R - .004, .006), (1.306, .006), (1.302, .003)] if L == 0 else [(R, 0), (R, .006), (1.302, .006)] if L == 1 else [(R, 0), (R, .006), (0, .006)], N, M if L < 2 else "rubber_black")); o.append(lathe([(1.302, .003), (0, .003)], (48, 24)[L], "rubber_black")) if L < 2 else None
        if L == 0:
            for x in np.arange(-1.264, 1.27, .034): h = math.sqrt(1.295 ** 2 - x * x); o.append(quad((x - .004, -h, .0045), (x + .004, -h, .0045), (x + .004, h, .0045), (x - .004, h, .0045), "alu_dark"))
        # canopy: fascia with two shadow joints, ceiling with downlights
        if L == 0: prof = [(.09, zc), (1.02, zc), (1.02, zc + .010), (1.05, zc + .010), (1.05, zc), (R - .006, zc), (R, zc + .006), (R, zc + .045), (R - .008, zc + .047), (R - .008, zc + .055), (R, zc + .057), (R, H - .062), (R - .008, H - .060), (R - .008, H - .052), (R, H - .050), (R, H - .006), (R - .006, H), (0, H + .0)]
        else: prof = [(0, zc), (R, zc), (R, H), (0, H)]
        o.append(lathe(prof, N, M, sa=30))
        if L < 2:
            for i in range(6): a = TAU * (i + .5) / 6; p = lathe([(0, .0035), (.040, .0035), (.040, 0), (.052, 0), (.054, .002), (.054, .006)], (16, 8)[L], M, sa=40); p.flip() if 0 else None; q = Piece(p.P, p.T, p.UV, M, 40); led = lathe([(0, 0), (.039, 0)], (16, 8)[L], "lobby_led"); o += [w.move(.74 * math.cos(a), .74 * math.sin(a), zc - .006 + dz) for w, dz in ((led, .0015), (lathe([(.039, .0005), (.0405, -.002), (.053, -.002), (.0545, .006)], (16, 8)[L], M, sa=40), 0))]
        # drum walls: 120 degrees of curved glass on either side, three posts, bottom rail
        for sx in (0, 180):
            aa = lambda a, r, z=0: np.array([r * math.cos(math.radians(a + sx)), r * math.sin(math.radians(a + sx)), z])
            n = (20, 10, 3)[L]; path = np.array([aa(a, Rg) for a in np.linspace(-59, 59, n + 1)]); s = [(-.024, 0), (.024, 0), (.024, .098), (-.024, .098)]; o.append(sweep(path + (0, 0, .006), fillet(s, [0, 0, .003, .003], 1, True) if L == 0 else s, M, sa=30)) if L < 2 else o.append(sweep(path + (0, 0, .006), [(.024, 0), (.024, .098)], M, sec_closed=False))
            for a, w, d in ((-59, .050, .078), (0, .026, .050), (59, .050, .078)):
                if L == 2 and a == 0: continue
                p = cbox((0, 0, .006), (d, w, zc - .006), M, .004 if L == 0 else 0, faces="xXyY" if L else "xXyYzZ"); o.append(p.rz(a + sx).move(*aa(a, Rg)))
            for k, (a0, a1) in enumerate(((-58, 0), (0, 58))): q = np.array([aa(a, Rg)[:2] for a in np.linspace(a0, a1, (10, 5, 2)[L] + 1)]); o.append(pane(q, None, .10, zc, "glass_door", 5, .13 * k + .3 * (sx > 0)))
            if L == 0:                                                           # glass marking: two rows of small gold squares
                for z in (1.02, 1.50):
                    for a in np.arange(-54, 55, 4.0):
                        if abs(a) < 2: continue
                        p = quad((0, -.007, -.007), (0, .007, -.007), (0, .007, .007), (0, -.007, .007), "gold_brushed"); o += [p.rz(a + sx).move(*aa(a, Rg + .002, z)), quad((0, .007, -.007), (0, -.007, -.007), (0, -.007, .007), (0, .007, .007), "gold_brushed").rz(a + sx).move(*aa(a, Rg - .002, z))]
        # centre shaft
        o.append(lathe([(.056, .004), (.056, zc)] if L else [(.075, .004), (.075, .018), (.070, .023), (.056, .023), (.056, zc - .03), (.075, zc - .028), (.075, zc)], (20, 10, 5)[L], M))
        # wings
        for k, ang in enumerate((72, 192, 312)):
            w = []; r0, r1 = .060, 1.318; f = "xXyYzZ" if L < 2 else "yY"; be = .003 if L == 0 else 0; d = .044
            w += [cbox(((r0 + r0 + .046) / 2, 0, .018), (.046, d, 2.196), M, be, faces=f), cbox((r1 - .026, 0, .018), (.052, d, 2.196), M, be, faces=f), cbox(((r0 + r1) / 2, 0, .018), (r1 - r0 - .097, d - .002, .112), M, be, faces=f), cbox(((r0 + r1) / 2, 0, 2.150), (r1 - r0 - .097, d - .002, .064), M, be, faces=f)]
            w.append(pane((r0 + .045, 0), (r1 - .051, 0), .129, 2.151, "glass_door", 5, .2 + .25 * k))
            if L < 2:
                w += [cbox((r1 + .010, 0, .020), (.022, .008, 2.19), "rubber_black", 0, faces="XyY"), cbox(((r0 + r1) / 2, 0, .0045), (r1 - r0, .010, .014), "rubber_black", 0, faces="xXyY"), cbox(((r0 + r1) / 2, 0, 2.213), (r1 - r0, .010, .025), "rubber_black", 0, faces="xXyY")]
                y = -.074; w.append(tube([(.17, y, 1.02), (1.21, y, 1.02)] if L else [(.166, y, 1.02), (.17, y, 1.02), (1.21, y, 1.02), (1.214, y, 1.02)], (.015 if L else [.011, .015, .015, .011]), "gold_brushed", (14, 6)[L]))
                for r in (.082, 1.292): w.append(tube([(r, -.020, 1.02), (r, y + .0 - .0, 1.02), (r + (.095 if r < .5 else -.090), y, 1.02)], .0085, "gold_brushed", (8, 4)[L]))
            if L == 0:
                for z in (1.50,):
                    for r in np.arange(.17, 1.23, .0965): w += [quad((r + .007, .0018, z - .007), (r - .007, .0018, z - .007), (r - .007, .0018, z + .007), (r + .007, .0018, z + .007), "gold_brushed"), quad((r - .007, -.0018, z - .007), (r + .007, -.0018, z - .007), (r + .007, -.0018, z + .007), (r - .007, -.0018, z + .007), "gold_brushed")]
            o += group(w, lambda p: p.rz(ang))
        # sensors above the openings, stop and slow buttons on the right-hand post
        if L < 2:
            for s in (1, -1):
                q = [cbox((0, R + .022, zc + .118), (.24, .050, .052), "plastic_black", .006 if L == 0 else 0)]
                if L == 0:
                    a = math.radians(90 - 31); x, y = (Rg + .046) * math.cos(a), (Rg + .046) * math.sin(a); u = [cbox((0, .011, .93), (.062, .024, .150), "metal_black", .004), lathe([(.020, 0), (.020, .006), (.0125, .006), (.0125, .012), (.019, .013), (.017, .021), (0, .023)], 14, "lobby_prop_gloss").tint("#b3231c").rx(-90).move(0, .023, 1.042), lathe([(.021, 0), (.021, .0025), (.018, .0045), (0, .0045)], 14, "lobby_prop_gloss").tint("#2a62a8").rx(-90).move(0, .023, .975)]; q += group(u, lambda p: p.rz(-31).move(x - .0, y - .012, 0))
                o += group(q, lambda p: p if s > 0 else p.rz(180))
        return o
    make("revolving_door", b, ao_dist=.35, limit=15500, note="passage along +y/-y, openings 1.35 m, curved glass on both sides; canopy lights use channel common")


if __name__ == "__main__": run({"turnstile": turnstile, "revolving_door": revolving})
