"""floor - one sheet of a storey -> its elements in metres of the sheet: walls, openings, outline, rooms, parts.

The order of the steps is the order of the methods; each leaves its results in attributes, `look.py` can draw every one of them."""
import math
import re
import time

import numpy as np
import shapely
from shapely import STRtree
from shapely.geometry import LineString, Point, Polygon, box
from shapely.geometry.polygon import orient
from shapely.ops import unary_union

import geom
import glass
import lists
import mass
import openings
import shafts
import walls
import words
from sheet import luma
from geom import EMPTY, Frame, angle180, ccw, closed, group, join, left, length, mitre, multi, opened, oriented, polys, rect, unit, width
from strips import body

DOT = (.20, .34)                 # a mullion: at most this wide and long
SOLID_COLUMN = 4.6               # longer than this times its width: a wall, not a column


def level_edges(p, jog=.025):
    """steps of the outline smaller than `jog` are drawing noise: the shorter edge moves onto the line of the longer one.
    So are teeth: one line, a few corners within 6 cm of it, the same line again"""
    c = [np.array(q) for q in ccw(p, 6, .003)]
    for k in (4, 3, 2) * 20:                                        # corners of the tooth
        n = len(c)
        for i in range(n if n - k >= 3 else 0):
            a, T, e = c[i - 1], [c[(i + j) % n] for j in range(k)], c[(i + k) % n]
            if min(math.dist(a, T[0]), math.dist(T[-1], e)) < .2 or math.dist(a, e) < 1:
                continue
            u = unit(e - a)
            off = [abs(u[0] * (q - a)[1] - u[1] * (q - a)[0]) for q in T]
            if max(off) < .06 and max(off[0], off[-1]) < .003 + 1e-3 * math.dist(a, e) and sum(math.dist(p, q) for p, q in zip(T, T[1:])) < .4 and unit(T[0] - a) @ unit(e - T[-1]) > .9998:
                gone = {(i + j) % n for j in range(k)}
                c = [q for j, q in enumerate(c) if j not in gone]
                break
    for _ in range(60):
        n = len(c)
        for i in range(n):
            a, b, q, d = c[i - 1], c[i], c[(i + 1) % n], c[(i + 2) % n]
            s = math.dist(b, q)
            if n < 6 or s > jog or min(math.dist(a, b), math.dist(q, d)) < 1e-6:
                continue
            u, w = unit(b - a), unit(d - q)
            if u @ w < .9998:
                continue
            if math.dist(a, b) >= math.dist(q, d):                  # b..q is the step: the edge after it goes onto the line before it
                e = c[(i + 3) % n]
                x = cross_at(a, u, d, unit(e - d)) if abs(unit(e - d) @ u) < .98 else d
                c[(i + 2) % n] = x
            else:
                e = c[i - 2]
                x = cross_at(d, w, a, unit(a - e)) if abs(unit(a - e) @ w) < .98 else a
                c[i - 1] = x
            for k in sorted((i, (i + 1) % n), reverse=True):
                c.pop(k)
            break
        else:
            break
    g = Polygon(c)
    return g if g.is_valid and abs(g.area - p.area) < .02 * p.area else p


def cross_at(p, u, q, w):
    """where the lines p + s u and q + t w meet"""
    d = u[0] * w[1] - u[1] * w[0]
    return p + u * ((q - p)[0] * w[1] - (q - p)[1] * w[0]) / d


