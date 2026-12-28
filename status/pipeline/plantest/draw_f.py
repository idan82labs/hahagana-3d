#!/usr/bin/env python3
"""A sixth hand: Ofek 3 as the tender set of an office that works with a building model: three sheets with two drawings on each, one with lists.

    python3 status/pipeline/plantest/draw_f.py [--out DIR]          -> buildings/ofek3/input/alternatives/ofek3_tender.pdf
    [--sizes] [--plain] [--apart]          to find a cause, each takes one difficulty away: sizes at doors and windows instead of tags, walls without layers and patterns, one plan a page

Sheets of 1320 x 594 mm with title, legend, notes and a star for the north in a strip on the left; plans 1:100, the lower storey at the right; section and front; lists of doors, windows and walls.
Walls show their layers: outer walls of blocks (net of lines) with a strip of stone facing, concrete with pairs of slanting lines, gypsum with the lines of its boards; columns with an axis cross,
grid lines through the whole plan, Hebrew letters and numbers in their bubbles.  Doors with frame and leaf, windows with frame, sill and window board, posts of the curtain wall with their caps;
both have a tag (sizes stand in the lists).  Every room has a stamp: number, name, area, finishes.  Dimensions in centimetres.  Furniture and sanitary ware are of another library.
"""
import math, re, sys
from pathlib import Path
import numpy as np
import shapely
from shapely import affinity
from shapely.geometry import LineString, Polygon, Point, box
from shapely.ops import unary_union

HERE = Path(__file__).resolve().parent; sys.path.insert(0, str(HERE))
import draw_ofek as O                                                                   # noqa: E402
import cad                                                                              # noqa: E402
from cad import LAYERS, Dwg, Plot                                                       # noqa: E402
from symbols import Blocks, rrect                                                       # noqa: E402
B, D = O.B, O.D; U, N, P, G = D.U, D.N, B.P, cad.GREY; K = G(0); SIZES, PLAIN = "--sizes" in sys.argv, "--plain" in sys.argv
for k, (w, c, dash, aci) in list(LAYERS.items()): v = round(.3 * c[0] + .59 * c[1] + .11 * c[2], 2); LAYERS[k] = (w, G(v if v > .3 else 0), dash, aci)          # black and grey only
LAYERS.update({"I-FURN": (.09, G(.5), None, 8), "P-SANR": (.13, G(.2), None, 8), "A-OVHD": (.13, G(.3), (1.8, 1), 8), "S-GRID": (.13, G(.4), (9, 1.5, 1.5, 1.5), 8), "S-GRID-IDEN": (.25, K, None, 7), "A-DIMS": (.09, K, None, 7), "F-CUT": (.50, K, None, 7), "F-WALL": (.35, K, None, 7),
    "F-PART": (.25, K, None, 7), "F-SKIN": (.13, K, None, 7), "F-FINE": (.09, K, None, 7), "F-LINE": (.18, K, None, 7), "F-CONC": (.13, K, None, 7), "F-NET": (.07, G(.35), None, 8), "F-STONE": (.05, G(.85), None, 9), "F-TILE": (.07, G(.65), None, 9), "F-DASH": (.13, K, (2.2, 1.1), 7), "F-CALL": (.25, K, (4, 1.5), 7),
    "F-SECT": (.70, K, None, 7), "F-RED": (.18, (.85, 0, 0), None, 1), "F-WHITE": (.05, G(1), None, 7), "F-LIST": (.13, G(.3), None, 7)})
NAME = {"L00": "קומת כניסה", "L01": "קומה א'", "L02": "קומה ב'", "L03": "קומת גג"}
AXIS = dict(zip("ABCDEF", "אבגדהו"))


class Own(Dwg):
    """dimensions with a short heavy stroke at the ends, the number above the line"""
    def dim(s, a, b, at, ang=0, ext=None, h=2.0, txt=None, cm=True):
        r = math.radians(ang); u, v = np.array((math.cos(r), math.sin(r))), np.array((-math.sin(r), math.cos(r))); a, b, at = (np.array(q, float) for q in (a, b, at)); A, C = at + u * ((a - at) @ u), at + u * ((b - at) @ u); l = math.dist(A, C); k = .1
        if l < .02: return s
        s.line("A-DIMS", A, C)
        for p, q in ((a, A), (b, C)):
            g = float((p - q) @ v); f = np.sign(g) if abs(g) > .01 else 1; s.line("A-DIMS", q - v * f * 1.5 * k, q + v * f * (min(ext, 2) if ext else 6 if abs(g) > 8 * k else max(0, abs(g) / k - 2)) * k); s.line("F-WALL", q - (u + v) * .07, q + (u + v) * .07)
        z = read(ang); e = 1 if abs((z - ang + 180) % 360 - 180) < 1 else -1; t = txt or f"{round(l * 200) / 2:g}"; h = min(h, 1.8); w = len(t) * h * .58 * k
        return s.text("A-DIMS", (A + C) / 2 + v * e * (h / 2 + .7 + (h + .6 if w > l - .04 else 0)) * k, t, h, z, "m", "sans")


def ring(d, L, g):
    """the edges of an area as closed lines"""
    for q in getattr(g, "geoms", [g]):
        if q.geom_type == "Polygon" and q.area > 1e-5: [d.line(L, *list(Polygon(r).simplify(1e-4).exterior.coords)[:-1], close=True) for r in (q.exterior, *q.interiors)]
    return d


def lines(d, L, g, step, ang, off=0.):
    """slanting lines cut to an area"""
    for q in getattr(g, "geoms", [g]):
        if q.geom_type != "Polygon" or q.area < 1e-5: continue
        r = affinity.rotate(q, -ang, origin=(0, 0)).buffer(1e-5, join_style=2); x0, y0, x1, y1 = r.bounds
        for y in np.arange(math.ceil((y0 - off) / step) * step + off, y1, step):
            c = affinity.rotate(shapely.intersection(LineString([(x0 - 1, y), (x1 + 1, y)]), r, grid_size=1e-5), ang, origin=(0, 0)); [d.line(L, *k.coords) for k in getattr(c, "geoms", [c]) if k.geom_type == "LineString" and k.length > 1e-3]


words = cad.runs; cad.runs = lambda s: [r.replace("\u2010", "-") for r in words(re.sub("(?<=[א-ת])-(?=[0-9])", "\u2010", s))]          # a letter, a hyphen and a number: the hyphen is no minus


