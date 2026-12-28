#!/usr/bin/env python3
"""Ofek 3, the second test building: its definition and its exact plans.

    python3 status/pipeline/plantest/ofek.py [--out buildings/ofek3/truth]          then: audit.py buildings/ofek3/truth --offices

An invented office building of three storeys and a roof, unlike STATUS and Hadas 5: an L whose second wing leaves the corner at 105 degrees (the wing
stands 15 degrees off the sheet), a curtain wall on the street side of that wing, solid walls with wide punched windows elsewhere, one core in the inner
corner with the lifts one behind the other and doors to the east, a second stair that is turned with the wing, a grid of 6.25 m, no balconies.
Same interface as hadas.py; class Storey and its helpers are taken from there.

Frames: x along the south front, y up the sheet, origin = south-west corner.  Wing B: P(p, q) = p metres along its east front from the south-east corner, q inwards.
"""
import argparse, importlib.util, json, math, sys
from pathlib import Path
import numpy as np
from shapely.geometry import LineString, Point, Polygon, box
from shapely.ops import unary_union

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
OUT = REPO / "buildings/ofek3/truth"
sys.path.insert(0, str(HERE))


def load(name, file): q = importlib.util.spec_from_file_location(name, file); m = importlib.util.module_from_spec(q); sys.modules[name] = m; q.loader.exec_module(m); return m


base = load("hadas_base", HERE / "hadas.py"); Storey, rect, ring, polys, ring_in, R3, P3, write = (getattr(base, k) for k in ("Storey", "rect", "ring", "polys", "ring_in", "R3", "P3", "write"))

# ------------------------------------------------------------------ the building in numbers
M = 1.25                                                    # module of the curtain wall
SOLID, CURT = .35, .20
H0, H1, SLAB, CEIL, HROOF = 4.08, 3.40, .30, 2.70, 2.60     # 24 and 20 risers of 17 cm
GOING = .28
BEARING = 63.5                                              # compass direction of +x: north leans 26.5 degrees to the right
base.SOLID, base.CURT, base.M, base.GOING = SOLID, CURT, M, GOING
W75 = math.radians(75.); U = np.array((math.cos(W75), math.sin(W75))); IN = np.array((-U[1], U[0]))
SW, SE, DA, LB, WB = (0., 0.), (37.70, 0.), 14.00, 31.60, 14.00
P = lambda p, q: tuple(np.array(SE) + U * p + IN * q)
PQ = lambda x, y: (float((np.array((x, y)) - SE) @ U), float((np.array((x, y)) - SE) @ IN))
AT = lambda y, q: (y - q * IN[1]) / U[1]                      # p of the point where the lines y and q meet
NE, NWB, RE, NW = P(LB, 0), P(LB, WB), P(AT(DA, WB), WB), (0., DA)
OUTLINE = [SW, SE, NE, NWB, RE, NW]
INNER = ring_in(OUTLINE, [SOLID, CURT, SOLID, SOLID, SOLID, SOLID])
GX = {str(i + 1): .20 + 6.25 * i for i in range(6)}; GY = dict(A=.20, B=5.80, C=13.80)
GP = dict(zip(("7", "8", "9", "10", "11"), (6.25, 12.50, 18.75, 25.00, 31.40))); GQ = dict(D=.60, E=5.80, F=13.80)
C0, C1, CW = 5.80, 7.62, .12                                  # centre lines of the corridor walls, in both wings, and their thickness
F0, F1 = C0 + CW / 2, C1 - CW / 2                            # faces of the corridor
PLOBBY, PST = 11.72, 25.40                                   # north wall of the lift lobby, begin of stairs B (along the wing)
LEVELS = [("L00", H0, "ground", "L00", "ground", "קומת כניסה", "Entrance floor"), ("L01", H1, "office", "L01", "typ", "קומה ראשונה", "First floor"), ("L02", H1, "office", "L02", "typ", "קומה שנייה", "Second floor"), ("L03", HROOF, "roof", "L03", "roof", "קומת גג", "Roof level")]
NOTES = {**base.NOTES, "stairs": "flights lead from this storey to the next one; the ground floor needs 24 risers, the others 20. On the roof they are those that arrive from the second floor."}
base.NOTES = NOTES


def wb(s, id, kind, along, k, a, b, t, **m):
    """wall of the wing: along = "p" (parallel to the front, at q = k) or "q" (across, at p = k)"""
    return s.wall(id, kind, P(a, k), P(b, k), t, **m) if along == "p" else s.wall(id, kind, P(k, a), P(k, b), t, **m)


def colb(s, id, p, q, w, d): s.solids.append(dict(id=id, kind="column", poly=[P3(P(p + a * w / 2, q + b * d / 2)) for a, b in ((-1, -1), (1, -1), (1, 1), (-1, 1))]))


def columns(s, roof=False):
    for k, x in GX.items():
        s.column(f"col-A{k}", x, GY["A"], .60 if k != "1" else .30, d=.30); s.column(f"col-B{k}", x, GY["B"], .40 if k != "1" else .30, d=.40 if k != "1" else .60)
        if x < 13: s.column(f"col-C{k}", x, GY["C"], .60 if k != "1" else .30, d=.30)
    s.solids.append(dict(id="col-A7", kind="column", c=P3(P(.95, .75)), r=.22))
    for k, p in GP.items():
        if k == "11": colb(s, "col-F11", p, GQ["F"], .30, .30); continue
        s.solids.append(dict(id=f"col-D{k}", kind="column", c=P3(P(p, GQ["D"])), r=.22)); colb(s, f"col-E{k}", p, GQ["E"], .40, .40)
        if p > 11: colb(s, f"col-F{k}", p, GQ["F"], .60, .30)


# ------------------------------------------------------------------ stairs and core
STAIR = {"A-stairs": dict(o=(21.15, 12.35), u=(0., -1.), w=1.20, well=.20, L=(4.54, 1.30)), "B-stairs": dict(o=P(29.95, 10.41), u=tuple(-U), w=1.20, well=.20, L=(4.30, 1.30))}


