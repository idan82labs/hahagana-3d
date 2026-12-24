"""Builds data/site/objects.json: everything that stands up within about 320 m of the building, plus traffic paths and far landmarks.

    python3 pipeline/site/survey_objects.py                                       build + checks

Sources (local EN metres, so a new building position in data/frames.json only needs a rerun):
    survey_objects_tier1.py    buildings within 120 m, written for the modeller
    survey_objects_bulk.py     houses, trees, hedges, vehicles, roof collectors read off the 2026 ortho
    survey_objects_street.py   lamps, signals, signs, shelters, fences, walls, goods in the yard
    survey_objects_far.py      traffic, landmarks, material table
Heights: buildings within 120 m measured; everything else stands on ground_model (rerun after changes of ground.json / levels.json).
"""
import json, math, sys, zlib
from pathlib import Path

import numpy as np
from shapely import STRtree
from shapely.geometry import LineString, MultiPoint, Point, Polygon
from shapely.geometry.polygon import orient
from shapely.ops import nearest_points, unary_union

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "pipeline/lib"), str(Path(__file__).resolve().parent)]
import ground_model as gm
import survey_objects_bulk as K
import survey_objects_far as F
import survey_objects_street as S
from frames import b2en, en2b
from survey_objects_tier1 import T1

OUT = ROOT / "data/site/objects.json"
R_MAX, R_T1 = 320.0, 120.0
WARN = []
COMPASS = dict(N=0, NE=45, E=90, SE=135, S=180, SW=225, W=270, NW=315)
SIZES = dict(car=[4.45, 1.82, 1.48], suv=[4.7, 1.92, 1.72], van=[5.2, 2.0, 2.0], pickup=[5.3, 1.9, 1.82], ambulance=[5.9, 2.05, 2.7], truck=[8.0, 2.5, 3.2], minibus=[7.2, 2.2, 2.8], bus=[12.0, 2.55, 3.1])

# ---------------------------------------------------------------- rules for the houses beyond 120 m: enough to build them without a photo
ARCHETYPES = {
    "house1": "Single-storey house. Storey 3.0 m, plinth 0.3 m stone. Windows 1.2 x 1.1 m (sill 0.95) every 3 to 3.6 m, white aluminium frames, white shutter box or grey slatted shutter half down on one window in three; bathroom window 0.6 x 0.6 at 1.7 m. Steel or timber door 1.0 x 2.1 m on the street side under a 1.2 m canopy. Flat roof: rendered parapet 0.35 m, white or light-grey membrane; tiled roof: eaves overhang 0.5 m with white soffit and gutter. One AC unit per 60 m2 on a side wall, one satellite dish or antenna on every third house.",
    "house2": "Two- or three-storey villa. Storey 3.0 m. Windows 1.4 x 1.2 m upstairs and 1.8 x 2.1 m glazed doors to the garden, white or bronze frames, shutter boxes; one balcony 3 x 1.4 m on the street or garden side with white balustrade or glass; entrance with stone-clad jambs and a flat canopy; render with one accent wall in cream stone on every second house. Flat roof: parapet 0.5 m, stair box 2.5 x 3 x 2.4 m on every third; tiled roof: hipped or gabled as given, overhang 0.5 m. AC units on the side wall or on the flat roof, garden wall 1.2 m with a steel gate towards the street.",
    "shed": "Car port, garden store or lean-to: light steel or timber frame, corrugated sheets as given, mono pitch 3 to 6 degrees, no windows, one side open or with a 2.4 x 2.1 m door. Walls rusty or stained at the bottom.",
    "pergola": "Open pergola: posts 0.12 m every 2.5 to 3 m, slats 0.05 x 0.12 m every 0.3 m or reed cover, no walls.",
    "duplex": "Terraced house of the row along HaShalom street. Three storeys, white render. Red tiled roof, ridge parallel to the street (as given), white party walls 0.35 m above the tiles stepping down with the slope. Street side: car port with a dark-red tiled porch roof, stone-clad gate posts, door; first floor balcony with pink-beige rendered panels and dark railing, windows 1.4 x 1.2 m; second floor window pair. Garden side: glazed doors, pergola or white awning, 1.6 m garden wall. Two solar collectors and a white boiler on the south-west slope.",
    "apartments": "Apartment block. Storey 3.0 m, cream or white render, stair well as a vertical strip of small windows or a raised slab, windows 1.3 x 1.2 m in pairs every 3.4 m, balconies 3.2 x 1.5 m stacked on the long sides, half of them closed with white shutters, AC units under every second window. Flat roof with parapet 0.6 m, stair box 2.6 m high, rows of solar collectors with white boilers (as given), antennas.",
    "commercial": "Commercial or office building: see the note of the building; ribbon windows or shop fronts on the ground floor 3.6 m high, sign band 0.8 m above them, flat roof with parapet 0.8 m, AC units 1.2 x 1.0 x 1.2 m in groups, ducts.",
    "public": "School, kindergarten or community building: storey 3.4 m, white or cream render with coloured fields, windows 2.4 x 1.4 m in rows with white frames, covered walkway, shade sails in the yard, fence 2 m.",
    "stadium": "Main stand of the football ground: 12 rows of white and blue seats, tread 0.8 m, riser 0.42 m, rendered curved rear wall with stairs."}


