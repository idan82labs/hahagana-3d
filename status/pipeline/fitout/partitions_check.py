#!/usr/bin/env python3
"""Independent check of assets/geo/fitout_Lxx.glb against data/layouts/Lxx.json, the shell and the door models. Reads only the finished file, by horizontal cuts at ten heights.

    python3 status/pipeline/fitout/partitions_check.py [L04 ...] [--geo DIR] [--layout plan] [-v]

  present   both faces of every plaster wall and the line of every glazed wall are where the layout draws them (cut at 1.2 m, 5 mm), low walls at .5 m; slits of up to 50 mm beside a
            column may be filled
  doors     the opening is free over its whole height, its sides stand within 5 mm of the width of the leaf, the head closes at the height of the leaf, uprights are as deep as the frame needs
  closed    every cut consists of closed outlines with the solid behind every face; along the axis of every wall there is material at each height (no light gap at floor, ceiling or junctions)
  shell     nothing deeper than 8 mm in columns and shell walls, nothing beyond the room side of the facade; walls touch the facade only at mullions, piers or solid parts
  rooms     the clear area of every zone stays clear (uprights and portals may stand out by 65 mm, wall accents by 35 mm)
  budget    at most 25 000 triangles per floor and layout, uv and _OFFICE present, _PANE plausible
Exit code 1 if anything fails.
"""
import argparse, json, math, sys
from pathlib import Path
import numpy as np
import shapely
sys.path.insert(0, str(Path(__file__).resolve().parent))
from scipy.sparse import coo_matrix  # noqa: E402
from scipy.sparse.csgraph import connected_components  # noqa: E402
from scipy.spatial import cKDTree  # noqa: E402
from shapely.geometry import LineString, MultiLineString, Point, Polygon  # noqa: E402
from shapely.ops import polygonize, unary_union  # noqa: E402
from shapely.prepared import prep  # noqa: E402
from partitions_plan import CEIL, ROOT, Door, Site, Wall, mitre, polys, right  # noqa: E402
from partitions_view import Glb  # noqa: E402
import partitions as P  # noqa: E402

TOL, HEIGHTS = .005, (.012, .06, .5, 1.2, 2.2, 2.362, 2.6, 2.93, 3.0, 3.1)
ACCENT = {"acoustic_felt", "felt_graphite", "whiteboard", "skirting", "fitout_edge_joint"}


def cut(T, z):
    """cut of triangles at height z, solid on the left: [n, 2, 2]"""
    d = T[:, :, 2] - z; s = d > 0; m = s.any(1) & ~s.all(1); T, d, s = T[m], d[m], s[m]
    if not len(T): return np.zeros((0, 2, 2))
    odd = np.where(s.sum(1) == 1, np.argmax(s, 1), np.argmin(s, 1)); r = np.arange(len(T)); out = []
    for k in (1, 2): o = (odd + k) % 3; q = d[r, odd] / (d[r, odd] - d[r, o]); out.append((T[r, odd] + (T[r, o] - T[r, odd]) * q[:, None])[:, :2])
    a, b = out; N = np.cross(T[:, 1] - T[:, 0], T[:, 2] - T[:, 0]); flip = (b - a)[:, 1] * N[:, 0] - (b - a)[:, 0] * N[:, 1] < 0; a2, b2 = np.where(flip[:, None], b, a), np.where(flip[:, None], a, b); return np.stack([a2, b2], 1)


