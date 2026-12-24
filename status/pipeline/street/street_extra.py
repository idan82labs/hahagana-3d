"""Modules for the pavement that are not single objects of the survey: pedestrian railings, bollards, bike rack, covers, gratings, hoarding, chain link fence.
Modules of a row are centred on x = 0, run along x and carry the post at their left end (x = -length / 2); *_end is the closing post.
Run: python3 street_extra.py [name ...]"""
from street_parts import *

GV, DK, BK, PT, IR = "street_galv", "street_dark", "street_black", "street_paint", "street_iron"


def rail_post(a, x, h, m, tint):
    if a.L == 0: a.box((x, 0, -.06), (.05, .05, h + .06), m, r=.004, tint=tint); a.box((x, 0, 0), (.13, .13, .010), m, r=.002, tint=tint); [bolt(a, (x + p * .045, q * .045, .010), .006, .016) for p in (-1, 1) for q in (-1, 1)]; a.box((x, 0, h), (.056, .056, .012), m, r=.003, tint=tint)
    else: a.brick((x - .025, -.025, 0), (x + .025, .025, h), all=(m, tint))


def railing(a, m, tint, L=2.0, h=1.10):
    """picket railing: flat steel top rail, lower rail, round pickets"""
    rail_post(a, -L / 2, h, m, tint)
    for z, d in ((h - .055, .040), (.115, .030)):
        if a.L == 0: a.box((.0, 0, z), (L - .05, .040, d), m, r=.005, tint=tint)
        else: a.brick((-L / 2 + .02, -.02, z), (L / 2, .02, z + d), front=(m, tint), back=(m, tint), top=(m, tint), bottom=(m, tint) if a.L == 1 else None)
    n = a.q(17, 17, 9); r = a.q(.008, .008, .013)
    for i in range(n): x = -L / 2 + L * (i + 1) / (n + 1); a.cyl((x, 0, .14), r, h - .19, m, seg=a.q(8, 4, 3), caps=(False, False), tint=tint)


for nm, m, t, en, he in (("ped_railing", PT, "#d5d7d6", "light grey", "אפור בהיר"), ("ped_railing_dark", DK, None, "anthracite", "אנתרציט")):
    asset(nm, f"Pedestrian railing module, 2 m, {en}", f"מעקה בטיחות להולכי רגל, 2 מ', {he}", of="ped_railing", module=2.0)(lambda a, m=m, t=t: railing(a, m, t))
    asset(nm + "_end", f"Closing post of the pedestrian railing, {en}", f"עמוד סיום למעקה, {he}", of="ped_railing", module=0)(lambda a, m=m, t=t: rail_post(a, 0, 1.10, m, t))


@asset("bollard_steel", "Steel bollard, 0.9 m", "עמודון פלדה, 0.9 מ'")
def bollard_steel(a):
    r, h = .057, .90
    if a.L == 0: a.lathe([(r + .055, 0), (r + .052, .008), (r + .003, .010)], GV, seg=28); [bolt(a, ((r + .030) * cos(w), (r + .030) * sin(w), .009), .006, .016) for w in np.arange(4) * pi / 2 + pi / 4]
    a.lathe([(r, -.05 if a.L < 2 else 0), (r, h - .03), (r - .006, h - .012), (r - .022, h - .002), (0, h)] if a.L == 0 else [(r, 0), (r, h - .02), (0, h)], "alu_satin", seg=a.q(28, 12, 6), angle=40)
    if a.L < 2: [a.lathe([(r + .0006, z), (r + .0014, z + .001), (r + .0014, z + .049), (r + .0006, z + .05)], "street_sign_white" if k else "street_sign_red", seg=a.q(28, 12)) for k, z in enumerate((.72, .78))]


@asset("bollard_concrete", "Concrete bollard, 0.6 m", "עמודון בטון, 0.6 מ'")
def bollard_concrete(a):
    r, h = .20, .60; C = "planter_concrete" if "planter_concrete" in MATS else CONC
    a.lathe([(r, -.05), (r, .03), (r - .008, .038), (r - .008, .050), (r, .058), (r - .015, h - .16), (r - .030, h - .155), (r - .030, h - .130), (r - .016, h - .125), (r - .020, h - .035), (r - .035, h - .012), (r - .065, h - .003), (0, h)] if a.L == 0 else [(r, 0), (r - .02, h - .02), (0, h)], C, seg=a.q(36, 14, 7), angle=35)


