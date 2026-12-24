#!/usr/bin/env python3
"""options_ways - the way from the entrance to every door of a layout: how wide is it, and where is its narrowest point?

    python3 options_ways.py [L04 ...] [--office 01,07] [--layout open,exec] [--fix]

Lists every door that is reached through less than 0.90 m (raster 2 cm).  --fix moves the furniture beside the narrow point by up to 14 cm (a desk with
its chairs and screens as one piece, a lounge with its rug) or, if that does not help, takes away a plant or a cupboard there; a change is kept when the
checker finds nothing new.  It works on the sources data/layouts.d and merges them; options.py does the same with every new layout."""
import json, math, sys

import cv2
import numpy as np
from shapely.geometry import Point, Polygon
from shapely.ops import nearest_points
from skimage.graph import route_through_array

import options_check as C
import options_lib as L
import options_merge as M
from options_lib import V2, corners, pose, unit

RES, WIDTH, TOL = .02, .90, .02           # raster; what a way needs; what the raster takes off
HUNG = ("wall_art", "gallery", "whiteboard", "tv", "screen_wall", "acoustic", "clock", "sign", "slat", "scanner", "xray", "basin")       # stays where it is
KITCHEN = ("kitchen", "fridge", "water_bar", "dish")
ROW = KITCHEN + ("cabinet", "shelf_wall", "credenza", "lockers", "med_cabinet", "bench", "waiting", "printer", "phone_booth")               # moves along its wall
LOOSE = ("plant", "floor_lamp", "coat_stand", "side_table", "pouf", "waste", "cabinet", "credenza", "shelf_wall", "lockers", "armchair", "printer")


def targets(o, q):
    out = [(d["id"], V2(*d["c"]) - unit(V2(*d["open_to"]) - V2(*d["hinge"])) * .62) for d in q["doors"]]
    return out + [(d.id, d.c + d.n * .62) for d in o.doors if d.id != o.main.id and d.role != "terrace"]


def ways(o, q, res=RES, places=True):
    """[(door, width of the best way in m, its narrowest point)]"""
    I = q["items"] + q.get("extras", [])
    d, org = C.raster(o, q, I, C.boxes(I), res)
    lab = {}

    def labels(k):
        if k not in lab:
            lab[k] = cv2.connectedComponents((d >= k * .01).astype(np.uint8))[1]
        return lab[k]

    def near(p, k, r=.33):
        i, j, n = int((p[1] - org[1]) / res), int((p[0] - org[0]) / res), int(r / res)
        a, b = max(0, i - n), max(0, j - n)
        v, w = labels(k)[a:i + n + 1, b:j + n + 1], d[a:i + n + 1, b:j + n + 1]
        return {int(x): tuple(np.array(np.unravel_index(np.where(v == x, w, 0).argmax(), v.shape)) + (a, b)) for x in np.unique(v[v > 0])}
    m, out = o.main.c + o.main.n * .6, []
    for id, p in targets(o, q):
        k = next((k for k in range(60, 19, -1) if near(m, k, .38).keys() & near(p, k).keys()), 0)
        at = None
        if places and 0 < 2 * k * .01 < WIDTH - TOL:
            A, B = near(m, k, .38), near(p, k)
            c = min(A.keys() & B.keys())
            r, _ = route_through_array(np.where(d >= k * .01, 1 / np.maximum(d, .01) ** 2, -1), A[c], B[c], fully_connected=True)
            i, j = min(r, key=lambda x: d[tuple(x)])
            at = (round(float(org[0] + (j + .5) * res), 2), round(float(org[1] + (i + .5) * res), 2))
        out.append((id, round(2 * k * .01, 2), at))
    return out


def clusters(I):
    """furniture that belongs together -> lists of indices"""
    b = C.boxes(I)
    b[:, 6:] = 0, 1
    b[:, 2:4] += .012
    T = C.overlaps(b, b, 0)
    fix = [e["id"].startswith(HUNG) for e in I]
    row = [e["id"].startswith(ROW) for e in I]
    kit = [e["id"].startswith(KITCHEN) for e in I]
    up = [e.get("z", 0) > .3 for e in I]
    comp = list(range(len(I)))

    def root(k):
        while comp[k] != k:
            k = comp[k]
        return k
    for i, j in zip(*np.nonzero(np.triu(T, 1))):
        if not (fix[i] or fix[j]) and (kit[i] and kit[j] or not (row[i] and not up[j]) and not (row[j] and not up[i])):
            comp[root(j)] = root(i)
    out = {}
    for k in range(len(I)):
        if not fix[k]:
            out.setdefault(root(k), []).append(k)
    return list(out.values()), b