def stairs(s, id, n, below=None):
    """two flights of n risers; o = corner of the half landing, u = away from it; the same as in hadas.py, for any direction"""
    q = STAIR[id]; o, u = np.array(q["o"], float), np.array(q["u"], float); v = np.array((-u[1], u[0])); w, k, run = q["w"], q["well"], (n - 1) * GOING; A = lambda a, b: P3(o + u * a + v * b); D = lambda d: [round(float(c), 4) + 0. for c in d]
    up = [[A(run - i * GOING, w + k), A(run - i * GOING, 2 * w + k)] for i in range(n)]; dn = [[A(i * GOING, 0), A(i * GOING, w)] for i in range(n)]; W = 2 * w + k; far, half = q["L"]
    e = .075; s.stairs.append(dict(id=id, poly=ring(Polygon([A(-half, 0), A(far, 0), A(far, W), A(-half, W)])), risers=2 * n, direction_up=D(-u), flights=[dict(treads=up, up=D(-u), risers=n, going=GOING, width=w), dict(treads=dn, up=D(u), risers=n, going=GOING, width=w)],
        landing=ring(Polygon([A(-half, 0), A(0, 0), A(0, W), A(-half, W)])), well=ring(Polygon([A(0, w), A(run, w), A(run, w + k), A(0, w + k)])), rails=[[A(run + .3, W - e), A(-half + e, W - e), A(-half + e, e), A(run + .3, e)], [A(run, w + k - e), A(e, w + k - e), A(e, w + e), A(run, w + e)]]))
    if s.level == "L00": return
    rb = ((below or n) - 1) * GOING; s.holes.append(ring(Polygon([A(-half, 0), A(rb, 0), A(rb, w + k / 2), A(run, w + k / 2), A(run, W), A(-half, W)])))


LIFTS = ((7.81, 9.81), (10.06, 12.06)); LX = (24.00, 26.00, 26.25)          # shafts along y; back, front and outer face of the front wall


def lifts(s, wall, roof=False):
    for i, (y0, y1) in enumerate(LIFTS):
        m = (y0 + y1) / 2; x0, x1, x2 = LX; s.lifts.append(dict(id=f"E{i + 1}", shaft=[P3(p) for p in ((x0, y0), (x1, y0), (x1, y1), (x0, y1))], car=[P3(p) for p in ((x1 - .10, y0 + .20), (x1 - .10, y1 - .20), (x0 + .45, y1 - .20), (x0 + .45, y0 + .20))], door=[P3((x2, m - .55)), P3((x2, m + .55))], wall=wall, **(dict(overrun=True, note="shaft head: no landing on the roof") if roof else {})))
        if not roof: s.door(f"d-E{i + 1}", "elevator", wall, (26.125, m), 1.10, lift=f"E{i + 1}")


def core(s):
    """lifts one behind the other, stairs A, shelter, toilets, kitchen and IT, and stairs B at the end of the wing"""
    lv, g = s.level, s.level == "L00"; Y = DA - SOLID; c = "core"
    s.h("A-S", c, 7.685, 21.15, 26.25, .25); s.v("A-stairs-E", c, 23.875, 7.81, Y, .25); s.v("A-lift-front", c, 26.125, 7.56, Y, .25); s.h("A-lift-mid", c, 9.935, 24.00, 26.00, .25); s.h("A-lift-N", c, 12.185, 24.00, 26.00, .25)
    s.v("A-shelter-W", "mamad", 17.10, 7.56, Y, .30); s.v("A-shelter-E", "mamad", 21.00, 7.56, Y, .30); s.h("A-shelter-S", "mamad", 7.71, 16.95, 21.15, .30)
    # toilets, kitchen, IT
    s.h("C-N", "demising", C1, 6.39 if not g else .35, 16.95, CW); s.v("K-W", "demising", 6.45, F0 if not g else 7.56, Y, CW); s.v("A-wc-W", "wc", 11.40, 7.68, Y, .15); s.v("K-mid", "partition", 8.90, 7.68, Y, .10)
    s.v("A-wca-W", "wc", 13.10, 7.68, 9.95, .10); s.v("A-wca-E", "wc", 15.30, 7.68, 9.95, .10); s.h("A-wca-N", "wc", 9.90, 13.05, 15.35, .10); s.v("A-wc-mid", "wc", 14.20, 9.95, Y, .10); s.v("A-riser-W", "shaft", 16.05, 12.05, Y, .10); s.h("A-riser-S", "shaft", 12.05, 16.00, 16.95, .10)
    cub = dict(h=2.05, cubicle=True); s.h("A-wcf-cub-front", "wc", 12.10, 11.475, 14.15, .03, **cub); s.h("A-wcm-cub-front", "wc", 12.10, 14.25, 16.00, .03, **cub)
    for i, x in enumerate((12.367, 13.258)): s.v(f"A-wcf-cub-{i + 1}", "wc", x, 12.115, Y, .03, **cub)
    s.v("A-wcm-cub-1", "wc", 15.125, 12.115, Y, .03, **cub)
    s.door("A-d-wcf", "wc", "C-N", (12.25, C1), .80, 1, "b", leaf="door"); s.door("A-d-wcm", "wc", "C-N", (16.10, C1), .80, 1, "a", leaf="door"); s.door("A-d-wca", "wc", "C-N", (14.35, C1), .90, -1, "a", leaf="door")
    for i, x in enumerate((11.92, 12.81, 13.70)): s.door(f"A-wcf-d-cub-{i + 1}", "wc", "A-wcf-cub-front", (x, 12.10), .70, 1, "a", h=2.0, leaf="cubicle"); s.item("wc_pan", (x, Y - .31), 180, "A-wcf")
    for i, x in enumerate((14.69, 15.56)): s.door(f"A-wcm-d-cub-{i + 1}", "wc", "A-wcm-cub-front", (x, 12.10), .70, 1, "a", h=2.0, leaf="cubicle"); s.item("wc_pan", (x, Y - .31), 180, "A-wcm")
    for y in (10.50, 11.35): s.item("basin_counter", (11.715, y), 270, "A-wcf", (.80, .44)); s.item("mirror_wall", (11.495, y), 270, "A-wcf", (.80, .03), assumed=True)
    s.symbol("vanity_counter", 11.475, 10.05, 11.935, 11.80, "A-wcf")
    for y in (9.30, 10.10): s.item("basin_counter", (16.71, y), 90, "A-wcm", (.80, .44)); s.item("mirror_wall", (16.93, y), 90, "A-wcm", (.80, .03), assumed=True)
    s.symbol("vanity_counter", 16.49, 8.90, 16.95, 10.50, "A-wcm")
    for y in (10.60, 11.35): s.item("urinal", (14.43, y), 270, "A-wcm")
    s.item("wc_pan", (13.51, 9.20), 270, "A-wca", (.37, .70)); s.item("grab_bars", (13.51, 9.20), 270, "A-wca", (.76, .64)); s.item("basin_acc", (13.39, 8.10), 270, "A-wca")
    s.item("kitchen_counter", (6.835, 10.6), 270, "K-kitchen", (2.40, .65)); s.item("fridge", (6.82, 12.6), 270, "K-kitchen")
    s.door("K-d-kitchen", "single", "C-N", (8.20, C1), .90, 1, "b", h=2.10, leaf="door"); s.door("K-d-it", "single", "C-N", (9.80, C1), .90, 1, "a", h=2.10, leaf="door")
    # shelter, stairs, cupboard
    s.door("A-d-shelter", "shelter", "A-shelter-S", (18.10, 7.71), .91, -1, "a"); s.door("A-d-stairs", "single", "A-S", (22.45, 7.685), 1.10, 1, "a"); s.door("A-d-elec", "double", "A-lift-front", (26.125, 12.98), 1.00, -1, h=2.10, leaf="cupboard"); s.item("mamad_filter", (17.60, 13.10), 270, "A-shelter"); s.item("fire_cabinet", (20.40, 7.42), 180, f"{lv}-corridor-A", (.90, .28))
    lifts(s, "A-lift-front")
    for id in ("A-stairs", "B-stairs"): stairs(s, id, 12 if g else 10, 12 if lv == "L01" else None)
    wb(s, "B-S", c, "q", PST + .125, 7.56, 10.66, .25); wb(s, "B-E", c, "p", 7.685, PST, LB - SOLID, .25); wb(s, "B-W", c, "p", 10.535, PST, LB - SOLID, .25); s.door("B-d-stairs", "single", "B-E", P(26.35, 7.685), 1.10, 1, "a")
    for id, kind, p, he, en, m in (("A-shelter", "mamad", (19.0, 10.6), "מרחב מוגן", "Protected space", {}), ("A-stairs", "stairs", (22.45, 8.3), "חדר מדרגות 1", "Staircase 1", {}), ("B-stairs", "stairs", P(26.2, 9.1), "חדר מדרגות 2", "Staircase 2", {}), ("A-wca", "wc_acc", (14.4, 8.75), "שירותי נכים", "Accessible WC", {}), ("A-wcf", "wc_f", (12.95, 11.0), "שירותי נשים", "Ladies", {}), ("A-wcm", "wc_m", (15.55, 11.3), "שירותי גברים", "Gents", {}),
                                   ("S1", "shaft", (16.5, 12.8), "פיר", "Shaft", {}), ("A-elec", "utility", (25.0, 13.0), "ארון חשמל", "Electrical cupboard", dict(no_area=True)), ("K-kitchen", "utility", (7.75, 9.4), "מטבחון", "Tea kitchen", {}), ("K-it", "utility", (10.1, 10.6), "חדר תקשורת", "Server room", {})): s.room(id, kind, p, he, en, **m)
    if not g: s.holes += [[P3(p) for p in e["shaft"]] for e in s.lifts] + [[P3(p) for p in ((16.10, 12.10), (16.95, 12.10), (16.95, Y), (16.10, Y))]]


