#!/usr/bin/env python3
"""Draws Hadas 5 as an architect's office would: PDF set, DXF, and floor 1 as an old scan.

    python3 status/pipeline/plantest/draw.py [pdf] [dxf] [scan] [--out buildings/hadas5/input]

Everything comes from the definition in hadas.py (not from the exact plans in truth/data): walls are trimmed at openings and hatched, doors, stairs,
lifts, furniture are symbols, dimensions stand in chains.  Pens, layers and the writers are in cad.py, symbols in symbols.py, chains in chains.py.
"""
import json, math, sys
from pathlib import Path
import numpy as np
from shapely.geometry import LineString, Point, Polygon, box
from shapely.ops import unary_union

HERE = Path(__file__).resolve().parent; sys.path.insert(0, str(HERE))
import hadas as B                                                                       # noqa: E402
from cad import LAYERS, Dwg, Plot, Dxf, T, fonts                                        # noqa: E402
from chains import chains                                                               # noqa: E402
from symbols import SKIP, Blocks                                                        # noqa: E402

OUT = B.REPO / "buildings/hadas5/input"
def catalogue(o, out):
    """every piece of data/furniture.json that has a size"""
    for k, v in (o.items() if isinstance(o, dict) else enumerate(o) if isinstance(o, list) else ()):
        if isinstance(v, dict) and v.get("size"): out[v.get("id", k)] = v["size"][:2]
        catalogue(v, out)
    return out


CAT = catalogue(json.loads((HERE.parents[1] / "data/furniture.json").read_text()), {})
size = lambda id: CAT[id]
U = lambda a, b: (np.array(b, float) - a) / math.dist(a, b)
N = lambda u: np.array((-u[1], u[0]))
FFL = {l["id"]: l["ffl"] for l in B.levels()["levels"]}
SM = 'מ"ר'


# ------------------------------------------------------------------ floor plans
def openings(s, doors, W):
    """what is cut out of the walls"""
    g = []
    for d in doors:
        w = W[d["wall"]]; u = U(w["a"], w["b"]); c = np.array(d["c"]); g.append(B.rect(c - u * d["w"] / 2, c + u * d["w"] / 2, w["t"] + .04))
    for f in s.facade:
        if f["kind"] != "punched": continue
        u = U(f["a"], f["b"]); n = N(u); a = np.array(f["a"]) + n * f["depth"] / 2
        for q in f["windows"] + f["doors"]: g.append(B.rect(a + u * q["s0"], a + u * q["s1"], f["depth"] + .04))
    return unary_union(g)


def plan(s, blocks, old=False, below=11):
    """one storey; old = the way of drawing of the scan (black, hatched walls, no colours); below = risers per flight of the storey underneath"""
    d = Dwg(); lay = [v["plan"] for v in s.layouts.values()]; walls = s.walls + [w for v in lay for w in v["walls"]]; inside = [q for v in lay for q in v["doors"]]; doors = s.doors + inside; W = {w["id"]: w for w in walls}; roof = s.level == "L05"
    cut = openings(s, doors, W); of = lambda *k, more=lambda w: True: unary_union([B.rect(w["a"], w["b"], w["t"]).buffer(5e-4, join_style=2) for w in walls if w["kind"] in k and more(w)] or [Polygon()])
    col = unary_union([s.solid(q) for q in s.solids] or [Polygon()]); conc = of("core", "mamad").difference(cut).difference(col); ext = of("ext_solid").difference(cut).difference(conc).difference(col); used = unary_union([conc, ext, col])
    block = of("demising", "shaft").difference(cut).difference(used); used = unary_union([used, block]); part = of("partition", "wc", more=lambda w: not w.get("cubicle")).difference(cut).difference(used); used = unary_union([used, part]); thin = of("wc", more=lambda w: w.get("cubicle")).difference(cut).difference(used); glass = of("partition_glass").difference(cut).difference(used)
    # floors: tiles in wet rooms, planks outside
    rooms = {r["id"]: Polygon(r["poly"], r.get("holes")) for r in s.rooms}; counters = unary_union([Polygon(q["poly"]) for q in s.symbols] or [Polygon()])
    for r in s.rooms:
        if r["kind"] in ("wc_m", "wc_f", "wc_acc") or r["id"] in ("A-clean", "K-kitchen", "cafe-kitchen"): d.hatch("A-FLOR-PATT", rooms[r["id"]].difference(used).difference(counters), .30, 0, "NET")
        if r["kind"] in ("balcony_assigned", "terrace"): d.hatch("A-FLOR-PATT", rooms[r["id"]].difference(col), *((.15, 0, "LINE") if r["kind"] == "terrace" else (.60, 0, "NET")))
        if r["id"] == "lobby": d.hatch("A-FLOR-PATT", rooms["lobby"].difference(col), .90, 45, "NET")
        if r["id"] == "roof-gravel" and not old: rng = np.random.default_rng(5); x0, y0, x1, y1 = rooms[r["id"]].bounds; [d.circle("A-ROOF-FINE", p, .03 + .03 * q) for *p, q in rng.random((2600, 3)) * (x1 - x0, y1 - y0, 1) + (x0, y0, 0) if rooms[r["id"]].buffer(-.1).contains(Point(p))]
    # hatches
    d.fill("S-CONC-PATT", conc)
    if old: d.hatch("A-WALL-EXT-PATT", ext, .10, 45); d.hatch("A-WALL-EXT-PATT", block, .10, 45)
    else: d.hatch("A-WALL-EXT-PATT", ext, .12, 45); [d.fill("A-WALL-PATT", B.rect(w["a"], w["b"], w["t"]).difference(cut).difference(unary_union([conc, ext, col]))) for w in walls if w["kind"] in ("demising", "shaft")]
    furniture(d, s, lay, blocks)
    # wall lines
    d.outline("S-CONC", conc).outline("A-WALL-EXT", ext).outline("A-WALL", block).outline("A-PART", part).outline("A-DOOR", thin)
    if not old and not roof: g = LineString(Polygon(B.OUTLINE).buffer(-.04, join_style=2).exterior.coords).intersection(ext); [d.line("A-ROOF-FINE", *q.coords) for q in getattr(g, "geoms", [g]) if q.length > .05]                       # stone facing
    for q in s.solids: d.fill("S-COLS-PATT", s.solid(q)); d.circle("S-COLS", q["c"], q["r"]) if "r" in q else d.line("S-COLS", *q["poly"], close=True)
    for w in walls:
        if w["kind"] == "partition_glass": glazed(d, w, cut)
    rails = unary_union([B.rect(w["a"], w["b"], w["t"]) for w in s.walls if w["kind"] == "parapet"] or [Polygon()]); d.outline("A-PART", rails.difference(unary_union([ext, conc])))
    for q in doors: door(d, q, W[q["wall"]], blocks)
    for f in s.facade: (windows if f["kind"] == "punched" else curtain)(d, f, blocks, old)
    for q in s.stairs: stair(d, s, q, below)
    for e in s.lifts: lift(d, e, s)
    if s.level == "L00": x0, x1, y = B.ENTRY; d.line("A-OVHD", (x0, 0), (x1, 0)); d.text("A-ANNO", ((x0 + x1) / 2, .22), "קו קומה מעל", 1.4)
    if roof: roof_things(d, s, rooms)
    labels(d, s, old); return d


