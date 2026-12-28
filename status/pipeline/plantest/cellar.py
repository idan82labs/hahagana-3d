#!/usr/bin/env python3
"""Ofek 3 with a car park below it: one basement storey (B01), its exact plan and its drawing; everything else comes from ofek.py and draw_ofek.py as it is.

    python3 status/pipeline/plantest/cellar.py [--out DIR]          -> DIR/truth/data/…, DIR/input/cellar_plans.pdf (DIR: buildings/cellar)

As under most office houses the basement is larger than the house: it goes on below the yard between the two wings. Concrete walls all round, the columns, lifts and
both stairs of the storeys above, two rows of columns more, bays with numbers, a ramp (15 %) along the north wall, stores, pumps, switch room, generator.
"""
import inspect, json, math, sys
from pathlib import Path
import numpy as np
from shapely.geometry import LineString, Polygon

HERE = Path(__file__).resolve().parent; sys.path.insert(0, str(HERE))
import draw_ofek as O                                                                   # noqa: E402
from cad import Plot, fonts                                                             # noqa: E402
from symbols import Blocks                                                              # noqa: E402

B, D, P = O.B, O.D, O.P
HB, T, YN = 3.20, .30, 30.00                                                            # height, outer walls, north line below the yard
PN = B.AT(YN, B.WB); OUTLINE = [B.SW, B.SE, B.NE, B.NWB, P(PN, B.WB), (0., YN)]
ROWS = {"C1": 19.90, "C2": 26.00}; WALL = .20                                           # two rows of columns below the yard; inner walls of blocks
RAMP = dict(x0=T, x1=round(T + HB / .15, 2), y0=26.10, y1=YN - T, wall=17.0)            # the top is at the west end, the bottom at x1
BAY, LONG = 2.50, 5.00


def bays():
    """number, corner at the front of the bay, direction along the front, direction into the bay"""
    X = list(B.GX.values()); out = []; e = (1., 0.); n = (0., 1.); s = (0., -1.)
    for i in range(3): out += [((X[i] + .625 + BAY * k, T + LONG), e, s) for k in (0, 1)]
    for i in range(2): out += [((X[i] + .625 + BAY * k, 12.30), e, n) for k in (0, 1)]
    for i in range(2): out += [((X[i] + .625 + BAY * k, 22.30), e, s) for k in (0, 1)]
    out += [((X[3] + .625 + BAY * k, 19.05), e, s) for k in (0, 1)]
    for p in (12.50, 18.75): out += [(P(p + .625 + BAY * k, T + LONG), tuple(B.U), tuple(-B.IN)) for k in (0, 1)]
    return out


