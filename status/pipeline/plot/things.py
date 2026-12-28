"""Things that stand on the ground: trees, beds, hedges, lamps, seats, cars, people -> data/instances/{plaza_*,site_*,people}.json, data/site/{walk,obstacles,manifest}.json

Every thing asks `Busy` for its footprint first, so nothing stands in anything else, in a door's way or in the opening view (T.air: only things below 1.3 m, and trees never). Models and their sizes come from the library.
`t` = lowest quality that shows a thing: 0 always, 1 medium, 2 high (not on phones), 3 ultra.
"""
from collections import defaultdict

from shapely.strtree import STRtree

from base import *                                                                                          # noqa: F401,F403
from eye import TALL, WIDE, seen
from town import KERB, STRIP, WALK                                                                           # noqa: F401

P, S, C, M = "assets/plants/%s_a.glb", "assets/street/%s.glb", "assets/vehicles/%s.glb", "assets/people/%s.glb"
LOW = 1.3                                                                                                    # what may stand in the opening view
# beds: (species, distance between plants, height class 0 = edge, 1 = middle, 2 = back)
THEMES = (  # one of them per building; each works with little water
    (("fescue_blue", .42, 0), ("groundcover", .7, 0), ("lavender", .62, 1), ("rosemary", .62, 1), ("pennisetum", .85, 2), ("silver_shrub", .78, 2)),
    (("groundcover", .7, 0), ("shrub_yellow", .66, 0), ("agapanthus", .7, 1), ("shrub_white", .85, 1), ("phormium", .9, 2), ("shrub_round", 1.05, 2)),
    (("fescue_blue", .42, 0), ("lavender", .58, 0), ("silver_shrub", .75, 1), ("salvia", .8, 1), ("pennisetum", .85, 2), ("shrub_round", 1.05, 2)))
STREET_TREES = (("ficus_b", .72, .9), ("jacaranda_a", .62, .82), ("carob_b", .85, 1.05), ("street_young_a", 1.1, 1.4), ("olive_a", .85, 1.0), ("ficus_a", .68, .85))
GENUS = (("ficus", "ficus_a"), ("olea", "olive_a"), ("pinus", "pine_aleppo_a"), ("cupressus", "cypress_a"), ("phoenix", "date_palm_b"), ("washingtonia", "washingtonia_b"), ("jacaranda", "jacaranda_a"), ("eucalyptus", "eucalyptus_b"), ("ceratonia", "carob_a"))          # names in the map -> trees of the library
YARD_TREES = (("olive_a", .8, 1.1, .16), ("olive_b", .8, 1.15, .14), ("carob_a", .7, 1.0, .10), ("carob_b", .8, 1.1, .12), ("ficus_a", .7, 1.0, .10), ("cypress_a", .6, .95, .10), ("jacaranda_a", .7, 1.0, .08), ("washingtonia_b", .8, 1.2, .07), ("date_palm_b", .8, 1.1, .05), ("pine_aleppo_a", .6, .85, .05), ("eucalyptus_b", .55, .8, .03))
PARK_TREES = (("ficus_a", .95, 1.15), ("jacaranda_a", .9, 1.1), ("carob_a", .9, 1.1), ("olive_a", .95, 1.1), ("pine_aleppo_a", .8, 1.0))
CARS = (("sedan", .34), ("hatchback", .31), ("sedan_b", .19), ("suv_b", .10), ("suv", .06))


