#!/usr/bin/env python3
"""Draws Ofek 3 with the hand of draw.py: the same office, another building.

    python3 status/pipeline/plantest/draw_ofek.py [pdf] [dxf] [--out buildings/ofek3/input]          -> ofek3_plans.pdf, alternatives/ofek3_floors.dxf

The functions of draw.py are used as they are; only what knows the shape of Hadas 5 (axes, chains, section, elevation, site, fixed text places) is new here.
"""
import inspect, json, math, sys
from pathlib import Path
import numpy as np
from shapely.geometry import LineString, Point, Polygon, box
from shapely.ops import unary_union

HERE = Path(__file__).resolve().parent; sys.path.insert(0, str(HERE))
import ofek as B                                                                        # noqa: E402
sys.modules["hadas"] = B; B.ENTRY = (0, 0, 0)
import draw as D                                                                        # noqa: E402
from cad import Dwg, Plot, Dxf, T, fonts                                                # noqa: E402
from symbols import Blocks                                                              # noqa: E402

P, PQ, Z = B.P, B.PQ, [l["ffl"] for l in B.levels()["levels"]]; ROOF = Z[-1]; TOP = ROOF + 1.10


def patch(name, *pairs):
    """a function of draw.py with some words changed"""
    t = inspect.getsource(getattr(D, name))
    for a, b in pairs:
        if a not in t: raise SystemExit(f"draw.{name}: not found: {a}")
        t = t.replace(a, b)
    exec(compile(t, f"draw.{name}", "exec"), D.__dict__)


CANOPY = [P(8.9, 0), P(8.9, -1.6), P(12.35, -1.6), P(12.35, 0)]
D.CANOPY = CANOPY; D.B = B; D.chains = B.chains
patch("plan", ('x0, x1, y = B.ENTRY; d.line("A-OVHD", (x0, 0), (x1, 0)); d.text("A-ANNO", ((x0 + x1) / 2, .22), "קו קומה מעל", 1.4)', 'd.line("A-OVHD", *CANOPY); d.text("A-ANNO", B.P(10.6, -1.85), "קו גגון מעל", 1.4, 75)'))
patch("labels", ('{"L00": (20.2, 7.95), "L01": (22.35, 7.35), "L02": (22.35, 7.35), "L04": (24.2, 7.3), "L05": (27.6, 7.0)}[s.level]', '{"L00": (29.0, 8.3), "L01": (29.0, 8.3), "L02": (29.0, 8.3), "L05": (17.0, 9.0)}[s.level]'), ("FFL[s.level], extra=FFL[\"L03\"] if s.level == \"L02\" else None", "FFL[\"L03\" if s.level == \"L05\" else s.level]"))
patch("furniture", ('d.circle("A-OVHD", (14.72, 9.86), .75)', 'd.circle("A-OVHD", (14.45, 9.05), .75)'))


def lift(d, e, s):
    """cabin with its diagonals and the counterweight behind it, for a door on any side"""
    c = [np.array(p) for p in e["car"]]; d.line("A-LIFT", *c, close=True).line("A-LIFT", c[0], c[2]).line("A-LIFT", c[1], c[3]); m = (c[2] + c[3]) / 2; v = D.U(c[0], c[3]); u = D.N(v); d.line("A-LIFT", *(m + u * a + v * b for a, b in ((-.45, .12), (.45, .12), (.45, .30), (-.45, .30))), close=True)
    if s.level != "L05": d.text("A-ANNO", (c[0] + c[1]) / 2 - v * -.28, f"מעלית {e['id'][1:]}", 1.5, 90)


