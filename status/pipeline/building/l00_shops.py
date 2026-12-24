"""Shops of the ground floor: one character per tenant, picked by the name on the sign (see STYLE)."""
from shapely.ops import nearest_points
from l00_goods import *
from l00_lobby import behind, cover_rects, spread, touches

Z = round(FAC["sign_band"][0] - .045, 3)                     # shop ceilings, just below the panel that closes the sign band on the room side
STYLE = (("coffee mate", "mate"), ("mate", "mate"), ("sandwich", "sandwich"), ("exhibition", "show"), ("gallery", "gallery"), ("art", "gallery"), ("barley", "bar"), ("bree", "bar"), ("biscuit", "bakery"), ("bakery", "bakery"), ("coffee", "coffee"), ("cafe", "coffee"))
COUNTER, BACKBAR = ("cafe_counter", "roof_bar"), ("cafe_backbar",)


def style_of(r):
    t = r.label
    return next((s for k, s in STYLE if k in t), "store")


def foot(i):
    z = i.get("wd") or A.CAT.get(i["id"], {}).get("size", (.6, .6)); a = math.radians(i.get("rot", 0)); return box_at(np.array(i["p"], float), np.array([math.cos(a), math.sin(a)]), -z[0] / 2, z[0] / 2, -z[1] / 2, z[1] / 2)


