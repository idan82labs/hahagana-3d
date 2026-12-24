"""Roof terrace seating after brochure page 4: rope lounge chair, sofa, low table, dining set."""
from furniture_outdoor_kit import *

FRAME, ROPE, TEAK, CLOTH, CLOTH2 = "pergola_dark", "rope_beige", "wood_ipe", "fabric_outdoor", "fabric_outdoor_dark"


def leg(top, foot, r0, r1, q, mat=FRAME):
    """tapered round leg with a floor glide; top may sit inside a rail"""
    top, foot = np.array(top, float), np.array(foot, float); d = nrm(top - foot); f = foot + d * .006
    out = [tube([f, foot + d * .04, top] if q == 0 else [f, top], [r1, r1 + (r0 - r1) * .1, r0] if q == 0 else [r1, r0], mat, seg=S(q, 10, 6, 3), caps=S(q, "bevel", "flat", None), up=(0, 1, 0))]
    if q == 0: out.append(lathe([(0, 0), (r1 * .9, 0), (r1 * 1.08, .002), (r1 * 1.08, .008), (r1 * .9, .0095)], "plastic_black", seg=10).move(foot[0], foot[1], 0))
    return out


def smooth(a, b, x):
    t = np.clip((x - a) / (b - a), 0, 1); return t * t * (3 - 2 * t)


def rope_chair_rails():
    zt = lambda y: .598 + .104 * smooth(.10, -.33, y)
    c = catmull([(-.357, .300), (-.372, .05), (-.360, -.205), (-.250, -.342), (0, -.382), (.250, -.342), (.360, -.205), (.372, .05), (.357, .300)], 7); top = np.c_[c, zt(c[:, 1])]
    b = rings_rect(.612, .612, (.155, .055), [(0, 0)], 8, 0, 3)[0]; bot = b + np.array([0, .012, .285]); return top, bot


def roof_rope_chair(q):
    g = Geo(4); top, bot = rope_chair_rails(); rr = .0125; tint = (.93, .90, .86)
    if q < 2:
        a, b = np.array([-.298, .306, .279]), np.array([.298, .306, .279]); P = np.r_[[a, (-.3545, .334, .598)], top[1:-1], [(.3545, .334, .598), b]]; R = np.zeros(len(P)); R[1] = R[-2] = .062; rail = fillet(P, R, S(q, 8, 4, 1))
        if q == 0: g.add(wraps(rail, rr, .0098, ROPE, amp=.0012, seg=5, tint=tint, up=(0, 1, 0), caps="flat").uvswap())
        else: g.add(tube(rail, rr, ROPE, seg=6, caps=None, tint=tint, up=(0, 1, 0)))
        g.add(tube(bot if q == 0 else resample(bot, 22, True), rr, ROPE, seg=S(q, 7, 5, 3), closed=True, tint=(.88, .85, .81)))
    # cords: pairs, alternately on the outer and inner side of the rails, spread over the arms and the back
    U = np.r_[[(-.3545, .325, .598)], top[1:-1], [(.3545, .325, .598)]]; i0 = int(np.argmin(np.hypot(bot[:, 0] + .306, bot[:, 1] - .20))); B = np.roll(bot, -i0, 0); B = B if B[3][1] < B[0][1] else np.roll(bot[::-1], -(len(bot) - 1 - i0), 0); k = int(np.argmin(np.hypot(B[:, 0] - .306, B[:, 1] - .20))); B = np.r_[[(-.306, .290, .285)], B[: k + 1], [(.306, .290, .285)]]
    if q < 2:
        n = S(q, 86, 58, 0); s = (np.arange(n) + .5) / n; w = S(q, .00235, 0, 0); s2 = np.sort(np.r_[s - w, s + w]) if q == 0 else s; s2 = .012 + s2 * .976; e = np.where(np.arange(len(s2)) % 2 == 0, 1, -1); T, Bt = along(U, s2), along(B, s2 + (e * .0012 if q == 0 else 0)); o = nrm(T - np.array([0, -.02, 0]) * 1.0); o[:, 2] = 0; o = nrm(o)
        if q == 0: T, Bt = T + o * (e * .0062)[:, None], Bt + o * (e * .0062)[:, None]
        g.add(ropes(T, Bt, S(q, .0037, .0048, 0), ROPE, seg=S(q, 5, 3, 3), nseg=S(q, 2, 1, 1), rng=g.rng, jitter=S(q, .0012, 0, 0), var=.16))
        for m in (1, -1):   # wrapped posts at the back corners
            a, b = along(U, [.5 + m * .185])[0], along(B, [.5 + m * .185])[0]
            g.add(wraps([a, b], .0095, .0115, ROPE, amp=.0014, seg=5, tint=tint).uvswap() if q == 0 else tube([a, b], .0105, ROPE, seg=5, caps=None, tint=tint))
    else:
        s = np.linspace(0, 1, 10); T, Bt = along(U, s), along(B, s); T[:, 2] += .012; Bt[:, 2] -= .012; o = nrm(T * [1, 1, 0] - [0, -.02, 0]); G = np.array([T + o * .010, T - o * .010, Bt - o * .010, Bt + o * .010]); p = loft(np.swapaxes(G, 0, 1), ROPE, closed=True, caps=True, tint=(.72, .69, .65), ang=40); g.add(p if np.sum(p.fn()[0] * o[0]) > 0 else p.flip())
    for m in (1, -1):
        g.add(leg((m * .290, .288, .290), (m * .322, .352, 0), .0150, .0088, q)); g.add(leg((m * .262, -.232, .292), (m * .318, -.330, 0), .0150, .0088, q))
    if q == 0:
        for y in np.linspace(-.20, .24, 6): g.add(rbox((.60, .046, .003), "mesh_black", (0, y, .290), seg=0))
        for m in (1, -1): g.add(tube([(m * .270, .314, .284), (m * .200, -.290, .284)], .007, FRAME, seg=6, caps=None))
    elif q == 1: g.add(rbox((.56, .52, .004), "mesh_black", (0, .01, .290), seg=0))
    if q == 2: g.add(rbox((.58, .575, .13), CLOTH, (0, .025, .292), seg=0)); g.add(prism(np.array([(-.055, -.18), (.070, -.18), (.060, .10), (.030, .185), (-.010, .185)]), -.25, .25, CLOTH, r=0, seg=0).xf(YZ).rx(15).move(0, -.262, .588)); return g
    g.add(cushion(.576, .572, .112, CLOTH, crown=.020, rad=(.135, .060), edge=.020, q=q, seed=3, noise=.0035, piping=CLOTH, pr=.0036, dish=.006, c=(0, .032, .2965)))
    for p in pillow(.535, .395, .165, CLOTH, q, seed=5, piping=CLOTH, pr=.0033, pinch=.040, noise=.005, slump=.06): g.add(p.rx(90).rx(15.5).move(0, -.268, .590))
    return g