# ------------------------------------------------------------------ another library of furniture and sanitary ware: zero = middle, front to +y
F, S = "I-FURN", "P-SANR"
def desk(d, w, h): d.line(F, (-w / 2, -h / 2 + .06), (-w / 2 + .06, -h / 2), (w / 2 - .06, -h / 2), (w / 2, -h / 2 + .06), (w / 2, h / 2), (-w / 2, h / 2), close=True); d.line(F, (-.30, h / 2 - .24), (-.12, h / 2 - .19), (.12, h / 2 - .19), (.30, h / 2 - .24)); d.rect(F, -.09, h / 2 - .19, .09, h / 2 - .08); d.circle(F, (w / 2 - .16, h / 2 - .16), .06)
def swivel(d, w, h): d.circle(F, (0, .02), .19); d.arc(F, (0, .02), .26, 210, 330); d.arc(F, (0, .02), .22, 210, 330); [d.line(F, (.22 * c, .02 + .22 * q), (.26 * c, .02 + .26 * q)) for c, q in ((math.cos(math.radians(a)), math.sin(math.radians(a))) for a in (210, 330))]
def seat(d, w, h): d.line(F, (-w * .40, h * .42), (w * .40, h * .42), (w * .34, -h * .32), (-w * .34, -h * .32), close=True); d.line(F, (-w * .42, -h * .34), (-w * .36, -h * .46), (w * .36, -h * .46), (w * .42, -h * .34))
def boat(d, w, h): t = np.linspace(-1, 1, 15); d.line(F, *[(x * w / 2, h / 2 - .13 * x * x) for x in t], *[(x * w / 2, -h / 2 + .13 * x * x) for x in t[::-1]], close=True); d.line(F, (-w * .3, 0), (w * .3, 0))
def couch(d, w, h, n): d.rect(F, -w / 2, -h / 2, w / 2, h / 2); d.rect(F, -w / 2 + .14, -h / 2 + .20, w / 2 - .14, h / 2 - .03); [d.line(F, (x, -h / 2 + .20), (x, h / 2 - .03)) for x in np.linspace(-w / 2 + .14, w / 2 - .14, n + 1)[1:-1]]
def cupboard(d, w, h, full): d.rect(F, -w / 2, -h / 2, w / 2, h / 2); d.line(F, (0, -h / 2), (0, h / 2)); full and d.line(F, (-w / 2, h / 2), (0, -h / 2), (w / 2, h / 2))
def shrub(d, w, h): r = w / 2; d.circle(F, (0, 0), r * .30); [d.line(F, (r * .30 * math.cos(a), r * .30 * math.sin(a)), (r * .75 * math.cos(a - .16), r * .75 * math.sin(a - .16)), (r * math.cos(a), r * math.sin(a)), (r * .75 * math.cos(a + .16), r * .75 * math.sin(a + .16)), close=True) for a in np.linspace(0, 2 * math.pi, 11)[:-1]]
def pan(d, w, h): r = w / 2; d.rect(S, -r, -h / 2, r, -h / 2 + .15); y = h / 2 - r; d.line(S, (-r, y), (-r, -h / 2 + .19), (r, -h / 2 + .19), (r, y)); d.arc(S, (0, y), r, 0, 180); d.ell(S, (0, y - .06), r * .66, r * .9)
def bowl(d, w, h): rrect(d, S, -.23, -h / 2 + .10, .23, h / 2 - .03, .09); d.circle(S, (0, 0), .025); d.line(S, (-.05, -h / 2 + .05), (.05, -h / 2 + .05)).line(S, (0, -h / 2 + .05), (0, -h / 2 + .17))
def kitchen(d, w, h): d.rect(F, -w / 2, -h / 2, w / 2, h / 2); [rrect(d, S, x, -h / 2 + .13, x + .36, h / 2 - .12, .04) for x in (-w / 2 + .15, -w / 2 + .55)]; [d.circle(S, (x + .18, 0), .025) for x in (-w / 2 + .15, -w / 2 + .55)]; d.line(S, (-w / 2 + .53, -h / 2 + .06), (-w / 2 + .53, -h / 2 + .24)); d.rect(F, w / 2 - .66, -h / 2 + .08, w / 2 - .10, h / 2 - .08); [d.circle(F, (w / 2 - .38 + a * .13, b * .12), .07) for a in (-1, 1) for b in (-1, 1)]
def shelf(d, w, h, n=3): d.rect(F, -w / 2, -h / 2, w / 2, h / 2); [d.line(F, (x, -h / 2), (x, h / 2)) for x in np.linspace(-w / 2, w / 2, n + 1)[1:-1]]
def bench(d, w, h): d.rect(F, -w / 2, -h / 2, w / 2, h / 2); d.line(F, (-w / 2 + .30, -h / 2), (-w / 2 + .30, h / 2 - .30), (w / 2, h / 2 - .30))
MY = dict(desk_bench=desk, desk_exec=desk, chair_task=swivel, chair_visitor=seat, chair_meeting=seat, cafe_chair=lambda d, w, h: (d.circle(F, (0, .02), .19), d.arc(F, (0, .02), .24, 200, 340)), table_meeting=boat, table_meeting_l=boat, table_round_120=lambda d, w, h: (d.circle(F, (0, 0), w / 2), d.circle(F, (0, 0), .10)),
    sofa_3=lambda d, w, h: couch(d, w, h, 3), sofa_2=lambda d, w, h: couch(d, w, h, 2), lobby_sofa=lambda d, w, h: couch(d, w, h, 3), armchair_lounge=lambda d, w, h: couch(d, w, h, 1), lobby_armchair=lambda d, w, h: couch(d, w, h, 1), coffee_table_organic=lambda d, w, h: rrect(d, F, -w / 2, -h / 2, w / 2, h / 2, .1),
    lobby_table_s=lambda d, w, h: d.rect(F, -w / 2, -h / 2, w / 2, h / 2), cabinet_low=lambda d, w, h: cupboard(d, w, h, False), cabinet_tall=lambda d, w, h: cupboard(d, w, h, True), kitchen_counter=kitchen, fridge=lambda d, w, h: (d.rect(F, -w / 2, -h / 2, w / 2, h / 2), d.line(F, (-w / 2, h / 2 - .06), (w / 2, h / 2 - .06)), d.line(F, (-w / 2, -h / 2), (w / 2, h / 2 - .06))),
    display_fridge=lambda d, w, h: shelf(d, w, h, 2), printer_mfp=lambda d, w, h: (d.rect(F, -w / 2, -h / 2, w / 2, h / 2), d.rect(F, -w * .35, -h * .1, w * .35, h * .35)), plant_ficus=shrub, plant_palm=shrub, reception_desk=bench, lobby_desk=bench, cafe_table_sq=lambda d, w, h: d.rect(F, -w / 2, -h / 2, w / 2, h / 2), cafe_counter=bench, cafe_backbar=lambda d, w, h: shelf(d, w, h, 5),
    retail_shelf=shelf, shelf_wall=shelf, phone_booth=lambda d, w, h: (d.rect(F, -w / 2, -h / 2, w / 2, h / 2), d.rect(F, -w / 2 + .06, -h / 2 + .06, w / 2 - .06, h / 2), d.circle(F, (0, -.05), .18)), tv_wall=lambda d, w, h: d.rect(F, -w / 2, -h / 2, w / 2, h / 2), lobby_directory=lambda d, w, h: d.rect(F, -w / 2, -h / 2, w / 2, h / 2), wc_pan=pan, basin_counter=bowl, basin_acc=bowl,
    urinal=lambda d, w, h: (d.line(S, (-.17, -h / 2), (-.17, 0), (-.10, .14), (.10, .14), (.17, 0), (.17, -h / 2), close=True), d.ell(S, (0, .0), .09, .08), d.line(S, (.40, -h / 2), (.40, h / 2 + .10)), d.line(S, (-.40, -h / 2), (-.40, h / 2 + .10))), grab_bars=lambda d, w, h: [d.rect(S, x - .015, -h / 2, x + .015, h / 2) for x in (-w / 2, w / 2)],
    fire_cabinet=lambda d, w, h: (d.rect("F-RED", -w / 2, -h / 2, w / 2, h / 2), d.line("F-RED", (-w / 2, h / 2), (w / 2, -h / 2)), d.circle("F-RED", (-w * .22, -h * .1), .07)), mamad_filter=lambda d, w, h: (d.rect(S, -w / 2, -h / 2, w / 2, h / 2), d.circle(S, (0, 0), .16), d.line(S, (-.16, 0), (.16, 0)), d.line(S, (0, -.16), (0, .16))))


