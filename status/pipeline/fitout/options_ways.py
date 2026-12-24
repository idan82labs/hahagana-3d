#!/usr/bin/env python3
"""options_ways - the way from the entrance to every door of a layout: how wide is it, and where is its narrowest point?

    python3 options_ways.py [L04 ...] [--office 01,07] [--layout open,exec] [--fix]

Lists every plant, coat stand and lamp that narrows a way or stands free in the room, every door that a circle of 0.90 m cannot reach on the free floor
(exact outlines, 2 mm tolerance; a raster only finds the narrowest point), and the drawn layouts "plan" in which the extras, not the drawing, are the
reason.  --fix gives the loose things another place in their room (options_extras.tidy) and moves the furniture beside a narrow point by up to 14 cm, a
cupboard along its wall by up to 30 cm (a desk with its chairs and screens as one piece, a lounge with its rug); if that does not help, a cupboard there
becomes shorter, or a plant or a cupboard is taken away (a cupboard or printer gets another wall if there is one).  A change is kept when the checker finds nothing new.  It works
on the sources data/layouts.d and merges them; options.py does the same with every new layout."""
import json, math, sys

import cv2
import numpy as np
from shapely.geometry import LineString, Point, Polygon
from shapely.ops import nearest_points, unary_union
from skimage.graph import MCP_Geometric, route_through_array

import options_check as C
import options_lib as L
import options_merge as M
from options_lib import V2, corners, pose, unit

RES, WIDTH, TOL = .02, .90, .002          # raster; what a way needs; tolerance of the exact test
HUNG = ("wall_art", "gallery", "whiteboard", "tv", "screen_wall", "acoustic", "clock", "sign", "slat", "scanner", "xray", "basin")       # stays where it is
KITCHEN = ("kitchen", "fridge", "water_bar", "dish")
ROW = KITCHEN + ("cabinet", "shelf_wall", "credenza", "lockers", "med_cabinet", "bench", "waiting", "printer", "phone_booth")               # moves along its wall
LOOSE = ("plant", "floor_lamp", "coat_stand", "side_table", "pouf", "waste", "cabinet", "credenza", "shelf_wall", "lockers", "armchair", "printer", "fridge")       # a fridge that stands alone


def targets(o, q):
    out = [(d["id"], V2(*d["c"]) - unit(V2(*d["open_to"]) - V2(*d["hinge"])) * .62) for d in q["doors"]]
    return out + [(d.id, d.c + d.n * .62) for d in o.doors if d.id != o.main.id and d.role != "terrace"]


def floor(o, q):
    """the floor a person can walk on (exact outlines; doors of partitions are closed)"""
    I = q["items"] + q.get("extras", [])
    b = C.boxes(I)
    K = corners(b)
    G = [Polygon(K[k]) for k, e in enumerate(I) if b[k][6] < 1.9 and b[k][7] > .03 and e.get("z", 0) < .3 and e["id"] not in C.NOPAIR]
    G += [L.pt.wall_poly(w) for w in q["walls"]]
    if o.solids or o.fixtures:
        G += [Polygon(c) for c in corners(np.array(o.solids + o.fixtures, float).reshape(-1, 8))]
    return o.P.difference(unary_union(G)) if G else o.P


def closed(o, q, width=WIDTH - TOL, F=None):
    """doors that a circle of this width cannot reach from the entrance"""
    F = (floor(o, q) if F is None else F).buffer(-width / 2, quad_segs=16)
    S = [g for g in getattr(F, "geoms", [F]) if not g.is_empty]
    m = Point(o.main.c + o.main.n * .6)
    A = [g for g in S if g.distance(m) < .38]
    return [id for id, p in targets(o, q) if not any(g.distance(Point(p)) < .33 for g in A)]


