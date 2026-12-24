"""Cabinets, hydrants, valves, poles and masts, skips, forklift, barrier, slabs, rubble, railway and stadium masts, old graves. Run: python3 street_utility.py [name ...]"""
from street_parts import *
from street_signs import lattice
from street_shelters import bar
from functools import lru_cache

GV, DK, BK, PT, GR, OLD, WD, ST = "street_galv", "street_dark", "street_black", "street_paint", "street_grey", "street_paint_old", "street_wood", "street_stone"
KRED, KGREEN, KBLUE = "#a81c19", "#1f6b3d", "#1f5fa6"


def hx(a, c, s, tint=None, m=PT, r=.004, **k): return a.box(c, s, m, r=r if a.L == 0 else 0, tint=tint, **k)


# ------------------------------------------------------------------ cabinets
def cabinet(a, W, D, H, tint, doors=2, windows=0, label=True, m="street_plastic", b=.20):
    a.slab(rrect(W + .06, D + .06, .02 if a.L == 0 else 0, 2), [(0, -.05 if a.L < 2 else 0), (0, b - .012), (.012, b)] if a.L == 0 else [(0, 0), (0, b)], CONC, caps=(a.L == 2, True)); z1 = H - .07
    a.slab(rrect(W, D, .02 if a.L < 2 else 0, a.q(3, 1)), [(.012, b), (.012, b + .02), (0, b + .024), (0, z1)] if a.L == 0 else [(0, b), (0, z1)], m, tint=tint, caps=(False, a.L == 2))
    a.slab(rrect(W + .06, D + .07, .03 if a.L < 2 else 0, a.q(3, 1)), [(.02, z1 - .012), (0, z1 - .006), (0, z1 + .022), (.03, z1 + .045), (.14, H)] if a.L == 0 else [(0, z1 - .01), (0, z1 + .025), (.14, H)], m, tint=tint, angle=30)
    if a.L == 2: return
    w = (W - .05) / doors; h = z1 - b - .09; zc = b + .045 + h / 2
    with a.face((0, D / 2, 0), "+y"):
        for i in range(doors):
            x = (i - (doors - 1) / 2) * w; a.slab(rrect(w - .008, h, .012, a.q(2, 1), (x, zc)), [(0, -.002), (0, .010), (.004, .014)] if a.L == 0 else [(0, 0), (0, .014)], m, tint=tint, caps=(False, True))
            if a.L == 0:
                n = max(2, round(w / .10)); [a.slab(rrect(.034, h - .26, .012, 2, (x + (k - (n - 1) / 2) * (w - .06) / n, zc - .03)), [(0, .0135), (.006, .0195)], m, tint=tint, caps=(False, True)) for k in range(n) if not windows]
                s = 1 if i == 0 else -1; xh = x + (w / 2 - .045) * (s if doors > 1 else 1)
                for q in (-1, 1): a.cyl((x - (s if doors > 1 else 1) * (w / 2 - .006), zc + q * h * .36 - .035, .012), .008, .001, GV, seg=6) if False else a.box((x - (s if doors > 1 else 1) * (w / 2 - .010), zc + q * h * .36, .012), (.016, .070, .012), GV, r=.003)
                if i == 0: a.slab(rrect(.035, .17, .016, 3, (xh, zc)), [(0, .014), (0, .030), (.004, .036)], BK); a.lathe([(.012, .036), (.012, .040), (0, .041)], GV, seg=12, c=(xh, zc - .055, 0))
                [a.flat(rrect(.10, .007, .003, 1, (x, zc + h / 2 - .045 - k * .020)), "street_cable", .0146) for k in range(4)]; [a.flat(rrect(.10, .007, .003, 1, (x, zc - h / 2 + .035 + k * .020)), "street_cable", .0146) for k in range(4)]
        if a.L == 1:                                                             # what still shows at 20 to 80 m: vents, lock, warning label
            x0 = -(doors - 1) / 2 * w; [a.flat(rrect(.10, .065, 0, 0, (x0 + i * w, zc + q * (h / 2 - .075))), "street_grey", .0146) for i in range(doors) for q in (-1, 1)]; a.box((x0 + (w / 2 - .045), zc, .014), (.035, .17, .02), BK, r=0); a.flat([(x0 - .05, zc + h * .27 - .042), (x0 + .05, zc + h * .27 - .042), (x0, zc + h * .27 + .05)], "street_sign_yellow", .0150) if label else None
        for k in range(windows):
            x = (k - (windows - 1) / 2) * .24; y = zc + h * .22; a.slab(rrect(.17, .22, .012, a.q(3, 1), (x, y)), [(0, .013), (0, .022), (.006, .026)] if a.L == 0 else [(0, .013), (0, .024)], BK); a.flat(rrect(.13, .17, .006, 1, (x, y)), "glass_partition" if False else "yard_plastic" if False else "street_sign_black", .0268 if a.L == 0 else .0248)
        if label and a.L == 0:
            x = (0 - (doors - 1) / 2) * w; y = zc + h * .27; a.flat([(x - .055, y - .045), (x + .055, y - .045), (x, y + .055)], "street_sign_black", .0205); a.flat([(x - .043, y - .038), (x + .043, y - .038), (x, y + .041)], "street_sign_yellow", .0210); a.flat(np.array([(.004, .028), (-.013, -.004), (-.002, -.003), (-.006, -.028), (.012, .004), (.001, .003)]) + (x, y - .006), "street_sign_black", .0215)


WHT, GRY = "#e8e8e3", "#a7aaa8"
asset("utility_cabinet", "Signal controller cabinet, white, 1.8 m", "ארון בקרת רמזורים לבן, 1.8 מ'", size_nominal=[.9, .5, 1.8])(lambda a: cabinet(a, .9, .5, 1.8, WHT))
asset("utility_cabinet_grey", "Meter cabinet, grey, 2.2 m", "ארון מונים אפור, 2.2 מ'", of="utility_cabinet", size_nominal=[.9, .5, 2.2])(lambda a: cabinet(a, .9, .5, 2.2, GRY, 2, 3))
asset("utility_cabinet_70", "Utility cabinet, white, 0.7 m wide", "ארון שירות לבן, 0.7 מ'", of="utility_cabinet", size_nominal=[.7, .5, 2.1])(lambda a: cabinet(a, .7, .5, 2.1, WHT, 1))
asset("utility_cabinet_110", "Utility cabinet, white, 1.1 m wide", "ארון שירות לבן, 1.1 מ'", of="utility_cabinet", size_nominal=[1.1, .5, 2.2])(lambda a: cabinet(a, 1.1, .5, 2.2, WHT, 2))


# ------------------------------------------------------------------ water
def fl(a, p, r, m=PT, tint=None, axis="z", t=.022, bolts=6):
    """pipe flange, one disc with bolt heads"""
    a.cyl(p, r, t, m, seg=a.q(24, 10, 6), ch=.003 if a.L == 0 else 0, axis=axis, tint=tint)
    if a.L == 0:
        for k in range(bolts):
            w = tau * (k + .5) / bolts; u, v = (r - .020) * cos(w), (r - .020) * sin(w); q = dict(z=(p[0] + u, p[1] + v, p[2] - .010), x=(p[0] - .010, p[1] + u, p[2] + v), y=(p[0] + u, p[1] - .010, p[2] + v))[axis]; a.cyl(q, .0095, t + .020, GV, seg=6, axis=axis)


def handwheel(a, p, r, tint, m=PT):
    """wheel around the z axis"""
    if a.L == 2: a.cyl(p, r, .03, m, seg=6, tint=tint); return
    n = a.q(20, 10); a.tube([(p[0] + r * cos(t), p[1] + r * sin(t), p[2] + .012) for t in np.arange(n) * tau / n], .010, m, a.q(6, 4), closed=True, up=(0, 0, 1), tint=tint); a.cyl((p[0], p[1], p[2] - .005), .022, .036, m, seg=a.q(12, 6), tint=tint)
    for k in range(4 if a.L == 0 else 2): w = pi / 2 * k + .4; a.tube([(p[0], p[1], p[2] + .010), (p[0] + r * cos(w), p[1] + r * sin(w), p[2] + .012)], .007, m, 5, tint=tint)


def hydrant(a, h, column, head=KRED, R=.075):
    zt = h - .10; s = a.q(24, 10, 6); zh = h - .42
    if a.L == 0: a.slab(rrect(.5, .5, .03, 2), [(0, -.1), (0, .03), (.012, .042)], CONC, caps=(False, True))
    a.cyl((0, 0, 0), R, zh, PT, seg=s, tint=column); [fl(a, (0, 0, z), .125, PT, column) for z in ((.055, .077, zh - .20, zh - .178) if a.L == 0 else (.06, zh - .19) if a.L == 1 else ())]
    a.lathe([(R + .004, zh - .16), (.095, zh - .12), (.118, zh - .05), (.125, zh + .03), (.118, zh + .12), (.095, zh + .18), (.06, zh + .21), (.055, zh + .235), (.075, zh + .24), (.075, zh + .262), (.03, zh + .27), (0, zh + .27)] if a.L < 2 else [(.075, zh - .16), (.125, zh), (.06, zh + .24), (0, zh + .27)], PT, seg=s, tint=head, angle=35)
    if a.L < 2: a.cyl((0, 0, zh + .26), .016, .135, GV, seg=a.q(8, 4)); handwheel(a, (0, 0, h - .055), .085, head)
    for k in (-1, 1):
        with a.at((0, 0, zh + .02), rz=90 * k, rx=-20):                                  # outlet with hose coupling and cap
            a.cyl((0, .09, 0), .042, .10, PT, seg=a.q(16, 8, 4), axis="y", tint=head)
            if a.L < 2: a.cyl((0, .175, 0), .056, .040, "alu_satin", seg=a.q(20, 8), axis="y", ch=.004 if a.L == 0 else 0); a.cyl((0, .215, 0), .050, .030, "alu_satin", seg=a.q(12, 6), axis="y", ch=.006 if a.L == 0 else 0)
            if a.L == 0:
                for q in (-1, 1): a.box((q * .058, .195, -.012), (.022, .028, .024), "alu_satin", r=.004)
                a.tube([(0, .14, -.045), (.01, .165, -.10), (0, .20, -.12), (-.005, .228, -.075), (0, .23, -.045)], .003, GV, 5)


