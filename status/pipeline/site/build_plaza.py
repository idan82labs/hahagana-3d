"""Plaza of the building's own plot -> assets/geo/site_plaza.glb (chunk `site`, absolute heights, frame B).

    python3 status/pipeline/site/build_plaza.py            all parts
    PLAZA_OUT=/tmp/x GROUND_SITE_DIR=/tmp/y python3 …      drafts

Shapes come from data/site/ground.json (surfaces, stairs, walls, curbs inside the plot), data/plan/L00.json (outline of the building, the paving runs 12 cm under it)
and data/photogrammetry.json; nothing is measured here. Run it again when one of them changes.
"""
import sys

from build_plaza_lib import *                                                  # noqa: F401,F403
from build_plaza_lib import _first, _site_edge  # noqa: F401

PLAN = ROOT / "data/plan/L00.json"; K = Kit()
BUILDING = Polygon(json.loads(PLAN.read_text())["outline"]).buffer(0) if PLAN.exists() else BUILDING_HOLE.buffer(.3, join_style=2)       # the line the podium stands on; the hole of the survey is only roughly 0.3 m inside it and turned by a degree
ZP = surf("plaza")["dz"]                                                       # top of the paving (thresholds of the building are at 0)


# ------------------------------------------------------------------ massive parts
def solid(p, mat, pg, top, foot, ao=((-.3, .5), (0, .5), (.12, .78), (.4, .96)), ch=.008, top_mat=None, smooth_deg=30, under=1.0, top_ao=1.0, tint=(1, 1, 1), bottom=False, u0=0.0):
    """upright body over the plan polygon pg; top / foot = height or function (x, y); ao = [(height above the foot, occlusion)…]; ch = chamfer of the top edge"""
    tz = top if callable(top) else (lambda x, y: top); fz = foot if callable(foot) else (lambda x, y: foot); cs = math.cos(math.radians(smooth_deg)); col = lambda a: (*tint, a)
    rings = [ccw(list(pg.exterior.coords))] + [ccw(list(h.coords))[::-1] for h in pg.interiors]; inner = []
    for r in rings:
        L = Line(r, closed=True); n = len(L.P); q = L.offset(ch) if ch else [tuple(v) for v in L.P]; inner.append(q); fn = np.stack([L.t[:, 1], -L.t[:, 0]], 1)
        for i in range(n):
            a, b, j = L.P[i], L.P[(i + 1) % n], (i + 1) % n; f = fn[i]; na = f + fn[i - 1] if f @ fn[i - 1] > cs else f; nb = f + fn[j] if f @ fn[j] > cs else f; na, nb = na / np.linalg.norm(na), nb / np.linalg.norm(nb)
            ga, gb = fz(*a), fz(*b); ta, tb = tz(*a) - ch, tz(*b) - ch; lev = [(h, o) for h, o in ao]; za = [min(ga + h, ta - .001) for h, _ in lev] + [ta]; zb = [min(gb + h, tb - .001) for h, _ in lev] + [tb]; oc = [o for _, o in lev] + [under]; u = u0 + L.s[i]
            for k in range(len(za) - 1):
                if za[k + 1] - za[k] < 1e-4 and zb[k + 1] - zb[k] < 1e-4: continue
                p.tris(mat, [(*a, za[k]), (*b, zb[k]), (*b, zb[k + 1]), (*a, za[k + 1])], [(u, za[k]), (u + L.l[i], zb[k]), (u + L.l[i], zb[k + 1]), (u, za[k + 1])], [[0, 1, 2], [0, 2, 3]], [(*na, 0), (*nb, 0), (*nb, 0), (*na, 0)], np.array([col(oc[k]), col(oc[k]), col(oc[k + 1]), col(oc[k + 1])]))
            if ch:
                c, d = q[j], q[i]; m = np.array([f[0], f[1], 1]) / math.sqrt(2)
                p.tris(top_mat or mat, [(*a, ta), (*b, tb), (*c, tb + ch), (*d, ta + ch)], [(u, 0), (u + L.l[i], 0), (u + L.l[i], ch), (u, ch)], [[0, 1, 2], [0, 2, 3]], np.tile(m, (4, 1)), np.tile(col(top_ao), (4, 1)))
    for m, up, on in ((top_mat or mat, True, True), (mat, False, bottom)):
        if not on: continue
        v, t = triangulate(inner[0], inner[1:]) if up else triangulate(rings[0], rings[1:]); z = np.array([(tz if up else fz)(*q) for q in v]); p.tris(m, np.c_[v, z], v, t if up else t[:, ::-1], np.tile((0, 0, 1.0 if up else -1.0), (len(v), 1)), np.tile(col(top_ao if up else .55), (len(v), 1)))


def strip(path, a, b, cuts=(), gap=.005, closed=False):
    """plan pieces of a band between the offsets a < b (inside positive) of a polyline, cut at the arc lengths `cuts`"""
    L = Line(path, closed); g = LineString(list(map(tuple, L.R)))
    A = g.buffer(max(b, 1e-4), single_sided=True, join_style=2, mitre_limit=8) if b > 0 else Polygon()
    if a > 0: A = A.difference(g.buffer(a, single_sided=True, join_style=2, mitre_limit=8))
    elif a < 0: A = unary_union([A, g.buffer(a, single_sided=True, join_style=2, mitre_limit=8)]).buffer(1e-4, join_style=2).buffer(-1e-4, join_style=2)
    for s in cuts: q = [tuple(L.at(s, a - .05)), tuple(L.at(s, b + .05))]; A = A.difference(LineString(q).buffer(gap / 2, cap_style=2))
    return [(Line(path, closed).project(np.array(g_.representative_point().coords[0]))[0], g_) for g_ in polys(A)]


def outside(x, y): return _site_edge.z_out(x, y)


