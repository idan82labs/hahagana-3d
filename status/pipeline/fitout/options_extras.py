#!/usr/bin/env python3
"""options_extras - restrained dressing of the drawn layout "plan": plants, pictures, desk things, screens in meeting rooms, machines on kitchen counters.

    python3 options_extras.py [L04 ...] [--office 01,07] [--seed 0]

Writes data/layouts.d/Lxx_extras.json { office: { extras: [items], stats } }; options_merge.py adds them to the layout "plan" as the separate keys
"extras" and "stats".  The drawn partitions, doors, items and zones are only read.  Every extra has to keep clear of door swings (the same zones as in
src/world/lib/fitout.js), of the drawn furniture (real models, options_check.py) and of the ways: everything that can be reached with a passage of 0.80 m in
the drawn layout can still be reached afterwards."""
import json, math, sys, time

import numpy as np
from shapely.geometry import Point, Polygon
from shapely.ops import unary_union

import options_check as C
import options_groups as G
import options_lib as L
import options_merge as M
import options_plan as P
import options_rooms as R
from options_lib import BODY, CAT, CLEAR, DOOR, Edge, Group, Space, V2, away, extent, left, parts, place_boxes, pose, pt, unit

DESKS = ("desk_bench", "desk_exec", "desk_return", "desk_sitstand")
SEATS = ("chair_task", "chair_meeting", "chair_visitor", "armchair_lounge", "cafe_chair", "bar_stool", "sofa_2", "sofa_3")
FRONT = {"cabinet_tall": .6, "cabinet_low": .55, "shelf_wall": .55, "credenza": .5, "lockers": .7, "kitchen_counter": .9, "kitchen_counter_c": .9, "kitchen_counter_r": .9, "kitchen_counter_s": .9, "fridge": .8, "printer_mfp": .8}


def item(id, p, rot=0, z=0, **k):
    e = {"id": id, "p": [float(p[0]), float(p[1])], "rot": float(rot) % 360}
    if z:
        e["z"] = z
    return {**e, **k}


def rooms(o, q):
    """the rooms of the drawn layout: [(Space, kind)] with everything that stands in them"""
    lay = R.Layout(o)
    solid = []
    for w in q["walls"]:
        a, b = V2(*w["a"]), V2(*w["b"])
        u = unit(b - a)
        k = left(u) * w["t"] / 2
        f = R.FACE["partition_glass" if "glass" in w["kind"] else "partition"]
        lay.faces += [Edge(a + k, b + k, f), Edge(b - k, a - k, f)]
        solid.append(pt.wall_poly(w).buffer(.002, join_style=2))
    lay.free = o.P.difference(unary_union(solid)) if solid else o.P
    I = q["items"]
    bx = C.boxes(I)
    zones = [(z["kind"], Polygon(z["poly"]).buffer(0)) for z in q.get("zones", [])]
    ways = []                                          # (door zone boxes, points to reach)
    for d in q["doors"]:
        ways += [L.poly_box(g, (0, 2.1)) for g in C.X.swing(d)]
        w = next((w for w in q["walls"] if w["id"] == d["wall"]), None)
        if w:
            u = unit(V2(*w["b"]) - V2(*w["a"]))
            for s in (-1, 1):
                c = V2(*d["c"]) + left(u) * s * (w["t"] / 2 + .30)
                ways.append([*c, d["w"] / 2 + .05, .30, *u, 0, 2.2])
    out = []
    for g in parts(lay.free):
        if g.area < 1.5:
            continue
        g = L.Polygon(g) if False else g
        E = lay.outline(R.orient(g, 1.))
        S = Space(R.orient(g, 1.), E, o.solids + o.fixtures, [], o.axis)
        inn = [k for k in range(len(I)) if g.buffer(.12).contains(Point(I[k]["p"]))]
        for k in inn:
            S.block([bx[k]], BODY if I[k]["id"] not in C.NOPAIR else L.FLAT)
            if I[k]["id"] in FRONT:
                e, b = I[k], bx[k]
                f = FRONT[e["id"]]
                S.block([[b[0] - b[5] * (b[3] + f / 2), b[1] + b[4] * (b[3] + f / 2), b[2], f / 2, *b[4:6], 0, 2.0]], CLEAR)
            if I[k]["id"].startswith("chair_task"):
                S.block([[*(V2(*I[k]["p"]) - left(V2(bx[k][4], bx[k][5])) * .50), .30, .28, bx[k][4], bx[k][5], 0, 2.0]], CLEAR)
        S.block(ways + [b for d in o.doors for b in d.swing + [d.landing(1.1)]], DOOR)
        S.items = []
        ent = [tuple(d.c + d.n * .6) for d in o.doors if g.distance(Point(d.c + d.n * .5)) < .05]
        for d in q["doors"]:
            w = next((w for w in q["walls"] if w["id"] == d["wall"]), None)
            if w:
                n = left(unit(V2(*w["b"]) - V2(*w["a"])))
                ent += [tuple(V2(*d["c"]) + n * s * .55) for s in (-1, 1) if g.contains(Point(V2(*d["c"]) + n * s * .55))]
        S.entry = ent
        S.acc = []
        if ent:
            wk = S.walk(r=.40)
            seats = [tuple(V2(*I[k]["p"]) - left(V2(bx[k][4], bx[k][5])) * .5) for k in inn if I[k]["id"] in ("chair_task",)]
            S.acc = [p for p in ent + seats if S.reached(wk, [p], .3)]
        ov = {}
        for k, z in zones:
            a = z.intersection(g).area
            if a > .3:
                ov[k] = ov.get(k, 0) + a
        kind = max(ov, key=ov.get) if ov else "open"
        out.append((S, kind, [I[k] for k in inn], [bx[k] for k in inn], g))
    return out


