"""strips - wall material (any polygon) -> straight pieces: two parallel edges with material between them.

A piece is a dict: deg (direction), u0, u1 (along), v0, v1 (across, v0 < v1) in the turned frame of that direction."""
import numpy as np
from shapely.geometry import LineString, Polygon
from shapely.ops import unary_union

from geom import EMPTY, Frame, directions, group, join, length, mitre, multi, polys, rect, ring_edges

T_MIN, T_MAX = .03, .62


def pairs(E, fr, t_min=T_MIN, t_max=T_MAX, least=.02):
    """E: directed edges of one direction, material on the left. -> [(u0, u1, v0, v1)] of the material between facing edges"""
    A, B = fr.to(E[:, :2]), fr.to(E[:, 2:])
    fwd = B[:, 0] > A[:, 0]                                # material above (+v) if the edge runs with the direction
    lo, hi = np.minimum(A[:, 0], B[:, 0]), np.maximum(A[:, 0], B[:, 0])
    v = (A[:, 1] + B[:, 1]) / 2
    x = np.unique(np.round(np.r_[lo, hi], 4))
    if len(x) < 2:
        return []
    x = x[np.r_[True, np.diff(x) > .0015]]
    out = []
    o = np.argsort(v)
    lo, hi, v, fwd = lo[o], hi[o], v[o], fwd[o]
    for a, b in zip(x[:-1], x[1:]):
        m = np.flatnonzero((lo < (a + b) / 2) & (hi > (a + b) / 2))
        below = None
        for i in m:
            if fwd[i]:
                below = v[i]
            elif below is not None:
                if t_min <= v[i] - below <= t_max:
                    out.append((a, b, below, v[i]))
                below = None
    return out


def merge(P, tol=.0025, gap=.002):
    """pieces with the same faces that touch each other become one"""
    if not P:
        return []
    P = np.array(P)
    out = []
    g0 = group(P[:, 2], tol)
    for k in np.unique(g0):
        Q = P[g0 == k]
        g1 = group(Q[:, 3], tol)
        for j in np.unique(g1):
            R = Q[g1 == j]
            w = R[:, 1] - R[:, 0]
            v0, v1 = float((R[:, 2] * w).sum() / w.sum()), float((R[:, 3] * w).sum() / w.sum())
            out += [(a, b, v0, v1) for a, b in join(R[:, :2].tolist(), gap)]
    return out


def strips(M, t_min=T_MIN, t_max=T_MAX, tol=.3, noise=.004):
    """all straight pieces of the material M: [dict(deg, u0, u1, v0, v1)]"""
    E = ring_edges(M)
    if not len(E):
        return []
    D, who = directions(E, tol=tol, noise=noise)
    out = []
    for k, (deg, L) in enumerate(D):
        e = E[who == k]
        if len(e) < 2:
            continue
        fr = Frame(deg)
        for a, b, v0, v1 in merge(pairs(e, fr, t_min, t_max)):
            if b - a > .02:
                out.append(dict(deg=deg, u0=float(a), u1=float(b), v0=v0, v1=v1))
    return out


def body(s):
    return Frame(s["deg"]).box(s["u0"], s["u1"], s["v0"], s["v1"])
