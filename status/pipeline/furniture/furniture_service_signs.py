"""Small wall items: switch and socket plates, thermostat, WC pictograms, office and floor numbers.
Origin on the floor below the item, y = 0 = wall face, faces +y, z0 = centre height."""
from furniture_service_kit import *
from furniture_service_parts import *

PLT = "plastic_white"


def _plate(a, w, h, t=.009, mat=PLT, r=.007):
    if a.L == 2: a.box(mat, (0, t / 2, -h / 2), (w, t, h), 0, skip="y"); return False
    a.extrude_y(mat, rrect(w, h, r, a.seg(5, 2)), 0, t, b=.0025, n=3 if a.L == 0 else 1); return True


def wall_switch(a, gangs=3, z=1.10):
    """rectangular 118 x 78 plate with rocker switches"""
    with a.at(0, 0, z):
        if not _plate(a, .118, .078):
            w = .072 / gangs; q = lambda u, w, h, y, m: flat(a, m, [(u - w / 2, -h / 2), (u + w / 2, -h / 2), (u + w / 2, h / 2), (u - w / 2, h / 2)], y, lod=2); q(0, .0745, .0475, .0110, "plastic_grey"); [q((i - (gangs - 1) / 2) * w, w - .0025, .0445, .0130, PLT) for i in range(gangs)]; return
        w = .072 / 3 if gangs == 3 else .072 / gangs; a.extrude_y("plastic_grey", rrect(.0745, .0475, .002, 2), .0088, .0092, b=0)
        for i in range(gangs):
            x = (i - (gangs - 1) / 2) * w
            with a.at(x, .0092, 0, rx=3.2 if i != 1 else -3.2): a.box(PLT, (0, .0012, -.0225), (w - .0012, .0052, .045), .0012); i == 1 and (a.box("led_status_green", (0, .0039, .0165), (.0055, .0005, .0010), 0) if a.L == 0 else flat(a, "led_status_green", rrect(.0055, .0010, c=(0, .0165)), .0046, lod=1))


def wall_socket(a, n=2, z=.30):
    """double earthed socket outlet: three round-slotted contacts in a Y, shuttered"""
    with a.at(0, 0, z):
        if not _plate(a, .118, .078):
            for i in range(n):
                x = (i - (n - 1) / 2) * .0375; q = lambda u, v, w, h, y, m: flat(a, m, [(u - w / 2, v - h / 2), (u + w / 2, v - h / 2), (u + w / 2, v + h / 2), (u - w / 2, v + h / 2)], y, lod=2)
                q(-x, 0, .0275, .0275, .0110, "plastic_grey"); [q(-x + u, v, .0048, .0068, .0130, "sign_black") for u, v in ((-.0090, .0055), (.0090, .0055), (0, -.0090))]
            return
        for i in range(n):
            with a.at((i - (n - 1) / 2) * .0375, .0092, 0):
                a.extrude_y(PLT, rrect(.0365, .0475, .0025, a.seg(3, 1)), -.0008, .0010, b=.0006)
                if a.L < 2:     # plates switch to LOD1 at about 1.2 m: keep the graphics
                    a.extrude_y("plastic_grey", rrect(.0290, .0290, .0145, 7 if a.L == 0 else 4, c=(0, 0)), .0008, .0013, b=0)
                    for u, v, q in ((-.0090, .0055, 28), (.0090, .0055, -28), (0, -.0090, 0)):
                        c, s = cos(rad(q)), sin(rad(q)); ring = [(u + p * c - r_ * s, v + p * s + r_ * c) for p, r_ in rrect(.0042, .0072, .0021, 4 if a.L == 0 else 2)]; flat(a, "sign_black", ring, .0017, lod=1)


