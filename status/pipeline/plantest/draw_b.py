#!/usr/bin/env python3
"""Hadas 5 once more, drawn by "another office": the same building, a different hand.  For a test of what was only learned from the first drawings.

    python3 status/pipeline/plantest/draw_b.py [--out buildings/hadas5/input/alternatives]          -> hadas5_other_office.pdf

What is different from draw.py: five A3 sheets at 1:200, north up, so the building stands at an angle; every wall is two lines without fill or hatch, rooms
lie under them as coloured zones; hollow columns with a cross; door leaves are single lines, no frames, no sizes; windows are three plain lines; the curtain
wall is two lines with ticks; stairs show all steps with an arrow and "UP 22R"; dimensions in metres with arrow heads, two rows on two sides only; axes have
letters along the front and numbers across it; floors are called by Hebrew letters; other typeface; the title stands in a strip at the bottom; no furniture,
no section, no levels.  Names, numbers and areas of the rooms are the same, so that the result can be compared with the same exact plans.
"""
import math, sys
from pathlib import Path
import numpy as np
from shapely.geometry import LineString, Point, Polygon
from shapely.ops import unary_union

HERE = Path(__file__).resolve().parent; sys.path.insert(0, str(HERE))
import hadas as B                                                                       # noqa: E402
import cad                                                                              # noqa: E402
from cad import LAYERS, Dwg, Plot, T                                                    # noqa: E402
from draw import N, U, arrow, openings, roof_things, size                               # noqa: E402
from symbols import SKIP, Blocks                                                        # noqa: E402

A3, SCALE, TURN = (420, 297), 200, 90 - B.BEARING
G = cad.GREY
LAYERS.update({"B-HEVY": (.30, G(0), None, 7), "B-WALL": (.20, G(0), None, 7), "B-THIN": (.10, G(0), None, 7), "B-DASH": (.10, G(0), (1.5, 1), 7), "B-GRID": (.08, G(0), (8, 1.5, 1.5, 1.5), 7), "B-ZONE": (.05, G(.9), None, 9), "B-TEXT": (.13, G(0), None, 7)})
ZONE = dict(corridor=(.98, .95, .86), lobby=(.98, .93, .80), stairs=(.90, .90, .90), shaft=(.86, .86, .86), wc_m=(.84, .92, .97), wc_f=(.84, .92, .97), wc_acc=(.84, .92, .97), utility=(.92, .91, .88), mamad=(.88, .86, .82), retail=(.99, .87, .80), terrace=(.90, .95, .86), balcony_assigned=(.90, .95, .86))
OFFICE = [(.86, .92, .84), (.99, .92, .78), (.84, .90, .97), (.95, .86, .92), (.97, .95, .76), (.83, .94, .93), (.93, .89, .97)]
SHEETS = [("L00", "קומת קרקע"), ("L01", "קומה א'"), ("L02", "קומות ב'-ג'"), ("L04", "קומה ד'"), ("L05", "קומת גג")]


def leaf(d, h, o, c):
    """one line and a quarter of a circle"""
    h, o, c = (np.array(p, float) for p in (h, o, c)); a = lambda p: math.degrees(math.atan2(*(p - h)[::-1])); a0, a1 = a(o), a(c); s = (a1 - a0 + 180) % 360 - 180; d.line("B-WALL", h, o); d.arc("B-THIN", h, math.dist(h, o), *sorted((a0, a0 + s)))


def door(d, q, u, t):
    c = np.array(q["c"], float); n = N(u); at = lambda x, y: tuple(c + u * x + n * y); w = q["w"]
    if q["kind"] == "elevator": d.line("B-THIN", at(-w / 2, 0), at(w / 2, 0)); return
    if q["kind"] == "sliding" or not q.get("hinge"): d.line("B-WALL", at(-w / 2, .03), at(.06, .03)).line("B-WALL", at(-.06, -.03), at(w / 2, -.03)); return
    leaf(d, q["hinge"], q["open_to"], c)
    if q.get("hinge2"): leaf(d, q["hinge2"], q["open_to2"], c)