def bar(path, w, h, q, mat=FRAME, up=(1, 0, 0), r=.004, caps=True, **k):
    """flat bar: w along `side`, h along `up`"""
    return tube(path, None, mat, sec=rrect(w, h, r if q < 2 else 0, S(q, 2, 1, 1)), up=up, caps=S(q, "bevel", "flat", None) if caps else None, e=.0015, ang=50, **k)


def pairs(a, b, a2, b2, n, gap, r, q, g, wave=.0015):
    """n pairs of cords between the segments a-b (top) and a2-b2 (bottom)"""
    a, b, a2, b2 = (np.array(v, float) for v in (a, b, a2, b2)); s = (np.arange(n) + .5) / n; L = np.linalg.norm(b - a); w = gap / 2 / L; s = np.sort(np.r_[s - w, s + w]) if q == 0 else s; e = np.where(np.arange(len(s)) % 2 == 0, 1, -1); sk = e * wave / L
    return ropes(a + (b - a) * (s + sk)[:, None], a2 + (b2 - a2) * (s - sk)[:, None], S(q, r, r * 1.5, 0), ROPE, seg=S(q, 5, 3, 3), nseg=1, rng=g.rng, var=.16)


def roof_sofa(q):
    g = Geo(19); X = .926; ft, top = (.394, .388), .570; bk = [(-.392, 0), (-.322, .285), (-.428, .705)]; by = lambda z: bk[1][0] + (bk[2][0] - bk[1][0]) * (z - .285) / .42
    for m in (1, -1):
        front = [(m * X, .400, .006 if q == 0 else 0), (m * X, .386, top), (m * X, by(top) + .012, top)]; back = [(m * X, bk[0][0], .006 if q == 0 else 0), (m * X, bk[1][0], bk[1][1]), (m * X, bk[2][0], bk[2][1])]
        g.add(bar(fillet(front, .042, S(q, 6, 2, 1)) if q < 2 else front, .018, .034, q, up=(0, 1, 0))); g.add(bar(fillet(back, .10, S(q, 6, 2, 1)) if q < 2 else back, .018, .034, q, up=(0, 1, 0)))
        if q == 2: g.add(rbox((.055, .75, .026), TEAK, (m * X, .010, top + .008), seg=0, grain="y")); continue
        g.add(bar([(m * X, .372, .272), (m * X, -.312, .272)], .018, .040, q, up=(0, 0, 1)))
        arm = prism(np.array([(x, y) for x, y in rrect(.064, .775, .026, S(q, 5, 2, 1))]), 0, .020, TEAK, r=.0055, seg=S(q, 3, 1, 0), grain="y", uvo=g.off(2), tint=g.vary(.1)); g.add(arm.move(m * X, .022, top + .0168))
        for y in (.33, .0, -.30) if q == 0 else (): g.add(screw((m * X, y, top - .0165), (0, 0, -1), .005, "steel_brushed", q))
        g.add(pairs((m * X, .340, top - .004), (m * X, -.352, top - .004), (m * X, .345, .280), (m * X, -.298, .280), S(q, 17, 14, 0), .0092, .0036, q, g))
        if q == 0:
            for y in (.400, -.392): g.add(rbox((.024, .040, .007), "plastic_black", (m * X, y, 0), r=.002))
    rails = (((.366, .272), .040, .022), ((-.314, .272), .040, .022), ((bk[2][0] + .002, .693), .034, .020)); L = 2 * X - .010
    for (y, z), h, w in rails: g.add(bar([(-L / 2, y, z), (L / 2, y, z)], w, h, q, up=(0, 0, 1), caps=False))
    if q == 2:
        g.add(rbox((1.80, .012, .400), ROPE, (0, 0, 0), seg=0, mid=True, tint=(.7, .67, .62)).rx(14.2).move(0, -.372, .485))
        for m in (1, -1): g.add(rbox((.89, .70, .150), CLOTH, (m * .452, .025, .285), seg=0)); g.add(rbox((.88, .15, .36), CLOTH, (0, 0, 0), seg=0, mid=True).rx(14).move(m * .450, -.265, .590)); g.add(rbox((.40, .13, .38), CLOTH2, (0, 0, 0), seg=0, mid=True).rx(20).rz(-m * 14).move(m * .660, -.120, .590))
        return g
    g.add(pairs((-.905, bk[2][0] + .002, .690), (.905, bk[2][0] + .002, .690), (-.905, -.326, .286), (.905, -.326, .286), S(q, 52, 42, 0), .0092, .0036, q, g))
    if q == 0: g.add([bar([(x, .362, .272), (x, -.310, .272)], .020, .026, q, up=(0, 0, 1), caps=False) for x in (-.46, 0, .46)]); g.add([rbox((1.83, .050, .003), "mesh_black", (0, y, .291), seg=0) for y in np.linspace(-.25, .32, 7)])
    else: g.add(rbox((1.83, .64, .004), "mesh_black", (0, .02, .289), seg=0))
    for i, m in enumerate((1, -1)):
        g.add(cushion(.892, .705, .130, CLOTH, crown=.026, rad=(.045, .060), edge=.022, q=q, seed=11 + i, noise=.0045, piping=CLOTH, pr=.0038, dish=.010, c=(m * .4525, .034, .2940)))
        for p in cushion(.880, .385, .135, CLOTH, crown=.036, rad=.055, edge=.030, q=q, seed=21 + i, noise=.0060, piping=CLOTH, pr=.0036): g.add(p.move(0, 0, -.0675).rx(-90).rx(14.2).move(m * .4500, -.290, .600))
        for p in pillow(.430, .430, .150, CLOTH2, q, seed=31 + i, piping=CLOTH2, pr=.0032, pinch=.040, noise=.006, slump=.08): g.add(p.rx(90).rx(24 + 3 * i).rz(-m * (15 - 4 * i)).move(m * (.680 - .02 * i), -.105, .640))
    return g