asset("hydrant", "Hydrant, red, 1.8 m", "ברז כיבוי אש אדום, 1.8 מ'", h=1.8)(lambda a: hydrant(a, 1.8, KRED))
asset("hydrant_green", "Hydrant, green column, red head, 1.8 m", "ברז כיבוי אש, עמוד ירוק וראש אדום, 1.8 מ'", of="hydrant", h=1.8)(lambda a: hydrant(a, 1.8, KGREEN, R=.11))
asset("hydrant_low", "Hydrant, green column, red head, 1.2 m", "ברז כיבוי אש, עמוד ירוק וראש אדום, 1.2 מ'", of="hydrant", h=1.2)(lambda a: hydrant(a, 1.2, KGREEN))


def gate_valve(a, x, z, r, tint, wheel, H=.42):
    """gate valve in a pipe along x, spindle upwards"""
    R = r * 1.65; s = a.q(20, 8, 5); a.lathe([(r * 1.08, -r * 1.5), (r * 1.25, -r * 1.1), (r * 1.5, -r * .6), (r * 1.55, 0), (r * 1.5, r * .6), (r * 1.25, r * 1.1), (r * 1.08, r * 1.5)] if a.L < 2 else [(0, -r * 1.5), (r * 1.6, 0), (0, r * 1.5)], PT, seg=s, c=(x, 0, z), axis="x", tint=tint)
    if a.L == 2: a.cyl((x, 0, z), r * .8, H, PT, seg=4, tint=tint); return
    [fl(a, (x + q - .011, 0, z), R, PT, tint, "x") for q in (-r * 1.6, r * 1.6)]
    with a.at((x, 0, z)): a.lathe([(r * 1.0, r * .8), (r * .95, r * 1.7), (r * 1.35, r * 1.75), (r * 1.35, r * 2.05), (r * .75, r * 2.2), (r * .45, H - .10), (r * .45, H - .06), (.014, H - .05), (.014, H + .015), (0, H + .015)], PT, seg=a.q(16, 7), tint=tint); handwheel(a, (0, 0, H - .015), r * 1.5, wheel)


def valves(a, W, D, h, r, pipe, body, wheel, slab=True, xs=(-.42, .52), meter=True):
    z0 = .15 if slab else 0; z = z0 + (h - z0) * (.52 if meter else .5); L = W / 2 - .35 * min(1, W / 4) - r * 2; s = a.q(16, 8, 5)
    if slab: a.slab(rrect(W, D, .03 if a.L == 0 else 0, 2), [(0, -.05), (0, z0 - .015), (.015, z0)] if a.L == 0 else [(0, 0), (0, z0)], CONC)
    b = r * 2.2; P = [(-L, 0, z0 - .05), (-L, 0, z), (L, 0, z), (L, 0, z0 - .05)]; a.tube(P, r, PT, s, bend=b if a.L < 2 else 0, bseg=a.q(6, 2), up=(0, 1, 0), tint=pipe)
    if a.L < 2: [fl(a, (q * L, 0, zz), r * 1.6, PT, pipe) for q in (-1, 1) for zz in ((z0 + .06, z0 + .083) if a.L == 0 else (z0 + .07,))]; [fl(a, (q - .011, 0, z), r * 1.6, PT, pipe, "x") for q in (-L + b + .03, L - b - .03)]
    for x in xs: gate_valve(a, x * W / 2, z, r, body, wheel, min(.46, h - z))
    if meter and a.L < 2:                                                    # water meter between the valves
        a.lathe([(r * 1.1, -.20), (r * 1.5, -.14), (r * 1.5, .14), (r * 1.1, .20)], PT, seg=s, c=(.05 * W / 2, 0, z), axis="x", tint=KBLUE); a.cyl((.05 * W / 2, 0, z + r), r * 1.05, .16, PT, seg=s, tint=KBLUE, ch=.01 if a.L == 0 else 0); a.cyl((.05 * W / 2, 0, z + r + .16), r * .9, .02, BK, seg=s)
    if a.L < 2: [hx(a, (x, 0, z0 - .01), (.10, .16, z - r - z0 + .02), "#8f9496", ST) for x in ((-.12 * W, .16 * W) if W > 3 else (0,))]


asset("water_valves", "Water main valves on a concrete slab", "מגופים של קו מים על משטח בטון", size_nominal=[4.0, 1.4, 1.3])(lambda a: valves(a, 4.0, 1.4, 1.3, .11, "#e4e4df", "#e4e4df", KBLUE))
asset("water_valves_blue", "Water valves, blue pipes, red valves", "מגופים, צנרת כחולה", of="water_valves", size_nominal=[2.2, .8, 1.1])(lambda a: valves(a, 2.2, .8, 1.1, .055, KBLUE, KRED, KRED, False, (-.30, .34)))


@asset("water_valves_red", "Fire brigade connection, red", "ברז הסנקה לכבאות, אדום", of="water_valves", size_nominal=[1.4, .6, 1.0])
def water_valves_red(a):
    r = .055; s = a.q(16, 8, 4); a.tube([(-.45, 0, -.05), (-.45, 0, .72), (.45, 0, .72), (.45, 0, -.05)], r, PT, s, bend=.13 if a.L < 2 else 0, bseg=a.q(6, 2), up=(0, 1, 0), tint=KRED)
    for x in (-.22, .22):
        with a.at((x, 0, .72)):
            a.cyl((0, .03, 0), .040, .15, PT, seg=s, axis="y", tint=KRED)
            if a.L < 2: a.cyl((0, .17, 0), .056, .05, "alu_satin", seg=s, axis="y"); a.cyl((0, .22, 0), .050, .028, "alu_satin", seg=a.q(12, 6), axis="y", ch=.006 if a.L == 0 else 0)
    gate_valve(a, 0, .72, .05, KRED, KRED, .27)
    if a.L < 2:
        [fl(a, (q, 0, z), .10, PT, KRED) for q in (-.45, .45) for z in (.05, .073)]; hx(a, (.45, .062, .30), (.22, .010, .16), None, "street_sign_red", 0)
        if a.L == 0:
            with a.face((.45, .0672, .38), "+y"): text(a, "הסנקה", .07, "street_sign_white", y=-.02, z=.0006)


# ------------------------------------------------------------------ poles and masts
def insulator(a, p, h=.18, r=.05, m="street_ceramic"):
    with a.at(p): a.lathe([(.012, 0), (.012, .03), (r, .035), (r * .55, .065), (r * .9, .07), (r * .5, .10), (r * .75, .105), (r * .45, .135), (r * .5, h - .02), (r * .3, h), (0, h)] if a.L == 0 else [(0, 0), (r * .9, .035), (r * .5, h), (0, h)], m, seg=a.q(12, 6, 3))


def wood(a, h, r0=.12, r1=.09):
    a.lathe([(r0, -.1), (r0, .3), (lerp(r0, r1, .5), h * .5), (r1, h - .02), (r1 - .02, h), (0, h + .01)] if a.L < 2 else [(r0, 0), (r1, h), (0, h)], WD, seg=a.q(18, 9, 5), angle=50)
    if a.L == 0:
        a.lathe([(r1 + .004, h - .05), (r1 + .006, h + .012), (r1 - .03, h + .035), (0, h + .04)], GV, seg=18); [a.cyl((q * (lerp(r0, r1, z / h) - .02), 0, z), .010, .15 if q > 0 else .15, GV, seg=6, axis="x") if q > 0 else a.cyl((-(lerp(r0, r1, z / h) + .13), 0, z), .010, .15, GV, seg=6, axis="x") for k, z in enumerate(np.arange(3.0, h - .8, .45)) for q in ((1, -1)[k % 2],)]
        with a.face((0, r0 - .003, 2.0), "+y"): a.slab(rrect(.10, .14, .01, 2), [(0, 0), (0, .006)], "street_sign_yellow"); a.flat(rrect(.07, .012, 0, 0, (0, .03)), "street_sign_black", .0066); a.flat(rrect(.05, .012, 0, 0, (0, -.02)), "street_sign_black", .0066)


@asset("pole_wood", "Wooden power pole, 10 m", "עמוד עץ, 10 מ'", h=10.0)
def pole_wood(a):
    h = 10.0; wood(a, h)
    if a.L < 2: hx(a, (0, .10, h - .42), (.9, .08, .10), None, WD)
    [insulator(a, (x, .10, h - .32)) for x in (-.38, 0, .38)]


@asset("pole_wood_cross", "Wooden pole with 2 m cross arm (along y)", "עמוד עץ עם זרוע רוחב", of="pole_wood", h=10.1)
def pole_wood_cross(a):
    h = 10.1; wood(a, h); hx(a, (.13, 0, h - .35), (.09, 2.0, .11), None, WD, grain="y"); [insulator(a, (.13, y, h - .24), .22, .065) for y in (-.92, 0, .92)]
    if a.L < 2: [a.tube([(.10, 0, h - 1.05), (.12, q * .62, h - .34)], .016, GV, a.q(6, 4)) for q in (-1, 1)]


@asset("pole_wood_lamp", "Wooden pole with street lamp", "עמוד עץ עם פנס רחוב", of="pole_wood", h=10.7)
def pole_wood_lamp(a):
    from street_lamps import led_head
    h = 10.7; wood(a, h); [insulator(a, (x, .11, h - .32)) for x in (-.30, .30)]; hx(a, (0, .11, h - .42), (.75, .08, .10), None, WD) if a.L < 2 else None; p = bez((0, .05, h - 1.9), (0, .5, h - 1.75), (0, .9, h - 1.45), (0, 1.35, h - 1.35), a.q(8, 3, 2)); a.tube(p, .024, GV, a.q(10, 5, 3), up=(1, 0, 0))
    with a.at((0, 1.36 + a.q(.06, .06, 0), h - 1.345), rx=6): led_head(a, .60, .28, .07)
    if a.L < 2: hx(a, (0, .13, h - 2.6), (.16, .10, .24), None, "street_plastic")


