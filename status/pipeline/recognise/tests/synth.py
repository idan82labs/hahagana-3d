"""synth - draws an exact plan file (status-plan/1) as `drawing/1`, the way architects draw: for tests without any PDF or DXF reader.

    draw(plan, walls="fill|lines|hatch", layers=True, furniture=True, turn=0, per_m=28.3465) -> dict"""
import math
import sys
from pathlib import Path

import numpy as np
from shapely.geometry import LineString, Point, Polygon
from shapely.ops import unary_union

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from geom import left, polys, rect, unit


class Pen:
    def __init__(s, layers):
        s.layers, s.styles, s.key, s.lines, s.arcs, s.fills, s.texts, s.dims = layers, [], {}, [], [], [], [], []

    def st(s, layer, width=.18, color="#000000", fill=None, dash=None):
        k = (layer if s.layers else "", width, color, fill, dash)
        if k not in s.key:
            s.key[k] = len(s.styles)
            s.styles.append(dict(layer=k[0], width=width, color=color, fill=fill, dash=dash))
        return s.key[k]

    def line(s, a, b, st):
        s.lines.append([*map(float, a[:2]), *map(float, b[:2]), st])

    def ring(s, c, st, close=True):
        c = [tuple(p)[:2] for p in c]
        for a, b in zip(c, c[1:] + ([c[0]] if close else [])):
            if math.dist(a, b) > 1e-6:
                s.line(a, b, st)

    def arc(s, c, r, a0, a1, st):
        s.arcs.append([float(c[0]), float(c[1]), float(r), float(a0), float(a1), st])

    def fill(s, g, st, **more):
        for p in polys(g):
            s.fills.append(dict(rings=[[list(q) for q in r.coords[:-1]] for r in (p.exterior, *p.interiors)], style=st, **more))

    def text(s, t, at, st, h=.22, rot=0):
        w = .62 * h * len(t)
        s.texts.append(dict(s=t, at=[float(at[0]), float(at[1])], h=h, rot=rot, box=[at[0] - w / 2, at[1] - h / 2, at[0] + w / 2, at[1] + h / 2], conf=1.0, style=st))


def all_doors(P):
    return P["doors"] + [d for f in P["facade"] for d in f.get("doors", [])]


