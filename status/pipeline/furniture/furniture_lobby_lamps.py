"""Hanging pieces, origin on the ceiling (z = 0), everything below: opal globe and gold disc pendants (p11), interlocking LED ring chandelier and golden leaf cloud (p12)."""
from furniture_lobby_lib import *

G = "gold_brushed"


def canopy(r, h, L, z=0.0):
    return lathe(fillet([(0, z - h), (r, z - h), (r, z)], [0, .0035, 0], (3, 1)[L > 0])[::1], (40, 18, 8)[L], G, sa=40)


def rod(r, z0, z1, L): return lathe([(r, z0), (r, z1)], (14, 8, 4)[L], G, sa=60)


def globe(aid, R, zc, note, extra=None):
    def b(L):
        o = [canopy(.058, .024, L), rod(.0062 if L < 2 else .009, zc + R + .03, -.02, L)]; t = np.linspace(-math.pi / 2, math.pi / 2, (27, 13, 6)[L]); o.append(lathe(np.stack([R * np.cos(t), zc + R * np.sin(t)], 1) * [1, 1], (48, 24, 10)[L], "globe_opal", sa=80, planar=2, uref=R))
        if L < 2:
            zt = zc + R; o.append(lathe(fillet([(.034, zt - .0035), (.034, zt + .004), (.013, zt + .0065), (.0115, zt + .052), (.0062, zt + .056)], [0, .0015, .003, .003, 0], (3, 1)[L]), (24, 12)[L], G, sa=40)); m = -.02 + (zt - 0) * .47
            o.append(lathe(fillet([(.0062, m - .02), (.0088, m - .018), (.0088, m + .018), (.0062, m + .02)], 0), (14, 8)[L], G, sa=30)); o.append(lathe(fillet([(.0062, -.060), (.0105, -.055), (.0105, -.024)], [0, .002, 0], 2), (14, 8)[L], G, sa=40))
        return o
    make(aid, b, mount="ceiling", note=note, ao_dist=.2, extra=extra)


def cafe_lamp():
    """black enamel shade, white inside, on a black cord (p14)"""
    R, zr = .185, -1.60
    def b(L):
        n = (40, 20, 9)[L]; K = "lobby_prop_gloss"; z = lambda h: zr + h
        if L == 2: return [tube([(0, 0, z(.17)), (0, 0, 0)], .005, "metal_black", 3, caps=False), lathe([(R, z(0)), (.16, z(.06)), (.045, z(.115)), (.035, z(.20)), (0, z(.21))], n, K, sa=70).tint("#17181a"), lathe([(0, z(.075)), (R, z(0))], n, "lamp_shade_retail"), lathe([(0, z(.012)), (.030, z(.035)), (.012, z(.08))], 5, "lamp_bulb_retail")]
        o = [lathe(fillet([(0, -.026), (.050, -.026), (.050, 0)], [0, .004, 0], (3, 1)[L]), (28, 14)[L], "metal_black", sa=40), tube([(0, 0, z(.215)), (0, 0, -.024)], .0032, "metal_black", (6, 4)[L], caps=False)]
        dome = [(R + .003, z(0)), (R + .004, z(.004)), (R + .001, z(.008)), (R - .006, z(.022)), (.150, z(.062)), (.100, z(.094)), (.050, z(.110)), (.040, z(.118)), (.037, z(.128))]; dome = spline(dome[3:], 9) if L == 0 else np.array(dome[3::2] + dome[-1:]); lip = [(R - .0015, z(.0015)), (R + .003, z(0)), (R + .0042, z(.004)), (R + .001, z(.009))] if L == 0 else [(R + .003, z(0))]
        o.append(lathe(np.concatenate([lip, dome]), n, K, sa=60).tint("#17181a")); inn = lathe(np.array([(R - .0015, z(.0015))] + [(x - .0022, h - .0015) for x, h in dome[:-1]] + [(.0, z(.108))]), n, "lamp_shade_retail", sa=70); o.append(inn.flip())
        o.append(lathe(fillet([(.037, z(.126)), (.041, z(.130)), (.041, z(.150)), (.034, z(.155)), (.034, z(.190)), (.018, z(.206)), (.0075, z(.208)), (.0065, z(.222)), (.0032, z(.224))], [0, .002, .002, .001, .008, .004, .001, .001, 0], (2, 1)[L]), (24, 12)[L], "metal_black", sa=40))
        if L == 0: o += [cbox((0, 0, 0), (.0022, .012, .034), "metal_black", 0).move(.041, 0, z(.140)).rz(q) for q in (0, 120, 240)]
        o.append(lathe([(.0155, z(.110)), (.0155, z(.082)), (0, z(.080))] if L == 0 else [(.0155, z(.11)), (0, z(.082))], (14, 8)[L], "gold_brushed", sa=40).flip()); g = lathe(spline([(.0, z(.004)), (.018, z(.008)), (.030, z(.030)), (.024, z(.054)), (.0125, z(.074)), (.0125, z(.084))], (11, 6)[L]), (18, 10)[L], "lamp_bulb_retail", sa=80); o.append(g); return o
    make("lamp_cafe", b, mount="ceiling", ao_dist=.15, note="extra: black enamel cafe pendant of brochure p14; top z=0 (ceiling or track), rim at z=-1.60, light channel retail", extra=dict(name_en="Cafe pendant", name_he="מנורת תלייה לבית קפה"))


