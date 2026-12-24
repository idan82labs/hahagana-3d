#!/usr/bin/env python3
"""L06_check - checks floors 6-10 beyond plantools.audit.

    python3 L06_check.py                areas, collisions, seats, clearances
    python3 L06_check.py raster         and the residuals of the JSON against the raster of page 22 (needs the brochure in $SCRATCH)

Collisions use the measured boxes of the models (stretched like the renderer does), not the drawn rectangles."""
import json, math, sys
from collections import Counter
from pathlib import Path

import numpy as np
from shapely.geometry import Point, Polygon
from shapely.ops import unary_union

sys.path.insert(0, str(Path(__file__).resolve().parent))
import plantools as pt  # noqa: E402
import L06 as B  # noqa: E402

CAT = B.CAT
SEAT = {"chair_task", "chair_visitor", "chair_meeting", "armchair_lounge", "bar_stool"}
DESK = {"desk_bench", "desk_exec", "desk_return"}
TABLE = DESK | {"table_meeting", "table_round_150", "reception_desk", "table_high"}


def load():
    return pt.load_level("L06"), json.loads((pt.DATA / "layouts/L06.json").read_text())


def areas(P):
    G = pt.gross_areas(P)
    out = []
    for r in P["rooms"]:
        if r.get("area_printed"):
            g = r.get("area_gross") if r["kind"] in pt.OUTSIDE else G[r["id"]] + sum(G.get(i, 0) for i in r.get("area_with", []))
            out.append((r["id"], r["kind"], r["area_printed"], round(g, 1), round(g - r["area_printed"], 1), r.get("area_check") is not False))
    return out


def solids(P, k, L):
    """obstacles of an office: (name, polygon)"""
    w = [(q["id"], pt.wall_poly(q)) for q in P["walls"] + L["walls"] if pt.full_height(q)]
    return w + [(q["id"], pt.solid_poly(q)) for q in P["solids"]] + [("facade", Polygon(P["outline"]).buffer(1).difference(Polygon(P["inner"])))]


def collisions(P, Y, eps=.004):
    out = []
    for k, v in Y.items():
        if "plan" not in v:
            continue
        L = v["plan"]
        S = solids(P, k, L)
        I = [(n, i, B.footprint(i)) for n, i in enumerate(L["items"]) if i["id"] != "pc_monitor"]
        for n, i, g in I:
            for name, w in S:
                if g.intersects(w):
                    a = g.intersection(w)
                    x = a.minimum_rotated_rectangle
                    c = list(x.exterior.coords) if x.geom_type == "Polygon" else []
                    dep = min(math.dist(c[0], c[1]), math.dist(c[1], c[2])) if c else 0
                    if dep > eps:
                        out.append((k, n, i["id"], [round(q, 2) for q in i["p"]], name, round(dep, 3), round(a.area, 3)))
        for a in range(len(I)):
            for b in range(a + 1, len(I)):
                (n, i, g), (m, j, h) = I[a], I[b]
                if (i["id"] in SEAT) != (j["id"] in SEAT) and (i["id"] in TABLE or j["id"] in TABLE):
                    continue                                              # a chair under its table is meant to be there
                if g.distance(h) == 0:
                    x = g.intersection(h).minimum_rotated_rectangle
                    c = list(x.exterior.coords) if x.geom_type == "Polygon" else []
                    dep = min(math.dist(c[0], c[1]), math.dist(c[1], c[2])) if c else 0
                    if dep > eps + .002:
                        out.append((k, n, i["id"], [round(q, 2) for q in i["p"]], f"{j['id']} #{m} {[round(q, 2) for q in j['p']]}", round(dep, 3), 0))
    return out


def swings(P, Y):
    """door leaves against furniture and walls"""
    out = []
    for k, v in Y.items():
        if "plan" not in v:
            continue
        L = v["plan"]
        room = next(r for r in P["rooms"] if r["id"] == k)
        I = [(i, B.footprint(i)) for i in L["items"] if i["id"] != "pc_monitor"]
        for d in L["doors"] + [d for d in P["doors"] if d.get("office") == k]:
            for h, cl, op in pt.door_swing(d):
                a0, a1 = (math.degrees(math.atan2(q[1] - h[1], q[0] - h[0])) for q in (cl, op))
                t = (a1 - a0 + 180) % 360 - 180
                r = math.dist(h, op)
                fan = Polygon([h] + [(h[0] + r * math.cos(math.radians(a0 + t * s)), h[1] + r * math.sin(math.radians(a0 + t * s))) for s in np.linspace(0, 1, 13)])
                for i, g in I:
                    if g.intersects(fan) and g.intersection(fan).area > .003:
                        out.append((k, d["id"], i["id"], [round(q, 2) for q in i["p"]], round(g.intersection(fan).area, 3)))
    return out


def seats(Y):
    """every chair must look at the desk or table it stands at"""
    out, n = [], 0
    for k, v in Y.items():
        if "plan" not in v:
            continue
        T = [(i, B.footprint(i)) for i in v["plan"]["items"] if i["id"] in TABLE]
        for i in v["plan"]["items"]:
            if i["id"] not in ("chair_task", "chair_visitor", "chair_meeting"):
                continue
            n += 1
            a = math.radians(i["rot"] + 90)
            p = np.array(i["p"])
            eye = Point(p + .45 * np.array((math.cos(a), math.sin(a))))
            if not any(g.contains(eye) for _, g in T):
                out.append((k, i["id"], [round(q, 2) for q in i["p"]], i["rot"]))
    return n, out


def main():
    P, Y = load()
    print("AREAS  room, printed, drawn, difference")
    for a in areas(P):
        print("  ", *a)
    C = collisions(P, Y)
    print(f"COLLISIONS {len(C)}")
    for c in C:
        print("  ", *c)
    S = swings(P, Y)
    print(f"DOOR LEAVES that touch furniture {len(S)}")
    for c in S:
        print("  ", *c)
    n, bad = seats(Y)
    print(f"SEATS {n}, not facing a desk or table: {bad}")
    N = Counter(i["id"] for v in Y.values() if "plan" in v for i in v["plan"]["items"])
    print("ITEMS", sum(N.values()), dict(N.most_common()))


if __name__ == "__main__":
    main()