class Busy:
    """what stands where: footprints in a grid of 6 m"""
    def __init__(s): s.g = defaultdict(list)
    def cells(s, g): x0, y0, x1, y1 = g.bounds; return [(i, j) for i in range(int(x0 // 6), int(x1 // 6) + 1) for j in range(int(y0 // 6), int(y1 // 6) + 1)]
    def add(s, g, what=""): [s.g[c].append((g, what)) for c in s.cells(g)]; return g
    def hit(s, g, but=()): return next((w or "?" for c in s.cells(g) for q, w in s.g[c] if w not in but and q.intersects(g)), None)
    def free(s, g, but=()): return s.hit(g, but) is None


class Dress:
    def __init__(s, T, ground):
        s.T, s.H, s.G = T, T.H, ground; s.id = s.H.id; s.L = defaultdict(list); s.busy = Busy(); s.walls = STRtree([g for g, _ in T.solids]) if getattr(T, "solids", None) else None; s.solid = [g for g, _ in getattr(T, "solids", [])]; s.trees_ = []; s.air = T.air; s.count = defaultdict(int)
        for g, h in getattr(T, "solids", []): s.busy.add(g, "house")
        s.busy.add(s.H.foot.buffer(.3), "house"); [s.busy.add(g, "door") for g in T.free]; [s.busy.add(d["poly"].buffer(.5), "drive") for d in T.drives]
        s.rows = {}; s.own_trees(); s.places(); s.park(); s.map_trees(); s.street_trees(); s.yards(); s.lamps(); s.seats(); s.front_things(); s.beds(); s.cars(); s.further(); s.people()

    def rng(s, *a): return rng(s.id, "dress", *a)
    def size(s, n): return size(n)
    def put(s, name, asset, x, y, rot=0.0, k=1.0, v=0, dz=0.0, what=None, r=None, **more):
        """adds a thing to a list, on the ground as it is built there"""
        z = float(s.G.at(x, y)) + dz; s.L[name].append(item(asset, x, y, z, rot, k, v, **more)); s.count[asset.split("/")[-1][:-4] if "/" in asset else asset] += 1
        if r: s.busy.add(Point(x, y).buffer(r, quad_segs=4), what or "thing")
        return z

    # ------------------------------------------------------------------ trees
    def tree(s, name, kind, x, y, k, r, t=0, near_house=True, but=(), margin=1.0):
        """a tree if its trunk is free, its crown stays off walls and it does not stand in the opening view"""
        w, d, h = size(P[:-6] % kind + ".glb"); R = max(w, d) / 2 * k; p = Point(x, y)
        if not s.busy.free(p.buffer(.45), but) or s.air.distance(p) < min(R * .8, 3): return False
        if s.H.all.distance(p) < max(1.8, R * margin * .92) or s.wall_near(p, R * .55): return False
        if any(math.dist((x, y), q[0]) < (R + q[1]) * .62 for q in s.trees_ if abs(q[0][0] - x) < 14 and abs(q[0][1] - y) < 14): return False
        s.put(r, f"assets/plants/{kind}.glb", x, y, float(s.rng("rot", x, y).uniform(0, 360)), k, what="tree", r=.4, **({"t": t} if t else {})); s.trees_.append(((x, y), R, h * k, kind)); return True

    def wall_near(s, p, d): return s.walls is not None and len(s.walls.query(p, "dwithin", d)) > 0

    def own_trees(s):
        """trees of the plot: one on every green island of the lot, then single ones in the gardens and in the front beds where they do not hide the house"""
        T = s.T; r = s.rng("own"); want = T.trees; kind = [("street_young_a", 1.1, 1.35), ("olive_b", .8, .95), ("ficus_b", .55, .7)][int(r.integers(3))]; n = 0
        for b in T.beds:
            if b.get("tree") and n < want + 4: x, y = b["tree"]; far = s.H.all.distance(Point(x, y)); q = kind if far < 5.5 else ("ficus_b", .72, .88); n += s.tree(q[0], q[0], x, y, float(r.uniform(*q[1:])), "plaza_trees")
        spots = []
        for g in T.lawns:
            if T.park is not None and T.park.intersection(g).area > .5 * g.area: continue
            x0, y0, x1, y1 = g.bounds; spots += [(x, y) for x in np.arange(x0 + 1.4, x1, 3.7) for y in np.arange(y0 + 1.4, y1, 3.7) if g.buffer(-1.0).contains(Point(x, y))]
        for i in r.permutation(len(spots)):
            if n >= want: break
            x, y = (float(v) + float(r.uniform(-.7, .7)) for v in spots[i]); q = (("cypress_b", .55, .75), ("olive_a", .8, 1.0), ("olive_b", .85, 1.1), ("carob_b", .7, .9))[int(r.integers(4))]; n += s.tree(q[0], q[0], x, y, float(r.uniform(*q[1:])), "plaza_trees")
        for b in [b for b in T.beds if b["kind"] in ("front", "side")]:                                   # olives in front beds, away from the shown corner
            if n >= want: break
            x, y = b["poly"].centroid.coords[0]; n += s.tree("olive_b", "olive_b", x, y, float(r.uniform(.75, .9)), "plaza_trees", margin=.8)
        s.own = n

    def park(s):
        T = s.T
        if T.park is None: return
        r = s.rng("park"); g = T.park; x0, y0, x1, y1 = g.bounds; pal = [PARK_TREES[i] for i in r.permutation(len(PARK_TREES))[:3]]; way = T.park_way.buffer(1.3); n = 0; want = int(np.clip(g.area / 95, 4, 26)); hubs = [(float(r.uniform(x0 + 3, x1 - 3)), float(r.uniform(y0 + 3, y1 - 3))) for _ in range(max(3, want // 4))]
        for i in range(want * 14):                                                                           # in loose groups, not in rows
            if n >= want: break
            h = hubs[int(r.integers(len(hubs)))]; x, y = h[0] + float(r.normal(0, 5.5)), h[1] + float(r.normal(0, 5.5)); q = pal[int(r.choice(3, p=[.5, .3, .2]))]
            if g.buffer(-1.6).contains(Point(x, y)) and not way.contains(Point(x, y)): n += s.tree(q[0], q[0], x, y, float(r.uniform(*q[1:])), "plaza_trees")
        # shrubs in drifts round the foot of some trees and along the far border
        rows = [k for k in SIDES if k not in (T.A, T.park_side)]; strip = merge([box(x0, y1 - 2.2, x1, y1) if T.A == "S" else box(x0, y0, x1, y0 + 2.2) if T.A == "N" else box(x1 - 2.2, y0, x1, y1) if T.A == "W" else box(x0, y0, x0 + 2.2, y1)]).difference(way); s.planting(strip, "plaza_plants", s.rng("park strip"), t=1, dense=.8)

    def map_trees(s):
        """trees that the map knows (osm.py), of the kind it names, and loose groups in its parks"""
        T = s.T; r = s.rng("map trees"); mix = [("olive_b", .8, 1.1), ("ficus_b", .7, .9), ("carob_a", .75, 1.0), ("jacaranda_a", .7, .95), ("pine_aleppo_a", .6, .85), ("cypress_b", .7, .95)]
        for q in getattr(T, "map_trees", []):
            k = next((m for g, m in GENUS if g in q["genus"]), None) or ("pine_aleppo_a" if q["needle"] else mix[int(r.integers(4))][0]); h = size(P[:-6] % k + ".glb")[2]; z = float(np.clip(q["h"] / h, .45, 1.35)) if q["h"] else float(r.uniform(.7, 1.0)); s.tree(k, k, *q["p"], z, "site_trees", margin=.6)
        for g, per in [(g, 110) for g in polys(getattr(T, "greens", None), 150)] + [(g, 60) for g in polys(getattr(T, "wilds", None), 150)]:
            n = int(min(g.area / per, 60)); x0, y0, x1, y1 = g.bounds; done = 0
            for _ in range(n * 8):
                if done >= n: break
                p = Point(float(r.uniform(x0, x1)), float(r.uniform(y0, y1))); k = mix[int(r.integers(len(mix)))]
                if g.buffer(-1.5).contains(p): done += s.tree(k[0], k[0], p.x, p.y, float(r.uniform(*k[1:])), "site_trees")

    def places(s):
        """benches round the places to sit, open towards the way that leads there"""
        for q in s.T.places:
            c, r = q["p"], q["r"] - .75; n = 3 if q["r"] > 3 else 2
            for i in range(n): a = 360 * i / 3 + 50 if q["open"] is None else q["open"] + (115 if i else -115); u = vec(a); x, y = c[0] + u[0] * r, c[1] + u[1] * r; f = rect(x, y, a + 90, 1.9, .7); s.busy.free(f) and (s.put("plaza_furniture", S % "bench", x, y, a + 90, what="bench"), s.busy.add(f, "bench"))

    def street_trees(s):
        """one species per street, trees in the pits"""
        kinds = {}
        for q in s.T.pits:
            r = s.rng("pit", *map(float, q["p"])); k = kinds.setdefault(q["street"], STREET_TREES[int(s.rng("species", q["street"]).integers(len(STREET_TREES)))])
            if r.random() < .06: continue                                                                    # one is missing here and there
            s.tree(k[0], k[0], *q["p"], float(r.uniform(*k[1:])), "site_trees", but=("pit",), margin=.8)

    def yards(s):
        """gardens of the neighbours: a few trees, hedges and shrubs along the walls"""
        T = s.T; names, _, _, p = zip(*YARD_TREES)
        for y in T.yards:
            r = s.rng("yard", y["id"]); g = y["poly"]; h = y.get("house"); far = Point(s.T.c).distance(g); area = g.difference(h.buffer(.8)) if h is not None and not h.is_empty else g; area = area.buffer(-.9); x0, y0, x1, y1 = g.bounds; paved = y.get("kind") in ("commercial", "public"); n = int(r.integers(1, 3)) if paved else int(r.integers(2, 6)); done = 0
            if y.get("kind") == "square": n = max(4, int(g.area / 70))
            for _ in range(n * 9):
                if done >= n: break
                q = Point(float(r.uniform(x0, x1)), float(r.uniform(y0, y1))); k = YARD_TREES[int(r.choice(len(names), p=np.array(p) / sum(p)))]
                if area.contains(q): done += s.tree(k[0], k[0], q.x, q.y, float(r.uniform(k[1], k[2])), "site_trees", t=0 if far < 110 else 1)
            if paved: continue
            for _ in range(int(r.integers(3, 9))):                                                           # shrubs in front of the walls
                side = int(r.integers(4)); u = float(r.uniform(.06, .94)); q = [(x0 + (x1 - x0) * u, y0 + .75), (x0 + (x1 - x0) * u, y1 - .75), (x0 + .75, y0 + (y1 - y0) * u), (x1 - .75, y0 + (y1 - y0) * u)][side]; m = str(r.choice(["shrub_round", "bougainvillea", "silver_shrub", "shrub_white", "rosemary", "shrub_pink"])); k = float(r.uniform(.9, 1.5)); w = size(P % m)[0] * k * .4
                for i in range(int(r.integers(1, 5))):
                    a = q[0] + (i * w * 2.1 if side < 2 else 0), q[1] + (i * w * 2.1 if side > 1 else 0); f = Point(a).buffer(w, quad_segs=3)
                    if g.contains(Point(a)) and s.busy.free(f): s.put("site_scrub", P % m, *a, float(r.uniform(0, 360)), k * float(r.uniform(.85, 1.1)), what="shrub", t=1 if far < 60 else 2); s.busy.add(f, "shrub")

    # ------------------------------------------------------------------ street
    def lamps(s):
        """street lamps 25 m apart, .5 m behind the kerb, arm over the road, none hanging into the opening picture; drains at the kerb"""
        T = s.T; e = T.eye; real = getattr(T, "pavement", None)
        def shows(name, x, y, rot):
            (_, _, _), (_, y1, z1) = box_of(name); u = vec(rot + 90); P_ = [(x + u[0] * a, y + u[1] * a, z) for a, z in ((0, z1 * .6), (0, z1), (y1, z1), (y1, z1 - .4))]
            for asp in (21 / 9, WIDE, 4 / 3, TALL):
                q, w = seen(e["eye"], e["look"], e["fov"], P_, asp)
                if any(0 < v < 45 and abs(a) < 1.1 and abs(b) < 1.2 for (a, b), v in zip(q, w)): return True
        for q in T.streets:
            off = T.away(q)
            if off > 150: continue
            if not max(q.walk): continue
            lo, hi = q.span(T.zone); r = s.rng("lamp", q.id); name = S % ("lamp_single" if q.main else "lamp_single_8"); step = 26.0 if q.main else 24.0; t = lo + float(r.uniform(4, 10)); at = 1 if r.random() < .5 else -1
            if q.own in T.street: at = 1 if q.off(T.c) < 0 else -1                                  # beside the house the lamps stand on the other side
            while t < hi - 3:
                for d in (0, 3, -3, 6, -6, 9, -9):
                    strip = any(g.distance(Point(*q.at(t + d, at * (q.half + 1)))) < 1.4 for g, w in T.strips); o = at * (q.half + KERB + .45 + (STRIP if strip else 0)); x, y = q.at(t + d, o); f = Point(x, y).buffer(.45)
                    if not T.zone.contains(f) or T.low.buffer(.1).intersects(f) or real is not None and not real.contains(f) or not s.busy.free(f) or s.air.distance(f) < .5 or T.joint(q, t + d, 3): continue
                    rot = q.face(t + d, at)
                    if not shows(name, x, y, rot): s.put("site_street", name, x, y, rot, what="lamp", r=.4, **({"t": 1} if off > 90 else {})); break
                t += step
            if off > 75: continue
            for t in np.arange(lo + 12, hi - 8, 32.0):                                                       # drains in the gutter
                for at in (-1, 1):
                    x, y = q.at(t, at * (q.half - .24))
                    if not T.joint(q, t, 6) and T.low.contains(Point(x, y).buffer(.2)) and not any(g.distance(Point(x, y)) < .6 for g, _ in T.strips): s.put("site_street", S % "drain_grating", x, y, q.head(t), dz=.012, t=1)
            for t in np.arange(lo + 21, hi - 8, 47.0):
                if not T.joint(q, t, 3) and T.low.contains(Point(q.at(t, q.half * .5)).buffer(.4)): s.put("site_street", S % "manhole_round", *q.at(t, q.half * .5), dz=.012, t=1)

    # ------------------------------------------------------------------ in front of the house
    def seats(s):
        """tables of the café: rows along the façade, parasols over every second one"""
        r = s.rng("cafe"); s.tables = []
        for q in s.T.seats:
            k = q["side"]; n = max(1, int((q["b"] - q["a"]) / 2.35)); rows = 2 if q["d"][1] - q["d"][0] > 3.6 else 1; out = ang(SIDES[k]) - 90
            for j in range(rows):
                for i in range(n):
                    t = q["a"] + (q["b"] - q["a"]) * (i + .5) / n; d = q["d"][0] + (q["d"][1] - q["d"][0]) * (j + .5) / rows; x, y = s.T.spot(k, t, d); f = Point(x, y).buffer(1.0)
                    if not s.busy.free(f, ("door",)) or any(g.contains(Point(x, y)) for g in s.T.free): continue
                    s.put("plaza_furniture", "cafe_table_sq", x, y, out + 45 * (i % 2 == 0), what="table"); s.busy.add(f, "table"); a0 = float(r.uniform(0, 60)); chairs = []
                    for c in range(3 if (i + j) % 2 else 2):
                        a = a0 + c * (120 if (i + j) % 2 else 180); u = vec(a); e = x + u[0] * .62, y + u[1] * .62; chairs.append((*e, a + 90)); s.put("plaza_furniture", "cafe_chair", *e, a + 90 + float(r.uniform(-9, 9)))
                    s.tables.append(dict(p=(x, y), chairs=chairs))
                    if (i + j) % 2 == 0: s.put("plaza_furniture", S % "umbrella_white", x + .02, y + .02, out + float(r.uniform(-4, 4)))

    def front_things(s):
        """benches at the beds, bins, stands for bicycles near the main door, bollard lights along the way in"""
        T = s.T; r = s.rng("front")
        for b in T.beds:
            if b["kind"] != "front" or not b.get("seat"): continue
            k = b["side"]; t = s.T.along(k, b["poly"].centroid.coords[0]); d = T.m[k] - 1.6 + .55; x, y = T.spot(k, t, d); rot = ang(SIDES[k]) - 90; f = rect(x, y, rot, 2.0, .8)
            if s.busy.free(f): s.put("plaza_furniture", S % "bench", x, y, rot); s.busy.add(f, "bench"); u = vec(rot); e = x + u[0] * 1.35, y + u[1] * 1.35; f = Point(e).buffer(.35); s.busy.free(f) and s.put("plaza_furniture", S % "bin_litter", *e, rot, what="bin", r=.3)
        m = s.H.main
        if not m: return
        k = m["side"]; x0, y0, x1, y1 = s.H.box; lo, hi = (x0, x1) if k in "SN" else (y0, y1); t0 = T.along(k, m["c"]); rot = ang(SIDES[k]) - 90; n = 0
        for d in (T.m[k] - .75, 2.0, 5.0):                                                                   # stands for bicycles, as near to the door as there is room
            for dt in sorted(np.arange(-26, 26.1, .5), key=lambda v: (abs(v), v)):
                x, y = T.spot(k, t0 + dt, d); f = rect(x, y, rot, 3.5, 1.9)
                if n >= 2 or not lo + 1 < t0 + dt < hi - 1 or abs(dt) < 4 or not s.busy.free(f) or not T.plot.contains(f) or any(f.intersects(b["poly"]) for b in T.beds) or any(f.intersects(q["poly"]) for q in T.seats): continue
                s.put("plaza_furniture", S % "bike_rack", x, y, rot); s.busy.add(f, "bikes"); n += 1; u = vec(rot)
                for i in range(int(r.integers(1, 4))): o = -1.1 + .78 * i + float(r.uniform(-.06, .06)); s.put("site_parked", C % "bicycle", x + u[0] * o, y + u[1] * o, rot + float(r.choice([0, 180])) + float(r.uniform(-4, 4)), v=int(r.integers(4)), t=1)
        w = max(3.0, m["w"] + 2.6) / 2 + .35                                                                 # lights along the way to the door
        for d in np.arange(2.2, T.m[k] - .6, 2.6):
            for o in (-w, w): x, y = T.spot(k, t0 + o, d); f = Point(x, y).buffer(.12); s.busy.free(f, ("door",)) and not any(b["poly"].contains(Point(x, y)) for b in T.beds) and s.put("plaza_lights", S % "plaza_bollard", x, y, rot, what="light", r=.12)

    # ------------------------------------------------------------------ planting
    def planting(s, g, name, r, t=0, dense=1.0, back=None, low=False):
        """drifts of a few species: every plant belongs to the nearest of some seeds, low ones at the edge, high ones at the back"""
        pal = THEMES[int(rng(s.id, "theme").integers(len(THEMES)))]
        for g in polys(g, .25):
            x0, y0, x1, y1 = g.bounds; n = max(2, int(g.area / 2.6)); seeds = [(float(r.uniform(x0, x1)), float(r.uniform(y0, y1))) for _ in range(n)]; depth = lambda p: Point(p).distance(g.boundary); deep = max(.3, max((depth(q) if g.contains(Point(q)) else 0) for q in seeds)); kind = []
            for q in seeds: h = back(q) if back else depth(q) / deep; c = [k for k in pal if abs(k[2] / 2 - np.clip(h, 0, 1)) < .34 and not (low and k[2] == 2)] or list(pal[:2]); kind.append(c[int(r.integers(len(c)))])
            step = .4; P_ = [(x + (step / 2 if j % 2 else 0), y) for j, y in enumerate(np.arange(y0 + .1, y1, step * .87)) for x in np.arange(x0 + .1, x1, step)]; mine = defaultdict(list)
            for i in r.permutation(len(P_)):
                x, y = P_[i][0] + float(r.uniform(-.09, .09)), P_[i][1] + float(r.uniform(-.09, .09)); p = Point(x, y); j = min(range(n), key=lambda k: (seeds[k][0] - x) ** 2 + (seeds[k][1] - y) ** 2); a, d, h = kind[j]; d *= dense ** -.5
                if not g.contains(p) or p.distance(g.boundary) < d * .3 or not s.busy.free(p.buffer(.12), ("bed",)): continue
                if any((x - u) ** 2 + (y - v) ** 2 < (.5 * (d + e)) ** 2 * .9 for (cx, cy) in ((int(x // 1) + a_, int(y // 1) + b_) for a_ in (-1, 0, 1) for b_ in (-1, 0, 1)) for u, v, e in mine[(cx, cy)]): continue
                k = float(r.uniform(.8, 1.12)); f = P % a if there(P % a) else f"assets/plants/{a}.glb"; b = size(f); near = s.H.foot.distance(p)
                if near < b[0] / 2 * k * .8: continue
                mine[(int(x // 1), int(y // 1))].append((x, y, d)); s.put(name, f, x, y, float(r.uniform(0, 360)), k, **({"t": t} if t else {}))

    def beds(s):
        T = s.T
        for b in T.beds:
            g = b.get("soil")
            if g is None or g.is_empty: continue
            r = s.rng("bed", b["id"]); k = b["side"]
            if b["kind"] == "hedge":
                x0, y0, x1, y1 = g.bounds; along = x1 - x0 > y1 - y0; L = max(x1 - x0, y1 - y0); w = size(P % "hedge_module")[0] * 1.12 * .9; n = max(1, int(L / w))
                for i in range(n):
                    t = (i + .5) / n; x, y = (x0 + (x1 - x0) * t, (y0 + y1) / 2) if along else ((x0 + x1) / 2, y0 + (y1 - y0) * t)
                    if g.contains(Point(x, y)) and s.busy.free(Point(x, y).buffer(.3)): s.put("plaza_plants", P % "hedge_module", x, y, (0 if along else 90) + 180 * (i % 2), 1.12 * float(r.uniform(.97, 1.05)))
                s.busy.add(g, "hedge"); continue
            x0, y0, x1, y1 = s.H.box; d0 = lambda q: {"S": y0 - q[1], "N": q[1] - y1, "W": x0 - q[0], "E": q[0] - x1}[k]; far, near = (max(d0(q) for q in g.exterior.coords), min(d0(q) for q in g.exterior.coords)) if g.geom_type == "Polygon" else (1, 0)
            s.planting(g, "plaza_plants", r, back=(lambda q: 1 - (d0(q) - near) / max(far - near, .1)) if b["kind"] == "front" else None, low=b["kind"] in ("isle", "park")); s.busy.add(g, "bed")

    # ------------------------------------------------------------------ cars
    def car(s, b, r, t=0, kind=None):
        name = kind or CARS[int(r.choice(len(CARS), p=[c[1] for c in CARS]))][0]; c = s.cat[name]; mix = np.array(c["paint_mix"], float)[:len(c["paints"])]; paint = int(r.choice(c["paints"], p=mix / mix.sum())); soft = lambda v: float(np.clip(r.normal(0, v), -1.7 * v, 1.7 * v)); rot = b["rot"] + (180 if b["kind"] == "lot" and r.random() < .3 else 0) + soft(1.0); lo, hi = c["bbox"][0][1], c["bbox"][1][1]; mid = (lo + hi) / 2; a = math.radians(rot); d = soft(.1); u = -math.sin(a), math.cos(a); e = soft(.06)
        x, y = b["p"][0] - u[0] * (mid - d) + u[1] * e, b["p"][1] - u[1] * (mid - d) - u[0] * e; g = rect(x, y, rot, c["bbox"][1][0] * 2, hi - lo, mid)
        s.put("site_parked", C % name, x, y, rot, v=paint + 8, **({"t": t} if t else {})); s.parked.append((g, c["bbox"][1][2], name)); s.busy.add(g.buffer(.15), "car")

    def cars(s):
        s.cat = json.loads((HOME / "data/vehicles.json").read_text()); s.parked = []; m = s.H.main["c"] if s.H.main else s.T.c
        for i, b in enumerate(s.T.bays):
            r = s.rng("car", i, *map(float, b["p"])); d = math.dist(b["p"], s.T.c)
            if r.random() > (.66 if b["kind"] == "lot" else .74): continue
            if s.air.intersects(rect(*b["p"], b["rot"], 1.8, 4.4)): continue
            s.car(b, r, 0 if d < 95 else 1 if d < 140 else 2)
        lot = sorted((b for b in s.T.bays if b["kind"] == "lot"), key=lambda b: math.dist(b["p"], m))[:1]
        for b in lot: u = vec(b["rot"] + 90); x, y = b["p"][0] + u[0] * 2.75, b["p"][1] + u[1] * 2.75; f = Point(x, y).buffer(.2); s.busy.free(f, ("bed",)) and s.put("site_street", S % "sign_parking_disabled", x, y, b["rot"] + 180, what="sign", r=.2)

    # ------------------------------------------------------------------ further out
    def further(s):
        """trees between the plain blocks, up to 420 m"""
        r = s.rng("further"); T = s.T; names, _, _, p = zip(*YARD_TREES); body = STRtree([b["poly"] for b in T.boxes]) if T.boxes else None; n = 0
        for q in T.quiet:
            x0, y0, x1, y1 = q["poly"].bounds; d = Point(T.c).distance(q["poly"])
            if d > 400: continue
            for _ in range(int(q["poly"].area / (430 if d < 250 else 800))):
                x, y = float(r.uniform(x0 + 2, x1 - 2)), float(r.uniform(y0 + 2, y1 - 2)); u = Point(x, y); k = YARD_TREES[int(r.choice(len(names), p=np.array(p) / sum(p)))]
                if not q["poly"].contains(u) or body is not None and len(body.query(u, "dwithin", 2.2)): continue
                s.L["site_trees"].append(item(f"assets/plants/{k[0]}.glb", x, y, float(s.G.at(x, y)), float(r.uniform(0, 360)), float(r.uniform(k[1], k[2])), t=1 if d < 220 else 2)); n += 1
        s.count["trees far out"] = n

    # ------------------------------------------------------------------ people
    def person(s, who, x, y, look, r, t=0, seated=False):
        """somebody who looks into the direction `look` (plan angle); keeps .6 m from things and 7 m from the opening view's camera"""
        f = Point(x, y).buffer(.42, quad_segs=4)
        if not seated and (not s.busy.free(f, ("door",)) or math.dist((x, y), s.T.eye["eye"][:2]) < 7 or s.T.low.intersects(f)): return False
        if not seated: s.busy.add(f, "person")
        s.L["people"].append(item(M % who, x, y, float(s.G.at(x, y)), look - 90, 1.0, 0, t=t, zone="site") | {"v": int(r.integers(8))}); return True

    def people(s):
        T = s.T; r = s.rng("people"); m = s.H.main; s.L["people"] = []
        if m:
            k = m["side"]; n = m["n"]; t = T.along(k, m["c"]); at = lambda dt, d: T.spot(k, t + dt, d); inn = ang((-n[0], -n[1])); out = ang(n)
            s.person("man_walk", *at(.7, 5.2), inn + 3, r); s.person("woman_walk", *at(-.9, 3.0), out - 4, r)
            for dt in (3.6, -3.6, 5.2, -5.2, 7.0): 
                a, b = at(dt, 1.9), at(dt + 1.05, 2.0); u = ang((b[0] - a[0], b[1] - a[1]))
                if s.busy.free(Point(a).buffer(.45)) and s.busy.free(Point(b).buffer(.45)): s.person("man_talk", *a, u, r), s.person("woman_talk", *b, u + 180, r); break
        q = T.side[T.A]; up = -1 if q.off(T.c) < 0 else 1; w = q.half + KERB; lo, hi = T.plot_span(q)
        spots = [(lo + (hi - lo) * f, o) for f, o in ((.30, 2.9), (.62, 2.6), (.85, 3.1), (.12, 2.4))]
        for (t, o), who, back in zip(spots, ("couple", "woman_dress", "man_phone", "woman_old"), (1, -1, 1, -1)):
            x, y = q.at(t, up * (w + o)); d = q.head(t) + (0 if back > 0 else 180)
            if who == "couple": s.person("couple_w", x, y, d, r); u = vec(d - 90); s.person("couple_m", x + u[0] * .62, y + u[1] * .62, d, r)
            else: s.person(who, x, y, d + (0 if who != "man_phone" else 70), r)
        for f, who in ((.22, "woman_walk"), (.55, "man_walk"), (.8, "woman_scarf")): x, y = q.at(lo + (hi - lo) * f, -up * (w + STRIP + 1.3)); s.person(who, x, y, q.head(lo + (hi - lo) * f) + (180 if who == "man_walk" else 0), r, t=1)      # the other side of the street
        for i, b in enumerate(s.tables[:3]):
            for c, who in zip(b["chairs"][:2 if i != 1 else 1], (("man_cafe_cup", "woman_cafe_talk") if i != 1 else ("man_laptop",))): s.person(who, c[0], c[1], c[2] + 90, r, seated=True)
        if T.park is not None: c = T.park_place; s.person("woman_scarf", c[0] - .4, c[1] + .5, 200, r); s.person("man_stand", c[0] + .7, c[1] - .2, 30, r)

    # ------------------------------------------------------------------ files
    DOC = dict(plaza_trees="Trees of the plot and of the park beside it.", plaza_plants="Beds and hedges of the plot, shrubs of the park.", plaza_furniture="Benches, bins, stands for bicycles, tables of the cafe.", plaza_lights="Low lights along the way to the door.", site_trees="Trees of the streets and of the neighbours.",
               site_street="Street lamps, drains, signs.", site_parked="Parked cars and bicycles.", site_scrub="Shrubs in the gardens of the neighbours.", people="People outside.")

    def save(s):
        for k, doc in s.DOC.items():
            if k != "people" or s.L[k]: write_list(k, doc, s.L[k], **({"cast": True} if k == "people" else {}))
        return {k: len(s.L[k]) for k in s.DOC}