class Shop:
    def __init__(s, C, r, items):
        s.C, s.r, s.items, g = C, r, list(items), C.g; s.area = g.free([r]); s.rnd = random.Random(sum(map(ord, r.id)))
        main = (r.d.get("front") or [None])[0]; fr = sorted(((touches(r.poly, [f]), k, f) for k, f in enumerate(C.curtain)), reverse=True, key=lambda q: (q[0] > .5 and q[2].facade.get("side") == main, q[0])); s.fronts = [f for w, _, f in fr if w > .5]; s.front = s.fronts[0] if s.fronts else None
        F = g.faces_of(r); s.cols, s.walls = [f for f in F if f.column and not f.column["facade"]], [f for f in F if not f.column]; s.u = s.front.n if s.front else np.array([0, 1.0]); s.v = s.front.t if s.front else np.array([1.0, 0]); s.o = s.front.a if s.front else np.array(r.poly.centroid.coords[0])
        s.back = [f for f in s.walls if f.n @ s.u < -.7]; s.side = [f for f in s.walls if f.n @ s.u >= -.7]; q = np.array([c for p in polys(s.area) for c in p.exterior.coords]) - s.o; s.x0, s.x1, s.dep = (q @ s.v).min(), (q @ s.v).max(), (q @ s.u).max()
        s.nobar = False; s.ang = math.degrees(math.atan2(s.u[1], s.u[0])); s.counter = next((i for i in s.items if i["id"] in COUNTER), None); s.fe = None; s.auto = not s.items
        s.doors = [s.at(f.x_of(d["p"]) + (f.a - s.o) @ s.v if f is s.front else 0, 0) if f is s.front else f.P(f.x_of(d["p"])) for d in g.facade_doors for f in s.fronts if d.get("facade") == f.facade["id"] and 0 < f.x_of(d["p"]) < f.L]
        s.taken = [foot(i) for i in s.items if not i["id"].startswith(("lamp", "menu", "gallery_painting", "sign", "wall_art", "rug"))]
        s.scr = [(w, strip(w)) for w in g.screens if r.poly.buffer(.01).covers(strip(w))]; s.taken += [q for _, q in s.scr]; s.trim = "bld_paint_gallery"
        if s.counter: s.fe = behind(C, s.counter["p"], s.counter.get("rot", 0), r, 6.0)
        if not s.fe and s.back: s.fe = s.pick()

    def at(s, x, d): return tuple(float(q) for q in s.o + s.v * x + s.u * d)
    def W(s, f, top=Z + .05): return Wall(s.C, f, top)

    def pick(s):
        """best piece of back wall for the counter: long, without doors, well visible"""
        best = None
        for f in s.back:
            for a, b in free_iv(Wall(s.C, f, Z), 0, f.L, .35):
                w = b - a; m = (a + b) / 2
                if best is None or min(w, 6) - .04 * float((np.array(f.P(m)) - s.o) @ s.u) > best[0]: best = (min(w, 6) - .04 * float((np.array(f.P(m)) - s.o) @ s.u), f, m, w)
        return (best[1], best[2], 1.3) if best else None

    # ------------------------------------------------------------ things that belong to every shop
    def edge(s, mat, h=.09):
        """edge of the ceiling behind the glass"""
        for f in s.C.curtain:
            g = LineString([tuple(f.a), tuple(f.b)]).buffer(.03).intersection(s.r.poly)
            for p in polys(g):
                X = [f.x_of(c) for c in p.exterior.coords]
                if max(X) - min(X) > .1: l = Loc(s.C.ceil, f.P(max(X), .003), f.rot + 180); rect(l, mat, 0, max(X) - min(X), Z, Z + h, 0)

    def spots(s, px, pd, keep=.45, rim="metal_black", r=.07, off=(0, 0), avoid=None):
        A_ = s.area.buffer(-keep); off_ = s.area.buffer(-.8); n = 0; x = math.ceil((s.x0 + .3) / px) * px + off[0]
        while x < s.x1:
            d = 1.1 + off[1]
            while d < s.dep:
                p = s.at(x, d); d += pd; q = off_.distance(Point(p)) if not off_.is_empty else 0
                if 0 < q < .4: c = nearest_points(off_, Point(p))[0]; p = np.array([c.x, c.y])                            # not right at a wall: the pool of light on it would burn out
                if A_.covers(Point(p)) and (avoid is None or not avoid.covers(Point(p))): s.C.spot(p, Z, r, "bld_spot_shop", rim); n += 1
            x += px
        return n

    def hang(s, id, pts, rot=0.0, z=Z, m=.45, k=1.0):
        for p in pts:
            if s.area.buffer(-m).covers(Point(p)) and all(q.distance(Point(p)) > .55 for _, q in s.scr): s.C.lamp(id, p, rot, z, ref=s.r.id, more=dict(s=k) if k != 1 else None)

    def tracks(s, ds, step=1.9, id="lamp_track_retail", rot=0.0, m=.35, low=None):
        """rows of track spots, ds behind the glass, aimed into the shop; low = (area, z[, snap]): below this area (timber baffles) they hang at z, snap puts
        them under a baffle that runs the same way. A track that would run into a column moves along its row"""
        a = math.radians(s.ang - 90 + rot); e = np.array([math.cos(a), math.sin(a)]); h = A.CAT[id]["size"][0] / 2; room = s.area.buffer(-.09, join_style=2)
        for d in ds:
            x = math.ceil((s.x0 + .9) / step) * step
            while x < s.x1 - .8:
                for q in (0, -.1, .1, -.2, .2, -.3, .3, -.4, .4):
                    p = np.array(s.at(x + q, d)); under = low is not None and low[0].covers(Point(p)); p = low[2](p) if under and len(low) > 2 else p; body = LineString([p - e * h, p + e * h]).buffer(.06, cap_style=3)
                    if s.area.buffer(-m).covers(Point(p)) and room.covers(body) and (not under or len(low) < 3 or low[0].covers(body)): s.C.lamp(id, p, s.ang - 90 + rot, low[1] if under else Z, ref=s.r.id); break
                x += step

    def copings(s, over=.0, h=.0):
        """closes the top of the free-standing walls"""
        for w, q in s.scr:
            a, b = np.array(w["a"], float), np.array(w["b"], float); L = math.dist(a, b); z = float(w["h"]); P = s.C.ceil if z > CUT else s.C.walls
            if h: block(Loc(P, a, math.degrees(math.atan2(*(b - a)[::-1]))), s.trim, -over, L + over, -w["t"] / 2 - over, w["t"] / 2 + over, z, z + h, .003, "x")
            else: down(P, s.trim, q, z, up=True)

    def service(s):
        """sprinklers, detector, camera, diffusers; what would sit under a lamp moves aside"""
        lamps = unary_union([foot(i) for i in s.C.items if i.get("ref") == s.r.id and i["id"].startswith("lamp_") and abs(i["z"] - Z) < .05]).buffer(.03); room = s.area.buffer(-.4)
        for i, p in enumerate(spread(s.area, 3.6, .8)[:14]):
            id = ("sprinkler", "diffuser_ac", "sprinkler", "smoke_detector", "cctv_dome")[i % 5]; p = np.array([p[0] + .31, p[1] + .23])
            if not room.covers(Point(p)): continue
            for q in [p] + [p + d * (s.v * math.cos(a) + s.u * math.sin(a)) for d in (.15, .3, .45, .6) for a in np.arange(8) * math.pi / 4]:
                if room.covers(Point(q)) and not foot(dict(id=id, p=q, rot=s.ang)).intersects(lamps): s.C.add(id, q, s.ang, Z, part="ceiling", ref=s.r.id); break

    def clear(s, f, d):
        """no furniture of the layout within d of a wall face"""
        g = box_at(np.array(f.P(0)), f.t, 0, f.L, -d, 0); return not any(g.intersects(foot(i)) for i in s.items if not i["id"].startswith(("lamp", "menu", "gallery_painting", "sign", "wall_art")))

    def stretch(s, f, d, need=2.6, m=.06):
        """longest piece (x0, x1) of a wall without doors and without furniture within d of it"""
        X = [(q[0] - .2, q[1] + .2) for q in f.openings]; g = box_at(np.array(f.P(0)), f.t, 0, f.L, -d, 0)
        for i in s.items:
            if not i["id"].startswith(("lamp", "menu", "gallery_painting", "sign", "wall_art", "rug")):
                for q in polys(g.intersection(foot(i))): x = [f.x_of(c) for c in q.exterior.coords]; X.append((min(x) - m, max(x) + m))
        a, b = max(intervals(0, f.L, X), key=lambda q: q[1] - q[0], default=(0, 0)); return (a, b) if b - a >= need else None

    def put(s, id, p, rot, m=.05, **k):
        """a piece where there is room for it"""
        q = (k.get("more") or {}).get("s", 1.0); z = [e * q for e in A.CAT.get(id, {}).get("size", (1, 1, 1))]; g = box_at(np.array(p, float), np.array([math.cos(math.radians(rot)), math.sin(math.radians(rot))]), -z[0] / 2, z[0] / 2, -z[1] / 2, z[1] / 2) if abs(z[0] - z[1]) > .05 or not id.startswith("plant") else Point(p).buffer(z[0] / 2)
        if s.area.buffer(-m).covers(g) and all(g.distance(q) > .04 for q in s.taken) and all(Point(d).distance(g) > 1.25 for d in s.doors): s.taken.append(g); s.C.add(id, p, rot, ref=s.r.id, **k); return True
        return False

    def group(s, kind, p, rot, m=.45):
        """a table with its seats as one block, only where all of it fits"""
        table, seats = GROUPS[kind]; a = math.radians(rot); u, v = np.array([math.cos(a), math.sin(a)]), np.array([-math.sin(a), math.cos(a)]); p = np.array(p, float); L = [(table, 0, 0, 0)] + [(q, x, y, r) for q, x, y, r in seats]; F = []
        for id, x, y, r in L:
            z = A.CAT[id]["size"]; b = math.radians(rot + r); F.append(box_at(p + u * x + v * y, np.array([math.cos(b), math.sin(b)]), -z[0] / 2, z[0] / 2, -z[1] / 2, z[1] / 2))
        g = unary_union(F).convex_hull; ok = s.area.buffer(-m if m > .1 else -.03).covers(Point(p)) and s.area.buffer(-.05).covers(g) and all(g.distance(q) > .55 for q in s.taken) and all(Point(d).distance(g) > 1.25 for d in s.doors)
        if not ok: return False
        s.taken.append(g)
        for id, x, y, r in L: seat = id not in (table,) and not id.startswith(("rug", "sofa", "side", "floor", "plant")); s.C.add(id, p + u * x + v * y, rot + r + (s.rnd.uniform(-9, 9) if seat else 0), ref=s.r.id)
        return True

    def furnish(s, rows=(("cafe", 1.5), ("cafe", 3.7)), px=2.45, counter=True, stools=0, plants=2):
        """fallback when the layout has nothing for the shop: counter in front of the back wall, rows of tables along the glass"""
        s.taken = []; C = s.C; C.g.notes.append(f"{s.r.id}: no furniture in the layout, furnished by rule")
        if s.fe and counter:
            f, x, _ = s.fe; rot = f.rot + 180; x = min(max(x, 2.35), f.L - 2.35) if f.L > 4.7 else f.L / 2
            if f.L > 4.6 and s.put("cafe_counter", f.P(x, -1.75), rot, 0): s.nobar or s.put("cafe_backbar", f.P(x, -.30), rot, 0); s.fe = (f, x, 1.75)
            else: s.put("display_fridge", f.P(x, -1.75), rot, 0)
            for i in range(stools): s.put("bar_stool", f.P(x + (i - (stools - 1) / 2) * .68, -2.50), f.rot, .3)
        for k in range(plants):                                                                                               # at the ends of the glass front
            q = [s.at(a, .62) for a in ((s.x0 + .62, s.x1 - .62) if s.rnd.random() < .5 else (s.x1 - .62, s.x0 + .62))][k % 2]; s.put(("plant_ficus", "plant_monstera", "plant_palm")[(k + len(s.r.id) + int(s.x1)) % 3], q, s.rnd.uniform(0, 360), .05)
        for kind, d in rows:
            w = PITCH.get(kind, px); x = math.ceil((s.x0 + .9) / w) * w + (.6 if d > 2.5 else 0)
            while x < s.x1 - .8: s.group(kind, s.at(x, d), s.ang - 90 + TURN.get(kind, 0)); x += w


