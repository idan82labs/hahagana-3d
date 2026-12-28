#!/usr/bin/env python3
"""options_check - collisions and clearances of the office options, all offices x layouts.

    python3 options_check.py [L04 ...] [--office 01,07] [--layout open,exec] [--src]        --src: read data/layouts.d instead of the merged file

hard (the run ends with 1)
  pair      two models overlap by more than 6 mm at the same height.  Boxes decide first; where boxes touch, the real models are compared, cut into
            slices of 25 mm (pipeline/plan/L05_check.py), so a chair may stand under a table but not in its legs
  wall      a model reaches into a wall, a partition, a column, a fixture of the shell or out of the office
  swing     something stands in the way of a door leaf (partition doors, doors of the building, facade doors) or directly in front of a door, a partition
            stands in front of a door of the building
  facade    a partition meets the glass between two mullions or in a window; a partition or door is broken (door outside its wall, partition in the air)
  way       a plant, a coat stand or a lamp narrows a way: from the entrance to every door (1.10 m) and to every desk (0.76 m), or stands free in the room
            with nothing behind it; a door is reached through less than 0.90 m (exact outlines, options_ways.py)
soft (listed)
  reach     a door, a desk, a cabinet ... that cannot be reached by a passage of 0.90 m (inside rooms 0.76 m)
  chair     less than 0.75 m behind the back of a chair pulled up to a desk or table
  width     an occupied room less than 2.50 m wide (2.62 m = two facade modules between partitions)
  glass     something taller than 1.25 m close to the glass, or anything that touches the facade
For the drawn layout "plan" only the additional "extras" are judged."""
import json, math, os, pickle, sys
from collections import Counter

import cv2
import numpy as np
from shapely.geometry import Point, Polygon
from shapely.ops import unary_union

import options_lib as L
from options_lib import DATA, RES, V2, WORK, corners, extent, left, place_boxes, pose, pt, seg_box, unit
import L05_check as X  # noqa: E402  (slices of the real models)
from plain import slicer  # noqa: E402
slicer(X)

TOL = .006
_F = WORK / "pairs.pkl"
_VER = 4
_new, _date = 0, {}


def date(id):
    """a model that was exported again is compared again"""
    if id not in _date:
        _date[id] = (DATA.parent / f"assets/furniture/{id}.glb").stat().st_mtime_ns
    return _date[id]


def load():
    M = pickle.loads(_F.read_bytes()) if _F.exists() else {}
    return {k: v for k, v in M.items() if k[0] == _VER}


_mem = load()
NOPAIR = {"rug_rect", "rug_round"}
SEAT = .014                                           # the splash back stands on the upstand of the counter: both share one slice, not one place


def save():
    global _new
    if _new:
        old = load()
        t = _F.with_suffix(f".{os.getpid()}")
        t.write_bytes(pickle.dumps({**old, **_mem}))
        os.replace(t, _F)
        _new = 0


def boxes(I):
    out = np.zeros((len(I), 8))
    for k, e in enumerate(I):
        x0, y0, z0, x1, y1, z1 = extent(e["id"], e.get("wd"), e.get("s", 1.))
        z = e.get("z", 0)
        out[k] = place_boxes(pose(*e["p"], e.get("rot", 0)), [(x0 + x1) / 2, (y0 + y1) / 2, (x1 - x0) / 2, (y1 - y0) / 2, 1, 0, z0 + z, z1 + z])
    return out


def overlaps(a, b, eps):
    """(n,8) x (k,8) -> (n,k) boxes overlapping by more than eps"""
    if not len(a) or not len(b):
        return np.zeros((len(a), len(b)), bool)
    d = b[None, :, :2] - a[:, None, :2]
    c, s = np.abs(a[:, None, 4] * b[None, :, 4] + a[:, None, 5] * b[None, :, 5]), np.abs(a[:, None, 4] * b[None, :, 5] - a[:, None, 5] * b[None, :, 4])
    w, q = a[:, None], b[None]
    return (np.abs(d[..., 0] * w[..., 4] + d[..., 1] * w[..., 5]) < w[..., 2] + q[..., 2] * c + q[..., 3] * s - eps) & \
           (np.abs(d[..., 1] * w[..., 4] - d[..., 0] * w[..., 5]) < w[..., 3] + q[..., 2] * s + q[..., 3] * c - eps) & \
           (np.abs(d[..., 0] * q[..., 4] + d[..., 1] * q[..., 5]) < q[..., 2] + w[..., 2] * c + w[..., 3] * s - eps) & \
           (np.abs(d[..., 1] * q[..., 4] - d[..., 0] * q[..., 5]) < q[..., 3] + w[..., 2] * s + w[..., 3] * c - eps) & \
           (w[..., 6] < q[..., 7] - eps) & (q[..., 6] < w[..., 7] - eps)


