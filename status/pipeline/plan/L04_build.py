#!/usr/bin/env python3
"""L04_build - writes floor 4 (brochure page 20) from the measured numbers in L04_data.py:
    data/plan/L04.json, data/layouts/L04.json, data/gaps/plans_L04.json

    L04_build.py                                     write the three files, print what was trimmed
    L04_build.py check                               plantools audit + clash check of the furniture (footprints from the furniture catalogue)
    L04_build.py overlay out.png x0 y0 x1 y1 [ppm]   the result over the plan

Placement rules: "wd" is the footprint the piece really has in the scene.  Storage stands with its back on the wall in the drawn width and depth: pieces that
can only be stretched in width get their depth from the scale "s" (0.69 ... 1.26), low ones of an unusual depth are credenzas (desk_return, any depth).
Kitchen counters (0.65) and reception desks (0.90) keep the depth of the catalogue.  A piece that is drawn into a wall, a column or a neighbour is cut back
on the side where the cut is smallest; long storage is split into units; a monitor stands on the depth axis of the desk in front of the chair."""
import copy, json, math, sys
from pathlib import Path

import numpy as np
from shapely.geometry import LineString, Point, Polygon
from shapely.ops import unary_union

sys.path.insert(0, str(Path(__file__).resolve().parent))
import plantools as pt  # noqa: E402
import L04_data as D  # noqa: E402
import L04_more as M  # noqa: E402

DATA = pt.DATA
OFF = "L04-{:02d}".format
VEC = {"N": (0, 1), "S": (0, -1), "E": (1, 0), "W": (-1, 0)}
R3 = lambda p: [round(float(p[0]), 3), round(float(p[1]), 3)]
LOG = []


# --------------------------------------------------------------------------------------------------------------- local frames
class Frame:
    def __init__(s, a, b):
        s.o = np.array(a, float); d = np.array(b, float) - s.o; s.u = d / np.linalg.norm(d); s.v = np.array((-s.u[1], s.u[0])); s.ang = math.degrees(math.atan2(s.u[1], s.u[0]))

    def w(s, x, y): return s.o + s.u * x + s.v * y


FR = {None: Frame((0, 0), (1, 0)), "N": Frame((-.245, 27.165), (30.43, 38.494)), "S": Frame((71.207, 0), (60.176, 27.136))}


# --------------------------------------------------------------------------------------------------------- furniture catalogue
def catalogue():
    c = json.loads((DATA / "furniture_catalog.json").read_text())
    for f in sorted((DATA / "furniture.d").glob("*.json")):
        for k, v in json.loads(f.read_text()).items():
            if isinstance(v, dict): c.setdefault(k, {}).update(v)
    return c


CAT = catalogue()


def extents(id, wd=None, s=1.):
    """half widths of the real piece: [-x, +x, -y, +y] (all positive), after the scale `s` and the runtime's stretch to `wd`"""
    v = CAT[id]; w, d = v["size"][:2]; bb = v.get("bbox") or [[-w / 2, -d / 2, 0], [w / 2, d / 2, 1]]
    e = [-bb[0][0] * s, bb[1][0] * s, -bb[0][1] * s, bb[1][1] * s]
    if wd:
        W, H = 2 * max(e[0], e[1]), 2 * max(e[2], e[3])
        if v.get("stretch"):
            k = (wd[0] - W) / 2; e[0] += k; e[1] += k
            if v["stretch"] == "wd": k = (wd[1] - H) / 2; e[2] += k; e[3] += k
        elif abs(wd[0] / W - 1) > .06: k = math.sqrt(wd[0] / W * wd[1] / H); e = [q * k for q in e]
    return e


def footprint(it, grow=0.):
    id = it["id"]; v = CAT[id]; e = [q + grow for q in extents(id, it.get("wd"), it.get("s", 1.))]; a = math.radians(it.get("rot", 0)); c, s = math.cos(a), math.sin(a)
    if id.startswith(("table_round", "side_table_round", "bar_stool")): return Point(it["p"]).buffer(max(e), 24)
    q = [(-e[0], -e[2]), (e[1], -e[2]), (e[1], e[3]), (-e[0], e[3])]
    return Polygon([(it["p"][0] + c * x - s * y, it["p"][1] + s * x + c * y) for x, y in q])