def disc_slats(g, R, n, gap, z, t, mat, q, r=.0028):
    """boards along x clipped by a circle"""
    w = (2 * R - (n - 1) * gap) / n; k = S(q, 4, 2, 1)
    for i in range(n):
        y0 = -R + i * (w + gap); y1 = y0 + w; f = lambda y: math.sqrt(max(1e-6, R * R - y * y)); a0, a1 = math.asin(max(-1, y0 / R)), math.asin(min(1, y1 / R)); k2 = k + 4 * (i in (0, n - 1)) if q == 0 else k + (i in (0, n - 1))
        A = [(R * math.cos(a), R * math.sin(a)) for a in np.linspace(a0, a1, k2 + 1)]; P = [p for p in A + [(-x, y) for x, y in A[::-1]] if True]; Q = [P[0]] + [p for a, p in zip(P, P[1:]) if math.dist(a, p) > .004]
        if math.dist(Q[0], Q[-1]) < .004: Q.pop()
        g.add(prism(Q, z, z + t, mat, r=S(q, r, 0, 0), seg=S(q, 1, 0, 0), grain="x", uvo=g.off(3), tint=g.vary(.22, .035)))


def roof_table_low(q):
    g = Geo(91); R, H = .45, .350; n = S(q, 72, 28, 12)
    ri, h = .4325, .047; ring = [(ri, H - h), (R - .003, H - h), (R, H - h + .003), (R, H - .003), (R - .003, H), (ri + .002, H), (ri, H - .002), (ri, H - h)] if q == 0 else [(ri, H - h), (R, H - h), (R, H), (ri, H), (ri, H - h)]
    g.add(lathe(ring, FRAME, seg=n))
    if q == 2: g.add(lathe([(0, H - .02), (ri, H - .02), (ri, H - .003), (0, H - .003)][2:], TEAK, seg=n, tint=.8, wood=True))
    else: disc_slats(g, ri - .003, 9, .0085, H - .0245, .0215, TEAK, q)
    for m in (1, -1):
        if q < 2: x = m * .262; y = math.sqrt(ri ** 2 - x * x); g.add(bar([(x, -y - .003, H - .0340), (x, y + .003, H - .0340)], .030, .019, q, up=(0, 0, 1), caps=False)); g.add(bar([(-.262, m * .18, H - .0380), (.262, m * .18, H - .0380)], .024, .012, q, up=(0, 0, 1), caps=False))
        for k in (1, -1): g.add(leg((m * .268, k * .268, H - .034), (m * .306, k * .306, 0), .0150, .0088, q))
        if q == 0:
            for k in (1, -1): g.add(lathe([(.0, .0), (.024, .0), (.026, .002), (.026, .008), (0, .008)], FRAME, seg=16).move(m * .268, k * .268, H - .0410))
    return g


