#!/usr/bin/env python3
"""Compares recognised plans with exact ones: one table, one JSON, one picture per floor (missing red, extra blue).

    python3 status/pipeline/plantest/compare.py TRUTH_DIR RESULT_DIR [L01 …] [--out DIR] [--fit-scale] [--as L01=L00] [--quiet]

Both folders hold status-plan/1 files (DIR/data/plan, DIR/plan or DIR itself; layouts/ and levels.json beside them are used when there).
  python3 …/compare.py buildings/hadas5/truth buildings/hadas5            python3 …/compare.py status/data/plan SOME/data/plan
The result is first put onto the truth as one rigid body, the same move for all floors (turn, mirror and shift are reported; what a single floor is
off on top of that is reported per floor and NOT taken away).  Scale is never corrected, only reported (--fit-scale takes it away, too).

How things are counted
  walls     walls of the plan without rails, parapets, cubicles; door and window openings and columns of both sides are taken out first, so it does not
            matter whether a wall runs through its doors.  IoU = area in both / area in either.  missing / extra = metres of centre line of one side that
            no wall (or column) of the other side covers within 3 cm.  t = mean thickness error, pos = mean offset of the axes.
  inner     partitions and doors inside offices (in the exact plans they stand in layouts/, key "plan", not in walls): neither missing nor extra, but
            counted in a column of their own: metres found / metres drawn, doors found / drawn
  doors     nearest pairs up to .5 m; position error = distance of the middles; turn = hinge at the right jamb and opening to the right side; height within 3 cm; lift doors
            are not counted, a lift door that is there a second time as a common door is extra
  windows   windows of punched walls, pairs along the wall up to .5 m; width error in cm; c = missed ones that stand there as a piece of curtain wall;
            sill+head = found ones whose two heights are right (6 cm)
  facade    metres of each kind of front found (.4 m, 5 degrees); depth = mean error of its thickness; mullions = stations within 6 cm, posts inside a
            door opening or at its sides do not count (the module and the drawing may differ there)
  rooms     outlines that cross themselves are named; pairs with IoU >= .5, median area error in % of the exact area (wrong = more than 4 %); numbers, kinds of the matched ones; names exact (a number
            in a field of its own belongs to the name; in brackets: the name is in there
            with something more, for example both languages in one string); in = extra ones that lie inside an exact office
  columns   pairs up to .3 m; stairs, lifts: pairs with IoU >= .4, r = number of risers, d = direction up; outline: distance of the two outlines in cm
  fittings  pans, urinals, basins, kitchen counters, fridges of the same sort up to .35 m, turn within 14 degrees
"""
import json, math, re, sys
from pathlib import Path
import numpy as np
import shapely
from scipy.ndimage import distance_transform_edt, map_coordinates
from scipy.optimize import least_squares, linear_sum_assignment
from shapely import affinity
from shapely.geometry import LineString, Point, Polygon

HERE = Path(__file__).resolve().parent; sys.path.insert(0, str(HERE))
KIND = dict(corridor="corridor", lobby="lobby", management="office", office="office", retail="retail", cafe="retail", mamad="shelter", wc_m="wc", wc_f="wc", wc_acc="wc", wc="wc", stairs="stairs", shaft="shaft", utility="utility", balcony_shared="terrace", balcony_assigned="terrace", terrace="terrace", meeting="meeting", elevator="lift")
FIT = dict(wc_pan="pan", urinal="urinal", basin_counter="basin", basin_acc="basin", basin="basin", kitchen_counter="counter", fridge="fridge")
GROUP = dict(core="concrete", mamad="concrete", shaft="block", demising="block", partition="partition", wc="partition", ext_solid="outer", partition_glass="glass", parapet="parapet")
norm = lambda s: "".join(c for c in str(s or "").lower().replace("״", '"').replace("”", '"').replace("׳", "'") if c.isalnum())
unit = lambda a, b: (np.array(b, float) - a) / max(1e-9, math.dist(a, b))


def poly(p):
    q = Polygon(p) if len(p) > 2 else Polygon(); return q if q.is_valid else q.buffer(0)


def union(G):
    """on a grid of 0.1 mm: without it the tiny turn of the alignment (edges that nearly coincide) can make a whole wall disappear"""
    return shapely.union_all(list(G), grid_size=1e-4)


def rect(a, b, t):
    a, b = np.array(a, float), np.array(b, float); u = unit(a, b); v = np.array((-u[1], u[0])) * t / 2; return Polygon([a - v, b - v, b + v, a + v])


solid = lambda q: Point(q["c"]).buffer(q["r"], 32) if "r" in q else poly(q["poly"])


# ------------------------------------------------------------------ files
def folder(d):
    d = Path(d); return next((q for q in (d / "data/plan", d / "plan", d) if list(q.glob("L*.json"))), None)


def load(d):
    """{level: plan}, every plan with its layouts "plan" added under _lay"""
    f = folder(d)
    if not f: raise SystemExit(f"no plans in {d}")
    out = {}
    for p in sorted(f.glob("[BL][0-9]*.json"), key=lambda p: (-1 if p.stem[0] == "B" else 1) * int(re.sub(r"\D", "", p.stem))):
        if "review" in p.stem: continue
        P = json.loads(p.read_text())
        if "walls" not in P: continue
        g = f.parent / "layouts" / p.name; L = json.loads(g.read_text()) if g.exists() else {}; P["_lay"] = [v["plan"] for v in L.values() if isinstance(v, dict) and v.get("plan")]; out[p.stem] = P
    return out


