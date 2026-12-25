"""Parts shared by several vehicles: wheels, number plates, seats, steering wheel, mirrors, wipers, lamps. Front = +y, right = +x."""
from veh_kit import *
import shapely.affinity

Z0 = Polygon(rrect(.040, .076, .0185, 3)).difference(Polygon(rrect(.040 - .0195, .076 - .0205, .0095, 2)))   # figure 0
Z1 = Polygon([(x, y) for x, y in ((-.0195, -.022), (-.010, -.037), (.010, -.037), (.0195, -.022), (.0195, .022), (.010, .037), (-.010, .037), (-.0195, .022))], [[(-.0100, -.022), (-.0100, .022), (0, .0275), (.0100, .022), (.0100, -.022), (0, -.0275)]])          # the same in few faces
DASH = sbox(-.0085, -.0055, .0085, .0055)


def plate(k, c, yaw=0.0, tilt=0.0, w=.520, h=.112):
    """Israeli number plate with neutral figures 00-000-00, standing on c = centre of the back, facing +y turned by yaw; tilt = leaning back"""
    from shapely.affinity import translate as T, scale as S
    with k.at(c, rz=yaw):
        with k.at(rx=90 - tilt, rz=180):                              # local x = right for the reader, y = up, z = towards the reader
            if k.L > 1: return
            k.solid(Polygon(rrect(w + .016, h + .014, .01, 2)), 0, .006, "car_trim", 0 if k.L else .002, bottom=False)
            k.flat(Polygon(rrect(w, h, .008, 2)), .0078, "veh_plate_yellow", tint=None if k.L == 0 else (.80, .80, .80))
            s = "00-000-00"; adv = [.0275 if q == "-" else .0525 for q in s]; x = .021 - sum(adv) / 2
            if k.L:                                                 # figures of a few faces
                k.flat(sbox(-w / 2, -h / 2 + .004, -w / 2 + .04, h / 2 - .004), .0086, "veh_plate_blue")
                for q, a in zip(s, adv): k.flat(T(DASH if q == "-" else Z1, x + a / 2, 0), .0092, "veh_plate_ink"); x += a
                return
            k.flat(sbox(-w / 2 + .003, -h / 2 + .003, -w / 2 + .042, h / 2 - .003), .0082, "veh_plate_blue"); e = [sbox(-.0085, 0, -.0055, .013), sbox(-.002, 0, .001, .013), sbox(-.002, 0, .007, .003)]; k.flat(T(unary_union(e), -w / 2 + .0225, -h / 2 + .012), .0085, "label_white"); k.flat(sbox(-w / 2 + .010, .012, -w / 2 + .035, .030), .0085, "label_white")
            for q, a in zip(s, adv): g = DASH if q == "-" else Z0; k.flat(T(g, x + a / 2, 0), .0083, "veh_plate_ink"); x += a


# ------------------------------------------------------------------ wheels
TILE, TREAD, SIDE = .5, .200, dict(car=(.205, .325), lorry=(.335, .455))      # texture set "veh_tyre" (veh_tex.py), 0.5 x 0.5 m for a tyre 200 mm wide: tread in the lowest 200 mm of v, then the side walls from the rim to the shoulder


def tyre_skin(k, V, F, R, rr, w, kind="car", sg=1, mx=1, angle=38, m="veh_tyre"):
    """faces of a tyre about the x axis with metric UVs for the texture set "veh_tyre", scaled with the width of the tyre: u in whole repeats round the wheel, v across the tread or up the side wall; sg = side of the vehicle, so that the lettering can be read on both"""
    V = np.asarray(V, float); I = tri_faces(F); A, B, C = V[I[:, 0]], V[I[:, 1]], V[I[:, 2]]; fn = np.cross(B - A, C - A); ok = np.linalg.norm(fn, axis=1) > 1e-12; I, fn = I[ok], unit(fn[ok]); N = soft(V, I, angle).reshape(-1, 3); P = V[I.reshape(-1)]; s0, s1 = SIDE[kind]; s = w / TREAD
    a = np.arctan2(P[:, 2], P[:, 1]).reshape(-1, 3); a = (a[:, :1] + (a - a[:, :1] + pi) % tau - pi).reshape(-1); r = np.hypot(P[:, 1], P[:, 2]); side = np.repeat(np.abs(fn[:, 0]) > .8, 3)
    u = -sg * a / tau * max(1, round(tau * R / (TILE * s))) * TILE; v = np.where(side, s0 + (s1 - s0) * np.clip((r - rr) / (R - rr), 0, 1), TREAD / 2 - np.clip(P[:, 0] * mx, -w / 2, w / 2) / s); k.raw(m, P, N, np.arange(len(P)).reshape(-1, 3), np.c_[u, v])


