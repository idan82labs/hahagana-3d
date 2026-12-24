#!/usr/bin/env python3
"""L03_check - measures data/plan/L03.json and data/layouts/L03.json against brochure page 19 and tests the furniture.

    python3 L03_check.py                              page + ink + rules + models
    python3 L03_check.py page | ink | rules | edges   one of them (edges = only the furniture part of page)
    python3 L03_check.py models [office ...]          walls, pairs and door swings with cuts through the real models, every 25 mm
    python3 L03_check.py settle [office ...]          nearest free place of the chairs -> NUDGE in L03_data.py; run L03_build.py --drawn first

page   distance between the numbers and the ink of the 300-dpi raster (1 px = 2.1 cm)
         walls      middle between the two outlines of every wall, median over windows of 0.25 m, and separately at both ends
         doors      middle of the opening between its two jambs
         furniture  the edges of every drawn rectangle, except those that stand at a wall (walls have their own line above); edges without
                    a drawn line are listed
         chairs     best place of the symbol (correlation); of chairs under a counter only the visible part
ink    outlines of furniture and walls over which no line is drawn (chairs hide some table edges), drawn things that nothing in the files explains,
       laptop symbols against desks with a screen
rules  what must be true of the JSON: nothing in a wall, chairs look at a desk or table, one screen per desk with a laptop symbol, round tables full,
       zones cover the offices, shared shelter furniture complete"""
import json, math, sys
from collections import Counter
from pathlib import Path

import numpy as np
from shapely.geometry import LineString, Point, Polygon
from shapely.ops import unary_union

sys.path.insert(0, str(Path(__file__).resolve().parent))
import L03_data as D
import plantools as pt

PAGE, PEN = 19, .031
MODEL = json.loads((pt.DATA / "furniture.json").read_text())
P = json.loads((pt.DATA / "plan/L03.json").read_text())
Y = json.loads((pt.DATA / "layouts/L03.json").read_text())
PLANS = {k: v["plan"] for k, v in Y.items() if "plan" in v}
WALLS = [w for w in P["walls"] if w["id"].startswith("L03-")] + [w for q in PLANS.values() for w in q["walls"] if not w.get("h")]
ALL = {w["id"]: w for w in P["walls"] + WALLS}
DOORS = [d for d in P["doors"] if d["id"].startswith("L03-")] + [d for q in PLANS.values() for d in q["doors"]]
ROUND_OUT = .045                              # as in L03_build.py
FAIL = []


def frame(p, q):
    p, q = np.array(p, float), np.array(q, float)
    u = (q - p) / np.linalg.norm(q - p)
    return p, u, np.array((-u[1], u[0])), float(np.linalg.norm(q - p))


def dark(o, u, v, s, n):
    """darkness on the grid o + s u + n v"""
    s, n = np.asarray(s, float), np.asarray(n, float)
    return pt.sample(PAGE, o[0] + u[0] * s[:, None] + v[0] * n, o[1] + u[1] * s[:, None] + v[1] * n)


def report(name, rows, target):
    """rows: (what, deviation in m)"""
    e = np.array([abs(r[1]) for r in rows]) * 100
    print(f"{name:34s} {len(e):4d} measured   mean {e.mean():.1f}   95 % {np.percentile(e, 95):.1f}   max {e.max():.1f} cm   within {target * 100:.0f} cm: {int((e <= target * 100 + .05).sum())}")
    for r in sorted(rows, key=lambda r: -abs(r[1])):
        if abs(r[1]) > target + 5e-4:
            print("      ", r[0], f"{r[1] * 100:+.1f} cm")
    return {"n": len(e), "mean_cm": round(float(e.mean()), 2), "p95_cm": round(float(np.percentile(e, 95)), 2), "max_cm": round(float(e.max()), 2)}


# ------------------------------------------------------------------------------------------------------------------------- page
def wall_middle(w, blocked):
    """[(place along the wall, distance of the drawn middle line from the axis)] for windows of 0.25 m"""
    a, u, v, T = frame(w["a"], w["b"])
    x, out = np.arange(-.2, .2001, .002), []
    for s0 in np.arange(.03, T - .1, .25):
        s = np.arange(s0, min(T - .03, s0 + .25), .01)
        s = s[[not any(c <= q <= d for c, d in blocked) for q in s]]
        if len(s) < 8:
            continue
        y, e = np.median(dark(a, u, v, s, x), 0), []
        for q in (y[::-1], y):                         # from the middle outwards: last crossing of the half level behind the outline
            q, r = q[100:], x[100:]
            k = int(np.argmax(q[r < .115]))
            far = (r > r[k] + .02) & (r < r[k] + .07)
            base = float(q[far].min()) if far.any() else 0
            if q[k] - base < 35:
                break
            i = k
            while i < len(q) - 1 and q[i] > (q[k] + base) / 2:
                i += 1
            e.append(r[i])
        if len(e) == 2:
            out.append((float(s.mean()), (e[1] - e[0]) / 2))
    return out


def turned(windows):
    """a median hides a turned line: slope through the windows (Theil-Sen, so that a door leaf or a column beside the line does not count) and the
    larger distance at the two ends"""
    s, o = np.array(windows).T
    i, j = np.triu_indices(len(s), 1)
    k = float(np.median((o[j] - o[i]) / (s[j] - s[i])))
    c = float(np.median(o - k * s))
    return math.degrees(math.atan(k)), max(c + k * s[0], c + k * s[-1], key=abs)


