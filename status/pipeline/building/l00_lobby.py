"""Reception hall, lift hall, lift lobby and corridors of the ground floor (brochure pages with the reception desk and the tall lift hall)."""
from l00_ctx import *
from shapely import contains_xy

Z_BEAM, Z_INFILL, Z_NORTH, Z_LIFT, Z_CORR = TOP - 1.08, TOP - .57, TOP - .45, 3.36, 3.00
BEAM, BAY = .42, 2.65                                        # width of a beam, wanted spacing
STONE = .03
DEEP = 10.5                                                  # walls closer than this to the slotted wall belong to the lift hall
WALLHUNG = ("lobby_screen", "lobby_directory", "menu_board", "gallery_painting", "tv_wall", "sign_", "elevator_call")


# ---------------------------------------------------------------------------- zones
def halfplane(p, n, R=200.0):
    t = left(np.asarray(n, float)); p = np.asarray(p, float); return Polygon([tuple(p + t * R), tuple(p - t * R), tuple(p - t * R + n * R), tuple(p + t * R + n * R)])


def touches(poly, faces, m=.06): return sum(poly.intersection(LineString([tuple(f.a), tuple(f.b)]).buffer(m)).area / (2 * m) for f in faces)


def zoning(C):
    """splits the drawn lobby into reception hall, lift hall (along the slotted north wall) and corridors"""
    from l00_finish import enclosures
    enclosures(C); g = C.g; N = g.envelope_faces("punched"); G = g.envelope_faces("curtain"); C.north, C.curtain = N, G
    for r in [r for r in g.rooms if r.kind == "lobby" and r.style is None]:
        if any(d.kind == "elevator" for d in r.doors) and r.poly.area < 40: r.style = "lift"; continue
        P = r.poly; parts = []; nb = [f for f in N if touches(P, [f]) > 2]; north = Polygon()
        if nb:
            seg = [LineString([tuple(f.a), tuple(f.b)]) for f in nb]; cand = [f for f in g.faces_of(r) if float(f.n @ nb[0].n) < -.7 and f.column is None and f.L > 1 and min(q.distance(Point(f.P(f.L / 2))) for q in seg) < DEEP]
            if cand: f = max(cand, key=lambda f: f.L); north = P.intersection(halfplane(f.a, f.n))
        rest = P.difference(north.buffer(1e-4, join_style=2)); hall = []
        for p in polys(rest):
            if p.area < .02: north = north.union(p.buffer(2e-4)); continue
            wide = p.buffer(-1.45, join_style=2).buffer(1.451, join_style=2).intersection(p)
            for q in polys(p.difference(wide)):
                if q.area < 2.5: wide = wide.union(q.buffer(2e-4, join_style=2)).intersection(p)
                else: parts.append(("corridor", "corridor", q))
            for q in polys(wide):
                if touches(q, G) > 2: hall.append(q)
                elif north.is_empty: parts.append(("room", "corridor" if q.area < 25 else "north", q))
                else: north = north.union(q.buffer(3e-4, join_style=2)).intersection(P)
        if not north.is_empty: parts.append(("lifts", "north", unary_union([north])))
        parts += [("hall", "hall", q) for q in hall]
        if len(parts) == 1: r.style = parts[0][1]
        elif parts: g.split_room(r, parts)
        else: r.style = "corridor"
    for r in g.rooms:
        if r.kind == "corridor" and r.style is None: r.style = "corridor"


def behind(C, p, rot, room=None, reach=4.0):
    """(face, x, distance) of the wall behind a piece of furniture"""
    a = math.radians(rot + 90); fr = np.array([math.cos(a), math.sin(a)]); best = None
    for f in C.g.faces:
        if f.room is None or f.n @ fr < .9 or (room is not None and f.room is not room): continue
        x, d = f.x_of(p), f.dist(p)
        if -.05 < x < f.L + .05 and -.1 < d < reach and (best is None or d < best[2]): best = (f, x, d)
    return best


# ---------------------------------------------------------------------------- details
def portal(C, W, o, t, mat="steel_brushed", w=.05, proud=.016):
    """lining of a lift door in a clad wall: jambs and head stand a little in front of the stone"""
    x = W.f.x_of(o.c); a, b = x - o.w / 2, x + o.w / 2; frame(W.lo, a, b, -.0, o.h, -t - proud, .0, mat, w, .003)