@asset("bike_rack", "Bicycle rack with five hoops, 3.2 m", "מתקן לאופניים, חמש קשתות, 3.2 מ'", budget=6000)
def bike_rack(a):
    for y in (-.33, .33): a.box((0, y, .0), (3.2, .06, .03), GV, r=.003 if a.L == 0 else 0) if a.L < 2 else a.brick((-1.6, y - .03, 0), (1.6, y + .03, .03), top=GV, front=GV if y > 0 else None, back=GV if y < 0 else None)
    if a.L == 0: [bolt(a, (x, y, .03), .006, .016) for x in (-1.5, 1.5) for y in (-.33, .33)]
    for i in range(5):
        x = (i - 2) * .72; a.tube([(x, -.33, .02), (x, -.33, .80), (x, .33, .80), (x, .33, .02)], .024, "alu_satin", a.q(12, 6, 3), bend=.16 if a.L < 2 else 0, bseg=a.q(6, 3), up=(1, 0, 0), caps=(False, False))
        if a.L < 2: a.tube([(x, -.33, .40), (x, .33, .40)], .014, "alu_satin", a.q(8, 4), up=(0, 0, 1), caps=(False, False))
        if a.L == 0: [a.lathe([(.046, .03), (.044, .036), (.025, .038)], GV, seg=16, c=(x, y, 0)) for y in (-.33, .33)]


@asset("manhole_round", "Round cast iron manhole cover, 0.66 m", "מכסה ביוב עגול, 0.66 מ'")
def manhole_round(a):
    R = .33; s = a.q(40, 20, 10)
    if a.L == 2: a.lathe([(R + .05, 0), (R + .05, .008), (0, .008)], IR, seg=s, tint="#8c8782"); return
    a.lathe([(R + .055, -.02), (R + .05, .008), (R + .008, .010), (R + .006, .002)], IR, seg=s, tint="#a29c95"); a.lathe([(R + .006, .0025), (R, .0025)][::1], "street_cable", seg=s); a.lathe([(R, .002), (R - .002, .009), (R - .045, .009), (R - .047, .006), (0, .006)], IR, seg=s, tint="#8c8782")
    if a.L == 0:
        for i in range(-5, 6):
            for j in range(-5, 6):
                x, y = i * .052 + (j % 2) * .026, j * .045
                if x * x + y * y < .262 ** 2: a.slab(rrect(.034, .012, 0, 0) @ np.array([[cos(q := (pi / 4 if (i + j) % 2 else -pi / 4)), sin(q)], [-sin(q), cos(q)]]) + (x, y), [(0, .006), (.002, .0092)], IR, caps=(False, True), tint="#a8a29a")
        [a.flat(rrect(.05, .022, .01, 2, (q * .285, 0)), "street_cable", .0094) for q in (-1, 1)]


@asset("manhole_square", "Square manhole cover, 0.6 m", "מכסה שוחה מרובע, 0.6 מ'")
def manhole_square(a):
    W = .60
    if a.L == 2: a.slab(rrect(W + .08, W + .08), [(0, 0), (0, .008)], IR, tint="#8c8782"); return
    o, i = rrect(W + .09, W + .09, .012, a.q(2, 1)), rrect(W + .012, W + .012, .006, 1); a.slab(o, [(0, -.02), (0, .007), (.002, .009)], IR, holes=[(i, .012, 0)], hm="street_cable", tint=dict([(IR, srgb("#a29c95")), ("street_cable", (1, 1, 1))])); a.slab(rrect(W, W, .006, 1), [(0, -.01), (0, .006), (.002, .008)], IR, tint="#8c8782", caps=(False, True))
    if a.L == 0:
        for i in range(9):
            for j in range(9): a.slab(rrect(.040, .011, 0, 0) @ np.array([[cos(q := (pi / 4 if (i + j) % 2 else -pi / 4)), sin(q)], [-sin(q), cos(q)]]) + ((i - 4) * .058, (j - 4) * .058), [(0, .008), (.002, .0110)], IR, caps=(False, True), tint="#a8a29a")