def routes(o, q, res=.04, door=.55, seat=.38):
    """where people walk: from the entrance to every door (also those of the building and to the terrace) and to every desk chair, through the doors of
    the partitions -> ([(line, half the width it needs)], free floor).  q without the loose things that are to be judged"""
    F = floor(o, {**q, "walls": [], "extras": []})
    W = {w["id"]: w for w in q["walls"]}
    hole, aim = [], []
    for d in q["doors"]:
        w = W[d["wall"]]
        u, c = unit(V2(*w["b"]) - V2(*w["a"])), V2(*d["c"])
        n = V2(-u[1], u[0])
        k, t = u * d["w"] / 2, n * (w["t"] / 2 + .02)
        hole.append(Polygon([c - k - t, c + k - t, c + k + t, c - k + t]))
        aim += [(c + n * s * .60, door) for s in (-1, 1)]
    aim += [(d.c + d.n * .5, door) for d in o.doors if d.id != o.main.id]
    for e in q["items"]:
        if e["id"] == "chair_task":
            c, s = pose(0, 0, e["rot"])[2:4]
            aim.append((V2(*e["p"]) - V2(-s, c) * .55, seat))
    if q["walls"]:
        F = F.difference(unary_union([L.pt.wall_poly(w) for w in q["walls"]]).difference(unary_union(hole)))
    x0, y0, x1, y1 = o.P.bounds
    org = V2(x0 - .2, y0 - .2)
    m = np.zeros((int((y1 - y0 + .4) / res) + 1, int((x1 - x0 + .4) / res) + 1), np.uint8)
    px = lambda c: np.round(((np.asarray(c, float)[:, :2] - org) / res - .5) * 16).astype(np.int32)
    for g in getattr(F, "geoms", [F]):
        if g.geom_type == "Polygon" and not g.is_empty:
            one = np.zeros_like(m)
            cv2.fillPoly(one, [px(g.exterior.coords)], 1, shift=4)
            for h in g.interiors:
                cv2.fillPoly(one, [px(h.coords)], 0, shift=4)
            m |= one
    d = cv2.distanceTransform(m, cv2.DIST_L2, 5) * res

    def cell(p, r=.35):
        i, j, n = int((p[1] - org[1]) / res), int((p[0] - org[0]) / res), int(r / res)
        a, b = max(0, i - n), max(0, j - n)
        v = d[a:i + n + 1, b:j + n + 1]
        return tuple(np.array(np.unravel_index(v.argmax(), v.shape)) + (a, b)) if v.size and v.max() > .22 else None
    s = cell(o.main.c + o.main.n * .6)
    if s is None:
        return [], F
    G = MCP_Geometric(np.where(d >= .22, 1 + 5 * np.maximum(0, .80 - d) / .80, -1))
    far, _ = G.find_costs([s])
    out = []
    for p, r in aim:
        c = cell(p, .30 if r == door else .22)
        if c is not None and np.isfinite(far[c]):
            T = np.array(G.traceback(c), float)
            T = org + (np.vstack([T[:-1:3], T[-1:]])[:, ::-1] + .5) * res
            out.append((LineString(T if len(T) > 1 else [T[0], T[0] + .001]), r))
    return out, F


def lanes(o, q):
    """the floor these ways need -> polygon"""
    R, _ = routes(o, q)
    return unary_union([g.buffer(r) for g, r in R]) if R else Polygon()


