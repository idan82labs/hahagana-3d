"""The plan of the surroundings, by rules, from the outline of the house: plot, streets, blocks, planting, parking, neighbours. Only shapes, no heights and no meshes.

    T = Town(House())      T.canvas = [(class, polygon, {…})], later ones lie on top; T.streets, T.houses, T.beds, T.lawns, T.pits, T.bays, T.lanes, T.open …

How it is laid out: the house stands on a plot with a front (6.5 to 8.5 m) towards every street, a parking lot on the parking sides and gardens on the others. Around the plot runs a net of
streets in line with the house. The side of the best corner stays open (a small park), so that the opening view has air: nobody builds, plants a high tree or puts a lamp into `T.air`.
Every number below is a rule in metres; nothing refers to a place in a particular building.
"""
from base import *                                                                                          # noqa: F401,F403

WALK, LANE, SIDE_LANE, KERB, EDGE = 4.0, 3.5, 3.2, .16, .10                                                  # pavement, lanes of the main and the other streets, kerbstone, edging of beds
FRONT, DOOR_FRONT, GARDEN, BELT, SIDE_BELT = 6.5, 9.0, 7.0, 3.2, 2.0                                         # house to pavement, the same with the main door, gardens, paving in front of the façade, paving on the other sides
BAY_W, BAY_L, AISLE, STRIP, SCREEN = 2.5, 5.0, 6.0, 2.2, 1.5                                                 # parking bays, way between them, bays along the kerb, planting around a lot
RADIUS, NEAR, SEEN, FAR = 5.0, 150.0, 460.0, 2800.0                                                          # kerb radius at junctions; half width of the ground with all details, of streets and boxes, of plain ground
CROSS, PLACE = 4.0, 2.4                                                                                      # width of a crossing, radius of a place to sit


def sweep(g, v):
    """what a shape covers when it is pushed along v"""
    return merge([g, *[poly([a, b, (b[0] + v[0], b[1] + v[1]), (a[0] + v[0], a[1] + v[1])]) for q in polys(g) for a, b in zip(q.exterior.coords, q.exterior.coords[1:]) if abs((b[0] - a[0]) * v[1] - (b[1] - a[1]) * v[0]) > 1e-6]])


class Street:
    """straight street along `axis` ("x" or "y") with its middle at c: w = carriageway, walk = pavements on the lower and the upper side"""
    def __init__(s, name, axis, c, w, walk=(3.0, 3.0), main=False, own=None): s.id, s.axis, s.c, s.w, s.walk, s.main, s.own = name, axis, float(c), float(w), walk, main, own
    def strip(s, a, b, lo=-SEEN, hi=SEEN):
        """what lies between the offsets a and b from the middle, from lo to hi along the street"""
        return box(lo, s.c + a, hi, s.c + b) if s.axis == "x" else box(s.c + a, lo, s.c + b, hi)
    def at(s, t, q): return (t, s.c + q) if s.axis == "x" else (s.c + q, t)
    half = property(lambda s: s.w / 2)
    # the same questions can be put to a street of the map (osm.py, Road): place along it, distance from its middle (signed like the offsets of `at`), direction, how a thing beside it is turned, offset of the lane
    def t_of(s, p): return p[0] if s.axis == "x" else p[1]
    def off(s, p): return (p[1] if s.axis == "x" else p[0]) - s.c
    def aside(s, x, y): return np.abs((y if s.axis == "x" else x) - s.c)
    def head(s, t=0): return 0.0 if s.axis == "x" else 90.0
    def face(s, t, at): return (180 if at > 0 else 0) if s.axis == "x" else (90 if at > 0 else -90)
    def lane(s, d): return -d * s.w / 4 if s.axis == "x" else d * s.w / 4
    def drives(s): return (1, s.lane(1), "up"), (-1, s.lane(-1), "down")                                      # direction along the street, offset, name of the path
    def ends(s, t, reach): return t - reach, t + reach
    def span(s, zone): b = zone.bounds; return (b[0], b[2]) if s.axis == "x" else (b[1], b[3])


