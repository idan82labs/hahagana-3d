"""Colours of the ground (build_ground.py): materials of our own, traffic, dust, stains, patches, sand that creeps over the asphalt.
All colours are absolute albedos (linear); the builder divides them by the mean of the material to get COLOR_0."""
import json, subprocess
from pathlib import Path

import numpy as np
import shapely
from shapely import unary_union
from shapely.geometry import MultiPolygon, Point, Polygon
from shapely.ops import linemerge

import build_ground_data as D
from scipy.spatial import cKDTree

from build_ground_lib import cum, fbm, noise, normals2, resample, rnd, smooth, unit

DATA = Path(__file__).resolve().parents[2] / "data"
MEAN = {}
lin = lambda h: np.array([(v / 12.92 if v <= .04045 else ((v + .055) / 1.055) ** 2.4) for v in (int(h[i:i + 2], 16) / 255 for i in (1, 3, 5))])
DUST, PALE = np.array([.33, .283, .222]), np.array([.40, .352, .285])                  # settled dust, sandy film

# id: (base material, colour, changes).  Bright colours: COLOR_0 can only darken
OWN = dict(site_asphalt=("asphalt", "#ffffff", {}), site_asphalt_old=("asphalt_old", "#ffffff", {}), site_brick=("paver_grey", "#ffffff", {}), site_paver=("paver_grey", "#ffffff", {}), site_concrete=("concrete_light", "#ffffff", {}),
           site_soil=("soil_dry", "#ffffff", {}), site_mulch=("soil", "#ffffff", dict(tile=2.2)), site_gravel=("gravel", "#ffffff", {}), site_grass_dry=("grass_dry", "#ffffff", {}), site_scrub=("scrub", "#ffffff", {}), site_lawn=("grass_lawn", "#ffffff", dict(macro=1.1)), site_slabs=("stone_beige_slabs", "#ffffff", {}),
           site_curb_dark=("curb_white", "#8a8a88", {}), site_iron=("metal_coated", "#d8d0c6", dict(metal=.12, rough=.72, tile=.6, relief=0)))
