"""Street lamps of the junction: double and single LED lamps on dark bronze poles, garden lamps, tall poles, disc lamps.
Run: python3 street_lamps.py [name ...]. The LED modules use the material street_led (channel street): the renderer sums them up into the light of the lamp."""
from street_parts import *

BZ, GR, GV = "street_bronze", "street_grey", "street_galv"


def led_head(a, L=.70, W=.32, H=.075, m=GR, lens="street_led"):
    """flat rectangular LED luminaire: starts at y = 0 (spigot side), points to +y; z = 0 is the axis of the arm. Gear box behind, LED part in front, cooling fins on top"""
    y1 = L * .42; led = [(L * .5 + .012, L - .035)]
    if a.L == 2:
        a.box((0, L / 2, -H * .55), (W, L, H), m, r=0); a.brick((-W / 2 + .03, y1, -H * .55 - .004), (W / 2 - .03, L - .03, -H * .55), bottom=lens); return
    if a.L == 1:
        a.slab(rrect(W, L, .03, 1, (0, L / 2)), [(.012, -H * .55), (0, -H * .4), (0, H * .25), (.02, H * .45)], m); a.brick((-W / 2 + .035, y1 + .03, -H * .55 - .003), (W / 2 - .035, L - .035, -H * .55), bottom=lens); a.tube([(0, -.09, 0), (0, .02, 0)], .034, m, 6); return
    # gear box
    a.slab(rrect(W * .94, y1 - .004, (.02, .02, .05, .05), 3, (0, (y1 - .004) / 2)), [(.014, -H * .52), (0, -H * .36), (0, H * .22), (.010, H * .42), (.045, H * .52)], m, angle=30)
    a.slab(rrect(W * .86, .03, 0, 1, (0, y1)), [(0, -H * .38), (0, H * .3)], "street_cable", caps=(False, True))                              # dark joint between the two parts
    # LED part, built upside down so that the pocket of the lens can be cut into its lower face
    o = rrect(W, L - y1 - .004, (.045, .045, .015, .015), 3, (0, (L + y1) / 2 + .002)); ring = o * [1, -1]
    with a.at(rx=180):
        ring = o * [1, -1]; pk = rrect(W - .058, L - y1 - .058, .012, 2, (0, -((L + y1) / 2 + .002)))
        a.slab(ring, [(.05, -H * .50), (.012, -H * .42), (0, -H * .24), (0, H * .42), (.008, H * .56)], m, holes=[(pk, .010, .002)], hm="street_black", angle=30)
        n = 2; w = (W - .058 - .012) / n
        for i in range(n): optics(a, w - .012, L - y1 - .078, 3, max(4, round((L - y1 - .078) / .042)), lens, H * .56 - .0085, c=((i - (n - 1) / 2) * w, -((L + y1) / 2 + .002)))
    for i in range(7):                                                                                                                        # cooling fins
        x = (i - 3) * W * .115; a.box((x, (L + y1) / 2 - .01, H * .46), (.005, L - y1 - .15, .016), m, r=0)
    a.lathe([(0, 0), (.038, 0), (.038, .006), (.034, .012), (.034, .042), (.030, .048), (0, .050)], "street_black", seg=14, c=(0, y1 * .5, H * .5))                                 # photocell
    # spigot clamp
    a.cyl((0, -.115, 0), .041, .135, m, seg=16, ch=.006, axis="y")
    for s in (-1, 1): a.cyl((s * .022, -.075, -.05), .007, .016, GV, seg=6, ch=.001); a.cyl((s * .022, -.035, -.05), .007, .016, GV, seg=6, ch=.001)


def swan(a, h, zt, R, r0=.043, r1=.030, single=False, L=.70, m=BZ):
    """swan-neck arm in the local yz plane to +y; ends in the LED head whose tip reaches R"""
    y = R - L; dz = h - zt; tilt = 5.0; e = np.array([0, y - .02, h - .045]); d = np.array([0, cos(rad(tilt)), sin(rad(tilt))]); s = .0 if single else .052
    p = bez((0, s, zt - (0 if single else .16)), (0, s + (0 if single else .10), zt + dz * .60), e - d * (y * .62), e, a.q(14, 6, 4 if single else 3)); k = np.linspace(0, 1, len(p)) ** .8
    if a.L == 0: p = np.r_[p, [e + d * .035]]; k = np.r_[k, 1]
    a.tube(p, 1.0, m, a.q(12, 6, 3), scale=lerp(r0, r1, k), up=(1, 0, 0), caps=(a.L == 2 or not single, True))
    with a.at(e + d * a.q(.075, .06, .0), rx=tilt): led_head(a, L)


