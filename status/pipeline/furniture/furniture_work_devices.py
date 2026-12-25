"""pc_monitor, pc_monitor_b, pc_dual, laptop, desk_lamp, printer_mfp.
Desk-top items: z = 0 is the desk top, the user sits at -y and looks to +y, so screens face -y."""
from furniture_work_props import *
from furniture_work_screens import screen, logo
import furniture_keys as keys


# ------------------------------------------------------------------ keyboard and mouse
UNIT = .0190
ROWS = [[1] * 15, [1] * 13 + [2], [1.5] + [1] * 12 + [1.5], [1.75] + [1] * 11 + [2.25], [2.25] + [1] * 10 + [2.75], [1.25] * 3 + [6.25] + [1.25] * 4]


def keycap(a, x, y, w, h, m, key=None, gap=.0030, z=0.0, t=.0031):
    """key = its name in furniture_keys: the printed strip lies over the upper part of the key top, the plain cell of the print sheet on the rest (None = nothing printed)"""
    a.slab(rrect(w - gap, h - gap, c=(x, y)), [(0, z), (.0005, z + t * .72), (.0019, z + t)], m, caps=(False, True), angle=65, top="lobby_print", uvo=(0, 0))
    p = a.parts.pop(); q = np.asarray(p["uv"]); s, r = (q[:, 1] - q[:, 1].min()) / np.ptp(q[:, 1]), (q[:, 0] - q[:, 0].min()) / np.ptp(q[:, 0]); P = p["V"][list(p["F"][0])]        # the top, a quad: uv = (y, x) of the kit
    at = lambda u, v, A: ((np.where(s > .5, u, 1 - u) * np.where(r > .5, v, 1 - v))[:, None] * A).sum(0); W, H = np.ptp(q[:, 1]) * 1000, np.ptp(q[:, 0]) * 1000; cw = keys.CW / keys.PPM; k = W / cw if abs(W / cw - 1) < .08 else 1; sw, sh = min(1, k * cw / W), k * keys.HIGH[keys.kind(key)] / keys.PPM / H if key else 0
    plain = keys.cell_uv("", 3); tops = ([(0, 1 - sh, sw, 1, keys.cell_uv(key))] + ([(sw, 1 - sh, 1, 1, plain)] if sw < .999 else []) if key else []) + [(0, 0, 1, 1 - sh, plain)]
    for u0, v0, u1, v1, (a0, b0, a1, b1) in tops:
        c = ((u0, v0), (u1, v0), (u1, v1), (u0, v1)); a.parts.append({**p, "V": np.array([at(*e, P) for e in c]), "F": [(0, 1, 2, 3)], "N": unit(np.array([at(*e, p["N"]) for e in c])), "uv": np.array([(a0, 1 - b0), (a1, 1 - b0), (a1, 1 - b1), (a0, 1 - b1)]), "c": p["c"][:4]})        # 1 - v: the exporter of this group turns v round, the print sheet counts it upwards


def keyboard(a, c, m="alu_dark", caps="plastic_black", numpad=True):
    """c = centre on the desk; .444 x .126 (with number pad)"""
    fr = .0135; nav = 3 * UNIT; w = 15 * UNIT + .014 + ((nav + 4 * UNIT + .012) if numpad else 0); d = 5 * UNIT + fr + .0175
    with a.at((c[0], c[1], .0018), rx=3.6), a.at((0, 0, .0030)):
        if a.L == 2: a.box((0, 0, 0), (w, d, .0085), caps, r=0); return
        a.slab(rrect(w, d, .010, a.q(5, 1)), [(.0016, 0), (0, .0016), (0, .0056), (.0012, .0068)] if a.L == 0 else [(0, 0), (0, .0068)], m, angle=50, caps=(True, True))
        for s in (-1, 1): a.box((s * (w / 2 - .035), d / 2 - .012, -.0068), (.030, .008, .0075), "rubber_black", r=0) if a.L == 0 else None
        x0, y0, z = -w / 2 + .007, -d / 2 + .007, .0067; tops = [y0 + 5 * UNIT + .003 + fr / 2] + [y0 + (4.5 - i) * UNIT for i in range(5)]
        blocks = [(x0, ROWS, keys.MAIN)]
        if numpad: xn = x0 + 15 * UNIT + .006; xp = xn + nav + .006; blocks += [(xn, [[1] * 3, [1] * 3, [1] * 3, [], [None, 1, None], [1] * 3], keys.NAV), (xp, [[1] * 4, [1] * 4, [1] * 4, [1] * 4, [1] * 4, [2, 1, 1]], keys.PAD)]
        for bx, rows, names in blocks:
            for i, row in enumerate(rows):
                h = fr if i == 0 else UNIT
                if a.L == 1:
                    q = [k for k in row if k]
                    if q: off = next(j for j, k in enumerate(row) if k); a.slab(rrect(sum(q) * UNIT - .003, h - .003, c=(bx + (off + sum(q) / 2) * UNIT, tops[i])), [(0, z), (.0012, z + .0031)], caps, caps=(False, True))
                    continue
                x = bx
                for k, name in zip(row, names[i], strict=True):
                    if k: keycap(a, x + k * UNIT / 2, tops[i], k * UNIT, h, caps, name, z=z)
                    x += (k or 1) * UNIT