KIND = dict(asphalt="site_asphalt", asphalt_old="site_asphalt_old", asphalt_red="site_asphalt", paver_brick="site_brick", paver_grey="site_paver", concrete_light="site_concrete", stone_beige_slabs="site_slabs", soil_dry="site_soil", soil="site_soil", mulch="site_mulch", gravel="site_gravel",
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
        z = W.G["zone"]; s.paths, s.stop, s.flow, s.nl = [], [], [], len(W.G["lanes"])                         # flow: how strongly the traffic colours the lane
        for l in W.G["lanes"]: s.paths.append((np.array(l["path"], float)[:, :2], l["width"])); s.stop.append([]); s.flow.append(dict(through=1, left=.88, right=.80, merge=.6, local=.8, brt=.55)[l["use"]])
        for t in W.O["traffic_paths"]:
            P = np.array(t["path"], float)[:, :2]; a = cum(P); c = resample(P, 1.0); m = (c[:, 0] > z[0] - 5) & (c[:, 0] < z[1] + 5) & (c[:, 1] > z[2] - 5) & (c[:, 1] < z[3] + 5); i = np.flatnonzero(m)
            if len(i) < 5: continue
            q = np.linspace(0, a[-1], len(c)); s.paths.append((c[i[0]:i[-1] + 1], 3.1)); s.stop.append([p["s"] - q[i[0]] for p in t.get("stop_at", [])]); s.flow.append(.95 * t["share"] ** .5)
        s.trees = []; e = lambda p: z[0] + 6 < p[0] < z[1] - 6 and z[2] + 6 < p[1] < z[3] - 6; s.inside = [(e(P[0]), e(P[-1])) for P, _ in s.paths]                                                  # ends within the model fade out
        for P, _ in s.paths: q = resample(P, .25); d = np.gradient(q, axis=0); d /= np.maximum(np.hypot(*d.T)[:, None], 1e-9); s.trees.append((cKDTree(q), cum(q), np.c_[-d[:, 1], d[:, 0]], q))

    def __call__(s, x, y):
        """-> driven 0..1, film of rubber and oil 0..1 in streaks along the lanes, distance to the nearest lane axis, waiting before a stop line, tone of the asphalt strip.
        Where several paths run over the same place the strongest counts, so that the streaks stay visible.
        Measured across Bar-Yehuda: lane middles .10 - .125, between the lanes .17 - .20, dusty margins .25 - .30"""
        p = np.c_[x, y]; sum4, st, dm, tone_, best = np.zeros(len(p)), np.zeros(len(p)), np.full(len(p), 9.0), np.ones(len(p)), np.full(len(p), 9.0)
        for k, ((t, a, n, q), stops) in enumerate(zip(s.trees, s.stop)):
            d, i = t.query(p, distance_upper_bound=3.0); m = np.flatnonzero(np.isfinite(d))
            if not len(m): continue
            i = i[m]; v = p[m] - q[i]; d = (v * n[i]).sum(1); r = np.abs(d); arc = a[i]; path = k >= s.nl; w = np.zeros(len(m)); far = np.abs(v[:, 0] * n[i, 1] - v[:, 1] * n[i, 0]); end = np.ones(len(m))            # far = beyond the end of the lane
            for e, inside in ((arc, s.inside[k][0]), (a[-1] - arc, s.inside[k][1])): end *= smooth(-1, 11, e - far) if inside else 1.0
            for e in stops: w = np.maximum(w, np.where(arc < e + 1.0, np.exp(-np.maximum(e - arc, 0) / 14.0), 0))
            streak = noise(d * 1.55 + k * 7.31, arc * .012, 1, 91) * .8 + noise(d * 3.1 + k * 3.17, arc * .03, 1, 92) * .55; band = np.exp(-(r / 1.02) ** 4) * .62 + np.exp(-((r - .80) / .30) ** 2) * .15 + np.exp(-(r / .40) ** 2) * (.10 + .20 * w)
            f = np.clip(band * (1 + .55 * streak) * (1 + .22 * w) * s.flow[k], 0, .97) * end
            sum4[m] += f ** 4; dm[m] = np.minimum(dm[m], r); st[m] = np.maximum(st[m], w * np.exp(-(r / 1.3) ** 2))
            if not path: c = r < np.minimum(best[m], s.paths[k][1] / 2 + .3); g = m[c]; best[g] = r[c]; tone_[g] = 1 + (.17 * (rnd(k, 0, 94) - .5) + .04 * noise(arc[c] * .012, np.full(c.sum(), k * 3.1), 1, 95)) * end[c]
        return smooth(2.3, 1.2, dm), np.minimum(sum4 ** .25, .97), dm, st, tone_


# ------------------------------------------------------------------------------------------------ patches and sand
def zones(W):
    """polygons that are cut into the ground: [{poly, type, ...}], later ones win"""
    Z = []; hard = unary_union([p for p, o, f in zip(W.polys, W.own, W.wild) if o and not f]); W.hard = hard
    for t, pts in D.PATCHES if not W.lo else [q for q in D.PATCHES if q[0] == "old"]:
        g = Polygon(D.b(pts)).intersection(W.road)
        if g.area > .05: Z.append(dict(poly=g, type=t))
    g = Polygon() if W.lo else creep(W, hard)
    if not g.is_empty: Z.append(dict(poly=g, type="sand"))
    return Z


def creep(W, hard):
    """sand and soil that lies on the edge of the paving where no curb holds it back: a band with a ragged border"""
    from build_ground import lines_of
    from build_ground_curbs import normals2
    soft = unary_union([p for p, o, f in zip(W.polys, W.own, W.wild) if o and f]); L = hard.boundary.intersection(soft.boundary); L = L.difference(W.strips.buffer(.03)).difference(W.plot.boundary.buffer(.05)); L = linemerge([l for l in lines_of(L) if l.length > .01]); out = []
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


# measured albedos: medians of the 2026 orthophoto per area, scaled to road paint = .60, shadows and plants left out.  Roads and asphalt yards lie at .85 of that scale: driven lanes .07, between them .10,
# northeast arm .16, the level of sunlit asphalt in the day pictures of the brochure
BASE = dict(asphalt=(.094, .092, .089), asphalt_old=(.112, .105, .095), asphalt_red=(.150, .0085, .0115), paver_brick=(.315, .226, .198), paver_grey=(.330, .303, .272), concrete_light=(.375, .350, .312), stone_beige_slabs=(.560, .528, .490), gravel=(.33, .285, .235),
            scrub=(.178, .137, .088), grass_dry=(.215, .160, .102), grass_lawn=(.070, .092, .032), soil_dry=(.275, .200, .138), soil=(.20, .145, .10), mulch=(.215, .168, .128))
VARY = dict(scrub=.24, grass_dry=.20, grass_lawn=.22, soil_dry=.17, soil=.2, mulch=.24, gravel=.13)
OF = dict(yard_main=(.141, .130, .117), fs_yard=(.131, .116, .098), amb_yard=(.146, .126, .107), s_path=(.205, .180, .152), road_s=(.115, .104, .089), road_ne_apron=(.172, .153, .138), amb_drive=(.152, .130, .111), sw_ne_grey=(.144, .133, .115), cul_walk=(.335, .228, .195), w_forecourt=(.330, .303, .283), nat_lane_gravel=(.300, .255, .215),
          nat_soil_mid=(.265, .180, .120), nat_soil_ne=(.225, .160, .108), nat_spoil=(.340, .270, .205), track_ne=(.285, .222, .165), track_nw=(.235, .180, .132), track_n=(.225, .172, .125), w_lot_dirt=(.255, .190, .134), s_s_field=(.21, .162, .108), med_BY_E1=(.19, .152, .108), cem_ground=(.225, .167, .110), yard_dusty=(.305, .265, .225))
BED = dict(med_NE=(.285, .208, .150), isl_N=(.262, .192, .140), isl_E=(.255, .190, .140), isl_W=(.258, .216, .182), isl_S=(.205, .168, .135))                  # soil in the islands
BARE, WEEDS, PATCHY = np.array([.295, .208, .142]), np.array([.122, .120, .060]), dict(scrub=(.80, .55), grass_dry=(.55, .30), soil_dry=(0, .50))      # patches in natural ground: colours, share by kind
GREY, SAND, SWEPT = np.array([.144, .127, .114]), np.array([.305, .262, .205]), np.array([.128, .114, .104])      # dust in the lanes nobody drives on, sand in the gutter, pale zones of the junction


RED_WORN = .125                                                                             # share of asphalt that shows through the red everywhere
RED_DUST = np.array([.115, .080, .072])                                                 # dust on the red lanes: greyer dust turns the red pink
DUSTY_ROAD = .73                                                                        # sand on asphalt is a thin film: darker than sand on paving
FILM = np.array([.42, .36, .33])                                                        # how much rubber and oil darken the middle of a lane: they take more of the red, driven lanes look cooler than the dust beside them
TONE = dict(mid=np.array([.152, .138, .128]), soft=np.array([.113, .106, .100]), old=np.array([.217, .190, .174]))     # asphalt of the northeast arms and of the lane at our corner


def tones(W, x, y, zone):
    """albedo of the clean road, from soft fields and the step in the northeast arm"""
    c = np.broadcast_to(np.array(BASE["asphalt"]), (len(x), 3)); w = 1 + .5 * fbm(x, y, .13, 3, 61)
    for kind, near, a, b in W.tones: d = near(x, y, b * 1.6) * w; c = over(c, TONE[kind], smooth(b, a, d))
    return over(c, TONE["old"], np.ones(len(x))) if zone and zone["type"] == "old" else c


class Pale:
    """pale zones between the paths of the junction, swept by the tyres into streaks (D.DUSTY)"""
    def __init__(s): s.t = [(cKDTree(q := resample(np.array(D.b(L), float), .25)), cum(q), normals2(q)[0], q, a, b, f) for L, a, b, f in D.DUSTY]

    def __call__(s, x, y):
        p = np.c_[x, y]; out = np.zeros(len(p))
        for k, (t, arc, n, q, a, b, f) in enumerate(s.t):
            d, i = t.query(p, distance_upper_bound=b * 1.4); m = np.flatnonzero(np.isfinite(d))
            if not len(m): continue
            i = i[m]; o = ((p[m] - q[i]) * n[i]).sum(1); w = noise(o * 1.5 + k * 9.1, arc[i] * .06, 1, 71) * .8 + noise(o * 3.6 + k * 2.3, arc[i] * .1, 1, 72) * .5; g = f * smooth(b, a, d[m] * (1 + .30 * fbm(x[m], y[m], .35, 2, 73))) * np.clip(.92 + .34 * w, .15, 1.15); out[m] = np.maximum(out[m], g)
        return np.clip(out, 0, 1)


def base_of(q):
    """albedo of a surface: measured per area, else per kind"""
    k, name = q["kind"], q["id"].split("~")[0]; return (BED.get(name.split(".")[0]) if q["group"] == "island" and k in ("mulch", "soil_dry") else None) or OF.get(name) or BASE[k]


class Borders:
    """where two kinds of natural ground meet their colours run into each other over 1 to 5 m, wider and narrower by turns; gravel ends more sharply"""
    def __init__(s, W):
        s.t, wild = {}, W.own & W.wild; firm = np.array([q["kind"] == "gravel" for q in W.S]); base = np.array([base_of(q) if w else (0, 0, 0) for q, w in zip(W.S, wild)], float)
        for i in np.flatnonzero(wild):
            P, C, F = [], [], []
            for r in [W.S[i]["poly"], *W.S[i]["holes"]]:
                r = np.array(r, float)[:, :2]; c = resample(np.vstack([r, r[:1]]), .7); n = normals2(c)[0]
                for d in (-.06, .06): q = c + n * d; j = W.M.index(q[:, 0], q[:, 1]); m = (j >= 0) & (j != i) & wild[j]; P.append(c[m]); C.append(base[j[m]]); F.append(firm[j[m]] | firm[i])
            if sum(map(len, P)): s.t[W.S[i]["id"]] = cKDTree(np.concatenate(P)), np.concatenate(C), np.concatenate(F)

    def __call__(s, q, x, y):
        """-> albedo of the ground beyond the nearest border, its share 0..(1/2)"""
        if q["id"] not in s.t: return np.zeros((len(x), 3)), np.zeros(len(x))
        t, C, F = s.t[q["id"]]; d, j = t.query(np.c_[x, y], k=min(6, len(C))); d, j = d.reshape(len(x), -1), j.reshape(len(x), -1); w = 1 / (d + .3) ** 2; reach = 1.2 + 4.2 * np.clip(.5 + .8 * fbm(x, y, .09, 2, 65), 0, 1); reach = reach * np.where(F[j[:, 0]], .4, 1)
        return (C[j] * w[..., None]).sum(1) / w.sum(1)[:, None], .5 * (1 - smooth(0, 1, d[:, 0] / reach))


def red_wear(W, q, x, y):
    """share of bare asphalt on the red lanes: even up to their sharp rims (the few frayed places are pieces of their own, build_ground_wear.chips), a little more in some thin places.  The coarse mesh has
    no points inside the lanes and gets the mean"""
    if W.lo: return np.full(len(x), .10)
    r = np.array(shapely.Polygon(q["poly"]).minimum_rotated_rectangle.exterior.coords); e = np.diff(r, axis=0)[:2]; t = unit(e[np.argmax(np.hypot(*e.T))]); u, v = x * t[0] + y * t[1], y * t[0] - x * t[1]           # along and across the lane: tyres wear it in stripes
    return RED_WORN * np.clip(1 + 1.1 * fbm(u * .11, v * 1.15, 1, 2, 78), .15, 2.2) + .26 * smooth(.70, .98, .5 + .6 * fbm(x, y, .35, 3, 79))


def surface(W, q, zone, x, y, z):
    """-> material id, albedo Nx3, occlusion N"""
    from build_ground_paving import near_laid
    k, g, name = q["kind"], q["group"], q["id"].split("~")[0]; mat = KIND[k]; n1, n2, n3 = fbm(x, y, .043, 3, 1), fbm(x, y, .29, 3, 2), fbm(x, y, 1.25, 2, 3); u = np.clip(.5 + .62 * fbm(x, y, .16, 3, 7), 0, 1)
    dw = W.near_wall(x, y, 4.0); ao = 1 - .42 * np.exp(-dw / .4); de = W.near_edge(x, y, 6.0); base = base_of(q); mat = "site_soil" if k == "mulch" and base[0] > .19 else mat
    if zone and zone["type"] == "sand":
        d = shapely.distance(shapely.points(x, y), W.hard.boundary); return "site_soil", tone((.30, .245, .180), 1 + .16 * n2 + .12 * n3, 1 - .30 * smooth(.02, .3, d)), ao
    if g == "road" or (g == "yard" and k.startswith("asphalt")):
        on, film, dm, st, strip = W.traffic(x, y); dc = W.near_curb(x, y, 2.0); ao = ao - .34 * np.exp(-dc / .085); quiet = g == "yard" or name in ("road_s", "amb_drive", "road_ne_apron", "ss_bays"); on = np.maximum(on, .75) if quiet else on; film = film * (.42 if quiet else .5 if k == "asphalt_red" else 1)
        base = tones(W, x, y, zone) if name == "road_main" else np.broadcast_to(np.asarray(base) * (.89 if g == "yard" else 1), (len(x), 3)); film = film * np.clip(1.32 - 2.1 * base[:, 1], .5, 1); pale = W.pale(x, y) if name == "road_main" else np.zeros(len(x)); film = film * (1 - .85 * pale)
        c = base * ((1 + .05 * n1 + .06 * n2 + .05 * n3) * strip * stains(W, x, y))[:, None] * (1 - film[:, None] * FILM)
        idle = (1 - on) * (.52 + .48 * smooth(.2, .85, u + .15 * n2)); wide = .55 + .95 * smooth(.3, .8, .5 + .6 * fbm(x, y, .055, 2, 15)); edge = .78 * np.exp(-(de / wide) ** 1.5) * (.45 + .65 * u)
        if k == "asphalt_red": c = over(over(c, BASE["asphalt"], red_wear(W, q, x, y)), RED_DUST, np.clip(.5 * edge, 0, .5))
        else: c = over(c, GREY, np.clip(idle * .56 + edge, 0, .9))
        c = over(c, SAND * DUSTY_ROAD, np.clip(.72 * np.exp(-de / .17) * (.25 + .95 * u), 0, .8)); c = over(c, SWEPT, .92 * pale)
        if name == "yard_main": c = over(c, SAND * DUSTY_ROAD, .62 * smooth(.45, .95, .5 + .55 * fbm(x, y, .06, 3, 14) + .010 * np.clip(-y + 14, 0, 30)))
        if zone and zone["type"] == "new": c = c * .74 + .008
        return mat, c, np.clip(ao, .3, 1)
    e = shapely.distance(shapely.points(x, y), W.softline)
    if k in SOLID:
        c = tone(base, 1 + .10 * n1 + .09 * n2 + .05 * n3); c = over(c, SAND, np.clip(.10 * smooth(.45, .95, u) + .45 * np.exp(-e / .3) * u, 0, .6)); dirt = .26 * np.exp(-de / .16) + .16 * smooth(.62, .95, .5 + .5 * fbm(x, y, .5, 3, 21))
        if near_laid(W, q): mat, c = "site_concrete", tone((.40, .365, .325), 1 + .12 * n2)                                         # what shows between the stones laid on top
        elif W.lo and g == "island" and k in ("stone_beige_slabs", "concrete_light"): c = c * .84                                    # joints that are not modelled
        return mat, c * (1 - np.clip(dirt, 0, .5))[:, None], np.clip(ao, .3, 1)
    a = VARY[k]; other, share = W.borders(q, x, y); c = (np.asarray(base)[None] * (1 - share[:, None]) + other * share[:, None]) * (1 + a * n1 + a * .8 * n2 + a * .6 * n3)[:, None]
    if g == "natural" and k in PATCHY:                                                                                                # bare spots and greener hollows of 5 to 15 m, none on the borders, so that both sides agree there
        for col, f, seed, s in (BARE, .055, 83, PATCHY[k][0]), (WEEDS, .075, 84, PATCHY[k][1]): c = over(c, col, s * (1 - 2 * share) * smooth(.02, .55, fbm(x, y, f, 4, seed)))
    c = over(c, SAND, .30 * np.exp(-e / .28) * u)
    return mat, c, np.clip(ao - (.22 * np.exp(-e / .10) if g == "island" else 0), .3, 1)


SOLID = {"paver_brick", "paver_grey", "concrete_light", "stone_beige_slabs", "asphalt_old", "asphalt"}


def stains(W, x, y):
    """oil and drips: darkness factor"""
    if not len(W.stains): return np.ones(len(x))
    d, i = cKDTree(W.stains[:, :2]).query(np.c_[x, y], k=2, distance_upper_bound=2.5); f = np.ones(len(x))
    for k in range(2): ok = np.isfinite(d[:, k]); q = W.stains[np.where(ok, i[:, k], 0)]; f *= np.where(ok, 1 - q[:, 3] * smooth(1.0, .15, np.where(ok, d[:, k], 9) / q[:, 2]), 1)
    return f
