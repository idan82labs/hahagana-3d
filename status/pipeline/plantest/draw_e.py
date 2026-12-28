#!/usr/bin/env python3
"""A fifth hand: Ofek 3 as the permit drawing that an owner sends first ("garmoshka"): one sheet, 3.4 m long and 594 mm high.

    python3 status/pipeline/plantest/draw_e.py [--out DIR]          -> buildings/ofek3/input/alternatives/ofek3_permit_sheet.pdf
    [--pages] [--upright] [--noyard]          to find a cause, each takes one difficulty away: one drawing a page, plans not turned, no plot around the entrance floor

From the right, as Hebrew is read: the form with its tables, the site plan 1:250 with the section under it, entrance floor with the yard, first and second floor, roof, two elevations; 1:100.
The street is at the lower edge of the sheet, so the plans are turned by 75 degrees; names stand upright.  Walls are double lines: outer walls with the line of the stone facing and a 45 degree
hatch, concrete with the dots and triangles of AR-CONC, block walls light grey, gypsum empty, columns grey.  Doors one line and a true arc with their size, windows two sliding sashes in a frame,
posts of the curtain wall empty boxes, dimensions in metres between dots, no grid axes, texts are texts (visual order), storeys are called by Hebrew letters.
"""
import math, sys
from pathlib import Path
import numpy as np
from shapely.geometry import LineString, Polygon, Point, box
from shapely.ops import unary_union

HERE = Path(__file__).resolve().parent; sys.path.insert(0, str(HERE))
import draw_ofek as O                                                                   # noqa: E402
import cad                                                                              # noqa: E402
from cad import LAYERS, Dwg, Plot, T                                                    # noqa: E402
from symbols import Blocks                                                              # noqa: E402
B, D = O.B, O.D; U, N, P, PQ, G = D.U, D.N, B.P, B.PQ, cad.GREY; K = G(0)
TURN = 0. if "--upright" in sys.argv else -75.; UP = -TURN; UPV = np.array((-math.sin(math.radians(UP)), math.cos(math.radians(UP)))); RI = np.array((UPV[1], -UPV[0]))
for k, (w, c, dash, aci) in list(LAYERS.items()):
    if k not in ("C-PROP", "L-PLNT"): v = round(.3 * c[0] + .59 * c[1] + .11 * c[2], 2); LAYERS[k] = (w, G(v if v > .3 else 0), dash, aci)
LAYERS.update({"S-CONC-PATT": (.05, G(.72), None, 8), "I-FURN": (.09, G(.38), None, 8), "P-SANR": (.13, K, None, 7), "F-PROT": (.13, (.8, 0, 0), None, 1), "C-PROP": (.60, (0, .25, .75), (8, 1.5, 1, 1.5), 5), "E-BLINE": (.30, (.85, 0, 0), (4, 2), 1), "E-HEVY": (.50, K, None, 7), "E-WALL": (.35, K, None, 7),
    "E-LINE": (.18, K, None, 7), "E-FINE": (.09, K, None, 7), "E-HATCH": (.09, G(.2), None, 8), "E-DASH": (.13, K, (1.6, 1), 7), "E-TILE": (.05, G(.6), None, 9), "E-GREEN": (.13, (.1, .5, .15), None, 3), "L-PLNT": (.13, (.1, .5, .15), None, 3), "E-SECT": (.60, K, None, 7), "E-FILL": (.05, G(.90), None, 9)})
TITLE = {"L00": "תכנית קומת כניסה", "L01": "תכנית קומה א'", "L02": "תכנית קומה ב'", "L03": "תכנית גגות"}
PLOT = [(-6, -7), P(-9.5, -7), P(41, -7), P(41, 20), (-6, 30)]


class Own(Dwg):
    """dimensions in metres between dots"""
    turn = 0.
    def dim(s, a, b, at, ang=0, ext=None, h=2.0, txt=None, cm=True):
        r = math.radians(ang); u, v = np.array((math.cos(r), math.sin(r))), np.array((-math.sin(r), math.cos(r))); a, b, at = (np.array(q, float) for q in (a, b, at)); A, C = at + u * ((a - at) @ u), at + u * ((b - at) @ u); l = math.dist(A, C)
        if l < .02: return s
        s.line("E-FINE", A, C); k = s.mm
        for p, q in ((a, A), (b, C)):
            g = float((p - q) @ v); f = np.sign(g) if abs(g) > k * .1 else 1; s.line("E-FINE", q - v * f * .8 * k, q + v * f * (min(ext, 1.6) if ext else max(0, abs(g) / k - 1.5)) * k); s.fill("E-LINE", [tuple(q + .42 * k * np.array((math.cos(t), math.sin(t)))) for t in np.linspace(0, 2 * math.pi, 13)[:-1]], K)
        h = min(h, 1.8); t = txt or f"{l:.2f}"; z = (ang + s.turn + 180) % 360 - 180; z, e = (z, 1) if -90.5 < z <= 89.5 else (z + 180, -1); w = len(t) * h * .5 * k
        return s.text("E-FINE", (A + C) / 2 + v * e * (h * .5 + .6 + (h + .4 if w > l - .5 * k else 0)) * k, t, h, z - s.turn, "m", "ds")
    mm = .1


