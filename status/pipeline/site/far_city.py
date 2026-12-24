"""Buildings of the far view: OSM footprints with height, type, colours and roof -> work/city.npz (frame B, earth curvature applied).

    python3 far_city.py [--list]

Heights come, in this order, from data/site/far_heights.json (storeys counted on the drone panoramas), the landmark survey, OSM levels / height tags, type and footprint.
Roof colours are a class per building (red tiles, white, grey, beige, dark, metal), read off the 2026 ortho for the first 1.4 km.
"""
import json, math, re, sys
from pathlib import Path
import numpy as np
from shapely.geometry import Polygon, Point, MultiPolygon
from shapely.strtree import STRtree

HERE = Path(__file__).resolve().parent; sys.path[:0] = [str(HERE)]
from far_osm import CACHE
from far_terrain import terrain, drop, viewshed, en2b_np, b2en_np, CENTRE
from far_ground import geo

SITE = HERE.parents[1] / "data/site"
STYLE = dict(slab=0, tower=1, villa=2, rowhouse=3, office=4, industrial=5, public=6, shed=7, tower_new=8, old=9, plant=10)
ROOF = dict(flat=0, hip=1, gable=2, shed=3, pyramid=4)
srgb = lambda h: [int(h[i:i + 2], 16) for i in (1, 3, 5)]
WALL = {"slab": ["#e3ddd0", "#d9d3c5", "#ebe7dc", "#d3cec4", "#e0d8c6", "#cbc5b8", "#e8e3d8", "#d6cbb6"], "tower": ["#e6e2d8", "#dcd6ca", "#ebe8e0", "#d3d0c7", "#dad2c1"], "tower_new": ["#eceae5", "#dedcd6", "#cbcdcc", "#e4dfd2"],
        "villa": ["#ece6d9", "#e3dac8", "#f1ede4", "#ddd0b8", "#e6d7c0", "#d8d0c3", "#ece0d1"], "rowhouse": ["#ece7dc", "#e6ddcd", "#f2eee5", "#dfd4c0"], "office": ["#d3d6d8", "#c5c9cc", "#e4e4e0", "#b5bbc0"], "industrial": ["#e9e9e6", "#dedfdc", "#eeeeea", "#d2d4d3", "#cfc7b6", "#a9b5bf", "#e6e4dc", "#f0f0ee"],
        "public": ["#e0daca", "#d3cab9", "#e9e5da", "#d6d7d4"], "shed": ["#d3cfc5", "#c4bdb0", "#dfddd6", "#b5b1a8"], "old": ["#d0c6b1", "#c4bbaa", "#dbd0ba", "#b3a998"], "plant": ["#bdbfbe", "#cfcfcb", "#a4aaad"]}
RCOL = {"tile_red": ["#a26a58", "#ad7663", "#96604f", "#8d5a4b", "#b58574"], "white": ["#e2e0da", "#d6d4ce", "#ecebe6"], "grey": ["#a9a8a4", "#b8b6b0", "#9b9a96"], "beige": ["#cdc3b0", "#bfb39e", "#d6cdbc"], "dark": ["#6f6e6c", "#7c7974"], "metal": ["#c9cdd0", "#b4babf", "#dfe1e1"], "blue": ["#7f97ab"]}


def num(v):
    m = re.match(r"\s*([\d.]+)", str(v or "")); return float(m.group(1)) if m else None


def roof_class(img, poly):
    """mean colour of the roof on the ortho -> class name"""
    import cv2
    if img is None: return None
    p = np.asarray(poly.exterior.coords); e, n = b2en_np(p[:, 0], p[:, 1]); q = np.c_[e + 1420, 1500 - n]
    if q.min() < 2 or q.max() > 2997: return None
    x0, y0 = np.floor(q.min(0)).astype(int); x1, y1 = np.ceil(q.max(0)).astype(int) + 1; m = np.zeros((y1 - y0, x1 - x0), np.uint8); cv2.fillPoly(m, [np.int32(np.round((q - (x0, y0)) * 16))], 255, cv2.LINE_8, 4); m = cv2.erode(m, np.ones((3, 3), np.uint8)) if m.sum() / 255 > 60 else m
    if (m > 0).sum() < 6: return None
    c = np.median(img[y0:y1, x0:x1][m > 0], 0).astype(float); b, g, r = c; v = c.max(); s = (v - c.min()) / max(v, 1)
    if r > g * 1.13 and r > b * 1.2 and s > .16: return "tile_red"
    if b > r * 1.08 and s > .1: return "blue" if v < 190 else "metal"
    if v > 205: return "white"
    if v < 105: return "dark"
    return "beige" if r > b * 1.12 else "grey"