# ================================================================ small geometry helpers
r3 = lambda v: round(float(v), 3) + 0.0
r2 = lambda v: round(float(v), 2) + 0.0
def B(p): x, y = en2b(p[0], p[1]); return [r3(x), r3(y)]
def rot(bearing): a = (62.3 - bearing + 180) % 360 - 180; return round(a, 1) + 0.0
def vec(bearing): a = math.radians(rot(bearing) + 90); return np.array([math.cos(a), math.sin(a)])                # compass bearing -> unit vector in B
def rot_of(v): return round((math.degrees(math.atan2(v[1], v[0])) - 90 + 180) % 360 - 180, 1) + 0.0                    # direction in B -> rot of an object whose front looks that way
def poly(p, eps=0.02):
    q = Polygon([B(c) for c in p]); q = q if q.is_valid else q.buffer(0); q = max(q.geoms, key=lambda g: g.area) if hasattr(q, "geoms") else q
    return [[r3(x), r3(y)] for x, y in orient(q).exterior.coords[:-1]]
def edges(q): return [(np.array(q[i]), np.array(q[(i + 1) % len(q)])) for i in range(len(q))]
def facing_edge(q, bearing):
    """longest edge of a CCW polygon whose outward normal looks towards the compass bearing"""
    d = vec(bearing); best = max(edges(q), key=lambda e: (lambda t, l: ((t[1] * d[0] - t[0] * d[1]) / l > .7) * l if l > .05 else 0)(e[1] - e[0], np.hypot(*(e[1] - e[0])))); return [[r3(c) for c in p] for p in best]
def top(p, z=None): return r2(gm.top_z(*p))
def road_z(p): return r2(gm.street_z(*p))
def in_grid(x, y): return -400 <= x <= 480 and -420 <= y <= 440
def densify(path, step=4.0):
    o = [np.array(path[0], float)]
    for a, b in zip(path, path[1:]):
        a, b = np.array(a, float), np.array(b, float); n = max(1, math.ceil(np.hypot(*(b - a)) / step - 1e-6)); o += [a + (b - a) * i / n for i in range(1, n + 1)]
    return [[r3(c) for c in p] for p in o]
def clean(d): return {k: v for k, v in d.items() if v is not None and not (isinstance(v, (str, list, dict)) and not v)}


_plan = json.loads((ROOT / "data/site/ground.json").read_text())
PLOT = Polygon(_plan["plots"]["status"]).buffer(0)                                                # our finished plot: nothing of the survey may stand inside
LANES = {l["id"]: l for l in _plan["lanes"]}
CARRIAGE = unary_union([LineString(l["path"]).buffer(l["width"] / 2 - .2, cap_style="flat") for l in _plan["lanes"]])
FOOT = Polygon([(0, 0), (71, 0), (71, 28), (45, 48), (10, 35), (0, 27)])                                             # outline of our building, only for distances and tiers
def dist(p): return FOOT.distance(Point(p))


# ================================================================ buildings
def roof_z(part, x, y):
    """height of the roof surface of a part (B) above point x, y"""
    r = part["roof"]
    if "z" in r: return r["z"]
    if "low_edge" in r:
        a, b = np.array(r["low_edge"][0]), np.array(r["low_edge"][1]); t = b - a; n = np.array([-t[1], t[0]]) / np.hypot(*t)                              # inward normal of a CCW edge
        far = max(float((np.array(p) - a) @ n) for p in part["poly"]); return r["z_low"] + (r["z_high"] - r["z_low"]) * np.clip(float((np.array([x, y]) - a) @ n) / far, 0, 1)
    if "ridge" in r:
        l = LineString(r["ridge"]); far = max(l.distance(Point(p)) for p in part["poly"]); return r["z_ridge"] - (r["z_ridge"] - r["z_eave"]) * min(1, l.distance(Point(x, y)) / far)
    if r["kind"] == "vault":                                                                                       # circular arc over the axis
        l = LineString(r["axis"]); w = max(l.distance(Point(p)) for p in part["poly"]); f = r["z_crown"] - r["z_eave"]; R = (w * w + f * f) / (2 * f); return r["z_crown"] - R + math.sqrt(max(0, R * R - min(w, l.distance(Point(x, y))) ** 2))
    return part["z1"]


def top_part(parts, x, y):
    c = [p for p in parts if Polygon(p["poly"]).buffer(.4).contains(Point(x, y))]
    return max(c, key=lambda p: roof_z(p, x, y)) if c else None


