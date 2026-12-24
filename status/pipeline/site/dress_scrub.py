"""Ground cover of the open land, medians, islands and verges, hedges of the survey, manholes and gratings -> data/instances/site_scrub.json.
Every plant comes from a cell of a fixed grid with its own random numbers, so a small change of the ground changes only the plants next to it.  Rich within 60 m of the building, thinning outwards, nothing beyond FAR.
`t` = lowest quality that shows the item (0 low, 1 medium, 2 high)."""
from collections import Counter

from dress_lib import *

FAR = 165.0; P = lambda n: f"assets/plants/{n}.glb"; S_ = lambda n: f"assets/street/{n}.glb"; TOWER = dict(HOUSES)["status"]
# what grows where: layers of (spacing m, how patchy 0-1, share of cells used, mix [(model, share, smallest, largest scale)])
DRY = [("grass_dry_a", .5, .5, .95), ("grass_dry_b", .5, .55, 1.0)]; LOWDRY = [("grass_dry_b", .75, .4, .7), ("grass_dry_a", .25, .35, .55)]
BUSH = [("scrub_a", .5, .7, 1.35), ("silver_shrub_a", .2, .8, 1.5), ("shrub_round_a", .17, .6, 1.1), ("broadleaf_a", .13, .8, 1.4)]; LOWBUSH = [("scrub_a", .3, .45, .75), ("silver_shrub_a", .35, .6, 1.0), ("shrub_round_a", .35, .45, .75)]
GARDEN = [("shrub_round_a", .24, .5, .9), ("broadleaf_a", .22, .8, 1.2), ("silver_shrub_a", .16, .7, 1.1), ("rosemary_a", .16, .8, 1.2), ("lavender_a", .1, .6, .9), ("shrub_white_a", .12, .5, .8)]; COVER = [("groundcover_a", 1, .8, 1.3)]
STONES = [("stone_a", .6, .6, 1.4), ("stone_b", .3, .6, 1.2), ("stone_c", .1, .5, .9)]
RECIPE = {
    "field": [(3.6, .8, .5, BUSH), (1.4, .55, .8, DRY), (3.8, .5, .4, STONES)], "verge": [(2.6, .6, .6, BUSH), (1.05, .3, .9, DRY), (4.5, .4, .3, STONES)], "grass": [(5.5, .8, .35, BUSH), (1.5, .5, .75, DRY), (5, .5, .3, STONES)], "graves": [(2.2, .6, .5, DRY)],
    "soil": [(7, .8, .25, BUSH), (2.0, .7, .6, LOWDRY), (2.6, .5, .5, STONES)], "median_dry": [(3.2, .5, .5, [("silver_shrub_a", 1, .4, .65)]), (.95, .35, .85, LOWDRY)], "median": [(1.35, .3, .85, LOWBUSH), (1.0, .3, .5, LOWDRY)],
    "garden": [(1.25, .3, .85, GARDEN), (1.1, .3, .6, COVER)], "gravel": [(2.4, .7, .4, LOWDRY)]}
WHICH = [("med_BY_E1", "median_dry"), ("med_NE.6", "median_dry"), ("med_NE.0", "median_dry"), ("med_", "median"), ("isl_", "median"), ("sw_nw_bed", "median"), ("tear_green", "field"), ("s_verge_soil", "soil"), ("s_verge", "verge"), ("fs_garden", "garden"), ("cul_garden", "garden"), ("cul_bed", "garden"), ("w_bed", "garden"),
         ("cem_ground", "graves"), ("nat_grass", "grass"), ("s_e_field", "grass"), ("nat_spoil", "soil"), ("nat_soil", "soil"), ("nat_bare", "soil"), ("w_lot_dirt", "soil"), ("cem_soil", "soil"), ("s_s_field", "soil"), ("cul_verge", "soil"), ("nat_lane_gravel", "gravel"), ("nat_grey", "gravel"), ("nat_base", "field"), ("fs_base", "field")]