def walls():
    rows, ends = [], []
    for w in WALLS:
        a, u, v, T = frame(w["a"], w["b"])
        cut = [((np.array(d["c"]) - a) @ u - d["w"] / 2 - .06, (np.array(d["c"]) - a) @ u + d["w"] / 2 + .06) for d in DOORS if d["wall"] == w["id"]]
        for o in ALL.values():
            g = pt.wall_poly(o).buffer(.03).intersection(LineString([w["a"], w["b"]])) if o is not w else None
            if g is not None and not g.is_empty and g.geom_type == "LineString":
                s = [(np.array(c) - a) @ u for c in g.coords]
                cut.append((min(s) - .03, max(s) + .03))
        m = wall_middle(w, cut)
        if m:
            rows.append((w["id"], float(np.median([o for _, o in m]))))
        if len(m) > 2:
            t, o = turned(m)
            ends.append((f"{w['id']} turned {t:+.2f} degrees", o))
    return rows, ends


def doors():
    """the opening is the longest light stretch on the wall axis around the door"""
    rows = []
    for d in DOORS:
        w = ALL[d["wall"]]
        a, u, v, T = frame(w["a"], w["b"])
        c, s = (np.array(d["c"]) - a) @ u, np.arange(-d["w"] / 2 - .22, d["w"] / 2 + .22, .0025)
        y = np.median(dark(a, u, v, c + s, np.array((-.25, 0, .25)) * w["t"]), 1)
        lv, best, i = (np.percentile(y, 97) + np.percentile(y, 10)) / 2, (0, 0, 0), 0
        while i < len(s):
            j = i
            while j + 1 < len(s) and y[i] < lv and y[j + 1] < lv:
                j += 1
            best = max(best, (s[j] - s[i], s[i], s[j]))
            i = j + 1
        if best[0] > .55 * d["w"] and best[1] > s[0] + .01 and best[2] < s[-1] - .01:
            rows.append((d["id"], (best[1] + best[2]) / 2))
        else:
            rows.append((d["id"] + " (one jamb)", min(abs(best[1] + d["w"] / 2), abs(best[2] - d["w"] / 2))))
    return rows


def peak(q, n):
    """offset of the drawn line in a profile across it, + = drawn further out; None without a line"""
    m = np.convolve(q, np.ones(5) / 5, "same") * (np.abs(n) <= .061)
    m = m * (1 - .3 * np.abs(n) / .061)                        # of two equal lines the nearer one
    if m.max() <= 9:
        return None
    i = int(np.argmax(m))
    j = np.abs(n - n[i]) < .0126
    z = np.clip(m[j] - .3 * m[i], 0, None)
    return -float((z * n[j]).sum() / z.sum())


def edges():
    rows, sizes, lost, turns = [], [], [], []
    solid = unary_union([pt.wall_poly(w) for w in P["walls"] + WALLS] + [pt.solid_poly(s) for s in P["solids"]] + [Polygon(P["outline"]).difference(Polygon(P["inner"]))])
    for o, L in D.ITEMS.items():
        for name, id, x, y, rot, w, d in L:
            c, s = math.cos(math.radians(rot)), math.sin(math.radians(rot))
            f = lambda u, v: (x + u * c - v * s, y + u * s + v * c)
            e, long_ = {}, None
            for k, (a, b) in dict(l=((-w / 2, d / 2), (-w / 2, -d / 2)), r=((w / 2, -d / 2), (w / 2, d / 2)), b=((-w / 2, -d / 2), (w / 2, -d / 2)), t=((w / 2, d / 2), (-w / 2, d / 2))).items():
                p, u, v, T = frame(f(*a), f(*b))           # v = inwards
                if solid.distance(Point((np.array(f(*a)) + f(*b)) / 2)) < .03:
                    continue
                n = np.arange(-.10, .1001, .0025)
                G = dark(p, u, v, np.arange(.06, T - .06, .01), n)
                q = np.clip(G - np.maximum(np.roll(G, 14, 1), np.roll(G, -14, 1)), 0, 90)
                m = peak(q.mean(0), n)
                if m is not None and (abs(m) < .03 or solid.boundary.distance(Point((np.array(f(*a)) + f(*b)) / 2 - v * m)) > .012):      # not the outline of a wall
                    e[k] = m
                    parts = [(i * .01, peak(q[i:i + 20].mean(0), n)) for i in range(0, len(q) - 19, 20)]
                    parts = [w_ for w_ in parts if w_[1] is not None]
                    if len(parts) > 3 and (long_ is None or T > long_[0]):
                        long_ = T, turned(parts)[0]
                if k not in e:
                    lost.append(f"{o} {name} {id} edge {k} at ({(f(*a)[0] + f(*b)[0]) / 2:.2f}, {(f(*a)[1] + f(*b)[1]) / 2:.2f})")
            tag = f"{o} {name}"
            if long_:
                turns.append((f"{tag} {id} {long_[0]:.2f} m", long_[1]))
            rows += [(f"{tag} edge {k}", e[k]) for k in e]
            for p, q, axis in (("l", "r", "width"), ("b", "t", "depth")):
                if p in e and q in e:
                    sizes.append((f"{tag} {axis}", e[q] + e[p]))
    for t in lost:
        print("       no line within 6 cm:", t)
    return rows, sizes, turns


