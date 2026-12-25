"""Reception hall, lift hall, lift lobby and corridors of the ground floor (brochure pages with the reception desk and the tall lift hall)."""
from l00_ctx import *
from shapely import contains_xy

Z_BEAM, Z_INFILL, Z_NORTH, Z_LIFT, Z_CORR = TOP - 1.08, TOP - .57, TOP - .45, 3.36, 3.00
BEAM, BAY, DUCT = .42, 2.65, .17                             # width of a beam, wanted spacing, radius of the spiral ducts (as in the picture)
SLAT = dict(pitch=.075, w=.054, d=.030, ch=.003)             # battens, pitch measured in the brochure picture of the reception
SCREEN_UP, DOORWAY = .32, 2.35                               # screen above the desk (1.68 to 3.07 m); lintel where a corridor opens into the reception hall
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
    enclosures(C); g = C.g; N = g.envelope_faces("punched"); G = g.envelope_faces("curtain"); C.north, C.curtain = N, G; low = [LineString([w["a"], w["b"]]) for w in g.glass if 0 < float(w.get("h") or 0) < 4]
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
                if q.area < 2.5 or touches(q, G) > 1 or sum(q.buffer(.12).intersection(l).length for l in low) > 2.5: wide = wide.union(q.buffer(2e-4, join_style=2)).intersection(p)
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
        r.open, r.over = getattr(r, "open", None), getattr(r, "over", [])
    for w in g.glass:                                                                                                         # a glass box in the reception hall has no ceiling of its own
        a, b = np.array(w["a"], float), np.array(w["b"], float); n = left(unit(b - a)) * (w["t"] / 2 + .3); q = [g.room_at((a + b) / 2 + n * k, .3) for k in (1, -1)]
        for x, y in (q, q[::-1]):
            if x is not None and y is not None and x.style == "meet" and y.style == "hall" and x.open is None: x.open = y; y.over = [*y.over, x]


def behind(C, p, rot, room=None, reach=4.0):
    """(face, x, distance) of the wall behind a piece of furniture"""
    a = math.radians(rot + 90); fr = np.array([math.cos(a), math.sin(a)]); best = None
    for f in C.g.faces:
        if f.room is None or f.n @ fr < .9 or (room is not None and f.room is not room): continue
        x, d = f.x_of(p), f.dist(p)
        if -.05 < x < f.L + .05 and -.1 < d < reach and (best is None or d < best[2]): best = (f, x, d)
    return best


# ---------------------------------------------------------------------------- details
def portal(C, W, o, t, mat="bld_portal", w=.05, proud=.016):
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
    for l, a, b in W.split(z0, z1): part = Loc(C.led if a < CUT - .01 else C.lights, W.f.P(0), W.f.rot, 0); rect(part, "lobby_led0", x - w / 2, x + w / 2, a, b, -t - .0015); C.lamps.append(dict(office=0, c=[*(round(q, 3) for q in W.f.P(x, -t - .002)), round((a + b) / 2, 3)], size=[round(b - a, 3), w], rot=round(W.f.rot, 2), klm=round(math.pi * MAT["lobby_led0"]["emit"]["knits"] * w * (b - a), 3), color=MAT["lobby_led0"]["emit"]["color"], kind="vertical", n=[round(float(q), 4) for q in (*W.f.n, 0)]))


def cove(C, poly, z, w=.10, up=.09, mat="bld_led_cove", led=.03, close="ceiling_gypsum", which=None):
    """light joint between ceiling and wall: the board stops w before the wall, a strip above it washes the wall; returns the area left for the board"""
    keep = poly.buffer(-w, join_style=2) if which is None else poly.difference(which.buffer(w, join_style=2)); gap = poly.difference(keep); C_ = C.ceil; down(C_, close, gap, z + up)
    band_ = (poly.buffer(-w * .35, join_style=2) if which is None else poly.difference(which.buffer(w * .35, join_style=2))); band_ = band_.difference(band_.buffer(-led, join_style=2) if which is None else poly.difference(which.buffer(w * .35 + led, join_style=2)))
    C.glow(mat, band_, z + up - .004, "cove"); return keep


# glazing seen across the frame: (u into the pane, y from the middle of the glass, material); 3 mm gasket on the glass, then a bead of 15 x 15 mm
BEAD = (((.018, 0), (.018, .0036), (.0172, .0045), (.0150, .0045)), "rubber_black"), (((.015, .0045), (.015, .0187), (.0142, .0195), (0, .0195)), None)