KEEP = {"plot", "plaza", "path", "road", "sidewalk", "building"}                                                      # these groups stay clean (our own plot belongs to the plaza team)


def noise(x, y, size, salt):
    """smooth random field 0..1, patches of about `size` metres"""
    u, v = x / size, y / size; i, j = math.floor(u), math.floor(v); f, g = u - i, v - j; f, g = f * f * (3 - 2 * f), g * g * (3 - 2 * g); h = lambda a, b: zlib.crc32(f"{a},{b},{salt}".encode()) / 4294967295
    return (h(i, j) * (1 - f) + h(i + 1, j) * f) * (1 - g) + (h(i, j + 1) * (1 - f) + h(i + 1, j + 1) * f) * g


def rich(x, y): d = TOWER.distance(Point(x, y)); return float(np.interp(d, [60, 95, 135, FAR], [1, .42, .16, .05]))


def taken():
    """circles (x, y, r) and outlines that are already occupied by other lists"""
    c, o = [], []
    for n in ("site_trees", "site_street", "site_parked", "site_yard", "site_civic", "plaza_furniture", "plaza_trees"):
        J = opt(f"data/instances/{n}.json", {"items": []})
        for q in J["items"]:
            if not isinstance(q, dict): continue
            i = q.get("id") or J.get("asset"); b = box_of(i if "/" in i else f"assets/furniture/{i}.glb"); s = q.get("s", 1)
            if b is None: c.append((*q["p"], .5)); continue
            w, l = (b[1][0] - b[0][0]) * s, (b[1][1] - b[0][1]) * s
            if n.endswith("trees"): c.append((*q["p"], .3 + .02 * w if b[1][2] * s > 2.6 else w * .38))
            elif w > 1.2 or l > 1.2: o.append((n, rect(*q["p"], q.get("rot", 0), min(w, 3.2) if n == "site_street" else w, min(l, 3.2) if n == "site_street" else l, .15)))
            else: c.append((*q["p"], max(w, l) / 2 + .1))
    return c, o


def hedges(out, rep):
    """clipped hedges from modules, shrub rows from single plants that touch each other"""
    b = box_of(P("hedge_module_a"))
    for k, q in enumerate(O["hedges"]):
        l = LineString([p[:2] for p in q["path"]]); z = np.array(q["z"], float); at = np.array([l.project(Point(p[:2])) for p in q["path"]]); c = l.interpolate(.5, normalized=True)
        if dist(c.x, c.y) > 260: continue
        def put(name, s, w, rot, sc, sink=.03, **kw):
            p, e = l.interpolate(s), l.interpolate(min(s + .3, l.length)); f = l.interpolate(max(s - .3, 0)); a = math.atan2(e.y - f.y, e.x - f.x); x, y = p.x - w * math.sin(a), p.y + w * math.cos(a)
            if in_zone(x, y, 1): h = top_z(x, y)
            else: h = float(np.interp(s, at, z))
            out.append(item(P(name), x, y, h - sink, math.degrees(a) + rot, sc, **kw)); rep["hedges"] += 1
        if q["species"] == "ficus":
            s = q["h"] / b[1][2]; L, D = (b[1][0] - b[0][0]) * s * .93, (b[1][1] - b[0][1]) * s; rows = max(1, round(q["w"] / (D * .85))); n = max(1, round(l.length / L))
            for i in range(n):
                for j in range(rows): put("hedge_module_a", (i + .5) * l.length / n, (j - (rows - 1) / 2) * D * .8, 180 * (i + j & 1), round(s * (.98 + .04 * ((i * 7 + j * 3) % 5) / 4), 3), sink=.05)
            continue
        r = rng(*q["path"][0][:2], "hedge"); rows = 2 if q["w"] > 1.75 else 1; mix = ["shrub_round_a", "silver_shrub_a", "scrub_a", "broadleaf_a"]; red = "red" in q.get("note", ""); first = mix[int(r.integers(0, 3))]
        for j in range(rows):
            s = .35
            while s < l.length - .25:
                name = first if r.random() < .68 else mix[int(r.integers(0, 4))]
                if red and r.random() < .3: name = "shrub_orange_a"
                m = box_of(P(name)); sc = min(q["h"] * r.uniform(.82, 1.12) / m[1][2], 1.25 * q["w"] / rows / (m[1][0] - m[0][0]) * 1.15); w = (m[1][0] - m[0][0]) * sc; put(name, min(s + w * .3, l.length), (j - (rows - 1) / 2) * q["w"] * .5 + r.uniform(-.1, .1), r.uniform(0, 360), sc); s += w * r.uniform(.72, .95)