# ------------------------------------------------------------------ paving
def paving():
    p = K.part("site/floor"); A = poly("plaza").union(BUILDING_HOLE.buffer(.1, join_style=2)).difference(BUILDING.buffer(-.12, join_style=2)); edge = unary_union([poly("plaza").exterior, BUILDING.exterior])
    for f in G["stairs"]: A = A.difference(top_slab(f))
    band = unary_union([LineString(curb(i)["path"]).buffer(.36, cap_style=2, join_style=2) for i in ("k_plaza_bed_w", "k_plaza_bed_e", "k_plaza_hedge") if curb(i)]).intersection(A)
    sw = LineString([(-.55, -.56), (BUILDING.bounds[2] + .1, -.56)]); nw = LineString([(-.55, -.56), (-.55, 27.3)]); drain = unary_union([sw, nw]).buffer(.065, cap_style=2, join_style=2).intersection(A); slot = unary_union([sw, nw]).buffer(.006, cap_style=2, join_style=2)
    field = A.difference(band).difference(drain); ao = lambda x, y, d: contact(d, .5, .26)
    ground(p, "paver_plaza", field, ZP, 6.0, ao, bands=(.1, .3, .8), edge=edge)
    ground(p, "granite_steps", band, ZP, 3.0, lambda x, y, d: np.c_[np.full((len(x), 3), .55), contact(d, .55, .1)], bands=(.12,), edge=edge)
    ground(p, "granite_steps", drain.difference(slot), ZP, 1.0, lambda x, y, d: np.full((len(x), 4), (.8, .8, .8, 1)), hem=(0, .10, "fac_joint"))                               # dark side walls of the slot
    ground(p, "fac_joint", slot.buffer(.02, cap_style=2, join_style=2).intersection(drain), ZP - .05, 6.0, lambda x, y, d: np.full((len(x), 4), (.6, .6, .6, .4)), hem=None)
    for i in ("plaza_ramp",):
        if surf(i): s = surf(i); ground(p, "paver_plaza", poly(i), lambda x, y, s=s: M.surface_z(s, x, y), 1.0, ao, bands=(.1, .3))


def top_slab(f):
    a, b = np.array(f["top"], float); L = Line([a, b]); return Polygon([tuple(L.at(-.05)), tuple(L.at(L.L + .05)), tuple(L.at(L.L + .05, .36)), tuple(L.at(-.05, .36))])


# ------------------------------------------------------------------ steps
def steps():
    p = K.part("site/steps"); m = "granite_steps"; T, H = .04, .018                                  # slab thickness, recess of the riser
    for f in G["stairs"]:
        if not f["id"].startswith("steps_"): continue
        F, U = np.array(f["foot"], float), np.array(f["top"], float); n = f["risers"]; r = (f["z_top"] - f["z_foot"]) / n
        for i in range(n):
            q = i / (n - 1); L = Line([lerp(F[0], U[0], q), lerp(F[1], U[1], q)]); z = f["z_foot"] + r * (i + 1) + (ZP if i == n - 1 else 0); g = L.L + .10; k = max(2, round(g / 1.7)); off = .5 * (i % 2)
            cut = sorted({-.05, L.L + .05, *[-.05 + g * (j + off) / k for j in range(1, k + 1) if .3 < g * (j + off) / k < g - .3]})
            d1 = .36 if i == n - 1 else f["tread"] + H + .02; c = lambda t, a: (t, t, t, a); dk = .62
            prof = lambda s, d1=d1, z=z: [(H + .02, z - T, .3), (.002, z - T, .45), (0, z - T + .002, .8), (0, z - .006, 1), (.006, z, 1), (.035, z, 1), (.035, z, c(dk, 1)), (.075, z, c(dk, 1)), (.075, z, 1), (d1 - .16, z, 1), (d1 - .07, z, .82 if i < n - 1 else 1), (d1, z, .42 if i < n - 1 else 1)]
            for a, b in zip(cut, cut[1:]): loft(p, m, L, [a + .0012, b - .0012], prof, ends=(True, True), v0=rnd(f["id"], i, a) * 2, us=1)
            loft(p, m, L, [-.045, L.L + .045], lambda s, d1=d1, z=z: [(.006, z - .030, .12), (d1 + .10, z - .030, .12)], v0=0)                               # bed below the joints of the slabs
            zb = (lambda s: outside(*L.at(s)) - .12) if i == 0 else (lambda s, z=z - r: z)
            if i == 0:                                                         # the first step is a block (its ends show at the cut corners of the planter), below it a strip that closes the joint with the sidewalk
                solid(p, m, Polygon([tuple(L.at(*q)) for q in ((-.045, H), (L.L + .045, H), (L.L + .045, .36), (-.045, .36))]), z - .028, lambda x, y: outside(x, y) - .12, ao=((0, .38), (.17, .72), (.20, .7)), ch=0, under=.32, top_ao=.1)
                loft(p, m, L, [-.05, *[L.L * j / 4 for j in range(5)], L.L + .05], lambda s: [(-.035, zb(s) + .085, .2), (H + .004, zb(s) + .105, .3)], v0=0); continue
            loft(p, m, L, [-.05, *[L.L * j / 4 for j in range(5)], L.L + .05], lambda s: [(H, min(zb(s), z - T - .04), .38), (H, min(zb(s) + .05, z - T - .035), .72), (H, z - T - .03, .7), (H, z - .028, .32)], v0=0)


# ------------------------------------------------------------------ walls, planters, kerbs
def planter(w):
    """corner planter: drawn ring, body with the two corners at the sidewalk cut, inner outline"""
    ring = ccw(w["path"]); L = Line(ring, closed=True); front = min(range(4), key=lambda i: (L.R[i] + L.R[i + 1])[1]); q = []
    for i in range(4):
        a = L.P[i]
        if i in (front, (front + 1) % 4): k = .22 if i == front else .12; q += [tuple(a - L.t[i - 1] * k), tuple(a + L.t[i] * k)]
        else: q.append(tuple(a))
    body = Polygon(q); return ring, body, body.buffer(-w["w"], join_style=2)


