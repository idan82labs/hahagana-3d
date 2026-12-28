"""Dimension chains of the floor plans of Hadas 5: what is measured, and where the chain stands.  Used by the drawings and by the truth (`dims`)."""
import math
import numpy as np
from shapely.geometry import LineString, Point, Polygon


def through(B, s, lay, a, b, solid_columns=False):
    """places where a line from a to b meets wall faces, in metres from a"""
    a, b = np.array(a, float), np.array(b, float); L = math.dist(a, b); q = LineString([a, b]); v = []
    for w in s.walls + lay:
        if w.get("cubicle") or w["kind"] == "parapet": continue
        g = B.rect(w["a"], w["b"], w["t"]).intersection(q)
        if g.length > .02: v += [math.dist(a, p) for p in (g.coords[0], g.coords[-1])]
    for f in s.facade:                                               # curtain walls count from the outer line to the inner face of the mullions
        if f["kind"] == "punched": continue
        u = np.array(f["b"], float) - f["a"]; n = np.array((-u[1], u[0])) / np.linalg.norm(u) * f["depth"]
        for k in (0, 1): g = LineString([np.array(f["a"]) + n * k, np.array(f["b"]) + n * k]).intersection(q); v += [math.dist(a, p) for p in g.coords] if g.geom_type == "Point" else []
    v = sorted(v); out = []
    for p in v:                                                      # faces of two walls that touch are one line
        if out and p - out[-1] < .012: continue
        out.append(p)
    return out


def chains(B, s, lay=()):
    """list of dict(at, ang, pts, ext): pts = measured points along the chain, at = a point on the dimension line, ext = fixed length of the extension lines (mm) or None"""
    C, lv, lay = [], s.level, list(lay); W, H, X, R = B.SE[0], B.NW[1], B.NE[0], B.RE[1]; F = {f["id"]: f for f in s.facade}
    row = lambda pts, at, ang, ext=None: C.append(dict(pts=pts, at=at, ang=ang, ext=ext))
    hor = lambda xs, y, at, ext=None: row([(x, y) for x in sorted(xs)], (0, at), 0, ext); ver = lambda ys, x, at, ext=None: row([(x, y) for y in sorted(ys)], (at, 0), 90, ext)
    def openings(*ids, axis):
        v = []
        for i in ids:
            f = F[i]; a, b = np.array(f["a"], float), np.array(f["b"], float); u = (b - a) / np.linalg.norm(b - a); v += [float((a + u * e)[axis]) for q in f["windows"] + f["doors"] for e in (q["s0"], q["s1"])]
        return v
    gx, gy = [B.GX[k] for k in "123456"], [B.GY[k] for k in "ABCD"]
    if lv == "L05":
        hor([0, 18.80, 23.10, 27.90, B.PLANT[0] - .05, B.PLANT[1] + .05], 0, -1.6); hor([0, W, X], 0, -2.4); ver([0, B.TERRACE[2], 8.60, 15.60, 21.20, 24.30], 0, -1.6); ver([0, H], 0, -2.4); return C
    # south: modules or openings, axes, whole length
    if lv == "L00": hor([0, W] + openings("S_west", "S_east", axis=0) + list(B.ENTRY[:2]), 0, -1.6)
    else: hor([0] + [B.M * k for k in range(1, 31)] + [W], 0, -1.6)
    hor([0, *gx, W], 0, -2.4); hor([0, W, X], 0, -3.2)
    ver([0, H] + openings("W", axis=1), 0, -1.6); ver([0, *gy, H], 0, -2.4); ver([0, H], 0, -3.2)
    row([(x, R if x > 17.1 else H) for x in sorted([0, 17.10, X] + openings("N_wing", "N", axis=0))], (0, 26.0), 0, 3); row([(x, H) for x in [0, *gx, X]], (0, 26.8), 0, 3); row([(0, H), (17.10, H), (X, R)], (0, 27.6), 0, 3)
    row([(X if y <= R else 17.1, y) for y in sorted([0, R, H] + openings("E_wing", axis=1))], (47.0, 0), 90, 3); row([(X, y) for y in [0, *gy, H]], (47.8, 0), 90, 3)
    # along the slanted front
    a = math.degrees(math.atan2(B.U[1], B.U[0])); S = np.array(B.SE); n = math.dist(B.SE, B.NE); row([tuple(S + B.U * k) for k in [0] + [B.M * i for i in range(1, 12)] + [n]], tuple(S - B.IN * 1.2), a)
    # inside, from wall to wall
    def inner(a, b, ang): p = through(B, s, lay, a, b); u = (np.array(b, float) - a) / math.dist(a, b); row([tuple(np.array(a) + u * k) for k in p], a, ang, 1.2)
    inner((0, 5.95), (43.2, 5.95), 0) if lv in ("L01", "L02") else inner((0, 7.35), (43.4, 7.35), 0) if lv == "L00" else inner((0, 10.6), (13.6, 10.6), 0)
    if lv in ("L01", "L02"): inner((0, 19.0), (17.10, 19.0), 0); inner((11.2, 0), (11.2, 24.30), 90) if lv == "L01" else inner((17.4, 0), (17.4, 15.60), 90); inner((29.2, 0), (29.2, 15.60), 90)
    elif lv == "L00": inner((3.0, 0), (3.0, 24.30), 90); inner((0, 19.0), (17.10, 19.0), 0); inner((29.4, 0), (29.4, 15.60), 90); inner((27.9, 11.0), (43.9, 11.0), 0)
    else: inner((1.0, 0), (1.0, 24.30), 90); inner((20.0, 0), (20.0, 15.60), 90)
    inner((13.4, 11.2), (28.0, 11.2), 0)
    if lv == "L00": row([(20.25, 0), (20.25, B.ENTRY[2])], (18.4, 0), 90, 1.2)
    return C


def dims(B, s, lay=()):
    out = []
    for c in chains(B, s, lay):
        u = np.array((math.cos(math.radians(c["ang"])), math.sin(math.radians(c["ang"]))))
        for a, b in zip(c["pts"], c["pts"][1:]):
            l = abs(float((np.array(b) - a) @ u))
            if l > .02: out.append(dict(printed_cm=round(l * 200) / 2, a=[round(float(v), 3) for v in a], b=[round(float(v), 3) for v in (np.array(a) + u * float((np.array(b) - a) @ u))]))
    return out
