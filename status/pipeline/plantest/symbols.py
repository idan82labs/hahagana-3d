"""Plan symbols of the test drawings: furniture, sanitary ware, doors.  Block coordinates in metres, zero = middle of the piece, front to +y (CONTRACT 3.3);
doors: zero = hinge, closed leaf along +x, open leaf along +y."""
import math
from cad import Dwg

F, S, L0 = "I-FURN", "P-SANR", None


def rrect(d, L, x0, y0, x1, y1, r):
    """rectangle with round corners"""
    d.line(L, (x0 + r, y0), (x1 - r, y0)).line(L, (x1, y0 + r), (x1, y1 - r)).line(L, (x1 - r, y1), (x0 + r, y1)).line(L, (x0, y1 - r), (x0, y0 + r))
    for cx, cy, a in ((x1 - r, y1 - r, 0), (x0 + r, y1 - r, 90), (x0 + r, y0 + r, 180), (x1 - r, y0 + r, 270)): d.arc(L, (cx, cy), r, a, a + 90)
    return d


def box(d, w, h, L=F): return d.rect(L, -w / 2, -h / 2, w / 2, h / 2)


def chair(d, w, h):
    """seat with a curved back at -y"""
    rrect(d, F, -w * .38, -h * .30, w * .38, h * .42, .07); d.arc(F, (0, h * .05), w * .50, 205, 335); d.arc(F, (0, h * .05), w * .43, 207, 333)


def visitor(d, w, h): rrect(d, F, -w * .44, -h * .32, w * .44, h * .46, .05); d.rect(F, -w * .44, -h * .48, w * .44, -h * .36)


def sofa(d, w, h, n):
    rrect(d, F, -w / 2, -h / 2, w / 2, h / 2, .06); d.line(F, (-w / 2 + .16, h / 2), (-w / 2 + .16, -h / 2 + .22), (w / 2 - .16, -h / 2 + .22), (w / 2 - .16, h / 2))
    for i in range(1, n): x = -w / 2 + .16 + (w - .32) * i / n; d.line(F, (x, -h / 2 + .22), (x, h / 2))


def cabinet(d, w, h, cross): box(d, w, h); d.line(F, (-w / 2, -h / 2), (w / 2, h / 2)); cross and d.line(F, (-w / 2, h / 2), (w / 2, -h / 2))


def pot(d, w, h):
    r = w / 2; d.circle(F, (0, 0), r * .42)
    for i in range(9): a = 2 * math.pi * i / 9 + .3; q = r * (1 if i % 2 else .8); d.line(F, (0, 0), (q * math.cos(a), q * math.sin(a))); d.arc(F, (q * .55 * math.cos(a), q * .55 * math.sin(a)), q * .45, math.degrees(a) - 60, math.degrees(a) + 60)


def wc(d, w, h): t = .16; rrect(d, S, -w / 2, -h / 2, w / 2, -h / 2 + t, .03); d.ell(S, (0, (t + .02) / 2), w * .46, (h - t - .02) / 2); d.ell(S, (0, t / 2 - .005), w * .32, (h - t - .02) * .34)


def basin(d, w, h, r=.2): d.rect(S, -w / 2, -h / 2, w / 2, h / 2) if w > .7 else rrect(d, S, -w / 2, -h / 2, w / 2, h / 2, .08); d.ell(S, (0, .03), r, r * .72); d.circle(S, (0, -h / 2 + .07), .02); d.line(S, (0, -h / 2 + .07), (0, -h / 2 + .19))


def desk(d, w, h): box(d, w, h); d.rect(F, -.24, h / 2 - .14, .24, h / 2 - .10); d.rect(F, -.21, -h / 2 + .10, .21, -h / 2 + .24)


def counter(d, w, h):
    """kitchen counter: worktop, sink with drainer, two plates"""
    box(d, w, h); d.line(F, (-w / 2, h / 2 - .04), (w / 2, h / 2 - .04)); rrect(d, S, -w / 2 + .25, -h / 2 + .12, -w / 2 + .75, h / 2 - .12, .05); d.circle(S, (-w / 2 + .5, 0), .03)
    for x in (-w / 2 + .85, -w / 2 + .93, -w / 2 + 1.01): d.line(S, (x, -h / 2 + .14), (x, h / 2 - .14))
    if w > 1.9: [d.circle(F, (w / 2 - .5 + i * .24, -.02 + j * .24), .09) for i in (0, 1) for j in (-.5, .5)]; d.rect(F, w / 2 - .66, -h / 2 + .06, w / 2 - .08, h / 2 - .08)


