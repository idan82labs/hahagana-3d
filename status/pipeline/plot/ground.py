"""Ground of the surroundings -> assets/geo/site_ground.glb (about 32 000 triangles: no coarse version is needed).

All shapes of the plan (town.py) are laid over each other, later ones on top, and cut into one net of lines: neighbours share every point, so there are no holes and nothing lies twice in one plane.
Where two surfaces have different heights on a shared line a kerb face closes the step. Nodes and materials are those of the ground of STATUS (site/roads, site/sidewalks, …), which the ray tracer knows by name.
Colours are absolute albedos divided by the mean of the material (COLOR_0, alpha = contact shadow).
"""
from collections import defaultdict

from shapely import STRtree
from shapely.ops import polygonize

from base import *                                                                                          # noqa: F401,F403
from build_ground_lib import Scene, fbm, noise, poly_mesh, rnd
from town import BELT, FAR, KERB, NEAR, SEEN, SIDE_BELT                                                      # noqa: F401

SKY = (.185, .168, .125)                                                                                     # ground of the sky model below the horizon (src/render/sky/model.js, albedo): the outer border ends in this colour
# class: node, material, albedo, height against T.level, material of the face where it stands above its neighbour
CLASS = {
    "road": ("roads", "site_asphalt", (.092, .090, .087), "low", None), "strip": ("roads", "site_asphalt", (.112, .109, .103), "low", None), "lot": ("roads", "site_asphalt", (.098, .096, .092), "low", None), "bay": ("roads", "site_paver", (.175, .170, .160), "low", None),
    "drive": ("sidewalks", "site_paver", (.27, .255, .235), "drive", "curb_stone"), "white": ("markings", "paint_white", (.56, .555, .535), "low", None),
    "walk": ("sidewalks", "site_paver", (.290, .271, .246), "walk", "curb_stone"), "kerb": ("curbs", "curb_stone", (.37, .357, .335), "walk", "curb_stone"),
    "plaza": ("sidewalks", "paver_plaza", (.318, .304, .280), 0.0, "curb_stone"), "belt": ("sidewalks", "paver_plaza", (.215, .207, .196), 0.0, "curb_stone"), "path": ("sidewalks", "site_paver", (.315, .270, .215), 0.0, "curb_stone"), "pave": ("yards", "site_concrete", (.300, .282, .254), 0.0, "site_concrete"), "under": ("yards", "site_concrete", (.2, .19, .18), 0.0, "site_concrete"),
    "edge": ("curbs", "site_concrete", (.40, .387, .362), "edge", "site_concrete"), "bed": ("soil", "site_mulch", (.125, .092, .064), "bed", "site_mulch"), "lawn": ("yards", "site_lawn", (.070, .096, .032), "lawn", "site_soil"), "yard": ("yards", "site_soil", (.235, .182, .122), "yard", "site_soil"),
    "quiet": ("far", "site_soil", (.22, .175, .12), "yard", "site_concrete"), "avenue": ("far", "site_asphalt_old", (.125, .12, .112), "low", None), "plain": ("far", "site_soil", SKY, "plain", None)}
QUIET = (("site_soil", (.235, .185, .125)), ("site_grass_dry", (.205, .170, .098)), ("site_lawn", (.085, .098, .042)), ("site_concrete", (.30, .283, .255)))           # plain blocks further out
DROP, STEP, SKIRT = .105, .13, .35