def conv(d, z_at):
    """generic conversion of a detail: poly, path, p, a/b, axis -> B; bearing -> rot"""
    o = dict(d)
    if "poly" in o: o["poly"] = poly(o["poly"])
    if "path" in o: o["path"] = [B(p) for p in o["path"]]
    for k in ("axis", "ridge"):
        if k in o: o[k] = [B(p) for p in o[k]]
    if "p" in o: o["p"] = B(o["p"])
    if "bearing" in o: o["rot"] = rot(o.pop("bearing"))
    if "a" in o: o["a"], o["b"] = B(o["a"]), B(o["b"])
    if "face" in o:
        f = o.pop("face"); br = COMPASS[f] if isinstance(f, str) else f
        if "poly" in o: a, b = facing_edge(o["poly"], br); t = np.array(b) - np.array(a); o["face_rot"] = rot_of((t[1], -t[0]))
        else: o["face_rot"] = rot(br)
    if "z" not in o and z_at:
        c = o.get("p") or o.get("a") or (lambda q: [q.x, q.y])(Polygon(o["poly"]).centroid if "poly" in o else LineString(o["path"]).interpolate(.5, normalized=True)); o["z"] = r2(z_at(*c))
    return o


def tier1():
    out = []
    for i, t in T1.items():
        parts = []
        for p in t["parts"]:
            q = dict(p, poly=poly(p["poly"])); r = dict(p["roof"])
            if "low_edge" in r: r["low_edge"] = facing_edge(q["poly"], COMPASS[r["low_edge"]])
            if "axis" in r: r["axis"] = [B(c) for c in r["axis"]]
            q["roof"] = r; parts.append(q)
        solid = [(Polygon(p["poly"]), p["z0"], p["z1"]) for p in parts]; feats = []
        for f in t["features"]:
            g = conv(f, None); a, b = np.array(g["a"]), np.array(g["b"]); L = float(np.hypot(*(b - a))); u = (b - a) / L; s = g.get("s") or [0, L]; z = g.get("z", [0, 1])
            m = a + u * (s[0] + s[1]) / 2; nl = np.array([-u[1], u[0]]); zm = sum(z) / 2
            inside = lambda q: any(P.contains(Point(q)) and z0 - .1 < zm < z1 + .1 for P, z0, z1 in solid)
            l, r = inside(m + nl * .4), inside(m - nl * .4)
            if l == r: l, r = inside(m + nl * 1.2), inside(m - nl * 1.2)
            if l == r: w = Polygon(poly(t["outline"])).representative_point(); l = float(np.dot(np.array([w.x, w.y]) - m, nl)) > 0; r = not l; WARN.append(f"tier1 {i}: side of {f['kind']} at {f['a']}-{f['b']} taken from the outline")
            if r: g["a"], g["b"] = g["b"], g["a"]; s = [L - s[1], L - s[0]]; u, nl = -u, -nl                                              # the building must be on the left of a -> b
            g["s"] = [r3(max(0, s[0])), r3(min(L, s[1]))]; g["len"] = r3(L); g["rot"] = rot_of(-nl); feats.append(g)
            if s[0] < -.35 or s[1] > L + .35: WARN.append(f"tier1 {i}: {f['kind']} s {s} exceeds the wall ({L:.2f} m)")
        det = [conv(d, lambda x, y: (lambda p: roof_z(p, x, y) if p else t["z_top"])(top_part(parts, x, y))) for d in t["roof_details"]]
        free = [conv(d, lambda x, y: gm.top_z(x, y)) for d in t.get("free", [])]
        q = poly(t["outline"]); d = FOOT.distance(Polygon(q))
        out.append(clean(dict(id=i, name=t["name"], tier=1, dist=round(d, 1), poly=q, ground_dz=t["ground"], storeys=t["storeys"], h=t["h"], z_top=t["z_top"], roof=t["roof"], roof_mat=t["roof_mat"], parts=parts, facade=t["facade"], features=feats, roof_details=det, free=free,
                              description=" ".join(t["description"].split()), ref_images=["site_survey/" + r for r in t["refs"]])))
        out[-1].setdefault("roof_details", [])
    return out


def cut_overlaps(bld):
    """houses that overlap: the lower one is cut back at the wall of the higher one"""
    P = {b["id"]: Polygon(b["poly"]) for b in bld}; o = sorted((b for b in bld if b["tier"] == 2 or "arch" in b), key=lambda b: -b["z_top"]); n = 0
    for k, b in enumerate(o):
        for a in o[:k]:
            p, q = P[b["id"]], P[a["id"]]
            if not p.intersects(q) or p.intersection(q).area < .02: continue
            r = p.difference(q.buffer(.02, join_style="mitre")); r = max(r.geoms, key=lambda g: g.area) if hasattr(r, "geoms") else r; r = r.simplify(.05)
            if r.is_empty or r.area < .35 * p.area or r.interiors: WARN.append(f"{b['id']} lies inside {a['id']} ({p.intersection(q).area:.1f} of {p.area:.1f} m2)"); continue
            P[b["id"]] = r; b["poly"] = [[r3(x), r3(y)] for x, y in orient(r).exterior.coords[:-1]]; n += 1
    return n