def bronze_mast(a, zt, r0=.10, r1=.05, foot=.5, cap=True):
    """tapered round steel mast on a flange with a service door"""
    footing(a, foot); z = flange(a, r0, BZ, .36); r = lambda q: lerp(r0, r1, q / zt)
    a.lathe([(r(z), z), (r(1.4), 1.4), (r(zt), zt), (r(zt) - .006, zt + .006), (0, zt + .010)] if a.L == 0 else [(r0, z), (r1, zt), (0, zt + .01)] if a.L == 1 else [(0, 0), (r0, 0), (r1, zt), (0, zt)], BZ, seg=a.q(20, 9, 5), angle=50)
    hatch(a, r(.55), .55, .95, BZ, r1=r(.95))
    if a.L == 0: a.lathe([(r(2.6) + .001, 2.6), (r(2.6) + .0035, 2.602), (r(2.6) + .0035, 2.618), (r(2.6) + .001, 2.62)], GV, seg=20)          # band with the pole number
    if a.L == 0:
        with a.at((0, r(2.7) + .001, 2.70)):
            a.box((0, .001, 0), (.055, .002, .085), "street_sign_yellow", r=0)


def double(a, h, R, zt=None):
    zt = zt or h - 2.0; bronze_mast(a, zt)
    if a.L < 2: a.lathe([(.0505, zt - .22), (.064, zt - .215), (.064, zt - .02), (.056, zt - .008), (.045, zt - .004)] if a.L == 0 else [(.05, zt - .2), (.063, zt - .2), (.063, zt - .01), (.04, zt)], BZ, seg=a.q(20, 9))   # sleeve of the arms
    for k in (0, 180):
        with a.at(rz=k): swan(a, h, zt, R)


def single(a, h, R, zt=None):
    zt = zt or h - 2.0; bronze_mast(a, zt, cap=False)
    if a.L < 2: a.lathe([(.0505, zt - .25), (.060, zt - .245), (.060, zt + .03), (.050, zt + .036)] if a.L == 0 else [(.05, zt - .24), (.06, zt - .24), (.06, zt + .03), (.045, zt + .03)], BZ, seg=a.q(20, 9))
    swan(a, h, zt, R, r0=.050, r1=.030, single=True)


@asset("lamp_double", "Street lamp, two arms, 10.5 m", "עמוד תאורה דו-זרועי, 10.5 מ'", h=10.5, arm=2.2)
def lamp_double(a): double(a, 10.5, 2.2)


@asset("lamp_double_8", "Street lamp, two arms, 8.4 m", "עמוד תאורה דו-זרועי, 8.4 מ'", of="lamp_double", h=8.4, arm=1.6)
def lamp_double_8(a): double(a, 8.4, 1.6, 6.8)


@asset("lamp_single", "Street lamp, one arm, 10.5 m", "עמוד תאורה חד-זרועי, 10.5 מ'", h=10.5, arm=2.2)
def lamp_single(a): single(a, 10.5, 2.2)


@asset("lamp_single_8", "Street lamp, one arm, 8 m", "עמוד תאורה חד-זרועי, 8 מ'", of="lamp_single", h=8.0, arm=2.2)
def lamp_single_8(a): single(a, 8.0, 2.2, 6.1)


@asset("lamp_post", "Garden lamp, 4.5 m", "פנס גן, 4.5 מ'", h=4.5)
def lamp_post(a):
    h = 4.5; D = "street_dark"; footing(a, .4, .04)
    z = flange(a, .055, D, .24, .04, .014, .08)
    a.lathe([(.055, z), (.055, 1.05), (.049, 1.09), (.038, 1.12), (.030, h - .22)] if a.L < 2 else [(0, 0), (.055, 0), (.03, h - .15), (0, h - .15)], D, seg=a.q(16, 8, 4), angle=50)
    hatch(a, .055, .45, .75, D, 70)
    if a.L == 0: a.lathe([(.0555, 1.0), (.061, 1.004), (.061, 1.03), (.0555, 1.036)], D, seg=16)
    # round flat head: stem cone, dished canopy, opal ring underneath
    if a.L == 2:
        a.lathe([(0, h - .10), (.225, h - .10), (.225, h - .04), (0, h)], D, seg=8); a.lathe([(.19, h - .106), (0, h - .106)], "street_led_soft", seg=8, flip=True); return
    s = a.q(28, 12); a.lathe([(.030, h - .24), (.052, h - .225), (.052, h - .16), (.075, h - .115)] if a.L == 0 else [(.03, h - .24), (.06, h - .11)], D, seg=a.q(16, 8))
    a.lathe([(.06, h - .105), (.205, h - .105), (.212, h - .112), (.222, h - .110), (.225, h - .100), (.225, h - .072), (.218, h - .060), (.12, h - .022), (.05, h - .006), (0, h)] if a.L == 0 else [(.06, h - .105), (.225, h - .11), (.225, h - .07), (0, h)], D, seg=s, angle=35)
    a.lathe([(.078, h - .1125), (.202, h - .1125)] if a.L else [(.080, h - .109), (.084, h - .1125), (.196, h - .1125), (.200, h - .109)], "street_led_soft", seg=s)