# seat = (asset, x, y, rot) around the table, which stands at 0,0 with its long side along x
GROUPS = dict(
    cafe=("cafe_table_sq", [("cafe_chair", .60, 0, 90), ("cafe_chair", -.60, 0, -90)]),
    bistro=("cafe_table_sq", [("chair_visitor", .63, .04, 90), ("chair_visitor", -.63, -.03, -90)]),
    round=("table_round_120", [("chair_visitor", .80, 0, 90), ("chair_visitor", -.80, 0, -90), ("chair_visitor", 0, .80, 180), ("chair_visitor", 0, -.80, 0)]),
    wood=("cafe_table_wood", [("cafe_chair", -.36, .58, 180), ("cafe_chair", .36, .58, 180), ("cafe_chair", -.36, -.58, 0), ("cafe_chair", .36, -.58, 0)]),
    rope=("cafe_table_wood", [("roof_rope_chair", -.42, .70, 180), ("roof_rope_chair", .42, .70, 180), ("roof_rope_chair", -.42, -.70, 0), ("roof_rope_chair", .42, -.70, 0)]),
    high=("table_high", [("bar_stool", x, y, r) for x in (-.78, 0, .78) for y, r in ((.62, 180), (-.62, 0))]),
    lounge=("coffee_table_organic", [("rug_round", 0, 0, 0), ("sofa_2", 0, -1.05, 0), ("armchair_lounge", -.62, 1.0, 172), ("armchair_lounge", .62, 1.0, 188)]))
PITCH = dict(cafe=2.45, bistro=2.45, round=3.1, wood=2.45, rope=2.9, high=3.6, lounge=4.4)
TURN = {}


# ---------------------------------------------------------------------------- ceilings
def plank_ceiling(s, mat, along=True, w=.14, tone=.10): planks(s.C.ceil, s.area, Z, s.ang if along else s.ang - 90, w, mat, seed=3, tone=tone); s.C.cover(s.area, Z)


def dark_ceiling(s, mat="bld_ceiling_dark"): down(s.C.ceil, mat, s.area, Z); s.C.cover(s.area, Z)


def split_wall(W, low, high, h, trim="bronze_dark", skirt=("bronze_dark", .07, .008)):
    """two finishes above each other with a metal strip between them"""
    W.sheet(low, 0, W.L, -FIN, h); W.sheet(high, 0, W.L, h, None)
    for a, b in intervals(0, W.L, [(q[0], q[1]) for q in W.holes(LAP) if q[3] > h]): block(W.lo if h < CUT else W.hi, trim, a, b, -.006, 0, h - .012, h + .012, .002, "x", skip="b")
    W.skirt(*skirt)


def boards(s, W, x, ids, z=0.0, gap=.35, y=-.001, k=1.0, foot_=None):
    """chalk boards side by side on a wall, centred on x or as near to it as the doors allow; k = scale, foot_ = height of the lower edge"""
    w = [A.CAT[i]["size"][0] * k for i in ids]; Zs = [z if foot_ is None else foot_ - A.box(i)[2] * k for i in ids]; low = min(q + A.box(i)[2] * k for q, i in zip(Zs, ids)); n = sum(w) + gap * (len(w) - 1)
    iv = [q for q in intervals(.04, W.L - .04, [(a, b) for a, b, _, d in W.holes(.06) if d > low - .04]) if q[1] - q[0] >= n]
    if not iv: return boards(s, W, x, ids[:-1], z, gap, y, k, foot_) if len(ids) > 1 else None
    x = min((min(max(x, a + n / 2), b - n / 2) for a, b in iv), key=lambda q: abs(q - x)); q = x - n / 2
    for i, e, h in zip(ids, w, Zs): s.C.add(i, W.f.P(q + e / 2, y), W.f.rot + 180, h, ref=s.r.id, more=dict(s=k) if k != 1 else None); q += e + gap


# ---------------------------------------------------------------------------- characters
def coffee(s):
    """corner cafe: cream brick tiles, chalk boards, oak shelves, herringbone wall, light plank ceiling, black domes"""
    C, r = s.C, s.rnd; C.lay(s.r, "bld_floor_oak", s.ang - 90); plank_ceiling(s, "bld_plank_oak"); s.edge("bld_plank_oak"); herr = max((f for f in s.side if abs(f.n @ s.v) > .7), key=lambda f: f.L, default=None); f0 = s.fe[0] if s.fe else None
    for f in s.walls:
        W = s.W(f)
        if f is herr: W.sheet("bld_herringbone")
        else: W.sheet("bld_brick_tile")
        W.skirt("metal_black", .09, .01)
        if f in s.back and f is not f0 and f.L > 4: cafe_wall(s, W, r)
        elif f is herr and f.L > 5: cafe_side(s, W, r)
        elif f is f0:
            x = s.fe[1]; boards(s, W, x, ("menu_board_wide", "menu_board_wide") if f.L > 5.2 else ("menu_board_wide",), 1.28, .25)
            for a, b in free_iv(W, 0, f.L):
                for p, q in intervals(a, b, [(x - 2.5, x + 2.5)]):
                    if q - p > 1.3: oak_shelves(s, W, (p + q) / 2 - min(1.1, (q - p) / 2 - .15), (p + q) / 2 + min(1.1, (q - p) / 2 - .15), (1.15, 1.6, 2.05, 2.5), r, .24)
    e = [p for f in s.fronts for p in (f.a, f.b)]; eye = min(((p + q) / 2 for i, p in enumerate(e) for q in e[i + 1:]), key=lambda m: sum(sorted(math.dist(m, q) for q in e)[:2]), default=s.o) if len(s.fronts) > 1 else (e[0] + e[1]) / 2          # glass corner
    for f in s.cols:
        W = s.W(f); W.sheet("bld_brick_tile"); W.skirt("metal_black", .09, .01); c = np.array(f.column["g"].centroid.coords[0]); v = unit(eye - c)
        if f.L > 1.2 and f.n @ v > .9: boards(s, W, f.L / 2, ("menu_board",), k=min(1.2, (f.L - .24) / A.CAT["menu_board"]["size"][0]), foot_=1.22)
    s.spots(2.72, 2.05, off=(.0, .35)); s.tracks((.75,), 2.72); cafe_lamps(s, "lamp_cafe", 2.04, (1.25, 3.35), .5, 1.22)
    if s.counter or s.auto: over_counter(s, "lamp_cafe", 3)
    s.service()


def cafe_lamps(s, id, px, ds, off=0.0, k=1.0):
    """rows of pendants along the glass, px apart and ds behind it; k = scale"""
    P = []
    for row, d in enumerate(ds):
        x = math.floor(s.x0 / px) * px + off * px + (px / 2 if row % 2 else 0)
        while x < s.x1: P.append(s.at(x, d)); x += px
    for f in s.fronts[1:]:                                                                                                    # second glass front at a corner
        x = 1.6
        while x < f.L: q = f.P(x, -ds[0]); P += [q] if all(math.dist(q, p) > 1.5 for p in P) else []; x += px
    s.hang(id, P, s.ang, m=.6, k=k)


def on_baffles(g, rot, pitch):
    """moves a point sideways to the middle of the nearest baffle (same arguments as baffles())"""
    ls, _, n, *_ = lines(g, rot, pitch); return lambda p: np.array(p, float) + n * (min(ls, key=lambda q: abs(q - np.array(p, float) @ n)) - np.array(p, float) @ n)