class Floor:
    """what is compared, moved by the affine matrix m = (a, b, c, d, e, f): x' = a x + c y + e, y' = b x + d y + f"""
    def __init__(s, P, m=(1, 0, 0, 1, 0, 0)):
        a, b, c, d, e, f = m; k = math.sqrt(abs(a * d - b * c)); s.P = P; mv = s.mv = lambda p, a=a, b=b, c=c, d=d, e=e, f=f: (a * p[0] + c * p[1] + e, b * p[0] + d * p[1] + f); ring = lambda r: [mv(p) for p in r]
        lay = P.get("_lay", []); s.walls = [dict(w, a=mv(w["a"]), b=mv(w["b"]), t=w["t"] * k, inner=i) for i, L in ((0, P["walls"]), (1, [w for q in lay for w in q.get("walls", [])])) for w in L if math.dist(w["a"], w["b"]) > .01]
        s.solids = [(q, solid(dict(q, **({"c": mv(q["c"]), "r": q["r"] * k} if "r" in q else {"poly": ring(q["poly"])})))) for q in P.get("solids", [])]
        s.runs = [dict(r, a=mv(r["a"]), b=mv(r["b"]), k=k) for r in P.get("facade", []) if math.dist(r["a"], r["b"]) > .05]
        dr = lambda q, more: dict(q, c=mv(q["c"]), w=q["w"] * k, hinge=mv(q["hinge"]) if q.get("hinge") else None, open_to=mv(q["open_to"]) if q.get("open_to") else None, **more)
        s.doors = [dr(q, dict(inner=0)) for q in P.get("doors", [])] + [dr(q, dict(inner=1)) for v in lay for q in v.get("doors", [])] + [dr(q, dict(inner=0, facade=1)) for r in P.get("facade", []) for q in r.get("doors", [])]
        s.rooms = [dict(r, g=Polygon(ring(r["poly"]), [ring(h) for h in r.get("holes", []) or []]).buffer(0)) for r in P.get("rooms", []) if len(r.get("poly", [])) > 2]
        s.crossing = [r["id"] for r in P.get("rooms", []) if len(r.get("poly") or []) > 2 and not Polygon(ring(r["poly"]), [ring(h) for h in r.get("holes", []) or []]).is_valid] # repaired here, but not by everybody who reads the file
        s.stairs = [dict(q, g=poly(ring(q["poly"])), land=poly(ring(q["landing"])) if q.get("landing") else None, foot=mv(np.mean(q["flights"][0]["treads"][0], 0)) if q.get("flights") and q["flights"][0].get("treads") else None, up=[mv(np.add(q["poly"][0], q.get("direction_up") or (0, 0))), mv(q["poly"][0])]) for q in P.get("stairs", [])]; s.lifts = [dict(q, g=poly(ring(q["shaft"])), dc=np.mean([mv(p) for p in q["door"]], 0) if q.get("door") else None) for q in P.get("elevators", [])]
        s.fix = [dict(k=FIT[i["id"]], id=i.get("uid") or i["id"], p=mv(i["p"]), d=unit(mv((0, 0)), mv((math.cos(math.radians(i.get("rot", 0))), math.sin(math.radians(i.get("rot", 0))))))) for i in P.get("fixtures", []) if i["id"] in FIT]
        s.outline = poly(ring(P["outline"])) if P.get("outline") else Polygon()
        s.windows = []
        for r in s.runs:
            if r["kind"] != "punched": continue
            u = unit(r["a"], r["b"]); n = np.array((-u[1], u[0])) * r.get("depth", .3) * k / 2 * (1 if a * d - b * c > 0 else -1)
            for w in r.get("windows", []): p, q = (np.array(r["a"]) + u * w[e] * k + n for e in ("s0", "s1")); s.windows.append(dict(c=(p + q) / 2 - n, w=math.dist(p, q), a=p, b=q, t=r.get("depth", .3) * k, sill=w.get("sill"), head=w.get("head")))
        W = {w["id"]: w for w in s.walls}; s.holes = []
        for q in s.doors:
            w = W.get(q.get("wall")); r = next((r for r in s.runs if any(e["id"] == q.get("id") for e in r.get("doors", []))), None) if q.get("facade") else None; u = unit(r["a"], r["b"]) if r else unit(w["a"], w["b"]) if w else np.array((1., 0)); t = (r.get("depth", .3) if r else w["t"] if w else .2) + .3; c = np.array(q["c"]); s.holes.append(rect(c - u * q["w"] / 2, c + u * q["w"] / 2, t)); q["u"] = u
        s.holes += [rect(w["a"], w["b"], w["t"] + .3) for w in s.windows]
        s.real = [w for w in s.walls if w["kind"] != "parapet" and not w.get("cubicle") and not (w.get("h") and w["h"] < 2.15) and not (w["kind"] == "wc" and w["t"] < .045)]; s.cols = union([g for q, g in s.solids if q.get("kind", "column") == "column"] or [Polygon()])
        s.mass = union([rect(w["a"], w["b"], w["t"]) for w in s.real] or [Polygon()]); s.inner = union([rect(w["a"], w["b"], w["t"]) for w in s.real if w["inner"]] or [Polygon()]); s.other = union([g for q, g in s.solids if q.get("kind", "column") != "column"] or [Polygon()])


# ------------------------------------------------------------------ alignment
def border(F):
    """points on the edges of all walls, columns and the outline, every 10 cm"""
    g = union([F.mass, F.cols, F.other]); L = [q for p in getattr(g, "geoms", [g]) if p.geom_type == "Polygon" for q in (p.exterior, *p.interiors)] + ([F.outline.exterior] if not F.outline.is_empty else [])
    return np.concatenate([[q.interpolate(t).coords[0] for t in np.arange(0, q.length, .1)] for q in L if q.length > .1] or [np.zeros((0, 2))])


def raster(p, x0, y0, W, H, res):
    m = np.zeros((H, W), np.uint8); i = np.round((p - (x0, y0)) / res).astype(int); k = (i[:, 0] >= 0) & (i[:, 1] >= 0) & (i[:, 0] < W) & (i[:, 1] < H); m[i[k, 1], i[k, 0]] = 1; return m


def ways(F):
    """the main directions of the walls of some floors, degrees modulo 90: every one that holds a tenth of their length"""
    a = [(math.degrees(math.atan2(w["b"][1] - w["a"][1], w["b"][0] - w["a"][0])) % 90, math.dist(w["a"], w["b"])) for f in F for w in f.real if math.dist(w["a"], w["b"]) > .3]; h = np.zeros(90)
    for v, l in a: h[int(v) % 90] += l
    k = h + np.roll(h, 1) + np.roll(h, -1); out = []
    for i in np.argsort(-k):
        if k[i] < .1 * h.sum() or k[i] <= 0: break
        off = lambda v: (v - i - .5 + 45) % 90 - 45
        if all(abs(off(o)) > 4 for o in out): out.append((i + .5 + sum(off(v) * l for v, l in a if abs(off(v)) < 1.6) / max(1e-9, sum(l for v, l in a if abs(off(v)) < 1.6))) % 90)
    return out[:3]