def tyre(k, R, w, rr, drop, seg, m="veh_tyre", kind="car", sg=1):
    """standing tyre about the x axis, axle at the origin, flat where it touches the ground at z = -(R - drop)"""
    h = R - rr
    def ring(p, seg):
        a = np.arange(seg) * tau / seg - pi / 2; P = np.array(p); V = np.stack([np.repeat(P[:, 1], seg) * w, np.outer(P[:, 0], np.cos(a)).reshape(-1), np.outer(P[:, 0], np.sin(a)).reshape(-1)], 1)
        g = -(R - drop); b = np.clip((-V[:, 2] - (rr + .02)) / (R - rr), 0, 1) * np.exp(-(V[:, 1] / (R * .33)) ** 2); V[:, 0] *= 1 + b * (.055 if drop > .004 else 0); V[:, 2] = np.maximum(V[:, 2], g); F = [(i * seg + j, i * seg + (j + 1) % seg, (i + 1) * seg + (j + 1) % seg, (i + 1) * seg + j) for i in range(len(p) - 1) for j in range(seg)]
        f = V[list(F[0])]; n = np.cross(f[1] - f[0], f[2] - f[0]); c = f.mean(0); u = c * (0, 1, 1); tyre_skin(k, V, F if n @ (c - u / np.linalg.norm(u) * (R + rr) / 2) > 0 else [q[::-1] for q in F], R, rr, w, kind, sg, m=m)      # seen from outside of the tyre's section
    if k.L: half = [(rr - .004, .44), (rr + .5 * h, .5), (R - .05 * h, .43)]; ring([(r, -x) for r, x in half] + [(r, x) for r, x in half[::-1]], seg); return
    ring([(R - .0008, -.40), (R - .0014, .415), (R - .20 * h, .478), (rr + .42 * h, .5), (rr + .010, .450)], seg); ring([(rr + .3 * h, -.49), (R - .25 * h, -.478), (R - .0008, -.40)], seg // 4)      # tread and outer side, inner side


def tyre_rings(k, rings, R, rr, w, kind="car", sg=1, mx=1, angle=38, m="veh_tyre"):
    """tyre skin over rings (x, points in the yz plane) listed from the inner side over the tread to the outer side; mx = -1: x is turned round"""
    n = len(rings[0][1]); V = np.concatenate([np.c_[np.full(n, x * mx), q] for x, q in rings]); F = [(b * n + j, b * n + (j + 1) % n, (b + 1) * n + (j + 1) % n, (b + 1) * n + j) for b in range(len(rings) - 1) for j in range(n)]; tyre_skin(k, V, F if mx > 0 else [f[::-1] for f in F], R, rr, w, kind, sg, mx, angle, m)


def spokes(k, style, rr, w, face, m="veh_alloy", dark="veh_alloy_dark"):
    """wheel disc in the plane x = face (outside = +x)"""
    n, twin, w0, w1, dish = dict(five_twin=(5, .145, .030, .024, .035), ten=(10, 0, .030, .020, .03), seven=(7, 0, .044, .034, .03), five=(5, 0, .078, .060, .025), star=(5, 0, .060, .088, .03), six=(6, 0, .055, .050, .02), turbine=(9, 0, .036, .050, .02), cover=(8, 0, .050, .070, .012))[style]
    r0, r1 = .052, rr - .012; r = np.r_[np.linspace(r0, rr - .0172, 5), rr - .0125, rr - .0078] if k.L == 0 else np.array([r0, rr - .0045]); seg = len(r) - 1; f = np.minimum((r - r0) / (r1 - r0), 1); ww = lerp(w0, w1, f) / 2; x = face - dish * (1 - (2 * f - 1) ** 2 * .5 - .5) - .010 * (1 - f); d = lerp(.040, .026, f); e = np.minimum(.0045, ww * .35); h = .0045; F = np.array([(b * 6 + j, b * 6 + j + 1, b * 6 + j + 7, b * 6 + j, b * 6 + j + 7, b * 6 + j + 6) for b in range(seg) for j in range(5)]).reshape(-1, 3)
    for i in range(n):
        for sg in ((-1, 1) if twin else (0,)):
            a = tau * i / n + pi / 2; c = sg * (.012 + twin * f ** 1.1 * r / 2.0) if twin else (.10 * f * f * r if style == "turbine" else 0 * f); turn = lambda q: np.stack([q[..., 0], q[..., 1] * cos(a) + q[..., 2] * sin(a), -q[..., 1] * sin(a) + q[..., 2] * cos(a)], -1)
            if k.L: L = turn(np.stack([np.stack([x + p, c + ww * q, r], -1) for p, q in ((-.01, -1), (0, -.7), (0, .7), (-.01, 1))], 1)); k.grid(L, m, flip=np.cross(L[1, 0] - L[0, 0], L[0, 1] - L[0, 0])[0] < 0, angle=30); continue
            C = np.stack([x, c, r], 1); T = unit(np.gradient(C, axis=0)); Y = np.tile((0., 1., 0.), (seg + 1, 1)); A = unit(Y - T * T[:, 1:2]); X = np.cross(A, T)      # along, across and out of the face; the face stays flat, the bevels carry the change of the normal
            P = np.stack([C + A * o[:, None] - X * q[:, None] for q, o in ((d, -ww * .72), (0 * d + h, -ww), (0 * d, e - ww), (0 * d, ww - e), (0 * d + h, ww), (d, ww * .72))], 1); g = (ww * .28 / (d - h))[:, None]; N = np.stack([unit(-A - X * g)] * 2 + [unit(X - .10 * A), unit(X + .10 * A)] + [unit(A - X * g)] * 2, 1)
            P[..., 1:] *= (r[:, None] / np.hypot(P[..., 1], P[..., 2]))[..., None]          # every ring concentric with the rim
            for b, q in ((5, .7), (6, 1)):                                  # the last two rings: the face runs into the inner slope of the rim (profile in wheel()) and takes over its normal, the edges end below its surface
                u = (r[b] - rr + .018) / .012; rim = w * (.39 + .065 * u); nr = unit(np.array((lerp(.67, .892, u), lerp(-.743, -.452, u))))
                if b == 6: P[b, 2:4, 0] = rim + .0002; P[b, (1, 4), 0] = rim - .0035
                N[b, 2:4] = unit(N[b, 2:4] * (1 - q) + q * np.c_[np.full(2, nr[0]), nr[1] * P[b, 2:4, 1:] / r[b]])
            k.raw(m, turn(P), turn(N), F)


def wheel(k, name, x, y, R, w, rim, style="five_twin", drop=.007, seg=None, disc=.155, m="veh_alloy", dual=False, tyre_m="veh_tyre", z=None):
    """wheel on the right (x > 0) or left side: node wheel_<name> turns with the axle, node tyre_<name> stays (it is flattened at the ground)"""
    sg = 1 if x > 0 else -1; at = (x, y, R - drop if z is None else z); rr = rim; seg = seg or k.q(96, 20, 7)
    with k.into(f"tyre_{name}", at), k.at(at, sc=(sg if k.L < 2 else 1, 1, 1)):
        if k.L < 2: tyre(k, R, w, rr, drop, seg, tyre_m, sg=sg)
        else: a = np.arange(seg) * tau / seg + pi / seg; c = np.stack([np.cos(a), np.sin(a)], 1) * R / cos(pi / seg) * .985; c[:, 1] = np.maximum(c[:, 1], -(R - drop)); tyre_rings(k, [(-w / 2, c * .3), (-w / 2, c), (w / 2, c), (w / 2 - .004, c * (rr / R))], R, rr, w, "car", sg, sg, 30, tyre_m)
    with k.into(f"wheel_{name}", at), k.at(at, rz=0 if sg > 0 else 180):
        face = w * .43
        if k.L > 1: c = circle(rr, seg, a0=pi / seg) * .985; k.tris(m, np.c_[np.full(seg, w / 2 - .004), c], [tuple(range(seg))], tint=(.55, .55, .56)); return
        if k.L == 1:
            k.lathe([(rr + .008, w * .45), (rr - .012, w * .43), (rr - .02, w * .2)], m, seg, 30, axis="x"); k.lathe([(0, w * .10), (rr - .02, w * .10)][::-1], "car_trim", seg, axis="x"); spokes(k, style, rr, w, face); k.lathe([(.062, face - .02), (.05, face), (0, face + .003)], m, 8, 40, axis="x"); return
        k.lathe([(rr + .010, w * .425), (rr + .008, w * .462), (rr - .006, w * .455), (rr - .018, w * .39)], m, seg, 50, axis="x"); spokes(k, style, rr, w, face, m)
        with k.ao(.42): k.lathe([(rr - .018, w * .39), (rr - .032, w * .05), (rr - .030, -w * .40)], m, 32, 35, axis="x", tint=(.40, .385, .37))          # barrel: brake dust, hardly any light
        k.lathe([(0, -w * .28), (rr - .03, -w * .28)][::-1], "veh_gap", 14, axis="x")                        # back of the well
        if disc: k.lathe([(disc, -.02), (disc, .004), (.07, .004)], "veh_disc", 36, 30, axis="x"); a = np.radians(np.linspace(20, 95, 4)); L = [[(x0, r * sin(q), r * cos(q)) for x0, r in ((-.045, disc - .055), (.034, disc - .055), (.040, disc - .02), (.030, disc + .018), (-.045, disc + .018))] for q in a]; k.loft(L, "veh_caliper", angle=30)
        k.lathe([(.079, face - .045), (.0765, face - .016), (.073, face - .0125), (.036, face - .005), (.030, face + .004)], m, 26, 24, axis="x"); k.lathe([(.031, face + .0035), (.026, face + .0065), (0, face + .0070)], "veh_gloss_black", 20, 35, axis="x")
        q = dict(six=pi / 2, turbine=1.65).get(style, pi / 2 + pi / 5 - .14); P = [(x_, (rr - g) * cos(q), (rr - g) * sin(q)) for x_, g in ((w * .30, .024), (w * .30 + .012, .030), (w * .30 + .030, .036))]; k.cyl(P[0], P[1], .0055, "rubber_black", 7, caps=False); k.cyl(P[1], P[2], .0042, "rubber_black", 7)      # valve, in the gap between two spokes
        for i in range(5): a = tau * i / 5 + pi / 2 + pi / 5; k.lathe([(.0095, face - .012), (.0095, face - .002), (0, face - .002)], "veh_disc", 6, 30, c=(0, .052 * cos(a), .052 * sin(a)), axis="x")


# ------------------------------------------------------------------ cabin
def seat(k, c, w=.50, m="veh_seat", tilt=16, back=.62, head=True):
    """car seat, c = middle of the cushion's rear edge at the floor side; looks to +y"""
    g = k.q(1, 0)
    with k.at(c):
        k.box((0, .25, .07), (w, .54, .15), m, .055, g, rx=5)
        if k.L == 0:
            for q in (-1, 1): k.box((q * (w / 2 - .045), .24, .125), (.09, .46, .10), m, .03, 0, rx=5, taper=(.7, .95))
        with k.at((0, -.02, .08), rx=tilt):
            k.box((0, -.01, back / 2), (w * .96, .13, back), m, .05, g, taper=(.86, .9))
            if k.L == 0:
                for q in (-1, 1): k.box((q * (w / 2 - .055), .045, back * .45), (.085, .11, back * .74), m, .03, 0, taper=(.9, .7))
            if head: k.box((0, .005, back + .115), (w * .52, .10, .17), m, .045, g); k.cyl((0, .0, back - .01), (0, .0, back + .05), .035, "car_trim", 6, caps=False)


def steering(k, c, r=.185, tilt=24, m="car_trim"):
    with k.at(c, rx=tilt):
        a = np.arange(k.q(22, 10)) * tau / k.q(22, 10); k.tube([(r * cos(q), 0, r * sin(q)) for q in a], .0145, m, k.q(6, 4), closed=True); k.box((0, .02, -.01), (.16, .05, .11), m, .03, k.q(1, 0))
        for q in (0, 180, 270): k.box((r * .5 * cos(rad(q)), .012, r * .5 * sin(rad(q)) - .01), (r * .95 if q != 270 else .05, .018, .035 if q != 270 else r * .9), m, .006, 0)


def mirror(k, c, size=(.215, .115, .145), m="car_paint", yaw=12, foot=None, amber=True):
    """door mirror of the right side: c = middle of the housing; foot = point on the door"""
    w, d, h = size; rc = h * .42 if h < w else w * .22; L = []
    for f, s in ((0, .97), (.12, 1.0), (.32, .97), (.52, .90), (.70, .785), (.84, .63), (.94, .43), (1, .14)) if k.L == 0 else ((0, 1), (.5, .9), (1, .35)) if k.L == 1 else ((0, 1), (1, .45)): r = rrect(w * s, h * s, rc * s, k.q(6, 2, 1), (-(1 - s) * w * .18, 0)); L.append(np.c_[r[:, 0], np.full(len(r), -d * .45 + d * f), r[:, 1]])
    if foot is not None and k.L < 2: a = np.asarray(foot, float); b = np.asarray(c, float) + (-w * .25, 0, -h * .32); k.sweep([a, lerp(a, b, .6) + (0, 0, -.004), b], rrect(.055, .026, .010, k.q(2, 0)), "veh_gloss_black", scale=[1.25, 1, .95])
    with k.at(c, rz=-yaw):
        k.loft(L, m, angle=50, caps=(False, True)); o = rrect(w * .97, h * .97, rc * .98, k.q(6, 2, 1)); y = -d * .45; p = Polygon(o)
        if k.L > 1: k.tris("veh_gloss_black", np.c_[o[:, 0], np.full(len(o), y), o[:, 1]], [tuple(range(len(o)))[::1]]); return
        with k.at((0, y, 0), rx=90): i = p.buffer(-.0075).simplify(.0004); k.flat(p.difference(i), .0, "car_trim"); k.flat(i, -.004, "mirror_silver"); e = np.array(i.exterior.coords)[::-1]; k.grid(np.stack([np.c_[e, np.zeros(len(e))], np.c_[e, np.full(len(e), -.004)]]), "car_trim", angle=60)
        if amber and k.L == 0:                                      # repeater: a narrow strip that follows the housing towards the outside
            f = np.array([.52, .70, .84, .94]); a = np.array([.90, .785, .63, .43]); o = np.array([(-w * .22, d * .55), *zip((w * a / 2 - (1 - a) * w * .18)[::-1], (d * (f - .45))[::-1])]); k.sweep(np.c_[o, np.full(len(o), -.014)], [(-.0045, -.004), (.0045, -.004), (.0035, .0022), (-.0035, .0022)], "veh_amber", up=(0, 0, 1))


def handle(k, P, N, up=(0, 0, 1), l=.205, m="car_paint", keyless=True):
    """pull handle on a door: P point, N normal of the skin; runs along y"""
    N = unit(N); T = unit(np.cross(up, N)); U = np.cross(N, T); M = np.eye(4); M[:3, 0], M[:3, 1], M[:3, 2], M[:3, 3] = T, U, N, P; k.M.append(k.M[-1] @ M)
    try:
        if k.L: k.box((0, 0, .015), (l, .024, .014), m, .0, 0); return
        L = []
        for q in (-1, -.94, -.86, -.74, -.56, -.25, .25, .56, .74, .86, .94, 1): f = abs(q); z = .030 - .027 * max(0, (f - .56) / .44) ** 2.2; h = .0125 * (1 - .30 * f ** 4); L.append([(q * l / 2, h * a, z + .0065 * b) for a, b in ((-.7, -1), (.7, -1), (1, -.2), (.75, .8), (0, 1.05), (-.75, .8), (-1, -.2))])
        k.loft(L, m, angle=60, caps=(False, False))                          # a bar whose ends bend into the door
        c = np.array(rrect(.122, .050, .024, 3)); n = len(c); r = unit(c); P, D, a = [], [], []                     # the bowl behind it: flat, but with the normals and the shade of a hollow 14 mm deep
        for s_, t_, w in ((1, 0, 1.), (.86, .62, .80), (.45, .42, .42)): P.append(np.c_[c * s_, np.full(n, .0010)]); D.append(np.c_[-r * t_, np.ones(n)]); a += [w] * n
        i = np.arange(n); j = (i + 1) % n; k.raw(m, np.concatenate(P + [[(0, 0, .0010)]]), unit(np.concatenate(D + [[(0, 0, 1.)]])), np.concatenate([np.c_[i + n, i, j], np.c_[i + n, j, j + n], np.c_[i + 2 * n, i + n, j + n], np.c_[i + 2 * n, j + n, j + 2 * n], np.c_[i * 0 + 3 * n, i + 2 * n, j + 2 * n]]), ao=np.array(a + [.38]))
    finally: k.M.pop()


def wiper(k, a, b, pivot, N, line=None, m="car_trim"):
    """wiper: blade from a to b on the glass (normal N), or along line = (points, normals) of a curved screen; arm from the pivot to the middle of the blade"""
    a, b, p, N = (np.asarray(q, float) for q in (a, b, pivot, N)); N = unit(N); c = a * .45 + b * .55; L, M = line or (np.array([a, c, b]), N)
    if line: i = int(round(.55 * (len(L) - 1))); c, N = L[i], M[i]
    k.sweep(L + M * .012, [(-.007, -.010), (.007, -.010), (.005, .006), (-.005, .006)], m, up=M); k.sweep([p + N * .010, lerp(p, c, .25) + N * .030, c + N * .022], [(-.011, -.004), (.011, -.004), (.009, .006), (-.009, .006)], m, up=N, scale=[1.2, 1, .6])
    if k.L == 0: k.cyl(p - N * .01, p + N * .022, .017, m, 10, r2=.012, ch=.003)


def projector(k, c, d, r, m="headlight", deep=.034, square=2.0, ring="chrome", seg=None):
    """lamp module that looks along d, c = middle of its front edge: barrel, polished ring, black funnel, lens (shines in the material m, black glass while it is off) and a clear dome before it.
    square = 2 round, 4 to 6 a square lens with round corners"""
    d = unit(d); T, R, U = frames([np.zeros(3), d], (0, 0, 1)); M = np.eye(4); M[:3, 0], M[:3, 1], M[:3, 2], M[:3, 3] = R[0], np.cross(d, R[0]), d, c; k.M.append(k.M[-1] @ M)
    def turn(prof, m, tint=None, angle=50, seg=seg or k.q(28, 8)):
        a = np.arange(seg) * tau / seg + pi / seg; C, S = np.cos(a), np.sin(a); f = (np.abs(C) ** square + np.abs(S) ** square) ** (-1 / square); C, S = C * f, S * f; V = np.concatenate([np.stack([r * q * C, r * q * S, np.full(seg, z)], 1) for q, z in prof]); k.tris(m, V, [(b * seg + i, b * seg + (i + 1) % seg, (b + 1) * seg + (i + 1) % seg, (b + 1) * seg + i) for b in range(len(prof) - 1) for i in range(seg)], angle, tint)
    try:
        if k.L:                                                     # the same in few faces
            turn([(1.10, -.022), (1.08, .001), (.93, .0)], ring, None, 50, 12)
            with k.ao(.4): turn([(.93, 0), (.79, -deep * .75)], "veh_gloss_black", None, 50, 12)
            with k.ao(.8): turn([(.80, -deep * .78), (.62, -deep * .28), (0, -deep * .06)], m, (.05, .052, .058), 80, 12)
            return
        with k.ao(.55): turn([(1.10, -deep - .02), (1.10, -.003)], "car_trim")
        with k.ao(.9): turn([(1.10, -.004), (1.07, .0014), (.98, .0014), (.94, -.004)], ring)
        with k.ao(.34): turn([(.94, -.004), (.86, -.016), (.78, -deep * .80)], "veh_gloss_black")
        L = [(.80, -deep * .82), (.74, -deep * .52), (.58, -deep * .27), (.34, -deep * .12), (0, -deep * .06)]
        with k.ao(.75): turn(L, m, (.035, .037, .042), 80, 18)          # the glow of a lamp ignores the tint
        with k.ao(1): turn([(q * 1.0, z + .0016) for q, z in L], "veh_lens", None, 80, 18)
    finally: k.M.pop()


# ------------------------------------------------------------------ lettering (own stroke alphabet: capital height 1, x to the right)
GL = dict(T=(.62, [[(0, 1), (.62, 1)], [(.31, 1), (.31, 0)]]), A=(.70, [[(0, 0), (.35, 1), (.70, 0)], [(.13, .34), (.57, .34)]]), X=(.66, [[(0, 0), (.66, 1)], [(0, 1), (.66, 0)]]), I=(.10, [[(.05, 0), (.05, 1)]]))


def letters(k, text, h, m, z=0.0, w=.17, gap=.20):
    """flat lettering in the local xy plane, centred at the origin, h = height"""
    g = []; x = 0
    for c in text:
        a, L = GL[c]; g += [LineString([(x + p, q) for p, q in l]).buffer(w / 2, cap_style="square", join_style="mitre") for l in L]; x += a + gap
    x -= gap; k.flat(shapely.affinity.affine_transform(unary_union(g), [h, 0, 0, h, -x * h / 2, -h / 2]), z, m)
