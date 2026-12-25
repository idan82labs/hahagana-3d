"""chair_task: ergonomic task chair. Five-star aluminium base on twin castors, gas lift, die-cast mechanism with levers, contoured upholstered
seat on a moulded pan, curved mesh back in an oval frame carried by a spine + yoke, lumbar pad, height-adjustable armrests.
Front (the way the sitter looks) = +y. Seat height 0.46, arm pads 0.67, overall height 1.02."""
from furniture_work_kit import *
from scipy.interpolate import CubicSpline

# ---- back: a doubly curved surface y(x, z): lumbar bulge in section, wrapping around the sitter in plan
_yc = CubicSpline([.50, .56, .62, .68, .76, .86, .95, 1.03], [-.246, -.232, -.2195, -.2135, -.2225, -.2455, -.270, -.291])
def back_y(x, z): return _yc(z) + lerp(.95, .72, smoothstep(.68, 1.0, z)) * np.asarray(x) ** 2
def back_n(x, z): e = 1e-3; return unit(np.stack([-(back_y(x + e, z) - back_y(x - e, z)) / (2 * e), np.ones_like(np.asarray(x, float)), -(back_y(x, z + e) - back_y(x, z - e)) / (2 * e)], -1))
BACK = [(0, 1.008), (.12, 1.006), (.182, .990), (.218, .945), (.2285, .880), (.2235, .790), (.211, .695), (.194, .620), (.160, .574), (.085, .560), (0, .558)]
SEAT = [(0, .270), (.125, .268), (.200, .249), (.241, .196), (.2515, .090), (.247, -.030), (.232, -.125), (.187, -.186), (.100, -.205), (0, -.208)]


def crown(x, y): return -.010 * np.exp(-((x / .135) ** 2 + ((y + .055) / .13) ** 2)) + .005 * (x / .25) ** 2 - .013 * smoothstep(.09, .28, y) + .004 * smoothstep(-.06, -.21, y)


def seat(a, zt=.472):
    n = a.q(52, 32); ring = spline_ring(SEAT, n, mirror=True, crowd=1.1); c = A3(0, .02); B = np.c_[ring, np.zeros(n)]
    at = lambda k, d, z: np.c_[c + (inset(ring, d) - c) * k, np.full(n, z)]
    # moulded pan: underside to lip
    P = [(.55, 0, .3930), (.88, 0, .4020), (1, .0030, .4175), (1, .0004, .4212), (1, .0004, .4252), (1, .0050, .4262)] if a.L == 0 else [(.5, 0, .3930), (.9, 0, .4060), (1, .001, .4190), (1, .001, .4260)]
    a.loft([at(*p) for p in P], "plastic_black", caps=(True, False), angle=50)
    # cushion: seam, bulging side, stitched groove, dished top
    L, A, zb = [], .038, .4292
    prof = [(0, 0), (20, 0), (38, 0), (50.5, 0), (54, .0022), (57.5, 0), (73, 0), (90, 0)] if a.L == 0 else [(0, 0), (28, 0), (54, 0), (90, 0)]
    for d, z in ([(.0050, .4256), (.0010, .4285)] if a.L == 0 else [(.003, .4256)]): L.append(at(1, d, z))
    for t, dep in prof:
        q = inset(ring, A * (1 - cos(rad(t))) + dep * cos(rad(t))); z = zb + (zt + crown(q[:, 0], q[:, 1]) - zb - dep) * sin(rad(t)); L.append(np.c_[q, z])
    q0 = inset(ring, A)
    for k in ((.80, .58, .34, .12) if a.L == 0 else (.7, .3)): q = c + (q0 - c) * k; L.append(np.c_[q, zt + crown(q[:, 0], q[:, 1])])
    L = np.array(L); a.loft(L, "fabric_a", caps=(False, True), angle=75, uv=unroll(L, ring, len(L) - (4 if a.L == 0 else 2) - 1))


