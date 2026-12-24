"""Hero-zone ground survey -> data/site/ground.json   (python3 status/pipeline/site/survey_ground.py)

Input: survey_ground_data.py (measured control points).  Heights live in data/site/levels.json: run survey_ground_levels.py afterwards.

How it works: every area is "painted" in a fixed order (later = on top); all outlines are noded together on a 1 mm grid and cut
into faces, each face belongs to the top-most area that covers it.  So neighbouring surfaces share exactly the same vertices:
no gaps, no overlaps, no T-junctions.  Slivers thinner than 6 cm are given to the neighbour with the longest common edge.

Position: the survey keeps its own coordinates; survey_ground_place.py moves the result to the building position in data/frames.json.

ground.json (frame B, metres, angles in degrees CCW)
  surfaces  {id, group, kind, ref, dz, uv_rot, poly (CCW), holes (CW)}   height of a point = ref surface + dz, see ground_model.surface_z
            those with a key `ramp` lie behind a dropped kerb: height per vertex `dzv` (same order as poly) instead of the constant dz
  curbs     {id, path, closed, kind, h, w, ref, dz, joint, wear}   path = kerb face on the road side; raised side on the LEFT; the stone occupies
            0..w to the left of the path; its top lies dz + h above the reference surface `ref` (dz = level of the lower side, road = 0);
            h <= .03 = dropped kerb at a crossing; h1 (if present) = height at the end of the path: stones that slope down to a dropped kerb;
            joint = stone length = length of one colour (which colour a path starts with was not measured); wear 0 fresh paint .. 1 gone
  ramps     paving behind the dropped kerbs: rises from 0 at the kerb (path) to dz within `depth`, side flares `flare` long, s = dropped part of the path
  markings  solid|dashed|double|stop: path, w, dash [on, gap] (a dash starts at the first point), sep (double: distance of the centre lines)
            crosswalk|hatch|blocks: quads (ready polygons)      arrow_*|diamond: p, rot (0 = points to +y), size, polygon in `glyphs`
  lanes     centre lines in driving direction with the measured lane width, for traffic
  stairs    foot and top line (seen from the street: foot first), up = plan direction, risers, tread, z_foot, z_top; the lowest riser goes down to the sidewalk
  walls     like curbs: occupy 0..w to the left of the path, z_top relative to the plaza (one value or one per vertex), bottom = ground on the right-hand side
  steps     (written by survey_ground_levels.py) vertical faces needed between neighbouring surfaces that no kerb closes: path [x, y, z low, z high],
            higher surface on the left.  Those with the key `bridge` are the edges of the bridge deck: solid only for `bridge.deck_thickness`, open below
  levels    (written by survey_ground_levels.py) heights of a few well-known points; the model itself is levels.json + ground_model.py
  materials ids of data/materials.json: curbs = colours that alternate stone by stone (length `joint`), markings = paint per colour
"""
import json, math, sys
from pathlib import Path

import numpy as np
from shapely import STRtree, unary_union
from shapely.geometry import LineString, Point, Polygon, box
from shapely.geometry.polygon import orient
from shapely.ops import polygonize, substring, linemerge

sys.path.insert(0, str(Path(__file__).resolve().parent))
import survey_ground_data as D
import survey_ground_place as place                 # may move D, therefore before anything reads it
from ground_model import SITE, rise

OUT = SITE / "ground.json"
MATERIALS = dict(curbs=dict(curb_stone=["curb_stone"], curb_red_white=["curb_red", "curb_white"], curb_black_white=["curb_black", "curb_white"], curb_red_yellow=["curb_red", "paint_yellow"]),
                 markings=dict(white="paint_white", yellow="paint_yellow"))
X0, X1, Y0, Y1 = D.ZONE
RECT = box(X0, Y0, X1, Y1)
NARROW = .06


# ------------------------------------------------------------------------------------------------ helpers
def ring(parts):
    """list of points and curve names ("-name" = reversed) -> points"""
    out = []
    for p in parts:
        if isinstance(p, str):
            c = D.CURVES[p.lstrip("+-")]
            out += c[::-1] if p[0] == "-" else c
        else:
            out.append(p)
    q = [out[0]]
    for p in out[1:]:
        if math.dist(p, q[-1]) > .02: q.append(p)
    if math.dist(q[0], q[-1]) < .02: q.pop()
    return q


def poly(parts):
    g = Polygon(ring(parts))
    return g if g.is_valid else g.buffer(0)