def lift_fittings(C, W, t):
    """call panel between neighbouring lifts, floor number above it"""
    ev = sorted((q for q in W.f.openings if q[4].kind == "elevator"), key=lambda q: q[0])
    if not ev: return
    pairs = [(p, q) for p, q in zip(ev[:-1], ev[1:]) if q[0] - p[1] < 4.5]; xs = [(p[1] + q[0]) / 2 for p, q in pairs] or [ev[0][1] + .32 if ev[0][1] + .5 < W.L else ev[0][0] - .32]; rot = W.f.rot + 180
    for x in xs: C.add("elevator_call", W.f.P(x, -t), rot, part="signs", ref="call"); C.add("sign_floor_0", W.f.P(x, -t), rot, z=.06, part="signs", ref="floor")


def light_line(C, W, x, z0, z1, t, w=.014):
    """vertical light line let into the joint of the cladding"""
    for l, a, b in W.split(z0, z1): part = Loc(C.led if a < CUT - .01 else C.lights, W.f.P(0), W.f.rot, 0); rect(part, "lobby_led", x - w / 2, x + w / 2, a, b, -t - .0015); C.lamps.append(dict(office=0, c=[*(round(q, 3) for q in W.f.P(x, -t - .002)), round((a + b) / 2, 3)], size=[round(b - a, 3), w], rot=round(W.f.rot, 2), klm=round(math.pi * MAT["lobby_led"]["emit"]["knits"] * w * (b - a), 3), color=MAT["lobby_led"]["emit"]["color"], kind="vertical", n=[round(float(q), 4) for q in (*W.f.n, 0)]))


def cove(C, poly, z, w=.10, up=.09, mat="lobby_led", led=.03, close="ceiling_gypsum", which=None):
    """light joint between ceiling and wall: the board stops w before the wall, a strip above it washes the wall; returns the area left for the board"""
    keep = poly.buffer(-w, join_style=2) if which is None else poly.difference(which.buffer(w, join_style=2)); gap = poly.difference(keep); C_ = C.ceil; down(C_, close, gap, z + up)
    band_ = (poly.buffer(-w * .35, join_style=2) if which is None else poly.difference(which.buffer(w * .35, join_style=2))); band_ = band_.difference(band_.buffer(-led, join_style=2) if which is None else poly.difference(which.buffer(w * .35 + led, join_style=2)))
    C.glow(mat, band_, z + up - .004, "cove"); return keep


def glass_wall(C, a, b, h, doors=(), t=.05, z0=0.0, mod=1.25, mat="metal_black", kind=4):
    """black steel frame with full-height panes; doors = [(s0, s1, head)] stay open for the door asset"""
    a, b = np.array(a, float), np.array(b, float); L = float(math.dist(a, b)); l = Loc(C.frames, a, math.degrees(math.atan2(*(b - a)[::-1])), z0); s = .035
    block(l, mat, 0, L, -t / 2, t / 2, h - .05, h, .003, "x"); iv = intervals(0, L, [(d[0], d[1]) for d in doors])
    for x0, x1 in iv: block(l, mat, x0, x1, -t / 2, t / 2, 0, .04, .003, "x")
    posts = sorted({0.0, L - s, *[d[0] - s for d in doors], *[d[1] for d in doors]}); cells = []
    for x0, x1 in iv:
        n = max(1, round((x1 - x0) / mod)); cells += [(x0 + (x1 - x0) * i / n, x0 + (x1 - x0) * (i + 1) / n, .04, h - .05) for i in range(n)]; posts += [x0 + (x1 - x0) * i / n - s / 2 for i in range(1, n)]
    for d in doors: cells.append((d[0], d[1], d[2] + .04, h - .05)); block(l, mat, d[0], d[1], -t / 2, t / 2, d[2], d[2] + .04, .003, "x")
    for x in posts: block(l, mat, x, x + s, -t / 2, t / 2, .0, h - .02, .003, "z")
    for x0, x1, q0, q1 in cells:
        if q1 - q0 > .05: C.glass.pane(l.w(x0, 0), l.w(x1, 0), z0 + q0, z0 + q1, mat="glass_partition" if "glass_partition" in MAT else "glass_clear", kind=kind)