def seen(items, T, eye=75., nb=7200):
    """drops what nobody can see: in every direction a house counts only if its top rises above the ground and the houses in front of it"""
    az = (np.arange(nb) + .5) / nb * 2 * np.pi; r = np.geomspace(300, 13500, 260); R, A_ = np.meshgrid(r, az); g = np.maximum.accumulate((T.z(CENTRE[0] + R * np.cos(A_), CENTRE[1] + R * np.sin(A_)) - drop(R) - eye) / R, 1); mx = np.full(nb, -9.); out = []
    for q in sorted(items, key=lambda q: q["d"]):
        p = np.asarray(q["P"].exterior.coords) - CENTRE; a = np.arctan2(p[:, 1], p[:, 0]); m = a[0]; w = (a - m + np.pi) % (2 * np.pi) - np.pi; k = np.arange(int(np.floor((m + w.min()) / (2 * np.pi) * nb)), int(np.floor((m + w.max()) / (2 * np.pi) * nb)) + 1) % nb; d = q["d"]
        top = q["ztop"] if "ztop" in q else T.z(q["P"].centroid.x, q["P"].centroid.y) + q["h"] - float(drop(d)); t = (top - eye) / d; j = max(0, int(np.searchsorted(r, d * .985)) - 1)
        if d < 1500 or (t > np.maximum(mx[k], g[k, j]) + .00006).any(): out.append(q)
        if d > 250: mx[k] = np.maximum(mx[k], t)
    return out


