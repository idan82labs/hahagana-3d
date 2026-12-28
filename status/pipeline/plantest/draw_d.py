#!/usr/bin/env python3
"""A fourth hand: Hadas 5 and Ofek 3 as plots of an office that plots in black only.

    python3 status/pipeline/plantest/draw_d.py [hadas5 | ofek3] [--out DIR]          -> buildings/<building>/input/alternatives/<building>_plot.pdf
    [--fonts] [--edges] [--upright] [--apart]          to find a cause, each takes one difficulty away: letters as text, walls with edges, plans not turned, one plan a page

Two plans and a section on a page, plans turned by 7 degrees on the paper, walls as hatches without edges (concrete solid, blocks and outer walls as lines), solid columns in the walls, partitions as
two lines, every letter exploded into strokes, arcs as polylines, dashes as single lines, no colours, no layers; windows of four lines without a frame, posts of the curtain wall as single strokes,
lifts as a crossed shaft with the counterweight, doors as one line and an arc, dimension chains with filled arrow heads, simple furniture.
"""
import math, subprocess, sys
from pathlib import Path
import numpy as np
from shapely.geometry import LineString, Polygon, Point
from shapely.ops import unary_union

HERE = Path(__file__).resolve().parent; sys.path.insert(0, str(HERE)); opt = [a for a in sys.argv[1:] if a not in ("hadas5", "ofek3")]
if len(sys.argv) == len(opt) + 1: sys.exit(max(subprocess.run([sys.executable, __file__, b, *opt]).returncode for b in ("hadas5", "ofek3")))        # one building in one run
which = next(a for a in sys.argv[1:] if a not in opt)
if which == "ofek3": import draw_ofek as O; B, D, sec = O.B, O.D, O                      # noqa: E402
else: import draw as D; B, sec = D.B, D                                                 # noqa: E402
import cad                                                                              # noqa: E402
from cad import LAYERS, Dwg, Plot, T, hatch_lines, runs                                 # noqa: E402

U, N = D.U, D.N; K = (0, 0, 0)
for w in (5, 9, 13, 18, 25, 35, 50, 70): LAYERS[f"D-{w}"] = (w / 100, K, None, 7)
TURN = 0. if "--upright" in opt else 7.


# ------------------------------------------------------------------ letters of one stroke, as the shape fonts of CAD programs draw them: a grid of 4 x 6, capitals from 0 to 6, a and b below the line
G = {
 "0": "10 30 41 45 36 16 05 01 10", "1": "14 26 20", "2": "05 16 36 45 44 00 40", "3": "05 16 36 45 44 33 42 41 30 10 01;13 33", "4": "30 36 02 42", "5": "46 06 03 33 42 41 30 10 01", "6": "46 16 04 01 10 30 41 42 33 13 02", "7": "06 46 10",
 "8": "13 04 05 16 36 45 44 33 13 02 01 10 30 41 42 33", "9": "00 30 42 45 36 16 05 04 13 33 44", "A": "00 26 40;12 32", "B": "00 06 36 45 44 33 03;33 42 41 30 00", "C": "45 36 16 05 01 10 30 41", "D": "00 06 26 44 42 20 00", "E": "46 06 00 40;03 33", "F": "46 06 00;03 33",
 "G": "45 36 16 05 01 10 30 41 43 23", "H": "00 06;40 46;03 43", "I": "20 26", "J": "46 41 30 10 01", "K": "00 06;46 03 40", "L": "06 00 40", "M": "00 06 23 46 40", "N": "00 06 40 46", "O": "10 30 41 45 36 16 05 01 10", "P": "00 06 36 45 44 33 03", "Q": "10 30 41 45 36 16 05 01 10;22 40",
 "R": "00 06 36 45 44 33 03;23 40", "S": "45 36 16 05 04 13 33 42 41 30 10 01", "T": "06 46;26 20", "U": "06 01 10 30 41 46", "V": "06 20 46", "W": "06 10 24 30 46", "X": "00 46;06 40", "Y": "06 23 46;23 20", "Z": "06 46 00 40",
 ".": "20 21", ",": "21 1a", ":": "21 22;24 25", "-": "13 33", "/": "00 46", "+": "03 43;21 25", "=": "02 42;04 44", "±": "04 44;22 26;01 41", "'": "26 24", '"': "16 14;36 34", "(": "36 24 22 30", ")": "16 24 22 10", "%": "00 46;06 16 15 05 06;30 40 41 31 30", "²": "14 34;15 36", " ": "",
 "א": "05 40;45 44 33;01 02 13;01 00", "ב": "05 35 44 40;00 40", "ג": "15 35 31 40;32 10", "ד": "05 45;35 30", "ה": "05 35 44 40;03 00", "ו": "25 35 30", "ז": "15 45;35 30", "ח": "00 05;05 35 44 40", "ט": "05 01 10 30 41 44 35 24", "י": "25 35 33", "כ": "05 35 44 41 30 00", "ך": "05 45 4b",
 "ל": "07 05 45 43 20", "מ": "00 04 15 35 44 40 20;05 14", "ם": "05 45 40 00 05", "נ": "15 35 30 10", "ן": "25 35 3b", "ס": "05 45 42 30 10 02 05", "ע": "05 22;45 42 00", "פ": "13 03 05 35 44 41 30 00", "ף": "13 03 05 35 44 4b", "צ": "05 40 00;45 23", "ץ": "05 23;45 23 2b", "ק": "05 35 44 42 30;03 0b", "ר": "05 35 44 40", "ש": "05 01 10 30 41 45;25 22 11", "ת": "05 35 44 40;15 11 00",
}
V = {**{str(i): i for i in range(10)}, "a": -1, "b": -2}


