#!/usr/bin/env python3
"""Hadas 5 a third time, as the long permit sheet of a building office ("garmoshka"): one page 2.9 m long with all storeys in a row, section and front beside them, 1:100.

    python3 status/pipeline/plantest/draw_c.py [--out buildings/hadas5/input/alternatives]          -> hadas5_permit_sheet.pdf, hadas5_permit_pages.pdf (the same floors, each on a page of its own)

A third hand: walls are solid colours without edges (concrete green, blocks orange, columns the same green as the concrete); every arc and circle is a chain of short lines, as many CAD
exports leave them; door leaves are thin rectangles, doors and windows carry a number in a circle or a diamond (their sizes stand in a list elsewhere); posts of the curtain wall are small black
rectangles with one line of glass; steps are numbered; furniture is drawn; dimensions in centimetres on all four sides; Hebrew only; a table of areas and a list of doors at the end of the sheet.
"""
import math, sys
from pathlib import Path
import numpy as np
from shapely.geometry import LineString, Polygon
from shapely.ops import unary_union

HERE = Path(__file__).resolve().parent; sys.path.insert(0, str(HERE))
import hadas as B                                                                       # noqa: E402
import cad                                                                              # noqa: E402
from cad import LAYERS, Dwg, Plot                                                       # noqa: E402
from draw import N, U, arrow, elevation, furniture, openings, roof_things, section, size          # noqa: E402
from symbols import Blocks                                                              # noqa: E402

G = cad.GREY; INK, BLUE = G(0), (.10, .20, .55)
LAYERS.update({"C-LINE": (.18, INK, None, 7), "C-FINE": (.09, INK, None, 7), "C-DOOR": (.13, BLUE, None, 5), "C-GLAS": (.13, (.0, .45, .65), None, 4), "C-MARK": (.09, (.65, .0, .0), None, 1), "C-DASH": (.09, INK, (2, 1.2), 7), "C-AXIS": (.09, G(.45), (6, 1.5, 1, 1.5), 8), "C-TEXT": (.13, INK, None, 7), "C-FILL": (.05, INK, None, 7)})
GREEN, ORANGE, YEL = (.45, .66, .45), (.96, .68, .42), (.99, .93, .62)
FLOORS = [("L00", "תכנית קומת קרקע"), ("L01", "תכנית קומה ראשונה"), ("L02", "תכנית קומה שנייה ושלישית"), ("L04", "תכנית קומה רביעית"), ("L05", "תכנית גג")]
STEP = 53.5                                                                             # metres from plan to plan


def chain(d, L, c, r, a0, a1, n):
    """an arc as a chain of short lines"""
    a = np.radians(np.linspace(a0, a1, n + 1)); p = [(c[0] + r * math.cos(t), c[1] + r * math.sin(t)) for t in a]; [d.line(L, u, v) for u, v in zip(p, p[1:])]


def leaf(d, h, o, c):
    h, o, c = (np.array(p, float) for p in (h, o, c)); u = U(h, o); w = (c - h) / np.linalg.norm(c - h) * .04; d.line("C-DOOR", h, o, o + w, h + w, close=True); f = lambda p: math.degrees(math.atan2(*(p - h)[::-1])); a0 = f(o); s = (f(c) - a0 + 180) % 360 - 180; chain(d, "C-DOOR", h, math.dist(h, o), a0, a0 + s, 9)


def door(d, q, u, t, no):
    c = np.array(q["c"], float); n = N(u); at = lambda x, y: tuple(c + u * x + n * y); w = q["w"]
    if q["kind"] == "elevator": [d.line("C-LINE", at(-w / 2, y), at(w / 2, y)) for y in (-.03, .03)]; return
    if q["kind"] == "sliding" or not q.get("hinge"): [d.line("C-GLAS", at(x0, y), at(x1, y)) for x0, x1, y in ((-w / 2, -w / 4, .02), (-w / 4, w / 4, -.02), (w / 4, w / 2, .02))]; return
    leaf(d, q["hinge"], q["open_to"], c)
    if q.get("hinge2"): leaf(d, q["hinge2"], q["open_to2"], c)
    if q.get("leaf") == "cubicle": return
    p = c - U(q["hinge"], q["open_to"]) * (t / 2 + .34); chain(d, "C-MARK", p, .19, 0, 360, 16); d.text("C-MARK", p, f"ד{no}", 1.3)


