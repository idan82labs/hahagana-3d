"""glass - thin lines that run on over long distances: curtain walls, windows in wall gaps, balustrades, slab edges."""
import math

import numpy as np
from shapely.geometry import LineString, Point, Polygon
from shapely.ops import unary_union

from geom import EMPTY, Frame, directions, group, join, polys


def chains(L, least=.6, gap=.13, same=.004, tol=.3, noise=.003, cover=.7):
    """straight lines put together from pieces: [dict(deg, v, u0, u1, fill)]; gaps as wide as a mullion are bridged"""
    if not len(L):
        return []
    D, who = directions(L, tol=tol, least=.2, noise=noise)
    out = []
    for k, (deg, n) in enumerate(D):
        E = L[who == k]
        if n < least:
            continue
        fr = Frame(deg)
        A, B = fr.to(E[:, :2]), fr.to(E[:, 2:])
        v = (A[:, 1] + B[:, 1]) / 2
        lo, hi = np.minimum(A[:, 0], B[:, 0]), np.maximum(A[:, 0], B[:, 0])
        g = group(v, same)
        o = np.argsort(g, kind="stable")
        for idx in np.split(o, np.flatnonzero(np.diff(g[o])) + 1):
            if (hi[idx] - lo[idx]).sum() < least * cover:
                continue
            for a, b in join(np.stack([lo[idx], hi[idx]], 1).tolist(), gap):
                if b - a < least:
                    continue
                m = (lo[idx] >= a - 1e-6) & (hi[idx] <= b + 1e-6)
                iv = join(np.stack([lo[idx][m], hi[idx][m]], 1).tolist(), 1e-3)
                c = sum(q - p for p, q in iv)
                if c >= cover * (b - a):
                    out.append(dict(deg=deg, v=float(np.average(v[idx][m], weights=hi[idx][m] - lo[idx][m] + 1e-6)), u0=a, u1=b, fill=c / (b - a), iv=iv))
    return out


def bands(C, depth=.30, share=.5):
    """parallel chains close to each other: [dict(deg, v0, v1, u0, u1, n, chains)]"""
    out = []
    by = {}
    for c in C:
        by.setdefault(round(c["deg"], 3), []).append(c)
    for deg, L in by.items():
        L.sort(key=lambda c: c["v"])
        up = list(range(len(L)))

        def root(i):
            while up[i] != i:
                up[i] = up[up[i]]
                i = up[i]
            return i
        for i, a in enumerate(L):
            for j in range(i + 1, len(L)):
                b = L[j]
                if b["v"] - a["v"] > depth:
                    break
                o = min(a["u1"], b["u1"]) - max(a["u0"], b["u0"])
                if o > share * min(a["u1"] - a["u0"], b["u1"] - b["u0"]):
                    up[root(j)] = root(i)
        g = {}
        for i, c in enumerate(L):
            g.setdefault(root(i), []).append(c)
        for q in g.values():
            out.append(dict(deg=deg, v0=min(c["v"] for c in q), v1=max(c["v"] for c in q), u0=min(c["u0"] for c in q), u1=max(c["u1"] for c in q), n=len(q), chains=q))
    return out


def framed(b, cross, least=3):
    """a glass front inside a wider bundle of lines: two long lines with ticks from one to the other. -> bands of their own"""
    fr = Frame(b["deg"])
    if not len(cross):
        return []
    A, B = fr.to(cross[:, :2]), fr.to(cross[:, 2:])
    u, lo, hi = (A[:, 0] + B[:, 0]) / 2, np.minimum(A[:, 1], B[:, 1]), np.maximum(A[:, 1], B[:, 1])
    m = (np.abs(A[:, 0] - B[:, 0]) < .01) & (hi - lo > .035) & (hi - lo < .32) & (lo > b["v0"] - .01) & (hi < b["v1"] + .01) & (u > b["u0"] - .05) & (u < b["u1"] + .05)
    u, lo, hi = u[m], lo[m], hi[m]
    v = np.array([c["v"] for c in b["chains"]])
    g = group(v, .006)
    level = {k: float(v[g == k].mean()) for k in np.unique(g)}
    out = []
    for i in level:
        for j in level:
            if not .035 < level[j] - level[i] < .32:
                continue
            t = np.sort(u[(np.abs(lo - level[i]) < .012) & (np.abs(hi - level[j]) < .012)])
            if len(t) < least:
                continue
            P, Q = (join([[c["u0"], c["u1"]] for c, k in zip(b["chains"], g) if k == x], .13) for x in (i, j))
            for p in P:
                for q in Q:
                    a, z = max(p[0], q[0]), min(p[1], q[1])
                    x = t[(t > a - .1) & (t < z + .1)]
                    if z - a > 1.5 and len(x) and len(np.unique(group(x, .09))) >= least:
                        C = [dict(c, u0=max(c["u0"], a), u1=min(c["u1"], z)) for c in b["chains"] if level[i] - .005 < c["v"] < level[j] + .005 and min(c["u1"], z) - max(c["u0"], a) > .3]
                        out.append((len(x), dict(deg=b["deg"], v0=level[i], v1=level[j], u0=a, u1=z, n=len(C), chains=C)))
    keep = []
    for _, q in sorted(out, key=lambda q: -q[0]):
        if not any(min(q["u1"], o["u1"]) - max(q["u0"], o["u0"]) > .2 and min(q["v1"], o["v1"]) - max(q["v0"], o["v0"]) > .01 for o in keep):
            keep.append(q)
    return keep