def walls():
    p = K.part("site/walls"); cm, cap = "concrete_fair", "granite_steps"
    def low(x, y): return outside(x, y)
    # -- retaining wall of the hedge, running on as wing wall beside the left flight: concrete panels and cap stones
    w, c = wall("wall_nw"), wall("cheek_a"); path = [tuple(q) for q in w["path"]] + ([tuple(q) for q in c["path"]] if c else []); L = Line(path); zt = w["z_top"]; tw = w["w"] + .04; CT, OV = .06, .02; corner = L.project(c["path"][0])[0] if c else L.L
    pc = [b for a, b in panels(L.L, 2.4, 0, fixed=[corner - .55])][:-1]; cc = [b for a, b in panels(L.L, 1.2, 0, fixed=[corner - .55])][:-1]
    for s, g in strip(path, 0, tw, pc, .012): solid(p, cm, g, zt - CT - .008, lambda x, y: low(x, y), under=.62, ch=0, u0=rnd("nw", round(s, 1)) * 6, tint=(lerp(.93, 1.0, rnd("t", round(s, 1))),) * 3)
    for s, g in strip(path, .012, tw - .012): solid(p, cm, g, zt - CT - .004, lambda x, y: low(x, y) - .1, ao=((0, .16),), under=.16, top_ao=.16, ch=0)
    for s, g in strip(path, -OV, tw + OV, cc, .005): solid(p, cap, g, zt, zt - CT, ao=((0, .7), (.012, .95)), ch=.007, bottom=True, u0=rnd("cap", round(s, 1)) * 3, tint=(lerp(.94, 1.03, rnd("c", round(s, 1))),) * 3)
    # -- cheek wall on the right: sloping top along the steps
    w = wall("cheek_b")
    if w:
        L = Line(w["path"]); z0, z1 = w["z_top"]; tz = lambda x, y, L=L: float(np.interp(L.project((x, y))[0], [0, L.L], [z0, z1]))
        for s, g in strip(w["path"], 0, w["w"]): solid(p, cm, g, tz, lambda x, y: min(outside(x, y), tz(x, y) - .2), ch=.010, u0=1.3)
    # -- planter between the flights: one casting with chamfered front corners
    w = wall("planter_corner")
    if w:
        ring, body, inn = planter(w); zf = lambda x, y: min(outside(x, y), -.2); K.meta_planter = inn
        ground(K.part("site/steps"), "granite_steps", Polygon(ring).buffer(0).difference(body), outside, 1.0, lambda x, y, d: np.full((len(x), 4), (.9, .9, .9, .6)))                                     # floor in front of the cut corners, level with the sidewalk
        solid(p, cm, body.difference(inn), w["z_top"], zf, ch=.012, u0=.4, top_ao=1)
    # -- plain walls: at the N corner towards the lawn, and along the neighbour
    lawn = surf("plot_lawn")
    for i in ("wall_n", "wall_se", "wall_yard"):
        w = wall(i)
        if not w: continue
        L = Line(w["path"]); zs = w["z_top"] if isinstance(w["z_top"], list) else [w["z_top"]] * len(L.s); zs = zs if len(zs) == len(L.s) else np.interp(L.s, [0, L.L], [zs[0], zs[-1]]); tz = lambda x, y, L=L, zs=zs: float(np.interp(L.project((x, y))[0], L.s, zs))
        fz = (lambda x, y: float(M.surface_z(lawn, x, y))) if i == "wall_n" else (lambda x, y: outside(x, y)); cuts = [b for a, b in panels(L.L, 2.4, 0)][:-1]
        for s, g in strip(w["path"], .004 if i == "wall_yard" else 0, w["w"], cuts, .010): solid(p, cm, g, tz, fz, ch=.010, u0=rnd(i, round(s, 1)) * 5)      # 4 mm behind the kerb that runs along its foot
        if cuts:
            for s, g in strip(w["path"], .012, w["w"] - .012): solid(p, cm, g, lambda x, y: tz(x, y) - .012, lambda x, y: fz(x, y) - .1, ao=((0, .16),), under=.16, top_ao=.16, ch=0)


def kerb(p, path, base, h, w, pitch, mat="curb_stone", d0=0.0, gap=.004, ch=.010, deep=.12, tint=1.0):
    """row of edging stones on the left of the path; base(x, y) = level at the front"""
    L = Line(path)
    for a, b in panels(L.L, pitch, gap):
        t = tint * lerp(.92, 1.04, rnd("k", round(a, 2), round(L.P[0][0], 1))); c = lambda o: (t, t, t, o)
        loft(p, mat, L, [s for s in L.stations(1.2, (a, b)) if a - 1e-6 <= s <= b + 1e-6], lambda s: [(d0, base(*L.at(s)) - deep, c(.5)), (d0, base(*L.at(s)) + .004, c(.5)), (d0, base(*L.at(s)) + h * .5, c(.86)), (d0, base(*L.at(s)) + h - ch, c(1)), (d0 + ch, base(*L.at(s)) + h, c(1)), (d0 + w - ch, base(*L.at(s)) + h, c(1)), (d0 + w, base(*L.at(s)) + h - ch, c(1)), (d0 + w, base(*L.at(s)) + h * .3, c(.6)), (d0 + w, base(*L.at(s)) - .06, c(.5))], ends=(True, True), smooth_deg=50, v0=rnd(a, L.L) * 2)


def yard_edge(least=.12):
    """stretches of the plot edge where our lawn stands higher than the neighbour's yard (inside on the left)"""
    out = []
    for path in _site_edge.runs("plot_lawn"):
        E = _site_edge; q = np.array(path); up = E.z_in(q[:, 0], q[:, 1]) - E.z_out(q[:, 0], q[:, 1]) > least; i = 0
        while i < len(q):
            if not up[i]: i += 1; continue
            j = i
            while j + 1 < len(q) and up[j + 1]: j += 1
            a, b = max(0, i - 1), min(len(q) - 1, j + 1)                       # one point further on both sides: there the wall runs out
            if b - a > 1: out.append([tuple(v) for v in q[a:b + 1]])
            i = j + 2
    return out