def thermostat(a, z=1.45):
    with a.at(0, 0, z):
        if not _plate(a, .086, .086, .016, PLT, .012):
            flat(a, "screen_off", [(-.033, -.017), (.033, -.017), (.033, .033), (-.033, .033)], .0180, lod=2); [seg7(a, "led_status_white", c, .020, u, .000, .0200, lod=2) for c, u in (("2", -.0125), ("3", .0045))]; return
        a.extrude_y("screen_off", rrect(.066, .050, .005, a.seg(4, 1), c=(0, .008)), .0158, .0168, b=.0004)
        for c, u in (("2", -.0125), ("3", .0045)): seg7(a, "led_status_white", c, .020, u, .000, .0176, lod=1)
        if a.L == 0:
            flat(a, "led_status_white", [(.0165 + .0024 * cos(t), .0180 + .0024 * sin(t)) for t in np.linspace(0, 2 * PI, 13)[:-1]], .0176, [[(.0165 + .0014 * cos(t), .0180 + .0014 * sin(t)) for t in np.linspace(0, 2 * PI, 13)[:-1]][::-1]])
        for u in (-.020, 0, .020): a.cyl("plastic_grey", (u, .0156, -.0305), .0042, .0014, 14, b=.0004, axis="y")


# ------------------------------------------------------------------ pictograms (own drawings, unit height)
def person(kind):
    from shapely.geometry import Polygon, Point, LineString; from shapely.ops import unary_union
    L = lambda *p, w: LineString(p).buffer(w / 2, 6); head = Point(0, .915).buffer(.085, 10)
    if kind == "m": g = [head, Polygon([(-.155, .79), (.155, .79), (.155, .42), (-.155, .42)]).buffer(.03, 6), L((-.215, .765), (-.215, .44), w=.085), L((.215, .765), (.215, .44), w=.085), L((-.085, .45), (-.085, .045), w=.125), L((.085, .45), (.085, .045), w=.125), L((-.20, .775), (.20, .775), w=.09)]
    elif kind == "f": g = [head, Polygon([(-.105, .79), (.105, .79), (.235, .33), (-.235, .33)]).buffer(.025, 6), L((-.135, .765), (-.285, .46), w=.080), L((.135, .765), (.285, .46), w=.080), L((-.075, .36), (-.075, .045), w=.110), L((.075, .36), (.075, .045), w=.110), L((-.11, .775), (.11, .775), w=.09)]
    else:   # wheelchair user, seen from the side
        t = [rad(q) for q in range(118, 372, 8)]; wheel = LineString([(-.06 + .30 * cos(q), .335 + .30 * sin(q)) for q in t]).buffer(.036, 5)
        return [q for m in (Point(-.075, .925).buffer(.080, 10), unary_union([L((-.06, .76), (-.035, .435), w=.115), L((-.045, .435), (.215, .415), w=.105), L((.215, .415), (.335, .115), w=.095), L((.335, .115), (.445, .150), w=.075), L((-.05, .640), (.200, .625), w=.070)]), wheel.difference(unary_union([L((-.06, .76), (-.035, .435), w=.185), L((-.045, .435), (.215, .415), w=.175), L((.215, .415), (.335, .115), w=.165)]))) for q in _rings(m)]
    return _rings(unary_union(g).buffer(.012, 4).buffer(-.012, 4))


def _rings(m):
    m = m.simplify(.003); return [(list(p.exterior.coords)[:-1], [list(h.coords)[:-1] for h in p.interiors]) for p in (m.geoms if hasattr(m, "geoms") else [m])]


def _sign(a, w, h, z, mat="metal_black", t=.006):
    a.box("alu_dark", (0, .002, z - h / 2 + .01), (w - .02, .004, h - .02), 0, skip="y") if a.L == 0 else None
    if a.L == 2: a.box(mat, (0, .007, z - h / 2), (w, t, h), 0); return
    a.extrude_y(mat, rrect(w, h, .004, a.seg(3, 1), c=(0, z)), .004, .004 + t, b=.0012)


def sign_wc(a, kind="m", z=1.55):
    s, h = .16, .100; _sign(a, s, s, z)
    with a.at(0, .0106 if a.L < 2 else .0125, z):
        for o, hs in person(kind):
            if a.L == 2: o, hs = few(o, .018), [few(q, .018) for q in hs]
            flat(a, "label_white", o, 0, hs, .0 if kind != "a" else -.006, -.050, h, lod=2)


