"""roof - a sheet that shows a roof: the edge is that of the storey below with a parapet on it, the closed parts are head houses,
double lines in the open are rails and screens, what they enclose is a terrace or a place for plant, the rest is roof."""
import math
import re

import numpy as np
from shapely.geometry import LineString, Point, Polygon
from shapely.ops import unary_union

import mass
import shafts
import walls
from geom import EMPTY, Frame, angle180, closed, join, left, length, mitre, multi, polys, rect, unit, width
from strips import body, strips

HEIGHT = re.compile(r"\bh\s*=\s*\+?(\d+(?:[.,]\d+)?)", re.I)
PV = re.compile(r"פוטו|וולטא|סולאר|\bpv\b|solar|photovolt", re.I)


def recognise(s, under):
    """s: floor.Floor of the sheet. under: outline of the storey below in the metres of this sheet, or None: then the outer line of the drawing"""
    s.within = under.buffer(.3) if under is not None else None
    s.step("material")
    edge = under.exterior if under is not None else None
    if edge is not None and not s.white.is_empty:                # a parapet that ends at a head house is no wall of it
        off = [p for p in polys(s.white) if p.intersection(edge.buffer(.45)).area > .5 * p.area]
        if off:
            g = unary_union(off).buffer(.003, join_style=2)
            s.M, s.W = (multi([p for p in polys(q.difference(g)) if p.area > .004]) for q in (s.M, s.W))
            s.S, s.rest = walls.pieces(s.W)
    if under is not None:
        ring = [p.buffer(.005, join_style=2) for p in polys(s.W) if width(p) < .16 and sum(Polygon(h).area for h in p.interiors) > 4]      # thin and closed all round, without a door: a screen around plant
        g = unary_union([low(s, under), *ring])
        if not g.is_empty:
            s.M, s.W = (multi([p for p in polys(q.difference(g)) if p.area > .02]) for q in (s.M, s.W))
            s.S, s.rest = walls.pieces(s.W)
    loose = [p for p in polys(s.W) if not any(Polygon(h).area > 1.5 for q in polys(closed(p, .62)) for h in q.interiors)]
    if loose and len(loose) < len(polys(s.W)):                   # a strip that encloses nothing is a walkway, no head house
        g = unary_union(loose).buffer(.003, join_style=2)
        near = [p for p in polys(closed(s.W, .62)) if not any(Polygon(h).area > 1.5 for h in p.interiors)]
        g = unary_union([q for q in polys(g) if any(p.contains(q.representative_point()) for p in near)] or [EMPTY])
        if not g.is_empty:
            s.M, s.W = (multi([p for p in polys(q.difference(g)) if p.area > .004]) for q in (s.M, s.W))
            s.S, s.rest = walls.pieces(s.W)
    s.outline = under
    for n in ("doors", "glazing", "read_words"):
        s.step(n)
    s.used, s.balconies, s.runs, s.boards = [], [], [], []
    s.step("parts")
    s.step("merge")
    rails, cuts = lines(s)
    s.walls += rails
    s.cuts = cuts
    s.step("rooms")
    s.regions = [q for r in s.regions for q in parted(s, r, cuts)]
    edges = unary_union([Polygon(rect(w["a"], w["b"], w["t"], .03)).buffer(.03) for w in s.walls if w.get("kind")] + [c.buffer(.03) for c in cuts])
    for r in s.regions:
        r["open"] = r["poly"].boundary.intersection(edges).length > .15 * r["poly"].length
    # rails that part nothing are something else: a bench, the edge of a skylight
    O = [r["poly"].buffer(.03) for r in s.regions]
    dull = [w for w in s.walls if w.get("kind") and not w.get("edge") and len({k for q in (1, -1) for x in (.25, .5, .75) for k, g in enumerate(O) if g.contains(Point(w["a"] + (w["b"] - w["a"]) * x + left(unit(w["b"] - w["a"])) * q * (w["t"] / 2 + .05)))}) < 2]
    if dull:
        s.walls = [w for w in s.walls if not any(w is d for d in dull)]
    heights(s)
    s.structures = things(s)
    return s