def long_axis(q, bearing=None):
    """centre, unit vector of the long side and half extents of a polygon (minimum rectangle, or along a given bearing)"""
    P = Polygon(q)
    if bearing is None: c = np.array(P.minimum_rotated_rectangle.exterior.coords[:-1]); e = [c[1] - c[0], c[2] - c[1]]; u = max(e, key=lambda v: np.hypot(*v)); u = u / np.hypot(*u)
    else: u = vec(bearing)
    v = np.array([-u[1], u[0]]); X = np.array(q); s, t = X @ u, X @ v; return u * (s.max() + s.min()) / 2 + v * (t.max() + t.min()) / 2, u, (s.max() - s.min()) / 2, (t.max() - t.min()) / 2


NAMES = dict(house1="House", house2="House", duplex="Semi-detached house", apartments="Apartment building", shed="Shed", pergola="Pergola", commercial="Commercial building", public="Public building", stadium="Stadium stand")


def tier2():
    out = []; boilers = [(B((e, n)), k) for e, n, k in K.BOILERS]; used = set()
    for i, st, eave, ridge, arch, form, wall, rm, g, outline, note in K.HOUSES:
        q = poly(outline); P = Polygon(q); d = FOOT.distance(P); c = P.representative_point()
        zs = [gm.ground_z(*p) for p in q]; ground = g if g is not None else r2(np.mean(zs)); det = []
        o = dict(id=i, name=f"{NAMES[arch]} {i}", tier=1 if d <= R_T1 else 2, dist=round(d, 1), poly=q, ground_dz=ground, base_z=r2(min(zs + [ground]) - .4), storeys=st, h=eave, z_top=r2(ground + (ridge or eave)), roof=form, roof_mat=rm, arch=arch, seed=zlib.crc32(i.encode()) % 1000)
        part = dict(poly=q, z1=ground + eave, roof={})
        if form in ("gable", "hip") and ridge:
            cc, u, a, b = long_axis(q, 131.0 if arch == "duplex" else None); m = a - (b if form == "hip" else 0); m = max(m, .3)
            o["ridge_h"] = ridge; o["ridge"] = [[r3(v) for v in cc - u * m], [r3(v) for v in cc + u * m]]; part["roof"] = dict(ridge=o["ridge"], z_ridge=ground + ridge, z_eave=ground + eave)
        elif form == "shed":
            low = min(edges(q), key=lambda e: gm.ground_z(*((e[0] + e[1]) / 2)) - .02 * np.hypot(*(e[1] - e[0]))); fall = r2(max(.15, .06 * min(long_axis(q)[2:]) * 2))
            o["low_edge"] = [[r3(v) for v in p] for p in low]; o["roof_fall"] = fall; part["roof"] = dict(low_edge=o["low_edge"], z_low=ground + eave - fall, z_high=ground + eave)
        else: part["roof"] = dict(z=ground + eave - (.45 if arch in ("house1", "house2", "duplex") else .6 if arch in ("apartments", "commercial", "public") else .1))
        for k, (p, n) in enumerate(boilers):
            if k in used or not P.buffer(.5).contains(Point(p)): continue
            used.add(k); face = rot(195)
            if "ridge" in o: v = np.array([-(o["ridge"][1][1] - o["ridge"][0][1]), o["ridge"][1][0] - o["ridge"][0][0]]); v = v / np.hypot(*v); v = v if v @ vec(205) > 0 else -v; face = rot_of(v)
            det.append(dict(kind="solar_boiler", p=p, z=r2(roof_z(part, *p)), rot=face, collectors=n))
        for hid, pv, txt in S.PV_FIELDS:
            if hid == i: x = poly(pv); cc = Polygon(x).centroid; a, b = facing_edge(x, 200); t = np.array(b) - np.array(a); det.append(dict(kind="solar", poly=x, z=r2(roof_z(part, cc.x, cc.y)), face_rot=rot_of((t[1], -t[0])), tilt=12 if "ridge" not in o else None, note=txt)); det[-1] = clean(det[-1])
        o.update(roof_details=det, facade=dict(wall=wall), description=note or ARCHETYPES[arch].split(".")[0] + "."); keep = o["roof_details"]; o = clean(o); o["roof_details"] = keep; out.append(o)
    left = [K.BOILERS[k][:2] for k in range(len(boilers)) if k not in used]
    if left: WARN.append(f"{len(left)} roof collectors not on a house: {left}")
    return out


