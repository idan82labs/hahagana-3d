"""plan - a recognised storey (floor.Floor) -> `status-plan/1`: what each area is, kinds of walls, ids, areas, all in the frame of the building."""
import math
import re

import cv2
import numpy as np
from scipy.ndimage import distance_transform_edt
from shapely.geometry import LineString, Point, Polygon, box
from shapely.ops import unary_union

import fixtures
import words
from floor import oriented
from geom import EMPTY, Frame, ccw, closed, join, left, mitre, multi, opened, polys, rect, unit

NAMES = {"office": ("משרד", "Office"), "lobby": ("מבואה", "Lobby"), "corridor": ("מסדרון", "Corridor"), "mamad": ("מרחב מוגן", "Shelter"), "wc": ("שירותים", "WC"), "wc_m": ("שירותי גברים", "WC men"),
         "wc_f": ("שירותי נשים", "WC women"), "wc_acc": ("שירותי נכים", "Accessible WC"), "stairs": ("מדרגות", "Stairs"), "shaft": ("פיר", "Shaft"), "utility": ("ארון שירות", "Service cupboard"),
         "balcony_shared": ("מרפסת", "Balcony"), "balcony_assigned": ("מרפסת", "Balcony"), "terrace": ("טרסה", "Terrace"), "retail": ("מסחר", "Retail"), "parking": ("חניה", "Parking"),
         "kitchen": ("מטבחון", "Kitchenette"), "management": ("ניהול", "Management"), "meeting": ("חדר ישיבות", "Meeting room"), "roof": ("גג", "Roof")}
WET = {"wc", "wc_m", "wc_f", "wc_acc"}
PUBLIC = {"lobby", "corridor", "stairs"}
R3 = lambda v: round(float(v), 3)


def named(t, he, en):
    """the names on the drawing; a language that is missing there gets the usual word for the kind (with the number of the room)"""
    if not t or not t["name"]:
        return he, en
    no = f" {t['no']}" if t["no"] and not re.search(r"\d", he + en) else ""
    nice = lambda x: x if re.search(r"[a-z]", x) else re.sub(r"[A-ZÀ-Þ][A-ZÀ-Þ]+", lambda m: m.group(0) if m.group(0) in KEEP else m.group(0).capitalize() if m.start() == 0 else m.group(0).lower(), x)
    return t["he"] or words.other(t["en"], words.TO_HE) or he + no, nice(t["en"]) or words.other(t["he"], words.TO_EN) or en + no


KEEP = {"WC", "VRF", "PV", "IT", "VIP", "HVAC", "UPS", "AHU", "MEP", "LV", "HV", "EV"}


class Places:
    """names for things that stand above each other on several floors: the same place gets the same name; `wish` = the name on the drawing"""

    def __init__(s, form, near=.8):
        s.form, s.near, s.at = form, near, []

    def __call__(s, p, wish=None):
        for n, q in s.at:
            if math.dist(p, q) < s.near:
                return n
        have = {n for n, _ in s.at}
        n = wish if wish and wish not in have else next(s.form(i) for i in range(999) if s.form(i) not in have)
        s.at.append((n, (float(p[0]), float(p[1]))))
        return n