def strokes(t, h):
    """polylines of a line of text, left end at 0, baseline at 0, capitals h high; and its width"""
    k = h / 6; x = 0; out = []
    for ch in "".join(runs(t)):
        g = G.get(ch) or G.get(ch.upper())
        if g is None: g = "" if ch == " " else "13 33"
        P = [[(V[q[0]], V[q[1]]) for q in s.split()] for s in g.split(";") if s]
        lo, hi = (min(p[0] for s in P for p in s), max(p[0] for s in P for p in s)) if P else (0, 2)
        out += [[((x + p[0] - lo) * k, p[1] * k) for p in s] for s in P]; x += hi - lo + 1.7
    return out, max(0, x - 1.7) * k


class Ink(Dwg):
    """everything becomes single lines and solid areas"""
    mm = .1
    def pen(s, L): return L if L.startswith("D-") else "D-" + str(min((5, 9, 13, 18, 25, 35, 50, 70), key=lambda v: abs(v - LAYERS[L][0] * 100)))
    def line(s, L, *p, close=False):
        p = [(float(q[0]), float(q[1])) for q in p]; p = p + [p[0]] if close else p; dash, l = LAYERS[L][2], s.pen(L)
        if not dash: s.e.append(("line", l, p, False)); return s
        for a, b in zip(p, p[1:]):
            L_ = math.dist(a, b); u = (np.array(b) - a) / max(L_, 1e-9); x = 0; i = 0
            while x < L_:
                y = min(L_, x + dash[i % len(dash)] * s.mm)
                if i % 2 == 0: s.e.append(("line", l, [tuple(np.array(a) + u * x), tuple(np.array(a) + u * y)], False))
                x = y; i += 1
        return s
    def arc(s, L, c, r, a0, a1): n = max(5, math.ceil(abs(a1 - a0) / 9)); return s.line(L, *[(c[0] + r * math.cos(t), c[1] + r * math.sin(t)) for t in np.radians(np.linspace(a0, a1, n + 1))])
    def circle(s, L, c, r): return s.arc(L, c, r, 0, 360)
    def ell(s, L, c, rx, ry, rot=0): m = T.of(c, rot); return s.line(L, *[m((rx * math.cos(t), ry * math.sin(t))) for t in np.linspace(0, 2 * math.pi, 25)])
    def hatch(s, L, g, step, angle, name="ANSI31"):
        for a in (angle, angle + 90) if name == "NET" else (angle,):
            for c in hatch_lines(g, step, a): s.line(L, *c)
        return s
    def fill(s, L, g, col=None):
        n = len(s.e); super().fill(L, g, col or LAYERS[L][1]); s.e[n:] = [("fill", "D-5", e[2], (lambda v: (v, v, v))(0. if max(e[3]) < .5 else round(sum(e[3]) / 3, 2))) for e in s.e[n:]]; return s
    def text(s, L, p, t, h=2.5, rot=0, al="m", font="sans"):
        if "--fonts" in opt: s.e.append(("text", s.pen(L), tuple(p), str(t), h, rot, al, "sans")); return s
        q, w = strokes(str(t), h * s.mm); m = T.of(p, rot); x = {"m": -w / 2, "l": 0, "r": -w}[al]; l = "D-25" if h >= 2.8 else "D-18" if h >= 1.9 else "D-13"
        for c in q: s.e.append(("line", l, [m((a + x, b - h * s.mm / 2)) for a, b in c], False))
        return s
    def dim(s, a, b, at, ang=0, ext=None, h=2.0, txt=None, cm=True):
        r = math.radians(ang); u, v = np.array((math.cos(r), math.sin(r))), np.array((-math.sin(r), math.cos(r))); a, b, at = (np.array(q, float) for q in (a, b, at)); P, Q = at + u * ((a - at) @ u), at + u * ((b - at) @ u); l = math.dist(P, Q); m = s.mm; s.line("D-9", P, Q)
        if l < 1e-6: return s
        e = (Q - P) / l
        for p, q, k in ((a, P, 1), (b, Q, -1)):
            g = float((p - q) @ v); f = np.sign(g) if abs(g) > m * .1 else 1; s.line("D-9", q - v * f * 1.0 * m, q + v * (f * ext * m if ext else g - f * min(1. * m, abs(g))))
            z = min(2.0 * m, l * .45); s.fill("D-5", [tuple(q), tuple(q + e * k * z + v * z * .17), tuple(q + e * k * z - v * z * .17)], K)
        t = txt or f"{round(l * 200) / 2:g}"; rot = (ang + 180) % 360 - 180; up = 1 if -90.5 < rot <= 89.5 else -1; return s.text("D-13", (P + Q) / 2 + v * up * (h * .5 + .7) * m, t, h, rot if up > 0 else rot + 180)