def hinder(o, q, loose, R=None):
    """[(number in loose, what is left in m)]: things beside which a way becomes narrower than it needs to be, although it would be wider without them"""
    if not loose:
        return []
    R, F = R or routes(o, q)
    B = [Polygon(c) for c in corners(C.boxes(loose))]
    G, out = F.difference(unary_union(B)), []

    def through(S, a, b, w):
        E = S.buffer(-w / 2 + TOL, quad_segs=12)
        return any(g.distance(a) < .30 and g.distance(b) < .30 for g in getattr(E, "geoms", [E]) if not g.is_empty)
    for k, g in enumerate(B):
        left, seen = 9., []
        for line, r in sorted(R, key=lambda x: -x[1]):
            if line.distance(g) > r - .005:
                continue
            c = line.intersection(g.buffer(r + .02))
            s = [line.project(Point(p)) for h in getattr(c, "geoms", [c]) for p in h.coords] or [line.project(g.centroid)]
            a, b = line.interpolate(max(0, min(s) - .45)), line.interpolate(min(line.length, max(s) + .45))
            if any(r <= r2 and a.distance(a2) + b.distance(b2) < .25 for a2, b2, r2 in seen):
                continue                                   # the same stretch as before
            seen.append((a, b, r))
            win = g.centroid.buffer(2.4)
            S0, S1 = F.intersection(win), G.intersection(win)
            for w in [x for x in (1.10, 1.00, .90, .76, .60) if x <= 2 * r + .001]:
                if through(S1, a, b, w):
                    break
                if through(S0, a, b, w):
                    left = min(left, next((x for x in (1.00, .90, .76, .60, .45) if x < w and through(S1, a, b, x)), 0))
                    break
        if left < 9:
            out.append((k, left))
    return out


def ways(o, q, ids=(), res=RES):
    """[(door, width of the best way in m on the raster, its narrowest point)] for these doors"""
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
        if id not in ids:
            continue
        k = next((k for k in range(60, 19, -1) if near(m, k, .38).keys() & near(p, k).keys()), 0)
        at = None
        if k:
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
    row = [e["id"].startswith(ROW) and e.get("z", 0) <= .3 for e in I]          # what stands on a cupboard belongs to it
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


def shorter(I, g, cut, P):
    """the cupboard among the pieces g becomes shorter at the end next to P; what stands on it moves with it -> items or None"""
    k = min(g, key=lambda k: I[k].get("z", 0))
    e = I[k]
    size = L.CAT[e["id"]]
    w, d = e.get("wd") or size["size"][:2]
    if size.get("stretch") != "w" or w - cut < .8 * size["size"][0]:
        return None
    v = V2(*pose(0, 0, e["rot"])[2:4])
    c = V2(*e["p"])
    s = -1 if (P - c) @ v > 0 else 1
    J = list(I)
    for j in g:
        x = (V2(*I[j]["p"]) - c) @ v
        r = L.CAT[I[j]["id"]]["size"][0] / 2 + .01
        new = s * cut / 2 if j == k else max(x, -w / 2 + cut + r) if s > 0 else min(x, w / 2 - cut - r)       # only what would stand over the end moves
        J[j] = {**I[j], "p": [round(float(a), 3) for a in V2(*I[j]["p"]) + v * (new - (0 if j == k else x))]}
    J[k]["wd"] = [round(w - cut, 3), d]
    return J


