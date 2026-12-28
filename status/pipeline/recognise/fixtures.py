"""fixtures - WC pans, basins, urinals, kitchen counters: by their shape (a closed curved outline near a wall and what stands around it);
rooms that are WCs and show nothing get them by rule, marked `assumed`.

An item: id of the furniture catalogue, `p` middle of its footprint, `back` unit vector to the wall behind it, `wd` (width along the wall, depth)."""
import math

import numpy as np
import shapely
from scipy.spatial import cKDTree
from shapely.geometry import LineString, Point, Polygon
from shapely.ops import polygonize, unary_union
from shapely.strtree import STRtree

import shafts
from geom import EMPTY, Frame, left, length, multi, polys, rect, unit

WET = {"wc", "wc_m", "wc_f", "wc_acc"}
NO = ("dim", "grid", "frame", "text", "hatch", "tiles", "site")


def curves(s, zone):
    """(lines, arcs) of a zone as shapely lines; arcs as strings of short pieces"""
    sh = s.sh
    G, C = [], []
    x0, y0, x1, y1 = zone.bounds
    if len(sh.lines):
        L = sh.lines
        ok = np.array([sh.role[k] not in NO and not sh.dash[k] for k in sh.ls], bool) & ~sh.dimline & (np.minimum(L[:, 0], L[:, 2]) < x1) & (np.maximum(L[:, 0], L[:, 2]) > x0) & (np.minimum(L[:, 1], L[:, 3]) < y1) & (np.maximum(L[:, 1], L[:, 3]) > y0)
        G = [g for g in shapely.linestrings(L[ok][:, :4].reshape(-1, 2, 2)) if g.intersects(zone)] if ok.any() else []
    for (x, y, r, a0, a1), k in zip(sh.arcs, sh.as_):
        if r < .65 and x0 - r < x < x1 + r and y0 - r < y < y1 + r and sh.role[k] not in NO:
            t = np.radians(np.linspace(a0, a1, max(3, int(abs(a1 - a0) / 9) + 2)))
            g = LineString(np.stack([x + r * np.cos(t), y + r * np.sin(t)], 1))
            if g.intersects(zone):
                C.append(g)
    return G, C


