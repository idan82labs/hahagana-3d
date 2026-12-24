"""Where the survey sits in the building frame B, and our plot as the architect drew it.

survey_ground_data.py was measured while frame B had the origin SURVEY_ORIGIN, with the plaza 1.05 m above the sidewalk at the W corner.
    S     what has to be added to survey coordinates (x, y) to get today's frame B: from origin_local_EN in data/frames.json
    UP    what has to be added to surveyed heights, which count from the plaza: from sidewalk_w_corner in data/levels.json
survey_ground.py and survey_ground_levels.py work in survey coordinates and move what they write with out().

While frames.json holds the survey origin, our plot is the squeezed design of survey_ground_data.PLOT.  With any other origin it is built from
the measured design in data/photogrammetry.json ("plaza"), fitted to the surveyed plot edge ("registration.fit_to_map").

To move the site:  change origin_local_EN in data/frames.json, then run survey_ground.py and survey_ground_levels.py (in this order).
To try it first:   GROUND_ORIGIN=56.58,17.59 GROUND_SITE_DIR=/some/dir python3 survey_ground.py      (same for the levels and ground_model)
"""
import json, math, os
from pathlib import Path

import numpy as np
from shapely.geometry import LineString, Polygon
from shapely.geometry.polygon import orient

import survey_ground_data as D

ROOT = Path(__file__).resolve().parents[2]
SURVEY_ORIGIN, SURVEY_SIDEWALK = (53.75, 18.0), -1.05                        # origin_local_EN of frame B and height of the W-corner sidewalk during the survey

_F = json.loads((ROOT / "data/frames.json").read_text()); _try = os.environ.get("GROUND_ORIGIN")
ORIGIN = tuple(map(float, _try.split(","))) if _try else tuple(_F["origin_local_EN"])
_a, _b = (math.radians(_F["building_frame"][k]) for k in ("x_bearing_deg", "y_bearing_deg")); _e, _n = SURVEY_ORIGIN[0] - ORIGIN[0], SURVEY_ORIGIN[1] - ORIGIN[1]
S = (round(_e * math.sin(_a) + _n * math.cos(_a), 3) + 0.0, round(_e * math.sin(_b) + _n * math.cos(_b), 3) + 0.0)
MOVED = math.hypot(*S) > .002
UP = round(json.loads((ROOT / "data/levels.json").read_text())["sidewalk_w_corner"] - SURVEY_SIDEWALK, 3)
into = lambda P: [(round(x - S[0], 3), round(y - S[1], 3)) for x, y, *_ in P]                       # frame B -> survey coordinates


def out(v, n=3):
    """survey coordinates -> frame B; a point [x, y, ...] or nested lists of points"""
    if len(v) and not isinstance(v[0], (list, tuple)): return [round(v[0] + S[0], n) + 0.0, round(v[1] + S[1], n) + 0.0, *v[2:]]
    return [out(p, n) for p in v]


def move(G):
    """everything in ground.json that is a coordinate"""
    if not MOVED: return G
    for k in ("surfaces", "ramps", "curbs", "markings", "lanes", "stairs", "walls", "anchors"):
        for o in G[k]:
            for f in ("poly", "holes", "path", "quads", "p", "foot", "top"):
                if f in o: o[f] = out(o[f])
    G["plots"] = {k: out(v) for k, v in G["plots"].items()}; b = G["bridge"] = json.loads(json.dumps(G["bridge"]))
    b["x0"], b["x1"], b["joint"] = round(b["x0"] + S[0], 3), round(b["x1"] + S[0], 3), out(b["joint"])
    for p in [*b["parapets"], b["abutment"]]: p["path"] = out(p["path"])
    return G


# ------------------------------------------------------------------------------------------------ the plot as designed
def _cross(p, q):
    """intersection of two straight lines, each given by two points"""
    (x1, y1), (x2, y2), (x3, y3), (x4, y4) = *p, *q; d = (x1 - x2) * (y3 - y4) - (y1 - y2) * (x3 - x4); a, b = x1 * y2 - y1 * x2, x3 * y4 - y3 * x4
    return (round((a * (x3 - x4) - (x1 - x2) * b) / d, 3), round((a * (y3 - y4) - (y1 - y2) * b) / d, 3))