def dining_chair(q, seed=0):
    """rope armchair: four straight legs carry the arm-and-back rail; returns parts (front = +y)"""
    g = Geo(60 + seed); zt = lambda y: .648 + .112 * smooth(.20, -.29, y); c = catmull([(-.266, .130), (-.281, -.03), (-.262, -.172), (-.160, -.262), (0, -.288), (.160, -.262), (.262, -.172), (.281, -.03), (.266, .130)], S(q, 4, 2, 1)); top = np.c_[c, zt(c[:, 1])]; low = np.c_[c * [.945, .925], np.full(len(c), .505)]
    if q == 2:      # 36 triangles: seat, wrapped back and arms, four leg ribbons
        g.add(rbox((.47, .46, .055), CLOTH, (0, .005, .420), seg=0).cut((0, 0, -1), (0, -1, 0))); X = np.array([(-.262, .200), (-.235, -.262), (.235, -.262), (.262, .200)])
        g.add(loft(np.stack([np.c_[X * [.95, .94], np.full(4, .490)], np.c_[X, (.645, .765, .765, .645)]]), ROPE, closed=False, tint=(.72, .69, .65)).both())
        for m in (1, -1):
            for y, z in ((.215, .650), (-.235, .500)): s = m * (1 if y > 0 else -1) * .0105; g.add(loft(np.array([[(m * .258 - .0105, y * 1.12 + s, 0), (m * .258 + .0105, y * 1.12 - s, 0)], [(m * .250 - .0105, y + s, z), (m * .250 + .0105, y - s, z)]]), FRAME, closed=False).both())
        return g.parts
    end = lambda m: np.array([m * .256, .212, .632]); P = np.r_[[end(-1)], [(-.262, .178, .6455)] if q == 0 else np.zeros((0, 3)), top, [(.262, .178, .6455)] if q == 0 else np.zeros((0, 3)), [end(1)]]; g.add(tube(P, .0105, ROPE, seg=S(q, 6, 4, 3), caps="flat", tint=(.93, .90, .86), up=(0, 0, 1))); g.add(tube(low, .0075, ROPE, seg=S(q, 5, 4, 3), caps="flat", tint=(.88, .85, .81), up=(0, 0, 1)))
    n = S(q, 21, 18, 0); s = (np.arange(n) + .5) / n; s = np.sort(np.r_[s - .0034, s + .0034]) if q == 0 else s; s = .02 + .96 * s; g.add(ropes(along(top, s), along(low, s), S(q, .0036, .0052, 0), ROPE, seg=S(q, 4, 3, 3), nseg=1, rng=g.rng, var=.16))
    seat = rings_rect(.500, .490, (.09, .05), [(0, 0)], S(q, 4, 2, 1), 0, 1)[0] + [0, .010, .418]; g.add(bar(seat, .022, .014, q, up=(0, 0, 1), closed=True, caps=False) if False else tube(seat, .0100, FRAME, seg=S(q, 6, 4, 3), closed=True))
    for m in (1, -1):
        e = end(m); g.add(tube([(m * .262, .245, .004), (m * .2515, .2165, .43), (e[0], e[1] - .004, e[2] + .004)], [.0095, .0110, .0105], FRAME, seg=S(q, 8, 5, 3), caps="flat", up=(0, 1, 0)))
        j = along(top, [.5 + m * .20])[0]; g.add(tube([(m * .238, -.272, .004), (m * .222, -.212, .43), (j[0], j[1], j[2] - .004)], [.0095, .0110, .0100], FRAME, seg=S(q, 8, 5, 3), caps="flat", up=(0, 1, 0)))
        if q == 0: g.add([lathe([(0, 0), (.0105, 0), (.0118, .002), (.0118, .009), (0, .009)], "plastic_black", seg=8).move(m * x, y, 0) for x, y in ((.262, .245), (.238, -.272))])
    g.add(rbox((.46, .44, .004), "mesh_black", (0, .01, .420), seg=0)); g.add(cushion(.478, .462, .046, CLOTH, crown=.012, rad=(.08, .045), edge=.014, q=1 if q == 0 else 2, seed=seed, noise=.002, piping=CLOTH if q == 0 else None, pr=.0032, c=(0, .012, .4244)))
    return g.parts