def basement():
    s = B.Storey("B01"); h = T / 2; d_, c, X = "demising", "core", list(B.GX.values()); pi = B.AT(YN - T, B.WB - T); xi = P(pi, B.WB - T)[0]; e = "ext_solid"
    s.wall("X-S", e, (0, h), (B.SE[0], h), T); s.wall("X-E", e, P(0, h), P(B.LB, h), T); s.wall("X-BN", e, P(B.LB - h, 0), P(B.LB - h, B.WB), T); s.wall("X-BW", e, P(B.LB, B.WB - h), P(pi, B.WB - h), T); s.wall("X-N", e, (xi, YN - h), (0, YN - h), T); s.wall("X-W", e, (h, YN), (h, 0), T)
    # the core of the storeys above
    s.h("A-S", c, 7.685, 21.15, 26.25, .25); s.v("A-stairs-E", c, 23.875, 7.81, 13.65, .25); s.v("A-lift-front", c, 26.125, 7.56, 13.65, .25); s.h("A-lift-mid", c, 9.935, 24.00, 26.00, .25); s.h("A-lift-N", c, 12.185, 24.00, 26.00, .25); s.h("A-N", c, 13.825, 16.95, 26.25, .35)
    s.v("A-shelter-W", "mamad", 17.10, 7.56, 13.65, .30); s.v("A-shelter-E", "mamad", 21.00, 7.56, 13.65, .30); s.h("A-shelter-S", "mamad", 7.71, 16.95, 21.15, .30)
    s.door("A-d-shelter", "shelter", "A-shelter-S", (18.10, 7.71), .91, -1, "a"); s.door("A-d-stairs", "single", "A-S", (22.45, 7.685), 1.10, 1, "a"); s.door("A-d-elec", "double", "A-lift-front", (26.125, 12.98), 1.00, -1, h=2.10, leaf="cupboard")
    B.lifts(s, "A-lift-front"); [B.stairs(s, i, 10) for i in ("A-stairs", "B-stairs")]; s.holes = []
    B.wb(s, "B-S", c, "q", B.PST + .125, 7.56, 10.66, .25); B.wb(s, "B-E", c, "p", 7.685, B.PST, B.LB - T, .25); B.wb(s, "B-W", c, "p", 10.535, B.PST, B.LB - T, .25); s.door("B-d-stairs", "single", "B-E", P(26.35, 7.685), 1.10, 1, "a")
    B.columns(s)
    for k, y in ROWS.items():
        for i in (2, 3, 4, 5): s.column(f"col-{k}{i}", X[i - 1], y, .40)
    for i in (2, 3, 4, 5): s.column(f"col-N{i}", X[i - 1], YN - h, .60, d=T)
    # passage to the lifts, stores south of it
    s.h("K-S", d_, 5.80, 16.95, 31.55, WALL); s.v("K-W", d_, 17.05, 5.90, 7.56, WALL); s.v("K-E", d_, 31.45, 5.70, 13.07, WALL); s.h("K-N", d_, 12.97, 26.25, 31.35, WALL); s.v("K-1", d_, 18.95, T, 5.70, WALL); s.v("K-2", d_, 25.20, T, 5.70, WALL); s.v("K-3", d_, 31.45, T, 5.70, WALL)
    s.door("K-d-W", "single", "K-W", (17.05, 6.73), 1.00, 1, "a"); s.door("K-d-E", "double", "K-E", (31.45, 9.40), 1.60, -1); s.door("K-d-1", "single", "K-S", (21.60, 5.80), 1.00, -1, "a"); s.door("K-d-2", "single", "K-S", (27.80, 5.80), 1.00, -1, "a"); s.cuts.append(((26.25, 5.89), (26.25, 7.57)))
    # plant at the end of the wing
    B.wb(s, "W-S", d_, "q", 25.00, T, 5.90, WALL); B.wb(s, "W-M", d_, "q", 28.10, T, 5.70, WALL); B.wb(s, "W-E", d_, "p", 5.80, 25.10, B.LB - T, WALL); B.wb(s, "W-G", d_, "q", B.PST + .125, 10.66, 13.95, WALL); B.wb(s, "W-N", d_, "p", 13.85, 25.62, pi + .1, WALL)
    s.door("W-d-1", "single", "W-E", P(26.60, 5.80), 1.00, -1, "a"); s.door("W-d-2", "single", "W-E", P(29.70, 5.80), 1.00, -1, "a"); s.door("W-d-3", "single", "W-G", P(B.PST + .125, 12.20), 1.00, -1, "a")
    s.h("R-S", c, RAMP["y0"] - .10, T, RAMP["wall"], WALL)
    for id, kind, p, he, en, m in (("A-shelter", "mamad", (19.0, 10.6), "מרחב מוגן", "Protected space", {}), ("A-stairs", "stairs", (22.45, 8.3), "חדר מדרגות 1", "Staircase 1", {}), ("B-stairs", "stairs", P(26.2, 9.1), "חדר מדרגות 2", "Staircase 2", {}), ("A-elec", "utility", (25.0, 13.0), "ארון חשמל", "Electrical cupboard", dict(no_area=True)),
                                   ("B01-lobby", "lobby", (28.8, 9.6), "מבואת מעליות", "Elevator lobby", {}), ("B01-corridor", "corridor", (23.0, 6.6), "פרוזדור", "Corridor", dict(label=(24.6, 6.73))), ("store-1", "utility", (22.0, 2.8), "מחסן 1", "Store 1", {}), ("store-2", "utility", (28.3, 2.8), "מחסן 2", "Store 2", {}),
                                   ("pumps", "utility", P(26.55, 2.9), "חדר משאבות", "Pump room", {}), ("electric", "utility", P(29.7, 2.9), "חדר חשמל", "Switch room", {}), ("generator", "utility", P(28.6, 12.2), "חדר גנרטור", "Generator", {}), ("parking", "parking", (15.0, 9.2), "חניון", "Car park", {})): s.room(id, kind, p, he, en, **m)
    s.extra = dict(z_datum=-HB, ramps=[dict(id="ramp", poly=[[RAMP["x0"], RAMP["y0"]], [RAMP["x1"], RAMP["y0"]], [RAMP["x1"], RAMP["y1"]], [RAMP["x0"], RAMP["y1"]]], up=[-1, 0], slope=.15)], bays=[[B.P3(np.array(o) + np.array(u) * a + np.array(v) * b) for a, b in ((0, 0), (BAY, 0), (BAY, LONG), (0, LONG))] for o, u, v in bays()])
    s.finish(OUTLINE, B.ring_in(OUTLINE, [T] * 6), OUTLINE); return s


