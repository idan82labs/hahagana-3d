#!/usr/bin/env python3
"""L05 - builds floor 5 (brochure page 21) from the measured numbers in L05_data.py:
    data/plan/L05.json        shell, demising walls, office doors, corridors, rooms, printed dimensions
    data/layouts/L05.json     the 18 offices exactly as drawn: partitions, doors, furniture, zones; "common" = shared shelter rooms
    data/gaps/plans_L05.json  what the page does not say

    python3 L05.py [--offices] [--audit]        --offices: only the last two files, the floor plan stays as it is

data/plan/L05.json is self-contained (the shared shell of common.json is copied in): RUN THIS SCRIPT AGAIN when common.json changes.

How the numbers become geometry
  walls      centre line + thickness, flat ends, running through their doors
  contact    a side of a desk or cabinet that is drawn on a wall stands 5 mm in front of the modelled wall face
  desks      "wd" = drawn size (the assets stretch both ways)
  cabinets   the assets stretch in width only.  Long runs are split into units near the natural width, back at the wall.  Where the drawn depth is
             more than 4 cm away from the depth of the model, the whole unit is scaled ("s", 0.75 ... 1.26); fronts then stand within 4.5 cm of the
             drawn line.  "wd" = [width, depth] of the unit in the scene
  monitors   on every desk with the laptop symbol, in front of the chair, on the cable flap 4.5 cm behind the middle of the desk
  chairs     at the drawn place; where the model would touch a table leg, pedestal or front panel they stand at the nearest free place
             (D.NUDGE, at most 5 cm, the chair of the reception of office 13 18 cm; found by "L05_check.py --settle")"""
import copy, json, math, sys
from pathlib import Path

import numpy as np
from shapely.geometry import LineString, Point, Polygon
from shapely.ops import unary_union

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import plantools as pt  # noqa: E402
import L05_data as D  # noqa: E402

DATA = pt.DATA
CLEAR = .005                                                       # furniture - wall
UNIT = {"T": ("cabinet_tall", 1.0, .225, .249), "L": ("cabinet_low", 1.2, .225, .249), "S": ("shelf_wall", 1.6, .175, .238), "C": ("credenza", 1.6, .225, .225)}     # id, natural width, middle - back, front - middle
TOP = {"desk_bench": .74, "desk_exec": .75}
ROUND_OUT = .045                                                   # chairs of round tables: drawn top 1.39 m, asset 1.50 m
DIR = {"N": (0, 1), "W": (-1, 0), "S": (0, -1), "E": (1, 0)}
OID = lambda no: f"L05-{int(no):02d}"


class Frame:
    """local frame of a slanted front: u along the front, v outwards"""

    def __init__(s, ang, o):
        s.ang, s.o = ang, np.array(o, float)
        a = math.radians(ang)
        s.R = np.array([[math.cos(a), -math.sin(a)], [math.sin(a), math.cos(a)]])

    def B(s, p):
        return s.R @ np.asarray(p, float) + s.o

    def L(s, p):
        return (np.asarray(p, float) - s.o) @ s.R


FR = {k: Frame(*v) for k, v in D.FRAMES.items()}
turn = lambda rot, p: Frame(rot, (0, 0)).B(p)


# ------------------------------------------------------------------------------------------------------------------- floor plan
def door(id, wall, c, side, to, w, leaf, half, kind, h, **more):
    """door entry; side = compass side of the hinge (two letters: double door), to = side it opens to, half = hinge - centre"""
    a, b = np.array(wall["a"], float), np.array(wall["b"], float)
    u = np.abs((b - a) / np.linalg.norm(b - a))
    n, c = np.array(DIR[to], float), np.array(c, float)
    assert abs(u @ n) < .01, id
    e = {"id": id, "kind": kind, "wall": wall["id"], "c": c.tolist(), "w": w, "h": h}
    for s, x in zip(side, ("", "2")):
        q = c + np.array(DIR[s], float) * half + n * wall["t"] / 2
        assert abs(abs(np.array(DIR[s]) @ u) - 1) < .01, id
        e["hinge" + x], e["open_to" + x] = q.tolist(), (q + n * leaf).tolist()
    return {**e, **more}