def yard_wall():
    """retaining wall on the plot edge; the neighbour's sheet fence stands 0.10 m outside of it"""
    p = K.part("site/walls")
    for path in yard_edge():
        L = Line(path); zi = lambda s: float(_site_edge.z_in(*L.at(s))); zo = lambda s: float(_site_edge.z_out(*L.at(s)))
        loft(p, "concrete_fair", L, L.stations(2.4), lambda s: [(.014, min(zo(s), zi(s)) - .30, .15), (.014, zi(s) + .088, .15), (.186, zi(s) + .088, .15), (.186, zi(s) - .10, .15)], v0=0)          # core behind the joints
        for a, b in panels(L.L, 2.4, .010):
            c = lerp(.93, 1.0, rnd("yard", round(a, 1))); g = lambda o: (c, c, c, o); top = lambda s: zi(s) + .10
            loft(p, "concrete_fair", L, [s for s in L.stations(1.2, (a, b)) if a - 1e-6 <= s <= b + 1e-6], lambda s: [(0, min(zo(s), zi(s)) - .30, g(.4)), (0, min(zo(s) + .06, zi(s)), g(.62)), (0, top(s) - .012, g(1)), (.012, top(s), g(1)), (.188, top(s), g(1)), (.20, top(s) - .012, g(1)), (.20, zi(s) - .10, g(.6))], ends=(True, True), v0=rnd("yv", round(a, 1)) * 3)


def seam():
    """dark strip just below the neighbour's surface, 6 cm outside of the plot edge: closes the joint where the ground there lies a few millimetres higher than ours (the hems of our surfaces dive towards it)"""
    L = Line(_site_edge.E[:, :2], closed=True); loft(K.part("site/walls"), "concrete_fair", L, [*L.s[:-1], L.L], lambda s: [(-.06, _site_edge.z_out(*L.at(s)) - .009, .25), (-.06, _site_edge.z_out(*L.at(s)) - .17, .12)], v0=0)


def bodies():
    """plan of the walls and kerbs that stand on the borders of floors, beds and lawn"""
    W = lambda path, a, b: [g for _, g in strip([tuple(q[:2]) for q in path], a, b)]; out = []
    for w in G["walls"]:
        i = w["id"]
        if i == "planter_corner": _, q, k = planter(w); out.append(q.difference(k))
        elif i == "balustrade_plaza": out += W(w["path"], -.15, .15)
        elif i in ("wall_nw", "cheek_a", "cheek_b", "wall_n", "wall_se", "wall_yard"): out += W(w["path"], 0, w["w"])
    for path in yard_edge(): out += W(path, 0, .20)
    for c in G["curbs"]:
        if c["id"].startswith("k_plaza_"): out += W(c["path"], 0, c["w"])
    c = ramp()
    if c: L, (W0, W1), T, SP = c["axis"], c["w"], c["wall"], c["portal"]; q = lambda s0, s1, d0, d1: Polygon([tuple(L.at(s0, d0)), tuple(L.at(s0, d1)), tuple(L.at(s1, d1)), tuple(L.at(s1, d0))]); out += [q(c["start"], c["end"], -W1 - T, -W1), q(c["start"], c["end"], -W0, -W0 + T), q(SP, SP + .30, -W1 - T, -W0 + T)]
    return unary_union(out)


def kerbs():
    p = K.part("site/curbs")
    for c in G["curbs"]:
        if not c["id"].startswith("k_plaza_"): continue
        ref = c["ref"]; base = (lambda x, y, r=ref: float(M.ref(r, x, y)) + ZP); kerb(p, c["path"], base, c["h"] - ZP, c["w"], 1.0 if "hedge" not in c["id"] else .5)
    for i in ("bed_front_w", "bed_front_e"):                                   # low edging where the beds meet the sidewalk
        for path in _site_edge.runs(i): kerb(p, path, outside, .09, .10, 1.0, tint=.97)
    m = [q for q in (car_mouth(), *[LineString(y).buffer(.05, cap_style="flat") for y in yard_edge()]) if q is not None]; m = unary_union(m) if m else None                # no edging where cars drive in, nor where the retaining wall stands
    for path in _site_edge.runs("plot_lawn"):
        if min(q[1] for q in path) <= 30: continue
        l = LineString(path); l = l.difference(m) if m is not None else l
        for g in getattr(l, "geoms", [l]):
            if g.length > .2: kerb(p, list(g.coords), outside, .03, .08, 1.0, tint=.95)


# ------------------------------------------------------------------ beds and lawn
def beds():
    p = K.part("site/beds"); ao = lambda x, y, d: contact(d, .55, .12) * (.86 + .14 * vnoise(x * 1.7, y * 1.7, 3))
    for i in ("bed_front_w", "bed_front_e"):
        if not surf(i): continue
        a, w = poly(i), wall("wall_yard")
        if i == "bed_front_e" and w: o = unary_union([g for _, g in strip([tuple(q) for q in w["path"]], -.3, 0)]).intersection(a); ground(p, "mulch", o, outside, .5, ao); a = a.difference(o)                    # sliver between the wall and the neighbour: at his level, not at ours
        ground(p, "mulch", a.buffer(-.02), lambda x, y, i=i: soil_z(i, x, y), .5, ao, bands=(.2,))
    if surf("bed_hedge_nw"): ground(p, "mulch", poly("bed_hedge_nw").buffer(-.02), lambda x, y: soil_z("bed_hedge_nw", x, y), .8, ao, bands=(.2,))
    if getattr(K, "meta_planter", None) is not None: ground(p, "mulch", K.meta_planter.buffer(.02), lambda x, y: soil_z("planter_corner", x, y), .5, ao, bands=(.15,))