def disc():
    def b(L):
        z = -2.0; seg = (72, 32, 14)[L]; o = [canopy(.066, .032, L), rod(.0085, z + .16, -.03, L)]
        if L == 2:                                                  # the dish looks down; its v is the length of the section from the axis (.466 m at the rim, as in the finer levels: emit.rim of the material counts on it)
            d = lathe([(.02, z + .06), (.5, z)], seg, "lobby_lamp_dish", planar=2); d.UV = d.UV * (1, .466 / float(np.hypot(.48, .06)))
            return [o[0], rod(.0085, z + .10, -.03, L), lathe([(.5, z), (.5, z + .036), (.075, z + .098), (0, z + .118)], seg, G, planar=2), d]
        s = (4, 1)[L]; up = fillet([(.494, z + .001), (.5, z + .003), (.5, z + .036), (.455, z + .050), (.075, z + .098), (.022, z + .118), (.0135, z + .175), (.0085, z + .178)], [0, .002, .010, .05, .05, .012, .001, 0], (0, 1, s, s, s, s, 1, 0)); o.append(lathe(up, seg, G, sa=30))
        o.append(lathe([(.4845, z + .0145), (.487, z + .001), (.494, z + .001)], seg, G, sa=30).flip() if 0 else lathe([(.494, z + .001), (.487, z + .001), (.4865, z + .012)], seg, G, sa=30).flip()); led = lathe([(.462, z + .0205), (.4865, z + .012)], seg, "lamp_common", planar=2); o.append(led if tri_normals(led.P, led.T)[0][:, 2].mean() < 0 else led.flip())
        d = lathe(spline([(.462, z + .0205), (.30, z + .048), (.12, z + .070), (.0, z + .076)], (9, 4)[L])[::-1], seg, "lobby_lamp_dish", planar=2, sa=60); o.append(d if tri_normals(d.P, d.T)[0][:, 2].mean() < 0 else d.flip())
        c = lathe(fillet([(0, z + .052), (.045, z + .052), (.045, z + .078)], [0, .004, 0], 2), (28, 14)[L], G, sa=40); o.append(c); return o
    make("lamp_disc_gold", b, mount="ceiling", note="top z=0 (ceiling), rim at z=-2.0, LED ring faces down", ao_dist=.25)