def beads(l, x0, x1, z0, z1, mat, screws=0):
    """gasket and glazing bead with mitred corners on both sides of a pane between the bars x0..x1, z0..z1; screws = side with a fixing screw every 250 mm"""
    loop = lambda u: ((x0 + u, z0 + u), (x1 - u, z0 + u), (x1 - u, z1 - u), (x0 + u, z1 - u))
    for k in (1, -1):
        for prof, m in BEAD:
            v = 0.0
            for (u0, y0), (u1, y1) in zip(prof[:-1], prof[1:]):
                A, B = loop(u0), loop(u1); w = math.hypot(u1 - u0, y1 - y0)
                for i in range(4):
                    j = (i + 1) % 4; q = [(*A[i], y0), (*A[j], y0), (*B[j], y1), (*B[i], y1)]; e = i % 2; g = [p[e] for p in q]; uv = list(zip((v, v, v + w, v + w), g)); q = [(p[0], k * p[2], p[1]) for p in q]
                    if k < 0: q, uv = q[::-1], uv[::-1]
                    l.quad(m or mat, *q, uv)
                v += w
    if not screws: return
    a = np.arange(8) * math.pi / 4 + .39
    for i in range(4):
        (xa, za), (xb, zb) = loop(.0152)[i], loop(.0152)[(i + 1) % 4]; L = math.hypot(xb - xa, zb - za); n = max(1, round((L - .10) / .25)); t = np.array([xb - xa, zb - za]) / L; m = np.array([-t[1], t[0]])          # m = into the pane
        for c in np.linspace(.05, L - .05, n + 1):
            for r, d, mm, col in ((.0030, 0.0, "steel_brushed", (.42, .42, .42, 1)), (.0013, .0002, "rubber_black", None)):
                P = [(xa + t[0] * (c + r * math.cos(b)) + m[0] * d, screws * (.0125 + r * math.sin(b)), za + t[1] * (c + r * math.cos(b)) + m[1] * d) for b in a]
                if np.dot(np.cross(np.subtract(P[1], P[0]), np.subtract(P[2], P[0])), (m[0], 0, m[1])) < 0: P = P[::-1]
                l.tris(mm, P, [(p[0], p[1]) for p in P], [(0, q, q + 1) for q in range(1, 7)], [(m[0], 0, m[1])] * 8, col)


def glass_wall(C, a, b, h, doors=(), t=.05, z0=0.0, mod=1.25, mat="metal_black", kind=4, cap=.05, wide=(), screws=0):
    """black steel frame with full-height panes, gaskets and glazing beads; doors = [(s0, s1, head)] stay open for the door asset, wide = [(s0, s1)] posts where a wall ends at the glass"""
    a, b = np.array(a, float), np.array(b, float); L = float(math.dist(a, b)); l = Loc(C.frames, a, math.degrees(math.atan2(*(b - a)[::-1])), z0); s = .035
    block(l, mat, 0, L, -t / 2, t / 2, h - cap, h, .003, "x"); iv = intervals(0, L, [(d[0], d[1]) for d in doors] + list(wide))
    for x0, x1 in iv: block(l, mat, x0, x1, -t / 2, t / 2, 0, .04, .003, "x")
    posts = sorted({0.0, L - s, *[d[0] - s for d in doors], *[d[1] for d in doors]}); cells = []
    for x0, x1 in iv:
        n = max(1, round((x1 - x0) / mod)); cells += [(x0 + (x1 - x0) * i / n, x0 + (x1 - x0) * (i + 1) / n, .04, h - cap) for i in range(n)]; posts += [x0 + (x1 - x0) * i / n - s / 2 for i in range(1, n)]
    for d in doors: cells.append((d[0], d[1], d[2] + .04, h - cap)); block(l, mat, d[0], d[1], -t / 2, t / 2, d[2], d[2] + .04, .003, "x")
    for x in posts: block(l, mat, x, x + s, -t / 2, t / 2, .0, h - .02, .003, "z")
    for x0, x1 in wide: block(l, mat, x0, x1, -t / 2, t / 2, .0, h - .02, .003, "z")
    for x0, x1, q0, q1 in cells:
        if q1 - q0 > .05: C.glass.pane(l.w(x0, 0), l.w(x1, 0), z0 + q0, z0 + q1, mat="glass_partition" if "glass_partition" in MAT else "glass_clear", kind=kind)
        if q1 - q0 > .08:
            free = max(intervals(x0, x1, [(x, x + s) for x in posts] + list(wide)), key=lambda q: q[1] - q[0], default=(0, 0))
            if free[1] - free[0] > .08: beads(l, *free, q0, q1, mat, screws)