D.Dwg = Ink
if which == "ofek3": O.Dwg = Ink


# ------------------------------------------------------------------ symbols of this office
def piece(d, id, p, rot, w, h):
    m = T.of(p, rot); f = lambda *q, L="D-9": d.line(L, *(m(z) for z in q)); r = lambda x0, y0, x1, y1, L="D-9": d.line(L, *(m(z) for z in ((x0, y0), (x1, y0), (x1, y1), (x0, y1))), close=True); o = lambda x, y, a, b, n=16, L="D-9": d.line(L, *(m((x + a * math.cos(t), y + b * math.sin(t))) for t in np.linspace(0, 2 * math.pi, n + 1)))
    x, y = w / 2, h / 2
    if id == "wc_pan": r(-.19, -y, .19, -y + .17, "D-13"); o(0, .06, .18, (h - .2) / 2, 18, "D-13"); return
    if id in ("basin_counter", "basin_acc"): r(-x, -y, x, y, "D-13"); o(0, .02, .17, .13, 14, "D-13"); return
    if id == "urinal": f((-.17, -y), (-.17, .02), (-.1, .15), (.1, .15), (.17, .02), (.17, -y), L="D-13"); return
    if id == "grab_bars": f((-x, -y), (-x, y)); f((x, -y), (x, y)); return
    if id in ("chair_task", "chair_visitor", "chair_meeting", "cafe_chair"): r(-.22, -.2, .22, .22); f((-.24, -.26), (.24, -.26)); return
    if id.startswith(("table_round", "lobby_table", "coffee_table")): o(0, 0, x, y, 20); return
    if id.startswith("plant"): o(0, 0, x * .8, y * .8, 12); [f((0, 0), (x * .8 * math.cos(t), y * .8 * math.sin(t))) for t in np.linspace(0, 2 * math.pi, 7)[:-1]]; return
    if id.startswith(("sofa", "armchair", "lobby_sofa", "lobby_armchair")): r(-x, -y, x, y); f((-x, -y + .2), (x, -y + .2)); return
    if id in ("cabinet_tall", "cabinet_low", "fridge", "display_fridge", "shelf_wall", "lockers"): r(-x, -y, x, y); f((-x, -y), (x, y)); return
    if id == "kitchen_counter": r(-x, -y, x, y); r(-x + .2, -y + .12, -x + .65, y - .12, "D-13"); r(x - .7, -y + .1, x - .1, y - .1); return
    r(-x, -y, x, y)


