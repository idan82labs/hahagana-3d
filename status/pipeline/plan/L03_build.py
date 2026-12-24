#!/usr/bin/env python3
"""L03_build - writes data/plan/L03.json and data/layouts/L03.json from the measured numbers in L03_data.py and the shared shell in
common.json.  Run again after a change of either:  python3 pipeline/plan/L03_build.py [--furniture] [--audit]
--furniture = only the layouts, the notes and the list of gaps, with the walls of the present plan file (quick)

What it does with the measured numbers
  walls     closes the joints (mitre at bends, wall axis at T-joints, faces of columns and facade); rooms and zones follow from the walls
  desks     "wd" = drawn size, edges that touch a wall trimmed to GAP in front of its face; private desks are desk_exec, but desk_bench where the
            chairs are drawn in the place of its drawers or front panel (D.PLAIN)
  "drawn"   box on the page (middle and size) of every piece that stands or measures more than 1 cm differently
  storage   long runs are cut into equal units near the catalogue width, back at the wall.  The models stretch in width only: where the drawn depth
            is more than 4.5 cm away from theirs the whole unit is scaled ("s", 0.69 ... 1.26), so every front stands within 5 cm of the
            drawn line.  "wd" = footprint of the unit in the scene
  kitchens  the counter is 0.65 deep (drawn 0.52-0.61), back at the wall
  column    a piece drawn around a free-standing column stays as drawn and says so: "around": id of the column
  reception p = middle of the drawn counter; the models are 0.90 deep, drawn are 0.58-0.73 (exceptions: D.REC_SHIFT)
  monitors  one on every desk with a black laptop symbol, in front of its chair, 4.5 cm behind the middle (cable flap)
  chairs    at the drawn place; where the model would touch a pedestal, gable or front panel at the nearest free place, at most 5 cm away, one 16 cm
            (D.NUDGE, found by "L03_check.py settle" on the output of "L03_build.py --drawn")"""
import json, math, sys
from pathlib import Path

import numpy as np
from shapely.geometry import LineString, Point, Polygon, box
from shapely.ops import unary_union

sys.path.insert(0, str(Path(__file__).resolve().parent))
import L03_data as D
import plantools as pt

LEVEL, PAGE = "L03", 19
GAP = .005                                    # distance kept between furniture and wall faces
MODULE = {"cabinet_low": 1.2, "cabinet_tall": 1.0, "shelf_wall": 1.6, "credenza": 1.6}      # catalogue length; longer runs are cut into equal units
TOP = {"desk_bench": .74, "desk_exec": .75}   # desk tops, for the monitors
DEEP = {"cabinet_low": (.225, .249), "cabinet_tall": (.225, .249), "shelf_wall": (.175, .238), "credenza": (.225, .225), "kitchen_counter": (.325, .325)}     # model: middle to back, to front
NEAR = .045                                   # a front may stand that far from the drawn line before the unit is scaled
ROUND_OUT = .045                              # chairs of round tables: drawn tops 1.38 and 1.58 m, model 1.50 m
CAT = pt._catalog()
oid = lambda no: f"{LEVEL}-{no.zfill(2) if no.isdigit() else no.zfill(3)}"       # "4" -> L03-04, "2a" -> L03-02a
U = {"E": (1, 0), "W": (-1, 0), "N": (0, 1), "S": (0, -1)}
LOG = []


# ------------------------------------------------------------------------------------------------------------------------ geometry
def vec(w, end="b"):
    a, b = np.array(w["a"], float), np.array(w["b"], float)
    u = (b - a) / np.linalg.norm(b - a)
    return u if end == "b" else -u


def mitre(w1, e1, w2, e2):
    """both ends to the crossing of the axes, prolonged so that the outer corners of the two flat ends coincide"""
    p, u, q, v = np.array(w1[e1], float), vec(w1, e1), np.array(w2[e2], float), vec(w2, e2)
    s = ((q - p)[0] * v[1] - (q - p)[1] * v[0]) / (u[0] * v[1] - u[1] * v[0])
    x = p + u * s
    k = math.tan(math.acos(float(np.clip(-(u @ v), -1, 1))) / 2)
    w1[e1], w2[e2] = [round(float(c), 4) for c in x + u * k * w2["t"] / 2], [round(float(c), 4) for c in x + v * k * w1["t"] / 2]