# ---------------------------------------------------------------------------- reception hall
def hall(C, r, items):
    g = C.g; F = [f for f in g.faces_of(r)]; E = max((f for f in C.curtain if touches(r.poly, [f]) > 1), key=lambda f: touches(r.poly, [f]), default=None); C.lay(r, "bld_floor_polished", 0, (0, 0)); feat = {}
    for i in items:
        if i["id"] in ("lobby_desk", "lobby_planter_palm", "lobby_screen", "lobby_screen_logo"):
            b = behind(C, i["p"], i.get("rot", 0), r)
            if b: feat.setdefault(id(b[0]), []).append((i["id"], b[1], i))
    for f in F:
        W = Wall(C, f, Z_INFILL + .05); fe = feat.get(id(f))
        if f.column: f.column["facade"] or W.sheet("bld_wall_concrete"); continue
        W.sheet("bld_wall_concrete" if not fe else "bld_joint_dark"); doors = [q for q in f.openings]
        if fe and f.L > 2.2: hall_slats(C, W, fe, items)
        elif f.L > 1.0 and doors and all(q[4].kind not in ("elevator", "shelter") for q in doors) and sum(q[1] - q[0] for q in doors) > .1 * f.L: W.slat(0, f.L, mat="bld_slat_oak", seed=int(f.L * 100), pitch=.07, w=.052, d=.022)
        elif any(q[4].kind == "elevator" for q in doors): W.stone(0, f.L); [portal(C, W, q[4], STONE) for q in doors if q[4].kind == "elevator"]; lift_fittings(C, W, STONE)
        else: W.skirt("bronze_dark", .06, .008)
    if E is None: C.say(f"{r.id}: no glazed front found, reception ceiling without beams"); C.board(g.free([r]), Z_BEAM); return
    beams(C, r, E, items)


def hall_slats(C, W, fe, items):
    f = W.f; W.slat(0, W.L, mat="bld_slat_walnut", seed=7); desk = next((x for i, x, _ in fe if i == "lobby_desk"), None); d = .034
    if desk is not None and not any(i["id"].startswith("lobby_screen") for i in items):
        x = min(max(desk, 1.35), W.L - 1.35); clear = all(b < x - 1.2 or a > x + 1.2 for a, b, c, h in W.holes(.1))
        if clear: C.add("lobby_screen", f.P(x, -d), f.rot + 180, part="furniture", ref="reception")