O.Dwg = Own; D.Dwg = Own


def conc(d, g, seed=1):
    """concrete as AR-CONC draws it: dots and small triangles"""
    rng = np.random.default_rng(seed)
    for q in getattr(g, "geoms", [g]):
        if q.is_empty or q.area < 1e-4: continue
        x0, y0, x1, y1 = q.bounds; inn = q.buffer(-.012)
        for x in np.arange(x0, x1, .105):
            for y in np.arange(y0, y1, .105):
                p = np.array((x, y)) + rng.random(2) * .10
                if not inn.contains(Point(p)): continue
                if rng.random() < .16:
                    a = rng.random() * 2.1; r = .035 + .02 * rng.random(); t = [tuple(p + r * np.array((math.cos(a + k * 2.09), math.sin(a + k * 2.09)))) for k in range(3)]
                    if inn.contains(Polygon(t)): d.line("E-HATCH", *t, close=True); continue
                d.line("E-HATCH", p, p + (.006, .004))


def say(d, p, t, h, dy=0., dx=0., font="ds", al="m", L="E-LINE"): return d.text(L, np.array(p, float) + UPV * dy * .1 + RI * dx * .1, t, h, UP, al, font)


# ------------------------------------------------------------------ parts of a plan
def door(d, q, u, t, tag=True):
    c = np.array(q["c"], float); n = N(u); at = lambda x, y: tuple(c + u * x + n * y); w = q["w"]
    if q["kind"] == "elevator":
        for x0, x1, y in ((-w / 2, .02, -t / 2 + .03), (-.02, w / 2, -t / 2 + .08)): d.line("E-LINE", at(x0, y), at(x1, y), at(x1, y + .035), at(x0, y + .035), close=True)
        return
    if q["kind"] == "sliding" or not q.get("hinge"):
        for x0, x1, y in ((-w / 2, -w / 4 + .03, .03), (-w / 4 - .03, 0, -.02), (0, w / 4 + .03, -.02), (w / 4 - .03, w / 2, .03)): d.line("E-LINE", at(x0, y), at(x1, y), at(x1, y + .03), at(x0, y + .03), close=True)
        d.line("E-FINE", at(-w / 2, -t / 2), at(w / 2, -t / 2)); return
    for h, o in ((q["hinge"], q["open_to"]), (q.get("hinge2"), q.get("open_to2"))):
        if not h: continue
        h, o = np.array(h, float), np.array(o, float); l = math.dist(h, o); a0 = math.degrees(math.atan2(*(o - h)[::-1])); v = c - h; v = u * np.sign(v @ u); a1 = math.degrees(math.atan2(v[1], v[0])); a1 = a0 + (a1 - a0 + 180) % 360 - 180; d.line("E-WALL", h, o); d.arc("E-FINE", h, l, min(a0, a1), max(a0, a1))
    if q.get("leaf") in ("cubicle", "cupboard") or not tag: return
    side = U(q["hinge"], q["open_to"]); p = c + side * max(.30, w * .28); a = math.degrees(math.atan2(u[1], u[0])); z = (a + TURN + 180) % 360 - 180; z = z if -90.5 < z <= 89.5 else z + 180; d.text("E-FINE", p, f"{w * 100:.0f}/{q['h'] * 100:.0f}", 1.2, z - TURN, "m", "ds")


def front(d, f):
    a = np.array(f["a"], float); u = U(f["a"], f["b"]); n = N(u); at = lambda x, y: tuple(a + u * x + n * y); L = math.dist(f["a"], f["b"]); e = f["depth"]; z = (math.degrees(math.atan2(u[1], u[0])) + TURN + 180) % 360 - 180; z = z if -90.5 < z <= 89.5 else z + 180
    r = lambda l, x0, y0, x1, y1: d.line(l, at(x0, y0), at(x1, y0), at(x1, y1), at(x0, y1), close=True)
    for w in f["windows"]:
        s0, s1 = w["s0"], w["s1"]; m = (s0 + s1) / 2; [d.line("E-FINE", at(s0, y), at(s1, y)) for y in (0, e)]; r("E-LINE", s0, .09, s0 + .05, .20); r("E-LINE", s1 - .05, .09, s1, .20)
        if w.get("kind") == "fixed" or s1 - s0 < .9: r("E-FINE", s0 + .05, .13, s1 - .05, .16)
        else: r("E-FINE", s0 + .05, .10, m + .04, .14); r("E-FINE", m - .04, .15, s1 - .05, .19)
        v = np.array(at(m, -.42)); k = N((math.cos(math.radians(z - TURN)), math.sin(math.radians(z - TURN)))); d.text("E-FINE", v + k * .11, f"{(s1 - s0) * 100:.0f}/{(w['head'] - w['sill']) * 100:.0f}", 1.2, z - TURN, "m", "ds"); d.text("E-FINE", v - k * .11, f"ס={w['sill']:.2f}", 1.2, z - TURN, "m", "ds")
    if f["kind"] != "punched":
        gate = sorted((q["s0"], q["s1"]) for q in f["doors"]); st = sorted([x for x in f["stations"] if not any(g0 - .04 < x < g1 + .04 for g0, g1 in gate)] + [x for g in gate for x in (g[0] - .03, g[1] + .03)]); k = [0.] + [v for x in st for v in (x - .03, x + .03)] + [L]
        for x in st: r("E-LINE", x - .03, 0, x + .03, .18)
        for x0, x1 in zip(k[::2], k[1::2]):
            if x1 - x0 > .02 and not any(g0 - .01 < (x0 + x1) / 2 < g1 + .01 for g0, g1 in gate): [d.line("E-FINE", at(x0, y), at(x1, y)) for y in (.03, .08, .11, .16)]
    for q in f["doors"]: door(d, q, u, e)