# ================================================================ lines
def edge_z(p, reach):
    """higher ground on either side of a path: for railings and walls on the edge of a terrace"""
    out = []
    for i, q in enumerate(p):
        a, b = np.array(p[max(i - 1, 0)]), np.array(p[min(i + 1, len(p) - 1)]); u = (b - a) / max(np.hypot(*(b - a)), 1e-6); n = np.array([-u[1], u[0]])
        out.append(max(gm.top_z(*(np.array(q) + n * k * reach)) for k in (-1, -.6, -.3, 0, .3, .6, 1)))
    return [r2(float(np.median(out[max(i - 1, 0):i + 2]))) for i in range(len(out))]


def walls(rows, bridge=()):
    out = []
    for i, kind, h, mat, path, note in rows:
        p = densify([B(c) for c in path])
        if i.startswith("f_bridge"): z = [r2(gm.street_z(*c) + .95) for c in p]                                              # stands on the concrete parapet
        elif i.startswith("w_bridge"): z = [r2(gm.street_z(*c)) for c in p]
        elif i in S.EDGE: e = S.EDGE[i]; z = edge_z(p, e["reach"]); z = [r2(v + (e["top"] - h if "top" in e else e.get("lift", 0))) for v in z]
        else: z = [top(c) for c in p]
        if i == "f_yard_nw": z = [min(v, .2) for v in z]                                                                         # stays on the yard level where it meets the sidewalk
        out.append(clean(dict(id=i, kind=kind, path=p, z=z, h=h, mat=mat, note=note)))
        L = LineString(p)
        if L.intersection(PLOT.buffer(-.15)).length > .3: WARN.append(f"{i}: {L.intersection(PLOT.buffer(-.15)).length:.1f} m inside our plot")
        x = L.intersection(CARRIAGE).length
        if x > .5: WARN.append(f"{i}: {x:.1f} m on a carriageway")
    return out


def nearest_lane(p):
    """nearest point on a lane and the driving direction there"""
    best = None
    for l in LANES.values():
        L = LineString(l["path"]); s = L.project(Point(p)); q = L.interpolate(s); d = q.distance(Point(p))
        if best is None or d < best[0]: a, b = L.interpolate(max(0, s - 1)), L.interpolate(min(L.length, s + 1)); best = (d, np.array([q.x, q.y]), np.array([b.x - a.x, b.y - a.y]) / max(1e-6, math.hypot(b.x - a.x, b.y - a.y)), l["id"])
    return best


def street():
    out = []; far = [LineString([B(p) for p in q]) for q in (F.HS_SW, F.HS_NE, F.HST_OUT, F.HST_IN, F.SE_1, F.NW_1, F.NW_2, F.SE_2, F.NW_IN, F.NW_OUT, F.SE_IN0, F.SE_OUT0, F.SST_OUT, [(262, -160), (240, -146), (215, -150), (186, -185)], F.LOOP)]
    def arm_rot(p):
        d, q, t, _ = nearest_lane(p); L = min(far, key=lambda l: l.distance(Point(p)))
        if L.distance(Point(p)) < d: s = L.project(Point(p)); q = np.array(L.interpolate(s).coords[0]); a, b = np.array(L.interpolate(max(0, s - 1)).coords[0]), np.array(L.interpolate(min(L.length, s + 1)).coords[0]); t = (b - a) / np.hypot(*(b - a))
        n = np.array([-t[1], t[0]]); v = q - np.array(p); return rot_of(n if v @ n > 0 else -n)
    def add(asset, en, **k):
        p = B(en); r = k.pop("rot", 0.0); out.append(clean(dict(asset=asset, p=p, z=k.pop("z", None) if "z" in k else top(p))) | dict(rot=r) | clean(k))
    for e, n, *h in S.LAMPS_DOUBLE: add("lamp_double", (e, n), rot=arm_rot(B((e, n))), h=h[0] if h else 10.5, arm=1.6 if h else 2.2)
    for e, n, *h in S.LAMPS_SINGLE: add("lamp_single", (e, n), rot=arm_rot(B((e, n))), h=h[0] if h else 10.5, arm=2.2)
    for e, n, h in S.LAMPS_POST: add("lamp_post", (e, n), rot=arm_rot(B((e, n))), h=h)
    for e, n, br, h, arm, note in S.SIGNALS: add("traffic_light", (e, n), rot=rot(br), h=h, arm=dict(len=arm[0], rot=rot(arm[1])) if arm else None, note=note)
    for e, n, h in S.LAMPS_DISC: add("lamp_disc", (e, n), rot=arm_rot(B((e, n))), h=h, arm=1.6)
    for e, n, br, h, note in S.PED_SIGNALS: add("ped_signal", (e, n), rot=rot(br), h=h, note=note)
    for e, n, h in S.PED_BUTTONS: add("ped_button", (e, n), h=h)
    for a, e, n, br, h, note in S.SIGNS: add(a, (e, n), rot=rot(br), h=h, **({"text": note} if a == "sign_street_name" else {"note": note}))
    for a, e, n, br, x in S.STREET: add(a, (e, n), rot=rot(br), **x)
    for e, n, l, w, h, br, v in S.GOODS: add("goods_stack", (e, n), rot=rot(br), size=[w, l, h], variant=v)
    for e, n, l, w, br, k in K.GRAVES: add("grave_" + k, (e, n), rot=rot(br), size=[w, l, dict(white=.55, ring=.25, plot=.6, dark=.5)[k]])
    for i, e, n, zt in F.STADIUM_MASTS: p = B((e, n)); add("stadium_mast", (e, n), rot=rot(math.degrees(math.atan2(319 - e, -281 - n))), h=r2(zt - top(p)), id=i)
    for o in out:
        P = Point(o["p"])
        if PLOT.buffer(-.1).contains(P): WARN.append(f"street {o['asset']} {o['p']} inside our plot")
        if CARRIAGE.contains(P) and not o["asset"].startswith(("lamp_double",)): WARN.append(f"street {o['asset']} {[round(c, 1) for c in b2en(*o['p'])]} on a carriageway ({CARRIAGE.boundary.distance(P):.2f} m from its edge)")
    return out