def roof_things(d, s, rooms):
    for q in s.structures:
        if q["kind"] == "walkway": g = LineString(q["path"]).buffer(q["w"] / 2, cap_style=2, join_style=2); d.outline("A-ROOF-FINE", g); d.hatch("A-ROOF-FINE", g, .30, 90, "LINE")
        elif "poly" in q:
            d.line("M-EQPM", *q["poly"], close=True); p = np.array(q["poly"])
            if q["kind"] == "pv": [d.line("A-ROOF-FINE", p[1] + (p[2] - p[1]) * k / 8, p[0] + (p[3] - p[0]) * k / 8) for k in range(1, 8)]
            else: d.line("M-EQPM", p[0], p[2]).line("M-EQPM", p[1], p[3]); d.text("A-ANNO", p.mean(0) + (0, .28), "VRF" if q["id"].startswith("vrf") else 'יט"א', 1.5)
    d.text("A-ANNO", P(24.4, 4.0), "קולטים פוטו-וולטאיים", 1.8, -15); d.text("A-ANNO", (8.3, 10.85), "מסתור מערכות h=190", 1.6)
    for x, y in ((1.2, 1.4), (17.0, 1.4), P(4.5, 1.6), P(23.0, 12.2), (18.0, 12.6)): d.circle("P-SANR", (x, y), .10).circle("P-SANR", (x, y), .05); d.text("A-ANNO", (x + .6, y), "מ.ג.", 1.4)
    for a, b in (((9.0, 2.9), (1.8, 1.7)), ((9.4, 2.9), (16.4, 1.7)), (P(12.2, 4.6), P(5.2, 2.0)), (P(16.0, 10.4), P(22.2, 12.0)), ((14.6, 11.6), (17.5, 12.4))): D.arrow(d, np.array(a), np.array(b), "A-ROOF-FINE"); c = (np.array(a) + b) / 2; d.text("A-ANNO", c + (0, .3), "2%", 1.5)
    d.text("A-ANNO", (23.0, .55), "מעקה בנוי h=110", 1.5)


D.lift, D.roof_things = lift, roof_things
CUT = 24.30


def axes(d):
    r = .42; b = lambda p, k: d.circle("S-GRID-IDEN", p, r) and d.text("S-GRID-IDEN", p, k, 3.0)
    for k, x in B.GX.items(): y = B.DA + 3.0 if x < 26 else 7.4; d.line("S-GRID", (x, -4.1), (x, y)); b((x, -4.1 - r), k); x < 26 and b((x, y + r), k)
    for k, y in B.GY.items(): x = {"A": 36.8, "B": 33.4, "C": 26.6}[k]; d.line("S-GRID", (-4.1, y), (x, y)); b((-4.1 - r, y), k)
    for k, p in B.GP.items(): q = B.WB + 3.0 if p > 12 else 7.4; d.line("S-GRID", P(p, -4.1), P(p, q)); b(P(p, -4.1 - r), k); p > 12 and b(P(p, q + r), k)
    for k, q in B.GQ.items(): d.line("S-GRID", P({"D": .6, "E": 4.2, "F": 10.6}[k], q), P(B.LB + 3.4, q)); b(P(B.LB + 3.4 + r, q), k)
    for y, e in ((-6.0, 1), (B.DA + 5.2, -1)): d.line("A-ANNO-SECT", (CUT, y), (CUT, y + e * 1.2)); d.fill("A-ANNO", [(CUT - .55, y), (CUT, y + .22), (CUT, y - .22)]); d.text("A-ANNO", (CUT + .5, y), "A", 4.0, 0, "m", "bold")
    return d