def over_counter(s, id, n, dist=None, z=Z, snap=lambda p: p):
    f, x, d = s.fe; w = 3.6; d = dist or max(1.2, d)
    for i in range(n): p = snap(f.P(x + (i - (n - 1) / 2) * w / max(1, n - 1), -d - .1)); s.area.buffer(-.3).covers(Point(p)) and s.C.lamp(id, p, f.rot, z, ref=s.r.id)


def oak_shelves(s, W, x0, x1, zs, r, d=.24, what=("cups", "jar", "bowl", "box", "cups", "books"), dens=.78, mat="wood_oak", led=True):
    for z in zs: shelf(W.lo, x0, x1, z, d, mat=mat, led="bld_led_shop" if led else None, C=s.C); goods(W.lo, x0, x1, z, d, r, what, dens)


def cafe_wall(s, W, r):
    """long tiled wall: boards, shelves with cups and plants, menu"""
    for a, b in free_iv(W, 0, W.L, .15):
        w = b - a
        if w < 2.2: continue
        if w > 6.2:
            m = (a + b) / 2; boards(s, W, m - 2.75, ("menu_board",), k=1.42, foot_=1.28); boards(s, W, m + 2.5, ("menu_board_wide",), k=1.25, foot_=1.42); oak_shelves(s, W, m - 1.75, m + .85, (1.05, 1.52, 2.0, 2.48, 2.96), r)
            n = 0
            for x in (m - 4.15, m + 4.45, m + 1.02, m - 1.95): n += n < 2 and a + .55 < x < b - .55 and s.put("plant_ficus", W.f.P(x, -.64), r.uniform(0, 360), .02, more=dict(s=1.28))
            s.C.add("plant_pothos", W.f.P(m - 1.45, -.13), 20, 2.96, ref=s.r.id); s.C.add("plant_pothos", W.f.P(m + .5, -.13), 200, 2.48, ref=s.r.id)
        elif w > 3.6: m = (a + b) / 2; boards(s, W, m - w * .24, ("menu_board",), k=1.36, foot_=1.28); oak_shelves(s, W, m - .1, b - .3, (1.05, 1.52, 2.0, 2.48), r); s.put("plant_ficus", W.f.P(a + .45, -.60), r.uniform(0, 360), .02, more=dict(s=1.2))
        else: boards(s, W, (a + b) / 2, ("menu_board_wide",), .25)
    z = max((q[3] for q in W.f.openings if q[1] - q[0] > 1.5), default=0) + .22                                               # above a window: boards and shelves with plants
    if .5 < z < Z - 1.45:
        hid = [sorted(W.f.x_of(p) for p in c["g"].exterior.coords) for c in s.C.g.columns if 0 < W.f.dist(c["g"].centroid.coords[0]) < 1.3]; a, b = max(intervals(.15, W.L - .15, [(q[0], q[-1]) for q in hid]), key=lambda q: q[1] - q[0], default=(0, 0)); w = b - a; m = (a + b) / 2
        if w > 5.4: boards(s, W, a + .55, ("menu_board",), k=1.1, foot_=z); boards(s, W, b - 1.2, ("menu_board_wide",), k=1.15, foot_=z); shelf_row = (a + 1.4, b - 2.7)
        elif w > 2.4: boards(s, W, m, ("menu_board_wide",), k=1.15, foot_=z); shelf_row = None
        else: shelf_row = None
        if shelf_row:
            p, q = shelf_row; oak_shelves(s, W, p, q, (z + .02, z + .56), r, .26, ("jar", "bowl", "box", "jar", "cups"), .8); [s.C.add("plant_pothos", W.f.P(x, -.14), g, z + dz, ref=s.r.id) for x, dz, g in ((p + .25, .56, 20), (q - .3, .56, 200), ((p + q) / 2 + .2, .02, 110))]


def cafe_side(s, W, r):
    """timber wall: bench line and pictures"""
    x = 1.1
    while x < W.L - 1.0:
        if all(b < x - .5 or a > x + .5 for a, b, *_ in W.holes(.1)): w, h = r.choice(((.6, .8), (.5, .7), (.8, .6))); picture(s.C, W, x, 1.75 + r.uniform(-.05, .1), w, h, r)
        x += r.choice((1.25, 1.5, 2.1))


def sandwich(s):
    """sandwich bar: olive tiles, timber canopy over the counter, dark open ceiling"""
    C, r = s.C, s.rnd; C.lay(s.r, "bld_terrazzo", s.ang); dark_ceiling(s); s.edge("bld_ceiling_dark"); f0, x0, d0 = s.fe or (None, 0, 0)
    for f in s.walls:
        W = s.W(f)
        if f in s.back: split_wall(W, "bld_zellige_olive", "bld_paint_cream", 2.75, "brass_brushed" if "brass_brushed" in MAT else "bronze_dark")
        else: split_wall(W, "bld_paint_cream", "bld_paint_cream", 1.12) if f.L < 3 else side_panelled(s, W, "wood_oak", "bld_paint_cream", 1.12, r)
        if f is f0:
            a, b = max(.1, x0 - 2.6), min(f.L - .1, x0 + 2.6); boards(s, W, (a + b) / 2, ("menu_board_wide", "menu_board_wide"), 1.32, .2); canopy(s, W, a, b, 2.35)
            for p, q in intervals(.25, f.L - .25, [(a - .2, b + .2)] + [(h[0], h[1]) for h in W.holes(.15)]):
                if q - p > 1.4: oak_shelves(s, W, p + .1, min(q - .1, p + 2.7), (1.25, 1.75, 2.25), r, .26, ("jar", "bottle", "box", "jar", "bowl"))
        elif f in s.back and f.L > 3.2:
            for p, q in free_iv(W, .3, f.L - .3, .2):
                if q - p > 1.8: oak_shelves(s, W, p + .2, min(q - .2, p + 3.0), (1.25, 1.75, 2.25), r, .26, ("jar", "bottle", "box", "jar", "bowl"))
    for f in s.cols: W = s.W(f); W.panel(0, f.L, "wood_oak", 0, 2.75, 1.2); W.sheet("bld_paint_cream", 0, f.L, 2.75, None)
    isl = max(cover_rects(s.area.buffer(-1.1, join_style=2)), key=lambda q: (q[2] - q[0]) * (q[3] - q[1]), default=None)
    if isl: g = sbox(*isl); baffles(C.ceil, g, Z - .16, Z - .01, s.ang - 90, .22, .045, "bld_slat_oak"); C.cover(g, Z - .16)
    P = [s.at(x, d) for x in np.arange(s.x0 + 1.1, s.x1, 2.2) for d in (2.0, 4.6, 7.2, 9.8, 12.4)]
    for p in P:
        if s.area.buffer(-.5).covers(Point(p)): q = isl and sbox(*isl).covers(Point(p)); C.spot(p, Z - (.165 if q else .004), .075, "bld_spot_shop", can=.12 if q else .004)
    cafe_lamps(s, "lamp_pendant_dome", 1.36, (1.7,), .5); s.tracks((.75, 3.4), low=(sbox(*isl), Z - .161, on_baffles(sbox(*isl), s.ang - 90, .22)) if isl else None); s.service()      # seen from the street this shop glows like the gallery next to it (cover of the brochure)