def close_facade(walls, ring):
    """a wall that meets a slanted facade is prolonged until its flat end has closed the wedge"""
    for w in walls:
        for e in "ab":
            p = np.array(w[e], float)
            for i in range(len(ring)):
                q, r = np.array(ring[i], float), np.array(ring[(i + 1) % len(ring)], float)
                d = (r - q) / np.linalg.norm(r - q)
                if min(abs(d)) < .05 or LineString([q, r]).distance(Point(p)) > .03:
                    continue
                f = abs(vec(w, e) @ d) / max(1e-6, math.sqrt(max(0, 1 - (vec(w, e) @ d) ** 2)))        # tan of the deviation from square
                if .02 < f < 1.5:
                    w[e] = [round(float(c), 4) for c in p + vec(w, e) * w["t"] / 2 * f]


def local(p, rot):
    c, s = math.cos(math.radians(rot)), math.sin(math.radians(rot))
    return (lambda x, y: ((x - p[0]) * c + (y - p[1]) * s, -(x - p[0]) * s + (y - p[1]) * c)), (lambda u, v: (p[0] + u * c - v * s, p[1] + u * s + v * c))


def foot(it, size=None):
    w, d = size or it.get("wd") or CAT[it["id"]]["size"][:2]
    _, f = local(it["p"], it.get("rot", 0))
    return Polygon([f(-w / 2, -d / 2), f(w / 2, -d / 2), f(w / 2, d / 2), f(-w / 2, d / 2)])


def fit(name, x, y, rot, w, d, obstacles, sides=(0, 1, 2, 3)):
    """trim the rectangle at every wall it touches, on the side (-x, -y, +x, +y) where the cut is smallest.  A free-standing column that
    stands more than 3 cm inside the drawn rectangle is left there - the furniture is fitted around it, as drawn - and its id is returned"""
    g, f = local((x, y), rot)
    e, around = [-w / 2, -d / 2, w / 2, d / 2], []
    near = [(i, Polygon([g(*c) for c in o.exterior.coords[:-1]])) for i, o in obstacles if o.distance(Point(x, y)) < math.hypot(w, d) / 2 + .1]
    for _ in range(3):
        for i, o in near:
            q = o.intersection(box(e[0] - GAP + 1e-4, e[1] - GAP + 1e-4, e[2] + GAP - 1e-4, e[3] + GAP - 1e-4))
            if q.area < 1e-7:
                continue
            a = q.bounds
            cut = [a[2] + GAP - e[0], a[3] + GAP - e[1], e[2] - a[0] + GAP, e[3] - a[1] + GAP]
            k = min(sides, key=lambda k: cut[k])
            if i and cut[k] > .03:
                around += [i] * (i not in around)
                continue
            e[k] += cut[k] if k < 2 else -cut[k]
            if cut[k] > .03:
                LOG.append(f"{name}: {('-x', '-y', '+x', '+y')[k]} edge trimmed by {cut[k] * 100:.1f} cm at a wall or a deeper model")
    if around:
        LOG.append(f"{name}: fitted around {', '.join(around)}")
    return (*f((e[0] + e[2]) / 2, (e[1] + e[3]) / 2), rot, e[2] - e[0], e[3] - e[1], around)


