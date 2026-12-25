"""Hero ground around the building -> assets/geo/site_ground.glb

    python3 status/pipeline/site/build_ground_plot.py && status/tools/heavy python3 status/pipeline/site/build_ground.py      (run again when ground.json / levels.json / objects.json change)
    build_ground.py --lo                                    only the coarse version, assets/geo/site_ground_lo.glb: same outlines, kerbs, steps and markings; no single stones and streaks; bevels, joints and
                                                            manhole rings only within 25 m of the building
    build_ground.py --box x0,x1,y0,y1 --out file.glb        a piece of the full version, for tests

Reads only data/site/{ground,levels,objects,plot}.json; places measured by the ground team are kept in local EN (build_ground_data.py) and follow data/frames.json.
Nodes: site/roads, site/sidewalks, site/median, site/yards, site/soil, site/curbs, site/markings, site/details: the ray tracer recognises these names and draws them from
straight above into its picture of the ground, so they need no proxies.  What stands up goes into site/walls and site/bridge (extras rt = self).
All other nodes are cut into tiles of 30 m, `<node>@ix_iy`, counted from the corner of the survey zone (-110, -115); both sides of a seam have the same vertices.
Heights: ground_model.surface_z of every surface (+- 3 cm of relief on natural ground, 0 at hard edges).  All neighbours share vertices.  On the plot line the mesh
stops on the points of data/site/plot.json.  COLOR_0 rgb = albedo / mean of the material (linear), a = ambient occlusion.
"""
import json, math, sys, time
from collections import defaultdict
from pathlib import Path

import numpy as np
import shapely
from scipy.spatial import cKDTree
from shapely import STRtree, contains_xy, prepare, unary_union
from shapely.geometry import LineString, MultiLineString, Point, Polygon, box

sys.path.insert(0, str(Path(__file__).resolve().parent))
import ground_model as gm
import build_ground_curbs as curbs
import build_ground_data as D
import build_ground_marks as marks
import build_ground_paint as paint
from build_ground_lib import Near, Scene, cum, fbm, noise, resample, rnd, smooth, triangulate, unit, weld

ROOT = Path(__file__).resolve().parents[2]
SOFT = {"scrub", "grass_dry", "grass_lawn", "soil_dry", "soil", "mulch", "gravel"}
RELIEF = dict(scrub=.045, grass_dry=.04, grass_lawn=.018, soil_dry=.035, soil=.03, mulch=.03, gravel=.016)      # amplitude of the noise, metres
LO = 1.2, 6.5                                                               # coarse version: distance of the points near our plot and far away
CLOSE = 25.0                                                                # up to this distance from the building it has joints, covers and grates like the full version
TILE, WHOLE = 30.0, ("site/walls", "site/bridge")                           # nodes are cut into tiles, so that the app can leave out what is not in the picture
NODE = dict(road="site/roads", sidewalk="site/sidewalks", island="site/median", yard="site/yards")