def lawn():
    p = K.part("site/lawn"); s = surf("plot_lawn")
    if s: ground(p, "grass_lawn", lawn_area(), lambda x, y: lawn_z(x, y), 1.0, lambda x, y, d: np.c_[lerp(.86, 1.05, vnoise(x / 3.1, y / 3.1, 5)), lerp(.9, 1.04, vnoise(x / 4.3, y / 4.3, 6)), np.full(len(x), .95), contact(d, .7, .2)], bands=(.25,))


def balustrade():
    w = wall("balustrade_plaza")
    if not w: return
    sys.path.insert(0, str(ROOT / "pipeline/building")); import facade_lib as fl
    path = [tuple(q) for q in w["path"]]; p = K.part("site/walls"); L = Line(path); s = surf("plot_lawn"); lz = lambda x, y: float(M.surface_z(s, x, y))
    for a, b in panels(L.L, 1.5, .005, fixed=[float(q) for q in L.s[1:-1]]):                                    # white coping, the lawn starts at its foot
        loft(p, "planter_white", L, [a, b], lambda s: [(-.15, lz(*L.at(s, -.15)) - .15, .6), (-.15, lz(*L.at(s, -.15)) + .03, .7), (-.15, -.010, 1), (-.142, -.002, 1), (.142, -.002, 1), (.15, -.010, .9), (.15, -.04, .6)], ends=(True, True))
    fl.balustrade_path(K, path, -.002, w["z_top"] + .002, dict(glass="site/glass", frames="site/frames"), 1.3, key="plaza")


# ------------------------------------------------------------------ signs
LOGO = json.loads((ROOT / "data/brand/logo.json").read_text())
def logo_letters(): return [Polygon(q["outer"], q.get("holes", [])).buffer(0) for q in LOGO["mark"]]


def relief(p, g, org, t, n, d0, d1, face, side, back=None, ao=1.0):
    """letters / plates: polygon g (u along t, v = up) extruded from d0 to d1 along the normal n; org = 3-D origin"""
    from shapely.geometry.polygon import orient
    o, t, n = np.asarray(org, float), np.asarray((*t, 0), float), np.asarray((*n, 0), float); P = lambda q, d: o + t * q[0] + np.array([0, 0, q[1]]) + n * d
    for q in polys(g):
        q = orient(q, 1.0); hs = [list(h.coords)[:-1] for h in q.interiors]; v, i = triangulate(list(q.exterior.coords)[:-1], hs); hand = np.cross(t, (0, 0, 1)) @ n > 0
        p.tris(face, [P(a, d1) for a in v], v, i if hand else i[:, ::-1], np.tile(n, (len(v), 1)), (1, 1, 1, ao))
        if back: p.tris(back, [P(a, d0) for a in v], v, i[:, ::-1] if hand else i, np.tile(-n, (len(v), 1)))
        for r in [list(q.exterior.coords)[:-1]] + hs:
            r = r if hand else r[::-1]; k = len(r); e = [np.subtract(r[(j + 1) % k], r[j]) for j in range(k)]; ln = [float(np.hypot(*a)) for a in e]; f = [(a[1] / max(b, 1e-9), -a[0] / max(b, 1e-9)) for a, b in zip(e, ln)]; f = f if hand else [(-a, -b) for a, b in f]; u = 0
            for j in range(k):
                if ln[j] < 1e-6: continue
                w = lambda m: t * m[0] + np.array([0, 0, m[1]]); sm = lambda a, b: np.add(a, b) / np.linalg.norm(np.add(a, b)) if np.dot(a, b) > .85 else a; a, b = r[j], r[(j + 1) % k]; na, nb = w(sm(f[j], f[j - 1])), w(sm(f[j], f[(j + 1) % k]))
                p.tris(side, [P(a, d0), P(b, d0), P(b, d1), P(a, d1)], [(u, 0), (u + ln[j], 0), (u + ln[j], d1 - d0), (u, d1 - d0)], [[0, 1, 2], [0, 2, 3]] if hand else [[0, 2, 1], [0, 3, 2]], [na, nb, nb, na]); u += ln[j]


def monolith(p, c, size, rot, z0, z1, plinth=.08, coarse=False):
    """dark slab with a recessed foot; returns (axes t, n) of its front"""
    a = math.radians(rot); n = np.array([-math.sin(a), math.cos(a)]); t = np.array([-n[1], n[0]])                                          # seen from the front, t points to the right
    if coarse: p.box((c[0], c[1], z0), (size[0], size[1], z1 - z0), "sign_black", rot=rot, faces="xXyYZ"); return t, n
    p.box((c[0], c[1], z0 - .3), (size[0] - .06, size[1] - .06, plinth + .3), "metal_black", rot=rot, bevel=0, faces="xXyY"); p.color = (1, 1, 1, 1); p.box((c[0], c[1], z0 + plinth), (size[0], size[1], z1 - z0 - plinth), "sign_black", rot=rot, bevel=.008); p.color = None
    return t, n