def back(a):
    n = a.q(62, 38); r = spline_ring(BACK, n, mirror=True, crowd=1.7); x, z = r[:, 0], r[:, 1]; P = np.stack([x, back_y(x, z), z], 1); N = back_n(x, z)
    w = 1 + .28 * smoothstep(.72, .57, z)                          # the frame gets heavier towards the bottom
    e = np.arange(a.q(10, 7)) / a.q(10, 7) * tau; p = np.stack([.0105 * np.sign(np.cos(e)) * np.abs(np.cos(e)) ** .72, .0072 * np.sign(np.sin(e)) * np.abs(np.sin(e)) ** .72], 1)
    a.sweep(P - N * .002, p, "plastic_black", up=N, closed=True, scale=np.c_[w, np.sqrt(w)], angle=70)
    c = A3(0, .785); L = []; r = r[::-1]        # membrane normals face the sitter
    c = c[[0, 1]]; r1 = inset(r[::-1], .0145)[::-1]
    for q in [inset(r[::-1], .004)[::-1]] + [c + (r1 - c) * k for k in ((1, .80, .52, .26) if a.L == 0 else (.8, .4))]: L.append(np.stack([q[:, 0], back_y(q[:, 0], q[:, 1]) + .0012, q[:, 1]], 1))
    uv = np.concatenate([np.stack([l[:, 0], l[:, 2]], 1) for l in L]); a.loft(np.array(L), "mesh_black", caps=(False, True), angle=180, uv=uv)      # taut mesh membrane (two-sided material)


def carrier(a):
    """spine from the mechanism up behind the lumbar to the yoke that holds the frame; lumbar pad on the yoke. LOD0: the spine ends in a rounded plate that is screwed to the rear of the yoke (its front lies 1 mm in the yoke, nothing pierces)"""
    if a.L == 0:
        p = catmull([(0, -.090, .3700), (0, -.170, .3685), (0, -.232, .3820), (0, -.2685, .4200), (0, -.2820, .4800), (0, -.2805, .5600), (0, -.2745, .6200), (0, -.2655, .6680), (0, -.2594, .7000), (0, -.2579, .7160), (0, -.2579, .7320)], 13); p = np.concatenate([p, [(0, -.2579, z) for z in (.7365, .7393, .7405)]])
        s = np.r_[0, np.cumsum(np.linalg.norm(np.diff(p, axis=0), axis=1))]; t = s / s[-1]; nose = np.r_[np.ones(len(p) - 3), .92, .74, .44]
        a.sweep(p, rrect(1, 1, .34, 3), "plastic_black", up=_spine_up(p), scale=np.c_[curve1([0, .3, .62, .85, 1], [.082, .070, .058, .055, .052])(t) * nose, curve1([0, .35, .75, .92, 1], [.030, .024, .017, .0110, .0110])(t) * np.sqrt(nose)], angle=50)
        for m in (1, -1): a.lathe([(0, 0), (.0038, 0), (.0050, .0012), (.0050, .0030)], "metal_black", 12, 40, (m * .0130, -.2653, .7150), "y")       # screw heads
    else:
        p = catmull([(0, -.090, .3700), (0, -.170, .3685), (0, -.232, .3820), (0, -.2685, .4200), (0, -.2820, .4800), (0, -.2805, .5600), (0, -.2710, .6400), (0, -.2560, .7000), (0, -.2460, .7300)], a.q(17, 8)); t = np.linspace(0, 1, len(p))
        a.sweep(p, rrect(1, 1, .34, a.q(3, 1)), "plastic_black", up=_spine_up(p), scale=np.c_[curve1([0, .3, .62, .80, .92, 1], [.082, .070, .058, .058, .078, .118])(t), curve1([0, .35, .75, 1], [.030, .024, .019, .009])(t)], angle=50)
    e = [.2145, .2180, .2196] if a.L == 0 else [.2170]; xs = np.r_[-np.array(e)[::-1], np.linspace(-.2090, .2090, a.q(17, 7)), e]; zs = .714 + .85 * xs ** 2; y = back_y(xs, zs); N = back_n(xs, zs); g = np.abs(xs) / .2196; off = lerp(.0300, .0075, g ** 1.7)
    nose = np.interp(np.abs(xs), [.2090, .2145, .2180, .2196], [1, .94, .74, .34]); a.sweep(np.stack([xs, y, zs], 1) - N * off[:, None], rrect(1, 1, .42, a.q(3, 1)), "plastic_black", up=N, scale=np.c_[lerp(.056, .024, g ** 1.1) * nose, lerp(.0165, .0115, g) * nose], angle=60)
    u = np.linspace(-1, 1, a.q(13, 5)); v = np.linspace(-1, 1, a.q(5, 2)); G = np.zeros((len(u), len(v), 3))
    for i, s in enumerate(u):
        for j, h in enumerate(v): xx = .150 * s; zz = .662 + .034 * h * (1 - .35 * abs(s) ** 3) + .010 * s * s; G[i, j] = xx, back_y(xx, zz) - .0085 - .0035 * abs(h) ** 3, zz
    a.grid(G, "plastic_black", thick=.009, flip=True)
    if a.L == 0:
        for m in (1, -1): a.box((m * .062, back_y(.062, .69) - .0235, .672), (.022, .012, .040), "plastic_black", r=.003)       # sliders that hold the pad on the yoke