# ---------------------------------------------------------------------------- reception hall
def saw_cuts(C, r, items):
    """lines of the saw cuts in the polished floor of the hall: across it at the columns and once between them, clear of the desk; along the middle of the glass room, which is a field of its own;
    along the wall behind the desk where a recess opens in it"""
    g = C.g; E = max((f for f in C.curtain if touches(r.poly, [f]) > 1), key=lambda f: touches(r.poly, [f]), default=None)
    if E is None: return None
    A0 = g.free([r]); q = (np.array([c for p in polys(A0) for c in p.exterior.coords]) - E.a) @ np.stack([E.t, E.n], 1); lo, hi = q.min(0), q.max(0); at = lambda s, d: tuple(E.a + E.t * s + E.n * d); along = lambda p: (np.asarray(p, float) - E.a) @ E.t
    st = sorted({round(float(along(c["g"].centroid.coords[0])), 3) for c in g.columns if "r" not in c and E.dist(c["g"].centroid.coords[0]) < 2.6 and lo[0] - .6 < along(c["g"].centroid.coords[0]) < hi[0] + .6}); S = list(st)
    desk = [(along(i["p"]) - A.CAT["lobby_desk"]["size"][0] / 2 - .2, along(i["p"]) + A.CAT["lobby_desk"]["size"][0] / 2 + .2) for i in items if i["id"] == "lobby_desk" and A.CAT.get("lobby_desk")]
    for a, b in zip(st[:-1], st[1:]):
        for m in np.linspace(a, b, max(2, math.ceil((b - a) / 5) + 1))[1:-1]:
            for d0, d1 in desk: m = min((d0, d1), key=lambda e: abs(e - m)) if d0 < m < d1 and min(max(d0 - a, b - d0), max(d1 - a, b - d1)) < 5 else m
            S.append(float(m))
    box_ = next((o for o in g.rooms if getattr(o, "open", None) is r), None); mid, end = (lo[1] + hi[1]) / 2, (lo[0], hi[0])
    if box_ is not None:                                                                                                       # its front wall is the first line across, its middle the line along the hall
        k = (np.array(box_.poly.exterior.coords) - E.a) @ np.stack([E.t, E.n], 1); mid = float(k[:, 1].min() + k[:, 1].max()) / 2; c = float(np.mean(st)) if st else hi[0]; e = float(max(k[:, 0]) + .03 if k[:, 0].mean() < c else min(k[:, 0]) - .03); S.append(e); end = (e, hi[0] + 9) if k[:, 0].mean() < c else (lo[0] - 9, e)
    main = max((f for f in g.faces_of(r) if f.n @ E.n < -.95 and any(i["id"] == "lobby_desk" and (np.array(i["p"]) - f.a) @ f.n < 3 for i in items)), key=lambda f: f.L, default=None); L = [LineString([at(s, -1), at(s, 60)]) for s in S] + [LineString([at(end[0], mid), at(end[1], mid)])]
    if main is not None: L += [x for x in polys2lines(LineString([tuple(main.a - main.t * 30), tuple(main.b + main.t * 30)]).intersection(A0.buffer(-.02))) if .8 < x.length < 3]
    return L


def polys2lines(g): return [x for x in getattr(g, "geoms", [g]) if x.geom_type == "LineString" and x.length > .01]


def cut_floor(C, r, poly=None, w=.004):
    """polished floor with its saw cuts, 4 mm wide; grey sealant lies just below the floor, flat (so it takes the baked light of the floor) but shaded hollow. The last 8 mm of the floor darken a little towards the cut: from far away
    the line is wide and faint instead of thin and dark, so it does not break into dashes"""
    area = poly if poly is not None else C.area(r); L = getattr(C, "cuts", None) or []; e = .008; cut, rim = (unary_union([x.buffer(w / 2 + k, cap_style=2, join_style=2) for x in L] or [Polygon()]) for k in (0, e)); C.lay(r, "bld_floor_polished", 0, (0, 0), area.difference(rim) if L else area); done = Polygon()
    for p in polys(rim.difference(cut).intersection(area)) if L else ():
        if p.area < 1e-6: continue
        v, t = triangulate(ring(orient(p, 1.0).exterior.coords), [ring(h.coords) for h in p.interiors]); d = np.array([cut.distance(Point(q)) for q in v]); k = np.interp(d, (0, e), (.88, 1)); C.floor.tris("bld_floor_polished", np.c_[v, np.zeros(len(v))], v, t, np.tile((0, 0, 1.0), (len(v), 1)), np.c_[k, k, k, np.ones(len(v))])
    laid = getattr(C, "sealed", Polygon()); new = []                                                                          # strips of the rooms before this one
    for x in L:
        for q in polys2lines(x.intersection(area).difference(done).difference(laid)):
            a, b = np.array(q.coords[0]), np.array(q.coords[-1]); u = (b - a) / math.dist(a, b); a, b = (p + u * k * (.003 if area.exterior.distance(Point(p)) < 1e-4 else 0) for p, k in ((a, -1), (b, 1))); new.append(LineString([a, b]).buffer(w / 2 + .001, cap_style=2)); n = math.dist(a, b); l = Loc(C.floor, a, math.degrees(math.atan2(*(b - a)[::-1]))); h = w / 2 + .001
            P = [(t, y, -.0008) for y in (-h, 0, h) for t in (0, n)]; l.tris("silicone_joint", P, [(p[1], p[0]) for p in P], [(0, 1, 3), (0, 3, 2), (2, 3, 5), (2, 5, 4)], [(0, k, 1) for k in (.4, .4, 0, 0, -.4, -.4)], (.775, .755, .745, 1))
        done = done.union(x.buffer(w / 2 + .001, cap_style=2))
    C.sealed = unary_union([laid, *new])