def signs(coarse=None):
    """slab at the junction and tall slab in front of the shops; coarse = part that gets the version for the ray tracer: boxes with flat letters"""
    from shapely.affinity import scale as sc, translate as tr
    p = coarse or K.part("site/signs"); L = logo_letters(); a, q = anchor("slab_sign_junction"), PH["signs"].get("totem")
    def letters(f, o, t, n, d, halo):                                          # glowing edge behind a cream face
        if not coarse: relief(p, f.buffer(halo, join_style=2, mitre_limit=2).simplify(.001), o, t, n, .001, d, "pla_sign_glow", "pla_sign_glow"); return relief(p, f.simplify(.0006), o, t, n, d, d + .017, "pla_sign_cream", "alu_white")
        for g in polys(f.buffer(halo).simplify(.02)): v, i = triangulate(list(g.exterior.coords)[:-1], [list(h.coords)[:-1] for h in g.interiors]); hand = np.cross((*t, 0), (0, 0, 1)) @ (*n, 0) > 0; p.tris("pla_sign_glow", [(o[0] + t[0] * x + n[0] * .03, o[1] + t[1] * x + n[1] * .03, o[2] + y) for x, y in v], v, i if hand else i[:, ::-1], np.tile((*n, 0), (len(v), 1)))
    if a:                                                                      # the mark on both long faces
        c, (w, d), z1 = a["p"], a["size"], a["z_top"]; z0 = float(soil_z("bed_front_w", np.array([c[0]]), np.array([c[1]]))[0]); lit = w * .60; h = lit * LOGO["aspect_h_over_w"]; zc = z0 + .08 + (z1 - z0) * .56; t, n = monolith(p, c, (w, d), a["rot"], z0, z1, coarse=coarse)
        for m in (1, -1): letters(sc(unary_union(L), lit, lit, origin=(0, 0)), (c[0] + n[0] * m * d / 2, c[1] + n[1] * m * d / 2, zc - h / 2), t * m, n * m, .016, .010)
    if q:                                                                      # letters one above the other; a node of its own, so that the app can leave it out
        p = coarse or K.part("site/signs_tall")
        x0, x1 = q["x"]; y0, y1 = q["y"]; c = ((x0 + x1) / 2, (y0 + y1) / 2); order = sorted(range(6), key=lambda i: (-round(L[i].centroid.y > .44), L[i].centroid.x)); zs = q["letters_z"]; cell = (zs[1] - zs[0]) / 6; lw = q["letters_x"][1] - q["letters_x"][0]; t, n = monolith(p, c, (x1 - x0, y1 - y0), 180, ZP, q["height"], .06, coarse)
        for m in (1, -1):
            for k, i in enumerate(order): b = L[i].bounds; s = min((cell - .11) / (b[3] - b[1]), lw / (b[2] - b[0])); f = tr(sc(tr(L[i], -(b[0] + b[2]) / 2, -b[1]), s, s, origin=(0, 0)), 0, zs[1] - cell * (k + 1) + .055); letters(f, (c[0] + n[0] * m * (y1 - y0) / 2, c[1] + n[1] * m * (y1 - y0) / 2, 0), t * m, n * m, .014, .008)