def sign_number(a, txt="1", s=.16, h=.062, z=1.55):
    """raised numerals on a black plate"""
    _sign(a, s, s, z)
    with a.at(0, .0104 if a.L < 2 else .0121, z): text(a, "label_white", txt, h, 0, -h / 2, .0004, lod=2)


def sign_floor(a, txt="1", h=.34, z=1.62):
    """large floor numeral for lift lobbies and stairs: 8 mm brass digits standing off the wall"""
    from furniture_service_glyphs import G as GL, glyph; from shapely.geometry import Polygon
    w = [GL[c]["adv"] * h for c in txt]; p = -(sum(w) - .15 * h) / 2
    with a.at(0, 0, z - h / 2):
        for c, q in zip(txt, w):
            for o, hs in (glyph(c, .0006) if a.L == 0 else GL[c])["p"]:
                m = lambda r: [(-(p + x * h), y * h) for x, y in r]
                if a.L == 2: s = Polygon(o, hs).simplify(.022); o = list(s.exterior.coords)[:-1]; hs = [list(k.coords)[:-1] for k in s.interiors]
                a.extrude_y("gold_brushed", m(o), .006 if a.L < 2 else .002, .014, holes=[m(k) for k in hs], b=.0008 if a.L == 0 else 0, crease=30, top=a.L < 2)
                if a.L == 0:    # stand-off studs on the centre of the strokes, top and bottom
                    s = Polygon(o, hs).buffer(-.07); q_ = [r for g in (s.geoms if hasattr(s, "geoms") else [s]) for r in g.exterior.coords]
                    for u, v in (max(q_, key=lambda r: r[1]), min(q_, key=lambda r: r[1])): a.cyl("metal_black", (-(p + u * h), 0, v * h), .003, .0065, 8, axis="y", caps="none")
            p += q


N = "origin on the floor, y=0 = wall face, faces +y; centre z={}"
ASSETS = [
    dict(id="wall_switch", fn=wall_switch, mount="wall", names=("Light switch", "מתג תאורה"), note=N.format(1.10) + "; place 0.12 beside the lock side of a door"),
    dict(id="wall_socket", fn=wall_socket, mount="wall", names=("Double socket", "שקע חשמל כפול"), note=N.format(.30)),
    dict(id="thermostat", fn=thermostat, mount="wall", names=("Thermostat", "תרמוסטט"), note=N.format(1.45)),
    *[dict(id=f"sign_wc_{k}", fn=sign_wc, kw=dict(kind=k[0]), mount="wall", names=(n, h), note=N.format(1.55) + "; pictogram plate 0.16 x 0.16") for k, n, h in (("m", "WC sign, men", "שלט שירותי גברים"), ("f", "WC sign, women", "שלט שירותי נשים"), ("acc", "WC sign, accessible", "שלט שירותים נגישים"))],
    *[dict(id=f"sign_office_{i}", fn=sign_number, kw=dict(txt=str(i)), mount="wall", names=(f"Office number {i}", f"שלט משרד {i}"), note=N.format(1.55) + "; office number plate 0.16 x 0.16 beside the entrance") for i in range(1, 21)],
    *[dict(id=f"sign_office_{i}", fn=sign_number, kw=dict(txt=t, h=.056), mount="wall", variant_of="sign_office_1", names=(f"Office number {t}", f"שלט משרד {t}"), note=N.format(1.55) + f"; plate of the part office {t} (plan id ending in {i})") for i, t in (("2a", "2.1"), ("8a", "8.1"))],
    *[dict(id=f"sign_floor_{i}", fn=sign_floor, kw=dict(txt=str(i)), mount="wall", names=(f"Floor number {i}", f"מספר קומה {i}"), note=N.format(1.62) + "; brass numeral 0.34 high for lift lobby and stairs") for i in range(0, 11)],
]