def plan():
    P = pt.load_level("L05", own={})
    W = [{"id": k, "kind": "demising", "a": a, "b": b, "t": D.THIN.get(k, .15), "office": OID(o.split()[0]) if o else None, "offices": [OID(q) for q in o.split()]} for k, (o, a, b) in D.DEMISING.items()]
    P["walls"] += W
    ww = {w["id"]: w for w in P["walls"]}
    for id, (wall, no, c, side, to) in D.ENTRANCE.items():
        two = len(side) == 2
        P["doors"].append(door(id, ww[wall], c, side, to, *((1.8, .873, .874, "double", 2.3) if two else (1.1, 1.03, .515, "single", 2.12)), office=no and OID(no)))
    for d in P["doors"]:                                          # the doors of the west and north lobby lead into offices 15-18
        d.update(D.SHELL_FIX.get(d["id"], {}))
        if d["id"] in D.SHARED_ENTRANCE:
            d["office"] = OID(D.SHARED_ENTRANCE[d["id"]])
    cup = [r["id"] for r in P["rooms"] if r["id"].startswith("B-cup-")]
    R = [pt.room_entry(P, OID(k), "office", f"משרד {k}", seed, area, label=list(seed)) for k, (area, seed) in D.OFFICES.items()]
    R += [pt.room_entry(P, "L05-corridor", "corridor", "מבואה", (30.02, 16.33), 73, [((23.75, 15.2), (23.75, 17.9))], area_with=cup),
          pt.room_entry(P, "C-lobby-E", "lobby", "מבואה", (52.59, 11.62), 25), pt.room_entry(P, "L05-shaft-13", "shaft", "פיר", (15.04, 7.6))]
    P["rooms"] += R
    for r in P["rooms"]:
        r.pop("area_printed_by_level", None)
        if r["id"] == "C-balcony-asg":
            r["office"] = OID("1")
    x, y, rot = D.FIRE_CABINET
    P["fixtures"].append({"id": "fire_cabinet", "p": [x, y], "rot": rot, "room": OID("11"), "uid": "L05-11.fire_cabinet.1"})
    # brochure rule; without the balconies, because gross_areas() would give them half of the facade between them and the offices
    G = pt.gross_areas({**P, "rooms": [r for r in P["rooms"] if r["kind"] not in pt.OUTSIDE]}, .01)
    for r in P["rooms"]:
        if r["kind"] not in pt.OUTSIDE:
            r["area_gross"] = G[r["id"]]
        if r["id"] in (OID("1"), OID("12")):                       # offices behind a balcony
            r["area_check"] = False
            r["area_note"] = f"{r['area_gross']} m2 by the brochure's rule, {r['area_printed']} printed; the audit is told to skip it because its raster gives half of the balcony facade to the balcony"
    P["dims"] = dimensions(P)
    return P


def dimensions(P):
    """all printed dimensions: measured = distance of the two model lines they refer to"""
    try:
        C = pt.check_dims(P, "L05")
    except Exception as e:                                         # no brochure on this machine: keep the list of the last run
        print("printed dimensions not read again:", e)
        return json.loads((DATA / "plan/L05.json").read_text())["dims"]
    out = []
    for c in C:
        d = {"printed_cm": c["printed_cm"], "a": c["a"], "b": c["b"], "measured": None if c["measured"] is None else round(c["measured"] / 100, 3), "refs": c["refs"]}
        for cm, why in D.DIM_NOTES:
            if cm == c["printed_cm"] and (c["delta"] is None or abs(c["delta"]) > 3 or "FACE" in "".join(map(str, c["refs"]))):
                d["explained"] = why
        out.append(d)
    return out


def write_plan(P):
    n = P["notes"]
    out = {"schema": "status-plan/1", "level": "L05", "applies_to": ["L05"], "source": {"page": 21, "kind": "raster 300dpi + vector dims"},
           "built_by": "pipeline/plan/L05.py: complete file, the shared shell is copied from common.json; run the script again when common.json changes"}
    for k in ("corners", "outline", "inner", "slab", *pt.LISTS):
        v = P.get(k)
        if v is not None:
            out[k] = [{a: b for a, b in e.items() if a != "src"} for e in v] if k in pt.LISTS else v
    out["notes"] = {**(n if isinstance(n, dict) else {"shell": n}), "page_21": P.get("notes_level", []), **D.NOTES}
    pt.save_plan(DATA / "plan/L05.json", out)
    return out


# --------------------------------------------------------------------------------------------------------------------- offices
def partitions(no):
    W = [{"id": f"{OID(no)}-{k}", "kind": "partition_glass" if t <= .05 else "partition", "a": [ax, ay], "b": [bx, by], "t": t, "office": OID(no)} for k, (ax, ay, bx, by, t) in D.PART[no].items()]
    ww, dd = {w["id"]: w for w in W}, []
    for i, (k, s, hinge, to) in enumerate(D.IDOORS.get(no, [])):
        w = ww[f"{OID(no)}-{k}"]
        across = abs(w["a"][0] - w["b"][0]) > abs(w["a"][1] - w["b"][1])
        c = (s, w["a"][1]) if across else (w["a"][0], s)
        to = {"+x": "E", "-x": "W", "+y": "N", "-y": "S"}[to]
        g = w["kind"] == "partition_glass"
        dd.append(door(f"{OID(no)}-d{i + 1}", w, c, hinge, to, .8, .8, .4, "glass" if g else "single", 2.35 if g else 2.12))
    return W, dd