def smooth(g, n=2):
    """corner cutting for natural outlines; edges that leave the survey (x -114..198, y -119..154) run on straight, so that its border does not round them"""
    P = np.array(g.exterior.coords[:-1]); m = len(P); o = np.c_[1.0 * (P[:, 0] > 197.9) - (P[:, 0] < -113.9), 1.0 * (P[:, 1] > 153.9) - (P[:, 1] < -118.9)]; edge = o.any(1); Q = []
    far = lambda a, b: b + 40 * (b - a) / np.hypot(*(b - a))
    for k in range(m):
        a, p, b = P[k - 1], P[k], P[(k + 1) % m]; ea, eb = edge[k - 1], edge[(k + 1) % m]
        if not edge[k]: Q.append(p)
        elif ea and eb: Q.append(p + 60 * o[k])
        else: Q += ([] if ea else [p, far(a, p)]) + ([] if eb else [far(b, p), p])
    P = np.array(Q)
    for _ in range(n): Q = np.roll(P, -1, 0); P = np.stack([.75 * P + .25 * Q, .25 * P + .75 * Q], 1).reshape(-1, 2)
    return Polygon(P).buffer(0).simplify(.06)


def parts_of(g):
    if g.is_empty: return []
    return [p for p in getattr(g, "geoms", [g]) if p.geom_type == "Polygon" and p.area > 1e-6]


def lines_of(g):
    if g.is_empty: return []
    return [p for p in getattr(g, "geoms", [g]) if p.geom_type == "LineString" and p.length > 1e-6]


def xy(P, n=3):
    return [[round(float(p[0]), n) + 0.0, round(float(p[1]), n) + 0.0] for p in P]


def offset(P, d):
    """polyline shifted to its left by d (mitred)"""
    P = np.asarray(P, float); t = np.diff(P, axis=0); t /= np.hypot(*t.T)[:, None]; n = np.c_[-t[:, 1], t[:, 0]]
    m = np.r_[n[:1], (n[:-1] + n[1:]), n[-1:]]; m[1:-1] /= np.maximum((m[1:-1] ** 2).sum(1, keepdims=True) / 2, .5)
    return P + m * d


def tangent(P, p):
    """unit direction of the polyline P at the point nearest to p"""
    L = LineString(P); s = L.project(Point(p)); a, b = L.interpolate(max(s - 1.5, 0)), L.interpolate(min(s + 1.5, L.length))
    v = np.array([b.x - a.x, b.y - a.y]); return v / np.hypot(*v)


# ------------------------------------------------------------------------------------------------ 1. areas -> planar partition
ORGANIC = ("nat_", "cem_soil", "cem_path", "cem_ground", "s_verge_soil", "s_e_field", "yard_dusty", "track_")           # no straight edges in nature
REF = {"yard_main": "yard", "yard_dusty": "yard", "s_verge": "verge", "s_verge_soil": "verge"}      # everything else: rules in ref_of()
UV = {}                                                                                              # texture rotation, degrees


def ref_of(i, group):
    if i in REF: return REF[i]
    if i.startswith(("nat_", "cem_")) or i in ("w_lot_dirt", "s_e_field", "s_e_lawn", "s_s_field", "s_s_lawn1"): return "terrain"
    if i.startswith(("fs_", "amb_", "cul_", "mun_yard")): return "south"
    return "street"