def section():
    """A-A through an office on the street-free side, the corridor and both lifts; y of the plan runs to the right"""
    d = Dwg(); H, S, C, SO = B.DA, B.SLAB, B.CEIL, B.SOLID; tops = Z[1:]; conc = [box(-.4, -.30, H + .4, 0)] + [box(SO, z - S, H - SO, z) for z in tops] + [box(7.56, ROOF + B.HROOF - .22, H, ROOF + B.HROOF)]; pit = -1.40
    walls = [(7.56, 7.81), (9.81, 10.06), (12.06, 12.31)]; conc += [box(7.36, pit - .4, 12.51, pit)] + [box(a, pit, b, ROOF + B.HROOF) for a, b in walls] + [box(-.15, -1.1, .5, -.3), box(H - .5, -1.1, H + .15, -.3), box(0, ROOF - .02, .25, TOP)]
    m = unary_union(conc).difference(unary_union([box(7.81, pit, 9.81, ROOF + B.HROOF - .22), box(10.06, pit, 12.06, ROOF + B.HROOF - .22)])); d.fill("S-CONC-PATT", m); d.outline("S-CONC", m)
    ext = [box(H - SO, 0, H, ROOF + B.HROOF)]
    for i, z in enumerate(Z[:-1]): ext += [box(0, z if i else -.02, SO, z + 1.0), box(0, z + 2.6, SO, Z[i + 1] + .001)]
    ext = unary_union(ext).difference(m); d.hatch("A-WALL-EXT-PATT", ext, .12, 45); d.outline("A-WALL-EXT", ext)
    for i, z in enumerate(Z[:-1]):
        t = Z[i + 1]; q = box(5.74, z, 5.86, t - S); d.fill("A-WALL-PATT", q); d.outline("A-WALL", q); c = z + (C if i else 3.2)
        for y in (.10, .17): d.line("A-GLAZ", (y, z + 1.0), (y, z + 2.6))
        for y in (0, SO): d.line("A-DOOR-SWING", (y, z + 1.0), (y, z + 2.6))
        for a, b in ((SO, 5.74), (5.86, 7.56)): d.line("A-PART", (a, c), (b, c)).line("A-ROOF-FINE", (a, c + .03), (b, c + .03))
        for y, w in ((3.0, ("משרד 003", "משרד 103", "משרד 202")[i]), (6.71, "פרוזדור"), (13.0, "חשמל")): d.text("A-ROOM-NAME", (y, z + 1.35), w, 2.2 if y < 5 else 1.6)
        lab = B.LEVELS[i]; d.text("A-ROOM-NAME", (3.0, z + .75), f"{lab[5]} / {lab[6].upper()}", 1.6)
    for a, z in ((7.81, Z[1]), (10.06, 0)): d.rect("A-LIFT", a + .2, z, a + 1.8, z + 2.3).line("A-LIFT", (a + .2, z), (a + 1.8, z + 2.3)).line("A-LIFT", (a + .2, z + 2.3), (a + 1.8, z)); d.line("A-STRS-HIDN", (a + 1.0, z + 2.3), (a + 1.0, ROOF + 2.2))
    d.text("A-ANNO", (8.8, Z[2] + 1.6), "פיר מעלית", 1.7, 90); d.text("A-ROOM-NAME", (3.6, ROOF + .55), "גג", 2.0)
    for a, b in ((-6, -.4), (H + .4, H + 5)): d.line("A-GRND", (a, -.15), (b, -.15)); d.hatch("A-ROOF-FINE", box(a, -.65, b, -.15), .18, 45)
    x = H + 1.2
    for z in Z: D.mark(d, x + 2.2, z)
    for z, e in ((TOP, 0), (ROOF + B.HROOF, 0), (-.15, 2.4), (pit, 0)): D.mark(d, x + 2.2 + e, z)
    for a, b in zip([0, *tops], [*tops, ROOF + B.HROOF]): d.dim((H, a), (H, b), (x + 1.4, 0), 90, 3)
    d.dim((H, 0), (H, TOP), (x + .4, 0), 90, 3)
    for i, z in enumerate(Z[:-1]):
        pts = [z, z + (C if i else 3.2), Z[i + 1] - S, Z[i + 1]]
        for a, b in zip(pts, pts[1:]): d.dim((0, a), (0, b), (-1.6, 0), 90, 3, 1.6)
        D.mark(d, -2.6, z, e=-1)
    D.mark(d, -2.6, ROOF, e=-1); d.dim((0, 0), (H, 0), (0, -2.6), 0, 3)
    for k, y in B.GY.items(): d.line("S-GRID", (y, -3.6), (y, ROOF + 4.0)); d.circle("S-GRID-IDEN", (y, -4.02), .42); d.text("S-GRID-IDEN", (y, -4.02), k, 3.0)
    return d


