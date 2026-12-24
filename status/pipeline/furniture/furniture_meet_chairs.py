"""chair_visitor (upholstered shell chair on turned oak legs) and chair_meeting (channel-stitched conference chair, five-star base).

    python3 status/pipeline/furniture/furniture_meet_chairs.py [chair_visitor chair_meeting]

Front = the way the sitter looks = +y (back rest at -y).
"""
from furniture_meet_kit import *


# ================================================================= visitor chair
# The shell is a sheet (l = along the wall, z = up) that runs from the right arm tip around the back to the left arm tip.  Its inner and outer
# covers meet in a bull-nosed rim that carries a welt; the rim swoops from arm height to the back.
VC = dict(seat_z=.464, hw=.2195, yb=-.184, yf=.270, z0=.402, zb=.402)
VC_RIM = np.array([(0, .815), (.10, .812), (.20, .797), (.30, .768), (.40, .731), (.50, .697), (.60, .673), (.70, .661), (.80, .656), (.90, .653), (1.0, .650)])


def vc_plan():
    """plan curve of the inner cover at seat level, right tip -> back -> left tip: function l -> (x, y), outward normal; and its half length"""
    hw, yb, r = VC["hw"], VC["yb"], .158; q = [(hw - .002, .172), (hw, .12)] + [(hw, y) for y in np.linspace(.10, yb + r, 4)]
    q += [(hw - r + r * math.cos(a)**.94, yb + r - r * math.sin(a)**.94) for a in np.linspace(0, math.pi / 2, 14)[1:-1]] + [(0, yb)]
    q += [(-x, y) for x, y in q[-2::-1]]; P = resample(np.array(q), 400)
    for _ in range(12): P[1:-1] = (P[:-2] + 2 * P[1:-1] + P[2:]) / 4
    T = norm(np.gradient(P, axis=0)); N = np.stack([T[:, 1], -T[:, 0]], 1); N *= np.sign(np.sum(N * (P - [0, .05]), 1))[:, None]; lp = arclen(P); half = lp[-1] / 2
    f = lambda l: (np.stack([np.interp(l + half, lp, P[:, k]) for k in (0, 1)], -1), norm(np.stack([np.interp(l + half, lp, N[:, k]) for k in (0, 1)], -1))); return f, half