def on_top(I, b, tops=DESKS):
    """union of the table tops of one height -> polygon"""
    return unary_union([Polygon(L.corners([b[k]])[0]) for k, i in enumerate(I) if i["id"] in tops]) if I else Polygon()


def desk_things(I, b, rng, out):
    top = on_top(I, b)
    for k, m in enumerate(I):
        if m["id"] != "pc_monitor":
            continue
        z = m.get("z", .74)
        for id, chance in ((rng.choice(["desk_clutter_a", "desk_clutter_b"]), .62),):
            if rng.random() < chance:
                e = item(id, m["p"], m["rot"], z)
                if top.buffer(.004).contains(Polygon(L.corners(C.boxes([e]))[0])):
                    out.append(e)
    for k, d in enumerate(I):
        if d["id"] == "desk_exec" and rng.random() < .45:
            w, dp = d.get("wd") or CAT[d["id"]]["size"][:2]
            s = rng.choice([-1, 1])
            q = pose(*d["p"], d["rot"])
            x, y = s * (w / 2 - .14), dp / 2 - .20
            out.append(item("desk_lamp", (q[0] + x * q[2] - y * q[3], q[1] + x * q[3] + y * q[2]), d["rot"], .75))
        elif d["id"] == "desk_return" and rng.random() < .16:
            out.append(item(rng.choice(["books_stack", "plant_pothos", "vase_branch"]), d["p"], rng.uniform(0, 360), .74))


def tables(I, rng, out, S):
    for t in I:
        if t["id"].startswith("table_meeting") or t["id"].startswith("table_round"):
            z = CAT[t["id"]]["size"][2]
            out.append(item(rng.choice(["vase_branch", "books_stack"]), t["p"], rng.uniform(0, 360), z))
            w, d = t.get("wd") or CAT[t["id"]]["size"][:2]
            q = pose(*t["p"], t["rot"])
            ch = [c for c in I if c["id"].startswith("chair_meeting") and math.dist(c["p"], t["p"]) < max(w, d) / 2 + .7]
            n = 0
            for c in ch:
                if n >= 2 or rng.random() > .22:
                    continue
                f = left(V2(*pose(0, 0, c["rot"])[2:]))        # the way the sitter looks
                p = V2(*c["p"]) + f * .33
                e = item("laptop", p, c["rot"], z)
                if (Point(t["p"]).buffer(w / 2) if "round" in t["id"] else Polygon(L.corners(C.boxes([t]))[0])).buffer(-.01).contains(Polygon(L.corners(C.boxes([e]))[0])):
                    out.append(e)
                    n += 1
        elif t["id"] in ("side_table_round", "coffee_table_organic", "table_high") and rng.random() < .8:
            out.append(item(rng.choice(["books_stack", "vase_branch"]), t["p"], rng.uniform(0, 360), CAT[t["id"]]["size"][2]))
        elif t["id"].startswith(("cabinet_low", "credenza")) and rng.random() < .6:
            out.append(item(rng.choice(["shelf_decor", "plant_pothos", "books_stack", "vase_branch"]), t["p"], t["rot"], round(L.extent(t["id"], t.get("wd"), t.get("s", 1.))[5], 3)))


