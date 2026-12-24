"""Bus shelters, station canopies, pergolas, shade sails, parasols, kiosk, bench and bins. Run: python3 street_shelters.py [name ...]"""
from street_parts import *

GV, DK, BK, PT, WD = "street_galv", "street_dark", "street_black", "street_paint", "wood_ipe"
GL = "glass_balustrade"
WHITE, LIGHT = "#eeece6", "#d4d5d2"


def pane(a, p, u, v, m=GL, edge=True):
    """glass pane as one quad with uv 0..1: corner p, width vector u, height vector v; ground edges as thin strips"""
    p, u, v = (np.asarray(q, float) for q in (p, u, v)); V = np.array([p, p + u, p + u + v, p + v]); a.add(V, [(0, 1, 2, 3)], m, np.array([(0, 0), (1, 0), (1, 1), (0, 1.)]))
    if edge and a.L == 0: [a.tube([q, q + w], .0045, "lobby_glass_edge", 4) for q, w in ((p, u), (p + v, u), (p, v), (p + u, v))]


def bar(a, p, q, w, d, m, up=(0, 0, 1), tint=None):
    """rectangular hollow section from p to q (w across, d along `up`)"""
    s = rrect(w, d, min(w, d) * .10 if a.L == 0 else 0, 1); a.sweep(np.array([p, q], float), s, m, up=up, angle=40, tint=tint)


def bench_slats(a, w, d, z, m=WD, n=3, t=.035):
    """timber seat: slats along x"""
    if a.L == 2: a.box((0, 0, z - t), (w, d, t), m, r=0, grain="x"); return
    n = a.q(n, 1); s = d / n
    for i in range(n): a.box((0, (i - (n - 1) / 2) * s, z - t), (w, s - (.012 if n > 1 else 0), t), m, r=.005 if a.L == 0 else 0, k=0, grain="x")


def timetable(a, w=.70, h=.90):
    """information case in its face frame: frame, white sheet, printed lines"""
    if a.L == 2: a.flat(rrect(w, h, 0), "label_white", .03); a.flat(rrect(w, h, 0), DK, .0, up=False); return
    a.slab(rrect(w, h, .015, a.q(2, 1)), [(0, 0), (0, .032), (.004, .036)], DK, holes=[(rrect(w - .07, h - .07, .004, 1), .010, .0)] if a.L == 0 else (), top=None if a.L == 0 else "label_white", hm="label_white" if a.L == 0 else None)
    if a.L: return
    z = .0268; a.flat(rrect(w - .10, .11, 0, 0, (0, h / 2 - .115)), "street_sign_blue", z); text(a, "לוח זמנים", .075, "street_sign_white", y=h / 2 - .137, z=z + .0006)
    for c in (-1, 0, 1):
        for r in range(9): a.flat(rrect((w - .16) / 3 * (1 if (r * 7 + c * 3) % 4 else .62), .014, 0, 0, (c * (w - .10) / 3, h / 2 - .22 - r * .062)), "street_sign_black" if r % 3 == 0 else PT, z, tint=None if r % 3 == 0 else "#8a8f94")


def stop_flag(a, x, y, h=3.0):
    """bus stop flag on its own post: yellow plate with a bus"""
    from street_signs import bus_icon
    with a.at((x, y, 0)):
        post(a, h, .03, GV, seg=(14, 7, 4), foot=a.L == 0); zc = h - .32
        with a.at((.27, 0, 0)):
            with a.at((0, .008, zc), rx=90): a.slab(rrect(.45, .55, .02, a.q(3, 1, 0)), [(0, 0), (0, .016)], "street_sign_yellow")
            if a.L < 2: [a.box((-.235, 0, zc + q - .015), (.05, .03, .03), GV, r=0) for q in (-.18, .18)]
            for sd, yy in (("+y", .008), ("-y", -.008)):
                with a.face((0, yy, zc), sd):
                    if a.L < 2: bus_icon(a, .26, "street_sign_black", .0008, 0, .08); a.flat(rrect(.36, .15, .01, 1, (0, -.17)), "street_sign_white", .0008)
                    if a.L == 0: [a.flat(rrect(.30 - .1 * (r % 2), .018, 0, 0, (.0, -.13 - r * .04)), "street_sign_black", .0014) for r in range(3)]


