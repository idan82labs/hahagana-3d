"""The real surroundings from OpenStreetMap (building.json: "site": {"kind": "osm"}): streets, houses with their heights, parks, parking lots, footways, crossings and trees around "place".

    M = load(House())      # Map or a Miss that says why there is none; one request of about 300 kB, kept in work/site/osm/
    T = RealTown(House(), M)      # the same interface as town.Town: own plot, front, lot and planting by the same rules, everything around it from the map

"place" (lat, lon) is the middle of the building, the bearing in data/frames.json turns the plan. What the map does not say (width of a street, storeys of a house) follows from the kind of street or house and is
listed as a question. (c) OpenStreetMap contributors, ODbL: data/credits/osm.json. The answer of the server is data from outside: only numbers and short names are taken from it.
"""
import time, unicodedata, urllib.error, urllib.parse, urllib.request

from shapely import STRtree
from shapely.ops import linemerge

from town import *                                                                                          # noqa: F401,F403

SERVERS = ("https://overpass-api.de/api/interpreter", "https://overpass.kumi.systems/api/interpreter", "https://overpass.private.coffee/api/interpreter")
REAL, WIDE_ = 130.0, 330.0                                                                                   # half width of the ground with all details; radius of what is asked for
# kind of street: carriageway in metres when the map does not say it, pavement, speed in m/s, does it have a pavement and lamps
ROADS = {"motorway": (15, 0, 22), "trunk": (14, 2.5, 19), "primary": (13, 3.2, 14), "secondary": (10, 3.0, 14), "tertiary": (8.4, 2.8, 12), "unclassified": (7.0, 2.4, 11), "residential": (7.0, 2.4, 9), "living_street": (5.8, 1.8, 6), "service": (4.6, 0, 5), "road": (6.5, 2.0, 9), "busway": (7.0, 2.5, 12)}
WAYS = {"pedestrian": 5.0, "footway": 1.8, "path": 1.5, "cycleway": 2.2, "steps": 2.0, "track": 2.8}
GREEN = {"park", "garden", "pitch", "playground", "grass", "recreation_ground", "village_green", "meadow", "cemetery", "golf_course", "dog_park"}
WILD = {"forest", "wood", "scrub", "heath", "grassland", "orchard", "farmland", "greenfield"}
KIND = {"house": "house2", "detached": "house2", "bungalow": "house1", "semidetached_house": "duplex", "terrace": "duplex", "retail": "commercial", "commercial": "commercial", "office": "commercial", "industrial": "commercial", "warehouse": "commercial", "supermarket": "commercial", "hotel": "commercial", "school": "public", "kindergarten": "public", "hospital": "public", "public": "public", "civic": "public", "synagogue": "public", "church": "public", "mosque": "public", "university": "public", "garage": "house1", "garages": "house1", "shed": "house1"}
STOREYS = {"apartments": 4, "commercial": 3, "public": 2, "house2": 2, "duplex": 2, "house1": 1}


class Miss(str):
    """why there is no map"""


def number(v, lo, hi):
    """a number out of a tag ("12", "7.5 m", "3;4"), None if there is none or it cannot be true"""
    m = re.match(r"\s*(\d+(?:[.,]\d+)?)", str(v or "")); v = float(m.group(1).replace(",", ".")) if m else None; return v if v is not None and lo <= v <= hi else None


def label(v): v = "".join(c for c in str(v or "") if unicodedata.category(c)[0] in "LNPZ" and c not in "<>&\"").strip(); return v[:60] or None


def ask_map(lat, lon):
    """raw answer of the first server that gives one: {"elements": […]}; kept in work/site/osm"""
    f = WORK / f"site/osm/{lat:.4f}_{lon:.4f}.json"
    if f.exists(): return json.loads(f.read_text())
    a, b = f"(around:{WIDE_:.0f},{lat:.5f},{lon:.5f})", f"(around:{WIDE_ * .75:.0f},{lat:.5f},{lon:.5f})"; what = "^(park|garden|pitch|playground|grass|recreation_ground|village_green|meadow|cemetery|forest|wood|scrub|orchard|farmland|parking|dog_park|heath|grassland|greenfield)$"
    q = f'[out:json][timeout:40];(way{a}[highway];way{a}[building];relation{a}[building];node{b}[natural=tree];node{b}[highway=crossing];way{b}[natural=tree_row];' + "".join(f'way{a}[{k}~"{what}"];relation{a}[{k}~"{what}"];' for k in ("leisure", "landuse", "natural", "amenity")) + ");out geom qt;"
    why = []
    for turn in range(2):
        for u in SERVERS:
            try:
                r = urllib.request.urlopen(urllib.request.Request(u, data=urllib.parse.urlencode({"data": q}).encode(), headers={"User-Agent": "site-map/1.0", "Accept": "application/json"}), timeout=50); d = json.loads(r.read(40_000_000))
                if d.get("remark") and not d.get("elements"): raise ValueError(str(d["remark"])[:90])
                keep = [{k: e[k] for k in ("type", "id", "lat", "lon", "tags", "geometry", "members") if k in e} for e in d.get("elements", [])]; save(f"work/site/osm/{f.name}", dump({"from": u, "at": time.strftime("%F"), "elements": keep})); return {"elements": keep}
            except (OSError, ValueError) as e: why.append(f"{urllib.parse.urlparse(u).hostname}: {str(e)[:90]}")
        time.sleep(4)
    raise OSError("; ".join(why[-3:]))