class Plan:
    def __init__(s, floor, R=np.eye(2), t=(0, 0), level="L01", applies=None, side=None, registry=None, height=None, lowest=False):
        """height: of this storey (m, None = not known); lowest: nothing below it, so no holes in its floor"""
        s.height, s.lowest = height, lowest
        s.f, s.R, s.t, s.level, s.applies = floor, np.asarray(R, float), np.asarray(t, float), level, applies or [level]
        s.side = side or (lambda v: "NESW"[int(round(math.degrees(math.atan2(v[0], v[1])) / 90)) % 4])
        s.reg = registry or {"lift": Places(lambda i: f"E{i + 1}"), "stairs": Places(lambda i: f"{chr(65 + i % 26)}-stairs", 2.2)}
        s.ids, s.layouts = set(), {}

    # ---------------------------------------------------------------- coordinates and names
    def P(s, p):
        q = s.R @ np.asarray(p, float)[:2] + s.t
        return [R3(q[0]), R3(q[1])]

    def V(s, v):
        q = s.R @ np.asarray(v, float)
        return [R3(q[0]) + 0.0, R3(q[1]) + 0.0]

    def G(s, g):
        """a geometry in the frame of the building"""
        from shapely import affinity
        return affinity.affine_transform(g, [s.R[0, 0], s.R[0, 1], s.R[1, 0], s.R[1, 1], s.t[0], s.t[1]])

    def id(s, kind, p, unit_=.1):
        q = s.P(p)
        k = f"{kind}-{int(round(q[0] / unit_)):d}-{int(round(q[1] / unit_)):d}"
        n, i = k, 1
        while n in s.ids:
            i += 1
            n = f"{k}-{i}"
        s.ids.add(n)
        return n

    # ---------------------------------------------------------------- what the areas are
    def own_room(s, R):
        """a text too long for its small room stands across the wall, its middle perhaps in the corridor: the printed area says whose it is"""
        for r in R:
            for t in list(r["labels"]):
                a = t["area"]
                if not a or abs(a - r["area"]) < .15 * a:
                    continue
                x0, y0, x1, y1 = t["box"]
                over = Polygon([(x0, y0), (x1, y0), (x1, y1), (x0, y1)])
                Q = [q for q in R if q is not r and not any(x["area"] for x in q["labels"]) and abs(q["area"] - a) < max(.04 * a, .3) and q["poly"].distance(Point(t["at"])) < 1.2 and over.intersects(q["poly"])]
                if len(Q) == 1:
                    r["labels"].remove(t)
                    Q[0]["labels"].append(t)

    def reread(s, R):
        """areas read by OCR lose their point or a digit: 173 is 17.3 if the room is as large; 5 among areas like 55.0 says nothing"""
        if not s.f.sh.raw.get("outlines") and s.f.sh.source == "vector":
            return
        point = lambda t: any(re.search(r"\d\s?[.,]\s?\d", x) for x in t["lines"])
        T = [t for r in R for t in r["labels"] if t["area"]]
        most = any(map(point, T))                                # one sheet writes all its areas alike
        for r in R:
            for t in r["labels"]:
                a = t["area"]
                if not a or abs(a - r["area"]) < .12 * r["area"]:
                    continue
                if not point(t) and abs(a / 10 - r["area"]) < .1 * r["area"]:
                    t["area"] = round(a / 10, 2)
                elif most and not point(t):
                    s.f.asks.append(dict(key="area unread", what="a printed area could not be read for sure: what does it say?", many="{n} printed areas could not be read for sure ({on}): what do they say?", at=[round(float(v), 2) for v in t["at"]],
                                         short=f"read {a:g}, {r['area']:.0f} m2 found", assumed="left out", sure=.6, weight=1,
                                         answer='corrections.json: {"level": "…", "op": "set", "what": "room", "at": ["x", "y"], "value": {"area_printed": 12.5}}'))
                    t["area"] = None

    def what(s):
        f = s.f
        R = f.regions
        for i, r in enumerate(R):
            r["i"], r["area"] = i, r["poly"].area
            r["doors"], r["near"] = [], {}
            for k in ("inner", "part_of", "id"):
                r.pop(k, None)
        # which areas a door connects
        for d in f.D + [{**l["gap"], "lift": k} for k, l in enumerate(f.lifts)]:
            if d.get("cubicle"):
                continue
            fr = Frame(d["deg"])
            u, t = (d["ua"] + d["ub"]) / 2, d["v1"] - d["v0"]
            pair = []
            for v in (d["v0"] - .12, d["v1"] + .12):
                hit = None
                for k in (0, .1, .3):
                    q = Point(fr.back([[u, v + (k if v > d["v1"] else -k)]])[0])
                    hit = next((r["i"] for r in R if r["poly"].buffer(.03).contains(q)), None)
                    if hit is not None:
                        break
                pair.append(hit)
            d["joins"] = pair
            for a, b in (pair, pair[::-1]):
                if a is not None:
                    R[a]["doors"].append((d, b))
        s.own_room(R)
        s.reread(R)
        out = [r for r in f.runs]
        whole = sum(r["area"] for r in R)
        for r in R:
            edge = r["poly"].exterior
            r["facade"] = sum(edge.intersection(LineString([q["a"], q["b"]]).buffer(q["depth"] + .25, cap_style=2)).length for q in out if q["kind"] == "curtain" or q["windows"])
            L, w, _, _ = oriented(r["poly"])
            r["slim"] = r["area"] / max(.01, (r["poly"].length / 4) ** 2)             # 1 for a square, small for long or branched areas
            # a word that stands in much more than it can mean: the wall of the lobby was not found, the rest is an open plan
            W = [t for t in r["labels"] if not (t["kind"] in ("liftlobby", "lobby", "corridor") and r["area"] > max(150, .4 * whole) and (t["area"] or 0) < .5 * r["area"])]
            T = [t for t in W if t["kind"]]
            r["label"] = next((t for t in T if t["area"]), None) or next((t for t in W if t["area"] and t["name"]), None) or (T[0] if T else next((t for t in W if t["area"] or re.search(r"[A-Za-zא-ת]{3,}", t["name"])), None))
            t = r["label"]
            if t and bool(t["area"]) != bool(t["name"]):              # name and area stand a little apart: two labels, one room
                N = [q for q in r["labels"] if bool(q["area"]) == bool(t["name"]) and bool(q["name"]) == bool(t["area"]) and math.dist(q["at"], t["at"]) < 4 * max(q["h"], t["h"]) and (t["name"] or re.search(r"[A-Za-zא-ת]{2,}", q["name"]) and not words.DESCRIBES.search(q["name"]))]
                if N:
                    q = min(N, key=lambda q: math.dist(q["at"], t["at"]))
                    r["label"] = {**(t if t["name"] else q), "area": t["area"] or q["area"]}
            if r.get("open") and not (r["label"] and r["label"]["area"]):      # the word at a screen or parapet is not the name of the roof
                T = [t for t in r["labels"] if t["name"] and not re.search(r"\bh\s*=", " ".join(t["lines"])) and re.search(r"[A-Za-zא-ת]{3,}", t["name"])]
                r["label"] = next((t for t in T if t["kind"] in ("terrace", "roof", "balcony")), None)
            if r["label"] and not r["label"]["tag"]:              # a number of the room that stands apart from its name
                r["label"]["tag"] = next((t["tag"] for t in r["labels"] if t["tag"] and not t["name"] and len(t["lines"]) == 1 and re.search(r"\d[.\-]\d", t["tag"])), None)
            r["kind"], r["sure"] = None, .95
            k = r["label"] and r["label"]["kind"]
            if r.get("open"):                                      # on a roof, under the sky
                r["kind"], r["sure"] = ("terrace" if k in ("terrace", "balcony") else "utility"), .95 if r["label"] else .7
                continue
            crossed = [b for b in f.crossed if r["poly"].contains(Point(b["c"]))]
            small = [d for d, _ in r["doors"] if d.get("leaves") and d["leaves"][0] is not None and d["leaves"][0].r < .62 and not d.get("cubicle")]
            if r["lifts"] and r["area"] < 9 * len(r["lifts"]) + 6:
                r["kind"] = "lift"
            elif k == "lift":
                r["kind"] = "lift" if not r["doors"] or r["area"] < 9 else "lobby"
            elif r["stairs"] and r["area"] < 70 and k in (None, "stairs"):
                r["kind"] = "stairs"
            elif k == "stairs" and not r["stairs"]:
                r["kind"], r["sure"] = "stairs", .6
            elif k in ("liftlobby", "lobby"):
                r["kind"] = "lobby"
            elif k in ("balcony", "terrace"):
                r["kind"] = "terrace" if k == "terrace" else "balcony_shared"
            elif k in ("kitchen", "meeting"):
                r["inner"] = k                                     # shared by the storey or part of an office: known when its neighbours are
            elif k:
                r["kind"] = k
            elif crossed and sum(b["poly"].area for b in crossed) > .35 * r["area"]:
                r["kind"], r["sure"] = "shaft", .85
            elif not r["doors"] and r["area"] < 6 and r["facade"] < .5:
                r["kind"], r["sure"] = "shaft", .7
            elif r["area"] < 3.2 and r["facade"] < .5:
                r["kind"], r["sure"] = "utility", .8 if small else .6
        fronts = {x for r in R for d, _ in r["doors"] if d.get("lift") is not None for x in d["joins"] if x is not None and R[x]["kind"] != "lift"}
        for r in R:
            if r["kind"] is None and r["i"] in fronts and r["area"] < max(150, .4 * whole):      # larger: an open plan that the lifts lead straight into
                r["kind"], r["sure"] = "lobby", .85
        # no word in it, but walls thicker than anywhere else on all sides, and one door: a shelter
        thick = unary_union([Frame(w["deg"]).box(w["f0"], w["f1"], w["v0"], w["v1"]) for w in f.S if w["t"] > .235])
        safe = []
        for r in R:
            D = [d for d, _ in r["doors"] if d.get("lift") is None]
            if r["kind"] is None and not (r["label"] and r["label"]["name"]) and 5 < r["area"] < 60 and 1 <= len(D) <= 2 and r["facade"] < .4 * r["poly"].exterior.length and r["poly"].geom_type == "Polygon" and not thick.is_empty:
                edge = Polygon(r["poly"].exterior).buffer(.05, join_style=2).exterior.difference(unary_union([Frame(d["deg"]).box(d["ua"], d["ub"], d["v0"], d["v1"]).buffer(.12) for d in D] + [f.gap_box(w).buffer(.12) for w in f.windows]))
                if edge.intersection(thick.buffer(.02)).length > .93 * edge.length:
                    safe.append(r)
        if 0 < len(safe) <= max(1, .12 * len(R)):
            for r in safe:
                r["kind"], r["sure"] = "mamad", .6
        # a text that lies across an inner wall: the name in one room, the printed area in the next; it is one unit if both together are as large as printed
        for r in R:
            t = r["label"]
            if t and t["area"] and not t["name"] and "inner" not in r:
                Q = [(min(abs(q[k] + r[k] - t["area"]) for k in ("gross", "area")), q["i"]) for q in R if q is not r and q["label"] and q["label"]["name"] and not q["label"]["area"] and q["kind"] in (None, "office", "retail") and q["poly"].distance(r["poly"]) < .35
                     and math.dist(q["label"]["at"], t["at"]) < 8 * max(q["label"]["h"], t["h"])]
                if Q and min(Q)[0] < .06 * t["area"] and abs(r["gross"] - t["area"]) > .1 * t["area"]:
                    q = R[min(Q)[1]]
                    q["label"] = {**q["label"], "area": t["area"]}
                    r["label"], r["kind"], r["sure"], r["part_of"] = None, q["kind"] or "office", .9, q["i"]
        near = lambda r: [R[b]["kind"] for _, b in r["doors"] if b is not None]
        def total(x):
            return sum(q["gross"] for q in R if q["i"] == x or q.get("part_of") == x)

        def join_units(named=False):
            """what only a unit leads into belongs to it; a printed area says whether it is counted in"""
            moved = True
            while moved:
                moved = False
                for r in R:
                    if r["kind"] is not None or named != bool(r["label"] and r["label"]["area"]):
                        continue
                    b = {b for _, b in r["doors"] if b is not None and R[b]["kind"] is not None and R[b]["kind"] != "utility"}
                    if not b or not all(R[x]["kind"] == "office" for x in b):
                        continue
                    b = {R[i].get("part_of", i) for i in b}
                    miss = {x: abs(total(x) + r["gross"] - A) - abs(total(x) - A) for x in b for A in [R[x]["label"] and R[x]["label"]["area"]] if A}
                    x = min(miss, key=miss.get) if miss else max(b, key=lambda i: R[i]["area"])
                    if r["label"] and r["label"]["area"] and miss.get(x, 1) >= 0:      # it has an area of its own that the unit does not count
                        r["kind"], r["sure"], moved = {"kitchen": "utility", "meeting": "meeting"}.get(r.get("inner"), "utility"), .9, True
                    elif miss and miss[x] > 0 and r["facade"] > 1.2 and any(q is None or R[q]["kind"] is None for _, q in r["doors"]):
                        continue
                    else:
                        r["kind"], r["sure"], r["part_of"], moved = "office", .9 if miss.get(x, 1) < 0 else .7, x, True
        def fit_printed():
            """an area without a name beside a unit that lacks just as much of its printed size belongs to it, even if it has a door of its own to the corridor"""
            while True:
                best = None
                for r in R:
                    if r["kind"] is not None or "inner" in r or r["label"] and r["label"]["area"]:
                        continue
                    near_ = {b for _, b in r["doors"] if b is not None} | {q["i"] for q in R if q is not r and q["poly"].distance(r["poly"]) < .3 and r["poly"].buffer(.3).intersection(q["poly"].exterior).length > 1.5}
                    for x in {R[i].get("part_of", i) for i in near_ if R[i]["kind"] in ("office", "retail")}:
                        A = R[x]["label"] and R[x]["label"]["area"]
                        if A and total(x) < .88 * A and abs(total(x) + r["gross"] - A) < .05 * A and (best is None or abs(total(x) + r["gross"] - A) / A < best[0]):
                            best = (abs(total(x) + r["gross"] - A) / A, r, x)
                if best is None:
                    return
                _, r, x = best
                r["kind"], r["sure"], r["part_of"] = R[x]["kind"], .85, x
        join_units()
        join_units(True)
        fit_printed()
        # areas with a front that a public area leads into are units
        below = s.level.startswith("B")                              # under the ground nothing is an office that is not called one
        for r in R:
            if not below and r["kind"] is None and "inner" not in r and r["facade"] > 1.2 and r["area"] > 7 and (r["area"] > 45 or set(near(r)) & {"lobby", "corridor", "stairs", None} or not near(r)):
                r["kind"], r["sure"] = "office", .6
        join_units()
        join_units(True)
        for r in R:
            if r["kind"] is not None:
                continue
            n = near(r)
            if "inner" in r:
                r["kind"] = "utility" if r["inner"] == "kitchen" else "meeting"
            elif "stairs" in n and r["area"] < 14:
                r["kind"], r["sure"] = "lobby", .6
            elif len(r["doors"]) >= 3 or r["slim"] < .45 and len(r["doors"]) >= 1:
                r["kind"], r["sure"] = "corridor", .6
            elif r["area"] < 12:
                r["kind"], r["sure"] = "utility", .4
            else:
                r["kind"], r["sure"] = ("parking" if below else "office") if r["area"] > 25 else "utility", .35
        for r in R:
            r["owner"] = r.get("part_of", r["i"]) if r["kind"] in ("office", "retail") else None

    def cut_walls(s):
        """a wall that runs on from the edge of an office into it is two walls: only the edge belongs to the building, the rest to the fit-out"""
        from shapely import contains_xy, prepare
        f = s.f
        R = f.regions
        G = [r["poly"].buffer(.02) for r in R]
        for g in G:
            prepare(g)

        def cut_at(w, x):
            """the line of a wall that ends or crosses here"""
            u = unit(w["b"] - w["a"])
            best = None
            for o in f.walls:
                if o is w or abs((o["deg"] - w["deg"] + 90) % 180 - 90) < 5:
                    continue
                d = unit(o["b"] - o["a"])
                c = u[0] * d[1] - u[1] * d[0]
                q = o["a"] - w["a"]
                y, z = (q[0] * d[1] - q[1] * d[0]) / c, (q[0] * u[1] - q[1] * u[0]) / c
                if abs(y - x) < .4 and -.4 < z < math.dist(o["a"], o["b"]) + .4 and (best is None or abs(y - x) < abs(best - x)):
                    best = y
            return x if best is None else best
        for k in range(len(f.walls)):
            w = f.walls[k]
            if w.get("kind"):
                w["inner"] = None
                continue
            u, L = unit(w["b"] - w["a"]), math.dist(w["a"], w["b"])
            x = np.linspace(.03, L - .03, max(3, int(L / .1)))
            own = []
            for q in (1, -1):
                P = w["a"] + np.outer(x, u) + left(u) * q * (w["t"] / 2 + .08)
                o = np.full(len(x), -2)                              # -2 in a wall, -1 not in an office
                for r, g in zip(R, G):
                    m = (o == -2) & contains_xy(g, P[:, 0], P[:, 1])
                    o[m] = -1 if r["owner"] is None else r["owner"]
                o[(o == -2) & ~contains_xy(f.outline.buffer(-.02), P[:, 0], P[:, 1])] = -1
                own.append(o)
            a, b = own
            st = np.where((a == -2) & (b == -2), -9, np.where(a == -2, b, np.where(b == -2, a, np.where(a == b, a, -1))))
            known = np.flatnonzero(st != -9)
            if not len(known):
                w["inner"] = None
                continue
            st = st[known[np.abs(np.subtract.outer(np.arange(len(st)), known)).argmin(1)]]
            # stretches of one kind; very short ones follow their neighbours
            E = [0, *(np.flatnonzero(np.diff(st)) + 1), len(st)]
            runs = [[x[i] if i else 0.0, x[j - 1] if j < len(st) else L, int(st[i])] for i, j in zip(E[:-1], E[1:])]
            runs = [r for r in runs if r[1] - r[0] > .35] or [max(runs, key=lambda r: r[1] - r[0])]
            out = [runs[0]]
            for r in runs[1:]:
                if r[2] == out[-1][2]:
                    out[-1][1] = r[1]
                else:
                    c = cut_at(w, (out[-1][1] + r[0]) / 2)
                    out[-1][1], r[0] = c, c
                    out.append(r)
            out[0][0], out[-1][1] = 0.0, L
            a0 = w["a"].copy()
            new = [k] + list(range(len(f.walls), len(f.walls) + len(out) - 1))
            for i, (p, q, o) in zip(new, out):
                v = dict(w, a=a0 + u * p, b=a0 + u * q, inner=o if o >= 0 else None)
                if i == k:
                    f.walls[k] = v
                else:
                    f.walls.append(v)
            if len(out) > 1:
                for d in [d for d in f.D if d.get("wall") == k] + [l["gap"] for l in f.lifts if l["gap"]["wall"] == k]:
                    c = Frame(d["deg"]).back([[(d["ua"] + d["ub"]) / 2, (d["v0"] + d["v1"]) / 2]])[0]
                    y = (c - a0) @ u
                    d["wall"] = next((i for i, (p, q, _) in zip(new, out) if y <= q), new[-1])

    # ---------------------------------------------------------------- areas
    def gross(s, res=.04):
        """areas to the middle of the walls and to the outer face: every bit of wall goes to the nearest room"""
        f = s.f
        x0, y0, x1, y1 = f.outline.buffer(.3).bounds
        W, H = int((x1 - x0) / res) + 1, int((y1 - y0) / res) + 1
        px = lambda c: np.round(((np.asarray(c, float)[:, :2] - (x0, y0)) / res - .5) * 256).astype(np.int32)
        lab, m = np.zeros((H, W), np.int32), np.zeros((H, W), np.uint8)
        cv2.fillPoly(m, [px(f.outline.exterior.coords)], 1, shift=8)
        for i, r in enumerate(f.regions):
            for p in polys(r["poly"]):
                cv2.fillPoly(lab, [px(q.coords) for q in (p.exterior, *p.interiors)], i + 1, shift=8)
        _, (iy, ix) = distance_transform_edt(lab == 0, return_indices=True)
        full = lab[iy, ix]
        n = np.bincount(full[m > 0].ravel(), minlength=len(f.regions) + 1)
        for i, r in enumerate(f.regions):
            r["gross"] = float(n[i + 1]) * res * res

    # ---------------------------------------------------------------- walls
    def wall_kinds(s):
        f = s.f
        R = f.regions
        tree = [(r["poly"].buffer(.02), r) for r in R]
        out = f.outline.buffer(-.02)

        def side(w, k, t):
            u = unit(w["b"] - w["a"])
            n = left(u) * k
            L = math.dist(w["a"], w["b"])
            seen = []
            for x in np.linspace(.06, .94, max(3, min(24, int(L / .4)))):
                p = Point(w["a"] + u * L * x + n * (w["t"] / 2 + .08))
                h = next((r for g, r in tree if g.contains(p)), None)
                seen.append((-1 if h.get("open") else h["i"]) if h else (-1 if not out.contains(p) else None))
            return seen
        def glassy(w):
            """most of it is a thin double line; where a door stands in it there is none"""
            g = Polygon(rect(w["a"], w["b"], w["t"]))
            gaps = unary_union([f.gap_box(d) for d in f.D if d.get("wall") is not None and f.walls[d["wall"]] is w])
            thin = sum(Frame(q["deg"]).box(q["u0"], q["u1"], q["v0"], q["v1"]).intersection(g).area for q in f.thin)
            return thin > .5 * g.difference(gaps).area
        for w in f.walls:
            A, B = side(w, 1, 0), side(w, -1, 0)
            w["sides"] = (A, B)
            if w.get("kind"):
                continue
            ka = {R[i]["kind"] if i >= 0 else "out" for i in A if i is not None}
            kb = {R[i]["kind"] if i >= 0 else "out" for i in B if i is not None}
            both, t = ka | kb, w["t"]
            n_out = max(sum(i == -1 for i in A), sum(i == -1 for i in B)) / max(1, len(A))
            if t < .13 and all(i in (-1, None) for i in A + B) and not f.outline.buffer(.02).contains(Point((w["a"] + w["b"]) / 2)):
                k = "parapet"                                       # outside: the rail of a balcony
            elif w["inner"] is not None:
                k = "partition_glass" if glassy(w) else "partition"
            elif n_out > .5:
                k = "ext_solid"
            elif not both & (WET | {"shaft", "lift", "mamad"}) and glassy(w):
                k = "partition_glass"
            elif "mamad" in both and t > .17:
                k = "mamad"
            elif t > .15 and both & {"lift", "stairs", "shaft"}:
                k = "core"
            elif both & WET and t < .16:
                k = "wc"
            elif "shaft" in both and t < .16:
                k = "shaft"
            elif "office" in both or "retail" in both:
                k = "demising"
            elif t > .15:
                k = "core"
            else:
                k = "partition"
            w["kind"] = k

    # ---------------------------------------------------------------- the file
    def build(s):
        f = s.f
        s.gross()
        s.what()
        s.cut_walls()
        s.wall_kinds()
        for b in f.boards:
            b.pop("id", None)
        R = f.regions
        d = {"schema": "status-plan/1", "level": s.level, "applies_to": s.applies, "built_by": "pipeline/recognise", "source": {"sheet": f.sh.name, "kind": f.sh.source, "per_m": round(f.sh.per_m, 5)}}
        ring = lambda g: ccw(s.G(g))
        d["outline"] = ring(f.outline)
        inner = s.inner_line()
        d["inner"] = ring(inner)
        # rooms
        rooms, n = [], 0
        offices = [r for r in R if r["kind"] == "office" and r.get("part_of") is None]
        called = [r["label"]["he"] or r["label"]["en"] for r in offices if r["label"] and r["label"]["name"]]
        for r in offices:
            t = r["label"]
            r["no"] = t and t["no"]
            if t and t["tag"] and not t["no"] and called.count(t["he"] or t["en"]) > 1:      # nine times "office": the number in the stamp tells them apart
                r["no"] = r["twin"] = t["tag"]
        nums = [r["no"] for r in offices if r["no"]]
        plain = all(x.isdigit() and int(x) < 100 for x in nums) and len(set(nums)) == len(nums)
        taken = {int(x) for x in nums} if plain else set()
        at = lambda r: s.P(r["label"]["at"] if r["label"] else r["poly"].representative_point().coords[0])
        k = 0
        for r in sorted(offices, key=lambda r: (round(at(r)[1] / 8), round(at(r)[0], 1))):
            if plain and r["no"]:
                j = int(r["no"])
            else:
                k += 1
                while k in taken:
                    k += 1
                j = k
            r["id"] = f"{s.level}-{j:02d}"
        for r in R:
            if r["kind"] == "stairs" and r["stairs"]:
                r["id"] = s.reg["stairs"](s.P(r["poly"].centroid.coords[0]))
                if r["id"] in s.ids:
                    r["id"] += "-2"
                s.ids.add(r["id"])
            elif r["kind"] != "lift" and "id" not in r and r.get("part_of") is None:
                r["id"] = s.id(r["kind"], r["poly"].representative_point().coords[0] if not r["label"] else r["label"]["at"], 1.0)
        parts = {}
        for r in R:
            if r["owner"] is not None:
                parts.setdefault(r["owner"], []).append(r)
        for i, Q in parts.items():                                   # an office of several rooms: one area, the partitions in it are its fit-out
            if len(Q) < 2:
                continue
            r = R[i]
            g = unary_union([q["poly"] for q in Q] + [Polygon(rect(w["a"], w["b"], w["t"])) for w in f.walls if w["inner"] == i])
            g = max(polys(opened(closed(g, .03), .05)), key=lambda p: p.area)
            r["rooms"], r["whole"] = [q for q in Q if q is not r], Polygon(g.exterior, [h for h in g.interiors if Polygon(h).area > .05])
            r["whole_gross"] = sum(q["gross"] for q in Q)
        solid = s.G(unary_union([Polygon(rect(w["a"], w["b"], w["t"])) for w in f.walls] + [p for p in (*f.free_columns, *f.rest, *(l["car"] for l in f.lifts)) if p.area > .012]))
        areas = [(r, s.G(r["poly"])) for r in R]                     # a floor has a hole only where something stands in it or another room lies in it
        for r in sorted(R, key=lambda r: r.get("id", "")):
            if r["kind"] == "lift" or r.get("part_of") is not None:
                continue
            he, en = NAMES.get(r["kind"], ("חדר", "Room"))
            t = r["label"]
            if r.get("open") and r["kind"] == "utility":
                he, en = NAMES["roof"]
            he, en = named(t, he, en)
            if r.get("twin"):
                he, en = f"{he} {r['twin']}", f"{en} {r['twin']}"
            g = s.G(r.get("whole", r["poly"]))
            c = ccw(g)
            o = {"id": r["id"], "kind": r["kind"], "name_he": he, "name_en": en, "area_printed": t["area"] if t else None, "poly": c}
            H = [ccw(q) for q in map(Polygon, g.interiors) if q.area > .01 and solid.intersection(q).area + sum(o.intersection(q).area for x, o in areas if x is not r) > .3 * q.area]
            if H:
                o["holes"] = H
            o.update(area_poly=round(Polygon(c, H).area, 2), label=s.P(t["at"] if t else r["poly"].representative_point().coords[0]), area_gross=round(r.get("whole_gross", r["gross"]), 1), sure=r["sure"])
            if o["area_printed"]:                                    # which area the printed number means
                o["area_rule"] = min(("net", o["area_poly"]), ("gross", o["area_gross"]), key=lambda q: abs(q[1] - o["area_printed"]))[0]
            if r.get("no"):
                o["no"] = r["no"]
            if t and t["tag"]:
                o["tag"] = t["tag"]
            if r.get("open") and r["kind"] != "terrace":
                o["open_air"] = True
            rooms.append(o)
        # walls
        rest = [p for p in f.rest if p.area > .012 and not s.grown(p)]
        W = []
        for w in f.walls:
            c = (w["a"] + w["b"]) / 2
            w["id"] = s.id(w["kind"], c)
            o = {"id": w["id"], "kind": w["kind"], "a": s.P(w["a"]), "b": s.P(w["b"]), "t": R3(w["t"]), "office": R[w["inner"]]["id"] if w["inner"] is not None else None, "sure": w["sure"]}
            if o["kind"] == "parapet":
                o["h"] = R3(w.get("h") or 1.1)
            (W if w["inner"] is None else s.lay(w["inner"])["walls"]).append(o)
        for b in f.boards:                                          # cubicles: low boards
            if "deg" in b:
                fr, v = Frame(b["deg"]), (b["v0"] + b["v1"]) / 2
                a_, b_ = fr.back([[b["u0"], v], [b["u1"], v]])
                t = b["v1"] - b["v0"]
            else:
                a_, b_, t = b["a"], b["b"], b["t"]
            b["id"] = s.id("cubicle", (a_ + b_) / 2)
            W.append({"id": b["id"], "kind": "wc", "a": s.P(a_), "b": s.P(b_), "t": R3(t), "office": None, "h": 2.05, "cubicle": True, "sure": .8})
        d["walls"] = W
        S, have = [], []
        for p in f.free_columns:
            L, w, _, c = oriented(p)
            if any(q.intersection(p).area > .5 * min(p.area, q.area) for q in have):
                continue
            have.append(p)
            full = p.area / (L * w)
            o = {"id": s.id("col", c), "kind": "column"}
            if full < .82 and abs(L - w) < .04 * L:
                o.update(c=s.P(c), r=R3(math.sqrt(p.area / math.pi)))
            else:
                o["poly"] = ring(p.minimum_rotated_rectangle if full > .985 else p)
            S.append(o)
        for p in rest:
            S.append({"id": s.id("core", p.representative_point().coords[0]), "kind": "core", "poly": ring(p)})
        d["solids"] = S
        s.no_wider_than_its_leaves()
        s.printed_sizes()
        # doors
        D = []
        for q in f.D:
            o = s.door(q)
            if q.get("tall"):
                o["h"] = R3(q["tall"])
            if q.get("wide"):
                o["w"] = R3(q["wide"])
            ks = [(R[i]["kind"], R[i].get("id")) if i is not None else ("out", None) for i in q.get("joins", (None, None))]
            for (k, i), (m, j) in (ks, ks[::-1]):                    # the way into an office: from a public area, else from outside
                if k in ("office", "retail") and m not in ("office", "retail", "utility", "shaft", "out"):
                    o["office"] = i
            q["out"] = o
            if q.get("wall") is not None and f.walls[q["wall"]]["kind"] == "partition_glass" and o["kind"] in ("single", "double"):
                o["kind"], o["h"] = "glass", o["h"] if q.get("tall") else 2.35
            i = None if q.get("wall") is None or q.get("cubicle") else f.walls[q["wall"]]["inner"]
            if i is not None:                                        # a door inside an office
                o.pop("office", None)
                s.lay(i)["doors"].append(o)
            elif not q.get("run"):                                   # doors in the front stand with their run
                D.append(o)
        for k_, l in enumerate(f.lifts):
            q = l["gap"]
            fr = Frame(q["deg"])
            l["id"] = s.reg["lift"](s.P(l["c"]))
            c = fr.back([[(q["ua"] + q["ub"]) / 2, (q["v0"] + q["v1"]) / 2]])[0]
            D.append({"id": f"d-{l['id']}", "kind": "elevator", "wall": f.walls[q["wall"]]["id"], "c": s.P(c), "w": R3(q["ub"] - q["ua"]), "h": 2.3, "hinge": None, "open_to": None, "lift": l["id"], "sure": .9})
        d["doors"] = D
        d["facade"] = s.runs()
        s.joints(d)
        d["stairs"] = [s.stair(t) for t in f.stairs if any(f.stairs.index(t) in r["stairs"] and r["kind"] == "stairs" for r in R)]
        d["elevators"] = [s.lift(l) for l in f.lifts]
        d["rooms"] = rooms
        d["fixtures"], d["symbols"], d["dims"] = s.fixtures(), [], []
        s.outer(d)
        S = []
        for q in getattr(f, "structures", []):                    # plant on a roof
            o = {"id": s.id(q["kind"], q["c"] if "c" in q else q["poly"].centroid.coords[0]), **{k: R3(v) if isinstance(v, float) else v for k, v in q.items() if k not in ("poly", "c")}}
            o.update({"c": s.P(q["c"])} if "c" in q else {"poly": ring(q["poly"])})
            S.append(o)
        if S:
            d["structures"] = S
        d["slab"] = {"outer": ring(max(polys(closed(unary_union([f.outline] + [b["poly"] for b in f.balconies]), .02)), key=lambda p: p.area)), "holes": s.holes(d)}
        return d

    def fixtures(s):
        """pans, basins, counters: `rot` 0 = the wall behind it lies to -y"""
        out, n = [], {}
        for o in fixtures.all_of(s.f):
            r = s.f.regions[o["room"]]
            r = s.f.regions[r["part_of"]] if r.get("part_of") is not None else r
            if not r.get("id"):
                continue
            b = s.R @ o["back"]
            k = f"{r['id']}.{o['id']}"
            n[k] = n.get(k, 0) + 1
            q = {"id": o["id"], "p": s.P(o["p"]), "rot": R3((math.degrees(math.atan2(b[1], b[0])) + 90) % 360), "room": r["id"], "uid": f"{k}.{n[k]}"}
            q["rot"] = 0.0 if q["rot"] > 359.95 else round(q["rot"]) if abs(q["rot"] - round(q["rot"])) < .06 else q["rot"]
            if o["id"] not in ("wc_pan", "urinal", "fridge") or r["kind"] == "wc_acc" and o["id"] == "wc_pan":
                q["wd"] = [R3(o["wd"][0]), R3(o["wd"][1])]
            out.append({**q, **({"assumed": True} if o.get("assumed") else {}), "sure": round(min(.95, o["good"]), 2)})
        return out

    def grown(s, p, most=.35):
        """a bit of wall left over at the end of a straight one (a cut corner, a slit beside a window): the wall runs on through it"""
        for w in s.f.walls:
            fr = Frame(w["deg"])
            u0, u1, v0, v1 = fr.local(p)
            (a, v), (b, _) = sorted((fr.to(w["a"]).tolist(), fr.to(w["b"]).tolist()))
            if v0 < v - w["t"] / 2 - .012 or v1 > v + w["t"] / 2 + .012 or v1 - v0 < .7 * w["t"]:
                continue
            if u0 >= a - .01 and u1 <= b + .01:
                return True
            if abs(u0 - b) < .03 and u1 - b < most and p.area > .6 * (u1 - u0) * w["t"]:
                w["b" if fr.to(w["b"])[0] > fr.to(w["a"])[0] else "a"] = fr.back([[u1, v]])[0]
                return True
            if abs(u1 - a) < .03 and a - u0 < most and p.area > .6 * (u1 - u0) * w["t"]:
                w["a" if fr.to(w["b"])[0] > fr.to(w["a"])[0] else "b"] = fr.back([[u0, v]])[0]
                return True
        return False

    def joints(s, d, most=.065):
        """a wall that ends a few centimetres before another one, a column or the glass of the front reaches it: no slits"""
        from shapely import STRtree
        W = d["walls"] + [w for o in s.layouts.values() for w in o["walls"]]
        box_ = lambda w: Polygon(rect(w["a"], w["b"], w["t"]))
        G = [(id(w), box_(w)) for w in W] + [(0, Polygon(o["poly"]) if o.get("poly") else Point(o["c"]).buffer(o["r"])) for o in d["solids"]]
        for r in d["facade"]:
            a, b = np.array(r["a"]), np.array(r["b"])
            n = left(unit(b - a)) * r["depth"] / 2
            G.append((0, Polygon(rect(a + n, b + n, r["depth"]))))
        tree = STRtree([g for _, g in G])
        for w in W:
            a, b = np.array(w["a"]), np.array(w["b"])
            for k, (p, u) in {"a": (a, unit(a - b)), "b": (b, unit(b - a))}.items():
                n = left(u) * w["t"] * .3
                e = Polygon([p - n - u * .004, p + n - u * .004, p + n + u * most, p - n + u * most])
                near = [G[i][1] for i in tree.query(e) if G[i][0] != id(w) and G[i][1].intersects(e)]
                near = polys(unary_union([g.intersection(e) for g in near])) if near else []
                if not near:                                          # nothing there, or it only touches at an edge
                    continue
                x = min(max(0.0, float(min((np.asarray(q.exterior.coords)[:, :2] - p) @ u))) for q in near)
                if x > .0015:
                    w[k] = [R3(v) for v in p + u * x]

    def no_wider_than_its_leaves(s):
        """a stub of wall or a pane beside the frame is too short to be a wall of its own: the opening ends at the leaf, not at the next wall"""
        for q in s.f.D:
            a, b = q["leaves"]
            if a is None or q.get("cubicle") or q.get("user") or q.get("run"):
                continue
            fr = Frame(q["deg"])
            lo, hi = sorted(float(fr.to(p)[0]) for p in ((a.c, b.c) if b else (a.c, a.p)))
            wall = lambda u0, u1: u1 - u0 > .15 and s.f.M.intersection(fr.box(u0, u1 - .05, q["v0"], q["v1"])).area > .5 * (u1 - u0 - .05) * (q["v1"] - q["v0"])
            if hi - lo > .5 and q["ua"] < lo and hi < q["ub"]:
                q["ua"], q["ub"] = lo - .04 if wall(q["ua"], lo) else q["ua"], hi + .04 if wall(hi + .05, q["ub"] + .05) else q["ub"]

    def printed_sizes(s):
        """width/height (and sill) written beside doors and windows -> `tall` of a door, `tops` of a run {window: (sill, head)}. The width has to fit"""
        C = []                                                       # (centre, width, normal, door | (run, window))
        for q in s.f.D:
            if not q.get("cubicle"):
                q.pop("tall", None), q.pop("wide", None)
                fr = Frame(q["deg"])
                C.append((fr.back([[(q["ua"] + q["ub"]) / 2, (q["v0"] + q["v1"]) / 2]])[0], q["ub"] - q["ua"], q, None))
        for r in s.f.runs:
            r["tops"] = {}
            u = unit(r["b"] - r["a"])
            for k, (x, y) in enumerate(r["windows"]):
                C.append((r["a"] + u * (x + y) / 2 - r["normal"] * r["depth"] / 2, y - x, r, k))
        rows, e_ = [], {}
        for i, t in enumerate(s.f.notes["sizes"]):
            for j, (c, w, o, k) in enumerate(C):
                e, d = abs(w - t["w"]), math.dist(c, t["at"])
                more = .06 if t.get("mark") else 0                  # a mark means one opening; the list may count its frame
                if d < 2.6 and e < (.07 if k is not None else .13) + more + .02 * w and (t["sill"] is None or k is not None or t["sill"] < .05):
                    rows.append((d + 4 * e, i, j))
                    e_[i, j] = e
        ti, cj = set(), set()
        for _, i, j in sorted(rows):
            if i in ti or j in cj:
                continue
            ti.add(i), cj.add(j)
            t, (_, _, o, k) = s.f.notes["sizes"][i], C[j]
            if k is None:
                o["tall"], o["wide"] = t["h"] if 1.6 < t["h"] < 6 else None, t["w"] if e_[i, j] < .1 else None
            elif t["sill"] is not None or t["h"] > 1.9:
                o["tops"][k] = (t["sill"] or 0.0, (t["sill"] or 0.0) + t["h"])
        # the lists of the set are a second witness: a mark without an opening of its size is an opening that was lost
        near = (s.f.outline or s.f.M).buffer(4)
        for i, t in enumerate(s.f.notes["sizes"]):
            if t.get("mark") and i not in ti and t["w"] < 6 and near.contains(Point(t["at"])):      # (wider: a whole curtain wall)
                s.f.asks.append(dict(key="marked", what=f"the list gives {t['mark']} a size of {t['w']:g} x {t['h']:g} m, but no opening of this size was found beside its mark: is a door or a window missing?",
                                     many="{n} marks of doors and windows stand beside no opening of the size in the list ({on}): is a door or a window missing there?", at=[round(float(v), 2) for v in t["at"]],
                                     short=f"{t['mark']}, {t['w']:g} x {t['h']:g} m", assumed="left out", sure=.4, weight=3,
                                     answer='corrections.json: {"level": "…", "op": "door", "at": ["x", "y"], "w": .9} or {"level": "…", "op": "window", "a": ["x", "y"], "b": ["x", "y"]}'))

    def lay(s, i):
        """the drawn fit-out of an office: partitions, doors, rooms (furniture is not read)"""
        k = s.f.regions[i]["id"]
        if k not in s.layouts:
            r = s.f.regions[i]
            Z = []
            for q in r.get("rooms", []):
                t = q["label"]
                what = q.get("inner") or t and {"wc": "wc", "utility": "storage"}.get(t["kind"]) or ("private" if q["area"] < 40 else "open")
                c = ccw(s.G(q["poly"]))
                Z.append({"kind": what, "area": round(Polygon(c).area, 1), "poly": c, **({"name_he": t["he"], "name_en": t["en"]} if t and t["name"] else {})})
            s.layouts[k] = {"walls": [], "doors": [], "items": [], "zones": sorted(Z, key=lambda z: z["poly"][0])}
        return s.layouts[k]

    def outer(s, d):
        """balconies, terraces and their rails"""
        f, R = s.f, s.f.regions
        for b in f.balconies:
            t = b["label"]
            # whose it is: the rooms behind its doors
            who = set()
            for q in f.D:
                if q.get("run") and "joins" in q and b["poly"].buffer(.7).contains(Point(Frame(q["deg"]).back([[(q["ua"] + q["ub"]) / 2, (q["v0"] + q["v1"]) / 2]])[0])):
                    who |= {i for i in q["joins"] if i is not None}
            own = {R[i].get("part_of", i) for i in who if R[i]["kind"] in ("office", "retail")}
            pub = {i for i in who if R[i]["kind"] in PUBLIC}
            big = b["poly"].area > 130
            k = "terrace" if t and t["kind"] == "terrace" or big else "balcony_shared" if pub or len(own) != 1 else "balcony_assigned"
            he, en = named(t, *NAMES[k])
            c = ccw(s.G(b["poly"]))
            o = {"id": s.id(k.split("_")[0], b["poly"].representative_point().coords[0], 1.0), "kind": k, "name_he": he, "name_en": en, "area_printed": t["area"] if t else None, "poly": c, "area_poly": round(Polygon(c).area, 2),
                 "label": s.P(t["at"] if t else b["poly"].representative_point().coords[0]), "area_gross": round(b["poly"].area, 1), "sure": .95 if t else .6}
            if k == "balcony_assigned":
                o["office"] = R[next(iter(own))]["id"]
            b["id"] = o["id"]
            d["rooms"].append(o)
            if not t:
                f.ask(f"is this a balcony ({o['area_poly']:.0f} m2)?", b["poly"].representative_point().coords[0], k, .6, weight=.8)
            # rails along the free edges
            g = b["poly"]
            solid = unary_union([f.outline, f.M]).buffer(.08)
            e = np.asarray(ccw(g, 6, .003))
            for p, q in zip(e, np.roll(e, -1, 0)):
                L = math.dist(p, q)
                if L < .2:
                    continue
                u = (q - p) / L
                m = LineString([p + left(u) * .02, q + left(u) * .02]).difference(solid)
                for h in getattr(m, "geoms", [m]):
                    if h.length < .25:
                        continue
                    a_, b_ = (np.array(x) - left(u) * .02 for x in (h.coords[0], h.coords[-1]))
                    th = next((x["v1"] - x["v0"] for x in f.bands if x["n"] >= 2 and .02 < x["v1"] - x["v0"] < .22 and abs(abs(Frame(x["deg"]).u @ u) - 1) < 1e-3 and f.band_box(x, .1).buffer(.03).contains(Point((a_ + b_) / 2 + left(u) * .02))), .05)
                    w = {"id": s.id("rail", (a_ + b_) / 2), "kind": "parapet", "a": s.P(a_ + left(u) * th / 2), "b": s.P(b_ + left(u) * th / 2), "t": R3(th), "office": None, "h": 1.1, "sure": .8 if b["railed"] > .5 else .5}
                    d["walls"].append(w)

    def inner_line(s):
        """the inner face of the outer wall"""
        f = s.f
        U = unary_union([r["poly"] for r in f.regions])
        g = closed(U, .45).intersection(f.outline.buffer(-.02))
        P = polys(g)
        return Polygon(max(P, key=lambda p: p.area).exterior) if P else f.outline

    def door(s, q):
        f = s.f
        fr = Frame(q["deg"])
        if q.get("user"):
            s.settle(q, fr)
        a, b = q["leaves"]
        c = fr.back([[(q["ua"] + q["ub"]) / 2, (q["v0"] + q["v1"]) / 2]])[0]
        w = q["ub"] - q["ua"]
        ks = {f.regions[i]["kind"] for i in q.get("joins", []) if i is not None}
        run = q.get("run")
        if a is None:
            q["id"] = s.id("d", c)
            return {"id": q["id"], "kind": "sliding", "wall": None if q["wall"] is None or run and run["kind"] == "curtain" else f.walls[q["wall"]]["id"], "c": s.P(c), "w": R3(w), "h": 2.35, "hinge": None, "open_to": None, "sure": q["sure"]}
        if q.get("cubicle"):
            q["id"] = s.id("d", c)
            return {"id": q["id"], "kind": "wc", "wall": q["cubicle"]["id"], "c": s.P(c), "w": R3(w), "h": 2.0, "hinge": s.P(a.c), "open_to": s.P(a.q), "leaf": "cubicle", "sure": q["sure"]}
        kind = "glass" if q["wall"] is None or run and run["kind"] == "curtain" else "shelter" if "mamad" in ks else "wc" if ks & WET else "double" if b else "single"
        o = {"id": s.id("d", c), "kind": kind, "wall": None if kind == "glass" else f.walls[q["wall"]]["id"], "c": s.P(c), "w": R3(w), "h": {"wc": 2.10, "shelter": 2.05, "double": 2.30, "glass": 2.35}.get(kind, 2.12), "hinge": s.P(a.c), "open_to": s.P(a.q)}
        if b:
            o["hinge2"], o["open_to2"] = s.P(b.c), s.P(b.q)
        if a.r < .62 and not run:
            o["leaf"], o["h"] = "cupboard", 2.1
        o["sure"] = q["sure"]
        q["id"] = o["id"]
        return o

    def settle(s, q, fr):
        """hinge and swing of a door that a person wrote, seen from the more public side: left | right, in | out"""
        R, rank = s.f.regions, {"lobby": 0, "corridor": 0, "stairs": 1, "office": 3, "retail": 3}
        lo, hi = ((-1, 0) if i is None else (rank.get(R[i]["kind"], 4), -R[i]["area"]) for i in q["joins"])
        look = 1 if lo <= hi else -1                              # +1: the viewer stands on the low side and looks along +v
        at_low = (q["user"]["hinge"] == "left") == (look > 0)     # hinge at the low end of the gap?
        way = look if q["user"]["swing"] == "in" else -look
        v = q["v1"] if way > 0 else q["v0"]
        for i, l in enumerate(q["leaves"]):
            if l is None:
                continue
            low = i == 0 if q["leaves"][1] else at_low
            u = q["ua"] if low else q["ub"]
            l.c = fr.back([[u, v]])[0]
            l.d = fr.u if low else -fr.u
            l.p, l.q = l.c + l.d * l.r, l.c + fr.n * way * l.r

    def runs(s):
        out = []
        cnt = {}
        for r in s.f.runs:
            if r["len"] < .6 and not r["windows"] and not r.get("doors"):
                continue
            v = np.array(s.V(r["normal"]))
            k = s.side(v)
            cnt[k] = cnt.get(k, 0) + 1
            i = k if cnt[k] == 1 else f"{k}{cnt[k]}"
            o = {"id": i, "kind": r["kind"], "side": k, "a": s.P(r["a"]), "b": s.P(r["b"]), "stations": [R3(x) for x in r["stations"]], "windows": [{"s0": R3(p), "s1": R3(q), **({"sill": R3(r["tops"][k][0]), "head": R3(r["tops"][k][1])} if k in r["tops"] else {})} for k, (p, q) in enumerate(r["windows"])], "doors": [], "depth": R3(r["depth"])}
            for d, x in r.get("doors", []):
                w = d["ub"] - d["ua"]
                o["doors"].append({**d["out"], "s0": R3(x - w / 2), "s1": R3(x + w / 2)})
                o["windows"] = [q for q in o["windows"] if min(q["s1"], x + w / 2) - max(q["s0"], x - w / 2) < .3 * w]
            if r["kind"] == "punched":                             # the solid wall that carries the windows
                fr = Frame(math.degrees(math.atan2(*(r["b"] - r["a"])[::-1])) % 180)
                m = (r["a"] + r["b"]) / 2 - r["normal"] * r["depth"] / 2
                near = [(abs(fr.to(w_["a"])[1] - fr.to(m)[1]), w_["id"]) for w_ in s.f.walls if abs((w_["deg"] - fr.deg + 90) % 180 - 90) < .1 and Polygon(rect(w_["a"], w_["b"], w_["t"], .1)).distance(Point(m)) < .3 + r["len"] / 2]
                if near:
                    o["wall"] = min(near)[1]
            out.append(o)
        return out

    def lift(s, l):
        f = s.f
        q = l["gap"]
        r = next((r for r in f.regions if r["poly"].contains(Point(l["c"]))), None)
        shaft = r["poly"] if r else l["car"].buffer(.2, join_style=2)
        others = [m for m in f.lifts if m is not l and r and r["poly"].contains(Point(m["c"]))]
        if others:                                           # one shaft, several cars: the part nearest to this car
            for m in others:
                n = unit(m["c"] - l["c"])
                h = (m["c"] + l["c"]) / 2
                cut = Polygon([h + left(n) * 50, h + left(n) * 50 - n * 50, h - left(n) * 50 - n * 50, h - left(n) * 50])
                shaft = shaft.intersection(cut)
            shaft = max(polys(shaft), key=lambda p: p.area)
        fr = Frame(q["deg"])
        far = q["v0"] if abs(fr.to(l["c"])[1] - q["v0"]) > abs(fr.to(l["c"])[1] - q["v1"]) else q["v1"]
        e = fr.back([[q["ua"], far], [q["ub"], far]])
        return {"id": l["id"], "shaft": ccw(s.G(shaft.minimum_rotated_rectangle)), "car": ccw(s.G(l["car"])), "door": [s.P(e[0]), s.P(e[1])], "wall": f.walls[q["wall"]]["id"], "sure": l["sure"]}

    def stair(s, t):
        """the way up from this storey: every tread line is a riser; what only the storey below has (more steps in the flight down) stays out"""
        f = s.f
        i = f.stairs.index(t)
        r = next(r for r in f.regions if i in r["stairs"])
        Q = []
        for q in t["flights"]:
            fr = Frame(q["deg"])
            up = None if q["arrow"] is None else q["arrow"] * (q["says"] or 1)      # an arrow without a word points up
            Q.append(dict(q, fr=fr, up=up, told=q["says"] is not None or q["arrow"] is not None and len(t["flights"]) == 1))
        main = max(Q, key=lambda q: len(q["v"]))
        same = [q for q in Q if abs(abs(q["fr"].u @ main["fr"].u) - 1) < .01]
        for q in same:                                            # all in one frame
            if q["fr"].u @ main["fr"].u < 0:
                q.update(fr=main["fr"], u0=-q["u1"], u1=-q["u0"], v=[-v for v in q["v"][::-1]], up=None if q["up"] is None else -q["up"])
        n, riser, going = t["steps"] or (None, None, None)
        going = float(np.median([q["going"] for q in Q]))
        beside = [(a, b) for k, a in enumerate(same) for b in same[k + 1:] if min(a["u1"], b["u1"]) - max(a["u0"], b["u0"]) < .1 and min(a["v"][-1], b["v"][-1]) - max(a["v"][0], b["v"][0]) > 0]
        sure = .95
        F = []
        if len(Q) == 1 and (n or s.height) and main["says"] != -1:  # only the first steps are drawn, up to the cut line, as usual on the lowest storey: the rest by the height of the storey, if the room has the width for a flight back and the length for a landing
            q, (x0, x1, y0, y1) = main, main["fr"].local(r["poly"])
            need = n or int(round(s.height / .17))
            m, d = (need + 1) // 2, q["up"] or (1 if y1 - q["v"][-1] > q["v"][0] - y0 else -1)
            start = q["v"][0 if d > 0 else -1]
            end = start + d * going * (m - 1)
            if len(q["v"]) <= m + 1 and x1 - x0 > 2 * (q["u1"] - q["u0"]) - .05 and (y1 - end if d > 0 else end - y0) > .8:
                V = sorted(start + d * going * j for j in range(m))
                o = dict(q, u0=x0 + x1 - q["u1"], u1=x0 + x1 - q["u0"], v=V, up=-d, told=False, says=None)
                n, sure, beside = need, .6 if q["up"] else .5, [(q, o)]
                q.update(v=V, up=d, told=True, says=1)
                Q.append(o)

        def put(q, V, up):
            V = sorted(V) if up > 0 else sorted(V, reverse=True)
            tr = [[s.P(p) for p in q["fr"].back([(q["u0"], v), (q["u1"], v)])] for v in V]
            F.append({"treads": tr, "up": s.V(q["fr"].n * up), "risers": len(V), "going": R3(q["going"]), "width": R3(q["u1"] - q["u0"])})
        if beside and len(Q) == 2:                                 # there and back
            a, b = beside[0]
            told = [q for q in (a, b) if q["says"] == 1] or [q for q in (a, b) if q["told"]]
            if told:                                               # the first flight up, and its direction
                q = told[0]
                first, d = (q, q["up"]) if q["says"] != -1 else ((b if q is a else a), -q["up"])
            else:                                                  # one begins to climb at the end where the door is
                ds = [Frame(x["deg"]).back([[(x["ua"] + x["ub"]) / 2, (x["v0"] + x["v1"]) / 2]])[0] for x, _ in r["doors"]]
                v = [a["fr"].to(p)[1] for p in ds]
                mid = (min(a["v"][0], b["v"][0]) + max(a["v"][-1], b["v"][-1])) / 2
                d, first, sure = (1 if not v or np.mean(v) < mid else -1), min((a, b), key=lambda q: len(q["v"])), .5
            back = b if first is a else a
            end = (max if d > 0 else min)(first["v"][-1 if d > 0 else 0], back["v"][-1 if d > 0 else 0])
            lost = int(round(abs(end - first["v"][-1 if d > 0 else 0]) / going))      # both flights reach the landing: steps of the first one that a word or an arrow covers there
            lost = lost if lost > 1 else 0                         # one step apart: drawn so, the handrail turns more easily
            m = len(first["v"]) + lost
            if n is None:                                          # both flights as drawn, or twice the first; the height of the storey decides
                N = [m + len(back["v"]), 2 * m]
                fit = [x for x in N if not s.height or first["says"] is None and back["says"] == -1 or .135 < s.height / x < .205]
                n, sure = (fit[0], sure) if fit else (int(round(s.height / .17)), min(sure, .6))
            k = max(2, n - m)
            put(first, [end - d * going * j for j in range(m)][::-1] if lost or abs(end - first["v"][-1 if d > 0 else 0]) < .05 else first["v"], d)
            put(back, [end - d * going * j for j in range(k)], -d)
        else:
            for q in Q:
                up = q["up"]
                if up is None:
                    k = next((x["up"] for x in same if x is not q and x["up"] is not None), None)
                    up, sure = (k, .8) if k is not None else (1, .4)
                put(q, q["v"], up)
        d0 = {"id": r["id"], "poly": ccw(s.G(r["poly"].minimum_rotated_rectangle)), "risers": sum(q["risers"] for q in F), "direction_up": F[0]["up"], "flights": F, "sure": sure}
        # the hole in the floor: from the first step of every drawn flight to the wall behind the landing
        H = []
        g = main["fr"]
        x0, x1, y0, y1 = g.local(r["poly"])
        if beside and len(Q) == 2:
            for q, o in ((a, b), (b, a)):
                m = (max(a["u0"], b["u0"]) + min(a["u1"], b["u1"])) / 2
                u0, u1 = (x0, m) if q["u0"] < o["u0"] else (m, x1)
                H.append(g.box(u0, u1, q["v"][0], y1) if d > 0 else g.box(u0, u1, y0, q["v"][-1]))
            if (y1 - end if d > 0 else end - y0) > .5:             # where one turns: from the last step to the wall behind it, over the whole width
                d0["landing"] = ccw(s.G(g.box(x0, x1, end, y1) if d > 0 else g.box(x0, x1, y0, end)))
                d0.update(s.railing(g, first, back, d, going, end, k, (x0, x1), y1 if d > 0 else y0))
        else:
            H = [Frame(q["deg"]).box(q["u0"], q["u1"], q["v"][0], q["v"][-1]) for q in t["flights"]]
        t["hole"] = closed(unary_union(H), .02)
        return d0

    def railing(s, g, first, back, d, going, end, k, wall, far):
        """nobody draws them: a handrail along the walls, up one flight, around the landing and up the other, and a balustrade in the well between the flights; `k` steps in the second flight, `far`: the wall behind the landing"""
        left, right = sorted((first, back), key=lambda q: q["u0"])
        low = {id(first): first["v"][0 if d > 0 else -1], id(back): end - d * going * (k - 1)}
        at = lambda *P: [s.P(p) for p in g.back(P)]
        gap, W, R = right["u0"] - left["u1"], .075, []
        if left["u0"] - wall[0] < .15 and wall[1] - right["u1"] < .15:
            x = lambda q: wall[0] + W if q is left else wall[1] - W
            R.append(at((x(first), low[id(first)] - .3 * d), (x(first), far - W * d), (x(back), far - W * d), (x(back), low[id(back)] - .3 * d)))
        if gap < .08:
            return {"rails": R}
        x = lambda q: left["u1"] + min(W, .375 * gap) if q is left else right["u0"] - min(W, .375 * gap)
        R.append(at((x(first), low[id(first)]), (x(first), end - W * d), (x(back), end - W * d), (x(back), low[id(back)])))
        return {"rails": R, "well": ccw(s.G(g.box(left["u1"], right["u0"], *sorted((min(low.values()) if d > 0 else max(low.values()), end)))))}

    def holes(s, d):
        if s.lowest:
            return []
        H = [ccw(s.G(p)) for t in s.f.stairs if t.get("hole") is not None for p in polys(t["hole"])]
        H += [e["shaft"] for e in d["elevators"]]
        H += [r["poly"] for r in d["rooms"] if r["kind"] == "shaft"]
        return H