def poster(a, w, h, seed=0):
    """backlit advertising case with a printed municipal poster (hills, sun, two lines of text); face frame"""
    a.slab(rrect(w, h, .03, a.q(3, 1, 0)), [(0, 0), (0, .09), (.006, .10)] if a.L == 0 else [(0, 0), (0, .10)], DK, caps=(a.L < 2, True)); z = .1008 if a.L < 2 else .102; W, H = w - .10, h - .10; Q = "street_poster_"; k = W / .9
    ridge = lambda y, amp, f, p, n: np.array([(-W / 2, -H / 2), (W / 2, -H / 2)] + [(x, y + amp * (sin(f * x + p) + .45 * sin(2.3 * f * x + 2 * p))) for x in np.linspace(W / 2, -W / 2, n)]); flat = lambda q, m, d=0.0: a.flat(np.asarray(q), Q + m, z + d)
    flat(rrect(W, H, 0), ("sky", "hill")[seed])
    if a.L == 2: return
    if seed == 0: flat(circle(.17 * k, a.q(24, 10), (.16 * k, -.05 * H)), "sun", .0006); flat(ridge(-.14 * H, .035, 7, .4, a.q(16, 6)), "hill", .0012); flat(ridge(-.27 * H, .045, 5, 2.2, a.q(16, 6)), "dark", .0018)
    else:
        for r, d in ((.24, -30), (.19, 28), (.15, 78)):                         # three leaves on a stem
            t = np.linspace(0, 1, a.q(9, 4)); e = np.r_[np.c_[t, .30 * np.sin(pi * t) ** .8], np.c_[t[::-1][1:-1], -.30 * np.sin(pi * t[::-1][1:-1]) ** .8]] * r * 1.35 * k; w = rad(90 - d); flat(e[::-1] @ np.array([[cos(w), sin(w)], [-sin(w), cos(w)]]) + (0, -.20 * H), "white" if d != 28 else "sun", .0006)
        flat([(-.008, -.40 * H), (.008, -.40 * H), (.008, -.19 * H), (-.008, -.19 * H)], "white", .0006)
    for t, q, y in ((("שומרים", .19, .30), ("על עיר נקייה", .125, .17)), (("מפרידים", .17, .30), ("וממחזרים", .15, .17)))[seed]: text(a, t, q * k, Q + "white", y=y * H, z=z + .0012)


def shelter(a, W, D, h, ad=False, flags=True):
    yb, yf, xe = -D / 2 + .14, D / 2 - .55, W / 2 - .07; t = .08; zr = h - .12; xs = np.linspace(-xe, xe, 4)
    leg = lambda x, y: a.box((x, y, 0), (t, t, zr), DK, r=.004) if a.L == 0 else a.brick((x - t / 2, y - t / 2, 0), (x + t / 2, y + t / 2, zr), left=DK, right=DK, front=DK, back=DK) if a.L == 1 else a.cyl((x, y, 0), t * .62, zr, DK, seg=3, caps=(False, False))
    [leg(x, yb) for x in xs]; [leg(x, yf) for x in (-xe, xe)]
    if a.L == 0:                                                              # foot plates
        for x, y in [(x, yb) for x in xs] + [(-xe, yf), (xe, yf)]: a.box((x, y, 0), (.18, .18, .012), DK, r=.002); [bolt(a, (x + p * .065, y + q * .065, .012), .006, .018) for p in (-1, 1) for q in (-1, 1)]
    if a.L < 2:                                                               # roof frame
        for y in (yb, D / 2 - .10): bar(a, (-W / 2 + .04, y, zr - .05), (W / 2 - .04, y, zr - .05), .06, .10, DK)
        for x in xs: bar(a, (x, -D / 2 + .04, zr - .04), (x, D / 2 - .06, zr - .04), .05, .08, DK)
    # roof: dark edge, white sheet on top, light ceiling
    a.slab(rrect(W, D, .03, a.q(3, 1, 0)), [(.01, zr), (0, zr + .01), (0, h - .006), (.006, h)] if a.L == 0 else [(0, zr), (0, h)], DK, top=DK if a.L == 0 else PT, bottom=PT, tint={PT: srgb(LIGHT) if a.L == 0 else srgb(WHITE), DK: (1, 1, 1)})
    if a.L == 0: a.slab(rrect(W - .10, D - .10, .02, 2), [(0, h - .004), (0, h + .008), (.01, h + .012)], PT, tint=WHITE, caps=(False, True))
    if a.L < 2: a.box((0, .15, zr - .022), (W * .62, .07, .024), DK, r=0); a.flat(rrect(W * .62 - .03, .045, 0, 0, (0, .15)), "street_led_soft", zr - .0232, up=False)
    # glass
    g0, g1 = .20, zr - .16
    for i in range(3):
        x0, x1 = xs[i] + .055, xs[i + 1] - .055; pane(a, (x0, yb, g0), (x1 - x0, 0, 0), (0, 0, g1 - g0))
        if a.L == 0: [a.box((x, yb, z - .02), (.05, .035, .04), GV, r=.002) for x in (x0, x1) for z in (g0 + .2, g1 - .2)]
    if not ad: pane(a, (-xe, yb + .055, g0), (0, yf - yb - .11, 0), (0, 0, g1 - g0))
    if ad:
        with a.face((-xe + .05, (yb + yf) / 2, 1.22), "+x"): poster(a, 1.0, 1.75, 0)
        with a.face((-xe + .05, (yb + yf) / 2, 1.22), "-x"): poster(a, 1.0, 1.75, 1)
    # bench on brackets in front of the back wall
    with a.at((.0, yb + .30, 0)):
        bench_slats(a, 2.4, .36, .46)
        if a.L < 2:
            for x in (-1.0, 0, 1.0): a.box((x, 0, .37), (.05, .34, .055), DK, r=.003 if a.L == 0 else 0); a.box((x, -.02, 0), (.06, .06, .37), DK, r=.003 if a.L == 0 else 0)
    with a.face((xs[2] + (xs[3] - xs[2]) / 2, yb + .008, 1.52), "+y"): timetable(a)
    if flags and a.L < 2: stop_flag(a, W / 2 + .45, D / 2 - .45); stop_flag(a, W / 2 + 1.35, D / 2 - .45)


