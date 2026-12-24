#!/usr/bin/env python3
"""L06 - builds floors 6-10: data/plan/L06.json and data/layouts/L06.json from the measured numbers in L06_data.py.

    python3 L06.py             write both files
    python3 L06.py --audit     and run plantools.audit("L06")

data/plan/L06.json is self-contained: it repeats the shared shell of common.json (with the differences listed there for page 22), so
RUN THIS SCRIPT AGAIN whenever build_shell.py, common.json or levels.json change.

How the numbers become geometry
  walls     centre lines as measured; partitions that end on a mullion are moved onto its station (at most 2 cm); ends are closed
            with tidy_walls (corners, T-joints, facade)
  contact   an edge of a cabinet or desk that is drawn on a wall is put 5 mm in front of the modelled wall face
  desks     exact drawn rectangle in "wd" (both sizes stretch)
  cabinets  the assets stretch in width only: long runs are split into equal modules, the back stands at the wall and "wd" gives the
            module width and the drawn depth.  Runs less than 0.385 deep are open shelves (shelf_wall, 0.41), the others cabinets (0.47)
  monitors  one per desk, in front of the chair, on the cable flap (4.5 cm behind the middle of the desk)"""
import copy, json, math, sys
from pathlib import Path

import numpy as np
from shapely.geometry import LineString, Point, Polygon, box
from shapely.ops import unary_union

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import plantools as pt  # noqa: E402
import L06_data as D  # noqa: E402

DATA = pt.DATA
CAT = json.loads((DATA / "furniture.json").read_text())
ANG = {"N": 0., "W": 90., "S": 180., "E": 270.}                          # rot of an item whose front looks N, W, S, E of its frame
VEC = {"N": (0, 1), "W": (-1, 0), "S": (0, -1), "E": (1, 0)}
OPP = {"N": "S", "S": "N", "E": "W", "W": "E"}
CLEAR = .005                                                            # gap between furniture and wall
MODULE = {"cabinet_low": 1.2, "cabinet_tall": 1.0, "shelf_wall": 1.6, "credenza": 1.6}                             # natural widths of the models
NAME = {"1": "משרד 1", "2": "משרד 2", "3": "משרד 3", "4": "משרד 4", "5": "משרד 5"}
AREA = {"1": 235, "2": 201, "3": 380, "4": 421, "5": 311}
SEED = {"1": (14.0, 30.2), "2": (33.0, 21.0), "3": (57.5, 14.4), "4": (20.0, 8.0), "5": (4.8, 11.5)}


# ------------------------------------------------------------------------------------------------------------------------ frames
class Frame:
    def __init__(s, ang, o):
        s.ang, s.o = ang, np.array(o, float)
        a = math.radians(ang)
        s.R = np.array([[math.cos(a), -math.sin(a)], [math.sin(a), math.cos(a)]])

    def B(s, p):
        """frame -> building"""
        return s.R @ np.asarray(p, float) + s.o

    def L(s, p):
        """building -> frame"""
        return (np.asarray(p, float) - s.o) @ s.R

    def rect(s, r):
        x0, y0, x1, y1 = r
        return Polygon([s.B(p) for p in ((x0, y0), (x1, y0), (x1, y1), (x0, y1))])


def frames(P):
    run = {f["id"]: f for f in P["facade"]}
    (ax, ay), (bx, by) = run["N"]["a"], run["N"]["b"]                    # E end -> W end
    (cx, cy), (dx, dy) = run["SE"]["a"], run["SE"]["b"]                  # S corner -> E corner
    return {"G": Frame(0, (0, 0)), "N": Frame(math.degrees(math.atan2(ay - by, ax - bx)), (bx, by)),
            "S": Frame(math.degrees(math.atan2(dy - cy, dx - cx)) - 90, (cx, cy))}


# ------------------------------------------------------------------------------------------------------------------- floor plan
def shell():
    """the shared shell of page 22, heights of the windows from levels.json"""
    P = pt.load_level("L06", own={})
    lv = json.loads((DATA / "levels.json").read_text())["facade"]
    for f in P["facade"]:
        k = {"N": "n_window_rel", "N_screen": "n_window_rel", "NE": "ne_window_rel"}.get(f["id"])
        for w in f.get("windows", []) if k else []:
            w["sill"], w["head"] = lv[k]
    return P