def elevation():
    """street front seen square on; the south front is seen foreshortened at the left"""
    d = Dwg(); X, x0 = B.LB, -B.SE[0] * B.U[0]; k = B.U[0]; d.line("A-GRND", (x0 - 5, -.15), (X + 6, -.15)); d.line("A-ELEV-HEVY", (0, -.15), (0, TOP), (X, TOP), (X, -.15)); d.line("A-ELEV", (0, TOP), (x0, TOP), (x0, -.15)); d.line("A-ELEV-FINE", (x0, TOP - .12), (X, TOP - .12)); d.rect("A-ELEV", X - .35, -.15, X, TOP)
    dd = [(2.85, 4.65), (9.425, 11.825), (16.60, 18.40), (26.60, 28.40)]; xs = [.03] + [B.M * i for i in range(1, 25)] + [X - .38]
    for i, z in enumerate(Z[:-1]):
        t = Z[i + 1]; d.line("A-ELEV", (0, t), (X - .35, t)); hs = (2.5, 3.78) if i == 0 else (1.0, 2.7)
        for h in hs: d.line("A-ELEV", (0, z + h), (X - .35, z + h)).line("A-ELEV-FINE", (0, z + h + .06), (X - .35, z + h + .06))
        for x in xs:
            if i == 0 and any(a + .05 < x < b - .05 for a, b in dd): continue
            d.line("A-ELEV", (x - .03, z), (x - .03, t)).line("A-ELEV", (x + .03, z), (x + .03, t))
        if i: d.hatch("A-ELEV-FINE", box(0, z + 2.76, X - .35, t), .20, 0, "LINE")
        for x in B.SX: a, b = x0 + (x - .875) * k, x0 + (x + .875) * k; d.rect("A-ELEV-FINE", a, z + 1.0, b, z + 2.6)
        d.line("A-ELEV-FINE", (x0, t), (0, t))
    for a, b in dd: d.rect("A-ELEV", a, 0, b, 2.4); d.line("A-ELEV", ((a + b) / 2, 0), ((a + b) / 2, 2.4))
    d.rect("A-ELEV-HEVY", 8.9, 2.72, 12.35, 2.95); d.text("A-ANNO", (10.62, 3.3), "אופק 3", 2.8, 0, "m", "serif")
    for t, x in (("ביסטרו", 3.75), ("אולם תצוגה", 17.5), ("מרפאת שיניים", 27.5)): d.text("A-ANNO", (x, 3.1), t, 2.2, 0, "m", "serif")
    h = [PQ(x, y)[0] for x in (20.90, 26.25) for y in (7.56, 14.0)]; s = [PQ(x, y)[0] for x in (B.PLANT[0] - .05, B.PLANT[1] + .05) for y in (B.PLANT[2] - .05, B.PLANT[3] + .05)]
    for a, b in ((min(h), max(h)), (B.PST, X)): d.line("A-ELEV", (a, TOP), (a, ROOF + B.HROOF), (b, ROOF + B.HROOF), (b, TOP)); d.line("A-ELEV-FINE", (a, ROOF + B.HROOF - .15), (b, ROOF + B.HROOF - .15))
    d.line("A-ELEV", (min(s), TOP), (min(s), ROOF + 1.9), (min(h), ROOF + 1.9)); [d.line("A-ELEV-FINE", (x, TOP), (x, ROOF + 1.9)) for x in np.arange(min(s) + .15, min(h), .2)]
    for z in (*Z, TOP, ROOF + B.HROOF): D.mark(d, X + 1.6, z)
    D.mark(d, X + 4.0, -.15)
    for a, b in zip(Z, Z[1:]): d.dim((X, a), (X, b), (X + 1.0, 0), 90, 3)
    for a, b in ((0, 1.0), (1.0, 2.7), (2.7, 3.4)): d.dim((x0, Z[1] + a), (x0, Z[1] + b), (x0 - 1.2, 0), 90, 3, 1.6)
    for k_, p in B.GP.items(): d.line("S-GRID", (p, -2.4), (p, -.3)); d.circle("S-GRID-IDEN", (p, -2.82), .42); d.text("S-GRID-IDEN", (p, -2.82), k_, 3.0)
    d.line("S-GRID", (0, -2.4), (0, -.3)); D.tree(d, (22.4, 0), 0); D.tree(d, (-5.2, 0), 0); D.person(d, (13.4, -.15)); D.person(d, (7.2, -.15)); d.text("A-ANNO", (20.2, ROOF + 1.6), "קיר מסך אלומיניום, מודול 125", 1.8); return d