def canopy(s, W, a, b, d, z=3.02, t=.16):
    """timber canopy over the counter with a light line and small domes, hung on rods"""
    C = s.C; f = W.f; l = on(C.ceil, f); n = max(3, round((b - a) / .30))
    for k in (0, 1): q = -d + (d - .1) * k; block(l, "bld_slat_oak", a, b, q - .03, q + .03, z, z + t, .004, "x")
    for i in range(n + 1): x = a + (b - a) * i / n; block(l, "bld_slat_oak", x - .024, x + .024, -d + .03, -.13, z + .02, z + t - .02, .003, "y", (i * .13, 0), skip="fb")
    for x in (a + .25, (a + b) / 2, b - .25): l.tris("metal_black", *rod((x, -d + .03), z + t, Z))
    C.glow("bld_led_shop", Polygon([f.P(a + .1, -d + .10), f.P(b - .1, -d + .10), f.P(b - .1, -d + .15), f.P(a + .1, -d + .15)][::-1]), z + .018)
    for i in range(4): p = f.P(a + (b - a) * (i + .5) / 4, -d + .75); C.lamp("lamp_downlight_retail", p, 0, z + .02, ref=s.r.id)


def rod(c, z0, z1, r=.007, seg=6):
    a = [2 * math.pi * i / seg for i in range(seg + 1)]; P = [(c[0] + r * math.cos(t), c[1] + r * math.sin(t), z) for z in (z0, z1) for t in a]; N = [(math.cos(t), math.sin(t), 0) for _ in (0, 1) for t in a]; I = [q for i in range(seg) for q in ((i, i + 1, i + seg + 2), (i, i + seg + 2, i + seg + 1))]
    return P, [(t * r, p[2]) for p, t in zip(P, a * 2)], I, N


def side_panelled(s, W, wood, paint, h, r, pics=True):
    """wainscot of upright boards with a rail, pictures above"""
    W.sheet(paint, 0, W.L, h, None); W.panel(0, W.L, wood, 0, h - .02, .62, y=0, t=.018)
    for a, b in intervals(0, W.L, [(q[0], q[1]) for q in W.holes(LAP)]): block(W.lo, wood, a, b, -.05, 0, h - .02, h + .012, .003, "x", skip="b")
    if pics:
        x = 1.2
        while x < W.L - .9:
            if all(b < x - .5 or a > x + .5 for a, b, *_ in W.holes(.1)): w, q = r.choice(((.6, .8), (.9, .65), (.5, .7))); picture(s.C, W, x, 1.62, w, q, r, mat="wood_walnut")
            x += r.choice((1.7, 2.2, 1.45))


def gallery(s):
    """art gallery: white room, polished concrete, free-standing walls, tracks; the exhibition room at the rear has an oak floor, a dark ceiling and one ink wall"""
    C, r = s.C, s.rnd; show = s.r.style == "show"; top = "bld_ceiling_dark" if show else "bld_paint_gallery"; C.lay(s.r, "bld_floor_oak" if show else "bld_floor_polished", s.ang if show else 0, (0, 0)); down(C.ceil, top, s.area, Z); C.cover(s.area, Z); s.edge(top); ink = max((f for f in s.walls if show and not f.h), key=lambda f: f.L, default=None); art = ("gallery_painting", "gallery_painting_b", "gallery_painting_c"); have = any(i["id"].startswith("gallery_painting") for i in s.items); k = 0
    for f in s.walls + s.cols:
        W = s.W(f); W.sheet("bld_paint_ink" if f is ink else "bld_paint_gallery")
        for a, b in intervals(0, f.L, [(q[0], q[1]) for q in W.holes(LAP) if q[2] <= 0]): rect(W.lo, "bld_joint_dark", a, b, .0, .022, -.0012)                 # shadow joint above the floor
        if f.column or have or f.L < 2.6: continue
        for a, b in free_iv(W, .5, f.L - .5, .3):
            n = max(1, int((b - a) / 2.9))
            if b - a < 1.9: continue
            for i in range(n): id = art[k % 3]; k += 1; C.add(id, f.P(a + (b - a) * (i + .5) / n, -.001), f.rot + 180, .06, ref=s.r.id)
    if s.auto:
        s.taken = []; w, t, h = 3.4, .22, 3.05
        for x, d, q in ((.30, .30, 0), (.70, .30, 0), (.50, .60, 0), (.22, .72, 90), (.78, .72, 90)):
            p = np.array(s.at(s.x0 + (s.x1 - s.x0) * x, s.dep * d)); u, n = (s.v, s.u) if q == 0 else (s.u, s.v); g = box_at(p, u, -w / 2, w / 2, -t / 2, t / 2)
            if not s.area.buffer(-1.0).covers(g) or any(g.distance(z) < 1.4 for z in s.taken): continue
            s.taken.append(g); l = Loc(C.walls, p, math.degrees(math.atan2(u[1], u[0]))); block(l, "bld_paint_gallery", -w / 2, w / 2, -t / 2, t / 2, .022, h, .004, skip="d"); block(l, "bld_joint_dark", -w / 2 + .02, w / 2 - .02, -t / 2 + .02, t / 2 - .02, 0, .022, 0, skip="du")
            for sg in (1, -1): id = art[k % 3]; k += 1; q_ = l.w(0, -sg * (t / 2 + .001)); C.add(id, q_, l.rot + (180 if sg > 0 else 0), .06, ref=s.r.id)
        for x, d in ((.5, .28), (.16, .45), (.84, .45), (.5, .82)): p = s.at(s.x0 + (s.x1 - s.x0) * x, s.dep * d); s.put("gallery_plinth", p, s.ang, .6) if r.random() < .5 else s.put("gallery_sculpture", p, s.ang + 90, .6)
    s.copings(); rows = [q for w, g in s.scr for e in [[float((np.array(c) - s.o) @ s.u) for c in g.exterior.coords]] for q in (min(e) - 1.3, max(e) + 1.3)] if s.scr else [s.dep * .30 - 1.2, s.dep * .30 + 1.2, s.dep * .60 - 1.2, s.dep * .60 + 1.2]; ds = []
    for d in [*rows, s.dep - 1.4, 1.4, *np.arange(3.2, s.dep - 1.5, 2.4)]: ds += [d] if .8 < d < s.dep - .5 and all(abs(d - e) > 1.5 for e in ds) else []
    s.tracks(sorted(ds), 1.9); s.spots(2.72, 2.4, r=.07, rim="metal_black" if show else "alu_white" if "alu_white" in MAT else "metal_white"); s.service()