# ------------------------------------------------------------------ outer walls
XI = P(AT(DA - SOLID, WB - SOLID), WB - SOLID)[0]; PI = AT(DA - SOLID, WB - SOLID)            # inner re-entrant corner: x and p


def shell(s):
    h = SOLID / 2; s.wall("X-S", "ext_solid", (0, h), (SE[0], h), SOLID); s.wall("X-BN", "ext_solid", P(LB - h, 0), P(LB - h, WB), SOLID); s.wall("X-BW", "ext_solid", P(LB, WB - h), P(PI, WB - h), SOLID); s.wall("X-N", "ext_solid", (XI, DA - h), (0, DA - h), SOLID); s.wall("X-W", "ext_solid", (h, DA), (h, 0), SOLID)


SX = [x + d for x in GX.values() for d in (1.575, 4.675)]                                         # windows of the south front: two in every field
PW = [p + d for p in (12.50, 18.75, 25.00) for d in (1.575, 4.675)]                              # and of the wing's back
E0 = SOLID / U[1]                                                                                # the curtain wall begins at the inner face of the south wall


def east(s, doors=()):
    a, b = P(E0, 0), P(LB - SOLID, 0); L = math.dist(a, b); s.run("E", "curtain", "E", a, b, [.03] + [M * k - E0 for k in range(1, 25)] + [L - .03], doors=[dict(d, at=d["at"] - E0) for d in doors])


def fronts(s, g=False):
    N, W, V = (lambda x: RE[0] - x), (lambda y: DA - y), (lambda p: LB - p); w = 1.75; sm = (.60, 1.60, 2.20)
    s.run("S", "punched", "S", SW, SE, windows=[(x, w) for x in SX], wall="X-S", sill=1.0, head=2.6)
    end = [(2.45, w), (4.55, 1.20)]; back = [(q, w) for q in (12.15,)]; n = [(N(1.775), w), (N(4.875), w)] if not g else []
    core_n = [(N(7.70), 1.20), (N(11.95), *sm), (N(15.10), *sm), (N(19.05), 1.10, 1.0, 2.1), (N(22.45), 1.40, 2.0 if not g else 2.4, 3.0 if not g else 3.6, "fixed")]
    if not g:
        s.run("N_wing", "punched", "N", NE, NWB, windows=end + [(6.71, 1.10), (9.11, 1.40, 2.0, 3.0, "fixed")] + back, wall="X-BN", sill=1.0, head=2.6); s.run("W_wing", "punched", "W", NWB, RE, windows=[(V(p), w) for p in PW] + [(V(AT(DA, WB) + .50), .60, 1.0, 2.6)], wall="X-BW", sill=1.0, head=2.6)
        s.run("N", "punched", "N", RE, NW, windows=n + core_n, wall="X-N", sill=1.0, head=2.6); s.run("W", "punched", "W", NW, SW, windows=[(W(y), w) for y in (2.05, 4.60, 9.10, 11.90)], wall="X-W", sill=1.0, head=2.6); return
    hi = (3.0, 3.6, "fixed")
    s.run("N_wing", "punched", "N", NE, NWB, windows=end + [(9.11, 1.40, 2.4, 3.6, "fixed")], doors=[dict(id="X-d-exit-B", at=6.71, w=1.10, kind="single", h=2.12, note="fire exit at the end of the corridor")], wall="X-BN", sill=1.0, head=2.6)
    s.run("W_wing", "punched", "W", NWB, RE, windows=[(V(PW[1]), w, *hi), (V(PW[2]), w, *hi), (V(PW[3]), w, *hi), (V(AT(DA, WB) + .50), .60, 1.0, 2.6)], doors=[dict(id="X-d-bikes", at=V(PW[0]), w=1.80, kind="double", h=2.40, room="bikes"), dict(id="X-d-waste", at=V(28.3), w=1.60, kind="double", h=2.40, room="waste")], wall="X-BW", sill=1.0, head=2.6)
    s.run("N", "punched", "N", RE, NW, windows=core_n, doors=[dict(id="X-d-electric", at=N(1.80), w=1.60, kind="double", h=2.40, room="electric"), dict(id="X-d-pumps", at=N(4.90), w=1.60, kind="double", h=2.40, room="pumps")], wall="X-N", sill=1.0, head=2.6)
    s.run("W", "punched", "W", NW, SW, windows=[(W(2.05), w), (W(4.40), 1.20), (W(10.8), w, *hi)], doors=[dict(id="X-d-exit-A", at=W(6.71), w=1.10, kind="single", h=2.12, note="fire exit at the end of the corridor")], wall="X-W", sill=1.0, head=2.6)