def widen(o, q, kind, rep, shell, say=None):
    """moves what stands beside a narrow way -> (layout, report)"""
    soft = lambda r: (sum(x[0] in C.HARD for x in r), len(r))
    short = lambda w: sum(max(0, WIDTH - TOL - x[1]) for x in w)
    for _ in range(4):
        W = ways(o, q)
        need = short(W)
        if need < 1e-6:
            break
        P = min((x for x in W if x[2]), key=lambda x: x[1], default=None)
        if P is None:
            break
        P = V2(*P[2])
        G, b = clusters(q["items"])
        opt = []
        for g in G:
            a = min((Polygon(x) for x in corners(b[g])), key=lambda s: s.distance(Point(P)))
            h = a.distance(Point(P))
            if h > .62:
                continue
            u = unit(V2(*(nearest_points(a, Point(P))[0] if h > .01 else a.centroid).coords[0]) - P)
            I0 = q["items"][g[0]]
            wall = q["items"][min(g, key=lambda k: q["items"][k].get("z", 0))]["id"].startswith(ROW)
            dirs = [V2(*pose(0, 0, I0["rot"])[2:4])] if wall else [V2(math.cos(t), math.sin(t)) for t in (math.radians(45 * i) for i in range(8))]
            for v in dirs:
                v = v if v @ u > 0 else -v
                if v @ u > .3:
                    opt += [(s / (v @ u), g, v * s) for s in (.04, .07, .10, .14)]
            if len(g) < 7 and all(q["items"][k]["id"].startswith(LOOSE) or q["items"][k].get("z", 0) > .3 for k in g):
                opt.append((.5 + .1 * len(g), g, None))
        best = None
        for cost, g, v in sorted(opt, key=lambda e: e[0]):
            J = [e if k not in g else {**e, "p": [round(e["p"][0] + v[0], 3), round(e["p"][1] + v[1], 3)]} for k, e in enumerate(q["items"]) if v is not None or k not in g]
            q2 = {**q, "items": J}
            n2 = short(ways(o, q2, places=False))
            if n2 > need - .015 or best and n2 > best[0] - .01:
                continue
            r2 = C.check(o, q2, kind, shell=shell)
            if soft(r2) > soft(rep):
                continue
            best = (n2, q2, r2, cost, [q["items"][k]["id"] for k in g][:3], v)
            if n2 < 1e-6:
                break
        if best is None:
            break
        _, q, rep, _, ids, v = best
        if say:
            say(f"  {o.id} {kind}: {'moved' if v is not None else 'took away'} {', '.join(ids)} {'' if v is None else v.round(2)} -> {best[0]:.2f} m missing")
    return q, rep


def main(argv):
    opt = {a: argv[i + 1].split(",") for i, a in enumerate(argv[:-1]) if a in ("--office", "--layout")}
    fix, n = "--fix" in argv, 0
    for v in [a for a in argv if len(a) == 3 and a[0] == "L"] or ["L01", "L02", "L03", "L04", "L05", "L06"]:
        O, LV = L.load(v)
        sh = C.shell_of(LV)
        for k in (["plan"] if v == "L01" else []) + ["open", "exec", "clinic", "studio"]:
            f = M.SRC / f"{v}_{k}.json"
            S, new = json.loads(f.read_text()), {}
            for o in O:
                q = S.get(o.id)
                if not q or opt.get("--office") and o.id.split("-")[1] not in opt["--office"] or opt.get("--layout") and k not in opt["--layout"]:
                    continue
                W = [w for w in ways(o, q) if w[1] < WIDTH - TOL]
                if not W:
                    continue
                print(f"{o.id} {k:7s}", ", ".join(f"{a.replace(o.id + '-' + k + '-', '')} {w:.2f} at {p}" for a, w, p in W), flush=True)
                if fix:
                    ck = "own" if k == "plan" else k
                    q2, _ = widen(o, q, ck, C.check(o, q, ck, shell=sh), sh, lambda *a: print(*a, flush=True))
                    if q2 is not q:
                        new[o.id] = q2
                n += 1
            if new:                                            # read again: somebody may have written meanwhile
                M.write(f, M.dumps({**json.loads(f.read_text()), **new}))
        C.save()
        if fix:
            M.merge(v)
        print(v, n, "layouts so far with a way under 0.90 m", flush=True)


if __name__ == "__main__":
    main(sys.argv[1:])