def build():
    import cv2
    T = terrain(); G = geo(); O = json.loads((SITE / "objects.json").read_text()); near = [Polygon(b["poly"]).buffer(0) for b in O["buildings"]]; tree = STRtree(near); radius = float(O.get("radius", 320)); az, vr, vis = viewshed(T)
    img = cv2.imread(str(CACHE / "gis/o1500.jpg")); H = json.loads((SITE / "far_heights.json").read_text()) if (SITE / "far_heights.json").exists() else {}; cam = (*O["landmark_camera"]["p"], O["landmark_camera"]["z"]); ce, cn = b2en_np(cam[0], cam[1])
    zones = [(k, P) for k, t, P in G["area"] if k in ("industrial", "commercial", "retail", "residential", "school", "university")]; zt = STRtree([P for k, P in zones]); rng = np.random.default_rng(12); out = []; items = []
    extra = []                                               # houses the map does not have yet: far_extra.json [{ring: [[e, n], …], levels, style}]
    if (SITE / "far_extra.json").exists():
        for i, q in enumerate(json.loads((SITE / "far_extra.json").read_text())["buildings"]): p = np.array(q["ring"]); x, y = en2b_np(p[:, 0], p[:, 1]); extra.append(({"building": q["building"], "building:levels": str(q["levels"]), "_id": f"x{i}"}, Polygon(np.c_[x, y]).buffer(0))); H[f"x{i}"] = {k: v for k, v in q.items() if k in ("levels", "style", "colour", "roof", "roof_colour", "crown")} | ({"ztop": q["top"]} if "top" in q else {})
    for idx, (t, P) in enumerate(G["building"] + extra):
        P = max(P.geoms, key=lambda g: g.area) if P.geom_type == "MultiPolygon" else P; c = P.centroid; d = math.hypot(c.x - CENTRE[0], c.y - CENTRE[1]); a = P.area
        if d < radius + 5 or d > 13000 or a < (12 if d < 1300 else 45 if d < 3500 else 130) or t.get("building") in ("roof", "construction", "canopy", "carport", "ruins") or t.get("tower:type") == "cooling" or t.get("man_made") in ("storage_tank", "silo", "chimney"): continue
        i = tree.query(P); 
        if len(i) and max(near[k].intersection(P).area for k in i) > .2 * min(a, 400): continue
        if d > 900:
            j = min(len(vr) - 1, int(np.searchsorted(vr, d))); k = int((math.atan2(c.y - CENTRE[1], c.x - CENTRE[0]) % (2 * math.pi)) / (2 * math.pi) * len(az)) % len(az)
            if not vis[k, max(0, j - 2):j + 3].any(): continue
        key = t.get("_id", ""); L_ = H.get(key, {}); dc = math.hypot(c.x - cam[0], c.y - cam[1]); P0 = P
        if "bearing" in L_:                                   # tall houses are often drawn with the lean of the aerial photo: move them to the bearing seen from the building
            from shapely import affinity
            p = np.asarray(P.exterior.coords); e, n = b2en_np(p[:, 0], p[:, 1]); a = (np.degrees(np.arctan2(e - ce, n - cn)) - L_["bearing"][0] + 180) % 360 - 180 + L_["bearing"][0]; b0, b1 = L_["bearing"]; k = min(1.25, max(.6, (b1 - b0) / (a.max() - a.min()))); sh = math.radians((b0 + b1) / 2 - (a.max() + a.min()) / 2) * dc; u = np.array([c.x - cam[0], c.y - cam[1]]) / dc; P = affinity.translate(affinity.scale(P, k, k), u[1] * sh, -u[0] * sh); c = P.centroid; a = P.area
        r = np.asarray(P.minimum_rotated_rectangle.exterior.coords); L = np.hypot(*(r[1:3] - r[:2]).T); lo, sh = max(L), max(1., min(L)); asp, comp = lo / sh, a / (lo * sh); b = t.get("building"); lv = num(t.get("building:levels") or t.get("levels")); hh = num(t.get("height")); z = [zones[k][0] for k in zt.query(Point(c.x, c.y)) if zones[k][1].contains(Point(c.x, c.y))]; h01 = (idx * 0.61803398875) % 1
        ind = b in ("industrial", "warehouse", "hangar", "manufacture", "storage_tank") or ("industrial" in z and b not in ("office", "apartments", "house")); com = b in ("retail", "commercial", "supermarket", "mall") or "commercial" in z or "retail" in z; pub = b in ("school", "university", "public", "hospital", "civic", "synagogue", "church", "mosque", "kindergarten", "sports_hall", "stadium", "grandstand", "college", "train_station") or "school" in z or "university" in z or t.get("amenity") in ("school", "place_of_worship", "community_centre", "kindergarten")
        rc = roof_class(img, P0) if d < 1500 else None
        if b in ("shed", "garage", "garages", "greenhouse", "hut", "service", "transformer_tower", "farm_auxiliary", "container") or a < 42: st, lv0 = "shed", 1
        elif ind: st, lv0 = "industrial", 2 if a > 500 else 1.6
        elif b == "office" or (com and a > 500): st, lv0 = "office", 3 if a > 1500 else 2
        elif pub: st, lv0 = "public", 2 if a < 900 else 3
        elif com: st, lv0 = "public", 1.5
        elif b in ("house", "detached", "semidetached_house", "bungalow", "terrace", "villa") or a < 230: st, lv0 = ("rowhouse" if asp > 2.4 and a > 200 else "villa"), 2
        elif d > 4500 and a < 330: st, lv0 = "slab", [2, 3, 3, 4][int(h01 * 4)]
        else: st, lv0 = "slab", (4 if asp > 1.7 else 5) if a > 260 else 3
        lv = L_.get("levels", lv if lv else (hh / 3.05 if hh else None)); st = L_.get("style", st); lvl = lv if lv else lv0 * (1 if d < 1500 else [.8, 1, 1, 1.25][int(h01 * 97) % 4])
        if st == "slab" and lvl >= 9: st = "tower_new" if h01 < .45 else "tower"
        if st in ("villa", "rowhouse") and lvl > 3.5: st = "slab"
        sth = {"industrial": 4.2, "office": 3.7, "public": 3.6, "shed": 2.7, "tower": 3.05, "tower_new": 3.15}.get(st, 3.0); h = max(2.5, lvl * sth) + (0 if st in ("villa", "rowhouse", "shed", "industrial") else 1.0)
        red = rc == "tile_red" or (rc is None and st in ("villa", "rowhouse") and h01 < .45); rf = "flat"
        if st in ("villa", "rowhouse", "old") and red: rf = "hip" if comp > .72 or a > 60 else "gable"
        elif st == "industrial" and asp < 6 and h01 < .55 and a < 4000: rf = "gable"
        elif st == "shed": rf = "shed"
        if "roof" in L_: rf = L_["roof"]
        rn = "tile_red" if red and rf != "flat" else (rc if rc and rc != "tile_red" else ["white", "grey", "grey", "beige", "white"][int(h01 * 5)] if st != "industrial" else ["metal", "white", "grey"][int(h01 * 3)]); pick = lambda L, s: L[int((h01 * s) % 1 * len(L))]
        items.append(dict(P=P, d=d, st=st, h=h, lv=lvl, rf=rf, wall=srgb(L_.get("colour") or pick(WALL[st], 7.3)), roof=srgb(L_.get("roof_colour") or pick(RCOL[rn], 3.7)), key=key, seed=int(h01 * 255), sth=sth, counted=key in H, area=a, name=t.get("name:en") or t.get("name") or "", crown=L_.get("crown"), **({"ztop": cam[2] + dc * math.tan(math.radians(L_["top"]))} if "top" in L_ else {"ztop": L_["ztop"]} if "ztop" in L_ else {})))
    # landmarks of the survey that are houses: the nearest footprint gets the measured top
    for l in O["landmarks"]:
        if l["kind"] not in ("ridge_tower", "twin_tower", "tower_block", "office_tower", "tower", "towers", "apartment_tower") or H: continue   # the panorama reading replaces the survey
        x, y = l["p"]; c = [q for q in items if math.hypot(q["P"].centroid.x - x, q["P"].centroid.y - y) < max(60, .06 * l["dist"])]
        if not c:                                             # not on the map: a square block of the measured width
            u = np.array([x - CENTRE[0], y - CENTRE[1]]); u /= np.hypot(*u); v = np.array([-u[1], u[0]]); w = l["w"] / 2; k = np.array([x, y]); items.append(dict(P=Polygon([k + u * w * .8 + v * w, k - u * w * .8 + v * w, k - u * w * .8 - v * w, k + u * w * .8 - v * w]), d=l["dist"], st="tower", h=l["h"], lv=12, rf="flat", wall=srgb(l["colour"]), roof=srgb("#b8b6b0"), key=l["id"], seed=len(items) % 255, sth=3.05, counted=True, area=l["w"] ** 2 * .8, name=l["id"], ztop=l["z_top"], lm=l["id"])); continue
        ux, uy = x - CENTRE[0], y - CENTRE[1]; r = math.hypot(ux, uy); ux, uy = ux / r, uy / r; q = min(c, key=lambda q: abs((q["P"].centroid.x - x) * -uy + (q["P"].centroid.y - y) * ux) * 4 + abs((q["P"].centroid.x - x) * ux + (q["P"].centroid.y - y) * uy) * .3 + (0 if q["area"] > 180 else 60)); q["ztop"] = l["z_top"]; q["st"] = "tower_new" if l["kind"] == "office_tower" else "tower"; q["wall"] = srgb(l["colour"]); q["lm"] = l["id"]; q["rf"] = "flat"
    items = seen(items, T); X, start, rec, col = [], [0], [], []
    for q in sorted(items, key=lambda q: q["d"]):
        P = q["P"].simplify(.35 if q["d"] < 1500 else 1.2 if q["d"] < 4000 else 2.5); P = P if P.geom_type == "Polygon" and not P.is_empty else q["P"]
        if q["d"] > 4200 or (q["d"] > 2600 and q["area"] < 260): P = P.minimum_rotated_rectangle; k = math.sqrt(min(1, q["area"] / max(P.area, 1))); from shapely import affinity; P = affinity.scale(P, k, k)
        p = np.asarray(P.exterior.coords)[:-1]
        if P.exterior.is_ccw is False: p = p[::-1]
        z = T.z(p[:, 0], p[:, 1]); dr = float(drop(q["d"])); zg = float(z.min()); zf = float(np.mean(z)) if q["st"] in ("villa", "shed", "rowhouse") else float(np.percentile(z, 25 if "ztop" in q else 50)); top = q.get("ztop"); zt_ = top if top is not None else zf + q["h"] - dr
        if top is not None: q["lv"] = max(2, (top + dr - zf - 1) / q["sth"])
        X.append(p); start.append(start[-1] + len(p)); rec.append([zg - dr - 1.2, zf - dr, zt_, STYLE[q["st"]], ROOF[q["rf"]], q["seed"], q["d"], q["sth"], *(q.get("crown") or [0, 0])]); col.append(q["wall"] + q["roof"]); q["zb"], q["zt"] = zf - dr, zt_
    np.savez_compressed(CACHE / "work/city.npz", p=np.concatenate(X).astype("f4"), start=np.array(start, "u4"), rec=np.array(rec, "f4"), col=np.array(col, "u1"))
    import pickle; (CACHE / "work/city_items.pkl").write_bytes(pickle.dumps(sorted(items, key=lambda q: q["d"]))); return sorted(items, key=lambda q: q["d"])


if __name__ == "__main__":
    from collections import Counter
    I = build(); d = np.array([q["d"] for q in I]); print("buildings", len(I), "by distance", np.histogram(d, [0, 500, 1000, 1500, 3000, 6000, 13000])[0]); print(Counter(q["st"] for q in I)); print("first 1500 m:", Counter((q["st"], round(q["lv"])) for q in I if q["d"] < 1500).most_common(24)); print(Counter(q["rf"] for q in I))