class Map:
    """what the map knows around the house, in the frame of the plan"""
    def __init__(s, H, raw):
        P = H.B["place"]; lat, lon = float(P["lat"]), float(P["lon"]); x0, y0, x1, y1 = H.box; s.c = ((x0 + x1) / 2, (y0 + y1) / 2); f = math.radians(lat); kx, ky = 111412.84 * math.cos(f) - 93.5 * math.cos(3 * f), 111132.95 - 559.85 * math.cos(2 * f); b = math.radians(H.bearing); s.roads, s.paths, s.houses, s.green, s.wild, s.lots, s.trees, s.cross = ([] for _ in range(8)); part = []
        def xy(q): e, n = (float(q["lon"]) - lon) * kx, (float(q["lat"]) - lat) * ky; return round(s.c[0] + e * math.sin(b) + n * math.cos(b), 3), round(s.c[1] - e * math.cos(b) + n * math.sin(b), 3)          # +x of the plan points to the bearing b, +y to b - 90
        def ring(e):
            if e["type"] == "way": g = [xy(q) for q in e.get("geometry") or [] if q]; return poly(g) if len(g) > 3 and g[0] == g[-1] else Polygon()
            L = {"outer": [], "inner": []}; [L.get(m.get("role") or "outer", L["outer"]).append(LineString([xy(q) for q in m["geometry"] if q])) for m in e.get("members") or [] if m.get("type") == "way" and len([q for q in m.get("geometry") or [] if q]) > 1]
            close = lambda l: merge([poly(list(g.coords)) for g in lines(linemerge(l) if len(l) > 1 else l[0]) if g.is_ring]) if l else Polygon(); return close(L["outer"]).difference(close(L["inner"]))
        for e in sorted(raw["elements"], key=lambda e: (e["type"], e["id"])):
            t = {str(k): str(v)[:80] for k, v in (e.get("tags") or {}).items()}; i = f"{e['type'][0]}{e['id']}"
            try:
                if e["type"] == "node":
                    if t.get("natural") == "tree": s.trees.append(dict(p=xy(e), genus=(t.get("genus") or t.get("species") or t.get("taxon") or "").lower(), needle=t.get("leaf_type") == "needleleaved", h=number(t.get("height"), 1.5, 30)))
                    elif t.get("highway") == "crossing" and t.get("crossing") != "no": s.cross.append(xy(e))
                    continue
                if "highway" in t and t.get("area") != "yes":
                    g = [xy(q) for q in e.get("geometry") or [] if q]; k = t["highway"].removesuffix("_link")
                    if len(g) < 2 or LineString(g).length < 1 or t.get("tunnel") in ("yes", "building_passage") or (number(t.get("layer"), 1, 9) and t.get("bridge")): continue
                    if k in ROADS: s.roads.append(dict(id=i, kind=k, line=g, w=number(t.get("width"), 2.5, 40), lanes=number(t.get("lanes"), 1, 10), one=t.get("oneway") in ("yes", "1", "-1") or t.get("junction") == "roundabout", name=label(t.get("name")), en=label(t.get("name:en")), aisle=t.get("service") in ("parking_aisle", "driveway")))
                    elif k in WAYS: s.paths.append((LineString(g), WAYS[k], k))
                    continue
                if t.get("natural") == "tree_row":
                    l = LineString([xy(q) for q in e["geometry"] if q]); n = max(1, int(l.length / 7)); s.trees += [dict(p=l.interpolate((j + .5) / n, True).coords[0], genus="", needle=False, h=None) for j in range(n)]; continue
                g = areas(shapely.set_precision(ring(e), G))
                if g.is_empty: continue
                if "building" in t and t["building"] != "no":
                    if t.get("layer", "0").startswith("-") or t.get("location") == "underground": continue
                    if t["building"] != "roof": part.append((i, g, t))
                elif t.get("amenity") == "parking": t.get("parking") in ("underground", "multi-storey") or s.lots.append(g)
                elif {t.get(k) for k in ("leisure", "landuse", "natural")} & GREEN: s.green.append(g)
                elif {t.get(k) for k in ("leisure", "landuse", "natural")} & WILD: s.wild.append(g)
            except (KeyError, TypeError, ValueError): continue                                               # one broken element does not spoil the map
        homes = sum(k in ("apartments", "residential") for _, _, t in part for k in [t["building"]])
        for i, g, t in part:
            for j, q in enumerate(polys(g, 12)):
                q = max(polys(Polygon(q.exterior).simplify(.35)), key=lambda v: v.area, default=None)
                if q is None or q.area < 12: continue
                k = KIND.get(t["building"]) or ("commercial" if t.get("shop") or t.get("office") else "public" if t.get("amenity") else None) or ("house2" if q.area < 150 else "apartments" if q.area < 900 or homes else "commercial"); n = number(t.get("building:levels"), 1, 60); h = number(t.get("height"), 2.5, 200); known = bool(n or h)
                s.houses.append(dict(id=f"{i}_{j}" if j else i, poly=q, kind="house1" if q.area < 30 else k, storeys=int(round(n or h / 3.2)) or 1 if known else 1 if q.area < 30 else STOREYS[k], known=known))