def mouse(a, c, rz=0.0, m="plastic_black"):
    """.062 x .112 x .038, buttons towards +y"""
    half = lambda s: .0310 * np.maximum(1 - np.abs(s) ** 3.2, 0) ** .42 * (1 - .05 * s) + (.0014 if a.L == 0 else .0055) * np.abs(s) ** 6        # half width along the length
    if a.L == 0:        # outline of 56 pieces, closer together where it turns (at most 10 degrees per corner, 0.1 mm off the curve)
        f = np.sin(np.linspace(-pi / 2, pi / 2, 4001)); d = np.diff(np.stack([half(f), f * .056], 1), axis=0); l = np.r_[0, np.cumsum(np.hypot(*d.T))]; q = np.r_[0, np.cumsum(np.abs(np.diff(np.unwrap(np.arctan2(d[:, 1], d[:, 0])))))]; ys = np.interp(np.linspace(0, 1, 29), .6 * l / l[-1] + .4 * np.r_[q, q[-1]] / q[-1], f)
    else: ys = np.array([-1, -.75, -.2, .5, 1]) if a.L == 1 else np.array([-1, -.5, .5, 1])
    n = a.q(24, 10, 6); top = curve1([-1, -.75, -.3, .2, .7, 1], [.012, .0275, .0385, .0355, .0255, .0150]); t = pi / 2 + np.arange(n) / n * tau
    with a.at(c, rz=rz):
        L = []
        for s in ys: w = float(half(s)); h = float(top(s)); L.append(np.stack([w * np.sign(np.cos(t)) * np.abs(np.cos(t)) ** .72, np.full(n, s * .056), .0012 + (h - .0012) * (.5 + .5 * np.sign(np.sin(t)) * np.abs(np.sin(t)) ** .80)], 1))
        a.skin(L, m, angle=70)
        if a.L: return
        pr = lambda ss, dz=.0003: [(0, s * .056, float(top(s)) + dz) for s in ss]
        a.sweep(pr(np.linspace(.10, .985, 8)), rrect(.0011, .0012), "rubber_black", up=(0, 0, 1)); a.lathe([(.0085, -.0036), (.0108, -.0030), (.0108, .0030), (.0085, .0036)], "rubber_black", 16, c=(0, .60 * .056, float(top(.6)) - .0066), axis="x", angle=30)
        s = np.linspace(-1, 1, 7); w = .0292; a.sweep([(x * w, .10 * .056 - .004 * x * x, .0012 + (float(top(.10 - .07 * x * x)) - .0012) * (.5 + .5 * (1 - abs(x) ** (1 / .72 * 2)) ** .4) + .0002) for x in s * .86], rrect(.0010, .0010), "rubber_black", up=(0, 0, 1))


# ------------------------------------------------------------------ flat panel
AW, AH = .5977, .3362            # active area of a 27" panel


def panel(a, kind, back="alu_satin"):
    """27" monitor head; local frame = a.face(): origin in the middle of the picture on the front plane, z towards the viewer; back plane z = -.046"""
    ox, oy0, oy1 = .0078, .0218, .0080; W, H = AW + 2 * ox, AH + oy0 + oy1; cy = (oy1 - oy0) / 2; rr = lambda w, h, r, s=a.q(5, 2, 0): rrect(w, h, r, s, (0, cy))
    if a.L == 2:
        a.slab(rr(W, H, 0), [(0, -.011), (0, 0)], "plastic_black", caps=(True, True), bottom=back); screen(a, AW, AH, kind, .0007)
        a.skin([np.c_[rrect(w, h, 0, 0, (0, cy)), np.full(4, z)] for w, h, z in ((.47, .25, -.011), (.40, .19, -.045))], back, caps=(False, True), angle=20); return
    # front: 1.2 mm rim around a sheet of matt glass; black border of 6 mm, chin below
    pw, ph, py = AW + .0108, AH + .0110, 0.0
    a.slab(rr(W, H, .0055), [(.0008, -.0092), (0, -.0082), (0, -.0010), (.0010, 0)] if a.L == 0 else [(0, -.0092), (0, -.0008), (.0008, 0)], "plastic_black", holes=[(rrect(pw, ph, .0030, a.q(3, 1), (0, py)), .0011, a.q(.0003, 0))], hm="screen_off", caps=(True, True), angle=50)
    screen(a, AW, AH, kind, -.0008)
    a.box((.262, -AH / 2 - .0135, -.0002), (.0046, .0012, .0006), "screen_ui_white", r=0) if a.L == 0 else None
    # rear shell: thin edge, gentle slope, raised electronics housing
    S = [(W - .0030, H - .0030, .0055, -.0090), (W - .0060, H - .0060, .0070, -.0112), (.500, .282, .050, -.0142), (.462, .244, .042, -.0170), (.448, .230, .038, -.0260), (.442, .224, .036, -.0385), (.434, .216, .033, -.0432), (.418, .200, .028, -.0455)] if a.L == 0 else [(W, H, .006, -.0092), (.480, .262, .046, -.0150), (.446, .228, .037, -.0380), (.422, .204, .028, -.0455)]
    a.skin([np.c_[rr(w, h, r, a.q(6, 2)), np.full(4 * (a.q(6, 2) + 1), z)] for w, h, r, z in S], back, caps=(False, True), angle=28)
    if a.L == 0:
        a.lathe([(.0480, -.0470), (.0480, -.0455), (.0520, -.0440)], "plastic_grey", 28, c=(0, cy + .012, 0), angle=30)           # shadow ring around the mount
        for s in (-1, 1):                                                                                                       # ventilation slots
            for i in range(9): a.flat(rrect(.0032, .036, c=(s * (.098 + i * .0092), cy + .066)), "plastic_black", -.0457, up=False)
        a.box((-.070, cy - .1080, -.0360), (.150, .0036, .0200), "plastic_black", r=0); [a.box((x, cy - .1100, -.0320), (w, .0030, .0110), "steel_brushed", r=0) for x, w in ((-.125, .018), (-.066, .010), (-.018, .013))]; [a.box((x, cy - .1100 - .0235 - .0015, -.0312), (w, .0250, .0092), "plastic_black", r=.0012) for x, w in ((-.096, .0165), (-.041, .0125))]
        a.lathe([(.0058, -.0465), (.0052, -.0482), (0, -.0484)][::-1], "plastic_black", 14, c=(-.186, cy - .070, 0))                    # joystick