def vc_shell(L):
    plan, half = vc_plan(); seams = (.115,); near = ((0, .0016, .005, .010, .017, .028), (0, .006, .018), (0, .014))[L]; st = (.030, .062, .16)[L]
    ls = set(np.round(stations(-half, half, st, near[1:]), 5))
    if L == 0:
        for q in seams:
            ls = {x for x in ls if abs(abs(x) - q) > .013}
            for d in (-.011, -.0035, 0, .0035, .011): ls |= {round(q + d, 5), round(-q - d, 5)}
    ls = np.array(sorted(ls)); nz = (10, 4, 2)[L]; Rc = .088
    rim = lambda l: spline(VC_RIM[:, 1:], t=np.clip(np.abs(l) / half, 0, 1) * (len(VC_RIM) - 1))[:, 0] if np.ndim(l) else rim(np.array([l]))[0]
    hs = lambda bot, l: None
    def rows(bot):
        """grid of (l, z, e) from the bottom edge to the rim; e = distance from the free edge"""
        out = []
        top = rim(ls); H = top - bot; ts = [None] * nz
        for k in range(nz): out.append(H * (1 - k / nz) if k == 0 else near[-1] + (H - near[-1]) * (1 - k / nz)) # distance q below the rim
        for q in near[::-1]: out.append(np.full(len(ls), q))
        q = np.array(out).T; p = np.repeat((half - np.abs(ls))[:, None], q.shape[1], 1); e = np.minimum(p, q)
        a, b = np.clip(1 - p / Rc, 0, 1), np.clip(1 - q / Rc, 0, 1); k = (a > 0) & (b > 0)
        p2 = np.where(k, Rc * (1 - a * np.sqrt(1 - b * b / 2)), p); q2 = np.where(k, Rc * (1 - b * np.sqrt(1 - a * a / 2)), q)
        l2 = np.sign(ls)[:, None] * (half - p2); z = np.stack([rim(l2[:, j]) for j in range(l2.shape[1])], 1) - q2; h = np.clip((z - bot) / H[:, None], 0, 1)
        slant = .034 * sstep(.55, 1., np.abs(l2) / half) * h; return l2 * (1 - slant), z, e, h
    def face(side, bot):
        l, z, e, h = rows(bot); P, N = plan(l); d = np.abs(l) / half; back = 1 - sstep(.12, .62, d); R = .0165; bn = np.sqrt(np.clip(1 - (1 - np.clip(e / R, 0, 1))**2, 0, 1)); hh = np.clip((z - .430) / (.80 - .430), 0, 1.05)
        lean = lerp(.030, .060, back) * hh**1.2; lumbar = -.013 * back * np.exp(-((z - .585) / .075)**2); mid = lean + lumbar + .017; th = lerp(.0155, .0185, back) + .004 * np.sin(math.pi * np.clip(h, 0, 1))
        val = sum(np.exp(-((np.abs(l) - q) / .0042)**2) for q in seams) * (.0030 if L == 0 else 0) * sstep(.0, .012, e); puff = fbm(l, z, "vc" + str(side), 2, 3.4) * (.0012 if L < 2 else 0) * sstep(.004, .05, e)
        o = mid + side * (th * bn - val + puff * bn); V = np.concatenate([P + N * o[..., None], z[..., None]], -1); return V, np.stack([l * (1 if side > 0 else -1), z], -1)
    A, ua = face(-1, VC["z0"]); B, ub = face(1, VC["zb"]); n = len(ls); B, ub = B[:, ::-1], ub[:, ::-1]
    P, N = plan(ls); bn = np.sqrt(np.clip(1 - (1 - np.clip((half - np.abs(ls)) / .0165, 0, 1))**2, 0, 1))
    tuck = [np.c_[P + N * (.017 + o * (bn if o > 0 else np.ones(n)))[:, None], np.full(n, VC["zb"] + dz)] for o, dz in (((.010, -.006), (-.010, -.009), (-.066, -.008)) if L == 0 else ((-.066, -.008),))]
    B = np.concatenate([B, np.array(tuck).transpose(1, 0, 2)], 1); ub = np.concatenate([ub, np.stack([np.c_[ls, np.full(n, VC["zb"] - .02 * (k + 1))] for k in range(len(tuck))], 1)], 1)
    objs = [grid("inner", A, "fabric_a", uv=ua), grid("outer", B, "fabric_a", uv=ub + [1.7, 0])]
    if L == 0:      # seat board in the joint between seat and shell, with closed front ends
        zg = VC["zb"] - .0035; objs.append(grid("gutter", np.stack([np.c_[P + N * o, np.full(n, zg)] for o in (-.052, .017)], 1), "fabric_a"))
        for e in (0, -1):
            q = np.array([[*(P[e] + N[e] * o), z] for o, z in ((-.052, zg), (.017, zg), (.017, VC["zb"] - .006), (.007, VC["zb"] - .009), (-.049, VC["zb"] - .008))]); v = np.cross(q[1] - q[0], q[3] - q[0]); q = q if v[1] > 0 else q[::-1]; objs.append(mesh(f"gutend{e}", q, [list(range(5))], "fabric_a", q[:, [0, 2]], 30))
    if L < 2:
        i = A.shape[1] - 1; w = np.concatenate([A[0, 1:], A[1:, i], A[-1, :-1][::-1]])   # right front edge, rim, left front edge
        w = resample(w, step=(.019, .05)[L]); w = np.vstack([w[:1] + [[-.004, -.024, -.0085], [-.001, -.007, -.0055]], w, w[-1:] + [[.001, -.007, -.0055], [.004, -.024, -.0085]]])      # ends tucked under
        objs.append(cord("welt", w, .0033, "fabric_a", (5, 4)[L], closed=False))
    return objs