def beams(C, r, E, items):
    """concrete beams from the glass front to the core, wood-wool boards between them, spiral ducts in every second bay, pendants"""
    g = C.g; A0 = g.free([r]); u, v = E.n, E.t; ang = math.degrees(math.atan2(u[1], u[0])); pt_ = lambda s, d: E.a + v * s + u * d
    q = np.array([c for p in polys(A0) for c in p.exterior.coords]); S = (q - E.a) @ v; s0, s1 = S.min(), S.max(); D = ((q - E.a) @ u).max()
    st = sorted(E.x_of(c["g"].centroid.coords[0]) for c in g.columns if "r" not in c and E.dist(c["g"].centroid.coords[0]) < 2.6 and s0 - 9 < E.x_of(c["g"].centroid.coords[0]) < s1 + 9); ax = []
    if len(st) > 1:
        for a, b in zip(st[:-1], st[1:]): n = max(1, round((b - a) / BAY)); ax += [a + (b - a) * i / n for i in range(n)]
        d = (st[-1] - st[-2]) / max(1, round((st[-1] - st[-2]) / BAY)); ax += [st[-1] + d * i for i in range(12)]; d = (st[1] - st[0]) / max(1, round((st[1] - st[0]) / BAY)); ax = [st[0] - d * i for i in range(12, 0, -1)] + ax
    else: n = max(1, round((s1 - s0) / BAY)); ax = [s0 + (s1 - s0) * (i + .5) / n for i in range(n)]
    ax = [a for a in ax if s0 + .15 < a < s1 - .15]; strip_ = lambda a, b, c=0.0, d=60.0: Polygon([tuple(pt_(a, c)), tuple(pt_(b, c)), tuple(pt_(b, d)), tuple(pt_(a, d))])
    B = []
    for a in ax:
        for p in polys(strip_(a - BEAM / 2, a + BEAM / 2).intersection(A0)):
            if p.area > .3: drop(C.ceil, "bld_beam_concrete", p, Z_BEAM, TOP, .018, rot=ang + 90); C.cover(p, Z_BEAM); B.append(p)
    bu = unary_union(B); fill = A0.intersection(strip_(s0 - 1, s1 + 1, .32)).difference(bu); front = fill.intersection(strip_(s0 - 1, s1 + 1, .32, .35)); fill = fill.difference(front)
    for p in polys(fill):
        if p.area < .05: continue
        org = tuple(pt_(min(((np.array(p.exterior.coords) - E.a) @ v)), .32)); down(C.ceil, "bld_joint_dark", p, Z_INFILL + .045); b = p.buffer(-.018, join_style=2)
        down(C.ceil, "ceiling_woodwool", b, Z_INFILL, ang, org); [C.ceil.sides("ceiling_woodwool", ring(orient(x, 1.0).exterior.coords), Z_INFILL, Z_INFILL + .03) for x in polys(b)]; C.cover(p, Z_INFILL)
    for x in polys(front): drop(C.ceil, "bld_beam_concrete", x, Z_INFILL - .01, TOP, 0); C.cover(x, Z_INFILL - .01)
    bays = list(zip(ax[:-1], ax[1:])); far = D
    for k, (a, b) in enumerate(bays):
        c = a + BEAM / 2 + .36; ln = LineString([tuple(pt_(c, .9)), tuple(pt_(c, far))]).intersection(A0.buffer(-.02))
        if k % 2 == 0:
            for q in getattr(ln, "geoms", [ln]):
                if q.geom_type == "LineString" and q.length > 1.6: n = max(1, round(q.length / 3.0)); m = q.length / n; [C.add("duct_spiral", q.interpolate((i + .5) * m).coords[0], ang, Z_INFILL - .14, wd=[m, A.CAT["duct_spiral"]["size"][1]], part="ceiling", ref="duct") for i in range(n)]
    for k, fr in enumerate((.30, .74)):                                                                                       # conduits under the beams with cameras and detectors
        if not B: break
        ln = LineString([tuple(pt_(ax[0] - BEAM, D * fr)), tuple(pt_(ax[-1] + BEAM, D * fr))]).intersection(A0.buffer(-.05))
        for q in getattr(ln, "geoms", [ln]):
            if q.geom_type == "LineString" and q.length > 1: P = np.array(q.coords); C.ceil.tube([(*P[0], Z_BEAM - .016), (*P[-1], Z_BEAM - .016)], .011, "metal_black", 6)
        for i, a in enumerate(ax):
            p = pt_(a + .12, D * fr + .02)
            if A0.buffer(-.3).covers(Point(p)) and bu.covers(Point(p)): C.add(("cctv_dome", "sprinkler", "smoke_detector")[(i + k) % 3], p, ang, Z_BEAM - (.03 if (i + k) % 3 else .028), part="ceiling")
    if any(i["id"].startswith(("lamp_globe", "lamp_disc", "chandelier")) for i in items): return
    near = lambda p, m: g.mass.distance(Point(p)) > m and A0.covers(Point(p)); seq = ((("lamp_globe", .34), ("lamp_globe_s", .80)), (("lamp_disc_gold", .62),), (("lamp_globe", .76), ("lamp_globe_s", .30)), (("lamp_disc_gold", .40), ("lamp_globe_s", .82)))
    for i, a in enumerate(ax):
        for id, fr in seq[i % 4]:
            p = pt_(a, D * fr)
            if near(p, .8): C.lamp(id, p, ang, Z_BEAM, ref="hall")