def stand(a, y, zc, m="alu_satin"):
    """column with cable opening on a flat foot; y = front face of the column, zc = height of the tilt joint"""
    n = a.q(4, 2, 0); h = zc + .020; a.slab(rrect(.236, .188, .014, a.q(6, 2, 0), (0, .118)), [(.0012, .0008), (0, .0018), (0, .0052), (.0010, .0062)] if a.L == 0 else [(0, .001), (0, .0062)], m, angle=50)
    P = [(-.0400, 0), (.0400, 0), (.0310, h * .55), (.0290, h - .012), (.0200, h), (-.0200, h), (-.0290, h - .012), (-.0310, h * .55)] if a.L < 2 else [(-.040, 0), (.040, 0), (.029, h), (-.029, h)]
    with a.face((0, y, .0058), "-y"): a.slab(P, [(.0014, -.0115), (0, -.0100), (0, -.0015), (.0014, 0)] if a.L == 0 else [(0, -.0115), (0, 0)], m, holes=[(circle(.0165, a.q(20, 8), (0, .098), .0215), .02, a.q(.0010, 0))] if a.L < 2 else (), grain="y", angle=32)
    if a.L == 0: a.slab(rrect(.098, .026, .008, 4, (0, y + .0058)), [(0, .0060), (0, .0076), (.0008, .0084)], m, caps=(False, True), angle=50)       # foot socket


def port(a, c):
    """cable port that lies on the desk top: ring and lid with a slot. It belongs to the screen, so the screen may stand anywhere along any desk"""
    a.lathe([(.0320, 0), (.0320, .0011), (.0309, .0022), (.0256, .0022), (.0246, .0012), (.0246, .0006)] if a.L == 0 else [(.0320, 0), (.0312, .0022), (.0246, .0022), (.0240, .0006), (0, .0006)], "plastic_black", a.q(40, 12), c=(*c, 0), angle=40)
    if a.L == 0: a.flat(circle(.0246, 24, c), "plastic_black", .0006, tint=(.3, .3, .3)); a.slab(circle(.0244, 40, c), [(0, .0010), (0, .0017)], "plastic_black", caps=(False, True), holes=[(rrect(.0310, .0140, .0069, 5, c), .0007, 0)])


def monitor(a, kind):
    y, t, zt = .080, 4.0, .520; zc = zt - (AH / 2 + .0080) * cos(rad(t)); stand(a, .1405, zc + .008)
    with a.at((0, y, zc), rx=-t), a.face((0, 0, 0), "-y"):
        panel(a, kind)
        with a.at((0, .0046, 0)):
            if a.L < 2: a.lathe([(0, -.0600), (.0350, -.0600), (.0385, -.0570), (.0400, -.0455)] if a.L == 0 else [(0, -.0600), (.0400, -.0590), (.0400, -.0455)], "alu_satin", a.q(28, 12), angle=35)
    if a.L < 2: a.box((0, .1360, zc - .012), (.046, .016, .034), "plastic_black", r=.002)
    if a.L < 2:         # two leads: out of the port bay, through the opening in the column and down into the cable port behind the foot
        port(a, (-.0158, .2525))
        for x0, dx, r, q in ((-.096, -.026, .0031, .0), (-.041, -.009, .0024, .005)): cable(a, [(x0, .0985, zc - .128), (x0 * .92, .1010, zc - .150), (dx * .75, .124, .130 + q), (dx * .15, .147, .101 + q), (dx * .3, .176, .062), (dx * .95, .204, .015), (dx * .90, .233, .0078), (dx * .90, .2475, .0052), (dx * .90, .2530, -.0030)], r, n=20)


def workplace(a, kind):
    monitor(a, kind); keyboard(a, (-.052, -.185, 0)); mouse(a, (.232, -.180, 0), rz=-6)


NOTE = "z = 0 is the desk top; user at -y, screen faces -y. The leads end in a cable port that is part of the model: any position along any desk is fine, 0.29 m of desk are needed behind the origin"
PLACE = {k: [0, .045] for k in ("desk_bench", "desk_sitstand", "desk_exec")}
@asset("pc_monitor", note=NOTE + "; content: report, light", ao=dict(dist=.12, rays=64), place=PLACE)
def pc_monitor(a): workplace(a, "doc")