def angles(name, rows):
    e = np.array([abs(r[1]) for r in rows])
    print(f"{name:34s} {len(e):4d} measured   mean {e.mean():.1f}   95 % {np.percentile(e, 95):.1f}   max {e.max():.1f} degrees   within 3 degrees: {int((e <= 3).sum())}")
    for r in sorted(rows, key=lambda r: -abs(r[1])):
        if abs(r[1]) > 3:
            print("      ", r[0], f"{r[1]:+.1f} degrees")


def chairs():
    """shift of every chair and lounge chair to the best place of its symbol.  Measured from the digitised place: the steps that keep the models
    clear of each other (D.NUDGE, larger circles at the round tables) are taken back first, page() says how large they are"""
    pt.templates(False)
    name = {"chair_task": "chair_task", "chair_visitor": "chair_meeting", "chair_meeting": "chair_meeting", "armchair_lounge": "armchair"}
    import cv2
    import shapely
    rows, turn = [], []
    drawn = {o: {(round(x + a, 3), round(y + b, 3)): (x, y) for (x, y), (a, b) in q.items()} for o, q in D.NUDGE.items()}
    tpl = {k: cv2.GaussianBlur(1 - cv2.imread(str(pt.TPL_DIR / f"{k}.png"), 0).astype(np.float32) / 255, (0, 0), 1.5) for k in set(name.values())}
    for off, q in PLANS.items():
        o = next(k for k in D.OFFICES if off.endswith("-" + k.zfill(2 if k.isdigit() else 3)))
        round_ = D.ROUND.get(o)
        over = [foot(i, .03) for i in q["items"] if i["id"].startswith("reception") or "reception" in i.get("note", "") or "bar " in i.get("note", "")]
        for it in q["items"]:
            if it["id"] not in name:
                continue
            T, (x, y), a0 = tpl[name[it["id"]]], it["p"], it["rot"]
            x, y = drawn.get(o, {}).get((x, y), (x, y))
            r = math.dist((x, y), round_[:2]) if round_ else 9
            if it["id"] == "chair_meeting" and r < 1:      # chairs of round tables stand a little further out than drawn
                q_ = round_[4] / (round_[4] + ROUND_OUT)
                x, y = round_[0] + (x - round_[0]) * q_, round_[1] + (y - round_[1]) * q_
            h, w = T.shape
            LX, LY = np.meshgrid((np.arange(w) + .5) / pt._TP - w / 2 / pt._TP, h / 2 / pt._TP - (np.arange(h) + .5) / pt._TP)
            hide = [g for g in over if g.distance(Point(x, y)) < .3]

            def score(dx, dy, da):
                c, s = math.cos(math.radians(a0 + da)), math.sin(math.radians(a0 + da))
                X, Y_ = x + dx + c * LX - s * LY, y + dy + s * LX + c * LY
                I = cv2.GaussianBlur(pt._ink_at(PAGE, X, Y_), (0, 0), 1.5)
                m = np.ones_like(I, bool)
                for g in hide:
                    m &= ~shapely.contains_xy(g, X, Y_)
                I, t = I[m], T[m]
                return float(((I - I.mean()) * (t - t.mean())).mean() / (I.std() * t.std() + 1e-6))

            def climb(b):
                for dp, da in ((.02, 4), (.01, 2), (.005, 1)):
                    for _ in range(3):
                        n = max([b] + [(score(b[1] + i * dp, b[2] + j * dp, b[3]), b[1] + i * dp, b[2] + j * dp, b[3]) for i in (-1, 0, 1) for j in (-1, 0, 1)])
                        n = max([n] + [(score(*n[1:3], n[3] + k * da), *n[1:3], n[3] + k * da) for k in (-1, 1)])
                        if n[0] <= b[0]:
                            break
                        b = n
                return b
            best = climb((score(0, 0, 0), 0, 0, 0))
            if best[0] < .7:                               # crossed by a table edge, or really somewhere else
                far = climb(max((score(i * .04, j * .04, 0), i * .04, j * .04, 0) for i in range(-2, 3) for j in range(-2, 3)))
                best = far if far[0] > best[0] + .1 else best
            rows.append((f"{off} {it['id']} {it['p']} (score {best[0]:.2f})", math.hypot(*best[1:3])))
            turn.append((rows[-1][0], best[3]))
    return rows, turn


def page():
    m, s = walls()
    out = {"walls": report("walls: axis", m, .03), "wall_ends": report("walls: axis at the ends", s, .03), "doors": report("doors: middle of the opening", doors(), .04)}
    m, s, t = edges()
    out["furniture"] = report("furniture: free edges", m, .05)
    out["furniture_size"] = report("furniture: width, depth", s, .05)
    angles("furniture: direction", t)
    c, t = chairs()
    out["chairs"] = report("chairs: centre", c, .05)
    angles("chairs: direction", t)
    step = [math.hypot(*v) * 100 for q in D.NUDGE.values() for v in q.values()]
    print(f"       in the JSON {len(step)} of them stand beside the drawn place (mean {np.mean(step):.1f}, largest {', '.join(f'{v:.1f}' for v in sorted(step)[:-4:-1])} cm) and the "
          f"{sum(q[3] for q in D.ROUND.values())} at round tables {ROUND_OUT * 100:.1f} cm further out")
    return out


