"""Colours of the ground (build_ground.py): materials of our own, traffic, dust, stains, patches, sand that creeps over the asphalt.
All colours are absolute albedos (linear); the builder divides them by the mean of the material to get COLOR_0."""
import json, subprocess
from pathlib import Path

import numpy as np
import shapely
from shapely import contains_xy, unary_union
from shapely.geometry import LineString, MultiPolygon, Point, Polygon
from shapely.ops import linemerge

import build_ground_data as D
from build_ground_lib import Near, cum, fbm, mix, noise, resample, rnd, smooth

DATA = Path(__file__).resolve().parents[2] / "data"
MEAN = {}
lin = lambda h: np.array([(v / 12.92 if v <= .04045 else ((v + .055) / 1.055) ** 2.4) for v in (int(h[i:i + 2], 16) / 255 for i in (1, 3, 5))])
DUST, PALE = np.array([.33, .283, .222]), np.array([.40, .352, .285])                  # settled dust, sandy film

# id: (base material, colour, changes).  Bright colours: COLOR_0 can only darken
OWN = dict(site_asphalt=("asphalt", "#ffffff", {}), site_asphalt_old=("asphalt_old", "#ffffff", {}), site_brick=("paver_brick", "#ffffff", {}), site_paver=("paver_grey", "#ffffff", {}), site_concrete=("concrete_light", "#ffffff", {}),
           site_soil=("soil_dry", "#ffffff", {}), site_mulch=("mulch", "#ffffff", {}), site_gravel=("gravel", "#ffffff", {}), site_grass_dry=("grass_dry", "#ffffff", {}), site_scrub=("scrub", "#ffffff", {}), site_lawn=("grass_lawn", "#ffffff", {}), site_slabs=("stone_beige_slabs", "#ffffff", {}),
           site_curb_dark=("curb_white", "#8a8a88", {}), site_iron=("metal_coated", "#6b6762", dict(metal=.55, rough=.62, tile=.6, relief=0)))
KIND = dict(asphalt="site_asphalt", asphalt_old="site_asphalt_old", asphalt_red="asphalt_red", paver_brick="site_brick", paver_grey="site_paver", concrete_light="site_concrete", stone_beige_slabs="site_slabs", soil_dry="site_soil", soil="site_soil", mulch="site_mulch", gravel="site_gravel",
            grass_dry="site_grass_dry", scrub="site_scrub", grass_lawn="site_lawn")


def materials():
    """write data/materials.d/site_ground.json, merge, read the means"""
    base = {}
    for f in ("textures_ext", "textures_int", "zz_seed"):
        for k, v in json.loads((DATA / f"materials.d/{f}.json").read_text()).items(): base.setdefault(k, v)
    base["metal_coated"] = {**base["steel_painted_dark"]}; out = {}
    for k, (b, c, ch) in OWN.items():
        d = {**base[b], **ch, "color": c}; d["avg"] = [round(float(v), 4) for v in np.array(base[b]["avg"]) / lin(base[b]["color"]) * lin(c)]; out[k] = d
    t = '{\n"_doc": "Materials of the ground mesh (pipeline/site/build_ground*.py): the texture sets of the Materials team in light, neutral colours. The colour of the place comes from COLOR_0 of site_ground.glb.",\n' + ",\n".join(f'"{k}": {json.dumps(v)}' for k, v in out.items()) + "\n}\n"; p = DATA / "materials.d/site_ground.json"
    if not p.exists() or p.read_text() != t: p.write_text(t)
    subprocess.run(["node", str(DATA.parent / "tools/merge-materials.mjs")], check=True, stdout=subprocess.DEVNULL); means()


def means():
    for k, v in json.loads((DATA / "materials.json").read_text()).items():
        if v.get("avg"): MEAN[k] = np.maximum(np.array(v["avg"], float), 1e-4)