class Library(Blocks):
    def furniture(s, id, wd=None):
        w, h = wd or s.size(id); n = f"{id}_{w * 100:.0f}x{h * 100:.0f}"
        if n not in s: d = Dwg(); MY[id](d, w, h); s[n] = d
        return n


# ------------------------------------------------------------------ tags: every sort of door and window has a letter and a number, its size stands in the lists
def sort(q, wall):
    """א aluminium and glass, מ steel, נ wood, ז glass in glass"""
    k = q["kind"]; v = "א" if wall == "curtain" else "ז" if k == "glass" else "מ" if k == "shelter" or wall in ("core", "mamad", "punched", "ext_solid") else "נ"
    return v, -round(q["w"], 2), round(q["h"], 2), k, q.get("leaf") or ""


def tags(F):
    """{sort: tag}, {sort: how many} for doors, the same for windows"""
    A, C = {}, {}
    for s in F.values():
        lay = [v["plan"] for v in s.layouts.values()]; W = {w["id"]: w["kind"] for w in [*s.walls, *(w for v in lay for w in v["walls"])]}
        for q, w in [(q, W[q["wall"]]) for q in [*s.doors, *(q for v in lay for q in v["doors"])]] + [(q, f["kind"]) for f in s.facade for q in f["doors"]]:
            if q["kind"] != "elevator" and q.get("leaf") != "cubicle": k = sort(q, w); A[k] = A.get(k, 0) + 1
        for f in s.facade:
            for w in f["windows"]: k = (-round(w["s1"] - w["s0"], 2), w["sill"], w["head"]); C[k] = C.get(k, 0) + 1
    n = {}; T = {}
    for k in sorted(A): n[k[0]] = n.get(k[0], 0) + 1; T[k] = f"{k[0]}-{n[k[0]]}"
    return T, A, {k: f"ח-{i + 1}" for i, k in enumerate(sorted(C))}, C


def read(a): z = (a + 180) % 360 - 180; return z if -89.5 < z <= 90.5 else (z + 360) % 360 - 180          # texts are read from below or from the right
def say(d, p, t, h, dy=0., dx=0., al="m", font="sans", L="F-FINE"): return d.text(L, (p[0] + dx * .1, p[1] + dy * .1), t, h, 0, al, font)


def tag(d, p, a, t, six=False):
    """a door has a capsule, a window a hexagon; both lie along the wall"""
    z = math.radians(read(a)); u = np.array((math.cos(z), math.sin(z))); n = N(u); p = np.array(p, float); at = lambda x, y: tuple(p + u * x + n * y); w, h = (.30, .19) if not SIZES else (.55, .19)
    if six: d.line("F-FINE", at(-w - .14, 0), at(-w, h), at(w, h), at(w + .14, 0), at(w, -h), at(-w, -h), close=True)
    else: d.line("F-FINE", at(-w, h), at(w, h)).line("F-FINE", at(-w, -h), at(w, -h)); d.arc("F-FINE", at(w, 0), h, math.degrees(z) - 90, math.degrees(z) + 90); d.arc("F-FINE", at(-w, 0), h, math.degrees(z) + 90, math.degrees(z) + 270)
    d.text("F-FINE", tuple(p), t, 1.7, math.degrees(z), "m", "bold")


# ------------------------------------------------------------------ parts of a plan
def door(d, q, u, t, name=None, sill=False):
    c = np.array(q["c"], float); n = N(u); at = lambda x, y: tuple(c + u * x + n * y); w = q["w"]; r = lambda L, x0, y0, x1, y1: d.line(L, at(x0, y0), at(x1, y0), at(x1, y1), at(x0, y1), close=True); ang = math.degrees(math.atan2(u[1], u[0]))
    if q["kind"] == "elevator": r("F-LINE", -w / 2, -.05, .03, -.01); r("F-LINE", -.03, .01, w / 2, .05); [d.line("F-FINE", at(-w / 2, y), at(w / 2, y)) for y in (-t / 2, t / 2)]; return
    if q["kind"] == "sliding" or not q.get("hinge"):
        for x in (-w / 2, w / 4): r("F-LINE", x, -.045, x + w / 4, -.005)
        for x in (-w / 4, 0): r("F-LINE", x, .005, x + w / 4, .045)
        [d.line("F-FINE", at(-w / 2, y), at(w / 2, y)) for y in (-t / 2, t / 2)]; name and tag(d, at(0, .75), ang, name); return
    if q.get("leaf") != "cubicle": [r("F-LINE", e * w / 2, -t / 2 - .012, e * (w / 2 - .04), t / 2 + .012) for e in (-1, 1)]
    for h, o in ((q["hinge"], q["open_to"]), (q.get("hinge2"), q.get("open_to2"))):
        if not h: continue
        h, o = np.array(h, float), np.array(o, float); l = math.dist(h, o); v = u * np.sign((c - h) @ u); a0, a1 = (math.degrees(math.atan2(k[1], k[0])) for k in (o - h, v)); a1 = a0 + (a1 - a0 + 180) % 360 - 180; b = v * (.10 if q["kind"] == "shelter" else .015 if q["kind"] == "glass" or q.get("leaf") == "cubicle" else .045)
        d.line("F-LINE", h, o, o + b, h + b, close=True); d.arc("F-FINE", h, l, min(a0, a1), max(a0, a1))
    if sill: [d.line("F-FINE", at(-w / 2 + .04, y), at(w / 2 - .04, y)) for y in (-t / 2, t / 2)]
    if name: tag(d, c - U(q["hinge"], q["open_to"]) * (t / 2 + .36), ang, name)