def _spine_up(p):
    """profile 'up' of the spine = its outer side (below at the start, behind further up)"""
    T = unit(np.gradient(p, axis=0)); return np.stack([np.zeros(len(p)), -T[:, 2], T[:, 1]], 1)


def armrest(a):
    n = a.q(4, 1); a.box((.150, -.045, .3865), (.150, .056, .0065), "metal_black", r=.002)
    a.sweep(fillet([(.160, -.045, .3990), (.2835, -.045, .3990), (.2835, -.045, .520)], .040, a.q(6, 2)), rrect(.015, .052, .0062, a.q(3, 1)), "alu_satin", up=(0, 1, 0), angle=50)
    S = [(.450, .0300, .0600), (.4535, .0355, .0660), (.500, .0375, .0690), (.560, .0355, .0650), (.6005, .0320, .0590), (.6035, .0275, .0540)] if a.L == 0 else [(.450, .0350, .0660), (.6035, .0320, .0590)]
    a.loft([np.c_[rrect(w, d, min(w, d) * .36, a.q(4, 2), (.2835, -.045)), np.full(4 * (a.q(4, 2) + 1), z)] for z, w, d in S], "plastic_black", angle=50)
    a.slab(rrect(.0190, .0440, .0065, n, (.2835, -.045)), [(0, .600), (0, .642)], "metal_black", caps=(False, False))
    if a.L == 0:
        a.box((.3018, -.045, .566), (.0050, .0200, .0250), "plastic_grey", r=.0022)
        a.slab(rrect(.050, .150, .016, 3, (.2810, -.012)), [(.004, .6365), (0, .6395), (0, .6460)], "plastic_black", caps=(True, False))
    with a.at((.2690, .004, 0), rz=5):
        r = rrect(.086, .252, .036, a.q(6, 4)); P = [(.010, .6440), (.0030, .6452), (.0004, .6500), (0, .6560), (.0010, .6612), (.0042, .6655), (.0095, .6684), (.0170, .6698)] if a.L == 0 else [(.006, .6440), (0, .6520), (.004, .6660), (.014, .6698)]
        L = [np.c_[inset(r, d), np.full(len(r), z)] for d, z in P]
        if a.L == 0: L.append(np.c_[inset(r, .034), np.full(len(r), .6685)])          # dished pad
        a.loft(L, "rubber_black", angle=60)


