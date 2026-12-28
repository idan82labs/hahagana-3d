#!/usr/bin/env python3
"""options_extras - restrained dressing of the drawn layout "plan": plants, pictures, desk things, screens in meeting rooms, machines on kitchen counters.

    python3 options_extras.py [L04 ...] [--office 01,07] [--seed 0]

Writes data/layouts.d/Lxx_extras.json { office: { for, extras: [items] } }; options_merge.py adds them to the layout "plan" as the separate key
"extras".  The drawn partitions, doors, items and zones are only read.  Every extra has to keep clear of door swings (the same zones as in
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
import options_ways as Y
from options_lib import BODY, CAT, CLEAR, DOOR, Edge, Group, Space, V2, away, left, parts, pose, pt, unit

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
        S.entry, S.acc = ent[:1], []
        if ent:                                            # one door is the start, all others must stay within reach
            wk = []
            for e in ent:
                S.entry = [e]
                wk.append(S.walk(r=.40))
            m = max(range(len(ent)), key=lambda k: sum(S.reached(wk[k], [p], .3) for p in ent))
            S.entry = [ent[m]]
            seats = [tuple(V2(*I[k]["p"]) - left(V2(bx[k][4], bx[k][5])) * .5) for k in inn if I[k]["id"] in ("chair_task",)]
            S.acc = [p for p in ent + seats if S.reached(wk[m], [p], .3)]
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
                if S.place(G.plant(rng, k), S.grid(.12, (0,)), cost, tries=14):
                    break
        # pictures
        for i in range(max(1, int(A / 26)) if kind != "storage" and A > 6 else 0):
            if rng.random() < .25:
                continue
            used = [p[:2] for t, p, _ in S.groups if t in ("art", "tv", "board")]
            S.place(G.art(rng), S.along(("wall", "part"), .15, gap=0), lambda P, _: np.where(away(P, used) < 1.9, 50, 0) + rng.random(len(P)), reach=False, tries=4)
        if kind in ("private", "open", "reception") and A > 8 and rng.random() < .35:
            S.place(G.single("coat_stand"), S.along(("wall", "part"), .1), lambda P, _: rng.random(len(P)), tries=8)
        out += S.items
    return out


WIDE = (1.10, 1.00, .90, .80, .70, .60)
IN_WAY = .004                                          # m2 of a lane that a leaf may cover
SMALLER = {"plant_palm": ["plant_palm", "plant_ficus", "plant_snake"], "plant_ficus": ["plant_ficus", "plant_snake"], "plant_monstera": ["plant_monstera", "plant_snake"]}


def lost(o, q, ex, base):
    """does something of the extras make a way narrower than it is in the drawing?  Ways of 1.10 m and more keep 1.10 m"""
    F = Y.floor(o, {**q, "extras": ex})
    for w in WIDE:
        if w not in base:
            base[w] = set(Y.closed(o, q, w - Y.TOL, base.setdefault(0, Y.floor(o, {**q, "extras": []}))))
        c = set(Y.closed(o, q, w - Y.TOL, F))
        if c - base[w]:
            return True
        if not c:
            return False                                   # narrower ways are open as well
    return False


def passages(o, q, ex, say=None, strict=True, judge=None):
    """a plant or coat stand that stands where people walk, or free in the room, gets another place in its room, is replaced by a smaller one, or goes.
    strict: nothing on a lane at all (drawn layouts); otherwise only what narrows a way (option layouts, whose plants were set beside the aisles).
    judge(extras) -> may it stay like this?"""
    if not ex:
        return ex
    box = lambda e: Polygon(L.corners(C.boxes([e]))[0])
    low = [bool(b[6] < .5 and e.get("z", 0) < .3 and e["id"] not in C.NOPAIR) for e, b in zip(ex, C.boxes(ex))]
    base, keep, bad = {}, [], []
    road = Y.routes(o, q)
    lane = unary_union([g.buffer(r) for g, r in road[0]]) if road[0] else Polygon()
    firm = C.firm_of(o, q)
    free = lambda e: lane.intersection(box(e)).area < IN_WAY and firm.distance(box(e)) < .30      # beside the ways, and with something behind it
    if strict:
        for k in sorted((k for k, f in enumerate(low) if f), key=lambda k: float(np.prod(CAT[ex[k]["id"]]["size"][:2]))):
            (keep if free(ex[k]) and not lost(o, q, [ex[j] for j in keep] + [ex[k]], base) else bad).append(k)
    else:
        bad = [k for k, e in enumerate(ex) if firm.distance(box(e)) > C.ALONE]
        while True:                                        # one after the other: often only one of two neighbours has to go
            n = [k for k in range(len(ex)) if k not in bad]
            h = Y.hinder(o, q, [ex[k] for k in n], road)
            if not h:
                break
            bad.append(n[min(h, key=lambda x: x[1])[0]])
        keep = [k for k in range(len(ex)) if k not in bad]
    if not bad:
        return ex
    out = {k: e for k, e in enumerate(ex) if k not in bad}
    now = [ex[k] for k in keep]
    sp = rooms(o, q)
    for S, kind, I, b, g in sp:
        for e, x in zip(out.values(), C.boxes(list(out.values()))):
            if e.get("z", 0) < .3 and e["id"] not in C.NOPAIR and g.buffer(.12).contains(Point(e["p"])):
                hung = x[6] > .5                           # nothing in front of a picture or a screen
                S.block([[*(x[:2] + left(x[4:6]) * (.15 if hung else 0)), x[2], x[3] + (.15 if hung else 0), *x[4:6], 0, 2.0]] if hung else [x], CLEAR if hung else BODY)
    for k in bad:
        e = ex[k]
        S = next((r[0] for r in sp if r[4].buffer(.12).contains(Point(e["p"]))), None)
        new = None
        for id in SMALLER.get(e["id"], [e["id"]]) if S else ():
            g = Group("plant").it(id, 0, 0) if id.startswith("plant") else G.single(id)
            P = S.grid(.12, (0,))(g) if id.startswith("plant") else S.along(("wall", "part"), .1)(g)
            P = P[S.fits(g, P)] if len(P) else P
            if not len(P):
                continue
            ok = np.array([free(item(id, p[:2], math.degrees(math.atan2(p[3], p[2])))) for p in P])
            P = P[ok]
            if not len(P):
                continue
            used = [n["p"] for n in now if n["id"].startswith("plant")]
            c = np.minimum(S.dist(P, ("wall", "part", "pglass")), 2) + np.minimum(S.dist(P, ("glass", "punched")), 3) * .4 + np.where(away(P, used) < 2.2, 3, 0) + np.hypot(*(P[:, :2] - V2(*e["p"])).T) * .12
            c[(away(P, used) < 1.3)] = 1e9                 # no thicket
            wk = S.walk(r=.40)
            acc = [a for a in S.acc if S.reached(wk, [a])]
            for _ in range(24):
                i = int(c.argmin())
                if c[i] > 1e6:
                    break
                if S.reachable(g, P[i], .40, acc):
                    n = item(id, P[i][:2], math.degrees(math.atan2(P[i][3], P[i][2])))
                    n["p"] = [round(v, 3) for v in n["p"]]
                    if not lost(o, q, now + [n], base) and not any(r[0] in C.HARD for r in C.check(o, {**q, "extras": [*out.values(), n]}, "plan")) and (judge is None or judge([*out.values(), n])):
                        new = n
                        break
                c[np.abs(P[:, :2] - P[i, :2]).sum(1) < .28] = 1e9
            if new:
                break
        if new:
            now.append(new)
            out[k] = new
            S.block(C.boxes([new]), BODY)
        if say:
            say(f"  {o.id}: {e['id']} {[round(v, 2) for v in e['p']]} -> {new and new['id']} {new and [round(v, 2) for v in new['p']]}")
    return [out[k] for k in sorted(out)]


def tidy(o, q, kind, rep, shell, say=None):
    """the plants, coat stands and lamps of an option layout -> (layout, report)"""
    n = C.loose_of(q["items"])
    if not n or not C.bad_loose(o, q):
        return q, rep
    rest = {**q, "items": [e for k, e in enumerate(q["items"]) if k not in n]}
    known = {r[:2] for r in rep}
    judge = lambda ex: all(r[:2] in known for r in C.check(o, {**rest, "items": rest["items"] + ex}, kind, shell=shell))
    q2 = {**q, "items": rest["items"] + passages(o, rest, [q["items"][k] for k in n], say, strict=False, judge=judge)}
    soft = lambda r: (sum(x[0] in C.HARD for x in r), len(r))
    if soft(C.check(o, q2, kind, shell=shell)) > soft(rep):
        q2 = q
    while True:                                            # last resort: it goes
        bad = C.bad_loose(o, q2)
        if not bad:
            break
        e = min(bad, key=lambda x: x[2] if "leaves" in x[1] else 1)[0]
        q2 = {**q2, "items": [x for x in q2["items"] if x is not e]}
        if say:
            say(f"  {o.id}: {C.tag(e)} taken away")
    return q2, C.check(o, q2, kind, shell=shell)


def settle(o, q, G, shut=0):
    """a cupboard, a printer ... (G[0], with what stands on it) that had to leave a narrow way looks for another wall in the same room, off the lanes,
    the nearest first -> layout or None"""
    b, P0 = G[0], pose(*G[0]["p"], G[0]["rot"])
    g = G_single(b)
    room = next((r for r in rooms(o, {**q, "extras": []}) if r[4].buffer(.15).contains(Point(b["p"]))), None)
    if room is None:
        return None
    S, lane = room[0], Y.lanes(o, q)
    P = S.along(("wall", "part"), .1)(g)
    P = P[S.fits(g, P)] if len(P) else P
    y = g.items[0]["p"][1]
    for p in P[np.argsort(np.hypot(*(P[:, :2] - P0[:2]).T))][:80]:
        T = lambda u, v: [round(float(p[0] + u * p[2] - v * p[3]), 3), round(float(p[1] + u * p[3] + v * p[2]), 3)]
        turn = math.degrees(math.atan2(p[3], p[2])) - b["rot"]
        new = []
        for e in G:
            d = V2(*e["p"]) - P0[:2]
            new.append({**e, "p": T(d @ P0[2:], y + d @ left(P0[2:])), "rot": round((e["rot"] + turn + 180) % 360 - 180, 1)})
        if lane.intersection(Polygon(L.corners(C.boxes(new[:1]))[0])).area < IN_WAY:
            q2 = {**q, "items": q["items"] + new}
            if len(Y.closed(o, q2)) <= shut:
                return q2
    return None


def G_single(e):
    return G.single(e["id"], w=e["wd"][0] if e.get("wd") else None, clear=FRONT.get(e["id"], .5))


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


def run(level, offices=None, seed=0, write=True, keep=False):
    """keep: no new dressing, only the ways of the present one are put right"""
    O, LV = L.load(level)
    R.Layout.level = LV
    f = M.SRC / f"{level}_extras.json"
    old = json.loads(f.read_text()) if f.exists() else {}
    out = {}
    for o in O:
        q = o.drawn
        if not q or offices and o.id.split("-")[1] not in offices or keep and o.id not in old:
            continue
        if not L.OWN and (q.get("by") == "rules" or not q.get("items")):      # furnished and dressed by drawn.py
            continue
        t = time.process_time()
        ex, gone = clean(o, q, old[o.id]["extras"] if keep else dress(o, q, seed))
        ex = passages(o, q, ex, lambda *a: print(*a, flush=True))
        ex = [{**e, "p": [round(float(v), 3) for v in e["p"]], "rot": round(float(e["rot"] + 180) % 360 - 180, 1)} for e in ex]
        out[o.id] = {"for": M.fingerprint(q), "extras": ex}
        print(f"{o.id}: {len(ex)} extras ({gone} dropped) {time.process_time() - t:.1f}s", flush=True)
    C.save()
    if write:
        old = json.loads(f.read_text()) if f.exists() and (offices or keep) else {}
        old.update(out)
        M.write(f, M.dumps({o.id: old[o.id] for o in O if o.id in old}))
        M.merge(level, dress=False)
    return out


if __name__ == "__main__":
    a = sys.argv[1:]
    of = a[a.index("--office") + 1].split(",") if "--office" in a else None
    for v in L.asked(a, ["L04", "L02", "L03", "L05", "L06"]):
        run(v, of, int(a[a.index("--seed") + 1]) if "--seed" in a else 0, keep="--ways" in a)
