"""Plaza of the building's own plot -> assets/geo/site_plaza.glb (chunk `site`, absolute heights, frame B).

    python3 status/pipeline/site/build_plaza.py            all parts
    PLAZA_OUT=/tmp/x GROUND_SITE_DIR=/tmp/y python3 …      drafts

Shapes come from data/site/ground.json (surfaces, stairs, walls, curbs inside the plot) and data/photogrammetry.json; nothing is measured here.
"""
import sys

from build_plaza_lib import *                                                  # noqa: F401,F403
from build_plaza_lib import _site_edge  # noqa: F401

K = Kit(); BUILDING = Polygon(surf("plaza")["holes"][0]).buffer(.3, join_style=2)       # the survey keeps 0.3 m inside the façade line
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
    p = K.part("site/floor", rt="self"); A = poly("plaza").union(BUILDING.buffer(-.2)).difference(BUILDING.buffer(-.12, join_style=2)); edge = unary_union([poly("plaza").exterior, BUILDING.exterior])
    for f in G["stairs"]: A = A.difference(top_slab(f))
    band = unary_union([LineString(curb(i)["path"]).buffer(.36, cap_style=2, join_style=2) for i in ("k_plaza_bed_w", "k_plaza_bed_e", "k_plaza_hedge") if curb(i)]).intersection(A)
    sw = LineString([(-.55, -.56), (BUILDING.bounds[2] + .1, -.56)]); nw = LineString([(-.55, -.56), (-.55, 27.3)]); drain = unary_union([sw, nw]).buffer(.065, cap_style=2, join_style=2).intersection(A); slot = unary_union([sw, nw]).buffer(.006, cap_style=2, join_style=2)
    field = A.difference(band).difference(drain); ao = lambda x, y, d: contact(d, .5, .26)
    ground(p, "paver_plaza", field, ZP, 6.0, ao, bands=(.1, .3, .8), edge=edge)
    ground(p, "granite_steps", band, ZP, 3.0, lambda x, y, d: np.c_[np.full((len(x), 3), .55), contact(d, .55, .1)], bands=(.12,), edge=edge)
    ground(p, "granite_steps", drain.difference(slot), ZP, 1.0, lambda x, y, d: np.full((len(x), 4), (.8, .8, .8, 1)))
    ground(p, "fac_joint", slot.intersection(drain), ZP - .05, 6.0, lambda x, y, d: np.full((len(x), 4), (.6, .6, .6, .4)))
    for i in ("plaza_ramp",):
        if surf(i): s = surf(i); ground(p, "paver_plaza", poly(i), lambda x, y, s=s: M.surface_z(s, x, y), 1.0, ao, bands=(.1, .3))


def top_slab(f):
    a, b = np.array(f["top"], float); L = Line([a, b]); return Polygon([tuple(L.at(-.05)), tuple(L.at(L.L + .05)), tuple(L.at(L.L + .05, .36)), tuple(L.at(-.05, .36))])