def castor(a):
    """local frame: origin on the floor under the swivel axis, wheels trail towards -x"""
    x0, rw = -.0195, .0290; s = a.q(18, 10)
    if a.L == 0:
        for m in (1, -1):
            with a.at((x0, 0, rw), s=(1, m, 1)): a.lathe([(0, .0060), (.0262, .0060), (.0290, .0090), (.0290, .0202), (.0268, .0232), (.0225, .0232), (.0210, .0200), (.0065, .0200), (.0052, .0216), (0, .0216)], "plastic_black", s, axis="y", angle=32, mats=["rubber_black"] * 4 + ["plastic_black"] * 5)
        t = np.radians(np.linspace(-20, 172, 12)); a.sweep([(x0 + .0330 * cos(q), 0, rw + .0330 * sin(q)) for q in t], rrect(.0450, .0024), "plastic_black", up=[(cos(q), 0, sin(q)) for q in t], angle=50)
        with a.at((0, .0058, 0), rx=90): a.slab([(x0 + .022, rw - .017), (x0 + .031, rw + .004), (x0 + .0315, rw + .012), (x0 + .025, rw + .022), (x0 + .012, rw + .0310), (x0 - .004, rw + .0325), (x0 - .019, rw + .026), (x0 - .022, rw - .002), (x0 - .008, rw - .020), (x0 + .008, rw - .022)], [(0, 0), (0, .0116)], "plastic_black")
        a.cyl((0, 0, .048), .0098, .0130, "plastic_black", 12, r2=.0088, ch=.0012); a.cyl((0, 0, .060), .0055, .0090, "chrome", 8, caps=(False, False))
    else:
        with a.at((x0, 0, rw)): a.lathe([(0, -.022), (.026, -.022), (.0290, 0), (.026, .022), (0, .022)], "plastic_black", s, axis="y", angle=60)
        a.box((0, 0, .044), (.024, .034, .022), "plastic_black", r=0)


def base(a):
    """five-star base with its castors (each swivelled differently), gas lift"""
    s = a.q(22, 12); P = [(-.80, 0), (.80, 0), (1, .30), (.97, .62), (.79, .86), (.42, .985), (0, 1), (-.42, .985), (-.79, .86), (-.97, .62), (-1, .30)] if a.L == 0 else [(-.85, 0), (.85, 0), (1, .55), (.55, 1), (-.55, 1), (-1, .55)]
    S = [(.028, .0203, .0610, .1222), (.0403, .0293, .0616, .1206), (.0452, .0250, .0620, .1200), (.0516, .0235, .0626, .1190), (.105, .0216, .0655, .1090), (.158, .0193, .0665, .0988), (.212, .0174, .0660, .0905), (.252, .0168, .0645, .0855), (.270, .0156, .0640, .0830), (.2800, .0126, .0645, .0804), (.2846, .0072, .0664, .0768), (.2856, .0026, .0690, .0732)]
    S = S if a.L == 0 else [S[1], S[3], S[5], S[7], S[8], S[10]]
    for k, sw in enumerate((38, 205, 118, 301, 164)):
        with a.at(rz=90 + 14 + 72 * k):
            a.loft([[(r, y * w, lerp(z0, z1, h)) for y, h in P] for r, w, z0, z1 in S], "alu_satin", caps=(False, True), angle=42)
            with a.at((.2600, 0, 0), rz=sw): castor(a)
    a.lathe([(0, .0560), (.0290, .0560), (.0400, .0574), (.0475, .0606), (.0494, .0680), (.0492, .1030), (.0462, .1140), (.0405, .1222), (.0345, .1262), (.0290, .1280), (.0275, .1280), (.0265, .1240)] if a.L == 0 else [(0, .0560), (.0420, .0590), (.0480, .0750), (.0480, .1060), (.0300, .1280), (.0250, .1280)], "alu_satin", s, angle=38)
    a.lathe([(.0250, .110), (.0250, .2580), (.0240, .2605), (.0160, .2620), (.0160, .2650), (.0148, .2660)] if a.L == 0 else [(.0250, .120), (.0250, .2610), (.0140, .2620)], "metal_black", a.q(22, 10), angle=38)
    a.lathe([(.0140, .255), (.0140, .3420)], "chrome", a.q(18, 8)); a.lathe([(.0170, .3240), (.0215, .3250), (.0265, .3440)], "metal_black", a.q(20, 8), angle=50)