def levels():
    L = O_levels(); L["levels"].insert(0, dict(id="B01", ffl=-HB, h=HB, role="basement", plan="B01", facade="basement", name_he="קומת מרתף", name_en="Basement")); return L


def ground():
    """the entrance floor has stairs and lifts from below now"""
    s = O_ground(); t = B.Storey("L01"); [B.stairs(t, i, 12, 10) for i in ("A-stairs", "B-stairs")]; s.holes = t.holes + [[B.P3(p) for p in e["shaft"]] for e in s.lifts]; return s


def chains(M, s, lay=()):
    if s.level != "B01": return O_chains(M, s, lay)
    from chains import through
    C, X = [], list(B.GX.values()); row = lambda pts, at, ang, ext=None: C.append(dict(pts=pts, at=at, ang=ang, ext=ext)); Y = [*B.GY.values(), *ROWS.values()]; a, b = 75., 165.; gp = list(B.GP.values()); W = B.SE[0]
    row([(0, 0)] + [(v, 0) for v in X] + [(W, 0)], (0, -2.1), 0); row([(0, 0), (W, 0)], (0, -2.9), 0); row([(0, 0)] + [(0, v) for v in Y] + [(0, YN)], (-2.1, 0), 90); row([(0, 0), (0, YN)], (-2.9, 0), 90)
    row([(0, YN)] + [(v, YN) for v in X[1:5]] + [P(PN, B.WB)], (0, YN + 2.1), 0); row([P(0, 0)] + [P(v, 0) for v in gp] + [P(B.LB, 0)], P(0, -2.1), a); row([P(0, 0), P(B.LB, 0)], P(0, -2.9), a); row([P(B.LB, 0), P(B.LB, B.WB)], P(B.LB + 2.1, 0), b); row([P(B.LB, B.WB), P(PN, B.WB)], P(0, B.WB + 1.3), a)
    def inner(p, q, ang): v = through(M, s, list(lay), p, q); u = (np.array(q, float) - p) / math.dist(p, q); row([tuple(np.array(p) + u * k) for k in v], p, ang, 1.2)
    inner((0, 5.05), (37.7, 5.05), 0); inner((9.4, 0), (9.4, YN), 90); inner(P(22.6, 0), P(22.6, 14.0), b); inner(P(0, 4.9), P(B.LB, 4.9), a); inner((23.0, 0), (23.0, YN), 90); return C


O_levels, O_ground, O_chains = B.levels, B.ground, B.chains; B.levels, B.chains, D.chains = levels, chains, chains; B.FLOORS = dict(B01=basement, L00=ground, L01=B.floor1, L02=B.floor2, L03=B.roof); D.FFL["B01"] = -HB


# ------------------------------------------------------------------ the drawing
def again(mod, name, *pairs):
    """a function of draw_ofek.py or draw.py with some words changed"""
    t = inspect.getsource(getattr(mod, name)) if mod is O else SRC[name]
    for a, b in pairs:
        if a not in t: raise SystemExit(f"{name}: not found: {a}")
        t = t.replace(a, b)
    exec(compile(t, f"cellar.{name}", "exec"), mod.__dict__)