def door(wall, fr, axis, off, t, lo, hi, end, side, kind, h, id):
    """door entry from the clear opening lo..hi on a wall line; the leaf starts on the wall face of the side it opens to"""
    at = lambda s, d: fr.B((off + d, s) if axis == "x" else (s, off + d))
    sg = {"N": 1, "E": 1, "S": -1, "W": -1}[side]
    assert (axis == "x") == (side in "EW"), id
    w = hi - lo
    d = {"id": id, "kind": kind, "wall": wall, "c": at((lo + hi) / 2, 0), "w": w, "h": h}
    leaf = w / 2 if end == "both" else w + .03
    f, o = sg * t / 2, sg * (t / 2 + leaf)
    if end == "both":
        d.update(hinge=at(lo, f), open_to=at(lo, o), hinge2=at(hi, f), open_to2=at(hi, o))
    else:
        s = lo if end == "lo" else hi
        d.update(hinge=at(s, f), open_to=at(s, o))
    return {k: ([float(q) for q in v] if isinstance(v, np.ndarray) else v) for k, v in d.items()}


def plan():
    P = shell()
    F = frames(P)
    W = []
    for id, (off, ax, o, s0, s1, t, note) in D.DEMISING.items():
        a, b = ((o, s0), (o, s1)) if ax == "x" else ((s0, o), (s1, o))
        w = {"id": id, "kind": "demising", "a": a, "b": b, "t": t, "office": f"L06-{off[0]}" if len(off) == 1 else None, "offices": [f"L06-{q}" for q in off]}
        W.append({**w, "note": note} if note else w)
    P["walls"] += [{**w, "src": "own"} for w in W]
    ww = {w["id"]: w for w in P["walls"]}
    for id, (wall, off, lo, hi, side) in D.ENTRANCE.items():
        w = ww[wall]
        ax = "x" if abs(w["a"][0] - w["b"][0]) < .01 else "y"
        P["doors"].append({**door(wall, F["G"], ax, w["a"][0 if ax == "x" else 1], w["t"], lo, hi, "both", side, "double", 2.3, id), "office": f"L06-{off}", "src": "own"})
    for d in P["doors"]:
        if d["id"] in ("C-d-lobN-N", "C-d-lobW-W"):                     # the entrances of offices 1 and 5 are doors of the shared lobbies
            d["office"] = "L06-1" if d["id"] == "C-d-lobN-N" else "L06-5"
    R = [pt.room_entry(P, f"L06-{k}", "office", NAME[k], SEED[k], AREA[k]) for k in sorted(SEED)]
    R.append(pt.room_entry(P, "L06-corridor", "corridor", "מבואה", (33, 16.6), 66))
    P["rooms"] += [{**r, "src": "own"} for r in R]
    for r in P["rooms"]:
        r.pop("area_printed_by_level", None)
        if r["id"] == "C-balcony-asg":
            r["office"] = "L06-1"
    G = pt.gross_areas(P)
    for r in P["rooms"]:
        if r["id"].startswith("L06-"):
            r["area_gross"] = G[r["id"]]
    return P, F


def write_plan(P):
    out = {"schema": "status-plan/1", "level": "L06", "applies_to": ["L06", "L07", "L08", "L09", "L10"], "source": {"page": 22, "kind": "raster 300dpi, no printed dimensions"},
           "built_by": "pipeline/plan/L06.py: complete file, the shared shell is copied from common.json; run the script again when common.json or levels.json change"}
    for k, v in P.items():
        if k not in out and k not in ("notes_level", "scope", "how_to_merge", "area_note", "dims"):
            out[k] = [{q: x for q, x in e.items() if q != "src"} for e in v] if k in pt.LISTS else v
    out["dims"] = []
    out["notes"] = {**{k: v for k, v in P["notes"].items()}, "page_22": P["notes_level"],
                    "entrances": "Double doors 2 x 0.87 as printed on page 22. Offices 1 and 5 are entered from the shared lobbies (C-d-lobN-N, C-d-lobW-W); office 2 has two entrances. Every door carries the office it belongs to.",
                    "demising": "0.12 thick (distance of the pen centres on page 22: 0.112-0.121). L06-w-1-5 and L06-w-2-3 end against windows, as drawn."}
    pt.save_plan(DATA / "plan/L06.json", out)
    return out


