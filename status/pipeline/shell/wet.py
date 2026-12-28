"""WCs by rule: a plan that shows the rooms but not what stands in them (the recogniser reads no furniture) gets cubicles, pans, basins with mirrors and urinals here, written into the plan like drawn ones,
so that interior_fit.py builds them the same way. Rooms with a drawn pan, basin or urinal stay as they are."""
import math
import numpy as np
from shapely.geometry import LineString, Point, Polygon, box
from shapely.ops import unary_union

KIND = ("wc_m", "wc_f", "wc_acc", "wc")
BOARD, H, DEEP, WIDE = .03, 2.05, 1.5, .90                                        # cubicles of the library: 0.9 x 1.5 m, 2.05 m high
unit = lambda v: np.asarray(v, float) / max(1e-12, float(np.linalg.norm(v)))
left = lambda u: np.array([-u[1], u[0]])
deg = lambda u: round(math.degrees(math.atan2(u[1], u[0])), 2) + 0.0
R = lambda p: [round(float(v), 4) for v in p]


class Side:
    """a wall of the room, the room on its left"""
    def __init__(s, a, b): s.a, s.b = np.array(a, float), np.array(b, float); s.L = float(math.dist(a, b)); s.u = unit(s.b - s.a); s.n = left(s.u)
    def p(s, x, y=0.0): return s.a + s.u * x + s.n * y
    def rect(s, x0, x1, y0, y1): return Polygon([s.p(x0, y0), s.p(x1, y0), s.p(x1, y1), s.p(x0, y1)])


def ghosts(P):
    """boards that are really the open leaf of a cubicle door, drawn on to the wall behind it: no door can stand there"""
    W = [w for w in P["walls"] if w.get("cubicle")]; D = [d for d in P["doors"] if d.get("leaf") == "cubicle" and d.get("hinge") and d.get("open_to")]; bad = set()
    for w in W:
        a, b = np.array(w["a"], float), np.array(w["b"], float); u = unit(b - a); n = left(u)
        for d in D:
            h, o = np.array(d["hinge"], float), np.array(d["open_to"], float)
            if d.get("wall") != w["id"] and abs(unit(o - h) @ u) > .98 and max(abs((h - a) @ n), abs((o - a) @ n)) < .02 and any(v is not w and v["id"] not in bad and abs(unit(np.subtract(v["b"], v["a"])) @ u) > .98 and .06 < abs((np.array(v["a"], float) - a) @ n) < .40 for v in P["walls"]): bad.add(w["id"])
    if bad: P["walls"] = [w for w in P["walls"] if w["id"] not in bad]; P["filled"].append(f"{len(bad)} cubicle boards left out: open door leaves")