def stair(d, s, q, g, roof):
    F, H = q["flights"]; up = [np.array(p) for p in F["treads"]]; dn = [np.array(p) for p in H["treads"]]; m = [p.mean(0) for p in up]; u = U(m[0], m[-1]); v = U(*up[0]); w = F["width"]; k = len(up) * .6
    for i, p in enumerate(up): d.line("E-FINE" if roof or not g or i < k else "E-DASH", *p)
    for p in dn: d.line("E-FINE" if not g else "E-DASH", *p)
    for c in ([p.mean(0) for p in dn], m): [d.line("E-LINE", c[0] + v * e * w / 2, c[-1] + v * e * w / 2) for e in (-1, 1)]
    if not roof: c = m[0] + u * k * B.GOING; [d.line("E-LINE", c + v * (w / 2 + .1) + u * (.3 + o), c + v * .08 + u * (.06 + o), c + v * .12 - u * (.14 - o), c - v * .12 + u * (.14 + o), c - v * .08 - u * (.06 - o), c - v * (w / 2 + .1) - u * (.3 - o)) for o in (0, .08)]
    def way(a, e, w, t): d.circle("E-LINE", a - w * .1, .05); d.line("E-LINE", a - w * .1, e); d.line("E-LINE", e - w * .2 + v * .1, e, e - w * .2 - v * .1); say(d, a - w * .5, t, 1.5)
    roof or way(m[0], m[int(k) - 1] if g else m[-1], u, "עולה"); g or way(dn[-1].mean(0), dn[0].mean(0), u, "יורד")
    if not roof: say(d, np.mean([p.mean(0) for p in dn], 0) + v * .0, f"{2 * len(up)} רומים 17/28", 1.2)


def plan(s, bl):
    d = Own(); d.turn = TURN; g, roof = s.level == "L00", s.level == "L03"; lay = [v["plan"] for v in s.layouts.values()]; walls = s.walls + [w for v in lay for w in v["walls"]]; doors = s.doors + [q for v in lay for q in v["doors"]]; W = {w["id"]: w for w in walls}; cut = D.openings(s, doors, W)
    low = lambda w: w["kind"] == "parapet" or w.get("cubicle"); mass = lambda *k: unary_union([B.rect(w["a"], w["b"], w["t"]).buffer(5e-4, join_style=2) for w in walls if not low(w) and w["kind"] in k] or [Polygon()]); cols = unary_union([s.solid(q) for q in s.solids] or [Polygon()])
    con = mass("core", "mamad").difference(cut).difference(cols); ext = mass("ext_solid").difference(cut).difference(cols).difference(con); used = unary_union([con, ext, cols]); block = mass("demising", "shaft").difference(cut).difference(used); used = unary_union([used, block]); part = mass("partition", "wc").difference(cut).difference(used); used = unary_union([used, part])
    if g and "--noyard" not in sys.argv: yard(d)
    for r in s.rooms:
        if r["kind"] in ("wc_m", "wc_f", "wc_acc"): d.hatch("E-TILE", Polygon(r["poly"], r.get("holes")).difference(used), .30, 0, "NET")
        if r["id"] == "lobby": d.hatch("E-TILE", Polygon(r["poly"], r.get("holes")).difference(used), .60, 75, "NET")
    if not roof:
        old = [r["id"] for r in s.rooms]; D.furniture(d, s, lay, bl)
    skin = Polygon(B.OUTLINE).buffer(-.05, join_style=2) if not roof else ext.buffer(-.0); d.hatch("E-HATCH", ext.intersection(skin), .12, 45 - TURN)
    if not roof: q = LineString(skin.exterior.coords).intersection(ext); [d.line("E-FINE", *z.coords) for z in getattr(q, "geoms", [q]) if z.length > .05]
    conc(d, con); d.fill("E-FILL", block); d.fill("E-FILL", cols, G(.62)); d.outline("E-WALL", con).outline("E-WALL", ext).outline("E-LINE", block).outline("E-LINE", part)
    for q in s.solids: d.circle("E-WALL", q["c"], q["r"]) if "r" in q else d.line("E-WALL", *q["poly"], close=True)
    for k in (True, False): d.outline("E-LINE", unary_union([B.rect(w["a"], w["b"], w["t"]).buffer(5e-4, join_style=2) for w in walls if w["kind"] == "parapet" and bool(w.get("screen")) == k] or [Polygon()]).difference(unary_union([ext, con])))
    for w in walls:
        if w["kind"] == "parapet": continue
        elif w["kind"] == "partition_glass": q = B.rect(w["a"], w["b"], max(w["t"], .05)).difference(cut).difference(used); d.outline("E-FINE", q); z = LineString([w["a"], w["b"]]).difference(cut); [d.line("E-FINE", *c.coords) for c in getattr(z, "geoms", [z]) if c.length > .05]
        elif w.get("cubicle"): d.outline("E-FINE", B.rect(w["a"], w["b"], .03).difference(cut))
    for q in doors: w = W[q["wall"]]; door(d, q, U(w["a"], w["b"]), w["t"], w["kind"] != "partition_glass")
    for f in s.facade: front(d, f)
    for q in s.stairs: stair(d, s, q, g, roof)
    for e in s.lifts:
        c = [np.array(p) for p in e["car"]]; m = sum(c) / 4; d.line("E-LINE", *c, close=True).line("E-FINE", *(p + (m - p) / math.dist(p, m) * .07 for p in c), close=True).line("E-FINE", c[0], c[2]).line("E-FINE", c[1], c[3]); not roof and say(d, m, "מעלית", 1.3, 1.6)
    if roof: top(d, s)
    names(d, s); return measures(d, s, lay)