# ---------------------------------------------------------------------------- lift hall
def north(C, r, items):
    """tall hall along the slotted wall: stone slabs, light joints, slat wall with the directory, bronze mirror"""
    g = C.g; area = g.free([r]); C.lay(r, "bld_stone_floor", 0, (0, 0)); N = [f for f in C.north if touches(r.poly, [f]) > .5]; F = g.faces_of(r); look = [f for f in F if N and f.n @ N[0].n < -.7 and f.column is None and f.L > 3.6]
    wood = min(look, key=lambda f: float((f.b - N[0].b) @ (N[0].b - N[0].a)) * 0 + min(C_dist(C, f), 1e9), default=None) if look else None; wash = []
    for f in F:
        W = Wall(C, f, Z_NORTH + .1); d = [q for q in f.openings]; f.column and f.column["facade"] or W.sheet("concrete_light")
        if f.column: f.column["facade"] or W.stone(0, f.L, zone=9, seed=3, corner=True); continue
        if f is wood: x0 = wood_part(C, W, items)
        elif not d and f.L > 5 and f not in look: x0 = f.L; slat_field(C, W, .32, .70, "bld_slat_warm")
        else: x0 = f.L; W.stone(0, f.L, seed=int(abs(f.a[0]) * 10) % 97 + 1)
        [portal(C, W, q[4], STONE) for q in d if q[4].kind == "elevator"]; lift_fittings(C, W, STONE)
        if f in look: wash.append(LineString([tuple(f.a), tuple(f.b)]))
        if f in look and f.L > 5.5 and f is not wood: light_line(C, W, .30, 0, Z_NORTH, STONE)
    piers(C, r, N); w = unary_union(wash).buffer(.02, cap_style=2) if wash else None; g2 = area
    if w is not None: g2 = cove(C, area, Z_NORTH, .14, .11, which=w)
    C.board(g2, Z_NORTH, "bld_plaster_beige", lip=.10); C.cover(area, Z_NORTH); hang_north(C, r, area, look, N, items)


def emblem(l, x, z, w, y=0.0, mat="gold_brushed", t=.006, tag=True):
    """STATUS mark (and line below it) as thin raised metal letters on a wall plane; l = local frame, x, z = centre and baseline of the lower row"""
    J = json.loads((ROOT / "data/brand/logo.json").read_text())
    for q in J["mark"] + (J["tagline"] if tag else []):
        o = [(x + p[0] * w, z + p[1] * w) for p in q["outer"]]; hs = [[(x + p[0] * w, z + p[1] * w) for p in h] for h in q.get("holes", [])]; g = orient(Polygon(o, hs).buffer(0).simplify(.0012), 1.0)
        for p in polys2(g):
            p = orient(p, 1.0); flat(l, mat, p, y - t)
            for r in [p.exterior, *p.interiors]:
                c = list(r.coords)
                for a, b in zip(c[:-1], c[1:]): l.quad(mat, (a[0], y, a[1]), (b[0], y, b[1]), (b[0], y - t, b[1]), (a[0], y - t, a[1]))


def status_block(C, halls, north, taken):
    """dark stone block with the emblem in front of the glass at the end of the lift hall, leaves of brass above it (skipped without room)"""
    if any(i["id"] == "lobby_leaf_cloud" for i in taken) or not north: return
    c = np.array(max(north, key=lambda r: r.poly.area).poly.centroid.coords[0]); g = C.g; best = None; W_, D_ = 2.2, .42
    foot = [box_at(np.array(i["p"], float), np.array([math.cos(math.radians(i.get("rot", 0))), math.sin(math.radians(i.get("rot", 0)))]), *(k * q / 2 for q in (i.get("wd") or A.CAT.get(i["id"], {}).get("size", (1, 1))[:2]) for k in (-1, 1))) for i in taken if not i["id"].startswith(("lamp", "rug"))]
    for r in halls:
        free = g.free([r]).buffer(-.35)
        for f in C.curtain:
            if touches(r.poly, [f]) < 2: continue
            for x in np.arange(1.3, f.L - 1.2, .2):
                for d in (1.15, 1.5, 1.9):
                    p = np.array(f.P(x, -d)); b = box_at(p, f.t, -W_ / 2, W_ / 2, -D_ / 2, D_ / 2); clear = min([Point(q["p"]).distance(b) for q in g.facade_doors if q.get("facade") == f.facade["id"]] or [9]); v = c - p; a = math.degrees(math.acos(min(1, abs(float(v @ f.n)) / np.hypot(*v))))
                    if not free.covers(b) or clear < 1.9 or any(b.distance(q) < .55 for q in foot): continue
                    e = np.hypot(*v) * 0 + a + d * 2
                    if best is None or e < best[0]: best = (e, p, f)
    if not best: C.g.notes.append("no free place for the STATUS block in front of the glass"); return
    _, p, f = best; l = Loc(C.walls, p, f.rot + 180); block(l, "bld_stone_dark", -W_ / 2, W_ / 2, -D_ / 2, D_ / 2, .0, .98, .006, "x", skip="d"); emblem(l, 0, .30, .62, -D_ / 2, "bld_label"); C.lamp("lobby_leaf_cloud", f.P(f.x_of(p), -float((p - f.a) @ f.n) - .1), f.rot, ref="emblem"); C.busy.append(box_at(p, f.t, -1.3, 1.3, -.5, .5))