# ------------------------------------------------------------------------------------------------------------- office partitions
STYLE = {"H": ("partition", .10), "T": ("partition_glass", .05)}


def partitions(P, F, k):
    """(walls, doors) of office k"""
    W, line = [], {}
    for id, fr, st, ax, off, s0, s1 in D.WALLS[k]:
        kind, t = STYLE[st]
        a, b = ((off, s0), (off, s1)) if ax == "x" else ((s0, off), (s1, off))
        line[id] = (fr, ax, off, t, st)
        W.append({"id": f"L06-{k}-{id}", "kind": kind, "a": F[fr].B(a).tolist(), "b": F[fr].B(b).tolist(), "t": t, "office": f"L06-{k}"})
    W = pt.tidy_walls(W, P)
    dd = []
    fix = {q[1]: q[2] for q in D.FIX.get(k, [])}
    for i, (wid, lo, hi, end, side) in enumerate(fix.get(q[:2], q) for q in D.DOORS[k]):
        fr, ax, off, t, st = line[wid]
        kind, h = ("double", 2.3) if end == "both" else ("glass", 2.35) if st == "T" else ("single", 2.12)
        dd.append(door(f"L06-{k}-{wid}", F[fr], ax, off, t, lo, hi, end, side, kind, h, f"L06-{k}-d{i + 1:02d}"))
    return W, dd


# --------------------------------------------------------------------------------------------------------------------- furniture
# solid parts below the table tops, plan boxes in the natural size of the models (measured in the GLB files)
UNDER = {"desk_exec": [(.33, -.34, .75, .30), (-.69, .25, .75, .28)],                        # drawers right of the user, modesty panel
         "reception_desk": [(-1.65, -.40, -1.20, .19), (.26, -.40, .70, .19), (.76, -.02, 1.65, .02)],
         "table_meeting": [(x - .03, y - .025, x + .03, y + .025) for x in (-.95, .95) for y in (-.345, .345)],
         "table_round_150": [(-.29, -.29, .29, .29)]}
# plan outlines of the chairs up to the height of the arms, front = +y
_half = {"chair_task": [(.135, .267), (.24, .205), (.306, .10), (.318, -.10), (.19, -.235)],
         "chair_visitor": [(.15, .278), (.21, .236), (.262, .15), (.268, -.06), (.18, -.225), (.08, -.278)],
         "chair_meeting": [(.235, .270), (.267, .118), (.281, -.11), (.225, -.24)]}
SEAT = {k: v + [(-x, y) for x, y in v[::-1]] for k, v in _half.items()}


def nine(i):
    """the stretch of the renderer for an item: parts within the rigid border move, the middle scales -> functions of the local x and y"""
    c, wd = CAT[i["id"]], i.get("wd")
    (x0, y0, _), (x1, y1, _) = c["bbox"]
    h = max(-x0, x1), max(-y0, y1)
    b = c.get("border", min(.14, .3 * min(h)))
    how = c.get("stretch") if wd else None

    def f(h, w):
        d, lim = w / 2 - h, max(.01, h - b)
        return lambda v: v + (d if v > 0 else -d) if abs(v) >= lim else v * (lim + d) / lim
    return f(h[0], wd[0] if how else 2 * h[0]), f(h[1], wd[1] if how == "wd" else 2 * h[1])


def footprint(i, grow=0.):
    """what the model of an item covers on the floor"""
    (x0, y0, _), (x1, y1, _) = CAT[i["id"]]["bbox"]
    fx, fy = nine(i)
    return Frame(i.get("rot", 0), i["p"]).rect((fx(x0) - grow, fy(y0) - grow, fx(x1) + grow, fy(y1) + grow))