def painted():
    """[(id, group, kind, ref, dz, polygon)] in painting order"""
    L = []; tracks = [(i, "path", k, "terrain", dz, LineString(P).buffer(w / 2, join_style="round", cap_style="flat").simplify(.03)) for i, k, dz, w, P in D.TRACKS]
    for i, g, k, dz, P in D.AREAS:
        if g == "yard" and tracks: L += tracks; tracks = []                     # tracks lie on natural ground only
        if g != "road": L.append((i, g, k, ref_of(i, g), dz, smooth(poly(P)) if i.startswith(ORGANIC) and i != "nat_base" else poly(P)))
    side = unary_union([p[5] for p in L if p[1] == "sidewalk" and p[2] == "paver_brick"])
    for c in D.BORDER["curves"]: L.append((f"sw_border_{c}", "sidewalk", D.BORDER["kind"], "street", .13, LineString(D.CURVES[c]).buffer(D.BORDER["w"], single_sided=True, join_style="mitre") & side))
    road = poly(D.ROAD_RING)
    cut = poly([(27.8, -95), (27.8, -125), (200, -125), (200, -55), (150, -60), (90, -80), (60, -97), (40, -98)])   # S street: older asphalt
    L.append(("road_main", "road", "asphalt", "street", 0.0, road))
    L.append(("road_s", "road", "asphalt_old", "street", 0.0, road & cut))
    L.append(("road_ne_apron", "road", "asphalt_old", "street", 0.0, road & poly([(53.0, 57.5), (52, 57.4), (55, 57.8), (59, 59.3), (63, 61.5), (65, 62.2), (69.8, 59.05), (71, 56), (55, 52)])))
    L += [(i, g, k, ref_of(i, g), dz, poly(P)) for i, g, k, dz, P in D.AREAS if g == "road"]
    for n, c in (("brt_w", "red_wb"), ("brt_e", "red_eb")):
        s = LineString(D.CURVES[c]).buffer(D.BRT["width"] / 2, cap_style="flat", join_style="mitre")
        for a, b in D.BRT["breaks"]: s = s - box(a, -90, b, 0)
        L.append((n, "road", "asphalt_red", "street", 0.0, s & road))
    for i, v in {**D.MEDIANS, **D.ISLANDS}.items():
        o = poly(v["ring"]); k, dz = v["base"]; L.append((i, "island", k, "street", dz, o))
        for j, (k, dz, P) in enumerate(v["sub"]):
            L.append((f"{i}.{j}", "island", k, "street", dz, o & poly(P)))
        if i == "med_NE":                       # turning circle: paved ring and green centre of the teardrop
            core = poly(["tearin"]); L.append(("tear_ring", "island", "paver_grey", "street", .07, TEAR_RING())); L.append(("tear_green", "island", "scrub", "street", .19, core))
    # our plot
    plot = poly(["plot_edge", "plot_se"]); clip = {"plot": plot, "platform": Polygon(D.PLOT["platform"]).buffer(0)}; F = {f["id"]: flight(f) for f in D.PLOT["flights"]}
    L.append(("plot_lawn", "plot", "grass_lawn", "plot", 0.0, plot))
    for i, g, k, r, dz, P, c in D.PLOT["areas"]:
        if isinstance(P, str): q = Polygon(F[P]["foot"] + F[P]["top"][::-1])
        elif P[0] == "strip": q = LineString(P[1]).buffer(P[2], cap_style="flat", join_style="mitre")
        else: q = unary_union([Polygon(p).buffer(0) for p in P])
        L.append((i, g, k, r, dz, q & clip[c] if c else q))
    L.append(("under_building", "building", "concrete_light", "plaza", -.02, Polygon(D.TOWER).buffer(-D.UNDER_INSET, join_style="mitre")))
    return L


def TEAR_RING():
    t = poly(["tear"]); keep = poly([(49.3, 72.4), (45, 78), (56, 84), (68, 78), (66, 66.4), (62.5, 65.0), (57.3, 65.6), (56.0, 66.2), (56.0, 69), (52, 71.5)])
    return t & keep


def flight(f):
    a, b = np.array(f["foot"][0], float), np.array(f["foot"][1], float); t = (b - a) / math.dist(a, b); n = np.array([-t[1], t[0]])    # up = left of the foot line
    d = (f["risers"] - 1) * f["tread"]
    return dict(foot=[tuple(a), tuple(b)], top=[tuple(p) for p in f.get("top", (np.round(a + n * d, 3), np.round(b + n * d, 3)))], up=[float(n[0]), float(n[1])], depth=d)


def ramps():
    """crossing ramps behind the dropped kerbs: path = kerb face from flare to flare, s = part of it that is dropped"""
    out = []

    def one(n, P, closed, flush, R, F):
        T = LineString(P + P[:1] if closed else P).length; L = LineString(P + P + P[:1] if closed else P)
        for a, b, *o in flush:
            if o: continue
            s, e = sorted(LineString(P + P[:1] if closed else P).project(Point(q)) for q in (a, b)); k = T if closed and s < F else 0.0; s0, e1 = max(s + k - F, 0), min(e + k + F, L.length)
            q = list(substring(L, s0, e1).coords); low = np.array(substring(L, s + k, e + k).coords); r = dict(id=f"r{len(out)}", curb="k_" + n, path=xy(q), s=[round(s + k - s0, 3), round(e + k - s0, 3)], depth=R, flare=F)
            out.append((r, Polygon(q + [tuple(v) for v in offset(low, R)[::-1]]).buffer(0)))

    for n, (_, _, _, flush, *_) in D.KERB_LINES.items(): one(n, list(D.CURVES[n]), False, flush, *D.RAMP_WALK)
    for i, v in {**D.MEDIANS, **D.ISLANDS}.items(): R = ring(v["ring"]); one(i, R if Polygon(R).exterior.is_ccw else R[::-1], True, v["flush"], *D.RAMP_ISLAND)
    return out