def C_dist(C, f):
    """distance of the far end of a face from the glazed front: the wood stands next to the glass"""
    G = [q for q in C.curtain]; m = Point(tuple(f.b if f.t @ (f.b - f.a) > 0 else f.a)); return min([LineString([tuple(q.a), tuple(q.b)]).distance(m) for q in G] or [9e9])


def wood_part(C, W, items):
    """end of the lift wall towards the glass front: bronze mirror, then slats with the directory, the rest is stone"""
    L = W.L; e = 1.30 if L > 5.2 else .9; s = min(3.1, L * .42); x1 = L; x0 = L - e; xs = x0 - s
    hol = [h for h in W.holes(.1) if h[1] > xs]
    if hol: xs = min(x0 - .8, max(h[1] for h in hol)) if max(h[1] for h in hol) < x0 - 1.4 else x0 - s
    W.panel(x0, x1 - .003, "bld_mirror_bronze", 0, None, .65, (1.05, 2.1, CUT, 4.2, 5.2), t=.034); W.slat(xs, x0, mat="bld_slat_warm", seed=11, pitch=.088, w=.062, d=.032); W.stone(0, xs - .012, seed=5); light_line(C, W, xs - .02, 0, Z_NORTH, STONE)
    if not any(i["id"] == "lobby_directory" for i in items): C.add("lobby_directory", W.f.P((xs + x0) / 2, -.037), W.f.rot + 180, ref="directory")
    return xs


def slat_field(C, W, a, b, mat):
    x0, x1 = W.L * a, W.L * b; W.stone(0, x0 - .014, seed=8, corner=False); W.stone(x1 + .014, W.L, seed=9); W.slat(x0, x1, mat=mat, seed=5, pitch=.088, w=.062); light_line(C, W, x0 - .022, 0, W.top - .1, STONE); light_line(C, W, x1 + .022, 0, W.top - .1, STONE)


def piers(C, r, N):
    """stone in front of the plaster of the slotted wall; the slots stay open"""
    for f in N:
        ln = LineString([tuple(f.a), tuple(f.b)]).intersection(r.poly.buffer(.08))
        for q in getattr(ln, "geoms", [ln]):
            if q.geom_type != "LineString" or q.length < .3: continue
            x0, x1 = sorted(f.x_of(c) for c in (q.coords[0], q.coords[-1])); h = Face(); h.__dict__.update(f.__dict__); W = Wall(C, h, Z_NORTH + .1); y = -.004; H_ = []
            for o in f.openings: H_.append((o[0], o[1], o[2] - .2 if o[2] <= .02 else o[2], o[3]))
            W.lo, W.hi = on(C.walls, f, 0, y), on(C.ceil, f, 0, y); W.f = h; h.openings = []; h.ends = [0, 0]; cuts = [(a, b) for a, b, *_ in H_]
            for a, b in intervals(x0, x1, cuts):                                                                              # piers: one slab wide
                for l, za, zb in W.split(0, max([o[3] for o in H_] or [Z_NORTH])): cladding(l, a, b, za, zb, (1.56,) if za < 1 else (4.7,), "bld_stone_wall", int(a * 13) + 1, t=STONE - .004, widths=(1.3, 1.6), sides=True)
            top = max([o[3] for o in H_] or [0])
            if top and top < Z_NORTH: cladding(W.hi, x0, x1, top, Z_NORTH + .1, (), "bld_stone_wall", 4, t=STONE - .004, widths=(1.0, 2.0, 1.5), sides=True)
            for a, b in intervals(x0, x1, cuts):                                                                              # lamp in the floor in front of every pier
                if b - a > .5: p = f.P((a + b) / 2, -.16); lathe(Loc(C.floor, p), "steel_brushed", (0, 0, 0), [(.075, 0), (.072, .003), (.055, .003), (.055, .0005)], 16); C.led.flat("bld_uplight", [(p[0] + .055 * math.cos(t), p[1] + .055 * math.sin(t)) for t in np.linspace(0, 2 * math.pi, 13)[:-1]], (), .0012, True)


