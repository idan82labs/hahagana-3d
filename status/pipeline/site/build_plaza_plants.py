"""Planting, café furniture and lights of the plaza -> data/instances/plaza_{plants,trees,furniture,lights}.json

    python3 status/pipeline/site/build_plaza_plants.py [--plan picture.png]

File: { schema, asset: null, items: [{ id: path or furniture id, p: [x, y], z, rot, s }] } - frame B, absolute heights; input of instancer.add().
Look: brochure p13 (purple drifts, broad leaves, silver, ivy over the wall), p9 and p3 (orange, white and pink further along Bar-Yehuda), p10 (rear lawn).
Every drift is given by its place in its own bed: s = metres along the bed, t = 0 at the sidewalk … 1 at the plaza.
"""
import sys

from shapely import prepare

from build_plaza_lib import *                                                  # noqa: F401,F403
from build_plaza_lib import _site_edge

RNG = np.random.default_rng(20); ZP = surf("plaza")["dz"]; STREET = "assets/street/plaza_"
ITEMS = {k: [] for k in ("plants", "trees", "furniture", "lights")}
PL = {k: v for f in sorted((ROOT / "data/plants.d").glob("*.json")) for k, v in json.loads(f.read_text()).items() if isinstance(v, dict) and "glb" in v}


def size(i): return PL[i]["size"] if i in PL else (1, 1, 1)


def put(kind, i, x, y, z, rot=0.0, s=1.0):
    i = PL[i]["glb"] if i in PL else i; i = i if i.startswith("assets/") or i.endswith(".glb") is False else "assets/plants/" + Path(i).name
    ITEMS[kind].append({"id": i, "p": [round(float(x), 3), round(float(y), 3)], "z": round(float(z), 3), "rot": round(float(rot) % 360, 1), "s": round(float(s), 3)})