@asset("bus_shelter", "Bus shelter, 4.4 m", "סככת תחנת אוטובוס, 4.4 מ'", budget=7000, size_nominal=[4.45, 1.95, 2.6])
def bus_shelter(a): shelter(a, 4.45, 1.95, 2.6)


@asset("bus_shelter_ad", "Bus shelter with advertising case", "סככת תחנת אוטובוס עם שלט פרסום", of="bus_shelter", budget=7000, size_nominal=[4.3, 1.9, 2.4])
def bus_shelter_ad(a): shelter(a, 4.3, 1.9, 2.4, True)


def station(a, W, D, h):
    """platform canopy of the rapid bus line on a 0.3 m platform"""
    from street_signs import bus_icon
    z0 = .30; a.slab(rrect(W + 1.2, D + 1.1, .05, a.q(2, 1, 0), (0, .15)), [(0, -.1), (0, z0 - .02), (.02, z0)] if a.L < 2 else [(0, 0), (0, z0)], CONC); ye = .15 + (D + 1.1) / 2
    if a.L < 2: a.slab(rrect(W + 1.1, .30, 0, 0, (0, ye - .32)), [(0, z0 - .01), (0, z0 + .006)], PT, tint="#e3b21c", caps=(False, True)); a.slab(rrect(W + 1.2, .10, 0, 0, (0, ye - .072)), [(0, z0 - .01), (0, z0 + .004)], PT, tint=WHITE, caps=(False, True))
    if a.L == 0: [a.box((-W / 2 - .50 + i * .1, ye - .32, z0 + .006), (.03, .26, .004), PT, r=0, tint="#d9a516") for i in range(int((W + 1.0) / .1) + 1)]
    with a.at((0, 0, z0)):
        hh = h - z0; zr = hh - .16; n = max(3, round(W / 2.4) + 1); xs = np.linspace(-W / 2 + .35, W / 2 - .35, n); yb = -D / 2 + .22
        for x in xs:
            a.box((x, yb, 0), (.10, .14, zr), "street_grey", r=.006 if a.L == 0 else 0) if a.L < 2 else a.brick((x - .05, yb - .07, 0), (x + .05, yb + .07, zr), **dict.fromkeys(("left", "right", "front", "back"), "street_grey"))
            if a.L < 2: a.skin(np.array([[(x - .04, y, zr - q), (x + .04, y, zr - q), (x + .04, y, zr + .01), (x - .04, y, zr + .01)] for y, q in ((D / 2 - .15, .05), (yb, .20))]), "street_grey")
        a.slab(rrect(W, D, .06, a.q(3, 1, 0)), [(.05, zr), (0, zr + .05), (0, hh - .01), (.01, hh)] if a.L == 0 else [(0, zr), (0, hh)], PT, tint=WHITE)
        if a.L < 2: a.box((0, .10, zr - .018), (W * .8, .09, .02), "street_grey", r=0); a.flat(rrect(W * .8 - .03, .06, 0, 0, (0, .10)), "street_led_soft", zr - .0192, up=False)
        for x0, x1 in zip(xs, xs[1:]): pane(a, (x0 + .07, yb, .15), (x1 - x0 - .14, 0, 0), (0, 0, zr - .55))
        with a.at((0, yb + .28, 0)):
            bench_slats(a, min(2.4, W * .5), .36, .46, "street_grey", 2)
            if a.L < 2: [a.box((x, 0, 0), (.06, .26, .425), "street_grey", r=0) for x in (-.7, .7)]
        if a.L < 2:
            with a.face(((xs[-2] + xs[-1]) / 2, yb + .008, 1.35), "+y"): timetable(a, .9, 1.0)
    with a.at((-W / 2 - .30, .35, z0)):                                                       # bilingual station sign
        a.box((0, 0, 0), (.62, .12, 2.55), PT, r=.01 if a.L == 0 else 0, tint="#1d3f6e")
        for sd, y in (("+y", .06), ("-y", -.06)):
            with a.face((0, y, 0), sd):
                if a.L < 2: a.flat(rrect(.54, .50, .02, 2, (0, 2.22)), "street_sign_white", .001); bus_icon(a, .36, "street_sign_blue", .0018, 0, 2.22); text(a, "תחנה", .20, "street_sign_white", y=1.66, z=.001); text(a, "Station", .13, "street_sign_white", y=1.50, z=.001); text(a, "רציף 1", .115, "street_sign_yellow", y=1.26, z=.001); text(a, "Platform 1", .085, "street_sign_yellow", y=1.14, z=.001)
                else: a.flat(rrect(.5, .5, 0, 0, (0, 2.2)), "street_sign_white", .002)