@asset("pc_monitor_b", note=NOTE + "; content: dashboard, dark. Alternate it with pc_monitor", ao=dict(dist=.12, rays=64), group="work", name_en="Monitor + keyboard (B)", name_he="עמדת מחשב ב", glb="assets/furniture/pc_monitor_b.glb", place=PLACE)
def pc_monitor_b(a): workplace(a, "dash")


@asset("pc_dual", note="two 27 inch screens on a dual arm, foot plate at the rear edge: origin 0.245 m in front of it (y = desk depth / 2 - 0.245); z = 0 is the desk top; user at -y, screens face -y", ao=dict(dist=.12, rays=64), place={k: [0, .155] for k in PLACE})
def pc_dual(a):
    yaw, t, zc = 9.0, 3.0, .345; hw = (AW / 2 + .0078); cx = hw * cos(rad(yaw)) + .0035; yc = .075; py = .214; m = "alu_satin"
    # clamp foot and column
    a.slab(rrect(.105, .060, .008, a.q(4, 1, 0), (0, py)), [(0, 0), (0, .0065), (.0012, .0080)] if a.L == 0 else [(0, 0), (0, .008)], m); a.cyl((0, py, .007), .0175, .360, m, a.q(24, 10, 6), ch=a.q(.0015, 0), caps=(False, True))
    if a.L == 0: a.lathe([(.0175, .0080), (.0245, .0085), (.0245, .0230), (.0225, .0250), (.0175, .0250)], "plastic_black", 24, c=(0, py, 0)); [a.cyl((s * .040, py + q * .019, .0075), .0045, .0020, "steel_brushed", 10) for s in (-1, 1) for q in (-1, 1)]
    for s in (-1, 1):
        zz = zc - .012 + s * .020; b = np.array([0, py, zz]); e = np.array([s * .175, .2300, zz]); v = np.array([s * (cx + .092 * sin(rad(yaw))), yc + .092 * cos(rad(yaw)), zc])       # v = knuckle on the axis of the head joint
        def link(p, q, w0, w1, h0, h1, dz0=0, dz1=0):
            k = a.q(5, 2, 0); d = unit((q - p) * [1, 1, 0]); nrm = np.array([-d[1], d[0], 0]); R = [(p + (q - p) * f, lerp(w0, w1, f), lerp(h0, h1, f)) for f in a.q((0, .5, 1), (0, 1), (0, 1))]
            a.skin([[c + nrm * x + np.array([0, 0, z]) for x, z in rrect(w, h, min(w, h) * .36, k)] for c, w, h in R], m, angle=45)
        link(b, e, .036, .032, .030, .026); up = np.array([0, 0, .034]); link(e + up * .95, v, .030, .025, .028, .023)
        if a.L < 2:
            for c, r, z0, h in ((b, .0245, -.019, .038), (e, .0200, -.016, .064), (v, .0165, -.017, .034)): a.cyl((c[0], c[1], c[2] + z0), r, h, m, a.q(20, 8), ch=a.q(.0015, 0)); a.cyl((c[0], c[1], c[2] + z0 + h - .001), r * .62, .0022, "plastic_black", a.q(16, 6), ch=0) if a.L == 0 else None
        with a.at((s * cx, yc, zc), rx=0, rz=-s * yaw), a.at(rx=-t), a.face((0, 0, 0), "-y"):
            panel(a, "cad" if s < 0 else "mail")
            pl = [(a.T[-1] @ (x0, .0069 - .1100 - q, -.0266, 1))[:3] for x0 in (-.096, -.041) for q in (.024, .046)]
            if a.L < 2: a.slab(rrect(.100, .100, .008, a.q(3, 1), (0, .0046)), [(.002, -.0520), (0, -.0505), (0, -.0455)], "plastic_black", caps=(True, False)); a.lathe([(.0120, -.0850), (.0120, -.0640), (.0190, -.0620), (.0190, -.0520)], m, a.q(18, 8), c=(0, .0046, 0), angle=35)
        if a.L < 2:           # leads hang from the plugs to the elbow, follow the lower link and run down the column
            for i, r in ((0, .0030), (1, .0024)): p, q = pl[2 * i], pl[2 * i + 1]; g = i * .0065; cable(a, [p, q, (lerp(q[0], s * .185, .55), lerp(q[1], .232, .55), q[2] - .012 - g), (s * .180, .2340 + g * .3, zz - .034 - g), (s * .095, .2300, zz - .026 - g), (s * .030, .2320, zz - .046 - g), (s * (.0075 + g), .2345, zz - .120), (s * (.0065 + g), .2350, .120), (s * (.0065 + g), .2350, .026)], r, n=30)
    keyboard(a, (-.052, -.185, 0)); mouse(a, (.232, -.180, 0), rz=-6)