class Room:
    def __init__(s, P, r):
        s.P, s.r, s.id = P, r, r["id"]; s.g = Polygon(r["poly"], r.get("holes") or []).buffer(0); c = list(s.g.simplify(.01).exterior.coords)[:-1]; c = c if s.g.exterior.is_ccw else c[::-1]; s.E = [Side(a, b) for a, b in zip(c, c[1:] + c[:1]) if math.dist(a, b) > .25]; s.busy, s.keep = [], []
        s.boards = [w for w in P["walls"] if w.get("cubicle") and s.g.buffer(.05).contains(Point(np.add(w["a"], w["b"]) / 2)) or w.get("cubicle") and LineString([w["a"], w["b"]]).intersection(s.g).length > .5]; s.cub = [d for d in P["doors"] if d.get("leaf") == "cubicle" and s.g.contains(Point(d["c"]))]
        s.doors = [d for d in P["doors"] if d.get("leaf") != "cubicle" and s.g.exterior.distance(Point(d["c"])) < .3]; s.out = []
        for q in P["solids"]:
            g = Point(q["c"]).buffer(q["r"]) if q.get("r") else Polygon(q["poly"]); s.busy += [g] if g.intersects(s.g) else []
        for d in s.doors:                                                          # swing of the leaf and a step into the room
            c = np.array(d["c"], float); e = min(s.E, key=lambda e: abs((c - e.a) @ e.n) + (0 if -.1 < (c - e.a) @ e.u < e.L + .1 else 9)); x = float((c - e.a) @ e.u); s.keep.append(e.rect(x - d["w"] / 2 - .02, x + d["w"] / 2 + .02, 0, 1.0)); s.way = (c + e.n * .5, e, x)
            h, o = d.get("hinge"), d.get("open_to")
            if h and o and (np.array(o, float) - c) @ e.n > .2: r_ = math.dist(h, o); s.keep.append(Point(h).buffer(r_ + .02).intersection(e.rect(x - d["w"] / 2 - .1, x + d["w"] / 2 + .1, 0, r_ + .05)))
        if not s.doors: s.way = (np.array(s.g.representative_point().coords[0]), s.E[0], 0.)
        s.keep = unary_union(s.keep) if s.keep else Polygon()

    def add(s, id, e, x, d, wd=None, gap=0.0): s.out.append({"id": id, "p": R(e.p(x, d / 2 + gap)), "rot": deg(e.u), **({"wd": wd} if wd else {}), "src": "rule"})

    def place(s, w, d, front, cost, sides=None, ends=.04, step=.05):
        """best stretch of wall for something w wide, d deep, with free floor in front of it -> (side, x)"""
        best = None; B = unary_union(s.busy) if s.busy else Polygon()
        for e in sides or s.E:
            for x in np.arange(ends + w / 2, e.L - ends - w / 2 + 1e-6, step):
                q = e.rect(x - w / 2, x + w / 2, .004, d); f = e.rect(x - w / 2 + .02, x + w / 2 - .02, .004, d + front)
                if not s.g.buffer(.02).contains(q) or q.intersection(B).area > 1e-4 or q.intersection(s.keep).area > 1e-3 or f.difference(s.g).area > .02 or f.intersection(B).area > .02: continue
                c = cost(e, x)
                if best is None or c < best[0] - 1e-9: best = (c, e, float(x))
        if best: s.busy.append(best[1].rect(best[2] - w / 2, best[2] + w / 2, 0, d)); return best[1:]

    # ---------------------------------------------------------------- cubicles
    def drawn(s):
        """pans in cubicles that are drawn: at the wall opposite the door, between the boards"""
        solid = [LineString([w["a"], w["b"]]) for w in s.boards]
        for d in s.cub:
            c = np.array(d["c"], float); w = next((w for w in s.boards if w["id"] == d.get("wall")), None); u = unit(np.subtract(w["b"], w["a"])) if w else unit(np.subtract(d["open_to"], d["hinge"]))[::-1] * (1, -1); n = left(u)
            if d.get("open_to") and (np.array(d["open_to"], float) - c) @ n < 0 or not d.get("open_to") and s.g.exterior.distance(Point(c + n)) > s.g.exterior.distance(Point(c - n)): n = -n
            u = np.array([n[1], -n[0]]); far = LineString([c + n * .1, c + n * 4]).intersection(s.g.exterior); far = min((float(np.dot(np.array(q.coords[0]) - c, n)) for q in getattr(far, "geoms", [far]) if not q.is_empty), default=1.5); m = c + n * (far - .4); lim = []
            for k in (-1, 1): ray = LineString([m, m + u * k * 2.5]); hit = [Point(m).distance(ray.intersection(q)) for q in [*solid, s.g.exterior] if ray.intersects(q)]; lim.append(k * min(hit, default=.45))
            x = sum(lim) / 2; q = m + u * x; s.out.append({"id": "wc_pan", "p": R(c + n * (far - .31) + u * ((q - c) @ u)), "rot": deg(np.array([-n[1], n[0]]) * -1 if False else -u if left(-u) @ -n > 0 else u), "src": "rule"}); s.busy.append(Polygon([c + u * (lim[0] + (q - c) @ u - x), c + u * (lim[1] + (q - c) @ u - x), c + u * (lim[1] + (q - c) @ u - x) + n * far, c + u * (lim[0] + (q - c) @ u - x) + n * far]).buffer(.02))

    def row(s, n):
        """a row of new cubicles along a wall away from the door"""
        best = None; B = unary_union(s.busy) if s.busy else Polygon()
        for e in s.E:
            for k in range(n, 0, -1):
                w = k * WIDE; full = e.L - w
                if full < -.01: continue
                w = e.L if full < .45 else w                                     # the last bit goes to the cubicles
                for x in ({0.0, e.L - w} if w < e.L else {0.0}):
                    q = e.rect(x + .01, x + w - .01, .01, DEEP); f = e.rect(x + .01, x + w - .01, .01, DEEP + 1.0)
                    if not s.g.buffer(.02).contains(q) or q.intersection(unary_union([s.keep, B])).area > .01 or f.difference(s.g).area > .12 * w: continue
                    c = -k * 2 - .3 * min(4, float(np.hypot(*(e.p(x + w / 2, DEEP) - s.way[0])))) + (abs(e.n @ s.way[1].n) < .5) * .2
                    if best is None or c < best[0]: best = (c, e, k, x, w)
        if not best: return 0
        _, e, k, x, w = best; b = w / k; A = lambda i, p, q: s.P["walls"].append({"id": f"{s.id}-cub-{i}", "kind": "wc", "a": R(p), "b": R(q), "t": BOARD, "office": None, "h": H, "cubicle": True, "src": "rule"}); y = DEEP + BOARD / 2; A("front", e.p(x, y), e.p(x + w, y))
        for i in range(k + 1):
            if i in (0, k) and (x + i * b < .02 or x + i * b > e.L - .02): continue
            A(i, e.p(x + i * b, 0), e.p(x + i * b, DEEP))
        for i in range(k):
            m = x + (i + .5) * b; s.P["doors"].append({"id": f"{s.id}-d-cub-{i + 1}", "kind": "wc", "wall": f"{s.id}-cub-front", "c": R(e.p(m, y)), "w": .62, "h": 1.9, "hinge": R(e.p(m - .31, DEEP)), "open_to": R(e.p(m - .31, DEEP - .62)), "leaf": "cubicle", "src": "rule"}); s.out.append({"id": "wc_pan", "p": R(e.p(m, .31)), "rot": deg(e.u), "src": "rule"})
        s.busy.append(e.rect(x, x + w, 0, DEEP + BOARD)); s.cubs = e.rect(x, x + w, DEEP, DEEP + .1); return k

    # ---------------------------------------------------------------- the rest
    def basins(s, n):
        way = s.way[0]; e0 = None
        for i in range(n):
            at = s.place(.85, .46, .75, lambda e, x: float(np.hypot(*(e.p(x, .4) - way))) * .5 + (3 if e0 is not None and e is not e0 else 0) + (.8 if s.lit(e, x) else 0), ends=.03)
            if not at: break
            e, x = at; e0 = e; s.add("basin_counter", e, x, .44, [.85, .44], .02); s.add("mirror_wall", e, x, .03, [.85, .03], .002)
        if e0 is not None:
            at = s.place(.32, .24, .5, lambda e, x: float(np.hypot(*(e.p(x) - np.array(s.out[-1]["p"])))), ends=.05)
            if at: s.add("hand_dryer", at[0], at[1], .23, None, .002)

    def lit(s, e, x):
        """a window stands behind this stretch of wall: no mirror there"""
        for f in s.P["facade"]:
            a, b = np.array(f["a"], float), np.array(f["b"], float); u = unit(b - a); p = e.p(x); h = abs(float((p - a) @ left(u)))
            if h < .6 and abs(u @ e.u) > .99 and (f["kind"] != "punched" or any(q["s0"] - .4 < (p - a) @ u < q["s1"] + .4 for q in f.get("windows") or [])): return True
        return False

    def fit(s):
        A, k = s.g.area, s.r["kind"]; far = lambda e, x: -float(np.hypot(*(e.p(x, .3) - s.way[0])))
        if k == "wc_acc" or (A < 3.6 and not s.cub):
            acc = k == "wc_acc" and A > 2.6; at = s.place(1.1 if acc else .75, .70, .75 if acc else .5, lambda e, x: far(e, x) + (min(x, e.L - x) > .8) * .4, ends=.0)
            if not at: return
            e, x = at; side = -1 if x < e.L / 2 else 1; x = x - side * .05
            s.add("wc_pan_acc" if acc else "wc_pan", e, x, .70 if acc else .56, None, .012 if acc else .03)
            if acc: s.add("grab_bars", e, x, .64, [.76, .64], .02)
            at = s.place(.60, .46, .7 if acc else .5, lambda e, x: float(np.hypot(*(e.p(x) - s.way[0]))) + s.lit(e, x), ends=.05)
            if at: s.add("basin_acc", at[0], at[1], .45, None, .002); s.add("mirror_wall", at[0], at[1], .03, [.6, .03], .002)
            return
        want = max(1, round(A / (4.6 if k == "wc_f" else 6.5)))
        n = len(s.cub) if s.cub else s.row(min(want, 6))
        if s.cub: s.drawn()
        s.basins(min(4, max(1, round(n * .7 + (k == "wc_m") * .5))))
        if k == "wc_m":
            for i in range(min(4, max(1, round(A / 5)))):
                last = [np.array(q["p"]) for q in s.out if q["id"] == "urinal"]; at = s.place(.70, .36, .7, lambda e, x: (min(float(np.hypot(*(e.p(x) - v))) for v in last) if last else 0) - .2 * float(np.hypot(*(e.p(x) - s.way[0]))) + 2 * s.lit(e, x), ends=.05)
                if not at: break
                s.add("urinal", at[0], at[1], .35, None, .002)


