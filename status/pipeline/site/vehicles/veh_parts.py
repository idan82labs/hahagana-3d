"""Parts shared by several vehicles: wheels, number plates, seats, steering wheel, mirrors, wipers, lamps. Front = +y, right = +x."""
from veh_kit import *
import shapely.affinity

Z0 = Polygon(rrect(.040, .076, .0185, 3)).difference(Polygon(rrect(.040 - .0195, .076 - .0205, .0095, 2)))   # figure 0
DASH = sbox(-.0085, -.0055, .0085, .0055)


def plate(k, c, yaw=0.0, tilt=0.0, w=.520, h=.112):
    """Israeli number plate with neutral figures 00-000-00, standing on c = centre of the back, facing +y turned by yaw; tilt = leaning back"""
    from shapely.affinity import translate as T, scale as S
    with k.at(c, rz=yaw):
        with k.at(rx=90 + tilt, rz=180):                              # local x = right for the reader, y = up, z = towards the reader
            if k.L > 1: return
            k.solid(Polygon(rrect(w + .016, h + .014, .01, 2)), 0, .006, "car_trim", 0 if k.L else .002, bottom=False)
            k.flat(Polygon(rrect(w, h, .008, 2)), .0078, "veh_plate_yellow", tint=None if k.L == 0 else (.80, .80, .80))
            if k.L: k.flat(sbox(-w / 2, -h / 2 + .004, -w / 2 + .04, h / 2 - .004), .0086, "veh_plate_blue"); return
            k.flat(sbox(-w / 2 + .003, -h / 2 + .003, -w / 2 + .042, h / 2 - .003), .0082, "veh_plate_blue"); e = [sbox(-.0085, 0, -.0055, .013), sbox(-.002, 0, .001, .013), sbox(-.002, 0, .007, .003)]; k.flat(T(unary_union(e), -w / 2 + .0225, -h / 2 + .012), .0085, "label_white"); k.flat(sbox(-w / 2 + .010, .012, -w / 2 + .035, .030), .0085, "label_white")
            s = "00-000-00"; adv = [.0275 if q == "-" else .0525 for q in s]; x = .021 - sum(adv) / 2
            for q, a in zip(s, adv): g = DASH if q == "-" else Z0; k.flat(T(g, x + a / 2, 0), .0083, "veh_plate_ink"); x += a


# ------------------------------------------------------------------ wheels
def tyre(k, R, w, rr, drop, seg, groove=True, m="veh_tyre"):
    """standing tyre about the x axis, axle at the origin, flat where it touches the ground at z = -(R - drop)"""
    h = R - rr; half = [(rr - .006, .395), (rr + .012, .455), (rr + .42 * h, .5), (R - .20 * h, .478), (R - .025 * h, .41)] if k.L == 0 else [(rr - .004, .44), (rr + .5 * h, .5), (R - .05 * h, .43)]
    mid = [(R, .165), (R - .008, .15), (R - .008, .11), (R, .095)] if groove and k.L == 0 else [(R, .30)] if k.L == 0 else []
    inn = [half[0], half[3], (R, .10)] if k.L == 0 else half; p = [(r, -x * w) for r, x in (inn if k.L == 0 else inn + mid)] + [(r, x * w) for r, x in (half + mid)[::-1]]; a = np.arange(seg) * tau / seg - pi / 2; P = np.array(p); V = np.stack([np.repeat(P[:, 1], seg), np.outer(P[:, 0], np.cos(a)).reshape(-1), np.outer(P[:, 0], np.sin(a)).reshape(-1)], 1)
    g = -(R - drop); low = V[:, 2]; b = np.clip((-low - (rr + .02)) / (R - rr), 0, 1) * np.exp(-(V[:, 1] / (R * .33)) ** 2); V[:, 0] *= 1 + b * (.055 if drop > .004 else 0); V[:, 2] = np.maximum(V[:, 2], g); F = []; n = len(p)
    for i in range(n - 1):
        for j in range(seg): q = (j + 1) % seg; F.append((i * seg + j, i * seg + q, (i + 1) * seg + q, (i + 1) * seg + j))
    A, B, C = V[F[0][0]], V[F[0][1]], V[F[0][2]]; F = F if np.cross(B - A, C - A)[0] < 0 else [f[::-1] for f in F]; k.tris(m, V, F, 38)