@asset("pole_concrete", "Square concrete pole with meter box, 6.4 m", "עמוד בטון מרובע עם ארון מונה, 6.4 מ'", of="pole_wood", h=6.4)
def pole_concrete(a):
    h = 6.4; a.loft(np.array([np.c_[rrect(w, w, .02 if a.L == 0 else 0, 1), np.full(8 if a.L == 0 else 4, z)] for w, z in ((.24, -.1 if a.L < 2 else 0), (.18, h))]), ST, tint="#a9a69e")
    hx(a, (0, .155, 2.85), (.30, .13, .42), WHT, "street_plastic")
    if a.L < 2: insulator(a, (0, .11, h - .14), .14, .04); a.tube([(.06, .12, 3.27), (.06, .115, h - .2)], .012, "street_cable", a.q(6, 4))
    if a.L == 0:
        with a.face((0, .22, 3.06), "+y"): a.slab(rrect(.26, .38, .01, 2), [(0, 0), (.003, .006)], "street_plastic", tint=WHT, caps=(False, True)); a.flat(rrect(.12, .09, .01, 2, (0, .08)), "street_sign_black", .0066)


def tower(a, h, w0, w1, n, r=.032, arms=()):
    """square lattice tower of angle steel, tapering from w0 to w1"""
    if a.L == 2: a.loft(np.array([np.c_[rrect(w, w, 0), np.full(4, z)] for w, z in ((w0, 0), (w1, h))]), GV, caps=(True, True)); return
    W = lambda z: lerp(w0, w1, z / h); c = lambda k, z: np.array([(1, 1), (-1, 1), (-1, -1), (1, -1)][k % 4] + (0,)) * (W(z) / 2, W(z) / 2, 0) + (0, 0, z); Z = np.linspace(0, 1, n + 1) ** .92 * h
    for k in range(4):
        if a.L == 0:                                                   # legs: L sections
            s = np.array([(0, 0), (-r * 2, 0), (-r * 2, -.007), (-.007, -.007), (-.007, -r * 2), (0, -r * 2)]) @ np.array([[cos(pi / 2 * k), sin(pi / 2 * k)], [-sin(pi / 2 * k), cos(pi / 2 * k)]]); a.loft(np.array([np.c_[_c2(s), np.full(6, 0)] + c(k, z) for z in (-.05, h)]), GV)
        else: a.tube([c(k, 0), c(k, h)], r, GV, 3)
        for i in range(n):
            p, q = (c(k, Z[i]), c(k + 1, Z[i + 1])) if i % 2 else (c(k + 1, Z[i]), c(k, Z[i + 1])); a.tube([p, q], r * .42, GV, a.q(4, 3))
            if a.L == 0: a.tube([c(k, Z[i + 1]), c(k + 1, Z[i + 1])], r * .40, GV, 4)
    if a.L == 0: [a.slab(rrect(.34, .34, .02, 2, tuple(c(k, 0)[:2])), [(0, -.1), (0, .05), (.01, .06)], CONC, caps=(False, True)) for k in range(4)]


_c2 = lambda r: r if area2(r) > 0 else r[::-1]


def crossarm(a, z, L, n, ins=.22, y=0.0, r=.06):
    hx(a, (0, y, z), (L, .09, .10), None, GV, .003); [insulator(a, (x, y, z + .10), ins, r) for x in np.linspace(-L / 2 + .08, L / 2 - .08, n)]


@asset("power_mast_lattice", "Lattice power mast, 10.5 m", "עמוד חשמל סורג, 10.5 מ'", h=10.5)
def power_mast_lattice(a):
    h = 10.5; tower(a, h - .3, .60, .35, a.q(14, 7, 1)); crossarm(a, h - .32, 2.0, 3)
    if a.L < 2: [a.tube([(q * .17, 0, h - .95), (q * .80, 0, h - .30)], .014, GV, a.q(5, 3)) for q in (-1, 1)]


@asset("power_mast_transformer", "Lattice mast with transformer, 15.7 m", "עמוד חשמל סורג עם שנאי, 15.7 מ'", h=15.7)
def power_mast_transformer(a):
    h = 15.7; tower(a, h - .3, 1.10, .45, a.q(17, 8, 1), .04); crossarm(a, h - .32, 2.4, 3, .24, 0, .07); crossarm(a, h - 1.9, 2.4, 3, .24, 0, .07) if a.L < 2 else None; z = 6.5
    if a.L < 2: hx(a, (0, .62, z - .12), (1.5, .95, .12), None, GV); [a.tube([(q * .55, .40, z - .95), (q * .55, 1.0, z - .12)], .03, GV, a.q(6, 3)) for q in (-1, 1)]
    c = "#9aa09f"; hx(a, (0, .68, z), (.95, .55, 1.0), c, PT, .02)
    if a.L < 2:
        n = a.q(9, 4)
        for sd in (-1, 1): [hx(a, (x, .68 + sd * .36, z + .12), (.02, .17, .74), c, PT, 0) for x in np.linspace(-.42, .42, n)]
        a.cyl((.0, .68, z + 1.10), .11, .5, PT, seg=a.q(14, 6), tint=c) if False else a.cyl((-.42, .62, z + 1.16), .11, .84, PT, seg=a.q(16, 7), axis="x", tint=c); [insulator(a, (x, .82, z + 1.0), .24, .05) for x in (-.3, 0, .3)]
        if a.L == 0: [a.tube([(x, .82, z + 1.24), (x * 1.2, .45, z + 2.2), (x * 2.4, .1, h - 2.0)], .008, "street_cable", 5, bend=.4) for x in (-.3, 0, .3)]


@asset("post_steel", "Bare galvanised post, 4.5 m", "עמוד פלדה מגולוון, 4.5 מ'", h=4.5)
def post_steel(a):
    h = 4.5; r = .05; footing(a, .35, .02); a.lathe([(r, 0 if a.L else .02), (r, h - .003), (r - .003, h), (0, h + .001)] if a.L < 2 else [(0, 0), (r, 0), (r, h), (0, h)], GV, seg=a.q(20, 9, 5), angle=50)
    if a.L == 0: a.lathe([(r + .012, .021), (r + .002, .032)], GV, seg=20); a.lathe([(r + .001, h - .16), (r + .006, h - .157), (r + .006, h - .123), (r + .001, h - .12)], GV, seg=20); a.box((0, r + .018, h - .165), (.03, .04, .045), GV, r=.003); a.tube([(0, r + .045, h - .20), (0, r + .075, h - .18), (0, r + .075, h - .14), (0, r + .045, h - .12)], .005, GV, 6, bend=.02)


@asset("flag_pole", "Flag pole with hanging flag, 5 m", "תורן דגל, 5 מ'", h=5.0)
def flag_pole(a):
    h = 5.0; footing(a, .4, .03); r = lambda z: lerp(.045, .028, z / h); z0 = flange(a, .045, PT, .20, .03, .012, 0) if a.L < 2 else 0
    a.lathe([(r(0), z0), (r(h), h - .02), (0, h - .02)] if a.L < 2 else [(0, 0), (.045, 0), (.028, h), (0, h)], PT, seg=a.q(16, 8, 4), tint="#ecece8", angle=50); a.lathe([(0, h - .03), (.045, h + .01), (.032, h + .045), (0, h + .055)] if a.L == 0 else [(0, h - .03), (.04, h + .01), (0, h + .05)], GV, seg=a.q(14, 6)) if a.L < 2 else None
    from shapely.geometry import Polygon, box
    W, H = 1.5, 1.09; G = cloth(W, H) + (0, .034, h - .10); X, Y = G.shape[0] - 1, G.shape[1] - 1; st = a.q(1, 3, 13); I, J = list(range(0, X + 1, st)), list(range(0, Y + 1, a.q(1, 3, 9)))
    tri = lambda r, up: Polygon([(W / 2 + r * cos(w), H / 2 + r * sin(w)) for w in np.radians(np.array([90, 210, 330]) + (0 if up else 180))])
    ribbon = lambda r, t: unary([tri(r, u).difference(tri(r - 2 * t, u)) for u in (True, False)]); blue = unary([box(-1, H * .09, 9, H * .25), box(-1, H * .75, 9, H * .91)] + ([ribbon(H * .27, .034)] if a.L == 0 else [])); at = lambda x, y: _bilin(G, x / W * X, (1 - y / H) * Y)
    for i0, i1 in zip(I, I[1:]):
        for j0, j1 in zip(J, J[1:]):
            c = box(i0 * W / X, H - j1 * H / Y, i1 * W / X, H - j0 * H / Y)
            for reg, tint in ((c.intersection(blue), "#1b49a0"), (c.difference(blue), "#f1f1ed")):
                for g in getattr(reg, "geoms", [reg]):
                    if g.is_empty or g.geom_type != "Polygon" or g.area < 1e-6: continue
                    q = np.array(g.exterior.coords)[:-1]; q = _c2(q); V = np.array([at(*p) for p in q]); N = np.array([_normal(G, p[0] / W * X, (1 - p[1] / H) * Y) for p in q]); n = len(q); sd = 1 if np.cross(V, np.roll(V, -1, 0)).sum(0) @ N.mean(0) > 0 else -1
                    for w in (1, -1): f = range(n) if w * sd > 0 else range(n)[::-1]; a.add(V + N * w * .0015, [tuple(f)], "street_canvas", q, N[list(f)] * w, tint=tint)
    if a.L == 0: [a.tube([(0, .030, z), (0, .05, z)], .006, GV, 5) for z in (h - .12, h - .10 - H + .02)]; a.tube([(0, .044, 1.1), (0, .044, h - .05)], .003, "street_cable", 4); a.box((0, .042, 1.08), (.012, .02, .16), GV, r=.002)


def unary(x):
    from shapely.ops import unary_union
    return unary_union(x)


