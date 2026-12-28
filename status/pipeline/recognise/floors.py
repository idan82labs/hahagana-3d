"""floors - lays the storeys over each other (stairs, lifts, thick walls, columns, outer lines) and finds the frame of the building."""
import math

import cv2
import numpy as np
from scipy.signal import fftconvolve
from shapely import affinity
from shapely.geometry import LineString, Point, Polygon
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


def ways(f, least=.12):
    """directions (0..90) in which the walls of a storey run and their share of all its walls, the strongest first"""
    E = np.array([[*w["a"], *w["b"]] for w in f.walls if w["t"] > .08], float).reshape(-1, 4)
    n = np.hypot(E[:, 2] - E[:, 0], E[:, 3] - E[:, 1])
    a = np.degrees(np.arctan2(E[:, 3] - E[:, 1], E[:, 2] - E[:, 0])) % 90
    out, rest = [], n.copy()
    while rest.sum() > least * n.sum() > 0:
        near = lambda c: np.abs((a - c + 45) % 90 - 45) < .5
        c = max(a[rest > 0], key=lambda c: rest[near(c)].sum())
        m = near(c) & (rest > 0)
        if rest[m].sum() < least * n.sum():
            break
        c = (c + float((((a[m] - c + 45) % 90 - 45) * rest[m]).sum() / rest[m].sum())) % 90
        out.append((c, float(rest[m].sum() / n.sum())))
        rest[m] = 0
    return out


def turns(A, B):
    """by which angles storey B may stand askew to storey A: a house with a wing that is not square, its storeys on a page each, is straightened along one wing on this page and along the other on that one"""
    out = [0.0]
    for a, _ in ways(A):
        for b, _ in ways(B):
            d = (a - b + 45) % 90 - 45
            if all(abs(d - o) > .5 for o in out):
                out.append(d)
    return out


def coarse(A, B, turn=0.0):
    """best quarter turn (and `turn` degrees) and shift that lays storey B over storey A: (score 0..1, Pose)"""
    R = lambda q: rot(q) if not turn else rot(q) @ np.array([[math.cos(math.radians(turn)), -math.sin(math.radians(turn))], [math.sin(math.radians(turn)), math.cos(math.radians(turn))]])
    FA, FB = features(A), features(B)
    ba = unary_union([g for g, _ in FA] + [A.outline]).bounds
    best = None
    a = None
    for q in range(4):
        P = Pose(R(q))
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
            best = (s, Pose(R(q), t))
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
                    s, p = coarse(F[r], F[i])
                    if s < .9:                                 # do they fit at another angle? What counts are the walls that lie on each other then
                        on = lambda p: refine(F[r], F[i], p, sure_scale.get(i, .5) < .9)[1][2]
                        s, p = max([(s, p), *(coarse(F[r], F[i], d) for d in turns(F[r], F[i])[1:])], key=lambda c: on(c[1]))
                    info["_"][i, r] = s, p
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


def askew(F, P):
    """pages that were straightened along another wing of the house than most: {level: angle on its sheet of the walls that run along the axes on the others}. Such a page is to be read again"""
    at = {i: math.degrees(math.atan2(P[i].R[1, 0], P[i].R[0, 0])) for i in F}
    off = lambda i, j: (at[j] - at[i] + 45) % 90 - 45           # what runs along the axes on page j has this direction on page i
    main = max(F, key=lambda j: sum(F[i].outline.area for i in F if abs(off(i, j)) < .5))
    return {i: (off(i, main) - F[i].sh.turn) % 90 for i in F if abs(off(i, main)) >= .5}