def vol(p): c = np.stack([p.P[f[f >= 0]].mean(0) for f in p.F]); return float(np.sum(p.fn() * c) / 3)


def roof_dining_set(q):
    from furniture_outdoor_cafe import plank_top
    g = Geo(260); L, W, H, t = 1.60, .90, .750, .030; plank_top(g, L, W, t, H - t, TEAK, 8, q, gap=.0048, seg=1)
    for m in (1, -1):
        x = m * .640; loop = [(x, -.415, 0), (x, -.385, H - t - .0132), (x, .385, H - t - .0132), (x, .415, 0)]; foot = lambda y: (x, y, .005)
        if q == 2: g.add([tube([(x, k * .415, 0), (x, k * .385, H - t)], .02, FRAME, seg=3, caps=None) for k in (1, -1)]); continue
        g.add(bar(fillet([foot(-.415)] + loop[1:3] + [foot(.415)], .030, S(q, 4, 1, 1)), .050, .026, q, up=(0, 1, 0) if False else (0, 0, 1)))
        if q == 0: g.add([rbox((.054, .032, .006), "plastic_black", (x, k * .415, 0), r=.0015) for k in (1, -1)]); g.add([screw((x + d, y, H - t - .0262), (0, 0, -1), .005, "steel_brushed", q) for d in (-.013, .013) for y in (-.26, .26)])
    if q < 2: g.add([bar([(-.62, y, H - t - .014), (.62, y, H - t - .014)], .030, .026, q, up=(0, 0, 1), caps=False) for y in (-.22, .22)])
    for i, (x, y, r) in enumerate(((-.385, -.788, 2), (.395, -.776, -3), (-.392, .779, 178), (.384, .790, 184), (-1.010, .010, -88), (1.012, -.012, 91))):
        g.add([p.rz(r).move(x, y, 0) for p in dining_chair(q, i)])
    return g


META = {
    "roof_rope_chair": {"note": "p4: wound cord shell, linen cushions, tapered dark legs; seat height 0.42; front +y"},
    "roof_sofa": {"note": "same family as the p4 lounge chair: dark flat-bar frame, cord back and sides, teak arm tops, linen cushions; seat height 0.44; front +y"},
    "roof_table_low": {"note": "round, teak boards in a dark steel ring"},
    "roof_dining_set": {"note": "teak table 1.60 x 0.90 (along x) + 6 cord armchairs, two per long side, one per end; use as one block"},
}

if __name__ == "__main__":
    ids = sys.argv[1:] or list(META)
    for i in ids: save_asset(i, globals()[i], META[i])