def front(d, f, T, C):
    a = np.array(f["a"], float); u = U(f["a"], f["b"]); n = N(u); at = lambda x, y: tuple(a + u * x + n * y); L = math.dist(f["a"], f["b"]); e = f["depth"]; ang = math.degrees(math.atan2(u[1], u[0])); r = lambda l, x0, y0, x1, y1: d.line(l, at(x0, y0), at(x1, y0), at(x1, y1), at(x0, y1), close=True)
    for w in f["windows"]:
        s0, s1 = w["s0"], w["s1"]; m = (s0 + s1) / 2; r("F-FINE", s0, -.03, s1, .10); r("F-FINE", s0, .17, s1, e + .02); x = [s0, s1 - .06] + ([m - .035] if s1 - s0 > 1.3 else []); [r("F-LINE", v, .10, v + (.07 if v == m - .035 else .06), .17) for v in x]
        g = [s0 + .06, *([m - .035, m + .035] if len(x) > 2 else []), s1 - .06]; [d.line("F-FINE", at(p, y), at(q, y)) for p, q in zip(g[::2], g[1::2]) for y in (.122, .148)]
        tag(d, at(m, -.50), ang, C[(-round(s1 - s0, 2), w["sill"], w["head"])] if not SIZES else f"{(s1 - s0) * 100:.0f}/{(w['head'] - w['sill']) * 100:.0f}", True)
    if f["kind"] != "punched":
        gate = sorted((q["s0"], q["s1"]) for q in f["doors"]); st = sorted([x for x in f["stations"] if not any(g0 - .04 < x < g1 + .04 for g0, g1 in gate)] + [x for g in gate for x in (g[0] - .03, g[1] + .03)]); k = [0.] + [v for x in st for v in (x - .025, x + .025)] + [L]
        for x in st: r("F-LINE", x - .025, .05, x + .025, e - .01); r("F-LINE", x - .025, 0, x + .025, .02)
        for x0, x1 in zip(k[::2], k[1::2]):
            if x1 - x0 > .02 and not any(g0 - .01 < (x0 + x1) / 2 < g1 + .01 for g0, g1 in gate): [d.line("F-FINE", at(x0, y), at(x1, y)) for y in (.02, .05, e - .01)]
        for x in ((L * .28, L * .72) if not gate else (L * .43,)): tag(d, at(x, -.55), ang, "קמ-1", True)
    for q in f["doors"]: door(d, q, u, e, T[sort(q, f["kind"])] if not SIZES else f"{q['w'] * 100:.0f}/{q['h'] * 100:.0f}", True)


def stair(d, s, q, g, roof):
    F1, H = q["flights"]; up = [np.array(p) for p in F1["treads"]]; dn = [np.array(p) for p in H["treads"]]; m = [p.mean(0) for p in up]; u = U(m[0], m[-1]); v = U(*up[0]); w = F1["width"]; k = len(up) * .55
    for i, p in enumerate(up): d.line("F-FINE" if roof or not g or i < k else "F-DASH", *p); (roof or not g or i < k) and d.text("F-FINE", p.mean(0) - v * w * .28 + u * .13, i + 1, 1.0, read(math.degrees(math.atan2(v[1], v[0]))), "m", "sans")
    for i, p in enumerate(dn): d.line("F-FINE" if not g else "F-DASH", *p)
    for c in ([p.mean(0) for p in dn], m): [d.line("F-FINE", c[0] + v * y - U(c[0], c[-1]) * .15, c[-1] + v * y + U(c[0], c[-1]) * .15) for e in (-1, 1) for y in (e * w / 2, e * (w / 2 - .06), e * (w / 2 - .10))]
    if not roof: c = m[0] + u * k * B.GOING; [d.line("F-LINE", c + v * (w / 2 + .05) + u * (.2 + o), c + v * .09 + u * (.04 + o), c + v * .05 + u * (.16 + o), c - v * .05 - u * (.16 - o), c - v * .09 - u * (.04 - o), c - v * (w / 2 + .05) - u * (.2 - o)) for o in (0, .07)]
    def way(a, e, w, t): d.circle("F-LINE", a - w * .12, .06); d.line("F-LINE", a - w * .06, e); d.fill("F-LINE", [tuple(e), tuple(e - w * .24 + v * .07), tuple(e - w * .24 - v * .07)], K); say(d, a - w * .42, t, 1.5)
    roof or way(m[0], m[int(k) - 1] if g else m[-1], u, "עלייה"); g or way(dn[-1].mean(0), dn[0].mean(0), u, "ירידה")
    if not roof: say(d, m[-1] * .5 + dn[0].mean(0) * .5 + u * .55, f"{2 * len(up)} רומים 17/28", 1.3)


def lift(d, e, roof):
    c = [np.array(p) for p in e["car"]]; m = sum(c) / 4; v, u = U(c[0], c[3]), U(c[0], c[1]); i = [p + (m - p) * .09 for p in c]; d.line("F-LINE", *c, close=True).line("F-FINE", *i, close=True).line("F-FINE", i[0], i[2]).line("F-FINE", i[1], i[3])
    b = (c[2] + c[3]) / 2 + v * .13; d.line("F-LINE", *(b + u * x + v * y for x, y in ((-.5, -.06), (.5, -.06), (.5, .08), (-.5, .08))), close=True)                  # counterweight behind the cabin
    for k in (-1, 1): h = m + u * k * (math.dist(c[0], c[1]) / 2 + .06); d.line("F-LINE", h - v * .06, h + v * .06).line("F-LINE", h, h + u * k * .07)          # guide rails
    if not roof: say(d, m, f"מעלית {e['id'][1:]}", 1.4, 2.4); say(d, m, "13 נוסעים", 1.1, -2.2)