def plan(s, bl):
    d = Dwg(); lay = [v["plan"] for v in s.layouts.values()]; walls = s.walls + [w for v in lay for w in v["walls"]]; doors = s.doors + [q for v in lay for q in v["doors"]]; W = {w["id"]: w for w in walls}; cut = openings(s, doors, W); low = lambda w: w["kind"] == "parapet" or w.get("cubicle")
    if s.level != "L05": furniture(d, s, lay, bl)
    else: roof_things(d, s, {})
    mass = lambda K: unary_union([B.rect(w["a"], w["b"], w["t"]).buffer(5e-4, join_style=2) for w in walls if not low(w) and w["kind"] in K]); conc = unary_union([mass(("core", "mamad", "shaft")), *[s.solid(q) for q in s.solids if "r" not in q]]); block = mass(("demising", "partition", "wc", "ext_solid")).difference(conc)
    d.fill("C-FILL", block.difference(cut), ORANGE); d.fill("C-FILL", conc.difference(cut), GREEN)
    for q in s.solids:
        if "r" in q: d.fill("C-FILL", [(q["c"][0] + q["r"] * math.cos(a), q["c"][1] + q["r"] * math.sin(a)) for a in np.linspace(0, 2 * math.pi, 25)[:-1]], GREEN)
    for w in walls:
        g = B.rect(w["a"], w["b"], max(w["t"] if w["kind"] == "parapet" else .05, .05))
        if w["kind"] == "parapet": d.outline("C-FINE", g.difference(conc))
        elif w["kind"] == "partition_glass": d.outline("C-GLAS", g.difference(cut))
        elif w.get("cubicle"): d.outline("C-FINE", B.rect(w["a"], w["b"], .03).difference(cut))
    for i, q in enumerate(doors, 1): w = W[q["wall"]]; door(d, q, U(w["a"], w["b"]), w["t"], i)
    k = 0
    for f in s.facade:
        a = np.array(f["a"], float); u = U(f["a"], f["b"]); n = N(u); at = lambda x, y: tuple(a + u * x + n * y); L = math.dist(f["a"], f["b"]); gate = [(q["s0"], q["s1"]) for q in f["doors"]]
        for w in f["windows"]:
            k += 1; [d.line("C-GLAS" if y in (.12, .16) else "C-FINE", at(w["s0"], y), at(w["s1"], y)) for y in (.01, .12, .16, f["depth"] - .01)]; [d.line("C-GLAS", at(x, .12), at(x, .16)) for x in (w["s0"], w["s1"], (w["s0"] + w["s1"]) / 2)]
            p = np.array(at((w["s0"] + w["s1"]) / 2, -.42)); d.line("C-MARK", p + (0, .27), p + (.27, 0), p - (0, .27), p - (.27, 0), close=True); d.text("C-MARK", p, f"ח{k}", 1.3)
        if f["kind"] != "punched":
            x = 0
            for g0, g1 in [*sorted(gate), (L, L)]: g0 > x and d.line("C-GLAS", at(x, .09), at(g0, .09)); x = g1
            for x in [x for x in f["stations"] if not any(g0 - .04 < x < g1 + .04 for g0, g1 in gate)] + [x for g in gate for x in (g[0] - .03, g[1] + .03)]: d.fill("C-FILL", [at(x - .03, 0), at(x + .03, 0), at(x + .03, .18), at(x - .03, .18)], INK)
        for q in f["doors"]: door(d, q, u, f["depth"], len(doors) + k)
    for q in s.stairs:
        i = 0
        for f in q["flights"]:
            t = [np.array(p) for p in f["treads"]]; m = [p.mean(0) for p in t]; v = U(*t[0]); [d.line("C-FINE", *p) for p in t]; [d.line("C-FINE", m[0] + v * e * f["width"] / 2, m[-1] + v * e * f["width"] / 2) for e in (-1, 1)]; g = (m[-1] - m[0]) / max(1, len(m) - 1)
            for p in m: i += 1; d.text("C-TEXT", p + g / 2 + v * f["width"] * .36, str(i), .9)
        a, b = ([np.array(p).mean(0) for p in f["treads"]] for f in q["flights"]); u = U(a[0], a[-1]); d.line("C-FINE", *[tuple(p) for p in q["landing"]], close=True); arrow(d, a[0], a[-1], "C-FINE"); arrow(d, b[0], b[-1], "C-FINE"); d.text("C-TEXT", a[0] - u * .4, "עליה", 1.5)
    for e in s.lifts: c = e["car"]; d.line("C-LINE", *c, close=True).line("C-FINE", c[0], c[2]).line("C-FINE", c[1], c[3])
    if s.level == "L00": x0, x1, _ = B.ENTRY; d.line("C-DASH", (x0, 0), (x1, 0))
    for r in s.rooms:
        p = np.array(r["label"]); a = Polygon(r["poly"], r.get("holes")).area; big = r["kind"] in ("office", "retail"); h = 2.6 if big else 2.0 if a > 8 else 1.4
        if r["kind"] == "shaft": d.text("C-TEXT", p, r["name_he"], 1.2); continue
        d.text("C-TEXT", p + (0, h * .07), r["name_he"], h, 0, "m", "fsb" if big else "fs")
        if r.get("area_printed") and a > 1.6: d.text("C-TEXT", p - (0, h * .11), f'{r["area_printed"]:g} מ"ר', h * .8, 0, "m", "fs")
    z = B.levels()["levels"]; z = next(l["ffl"] for l in z if l["plan"] == s.level); q = {"L00": (20.2, 7.95), "L01": (24.6, 7.35), "L02": (24.6, 7.35), "L04": (24.2, 7.3), "L05": (27.6, 7.0)}[s.level]; d.line("C-LINE", (q[0] - .2, q[1] + .2), (q[0] + .2, q[1] + .2), (q[0], q[1] - .1), close=True); d.text("C-TEXT", (q[0] + .35, q[1] + .1), f"{z:+.2f}" if z else "±0.00", 1.8, 0, "l", "fsb")
    return measures(d)