# ------------------------------------------------------------------------------------------------ traffic
class Traffic:
    """where cars drive: lanes of the survey plus the turning paths of objects.json"""
    def __init__(s, W):
        z = W.G["zone"]; s.paths, s.stop = [], []
        for l in W.G["lanes"]: s.paths.append((np.array(l["path"], float)[:, :2], l["width"])); s.stop.append([])
        for t in W.O["traffic_paths"]:
            P = np.array(t["path"], float)[:, :2]; a = cum(P); c = resample(P, 1.0); m = (c[:, 0] > z[0] - 5) & (c[:, 0] < z[1] + 5) & (c[:, 1] > z[2] - 5) & (c[:, 1] < z[3] + 5); i = np.flatnonzero(m)
            if len(i) < 5: continue
            q = np.linspace(0, a[-1], len(c)); s.paths.append((c[i[0]:i[-1] + 1], 3.1)); s.stop.append([p["s"] - q[i[0]] for p in t.get("stop_at", [])])
        s.near = [Near([P], .25) for P, _ in s.paths]; s.arc = [np.linspace(0, cum(P)[-1], len(n.P)) for (P, _), n in zip(s.paths, s.near)]

    def __call__(s, x, y):
        """-> driven 0..1, wheel tracks, middle of the lane, distance to the nearest lane axis, waiting before a stop line"""
        p = np.c_[x, y]; tr, ce, st, dm = (np.zeros(len(p)) for _ in range(4)); dm += 9
        for n, a, stops in zip(s.near, s.arc, s.stop):
            d, i = n.t.query(p, distance_upper_bound=3.0); ok = np.isfinite(d)
            if not ok.any(): continue
            d = np.where(ok, d, 9); dm = np.minimum(dm, d); tr = np.maximum(tr, np.exp(-((d - .8) / .34) ** 2)); ce = np.maximum(ce, np.exp(-(d / .42) ** 2)); q = a[np.where(ok, i, 0)]
            for e in stops: st = np.maximum(st, np.where(ok & (q < e + 1.0), np.exp(-np.maximum(e - q, 0) / 9.0), 0) * np.exp(-(d / 1.3) ** 2))
        return smooth(2.3, 1.2, dm), tr, ce, dm, st


# ------------------------------------------------------------------------------------------------ patches and sand
def zones(W):
    """polygons that are cut into the ground: [{poly, type, ...}], later ones win"""
    Z = []; hard = unary_union([p for p, o, f in zip(W.polys, W.own, W.soft) if o and not f]); W.hard = hard
    for t, pts in D.PATCHES:
        g = Polygon(D.b(pts)).intersection(W.road)
        if g.area > .05: Z.append(dict(poly=g, type=t))
    g = creep(W, hard)
    if not g.is_empty: Z.append(dict(poly=g, type="sand"))
    return Z


def creep(W, hard):
    """sand and soil that lies on the edge of the paving where no curb holds it back: a band with a ragged border"""
    from build_ground import lines_of
    from build_ground_curbs import normals2
    soft = unary_union([p for p, o, f in zip(W.polys, W.own, W.soft) if o and f]); L = hard.boundary.intersection(soft.boundary); L = L.difference(W.strips.buffer(.03)).difference(W.plot.boundary.buffer(.05)); L = linemerge([l for l in lines_of(L) if l.length > .01]); out = []
    for l in lines_of(L):
        if l.length < .6: continue
        c = np.array(l.coords); m = l.interpolate(.5, normalized=True); r = float(W.spacing(m.x, m.y)); c = resample(c, .26 if r < .8 else .45 if r < 1.4 else .9); n = normals2(c)[0]; h = len(c) // 2; side = 1 if hard.contains(Point(*(c[h] + n[h] * .04))) else -1; s = cum(c)
        w = .12 + .30 * fbm(c[:, 0], c[:, 1], .33, 2, 41) + .22 * fbm(c[:, 0], c[:, 1], 1.4, 2, 42); w = np.clip(w, .0, .75) * smooth(0, .8, np.minimum(s, s[-1] - s)); q = c + n * (w * side)[:, None]
        for a, b, d, e in zip(c, c[1:], q[1:], q): 
            g = Polygon([a, b, d, e])
            if g.is_valid and g.area > 1e-4: out.append(g)
    g = unary_union(out, grid_size=.001).intersection(hard, grid_size=.001) if out else Polygon(); return MultiPolygon([p for p in (g.geoms if hasattr(g, "geoms") else [g]) if p.geom_type == "Polygon" and p.area > .01])


# ------------------------------------------------------------------------------------------------ surfaces
def tone(c, *f):
    """albedo times factors, one value per point"""
    t = np.ones(len(f[0]))
    for v in f: t = t * v
    return np.asarray(c)[None] * t[:, None]


def over(c, film, t): return c * (1 - t[:, None]) + np.asarray(film)[None] * t[:, None]