def plan(s, bl, T, C):
    d = Own(); g, roof = s.level == "L00", s.level == "L03"; lay = [v["plan"] for v in s.layouts.values()]; walls = s.walls + [w for v in lay for w in v["walls"]]; doors = s.doors + [q for v in lay for q in v["doors"]]; W = {w["id"]: w for w in walls}; cut = D.openings(s, doors, W)
    low = lambda w: w["kind"] == "parapet" or w.get("cubicle"); mass = lambda *k: unary_union([B.rect(w["a"], w["b"], w["t"]).buffer(5e-4, join_style=2) for w in walls if not low(w) and w["kind"] in k] or [Polygon()]); cols = unary_union([s.solid(q) for q in s.solids] or [Polygon()])
    con = mass("core", "mamad").difference(cut).difference(cols); ext = mass("ext_solid").difference(cut).difference(cols).difference(con); used = unary_union([con, ext, cols]); block = mass("demising", "shaft").difference(cut).difference(used); used = unary_union([used, block]); part = mass("partition", "wc").difference(cut).difference(used); used = unary_union([used, part])
    axes(d)
    for r in s.rooms:
        if r["kind"] in ("wc_m", "wc_f", "wc_acc"): d.hatch("F-TILE", Polygon(r["poly"], r.get("holes")).difference(used), .25, 0, "NET")
    if not roof: D.furniture(d, s, lay, bl)
    if not PLAIN:
        for o in (0, .045): lines(d, "F-CONC", con, .20, 45, o); lines(d, "F-CONC", cols, .20, 45, o)
        body = Polygon(B.OUTLINE).buffer(-.05, join_style=2); face = ext.difference(body) if not roof else Polygon(); d.fill("F-STONE", face); [lines(d, "F-NET", z, .15, v) for z in (ext.difference(face), block) for v in (45, 135)]; q = LineString(body.exterior.coords).intersection(ext); roof or [d.line("F-SKIN", *z.coords) for z in getattr(q, "geoms", [q]) if z.length > .05]
        for a, b in zip(B.OUTLINE, B.OUTLINE[1:] + B.OUTLINE[:1]):                                                                       # joints of the facing
            u = U(a, b); n = N(u)
            for x in np.arange(.45, math.dist(a, b), .90): p = np.array(a) + u * x; roof or face.buffer(.01).contains(Point(p + n * .025)) and d.line("F-FINE", p, p + n * .05)
        ring(d, "F-FINE", part.buffer(-.025, join_style=2))
    ring(d, "F-CUT", con); ring(d, "F-WALL", ext); ring(d, "F-WALL", block); ring(d, "F-PART", part)
    for q in s.solids:
        if "r" in q: c, r = np.array(q["c"]), q["r"]; d.circle("F-CUT", c, r); a = [(np.array((1., 0.)), r), (np.array((0., 1.)), r)]
        else: p = np.array(q["poly"]); c = p.mean(0); d.line("F-CUT", *p, close=True); a = [(U(p[0], p[1]), math.dist(p[0], p[1]) / 2), (U(p[1], p[2]), math.dist(p[1], p[2]) / 2)]
        for u, r in a: d.line("F-FINE", c - u * (r + .12), c + u * (r + .12))
    for k in (True, False): ring(d, "F-LINE", unary_union([B.rect(w["a"], w["b"], w["t"]).buffer(5e-4, join_style=2) for w in walls if w["kind"] == "parapet" and bool(w.get("screen")) == k] or [Polygon()]).difference(unary_union([ext, con])))
    for w in walls:
        if w["kind"] == "partition_glass":
            z = LineString([w["a"], w["b"]]).difference(cut); u = U(w["a"], w["b"]); n = N(u)
            for q in getattr(z, "geoms", [z]):
                if q.length < .05: continue
                a, l = np.array(q.coords[0]), q.length; k = max(1, round(l / 1.05)); [d.line("F-FINE", a + n * y, a + u * l + n * y) for y in (-.008, .008)]; [d.line("F-LINE", *(a + u * (x + i) + n * j for i, j in ((-.025, -.025), (.025, -.025), (.025, .025), (-.025, .025))), close=True) for x in np.linspace(.025, l - .025, k + 1)]
        elif w.get("cubicle"): ring(d, "F-FINE", B.rect(w["a"], w["b"], .03).difference(cut))
    for q in doors: w = W[q["wall"]]; door(d, q, U(w["a"], w["b"]), w["t"], None if q["kind"] == "elevator" or q.get("leaf") == "cubicle" else f"{q['w'] * 100:.0f}/{q['h'] * 100:.0f}" if SIZES else T[sort(q, w["kind"])], q.get("leaf") == "door" or w["kind"] == "ext_solid")
    for f in s.facade: front(d, f, T, C)
    for q in s.stairs: stair(d, s, q, g, roof)
    for e in s.lifts: lift(d, e, roof)
    if roof: top(d, s)
    else: details(d, s, walls)
    if g: d.line("F-DASH", *O.CANOPY); say(d, P(10.6, -1.95), "קו גגון", 1.5)
    stamps(d, s)
    C2 = B.chains(B, s, [w for v in lay for w in v["walls"]]); ends = lambda c: (tuple(np.round(c["pts"][0], 2)), tuple(np.round(c["pts"][-1], 2)))
    for i, c in enumerate(C2): roof and len(c["pts"]) == 2 and any(ends(c) == ends(e) for e in C2[i + 1:]) or [d.dim(a, b, c["at"], c["ang"], c["ext"], 1.8 if c["ext"] is None else 1.5) for a, b in zip(c["pts"], c["pts"][1:])]
    return d


def axes(d):
    r = .40; b = lambda p, k: d.circle("S-GRID-IDEN", p, r).text("S-GRID-IDEN", p, AXIS.get(k, k), 2.8, 0, "m", "bold")
    for k, x in B.GX.items(): y = B.DA + 3.2 if x < 26 else 12.6; d.line("S-GRID", (x, -4.2), (x, y)); b((x, -4.2 - r), k); x < 26 and b((x, y + r), k)
    for k, y in B.GY.items(): d.line("S-GRID", (-4.2, y), ({"A": 37.6, "B": 36.0, "C": 27.4}[k], y)); b((-4.2 - r, y), k)
    for k, p in B.GP.items(): q = B.WB + 3.2 if p > 12 else 10.4; d.line("S-GRID", P(p, -4.2), P(p, q)); b(P(p, -4.2 - r), k); p > 12 and b(P(p, q + r), k)
    for k, q in B.GQ.items(): d.line("S-GRID", P({"D": .3, "E": 2.0, "F": 9.6}[k], q), P(B.LB + 3.4, q)); b(P(B.LB + 3.4 + r, q), k)