# ---------------------------------------------------------------------------------------------------------------------- plan
def corner10_11():
    """the wall between offices 10 and 11: at right angles to the N facade (through the exact point of a printed dimension), then along the shelter wall"""
    f = FR["N"]; u = float((np.array((7.367, 29.011)) - f.o) @ f.u); x = 8.174
    v = (x - f.o[0] - f.u[0] * u) / f.v[0]; q = f.w(u, v); e = .075 * math.tan(math.radians(f.ang) / 2)
    return R3(f.w(u, -.2)), R3(f.w(u, v - e)), (x, round(float(q[1]) + e, 3))


def plan():
    P = pt.load_level("L04", own={})
    for k in pt.LISTS:
        for e in P.get(k, []): e.pop("src", None)
    for k in ("how_to_merge", "scope", "corners"): P.pop(k, None)
    P.update(schema="status-plan/1", level="L04", applies_to=["L04"], source={"page": 20, "kind": "raster 300dpi + vector dims"})
    for w in P["walls"]: w.update(M.WALL_FIX.get(w["id"], {}))
    # ---- demising walls
    a, b, c = corner10_11(); dem = copy.deepcopy(D.DEMISING)
    dem["L04-w-10-11a"] = ((10, 11), a, b); dem["L04-w-10-11b"] = ((10, 11), c, (c[0], 26.130))
    ring = pt.floor_inner(P)
    for id, (of, p, q) in dem.items():
        if id in ("L04-w-2-3", "L04-w-3-4"): q = close(np.array(q, float), np.array(p, float), .15, ring)
        P["walls"].append({"id": id, "kind": "demising", "a": R3(p), "b": R3(q), "t": .15, "office": OFF(of[0]), "offices": [OFF(o) for o in of]})
    W = {w["id"]: w for w in P["walls"]}
    # ---- doors: office entrances (hatched leaf of page 20 -> like the same doors on floor 1), corrected shared doors
    for id, (wall, o, c, side, to) in D.ENTRANCE.items():
        h, n = np.array(VEC[side], float), np.array(VEC[to], float); hinge = np.array(c) + h * .515 + n * W[wall]["t"] / 2
        P["doors"].append({"id": id, "kind": "single", "wall": wall, "c": R3(c), "w": 1.10, "h": 2.12, "hinge": R3(hinge), "open_to": R3(hinge + n * 1.03), "office": OFF(o), **M.DOOR_NOTES.get(id, {})})
    dd = {d["id"]: d for d in P["doors"]}
    for id, v in M.DOOR_FIX.items(): dd[id].update(v)
    for id, o in D.SHARED_ENTRANCE.items(): dd[id]["office"] = OFF(o)
    # ---- rooms
    lab = {l["no"]: l["p"] for l in pt.labels("L04") if l["no"]}
    P["rooms"] = [r for r in P["rooms"] if r["id"] not in ("C-lobby-E", "L04-corridor")]
    for o, (area, seed) in D.OFFICES.items():
        P["rooms"].append(pt.room_entry(P, OFF(o), "office", f"משרד {o}", seed, area, label=lab[str(o)], no=str(o)))
    for q in M.ROOMS: P["rooms"].append(pt.room_entry(P, **q))
    for r in P["rooms"]:
        if r["id"] == "C-balcony-asg": r["office"] = OFF(11)
    P["fixtures"] += [dict(f) for f in M.FIXTURES]
    P["dims"] = [dict(q, **({"explained": M.DIM_NOTES[(q["printed_cm"], *q["a"])]} if (q["printed_cm"], *q["a"]) in M.DIM_NOTES else {})) for q in pt.dims("L04")]
    G = pt.gross_areas(P)
    for r in P["rooms"]:
        if r["kind"] not in pt.OUTSIDE: r["area_gross"] = G[r["id"]]
    P["notes_level"] = P.get("notes_level", []) + M.NOTES
    return P