# ================================================================ plants
def plants(solids):
    out, moved, dropped = [], 0, []; tree = STRtree(solids); roads = CARRIAGE.buffer(-.1)
    for (sp, src, taxon, form, tone), txt in K.TREES:
        for row in txt.split(","):
            e, n, h, cd = map(float, row.split()); p = Point(en2b(e, n))
            if PLOT.contains(p): dropped.append((sp, e, n)); continue
            for k in tree.query(p, predicate="within"):
                q = nearest_points(solids[k].buffer(.45).exterior, p)[0]
                if q.distance(p) > max(1.5, cd * .35): p = None; break                                         # a crown that overhangs the roof is moved to the wall, a "tree" in the middle of a roof is not a tree
                p = q; moved += 1
            if p is None: dropped.append((sp, e, n)); continue
            if roads.contains(p): q = nearest_points(roads.exterior if hasattr(roads, "exterior") else unary_union([g.exterior for g in roads.geoms]), p)[0]; p = q if q.distance(p) < 2 else None
            if p is None: dropped.append((sp, e, n)); continue
            if dist(p) > R_MAX + 10: continue
            c = [r3(p.x), r3(p.y)]; out.append(clean(dict(species=sp, p=c, z=top(c), h=h, crown_d=cd, taxon=taxon, form=form, tone=tone, src=src)))
    out.sort(key=lambda t: dist(Point(t["p"]))); return out, moved, dropped


def hedges(paths):
    out = []; bus = [LineString(t["path"]) for t in paths if t["type"] == "bus"]; car = [LineString(t["path"]) for t in paths if t["type"] == "car"]
    for h in K.HEDGES:
        p = densify([B(c) for c in h["path"]]); L = LineString(p)
        if L.intersection(PLOT).length > .3: WARN.append(f"hedge {h['path'][0]}: {L.intersection(PLOT).length:.1f} m inside our plot"); continue
        w = r2(max(.5, min(h["w"], *[2 * (L.distance(q) - 1.42) for q in bus], *[2 * (L.distance(q) - 1.1) for q in car])))        # clear of the driving corridors
        out.append(clean(dict(path=p, z=[top(c) for c in p], w=w, h=h["h"], species=h["species"], note=h["note"])))
    return out


# ================================================================ vehicles and traffic
def catmull(P, step=2.5):
    """smooth path through points: centripetal Catmull-Rom, resampled"""
    P = [np.array(p, float) for p in P]; Q = [P[0]]
    for p in P[1:]:
        if np.hypot(*(p - Q[-1])) > .6: Q.append(p)
    P = [2 * Q[0] - Q[1]] + Q + [2 * Q[-1] - Q[-2]]; o = []
    for a, b, c, d in zip(P, P[1:], P[2:], P[3:]):
        t0 = 0; t1 = t0 + np.hypot(*(b - a)) ** .5; t2 = t1 + np.hypot(*(c - b)) ** .5; t3 = t2 + np.hypot(*(d - c)) ** .5
        for t in np.linspace(t1, t2, max(2, int(np.hypot(*(c - b)) / step) + 1))[:-1]:
            A1, A2, A3 = (t1 - t) / t1 * a + t / t1 * b, (t2 - t) / (t2 - t1) * b + (t - t1) / (t2 - t1) * c, (t3 - t) / (t3 - t2) * c + (t - t2) / (t3 - t2) * d
            B1, B2 = (t2 - t) / t2 * A1 + t / t2 * A2, (t3 - t) / (t3 - t1) * A2 + (t - t1) / (t3 - t1) * A3; o.append((t2 - t) / (t2 - t1) * B1 + (t - t1) / (t2 - t1) * B2)
    return np.array(o + [Q[-1]])