class Office:
    def __init__(s, P, no, W):
        s.no, s.items, s.pulled = no, [], []
        s.solid = unary_union([pt.poche(P)] + [pt.wall_poly(w) for w in W] + [Polygon(P["outline"]).buffer(.4).difference(Polygon(P["inner"]))])

    def fit(s, r, f):
        """sides that stand against a wall -> CLEAR in front of its face"""
        r = list(r)
        for k in range(4):
            ax, sg = k % 2, 1 if k > 1 else -1
            lo, hi, gap = r[1 - ax], r[3 - ax], []
            for t in np.linspace(.12, .88, 11):
                p, q = [0, 0], [0, 0]
                p[ax], q[ax] = r[k] - sg * .10, r[k] + sg * .04
                p[1 - ax] = q[1 - ax] = lo + (hi - lo) * t
                p, q = f.B(p), f.B(q)
                g = LineString([p, q]).intersection(s.solid)
                if not g.is_empty and not s.solid.contains(Point(p)):
                    gap.append(Point(p).distance(g) - .10)
            if len(gap) >= 4:
                d = min(gap) - CLEAR
                r[k] += sg * d
                if abs(d) > .03:
                    s.pulled.append((s.no, [round(q, 3) for q in r], "WSEN"[k], round(d, 3)))
        return r

    def put(o, id, p, rot, f=FR[None], **k):                       # o = the office (s is a key of the item: scale)
        q = f.B(p)
        o.items.append({"id": id, "p": [float(q[0]), float(q[1])], "rot": round((f.ang + rot) % 360, 2) % 360, **{a: b for a, b in k.items() if b is not None}})
        return o.items[-1]

    # rot in the frame of the object; along = size across the front, deep = size along the front direction
    def rect(s, o):
        f = FR[o["frame"]]
        r = s.fit(o["rect"], f)
        c = np.array(((r[0] + r[2]) / 2, (r[1] + r[3]) / 2))
        size = (r[2] - r[0], r[3] - r[1])
        return f, r, c, size if o["rot"] % 180 == 0 else size[::-1]

    def desk(s, o, chairs):
        f, r, c, (w, d) = s.rect(o)
        s.put(o["kind"], c, o["rot"], f, wd=[w, d])
        if not o.get("m"):
            return
        best = None
        for q in chairs:                                           # the chair of this desk: behind its edge, looking at it
            l = turn(-o["rot"], f.L(q[:2]) - c)
            if abs((q[2] - f.ang - o["rot"] + 180) % 360 - 180) < 25 and abs(l[0]) < w / 2 + .05 and -d / 2 - .75 < l[1] < .05 and (best is None or abs(l[0]) < abs(best[0])):
                best = l
        if best is None:
            raise ValueError(f"office {s.no}: no chair at desk {o['rect']}")
        lim = max(0., w / 2 - .31)
        s.put("pc_monitor", c + turn(o["rot"], (float(np.clip(best[0], -lim, lim)), .045)), o["rot"], f, z=TOP[o["kind"]])

    def strip(s, o):
        f, r, c, (w, d) = s.rect(o)
        n = np.array(turn(o["rot"], (0, 1)))                       # front
        u = np.abs(np.array(turn(o["rot"], (1, 0))))               # from low to high coordinates
        k = w / sum(UNIT[q][1] for q in o["kinds"])
        at = -w / 2
        for q in o["kinds"]:
            id, nat, back, front = UNIT[q]
            z = o.get("s") or (1. if abs(d - back - front) <= .04 else round(min(max(d / (back + front), .75), 1.26), 3))
            back, front = back * z, front * z
            m = d / 2 - front if o.get("hidden") else max(back - d / 2, d / 2 - .045 - front)      # middle of the unit in front of the drawn middle
            s.put(id, c + u * (at + nat * k / 2) + n * m, o["rot"], f, s=None if z == 1 else z, wd=[nat * k, back + front], note=o.get("note"))
            at += nat * k

    def counter(s, o):
        f, r, c, (w, d) = s.rect(o)
        x = float(turn(-o["rot"], f.L(o["sink"]) - c)[0])           # sink along the counter, + = left hand of the user
        v = int(np.argmin([abs(x - (w / 2 - .6)), abs(x), abs(x + (w / 2 - .6))]))
        s.put(("kitchen_counter", "kitchen_counter_c", "kitchen_counter_r")[v], c + turn(o["rot"], (0, max(.325, d / 2 - .05) - d / 2)), o["rot"], f, wd=[w, .65], v=v, sink=o["sink"], note=o.get("note"))

    def chair(s, id, x, y, rot):
        """at the drawn place, moved by the few centimetres of D.NUDGE that keep the model clear of table legs and pedestals"""
        dx, dy = D.NUDGE.get(s.no, {}).get((round(float(x), 3), round(float(y), 3)), (0, 0))
        s.put(id, (x + dx, y + dy), rot)

    def build(s):
        no, F = s.no, D.FURN[s.no]
        chairs = D.TASK.get(no, [])
        for o in F:
            k = o["kind"]
            if k in TOP:
                s.desk(o, chairs)
            elif k == "strip":
                s.strip(o)
            elif k == "kitchen_counter":
                s.counter(o)
            else:
                f, r, c, wd = s.rect(o)
                if k == "reception_desk":                          # 0.90 deep, drawn 0.6 - 0.7: the edge of the staff stays, the counter grows to the front
                    k, c, wd = k if wd[0] > 2.9 else "reception_desk_s", c + turn(o["rot"], (0, .45 - wd[1] / 2 - o["back"])), (wd[0], .90)
                elif k == "table_meeting" and wd[0] < 2.3:
                    k = "table_meeting_s"
                s.put(k, c, o["rot"], f, wd=wd)
        for x, y, r in chairs:
            s.chair("chair_task", x, y, r)
        for x, y, r in D.VISITOR.get(no, []):
            s.chair("chair_visitor", x, y, r)
        for x, y, r in D.MEETING.get(no, []):
            s.chair("chair_meeting", x, y, r)
        if no in D.ROUND:
            x, y, R, A = D.ROUND[no]
            s.put("table_round_150", (x, y), 0)
            for a in A:
                s.chair("chair_meeting", *(np.array((x, y)) + turn(a, (R + ROUND_OUT, 0))), a + 90)
        for x, y, r in D.ARMCHAIR.get(no, []):
            s.put("armchair_lounge", (x, y), r)
        for x, y, dia in D.SIDE_TABLE.get(no, []):
            s.put(*(("side_table_round", (x, y), 0) if dia > .5 else ("lobby_side_brass", (x, y), 0)), **({} if dia > .5 else {"wd": [dia, dia]}))
        return s.items