def door(d, q, u, t, tag):
    c = np.array(q["c"], float); n = N(u); at = lambda x, y: tuple(c + u * x + n * y); w = q["w"]
    if q["kind"] == "elevator": [d.line("D-18", at(-w / 2, y), at(w / 2, y)) for y in (-t / 2 + .04, -t / 2 + .09)]; return
    if q["kind"] == "sliding" or not q.get("hinge"): d.line("D-18", at(-w / 2, .02), at(.05, .02)); d.line("D-18", at(-.05, -.03), at(w / 2, -.03)); return
    for h, o in ((q["hinge"], q["open_to"]), (q.get("hinge2"), q.get("open_to2"))):
        if not h: continue
        h, o = np.array(h, float), np.array(o, float); l = math.dist(h, o); a0 = math.atan2(*(o - h)[::-1]); v = c - h; v = u * np.sign(v @ u); a1 = math.atan2(v[1], v[0]); a1 = a0 + (a1 - a0 + math.pi) % (2 * math.pi) - math.pi; d.line("D-25", h, o); d.line("D-9", *[h + l * np.array((math.cos(a), math.sin(a))) for a in np.linspace(a0, a1, 11)])
    if q.get("leaf") == "cubicle": return
    p = c - U(q["hinge"], q["open_to"]) * (t / 2 + .30); d.text("D-13", p, f"D{tag}", 1.2)