# ------------------------------------------------------------------ the storeys
JX, JP = P(AT(C0 - CW / 2, C0 - CW / 2), C0 - CW / 2)[0], AT(C0 - CW / 2, C0 - CW / 2)          # where the southern and the eastern corridor wall meet: both end at their outer corner
d_ = "demising"


def common(s): p = PLOBBY - .06 if s.level != "L00" else 13.72; s.cuts += [((26.25, F0 - .01), (26.25, 7.57)), (P(p, F0 - .01), P(p, F1 + .01))]      # one space, divided on the plan by names only
def spaces(s, west):
    lv = s.level; s.room(f"{lv}-corridor-A", "corridor", (west + 6.5, 6.71), "פרוזדור", "Corridor", label=(12.9 if lv != "L00" else 14.6, 6.95)); s.room(f"{lv}-corridor-B", "corridor", P(20.0, 6.71), "פרוזדור", "Corridor", label=P(15.6, 6.71)); s.room("lobby" if lv == "L00" else f"{lv}-lobby", "lobby", (29.4, 10.2), "לובי כניסה" if lv == "L00" else "מבואת מעליות", "Entrance hall" if lv == "L00" else "Elevator lobby", label=(29.3, 10.4))


def typical(level):
    s = Storey(level); core(s); columns(s); shell(s); fronts(s); east(s); common(s)
    s.h("C-S", d_, C0, 6.45, JX, CW); wb(s, "C-BE", d_, "p", C0, JP, LB - SOLID, CW); wb(s, "C-BW", d_, "p", C1, PLOBBY - .06, PST, CW); wb(s, "C-LN", d_, "q", PLOBBY, F1, WB - SOLID + .003, CW); spaces(s, 6.51); return s


def units(s, west, east_, mid, west_wing, doors, seeds):
    """walls between the offices: x in the south, p along the street, p on the wing's back; doors: number -> (wall, point, side, hinge)"""
    lv = s.level; n = "123"["L00 L01 L02".split().index(lv) - 1] if lv != "L00" else "0"
    for i, x in enumerate(west): s.v(f"{lv}-w-S{i + 1}", d_, x, SOLID, C0, CW)
    for i, p in enumerate(east_): wb(s, f"{lv}-w-E{i + 1}", d_, "q", p, CURT - .003, C0, CW)
    for i, p in enumerate(west_wing): wb(s, f"{lv}-w-W{i + 1}", d_, "q", p, C1, WB - SOLID + .003, CW)
    for k, (w, at, side, hinge) in doors.items(): s.door(f"{lv}-d-{n}{k:02d}", "single", w, at, 1.00, side, hinge, office=f"{lv}-{n}{k:02d}")
    for k, p in seeds.items(): s.room(f"{lv}-{n}{k:02d}", "office", p, f"משרד {n}{k:02d}", f"Office {n}{k:02d}", no=f"{n}{k:02d}")


def floor1():
    """nine offices"""
    s = typical("L01")
    units(s, (9.575, 18.95, 28.325), (8.75, 16.25, 23.75), None, (18.75,), {1: ("K-W", (6.45, 6.71), 1, "a"), 2: ("C-S", (10.60, C0), -1, "a"), 3: ("C-S", (19.95 + .1, C0), -1, "a"), 4: ("C-S", (30.00, C0), -1, "b"), 5: ("C-BE", P(9.80, C0), -1, "a"), 6: ("C-BE", P(17.30, C0), -1, "a"), 7: ("C-BE", P(24.80 + .9, C0), -1, "a"), 8: ("C-BW", P(17.60, C1), 1, "b"), 9: ("C-BW", P(24.40, C1), 1, "b")},
          {1: (3.2, 8.2), 2: (14.2, 3.2), 3: (22.0, 3.2), 4: (33.4, 3.0), 5: P(13.6, 3.2), 6: P(20.6, 3.0), 7: P(27.4, 3.4), 8: P(15.2, 10.9), 9: P(22.4, 10.8)}); return close(s)


def floor2():
    """six offices"""
    s = typical("L02")
    units(s, (12.70, 28.325), (8.75,), None, (18.75,), {1: ("K-W", (6.45, 6.71), 1, "a"), 2: ("C-S", (14.00, C0), -1, "a"), 3: ("C-S", (30.00, C0), -1, "b"), 4: ("C-BE", P(13.90, C0), -1, "a"), 5: ("C-BW", P(17.60, C1), 1, "b"), 6: ("C-BW", P(20.20, C1), 1, "a")},
          {1: (3.2, 7.4), 2: (20.4, 3.2), 3: (33.4, 3.0), 4: P(20.0, 3.1), 5: P(15.2, 10.9), 6: P(22.4, 10.8)}); return close(s)