def through(F, P, role):
    """lifts, stairs and columns go through the building: what one storey shows clearly and another one lacks at the same place, although walls stand there as they
    should, is looked for again there. A word (lift, stairs) in a closed room without the shape counts as well.
    -> ({level: dict(lifts, flights, columns)} in metres of its sheet, for the second look; [dict(level, at (of that sheet), what, other)] that does not fit)"""
    more, odd = {}, []
    ids = sorted((i for i in F if role.get(i) != "roof"), key=order)
    want = lambda i: more.setdefault(i, dict(lifts=[], flights=[], columns=[]))
    A = {i: math.degrees(math.atan2(P[i].R[1, 0], P[i].R[0, 0])) for i in F}
    back = lambda i: Pose(P[i].R.T / P[i].k, -(P[i].t @ P[i].R) / P[i].k)      # building -> sheet
    for i in ids:
        f, inv = F[i], back(i)
        here = Pose(inv.R, inv.t)
        in_ = lambda g: f.outline.intersection(g).area > .9 * g.area
        for j in sorted((j for j in ids if j != i), key=lambda j: abs(ids.index(j) - ids.index(i))):
            move = Pose(here.R @ P[j].R * P[j].k, here.R @ P[j].t + here.t)
            turn = A[j] - A[i]
            for l in F[j].lifts:
                g = move.geom(l["car"])
                if l.get("hint") or not in_(g) or any(g.intersection(o).area > .2 * g.area for o in [*(l_["car"] for l_ in f.lifts), *(h["poly"] for h in want(i)["lifts"])]):
                    continue
                round_ = [LineString([a, b]).buffer(.75, cap_style=2).difference(g) for a, b in zip(list(g.exterior.coords)[:-1], list(g.exterior.coords)[1:])]
                held = sum(f.M.intersection(q).length > .8 * math.sqrt(g.area) for q in round_)
                clear = f.M.intersection(g).area < .12 * g.area and not any(g.contains(Point(t["at"])) and t["kind"] not in (None, "lift", "shaft") for t in f.labels)
                if held >= 3 and clear:
                    fr = l["front"]
                    want(i)["lifts"].append(dict(poly=g, c=move(l["c"]), deg=(l["front"]["deg"] + turn) % 180, size=(1.5, 1.5), front=[move(q) for q in fr["fr"].back([(fr["ua"], fr["v0"]), (fr["ub"], fr["v0"]), (fr["ua"], fr["v1"])])], ang=fr["ang"] + turn, hint=j))
                else:
                    odd.append(dict(level=i, at=move(l["c"]), what="lift", other=j))
            for t in F[j].stairs:
                G = [move.geom(q["poly"]) for q in t["flights"]]
                g = unary_union(G)
                if any(q.get("hint") for q in t["flights"]) or not in_(g) or any(g.buffer(.3).intersection(q["poly"]).area > .2 * q["poly"].area for o in [*f.stairs, dict(flights=want(i)["flights"])] for q in o["flights"]):
                    continue
                clear = f.M.intersection(g).area < .08 * g.area and not any(g.convex_hull.contains(Point(q["at"])) and q["kind"] not in (None, "stairs", "lift") for q in f.labels)
                held = f.M.intersection(g.convex_hull.buffer(.5)).length > .5 * g.convex_hull.length
                if clear and held:
                    for q in t["flights"]:
                        fr = Frame(q["deg"])
                        e = move(fr.back([(q["u0"], q["v"][0]), (q["u1"], q["v"][0]), (q["u0"], q["v"][-1])]))
                        want(i)["flights"].append(dict(ends=e, n=len(q["v"]), going=q["going"], poly=move.geom(q["poly"]), hint=j))
                else:
                    odd.append(dict(level=i, at=np.array(g.centroid.coords[0]), what="stairs", other=j))
            for p in F[j].free_columns:
                g = move.geom(p)
                if not in_(g) or any(g.distance(q) < .1 for q in [*f.free_columns, *want(i)["columns"]]) or any(g.intersection(q).area > .3 * g.area for q in f.columns):
                    continue
                if f.M.intersection(g).area > .7 * g.area or edged(f.sh.lines, g) > .6:
                    want(i)["columns"].append(g)
                elif not any(o["what"] == "column" and o["level"] == i and math.dist(o["at"], g.centroid.coords[0]) < .5 for o in odd):
                    odd.append(dict(level=i, at=np.array(g.centroid.coords[0]), what="column", other=j))
    one = {}
    for o in odd:                                                 # the nearest storey that shows it
        if not any(q["what"] == o["what"] and math.dist(q["at"], o["at"]) < .7 for q in one.get(o["level"], [])):
            one.setdefault(o["level"], []).append(o)
    return {i: h for i, h in more.items() if any(h.values())}, [o for q in one.values() for o in q]


def edged(L, g):
    """share of the edge of g that is drawn"""
    if not len(L):
        return 0.0
    x0, y0, x1, y1 = g.bounds
    m = (np.minimum(L[:, 0], L[:, 2]) < x1 + .05) & (np.maximum(L[:, 0], L[:, 2]) > x0 - .05) & (np.minimum(L[:, 1], L[:, 3]) < y1 + .05) & (np.maximum(L[:, 1], L[:, 3]) > y0 - .05)
    ink = unary_union([LineString([e[:2], e[2:]]).buffer(.015) for e in L[m]] or [Polygon()])
    return g.exterior.intersection(ink).length / g.exterior.length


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


def along(L, p, q, near=(-.15, .55)):
    """share of the way p-q (outer face, the floor on its left) along which two lines or more run side by side: the faces of a wall, the panes of a window"""
    if not len(L):
        return 0.0
    u, D = unit(q - p), L[:, 2:] - L[:, :2]
    n = np.array([-u[1], u[0]])
    v, s = ((L[:, :2] + L[:, 2:]) / 2 - p) @ n, np.sort(np.stack([(L[:, :2] - p) @ u, (L[:, 2:] - p) @ u], 1), 1)
    m = (np.abs(D @ n) < .03 * np.hypot(*D.T) + 1e-6) & (v > near[0]) & (v < near[1])
    v, s, x = v[m], s[m], np.arange(.05, math.dist(p, q), .1)
    on = [v[(s[:, 0] < y + .02) & (s[:, 1] > y - .02)] for y in x]
    return sum(len(w) > 1 and np.ptp(w) > .04 for w in on) / max(1, len(x))