@asset("laptop", note="z = 0 is the desk top; user at -y, screen faces -y, opened 106 degrees; STATUS wallpaper", ao=dict(dist=.10, rays=64))
def laptop(a):
    W, D, y0 = .340, .230, -.143; y1 = y0 + D; t, op = .0118, 106; m = "alu_satin"; yc = (y0 + y1) / 2; ky, kh = y0 + .154, .1010
    tp = ([(rrect(.126, .076, .004, 3, (0, y0 + .0480)), .0004, 0)] if a.L == 0 else []) + [(rrect(.2860, kh + .003, .003, a.q(2, 1), (0, ky)), .0011, 0)] if a.L < 2 else ()
    a.slab(rrect(W, D, .012, a.q(6, 2, 0), (0, yc)), [(.0120, .0015), (.0035, .0022), (.0004, .0055), (0, .0090), (.0004, .0028 + t - .0010), (.0014, .0018 + t)] if a.L == 0 else [(.006, .0015), (0, .0070), (0, .0018 + t)], m, holes=tp, hm="alu_dark", angle=42); zt = .0018 + t
    if a.L == 0:
        a.slab(rrect(.1245, .0745, .0034, 3, (0, y0 + .0480)), [(0, zt - .0004), (0, zt - .00012), (.0003, zt)], m, caps=(False, True))
        for s in (-1, 1): [a.flat(rrect(.0014, .0042, c=(s * (.150 + (i % 2) * .0040), ky - .045 + i * .0075)), "plastic_black", zt + .0001) for i in range(13)]      # speaker holes
        for sx in (-1, 1): [a.cyl((sx * .140, y, 0), .0075, .0024, "rubber_black", 12, ch=.0008) for y in (y0 + .022, y1 - .022)]; [a.box((sx * W / 2 - sx * .0004, y0 + yy, .0062), (.0012, w, .0034), "plastic_black", r=0) for yy, w in ((.198, .0095), (.180, .0095), (.160, .0062))]
        u = .28 / 15; rows = [[1] * 14 + [1]] + ROWS[1:5] + [[1, 1, 1, 1.25, 5.5, 1.25, 1, 1, 1, 1]]; h = kh / 6
        for i, row in enumerate(rows):
            x = -.140
            for k, name in zip(row, keys.LAPTOP[i], strict=True): keycap(a, x + k * u / 2, ky + kh / 2 - (i + .5) * h, k * u, h, "plastic_black", name, .0022, zt - .0011, .0013); x += k * u
    elif a.L == 1: [a.slab(rrect(.278, kh / 6 - .0022, c=(0, ky + kh / 2 - (i + .5) * kh / 6)), [(0, zt - .0011), (0, zt + .0002)], "plastic_black", caps=(False, True)) for i in range(6)]
    else: a.box((0, ky, zt - .001), (.286, kh, .0012), "plastic_black", r=0)
    # lid: local frame at the hinge, x right, y up the lid, z to the viewer
    H, lt = .2230, .0052; ah = .2040; aw = ah * 1.6; aw = min(aw, .3264); ah = aw / 1.6
    with a.at((0, y1 - .0045, zt - .0005)), a.at(rx=-(op - 90)), a.face((0, 0, 0), "-y"):
        a.slab(rrect(W, H, (.012, .012, .004, .004), a.q(6, 2, 0), (0, H / 2 + .0035)), [(.0014, -lt), (0, -lt + .0014), (0, -.0008), (.0008, 0)] if a.L == 0 else [(0, -lt), (0, 0)], m, top="plastic_black", angle=45)
        with a.at((0, H / 2 + .0070, 0)): screen(a, aw, ah, "wall", .0004)
        if a.L < 2: a.cyl((-.110, .0004, -.0030), .0042, .220, "alu_dark", a.q(12, 6), axis="x")
        if a.L == 0: a.cyl((0, H - .0010, .0), .0016, .0003, "screen_off", 10)
    if a.L < 2:
        with a.at((0, y1 - .0045, zt - .0005)), a.at(rx=-(op - 90)), a.face((0, 0, 0), "+y"): logo(a, .030, "chrome", lt + .00015, (0, H / 2 + .006), a.q(.004, .012))