def plan(s, bl):
    d = Dwg(); lay = [v["plan"] for v in s.layouts.values()]; walls = s.walls + [w for v in lay for w in v["walls"]]; doors = s.doors + [q for v in lay for q in v["doors"]]; W = {w["id"]: w for w in walls}; cut = openings(s, doors, W); say = lambda p, t, h, f="dj": d.text("B-TEXT", p, t, h, -TURN, "m", f)
    off = [r["id"] for r in s.rooms if r["kind"] == "office"]
    for r in s.rooms: d.fill("B-ZONE", Polygon(r["poly"], r.get("holes")), OFFICE[off.index(r["id"]) % len(OFFICE)] if r["id"] in off else ZONE.get(r["kind"], (.94, .94, .94)))
    low = lambda w: w["kind"] == "parapet" or w.get("cubicle"); mass = unary_union([B.rect(w["a"], w["b"], w["t"]).buffer(5e-4, join_style=2) for w in walls if not low(w) and w["kind"] != "partition_glass"]).difference(cut)
    d.fill("B-ZONE", mass, (1, 1, 1)); d.outline("B-WALL", mass)
    for w in walls:
        if w["kind"] == "partition_glass": g = B.rect(w["a"], w["b"], .05).difference(cut).difference(mass); d.outline("B-THIN", g)
        elif w["kind"] == "parapet": d.outline("B-THIN", B.rect(w["a"], w["b"], w["t"]).difference(mass))
        elif w.get("cubicle"): g = LineString([w["a"], w["b"]]).difference(cut); [d.line("B-WALL", *q.coords) for q in getattr(g, "geoms", [g]) if q.length > .02]
    for q in s.solids:
        g = s.solid(q); d.fill("B-ZONE", g, (1, 1, 1))
        if "r" in q: d.circle("B-WALL", q["c"], q["r"]); x, y = q["c"]; r = q["r"]; d.line("B-THIN", (x - r, y), (x + r, y)).line("B-THIN", (x, y - r), (x, y + r))
        else: p = q["poly"]; d.line("B-WALL", *p, close=True).line("B-THIN", p[0], p[2]).line("B-THIN", p[1], p[3])
    for q in doors: w = W[q["wall"]]; door(d, q, U(w["a"], w["b"]), w["t"])
    for f in s.facade:
        a = np.array(f["a"], float); u = U(f["a"], f["b"]); n = N(u); at = lambda x, y: tuple(a + u * x + n * y); L = math.dist(f["a"], f["b"]); gate = [(q["s0"], q["s1"]) for q in f["doors"]]
        if f["kind"] == "punched": [d.line("B-THIN", at(w["s0"], y), at(w["s1"], y)) for w in f["windows"] for y in (0, f["depth"] / 2, f["depth"])]
        else:
            for y in (.05, .13):
                x = 0
                for g0, g1 in [*sorted(gate), (L, L)]: g0 > x and d.line("B-THIN", at(x, y), at(g0, y)); x = g1
            for x in [x for x in f["stations"] if not any(g0 - .01 < x < g1 + .01 for g0, g1 in gate)] + [x for g in gate for x in g]: d.line("B-WALL", at(x, 0), at(x, .18))
        for q in f["doors"]: door(d, q, u, f["depth"])
    for q in s.stairs:
        n = sum(len(f["treads"]) for f in q["flights"]); mid = []
        for f in q["flights"]:
            t = [np.array(p) for p in f["treads"]]; [d.line("B-THIN", *p) for p in t]; m = [p.mean(0) for p in t]; v = U(*t[0]); [d.line("B-THIN", m[0] + v * e * f["width"] / 2, m[-1] + v * e * f["width"] / 2) for e in (-1, 1)]; mid.append(m)
        u = U(mid[0][0], mid[0][-1]); far = lambda p: p + u * .55; d.line("B-THIN", mid[0][0], far(mid[0][-1]), far(mid[1][0])); arrow(d, far(mid[1][0]), mid[1][-1], "B-THIN"); say(mid[0][0] - u * .5, f"UP {n}R", 1.3)
    for e in s.lifts: c = e["car"]; d.line("B-THIN", *c, close=True).line("B-THIN", c[0], c[2]).line("B-THIN", c[1], c[3]); s.level != "L05" and say(np.mean(c, 0) + (0, .45), "LIFT", 1.2)
    for q in s.symbols: d.line("B-THIN", *q["poly"], close=True)
    for i in s.fixtures: i["id"] in SKIP or d.ins("P-SANR", bl.furniture(i["id"], i.get("wd")), i["p"], i.get("rot", 0))
    rooms = {r["id"]: Polygon(r["poly"], r.get("holes")) for r in s.rooms}
    if s.level == "L05": roof_things(d, s, rooms)
    if s.level == "L00": x0, x1, _ = B.ENTRY; d.line("B-DASH", (x0, 0), (x1, 0))
    up = np.array((math.sin(math.radians(TURN)), math.cos(math.radians(TURN))))                                    # upwards on the sheet
    for r in s.rooms:
        p = np.array(r["label"]); a = rooms[r["id"]].area; big = r["kind"] in ("office", "retail"); k = 1 if a > 25 else .75 if a > 8 else .6; L = [(r["name_he"], 2.3 * k, "djb" if big else "dj")]
        if r["kind"] == "shaft": say(p, r["name_he"], 1.1); continue
        if r.get("tag") and a > 5: L.append((r["tag"], 1.6 * k, "dj"))
        if r.get("area_printed") and a > 1.6: L.append((f"{r['area_printed']:g} m²", 1.7 * k, "dj"))
        y = sum(h for _, h, _ in L) * .85 * .2
        for t, h, f in L: say(p + up * (y - h * .2 * .85), t, h, f); y -= h * .34
    return measures(d)