def stamps(d, s):
    """number in a box, name, area, codes of floor, wall and ceiling"""
    n = 20; lv = s.level[2]
    for r in s.rooms:
        p = r["label"]; a = Polygon(r["poly"], r.get("holes")).area; no = r.get("no")
        if r["kind"] == "shaft": c = r["poly"]; d.line("F-FINE", c[0], c[2]).line("F-FINE", c[1], c[3]); say(d, p, r["name_he"], 1.2); continue
        if not no: no = f"{lv}{n}"; n += 1
        big = a > 9 and not (s.level == "L03" and r["kind"] == "stairs"); h = (1.8 if r["kind"] == "corridor" else 2.4) if big else 1.4; w = .5 * h * .62 * len(no) + 1.2; name = r["name_he"].replace(" " + (r.get("no") or "-"), "")
        if r["id"].endswith("corridor-A"): p = (22.4, 6.42)
        if s.level == "L03" and r["id"] == "A-stairs": p = (p[0], 8.85)
        y = h * 1.75; d.rect("F-LINE", p[0] - w * .1, p[1] + (y - h * .9) * .1, p[0] + w * .1, p[1] + (y + h * .9) * .1); say(d, p, no, h, y, 0, "m", "bold"); say(d, p, name, h * .92, -h * .15)
        if r.get("area_printed"): say(d, p, f'{r["area_printed"]:.1f} מ"ר', h * .75, -h * 1.45)
        if big and s.level != "L03": say(d, p, {"wc_f": "ר3 ק4 ת3", "wc_m": "ר3 ק4 ת3", "stairs": "ר4 ק1 ת1", "mamad": "ר1 ק2 ת1", "utility": "ר5 ק1 ת1", "lobby": "ר1 ק5 ת2"}.get(r["kind"], "ר2 ק1 ת2"), 1.3, -h * 2.45)
    z = next(l["ffl"] for l in B.levels()["levels"] if l["plan"] == s.level); t = lambda z: "±0.00" if abs(z) < .005 else f"{z:+.2f}"
    def level(p, z, h): d.line("F-LINE", p, (p[0] + .11 * h, p[1] + .15 * h), (p[0] - .11 * h, p[1] + .15 * h), close=True); d.line("F-LINE", (p[0] - .15 * h, p[1]), (p[0] + .55 * h, p[1])); say(d, p, t(z), h, h * .85, h * 1.4, "l", "bold")
    level((30.6, 7.4) if s.level != "L03" else (17.0, 9.0), z, 2.2)
    if s.level != "L03": level((11.7, 8.3), z - .02, 1.4)


def details(d, s, walls):
    """tags of the walls, dashed frames that point to larger drawings"""
    o = Polygon(B.OUTLINE); busy = unary_union([box(r["label"][0] - 1.6, r["label"][1] - 1.0, r["label"][0] + 1.6, r["label"][1] + 1.0) for r in s.rooms] + [Polygon(q["poly"]).buffer(.2) for q in s.stairs] + [Polygon(q["shaft"]) for q in s.lifts]); cut = unary_union([D.openings(s, s.doors, {w["id"]: w for w in walls}), *(s.solid(q) for q in s.solids)]).buffer(.35)
    for i, k in enumerate((("ext_solid",), ("core", "mamad"), ("demising", "shaft"), ("partition",), ("wc",), ("partition_glass",))):
        for w in sorted((w for w in walls if w["kind"] in k and not w.get("cubicle")), key=lambda w: -math.dist(w["a"], w["b"]))[:2]:
            a, b = np.array(w["a"], float), np.array(w["b"], float); n = N(U(a, b)); q, n = next(((a + (b - a) * v, m) for v in (.37, .55, .22, .72, .87, .12) for m in (n, -n) if not cut.contains(Point(a + (b - a) * v)) and o.contains(Point(a + (b - a) * v + m * .9)) and not busy.contains(Point(a + (b - a) * v + m * .85))), (None, n))
            if q is None: continue
            c = q + n * .85; d.line("F-FINE", q, q + n * .65); d.circle("F-FINE", q, .04); d.circle("F-FINE", c, .20); d.text("F-FINE", c, f"ק{i + 1}", 1.4)
    for k, no in ((("A-wcf", "A-wcm", "A-wca"), 1), (("A-stairs",), 2)):
        x0, y0, x1, y1 = unary_union([Polygon(r["poly"]) for r in s.rooms if r["id"] in k]).bounds; x0, y0, x1, y1, c = x0 - .1, y0 - .1, x1 + .1, y1 + .1, .3; d.line("F-CALL", (x0 + c, y0), (x1 - c, y0), (x1, y0 + c), (x1, y1 - c), (x1 - c, y1), (x0 + c, y1), (x0, y1 - c), (x0, y0 + c), close=True); bubble(d, (x0 - .42, y1 - .9), str(no), "א-401")


def bubble(d, p, a, b, turn=None, r=.42):
    """circle with a number above and a sheet below; turn = where a section or a front looks"""
    d.circle("F-LINE", p, r).line("F-LINE", (p[0] - r, p[1]), (p[0] + r, p[1])); say(d, p, a, 2.0, 1.9, 0, "m", "bold"); say(d, p, b, 1.2, -1.7)
    if turn is not None: t = math.radians(turn); u = np.array((math.cos(t), math.sin(t))); n = N(u); p = np.array(p, float); [d.fill("F-LINE", [tuple(p + u * r * 1.55), tuple(p + (u * .75 + n * k * .68) * r), tuple(p + (u * .98 + n * k * .2) * r), tuple(p + u * r)], K) for k in (-1, 1)]


def marks(d):
    c = O.CUT
    for y, e in ((-6.3, 1), (B.DA + 6.0, -1)): bubble(d, (c, y), "א", "א-201", 180); d.line("F-SECT", (c, y + e * .5), (c, y + e * 1.5))
    bubble(d, P(15.8, -6.0), "2", "א-201", 165)


def top(d, s):
    for q in s.structures:
        if q["kind"] == "walkway": w = LineString(q["path"]).buffer(q["w"] / 2, cap_style=2, join_style=2); ring(d, "F-FINE", w); d.hatch("F-TILE", w, .50, 90, "NET")
        elif "poly" in q: p = np.array(q["poly"]); d.line("F-LINE", *p, close=True); (d.circle("F-FINE", p.mean(0), min(math.dist(p[0], p[1]), math.dist(p[1], p[2])) * .36), say(d, p.mean(0), "מעבה" if q["id"].startswith("vrf") else 'יט"א', 1.4)) if q["kind"] != "pv" else [d.line("F-FINE", p[1] + (p[2] - p[1]) * k / 6, p[0] + (p[3] - p[0]) * k / 6) for k in range(1, 6)]
    say(d, P(18.4, 4.0), "קולטי שמש", 1.8, -28)
    for x, y in ((1.2, 1.4), (17.0, 1.4), P(4.5, 1.6), P(23.0, 12.2), (18.0, 12.6)): d.rect("F-LINE", x - .12, y - .12, x + .12, y + .12).circle("F-LINE", (x, y), .08); say(d, (x, y), "מרזב", 1.2, -2.4)
    for a, b in (((9.0, 2.9), (1.8, 1.7)), ((9.4, 2.9), (16.4, 1.7)), (P(12.2, 4.6), P(5.2, 2.0)), (P(16.0, 10.4), P(22.2, 12.0)), ((14.6, 11.6), (17.5, 12.4))): a, b = np.array(a, float), np.array(b, float); w = U(a, b); v = N(w); d.line("F-FINE", a, b); d.line("F-FINE", b - w * .3 + v * .1, b, b - w * .3 - v * .1); say(d, (a + b) / 2, "שיפוע 1.5%", 1.4, 2)
    say(d, (30.6, 1.1), "מעקה בנוי, גובה 110", 1.5)