def hall(C, r, items):
    g = C.g; F = [f for f in g.faces_of(r)]; E = max((f for f in C.curtain if touches(r.poly, [f]) > 1), key=lambda f: touches(r.poly, [f]), default=None); cut_floor(C, r); feat = {}
    for i in items:
        if i["id"] in ("lobby_desk", "lobby_planter_palm", "lobby_screen", "lobby_screen_logo"):
            b = behind(C, i["p"], i.get("rot", 0), r)
            if b: feat.setdefault(id(b[0]), []).append((i["id"], b[1], i))
    main = max((f for f in F if feat.get(id(f))), key=lambda f: (any(q[0] == "lobby_desk" for q in feat[id(f)]), f.L), default=None); palms = [np.array(i["p"], float) for i in items if i["id"] == "lobby_planter_palm"]; clad = {q.get("of") for q in g.structures.get("column_cladding", [])}
    for f in F:
        W = Wall(C, f, Z_INFILL + .05); fe = feat.get(id(f)); mid = np.array(f.P(f.L / 2))
        if f.column:
            if f.column["facade"]: continue
            near = (f.column["id"] in clad if clad else palms and f.column["g"].distance(Point(min(palms, key=lambda p: math.dist(p, mid)))) < 2.0) and f.L > .25          # the pier behind the palms wears slats
            W.sheet("bld_joint_dark" if near else "bld_wall_concrete"); near and W.slat(0, f.L, mat="bld_slat_walnut", seed=13, **SLAT); continue
        fin = f.wall is not None and any(q is not f and q.wall is f.wall and q.room is r and q.n @ f.n < -.9 for q in F) and f.L < 4.5                                  # short wall that stands free in the hall
        W.sheet("bld_wall_concrete" if not fe and not fin else "bld_joint_dark"); doors = [q for q in f.openings]
        if fe and f.L > 2.2: hall_slats(C, W, fe, items, f)
        elif fin and f.L > .9: W.slat(0, f.L, mat="bld_slat_walnut", seed=13, **SLAT)
        elif main is not None and f.n @ main.n > .95 and abs((mid - main.a) @ main.n) < .6 and doors and all(q[4].kind != "elevator" for q in doors):                                      # doorway next to the desk wall: bare concrete, light oak on what is left of the wall
            iv = [q for q in intervals(0, f.L, [(q[0] - .42, q[1] + .42) for q in doors]) if q[1] - q[0] > 2.0]; W.skirt("bronze_dark", .06, .008, skip=iv); [oak_boards(W, *q) for q in iv]
        elif main is not None and f.n @ main.n > .95 and f.L > 2.0 and abs((mid - main.a) @ main.n) < .6 and not doors: oak_boards(W, 0, f.L)               # the lift wall goes on in light oak
        elif f.L > 1.0 and doors and all(q[4].kind not in ("elevator", "shelter") for q in doors) and sum(q[1] - q[0] for q in doors) > .1 * f.L: oak_boards(W, 0, f.L)
        elif any(q[4].kind == "elevator" for q in doors): W.stone(0, f.L); [portal(C, W, q[4], STONE) for q in doors if q[4].kind == "elevator"]; lift_fittings(C, W, STONE)
        else: W.skirt("bronze_dark", .06, .008)
    if E is None: C.say(f"{r.id}: no glazed front found, reception ceiling without beams"); C.board(g.free([r]), Z_BEAM); return
    beams(C, r, E, items)