def spread(area, d, m, seed=0):
    """points at least d apart and m from the edge, the roomiest places first"""
    out = []; g = area.buffer(-m)
    if g.is_empty: return out
    x0, y0, x1, y1 = g.bounds; P = [(x, y) for x in np.arange(x0, x1, .5) for y in np.arange(y0, y1, .5) if g.covers(Point(x, y))]; b = area.boundary; w = {p: b.distance(Point(p)) for p in P}
    for p in sorted(P, key=lambda p: -w[p]):
        if all(math.dist(p, q) >= d for q in out): out.append(p)
    return out


def hang_north(C, r, area, look, N, items):
    if not any(i["id"].startswith(("chandelier", "lamp_")) for i in items):
        rot = N[0].rot if N else 0
        for p in spread(area, 7.0, 1.9)[:3]: C.lamp("chandelier_ring", p, rot + 12, Z_NORTH, ref="lift hall")
    for f in look:                                                                                                            # black track with spots along the wall
        n = max(1, int((f.L - .6) / 2.4))
        for i in range(n):
            p = f.P(.3 + (f.L - .6) * (i + .5) / n, -1.35)
            if area.buffer(-.2).covers(Point(p)): C.lamp("lamp_track", p, f.rot, Z_NORTH, ref="wash")
    for q in N:
        for o in q.openings[1::3]:
            p = q.P((o[0] + o[1]) / 2 + 1.0, -.75)
            if area.buffer(-.2).covers(Point(p)): C.spot(p, Z_NORTH, .05, "bld_spot_lobby")
    for i, p in enumerate(spread(area, 4.2, .9)): C.add(("sprinkler", "smoke_detector", "sprinkler", "diffuser_slot")[i % 4], (p[0] + .3, p[1] + .7), N[0].rot if N else 0, Z_NORTH, part="ceiling") if area.buffer(-.7).covers(Point(p[0] + .3, p[1] + .7)) else None


# ---------------------------------------------------------------------------- lift lobby, corridors
def lift(C, r):
    """small lobby between the lifts: stone walls, steel portals, light joint around a plain ceiling"""
    g = C.g; area = g.free([r]); C.lay(r, "bld_stone_floor", 0, tuple(r.poly.centroid.coords[0]))
    for f in g.faces_of(r):
        W = Wall(C, f, Z_LIFT + .1); W.sheet("concrete_light"); W.stone(0, f.L, seed=int(f.L * 10) % 50 + 2, zone=2.2, corner=False); [portal(C, W, q[4], STONE) for q in f.openings if q[4].kind == "elevator"]; lift_fittings(C, W, STONE)
    k = cove(C, area, Z_LIFT, .13, .10); C.board(k, Z_LIFT, "bld_plaster_beige", lip=.09); C.cover(area, Z_LIFT); x0, y0, x1, y1 = area.bounds; n = max(2, round(max(x1 - x0, y1 - y0) / 1.6)); L = y1 - y0 > x1 - x0
    for i in range(n): t = (i + .5) / n; C.spot(((x0 + x1) / 2, y0 + (y1 - y0) * t) if L else (x0 + (x1 - x0) * t, (y0 + y1) / 2), Z_LIFT, .05, "bld_spot_lobby")


def corridor(C, r, high=()):
    """corridors: warm plaster, bronze skirting, flush light line; high = neighbouring zones with a taller ceiling"""
    g = C.g; area = g.free([r]); C.lay(r, "bld_floor_polished" if r.d.get("parent") else "porcelain_corridor", 0, (0, 0)); hd = [C.header(r.poly, q.poly, Z_CORR - .3 if False else Z_CORR, "bld_wall_concrete" if q.style == "hall" else "bld_stone_wall") for q in high if r.poly.distance(q.poly) < .01]; ex = unary_union([h for h in hd if not h.is_empty]) if hd else Polygon()
    for f in g.faces_of(r):
        W = Wall(C, f, Z_CORR + .06); W.sheet("bld_plaster_beige" if f.column is None else "bld_wall_concrete"); W.skirt("bronze_dark", .07, .008)
    a = area.difference(ex.buffer(.001)); slots = []
    for p in polys(a.buffer(-.35, join_style=2)):                                                                             # light lines on the axis of the straight stretches
        for x0, y0, x1, y1 in cover_rects(p):
            w, h = x1 - x0, y1 - y0
            if max(w, h) > 1.6 and min(w, h) > .2: c = ((x0 + x1) / 2, (y0 + y1) / 2); b = sbox(x0 + .1, c[1] - .03, x1 - .1, c[1] + .03) if w > h else sbox(c[0] - .03, y0 + .1, c[0] + .03, y1 - .1); slots += [b] if all(b.distance(q) > .3 for q in slots) else []
    S = unary_union(slots) if slots else None; C.board(a, Z_CORR, holes=S)
    if S is not None: C.glow("lamp_common", S, Z_CORR + .012)
    C.cover(a, Z_CORR)