# ------------------------------------------------------------------ section, front, lists, strip
def level_line(d, x, z, t=None, e=1, h=2.2):
    n = {0.: "קומת כניסה", **{v: NAME[f"L0{i}"] for i, v in enumerate(O.Z)}}.get(z); d.line("F-DASH", (x - e * 1.0, z), (x + e * 3.4, z)); d.line("F-LINE", (x + e * .3, z), (x + e * .45, z + .2), (x + e * .15, z + .2), close=True); al = "l" if e > 0 else "r"; say(d, (x + e * .65, z), t or ("±0.00" if z == 0 else f"{z:+.2f}"), h, 1.8, 0, al, "bold"); n and say(d, (x + e * .65, z), n, 1.7, -1.6, 0, al)


def clean(d):
    """section and front of the first hand in this office's words, pens and patterns"""
    o = Own(); w = {"קומה ראשונה": NAME["L01"], "קומה שנייה": NAME["L02"], "גג": NAME["L03"]}
    for e in d.e:
        if e[0] == "text": t = e[3].split(" / ")[0]; e = (*e[:3], w.get(t, AXIS.get(t, t)), *e[4:])
        if e[0] == "fill" and e[1] == "S-CONC-PATT": q = Polygon(e[2][0], e[2][1:]); [lines(o, "F-CONC", q, .20, 45, v) for v in (0, .045)]; continue
        if e[0] == "hatch" and e[1] == "A-WALL-EXT-PATT": e = ("hatch", "F-NET", e[2], .15, 45, "NET")
        o.e.append(e)
    return o


SAY = {"א": "דלת אלומיניום מזוגגת, דו-כנפית", "מ": "דלת פלדה עמידת אש, משקוף פח", "נ": "דלת עץ בגמר פורמייקה, משקוף פח", "ז": "דלת זכוכית מחוסמת 10 מ\"מ במחיצה"}
def lists(T, A, C, Q):
    """what the tags mean: small elevations 1:50 over tables, in mm"""
    d = Own(); t = lambda x, y, v, h=2.4, al="r", f="sans": d.text("F-FINE", (x, y), v, h, 0, al, f)
    def table(x, y, head, rows, W):
        X = [x - sum(W[:i]) for i in range(len(W) + 1)]; t((X[0] + X[-1]) / 2, y + 6, head, 4, "m", "bold")
        for i, r in enumerate(rows): [t((a + b) / 2, y - 4, v, 2.4, "m", "bold" if i == 0 else "sans") for a, b, v in zip(X, X[1:], r)]; y -= 8; d.line("F-FINE", (X[-1], y), (X[0], y))
        d.rect("F-LINE", X[-1], y, X[0], y + 8 * len(rows)); [d.line("F-FINE", (v, y), (v, y + 8 * len(rows))) for v in X[1:-1]]; return y
    def leaf(x, y, w, h, two, glass, name, more=None):
        k = 20; a, b = x - w * k / 2, x + w * k / 2; d.rect("F-LINE", a, y, b, y + h * k); d.rect("F-FINE", a + 1, y, b - 1, y + h * k - 1); two and d.line("F-FINE", (x, y), (x, y + h * k - 1)); glass and [d.rect("F-FINE", p + 1.6, y + 2, q - 1.6, y + h * k - 3) for p, q in (((a, x), (x, b)) if two else ((a, b),))]
        d.line("A-DIMS", (a, y - 5), (b, y - 5)).line("A-DIMS", (a, y - 6.5), (a, y - 3.5)).line("A-DIMS", (b, y - 6.5), (b, y - 3.5)); t(x, y - 8, f"{w * 100:.0f}", 2, "m"); d.line("A-DIMS", (b + 5, y), (b + 5, y + h * k)).line("A-DIMS", (b + 3.5, y), (b + 6.5, y)).line("A-DIMS", (b + 3.5, y + h * k), (b + 6.5, y + h * k)); d.text("A-DIMS", (b + 7.5, y + h * k / 2), f"{h * 100:.0f}", 2, 90, "m"); t(x, y - 14, name, 3.2, "m", "bold"); more and t(x, y - 19, more, 2, "m")
    x = 1235
    for k in sorted(A): leaf(x, 490, -k[1], k[2], k[3] in ("double", "sliding"), k[0] in "אז", T[k]); x -= 14 + max(34, -k[1] * 20 + 12)
    y = table(1260, 440, "רשימת דלתות", [("סימון", "כמות", "רוחב", "גובה", "תיאור")] + [(T[k], str(A[k]), f"{-k[1] * 100:.0f}", f"{k[2] * 100:.0f}", {"sliding": "דלת הזזה אוטומטית, 4 כנפיים", "shelter": "דלת הדף פלדה"}.get(k[3]) or ("דלתות ארון שירות, דו-כנפי" if k[4] == "cupboard" else SAY[k[0]])) for k in sorted(A)], (24, 20, 24, 24, 100))
    x = 1010
    for k in sorted(C): leaf(x, 330, -k[0], k[2] - k[1], -k[0] > 1.3, True, C[k], f"אדן {k[1] * 100:.0f}"); x -= 24 + max(34, -k[0] * 20 + 12)
    table(1010, 270, "רשימת חלונות אלומיניום", [("סימון", "כמות", "רוחב", "גובה", "אדן", "ראש", "תיאור")] + [(C[k], str(Q[k]), f"{-k[0] * 100:.0f}", f"{(k[2] - k[1]) * 100:.0f}", f"{k[1] * 100:.0f}", f"{k[2] * 100:.0f}", "קבוע + דריי-קיפ, זיגוג בידודי") for k in sorted(C)] + [("קמ-1", "2", "3160", "340", "-", "-", "קיר מסך, מודול 125, זיגוג בידודי")], (24, 20, 22, 22, 22, 22, 90))
    table(640, 270, "סוגי קירות", [("סימון", "עובי", "הרכב")] + [("ק1", "35", "חיפוי אבן 3, טיט 2, בלוק 30"), ("ק2", "25", "בטון מזוין לפי תכניות קונסטרוקציה"), ("ק3", "20-12", "בלוק חלול, טיח משני הצדדים"), ("ק4", "12-10", "גבס דו-קרומי על שלד 70"), ("ק5", "15-10", "גבס ירוק, אריחים"), ("ק6", "5", "מחיצת זכוכית בפרופיל אלומיניום")], (24, 24, 110))
    table(430, 270, "גמר", [("קוד", "רצפה", "קיר", "תקרה")] + [("1", "גרניט 80/80", "צבע אקרילי", "טיח וצבע"), ("2", "שטיח בלוחות", "בטון חשוף", "אקוסטית 60/60"), ("3", "קרמיקה 25/25", "-", "גבס ירוק"), ("4", "טרצו", "קרמיקה 30/60", "-"), ("5", "בטון מוחלק", "חיפוי עץ", "-")], (20, 50, 50, 50))
    return d