def names(d, s):
    for r in s.rooms:
        p = np.array(r["label"]); a = Polygon(r["poly"], r.get("holes")).area; big = r["kind"] in ("office", "retail"); h = 2.6 if big else 1.9 if a > 9 else 1.3
        if r["kind"] == "shaft": say(d, p, r["name_he"], 1.1); d.line("E-FINE", *r["poly"][0::2]).line("E-FINE", *r["poly"][1::2]); continue
        if s.level == "L03" and r["kind"] == "stairs": p = p + UPV * -.3
        say(d, p, r["name_he"], h, h * .62, 0, "frb" if big else "ds")
        if r.get("area_printed") and a > 1.6: say(d, p, f'{r["area_printed"]:.2f} מ"ר', h * .75, -h * .62)
    z = B.levels()["levels"]; z = next(l["ffl"] for l in z if l["plan"] == s.level); q = np.array({"L00": (29.6, 8.6), "L01": (29.6, 8.6), "L02": (29.6, 8.6), "L03": (17.0, 9.0)}[s.level]); d.circle("E-LINE", q, .2).line("E-LINE", q - RI * .3, q + RI * .3).line("E-LINE", q - UPV * .3, q + UPV * .3); say(d, q, "±0.00" if z == 0 else f"{z:+.2f}", 2.2, 2, 4, al="l")
    if s.level == "L00": say(d, q, "= +61.80", 1.8, -2, 4, al="l")
    c = O.CUT
    for y, e in ((-4.2, 1), (B.DA + 4.0, -1)): d.line("E-SECT", (c, y), (c, y + e * 1.0)); d.line("E-SECT", (c, y), (c - .7, y)); d.fill("E-LINE", [(c - 1.0, y), (c - .6, y + .16), (c - .6, y - .16)], K); say(d, (c + .55, y), "א", 4, font="frb")


def measures(d, s, lay):
    F = {f["id"]: f for f in s.facade}; o = B.OUTLINE; g = s.level == "L00"; r0 = 1.55 if g else 1.15
    for id, a, b in (("S", o[0], o[1]), ("E", o[1], o[2]), ("N_wing", o[2], o[3]), ("W_wing", o[3], o[4]), ("N", o[4], o[5]), ("W", o[5], o[0])):
        a, b = np.array(a, float), np.array(b, float); u = U(a, b); n = N(u); L = math.dist(a, b); ang = math.degrees(math.atan2(u[1], u[0])); d.dim(a, b, a - n * (r0 + .8), ang, None, 1.8); f = F.get(id)
        if not f: continue
        k = float((np.array(f["a"]) - a) @ u); x = sorted(v + k for q in f["windows"] + f["doors"] for v in (q["s0"], q["s1"])) if f["kind"] == "punched" or g else [x + k for x in f["stations"][1:-1]]; x = [0., *x, L]
        for p, q in zip(x, x[1:]): d.dim(a + u * p, a + u * q, a - n * r0, ang, None, 1.5)
    for c in B.chains(B, s, [w for v in lay for w in v["walls"]]):
        if c["ext"] == 1.2: [d.dim(a, b, c["at"], c["ang"], 1.2, 1.4) for a, b in zip(c["pts"], c["pts"][1:]) if math.dist(a, b) > .02]
    return d