def vc_seat(L):
    """seat pad: crowned, waterfall front, boxed edge with a welt"""
    hw, yb, yf = VC["hw"] - .0025, VC["yb"] + .003, VC["yf"]; w, d = hw * 2, yf - yb; cy = (yf + yb) / 2; z = VC["seat_z"]
    st, ed = ((.038, (.003, .010, .022, .040, .060)), (.075, (.010, .030)), (.24, ()))[L]; xs, ys = stations(-hw, hw, st, ed), stations(-d / 2, d / 2, st, ed); A, B = np.meshgrid(xs, ys, indexing="ij")
    e = np.minimum(hw - np.abs(A), d / 2 - np.abs(B)); X, Y = square_to_rrect(A, B, w, d, .080); a, b = A / hw, B / (d / 2); R = .020; bn = np.sqrt(np.clip(1 - (1 - np.clip(e / R, 0, 1))**2, 0, 1))
    front = sstep(.40, 1., b)**1.6; top = z - .016 + bn * .016 + .012 * (1 - a**2) * (1 - (b * .92)**4) - .017 * front - .005 * np.exp(-((a / .45)**2 + ((b + .10) / .45)**2)) + .0011 * fbm(A, B, "vcs", 2, 4.)
    Y = Y + .010 * (1 - a**2) * sstep(0, 1, b)                       # slightly bowed front edge
    V = np.stack([X, Y + cy, top], 2); objs = [grid("seat_top", V, "fabric_a", uv=np.stack([A, B * 1.02], 2))]
    nx, ny = X.shape; per = [(i, 0) for i in range(nx)] + [(nx - 1, j) for j in range(1, ny)] + [(i, ny - 1) for i in range(nx - 2, -1, -1)] + [(0, j) for j in range(ny - 2, 0, -1)]
    ring = np.array([V[k] for k in per]); c = np.array([0, cy, 0]); low = ring.copy(); low[:, 2] = z - .066 - .006 * np.array([front[k] for k in per]); out = norm((ring - c) * [1, 1, 0]); rows = [ring]
    if L == 0: rows += [ring * [1, 1, .72] + low * [0, 0, .28] + out * .0034, ring * [1, 1, .3] + low * [0, 0, .7] + out * .003]
    rows += [low - out * .003, np.c_[(low - out * .016)[:, :2], low[:, 2] - .008], np.c_[low[:, :2] * .70 + c[:2] * .30, low[:, 2] - .006]]; rows = rows if L == 0 else rows[:-2] + rows[-1:]
    objs.append(grid("seat_side", np.array(rows).transpose(1, 0, 2), "fabric_a", close_u=True, flip=True))
    if L < 2: objs.append(cord("seat_welt", ring + out * .0014 - [0, 0, .0006], .0032, "fabric_a", (5, 4)[L], step=(.021, .055)[L]))
    pan = rrect(.36, .37, .10, (5, 3, 1)[L]) + [0, .035]             # black dust cover, carries the leg sockets
    objs.append(slab("pan", pan, [(.012, .384), (0, .390), (0, .412)], "plastic_black", angle=40)); return objs