def build():
    out, rep, circles_outlines = [], Counter(), taken(); hedges(out, rep); C, OL = circles_outlines; C = C + [(*q["p"], .45) for q in out]; cell = 4.0; grid = {}
    def add(x, y, r): grid.setdefault((math.floor(x / cell), math.floor(y / cell)), []).append((x, y, r))
    for c in C: add(*c)
    outlines = Area(OL); clean = Area([(s["id"], p) for s, p in SURF if s["group"] in ("path", "road", "sidewalk")]); walls = FENCES
    def free(x, y, r, shrub):
        i, j = math.floor(x / cell), math.floor(y / cell)
        for a in (-1, 0, 1):
            for b in (-1, 0, 1):
                for u, v, q in grid.get((i + a, j + b), ()):
                    if math.hypot(u - x, v - y) < (r + q) * (.8 if shrub else .55): return False
        return True
    for s, poly in SURF:
        if s["group"] in KEEP: continue
        kind = next((v for k, v in WHICH if s["id"].startswith(k)), None)
        if kind is None or poly.area < 2: continue
        x0, y0, x1, y1 = poly.bounds
        for n, (step, patchy, share, mix) in enumerate(RECIPE[kind]):
            stone = mix is STONES; w = np.array([m[1] for m in mix]); w = w / w.sum(); names = [m[0] for m in mix]
            if stone and not any(exists(S_(m)) for m in names): continue
            for i in range(math.floor(x0 / step), math.ceil(x1 / step)):
                for j in range(math.floor(y0 / step), math.ceil(y1 / step)):
                    r = np.random.default_rng(zlib.crc32(f"{i},{j},{n},{kind}".encode())); x, y = (i + r.random()) * step, (j + r.random()) * step; a, b, c, e, f = r.random(5); k = int(r.choice(len(mix), p=w)); name = names[k]; lo, hi = mix[k][2:]; sc = lo + (hi - lo) * c
                    f_ = rich(x, y)
                    if f_ <= .05 or a > share * f_ or noise(x, y, 7 if kind in ("field", "grass", "soil", "verge") else 3, n) < patchy * .62 * (1 if f_ > .9 else 1.15): continue
                    m = box_of((S_ if stone else P)(name))
                    if m is None: continue
                    q = Point(x, y); rad = (m[1][0] - m[0][0]) * sc / 2; big = m[1][2] * sc > .62 and not stone; edge = min(rad * (.8 if big else .45), .55 if kind.startswith("median") else 9)
                    if not poly.contains(q) or not in_zone(x, y, 1): continue
                    if clean.hit(q, edge) or HOUSE.hit(q, .3 + rad * .5) or walls.hit(q, .18 + rad * (.55 if big else .3)) or outlines.hit(q, .1 + rad * .3) or OURS.contains(q) or not free(x, y, rad, big or stone): continue
                    add(x, y, rad); t = 0 if big and f_ > .5 or e < .16 * f_ else 1 if e < .5 * f_ else 2
                    out.append(item((S_ if stone else P)(name), x, y, round(top_z(x, y) - (.02 if stone else .03 + .03 * sc), 2), round(b * 360), round(sc, 2), **({"t": t} if t else {}))); rep[kind + (" stones" if stone else "")] += 1
    # ---- tufts along the foot of fences, walls and kerbs of the open land: nobody mows there
    for k, l in FENCE:
        if l.distance(TOWER) > 75: continue
        for i in range(int(l.length / .8)):
            r = np.random.default_rng(zlib.crc32(f"{k},{i}".encode())); p, e = l.interpolate((i + r.random()) * .8), l.interpolate(min((i + 1.2) * .8, l.length)); h = math.atan2(e.y - p.y, e.x - p.x); w = r.choice([-1, 1]) * r.uniform(.22, .5); x, y = p.x - w * math.sin(h), p.y + w * math.cos(h); q = Point(x, y); s = surface_at(x, y) if in_zone(x, y, 1) else None
            if s is None or s["group"] in KEEP - {"path"} or s["kind"] in ("asphalt", "asphalt_old", "concrete_light") or OURS.buffer(1).contains(q) or r.random() > .5 or outlines.hit(q, .15) or HOUSE.hit(q, .2) or not free(x, y, .25, False): continue
            sc = r.uniform(.38, .72); add(x, y, .3); out.append(item(P("grass_dry_b" if r.random() < .7 else "grass_dry_a"), x, y, top_z(x, y) - .04, r.uniform(0, 360), sc, t=1 if r.random() < .5 else 2)); rep["foot of fences"] += 1
    # ---- manholes in the carriageways and pavements, gratings at the kerbs
    for k in ("by_se_outer", "by_nw_outer", "by_nw_inner", "hst_in", "sst", "ne_left", "by_right_to_ne"):
        l = PATHS[k]; n = int(l.length / 38)
        for i in range(n):
            r = np.random.default_rng(zlib.crc32(f"mh{k}{i}".encode())); s = (i + r.uniform(.2, .8)) * 38; p, e = l.interpolate(s), l.interpolate(s + .5); h = math.atan2(e.y - p.y, e.x - p.x); w = r.uniform(-.9, .9); x, y = p.x - w * math.sin(h), p.y + w * math.cos(h)
            if dist(x, y) > 130 or not in_zone(x, y, 1) or not ROAD.hit(Point(x, y)): continue
            out.append(item(S_("manhole_round"), x, y, top_z(x, y) + .004, math.degrees(h) + r.uniform(-20, 20), 1)); rep["manholes"] += 1
    for k, side in (("by_se_outer", -1), ("by_nw_outer", 1), ("hst_in", -1), ("sst", -1)):
        l = PATHS[k]; n = int(l.length / 24)
        for i in range(n):
            s = (i + .5) * 24; p, e = l.interpolate(s), l.interpolate(s + .5); h = math.atan2(e.y - p.y, e.x - p.x); u, v = -math.sin(h), math.cos(h); w = next((w for w in np.arange(1.2, 5.5, .05) if not ROAD.hit(Point(p.x + side * w * u, p.y + side * w * v))), None)
            if w is None or dist(p.x, p.y) > 130: continue
            w -= .3; x, y = p.x + side * w * u, p.y + side * w * v
            if not in_zone(x, y, 1) or not ROAD.hit(Point(x, y)): continue
            out.append(item(S_("drain_grating"), x, y, top_z(x, y) + .004, math.degrees(h), 1)); rep["gratings"] += 1
    out.sort(key=lambda q: q.get("t", 0)); n = write_list("site_scrub", "Hedges, shrubs, dry grass and stones of the open land, manholes and gratings. t = lowest quality that shows it (0 low, 1 medium, 2 high).", out)
    return out, {"items": n, "by kind": dict(rep), "models": dict(Counter(q["id"].split("/")[-1][:-4] for q in out).most_common()), "shown on low / medium / high": [sum(q.get("t", 0) <= t for q in out) for t in range(3)], "kB": round((OUT / "data/instances/site_scrub.json").stat().st_size / 1024)}


if __name__ == "__main__": print(json.dumps(build()[1], ensure_ascii=False, indent=1))