def real(a, b):
    """overlap (m) of two placed models at the same height"""
    global _new
    ra = a.get("rot", 0)
    c, s = math.cos(math.radians(-ra)), math.sin(math.radians(-ra))
    dx, dy = b["p"][0] - a["p"][0], b["p"][1] - a["p"][1]
    rel = (round(dx * c - dy * s, 3) + 0., round(dx * s + dy * c, 3) + 0., round((b.get("rot", 0) - ra) % 360, 1) % 360, round(b.get("z", 0) - a.get("z", 0), 3))
    key = (_VER, date(a["id"]), date(b["id"]), a["id"], *map(lambda v: round(v, 3), a.get("wd") or ()), a.get("s", 1), "|", b["id"], *map(lambda v: round(v, 3), b.get("wd") or ()), b.get("s", 1), rel)
    if key not in _mem:
        up = lambda e: .035 if e.get("z", 0) > .3 else 0    # what stands on a table begins above the slice with the table top
        A = X.placed({**a, "p": [0, 0], "rot": 0, "z": up(a)})
        B = X.placed({**b, "p": rel[:2], "rot": rel[2], "z": rel[3] + up(b)})
        _mem[key] = round(float(max((X.depth(A[k].intersection(B[k])) for k in A.keys() & B.keys()), default=0)), 4)
        _new += 1
    return _mem[key]


def tag(e):
    return f"{e['id']} ({e['p'][0]:.2f}, {e['p'][1]:.2f})"


def door_checks(q):
    """doors of the layout lie in their walls"""
    out = []
    W = {w["id"]: w for w in q["walls"]}
    for d in q["doors"]:
        w = W.get(d["wall"])
        if not w:
            out.append(("facade", f"door {d['id']} has no wall", 1))
            continue
        a, b = V2(*w["a"]), V2(*w["b"])
        u = unit(b - a)
        x, y = (V2(*d["c"]) - a) @ u, (V2(*d["c"]) - a) @ left(u)
        if abs(y) > .006 or x - d["w"] / 2 < .02 or x + d["w"] / 2 > math.dist(a, b) - .02:
            out.append(("facade", f"door {d['id']} is not inside wall {w['id']}", 1))
        for o in q["walls"]:                          # another partition ends in the opening
            if o is not w:
                for p in (o["a"], o["b"]):
                    x2, y2 = (V2(*p) - a) @ u, (V2(*p) - a) @ left(u)
                    if abs(y2) < .12 and abs(x2 - x) < d["w"] / 2 + o["t"] / 2:
                        out.append(("facade", f"wall {o['id']} ends in door {d['id']}", 1))
    return out


def wall_checks(o, q, shell):
    out = []
    P = [pt.wall_poly(w) for w in q["walls"]]
    for i, w in enumerate(q["walls"]):
        for end, other in ((w["a"], w["b"]), (w["b"], w["a"])):
            p = V2(*end)
            hit = False
            for e in o.edges:
                if e.glazed:
                    s, h = (p - e.a) @ e.u, (p - e.a) @ e.n
                    if abs(h) < .06 and -.05 < s < e.L + .05:
                        hit = True
                        if .12 < s < e.L - .12 and not any(a - .03 <= s <= b + .03 for a, b in e.at):
                            out.append(("facade", f"wall {w['id']} meets the glass at {s:.2f} m of {e.side}", 1))
            if not hit:
                c = Point(p).buffer(.03)
                if not c.intersects(shell) and not any(c.intersects(g) for j, g in enumerate(P) if j != i):
                    out.append(("facade", f"wall {w['id']} ends in the air at ({p[0]:.2f}, {p[1]:.2f})", 1))
        for d in o.doors:                              # beside a door is allowed, in front of it not
            h = left(d.n) * d.w / 2
            a = P[i].intersection(Polygon([d.c - h, d.c + h, d.c + h + d.n * .7, d.c - h + d.n * .7])).area
            if a > .03:
                out.append(("swing", f"wall {w['id']} stands in front of door {d.id}", round(a, 3)))
    return out


CHAIRS = ("chair_task", "chair_meeting")


LOOSE = ("plant_ficus", "plant_monstera", "plant_palm", "plant_snake", "plant_pothos", "plant_olive", "coat_stand", "floor_lamp")
ALONE = .32                                            # what stands further than this from walls and furniture stands free in the room