@asset("drain_grating", "Road drain grating, 0.75 x 0.45 m", "סבכת ניקוז, 0.75x0.45 מ'")
def drain_grating(a):
    W, D = .75, .45; o = rrect(W, D, .01, a.q(2, 1, 0))
    if a.L == 2: a.slab(o, [(0, 0), (0, .006)], "street_cable"); return
    a.slab(o, [(0, -.02), (0, .007), (.002, .009)], IR, holes=[(rrect(W - .07, D - .07, 0), .020, 0)], hm="street_cable", tint=dict([(IR, srgb("#9a948d")), ("street_cable", (1, 1, 1))])); n = a.q(13, 7)
    for i in range(n): x = (i - (n - 1) / 2) * (W - .09) / n; a.box((x, 0, -.010), ((W - .09) / n * .52, D - .068, .017), IR, r=.002 if a.L == 0 else 0, tint="#9a948d")
    a.box((0, 0, -.010), (W - .068, .022, .0165), IR, r=0, tint="#9a948d")


def hoarding(a, m, tint, L=2.0, h=2.0):
    """site hoarding: ribbed sheets on galvanised posts with concrete blocks"""
    n = a.q(10, 5, 1); p = L / n; t = .012; X = [-L / 2]; Y = [0.0]
    for i in range(n if a.L < 2 else 0): x = -L / 2 + i * p; X += [x + p * .30, x + p * .42, x + p * .78, x + p * .90]; Y += [0, .032, .032, 0]
    X.append(L / 2); Y.append(0); P = np.array([[(x, .045 + y, z) for z in (.05, h)] for x, y in zip(X, Y)]); a.grid(P, m, thick=t, tint=tint, angle=20, flip=True)
    for x in ((-L / 2 + .02,) if a.L == 2 else (-L / 2 + .02, 0)): a.box((x, -.005, 0 if a.L else -.1), (.05, .05, h + .03 + (0 if a.L else .1)), GV, r=.003 if a.L == 0 else 0)
    if a.L < 2:
        for z in (.45, 1.55): a.box((0, .028, z), (L, .025, .05), GV, r=0)
        a.box((-L / 2 + .02, -.42, 0), (.40, .60, .22), CONC, r=.012 if a.L == 0 else 0); a.tube([(-L / 2 + .02, -.02, 1.45), (-L / 2 + .02, -.52, .20)], .018, GV, a.q(8, 4)); a.brick((-L / 2, .040, h - .002), (L / 2, .085, h + .012), all=(PT, tint) if False else GV)
    if a.L == 0: [a.cyl((x, .056, z), .006, .005, GV, seg=6, axis="y") for x in np.linspace(-L / 2 + .06, L / 2 - .14, 10) for z in (.475, 1.575)]


asset("hoarding_panel", "Site hoarding module, 2 x 2 m, white", "גדר איסכורית לבנה, 2x2 מ'", module=2.0)(lambda a: hoarding(a, PT, "#e6e6e1"))


def chainlink(a, L=2.5, h=2.0):
    """posts and tension wires, mesh of two crossed layers of wire"""
    r = a.q(.0016, .0022, .004); s = a.q(.072, .13, .55); ph = h + .05
    a.cyl((-L / 2, 0, -.05 if a.L < 2 else 0), .024, ph + (.05 if a.L < 2 else 0), GV, seg=a.q(14, 6, 4), caps=(False, True))
    if a.L == 0: a.lathe([(.027, ph - .02), (.027, ph + .004), (0, ph + .012)], BK, seg=14, c=(-L / 2, 0, 0)); a.lathe([(.12, 0), (.10, .012), (.026, .02)], CONC, seg=14, c=(-L / 2, 0, 0))
    for z in (.06, h * .5, h - .01) if a.L < 2 else (h - .01,): a.tube([(-L / 2, .026, z), (L / 2, .026, z)], .0022 if a.L < 2 else .012, GV, 3)
    n = int((L + h) / (s * math.sqrt(2) * .5 * 2)) + 1; d = s * math.sqrt(2)
    for k in range(1, n):
        c = k * d                                                  # x + z = c, clipped to the panel
        for sg, y in ((1, .024), (-1, .028)):
            q = [(max(0, c - h), min(c, h)), (min(c, L), max(0, c - L))]; p = [(x if sg > 0 else L - x, z) for x, z in q]
            if abs(q[0][0] - q[1][0]) > .03: a.tube([(x - L / 2, y, z + .05) if z < h - .06 else (x - L / 2, y, z) for x, z in p], r, GV, 3, caps=(False, False))


asset("chainlink_module", "Chain link fence module, 2.5 x 2 m", "גדר רשת, 2.5x2 מ'", module=2.5)(lambda a: chainlink(a))


if __name__ == "__main__": run()