def draw(P, walls="fill", layers=True, furniture=True, per_m=28.3465, origin=(6.0, 6.0), sheet="synth#1"):
    p = Pen(layers)
    ink, thin = p.st("A-WALL", .5), p.st("A-DOOR", .18)
    W = {w["id"]: w for w in P["walls"]}
    low = lambda w: (w.get("h") or 9) < 2.5
    solid = unary_union([rect(w["a"], w["b"], w["t"]).buffer(1e-5, join_style=2) for w in P["walls"] if not low(w) and w["kind"] != "partition_glass"])
    holes = []
    for d in all_doors(P):
        w = W.get(d.get("wall"))
        if w is None or low(w):
            continue
        u = unit(np.array(w["b"]) - w["a"])
        holes.append(rect(np.array(d["c"]) - u * d["w"] / 2, np.array(d["c"]) + u * d["w"] / 2, w["t"] + .02))
    for f in P["facade"]:
        a, u = np.array(f["a"]), unit(np.array(f["b"]) - f["a"])
        n, D = left(u), f["depth"]
        for w in f["windows"]:
            q0, q1 = a + u * w["s0"], a + u * w["s1"]
            holes.append(rect(q0 + n * D / 2, q1 + n * D / 2, D + .02))
            g = p.st("A-GLAZ", .13)
            for v in (0, D, D * .4, D * .6):
                p.line(q0 + n * v, q1 + n * v, g)
        if f["kind"] == "curtain" or f["kind"] == "recessed":
            g, m = p.st("A-GLAZ", .13), p.st("A-GLAZ", .13, fill="#404040")
            L = math.dist(f["a"], f["b"])
            gaps = sorted((d["s0"], d["s1"]) for d in f.get("doors", []))
            for v in (0, D * .3, D * .5, D):
                x = 0
                for s0, s1 in gaps + [(L, L)]:
                    if s0 > x:
                        p.line(a + u * x + n * v, a + u * s0 + n * v, g)
                    x = s1
            for s in f["stations"]:
                q = rect(a + u * (s - .03) + n * D * .45, a + u * (s + .03) + n * D * .45, D * .9)
                p.fill(q, m)
                p.ring(q.exterior.coords[:-1], g)
    solid = solid.difference(unary_union(holes)) if holes else solid
    # glass partitions: two thin lines
    for w in P["walls"]:
        a, b = np.array(w["a"]), np.array(w["b"])
        u = unit(b - a)
        n = left(u)
        cut = sorted(((np.array(d["c"]) - a) @ u - d["w"] / 2, (np.array(d["c"]) - a) @ u + d["w"] / 2) for d in all_doors(P) if d.get("wall") == w["id"])
        if low(w) or w["kind"] == "partition_glass":
            st = p.st("A-GLAZ" if w["kind"] == "partition_glass" else "A-WALL-PRHT", .13)
            x, L = 0, math.dist(a, b)
            for s0, s1 in cut + [(L, L)]:
                if s0 - x > .005:
                    p.ring(rect(a + u * x, a + u * s0, w["t"]).exterior.coords[:-1], st)
                x = s1
    if walls == "fill":
        p.fill(solid, p.st("A-WALL-PATT", 0, "#808080", "#808080"))
    elif walls == "hatch":
        p.fill(solid, p.st("A-WALL-PATT", .05, "#808080"), hatch=True)
    for g in polys(solid):
        for r in (g.exterior, *g.interiors):
            p.ring(r.coords[:-1], ink)
    for o in P["solids"]:
        st = p.st("S-COLS", .5)
        if o.get("r"):
            p.arc(o["c"], o["r"], 0, 360, st)
            p.fills.append(dict(rings=[[list(q) for q in Point(o["c"]).buffer(o["r"], 24).exterior.coords[:-1]]], style=p.st("S-COLS", .5, fill="#606060"), circle=[*o["c"], o["r"]]))
        else:
            p.ring(o["poly"], st)
            p.fill(Polygon(o["poly"]), p.st("S-COLS", .5, fill="#606060"))
    for d in all_doors(P):
        for h, o in ((d.get("hinge"), d.get("open_to")), (d.get("hinge2"), d.get("open_to2"))):
            if not h:
                continue
            h, o = np.array(h, float), np.array(o, float)
            r = math.dist(h, o)
            v = np.array(d["c"], float) - h
            e = unit(o - h)
            side = left(e) if left(e) @ v > 0 else -left(e)                      # towards the closed position
            a0, a1 = (math.degrees(math.atan2(*q[::-1])) for q in (e, side))
            if (a1 - a0) % 360 > 180:
                a0, a1 = a1, a0
            p.arc(h, r, a0, a0 + (a1 - a0) % 360, thin)
            p.ring(rect(h + side * .02, o + side * .02, .04).exterior.coords[:-1], thin)
        if d["kind"] == "sliding" and d.get("wall"):                              # two leaves that slide past each other
            w = W[d["wall"]]
            u = unit(np.array(w["b"]) - w["a"])
            c = np.array(d["c"], float)
            for k in (-1, 1):
                p.ring(rect(c + u * (k * d["w"] / 4 - d["w"] / 4 - .02) + left(u) * k * .02, c + u * (k * d["w"] / 4 + d["w"] / 4 + .02) + left(u) * k * .02, .035).exterior.coords[:-1], thin)
        if d["kind"] == "elevator":
            w = W[d["wall"]]
            u = unit(np.array(w["b"]) - w["a"])
            for v in (-.03, .03):
                p.line(np.array(d["c"]) - u * d["w"] / 2 + left(u) * v, np.array(d["c"]) + u * d["w"] / 2 + left(u) * v, thin)
    for e in P["elevators"]:
        st = p.st("A-EVTR", .18)
        p.ring(e["car"], st)
        p.line(e["car"][0], e["car"][2], st)
        p.line(e["car"][1], e["car"][3], st)
    for t in P["stairs"]:
        st = p.st("A-FLOR-STRS", .18)
        for f in t["flights"]:
            for a, b in f["treads"]:
                p.line(a, b, st)
        f = t["flights"][0]
        m0, m1 = np.mean(f["treads"][0], 0), np.mean(f["treads"][-1], 0)
        up = np.array(f["up"], float)
        a, b = (m0, m1) if (m1 - m0) @ up > 0 else (m1, m0)
        a, b = a - up * .15, b + up * .1
        p.line(a, b, st)
        for s in (1, -1):
            p.line(b, b - up * .22 + left(up) * s * .09, st)
        p.text("UP", a - up * .25, st, .15)
    for w in P["walls"]:
        if w["kind"] == "parapet":
            p.ring(rect(w["a"], w["b"], w["t"]).exterior.coords[:-1], p.st("A-FLOR-HRAL", .13))
    for f in P.get("fixtures", []):
        if furniture:
            fixture(p, f, p.st("P-SANR-FIXT" if f["id"] in ("wc_pan", "basin_counter", "urinal", "basin_acc", "wc_acc") else "A-FURN", .09))
    t = p.st("A-AREA-IDEN", .1)
    for r in P["rooms"]:
        if r["area_poly"] < 1.2 and not r.get("area_printed"):
            continue
        x, y = r["label"]
        p.text(r["name_he"], (x, y + .2), t)
        if r.get("area_printed"):
            p.text(f"{r['area_printed']:g} מ\"ר", (x, y - .2), t)
    if furniture:
        for r in P["rooms"]:
            if r["kind"] == "office":
                desks(p, Polygon(r["poly"]).buffer(-.8), p.st("A-FURN", .09))
    # dimensions and axes outside
    c = np.array(P["outline"])
    x0, y0, x1, y1 = c[:, 0].min(), c[:, 1].min(), c[:, 0].max(), c[:, 1].max()
    dm, gr = p.st("A-ANNO-DIMS", .13), p.st("S-GRID", .09, dash="8 3 1 3")
    p.line((x0, y0 - 2), (x1, y0 - 2), dm)
    for x in (x0, x1):
        p.line((x, y0 - 2.2), (x, y0 - 1.0), dm)
    p.text(f"{(x1 - x0) * 100:.0f}", ((x0 + x1) / 2, y0 - 1.8), dm)
    p.dims.append(dict(s=f"{(x1 - x0) * 100:.0f}", m=round(x1 - x0, 2), a=[x0, y0 - 2], b=[x1, y0 - 2]))
    for i, x in enumerate(np.arange(x0 + .3, x1, 8.1)):
        p.line((x, y0 - 3), (x, y1 + 3), gr)
        p.arc((x, y1 + 3.4), .4, 0, 360, gr)
        p.text(str(i + 1), (x, y1 + 3.4), gr, .3)
    k, (ox, oy) = per_m, (origin[0] - x0, origin[1] - y0)
    X = lambda q: [(q[0] + ox) * k, (q[1] + oy) * k]
    return dict(schema="drawing/1", sheet=sheet, source="vector", size=[(x1 - x0 + 12) * k, (y1 - y0 + 12) * k], origin=[0, 0], per_m=k, scale=dict(ratio=100), styles=p.styles,
                lines=[[*X(l[:2]), *X(l[2:4]), l[4]] for l in p.lines], arcs=[[*X(a[:2]), a[2] * k, a[3], a[4], a[5]] for a in p.arcs],
                fills=[{**f, "rings": [[X(q) for q in r] for r in f["rings"]], **({"circle": [*X(f["circle"][:2]), f["circle"][2] * k]} if f.get("circle") else {})} for f in p.fills],
                texts=[{**t, "at": X(t["at"]), "h": t["h"] * k, "box": [*X(t["box"][:2]), *X(t["box"][2:])]} for t in p.texts], blocks=[], dims=[{**d, "a": X(d["a"]), "b": X(d["b"])} for d in p.dims], image=None, to_image=None, shift=[ox, oy])