def loose_of(I):
    """the loose things on the floor -> their numbers"""
    return [k for k, (e, b) in enumerate(zip(I, boxes(I))) if e["id"].startswith(LOOSE) and b[6] < .5 and e.get("z", 0) < .3] if I else []


def firm_of(o, q):
    """walls, columns and furniture a loose thing can stand at"""
    b = boxes(q["items"])
    return unary_union([o.P.exterior] + [pt.wall_poly(w) for w in q["walls"]] + [Polygon(c) for c in corners(np.array(o.solids + o.fixtures, float).reshape(-1, 8))] +
                       [Polygon(c) for c, x in zip(corners(b), b) if x[7] > .4 and x[6] < .3 and x[7] - x[6] > .2])


def in_ways(o, q, extras):
    """loose things that hinder (extras: only those, the drawing is not judged) and narrow ways"""
    import options_ways as Y
    out = [("way", f"{tag(e)} {t}", w) for e, t, w in bad_loose(o, q, extras)]
    if not extras:
        out += [("way", f"door {d} is reached through less than 0.90 m", 1) for d in Y.closed(o, q)]
    return out


def bad_loose(o, q, extras=False):
    """[(thing, what is wrong, size)]"""
    import options_ways as Y
    I = q.get("extras", []) if extras else q["items"]
    n = loose_of(I)
    if not n:
        return []
    loose = [I[k] for k in n]
    rest = q if extras else {**q, "items": [e for k, e in enumerate(I) if k not in n]}
    out = [(loose[k], f"leaves {w:.2f} m of a way", w) for k, w in Y.hinder(o, rest, loose)]
    firm = firm_of(o, rest)
    for e, c in zip(loose, corners(boxes(loose))):
        a = firm.distance(Polygon(c))
        if a > ALONE:
            out.append((e, "stands free in the room", round(a, 2)))
    return out