@asset("metronit_station", "Station canopy of the rapid bus line, 9.3 m", "סככת תחנת מטרונית, 9.3 מ'", budget=6500, size_nominal=[9.3, 1.9, 3.0])
def metronit_station(a): station(a, 9.3, 1.9, 3.0)


@asset("metronit_station_480", "Station canopy of the rapid bus line, 4.8 m", "סככת תחנת מטרונית, 4.8 מ'", of="metronit_station", budget=6500, size_nominal=[4.8, 1.9, 3.0])
def metronit_station_480(a): station(a, 4.8, 1.9, 3.0)


@asset("bench", "Park bench with timber slats, 1.8 m", "ספסל עץ עם משענת, 1.8 מ'")
def bench(a):
    W = 1.8
    if a.L == 2: a.box((0, .0, .40), (W, .46, .05), WD, r=0); a.skin(np.array([[(x, -.235, .56), (x, -.215, .56), (x, -.30, .90), (x, -.32, .90)] for x in (-W / 2, W / 2)]), WD); [a.box((x, -.03, 0), (.06, .44, .40), DK, r=0) for x in (-.6, .6)]; return
    for y, z in ((-.17, .445), (-.05, .435), (.07, .437), (.185, .452)): a.box((0, y, z - .03), (W, .105, .034), WD, r=.006 if a.L == 0 else 0, k=0, grain="x")
    for y, z in ((-.262, .60), (-.293, .72), (-.323, .84)):
        with a.at((0, y, z), rx=14): a.box((0, 0, -.05), (W, .030, .10), WD, r=.006 if a.L == 0 else 0, k=0, grain="x")
    s = np.array([(.24, 0), (.24, .012), (.055, .035), (.045, .06), (.045, .395), (.235, .412), (.235, .425), (-.215, .405), (-.232, .43), (-.345, .885), (-.365, .885), (-.262, .40), (-.03, .37), (-.03, .06), (-.045, .035), (-.24, .012), (-.24, 0)])
    for x in (-.62, .62):
        with a.at((x - .025, 0, 0), rz=90, rx=90): a.slab(_ccw2(s), [(.003, 0), (0, .003), (0, .047), (.003, .05)] if a.L == 0 else [(0, 0), (0, .05)], DK)
        if a.L == 0: [bolt(a, (x, q, .012), .006, .014) for q in (-.17, .17)]


_ccw2 = lambda r: r if area2(r) > 0 else r[::-1]


@asset("bin_litter", "Litter bin, square, brown", "אשפתון מרובע חום", h=1.0)
def bin_litter(a):
    c = "#4a3a2e"; w = .44; h = 1.0
    if a.L == 2: a.box((0, 0, .06), (w, w, h - .06), PT, r=0, tint=c); return
    a.box((0, 0, 0), (.30, .30, .07), DK, r=.004 if a.L == 0 else 0); a.slab(rrect(w, w, .03, a.q(4, 1)), [(.006, .06), (0, .066), (0, .70), (.004, .705)] if a.L == 0 else [(0, .06), (0, .705)], PT, tint=c, holes=[(rrect(w - .03, w - .03, .02, a.q(3, 1)), .25, .0)], hm="street_cable")
    for x in (-1, 1):
        for y in (-1, 1): a.box((x * (w / 2 - .022), y * (w / 2 - .022), .70), (.030, .030, .19), PT, r=.003 if a.L == 0 else 0, tint=c)
    a.slab(rrect(w + .02, w + .02, .035, a.q(4, 1)), [(.008, .885), (0, .893), (0, .925), (.02, .955), (.10, .985), (.20, h)] if a.L == 0 else [(0, .885), (0, .925), (.15, h)], PT, tint=c)
    if a.L == 0:
        for sd, p in (("+y", (0, w / 2, 0)), ("-y", (0, -w / 2, 0)), ("+x", (w / 2, 0, 0)), ("-x", (-w / 2, 0, 0))):
            with a.face(p, sd): a.slab(rrect(w - .09, .52, .015, 2, (0, .38)), [(.002, 0), (0, .006), (.002, .008)], PT, tint="#5a4838", caps=(False, True)); a.flat(circle(.012, 10, (.14, .60)), GV, .009)
        a.lathe([(.055, .986), (.055, 1.004), (.04, 1.012), (0, 1.014)], DK, seg=16)