def body(S):
    """(solid area, open ends) of a cut"""
    if not len(S): return Polygon(), []
    q = S.reshape(-1, 2); e = cKDTree(q).query_pairs(3e-4, output_type="ndarray"); n, c = connected_components(coo_matrix((np.ones(len(e)), (e[:, 0], e[:, 1])), (len(q), len(q))), False); m = np.stack([np.bincount(c, q[:, k], n) for k in (0, 1)], 1) / np.bincount(c, minlength=n)[:, None]      # ends that belong together
    c = c.reshape(-1, 2); c = c[c[:, 0] != c[:, 1]]; S = m[c]; loose = []
    if not len(S): return Polygon(), []
    for q in m[np.bincount(c.ravel(), minlength=n) % 2 == 1]:                                                    # an end on the middle of another edge: split face, still closed
        a, u = S[:, 0], S[:, 1] - S[:, 0]; t = np.clip(((q - a) * u).sum(1) / np.maximum((u * u).sum(1), 1e-12), 0, 1); loose += [q] if (np.hypot(*(a + u * t[:, None] - q).T) < 4e-4).sum() < 2 else []
    F = []
    for f in polygonize(unary_union(MultiLineString([s for s in S]))):
        if f.area < 1e-7: continue
        p = np.array(f.representative_point().coords[0]); a, b = S[:, 0] - p, S[:, 1] - p; w = np.arctan2(a[:, 0] * b[:, 1] - a[:, 1] * b[:, 0], (a * b).sum(1)).sum() / (2 * math.pi)
        if w > .5: F.append(f)
    return unary_union(F), loose