# ---------------------------------------------------------------------------------------------------------------------------- plan
def build_plan():
    P = pt.load_level(LEVEL, own={})
    shared = {k: [pt.key_of(k, e) for e in P.get(k, [])] for k in pt.LISTS}
    # demising walls
    W = [{"id": i, "kind": "demising", "a": list(a), "b": list(b), "t": t, "office": oid(o[0]) if o else None, **({"offices": [oid(q) for q in o]} if len(o) > 1 else {})}
         for i, (o, a, b, t) in D.DEMISING.items()]
    W = pt.tidy_walls(W, P)
    by = {w["id"]: w for w in W}
    for a, e, b, f in D.BENDS:
        mitre(by[a], e, by[b], f)
    close_facade(W, P["inner"])
    P["walls"] += W
    # doors
    for d in P["doors"]:
        if d["id"] in D.SHARED_ENTRANCE:
            d["office"] = oid(D.SHARED_ENTRANCE[d["id"]])
        d.update(D.SHELL_FIX.get(d["id"], {}))
    walls = {w["id"]: w for w in P["walls"]}
    r3 = lambda p: [round(float(c), 3) for c in p]
    for i, (w, o, c, h, to) in D.ENTRANCE.items():
        c, u, n = np.array(c), np.array(U[h]), np.array(U[to])
        q = c + u * .515 + n * walls[w]["t"] / 2
        P["doors"].append({"id": i, "kind": "single", "wall": w, "c": r3(c), "w": 1.1, "h": 2.12, "hinge": r3(q), "open_to": r3(q + n * 1.03), "office": oid(o)})
    for i, (w, o, c, wd, (h1, l1), (h2, l2), to) in D.DOUBLE.items():
        c, n = np.array(c), np.array(U[to])
        q = [c + np.array(U[h]) * (wd / 2 - .035) + n * walls[w]["t"] / 2 for h in (h1, h2)]
        P["doors"].append({"id": i, "kind": "double", "wall": w, "c": r3(c), "w": wd, "h": 2.3, "hinge": r3(q[0]), "open_to": r3(q[0] + n * l1), "hinge2": r3(q[1]), "open_to2": r3(q[1] + n * l2),
                           **({"office": oid(o)} if o else {})})
    # rooms
    for o, (area, seed) in D.OFFICES.items():
        no = D.PRINTED.get(o, o)
        P["rooms"].append(pt.room_entry(P, oid(o), "office", f"משרד {no}", seed, area, no=no))
    for i, kind, name, area, seed, cuts, more in D.ROOMS:
        P["rooms"].append(pt.room_entry(P, i, kind, name, seed, area, cuts=cuts, **more))
    lab = {l["no"]: l["p"] for l in pt.labels(LEVEL) if l["no"]}
    plain = [l for l in pt.labels(LEVEL) if not l["no"]]
    for r in P["rooms"]:
        r.pop("area_printed_by_level", None)
        l = lab.get(r.get("no")) or next((q["p"] for q in plain if q["area"] == r.get("area_printed") and Polygon(r["poly"]).buffer(.3).contains(Point(q["p"]))), None)
        if l:
            r["label"] = l
        if r["id"] == "C-balcony-asg":
            r["office"] = oid("1")
    # brochure rule; without the balconies, because gross_areas() would give them half of the facade between them and the offices
    G = pt.gross_areas({**P, "rooms": [r for r in P["rooms"] if r["kind"] not in pt.OUTSIDE]}, .01)
    for r in P["rooms"]:
        if r["kind"] not in pt.OUTSIDE:
            r["area_gross"] = G[r["id"]]
        if r["id"] == oid("1"):
            r["area_check"] = False
            r["area_note"] = f"{r['area_gross']} m2 by the brochure's rule, {r['area_printed']} printed; the audit is told to skip it because its raster gives half of the balcony facade to the balcony (129.4)"
    P["fixtures"] += [dict(f) for f in D.FIXTURES]
    P["symbols"] += [{**q, "poly": [list(c) for c in q["poly"]]} for q in D.SYMBOLS]
    P["dims"] = [{"printed_cm": q["printed_cm"], "a": q["a"], "b": q["b"], "measured": q["measured"],
                  **next((dict(explained=t) for (cm, x, y), t in D.EXPLAINED.items() if cm == q["printed_cm"] and math.dist((x, y), q["a"]) < .1), {})} for q in pt.dims(LEVEL) if q["printed_cm"]]
    for q in pt.check_dims(P, LEVEL):               # the same distance between the digitised lines, and which lines they are
        d = next(d for d in P["dims"] if d["printed_cm"] == q["printed_cm"] and math.dist(d["a"], q["a"]) < .02 and math.dist(d["b"], q["b"]) < .02)
        if "explained" not in d:
            d.update(drawn_cm=q["measured"], refs=q["refs"])
    for k in pt.LISTS:
        for e in P.get(k, []):
            e.pop("src", None)
    mine = {k: {pt.key_of(k, e) for e in P.get(k, [])} for k in pt.LISTS}
    drop = [i for k in pt.LISTS for i in shared[k] if i and i not in mine[k]]
    head = {"schema": "status-plan/1", "level": LEVEL, "applies_to": [LEVEL],
            "source": {"page": PAGE, "kind": "raster 300 dpi + vector dimensions; shell from common.json", "built_by": "pipeline/plan/L03_build.py"}}
    notes = {**{k: v for k, v in P.get("notes", {}).items() if k in ("area_rule", "walls", "doors", "facade", "modules", "columns", "lifts")}, **D.NOTES}
    keep = ("corners", "outline", "inner", "slab", "walls", "solids", "doors", "facade", "stairs", "elevators", "rooms", "fixtures", "symbols", "dims", "notes_level")
    return {**head, **{k: P[k] for k in keep if k in P}, **({"remove": drop} if drop else {}), "notes": notes}