def plan(s, roof):
    d = Ink(); lay = [v["plan"] for v in s.layouts.values()]; walls = s.walls + [w for v in lay for w in v["walls"]]; doors = s.doors + [q for v in lay for q in v["doors"]]; W = {w["id"]: w for w in walls}; cut = D.openings(s, doors, W); low = lambda w: w["kind"] == "parapet" or w.get("cubicle")
    mass = lambda K: unary_union([B.rect(w["a"], w["b"], w["t"]).buffer(5e-4, join_style=2) for w in walls if not low(w) and w["kind"] in K] or [Polygon()]); cols = unary_union([s.solid(q) for q in s.solids] or [Polygon()]); conc = mass(("core", "mamad")).difference(cut).difference(cols); ext = mass(("ext_solid",)).difference(cut).difference(cols).difference(conc); block = mass(("demising", "shaft")).difference(cut).difference(cols).difference(conc).difference(ext); part = mass(("partition", "wc")).difference(cut).difference(unary_union([conc, ext, block, cols]))
    for r in s.rooms:
        if r["kind"] in ("wc_m", "wc_f", "wc_acc"): d.hatch("D-5", Polygon(r["poly"], r.get("holes")), .20, 0, "NET")
    cat = D.size
    for i in s.fixtures + [i for v in lay for i in v["items"]]:
        if i["id"] not in D.SKIP: w, h = i.get("wd") or cat(i["id"]); piece(d, i["id"], i["p"], i.get("rot", 0), w, h)
    d.fill("D-5", conc, (.30, .30, .30)); d.hatch("D-9", ext, .10, 45); d.hatch("D-9", block, .08, 45)
    if "--edges" in opt: d.outline("D-35", conc).outline("D-35", ext).outline("D-25", block)
    d.outline("D-18", part); d.fill("D-5", cols, K)
    for w in walls:
        if w["kind"] == "parapet": d.outline("D-18", B.rect(w["a"], w["b"], w["t"]).difference(unary_union([ext, conc])))
        elif w["kind"] == "partition_glass": d.outline("D-13", B.rect(w["a"], w["b"], max(w["t"], .04)).difference(cut))
        elif w.get("cubicle"): d.outline("D-13", B.rect(w["a"], w["b"], .03).difference(cut))
    for i, q in enumerate(doors, 1): w = W[q["wall"]]; door(d, q, U(w["a"], w["b"]), w["t"], i)
    for f in s.facade:
        a = np.array(f["a"], float); u = U(f["a"], f["b"]); n = N(u); at = lambda x, y: tuple(a + u * x + n * y); L = math.dist(f["a"], f["b"]); gate = sorted((q["s0"], q["s1"]) for q in f["doors"])
        for w in f["windows"]: [d.line("D-13", at(w["s0"], y), at(w["s1"], y)) for y in (.0, .10, .15, f["depth"])]
        if f["kind"] != "punched":
            x = 0
            for g0, g1 in [*gate, (L, L)]: g0 > x + .01 and [d.line("D-13", at(x, y), at(g0, y)) for y in (.05, .11)]; x = g1
            for x in [x for x in f["stations"] if not any(g0 - .04 < x < g1 + .04 for g0, g1 in gate)] + [x for g in gate for x in g]: d.line("D-35", at(x, 0), at(x, .18))
        for i, q in enumerate(f["doors"]): door(d, q, u, f["depth"], 60 + i)
    g = s.level == "L00"
    for q in s.stairs:
        F, G = q["flights"]; up = [np.array(p) for p in F["treads"]]; dn = [np.array(p) for p in G["treads"]]; m = [p.mean(0) for p in up]; u = U(m[0], m[-1]); v = U(*up[0]); w = F["width"]; k = len(up) * .55
        for i, p in enumerate(up): d.line("D-13" if roof or not g or i < k else "A-STRS-HIDN", *p)
        for p in dn: d.line("D-13" if not g else "A-STRS-HIDN", *p)
        for c in ([p.mean(0) for p in dn], m): [d.line("D-13", c[0] + v * e * w / 2, c[-1] + v * e * w / 2) for e in (-1, 1)]
        if not roof: c = m[0] + u * k * B.GOING; d.line("D-13", c + v * (w / 2 + .1) + u * .3, c + v * .07 + u * .05, c + v * .12 - u * .12, c - v * .12 + u * .12, c - v * .07 - u * .05, c - v * (w / 2 + .1) - u * .3)
        e = m[int(k) - 1] if g else m[-1]; d.line("D-13", m[0] - u * .2, e); d.fill("D-5", [tuple(e + u * .22), tuple(e + v * .07), tuple(e - v * .07)], K); d.text("D-13", m[0] - u * .5, "DN" if roof else "UP", 1.5)
    for e in s.lifts:
        c = [np.array(p) for p in e["shaft"]]; k = [np.array(p) for p in e["car"]]; d.line("D-13", *c, close=True).line("D-13", c[0], c[2]).line("D-13", c[1], c[3]); b = (k[2] + k[3]) / 2; o = U((k[0] + k[1]) / 2, b); v = N(o); b = b + o * .22; d.line("D-18", *(b + v * x + o * y for x, y in ((-.5, -.07), (.5, -.07), (.5, .07), (-.5, .07))), close=True)
    if roof:
        for q in s.structures:
            if "poly" in q: d.line("D-13", *q["poly"], close=True); p = q["poly"]; q["kind"] != "pv" and d.line("D-9", p[0], p[2])
            elif q["kind"] == "tank": d.circle("D-13", q["c"], q["r"])
    for i, r in enumerate(s.rooms, 1):
        p = np.array(r["label"]); a = Polygon(r["poly"], r.get("holes")).area; big = r["kind"] in ("office", "retail"); h = 3.0 if big else 2.2 if a > 12 else 1.5
        if r["kind"] == "shaft": d.line("D-9", r["poly"][0], r["poly"][len(r["poly"]) // 2]); continue
        d.text("D-18", p + (0, h * .10), r["name_he"], h)
        if r.get("area_printed") and a > 1.6: d.text("D-13", p - (0, h * .09), f"{r['area_printed']:.1f} {D.SM}", h * .75)
    z = next(l["ffl"] for l in B.levels()["levels"] if l["plan"] == s.level); r = next(q for q in s.rooms if q["kind"] in ("lobby", "corridor") or roof); q = np.array(r["label"]) + (1.9, 1.0); d.circle("D-13", q, .22); d.line("D-13", q - (.34, 0), q + (.34, 0)).line("D-13", q - (0, .34), q + (0, .34)); d.text("D-18", q + (.5, .2), f"{z:+.2f}" if z else "±0.00", 2.0, 0, "l"); return d


def measures(d, s):
    lay = [w for v in s.layouts.values() for w in v["plan"]["walls"]]
    for c in D.chains(B, s, lay):
        for a, b in zip(c["pts"], c["pts"][1:]): math.dist(a, b) > .02 and d.dim(a, b, c["at"], c["ang"], c["ext"], 1.7)
    if which == "ofek3": O.axes(d)
    else: D.axes(d)
    return d


# ------------------------------------------------------------------ pages
class Sheet(Ink): mm = 1.


def block(W, H, no, he, en, scale, lean):
    """title block along the lower right corner, notes and a north arrow"""
    q = Sheet(); x1, y0, w = W - 10, 10, 180; q.rect("D-50", 20, 10, W - 10, H - 10); x0 = x1 - w; q.rect("D-50", x0, y0, x1, y0 + 150)
    for y in (22, 40, 58, 76, 100, 124): q.line("D-18", (x0, y), (x1, y))
    name = "אופק 3" if which == "ofek3" else "הדס 5"; t = lambda y, s, h, al="r", x=None: q.text("D-18", (x or x1 - 5, y), s, h, 0, al); t(142, "אדריכלות ובינוי", 5); t(131, "ARCHITECTS", 3); t(112, name, 9); t(90, "בניין משרדים", 5); t(81, "OFFICE BUILDING", 3); t(67, he, 5); t(49, en.upper(), 3.2); t(31, f'קנ"מ 1:{scale}', 4.5); t(31, "SCALE", 2.5, "l", x0 + 60); t(16, no, 5); t(16, "SHEET", 2.5, "l", x0 + 5)
    y = 185
    for s in ('כל המידות בס"מ', "אין למדוד מתוך השרטוט", "מידות דלת לפי רשימה", "המפלסים במטרים"): t(y, s, 2.6); y += 6
    t(y + 2, "הערות", 4); c = np.array((x0 + 45, 215.)); a = math.radians(90 + lean); u = np.array((math.cos(a), math.sin(a))); n = N(u); q.circle("D-18", c, 14); q.line("D-25", c - u * 14, c + u * 20); q.fill("D-5", [tuple(c + u * 20), tuple(c + u * 6 + n * 5), tuple(c + u * 6 - n * 5)], K); q.text("D-25", c + u * 26, "N", 5, math.degrees(a) - 90); return q


def main():
    from reportlab.pdfgen import canvas
    path = (Path(sys.argv[sys.argv.index("--out") + 1]) if "--out" in sys.argv else B.REPO / f"buildings/{which}/input/alternatives") / f"{which}_plot.pdf"; path.parent.mkdir(parents=True, exist_ok=True); cad.fonts(); c = canvas.Canvas(str(path), pageCompression=1, invariant=1); F = B.build(); lean = B.BEARING - 90 + TURN
    if which == "hadas5": W, H, scale, FL = 1189, 841, 100, dict(L00="תכנית קומת קרקע", L01="תכנית קומה 1", L02="תכנית קומות 2-3", L04="תכנית קומה 4", L05="תכנית גג"); pages = [("L00", "L01", "s"), ("L02", "L04"), ("L05", "e")]; at = [(118, 88), (118, 470)]; right = (690, 470); size = (90, -50)
    else: W, H, scale, FL = 1480, 841, 100, dict(L00="תכנית קומת כניסה", L01="תכנית קומה ראשונה", L02="תכנית קומה שנייה", L03="תכנית גג"); pages = [("L00", "L01", "s"), ("L02", "L03", "e")]; at = [(110, 330), (720, 330)]; right = (120, 95); size = (90, -56)
    if "--apart" in opt: pages = [(k,) for p in pages for k in p]
    for i, p in enumerate(pages, 1):
        P = Plot(c, W, H); q = block(W, H, f"A-{100 + i}", " + ".join(FL[k] for k in p if k in FL) or "חתך", "PLANS" + (" AND SECTION" if "s" in p else ""), scale, lean); n = 0
        for k in p:
            if k in FL:
                roof = k == pages[-1][0] and k in ("L05",) or k == "L03"; d = measures(plan(F[k], roof), F[k]); a = np.array(at[n], float); n += 1; P.place(d, tuple(a), scale, TURN); r = math.radians(TURN); e = a + (size[0] * math.cos(r) - size[1] * math.sin(r), size[0] * math.sin(r) + size[1] * math.cos(r)); q.text("D-25", e, FL[k], 5, TURN); q.text("D-18", e - (0, 7), f'קנ"מ 1:{scale}', 3, TURN)
            else: z = right if k == "s" else (right[0] - 40, right[1]) if which == "hadas5" else (right[0] + 170, right[1]); P.place(sec.section() if k == "s" else sec.elevation(), z, scale); q.text("D-25", (z[0] + 130, z[1] - 62), "חתך א-א" if k == "s" else "חזית", 5); q.text("D-18", (z[0] + 130, z[1] - 70), f'קנ"מ 1:{scale}', 3)
        P.place(q, (0, 0), 1000); c.showPage()
    c.save(); print(path, path.stat().st_size // 1024, "KB")


if __name__ == "__main__": main()