BACK = {"wc_pan": .31, "wc_pan_acc": .362, "urinal": .177, "basin_counter": .24, "basin_acc": .227}      # middle of a piece to the wall that it hangs on


def straight(P):
    """drawn pieces that do not stand with their back to a wall are turned to the wall they stand at (an open door leaf was taken for it), pans go to the middle of their cubicle"""
    n_ = 0
    for r in P["rooms"]:
        if r["kind"] not in KIND or not r.get("poly"): continue
        g = Polygon(r["poly"]).buffer(0); boards = [LineString([w["a"], w["b"]]) for w in P["walls"] if w.get("cubicle") or w["kind"] == "wc" and w["t"] < .06]; M = [f for f in P["fixtures"] if f["id"] in BACK and g.buffer(.05).contains(Point(f["p"]))]
        def way(p, n, L=3.0): hit = [Point(p).distance(q) for q in (LineString([p, p + n * L]).intersection(k) for k in [g.exterior, *boards]) if not q.is_empty]; return min(hit, default=9.)
        for f in M:
            p = np.array(f["p"], float); t = math.radians(f.get("rot") or 0); u = np.array([math.cos(t), math.sin(t)]); b = BACK[f["id"]]
            off = abs(way(p, -left(u)) - b); same = [q["rot"] for q in M if q is not f and q["id"] == f["id"]]; turned = same and not any(abs((f.get("rot") or 0) - v) % 360 < 5 for v in same); C = []
            if off < (.07 if turned else .30): continue
            for e in (Side(x, y) for x, y in zip(ring_(g), ring_(g)[1:] + ring_(g)[:1]) if math.dist(x, y) > .25):
                d = float((p - e.a) @ e.n)
                if -.1 < (p - e.a) @ e.u < e.L + .1 and 0 < d < .8: C.append((abs(d - b) - .15 * any(abs((deg(e.u) - v + 180) % 360 - 180) < 5 for v in same), e))
            if not C: continue
            c, e = min(C, key=lambda q: q[0]); q = e.p(float((p - e.a) @ e.u), b)
            if c > .35: continue
            if f["id"] == "wc_pan":
                l, r_ = way(q, -e.u), way(q, e.u)
                if l + r_ < 1.4 and abs(l - r_) < .3: q = q + e.u * (r_ - l) / 2
            f["p"], f["rot"] = R(q), deg(e.u); n_ += 1
    if n_: P["filled"].append(f"{n_} WC fixtures turned to the wall behind them")


def ring_(g): c = [tuple(q) for q in g.simplify(.01).exterior.coords[:-1]]; return c if g.exterior.is_ccw else c[::-1]


def fit(P):
    """fills P in place"""
    ghosts(P); straight(P)
    for r in P["rooms"]:
        if r["kind"] not in KIND or not r.get("poly"): continue
        g = Polygon(r["poly"]).buffer(0)
        if g.area < .9 or any(f["id"].startswith(("wc_pan", "urinal", "basin")) and g.contains(Point(f["p"])) for f in P["fixtures"]): continue
        try: q = Room(P, r); q.fit(); P["fixtures"] += q.out
        except Exception as e: P["filled"].append(f"{r['id']}: stays empty, {e.__class__.__name__}: {e}"); continue
        if q.out: P["filled"].append(f"{r['id']}: " + ", ".join(f"{sum(o['id'] == i for o in q.out)} {i}" for i in dict.fromkeys(o["id"] for o in q.out)) + " by rule")