@asset("lamp_post_tall", "Galvanised lighting pole, 11 m", "עמוד תאורה מגולוון, 11 מ'", of="lamp_post", h=11.0)
def lamp_post_tall(a):
    h = 11.0; footing(a, .5); z = flange(a, .085, GV, .34); r = lambda q: lerp(.085, .04, q / h)
    a.lathe([(r(z), z), (r(5.4), 5.4), (r(5.4) - .001, 5.402), (r(h - .15), h - .15), (0, h - .15)] if a.L < 2 else [(0, 0), (.085, 0), (.04, h - .1), (0, h - .1)], GV, seg=a.q(18, 9, 5), angle=50); hatch(a, r(.55), .55, .95, GV, r1=r(.95))
    if a.L == 0: a.lathe([(r(5.4) + .0005, 5.36), (r(5.4) + .006, 5.363), (r(5.4) + .006, 5.40), (r(5.4) - .002, 5.405)], GV, seg=18)
    if a.L < 2: a.lathe([(.041, h - .34), (.05, h - .335), (.05, h - .10), (0, h - .09)], GR, seg=a.q(16, 8))
    with a.at((0, a.q(.12, .10, 0), h - .12), rx=4): led_head(a, .56, .28, .07)


@asset("lamp_disc", "Street lamp with round LED head, 8.7 m", "עמוד תאורה עם ראש עגול, 8.7 מ'", h=8.7, arm=1.6)
def lamp_disc(a):
    h, R = 8.7, 1.6; zt = h - .02; footing(a, .5); z = flange(a, .07, GV, .32); r = lambda q: lerp(.070, .045, q / h)
    a.lathe([(r(z), z), (r(zt), zt), (r(zt) - .004, zt + .004), (0, zt + .008)] if a.L < 2 else [(0, 0), (.07, 0), (.045, zt), (0, zt)], GV, seg=a.q(18, 9, 5), angle=50); hatch(a, r(.55), .55, .95, GV, r1=r(.95))
    if a.L < 2: a.lathe([(.046, h - .42), (.057, h - .415), (.057, h - .10), (.047, h - .095)] if a.L == 0 else [(.046, h - .4), (.057, h - .4), (.057, h - .1), (.045, h - .1)], GV, seg=a.q(18, 9))
    p = bez((0, .03, h - .26), (0, .25, h - .21), (0, .6, h - .15), (0, R - .36, h - .13), a.q(6, 2, 1)); a.tube(p, .024, GV, a.q(12, 6, 3), up=(1, 0, 0))
    c = (0, R - .275, h - .12); s = a.q(32, 14, 8)
    with a.at(c, rx=3):
        if a.L == 2: a.lathe([(0, -.05), (.275, -.05), (.275, .02), (0, .05)], GR, seg=s); a.lathe([(.162, -.055), (0, -.055)], "street_led", seg=s, flip=True); return                            # as much glowing area as the 61 optics of the finest level: phones take the light of the lamp from the coarser ones
        a.lathe([(.225, -.045), (.262, -.052), (.272, -.046), (.275, -.034), (.275, -.004), (.262, .016), (.16, .034), (.10, .040), (0, .042)] if a.L == 0 else [(.225, -.05), (.275, -.045), (.275, 0), (.15, .035), (0, .042)], GR, seg=s)
        if a.L: a.lathe([(0, -.047), (.1565, -.047)], "street_led", seg=s); a.lathe([(.1565, -.047), (.235, -.047)], "street_black", seg=s)
        else:
            a.lathe([(0, -.044), (.238, -.044)], "street_black", seg=s)
            for k, (rr, n) in enumerate(((0, 1), (.052, 6), (.104, 12), (.156, 18), (.200, 24))):                      # rings of single optics on a dark plate
                for i in range(n): w = tau * i / n; a.lathe([(0, -.0505), (.016, -.0475), (.0205, -.0445)], "street_led", seg=6, c=(rr * cos(w), rr * sin(w), 0))
        if a.L == 0:
            for k in range(12):
                with a.at(rz=15 + k * 30): a.box((0, .165, .026), (.005, .13, .018), GR, r=0)
            a.cyl((0, -.36, -.004), .034, .13, GR, seg=14, ch=.005, axis="y")


if __name__ == "__main__": run()