def under(i):
    fx, fy = nine(i)
    return [Frame(i["rot"], i["p"]).rect((fx(a), fy(b), fx(c), fy(d))) for a, b, c, d in UNDER.get(i["id"], [])]


def model(id, d):
    """the piece of the catalogue whose depth is nearest to the drawn depth d; cabinets have a fixed depth of 0.41-0.47"""
    if id in ("cabinet_tall", "shelf_wall"):
        return "cabinet_tall" if d >= .424 else "shelf_wall"
    return id if id != "cabinet_low" or d >= .42 else "credenza"


class Office:
    """places the furniture of one office"""

    def __init__(s, P, F, k, walls):
        s.P, s.F, s.k, s.walls, s.items = P, F, k, walls, []
        s.faces = [e for w in list(P["walls"]) + walls if pt.full_height(w) for e in s._edges(pt.wall_poly(w).exterior.coords)]
        s.faces += [e for q in P["solids"] if q["kind"] != "column" for e in s._edges(pt.solid_poly(q).exterior.coords)]
        s.faces += [(b, a) for a, b in s._edges(Polygon(P["inner"]).exterior.coords)]           # inner line of the facade, solid outside

    @staticmethod
    def _edges(c):
        g = Polygon(c)
        c = list(g.exterior.coords if g.exterior.is_ccw else g.exterior.coords[::-1])
        return [(np.array(a), np.array(b)) for a, b in zip(c, c[1:])]                          # solid on the left

    def fit(s, fr, r, into=.09, out=.045):
        """move the sides of a rectangle that touch a wall to CLEAR in front of the wall face"""
        f, r = s.F[fr], list(r)
        for i, (side, sg) in enumerate((("x", -1), ("y", -1), ("x", 1), ("y", 1))):
            j = 0 if side == "x" else 1
            lo, hi = r[1 - j], r[3 - j]
            best = None
            for a, b in s.faces:
                p, q = f.L(a), f.L(b)
                if abs(p[j] - q[j]) > .012 * max(.2, abs(p[1 - j] - q[1 - j])):
                    continue                                             # not parallel to this side
                n = (q[1 - j] - p[1 - j]) * (1 if j == 0 else -1)        # > 0: the solid lies on the side of the smaller coordinates
                if n * sg >= 0:
                    continue                                             # the wall is behind this side, not in front of it
                if min(hi, max(p[1 - j], q[1 - j])) - max(lo, min(p[1 - j], q[1 - j])) < min(.06, .3 * (hi - lo)):
                    continue
                v = (p[j] + q[j]) / 2 - sg * CLEAR
                gap = (v - r[i]) * sg                                    # > 0: free space between the drawn edge and the wall
                if -into < gap < out and (best is None or gap < best[0]):
                    best = (gap, v)
            if best:
                r[i] = float(best[1])
        return r

    def add(s, id, fr, p, look, **k):
        """p in frame fr; look = direction or degrees (rot in the frame)"""
        f = s.F[fr]
        q = f.B(p)
        rot = (f.ang + (ANG[look] if isinstance(look, str) else look)) % 360
        s.items.append({"id": id, "p": [float(q[0]), float(q[1])], "rot": round(rot, 2) % 360, **{a: b for a, b in k.items() if b is not None}})
        return s.items[-1]

    # -- what stands where
    def pieces(s):
        """desks and everything with its back to a wall as rectangles, sides on walls snapped; cabinets know their real front"""
        k, R = s.k, []
        fix = {q[1]: q[2] for q in D.FIX.get(k, [])}
        for kind, fr, r, look, chair, visitors in (fix.get(tuple(q[2][:2]), q) for q in D.DESKS[k]):
            R.append({"id": f"desk_{kind}", "fr": fr, "r": s.fit(fr, r), "look": look, "chair": chair, "visitors": visitors})
        for id, fr, r, look in (fix.get(tuple(q[2][:2]), q) for q in D.CABINETS[k]):
            r = s.fit(fr, r)
            along = look in "NS"
            d = r[3] - r[1] if along else r[2] - r[0]
            id = model(id, d)
            q = {"id": id, "fr": fr, "r": r, "look": look}
            if id in MODULE:
                (_, y0, _), (_, y1, _) = CAT[id]["bbox"]
                b = max(-y0, d / 2 - .05)                                # shallow models stand up to 5 cm in front of the wall: nearest to the drawn piece
                back, v = {"N": r[1], "S": r[3], "E": r[0], "W": r[2]}[look], sum(VEC[look])
                q.update(origin=back + v * b, front=back + v * (b + y1), n=max(1, round(((r[2] - r[0]) if along else (r[3] - r[1])) / MODULE[id])))
            R.append(q)
        for a in R:                                                      # a neighbour that touches the drawn front of a cabinet gives way to the real front
            for b in R if "front" in a else []:
                if b is a or a["fr"] != b["fr"]:
                    continue
                j, v = (1 if a["look"] in "NS" else 0), sum(VEC[a["look"]])
                if min(a["r"][3 - j], b["r"][3 - j]) - max(a["r"][1 - j], b["r"][1 - j]) < .02:
                    continue
                e = j if v > 0 else j + 2                                # the side of b that looks at a
                over = (a["front"] - b["r"][e]) * v
                if 0 < over < .09 and (b["r"][(e + 2) % 4] - a["front"]) * v > .1 and ("front" not in b or (b["look"] in "NS") != (a["look"] in "NS")):
                    b["r"][e] = a["front"] + v * .002
        return R

    def pull(s, seats, solid=(), most=.05):
        """moves chairs backwards, all by the same distance, until they are clear of `solid` and of each other, at most 5 cm"""
        def shape(i, d):
            f = Frame(i["rot"], i["p"])
            return Polygon([f.B((x, y - d)) for x, y in SEAT[i["id"]]])
        for d in np.arange(0, most + .001, .005):
            g = [shape(i, d) for i in seats]
            if not any(a.intersects(b) for a in g for b in solid) and not any(a.intersects(b) for n, a in enumerate(g) for b in g[:n]):
                break
        for i in seats:
            i["p"] = [float(v) for v in Frame(i["rot"], i["p"]).B((0, -d))]

    def desk(s, q):
        (x0, y0, x1, y1), look, fr = q["r"], q["look"], q["fr"]
        c = np.array(((x0 + x1) / 2, (y0 + y1) / 2))
        size = (x1 - x0, y1 - y0) if look in "NS" else (y1 - y0, x1 - x0)
        v = np.array(VEC[look], float)
        table = s.add(q["id"], fr, c, look, wd=size)
        solid = under(table)
        s.pull([s.add("chair_task", fr, q["chair"], look)], solid)
        u = np.array((v[1], -v[0]))                                      # along the desk
        a = float(np.clip((np.array(q["chair"], float) - c) @ u, -(size[0] / 2 - .32), size[0] / 2 - .32))
        s.add("pc_monitor", fr, c + u * a + v * .045, look, z=.74 if q["id"] == "desk_bench" else .75)
        if q["visitors"]:
            s.pull([s.add("chair_visitor", fr, (x, y), ANG[OPP[look]] + da) for x, y, da in q["visitors"]], solid)

    def run(s, q):
        (x0, y0, x1, y1), look, along = q["r"], q["look"], q["look"] in "NS"
        L, d = (x1 - x0, y1 - y0) if along else (y1 - y0, x1 - x0)
        if q["id"] == "desk_return":
            s.add("desk_return", q["fr"], ((x0 + x1) / 2, (y0 + y1) / 2), look, wd=(L, d))
            return
        for i in range(q["n"]):
            m = (x0 if along else y0) + L * (i + .5) / q["n"]
            s.add(q["id"], q["fr"], (m, q["origin"]) if along else (q["origin"], m), look, wd=(L / q["n"], d))

    def build(s):
        k = s.k
        for q in s.pieces():
            s.desk(q) if "chair" in q else s.run(q)
        for r, chairs in D.TABLES.get(k, []):
            x0, y0, x1, y1 = r
            w, d = x1 - x0, y1 - y0
            t = s.add("table_meeting", "G", ((x0 + x1) / 2, (y0 + y1) / 2), 0. if w > d else 90., wd=(max(w, d), min(w, d)))
            C = [(l, s.add("chair_meeting", "G", (x, y), l)) for x, y, l in chairs]
            for side in "NESW":                                          # the chairs of one side stay in line
                s.pull([c for l, c in C if l == side], under(t), .045)
        for c, dia, chairs in D.ROUNDS.get(k, []):
            t = s.add("table_round_150", "G", c, 0.)
            s.pull([s.add("chair_meeting", "G", (x, y), float(rot)) for x, y, rot in chairs], under(t))
        if k in D.RECEPTION:
            r, front, staff, visitors = D.RECEPTION[k]
            x0, y0, x1, y1 = s.fit("G", r)
            size = (x1 - x0, y1 - y0) if front in "NS" else (y1 - y0, x1 - x0)
            t = s.add("reception_desk" if size[1] > .82 else "desk_exec", "G", ((x0 + x1) / 2, (y0 + y1) / 2), front, wd=size)
            s.pull([s.add("chair_task", "G", p, front) for p in staff], under(t))
            if visitors:
                s.pull([s.add("chair_visitor", "G", p, OPP[front]) for p in visitors], under(t))
        for table, id in ((D.KITCHEN, None), (D.BAR, "table_high")):     # one long piece against a wall
            if k not in table:
                continue
            r, front, *more = table[k]
            x0, y0, x1, y1 = s.fit("G", r)
            if id is None:
                at, v = more
                id = ("kitchen_counter", "kitchen_counter_c", "kitchen_counter_r")[v]
                more = {"v": v, "sink": [at, (y0 + y1) / 2] if front in "NS" else [(x0 + x1) / 2, at]}
            size, (vx, vy) = CAT[id]["size"], VEC[front]
            back = {"N": y0, "S": y1, "E": x0, "W": x1}[front] + (vx + vy) * size[1] / 2
            deep = size[1] if id == "table_high" else y1 - y0 if vy else x1 - x0
            s.add(id, "G", ((x0 + x1) / 2, back) if vy else (back, (y0 + y1) / 2), front, wd=(x1 - x0 if vy else y1 - y0, deep), **(more or {}))
        fix = {q[1]: q[2] for q in D.FIX.get(k, [])}
        for id, x, y, rot in (fix.get(tuple(q[1:3]), q) for q in D.LOOSE.get(k, [])):
            s.add(id, "G", (x, y), float(rot))
        return s.items