def top(d, s):
    for q in s.structures:
        if q["kind"] == "walkway": w = LineString(q["path"]).buffer(q["w"] / 2, cap_style=2, join_style=2); d.outline("E-FINE", w); d.hatch("E-TILE", w, .30, 90, "NET")
        elif "poly" in q: p = np.array(q["poly"]); d.line("E-LINE", *q["poly"], close=True); (d.line("E-FINE", p[0], p[2]), d.line("E-FINE", p[1], p[3]), say(d, p.mean(0), "מזגן" if q["id"].startswith("vrf") else 'יט"א', 1.4)) if q["kind"] != "pv" else [d.line("E-FINE", p[1] + (p[2] - p[1]) * k / 5, p[0] + (p[3] - p[0]) * k / 5) for k in range(1, 5)]
    say(d, P(18.4, 4.0), "מערכת פוטו-וולטאית", 1.8, -28); say(d, (14.6, 7.6), "מסתור מערכות", 1.8, 0, 8)
    for x, y in ((1.2, 1.4), (17.0, 1.4), P(4.5, 1.6), P(23.0, 12.2), (18.0, 12.6)): d.circle("E-LINE", (x, y), .10).circle("E-LINE", (x, y), .05); say(d, (x, y), "נקז", 1.2, 2.2)
    for a, b in (((9.0, 2.9), (1.8, 1.7)), ((9.4, 2.9), (16.4, 1.7)), (P(12.2, 4.6), P(5.2, 2.0)), (P(16.0, 10.4), P(22.2, 12.0)), ((14.6, 11.6), (17.5, 12.4))): D.arrow(d, np.array(a), np.array(b), "E-FINE"); say(d, (np.array(a) + b) / 2, "2%", 1.4, 2)


def yard(d):
    """what stands around the building on the entrance floor: plot, building line, path, trees, two parking bays"""
    clip = Polygon([P(-19, -7.6), P(42, -7.6), P(42, 43.6), P(-19, 43.6)])
    def cut(L, q, close=True):
        z = LineString([*q, q[0]] if close else q).intersection(clip); [d.line(L, *c.coords) for c in getattr(z, "geoms", [z]) if c.length > .05]
    cut("C-PROP", PLOT); cut("E-BLINE", list(Polygon(PLOT).buffer(-4, join_style=2).intersection(Polygon([P(-60, -1), P(60, -1), P(60, 60), P(-60, 60)])).exterior.coords)[:-1])                    # 6 m to the street, 4 m to the neighbours
    for p in (8.9, 12.35): d.line("E-FINE", P(p, 0), P(p, -7))
    d.hatch("E-TILE", Polygon([P(8.9, -.05), P(12.35, -.05), P(12.35, -7), P(8.9, -7)]), .40, 75, "NET"); d.line("E-DASH", *O.CANOPY); say(d, P(10.6, -5.4), "כניסה ראשית", 2.0); d.fill("E-LINE", [P(10.6, -3.4), P(10.2, -4.2), P(11.0, -4.2)], K)
    for i in (0, 1): d.line("E-FINE", P(22.6 + 3.5 * i, -7), P(22.6 + 3.5 * i, -2.9), P(26.1 + 3.5 * i, -2.9), P(26.1 + 3.5 * i, -7)); say(d, P(24.35 + 3.5 * i, -5.0), "חניית נכים", 1.4)
    for q in (P(-5.5, -4.4), P(3.6, -4.8), P(18.0, -4.8), P(34.6, -4.6), P(34.8, 4.6), P(35.0, 11.5), (-4.0, 3.0), (-4.1, 10.4)): D.tree(d, q, 1.5)
    say(d, P(30.8, -6.5), "גבול מגרש", 1.8, L="C-PROP"); say(d, P(35.4, -.6), "קו בניין 6.00", 1.6, L="E-BLINE"); say(d, P(14, -8.2), "דרך האופק", 3.0, font="frb"); say(d, P(3, -6.2), "גינון", 1.6); say(d, P(16.0, -3.2), "-0.15", 1.8)
    for a, b, c, r in ((P(1.0, 0), P(1.0, -7), P(1.0, 0), 165), (P(31.6, 7.0), P(41, 7.0), P(31.6, 7.0), 75), ((-6, 12.6), (0, 12.6), (0, 12.6), 0)): d.dim(a, b, c, r, .5, 1.8)