class World:
    """survey plus distance fields that all parts of the builder share"""
    def __init__(s, window=None, lo=False):
        s.lo = lo; s.M = gm.model(); s.G = json.loads((gm.SITE / "ground.json").read_text()); s.O = json.loads((gm.SITE / "objects.json").read_text()); s.P = json.loads((gm.SITE / "plot.json").read_text())
        if s.P["origin_local_EN"] != s.G["registration"]["origin_local_EN"]: sys.exit("plot.json is older than ground.json: run build_ground_plot.py first")
        s.S = [dict(q) for q in s.M.surfaces]; s.plot = Polygon(s.P["poly"]); s.plot = s.plot if s.plot.is_valid else s.plot.buffer(0); s.zone = box(s.G["zone"][0], s.G["zone"][2], s.G["zone"][1], s.G["zone"][3]); s.tower = Polygon(s.G["plots"]["tower"]); s.held, s.tops = [], []
        for f in s.O["walls"] + s.O["fences"]:
            if q := D.RETAINING.get(f["id"]): c = np.array([v[:2] for v in f["path"]]); c = c if q.get("bent") else c[[0, -1]]; s.held.append(LineString(c + curbs.normals2(c)[0] * q["side"])); s.tops += q["tops"]
        s.held = unary_union(s.held)
        s.own = np.array([q["group"] not in ("plot", "plaza", "building") for q in s.S]); s.soft = np.array([q["kind"] in SOFT for q in s.S])
        s.polys = s.M.poly; s.laid = np.zeros(len(s.S), bool)                         # laid: hard paving that follows the heights of its neighbours like natural ground
        for p, kind, name, _ in D.REPAVED:
            p = Point(D.b([p])[0]); i = [i for i, g in enumerate(s.polys) if s.own[i] and g.area < 12 and s.S[i]["group"] == "natural" and g.distance(p) < .3]
            if not i: print("REPAVED: no small natural area at", p); continue
            s.S[i[0]].update(kind=kind, group="yard", id=name); s.soft[i[0]] = s.laid[i[0]] = True
        s.road = unary_union([p for p, q in zip(s.polys, s.S) if q["group"] == "road"]); s.driven = unary_union([p for p, q in zip(s.polys, s.S) if q["group"] == "road" or (q["group"] == "yard" and q["kind"].startswith("asphalt"))])
        s.chains = curbs.chains(s.G, s.plot); s.strips = unary_union([c["strip"] for c in s.chains]); prepare(s.strips)
        s.near_curb = Near([np.vstack([c["P"], c["P"][:1]]) if c["closed"] else c["P"] for c in s.chains], .05)
        s.near_edge = Near([np.array(l.coords) for l in lines_of(s.driven.boundary)], .1); s.tones = [(k, Near([D.b(l)], .5), a, b) for k, l, a, b in D.TONES]
        # walls and houses, for ambient occlusion
        w = [np.array(b["poly"] + b["poly"][:1])[:, :2] for b in s.O["buildings"] if b.get("tier") == 1 or b.get("dist", 999) < 150] + [np.array(f["path"])[:, :2] for k in ("walls",) for f in s.O[k]]
        w += [np.array(f["path"])[:, :2] for f in s.O["fences"] if f["kind"] in ("corrugated", "wall", "hoarding")]; s.near_wall = Near([v for v in w if len(v) > 1], .2)
        s._pd = None; s.mouth = LineString(D.b(D.MOUTH)); s.traffic = paint.Traffic(s); s.pale = paint.Pale(); s.lanes = unary_union([LineString(P).buffer(1.55, cap_style="flat") for P, _ in s.traffic.paths]); prepare(s.lanes); s.wild = s.soft & ~s.laid; s.softline = unary_union([p.boundary for p, o, f in zip(s.polys, s.own, s.wild) if o and f]); s.zones = []; s.borders = paint.Borders(s); s.window = box(window[0], window[2], window[1], window[3]) if window else None

    def plotd(s, x, y):
        """distance to our plot, from a 1 m grid"""
        if s._pd is None: x0, x1, y0, y1 = s.G["zone"]; X, Y = np.meshgrid(np.arange(x0, x1 + 1.01), np.arange(y0, y1 + 1.01)); s._pd = gm.Field(dict(x0=x0, y0=y0, step=1.0, z=shapely.distance(shapely.points(X.ravel(), Y.ravel()), s.plot).reshape(X.shape)))
        return s._pd(x, y)
    def at_wall(s, x, y): return shapely.distance(shapely.points(x, y), s.held) < .03
    def close(s, x, y): return np.asarray(shapely.distance(shapely.points(x, y), s.tower)) < CLOSE if s.lo else np.ones(np.shape(x), bool)
    def spacing(s, x, y): d = s.plotd(x, y); return np.clip(LO[0] + .032 * np.maximum(d - 8, 0), LO[0], LO[1]) if s.lo else np.clip(.55 + .0125 * np.maximum(d - 10, 0) + .011 * np.maximum(d - 55, 0), .55, 3.4)
    def street(s, x, y): return s.M.f["street"](x, y)


def lines_of(g):
    return [g] if g.geom_type in ("LineString", "LinearRing") else [l for h in g.geoms for l in lines_of(h)] if hasattr(g, "geoms") else []


def polys_of(g):
    return [g] if g.geom_type == "Polygon" else [p for h in g.geoms for p in polys_of(h)] if hasattr(g, "geoms") else []