def measures(d):
    """axes with letters along the front and numbers across it; two rows of dimensions in metres on two sides"""
    gx, gy = list(B.GX.values()), list(B.GY.values()); r = .75; x0, y0 = -3.4, -3.4; pt = lambda *v: tuple(map(float, v))
    for k, x in zip("ABCDEFGH", gx): d.line("B-GRID", (x, y0), (x, 25.2)); d.circle("B-THIN", (x, y0 - r), r); d.text("B-TEXT", (x, y0 - r), k, 2.2, -TURN, "m", "dj")
    for k, y in enumerate(gy, 1): d.line("B-GRID", (x0, y), (45.6, y)); d.circle("B-THIN", (x0 - r, y), r); d.text("B-TEXT", (x0 - r, y), str(k), 2.2, -TURN, "m", "dj")
    ends = lambda v, a, b: [a, *[q for q in v if a + .4 < q < b - .4], b]
    for axis, v, at in ((0, ends(gx, 0, B.SE[0]), -1.3), (0, [0, B.SE[0]], -2.3), (1, ends(gy, 0, 24.3), -1.3), (1, [0, 24.3], -2.3)):
        for a, b in zip(v, v[1:]):
            p, q = (pt(a, at), pt(b, at)) if axis == 0 else (pt(at, a), pt(at, b)); u = U(p, q); n = N(u); d.line("B-THIN", p, q)
            for e, f in ((p, 1), (q, -1)): e = np.array(e); d.fill("B-TEXT", [tuple(e), tuple(e + u * f * .5 + n * .09), tuple(e + u * f * .5 - n * .09)], (0, 0, 0)); d.line("B-THIN", e - n * .3, e + n * .3)
            d.text("B-TEXT", (np.array(p) + q) / 2 + n * .32, f"{math.dist(p, q):.2f}", 1.6, 90 * axis, "m", "dj")
    return d


def strip(no, title):
    """frame, title strip along the bottom, north arrow"""
    W, H = A3; d = Dwg(); t = lambda x, y, s, h, f="dj", al="m": d.text("B-TEXT", (x, y), s, h, 0, al, f); d.rect("B-HEVY", 8, 8, W - 8, H - 8).line("B-HEVY", (8, 30), (W - 8, 30))
    for x in (70, 150, 270, 330, 372): d.line("B-THIN", (x, 8), (x, 30))
    t(39, 21, "אדריכלות לדוגמה", 3, "djb"); t(39, 14, "רח' הדוגמה 1", 2); t(110, 21, "הדס 5", 4.2, "djb"); t(110, 14, "רחוב ההדס 5", 2.2); t(210, 19, title, 5.5, "djb"); t(300, 22, "קנה מידה", 1.8); t(300, 15, f"1:{SCALE}", 3.4, "djb"); t(351, 22, "תאריך", 1.8); t(351, 15, "09/2024", 2.6); t(392, 22, "גיליון", 1.8); t(392, 15, f"{no:02d}", 3.6, "djb")
    x, y = W - 32, H - 40; d.line("B-WALL", (x, y - 10), (x, y + 10)).line("B-WALL", (x - 3, y + 5), (x, y + 10), (x + 3, y + 5)).circle("B-THIN", (x, y), 6); t(x, y + 14, "N", 4, "djb"); return d


def pdf(path):
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    from reportlab.pdfgen import canvas
    cad.fonts(); [pdfmetrics.registerFont(TTFont(k, f"/usr/share/fonts/truetype/dejavu/{f}.ttf")) for k, f in (("dj", "DejaVuSans"), ("djb", "DejaVuSans-Bold"))]
    path.parent.mkdir(parents=True, exist_ok=True); c = canvas.Canvas(str(path), pageCompression=1, invariant=1); c.setTitle("Hadas 5"); F = B.build(); bl = Blocks(size)
    for i, (lv, he) in enumerate(SHEETS, 1): p = Plot(c, *A3); p.mono = {"none": 0}; p.place(plan(F[lv], bl), (84, 112), SCALE, TURN, blocks=bl); p.place(strip(i, he), (0, 0), 1000); c.showPage()
    c.save(); return path


if __name__ == "__main__":
    q = pdf((Path(sys.argv[sys.argv.index("--out") + 1]) if "--out" in sys.argv else B.REPO / "buildings/hadas5/input/alternatives") / "hadas5_other_office.pdf"); print(q, q.stat().st_size // 1024, "KB")
