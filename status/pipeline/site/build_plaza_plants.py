"""Planting, café furniture and lights of the plaza -> data/instances/plaza_{plants,trees,furniture,lights}.json

    python3 status/pipeline/site/build_plaza_plants.py [--plan picture.png] [--gather]        --gather: keep every place, only bring plants of one kind together

File: { schema, asset: null, items: [{ id: path or furniture id, p: [x, y], z, rot, s }] } - frame B, absolute heights; input of instancer.add().
Look: brochure p13 - lavender and sage in purple, white umbels, silver and green leaves, dark evergreens as a calm background, ivy over the wall edges, no warm colours; low along the terraces (p9), green on the rear lawn (p10).
The beds are a mosaic of irregular drifts: a patch is one species, no species forms a strip longer than 2 m (checked for every single plant), yellow stands only as single plants.
Places in a bed: s = metres along it, t = 0 at the sidewalk … 1 at the plaza.
"""
import sys

from shapely import contains_xy, prepare

from build_plaza_lib import *                                                  # noqa: F401,F403
from build_plaza_lib import _site_edge

SHOTS = json.loads((ROOT / "data/shots.json").read_text()); RNG = np.random.default_rng(20); ZP = surf("plaza")["dz"]; STREET = "assets/street/plaza_"
ITEMS = {k: [] for k in ("plants", "trees", "furniture", "lights")}
PL = {k: v for f in sorted((ROOT / "data/plants.d").glob("*.json")) for k, v in json.loads(f.read_text()).items() if isinstance(v, dict) and "glb" in v}
FIT_OUT = {"bit_generator": "PCG64", "state": {"state": 276090856730830040968345759384688108352, "inc": 72763549156770659863042999813056722643}, "has_uint32": 0, "uinteger": 0}      # furniture, trees and lights have their own random numbers: they stay where they are when the planting changes


def size(i): return PL[i]["size"] if i in PL else (1, 1, 1)


def put(kind, i, x, y, z, rot=0.0, s=1.0):
    i = PL[i]["glb"] if i in PL else i; i = i if i.startswith("assets/") or i.endswith(".glb") is False else "assets/plants/" + Path(i).name
    ITEMS[kind].append({"id": i, "p": [round(float(x), 3), round(float(y), 3)], "z": round(float(z), 3), "rot": round(float(rot) % 360, 1), "s": round(float(s), 3)})


def pavement(x, y):
    """top of the street surface at a point outside the plot"""
    s = next((s for s in G["surfaces"] if s["kind"].startswith(("paver", "asphalt")) and Polygon(s["poly"]).buffer(0).contains(Point(x, y))), None); return float(M.surface_z(s, np.array([x]), np.array([y]))[0]) if s else _site_edge.z_out(x, y)