@asset("bin_recycling", "Recycling container, green, domed lid", "מיכל מיחזור ירוק", variant="green")
def bin_recycling(a):
    c = "#2f7d43"; W, D, h = 1.4, 1.3, 1.4; r = a.q(5, 2, 1)
    if a.L == 2: a.slab(rrect(W, D, .2, 1), [(.08, 0), (0, 1.0), (.12, 1.25), (.40, h)], PT, tint=c); return
    a.slab(rrect(W, D, .22, r), [(.13, .04), (.11, .06), (.05, .94), (.045, .96), (.01, .97), (0, .985), (0, 1.03), (.012, 1.045)] if a.L == 0 else [(.12, .04), (.04, .95), (0, .97), (0, 1.04)], PT, tint=c, angle=40)
    a.slab(rrect(W - .03, D - .03, .22, r), [(0, 1.04), (.015, 1.12), (.07, 1.23), (.17, 1.32), (.32, 1.38), (.5, h)] if a.L == 0 else [(0, 1.04), (.07, 1.23), (.3, 1.38), (.5, h)], PT, tint="#3a8a4e", caps=(False, True), angle=50)
    if a.L == 1:
        for k in (0, 180):
            with a.at(rz=k):
                for x in (-.30, .30):
                    with a.at((x, D / 2 - .052, 1.186), rx=-66): a.flat(circle(.12, 8), BK, .010)
        with a.at((0, D / 2 - .078, .55), rx=-3.9):
            with a.face((0, .012, 0), "+y"): a.flat(rrect(.52, .42, 0), "street_sign_white", .001); a.flat(rrect(.34, .12, 0, 0, (0, .08)), "street_sign_green", .002); a.flat(rrect(.38, .05, 0, 0, (0, -.08)), "street_sign_green", .002)
    if a.L == 0:
        for k in (0, 180):
            with a.at(rz=k):
                for x in (-.30, .30):
                    with a.at((x, D / 2 - .068, 1.18), rx=-66): a.lathe([(.125, -.03), (.125, .034), (.107, .037), (.100, .022)], BK, seg=20); a.flat(circle(.101, 20), "street_cable", .0225)
        for x in (-1, 1): a.tube([(x * (W / 2 - .07), -.18, .82), (x * (W / 2 + .01), -.18, .84), (x * (W / 2 + .01), .18, .84), (x * (W / 2 - .07), .18, .82)], .013, GV, 8, bend=.03)
        [a.box((x, y, 0), (.12, .12, .05), BK, r=.004) for x in (-.5, .5) for y in (-.42, .42)]
        with a.at((0, D / 2 - .078, .55), rx=-3.9):
            with a.face((0, .004, 0), "+y"): a.flat(rrect(.52, .42, .02, 2), "street_sign_white", .001); text(a, "מיחזור", .15, "street_sign_green", y=.04, z=.0018); text(a, "Recycling", .09, "street_sign_green", y=-.10, z=.0018)


@asset("pergola_fan", "Pergola, fan-shaped slat roof", "פרגולת מניפה", size_nominal=[4.3, 3.0, 2.8], budget=6500)
def pergola_fan(a):
    W, D, h = 4.3, 3.0, 2.8; c = np.array([0, -2.55]); r0, r1 = 1.25, 4.05; half = math.degrees(math.asin(W / 2 / r1)) - 1.0; P = lambda r, w, z: np.array([c[0] + r * sin(rad(w)), c[1] + r * cos(rad(w)), z]); A = lambda r, n: np.array([P(r, w, 0) for w in np.linspace(-half, half, n + 1)])
    for r, ws in ((1.55, (-half + 6, half - 6)), (3.75, (-half + 2, -half / 3, half / 3, half - 2))):
        for w in ws:
            p = P(r, w, 0); a.box(p, (.10, .10, h - .30), DK, r=.004 if a.L == 0 else 0) if a.L < 2 else a.brick(p - (.05, .05, 0), p + (.05, .05, h - .3), left=DK, right=DK, front=DK, back=DK)
            if a.L == 0: a.box(p, (.22, .22, .014), DK, r=.002)
        if a.L < 2: q = A(r, a.q(12, 6)); q[:, 2] = h - .23; a.sweep(q, rrect(.07, .14, .004 if a.L == 0 else 0, 1), DK, angle=30)
    n = a.q(19, 13, 5)
    for w in np.linspace(-half, half, n) if a.L < 2 else (): bar(a, P(r0, w, h - .085), P(r1, w, h - .085), .045, .15, WD, tint=(.42, .36, .33))
    if a.L == 2: o = np.r_[A(r1, 3), A(r0, 1)[::-1]][:, :2]; a.slab(_ccw2(o), [(0, h - .16), (0, h - .01)], WD, tint=(.30, .26, .24))
    with a.at((0, .15, 0)):
        with a.at((0, -.62, 0)):
            bench_slats(a, 2.0, .40, .45)
            if a.L < 2: [a.box((x, 0, 0), (.06, .34, .415), DK, r=0) for x in (-.8, .8)]
        if a.L < 2: a.box((0, .15, .40), (.9, .55, .04), WD, r=.005 if a.L == 0 else 0); a.box((0, .15, 0), (.10, .10, .40), DK, r=.004 if a.L == 0 else 0)