def kitchens(I, b, S, rng, out):
    for k, e in enumerate(I):
        if not e["id"].startswith("kitchen_counter"):
            continue
        w = (e.get("wd") or CAT[e["id"]]["size"])[0]
        q = pose(*e["p"], e["rot"])
        T = lambda x, y: (q[0] + x * q[2] - y * q[3], q[1] + x * q[3] + y * q[2])
        X = (V2(*e["sink"]) - q[:2]) @ q[2:] if "sink" in e else 0.
        free = [x for x in np.arange(-w / 2 + .25, w / 2 - .22, .5) if abs(x - X) > .55]
        ids = ["coffee_machine", "water_bar", "microwave", "dish_rack"][:max(1, min(4, int(w / .9)))]
        for x, id in zip(free if X > 0 else free[::-1], ids):
            out.append(item(id, T(x, -.03 if id != "dish_rack" else 0), e["rot"], .90))
        # wall units only where a solid wall runs behind the whole counter
        back = [V2(*T(x, -.40)) for x in np.linspace(-w / 2 + .05, w / 2 - .05, 7)]
        if 1.1 < w < 3.5 and all(S.dist(np.array([p]), ("wall", "part"))[0] < .22 for p in back):
            y = -(CAT[e["id"]]["size"][1] / 2)
            s = "_s" if w < 1.7 else ""
            out.append(item("kitchen_wall_units" + s, T(0, y + .175), e["rot"], 0, wd=[w, CAT["kitchen_wall_units" + s]["size"][1]]))
            out.append(item("kitchen_splash", T(0, y + .008), e["rot"], 0, wd=[w, CAT["kitchen_splash"]["size"][1]]))


def dress(o, q, seed=0):
    rng = np.random.default_rng([seed, int(o.raw["index"]), 77])
    out = []
    for S, kind, I, b, g in rooms(o, q):
        n0 = len(out)
        A = g.area
        desk_things(I, b, rng, out)
        tables(I, rng, out, S)
        kitchens(I, b, S, rng, out)
        gl = lambda P: S.dist(P, ("glass", "punched"))
        # rug under a group of armchairs
        arm = [V2(*i["p"]) for i in I if i["id"].startswith(("armchair", "sofa"))]
        used = []
        for a in arm:
            c = [p for p in arm if math.dist(a, p) < 2.6]
            if len(c) > 1 and not any(math.dist(a, u) < 2.6 for u in used):
                m = np.mean(c, 0)
                used.append(m)
                S.place([Group("rug").it("rug_round", 0, 0), Group("rug").it("rug_rect", 0, 0, 0, 2.4, 1.7), Group("rug").it("rug_rect", 0, 0, 0, 2.0, 1.4)], S.grid(.1, (0, 90)), lambda P, _: np.hypot(*(P[:, :2] - m).T) + np.where(np.hypot(*(P[:, :2] - m).T) > .6, 1e7, 0), tries=1, reach=False)
        # meeting rooms: screen on the wall the table looks at, whiteboard
        big = max((i for i in I if i["id"].startswith(("table_meeting", "table_round"))), key=lambda i: (i.get("wd") or [1.2])[0], default=None)
        if kind in ("meeting", "private") and big is not None and A > 9:
            ax = pose(0, 0, big["rot"])[2:]
            if (big.get("wd") or [1, 1])[0] < (big.get("wd") or [1, 1])[-1]:
                ax = left(ax)
            r = type("Room", (), {})()
            r.S, r.D = S, 99.
            R._tv(r, rng, (V2(*big["p"]), ax))
            if A > 14 and rng.random() < .7:
                S.place(G.single("whiteboard", tag="board", w=1.5), S.along(("wall", "part"), .1, gap=0), lambda P, _: rng.random(len(P)), reach=False, tries=5)
        # plants: corners near the daylight first
        most = {"private": 1, "meeting": 1, "reception": 1, "lounge": 2, "kitchen": 1, "storage": 0, "clinic": 1}.get(kind, 1)
        most = max(most, int(A / 28)) if kind != "storage" else 0
        for i in range(most):
            if kind == "private" and rng.random() < .22:
                continue
            used = [p[:2] for t, p, _ in S.groups if t == "plant"]
            ks = ["plant_ficus", "plant_monstera", "plant_palm", "plant_snake"]
            rng.shuffle(ks)
            for k in ks[:2] + ["plant_snake"]:
                cost = lambda P, _: np.minimum(S.dist(P, ("wall", "part", "pglass")), 2) + np.minimum(gl(P), 3) * .4 + np.where(away(P, used) < 2.6, 4, 0) + rng.random(len(P)) * .15
                if S.place(G.plant(rng, k), S.grid(.12, (0,)), cost, tries=14, r=.40):
                    break
        # pictures
        for i in range(max(1, int(A / 26)) if kind != "storage" and A > 6 else 0):
            if rng.random() < .25:
                continue
            used = [p[:2] for t, p, _ in S.groups if t in ("art", "tv", "board")]
            S.place(G.art(rng), S.along(("wall", "part"), .15, gap=0), lambda P, _: np.where(away(P, used) < 1.9, 50, 0) + rng.random(len(P)), reach=False, tries=4)
        if kind in ("private", "open", "reception") and A > 8 and rng.random() < .35:
            S.place(G.single("coat_stand"), S.along(("wall", "part"), .1), lambda P, _: rng.random(len(P)), tries=8, r=.40)
        out += S.items
    return out