def ground():
    s = Storey("L00"); core(s); columns(s); shell(s); fronts(s, True)
    east(s, [dict(id="X-d-bistro", at=3.75, w=1.80, kind="double", h=2.40, room="bistro"), dict(id="X-d-main", at=10.625, w=2.40, kind="sliding", h=2.50, room="lobby", note="main entrance, automatic sliding door"), dict(id="X-d-shop-1", at=17.50, w=1.80, kind="double", h=2.40, room="shop-1"), dict(id="X-d-shop-2", at=27.50, w=1.80, kind="double", h=2.40, room="shop-2")])
    common(s); s.h("C-S", d_, C0, .35, JX, CW); wb(s, "C-BE1", d_, "p", C0, JP, 8.81, CW); wb(s, "C-BE2", d_, "p", C0, 13.69, LB - SOLID, CW); wb(s, "C-BW", d_, "p", C1, PLOBBY - .06, PST, CW); wb(s, "C-LN", d_, "q", PLOBBY, F1, WB - SOLID + .003, CW)
    s.v("G-tech", d_, 3.325, 7.68, DA - SOLID, CW); wb(s, "G-waste", d_, "q", PST + .125, 10.60, WB - SOLID + .003, CW)
    units(s, (9.575, 18.95, 28.325), (8.75, 13.75, 23.75), None, (18.75,), {1: ("C-S", (8.50, C0), -1, "b"), 2: ("C-S", (10.65, C0), -1, "a"), 3: ("C-S", (20.05, C0), -1, "a")}, {1: (5.0, 3.2), 2: (14.2, 3.2), 3: (23.6, 3.2)})
    s.door("G-d-electric", "single", "C-N", (1.60, C1), 1.00, 1, "a", h=2.10); s.door("G-d-pumps", "single", "C-N", (4.60, C1), 1.00, 1, "a", h=2.10)
    s.door("G-d-bistro", "double", "L00-w-E1", P(8.75, 4.30), 1.60, -1); s.door("G-d-shop-1", "single", "C-BE2", P(22.40, C0), 1.00, -1, "a", h=2.10); s.door("G-d-shop-2", "single", "C-BE2", P(29.20, C0), 1.00, -1, "a", h=2.10)
    s.door("G-d-bikes", "single", "C-BW", P(13.00, C1), 1.00, 1, "a", h=2.10); s.door("G-d-store", "single", "C-BW", P(20.10, C1), 1.00, 1, "a", h=2.10); s.door("G-d-waste", "single", "G-waste", P(PST + .125, 12.60), 1.00, -1, "a", h=2.10)
    for id, kind, q, he, en, m in (("bistro", "retail", (33.2, 2.8), "ביסטרו", "Bistro", dict(use="cafe", front=["E"])), ("shop-1", "retail", P(18.6, 3.2), "אולם תצוגה", "Showroom", dict(use="shop", front=["E"])), ("shop-2", "retail", P(27.0, 3.2), "מרפאת שיניים", "Dental clinic", dict(use="shop", front=["E", "N"])), ("electric", "utility", (1.8, 10.4), "חדר חשמל", "Switch room", {}), ("pumps", "utility", (4.9, 10.4), "חדר משאבות", "Pump room", {}),
                                   ("bikes", "utility", P(15.4, 10.8), "חניית אופניים", "Bicycle store", dict(use="bicycles")), ("store", "utility", P(22.4, 10.8), "מחסן", "Store", {}), ("waste", "utility", P(28.6, 12.3), "חדר אשפה", "Refuse room", {})): s.room(id, kind, q, he, en, **m)
    spaces(s, .35); return close(s)


def close(s): s.finish(OUTLINE, INNER, OUTLINE); return s


PLANT = (3.20, 13.40, 4.40, 10.40)                             # screen lines on wing A: x from, to, y from, to


def roof():
    s = Storey("L03"); h = dict(h=HROOF); D = .25; o = OUTLINE; rim = ring_in(o, [D / 2] * 6); t = .25; e = "ext_solid"
    # parapet; where the two head houses reach the outer line their walls take its place
    s.wall("R-parapet-S", "parapet", (0, D / 2), (SE[0], D / 2), D, h=1.10); s.wall("R-parapet-W", "parapet", (D / 2, DA), (D / 2, 0), D, h=1.10); s.wall("R-parapet-E", "parapet", P(D / 2 / U[1], D / 2), P(LB, D / 2), D, h=1.10)
    s.wall("R-parapet-BN1", "parapet", P(LB - D / 2, 0), P(LB - D / 2, 7.56), D, h=1.10); s.wall("R-parapet-BN2", "parapet", P(LB - D / 2, 10.66), P(LB - D / 2, WB), D, h=1.10); s.wall("R-parapet-BW", "parapet", P(LB, WB - D / 2), P(AT(DA - D, WB - D), WB - D / 2), D, h=1.10); s.wall("R-parapet-N1", "parapet", (P(AT(DA - D, WB - D), WB - D)[0], DA - D / 2), (26.25, DA - D / 2), D, h=1.10); s.wall("R-parapet-N2", "parapet", (20.90, DA - D / 2), (0, DA - D / 2), D, h=1.10)
    # head house over stairs A and the lifts
    s.h("R-A-S", e, 7.685, 20.90, 26.25, t, **h); s.v("R-A-W", e, 21.025, 7.56, DA, t, **h); s.v("R-A-E", e, 26.125, 7.56, DA, t, **h); s.h("R-A-N", e, DA - .175, 20.90, 26.25, .35, **h); s.v("A-stairs-E", "core", 23.875, 7.81, DA - .35, .25); s.h("A-lift-mid", "core", 9.935, 24.00, 26.00, .25); s.h("A-lift-N", "core", 12.185, 24.00, 26.00, .25)
    # head house over stairs B
    wb(s, "R-B-S", e, "q", PST + .125, 7.56, 10.66, t, **h); wb(s, "R-B-E", e, "p", 7.685, PST, LB, t, **h); wb(s, "R-B-W", e, "p", 10.535, PST, LB, t, **h); wb(s, "R-B-N", e, "q", LB - .175, 7.56, 10.66, .35, **h)
    s.door("A-d-stairs", "single", "R-A-S", (22.45, 7.685), 1.10, -1, "a"); s.door("B-d-stairs", "single", "R-B-E", P(26.35, 7.685), 1.10, -1, "a"); s.door("R-d-machine", "single", "R-A-E", (26.125, 12.98), .90, -1, "a", h=2.10)
    lifts(s, "R-A-E", True)
    for id in ("A-stairs", "B-stairs"): stairs(s, id, 10); s.stairs[-1]["note"] = "arrives from the second floor; nothing leads further up"
    s.holes += [[P3(p) for p in q["shaft"]] for q in s.lifts]
    x0, x1, y0, y1 = PLANT; sc = dict(h=1.90, screen=True)
    s.h("R-screen-S", "parapet", y0, x0 - .05, x1 + .05, .10, **sc); s.h("R-screen-N", "parapet", y1, x0 - .05, x1 + .05, .10, **sc); s.v("R-screen-W", "parapet", x0, y0, y1, .10, **sc); s.v("R-screen-E", "parapet", x1, y0, y1, .10, **sc)
    ins = Polygon(ring_in(o, [D] * 6)); houses = unary_union([box(20.90, 7.56, 26.25, DA), Polygon([P(PST, 7.56), P(LB, 7.56), P(LB, 10.66), P(PST, 10.66)])]); g = max(polys(ins.difference(unary_union([houses, box(x0 - .05, y0 - .05, x1 + .05, y1 + .05)]))), key=lambda q: q.area)
    s.room("roof-plant", "utility", ((x0 + x1) / 2, 7.4), "אזור מערכות", "Plant deck", poly=[(x0 + .05, y0 + .05), (x1 - .05, y0 + .05), (x1 - .05, y1 - .05), (x0 + .05, y1 - .05)], open_air=True); s.room("roof-gravel", "utility", (30.4, 10.6), "גג חצץ", "Gravel roof", poly=g.exterior.coords[:-1], holes=[ring(Polygon(i)) for i in g.interiors], open_air=True, no_area=True, note="not for walking on")
    for id, kind, p, he, en, m in (("A-stairs", "stairs", (22.45, 8.3), "חדר מדרגות 1", "Staircase 1", {}), ("B-stairs", "stairs", P(26.2, 9.1), "חדר מדרגות 2", "Staircase 2", {}), ("machine", "utility", (25.0, 13.0), "ארון בקרה", "Lift control", dict(no_area=True))): s.room(id, kind, p, he, en, **m)
    for i, x in enumerate((x0 + 1.5, x0 + 3.3, x0 + 5.1)): s.structures.append(dict(id=f"vrf-{i + 1}", kind="tech", poly=[P3(p) for p in ((x - .65, y1 - 1.45), (x + .65, y1 - 1.45), (x + .65, y1 - .65), (x - .65, y1 - .65))], z0=.10, z1=1.70))
    s.structures.append(dict(id="ahu", kind="tech", poly=[P3(p) for p in ((x0 + 1.0, y0 + .8), (x0 + 5.0, y0 + .8), (x0 + 5.0, y0 + 2.3), (x0 + 1.0, y0 + 2.3))], z0=.10, z1=1.80))
    for i in range(4): p = 13.4 + 2.7 * i; s.structures.append(dict(id=f"pv-{i + 1}", kind="pv", poly=[P3(P(*q)) for q in ((p, 1.6), (p + 1.1, 1.6), (p + 1.1, 6.4), (p, 6.4))], modules=5, tilt=12, faces="S", z0=.20, z1=.46))
    s.structures.append(dict(id="walkway", kind="walkway", path=[P3(p) for p in ((22.45, 7.2), (22.45, 6.6), (30.3, 6.6), P(12.0, 7.0), P(26.35, 7.0))], w=.60, z0=0, z1=.03)); s.extra["z_datum"] = R3(H0 + 2 * H1)
    s.finish(o, ring_in(o, [D] * 6), o); return s