@asset("canopy", "Shade roof over parking bays, turquoise", "סככת צל לחניה, טורקיז", size_nominal=[2.5, 5.0, 2.8])
def canopy(a):
    c = "#2ba6a4"; W, D, h = 2.5, 5.0, 2.8; n = a.q(10, 5, 3); xs = np.linspace(-W / 2, W / 2, n + 1); z = lambda x: h - .28 * ((x + W / 2) / W) ** 2 - .02
    a.grid(np.array([[(x, y, z(x)) for y in (-D / 2, D / 2)] for x in xs]), PT, thick=.035, tint=c)
    for y in (-D / 2 + .6, D / 2 - .6):
        a.box((-W / 2 + .15, y, 0), (.14, .14, h - .15), PT, r=.005 if a.L == 0 else 0, tint="#d8dadb")
        if a.L < 2: a.tube([(x, y, z(x) - .09) for x in np.linspace(-W / 2 + .1, W / 2 - .1, a.q(6, 3))], .05, PT, a.q(8, 4), up=(0, 1, 0), tint="#d8dadb"); a.tube([(-W / 2 + .15, y, 1.9), (.1, y, z(.1) - .1)], .03, PT, a.q(8, 4), tint="#d8dadb")


def sail(a, C, m, tint, n=None, sag=.12):
    """tensioned fabric between four corner points, edges cut hollow"""
    n = n or a.q(8, 4, 2); C = [np.asarray(c, float) for c in C]; g = np.linspace(0, 1, n + 1); cen = sum(C) / 4; P = np.zeros((n + 1, n + 1, 3)); h = lambda q: 1 - (2 * q - 1) ** 2
    for i, u in enumerate(g):
        for j, v in enumerate(g): p = C[0] * (1 - u) * (1 - v) + C[1] * u * (1 - v) + C[2] * u * v + C[3] * (1 - u) * v; k = h(u) * abs(2 * v - 1) ** 2 + h(v) * abs(2 * u - 1) ** 2; q = p + (cen - p) * sag * k; q[2] = p[2] - .10 * h(u) * h(v); P[i, j] = q
    if n == 1: a.grid(P, m, tint=tint); a.add(P.reshape(-1, 3) - (0, 0, .02), [(0, 1, 3, 2)], m, angle=180, tint=tint)      # far away: upper and lower side only
    else: a.grid(P, m, thick=.02, tint=tint)


def sails(a, W, D, h, cols, nx=1, ny=1):
    X, Y = np.linspace(-W / 2 + .2, W / 2 - .2, nx + 1), np.linspace(-D / 2 + .2, D / 2 - .2, ny + 1); H = lambda i, j: h if (i + j) % 2 == 0 else h - .9; k = 0; g = .16
    for i in range(nx + 1):
        for j in range(ny + 1): a.cyl((X[i], Y[j], 0), .07, H(i, j) + .1, PT, seg=a.q(12, 6, 3), r2=.055, tint="#c9ccce", caps=(False, a.L < 2))
    for i in range(nx):
        for j in range(ny): sail(a, [(X[i] + g, Y[j] + g, H(i, j)), (X[i + 1] - g, Y[j] + g, H(i + 1, j)), (X[i + 1] - g, Y[j + 1] - g, H(i + 1, j + 1)), (X[i] + g, Y[j + 1] - g, H(i, j + 1))], "street_canvas", cols[k % len(cols)], a.q(8, 4, 1 if nx * ny > 1 else 2)); k += 1