def low(s, under):
    """the parapet where it is drawn like a wall, two lines and nothing between them: what runs along the edge and has the open roof behind it, not a head house"""
    air = max(polys(under.difference(closed(s.W, .62).buffer(.01))), key=lambda p: p.area, default=EMPTY)      # doors closed
    if air.is_empty or air.area < .3 * under.area:
        return EMPTY
    c = np.asarray(under.exterior.coords)[:, :2]
    c = c if under.exterior.is_ccw else c[::-1]
    out = []
    for a, b in zip(c[:-1], c[1:]):
        L = math.dist(a, b)
        if L < .3:
            continue
        fr = Frame(math.degrees(math.atan2(*(b - a)[::-1])))
        u0, v0 = fr.to(a)
        for p in s.S:
            if abs((p["deg"] - fr.deg + 90) % 180 - 90) > .5:
                continue
            x0, x1, y0, y1 = fr.local(body(p))
            if not (-.15 < y0 - v0 < .15 and .04 < y1 - v0 < .5 and min(x1, u0 + L) - max(x0, u0) > .5):
                continue
            for g in polys(fr.box(max(x0, u0 - .3), min(x1, u0 + L + .3), y1 + .02, y1 + .12).intersection(air)):
                i0, i1, _, _ = fr.local(g)
                i0, i1 = (u0 - .3 if i0 - u0 < .6 else i0), (u0 + L + .3 if u0 + L - i1 < .6 else i1)
                if i1 - i0 > .3:
                    out.append(fr.box(i0, i1, min(y0, v0) - .02, y1 + .005))
    return unary_union(out) if sum(g.length for g in out) > .6 * under.exterior.length else EMPTY      # length of a box: twice that of the parapet