def align(T, R, with_scale=False):
    """the move of the result that puts it onto the truth: coarse by correlation of the wall edges in eight positions (and in as many more for every other direction in which wings stand: a recognised plan
    may lie along any of them), then by least squares; T, R: lists of Floors of the same levels"""
    A, B = [border(f) for f in T], [border(f) for f in R]; keep = [i for i in range(len(A)) if len(A[i]) > 50 and len(B[i]) > 50]
    if not keep: return dict(m=(1, 0, 0, 1, 0, 0), turn=0, mirror=False, shift=[0, 0], scale=1., rest=None, note="nothing to align")
    A, B = [A[i] for i in keep], [B[i] for i in keep]; res = .15; lo = np.min([p.min(0) for p in A], 0) - 1; c0 = np.mean([p.mean(0) for p in B], 0); size = max(np.max([p.max(0) for p in A], 0) - lo) + 2; reach = max(max(np.ptp(p, axis=0)) for p in B) * 1.1 + 2; n = int((size + reach) * 1.5 / res) + 1
    FA = [np.fft.rfft2(distance_blur(raster(p, *lo, n, n, res))) for p in A]
    wa, wb = ways([T[i] for i in keep]), ways([R[i] for i in keep]); cand = []
    for mir in (1, -1):
        more = [0.]
        for v in ((x - mir * y) % 90 for x in wa for y in wb): all(abs((v - o + 45) % 90 - 45) > 1 for o in more) and more.append(v)
        for q in range(4 * len(more)):
            z = math.radians(more[q // 4] + 90 * (q % 4)); c, s = ((1, 0, -1, 0)[q], (0, 1, 0, -1)[q]) if q < 4 else (math.cos(z), math.sin(z)); M = np.array(((c, -s), (s, c))) @ np.diag((mir, 1)); P = [(p - c0) @ M.T for p in B]; l2 = np.min([p.min(0) for p in P], 0); cor = sum(np.fft.irfft2(f * np.conj(np.fft.rfft2(raster(p, *l2, n, n, res).astype(np.float32))), (n, n)) for f, p in zip(FA, P)); k = np.unravel_index(cor.argmax(), cor.shape); v = cor[k] * (1.0001 if mir > 0 and q == 0 else 1)
            sh = np.array([(k[1] if k[1] < n / 2 else k[1] - n) * res, (k[0] if k[0] < n / 2 else k[0] - n) * res]); cand.append((v, M, lo - l2 + sh))
    cand.sort(key=lambda q: -q[0]); best = cand[0]
    _, M, t = best; res = .025; D = []
    for p in A:
        l = p.min(0) - 1.5; h = p.max(0) + 1.5; w, H = np.ceil((h - l) / res).astype(int) + 1; dense = np.concatenate([p + d for d in ((0, 0),)]); D.append((distance_transform_edt(raster(dense, *l, w, H, res) == 0).astype(np.float32) * res, l))
    # the border points are 10 cm apart: distances are taken from the full lines
    D = [line_distance(f, l0) for f, l0 in zip([T[i] for i in keep], D)]
    P = [(p - c0) @ M.T + t for p in B]; cen = np.mean([p.mean(0) for p in P], 0); x = np.zeros(4); P = [p[:: max(1, len(p) // 4000)] for p in P]
    def move(p, x): c, s = math.cos(x[2]), math.sin(x[2]); return (p - cen) @ np.array(((c, s), (-s, c))) * (1 + x[3]) + cen + x[:2]
    def dist(x): return np.concatenate([map_coordinates(d, ((move(p, x) - l) / res).T[::-1], order=1, mode="nearest") for p, (d, l) in zip(P, D)])
    def solve(x, caps, free):
        g = (1, 1, 20, 20); f = lambda y: np.array([y[free.index(i)] / g[i] if i in free else x[i] for i in range(4)])
        for cap in caps: x = f(least_squares(lambda y: np.minimum(dist(f(y)), cap), [x[i] * g[i] for i in free], x_scale=.05, diff_step=1e-3, max_nfev=60).x)
        return x
    # size of the result: free fit, begun at its own size and at the size that makes the boxes equal; it is only reported unless asked for
    box = float(np.median([np.linalg.norm(np.ptp(a, axis=0)) / np.linalg.norm(np.ptp(p, axis=0)) for a, p in zip(A, P)])) - 1; tries = [solve(np.array((0, 0, 0, k)), (1.0, .4, .15, .06), [0, 1, 2, 3]) for k in ([0., box] if abs(box) > .002 else [0.])]; big = min(tries, key=lambda y: np.minimum(dist(y), .1).mean()); scale = 1 + big[3]
    x = big if with_scale else solve(np.array((*big[:3], 0.)), (.4, .15, .06, .04) if abs(big[3]) < .004 else (1.0, .4), [0, 1, 2])
    c, s = math.cos(x[2]) * (1 + x[3]), math.sin(x[2]) * (1 + x[3]); Q = np.array(((c, -s), (s, c))) @ M; o = np.array(((c, -s), (s, c))) @ (t - cen) + cen + x[:2] - Q @ c0; m = (Q[0, 0], Q[1, 0], Q[0, 1], Q[1, 1], o[0], o[1]); mir = np.linalg.det(Q) < 0
    d = dist(x); own = []
    for i, (p, (g, l)) in enumerate(zip(P, D)):                                # what each floor is off on top of the common move
        y = np.zeros(2)
        for cap in (.5, .15, .05): y = least_squares(lambda y: np.minimum(map_coordinates(g, ((move(p, x) + y - l) / res).T[::-1], order=1, mode="nearest"), cap), y, x_scale=.05, diff_step=1e-3, max_nfev=40).x
        own.append([round(float(v), 3) for v in y])
    off = [[0, 0]] * len(T)
    for i, v in zip(keep, own): off[i] = v
    return dict(m=m, turn=round(math.degrees(math.atan2(Q[1, 0], Q[0, 0])) if not mir else math.degrees(math.atan2(Q[1, 0], Q[0, 0])), 3), mirror=bool(mir), shift=[round(float(v), 3) for v in o], scale=round(float(scale), 5), near=round(float((d < .03).mean()), 3), floors=off)


def distance_blur(m):
    """broad edges, so that the coarse search does not need the exact turn"""
    d = distance_transform_edt(m == 0); return np.clip(1 - d / 3, 0, 1).astype(np.float32)


def line_distance(F, D):
    import cv2
    d, l = D; res = .025; m = np.zeros(d.shape, np.uint8); g = union([F.mass, F.cols, F.other]); R = [q for p in getattr(g, "geoms", [g]) if p.geom_type == "Polygon" for q in (p.exterior, *p.interiors)] + ([F.outline.exterior] if not F.outline.is_empty else [])
    for q in R: cv2.polylines(m, [np.round((np.array(q.coords) - l) / res * 16).astype(np.int32)], True, 1, 1, cv2.LINE_8, 4)
    return distance_transform_edt(m == 0).astype(np.float32) * res, l


# ------------------------------------------------------------------ one floor
def pairs(cost, limit):
    """best pairs with a cost of at most `limit`; cost = matrix"""
    if not cost.size: return []
    c = np.where(cost <= limit, cost, 1e6); return [(i, j) for i, j in zip(*linear_sum_assignment(c)) if c[i, j] < 1e6]


def samples(w, step=.05): L = math.dist(w["a"], w["b"]); n = max(1, round(L / step)); u = unit(w["a"], w["b"]); return np.array(w["a"]) + np.outer((np.arange(n) + .5) * L / n, u), L / n


def walls(T, R):
    """metres of T that R covers, with thickness and offset where covered; and the same the other way round"""
    cut = union(T.holes + R.holes + [T.cols.buffer(.02), R.cols.buffer(.02)]); shapely.prepare(cut); inn = [F.inner.buffer(.03, join_style=2) for F in (T, R)]; plain = lambda F: union([rect(w["a"], w["b"], w["t"]) for w in F.real if not w["inner"]] or [Polygon()])
    a, b = plain(T).difference(cut), plain(R).difference(cut); a, b = a.difference(inn[1].difference(b)), b.difference(inn[0].difference(a)); i, un = a.intersection(b).area, a.union(b).area
    out = dict(iou=round(i / un, 4) if un else None, area_true=round(a.area, 2), area_found=round(b.area, 2), missing_area=round(a.difference(b).area, 2), extra_area=round(b.difference(a).area, 2)); cov = {}
    for name, X, Y in (("missing", T, R), ("extra", R, T)):
        g = union([Y.mass, Y.cols, Y.other]).buffer(.03, join_style=2); shapely.prepare(g); tot = mis = it = im = kind = off = th = n = th25 = 0; bad, by = [], {}
        for w in X.real:
            p, dl = samples(w); free = ~shapely.contains_xy(cut, p[:, 0], p[:, 1]); hit = shapely.contains_xy(g, p[:, 0], p[:, 1]); m = free & ~hit; bad += [(p[q[0]], p[q[-1]], dl, w["inner"]) for q in np.split(np.flatnonzero(m), np.flatnonzero(np.diff(np.flatnonzero(m)) > 1) + 1) if len(q)]
            if w["inner"]: it += free.sum() * dl; im += m.sum() * dl; continue
            tot += free.sum() * dl; mis += m.sum() * dl; k = GROUP.get(w["kind"], w["kind"]); by.setdefault(k, [0, 0]); by[k][0] += free.sum() * dl; by[k][1] += m.sum() * dl
            if name == "missing" and (free & hit).any():
                q = p[free & hit]; u = unit(w["a"], w["b"]); D = np.full(len(q), 9.); TT = np.zeros(len(q)); KK = np.zeros(len(q), bool)
                for v in Y.real:
                    e = unit(v["a"], v["b"])
                    if abs(e[0] * u[1] - e[1] * u[0]) > .14: continue
                    t = (q - v["a"]) @ e; o = np.abs((q - v["a"]) @ np.array((-e[1], e[0]))); ok = (t > -.05) & (t < math.dist(v["a"], v["b"]) + .05) & (o < v["t"] / 2 + .04) & (o < D); D[ok] = o[ok]; TT[ok] = v["t"]; KK[ok] = GROUP.get(v["kind"], v["kind"]) == k
                ok = D < 9; n += ok.sum() * dl; off += D[ok].sum() * dl; th += np.abs(TT[ok] - w["t"]).sum() * dl; th25 += (np.abs(TT[ok] - w["t"]) <= .025).sum() * dl; kind += KK[ok].sum() * dl
        cov[name] = bad; out[f"{name}_m"] = round(mis, 1); out["true_m" if name == "missing" else "found_m"] = round(tot, 1); out[f"{name}_by"] = {k: [round(v, 1) for v in q] for k, q in by.items()}
        if name == "missing": out.update(inner_m=[round(it - im, 1), round(it, 1)], t_err_cm=round(th / n * 100, 2) if n else None, t_ok=round(th25 / n, 3) if n else None, pos_err_cm=round(off / n * 100, 2) if n else None, kind_ok=round(kind / n, 3) if n else None)
    return out, a, b, cov


def doors(T, R):
    A = [d for d in T.doors if d["kind"] != "elevator"]; B = [d for d in R.doors if d["kind"] != "elevator"]; C = np.array([[math.dist(a["c"], b["c"]) for b in B] for a in A]).reshape(len(A), len(B)); lim = np.array([[max(.5, a["w"] / 2) for b in B] for a in A]).reshape(len(A), len(B)); M = pairs(np.where(C <= lim, C, 9e5), 9); e = [C[i, j] for i, j in M]; w = [abs(A[i]["w"] - B[j]["w"]) for i, j in M]; turn = [0, 0]
    for i, j in M:
        a, b = A[i], B[j]
        if not a["hinge"] or a.get("hinge2") or a["kind"] in ("sliding",): continue
        turn[1] += 1
        if b["hinge"] and b["open_to"]: ha, hb = np.array(a["hinge"]) - a["c"], np.array(b["hinge"]) - b["c"]; oa, ob = np.array(a["open_to"]) - a["hinge"], np.array(b["open_to"]) - b["hinge"]; turn[0] += (ha @ a["u"]) * (hb @ a["u"]) > 0 and oa @ ob > .5 * np.linalg.norm(oa) * np.linalg.norm(ob)
    hit, got = {i for i, _ in M}, {j for _, j in M}; inn = [i for i in range(len(A)) if A[i]["inner"]]; lost = [i for i in range(len(A)) if i not in hit and not A[i]["inner"]]; lift = [d["c"] for d in T.doors if d["kind"] == "elevator"]; more = [j for j in range(len(B)) if j not in got and not B[j]["inner"]]; two = lambda d: bool(d.get("hinge2")) or d["kind"] == "double"; cub = lambda d: d.get("leaf") == "cubicle"
    return dict(true=len(A) - len(inn), found=len(A) - len(inn) - len(lost), missed=len(lost), extra=len(more), inner=[sum(i in hit for i in inn), len(inn)], lift_again=sum(any(math.dist(B[j]["c"], c) < .4 for c in lift) for j in more), pos_cm=round(np.mean(e) * 100, 1) if e else None, pos_max_cm=round(max(e) * 100, 1) if e else None, width_cm=round(np.mean(w) * 100, 1) if w else None, turn=turn, heights=[sum(abs((B[j].get("h") or 0) - A[i]["h"]) < .03 for i, j in M if A[i].get("h")), sum(bool(A[i].get("h")) for i, _ in M)], double=[sum(two(A[i]) == two(B[j]) for i, j in M), len(M)], missed_ids=[A[i]["id"] for i in lost], extra_ids=[B[j]["id"] for j in more], cubicles=[sum(cub(A[i]) for i in hit), sum(map(cub, A))]), [(a["c"], i in hit) for i, a in enumerate(A)], [B[j]["c"] for j in more]


def windows(T, R):
    A, B = T.windows, R.windows; C = np.array([[math.dist(a["c"], b["c"]) for b in B] for a in A]).reshape(len(A), len(B)); M = pairs(C, .5); e = [C[i, j] for i, j in M]; w = [abs(A[i]["w"] - B[j]["w"]) for i, j in M]; z = [max(abs((A[i].get(k) or 0) - (B[j].get(k) or 0)) for k in ("sill", "head")) for i, j in M]; hit, got = {i for i, _ in M}, {j for _, j in M}; gl = union([LineString([r["a"], r["b"]]).buffer(.35) for r in R.runs if r["kind"] != "punched"] or [Polygon()])
    return dict(true=len(A), found=len(M), missed=len(A) - len(M), extra=len(B) - len(M), as_curtain=sum(i not in hit and gl.contains(Point(A[i]["c"])) for i in range(len(A))), pos_cm=round(np.mean(e) * 100, 1) if e else None, width_cm=round(np.mean(w) * 100, 1) if w else None, heights_ok=sum(v < .06 for v in z)), [(a["c"], i in hit) for i, a in enumerate(A)], [b["c"] for j, b in enumerate(B) if j not in got]


def facade(T, R):
    """metres of front of the right kind, depth of the front, mullions; a door takes the place of the posts of the module, so posts inside a door opening and at its sides do not count, neither way"""
    glass = lambda r: r["kind"] != "punched"; tot = ok = right = 0; dep = []
    for r in T.runs:
        p, dl = samples(dict(a=r["a"], b=r["b"]), .1); u = unit(r["a"], r["b"]); hit = np.zeros(len(p), bool); same = np.zeros(len(p), bool)
        for q in R.runs:
            e = unit(q["a"], q["b"])
            if e @ u < .996: continue
            s = (p - q["a"]) @ e; o = np.abs((p - q["a"]) @ np.array((-e[1], e[0]))); g = (s > -.1) & (s < math.dist(q["a"], q["b"]) + .1) & (o < .4); hit |= g; same |= g & (glass(q) == glass(r)); fit = glass(q) == glass(r) and r.get("depth") and q.get("depth") and g.sum(); fit and dep.append((abs(q["depth"] * q["k"] - r["depth"]), g.sum() * dl))
        tot += len(p) * dl; ok += hit.sum() * dl; right += same.sum() * dl
    free = gates(T); A, B = [p for p in posts(T, True) if free(p[0])], [p for p in posts(R) if free(p)]          # the place along the front counts; how deep the front stands shows in the outline
    C = np.array([[abs((b - a) @ u) if math.dist(a, b) < .25 else 9 for b in B] for a, u in A]).reshape(len(A), len(B)); M = pairs(C, .15); e = [C[i, j] for i, j in M]; L = sum(q for _, q in dep)
    return dict(true_m=round(tot, 1), found_m=round(ok, 1), right_kind_m=round(right, 1), depth_cm=round(sum(v * q for v, q in dep) / L * 100, 1) if L else None, depth_max_cm=round(max(v for v, _ in dep) * 100, 1) if dep else None, mullions=len(A), mullions_found=sum(v <= .06 for v in e), mullions_extra=len(B) - len(M), mullion_cm=round(np.mean(e) * 100, 1) if e else None)


def gates(T):
    """a test: does this post stand clear of the shop doors?"""
    gate = []
    for r in T.runs:
        for d in r.get("doors", []) if r["kind"] != "punched" else []: a, u = np.array(r["a"]), unit(r["a"], r["b"]); x = (np.array(T.mv(d["c"])) - a) @ u; gate.append((a, u, d.get("s0", x - d["w"] / 2), d.get("s1", x + d["w"] / 2)))
    return lambda p: not any(s0 - .08 < (p - a) @ u < s1 + .08 and abs((p - a) @ np.array((-u[1], u[0]))) < .3 for a, u, s0, s1 in gate)


def posts(F, way=False):
    """places of the mullions; way: with the direction of their front"""
    P = [(np.array(r["a"]) + unit(r["a"], r["b"]) * s * r["k"], unit(r["a"], r["b"])) for r in F.runs if r["kind"] != "punched" for s in r.get("stations", [])]; return P if way else [p for p, _ in P]


def rooms(T, R):
    A, B = T.rooms, R.rooms; I = np.array([[a["g"].intersection(b["g"]).area for b in B] for a in A]).reshape(len(A), len(B)); ar = lambda L: np.array([q["g"].area for q in L]); J = I / np.maximum(ar(A)[:, None] + ar(B)[None] - I, 1e-9) if A and B else I; M = [(i, j) for i, j in pairs(1 - J, .5)]; err = [abs(B[j]["g"].area / A[i]["g"].area - 1) * 100 for i, j in M]
    named = [(i, j) for i, j in M if A[i].get("name_he") and A[i]["kind"] != "shaft"]; numb = [(i, j) for i, j in M if A[i].get("no") or A[i].get("tag")]; pr = [(i, j) for i, j in M if A[i].get("area_printed")]
    name = lambda q: (norm(q.get("name_he")), norm(q.get("name")), norm(f"{q.get('name_he') or q.get('name') or ''}{q.get('no') or ''}"))      # a number in a field of its own belongs to the name
    he = sum(norm(A[i]["name_he"]) in name(B[j]) or norm(B[j].get("name_he")) == norm(A[i].get("name_en")) != "" for i, j in named); en = sum(norm(A[i].get("name_en")) == norm(B[j].get("name_en")) for i, j in named); no = sum(norm(B[j].get("no") or B[j].get("tag")) in (norm(A[i].get("no")), norm(A[i].get("tag"))) and bool(B[j].get("no") or B[j].get("tag")) for i, j in numb)
    inside = sum(any(norm(A[i].get(k)) and norm(A[i].get(k)) in norm(B[j].get(q)) for k in ("name_he", "name_en") for q in ("name_he", "name_en", "name")) for i, j in named)
    kd = sum(KIND.get(A[i]["kind"], A[i]["kind"]) == KIND.get(B[j]["kind"], B[j]["kind"]) for i, j in M); ap = sum(abs(float(B[j].get("area_printed") or 0) - A[i]["area_printed"]) < .06 for i, j in pr); hit, got = {i for i, _ in M}, {j for _, j in M}; off = [i for i in range(len(A)) if A[i]["kind"] == "office"]
    return dict(true=len(A), found=len(M), crossing=R.crossing, missed=[A[i]["id"] for i in range(len(A)) if i not in hit], extra=[B[j]["id"] for j in range(len(B)) if j not in got], inside_office=sum(any(A[i]["kind"] == "office" and i in hit and A[i]["g"].intersection(B[j]["g"]).area > .9 * B[j]["g"].area for i in range(len(A))) for j in range(len(B)) if j not in got), area_err_median=round(float(np.median(err)), 2) if err else None, area_err_max=round(max(err), 1) if err else None, area_wrong=sum(v > 4 for v in err), areas=[f"{A[i]['id']}: {A[i]['g'].area:.1f} -> {B[j]['g'].area:.1f}" for (i, j), v in zip(M, err) if v > 4], area_within_2pct=sum(v <= 2 for v in err), names_he=[he, len(named)], names_inside=[inside, len(named)], names_en=[en, len(named)], numbers=[no, len(numb)], kinds=[kd, len(M)], printed_area=[ap, len(pr)], offices=[sum(i in hit for i in off), len(off)],
                wrong_kind=[f"{A[i]['id']}: {A[i]['kind']} -> {B[j]['kind']}" for i, j in M if KIND.get(A[i]["kind"], A[i]["kind"]) != KIND.get(B[j]["kind"], B[j]["kind"])], wrong_name=[f"{A[i]['name_he']} -> {B[j].get('name_he') or B[j].get('name')}" for i, j in named if norm(A[i]["name_he"]) not in name(B[j])]), [(a["g"], i in hit) for i, a in enumerate(A)], [b["g"] for j, b in enumerate(B) if j not in got]


def things(T, R):
    """columns, stairs, lifts, outline"""
    out = {}; A, B = ([(q, g) for q, g in F.solids if q.get("kind", "column") == "column"] for F in (T, R)); C = np.array([[a[1].centroid.distance(b[1].centroid) for b in B] for a in A]).reshape(len(A), len(B)); M = pairs(C, .3); got, hit = {j for _, j in M}, {i for i, _ in M}
    out["columns"] = dict(true=len(A), found=len(M), extra=len(B) - len(M), pos_cm=round(float(np.mean([C[i, j] for i, j in M])) * 100, 1) if M else None, size_cm=round(float(np.mean([abs(math.sqrt(A[i][1].area) - math.sqrt(B[j][1].area)) for i, j in M])) * 100, 1) if M else None, shape_ok=sum(("r" in A[i][0]) == ("r" in B[j][0]) for i, j in M)); mark = dict(col=[(g.centroid.coords[0], i in hit) for i, (_, g) in enumerate(A)], colx=[g.centroid.coords[0] for j, (_, g) in enumerate(B) if j not in got])
    over = lambda a, b: a.intersection(b).area / max(1e-9, a.union(b).area); half = lambda a, b: a.get("land") is None or b["land"] is not None and over(a["land"], b["land"]) > .5        # stairs without the half landing that is there end in the air
    foot = lambda a, b: a.get("foot") is None or b.get("foot") is None or math.dist(a["foot"], b["foot"]) < .9        # and those that begin with the other flight do not meet the storey above
    for k in ("stairs", "lifts"):
        A, B = getattr(T, k), getattr(R, k); J = np.array([[a["g"].intersection(b["g"]).area / max(1e-9, a["g"].union(b["g"]).area) for b in B] for a in A]).reshape(len(A), len(B)); M = pairs(1 - J, .6); mark[k] = [(a["g"].centroid.coords[0], i in {i for i, j in M if half(A[i], B[j]) and foot(A[i], B[j])}) for i, a in enumerate(A)], [b["g"].centroid.coords[0] for j, b in enumerate(B) if j not in {j for _, j in M}]; q = out[k] = dict(true=len(A), found=len(M), extra=len(B) - len(M), iou=round(float(np.mean([J[i, j] for i, j in M])), 3) if M else None)
        if k == "stairs": q["landing"] = [sum(half(A[i], B[j]) for i, j in M if A[i]["land"] is not None), sum(a["land"] is not None for a in A)]; q["first_step"] = [sum(foot(A[i], B[j]) for i, j in M), len(M)]; q["risers"] = [sum(sum(f.get("risers") or len(f["treads"]) for f in A[i]["flights"]) == sum(f.get("risers") or len(f["treads"]) for f in B[j]["flights"]) for i, j in M), len(M)]; dv = lambda s: np.subtract(*s["up"]); q["direction"] = [int(sum(dv(A[i]) @ dv(B[j]) > .5 for i, j in M)), len(M)]
        else: q["door_side"] = [sum(A[i]["dc"] is not None and B[j]["dc"] is not None and math.dist(A[i]["dc"], B[j]["dc"]) < .45 for i, j in M), len(M)]
    out["area"] = [round(F.outline.area, 1) for F in (R, T)]
    if T.outline.is_empty or R.outline.is_empty: out["outline"] = None; return out, mark
    pt = lambda g: np.array([g.exterior.interpolate(t).coords[0] for t in np.arange(0, g.exterior.length, .1)]); d = np.concatenate([shapely.distance(shapely.points(pt(a)), b.exterior) for a, b in ((T.outline, R.outline), (R.outline, T.outline))]) * 100; out["outline"] = dict(mean_cm=round(float(d.mean()), 1), p95_cm=round(float(np.percentile(d, 95)), 1), max_cm=round(float(d.max()), 1), area_true=round(T.outline.area, 1), area_found=round(R.outline.area, 1)); return out, mark


def fittings(T, R):
    """pans, urinals, basins, kitchen counters, fridges; furniture in an office, shop or kitchen for which the truth lists nothing is neither right nor wrong"""
    A, B = T.fix, R.fix; C = np.array([[math.dist(a["p"], b["p"]) if a["k"] == b["k"] else 9 for b in B] for a in A]).reshape(len(A), len(B)); M = pairs(C, .35); hit, got = {i for i, _ in M}, {j for _, j in M}
    free = [r["g"] for r in T.rooms if r["kind"] in ("office", "retail", "cafe", "utility", "management") and not any(r["g"].contains(Point(q["p"])) for q in A)]; more = [b["id"] for j, b in enumerate(B) if j not in got and not any(g.contains(Point(b["p"])) for g in free)]
    return dict(true=len(A), found=len(M), extra=len(more), turn=[sum(float(A[i]["d"] @ B[j]["d"]) > .97 for i, j in M), len(M)], pos_cm=round(float(np.mean([C[i, j] for i, j in M])) * 100, 1) if M else None, missed=[a["id"] for i, a in enumerate(A) if i not in hit], extra_ids=more)


def floor(P, Q, m):
    T, R = Floor(P), Floor(Q, m); r = {}; r["walls"], a, b, cov = walls(T, R); r["doors"], dm, dx = doors(T, R); r["windows"], wm, wx = windows(T, R); r["facade"] = facade(T, R); r["rooms"], rm, rx = rooms(T, R); o, mk = things(T, R); r.update(o); r["fittings"] = fittings(T, R)
    par = lambda F: union([rect(w["a"], w["b"], max(w["t"], .1)) for w in F.walls if w["kind"] == "parapet"] or [Polygon()]); pa, pb = par(T), par(R); r["rails"] = dict(true_m2=round(pa.area, 2), found_m2=round(pa.intersection(pb.buffer(.04)).area, 2), extra_m2=round(pb.difference(pa.buffer(.04)).area, 2)); return r, dict(T=T, R=R, a=a, b=b, cov=cov, doors=(dm, dx), windows=(wm, wx), rooms=(rm, rx), pa=pa, pb=pb, **mk)


def faults(v):
    """what is wrong on a floor and where: [(kind, place)]; walls: missing or extra pieces of more than .5 m"""
    f = [("walls", np.add(p, q) / 2) for n in ("missing", "extra") for p, q, _, inner in v["cov"][n] if not inner and math.dist(p, q) > .5]; mid = lambda g: g.representative_point().coords[0]
    for k, (a, x) in dict(doors=v["doors"], windows=v["windows"], rooms=([(mid(g), ok) for g, ok in v["rooms"][0]], [mid(g) for g in v["rooms"][1]]), columns=(v["col"], v["colx"]), stairs=v["stairs"], lifts=v["lifts"]).items(): f += [(k, c) for c, ok in a if not ok] + [(k, c) for c in x]
    return f


def silent(v, Q, level):
    """[faults, those that no question of the report points to] by kind. A question covers 2.5 m around its places and the whole room (exact or found) they lie in, with a rim of .4 m; the question about an open outer line covers the floor, "no stairs were found" the stairs"""
    Q = [q for q in Q if q.get("level") == level or any(p.get("level") == level for p in q.get("places") or [])]; F = faults(v); at = [Point(v["R"].mv(c)) for q in Q for p in [q, *(q.get("places") or [])] if p.get("at") and p.get("level", level) == level for c in (p["at"] if isinstance(p["at"][0], list) else [p["at"]])]
    G = union([p.buffer(2.5) for p in at] + [r["g"].buffer(.4) for f in (v["T"], v["R"]) for r in f.rooms if any(r["g"].contains(p) for p in at)] or [Polygon()]); every = any("outer line" in q["what"] or "not found on" in q["what"] for q in Q); out = {}
    for k, c in F: n = out.setdefault(k, [0, 0]); n[0] += 1; n[1] += not (every or G.contains(Point(c)) or any(f"no {k[:-1]}" in q["what"] for q in Q))
    return out


# ------------------------------------------------------------------ picture and table
def picture(v, path, title, ppm=42):
    """grey = right, red = missing, blue = extra; rings: doors, squares: windows, crosses: columns (green right, red missing, blue extra); rooms that were not found are hatched"""
    from look import Sheet
    T, R = v["T"], v["R"]; g = T.outline.union(R.outline); x0, y0, x1, y1 = g.bounds if not g.is_empty else union([v["a"], v["b"]]).bounds; s = Sheet((x0 - 1.6, y0 - 1.6, x1 + 1.6, y1 + 2.4), ppm); P = lambda q: [k for k in getattr(q, "geoms", [q]) if k.geom_type == "Polygon" and k.area > 1e-5]; RED, BLUE, OK = (214, 30, 30), (30, 80, 225), (40, 150, 60)
    def fill(q, col):
        for k in P(q): s.fill([k.exterior.coords, *(i.coords for i in k.interiors)], col)
    for q, ok in v["rooms"][0]:
        for k in P(q): s.line(k.exterior.coords, (205, 205, 205) if ok else (240, 150, 150), 1 if ok else 2, True); not ok and fill(k.buffer(-.05), (255, 232, 232))
    for q in v["rooms"][1]:
        for k in P(q.buffer(-.08)): s.line(k.exterior.coords, (150, 175, 250), 1, True)
    for q, col in ((v["pa"].intersection(v["pb"].buffer(.04)), (200, 200, 200)), (v["pa"].difference(v["pb"].buffer(.04)), (240, 140, 140)), (v["pb"].difference(v["pa"].buffer(.04)), (140, 165, 245))): fill(q, col)
    fill(v["a"].union(v["b"]), (120, 120, 120)); fill(v["a"].difference(v["b"].buffer(.012, join_style=2)), RED); fill(v["b"].difference(v["a"].buffer(.012, join_style=2)), BLUE); hit = T.inner.intersection(R.mass.buffer(.03)); fill(T.inner, (245, 190, 120)); fill(hit, (170, 170, 170))
    for name, col in (("missing", RED), ("extra", BLUE)):
        for p, q, dl, inner in v["cov"][name]:
            if math.dist(p, q) > .25 and not inner: s.line([p, q], col, 4)
    for q in (T.outline, R.outline): q.is_empty or s.line(q.exterior.coords, (170, 60, 60) if q is T.outline else (70, 90, 200), 1, True)
    free = gates(T)
    for f, other, col in ((T, posts(R), RED), (R, posts(T), BLUE)):
        for r in f.runs:
            u = unit(r["a"], r["b"]); n = np.array((-u[1], u[0])) * .24
            for p in [np.array(r["a"]) + u * k * r["k"] for k in r.get("stations", [])] if r["kind"] != "punched" else []:
                if free(p): s.line([p, p + n], (120, 120, 120) if min([abs((q - p) @ u) for q in other if math.dist(p, q) < .25] or [9]) <= .06 else col, 2)
    for (a, x), kind in ((v["doors"], 0), (v["windows"], 1), ((v["col"], v["colx"]), 2)):
        for c, col in [(c, OK if ok else RED) for c, ok in a] + [(c, BLUE) for c in x]:
            c = np.array(c)
            if kind == 0: s.circle(c, .30, col, 2)
            elif kind == 1: s.line([c + d for d in ((-.2, -.2), (.2, -.2), (.2, .2), (-.2, .2))], col, 2, True)
            else: s.line([c + (-.18, -.18), c + (.18, .18)], col, 2); s.line([c + (-.18, .18), c + (.18, -.18)], col, 2)
    s.text(((x0 + x1) / 2, y1 + 1.8), title, (0, 0, 0), 20); s.text(((x0 + x1) / 2, y1 + 1.2), "grey right, red missing, blue extra (1 cm and more), orange: partitions inside offices that were not found | ring door, square window, cross column", (90, 90, 90), 14); s.save(path)


def whole(truth, result):
    """levels.json and offices.json, when both sides have them"""
    out = {}; get = lambda d, n: next((json.loads(p.read_text()) for p in ((folder(d) or Path(d)).parent / n,) if p.exists()), None); as_list = lambda v, k: list((v.get(k, v) if isinstance(v, dict) else v) or [])
    A, B = get(truth, "levels.json"), get(result, "levels.json")
    if A and B:
        A, B = as_list(A, "levels"), {q["id"]: q for q in as_list(B, "levels")}; both = [(a, B[a["id"]]) for a in A if a["id"] in B]; out["storeys"] = dict(true=len(A), found=len(both), extra=len(B) - len(both), heights_ok=sum(abs((a.get("h") or 0) - (b.get("h") or 0)) < .011 for a, b in both), roles_ok=sum(a.get("role") == b.get("role") for a, b in both), plans_ok=sum(a.get("plan") == b.get("plan") for a, b in both))
    A, B = get(truth, "offices.json"), get(result, "offices.json")
    if A and B:
        A, B = as_list(A, "offices"), as_list(B, "offices"); ar = lambda o: next((float(o[k]) for k in ("area", "area_printed") if o.get(k)), 0); left = list(B); hit = []
        for a in A:
            b = min((b for b in left if b.get("level") == a.get("level")), key=lambda b: abs(ar(a) - ar(b)) + (str(a.get("no")) != str(b.get("no"))) * .5, default=None)
            if b and abs(ar(b) - ar(a)) < max(1, .03 * ar(a)): hit.append((a, b)); left.remove(b)
        out["offices"] = dict(true=len(A), found=len(hit), extra=[f"{b.get('id')} ({ar(b):g} m2)" for b in left], missed=[a["id"] for a in A if a["id"] not in {q["id"] for q, _ in hit}])
    return out


HEAD = ("floor", "off cm", "wall IoU", "missing m", "extra m", "t cm", "pos cm", "inner m, doors", "doors f/m/x", "cm", "turn", "height", "windows f/m/x", "cm", "sill+head", "front m", "depth cm", "mullions", "rooms", "area %", "name", "no", "kind", "columns", "stairs", "lifts", "fittings, turn", "outline cm")


def row(l, r):
    w, d, n, f, q, c, s, e, i, o = (r[k] for k in ("walls", "doors", "windows", "facade", "rooms", "columns", "stairs", "lifts", "fittings", "outline")); g = lambda v: "-" if v is None else f"{v:g}"; fx = lambda k: f"{k['found']}/{k['true'] - k['found']}/{k['extra']}"; of = lambda v: "-" if not v[1] else f"{v[0]}/{v[1]}"; off = r.get("off") or [0, 0]
    return (l, f"{math.hypot(*off) * 100:.1f}", g(w["iou"] and round(w["iou"], 3)), f"{w['missing_m']} of {w['true_m']}", g(w["extra_m"]), g(w["t_err_cm"]), g(w["pos_err_cm"]), f"{w['inner_m'][0]:g}/{w['inner_m'][1]:g}, {d['inner'][0]}/{d['inner'][1]}" if w["inner_m"][1] else "-", fx(d), g(d["pos_cm"]), of(d["turn"]), of(d["heights"]), fx(n) + (f" c{n['as_curtain']}" if n["as_curtain"] else ""), g(n["pos_cm"]), f"{n['heights_ok']}/{n['found']}" if n["found"] else "-", f"{f['right_kind_m']:g}/{f['true_m']:g}", g(f["depth_cm"]), f"{f['mullions_found']}/{f['mullions']}+{f['mullions_extra']}", f"{q['found']}/{q['true']}+{len(q['extra']) - q['inside_office']}" + (f" in{q['inside_office']}" if q["inside_office"] else ""), g(q["area_err_median"]) + (f" ({q['area_wrong']} wrong)" if q["area_wrong"] else ""), of(q["names_he"]) + (f" ({q['names_inside'][0]})" if q["names_inside"][0] > q["names_he"][0] else ""), of(q["numbers"]), of(q["kinds"]), fx(c), fx(s) + (f" r{of(s['risers'])} d{of(s['direction'])}" if s["found"] else ""), fx(e), f"{fx(i)}, {of(i['turn'])}" if i["true"] or i["extra"] else "-", "-" if not o else f"{o['mean_cm']:g} (max {o['max_cm']:g})")


def table(rows):
    R = [HEAD] + rows; W = [max(len(str(r[i])) for r in R) for i in range(len(HEAD))]; return "\n".join("  ".join(str(v).ljust(k) for v, k in zip(r, W)).rstrip() for r in R)


NONE = dict(walls=[], doors=[], facade=[], rooms=[], solids=[], stairs=[], elevators=[], outline=[])


def total(F):
    """sums over floors: [found, true, extra] of everything that is counted; walls: IoU weighted by their length"""
    g = lambda *k: [r[k[0]] if len(k) == 1 else r[k[0]][k[1]] for r in F]; two = lambda *k: [round(sum(v[i] for v in g(*k)), 1) for i in (0, 1)]; W = g("walls"); m = sum(w["true_m"] for w in W); n = lambda v: len(v) if isinstance(v, list) else v
    out = dict(floors=len(F), iou=round(sum((w["iou"] or 0) * w["true_m"] for w in W) / max(m, 1e-9), 3), wall_m=round(m, 1), missing_m=round(sum(w["missing_m"] for w in W), 1), extra_m=round(sum(w["extra_m"] for w in W), 1), inner_m=two("walls", "inner_m"), inner_doors=two("doors", "inner"))
    out.update({k: [sum(q["found"] for q in g(k)), sum(q["true"] for q in g(k)), sum(n(q["extra"]) for q in g(k))] for k in ("doors", "windows", "rooms", "columns", "stairs", "lifts", "fittings")}); out["windows_as_curtain"] = sum(g("windows", "as_curtain")); out["areas_wrong"] = sum(g("rooms", "area_wrong"))
    out["area"] = two("area")
    out.update(turn=two("doors", "turn"), door_heights=two("doors", "heights"), sills=[sum(g("windows", "heights_ok")), out["windows"][0]], front_m=[round(sum(g("facade", k)), 1) for k in ("right_kind_m", "true_m")], mullions=[sum(g("facade", k)) for k in ("mullions_found", "mullions", "mullions_extra")], names=two("rooms", "names_he"), numbers=two("rooms", "numbers"), kinds=two("rooms", "kinds"), risers=two("stairs", "risers"), landings=two("stairs", "landing"), first_steps=two("stairs", "first_step"), direction=two("stairs", "direction"), fittings_turn=two("fittings", "turn"))
    return out


def line(t):
    """one line for all floors"""
    c = lambda k: f"{k} {t[k][0]:g} of {t[k][1]:g}" + (f" +{t[k][2]}" if len(t[k]) > 2 and t[k][2] else ""); return f"walls {t['iou']:.3f}, missing {t['missing_m']:g} of {t['wall_m']:g} m, extra {t['extra_m']:g} m | " + " | ".join(c(k) for k in ("doors", "windows", "rooms", "columns", "stairs", "landings", "first_steps", "lifts", "fittings", "names", "numbers", "inner_m", "inner_doors", "front_m", "mullions")) + f" | area {t['area'][0]:g} of {t['area'][1]:g} m2" + (f" | {t['questions']} questions, {sum(v[0] for v in t['faults'].values())} faults, {sum(v[1] for v in t['faults'].values())} of them asked by no question" if "faults" in t else "")


def compare(truth, result, levels=None, out=None, scale=False, names=None, quiet=False):
    """truth, result: folders; names: {level of the truth: level of the result}; gives the dictionary that is also written as JSON"""
    A, B = load(truth), load(result); names = names or {}; q = (folder(result) or Path(result)).parents[1] / "report/questions.json"; Q = json.loads(q.read_text()) if q.exists() else None; res = dict(schema="compare/1", truth=str(truth), result=str(result), floors={}, missing_levels=[]); use = []
    for l in A:
        if levels and l not in levels: continue
        k = names.get(l, l)
        if k not in B: k = next((j for j, q in B.items() if l in (q.get("applies_to") or [])), None)
        if k: use.append((l, k))
        else: res["missing_levels"].append(l)
    if use:
        T, R = [Floor(A[l]) for l, _ in use], [Floor(B[k]) for _, k in use]; al = align(T, R, scale); res["align"] = {k: v for k, v in al.items() if k not in ("m", "floors")}; res["align"]["m"] = [round(float(v), 6) for v in al["m"]]
        for (l, k), off in zip(use, al.get("floors") or [[0, 0]] * len(use)):
            r, v = floor(A[l], B[k], al["m"]); r["off"], r["result_level"] = off, k; res["floors"][l] = r
            if Q is not None: r["faults"] = silent(v, Q, k)
            if out: Path(out).mkdir(parents=True, exist_ok=True); picture(v, str(Path(out) / f"compare_{l}.png"), f"{l}   IoU {r['walls']['iou']}   missing {r['walls']['missing_m']} m   extra {r['walls']['extra_m']} m")
    res["total"] = total([*res["floors"].values(), *(floor(A[l], NONE, (1, 0, 0, 1, 0, 0))[0] for l in res["missing_levels"])]) if A else None
    if Q is not None and A: f = [r["faults"] for r in res["floors"].values()]; m = res["missing_levels"]; m and f.append(dict(storeys=[len(m), sum(not any(l in q["what"] for q in Q) for l in m)])); res["total"].update(questions=len(Q), faults={k: [sum(x.get(k, (0, 0))[i] for x in f) for i in (0, 1)] for k in sorted({k for x in f for k in x})})
    res["building"] = whole(truth, result); res["table"] = table([row(l, r) for l, r in res["floors"].items()])
    if out: Path(out).mkdir(parents=True, exist_ok=True); (Path(out) / "compare.json").write_text(json.dumps(res, ensure_ascii=False, indent=1, default=float) + "\n")
    if not quiet:
        a = res.get("align")
        if a: print(f"alignment of the result: turned {a['turn']} degrees{', MIRRORED' if a['mirror'] else ''}, moved {a['shift']} m, scale of the result against the truth {1 / a['scale']:.4f}, {a.get('near') or 0:.0%} of its edges lie within 3 cm of an exact one")
        b = res["building"]; print(res["table"]); q = b.get("storeys"); q and print(f"storeys {q['found']}/{q['true']} (+{q['extra']}), heights right {q['heights_ok']}, roles right {q['roles_ok']}, plan files right {q['plans_ok']}"); q = b.get("offices"); q and print(f"offices {q['found']}/{q['true']}" + (f", missed {', '.join(q['missed'])}" if q["missed"] else "") + (f", extra {', '.join(q['extra'][:12])}" if q["extra"] else "")); print("all floors:", line(res["total"])); res["missing_levels"] and print("no result for (counted as missing):", ", ".join(res["missing_levels"]))
        for l, r in res["floors"].items():
            for k, t in (("missed_ids", "doors missed"), ("extra_ids", "doors extra")): r["doors"][k] and print(f"  {l} {t}: {', '.join(r['doors'][k][:14])}")
            for k, t in (("missed", "rooms missed"), ("extra", "rooms extra"), ("areas", "areas wrong"), ("wrong_kind", "kinds wrong"), ("wrong_name", "names wrong"), ("crossing", "outlines cross themselves")): r["rooms"][k] and print(f"  {l} {t}: {', '.join(r['rooms'][k][:14])}")
    return res


def main():
    a = sys.argv[1:]; opt = {}
    for k in ("--out", "--as"):
        while k in a: i = a.index(k); opt.setdefault(k, []).append(a[i + 1]); del a[i:i + 2]
    p = [q for q in a if not q.startswith("--")]; compare(p[0], p[1], p[2:] or None, opt.get("--out", [None])[0], "--fit-scale" in a, dict(q.split("=") for q in opt.get("--as", [])), "--quiet" in a)


if __name__ == "__main__": main()