GREEN, PURPLE, GREY, BLUE = "#4d9a3f", "#7a4a93", "#9aa0a3", "#2e6fb4"
asset("shade_sail", "Shade sail, blue, 9 x 7 m", "מפרש צל כחול, 9x7 מ'", variant="blue", size_nominal=[9, 7, 3.5])(lambda a: sails(a, 9, 7, 3.5, [BLUE]))
asset("shade_sail_green", "Shade sail, green, 4 x 6 m", "מפרש צל ירוק, 4x6 מ'", of="shade_sail", variant="green", size_nominal=[4, 6, 3])(lambda a: sails(a, 4, 6, 3.0, [GREEN]))
asset("shade_sail_four", "Four shade sails, green, purple, grey", "ארבעה מפרשי צל", of="shade_sail", variant="green_purple_grey", size_nominal=[13, 13, 4.5])(lambda a: sails(a, 13, 13, 4.5, [GREEN, PURPLE, GREY, GREEN], 2, 2))
asset("shade_sail_two", "Two shade sails, green, purple", "שני מפרשי צל", of="shade_sail", variant="green_purple", size_nominal=[9, 11, 4])(lambda a: sails(a, 9, 11, 4.0, [GREEN, PURPLE], 1, 2))


@asset("umbrella_white", "Square parasol, white, 3.6 m", "שמשייה לבנה 3.6 מ'", size_nominal=[3.6, 3.6, 2.8])
def umbrella_white(a):
    W, h = 3.6, 2.8; z1, z0 = h - .06, h - .62; F = "street_canvas"; n = a.q(4, 2, 1); ring = []; e = np.array([(-1, -1), (1, -1), (1, 1), (-1, 1.)]) * W / 2
    for i in range(4): ring += [lerp(e[i], e[(i + 1) % 4], k / (2 * n)) * (1 - .035 * sin(pi * k / (2 * n))) for k in range(2 * n)]
    ring = np.array(ring) if a.L < 2 else e; z = lambda s: z0 + (z1 - z0) * (1 - s) ** .92; S = a.q((1, .75, .5, .25, .04), (1, .5, .04), (1, .04)); lay = lambda q, zz: np.c_[q, np.full(len(ring), zz)]
    out = [lay(ring, z0 - .16)] + [lay(ring * s, z(s)) for s in S]; inn = [lay(ring * s * .995, z(s) - .014) for s in S[::-1]] + [lay(ring * .995, z0 - .16)]
    a.loft(np.array(out + inn), F, caps=(False, False), ring=True, angle=50, tint="#f4eee2"); a.cyl((0, 0, 0), .028, h, PT, seg=a.q(14, 7, 4), tint="#d5d6d6", caps=(False, a.L < 2)); a.box((0, 0, 0), (.85, .85, .07), CONC, r=.012 if a.L == 0 else 0)
    if a.L < 2: a.cyl((0, 0, .07), .05, .32, DK, seg=a.q(14, 6)); a.lathe([(0, h - .01), (.05, h), (.03, h + .05), (0, h + .07)], DK, seg=a.q(12, 6))
    if a.L == 0:
        for k in range(8): w = rad(45 * k); r = (W / 2 - .06) * (1 / max(abs(cos(w)), abs(sin(w)))); a.tube([(.03 * cos(w), .03 * sin(w), z1 - .06), (r * cos(w), r * sin(w), z0 - .03)], .011, DK, 5); a.tube([(.03 * cos(w), .03 * sin(w), 1.75), (r * .52 * cos(w), r * .52 * sin(w), z(.52) - .05)], .009, DK, 5)
        a.cyl((0, 0, 1.70), .045, .09, DK, seg=14)


@asset("pavilion_round", "Round pavilion, white roof with yellow ring", "ביתן עגול, גג לבן וטבעת צהובה", size_nominal=[6.3, 6.3, 3.4])
def pavilion_round(a):
    R, h = 3.15, 3.4; s = a.q(40, 18, 7); a.lathe([(0, h - .42), (R - .12, h - .42), (R, h - .38), (R, h - .24), (R - .25, h - .16), (1.6, h - .04), (0, h)] if a.L < 2 else [(0, h - .42), (R, h - .42), (0, h)], PT, seg=s, tint=WHITE, angle=30)
    if a.L < 2: a.lathe([(R + .002, h - .355), (R + .012, h - .35), (R + .012, h - .27), (R + .002, h - .265)], PT, seg=s, tint="#e8b90e")
    m = a.q(8, 8, 4)
    for k in range(m): w = tau * k / m + .2; a.cyl((2.65 * cos(w), 2.65 * sin(w), 0), .06, h - .41, PT, seg=a.q(12, 6, 3), tint=WHITE, caps=(False, False))
    a.lathe([(1.15, 0), (1.15, 1.05), (0, 1.05)] if a.L == 2 else [(1.05, 0), (1.05, .08), (1.12, .08), (1.12, 1.04), (1.28, 1.05), (1.28, 1.10), (.80, 1.10), (.80, 0)], PT if a.L == 2 else WD, seg=a.q(32, 14, 7), tint=None if a.L < 2 else "#8a6a4a")
    if a.L < 2: a.lathe([(R - .2, .0), (R - .2, .06), (0, .06)], CONC, seg=s)