# -------------------------------------------------------------------------------------------------------------- both directions
def ink():
    """nothing invented, nothing forgotten: outlines without a drawn line, and drawn lines that nothing in the files explains.
    What it still lists was looked at one by one on the enlarged page and is right: sides of desks that the page leaves open (offices 9 and 14, one
    long desk of office 8), ends of pieces at a wall or column (kit, kit2, clo3, cabN, cabS1, cabE), the wedge beside s3, the back of shB beside its
    column, the end of C-N-screen; and as ink the lines that cross in the corners of two runs, the slanted end of cabE and a door handle"""
    import cv2
    import shapely
    turn = lambda x, y, rot, w, d: Polygon([(x + u * math.cos(math.radians(rot)) - v * math.sin(math.radians(rot)), y + u * math.sin(math.radians(rot)) + v * math.cos(math.radians(rot)))
                                            for u, v in ((-w / 2, -d / 2), (w / 2, -d / 2), (w / 2, d / 2), (-w / 2, d / 2))])
    around = lambda x, y, r, n, a0: [(x + r * math.cos(math.radians(a0 + 360 / n * i)), y + r * math.sin(math.radians(a0 + 360 / n * i)), a0 + 360 / n * i + 90) for i in range(n)]
    seats = {o: [(x, y, r, .72) for _, x, y, r in D.CHAIRS.get(o, ())] + [(x, y, r, .86) for x, y, r in D.LOUNGE.get(o, ())] for o in D.OFFICES}
    for o, (x, y, dia, n, r, a0) in D.ROUND.items():
        seats[o] += [(*c, .7) for c in around(x, y, r, n, a0)]
    for o, ((_, x, y, w, d), xs, (ys, yn), (xw, xe)) in D.LONG.items():
        seats[o] += [(c, q, 0, .7) for c in xs for q in (ys, yn)] + [(c, y, 0, .7) for c in (xw, xe)]
    walls = {w["id"]: pt.wall_poly(w) for w in ALL.values()}
    solids = [pt.solid_poly(s) for s in P["solids"]] + [Polygon(P["outline"]).difference(Polygon(P["inner"]))]
    out = []

    def gaps(what, p, q, skip, least, level):
        """longest part of the line p-q without ink; skip(points) = where none is expected"""
        o, u, v, T = frame(p, q)
        s = np.arange(.03, T - .03, .01)
        if len(s) < 8:
            return
        A = o + u * s[:, None]
        G, wide = dark(o, u, v, s, np.arange(-.03, .0301, .005)), dark(o, u, v, s, np.arange(-.15, .1501, .01))
        bare = ~((G.max(1) - np.percentile(wide, 25, 1) > level) | skip(A))
        run = np.diff(np.flatnonzero(np.concatenate(([True], ~bare, [True]))))
        if run.max() > least * 100:
            i = int(np.flatnonzero(np.concatenate(([True], ~bare, [True])))[int(run.argmax())])
            a, b = A[i], A[i + int(run.max()) - 2]
            out.append(f"no line over {run.max() * .01:.2f} of {T:.2f} m: {what} ({a[0]:.2f}, {a[1]:.2f}) - ({b[0]:.2f}, {b[1]:.2f})")

    solid = unary_union(list(walls.values()) + solids)
    for o, L in D.ITEMS.items():
        hide = unary_union([Point(c[:2]).buffer(.42) for c in seats[o]])
        for name, id, x, y, rot, w, d in L:
            c = list(turn(x, y, rot, w, d).exterior.coords)
            for a, b in zip(c, c[1:]):
                gaps(f"{o} {name}", a, b, lambda A: shapely.dwithin(solid, shapely.points(A), .035) | shapely.intersects_xy(hide, *A.T), .15, 7)
    for w in ALL.values():
        if (w.get("h") or 9) < 1.6:
            continue
        o, u, v, T = frame(w["a"], w["b"])
        near = unary_union([q for i, q in walls.items() if i != w["id"] and q.distance(walls[w["id"]]) < .06] + [q for q in solids if q.distance(walls[w["id"]]) < .06])
        open_ = [(np.array(d["c"]), d["w"] / 2 + .06) for d in P["doors"] + DOORS if d["wall"] == w["id"]]
        for side in (w["t"] / 2, -w["t"] / 2):
            gaps(w["id"], o + v * side, o + v * side + u * T, lambda A: shapely.dwithin(near, shapely.points(A), .05) | np.any([np.abs((A - c) @ u) < r for c, r in open_] or [np.zeros(len(A), bool)], axis=0), .09, 14)
    # the other way round: everything known is painted over, the rest is listed
    ppm, x0, y1 = 60, -.5, 38.7
    I = cv2.cvtColor(pt.crop(PAGE, x0, -.5, 71.5, y1, ppm), cv2.COLOR_BGR2GRAY)
    left = ((cv2.medianBlur(I, 51).astype(int) - I) > 26).astype(np.uint8)
    rooms = np.zeros_like(left)

    def paint(img, g, value):
        for q in getattr(g, "geoms", [g]):
            if q.geom_type == "Polygon" and not q.is_empty:
                cv2.fillPoly(img, [np.int32(np.round((np.array(c.coords) - (x0, y1)) * (ppm, -ppm) * 16)) for c in (q.exterior, *q.interiors)], value, shift=4)
    line = lambda g, r=.045: g.buffer(r).difference(g.buffer(-r))
    known = [q.buffer(.05) for q in walls.values()] + [q.buffer(.05) for q in solids]
    for d in P["doors"] + DOORS:
        for h, shut, wide in pt.door_swing(d) if d.get("hinge") else ():
            a, b = (math.atan2(q[1] - h[1], q[0] - h[0]) for q in (shut, wide))
            turned = (b - a + math.pi) % (2 * math.pi) - math.pi
            known.append(Polygon([h] + [(h[0] + math.dist(h, wide) * math.cos(a + turned * k / 24), h[1] + math.dist(h, wide) * math.sin(a + turned * k / 24)) for k in range(25)]).buffer(.07))
    for o, L in D.ITEMS.items():
        known += [line(turn(*i[2:])) for i in L]
        known += [Point(D.SINK[o]).buffer(.62)] if o in D.SINK else []
    known += [turn(x, y, r, s, s) for q in seats.values() for x, y, r, s in q]
    known += [line(Point(x, y).buffer(dia / 2)) for q in D.SMALL.values() for x, y, dia in q] + [line(Point(q[:2]).buffer(q[2] / 2)) for q in D.ROUND.values()]
    known += [line(turn(q[0][1], q[0][2], 0, *q[0][3:])) for q in D.LONG.values()]
    known += [turn(*f["p"], f["rot"], *(f.get("wd") or (.95, .6))).buffer(.06) for f in P["fixtures"]]
    for r in P["rooms"]:
        if r["id"].startswith("L03-") and r["kind"] == "office":
            paint(rooms, Polygon(r["poly"], r.get("holes") or ()).buffer(-.04), 1)
    for g in known:
        paint(left, g, 0)
    n, lab, st, _ = cv2.connectedComponentsWithStats(cv2.morphologyEx(left & rooms, cv2.MORPH_CLOSE, np.ones((5, 5), np.uint8)), connectivity=8)
    desks = {f"{o} {i[0]}": turn(*i[2:]) for o, L in D.ITEMS.items() for i in L if i[1] in ("desk_bench", "desk_exec")}
    laptops = Counter()
    for x, y, w, h, area in st[1:]:
        if area < 14 and max(w, h) < 9:
            continue
        c = Point(x0 + (x + w / 2) / ppm, y1 - (y + h / 2) / ppm)
        desk = next((k for k, q in desks.items() if q.contains(c)), None)
        if desk and area > 150 and .25 < max(w, h) / ppm < .75:
            laptops[desk] += 1
        else:
            out.append(f"not explained: {w / ppm:.2f} x {h / ppm:.2f} m of ink at ({c.x:.2f}, {c.y:.2f})")
    screens = {k for k in desks if k.split()[1] not in D.NO_SCREEN.get(k.split()[0], ())}
    print(f"ink: {sum(len(L) for L in D.ITEMS.values())} pieces, {len(ALL)} walls; {sum(laptops.values())} laptop symbols on {len(laptops)} desks, {len(screens)} desks with a screen"
          f"{'' if set(laptops) == screens else ' - NOT THE SAME: ' + ', '.join(sorted(set(laptops) ^ screens))}")
    for t in out:
        print("      ", t)