def cut_short(plans, lines, roles, least=4.0):
    """parts of a storey that the next one lacks, and whether the drawing of that one goes on there: then a wall was not found. A terrace explains it, and so does paper that is empty.
    lines {level: function -> the lines of its sheet in the frame of the building}. -> {level: [dict(than, area, share, at, drawn, a, b, t: the longest outer wall there)]}"""
    out, ids = {}, [i for i in sorted(plans, key=order) if roles.get(i) != "roof"]
    full = lambda P: Polygon(P["outline"]).buffer(0)
    r2 = lambda p: [round(float(v), 2) for v in p]
    for a, b in zip(ids[:-1], ids[1:]):
        for lack, than in ((b, a), (a, b)):
            P, O = plans[lack], full(plans[than])
            air = unary_union([Polygon(q["poly"]).buffer(.35) for q in P["rooms"] if q["kind"] in ("terrace", "roof") or q["kind"].startswith("balcony") or q.get("open_air")] or [Polygon()])
            G = [g.buffer(.6) for g in polys(O.difference(full(P).union(air)).buffer(-.6)) if g.buffer(.6).area > least]
            if not G:
                continue
            L, c = lines[lack](), np.asarray(ccw(O, 6, .01))
            T = [w["t"] for w in plans[than]["walls"] if w["kind"] == "ext_solid"]
            t = round(float(np.median(T)), 2) if T else .3
            for g in G:
                E = []                                            # the pieces of the outer line of the larger storey, the floor on their left
                for p, q in zip(c, np.roll(c, -1, 0)):
                    e = LineString([p, q]).intersection(g.buffer(.15))
                    for x in (np.asarray(h.coords)[[0, -1]] for h in getattr(e, "geoms", [e]) if h.geom_type == "LineString" and h.length > 1):
                        E.append(x if (x[1] - x[0]) @ (q - p) > 0 else x[::-1])
                if not E:
                    continue                                      # a hole in the middle: not the outer wall
                n = [math.dist(*e) for e in E]
                p, q = E[int(np.argmax(n))]
                m = np.array([p[1] - q[1], q[0] - p[0]]) / math.dist(p, q) * t / 2
                out.setdefault(lack, []).append(dict(than=than, area=round(g.area, 1), share=round(g.area / O.area, 4), at=r2(g.representative_point().coords[0]),
                                                     drawn=round(float(np.average([along(L, *e) for e in E], weights=n)), 2), a=r2(p + m), b=r2(q + m), t=t))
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


def climbs(plans, roles):
    """a stair that turns goes on upwards: its first flight stands above the first flight of the storey below. Where one drawing says otherwise (an arrow that ends at the other flight, a word beside it),
    most storeys decide, the roof least of all. -> [(storey, stair)] that were turned"""
    mid = lambda f, i: np.mean(f["treads"][i], 0)
    at = lambda t: np.mean([p for f in t["flights"] for r in f["treads"] for p in r], 0)
    S, out = [], []                                               # by place, not by name: a stair house on the roof may take in the lobby and be called after another corner
    for lv in sorted(plans, key=order):
        for t in plans[lv]["stairs"]:
            F = t["flights"]
            if len(F) == 2 and min(len(f["treads"]) for f in F) > 1 and np.dot(F[0]["up"], F[1]["up"]) < -.95:
                L = next((L for L in S if math.dist(at(L[-1][2]), at(t)) < 1), None)
                if L is None:
                    S.append(L := [])
                L.append((.1 if roles.get(lv) == "roof" else t.get("sure") or .5, lv, t))
    alike = lambda a, b: math.dist(mid(a["flights"][0], 0), mid(b["flights"][0], 0)) < math.dist(mid(a["flights"][0], 0), mid(b["flights"][1], -1))
    for L in S:
        best = max(L, key=lambda q: round(sum(w for w, _, t in L if alike(q[2], t)), 6))[2]      # the lowest of equals
        for _, lv, t in L:
            if not alike(best, t) and np.dot(best["flights"][0]["up"], t["flights"][0]["up"]) > .95:
                t["flights"] = [{**f, "treads": f["treads"][::-1], "up": [-v for v in f["up"]]} for f in t["flights"][::-1]]
                t["direction_up"], t["sure"] = t["flights"][0]["up"], min(t.get("sure") or .5, .8)
                if t.get("rails"):
                    t["rails"] = [r[::-1] for r in t["rails"]]
                out.append((lv, t["id"]))
    return out