@asset("desk_lamp", note="z = 0 is the desk top; base at the rear (+y), shade reaches towards the user (-y); warm LED disc under the shade", ao=dict(dist=.12, rays=64))
def desk_lamp(a):
    b, e, h = A3(0, .138, .020), A3(0, .204, .318), A3(0, -.098, .476); m, j = "metal_black", "gold_brushed"
    a.lathe([(0, 0), (.0770, 0), (.0785, .0020), (.0790, .0130), (.0775, .0155), (.0745, .0166), (.0190, .0172), (.0175, .0230), (.0120, .0250), (0, .0250)] if a.L == 0 else [(0, 0), (.079, 0), (.079, .0150), (.018, .0172), (0, .0250)], m, a.q(40, 16, 8), c=(0, b[1], 0), angle=35)
    if a.L == 0: a.lathe([(.0075, .0165), (.0075, .0182), (.0065, .0190), (0, .0190)], j, 16, c=(0, .092, 0))          # touch dimmer
    for p, q in ((b, e), (e, h)): a.tube([p, q], a.q(.0056, .0060, .0080), m, a.q(12, 6, 3), caps=(False, False))
    for p, r, w in ((A3(0, b[1], .030), .0105, .026), (e, .0125, .030), (h, .0110, .028)):
        if a.L == 2: a.brick(p - (.012, .010, .010), p + (.012, .010, .010), all=j); continue
        a.lathe([(0, -w / 2), (r - .0012, -w / 2), (r, -w / 2 + .0012), (r, w / 2 - .0012), (r - .0012, w / 2), (0, w / 2)] if a.L == 0 else [(0, -w / 2), (r, -w / 2), (r, w / 2), (0, w / 2)], j, a.q(20, 8), c=p, axis="x", angle=40)
        if a.L == 0: [a.lathe([(.0045, 0), (.0040, .0014), (0, .0014)], m, 12, c=(p[0] + s * (w / 2 - .0002) if s > 0 else p[0] - w / 2 - .0012, p[1], p[2]), axis="x") for s in (1, -1)]
    if a.L == 0:               # short bridle: counterweight end of the upper arm
        d = unit(e - h); a.tube([e, e + d * .030], .0056, m, 12, caps=(False, True)); cable(a, [b + (0, .004, .012), b * .7 + e * .3 + (0, .0085, 0), b * .3 + e * .7 + (0, .0085, 0), e + (0, .019, 0), e * .75 + h * .25 + (0, 0, .0105), e * .3 + h * .7 + (0, 0, .0095), h + (0, .014, .006)], .0019, n=26, seg=5)
    with a.at(h, rx=-12, s=1.12):       # spun shade, 1.5 mm wall, white inside, LED disc
        R, H = .0820, .0720; o = [(.0110, .008), (.0150, .004), (.0190, .0002)] + [(.0190 + (R - .0190) * sin(t), -.0720 + .0708 * cos(t) ** .92) for t in np.linspace(.12, pi / 2 - 1e-6, 12)] if a.L == 0 else [(.012, .006), (.030, -.002), (.0492, -.0092), (.0683, -.0263), (.0777, -.0442), (R, -.0720)] if a.L == 1 else [(.012, .006), (.0600, -.0170), (.0777, -.0442), (R, -.0720)]
        n = a.q(40, 18, 8); a.lathe([(0, .008)] * (a.L < 2) + o, m, n, angle=50, flip=True)
        i = [(R, -.0720), (R - .0016, -.0720), (.0784, -.0540), (.0735, -.0420)] if a.L == 0 else [(R, -.0720), (.0710, -.0420)]
        a.lathe(i, "plastic_white", n, angle=30, flip=True); a.lathe([(a.q(.0735, .0710), -.0420), (0, -.0425)], "lamp_office", n, flip=True)