# ------------------------------------------------------------------ planting engine
class Bed:
    """an area that is filled with plants; crowns may overlap, but no plant stands inside another, none covers a lamp, and no species makes a strip longer than `limit`"""
    def __init__(self, area, z, keep=(), limit=2.0):                           # keep = [(polygon, highest plant allowed there)]
        self.area, self.z, self.keep, self.lamps, self.G, self.S, self.limit, self.sum = area, z, list(keep), lamps(area), {}, {}, limit, {}; self.rim = area.boundary; prepare(area); prepare(self.rim); BEDS.append(self)

    def near(self, x, y): i, j = int(x // 1.6), int(y // 1.6); return [q for a in (-1, 0, 1) for b in (-1, 0, 1) for q in self.G.get((i + a, j + b), ())]

    def ok(self, x, y, r, k, h):
        if any(h > hl and math.dist((x, y), (a, b)) < q + .75 * r for a, b, q, hl in self.lamps): return False
        q = Point(x, y)
        if any((x - a) ** 2 + (y - b) ** 2 < (k * (r + c)) ** 2 for a, b, c in self.near(x, y)) or not self.area.contains(q) or self.rim.distance(q) < min(.34 * r, .30): return False
        return not any(h > hm and g.distance(q) < r * .75 for g, hm in self.keep)

    def strip(self, i, x, y, r):
        """length of the strip that a plant here would make with its own kind (crowns less than 0.3 m apart count as one strip, a little more here because the file is rounded); 0 for a single plant"""
        Q, todo, rest = [(x, y, r)], [(x, y, r)], [q for q in self.S.get(i, ()) if abs(q[0] - x) < 3.4 and abs(q[1] - y) < 3.4]
        while todo: a = todo.pop(); hit = [q for q in rest if math.dist(q[:2], a[:2]) < q[2] + a[2] + .32]; rest = [q for q in rest if q not in hit]; Q += hit; todo += hit
        return 0 if len(Q) == 1 else max(math.dist(a[:2], b[:2]) + a[2] + b[2] for a in Q for b in Q if a is not b)

    def plant(self, i, x, y, s, k=.6, force=False, part="front"):
        w, d, h = size(i); r = (w + d) / 4 * s
        if not (self.area.contains(Point(x, y)) if force else self.ok(x, y, r, k, h * s) and self.strip(i, x, y, r) <= self.limit): return False
        if force and any(hm < 0 and g.distance(Point(x, y)) < .8 * r for g, hm in self.keep): note(f"{i} at ({x:.2f}, {y:.2f}) reaches into something solid")
        self.G.setdefault((int(x // 1.6), int(y // 1.6)), []).append((x, y, r)); self.S.setdefault(i, []).append((x, y, r)); g = (part, GROUP.get(i, "leaf")); self.sum[g] = self.sum.get(g, 0) + math.pi * r * r
        put("plants", i, x, y, float(self.z(np.array([x]), np.array([y]))[0]) - .02 * s, RNG.uniform(0, 360), s); return True

    def drift(self, at, theme, c, rad, n, k=.60, tries=30, part="front"):
        """n plants of one theme in an ellipse round c, dense in the middle; at(u, v) -> plan point"""
        done = 0
        for _ in range(n * tries):
            if done >= n: break
            a, q = RNG.uniform(0, 2 * math.pi), math.sqrt(RNG.uniform()) * RNG.uniform(.85, 1.1); i, lo, hi = pick(theme); done += self.plant(i, *at(c[0] + rad[0] * q * math.cos(a), c[1] + rad[1] * q * math.sin(a)), RNG.uniform(lo, hi) * (1.06 - .16 * q), k, part=part)
        return done

    def patch(self, i, x, y, a, b, ang, s, part="front"):
        """one drift: plants of one species in an ellipse with half axes a, b (crowns included); returns the number planted"""
        D = (size(i)[0] + size(i)[1]) / 2; s = min(s, 2 * a / D); n = 1 if GROUP.get(i) == "yellow" else max(1, round(1.25 * a * b / (D * s / 2) ** 2)); u, v = max(0, a - .42 * D * s), max(0, b - .42 * D * s); c, q = math.cos(ang), math.sin(ang); done = 0
        for j in range(26 * n):
            if done >= n: break
            w, m = RNG.uniform(0, 2 * math.pi), math.sqrt(RNG.uniform()) if j else 0; p, r = u * m * math.cos(w), v * m * math.sin(w); done += self.plant(i, x + p * c - r * q, y + p * q + r * c, s * RNG.uniform(.80, 1.10), .56, part=part)
        return done

    def close(self, least=.15, step=.08):
        """low plants wherever soil would still be seen, the largest gaps first: silver, green, a little purple and white, never one kind for long"""
        from scipy.ndimage import distance_transform_edt, maximum_filter
        x0, y0, x1, y1 = self.area.bounds; X, Y = np.meshgrid(np.arange(x0, x1, step), np.arange(y0, y1, step)); free = contains_xy(self.area, X, Y)
        def crown(x, y, r): a, b = int((x - x0) / step), int((y - y0) / step); m = int(r / step) + 2; q = np.s_[max(0, b - m):b + m + 1, max(0, a - m):a + m + 1]; free[q] &= (X[q] - x) ** 2 + (Y[q] - y) ** 2 > r * r
        for cell in self.G.values():
            for x, y, r in cell: crown(x, y, .84 * r)
        for _ in range(9):
            d = distance_transform_edt(free) * step; top = np.argwhere((d >= least) & (d == maximum_filter(d, size=9))); done = 0
            for b, a in sorted(top.tolist(), key=lambda q: -d[q[0], q[1]]):
                if not free[b, a]: continue
                r = float(d[b, a]) + .10; c = .16                              # c = what is really covered afterwards: a wide gap takes several plants
                for _ in range(5):
                    i, lo, hi = pick("cover"); R = (size(i)[0] + size(i)[1]) / 4; s = min(hi, max(lo, r / R)) * RNG.uniform(.92, 1.08)
                    if self.plant(i, X[b, a], Y[b, a], s, .46, part="cover"): done += 1; c = max(c, .84 * R * s); break
                crown(X[b, a], Y[b, a], c)
            if not done: break


BEDS = []


def lamps(area):
    """space round lamps and trunks: only low leaves next to them"""
    H = (("bollard", .08, .30), ("spot", .06, .30), ("uplight", .12, .10)); near = area.buffer(.4)
    return [(*q["p"], r, h) for q in ITEMS["lights"] for k, r, h in H if k in q["id"] and near.contains(Point(q["p"]))] + [(*q["p"], .16, .40) for q in ITEMS["trees"] if near.contains(Point(q["p"]))]     # x, y, radius, highest plant


# plant: (colour group, scales in the front row, scales further in, weight within the group); None = not used there
KINDS = {
    "lavender_a": ("purple", (.62, .84), (1.0, 1.34), 1.2), "salvia_a": ("purple", (.55, .72), (.84, 1.14), 1.0), "lavender_b": ("purple", (1.0, 1.36), (1.3, 1.65), .8),
    "shrub_white_a": ("white", (.40, .62), (.62, .95), 1),
    "silver_shrub_a": ("leaf", (.60, .86), (.92, 1.28), 1.3), "fescue_blue_a": ("leaf", (1.15, 1.8), (1.6, 2.0), .9), "broadleaf_a": ("leaf", (.60, .92), (.95, 1.25), 1.0), "rosemary_a": ("leaf", (.60, .85), (1.0, 1.3), .6), "phormium_a": ("leaf", None, (.80, 1.15), .7), "scrub_a": ("leaf", (.40, .52), (.55, .75), .4),
    "shrub_gold_a": ("yellow", (.55, .72), (.70, .90), 1)}
GROUP = {k: v[0] for k, v in KINDS.items()} | {"shrub_yellow_a": "yellow", "pennisetum_a": "yellow", "pennisetum_b": "yellow"}
MIX = dict(purple=.56, white=.22, leaf=.19, yellow=.03)                         # shares of the drifts; with the low plants between them the pictures show about 45 % purple, 20 % white, 30 % silver and green


def mosaic(B, st, wide=1.0, front=.30, back=.74, gain=lambda s, t: 1.0):
    """fills the bed in front of t = back with irregular drifts of 0.7 to 2 m; neighbours differ, the shares follow MIX; st(x, y) -> (s, t, direction of the bed)"""
    x0, y0, x1, y1 = B.area.bounds; P = np.zeros((0, 3)); C = []; goal = B.area.area * back
    for lo, hi, part in ((.82, 1.0, .34), (.58, .82, .74), (.36, .58, 9)):       # large, medium and small patches; the small ones lie between the others
        for _ in range(int(goal * 45)):
            if sum(c[2] * c[3] for c in C) * math.pi > part * goal: break
            x, y = RNG.uniform(x0, x1), RNG.uniform(y0, y1); a = RNG.uniform(lo, hi); b = min(a * RNG.uniform(.60, .92), wide); r = math.sqrt(a * b)
            if (len(P) and (np.hypot(P[:, 0] - x, P[:, 1] - y) < .80 * (P[:, 2] + r)).any()) or not B.area.contains(Point(x, y)): continue
            s, t, w = st(x, y)
            if t < back: P = np.vstack([P, (x, y, r)]); C.append((x, y, a, b, w + RNG.normal(.5, .45), s, t))
    done, last = [], []                                                         # (x, y, half length, species)
    for x, y, a, b, w, s, t in sorted(C, key=lambda c: -c[2] * c[3] * RNG.uniform(.6, 1.4)):
        T = max(1e-6, sum(v for (p, _), v in B.sum.items() if p == "front")); A = {g: B.sum.get(("front", g), 0) for g in MIX}; z = 1 if t < front else 2; q = math.pi * a * b; near = [(d[3], math.dist((x, y), d[:2]) - a - d[2]) for d in done]
        def score(g): return MIX[g] - (A[g] + .5 * q) / (T + q) + RNG.uniform(-.05, .05) - .07 * sum(GROUP[k] == g for k, d in near if d < .15) * (g != "leaf")
        for g in sorted(MIX, key=score, reverse=True):
            if g == "yellow" and (a > .62 or any(GROUP[k] == g and d < 4.5 for k, d in near)): continue
            c = [(k, v) for k, v in KINDS.items() if v[0] == g and v[z] and not any(k == m and d < .30 for m, d in near)]
            if not c: continue
            u = np.array([v[3] * RNG.uniform(.5, 1.5) * (.55 if any(k == m and d < 1.6 for m, d in near) else 1) for k, v in c]); k, v = c[int(u.argmax())]
            if B.patch(k, x, y, a, b, w, RNG.uniform(*v[z]) * gain(s, t) * (RNG.uniform(.85, 1.38) if g == "leaf" and z == 2 else 1)): done.append((x, y, a, k)); break          # leaves of very different height between the flowers


def background(B, A, dep, s0, s1, lo, hi, t0=.86):
    """dark evergreens along the plaza side, heights and distances vary; lo, hi(s) = smallest and largest scale"""
    s, k = s0, RNG.integers(3)
    while s < s1:
        i = ("shrub_round_a", "scrub_a", "rosemary_a")[k % 3]; q = RNG.uniform(lo(s), hi(s)) * (1.3 if i == "rosemary_a" else 1); D = (size(i)[0] + size(i)[1]) / 2 * q; B.plant(i, *A(s + D / 2, RNG.uniform(t0 - .06, min(.95, t0 + .07)) * dep(s + D / 2)), q, .56, part="back"); s += D * RNG.uniform(.62, .92); k += RNG.integers(1, 3)


THEMES = {                                                                     # (plant, share, smallest, largest)
    "purple": [("salvia_a", .4, .85, 1.2), ("lavender_a", .4, .9, 1.25), ("lavender_b", .2, 1.1, 1.5)], "white": [("shrub_white_a", 1, .55, .95)], "green": [("shrub_round_a", .55, .8, 1.25), ("scrub_a", .45, .8, 1.2)], "leaf": [("broadleaf_a", 1, .9, 1.3)], "silver": [("silver_shrub_a", .7, .85, 1.3), ("fescue_blue_a", .3, 1.4, 1.95)], "flax": [("phormium_a", 1, .85, 1.2)],
    "cover": [("lavender_b", .34, .58, .95), ("shrub_white_a", .17, .30, .46), ("fescue_blue_a", .16, .85, 1.25), ("groundcover_a", .13, .55, .85), ("silver_shrub_a", .09, .40, .60), ("broadleaf_a", .07, .42, .60), ("rosemary_a", .04, .42, .56)],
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


def wall_keep(*ids):
    """no foliage comes out on the far side of the walls that border a bed"""
    return [(LineString([q[:2] for q in w["path"]]).buffer(w["w"] / 2, cap_style=2, join_style=2), -1) for w in map(wall, ids) if w]


def sign_keep():
    """nothing grows through the slab sign, and only low plants stand in front of it"""
    a = anchor("slab_sign_junction")
    if not a: return []
    (x, y), (w, d) = a["p"], a["size"]; return [(box(x - w / 2 - .12, y - d / 2 - .12, x + w / 2 + .12, y + d / 2 + .12), -1), (box(x - w / 2 - .1, y - d / 2 - 1.6, x + w / 2 + .1, y - d / 2), .62)]


def along(e, dep):
    """plan point -> (s, t, direction of the bed)"""
    def st(x, y): s, v = e.project((x, y)); s = float(s); d = e.dir(s); return s, float(v) / max(.3, dep(s)), math.atan2(d[1], d[0])
    return st


# large evergreens of the western bed (plant, s, t, scale) and how far in front of them their uplight stands (as scale of a round shrub)
DOMES = (("shrub_round_a", 7.9, .80, 1.72, 1.72), ("scrub_a", 9.6, .84, 1.74, 1.98), ("scrub_a", 14.3, .82, 1.50, 1.62), ("shrub_round_a", 15.7, .77, 1.78, 1.78), ("shrub_round_a", 21.9, .80, 1.72, 1.72), ("scrub_a", 28.6, .82, 1.58, 1.55))


def bed_west():
    sid = "bed_front_w"
    if not surf(sid): return
    e, dep = bed_axis(sid); B = Bed(poly(sid).buffer(-.10), lambda x, y: soil_z(sid, x, y), sign_keep() + wall_keep("cheek_b")); A = lambda u, v: tuple(e.at(min(max(u, 0), e.L), v))
    # beside the steps as in p13: low evergreens at the plaza, lavender and sage left and right of the slab sign, broad leaves and silver at the sidewalk
    for i, s, t, sc in (("shrub_round_a", .95, .88, .84), ("scrub_a", 2.1, .93, .85)): B.plant(i, *A(s, t * dep(s)), sc, force=True)
    X, Y = (anchor("slab_sign_junction") or {"p": A(1.8, .54 * dep(1.8))})["p"]
    for i, x, y, sc in (("lavender_a", -1.00, -1.22, 1.02), ("salvia_a", 1.92, -.42, 1.15), ("broadleaf_a", -.12, -1.50, .80), ("silver_shrub_a", .72, -1.58, .72), ("shrub_white_a", 1.58, -1.42, .52)): B.plant(i, X + x, Y + y, sc, force=True)
    for i, s, t, sc, _ in DOMES: B.plant(i, *A(s, t * dep(s)), sc, force=True, part="back")
    background(B, A, dep, 3.6, e.L - .4, lambda s: .62, lambda s: 1.12); mosaic(B, along(e, dep)); B.close()


def bed_east():
    """p9: low drifts, so that parasols, tables and guests stay in view; larger evergreens only at both ends and between the two terraces"""
    sid = "bed_front_e"
    if not surf(sid): return
    e, dep = bed_axis(sid); B = Bed(poly(sid).buffer(-.10), lambda x, y: soil_z(sid, x, y), wall_keep("wall_yard", "wall_se")); A = lambda u, v: tuple(e.at(min(max(u, 0), e.L), v)); at_x = lambda x: float(e.project((x, -9.0))[0])
    for i, x, t, sc in (("shrub_round_a", 41.0, .74, 1.10), ("scrub_a", 42.6, .78, .92), ("shrub_round_a", 56.4, .80, 1.0), ("scrub_a", 57.9, .74, .85), ("scrub_a", 74.0, .74, 1.05), ("shrub_round_a", 75.6, .62, 1.32), ("scrub_a", 77.0, .48, 1.05)):
        s = at_x(x); B.plant(i, *A(s, t * dep(s)), sc, force=True, part="back")
    background(B, A, dep, 3.4, e.L - .5, lambda s: .46, lambda s: .90, .90); mosaic(B, along(e, dep), back=.80, gain=lambda s, t: .84 if t < .30 else lerp(.60, .74, t)); B.close()


# ------------------------------------------------------------------ planting on the NW wall, corner planter
def hang(i, L, s, zt, sc):
    """trailing plant on the edge of a wall: origin on the outer top edge, +y of the plant points outwards"""
    p, t = L.at(s, .012), L.dir(s); put("plants", i, p[0], p[1], zt + .01, math.degrees(math.atan2(-t[0], t[1])) - 90 + RNG.uniform(-5, 5), sc)


def bed_wall():
    sid, w = "bed_hedge_nw", wall("wall_nw")
    if not (surf(sid) and w): return
    L = Line(w["path"]); tw, zt = w["w"] + .04, w["z_top"]; area = poly(sid)
    for q in (w, wall("cheek_a")): area = max(polys(area.difference(LineString(q["path"]).buffer(tw + .02))), key=lambda g: g.area) if q else area
    W = lambda s, d: tuple(L.at(L.L - s, d)); low = LineString([W(s, .7) for s in (0, 1, 2, 3, 4.2)]).buffer(.9, cap_style=2)                             # s = metres from the steps northwards
    B = Bed(area.buffer(-.03), lambda x, y: soil_z(sid, x, y), [(low, .60)])                                                                              # low near the steps, so that the tables stay in view (p13, p14)
    for i, s, d, k in (("broadleaf_a", .62, .62, .56), ("shrub_white_a", 1.25, .95, .46), ("lavender_b", 1.30, .45, .86), ("shrub_gold_a", 1.98, .98, .52), ("lavender_b", 2.20, .48, .98), ("silver_shrub_a", 3.05, .50, .62), ("shrub_white_a", 3.62, .98, .50), ("salvia_a", 4.15, .52, .60),
                       ("lavender_a", 5.35, .98, 1.10), ("fescue_blue_a", 5.45, .42, 1.55), ("shrub_white_a", 6.35, .48, .52), ("salvia_a", 6.75, 1.0, 1.12), ("fescue_blue_a", 7.50, .50, 1.95), ("lavender_a", 8.35, .98, 1.28), ("shrub_white_a", 9.10, .48, .55), ("phormium_a", 10.75, .72, 1.18),
                       ("shrub_white_a", 11.75, .98, .62), ("silver_shrub_a", 11.85, .45, .80), ("salvia_a", 12.95, .85, 1.12)): B.plant(i, *W(s, d), k, force=True)                 # p13 from the steps northwards
    def st(x, y): s, d = L.project((x, y)); u = L.dir(s); return L.L - float(s), (float(d) - tw) / 1.05, math.atan2(u[1], u[0])
    mosaic(B, st, wide=.52, front=.42, back=1.2, gain=lambda s, t: .72 if s < 4.4 else 1.0); B.close()
    s, k = .75, 0                                                              # green and silver over most of the edge as in p13, 1 to 2 m of one kind, then the other or a little bare concrete
    while s < L.L - .8:
        n = RNG.uniform(.95, 1.9); i = ("ivy_trail_a", "dichondra_trail_a")[k % 2]; q = min(RNG.uniform(.62, 1.0), n / 1.38); m = max(1, round(n / (1.2 * q)))
        for j in range(m): c = s + n * (j + .5) / m; (hang(i, L, L.L - c, zt, q * RNG.uniform(.84, 1.08)) if c < L.L - .5 else None)
        s += n + (RNG.uniform(.3, .8) if RNG.uniform() < .42 else -.1); k += 1


def corner_planter():
    """p13: lavender behind, white umbels in front, green and silver over the edge"""
    w = wall("planter_corner")
    if not w: return
    ring = ccw(w["path"]); L = Line(ring, closed=True); f = min(range(4), key=lambda i: (L.R[i] + L.R[i + 1])[1]); a, b = L.R[f], L.R[f + 1]; u = (b - a) / np.linalg.norm(b - a); n = np.array([-u[1], u[0]]); P = lambda x, y: tuple((a + b) / 2 + u * x + n * y)
    B = Bed(Polygon(ring).buffer(-w["w"] - .02), lambda x, y: soil_z("planter_corner", x, y))                    # x = along the front, y = from the sidewalk inwards
    for i, x, y, s in (("lavender_a", 0, 1.20, .98), ("shrub_white_a", -.20, .46, .52), ("shrub_white_a", .36, .52, .44), ("broadleaf_a", -.42, .92, .42), ("silver_shrub_a", .42, 1.75, .56), ("salvia_a", -.10, 2.35, .66), ("shrub_white_a", .30, 2.95, .42), ("broadleaf_a", -.35, 3.0, .40)): B.plant(i, *P(x, y), s, force=True)
    B.close()
    for i, x, s in (("ivy_trail_a", .30, .60), ("dichondra_trail_a", .82, .50)): hang(i, L, float(L.s[f] + L.l[f] * x), w["z_top"], s)


# ------------------------------------------------------------------ rear lawn
def rear_lawn():
    if not surf("plot_lawn"): return
    g = lawn_area(); b = Line(wall("balustrade_plaza")["path"]); B = Bed(max(polys(g.buffer(-.35)), key=lambda q: q.area), lawn_z); at = lambda u, v: tuple(b.at(min(max(u, 0), b.L), -v)); c0, c1 = float(b.s[1]), float(b.s[2])     # v = metres down the slope from the balustrade
    groups = [("green", "flax", "leaf"), ("silver", "white", "green"), ("purple", "silver", "green", "leaf"), ("green", "leaf", "silver"), ("purple", "green", "white"), ("silver", "green", "flax")]; s, k = c1 + 2.2, 0
    while s < b.L - 1.5:                                                       # groups of 8 to 12 plants, closest together near the balustrade
        v = (2.6, 5.2, 3.4, 7.6, 2.8, 5.8)[k % 6]; v = v if g.buffer(-1).contains(Point(at(s, v))) else 2.3
        for j, th in enumerate(groups[k % 6]): a = j * 2.2 + k; B.drift(at, th, (s + 1.5 * math.cos(a), v + .95 * math.sin(a)), (1.15, .8), 3)
        s += (3.4, 2.9, 4.3, 3.1)[k % 4]; k += 1
    for v0, v1, gap in ((4.2, 6.8, 2.6), (6.9, 9.9, 2.8), (10.0, 13.4, 3.0), (13.5, 17.6, 3.2)):   # round shrubs in twos and threes all over the bank, as in p10
        s = c1 + 2.4 + RNG.uniform(0, 2)
        while s < b.L - 1.5:
            v = RNG.uniform(v0, v1)
            for j in range(RNG.integers(1, 4)):
                a = RNG.uniform(0, 2 * math.pi); q = at(s + 1.05 * j * math.cos(a), v + .95 * j * math.sin(a)); u = RNG.uniform()
                if g.buffer(-.8).contains(Point(q)): c = ("shrub_round_a", "scrub_a", "broadleaf_a", "rosemary_a"); m = int(u * 1.7) + j; any(B.plant(c[(m + o) % 4], *q, RNG.uniform(.58, 1.08), k=.62) for o in range(4))
            s += gap * RNG.uniform(.7, 1.35)
    s = c0 + 1.2
    while s < c1 - 1: w = min(3.0, LineString([b.at(s), b.at(s, -9)]).intersection(g).length); B.drift(at, ("green", "purple", "silver", "white")[int(s) % 4], (s, w - .95), (1.0, .45), 3); s += 1.75                 # strip beside the SE façade, along the neighbour's fence
    c = ramp()
    if c:                                                                      # shrubs hide the walls of the car-park ramp
        L = c["axis"]; w = c["w"][1] + c["wall"]; s, k = c["start"] + 1.8, 0
        while s < c["portal"] + 1.6: B.drift(lambda u, v: tuple(L.at(u, -v)), ("green", "purple", "silver", "green", "white", "purple", "green", "leaf")[k % 8], (s, w + 1.35), (1.1, .75), 4); s += 1.7; k += 1


# ------------------------------------------------------------------ café terraces, pots, parasols
FREE = poly("plaza").difference(unary_union(doors())); R_OF = (("chair", .22), ("table_wood", .42), ("table", .40), ("parasol", .32), ("tree", .22), ("pot", .18), ("bench", .30), ("", .20)); LOST = []


def stand(i, x, y, rot=0.0, s=1.0):
    """puts a piece on the paving; False if there is no room for it or if it would stand in front of a door"""
    if not FREE.contains(Point(x, y).buffer(next(r for k, r in R_OF if k in i))): LOST.append((Path(i).stem, round(float(x), 1), round(float(y), 1))); return False
    put("furniture", i, x, y, ZP, rot, s); return True


def seats(x, y, rot, places, wob=9, chair="cafe_chair"):
    """chairs round a table: places = [(direction seen from the table, distance)…]; chairs look at the table, some are pulled out; none within .55 m of one that stands"""
    for a, d in places:
        a = math.radians(rot + a + RNG.uniform(-5, 5)); d += RNG.uniform(-.03, .09) + (RNG.uniform(.08, .28) if RNG.uniform() < .22 else 0); cx, cy, turn = x + d * math.cos(a), y + d * math.sin(a), math.degrees(a) + 90 + RNG.uniform(-wob, wob)
        if not any("chair" in i["id"] and math.dist(i["p"], (cx, cy)) < .55 for i in ITEMS["furniture"]): stand(chair, cx, cy, turn)


def table(i, x, y, rot, places, wob=9, chair="cafe_chair"):
    """a table with its chairs; moves up to 0.8 m if the drawn place is taken by a door"""
    for a, b in ((0, 0), (-.35, 0), (0, .4), (0, -.4), (-.35, .4), (-.35, -.4), (-.7, 0), (.4, 0), (0, .8), (0, -.8)):
        if FREE.contains(Point(x + a, y + b).buffer(.95 if (a, b) != (0, 0) else .6)) and stand(i, x + a, y + b, rot):
            q = RNG.uniform()
            zt = ZP + (.751 if "round" in i else .741)
            if q < .78: put("furniture", STREET + ("set_a.glb" if q < .45 else "set_b.glb"), x + a, y + b, zt, rot + RNG.choice([0, 90, 180, 270]) + RNG.uniform(-15, 15))
            elif in_frame("cafe", x + a, y + b, 11): put("furniture", STREET + "set_a.glb", x + a, y + b, zt, rot + 8)                                 # the tables in front of the café camera are laid, as in p14
            return seats(x + a, y + b, rot, places, wob, chair)
    LOST.append((Path(i).stem, round(float(x), 1), round(float(y), 1)))


def kerb_y(x):
    """y of the kerb between plaza and front bed"""
    q = [LineString(c["path"]).intersection(LineString([(x, -30), (x, 0)])) for c in (curb("k_plaza_bed_w"), curb("k_plaza_bed_e")) if c]; q = [g.y for g in q if g.geom_type == "Point"]; return max(q) if q else -4.3


POT_PLANTS = [("silver_shrub_a", .50), ("salvia_a", .45), ("phormium_a", .5), ("shrub_white_a", .40), ("lavender_b", .72)]
def tall_pot(x, y):
    r = RNG.uniform(0, 360)
    if stand(STREET + "pot_tall.glb", x, y, r): i, s = POT_PLANTS[len(ITEMS["furniture"]) % 5]; put("plants", i, x, y, ZP + .85, r, s); put("plants", "groundcover_a", x, y, ZP + .86, r + 90, .25)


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
    mix = ("lavender_b", "silver_shrub_a", "salvia_a", "shrub_white_a", "fescue_blue_a", "lavender_a"); f = c["flower_boxes"]; n = [0]; h = curb("k_plaza_hedge")
    def one(x, y, rot):
        a = math.radians(rot)
        if stand(STREET + "box.glb", x, y, rot):
            for o in (-.15, .15): i = mix[(n[0] * 5 + 2) % 6]; n[0] += 1; put("plants", i, x + o * math.cos(a), y + o * math.sin(a), ZP + .30, RNG.uniform(0, 360), RNG.uniform(.44, .55) / size(i)[0])
    if h:
        k = Line(h["path"]); a, b = sorted(k.project(Fit.nw(f["row_west"]["line"][i]))[0] for i in (0, -1)); side = .36 if poly("plaza").contains(Point(k.at((a + b) / 2, .36))) else -.36; s = a
        while s < b:
            for j in range(3): p, t = k.at(s + j * .70, side), k.dir(s + j * .70); one(p[0], p[1], math.degrees(math.atan2(t[1], t[0])) + RNG.uniform(-1.5, 1.5))
            s += 3.35
    (x0, y0), (x1, _) = f["row_north"]["line"]; x0 = Fit.nw((x0, y0))[0] + .3; m = min(f["row_north"]["boxes"], int((x1 - x0) / .70) + 1)                 # a box is .67 m long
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
    off = {k: abs(math.log(h / size(k)[2])) for k in c}; c = [k for k in c if off[k] < min(off.values()) + .12]                      # models that need the least scaling
    put("trees", c[n % len(c)], x, y, z, RNG.uniform(0, 360), h / size(c[n % len(c)])[2])


def palm(x, y, h, side):
    """p10: a date palm on the lawn in front of the glass balustrade. The picture shows well in which direction it stands, but hardly how far away: from the measured place it moves
    towards the camera of that picture, smaller in proportion, until the crown is clear of the building; side = side of the model that faces the façade (another one for each palm)"""
    k, RIM = "date_palm_a", .40; RNG.uniform(); O = json.loads((ROOT / "data/plan/L00.json").read_text())["outline"]; p = np.array([x, y], float); E = np.array(SHOTS["rear"]["eye"][:2], float)
    a, b = min(zip(O, O[1:] + O[:1]), key=lambda e: LineString(e).distance(Point(x, y))); a, b = np.array(a, float), np.array(b, float); n = np.array([a[1] - b[1], b[0] - a[0]]) / np.linalg.norm(b - a); n = n if (p - a) @ n > 0 else -n
    lo, hi = PL[k]["bbox"]; reach, turn = {"-x": (-lo[0], 0), "-y": (-lo[1], -90), "+y": (hi[1], 90), "+x": (hi[0], 180)}[side]; D = np.linalg.norm(E - p); m = 0.
    while (p + (E - p) / D * m - a) @ n < RIM + reach * h * (1 - m / D) / size(k)[2]: m += .05
    q = p + (E - p) / D * m; put("trees", k, *q, float(lawn_z(q[:1], q[1:])[0]) if poly("plot_lawn").contains(Point(q)) else ZP, math.degrees(math.atan2(n[1], n[0])) + turn, h * (1 - m / D) / size(k)[2])


def trees():
    lz = lambda x, y: float(lawn_z(np.array([x]), np.array([y]))[0]); t = PZ["trees"]
    for q in t["cypresses"]: x, y = q["xy"]; tree("cypress", x, max(y - (0 if 69 < x < 71 else .9), kerb_y(x) + 1.1), ZP, q["h"], int(x))  # the middle one stays at its surveyed place, clear of the coral parasol
    for (x, y), h, side in zip(t["palms"]["xy"], t["palms"]["h"], ("-x", "-y", "+y")): palm(x, y, h, side)
    if surf("plot_lawn"):                                                      # row beside the SE façade (p9, p24); small crowns, the strip is only 3 to 5 m wide
        b = Line(wall("balustrade_plaza")["path"]); s, k = float(b.s[1]) + 2.6, 0
        while s < b.s[2] - 5: x, y = b.at(s, -1.7); tree(("olive", "ficus", "olive")[k % 3], x, y, lz(x, y), (3.9, 4.5, 4.3)[k % 3], k); s += (7.4, 6.4, 8.0)[k % 3]; k += 1
    w, sid = wall("wall_nw"), "bed_hedge_nw"
    if w and surf(sid):                                                        # two young trees on the wall planting (p13 left, p24), north of the revolving door so that corner and parasols stay in view
        L = Line(w["path"])
        for s, h in ((16.0, 2.7), (20.4, 3.3)): x, y = L.at(L.L - s, w["w"] + .55); tree("ficus", x, y, float(soil_z(sid, np.array([x]), np.array([y]))[0]), h)
    if surf("bed_front_e"):                                                    # broad tree at the SE end (p9)
        e, dep = bed_axis("bed_front_e")
        for u, v, h in ((.905, .46, 5.6),): x, y = e.at(e.L * u, v * dep(e.L * u)); tree("jacaranda|ficus", x, y, float(soil_z("bed_front_e", np.array([x]), np.array([y]))[0]), h, 1)


# ------------------------------------------------------------------ lights
def in_frame(shot, x, y, near=8, margin=.10):
    """does a post at (x, y) stand close in front of one of the solved cameras?"""
    v = SHOTS[shot]; ex, ey, _ = v["eye"]; f = np.array([v["look"][0] - ex, v["look"][1] - ey], float); f /= np.linalg.norm(f); q = np.array([x - ex, y - ey]); d = float(q @ f); k = 2 * math.tan(math.radians(v["fov"]) / 2) * v["size"][0] / v["size"][1]
    return 0 < d < near and -margin < v.get("pp", (.5, .5))[0] + float(q @ (f[1], -f[0])) / d / k < 1 + margin


def lights():
    for x, y in PZ["lamps"]["globe_lanterns"]["xy"]:                           # lanterns stand on the sidewalk side of walls and beds
        x, y = Fit.corner((x, y)) if y < -2 and x < 3 else moved(x, y, 0); e = _site_edge.L; s, d = e.project((x, y)); x, y = e.at(s, -.35) if d > -.35 else (x, y)
        while in_frame("cafe", x, y): s -= .25; x, y = e.at(s, -.42)           # p14 shows the corner without the lantern of the tour picture: a little further north
        t = e.dir(s)
        put("lights", STREET + "lantern.glb", x, y, pavement(x, y), math.degrees(math.atan2(t[1], t[0])) + RNG.uniform(-3, 3))
    w = wall("wall_nw"); soil = lambda sid, x, y: float(soil_z(sid, np.array([x]), np.array([y]))[0])
    if w and surf("bed_hedge_nw"):
        L = Line(w["path"]); s = .9
        while s < L.L - .5: x, y = L.at(L.L - s, w["w"] + .16); put("lights", STREET + "spot.glb", x, y, soil("bed_hedge_nw", x, y) if poly("bed_hedge_nw").contains(Point(x, y)) else ZP, 0); s += PZ["hedge"]["garden_lights"]["spacing"]
        for s in (2.75, 9.9): x, y = L.at(L.L - s, w["w"] + .80); u = L.dir(L.L - s); put("lights", "assets/street/plaza_bollard.glb", x, y, soil("bed_hedge_nw", x, y), math.degrees(math.atan2(u[1], u[0])) + 180)                     # p14
    for sid, step in (("bed_front_w", 4.6), ("bed_front_e", 5.2)):             # bollards in the beds: by the sidewalk and, offset, by the plaza
        if not surf(sid): continue
        e, dep = bed_axis(sid); s = 1.0; g = poly(sid).buffer(-.12)
        while s < e.L - 1:
            for u, d, face in ((s, .30, 180), (s + step / 2, dep(s + step / 2) - .30, 0)):
                x, y = e.at(min(u, e.L - .1), d); t = e.dir(min(u, e.L - .1))
                if u < e.L - .5 and g.contains(Point(x, y)): put("lights", "assets/street/plaza_bollard.glb", x, y, soil(sid, x, y), math.degrees(math.atan2(t[1], t[0])) + face)
            s += step
    U = []; a = anchor("slab_sign_junction")                                   # uplights: at the sign, under the largest shrubs, under the trees
    if a: (x, y), (q, d) = a["p"], a["size"]; U += [(x - q * .28, y - d / 2 - .45), (x + q * .28, y - d / 2 - .45)]
    e, dep = bed_axis("bed_front_w"); D = [(e.at(s, t * dep(s)), q) for _, s, t, _, q in DOMES]; U += [(round(float(p[0]), 3) + .1, round(float(p[1]), 3) - size("shrub_round_a")[0] * q / 2 - .06) for p, q in D]
    for x, y in U:
        for sid in ("bed_front_w", "bed_front_e"):
            if surf(sid) and poly(sid).buffer(-.2).contains(Point(x, y)): put("lights", STREET + "uplight.glb", x, y, soil(sid, x, y) + .012)
    b = Line(wall("balustrade_plaza")["path"]) if wall("balustrade_plaza") else None
    for i in ITEMS["trees"]:                                                   # the palms stand on the slope behind the balustrade: their lamps lie in the level paving below the crown
        if "palm" in i["id"] and b: s = float(b.project(i["p"])[0]); Q = [(*b.at(s + k, .45), ZP) for k in (-.9, .9)]
        else: Q = [(i["p"][0] + .62 * math.cos(2.4), i["p"][1] + .62 * math.sin(2.4), i["z"])]
        for x, y, z in Q: put("lights", STREET + "uplight.glb", x, y, z + .012)


def gather(most=13, far=2.7, turns=140000):
    """gardeners plant groups: the low plants of the beds change places with plants of the same width until 5 to 13 of one kind stand together (1 to 2.7 m). Numbers per kind, places and widths stay; no plant gets higher than 1.3 times the one before it"""
    names = {Path(v["glb"]).stem: (k, v["size"]) for k, v in PL.items()}; low = [k for k, v in KINDS.items() if v[0] != "yellow" and k != "phormium_a"] + ["groundcover_a"]; rng = np.random.default_rng(7)
    I = [q for q in ITEMS["plants"] if names.get(Path(q["id"]).stem, ("",))[0] in low]; K = [names[Path(q["id"]).stem][0] for q in I]; P = np.array([q["p"] for q in I]); R = {k: (PL[k]["size"][0] + PL[k]["size"][1]) / 4 for k in low}; H = {k: PL[k]["size"][2] for k in low}
    S = {k: (np.percentile(v, 2) * .92, np.percentile(v, 98) * 1.08) for k in low for v in [[q["s"] for q, j in zip(I, K) if j == k] or [1]]}; r = np.array([R[k] * q["s"] for q, k in zip(I, K)]); h = np.array([H[k] * q["s"] for q, k in zip(I, K)]); n = len(I)
    D = np.sqrt(((P[:, None] - P[None]) ** 2).sum(-1)); np.fill_diagonal(D, 9); near = [[int(j) for j in np.argsort(D[i])[:7] if D[i, j] < r[i] + r[j] + .35] for i in range(n)]; N = [set(a) for a in near]
    for i in range(n):
        for j in near[i]: N[j].add(i)
    fits = lambda i, k: S[k][0] <= r[i] / R[k] <= S[k][1] and H[k] * r[i] / R[k] <= 1.3 * h[i] + .04
    def group(i, k):                                                           # size and length of the group a plant k would join at place i
        seen, todo = {i}, [i]
        while todo and len(seen) <= most: a = todo.pop(); new = [j for j in N[a] if j not in seen and K[j] == k]; seen.update(new); todo += new
        L = P[list(seen)]; return len(seen) <= most and float(np.hypot(*(L.max(0) - L.min(0)))) <= far
    same = lambda i, k, but: sum(K[j] == k for j in N[i] if j != but); before = np.mean([K[i] == K[j] for i in range(n) for j in near[i]])
    for t in range(turns):
        i, j = int(rng.integers(n)), int(rng.integers(n)); a, b = K[i], K[j]
        if t % 3: q = near[i]; m = near[q[int(rng.integers(len(q)))]] if q else []; j = m[int(rng.integers(len(m)))] if m else j; b = K[j]        # mostly with somebody two steps away
        if a == b or i == j or not (fits(i, b) and fits(j, a)): continue
        g = same(i, b, j) + same(j, a, i) - same(i, a, j) - same(j, b, i)
        if g < 0 and rng.uniform() > math.exp(g / max(.12, .9 * (1 - t / (.8 * turns)))): continue
        K[i], K[j] = b, a
        if not (group(i, b) and group(j, a)): K[i], K[j] = a, b
    for i, (q, k) in enumerate(zip(I, K)):
        if names[Path(q["id"]).stem][0] != k: q["id"] = "assets/plants/" + Path(PL[k]["glb"]).name; q["s"] = round(float(r[i] / R[k]), 3)
    print(f"  groups: {n} plants, neighbours of the same kind {before:.2f} -> {np.mean([K[i] == K[j] for i in range(n) for j in near[i]]):.2f}")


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


def free_lamps(gap=.10):
    """last pass: no crown higher than a bollard's light (0.30 m) may touch a bollard. The plant moves away from the lamp, within its bed; where there is no room it gets smaller"""
    L = [q["p"] for q in ITEMS["lights"] if "bollard" in q["id"]]; beds = [g for g in (poly(sid).buffer(-.12) for sid in ("bed_front_w", "bed_front_e", "bed_hedge_nw")) if not g.is_empty]; names = {}; n = [0, 0]
    for k, v in PL.items(): names[Path(v["glb"]).name] = v["size"]
    for q in ITEMS["plants"]:
        w, d, h = names.get(Path(q["id"]).name, (0, 0, 0)); r = (w + d) / 4 * q["s"]
        if h * q["s"] <= .30: continue
        for _ in range(3):
            c = min(L, key=lambda c: math.dist(c, q["p"])); D = math.dist(c, q["p"]); need = r + .08 + gap
            if D >= need - 1e-3: break
            t = math.atan2(q["p"][1] - c[1], q["p"][0] - c[0]); g = next((g for g in beds if g.buffer(.15).contains(Point(q["p"]))), None)
            way = [t + j * s * math.radians(15) for j in range(7) for s in (1, -1)]; to = next(((c[0] + need * math.cos(a), c[1] + need * math.sin(a)) for a in way if g is not None and g.contains(Point(c[0] + need * math.cos(a), c[1] + need * math.sin(a))) and all(math.dist((c[0] + need * math.cos(a), c[1] + need * math.sin(a)), o) >= need - 1e-3 for o in L)), None)
            if to: q["p"] = [round(to[0], 3), round(to[1], 3)]; n[0] += 1
            else: q["s"] = round(q["s"] * max(.45, (D - .08 - gap) / r), 3); r = (w + d) / 4 * q["s"]; n[1] += 1; break
    print(f"  bollards: {n[0]} plants moved, {n[1]} made smaller")


def main():
    if not DESIGNED: note("ground.json holds the squeezed plaza of the old building position: result is a draft")
    def run(*fs):
        for f in fs: n = sum(map(len, ITEMS.values())); f(); print(f"  {f.__name__:15s} {sum(map(len, ITEMS.values())) - n:5d}", flush=True)
    RNG.bit_generator.state = FIT_OUT; run(terrace_nw, terrace_north, terraces_front, terrace_rear, street_items, trees, lights)         # first, so that the planting keeps clear of lamps and trunks
    for f, seed in ((bed_west, 31), (bed_east, 32), (bed_wall, 33), (corner_planter, 34), (rear_lawn, 35)):
        RNG.bit_generator.state = np.random.default_rng(seed).bit_generator.state; run(f); B = BEDS[-1]; T = lambda *p: {g: sum(v for (q, c), v in B.sum.items() if q in p and c == g) for g in MIX}; X, Y = T("front"), T("front", "back", "cover")
        print("      drifts", {g: f"{100 * v / max(1e-6, sum(X.values())):.0f}%" for g, v in X.items()}, " with background and cover", {g: f"{100 * v / max(1e-6, sum(Y.values())):.0f}%" for g, v in Y.items()})
    gather(); free_lamps()
    for k, v in ITEMS.items(): write_json(f"data/instances/plaza_{k}.json", {"schema": "status-instances/1", "frame": "B, z absolute", "asset": None, "items": v}, "items")
    print("  total", sum(map(len, ITEMS.values())), {k: len(v) for k, v in ITEMS.items()})
    if LOST: print("  no room for", LOST)
    if "--plan" in sys.argv: plan(sys.argv[sys.argv.index("--plan") + 1])


def regroup():
    """--gather: only gather() on the present files"""
    for k in ITEMS: ITEMS[k] = json.loads((ROOT / f"data/instances/plaza_{k}.json").read_text())["items"]
    gather(); free_lamps(); write_json("data/instances/plaza_plants.json", {"schema": "status-instances/1", "frame": "B, z absolute", "asset": None, "items": ITEMS["plants"]}, "items")
    if "--plan" in sys.argv: plan(sys.argv[sys.argv.index("--plan") + 1])


if __name__ == "__main__": regroup() if "--gather" in sys.argv else main()
