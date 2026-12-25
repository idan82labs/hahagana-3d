"""Trees of the far view -> work/trees.npz: p (x, y, z ground with curvature), h height, r crown radius, s species, tint.

    python3 far_trees.py [--view]

Sources: data/site/objects.json (the survey's trees farther than `tree_near` from the building); crown positions and sizes counted on the 2026 ortho out to 1.4 km (measured points only, no
picture is kept); beyond that points sown by the satellite's infrared, the map's woods and by the slope.  Heights follow crown size and species.
"""
import json, math, sys
from pathlib import Path
import numpy as np
from scipy import ndimage as ndi
from scipy.spatial import cKDTree
from shapely import contains_xy
from shapely.strtree import STRtree
from shapely.geometry import Point

HERE = Path(__file__).resolve().parent; sys.path[:0] = [str(HERE)]
from far_osm import CACHE
from far_terrain import terrain, drop, en2b_np, b2en_np, CENTRE, viewshed
from far_ground import geo
from far_sat import sat

SITE = HERE.parents[1] / "data/site"
SPECIES = ["broad", "ficus", "olive", "pine", "cypress", "eucalyptus", "palm", "shrub"]
MAP = dict(carob="broad", ficus="ficus", olive="olive", pine="pine", cypress="cypress", eucalyptus="eucalyptus", washingtonia="palm", date_palm="palm", jacaranda="broad", street_young="broad", shrub="shrub")


def crowns():
    """dark green round blobs of the ortho: (e, n, radius, greenness)"""
    import cv2
    I = cv2.imread(str(CACHE / "gis/o1500.jpg")).astype(np.float32) / 255; b, g, r = [ndi.gaussian_filter(I[..., i], .7) for i in range(3)]; v = (r + g + b) / 3; ex = (2 * g - r - b) / (3 * v + .05); veg = ex + .35 * (g - b) / (v + .05)
    dark = np.clip((.47 - v) / .25, 0, 1) * np.clip((veg - .035) / .05, 0, 1); out = []
    best = np.zeros(v.shape, np.float32); rad = np.zeros(v.shape, np.float32)
    for rr in (1.6, 2.2, 3.0, 4.0, 5.2, 6.8):
        s = rr / 1.45; q = -ndi.gaussian_laplace(dark, s) * s * s; m = q > best; best[m] = q[m]; rad[m] = rr
    pk = (best == ndi.maximum_filter(best, 3)) & (best > .10) & (ndi.uniform_filter(dark, 3) > .28); y, x = np.nonzero(pk); o = np.argsort(-best[y, x]); x, y = x[o], y[o]; R = rad[y, x]; t = cKDTree(np.c_[x, y]); dead = np.zeros(len(x), bool)
    for i in range(len(x)):
        if dead[i]: continue
        for j in t.query_ball_point((x[i], y[i]), R[i] * 1.02):
            if j > i: dead[j] = True
    k = ~dead; return np.c_[x[k] - 1420 + .5, 1500 - y[k] - .5, R[k], veg[y[k], x[k]], v[y[k], x[k]]], v


EYES = ((-32, -46, 1.), (35, -22, 1.6), (35, 33, 1.6), (-6, 14, 14.), (35, -2, 14.), (35, 30, 26.), (35, -2, 42.), (35, 30, 42.), (77, 14, 42.), (35, 14, 48.), (35, -60, 90.), (-60, 90, 95.))   # plaza, floors 3, 6, 10, roof, drone