# ------------------------------------------------------------------------------------------------------------------------- layouts
def build_layouts(P):
    shell = [(None, pt.wall_poly(w)) for w in P["walls"] if pt.full_height(w)] + [(s["id"] if s["kind"] == "column" else None, pt.solid_poly(s)) for s in P["solids"]]
    sides = [Polygon([a, b, b2, a2]) for a, b, a2, b2 in ((P["inner"][i], P["inner"][(i + 1) % len(P["inner"])], *outwards(P["inner"], i)) for i in range(len(P["inner"])))]
    out = {}
    for o in D.OFFICES:
        room = next(r for r in P["rooms"] if r["id"] == oid(o))
        W = []
        for k, (a, b, t) in D.PARTITIONS.get(o, {}).items():
            thin = t < .07 and k not in D.SOLID_THIN.get(o, ())
            W.append({"id": f"{oid(o)}-{k}", "kind": "partition_glass" if thin else "partition", "a": list(a), "b": list(b), "t": t, "office": oid(o)})
        W = pt.tidy_walls(W, P)
        by = {w["id"][len(oid(o)) + 1:]: w for w in W}
        for a, e, b, f in D.BENDS_IN.get(o, ()):
            mitre(by[a], e, by[b], f)
        for k, e in D.FIXED.get(o, ()):
            by[k][e] = list(D.PARTITIONS[o][k]["ab".index(e)])
        close_facade(W, P["inner"])
        for k, (a, b, t, h) in D.BOXING.get(o, {}).items():
            W.append({"id": f"{oid(o)}-{k}", "kind": "partition", "a": list(a), "b": list(b), "t": t, "office": oid(o), "h": h, "assumed": True})
        DR = []
        for i, (w, c, h, to) in enumerate(D.DOORS.get(o, ()), 1):
            w = by[w]
            c, u, n = np.array(c), np.array(U[h]), np.array(U[to])
            q = c + u * .4 + n * w["t"] / 2
            DR.append({"id": f"{oid(o)}-d{i}", "kind": "glass" if w["kind"] == "partition_glass" else "single", "wall": w["id"], "c": [round(float(v), 3) for v in c], "w": .8, "h": 2.35 if w["kind"] == "partition_glass" else 2.12,
                       "hinge": [round(float(v), 3) for v in q], "open_to": [round(float(v), 3) for v in q + n * .8]})
        solid = [s for s in shell if s[1].distance(Polygon(room["poly"])) < .3] + [(None, q) for q in sides + [pt.wall_poly(w) for w in W]]
        items = furniture(o, solid)
        zones, free = [], Polygon(room["poly"])
        X = [w for w in W if not w.get("h")]
        cuts, seeds = D.ZONES[o]
        for kind, seed in seeds:
            z = pt.net_poly(P, seed, cuts, extra_walls=X)
            if z is None:
                LOG.append(f"!! {oid(o)} zone {kind} {seed}: the point lies in a wall")
                continue
            q = Polygon(z["poly"], z["holes"]).buffer(0).buffer(-2e-3, join_style=2).buffer(2e-3, join_style=2)        # no hairlines where a cut ends in a wall
            q = max(getattr(q, "geoms", [q]), key=lambda g: g.area)
            if q.difference(free.buffer(.01)).area > .02:
                LOG.append(f"!! {oid(o)} zone {kind} {seed}: {q.difference(free).area:.2f} m2 belong to another zone or office")
            free = free.difference(q.buffer(1e-3))
            zones.append({"kind": kind, "area": round(q.area, 2), "poly": pt.round_poly(q)})
        free = free.difference(unary_union([pt.wall_poly(w).buffer(2e-3, join_style=2) for w in X]))
        for q in getattr(free, "geoms", [free]):
            if q.area > .03:
                LOG.append(f"!! {oid(o)}: {q.area:.2f} m2 around ({q.representative_point().x:.2f}, {q.representative_point().y:.2f}) belong to no zone")
        out[oid(o)] = {"plan": {"walls": W, "doors": DR, "items": items, "zones": zones}}
    out["common"] = {"note": "tables and chairs drawn in the shared shelter, the same objects as in data/plan/L03.json fixtures (same uid): place them once",
                     "items": [{k: f[k] for k in ("id", "p", "rot", "wd", "uid") if k in f} for f in P["fixtures"] if f.get("room") in ("A-shelter", "B-shelter") and ("table" in f["id"] or "chair" in f["id"])]}
    return out


