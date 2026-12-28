"""correct - `corrections.json` (PIPELINE.md 3.4): what a person or an assistant writes wins over what was recognised.

Everything that changes the drawing (walls, doors, stairs …) is put into the drawing itself and the storey is recognised again, so that rooms,
areas and fronts follow; `set` changes the finished element.  Coordinates are those of the plan files, "at" takes the nearest element within .5 m."""
import json
import math
import re

import numpy as np
from shapely.geometry import LineString, Point, Polygon

from geom import left, polys, rect, unit

NEAR = .5
OPS = {"wall": ("a", "b"), "remove": ("what", "at"), "set": ("what", "at", "value"), "door": ("at",), "scale": ("sheet", "per_m"), "shift": (), "accept": (), "windows": ()}
KINDS = {"wall": "walls", "door": "doors", "room": "rooms", "solid": "solids", "column": "solids", "stairs": "stairs", "stair": "stairs", "elevator": "elevators", "lift": "elevators", "window": "facade", "facade": "facade", "fixture": "fixtures"}


def storey(v):
    """a storey as people write it -> its id: 0, "00", "l0", "ground" -> L00, "1" -> L01, "-1" -> B01; what is no storey stays as it is"""
    t = str(v).strip()
    m = re.fullmatch(r"([LB])\s*-?(\d{1,2})|(-?\d{1,2})", t, re.I)
    if m:
        n = int(m.group(3)) if m.group(3) else int(m.group(2)) * (-1 if m.group(1).upper() == "B" else 1)
        return f"L{n:02d}" if n >= 0 else f"B{-n:02d}"
    return "L00" if re.fullmatch(r"ground(?:\s+floor)?|(?:קומת\s+)?(?:ה)?קרקע", t, re.I) else v


def load(path):
    """-> (items, complaints)"""
    if not path.exists():
        return [], []
    try:
        d = json.loads(path.read_text(encoding="utf-8"))
    except ValueError as e:
        return [], [f"corrections.json cannot be read: {e}"]
    items, bad = [], []
    if isinstance(d, dict):                                       # {"items": [...]}, a list of lines, or one line alone
        q = d.get("items")
        d = q if isinstance(q, list) else [q] if isinstance(q, dict) and q else [d] if d.get("op") else None if set(d) - {"schema", "items"} else []
    if not isinstance(d, list):
        return [], ['corrections.json holds no line that is understood: it has to be {"items": [{"level": "L01", "op": ...}, ...]}']
    for i, q in enumerate(d):
        if not isinstance(q, dict):
            bad.append(f"item {i + 1}: {json.dumps(q, ensure_ascii=False)[:60]} is no line of the form {{\"level\": \"L01\", \"op\": ...}}")
            continue
        op = q.get("op")
        miss = [k for k in OPS.get(op, ()) if k not in q]
        if op not in OPS:
            bad.append(f"item {i + 1}: unknown op {op!r} (known: {', '.join(OPS)})")
        elif miss:
            bad.append(f"item {i + 1} ({op}): {', '.join(miss)} missing")
        elif op != "scale" and q.get("level") in (None, "") and not q.get("sheet"):
            bad.append(f"item {i + 1} ({op}): level missing")
        elif op in ("remove", "set") and q["what"] not in KINDS:
            bad.append(f"item {i + 1}: unknown what {q['what']!r} (known: {', '.join(KINDS)})")
        else:
            items.append({**q, "n": i + 1, **({"level": storey(q["level"])} if q.get("level") is not None else {})})
    return items, bad


def geometry(o):
    """shape of an element of a plan file"""
    if o.get("poly"):
        return Polygon(o["poly"], o.get("holes"))
    if o.get("r"):
        return Point(o["c"]).buffer(o["r"])
    if o.get("shaft"):
        return Polygon(o["shaft"])
    if o.get("a"):
        return rect(o["a"], o["b"], o.get("t") or .3)
    return Point(o.get("c") or o.get("p"))


def windows(plan):
    """[(facade run, number, line)] of the windows of a plan"""
    out = []
    for r in plan["facade"]:
        a = np.array(r["a"])
        u = unit(np.array(r["b"]) - a)
        out += [(r, i, LineString([a + u * w["s0"], a + u * w["s1"]])) for i, w in enumerate(r["windows"])]
    return out