# ------------------------------------------------------------------ planting engine
class Bed:
    """an area that is filled with plants; crowns may overlap, but no plant stands inside another"""
    def __init__(self, area, z, keep=()):                                      # keep = [(polygon, highest plant allowed there)]
        self.area, self.z, self.keep, self.G = area, z, list(keep), {}; self.rim = area.boundary; prepare(area); prepare(self.rim)

    def near(self, x, y): i, j = int(x // 1.6), int(y // 1.6); return [q for a in (-1, 0, 1) for b in (-1, 0, 1) for q in self.G.get((i + a, j + b), ())]

    def ok(self, x, y, r, k, h):
        q = Point(x, y)
        if any((x - a) ** 2 + (y - b) ** 2 < (k * (r + c)) ** 2 for a, b, c in self.near(x, y)) or not self.area.contains(q) or self.rim.distance(q) < min(.34 * r, .30): return False
        return not any(h > hm and g.distance(q) < r * .75 for g, hm in self.keep)

    def plant(self, i, x, y, s, k=.6, force=False):
        w, d, h = size(i); r = (w + d) / 4 * s
        if not (self.area.contains(Point(x, y)) if force else self.ok(x, y, r, k, h * s)): return False
        self.G.setdefault((int(x // 1.6), int(y // 1.6)), []).append((x, y, r)); put("plants", i, x, y, float(self.z(np.array([x]), np.array([y]))[0]) - .02 * s, RNG.uniform(0, 360), s); return True

    def drift(self, at, theme, c, rad, n, k=.60, tries=30):
        """n plants of one theme in an ellipse round c, dense in the middle; at(u, v) -> plan point"""
        done = 0
        for _ in range(n * tries):
            if done >= n: break
            a, q = RNG.uniform(0, 2 * math.pi), math.sqrt(RNG.uniform()) * RNG.uniform(.85, 1.1); i, lo, hi = pick(theme); done += self.plant(i, *at(c[0] + rad[0] * q * math.cos(a), c[1] + rad[1] * q * math.sin(a)), RNG.uniform(lo, hi) * (1.06 - .16 * q), k)
        return done

    def fill(self, choose, k, h, rim=99):
        """goes over the area (or its outer `rim` metres) on a jittered grid and closes the gaps; choose(x, y) -> theme"""
        x0, y0, x1, y1 = self.area.bounds; P = [(x, y) for x in np.arange(x0, x1, h) for y in np.arange(y0, y1, h) if rim > 9 or self.rim.distance(Point(x, y)) < rim]; RNG.shuffle(P)
        for x, y in P: x, y = x + RNG.uniform(-.4, .4) * h, y + RNG.uniform(-.4, .4) * h; i, lo, hi = pick(choose(x, y)); self.plant(i, x, y, RNG.uniform(lo, hi), k)

    def close(self):
        """ground cover wherever soil would still be seen"""
        self.fill(lambda x, y: "cover", .50, .45); self.fill(lambda x, y: "cover_small", .48, .36, 1.1)


THEMES = {                                                                     # (plant, share, smallest, largest)
    "purple": [("salvia_a", .5, 1.0, 1.35), ("lavender_a", .5, 1.0, 1.35)], "purple_big": [("lavender_a", .55, 1.35, 1.65), ("salvia_a", .45, 1.2, 1.4)], "violet": [("lavender_b", .7, 1.1, 1.6), ("agapanthus_a", .3, .8, 1.0)],
    "warm": [("shrub_orange_a", .72, .9, 1.3), ("shrub_yellow_a", .28, .8, 1.1)], "gold": [("shrub_gold_a", .6, .8, 1.15), ("shrub_yellow_a", .4, .8, 1.1)], "pink": [("shrub_pink_a", .8, 1.0, 1.45), ("bougainvillea_a", .2, .6, .8)], "white": [("shrub_white_a", .8, .75, 1.1), ("silver_shrub_a", .2, .8, 1.0)],
    "green": [("shrub_round_a", .7, .95, 1.3), ("scrub_a", .3, .9, 1.2)], "grass": [("pennisetum_a", .65, 1.0, 1.35), ("pennisetum_b", .35, .9, 1.15)], "leaf": [("broadleaf_a", 1, 1.0, 1.35)], "silver": [("silver_shrub_a", 1, .95, 1.35)], "blue": [("fescue_blue_a", 1, 1.4, 1.95)], "flax": [("phormium_a", 1, 1.0, 1.35)],
    "low": [("fescue_blue_a", .22, .9, 1.3), ("groundcover_a", .34, .75, 1.05), ("lavender_b", .16, .8, 1.1), ("broadleaf_a", .16, .55, .8), ("rosemary_a", .12, .55, .75)], "low_warm": [("shrub_orange_a", .3, .55, .75), ("groundcover_a", .4, .75, 1.05), ("shrub_yellow_a", .15, .5, .7), ("fescue_blue_a", .15, .9, 1.2)],
    "low_white": [("shrub_white_a", .25, .4, .55), ("groundcover_a", .45, .75, 1.05), ("lavender_b", .15, .8, 1.0), ("fescue_blue_a", .15, .9, 1.2)], "cover": [("groundcover_a", 1, .7, 1.05)], "cover_small": [("groundcover_a", .6, .42, .6), ("fescue_blue_a", .2, .6, .8), ("lavender_b", .2, .5, .65)],
}


def pick(theme):
    """plant, smallest and largest scale"""
    T = THEMES[theme]; u = RNG.uniform() * sum(q[1] for q in T)
    for i, w, lo, hi in T:
        u -= w
        if u <= 0: break
    return i, lo, hi
def patches(names, scale, seed): return lambda x, y: names[int(vnoise(x / scale + seed, y / scale, seed) * (len(names) - 1e-3))]


# ------------------------------------------------------------------ beds along Bar-Yehuda
def bed_axis(sid):
    """(line along the sidewalk edge, west -> east with the bed on its left; depth of the bed at s)"""
    r = _site_edge.runs(sid); pts = [p for q in r for p in q]
    if sid == "bed_front_e": pts = pts[:min(range(len(pts)), key=lambda i: pts[i][1]) + 1]                      # only the sidewalk part, not the border to the neighbour's yard
    else: pts = max(r, key=lambda q: LineString(q).length)
    e, g = Line(pts), poly(sid)
    def depth(s): s = min(max(s, .05), e.L - .05); q = g.intersection(LineString([e.at(s, .02), e.at(s, 14)])); return 0.0 if q.is_empty else q.length
    return e, depth


def sign_keep():
    """nothing grows through the slab sign, and only low plants stand in front of it"""
    a = anchor("slab_sign_junction")
    if not a: return []
    (x, y), (w, d) = a["p"], a["size"]; return [(box(x - w / 2 - .12, y - d / 2 - .12, x + w / 2 + .12, y + d / 2 + .12), -1), (box(x - w / 2 - .1, y - d / 2 - 1.6, x + w / 2 + .1, y - d / 2), .62)]


def bed_west():
    sid = "bed_front_w"
    if not surf(sid): return
    e, dep = bed_axis(sid); B = Bed(poly(sid).buffer(-.10), lambda x, y: soil_z(sid, x, y), sign_keep()); A = lambda u, v: tuple(e.at(min(max(u, 0), e.L), v))
    # specimens: first what the entrance picture shows beside the steps (p13), then the domes of the older renders
    for i, s, t, sc in (("shrub_round_a", .95, .88, .92), ("shrub_round_a", 2.1, .93, .85), ("lavender_a", 1.05, .42, 1.42), ("salvia_a", 1.75, .60, 1.25), ("broadleaf_a", 1.25, .13, 1.15), ("broadleaf_a", .55, .22, .9),
                        ("shrub_round_a", 7.1, .80, 1.78), ("scrub_a", 8.7, .72, 1.6), ("shrub_round_a", 10.0, .84, 1.6), ("shrub_white_a", 8.1, .42, 1.25),
                        ("shrub_round_a", 21.2, .80, 1.62), ("scrub_a", 22.8, .70, 1.45), ("shrub_round_a", 15.2, .86, 1.25), ("shrub_round_a", 27.6, .82, 1.4), ("scrub_a", 28.9, .7, 1.25)): B.plant(i, *A(s, t * dep(s)), sc, force=True)
    for th, s, t, rs, rt, n in (("warm", 3.5, .13, 1.2, .5, 6), ("silver", 5.3, .22, .75, .7, 3), ("purple_big", 5.4, .56, 1.1, .95, 5), ("grass", 4.3, .74, .8, .8, 3), ("grass", 6.7, .38, .8, .7, 3), ("leaf", 6.0, .14, 1.0, .5, 4), ("warm", 2.4, .30, .7, .5, 3), ("purple", 9.8, .34, 1.4, .95, 6),
                                ("warm", 8.3, .12, 1.6, .55, 7), ("white", 12.0, .50, 1.1, .95, 4), ("warm", 12.9, .17, 1.9, .75, 9), ("green", 12.3, .85, 1.0, .7, 3), ("grass", 13.8, .62, .9, .8, 3), ("purple", 16.2, .45, 1.6, 1.1, 8), ("gold", 16.6, .14, 1.4, .55, 6), ("silver", 18.3, .30, .8, .7, 3), ("pink", 19.3, .55, 1.2, 1.1, 6), ("green", 17.8, .84, .9, .55, 3),
                                ("warm", 20.6, .16, 1.9, .7, 9), ("purple", 23.9, .40, 1.5, 1.1, 7), ("white", 25.7, .62, 1.0, .95, 4), ("violet", 25.4, .15, 1.5, .55, 9), ("leaf", 23.2, .12, .8, .4, 3), ("warm", 28.2, .24, 1.8, .8, 9), ("grass", 26.6, .42, .7, .7, 3), ("purple", 30.4, .45, 1.2, .95, 6), ("green", 31.0, .8, .8, .55, 2), ("violet", 31.7, .2, .8, .55, 6)):
        B.drift(A, th, (s, t * dep(s)), (rs, rt), n)
    B.fill(patches(("low_warm", "low", "low_white"), 2.6, 21), .56, .5); B.close()


def bed_east():
    sid = "bed_front_e"
    if not surf(sid): return
    e, dep = bed_axis(sid); B = Bed(poly(sid).buffer(-.10), lambda x, y: soil_z(sid, x, y)); A = lambda u, v: tuple(e.at(min(max(u, 0), e.L), v)); s, k = 2.4, 0
    while s < e.L - 1:                                                         # a loose ridge of large shrubs, drifts of colour in front of and behind it
        d = dep(s); i = ("shrub_round_a", "shrub_round_a", "scrub_a", "shrub_round_a", "shrub_white_a")[k % 5]; sc = RNG.uniform(1.45, 1.95) if k % 3 else RNG.uniform(1.15, 1.4)
        B.plant(i, *A(s, (.56 + .10 * math.sin(k * 2.1) if d > 4 else .7) * d), min(sc, 1.45) if i == "shrub_white_a" else sc, k=.5); s += (1.75, 2.0, 3.6, 1.7, 2.3, 4.2, 1.9)[k % 7] * RNG.uniform(.9, 1.1); k += 1
    front, mid, back = ("violet", "warm", "leaf", "gold", "violet", "pink", "warm", "blue"), ("purple", "warm", "grass", "white", "purple", "pink", "silver", "purple_big"), ("grass", "purple", "green", "warm", "violet", "silver", "green", "pink"); s, k = .9, 0
    while s < e.L - .5:
        d = max(.5, dep(s)); n = 1 if d > 4 else 0; B.drift(A, front[k % 8], (s, .10 * d + .1), (1.7, .55), 9); B.drift(A, mid[(k * 3 + 1) % 8], (s + 1.3, .33 * d), (1.7, .16 * d), 4 + 4 * n); B.drift(A, back[(k * 5 + 2) % 8], (s + .5, .82 * d), (1.6, .13 * d), 4 + 3 * n); s += 3.05; k += 1
    B.fill(patches(("low_warm", "low", "low_white", "low"), 3.0, 22), .57, .55); B.close()


# ------------------------------------------------------------------ planting on the NW wall, corner planter
def hang(i, L, s, zt, sc):
    """trailing plant on the edge of a wall: origin on the outer top edge, +y of the plant points outwards"""
    p, t = L.at(s, .012), L.dir(s); put("plants", i, p[0], p[1], zt + .01, math.degrees(math.atan2(-t[0], t[1])) - 90 + RNG.uniform(-5, 5), sc)


def bed_wall():
    sid, w = "bed_hedge_nw", wall("wall_nw")
    if not (surf(sid) and w): return
    L = Line(w["path"]); tw, zt = w["w"] + .04, w["z_top"]; area = poly(sid)
    for q in (w, wall("cheek_a")): area = max(polys(area.difference(LineString(q["path"]).buffer(tw + .02))), key=lambda g: g.area) if q else area
    B = Bed(area.buffer(-.03), lambda x, y: soil_z(sid, x, y)); W = lambda s, d: tuple(L.at(L.L - s, d))         # s = metres from the steps northwards
    # p13 from right to left: leaves over the corner, white flowers, purple mounds, blue grass, flax, a taller shrub
    for i, s, d, sc in (("broadleaf_a", .75, .62, .92), ("broadleaf_a", 1.65, .55, .8), ("lavender_b", 2.35, .85, 1.15), ("shrub_white_a", 2.75, .5, .55), ("lavender_b", 3.35, .62, 1.45), ("salvia_a", 4.15, .85, 1.02), ("shrub_white_a", 4.6, .45, .5), ("salvia_a", 5.15, .72, 1.12), ("fescue_blue_a", 5.95, .50, 1.85),
                        ("lavender_a", 6.65, .82, 1.5), ("salvia_a", 7.75, .62, 1.3), ("lavender_a", 8.75, .78, 1.45), ("shrub_white_a", 9.35, .45, .55), ("phormium_a", 10.35, .62, 1.42), ("silver_shrub_a", 11.45, .55, 1.0), ("scrub_a", 12.8, .72, 1.75), ("pennisetum_a", 14.2, .62, 1.05)): B.plant(i, *W(s, d), sc, force=True)
    seq = ("purple", "low", "warm", "green", "white", "purple", "grass", "pink", "green", "blue", "purple", "gold", "green", "white", "flax", "purple", "green", "pink"); s, k = 15.2, 0
    while s < L.L - .8: B.drift(lambda u, v: W(min(u, L.L - .2), v), seq[k % len(seq)], (s, tw + .42), (.95, .30), 3, k=.52); s += 1.62; k += 1
    B.fill(patches(("low", "low_white", "low", "low_warm"), 2.4, 23), .50, .34); B.fill(lambda x, y: "cover", .42, .34); s = .35
    while s < L.L - .6:                                                        # trailing plants over the wall in groups of different length, bare concrete between them
        near = s < 11; n = float(vnoise(s / (1.9 if near else 2.3), .5, 31)); m = float(vnoise(s / 1.7, 2.5, 33)); grey = 3.1 < s < 5.0 or (not near and m > .62)
        if n > (.36 if near else .50): hang("dichondra_trail_a" if grey else "ivy_trail_a", L, L.L - s, zt, (.40 + .72 * min(1, (n - .3) / .55) * (.75 + .5 * m)) * RNG.uniform(.85, 1.15))
        s += RNG.uniform(.55, .85) if near else RNG.uniform(.7, 1.1)


def corner_planter():
    w = wall("planter_corner")
    if not w: return
    ring = ccw(w["path"]); L = Line(ring, closed=True); f = min(range(4), key=lambda i: (L.R[i] + L.R[i + 1])[1]); a, b = L.R[f], L.R[f + 1]; u = (b - a) / np.linalg.norm(b - a); n = np.array([-u[1], u[0]]); P = lambda x, y: tuple((a + b) / 2 + u * x + n * y)
    B = Bed(Polygon(ring).buffer(-w["w"] - .02), lambda x, y: soil_z("planter_corner", x, y))                    # x = along the front, y = from the sidewalk inwards
    for i, x, y, s in (("salvia_a", .04, 1.55, 1.05), ("lavender_a", -.05, 2.25, .92), ("salvia_a", .02, .95, .85), ("shrub_white_a", -.22, .42, .55), ("shrub_white_a", .30, .50, .5), ("broadleaf_a", .32, 1.15, .6), ("broadleaf_a", -.34, 1.30, .6), ("groundcover_a", 0, .55, .75), ("groundcover_a", -.1, 1.9, .8), ("lavender_b", .22, 2.75, .8), ("groundcover_a", .1, 2.6, .7)): B.plant(i, *P(x, y), s, force=True)
    for i, k, q, s in (("ivy_trail_a", f, .34, .85), ("dichondra_trail_a", f, .74, .62), ("ivy_trail_a", (f + 1) % 4, .16, .62), ("ivy_trail_a", (f + 3) % 4, .86, .66), ("ivy_trail_a", (f + 3) % 4, .55, .55)): hang(i, L, float(L.s[k] + L.l[k] * q), w["z_top"], s)


# ------------------------------------------------------------------ rear lawn
def rear_lawn():
    if not surf("plot_lawn"): return
    g = lawn_area(); b = Line(wall("balustrade_plaza")["path"]); B = Bed(max(polys(g.buffer(-.35)), key=lambda q: q.area), lawn_z); at = lambda u, v: tuple(b.at(min(max(u, 0), b.L), -v)); c0, c1 = float(b.s[1]), float(b.s[2])     # v = metres down the slope from the balustrade
    groups = [("green", "grass", "purple", "green"), ("grass", "gold", "green"), ("purple", "silver", "green", "grass"), ("green", "green", "gold"), ("grass", "leaf", "green", "violet"), ("silver", "green", "grass")]; s, k = c1 + 2.2, 0
    while s < b.L - 1.5:                                                       # groups of 8 to 12 plants, closest together near the balustrade
        v = (2.6, 5.2, 3.4, 7.6, 2.8, 5.8)[k % 6]; v = v if g.buffer(-1).contains(Point(at(s, v))) else 2.3
        for j, th in enumerate(groups[k % 6]): a = j * 2.2 + k; B.drift(at, th, (s + 1.5 * math.cos(a), v + .95 * math.sin(a)), (1.15, .8), 3)
        s += (3.4, 2.9, 4.3, 3.1)[k % 4]; k += 1
    s = c1 + 3
    while s < b.L - 2:                                                         # single round shrubs lower down the slope
        p = at(s, RNG.uniform(7, 13)); s += RNG.uniform(1.6, 3.4)
        if g.buffer(-1.2).contains(Point(p)): B.plant("shrub_round_a", *p, RNG.uniform(.6, 1.05), k=.8)
    s = c0 + 1.2
    while s < c1 - 1: w = min(3.0, LineString([b.at(s), b.at(s, -9)]).intersection(g).length); B.drift(at, ("green", "purple", "grass", "white")[int(s) % 4], (s, w - .95), (1.0, .45), 3); s += 1.75                 # strip beside the SE façade, along the neighbour's fence
    c = ramp()
    if c:                                                                      # shrubs hide the walls of the car-park ramp
        L = c["axis"]; w = c["w"][1] + c["wall"]; s, k = c["start"] + 1.8, 0
        while s < c["portal"] + 1.6: B.drift(lambda u, v: tuple(L.at(u, -v)), ("green", "purple", "grass", "green", "white", "purple", "green", "silver")[k % 8], (s, w + 1.35), (1.1, .75), 4); s += 1.7; k += 1


# ------------------------------------------------------------------ café terraces, pots, parasols
FREE = poly("plaza").difference(unary_union(doors())); R_OF = (("chair", .22), ("table_wood", .42), ("table", .40), ("parasol", .32), ("tree", .22), ("pot", .18), ("bench", .30), ("", .20)); LOST = []


def stand(i, x, y, rot=0.0, s=1.0):
    """puts a piece on the paving; False if there is no room for it or if it would stand in front of a door"""
    if not FREE.contains(Point(x, y).buffer(next(r for k, r in R_OF if k in i))): LOST.append((Path(i).stem, round(float(x), 1), round(float(y), 1))); return False
    put("furniture", i, x, y, ZP, rot, s); return True


def seats(x, y, rot, places, wob=9, chair="cafe_chair"):
    """chairs round a table: places = [(direction seen from the table, distance)…]; chairs look at the table, some are pulled out"""
    for a, d in places: a = math.radians(rot + a + RNG.uniform(-5, 5)); d += RNG.uniform(-.03, .09) + (RNG.uniform(.08, .28) if RNG.uniform() < .22 else 0); stand(chair, x + d * math.cos(a), y + d * math.sin(a), math.degrees(a) + 90 + RNG.uniform(-wob, wob))


def table(i, x, y, rot, places, wob=9, chair="cafe_chair"):
    """a table with its chairs; moves up to 0.8 m if the drawn place is taken by a door"""
    for a, b in ((0, 0), (-.35, 0), (0, .4), (0, -.4), (-.35, .4), (-.35, -.4), (-.7, 0), (.4, 0), (0, .8), (0, -.8)):
        if FREE.contains(Point(x + a, y + b).buffer(.95 if (a, b) != (0, 0) else .6)) and stand(i, x + a, y + b, rot):
            q = RNG.uniform()
            if q < .78: put("furniture", STREET + ("set_a.glb" if q < .45 else "set_b.glb"), x + a, y + b, ZP + (.751 if "round" in i else .741), rot + RNG.choice([0, 90, 180, 270]) + RNG.uniform(-15, 15))
            return seats(x + a, y + b, rot, places, wob, chair)
    LOST.append((Path(i).stem, round(float(x), 1), round(float(y), 1)))


def kerb_y(x):
    """y of the kerb between plaza and front bed"""
    q = [LineString(c["path"]).intersection(LineString([(x, -30), (x, 0)])) for c in (curb("k_plaza_bed_w"), curb("k_plaza_bed_e")) if c]; q = [g.y for g in q if g.geom_type == "Point"]; return max(q) if q else -4.3


POT_PLANTS = [("pennisetum_a", .42), ("salvia_a", .45), ("phormium_a", .5), ("shrub_pink_a", .55), ("lavender_b", .72)]
def tall_pot(x, y):
    r = RNG.uniform(0, 360)
    if stand(STREET + "pot_tall.glb", x, y, r): i, s = POT_PLANTS[len(ITEMS["furniture"]) % 5]; put("plants", i, x, y, ZP + .85, r, s); put("plants", "groundcover_a", x, y, ZP + .86, r + 90, .30)


def moved(x, y, edge): return Fit.nw((x, y)) if x < edge else (x, y)            # outer things move in with the wall, things at the façade stay


def terrace_nw():
    c = PZ["cafe_terrace_nw"]; wood = STREET + "chair_wood.glb"
    for k, (x, y) in enumerate(c["tables"]["centres"]):                       # outer row 0.9 m further in, because the wall moved
        x += .9 if x < -4.6 else 0; rot = RNG.uniform(-8, 8)
        if k in (5, 7): table("cafe_table_wood", x, y, 90 + rot, [(68, .78), (112, .78), (-68, .78), (-112, .78)] if k == 7 else [(90, .72), (-90, .72)])
        else: table(STREET + "table_round.glb", x, y, rot, [(d + (35 if k < 2 else 0), .84) for d in (0, 90, 180, 270)] if k % 3 else [(20, .82), (200, .82), (110, .84)], 14, wood)
    for q in c["potted_trees"]["xy"]:
        x, y = moved(*q, -5.5); r = RNG.uniform(0, 360)
        if stand(STREET + "pot_tree.glb", x, y, r): put("plants", "topiary_ball_a", x, y, ZP + .86, r, .66)
    for q in c["flower_boxes"]["tall_pots"]["xy"]: tall_pot(*moved(*q, -5))
    # wooden flower boxes: along the kerb of the wall planting and as a border on the north side
    mix = ("shrub_pink_a", "shrub_orange_a", "lavender_b", "shrub_white_a", "shrub_yellow_a", "salvia_a"); f = c["flower_boxes"]; n = [0]; h = curb("k_plaza_hedge")
    def one(x, y, rot):
        a = math.radians(rot)
        if stand(STREET + "box.glb", x, y, rot):
            for o in (-.15, .15): i = mix[(n[0] * 5 + 2) % 6]; n[0] += 1; put("plants", i, x + o * math.cos(a), y + o * math.sin(a), ZP + .30, RNG.uniform(0, 360), RNG.uniform(.44, .55) / size(i)[0])
    if h:
        k = Line(h["path"]); a, b = sorted(k.project(Fit.nw(f["row_west"]["line"][i]))[0] for i in (0, -1)); side = .36 if poly("plaza").contains(Point(k.at((a + b) / 2, .36))) else -.36; s = a
        while s < b:
            for j in range(3): p, t = k.at(s + j * .70, side), k.dir(s + j * .70); one(p[0], p[1], math.degrees(math.atan2(t[1], t[0])) + RNG.uniform(-1.5, 1.5))
            s += 3.35
    (x0, y0), (x1, _) = f["row_north"]["line"]; x0 = Fit.nw((x0, y0))[0] + .3; m = f["row_north"]["boxes"]
    for j in range(m): one(lerp(x0, x1, j / (m - 1)), y0 + .35, RNG.uniform(-2, 2))


def terrace_north():
    n = PZ["terrace_north_corner"]
    for q in n["parasols"]["xy"]: stand(STREET + "parasol_ring.glb", *moved(*q, -3), 22.5)
    for q in n["tables"]["centres"]: table("cafe_table_sq", *moved(*q, -3), RNG.uniform(5, 45), [(d, .70) for d in (0, 90, 180, 270)][:RNG.integers(3, 5)], 12)
    for q in n["planters"]["xy"]: tall_pot(*Fit.nw(q))


def terraces_front():
    """barley-bree: white parasols over wooden tables across the façade; biscuit: coral parasols beside small tables.  The rows stand at the bed, so that the way in front of the shops stays free"""
    b, q = PZ["terrace_barley_bree"], PZ["terrace_biscuit"]
    for x, _, _ in b["parasols"]["tips"]: y = kerb_y(x) + .98; stand("parasol_white", x, y, 11); table("cafe_table_wood", x, y, 90 + RNG.uniform(-4, 4), [(62, .80), (118, .80), (-62, .80), (-118, .80)])
    x = b["plant"]["xy"][0] - .1; tall_pot(x, kerb_y(x) + .7)
    for (x, _), (px, _, _) in zip(q["tables"]["centres"], q["parasols"]["tips"]): y = kerb_y(x) + .95; table("cafe_table_sq", x, y, RNG.uniform(-8, 8), [(0, .70), (180, .70), (-90, .66)] if int(x) % 2 else [(0, .70), (180, .70)]); stand("parasol_coral", x + (.55 if px > x else -.55), y + .55, 10)


def terrace_rear():
    (x0, y0), (x1, y1) = PZ["terrace_rear_corner"]["parasols"]["xy"]
    for k, (x, y) in enumerate([(x0, y0), (x1, y1), ((x0 + x1) / 2 + .6, (y0 + y1) / 2 + 3.0)]):
        if stand(STREET + "parasol_dark.glb", x, y, 8 + 20 * k): table("cafe_table_wood", x + .1, y - .75, 5 + 9 * k, [(65, .8), (115, .8), (-65, .8), (-115, .8)])
    for x, y in ((x0 + 3.1, y0 - 1.2), (x1 - 2.6, y1 + 1.6)): table("cafe_table_sq", x, y, 12, [(0, .7), (180, .7)])


def street_items():
    """benches at the front beds, bike stands and bins; places between the shop doors, chosen here (not in the pictures)"""
    w, e = curb("k_plaza_bed_w"), curb("k_plaza_bed_e")
    for c, ks in ((w, (.16, .52, .80)), (e, (.38,))):
        if not c: continue
        L = Line(c["path"])
        for k in ks: x = L.at(L.L * k)[0]; stand(STREET + "bench.glb", x, kerb_y(x) + .52, 0)
    if w: x = Line(w["path"]).at(Line(w["path"]).L * .52)[0] + 1.6; stand(STREET + "bin.glb", x, kerb_y(x) + .45, 0)
    h = curb("k_plaza_hedge"); (_, y) = PH["doors"]["NW_revolving_door"]["centre"]
    if h:                                                                      # five stands north of the revolving door, square to the wall planting
        L = Line(h["path"]); side = 1 if poly("plaza").contains(Point(L.at(L.project((-8, y))[0], .4))) else -1; s0 = L.project((-8, y + 1.2))[0]; d = 1 if L.at(s0 + 1)[1] > L.at(s0)[1] else -1
        for j in range(5): s = s0 + d * j * .85; p, t = L.at(s, side * .62), L.dir(s); stand(STREET + "hoop.glb", p[0], p[1], math.degrees(math.atan2(t[1], t[0])) + 90)
        s = s0 - d * 1.1; p = L.at(s, side * .42); stand(STREET + "bin.glb", p[0], p[1], math.degrees(math.atan2(L.dir(s)[1], L.dir(s)[0])))
    if surf("plot_lawn"):                                                      # two concrete seats on the rear lawn beside the sidewalk (one is in p10)
        r = max(_site_edge.runs("plot_lawn"), key=lambda q: max(v[1] for v in q)); L = Line([q for q in r if q[1] > 36]); lo = lawn_area().buffer(-.5)
        for x in (18.0, 38.0): s = min(np.arange(0, L.L, .5), key=lambda s: abs(L.at(s)[0] - x)); p, t = L.at(s, .85), L.dir(s); (put("furniture", STREET + "block.glb", p[0], p[1], float(lawn_z(p[:1], p[1:])[0]) - .01, math.degrees(math.atan2(t[1], t[0]))) if lo.contains(Point(p)) else None)


# ------------------------------------------------------------------ trees
def tree(sp, x, y, z, h, n=0):
    """one of the tree team's assets of this species, scaled to the wanted height"""
    c = next((c for q in sp.split("|") if (c := sorted(k for k in PL if k.startswith(q)))), None)
    if not c: note(f"no tree {sp} in data/plants.d yet"); return
    put("trees", c[n % len(c)], x, y, z, RNG.uniform(0, 360), h / size(c[n % len(c)])[2])


def trees():
    lz = lambda x, y: float(lawn_z(np.array([x]), np.array([y]))[0]); t = PZ["trees"]; g = poly("plaza")
    for q in t["cypresses"]: x, y = q["xy"]; tree("cypress", x, max(y - .9, kerb_y(x) + 1.1), ZP, q["h"], int(x))
    for (x, y), h in zip(t["palms"]["xy"], t["palms"]["h"]): tree("date_palm", x, y, ZP if g.contains(Point(x, y)) else lz(x, y), h, int(y))
    if surf("plot_lawn"):                                                      # row beside the SE façade (p9, p24); small crowns, the strip is only 3 to 5 m wide
        b = Line(wall("balustrade_plaza")["path"]); s, k = float(b.s[1]) + 2.6, 0
        while s < b.s[2] - 5: x, y = b.at(s, -1.7); tree(("olive", "ficus", "olive")[k % 3], x, y, lz(x, y), (3.9, 4.5, 4.3)[k % 3], k); s += (7.4, 6.4, 8.0)[k % 3]; k += 1
    w, sid = wall("wall_nw"), "bed_hedge_nw"
    if w and surf(sid):                                                        # two young trees on the wall planting (p13 left, p24)
        L = Line(w["path"])
        for s, h in ((13.4, 3.5), (18.6, 3.1)): x, y = L.at(L.L - s, w["w"] + .55); tree("ficus", x, y, float(soil_z(sid, np.array([x]), np.array([y]))[0]), h)
    if surf("bed_front_e"):                                                    # broad tree at the SE end (p9), a second one further on
        e, dep = bed_axis("bed_front_e")
        for u, v, h in ((.905, .46, 5.6), (.62, .60, 4.6)): x, y = e.at(e.L * u, v * dep(e.L * u)); tree("jacaranda|ficus", x, y, float(soil_z("bed_front_e", np.array([x]), np.array([y]))[0]), h, 1)


# ------------------------------------------------------------------ lights
def lights():
    for x, y in PZ["lamps"]["globe_lanterns"]["xy"]:                           # lanterns stand on the sidewalk side of walls and beds
        x, y = Fit.corner((x, y)) if y < -2 and x < 3 else moved(x, y, 0); e = _site_edge.L; s, d = e.project((x, y)); x, y = e.at(s, -.35) if d > -.35 else (x, y); t = e.dir(s)
        put("lights", STREET + "lantern.glb", x, y, _site_edge.z_out(x, y), math.degrees(math.atan2(t[1], t[0])) + RNG.uniform(-3, 3))
    w = wall("wall_nw"); soil = lambda sid, x, y: float(soil_z(sid, np.array([x]), np.array([y]))[0])
    if w and surf("bed_hedge_nw"):
        L = Line(w["path"]); s = .9
        while s < L.L - .5: x, y = L.at(L.L - s, w["w"] + .16); put("lights", STREET + "spot.glb", x, y, soil("bed_hedge_nw", x, y), 0); s += PZ["hedge"]["garden_lights"]["spacing"]
    for sid, step in (("bed_front_w", 4.6), ("bed_front_e", 5.2)):             # bollards in the beds: by the sidewalk and, offset, by the plaza
        if not surf(sid): continue
        e, dep = bed_axis(sid); s = 1.0; g = poly(sid).buffer(-.12)
        while s < e.L - 1:
            for u, d, face in ((s, .30, 180), (s + step / 2, dep(s + step / 2) - .30, 0)):
                x, y = e.at(min(u, e.L - .1), d); t = e.dir(min(u, e.L - .1))
                if u < e.L - .5 and g.contains(Point(x, y)): put("lights", "bollard_light", x, y, soil(sid, x, y), math.degrees(math.atan2(t[1], t[0])) + face)
            s += step
    U = []; a = anchor("slab_sign_junction")                                   # uplights: at the sign, under the largest shrubs, under the trees
    if a: (x, y), (q, d) = a["p"], a["size"]; U += [(x - q * .28, y - d / 2 - .45), (x + q * .28, y - d / 2 - .45)]
    U += [(i["p"][0] + .1, i["p"][1] - size("shrub_round_a")[0] * i["s"] / 2 - .06) for i in ITEMS["plants"] if i["p"][1] < -4 and i["s"] > 1.5 and ("shrub_round" in i["id"] or "scrub" in i["id"])]
    for x, y in U:
        for sid in ("bed_front_w", "bed_front_e"):
            if surf(sid) and poly(sid).buffer(-.2).contains(Point(x, y)): put("lights", STREET + "uplight.glb", x, y, soil(sid, x, y) + .012)
    for i in ITEMS["trees"]:
        for k in range(2 if "palm" in i["id"] else 1): q = 2.4 + k * 2.6; put("lights", STREET + "uplight.glb", i["p"][0] + .62 * math.cos(q), i["p"][1] + .62 * math.sin(q), i["z"] + .012)


# ------------------------------------------------------------------ check plan
def plan(out):
    import matplotlib; matplotlib.use("Agg"); import matplotlib.pyplot as plt
    f, ax = plt.subplots(figsize=(19, 13)); C = dict(paver_plaza="#d9d9d6", mulch="#c9b59f", grass_lawn="#cfe3b4", granite_steps="#bbb", concrete_light="#eee")
    for s in G["surfaces"]:
        for q in polys(make_valid(Polygon(s["poly"], s["holes"])).intersection(box(-14, -18, 84, 58))): ax.fill(*np.array(q.exterior.coords).T, fc=C.get(s["kind"], "#f1e6e0" if "brick" in s["kind"] else "#e6e6ea"), ec="#999", lw=.4, zorder=1)
    ax.fill(*np.array(surf("plaza")["holes"][0]).T, fc="#fff", ec="k", zorder=2)
    tones = dict(lavender="#7a55c7", salvia="#6a3fb0", agap="#5d7be0", orange="#f08a24", yellow="#f2d024", gold="#d8c840", pink="#ec6fa8", bougain="#d0227a", white="#ffffff", silver="#b8c8c0", fescue="#8fb0c0", pennis="#c8b860", groundc="#a8d090", trail="#2f8f4f", palm="#1c6b2a", cypress="#0d4d24")
    for it in ITEMS["plants"] + ITEMS["trees"]: i = Path(it["id"]).stem; ax.add_patch(plt.Circle(it["p"], size(i)[0] / 2 * it["s"], fc=next((c for k, c in tones.items() if k in i), "#3f8f3a"), ec="#333", lw=.2, alpha=.75, zorder=3))
    for it in ITEMS["furniture"]: i = Path(it["id"]).stem; w = next((w for k, w in (("chair", .5), ("table_wood", 1.4), ("table", .8), ("parasol", 2.8)) if k in i), .5); ax.add_patch(plt.Circle(it["p"], w / 2, fc="none" if "parasol" in i else "#555", ec="r" if "parasol" in i else "k", lw=.8, zorder=5))
    for it in ITEMS["lights"]: big = "lantern" in it["id"]; ax.plot(*it["p"], "*" if big else ".", c="#ff7a00", ms=9 if big else 3, zorder=6)
    ax.set_aspect("equal"); ax.set_xlim(-13, 82); ax.set_ylim(-17, 57); f.tight_layout(); f.savefig(out, dpi=95); plt.close(f)


def main():
    if not DESIGNED: note("ground.json holds the squeezed plaza of the old building position: result is a draft")
    for f in (bed_west, bed_east, bed_wall, corner_planter, rear_lawn, terrace_nw, terrace_north, terraces_front, terrace_rear, street_items, trees, lights): n = sum(map(len, ITEMS.values())); f(); print(f"  {f.__name__:15s} {sum(map(len, ITEMS.values())) - n:5d}")
    for k, v in ITEMS.items(): write_json(f"data/instances/plaza_{k}.json", {"schema": "status-instances/1", "frame": "B, z absolute", "asset": None, "items": v}, "items")
    print("  total", sum(map(len, ITEMS.values())), {k: len(v) for k, v in ITEMS.items()})
    if LOST: print("  no room for", LOST)
    if "--plan" in sys.argv: plan(sys.argv[sys.argv.index("--plan") + 1])


if __name__ == "__main__": main()