class Floor:
    def __init__(s, sheet):
        s.sh, s.asks, s.time, s.outline, s.within = sheet, [], {}, None, None
        s.ramps = []                                              # [(name, place, strip or None)]
        s.marks = {}                                              # sizes of doors and windows from the lists of the set (lists.py)
        s.upper = False                                           # a storey above the entrance: nobody walks out of it without a balcony
        s.edit = dict(add=[], drop=[], no_door=[], door=[], no_stair=[], no_lift=[], windows=[], lifts=[], flights=[], columns=[])      # corrections (correct.py); the last three: what other storeys show here (floors.through)

    def step(s, name):
        t = time.time()
        getattr(s, name)()
        s.time[name] = round(time.time() - t, 2)

    def run(s, upto=None, under=None):
        """under: this sheet shows the roof over that outline (metres of this sheet)"""
        geom.HOUSE[:] = s.sh.house
        if under is not None:
            import roof
            return roof.recognise(s, under)
        for n in ("material", "doors", "glazing", "outside", "parts", "outer", "cubicles", "merge", "rooms", "facade"):
            s.step(n)
            if n == upto:
                break
        return s

    def ask(s, what, at=None, assumed=None, sure=.5, answer="", weight=1.0):
        s.asks.append(dict(what=what, at=None if at is None else [round(float(v), 2) for v in at], assumed=assumed, sure=sure, answer=answer, weight=weight))

    # ------------------------------------------------------------------------------------------------ 1 material
    def untag(s):
        """the hexagon or capsule around a mark of the lists is no line of the building"""
        from shapely import linestrings
        from shapely.ops import polygonize
        L = s.sh.lines
        mid = (L[:, :2] + L[:, 2:]) / 2 if len(L) else L
        for t in s.sh.texts if s.marks else ():
            if lists.mark(t["s"]) not in s.marks:
                continue
            k = np.flatnonzero(np.hypot(*(mid - t["at"]).T) < 4 * t["h"])
            k = k[length(L[k]) < 6 * t["h"]]
            for g in polygonize(unary_union(linestrings(L[k].reshape(-1, 2, 2)))) if len(k) > 2 else ():
                if g.contains(Point(t["at"])) and g.area < 40 * t["h"] ** 2:
                    rim = g.exterior.buffer(.004)
                    s.sh.dimline[[i for i in k if rim.contains(LineString([L[i, :2], L[i, 2:]]))]] = True

    def find_ramps(s, M):
        """a ramp for cars: its name between two long parallel lines or walls -> s.ramps [(name, place, strip or None)]"""
        edges = [np.hstack([c[:-1], c[1:]]) for p in polys(M) for r in (p.exterior, *p.interiors) for c in [np.asarray(r.coords)[:, :2]]]
        E = np.vstack([s.sh.lines, *edges]) if edges else s.sh.lines
        for t in s.sh.texts:
            if not words.RAMP.search(words.plain(t["s"])) or len(t["s"]) > 24:
                continue
            strip = None
            for deg in (t["rot"] % 180, (t["rot"] + 90) % 180):
                fr = Frame(deg)
                (u, v), a, b = fr.to(t["at"]), fr.to(E[:, :2]), fr.to(E[:, 2:])
                m = np.abs(a[:, 1] - b[:, 1]) < .02 * np.abs(a[:, 0] - b[:, 0])
                low, high = [], []
                for q in np.unique(np.round((a[m, 1] + b[m, 1]) / 2, 1)):      # an edge can be broken where the ramp is cut
                    on = m & (np.abs((a[:, 1] + b[:, 1]) / 2 - q) < .08)
                    run = next((r for r in join(np.sort(np.stack([a[on, 0], b[on, 0]], 1), 1).tolist(), .6) if r[0] - .5 < u < r[1] + .5 and r[1] - r[0] > 4), None) if abs(q - v) < 8 else None
                    if run:
                        (low if q < v else high).append((q, *run))
                pairs = [(h[0] - l[0], l, h) for l in low for h in high if 2.2 < h[0] - l[0] < 8]      # (the arrow runs along the middle)
                if pairs:
                    _, l, h = min(pairs)
                    strip = fr.box(max(l[1], h[1]), min(l[2], h[2]), l[0], h[0])
                    break
            s.ramps.append((t["s"], t["at"], strip))

    def off_ramps(s, M):
        """arrow, break line and free edges of a ramp are no walls, partitions or glass: they are set aside like dimensions"""
        s.find_ramps(M)
        L = s.sh.lines
        for _, _, q in s.ramps:
            if q is None:
                continue
            a, b, mid, wide = L[:, :2], L[:, 2:], shapely.points((L[:, :2] + L[:, 2:]) / 2), mitre(q, .35)      # with the parapet along its edge
            on = shapely.contains_xy(wide, a) & shapely.contains_xy(wide, b) & (length(L) > .8)
            s.sh.dimline |= on & (shapely.contains(mitre(q, -.05), mid) | (shapely.distance(mid, M) > .05 if M.area > 1 else False))      # what lies at a filled wall is its face

    def usable(s):
        """the lines that may be part of the building: no dimensions, axes, texts, tiles, furniture"""
        sh = s.sh
        no = ("dim", "grid", "frame", "text", "furniture", "site", "sanitary", "hatch", "tiles")
        use = np.array([sh.role[k] not in no and not sh.dash[k] for k in sh.ls], bool) & ~sh.dimline if len(sh.lines) else np.zeros(0, bool)
        E = sh.lines[use]
        return np.vstack([E, [e for e, _ in sh.more_lines]]) if sh.more_lines else E

    def small_shapes(s, M):
        """mullions are often small shapes of a colour of their own"""
        out = []
        if M.is_empty:
            return out
        far = mitre(box(*M.bounds), 1.0)
        for f in s.sh.fills:
            if .0015 < f["poly"].area < .06 and s.sh.role[f["style"]] not in mass.NOT_WALL - {"window"} and luma(s.sh.styles[f["style"]].get("fill")) < .8 and not f.get("hatch") and far.contains(f["poly"]):
                L, w, deg, c = oriented(f["poly"])
                if L <= DOT[1] and .02 < w <= DOT[0] and f["poly"].area > .8 * L * w and M.intersection(f["poly"]).area < .5 * f["poly"].area:
                    out.append(f["poly"])
        return out

    def material(s):
        s.untag()
        M, s.rows = mass.of_fills(s.sh)
        s.off_ramps(M)
        U = s.usable()
        s.how = "fills"
        if sum(r["run"] for r in s.rows if r.get("use")) < 25:       # no filled walls (or only a few): the space between two lines
            skip = [f["poly"].buffer(.03) for f in shafts.flights(U)] + [b["poly"].buffer(.02) for b in shafts.crosses(U)]
            N, notes = mass.of_lines(s.sh, M, skip=unary_union(skip) if skip else None)
            if N.area > M.area:
                M, s.how = N, "lines"
                s.rows += notes
        s.white, s.thin = EMPTY, []
        if s.how == "fills" and not M.is_empty:                   # partitions that are left white between their two lines, glass and boards
            X = shafts.crosses(U)
            cars = [shafts.shell(U, b) for b in X if min(b["size"]) >= .95 and max(b["size"]) >= 1.2]
            steps = [f["poly"] for f in s.all_steps(U)]
            skip = [mitre(f, .35) for f in steps] + [b["poly"].buffer(.02) for b in X]
            C = mass.cluster(M)
            small = s.small_shapes(C)
            free = lambda b, far=2.5: any(Frame(b["deg"]).box(b["u0"], b["u1"], *v).intersection(C).area < .02 for v in ((b["v0"] - far, b["v0"] - .06), (b["v1"] + .06, b["v1"] + far)))
            # posts drawn as boxes are found inside as well: a front only with nothing of the building outside
            # several lines between the two ends of a thick wall are a window, also in a yard or beside another wing
            ends = lambda b: [Frame(b["deg"]).box(*u, b["v0"], b["v1"]) for u in ((b["u0"] - .07, b["u0"] - .02), (b["u1"] + .02, b["u1"] + .07))]
            full = unary_union([Polygon(p.exterior) for p in polys(C.buffer(1.3, join_style=2).buffer(-1.3, join_style=2))])      # the house with its openings closed
            airy = lambda b: any(Frame(b["deg"]).box(b["u0"], b["u1"], *v).intersection(full).area < .05 * (b["u1"] - b["u0"]) for v in ((b["v0"] - .7, b["v0"] - .2), (b["v1"] + .2, b["v1"] + .7)))
            long_ = lambda b: [c["v"] for c in b["chains"] if c["u1"] - c["u0"] > .85 * (b["u1"] - b["u0"])]
            inset = lambda b: b["n"] >= 3 and .15 < b["v1"] - b["v0"] < .6 and b["u1"] - b["u0"] < 4 and any(min(long_(b)) + .04 < v < max(long_(b)) - .04 for v in long_(b)) and all(g.intersection(C).area > .75 * g.area for g in ends(b)) and airy(b)
            held = lambda edge=False: [mitre(s.band_box(b), .02) for b in s.fronts(U, C, small)[1]
                                       if inset(b) or b["strong"] and (free(b, 99) if b.get("boxes") else len(b["st"]) >= 4 and b["u1"] - b["u0"] > 3 and (not edge or free(b, 99)))]
            s.white, s.thin = mass.light(s.sh, C, walls.pieces(C)[0], unary_union(skip) if skip else None, small, look=held, cars=cars, steps=steps)
            s.between(U, M, [b for b in s.fronts(U, C, small)[1] if not free(b, 99)])
            M = closed(unary_union([M, s.white, *(body(t) for t in s.thin)]), .002)
        if s.how == "lines" and not M.is_empty:                   # glass partitions and boards: two lines too close to each other for a wall
            skip = [mitre(f["poly"], .35) for f in s.all_steps(U)] + [b["poly"].buffer(.02) for b in shafts.crosses(U)]
            C = mass.cluster(M)
            held = [mitre(s.band_box(b), .08) for b in s.fronts(U, C, [])[1] if b["strong"]]
            white, s.thin = mass.light(s.sh, C, walls.pieces(C)[0], unary_union(skip) if skip else None, [], held)
            tips = [Point(x + r * math.cos(math.radians(a)) * k, y + r * math.sin(math.radians(a)) * k) for x, y, r, a0, a1 in s.sh.arcs if .4 < r < 1.5 and 50 < a1 - a0 < 130 for a, k in ((a0, 1), (a1, 1), (a0, 0))]
            tips = STRtree(tips) if tips else None                # a short bit counts beside a door
            s.white = multi([p for p in polys(white) if width(p) < .085 and (p.length > 1.2 or p.length > .3 and tips is not None and len(tips.query(p.buffer(.2), "intersects")))])
            M = closed(unary_union([M, s.white, *(body(t) for t in s.thin)]), .002)
        M = multi([p for p in polys(M) if not mass.sign(p)])      # arrowheads and the black quarters of a level mark
        s.all = M
        s.M = mass.cluster(M) if s.within is None else multi([p for p in polys(M) if p.intersection(s.within).area > .5 * p.area])       # a roof can carry several head houses far apart
        s.drawn_columns = mass.columns(s.sh, s.rows, s.M)
        for p in s.edit["columns"]:
            if not any(q.intersection(p).area > .3 * p.area for q in s.drawn_columns):
                s.drawn_columns.append(p)
                s.M = multi([unary_union([s.M, p])])
        if s.edit["drop"]:
            gone = unary_union([mitre(Polygon(c), .004) for c in s.edit["drop"]])
            s.M = multi([p for p in polys(s.M.difference(gone)) if p.area > .002])
            s.drawn_columns = [p for p in s.drawn_columns if p.intersection(gone).area < .5 * p.area]
            s.all = s.all.difference(gone)
        if s.edit["add"]:
            s.M = multi([unary_union([s.M, *(rect(w["a"], w["b"], w["t"]) for w in s.edit["add"])])])
        for q in s.edit["door"]:                                    # a door in a closed wall: the wall is opened there
            s.M = multi([s.M.difference(s.user_gap(q))])
        s.dots, s.columns, keep = s.small_shapes(s.M), [], []
        C = unary_union(s.drawn_columns) if s.drawn_columns else EMPTY
        s.columns += [p for p in s.drawn_columns]
        for p in polys(s.M):
            if p.area < 4e-4 or C.intersection(p).area > .97 * p.area:
                continue
            L, w, deg, c = oriented(p)
            full = p.area / max(1e-9, L * w)
            if L <= DOT[1] and w <= DOT[0]:
                s.dots.append(p)
            elif L < SOLID_COLUMN * w and L < 2.6 and w > .14 and (full > .93 or full > .74 and abs(L - w) < .04 * L and mass.disc(p)):
                s.columns.append(p)
            else:
                keep.append(p)
        s.W = multi(keep)
        more = s.into_columns(C) if s.drawn_columns else []
        if more:
            s.W = multi([unary_union([s.W, *more])])
        s.S, s.rest = walls.pieces(s.W)
        if s.drawn_columns:                                    # walls run on through columns; what is only column is no wall
            fat = C.buffer(.01, join_style=2)
            own = lambda q: Frame(q["deg"]).box(q["f0"], q["f1"], q["v0"], q["v1"])
            s.S = [q for q in s.S if fat.intersection(own(q)).area < .6 * (q["f1"] - q["f0"]) * q["t"] or q["t"] > .08 and opened(own(q).difference(fat), .35 * q["t"]).area > .25 * q["t"]]      # (a stub of 25 cm beside it is one)
            s.rest = [r for q in s.rest for r in polys(opened(q.difference(fat), .01)) if r.area > .002]
            full = lambda q, more=0: Frame(q["deg"]).box(q["f0"] - more, q["f1"] + more, q["v0"], q["v1"])
            thin_ = [q for q in s.S if q["t"] < .08]           # the bit of a wall that is left beside a column
            s.S = [q for q in s.S if q["t"] >= .08 or not any(abs(o["deg"] - q["deg"]) < .01 and o["t"] > 2 * q["t"] and abs(o["v0"] + o["v1"] - q["v0"] - q["v1"]) > .5 * o["t"] and full(o, 1.3).intersection(full(q)).area > .7 * full(q).area for o in s.S)] if thin_ else s.S
        s.tree = None

    def between(s, E, M, bands):
        """glass partitions with posts and doors that `light` does not see: their panes are too thin; bands: fronts with the building on both sides"""
        have = unary_union([M, s.white, *(body(t) for t in s.thin)])
        s.thin += [t for t in s.inner_glass(E, [b for b in bands if b["strong"] and b.get("boxes")]) if have.intersection(body(t)).area < .3 * body(t).area]
        s.thin += s.glass_doors(E, unary_union([have, *(body(t) for t in s.thin)]))

    def inner_glass(s, E, bands):
        """glass partitions with little boxes as posts are as thick as these; the pieces beyond a door are too short for a front of their own, but they stand in the same line"""
        out = []
        for b in bands:
            fr = Frame(b["deg"])
            A, B = fr.to(E[:, :2]), fr.to(E[:, 2:])
            on = np.zeros(len(E), bool)
            for c in b["chains"]:
                on |= (np.abs(A[:, 1] - c["v"]) < .004) & (np.abs(B[:, 1] - c["v"]) < .004)
            iv = join(np.sort(np.stack([A[on, 0], B[on, 0]], 1), 1).tolist(), .12)
            mid = (b["u0"] + b["u1"]) / 2
            k = next((i for i, (x, y) in enumerate(iv) if x - .1 < mid < y + .1), None)
            if k is None:
                continue
            i = j = k
            while i > 0 and iv[i][0] - iv[i - 1][1] < 1.7:
                i -= 1
            while j + 1 < len(iv) and iv[j + 1][0] - iv[j][1] < 1.7:
                j += 1
            out += [dict(deg=b["deg"], u0=x, u1=y, f0=x, f1=y, v0=b["v0"], v1=b["v1"], pen=None) for x, y in iv[i:j + 1] if y - x > .1]
        return out

    def glass_doors(s, E, M):
        """a swing with two thin lines going on from its jambs: a door in a glass partition whose pieces are too short for a front of their own"""
        out, way, n = [], angle180(E) if len(E) else np.zeros(0), length(E)
        for x, y, r, a0, a1 in s.sh.arcs:
            if not .74 < r < 1.35 or not 60 < a1 - a0 < 120:
                continue
            for a in (a0, a1):
                fr = Frame(a % 180)                                  # the lines tell the direction better than the arc
                A, B = fr.to(E[:, :2]) - fr.to([x, y]), fr.to(E[:, 2:]) - fr.to([x, y])
                k = np.flatnonzero((np.abs((way - a + 90) % 180 - 90) < .5) & (np.abs(A[:, 1]) < .1) & (np.abs(B[:, 1]) < .1) & (np.minimum(np.abs(A[:, 0]), np.abs(B[:, 0])) < 1.6) & (n > .3))
                if not len(k):
                    continue
                fr = Frame(float(way[k[n[k].argmax()]]))
                o, q = fr.to([[x, y], [x + r * math.cos(math.radians(a)), y + r * math.sin(math.radians(a))]])
                lo, hi, v = min(o[0], q[0]), max(o[0], q[0]), o[1]
                A, B = fr.to(E[:, :2]) - [0, v], fr.to(E[:, 2:]) - [0, v]
                on = (np.abs(A[:, 1]) < .07) & (np.abs(B[:, 1]) < .07) & (np.abs(A[:, 1] - B[:, 1]) < .004)
                U = np.sort(np.stack([A[on, 0], B[on, 0]], 1), 1)
                V = (A[on, 1] + B[on, 1]) / 2
                side = []
                for out_ in (U[:, 1] < lo + .06, U[:, 0] > hi - .06):
                    left_ = out_ is not None and len(side) == 0
                    iv = join(U[out_].tolist(), .12)
                    e = (max(iv, key=lambda k: k[1]) if left_ else min(iv, key=lambda k: k[0])) if iv else None
                    if e and (lo - e[1] if left_ else e[0] - hi) < .2 and e[1] - e[0] > .25:
                        m = out_ & (U[:, 0] > e[0] - .01) & (U[:, 1] < e[1] + .01)
                        run = sorted({round(float(w), 3) for w, (p, z) in zip(V[m], U[m]) if z - p > .5 * (e[1] - e[0]) or z - p > .4})
                        if len(run) > 1 and .004 < run[-1] - run[0] < .06:          # the pane is a pair of lines, not one line of something else
                            side.append(dict(deg=fr.deg, u0=e[0], u1=e[1], f0=e[0], f1=e[1], v0=v + float(V[m].min()), v1=v + float(V[m].max()), pen=None))
                            continue
                    p = Point(fr.back([[lo - .06 if left_ else hi + .06, v]])[0])
                    side.append(True if M.distance(p) < .06 else None)
                G = [k for k in side if isinstance(k, dict)]
                along = lambda k: M.intersection(fr.box(k["u0"] + .1, k["u1"] - .1, k["v0"] - .06, k["v1"] + .06)).area / (k["u1"] - k["u0"] - .2) / (k["v1"] - k["v0"] + .12)
                if G and None not in side and all(along(k) < .15 for k in G):      # (two lines along the face of a wall are its skirting or a dimension)
                    out += G
        return out

    def into_columns(s, C):
        """a bit of wall between a window and a column is often no longer than it is thick: it goes on to the middle of the column, then it is a wall"""
        out, own = [], [p for p in polys(s.W) if p.distance(C) < .03]
        for p in own + [q for p in own if p.intersection(C).area > .02 for q in polys(opened(p.difference(C), .03))]:      # alone, or grown together with the column and the walls behind it
            L, w, deg, c = oriented(p)
            if L > 2 * w or not .08 < w < .62 or p.area < .8 * L * w:
                continue
            for q in s.drawn_columns:
                if p.distance(q) > .03:
                    continue
                d = np.array(q.centroid.coords[0]) - np.array(p.centroid.coords[0])
                fr = max((Frame(deg % 180), Frame((deg + 90) % 180)), key=lambda f: abs(d @ f.u))
                P, Q = (fr.to(np.asarray(g.exterior.coords)[:, :2]) for g in (p, q))
                (u0, v0), (u1, v1), m = P.min(0), P.max(0), (Q[:, 0].min() + Q[:, 0].max()) / 2
                if min(v1, Q[:, 1].max()) - max(v0, Q[:, 1].min()) > .6 * (v1 - v0) and v1 - v0 < .62:
                    out.append(fr.box(u1 - .01, m, v0, v1) if m > u1 else fr.box(m, u0 + .01, v0, v1))
        return out

    # ------------------------------------------------------------------------------------------------ 2 doors
    def leafline(s, l):
        """share of the open leaf that is drawn (a line or a thin box from the hinge to the open tip)"""
        E = s.sh.lines
        d = unit(l.q - l.c)
        fr = Frame(math.degrees(math.atan2(d[1], d[0])))
        o = fr.to(l.c)
        A, B = fr.to(E[:, :2]) - o, fr.to(E[:, 2:]) - o
        m = (np.abs(A[:, 1]) < .075) & (np.abs(B[:, 1]) < .075) & (np.abs(A[:, 1] - B[:, 1]) < .02)
        lo, hi = np.maximum(np.minimum(A[m, 0], B[m, 0]), 0), np.minimum(np.maximum(A[m, 0], B[m, 0]), l.r)
        ok = hi > lo
        c = sum(b - a for a, b in join(np.stack([lo[ok], hi[ok]], 1).tolist(), .01)) if ok.any() else 0
        if c < .5 * l.r:                                       # leaves are often filled boxes without a line
            ln = LineString([l.c, l.q]).buffer(.03)
            for f in s.sh.fills + s.sh.leaf_boxes:
                b = f["poly"].bounds
                if b[2] - b[0] < 2 and b[3] - b[1] < 2 and f["poly"].intersects(ln):
                    c = max(c, f["poly"].intersection(ln).area / .06)
        return min(1.0, c / l.r)

    def doors(s):
        L = openings.leaves(s.sh, s.M, s.S)
        good = []
        pen = lambda l: s.sh.as_[l.src]
        sure = {}
        for l in L:
            if l.cost < .3:
                sure[pen(l)] = sure.get(pen(l), 0) + 1
        for l in L:
            l.line = s.leafline(l)
            # a leaf that no wall holds (cubicles, doors in glass): as large as a door and drawn with the pen of the doors, or it is a chair
            alone = l.cost < 1.6 and l.line > .7 and 60 < l.sweep < 125 and l.r > .48 and (not sure or pen(l) in sure)
            if l.cost < .35 or l.cost < .8 and l.line > .5 and (l.r > .4 or pen(l) in sure) or alone:
                good.append(l)
        off = lambda p, r: any(math.dist(p, q) < r for q in s.edit["no_door"])
        good = [l for l in good if not off((l.c + l.p) / 2, .35 + .1 * l.r)]
        s.leaves = good
        s.D = openings.place(openings.doubles(good), s.M, s.S)
        for d in s.D:
            s.stub(d)
        s.D += [q for q in map(s.user_door, s.edit["door"]) if q]
        for d in s.D:
            a, b = d["leaves"]
            d["w"] = d["ub"] - d["ua"]
            d["sure"] = 1.0 if d.get("user") else round(max(.3, min(.99, 1 - .5 * d["cost"] - (0 if a.line > .6 else .15))), 2)
        s.D = [d for d in s.D if d["w"] > .2]

    def stub(s, d):
        """a gap wider than the leaf in it: where a line across the wall ends the opening, the rest is wall (a short bit without a filling)"""
        a, b = d["leaves"]
        if b is not None or a.r < .5 or d["v1"] - d["v0"] < .05:
            return
        fr = Frame(d["deg"])
        h = fr.to(a.c)[0]
        low = abs(h - d["ua"]) < abs(h - d["ub"])
        end, far = (h + a.r, d["ub"]) if low else (h - a.r, d["ua"])
        if not .1 < abs(far - end) < .8 or (far - end > 0) != low:
            return
        E = s.usable()
        E = E[np.abs(np.abs((angle180(E) - d["deg"]) % 180 - 90)) < 2] if len(E) else E
        A, B = fr.to(E[:, :2]), fr.to(E[:, 2:])
        k = 1 if low else -1
        x = (A[:, 0] + B[:, 0]) / 2
        m = ((x - end) * k > -.03) & ((x - end) * k < .1) & (np.minimum(np.maximum(A[:, 1], B[:, 1]), d["v1"]) - np.maximum(np.minimum(A[:, 1], B[:, 1]), d["v0"]) > .6 * (d["v1"] - d["v0"]))
        if not m.any():
            return
        x = float(x[m][np.argmin(np.abs(x[m] - end))])
        u0, u1 = sorted((x, far))
        g = fr.box(u0, u1, d["v0"], d["v1"])
        if u1 - u0 < .06 or s.M.intersection(g).area > .3 * g.area:
            return
        s.S.append(dict(deg=d["deg"], u0=u0, u1=u1, f0=u0, f1=u1, v0=d["v0"], v1=d["v1"], t=d["v1"] - d["v0"], own=u1 - u0, e0=0, e1=0))
        s.M, s.W = (multi([unary_union([q, g])]) for q in (s.M, s.W))
        d["ub" if low else "ua"] = x
        d["left"], d["right"] = s.beside(s.S, d)
        d["host"] = d["left"] if d["left"] is not None else d["right"]

    def host_line(s, p, reach=.6):
        """the wall material next to a point: (direction, v0, v1) of the nearest straight piece"""
        S = getattr(s, "S0", None) or s.S
        best = None
        for q in S:
            fr = Frame(q["deg"])
            u, v = fr.to(p)
            d = math.hypot(max(0, q["u0"] - u - .6, u - q["u1"] - .6), max(0, q["v0"] - v, v - q["v1"]))
            if d < reach and (best is None or d - .02 * q["own"] < best[0]):
                best = (d - .02 * min(2, q["own"]), q["deg"], q["v0"], q["v1"], u)
        return best and best[1:]

    def user_gap(s, q):
        if not hasattr(s, "S0"):
            s.S0 = walls.pieces(s.M)[0]
        h = s.host_line(q["at"])
        if not h:
            return EMPTY
        deg, v0, v1, u = h
        return Frame(deg).box(u - q["w"] / 2, u + q["w"] / 2, v0 - .01, v1 + .01)

    def user_door(s, q):
        """a door from corrections.json; hinge and swing are given as seen from the corridor and are settled when the rooms are known"""
        h = s.host_line(q["at"])
        if not h:
            s.ask("no wall for the door of corrections.json", q["at"], None, .1, weight=8)
            return None
        deg, v0, v1, u = h
        fr = Frame(deg)
        ua, ub = u - q["w"] / 2, u + q["w"] / 2
        two = q["kind"] == "double"
        c, p = fr.back([(ua, v0), (ub, v0)])
        r = q["w"] / (2 if two else 1)
        L = openings.Leaf(c, r, c + fr.u * r, c - fr.n * r, 0, 90, None)
        L.line, L.twin = 1.0, False
        T = None
        if two:
            T = openings.Leaf(p, r, p - fr.u * r, p - fr.n * r, 0, 90, None)
            T.line = 1.0
        d = dict(deg=deg, v0=v0, v1=v1, ua=ua, ub=ub, hv=v0, leaves=(L, T), jambs=(True, True), cost=0, user=q)
        d["left"], d["right"] = s.beside(s.S, d)
        d["host"] = d["left"] if d["left"] is not None else d["right"]
        return d

    def gap_box(s, d, more=.02, whole=False):
        """the box of an opening; whole: with the ends of wall that a column at the jamb hides"""
        a, b = (d.get("wa", d["ua"]), d.get("wb", d["ub"])) if whole else (d["ua"], d["ub"])
        return Frame(d["deg"]).box(a - more, b + more, d["v0"], d["v1"])

    # ------------------------------------------------------------------------------------------------ 3 thin lines that close the building
    def fronts(s, E, M, small, flights=()):
        """thin lines that run on over long distances and what bundles of them look like glass with mullions. -> (chains, bands, the judge)"""
        fat = M.buffer(.012)
        out = []
        for c in glass.chains(E):
            fr = Frame(c["deg"])
            ln = LineString(fr.back([(c["u0"], c["v"]), (c["u1"], c["v"])]))
            if ln.intersection(fat).length < .6 * ln.length and not any(f["poly"].buffer(.1).contains(ln) for f in flights):
                out.append(c)
        dots = np.array([p.centroid.coords[0] for p in small]).reshape(-1, 2)
        short, long = E[length(E) < .5], E[length(E) > .6]

        def judged(B):
            for b in B:
                b["st"], b["how"] = glass.stations(b, dots, short)
                for p, q in b.get("door", ()):                     # the ends of leaves are no posts
                    b["st"] = b["st"][(b["st"] < p + .05) | (b["st"] > q - .05)]
                if b["how"] == "solid" and b["v1"] - b["v0"] < .3:      # a front is as deep as its posts, also when the glass is one line
                    fr = Frame(b["deg"])
                    q = fr.to(dots)
                    P = np.array([fr.local(small[k])[2:] for k in np.flatnonzero((np.abs(q[:, 1] - (b["v0"] + b["v1"]) / 2) < .15) & (q[:, 0] > b["u0"] - .1) & (q[:, 0] < b["u1"] + .1))]).reshape(-1, 2)
                    P = P[(P[:, 0] < b["v0"] + .01) & (P[:, 1] > b["v1"] - .01) & (P[:, 1] - P[:, 0] < .4)]
                    if len(P) >= 2:
                        m = np.median(P, 0)
                        if (np.abs(P - m).max(1) < .01).mean() > .6:
                            b["v0"], b["v1"] = float(min(b["v0"], m[0])), float(max(b["v1"], m[1]))
                if b["how"] == "line" and "posts" in b:
                    b["v0"], b["v1"] = float(min(b["v0"], b["posts"][0])), float(max(b["v1"], b["posts"][1]))
                d = np.diff(b["st"])
                b["module"] = float(np.median(d)) if len(d) else None
                even = lambda d: np.percentile(np.abs(d - b["module"]), 60) < .12
                b["strong"] = b["u1"] - b["u0"] > 1.0 and (b["how"] == "solid" and len(b["st"]) >= 2 or b["how"] == "line" and b["n"] >= 2 and len(d) > 1 and .55 < b["module"] < 4.5 and (even(d) or (len(d) > 4 and even(d[1:-1]) or b.get("boxes") and (d > .3).mean() > .7) and s.band_box(b).intersection(fat).area < .1 * s.band_box(b).area))      # (posts tell more than their distance: doors stand between them; the last pane at either end is as wide as what is left)
                if b["strong"] and len(b["st"]) >= 4 and glass.chain_of_dims(b, long):
                    b["strong"], b["how"], b["st"], b["module"], b["dims"] = False, None, np.zeros(0), None, True
            return B
        bands = []
        for b in judged(glass.bands(out)):
            Q = [q for q in judged(glass.framed(b, short)) if q["strong"]] if not b["strong"] and b["n"] > 2 and b["v1"] - b["v0"] > .2 else []
            if Q:
                rest = [c for c in b["chains"] if not any(q["v0"] - .005 < c["v"] < q["v1"] + .005 and min(q["u1"], c["u1"]) - max(q["u0"], c["u0"]) > .6 * (c["u1"] - c["u0"]) for q in Q)]
                bands += Q + judged(glass.bands(rest))
            else:
                bands.append(b)
        no = {id(c) for b in bands if b.get("dims") for c in b["chains"]}
        return [c for c in out if id(c) not in no], [b for b in bands if not b.get("dims")], judged

    def glazing(s):
        E = s.usable()
        x0, y0, x1, y1 = mitre(box(*s.M.bounds), 12).bounds
        E = E[(E[:, 0] > x0) & (E[:, 0] < x1) & (E[:, 1] > y0) & (E[:, 1] < y1)]
        s.E = E
        s.flights = [f for f in s.all_steps(E) if not any(f["poly"].buffer(1.2).contains(Point(p)) for p in s.edit["no_stair"])]
        s.boxes = [b for b in shafts.crosses(E) if not any(b["poly"].contains(Point(p)) for p in s.edit["no_lift"])]
        for h in s.edit["flights"]:
            if not any(f["poly"].intersection(h["poly"]).area > .2 * h["poly"].area for f in s.flights) and not any(h["poly"].buffer(1.2).contains(Point(p)) for p in s.edit["no_stair"]):
                a, b, c = (np.asarray(p, float) for p in h["ends"])
                fr = Frame(math.degrees(math.atan2(*(b - a)[::-1])) % 180)
                (u0, v0), (u1, _), (_, v1) = fr.to([a, b, c])
                s.flights.append(dict(deg=fr.deg, u0=min(u0, u1), u1=max(u0, u1), v=np.linspace(min(v0, v1), max(v0, v1), h["n"]).tolist(), going=h["going"], poly=h["poly"], hint=h["hint"]))
        for h in s.edit["lifts"]:
            if not any(b["poly"].intersection(h["poly"]).area > .2 * h["poly"].area for b in s.boxes) and not any(h["poly"].contains(Point(p)) for p in s.edit["no_lift"]):
                s.boxes.append(h)
        s.chains, s.bands, judged = s.fronts(E, s.M, s.dots, s.flights)
        # gaps in lines of wall that thin lines run across: windows (outside) or glass, sills, steps (inside)
        s.windows, s.gaps = [], []
        T = [dict(p) for p in s.S]
        for k, p in enumerate(list(s.dots)):                    # a stub as thick as the wall it stands in is no mullion
            for q in s.S:
                u0, u1, v0, v1 = Frame(q["deg"]).local(p)
                if v0 > q["v0"] - .015 and v1 < q["v1"] + .015 and v1 - v0 > .8 * q["t"] and q["t"] > .12 and min(abs(u0 - q["f1"]), abs(q["f0"] - u1)) < 4:
                    v0, v1 = q["v0"], q["v1"]
                    T.append(dict(deg=q["deg"], u0=u0, u1=u1, f0=u0, f1=u1, v0=v0, v1=v1, t=v1 - v0, own=u1 - u0, e0=0, e1=0, stub=True))
                    s.dots = [x for x in s.dots if x is not p]
                    s.M, s.W = (multi([unary_union([g, Frame(q["deg"]).box(u0, u1, v0, v1)])]) for g in (s.M, s.W))
                    break
        for k, p in enumerate(s.columns):                      # piers between windows often stand alone
            L, w, deg, c = oriented(p)
            if p.area < .9 * L * w:
                continue
            for d in (deg, (deg + 90) % 180):
                near = [q["deg"] for q in s.bands if abs((q["deg"] - d + 90) % 180 - 90) < .3] or [q["deg"] for q in s.S if abs((q["deg"] - d + 90) % 180 - 90) < .3]
                long = d == deg
                d = min(near, key=lambda x: abs((x - d + 90) % 180 - 90), default=d)
                u0, u1, v0, v1 = Frame(d).local(p)
                q = dict(deg=d, u0=u0, u1=u1, f0=u0, f1=u1, v0=v0, v1=v1, t=v1 - v0, own=u1 - u0, e0=0, e1=0, pier=k)
                if any(abs(o["deg"] - d) < .02 and abs(o["v0"] - v0) < .015 and abs(o["v1"] - v1) < .015 and min(abs(o["f0"] - u1), abs(u0 - o["f1"])) < 5 for o in s.S):
                    q["inline"] = True                       # it stands in the line of a wall: a piece of that wall between two openings
                if L < 1.3 * w or long or q.get("inline"):
                    T.append(q)
        # boxes of the pen of the walls that are neither columns nor in line with a wall or a row of piers: counters, sinks, cupboards
        no = {k for k, p in enumerate(s.columns) if any(p.intersection(g).area > .8 * max(p.area, g.area) for g in s.sh.no_posts)}
        for q in T:
            if q.get("pier") in no and not q.get("inline"):          # the last pier of a row, shorter than the others
                q["inline"] = any(o.get("pier", q["pier"]) not in no and abs(o["deg"] - q["deg"]) < .02 and abs(o["v0"] - q["v0"]) < .015 and abs(o["v1"] - q["v1"]) < .015 and o["u1"] - o["u0"] > 1.3 * o["t"]
                                  and min(abs(o["f0"] - q["u1"]), abs(q["u0"] - o["f1"])) < 5 for o in T)
        no = [k for k in sorted(no) if not any(q.get("pier") == k and q.get("inline") for q in T)]
        if no:
            gone = unary_union([mitre(s.columns[k], .004) for k in no])
            s.M, s.all = multi([s.M.difference(gone)]), multi([s.all.difference(gone)])
            new = {k: n for n, k in enumerate(k for k in range(len(s.columns)) if k not in no)}
            s.columns = [p for k, p in enumerate(s.columns) if k not in no]
            T = [dict(q, pier=new[q["pier"]]) if "pier" in q else q for q in T if q.get("pier") not in no]
        s.T = T
        by = {}
        for i, p in enumerate(T):
            by.setdefault(round(p["deg"], 3), []).append((i, p))
        for deg, L in by.items():
            fr = Frame(deg)
            for i, p in L:
                nxt = [(q["f0"] - p["f1"], j) for j, q in L if j != i and min(p["v1"], q["v1"]) - max(p["v0"], q["v0"]) > .6 * min(p["t"], q["t"]) and .25 < q["f0"] - p["f1"] < 9]
                if not nxt:
                    continue
                g, j = min(nxt)
                q = T[j]
                alone = "pier" in p and "inline" not in p or "pier" in q and "inline" not in q
                inside = lambda a, b: a["v0"] > b["v0"] - .04 and a["v1"] < b["v1"] + .04      # a column with plaster before it ends a window as well
                if alone and (g > 6 or max(abs(p["v0"] - q["v0"]), abs(p["v1"] - q["v1"])) > .04 and not ("pier" in p and inside(p, q) or "pier" in q and inside(q, p))):
                    continue
                v0, v1 = max(p["v0"], q["v0"]), min(p["v1"], q["v1"])
                b = fr.box(p["f1"], q["f0"], v0, v1)
                free = b.difference(s.M)
                if free.area < .55 * b.area:
                    continue
                if any(x[1] - x[0] > .8 * g for x in map(fr.local, polys(b.intersection(s.M), .01))):
                    continue                                     # a wall runs on between two columns that are thicker
                ua, ub = p["f1"], q["f0"]
                loc = [fr.local(x) for x in polys(opened(free, .04))]        # a column or a short stub at the jamb belongs to the wall
                loc = [x for x in loc if x[1] - x[0] > .2 and x[3] - x[2] > .6 * (v1 - v0)]
                if loc:
                    ua, ub = float(min(x[0] for x in loc)), float(max(x[1] for x in loc))
                    ua, ub = (p["f1"] if ua - p["f1"] < .012 else ua), (q["f0"] if q["f0"] - ub < .012 else ub)
                    g = ub - ua
                rec = dict(deg=deg, v0=min(p["v0"], q["v0"]), v1=max(p["v1"], q["v1"]), ua=ua, ub=ub, left=i, right=j, wa=p["f1"], wb=q["f0"])
                if any(abs(d["deg"] - deg) < .02 and min(d["ub"], ub) - max(d["ua"], ua) > .3 * min(g, d["w"]) and d["v0"] < v1 + .05 and d["v1"] > v0 - .05 for d in s.D):
                    continue
                share, n, vs = glass.across(E, fr, ua, ub, rec["v0"], rec["v1"])
                rec.update(share=share, n=n, vs=vs)
                if share > .8 and n >= (2 if alone else 1):
                    s.windows.append(rec)
                elif not alone:
                    s.gaps.append(rec)
        s.windows_to(E, T)
        # lines of a window and lines of a worktop close behind it are two things: the faces of the wall part them
        new = []
        for b in s.bands:
            W = [w for w in s.windows if abs(w["deg"] - b["deg"]) < .05 and min(w["ub"], b["u1"]) - max(w["ua"], b["u0"]) > .3 and w["v0"] < b["v1"] and w["v1"] > b["v0"]]
            lo, hi = (min(w["v0"] for w in W) - .06, max(w["v1"] for w in W) + .06) if W else (0, 0)
            a = [c for c in b["chains"] if lo <= c["v"] <= hi]
            new += judged(glass.bands(a) + glass.bands([c for c in b["chains"] if not lo <= c["v"] <= hi])) if W and 0 < len(a) < len(b["chains"]) else [b]
        s.bands = s.one_front(new, judged)
        for a in s.bands:                                          # a piece between two deeper ones on the same line (a sliding door) is as deep as they are
            for b in s.bands:
                if b is not a and b["deg"] == a["deg"] and b["strong"] and b["v0"] < a["v0"] + .03 and b["v1"] > a["v1"] - .03 and a["v1"] - a["v0"] + .03 < b["v1"] - b["v0"] < .45 and min(abs(b["u1"] - a["u0"]), abs(a["u1"] - b["u0"])) < .12:
                    a["v0"], a["v1"] = min(a["v0"], b["v0"]), max(a["v1"], b["v1"])

    def windows_to(s, E, T):
        """windows whose other jamb is no wall in the same line: a short stub at a corner, the side of a column, a wall that comes in at an angle"""
        for i, p in enumerate(list(T)):
            if p["t"] < .1 or p.get("stub") or "pier" in p and "inline" not in p:
                continue
            fr, m = Frame(p["deg"]), (p["v0"] + p["v1"]) / 2
            for end, d in ((p["f1"], 1), (p["f0"], -1)):
                seen = lambda w: abs((w["deg"] - p["deg"] + 90) % 180 - 90) < .05 and w["v0"] - .05 < m < w["v1"] + .05 and w["ua"] - .3 < end + d * .1 < w["ub"] + .3
                if any(map(seen, s.windows)) or any(map(seen, s.gaps)) or any(map(seen, s.D)):
                    continue
                far = 9.0
                for q in polys(s.M.intersection(fr.box(*sorted((end + d * .03, end + d * 4.2)), p["v0"], p["v1"])), 1e-3):
                    a, b, lo, hi = fr.local(q)
                    if hi - lo > .5 * p["t"]:
                        far = min(far, (a - end) * d if d > 0 else (b - end) * d)
                if not .3 < far < 4.2:
                    continue
                ua, ub = sorted((end, end + d * far))
                share, n, vs = glass.across(E, fr, ua, ub, p["v0"], p["v1"])
                if share < .8 or n < 2:
                    continue
                T.append(dict(deg=p["deg"], u0=end + d * far, u1=end + d * far, f0=end + d * far, f1=end + d * far, v0=p["v0"], v1=p["v1"], t=p["t"], own=0.0, e0=0, e1=0, stub=True))
                j = len(T) - 1
                s.windows.append(dict(deg=p["deg"], v0=p["v0"], v1=p["v1"], ua=ua, ub=ub, left=i if d > 0 else j, right=j if d > 0 else i, wa=ua, wb=ub, share=share, n=n, vs=vs))

    def one_front(s, B, judged):
        """the leaves of a sliding door are drawn beside the line of the glass, so the front falls into two: what stands in one line and is closed by lines along it is one.
        Short pieces with a post or two count as well if there are leaves between the last post of one and the first of the other"""
        B = list(B)
        line = lambda a, b: abs(a["deg"] - b["deg"]) < .05 and abs(a["v0"] + a["v1"] - b["v0"] - b["v1"]) < .06 and abs((a["v1"] - a["v0"]) - (b["v1"] - b["v0"])) < .06
        free = lambda fr, p, q, v0, v1: s.M.intersection(fr.box(p, q, v0 - .02, v1 + .02)).area < .25 * (q - p) * (v1 - v0 + .04)

        def door(a, b):
            if not (a["how"] == b["how"] == "line" and min(len(a["st"]), len(b["st"])) > 1 and .9 < b["st"][0] - a["st"][-1] < 6.5):
                return False
            p, q, v0, v1 = a["st"][-1], b["st"][0], min(a["v0"], b["v0"]), max(a["v1"], b["v1"])
            return free(Frame(a["deg"]), p, q, v0, v1) and s.slides(dict(deg=a["deg"], v0=v0, v1=v1, ua=p, ub=q))
        for a in list(B):
            while True:
                near = [b for b in B if b is not a and b["u0"] > a["u0"] and b["u1"] > a["u1"] and line(a, b) and (a["strong"] and b["strong"] and .13 < b["u0"] - a["u1"] < 6.5 or door(a, b))]
                b = min(near, key=lambda b: b["u0"], default=None)
                if b is None or not any(a is x for x in B):
                    break
                fr, v0, v1 = Frame(a["deg"]), min(a["v0"], b["v0"]), max(a["v1"], b["v1"])
                if door(a, b):                                    # the leaves are no lines of their own
                    p, q = a["st"][-1], b["st"][0]
                    a["door"] = a.get("door", []) + b.get("door", []) + [(p, q)]
                    B = [x for x in B if x is a or x is b or not (abs(x["deg"] - a["deg"]) < .05 and x["n"] < 2 and x["u0"] > p - .1 and x["u1"] < q + .1 and x["v0"] > v0 - .06 and x["v1"] < v1 + .06)]
                elif glass.across(s.E, fr, a["u1"], b["u0"], v0, v1, .08)[0] < .85 or not free(fr, a["u1"], b["u0"], v0, v1):
                    break
                a.update(u1=b["u1"], v0=v0, v1=v1, n=max(a["n"], b["n"]), chains=a["chains"] + b["chains"])
                strong = a["strong"] or b["strong"]
                judged([a])
                a["strong"] = a["strong"] or strong
                B = [x for x in B if x is not b]
        return B

    def all_steps(s, E):
        """flights, with the steps that are drawn dashed because they lie above the cut"""
        F = shafts.flights(E)
        sh = s.sh
        if not F or not len(sh.lines):
            return F
        no = ("dim", "grid", "frame", "text", "furniture", "site", "sanitary", "hatch", "tiles")
        D = sh.lines[np.array([bool(sh.dash[k]) and (sh.role[k] not in no or k in sh.even) for k in sh.ls], bool)]
        near = unary_union([mitre(f["poly"], 4.5) for f in F])
        D = D[[near.contains(Point((e[:2] + e[2:]) / 2)) for e in D]] if len(D) else D
        if len(D) < 4:
            return F
        for g in shafts.flights(np.vstack([E, D])):
            old = [f for f in F if f["poly"].intersection(g["poly"]).area > .3 * f["poly"].area]
            if any(len(f["v"]) >= len(g["v"]) for f in old) or not old and not any(f["poly"].distance(g["poly"]) < .6 and abs((f["deg"] - g["deg"] + 90) % 180 - 90) < .5 for f in F):
                continue
            F = [f for f in F if not any(f is o for o in old)] + [dict(g, dashed=not old)]
        return F

    # ------------------------------------------------------------------------------------------------ 4 outside and outline
    def band_box(s, b, more=0.0):
        v0, v1 = b["v0"], b["v1"]
        if v1 - v0 < .03:
            v0, v1 = v0 - .015, v1 + .015
        return Frame(b["deg"]).box(b["u0"] - more, b["u1"] + more, v0, v1)

    def bridges(s, bs, base):
        """bands that end just before another barrier are led on to it"""
        B = unary_union(base + [s.band_box(b) for b in bs])
        more = []
        for b in bs:
            fr = Frame(b["deg"])
            v0, v1 = b["v0"] - .01, b["v1"] + .01
            for u, d in ((b["u0"], -1), (b["u1"], 1)):
                probe = fr.box(min(u, u + d * .6), max(u, u + d * .6), v0, v1).difference(s.band_box(b, .01))
                hit = B.intersection(probe)
                if not hit.is_empty:
                    far = max(abs(x - u) for x in fr.local(hit.buffer(1e-4))[:2])
                    more.append(fr.box(min(u, u + d * far), max(u, u + d * far), v0, v1))
        return more

    def corners(s, bs, reach=.35):
        """two bands that stop short of the corner in which they would meet: the post there is often drawn by ticks only"""
        ends = []
        for i, b in enumerate(bs + [p for p in s.S if p["t"] < .12]):
            fr = Frame(b["deg"])
            for u, k in ((b["u0"], -1), (b["u1"], 1)):
                ends.append((i, fr.back([(u, (b["v0"] + b["v1"]) / 2)])[0], fr.u * k, fr.box(min(u, u - k * .02), max(u, u - k * .02), b["v0"] - .005, b["v1"] + .005)))
        out = []
        for n, (i, p, d, g) in enumerate(ends):
            for j, q, e, h in ends[n + 1:]:
                if i != j and abs(d @ e) < .95 and .005 < g.distance(h) < reach and (q - p) @ d > -.2 and (p - q) @ e > -.2:
                    out.append(unary_union([g, h]).convex_hull)
        return out

    def read_words(s):
        x0, y0, x1, y1 = (s.outline or s.M).bounds
        T = s.sh.texts
        off = [i for i, t in enumerate(T) if t.get("style") is not None and s.sh.role[t["style"]] in ("dim", "grid", "frame")] + [q["text"] for q in s.sh.dims if q.get("text") is not None]
        s.notes = words.sort_texts(T, off)
        if s.marks:
            lists.beside(s.notes, s.marks, T)
        between = STRtree([body(q) for q in s.S if q["own"] > .8 and q["t"] > .07] + [s.gap_box(d) for d in s.D]) if s.S else None
        apart = lambda a, b: between is not None and len(between.query(LineString([a, b]), "intersects")) > 0
        s.labels = [t for t in words.blocks(s.notes["names"], apart=apart) if x0 - 6 < t["at"][0] < x1 + 6 and y0 - 6 < t["at"][1] < y1 + 6]

    def outside(s):
        """what the air can reach from the edge of the sheet is outside; walls, closed doors, windows and long glazing stop it"""
        base = [s.M, *(s.gap_box(d) for d in s.D), *(s.gap_box(w, whole=True) for w in s.windows), *(s.gap_box(w, whole=True) for w in s.gaps if w["ub"] - w["ua"] < 2.7)]
        # lines that only run in the openings of a wall belong to its windows, even where they stand out a little: the wall is the edge
        fill = unary_union([s.M, *(s.gap_box(d) for d in s.D), *(s.gap_box(w) for w in s.windows)]).buffer(.05, join_style=2)
        for b in s.bands:
            g = s.band_box(b)
            b["in_wall"] = b["v1"] - b["v0"] < .55 and g.intersection(fill).area > .93 * g.area and any(s.gap_box(w).intersects(g) for w in s.windows)
        strong = s.used = [b for b in s.bands if b["strong"] and not b["in_wall"]]
        for d in s.D:
            b = d["left"] is None and d["right"] is None and s.in_glass(d)
            if b:                                                      # a door in a glass front is as deep as the front and needs no wall
                d["glass"], d["v0"], d["v1"] = True, b["v0"], b["v1"]
                base.append(s.gap_box(d))
        x0, y0, x1, y1 = s.M.bounds
        s.read_words()
        air = ("balcony", "terrace", "parking", "roof")
        inside = [t for t in s.labels if t["kind"] and t["kind"] not in air and t["area"]]
        if len(inside) < 3:
            inside = [t for t in s.labels if t["kind"] and t["kind"] not in air and box(*s.M.bounds).contains(Point(t["at"]))]
        frame = mitre(box(x0, y0, x1, y1), 8)
        hull = s.M.convex_hull.area

        def flood(bs):
            B = closed(unary_union(base + [s.band_box(b) for b in bs] + s.bridges(bs, base) + s.corners(bs)), .03)
            free = polys(frame.difference(B))
            return B, [p for p in free if p.distance(frame.exterior) < 1e-6], [p for p in free if p.distance(frame.exterior) >= 1e-6]

        ways = []                                                  # a door has the building at one side at least
        for d in s.D:
            if d["left"] is not None or d["right"] is not None:
                fr, u = Frame(d["deg"]), (d["ua"] + d["ub"]) / 2
                ways.append([Point(p) for p in fr.back([[u, d["v0"] - .5], [u, d["v1"] + .5]])])

        def judge(O):
            """0 .. 1: do labels, doors and rooms say that the air stayed outside?"""
            I = frame.difference(unary_union(O))
            J = [q.area for q in polys(opened(I, .4))]
            if sum(J) < .35 * hull:
                return 0.0
            k = [sum(I.contains(p) for p in w) for w in ways]
            v = [min(1, sum(I.contains(Point(t["at"])) for t in inside) / max(1, .85 * len(inside))) if inside else 1,
                 0.0 if k.count(0) > 1 + .1 * len(ways) else 1, .5 if len(ways) >= 8 and k.count(1) > .45 * len(ways) else 1,      # the air stands in the corridors
                 min(1, max(J) / sum(J) / .7)]                       # and parts the floor into blocks
            return float(np.prod(v))
        weak = [b for b in s.bands if not b["strong"] and not b["in_wall"] and b["u1"] - b["u0"] > 1.0]
        named = [Point(t["at"]) for t in s.labels if t["kind"] not in air and re.search(r"[A-Za-zא-ת]{4,}", t["name"]) and not words.DESCRIBES.search(t["name"])]

        def rooms_won(O0, O1):
            """areas that only the lighter lines close and that have a name are rooms, too"""
            G = polys(opened(unary_union(O0).difference(unary_union(O1)), .4), 8)
            return sum(any(g.contains(p) for p in named) for g in G)
        best = None
        for level, pick in enumerate((lambda b: False, lambda b: b["n"] > 1, lambda b: True, None)):
            if pick:
                used = strong + [b for b in weak if pick(b)]
            else:                                                  # openings that nothing drawn closes
                before, had = best[0], len(base)
                for more in s.leaks(B, frame):
                    base[had:] = [n.buffer(.003) for n in more]
                    q = judge(flood(used)[1])
                    if q > max(.9, before + .02):
                        s.opens = [n.representative_point().coords[0] for n in more]
                        break
                else:
                    del base[had:]
                    break
            B, O, I = flood(used)
            q = judge(O)
            if best is None or q > best[0] + .02 or q > .98 * best[0] and rooms_won(best[4], O):
                best = (q, level, used, B, O, I, list(base))
        q, s.level, used, B, O, I, base = best
        s.score = q
        if q < .99:
            s.ask("the outer line of the floor is not closed: part of the building may be missing", None, "what the walls enclose", .2, 'corrections.json: {"level": "…", "op": "wall", "a": […], "b": […], "t": 0.2, "kind": "ext_solid"} where the outer wall is open', 9)
        elif s.level == 3:
            for p in s.opens:
                s.ask("the outer wall is open here, nothing is drawn across", p, "closed by a straight wall", .3, 'corrections.json: {"level": "…", "op": "wall", "a": […], "b": […], "t": 0.2, "kind": "ext_solid"}', 6)
        thin = [p for p in s.S if p["t"] < .08]
        if len(used) > len(strong):
            O, I = s.landings(O, I, unary_union(flood(strong)[1]), fill, named, hull)
        O = s.peel(B, O, I, strong, [b for b in used if not b["strong"]], thin)
        s.barrier, s.O = B, unary_union(O)
        body_ = frame.difference(s.O)
        J = sorted((p for p in polys(opened(body_, .36)) if p.area > 4), key=lambda p: -p.area)
        s.body = J[0] if J else s.M.convex_hull
        s.more_bodies = [p for p in J[1:] if p.area > .02 * s.body.area]
        s.outline = level_edges(Polygon(s.body.exterior))
        for p in polys(s.all):                                    # columns too far from any wall for the cluster
            if p.area < 3 and s.outline.contains(p) and s.M.distance(p) > .01:
                L, w, deg, c = oriented(p)
                if w > .14 and L < SOLID_COLUMN * w and p.area > .7 * L * w:
                    s.columns.append(p)
                    s.M = multi([s.M, p])
        rails = [p for p in s.S if p["t"] < .12 and body(p).intersection(s.outline).area < .15 * body(p).area and p["u1"] - p["u0"] > .3]
        if rails:                                                # thin walls outside are rails, not walls
            s.M = multi([p for p in polys(s.M.difference(unary_union([body(p).buffer(.004, join_style=2) for p in rails]))) if p.area > .004])
            s.W = multi([p for p in polys(s.W.difference(unary_union([body(p).buffer(.004, join_style=2) for p in rails]))) if p.area > .004])
            s.bands += [dict(deg=p["deg"], v0=p["v0"], v1=p["v1"], u0=p["u0"], u1=p["u1"], n=2, chains=[], st=np.zeros(0), how=None, module=None, strong=False) for p in rails]
            for p in rails:
                for v in (p["v0"], p["v1"]):
                    s.chains.append(dict(deg=p["deg"], v=v, u0=p["u0"], u1=p["u1"], fill=1.0, iv=[]))
            gone = {id(p) for p in rails}
            s.renumber([i for i, p in enumerate(s.S) if id(p) in gone])
        near = s.outline.exterior.buffer(.5)
        s.used = [b for b in used if near.intersection(s.band_box(b)).area > .4 * s.band_box(b).area]

    def leaks(s, B, frame):
        """openings of the outer line that nothing drawn closes: where the air gets into rooms through a neck, the necks narrower than 1.4, 2.2 ... m, narrow ones first"""
        free = frame.difference(B)
        for r in (.4, .7, 1.1, 1.6):
            C = polys(opened(free, r))
            out = unary_union([c for c in C if c.distance(frame.exterior) < 1e-6])
            core = [c for c in C if c.distance(frame.exterior) >= 1e-6]
            if not core or out.is_empty:
                continue
            core_ = unary_union(core).buffer(.02)
            N = [n for n in polys(free.difference(unary_union(C).buffer(1e-4))) if n.intersects(core_) and n.distance(out) < .02]
            if N:
                yield N

    def renumber(s, gone):
        """takes wall pieces out of the list; what refers to them by number follows"""
        gone = set(gone)
        new, k = {}, 0
        for i in range(len(s.T)):
            if i not in gone:
                new[i] = k
                k += 1
        s.S = [p for i, p in enumerate(s.S) if i not in gone]
        s.T = [p for i, p in enumerate(s.T) if i not in gone]
        for d in s.D + s.windows + s.gaps:
            for key in ("left", "right", "host"):
                if d.get(key) is not None:
                    d[key] = new.get(d[key])
        s.windows = [w for w in s.windows if w["left"] is not None and w["right"] is not None]
        s.gaps = [w for w in s.gaps if w["left"] is not None and w["right"] is not None]

    def landings(s, O, I, open_, fill, named, hull):
        """a small area without a name that only thin lines part from the open air, in front of a complete outer wall: a landing, an apron, no floor.
        open_: what the air reaches if these lines do not count"""
        air, out, O, I = unary_union(O).buffer(.55), [], list(O), list(I)
        for p in list(I):
            if p.area > max(15, .015 * hull) or p.intersection(open_).area < .95 * p.area or any(p.contains(q) for q in named):
                continue
            e = p.exterior.intersection(air)
            rest = p.exterior.difference(air)
            if e.length > .4 * p.exterior.length and rest.intersection(fill).length >= .85 * rest.length:      # a sliver lies near the air all around: no rest at all
                O.append(p)
                I.remove(p)
                out.append(p)
        for p in out:
            s.ask("a small area outside the outer wall, closed by thin lines only: is it part of the floor?", p.representative_point().coords[0], "a landing or a canopy, no floor", .7,
                  'corrections.json: {"level": "…", "op": "wall", "a": […], "b": […], "t": 0.1} along its edge if it is a room', .6)
        return O, I

    def peel(s, B, O, I, strong, weak, thin):
        """balconies and terraces lie behind thin rails, but outside of the glass: areas that only a weak line parts from the open air
        and that glass or windows part from the inside belong to the outside"""
        O, I = list(O), list(I)
        if not weak and not thin:
            return O
        W = unary_union([s.band_box(b, .05) for b in weak] + [body(p) for p in thin]).buffer(.03)
        G = unary_union([s.band_box(b, .05) for b in strong] + [s.gap_box(w) for w in s.windows] + [EMPTY]).buffer(.05)
        change = True
        while change:
            change = False
            U = unary_union(O).buffer(.55)
            for p in list(I):
                e = p.exterior.intersection(U)
                if e.length < .8 or e.intersection(W).length < .7 * e.length:
                    continue
                T = [t["kind"] for t in s.labels if p.contains(Point(t["at"])) and t["kind"]]
                rest = p.exterior.difference(U)
                glazed = rest.intersection(G).length / max(.1, rest.length)
                if T and all(k in ("balcony", "terrace") for k in T) or not T and (glazed > .5 or p.interiors):      # a canopy that is open to the lobby behind it: the lobby counts
                    O.append(p)
                    I.remove(p)
                    change = True
        return O

    def slides(s, g, tight=False):
        """True if the lines in a gap are leaves that slide past each other: pieces at two depths or more that together fill the gap (tight: from post to post, all of one width)"""
        fr = Frame(g["deg"])
        E = s.E
        A, B = fr.to(E[:, :2]), fr.to(E[:, 2:])
        lo, hi = np.minimum(A[:, 0], B[:, 0]), np.maximum(A[:, 0], B[:, 0])
        v = (A[:, 1] + B[:, 1]) / 2
        w = g["ub"] - g["ua"]
        m = (np.abs(A[:, 1] - B[:, 1]) < .012) & (v > g["v0"] - .06) & (v < g["v1"] + .06) & (hi - lo > .2 * w) & (hi - lo > .35) & (hi - lo < .72 * w) & (lo > g["ua"] - .1) & (hi < g["ub"] + .1)
        for k in np.flatnonzero(m):                                # pieces at one depth that fill the gap are one line that a number or a tick breaks, no leaves
            same = m & (np.abs(v - v[k]) < .006)
            if same.sum() > 1 and sum(y - x for x, y in join(np.stack([lo[same], hi[same]], 1).tolist(), .13)) > .92 * w:
                m &= ~same
        if m.sum() < 2:
            return False
        iv, d = join(np.stack([lo[m], hi[m]], 1).tolist(), .012 * w + .01), v[m]
        if sum(y - x for x, y in iv) < .85 * w or tight and (iv[0][0] > g["ua"] + .06 or iv[-1][1] < g["ub"] - .06):
            return False
        leaf = {}                                                # lines with the same ends are one leaf; neighbours lie at different depths
        for l, h, x in zip(lo[m], hi[m], d):
            leaf.setdefault(next((k for k in leaf if abs(k[0] - l) < .015 and abs(k[1] - h) < .015), (l, h)), []).append(x)
        L = sorted((l, h, float(np.mean(x))) for (l, h), x in leaf.items())
        if tight and min(h - l for l, h, _ in L) < .8 * max(h - l for l, h, _ in L):
            return False                                         # a pane of the front beside them
        return any(q[0] < p[1] + .06 and abs(p[2] - q[2]) > .012 and min(p[1], q[1]) - max(p[0], q[0]) < .5 * min(p[1] - p[0], q[1] - q[0]) for i, p in enumerate(L) for q in L[i + 1:])

    def ways_in(s, said, edge):
        """[a door between two posts of a glass front, a front between two ends of wall counts too]: what `one_front` has found, and leaves that fill a stretch from post to post, whose own ends may look like posts"""
        out, wall = [], [s.gap_box(g, .1) for g in s.windows + s.gaps if said.get(id(g)) == "window"]
        for b in s.bands:
            if not b["how"] or b["u1"] - b["u0"] < 2.6 or len(b["st"]) < 3:
                continue
            x, found = [b["u0"], *b["st"], b["u1"]], list(b.get("door", ()))
            make = lambda p, q: dict(deg=b["deg"], v0=b["v0"], v1=b["v1"], ua=float(p), ub=float(q), left=None, right=None, glass=True)
            L = [(p, q) for i, p in enumerate(x) for q in x[i + 1:i + 7] if 1.4 < q - p < min(6.5, b["u1"] - b["u0"] - .5) and s.slides(make(p, q), True)] if b["n"] > 1 else []
            for p, q in sorted(L, key=lambda t: t[0] - t[1]):
                if all(min(q, h) - max(p, l) < .05 for l, h in found):
                    found.append((p, q))
            at, open_ = lambda t: s.gap_box(make(*t)).centroid, lambda t: s.M.intersection(s.gap_box(make(*t), -.03)).area < .2 * s.gap_box(make(*t), -.03).area
            found = [t for t in found if edge.contains(at(t)) and open_(t) and not any(w.contains(at(t)) for w in wall) and not s.is_window(make(*t), None)]
            if found:
                b["door"], b["st"] = found, np.array([u for u in b["st"] if not any(p + .05 < u < q - .05 for p, q in found)])
                out += [make(*t) for t in found]
        return out

    def outer(s):
        """balconies and terraces: areas outside the outline that rails or slab edges enclose; doors that slide"""
        O = s.outline
        zone = box(*O.bounds).buffer(9, join_style=2)
        deep = O.buffer(-.4)
        L, rails = [], []
        for c in s.chains:
            fr = Frame(c["deg"])
            ln = LineString(fr.back([(c["u0"] - .02, c["v"]), (c["u1"] + .02, c["v"])]))
            if not zone.contains(ln) or ln.intersection(deep).length > .8 or c["u1"] - c["u0"] > 1.6 * max(O.bounds[2] - O.bounds[0], O.bounds[3] - O.bounds[1]):
                continue
            L.append(ln.buffer(.012, cap_style=2))
        for b in s.bands:
            if b["n"] >= 2 and .02 < b["v1"] - b["v0"] < .22 and not s.band_box(b).intersection(O).area > .5 * s.band_box(b).area:
                rails.append((b, s.band_box(b)))
        s.balconies = []
        out_M = s.M.difference(O.buffer(-.05))
        B = closed(unary_union([O, out_M, *L]), .02)
        cells = [p for p in polys(zone.difference(B)) if p.distance(zone.exterior) > .01]
        cells = [q for p in cells for q in polys(opened(p, .12)) if q.area > .6 and q.distance(O) < .3]
        rail = unary_union([g for _, g in rails]) if rails else EMPTY
        lab = [t for t in s.labels if t["kind"] in ("balcony", "terrace")]
        took = set()
        out = []
        for i, p in enumerate(cells):
            touch = p.buffer(.3).intersection(O.exterior).length
            if touch < .8 or not opened(p, .3).area > .5 * p.area:
                continue
            T = [t for t in lab if p.buffer(.2).contains(Point(t["at"]))]
            out.append(dict(poly=p, label=T[0] if T else None, i=i, touch=touch))
        # one name with an area can stand for several parts that separators divide
        for q in [q for q in out if q["label"] and q["label"]["area"]]:
            grow = True
            while grow:
                grow = False
                A = q["poly"].area
                near = [r for r in out if r is not q and r["label"] is None and r["poly"].distance(q["poly"]) < .25 and abs(A + r["poly"].area - q["label"]["area"]) < abs(A - q["label"]["area"])]
                if near:
                    r = max(near, key=lambda r: r["poly"].area)
                    q["poly"] = closed(unary_union([q["poly"], r["poly"]]), .13)
                    q["poly"] = max(polys(q["poly"]), key=lambda g: g.area)
                    out.remove(r)
                    grow = True
        for q in out:
            # the floor reaches to the outer line of the rail and to the outer face of the building
            g = unary_union([q["poly"].buffer(.03, join_style=2)] + [r.intersection(q["poly"].buffer(.25, join_style=2)) for _, r in rails if r.distance(q["poly"]) < .04])
            g = closed(g, .06).difference(O).difference(unary_union([p for p in polys(out_M) if p.area > .3]) if q["label"] is None or True else EMPTY)
            P = polys(opened(g, .05))
            if not P:
                continue
            q["poly"] = max(P, key=lambda p: p.area)
            fr_ = q["poly"].exterior.difference(O.buffer(.12))
            q["railed"] = fr_.intersection(rail.buffer(.06)).length / max(.1, fr_.length) if rails else 0.0
            if q["label"] is None and not (q["railed"] > .5 and 1.2 < q["poly"].area < 150):
                continue
            s.balconies.append(q)
        # leaves that slide in the gaps of the outer wall, and between rooms. Two sashes in a frame are drawn the same way: what is written beside them decides, then what lies behind
        said, edge = s.sizes_say(), s.outline.exterior.buffer(.4)
        fronts = unary_union([f["fr"].box(f["ua"], f["ub"], f["v0"] - .3, f["v1"] + .3) for f in (l["front"] for l in s.lifts)] or [EMPTY])
        out = lambda d: any(q["poly"].buffer(.6).contains(s.gap_box(d).centroid) for q in s.balconies)
        for d in [d for d in s.D if edge.contains(s.gap_box(d).centroid) and (not out(d) if s.edit["windows"] else said.get(id(d)) == "window")]:
            s.no_door(d)                                           # the arcs of a casement
        S = [g for g in s.windows + s.gaps if .7 < g["ub"] - g["ua"] < 6 and fronts.intersection(s.gap_box(g)).area < .3 * s.gap_box(g).area and s.slides(g)]
        doors = s.ways_in(said, edge)
        for g in S:
            if not any(g is x for x in s.windows + s.gaps) or any(abs(d["deg"] - g["deg"]) < .05 and d["ub"] - d["ua"] < .85 * (g["ub"] - g["ua"]) and s.gap_box(g, .1).contains(s.gap_box(d).centroid) for d in doors):
                continue                                          # the same opening between two other pieces of the pier; or a front between two ends of wall: the door is a part of it
            if edge.contains(s.gap_box(g).centroid) and s.is_window(g, said.get(id(g)), S):
                if any(g is x for x in s.gaps):
                    s.gaps = [x for x in s.gaps if x is not g]
                    s.windows.append(g)
            else:
                s.add_slide(g)
        for g in doors:
            if not any(s.gap_box(d).intersection(s.gap_box(g)).area > .3 * s.gap_box(g).area for d in s.D):
                s.add_slide(g)
        # and in a glass front, between two mullions
        for b in s.used:
            x = [b["u0"]] + [u for u in b["st"] if b["u0"] + .05 < u < b["u1"] - .05] + [b["u1"]]
            for p, q in zip(x[:-1], x[1:]):
                g = dict(deg=b["deg"], v0=b["v0"], v1=b["v1"], ua=p, ub=q, left=None, right=None, glass=True)
                if .9 < q - p < 6.5 and s.slides(g) and not any(s.gap_box(d).intersection(s.gap_box(g)).area > .3 * s.gap_box(g).area for d in s.D) and not s.is_window(g, None):
                    s.add_slide(g)
        # a mark of the door list beside the front, and two posts as far apart as the list says: the door itself may be drawn in any way
        for t in s.notes["sizes"]:
            if not t.get("mark") or t["sill"] or t["h"] < 1.9 or not .7 < t["w"] < 6 or any(abs(d["ub"] - d["ua"] - t["w"]) < .25 and s.gap_box(d).distance(Point(t["at"])) < 1.5 for d in s.D):
                continue
            for b in s.used:
                (u, v), x = Frame(b["deg"]).to(t["at"]), [b["u0"], *b["st"], b["u1"]]
                P = [(abs((p + q) / 2 - u), p, q) for p in x for q in x if -.05 < q - p - t["w"] < .15 and p < u < q] if b["v0"] - 1.6 < v < b["v1"] + 1.6 else []
                g = P and dict(deg=b["deg"], v0=b["v0"], v1=b["v1"], ua=min(P)[1], ub=min(P)[2], left=None, right=None, glass=True)
                if g and not any(s.gap_box(d).intersection(s.gap_box(g)).area > .1 * s.gap_box(g).area for d in s.D):
                    s.add_slide(g, .8)
                    break
        for q in s.balconies:                                      # every balcony has a door
            near = q["poly"].buffer(.6)
            if any(near.contains(Point(Frame(d["deg"]).back([[(d["ua"] + d["ub"]) / 2, (d["v0"] + d["v1"]) / 2]])[0])) for d in s.D):
                continue
            W = [g for g in s.windows + s.gaps if g["ub"] - g["ua"] > .7 and near.contains(s.gap_box(g).centroid)]
            if W:
                g = max(W, key=lambda g: (g in s.gaps, g["ub"] - g["ua"]))
                s.add_slide(g, .5)
                s.ask("which opening is the door to this balcony?", s.gap_box(g).centroid.coords[0], "the widest one, a sliding door", .5, weight=.7)

    def sizes_say(s):
        """{id(opening): "window" | "door"} from the size written beside it: a sill, or lower than a door, makes a window. One text speaks for one opening of its width (and its twins)"""
        rows, out, G = [], {}, [*s.D, *s.windows, *s.gaps]
        for g in G:
            fr, w = Frame(g["deg"]), g["ub"] - g["ua"]
            c = fr.back([[(g["ua"] + g["ub"]) / 2, (g["v0"] + g["v1"]) / 2]])[0]
            for i, t in enumerate(s.notes["sizes"]):
                e, d = abs(w - t["w"]), math.dist(c, t["at"])
                if d < 2.2 and e < .07 + .04 * w:
                    rows.append((round(d + 4 * e, 2), i, id(g), tuple(np.round(c, 1))))
        text = {}
        for _, i, k, c in sorted(rows):
            if k in out or text.setdefault(i, c) != c:
                continue
            t = s.notes["sizes"][i]
            out[k] = "window" if (t["sill"] or 0) > .15 or t["h"] < 1.85 else "door" if t["h"] >= 1.95 else None
        return out

    def is_window(s, g, said, alike=()):
        """leaves that slide in an outer opening: a window, or a door?"""
        if said and not s.edit["windows"]:
            return said == "window"
        c = s.gap_box(g).centroid
        if any(q["poly"].buffer(.6).contains(c) for q in s.balconies):
            return False
        # no floor behind it: nobody walks out there. At the entrance a row of them is a row of windows
        return s.upper or bool(s.edit["windows"]) or not g.get("glass") and len({(round(x["ua"], 1), round(x["v0"], 1), x["deg"]) for x in alike if abs(x["ub"] - x["ua"] - g["ub"] + g["ua"]) < .06}) > 3

    def no_door(s, d):
        """this opening is a window"""
        s.D = [x for x in s.D if x is not d]
        s.windows.append({k: d.get(k) for k in ("deg", "v0", "v1", "ua", "ub", "left", "right")} | dict(wa=d["ua"], wb=d["ub"], share=1.0, n=2, vs=[]))

    def add_slide(s, g, sure=.85):
        same = lambda x: x is g or abs(x["deg"] - g["deg"]) < .02 and abs(x["v0"] + x["v1"] - g["v0"] - g["v1"]) < .1 and min(x["ub"], g["ub"]) - max(x["ua"], g["ua"]) > .8 * max(x["ub"] - x["ua"], g["ub"] - g["ua"])
        s.windows, s.gaps = ([x for x in L if not same(x)] for L in (s.windows, s.gaps))
        s.D.append(dict(deg=g["deg"], v0=g["v0"], v1=g["v1"], ua=g["ua"], ub=g["ub"], left=g["left"], right=g["right"], host=g["left"], leaves=(None, None), hv=(g["v0"] + g["v1"]) / 2, jambs=(True, True), cost=0, w=g["ub"] - g["ua"], sure=sure, slide=True, glass=g.get("glass", False)))

    # ------------------------------------------------------------------------------------------------ 5 lifts, stairs
    def open_side(s, box_, deg, deep=.75):
        """the side of a lift box where the wall has a gap: (frame, ua, ub, v0, v1 of the wall, side) or None"""
        best = None
        for q in range(4):
            fr = Frame((deg + 90 * q) % 360)                          # v = outwards
            u0, u1, v0, v1 = fr.local(box_)
            strip = fr.box(u0 - .5, u1 + .5, v1 + .01, v1 + deep)
            iv, bands = [], []
            for p in polys(s.M.intersection(strip)):
                a, b, c, d = fr.local(p)
                if p.area > .004:
                    iv.append((a, b))
            iv = join(iv, .02)
            # the front wall: pieces of wall along the side
            for w in s.S:
                f2 = Frame(w["deg"])
                if abs(abs(f2.u @ fr.u) - 1) < 1e-4:
                    a, b, c, d = fr.local(body(w))
                    if c > v1 - .05 and d < v1 + deep + .3 and min(b, u1 + .5) - max(a, u0 - .5) > .05:
                        bands.append((c, d))
            lo, prev = [], u0 - .5
            for a, b in iv + [[u1 + .5, u1 + .5]]:
                if a - prev > .55:
                    lo.append((prev, a))
                prev = max(prev, b)
            for a, b in lo:
                if a > u0 - .49 and b < u1 + .49 and .6 <= b - a <= 2.6:      # flanked on both sides
                    c = min((x for x in bands), default=(v1 + .1, v1 + .3))
                    k = abs((a + b) / 2 - (u0 + u1) / 2) + (0 if bands else .5)
                    if best is None or k < best[0]:
                        best = (k, fr, a, b, c[0], c[1])
        return best and best[1:]

    def parts(s):
        s.lifts, s.crossed = [], []
        words_lift = [t for t in s.labels if t["kind"] == "lift"]
        for b in s.boxes:
            c = Point(b["c"])
            if not s.outline.contains(c):
                continue
            o = s.open_side(b["poly"], b["deg"])
            if o is None and b.get("hint") and b.get("front"):    # no gap in the wall: the door stands where the other storey has it
                fr = Frame(b["ang"] % 360)
                (ua, v0), (ub, _), (_, v1) = fr.to(b["front"])
                o = fr, min(ua, ub), max(ua, ub), min(v0, v1), max(v0, v1)
            if o is None or min(b["size"]) < .95 or max(b["size"]) < 1.2:
                s.crossed.append(b)
                continue
            fr, ua, ub, v0, v1 = o
            L = dict(car=b["poly"], c=b["c"], front=dict(deg=fr.deg % 180, ang=fr.deg, ua=ua, ub=ub, v0=v0, v1=v1, fr=fr), sure=.6 if b.get("hint") else .95, hint=b.get("hint"))
            s.lifts.append(L)
        # flights side by side or behind each other: one staircase
        F = [f for f in s.flights if s.outline.contains(f["poly"].centroid)]
        up = list(range(len(F)))
        for i, a in enumerate(F):
            for j in range(i):
                if a["poly"].distance(F[j]["poly"]) < .75 and abs(abs(Frame(a["deg"]).u @ Frame(F[j]["deg"]).u) - 1) < .01:
                    r = up[i]
                    up = [up[j] if x == r else x for x in up]
        g = {}
        for i, f in enumerate(F):
            g.setdefault(up[i], []).append(f)
        s.stairs = [dict(flights=v, c=np.mean([np.array(f["poly"].centroid.coords[0]) for f in v], 0)) for v in g.values() if sum(len(f["v"]) for f in v) >= 6]
        for t in s.stairs:
            s.walk(t)

    def walk(s, t):
        """which way every flight is walked: `way` 1 = up along +v of its frame, -1 = down along +v; `says` = up | down as written; `steps` = printed (number, riser, going)"""
        near = unary_union([f["poly"] for f in t["flights"]]).convex_hull
        for f in t["flights"]:
            a = shafts.arrow(s.sh, f)
            f["arrow"], f["foot"] = a if a else (None, None)
            f["says"] = None
        for at, up in s.notes["ways"]:
            p = Point(at)
            if near.distance(p) > 1.6:
                continue
            # the word stands at the foot of the arrow, or at the end of the flight where one begins to walk
            def far(f):
                return math.dist(at, f["foot"]) if f["foot"] is not None else f["poly"].distance(p) + .3
            f = min(t["flights"], key=far)
            if far(f) < 1.8 and f["says"] is None:
                f["says"] = up
                if f["arrow"] is None:
                    v = Frame(f["deg"]).to(at)[1]
                    f["arrow"] = 1 if abs(v - f["v"][0]) < abs(v - f["v"][-1]) else -1
        q = [(near.distance(Point(at)), n, r, g) for at, n, r, g in s.notes["steps"] if near.distance(Point(at)) < 1.5]
        t["steps"] = min(q)[1:] if q else None

    def cubicles(s):
        """doors of WC cubicles stand between thin boards that are no walls: one low front through all of them, boards back to the wall"""
        s.boards = []
        C = [d for d in s.D if d["left"] is None and d["right"] is None and d["leaves"][0] is not None and not d.get("user") and .4 < d["leaves"][0].r < .95 and d["leaves"][1] is None and not s.outline.exterior.buffer(.6).contains(Point(d["leaves"][0].c))]
        E = s.E
        while C:
            d = C[0]
            fr = Frame(d["deg"])
            row = [e for e in C if abs(e["deg"] - d["deg"]) < .05 and abs(e["hv"] - d["hv"]) < .05]
            row.sort(key=lambda e: e["ua"])
            run = [row[0]]                                            # doors next to each other
            for e in row[1:]:
                if e["ua"] - run[-1]["ub"] < 1.2:
                    run.append(e)
                elif d in run:
                    break
                else:
                    run = [e]
            C = [e for e in C if not any(e is x for x in run)]
            if all(all(e["jambs"]) for e in run) and len(run) < 2:    # an ordinary door between two walls
                continue
            hv = float(np.median([e["hv"] for e in run]))
            A, B = fr.to(E[:, :2]), fr.to(E[:, 2:])
            lo, hi = np.minimum(A[:, 1], B[:, 1]), np.maximum(A[:, 1], B[:, 1])
            u, flat = (A[:, 0] + B[:, 0]) / 2, np.abs(A[:, 0] - B[:, 0]) < .01
            for l in (e["leaves"][0] for e in run):                    # the open leaves are no boards
                flat &= ~((np.abs(u - fr.to(l.q)[0]) < .06) & (np.abs(hi - lo - l.r) < .12))
            # which side the cubicles are on: where boards run to a wall
            u0, u1 = run[0]["ua"], run[-1]["ub"]
            best = None
            for sgn in (-1, 1):
                m = flat & (hi - lo > .5) & (hi - lo < 2.6) & (u > u0 - .5) & (u < u1 + .5)
                m &= (np.abs((lo if sgn > 0 else hi) - hv) < .16)
                if m.any() and (best is None or m.sum() > best[0]):
                    best = (int(m.sum()), sgn, m)
            t, back, boards = .03, None, []
            if best:
                n, sgn, m = best
                far = hi[m] if sgn > 0 else lo[m]
                back = float(np.median(far))
                x = np.sort(u[m])
                for k in np.split(x, np.flatnonzero(np.diff(x) > .17) + 1):      # two lines a hand apart are the two faces of one wall
                    w = float(k.max() - k.min())
                    boards.append(((k.max() + k.min()) / 2, max(.02, min(.16, w)) if len(k) > 1 else .03))
                boards = [(x, w) for x, w in boards if s.M.distance(Point(fr.back([[x, (hv + back) / 2]])[0])) > .06]
                t = float(np.median([w for _, w in boards])) if boards else .03
            # the front runs from wall to wall (or to the outermost board)
            p0, p1 = fr.back([[u0 + .1, hv]])[0], fr.back([[u1 - .1, hv]])[0]
            g0, g1 = openings.first(s.M, p0, -fr.u, .02, 1.6), openings.first(s.M, p1, fr.u, .02, 1.6)
            a0 = u0 + .1 - g0 if g0 < 1.6 else min([x for x, _ in boards if x > u0 - .5] + [u0])
            a1 = u1 - .1 + g1 if g1 < 1.6 else max([x for x, _ in boards if x < u1 + .5] + [u1])
            f = dict(deg=d["deg"], u0=a0, u1=a1, v0=hv - t / 2, v1=hv + t / 2, front=True)
            s.boards.append(f)
            for x, w in boards:
                if a0 - .05 < x < a1 + .05:
                    v = sorted((hv + (t / 2 if back > hv else -t / 2), back))
                    q = fr.back([[x, v[0]], [x, v[1]]])
                    s.boards.append(dict(a=q[0], b=q[1], t=w))
            for i, e in enumerate(run):
                l = e["leaves"][0]
                c = fr.to([l.c, l.p])[:, 0]
                e.update(board=len(s.boards) - 1 - sum(1 for b in s.boards[s.boards.index(f) + 1:]), v0=f["v0"], v1=f["v1"], cubicle=f)
                if not e["jambs"][0]:
                    e["ua"] = c.min()
                if not e["jambs"][1]:
                    e["ub"] = c.max()
                e["ua"], e["ub"] = max(e["ua"], c.min() - .06), min(e["ub"], c.max() + .06)
                e["w"] = e["ub"] - e["ua"]

    # ------------------------------------------------------------------------------------------------ 6 walls run through their doors
    def merge(s):
        S = s.T                                                       # wall pieces and, behind them, piers that stand alone
        edge = s.outline.exterior.buffer(.7)
        framed = {i for w in s.windows if edge.intersects(s.gap_box(w)) for i in (w["left"], w["right"])} | {i for d in s.D if d.get("slide") for i in (d["left"], d["right"]) if i is not None} | {i for i, p in enumerate(S) if p.get("inline")}
        used = {S[i]["pier"] for i in framed if "pier" in S[i]}
        s.free_columns = [p for k, p in enumerate(s.columns) if k not in used or k < len(s.drawn_columns)]      # one with a fill of its own is a column in a wall, too
        idle = {i for i, p in enumerate(S) if "pier" in p and i not in framed}
        n = len(S)
        up = list(range(n))

        def root(i):
            while up[i] != i:
                up[i] = up[up[i]]
                i = up[i]
            return i
        ext = {}                                                       # piece -> [lowest u, highest u] it has to reach

        def lead(i, a, b):
            q = ext.setdefault(i, [S[i]["u0"], S[i]["u1"]])
            q[0], q[1] = min(q[0], a), max(q[1], b)

        def past(p, d, end):
            """end of a wall behind a door: through the material of whatever stands there, at most .6 m"""
            t = dict(deg=d["deg"], u0=d["ua"], u1=d["ub"], v0=p["v0"], v1=p["v1"])
            r = walls.reach(s.M, Frame(d["deg"]), t, end, .62)
            return d["ub"] + r if end else d["ua"] - r

        def host(d, new_kind=None):
            i, j = d.get("left"), d.get("right")
            same = i is not None and j is not None and max(abs(S[i]["v0"] - S[j]["v0"]), abs(S[i]["v1"] - S[j]["v1"])) < .035
            if same:
                up[root(j)] = root(i)
                return i
            k = d.get("host")
            if k is None:
                k = i if i is not None else j
            if k is None:
                p = dict(deg=d["deg"], v0=d["v0"], v1=d["v1"], t=d["v1"] - d["v0"], own=.01, f0=d["ua"], f1=d["ub"], new=True)
                p["u0"], p["u1"] = past(p, d, 0), past(p, d, 1)
                S.append(p)
                up.append(len(S) - 1)
                return len(S) - 1
            lead(k, past(S[k], d, 0) if k == j else d["ua"], past(S[k], d, 1) if k == i else d["ub"])
            return k
        for d in s.D:
            if d.get("glass"):
                d["piece"] = None
            elif not d.get("cubicle"):
                d["piece"] = host(d)
        # lift fronts
        for L in s.lifts:
            f = L["front"]
            fr0, flip = f["fr"], f["ang"] >= 180
            deg = f["ang"] % 180
            ua, ub, v0, v1 = (-f["ub"], -f["ua"], -f["v1"], -f["v0"]) if flip else (f["ua"], f["ub"], f["v0"], f["v1"])
            near = next((q["deg"] for q in S if abs((q["deg"] - deg + 90) % 180 - 90) < .02), deg)
            if abs(near - deg) > 90:
                ua, ub, v0, v1 = -ub, -ua, -v1, -v0
            d = dict(deg=near, ua=ua, ub=ub, v0=v0, v1=v1)
            d["left"], d["right"] = s.beside(S, d)
            d["host"] = d["left"] if d["left"] is not None else d["right"]
            for k in ("left", "right"):
                if d[k] is not None and S[d[k]]["own"] < .02:
                    d[k] = None
            d["piece"] = host(d)
            p = S[d["piece"]]
            d["v0"], d["v1"] = p["v0"], p["v1"]
            L["gap"] = d
        n0 = len(S)
        for w in s.windows:
            i, j = w["left"], w["right"]
            if max(abs(S[i]["v0"] - S[j]["v0"]), abs(S[i]["v1"] - S[j]["v1"])) < .035 and (w["ub"] - w["ua"]) < 6.5:
                up[root(j)] = root(i)
        # (piers of one outer wall are joined over their windows by the loop above)
        g = {}
        for i, p in enumerate(S):
            if i not in idle:
                g.setdefault(root(i), []).append(i)
        s.walls, s.wall_of_piece = [], {}
        for k, I in g.items():
            L = np.array([max(.01, S[i]["own"]) for i in I])
            v0, v1 = (float((np.array([S[i][q] for i in I]) * L).sum() / L.sum()) for q in ("v0", "v1"))
            u0 = min(ext.get(i, [S[i]["u0"]])[0] for i in I)
            u1 = max(ext.get(i, [0, S[i]["u1"]])[1] for i in I)
            fr = Frame(S[I[0]]["deg"])
            a, b = fr.back([(u0, (v0 + v1) / 2), (u1, (v0 + v1) / 2)])
            for i in I:
                s.wall_of_piece[i] = len(s.walls)
            s.walls.append(dict(a=a, b=b, t=v1 - v0, deg=S[I[0]]["deg"], own=float(L.sum()), new=all(S[i].get("new") for i in I), n=len(I), sure=.97 if not all(S[i].get("new") for i in I) else .6))
        for d in s.D:
            if not d.get("cubicle"):
                d["wall"] = None if d["piece"] is None else s.wall_of_piece[d["piece"]]
        for L in s.lifts:
            L["gap"]["wall"] = s.wall_of_piece[L["gap"]["piece"]]

    def in_glass(s, d):
        """the glass front that a door stands in"""
        c = Point(s.gap_box(d).centroid)
        for b in s.used:
            if abs((b["deg"] - d["deg"] + 90) % 180 - 90) < .1 and s.band_box(b, .3).buffer(.12).contains(c):
                fr, f2 = Frame(b["deg"]), Frame(d["deg"])
                if fr.u @ f2.u > 0:
                    return b
                return dict(b, v0=-b["v1"], v1=-b["v0"])
        # between two pieces of glass on one line
        L = [b for b in s.used if abs((b["deg"] - d["deg"] + 90) % 180 - 90) < .1 and Frame(b["deg"]).u @ Frame(d["deg"]).u > 0 and abs((b["v0"] + b["v1"] - d["v0"] - d["v1"]) / 2) < .15]
        l, r = [b for b in L if abs(b["u1"] - d["ua"]) < .3], [b for b in L if abs(b["u0"] - d["ub"]) < .3]
        return l[0] if l and r else None

    def beside(s, S, d, tol=.12):
        """pieces that end at the two jambs of a gap"""
        out = [None, None]
        for i, p in enumerate(S):
            if abs(p["deg"] - d["deg"]) > .02 or min(p["v1"], d["v1"]) - max(p["v0"], d["v0"]) < .4 * min(p["t"], d["v1"] - d["v0"]):
                continue
            for k, x in ((0, d["ua"] - p["f1"]), (1, p["f0"] - d["ub"])):
                if abs(x) < tol and (out[k] is None or abs(x) < out[k][0]):
                    out[k] = (abs(x), i)
        return [q and q[1] for q in out]

    def edge_at(s, p):
        """the edge of the outline next to a point: (frame along it, number, direction, distance)"""
        c = np.asarray(s.outline.exterior.coords)[:, :2]
        best = None
        for i in range(len(c) - 1):
            L = math.dist(c[i], c[i + 1])
            if L < .2:
                continue
            d = LineString([c[i], c[i + 1]]).distance(Point(p))
            if best is None or d < best[3]:
                u = (c[i + 1] - c[i]) / L
                best = (Frame(math.degrees(math.atan2(u[1], u[0]))), i, u, d)
        return best

    # ------------------------------------------------------------------------------------------------ 7 rooms
    def wall_poly(s, w):
        return rect(w["a"], w["b"], w["t"])

    def stands_free(s, p):
        """a small filled rectangle or disc in the middle of a room: a slender column"""
        L, w, _, _ = oriented(p)
        full = p.area / max(1e-9, L * w)
        return w > .14 and (full > .93 or mass.disc(p)) and p.distance(s.closing) > .3 and s.outline.contains(p) and p.distance(s.outline.exterior) > .3

    def rooms(s):
        """closed areas between the walls; words, areas and contents say what they are"""
        W = unary_union([s.wall_poly(w) for w in s.walls])
        piers = [p for p in s.free_columns if p.distance(W) < .01]
        s.solid_rest = [p for p in s.rest if p.area > .02]
        s.piers = piers
        close = [s.gap_box(d) for d in s.D if not d.get("cubicle")] + [s.gap_box(l["gap"]) for l in s.lifts] + [s.gap_box(w, whole=True) for w in s.windows]
        bands = [s.band_box(b) for b in s.used]
        s.closing = unary_union([W, s.W, *close, *bands])
        s.free_columns += [p for p in s.dots if s.stands_free(p)]
        s.closing = unary_union([s.closing, *(p for p in s.dots if p.distance(s.closing) < .05)])      # (a small shape in the middle of a room would be a hole in its floor)
        s.closing = closed(s.closing, .02)
        inner = s.outline
        shafts_ = [l["car"].buffer(.02) for l in s.lifts]
        free = inner.difference(s.closing)
        R = []
        for p in polys(free):
            q = opened(p, .06)
            for x in polys(q):
                if x.area > .08:
                    R.append(x)
        s.regions = []
        for p in sorted(R, key=lambda p: -p.area):
            r = dict(poly=p, labels=[], lifts=[i for i, l in enumerate(s.lifts) if p.contains(Point(l["c"]))], stairs=[i for i, t in enumerate(s.stairs) if p.contains(Point(t["c"]))])
            s.regions.append(r)
        for t in s.labels:
            c = Point(t["at"])
            b = box(*t["box"])
            hit = [(-r["poly"].intersection(b).area, i) for i, r in enumerate(s.regions) if r["poly"].intersects(b)]
            if not hit:
                near = [(r["poly"].distance(c), i) for i, r in enumerate(s.regions)]
                if not near or min(near)[0] > .6 or not s.outline.contains(c):
                    s.astray(t, c)
                    continue
                hit = near
            s.regions[min(hit)[1]]["labels"].append(t)
        s.split_regions()
        for n, at, _ in s.ramps:                                      # nothing of it is built, and that is said
            if s.outline.buffer(2).contains(Point(at)):
                s.asks.append(dict(key="ramp", what=f"a ramp is drawn here ('{n}'); ramps are not built", many="{n} ramps are drawn ({on}); ramps are not built", at=[round(float(v), 2) for v in at], short=n,
                                   assumed="the floor goes on flat", sure=.6, weight=2, answer="nothing: the ramp is missing in the pictures, its walls are there"))

    def astray(s, t, c):
        """a text of a room that lies in none: a part of the storey is missing"""
        if t["area"] is None and (t["kind"] in (None, "balcony", "terrace", "parking", "roof", "shaft") or not s.outline.convex_hull.contains(c)) or any(b["poly"].buffer(.6).contains(c) for b in s.balconies):
            return
        if not s.outline.convex_hull.buffer(3).contains(c) or s.M.distance(c) > 6:
            return                                                 # a table beside the plan
        n = " ".join(x for x in (t["name"], t["area"] and f"{t['area']:g} m2") if x)
        s.asks.append(dict(key="astray", what=f"the text '{n}' lies in no room that was found: which wall is missing there?", many="{n} names or areas of rooms lie in no room that was found ({on}): which walls are missing there?", at=[round(float(v), 2) for v in t["at"]],
                           assumed="this part is left out", sure=.1, weight=9, short=n, answer='corrections.json {"level": "…", "op": "wall", "a": ["x", "y"], "b": ["x", "y"], "t": 0.2, "kind": "ext_solid"} where the outer line is open in the picture'))

    def necks(s, poly, wide=4.2):
        """short straight cuts across an area: at gaps between walls and where a wall end faces another wall. -> [(length, LineString)]"""
        out = []
        for g in s.gaps:
            fr = Frame(g["deg"])
            v = (g["v0"] + g["v1"]) / 2
            ln = LineString(fr.back([(g["ua"], v), (g["ub"], v)]))
            x = ln.intersection(poly)
            if x.length > .5:
                out.append((g["ub"] - g["ua"], ln, "gap"))
        g = orient(Polygon(poly.exterior.simplify(.004), [r.simplify(.004) for r in poly.interiors]), 1.0)      # the area on the left of every ring
        edge = unary_union([LineString(r.coords) for r in (g.exterior, *g.interiors)])
        for ring in (g.exterior, *g.interiors):
            c = np.asarray(ring.coords)[:-1, :2]
            n = len(c)
            for i in range(n):
                q = c[i]
                a, b = unit(q - c[i - 1]), unit(c[(i + 1) % n] - q)
                if a[0] * b[1] - a[1] * b[0] > -.3:              # only corners that stick into the area
                    continue
                for d in (a, -b):                                  # on along either wall
                    hit = LineString([q + d * .02, q + d * wide]).intersection(edge)
                    if hit.is_empty:
                        continue
                    t = Point(q).distance(hit)
                    if .5 < t < wide:
                        out.append((t, LineString([q - d * .01, q + d * (t + .01)]), "corner"))
        out.sort(key=lambda x: x[0])
        return out

    def split_regions(s):
        """an area with several names is several rooms: cut at the narrowest places between the names"""
        todo, done = list(s.regions), []
        while todo:
            r = todo.pop(0)
            T = [t for t in r["labels"] if t["kind"] and (t["area"] or t["kind"] in ("stairs", "liftlobby", "lobby", "corridor", "office", "wc", "wc_m", "wc_f", "wc_acc", "mamad", "utility", "retail", "kitchen", "meeting"))]
            if len(T) < 2 or r["poly"].area < 2:
                done.append(r)
                continue
            best = None
            at = [Point(t["at"]) for t in T]
            for L, ln, how in s.necks(r["poly"])[:300]:             # the shortest come first
                P = [p for p in polys(r["poly"].difference(ln.buffer(.002, cap_style=2))) if p.area > .3]
                if len(P) != 2:
                    continue
                n = [[t for t, c in zip(T, at) if p.distance(c) < .01] for p in P]
                if not n[0] or not n[1]:
                    continue
                miss = 0
                for p, q in zip(P, n):
                    A = sum(t["area"] or 0 for t in q)
                    if A and all(t["area"] for t in q):
                        miss += abs(math.log(max(.05, p.area * 1.12 / A)))      # printed areas go to the middle of the walls
                k = L * .25 + 1.6 * miss + (0 if how == "gap" else .15)
                if best is None or k < best[0]:
                    best = (k, ln, P, n)
            if best is None:
                done.append(r)
                continue
            for p, q in zip(best[2], best[3]):
                b = [t for t in r["labels"] if t not in T and p.contains(Point(t["at"]))]
                todo.append(dict(poly=p, labels=q + b, lifts=[i for i in r["lifts"] if p.contains(Point(s.lifts[i]["c"]))], stairs=[i for i in r["stairs"] if p.contains(Point(s.stairs[i]["c"]))], cut=r.get("cut", []) + [best[1]]))
        s.regions = done

    # ------------------------------------------------------------------------------------------------ 8 facade
    def facade(s):
        """the outline edge by edge: glass with mullions, solid wall with windows, or both one after the other"""
        s.runs = []
        c = np.asarray(ccw(s.outline, 6, .004))
        n = len(c)
        dots = np.array([p.centroid.coords[0] for p in s.dots]).reshape(-1, 2)
        for i in range(n):
            a, b = c[i], c[(i + 1) % n]
            L = math.dist(a, b)
            if L < .25:
                continue
            fr = Frame(math.degrees(math.atan2(*(b - a)[::-1])))
            ua, va = fr.to(a)
            strip = fr.box(ua, ua + L, va - .02, va + .16)
            iv = []
            for p in polys(s.W.intersection(strip)) + [q for x in s.columns for q in polys(x.intersection(strip))]:
                u0, u1, v0, v1 = fr.local(p)
                if u1 - u0 > .11 and p.area > .008:
                    iv.append((max(0, u0 - ua), min(L, u1 - ua)))
            iv = join(iv, .02)
            thick = {}                                            # thickness of the wall behind this edge: {thickness: length}
            for w in s.walls:
                if abs(abs(Frame(w["deg"]).u @ fr.u) - 1) < 1e-4 and abs(fr.to((w["a"] + w["b"]) / 2)[1] - va - w["t"] / 2) < .1:
                    x0, x1 = sorted((fr.to(w["a"])[0], fr.to(w["b"])[0]))
                    if min(x1, ua + L) - max(x0, ua) > .1:
                        thick[w["t"]] = thick.get(w["t"], 0) + min(x1, ua + L) - max(x0, ua)
            B = [q for q in s.used + [b for b in s.bands if b.get("door") and not any(b is x for x in s.used)] if abs(abs(Frame(q["deg"]).u @ fr.u) - 1) < 1e-4 and abs(fr.to(Frame(q["deg"]).back([[q["u0"], (q["v0"] + q["v1"]) / 2]])[0])[1] - va) < .45]
            st = []
            if len(dots):
                q = fr.to(dots) - (ua, va)
                st = sorted(q[(q[:, 1] > -.12) & (q[:, 1] < .45) & (q[:, 0] > -.05) & (q[:, 0] < L + .05), 0].tolist())
            drawn = []                                            # posts that are strokes across the front; two bits of wall behind it are none
            for q in B:
                if q["how"] == "line" and q["module"] and q["module"] > .5:
                    f2 = Frame(q["deg"])
                    drawn += (fr.to(f2.back(np.stack([q["st"], np.full(len(q["st"]), q["v0"])], 1)))[:, 0] - ua).tolist()
            drawn = [x for x in drawn if -.05 < x < L + .05]
            if len(st) < 2 or len(drawn) >= 2 * len(st) + 2:
                st = sorted(st + drawn if len(st) < 2 else drawn)
            depth = max((q["v1"] - q["v0"] for q in B), default=None)
            st = s.even_posts(st, L, B)
            # free stretches between solid ones
            lim, free = 0.0, []
            for x, y in iv + [[L, L]]:
                if x - lim > .25:
                    free.append((lim, x))
                lim = max(lim, y)
            solid = sum(y - x for x, y in iv)
            parts = []
            glass_ = [f for f in free if f[1] - f[0] > 5 or f[1] - f[0] > 2.6 and sum(f[0] - .05 <= x <= f[1] + .05 for x in st) >= 3 or solid < .12 * L]
            cut = [0.0]
            for f in glass_:
                cut += [f[0], f[1]]
            cut.append(L)
            for x, y in zip(cut[:-1], cut[1:]):
                if y - x < .02:
                    continue
                g = any(abs(x - f[0]) < 1e-9 and abs(y - f[1]) < 1e-9 for f in glass_)
                if g:
                    parts.append(dict(kind="curtain", s0=x, s1=y, stations=[round(q - x, 3) for q in st if x - .06 <= q <= y + .06], windows=[], depth=depth or .15))
                else:
                    W = [(p - x, q - x) for p, q in free if p >= x - 1e-6 and q <= y + 1e-6]
                    t = max(thick, key=thick.get) if thick else depth or .3
                    parts.append(dict(kind="punched", s0=x, s1=y, stations=[], windows=W, depth=t))
            for p in parts:
                p.update(a=a + fr.u * p.pop("s0"), b=a + fr.u * p.pop("s1"), edge=i, normal=-fr.n)
                p["len"] = math.dist(p["a"], p["b"])
                s.runs.append(p)
        # doors that stand in these lines
        s.doors_in_runs()

    def even_posts(s, st, L, B):
        """two posts on one spot are one (a corner has a post in either front); a post that a wall behind it hides stands where the even distances want it"""
        out = []
        for x in sorted(st):
            if out and x - out[-1][-1] < .11:
                out[-1].append(x)
            else:
                out.append([x])
        # the first and last one belong to the corner: what is nearest to the end counts
        x = [q[0] if q[0] < .11 else q[-1] if q[-1] > L - .11 else sum(q) / len(q) for q in out]
        d = np.diff(x)
        if len(d) > 4:
            m = float(np.median(d))
            if (np.abs(d - m) < .03).mean() > .6:
                for a, e in zip(x[:-1], d):
                    k = int(round(e / m))
                    if 2 <= k <= 3 and abs(e - k * m) < .04:
                        x = x + [a + e * j / k for j in range(1, k)]
        return sorted(float(v) for v in x)

    def doors_in_runs(s):
        for d in s.D:
            fr = Frame(d["deg"])
            c_ = fr.back([[(d["ua"] + d["ub"]) / 2, (d["v0"] + d["v1"]) / 2]])[0]
            for r in s.runs:
                u = unit(r["b"] - r["a"])
                x, y = (c_ - r["a"]) @ u, (c_ - r["a"]) @ left(u)
                if -.1 < x < r["len"] + .1 and -.15 < y < max(.45, r["depth"] + .1) and abs(abs(u @ fr.u) - 1) < 1e-3:
                    r.setdefault("doors", []).append((d, x))
                    d["run"] = r
                    break