def vc_legs(L):
    objs = []; seg = (14, 8, 4)[L]
    for k, (x0, y0, x1, y1) in enumerate([(.168, .178, .232, .247), (-.168, .178, -.232, .247), (.150, -.150, .222, -.256), (-.150, -.150, -.222, -.256)]):
        top, bot = np.array([x0, y0, .405]), np.array([x1, y1, .0]); d = bot - top; ln = np.linalg.norm(d)
        t = np.array([0, .04, .30, .65, .985, 1.]) if L == 0 else np.array([0, .3, 1.]) if L == 1 else np.array([0, 1.]); r = np.interp(t, [0, .3, 1], [.0165, .0152, .0088]); r[-1] = .0088 if L else .0074
        o = sweep(f"leg{k}", top + d * t[:, None], circle(1., seg), "wood_oak", start=(1, 0, 0), scale=r, angle=50); objs.append(o)
        if L == 0:
            objs.append(cylinder(f"glide{k}", (x1, y1, 0), .0095, .004, "plastic_black", 10))
            q = top + d * .035; objs.append(cylinder(f"ferrule{k}", (q[0] - d[0] * .012, q[1] - d[1] * .012, .392), .0215, .012, "metal_black", 12))
    for o in objs:   # cut the splayed leg ends flush with the floor
        V = verts(o); V[:, 2] = np.maximum(V[:, 2], .0025 if o.name.startswith("leg") and L == 0 else 0); set_verts(o, V)
    return objs


def vc_low():
    """LOD2: closed bucket, seat block, four square legs"""
    objs = vc_shell(2)
    objs.append(slab("s", rrect(VC["hw"] * 2 - .01, VC["yf"] - VC["yb"], .075, 1, 0, (VC["yb"] + VC["yf"]) / 2), [(.012, .400), (0, .415), (0, .450), (.014, .466)], "fabric_a", angle=60)); return objs + vc_legs(2)


@asset("chair_visitor", stretch=None, note="upholstered shell on turned oak legs; front (view of the sitter) = +y; seat height 0.47, arm height 0.65")
def chair_visitor(L):
    return vc_low() if L == 2 else vc_shell(L) + vc_seat(L) + vc_legs(L)


# ================================================================= meeting chair
MC_SPINE = Spine([(.258, .402), (.262, .422), (.250, .441), (.215, .4515), (.140, .4530), (.050, .4475), (-.050, .4405), (-.125, .4420), (-.176, .4640), (-.2010, .5080), (-.2095, .5650), (-.2150, .6300), (-.2270, .7100), (-.2450, .7950), (-.2640, .8640), (-.2750, .8950)], side=-1)
MC_T, MC_PITCH = .027, .0505


def MC_ARM(x): return .236 + (np.asarray(x) - .236) * .78      # arm loop stays inside the 0.565 m that the plan pitch leaves


def mc_w(b): return .2235 - .010 * sstep(.52, 1., np.asarray(b) / MC_SPINE.L)