# ------------------------------------------------------------------ steps
def steps():
    p = K.part("site/steps", rt="self"); m = "granite_steps"; T, H = .04, .018                                  # slab thickness, recess of the riser
    for f in G["stairs"]:
        if not f["id"].startswith("steps_"): continue
        F, U = np.array(f["foot"], float), np.array(f["top"], float); n = f["risers"]; r = (f["z_top"] - f["z_foot"]) / n
        for i in range(n):
            q = i / (n - 1); L = Line([lerp(F[0], U[0], q), lerp(F[1], U[1], q)]); z = f["z_foot"] + r * (i + 1) + (ZP if i == n - 1 else 0); g = L.L + .10; k = max(2, round(g / 1.25)); off = .5 * (i % 2)
            cut = sorted({-.05, L.L + .05, *[-.05 + g * (j + off) / k for j in range(1, k + 1) if .3 < g * (j + off) / k < g - .3]})
            d1 = .36 if i == n - 1 else f["tread"] + H + .02; c = lambda t, a: (t, t, t, a); dk = .62
            prof = lambda s, d1=d1, z=z: [(H + .02, z - T, .3), (.002, z - T, .45), (0, z - T + .002, .8), (0, z - .006, 1), (.006, z, 1), (.035, z, 1), (.035, z, c(dk, 1)), (.075, z, c(dk, 1)), (.075, z, 1), (d1 - .16, z, 1), (d1 - .07, z, .82 if i < n - 1 else 1), (d1, z, .42 if i < n - 1 else 1)]
            for a, b in zip(cut, cut[1:]): loft(p, m, L, [a + .002, b - .002], prof, ends=(True, True), v0=rnd(f["id"], i, a) * 2, us=1)
            zb = (lambda s: outside(*L.at(s)) - .12) if i == 0 else (lambda s, z=z - r: z)
            loft(p, m, L, [-.05, *[L.L * j / 4 for j in range(5)], L.L + .05], lambda s: [(H, zb(s), .38), (H, zb(s) + .05 + (.12 if i == 0 else 0), .72), (H, z - T - .03, .7), (H, z - T + .004, .32)], v0=0)


# ------------------------------------------------------------------ walls, planters, kerbs
def walls():
    p = K.part("site/walls", rt="self"); cm, cap = "concrete_fair", "granite_steps"
    def low(x, y): return outside(x, y)
    # -- retaining wall of the hedge, running on as wing wall beside the left flight: concrete panels and cap stones
    w, c = wall("wall_nw"), wall("cheek_a"); path = [tuple(q) for q in w["path"]] + ([tuple(q) for q in c["path"]] if c else []); L = Line(path); zt = w["z_top"]; tw = w["w"] + .04; CT, OV = .06, .02
    corner = L.project(c["path"][0])[0] if c else L.L; fix = [L.project(q)[0] for q in w["path"][1:-1] if 0] + [corner - .55]
    pc = [b for a, b in panels(L.L, 2.4, 0, fixed=[corner - .55])][:-1]; cc = [b for a, b in panels(L.L, 1.2, 0, fixed=[corner - .55])][:-1]; del fix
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
        ring = ccw(w["path"]); L = Line(ring, closed=True); front = min(range(4), key=lambda i: (L.R[i] + L.R[i + 1])[1]); q = []                         # the two corners at the sidewalk are cut
        for i in range(4):
            a = L.P[i]
            if i in (front, (front + 1) % 4): k = .22 if i == front else .12; q += [tuple(a - L.t[i - 1] * k), tuple(a + L.t[i] * k)]
            else: q.append(tuple(a))
        body = Polygon(q); inn = body.buffer(-w["w"], join_style=2); zf = lambda x, y: min(outside(x, y), -.2); K.meta_planter = inn
        solid(p, cm, body.difference(inn), w["z_top"], zf, ch=.012, u0=.4, top_ao=1)
    # -- plain walls: at the N corner towards the lawn, and along the neighbour
    lawn = surf("plot_lawn")
    for i in ("wall_n", "wall_se", "wall_yard"):
        w = wall(i)
        if not w: continue
        L = Line(w["path"]); zs = w["z_top"] if isinstance(w["z_top"], list) else [w["z_top"]] * len(L.s); zs = zs if len(zs) == len(L.s) else np.interp(L.s, [0, L.L], [zs[0], zs[-1]]); tz = lambda x, y, L=L, zs=zs: float(np.interp(L.project((x, y))[0], L.s, zs))
        fz = (lambda x, y: float(M.surface_z(lawn, x, y))) if i == "wall_n" else (lambda x, y: outside(x, y)); cuts = [b for a, b in panels(L.L, 2.4, 0)][:-1]
        for s, g in strip(w["path"], 0, w["w"], cuts, .010): solid(p, cm, g, tz, fz, ch=.010, u0=rnd(i, round(s, 1)) * 5)
        if cuts:
            for s, g in strip(w["path"], .012, w["w"] - .012): solid(p, cm, g, lambda x, y: tz(x, y) - .012, lambda x, y: fz(x, y) - .1, ao=((0, .16),), under=.16, top_ao=.16, ch=0)