@asset("barrel_canopy", "Barrel canopy over a car park entrance, green", "סככת קמרון ירוקה מעל כניסה לחניון", size_nominal=[9, 5, 3.6])
def barrel_canopy(a):
    c = "#1f4a35"; W, D, h = 9.0, 5.0, 3.6; n = a.q(16, 8, 5); hs = 2.35; t = np.linspace(0, pi, n + 1); A = np.array([(D / 2 * cos(q), hs + (h - hs - .03) * sin(q)) for q in t])
    a.grid(np.array([[(x, y, z) for x in (-W / 2, W / 2)] for y, z in A]), PT, thick=.03, tint=c, angle=50, flip=True)
    for x in np.linspace(-W / 2 + .1, W / 2 - .1, a.q(5, 4, 2)):
        for y in (-D / 2 + .06, D / 2 - .06): a.box((x, y, 0), (.10, .10, hs + .05), PT, r=0, tint="#2a3b33")
        if a.L < 2: a.tube([(x, y * .985, z - .06) for y, z in A], .035, PT, a.q(6, 4), up=(1, 0, 0), tint="#2a3b33")


@asset("kiosk_wood", "Timber booth with tiled roof", "ביתן עץ עם גג רעפים", size_nominal=[2.4, 2.4, 2.9])
def kiosk_wood(a):
    W, h = 2.0, 2.05; F = "wood_fence"; ro, ap = 1.2, 2.9; n = 14; b = W / n
    if a.L: a.brick((-W / 2, -W / 2, .08), (W / 2, W / 2, h), front=F, back=F, left=F, right=F)
    else:
        for k in range(4):
            with a.at(rz=90 * k):
                for i in range(n):
                    x = -W / 2 + (i + .5) * b
                    for z0, z1 in (((.10, 1.02), (1.80, h)) if k == 0 and abs(x + .05) < .62 else ((.10, h),)): a.box((x, W / 2 - .012, z0), (b - .006, .022, z1 - z0), F, r=.002, grain="z")
                a.box((W / 2 - .02, W / 2 - .02, .05), (.09, .09, h - .05), F, r=.004, grain="z"); a.box((0, W / 2, .05), (W, .05, .09), F, r=.003); a.box((0, W / 2, h - .10), (W + .05, .06, .10), F, r=.003)
        K = "street_cable"; a.brick((-W / 2 + .03, -W / 2 + .03, .06), (W / 2 - .03, W / 2 - .03, h - .02), front=K, back=K, left=K, right=K, top=K); a.box((-.05, W / 2 + .14, 1.00), (1.35, .34, .035), F, r=.004); [a.box((x, W / 2 + .10, .86), (.04, .22, .14), F, r=.003) for x in (-.6, .5)]
        with a.at((-.05, W / 2 + .03, 1.80), rx=62): a.box((0, 0, -.78), (1.26, .025, .78), F, r=.003)
    if a.L < 2: a.box((0, 0, 0), (W + .1, W + .1, .08), CONC, r=0)
    e = [(-ro, -ro), (ro, -ro), (ro, ro), (-ro, ro)]; T = "roof_tile_red"
    for i in range(4):
        p, q = np.array([*e[i], h + .02]), np.array([*e[(i + 1) % 4], h + .02]); V = np.array([p, q, (0, 0, ap - .04)]); L = np.linalg.norm(q - p); s = np.linalg.norm((p + q) / 2 - V[2]); a.add(V, [(0, 1, 2)], T, np.array([(0, 0), (L, 0), (L / 2, s)]))
        a.add(np.array([p, q, q - (0, 0, .07), p - (0, 0, .07)]), [(0, 3, 2, 1)], F)
        if a.L == 0: a.tube([p + (0, 0, .01), (0, 0, ap - .03)], .045, T, 7)
    a.add(np.array([(*p, h - .05) for p in e]), [(3, 2, 1, 0)], F)
    if a.L == 0: a.lathe([(.09, ap - .10), (.07, ap - .03), (.03, ap), (0, ap + .005)], T, seg=10)


@asset("planter_hex", "Hexagonal concrete planter, 2.2 m", "אדנית בטון משושה, 2.2 מ'", size_nominal=[2.2, 2.2, .8])
def planter_hex(a):
    r = 1.1; C = "planter_concrete" if "planter_concrete" in MATS else CONC; G = "soil" if "soil" in MATS else "mulch"
    a.slab(circle(r, 6), [(.05, 0), (.05, .05), (0, .06), (0, .78), (.02, .80)] if a.L < 2 else [(0, 0), (0, .8)], C, holes=[(circle(r - .12, 6), .10, .008 if a.L == 0 else 0)] if a.L < 2 else (), hm=C, top=C if a.L < 2 else G)
    if a.L < 2: a.flat(circle(r - .121, 6), G, .72)


if __name__ == "__main__": run()