def _bilin(G, u, v): i, j = min(int(u), G.shape[0] - 2), min(int(v), G.shape[1] - 2); i, j = max(i, 0), max(j, 0); s, t = u - i, v - j; return lerp(lerp(G[i, j], G[i + 1, j], s), lerp(G[i, j + 1], G[i + 1, j + 1], s), t)


def _normal(G, u, v): e = .35; X, Y = G.shape[0] - 1, G.shape[1] - 1; f = lambda x, y: _bilin(G, np.clip(x, 0, X), np.clip(y, 0, Y)); return unit(np.cross(f(u + e, v) - f(u - e, v), f(u, v - e) - f(u, v + e)))


@lru_cache(None)
def cloth(W, H, nu=26, nv=18, steps=1500):
    """flag held at its hoist edge in a light breeze (towards +y): mass-spring sheet, fixed random numbers; returns the points [along the fly][downwards]"""
    g = np.random.default_rng(12); u, v = np.meshgrid(np.linspace(0, W, nu + 1), np.linspace(0, H, nv + 1), indexing="ij"); P = np.stack([.10 * np.sin(u * 7) * u / W + .01 * g.normal(size=u.shape), u * .75, -v - u * .5], 2); Q = P.copy(); a, b = W / nu, H / nv; dt = 1 / 120; pin = np.stack([0 * v[0], 0 * v[0], -v[0]], 1)
    links = [((slice(1, None), slice(None)), (slice(None, -1), slice(None)), a, 1), ((slice(None), slice(1, None)), (slice(None), slice(None, -1)), b, 1), ((slice(1, None), slice(1, None)), (slice(None, -1), slice(None, -1)), math.hypot(a, b), .6), ((slice(1, None), slice(None, -1)), (slice(None, -1), slice(1, None)), math.hypot(a, b), .6), ((slice(2, None), slice(None)), (slice(None, -2), slice(None)), 2 * a, .05), ((slice(None), slice(2, None)), (slice(None), slice(None, -2)), 2 * b, .05)]
    for k in range(steps):
        n = np.zeros_like(P); n[:-1, :-1] = np.cross(P[1:, :-1] - P[:-1, :-1], P[:-1, 1:] - P[:-1, :-1]); n = unit(n + 1e-9); wind = np.array([1.5 * sin(k * .021) + .7 * sin(k * .053), 3.0 + 1.0 * sin(k * .013), .2]); vel = (P - Q) / dt; f = n * np.sum((wind - vel) * n, 2, keepdims=True) * 5.5 + (0, 0, -9.8); N = P + (P - Q) * .985 + f * dt * dt; Q, P = P, N
        for _ in range(10):
            for x, y, L, w in links:
                d = P[x] - P[y]; l = np.linalg.norm(d, axis=2, keepdims=True); c = d * (1 - L / np.maximum(l, 1e-9)) * .42 * w; P[x] -= c; P[y] += c
            P[0] = pin; P[1:, :, 1] = np.maximum(P[1:, :, 1], .012 * np.minimum(1, u[1:] * 9))
    return P


# ------------------------------------------------------------------ skips, barrier, forklift
def rubble(a, W, D, z, amp, n, tint, m="gravel", seed=3):
    """uneven heap between straight walls"""
    g = random.Random(seed); H = [[g.random() for _ in range(9)] for _ in range(9)]
    def f(u, v): x, y = u * 7.99, v * 7.99; i, j = int(x), int(y); s, t = smoothstep(0, 1, x - i), smoothstep(0, 1, y - j); return lerp(lerp(H[i][j], H[i + 1][j], s), lerp(H[i][j + 1], H[i + 1][j + 1], s), t)
    nx, ny = n; P = np.array([[((u - .5) * W, (v - .5) * D, z + amp * (f(u, v) - .35) + amp * 1.1 * (1 - (2 * u - 1) ** 2) * (1 - (2 * v - 1) ** 4)) for v in np.linspace(0, 1, ny + 1)] for u in np.linspace(0, 1, nx + 1)]); a.grid(P, m, tint=tint, angle=60)


def rock(a, c, r, m="street_rock", tint=None, seed=0, n=None, flat=.72):
    """angular stone: convex hull of random points"""
    from scipy.spatial import ConvexHull
    g = np.random.default_rng(seed); k = n or a.q(16, 9, 6); p = g.normal(size=(k, 3)); p = unit(p) * (1 - .22 * g.random((k, 1))) * (np.array(r) * [1, g.uniform(.65, 1), flat * g.uniform(.7, 1)]); h = ConvexHull(p); F = []
    for s, e in zip(h.simplices, h.equations): v = p[s]; F.append(tuple(s) if np.cross(v[1] - v[0], v[2] - v[0]) @ e[:3] > 0 else tuple(s[::-1]))
    with a.at(c, rz=float(g.uniform(0, 360)), rx=float(g.uniform(-15, 15))): a.add(p, F, m, angle=22, tint=tint)


def dented(a, c, nu, nv, m, tint, wear, seed, amp=.010, edge=.0):
    """steel sheet between four corners c (order: normal = (c1 - c0) x (c3 - c0)) with dents, scuffed paint and rust in the vertex colours"""
    c = np.asarray(c, float); g = np.random.default_rng(seed); n = unit(np.cross(c[1] - c[0], c[3] - c[0])); u, v = np.meshgrid(np.linspace(0, 1, nu + 1), np.linspace(0, 1, nv + 1), indexing="ij"); P = ((1 - u) * (1 - v))[..., None] * c[0] + (u * (1 - v))[..., None] * c[1] + (u * v)[..., None] * c[2] + ((1 - u) * v)[..., None] * c[3]
    inner = (np.sin(pi * u) * np.sin(pi * v)) ** .5; P = P - n * (inner * amp * (g.random(u.shape) * 1.6 - .3))[..., None]; r = np.clip(g.random(u.shape) ** 5 * .30 + (1 - v) ** 5 * .30 + edge, 0, 1); T = (1 - r)[..., None] * np.array(srgb(tint)) + r[..., None] * np.array(srgb(wear)); q = []
    for i in range(nu):
        for j in range(nv): q += [T[i, j], T[i + 1, j], T[i + 1, j + 1], T[i, j + 1]]
    a.grid(P, m, tint=np.array(q), angle=50)


@asset("skip_black", "Open steel skip, black, 3 m", "מכולת פסולת שחורה, 3 מ'", size_nominal=[3.0, 1.8, 1.5], dust=.5)
def skip_black(a):
    W, D, h = 3.0, 1.8, 1.5; c, rust = "#2b2d30", "#6a4a37"; z0 = .10; w0 = 1.75; zt = h - .06; ring = lambda w, d, z: [(w / 2, -d / 2, z), (w / 2, d / 2, z), (-w / 2, d / 2, z), (-w / 2, -d / 2, z)]; lo, hi = np.array(ring(w0, D - .10, z0)), np.array(ring(W - .08, D - .10, zt))
    if a.L: a.loft(np.array([lo, hi]), OLD, caps=(True, a.L == 2), tint="#33302f", angle=20)
    else: [dented(a, [lo[k], lo[(k + 1) % 4], hi[(k + 1) % 4], hi[k]], n, 6, OLD, c, rust, 40 + k) for k, n in enumerate((7, 12, 7, 12))]; a.flat(rrect(w0, D - .10, 0), OLD, z0, tint=c, up=False)
    if a.L == 2: a.flat(rrect(W - .3, D - .3, 0), "gravel", h - .05, tint="#8a7a66"); return
    il, ih = np.array(ring(w0 - .02, D - .13, z0 + .02)), np.array(ring(W - .11, D - .13, zt)); a.loft(np.array([il, ih])[:, ::-1], OLD, caps=(False, False), tint="#4a3c34", angle=20) if a.L else [dented(a, [il[(k + 1) % 4], il[k], ih[k], ih[(k + 1) % 4]], n, 4, OLD, "#3a3230", "#7a5139", 60 + k, .0, .2) for k, n in enumerate((6, 9, 6, 9))]
    o, i = rrect(W, D, .01 if a.L == 0 else 0, 1), rrect(W - .14, D - .16, 0); a.slab(o, [(0, h - .10), (0, h - .004), (.004, h)] if a.L == 0 else [(0, h - .10), (0, h)], OLD, holes=[(i, 1.0, 0)], tint="#3a3837")
    for s in (-1, 1):                                                   # vertical ribs, lifting lugs, runners
        for x in (-.75, 0, .75): a.box((x, s * (D / 2 - .035), z0 + .02), (.07, .05, h - .12 - z0), OLD, r=.004 if a.L == 0 else 0, tint=c)
        hx(a, (0, s * .62, 0), (w0 - .1, .09, z0 + .01), rust, OLD)
        for x, z in ((-1.05, 1.10), (1.05, 1.10), (-.62, .45), (.62, .45)) if a.L == 0 else ():      # lugs for the chains: pin with a collar on a welded plate
            with a.face((x, s * (D / 2 - .05), z), "+y" if s > 0 else "-y"): a.slab(rrect(.17, .17, .02, 2), [(0, -.004), (.002, .010)], OLD, tint=c, caps=(False, True)); a.lathe([(.046, .008), (.040, .016), (.040, .085), (.056, .087), (.056, .100), (.050, .104), (0, .104)], OLD, seg=16, tint="#55504c")
        if a.L == 0:                                                       # white and red reflective strips, danger of driving into it at night
            for x in (-1.24, 1.24):
                with a.face((x, s * (D / 2 + .0005), h - .05), "+y" if s > 0 else "-y"): [a.flat(rrect(.075, .07, 0, 0, ((q - 1.5) * .075, 0)), "street_sign_red" if q % 2 else "street_sign_white", .0008) for q in range(4)]
    rubble(a, 2.42, D - .20, h - .46, .30, a.q((14, 9), (6, 4)), "#a79a86")
    if a.L == 0: [rock(a, (random.Random(k).uniform(-1.05, 1.05), random.Random(k + 50).uniform(-.55, .55), h - .26 + .08 * random.Random(k + 9).random()), .09 + .07 * random.Random(k + 7).random(), "street_stone", ("#9a5b45", "#b9b2a4", "#8d8a84", "#d2cdc2")[k % 4], k, 9) for k in range(26)]; a.box((.35, .1, h - .30), (1.5, .11, .035), "street_wood", r=.003); a.tube([(-.9, -.4, h - .28), (-.2, .3, h - .02), (.1, .45, h - .22)], .012, "yard_rust", 6, tint="#7a4a30")