def surface(W, q, zone, x, y, z):
    """-> material id, albedo Nx3, occlusion N"""
    k, g = q["kind"], q["group"]; mat = KIND[k]; n1, n2, n3 = fbm(x, y, .043, 3, 1), fbm(x, y, .29, 3, 2), fbm(x, y, 1.25, 2, 3); u = .5 + .5 * fbm(x, y, .16, 3, 7)
    dw = W.near_wall(x, y, 4.0); ao = 1 - .42 * np.exp(-dw / .4); de = W.near_edge(x, y, 6.0)
    if zone and zone["type"] == "sand":
        c = tone((.35, .29, .215), 1 + .16 * n2 + .12 * n3); d = shapely.distance(shapely.points(x, y), W.hard.boundary); return "site_soil", c * (1 - .32 * smooth(.02, .3, d))[:, None], ao
    if g == "road" or (g == "yard" and k.startswith("asphalt")):
        on, tr, ce, dm, st = W.traffic(x, y); dc = W.near_curb(x, y, 2.0); ao = ao - .34 * np.exp(-dc / .085)
        if g == "yard" or q["id"] in ("road_s", "amb_drive", "road_ne_apron"): on = np.maximum(on, .8)
        f = [1 + .14 * n1 + .08 * n2 + .05 * n3, 1 + .20 * smooth(1.15, 1.7, dm) * smooth(3.2, 2.2, dm) - .20 * tr - .13 * ce, 1 - .30 * st * (.55 * tr + .8 * ce), stains(W, x, y)]
        base = dict(asphalt=(.122, .1175, .111), asphalt_old=(.150, .141, .127), asphalt_red=(.285, .0525, .056), paver_brick=(.29, .135, .108)).get(k, (.15, .14, .125))
        c = tone(base, *f); t = .62 * np.exp(-de / .19) * (.30 + .95 * u) + .24 * np.exp(-de / .85) * u + (1 - on) * smooth(.30, .85, u + .12 * n2) * (.42 if g == "road" else .3)
        if q["id"] == "yard_main": t = t + .45 * smooth(.35, .8, .5 + .5 * fbm(x, y, .06, 3, 14) + .012 * np.maximum(-y + 10, 0))
        if zone: c = c * dict(new=.62, old=1.22, seal=.42)[zone["type"]]; t = t * .55
        return mat, over(c, DUST if k != "asphalt_red" else (.29, .10, .09), np.clip(t, 0, .82)), np.clip(ao, .3, 1)
    if g in ("sidewalk", "yard") or (g == "island" and k not in ("mulch", "soil_dry", "scrub", "grass_dry", "gravel")) or k in ("concrete_light", "asphalt_old"):
        dh = shapely.distance(shapely.points(x, y), W.softline) if hasattr(W, "softline") else 9 * np.ones(len(x)); base = dict(paver_brick=(.285, .137, .105), paver_grey=(.335, .312, .272), concrete_light=(.40, .377, .335), stone_beige_slabs=(.47, .385, .28), asphalt_old=(.15, .141, .127), gravel=(.37, .33, .27)).get(k, (.3, .28, .25))
        if q["id"] == "w_forecourt": base = (.33, .305, .262)
        c = tone(base, 1 + .13 * n1 + .10 * n2 + .05 * n3); t = .20 * smooth(.35, .9, u) + .42 * np.exp(-dh / .3) * u; c = over(c, PALE if k != "asphalt_old" else DUST, np.clip(t, 0, .6)); dirt = .30 * np.exp(-de / .16) + .16 * smooth(.62, .95, .5 + .5 * fbm(x, y, .5, 3, 21)); return mat, c * (1 - np.clip(dirt, 0, .5))[:, None], np.clip(ao, .3, 1)
    base, a = dict(scrub=((.265, .222, .118), .22), grass_dry=((.36, .272, .142), .20), grass_lawn=((.092, .142, .038), .22), soil_dry=((.375, .292, .195), .20), soil=((.24, .175, .115), .2), mulch=((.135, .088, .055), .25), gravel=((.37, .325, .26), .14))[k]
    c = tone(base, 1 + a * n1 + a * .8 * n2 + a * .6 * n3); e = shapely.distance(shapely.points(x, y), W.softline) if hasattr(W, "softline") else 9 * np.ones(len(x)); c = over(c, DUST if k in ("mulch", "grass_lawn") else PALE, .35 * np.exp(-e / .28) * u)
    if g == "path": c = c * (1 - .10 * n3)[:, None]
    return mat, c, np.clip(ao - (.22 * np.exp(-e / .10) if g == "island" else 0), .3, 1)


def stains(W, x, y):
    """oil and drips: darkness factor"""
    if not len(W.stains): return np.ones(len(x))
    from scipy.spatial import cKDTree
    d, i = cKDTree(W.stains[:, :2]).query(np.c_[x, y], k=2, distance_upper_bound=2.5); f = np.ones(len(x))
    for k in range(2): ok = np.isfinite(d[:, k]); q = W.stains[np.where(ok, i[:, k], 0)]; f *= np.where(ok, 1 - q[:, 3] * smooth(1.0, .15, np.where(ok, d[:, k], 9) / q[:, 2]), 1)
    return f