def glazed(d, w, cut):
    """glass partition: two thin lines and posts"""
    u = U(w["a"], w["b"]); n = N(u) * w["t"] / 2
    for k in (-1, 1):
        g = LineString([np.array(w["a"]) + n * k, np.array(w["b"]) + n * k]).difference(cut); [d.line("A-GLAZ", *q.coords) for q in getattr(g, "geoms", [g]) if q.length > .01]
    L = math.dist(w["a"], w["b"]); k = max(1, round(L / 1.2))
    for i in range(k + 1):
        c = np.array(w["a"]) + u * min(max(L * i / k, .02), L - .02)
        if not cut.contains(Point(c)): d.line("A-GLAZ", *B.rect(c - u * .02, c + u * .02, w["t"]).exterior.coords[:-1], close=True)


def door(d, q, w, bl, run=None):
    """frame, leaf and swing, size as a fraction width / height"""
    u = U(w["a"], w["b"]); n = N(u); c = np.array(q["c"]); t = w["t"]; at = lambda x, y: tuple(c + u * x + n * y); k = q["kind"]; cub = q.get("leaf") == "cubicle"
    if k == "elevator":
        for y in (-t / 2, t / 2): d.line("A-LIFT", at(-q["w"] / 2, y), at(q["w"] / 2, y))
        for x0, x1, y in ((-q["w"] / 2, .02, -t / 2 + .04), (-.02, q["w"] / 2, -t / 2 + .08)): d.line("A-LIFT", at(x0, y), at(x1, y), at(x1, y + .03), at(x0, y + .03), close=True)
        return
    if not cub:
        for e in (-1, 1): d.line("A-DOOR", at(e * q["w"] / 2, -t / 2), at(e * (q["w"] / 2 - .04), -t / 2), at(e * (q["w"] / 2 - .04), t / 2), at(e * q["w"] / 2, t / 2), close=True)
    if k == "sliding" or not q.get("hinge"): return slide(d, q, at, t)
    two = bool(q.get("hinge2"))
    for h, o in ((q["hinge"], q["open_to"]), (q.get("hinge2"), q.get("open_to2"))):
        if not h: continue
        h, o = np.array(h), np.array(o); l = math.dist(h, o); x = u * np.sign((c - h) @ u); y = (o - h) / l; d.ins("A-DOOR", bl.door("cubicle" if cub else "shelter" if k == "shelter" else "glass" if k == "glass" else "leaf", round(l, 3), .08 if k == "shelter" else .04), h, math.degrees(math.atan2(x[1], x[0])), 1, 1 if x[0] * y[1] - x[1] * y[0] > 0 else -1)
    if cub or q.get("leaf") == "cupboard" or (run is None and w["kind"] in ("partition_glass",) and q["w"] < 1): return
    side = -np.sign((np.array(q["open_to"]) - q["hinge"]) @ n); a = math.degrees(math.atan2(u[1], u[0])); a = a if -89 < a <= 91 else a - 180 if a > 0 else a + 180; up = N((math.cos(math.radians(a)), math.sin(math.radians(a))))
    m = np.array(at(0, side * (t / 2 + .30))); d.text("A-DOOR-TAG", m + up * .13, f"{q['w'] * 100:g}", 1.4, a).text("A-DOOR-TAG", m - up * .13, f"{q['h'] * 100:g}", 1.4, a); d.line("A-DOOR-TAG", m - u * .2, m + u * .2)


def slide(d, q, at, t):
    w = q["w"]; s = 1 if q["w"] < 2.2 else 2
    for x0, x1, y in ((-w / 2 + .04, .05, .015), (-.05, w / 2 - .04, -.045)) if s == 1 else ((-w / 2 + .04, -w / 4 + .05, .015), (-w / 4 - .02, 0, -.045), (0, w / 4 + .02, -.045), (w / 4 - .05, w / 2 - .04, .015)): d.line("A-DOOR", at(x0, y), at(x1, y), at(x1, y + .03), at(x0, y + .03), close=True)
    for e in (-1, 1): d.line("A-DOOR-SWING", at(-w / 2, e * t / 2), at(w / 2, e * t / 2))
    d.line("A-DOOR-SWING", at(.1, .16 + t / 2), at(.5, .16 + t / 2)); d.line("A-DOOR-SWING", at(.42, .20 + t / 2), at(.5, .16 + t / 2), at(.42, .12 + t / 2))


def windows(d, f, bl, old):
    """punched windows: sill lines, frame, glass, size and height of the sill"""
    a = np.array(f["a"], float); u = U(f["a"], f["b"]); n = N(u); at = lambda x, y: tuple(a + u * x + n * y); ang = math.degrees(math.atan2(u[1], u[0])); r = ang - 180 if ang > 91 else ang + 180 if ang < -89 else ang
    for w in f["windows"]:
        s0, s1 = w["s0"], w["s1"]
        for y in (-.03, .10, .17, f["depth"]): d.line("A-GLAZ" if y in (.10, .17) else "A-DOOR-SWING", at(s0 - (.03 if y < 0 else 0), y), at(s1 + (.03 if y < 0 else 0), y))
        d.line("A-GLAZ", at(s0, .135), at(s1, .135))
        for x in (s0 + .03, s1 - .03) + (((s0 + s1) / 2,) if s1 - s0 > 1.2 else ()): d.line("A-GLAZ", at(x - .03, .10), at(x + .03, .10), at(x + .03, .17), at(x - .03, .17), close=True)
        if not old: m = np.array(at((s0 + s1) / 2, -.50)); up = N((math.cos(math.radians(r)), math.sin(math.radians(r)))); d.text("A-DOOR-TAG", m + up * .12, f"{(s1 - s0) * 100:g}/{(w['head'] - w['sill']) * 100:g}", 1.4, r).text("A-DOOR-TAG", m - up * .12, f"אדן {w['sill'] * 100:g}", 1.4, r)
    for q in f["doors"]: door(d, q, dict(a=at(0, f["depth"] / 2), b=at(q["s1"] + 1, f["depth"] / 2), t=f["depth"], kind="ext"), bl, f)


def curtain(d, f, bl, old):
    """curtain wall: mullions, double line of the glass, inner and outer line of the transoms"""
    a = np.array(f["a"], float); u = U(f["a"], f["b"]); n = N(u); at = lambda x, y: tuple(a + u * x + n * y); L = math.dist(f["a"], f["b"]); dd = f["doors"]
    st = [x for x in f["stations"] if not any(q["s0"] + .05 < x < q["s1"] - .05 for q in dd)] + [x for q in dd for x in (q["s0"] - .03, q["s1"] + .03)]; st = sorted(x for i, x in enumerate(st) if not any(abs(x - y) < .05 for y in st[:i])); k = [0.] + [v for x in st for v in (x - .03, x + .03)] + [L]
    for x0, x1 in zip(k[::2], k[1::2]):
        if x1 - x0 < .01 or any(q["s0"] - .01 < (x0 + x1) / 2 < q["s1"] + .01 for q in dd): continue
        for y in (0, .06, .10, .18): d.line("A-GLAZ" if y in (.06, .10) else "A-DOOR-SWING", at(x0, y), at(x1, y))
    for x in st: p = [at(x - .03, 0), at(x + .03, 0), at(x + .03, .18), at(x - .03, .18)]; d.fill("A-GLAZ-MULL", p, (.35, .35, .35)); d.line("A-GLAZ-MULL", *p, close=True)
    for q in dd: door(d, q, dict(a=at(0, .10), b=at(L, .10), t=.06, kind="ext"), bl, f)