# ------------------------------------------------------------------ elevations, site, form
def south():
    """the south front square on, the street front beside it foreshortened"""
    d = Own(); Z, RO, TOP = O.Z, O.ROOF, O.TOP; L, k = B.SE[0], B.U[0]; X = L + B.LB * k; d.line("A-GRND", (-5, -.15), (X + 5, -.15)); d.line("E-HEVY", (0, -.15), (0, TOP), (L, TOP), (L, -.15)); d.line("E-LINE", (L, TOP), (X, TOP), (X, -.15))
    for z in np.arange(.25, TOP, .40): d.line("E-TILE", (0, z), (L, z))
    for i, z in enumerate(Z[:-1]):
        d.line("E-LINE", (0, Z[i + 1]), (X, Z[i + 1]))
        for x in B.SX: a, b = x - .875, x + .875; d.fill("E-FILL", box(a, z + 1.0, b, z + 2.6), G(.93)); d.rect("E-LINE", a, z + 1.0, b, z + 2.6); d.rect("E-FINE", a + .06, z + 1.06, x + .03, z + 2.54).rect("E-FINE", x - .03, z + 1.06, b - .06, z + 2.54); d.line("E-LINE", (a - .06, z + .95), (b + .06, z + .95))
        for j in range(26): d.line("E-FINE", (L + (.05 + 1.25 * j) * k, z), (L + (.05 + 1.25 * j) * k, Z[i + 1]))
        for h in ((2.5, 3.78) if i == 0 else (1.0, 2.7)): d.line("E-FINE", (L, z + h), (X, z + h))
    x = [P(p, q)[0] for p in (B.PST, B.LB) for q in (7.56, 10.66)]
    for a, b in ((20.90, 26.25), (min(x), max(x))): d.line("E-LINE", (a, TOP), (a, RO + B.HROOF), (b, RO + B.HROOF), (b, TOP))
    d.line("E-LINE", (B.PLANT[0] - .05, TOP), (B.PLANT[0] - .05, RO + 1.9), (B.PLANT[1] + .05, RO + 1.9), (B.PLANT[1] + .05, TOP)); [d.line("E-FINE", (v, TOP), (v, RO + 1.9)) for v in np.arange(B.PLANT[0] + .1, B.PLANT[1], .2)]
    for z in (*Z, TOP, RO + B.HROOF): D.mark(d, X + 1.4, z)
    for a, b in zip(Z, Z[1:]): d.dim((0, a), (0, b), (-1.2, 0), 90, 1.5)
    d.dim((0, 0), (0, TOP), (-2.0, 0), 90, 1.5); D.tree(d, (-3.4, 0), 0); D.tree(d, (17.6, 0), 0); D.person(d, (12.4, -.15)); d.text("E-LINE", (9.0, -1.2), "חיפוי אבן נסורה", 1.8, 0, "m", "ds"); d.text("E-LINE", (L + 4, -1.2), "קיר מסך", 1.8, 0, "m", "ds"); return d