def fixture(p, f, st):
    """rough shapes seen from above; p = place, rot = direction of the front (0: towards -y as in the catalogue)"""
    a = math.radians(f.get("rot") or 0)
    R = np.array([[math.cos(a), -math.sin(a)], [math.sin(a), math.cos(a)]])
    q = lambda *c: [np.array(f["p"]) + R @ np.array(v, float) for v in c]
    i = f["id"]
    if i in ("wc_pan", "wc_acc"):
        p.ring(q((-.18, .13), (.18, .13), (.18, .30), (-.18, .30)), st)                    # tank against the wall
        c = q((0, -.08))[0]
        p.arc(c, .18, 180 + math.degrees(a), 360 + math.degrees(a), st)
        p.line(*q((-.18, -.08), (-.18, .13)), st)
        p.line(*q((.18, -.08), (.18, .13)), st)
    elif i in ("basin_counter", "basin_acc"):
        w, d = f.get("wd") or (.6, .45)
        p.ring(q((-w / 2, -d / 2), (w / 2, -d / 2), (w / 2, d / 2), (-w / 2, d / 2)), st)
        p.arc(f["p"], min(w, d) * .36, 0, 360, st)
    elif i == "urinal":
        p.ring(q((-.17, .16), (.17, .16), (.17, 0), (-.17, 0)), st)
        p.arc(q((0, 0))[0], .17, 180 + math.degrees(a), 360 + math.degrees(a), st)
    elif f.get("wd"):
        w, d = f["wd"]
        p.ring(q((-w / 2, -d / 2), (w / 2, -d / 2), (w / 2, d / 2), (-w / 2, d / 2)), st)


def desks(p, room, st):
    """desks with chairs in rows, inside a room"""
    if room.is_empty:
        return
    x0, y0, x1, y1 = room.bounds
    for x in np.arange(x0 + 1, x1 - 1, 3.2):
        for y in np.arange(y0 + 1, y1 - 1, 2.9):
            g = Polygon([(x - .8, y - .4), (x + .8, y - .4), (x + .8, y + .4), (x - .8, y + .4)])
            if room.contains(g.buffer(.5)):
                p.ring(list(g.exterior.coords)[:-1], st)
                p.ring([(x - .25, y - .95), (x + .25, y - .95), (x + .25, y - .5), (x - .25, y - .5)], st)
                p.arc((x, y - .75), .3, 200, 340, st)