class Check:
    def __init__(s, level, geo): s.level, s.S, s.G, s.bad, s.n = level, Site(level), Glb(geo / f"fitout_{level}.glb"), [], {}; s.sum = dict(walls=0, doors=0, points=0, off=0.0)

    def fail(s, what, m): s.bad.append(f"{what}: {m}")

    def node(s, o, k):
        T = {}; tris = 0
        for name, mat, C, p in s.G.prims(lambda n: n == f"{o}/{k}" or n.startswith(f"{o}/{k}/")):
            T.setdefault(mat, []).append(C); tris += len(C); A = p["attributes"]
            if "TEXCOORD_0" not in A or "_OFFICE" not in A: s.fail("budget", f"{name} {mat}: uv or _OFFICE missing")
            elif int(s.G.get(A["_OFFICE"]).max()) != s.S.L.ix.get(o): s.fail("budget", f"{name} {mat}: _OFFICE {s.G.get(A['_OFFICE']).max()} instead of {s.S.L.ix.get(o)}")
            if mat.startswith("glass_"):
                q = s.G.get(A["_PANE"]); w = np.hypot(C[:, 1, 0] - C[:, 0, 0], C[:, 1, 1] - C[:, 0, 1])
                if not ((q[:, 0] > .05) & (q[:, 0] < 1.42) & (q[:, 1] > .2) & (q[:, 3] == 4)).all(): s.fail("budget", f"{name}: _PANE {q.min(0)} .. {q.max(0)}")
        return {m: np.concatenate(v) for m, v in T.items()}, tris

    def run(s, o, k, lay):
        S = s.S; T, tris = s.node(o, k); s.n[k] = s.n.get(k, 0) + tris; tag = f"{o}/{k}"
        W = [Wall(w) for w in lay.get("walls") or []]; by = {w.id: w for w in W}; D = [Door(d, by[d["wall"]], S) for d in lay.get("doors") or [] if d.get("wall") in by]
        if W and not T: s.fail("present", f"{tag}: no geometry"); return
        solid = np.concatenate([v for m, v in T.items() if not m.startswith("glass_")] or [np.zeros((0, 3, 3))]); glass = np.concatenate([v for m, v in T.items() if m.startswith("glass_")] or [np.zeros((0, 3, 3))]); plaster = np.concatenate([v for m, v in T.items() if m in ("plaster_white", "paint_accent", "wood_oak")] or [np.zeros((0, 3, 3))])
        firm = np.concatenate([v for m, v in T.items() if not m.startswith("glass_") and m != "skirting"] or [np.zeros((0, 3, 3))])
        inner = Polygon(S.L.P.get("inner") or S.L.P["outline"]); deep = mitre(S.mass, -.008); free = S.region; massp = prep(mitre(S.mass, .012)); mass2 = mitre(S.mass, .0005); beside = prep(mitre(S.mass, .05)); B = {}
        for z in HEIGHTS:
            C = cut(solid, z); b, loose = body(C); g = cut(glass, z); gl = [LineString(q) for q in g if math.dist(*q) > 1e-4]; full = unary_union([b] + [q.buffer(.006, cap_style=2) for q in gl]); B[z] = full
            if len(C):                                                                                        # every face has its solid behind it (skirting is open at the back)
                Q = cut(firm, z) if z < .08 else C; e = Q[:, 1] - Q[:, 0]; L = np.hypot(*e.T); q = (Q[:, 0] + Q[:, 1]) / 2 + np.c_[-e[:, 1], e[:, 0]] / np.maximum(L, 1e-9)[:, None] * 2.5e-4; w = (L > .003) & ~shapely.contains_xy(b, q[:, 0], q[:, 1]) & ~shapely.contains_xy(mass2, q[:, 0], q[:, 1])
                if w.any(): s.fail("closed", f"{tag}: {w.sum()} faces look into the solid at height {z}, first at {np.round(q[w][0], 3).tolist()}")
            stuck = prep(mitre(b, -.0004).union(mitre(S.mass, .0005))); loose = [q for q in loose if not stuck.contains(Point(q))]                                              # ends that are pushed into another solid are closed by it
            if loose: s.fail("closed", f"{tag}: {len(loose)} open ends in the cut at {z}, first at {np.round(loose[0], 3).tolist()}")
            i = b.intersection(deep).area + 1e-3 * sum(q.intersection(deep).length for q in gl)
            if i > 2e-5: q = b.intersection(deep); s.fail("shell", f"{tag}: {i * 1e4:.1f} cm2 inside columns or shell walls at height {z}, {np.round(q.centroid.coords[0], 2).tolist() if not q.is_empty else ''}")
            far = mitre(inner, .003); q = [p for p in [b.difference(far)] + [p.difference(far) for p in gl] if p.area > 1e-6 or (p.area == 0 and p.length > .003)]
            if q: s.fail("shell", f"{tag}: beyond the facade line at {np.round(q[0].centroid.coords[0], 2).tolist()}, height {z}")
        zz = np.concatenate([solid[:, :, 2].ravel(), glass[:, :, 2].ravel()]) if len(solid) else np.zeros(1)
        if zz.min() < -.0065 or zz.max() > 3.1205: s.fail("shell", f"{tag}: heights {zz.min():.4f} .. {zz.max():.4f}")
        tall = [w for w in W if w.kind != "low"]
        # ---- doors
        hole = []
        for d in D:
            s.sum["doors"] += 1; w = d.wall; hole.append(w.rect(d.lo - .002, d.hi + .002, -.4, .4)); r = w.rect(d.lo + .004, d.hi - .004, -w.t / 2 - .02, w.t / 2 + .02)
            for z in HEIGHTS:
                a = B[z].intersection(r).area if z < d.h - .003 else 0
                if a > 2e-5:                                                                                    # a drawn door that overlaps another wall is a fault of the drawing
                    q = B[z].intersection(r); x = [w.loc(c)[0] for p in polys(q) for c in p.exterior.coords]; other = any(v is not w and v.rect(-.03, v.L + .03, -v.t / 2 - .03, v.t / 2 + .03).intersects(q) for v in tall) or S.mass.distance(q) < .03; s.fail("doors" if not other else "drawn", f"{tag}: opening of {d.id} not free at height {z}, {min(abs(min(x) - d.lo), abs(max(x) - d.lo), abs(d.hi - max(x)), abs(d.hi - min(x))) * 1000:.0f} .. {(max(x) - min(x)) * 1000:.0f} mm"); break
            for x, e in ((d.lo, -1), (d.hi, 1)):
                ln = LineString([w.p(d.x), w.p(x + e * .06)]).intersection(B[1.2]); q = min((abs(w.loc(c)[0] - d.x) for g in getattr(ln, "geoms", [ln]) if not g.is_empty for c in g.coords), default=9)
                if abs(q - d.w / 2) > TOL and not S.mass.distance(Point(w.p(x))) < .03: s.fail("doors", f"{tag}: {d.id} side at {q * 1000 - d.w * 500:+.0f} mm") if q > d.w / 2 else None
                if w.kind == "glass":
                    p = LineString([w.p(x + e * .012, -.3), w.p(x + e * .012, .3)]).intersection(B[1.2]); y = [w.loc(c)[1] for g in getattr(p, "geoms", [p]) if not g.is_empty for c in g.coords if abs(w.loc(c)[1]) < .12]
                    if not y or min(max(y), -min(y)) < d.deep / 2 - .004: s.fail("doors", f"{tag}: {d.id} upright {min(max(y), -min(y)) * 2000 if y else 0:.0f} mm deep, the frame of {d.model} needs {d.deep * 1000:.0f}")
            m = LineString([w.p(d.x - .2), w.p(d.x + .2)]); up, dn = (cut(solid, d.h + q) for q in (.006, -.006))
            if not body(up)[0].buffer(.001).covers(m): s.fail("doors", f"{tag}: {d.id} head does not close at {d.h}")
            if body(dn)[0].intersects(m): s.fail("doors", f"{tag}: {d.id} head hangs below {d.h}")
            if len(solid):
                N = np.cross(solid[:, 1] - solid[:, 0], solid[:, 2] - solid[:, 0]); c = solid.mean(1); q = (np.abs(c[:, 2] - d.h) < .0005) & (np.abs(N[:, 2]) > .9 * np.linalg.norm(N, axis=1)) & (N[:, 2] > 0); q = [k for k in c[q] if r.contains(Point(k))]
                if q: s.fail("doors", f"{tag}: lintel of {d.id} looks up")
        holes = unary_union(hole) if hole else Polygon()
        # ---- walls
        for w in W:
            others = unary_union([v.rect(-.02, v.L + .02, -v.t / 2 - .014, v.t / 2 + .014) for v in W if v is not w] or [Polygon()]); op = prep(others.union(holes.buffer(.012))); X = np.arange(.03, w.L - .029, .05); X = X if len(X) else np.array([w.L / 2]); z = .5 if w.kind == "low" else 1.2; n = miss = 0; worst = 0.0
            if w.kind == "glass":
                shapely.prepare(B[z])
                for x in X:
                    q = Point(w.p(x))
                    if op.contains(q) or massp.contains(q) or not free.contains(q): continue
                    n += 1; miss += B[z].distance(q) > .001
            else:
                C = cut(plaster, z); a, u = C[:, 0], C[:, 1] - C[:, 0]; uu = np.maximum((u * u).sum(1), 1e-12)
                for x in X:
                    for y in (-w.t / 2, w.t / 2):
                        q = w.p(x, y); pt = Point(q)
                        if op.contains(pt) or massp.contains(pt) or not free.contains(pt): continue
                        t = np.clip(((q - a) * u).sum(1) / uu, 0, 1); e = float(np.hypot(*(a + u * t[:, None] - q).T).min()) if len(a) else 9; n += 1; filled = e > TOL and beside.contains(pt) and B[z].contains(pt); worst = max(worst, e if e < .05 and not filled else 0); miss += e > TOL and not filled      # a slit between wall and column is filled on purpose
            s.sum["walls"] += 1; s.sum["points"] += n; s.sum["off"] = max(s.sum["off"], worst)
            if miss: s.fail("present", f"{tag}: wall {w.id} {miss} of {n} points not where drawn (largest offset {worst * 1000:.0f} mm)")
            if w.kind == "low": continue
            e0, e1 = (.08 if others.distance(Point(q)) < .03 and w.L > .4 else 0 for q in (w.a, w.b)); ax = LineString([w.p(e0), w.p(w.L - e1)]).intersection(free).difference(S.mass)      # axes may be drawn a little beyond the wall they end in
            for z in HEIGHTS:
                g = ax.difference(B[z].buffer(.0012)); g = g.difference(holes) if z < 2.36 else g
                if g.length > .003: s.fail("closed", f"{tag}: {w.id} open over {g.length * 1000:.0f} mm at height {z}, {np.round(g.centroid.coords[0], 3).tolist()}")
        # ---- facade
        for f in S.facades:
            if not f.curtain: continue
            q = B[1.2].intersection(f.rect(0, f.L, -.004, .006))
            for p in polys(q):
                x = [f.loc(c)[0] for c in p.exterior.coords]
                if not any(min(x) > a - .012 and max(x) < b + .012 for a, b in f.grip) and S.mass.distance(p) > .01: s.fail("shell", f"{tag}: touches the glass of {f.id} at {min(x):.2f}")
        for w in tall:
            for e in (w.a, w.b):
                f = next((f for f in S.facades if f.curtain and -.02 < f.loc(e)[0] < f.L + .02 and abs(f.loc(e)[1]) < .06), None)
                if f is None or S.mass.distance(Point(e)) < .08: continue
                part = next((p for p in polys(B[1.2].buffer(.0012)) if p.distance(Point(e)) < .06), None); q = part.intersection(f.rect(0, f.L, -.004, .004)) if part is not None else Polygon()
                if q.is_empty: s.fail("shell", f"{tag}: {w.id} does not reach a mullion of {f.id} at {np.round(e, 2).tolist()}")
        # ---- rooms
        acc = np.concatenate([v for m, v in T.items() if m not in ACCENT and not m.startswith("glass_")] or [np.zeros((0, 3, 3))]); b = body(cut(acc, 1.2))[0]
        for z in lay.get("zones") or []:
            q = Polygon(z["poly"]).buffer(-.068).intersection(b)
            if q.area > 4e-4 and not any(q.intersects(w.rect().buffer(.05)) for w in W if w.kind == "low"): s.fail("rooms", f"{tag}: {q.area * 1e4:.0f} cm2 of partitions stand in zone {z.get('kind')} at {np.round(q.centroid.coords[0], 2).tolist()}")