def bar(s):
    """restaurant bar: smoked oak, ink walls, back-lit bottles, curtains, walnut floor"""
    C, r = s.C, s.rnd; low = [i for i in s.items if i["id"] == "cabinet_low"]; s.C.skip += [i for i in s.items if i["id"] in BACKBAR] + low; C.lay(s.r, "bld_floor_walnut", s.ang - 90); dark_ceiling(s); s.edge("bld_ceiling_dark"); f0, x0, d0 = s.fe or (None, 0, 0)
    for f in s.walls:
        W = s.W(f)
        if f is f0:
            W.sheet("bld_paint_ink"); w = min(3.3, f.L / 2 - .15); a, b = max(.1, x0 - w), min(f.L - .1, x0 + w); a, b = max([(p, q) for p, q in intervals(a, b, [(h[0], h[1]) for h in W.holes(.12)])] or [(a, b)], key=lambda q: q[1] - q[0])
            bottle_wall(s, W, a, b, r); [W.panel(p, q, "bld_plank_smoked", 0, 3.35, .62) for p, q in intervals(0, f.L, [(a - .02, b + .02)]) if q - p > .1]
        elif f.L > 2.5: W.panel(0, f.L, "bld_plank_smoked", 0, 1.35, .62); W.sheet("bld_paint_ink", 0, f.L, 1.35, None); brass_rail(W, 1.35); pictures_dark(s, W, r)
        else: W.sheet("bld_paint_ink"); W.skirt("metal_black", .09, .01)
    for i in low: station(s, i, r)
    for f in s.cols: W = s.W(f); W.panel(0, f.L, "bld_plank_smoked", 0, None, 1.3)
    g = s.area.buffer(-.35, join_style=2); baffles(C.ceil, g, Z - .20, Z - .02, s.ang, .30, .05, "bld_plank_smoked"); C.cover(g, Z - .20)
    for f in s.fronts:                                                                                                        # curtains at both ends of the glass
        ln = LineString([tuple(f.a), tuple(f.b)]).buffer(.04).intersection(s.r.poly)
        for p in polys(ln):
            X = [f.x_of(c) for c in p.exterior.coords]; lo, hi = min(X), max(X)
            for a, b in ((lo + .12, lo + 1.15), (hi - 1.15, hi - .12)): m = f.P((a + b) / 2, -.2); all(math.dist(m, q) > 1.6 for q in s.doors) and not any(q.intersects(LineString([f.P(a, -.22), f.P(b, -.22)]).buffer(.12)) for q in s.taken) and [curtain(on(q, f), a, b, z0, z1, -.22, "bld_curtain_rust", seed=int(a * 9)) for q, z0, z1 in ((C.walls, .02, CUT), (C.ceil, CUT, Z))]
    if s.auto: s.nobar = True; s.furnish((("rope", 1.7), ("lounge", 5.0), ("wood", 8.2)), stools=5)
    if f0: over_counter(s, "lamp_pendant_dome", 5, z=Z - .2, snap=on_baffles(g, s.ang, .30))
    s.trim = "bld_plank_smoked"; s.copings(.028, .03)
    P = [s.at(x, d) for x in np.arange(s.x0 + 1.4, s.x1, 2.4) for d in (1.6, 4.4, 7.2, 10.0)]; s.hang("lamp_cafe", P, 0, Z - .20, .7); s.tracks((.75,), low=(g.buffer(.08), Z - .201))      # spots behind the glass: the tables at the window are what the street sees
    for x in np.arange(s.x0 + 1.36, s.x1, 2.72):
        for d in (2.9, 5.7, 8.5, 11.3):
            p = s.at(x, d)
            if s.area.buffer(-.5).covers(Point(p)): C.spot(p, Z - .021, .065, "bld_spot_shop", can=.03)


def station(s, i, r):
    """service cabinet of the bar: smoked oak, dark stone top, glasses, bottles and a small lamp glow under the top; stands where the plan has a low cabinet"""
    b = behind(s.C, i["p"], i.get("rot", 0), s.r, 1.2); w, d, h = 1.6, .44, .96
    if not b: s.C.say(f"cabinet at {i['p']}: no wall behind it, left out"); return
    f, x = b[0], b[1]; x = min(max(x, w / 2 + .05), f.L - w / 2 - .05); l = on(s.C.walls, f, x, -.0195); block(l, "bld_plank_smoked", -w / 2, w / 2, -d, 0, .08, h - .035, .003, skip="bd"); block(l, "metal_black", -w / 2 + .02, w / 2 - .02, -d + .04, 0, 0, .08, 0, skip="bdu"); block(l, "marble_white", -w / 2 - .012, w / 2 + .012, -d - .016, 0, h - .035, h, .004, "x", skip="b", color=(.25, .24, .23, 1))
    for k in range(1, 4): q = -w / 2 + w * k / 4; block(l, "metal_black", q - .0015, q + .0015, -d - .0012, -d, .10, h - .05, 0, skip="b")
    for k in range(4): q = -w / 2 + w * (k + (.86 if k % 2 == 0 else .14)) / 4; block(l, "bld_brass_dark", q - .006, q + .006, -d - .022, -d - .010, .58, .80, .002, "z"); [block(l, "bld_brass_dark", q - .004, q + .004, -d - .012, -d, z, z + .010, 0, skip="b") for z in (.60, .77)]
    goods(l, -w / 2 + .05, -.18, h, d - .10, r, ("cups", "bowl", "cups"), .85, .03); q = .0
    while q < w / 2 - .12: q += bottle(l, q + .06, -.15 + r.uniform(-.04, .04), h, r, r.uniform(.25, .34), seg=8) + .03


def brass_rail(W, z):
    for a, b in intervals(0, W.L, [(q[0], q[1]) for q in W.holes(LAP)]): block(W.lo, "bld_brass_dark", a, b, -.032, 0, z - .012, z + .012, .003, "x", skip="b")


def pictures_dark(s, W, r):
    x = 1.0
    while x < W.L - .9:
        if all(b < x - .5 or a > x + .5 for a, b, *_ in W.holes(.1)): w, h = r.choice(((.55, .75), (.8, .6), (.45, .6))); picture(s.C, W, x, 1.72, w, h, r, mat="bld_brass_dark")
        x += r.choice((1.2, 1.9, 1.5))


def bottle_wall(s, W, a, b, r):
    """bar back: cupboards with stone top, back-lit shelves with bottles between brass uprights, header"""
    l = W.lo; C = s.C; z0, z1, d = 1.02, 2.98, .30; n = max(2, round((b - a) / 1.15)); block(l, "bld_plank_smoked", a, b, -.46, 0, .08, .98, .003, skip="bd"); block(l, "metal_black", a + .02, b - .02, -.42, 0, 0, .08, 0, skip="bdu"); block(l, "marble_white", a - .01, b + .01, -.49, 0, .98, z0, .004, "x", skip="b", color=(.25, .24, .23, 1))
    for i in range(1, 2 * n): x = a + (b - a) * i / (2 * n); block(l, "metal_black", x - .002, x + .002, -.4612, -.46, .10, .97, 0, skip="b")
    rect(l, "bld_backlit_amber", a + .02, b - .02, z0, z1, -.02); C.lamps.append(dict(office=0, c=[*(round(q, 3) for q in W.f.P((a + b) / 2, -.021)), 2.0], size=[round(b - a, 3), round(z1 - z0, 3)], rot=round(W.f.rot, 2), klm=round(math.pi * MAT["bld_backlit_amber"]["emit"]["knits"] * (b - a) * (z1 - z0), 3), color=MAT["bld_backlit_amber"]["emit"]["color"], kind="vertical", n=[round(float(q), 4) for q in (*W.f.n, 0)]))
    for i in range(n + 1): x = a + (b - a) * i / n; x = min(max(x, a + .012), b - .012); block(l, "bld_brass_dark", x - .012, x + .012, -d, -.0, z0, z1, .002, skip="bdu")
    for k in range(4):
        z = z0 + (z1 - z0) * k / 4
        if k: block(l, "bld_glass_clear", a, b, -d + .01, -.03, z - .012, z, .002, "x", skip="b")
        for i in range(n):
            x, e = a + (b - a) * i / n + .05, a + (b - a) * (i + 1) / n - .05
            while x < e - .03: q = bottle(l, x + .04, -.17 + r.uniform(-.035, .035), z, r, r.uniform(.25, .37), seg=8); x += q + (.09 if r.random() < .12 else .012)
    block(l, "bld_plank_smoked", a, b, -d - .06, 0, z1, CUT, .003, "x", skip="bu"); block(W.hi, "bld_plank_smoked", a, b, -d - .06, 0, CUT, 3.35, .003, "x", skip="bd")