def flush(plans, near=.10, least=.5):
    """an outer line less than 10 cm beside the one of the storey below is drawn over it: noise of the drawings would become a ledge around the building.
    The outer face of the wall goes along, its inner face stays. -> [(storey, how far, where)] of what was moved more than 2 cm"""
    ids, told = sorted(plans, key=order), []
    r3 = lambda p: [round(float(v), 3) for v in p]
    for a, b in zip(ids[:-1], ids[1:]):
        low, P = np.array(plans[a]["outline"], float), plans[b]
        ring = np.array(P["outline"], float)
        E = []                                                    # edges of this storey: (start, end, direction, normal outwards, how far it goes)
        for p, q in zip(ring, np.roll(ring, -1, 0)):
            u, L, best = unit(q - p), math.dist(p, q), None
            n = np.array([u[1], -u[0]])
            for x, y in zip(low, np.roll(low, -1, 0)) if L >= least else ():
                if math.dist(x, y) < least or unit(y - x) @ u < .99999:
                    continue
                s0, s1 = sorted(((x - p) @ u, (y - p) @ u))
                d = float(((x + y) / 2 - (p + q) / 2) @ n)
                if min(s1, L) - max(s0, 0) > .5 * L and (best is None or abs(d) < abs(best)):
                    best = d
            E.append((p, q, u, n, best if best is not None and 2e-4 < abs(best) < near else 0.0))
        if not any(e[4] for e in E):
            continue

        def move(p):
            """a point on the outer line goes with it; at a corner both sides count"""
            p, on = np.array(p, float), []
            for x, y, u, n, d in E:
                if abs((p - x) @ n) < .004 and -.005 < (p - x) @ u < math.dist(x, y) + .005 and not any(abs(o[0] @ u) > .999 and (o[2] or not d) for o in on):
                    on = [o for o in on if abs(o[0] @ u) <= .999] + [(u, n, d)]
            if len(on) == 1:
                return p + on[0][1] * on[0][2]
            if len(on) >= 2:
                return p + np.linalg.solve(np.array([on[0][1], on[1][1]]), [on[0][2], on[1][2]])
            return p
        new = [r3(move(p)) for p in ring]
        if not Polygon(new).is_valid or abs(Polygon(new).area - Polygon(ring).area) > .03 * Polygon(ring).area:
            continue
        clean = lambda r: [p for p, q in zip(r, r[-1:] + r[:-1]) if math.dist(p, q) > .002]     # a step that is gone leaves its corner twice
        P["outline"] = clean(new)
        if (P.get("slab") or {}).get("outer"):
            P["slab"]["outer"] = clean([r3(move(p)) for p in P["slab"]["outer"]])
        for f in P["facade"]:
            x, y = np.array(f["a"], float), np.array(f["b"], float)
            m, u = (x + y) / 2, unit(y - x)
            e = next((e for e in E if e[4] and e[2] @ u > .999 and abs((m - e[0]) @ e[3]) < .004 and 0 < (m - e[0]) @ e[2] < math.dist(e[0], e[1])), None)
            ends = [move(x), move(y)]
            if e is not None:
                ends = [q if abs((q - e[0]) @ e[3] - e[4]) < .002 else p + e[3] * e[4] for p, q in zip((x, y), ends)]
            by, L = float((ends[0] - x) @ u), math.dist(*ends)
            f["a"], f["b"] = r3(ends[0]), r3(ends[1])
            if abs(by) > 5e-4:
                fit = lambda v: round(min(max(v - by, 0.0), L), 3)
                f["stations"] = [fit(v) for v in f["stations"]]
                for w in f["windows"]:
                    w["s0"], w["s1"] = fit(w["s0"]), fit(w["s1"])
        for w in P["walls"]:
            x, y, t = np.array(w["a"], float), np.array(w["b"], float), w["t"]
            u, m = unit(y - x), (x + y) / 2
            for p, q, v, n, d in E:
                if d and abs(u @ v) > .99999 and abs((m - p) @ n + t / 2) < .006 and -.01 < (m - p) @ v < math.dist(p, q) + .01 and t + d > .04:
                    w["a"], w["b"], w["t"] = r3(x + n * d / 2), r3(y + n * d / 2), round(t + d, 3)
                    for o in P["doors"]:
                        if o.get("wall") == w["id"]:
                            for k in ("c", "hinge", "open_to", "hinge2", "open_to2"):
                                if o.get(k):
                                    o[k] = r3(np.array(o[k]) + n * d / 2)
                    break
        told += [(b, abs(e[4]), r3((e[0] + e[1]) / 2)) for e in E if abs(e[4]) > .02]
    return told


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