def flow(parts):
    """joins lanes and point lists; overlapping ends are cut where the next part starts"""
    P = []
    for q in parts:
        q = [np.array(p, float) for p in (LANES[q]["path"] if isinstance(q, str) else [en2b(*c) for c in q])]
        if P and len(P) > 1:
            u = q[1] - q[0] if len(q) > 1 else q[0] - P[-1]; u = u / np.hypot(*u)
            while len(P) > 2 and (P[-1] - q[0]) @ u > -2.0 and np.hypot(*(P[-1] - q[0])) < 60: P.pop()
        P += q
    C = catmull(P); w = np.array([1, 2, 3, 2, 1]) / 9; S = C.copy()
    for _ in range(2):
        T = np.pad(S, ((2, 2), (0, 0)), mode="edge"); M = sum(w[k] * T[k:len(T) - 4 + k] for k in range(5)); S[2:-2] = M[2:-2]
    return LineString(S).simplify(.04)


def traffic():
    out = []; stops = [(g, LineString([B(a), B(b)]), k) for g, a, b, k in F.STOP_LINES]
    for i, typ, kmh, share, grp, parts, note in F.TRAFFIC:
        L = flow(parts); P = [[r3(x), r3(y)] for x, y in L.coords]; z = [road_z(p) if in_grid(*p) else None for p in P]; st = []
        for g, s, k in stops:
            m = np.array(s.coords); u = (m[1] - m[0]) / np.hypot(*(m[1] - m[0])); x = L.intersection(LineString([m[0] - u * .4, m[1] + u * .4]))
            for q in getattr(x, "geoms", [] if x.is_empty else [x]): st.append((r2(L.project(q)), g))
        yl = [a for a, g in sorted(st) if g == "YIELD"]; st = [dict(s=a, group=g) for a, g in sorted(st) if g != "YIELD"]
        k = np.array(P); d1 = np.diff(k, axis=0); a = np.unwrap(np.arctan2(d1[:, 1], d1[:, 0])); l = np.hypot(*d1.T); c = np.abs(np.diff(a)) / np.maximum(.5 * (l[1:] + l[:-1]), .5)
        out.append(clean(dict(id=i, type=typ, speed_kmh=kmh, speed_ms=round(kmh / 3.6, 1), share=share, group=grp, stop_at=st, yield_at=yl, min_radius=round(float(1 / max(c.max(), 1e-3)), 1), length=round(L.length, 1), path=P, z=z, note=note)))
    return out


def vehicles(paths):
    parked, road = [], []; L = [LineString(t["path"]) for t in paths]
    for typ, e, n, br, v in K.VEHICLES:
        p = Point(en2b(e, n)); c = [r3(p.x), r3(p.y)]
        if PLOT.contains(p): WARN.append(f"vehicle {typ} {(e, n)} inside our plot, dropped"); continue
        o = dict(p=c, z=top(c), rot=rot(br), type=typ, variant=v, size=SIZES[typ])
        k = min(range(len(L)), key=lambda j: L[j].distance(p)); s = L[k].project(p); a, b = np.array(L[k].interpolate(max(0, s - 1)).coords[0]), np.array(L[k].interpolate(s + 1).coords[0]); u = (b - a) / max(1e-6, np.hypot(*(b - a)))
        d = vec(br); on = L[k].distance(p) < 1.7 and abs(d @ u) > .9
        if on: o["rot"] = rot_of(d if d @ u > 0 else -d); o["on_path"] = paths[k]["id"]; road.append(o)
        else: parked.append(o)
    return parked, road


# ================================================================ far objects
def landmarks():
    out = []; e0, n0, z0 = F.CAM; t = lambda a: math.tan(math.radians(a))
    for i, kind, b0, b1, el0, el1, d, col, note, osm in F.LANDMARKS:
        w = ((b1 - b0 + 180) % 360) - 180; br = (b0 + w / 2) % 360; a = math.radians(br); p = B((e0 + d * math.sin(a), n0 + d * math.cos(a)))
        out.append(clean(dict(id=i, kind=kind, p=p, bearing=round(br, 2), dist=d, w=round(d * math.radians(abs(w)), 1), z_base=round(z0 + d * t(el0), 1), z_top=round(z0 + d * t(el1), 1), h=round(d * (t(el1) - t(el0)), 1), seen=dict(bearing=[b0, b1], elev=[el0, el1]), colour=col, note=note, osm=osm)))
    return out