# ------------------------------------------------------------------------------------------------------------------------ rules
def foot(it, grow=0.):
    """floor area of the real model, stretched or scaled like the renderer does"""
    m = MODEL[it["id"]]
    x0, y0, x1, y1 = (v * it.get("s", 1) for q in m["bbox"] for v in q[:2])
    if it.get("wd") and m.get("stretch"):
        x0, x1 = -it["wd"][0] / 2, it["wd"][0] / 2
        if m["stretch"] == "wd":
            y0, y1 = -it["wd"][1] / 2, it["wd"][1] / 2
    elif it.get("wd"):
        w, d = 2 * max(-x0, x1), 2 * max(-y0, y1)
        k = math.sqrt(it["wd"][0] / w * it["wd"][1] / d) if abs(it["wd"][0] / w - 1) > .06 else 1
        x0, y0, x1, y1 = x0 * k, y0 * k, x1 * k, y1 * k
    c, s = math.cos(math.radians(it.get("rot", 0))), math.sin(math.radians(it.get("rot", 0)))
    return Polygon([(it["p"][0] + x * c - y * s, it["p"][1] + x * s + y * c) for x, y in ((x0, y0), (x1, y0), (x1, y1), (x0, y1))]).buffer(grow, join_style=2)


def fail(*t):
    FAIL.append(" ".join(str(q) for q in t))