def mc_pad(L):
    """one continuous sling: channel stitched front, flatter channels on the back, held between the side rails"""
    S = MC_SPINE; n = int(round(S.L / MC_PITCH)); pitch = S.L / n; R = MC_T / 2; bs = [0, .0025, .007]
    if L == 0:
        bs = [0, .002, .0065]
        for k in range(1, n): bs += [k * pitch + d for d in (-.0042, 0, .0042)] + [(k + .5) * pitch]
        bs += [q * pitch for q in (.25, .75, 1.25, 1.75)] + [.5 * pitch, S.L - .0065, S.L - .002, S.L]
    elif L == 1: bs = [0, .004] + [k * pitch for k in range(1, n)] + [(k + .5) * pitch for k in range(n)] + [S.L - .004, S.L]
    else: bs = [0, .035, .24, .40, .465, .56, .78, S.L]
    bs = np.array(sorted(bs)); e = np.minimum(bs, S.L - bs); fr = np.mod(bs / pitch, 1); rib = np.abs(np.sin(math.pi * fr))**.55; rib[(bs < pitch * .5) | (bs > S.L - pitch * .5)] = 1; depth = (.0052, .0052, 0)[L]
    u = np.array([(0, .012, .045, .16, .40, .62, .80, 1)[k] for k in range(8)]) if L == 0 else np.array([0, .05, .5, 1.]) if L == 1 else np.array([0, 1.])
    af = np.concatenate([-1 + u, (1 - u)[::-1][1:]]) if L < 2 else np.array([-1., 1.]); ab = (af if L == 0 else np.array([-1, 0, 1.]) if L == 1 else af)[::-1]
    if L == 0: ab = np.array([1, .988, .955, .6, 0, -.6, -.955, -.988, -1])
    w = mc_w(bs)[:, None]; V, UV = [], []
    for a, sg in ((af, 1), (ab, -1)):
        A = a[None, :] * w; ed = bull(w - np.abs(A), R * .9) if L < 2 else np.full(A.shape, .8); t = ed * bull(e, R)[:, None] * R if L < 2 else np.full(A.shape, R * .9)
        seat = 1 - sstep(.42, .54, bs / S.L)[:, None]; dish = lerp(.011, .005, seat) * np.abs(a[None, :])**2.2; r_ = (rib[:, None] - 1) * depth * (1 if sg > 0 else .55) * np.clip(ed * 1.2, 0, 1); q = fbm(A * 2 + sg, bs[:, None] * 2, "mc", 2, 2.) * (.0009 if L < 2 else 0) * ed
        h = dish + sg * (t + r_ * bull(e, R)[:, None] + q); V.append(S.map(A, np.repeat(bs[:, None], len(a), 1), h)); UV.append(np.stack([sg * A, np.repeat(bs[:, None], len(a), 1)], -1) + (0 if sg > 0 else .77))
    P, uv = np.concatenate(V, 1), np.concatenate(UV, 1); uv = np.concatenate([uv, uv[:, :1]], 1); return [grid("sling", P, "fabric_a", close_v=True, uv=uv)] + ([] if L < 2 else mc_caps(P))


def mc_caps(P):
    m = P.shape[1]; return [mesh("cap", np.concatenate([P[0], P[-1]]), [list(range(m)), list(range(m, 2 * m))[::-1]], "fabric_a")]


def mc_rails(L):
    S = MC_SPINE; b = np.concatenate([np.linspace(0, .075, 9), np.linspace(.075, .41, 7)[1:], np.linspace(.41, .56, 8)[1:], np.linspace(.56, S.L, 9)[1:]]) if L == 0 else np.linspace(0, S.L, 15); n = len(b); x = mc_w(b) + .0052; P = S.map(x, b, np.full(n, -.0030)); P[0] += (0, .001, -.004); tip = np.ones((n, 2)); tip[0] = tip[-1] = .72
    P = np.vstack([P[:1] + (P[:1] - P[1:2]) * .12, P, P[-1:] + (P[-1:] - P[-2:-1]) * .20]); tip = np.vstack([[.35, .35], tip, [.35, .35]]); tip[1] = tip[-2] = .88
    r = sweep("rail", P, rrect(.0130, .0290, .0052, 1) if L == 0 else np.array([(.006, .013), (-.006, .013), (-.006, -.013), (.006, -.013)]), "alu_silver", start=(1, 0, 0), scale=tip, angle=50 if L == 0 else 60)
    objs = [r, mirror(r, 0, "rail_m")]
    for q, (b0, off, rr) in enumerate(((.660, -.026, .0070), (.905, -.021, .0060), (.115, -.0215, .0085), (.330, -.0215, .0085))):   # spreaders behind the back and below the seat
        a = np.array([-1, -.96, -.6, 0, .6, .96, 1]) if L == 0 else np.array([-1, 0, 1.]); w = float(mc_w(b0)) + .004; f = 1 - np.abs(a)**6
        objs.append(sweep(f"spreader{q}", S.map(a * w, np.full(len(a), b0), -.006 + (off + .006) * f), circle(rr, (8, 5)[L]), "alu_silver", start=(0, 0, 1), angle=50))
    return objs