# ================================================================ checks
def check(o):
    M = json.loads((ROOT / "data/materials.json").read_text()); ids = [b["id"] for b in o["buildings"]]; bad = []
    if len(set(ids)) != len(ids): bad.append("double building ids")
    def mats(v, k=None):
        if isinstance(v, dict):
            for a, b in v.items():
                if a != "colours": yield from mats(b, a)
        elif isinstance(v, list):
            for b in v: yield from mats(b, k)
        elif isinstance(v, str) and k in ("mat", "wall", "glass", "frame", "base", "roof_mat", "wall_sw", "inside"): yield v
    unknown = sorted({m for m in mats([o["buildings"], o["fences"], o["walls"]]) if m not in M and m not in o["mats"]} | {v["mat"] for v in o["mats"].values() if v["mat"] not in M})
    if unknown: bad.append(f"unknown materials {unknown}")
    polys = [(b["id"], Polygon(b["poly"])) for b in o["buildings"]]
    for i, p in polys:
        if not p.is_valid or not p.exterior.is_ccw: bad.append(f"{i}: polygon")
        if p.intersection(PLOT).area > .5: bad.append(f"{i}: {p.intersection(PLOT).area:.1f} m2 inside our plot")
        if p.intersection(CARRIAGE).area > 1: bad.append(f"{i}: on a carriageway {p.intersection(CARRIAGE).area:.1f} m2")
    for k, (i, p) in enumerate(polys):
        for j, q in polys[k + 1:]:
            if p.intersects(q) and p.intersection(q).area > 2: bad.append(f"{i} / {j}: overlap {p.intersection(q).area:.1f} m2")
    for b in o["buildings"]:
        g = [gm.ground_z(*p) for p in b["poly"]]
        if b["tier"] == 1 and "parts" in b and (b["ground_dz"] > max(g) + .8 or b["ground_dz"] < min(g) - .8): bad.append(f"{b['id']}: measured ground {b['ground_dz']}, ground_model {min(g):.1f}..{max(g):.1f}")
    return bad


def dump(o):
    """one object per line"""
    j = lambda v: json.dumps(v, ensure_ascii=False, separators=(",", ":")); s = []
    for k, v in o.items():
        if isinstance(v, list) and v and isinstance(v[0], dict): s.append(j(k) + ":[\n" + ",\n".join(j(x) for x in v) + "]")
        elif isinstance(v, dict) and k in ("mats", "archetypes"): s.append(j(k) + ":{\n" + ",\n".join(j(a) + ":" + j(b) for a, b in v.items()) + "}")
        else: s.append(j(k) + ":" + j(v))
    return "{\n" + ",\n".join(s) + "}\n"


def build():
    bld = sorted(tier1() + tier2(), key=lambda b: b["dist"]); bld = [b for b in bld if b["dist"] <= R_MAX + 20]; cut_overlaps(bld)
    solids = [Polygon(b["poly"]) for b in bld if b.get("arch") not in ("pergola",)]
    trees, moved, dropped = plants(solids); paths = traffic(); parked, road = vehicles(paths)
    o = dict(_doc="Survey of everything that stands up around the building, frame B, metres, z above our plaza. Built by pipeline/site/survey_objects.py; do not edit. Angles: rot = degrees CCW about z, rot 0 = front faces +y; vehicles: front = driving direction. "
             "buildings: poly CCW; ground_dz = ground at the house, h = eaves or parapet above ground_dz, ridge_h likewise; tier 1 = parts, features (wall a->b, building on the left, s = metres from a, left to right seen from outside, z absolute), roof_details, free (objects beside it); tier 2 = arch (see archetypes) + facade.wall + seed for variations. "
             "Materials that are not in data/materials.json are listed in mats as base material + tint. z arrays run parallel to path; null = outside levels.json. ref_images: relative to the scratchpad, for looking only. "
             "spot_heights: measured ground in the neighbours' yards, model_z = ground.json at the time of the build. legend: what every asset, fence kind and species looks like here.",
             schema="status-site-objects/1", frame="B", radius=R_MAX, mats={k: dict(mat=a, tint=t) for k, (a, t) in F.MATS.items()}, archetypes=ARCHETYPES, buildings=bld, fences=walls(S.FENCES), walls=walls(S.WALLS), hedges=hedges(paths), trees=trees, street=street(),
             vehicles_parked=parked, vehicles_on_road=road, traffic_paths=paths, signal_groups=F.SIGNAL_GROUPS, landmarks=landmarks(), skyline=[dict(bearing=a, elev=b) for a, b in F.RIDGE], landmark_camera=dict(p=B(F.CAM[:2]), z=F.CAM[2]),
             spot_heights=[dict(p=B((e, n)), z=z, model_z=top(B((e, n))), surface=t, quality=q) for e, n, z, t, q in S.SPOT_HEIGHTS], legend=F.LEGEND)
    return o, moved, dropped


if __name__ == "__main__":
    o, moved, dropped = build(); bad = check(o); OUT.write_text(dump(o), encoding="utf-8")
    print({k: len(v) for k, v in o.items() if isinstance(v, (list, dict))}, f"{OUT.stat().st_size / 1e6:.2f} MB"); print("trees moved to walls", moved, "| dropped", len(dropped), dropped[:40])
    for w in WARN: print("note ", w)
    for b in bad: print("CHECK", b)