@asset("skip_container", "Roll-off container, dark blue, 6 m", "מכולת רמסע כחולה, 6 מ'", size_nominal=[2.4, 6.0, 1.5])
def skip_container(a):
    W, L, h = 2.4, 6.0, 1.5; c = "#1d3557"; z0 = .22
    if a.L == 2: a.box((0, 0, z0), (W, L, h - z0), OLD, r=0, tint=c); [a.box((s * .5, 0, 0), (.10, L - .3, z0), OLD, r=0, tint=c) for s in (-1, 1)]; a.flat(rrect(W - .14, L - .14, 0), "gravel", h + .01, tint="#8d8273"); return
    o, i = rrect(W - .16, L - .06, 0), rrect(W - .19, L - .09, 0); a.slab(o, [(0, z0), (0, h - .02)], OLD, holes=[(i, h - z0 - .08, 0)], tint=c); T = rrect(W, L, .01 if a.L == 0 else 0, 1); a.slab(T, [(0, h - .12), (0, h)], OLD, holes=[(i, 1.0, 0)], tint=c); a.slab(T, [(0, z0), (0, z0 + .12)], OLD, tint=c)
    for y in np.arange(-L / 2 + .35, L / 2 - .1, .6 if a.L == 0 else 1.2): [hx(a, (s * (W / 2 - .045), y, z0 + .10), (.08, .09, h - z0 - .2), c, OLD) for s in (-1, 1)]
    for s in (-1, 1): hx(a, (s * .52, 0, .06), (.08, L - .2, z0 - .05), c, OLD); [a.cyl((s * .78 - .05, y, .10), .10, .12, DK, seg=a.q(16, 8), axis="x") for y in (-L / 2 + .3, L / 2 - .3)]
    for x in (-.75, -.25, .25, .75) if a.L == 0 else (): hx(a, (x, L / 2 - .01, z0 + .1), (.08, .06, h - z0 - .2), c, OLD); hx(a, (x, -L / 2 + .01, z0 + .1), (.08, .06, h - z0 - .2), c, OLD)
    a.tube([(-.16, L / 2, .62), (-.16, L / 2 + .16, .74), (.16, L / 2 + .16, .74), (.16, L / 2, .62)], .028, OLD, a.q(10, 5), bend=.05 if a.L == 0 else 0, tint="#c9ccce")
    rubble(a, W - .20, L - .10, h - .30, .26, a.q((10, 24), (4, 8)), "#a2957f", seed=9)
    if a.L == 0:
        for k in range(22): g = random.Random(k * 7 + 1); rock(a, (g.uniform(-.95, .95), g.uniform(-2.7, 2.7), h - .16), g.uniform(.10, .24), "street_stone", ("#a56a50", "#c3bdb0", "#8d8a84", "#d8d4ca")[k % 4], k, 9)


@asset("barrier_boom", "Car park barrier, 8.5 m", "מחסום זרוע לחניון, 8.5 מ'", size_nominal=[.35, 8.5, 1.1])
def barrier_boom(a):
    L, h = 8.5, 1.1; y0 = -L / 2 + .15; c = "#3a3d41"; zb = .95
    if a.L == 0: [a.slab(rrect(.45, .45, .02, 2, (0, s * (L / 2 - .15))), [(0, -.1), (0, .02), (.01, .03)], CONC, caps=(False, True)) for s in (-1, 1)]
    a.slab(rrect(.35, .30, .03 if a.L < 2 else 0, a.q(4, 1), (0, y0)), [(.004, 0), (0, .01), (0, h - .05), (.012, h - .012), (.05, h)] if a.L == 0 else [(0, 0), (0, h)], PT, tint=c)
    hx(a, (0, -y0, 0), (.10, .14, .84), c); a.box((0, -y0, .84), (.16, .16, .05), PT, r=.005 if a.L == 0 else 0, tint=c)
    if a.L < 2: a.tube([(-.05, -y0, .87), (-.05, -y0, 1.02)], .012, GV, a.q(6, 4)); a.tube([(.075, -y0, .87), (.075, -y0, 1.02)], .012, GV, a.q(6, 4))
    ys = y0 - .35; n = a.q(17, 9, 1); e = L / 2 - .02; D = (e - ys) / n; x = .0
    for i in range(n): a.box((.235 if False else x, ys + (i + .5) * D, zb - .05), (.045, D, .10), PT, r=.0 if a.L else .006, tint="#d3202a" if i % 2 and a.L < 2 else "#f0f0ec") if a.L else a.slab(rrect(.045, D, 0, 0, (x, ys + (i + .5) * D)), [(.006, zb - .05), (0, zb - .044), (0, zb + .044), (.006, zb + .05)], PT, tint="#d3202a" if i % 2 else "#f0f0ec")
    if a.L == 0:
        a.cyl((-.03, y0, zb), .085, .06, DK, seg=20, axis="x", ch=.006); [a.lathe([(0, 0), (.028, 0), (.026, .008), (0, .010)][::-1] if False else [(.028, 0), (.026, .008), (0, .010)], "street_reflector", seg=14, c=(x + .0226, yy, zb), axis="x") for yy in (-1.5, 1.0, 3.4)]
        with a.face((0, y0 + .15, .62), "+y"): a.slab(rrect(.26, .62, .012, 2), [(0, 0), (.003, .008)], PT, tint=c, caps=(False, True)); a.cyl((.09, 0, .008), .012, .006, GV, seg=10)
        with a.at((0, y0, h)): a.lathe([(.05, 0), (.05, .01), (.042, .012), (.042, .06), (.03, .08), (0, .085)], "street_reflector", seg=16)