def _at(P, v, k=0):
    """point of a polyline where x (k=0) or y (k=1) has the value v"""
    a, b = next((a, b) for a, b in zip(P, P[1:]) if min(a[k], b[k]) <= v <= max(a[k], b[k]) and a[k] != b[k]); w = round(a[1 - k] + (v - a[k]) / (b[k] - a[k]) * (b[1 - k] - a[1 - k]), 3)
    return (w, v) if k else (v, w)


def _design(Z, sign, fit, d):
    """plot outline (curves plot_edge and plot_se) and the same dict as survey_ground_data.PLOT, from the blocks "plaza", "slab_sign_junction" and
    "registration.fit_to_map" of photogrammetry.json.  Rule: outer edges lie on the surveyed plot edge and take their parts along (retaining wall and
    hedge N(), the group of junction steps J(), E wall), parts at the facade stay where they are drawn.  d = S minus the shift in that file, normally 0.
    Everything below is in frame B; q() converts to survey coordinates at the end"""
    T = lambda P: [tuple(p) for p in P]; old = lambda n: T(out(D.CURVES[n])); low = lambda p: (p[0], -20.0); my, mx, mz = zip(*((m["near_y"], m["dx"], m["dy"]) for m in fit["moves_xy"])); j = fit["junction_steps"]["move"]
    N = lambda P: [(round(x + float(np.interp(y, my, mx)) + d[0], 3), round(y + float(np.interp(y, my, mz)) + d[1], 3)) for x, y in P]; J = lambda P: [(round(x + j[0] + d[0], 3), round(y + j[1] + d[1], 3)) for x, y in P]
    st, pave, rail, kerb = Z["corner_steps"], T(Z["paving"]["polygon"]), T(Z["rear_balustrade"]["path"]), T(Z["hedge"]["inner_kerb"]); bw, be = (T(Z["beds_bar_yehuda"][k]["polygon"]) for k in ("west", "east"))
    wall, wing, tip = T(Z["nw_retaining_wall"]["outer_top_edge"]), J(Z["nw_wing_wall"]["face_on_steps_side"]), J(Z["nw_wing_wall"]["end"])                       # wall: from the steps round to the N corner
    wall, kerb, end = J(wall[:1]) + N(wall[1:]), N(kerb), N([pave[pave.index(kerb[-1]) + 1]])[0]; pl, cheek = J(Z["corner_planter"]["footprint"]), J(st["cheek_wall_right"]["path"])          # planter: front left, front right, back right, back left
    # the flights end at the wing wall, the planter and the cheek wall
    line = lambda f, k: J(st[f][k])
    fa, ta = [_cross(line("left_flight", "riser_foot"), wing), pl[0]], [_cross(line("left_flight", "top_nosing"), wing), _cross(line("left_flight", "top_nosing"), (pl[0], pl[3]))]
    fb, tb = [pl[1], _cross(line("right_flight", "riser_foot"), cheek)], [_cross(line("right_flight", "top_nosing"), (pl[1], pl[2])), _cross(line("right_flight", "top_nosing"), cheek)]
    # inner edges of the two beds along Bar-Yehuda = vertices they share with the paving: from the outer end inwards, then down the ramp; m = last level point
    w_in, e_in = [p for p in pave if p in bw][::-1], [p for p in pave if p in be]; mw, me = (next(i for i, (p, r) in enumerate(zip(P, P[1:])) if r[1] < p[1] - .2) for P in (w_in, e_in)); mouth = (w_in[-1][0], e_in[-1][0])
    # E end: wall on the surveyed fence between bed and front balustrade
    fence, edge = old("plot_se"), old("plot_edge"); x = LineString(e_in[:2]).intersection(LineString(fence)); e_in[0] = (round(x.x, 3), round(x.y, 3)); rail[0] = _at(fence, rail[0][1], 1); east = [e_in[0]] + [p for p in fence if e_in[0][1] + .05 < p[1] < rail[0][1] - .05] + rail[:1]
    w_in[0] = (round(w_in[0][0] + cheek[0][0] - st["cheek_wall_right"]["path"][0][0], 3), w_in[0][1])
    # outline: NE road (survey), N corner, retaining wall, steps, Bar-Yehuda (survey)
    front = [cheek[1]] + [p for p in edge if p[1] < -7.5 and p[0] > cheek[1][0] + .5]; outline = [p for p in edge if p[1] > 30 and p[0] > wall[-1][0] + 3] + wall[::-1] + fa + fb + front
    # the level part = paving, hedge strip and the area under the building
    platform = [tb[1], *w_in[:mw + 1], *e_in[:me + 1][::-1], *east[1:-1], *rail, *wall[::-1], fa[0], *ta, pl[3], pl[2], tb[0]]; ret = [rail[-1], wall[-1]]; yard = [p for p in fence if p[1] < e_in[0][1] - .3] + e_in[:1]
    k = min(range(len(wall)), key=lambda i: math.dist(wall[i], end)); drop = Z["rear_balustrade"]["z_foot"]["value"]; total = st["total"]["value"]
    cut = lambda a, b: ([_at(front, a)] if a else []) + [p for p in front if (a or -99) < p[0] < (b or 999)] + ([_at(front, b)] if b else [])
    q = into; stone = lambda **k: dict(kind="concrete_light", **k); flight = lambda i, f, t: dict(id=i, foot=q(f), top=q(t), risers=st["risers"], tread=st["going"]["value"], z_foot=-total)
    P = dict(
        flights=[flight("steps_a", fa, ta), flight("steps_b", fb, tb)], platform=q(platform),
        areas=[("plaza", "plaza", "paver_plaza", "plaza", -.015, [q(platform)], None),
               ("bed_front_w", "plot", "mulch", "plot", 0.0, [q([tb[1], *w_in, low(w_in[-1]), low(cheek[1]), cheek[1]])], "plot"),
               ("bed_front_e", "plot", "mulch", "plot", 0.0, [q([*e_in, low(e_in[-1]), (e_in[0][0] + 5, -20.0), (e_in[0][0] + 5, e_in[0][1])])], "plot"),
               ("plaza_ramp", "plaza", "paver_plaza", "plot", -.015, [q([*w_in[mw:], low(w_in[-1]), low(e_in[-1]), *e_in[me:][::-1]])], "plot"),
               ("bed_hedge_nw", "plaza", "mulch", "plaza", .03, [q([*kerb, end, *wall[k::-1], fa[0], wing[1], *tip])], "platform"),
               ("steps_a", "plaza", "granite_steps", "stairs", 0.0, "steps_a", "plot"), ("steps_b", "plaza", "granite_steps", "stairs", 0.0, "steps_b", "plot"),
               ("planter_corner", "plaza", "mulch", "plaza", Z["corner_planter"]["soil_z"], [q(pl)], None)],
        kerbs=[("k_plaza_bed_w", q([*w_in[:mw + 1][::-1], tb[1]]), "plaza", 0.0, .12, .12), ("k_plaza_ramp_w", q(w_in[mw:][::-1]), "plot", 0.0, .12, .12), ("k_plaza_bed_e", q(e_in[:me + 1]), "plaza", 0.0, .12, .12),
               ("k_plaza_ramp_e", q(e_in[me:]), "plot", 0.0, .12, .12), ("k_plaza_hedge", q([*kerb, end]), "plaza", 0.0, .12, Z["hedge"]["kerb_width"])],
        walls=[stone(id="wall_nw", path=q(wall[::-1]), w=Z["nw_retaining_wall"]["width"], z_top=Z["nw_retaining_wall"]["z_top"]["value"], note="smooth retaining wall, hedge behind it, garden lights along the hedge"),
               stone(id="cheek_a", path=q([fa[0], wing[1], tip[0]]), w=.30, z_top=Z["nw_wing_wall"]["z_top"], note="wing wall beside the left flight, .45 wide at the hedge, .23 at the top"),
               stone(id="cheek_b", path=q(cheek), w=st["cheek_wall_right"]["width"], z_top=st["cheek_wall_right"]["z_top"]),
               stone(id="planter_corner", path=q(orient(Polygon(pl)).exterior.coords[:-1]), closed=True, w=Z["corner_planter"]["rim_width"], z_top=Z["corner_planter"]["z_top"]["value"], note="planter between the two flights, round shrub"),
               stone(id="wall_n", path=q(ret), w=.20, z_top=0.0, note="return wall at the N corner; the lawn climbs along it"),
               stone(id="wall_se", path=q(east), w=Z["east_end"]["wall"]["width"], z_top=Z["east_end"]["wall"]["z_top"]["value"], note="on the plot boundary, neighbour's yard behind it"),
               stone(id="wall_yard", path=q(yard), w=.20, z_top=[round(1.2 - .9 * i / (len(yard) - 1), 2) for i in range(len(yard))], note="assumed: holds the bed above the neighbour's yard"),
               dict(id="balustrade_plaza", kind="glass_balustrade", path=q(rail), w=.03, z_top=1.05, note="frameless glass with slim top rail, as on the terrace; drawn .94 high in the renders")],
        anchors=[dict(id="slab_sign_junction", p=q(J([[sum(c[i] for c in sign["top_corners"]) / 4 for i in (0, 1)]]))[0], rot=180, size=tuple(sign["size"]), z_top=sign["top_z"])],
        levels=[(q(outline[:outline.index(wall[-1]) + 1]), "street", .11, .4), (q(cut(None, mouth[0])), "street", .11, .4), (q(cut(*mouth)), "street", .145, .3), (q(cut(mouth[1], None)), "street", .11, .4),
                (q(rail), "abs", drop, .4), (q(ret), ("abs", "street"), (drop, .11), .3), (q([w_in[mw], e_in[me]]), "abs", 0.0, .3), (q([cheek[0], *w_in[:mw + 1]]), "abs", -.02, .3), (q(e_in[:me + 1]), "abs", -.02, .4),
                (q(cheek), ("abs", "street"), (-.02, .11), .2), (q(yard), ("street", "abs"), (.11, -.02), .4), (q([rail[0]] + [p for p in fence if p[1] > rail[0][1] + .5][:1]), ("abs", "lawn_se"), (drop, 0.0), .4), (q([p for p in fence if p[1] > rail[0][1] + .5]), "lawn_se", 0.0, .4)],
        grid=(-10, -14, 193, 149))
    return q(outline), q(fence), P


