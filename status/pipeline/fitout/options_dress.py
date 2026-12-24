#!/usr/bin/env python3
"""options_dress - what stands on the desks.  Every place gets its own set: the screens differ from neighbour to neighbour, mugs, books, lamps and plants
come and go, some desks are free and each group of desks has a plant or two.  The furniture itself is not touched, so the desks can be dressed anew without
planning the offices again.

    desks(items, seed, kind) -> items             called by options.py for every new layout and by options_extras.py for the drawn ones
    python3 options_dress.py [L04 ...] [--seed 0]  dresses the desks of all layouts in data/layouts.d again, checks them and merges

Positions are given on the desk: x to the right, y away from the user, origin in the middle of the top."""
import json, math, sys

import numpy as np

from options_lib import CAT, V2, pose

TOPS = ("desk_bench", "desk_sitstand")
THINGS = ("pc_monitor", "pc_monitor_b", "pc_dual", "laptop", "desk_clutter_a", "desk_clutter_b", "desk_lamp", "books_stack", "plant_pothos", "vase_branch")
#        set: kind of screen;  share of the places in an office, in a clinic
SETS = {"report": ("a", .23, .34), "board": ("b", .23, .18), "dual": ("d", .19, .30), "laptop": ("l", .12, .0), "dock": (None, .13, .18), "free": (None, .10, .0)}


def _on(q, x, y):
    return [float(q[0] + x * q[2] - y * q[3]), float(q[1] + x * q[3] + y * q[2])]


def place(d, w, rear, kind, screen, clutter, green, rng):
    """the things of one desk -> items; w = width of the top, rear = how far things may go to the rear edge, green = with a plant"""
    q, z, out, half = pose(*d["p"], d["rot"]), CAT[d["id"]]["size"][2], [], w / 2
    side = 1 if rng.random() < .5 else -1

    def it(id, x, y, r=0):
        out.append({"id": str(id), "p": _on(q, x, y), "rot": float(d["rot"] + r) % 360, "z": z})
    s = -side * .07 if green else rng.uniform(-.07, .07) if w > 1.45 else rng.uniform(-.03, .03)
    if kind == "dual":
        it("pc_dual", 0 if w < 1.5 else rng.uniform(-.06, .06), rear - .27, rng.uniform(-1.5, 1.5))
    elif kind in ("report", "board"):
        r, y = rng.uniform(-3, 3), rear - .34 + rng.uniform(-.02, .02)
        it("pc_monitor" if screen == "a" else "pc_monitor_b", s, y, r)
        if clutter:                                    # the sets leave room for screen and keyboard: they move together
            it("desk_clutter_" + clutter, s, y, r)
    elif kind == "laptop":
        it("laptop", s, -.07 + rng.uniform(-.03, .05), rng.uniform(-14, 14))
        if clutter:
            it("desk_clutter_" + clutter, s, rear - .29 + rng.uniform(-.05, .02), rng.uniform(-3, 3))
    elif kind == "dock":                               # laptop beside the screen
        it("pc_monitor" if screen == "a" else "pc_monitor_b", side * (.17 if w > 1.5 else .15), rear - .34, -side * rng.uniform(2, 6))
        it("laptop", -side * (half - .27), rear - .37, side * rng.uniform(14, 24))
    if green and kind != "dual" and kind != "dock" and not clutter:
        it("plant_pothos", side * (half - .235), rear - .235, rng.uniform(0, 360))
    elif not clutter and kind in ("report", "board", "laptop", "free"):
        u = rng.random()
        if u < .30:
            it("desk_lamp", side * (half - .12), rear - .26, -side * rng.uniform(0, 18))
        elif u < .60:
            it("books_stack", side * (half - .20), rear - rng.uniform(.18, .34), rng.uniform(-30, 30))
    return out