def led_profile(path, up, L, led="inner", closed=False, w=.024, h=.040, ul=None):
    """brass U-profile with an opal LED strip set into one face; led = inner (towards -side) | outer | down (-up)"""
    a, c = w / 2, h / 2; g = .0035; d = .0016
    if led == "inner": sec = [(-a, c - g), (-a, c), (a, c), (a, -c), (-a, -c), (-a, -c + g)]; strip = [(-a + d, c - g), (-a + d, -c + g)]; lips = [[(-a + d, c - g), (-a, c - g)], [(-a, -c + g), (-a + d, -c + g)]]
    elif led == "outer": sec = [(a, c - g), (a, c), (-a, c), (-a, -c), (a, -c), (a, -c + g)]; strip = [(a - d, -c + g), (a - d, c - g)]; lips = [[(a, -c + g), (a - d, -c + g)], [(a - d, c - g), (a, c - g)]]
    else: sec = [(a - g, -c), (a, -c), (a, c), (-a, c), (-a, -c), (-a + g, -c)]; strip = [(-a + g, -c + d), (a - g, -c + d)]; lips = [[(-a + g, -c), (-a + g, -c + d)], [(a - g, -c + d), (a - g, -c)]]
    sec = sec if led == "outer" or led == "down" else sec[::-1]; strip = strip if led != "inner" else strip
    o = []
    for q, m in [(sec, G), (strip, "lobby_led0")] + ([(l, G) for l in lips] if L == 0 else []):
        p = sweep(path, q, m, closed=closed, sec_closed=False, up=up, sa=30); o.append(p)
    if not closed:
        T, S, U, _ = frames(path, False, up)
        for i, sg in ((0, -1), (len(path) - 1, 1)):
            c4 = [path[i] + S[i] * x + U[i] * y for x, y in ((-a, -c), (a, -c), (a, c), (-a, c))]; e = quad(*c4, G); n = tri_normals(e.P, e.T)[0][0]; o.append(e if n @ (T[i] * sg) > 0 else e.flip())
    return o


def ring_path(R, n, tilt, az, c):
    a = np.linspace(0, TAU, n, endpoint=False); M = rotm("z", az) @ rotm("x", tilt); return np.stack([R * np.cos(a), R * np.sin(a), 0 * a], 1) @ M.T + c, M[:, 2]


def chandelier():
    rings = [(1.17, 66, 28, (-.06, .03, -1.62), "inner"), (.86, 31, -38, (.20, -.16, -1.86), "outer"), (.60, -47, 74, (-.22, .20, -2.02), "inner")]
    bars = [((-1.18, -.36, -2.86), (1.12, .30, -2.58)), ((-.42, .92, -2.74), (.52, -.80, -3.18))]
    def b(L):
        o = []; hang = []
        for i, (R, tl, az, c, led) in enumerate(rings):
            n = ((112, 88, 68), (44, 36, 28), (16, 12, 0))[L][i]
            if not n: continue
            P, up = ring_path(R, n, tl, az, np.array(c))
            if L == 2: q = np.array([(-.012, -.02), (.012, -.02), (.012, .02), (-.012, .02)]); o.append(sweep(P, q[[1, 2, 3]] if 1 else q, G, closed=True, sec_closed=False, up=up)); o.append(sweep(P, [(-.012, .02), (-.012, -.02)], "lobby_led0", closed=True, sec_closed=False, up=up)); continue
            o += led_profile(P, up, L, led, True); top = np.argsort(-P[:, 2]); k0 = top[0]
            for f in (0, .26, .74): hang.append(P[(k0 + int(f * n)) % n] + (0, 0, .012))
        for a, c in bars:
            a, c = np.array(a, float), np.array(c, float); P = np.stack([a, (a + c) / 2, c]); up = norm(np.cross(np.cross(c - a, (0, 0, 1)), c - a))
            o += led_profile(P, up, 1 if L else 0, "down", False); hang += [a + (c - a) * .06 + (0, 0, .02), a + (c - a) * .94 + (0, 0, .02)]
        if L == 2: return o + [cbox((hang[0][0] + .05, hang[0][1], -.035), (.2, .2, .035), G, 0, faces="xXyYz")] + [tube([h, (h[0], h[1], 0)], .002, "steel_brushed", 3, caps=False) for h in hang[:2]]
        for i, h in enumerate(hang):                                                                                 # steel cables with brass ferrules, small ceiling cups
            tp = np.array([h[0] * .97, h[1] * .97, 0]); o.append(tube([h, tp], .0011 if L == 0 else .0016, "steel_brushed", (4, 3)[L], caps=False)); 
            if L == 0: d = norm(tp - h); o.append(tube([h - d * .004, h + d * .028], .0042, G, 7)); o.append(lathe(fillet([(0, -.016), (.011, -.016), (.011, 0)], [0, .002, 0], 1), 12, G).move(tp[0], tp[1]))
        hx, hy, hz = hang[0]; o.append(canopy(.11, .035, L).move(hx + .05, hy)); o.append(tube([(hx + .012, hy, -.03), (hx + .012, hy, hz - .01)], .0028, "metal_black", (5, 3)[L], caps=False)); return o
    make("chandelier_ring", b, mount="ceiling", note="top z=0 (ceiling, lobby height 8.1 m), lowest point z=-3.2; brochure p12", ao_dist=.12)