def check(o, q, kind, deep=True, shell=None, ways=False):
    """-> [(what, text, size)]; what in HARD or soft"""
    out = []
    extras = kind == "plan"
    I = [dict(i) for i in q.get("items", [])]
    n0 = len(I)
    I += [dict(i) for i in q.get("extras", [])]
    if not I and not q["walls"]:
        return out
    if not extras:
        out += door_checks(q) + wall_checks(o, q, shell)
    b = boxes(I)
    # items against walls, columns, fixtures and the outline
    walls = [seg_box(e.a, e.b, .16, -.08) for e in o.edges] + o.solids + [seg_box(w["a"], w["b"], w["t"]) for w in q["walls"]]
    names = ["outline"] * len(o.edges) + ["column"] * len(o.solids) + [w["id"] for w in q["walls"]]
    H = overlaps(b, np.array(walls + o.fixtures, float).reshape(-1, 8), TOL)
    names += ["fixture"] * len(o.fixtures)
    solid = {}
    first = n0 if extras else 0
    ins = L.inside(b[:, :2], L.ring_of(o.P))
    for k in range(first, len(I)):
        if not ins[k]:
            out.append(("wall", tag(I[k]) + " stands outside the office", 1))
        for j in np.nonzero(H[k])[0]:
            if j not in solid:
                g = Polygon(corners([(walls + o.fixtures)[j]])[0])
                if names[j] == "column":              # the true outline of the column (round ones)
                    g = o.columns[j - len(o.edges)]
                solid[j] = g
            d = max((X.depth(s.intersection(solid[j])) for s in X.placed(I[k]).values()), default=0)
            if d > TOL:
                out.append(("wall", f"{tag(I[k])} in {names[j]}", round(d, 3)))
    # items against items
    M = np.triu(overlaps(b, b, TOL), 1)
    for a, c in zip(*np.nonzero(M)):
        A, C = I[a], I[c]
        if c < first or (A["id"] in NOPAIR) != (C["id"] in NOPAIR) and True:
            continue
        d = real(A, C) if deep else 1.
        if d > TOL and not (not L.OWN and d < SEAT and "kitchen_splash" in (A["id"], C["id"])):
            out.append(("pair", f"{tag(A)} / {tag(C)}", d))
    # door leaves and a step in front of every door
    stand = [k for k in range(first, len(I)) if b[k][6] < .3 and b[k][7] > .02]
    zones = [(d["id"], g, .02) for d in q["doors"] for g in X.swing(d)]
    zones += [(d.id, Polygon(corners([x])[0]), .03) for d in o.doors for x in d.swing]
    W = {w["id"]: w for w in q["walls"]}
    for d in q["doors"]:
        w = W.get(d["wall"])
        if w:
            u = unit(V2(*w["b"]) - V2(*w["a"]))
            c, n = V2(*d["c"]), left(u)
            h, t = d["w"] / 2 - .05, w["t"] / 2 + .005
            zones += [(d["id"] + " step", Polygon([c - u * h + n * s * t, c + u * h + n * s * t, c + u * h + n * s * (t + .55), c - u * h + n * s * (t + .55)]), .02) for s in (-1, 1)]
    for d in o.doors:
        u = left(d.n)
        h = d.w / 2
        zones.append((d.id + " step", Polygon([d.c - u * h, d.c + u * h, d.c + u * h + d.n * .7, d.c - u * h + d.n * .7]), .02))
    if stand and zones:
        zb = np.array([L.poly_box(g, (0, 2.1)) for _, g, _ in zones])
        Z = overlaps(b[stand], zb, .01)
        for i, j in zip(*np.nonzero(Z)):
            k = stand[i]
            g = zones[j][1]
            if X.move(X.shape(I[k]["id"], I[k].get("wd"), I[k].get("s", 1.))[1], I[k]).intersection(g).area > 1e-4 and X.depth(X.move(X.shape(I[k]["id"], I[k].get("wd"), I[k].get("s", 1.))[1], I[k]).intersection(g)) > zones[j][2]:
                out.append(("swing", f"{tag(I[k])} at door {zones[j][0]}", 1))
    if ways:
        out += in_ways(o, q, extras)
    if extras:
        return out
    # ---- soft: walking, chairs, room widths, glass
    out += walking(o, q, I, b)
    for k, e in enumerate(I):
        if e["id"] in CHAIRS:
            P = pose(*e["p"], e["rot"])
            y0 = extent(e["id"])[1]
            z = np.array([place_boxes(P, L.B(0, y0 - .345, .36, .67, 0, 0, 1.0))])
            hw = overlaps(z, np.array(walls, float), .03)[0]
            hi = overlaps(z, b, .03)[0]
            hi[k] = False
            bad = [names[j] for j in np.nonzero(hw)[0]] + [I[j]["id"] for j in np.nonzero(hi)[0] if I[j]["id"] not in NOPAIR and I[j]["id"] not in L._MOUNT]
            if bad:
                out.append(("chair", f"{tag(e)}: {', '.join(sorted(set(bad)))} behind it", 0))
    for z in q["zones"]:
        if z["kind"] in ("private", "meeting", "clinic"):
            g = Polygon(z["poly"])
            r = np.array(g.minimum_rotated_rectangle.exterior.coords)
            w = min(math.dist(r[0], r[1]), math.dist(r[1], r[2]))
            if w < 2.5:
                out.append(("width", f"{z['kind']} room at ({g.centroid.x:.1f}, {g.centroid.y:.1f}) is {w:.2f} m wide", round(w, 2)))
    for e in o.edges:
        if e.glazed:
            c = corners(b)
            h = ((c - e.a) @ e.n).min(1)
            s = ((c - e.a) @ e.u)
            on = (s.max(1) > 0) & (s.min(1) < e.L) & (h < 2)
            for k in np.nonzero(on & ((h < .02) & (b[:, 6] < 2) & (b[:, 7] > .05) | (h < .25) & (b[:, 7] > 1.95)))[0]:
                out.append(("glass", f"{tag(I[k])} is {h[k]:.2f} m from {e.side}", 0))
    return out


HARD = ("pair", "wall", "swing", "facade", "way")


def raster(o, q, I, b, res=RES):
    """free floor -> (distance of every cell to the next obstacle in m, origin of the raster); doors of partitions are closed"""
    x0, y0, x1, y1 = o.P.bounds
    org = V2(x0 - .2, y0 - .2)
    H, W = int((y1 - y0 + .4) / res) + 1, int((x1 - x0 + .4) / res) + 1
    px = lambda c: np.round(((np.asarray(c, float) - org) / res - .5) * 16).astype(np.int32)
    free = np.zeros((H, W), np.uint8)
    cv2.fillPoly(free, [px(r.coords) for r in (o.P.exterior, *o.P.interiors)], 1, shift=4)
    for c in corners(np.array(o.solids + o.fixtures, float).reshape(-1, 8)) if o.solids or o.fixtures else []:
        cv2.fillConvexPoly(free, px(c), 0, shift=4)
    for w in q["walls"]:
        cv2.fillPoly(free, [px(pt.wall_poly(w).exterior.coords)], 0, shift=4)
    for k, c in enumerate(corners(b)):
        if b[k][6] < 1.9 and b[k][7] > .03 and b[k][6] + 1e-6 < 1.9 and I[k].get("z", 0) < .3 and I[k]["id"] not in NOPAIR:
            cv2.fillConvexPoly(free, px(c), 0, shift=4)
    return cv2.distanceTransform(free, cv2.DIST_L2, 5) * res, org