# ------------------------------------------------------------------ car-park ramp
def carpark():
    """two lanes from the NE edge of the plot down under the plaza, beside the neighbour's boundary (position assumed, see data/gaps/site_plaza.json)"""
    c = ramp()
    if not c: return
    L, z, W0, W1, T, SP, SE = c["axis"], c["z"], c["w"][0], c["w"][1], c["wall"], c["portal"], c["end"]; w = K.part("site/walls"); fl = K.part("site/floor"); fr = K.part("site/frames"); cm = "concrete_fair"; lz = lambda s, d: float(lawn_z(np.array([L.at(s, d)[0]]), np.array([L.at(s, d)[1]]))[0])
    top = lambda s, d: lz(max(s, .3), d) + .25; st = L.stations(1.0, (c["start"], SP, SE)); on = lambda a, b: [s for s in st if a - 1e-6 <= s <= b + 1e-6]; dark = lambda s: float(np.interp(s, [SP - 1.5, SP + 1, SP + 5], [1, .42, .16])); g = lambda v, a: (v, v, v, a)
    # floor: landing in pavers, ribbed concrete on the slope, a kerb on both sides
    ground(fl, "paver_grey", c["landing"], c["z_xy"], 1.0, lambda x, y, d: np.c_[np.full((len(x), 3), .8), contact(d, .75, .2)])
    for d in (-W1 - T, -W0 + T):                                               # edging stones on both sides of the landing: lawn and paving meet below them
        s0 = max(L.project(_first(poly("plot_lawn"), L, -d - o))[0] for o in (-.05, .05)); pv = lambda s: float(c["z_xy"](*L.at(s, d))[0]); up = lambda s: max(lz(s, d - .05), lz(s, d + .05), pv(s)) + .02; e = float(outside(*L.at(s0, d))) + .03 if d < -W1 else -9; crest = lambda s: max(up(s), lerp(e, up(s), min(1, (s - s0) / .5)))
        for a, b in panels(L.L, 1.0, .004, s0, c["start"] - .004): loft(K.part("site/curbs"), "curb_stone", L, sorted({a, b, *[s for s in np.arange(math.ceil(a * 4) / 4, b, .25)]}), lambda s: [(d - .05, min(pv(s), lz(s, d - .05)) - .14, g(.95, .5)), (d - .05, min(pv(s), lz(s, d - .05)) + .004, g(.95, .5)), (d - .05, crest(s) - .010, g(.95, 1)), (d - .04, crest(s), g(.95, 1)), (d + .04, crest(s), g(.95, 1)), (d + .05, crest(s) - .010, g(.95, 1)), (d + .05, min(pv(s), lz(s, d + .05)) + .004, g(.95, .5)), (d + .05, min(pv(s), lz(s, d + .05)) - .14, g(.95, .5))], ends=(True, True), smooth_deg=50, v0=rnd("apron", round(a, 1), round(d, 1)) * 2)
    q = c["start"]; ribs = []
    while q < SP - .2: ribs.append(q); q += .30
    for a in ribs: b = a + .30 if a < ribs[-1] else SP; loft(fl, "concrete_light", L, [a, b], lambda s: [(d, z(s), g(.62, o * dark(s))) for d, o in ((-W1, .5), (-W1 + .35, .95), (-(W0 + W1) / 2, 1), (-W0 - .35, .95), (-W0, .5))]); fl.beam((*L.at(b - .02, -W1 + .3), z(b - .02) - .012), (*L.at(b - .02, -W0 - .3), z(b - .02) - .012), .035, .032, "concrete_light")
    loft(fl, "concrete_light", L, on(SP, SE), lambda s: [(d, z(s), g(.55, o * dark(s))) for d, o in ((-W1, .5), (-W1 + .35, .95), (-(W0 + W1) / 2, 1), (-W0 - .35, .95), (-W0, .5))])
    for d0, d1 in ((-W1, -W1 + .16), (-W0 - .16, -W0)): loft(K.part("site/curbs"), "curb_stone", L, on(c["start"], SE), lambda s: [(d0, z(s), g(.8, .5 * dark(s))), (d0, z(s) + .11, g(.8, dark(s))), (d0 + .01, z(s) + .12, g(.8, dark(s))), (d1 - .01, z(s) + .12, g(.8, dark(s))), (d1, z(s) + .11, g(.8, dark(s))), (d1, z(s), g(.8, .5 * dark(s)))], smooth_deg=50, ends=(True, False))
    # side walls in panels of 2.4 m, their tops follow the lawn; behind the portal they run on below ground
    for o, i in ((-W1 - T, -W1), (-W0, -W0 + T)):
        west = i == -W1; inner = i if west else o
        def prof(s, inside=False):
            t_, f = top(s, o if west else i), z(s) - .05; up = [(o, min(lz(s, o) - .10, z(c["start"]) - .05) if west else f, .6), (o, (lz(s, o) + .10) if west else min(f + .35, t_ - .03), .85 if west else .6), (o, t_ - .5 if not west and t_ - .5 > f + .4 else t_ - .02, 1), (o, t_ - .01, 1), (o + .01, t_, 1)]; dn = [(i - .01, t_, 1), (i, t_ - .01, 1), (i, min(max(t_ - .5, f + .36), t_ - .02) if west else t_ - .02, 1), (i, min(f + .35, t_ - .03) if west else lz(s, i) + .10, .62), (i, f if west else lz(s, i) - .1, .5)]; return up + dn
        for a, b in panels(L.L, 2.4, .010, c["start"], SP + .30): loft(w, cm, L, on(a, b) if len(on(a, b)) > 1 and abs(on(a, b)[0] - a) < 1e-6 and abs(on(a, b)[-1] - b) < 1e-6 else sorted({a, b, *on(a, b)}), prof, ends=(True, True), v0=rnd("cp", round(a, 1), west) * 3)
        e = (lambda s, sg=(1 if west else -1): [(inner, z(s) - .05, .3 * dark(s)), (inner, c["soffit"] + .02, .8 * dark(s))][::-1 if west else 1]); loft(w, cm, L, on(SP, SE), e)
    # portal: beam with coping, soffit with lamps, back wall in the dark
    a, b = L.at(SP, -W1 - T), L.at(SP, -W0 + T); ht = max(top(SP, -W1), top(SP, -W0)) + .02; body = Polygon([tuple(L.at(SP, -W1 - T)), tuple(L.at(SP, -W0 + T)), tuple(L.at(SP + .30, -W0 + T)), tuple(L.at(SP + .30, -W1 - T))]); solid(w, cm, body, ht, c["soffit"], ao=((0, .7), (.10, .95)), ch=.010, bottom=True)
    loft(w, cm, L, on(SP + .29, SE), lambda s: [(-W0, c["soffit"], g(.8, .6 * dark(s))), (-W1, c["soffit"], g(.8, .6 * dark(s)))]); q = L.at(SE, -W1), L.at(SE, -W0); w.quad(cm, (*q[1], z(SE) - .05), (*q[0], z(SE) - .05), (*q[0], c["soffit"]), (*q[1], c["soffit"]), color=(.7, .7, .7, .12))
    lit = K.part("site/led"); n = L.dir(SP); rot = math.degrees(math.atan2(n[1], n[0]))
    for d in (-W0 - 1.4, -W1 + 1.4):
        for s in np.arange(SP + 1.0, SE - .8, 2.4): m = L.at(s + .6, d); lit.box((*m, c["soffit"] - .045), (1.2, .09, .045), "lamp_common", rot=rot, faces="xXyYz")
    for s in np.arange(c["start"] + 2.2, SP - .5, 2.4):                        # step lights in the west wall
        m = L.at(s, -W1 + .004); lit.box((*m, z(s) + .55), (.26, .008, .055), "lamp_common", rot=rot)
    # height bar and hazard stripes at the portal
    for k in range(12): m = L.at(SP - .10, lerp(-W1 + .45, -W0 - .45, (k + .5) / 12)); fr.box((*m, z(SP) + 2.12), (.10, (W1 - W0 - .9) / 12, .11), "label_yellow" if k % 2 else "metal_black", rot=rot)
    for d in (-W1 + .7, -W0 - .7): m = L.at(SP - .10, d); fr.tube([(*m, z(SP) + 2.23), (*m, c["soffit"] + .30)], .006, "steel_galv", seg=5, caps=False)
    # guard on the side walls and above the portal
    A0 = c["start"] + 2.6; path = [tuple(L.at(A0, -W1 - T / 2)), tuple(L.at(SP + .15, -W1 - T / 2)), tuple(L.at(SP + .15, -W0 + T / 2)), tuple(L.at(A0, -W0 + T / 2))]; Q = Line(path); zt = lambda s: (lambda h: h if abs(L.project(Q.at(s))[0] - SP - .15) > .02 else ht)(top(L.project(Q.at(s))[0], L.project(Q.at(s))[1])); H = .86; m = "steel_painted_dark"
    for a, b in zip(Q.stations(1.25), Q.stations(1.25)[1:]):
        P0, P1 = (*Q.at(a), zt(a + 1e-4)), (*Q.at(b), zt(b - 1e-4)); up = lambda P, h: (P[0], P[1], P[2] + h); fr.beam(P0, up(P0, H), .045, .012, m, up=(*Q.dir(a + 1e-3), 0)); fr.beam(up(P0, H), up(P1, H), .012, .045, m); fr.beam(up(P0, .09), up(P1, .09), .010, .032, m); k = max(2, round((b - a) / .115))
        for j in range(1, k): u = lerp(np.array(P0), np.array(P1), j / k); fr.beam(up(tuple(u), .09), up(tuple(u), H), .011, .011, m)
    P1 = (*Q.at(Q.L), zt(Q.L - 1e-4)); fr.beam(P1, (P1[0], P1[1], P1[2] + H), .045, .012, m)
    # barriers, card readers, parking sign
    s0 = c["start"] - .6
    for d, sg in ((-W1 + .24, 1), (-W0 - .24, -1)):
        m = L.at(s0, d); z0 = float(c["z_xy"](*m)[0]); arm = L.at(s0 - .20, d); e = L.at(s0 - .20, d + sg * ((W1 - W0) / 2 - .32)); fr.box((*m, z0), (.30, .26, 1.02), "alu_white", rot=rot, bevel=.012); fr.box((*m, z0 + 1.02), (.33, .29, .035), "alu_dark", rot=rot, bevel=.006)
        for k in range(6): u0, u1 = lerp(arm, e, k / 6), lerp(arm, e, (k + 1) / 6); fr.beam((*u0, z0 + .90), (*u1, z0 + .90), .035, .085, "curb_red" if k % 2 else "metal_white", up=(0, 0, 1))
        r = L.at(s0 - 1.9 * sg, d - sg * .05); zr = float(c["z_xy"](*r)[0]) if sg > 0 else float(c["z"](s0 + 1.9)); fr.box((*r, zr - .04), (.12, .16, 1.16), "steel_painted_dark", rot=rot, bevel=.006); fr.box((*(r - L.dir(0) * .065 * sg), zr + .86), (.008, .11, .15), "screen_ui_blue", rot=rot)      # way in: before the barrier; way out: below it
    parking_sign(c, rot)