def oak_boards(W, x0, x1, t=.014, pitch=.075):
    """oak boards with shallow grooves, pitch as in the brochure picture; the grooves are drawn in the texture (modelled lines of one pixel break into dashes). A field starts and ends in a groove"""
    if W.at_glass: return
    k = max(1, round((x1 - x0) / pitch)) * pitch / (x1 - x0); j = int(W.L * 1000)
    for l, a, b in W.split(0.0):
        for q in polys2(W.region(x0, x1, a, b, LAP)): plate(l, "bld_oak_boards", q, 0, t, 0, (j % 16 * pitch - x0 * k, j % 7 * .33), uvs=(k, .5))
    W.ends(x0, x1, t, "bld_slat_oak")


def hall_slats(C, W, fe, items, f):
    """walnut slats behind the desk; a strip of concrete stays at the corner of the lift hall"""
    a = [.44 if e > 0 and any(q.style == "north" and q.poly.distance(Point(c)) < .3 for q in C.g.rooms) else 0 for e, c in zip(f.ends, (f.a, f.b))]; x0, x1 = a[0], W.L - a[1]
    for p, q in ((0, x0), (x1, W.L)): q - p > .05 and W.sheet("bld_wall_concrete", p, q, y=-.006)
    W.slat(x0, x1, mat="bld_slat_walnut", seed=7, **SLAT); desk = next((x for i, x, _ in fe if i == "lobby_desk"), None); d = .034
    if desk is not None and not any(i["id"].startswith("lobby_screen") for i in items):
        x = min(max(desk, 1.35), W.L - 1.35); clear = all(b < x - 1.2 or a > x + 1.2 for a, b, c, h in W.holes(.1))
        if clear: C.add("lobby_screen", f.P(x, -d), f.rot + 180, SCREEN_UP, part="furniture", ref="reception")


def beams(C, r, E, items):
    """concrete beams from the glass front to the core, wood-wool boards between them, a spiral duct in every bay, pendants"""
    g = C.g; A0 = g.free([r, *r.over]).buffer(.05, join_style=2).buffer(-.05, join_style=2).difference(g.mass); u, v = E.n, E.t; ang = math.degrees(math.atan2(u[1], u[0])); pt_ = lambda s, d: E.a + v * s + u * d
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
        down(C.ceil, "bld_woodwool", b, Z_INFILL, ang, org); [C.ceil.sides("bld_woodwool", ring(orient(x, 1.0).exterior.coords), Z_INFILL, Z_INFILL + .03) for x in polys(b)]; C.cover(p, Z_INFILL)
    for x in polys(front): drop(C.ceil, "bld_beam_concrete", x, Z_INFILL - .01, TOP, 0); C.cover(x, Z_INFILL - .01)
    bays = list(zip(ax[:-1], ax[1:])); far = D; C.ducts = []
    for k, (a, b) in enumerate(bays):
        c = a + BEAM / 2 + .30; ln = LineString([tuple(pt_(c, .9)), tuple(pt_(c, far))]).intersection(A0.buffer(-.02))
        if b - a > BEAM + .9:
            for q in getattr(ln, "geoms", [ln]):
                if q.geom_type != "LineString" or q.length < 1.6: continue
                C.ducts.append((q, v)); p0, p1 = (np.array(e) for e in (q.coords[0], q.coords[-1])); end = [any(x.exterior.distance(Point(e)) < .06 for x in polys(A0)) for e in (p0, p1)]
                spiral_duct(Loc(C.ceil, p0, math.degrees(math.atan2(*(p1 - p0)[::-1])), Z_INFILL - .08 - DUCT), q.length, DUCT, .08 + DUCT, end, "bld_duct_zinc")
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
            if near(p, .8): hang(C, id, p, ang, ref="hall")


PENDANT = dict(lamp_globe=1.15, lamp_globe_s=1.15, lamp_disc_gold=1.25)                                                        # scale below the tall ceilings


def hang(C, id, p, rot=0.0, z=None, s=None, ref=None, more=None):
    """pendant below the ceiling at p; beside a duct instead of through it, with a longer rod if the layout hangs it lower"""
    p = np.array(p, float); top = C.ceil_at(p); tall = top > 4.4
    for q, v in getattr(C, "ducts", []):
        if tall and q.distance(Point(p)) < .23: m = q.interpolate(q.project(Point(p))).coords[0]; e = float((p - m) @ v); p = np.array(m) + v * math.copysign(.25, e if abs(e) > 1e-3 else -1); top = C.ceil_at(p)
    s = s or (PENDANT.get(id, 1.0) if tall else 1.0); z = z if z is not None and .5 < z < top - .03 else min(top, Z_BEAM) if tall and id in PENDANT else top; low = z < top - .03; it = C.lamp(id, p, rot, z, ref=ref, more=dict(more or {}, s=s) if s != 1 else more)
    if it and low: C.lights.tube([(p[0], p[1], z - .004), (p[0], p[1], top)], .006, "gold_brushed", 8); lathe(Loc(C.lights, p, 0, top), "gold_brushed", (0, 0, 0), [(.0, -.03), (.055, -.03), (.06, -.025), (.06, 0)], 16)
    return it