def walking(o, q, I, b):
    """can everything be reached from the entrance?  Raster 5 cm; doors of partitions are passed where they are"""
    out = []
    d, org = raster(o, q, I, b)
    n, lab = cv2.connectedComponents((d >= .45 - .025).astype(np.uint8))      # the raster takes up to 5 cm off a passage
    nr, labr = cv2.connectedComponents((d >= .38 - .035).astype(np.uint8))
    cell = lambda p: (int((p[1] - org[1]) / RES), int((p[0] - org[0]) / RES))

    def at(lb, p, r=.32):
        i, j = cell(p)
        k = int(r / RES)
        v = lb[max(0, i - k):i + k + 1, max(0, j - k):j + k + 1]
        return set(np.unique(v[v > 0]).tolist())
    main = o.main
    good = at(lab, main.c + main.n * .6, .4)
    # rooms: from their door inwards
    W_ = {w["id"]: w for w in q["walls"]}
    inside = set()
    for dd in q["doors"]:
        w = W_[dd["wall"]]
        nrm = unit(V2(*dd["open_to"]) - V2(*dd["hinge"]))
        c = V2(*dd["c"])
        if not at(lab, c - nrm * .62, .35) & good:
            out.append(("reach", f"door {dd['id']} from outside", 0))
        k = at(labr, c + nrm * .60, .4)
        if not k:
            out.append(("reach", f"room behind door {dd['id']}", 0))
        inside |= k
    goodr = at(labr, main.c + main.n * .6, .4) | inside
    for d_ in o.doors:                                 # a door to the terrace may belong to a room
        p = d_.c + d_.n * .62
        if not (at(lab, p, .35) & good or d_.role == "terrace" and at(labr, p, .35) & goodr):
            out.append(("reach", f"door {d_.id}", 0))
    want = {"chair_task": (0, -.52), "cabinet_tall": (0, .75), "cabinet_low": (0, .70), "lockers": (0, .75), "credenza": (0, .62), "kitchen_counter": (0, .85), "kitchen_counter_s": (0, .85), "printer_mfp": (0, .85), "phone_booth": (0, 1.05), "med_cabinet": (0, .7), "shelf_wall": (0, .65),
            "basin_clinic": (0, .7), "fridge": (0, .85)}
    for e in I:
        if e["id"] in want and e.get("z", 0) < .3:
            P = pose(*e["p"], e["rot"])
            x, y = want[e["id"]]
            p = V2(P[0] + x * P[2] - y * P[3], P[1] + x * P[3] + y * P[2])
            if not at(labr, p, .40) & goodr:
                out.append(("reach", tag(e), 0))
    return out


def shell_of(LV):
    return unary_union([pt.wall_poly(w).buffer(.002) for w in LV["walls"] if pt.full_height(w)] + [pt.solid_poly(s).buffer(.002) for s in LV["solids"]])


def main(a):
    opt = {k: a[a.index(k) + 1].split(",") for k in ("--office", "--layout") if k in a}
    lv = L.asked(a, ["L04", "L02", "L03", "L05", "L06", "L01"])
    hard, seen = 0, Counter()
    for v in lv:
        O, LV = L.load(v)
        sh = shell_of(LV)
        import options_merge as M
        f = DATA / f"layouts/{v}.json"
        Y = json.loads(f.read_text()) if f.exists() else {}
        if "--src" in a:
            Y = M.combine(Y, M.sources(v))
        for o in O:
            if "--office" in opt and o.id.split("-")[1] not in opt["--office"]:
                continue
            for k in M.ORDER:
                q = (Y.get(o.id) or {}).get(k)
                if not q or ("--layout" in opt and k not in opt["--layout"]):
                    continue
                R = check(o, q, k if not (L.made_here(v) and k == "plan") else "own", shell=sh, ways=k != "shell")
                seen["layouts"] += 1
                seen["items"] += len(q.get("items", [])) + len(q.get("extras", []))
                for w, t, s in R:
                    seen[w] += 1
                    hard += w in HARD
                    print(f"{o.id} {k:7s} {w:6s} {t} {s or ''}")
        save()
    print(dict(seen), "HARD:", hard)
    return 1 if hard else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