@asset("forklift", "Counterbalance forklift, yellow", "מלגזה צהובה", size_nominal=[1.3, 2.7, 2.2], variant="yellow", budget=7000, dust=.4)
def forklift(a):
    Y, D = "#e8a90c", "#2b2d30"; W = 1.15                                  # forks point to +y
    if a.L == 2:
        a.box((0, -.42, .22), (1.05, 1.55, .78), PT, r=0, tint=Y); a.box((0, .50, .10), (.95, .16, 2.0), PT, r=0, tint=D); a.box((0, -.40, 2.02), (1.0, 1.15, .10), PT, r=0, tint=D); [a.box((s * .33, .95, .08), (.12, .85, .05), PT, r=0, tint=D) for s in (-1, 1)]; a.box((0, -.4, 0), (1.12, 1.35, .3), PT, r=0, tint=D); [a.box((s * .45, -.92, 1.0), (.07, .07, 1.02), PT, r=0, tint=D) for s in (-1, 1)]; return
    # chassis with step, hood, dashboard; cast counterweight with a rounded tail
    def body(ring, w, tint, m=PT, ch=.014):
        with a.at((-w / 2, 0, 0), rz=90, rx=90): a.slab(_c2(np.array(ring, float)), [(ch, 0), (ch * .3, ch * .4), (0, ch), (0, w - ch), (ch * .3, w - ch * .4), (ch, w)] if a.L == 0 else [(0, 0), (0, w)], m, tint=tint, angle=30)
    body([(-.80, .20), (.34, .20), (.36, .34), (.30, .58), (-.80, .58)], W - .10, Y); body([(-.86, .57), (-.02, .57), (-.06, .96), (-.12, 1.00), (-.86, 1.03)], .92, "#45484b")
    body([(.02, .57), (.31, .57), (.27, .98), (.20, 1.10), (.08, 1.12), (.03, 1.05)], .96, Y)
    tail = np.array([(.55, -.78), (-.55, -.78), (-.56, -.98)] + [(-.36 + .20 * cos(t), -1.02 + .20 * sin(t)) for t in np.linspace(pi, 1.5 * pi, a.q(5, 2))] + [(.36 + .20 * cos(t), -1.02 + .20 * sin(t)) for t in np.linspace(1.5 * pi, tau, a.q(5, 2))] + [(.56, -.98)])
    a.slab(_c2(tail), [(.06, .24), (.012, .30), (0, .33), (0, .92), (.012, .97), (.05, 1.02)] if a.L == 0 else [(.04, .24), (0, .33), (0, .95), (.05, 1.02)], PT, tint=Y, angle=35)
    if a.L < 2: a.cyl((-.40, -.98, 1.20), .155, .80, PT, seg=a.q(22, 9), axis="x", ch=.05 if a.L == 0 else 0, tint="#8f979b"); [hx(a, (x, -.98, 1.01), (.05, .30, .06), D) for x in (-.22, .22)]       # gas bottle on its cradle
    if a.L == 0:
        for x in (-.22, .22): a.lathe([(.157, x - .02), (.160, x - .018), (.160, x + .018), (.157, x + .02)], DK, seg=22, c=(0, -.98, 1.20), axis="x")
        a.lathe([(.05, .40), (.05, .46), (.035, .47), (.035, .50), (0, .50)], GV, seg=14, c=(0, -.98, 1.20), axis="x"); a.tube([(.47, -.98, 1.24), (.50, -.90, 1.10), (.40, -.80, 1.02)], .010, "street_cable", 6, bend=.04)
        for s in (-1, 1):
            with a.face((s * (W / 2 - .05), -.30, .39), "+x" if s > 0 else "-x"): a.slab(rrect(.46, .16, .02, 2), [(0, 0), (0, .002)], "street_cable", caps=(False, True)); a.slab(rrect(.42, .025, 0, 0, (0, -.055)), [(0, .002), (0, .030)], PT, tint=D)       # step
            with a.face((s * .4605, -.48, .80), "+x" if s > 0 else "-x"): [a.slab(rrect(.40, .016, .004, 1, (0, (k - 2) * .042)), [(0, 0), (0, .004)], "street_cable", caps=(False, True)) for k in range(5)]                                 # louvres of the hood
            a.box((s * .40, -1.224, .86), (.10, .03, .075), PT, r=.008, tint=D); a.box((s * .40, -1.236, .87), (.08, .02, .05), "taillight" if "taillight" in MATS else PT, r=.004)
        with a.face((0, -1.2195, .62), "-y"): a.slab(rrect(.20, .10, .012, 2), [(0, 0), (.0, .003)], "street_cable", caps=(False, True)); a.cyl((0, -.05, .006), .016, .12, GV, seg=10, axis="y"); a.flat(rrect(.46, .10, .01, 1, (0, .22)), "street_sign_black", .0012)
        [a.tube([(s * .30, .20, 1.10), (s * .30 - .02 * k, .22, 1.24)], .006, DK, 5) for s, k in ((1, 0),)]; [a.tube([(.26 + q * .05, .12, 1.10), (.26 + q * .05, .08, 1.26)], .006, DK, 5) or a.lathe([(0, 1.25), (.014, 1.255), (.016, 1.27), (.010, 1.285), (0, 1.287)], BK, seg=8, c=(.26 + q * .05, .08, 0)) for q in range(3)]                        # levers
        [a.tube([(s * .30, .30, .50), (s * .30, .47, .80)], .028, PT, 10, tint="#c8cbce") for s in (-1, 1)]; [a.tube([(q * .035, .47, 2.0), (q * .035, .45, 1.2), (q * .05, .42, .7), (q * .06, .30, .56)], .009, "street_cable", 6, bend=.1) for q in (-1, 1)]       # tilt cylinders, hoses
        for s in (-1, 1): t = np.radians(np.linspace(8, 172, 9)); a.grid(np.array([[(s * (W / 2 + .035) - (0 if q else s * .25), .20 + .375 * cos(w), .33 + .375 * sin(w)) for q in ((0, 1) if s > 0 else (1, 0))] for w in t]), PT, thick=.008, tint=D, angle=50, flip=True)          # mudguards
    for s in (-1, 1):                                                        # wheels
        for y, r, w in ((.20, .33, .22), (-.82, .27, .18)):
            x = s * (W / 2 - w / 2 + .03); with_ = a.at((x, y, r), rz=90)
            with with_: a.lathe([(r * .55, -w / 2), (r * .93, -w / 2), (r, -w / 2 + .03), (r, w / 2 - .03), (r * .93, w / 2), (r * .55, w / 2), (r * .50, w / 2 - .05), (0, w / 2 - .05)] if s < 0 else [(0, -w / 2 + .05), (r * .50, -w / 2 + .05), (r * .55, -w / 2), (r * .93, -w / 2), (r, -w / 2 + .03), (r, w / 2 - .03), (r * .93, w / 2), (r * .55, w / 2)], "tyre", seg=a.q(24, 10), axis="y") ; a.lathe([(r * .5, -.02), (r * .42, .01), (r * .16, .02), (r * .14, .05), (0, .05)], PT, seg=a.q(16, 8), axis="y", tint=Y, c=(0, (w / 2 - .06), 0)) if s < 0 else a.lathe([(0, -.05), (r * .14, -.05), (r * .16, -.02), (r * .42, -.01), (r * .5, .02)], PT, seg=a.q(16, 8), axis="y", tint=Y, c=(0, -(w / 2 - .06), 0))
    # mast, chains, carriage, forks
    for s in (-1, 1):
        hx(a, (s * .36, .50, .10), (.07, .13, 2.02), D); hx(a, (s * .27, .52, .16), (.06, .10, 1.98), D); a.cyl((s * .19, .48, .20), .032, 1.35, PT, seg=a.q(12, 6), tint="#c8cbce") if a.L == 0 else None; hx(a, (s * .06, .57, .55), (.022, .012, 1.52), "#55585c")
        a.loft(np.array([[(s * .33 - .055, y, z0), (s * .33 + .055, y, z0), (s * .33 + .055, y, z1), (s * .33 - .055, y, z1)] for y, z0, z1 in ((.66, .08, .125), (1.42, .085, .10))])[::-1], PT, tint="#4a4d50"); hx(a, (s * .33, .66, .08), (.11, .045, .60), "#4a4d50")
    for z in (.20, 1.10, 2.02): hx(a, (0, .50, z), (.66, .09, .08), D)
    for z in (.30, .60): hx(a, (0, .615, z), (.95, .035, .09), D)
    [hx(a, (x, .60, .70), (.025, .025, .55), D) for x in ((-.42, -.21, 0, .21, .42) if a.L == 0 else (-.42, .42))]; hx(a, (0, .60, 1.23), (.90, .03, .04), D)
    # guard, seat, steering wheel
    for s in (-1, 1): a.tube([(s * .47, -.98, 1.0), (s * .44, -.90, 2.10), (s * .44, .18, 2.12), (s * .47, .30, .62)], .030, PT, a.q(8, 4), bend=.08 if a.L == 0 else 0, tint=D)
    for y in np.linspace(-.86, .14, a.q(7, 3)): hx(a, (0, y, 2.095), (.88, .03, .03), D)
    hx(a, (0, -.52, 1.04), (.48, .48, .10), "#1b1c1e", "street_black", .03); 
    with a.at((0, -.74, 1.10), rx=-10): hx(a, (0, 0, 0), (.46, .10, .46), "#1b1c1e", "street_black", .03)
    if a.L == 0: a.tube([(0, .10, 1.05), (0, -.10, 1.24)], .02, DK, 8); [a.tube([(.17 * cos(t), -.11 + .17 * sin(t) * .85, 1.255 + .17 * sin(t) * .5) for t in np.arange(20) * tau / 20], .012, DK, 6, closed=True)]; a.lathe([(.045, 2.13), (.045, 2.16), (.035, 2.20), (0, 2.21)], "street_reflector", seg=14, c=(0, -.6, 0)); [a.cyl((s * .40, .28, 1.92), .06, .05, DK, seg=14, axis="y") for s in (-1, 1)]


# ------------------------------------------------------------------ slabs, rubble, shafts, sheets
def slab_c(a, W, D, h, joints=0):
    a.slab(rrect(W, D, .02 if a.L == 0 else 0, 1), [(0, -.05), (0, h - .02), (.02, h)] if a.L == 0 else [(0, 0), (0, h)], "site_concrete", tint="#c9c5bb")
    if a.L == 0:
        for k in range(1, joints + 1): y = -D / 2 + D * k / (joints + 1); a.flat(rrect(W - .04, .012, 0, 0, (0, y)), "street_cable", h + .0008)
        for s in (-1, 1): [a.tube([(x, s * (D / 2 - .05), h - .05), (x + .01, s * (D / 2 - .05), h + .22)], .007, "yard_rust", 5, tint="#6b3f28") for x in np.linspace(-W / 2 + .3, W / 2 - .3, 6)]


asset("concrete_slab", "Concrete slab, 4.6 x 3.4 m", "משטח בטון, 4.6x3.4 מ'", size_nominal=[4.6, 3.4, .3])(lambda a: slab_c(a, 4.6, 3.4, .3))
asset("concrete_slab_long", "Concrete slab, 3.6 x 14 m", "משטח בטון, 3.6x14 מ'", of="concrete_slab", size_nominal=[3.6, 14, .4])(lambda a: slab_c(a, 3.6, 14, .4, 3))
asset("concrete_slab_mid", "Concrete slab, 3.3 x 8 m", "משטח בטון, 3.3x8 מ'", of="concrete_slab", size_nominal=[3.3, 8, .4])(lambda a: slab_c(a, 3.3, 8, .4, 1))


def pile(a, W, D, h, n, seed):
    """heap of quarried limestone: fine rubble as an uneven mound, angular stones on it, small ones scattered round the edge"""
    g = np.random.default_rng(seed); nr, nt = a.q((9, 34), (4, 16), (2, 8)); f = lambda t: 1 + .09 * np.sin(2 * t + 1.3) + .06 * np.sin(3 * t + seed) + .04 * np.sin(5 * t + 2.2); e = lambda q: max(0, 1 - q * q) ** .85; T = np.linspace(0, tau, nt + 1); H = g.random((nr + 1, nt + 1)); H[:, -1] = H[:, 0]
    P = np.array([[(cos(t) * f(t) * (i / nr) * W * .43, sin(t) * f(t) * (i / nr) * D * .43, h * .74 * e(i / nr) * (.70 + .45 * H[i if i else 0, j if i else 0]) - (.07 if i == nr else 0)) for j, t in enumerate(T)] for i in range(nr + 1)]); a.grid(P, "street_rock", tint="#c9bfac", angle=70)
    if a.L == 2: return
    for i in range(n):
        w = g.uniform(0, tau); q = g.uniform(0, 1.12) ** .55; s = g.uniform(.09, .27) * (1.35 - .75 * min(q, 1.2)) * (1 if a.L == 0 else 1.2); z = h * .74 * e(min(q, 1)); c = g.uniform(.80, 1.0); t = (c, c * g.uniform(.94, 1), c * g.uniform(.84, .95)); x, y = cos(w) * f(w) * q * W * .455, sin(w) * f(w) * q * D * .455
        if a.L == 1 and i % 2: continue
        rock(a, (x, y, z + s * .10), s, tint=t, seed=seed * 1000 + i, n=a.q(11, 7))


asset("rock_pile_white", "Limestone rubble heap, 6 x 4 m", "ערמת סלעי גיר, 6x4 מ'", size_nominal=[6, 4, 1], budget=6500)(lambda a: pile(a, 6, 4, 1.0, 300, 5))
asset("rock_pile_white_small", "Limestone rubble heap, 4 x 3 m", "ערמת סלעי גיר, 4x3 מ'", of="rock_pile_white", size_nominal=[4, 3, .8])(lambda a: pile(a, 4, 3, .8, 190, 8))