# ------------------------------------------------------------------ furniture (layout "plan")
def furnish(F):
    import hadas_fit as fit; o = {k: [] for k in F}
    class Fr:
        """one row of rooms: u along the outer wall, v from its inner face into the room"""
        def __init__(s, lay, org, rot): s.l, s.o, s.r = lay, np.array(org, float), rot; a = math.radians(rot); s.u, s.v = np.array((math.cos(a), math.sin(a))), np.array((-math.sin(a), math.cos(a)))
        def __call__(s, u, v): return tuple(s.o + s.u * u + s.v * v)
        def bench(s, u, v=2.2, n=2, r=90): s.l.bench(*s(u, v), n, s.r + r); return s
        def row(s, id, u, v, r, n, w): s.l.row(id, *s(u, v), s.r + r, n, w); return s
        def it(s, id, u, v, r=0, wd=None): s.l.it(id, *s(u, v), s.r + r, wd); return s
        def room(s, u0, u1, D, glass=True, side=1, at=None, hinge="b"):
            """glass wall across the room at u1; a room for one or a meeting table before it"""
            w = s.l.wall(s(u1, 0), s(u1, D), glass); s.l.door(w, at or D - 1.0, side, hinge); return s
        def boss(s, u, v, r=0): s.l.boss(*s(u, v), s.r + r); return s
        def meet(s, u, v, r=90, l=2.8, w=1.1): s.l.meet(*s(u, v), s.r + r, l, w); return s
        def sofa(s, u, v, r, big=False): s.l.sofa(*s(u, v), s.r + r, big); return s
        def round(s, u, v, n=4, d=1.2): s.l.round(*s(u, v), n, d); return s
    def A(lv, k): q = fit.Lay(f"{lv}-{k}", None); o[lv].append(q); return q
    S = lambda q, x: Fr(q, (x, SOLID), 0); E = lambda q, p: Fr(q, P(p, CURT), 75); B = lambda q, p: Fr(q, P(p, WB - SOLID), 255); N = lambda q, x: Fr(q, (x, DA - SOLID), 180); DS, DE, DB = 5.39, 5.54, 5.97
    # first floor
    q = S(A("L01", "101"), .35); q.room(0, 3.0, DS, at=4.3); q.boss(1.6, 2.4, 90); q.bench(5.2).bench(7.7, 2.2); n = N(q.l, 6.39); n.bench(1.9, 2.3).bench(4.6, 2.3); q.it("plant_ficus", .5, 6.6); q.row("cabinet_tall", 7.40, 5.10, 180, 2, 1.0)
    q = S(A("L01", "102"), 9.635); q.room(0, 6.2, DS); q.bench(1.9).bench(4.5); q.meet(7.75, 2.4); q.row("cabinet_low", 3.0, 5.10, 180, 2, 1.2)
    q = S(A("L01", "103"), 19.01); q.room(0, 3.10, DS, side=-1, at=4.1, hinge="a"); q.boss(1.6, 2.2, 90); q.bench(5.0).bench(7.7); q.it("printer_mfp", 8.8, 4.7, 90)
    q = S(A("L01", "104"), 28.385); q.bench(1.8).bench(4.4); q.sofa(6.1, 4.15, 90); e = E(q.l, 5.0); e.bench(1.9, 2.3); q.it("plant_palm", 8.0, .6)
    q = E(A("L01", "105"), 8.81); q.bench(1.9, 2.3).bench(4.9, 2.3); q.row("cabinet_low", 5.2, 5.25, 180, 2, 1.2)
    q = E(A("L01", "106"), 16.31); q.room(0, 3.6, DE); q.meet(1.8, 2.7); q.bench(5.6, 2.3); q.row("cabinet_tall", 6.5, 5.25, 180, 2, 1.0)
    q = E(A("L01", "107"), 23.81); q.bench(3.2, 2.4).bench(5.85, 2.4); q.it("reception_desk", 1.0, 3.2, 270, (2.0, .8)); q.it("chair_task", .5, 3.2, 270); q.it("plant_ficus", 6.9, 5.0)
    q = B(A("L01", "108"), 18.69); q.room(0, 3.2, DB, at=4.6); q.boss(1.6, 2.4, 90); q.bench(5.2, 2.2); q.it("kitchen_counter", 5.4, 5.62, 180, (2.0, .65))
    q = B(A("L01", "109"), 31.25); q.bench(1.5, 1.45, 1).bench(4.5, 1.45, 1); q.bench(7.7, 2.3).bench(10.6, 2.3); q.it("plant_ficus", 11.9, 5.4); q.row("cabinet_tall", 8.3, 5.70, 180, 2, 1.0)
    # second floor
    q = S(A("L02", "201"), .35); q.room(0, 3.0, DS, at=4.3); q.boss(1.6, 2.4, 90); q.bench(5.2).bench(7.7).bench(10.4); n = N(q.l, 6.39); n.room(0, 3.10, DB, True, 1, 4.9); n.l.wall(n(0, DB), n(3.10, DB), True); n.meet(1.55, 2.6, 90, 2.8, 1.1); n.sofa(4.7, 1.2, 0); q.row("cabinet_tall", 8.7, 5.10, 180, 3, 1.0)
    q = S(A("L02", "202"), 12.76); q.room(0, 9.2, DS); q.room(0, 12.30, DS, side=-1, hinge="a"); q.bench(1.9).bench(4.5).bench(7.1); q.boss(10.75, 2.3, 90); q.meet(13.9, 2.5, 90); q.it("reception_desk", 3.6, 4.7, 180, (2.2, .8)); q.it("chair_task", 3.6, 5.05, 180)
    q = S(A("L02", "203"), 28.385); q.meet(3.3, 2.3, 0, 4.0, 1.2); q.it("tv_wall", .1, 2.3, 270); e = E(q.l, 5.0); e.bench(1.9, 2.3); q.it("plant_palm", 8.0, .6)
    q = E(A("L02", "204"), 8.81)
    for u in (1.9, 4.6, 9.2, 12.0): q.bench(u, 2.3)
    q.room(0, 14.9, DE); q.room(0, 18.6, DE, side=-1, hinge="a"); q.boss(16.75, 2.4, 90); q.meet(20.6, 2.6, 90, 4.0, 1.2); q.round(7.0, 4.2); q.row("cabinet_low", 12.8, 5.25, 180, 3, 1.2); q.it("phone_booth", 14.2, .8, 0)
    q = B(A("L02", "205"), 18.69); q.bench(1.9, 2.3).bench(4.9, 2.3); q.it("kitchen_counter", 5.4, 5.62, 180, (2.0, .65)); q.round(2.6, 5.0, 3, 1.0)
    q = B(A("L02", "206"), 31.25); q.meet(2.9, 1.5, 0, 2.8, 1.1); q.room(0, 5.79, 2.99, False, 1, 2.1); q.bench(7.9, 2.3).bench(10.6, 2.3); q.row("cabinet_low", 7.6, 5.70, 180, 2, 1.2)
    # entrance floor
    q = S(A("L00", "001"), .35); q.bench(1.9).bench(4.6); q.room(0, 6.05, DS); q.meet(7.6, 2.4); q.row("cabinet_tall", 3.6, 5.10, 180, 3, 1.0)
    q = S(A("L00", "002"), 9.635); q.bench(2.1).bench(4.8).bench(7.5); q.row("cabinet_low", 7.0, 5.10, 180, 2, 1.2)
    q = S(A("L00", "003"), 19.01); q.room(0, 3.1, DS, side=-1, at=4.1, hinge="a"); q.boss(1.6, 2.2, 90); q.bench(5.0).bench(7.8); q.it("printer_mfp", 8.8, 4.7, 90)
    a = fit.Lay("lobby", None); o["L00"].append(a); e = Fr(a, P(8.75, CURT), 75); e.it("lobby_desk", 3.6, 2.9, 90); e.it("chair_task", 4.4, 2.2, 90); e.it("chair_task", 4.4, 3.6, 90); e.it("lobby_sofa", .7, 2.0, 270); e.it("lobby_table_s", 1.7, 2.0); a.it("plant_palm", 27.0, 8.2); a.it("plant_palm", 27.0, 13.0); a.it("lobby_armchair", 28.2, 12.6, 200); a.it("lobby_directory", 26.6, 6.2, 0)
    a = fit.Lay("bistro", None); o["L00"].append(a); q = S(a, 28.385); q.it("cafe_counter", 3.4, 4.0, 180); q.it("cafe_backbar", 3.4, 5.13, 180, (3.0, .466)); q.it("display_fridge", .6, 4.9, 180)
    for u, v in ((1.2, 1.0), (3.4, 1.0), (5.6, 1.0), (7.4, 1.9)): q.it("cafe_table_sq", u, v); q.it("cafe_chair", u - .58, v, 270); q.it("cafe_chair", u + .58, v, 90)
    e = E(a, 5.6)
    for u, v in ((.8, 1.5), (.8, 3.6)): e.it("cafe_table_sq", u, v); e.it("cafe_chair", u, v - .58, 0); e.it("cafe_chair", u, v + .58, 180)
    a = fit.Lay("shop-1", None); o["L00"].append(a); q = E(a, 13.81); q.sofa(1.4, 1.4, 0, True); q.sofa(6.9, 1.5, 0, True); q.it("reception_desk", 5.4, 4.6, 180, (2.0, .7)); q.it("chair_task", 5.4, 5.1, 180); [q.it("retail_shelf", .9 + 1.2 * i, 5.31, 180) for i in range(3)]
    a = fit.Lay("shop-2", None); o["L00"].append(a); q = E(a, 23.81); q.room(0, 2.9, DE, False, 1, 4.6); q.it("reception_desk", 4.9, 4.4, 180, (2.0, .7)); q.it("chair_task", 4.9, 4.95, 180); q.it("sofa_2", 6.7, 2.2, 90)
    a = fit.Lay("store", None); o["L00"].append(a); q = B(a, 25.40); [q.it("shelf_wall", .9 + 1.6 * i, .25, 0) for i in range(3)]
    return o