def spokes(k, style, rr, w, face, m="veh_alloy", dark="veh_alloy_dark"):
    """wheel disc in the plane x = face (outside = +x)"""
    n, twin, w0, w1, dish = dict(five_twin=(5, .145, .030, .024, .035), ten=(10, 0, .030, .020, .03), seven=(7, 0, .044, .034, .03), five=(5, 0, .078, .060, .025), star=(5, 0, .060, .088, .03), six=(6, 0, .055, .050, .02), turbine=(9, 0, .036, .050, .02), cover=(8, 0, .050, .070, .012))[style]
    r0, r1 = .052, rr - .012; seg = k.q(3, 1); P = []
    for i in range(n):
        for sg in ((-1, 1) if twin else (0,)):
            a = tau * i / n + pi / 2; L = []
            for f in np.linspace(0, 1, seg + 1):
                r = lerp(r0, r1, f); ww = lerp(w0, w1, f) / 2; c = sg * (.012 + twin * f ** 1.1 * r / 2.0) if twin else (.10 * f * f * r if style == "turbine" else 0); x = face - dish * (1 - (2 * f - 1) ** 2 * .5 - .5) - .010 * (1 - f); d = lerp(.040, .026, f); e = min(.006, ww * .4)
                L.append([(x - d, c - ww * .72, r), (x - .006, c - ww, r), (x, c - ww + e, r), (x, c + ww - e, r), (x - .006, c + ww, r), (x - d, c + ww * .72, r)] if k.L == 0 else [(x - .01, c - ww, r), (x, c - ww * .7, r), (x, c + ww * .7, r), (x - .01, c + ww, r)])
            L = np.array(L); y, z = L[..., 1].copy(), L[..., 2].copy(); L[..., 1], L[..., 2] = y * cos(a) + z * sin(a), -y * sin(a) + z * cos(a)
            if k.L == 0: k.loft(L, m, True, (False, False), 35)
            else: k.grid(L, m, flip=np.cross(L[1, 0] - L[0, 0], L[0, 1] - L[0, 0])[0] < 0, angle=30)