SRC = {k: inspect.getsource(getattr(D, k)) for k in ("stair",)}
again(D, "stair", ('g, roof = s.level == "L00"', 'g, roof = s.level == "B01"'), ("h = B.H0 if g else B.H1", 'h = {"B01": 3.2, "L00": B.H0}.get(s.level, B.H1)'))
O.HB, O.YN = HB, YN
again(O, "section", ("conc = [box(-.4, -.30, H + .4, 0)]", "conc = [box(0, -.30, H, 0), box(H, -.75, YN, -.45), box(-.4, -HB - .40, YN + .4, -HB), box(0, -HB, .30, 0), box(YN - .30, -HB, YN, -.45), box(H - .35, -HB, H, 0)]"), ("pit = -1.40", "pit = -HB - 1.40"), ("+ [box(-.15, -1.1, .5, -.3), box(H - .5, -1.1, H + .15, -.3), box(0, ROOF - .02, .25, TOP)]", "+ [box(0, ROOF - .02, .25, TOP)]"),
      ("for a, b in ((-6, -.4), (H + .4, H + 5)):", "d.line('A-PART', (H, -.15), (YN, -.15)); d.fill('A-WALL-PATT', box(5.7, -HB, 5.9, -.30)); d.outline('A-WALL', box(5.7, -HB, 5.9, -.30)); [d.text('A-ROOM-NAME', (y, -HB + 1.35), w, 2.0) for y, w in ((3.0, 'מחסן 1'), (6.73, 'פרוזדור'), (20.5, 'חניון'))]; d.text('A-ROOM-NAME', (20.5, -HB + .75), 'קומת מרתף / BASEMENT', 1.6)\n    for a, b in ((-6, 0), (YN, YN + 5)):"),
      ("x = H + 1.2", "x = YN + 1.2"), ("D.mark(d, -2.6, ROOF, e=-1)", "D.mark(d, -2.6, ROOF, e=-1); D.mark(d, -2.6, -HB, e=-1); D.mark(d, x + 2.2, -HB); d.dim((0, -HB), (0, -.30), (-1.6, 0), 90, 3, 1.6); d.dim((0, -.30), (0, 0), (-1.6, 0), 90, 3, 1.6); d.dim((YN, -HB), (YN, 0), (x + 1.4, 0), 90, 3)"),
      ("d.dim((0, 0), (H, 0), (0, -2.6), 0, 3)", "d.dim((0, 0), (H, 0), (0, -5.6), 0, 3); d.dim((H, 0), (YN, 0), (0, -5.6), 0, 3)"), ("(y, -3.6)", "(y, -6.4)"), ("(y, -4.02)", "(y, -6.82)"), ("D.mark(d, x + 2.2 + e, z)", "D.mark(d, x + 2.2 + e + (6 if z == pit else 0), z)"))
again(O, "elevation", ("d.line(\"S-GRID\", (0, -2.4), (0, -.3));", "d.line('A-STRS-HIDN', (x0, -.3), (x0, -HB - .4), (X, -HB - .4), (X, -.3)); d.line('A-STRS-HIDN', (x0, -HB), (X, -HB)); D.mark(d, X + 1.6, -HB); d.dim((X, -HB), (X, 0), (X + 1.0, 0), 90, 3); d.line(\"S-GRID\", (0, -2.4), (0, -.3));"), ("(p, -2.4)", "(p, -4.6)"), ("(p, -2.82)", "(p, -5.02)"))