def main():
    a = argparse.ArgumentParser(); a.add_argument("levels", nargs="*"); a.add_argument("--geo"); a.add_argument("--layout"); a.add_argument("-v", action="store_true"); a = a.parse_args(); geo = Path(a.geo) if a.geo else ROOT / "assets/geo"; worst = 0
    for lv in a.levels or [f"L0{i}" for i in range(1, 7) if (geo / f"fitout_L0{i}.glb").exists()]:
        if P.head(geo / f"fitout_{lv}.glb")["asset"].get("extras", {}).get("fitout", {}).get("source") != P.source(lv): print(f"{lv}: the model is older than the layouts or the scripts, run partitions.py first")
        c = Check(lv, geo); n = 0; have = {tuple(q["name"].split("/")[:2]) for q in c.G.j["nodes"]}
        for o, k, lay in P.layouts(lv):
            if a.layout and k != a.layout: continue
            if lay.get("walls") and (o, k) not in have: c.fail("present", f"{o}/{k}: missing in the file"); continue
            c.run(o, k, lay); n += 1
        for k, t in c.n.items():
            if t > P.LIMIT: c.fail("budget", f"{lv}/{k}: {t} triangles")
        kinds = {}
        for b in c.bad: kinds.setdefault(b.split(":")[0], []).append(b)
        print(f"{lv}: {n} layouts, {c.sum['walls']} walls at {c.sum['points']} points (faces at most {c.sum['off'] * 1000:.1f} mm off), {c.sum['doors']} doors, triangles {c.n}: " + (", ".join(f"{k} {len(v)}" for k, v in kinds.items()) if kinds else "all right"))
        for k, v in kinds.items():
            for b in v[:None if a.v else 12]: print("  " + b)
        worst |= any(k != "drawn" for k in kinds)
    return int(worst)


if __name__ == "__main__": sys.exit(main())