def kerb(p, path, base, h, w, pitch, mat="curb_stone", d0=0.0, gap=.004, ch=.010, deep=.12, tint=1.0):
    """row of edging stones on the left of the path; base(x, y) = level at the front"""
    L = Line(path)
    for a, b in panels(L.L, pitch, gap):
        t = tint * lerp(.92, 1.04, rnd("k", round(a, 2), round(L.P[0][0], 1))); c = lambda o: (t, t, t, o)
        loft(p, mat, L, [s for s in L.stations(1.2, (a, b)) if a - 1e-6 <= s <= b + 1e-6], lambda s: [(d0, base(*L.at(s)) - deep, c(.5)), (d0, base(*L.at(s)) + .004, c(.5)), (d0, base(*L.at(s)) + h * .5, c(.86)), (d0, base(*L.at(s)) + h - ch, c(1)), (d0 + ch, base(*L.at(s)) + h, c(1)), (d0 + w - ch, base(*L.at(s)) + h, c(1)), (d0 + w, base(*L.at(s)) + h - ch, c(1)), (d0 + w, base(*L.at(s)) + h * .3, c(.6))], ends=(True, True), smooth_deg=50, v0=rnd(a, L.L) * 2)


def kerbs():
    p = K.part("site/curbs", rt="self")
    for c in G["curbs"]:
        if not c["id"].startswith("k_plaza_"): continue
        ref = c["ref"]; base = (lambda x, y, r=ref: float(M.ref(r, x, y)) + ZP); kerb(p, c["path"], base, c["h"] - ZP, c["w"], 1.0 if "hedge" not in c["id"] else .5)
    for i in ("bed_front_w", "bed_front_e"):                                   # low edging where the beds meet the sidewalk
        for path in _site_edge.runs(i): kerb(p, path, outside, .09, .10, 1.0, tint=.97)
    for path in _site_edge.runs("plot_lawn"):
        if min(q[1] for q in path) > 30: kerb(p, path, outside, .03, .08, 1.0, tint=.95)


# ------------------------------------------------------------------ beds and lawn
def beds():
    p = K.part("site/beds", rt="self"); ao = lambda x, y, d: contact(d, .55, .12) * (.86 + .14 * vnoise(x * 1.7, y * 1.7, 3))
    for i in ("bed_front_w", "bed_front_e"):
        if surf(i): ground(p, "mulch", poly(i).buffer(-.02), lambda x, y, i=i: soil_z(i, x, y), .5, ao, bands=(.2,))
    if surf("bed_hedge_nw"): ground(p, "mulch", poly("bed_hedge_nw").buffer(-.02), lambda x, y: soil_z("bed_hedge_nw", x, y), .8, ao, bands=(.2,))
    if getattr(K, "meta_planter", None) is not None: ground(p, "mulch", K.meta_planter.buffer(.02), lambda x, y: soil_z("planter_corner", x, y), .5, ao, bands=(.15,))


def lawn():
    p = K.part("site/lawn", rt="self"); s = surf("plot_lawn")
    if s: ground(p, "grass_lawn", poly("plot_lawn"), lambda x, y: lawn_z(x, y), 1.0, lambda x, y, d: np.c_[lerp(.86, 1.05, vnoise(x / 3.1, y / 3.1, 5)), lerp(.9, 1.04, vnoise(x / 4.3, y / 4.3, 6)), np.full(len(x), .95), contact(d, .7, .2)], bands=(.25,))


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


