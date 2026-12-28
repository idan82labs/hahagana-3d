"""floors - lays the storeys over each other (stairs, lifts, thick walls, columns, outer lines) and finds the frame of the building."""
import math

import cv2
import numpy as np
from scipy.signal import fftconvolve
from shapely import affinity
from shapely.geometry import Point, Polygon
from shapely.ops import unary_union

from geom import Frame, ccw, polys, rect, unit
from units import order

RES = .10


def rot(q):
    """turn by q quarter turns, exact"""
    c, z = [(1, 0), (0, 1), (-1, 0), (0, -1)][q % 4]
    return np.array([[c, -z], [z, c]], float)


class Pose:
    """sheet metres -> building metres: p = k R p + t"""

    def __init__(s, R=np.eye(2), t=(0, 0), k=1.0):
        s.R, s.t, s.k = np.asarray(R, float), np.asarray(t, float), float(k)

    def __call__(s, p):
        return s.k * np.asarray(p, float) @ s.R.T + s.t

    def after(s, o):
        """first o, then s"""
        return Pose(s.R @ o.R, s.k * s.R @ o.t + s.t, s.k * o.k)

    def geom(s, g):
        m = s.k * s.R
        return affinity.affine_transform(g, [m[0, 0], m[0, 1], m[1, 0], m[1, 1], s.t[0], s.t[1]])


def features(f):
    """what stands through all storeys: [(polygon, weight)]"""
    out = [(rect(w["a"], w["b"], w["t"]), 1.0 if w["t"] > .165 else .35) for w in f.walls if w["t"] > .08]
    out += [(l["car"], 1.2) for l in f.lifts]
    out += [(q["poly"], 1.2) for t in f.stairs for q in t["flights"]]
    out += [(p, 2.5) for p in f.free_columns]
    return out


def picture(F, pose, x0, y0, W, H):
    im = np.zeros((H, W), np.float32)
    for g, w in F:
        for p in polys(pose.geom(g)):
            q = np.round(((np.asarray(p.exterior.coords)[:, :2] - (x0, y0)) / RES - .5) * 256).astype(np.int32)
            m = np.zeros((H, W), np.uint8)
            x, y, w_, h_ = cv2.boundingRect(np.round(q / 256).astype(np.int32))
            cv2.fillPoly(m, [q], 1, shift=8)
            im = np.maximum(im, m * w)
    return im


def coarse(A, B):
    """best quarter turn and shift that lays storey B over storey A: (score 0..1, Pose)"""
    FA, FB = features(A), features(B)
    ba = unary_union([g for g, _ in FA] + [A.outline]).bounds
    best = None
    a = None
    for q in range(4):
        P = Pose(rot(q))
        bb = unary_union([P.geom(g) for g, _ in FB] + [P.geom(B.outline)]).bounds
        W, H = int((max(ba[2] - ba[0], 0)) / RES) + 3, int((ba[3] - ba[1]) / RES) + 3
        if a is None:
            a = picture(FA, Pose(), ba[0], ba[1], W, H)
            a = cv2.GaussianBlur(a, (0, 0), 1.2)
        w, h = int((bb[2] - bb[0]) / RES) + 3, int((bb[3] - bb[1]) / RES) + 3
        b = cv2.GaussianBlur(picture(FB, P, bb[0], bb[1], w, h), (0, 0), 1.2)
        c = fftconvolve(a, b[::-1, ::-1], mode="full")
        j, i = np.unravel_index(int(c.argmax()), c.shape)
        k = float(c[j, i]) / math.sqrt(float((a * a).sum()) * float((b * b).sum()) + 1e-9)
        # share of the smaller one that is covered counts more than the likeness of the whole
        small = float(c[j, i]) / max(1e-9, min(float((a * a).sum()), float((b * b).sum())))
        t = np.array([ba[0] + (i - w + 1) * RES - bb[0], ba[1] + (j - h + 1) * RES - bb[1]])
        s = .5 * k + .5 * min(1, small)
        if best is None or s > best[0]:
            best = (s, Pose(rot(q), t))
    return best


def faces(f, pose):
    """faces of straight walls and columns: for both main directions arrays of (position across, from, to)"""
    out = {}
    for w in f.walls:
        a, b = pose(w["a"]), pose(w["b"])
        u = unit(b - a)
        deg = round(math.degrees(math.atan2(u[1], u[0])) % 180, 1) % 180
        fr = Frame(deg)
        p, q = fr.to(a), fr.to(b)
        t = w["t"] * pose.k
        if w["t"] < .08 or w.get("new"):
            continue
        for v in (-t / 2, t / 2):
            out.setdefault(deg, []).append((p[1] + v, min(p[0], q[0]), max(p[0], q[0]), 1 if v > 0 else -1, w["t"]))
    for g in [*f.free_columns, *(l["car"] for l in f.lifts)]:
        x0, y0, x1, y1 = pose.geom(g).bounds
        if x1 - x0 < 3 and y1 - y0 < 3:
            out.setdefault(0.0, []).extend([(y0, x0, x1, -1, y1 - y0), (y1, x0, x1, 1, y1 - y0)])
            out.setdefault(90.0, []).extend([(-x0, y0, y1, 1, x1 - x0), (-x1, y0, y1, -1, x1 - x0)])
    return {k: np.array(v) for k, v in out.items()}