def bakery(s):
    """biscuit bakery: clay tiles, blush plaster with arched niches, bread racks"""
    C, r = s.C, s.rnd; C.lay(s.r, "bld_terrazzo", s.ang + 45, color=(1.0, .95, .90, 1)); down(C.ceil, "bld_paint_cream", s.area, Z); C.cover(s.area, Z); s.edge("bld_paint_cream"); f0, x0, d0 = s.fe or (None, 0, 0)
    deep = {id(f): q for f in s.walls if f is not f0 and f.L > 4.2 for q in [s.stretch(f, .40)] if q}; e0, e1 = (.55 if f0 is not None and any(min(math.dist(c, f.P(q)) for q in deep[id(f)]) < .1 for f in s.walls if id(f) in deep) else .2 for c in ((f0.a, f0.b) if f0 is not None else (0, 0)))
    for f in s.walls:
        W = s.W(f)
        if f is f0:
            split_wall(W, "bld_zellige_clay", "bld_paint_blush", 2.65); boards(s, W, x0, ("menu_board_wide",), 1.25)
            for p, q in intervals(e0, f.L - e1, [(x0 - 2.4, x0 + 2.4)] + [(h[0], h[1]) for h in W.holes(.15)]):
                if q - p > 1.1: bread_rack(s, W, p + .05, min(q - .05, p + 2.4), r)
        elif id(f) in deep: arches(s, W, r, *deep[id(f)])
        elif f in s.back: split_wall(W, "bld_zellige_clay", "bld_paint_blush", 2.65)
        else: W.sheet("bld_paint_blush"); W.skirt("wood_oak", .10, .014)
    for f in s.cols: split_wall(s.W(f), "bld_zellige_clay", "bld_paint_blush", 2.65)
    isl = spread(s.area, 4.4, 2.3)[:4]
    for p in isl: ring_light(s, p, 1.35)
    if s.auto: s.furnish((("bistro", 1.6), ("round", 4.3)))
    cafe_lamps(s, "lamp_pendant_dome", 2.72, (1.6,), .5); s.spots(2.72, 2.2, r=.07, rim="metal_white", avoid=unary_union([Point(p).buffer(1.6) for p in isl]) if isl else None); s.service()


def ring_light(s, p, R, w=.07, h=.10):
    """round ceiling ring with a light band underneath"""
    a = np.linspace(0, 2 * math.pi, 41)[:-1]; o, i = [(p[0] + R * math.cos(t), p[1] + R * math.sin(t)) for t in a], [(p[0] + (R - w) * math.cos(t), p[1] + (R - w) * math.sin(t)) for t in a]; C = s.C; z = Z - .42
    C.ceil.sides("bld_brass_dark", o, z, z + h, smooth_deg=30); C.ceil.sides("bld_brass_dark", i[::-1], z, z + h, smooth_deg=30); C.ceil.flat("bld_brass_dark", o, [i], z + h); g = Polygon(o, [i]); k = g.buffer(-.006); down(C.lights, "bld_led_shop", k, z); down(C.ceil, "bld_brass_dark", g.difference(k), z)
    C.lamps.append(dict(office=0, c=[round(p[0], 3), round(p[1], 3), round(z, 3)], size=[2 * R, 2 * R], rot=0, klm=round(math.pi * 4.0 * g.area, 3), color="#ffc987", kind="ring"))
    for t in (.3, 2.4, 4.5): q = ((R - w / 2) * math.cos(t), (R - w / 2) * math.sin(t)); l = Loc(C.ceil, p); l.tris("metal_black", *rod(q, z + h, Z, .003, 5))


def bread_rack(s, W, a, b, r):
    """slanting oak shelves full of bread"""
    l = W.lo; d = .42; n = max(1, round((b - a) / 1.2)); z1 = 2.35
    for i in range(n + 1): x = a + (b - a - .03) * i / n; block(l, "wood_oak", x, x + .03, -d, 0, 0, z1, .003, "z", (i, 0), skip="bd")
    block(l, "wood_oak", a, b, -d, 0, z1, z1 + .03, .003, "x", skip="b"); rect(l, "wood_oak", a + .01, b - .01, .05, z1, -.012, turn=True); block(l, "wood_oak", a + .004, b - .004, -d + .02, 0, .06, .42, .003, "x", skip="blr")
    for k, z in enumerate((.62, 1.05, 1.48, 1.91)):
        for i in range(n):
            x0, x1 = a + (b - a - .03) * i / n + .03, a + (b - a - .03) * (i + 1) / n; q = [(x0, -.02, z + .10), (x1, -.02, z + .10), (x1, -d + .02, z), (x0, -d + .02, z)]
            l.quad("wood_oak", q[3], q[2], q[1], q[0], [(0, x0), (0, x1), (.4, x1), (.4, x0)]); l.quad("wood_oak", *[(p[0], p[1], p[2] - .02) for p in q]); block(l, "wood_oak", x0, x1, -d + .005, -d + .02, z - .025, z + .045, .002, "x", skip="lr")
            kind = (k + i) % 3; x = x0 + .10
            while x < x1 - .08:
                if kind == 0: loaf(l, x, -.21, z + .052, r, .05, .17, .055, r.uniform(-.1, .1)); x += .115
                elif kind == 1: [loaf(l, x + .03, y, z + zz, r, .085, .075, .07, r.random()) for y, zz in ((-.12, .078), (-.29, .034))]; x += .185
                else: loaf(l, x + .05, -.20, z + .055, r, .13, .10, .085, r.uniform(-.3, .3)); x += .27