def monolith(p, c, size, rot, z0, z1, plinth=.08):
    """dark slab with a recessed foot; returns (axes t, n) of its front"""
    a = math.radians(rot); n = np.array([-math.sin(a), math.cos(a)]); t = np.array([-n[1], n[0]]); t = -t                                  # seen from the front, t points to the right
    p.box((c[0], c[1], z0 - .3), (size[0] - .06, size[1] - .06, plinth + .3), "metal_black", rot=rot, bevel=0, faces="xXyY"); p.color = (1, 1, 1, 1); p.box((c[0], c[1], z0 + plinth), (size[0], size[1], z1 - z0 - plinth), "sign_black", rot=rot, bevel=.008); p.color = None
    return t, n


def signs():
    p = K.part("site/signs", rt="self"); L = logo_letters(); g = unary_union(L); a = anchor("slab_sign_junction")
    from shapely.affinity import scale as sc, translate as tr
    if a:                                                                      # slab at the junction with the glowing mark on both long faces
        c, (w, d), z1 = a["p"], a["size"], a["z_top"]; z0 = float(soil_z("bed_front_w", np.array([c[0]]), np.array([c[1]]))[0]); lit = w * .60; h = lit * LOGO["aspect_h_over_w"]; zc = z0 + .08 + (z1 - z0) * .56
        for r in (a["rot"], a["rot"] + 180):
            t, n = monolith(p, c, (w, d), a["rot"], z0, z1)[0:2] if r == a["rot"] else (-t, -n)
            f = sc(g, lit, lit, origin=(0, 0)); o = (c[0] + n[0] * d / 2, c[1] + n[1] * d / 2, zc - h / 2); relief(p, f.buffer(.010, join_style=2, mitre_limit=2).simplify(.001), o, t, n, .001, .016, "pla_sign_glow", "pla_sign_glow"); relief(p, f.simplify(.0006), o, t, n, .016, .034, "pla_sign_cream", "alu_white")
    q = PH["signs"].get("totem")
    if q:                                                                      # tall slab in front of the shops, letters one above the other
        x0, x1 = q["x"]; y0, y1 = q["y"]; c = ((x0 + x1) / 2, (y0 + y1) / 2); H = q["height"]; order = sorted(range(6), key=lambda i: (-round(L[i].centroid.y > .44), L[i].centroid.x)); zs = q["letters_z"]; cell = (zs[1] - zs[0]) / 6; lw = q["letters_x"][1] - q["letters_x"][0]
        t, n = monolith(p, c, (x1 - x0, y1 - y0), 180, ZP, H, .06)
        for m, r in ((1, 0), (-1, 1)):
            for k, i in enumerate(order):
                b = L[i].bounds; s = min((cell - .11) / (b[3] - b[1]), lw / (b[2] - b[0])); f = tr(sc(tr(L[i], -(b[0] + b[2]) / 2, -b[1]), s, s, origin=(0, 0)), 0, zs[1] - cell * (k + 1) + .055); o = (c[0] + n[0] * m * (y1 - y0) / 2, c[1] + n[1] * m * (y1 - y0) / 2, 0)
                relief(p, f.buffer(.008, join_style=2, mitre_limit=2).simplify(.001), o, t * m, n * m, .001, .014, "pla_sign_glow", "pla_sign_glow"); relief(p, f.simplify(.0006), o, t * m, n * m, .014, .030, "pla_sign_cream", "alu_white")


PARTS = dict(paving=paving, steps=steps, walls=walls, kerbs=kerbs, beds=beds, lawn=lawn, balustrade=balustrade, signs=signs)

if __name__ == "__main__":
    if not DESIGNED: note("ground.json holds the squeezed plaza of the old building position: result is a draft")
    want = sys.argv[1:] or list(PARTS)
    for k in PARTS:
        if k in want: t0 = K.tri_count(); PARTS[k](); print(f"  {k:12s} {K.tri_count() - t0:7d} tris")
    save(K, "assets/geo/site_plaza.glb")