def refine(A, B, pose, free_scale=False, reach=.30):
    """moves (and scales) storey B so that the faces of its walls lie on those of A. -> (Pose, matches [n], median error, length)"""
    fa = faces(A, Pose())
    info = (0, None, 0.0)
    for step, r in enumerate((reach, .15, .08, .05, .05)):
        fb = faces(B, pose)
        rows, y, w = [], [], []
        for deg, V in fb.items():
            U = next((u for d, u in fa.items() if abs((d - deg + 90) % 180 - 90) < .25), None)
            if U is None:
                continue
            fr = Frame(deg)
            for v, p, q, side, t in V:
                o = np.minimum(U[:, 2], q) - np.maximum(U[:, 1], p)
                m = (np.abs(U[:, 0] - v) < r) & (o > .15) & (U[:, 3] == side) & (np.abs(U[:, 4] - t) < .06)
                if not m.any():
                    continue
                i = np.flatnonzero(m)[np.argmin(np.abs(U[m, 0] - v))]
                c = fr.back([[(max(p, U[i, 1]) + min(q, U[i, 2])) / 2, v]])[0]
                rows.append((fr.n[0], fr.n[1], fr.n @ c, left_dot(fr.n, c)))
                y.append(U[i, 0] - v)
                w.append(min(3.0, float(o[i])))
        if len(y) < 4:
            break
        X, y, w = np.array(rows), np.array(y), np.array(w)
        cols = [0, 1] + ([2] if free_scale and step >= 1 else [])
        keep = np.ones(len(y), bool)
        for _ in range(4):                                     # what does not follow the others is a wall that is not the same
            sol, *_ = np.linalg.lstsq(X[keep][:, cols] * w[keep, None], y[keep] * w[keep], rcond=None)
            e = np.abs(X[:, cols] @ sol - y)
            lim = max(.004, 2.5 * float(np.median(e[keep])))
            k2 = e < lim
            if k2.sum() < 4 or (k2 == keep).all():
                break
            keep = k2
        dk = float(sol[2]) if len(cols) > 2 else 0.0
        D = Pose(np.eye(2), sol[:2], 1 + dk)
        pose = D.after(pose)
        info = (int(keep.sum()), float(np.median(e[keep])), float(w[keep].sum()))
    return pose, info


def left_dot(n, c):
    return -n[1] * c[0] + n[0] * c[1]


def align(F, sure_scale, say=print):
    """F {level: Floor}; sure_scale {level: 0..1}. -> ({level: Pose into the frame of the reference}, reference, {level: info})"""
    ids = list(F)
    rich = lambda i: sum(w["own"] for w in F[i].walls if w["t"] > .15) + 6 * len(F[i].lifts) + 6 * len(F[i].stairs) + 2 * len(F[i].free_columns)
    ref = max(ids, key=lambda i: (sure_scale.get(i, .5) >= .9, rich(i)))
    P, info = {ref: Pose()}, {ref: dict(ref=ref, score=1.0, n=None, error=0.0, k=1.0)}
    todo = [i for i in ids if i != ref]
    while todo:
        best = None
        for i in todo:
            for r in ([ref] if len(P) == 1 else list(P)):
                if (i, r) in info.setdefault("_", {}):
                    s, p = info["_"][i, r]
                else:
                    s, p = info["_"][i, r] = coarse(F[r], F[i])
                if best is None or s > best[0] + (.0 if r == ref else .08):
                    best = (s, i, r, p)
        s, i, r, p = best
        loose = sure_scale.get(i, .5) < .9
        q, (n, e, L) = refine(F[r], F[i], p, loose)
        P[i] = P[r].after(q)
        info[i] = dict(ref=r, score=round(s, 3), n=n, error=e, length=L, k=q.k)
        todo.remove(i)
        say(f"  {i} on {r}: likeness {s:.2f}, {n} wall faces, middle difference {(e or 0) * 1000:.1f} mm" + (f", scale x {q.k:.5f}" if loose else ""))
    info.pop("_", None)
    return P, ref, info