def stations(b, dots, cross, pad=.10):
    """mullions of a band: from small solid pieces (their centres), else from short lines across it. -> sorted u, 'solid' | 'line' | None"""
    fr = Frame(b["deg"])
    solid = np.zeros(0)
    if len(dots):
        q = fr.to(dots)
        m = (q[:, 1] > b["v0"] - pad) & (q[:, 1] < b["v1"] + pad) & (q[:, 0] > b["u0"] - .1) & (q[:, 0] < b["u1"] + .1)
        if m.sum() >= 2:
            solid = np.sort(q[m, 0])
    if len(cross) and (len(solid) < 2 or b["u1"] - b["u0"] > 4.5 * len(solid)):
        A, B = fr.to(cross[:, :2]), fr.to(cross[:, 2:])
        u, d = (A[:, 0] + B[:, 0]) / 2, np.abs(A[:, 0] - B[:, 0])
        lo, hi = np.minimum(A[:, 1], B[:, 1]), np.maximum(A[:, 1], B[:, 1])
        m = (d < .01) & (hi - lo > .02) & (lo > b["v0"] - pad) & (hi < b["v1"] + pad) & (u > b["u0"] - .1) & (u < b["u1"] + .1)
        if len(solid):                                    # two bits of wall at its ends are no mullions: strokes across the whole band are
            m &= (lo < b["v0"] + .01) & (hi > b["v1"] - .01)
        if m.sum() >= (2 if not len(solid) else 2 * len(solid) + 2):
            def middles(x):
                g = group(x, .09)
                G = [x[g == k] for k in np.unique(g)]
                return np.array([(v.min() + v.max()) / 2 for v in G]), np.array([np.ptp(v) > .015 for v in G])
            x, two = middles(np.sort(u[m]))
            q = np.stack([lo[m], hi[m]], 1)               # a post is one heavy stroke that stands out on both sides, or a little box: the front is as deep as they are
            deep = (q[:, 0] < b["v0"] + .01) & (q[:, 1] > b["v1"] - .01) & (q[:, 1] - q[:, 0] < .4)
            q = q[deep]
            if len(q) >= 3 and len(q) > .6 * len(x) and (np.abs(q - np.median(q, 0)).max(1) < .01).mean() > .6:
                b["posts"] = np.median(q, 0).tolist()
                y, two = middles(np.sort(u[m][deep]))
                if two.mean() > .7 and len(y) > .6 * len(x) and len(y) > 2:      # boxes: strokes between them that are less deep and closer together are the leaves of a door
                    d = np.array([np.abs(np.delete(x, i) - v).min() for i, v in enumerate(x)])
                    x, b["boxes"] = x[(np.abs(x[:, None] - y).min(1) < .05) | (d > .7 * np.median(np.diff(y)))], True
            if len(solid) < 2 or len(x) > 2 * len(solid):
                return x, "line"
    return (solid, "solid") if len(solid) else (np.zeros(0), None)


def chain_of_dims(b, long, share=.6):
    """a chain of dimensions looks like a front with mullions, but at every station a long line comes in from the building and ends on it or goes a little beyond.
    At a real front these lines stop short of it"""
    if not len(long):
        return False
    fr = Frame(b["deg"])
    A, B = fr.to(long[:, :2]), fr.to(long[:, 2:])
    lo, hi = np.minimum(A[:, 1], B[:, 1]), np.maximum(A[:, 1], B[:, 1])
    m = (np.abs(A[:, 0] - B[:, 0]) < .01) & (lo < b["v1"] + .015) & (hi > b["v0"] - .015) & ((hi < b["v1"] + .5) | (lo > b["v0"] - .5))
    u = (A[m, 0] + B[m, 0]) / 2
    st = np.asarray(b["st"])
    return bool(len(u)) and float((np.abs(st[:, None] - u[None]).min(1) < .06).mean()) >= share


def across(L, fr, ua, ub, v0, v1, pad=.05):
    """share of a gap ua..ub that lines along it (inside the band) cover, and how many such lines there are"""
    if not len(L):
        return 0.0, 0, []
    A, B = fr.to(L[:, :2]), fr.to(L[:, 2:])
    m = (np.abs(A[:, 1] - B[:, 1]) < .012) & (np.minimum(A[:, 1], B[:, 1]) > v0 - pad) & (np.maximum(A[:, 1], B[:, 1]) < v1 + pad)
    lo, hi = np.minimum(A[:, 0], B[:, 0])[m], np.maximum(A[:, 0], B[:, 0])[m]
    v = ((A[:, 1] + B[:, 1]) / 2)[m]
    lo, hi = np.maximum(lo, ua), np.minimum(hi, ub)
    ok = hi - lo > .02
    if not ok.any():
        return 0.0, 0, []
    lo, hi, v = lo[ok], hi[ok], v[ok]
    c = sum(b - a for a, b in join(np.stack([lo, hi], 1).tolist(), .13)) / max(1e-9, ub - ua)
    g, n = group(v, .006), []
    for k in np.unique(g):
        q = sum(b - a for a, b in join(np.stack([lo[g == k], hi[g == k]], 1).tolist(), .13))
        if q > .6 * (ub - ua):
            n.append(float(np.median(v[g == k])))
    return c, len(n), n