def cover_rects(p, k=6):
    """largest axis-parallel rectangles of a polygon, greedy (candidates from the corner coordinates, checked cell by cell)"""
    out = []; g = p
    for _ in range(k):
        if g.is_empty or g.area < .3: break
        c = [q for s in polys(g) for r in [s.exterior, *s.interiors] for q in r.coords]; X, Y = np.array(sorted({round(q[0], 3) for q in c})), np.array(sorted({round(q[1], 3) for q in c}))
        X, Y = (np.unique(np.r_[A_[:: max(1, len(A_) // 22)], A_[-1]]) for A_ in (X, Y)); mx, my = np.meshgrid((X[:-1] + X[1:]) / 2, (Y[:-1] + Y[1:]) / 2, indexing="ij"); S = np.zeros((len(X), len(Y)), int); S[1:, 1:] = contains_xy(g, mx, my).cumsum(0).cumsum(1)
        i0, i1 = np.triu_indices(len(X), 1); j0, j1 = np.triu_indices(len(Y), 1); n = S[i1][:, j1] - S[i0][:, j1] - S[i1][:, j0] + S[i0][:, j0]; full = n == (i1 - i0)[:, None] * (j1 - j0)[None]; A_ = np.where(full, (X[i1] - X[i0])[:, None] * (Y[j1] - Y[j0])[None], 0.0)
        G = g.buffer(.004); hit = None
        for q in np.argsort(-A_, axis=None)[:400]:
            a, b = np.unravel_index(q, A_.shape)
            if A_[a, b] < .3: break
            r = (X[i0[a]], Y[j0[b]], X[i1[a]], Y[j1[b]])
            if G.contains(sbox(*r)): hit = tuple(float(v) for v in r); break
        if hit is None: break
        out.append(hit); g = g.difference(sbox(*hit).buffer(.05))
    return out


def lobby(C):
    from l00_finish import meet
    zoning(C); g = C.g; Z = sorted((r for r in g.rooms if r.style in ("hall", "north", "lift", "corridor", "meet")), key=lambda r: r.style == "meet"); tall = [r for r in Z if r.style in ("hall", "north")]; IT = {}
    for k, i in g.items():
        r = g.room_at(i["p"], .3); IT.setdefault(r.id if r else None, []).append(i)
    for r in Z:
        q = IT.get(r.id, [])
        if r.style == "hall": hall(C, r, q)
        elif r.style == "north": north(C, r, q)
        elif r.style == "lift": lift(C, r)
        elif r.style == "meet": meet(C, r, q)
        else: corridor(C, r, tall)
    status_block(C, [r for r in tall if r.style == "hall"], [r for r in tall if r.style == "north"], [i for q in IT.values() for i in q])
    for a in [r for r in tall if r.style == "north"]:                                                                         # closing beam between the two ceilings
        for b in [r for r in tall if r.style == "hall"]:
            h = C.header(a.poly, b.poly, Z_BEAM, "bld_beam_concrete", .45, ch=.018)
            e = a.poly.buffer(.02).intersection(b.poly.buffer(.02))
            if not e.is_empty: c = np.array(e.minimum_rotated_rectangle.exterior.coords); i = int(np.argmax([math.dist(c[k], c[k + 1]) for k in range(4)])); p, q = (c[i] + c[(i + 3) % 4]) / 2, (c[i + 1] + c[(i + 2) % 4]) / 2; C.strip(p, q, "brass_brushed" if "brass_brushed" in MAT else "gold_brushed", .02)
    return IT