def parking_sign(c, rot):
    """slab in the style of the plaza signs with the blue P field, facing the road"""
    p = K.part("site/signs"); L = c["axis"]; m = L.at(c["start"] - 1.6, -c["w"][1] - c["wall"] - .62); z0 = float(lawn_z(m[:1], m[1:])[0]); W, D, H = .62, .14, 2.10; n = -L.dir(0); t = np.array([-n[1], n[0]])
    p.box((*m, z0 - .2), (D - .04, W - .04, .26), "metal_black", rot=rot, faces="xXyY"); p.box((*m, z0 + .06), (D, W, H), "sign_black", rot=rot, bevel=.008); P = unary_union([box(0, 0, .055, .30), Point(.105, .205).buffer(.095, 24).union(box(.05, .11, .105, .30))]).difference(Point(.105, .205).buffer(.045, 24).union(box(.055, .16, .105, .25))).union(box(0, 0, .055, .30)); f = box(0, 0, .44, .44); b = P.bounds
    from shapely.affinity import scale as sc, translate as tr
    for sg in (1, -1): nn, tt = n * sg, t * sg; o = m + nn * D / 2 - tt * .22; relief(p, f, (*o, z0 + 1.52), tt, nn, .001, .012, "sign_blue", "sign_blue"); relief(p, sc(tr(P, .22 - (b[0] + b[2]) / 2, .22 - (b[1] + b[3]) / 2), 1.05, 1.05), (*o, z0 + 1.52), tt, nn, .012, .018, "sign_white", "sign_white"); arrow = Polygon([(.22, .02), (.33, .15), (.25, .15), (.25, .34), (.19, .34), (.19, .15), (.11, .15)]); relief(p, arrow, (*o, z0 + 1.06), tt, nn, .001, .010, "pla_sign_cream", "pla_sign_cream")


# ------------------------------------------------------------------ stand-ins for the ray tracer
def proxies():
    """few triangles for everything that stands up; the ground itself is captured from above and needs none"""
    p = K.part("site/rt_upright", rt="proxy"); cm = "concrete_fair"; w, c = wall("wall_nw"), wall("cheek_a"); one = dict(ao=((0, .7),), ch=0)
    if w: path = [tuple(q) for q in w["path"]] + ([tuple(q) for q in c["path"]] if c else []); [solid(p, cm, g, w["z_top"], outside, top_mat="granite_steps", **one) for _, g in strip(LineString(path).simplify(.03).coords, 0, w["w"] + .04)]
    for i in ("cheek_b", "wall_n", "wall_se", "wall_yard"):
        w = wall(i)
        if w: L = Line(w["path"]); zs = w["z_top"] if isinstance(w["z_top"], list) else [w["z_top"]] * 2; zs = np.interp(L.s, np.linspace(0, L.L, len(zs)) if len(zs) != len(L.s) else L.s, zs); [solid(p, cm, g, lambda x, y, L=L, zs=zs: float(np.interp(L.project((x, y))[0], L.s, zs)), outside, **one) for _, g in strip(w["path"], 0, w["w"])]
    w = wall("planter_corner")
    if w: solid(p, cm, Polygon(ccw(w["path"])), w["z_top"], lambda x, y: min(outside(x, y), -.2), top_mat="mulch", **one)
    signs(p)


PARTS = dict(paving=paving, steps=steps, walls=walls, yard_wall=yard_wall, seam=seam, kerbs=kerbs, beds=beds, lawn=lawn, balustrade=balustrade, signs=signs, carpark=carpark, proxies=proxies)

if __name__ == "__main__":
    if not DESIGNED: note("ground.json holds the squeezed plaza of the old building position: result is a draft")
    want = sys.argv[1:] or list(PARTS); sys.modules["build_plaza_lib"].BODIES = bodies()
    for k in PARTS:
        if k in want: t0 = K.tri_count(); PARTS[k](); print(f"  {k:12s} {K.tri_count() - t0:7d} tris")
    save(K, "assets/geo/site_plaza.glb")