def star(d, p, a, r=15.):
    """a star of four points, the north one twice as long and with its letter"""
    p = np.array(p, float); v = [np.array((math.cos(math.radians(a + 90 * i)), math.sin(math.radians(a + 90 * i)))) for i in range(4)]
    for i, u in enumerate(v):
        q = p + u * r * (2 if i == 0 else .9)
        for k in (1, -1): c = p + (u + v[(i + k) % 4]) * r * .18; d.line("F-FINE", p, q, c, close=True); k > 0 and d.fill("F-LINE", [tuple(p), tuple(q), tuple(c)], K)
    d.text("F-LINE", p + v[0] * r * 2.35, "צ", 5, 0, "m", "bold")


def sheet(no, he, sc, W, plan=True):
    d = Own(); H = 594; t = lambda x, y, v, h=2.4, al="r", f="sans": d.text("F-FINE", (x, y), v, h, 0, al, f); d.rect("F-SECT", 10, 10, W - 10, H - 10); d.line("F-CUT", (190, 10), (190, H - 10)); X = 184; row = lambda y: d.line("F-LINE", (10, y), (190, y))
    if plan:
        star(d, (100, 528), B.BEARING); row(488); d.line("F-LINE", *[(62 + x * 1.5, 426 + y * 1.5) for x, y in B.OUTLINE], close=True); t(100, 418, "תכנית מפתח", 2.4, "m"); row(412); t(X, 404, "מקרא", 3.2, "r", "bold")
        for i, v in enumerate(("בטון מזוין", "קיר חוץ: בלוק וחיפוי אבן", "קיר בלוקים", "מחיצת גבס", "מחיצת זכוכית")):
            y = 391 - 11 * i; q = box(20, y, 62, y + (6 if i < 3 else 3 if i == 3 else 1.2)); t(X, y + 3, v); i == 0 and [lines(d, "F-CONC", q, 3.0, 45, o) for o in (0, .9)]; i in (1, 2) and d.hatch("F-NET", q if i == 2 else box(20, y + 1.2, 62, y + 6), 2.2, 45, "NET"); i == 1 and d.fill("F-STONE", box(20, y, 62, y + 1.2)) and d.line("F-SKIN", (20, y + 1.2), (62, y + 1.2)); i == 3 and d.rect("F-FINE", 20.7, y + .7, 61.3, y + 2.3); ring(d, "F-CUT" if i == 0 else "F-WALL" if i < 3 else "F-PART", q)
        row(336)
    else: row(336)
    t(X, 328, "הערות", 3.2, "r", "bold")
    for i, v in enumerate(("המידות בס\"מ, המפלסים במטרים. ±0.00 = +61.80", "מידות דלתות וחלונות: ראה רשימות, גיליון א-901.", "אין למדוד מתוך התכנית.", "הריהוט להמחשה בלבד.", "יש לקרוא יחד עם תכניות הקונסטרוקציה והמערכות.", "כל אי התאמה תובא לידיעת האדריכל לפני ביצוע.")): t(X, 319 - 6.5 * i, f"{i + 1}. {v}")
    row(278); y = 278
    for r in (("מהד'", "תאריך", "תיאור"), ("01", "05.11.2025", "לתיאום יועצים"), ("02", "14.12.2025", "למכרז")): y -= 8; [t(x, y + 4, v, 2.4, "r", "bold" if r[0] == "מהד'" else "sans") for x, v in zip((X, 160, 120), r)]; d.line("F-FINE", (10, y), (190, y))
    [d.line("F-FINE", (x, y), (x, 278)) for x in (164, 126)]; row(y); t(100, 236, "משרד לדוגמה", 6, "m", "bold"); t(100, 225, "אדריכלות ותכנון ערים", 3, "m"); row(216); t(X, 208, "פרויקט"); t(100, 196, "אופק 3", 9, "m", "bold"); t(100, 183, "בניין משרדים, דרך האופק 3", 3.4, "m"); row(174); t(X, 166, "שלב"); t(100, 160, "מכרז", 6, "m", "bold"); row(150); t(X, 142, "שם הגיליון"); [t(100, 128 - 11 * i, v, 5, "m", "bold") for i, v in enumerate(he.split("|"))]; row(104)
    for i, (a, b) in enumerate((("קנה מידה", sc), ("תאריך", "14.12.2025"), ("שרטוט", "א.ב."), ("בדיקה", "ג.ד."))): x = 190 - 45 * i; t(x - 4, 98, a, 2); t(x - 22.5, 87, b, 3.4, "m", "bold"); i and d.line("F-FINE", (x, 78), (x, 104))
    row(78); t(X, 70, "מס' גיליון"); t(100, 44, no, 20, "m", "bold"); return d


def head(d, x, y, n, he, sc="1:100"): d.circle("F-WALL", (x, y), 7).text("F-FINE", (x, y), str(n), 4.4, 0, "m", "bold").line("F-WALL", (x + 7, y), (x + 120, y)).text("F-FINE", (x + 118, y + 5), he, 5, 0, "r", "bold").text("F-FINE", (x + 118, y - 5), f'קנ"מ {sc}', 3, 0, "r")


def make(path):
    from reportlab.pdfgen import canvas
    cad.fonts(); F = B.build(); bl = Library(D.size); Q = tags(F); path.parent.mkdir(parents=True, exist_ok=True); c = canvas.Canvas(str(path), pageCompression=1, invariant=1); c.setTitle("Tender"); D.mark = level_line; O.Dwg = Own; W = 1320; apart = "--apart" in sys.argv
    def page(no, he, sc, parts, plan=True):
        p = Plot(c, W, 594); q = sheet(no, he, sc, W, plan)
        for i, (g, at, name, x) in enumerate(parts): p.place(g, at, 100, blocks=bl); head(q, x, 34, i + 1, name)
        p.place(q, (0, 0), 1000); c.showPage()
    def storey(lv): d = plan(F[lv], bl, *Q[::2]); marks(d); return d
    for no, a, b in (("א-101", "L00", "L01"), ("א-102", "L02", "L03")):
        t = [(storey(a), (795, 122), NAME[a], 960), (storey(b), (262, 122), NAME[b], 420)]
        if apart: [page(no, f"{q[2]}", "1:100", [q]) for q in t]
        else: page(no, f"תכניות {NAME[a]}|ו{NAME[b]}", "1:100", t)
    page("א-201", "חתך א-א|וחזית מזרחית", "1:100", [(clean(O.section()), (930, 170), "חתך א-א", 960), (clean(O.elevation()), (370, 170), "חזית מזרחית", 420)], False)
    p = Plot(c, W, 594); p.place(lists(*Q), (0, 0), 1000); p.place(sheet("א-901", "רשימות דלתות,|חלונות וקירות", "-", W, False), (0, 0), 1000); c.showPage(); c.save(); return path


if __name__ == "__main__": q = make((Path(sys.argv[sys.argv.index("--out") + 1]) if "--out" in sys.argv else B.REPO / "buildings/ofek3/input/alternatives") / "ofek3_tender.pdf"); print(q, q.stat().st_size // 1024, "KB")