class Ground:
    def __init__(s, T, mesh=True):
        s.T, s.H = T, T.H; s.c = T.c; s.items = list(T.canvas); s.outer(); s.shapes()
        if mesh: s.net(); s.S = Scene(); s.mesh()

    def at(s, x, y):
        """height of the ground as it is built, for things that stand on it"""
        if not hasattr(s, "tree"): s.tree = STRtree([g for _, g, _ in s.flat])
        i = s.tree.query(Point(x, y), "intersects"); q = s.flat[int(max(i))] if len(i) else ("plaza", None, {}); return float(np.asarray(s.z(q[0], np.array([x]), np.array([y]), q[2])).reshape(-1)[0])

    # ------------------------------------------------------------------ what lies outside the detailed zone
    def outer(s):
        T = s.T; Z, O = T.zone, T.outer; first = [("plain", Point(s.c).buffer(FAR, quad_segs=16), {})]
        for r in (1500.0, 800.0): first.append(("plain", Point(s.c).buffer(r, quad_segs=14), {}))
        s.items = first + [("avenue", O, {})] + [("quiet", q["poly"], dict(tone=q["tone"], id=str(q["id"]))) for q in T.quiet] + s.items

    # ------------------------------------------------------------------ who lies on top
    def shapes(s):
        """every shape without what lies on top of it"""
        hole = s.H.foot.buffer(-.12, join_style="mitre"); G_ = [q[1] for q in s.items]; tree = STRtree(G_); s.flat = []
        for i, (c, g, k) in enumerate(s.items):
            top = [G_[j] for j in sorted(tree.query(g, "intersects")) if j > i]; r = cut(g, merge(top)) if top else g
            if c not in ("plain", "avenue", "quiet") and r.intersects(hole): r = cut(r, hole)
            for p in polys(r, 2e-4): s.flat.append((c, p, k))
        low = [g for c, g, _ in s.flat if c in ("road", "strip", "white", "lot", "bay")]; s.rim = merge(low).boundary; s.lawn = merge([g for c, g, _ in s.flat if c == "lawn"]).boundary; s.bed = merge([g for c, g, _ in s.flat if c == "bed"]).boundary
        drops = [LineString([c["street"].at(c["t"] - 1.6, o), c["street"].at(c["t"] + 1.6, o)]) for c in s.T.crossings for o in (c["street"].half + KERB / 2, -c["street"].half - KERB / 2)]; s.drop = shapely.union_all(drops + [d["poly"] for d in s.T.drives]) if drops or s.T.drives else None
        for g in (s.rim, s.lawn, s.bed): shapely.prepare(g)

    # ------------------------------------------------------------------ heights
    def z(s, cls, x, y, k):
        """height of a surface of this class; the same function serves everything that stands on the ground"""
        T = s.T; b = T.level(x, y); how = CLASS[cls][3]; p = shapely.points(x, y); fall = lambda: DROP * (1 - smooth(.15, 1.7, shapely.distance(s.drop, p))) if s.drop is not None else 0.0
        if how == "low": return b - STEP + .018 * np.minimum(shapely.distance(s.rim, p), 3.4) if cls != "avenue" else b - .07
        if how == "walk": return b - fall()
        if how == "drive": return b - DROP
        if how == "edge": return b + (.10 if k.get("high") else .03)
        if how == "bed": d = shapely.distance(s.bed, p); return b + (.0 if k.get("pit") else .035 + .10 * smooth(0, 1.1, d)) + .012 * noise(x, y, .9, 5)
        if how == "lawn": d = shapely.distance(s.lawn, p); return b - .015 + (.14 if k.get("park") else .10) * smooth(.3, 6.0, d) * (.88 + .16 * noise(x, y, .055, 3))          # nearly even: seen from eye height every hollow becomes a dark stain
        if how == "yard": return b + .02 * noise(x, y, .1, 7)
        if how == "plain": return b - .10 - 5.5 * smooth(900, FAR, np.hypot(x - s.c[0], y - s.c[1]))
        return b + how

    # ------------------------------------------------------------------ one net of lines
    def step(s, x, y):
        """longest edge at a place: short where one walks, long further out"""
        d = math.hypot(x - s.c[0], y - s.c[1]) - max(s.T.x1 - s.T.x0, s.T.y1 - s.T.y0) / 2; return (3.0 if d < 22 else 5.0 if d < 55 else 9.0 if d < 100 else 18.0 if d < 200 else 60.0 if d < 500 else 260.0)

    def net(s):
        L = [l for _, g, _ in s.flat for l in lines(g)]; A = s.H.foot; extra = [A.buffer(d, join_style="mitre").exterior for d in (.28, .8, 1.7)]; Z = box(*[v for v in s.T.zone.bounds]); extra += [l for r in (300,) for l in [Point(s.c).buffer(r, quad_segs=6).exterior]]
        N = shapely.union_all(L + [shapely.set_precision(LineString(e.coords), G) for e in extra], grid_size=G); seg = []
        for l in lines(N):
            c = np.array(l.coords); out = [c[0]]
            for a, b in zip(c, c[1:]): m = (a + b) / 2; n = max(1, int(math.ceil(math.dist(a, b) / s.step(*m) - 1e-6))); out += [a + (b - a) * i / n for i in range(1, n + 1)]
            seg.append(LineString(np.round(out, 4)))
        tree = STRtree([g for _, g, _ in s.flat]); s.faces = []; s.lost = 0.0; hole = s.H.foot.buffer(-.12, join_style="mitre").buffer(1e-3)
        for f in polygonize(seg):
            p = f.representative_point(); i = tree.query(p, "within")
            if not len(i):                                                                                   # the hole under the house, or a sliver of less than a millimetre between two rounded lines: belongs to the shape beside it
                if hole.contains(p): continue
                i, d = tree.query_nearest(p, return_distance=True); s.lost += f.area if d[0] > .02 else 0
            c, g, k = s.flat[int(min(i))]; s.faces.append((c, f, k))
        s.faces.sort(key=lambda q: (q[1].bounds, q[0]))

    # ------------------------------------------------------------------ colours
    def albedo(s, cls, x, y, k, mat):
        T = s.T; base = np.array(QUIET[k["tone"]][1] if cls == "quiet" else CLASS[cls][2]); n = len(x); one = lambda v: np.repeat(np.asarray(v, float)[None], n, 0); f = 1 + .07 * fbm(x, y, .16, 3, 11) + .05 * noise(x, y, .9, 12); c = one(base) * f[:, None]; p = shapely.points(x, y)
        far = lambda c, a, b: c + (one(SKY) - c) * smooth(a, b, np.hypot(x - s.c[0], y - s.c[1]))[:, None]
        if cls in ("road", "strip", "lot"):
            d = shapely.distance(s.rim, p); dust = .55 * np.exp(-d / .35) * (.6 + .4 * noise(x, y, .5, 21)); c = c * (1 + .10 * noise(x, y, .045, 22))[:, None]; c += (one((.21, .185, .15)) - c) * np.clip(dust, 0, 1)[:, None]
            if cls == "road":
                for q in T.streets:                                                                          # tyres darken the middle of every lane
                    if T.away(q) > NEAR: continue
                    u = q.aside(x, y); w = np.exp(-((u - q.half / 2) / .95) ** 4) * (u < q.half); c = c * (1 - .13 * w)[:, None]
        elif cls == "lawn": t = fbm(x, y, .12, 3, 31); c = c * (1 + .16 * t)[:, None]; dry = np.clip(.30 * noise(x, y, .07, 32) + .04, 0, .4); c += (one((.17, .145, .07)) - c) * dry[:, None]
        elif cls in ("walk", "drive", "pave", "plaza", "belt", "path"): c = c * (1 - .10 * smooth(-.1, .7, noise(x, y, .35, 41)))[:, None]; c = c * (1 + .06 * (rnd(np.floor(x / 14).astype(int), np.floor(y / 14).astype(int), 43) - .5))[:, None]
        elif cls == "yard": t = np.clip(.5 + .8 * fbm(x, y, .09, 3, 51), 0, 1); c += (one((.13, .125, .055)) - c) * (.55 * t)[:, None]
        elif cls == "quiet": c = far(c * (1 + .12 * fbm(x, y, .02, 2, 61))[:, None], 180, SEEN)
        elif cls == "avenue": c = far(c, 200, SEEN)
        elif cls == "plain": c = c * (1 + .10 * fbm(x, y, .004, 3, 62) * (1 - smooth(500, 1400, np.hypot(x - s.c[0], y - s.c[1]))))[:, None]
        return np.clip(c / s.mean(mat), 0, 1)

    _m = {}
    def mean(s, mat):
        if not s._m: s._m.update({k: np.maximum(v["avg"], 1e-4) for k, v in json.loads((HOME / "data/materials.json").read_text()).items() if isinstance(v, dict) and v.get("avg")})
        return s._m[mat]

    def shade(s, cls, x, y):
        """contact shadow: along the house, at the foot of kerbs, in beds"""
        p = shapely.points(x, y); a = np.full(len(x), 1.0)
        if cls in ("quiet", "avenue", "plain"): return a
        d = shapely.distance(s.H.foot, p); a *= .42 + .58 * smooth(-.05, 1.8, d); u = shapely.contains(s.H.all, p); a *= np.where(u, .80 + .2 * smooth(3, 6, s.H.first - s.H.ground["ffl"]), 1)
        if cls in ("road", "strip", "lot", "bay"): a *= .74 + .26 * smooth(0, .45, shapely.distance(s.rim, p))
        for h in s.near_houses(x, y): a *= .5 + .5 * smooth(0, 1.4, shapely.distance(h, p))
        return a

    def near_houses(s, x, y):
        if not hasattr(s, "_t"): s._h = [h["poly"] for h in s.T.houses]; s._t = STRtree(s._h) if s._h else None
        return [s._h[i] for i in s._t.query(box(min(x) - 1.5, min(y) - 1.5, max(x) + 1.5, max(y) + 1.5))] if s._t else []

    # ------------------------------------------------------------------ mesh
    def mesh(s):
        edge = defaultdict(list); key = lambda q: (round(q[0] * 1e4), round(q[1] * 1e4)); s.area = defaultdict(float); up = np.array([0, 0, 1.0])
        for i, (cls, f, k) in enumerate(s.faces):
            node, mat, *_ = CLASS[cls]; mat = QUIET[k["tone"]][0] if cls == "quiet" else mat; ring = np.array(f.exterior.coords)[:-1]; holes = [np.array(r.coords)[:-1] for r in f.interiors]; x0, y0, x1, y1 = f.bounds; h = s.step((x0 + x1) / 2, (y0 + y1) / 2) * (1.0 if cls in ("lawn", "road", "walk", "plaza", "yard") else 1.4); inner = None
            if min(x1 - x0, y1 - y0) > 1.3 * h and cls not in ("under", "plain", "avenue"):
                g = np.stack(np.meshgrid(np.arange(math.floor(x0 / h) * h, x1, h), np.arange(math.floor(y0 / h) * h, y1, h)), -1).reshape(-1, 2) + .13 * h; q = f.buffer(-.38 * h); inner = g[shapely.contains_xy(q, g[:, 0], g[:, 1])] if not q.is_empty else None
            try: V, F = poly_mesh(ring, holes, inner)
            except Exception as e: raise SystemExit(f"ground: a {cls} of {f.area:.2f} m2 at {f.centroid.coords[0]} cannot be meshed: {e}")
            if not len(F): continue
            x, y = V[:, 0], V[:, 1]; z = np.asarray(s.z(cls, x, y, k), float); P = np.c_[x, y, z]; q = P[F]; n = np.cross(q[:, 1] - q[:, 0], q[:, 2] - q[:, 0]); N = np.zeros_like(P)
            for j in range(3): np.add.at(N, F[:, j], n)
            N /= np.maximum(np.linalg.norm(N, axis=1, keepdims=True), 1e-9); a = math.radians(k.get("turn", 0)); uv = np.c_[x * math.cos(a) + y * math.sin(a), -x * math.sin(a) + y * math.cos(a)]
            s.S(f"site/{node}", mat).add(P, F, N, uv, np.c_[s.albedo(cls, x, y, k, mat), s.shade(cls, x, y)]); s.area[cls] += f.area
            for r in (f.exterior, *f.interiors):
                c = np.array(r.coords)
                for u, v in zip(c[:-1], c[1:]): edge[tuple(sorted((key(u), key(v))))].append(i)
        s.faces_up(edge)

    def faces_up(s, edge):
        """upright faces where two surfaces of different height meet on a line; a skirt where the ground ends (round the hole below the house)"""
        s.kerbs = 0; s.open = 0; s.steps = []
        for (u, v), who in sorted(edge.items()):
            a, b = np.array(u) / 1e4, np.array(v) / 1e4; X, Y = np.array([a[0], b[0]]), np.array([a[1], b[1]]); L = float(np.hypot(*(b - a)))
            if L < 1e-3: continue
            if len(who) == 1: s.open += L; continue
            (ca, fa, ka), (cb, fb, kb) = (s.faces[i] for i in who[:2]); za, zb = np.asarray(s.z(ca, X, Y, ka), float), np.asarray(s.z(cb, X, Y, kb), float)
            if np.abs(za - zb).max() < 2e-3 or ca == cb and ca in ("plain", "avenue"): continue
            if (za - zb).sum() < 0: (ca, fa, za), (cb, fb, zb) = (cb, fb, zb), (ca, fa, za)
            m = (a + b) / 2; n = np.array([b[1] - a[1], a[0] - b[0]]) / L
            if fa.contains(Point(m + n * .004)): n = -n
            t = np.array([-n[1], n[0]]); p, q = (a, b) if (b - a) @ t > 0 else (b, a); (z0, z1), (w0, w1) = (za, zb) if p is a else (za[::-1], zb[::-1]); mat = CLASS[ca][4] or "site_concrete"; node = "site/far" if ca in ("quiet", "avenue", "plain") else "site/curbs"
            if ca in ("walk", "kerb") and cb in ("road", "strip", "white"):
                mat = s.kerb_paint(m)
            r = float(p @ t); base = np.array(CLASS[ca][2] if mat not in ("curb_red", "curb_white") else s.mean(mat)); c = np.clip(base / s.mean(mat), 0, 1); foot, top = np.r_[c * .8, .55], np.r_[c, .95]
            s.S(node, mat).quads([[(*p, w0), (*q, w1), (*q, z1), (*p, z0)]], [[(r, w0), (r + L, w1), (r + L, z1), (r, z0)]], np.array([[foot, foot, top, top]]), np.repeat(np.array([[[*n, 0.0]]]), 4, 1)); s.kerbs += 1; s.steps.append((float(np.abs(za - zb).max()), ca, cb))

    def border(s):
        """length of the edges that must be open: the outer border and the hole under the house"""
        return Point(s.c).buffer(FAR, quad_segs=16).exterior.length + s.H.foot.buffer(-.12, join_style="mitre").exterior.length

    def kerb_paint(s, m):
        """red and white blocks where nobody may stop: beside crossings"""
        near = min((math.dist(m, c["street"].at(c["t"], o)) for c in s.T.crossings for o in (c["street"].half, -c["street"].half)), default=99); return "curb_stone" if near > 11 else ("curb_red", "curb_white")[int(math.floor(m[0] + m[1])) % 2]

    def save(s):
        other(); x0, y0, x1, y1 = s.T.zone.bounds; n = 30.0; name = "site_ground"; f = ROOT / f"assets/geo/{name}.glb"; f.parent.mkdir(parents=True, exist_ok=True)
        rep, mb = s.S.save(f, grid=(x0, y0, n, max(1, math.ceil((x1 - x0) / n)), max(1, math.ceil((y1 - y0) / n)), s.c), whole=("site/far",)); return dict(file=name, by={k: sum(r[1] for r in rep if r[0].split("@")[0] == f"site/{k}") for k in sorted({q[0] for q in CLASS.values()})}, triangles=sum(r[1] for r in rep), nodes=len(rep), mb=round(mb, 2), holes=round(s.lost, 3), open=round(s.open - s.border(), 2))