def crests(T, G, have):
    """trees on the crest lines of the hills between 1 and 6 km as seen from the building: without them a wooded hill ends in the smooth edge of the terrain. (x, y, h, r, species, tone)"""
    rng = np.random.default_rng(12); r = np.geomspace(600, 7000, 420); rn = np.arange(60, 600, 12.); a = (np.arange(3600) + .5) / 3600 * 2 * np.pi; L = []
    for x0, y0, z0 in EYES:
        e = [(lambda X, Y: (T.z(X, Y) - drop(np.hypot(X - CENTRE[0], Y - CENTRE[1])) - z0) / q)(x0 + q * np.cos(a)[:, None], y0 + q * np.sin(a)[:, None]) for q in (rn, r)]; v = e[1] >= np.maximum(np.maximum.accumulate(e[1], 1), e[0].max(1)[:, None]) - 1e-7
        nx = np.full(v.shape, 2e4); k = np.full(len(a), 2e4)                                              # distance of the next visible ground behind each point
        for j in range(len(r) - 1, -1, -1): nx[:, j] = k; k = np.where(v[:, j], r[j], k)
        i, j = np.nonzero(v & (nx - r > np.maximum(90, .06 * r)) & (r > 1000) & (r < 6000)); L.append(np.c_[x0 + r[j] * np.cos(a[i]), y0 + r[j] * np.sin(a[i])])
    q = np.concatenate(L); d = np.hypot(*(q - CENTRE).T); g = np.where(d < 2000, 5., np.where(d < 4000, 6.5, 8.)); _, i = np.unique(np.c_[np.floor(q / g[:, None]), g], axis=0, return_index=True); q, d, g = q[i], d[i], g[i]; q = q + rng.uniform(-.5, .5, q.shape) * g[:, None]
    pts = __import__("shapely").points(q); within = lambda P: np.isin(np.arange(len(q)), STRtree(P).query(pts, predicate="within")[0]); wood = within([z for k, t, z in G["area"] if k in ("forest", "wood", "scrub")]); free = ~within([z for k, t, z in G["area"] if k == "farmland"]) & ~within([z for t, z in G["water"]]) & ~within([z for t, z in G["building"]])
    rgb, ni = sat().refl(q[:, 0], q[:, 1]); nd = (ni - rgb[:, 0]) / (ni + rgb[:, 0]); n = ndi.zoom(np.random.default_rng(5).random((64, 64)), 8, order=1); st = n[tuple((np.floor(q / 25).astype(int) % 512).T)]        # stands: pines, maquis, clearings
    k = free & (cKDTree(have).query(q)[0] > 5) & (rng.random(len(q)) < np.clip((nd - .22) / .25, 0, 1) * np.where(wood, .75, .45) * np.where(st < .33, .35, 1)); out = []
    for (x, y), s_ in zip(q[k], st[k] + rng.normal(0, .09, k.sum())):
        s = "shrub" if s_ < .40 else "broad" if s_ < .56 else "pine"; h, w = {"shrub": (rng.uniform(2.6, 4.6), rng.uniform(1.8, 3.2)), "broad": (rng.uniform(4.5, 8), rng.uniform(2.4, 4.2)), "pine": (rng.uniform(7, 12.5), rng.uniform(2.3, 4.))}[s]; out.append((x, y, h, w, s, .02 + .98 * rng.random()))
    print("crest trees", len(out)); return out


def on_mesh(P, z):
    """height of the drawn terrain (its triangles are metres off the measured surface far away) under each place; without a triangle the given height"""
    import shapely
    m = np.load(CACHE / "work/terrain_mesh.npz"); V, t = m["V"].astype(float), m["t"]; t = t[np.hypot(*(V[t].mean(1)[:, :2] - CENTRE).T) < 9000]; A = V[t]; i, k = STRtree(shapely.polygons(A[:, [0, 1, 2, 0], :2])).query(shapely.points(P), predicate="intersects")
    a, b, c = A[k, 0], A[k, 1], A[k, 2]; q = P[i]; w = (b[:, 0] - a[:, 0]) * (c[:, 1] - a[:, 1]) - (c[:, 0] - a[:, 0]) * (b[:, 1] - a[:, 1]); u = ((q[:, 0] - a[:, 0]) * (c[:, 1] - a[:, 1]) - (c[:, 0] - a[:, 0]) * (q[:, 1] - a[:, 1])) / w; v = ((b[:, 0] - a[:, 0]) * (q[:, 1] - a[:, 1]) - (q[:, 0] - a[:, 0]) * (b[:, 1] - a[:, 1])) / w
    out = z.copy(); out[i] = a[:, 2] + u * (b[:, 2] - a[:, 2]) + v * (c[:, 2] - a[:, 2]); return out