@lru_cache(None)
def ico(n):
    """unit sphere of 20 x 4^n triangles"""
    t = (1 + 5 ** .5) / 2; V = [(-1, t, 0), (1, t, 0), (-1, -t, 0), (1, -t, 0), (0, -1, t), (0, 1, t), (0, -1, -t), (0, 1, -t), (t, 0, -1), (t, 0, 1), (-t, 0, -1), (-t, 0, 1)]; V = [tuple(unit(v)) for v in V]
    F = [(0, 11, 5), (0, 5, 1), (0, 1, 7), (0, 7, 10), (0, 10, 11), (1, 5, 9), (5, 11, 4), (11, 10, 2), (10, 7, 6), (7, 1, 8), (3, 9, 4), (3, 4, 2), (3, 2, 6), (3, 6, 8), (3, 8, 9), (4, 9, 5), (2, 4, 11), (6, 2, 10), (8, 6, 7), (9, 8, 1)]
    for _ in range(n):
        mid, G = {}, []
        def m(i, j):
            k = (min(i, j), max(i, j))
            if k not in mid: mid[k] = len(V); V.append(tuple(unit(np.add(V[i], V[j]))))
            return mid[k]
        for x, y, z in F: q, r, w = m(x, y), m(y, z), m(z, x); G += [(x, q, w), (y, r, q), (z, w, r), (q, r, w)]
        F = G
    return np.array(V), F


def field_stone(a, size, seed, cuts=15):
    """single limestone: a sphere cut by random planes with worn edges, a quarter of it in the ground, dusty towards the soil"""
    V, F = ico(2 - a.L); g = np.random.default_rng(seed); n = unit(g.normal(size=(cuts, 3))); d = g.uniform(.60, .96, cuts); R = np.array(size) / 2; r = d / np.maximum(V @ n.T, .05); k = 14.0; r = -np.log(np.exp(-k * r).sum(1) + math.exp(-k * 1.15)) / k; w = V * 3.1 + g.uniform(0, 9, 3)
    r = r * (1 + .035 * np.sin(w[:, 0] * 2.3) * np.cos(w[:, 1] * 2.9) + .025 * np.sin(w[:, 2] * 5.1 + w[:, 0] * 3.7)); P = V * r[:, None]; P = (P - (P.max(0) + P.min(0)) / 2) / np.ptp(P, axis=0) * size; P[:, 2] += R[2] * .34; F = [f for f in F if P[list(f), 2].max() > -.012]; T = []
    for f in F: q = np.clip(P[list(f), 2] / (R[2] * 1.5), 0, 1); c = .60 + .10 * np.sin(w[list(f), 0] * 1.7 + w[list(f), 1]) + .08 * q; dust = np.clip(1 - q * 2.6, 0, 1); T += [np.array([c_, c_ * .955, c_ * .86]) * (1 - e * np.array([.26, .33, .44])) for c_, e in zip(c, dust)]
    a.add(P, F, "street_rock", angle=30, tint=np.array(T))


for k, (nm, size, seed, en, he) in enumerate((("stone_a", (.25, .20, .16), 11, "Field stone, 0.25 m", "אבן שדה, 0.25 מ'"), ("stone_b", (.45, .34, .17), 23, "Flat field stone, 0.45 m", "אבן שדה שטוחה, 0.45 מ'"), ("stone_c", (.80, .66, .56), 37, "Limestone boulder, 0.8 m", "סלע גיר, 0.8 מ'"))):
    asset(nm, en, he, of="stone", ao=dict(dist=.12))(lambda a, size=size, seed=seed: field_stone(a, size, seed))


def shaft(a, d, h):
    s = a.q(36, 16, 10); r = d / 2 - .05; a.lathe([(r, -.1 if a.L < 2 else 0), (r, h - .25)], ST, seg=s, tint="#d5d2c9")
    if a.L == 0: [a.lathe([(r + .0005, z), (r - .004, z + .004), (r - .004, z + .010), (r + .0005, z + .014)], "street_cable", seg=s) for z in np.arange(.5, h - .3, .5)]
    C = circle(d / 2, s); hole = circle(.30, a.q(24, 10), (.0, .28 if d > 1.4 else .18)); a.slab(C, [(.008, h - .25), (0, h - .242), (0, h - .015), (.015, h)] if a.L == 0 else [(0, h - .25), (0, h)], ST, tint="#dedbd3", holes=[(hole, .24, .01 if a.L == 0 else 0)] if a.L < 2 else (), hm="street_cable")
    if a.L == 0: [a.tube([(q - .06, -d / 2 + .16, h - .005), (q - .06, -d / 2 + .16, h + .05), (q + .06, -d / 2 + .16, h + .05), (q + .06, -d / 2 + .16, h - .005)], .008, "yard_rust", 6, bend=.02, tint="#6b3f28") for q in (-.3, .3)]


asset("manhole_shaft", "Raised round concrete shaft, 1.9 m", "שוחת ביקורת מוגבהת, 1.9 מ'", size_nominal=[1.6, 1.6, 1.9])(lambda a: shaft(a, 1.6, 1.9))
asset("manhole_shaft_low", "Raised round concrete shaft, 1.1 m", "שוחת ביקורת מוגבהת, 1.1 מ'", of="manhole_shaft", size_nominal=[1.3, 1.3, 1.1])(lambda a: shaft(a, 1.3, 1.1))


def sheets(a, W, L, h, n, seed, crumple=.0):
    """bent corrugated sheets lying on the ground; the length runs along y"""
    g = np.random.default_rng(seed)
    for k in range(n if a.L < 2 else min(n, 2)):
        w, l = min(W, .95), min(L * g.uniform(.45, .62), 4.2); y0 = -L / 2 + (L - l) * (k / max(n - 1, 1)); x0 = -W / 2 + (W - w) * g.random(); tw = g.uniform(-6, 6); p = g.uniform(.4, .9); lift = h * g.uniform(.45, 1.0); c = ("#dfe0dc", "#c6c9c8", "#e9e7e0", "#b8bcbd")[k % 4]; waves = 9; nx = a.q(waves * 4, waves * 2, 2); ny = a.q(12, 5, 3)
        def P(u, v): z = .02 + .02 * k + lift * (v - p) ** 2 * (1.4 if k % 2 else -.0) * (1 + crumple * sin(5 * u + 7 * v)) + crumple * h * .8 * abs(sin(3.3 * v + 2 * u + k)) + .018 * (.5 + .5 * sin(u * waves * tau)) * (a.L < 2) + lift * .35 * v * (k % 3 == 1) * (u - .2); return ((u - .5) * w, v * l, max(z, .012))
        with a.at((x0 + w / 2, y0, 0), rz=tw): a.grid(np.array([[P(u, v) for v in np.linspace(0, 1, ny + 1)] for u in np.linspace(0, 1, nx + 1)]), "yard_sheet", thick=.008, tint=c, angle=50)


asset("sheets_fallen", "Fallen corrugated sheets, 7.3 m", "לוחות פח גלי שנפלו, 7.3 מ'", size_nominal=[1.0, 7.3, .3])(lambda a: sheets(a, 1.1, 7.3, .3, 3, 3))
asset("sheets_fallen_short", "Fallen corrugated sheets, 4.1 m", "לוחות פח גלי שנפלו, 4.1 מ'", of="sheets_fallen", size_nominal=[1.0, 4.1, .3])(lambda a: sheets(a, 1.2, 4.1, .28, 2, 5))
asset("sheets_fallen_crumpled", "Crumpled corrugated sheets", "לוחות פח גלי מעוכים", of="sheets_fallen", size_nominal=[1.2, 2.6, .55])(lambda a: sheets(a, 1.2, 2.6, .55, 3, 9, .9))


@asset("roundabout_island", "Roundabout island with dry grass, 13 m", "אי תנועה במעגל, 13 מ'", size_nominal=[13, 13, .4])
def roundabout_island(a):
    R, h = 6.5, .4; s = a.q(64, 32, 16); a.lathe([(R, 0), (R, .13), (R - .02, .15), (R - .25, .15)] if a.L < 2 else [(R, 0), (R, .15), (R - .25, .15)], CONC, seg=s); n = a.q(8, 4, 1); g = np.random.default_rng(4)
    P = [(R - .25, .14)] + [((R - .25) * (1 - k / n), .14 + (h - .14) * sin(pi / 2 * k / n)) for k in range(1, n + 1)]; a.lathe(P, "grass_dry", seg=s, angle=180)
    if a.L < 2: [rock(a, (4.3 * cos(w) * q, 4.3 * sin(w) * q, .22 + .15 * (1 - q)), z, seed=i, tint=(.95, .92, .85)) for i, (w, q, z) in enumerate(zip(g.uniform(0, tau, 14), g.uniform(.2, 1, 14), g.uniform(.15, .4, 14)))]


# ------------------------------------------------------------------ railway, stadium
@asset("rail_signal", "Railway signal, 8 m", "רמזור רכבת, 8 מ'", h=8.0)
def rail_signal(a):
    from street_signals import visor
    h = 8.0; footing(a, .7, .10); z = flange(a, .08, GR, .42, .10, .02, .12); a.lathe([(.08, z), (.07, h - .05), (0, h - .04)] if a.L < 2 else [(0, 0), (.08, 0), (.07, h), (0, h)], GR, seg=a.q(18, 8, 4), angle=50)
    with a.face((0, .13, h - .75), "+y"):
        o = rrect(.62, 1.35, .30, a.q(8, 3, 1)); a.slab(o, [(0, 0), (0, .012)], BK); a.slab(rrect(.34, .86, .04 if a.L == 0 else 0, 2), [(0, .012), (0, .15), (.008, .16)] if a.L == 0 else [(0, .012), (0, .16)], BK)
        for i, m in enumerate(("signal_green_off", "signal_red")): y = (i - .5) * .40; a.flat(circle(.10, a.q(20, 10, 6), (0, y)), m, .1615); visor(a, .16, y, .115, .26)
    if a.L < 2:
        hx(a, (0, .09, h - .80), (.10, .10, .10), None, GR); xs = (-.20, .20); [a.tube([(x, -.22, .25), (x, -.22, h - .3)], .018, GV, a.q(6, 3)) for x in xs]; [a.tube([(xs[0], -.22, z), (xs[1], -.22, z)], .011, GV, a.q(5, 3)) for z in np.arange(.5, h - .3, a.q(.30, .9))]; [a.tube([(x, -.22, z), (0, -.05, z)], .012, GV, a.q(5, 3)) for x in xs for z in (1.5, 4.0, 6.5)]
        if a.L == 0: [a.tube([(-.38 * cos(t) if True else 0, -.22 - .55 * sin(t), z) for t in np.linspace(0.05, pi - .05, 9)], .008, GV, 4) for z in np.arange(2.4, h - .2, .9)]; hx(a, (0, -.42, h - 1.75), (.80, .60, .03), None, GV)