def rules():
    shell = [(w["id"], pt.wall_poly(w)) for w in P["walls"] if pt.full_height(w)] + [(s["id"], pt.solid_poly(s)) for s in P["solids"]]
    outside = Polygon(P["outline"]).buffer(1).difference(Polygon(P["inner"]))
    room = {r["id"]: Polygon(r["poly"], r.get("holes") or []) for r in P["rooms"]}
    n = Counter()
    for off, q in PLANS.items():
        o = next(k for k in D.OFFICES if off.endswith("-" + k.zfill(2 if k.isdigit() else 3)))
        solid = [s for s in shell if s[1].distance(room[off]) < .3] + [("facade", outside)] + [(w["id"], pt.wall_poly(w)) for w in q["walls"]]
        I = q["items"]
        tops = [(i, foot(i)) for i in I if i["id"].startswith(("desk_", "table_", "reception", "side_table", "lobby_side"))]
        for it in I:
            n[it["id"]] += 1
            f = foot(it)
            for i, g in solid:
                if i != it.get("around") and it["id"] != "pc_monitor" and f.intersection(g).area > 2e-4:
                    A, lo = bits(it)                       # its box does; and the real outline?
                    e = deep(A, window(lo, A.shape, (), [g]))
                    if e > .006:
                        fail(off, it["id"], it["p"], "stands in", i, f"{e * 100:.1f} cm")
            if it["id"] in ("chair_task", "chair_meeting", "chair_visitor"):
                a = math.radians(it["rot"] + 90)
                ray = LineString([it["p"], (it["p"][0] + .8 * math.cos(a), it["p"][1] + .8 * math.sin(a))])
                hit = [t for t, g in tops if ray.intersects(g) and not t["id"].startswith(("side", "lobby"))]
                if not hit and (off, it["id"]) not in WAITING:
                    fail(off, it["id"], it["p"], "looks at no desk or table")
                if it["id"] == "chair_task" and hit and min(abs((it["rot"] - t["rot"] + 180) % 360 - 180) for t in hit) > 12:
                    fail(off, "chair_task", it["p"], "is not on the user's side of its desk")
        # one screen on every desk, except the ones without symbol
        desks, screens = [i for i in I if i["id"] in ("desk_exec", "desk_bench")], [i for i in I if i["id"] == "pc_monitor"]
        for t in desks:
            on = [m for m in screens if foot(t).contains(Point(m["p"]))]
            n["desks"] += 1
            n["screens"] += len(on)
            if len(on) != 1:
                n["desks without screen"] += 1
            elif abs((on[0]["rot"] - t["rot"] + 180) % 360 - 180) > .1:
                fail(off, "screen", on[0]["p"], "is turned away")
        if sum(1 for t in desks if not any(foot(t).contains(Point(m["p"])) for m in screens)) != len(D.NO_SCREEN.get(o, ())):
            fail(off, "screens and desks do not match")
        seats = sum(i["id"] == "chair_meeting" for i in I)
        want = (D.ROUND[o][3] if o in D.ROUND else 0) + (2 * len(D.LONG[o][1]) + 2 if o in D.LONG else 0)
        if seats != want:
            fail(off, f"{seats} meeting chairs, {want} drawn")
        # zones + partitions = office
        z = [Polygon(t["poly"], t.get("holes") or []) for t in q["zones"]]
        rest = room[off].difference(unary_union(z + [pt.wall_poly(w) for w in q["walls"]]).buffer(.004, join_style=2)).area
        if rest > .05 or sum(t.area for t in z) - unary_union(z).area > .02:
            fail(off, f"zones leave {rest:.2f} m2, overlap {sum(t.area for t in z) - unary_union(z).area:.2f} m2")
        n["zones"] += len(z)
    c = Counter(i["id"] for i in Y["common"]["items"])
    if not sum(v for k, v in c.items() if "table" in k) == 2 or not sum(v for k, v in c.items() if "chair" in k) == 20:
        fail("common", dict(c))
    print("rules:", len(FAIL), "findings;", ", ".join(f"{v} {k}" for k, v in sorted(n.items())), "; common", dict(c))
    for t in FAIL:
        print("  !!", t)


WAITING = {("L03-07", "chair_visitor"), ("L03-08", "chair_visitor"), ("L03-08a", "chair_visitor")}      # rows of chairs for visitors who wait


# ------------------------------------------------------------------------------------------------------------------------ models
RES, DZ = .002, .025                              # pixel and slice height
_rings, _bits = {}, {}


def rings(id):
    """{slice: outlines of the model between k*DZ and (k+1)*DZ}, cut from the finest LOD by L05_check.slices"""
    if id not in _rings:
        import L05_check as M
        q = {k: g.segmentize(.04) for k, g in M.slices(id).items()}
        _rings[id] = {k: [np.asarray(r.coords)[:-1] for h in getattr(g, "geoms", [g]) if h.geom_type == "Polygon" and not h.is_empty for r in (h.exterior, *h.interiors)] for k, g in q.items()}
    return _rings[id]