def zones(P, F, k, W):
    """zones of an office: net polygons between the walls, open areas are divided by the cuts of L06_data"""
    cuts, seeds = D.ZONES[k]
    lines = []
    for c in cuts:
        fr, c = (c[0], c[1:]) if isinstance(c[0], str) else ("G", c)
        lines += [(F[fr].B(p), F[fr].B(q)) for p, q in zip(c, c[1:])]
    out = []
    for kind, seed in seeds:
        z = pt.net_poly(P, seed, lines, extra_walls=W)
        assert z, f"office {k}: the seed {kind} {seed} is inside a wall"
        out.append({"kind": kind, "area": z["area"], "poly": z["poly"]})
        if z["holes"]:
            print(f"office {k}: zone {kind} {seed} has {len(z['holes'])} islands")
    return out


def layouts(P, F):
    out = {}
    for k in sorted(SEED):
        W, dd = partitions(P, F, k)
        out[f"L06-{k}"] = {"plan": {"walls": W, "doors": dd, "items": Office(P, F, k, W).build(), "zones": zones(P, F, k, W)}}
    out["common"] = {"items": []}                                        # page 22 draws no tables in the shelters
    return out


def main():
    P, F = plan()
    write_plan(P)
    Y = layouts(P, F)
    pt.save_plan(DATA / "layouts/L06.json", Y)
    for k, v in Y.items():
        if "plan" in v:
            print(k, {q: len(x) for q, x in v["plan"].items()})
    if "--audit" in sys.argv:
        pt.audit("L06")


if __name__ == "__main__":
    main()