def clean(o, q, ex):
    """drops every extra that touches anything (real models) -> (extras, how many went)"""
    gone = 0
    for _ in range(3):
        rep = [r for r in C.check(o, {**q, "extras": ex}, "plan") if r[0] in C.HARD]
        if not rep:
            break
        bad = set()
        n = {}
        for i, e in enumerate(ex):
            n.setdefault(C.tag(e), []).append(i)
        for w, t, s in rep:
            names = [x for x in t.replace(" stands outside the office", "").split(" / ")]
            names = [x.split(" at door ")[0].split(" in ")[0] for x in names]
            for x in reversed(names):                  # the later one of two extras goes
                if x in n:
                    bad.update(n[x])
                    break
        if not bad:
            break
        gone += len(bad)
        ex = [e for i, e in enumerate(ex) if i not in bad]
    return ex, gone


def run(level, offices=None, seed=0, write=True):
    O, LV = L.load(level)
    R.Layout.level = LV
    out = {}
    for o in O:
        q = o.drawn
        if not q or offices and o.id.split("-")[1] not in offices:
            continue
        t = time.process_time()
        ex, gone = clean(o, q, dress(o, q, seed))
        ex = [{**e, "p": [round(float(v), 3) for v in e["p"]], "rot": round(float(e["rot"] + 180) % 360 - 180, 1)} for e in ex]
        z = [(k["kind"], k["poly"]) for k in q.get("zones", [])]
        out[o.id] = {"extras": ex, "stats": P.numbers(q["items"], z, o.area)}
        print(f"{o.id}: {len(ex)} extras ({gone} dropped), {out[o.id]['stats']} {time.process_time() - t:.1f}s", flush=True)
    C.save()
    if write:
        f = M.SRC / f"{level}_extras.json"
        old = json.loads(f.read_text()) if f.exists() and offices else {}
        old.update(out)
        M.write(f, M.dumps({o.id: old[o.id] for o in O if o.id in old}))
        M.merge(level)
    return out


if __name__ == "__main__":
    a = sys.argv[1:]
    of = a[a.index("--office") + 1].split(",") if "--office" in a else None
    for v in [x for x in a if len(x) == 3 and x[0] == "L"] or ["L04", "L02", "L03", "L05", "L06"]:
        run(v, of, int(a[a.index("--seed") + 1]) if "--seed" in a else 0)