# ------------------------------------------------------------------------------------------------------------------ partitions
def partitions(o, P):
    W = []
    for i, (k, a, b) in enumerate(D.WALLS[o], 1):
        W.append({"id": f"{OFF(o)}-w{i:02d}", "kind": "partition_glass" if k == "G" else "partition", "a": R3(a), "b": R3(b), "t": .05 if k == "G" else .10, "office": OFF(o)})
    # ends where a wall only changes its thickness stay where they are
    ends = [(w["id"], e, tuple(w[e])) for w in W for e in "ab"]
    direc = lambda w: np.array(w["b"], float) - w["a"]
    keep = set()
    for i, e, p in ends:
        for j, f, q in ends:
            if i < j and math.dist(p, q) < .02:
                u, v = direc(next(w for w in W if w["id"] == i)), direc(next(w for w in W if w["id"] == j))
                if abs(u[0] * v[1] - u[1] * v[0]) < .02 * np.linalg.norm(u) * np.linalg.norm(v): keep |= {(i, e), (j, f)}
    T = pt.tidy_walls(W, P)
    ring = pt.floor_inner(P)
    for w, t in zip(W, T):
        for e, z in ("ab", "ba"):
            if (w["id"], e) in keep or (w["id"], e) in M.FREE_ENDS: t[e] = w[e]
            elif not ring.buffer(.005).contains(Point(t[e])) and ring.contains(Point(t[z])):      # ends at the inner face of the facade; slanted against it: until the flat end closes the wedge
                g = LineString([t[z], t[e]]).intersection(ring); q = np.array(max((g.geoms if hasattr(g, "geoms") else [g]), key=lambda s: -s.distance(Point(t[z]))).coords[-1]); t[e] = close(q, np.array(t[z], float), w["t"], ring)
            elif math.dist(w[e], t[e]) > .031: LOG.append(f"{w['id']} end {e}: {w[e]} -> {t[e]}  ({math.dist(w[e], t[e]) * 100:.1f} cm)")
        t["a"], t["b"] = R3(t["a"]), R3(t["b"])
    return T


def close(q, z, t, ring):
    """end q of a wall that comes from z and meets the facade line: moved on until its flat end has no wedge between it and the facade"""
    u = (q - z) / np.linalg.norm(q - z); c = np.array(ring.exterior.coords)
    k = min(range(len(c) - 1), key=lambda i: LineString(c[i:i + 2]).distance(Point(q))); d = (c[k + 1] - c[k]) / np.linalg.norm(c[k + 1] - c[k])
    return R3(q + u * (t / 2 * abs(u @ d) / max(.2, abs(u[0] * d[1] - u[1] * d[0]))))


def wall_at(W, p):
    best = min(W, key=lambda w: LineString([w["a"], w["b"]]).distance(Point(p)))
    assert LineString([best["a"], best["b"]]).distance(Point(p)) < .03, (p, best)
    return best


def doors(o, W):
    out = []
    for i, (c, side, to) in enumerate(D.DOORS[o], 1):
        if isinstance(c, float):                 # slanted front wall of office 11: metres from its western end, hinge at the western jamb, opens to the facade
            f = FR["N"]; w = next(q for q in W if q["id"] == M.SLANT_FRONT); a = np.array(D.WALLS[11][6][1]); c = a + f.u * c; h, n = -f.u, f.v
        elif len(side) > 1:
            w = wall_at(W, c); a, b = np.array(w["a"]), np.array(w["b"]); u = (b - a) / np.linalg.norm(b - a); h = u if u[1] > 0 else -u; n = np.array((-u[1], u[0])); n = n if n[0] < 0 else -n
        else:
            w = wall_at(W, c); h, n = np.array(VEC[side], float), np.array(VEC[to], float)
        a, b = np.array(w["a"], float), np.array(w["b"], float); u = (b - a) / np.linalg.norm(b - a); c = a + u * ((np.array(c) - a) @ u)
        hinge = c + h * .40 + n * w["t"] / 2; glass = w["kind"] == "partition_glass"
        out.append({"id": f"{OFF(o)}-d{i:02d}", "kind": "glass" if glass else "single", "wall": w["id"], "c": R3(c), "w": .80, "h": 2.35 if glass else 2.12, "hinge": R3(hinge), "open_to": R3(hinge + n * .80)})
    return out


# ------------------------------------------------------------------------------------------------------------------- furniture
KIND = {"exec": "desk_exec", "bench": "desk_bench", "ret": "desk_return", "low": "cabinet_low", "tall": "cabinet_tall", "shelf": "shelf_wall", "sink": "kitchen_counter",
        "bar": "table_meeting_s", "r120": "table_round_120", "r150": "table_round_150", "t6": "side_table_round", "t7": "side_table_round"}