# ------------------------------------------------------------------------------------------------ plan: points, edges, triangles
def plan(W):
    seg = [LineString(r + r[:1]) for q, o in zip(W.S, W.own) if o for r in [q["poly"], *q["holes"]]] + lines_of(W.strips.boundary)
    for z in W.zones: seg += lines_of(z["poly"].boundary)
    if W.window: seg = [l for g in seg for l in lines_of(g.intersection(W.window.buffer(.5))) if not l.is_empty] + [W.window.exterior]
    U = shapely.unary_union(MultiLineString(seg), grid_size=.001); E = np.concatenate([np.c_[(c := np.array(l.coords))[:-1], c[1:]] for l in lines_of(U)])
    # long edges are divided; on the plot line exactly at the points of plot.json
    ring = LineString(W.P["poly"] + W.P["poly"][:1]); ep = np.array(W.P["edge"])[:, :2]; m = (E[:, :2] + E[:, 2:]) / 2; onplot = shapely.distance(shapely.points(m), ring) < .004; ln = np.hypot(*(E[:, 2:] - E[:, :2]).T); r = W.spacing(m[:, 0], m[:, 1]) * 1.15; V, I = [], []
    et = cKDTree(ep)
    for k, e in enumerate(E):
        a, b = e[:2], e[2:]
        if onplot[k]:
            i = et.query_ball_point(m[k], ln[k] / 2 + .01); q = ep[i]; t = ((q - a) @ (b - a)) / ln[k] ** 2 if len(q) else np.zeros(0); d = np.hypot(*(q - a - t[:, None] * (b - a)).T) if len(q) else t; t = np.sort(t[(d < .004) & (t * ln[k] > .012) & ((1 - t) * ln[k] > .012)])
        else: n = max(1, int(math.ceil(ln[k] / r[k] - .15))); t = np.arange(1, n) / n
        p = np.vstack([a, a + np.outer(t, b - a), b]); V.append(p); I.append(len(p))
    n0 = np.cumsum([0] + I[:-1]); ED = np.concatenate([np.c_[np.arange(n - 1), np.arange(1, n)] + o for n, o in zip(I, n0)]); V, j = weld(np.concatenate(V), 5e-4); ED = j[ED]; ED = ED[ED[:, 0] != ED[:, 1]]
    tree = STRtree(shapely.linestrings(np.stack([V[ED[:, 0]], V[ED[:, 1]]], 1)))
    def dist(p):
        _, d = tree.query_nearest(shapely.points(p), return_distance=True, all_matches=False); return d
    inside = unary_union([p for p, o in zip(W.polys, W.own) if o]); inside = inside.intersection(W.window) if W.window else inside; prepare(inside); acc = [V]
    def add(p, r, gap=.6, edge=.3, thin=True):
        """keep points that are inside the ground, not in a curb stone, and not closer than gap * r to the points so far"""
        p = np.asarray(p, float).reshape(-1, 2); r = np.broadcast_to(np.asarray(r, float), len(p)); m = contains_xy(inside, p[:, 0], p[:, 1]) & ~contains_xy(W.strips, p[:, 0], p[:, 1]); p, r = p[m], r[m]
        if not len(p): return
        m = dist(p) > np.minimum(edge * r, .3); p, r = p[m], r[m]; d, _ = cKDTree(np.concatenate(acc)).query(p); p, r = p[d > gap * r], r[d > gap * r]
        if not thin: acc.append(p); return
        # thin out within the batch: the first point of a cell wins
        k = np.round(p / (gap * r)[:, None]).astype(np.int64); _, i = np.unique(np.c_[k, np.round(np.log2(r) * 2).astype(int)], axis=0, return_index=True); acc.append(p[np.sort(i)])
    # rows along the edges of roads and curbs: dust, occlusion, banks of the soil
    hard = unary_union([p for p, o, f in zip(W.polys, W.own, W.wild) if o and not f]); soft = unary_union([p for p, o, f in zip(W.polys, W.own, W.wild) if o and f])
    for g, offs in ((W.driven, ((.5, 3.4),)),) if W.lo else ((W.driven, ((.09, 1.05), (.3, 3.0), (.75, 1.5))), (hard.difference(W.driven.buffer(.01)), ((.22, 1.6),)), (soft, ((.2, 1.5), (.6, 1.1)))):
        for o, far in offs:
            for l in lines_of(g.buffer(-o, join_style="mitre", mitre_limit=2).boundary):
                c = np.array(l.coords); c = resample(c, .5); r = W.spacing(c[:, 0], c[:, 1]); near = r < far; st = np.maximum(np.round(np.clip(r * 1.25, .6, 4 if W.lo else 2.6) / .5).astype(int), 1); c, r = c[near & (np.arange(len(c)) % st == 0)], r[near & (np.arange(len(c)) % st == 0)]; add(c, r * .8 if W.lo else np.minimum(r, .8), .28 if o < .2 else .4, .1)
    if not W.lo:                                                                                                                        # frayed borders of the red lanes
        for g, q, o in zip(W.polys, W.S, W.own):
            if not o or q["kind"] != "asphalt_red": continue
            for l in lines_of(g.buffer(-.14, join_style="mitre").boundary): c = resample(np.array(l.coords), .5); r = W.spacing(c[:, 0], c[:, 1]); add(c[r < 1.1], .42, .5, .22, thin=False)
    else:                                                                                                                               # the banks at the borders of the soil (see heights): points at a quarter, at two thirds and at the crest
        e = np.array(W.P["edge"]); et = cKDTree(e[:, :2])
        for i, g in enumerate(W.polys):
            if not (W.own[i] and W.soft[i]): continue
            for l in lines_of(g.boundary):
                c = resample(np.array(l.coords), .5); n = curbs.normals2(c)[0]; n /= np.hypot(*n.T)[:, None]; n *= np.where(contains_xy(g, *(c + .05 * n).T), 1, -1)[:, None]; x, y = c.T; raw = W.M.surface_z(W.S[i], x, y); j = W.M.index(*(c - .05 * n).T); t = np.zeros(len(c))
                for k in np.unique(j[j >= 0]):
                    m = j == k; t[m] = (W.M.surface_z(W.S[k], x[m], y[m]) - raw[m]) * (.5 if W.soft[k] else 1) if W.own[k] else e[et.query(c[m])[1], 2] - raw[m]
                w = np.maximum(.45, 1.9 * abs(t)); st = np.maximum(np.round(np.clip(.7 * W.spacing(x, y), 1, 3) / .5).astype(int), 1); m = (abs(t) > .1) & (abs(t) < 1.2) & ~W.at_wall(x, y) & (shapely.distance(shapely.points(c), W.strips) > .1) & (np.arange(len(c)) % st == 0)
                for a in (1.02, .7, .25): add((c + n * (a * w)[:, None])[m], 1.2, .45, .2)
    # lattice along the lanes, narrow across and long along them: carries the streaks of rubber and oil
    for P, w in W.traffic.paths:
        c = resample(P, .5); n = curbs.normals2(c)[0]; r = W.spacing(c[:, 0], c[:, 1])
        for lo, hi, across, along in ((0, 1.8, .66, 5), (1.8, 3.2, .85, 8)) if W.lo else ((0, .95, .36, 4), (.95, 1.45, .55, 5), (1.45, 9, .85, 7)):
            i = np.flatnonzero((r >= lo) & (r < hi) & (np.arange(len(c)) % along == 0))
            for o in np.arange(-round(1.65 / across), round(1.65 / across) + 1) * across: add(c[i] + n[i] * o, across, .82, .35, thin=False)
    for q in W.points: add(q, .12, .5, .05)
    # fill: jittered lattices, coarser with the distance
    x0, x1, y0, y1 = W.G["zone"]; h, k = LO[0] if W.lo else .55, 0; calm = unary_union([p for p, q, o, f in zip(W.polys, W.S, W.own, W.wild) if o and (f or q["group"] == "yard")]); prepare(calm)
    while h < (LO[1] if W.lo else 5.4):
        nx, ny = int((x1 - x0) / h) + 2, int((y1 - y0) / (h * .866)) + 2; i, j = np.meshgrid(np.arange(nx), np.arange(ny)); i, j = i.ravel(), j.ravel()
        p = np.c_[x0 + (i + .5 * (j % 2) + .56 * (rnd(i, j, 11 + k) - .5)) * h, y0 + (j * .866 + .5 * (rnd(i, j, 31 + k) - .5)) * h]; m = contains_xy(W.zone, p[:, 0], p[:, 1]); p = p[m]; r = W.spacing(p[:, 0], p[:, 1]) * np.where(contains_xy(calm, p[:, 0], p[:, 1]), 1.0 if W.lo else 1.6, 1.0); lo, hi = h if k else 0, h * 1.32; p = p[(r >= lo) & (r < hi)]; p = p[~(contains_xy(W.lanes, p[:, 0], p[:, 1]))]; add(p, h, .62, .45); h *= 1.32; k += 1
    P, T = triangulate(np.concatenate(acc), ED); c = P[T].mean(1); s = W.M.index(c[:, 0], c[:, 1]); keep = (s >= 0) & W.own[s] & ~contains_xy(W.strips, c[:, 0], c[:, 1])
    if W.window: keep &= contains_xy(W.window, c[:, 0], c[:, 1])
    T, s, c = T[keep], s[keep], c[keep]
    z = np.full(len(T), -1)
    for i, q in enumerate(W.zones): z[contains_xy(q["poly"], c[:, 0], c[:, 1])] = i
    return P, T, s, z