def cellar_sheet(s, bl):
    """the basement as the storeys above it are drawn; its outer walls are concrete"""
    kinds = [w["kind"] for w in s.walls]
    for w in s.walls: w["kind"] = "core" if w["kind"] == "ext_solid" else w["kind"]
    O.D.B.OUTLINE, own = [(-99, -99), (-98, -99), (-98, -98)], B.OUTLINE                   # no stone facing here
    try: d = D.plan(s, bl, below=10)
    finally: B.OUTLINE = own; [w.update(kind=k) for w, k in zip(s.walls, kinds)]
    for i, (o, u, v) in enumerate(bays()):
        q = lambda a, b: tuple(np.array(o) + np.array(u) * a + np.array(v) * b); d.line("C-ROAD", q(0, 0), q(0, LONG)); d.line("C-ROAD", q(BAY, 0), q(BAY, LONG)); a = math.degrees(math.atan2(u[1], u[0])); d.text("A-ANNO", q(BAY / 2, 1.2), str(i + 1), 2.5, a)
        if i == 14: d.text("A-ANNO", q(BAY / 2, 2.6), "חניית נכים", 1.8, a)
    r = RAMP; y = (r["y0"] + r["y1"]) / 2; dash = lambda *p: d.line("A-STRS-HIDN", *p); cut = r["x1"] - 1.2 / .15
    d.line("A-STRS", (r["wall"], r["y0"] - .20), (r["x1"], r["y0"] - .20)); d.line("A-STRS", (r["wall"], r["y0"]), (r["x1"], r["y0"])); d.line("A-STRS", (r["x1"], r["y0"]), (r["x1"], r["y1"])); d.line("A-STRS", (r["x1"] - 3.0, r["y0"]), (r["x1"] - 3.0, r["y1"]))
    d.line("A-STRS", (cut + .5, r["y0"]), (cut - .5, r["y1"])); d.line("A-STRS", (cut + .7, r["y0"]), (cut - .3, r["y1"])); dash((r["x0"] + 3.0, r["y0"]), (r["x0"] + 3.0, r["y1"])); D.arrow(d, np.array((r["x1"] - .6, y)), np.array((r["x0"] + 1.2, y))); d.text("A-ANNO", (17.6, y + .45), "רמפה 15%", 2.5); d.text("A-ANNO", (r["x1"] + .9, y), "עלייה", 1.8)
    d.line("A-OVHD", (0, B.DA), B.RE, P(PN, B.WB)); d.text("A-ANNO", (22.0, 14.25), "קו קומה מעל", 1.4)
    own, B.DA = B.DA, YN
    try: O.axes(d)
    finally: B.DA = own
    for k, y in ROWS.items(): d.line("S-GRID", (-4.1, y), (28.6 if k == "C1" else 30.4, y)); d.circle("S-GRID-IDEN", (-4.52, y), .42); d.text("S-GRID-IDEN", (-4.52, y), {"C1": "G", "C2": "H"}[k], 3.0)
    return D.dimension(d, s)


def labels(d, s, old):
    """draw.py puts the level mark of a storey to a place it knows; here it stands in the lobby"""
    if s.level != "B01": return O_labels(d, s, old)
    own, s.level = s.level, "L00"; keep, D.FFL["L00"] = D.FFL["L00"], -HB
    try: O_labels(d, s, old)
    finally: s.level = own; D.FFL["L00"] = keep


O_labels, D.labels = D.labels, labels


def pdf(path):
    from reportlab.pdfgen import canvas
    fonts(); path.parent.mkdir(parents=True, exist_ok=True); c = canvas.Canvas(str(path), pageCompression=1, invariant=1); c.setTitle("Ofek 3"); c.setAuthor("Sample Studio Architects"); F = B.build(); bl = Blocks(D.size); lean = B.BEARING - 90
    d = D.sheet("A-001", "תכנית העמדה", "Site plan", 250, 0); p = Plot(c, *O.A1); p.place(O.site(), (270, 215), 250); D.bar(d, (30, 20), 250); D.title(d, (330, 40), "תכנית העמדה", "Site plan", 250); p.place(d, (0, 0), 1000); c.showPage()
    for lv, no, he, en in [("B01", "A-100", "תכנית קומת מרתף / חניון", "Basement plan / car park"), *O.SHEETS]:
        d = cellar_sheet(F[lv], bl) if lv == "B01" else O.floor(F, lv, bl); q = D.sheet(no, he, en, 100, lean, revision=2 if lv != "L03" else 1); D.bar(q, (30, 20), 100); D.title(q, (330, 54), he, en, 100); D.key(q, (O.A1[0] - 10 - O.STRIP + 56, 432)); p = Plot(c, *O.A1); p.place(d, (108, 134), 100, blocks=bl); p.place(q, (0, 0), 1000); c.showPage()
    for no, he, en, f, at in (("A-201", "חתך א-א", "Section A-A", O.section, (150, 190)), ("A-301", "חזית מזרחית", "East elevation", O.elevation, (200, 190))):
        q = D.sheet(no, he, en, 100, None); D.bar(q, (30, 20), 100); D.title(q, (330, 62), he, en, 100); p = Plot(c, *O.A1); p.place(f(), at, 100); p.place(q, (0, 0), 1000); c.showPage()
    c.save(); return path


def main():
    out = Path(sys.argv[sys.argv.index("--out") + 1]) if "--out" in sys.argv else B.REPO / "buildings/cellar"; q = pdf(out / "input/cellar_plans.pdf"); print(q, q.stat().st_size // 1024, "KB"); sys.argv = [sys.argv[0], "--out", str(out / "truth")]; B.main()


if __name__ == "__main__": main()