# ---------------------------------------------------------------------------- lift hall
def north(C, r, items):
    """tall hall along the slotted wall: stone slabs, light joints, slat wall with the directory, bronze mirror"""
    g = C.g; area = g.free([r]); N = [f for f in C.north if touches(r.poly, [f]) > .5]; F = g.faces_of(r); look = [f for f in F if N and f.n @ N[0].n < -.7 and f.column is None and f.L > 3.6]
    wood = min(look, key=lambda f: float((f.b - N[0].b) @ (N[0].b - N[0].a)) * 0 + min(C_dist(C, f), 1e9), default=None) if look else None; wash = []; A_ = C.area(r); front = Polygon()
    if wood is not None and any(q.style == "hall" and q.poly.distance(r.poly) < .01 for q in g.rooms):                        # up to the corner of the lift wall the concrete floor of the reception goes on
        front = A_.intersection(halfplane(wood.b, wood.t)); ln = max((q for q in [LineString([tuple(wood.b), tuple(wood.b + wood.n * 40)]).intersection(A_)] for q in getattr(q, "geoms", [q])), key=lambda q: q.length)
        if front.area > 4 and ln.length > 1: cut_floor(C, r, front); C.strip(*(np.array(c) for c in (ln.coords[0], ln.coords[-1])), "brass_brushed" if "brass_brushed" in MAT else "gold_brushed", .02); r.front = True
        else: front = Polygon()
    C.lay(r, "bld_stone_floor", 0, (0, 0), A_.difference(front) if not front.is_empty else None)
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


LEAVES = 2.2                                                # middle of the cloud of leaves above the floor (picture of the lift hall)


def dark_block(C, p, rot, w, d, h):
    """the block itself; rot = direction of its long side as seen by somebody who looks at the front"""
    l = Loc(C.walls, p, rot); block(l, "bld_stone_dark", -w / 2, w / 2, -d / 2, d / 2, .0, h, .006, "x", skip="d"); k = h / .98
    for q in (0, 180): emblem(Loc(C.walls, p, rot + q), 0, .19 * k, .78 * k, -d / 2, "bld_label")                              # towards the room and towards the glass


def leaves(C, p, rot):
    z = Z_BEAM - .002; C.lamp("lobby_leaf_cloud", p, rot, z, ref="emblem", more=dict(s=round(min(1.0, (z - LEAVES) / 4.15), 3)))


def drawn(q):
    """centre, direction of the long side, length and depth of a rectangle of the plan"""
    m = list(Polygon(q["poly"]).minimum_rotated_rectangle.exterior.coords); e = max(range(2), key=lambda i: math.dist(m[i], m[i + 1])); u = unit(np.array(m[e + 1]) - m[e]); return np.array(Polygon(q["poly"]).centroid.coords[0]), u, math.dist(m[e], m[e + 1]), math.dist(m[e + 1], m[(e + 2) % 4])