def load(H):
    """the map around the house, or why there is none"""
    P = H.B.get("place") or {}
    if P.get("lat") is None or P.get("lon") is None: return Miss("building.json has no place (lat, lon)")
    try: M = Map(H, ask_map(float(P["lat"]), float(P["lon"])))
    except (OSError, ValueError, KeyError) as e: return Miss(f"the map could not be loaded ({str(e)[:160]})")
    return M if M.roads else Miss("the map shows no streets at this place")


# ------------------------------------------------------------------------------------------------ streets
class Road:
    """a street of the map: any line; offsets count to the left of its direction. The same methods as town.Street"""
    axis = None
    def __init__(s, id, line, w, walk, kind, speed, one, name, en):
        s.id, s.line, s.w, s.walk, s.kind, s.speed, s.one, s.name, s.en, s.main, s.own, s.joints = id, line, w, (walk, walk), kind, speed, one, name, en, False, None, []; s.P = np.array(line.coords); s.S = np.r_[0, np.cumsum(np.hypot(*np.diff(s.P, axis=0).T))]; s.L = float(s.S[-1])
    half = property(lambda s: s.w / 2)
    def _p(s, t): t = min(max(t, 0.0), s.L); i = min(max(int(np.searchsorted(s.S, t, "right")) - 1, 0), len(s.P) - 2); return s.P[i] + (s.P[i + 1] - s.P[i]) * ((t - s.S[i]) / max(s.S[i + 1] - s.S[i], 1e-9))
    def head(s, t=0): a, b = s._p(t - 2), s._p(t + 2); return ang(b - a)
    def at(s, t, q): p = s._p(t); a = math.radians(s.head(t)); return float(p[0] - math.sin(a) * q), float(p[1] + math.cos(a) * q)
    def t_of(s, p): return float(s.line.project(Point(p)))
    def off(s, p): t = s.t_of(p); q = s._p(t); a = math.radians(s.head(t)); return float(math.cos(a) * (p[1] - q[1]) - math.sin(a) * (p[0] - q[0]))
    def aside(s, x, y): return shapely.distance(s.line, shapely.points(x, y))
    def face(s, t, at): return s.head(t) + (180 if at > 0 else 0)
    lanes = property(lambda s: max(1, round(s.w / 3.4)) if s.one else 2)
    def lane(s, d): return (-(s.lanes - 1) / 2 + (d < 0 and s.lanes > 1)) * s.w / s.lanes if s.one else -d * s.w / 4          # one-way: the two lanes on the right
    def drives(s): return ((1, s.lane(1), "up"), (1, s.lane(-1), "up2"))[:min(s.lanes, 2)] if s.one else ((1, s.lane(1), "up"), (-1, s.lane(-1), "down"))
    def ends(s, t, reach): return max(0.0, t - reach), min(s.L, t + reach)
    def span(s, zone): return 0.0, s.L
    def strip(s, a, b, lo, hi): T = np.linspace(lo, hi, max(2, int((hi - lo) / 2.5) + 1)); return poly([s.at(t, a) for t in T] + [s.at(t, b) for t in T[::-1]])