UNIT = {"cabinet_low": (1.2, 1.7), "cabinet_tall": (1.0, 1.45), "shelf_wall": (1.95, 1.95), "desk_return": (1.1, 1.4)}      # normal and largest width of one unit
BACKED = ("low", "tall", "shelf", "sink")
ORDER = ("recep", "sink", "shelf", "tall", "low", "meet", "bar", "exec", "ret", "bench")


def storage(kind, d):
    """asset and scale of a cabinet or shelf that is drawn d deep"""
    if kind == "low": return ("cabinet_low", 1.) if abs(d - .474) < .03 else ("desk_return", 1.)
    e = extents(KIND[kind]); k = d / (e[2] + e[3])
    return KIND[kind], 1. if abs(k - 1) < .05 else round(min(1.26, max(.69, k)), 3)


def polys(g): return [q for q in (g.geoms if hasattr(g, "geoms") else [g]) if q.geom_type == "Polygon" and q.area > 2e-6]


class Local:
    """item frame: centre c, axis x along the width, y = front"""
    def __init__(s, c, rot):
        s.c = np.array(c, float); a = math.radians(rot); s.x = np.array((math.cos(a), math.sin(a))); s.y = np.array((-s.x[1], s.x[0]))

    def w(s, x, y): return s.c + s.x * x + s.y * y
    def poly(s, e): return Polygon([s.w(-e[0], -e[2]), s.w(e[1], -e[2]), s.w(e[1], e[3]), s.w(-e[0], e[3])])
    def pts(s, g): q = np.array(g.exterior.coords[:-1]) - s.c; return np.c_[q @ s.x, q @ s.y]