def partition(L, Z=()):
    P = [(i, g, k, r, dz, (q & RECT)) for i, g, k, r, dz, q in L]; P = [p for p in P if not p[5].is_empty]
    ln = unary_union([q.boundary for *_, q in P] + [RECT.boundary] + [q.boundary & RECT for _, q in Z], grid_size=.001)
    F = list(polygonize(ln)); T = STRtree(F); own = [-1] * len(F)
    from shapely import prepare
    for j, (*_, q) in enumerate(P):
        prepare(q)
        for f in T.query(q):
            if own[f] < j and q.contains(F[f].representative_point()): own[f] = j
    assert min(own) >= 0, "zone not covered"
    own = [(j, -1) for j in own]
    for n, (_, q) in enumerate(Z):                                              # raised paving inside a ramp: separate surface
        for f in T.query(q):
            if P[own[f][0]][3] == "street" and P[own[f][0]][4] > .05 and q.contains(F[f].representative_point()): own[f] = (own[f][0], n)
    # slivers -> neighbour with the longest common edge
    for _ in range(4):
        moved = 0
        for f, g in enumerate(F):
            if 2 * g.area / g.length > NARROW and g.area > .02: continue
            best = (0, None)
            for h in T.query(g):
                if h == f or own[h] == own[f]: continue
                s = g.boundary.intersection(F[h].boundary); l = sum(q.length for q in getattr(s, "geoms", [s]) if q.geom_type in ("LineString", "MultiLineString"))
                if l > best[0] and F[h].area > g.area: best = (l, own[h])
            same = any(own[h] == own[f] and h != f and g.boundary.intersection(F[h].boundary).length > .3 * g.length for h in T.query(g))
            if best[1] is not None and not same: own[f] = best[1]; moved += 1
        if not moved: break
    S = []
    for j, c in sorted(set(own)):
        i, g, k, r, dz, _ = P[j]; i = i if c < 0 else f"{i}.{Z[c][0]['id']}"
        for n, q in enumerate(sorted(parts_of(unary_union([F[f] for f in range(len(F)) if own[f] == (j, c)])), key=lambda q: -q.area)):
            S.append(dict(id=i if n == 0 else f"{i}~{n + 1}", group=g, kind=k, ref=r, dz=round(dz, 3), geom=orient(q)))
            if c >= 0: V = np.array(S[-1]["geom"].exterior.coords[:-1]); S[-1]["ramp"] = Z[c][0]["id"]; S[-1]["dzv"] = [round(float(v), 3) for v in dz * rise(Z[c][0], V[:, 0], V[:, 1])]
    return S


# ------------------------------------------------------------------------------------------------ 2. kerbs
def kerbs():
    out = []

    def add(i, P, kind, w, h, closed, dz, wear, ref, h1=None):
        g = LineString(P) & RECT
        for n, q in enumerate(lines_of(linemerge(g) if g.geom_type == "MultiLineString" else g)):
            if q.length < .15: continue
            c = list(q.coords); whole = closed and q.length > LineString(P).length - .01
            if whole and math.dist(c[0], c[-1]) < .005: c = c[:-1]
            o = dict(id=i if n == 0 else f"{i}~{n + 1}", path=xy(c), closed=bool(whole), kind=kind, h=round(h, 3), w=w, ref=ref, dz=dz, joint=.5 if kind == "curb_stone" else 1.0)
            if h1 is not None and abs(h1 - h) > .002: o["h1"] = round(h1, 3)
            if kind != "curb_stone": o["wear"] = wear
            out.append(o)

    def run(i, P, kind, w, h, flush=(), closed=False, colours=(), dz=0.0, wear=.3, ref="street", F=0.0):
        """cut a kerb at dropped sections (h .02, sloping stones of length F on both sides) and colour changes"""
        P = list(P) + ([P[0]] if closed else []); L = LineString(P); T = L.length; pr = lambda a, b: sorted((L.project(Point(a)), L.project(Point(b))))
        low = [(*pr(a, b), *(o or ("curb_stone", .02)), 0.0 if o else F) for a, b, *o in flush]; col = [(*pr(a, b), k) for a, b, k in colours]; laps = (-T, 0, T) if closed else (0,)
        if not low and not col: return add(i, P, kind, w, h, closed, dz, wear, ref)

        def look(m):
            """kind and height at arc length m"""
            k = next((c for s, e, c in col[::-1] if s <= m <= e), kind); hh = h
            for s, e, c, v, f in low:
                d = min(max(s - m - l, m + l - e, 0) for l in laps)
                if d == 0: return c, v
                if d < f: hh = v + (h - v) * d / f
            return k, hh

        cut = [v for s, e, *_ in low + col for v in (s, e)] + [v + l for s, e, _, _, f in low if f for v in (s - f, e + f) for l in laps]; st = sorted({0.0, T, *[v for v in cut if .02 < v < T - .02]}); segs = []
        for s, e in zip(st, st[1:]):
            if e - s < .02: continue
            k = look((s + e) / 2)[0]; a, b = look(s + 1e-4)[1], look(e - 1e-4)[1]
            if segs and segs[-1][2:] == (k, a, b) and a == b: segs[-1] = (segs[-1][0], e, k, a, b)
            else: segs.append((s, e, k, a, b))
        if closed and len(segs) > 1 and segs[0][2:] == segs[-1][2:] and segs[0][3] == segs[0][4]:           # join over the start point of the ring
            a, b = segs.pop(0), segs.pop(); c = list(substring(L, b[0], b[1]).coords) + list(substring(L, a[0], a[1]).coords)[1:]; add(f"{i}/0", c, b[2], w, b[3], False, dz, wear, ref)
        for n, (s, e, k, a, b) in enumerate(segs): add(f"{i}/{n + 1}", list(substring(L, s, e).coords), k, w, a, False, dz, wear, ref, b)

    for n, (kind, w, h, flush, colours, *ref) in D.KERB_LINES.items(): run("k_" + n, D.CURVES[n], kind, w, h, flush, False, colours, 0.0, D.WEAR.get(n, .4), *(ref or ["street"]), D.RAMP_WALK[1])
    for i, v in {**D.MEDIANS, **D.ISLANDS}.items():
        R = ring(v["ring"]); R = R if Polygon(R).exterior.is_ccw else R[::-1]
        run("k_" + i, R, v["curb"], .15, .155, v["flush"], True, v.get("colours", ()), F=D.RAMP_ISLAND[1])
    areas = {a[0]: a[4] for a in D.AREAS}
    for i, (h, dz) in D.INNER_KERBS.items():
        R = ring(areas[i] if i in areas else [i]); R = R if Polygon(R).exterior.is_ccw else R[::-1]; run("k_" + i, R, "curb_stone", .12, h, (), True, (), dz)
    plot = poly(["plot_edge", "plot_se"])
    for i, P, ref, dz, h, w in D.PLOT["kerbs"]: add(i, max(lines_of(LineString(P) & plot), key=lambda q: q.length).coords, "curb_stone", w, h, False, dz, 0, ref)                # low kerbs of the beds on our plaza
    return out