def stair(d, s, q, below):
    """cut 1.2 m above the floor: the flight up as far as the break line, behind it the flight that comes from below; what is above the cut is dashed on the ground floor"""
    g, roof = s.level == "L00", s.level == "L05"; F, G = q["flights"]; up = [np.array(t) for t in F["treads"]]; m = [t.mean(0) for t in up]; n = len(up); u = (m[-1] - m[0]) / np.linalg.norm(m[-1] - m[0]); v = (up[0][1] - up[0][0]) / np.linalg.norm(up[0][1] - up[0][0]); w = F["width"]
    dn = [np.array(t) for t in G["treads"]]; v2 = (dn[0][1] - dn[0][0]) / np.linalg.norm(dn[0][1] - dn[0][0]); more = [dn[-1] - u * B.GOING * (i + 1) for i in range(max(0, below - n))] if not g else []; cutat = n * .52 if not roof else -1
    side = lambda i, e: m[0] + u * i * B.GOING + v * e * w / 2
    for i, t in enumerate(up): d.line("A-STRS" if i < cutat - .8 or (not g and i > cutat + .8) or roof else "A-STRS-HIDN" if g else "A-STRS", *(t if abs(i - cutat) > .8 or roof else t))
    for t in dn + more: d.line("A-STRS-HIDN" if g else "A-STRS", *t)
    d.line("A-STRS-HIDN" if g else "A-STRS", *[p for p in q["landing"]], close=True); [d.line("A-STRS", *r) for r in q["rails"]] if not g else d.line("A-STRS", side(0, .92), side(cutat - 1, .92))
    for e, a, b in ((-1, m[0], m[-1]), (1, m[0], m[-1])): d.line("A-STRS", a + v * e * w / 2, (a + u * cutat * B.GOING if g else b) + v * e * w / 2)
    if not roof:
        c = m[0] + u * cutat * B.GOING; k = u * .24
        for o in (0, .07): a, b = c + v * (w / 2 + .1) + k + u * o, c - v * (w / 2 + .1) - k + u * o; p, r = c + v * .10 + k * .2 + u * o, c - v * .10 - k * .2 + u * o; d.line("A-STRS", a, p, p - u * .16 + v * .02, r + u * .16 - v * .02, r, b)
        arrow(d, m[0] - u * .15, m[0] + u * (cutat - 1.4) * B.GOING); d.text("A-ANNO", m[0] - u * .55, "עלייה", 1.6)
    if not g: e = dn[-1].mean(0) - u * B.GOING * len(more); arrow(d, e - u * .15, dn[0].mean(0) - u * .1); d.text("A-ANNO", e - u * .55 if roof else e - u * .35 - v2 * 0, "ירידה", 1.6)
    h = B.H0 if g else B.H1
    if not roof: a = math.degrees(math.atan2(u[1], u[0])); a = a - 180 if a > 91 else a + 180 if a < -89 else a; r = 2 * n; d.text("A-ANNO", dn[n // 2].mean(0) + N((math.cos(math.radians(a)), math.sin(math.radians(a)))) * .30, f"{r}x{h / r * 100:.1f}/{B.GOING * 100:.0f}", 1.5, a)


def arrow(d, a, b, L="A-STRS"):
    u = U(a, b); n = N(u); d.line(L, a, b); d.circle(L, a, .05); d.fill(L, [tuple(b), tuple(b - u * .22 + n * .07), tuple(b - u * .22 - n * .07)])


def lift(d, e, s):
    c = [np.array(p) for p in e["car"]]; d.line("A-LIFT", *c, close=True).line("A-LIFT", c[0], c[2]).line("A-LIFT", c[1], c[3]); m = (c[2] + c[3]) / 2; d.line("A-LIFT", m + (-.45, .12), m + (.45, .12), m + (.45, .30), m + (-.45, .30), close=True)
    if s.level != "L05": d.text("A-ANNO", (c[0] + c[1]) / 2 + (0, .28), f"מעלית {e['id'][1:]}", 1.5)


def furniture(d, s, lay, bl):
    for q in s.symbols: d.line("P-SANR", *q["poly"], close=True)
    for i in s.fixtures + [i for v in lay for i in v["items"]]:
        if i["id"] in SKIP: continue
        n = bl.furniture(i["id"], i.get("wd")); d.ins("I-FURN" if bl[n].e[0][1] in ("I-FURN", "A-PART") else bl[n].e[0][1], n, i["p"], i.get("rot", 0))
        if i["id"] == "kitchen_counter": w, h = i.get("wd") or size(i["id"]); t = T.of(i["p"], i.get("rot", 0)); d.line("A-OVHD", *(t(p) for p in ((-w / 2, -h / 2), (-w / 2, -h / 2 + .35), (w / 2, -h / 2 + .35), (w / 2, -h / 2))))
    if any(r["id"] == "A-wca" for r in s.rooms): d.circle("A-OVHD", (14.72, 9.86), .75)


def labels(d, s, old):
    """names in two languages, areas, numbers, levels"""
    for r in s.rooms:
        p = np.array(r["label"]); a = Polygon(r["poly"]).area; k = 1 if a > 25 else .72 if a > 8 else .55; big = r["kind"] in ("office", "retail"); L = [(r["name_he"], 3.0 if big else 2.4, "A-ROOM-NAME", "bold" if big else "sans"), (r["name_en"].upper(), 1.9, "A-ROOM-NAME", "sans")]
        if r["kind"] == "shaft": d.text("A-ROOM-NAME", p, r["name_he"], 1.4); [d.line("A-ROOF-FINE", *c) for c in (r["poly"][0::2], r["poly"][1::2])]; continue
        if r.get("area_printed"): L.append((f"{r['area_printed']:g} {SM}" if big else f"{r['area_printed']:.1f} {SM}", 2.0, "A-ROOM-AREA", "sans"))
        if a < 1.6: L = L[:1]
        y = sum(h for _, h, *_ in L) * k * .085
        for t, h, l, f in L: h *= k; d.text(l, p + (0, y - h * .085), t, h, 0, "m", f); y -= h * .17
        if r.get("tag") and a > 5 and not old: w = .085 * len(r["tag"]) * k + .1; q = p + (0, y - .20 * k); d.text("A-ROOM-NAME", q, r["tag"], 1.7 * k).rect("A-DOOR-TAG", q[0] - w, q[1] - .17 * k, q[0] + w, q[1] + .17 * k)
    q = {"L00": (20.2, 7.95), "L01": (22.35, 7.35), "L02": (22.35, 7.35), "L04": (24.2, 7.3), "L05": (27.6, 7.0)}[s.level]; level(d, q, FFL[s.level], extra=FFL["L03"] if s.level == "L02" else None)


def level(d, p, z, extra=None):
    """level mark on a plan: a circle with two black quarters"""
    r = .16; p = np.array(p); d.circle("A-ANNO", p, r); d.line("A-ANNO", p - (r * 1.5, 0), p + (r * 1.5, 0)).line("A-ANNO", p - (0, r * 1.5), p + (0, r * 1.5))
    for a in (0, 180): d.fill("A-ANNO", [tuple(p)] + [tuple(p + r * np.array((math.cos(t), math.sin(t)))) for t in np.radians(np.linspace(a, a + 90, 9))])
    f = lambda v: "±0.00" if v == 0 else f"{v:+.2f}"; d.text("A-ANNO", p + (.30, .16), f(z), 2.0, 0, "l", "bold")
    if extra: d.text("A-ANNO", p + (.30, -.18), f(extra), 2.0, 0, "l", "bold")


def roof_things(d, s, rooms):
    for q in s.structures:
        if q["kind"] == "walkway": g = LineString(q["path"]).buffer(q["w"] / 2, cap_style=2, join_style=2); d.outline("A-ROOF-FINE", g); d.hatch("A-ROOF-FINE", g, .30, 90, "LINE")
        elif "poly" in q:
            d.line("M-EQPM", *q["poly"], close=True); p = np.array(q["poly"])
            if q["kind"] == "pv": [d.line("A-ROOF-FINE", p[0] + (p[1] - p[0]) * k / 10, p[3] + (p[2] - p[3]) * k / 10) for k in range(1, 10)]
            else: d.line("M-EQPM", p[0], p[2]).line("M-EQPM", p[1], p[3]); d.text("A-ANNO", p.mean(0) + (0, .28), "VRF" if q["id"].startswith("vrf") else 'יט"א', 1.5)
        else: d.circle("M-EQPM", q["c"], q["r"]).circle("M-EQPM", q["c"], q["r"] - .08); d.text("A-ANNO", q["c"], "מיכל מים", 1.5)
    d.text("A-ANNO", (4.5, 21.9), "קולטים פוטו-וולטאיים", 1.8); d.text("A-ANNO", (36.4, 15.0), "מסתור מערכות h=200", 1.6)
    for x, y in ((1.0, 5.0), (12.0, 5.0), (33.0, 5.0), (40.2, 5.0), (13.4, 18.0)): d.circle("P-SANR", (x, y), .10).circle("P-SANR", (x, y), .05); d.text("A-ANNO", (x + .6, y), "מ.ג.", 1.4)
    for a, b in (((6.5, 7.5), (1.6, 5.4)), ((6.5, 7.5), (11.4, 5.4)), ((36.6, 7.6), (33.6, 5.3)), ((36.6, 7.6), (39.6, 5.3)), ((15.8, 19.6), (13.9, 18.2))): arrow(d, np.array(a), np.array(b), "A-ROOF-FINE"); c = (np.array(a) + b) / 2; d.text("A-ANNO", c + (0, .3), "2%", 1.5)
    d.text("A-ANNO", (30.2, .5), 'מעקה בנוי h=110', 1.5)


def axes(d):
    """structure grid with its bubbles, section and view marks"""
    y0, y1, x0, x1 = -4.1, 24.9, -4.1, 46.2; r = .42
    for k, x in B.GX.items():
        d.line("S-GRID", (x, y0), (x, y1))
        for y in (y0 - r, y1 + r): d.circle("S-GRID-IDEN", (x, y), r); d.text("S-GRID-IDEN", (x, y), k, 3.0)
    for k, y in B.GY.items():
        d.line("S-GRID", (x0, y), (x1, y))
        for x in (x0 - r,): d.circle("S-GRID-IDEN", (x, y), r); d.text("S-GRID-IDEN", (x, y), k, 3.0)
    x = CUT
    for y, e in ((-5.9, 1), (28.9, -1)): d.line("A-ANNO-SECT", (x, y), (x, y + e * 1.2)); d.fill("A-ANNO", [(x - .55, y), (x, y + .22), (x, y - .22)]); d.text("A-ANNO", (x + .5, y), "A", 4.0, 0, "m", "bold")
    return d


def dimension(d, s):
    lay = [w for v in s.layouts.values() for w in v["plan"]["walls"]]
    for c in chains(B, s, lay):
        for a, b in zip(c["pts"], c["pts"][1:]):
            if math.dist(a, b) > .02: d.dim(a, b, c["at"], c["ang"], c["ext"], 1.8 if c["ext"] != 1.2 else 1.6)
    return d


CUT = 20.0                                                                              # section A-A runs at this x, seen towards the west


# ------------------------------------------------------------------ section, elevation, site
Z = [l["ffl"] for l in B.levels()["levels"]]
ROOF = Z[-1]


def mark(d, x, z, t=None, e=1, h=2.2):
    """level mark in a section: a triangle standing on the line"""
    d.line("A-ANNO", (x, z), (x + e * 1.9, z)); d.line("A-ANNO", (x + e * .35, z), (x + e * .17, z + .25), (x + e * .53, z + .25), close=True); d.text("A-ANNO", (x + e * .75, z + .22), t or ("±0.00" if z == 0 else f"{z:+.2f}"), h, 0, "l" if e > 0 else "r", "bold")


def section():
    """A-A through entrance, lobby, lift and shelter; y of the plan runs to the right"""
    d = Dwg(); H, S, C = B.RE[1], B.SLAB, B.CEIL; conc, ext, W = [], [], B.NW[1]; tops = Z[1:]; slab = lambda y0, y1, z, t=S: conc.append(box(y0, z - t, y1, z))
    slab(-.4, W + .4, 0, .30); [slab(.18, H, z) for z in tops if z != Z[1]]; slab(.18, H, Z[1]); slab(9.2, H, ROOF + B.HROOF, .25); conc += [box(0, ROOF, .20, ROOF + 1.10), box(H - .3, ROOF, H, ROOF + B.HROOF)]
    lifts = [(9.20, 9.40), (11.40, 11.70)]; pit = -1.50; conc += [box(9.0, pit - .4, 11.9, pit), box(9.20, pit, 9.40, 0), box(11.40, pit, 11.70, 0), box(-.1, -1.2, .5, -.3), box(H - .45, -1.2, H + .15, -.3)]
    doors = []
    for i, z in enumerate(Z[:-1]):
        t = Z[i + 1] - S; conc += [box(y0, z, y1, t) for y0, y1 in lifts] + [box(15.30, z, H, t)]; doors += [box(9.19, z, 9.41, z + 2.30), box(15.29, z + 1.0, H + .01, z + 2.1)]
    conc += [box(9.20, ROOF, 9.40, ROOF + B.HROOF), box(11.40, ROOF, 11.60, ROOF + B.HROOF)]
    m = unary_union(conc).difference(box(9.40, pit, 11.40, ROOF + B.HROOF - .25)).difference(unary_union(doors)); d.fill("S-CONC-PATT", m); d.outline("S-CONC", m)
    block = unary_union([box(6.675, z, 6.825, Z[i + 1] - S) for i, z in enumerate(Z[:-1]) if 0 < i < 4]); d.fill("A-WALL-PATT", block); d.outline("A-WALL", block)
    # curtain wall in section, recessed on the ground floor
    for i, z in enumerate(Z[:-1]):
        y0 = B.ENTRY[2] if i == 0 else 0; top = Z[i + 1] - (S if i == 0 else 0); hor = [z, z + 2.5, top - .06] if i == 0 else [z, z + .9, z + 2.8]
        for y in (y0 + .06, y0 + .10): d.line("A-GLAZ", (y, z), (y, top))
        for y in (y0, y0 + .18): d.line("A-DOOR-SWING", (y, z), (y, top))
        for h in hor: d.fill("A-GLAZ-MULL", [(y0, h), (y0 + .18, h), (y0 + .18, h + .06), (y0, h + .06)], (.35, .35, .35))
        if i: d.fill("A-GLAZ-MULL", [(.10, z + 2.86), (.17, z + 2.86), (.17, Z[i + 1]), (.10, Z[i + 1])], (.7, .7, .7))
        a, b = (y0 + .2, 9.2) if i in (0, 4) else (y0 + .2, 6.675); c = z + (C if i else 3.6)
        for q0, q1 in ((a, b), (6.825, 9.2)) if i not in (0, 4) else ((a, 9.2),): d.line("A-PART", (q0, c), (q1, c)).line("A-ROOF-FINE", (q0, c + .03), (q1, c + .03))
        d.line("A-LIFT", (9.29, z), (9.29, z + 2.3)); w0, w1 = z + 1.0, z + 2.1; [d.line("A-GLAZ", (y, w0), (y, w1)) for y in (H - .17, H - .10)]
        he = ["לובי כניסה", None, None, None, None][i]
        for y, t in (((2.0 + 9.2) / 2, he), (13.4, 'ממ"מ')) if he else ((3.4, f"משרד {2 if i < 4 else 1}"), (8.0, "מבואה"), (13.4, 'ממ"מ')): d.text("A-ROOM-NAME", (y, z + 1.35), t, 2.2)
        lab = B.LEVELS[i]; d.text("A-ROOM-NAME", (3.4 if i else 5.6, z + .75), f"{lab[5]} / {lab[6].upper()}", 1.6)
    d.line("A-LIFT", (9.40, Z[2]), (11.40, Z[2])).rect("A-LIFT", 9.5, Z[2], 10.95, Z[2] + 2.3).line("A-LIFT", (9.5, Z[2]), (10.95, Z[2] + 2.3)).line("A-LIFT", (9.5, Z[2] + 2.3), (10.95, Z[2])); d.text("A-ANNO", (10.4, Z[3] + 1.4), "פיר מעלית", 1.7, 90); d.line("A-STRS-HIDN", (10.4, 0), (10.4, ROOF + 2.4))
    d.text("A-ROOM-NAME", (13.4, ROOF + 1.3), "חדר מכונות", 2.0); d.text("A-ROOM-NAME", (6.0, ROOF + .55), "מרפסת גג", 2.0); d.line("A-PART", (B.TERRACE[2], ROOF), (B.TERRACE[2], ROOF + 1.1)); d.line("A-ROOF-FINE", (B.TERRACE[2], ROOF + 1.06), (9.2, ROOF + 1.06))
    # behind the cut: east front of the wing
    d.line("A-ELEV-HEVY", (H, 0), (W, 0)); d.line("A-ELEV", (W, 0), (W, ROOF + 1.10), (H, ROOF + 1.10)); wing = [f for f in B.build_shell()["facade"] if f["id"] == "E_wing"][0]
    for i, z in enumerate(Z[:-1]):
        f = B.build_shell("L00")["wing"] if i == 0 else wing
        for w in f["windows"]: a, b = H + w["s0"], H + w["s1"]; d.rect("A-ELEV", a, z + w["sill"], b, z + w["head"]); d.line("A-ELEV-FINE", ((a + b) / 2, z + w["sill"]), ((a + b) / 2, z + w["head"]))
        for w in f["doors"]: a, b = H + w["s0"], H + w["s1"]; d.rect("A-ELEV", a, z, b, z + 2.35).line("A-ELEV-FINE", ((a + b) / 2, z), ((a + b) / 2, z + 2.35)); d.rect("A-ELEV", 17.90, z - S, 21.10, z); d.rect("A-ELEV", 17.90, z, 21.10, z + 1.10); [d.line("A-ELEV-FINE", (x, z), (x, z + 1.1)) for x in np.arange(18.05, 21.05, .15)]
        i and d.line("A-ELEV-FINE", (H, z), (17.9, z)).line("A-ELEV-FINE", (21.1, z), (W, z))
    d.line("A-ELEV", (21.20, ROOF + 1.1), (21.20, ROOF + B.HROOF), (W, ROOF + B.HROOF), (W, ROOF + 1.1))
    # ground, heights
    for a, b, z in ((-6, -.4, -.15), (W + .4, W + 5, -.15)): d.line("A-GRND", (a, z), (b, z)); d.hatch("A-ROOF-FINE", box(a, z - .5, b, z), .18, 45)
    d.line("A-ELEV", (-.4, -.15), (B.ENTRY[2], -.02)); x = W + 1.2
    for z in Z: mark(d, x + 2.2, z)
    for z, e in ((ROOF + 1.10, 0), (ROOF + B.HROOF, 0), (-.15, 2.4), (pit, 0)): mark(d, x + 2.2 + e, z)
    for a, b in zip([0, *tops], [*tops, ROOF + B.HROOF]): d.dim((W, a), (W, b), (x + 1.4, 0), 90, 3)
    d.dim((W, 0), (W, ROOF + 1.10), (x + .4, 0), 90, 3)
    for i, z in enumerate(Z[:-1]):
        c = z + (C if i else 3.6); pts = [z, c, Z[i + 1] - S, Z[i + 1]]
        for a, b in zip(pts, pts[1:]): d.dim((0, a), (0, b), (-1.6, 0), 90, 3, 1.6)
        mark(d, -2.6, z, e=-1)
    mark(d, -2.6, ROOF, e=-1); d.dim((0, 0), (H, 0), (0, -2.6), 0, 3); d.dim((H, 0), (W, 0), (0, -2.6), 0, 3)
    for k, y in B.GY.items(): d.line("S-GRID", (y, -3.6), (y, ROOF + 4.0)); d.circle("S-GRID-IDEN", (y, -4.02), .42); d.text("S-GRID-IDEN", (y, -4.02), k, 3.0)
    return d


def elevation():
    """south front; the slanted east front is seen foreshortened at the right"""
    d = Dwg(); W, X, x0, x1 = B.SE[0], B.NE[0], *B.ENTRY[:2]; d.line("A-GRND", (-6, -.15), (X + 6, -.15)); top = ROOF + 1.10
    d.line("A-ELEV-HEVY", (0, -.15), (0, top), (W, top), (W, -.15)); d.line("A-ELEV", (W, top), (X, top), (X, -.15)); d.line("A-ELEV-FINE", (0, top - .12), (X, top - .12)); d.rect("A-ELEV", 0, -.15, .30, top)
    xs = [.33] + [B.M * k for k in range(1, 31)] + [W - .03]
    for i, z in enumerate(Z[:-1]):
        t = Z[i + 1]; d.line("A-ELEV", (.30, t), (X, t))
        for h in ((2.5, 4.45) if i == 0 else (.9, 2.8)): d.line("A-ELEV", (.30, z + h), (X, z + h)).line("A-ELEV-FINE", (.30, z + h + .06), (X, z + h + .06))
        for x in xs:
            if i == 0 and any(a + .1 < x < b - .1 for a, b in ((x0, x1), (7.875, 9.675), (28.125, 29.925), (36.225, 38.025))): continue
            d.line("A-ELEV", (x - .03, z), (x - .03, t)).line("A-ELEV", (x + .03, z), (x + .03, t))
        if i: d.hatch("A-ELEV-FINE", box(.30, z + 2.86, W, t), .20, 0, "LINE")
        for k in range(1, 12): x = W + (X - W) * B.M * k / 15.54; d.line("A-ELEV-FINE", (x, z), (x, t))
    d.rect("A-ELEV-HEVY", x0, -.15, x1, 4.45); d.rect("A-ELEV", 20.25 - 1.2, 0, 20.25 + 1.2, 2.5); d.line("A-ELEV", (20.25, 0), (20.25, 2.5)); [d.line("A-ELEV-FINE", (x, 0), (x, 4.45)) for x in (18.9, 21.6)]; d.hatch("A-ELEV-FINE", box(x0, 0, x0 + .6, 4.45), .25, 45)
    for a in (7.875, 28.125, 36.225): d.rect("A-ELEV", a, 0, a + 1.8, 2.4); d.line("A-ELEV", (a + .9, 0), (a + .9, 2.4)); [d.line("A-ELEV-FINE", (q, .9), (q, 1.5)) for q in (a + .8, a + 1.0)]
    for t, x in (("בית קפה", 5.2), ("הדס 5", 20.25), ("חנות 1", 31.4), ("חנות 2", 34.9)): d.text("A-ANNO", (x, 4.62 if x == 20.25 else 3.5), t, 2.4, 0, "m", "serif")
    for a, b in ((18.80, 27.90), (9.95, 17.10)): d.line("A-ELEV", (a, top), (a, ROOF + B.HROOF), (b, ROOF + B.HROOF), (b, top)); d.line("A-ELEV-FINE", (a, ROOF + B.HROOF - .15), (b, ROOF + B.HROOF - .15))
    p = B.PLANT; d.line("A-ELEV", (p[0] - .05, top), (p[0] - .05, ROOF + 2.0), (p[1] + .05, ROOF + 2.0), (p[1] + .05, top)); [d.line("A-ELEV-FINE", (x, top), (x, ROOF + 2.0)) for x in np.arange(p[0] + .1, p[1], .2)]
    for z in (*Z, top, ROOF + B.HROOF): mark(d, X + 1.6, z)
    mark(d, X + 4.0, -.15)
    for a, b in zip(Z, Z[1:]): d.dim((X, a), (X, b), (X + 1.0, 0), 90, 3)
    for a, b in ((0, .9), (.9, 2.8), (2.8, 3.6)): d.dim((0, Z[1] + a), (0, Z[1] + b), (-1.2, 0), 90, 3, 1.6)
    for a, b in ((0, 2.5), (2.5, 4.45), (4.45, 4.8)): d.dim((0, a), (0, b), (-1.2, 0), 90, 3, 1.6)
    for k, x in B.GX.items(): d.line("S-GRID", (x, -2.4), (x, -.3)); d.circle("S-GRID-IDEN", (x, -2.82), .42); d.text("S-GRID-IDEN", (x, -2.82), k, 3.0)
    for k, x in ((8.4, .9), (30, 1.0)): tree(d, (k + 6, 0), 0)
    for t, x, z in (("קיר מסך אלומיניום, מודול 135", 12.5, 20.95), ("חיפוי אבן", -3.4, 14.0)): d.text("A-ANNO", (x, z), t, 1.8)
    d.line("A-ANNO", (-2.6, 14.0), (.15, 13.4)); person(d, (24.6, -.15)); person(d, (3.0, -.15)); return d


def person(d, p):
    x, z = p; L = "A-ELEV-FINE"; d.circle(L, (x, z + 1.62), .11); d.line(L, (x - .2, z + 1.4), (x + .2, z + 1.4), (x + .16, z + .8), (x + .12, z), (x + .02, z), (x, z + .75), (x - .04, z), (x - .14, z), (x - .16, z + .8), close=True)


def tree(d, p, r):
    """a tree in the elevation (r = 0) or seen from above"""
    x, y = p; rng = np.random.default_rng(int(abs(x * 31 + y * 17)) + 3); L = "L-PLNT"
    if r: [d.arc(L, (x + r * .72 * math.cos(a), y + r * .72 * math.sin(a)), r * .34, math.degrees(a) - 80, math.degrees(a) + 80) for a in np.linspace(0, 2 * math.pi, 11)[:-1]]; d.circle(L, p, .12); return
    d.line(L, (x - .08, -.15), (x - .06, 2.4)).line(L, (x + .08, -.15), (x + .06, 2.4)); [d.arc(L, (x + 1.1 * math.cos(a) * .9, 3.6 + 1.2 * math.sin(a)), .62, math.degrees(a) - 85, math.degrees(a) + 85) for a in np.linspace(0, 2 * math.pi, 10)[:-1]]


def site():
    """north is up: the building stands turned; metres of the survey grid"""
    d = Dwg(); o = B.frames()["local_EN_origin"]; E0, N0 = o["itm_E0"], o["itm_N0"]; m = T.of((0, 0), 90 - B.BEARING); g = lambda *p: [m(q) for q in p]; R = lambda L, x0, y0, x1, y1: d.line(L, *g((x0, y0), (x1, y0), (x1, y1), (x0, y1)), close=True)
    d.line("C-PROP", *g((-7, -8), (52, -8), (54, 31), (31, 37), (-7, 37)), close=True); d.fill("A-WALL-PATT", g(*B.OUTLINE), (.86, .86, .86)); d.hatch("A-ROOF-FINE", Polygon(g(*B.OUTLINE)), .9, 45 + 90 - B.BEARING); d.line("A-WALL-EXT", *g(*B.OUTLINE), close=True)
    for a, b in ((B.SLAB_TYP[8:12], 0), (B.SLAB_TYP[3:7], 0)): d.line("A-PART", *g(*a), close=True)
    for q in ((18.8, 9.2, 27.9, 15.6), (9.95, 21.2, 17.1, 24.3), (B.PLANT[0], B.PLANT[2], B.PLANT[1], B.PLANT[3])): R("A-PART", *q)
    for y in (-11.5, -12.1, -19.0, -19.6): d.line("C-ROAD", *g((-34, y), (86, y)))
    d.line("A-ROOF-FINE", *g((-34, -15.5), (86, -15.5))); d.text("A-ANNO", m((62, -16.6)), "רחוב ההדס", 4.0, m.rot, "m", "serif"); d.text("A-ANNO", m((16, -9.9)), "מדרכה", 2.4, m.rot)
    for i in range(12): x = 19 + 2.5 * i; d.line("C-ROAD", *g((x, 32), (x, 27.0)))
    d.line("C-ROAD", *g((19, 32), (46.5, 32), (46.5, 27))); d.text("A-ANNO", m((36, 21.8)), "חניה 11 מקומות", 2.6, m.rot); d.line("C-ROAD", *g((19, 27), (19, 19), (47, 19), (52.8, 19))); d.text("A-ANNO", m((10, 30.6)), "גינה", 2.6, m.rot)
    for q in ((-3.5, 2), (-3.6, 9), (-3.4, 17), (-3.6, 24.5), (1, 31), (6, 33), (12, 31), (15, 34.4), (-4, 32), (3, -5.2), (10, -5.4), (30, -5.3), (38, -5.4), (49.5, 6), (50.2, 14)): tree(d, m(q), 1.9)
    for a, he in ((((-30, -6), (-14, -6), (-14, 22), (-30, 22)), "מבנה קיים"), (((62, 2), (84, 2), (84, 24), (62, 24)), "מבנה קיים"), (((-20, -42), (12, -42), (12, -24), (-20, -24)), "מבנה קיים")): d.line("C-NEIG", *g(*a), close=True); d.hatch("C-NEIG", Polygon(g(*a)), 1.5, 45); d.text("A-ANNO", m(np.mean(a, 0)), he, 2.6, m.rot)
    p = m((20.25, -1.2)); d.fill("A-ANNO", g((20.25, .2), (19.4, -1.6), (21.1, -1.6))); d.text("A-ANNO", m((20.25, -2.6)), "כניסה ראשית", 2.2, m.rot); d.text("A-ROOM-NAME", m((12.0, 12.0)), "הדס 5", 5.0, m.rot, "m", "bold"); d.text("A-ROOM-NAME", m((12.0, 9.6)), "5 קומות + גג", 2.8, m.rot); d.text("A-ANNO", m((35, 4)), "±0.00 = +24.35", 2.4, m.rot, "m", "bold")
    ang = m.rot                                                                        # distances to the boundary and the size of the building
    for a, b, at, r in (((0, 0), (0, -8), (4.0, -4), 90), ((-7, 12), (0, 12), (0, 12), 0), ((41.85, 0), (41.85, -8), (44, -4), 90), ((0, 24.3), (0, 37), (-1.2, 30), 90), ((0, 0), (41.85, 0), (0, -3.4), 0), ((0, 0), (0, 24.3), (-1.4, 0), 90), ((44.6, 15.6), (53.2, 15.6), (0, 15.6), 0)): d.dim(m(a), m(b), m(at), r + ang, 2, 2.0)
    for i in range(-1, 4):
        for j in range(-1, 2):
            x, y = 25 * i - (E0 % 25) + 25, 25 * j - (N0 % 25) + 25; d.line("C-GRID", (x - .9, y), (x + .9, y)).line("C-GRID", (x, y - .9), (x, y + .9))
            if j == -1: d.text("C-GRID", (x + .3, y - 1.6), f"{E0 + x:.0f}", 1.8)
            if i == -1: d.text("C-GRID", (x - 3.4, y + .1), f"{N0 + y:.0f}", 1.8)
    return d


# ------------------------------------------------------------------ the sheets
A1 = (841, 594); STRIP = 172


def north(d, p, r=11, lean=0.):
    """lean = degrees to the left of the upright"""
    p = np.array(p, float); f = lambda a, k: tuple(p + k * r * np.array((-math.sin(math.radians(lean + a)), math.cos(math.radians(lean + a))))); d.circle("SHEET-FINE", p, r); d.line("SHEET-FINE", f(180, 1.25), f(0, 1.35)); d.fill("SHEET", [f(0, 1.35), f(150, .8), f(180, .45)]); d.line("SHEET-FINE", f(0, 1.35), f(-150, .8), f(180, .45)); d.text("SHEET", f(0, 1.75), "N", 4.5, lean, "m", "bold"); d.text("SHEET", f(0, 2.2), "צפון", 2.4, lean)


def bar(d, p, scale):
    """scale bar in metres"""
    x, y = p; k = 1000 / scale; M = (0, 1, 2, 3, 4, 5, 10) if scale <= 100 else (0, 5, 10, 15, 20, 40)
    for i, (a, b) in enumerate(zip(M, M[1:])): d.rect("SHEET-FINE", x + a * k, y, x + b * k, y + 2); i % 2 == 0 and d.fill("SHEET", [(x + a * k, y), (x + b * k, y), (x + b * k, y + 2), (x + a * k, y + 2)])
    for v in M: d.text("SHEET", (x + v * k, y + 4.2), str(v), 1.8)
    d.text("SHEET", (x + M[-1] * k + 6, y + 4.2), 'מ\'', 1.8)


NOTES = ['1. כל המידות בס"מ, המפלסים במטרים.', "2. אין למדוד מהתכנית. יש לקרוא מידות בלבד.", "3. מפלס ±0.00 = מפלס רצפה סופי של קומת הקרקע.", "4. שטחי משרדים: ברוטו, עד צירי הקירות והקו החיצוני של החזית.", "5. שטחי שאר החדרים: נטו, בין פני הקירות וללא עמודים.", "6. מידות דלת: רוחב / גובה הפתח. חלונות: רוחב / גובה, אדן.",
         "7. ריהוט להמחשה בלבד.", "8. הקבלן יבדוק את כל המידות באתר."]
REV = [("0", "12.03.2024", "למכרז"), ("1", "05.06.2024", "עדכון חלוקת משרדים"), ("2", "18.09.2024", "לביצוע")]


def sheet(no, he, en, scale, lean=None, notes=True, revision=2):
    """frame, title block, notes, legend"""
    W, H = A1; d = Dwg(); x0 = W - 10 - STRIP; x1 = W - 10; d.rect("SHEET", 20, 10, x1, H - 10).line("SHEET", (x0, 10), (x0, H - 10)); m = (x0 + x1) / 2; t = lambda y, s, h=2.5, f="sans", x=None, al="r": d.text("SHEET", (x or x1 - 5, y), s, h, 0, al, f); hr = lambda y, L="SHEET-FINE": d.line(L, (x0, y), (x1, y))
    d.line("SHEET-FINE", (0, H / 2), (8, H / 2)).line("SHEET-FINE", (W / 2, 0), (W / 2, 8)).line("SHEET-FINE", (W / 2, H), (W / 2, H - 8))
    # lower part: names
    t(22, no, 8.0, "bold", m, "m"); t(33, "גיליון מס' / SHEET NO.", 2.0); hr(37); t(43, f'קנ"מ 1:{scale}', 4.0, "bold"); t(43, f"SCALE 1:{scale}", 2.2, "sans", x0 + 5, "l"); hr(49); t(55, "תאריך: 18.09.2024", 2.2); t(55, "DRAWN: A.B.   CHECKED: C.D.", 1.8, "sans", x0 + 5, "l"); hr(61)
    t(73, he, 5.5, "bold", m, "m"); t(82, en.upper(), 3.0, "sans", m, "m"); t(90, "שם הגיליון / TITLE", 2.0); hr(95); t(112, "הדס 5", 11, "serif", m, "m"); t(124, "בניין משרדים, רחוב ההדס 5", 3.2, "sans", m, "m"); t(130, "OFFICE BUILDING, 5 HAHADAS STREET", 2.0, "sans", m, "m"); t(137, "פרויקט / PROJECT", 2.0); hr(142)
    t(154, "סטודיו דוגמה לאדריכלות", 4.2, "serif", m, "m"); t(161, "SAMPLE STUDIO ARCHITECTS", 2.2, "sans", m, "m"); hr(168, "SHEET")
    for i, (a, b, c) in enumerate(REV[:revision + 1]): y = 174 + 6 * i; t(y, c, 2.0); t(y, b, 2.0, "sans", x0 + 40, "m"); t(y, a, 2.0, "sans", x0 + 10, "m"); hr(y + 3)
    y = 174 + 6 * (revision + 1); t(y, "מהדורה / REVISION", 2.0); hr(y + 4, "SHEET"); y += 12
    if notes:
        for s in reversed(NOTES): t(y, s, 2.1); y += 5.5
        t(y + 1, "הערות כלליות:", 3.0, "bold"); y += 8; hr(y, "SHEET"); y += 9
        for he_, how in (("מחיצת גבס", "part"), ("מחיצת זכוכית", "glass"), ("קיר בלוקים פנימי", "block"), ("קיר חוץ: בלוק וחיפוי אבן", "ext"), ("בטון מזוין", "conc")):
            q = box(x0 + 8, y - 2, x0 + 38, y + (2 if how in ("ext", "conc") else 0 if how != "glass" else -1.2)); how == "conc" and d.fill("S-CONC-PATT", q); how == "block" and d.fill("A-WALL-PATT", q); how == "ext" and d.hatch("A-WALL-EXT-PATT", q, 1.2, 45); d.outline({"conc": "S-CONC", "ext": "A-WALL-EXT", "block": "A-WALL", "part": "A-PART", "glass": "A-GLAZ"}[how], q); t(y, he_, 2.2); y += 8
        t(y + 1, "מקרא קירות:", 3.0, "bold"); y += 8; hr(y, "SHEET")
    if lean is not None: north(d, (m, H - 48), 11, lean)
    return d


def key(d, p, part=None):
    """small key plan of the building in the title strip"""
    k = 1.6; d.line("SHEET-FINE", *[(p[0] + x * k, p[1] + y * k) for x, y in B.OUTLINE], close=True); d.text("SHEET", (p[0] + 36, p[1] - 5), "מפתח / KEY PLAN", 1.8)
    if part: d.hatch("A-ROOF-FINE", Polygon([(p[0] + x * k, p[1] + y * k) for x, y in part]), 1.5, 45)


def cloud(d, poly, r=.45):
    """revision cloud"""
    c = LineString(list(poly) + [poly[0]]); n = int(c.length / (r * 1.5)); P = [np.array(c.interpolate(i / n, normalized=True).coords[0]) for i in range(n)]
    for a, b in zip(P, P[1:] + P[:1]): m = (a + b) / 2; t = math.degrees(math.atan2(*(b - a)[::-1])); d.arc("A-REVC", m, math.dist(a, b) / 2, t + 180, t + 360)
    q = np.array(poly[2]) + (.8, .3); d.line("A-REVC", q + (-.4, -.25), q + (.4, -.25), q + (0, .45), close=True); d.text("A-REVC", q, "2", 2.0)


def title(d, p, he, en, scale): d.text("SHEET", p, f"{he}", 5.0, 0, "m", "bold").text("SHEET", (p[0], p[1] - 8), f'{en.upper()}   קנ"מ 1:{scale}', 2.6); d.line("SHEET", (p[0] - 55, p[1] - 4), (p[0] + 55, p[1] - 4))


SHEETS = [("L00", "A-101", "תכנית קומת קרקע", "Ground floor plan"), ("L01", "A-102", "תכנית קומה 1", "Floor 1 plan"), ("L02", "A-103", "תכנית קומה טיפוסית 2-3", "Typical floor plan, floors 2-3"), ("L04", "A-104", "תכנית קומה 4", "Floor 4 plan"), ("L05", "A-105", "תכנית גג", "Roof plan")]


def pdf(path):
    from reportlab.pdfgen import canvas
    fonts(); path.parent.mkdir(parents=True, exist_ok=True); c = canvas.Canvas(str(path), pageCompression=1, invariant=1); c.setTitle("Hadas 5"); c.setAuthor("Sample Studio Architects"); F = B.build(); bl = Blocks(size); lean = B.BEARING - 90
    d = sheet("A-001", "תכנית העמדה", "Site plan", 250, 0); p = Plot(c, *A1); p.place(site(), (255, 285), 250); bar(d, (30, 20), 250); title(d, (330, 40), "תכנית העמדה", "Site plan", 250); p.place(d, (0, 0), 1000); c.showPage()
    for lv, no, he, en in SHEETS:
        s = F[lv]; d = dimension(axes(plan(s, bl, below=14 if lv == "L01" else 11)), s); turned = lv == "L04"
        if lv == "L04": cloud(d, [(34.0, 8.8), (43.6, 8.8), (43.6, 15.0), (34.0, 15.0)])
        q = sheet(no, he, en, 100, lean, revision=2 if lv != "L05" else 1); bar(q, (30, 20), 100); title(q, (330, 62), he, en, 100); key(q, (A1[0] - 10 - STRIP + 50, 440)); p = Plot(c, *A1, turned=turned); p.place(d, (86, 176), 100, blocks=bl); p.place(q, (0, 0), 1000); c.showPage()
    for no, he, en, f, at in (("A-201", "חתך א-א", "Section A-A", section, (200, 170)), ("A-301", "חזית דרומית", "South elevation", elevation, (100, 170))):
        q = sheet(no, he, en, 100, None); bar(q, (30, 20), 100); title(q, (330, 62), he, en, 100); p = Plot(c, *A1); p.place(f(), at, 100); p.place(q, (0, 0), 1000); c.showPage()
    c.save(); return path


def dxf(path):
    """all floors side by side in the model space, one every 60 m, units mm"""
    F = B.build(); bl = Blocks(size); D = [dimension(axes(plan(F[lv], bl, below=14 if lv == "L01" else 11)), F[lv]) for lv, *_ in SHEETS]; x = Dxf(bl)
    for i, (d, (lv, no, he, en)) in enumerate(zip(D, SHEETS)):
        d.text("A-ANNO", (20.9, -8.0), he, 6.0, 0, "m"); d.text("A-ANNO", (20.9, -9.2), en.upper(), 3.5, 0, "m"); x.place(d, (60 * i, 0))
    path.parent.mkdir(parents=True, exist_ok=True); x.doc.header["$PROJECTNAME"] = "Hadas 5"; x.doc.saveas(path); return path


def scan(path, dpi=200, turn=.6):
    """floor 1 drawn the old way in black ink, then scanned: turned, grey, uneven, with dust and a fold; no text layer"""
    import io
    import cv2, pymupdf
    from reportlab.pdfgen import canvas
    fonts(); s = B.build()["L01"]; bl = Blocks(size); d = dimension(axes(plan(s, bl, old=True, below=14)), s); W, H = 560, 400; b = io.BytesIO(); c = canvas.Canvas(b, invariant=1); p = Plot(c, W, H); p.mono = {"S-CONC-PATT": (0, 0, 0), "S-COLS-PATT": (0, 0, 0), "A-GLAZ-MULL": (0, 0, 0)}; p.wd = 1.15
    q = Dwg(); title(q, (265, 24), "תכנית קומה 1", "Floor 1 plan", 100); bar(q, (30, 14), 100); north(q, (505, 372), 9, B.BEARING - 90); q.rect("SHEET", 8, 6, W - 8, H - 6); p.place(d, (66, 92), 100, blocks=bl); p.place(q, (0, 0), 1000); c.showPage(); c.save()
    m = pymupdf.open("pdf", b.getvalue())[0].get_pixmap(dpi=dpi * 2, colorspace="gray"); g = np.frombuffer(m.samples, np.uint8).reshape(m.h, m.stride)[:, :m.w]; g = cv2.resize(g, None, fx=.5, fy=.5, interpolation=cv2.INTER_AREA).astype(np.float32); h, w = g.shape; rng = np.random.default_rng(55)
    ink = 1 - g / 255; big = lambda n, a: cv2.resize(rng.random((n, n * w // h)).astype(np.float32), (w, h), interpolation=cv2.INTER_CUBIC) * a
    ink = np.clip(cv2.GaussianBlur(ink, (0, 0), .75) * (.80 + big(40, .28)) + rng.normal(0, .035, g.shape).astype(np.float32) * (ink > .05), 0, 1); M = cv2.getRotationMatrix2D((w / 2, h / 2), turn, 1); ink = cv2.warpAffine(ink, M, (w, h), flags=cv2.INTER_CUBIC, borderValue=0)
    paper = 236 - big(5, 16) - big(12, 6); yy, xx = np.mgrid[0:h, 0:w]; paper -= 26 * np.exp(-((xx - w * .497 - (yy - h / 2) * .004) / 3.2) ** 2) + 30 * np.exp(-np.minimum(xx, w - xx) / 26.); out = paper * (1 - .84 * np.clip(ink, 0, 1))
    for x, y, r, a in zip(rng.integers(0, w, 900), rng.integers(0, h, 900), rng.random(900) ** 3 * 2.4, rng.random(900)): cv2.circle(out, (int(x), int(y)), int(r), float(60 + 130 * a), -1)
    out = np.clip(np.round((out + rng.normal(0, 1.6, out.shape)) / 17), 0, 15).astype(np.uint8) * 17                      # sixteen greys, as the scanner of a copy shop saves them
    from PIL import Image
    path.parent.mkdir(parents=True, exist_ok=True); im = Image.fromarray(out).quantize(16); im.save(path, dpi=(dpi, dpi), optimize=True, bits=4); return path


def main():
    a = [x for x in sys.argv[1:] if x in ("pdf", "dxf", "scan")] or ["pdf", "dxf", "scan"]; out = Path(sys.argv[sys.argv.index("--out") + 1]) if "--out" in sys.argv else OUT
    for k, f, to in (("pdf", pdf, "hadas5_plans.pdf"), ("dxf", dxf, "alternatives/hadas5_floors.dxf"), ("scan", scan, "alternatives/hadas5_floor1_scan.png")):
        if k in a: q = f(out / to); print(q, q.stat().st_size // 1024, "KB")


if __name__ == "__main__": main()