def bits(it):
    """the placed model as an image, bit k = slice k is filled (63 = everything above 1.6 m), and its corner on the grid of the building"""
    key = (it["id"], *it["p"], it.get("rot", 0), *it.get("wd", ()), it.get("z", 0), it.get("s", 1))
    if key not in _bits:
        import cv2
        m, wd, k = MODEL[it["id"]], it.get("wd"), it.get("s", 1.)
        (x0, y0, _), (x1, y1, _) = m["bbox"]
        h, d = np.array((max(-x0, x1), max(-y0, y1))), np.zeros(2)
        if wd and m.get("stretch"):                # src/render/glsl/uber_vertex.glsl.js
            d[0], d[1] = wd[0] / k / 2 - h[0], wd[1] / k / 2 - h[1] if m["stretch"] == "wd" else 0
        elif wd and abs(wd[0] / h[0] / 2 - 1) > .06:
            k = math.sqrt(wd[0] * wd[1] / h[0] / h[1] / 4)
        i = np.maximum(h - (m.get("border") or min(.14, .3 * h.min())), .3 * h)
        c, s = math.cos(math.radians(it.get("rot", 0))), math.sin(math.radians(it.get("rot", 0)))
        f = lambda v: ((np.sign(v) * np.where(np.abs(v) > i, np.abs(v) + d, np.abs(v) * (i + d) / i) * k) @ np.array(((c, s), (-s, c))) + it["p"]) / RES
        R = [(min(63, max(0, int((n + .5) * k + it.get("z", 0) / DZ))), [f(r) for r in q]) for n, q in rings(it["id"]).items() if q]
        lo = np.floor(np.min([r.min(0) for _, q in R for r in q], 0)).astype(int) - 3
        W, H = np.ceil(np.max([r.max(0) for _, q in R for r in q], 0)).astype(int) + 4 - lo
        out = np.zeros((H, W), np.uint64)
        for n, q in R:
            m = np.zeros((H, W), np.uint8)
            cv2.fillPoly(m, [np.int32(np.round((r - lo) * 16)) for r in q], 1, shift=4)
            out |= m.astype(np.uint64) << np.uint64(n)
        _bits[key] = out, lo
    return _bits[key]


def erode(A, n=1):
    for _ in range(n):
        E = A.copy()
        E[1:] &= A[:-1]
        E[:-1] &= A[1:]
        E[:, 1:] &= A[:, :-1]
        E[:, :-1] &= A[:, 1:]
        E[[0, -1]] = 0
        E[:, [0, -1]] = 0
        A = E
    return A


def window(lo, size, things, walls=()):
    """union of models and walls (all heights) in a window of the building grid"""
    import cv2
    H, W = size
    out = np.zeros((H, W), np.uint64)
    for A, a in things:
        x, y = a - lo
        u, v = slice(max(0, x), min(W, x + A.shape[1])), slice(max(0, y), min(H, y + A.shape[0]))
        if u.start < u.stop and v.start < v.stop:
            out[v, u] |= A[v.start - y:v.stop - y, u.start - x:u.stop - x]
    m = np.zeros((H, W), np.uint8)
    for g in walls:
        for q in getattr(g, "geoms", [g]):
            if q.geom_type == "Polygon" and not q.is_empty:
                cv2.fillPoly(m, [np.int32(np.round((np.asarray(r.coords)[:, :2] / RES - lo) * 16)) for r in (q.exterior, *q.interiors)], 1, shift=4)
    out[m > 0] = np.uint64(2 ** 64 - 1)
    return out


def deep(A, B):
    """how deep two images overlap: width of the widest place in m (outlines are good to about 6 mm)"""
    n = 0
    while (A & B).any():
        A, B, n = erode(A), erode(B), n + 1
    return max(0., (4 * n - 2) * RES / 2)


def models(only=()):
    """real models: nothing in a wall, no two objects in the same place, door leaves free"""
    shell = [(w["id"], pt.wall_poly(w)) for w in P["walls"] if pt.full_height(w)] + [(s["id"], pt.solid_poly(s)) for s in P["solids"]] + [("facade", Polygon(P["outline"]).buffer(.4).difference(Polygon(P["inner"])))]
    out, n = [], Counter()
    for off, q in PLANS.items():
        if only and off.split("-")[1].lstrip("0") not in only:
            continue
        solid, I = shell + [(w["id"], pt.wall_poly(w)) for w in q["walls"]], [i for i in q["items"] if i["id"] != "pc_monitor"]
        B = [bits(i) for i in I]
        box_ = [(b[1][0], b[1][1], b[1][0] + b[0].shape[1], b[1][1] + b[0].shape[0]) for b in B]
        tag = lambda i: f"{i['id']} ({i['p'][0]:.2f}, {i['p'][1]:.2f})"
        for k, i in enumerate(I):
            n["objects"] += 1
            A, lo = B[k]
            d = deep(A, window(lo, A.shape, (), [g for w, g in solid if w != i.get("around")]))
            if d > .006:
                out.append((off, "wall", tag(i), round(d, 3)))
            for j in range(k):
                if box_[j][0] < box_[k][2] and box_[k][0] < box_[j][2] and box_[j][1] < box_[k][3] and box_[k][1] < box_[j][3]:
                    n["pairs"] += 1
                    d = deep(A, window(lo, A.shape, [B[j]]))
                    if d > .006:
                        out.append((off, "pair", f"{tag(i)} / {tag(I[j])}", round(d, 3)))
        for t in q["doors"] + [t for t in P["doors"] if t.get("office") == off]:
            for h, cl, op in pt.door_swing(t):
                a0, a1 = (math.degrees(math.atan2(e[1] - h[1], e[0] - h[0])) for e in (cl, op))
                r = [h] + [(h[0] + math.dist(h, op) * math.cos(math.radians(a0 + ((a1 - a0 + 180) % 360 - 180) * s)), h[1] + math.dist(h, op) * math.sin(math.radians(a0 + ((a1 - a0 + 180) % 360 - 180) * s))) for s in np.linspace(0, 1, 13)]
                n["leaves"] += 1
                for k, i in enumerate(I):
                    if math.dist(i["p"], h) < 4:
                        d = deep(B[k][0], window(B[k][1], B[k][0].shape, (), [Polygon(r)]))
                        if d > .02:
                            out.append((off, "swing", t["id"], tag(i), round(d, 3)))
    for t in sorted(out, key=lambda t: (t[0], t[1], -t[-1])):
        print(*t)
    print("models:", dict(n), "findings:", dict(Counter(t[1] for t in out)))
    return out