def bowls(G, C):
    """-> (closed outlines that are mostly curved, all closed outlines)"""
    if not C:
        return [], []
    # fitted arcs of an oval meet only nearly: join the ends
    ends = np.array([p for g in C + [g for g in G if g.length < .8] for p in (g.coords[0][:2], g.coords[-1][:2])])
    pairs = cKDTree(ends).query_pairs(.016, output_type="ndarray")
    J = [LineString([ends[i], ends[j]]) for i, j in pairs[:4000] if i // 2 != j // 2 and math.dist(ends[i], ends[j]) > 1e-9]      # however short: the grid may round them apart
    U = shapely.unary_union(G + C + J, grid_size=.003)
    F = [Polygon(p.exterior) for p in polygonize(getattr(U, "geoms", [U])) if p.area > .004]
    A = unary_union(C).buffer(.006)
    out = []
    for p in sorted(F, key=lambda p: -p.area):
        w = sorted(oriented_size(p))
        if .2 < w[0] and w[1] < .72 and p.exterior.intersection(A).length > .4 * p.exterior.length and p.area > .6 * w[0] * w[1] and not any(q.contains(p.centroid) for q in out):
            out.append(p)
    return out, F


def oriented_size(p):
    c = np.asarray(p.minimum_rotated_rectangle.exterior.coords)[:3] if p.area else np.zeros((3, 2))
    return math.dist(c[0], c[1]), math.dist(c[1], c[2])


def backs(s):
    """edges of walls, low boards and the outline as [(a, b)] with the room on the left"""
    W = unary_union([s.wall_poly(w) for w in s.walls] + [Polygon(rect(*low(b)[:3])) for b in s.boards] + [s.W])
    E = []
    for p in polys(W):
        for r in (p.exterior, *p.interiors):
            c = np.asarray(r.coords)[:, :2]
            c = c if (r.is_ccw) == (r is p.exterior) else c[::-1]
            e = []
            for a, b in zip(c[1:][::-1], c[:-1][::-1]):            # a straight face in several pieces is one
                if e and abs(unit(b - a) @ left(unit(e[-1][1] - e[-1][0]))) < .02 and unit(b - a) @ (e[-1][1] - e[-1][0]) > 0 or e and math.dist(a, b) < .012:
                    e[-1] = (e[-1][0], b)
                else:
                    e.append((a, b))
            E += [(a, b) for a, b in e if math.dist(a, b) > .25]
    return E


def low(b):
    if "deg" in b:
        fr, v = Frame(b["deg"]), (b["v0"] + b["v1"]) / 2
        a, c = fr.back([[b["u0"], v], [b["u1"], v]])
        return a, c, b["v1"] - b["v0"]
    return b["a"], b["b"], b["t"]


class Wall:
    """a frame at a wall: u along it, v away from it into the room"""

    def __init__(s, a, b):
        s.a, s.u, s.L = np.asarray(a, float), unit(np.asarray(b, float) - a), math.dist(a, b)
        s.n = left(s.u)

    def box(s, g):
        q = np.asarray(getattr(g, "exterior", g).coords)[:, :2] - s.a
        return (q @ s.u).min(), (q @ s.u).max(), (q @ s.n).min(), (q @ s.n).max()

    def at(s, u, v):
        return s.a + s.u * u + s.n * v


def find(s):
    """fixtures drawn on the sheet -> [dict(id, p, back, wd, room = number of the area)]"""
    E = [Wall(a, b) for a, b in backs(s)]
    if not E or not len(s.regions):
        return []
    T = STRtree([LineString([w.a, w.a + w.u * w.L]) for w in E])
    out = []
    for i, r in enumerate(s.regions):
        k = r["kind"] or ""
        if k in ("lift", "stairs", "shaft") or r.get("open"):
            continue
        zone = r["poly"].buffer(.04)
        G, C = curves(s, zone)
        B, F = bowls(G, C)
        done = []
        for b in B:
            if not zone.contains(b.buffer(-.02)):
                continue
            c = b.centroid
            near = []
            for j in T.query(b.buffer(.5)):
                w = E[int(j)]
                u0, u1, v0, v1 = w.box(b)
                if -.03 < v0 < .42 and u0 > -.1 and u1 < w.L + .1:
                    near.append((v0, int(j)))
            if not near:
                continue
            o = max((item(E[j], b, F, k) for _, j in sorted(near)[:9]), key=lambda q: q["good"] + .02 * (q["id"] is not None and q["wd"][0] > q["wd"][1]), default=None)
            if o and o["good"] > (.3 if k in WET else .6):
                done.append({**o, "room": i})
        # several bowls in one counter share it
        for o in done:
            same = [q for q in done if q.get("top") is not None and o.get("top") is not None and q["top"].equals(o["top"])]
            if len(same) > 1:
                w, (u0, u1, v0, v1) = o["wall"], o["wall"].box(o["top"])
                us = sorted(float((q["mid"] - w.a) @ w.u) for q in same)
                e = [u0] + [(a + b) / 2 for a, b in zip(us[:-1], us[1:])] + [u1]
                x = us.index(float((o["mid"] - w.a) @ w.u))
                o["wd"], o["p"] = (e[x + 1] - e[x], v1 - max(0, v0)), w.at((e[x] + e[x + 1]) / 2, (v1 + max(0, v0)) / 2)
        if k in WET or any(o["id"] == "wc_pan" for o in done):
            out += done
        else:
            out += kitchen(s, i, r, G, F, done, E, T)
    return out


def item(w, b, F, kind):
    """what a curved outline in front of a wall is"""
    u0, u1, v0, v1 = w.box(b)
    um, d = (u0 + u1) / 2, dict(wall=w, back=-w.n, mid=np.asarray(b.centroid.coords[0]))
    # a top with the bowl in it
    top = [f for f in F if f.area > 1.25 * b.area and f.buffer(.004).contains(b)]
    top = min(top, key=lambda f: f.area, default=None)
    if top is not None:
        x0, x1, y0, y1 = w.box(top)
        if -.03 < y0 < .05 and .28 < y1 < .75 and .34 < x1 - x0 < 6 and top.area > .85 * (x1 - x0) * (y1 - y0):
            n = "basin_acc" if kind == "wc_acc" and x1 - x0 < .85 else "basin_counter"
            return dict(d, id=n, p=w.at((x0 + x1) / 2, (max(0, y0) + y1) / 2), wd=(x1 - x0, y1 - max(0, y0)), top=top, good=.95)
    # a cistern behind it
    for f in F:
        x0, x1, y0, y1 = w.box(f)
        if -.03 < y0 < .06 and .07 < y1 - y0 < .28 and .26 < x1 - x0 < .62 and abs((x0 + x1) / 2 - um) < .06 and -.08 < v0 - y1 < .07 and f.area > .8 * (x1 - x0) * (y1 - y0):
            return dict(d, id="wc_pan", p=w.at(um, (max(0, y0) + v1) / 2), wd=(max(x1 - x0, u1 - u0), v1 - max(0, y0)), good=1.0)
    W, D = u1 - u0, v1 - v0
    if (v0 < .12 or kind in WET) and .4 < v1 < .8 and .28 < W < .45 and D > max(.33, (1.1 if v0 < .12 else .9) * W):
        return dict(d, id="wc_pan", p=w.at(um, v1 / 2), wd=(W, v1), good=.5)
    if v0 < .06 and .2 < v1 < .45 and .24 < W < .45:
        return dict(d, id="urinal" if kind in ("wc_m", "wc") and W < 1.25 * D else "basin_counter", p=w.at(um, v1 / 2), wd=(W, v1), good=.45)
    if v0 < .15 and .3 < W < .75 and .25 < D < .55 and W > 1.1 * D:
        return dict(d, id="basin_acc" if kind == "wc_acc" else "basin_counter", p=w.at(um, v1 / 2), wd=(max(W, .5), v1), good=.4)
    return dict(d, id=None, good=0)


def kitchen(s, i, r, G, F, sinks, E, T):
    """a counter: a line along a wall in front of a sink or a hob (four rings in a square)"""
    P = []
    for p in sorted(F, key=lambda p: -p.area):
        w = oriented_size(p)
        if .08 < min(w) and max(w) < .3 and min(w) > .85 * max(w) and p.area < .9 * w[0] * w[1] and not any(math.dist(q, p.centroid.coords[0]) < .03 for q in P):
            P.append(p.centroid.coords[0])
    P = np.array(P).reshape(-1, 2)
    marks = [o["mid"] for o in sinks if o["id"] == "basin_counter"]
    if 4 <= len(P) < 400:
        for a in range(len(P)):
            d = np.linalg.norm(P - P[a], axis=1)
            k = np.flatnonzero((d > .15) & (d < .5))
            for b in k:
                for c in k:
                    if c > b and abs((P[b] - P[a]) @ (P[c] - P[a])) < .15 * d[b] * d[c] and np.linalg.norm(P - (P[b] + P[c] - P[a]), axis=1).min() < .04:
                        m = (P[b] + P[c]) / 2
                        if not any(math.dist(m, q) < .15 for q in marks):
                            marks.append(m)
    tops = []
    L = [np.asarray(g.coords)[:, :2] for g in G if g.length > .9]
    for m in marks:
        if any(Polygon(rect(*t["line"], .02)).buffer(.7).contains(Point(m)) for t in tops):
            continue
        best = None
        for j in T.query(Point(m).buffer(.6)):
            w = E[int(j)]
            u, v = (m - w.a) @ w.u, (m - w.a) @ w.n
            if not (-.2 < u < w.L + .2 and .05 < v < .6):
                continue
            for q in L:
                x, y = (q - w.a) @ w.u, (q - w.a) @ w.n
                if abs(y[0] - y[1]) < .01 and .5 < y[0] < .75 and y[0] > v and x.min() - .1 < u < x.max() + .1 and (best is None or x.max() - x.min() > best[0]):
                    best = (x.max() - x.min(), w, x.min(), x.max(), y[0])
        if best:
            n, w, x0, x1, y = best
            tops.append(dict(id="kitchen_counter", p=w.at((x0 + x1) / 2, y / 2), wd=(x1 - x0, y), back=-w.n, room=i, line=(w.at(x0, y / 2), w.at(x1, y / 2)), good=.8))
    if tops:
        X = np.array([g.coords for g in G if g.length > .3]).reshape(-1, 4)
        for b in shafts.crosses(X, .5, .85) if len(X) else []:
            c = np.asarray(b["poly"].centroid.coords[0])
            near = [(w.box(b["poly"])[2], int(j)) for j in T.query(b["poly"].buffer(.1)) for w in [E[int(j)]] if -.05 < w.box(b["poly"])[2] < .1]
            if near and min(LineString(t["line"]).distance(Point(c)) for t in tops) < 1.6:
                w = E[min(near)[1]]
                u0, u1, v0, v1 = w.box(b["poly"])
                tops.append(dict(id="fridge", p=c, wd=(u1 - u0, v1 - v0), back=-w.n, room=i, line=(c, c + w.u * .01), good=.7))
    return tops


# ------------------------------------------------------------------------------------------------------ by rule
def cells(s, r):
    """WC cubicles of a room: [(polygon, door)], and what is left of the room"""
    if not s.boards:
        return [], r["poly"]
    B = unary_union([Polygon(rect(*low(b)[:2], max(.03, low(b)[2]) + .02, .02)) for b in s.boards])
    P = polys(r["poly"].difference(B), .3)
    out, rest = [], []
    for p in P:
        d = next((d for d in s.D if d.get("cubicle") and p.buffer(.12).contains(Point(mid(d)))), None)
        (out if d is not None and .7 < p.area < 3.6 else rest).append((p, d))
    return out, max((p for p, _ in rest), key=lambda p: p.area, default=EMPTY)


def mid(d):
    return Frame(d["deg"]).back([[(d["ua"] + d["ub"]) / 2, (d["v0"] + d["v1"]) / 2]])[0]


def sides(p):
    """walls of an area: straight edges with the area on their left"""
    c = np.asarray(p.simplify(.02).exterior.coords)[:, :2]
    c = c if p.exterior.is_ccw else c[::-1]
    return [Wall(a, b) for a, b in zip(c[:-1], c[1:]) if math.dist(a, b) > .3]


def by_rule(s, have):
    """rooms that are WCs and show no pan: one in each cubicle, else one at the wall farthest from the door; basins at a free wall"""
    out = []
    for i, r in enumerate(s.regions):
        if r["kind"] not in WET or r.get("open"):
            continue
        H = [o for o in have if o["room"] == i]
        doors = [mid(d) for d in s.D if not d.get("cubicle") and i in (d.get("joins") or ())]
        C, rest = cells(s, r)
        blocked = [Point(d).buffer(.95) for d in doors]
        if not any(o["id"] == "wc_pan" for o in H):
            places = [(p, [mid(d)]) for p, d in C] or [(r["poly"], doors)]
            for p, D in places:
                S = [w for w in sides(p) if w.L > .7]
                if not S:
                    continue
                away = lambda w: min([abs((d - w.a) @ w.n) for d in D] + [9]) - .2 * w.L * (len(C) < 1)
                w = max(S, key=away)
                n = 1
                for k in range(n):
                    u = w.L / 2 if C or w.L < 1.3 else min(w.L - .45, .45) if not D or abs((D[0] - w.a) @ w.u) > w.L / 2 else max(.45, w.L - .45)
                    out.append(dict(id="wc_pan", p=w.at(u, .28), wd=(.37, .56), back=-w.n, room=i, good=.3, assumed=True))
                    blocked.append(Point(w.at(u, .3)).buffer(.5))
        if not any(o["id"].startswith("basin") for o in H) and not rest.is_empty:
            wd = (.55, .45) if r["kind"] == "wc_acc" else (.8, .44) if rest.area > 3 else (.5, .4)
            best = None
            for w in sides(rest):
                for u in np.arange(wd[0] / 2 + .03, w.L - wd[0] / 2 - .02, .1):
                    g = Polygon([w.at(u - wd[0] / 2, .01), w.at(u + wd[0] / 2, .01), w.at(u + wd[0] / 2, wd[1] + .5), w.at(u - wd[0] / 2, wd[1] + .5)])
                    if rest.buffer(.02).contains(g) and not any(g.intersects(b) for b in blocked):
                        q = (w.L, -u)
                        if best is None or q > best[0]:
                            best = (q, w, u)
            if best:
                _, w, u = best
                n = min(max(1, round(.6 * max(1, len(C)))), max(1, int((w.L - u + wd[0] / 2) / wd[0])))
                out += [dict(id="basin_acc" if r["kind"] == "wc_acc" else "basin_counter", p=w.at(u + k * wd[0], wd[1] / 2 + .01), wd=wd, back=-w.n, room=i, good=.3, assumed=True) for k in range(n)]
    return out


def extras(s, items):
    """what belongs to a fixture though no plan draws it: a mirror over each basin, grab bars beside the pan of an accessible WC"""
    out = []
    for o in items:
        k = s.regions[o["room"]]["kind"]
        if o["id"] == "basin_counter" and k in WET:
            d = o["wd"][1] / 2
            out.append(dict(id="mirror_wall", p=o["p"] + o["back"] * (d - .015), wd=(o["wd"][0], .03), back=o["back"], room=o["room"], good=.5, assumed=True))
        if o["id"] == "wc_pan" and k == "wc_acc":
            out.append(dict(id="grab_bars", p=o["p"], wd=(.76, .64), back=o["back"], room=o["room"], good=.6, assumed=True))
    return out


def all_of(s):
    a = find(s)
    a += by_rule(s, a)
    return a + extras(s, a)