# heights count from the plaza
D.ASL0 = round(D.ASL0 - UP, 3); D.STREET_S = [(x, y, z + UP, c) for x, y, z, c in D.STREET_S]; D.ROAD_E = [(x, a, b, z + UP) for x, a, b, z in D.ROAD_E]; D.VERGE_S = [(x, y, z + UP) for x, y, z in D.VERGE_S]
for _k in ("SPOTS_TERRAIN", "SPOTS_YARD", "SPOTS_SOUTH"): setattr(D, _k, [(x, y, z + UP, w) for x, y, z, w in getattr(D, _k)])
D.BRIDGE = {**D.BRIDGE, "z_road": round(D.BRIDGE["z_road"] + UP, 3)}

if MOVED:                                           # the zone and the building stay in frame B, the survey moves
    _p = json.loads((ROOT / "data/photogrammetry.json").read_text()); _r = _p["registration"]
    x0, x1, y0, y1 = D.ZONE; D.ZONE = (round(x0 - S[0], 3), round(x1 - S[0], 3), round(y0 - S[1], 3), round(y1 - S[1], 3)); D.TOWER = into(D.TOWER)
    D.CURVES["plot_edge"], D.CURVES["plot_se"], D.PLOT = _design(_p["plaza"], _p["signs"]["slab_sign_junction"], _r["fit_to_map"], tuple(v if abs(v) > .05 else 0.0 for v in (S[0] - _r["shift_site"][0], S[1] - _r["shift_site"][1])))
else:
    _w = next(w for w in D.PLOT["walls"] if w["id"] == "cheek_b"); _w["z_top"][-1] = round(_w["z_top"][-1] + UP, 3)       # its lower end stands on the sidewalk

INFO = dict(survey_origin_EN=list(SURVEY_ORIGIN), origin_local_EN=list(ORIGIN), shift=list(S), up=UP, plaza="as designed, fitted to the surveyed plot edge (data/photogrammetry.json)" if MOVED else "squeezed between facade and sidewalk, see data/gaps/site_ground.json",
            _doc="shift/up = added to the survey (survey_ground_data.py) to get this file; see pipeline/site/survey_ground_place.py for moving the building")