def status_block(C, halls, north, taken):
    """dark stone block with the emblem in front of the glass at the end of the lift hall, leaves of brass above it: where the plan draws it, else at the best free place"""
    S = C.g.structures; have = any(i["id"] == "lobby_leaf_cloud" for i in taken)
    for q in S.get("status_block", []):
        c, u, w, d = drawn(q); n = np.array(dict(N=(0, 1), S=(0, -1), E=(1, 0), W=(-1, 0)).get(q.get("front"), (0, 0)), float); n = left(u) * (1 if left(u) @ n >= 0 else -1); t = left(n)          # n = towards the viewer
        dark_block(C, c, math.degrees(math.atan2(t[1], t[0])), w, d, float(q["z1"])); C.busy.append(Polygon(q["poly"]).buffer(.1, join_style=2))
    for q in S.get("leaf_cloud", []):
        if not have: c, u, w, d = drawn(q); leaves(C, c, math.degrees(math.atan2(u[1], u[0])))
    if S.get("status_block") or have or not north: return
    c = np.array(max(north, key=lambda r: r.poly.area).poly.centroid.coords[0]); g = C.g; best = None; W_, D_ = 2.2, .42
    foot = [box_at(np.array(i["p"], float), np.array([math.cos(math.radians(i.get("rot", 0))), math.sin(math.radians(i.get("rot", 0)))]), *(k * q / 2 for q in (i.get("wd") or A.CAT.get(i["id"], {}).get("size", (1, 1))[:2]) for k in (-1, 1))) for i in taken if not i["id"].startswith(("lamp", "rug"))]
    big = max(north, key=lambda r: r.poly.area).poly.buffer(-.8); x0, y0, x1, y1 = big.bounds; eyes = [q for q in ((x0 + (x1 - x0) * i / 9, y0 + (y1 - y0) * j / 7) for i in range(10) for j in range(8)) if big.covers(Point(q))] or [tuple(c)]; wall = g.mass.buffer(-.01)
    for r in halls:
        free = g.free([r]).buffer(-.35)
        for f in C.curtain:
            if touches(r.poly, [f]) < 2: continue
            ways = [box_at(np.array(f.P(f.x_of(q["p"]))), f.t, -q["w"] / 2 - .35, q["w"] / 2 + .35, -5.0, 0) for q in g.facade_doors if q.get("facade") == f.facade["id"]]                                     # the way in stays free
            for x in np.arange(1.3, f.L - 1.2, .2):
                for d in (1.15, 1.5, 1.9):
                    p = np.array(f.P(x, -d)); b = box_at(p, f.t, -W_ / 2, W_ / 2, -D_ / 2, D_ / 2); clear = min([Point(q["p"]).distance(b) for q in g.facade_doors if q.get("facade") == f.facade["id"]] or [9]); v = c - p; a = math.degrees(math.acos(min(1, abs(float(v @ f.n)) / np.hypot(*v))))
                    if not free.covers(b) or clear < 1.0 or any(b.intersects(q) for q in ways) or any(b.distance(q) < .55 for q in foot): continue
                    e = a * .3 + d * 2 - 60 * sum(not wall.intersects(LineString([q, tuple(p)])) for q in eyes) / len(eyes)                                # seen from as much of the lift hall as possible
                    if best is None or e < best[0]: best = (e, p, f)
    if not best: C.g.notes.append("no free place for the STATUS block in front of the glass"); return
    _, p, f = best; dark_block(C, p, f.rot, W_, D_, .98); leaves(C, f.P(f.x_of(p), -float((p - f.a) @ f.n) - .1), f.rot); C.busy.append(box_at(p, f.t, -1.3, 1.3, -.5, .5))


def C_dist(C, f):
    """distance of the far end of a face from the glazed front: the wood stands next to the glass"""
    G = [q for q in C.curtain]; m = Point(tuple(f.b if f.t @ (f.b - f.a) > 0 else f.a)); return min([LineString([tuple(q.a), tuple(q.b)]).distance(m) for q in G] or [9e9])


def wood_part(C, W, items):
    """end of the lift wall towards the glass front: bronze mirror, then slats with the directory, the rest is stone"""
    L = W.L; e = 1.30 if L > 5.2 else .9; s = min(3.1, L * .42); x1 = L; x0 = L - e; xs = x0 - s
    hol = [h for h in W.holes(.1) if h[1] > xs]
    if hol: xs = min(x0 - .8, max(h[1] for h in hol)) if max(h[1] for h in hol) < x0 - 1.4 else x0 - s
    W.panel(x0, x1 - .003, "bld_mirror_bronze", 0, None, .65, (1.05, 2.1, CUT, 4.2, 5.2), t=.034); W.slat(xs, x0, mat="bld_slat_warm", seed=11, **SLAT); W.stone(0, xs - .012, seed=5); light_line(C, W, xs - .02, 0, Z_NORTH, STONE)
    if not any(i["id"] == "lobby_directory" for i in items): C.add("lobby_directory", W.f.P((xs + x0) / 2, -.037), W.f.rot + 180, ref="directory")
    return xs


def slat_field(C, W, a, b, mat):
    x0, x1 = W.L * a, W.L * b; W.stone(0, x0 - .014, seed=8, corner=False); W.stone(x1 + .014, W.L, seed=9); W.slat(x0, x1, mat=mat, seed=5, **SLAT); light_line(C, W, x0 - .022, 0, W.top - .1, STONE); light_line(C, W, x1 + .022, 0, W.top - .1, STONE)


