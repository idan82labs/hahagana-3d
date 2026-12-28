"""walls - pieces of wall material become walls (centre line and thickness), what is left over becomes columns, piers and stubs."""
import numpy as np
from shapely.geometry import Point, Polygon
from shapely.ops import unary_union
from shapely.prepared import prep

from geom import EMPTY, Frame, group, mitre, multi, opened, polys
from strips import body, strips

SAME = .004            # faces closer than this are one face (m)


def filled(M, g, share=.985):
    a = g.area
    return a <= 1e-9 or M.intersection(g).area >= share * a


def reach(M, fr, s, end, far=.9, eps=2e-5):
    """how far the full thickness of a piece runs on through material beyond its end (m)"""
    u = s["u1"] if end else s["u0"]
    b = fr.box(u, u + far, s["v0"], s["v1"]) if end else fr.box(u - far, u, s["v0"], s["v1"])
    out = far
    for p in polys(b.difference(M)):
        if p.area < eps:
            continue
        a0, a1, _, _ = fr.local(p)
        out = min(out, (a0 - u) if end else (u - a1))
    return max(0.0, out)


def join_line(M, S, same=SAME):
    """pieces on one line with material between them (junctions) become one"""
    out = []
    by = {}
    for s in S:
        by.setdefault(round(s["deg"], 3), []).append(s)
    for deg, L in by.items():
        fr = Frame(deg)
        g = group([s["v0"] for s in L], same)
        for k in np.unique(g):
            Q = [s for s, j in zip(L, g) if j == k]
            h = group([s["v1"] for s in Q], same)
            for m in np.unique(h):
                R = sorted((dict(s) for s, j in zip(Q, h) if j == m), key=lambda s: s["u0"])
                cur = R[0]
                for s in R[1:]:
                    v0, v1 = max(cur["v0"], s["v0"]), min(cur["v1"], s["v1"])
                    if s["u0"] <= cur["u1"] + .003 or filled(M, fr.box(cur["u1"], s["u0"], v0, v1)):
                        a, b = cur["u1"] - cur["u0"], s["u1"] - s["u0"]
                        cur.update(u1=max(cur["u1"], s["u1"]), v0=(cur["v0"] * a + s["v0"] * b) / (a + b), v1=(cur["v1"] * a + s["v1"] * b) / (a + b))
                    else:
                        out.append(cur)
                        cur = s
                out.append(cur)
    return out


def pieces(M, t_min=.03, t_max=.62, tol=.3, noise=.004, same=SAME, slim=1.25):
    """walls of the material M: strips, joined over junctions, led to the far face of what they run into; redundant ones dropped.
    -> (list of pieces with key `keep`, leftover polygons)"""
    S = join_line(M, strips(M, t_min, t_max, tol, noise), same)
    for s in S:
        fr = Frame(s["deg"])
        s["t"] = s["v1"] - s["v0"]
        s["own"] = s["u1"] - s["u0"]                       # length with two free faces
        s["e0"], s["e1"] = reach(M, fr, s, 0), reach(M, fr, s, 1)
        s["f0"], s["f1"] = s["u0"], s["u1"]
        s["u0"] -= s["e0"]
        s["u1"] += s["e1"]
    S.sort(key=lambda s: (-round((s["u1"] - s["u0"]) * min(1, s["own"] / .3), 2), round(s["deg"], 2), round(s["u0"], 2), round(s["v0"], 2)))
    keep, done = [], EMPTY
    for s in S:
        L, t = s["u1"] - s["u0"], s["t"]
        if L < slim * t or s["own"] < .02:
            continue
        g = body(s)
        new = g.difference(done)
        if new.area < .12 * g.area or new.area < .002:     # only the crossing of others
            continue
        # a piece that is nothing but the stretch between two walls across it (their ends) counts, too
        keep.append(s)
        done = done.union(mitre(g, 1e-4))
    rest = [p for p in polys(opened(M.difference(mitre(done, .002)), .008)) if p.area > .002]
    return keep, rest


def wall_of(s):
    fr = Frame(s["deg"])
    m = (s["v0"] + s["v1"]) / 2
    a, b = fr.back([(s["u0"], m), (s["u1"], m)])
    return a, b, s["v1"] - s["v0"]