def mc_arms(L):
    K = np.array([(.2360, .098, .437), (.2520, .110, .455), (.2620, .121, .505), (.2660, .127, .565), (.2670, .115, .612), (.2670, .080, .633), (.2670, .010, .6380), (.2665, -.070, .6360), (.2640, -.135, .6300), (.2560, -.185, .6205), (.2360, -.2175, .6130)])
    K[:, 0] = MC_ARM(K[:, 0]); P = spline(K, (27, 11)[L]); s = np.ones((len(P), 2)); t = np.linspace(0, 1, len(P)); s[:, 0] = 1.15 - .30 * np.abs(2 * t - 1)**2; a = sweep("arm", P, rrect(.0200, .0092, .0034, 1) if L == 0 else rrect(.020, .0092, .002, 0), "alu_silver", start=(1, 0, 0), scale=s, angle=50); objs = [a]
    # soft pad
    ys = np.array([-1, -.985, -.94, -.8, -.35, .1, .6, .88, .965, .99, 1]) if L == 0 else np.array([-1, -.9, 0, .9, 1]); hw = .0212 * bull(1 - np.abs(ys), .16)**.8; hw = np.maximum(hw, .002); y = -.022 + ys * .108; zc = np.interp(y, P[::-1, 1][:-6], P[::-1, 2][:-6]) + .0042
    sec = np.array([(1, 0), (.96, .55), (.72, .88), (0, 1), (-.72, .88), (-.96, .55), (-1, 0)]) if L == 0 else np.array([(1, 0), (.8, .85), (-.8, .85), (-1, 0)])
    hh = .0165 * bull(1 - np.abs(ys), .10); G = np.array([[(MC_ARM(.2668) + q[0] * hw[i], y[i], zc[i] + q[1] * hh[i]) for q in sec] for i in range(len(ys))]); pad = grid("armpad", G, "plastic_black", close_v=True, angle=60); objs.append(pad)
    return objs + [mirror(o, 0, o.name + "_m") for o in objs]


def mc_base(L):
    objs = []; seg = (24, 10)[L]
    objs.append(lathe("hub", [(.026, .083), (.034, .085), (.037, .092), (.036, .112), (.031, .124), (.0265, .128)] if L == 0 else [(.036, .085), (.034, .118), (.026, .128)], "alu_silver", seg, 40))
    objs.append(lathe("column", [(.0255, .120), (.0255, .246), (.0245, .249), (.0205, .250)] if L == 0 else [(.0255, .12), (.0255, .25)], "plastic_black", seg)); objs.append(lathe("piston", [(.0140, .245), (.0140, .376)], "chrome", (18, 8)[L], close_top=False, close_bottom=False))
    # tilt mechanism with a paddle lever
    objs.append(bar("mech", (0, -.005, .372), (.105, .200, .040), "alu_dark", .010 if L == 0 else 0, 2)); objs.append(lathe("boss", [(.030, .356), (.034, .372)], "alu_dark", (18, 8)[L]))
    if L == 0:
        objs.append(tube("lever", [(.045, .02, .392), (.120, .025, .392), (.165, .028, .386), (.187, .030, .381)], .0040, "metal_black", 8)); objs.append(bar("paddle", (.200, .031, .3755), (.040, .020, .006), "plastic_black", .0025, 1))
    for k in range(5):
        a = rad(90 + 72 * k); c, s_ = math.cos(a), math.sin(a); r = np.array([.020, .060, .120, .190, .240, .262]) if L == 0 else np.array([.02, .262]); z = np.interp(r, [.02, .06, .12, .19, .262], [.1060, .1045, .0985, .0905, .0835]); P = np.c_[r * c, r * s_, z]
        sc = np.stack([np.interp(r, [.02, .06, .262], [1.15, 1.0, .60]), np.interp(r, [.02, .262], [1.1, .66])], 1); sec = np.array([(.5, -.42), (.42, .20), (.20, .5), (-.20, .5), (-.42, .20), (-.5, -.42)]) * [.042, .031] if L == 0 else np.array([(.5, -.42), (.3, .5), (-.3, .5), (-.5, -.42)]) * [.042, .031]
        objs.append(sweep(f"star{k}", P, sec, "alu_silver", up=(0, 0, 1), scale=sc, angle=42)); e = P[-1]
        if L == 0: objs.append(lathe(f"end{k}", [(.0112, .062), (.0135, .066), (.0135, .087), (.0095, .0920)], "alu_silver", 12, 50, (e[0], e[1], 0)))
        objs += mc_castor(L, k, e, (208, 61, 146, 300, 97)[k])
    return objs