def site():
    d = Dwg(); o = B.frames()["local_EN_origin"]; E0, N0 = o["itm_E0"], o["itm_N0"]; m = T.of((0, 0), 90 - B.BEARING); g = lambda *p: [m(q) for q in p]; w = lambda *pq: g(*(P(*q) for q in pq)); O = B.OUTLINE; rot = m.rot; rb = rot + 75
    d.line("C-PROP", *g((-6, -7), P(-9.5, -7)), *w((41, -7), (41, 20)), *g((-6, 30)), close=True); d.fill("A-WALL-PATT", g(*O), (.86, .86, .86)); d.hatch("A-ROOF-FINE", Polygon(g(*O)), .9, 45 + rot); d.line("A-WALL-EXT", *g(*O), close=True)
    d.line("A-PART", *g((20.9, 7.56), (26.25, 7.56), (26.25, 14.0), (20.9, 14.0)), close=True); d.line("A-PART", *w((B.PST, 7.56), (B.LB, 7.56), (B.LB, 10.66), (B.PST, 10.66)), close=True); a, b, c, e = B.PLANT; d.line("A-PART", *g((a, c), (b, c), (b, e), (a, e)), close=True)
    for q in (-10.0, -10.6, -18.0, -18.6): d.line("C-ROAD", *w((-24, q), (60, q)))
    d.line("A-ROOF-FINE", *w((-24, -14.3), (60, -14.3))); d.text("A-ANNO", m(P(46, -15.6)), "דרך האופק", 4.0, rb, "m", "serif"); d.text("A-ANNO", m(P(24, -8.6)), "מדרכה", 2.4, rb)
    for i in range(9): x = 2.0 + 2.5 * i; d.line("C-ROAD", *g((x, 28.6), (x, 23.6)))
    d.line("C-ROAD", *g((2.0, 28.6), (22.0, 28.6))); d.text("A-ANNO", m((12.0, 21.6)), "חניה 8 מקומות", 2.6, rot); d.text("A-ANNO", m((21.0, 18.2)), "חצר", 2.6, rot)
    for q in ((-3.6, 3), (-3.6, 10), (4, 17.2), (10, 17.4), (16, 17.0), (3, -4.0), (12, -4.0), (21, -4.0), (30, -4.0), P(37, 3), P(37, 11), P(3, -4.2), P(20, -4.2), P(33, -4.2)): D.tree(d, m(q), 1.8)
    for q, he in (([(-34, -4), (-14, -4), (-14, 18), (-34, 18)], "מבנה קיים"), ([(4, -34), (32, -34), (32, -17), (4, -17)], "מבנה קיים"), ([P(4, -40), P(30, -40), P(30, -25), P(4, -25)], "מבנה קיים")): d.line("C-NEIG", *g(*q), close=True); d.hatch("C-NEIG", Polygon(g(*q)), 1.5, 45); d.text("A-ANNO", m(np.mean(q, 0)), he, 2.6, rot)
    d.fill("A-ANNO", w((10.625, .2), (9.8, -1.6), (11.45, -1.6))); d.text("A-ANNO", m(P(10.625, -2.7)), "כניסה ראשית", 2.2, rb); d.text("A-ROOM-NAME", m((12.0, 9.0 - 6.2)), "אופק 3", 5.0, rot, "m", "bold"); d.text("A-ROOM-NAME", m((17.6, 11.6)), "3 קומות + גג", 2.8, rot); d.text("A-ANNO", m((30, 3)), "±0.00 = +61.80", 2.4, rot, "m", "bold")
    for a, b, at, r in (((0, 0), (0, -7), (4.0, -3), 90), ((-6, 7), (0, 7), (0, 7), 0), ((0, 0), (37.7, 0), (0, -3.0), 0), ((0, 0), (0, 14), (-1.4, 0), 90), (P(0, 0), P(31.6, 0), P(0, -3.2), 75), (P(18, 0), P(18, -7), P(18, 0), 165)): d.dim(m(a), m(b), m(at), r + rot, 2, 2.0)
    for i in range(-1, 4):
        for j in range(-1, 3): x, y = 25 * i - (E0 % 25) + 25 - 25, 25 * j - (N0 % 25) + 25; d.line("C-GRID", (x - .9, y), (x + .9, y)).line("C-GRID", (x, y - .9), (x, y + .9)); j == -1 and d.text("C-GRID", (x + .3, y - 1.6), f"{E0 + x:.0f}", 1.8); i == -1 and d.text("C-GRID", (x - 3.4, y + .1), f"{N0 + y:.0f}", 1.8)
    return d