def form(F):
    """the right end: the form of the request, table of areas, parking, legend, place in the town (mm)"""
    d = Own(); d.mm = 1.; t = lambda x, y, s, h=2.4, f="ds", al="r": d.text("E-LINE", (x, y), s, h, 0, al, f); W, H = 405, 574; d.line("E-HEVY", (0, 0), (0, H)).line("E-HEVY", (200, 0), (200, H)); y = H - 16; X = W - 6; t(302, y, "בקשה להיתר בנייה", 8, "frb", "m"); y -= 11; t(302, y, "תכנית ראשית   קנ\"מ 1:100", 4, "frb", "m"); y -= 7; d.line("E-LINE", (200, y), (W, y))
    for a, b in (("רשות רישוי", "עיר לדוגמה"), ("מס' בקשה", ""), ("תאריך", "02.02.2025"), ("כתובת", "דרך האופק 3"), ("גוש / חלקה", "1234 / 56"), ("מגרש", "7"), ("ייעוד הקרקע", "תעסוקה"), ("שטח המגרש", f'{Polygon(PLOT).area:.0f} מ"ר'), ("מהות הבקשה", "בניין משרדים חדש, 3 קומות וגג"), ("המבקש", 'חברה לדוגמה בע"מ'), ("בעל הזכות בנכס", 'חברה לדוגמה בע"מ'), ("עורך הבקשה", "סטודיו דוגמה לאדריכלות"), ("מתכנן השלד", "מהנדסים לדוגמה"), ("מפלס 0.00", "+61.80")): y -= 9; t(X, y + 3, a, 2.6, "frb"); t(X - 52, y + 3, b, 2.6); d.line("E-FINE", (200, y), (W, y))
    d.line("E-FINE", (X - 48, y), (X - 48, H - 34)); d.line("E-LINE", (200, y), (W, y))
    for a in ("חתימת המבקש", "חתימת בעל הזכות", "חתימת עורך הבקשה", "חתימת מתכנן השלד"): t(X, y - 6, a, 2.4); d.rect("E-LINE", 206, y - 24, 320, y - 3); y -= 27; d.line("E-FINE", (200, y), (W, y))
    t(302, y - 9, "לשימוש הוועדה המקומית", 3.4, "frb", "m"); d.rect("E-LINE", 206, y - 95, X, y - 14); y -= 101; d.line("E-LINE", (200, y), (W, y)); t(302, y - 9, "אופק 3", 9, "frb", "m"); t(302, y - 20, "בניין משרדים", 4, "ds", "m"); t(302, y - 32, "גיליון 1 מתוך 1", 3, "ds", "m")
    # second column: areas, parking, legend, surroundings
    X = 194; y = H - 14; t(100, y, "טבלת שטחים (מ\"ר)", 4.2, "frb", "m"); y -= 6; cols = (X, X - 50, X - 88, X - 126, X - 162); rows = [("קומה", "שטח עיקרי", "שטח שירות", 'סה"כ', "משרדים")]; S = [0, 0, 0]
    for lv, n in (("L00", "קומת כניסה"), ("L01", "קומה א'"), ("L02", "קומה ב'")): a = sum(r.get("area_printed") or 0 for r in F[lv].rooms if r["kind"] in ("office", "retail")); b = Polygon(B.OUTLINE).area - a; c = sum(r["kind"] == "office" for r in F[lv].rooms); S = [S[0] + a, S[1] + b, S[2] + c]; rows.append((n, f"{a:.2f}", f"{b:.2f}", f"{a + b:.2f}", str(c)))
    rows += [("גג", "0.00", "36.10", "36.10", "-"), ('סה"כ', f"{S[0]:.2f}", f"{S[1] + 36.1:.2f}", f"{S[0] + S[1] + 36.1:.2f}", str(S[2]))]; y0 = y
    for r in rows: y -= 8; [t(x - 2, y + 3, v, 2.4, "frb" if r is rows[0] else "ds") for x, v in zip(cols, r)]; d.line("E-FINE", (6, y), (X, y))
    d.rect("E-LINE", 6, y, X, y0); [d.line("E-FINE", (x, y), (x, y0)) for x in cols[1:]]; y -= 14; t(100, y, "מאזן חניה", 4.2, "frb", "m"); y -= 6; y0 = y
    for r in (("שימוש", 'שטח מ"ר', "תקן", "נדרש", "מוצע"), ("משרדים", f"{S[0]:.0f}", "1:40", f"{S[0] / 40:.0f}", "10"), ("אופניים", "", "1:200", f"{S[0] / 200:.0f}", "12")): y -= 8; [t(x - 2, y + 3, v, 2.4) for x, v in zip(cols, r)]; d.line("E-FINE", (6, y), (X, y))
    d.rect("E-LINE", 6, y, X, y0); y -= 14; t(100, y, "מקרא", 4.2, "frb", "m")
    for n, k in (("בטון מזוין", 0), ("קיר חוץ: בלוק 30 וחיפוי אבן", 1), ("קיר בלוקים", 2), ("מחיצת גבס", 3), ("גבול מגרש", 4), ("קו בניין", 5)):
        y -= 11; q = box(14, y, 54, y + 5); t(X - 4, y + 2.5, n, 2.6)
        if k < 4: k == 0 and [d.line("E-HATCH", (15 + 2.1 * i, y + 1.2 + (i % 3)), (15.3 + 2.1 * i, y + 1.4 + (i % 3))) for i in range(18)]; k == 1 and d.hatch("E-HATCH", q, 1.2, 45); k == 2 and d.fill("E-FILL", q); d.outline("E-WALL", q)
        else: d.line("C-PROP" if k == 4 else "E-BLINE", (14, y + 2.5), (54, y + 2.5))
    y -= 16; t(100, y, 'תרשים סביבה   קנ"מ 1:2500', 4.2, "frb", "m"); y -= 6; h = 118; r = (10, y - h, 190, y); d.rect("E-LINE", *r); y -= h; rng = np.random.default_rng(3)
    for a, b in (((10, y + 30), (190, y + 52)), ((10, y + 24), (190, y + 46)), ((70, y), (52, y + h)), ((76, y), (58, y + h)), ((140, y), (124, y + h)), ((145, y), (129, y + h)), ((10, y + 84), (190, y + 100)), ((10, y + 80), (190, y + 96))): d.line("E-FINE", a, b)
    for x, z in ((20, 60), (38, 64), (84, 66), (104, 70), (150, 74), (168, 62), (22, 8), (44, 12), (88, 12), (112, 20), (156, 14), (176, 24), (30, 100), (90, 106), (160, 108)): a, b = rng.uniform(5, 11, 2); d.rect("E-FINE", x - a / 2, y + z - b / 2, x + a / 2, y + z + b / 2)
    k = [(96 + (p[0] * .966 - p[1] * .259) * .4, y + 58 + (p[0] * .259 + p[1] * .966) * .4) for p in B.OUTLINE]; d.fill("E-FILL", k, (.85, 0, 0)); return d


def inside(d, x0, y0, x1, y1):
    """a drawing cut to a window"""
    w = box(x0, y0, x1, y1); o = Own()
    for e in d.e:
        if e[0] == "line": z = LineString([*e[2], e[2][0]] if e[3] else e[2]).intersection(w); [o.line(e[1], *c.coords) for c in getattr(z, "geoms", [z]) if c.geom_type == "LineString" and c.length > .01]
        elif e[0] == "hatch": o.hatch(e[1], e[2].intersection(w), *e[3:])
        elif e[0] == "fill": z = Polygon(e[2][0]).intersection(w); z.area > 1e-6 and o.fill(e[1], z, e[3])
        elif w.buffer(-1).contains(Point(e[2])): o.e.append(e)
    return o