# ------------------------------------------------------------------------------------------------ 3. markings
def smooth_side(P, k=6):
    """rounder curve through the control points of a glyph (Catmull-Rom)"""
    P = np.asarray(P, float); Q = np.r_[2 * P[:1] - P[1:2], P, 2 * P[-1:] - P[-2:-1]]; o = []
    for a, b, c, d in zip(Q, Q[1:], Q[2:], Q[3:]):
        for t in np.linspace(0, 1, k, endpoint=False):
            o.append(.5 * ((2 * b) + (c - a) * t + (2 * a - 5 * b + 4 * c - d) * t * t + (3 * b - a - 3 * c + d) * t ** 3))
    return o + [P[-1]]


def glyphs():
    """arrow outlines measured in the panoramas; x right, y forward, origin = centre of the bounding box"""
    st = [(-.14, -1.2), (.14, -1.2), (.14, -.16), (.54, -.25), (0, 1.2), (-.54, -.25), (-.14, -.16)]
    outer = smooth_side([(.97, -1.03), (.84, -.5), (.47, .08), (.10, .34), (-.18, .43)]); inner = smooth_side([(-.27, .1), (-.03, .02), (.27, -.25), (.52, -.62), (.63, -1.03)])
    ca, sa = math.cos(math.radians(-4.5)), math.sin(math.radians(-4.5)); left = [(x * ca - y * sa, x * sa + y * ca) for x, y in [*outer, (-.1, 1.0), (-1.03, .47), (-.23, -.4), *inner]]      # 4.5 deg: mean of the fits on 40 arrows
    mir = lambda P: [(-x, y) for x, y in P][::-1]
    # combined arrows: straight arrow beside a branch, one common tail
    s = Polygon([(x - .55, y * 1.12) for x, y in st]); b_out = smooth_side([(-.41, -1.05), (-.25, -.7), (.05, -.38), (.42, -.2)]); b_in = smooth_side([(.42, .1), (-.02, -.08), (-.33, -.4), (-.5, -.8)])
    br = Polygon([(-.55, -1.3), *b_out, (.36, -.72), (1.28, -.02), (.42, .62), *b_in]); sr = orient((s | br).buffer(0)); sr = [tuple(p) for p in sr.exterior.coords[:-1]]
    dm = [(0, -1.0), (.42, 0), (0, 1.0), (-.42, 0)]
    g = {"arrow_straight": st, "arrow_left": left, "arrow_right": mir(left), "arrow_straight_right": sr, "arrow_straight_left": mir(sr), "diamond": dm}
    return {k: xy(orient(Polygon(v)).exterior.coords[:-1]) for k, v in g.items()}