patch("sheet", ("הדס 5\", 11", "אופק 3\", 11"), ("בניין משרדים, רחוב ההדס 5", "בניין משרדים, דרך האופק 3"), ("OFFICE BUILDING, 5 HAHADAS STREET", "OFFICE BUILDING, 3 HAOFEK ROAD"), ("18.09.2024", "02.02.2025"))
patch("key", ("k = 1.6", "k = 1.3"))
D.REV = [("0", "03.11.2024", "לעיון"), ("1", "22.12.2024", "למכרז"), ("2", "02.02.2025", "לביצוע")]
SHEETS = [("L00", "A-101", "תכנית קומת כניסה", "Entrance floor plan"), ("L01", "A-102", "תכנית קומה ראשונה", "First floor plan"), ("L02", "A-103", "תכנית קומה שנייה", "Second floor plan"), ("L03", "A-104", "תכנית גג", "Roof plan")]
A1, STRIP = D.A1, D.STRIP


def floor(F, lv, bl):
    s = F[lv]; own = s.level; s.level = "L05" if lv == "L03" else lv
    try: d = axes(D.plan(s, bl, below=12 if lv == "L01" else 10))
    finally: s.level = own
    return D.dimension(d, s)


def pdf(path):
    from reportlab.pdfgen import canvas
    fonts(); path.parent.mkdir(parents=True, exist_ok=True); c = canvas.Canvas(str(path), pageCompression=1, invariant=1); c.setTitle("Ofek 3"); c.setAuthor("Sample Studio Architects"); F = B.build(); bl = Blocks(D.size); lean = B.BEARING - 90
    d = D.sheet("A-001", "תכנית העמדה", "Site plan", 250, 0); p = Plot(c, *A1); p.place(site(), (270, 215), 250); D.bar(d, (30, 20), 250); D.title(d, (330, 40), "תכנית העמדה", "Site plan", 250); p.place(d, (0, 0), 1000); c.showPage()
    for lv, no, he, en in SHEETS:
        d = floor(F, lv, bl); q = D.sheet(no, he, en, 100, lean, revision=2 if lv != "L03" else 1); D.bar(q, (30, 20), 100); D.title(q, (330, 54), he, en, 100); D.key(q, (A1[0] - 10 - STRIP + 56, 432)); p = Plot(c, *A1); p.place(d, (108, 134), 100, blocks=bl); p.place(q, (0, 0), 1000); c.showPage()
    for no, he, en, f, at in (("A-201", "חתך א-א", "Section A-A", section, (240, 190)), ("A-301", "חזית מזרחית", "East elevation", elevation, (200, 190))):
        q = D.sheet(no, he, en, 100, None); D.bar(q, (30, 20), 100); D.title(q, (330, 62), he, en, 100); p = Plot(c, *A1); p.place(f(), at, 100); p.place(q, (0, 0), 1000); c.showPage()
    c.save(); return path


def dxf(path):
    F = B.build(); bl = Blocks(D.size); L = [floor(F, lv, bl) for lv, *_ in SHEETS]; x = Dxf(bl)
    for i, (d, (lv, no, he, en)) in enumerate(zip(L, SHEETS)): d.text("A-ANNO", (18.0, -8.4), he, 6.0, 0, "m"); d.text("A-ANNO", (18.0, -9.6), en.upper(), 3.5, 0, "m"); x.place(d, (70 * i, 0))
    path.parent.mkdir(parents=True, exist_ok=True); x.doc.header["$PROJECTNAME"] = "Ofek 3"; x.doc.saveas(path); return path


def main():
    a = [x for x in sys.argv[1:] if x in ("pdf", "dxf")] or ["pdf", "dxf"]; out = Path(sys.argv[sys.argv.index("--out") + 1]) if "--out" in sys.argv else B.REPO / "buildings/ofek3/input"
    for k, f, to in (("pdf", pdf, "ofek3_plans.pdf"), ("dxf", dxf, "alternatives/ofek3_floors.dxf")):
        if k in a: q = f(out / to); print(q, q.stat().st_size // 1024, "KB")


if __name__ == "__main__": main()