class Town:
    def __init__(s, H):
        s.H, s.B = H, H.B; o = s.B.get("site") or {}; s.kind = o.get("kind", "plot"); s.street = [k for k in o.get("street") or ["S"] if k in SIDES] or ["S"]; s.parking = [k for k in o.get("parking") or [] if k in SIDES]; s.trees = int(o.get("trees", 14)); s.canvas, s.notes, s.asked, s.walls = [], [], [], True
        s.beds, s.lawns, s.pits, s.bays, s.houses, s.places, s.seats, s.free, s.drives, s.quiet, s.yards = ([] for _ in range(11)); s.x0, s.y0, s.x1, s.y1 = H.box; s.c = ((s.x0 + s.x1) / 2, (s.y0 + s.y1) / 2)
        s.corner(); s.margins(); s.net(); s.own_plot(); s.lots(); s.neighbours(); s.quarter(); s.markings()

    def rng(s, *a): return rng(s.H.id, "plot", *a)
    def paint(s, cls, g, **kw):
        g = areas(shapely.set_precision(g, G))
        if not g.is_empty and g.area > 1e-3: s.canvas.append((cls, g, kw))
        return g

    # ------------------------------------------------------------------ which corner is shown
    def corner(s):
        """A = street side with the main door, B = the side next to it that shows more: streets first, then sides without parking, then the longer and more glazed façade"""
        m = s.H.main; s.A = m["side"] if m and m["side"] in s.street else s.street[0]; show = dict.fromkeys(SIDES, 0.0)
        for l in s.H.levels:
            for f in s.H.plans[l["plan"]].get("facade", []):
                if l["role"] in ("office", "ground"): a, b = f["a"], f["b"]; L = math.dist(a, b); n = (b[1] - a[1], a[0] - b[0]); show[s.H.side(n)] += L * dict(curtain=1.0, recessed=.8, punched=.6).get(f.get("kind"), .6)
        nxt = [k for k in SIDES if k not in (s.A, OPPOSITE[s.A])]; glow = lambda k: math.cos(math.radians(s.H.compass(ang((-SIDES[k][0] - SIDES[s.A][0], -SIDES[k][1] - SIDES[s.A][1]))) - 290))      # the sky behind the house is brightest in the west-northwest after sunset
        s.show = {k: round((3 if k in s.street else 0) + (2 if k not in s.parking else 0) + show[k] / (max(show.values()) or 1) + .5 * glow(k), 3) for k in nxt}; s.Bs = max(nxt, key=lambda k: (s.show[k], k)); said = [k for k in str((s.B.get("site") or {}).get("corner") or "").upper() if k in SIDES]
        if len(said) == 2 and OPPOSITE[said[0]] != said[1] and said[0] != said[1]: s.A, s.Bs = said if said[0] in s.street or said[1] not in s.street else said[::-1]

    # ------------------------------------------------------------------ plot
    def margins(s):
        H, door = s.H, s.H.main; s.m = {}
        for k in SIDES:
            if k in s.street: s.m[k] = DOOR_FRONT if (door and door["side"] == k) or k == s.A else FRONT
            elif k in s.parking: s.m[k] = SIDE_BELT + SCREEN + 2 * BAY_L + AISLE + SCREEN
            else: s.m[k] = GARDEN
        far = [k for k in s.parking if k not in s.street and OPPOSITE[k] in s.street and not any(q in s.street for q in SIDES if q not in (k, OPPOSITE[k]))]; s.lane_side = None
        if far: s.lane_side = min((q for q in SIDES if q not in (far[0], OPPOSITE[far[0]])), key=lambda q: (q == s.Bs, q in s.parking)); s.m[s.lane_side] = max(s.m[s.lane_side], SIDE_BELT + 1.0 + AISLE + SCREEN)       # a lot behind the house: the way there runs along one side
        s.P = (s.x0 - s.m["W"], s.y0 - s.m["S"], s.x1 + s.m["E"], s.y1 + s.m["N"]); s.plot = shapely.set_precision(box(*s.P), G)

    # ------------------------------------------------------------------ net of streets
    def net(s):
        """one street on every side of the own block, more of them parallel to these as far as one can see"""
        r = s.rng("net"); H = s.H.top - s.H.ground["ffl"]; x0, y0, x1, y1 = s.P; side = {}; s.wide = {}
        for k in SIDES:
            ax = "y" if SIDES[k][0] else "x"; up = SIDES[k][0] + SIDES[k][1] > 0; edge = {"S": y0, "N": y1, "W": x0, "E": x1}[k]; main = k == s.A; w = 2 * (LANE if main else SIDE_LANE)
            if k in s.street: gap, near = 0.0, WALK
            elif k == s.Bs: gap, near = float(np.clip(.75 * H + .15 * (s.x1 - s.x0 if ax == "y" else s.y1 - s.y0), 18, 32)), 3.0                 # the open side
            else: gap, near = float(r.uniform(27, 33)), 3.0
            s.wide[k] = gap; c = edge + (gap + near + w / 2) * (1 if up else -1); side[k] = Street(f"st_{k}", ax, c, w, ((near, 3.0) if up else (3.0, near)), main, k)
        s.side = side; s.streets = list(side.values()); R = SEEN + 40
        for k in SIDES:
            q, up, c = side[k], 1 if sum(SIDES[k]) > 0 else -1, side[k].c; i = 0; mid = s.c[0 if q.axis == "y" else 1]
            while abs(c - mid) < R: c += up * float(r.uniform(58, 74) if q.axis == "y" else r.uniform(52, 64)); i += 1; s.streets.append(Street(f"st_{k}{i}", q.axis, c, 2 * SIDE_LANE, (2.6, 2.6)))
        s.streets = [q for q in s.streets if abs(q.c - s.c[0 if q.axis == "y" else 1]) < SEEN + 20]; X, Y = ([q for q in s.streets if q.axis == a] for a in "yx"); X.sort(key=lambda q: q.c); Y.sort(key=lambda q: q.c); s.X, s.Y = X, Y
        lim = lambda L, m: (max((q.c - q.half - 3 for q in L if q.c < m - .72 * NEAR), default=m - NEAR), min((q.c + q.half + 3 for q in L if q.c > m + .72 * NEAR), default=m + NEAR)); (a0, a1), (b0, b1) = lim(X, s.c[0]), lim(Y, s.c[1]); s.zone = shapely.set_precision(box(a0, b0, a1, b1), G); s.blocks = []
        for a, b in zip(X, X[1:]):
            for c, d in zip(Y, Y[1:]): s.blocks.append(dict(i=(X.index(a), Y.index(c)), outer=box(a.c + a.half, c.c + c.half, b.c - b.half, d.c - d.half), inner=box(a.c + a.half + a.walk[1], c.c + c.half + c.walk[1], b.c - b.half - b.walk[0], d.c - d.half - d.walk[0]), around=(a, b, c, d)))
        s.own = next(b for b in s.blocks if b["outer"].contains(Point(s.c)))
        for b in s.blocks: b["near"] = s.zone.contains(b["outer"]); b["round"] = shapely.set_precision(b["outer"].buffer(-RADIUS).buffer(RADIUS, quad_segs=5), G)
        near = [b for b in s.blocks if b["near"]]; s.near = near
        # what lies at the level of the road: carriageways and the bays along the kerb of the side streets and of the far side of the main street
        s.kerb_bays()
        s.paint("road", s.zone.difference(merge([b["round"] for b in near])).union(merge([g for g, _ in s.strips])))
        for g, q in s.strips: s.paint("strip", g)
        low = merge([s.zone.difference(merge([b["round"] for b in near])), *[g for g, _ in s.strips]]); s.low = low
        ring = low.buffer(KERB, quad_segs=5, join_style="mitre").difference(low); s.paint("walk", s.zone.difference(low)); s.paint("kerb", ring.intersection(s.zone))
        for b in near:                                                                                       # behind bays along the kerb the whole side of the block steps back
            e = list(b["inner"].bounds)
            for i, q in enumerate(b["around"]):
                if any(k[0] == q.id for k in b.get("cut", [])): e[(0, 2, 1, 3)[i]] = q.c + (q.half + max(q.walk[1 - i % 2], STRIP + 2.0)) * (1 if i % 2 == 0 else -1)
            b["inner"] = box(*e); s.paint("yard", b["inner"], block=b["i"])

    def kerb_bays(s):
        """bays along the kerb: far side of the main street and both sides of the other near streets, away from junctions, crossings and the own front"""
        s.strips = []; r = s.rng("strips")
        for b in s.near:
            for q, up in zip(b["around"], (1, 1, 1, 1)):
                at = 1 if q in b["around"][:1] + b["around"][2:3] else -1                                      # +1: the block lies on the upper side of this street
                own = b is s.own; walk = q.walk[1] if at > 0 else q.walk[0]
                if own and q.own in s.street and not (q.own in s.parking) or (not own and r.random() < .25) or (own and q.own not in s.parking and r.random() < .5): continue
                x0, y0, x1, y1 = b["outer"].bounds; lo, hi = (x0, x1) if q.axis == "x" else (y0, y1); n = int((hi - lo - 2 * 11.0) / 5.8)
                if n < 2: continue
                m = (lo + hi) / 2; a, e = q.half * at, (q.half + STRIP) * at; g = q.strip(min(a, e), max(a, e), m - n * 2.9, m + n * 2.9)
                if not s.zone.contains(g): continue
                s.strips.append((g, q)); 
                for i in range(n): t = m + (i - (n - 1) / 2) * 5.8; x, y = q.at(t, (q.half + STRIP / 2) * at); s.bays.append(dict(p=(x, y), rot=(-90 if at < 0 else 90) if q.axis == "x" else (0 if at > 0 else 180), kind="kerb", w=STRIP, l=5.8, street=q.id))
                b["cut"] = b.get("cut", []) + [(q.id, at)]

    # ------------------------------------------------------------------ the own plot
    def strip_of(s, k, a, b, lo=None, hi=None):
        """part of the plot on side k between the distances a and b from the house's bounding box, from lo to hi along the side"""
        x0, y0, x1, y1 = s.H.box; P = s.P
        if k in "SN": lo, hi = P[0] if lo is None else lo, P[2] if hi is None else hi; return box(lo, y0 - b, hi, y0 - a) if k == "S" else box(lo, y1 + a, hi, y1 + b)
        lo, hi = P[1] if lo is None else lo, P[3] if hi is None else hi; return box(x0 - b, lo, x0 - a, hi) if k == "W" else box(x1 + a, lo, x1 + b, hi)

    def along(s, k, p): return p[0] if k in "SN" else p[1]
    def deep(s, k):
        """how far the own ground reaches from the house towards the pavement; real streets (osm.py) are not parallel to the house"""
        return s.m[k]
    def clip(s, g): return g
    def fits(s, g): return True
    def spot(s, k, t, d):
        """point beside side k: t along the side, d metres in front of the bounding box"""
        x0, y0, x1, y1 = s.H.box; return {"S": (t, y0 - d), "N": (t, y1 + d), "W": (x0 - d, t), "E": (x1 + d, t)}[k]

    def inset(s, k, p):
        """how far a point lies behind the edge of the bounding box on side k"""
        x0, y0, x1, y1 = s.H.box; return {"S": p[1] - y0, "N": y1 - p[1], "W": p[0] - x0, "E": x1 - p[0]}[k]

    def own_plot(s):
        H = s.H; A = H.all; s.hard = [A]; s.paint("lawn", s.plot, own=True); belt = merge([A.buffer(SIDE_BELT, join_style="mitre")] + [A.buffer(BELT, join_style="mitre").intersection(s.strip_of(k, -500, BELT + .01)) for k in s.street]).intersection(s.plot); s.belt = belt; s.ways = [belt]
        for d in H.doors:                                                                                    # a way from every door to the street or to the belt
            k = d["side"]; w = max(3.0, d["w"] + 2.6) if d["main"] else max(1.8, d["w"] + .8); t = s.along(k, d["c"])
            i = s.inset(k, d["c"])
            if k in s.street or d["main"]: s.ways.append(s.strip_of(k, -i, s.deep(k), t - w / 2, t + w / 2).intersection(s.plot)); s.free.append(s.strip_of(k, -i, s.deep(k) + (WALK if k in s.street else 0), t - w / 2, t + w / 2))
            s.free.append(Point(d["c"][0] + d["n"][0] * 1.6, d["c"][1] + d["n"][1] * 1.6).buffer(max(1.6, d["w"] * .8)))
        for k in s.parking:                                                                                  # from the rear doors to the lot; doors deep in a yard share one way
            D = [(s.inset(k, d["c"]), s.along(k, d["c"]), d) for d in H.doors if d["side"] == k and k not in s.street]; m = s.c[0 if k in "SN" else 1]; far = [q for q in D if q[0] > 3]
            for i, t, d in [q for q in D if q[0] <= 3] + ([min(far, key=lambda q: abs(q[1] - m))] if far else []): w = max(1.8, d["w"] + .8) / 2; g = s.strip_of(k, -i, SIDE_BELT + SCREEN, t - w, t + w).difference(A); s.ways.append(g); s.free.append(g)
        for k in s.street: s.front(k)
        s.lot_ground = []; [s.lot(k) for k in s.parking if k not in s.street]; [s.beside(k) for k in SIDES if k not in s.street]
        paved = merge(s.ways).difference(merge(s.lot_ground)); s.paint("plaza", paved, own=True); s.paved = paved; s.paint("belt", A.buffer(1.2, join_style="mitre").intersection(paved), own=True)
        for b in s.beds: s.paint("edge", b["poly"]); b["soil"] = s.paint("bed", b["poly"].buffer(-EDGE, join_style="mitre"), bed=b["id"])
        s.gardens(); s.free_zone = merge(s.free)

    def front(s, k):
        """between the paving at the façade and the pavement: beds with gaps, the terrace of the café, a wide opening at the main door"""
        r = s.rng("front", k); m = s.m[k]; x0, y0, x1, y1 = s.H.box; lo, hi = (x0, x1) if k in "SN" else (y0, y1); a, b = BELT + .2, m - 1.6; taken = []
        n = SIDES[k]; s.ways += [s.strip_of(k, -200, s.deep(k), lo, hi).difference(sweep(s.H.all, (-n[0] * 300, -n[1] * 300))).intersection(s.plot), s.clip(s.strip_of(k, 0, s.deep(k), lo - 1.0, hi + 1.0))]       # all that lies before the house is paved, the beds lie in it
        for d in s.H.doors:
            if d["side"] == k: t = s.along(k, d["c"]); w = d["w"] / 2 + (2.6 if d["main"] else 1.1); taken.append((t - w, t + w))
        for d in [d for d in s.H.doors if d["side"] == k and d["cafe"]][:1]:                                  # tables beside the café's door
            t = s.along(k, d["c"]); w = 3.4; c = t + (d["w"] / 2 + 1.0 + w) * (1 if t < (lo + hi) / 2 else -1); taken.append((c - w - .4, c + w + .4)); s.seats.append(dict(side=k, a=c - w, b=c + w, d=(1.0, min(m - 2.2, 5.4)), poly=s.strip_of(k, 1.0, min(m - 2.2, 5.4), c - w, c + w)))
        t, i = lo + .6, 0
        while t < hi - 2.2:
            w = float(r.uniform(4.5, 8.0)); e = min(t + w, hi - .6)
            hit = [q for q in taken if q[0] < e and q[1] > t]
            if hit:
                q = min(hit, key=lambda q: q[0])
                if q[0] - t < 2.4: t = q[1]; continue
                e = q[0]
            if e - t > 2.2 and b - a > .9:
                g = s.strip_of(k, a, b, t, e); q = dict(id=f"front_{k}{i}", poly=shapely.set_precision(g.buffer(-.25).buffer(.25, quad_segs=3), G), kind="front", side=k, seat=r.random() < .55); i += 1; s.fits(q["poly"]) and s.beds.append(q)
            t = e + float(r.uniform(1.8, 2.6))

    def beside(s, k):
        """planting along a side of the house without a street: strips of 1.4 m beyond the paving, with gaps, never in front of a door"""
        r = s.rng("beside", k); A = s.H.all; x0, y0, x1, y1 = s.H.box; lo, hi = (x0, x1) if k in "SN" else (y0, y1); d = SIDE_BELT + (SCREEN if k in s.parking else 1.7); no = merge([g.buffer(.25) for g in s.lot_ground] + [f.buffer(.3) for f in s.free] + [b["poly"].buffer(1.0) for b in s.beds]); t, i = lo + .5, 0
        ring = s.clip(A.buffer(d - .1, join_style="mitre").difference(A.buffer(SIDE_BELT + .12, join_style="mitre")).intersection(s.strip_of(k, -4, d, lo - 1, hi + 1)).difference(no))
        while t < hi - 2:
            e = min(t + float(r.uniform(5, 9)), hi - .5); g = ring.intersection(s.strip_of(k, -30, d + 1, t, e)); q = next((q for q in polys(shapely.set_precision(g.buffer(-.45).buffer(.45, quad_segs=2), G), 2.0)), None)
            if q is not None: s.beds.append(dict(id=f"side_{k}{i}", poly=q, kind="side", side=k)); i += 1
            t = e + float(r.uniform(1.6, 2.6))

    def lot(s, k):
        """parking lot on side k: planting, bays, aisle, bays, planting; its way out leads to a street"""
        H = s.H; P = s.P; a0 = SIDE_BELT + SCREEN; x0, y0, x1, y1 = H.box; ends = {"E": "SN", "W": "SN", "S": "WE", "N": "WE"}[k]; out = next((q for q in ends if q in s.street), None); lo, hi = (P[1], P[3]) if k in "EW" else (P[0], P[2]); r = s.rng("lot", k)
        lo2, hi2 = lo + (SCREEN + .5 if ends[0] in s.street else SCREEN), hi - (SCREEN + .5 if ends[1] in s.street else SCREEN)
        if out: aisle = s.strip_of(k, a0 + BAY_L, a0 + BAY_L + AISLE, lo if out == ends[0] else lo2, hi if out == ends[1] else hi2)
        else:                                                                                                # behind the house: the way there along `lane_side`
            q = s.lane_side or ends[0]; aisle = s.strip_of(k, a0 + BAY_L, a0 + BAY_L + AISLE, lo2, hi2); d0 = s.m[q] - SCREEN - AISLE; way = s.strip_of(q, d0, d0 + AISLE); up = OPPOSITE[k]; far = s.strip_of(k, a0 + BAY_L, a0 + BAY_L + AISLE).bounds; w = way.bounds
            way = box(w[0], w[1], w[2], far[3]) if k == "N" else box(w[0], far[1], w[2], w[3]) if k == "S" else box(w[0], w[1], far[2], w[3]) if k == "E" else box(far[0], w[1], w[2], w[3]); aisle = merge([aisle, way]); out = up
        rows = []; n = int((hi2 - lo2 - .4) / BAY_W); keep = []
        for d, turn in ((a0, 0), (a0 + BAY_L + AISLE, 180)):
            row = s.strip_of(k, d, d + BAY_L, lo2, hi2); m = (lo2 + hi2) / 2; cells = []
            for i in range(n):
                t = m + (i - (n - 1) / 2) * BAY_W; g = s.strip_of(k, d, d + BAY_L, t - BAY_W / 2, t + BAY_W / 2)
                if (i + (0 if d == a0 else 3)) % 6 == 5 or i in (0, n - 1) and n > 8: keep.append(dict(poly=shapely.set_precision(g.buffer(-.45).buffer(.45, quad_segs=3), G), p=g.centroid.coords[0])); continue          # green island with a tree
                c = g.centroid.coords[0]; inw = SIDES[k]; rot = ang(inw) - 90 + (180 if d == a0 else 0); cells.append(g); s.bays.append(dict(p=c, rot=rot, kind="lot", w=BAY_W, l=BAY_L, lot=k, no=len(cells)))
            rows += cells
        ground = merge([aisle] + rows).difference(H.all.buffer(SIDE_BELT * .5)); s.lot_ground.append(ground); s.lotland = s.lotland + [(k, aisle, rows)] if hasattr(s, "lotland") else [(k, aisle, rows)]
        s.paint("lot", merge([aisle]).intersection(s.plot)); s.paint("bay", merge(rows))
        for i, q in enumerate(keep): s.beds.append(dict(id=f"isle_{k}{i}", poly=q["poly"], kind="isle", side=k, tree=q["p"]))
        s.paint("kerb", ground.buffer(.14, join_style="mitre").difference(ground).intersection(s.plot)); s.lot_out = out
        # way over the pavement
        if out in s.street:
            q = s.side[out]; g = aisle.bounds; along = out in "SN"; lo, hi = (g[0], g[2]) if along else (g[1], g[3])
            if len(polys(aisle)) and s.lane_side and OPPOSITE[k] == out: w = s.strip_of(s.lane_side, s.m[s.lane_side] - SCREEN - AISLE, s.m[s.lane_side] - SCREEN).bounds; lo, hi = (w[0], w[2]) if along else (w[1], w[3])
            s.apron(out, q, lo, hi)

    def apron(s, out, q, lo, hi):
        """where the cars cross the pavement"""
        at = -1 if sum(SIDES[out]) > 0 else 1; e = s.P[{"W": 0, "S": 1, "E": 2, "N": 3}[out]]; c = (e, q.c + q.half * at); g = box(lo, min(c), hi, max(c)) if q.axis == "x" else box(min(c), lo, max(c), hi); s.drives.append(dict(poly=g, street=q.id, lo=lo, hi=hi)); s.free.append(g.buffer(.6)); s.paint("drive", g)

    def gardens(s):
        """the sides without a street or a lot: hedge along the border, a few groups of shrubs, trees; behind the house a bench"""
        r = s.rng("gardens"); hard = merge([s.paved.buffer(.02), *[b["poly"] for b in s.beds], *[g.buffer(.2) for g in s.lot_ground]]); s.green = s.plot.difference(hard)
        for k in SIDES:
            if k in s.street: continue
            x0, y0, x1, y1 = s.P; w = 1.1; L = {"S": box(x0, y0, x1, y0 + w), "N": box(x0, y1 - w, x1, y1), "W": box(x0, y0, x0 + w, y1), "E": box(x1 - w, y0, x1, y1)}[k]
            if k == s.Bs and s.wide[k]: continue                                                             # towards the park there is no border
            for g in polys(s.clip(L).difference(merge([q.buffer(.3) for q in s.lot_ground] + [d["poly"] for d in s.drives])), .8): s.beds.append(dict(id=f"hedge_{k}", poly=g, kind="hedge", side=k)); s.paint("bed", g, bed=f"hedge_{k}"); s.beds[-1]["soil"] = g
        lawn = s.green.difference(merge([b["poly"] for b in s.beds if b["kind"] == "hedge"]))
        for g in polys(lawn, 70)[:2]:                                                                        # a yard wide enough gets a place to sit, joined to the paving
            c = shapely.maximum_inscribed_circle(g, .1); p = Point(c.coords[0]); s.free_zone = merge(s.free)
            if c.length < 3.8: continue
            keep = merge([b["poly"].buffer(.9) for b in s.beds]) if s.beds else Polygon(); ends = sorted((q for l in lines(cut(s.paved, keep)) for q in (l.interpolate(t) for t in np.arange(0, l.length, .5))), key=lambda q: (q.distance(p), q.x, q.y)); q = next((q for q in ends if not LineString([p, q]).buffer(.9).intersects(keep) or not LineString([p, q]).intersects(keep)), None)
            if q is None: continue
            v = unit((q.x - p.x, q.y - p.y)); q = LineString([p, (q.x + v[0] * .4, q.y + v[1] * .4)]); place = merge([p.buffer(PLACE, quad_segs=8), q.buffer(.8, cap_style="flat")]).intersection(g.buffer(.02)); s.paint("edge", place.buffer(EDGE).intersection(g)); s.paint("path", place); s.places.append(dict(p=p.coords[0], r=PLACE, open=ang((q.coords[1][0] - p.x, q.coords[1][1] - p.y)))); lawn = lawn.difference(place.buffer(.3))
        s.lawns += [g for g in polys(lawn, 2.0)]

    # ------------------------------------------------------------------ rest of the own block
    def lots(s):
        """what is left of the own block beside the plot: the open side becomes a small park, the others building plots"""
        I, P = s.own["inner"].bounds, s.P; s.park = None; s.building_plots = []; parts = {}
        for k in SIDES:
            if k in s.street: continue
            if k in "WE": lo, hi = I[1], I[3]; g = box(I[0], lo, P[0], hi) if k == "W" else box(P[2], lo, I[2], hi)
            else: g = box(P[0], P[3], P[2], I[3]) if k == "N" else box(P[0], I[1], P[2], P[1])
            g = g.intersection(s.own["inner"])
            if g.area > 40: parts[k] = g
        for k, g in parts.items():
            if k == s.Bs: s.park = g; s.make_park(k, g)
            else:
                x0, y0, x1, y1 = g.bounds; n = max(1, round((x1 - x0 if k in "NS" else y1 - y0) / 34))
                for i in range(n): f, e = i / n, (i + 1) / n; q = box(x0 + (x1 - x0) * f, y0, x0 + (x1 - x0) * e, y1) if k in "NS" else box(x0, y0 + (y1 - y0) * f, x1, y0 + (y1 - y0) * e); s.building_plots.append(dict(id=f"own_{k}{i}", poly=q, side=k, block=s.own))

    def make_park(s, k, g):
        """lawn, a way across, a round place with benches, groups of shrubs along the border"""
        r = s.rng("park"); x0, y0, x1, y1 = g.bounds; w, h = x1 - x0, y1 - y0; s.paint("lawn", g, park=True); n = SIDES[k]; A = SIDES[s.A]
        # the way goes on where the paving along the facade ends, and leads through the park to its far corner, gently bent
        front = {"S": y0, "N": y1, "W": x0, "E": x1}[s.A]; along = (lambda t, d: (x0 + w * t, front - A[1] * d)) if k in "WE" else (lambda t, d: (front - A[0] * d, y0 + h * t)); depth = h if k in "WE" else w; near = 1.0 if (k in "W") or (k == "S") else 0.0; far = 1 - near; hb = s.H.box; end = (hb[2 if sum(n) > 0 else 0] + n[0] * .9) if n[0] else (hb[3 if sum(n) > 0 else 1] + n[1] * .9); C0 = s.spot(s.A, end, BELT / 2); d0 = abs((C0[1] if k in "WE" else C0[0]) - front)
        C = np.array([C0, along(near + (far - near) * .25, d0), along(near + (far - near) * .62, depth * .55), along(far, depth * .74)]); t = np.linspace(0, 1, 33)[:, None]; B = (1 - t) ** 3 * C[0] + 3 * (1 - t) ** 2 * t * C[1] + 3 * (1 - t) * t ** 2 * C[2] + t ** 3 * C[3]; land = merge([g, s.green])
        c = tuple(B[18]); place = Point(c).buffer(3.3, quad_segs=10); way = merge([LineString(B).buffer(1.0, cap_style="flat", quad_segs=4), place]).intersection(land); s.paint("edge", way.buffer(EDGE).intersection(land)); s.paint("path", way); s.park_way, s.park_place = way, c; s.places.append(dict(p=c, r=3.3, open=None)); s.park_side = k
        # drifts of low plants beside the way and towards the street corner: round shapes, never on the way
        no = way.buffer(1.0); done = Polygon(); corner = np.array(along(far, 0)); inward = np.array(along(near, depth * .3)) - corner; spots = [corner + inward * f for f in (.16, .42)] + [B[i] + (np.array([-(B[i + 1] - B[i])[1], (B[i + 1] - B[i])[0]]) / max(np.hypot(*(B[i + 1] - B[i])), 1e-6)) * o for i, o in ((8, 3.6), (13, -3.8), (22, 4.6), (27, -4.0))]
        for i, c_ in enumerate(spots):
            v = np.array(vec(float(r.uniform(0, 360)))); m = merge([Point(c_ + v * t).buffer(float(r.uniform(1.3, 2.3)), quad_segs=6) for t in (-1.7, 0, 1.7)]); m = polys(shapely.set_precision(m.intersection(g.buffer(-.7)).difference(no).difference(done.buffer(2.0)).buffer(-.3).buffer(.3, quad_segs=3), G), 5)
            if m: s.beds.append(dict(id=f"park_{i}", poly=m[0], kind="park", side=k)); s.paint("edge", m[0]); s.beds[-1]["soil"] = s.paint("bed", m[0].buffer(-EDGE), bed=f"park_{i}"); done = merge([done, m[0]])
        green = lambda f: f.difference(way.buffer(.3)).difference(done.buffer(.3)); s.lawns = [q for f in s.lawns for q in polys(green(f), 2)] + polys(green(g), 2)

    def neighbours(s):
        s.make_air(); r = s.rng("houses")
        for q in s.building_plots: s.plot_house(q, near=True)
        for b in s.near:
            if b is s.own: continue
            x0, y0, x1, y1 = b["inner"].bounds; long_x = x1 - x0 >= y1 - y0; rows = 2 if min(x1 - x0, y1 - y0) > 40 else 1; n = max(1, round((x1 - x0 if long_x else y1 - y0) / float(r.uniform(23, 31)))); d = math.dist(b["inner"].centroid.coords[0], s.c)
            for j in range(rows):
                for i in range(n):
                    f, e, u, v = i / n, (i + 1) / n, j / rows, (j + 1) / rows; g = box(x0 + (x1 - x0) * f, y0 + (y1 - y0) * u, x0 + (x1 - x0) * e, y0 + (y1 - y0) * v) if long_x else box(x0 + (x1 - x0) * u, y0 + (y1 - y0) * f, x0 + (x1 - x0) * v, y0 + (y1 - y0) * e)
                    s.plot_house(dict(id=f"b{b['i'][0]}_{b['i'][1]}_{j}{i}", poly=g, block=b, side=("S" if j == 0 else "N") if long_x else ("W" if j == 0 else "E")), near=d < 95)

    def make_air(s):
        """what the opening view must see: from the place of the camera to the whole house. Trees above 4 m, lamps and houses keep out"""
        from eye import opening
        s.eye = opening(s.H, s); e = s.eye["eye"]; s.air = shapely.set_precision(merge([Point(e[:2]).buffer(2.5), s.H.all]).convex_hull.buffer(1.5), G)

    def plot_house(s, q, near):
        """one building plot: yard, house, wall or hedge towards the street, a place for cars"""
        r = s.rng("house", q["id"]); g = q["poly"]; x0, y0, x1, y1 = g.bounds; w, h = x1 - x0, y1 - y0; d = Point(s.c).distance(g); own = q["block"] is s.own; clear = g.difference(s.air)
        if clear.area < .45 * g.area: q["kind"] = "square"; s.paint("lawn", g, park=True); s.yards.append(q); return                                  # stands in the picture: stays green
        kind = str(r.choice(["apartments", "commercial", "public"], p=[.5, .4, .1])) if d < 75 else str(r.choice(["apartments", "commercial", "duplex", "house2"], p=[.5, .16, .16, .18])); small = kind in ("duplex", "house2", "house1"); back = 4.0 if own else float(r.uniform(3.0, 5.0)); side_gap = float(r.uniform(2.6, 4.0))
        a, b = min(w - 2 * side_gap, float(r.uniform(11, 14)) if small else float(r.uniform(15, 24))), min(h - 2 * back, float(r.uniform(9, 12)) if small else float(r.uniform(13, 19))); a, b = max(a, 8), max(b, 8); front = dict(S=(0, -1), N=(0, 1), W=(-1, 0), E=(1, 0))[q["side"]] if not own else (0, 0)
        cx, cy = (x0 + x1) / 2 + float(r.uniform(-.8, .8)), (y0 + y1) / 2 + float(r.uniform(-.8, .8)); cx += front[0] * max(0, (w - a) / 2 - back); cy += front[1] * max(0, (h - b) / 2 - back); f = box(cx - a / 2, cy - b / 2, cx + a / 2, cy + b / 2)
        if r.random() < .5 and not small: e = float(r.uniform(2, 4)); i = int(r.integers(4)); X, Y = [cx - a / 2, cx + a / 2][i % 2], [cy - b / 2, cy + b / 2][i // 2]; f = f.difference(box(min(X, X + (e if i % 2 == 0 else -e)), min(Y, Y + (e if i // 2 == 0 else -e)), max(X, X + (e if i % 2 == 0 else -e)), max(Y, Y + (e if i // 2 == 0 else -e))))       # a corner is cut out
        n = {"apartments": int(r.integers(3, 7)), "commercial": int(r.integers(2, 6)), "public": 2, "duplex": 2, "house2": 2, "house1": 1}[kind]
        if s.air.intersects(f): f = max(polys(f.difference(s.air)), key=lambda p: p.area, default=Polygon()); f = f if not f.is_empty and f.minimum_rotated_rectangle.area < 1.25 * f.area and f.area > 80 else Polygon()
        s.yards.append({**q, "kind": kind, "house": f, "near": near})
        ground = "pave" if kind in ("commercial", "public") else "lawn" if r.random() < .55 else "yard"; s.paint(ground, g, yard=q["id"])
        if not f.is_empty: s.houses.append(dict(id=q["id"], poly=shapely.set_precision(f, G), kind=kind, storeys=n, front=q["side"], near=near, d=round(d, 1))); s.paint("pave", f.buffer(1.1, join_style="mitre").intersection(g)); s.paint("under", f.buffer(-.15, join_style="mitre"))

    def quarter(s):
        """further out: only streets and plots in plain colours, and boxes for houses"""
        r = s.rng("quarter"); Z = box(s.c[0] - SEEN, s.c[1] - SEEN, s.c[0] + SEEN, s.c[1] + SEEN); s.boxes = []; s.outer = Z
        for b in s.blocks:
            if s.zone.contains(b["outer"]): continue
            g = b["outer"].intersection(Z).difference(s.zone)
            if g.is_empty: continue
            s.quiet.append(dict(poly=g, tone=int(r.integers(4)), id=b["i"])); x0, y0, x1, y1 = b["inner"].bounds; nx, ny = max(1, round((x1 - x0) / 25)), max(1, round((y1 - y0) / 25))
            for i in range(nx):
                for j in range(ny):
                    w, h = (x1 - x0) / nx, (y1 - y0) / ny; c = x0 + w * (i + .5) + float(r.uniform(-1, 1)), y0 + h * (j + .5) + float(r.uniform(-1, 1)); a, e = float(r.uniform(11, min(19, w - 5))), float(r.uniform(10, min(18, h - 5))); f = box(c[0] - a / 2, c[1] - e / 2, c[0] + a / 2, c[1] + e / 2); k = float(np.clip((math.dist(c, s.c) - 250) / 210, 0, 1))
                    if r.random() < .13 + .3 * k or not Z.contains(f) or f.buffer(1).intersects(s.zone) or s.air.intersects(f): continue
                    s.boxes.append(dict(poly=f, n=int(r.integers(2, 7)) if r.random() < .6 else int(r.integers(1, 3)), tone=int(r.integers(5))))

    # ------------------------------------------------------------------ paint on the road
    def markings(s):
        """crossings at the junctions next to the plot, stop lines, middle lines, bay lines; lanes for the traffic"""
        s.crossings = []; X = [q for q in s.X if abs(q.c - s.c[0]) < NEAR]; Y = [q for q in s.Y if abs(q.c - s.c[1]) < NEAR]; me = set(id(q) for q in s.side.values()); lines_ = []
        for v in X:
            for q in Y:
                if id(v) not in me and id(q) not in me: continue
                for st, other in ((q, v), (v, q)):
                    for up in (-1, 1):
                        t = other.c + up * (other.half + 1.2 + CROSS / 2)
                        if abs(t - s.c[0 if st.axis == "x" else 1]) > NEAR - 8 or math.dist((v.c, q.c), s.c) > 95: continue
                        s.crossings.append(dict(street=st, t=t, up=up)); n = int(st.w / 1.0)
                        for i in range(n): o = -st.w / 2 + (i + .5) * st.w / n; g = st.strip(o - .25, o + .25, t - CROSS / 2, t + CROSS / 2); s.paint("white", g)
                        e = t + up * (CROSS / 2 + 1.3); side = 1 if (st.axis == "x") == (up < 0) else -1                      # stop line on the half that drives towards the junction (traffic keeps right)
                        a, b = (-st.half + .15, -.15) if (up < 0) == (st.axis == "x") else (.15, st.half - .15); s.paint("white", st.strip(a, b, e - .2, e + .2)); lines_.append((st, e, up))
        for q in s.streets:
            along_x = q.axis == "x"; c = s.c[0 if along_x else 1]; gaps = sorted((o.c - o.half - 8.5, o.c + o.half + 8.5) for o in (s.X if along_x else s.Y)); near = [g for g in gaps if g[1] > c - NEAR and g[0] < c + NEAR]
            if abs(q.c - s.c[1 if along_x else 0]) > NEAR - 3: continue
            free = []; t = c - NEAR
            for a, b in near + [(c + NEAR, c + NEAR)]: free += [(t, a)] if a - t > 4 else []; t = max(t, b)
            for a, b in free:
                if q.main: n = int((b - a) / 6); [s.paint("white", q.strip(-.06, .06, a + (b - a) * (i + .25) / n, a + (b - a) * (i + .25) / n + 3.0)) for i in range(n)] if n else None
                else: n = int((b - a) / 9); [s.paint("white", q.strip(-.05, .05, a + (b - a) * (i + .3) / n, a + (b - a) * (i + .3) / n + 3.0)) for i in range(n)] if n and abs(q.c - s.c[1 if along_x else 0]) < 90 else None
        for g, q in s.strips:                                                                                # bays along the kerb: a line towards the lane and one between two cars
            x0, y0, x1, y1 = g.bounds; at = 1 if (y0 if q.axis == "x" else x0) > q.c else -1; lo, hi = (x0, x1) if q.axis == "x" else (y0, y1); n = round((hi - lo) / 5.8); a, b = sorted((q.half * at, (q.half + .1) * at)); s.paint("white", q.strip(a, b, lo + .1, hi - .1)); a, b = sorted((q.half * at, (q.half + STRIP - .05) * at)); [s.paint("white", q.strip(a, b, t - .05, t + .05)) for t in (lo + (hi - lo) * i / n for i in range(1, n))]
        s.own_lines()

    def own_lines(s):
        """lines between the bays of the own lot, the way out over the pavement, trees in the pavements"""
        for k, aisle, rows in getattr(s, "lotland", []):
            for g in rows: x0, y0, x1, y1 = g.bounds; [s.paint("white", l) for l in ((box(x0, y0 + .15, x1, y0 + .25) if i == 0 else box(x0, y1 - .05, x1, y1 + .05) for i in (0, 1)) if k in "EW" else (box(x0 - .05, y0, x0 + .05, y1), box(x1 - .05, y0, x1 + .05, y1)))]
        for d in s.drives: s.paint("drive", d["poly"])
        s.street_trees()

    def street_trees(s):
        """pits in the pavements, 1.2 m wide, .5 m from the kerb; lamps go between them (things.py)"""
        r = s.rng("pits"); stop = merge([s.free_zone, *[d["poly"].buffer(2.5) for d in s.drives], *[c["street"].strip(-20, 20, c["t"] - 4, c["t"] + 4) for c in s.crossings]])
        for b in s.near:
            for q in b["around"]:
                at = 1 if q in (b["around"][0], b["around"][2]) else -1; walk = q.walk[1] if at > 0 else q.walk[0]; own = b is s.own and q.own in s.street; x0, y0, x1, y1 = b["outer"].bounds; lo, hi = (x0, x1) if q.axis == "x" else (y0, y1); gap = 9.0 if own else 8.0; n = int((hi - lo - 2 * 12) / gap); off = (q.half + KERB + .45 + .6) * at
                if (q.id, at) in b.get("cut", []) or n < 1: continue
                for i in range(n):
                    t = (lo + hi) / 2 + (i - (n - 1) / 2) * gap; x, y = q.at(t, off); g = box(x - .6, y - .6, x + .6, y + .6)
                    if stop.intersects(g.buffer(.4)) or not s.zone.contains(g) or s.air.distance(Point(x, y)) < 1.5: continue          # no trees in the opening view: no pit either
                    s.pits.append(dict(p=(x, y), street=q.id, own=own, block=b["i"])); s.paint("edge", g); s.paint("bed", g.buffer(-.08, join_style="mitre"), pit=True)


    # ------------------------------------------------------------------ questions of the other modules
    def joint(s, q, t, d):
        """is this place of a street nearer than d to the edge of a street that crosses it?"""
        return any(abs(t - o.c) < o.half + d for o in (s.X if q.axis == "x" else s.Y))

    def away(s, q): return abs(q.off(s.c))
    def second(s, q):
        """another street with moving cars: the nearest one that runs beside the main street and does not cross it"""
        return sorted([o for o in s.streets if o.axis == q.axis and o is not q and abs(o.c - q.c) < 140], key=lambda o: abs(o.c - q.c))[:1]

    def plot_span(s, q): return (s.P[0], s.P[2]) if q.axis == "x" else (s.P[1], s.P[3])

    # ------------------------------------------------------------------ heights
    def level(s, x, y):
        """top of paving and kerbs: 2 cm below the floor at the house, then falling by 1 % towards the streets; everything else is measured from here"""
        d = shapely.distance(s.H.all, shapely.points(np.asarray(x, float), np.asarray(y, float))); z = s.H.ground["ffl"] - .02 - np.clip(.01 * (d - 1.5), 0, .16); return float(z) if np.ndim(z) == 0 else z