def quad(a, b, w):
    a, b = np.array(a, float), np.array(b, float); t = (b - a) / math.dist(a, b); n = np.array([-t[1], t[0]]) * w / 2
    return xy([a - n, b - n, b + n, a + n])


def at(L, s):
    p = L.interpolate(s); return np.array([p.x, p.y])


def markings(road):
    M = []; C = D.CURVES
    clip = lambda P: [list(q.coords) for q in lines_of(LineString(P) & RECT)]

    def line(i, kind, P, w, colour, **kw):
        for n, q in enumerate(clip(P)):
            M.append(dict(id=i if n == 0 else f"{i}~{n + 1}", kind=kind, path=xy(q), w=w, color=colour, **kw))

    def dashed(i, P, w, colour, on, T, ph=None):
        L = LineString(P); s = 0.0 if ph is None else (ph - on / 2) % T
        if s - T + on > .25: line(i + "_0", "solid", list(substring(L, 0, s - T + on).coords), w, colour)         # rest of a dash at the stop line
        P = list(substring(L, s, L.length).coords)
        x, y = P[0]
        if not RECT.contains(Point(x, y)):                                 # keep the phase when the zone border cuts the line
            k = 0
            while not RECT.contains(Point(L.interpolate(s + k * T).coords[0])) and s + k * T < L.length: k += 1
            if s + k * T >= L.length: return
            P = list(substring(L, s + k * T, L.length).coords)
        line(i, "dashed", P, w, colour, dash=[on, round(T - on, 3)])

    for n, (T, on, ph, w) in D.LANE_LINES.items(): dashed("lane_" + n, C["lane_" + n], w, "white", on, T, ph)
    for i, kind, w, col, dash, P in D.LINES:
        P = C[P] if isinstance(P, str) else P
        if kind == "dashed": dashed(i, P, w, col, dash[0], sum(dash))
        elif kind == "double": line(i, "double", P, w, col, sep=.28)
        else: line(i, kind, P, w, col)
    for i, a, b, n in D.CROSSWALKS:
        a, b = np.array(a, float), np.array(b, float); Q = [quad(*(a + (b - a) * k / (n - 1)), .5) for k in range(n)]; m = (a + b) / 2; v = m[1] - m[0]
        e = (b - a).mean(0); e = e / np.hypot(*e) * .25; o = [a[0] - e, b[0] + e, b[1] + e, a[1] - e]
        M.append(dict(id=i, kind="crosswalk", poly=xy(orient(Polygon(o)).exterior.coords[:-1]), rot=round(math.degrees(math.atan2(v[1], v[0])) - 90, 2), w=.5, n=n, quads=Q, color="white"))
    isl = unary_union([poly(v["ring"]) for v in {**D.MEDIANS, **D.ISLANDS}.values()])
    for i, w, lw, E, ring_, S in D.STROKES:
        wide = lambda v, w0: v if isinstance(v, tuple) else (w0, v)
        edge = unary_union([LineString(e).buffer(t / 2, cap_style="flat", join_style="mitre") for t, e in (wide(e, lw) for e in E)]) if E else Polygon(); other = unary_union([LineString(l[5]).buffer(l[2] / 2) for l in D.LINES if not isinstance(l[5], str) and l[1] == "solid"]); Q = parts_of(edge - isl)
        for t, P in (wide(v, w) for v in S):
            a, b = np.array(P[0], float), np.array(P[1], float); c, d = np.array(P[-1], float), np.array(P[-2], float); P = [tuple(a + (a - b) / math.dist(a, b) * .3), *P[1:-1], tuple(c + (c - d) / math.dist(c, d) * .3)]                    # overshoot, then cut
            Q += parts_of((LineString(P).buffer(t / 2, cap_style="flat", join_style="mitre") & Polygon(ring_).buffer(0)) - edge - isl - other)
        M.append(dict(id=i, kind="hatch", quads=[xy(orient(q).exterior.coords[:-1]) for q in Q if q.area > .01], w=w, color="white"))
    for i, w, S in D.RUNGS: M.append(dict(id=i, kind="hatch", quads=[quad(a, b, w) for a, b in S if RECT.contains(LineString([a, b]))], w=w, color="white"))
    S = [s for i, _, s in D.RUNGS if i == "park_NW"][0]; Q = []
    for a, b in S:
        a, b = np.array(a, float), np.array(b, float); t = (b - a) / math.dist(a, b); n = np.array([-t[1], t[0]]) * D.PARK_T["half"]
        if RECT.contains(LineString([b - n, b + n])): Q.append(quad(b - n, b + n, D.PARK_T["w"]))
    M.append(dict(id=D.PARK_T["id"], kind="hatch", quads=Q, w=D.PARK_T["w"], color="white"))
    for i, P, w, dash, s0 in D.BLOCKS:
        L = LineString(P); s = s0; Q = []
        while s + dash[0] < L.length:
            if RECT.contains(L.interpolate(s + dash[0])): Q.append(quad(at(L, s), at(L, s + dash[0]), w))
            s += sum(dash)
        M.append(dict(id=i, kind="blocks", quads=Q, w=w, color="white"))
    K = dict(S="arrow_straight", L="arrow_left", R="arrow_right", SR="arrow_straight_right", SL="arrow_straight_left")

    def sym(i, kind, x, y, ref, d, col, size=1.0):
        if not RECT.contains(Point(x, y)): return
        if ref is None: a = d
        else: t = tangent(C[ref], (x, y)) * d; a = math.degrees(math.atan2(t[1], t[0]))
        M.append(dict(id=i, kind=kind, p=[x, y], rot=round((a - 90 + 180) % 360 - 180, 1), size=size, color=col))

    for n, (k, x, y, ref, d) in enumerate(D.ARROWS): sym(f"arrow_{n}", K[k], x, y, ref, d, "white")
    for n, (x, y, ref, d) in enumerate(D.BUS_ARROWS): sym(f"bus_{n}", "arrow_straight", x, y, ref, d, "yellow")
    for n, (x, y, ref, d) in enumerate(D.DIAMONDS): sym(f"diamond_{n}", "diamond", x, y, ref, d, "yellow")
    return M