def build(view=False):
    T = terrain(); G = geo(); rng = np.random.default_rng(4); O = json.loads((SITE / "objects.json").read_text()); cfg = json.loads((SITE / "far.json").read_text()) if (SITE / "far.json").exists() else {}; near = cfg.get("tree_near", 160); P, H, R, S, V = [], [], [], [], []
    slim = dict(broad=(1.55, 1.4), ficus=(1.5, 1.4), pine=(1.9, 2.), eucalyptus=(2.4, 3.))                 # no crown is much wider than the tree is high
    def add(x, y, h, r, s, v=.5): P.append((x, y)); H.append(max(h, slim[s][0] * r + slim[s][1]) if s in slim else h); R.append(r); S.append(SPECIES.index(s)); V.append(v)
    D = lambda x, y: math.hypot(x - CENTRE[0], y - CENTRE[1])
    from far_ground import width as W_; from shapely import points as pts_, distance as dist_, LineString as LS
    far = [t for t in O["trees"] if D(*t["p"]) >= near]; q = pts_(np.array([t["p"] for t in far])); lane = np.zeros(len(far), bool)
    for t, p in G["road"]:
        if t["highway"] not in ("track", "path"): lane |= dist_(q, LS(p)) < W_(t)[0] / 2 + .3
    print("survey trees", len(far), "on lanes, left out", int(lane.sum()))
    for t, on_ in zip(far, lane):
        if not on_: add(*t["p"], t["h"], t["crown_d"] / 2, MAP.get(t["species"], "broad"), rng.random())
    C, _ = crowns(); x, y = en2b_np(C[:, 0], C[:, 1]); d = np.hypot(x - CENTRE[0], y - CENTRE[1]); k = d > O.get("radius", 320) + 2; C, x, y, d = C[k], x[k], y[k], d[k]
    bl = STRtree([p for t, p in G["building"]]); rd = STRtree([__import__("shapely").LineString(p) for t, p in G["road"]]); xy = np.c_[x, y]; pts = __import__("shapely").points(xy); inb = np.zeros(len(xy), bool); i, _ = bl.query(pts, predicate="within"); inb[i] = True; field = STRtree([q for k_, t, q in G["area"] if k_ == "farmland"]); i, _ = field.query(pts, predicate="within"); inb[i] = True
    wet = STRtree([q for t, q in G["water"]]); i, _ = wet.query(pts, predicate="within"); inb[i] = True; C, x, y = C[~inb], x[~inb], y[~inb]; z = T.z(x, y)
    # no crowns on carriageways; beside the highway and the railway stand low bushes only
    L_ = __import__("shapely").LineString; from far_ground import width; pt = __import__("shapely").points(np.c_[x, y]); on = np.zeros(len(x), bool); side = np.zeros(len(x), bool)
    for t, p in G["road"]:
        if t["highway"] in ("track", "path"): continue
        g = L_(p); b = g.bounds; big = t["highway"] in ("motorway", "trunk", "motorway_link", "trunk_link"); w = width(t)[0] / 2; m = np.nonzero((x > b[0] - 40) & (x < b[2] + 40) & (y > b[1] - 40) & (y < b[3] + 40) & ~on)[0]
        if len(m): q = __import__("shapely").distance(pt[m], g); on[m[q < w + .4]] = True; side[m[big & (q < 34)]] = True
    for t, p in G["rail"]:
        g = L_(p); m = np.nonzero((np.abs(x - p[:, 0].mean()) < np.ptp(p[:, 0]) / 2 + 40) & (np.abs(y - p[:, 1].mean()) < np.ptp(p[:, 1]) / 2 + 40))[0]
        if len(m): q = __import__("shapely").distance(pt[m], g); on[m[q < 5]] = True; side[m[q < 16]] = True
    woods = STRtree([q for k_, t, q in G["area"] if k_ in ("forest", "wood", "scrub")]); inw = np.zeros(len(x), bool); i, _ = woods.query(pt, predicate="within"); inw[i] = True; dd = np.hypot(x - CENTRE[0], y - CENTRE[1])
    keep = ~on & ~(side & (rng.random(len(x)) > .16)) & ~(inw & (rng.random(len(x)) < np.clip((dd - 850) / 500, 0, 1)))        # far woods are a relief of crowns in the ground shader
    plain = ((z < 5) & (y > 170)) | side; C, x, y, z, plain, side = [q[keep] for q in (C, x, y, z, plain, side)]
    from far_ground import extra, to_b, URBAN; from shapely.geometry import Polygon
    stands = [(Polygon(to_b(q["ring"])), list(q["mix"]), np.cumsum(list(q["mix"].values())) / sum(q["mix"].values()), q.get("dry", 0.)) for q in extra().get("stands", [])]; which = np.full(len(x), -1)
    for i, q in enumerate(stands): which[contains_xy(q[0], x, y)] = i
    ub = STRtree([z_ for k_, t, z_ in G["area"] if k_ in URBAN]); town = np.zeros(len(x), bool); i, _ = ub.query(__import__("shapely").points(np.c_[x, y]), predicate="within"); town[i] = True
    size = dict(olive=(3.6, 5.6), palm=(5.5, 10.5), shrub=(1.6, 3.4), cypress=(8, 14), broad=(4., 7.), pine=(7, 12))
    for (e, n, r, g, v), xx, yy, zz, pl, sd, wh, tw in zip(C, x, y, z, plain, side, which, town):
        u = rng.random(); hill = zz > 25; v = .02 + .98 * np.clip((v - .1) / .35, 0, 1)                                                      # tone 0 = dry, brown bush
        if wh >= 0: _, names, cum, dry = stands[wh]; s = names[int(np.searchsorted(cum, u))]; h = rng.uniform(*size[s]); r = min(r, .55 * h) if s != "palm" else max(1.7, min(r, 2.6)); v = 0. if s in ("shrub", "broad") and rng.random() < dry else v; add(xx, yy, h, max(r, 1.1) if s != "cypress" else h * rng.uniform(.07, .10), s, v); continue
        if (pl or not tw) and r < 3.2 and rng.random() < .05: v = 0.
        if tw and r <= 3.1 and u < .20: s, h = ("palm", rng.uniform(7, 13)) if u < .10 else ("cypress", rng.uniform(9, 15)); add(xx, yy, h, rng.uniform(1.5, 2.1) if s == "palm" else h * rng.uniform(.07, .10), s, v); continue   # gardens of the old town: tall fan palms and cypresses stand over the roofs
        if pl and (sd or r < 3.6): s, h = ("shrub", rng.uniform(1.1, 1.9) if sd else rng.uniform(1.6, 3.6)) if sd or u < .82 else ("palm", rng.uniform(6, 10)) if u < .86 else ("olive", rng.uniform(3, 4.5))
        elif pl: s, h = ("broad", rng.uniform(4.5, 7)) if u < .6 else ("eucalyptus", rng.uniform(9, 15))
        elif r <= 1.7: s, h = ("cypress", rng.uniform(6, 13)) if u < .16 else ("palm", rng.uniform(6, 11)) if u < .24 else ("shrub", rng.uniform(1.8, 3.2)) if u < .6 else ("olive", rng.uniform(3, 4.5))
        elif r <= 3.1: s, h = ("cypress", rng.uniform(9, 16)) if u < .09 else ("olive", rng.uniform(4, 5.5)) if u < .32 else ("ficus", rng.uniform(5, 8)) if u < .62 else ("pine", rng.uniform(7, 11)) if u < (.8 if hill else .68) else ("broad", rng.uniform(5, 8))
        else: s, h = ("pine", rng.uniform(9, 14)) if u < (.45 if hill else .15) else ("eucalyptus", rng.uniform(12, 19)) if u < (.52 if hill else .4) else ("ficus", rng.uniform(7, 11)) if u < .75 else ("broad", rng.uniform(7, 10))
        add(xx, yy, h, max(r, 1.1) * rng.uniform(.95, 1.15) if s != "cypress" else h * rng.uniform(.070, .100), s, v)
    n1 = len(P)
    # beyond the ortho: woods and gardens by infrared brightness, only where they can be seen
    az, vr, vis = viewshed(T, 80, 8); half = 4200; m = 60000; q = rng.uniform(-half, half, (m, 2)) + CENTRE; e, nn = b2en_np(q[:, 0], q[:, 1]); d = np.hypot(*(q - CENTRE).T); a = (np.arctan2(q[:, 1] - CENTRE[1], q[:, 0] - CENTRE[0]) % (2 * np.pi) / (2 * np.pi) * len(az)).astype(int) % len(az); j = np.clip(np.searchsorted(vr, d), 0, len(vr) - 1)
    k = ((e < -1415) | (e > 1575) | (nn < -1495) | (nn > 1495)) & (d < half) & vis[a, j]; q, d = q[k], d[k]; rgb, ni = sat().refl(q[:, 0], q[:, 1]); nd = (ni - rgb[:, 0]) / (ni + rgb[:, 0]); pts = __import__("shapely").points(q); fl = np.zeros(len(q), bool); i, _ = field.query(pts, predicate="within"); fl[i] = True; i, _ = wet.query(pts, predicate="within"); fl[i] = True; i, _ = bl.query(pts, predicate="within"); fl[i] = True
    wd = STRtree([z_ for k_, t, z_ in G["area"] if k_ in ("forest", "wood", "scrub")]); inw = np.zeros(len(q), bool); i, _ = wd.query(pts, predicate="within"); inw[i] = True; from far_ground import URBAN; ub = STRtree([z_ for k_, t, z_ in G["area"] if k_ in URBAN]); inu = np.zeros(len(q), bool); i, _ = ub.query(pts, predicate="within"); inu[i] = True   # gardens and streets; open hills get their scrub from the ground shader
    dens = np.where(inw, np.where(d < 1600, .5, 0.), np.where(inu, .42, np.where(d < 1700, .2, 0.))) * np.clip((nd - .3) / .3, 0, 1) * np.clip((.16 - rgb[:, 1]) / .07, 0, 1); k = (~fl) & (rng.random(len(q)) < dens)
    for (xx, yy), w in zip(q[k], inw[k]): u = rng.random(); s = "pine" if u < .5 else "broad" if u < .85 else "cypress"; add(xx, yy, rng.uniform(6, 12), rng.uniform(2.6, 4.6) if s != "cypress" else rng.uniform(.6, .9), s, rng.random())
    for t, g in G["water"]:                                   # reeds and tamarisks on the shores of the ponds
        if g.area < 15000 or np.hypot(*(np.array(g.centroid.coords[0]) - CENTRE)) > 2600: continue
        for ring in [g.exterior] if g.geom_type == "Polygon" else [k.exterior for k in g.geoms]:
            for s_ in np.arange(0, ring.length, 6.5):
                if rng.random() > .62: continue
                q = np.array(ring.interpolate(s_ + rng.uniform(-2, 2)).coords[0]) + rng.normal(0, 2.2, 2)
                if D(*q) > 330 and not g.contains(Point(q)): add(*q, rng.uniform(1.4, 3.2), rng.uniform(1.4, 2.8), "shrub", 0. if rng.random() < .7 else rng.random())
    for q in extra().get("sow", []):                          # slopes that are bare on the photo of 2026 and green in the drone panoramas
        g = Polygon(to_b(q["ring"])); a, b, c, e_ = g.bounds; names, w = list(q["mix"]), np.array(list(q["mix"].values())); left = q["n"]
        while left > 0:
            x, y = rng.uniform(a, c), rng.uniform(b, e_)
            if not contains_xy(g, x, y): continue
            left -= 1; s = names[rng.choice(len(names), p=w / w.sum())]; h, r = {"shrub": (rng.uniform(1.4, 3.2), rng.uniform(1.1, 2.4)), "olive": (rng.uniform(3, 5), rng.uniform(1.6, 2.8)), "pine": (rng.uniform(6, 12), rng.uniform(2, 3.6)), "broad": (rng.uniform(4, 8), rng.uniform(2, 3.8)), "cypress": (rng.uniform(9, 15), rng.uniform(.75, 1.0))}[s]; k_ = q.get("size", 1.); add(x, y, h * k_, r * k_, s, 0. if rng.random() < q.get("dry", 0.) else .02 + .98 * rng.random())
    for q in crests(T, G, np.array(P)): add(*q)
    P = np.array(P); H, R, S, V = [np.array(q) for q in (H, R, S, V)]; d = np.hypot(*(P - CENTRE).T); z = T.z(P[:, 0], P[:, 1]) - drop(d); f = d > 330; z[f] = on_mesh(P[f], z[f]) - .1; o = np.argsort(d); tmp = CACHE / "work/trees_new.npz"; np.savez_compressed(tmp, p=np.c_[P, z][o].astype("f4"), h=H[o].astype("f4"), r=R[o].astype("f4"), s=S[o].astype("u1"), v=V[o].astype("f4")); tmp.replace(CACHE / "work/trees.npz")
    print("trees", len(P), "survey + ortho", n1, "by distance", np.histogram(d, [0, 200, 320, 600, 1000, 1500, 5000])[0], dict(zip(SPECIES, np.bincount(S, minlength=8))))
    if view:
        import cv2
        I = cv2.imread(str(CACHE / "gis/o1500.jpg")); e0, n0, w = [float(a) for a in (sys.argv[sys.argv.index("--view") + 1].split(","))]; K = 4; c = cv2.resize(I[int(1500 - n0 - w):int(1500 - n0 + w), int(e0 - w + 1420):int(e0 + w + 1420)], None, fx=K, fy=K, interpolation=cv2.INTER_CUBIC); e, nn = b2en_np(P[:, 0], P[:, 1])
        for a, b, r, s in zip(e, nn, R, S):
            if abs(a - e0) < w and abs(b - n0) < w: cv2.circle(c, (int((a - e0 + w) * K), int((n0 + w - b) * K)), int(r * K), [(0, 255, 255), (0, 200, 0), (200, 200, 120), (0, 120, 255), (255, 0, 255), (255, 255, 0), (0, 0, 255), (160, 160, 160)][s], 1, cv2.LINE_AA)
        cv2.imwrite(str(CACHE / "work/trees_view.jpg"), c, [1, 90])


if __name__ == "__main__": build("--view" in sys.argv)