def zones(P, no, W):
    """one polygon per enclosed or marked-off part of the office, wall face to wall face"""
    out = []
    for kind, seed in D.ZONES[no]:
        q = pt.net_poly(P, seed, D.ZONE_CUTS.get(no, ()), extra_walls=W)
        if q is None:
            raise ValueError(f"office {no}: zone seed {seed} lies in a wall")
        if not Polygon(q["poly"]).is_valid:
            raise ValueError(f"office {no}: outline of zone {kind} {seed} touches itself")
        out.append({"kind": kind, "poly": q["poly"]})
    return out


def layouts(P):
    Y = {}
    for no in sorted(D.OFFICES, key=int):
        W, dd = partitions(no)
        o = Office(P, no, W)
        Y[OID(no)] = {"plan": {"walls": W, "doors": dd, "items": o.build(), "zones": zones(P, no, W)}}
        for q in o.pulled:
            print("  moved by more than 3 cm to stand at the wall:", *q)
    keep = lambda f: {k: v for k, v in f.items() if k not in ("src", "uid")}
    Y["common"] = {"items": [{**keep(f), "same_as": f["uid"]} for f in P["fixtures"] if f["room"] in ("A-shelter", "B-shelter") and f["id"] in ("table_meeting", "chair_meeting")],
                   "note": "tables and chairs of the shared shelter rooms: the same objects as the fixtures named in same_as (data/plan/L05.json), place them once"}
    return Y


def main():
    if "--offices" in sys.argv:
        P = json.loads((DATA / "plan/L05.json").read_text())
    else:
        P = plan()
        write_plan(P)
    Y = layouts(P)
    pt.save_plan(DATA / "layouts/L05.json", Y)
    (DATA / "gaps/plans_L05.json").write_text(json.dumps(D.GAPS, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    for k, v in Y.items():
        if "plan" in v:
            print(k, {q: len(x) for q, x in v["plan"].items()})
    if "--audit" in sys.argv:
        pt.audit("L05")


if __name__ == "__main__":
    main()