def lines(s):
    """parapets along the edge, rails and screens in the open: walls with a kind of their own; and the lines that close what stands open between the ends of a rail"""
    O = s.outline
    E = s.usable()
    G = [LineString([e[:2], e[2:]]) for e in E]
    fat = s.M.buffer(.012, join_style=2)
    keep = np.array([g.intersection(fat).length < .7 * g.length and O.buffer(.1).contains(g) for g in G], bool)
    E = E[keep & (length(E) > .15)]
    out, cuts = [], []
    T = []
    if len(E):
        F = [p for p in mass.faces(E, O.buffer(.012, join_style=2), .42, s.M) if p.area > .01]
        T = [t for t in runs([t for p in F for t in strips(p, .03, .42)]) if t["u1"] - t["u0"] > max(.6, 3 * (t["v1"] - t["v0"]))]
    c = np.asarray(O.exterior.coords)[:, :2]
    c = c if O.exterior.is_ccw else c[::-1]
    houses = unary_union([Polygon(rect(w["a"], w["b"], w["t"])) for w in s.walls] + [s.W]) if s.walls else EMPTY
    used, thick = [], []
    along = []
    for a, b in zip(c[:-1], c[1:]):
        L = math.dist(a, b)
        if L < .3:
            continue
        fr = Frame(math.degrees(math.atan2(*(b - a)[::-1])))
        u0, v0 = fr.to(a)
        got = []
        for t in T:
            if abs((t["deg"] - fr.deg + 90) % 180 - 90) > .3:
                continue
            x0, x1, y0, y1 = fr.local(body(t))
            if abs(y0 - v0) < .05 and min(x1, u0 + L) - max(x0, u0) > .3:
                got.append((max(0, x0 - u0), min(L, x1 - u0), y1 - v0))
                used.append(t)
        thick += [(q[2], q[1] - q[0]) for q in got]
        free = LineString([a + fr.n * .1, b + fr.n * .1]).difference(houses.buffer(.01))
        along.append((a, b, fr, L, got, free))
    t0 = float(np.average([t for t, _ in thick], weights=[w for _, w in thick])) if thick else .2
    drawn = sum(sum(y - x for x, y in join([list(q[:2]) for q in g], .1)) for _, _, _, _, g, _ in along)
    if drawn < .3 * O.exterior.length:
        s.ask("no edge of the roof is drawn: is it that of the storey below, with a parapet all round?", None, f"yes, {100 * t0:.0f} cm thick, 1.10 m high", .4, weight=2)
    turn = {}                                                      # corners that stick into the roof: both parapets run through them
    for i in range(len(c) - 1):
        u, w = unit(c[i] - c[i - 1 if i else -2]), unit(c[i + 1] - c[i])
        turn[tuple(c[i])] = u[0] * w[1] - u[1] * w[0] < -.2
    for a, b, fr, L, got, free in along:
        t = float(np.average([q[2] for q in got], weights=[q[1] - q[0] for q in got])) if got else t0
        for g in getattr(free, "geoms", [free]):                 # not where a head house stands on the edge
            if g.length < .35:
                continue
            p, q = (np.array(x) - fr.n * (.1 - t / 2) for x in (g.coords[0], g.coords[-1]))
            if math.dist(p, a) < t and turn.get(tuple(a)):
                p = p - fr.u * t
            if math.dist(q, b) < t and turn.get(tuple(b)):
                q = q + fr.u * t
            out.append(dict(a=p, b=q, t=t, deg=fr.deg % 180, own=g.length, n=1, sure=.95 if got else .5, kind="parapet", edge=True, h=1.1))
    # double lines in the open
    shut = unary_union([Polygon(p.exterior) for p in polys(closed(unary_union([houses, *(s.gap_box(d) for d in s.D)]), .03))])      # head houses with what is in them
    inner = O.buffer(-t0 - .05, join_style=2).difference(shut.buffer(.02))
    steps = unary_union([f["poly"].buffer(.1) for t in s.stairs for f in t["flights"]] or [EMPTY])      # two steps side by side are no rail
    R = [t for t in T if not any(t is q for q in used) and t["v1"] - t["v0"] < .3 and body(t).intersection(inner).area > .7 * body(t).area and not steps.contains(body(t).centroid)]
    B = [mitre(body(t), .02) for t in R]
    up = list(range(len(R)))
    for i in range(len(R)):
        for j in range(i):
            if B[i].intersects(B[j]):
                up = [up[j] if x == up[i] else x for x in up]
    for k in sorted(set(up)):
        I = [i for i in range(len(R)) if up[i] == k]
        rail = []
        for i in I:
            t = R[i]
            fr, v = Frame(t["deg"]), (t["v0"] + t["v1"]) / 2
            a, b = fr.back([[t["u0"], v], [t["u1"], v]])
            rail.append(dict(a=a, b=b, t=t["v1"] - t["v0"], deg=t["deg"], own=t["u1"] - t["u0"], n=1, sure=.85, kind="parapet", h=1.1, chain=k))
        ends = []
        for i, w in zip(I, rail):
            rest = unary_union([B[j] for j in I if j != i] + [houses.buffer(.04)])
            for e, d in (("a", w["a"] - w["b"]), ("b", w["b"] - w["a"])):
                tip = Point(w[e] + unit(d) * .01).buffer(.06 + w["t"] / 2)
                if not rest.intersects(tip):
                    ends.append(w[e])
        size = sum(w["own"] for w in rail)
        if len(ends) == 2 and size > 3 and math.dist(*ends) > 1:
            cuts.append(LineString(ends))
        elif ends or size < 5:
            continue
        tips = [(w[e], w) for w in rail for e in "ab"]
        for w in rail:                                            # corners run through
            u = unit(w["b"] - w["a"])
            for e, k_ in (("a", -1), ("b", 1)):
                o = [q["t"] for p, q in tips if q is not w and math.dist(p, w[e]) < 1.2 * (q["t"] + w["t"])]
                if o:
                    w[e] = w[e] + u * k_ * max(o)
        out += rail
    return out, cuts


def runs(T):
    """pieces of one double line that a line across it parts are one"""
    out = []
    for t in sorted(T, key=lambda t: (round(t["deg"], 1), round(t["v0"], 2), t["u0"])):
        o = next((o for o in out if abs(o["deg"] - t["deg"]) < .2 and abs(o["v0"] - t["v0"]) < .008 and abs(o["v1"] - t["v1"]) < .008 and -.05 < t["u0"] - o["u1"] < .05), None)
        if o:
            o["u1"] = max(o["u1"], t["u1"])
        else:
            out.append(dict(t))
    return out


def parted(s, r, cuts):
    """an area cut along the open side of a terrace"""
    P = [r["poly"]]
    for c in cuts:
        P = [q for p in P for q in (polys(p.difference(c.buffer(.002, cap_style=2))) if p.intersection(c).length > .3 else [p])]
    P = [p for p in P if p.area > .1]
    if len(P) < 2:
        return [r]
    out = []
    for p in P:
        g = mitre(p, .002).intersection(r["poly"])
        g = max(polys(g), key=lambda q: q.area)
        out.append(dict(r, poly=g, labels=[t for t in r["labels"] if g.contains(Point(t["at"]))], lifts=[i for i in r["lifts"] if g.contains(Point(s.lifts[i]["c"]))], stairs=[i for i in r["stairs"] if g.contains(Point(s.stairs[i]["c"]))]))
    return out