def piers(C, r, N):
    """stone in front of the plaster of the slotted wall and on the reveals of its slots, up to the window frames"""
    fa = next((q for q in C.g.P["facade"] if q["kind"] == "punched" and (q.get("profile") or {}).get("glass")), None); deep = fa["depth"] - fa["profile"]["glass"][1] - .0015 if fa else 0
    for f in N:
        ln = LineString([tuple(f.a), tuple(f.b)]).intersection(r.poly.buffer(.08))
        for q in getattr(ln, "geoms", [ln]):
            if q.geom_type != "LineString" or q.length < .3: continue
            x0, x1 = sorted(f.x_of(c) for c in (q.coords[0], q.coords[-1])); h = Face(); h.__dict__.update(f.__dict__); W = Wall(C, h, Z_NORTH + .1); y = -.004; H_ = []
            for o in f.openings: H_.append((o[0], o[1], o[2] - .2 if o[2] <= .02 else o[2], o[3]))
            W.lo, W.hi = on(C.walls, f, 0, y), on(C.ceil, f, 0, y); W.f = h; h.openings = []; h.ends = [0, 0]; cuts = [(a, b) for a, b, *_ in H_]
            for a, b in intervals(x0, x1, cuts):                                                                              # piers: one slab wide
                for l, za, zb in W.split(0, max([o[3] for o in H_] or [Z_NORTH])): cladding(l, a, b, za, zb, (1.56,) if za < 1 else (4.7,), "bld_stone_wall", int(a * 13) + 1, t=STONE - .004, widths=(1.3, 1.6), sides=True)
            for a, b, c, d, _ in f.openings if deep > .03 else ():
                if a < x0 - .01 or b > x1 + .01 or d < 1: continue
                for l, za, zb in ((on(C.walls, f), max(c, 0), min(d, CUT)), (on(C.ceil, f), max(c, CUT), d)):
                    if zb - za > .05: [block(l, "bld_stone_wall", *sorted((x, x + k * .006)), -STONE + .0025, deep, za, zb, .0015, "z", uvo=(x * .37, x), skip="b" + e) for x, k, e in ((a, 1, "l"), (b, -1, "r"))]
                block(on(C.ceil if d > CUT else C.walls, f), "bld_stone_wall", a + .006, b - .006, -STONE + .0025, deep, d - .006, d, .0015, "x", skip="bulr")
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
    g = C.g; area = g.free([r]); C.lay(r, "bld_floor_polished" if r.d.get("parent") else "porcelain_corridor", 0, (0, 0)); hd = [C.header(r.poly, q.poly, DOORWAY if q.style == "hall" else Z_CORR, "bld_wall_concrete" if q.style == "hall" else "bld_stone_wall") for q in high if r.poly.distance(q.poly) < .01]; ex = unary_union([h for h in hd if not h.is_empty]) if hd else Polygon()
    for f in g.faces_of(r):
        W = Wall(C, f, Z_CORR + .06); W.sheet("bld_plaster_beige" if f.column is None else "bld_wall_concrete"); W.skirt("bronze_dark", .07, .008)
    a = area.difference(ex.buffer(.001)); slots = []
    for p in polys(a.buffer(-.35, join_style=2)):                                                                             # light lines on the axis of the straight stretches
        for x0, y0, x1, y1 in cover_rects(p):
            w, h = x1 - x0, y1 - y0
            if max(w, h) > 1.6 and min(w, h) > .2: c = ((x0 + x1) / 2, (y0 + y1) / 2); b = sbox(x0 + .1, c[1] - .03, x1 - .1, c[1] + .03) if w > h else sbox(c[0] - .03, y0 + .1, c[0] + .03, y1 - .1); slots += [b] if all(b.distance(q) > .3 for q in slots) else []
    S = unary_union(slots) if slots else None; C.board(a, Z_CORR, holes=S)
    if S is not None: C.glow("bld_line_corridor", S, Z_CORR + .012)
    for p in polys(a):                                                                                                        # small places without a light line
        if p.area > 1.2 and not any(p.intersects(b) for b in slots): x0, y0, x1, y1 = p.bounds; n = max(1, round(max(x1 - x0, y1 - y0) / 1.8)); [C.spot(q, Z_CORR, .055, "bld_spot_lobby") for i in range(n) for q in [(x0 + (x1 - x0) * (i + .5) / n, (y0 + y1) / 2) if x1 - x0 > y1 - y0 else ((x0 + x1) / 2, y0 + (y1 - y0) * (i + .5) / n)] if p.buffer(-.15).covers(Point(q))]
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
    C.cuts = next((saw_cuts(C, r, IT.get(r.id, [])) for r in tall if r.style == "hall"), None)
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
            if not e.is_empty and not getattr(a, "front", False): c = np.array(e.minimum_rotated_rectangle.exterior.coords); i = int(np.argmax([math.dist(c[k], c[k + 1]) for k in range(4)])); p, q = (c[i] + c[(i + 3) % 4]) / 2, (c[i + 1] + c[(i + 2) % 4]) / 2; C.strip(p, q, "brass_brushed" if "brass_brushed" in MAT else "gold_brushed", .02)
    return IT