def outwards(ring, i):
    """the edge i of the ring shifted 0.6 m to the outside"""
    a, b = np.array(ring[i], float), np.array(ring[(i + 1) % len(ring)], float)
    u = (b - a) / np.linalg.norm(b - a)
    n = np.array((u[1], -u[0])) * .6
    return tuple(a + n), tuple(b + n)


def furniture(o, solid):
    R = lambda v: round(float(v), 3)
    items, desks = [], []

    def put(id, x, y, rot=0, wd=None, z=None, **k):
        it = {"id": id, "p": [R(x), R(y)], "rot": round(float(rot) % 360, 2), **({"wd": [R(wd[0]), R(wd[1])]} if wd else {}), **({"z": z} if z else {}), **k}
        items.append(it)
        return it
    def seat(id, x, y, rot):
        dx, dy = (0, 0) if "--drawn" in sys.argv else D.NUDGE.get(o, {}).get((R(x), R(y)), (0, 0))
        return put(id, R(x) + dx, R(y) + dy, rot)

    deeper = []                                                # kitchen counters and receptions are deeper than drawn: a bar or shelf beside one ends there
    corners = lambda f, u, v0, v1: Polygon([f(-u, v0), f(u, v0), f(u, v1), f(-u, v1)])
    for name, id, x, y, rot, w, d in sorted(D.ITEMS.get(o, ()), key=lambda i: not i[1].startswith(("kitchen", "reception"))):
        id = "desk_bench" if name in D.PLAIN.get(o, ()) else id
        page = (x, y, w, d)
        kind = id[:-2] if id[-2:] in ("_c", "_r") else id
        stop = solid + [(None, g) for g in deeper if (kind in MODULE or name == "bar") and g.intersection(corners(local((x, y), rot)[1], w / 2, -d / 2, d / 2)).area > .002]
        x, y, rot, w, d, around = fit(f"{oid(o)} {name}", x, y, rot, w, d, stop)
        to_box, to_b = local((x, y), rot)                      # frame of the drawn box
        back, front = DEEP.get(kind, (d / 2, d / 2))
        z, m, mid = 1, 0, 0                                    # scale of the model; its middle in front of and along the drawn middle
        if kind in DEEP:
            if kind in MODULE and (abs(d - back - front) > NEAR or name in D.EXACT.get(o, ())):
                z = round(min(max(d / (back + front), .69), 1.26), 3)
            back, front = back * z, front * z
            if any(q.distance(Point(to_b(0, -d / 2))) < .05 for _, q in solid):
                m = max(back - d / 2, d / 2 - NEAR - front)
            else:                                              # niche, only the front line is drawn
                m = d / 2 - front
                LOG.append(f"{oid(o)} {name}: no wall behind it")
            if not around:                                     # the front of a deeper model may reach a slanted wall
                a, b, _, w, _, _ = fit(f"{oid(o)} {name} (model)", *to_b(0, m + (front - back) / 2), rot, w, back + front, stop, (0, 2))
                mid = to_box(a, b)[0]
            if kind in MODULE and abs(m + front - d / 2) > NEAR + .001:
                LOG.append(f"{oid(o)} {name}: front {(m + front - d / 2) * 100:+.1f} cm from the drawn line")
        elif kind.startswith("reception"):
            back = front = CAT[id]["size"][1] / 2
            m = D.REC_SHIFT.get(o, 0)
        if kind.startswith(("kitchen", "reception")):
            deeper.append(corners(lambda u, v: to_b(mid + u, m + v), w / 2, -back, front))
        n = max(1, round(w / MODULE[kind] / z)) if kind in MODULE else 1
        for i in range(n):
            u = mid + w / n * (i + .5) - w / 2
            drawn = {"p": [R(v) for v in to_b(u, 0)], "wd": [R(w / n), R(d)]} if abs(m) > .01 or abs(back + front - d) > .01 else None
            if n == 1 and max(math.dist(page[:2], (x, y)), abs(page[2] - w), abs(page[3] - d)) > .01:    # trimmed
                drawn = {"p": [R(v) for v in page[:2]], "wd": [R(v) for v in page[2:]]}
            it = put(id, *to_b(u, m), rot + 180 * (id == "desk_return"), (w / n, back + front), **({"s": z} if z != 1 else {}), **({"run": name} if n > 1 else {}), **({"around": around[0]} if around else {}),
                     **({"note": D.NOTE[o, name]} if (o, name) in D.NOTE else {}), **({"v": {"_c": 1, "_r": 2}.get(id[-2:], 0), "sink": list(D.SINK[o])} if kind == "kitchen_counter" else {}), **({"drawn": drawn} if drawn else {}))
        if id in TOP and name not in D.NO_SCREEN.get(o, ()):
            desks.append(it)
    people = []
    for t, x, y, rot in D.CHAIRS.get(o, ()):
        c = seat("chair_task" if t == "t" else "chair_visitor", x, y, rot)
        if t == "t":
            people.append(c)
    if o in D.ROUND:
        x, y, dia, n, r, a0 = D.ROUND[o]
        put("table_round_150", x, y, 0, dia=dia)
        r += ROUND_OUT
        for i in range(n):
            a = a0 + 360 / n * i
            dx, dy, turn = D.ROUND_HAND.get(o, {}).get(i, (0, 0, 0))
            seat("chair_meeting", x + r * math.cos(math.radians(a)) + dx, y + r * math.sin(math.radians(a)) + dy, a + 90 + turn)
    if o in D.LONG:
        (id, x, y, w, d), xs, (ys, yn), (xw, xe) = D.LONG[o]
        for q in xs:
            seat("chair_meeting", q, ys, 0)
            seat("chair_meeting", q, yn, 180)
        seat("chair_meeting", xw, y, 270)
        seat("chair_meeting", xe, y, 90)
    for x, y, dia in D.SMALL.get(o, ()):
        put("side_table_round" if dia > .5 else "lobby_side_brass", x, y, 0, (dia, dia))
    for x, y, rot in D.LOUNGE.get(o, ()):
        seat("armchair_lounge", x, y, rot)
    # monitors: every desk of the plan has one black laptop symbol and one chair; screen in front of the chair, on the middle of the top
    for t in desks:
        g, f = local(t["p"], t["rot"])
        best = min(people, key=lambda c: abs(g(*c["p"])[0]) + 2 * abs(g(*c["p"])[1] + t["wd"][1] / 2) + (9 if abs((c["rot"] - t["rot"] + 180) % 360 - 180) > 20 else 0), default=None)
        u, v = g(*best["p"]) if best else (0, 9)
        if abs(u) > t["wd"][0] / 2 or not -.95 < v < 0:
            LOG.append(f"{oid(o)} {t['id']} {t['p']}: no chair in front of it")
            u = 0
        if t["id"] == "desk_exec" and u > .12:
            LOG.append(f"{oid(o)} {t['id']} {t['p']}: the user sits in front of the drawers")
        m = t["wd"][0] / 2 - .33
        put("pc_monitor", *f(max(-m, min(m, u)), 0 if "around" in t else min(.045, t["wd"][1] / 2 - .29)), t["rot"], z=TOP[t["id"]])
    return items


# ------------------------------------------------------------------------------------------------------------------------- output
def main():
    if "--furniture" in sys.argv:
        P = json.loads((pt.DATA / f"plan/{LEVEL}.json").read_text(encoding="utf-8"))
        P["notes"] = {**P["notes"], **D.NOTES}
    else:
        P = build_plan()
    pt.save_plan(pt.DATA / f"plan/{LEVEL}.json", P)
    L = build_layouts(P)
    pt.save_plan(pt.DATA / f"layouts/{LEVEL}.json", L)
    (pt.DATA / f"gaps/plans_{LEVEL}.json").write_text(json.dumps(D.GAPS, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    for t in LOG:
        print("  ", t)
    n = sum(len(v["plan"]["items"]) for k, v in L.items() if "plan" in v)
    print(f"{LEVEL}: {len(P['walls'])} walls, {len(P['doors'])} doors, {len(P['rooms'])} rooms, {len(P['dims'])} dims; layouts: {sum(len(v['plan']['walls']) for v in L.values() if 'plan' in v)} partitions,"
          f" {sum(len(v['plan']['doors']) for v in L.values() if 'plan' in v)} doors, {n} items")
    if "--audit" in sys.argv:
        pt.audit(LEVEL)


if __name__ == "__main__":
    main()