def wheel(k, name, x, y, R, w, rim, style="five_twin", drop=.007, seg=None, disc=.155, m="veh_alloy", dual=False, tyre_m="veh_tyre", z=None):
    """wheel on the right (x > 0) or left side: node wheel_<name> turns with the axle, node tyre_<name> stays (it is flattened at the ground)"""
    sg = 1 if x > 0 else -1; at = (x, y, R - drop if z is None else z); rr = rim; seg = seg or k.q(30, 16, 7)
    with k.into(f"tyre_{name}", at), k.at(at, sc=(sg if k.L < 2 else 1, 1, 1)):
        if k.L < 2: tyre(k, R, w, rr, drop, seg)
        else: a = np.arange(seg) * tau / seg + pi / seg; c = np.stack([np.cos(a), np.sin(a)], 1) * R / cos(pi / seg) * .985; c[:, 1] = np.maximum(c[:, 1], -(R - drop)); L = [np.c_[np.full(seg, q * w / 2 * sg), c] for q in (-1, 1)]; k.loft(L, tyre_m, True, (True, False), 30); i = c * (rr / R); V = np.r_[np.c_[np.full(seg, w / 2 * sg), c], np.c_[np.full(seg, w / 2 * sg - .004 * sg), i]]; F = [(j, (j + 1) % seg, seg + (j + 1) % seg, seg + j) for j in range(seg)]; k.tris(tyre_m, V, F if sg > 0 else [f[::-1] for f in F], 20)
    with k.into(f"wheel_{name}", at), k.at(at, rz=0 if sg > 0 else 180):
        face = w * .43
        if k.L > 1: c = circle(rr, seg, a0=pi / seg) * .985; k.tris(m, np.c_[np.full(seg, w / 2 - .004), c], [tuple(range(seg))], tint=(.55, .55, .56)); return
        if k.L == 1:
            k.lathe([(rr + .008, w * .45), (rr - .012, w * .43), (rr - .02, w * .2)], m, seg, 30, axis="x"); k.lathe([(0, w * .10), (rr - .02, w * .10)][::-1], "car_trim", seg, axis="x"); spokes(k, style, rr, w, face); k.lathe([(.062, face - .02), (.05, face), (0, face + .003)], m, 8, 40, axis="x"); return
        s2 = 30; k.lathe([(rr + .010, w * .425), (rr + .008, w * .462), (rr - .006, w * .455), (rr - .018, w * .39), (rr - .032, w * .05), (rr - .030, -w * .40)], m, s2, 35, axis="x"); spokes(k, style, rr, w, face, m)
        k.lathe([(0, -w * .28), (rr - .03, -w * .28)][::-1], "car_trim", 14, axis="x")                       # back of the well
        if disc: k.lathe([(disc, -.02), (disc, .004), (.07, .004)], "veh_disc", 20, 30, axis="x"); a = np.radians(np.linspace(20, 95, 4)); L = [[(x0, r * sin(q), r * cos(q)) for x0, r in ((-.045, disc - .055), (.034, disc - .055), (.040, disc - .02), (.030, disc + .018), (-.045, disc + .018))] for q in a]; k.loft(L, "veh_caliper", angle=30)
        k.lathe([(.079, face - .045), (.076, face - .014), (.036, face - .005), (.030, face + .004)], m, 14, 35, axis="x"); k.lathe([(.031, face + .0035), (.026, face + .0065), (0, face + .0070)], "veh_gloss_black", 12, 35, axis="x")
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
    for f, s in ((0, .97), (.12, 1.0), (.45, .93), (.75, .74), (.93, .42), (1, .12)) if k.L == 0 else ((0, 1), (.5, .9), (1, .35)) if k.L == 1 else ((0, 1), (1, .45)): r = rrect(w * s, h * s, rc * s, k.q(4, 2, 1), (-(1 - s) * w * .18, 0)); L.append(np.c_[r[:, 0], np.full(len(r), -d * .45 + d * f), r[:, 1]])
    if foot is not None and k.L < 2: a = np.asarray(foot, float); b = np.asarray(c, float) + (-w * .25, 0, -h * .32); k.sweep([a, lerp(a, b, .6) + (0, 0, -.004), b], rrect(.055, .026, .010, k.q(2, 0)), "veh_gloss_black", scale=[1.25, 1, .95])
    with k.at(c, rz=-yaw):
        k.loft(L, m, angle=50, caps=(False, True)); o = rrect(w * .97, h * .97, rc * .98, k.q(4, 2, 1)); y = -d * .45; p = Polygon(o)
        if k.L > 1: k.tris("veh_gloss_black", np.c_[o[:, 0], np.full(len(o), y), o[:, 1]], [tuple(range(len(o)))[::1]]); return
        with k.at((0, y, 0), rx=90): k.flat(p.difference(p.buffer(-.008)), .0, "car_trim"); k.flat(p.buffer(-.008), -.004, "mirror_silver"); k.solid(p.difference(p.buffer(-.007)), -.012, .0, "car_trim")
        if amber and k.L == 0:                                      # repeater: a narrow strip that follows the housing towards the outside
            f = np.array([.45, .75, .93, 1.0]); a = np.array([.93, .74, .42, .12]); o = np.array([(-w * .22, d * .55), *zip((w * a / 2 - (1 - a) * w * .18)[::-1], (d * (f - .45))[::-1])]); k.sweep(np.c_[o, np.full(len(o), -.014)], [(-.0045, -.004), (.0045, -.004), (.0035, .0022), (-.0035, .0022)], "veh_amber", up=(0, 0, 1))