# ------------------------------------------------------------------------------------------------ heights
def heights(W, P, T, S):
    """one node per (vertex, surface) -> nodes x, y, z, vertex, surface; triangles of nodes"""
    nv = len(P); key = S[:, None] * nv + T; u, N = np.unique(key, return_inverse=True); N = N.reshape(T.shape); ns, v = u // nv, u % nv; x, y = P[v].T; z = np.zeros(len(u))
    for i in np.unique(ns): m = ns == i; z[m] = W.M.surface_z(W.S[i], x[m], y[m])
    near = np.array([g.distance(W.mouth) < D.MOUTH_FADE + 2 for g in W.polys])[ns] & ~W.soft[ns]; d = shapely.distance(shapely.points(x, y), W.mouth)          # the asphalt rises to the plot at the mouth of the car park
    for i in np.unique(ns[near & (d < D.MOUTH_FADE)]):
        if not W.S[i]["kind"].startswith("asphalt"): continue
        m = np.flatnonzero((ns == i) & (d < D.MOUTH_FADE)); q = shapely.get_coordinates(shapely.line_interpolate_point(W.mouth, shapely.line_locate_point(W.mouth, shapely.points(x[m], y[m])))); e = np.array(W.P["edge"]); j = cKDTree(e[:, :2]).query(q)[1]; z[m] += np.maximum(e[j, 3] - W.M.surface_z(W.S[i], q[:, 0], q[:, 1]), 0) * (1 - smooth(0, D.MOUTH_FADE, d[m]))
    laid = np.array([q["group"] in ("island", "sidewalk") and not f for q, f in zip(W.S, W.soft)])[ns]                                                                  # pavings
    held = W.at_wall(x, y); raw = z.copy(); soft = W.soft[ns]; o = np.argsort(v, kind="stable"); cut = np.r_[0, np.flatnonzero(np.diff(v[o])) + 1, len(o)]; ring = LineString(W.P["poly"] + W.P["poly"][:1])
    for a, b in zip(cut, cut[1:]):
        if b - a < 2: continue
        i = o[a:b]; h = i[~soft[i]]; f = i[soft[i]]; k = i[laid[i]]
        if held[i[0]] and np.ptp(raw[i]) > .1:                                                                 # a retaining wall stands here: no bank, and the upper ground ends below its top
            up = raw[i] > raw[i].mean(); top = min([t for x0, x1, t in W.tops if x0 <= x[i[0]] <= x1], default=99) - .05
            for g, cap in ((i[up], top), (i[~up], 99)): q = g[~soft[g]]; z[g] = min(raw[q if len(q) else g].mean(), cap)
            continue
        if len(k) > 1 and np.ptp(z[k]) < .056: z[k] = z[k].mean()                                              # two pavings side by side are laid flush (the survey has steps of 2 to 5 cm there, below its accuracy)
        if len(f) and len(h):
            for q in f:
                t = z[h][np.argmin(abs(raw[h] - raw[q]))]
                if abs(t - raw[q]) < 1.2: z[q] = t
        elif len(f): z[f] = raw[f].mean()
    # the plot line: heights of plot.json
    e = np.array(W.P["edge"]); s = cum(np.vstack([e[:, :2], e[:1, :2]])); m = shapely.distance(shapely.points(x, y), ring) < .004; ez = np.interp(shapely.line_locate_point(LineString(np.vstack([e[:, :2], e[:1, :2]])), shapely.points(x[m], y[m])), s, np.r_[e[:, 2], e[0, 2]]); m = np.flatnonzero(m); ok = abs(ez - raw[m]) < 1.2; z[m[ok]] = ez[ok]
    # natural ground: the correction at the edge fades out, noise fades in
    bnd = np.zeros(nv, bool); c = np.bincount(v, minlength=nv); bnd[c > 1] = True; bnd[v[m]] = True; edge_out = (abs(x - W.G["zone"][0]) < .01) | (abs(x - W.G["zone"][1]) < .01) | (abs(y - W.G["zone"][2]) < .01) | (abs(y - W.G["zone"][3]) < .01)
    hardv = np.zeros(nv, bool); hardv[v[~soft]] = True; hardv[v[m]] = True; hardv[v[edge_out]] = True; k = W.strip_vertices(P); hardv |= k; bnd |= k; ht = cKDTree(P[hardv])
    for i in np.unique(ns[soft]):
        m = np.flatnonzero(ns == i); b = m[bnd[v[m]]]; f = m[~bnd[v[m]]]; dz = z[b] - raw[b]
        bx, by = x[b], y[b]
        if W.lo and len(b) and len(f):                                                                         # few vertices on the borders of the coarse version: distance and correction from the lines between them
            t = N[S == i]; g, n = np.unique(np.sort(np.concatenate([t[:, :2], t[:, 1:], t[:, ::2]]), 1), axis=0, return_counts=True); g = g[(n == 1) & bnd[v[g]].all(1)]; n = np.ceil(np.hypot(x[g[:, 0]] - x[g[:, 1]], y[g[:, 0]] - y[g[:, 1]]) / .4).astype(int); q = np.repeat(np.arange(len(g)), np.maximum(n - 1, 0)); u = (np.arange(len(q)) - np.repeat(np.cumsum(np.maximum(n - 1, 0)) - np.maximum(n - 1, 0), np.maximum(n - 1, 0)) + 1) / n[q]
            on = lambda a: np.r_[a[b], a[g[q, 0]] * (1 - u) + a[g[q, 1]] * u]; bx, by, dz = on(x), on(y), on(z - raw)
        if len(b) and len(f) and abs(dz).max() > .002:
            d, j = cKDTree(np.c_[bx, by]).query(np.c_[x[f], y[f]], k=min(6, len(bx))); d, j = d.reshape(len(f), -1), j.reshape(len(f), -1); w = 1 / (d + .05) ** 2; t = (dz[j] * w).sum(1) / w.sum(1); z[f] += t * (1 - smooth(0, np.maximum(.45, 1.9 * abs(t)), d[:, 0]))
        q = W.S[i]; a = RELIEF.get(q["kind"], 0) * (.5 if W.lo else 1); d, _ = ht.query(np.c_[x[m], y[m]]); bed = q["group"] in ("island", "lawn")
        n = a * (.7 * fbm(x[m], y[m], .42, 3, 5) + .5 * fbm(x[m], y[m], 1.3, 2, 6)) + (.05 * smooth(.1, .9, d) * (1 + .5 * noise(x[m], y[m], .35, 9)) if bed and q["kind"] in ("mulch", "soil_dry") else 0); z[m] += n * smooth(.0, .55, d)
    b = curbs.backs(W); m = np.flatnonzero(soft & k[v] & (W.lo | (W.plotd(x, y) > curbs.NEAR - 1.5))); d, j = cKDTree(b[:, :2]).query(np.c_[x[m], y[m]]); q = (d < .25) & (abs(b[j, 2] - z[m]) < .12); z[m[q]] = b[j[q], 2] - .006          # further away soil ends at the top of the curb, whose back is left out there
    rut = 0 * x if W.lo else W.ruts(x, y); m = soft & (rut != 0); z[m] += rut[m]
    road = np.array([W.S[i]["group"] == "road" for i in ns]); d = W.near_curb(x, y, 2.0); z[road] -= .010 * (1 - smooth(.05, .45, d[road]))            # gutter
    return x, y, z, v, ns, N