def mc_castor(L, k, e, ang):
    a = rad(ang); d = np.array([math.cos(a), math.sin(a), 0]); ax = np.array([d[1], -d[0], 0]); c = np.array([e[0], e[1], .0245]) + d * .0165; objs = []; R = Matrix(((ax[0], d[0], 0, c[0]), (ax[1], d[1], 0, c[1]), (0, 0, 1, c[2]), (0, 0, 0, 1)))   # local x = axle, y = trail direction
    for sg in (-1, 1):
        if L == 0: w = lathe(f"wheel{k}{sg}", [(.0212, -.0055), (.0245, -.0022), (.0245, .0022), (.0212, .0055)], "plastic_black", 15, 50)
        else: w = lathe(f"wheel{k}{sg}", [(.0245, -.0055), (.0245, .0055)], "plastic_black", 7, 50)
        w.data.transform(Matrix.Translation((sg * .0115, 0, 0)) @ Matrix.Rotation(math.pi / 2, 4, "Y")); w.data.transform(R); objs.append(w)
    if L == 0:   # hood over the wheels and the stem
        t = np.linspace(rad(-8), rad(188), 9); P = np.stack([np.zeros(9), .0205 * np.cos(t) * 1.02, .0205 * np.sin(t) * 1.12], 1); h = sweep(f"hood{k}", P, rrect(.0112, .0085, .002, 0), "plastic_black", start=(1, 0, 0), angle=50); h.data.transform(R); objs.append(h)
        objs.append(cylinder(f"stem{k}", (e[0], e[1], .038), .0055, .030, "metal_black", 8))
    else: objs.append(lathe(f"stem{k}", [(.0075, .036), (.0075, .080)], "plastic_black", 4, close_top=False, close_bottom=False, c=(e[0], e[1], 0)))
    return objs


def mc_low():
    S = MC_SPINE; objs = mc_pad(2)
    for sg in (-1, 1):
        P = np.array([(.236, .10, .44), (.262, .124, .60), (.267, .07, .642), (.267, -.12, .640), (.238, -.215, .615)]) ; P[:, 0] = MC_ARM(P[:, 0]) * sg; objs.append(sweep(f"arm{sg}", P, np.array([(.011, -.006), (0, .012), (-.011, -.006)]), "alu_silver", start=(1, 0, 0), caps=False, angle=60))
    objs.append(lathe("col", [(.028, .09), (.022, .43)], "plastic_black", 5, close_top=False, close_bottom=False, angle=80))
    for k in range(5):
        a = rad(90 + 72 * k); c, s = math.cos(a), math.sin(a); objs.append(sweep(f"star{k}", [(0, 0, .115), (.262 * c, .262 * s, .083)], np.array([(.018, -.014), (0, .016), (-.018, -.014)]), "alu_silver", up=(0, 0, 1), scale=[1.1, .7], caps=False, angle=60)); objs.append(bar(f"castor{k}", (.268 * c, .268 * s, 0), (.036, .040, .062), "plastic_black", 0, rot=math.degrees(a)))
    return objs


@asset("chair_meeting", stretch=None, note="conference swivel chair, channel stitched sling between polished rails, loop arms, five-star base on castors; front = +y; 0.565 wide, fits the 0.58 m chair pitch of the plans")
def chair_meeting(L):
    return mc_low() if L == 2 else mc_pad(L) + mc_rails(L) + mc_arms(L) + mc_base(L)


if __name__ == "__main__": run()