def handle(k, P, N, up=(0, 0, 1), l=.205, m="car_paint", keyless=True):
    """pull handle on a door: P point, N normal of the skin; runs along y"""
    N = unit(N); T = unit(np.cross(up, N)); U = np.cross(N, T); M = np.eye(4); M[:3, 0], M[:3, 1], M[:3, 2], M[:3, 3] = T, U, N, P; k.M.append(k.M[-1] @ M)
    try:
        if k.L: k.box((0, 0, .015), (l, .024, .014), m, .0, 0); return
        x = np.linspace(-l / 2, l / 2, 9); L = []
        for q in x: f = abs(q) / (l / 2); z = .030 * (1 - max(0, (f - .62) / .38) ** 2 * .62); h = .0125 * (1 - .30 * f ** 4); L.append([(q, h * a, z + .0065 * b) for a, b in ((-.7, -1), (.7, -1), (1, -.2), (.75, .8), (0, 1.05), (-.75, .8), (-1, -.2))])
        k.loft(L, m, angle=45); k.solid(Polygon(rrect(.115, .046, .022, 4, (0, -.002))), -.004, .0012, "veh_gap", .0008, bottom=False)
        for q in (-1, 1): k.box((q * (l / 2 - .016), 0, .008), (.030, .021, .020), m, .005, 1)
    finally: k.M.pop()


def wiper(k, a, b, pivot, N, blade=.60, m="car_trim"):
    """wiper: blade from a to b on the glass (normal N), arm from the pivot to the middle of the blade"""
    a, b, p, N = (np.asarray(q, float) for q in (a, b, pivot, N)); N = unit(N); c = a * .45 + b * .55; k.sweep([a + N * .012, c + N * .012, b + N * .012], [(-.007, -.010), (.007, -.010), (.005, .006), (-.005, .006)], m, up=N); k.sweep([p + N * .010, lerp(p, c, .25) + N * .030, c + N * .022], [(-.011, -.004), (.011, -.004), (.009, .006), (-.009, .006)], m, up=N, scale=[1.2, 1, .6])
    if k.L == 0: k.cyl(p - N * .01, p + N * .022, .017, m, 10, r2=.012, ch=.003)


def bulb(k, c, d, r, m, housing="veh_chrome_soft", depth=.035, seg=None, lens=True):
    """lamp unit: bowl round a point, looking along d; bright core of material m"""
    seg = seg or k.q(14, 8); d = unit(d); T, R, U = frames([np.zeros(3), d], (.1, .05, .99)); M = np.eye(4); M[:3, 0], M[:3, 1], M[:3, 2], M[:3, 3] = R[0], np.cross(d, R[0]), d, c; k.M.append(k.M[-1] @ M)
    try:
        if k.L == 0: k.lathe([(r * .50, -depth), (r * .82, -depth * .55), (r, 0), (r * 1.05, .002), (r * 1.08, -.004)][::-1], housing, seg, 60)
        k.lathe([(r * (.52 if k.L == 0 else 1), -depth * (.98 if k.L == 0 else .2)), (r * .46, -depth * .62), (r * .28, -depth * .40), (0, -depth * .33)] if k.L == 0 else [(r, 0), (0, .004)], m, seg, 60)
    finally: k.M.pop()


# ------------------------------------------------------------------ lettering (own stroke alphabet: capital height 1, x to the right)
GL = dict(T=(.62, [[(0, 1), (.62, 1)], [(.31, 1), (.31, 0)]]), A=(.70, [[(0, 0), (.35, 1), (.70, 0)], [(.13, .34), (.57, .34)]]), X=(.66, [[(0, 0), (.66, 1)], [(0, 1), (.66, 0)]]), I=(.10, [[(.05, 0), (.05, 1)]]))


def letters(k, text, h, m, z=0.0, w=.17, gap=.20):
    """flat lettering in the local xy plane, centred at the origin, h = height"""
    g = []; x = 0
    for c in text:
        a, L = GL[c]; g += [LineString([(x + p, q) for p, q in l]).buffer(w / 2, cap_style="square", join_style="mitre") for l in L]; x += a + gap
    x -= gap; k.flat(shapely.affinity.affine_transform(unary_union(g), [h, 0, 0, h, -x * h / 2, -h / 2]), z, m)