def settle(only=(), far=.05):
    """smallest step that frees a chair from furniture, walls and other chairs; without a free place it stays where it is drawn, unless a step
    takes away 40 % of the overlap.  Only the staff of a reception desk may go up to 0.2 m, out of its drawer units"""
    shell = [pt.wall_poly(w) for w in P["walls"] if pt.full_height(w)] + [pt.solid_poly(s) for s in P["solids"]] + [Polygon(P["outline"]).buffer(.4).difference(Polygon(P["inner"]))]

    def search(i, near, solid, far):
        """(columns, rows, erosion n): 2 = overlap up to 6 mm = free"""
        N = int(round(far / RES))
        step = sorted(((a, b) for a in range(-N, N + 1) for b in range(-N, N + 1) if (a % 2 == b % 2 == 0 or max(abs(a), abs(b)) < 3) and math.hypot(a, b) <= N), key=lambda q: math.hypot(*q))
        A, lo = bits({**i, "p": i["was"]})
        M = window(lo - N, (A.shape[0] + 2 * N, A.shape[1] + 2 * N), near, [g for g in solid if g.distance(Point(i["was"])) < .5 + far])
        best = here = None                                             # here = overlap at the drawn place
        for n in (2, 3, 4, 6, 8, 11, 15, 20, 30, 45):
            E, F = erode(A, n), erode(M, n)
            y, x = np.nonzero(E)
            if not len(y):
                break
            E, y, x = E[y.min():y.max() + 1, x.min():x.max() + 1], y.min(), x.min()
            hit = lambda a, b: (E & F[N + b + y:N + b + y + E.shape[0], N + a + x:N + a + x + E.shape[1]]).any()
            here = n if here is None and not hit(0, 0) else here
            best = best or next(((a, b, n) for a, b in step if not hit(a, b)), None)
            if best and (best[2] == 2 or here):
                break
        best = best or (0, 0, 45)
        return (0, 0, here) if best[2] > 2 and here and best[2] > .6 * here else best

    for off, q in PLANS.items():
        no = off.split("-")[1].lstrip("0")
        if only and no not in only:
            continue
        solid = shell + [pt.wall_poly(w) for w in q["walls"]]
        I = [dict(i, was=i["p"]) for i in q["items"] if i["id"] != "pc_monitor"]
        move, left = {}, {}
        for turn in range(4):
            again = False
            for i in I:
                if not i["id"].startswith(("chair", "armchair")):
                    continue
                around = [j for j in I if j is not i and math.dist(i["was"], j["p"]) < .7 + math.hypot(*(j.get("wd") or MODEL[j["id"]]["size"][:2])) / 2]
                best = search(i, [bits(j) for j in around], solid, far)
                if best[2] > 2 and i["id"] == "chair_task" and any(j["id"].startswith("reception") for j in around):
                    best = search(i, [bits(j) for j in around], solid, .2)
                d = [round(v * RES, 3) + 0. for v in best[:2]]
                p = [round(a + b, 3) for a, b in zip(i["was"], d)]
                again |= p != i["p"]
                i["p"] = p
                move[tuple(i["was"])], left[tuple(i["was"])] = tuple(d), (i["id"], best[2])
            if not again:
                break
        move = {a: b for a, b in move.items() if b != (0, 0)}
        if move:
            print(f'    "{no}": {{' + ", ".join(f"({a[0]:.3f}, {a[1]:.3f}): ({b[0]:.3f}, {b[1]:.3f})" for a, b in move.items()) + "},", flush=True)
        for a, (id, n) in left.items():
            if n > 2:
                print(f"      # {id} {a}: still {(4 * n - 2) / 10:.1f} cm in something after {move.get(a, (0, 0))}", flush=True)


if __name__ == "__main__":
    what, only = (sys.argv[1:] or ["all"])[0], sys.argv[2:]
    if what in ("all", "page"):
        page()
    if what in ("all", "ink"):
        ink()
    if what == "edges":
        m, q, t = edges()
        report("furniture: free edges", m, .05)
        report("furniture: width, depth", q, .05)
        angles("furniture: direction", t)
    if what in ("all", "rules"):
        rules()
    if what in ("all", "models"):
        models(only)
    if what == "settle":
        settle(only)