# ------------------------------------------------------------------------------------------------ 4. traffic lanes
def lanes():
    out = []; C = D.CURVES
    for i, use, a, b, axis, bx, sign, share in D.LANES:
        k = 0 if axis == "x" else 1; bb = box(bx[0], bx[2], bx[1], bx[3]); cut = []
        for n in (a, b):
            q = max(lines_of(LineString(C[n]) & bb), key=lambda q: q.length); P = np.array(q.coords); P = P if P[0, k] < P[-1, k] else P[::-1]
            P[:, k] = np.maximum.accumulate(P[:, k]); cut.append(P)
        s0, s1 = max(P[0, k] for P in cut), min(P[-1, k] for P in cut); s = np.linspace(s0, s1, max(int((s1 - s0) / 2), 2) + 1)
        u, v = (np.interp(s, P[:, k], P[:, 1 - k]) for P in cut); m = u + (v - u) * share; P = np.c_[s, m] if k == 0 else np.c_[m, s]
        t = np.gradient(P, axis=0); t /= np.hypot(*t.T)[:, None]; w = np.abs(u - v) * np.abs(t[:, k]) * (1 if share == .5 else .5)          # width across the lane
        ok = np.abs(w / np.median(w) - 1) < .3; j = int(np.argmin(np.abs(np.arange(len(w)) - len(w) / 2) + 1e6 * ~ok)); a = e = j            # drop tapers and mouths
        while a > 0 and ok[a - 1]: a -= 1
        while e < len(w) - 1 and ok[e + 1]: e += 1
        P, w = P[a:e + 1], w[a:e + 1]
        out.append(dict(id=i, use=use, path=xy((LineString(P if sign > 0 else P[::-1])).simplify(.03).coords), width=round(float(np.median(w)), 2), width_min=round(float(w.min()), 2), width_max=round(float(w.max()), 2)))
    for i, c, d in (("brt_w", "red_wb", -1), ("brt_e", "red_eb", 1)): out.append(dict(id=i, use="brt", path=xy(C[c][::d]), width=3.2))
    return out


# ------------------------------------------------------------------------------------------------ 5. checks
def check(S):
    A = [s["geom"] for s in S]; U = unary_union(A); tot = sum(a.area for a in A); T = STRtree(A)
    ov = sum(A[i].intersection(A[j]).area for i in range(len(A)) for j in T.query(A[i]) if j > i)
    V = {p for a in A for r in [a.exterior, *a.interiors] for p in r.coords}; tj = 0
    for p in V:
        for j in T.query(Point(p).buffer(1e-4)):
            for r in [A[j].exterior, *A[j].interiors]:
                if r.distance(Point(p)) < 1e-6 and p not in set(r.coords): tj += 1
    bad = [s["id"] for s in S if not s["geom"].is_valid]; thin = [(s["id"], round(2 * s["geom"].area / s["geom"].length, 3)) for s in S if 2 * s["geom"].area / s["geom"].length < NARROW]
    return dict(surfaces=len(S), zone_m2=round(RECT.area, 1), covered_m2=round(U.area, 1), gap_m2=round(RECT.area - U.area, 3), overlap_m2=round(ov, 4), sum_m2=round(tot, 1), t_junctions=tj, invalid=bad, thin=thin,
                vertices=sum(len(r.coords) - 1 for a in A for r in [a.exterior, *a.interiors]))