@asset("rail_gantry", "Overhead line gantry, 18.4 m", "פורטל קטנרי, 18.4 מ'", size_nominal=[18.4, .6, 7.0])
def rail_gantry(a):
    W, h = 18.4, 7.0
    for s in (-1, 1): lattice(a, (s * (W / 2 - .3), 0, 0), (s * (W / 2 - .3), 0, h), .45, GV, a.q(12, 5, 1), .03, (0, 1, 0)); a.slab(rrect(1.0, 1.0, .03, 1, (s * (W / 2 - .3), 0)), [(0, -.2), (0, .15)], CONC, caps=(False, True)) if a.L < 2 else None
    lattice(a, (-W / 2, 0, h - .35), (W / 2, 0, h - .35), .45, GV, a.q(26, 12, 1), .032, (0, 0, 1), d=.6)
    if a.L < 2:
        for x in (-5.0, 0, 5.0): a.tube([(x, 0, h - .65), (x, 0, h - 1.7)], .035, GV, a.q(8, 4)); insulator(a, (x, 0, h - 1.95), .26, .07); a.tube([(x, 0, h - 1.75), (x + .9, 0, h - 1.55)], .02, GV, a.q(6, 3))


def stadium(a, h, W, H, rows, cols, blue="#1c4fa0"):
    """tapered tube with a shield-shaped lamp head, tilted towards the pitch (+y)"""
    z = h - H * .72; a.lathe([(.55, 0), (.55, .5), (.45, .55), (.44, 1.0), (.22, z + 1.0), (0, z + 1.0)] if a.L < 2 else [(0, 0), (.45, 0), (.22, z + 1), (0, z + 1)], PT, seg=a.q(24, 10, 5), tint="#ecece8", angle=50)
    with a.at((0, .32, z + H * .30), rx=-14):
        s = [(-W / 2, H * .30), (-W * .46, -H * .10), (-W * .30, -H * .42), (0, -H * .56), (W * .30, -H * .42), (W * .46, -H * .10), (W / 2, H * .30), (W * .25, H * .42), (0, H * .46), (-W * .25, H * .42)]
        with a.face((0, 0, 0), "+y"): a.slab(np.array(s) if a.L < 2 else np.array([s[i] for i in (0, 2, 3, 4, 6, 8)]), [(0, -.10), (0, .10)], PT, tint=blue)
        rz = lambda r: H * .16 - r * H * .155
        for r in range(rows if a.L < 2 else 0):
            w = W * (.88 - .10 * r ** 1.35 / 1.2); hx(a, (0, .32, rz(r) - .16), (w, .08, .08), None, GV); n = max(2, round(cols * w / W))
            for x in np.linspace(-w / 2 + .3, w / 2 - .3, n):
                with a.at((x, .42, rz(r)), rx=-28): a.cyl((0, 0, 0), .20, .22, GR, seg=a.q(12, 6), r2=.27, axis="y", caps=(True, False)); a.lathe([(.265, 0), (0, 0)][::-1] if False else [(.265, 0), (0, .02)], "alu_silver", seg=a.q(12, 6), c=(0, .215, 0), axis="y")
        if a.L == 2: a.box((0, .32, -H * .38), (W * .7, .35, H * .55), GR, r=0)
        if a.L < 2: [a.tube([(x, -.12, -H * .35), (x, -.12, H * .40)], .06, GV, a.q(8, 4)) for x in (-W * .22, W * .22)]
    if a.L == 0: [a.lathe([(lerp(.44, .22, q) + .001, 1 + q * z), (lerp(.44, .22, q) + .03, 1 + q * z), (lerp(.44, .22, q) + .03, 1 + q * z + .05), (lerp(.44, .22, q) + .001, 1 + q * z + .05)], PT, seg=24, tint="#d9d9d5") for q in (.33, .66)]; hx(a, (0, .46, .95), (.34, .06, .9), "#d9d9d5")


asset("stadium_mast", "Stadium floodlight mast, 43.5 m", "עמוד תאורת אצטדיון, 43.5 מ'", h=43.5, budget=7000)(lambda a: stadium(a, 43.5, 5.0, 6.0, 5, 9))
asset("stadium_mast_26", "Training ground floodlight mast, 26.4 m", "עמוד תאורה מגרש אימונים, 26.4 מ'", of="stadium_mast", h=26.4)(lambda a: stadium(a, 26.4, 3.4, 2.6, 2, 6))


# ------------------------------------------------------------------ old graves
LIME, EARTH, DARK = "#e9e6de", "#b79f82", "#5d5a55"


def grave_white_(a, k):
    W, L, h = 1.1, 2.1, .55; g = np.random.default_rng(k + 3); t = "#e4e0d6" if k != 1 else "#ece9e2"; q = lambda c, s, r=.02, tt=t: a.box(c, s, ST, r=r if a.L == 0 else 0, k=0, tint=tt)
    if a.L < 2: q((0, 0, -.05), (W + .12, L + .12, .10), .015, "#cfcabd")
    q((0, 0, .02), (W, L, .23))
    if k == 0: q((0, 0, .25), (W * .62, L * .72, .10)); q((0, 0, .35), (W * .40, L * .56, .10))
    if k == 1: [a.slab(rrect(.42, .10, 0, 0, (0, s * (L / 2 - .14))), [(0, .24), (0, .62 if s > 0 else .52)], ST, tint=t) if a.L else a.slab(np.array([(-.21, 0), (.21, 0), (.21, .28), (.12, .36), (0, .39), (-.12, .36), (-.21, .28)]) @ np.eye(2) if False else rrect(.42, .10, .02, 2, (0, s * (L / 2 - .14))), [(0, .24), (0, .55 if s > 0 else .46), (.03, .60 if s > 0 else .50)], ST, tint=t) for s in (-1, 1)]
    if k == 2: q((0, 0, .25), (W * .80, L * .80, .13)); q((0, L * .36, .38), (W * .5, .14, .30))


for k, s in enumerate(("", "_b", "_c")): asset(f"grave_white{s}", f"Old grave, limewashed, type {k + 1}", f"קבר ישן מסויד, סוג {k + 1}", of="grave_white", size_nominal=[1.1, 2.1, .55])(lambda a, k=k: grave_white_(a, k))


def grave_ring_(a, k):
    g = np.random.default_rng(k + 21); n = 16 - 2 * k; W, L = .9, 1.9
    with a.at((0, 0, -.05)): a.lathe([(.46, .03), (.36, .10), (0, .13)], "soil_dry", seg=a.q(16, 10, 8), tint="#d9c6ab", angle=180) if False else a.add(np.r_[[(.44 * cos(t) * W / .9, .94 * sin(t), .04) for t in np.arange(12) * tau / 12], [(0, 0, .13)]], [(i, (i + 1) % 12, 12) for i in range(12)], "soil_dry", tint=srgb("#d9c6ab"), angle=180)
    for i in range(n if a.L < 2 else 8): w = tau * (i + g.uniform(-.2, .2)) / (n if a.L < 2 else 8); s = g.uniform(.10, .18) * (1 if a.L < 2 else 1.5); c = g.uniform(.62, .85); rock(a, (.42 * cos(w), .92 * sin(w), .05), s, "street_stone", (c, c * .95, c * .84), 100 * k + i, a.q(11, 7, 5))


for k, s in enumerate(("", "_b")): asset(f"grave_ring{s}", f"Old grave, ring of field stones {k + 1}", f"קבר ישן, מעגל אבנים {k + 1}", of="grave_ring", size_nominal=[.9, 1.9, .25])(lambda a, k=k: grave_ring_(a, k))


def grave_plot_(a, W, L, n):
    o, i = rrect(W, L, .03 if a.L == 0 else 0, 1), rrect(W - .44, L - .44, 0); a.slab(o, [(0, -.05 if a.L < 2 else 0), (0, .48), (.02, .5)] if a.L == 0 else [(0, 0), (0, .5)], ST, tint=LIME, holes=[(i, .44, .01 if a.L == 0 else 0)]); a.flat(rrect(W - .44, L - .44, 0), "soil_dry", .0605 if a.L < 2 else .061, tint="#d9c6ab")
    w = (W - .5) / n
    for k in range(n):
        x = (k - (n - 1) / 2) * w; a.box((x, 0, .06), (w * .62, L - .95, .22), ST, r=.02 if a.L == 0 else 0, tint=LIME)
        if a.L < 2: a.box((x, L / 2 - .60, .28), (w * .44, .12, .28), ST, r=.02 if a.L == 0 else 0, tint="#dcd8cc")


asset("grave_plot", "Walled plot with two graves", "חלקה מגודרת, שני קברים", size_nominal=[2.5, 3.3, .6])(lambda a: grave_plot_(a, 2.5, 3.3, 2))
asset("grave_plot_large", "Walled plot with three graves", "חלקה מגודרת, שלושה קברים", of="grave_plot", size_nominal=[3.6, 4.1, .6])(lambda a: grave_plot_(a, 3.6, 4.1, 3))


@asset("grave_dark", "Weathered dark platform grave", "במת קבר כהה", size_nominal=[2.0, 2.5, .5])
def grave_dark(a):
    a.box((0, 0, -.05 if a.L < 2 else 0), (2.0, 2.5, .35), ST, r=.03 if a.L == 0 else 0, tint=DARK); a.box((0, 0, .28), (1.6, 2.1, .12), ST, r=.02 if a.L == 0 else 0, tint="#6b675f"); a.box((0, .72, .40), (.9, .16, .12), ST, r=.02 if a.L == 0 else 0, tint=DARK)


if __name__ == "__main__": run()