def main_side(F, P, role):
    """direction (degrees in the reference frame) of the longest straight front, the building above it"""
    best = {}
    for i, f in F.items():
        if role.get(i) not in ("office", None) and any(role.get(j) in ("office", None) for j in F):
            continue
        c = np.asarray(ccw(P[i].geom(f.outline), 6, .01))
        rows = []
        for a, b in zip(c, np.roll(c, -1, 0)):
            L = math.dist(a, b)
            if L > .5:
                u = (b - a) / L
                rows.append((math.degrees(math.atan2(u[1], u[0])) % 360, float(left_dot(u, a)), L))
        for d, v, L in rows:
            n = sum(l for e, w, l in rows if abs((e - d + 180) % 360 - 180) < .3 and abs(w - v) < .6)
            best[round(d, 1)] = max(best.get(round(d, 1), (0, 0)), (n, d))
    if not best:
        return 0.0
    top = max(n for n, _ in best.values())
    near = [d for n, d in best.values() if n > .985 * top]      # equal fronts: the one that needs least turning
    d = min(near, key=lambda d: abs((d + 180) % 360 - 180))
    q = round(d / 90) * 90
    return float(q % 360) if abs(d - q) < .02 else d


def frame_of(F, P, role, axis=None):
    """Pose from the reference frame into the frame of the building: +x along the main front, origin in the lower left corner"""
    d = main_side(F, P, role) if axis is None else float(axis)
    q = round(d / 90)
    R = rot(-q) if abs(d - 90 * q) < 1e-9 else np.array([[math.cos(math.radians(d)), math.sin(math.radians(d))], [-math.sin(math.radians(d)), math.cos(math.radians(d))]])
    T = Pose(R)
    U = unary_union([T.after(P[i]).geom(f.outline) for i, f in F.items()])
    x0, y0, _, _ = U.bounds
    return Pose(R, (-x0, -y0)), d


def stack(plans):
    """how well things stand above each other: for every pair of storeys that follow each other. plans {level: plan dict}"""
    out = []
    ids = sorted(plans, key=order)
    for a, b in zip(ids[:-1], ids[1:]):
        A, B = plans[a], plans[b]
        row = dict(a=a, b=b)
        for key, get in (("lifts", lambda p: [np.mean(e["car"], 0) for e in p["elevators"]]), ("stairs", lambda p: [np.mean(t["poly"], 0) for t in p["stairs"]]),
                         ("columns", lambda p: [np.array(o["c"]) if o.get("c") else np.mean(o["poly"], 0) for o in p["solids"] if o["kind"] == "column"])):
            X, Y = get(A), get(B)
            D = []
            for x in X:
                m = min((math.dist(x, y) for y in Y), default=9)
                D.append(m)
            near = [d for d in D if d < .5]
            row[key] = dict(n=[len(X), len(Y)], together=len(near), off=round(float(np.median(near)), 3) if near else None, worst=round(max(near), 3) if near else None, alone=[[round(float(v), 2) for v in x] for x, d in zip(X, D) if d >= .5])
        W = [unary_union([rect(w["a"], w["b"], w["t"]) for w in p["walls"] if w["kind"] in ("core", "mamad", "shaft")] or [Polygon()]) for p in (A, B)]
        m = min(W[0].area, W[1].area)
        row["core"] = round(W[0].intersection(W[1]).area / m, 3) if m > .5 else None
        out.append(row)
    return out


def overruns(plans, roles):
    """the head of a lift shaft on the roof: no landing, only the box above the car. It takes its place from the storey below"""
    ids = sorted(plans, key=order)
    for a, b in zip(ids[:-1], ids[1:]):
        A, B = plans[a], plans[b]
        if roles.get(b) != "roof":
            continue
        have = [np.mean(e["car"], 0) for e in B["elevators"]]
        for e in A["elevators"]:
            c = np.mean(e["car"], 0)
            if any(math.dist(c, h) < 1 for h in have):
                continue
            r = next((r for r in B["rooms"] if r["kind"] == "shaft" and Polygon(r["poly"]).contains(Point(c))), None)
            if r is None:
                continue
            B["rooms"].remove(r)
            m = Point(np.mean(e["door"], 0))
            w = min(B["walls"], key=lambda w: Polygon(rect(w["a"], w["b"], w["t"])).distance(m), default=None)
            B["elevators"].append({"id": e["id"], "shaft": r["poly"], "car": e["car"], "door": e["door"], "wall": w and w["id"], "overrun": True, "sure": .9})


def recessed(plans):
    """a glass front that stands back under the storey above it is `recessed`"""
    ids = sorted(plans, key=order)
    for i, a in enumerate(ids[:-1]):
        top = Polygon((plans[ids[i + 1]].get("slab") or {}).get("outer") or plans[ids[i + 1]]["outline"]).buffer(.05)
        for f in plans[a]["facade"]:
            p, q = np.array(f["a"]), np.array(f["b"])
            u = unit(q - p)
            n = np.array([u[1], -u[0]])                            # outwards: the floor lies on the left
            P = [p + (q - p) * x + n * .45 for x in (.15, .5, .85)]
            if f["kind"] == "curtain" and all(top.contains(Point(x)) for x in P):
                f["kind"] = "recessed"