def cut_back(L, e, solid, sides, limit, name):
    """move the sides of the rectangle e = [-x, +x, -y, +y] inwards until it is free of `solid`, always the side with the smallest cut"""
    e = list(e); total = [0.] * 4
    for _ in range(12):
        hit = polys(L.poly([q - 1e-4 for q in e]).intersection(solid))
        if not hit: break
        q = L.pts(max(hit, key=lambda g: g.area)); cut = [e[0] + q[:, 0].max(), e[1] - q[:, 0].min(), e[2] + q[:, 1].max(), e[3] - q[:, 1].min()]
        i = min((j for j in range(4) if sides[j]), key=lambda j: cut[j])
        if cut[i] > limit: LOG.append(f"!! {name}: needs a cut of {cut[i] * 100:.1f} cm on side {'-x +x -y +y'.split()[i]}, not done"); return e, total
        c = max(cut[i], 0) + .001; e[i] -= c; total[i] += c
    for i in range(4):                           # 2 mm of air on every side
        if not sides[i]: continue
        q = [v - .01 for v in e]; q[i] = e[i] + .002; q[i ^ 1] = -e[i] + .005
        for g in polys(L.poly(q).intersection(solid)): t = L.pts(g)[:, i // 2] * (-1, 1)[i % 2]; c = e[i] + .002 - t.min(); e[i] -= c; total[i] += c
    return e, total


def furniture(o, P, W):
    solid = unary_union([pt.wall_poly(w) for w in P["walls"] if pt.full_height(w)] + [pt.wall_poly(w) for w in W] + [pt.solid_poly(s) for s in P["solids"]] +
                        [Polygon(P["outline"]).buffer(3).difference(pt.floor_inner(P))])
    office = Polygon(next(r for r in P["rooms"] if r["id"] == OFF(o))["poly"])
    items, placed = [], []                      # placed: (footprint, kind)
    RR = sorted(D.RECTS[o], key=lambda r: -1 if isinstance(r[-1], dict) and r[-1].get("first") else ORDER.index(r[0]))
    for r in RR:
        kind, x0, x1, y0, y1, rot = r[:6]; fr = next((q for q in r[6:] if isinstance(q, str)), None); ex = {k: v for q in r[6:] if isinstance(q, dict) for k, v in q.items() if k != "first"}
        f = FR[fr]; c = f.w((x0 + x1) / 2, (y0 + y1) / 2); turn = rot % 180 == 90; w, d = (y1 - y0, x1 - x0) if turn else (x1 - x0, y1 - y0); R = round((rot + f.ang) % 360, 2)
        name = f"{OFF(o)} {kind} {w:.2f}x{d:.2f} at {R3(c)}"; L = Local(c, R)
        id = KIND.get(kind)
        if kind == "recep": id = ex.pop("id", "reception_desk" if w > 2.35 else "reception_desk_s")          # given by hand where the drawer units of the other one stand in the way of the chairs
        if kind == "meet": id = next(k for k, (lo, hi) in CAT["table_meeting"]["variants"].items() if lo - .1 <= w < hi)
        if kind == "sink": id = "kitchen_counter_s" if w < 1.7 else CAT["kitchen_counter"]["variants"][ex["v"]]
        others = [g for g, k in placed]
        if kind in BACKED or kind == "recep":
            k = 1.; y_back = -d / 2             # reception desks are deeper than drawn: the edge of the staff stays, the front moves out
            if kind in BACKED:                   # the wall behind: nearest solid along five lines from the piece backwards; one that is drawn free of the wall stays free
                hit = [L.pts(q)[:, 1].max() for t in (-.4, -.2, 0, .2, .4) for q in polys(L.poly([-(t * w - .01), t * w + .01, d / 2 + .15, 0]).intersection(solid))]
                if hit and max(hit) + d / 2 > -.05: y_back = max(hit) + .002
                elif not hit or max(hit) + d / 2 < -.05: LOG.append(f"{name}: drawn free of the wall" + (f", {-(max(hit) + d / 2) * 100:.1f} cm" if hit else ""))
            if kind in ("low", "tall", "shelf"): id, k = storage(kind, d / 2 - y_back)       # what is left between the wall (or the column) and the drawn front
            e = extents(id, [w, d / 2 - y_back] if id == "desk_return" else None, k); deep = e[2] + e[3]
            if abs(y_back + deep - d / 2) > .05: LOG.append(f"{name}: {id} is {deep:.3f} deep, its front stands {(y_back + deep - d / 2) * 100:+.1f} cm from the drawn one")
            L = Local(L.w(0, y_back + e[2]), R); e2, t = cut_back(L, [w / 2, w / 2, e[2], e[3]], unary_union([solid] + others), (1, 1, 0, 0), .20, name)
            if max(t) > .004: LOG.append(f"{name}: ends cut by {t[0] * 100:.1f} / {t[1] * 100:.1f} cm")
            W0 = e2[0] + e2[1]; L = Local(L.w((e2[1] - e2[0]) / 2, 0), R); n = 1
            if id in UNIT: n = max(1, math.ceil(W0 / UNIT[id][1] / k - 1e-6), round(W0 / UNIT[id][0] / k))
            for i in range(n):
                items.append({"id": id, "p": R3(L.w(((n - 1) / 2 - i) * W0 / n, 0)), "rot": round((R + 180) % 360, 2) if id == "desk_return" else R, **({"s": k} if k != 1 else {}), "wd": [round(W0 / n, 3), round(deep, 3)], **ex})
            placed.append((L.poly([W0 / 2, W0 / 2, e2[2], e2[3]]), kind))
            continue
        e = [w / 2, w / 2, d / 2, d / 2]
        if kind == "ret" and w < d: raise ValueError(name)
        e, t = cut_back(L, e, unary_union([solid] + [g for g, k in placed if k in BACKED + ("recep", "exec", "ret", "bar", "meet")]), (1, 1, 1, 1), .24, name)
        if max(t) > .004: LOG.append(f"{name}: cut -x {t[0] * 100:.1f} +x {t[1] * 100:.1f} -y {t[2] * 100:.1f} +y {t[3] * 100:.1f} cm")
        c = L.w((e[1] - e[0]) / 2, (e[3] - e[2]) / 2); wd = [round(e[0] + e[1], 3), round(e[2] + e[3], 3)]
        items.append({"id": id, "p": R3(c), "rot": R, "wd": wd, **ex}); placed.append((Local(c, R).poly([wd[0] / 2, wd[0] / 2, wd[1] / 2, wd[1] / 2]), kind))
    # ---- chairs, armchairs, round tables
    seats = []
    for q in D.CHAIRS[o]:
        id, x, y, rot = q[:4]; f = FR[q[4] if len(q) > 4 else None]; it = {"id": KIND.get(id, id), "p": R3(f.w(x, y)), "rot": round((rot + f.ang) % 360, 2)}
        if id == "t7": it["wd"] = [.70, .70]
        seats.append(it)
        if id == "r150": seats += [{"id": "cafe_chair", "p": R3((x + M.R8 * math.cos(math.radians(k)), y + M.R8 * math.sin(math.radians(k)))), "rot": (k + 90) % 360} for k in range(0, 360, 45)]
    for (kx, ky), v in M.MOVE.get(o, {}).items():
        it = min(seats, key=lambda q: math.dist(q["p"], (kx, ky))); assert math.dist(it["p"], (kx, ky)) < .02, (o, kx, ky, it)
        it.update(p=R3(v[:2]))
        if len(v) > 2: it["rot"] = v[2]
    for c in [q["p"] for q in seats if q["id"] == "table_round_120"]:                            # six chairs: as close as the real ones fit
        for q in seats:
            r = math.dist(q["p"], c)
            if q["id"] == "chair_meeting" and r < .8: q["p"] = R3(np.array(c) + (np.array(q["p"]) - c) * M.R6 / r)
    # ---- monitors
    mon = []
    for it in items:
        if it["id"] not in ("desk_exec", "desk_bench"): continue
        L = Local(it["p"], it["rot"]); w, d = it["wd"]; best = None
        for s in seats:
            if s["id"] != "chair_task" or abs((s["rot"] - it["rot"] + 180) % 360 - 180) > 4: continue
            q = np.array(s["p"]) - L.c; x, y = q @ L.x, q @ L.y
            if abs(x) < w / 2 and -d / 2 - .40 < y < -d / 2 + .30 and (best is None or abs(y + d / 2) < best[0]): best = (abs(y + d / 2), x)
        if best is None: LOG.append(f"!! {OFF(o)} desk at {it['p']} has no chair"); continue
        x = max(-w / 2 + .33, min(w / 2 - .33, best[1])); y = min(.045, d / 2 - .290)                       # the monitor needs 0.29 m of desk behind its origin
        mon.append({"id": "pc_monitor", "p": R3(L.w(x, y)), "rot": it["rot"], "z": CAT[it["id"]]["size"][2] and (.75 if it["id"] == "desk_exec" else .74)})
    out = items + seats + mon
    for it in out:
        if not office.buffer(.02).contains(Point(it["p"])): LOG.append(f"!! {OFF(o)} {it['id']} at {it['p']} is outside the office")
    return [{k: it[k] for k in ("id", "p", "rot", "z", "s", "wd", "v", "sink", "note") if k in it} for it in out]


# ----------------------------------------------------------------------------------------------------------------------- zones
def zones(o, P, W):
    out, used = [], []
    for z in M.ZONES[o]:
        kind, seed, cuts = z[0], z[1], z[2] if len(z) > 2 else ()
        cuts = [(tuple(np.array(a) - (np.array(b) - a) * .004 / math.dist(a, b)), tuple(np.array(b) + (np.array(b) - a) * .004 / math.dist(a, b))) for a, b in cuts]      # lines that meet at a corner overlap there
        q = pt.net_poly(P, seed, cuts, columns=True, extra_walls=W)
        if q is None: raise ValueError(f"{o} zone {kind} {seed}: inside a wall")
        out.append({"kind": kind, "poly": q["poly"], "area": q["area"]}); used.append(Polygon(q["poly"], q["holes"]))
    office = Polygon(next(r for r in P["rooms"] if r["id"] == OFF(o))["poly"]); wall = unary_union([pt.wall_poly(w).buffer(1e-3, join_style=2) for w in W] + [pt.solid_poly(s).buffer(1e-3, join_style=2) for s in P["solids"]])
    rest = [g for g in polys(office.difference(unary_union(used + [wall])).buffer(-.03).buffer(.03)) if g.area > .05]
    for g in rest: LOG.append(f"!! {OFF(o)} zones miss {g.area:.2f} m2 at {R3(g.representative_point().coords[0])}")
    for i, a in enumerate(used):
        for b in used[i + 1:]:
            if a.intersection(b).area > .02: LOG.append(f"!! {OFF(o)} zones overlap {a.intersection(b).area:.2f} m2 at {R3(a.intersection(b).representative_point().coords[0])}")
    return out


def layout(P):
    L = {}
    for o in sorted(D.OFFICES):
        W = partitions(o, P)
        L[OFF(o)] = {"plan": {"walls": W, "doors": doors(o, W), "items": furniture(o, P, W), "zones": zones(o, P, W)}}
    L["common"] = {"items": []}
    return L


# ----------------------------------------------------------------------------------------------------------------- clash check
def clashes(P, L):
    """real footprints (catalogue sizes) against walls, columns, facade, other furniture and door swings"""
    out = []; low = ("desk_exec", "desk_bench", "desk_return", "table_meeting", "table_meeting_s", "table_meeting_l", "table_high", "reception_desk", "reception_desk_s", "table_round_120", "table_round_150")
    walls = [(w["id"], pt.wall_poly(w)) for w in P["walls"] if pt.full_height(w)] + [(s["id"], pt.solid_poly(s)) for s in P["solids"]] + [("facade", Polygon(P["outline"]).buffer(2).difference(pt.floor_inner(P)))]
    for of, v in L.items():
        q = v.get("plan")
        if not q: continue
        S = walls + [(w["id"], pt.wall_poly(w)) for w in q["walls"]]; F = [(i, footprint(i)) for i in q["items"]]
        for i, g in F:
            for n, s in S:
                h = g.intersection(s)
                if h.area > .0004: b = min(h.minimum_rotated_rectangle.exterior.length / 4, math.sqrt(h.area)); out.append((of, "wall", i["id"], i["p"], n, round(h.area, 4), round(depth(h), 3)))
        for k, (i, g) in enumerate(F):
            if i["id"].startswith("pc_"): continue
            for j, h in F[k + 1:]:
                if j["id"].startswith("pc_") or not g.intersects(h): continue
                x = g.intersection(h)
                if x.area < .0008: continue
                chair = [q["id"].startswith(("chair", "cafe", "bar_stool")) for q in (i, j)]; top = [q["id"] in low for q in (i, j)]
                if (chair[0] and top[1]) or (chair[1] and top[0]): continue      # chairs stand partly under tables
                out.append((of, "item", i["id"], i["p"], f"{j['id']} {j['p']}", round(x.area, 4), round(depth(x), 3)))
        D_ = [(d, w) for d in q["doors"] for w in q["walls"] if w["id"] == d["wall"]] + [(d, None) for d in P["doors"] if d.get("office") == of]
        for d, _ in D_:
            for h, cl, op in pt.door_swing(d):
                a0, a1 = (math.atan2(t[1] - h[1], t[0] - h[0]) for t in (cl, op)); k = (a1 - a0 + math.pi) % (2 * math.pi) - math.pi; r = math.dist(h, op)
                sec = Polygon([h] + [(h[0] + r * math.cos(a0 + k * t), h[1] + r * math.sin(a0 + k * t)) for t in np.linspace(0, 1, 13)]).buffer(0)
                for i, g in F:
                    if not i["id"].startswith("pc_") and g.intersection(sec).area > .003: out.append((of, "door", i["id"], i["p"], d["id"], round(g.intersection(sec).area, 4), round(depth(g.intersection(sec)), 3)))
    return out


def depth(g):
    """thickness of an overlap: short side of its smallest rectangle"""
    r = g.minimum_rotated_rectangle
    if r.geom_type != "Polygon": return 0.
    c = list(r.exterior.coords); return min(math.dist(c[0], c[1]), math.dist(c[1], c[2]))


def main(a):
    if a[:1] == ["overlay"]:
        r = [float(v) for v in a[2:6]]; pt.overlay("L04", None, None, a[1], tuple(r) if r else None, float(a[6]) if len(a) > 6 else 90, show=("walls", "doors", "facade", "items"), grid=1); return 0
    if a[:1] == ["check"]:
        P, L = pt.load_level("L04"), json.loads((DATA / "layouts/L04.json").read_text()); r = pt.audit("L04"); C = clashes(P, L)
        for c in C: print("  clash", *c)
        print(len(C), "clashes"); return int(r["fail"] > 0)
    P = plan(); L = layout(P)
    pt.save_plan(DATA / "plan/L04.json", P); pt.save_plan(DATA / "layouts/L04.json", L)
    (DATA / "gaps/plans_L04.json").write_text(json.dumps(M.GAPS, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print("\n".join(LOG)); n = lambda k: sum(len(v["plan"][k]) for v in L.values() if "plan" in v)
    print(f"walls {len(P['walls'])} + {n('walls')}, doors {len(P['doors'])} + {n('doors')}, items {n('items')} + {len(P['fixtures'])} fixtures, zones {n('zones')}, rooms {len(P['rooms'])}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