def mechanism(a):
    k = a.q(5, 1); a.slab(rrect(.158, .232, .034, k, (0, -.018)), [(.034, .3360), (.018, .3370), (.008, .3415), (.003, .3510), (0, .3700), (0, .3985)] if a.L == 0 else [(.020, .3370), (0, .3600), (0, .3985)], "metal_black", caps=(True, False), angle=48)
    if a.L: return
    a.slab(rrect(.100, .110, .016, 4, (0, -.030)), [(.004, .3340), (0, .3365)], "metal_black", caps=(True, False))                                   # cover plate of the tilt spring
    with a.at((0, .098, .3660)):                                                    # tension knob, looks forward
        a.lathe([(.0125, 0), (.0125, .0100), (.0185, .0120), (.0200, .0150), (.0190, .0420), (.0165, .0455), (0, .0465)], "plastic_black", 20, axis="y", angle=38)
    for m, y, z in ((1, .052, .3715), (-1, .018, .3715)):                             # height and tilt levers
        with a.at(s=(m, 1, 1)):
            a.tube([(.070, y, z), (.150, y + .004, z), (.196, y + .010, z - .004)], .0042, "metal_black", 8, .03, 3)
            with a.at((.2160, y + .0125, z - .0085), rz=8, ry=4): a.box((0, 0, 0), (.054, .021, .0068), "plastic_black", r=.0032, k=1)


def lod2(a):
    """clean low-poly silhouette"""
    a.slab(rrect(.503, .478, .13, 1, (0, .031)), [(.03, .400), (0, .426), (.016, .470)], "fabric_a", mats=["plastic_black", "fabric_a"], bottom="plastic_black", top="fabric_a", angle=60)
    r = inset(spline_ring(BACK, 14, mirror=True, crowd=1.7), -.013)[::-1]; r = np.concatenate([r, (r - (0, .785)) * (.3, .45) + (0, .785)]); a.loft(np.c_[r[:, 0], back_y(r[:, 0], r[:, 1]), r[:, 1]].reshape(2, -1, 3), "mesh_black", caps=(False, True), angle=180, uv=r)
    p = A3([0, -.10, .380], [0, -.274, .420], [0, -.240, .74]); a.sweep(p, rrect(.066, .024), "plastic_black", up=_spine_up(p), caps=(False, True), angle=30)
    a.cyl((0, 0, .110), .025, .240, "metal_black", 5, caps=(False, False)); a.slab(rrect(.15, .22, c=(0, -.02)), [(0, .345), (0, .400)], "metal_black", caps=(True, False))
    for m in (1, -1): a.box((m * .272, .004, .644), (.084, .250, .025), "rubber_black", r=0); a.slab(rrect(.028, .058, c=(m * .283, -.045)), [(0, .400), (0, .646)], "plastic_black", caps=(False, False))
    for k in range(5):
        with a.at(rz=104 + 72 * k):
            a.loft([[(r, -w, z0), (r, w, z0), (r, 0, z1)] for r, w, z0, z1 in ((.0, .038, .060, .128), (.284, .022, .060, .088))], "alu_satin", caps=(False, True), angle=20)
            with a.at((.252, 0, 0), rz=40 * k): a.slab(rrect(.052, .046, .0), [(0, 0), (.006, .060)], "plastic_black", caps=(False, True))


@asset("chair_task", note="front (+y) = the way the sitter looks; seat height 0.46, arm pads 0.67 (fits under a 0.74 desk with the pads just below the top); 5-star base Ø0.63", ao=dict(dist=.25, rays=80))
def chair_task(a):
    if a.L == 2: return lod2(a)
    (a.stat if "-v" in sys.argv else lambda *f: [g(a) for g in f])(base, mechanism, seat, back, carrier)
    for m in (1, -1):
        with a.at(s=(m, 1, 1)): armrest(a)


if __name__ == "__main__": run()