# ------------------------------------------------------------------ the files around the plans
def levels():
    L = []; z = 0.
    for id, h, role, plan, fac, he, en in LEVELS: L.append(dict(id=id, ffl=R3(z), h=h, role=role, plan=plan, facade=fac, name_he=he, name_en=en)); z += h
    top = L[-1]["ffl"]; return dict(_doc="Heights in metres above the finished ground floor. Written by ofek.py.", slab=SLAB, ceiling=CEIL, storey=H1, sidewalk=-.15, roof_balustrade_h=1.10, facade=dict(floor_transom_rel=0., spandrel_rel=[CEIL, H1], window_rel=[1.0, 2.6], window_rel_L00=[1.0, 2.6], door_transom=2.50, parapet_top=R3(top + 1.10), overrun_top=R3(top + HROOF)), levels=L)


PLACE = dict(lat=31.89, lon=34.81)


def frames():
    from pyproj import Transformer
    E, N = Transformer.from_crs(4326, 2039, always_xy=True).transform(PLACE["lon"], PLACE["lat"])
    return dict(units="m", building_frame=dict(origin="outer south-west corner, finished ground floor", x_bearing_deg=BEARING, y_bearing_deg=BEARING - 90), origin_local_EN=[0, 0], local_EN_origin=dict(**PLACE, itm_E0=R3(E), itm_N0=R3(N), itm_epsg=2039), plan_pixels=dict(raster="none", base_page=None, origin_px=[0, 0], m_per_px=.01), three_world="X=x, Y=z, Z=-y")