def measures(d):
    """dimensions in centimetres on all four sides, axes with numbers along the front and Hebrew letters across it"""
    gx, gy = list(B.GX.values()), list(B.GY.values()); E = B.SE[0]
    for k, x in enumerate(gx, 1): d.line("C-AXIS", (x, -3.0), (x, 27.0)); chain(d, "C-FINE", (x, -3.4), .4, 0, 360, 24); d.text("C-TEXT", (x, -3.4), str(k), 2.6, 0, "m", "fs")
    for k, y in zip("אבגד", gy): d.line("C-AXIS", (-3.0, y), (47.0, y)); chain(d, "C-FINE", (-3.4, y), .4, 0, 360, 24); d.text("C-TEXT", (-3.4, y), k, 2.6, 0, "m", "fs")
    ends = lambda v, a, b: [a, *[q for q in v if a + .4 < q < b - .4], b]
    for ax, v, at in ((0, ends(gx, 0, E), -1.0), (0, [0, E], -1.9), (0, [0, 17.1], 25.6), (0, [17.1, B.OUTLINE[2][0] if len(B.OUTLINE) > 2 else 44.5], 17.6), (1, ends(gy, 0, 24.3), -1.0), (1, [0, 24.3], -1.9)):
        for a, b in zip(v, v[1:]):
            p, q = ((a, at), (b, at)) if ax == 0 else ((at, a), (at, b)); u = U(p, q); n = N(u); d.line("C-FINE", p, q); s = (u + n) * .12
            for e in (p, q): e = np.array(e); d.line("C-LINE", e - s, e + s); d.line("C-FINE", e - n * .25, e + n * .25)
            d.text("C-TEXT", (np.array(p) + q) / 2 + n * .22, f"{math.dist(p, q) * 100:.0f}", 1.8, 90 * ax, "m", "fs")
    return d