def build():
    Z = ramps(); S = partition(painted(), Z); rep = check(S); plot = poly(["plot_edge", "plot_se"]); road = poly(D.ROAD_RING)
    for s in S: s["uv_rot"] = uv_rot(s)
    G = {"_doc": "Ground survey of the hero zone, frame B, metres. Built by pipeline/site/survey_ground.py; heights: levels.json + pipeline/site/ground_model.py (surface_z, top_z). "
                 "curbs: raised side on the left of the path. markings: rot 0 = pointing to +y. ids with ~n = further parts of the same area.",
         "frame": "B", "zone": [round(v + place.S[i // 2], 3) for i, v in enumerate(D.ZONE)], "registration": place.INFO,
         "materials": MATERIALS,
         "refs": {"street": "street model (levels.json z_street); road = dz 0", "terrain": "natural ground", "yard": "building-materials yard, below the road", "south": "station yards, above the road",
                  "verge": "slope between the Bar-Yehuda path and those yards", "plaza": "our plaza 0.00", "plot": "our lawns, beds and ramp (fine grid)", "stairs": "see stairs"},
         "surfaces": [dict(id=s["id"], group=s["group"], kind=s["kind"], ref=s["ref"], dz=s["dz"], uv_rot=s["uv_rot"], **{k: s[k] for k in ("ramp", "dzv") if k in s}, poly=xy(s["geom"].exterior.coords[:-1]), holes=[xy(r.coords[:-1]) for r in s["geom"].interiors]) for s in S],
         "ramps": [r for r, _ in Z], "curbs": kerbs(), "glyphs": glyphs(), "markings": markings(road), "lanes": lanes(),
         "stairs": [dict(id=f["id"], foot=xy(q["foot"]), top=xy(q["top"]), up=[round(v, 4) for v in q["up"]], risers=f["risers"], tread=f["tread"], z_top=0.0, z_foot=f["z_foot"]) for f, q in ((f, flight(f)) for f in D.PLOT["flights"])],
         "walls": [{**w, "path": xy(w["path"]), "closed": w.get("closed", False)} for w in D.PLOT["walls"]], "anchors": D.PLOT["anchors"],
         "plots": {"status": xy(orient(plot).exterior.coords[:-1]), "platform": xy(orient(Polygon(D.PLOT["platform"])).exterior.coords[:-1]), "tower": xy(D.TOWER)},
         "bridge": D.BRIDGE}
    return place.move(G), S, rep


def write(G):
    """one item per line: small and still readable in a diff"""
    OUT.parent.mkdir(parents=True, exist_ok=True); c = lambda v: json.dumps(v, separators=(",", ":"))
    with OUT.open("w") as f:
        f.write("{\n" + ",\n".join(c(k) + ": " + c(v) for k, v in G.items() if not isinstance(v, list)))
        for k, v in G.items():
            if isinstance(v, list): f.write(",\n" + c(k) + ": [\n" + ",\n".join(c(i) for i in v) + "\n]")
        f.write("\n}\n")


# main direction of the brick bond: along the kerb for walks, along the facade on the plaza
def uv_rot(s):
    if s["group"] in ("plaza", "plot", "building"): return 0.0
    if s["kind"] in ("asphalt", "asphalt_old", "scrub", "grass_dry", "grass_lawn", "soil_dry", "gravel", "mulch", "stone_beige"): return 0.0
    r = np.array(s["geom"].minimum_rotated_rectangle.exterior.coords); e = np.diff(r, axis=0)[:2]; v = e[np.argmax(np.hypot(*e.T))]; a = math.degrees(math.atan2(v[1], v[0]))
    return round((a + 90) % 180 - 90, 1)


if __name__ == "__main__":
    G, S, rep = build()
    print(json.dumps(rep)); print("curbs", len(G["curbs"]), "markings", len(G["markings"]))
    for l in G["lanes"]: print(f"  lane {l['id']:9s} width {l['width']:.2f}" + (f" ({l['width_min']:.2f}-{l['width_max']:.2f})" if "width_min" in l else ""))
    if rep["invalid"] or rep["gap_m2"] > .01 or rep["overlap_m2"] > .01: sys.exit("partition check failed")
    write(G)
    print(OUT, round(OUT.stat().st_size / 1024), "kB")