def arches(s, W, r, A0=0.0, B0=None):
    """false wall with round-arched niches: shelves with bread and jars, warm light inside; A0 ... B0 = piece of the wall that it covers"""
    B0 = W.L if B0 is None else B0; L = B0 - A0; d = .34; n = max(1, int((L - .5) / 1.75)); w = 1.12; H = 2.62; z0 = .92; P = []; m = 12; mat = "bld_paint_blush"
    for i in range(n): c = A0 + L * (i + .5) / n; P.append([(c - w / 2, z0), (c + w / 2, z0)] + [(c + w / 2 * math.cos(t), H - w / 2 + w / 2 * math.sin(t)) for t in np.linspace(0, math.pi, m + 1)])
    W.sheet(mat, y=0); full = sbox(A0, 0, B0, Z + .05); hs = unary_union([Polygon(p) for p in P]); e0, e1 = (A0 > .02 or W.f.ends[0] > 0), (B0 < W.L - .02 or W.f.ends[1] > 0); c = .008
    for l, a, b in W.split(0, None):
        for q in polys2(full.intersection(sbox(A0 + c * e0, a, B0 - c * e1, b)).difference(hs)): flat(l, mat, q, -d, (W.u0, 0))
        for x, sg, e in ((A0, 1, e0), (B0, -1, e1)):
            if not e: continue
            l.quad(mat, *[(x, 0, a), (x, -d + c, a), (x, -d + c, b), (x, 0, b)][::sg]); q = [(x, -d + c, a), (x + c * sg, -d, a), (x + c * sg, -d, b), (x, -d + c, b)]; l.quad(mat, *q[::sg])
    for a, b in ((0, A0), (B0, W.L)):
        if b - a > .02: W.skirt("wood_oak", .10, .014, a, b)
    for p in P:
        k = len(p)
        for i in range(k):
            (xa, za), (xb, zb) = p[i], p[(i + 1) % k]; g = math.hypot(xb - xa, zb - za)
            W.lo.quad("bld_zellige_clay" if i else "wood_oak", (xa, -d, za), (xb, -d, zb), (xb, 0, zb), (xa, 0, za), [(0, 0), (g, 0), (g, d), (0, d)])
        c = (p[0][0] + p[1][0]) / 2; Q = Polygon(p).buffer(-.001); flat(W.lo, "bld_zellige_clay", Q, -.004)
        for z in (1.36, 1.80): shelf(W.lo, c - w / 2 + .004, c + w / 2 - .004, z, d - .07, .025, bracket=None, led="bld_led_shop", C=s.C); goods(W.lo, c - w / 2, c + w / 2, z, d - .07, r, ("jar", "bowl", "box", "jar"), .85)
        for q in (-.30, 0, .30): loaf(W.lo, c + q, -.17, z0, r, .14, .09, .08, r.uniform(-.5, .5))
    block(W.lo, "wood_oak", A0 - .012 * e0, B0 + .012 * e1, -d - .014, -d + .002, 0, .10, .003, "x", skip="b")
    for x, sg, e in ((A0, -1, e0), (B0, 1, e1)):
        if e: block(W.lo, "wood_oak", *sorted((x, x + .012 * sg)), -d, 0, 0, .10, .003, "x", skip="b")


def mate(s):
    """rear cafe: cream walls with pictures and shelves, brown panelled wall, wood-wool islands under a dark ceiling"""
    C, r = s.C, s.rnd; C.lay(s.r, "bld_floor_oak", s.ang); dark_ceiling(s); s.edge("bld_ceiling_dark"); f0, x0, d0 = s.fe or (None, 0, 0); big = max((f for f in s.side), key=lambda f: f.L, default=None)
    for f in s.walls:
        W = s.W(f)
        if f is f0:
            split_wall(W, "bld_zellige_white", "bld_paint_cream", 2.75); boards(s, W, x0, ("menu_board_wide", "menu_board_wide"), 1.28, .25)
            for p, q in intervals(.3, f.L - .3, [(x0 - 2.6, x0 + 2.6)] + [(h[0], h[1]) for h in W.holes(.15)]):
                if q - p > 1.5: oak_shelves(s, W, p + .2, min(q - .2, p + 2.6), (1.2, 1.65, 2.1), r)
        elif f is big: W.panel(0, f.L, "bld_slat_walnut", 0, None, 1.15, (2.4, CUT)); pictures_dark(s, W, r)
        elif f.L > 2.5: side_panelled(s, W, "bld_slat_walnut", "bld_paint_cream", 1.05, r)
        else: W.sheet("bld_paint_cream"); W.skirt("bronze_dark", .07, .008)
    for f in s.cols: W = s.W(f); W.sheet("bld_paint_cream"); W.skirt("bronze_dark", .07, .008)
    R = [q for q in cover_rects(s.area.buffer(-.8, join_style=2)) if min(q[2] - q[0], q[3] - q[1]) > 1.6]
    for x0_, y0, x1, y1 in R:
        nx, ny = max(1, round((x1 - x0_) / 4.0)), max(1, round((y1 - y0) / 3.2)); w, h = (x1 - x0_) / nx, (y1 - y0) / ny
        for i in range(nx):
            for j in range(ny):
                g = sbox(x0_ + w * i + .22, y0 + h * j + .22, x0_ + w * (i + 1) - .22, y0 + h * (j + 1) - .22); C.board(g, Z - .24, "ceiling_woodwool", org=(x0_ + w * i + .22, y0 + h * j + .22), lip=.05)
                a, b, c, d = g.bounds; C.glow("bld_led_shop", sbox(a + .2, (b + d) / 2 - .035, c - .2, (b + d) / 2 + .035) if w >= h else sbox((a + c) / 2 - .035, b + .2, (a + c) / 2 + .035, d - .2), Z - .243)
    if s.auto: s.furnish((("cafe", 1.5), ("wood", 3.9), ("lounge", 7.0), ("cafe", 9.8)))
    cafe_lamps(s, "lamp_cafe", 2.72, (1.55,), .5); s.spots(2.72, 2.6, r=.065, avoid=unary_union([sbox(*q) for q in R]) if R else None)
    if s.counter or s.auto and f0: over_counter(s, "lamp_pendant_dome", 4)
    s.service()


def store(s):
    """unit without a known name: neutral fit-out"""
    C, r = s.C, s.rnd; C.g.problems.append(f"{s.r.id}: no style for '{s.r.label}', neutral shop"); C.lay(s.r, "bld_floor_polished", 0, (0, 0)); down(C.ceil, "bld_paint_cream", s.area, Z); C.cover(s.area, Z); s.edge("bld_paint_cream")
    for f in s.walls + s.cols: W = s.W(f); W.sheet("bld_paint_cream"); W.skirt("bronze_dark", .07, .008); f.L > 3 and not f.column and pictures_dark(s, W, r)
    s.spots(2.4, 2.4); s.tracks((1.2,), 1.9)


DO = dict(coffee=coffee, sandwich=sandwich, gallery=gallery, show=gallery, bar=bar, bakery=bakery, mate=mate, store=store)


def shops(C):
    g = C.g; IT = {}
    for k, i in g.items():
        r = g.room_at(i["p"], .3); IT.setdefault(r.id if r else None, []).append(i)
    for r in g.rooms:
        if r.kind != "retail": continue
        r.style = style_of(r); s = Shop(C, r, IT.get(r.id, []))
        if s.front is None: C.say(f"{r.id}: shop without glass front")
        DO[r.style](s)
        if s.scr and r.style not in ("gallery", "show", "bar"): s.trim = "bronze_dark"; s.copings(.02, .012)
        if s.auto and r.style in ("coffee", "sandwich"): s.furnish((("cafe", 1.5), ("wood", 3.9)) if r.style == "coffee" else (("high", 1.55), ("cafe", 4.1)), stools=3 if r.style == "coffee" else 0)