def heights(s):
    """'h=110' beside a parapet, 'h=200' beside a screen"""
    seen = set()
    for t in sorted(s.sh.texts, key=lambda t: t["at"][0]):
        m = HEIGHT.search(t["s"])
        if not m:
            continue
        h = float(m.group(1).replace(",", "."))
        h = h / 100 if h > 12 else h
        near = [(LineString([w["a"], w["b"]]).distance(Point(t["at"])), i) for i, w in enumerate(s.walls) if w.get("kind") == "parapet"]
        if not .3 <= h <= 5 or not near or min(near)[0] > 2.5:
            continue
        w = s.walls[min(near)[1]]
        key = "edge" if w.get("edge") else w.get("chain")
        if key in seen:
            continue
        seen.add(key)
        for o in s.walls:
            if o.get("kind") == "parapet" and ("edge" if o.get("edge") else o.get("chain")) == key:
                o["h"] = h


def things(s):
    """plant in the open: boxes with a cross, tanks, rows of solar panels"""
    E = s.usable()
    out = []
    air = unary_union([r["poly"] for r in s.regions if r["open"]] or [EMPTY])
    if air.is_empty or not len(E):
        return out
    for b in shafts.crosses(E, .45, 7.0):
        if air.contains(b["poly"]):
            out.append(dict(kind="tech", poly=b["poly"], z0=.1, z1=1.8 if b["poly"].area < 3 else 1.9))
    rings = [(r, np.array([x, y])) for x, y, r, a0, a1 in s.sh.arcs if a1 - a0 > 350 and .45 < r < 3]
    for r, c in sorted(rings, key=lambda q: -q[0]):
        if air.contains(Point(c)) and not any(q["kind"] == "tank" and math.dist(q["c"], c) < q["r"] for q in out):
            out.append(dict(kind="tank", c=c, r=float(r), z0=.1, z1=round(min(2.4, max(1.2, 2.3 * r)), 2)))
    if any(PV.search(t["s"]) for t in s.sh.texts):              # rows of equal cells between two long lines
        L = s.sh.lines[~s.sh.dimline]
        n, a = length(L), angle180(L)
        for d in np.unique(np.round(a[(n > 2) & (n < 40)], 0)):
            fr = Frame(float(d))
            m = np.abs((a - d + 90) % 180 - 90) < .5
            long_ = L[m & (n > 2) & (n < 40)]
            A, B = fr.to(long_[:, :2]), fr.to(long_[:, 2:])
            u0, u1, v = np.minimum(A[:, 0], B[:, 0]), np.maximum(A[:, 0], B[:, 0]), (A[:, 1] + B[:, 1]) / 2
            o = np.argsort(v)
            for i in range(len(o)):
                for j in range(i + 1, len(o)):
                    p, q = o[i], o[j]
                    w = v[q] - v[p]
                    if w > 2.4:
                        break
                    if w < .8 or abs(u0[p] - u0[q]) > .03 or abs(u1[p] - u1[q]) > .03:
                        continue
                    g = fr.box(u0[p], u1[p], v[p], v[q])
                    x = L[np.abs((a - d) % 180 - 90) < .5]
                    X, Y = fr.to(x[:, :2]), fr.to(x[:, 2:])
                    k = (X[:, 0] > u0[p] + .05) & (X[:, 0] < u1[p] - .05) & (np.minimum(X[:, 1], Y[:, 1]) < v[p] + .1) & (np.maximum(X[:, 1], Y[:, 1]) > v[q] - .1) & (np.maximum(X[:, 1], Y[:, 1]) < v[q] + .05)
                    cells = len(np.unique(np.round(X[k, 0], 2)))
                    if cells >= 2 and air.contains(g) and not any("poly" in t and t["poly"].intersection(g).area > .2 * g.area for t in out):
                        out.append(dict(kind="pv", poly=g, modules=max(1, int(round((u1[p] - u0[p]) / 1.1))), tilt=14, z0=.2, z1=.48))
    return out