def chains(R):
    """pieces of one street, which the map cuts at every junction, joined to long lines: same kind, same name, nearly straight on"""
    L = [dict(r, line=list(r["line"])) for r in R]; key = lambda p: (round(p[0], 1), round(p[1], 1)); turn = lambda a, b, c: abs((ang((c[0] - b[0], c[1] - b[1])) - ang((b[0] - a[0], b[1] - a[1])) + 180) % 360 - 180)
    while True:
        E = {}; best = None
        for i, r in enumerate(L):
            if key(r["line"][0]) != key(r["line"][-1]): E.setdefault(key(r["line"][0]), []).append((i, 0)); E.setdefault(key(r["line"][-1]), []).append((i, 1))
        for k, v in sorted(E.items()):
            for x in range(len(v)):
                for y in range(x + 1, len(v)):
                    (i, a), (j, b) = v[x], v[y]; p, q = L[i], L[j]
                    if i == j or p["kind"] != q["kind"] or p["name"] != q["name"] or p["one"] != q["one"] or p["aisle"] != q["aisle"] or p["one"] and a == b: continue
                    u, w = p["line"][::-1] if a == 0 else p["line"], q["line"] if b == 0 else q["line"][::-1]; c = turn(u[-2], u[-1], w[1])
                    if c < 45 and (best is None or c < best[0]): best = (c, i, j, a, b)
        if not best: return L
        _, i, j, a, b = best; p, q = L[i], L[j]
        if p["one"] and a == 0: p, q, i, j, a, b = q, p, j, i, b, a                                          # one-way streets keep their direction
        u, w = p["line"][::-1] if a == 0 else p["line"], q["line"] if b == 0 else q["line"][::-1]; new = dict(p, line=u + w[1:], w=max(p["w"] or 0, q["w"] or 0) or None, lanes=max(p["lanes"] or 0, q["lanes"] or 0) or None); L = [r for k, r in enumerate(L) if k not in (i, j)] + [new]