DRAW = {
    "desk_bench": desk, "desk_exec": desk, "chair_task": chair, "chair_visitor": visitor, "chair_meeting": visitor, "cafe_chair": visitor, "table_meeting": lambda d, w, h: rrect(d, F, -w / 2, -h / 2, w / 2, h / 2, .12), "table_meeting_l": lambda d, w, h: rrect(d, F, -w / 2, -h / 2, w / 2, h / 2, .25),
    "table_round_120": lambda d, w, h: d.circle(F, (0, 0), w / 2), "sofa_3": lambda d, w, h: sofa(d, w, h, 3), "sofa_2": lambda d, w, h: sofa(d, w, h, 2), "lobby_sofa": lambda d, w, h: sofa(d, w, h, 3), "armchair_lounge": lambda d, w, h: sofa(d, w, h, 1), "lobby_armchair": lambda d, w, h: sofa(d, w, h, 1),
    "coffee_table_organic": lambda d, w, h: d.ell(F, (0, 0), w / 2, h / 2), "lobby_table_l": lambda d, w, h: d.circle(F, (0, 0), w / 2), "lobby_table_s": lambda d, w, h: d.circle(F, (0, 0), w / 2), "cabinet_low": lambda d, w, h: cabinet(d, w, h, False), "cabinet_tall": lambda d, w, h: cabinet(d, w, h, True), "lockers": lambda d, w, h: [d.rect(F, -w / 2 + i * w / 4, -h / 2, -w / 2 + (i + 1) * w / 4, h / 2) for i in range(4)],
    "kitchen_counter": counter, "fridge": lambda d, w, h: cabinet(d, w, h, True), "display_fridge": lambda d, w, h: cabinet(d, w, h, True), "printer_mfp": lambda d, w, h: (box(d, w, h), d.rect(F, -w * .3, -h * .3, w * .3, h * .1)), "plant_ficus": pot, "plant_palm": pot,
    "reception_desk": lambda d, w, h: (box(d, w, h), d.line(F, (-w / 2, h / 2 - .28), (w / 2, h / 2 - .28))), "lobby_desk": lambda d, w, h: (rrect(d, F, -w / 2, -h / 2, w / 2, h / 2, .15), d.line(F, (-w / 2, h / 2 - .35), (w / 2, h / 2 - .35))), "cafe_table_sq": box, "cafe_counter": lambda d, w, h: (box(d, w, h), d.line(F, (-w / 2, h / 2 - .3), (w / 2, h / 2 - .3))), "cafe_backbar": lambda d, w, h: cabinet(d, w, h, False),
    "retail_shelf": lambda d, w, h: (box(d, w, h), d.line(F, (-w / 2, 0), (w / 2, 0))), "shelf_wall": lambda d, w, h: cabinet(d, w, h, False), "phone_booth": lambda d, w, h: (box(d, w, h, "A-PART"), d.rect(F, -w / 2 + .08, -h / 2 + .08, w / 2 - .08, -h / 2 + .45)), "tv_wall": box, "lobby_directory": box,
    "wc_pan": wc, "basin_counter": basin, "basin_acc": lambda d, w, h: basin(d, w, h, .19), "urinal": lambda d, w, h: (d.arc(S, (0, -.02), .16, 0, 180), d.line(S, (-.16, -.02), (-.16, -h / 2), (.16, -h / 2), (.16, -.02)), d.ell(S, (0, 0), .07, .09)), "shower_tray": lambda d, w, h: (box(d, w, h, S), d.line(S, (-w / 2, -h / 2), (w / 2, h / 2)), d.line(S, (-w / 2, h / 2), (w / 2, -h / 2)), d.circle(S, (0, 0), .06)),
    "grab_bars": lambda d, w, h: (d.line(S, (-w / 2, -h / 2), (-w / 2, h / 2)), d.line(S, (w / 2, -h / 2), (w / 2, h / 2))), "fire_cabinet": lambda d, w, h: (box(d, w, h, "F-PROT"), d.fill("F-PROT", [(-w / 2, -h / 2), (w / 2, -h / 2), (w / 2, h / 2)])), "mamad_filter": lambda d, w, h: (box(d, w, h, "M-EQPM"), d.circle("M-EQPM", (0, 0), .14)),
}
SKIP = ("pc_monitor", "mirror_wall")                            # drawn with the desk and the basin


class Blocks(dict):
    """blocks are made when they are first used; the name says what and how large"""
    def __init__(s, size): super().__init__(); s.size = size

    def furniture(s, id, wd=None):
        w, h = wd or s.size(id); n = f"{id.upper()}_{w * 100:.0f}x{h * 100:.0f}"
        if n not in s: d = Dwg(); DRAW[id](d, w, h); s[n] = d
        return n

    def door(s, kind, w, t=.04):
        """leaf of the length w: hinge at zero, leaf open along +y, swing to the closed position on +x"""
        n = f"DOOR_{kind.upper()}_{w * 100:.0f}"
        if n not in s:
            d = Dwg(); L, A = "A-DOOR", "A-DOOR-SWING"
            if kind == "cubicle": d.line(L, (0, 0), (0, w))
            else: d.rect(L, 0, 0, t, w)
            if kind == "shelter": d.line(L, (t / 2, .1), (t / 2, w - .1))
            d.arc(A, (0, 0), w, 0, 90); s[n] = d
        return n