def ruts_field(W):
    """wheel ruts of the dirt tracks: measured centre lines in local EN"""
    lines = [(np.array([q[:2] for q in p]), w) for p, w in D.TRACKS]
    def f(x, y):
        z = np.zeros(np.shape(x))
        for P, w in lines: d = Near([P], .1)(x, y, 6.0); z -= (.035 + .018 * noise(x, y, .5, 77)) * np.exp(-((d - .82) / .24) ** 2) * (d < 5); z += .018 * np.exp(-(d / .35) ** 2)
        return z
    return f


def emit(W, SC, P, T, S, Z):
    W.clip = defaultdict(lambda: [0, 0]); x, y, z, v, ns, N = heights(W, P, T, S); xyz = np.c_[x, y, z]; W.mesh = (xyz, N, np.zeros((len(N), 3, 3)))
    # normals: shared where the tops of neighbours meet at the same height
    f = np.cross(xyz[N[:, 1]] - xyz[N[:, 0]], xyz[N[:, 2]] - xyz[N[:, 0]]); _, w = np.unique(np.c_[v, np.round(z / .006).astype(int)], axis=0, return_inverse=True); w = w.ravel(); n = np.zeros((w.max() + 1, 3))
    for k in range(3): np.add.at(n, w[N[:, k]], f)
    n = unit(n)[w]
    for i in np.unique(ns):
        q = W.S[i]; t = np.flatnonzero(S == i); node = NODE.get(q["group"], "site/soil"); a = math.radians(q["uv_rot"])
        for zi in np.unique(Z[t]):
            tt = N[t[Z[t] == zi]]; u, j = np.unique(tt, return_inverse=True); X, Y = x[u], y[u]; mat, rgb, ao = paint.surface(W, q, W.zones[zi] if zi >= 0 else None, X, Y, z[u]); uv = np.c_[X * math.cos(a) + Y * math.sin(a), -X * math.sin(a) + Y * math.cos(a)]
            f = (rgb / paint.MEAN[mat]).max(1); W.clip[mat][0] += int((f > 1.03).sum()); W.clip[mat][1] += len(f)
            SC(node, mat).add(xyz[u], j.reshape(-1, 3), n[u], uv, np.c_[rgb / paint.MEAN[mat], ao]); W.mesh[2][t[Z[t] == zi]] = rgb[j].reshape(-1, 3, 3)
    W.on_road = np.array([q["group"] == "road" or (q["group"] == "yard" and q["kind"].startswith("asphalt")) for q in W.S])[S]; W.painted = np.array([q["group"] in ("road", "yard") for q in W.S])[S]      # where road paint may lie
    # steps between hard surfaces without a curb, and retaining walls: vertical quads between the two tops
    e = np.concatenate([np.c_[T[:, [k, (k + 1) % 3]], N[:, [k, (k + 1) % 3]], S] for k in range(3)]); lo = e[:, :2].min(1), e[:, :2].max(1); key = lo[0] * len(P) + lo[1]; o = np.argsort(key, kind="stable"); e, key = e[o], key[o]; p = np.flatnonzero(key[1:] == key[:-1]); a, b = e[p], e[p + 1]; p = a[:, 4] != b[:, 4]; a, b = a[p], b[p]
    za, zb = z[a[:, 2:4]], z[b[:, [3, 2]]]; up = za.sum(1) >= zb.sum(1); H = np.where(up[:, None], a[:, 2:4], b[:, 2:4]); L = np.where(up[:, None], b[:, [3, 2]], a[:, [3, 2]]); hs = np.where(up, a[:, 4], b[:, 4]); d = z[H] - z[L]; m = d.max(1) > .004; H, L, hs, d = H[m], L[m], hs[m], d[m]; r = d.min(1) < -.001
    H, L, hs, d = np.vstack([H, L[r][:, ::-1]]), np.vstack([L, H[r][:, ::-1]]), np.r_[hs, hs[r]], np.maximum(np.vstack([d, -d[r][:, ::-1]]), 0)                                 # where the tops cross each other both sides get their face
    A, B = xyz[H[:, 0]], xyz[H[:, 1]]; D_, C_ = A - np.c_[np.zeros((len(A), 2)), d[:, 0]], B - np.c_[np.zeros((len(A), 2)), d[:, 1]]; Q = np.stack([B, A, D_, C_], 1); w = np.hypot(*(B - A)[:, :2].T); s0 = (A[:, 0] + A[:, 1]) % 7; uv = np.stack([np.c_[s0 + w, z[H[:, 1]]], np.c_[s0, z[H[:, 0]]], np.c_[s0, z[L[:, 0]]], np.c_[s0 + w, z[L[:, 1]]]], 1); g = np.array([W.S[i]["kind"] for i in hs]); big = d.max(1) > .3
    for m, mat, c in ((big, "concrete_fair", (.36, .34, .30)), (~big & (g != "asphalt_old"), "site_concrete", (.36, .34, .305)), (~big & (g == "asphalt_old"), "site_asphalt_old", (.092, .085, .074))):
        if m.any(): k = np.stack([np.ones(m.sum()), np.ones(m.sum()), np.full(m.sum(), .6), np.full(m.sum(), .6)], 1); (SC("site/walls", mat, rt="self") if m is big else SC("site/sidewalks", mat)).quads(Q[m], uv[m], np.concatenate([np.broadcast_to(np.asarray(c) / paint.MEAN[mat], (m.sum(), 4, 3)) * (1 - .25 * (1 - k[..., None])), k[..., None]], 2))
    # small faces on the plot line where the paving outside is higher; where the plot is higher the plaza builds them
    e = np.array(W.P["edge"]); e = np.vstack([e, e[:1]]); A, B = e[:-1], e[1:]; m = ((A[:, 2] - A[:, 3] > .001) | (B[:, 2] - B[:, 3] > .001)) & (A[:, 2] - A[:, 3] > -.004) & (B[:, 2] - B[:, 3] > -.004); m &= contains_xy(W.window, A[:, 0], A[:, 1]) if W.window else True; A, B = A[m], B[m]; w = np.hypot(*(B - A)[:, :2].T); s0 = A[:, 0] % 7
    lo = lambda q: np.c_[q[:, :2], np.minimum(q[:, 3], q[:, 2]) - .01]; SC("site/sidewalks", "site_concrete").quads(np.stack([lo(B), lo(A), A[:, :3], B[:, :3]], 1), np.stack([np.c_[s0 + w, 0 * w], np.c_[s0, 0 * w], np.c_[s0, 0 * w + .03], np.c_[s0 + w, 0 * w + .03]], 1), np.r_[np.array([.30, .27, .235]) / paint.MEAN["site_concrete"], .7])
    # a skirt at the outer border hides the joint with the far terrain
    x0, x1, y0, y1 = W.G["zone"]; e = np.concatenate([np.c_[N[:, k], N[:, (k + 1) % 3]] for k in range(3)]); m = np.zeros(len(e), bool)
    for c, val in ((x, x0), (x, x1), (y, y0), (y, y1)): m |= (abs(c[e[:, 0]] - val) < .01) & (abs(c[e[:, 1]] - val) < .01)
    e = e[m]; A, B = xyz[e[:, 0]], xyz[e[:, 1]]; dn = np.array([0, 0, -.6]); SC("site/soil", "site_soil").quads(np.stack([B, A, A + dn, B + dn], 1), np.stack([B[:, :2], A[:, :2], A[:, :2], B[:, :2]], 1), np.r_[np.array([.36, .29, .2]) / paint.MEAN["site_soil"], 1])