def widen(o, q, kind, rep, shell, say=None):
    """moves what stands beside a narrow way -> (layout, report)"""
    soft = lambda r: (sum(x[0] in C.HARD for x in r), len(r))
    for _ in range(5):
        shut = closed(o, q)
        need = len(shut)
        if not need:
            break
        P = min((x for x in ways(o, q, shut) if x[2]), key=lambda x: x[1], default=None)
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
            if wall:                                           # along its wall, also past a corner
                v = V2(*pose(0, 0, I0["rot"])[2:4])
                opt += [(s * 1.5, g, v * s * f) for s in (.03, .07, .10, .14, .20, .30) for f in (1, -1)]
            dirs = [] if wall else [V2(math.cos(t), math.sin(t)) for t in (math.radians(45 * i) for i in range(8))]
            for v in dirs:
                v = v if v @ u > 0 else -v
                if v @ u > .3:
                    opt += [(s / (v @ u), g, v * s) for s in (.015, .03, .05, .07, .10, .14)]
            if wall:
                opt += [(.2 + s, g, s) for s in (.2, .4)]
            if len(g) < 7 and all(q["items"][k]["id"].startswith(LOOSE) or q["items"][k].get("z", 0) > .3 for k in g):
                opt.append((.7 + .1 * len(g), g, None))
        best = None
        for cost, g, v in sorted(opt, key=lambda e: e[0]):
            if isinstance(v, float):
                J = shorter(q["items"], g, v, P)
                if J is None:
                    continue
            else:
                J = [e if k not in g else {**e, "p": [round(e["p"][0] + v[0], 3), round(e["p"][1] + v[1], 3)]} for k, e in enumerate(q["items"]) if v is not None or k not in g]
            q2 = {**q, "items": J}
            n2 = len(closed(o, q2))
            if n2 >= (best[0] if best else need):
                continue
            r2 = C.check(o, q2, kind, shell=shell)
            if soft(r2) > soft(rep):
                continue
            best = (n2, q2, r2, cost, [q["items"][k]["id"] for k in g][:3], v)
            if not n2:
                break
        if best is None:
            break
        if best[5] is None:                                    # taken away: is there another wall for it?
            from options_extras import settle
            g = [e for e in q["items"] if e not in best[1]["items"]]
            g.sort(key=lambda e: e.get("z", 0))
            q3 = settle(o, best[1], g, best[0]) if g and not g[0]["id"].startswith(("plant", "floor_lamp", "coat_stand", "armchair", "pouf", "waste", "side_table")) else None
            if q3:
                r3 = C.check(o, q3, kind, shell=shell)
                if soft(r3) <= soft(rep):
                    best = (best[0], q3, r3, best[3], best[4], best[5])
                    if say:
                        say(f"  {o.id} {kind}: {g[0]['id']} found another wall")
        _, q, rep, _, ids, v = best
        if say:
            say(f"  {o.id} {kind}: {'took away' if v is None else 'shortened' if isinstance(v, float) else 'moved'} {', '.join(ids)} {'' if v is None else np.round(v, 3)} -> {best[0]} doors left")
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
                W, H = ways(o, q, closed(o, q)), [t for w, t, _ in C.in_ways(o, q, False) if not t.startswith("door")]
                if not W and not H:
                    continue
                print(f"{o.id} {k:7s}", ", ".join([f"{a.replace(o.id + '-' + k + '-', '')} {w:.2f} at {p}" for a, w, p in W] + H), flush=True)
                if fix:
                    from options_extras import tidy
                    ck, tell = "own" if k == "plan" else k, lambda *a: print(*a, flush=True)
                    q2, r = tidy(o, q, ck, C.check(o, q, ck, shell=sh), sh, tell)
                    q2, r = widen(o, q2, ck, r, sh, tell)
                    left = C.in_ways(o, q2, False)
                    if left:
                        q2, r = tidy(o, q2, ck, r, sh, tell)
                        print("  left:", [t for _, t, _ in C.in_ways(o, q2, False)], flush=True)
                    if q2 is not q:
                        new[o.id] = q2
                n += 1
            if new:                                            # read again: somebody may have written meanwhile
                M.write(f, M.dumps({**json.loads(f.read_text()), **new}))
        if v != "L01" and (not opt.get("--layout") or "plan" in opt["--layout"]):       # the drawing stays, but the extras must not narrow it
            D = json.loads((M.DATA / f"layouts/{v}.json").read_text())
            for o in O:
                q = D[o.id]["plan"]
                if not opt.get("--office") or o.id.split("-")[1] in opt["--office"]:
                    W = set(closed(o, q)) - set(closed(o, {**q, "extras": []}))
                    if W:
                        print(f"{o.id} plan    narrowed by the extras:", ", ".join(f"{a} {w:.2f} at {p}" for a, w, p in ways(o, q, W)), flush=True)
                        n += 1
        C.save()
        if fix:
            M.merge(v)
        print(v, n, "layouts so far with a way under 0.90 m", flush=True)


if __name__ == "__main__":
    main(sys.argv[1:])