def north(d, p, a, r=13):
    """arrow in a circle, a = direction of north on the sheet"""
    p = np.array(p, float); u = np.array((math.cos(math.radians(a)), math.sin(math.radians(a)))); n = N(u); d.circle("E-LINE", p, r * .62); d.fill("E-LINE", [tuple(p + u * r), tuple(p - u * r * .7 + n * r * .4), tuple(p - u * r * .4)], K); d.line("E-LINE", p + u * r, p - u * r * .7 - n * r * .4, p - u * r * .4); d.text("E-LINE", p + u * (r + 5), "צ", 5, 0, "m", "frb")


def title(d, x, y, he, sc="1:100"): w = len(he) * 2.3 + 8; d.text("E-LINE", (x, y), he, 6.0, 0, "m", "frb").line("E-LINE", (x - w, y - 5), (x + w, y - 5)).line("E-FINE", (x - w, y - 6.2), (x + w, y - 6.2)); d.text("E-LINE", (x, y - 11), f'קנ"מ {sc}', 3.6, 0, "m", "ds")


def make(path):
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    from reportlab.pdfgen import canvas
    cad.fonts(); [pdfmetrics.registerFont(TTFont(k, f)) for k, f in (("fr", "/usr/share/fonts/truetype/freefont/FreeSerif.ttf"), ("frb", "/usr/share/fonts/truetype/freefont/FreeSerifBold.ttf"), ("ds", "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"))]
    F = B.build(); bl = Blocks(D.size); path.parent.mkdir(parents=True, exist_ok=True); c = canvas.Canvas(str(path), pageCompression=1, invariant=1); c.setTitle("Permit"); skip = ("S-GRID", "S-GRID-IDEN"); parts = []; add = lambda w, f: parts.append((w, f))
    Y = 124
    def storey(lv):
        def f(p, q, x):
            a = math.radians(TURN); o = np.array((x + (196 if lv == "L00" else 135), Y)) - np.array((math.cos(a), math.sin(a))) * B.SE[0] * 10; PLACES[lv] = [round(float(v), 3) for v in o]                    # the south-east corner stands at x + 135, Y
            p.place(plan(F[lv], bl), o, 100, TURN, blocks=bl); title(q, x + (330 if lv == "L00" else 245), 40 if lv != "L00" else 30, TITLE[lv]); lv == "L00" and north(q, (x + 588, 520), B.BEARING + TURN)
        return f
    def fronts(p, q, x): p.place(O.elevation(), (x + 150, 420), 100, skip=skip); title(q, x + 280, 398, "חזית מזרחית"); p.place(south(), (x + 52, 232), 100); title(q, x + 280, 206, "חזית דרומית")
    def cutsite(p, q, x): w = (x + 8, 278, x + 377, 574); o = (x + 135, 352); p.place(inside(O.site(), *((w[0] - o[0]) / 4, (w[1] - o[1]) / 4, (w[2] - o[0]) / 4, (w[3] - o[1]) / 4)), o, 250); q.rect("E-FINE", *w); title(q, x + 190, 262, "תכנית העמדה", "1:250"); north(q, (x + 350, 540), 90); p.place(O.section(), (x + 95, 66), 100, skip=skip); title(q, x + 175, 34, "חתך א-א")
    add(575, fronts); [add(w, storey(lv)) for lv, w in (("L03", 490), ("L02", 490), ("L01", 490), ("L00", 625))]; add(385, cutsite); add(405, lambda p, q, x: p.place(form(F), (x, 10), 1000))
    if "--pages" in sys.argv:
        for w, f in parts: p = Plot(c, w + 30, 594); q = Own(); q.mm = 1.; f(p, q, 15); q.rect("E-HEVY", 10, 10, w + 20, 584); p.place(q, (0, 0), 1000); c.showPage()
    else:
        W = sum(w for w, _ in parts) + 25; p = Plot(c, W, 594); q = Own(); q.mm = 1.; q.rect("E-HEVY", 10, 10, W - 10, 584); x = 15
        for w, f in parts: f(p, q, x); x += w
        for v in np.arange(W - 10 - 210, 10, -210): q.line("E-FINE", (v, 584), (v, 590)).line("E-FINE", (v, 4), (v, 10))
        p.place(q, (0, 0), 1000)
    c.save(); return path


PLACES = {}
if __name__ == "__main__": q = make((Path(sys.argv[sys.argv.index("--out") + 1]) if "--out" in sys.argv else B.REPO / "buildings/ofek3/input/alternatives") / "ofek3_permit_sheet.pdf"); print(q, q.stat().st_size // 1024, "KB")