def build(window=None, lo=False):
    t0 = time.time(); W = World(window, lo); SC = Scene(); print(f"{'coarse version' if lo else 'full version'}: survey {time.time() - t0:.1f}s", flush=True); W.ruts = ruts_field(W); W.points = marks.stain_points(W); W.zones = paint.zones(W)
    prep = W.strips.buffer(.004); prepare(prep); W.strip_vertices = lambda P: contains_xy(prep, P[:, 0], P[:, 1])
    P, T, S, Z = plan(W); print(f"  plan {len(P)} points, {len(T)} triangles {time.time() - t0:.1f}s", flush=True); emit(W, SC, P, T, S, Z); W.H, W.mesh_z = marks.Surface(W), marks.MeshHeight(*W.mesh); W.road_z = marks.MeshHeight(*W.mesh, W.on_road) if W.on_road.any() else W.mesh_z; print(f"  surfaces {SC.tris()} {time.time() - t0:.1f}s", flush=True)
    if clip := {k: f"{100 * a / b:.0f} %" for k, (a, b) in W.clip.items() if a > .01 * b}: print("  too bright for their material:", clip)
    curbs.build(W, SC); print(f"  + curbs {SC.tris()} {time.time() - t0:.1f}s, {W.risen:.0f} m of them lower than the ground behind", flush=True); marks.build(W, SC); print(f"  + markings, details {SC.tris()} {time.time() - t0:.1f}s", flush=True)
    return W, SC


def main():
    a = sys.argv; opt = lambda k: a[a.index(k) + 1] if k in a else None; w = opt("--box"); out = Path(opt("--out") or ROOT / "assets/geo/site_ground.glb")
    if w or "--lo" in a: paint.means()
    else: paint.materials()
    for lo in [True] if "--lo" in a else [False] if w else [False, True]:
        W, SC = build([float(v) for v in w.split(",")] if w else None, lo); x0, x1, y0, y1 = W.G["zone"]; c = W.plot.centroid; path = out.with_name(out.stem + "_lo.glb") if lo else out
        rep, mb = SC.save(path, (x0, y0, TILE, math.ceil((x1 - x0) / TILE), math.ceil((y1 - y0) / TILE), (c.x, c.y)), WHOLE); print(f"{path.name}: {sum(r[1] for r in rep)} triangles, {mb:.1f} MB, {len(rep)} nodes", flush=True); part = defaultdict(lambda: [0, 0, 0])
        for name, t, v, _ in rep: q = part[name.split("@")[0]]; q[0] += 1; q[1] += t; q[2] += v
        for name, q in part.items(): print("  %-16s %3d tiles %7d triangles %7d vertices" % (name, *q))


if __name__ == "__main__":
    main()