# ------------------------------------------------------------------------------------------------ the town
class RealTown(Town):
    def __init__(s, H, M): s.M = M; s.left_out = []; s.guess = dict(width=0, storeys=0); super().__init__(H)

    def roads(s):
        out = []
        for r in sorted(chains(s.M.roads), key=lambda r: r["id"]):
            w0, walk, speed = ROADS[r["kind"]]; l = LineString(r["line"]).simplify(.15)
            if l.length < 4: continue
            w = r["w"] or (r["lanes"] * 3.3 + (.6 if r["lanes"] > 1 else 1.2) if r["lanes"] else None); s.guess["width"] += w is None; w = float(np.clip(w or (w0 * (.62 if r["one"] and r["kind"] != "service" else 1) if not r["aisle"] else 5.6), 3.0, 32)); out.append(Road(r["id"], l, round(w, 2), walk, r["kind"], speed, r["one"], r["name"], r["en"])); out[-1].aisle = r["aisle"]
        T_ = STRtree([q.line for q in out])
        for q in out:
            for j in T_.query(q.line, "intersects"):
                o = out[int(j)]
                if o is q or o.aisle: continue
                g = q.line.intersection(o.line)
                for p in getattr(g, "geoms", [g]):
                    if p.geom_type == "Point": q.joints.append((q.t_of(p.coords[0]), o.half))
        return out

    def margins(s):
        """the own ground by the usual rules, but only as far as the map leaves room: up to the pavement of the street, .5 m from the gardens of the neighbours"""
        M, H = s.M, s.H; s.walls = False; s.streets = s.roads(); s.zone = shapely.set_precision(box(s.c[0] - REAL, s.c[1] - REAL, s.c[0] + REAL, s.c[1] + REAL), G); x0, y0, x1, y1 = H.box
        flat = lambda L: merge([g.buffer(.02) for g in L]); soft = lambda g, r: g.buffer(r, quad_segs=5).buffer(-2 * r, quad_segs=5).buffer(r, quad_segs=5); s.low = areas(shapely.set_precision(soft(flat([q.line.buffer(q.half, cap_style="flat", quad_segs=6) for q in s.streets]), 1.2).intersection(s.zone), G))
        s.pavement = areas(shapely.set_precision(soft(flat([q.line.buffer(q.half + q.walk[0], cap_style="flat", quad_segs=6) for q in s.streets if q.walk[0]]), .8).intersection(s.zone), G)).difference(s.low); s.public = merge([s.low, s.pavement])
        hit = s.public.intersection(H.foot).area; keep = H.all.buffer(3.0, join_style="mitre")
        if s.public.intersects(keep):                                                                        # maps are drawn from aerial pictures, a few metres off: the street gives way to the house
            s.pavement = areas(shapely.set_precision(merge([s.pavement, s.low.intersection(keep)]).difference(H.all.buffer(1.4, join_style="mitre")), G)); s.low = areas(shapely.set_precision(s.low.difference(keep), G)); s.public = merge([s.low, s.pavement])
        if hit > .02 * H.foot.area: s.notes.append(f"a street of the map runs through the house ({hit:.0f} m2): place or north are not right")
        core = H.all.buffer(1.5); s.homes = []
        for h in M.houses:                                                                                   # what stood on the plot is replaced by the new house
            if h["poly"].intersects(core): s.left_out.append(h["id"]); continue
            s.homes.append(h)
        near = [h["poly"] for h in s.homes if h["poly"].distance(H.all) < 45]; s.near_homes = merge(near) if near else Polygon(); super().margins(); s.m0 = dict(s.m)
        for k in SIDES:                                                                                      # what is in the way in front of each side
            n = 60.0; b = box(x0, y0 - n, x1, y0) if k == "S" else box(x0, y1, x1, y1 + n) if k == "N" else box(x0 - n, y0, x0, y1) if k == "W" else box(x1, y0, x1 + n, y1); line = LineString({"S": [(x0, y0), (x1, y0)], "N": [(x0, y1), (x1, y1)], "W": [(x0, y0), (x0, y1)], "E": [(x1, y0), (x1, y1)]}[k])
            road, house = b.intersection(s.public if k in s.street else s.public.buffer(.3)), b.intersection(s.near_homes.buffer(2.5)); d = line.distance(road) if not road.is_empty else None; e = line.distance(house) if not house.is_empty else 99.0
            if k in s.street:
                if d is None: s.notes.append(f"the map shows no street within {n:.0f} m of the side {k} of the plan: place, north or \"street\" are not right")
                else: s.m[k] = float(np.clip(min(d, e), 2.5, 26))
            else: s.m[k] = float(np.clip(min(s.m[k], d if d is not None else 99, e), 1.5, 40))
        for k in list(s.parking):
            if k not in s.street and s.m[k] < s.m0[k] - .05: s.parking.remove(k); s.notes.append(f"no parking lot on the side {k}: the map leaves {s.m[k]:.0f} m, {s.m0[k]:.0f} m are needed")
        s.P = (x0 - s.m["W"], y0 - s.m["S"], x1 + s.m["E"], y1 + s.m["N"]); P = box(*s.P); block = merge([s.public, s.near_homes.buffer(2.0)]) if not s.near_homes.is_empty else s.public; g = [P.difference(block)]; s.wedge = {}
        for k in s.street:                                                                                   # the wedge between the straight edge of the plot and the street
            w = [q for q in polys(s.strip_of(k, -1, s.m[k] + 30).difference(block)) if q.intersects(P.buffer(-.4))]; g += w
        s.plot = max(polys(shapely.set_precision(merge(g).buffer(-.3, join_style="mitre").buffer(.3, join_style="mitre"), G)), key=lambda q: q.intersection(H.all).area)

    def deep(s, k): return s.m[k] + (30 if k in s.street else 0)
    def clip(s, g): return areas(g.intersection(s.plot))
    def fits(s, g): return s.plot.buffer(.05).contains(g)

    def net(s):
        M, Z = s.M, s.zone; s.X, s.Y, s.blocks, s.near, s.strips, s.wide = [], [], [], [], [], dict.fromkeys(SIDES, 0.0); s.own = dict(i="own", outer=box(*s.P).buffer(24, join_style="mitre").intersection(Z), inner=box(*s.P).buffer(2, join_style="mitre"), around=()); s.side = {}
        for k in SIDES:                                                                                      # the street of every side: the nearest one that runs past it
            a = s.spot(k, s.c[0 if k in "SN" else 1], 8.0); c = [(q.line.distance(Point(a)) + (12 if q.kind == "service" else 0) + (15 if q.L < 40 else 0), i) for i, q in enumerate(s.streets) if not q.aisle]; s.side[k] = s.streets[min(c)[1]] if c else s.streets[0]
        for k in s.street: s.side[k].own = k
        s.side[s.A].main, s.side[s.A].own = True, s.A; tidy = lambda g, r=.12: areas(g.intersection(Z).buffer(-r, join_style="mitre").buffer(r, join_style="mitre")); homes = merge([h["poly"] for h in s.homes if h["poly"].intersects(Z)])
        s.paint("yard", Z); solid = merge([s.public, homes]); green = tidy(merge(M.green).difference(solid)) if M.green else Polygon(); s.greens = green.difference(s.plot); s.wilds = tidy(merge(M.wild).difference(merge([solid, green, s.plot]))) if M.wild else Polygon(); s.paint("lawn", green, park=True); lots = tidy(merge(M.lots).difference(solid)) if M.lots else Polygon(); s.map_lots = lots; s.paint("lot", lots); s.paint("path", tidy(merge([l.buffer(w / 2, cap_style="flat", quad_segs=4) for l, w, _ in M.paths if l.intersects(Z)]).difference(solid)) if M.paths else Polygon())
        s.paint("walk", s.pavement.difference(homes)); s.paint("road", s.low); s.paint("kerb", tidy(s.low.buffer(KERB, quad_segs=5, join_style="mitre").difference(s.low).difference(homes), .02))
        far = box(s.c[0] - WIDE_, s.c[1] - WIDE_, s.c[0] + WIDE_, s.c[1] + WIDE_); s.outer = shapely.set_precision(far, G)

    def apron(s, out, q, lo, hi):
        g = s.strip_of(out, s.m[out] - .02, s.m[out] + 34, lo, hi).difference(s.low); g = next((p for p in polys(g) if p.intersects(s.plot.buffer(.1))), None)
        if g is not None: s.drives.append(dict(poly=g, street=q.id, lo=lo, hi=hi)); s.free.append(g.buffer(.6)); s.paint("drive", g)

    def lots(s): s.park, s.building_plots = None, []

    def neighbours(s):
        """houses of the map: those near by with all details, the others as plain bodies (quarter)"""
        s.make_air(); near = [h for h in s.homes if s.zone.buffer(-1).contains(h["poly"])]; far = max(1.0, len(near) / 70); s.boxes = []; body = STRtree([h["poly"] for h in near]) if near else None
        for h in near:
            g = h["poly"]; r = s.rng("house", h["id"]); d = Point(s.c).distance(g); c = g.centroid.coords[0]; q = min(s.streets, key=lambda q: q.line.distance(g)); p = q.line.interpolate(q.t_of(c)); front = s.H.side((p.x - c[0], p.y - c[1])); s.guess["storeys"] += not h["known"]; n = h["storeys"]
            if not h["known"] and h["kind"] in ("apartments", "commercial"): n = int(np.clip(n + r.integers(-1, 2), 1, 9))
            o = [near[int(j)]["poly"].buffer(1.6) for j in body.query(g.buffer(9)) if near[int(j)] is not h]; yard = g.buffer(float(r.uniform(4, 7)), join_style="mitre").intersection(s.zone).difference(merge([s.public, s.plot, s.map_lots, s.greens, *o])); yard = next((p for p in polys(yard) if p.contains(g.buffer(-.1))), Polygon())
            s.houses.append(dict(id=h["id"], poly=shapely.set_precision(shapely.geometry.polygon.orient(g), G), kind=h["kind"], storeys=n, front=front, near=d < 95, d=round(max(d * far, 113.0 if n > 10 else 0), 1)))
            if not yard.is_empty: s.yards.append(dict(id=h["id"], poly=yard, house=g, kind=h["kind"], side=front, block=None, near=d < 95)); h["kind"] in ("commercial", "public") and s.paint("pave", yard) or r.random() < .55 and s.paint("lawn", yard)
            s.paint("pave", areas(g.buffer(1.0, join_style="mitre").intersection(s.zone).difference(merge([s.public, s.plot, s.map_lots])))); s.paint("under", areas(g.buffer(-.15, join_style="mitre")))

    def make_air(s):
        s.blockers = [(h["poly"], h["storeys"] * 3.0) for h in s.homes if h["poly"].distance(s.H.all) < 120]; super().make_air()
        if s.eye.get("blocked", 0) > .05: s.notes.append(f"opening view: houses of the map stand in front of {s.eye['blocked']:.0%} of the house")

    def quarter(s):
        M, Z, O = s.M, s.zone, s.outer; R = merge([q.line.buffer(q.half, cap_style="flat", quad_segs=3) for q in s.streets if not q.line.within(Z)]); rest = O.difference(Z).difference(R); green = merge(M.green + M.wild) if M.green or M.wild else Polygon(); r = s.rng("quarter")
        x0, y0, x1, y1 = O.bounds; n = 6; w = (x1 - x0) / n
        for i in range(n):
            for j in range(n):
                c = box(x0 + i * w, y0 + j * w, x0 + (i + 1) * w, y0 + (j + 1) * w)
                for tone, g in ((2, rest.intersection(c).intersection(green)), (None, rest.intersection(c).difference(green))): s.quiet += [dict(poly=p, tone=tone if tone is not None else (0, 0, 1, 3)[int(r.integers(4))], id=f"{i}_{j}_{k}") for k, p in enumerate(polys(shapely.set_precision(g.buffer(-.2, join_style="mitre").buffer(.2, join_style="mitre"), G), 4))]
        for h in s.homes:
            g = h["poly"]
            if Z.buffer(-1).contains(g) or not O.contains(g) or g.area < 40: continue                        # those on the border of the detailed ground are plain bodies, too
            g = shapely.geometry.polygon.orient(max(polys(g.simplify(1.0)), key=lambda p: p.area)); s.boxes.append(dict(poly=g, ring=[tuple(p) for p in list(g.exterior.coords)[:-1]], n=min(h["storeys"], 30), tone=int(r.integers(5))))

    def markings(s):
        s.crossings = []; Z = s.zone.buffer(-5); busy = [q for q in s.streets if q.kind != "service"]
        for p in s.M.cross:
            q = min(busy, key=lambda q: q.line.distance(Point(p)), default=None)
            if q is None or q.line.distance(Point(p)) > 3 or not Z.contains(Point(p)): continue
            t = q.t_of(p); g = q.strip(-q.half, q.half, t - CROSS / 2, t + CROSS / 2)
            if t < 4 or t > q.L - 4 or any(c["street"] is q and abs(c["t"] - t) < 7 for c in s.crossings) or g.difference(s.low).area > .12 * g.area or s.joint(q, t, 0): continue
            s.crossings.append(dict(street=q, t=t, up=1)); n = max(3, int(q.w)); [s.paint("white", q.strip(-q.half + (i + .5) * q.w / n - .25, -q.half + (i + .5) * q.w / n + .25, t - CROSS / 2, t + CROSS / 2).intersection(s.low)) for i in range(n)]
        for q in busy:
            if q.w < 5.6 or q.lanes < 2 or q.line.distance(Point(s.c)) > REAL: continue
            step = 6.0 if q.main or q.w > 9 else 9.0
            for t in np.arange(3, q.L - 6, step):
                if s.joint(q, t + 1.5, 6 if q.one else 9) or not Z.contains(Point(q.at(t, 0))) or any(c["street"] is q and abs(c["t"] - t - 1.5) < 6 for c in s.crossings): continue
                for o in ([(i - q.lanes / 2) * q.w / q.lanes for i in range(1, q.lanes)] if q.one else [0]): s.paint("white", q.strip(o - .06, o + .06, t, t + 3).intersection(s.low))
        s.kerb_cars(busy); s.own_lines()

    def kerb_cars(s, busy):
        """cars along one side of the quiet streets and in the lots of the map; the streets with moving cars stay free"""
        moving = {id(s.side[s.A]), *[id(q) for q in s.second(s.side[s.A])]}; stop = merge([s.free_zone, *[d["poly"].buffer(3) for d in s.drives], *[c["street"].strip(-20, 20, c["t"] - 8, c["t"] + 8) for c in s.crossings]])
        for q in busy:
            if id(q) in moving or q.w < 6.4 or q.kind in ("motorway", "trunk", "primary"): continue
            r = s.rng("kerb", q.id); at = 1 if r.random() < .5 else -1
            for t in np.arange(6, q.L - 6, 5.8):
                p = q.at(t, at * (q.half - 1.12)); g = rect(*p, q.head(t) - 90, 2.0, 5.2)
                if s.zone.buffer(-4).contains(g) and s.low.contains(g) and not stop.intersects(g) and not s.joint(q, t, 9): s.bays.append(dict(p=p, rot=q.head(t) - 90 + (180 if at > 0 else 0), kind="kerb", w=STRIP, l=5.8, street=q.id))
        for g in polys(s.map_lots, 120):
            m = g.minimum_rotated_rectangle; c = np.array(m.exterior.coords)[:4]; e = sorted((c[1] - c[0], c[2] - c[1]), key=lambda v: -np.hypot(*v)); L, W = np.hypot(*e[0]), np.hypot(*e[1]); u, v = e[0] / L, e[1] / W; o = c.mean(0); ways_ = merge([l.buffer(1.2) for l, _, _ in s.M.paths if l.intersects(g)]) if s.M.paths else Polygon(); d, k = -W / 2 + 2.6, 0
            while d < W / 2 - 2.4:                                                                            # two rows back to back, 6 m to drive, …
                for i in range(int(L / 2.5)):
                    p = o + u * (-L / 2 + 1.25 + 2.5 * i) + v * d; f = rect(*p, ang(v) - 90, 2.5, 5.0)
                    if g.buffer(.15).contains(f) and not ways_.intersects(f) and s.low.distance(f) > .1: s.bays.append(dict(p=tuple(map(float, p)), rot=ang(v) - 90 + (0 if k % 2 else 180), kind="lot", w=2.5, l=5.0, lot="map", no=9)); a = f.exterior.coords; s.paint("white", LineString([a[1], a[2]]).buffer(.05, cap_style="flat").intersection(g))
                d += 11.0 if k % 2 == 0 else 5.0; k += 1

    def street_trees(s):
        """trees of the map where they stand; pits by rule along the pavements only where it knows none"""
        r = s.rng("pits"); known = [Point(t["p"]) for t in s.M.trees]; tree = STRtree(known) if known else None; stop = merge([s.free_zone, *[d["poly"].buffer(2.5) for d in s.drives], *[c["street"].strip(-20, 20, c["t"] - 4, c["t"] + 4) for c in s.crossings]]); homes = STRtree([h["poly"] for h in s.houses]) if s.houses else None
        for q in s.streets:
            if q.walk[0] < 2.3 or q.line.distance(Point(s.c)) > REAL or tree is not None and len(tree.query(q.line.buffer(q.half + 4))) > q.L / 40: continue
            for at in (-1, 1):
                for t in np.arange(10, q.L - 9, 9.0):
                    p = q.at(t, at * (q.half + KERB + 1.05)); g = rect(*p, q.head(t), 1.2, 1.2); P_ = Point(p)
                    if not s.zone.buffer(-2).contains(g) or not s.pavement.contains(g) or stop.intersects(g.buffer(.4)) or s.air.distance(P_) < 1.5 or s.joint(q, t, 5) or homes is not None and len(homes.query(P_, "dwithin", 2.6)) or r.random() < .12: continue
                    s.pits.append(dict(p=p, street=q.id, own=False, block="map")); s.paint("edge", g); s.paint("bed", rect(*p, q.head(t), 1.04, 1.04), pit=True)
        s.map_trees = [t for t in s.M.trees if s.zone.buffer(-2).contains(Point(t["p"])) and not s.low.contains(Point(t["p"])) and not s.plot.contains(Point(t["p"]))]

    # ------------------------------------------------------------------ questions of the other modules
    def joint(s, q, t, d): return any(abs(t - j) < h + d for j, h in q.joints)
    def away(s, q): return float(q.line.distance(Point(s.c)))
    def plot_span(s, q): x0, y0, x1, y1 = s.P; t = [q.t_of(p) for p in {"S": ((x0, y0), (x1, y0)), "N": ((x0, y1), (x1, y1)), "W": ((x0, y0), (x0, y1)), "E": ((x1, y0), (x1, y1))}[s.A]]; return (min(t), max(t)) if max(t) - min(t) > 12 else (max(0, t[0] - 15), min(q.L, t[0] + 15))
    def second(s, q):
        L = [o for o in s.streets if o is not q and o.kind != "service" and not o.one and o.L > 160 and s.away(o) < 200 and not o.line.intersects(q.line)]; return sorted(L, key=s.away)[:1]


def surroundings(H):
    """the town round the house: from the map if building.json asks for it and there is one, otherwise by rules"""
    if (H.B.get("site") or {}).get("kind", "plot") != "osm": return Town(H)
    M = load(H)
    if not isinstance(M, str): return RealTown(H, M)
    T = Town(H); T.kind = "plot"; T.notes.append(f"the real surroundings are missing: {M}. Streets and neighbours are invented"); return T


def credit(T):
    """names the source as its licence asks for; takes the line away again when the map is no longer used"""
    f = "data/credits/osm.json"
    if T.kind == "osm": save(f, json.dumps([dict(name="OpenStreetMap", author="OpenStreetMap contributors", license="ODbL-1.0", url="https://www.openstreetmap.org/copyright", used_for="streets, houses, parks and trees around the building (assets/geo/site_ground.glb, assets/geo/site_mid.glb, data/instances/site_*.json)")], indent=1) + "\n")
    elif (ROOT / f).exists(): (ROOT / f).unlink()