@asset("printer_mfp", note="A3 multifunction printer; operating side with drawers and touch panel = front (+y)", ao=dict(dist=.20, rays=72))
def printer_mfp(a):
    W, yb, yf, t = .585, -.322, .262, .020; w, d, k = "plastic_white", "alu_dark", "plastic_black"; ys = yf - t; D, yc = ys - yb, (ys + yb) / 2; zs, zc, zt = .757, .905, .986; ring = lambda i=0, r=.020: rrect(W - 2 * i, D - 2 * i, (.003, .003, r, r), a.q(4, 1, 0), (0, yc))
    if a.L == 2:            # same layout, one brick or quad per visible surface
        x0, x1 = -W / 2, W / 2; xi, yi = x0 + .165, yb + .155; a.brick((x0, yb, .03), (x1, yf, zs), all=w); a.brick((x0 + .04, yb + .04, 0), (x1 - .04, yf - .06, .03), front=k, back=k, left=k, right=k)
        a.brick((x0, yb, zs), (x1, yi, zc), back=w, left=w, right=w, front=d); a.brick((x0, yi, zs), (xi, ys - .045, zc), left=w, front=w, right=d); a.brick((xi, yi, zs), (x1, ys + .004, zs + .020), top=d, front=d, right=d)
        a.brick((x0, yb, zc), (x1, yf - .012, zc + .030), front=d, back=d, left=d, right=d, bottom=d); a.brick((x0, yb, zc + .030), (x1, yf - .012, zt), all=w); a.brick((-.28, -.2845, zt), (.28, .1805, zt + .030), all=w)
        with a.face((0, .164, 0), "+y"): a.slab(np.array([(-.050, zt + .028), (-.050, zt + .110), (-.085, zt + .155), (-.195, zt + .160), (-.278, zt + .122), (-.278, zt + .028)])[::-1], [(0, -.432), (0, 0)], w, angle=40)
        with a.at((-.050, -.052, zt + .075), ry=10.5): a.brick((-.230, -.172, 0), (.006, .172, .010), all=d, bottom=d); a.brick((-.212, -.105, .010), (.002, .105, .013), top="paper")
        a.brick((-.140, -.152, zt + .028), (-.080, .048, zt + .090), all=d)
        with a.at((-.100, .297, .992), rx=42), a.face((0, 0, 0), "+y"): a.brick((-.138, -.092, -.016), (.138, .092, 0), all=k, bottom=k)
        with a.at((-.100, .297, .992), rx=42), a.face((0, 0, 0), "+y"), a.at((0, .002, 0)): screen(a, .2370, .1490, "mfp", .0008)
        for z0, z1 in ((.060, .1940), (.1970, .3290), (.3320, .4340), (.4370, .5430)): a.brick((-.095, yf, z1 - .046), (.095, yf + .0006, z1 - .014), front=d)
        for y, z, n, h in ((-.100, .640, 18, .110), (.020, .300, 10, .080)): a.brick((x1, y - .00625 * n, z - h / 2), (x1 + .0006, y + .00625 * n, z + h / 2), right=(w, (.36, .36, .36)))
        return
    a.slab(rrect(W - .012, yf - yb - .02, .012, a.q(2, 1), (0, (yf + yb) / 2 - .004)), [(0, .062), (0, zs + .002)], k, caps=(False, False))              # dark core that shows in the shut lines
    lip = lambda z0, z1: [(.0040, z0), (.0010, z0 + .0010), (0, z0 + .0040), (0, z1 - .0040), (.0010, z1 - .0010), (.0040, z1)] if a.L == 0 else [(0, z0), (0, z1)]
    a.slab(ring(), lip(.055, .5435), w, angle=50); a.slab(ring(), lip(.5465, zs), w, angle=50)
    # castors
    for sx in (-1, 1):
        for y in (yb + .075, yf - .085):
            with a.at((sx * .225, y, 0), rz=20 * sx + 60 * y):
                [a.lathe([(0, -.009), (.0240, -.009), (.0280, -.006), (.0280, .006), (.0240, .009), (0, .009)] if a.L == 0 else [(0, -.009), (.028, -.009), (.028, .009), (0, .009)], "rubber_black", a.q(20, 8), c=(q * .0135, 0, .028), axis="x", angle=40) for q in (-1, 1)]; a.box((0, .004, .034), (.050, .040, .024), k, r=a.q(.004, 0))
    # drawer fronts: recessed grip, level mark, size label
    P = [(0, -t), (0, -.0042), (.0014, -.0012), (.0044, 0)] if a.L == 0 else [(0, -t), (0, -.003), (.003, 0)]
    for i, (z0, z1) in enumerate(((.060, .1940), (.1970, .3290), (.3320, .4340), (.4370, .5430))):
        with a.face((0, yf, (z0 + z1) / 2), "+y"):
            h = z1 - z0; g = (0, h / 2 - .030); a.slab(rrect(W - .002, h, .004, a.q(2, 0)), P, w, holes=[(rrect(.190, .032, .008, a.q(4, 1), g), .017, a.q(.0012, 0))], hm=d, angle=50)
            if a.L == 0: a.flat(rrect(.036, .026, c=(.235, h / 2 - .032)), "paper", .0003); a.flat(rrect(.022, .0045, c=(.235, h / 2 - .028)), "plastic_grey", .0005); a.flat(rrect(.014, .0045, c=(.235, h / 2 - .037)), "plastic_grey", .0005); a.flat(rrect(.008, .030, c=(-.248, h / 2 - .032)), d, .0003); a.flat(rrect(.0045, .020 - .008 * (i % 3), c=(-.248, h / 2 - .032 - .004 * (i % 3))), "screen_ui_blue", .0005)
    # engine cover
    with a.face((0, yf, (.5465 + zs) / 2), "+y"):
        h = zs - .5465 - .001; a.slab(rrect(W - .002, h, .004, a.q(2, 0)), P, w, holes=[(rrect(.110, .020, .006, a.q(3, 1), (0, h / 2 - .016)), .014, a.q(.0010, 0))], hm=d, angle=50)
        if a.L == 0: a.box((.225, h / 2 - .040, -.0003), (.080, .046, .0012), d, r=.0004); a.lathe([(.0085, .0008), (.0080, .0024), (0, .0024)], "plastic_grey", 18, c=(.244, h / 2 - .040, 0)); a.box((.212, h / 2 - .040, .0006), (.012, .0055, .0008), k, r=0); a.box((.193, h / 2 - .040, .0007), (.0035, .0035, .0006), "screen_ui_green", r=0)
    # output bay: rear wall + right-hand column, curved tray, printed pages
    x0, x1 = -W / 2, W / 2; xi = x0 + .165; yi = yb + .155; a.slab([(x0, yb), (x1, yb), (x1, yi), (xi, yi), (xi, ys - .045), (x0, ys - .045)], [(0, zs + .0012), (0, zc - .0015)], w, caps=(False, False)); a.box(((xi + x1) / 2 - .001, yi - .001, zs + .001), (x1 - xi - .004, .004, zc - zs - .003), d, r=0); a.box((xi - .001, (yi + ys - .05) / 2, zs + .001), (.004, ys - .050 - yi, zc - zs - .003), d, r=0)
    top = curve1([xi, xi + .05, xi + .20, x1], [zs + .0050, zs + .0080, zs + .0200, zs + .0330]); X = np.linspace(x1 - .003, xi, a.q(9, 3))
    with a.face((0, ys + .004, 0), "+y"): a.slab(np.array([(-x1 + .003, zs), (-xi, zs)] + [(-x, float(top(x))) for x in X[::-1]]), [(0, yi - ys - .004), (0, -.0012), (.0012, 0)] if a.L == 0 else [(0, yi - ys - .004), (0, 0)], d, angle=40)
    if a.L == 0:
        a.box((xi + .0008, (yi + ys) / 2 - .01, zs + .060), (.0030, .315, .016), k, r=0)
        for i, (dx, dy, r) in enumerate(((0, 0, 1), (.007, -.004, -1.5), (.003, .005, .4))):
            X = np.linspace(xi + .030, xi + .327, 7)
            with a.at((0, .010, 0)): a.grid([[(x + dx - y * sin(rad(r)), y + dy, float(top(min(x + dx, x1 - .004))) + .0012 + i * .0009) for y in (-.105, .105)] for x in X], "paper", thick=.0004)
        with a.at((0, .010, 0)): [a.grid([[(x, y, float(top(x)) + .0036) for y in (q, q + .0035)] for x in np.linspace(xi + .055, xi + .055 + L_, 4)], "book_cover", tint="#6a7178") for q, L_ in ((.080, .10), (.062, .22), (.052, .225), (.042, .21), (.032, .222), (.010, .23), (0, .20), (-.010, .22), (-.020, .12))]
    # scanner, platen lid, document feeder
    a.slab(rrect(W, yf - yb - .012, .020, a.q(5, 1), (0, (yf + yb) / 2 - .006)), [(.0040, zc), (0, zc + .0030), (0, zc + .0260), (.0020, zc + .0275), (.0020, zc + .0290), (0, zc + .0305), (0, zt - .0050), (.0050, zt)] if a.L == 0 else [(0, zc), (0, zc + .028), (0, zt - .004), (.004, zt)], w, mats=[d, d, d, k, w, w, w] if a.L == 0 else [d, w, w], bottom=d, angle=45)
    a.slab(rrect(.560, .465, .014, a.q(4, 1), (0, -.052)), [(.0030, zt + .0020), (0, zt + .0040), (0, zt + .0260), (.0060, zt + .0310)] if a.L == 0 else [(0, zt), (0, zt + .030)], w, caps=(False, True), angle=45)
    with a.face((0, .164, 0), "+y"):          # feeder housing: section extruded along the depth; viewer's left = -x here
        S = np.array(fillet([(-.050, zt + .028), (-.050, zt + .092), (-.075, zt + .150), (-.180, zt + .164), (-.278, zt + .128), (-.278, zt + .028)], .030, a.q(5, 1))); a.slab(S[::-1], [(.0050, -.432), (0, -.427), (0, -.005), (.0015, -.0015), (.0050, 0)] if a.L == 0 else [(0, -.432), (0, 0)], w, angle=40)
        if a.L == 0: a.box((-.165, zt + .066, -.0008), (.150, .0022, .0014), k, r=0); a.box((-.262, zt + .112, .0), (.012, .003, .0008), "screen_ui_green", r=0)
    s = 10.5
    with a.at((-.050, -.052, zt + .075), ry=s):         # inclined original tray
        a.box((-.112, 0, 0), (.236, .345, .006), d, r=a.q(.0025, 0)); a.box((-.105, 0, .0060), (.215, .211, a.q(.007, .007)), "paper", r=0, tint="#f4f2ea")
        for q in (-1, 1): a.box((-.070, q * .1085, .0055), (.120, .0045, .022), d, r=a.q(.0015, 0))
    a.box((-.110, -.052, zt + .028), (.060, .200, .066), d, r=a.q(.003, 0))
    # touch panel on its arm
    a.box((-.100, .245, zt - .052), (.110, .062, .034), d, r=a.q(.006, .004), k=a.q(1, 0))
    with a.at((-.100, .297, .992), rx=42), a.face((0, 0, 0), "+y"):
        a.slab(rrect(.276, .184, .012, a.q(5, 1)), [(.0080, -.0200), (.0015, -.0165), (0, -.0120), (0, -.0015), (.0015, 0)] if a.L == 0 else [(.004, -.020), (0, -.012), (0, 0)], k, holes=[(rrect(.2400, .1520, .002, a.q(2, 0), (0, .002)), .0010, a.q(.0003, 0))], hm="screen_off", angle=45)
        with a.at((0, .002, 0)): screen(a, .2370, .1490, "mfp", -.0007)
        if a.L == 0: a.box((.110, -.0845, 0), (.018, .0030, .0005), "screen_ui_green", r=0)
    # right-hand side: bypass flap, grip; left-hand side: louvres; rear: panel seam and lead
    with a.face((-W / 2, -.040, .655), "-x"):
        a.slab(rrect(.345, .172, .006, a.q(3, 0)), [(0, -.001), (0, .0025), (.0030, .0055)], w, caps=(False, True), holes=[(rrect(.120, .022, .007, a.q(3, 1), (0, .058)), .0045, 0)], hm=d, angle=45)
    for y, z, n, h in ((-.100, .640, 18, .110), (.020, .300, 10, .080)):          # louvres; one half-tone field far away
        with a.face((W / 2, y, z), "+x"): [a.flat(rrect(.0050, h, .0022, 2, (x * .0125 - .0125 * (n - 1) / 2, 0)), k, .0003) for x in range(n)] if a.L == 0 else a.flat(rrect(.0125 * n, h), w, .0003, (.36, .36, .36))
    if a.L == 0:
        with a.face((0, yb, .400), "-y"): a.slab(rrect(.500, .560, .010, 3), [(0, -.001), (0, .0012), (.0012, .0024)], w, caps=(False, True)); [a.lathe([(.0045, .0020), (.0040, .0034), (0, .0034)], "steel_brushed", 10, c=(x, y, 0)) for x in (-.235, .235) for y in (-.265, 0, .265)]
        cable(a, [(.230, yb - .002, .110), (.232, yb - .015, .085), (.236, yb - .012, .010), (.215, yb - .006, .0045), (.12, yb - .002, .0045)], .0042)


if __name__ == "__main__": run()