def nearest(plan, what, at):
    """element of the kind nearest to a point (within NEAR), or None"""
    p = Point(at)
    if what == "window":
        c = [(g.distance(p), i, (r, k)) for i, (r, k, g) in enumerate(windows(plan))]
    else:
        c = [(geometry(o).distance(p) + 1e-3 * geometry(o).centroid.distance(p), i, o) for i, o in enumerate(plan[KINDS[what]])]
    c = [q for q in c if q[0] <= NEAR + .02]
    return min(c)[2] if c else None


def edits(items, plan, pose):
    """items that change the drawing -> what floor.Floor needs (sheet metres), and a list of answers [(number, what was done)]"""
    inv = lambda p: ((np.asarray(p, float) - pose.t) @ pose.R) / pose.k
    e = dict(add=[], drop=[], no_door=[], door=[], no_stair=[], no_lift=[], windows=[])
    done = []
    for q in items:
        op, n = q["op"], q["n"]
        if op == "wall":
            t = float(q.get("t") or .1)
            e["add"].append(dict(a=inv(q["a"]), b=inv(q["b"]), t=t / pose.k, kind=q.get("kind")))
            done.append((n, f"wall {q['a']} - {q['b']} added"))
        elif op == "windows":
            e["windows"].append(True)
            done.append((n, "what stands in the outer wall and leads into the air is a window"))
        elif op == "door":
            e["door"].append(dict(at=inv(q["at"]), w=float(q.get("w") or .9) / pose.k, kind=q.get("kind") or "single", hinge=q.get("hinge") or "left", swing=q.get("swing") or "in"))
            done.append((n, f"door at {q['at']} added"))
        elif op == "remove" and q["what"] != "room":
            o = nearest(plan, q["what"], q["at"])
            if o is None:
                done.append((n, None))
                continue
            w = q["what"]
            if w == "door":
                e["no_door"].append(inv(o["c"]))
            elif w == "window":
                r, k = o
                a, u = np.array(r["a"]), unit(np.array(r["b"]) - np.array(r["a"]))
                v = r["windows"][k]
                d = left(u) * r["depth"] / 2
                e["add"].append(dict(a=inv(a + u * v["s0"] + d), b=inv(a + u * v["s1"] + d), t=r["depth"] / pose.k, kind=None))
            elif w in ("stairs", "stair"):
                e["no_stair"].append(inv(np.mean(o["poly"], 0)))
            elif w in ("elevator", "lift"):
                e["no_lift"].append(inv(np.mean(o["car"], 0)))
            else:
                g = geometry(o)
                if w == "wall":                                       # crossing walls keep their part
                    for x in plan["walls"]:
                        if x is not o and x["id"] != o["id"]:
                            a, b = np.array(x["b"]) - x["a"], np.array(o["b"]) - o["a"]
                            if abs(unit(a) @ unit(b)) < .9:
                                g = g.difference(geometry(x).buffer(.001, join_style=2))
                e["drop"] += [np.array([inv(p) for p in h.exterior.coords]) for h in polys(g)]
                if w == "wall":
                    e["no_door"] += [inv(x["c"]) for x in plan["doors"] if x.get("wall") == o["id"]]
            done.append((n, f"{w} at {q['at']} removed"))
    return e, done


def finish(items, plan):
    """`set` and `remove room`: on the finished plan. -> answers"""
    done = []
    for q in items:
        if q["op"] == "remove" and q["what"] == "room":
            o = nearest(plan, "room", q["at"])
            if o is not None:
                plan["rooms"].remove(o)
            done.append((q["n"], None if o is None else f"room {o['id']} removed"))
        elif q["op"] == "set":
            o = nearest(plan, q["what"], q["at"])
            if o is not None:
                if q["what"] == "window":
                    o = o[0]["windows"][o[1]]
                o.update(q["value"])
                o["sure"] = 1.0
                o["set"] = True
            done.append((q["n"], None if o is None else f"{q['what']} {o.get('id', '')} set: {json.dumps(q['value'], ensure_ascii=False)}"))
    return done