FLOORS = dict(L00=ground, L01=floor1, L02=floor2, L03=roof)
AXES = lambda s: None


# ------------------------------------------------------------------ dimension chains (the function that hadas has in chains.py)
def chains(B, s, lay=()):
    from chains import through
    C, lv, lay = [], s.level, list(lay); F = {f["id"]: f for f in s.facade}; row = lambda pts, at, ang, ext=None: C.append(dict(pts=pts, at=at, ang=ang, ext=ext)); op = lambda i: sorted(e for q in F[i]["windows"] + F[i]["doors"] for e in (q["s0"], q["s1"])) if i in F else []
    gx, gy, gp = list(GX.values()), list(GY.values()), list(GP.values()); X, a, b = SE[0], 75., 165.
    row([(0, 0)] + [(v, 0) for v in op("S")] + [(X, 0)], (0, -1.3), 0); row([(0, 0)] + [(v, 0) for v in gx] + [(X, 0)], (0, -2.1), 0); row([(0, 0), (X, 0)], (0, -2.9), 0)
    row([(0, DA)] + [(0, DA - v) for v in op("W")] + [(0, 0)], (-1.3, 0), 90); row([(0, 0)] + [(0, v) for v in gy] + [(0, DA)], (-2.1, 0), 90); row([(0, 0), (0, DA)], (-2.9, 0), 90)
    row([RE] + [(RE[0] - v, DA) for v in op("N")] + [(0, DA)], (0, DA + 1.3), 0); row([(0, DA)] + [(v, DA) for v in gx if v < 13] + [RE], (0, DA + 2.1), 0)
    row([P(0, 0)] + [P(M * k, 0) for k in range(1, 26)] + [P(LB, 0)] if lv != "L00" else [P(0, 0)] + [P(E0 + v, 0) for v in op("E")] + [P(LB, 0)], P(0, -1.3), a); row([P(0, 0)] + [P(v, 0) for v in gp] + [P(LB, 0)], P(0, -2.1), a); row([P(0, 0), P(LB, 0)], P(0, -2.9), a)
    row([P(LB, 0)] + [P(LB, v) for v in op("N_wing")] + [P(LB, WB)], P(LB + 1.3, 0), b); row([P(LB, 0)] + [P(LB, v) for v in GQ.values()] + [P(LB, WB)], P(LB + 2.1, 0), b)
    row([P(LB, WB)] + [P(LB - v, WB) for v in op("W_wing")] + [RE], P(0, WB + 1.3), a); row([RE] + [P(v, WB) for v in gp if v > 12] + [P(LB, WB)], P(0, WB + 2.1), a)
    if lv == "L03": return [c for c in C if len(c["pts"]) < 20]
    def inner(p, q, ang): v = through(B, s, lay, p, q); u = (np.array(q, float) - p) / math.dist(p, q); row([tuple(np.array(p) + u * k) for k in v], p, ang, 1.2)
    inner((0, 5.05), (33.3, 5.05), 0); inner(P(5.2, 4.9), P(LB, 4.9), a); inner((11.1, 0), (11.1, DA), 90); inner((24.6, 0), (24.6, DA), 90); inner(P(21.6, 0), P(21.6, WB), b); inner((0, 12.9), (26.25, 12.9), 0); inner(P(11.0, 12.9), P(LB, 12.9), a)
    return C


def build():
    import chains as ch
    F = {k: f() for k, f in FLOORS.items()}; me = sys.modules[__name__]; ch.chains = chains
    for k, v in furnish(F).items(): F[k].layouts = {a.id: {"plan": a.json()} for a in v}
    for s in F.values(): s.dims = ch.dims(me, s, [w for v in s.layouts.values() for w in v["plan"]["walls"]])
    return F


def main():
    a = argparse.ArgumentParser(); a.add_argument("--out", default=str(OUT)); a = a.parse_args(); out = Path(a.out)
    for k, s in build().items():
        write(out / f"data/plan/{k}.json", {**s.json(), "built_by": "ofek.py"})
        if s.layouts: g = out / f"data/layouts/{k}.json"; g.parent.mkdir(parents=True, exist_ok=True); g.write_text("{\n" + ",\n".join(f" {json.dumps(i)}: {json.dumps(v, ensure_ascii=False)}" for i, v in s.layouts.items()) + "\n}\n")
        print(k, len(s.walls), "walls", len(s.rooms), "rooms", len(s.doors) + sum(len(f["doors"]) for f in s.facade), "doors", sum(len(f["windows"]) for f in s.facade), "windows |", ", ".join(f"{r['name_en']} {r['area_printed']}" for r in s.rooms if r["kind"] in ("office", "retail", "lobby", "corridor")))
    write(out / "data/levels.json", levels()); write(out / "data/frames.json", frames()); (out / "data/plan/registration.json").write_text("{}\n")


if __name__ == "__main__": main()