def leaf_cloud():
    def b(L):
        q = rng("leaf-cloud"); n = (560, 170, 40)[L]; o = []; P, T, th = [], [], []; f = (1, 1.65, 3.2)[L]; i = 0
        while i < n:
            x = q.uniform(-1, 1); s = abs(x); y = q.normal(0, .42) * (1 - .55 * s); w = .30 * math.sin(3.3 * x + .6) * (1 - .35 * s) + .10 * math.sin(8 * x + 2 * y); dens = (1 - s ** 3) * math.exp(-(y / .75) ** 2)
            if q.random() > dens: continue
            c = np.array([x * 2.15, y * .62, -4.15 + w + q.normal(0, .055) + .22 * y]); a = q.uniform(0, 360) if q.random() < .3 else math.degrees(math.atan2(.3 * 3.3 * math.cos(3.3 * x + .6), 2.2)) + q.normal(0, 25); l, wd = q.uniform(.026, .044) * f, q.uniform(.0075, .0115) * f
            V = np.array([[-l, 0, 0], [-.1 * l, -wd, .12 * l], [l, 0, .02 * l], [-.1 * l, wd, .12 * l]]) @ (rotm("z", q.uniform(-35, 35)) @ rotm("y", -a if abs(a) < 90 else a) @ rotm("x", q.uniform(-60, 60))).T + c; k = len(P); P += list(V); F = [[k, k + 1, k + 2], [k, k + 2, k + 3]]; T += F + [t[::-1] for t in F]; i += 1
            if i % (14, 14, 99)[L] == 0: th.append(V[2])                             # few, and matt: a polished wire a tenth of a pixel wide shows the window or the sun in every tenth pixel, like rain
        P, T = np.array(P), np.array(T); o.append(Piece(P, T, P[T][:, :, [0, 2]], G, 20, ao=1.0))
        for t in th: o.append(tube([t, (t[0], t[1], -.02)], (.0006, .0010)[L], "lobby_chalk", 3, caps=False))
        o.append(cbox((0, 0, -.02), (4.3, .7, .02), "panel_white", (.003, .003, 0)[L], faces="xXyYzZ" if L < 2 else "xXyYz"))
        for p in o: p.ao = 1.0
        return o
    make("lobby_leaf_cloud", b, mount="ceiling", ao=False, note="extra: suspended golden leaves of brochure p12 (far end of the elevator lobby); hangs 4.6 m below the ceiling, 4.3 m wide along x", extra=dict(name_en="Golden leaf cloud", name_he="ענן עלי זהב"))


if __name__ == "__main__": run({"lamp_globe": lambda: globe("lamp_globe", .275, -1.9, "top z=0, globe centre z=-1.9"), "lamp_globe_s": lambda: globe("lamp_globe_s", .175, -1.45, "extra: smaller globe, top z=0, globe centre z=-1.45", dict(name_en="Globe pendant, small", name_he="מנורת כדור קטנה")), "lamp_disc_gold": disc, "chandelier_ring": chandelier, "lobby_leaf_cloud": leaf_cloud, "lamp_cafe": cafe_lamp})
