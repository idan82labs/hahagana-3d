"""measure - a recognised plan against the true one (both in the same frame): walls, doors, rooms."""
import math

import numpy as np
from shapely.geometry import Point, Polygon
from shapely.ops import unary_union

from geom import polys, rect


def doors(P):
    return P["doors"] + [d for f in P["facade"] for d in f.get("doors", [])]


def solid(o):
    return Polygon(o["poly"]) if o.get("poly") else Point(o["c"]).buffer(o["r"])


def mass(P, low=False):
    W = [rect(w["a"], w["b"], w["t"]) for w in P["walls"] if (low or (w.get("h") or 9) >= 2.5) and w["kind"] != "parapet"]
    return unary_union([g.buffer(1e-4, join_style=2) for g in W + [solid(o) for o in P["solids"]]])


def compare(P, T, near=.15, list_=False):
    """P recognised, T true"""
    A, B = mass(P), mass(T)
    out = dict(wall_right=A.intersection(B.buffer(.02, join_style=2)).area / max(1e-9, B.area), wall_found=B.intersection(A.buffer(.02, join_style=2)).area / B.area, wall_false=A.difference(B.buffer(.02, join_style=2)).area / B.area)
    D, E = doors(P), doors(T)
    used, off, miss = set(), [], []
    for t in E:
        c = sorted((math.dist(d["c"], t["c"]), i) for i, d in enumerate(D) if i not in used)
        if c and c[0][0] < near and abs(D[c[0][1]]["w"] - t["w"]) < .12:
            used.add(c[0][1])
            off.append(c[0][0])
        else:
            miss.append((t["id"], t["kind"], t["c"], t["w"], c and round(c[0][0], 2)))
    out.update(doors=len(off) / max(1, len(E)), doors_false=len(D) - len(used), door_off=float(np.median(off)) if off else None)
    R, S = [r for r in P["rooms"] if r["area_poly"] > .3], [r for r in T["rooms"] if r["area_poly"] > .3]
    G = [Polygon(r["poly"], r.get("holes")).buffer(0) for r in R]
    ok, kind, lost, wrong = 0, 0, [], []
    for t in S:
        g = Polygon(t["poly"], t.get("holes")).buffer(0)
        j = max(((g.intersection(h).area / g.union(h).area, i) for i, h in enumerate(G)), default=(0, None))
        if j[0] > .85:
            ok += 1
            same = R[j[1]]["kind"].split("_")[0] == t["kind"].split("_")[0]
            kind += same
            if not same:
                wrong.append((t["id"], t["kind"], R[j[1]]["kind"]))
        else:
            lost.append((t["id"], t["kind"], round(g.area, 1), round(j[0], 2)))
    out.update(rooms=ok / max(1, len(S)), kinds=kind / max(1, ok), rooms_n=(len(R), len(S)))
    # positions: distance of recognised wall faces from the true ones, along the outline of the material
    e = [B.exterior.distance(Point(p)) if B.geom_type == "Polygon" else min(q.exterior.distance(Point(p)) if not q.interiors else q.boundary.distance(Point(p)) for q in polys(B)) for g in polys(A) for p in g.exterior.coords[:-1]]
    e = [x for x in e if x < .1]
    out["corner_off"] = float(np.median(e)) if e else None
    if list_:
        out.update(missing_doors=miss, false_doors=[(d["id"], d["kind"], d["c"], d["w"]) for i, d in enumerate(D) if i not in used], lost_rooms=lost, wrong_kinds=wrong, false_walls=[(round(q.area, 2), [round(v, 2) for v in q.representative_point().coords[0]]) for q in polys(A.difference(B.buffer(.02, join_style=2))) if q.area > .02], missing_walls=[(round(q.area, 2), [round(v, 2) for v in q.representative_point().coords[0]]) for q in polys(B.difference(A.buffer(.02, join_style=2))) if q.area > .02])
    return out


def show(r):
    f = lambda v: f"{v:.3f}" if isinstance(v, float) else str(v)
    print("  " + "  ".join(f"{k} {f(v)}" for k, v in r.items() if not isinstance(v, list)))
    for k, v in r.items():
        if isinstance(v, list) and v:
            print(f"    {k} ({len(v)}): " + "; ".join(map(str, v[:14])))