def tables(F):
    """areas and doors, as they stand at the end of such sheets; millimetres"""
    d = Dwg(); y = 270; t = lambda x, y, s, h=2.2, f="fs", al="r": d.text("C-TEXT", (x, y), s, h, 0, al, f); t(150, y, "טבלת שטחים", 4, "fsb"); y -= 9
    for a, b, c in [("קומה", "ייעוד", 'שטח במ"ר')] + [(he.replace("תכנית ", ""), r["name_he"], f"{r['area_printed']:g}") for lv, he in FLOORS for r in F[lv].rooms if r["kind"] in ("office", "retail") and r.get("area_printed")]: t(150, y, a); t(90, y, b); t(30, y, c); d.line("C-FINE", (10, y - 1.8), (154, y - 1.8)); y -= 5.6
    d.rect("C-LINE", 10, y + 3.8, 154, 276); y = 270; t(300, y, "רשימת דלתות", 4, "fsb"); y -= 9
    for a, b, c in [("סימון", 'מידה בס"מ', "סוג")] + [(f"ד{i}", f"{w}/210", k) for i, (w, k) in enumerate([(110, "עץ, אטומה"), (95, "עץ"), (90, "עץ"), (80, "עץ"), (91, 'ממ"מ'), (120, "ארון חשמל"), (160, "זכוכית"), (180, "זכוכית")], 1)]: t(300, y, a); t(260, y, b); t(210, y, c); d.line("C-FINE", (170, y - 1.8), (304, y - 1.8)); y -= 5.6
    t(300, 60, 'בקשה להיתר בנייה', 7, "fsb"); t(300, 48, "הדס 5, רחוב ההדס 5", 5); t(300, 38, 'קנ"מ 1:100', 4); t(300, 30, "עורך הבקשה: אדריכל לדוגמה", 3); return d


def sheet(path):
    """an empty PDF with the fonts of this office"""
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    from reportlab.pdfgen import canvas
    cad.fonts(); [pdfmetrics.registerFont(TTFont(k, f"/usr/share/fonts/truetype/freefont/{f}.ttf")) for k, f in (("fs", "FreeSans"), ("fsb", "FreeSansBold"))]; path.parent.mkdir(parents=True, exist_ok=True); return canvas.Canvas(str(path), pageCompression=1, invariant=1)


def pages(path):
    """what a person makes of the long sheet when it is refused: every storey on a page of its own"""
    F = B.build(); bl = Blocks(size); c = sheet(path); W, H = 560, 330
    for lv, he in FLOORS: p = Plot(c, W, H); q = Dwg(); q.rect("C-LINE", 5, 5, W - 5, H - 5); p.place(plan(F[lv], bl), (55, 60), 100, blocks=bl); q.text("C-TEXT", (270, 15), f'{he}   קנ"מ 1:100', 6, 0, "m", "fsb").line("C-LINE", (215, 10.5), (325, 10.5)); p.place(q, (0, 0), 1000); c.showPage()
    c.save(); return path


def pdf(path):
    F = B.build(); bl = Blocks(size); W, H = 45 + len(FLOORS) * STEP * 10 + 400 + 520 + 330, 330; c = sheet(path); c.setTitle("Hadas 5"); p = Plot(c, W, H); x = 55; q = Dwg(); q.rect("C-LINE", 5, 5, W - 5, H - 5); say = lambda x, he: q.text("C-TEXT", (x, 15), f'{he}   קנ"מ 1:100', 6, 0, "m", "fsb").line("C-LINE", (x - 55, 10.5), (x + 55, 10.5))
    for lv, he in FLOORS: p.place(plan(F[lv], bl), (x, 60), 100, blocks=bl); say(x + 215, he); x += STEP * 10
    p.place(section(), (x + 50, 65), 100); say(x + 180, "חתך א-א"); x += 400; p.place(elevation(), (x + 15, 65), 100); say(x + 230, "חזית דרומית"); x += 520
    p.place(tables(F), (x, 20), 1000); a = math.radians(90 + B.BEARING - 90); u = np.array((math.cos(a), math.sin(a))); o = np.array((480., 290.)); n = N(u); q.fill("C-FILL", [tuple(o + u * 14), tuple(o - u * 8 + n * 5), tuple(o - u * 8 - n * 5)], INK); q.text("C-TEXT", o + u * 20, "צ", 5, 0, "m", "fsb"); p.place(q, (0, 0), 1000); c.showPage(); c.save(); return path


if __name__ == "__main__":
    d = Path(sys.argv[sys.argv.index("--out") + 1]) if "--out" in sys.argv else B.REPO / "buildings/hadas5/input/alternatives"
    for q in (pdf(d / "hadas5_permit_sheet.pdf"), pages(d / "hadas5_permit_pages.pdf")): print(q, q.stat().st_size // 1024, "KB")