def desks(items, seed=0, kind="open"):
    I = [dict(i) for i in items]
    D = [i for i in I if i["id"] in TOPS]
    if not D:
        return I
    P = np.array([pose(*d["p"], d["rot"]) for d in D])
    S = np.array([(d.get("wd") or CAT[d["id"]]["size"])[:2] for d in D], float)
    keep = []
    for i in I:                                        # the old things go
        if i["id"] in THINGS and .7 < i.get("z", 0) < .8:
            v = V2(*i["p"]) - P[:, :2]
            x, y = np.abs(v[:, 0] * P[:, 2] + v[:, 1] * P[:, 3]), np.abs(v[:, 1] * P[:, 2] - v[:, 0] * P[:, 3])
            if ((x < S[:, 0] / 2 + .02) & (y < S[:, 1] / 2 + .02)).any():
                continue
        keep.append(i)
    dividers = np.array([i["p"] for i in keep if i["id"] == "desk_divider"]).reshape(-1, 2)
    ways = np.round(P[:, 2] * 3) * 1000 + np.round(P[:, 0] * P[:, 2] + P[:, 1] * P[:, 3], 1) * 10
    names, medical = list(SETS), kind in ("clinic", "plan")
    share = np.array([SETS[n][2 if medical else 1] for n in names])
    dist = np.hypot(P[:, None, 0] - P[None, :, 0], P[:, None, 1] - P[None, :, 1])
    done, free = {}, 0
    for k in np.lexsort((P[:, 1], ways)):
        rng = np.random.default_rng([seed, int(abs(P[k, 0]) * 100), int(abs(P[k, 1]) * 100), 5])
        near = [j for j in done if dist[j, k] < 2.0]
        beside = [j for j in near if P[j, 2:] @ P[k, 2:] > .9]
        p = share.copy()
        for j in near:                                 # never the same picture beside each other, seldom opposite
            for q, n in enumerate(names):
                if done[j][0] == n or SETS[n][0] and SETS[n][0] == done[j][1]:
                    p[q] *= .04 if j in beside else .4
        if free >= .14 * len(D) or any(done[j][0] == "free" for j in near):
            p[names.index("free")] = 0
        name = names[int(rng.choice(len(names), p=p / p.sum()))]
        free += name == "free"
        screen = SETS[name][0]
        if name == "dock":
            t = [done[j][1] for j in beside]
            screen = "a" if (t.count("a"), rng.random()) < (t.count("b"), .5) else "b"
        c = {"a": .37, "b": .35, "": .28}
        for j in near:
            c[done[j][2] or ""] *= .4
        clutter = str(rng.choice(list(c), p=np.array(list(c.values())) / sum(c.values()))) or None
        done[k] = [name, screen, clutter if name in ("report", "board", "laptop") else None, rng, False]
    left = set(done)
    while left:                                        # a plant or two for each group of desks
        g, todo = set(), [left.pop()]
        while todo:
            k = todo.pop()
            g.add(k)
            m = [j for j in left if dist[j, k] < 2.4]
            left -= set(m)
            todo += m
        rng = np.random.default_rng([seed, len(g), min(g), 9])
        c = sorted((k for k in g if done[k][0] in ("report", "board", "laptop", "free")), key=lambda k: (done[k][2] is not None, rng.random()))
        for k in c[:0 if len(g) < 3 and rng.random() < .6 else 1 if len(g) < 7 else 2]:
            done[k][2], done[k][4] = None, True
    for k, (name, screen, clutter, rng, green) in done.items():
        back = .05 if len(dividers) and np.hypot(*(dividers - P[k, :2]).T).min() < S[k, 1] / 2 + .1 else 0
        keep += place(D[k], S[k, 0], S[k, 1] / 2 - back, name, screen, clutter, green, rng)
    return keep


def main(a):
    import options as X
    import options_check as C
    import options_lib as L
    import options_merge as M
    seed = int(a[a.index("--seed") + 1]) if "--seed" in a else 0
    for v in [x for x in a if x in X.LEVELS] or X.LEVELS:
        O, LV = L.load(v)
        sh, bad, n = C.shell_of(LV), 0, 0
        for kind in X.KINDS[:-1] + ["plan"]:
            f = M.SRC / f"{v}_{kind}.json"
            Y = json.loads(f.read_text()) if f.exists() else {}
            for o in O:
                q = Y.get(o.id)
                if not q:
                    continue
                for s in range(seed, seed + 4):        # another try if something touches
                    e = {**q, "items": [X.item(i) for i in desks(q["items"], s, kind)]}
                    if not any(r[0] in C.HARD for r in C.check(o, e, "own" if kind == "plan" else kind, shell=sh)):
                        Y[o.id], n = e, n + 1
                        break
                else:
                    bad += 1
                    print("not dressed", o.id, kind, flush=True)
            if Y:
                M.write(f, M.dumps(Y))
        C.save()
        M.merge(v)
        print(v, "dressed", n, "not", bad, flush=True)


if __name__ == "__main__":
    main(sys.argv[1:])
