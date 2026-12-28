"""Neighbour houses -> assets/geo/site_mid.glb and data/instances/site_mid.json, built with the kit of STATUS (../site/build_mid_house.py, build_mid_blocks.py).

Near blocks: real houses with windows, balconies, awnings, things on the roof, garden walls; the detail falls with the distance. Further out: plain blocks with windows on the sides that can be seen.
Nodes: site/<id>/house, site/<id>/proxy (rt: proxy, closed boxes for the rays), site/quarter_<block>/house (rt: self).
"""
from base import *                                                                                          # noqa: F401,F403

import planes                                                                                                # noqa: E402
import build_mid_house as K                                                                                  # noqa: E402
from build_mid_blocks import KINDS                                                                           # noqa: E402
from build_mid_lib import Geo, lin, rgba, save as save_glb, tint                                            # noqa: E402

WALL_T = .2                                                                                                  # thickness of garden walls
LEVELS = (72, 112)                                                                                           # metres from the middle of the house: full detail, flat windows, single faces
STOREY = {"apartments": 3.0, "commercial": 3.6, "public": 3.7, "duplex": 2.9, "house1": 2.9, "house2": 2.9}
WALL = {"apartments": (("stucco_white", .42), ("stucco_cream", .28), ("stucco_beige", .12), ("stone_beige", .10), ("stucco_grey", .08)), "commercial": (("stucco_grey", .3), ("stone_beige", .3), ("stucco_white", .4)), "public": (("stucco_white", .5), ("stone_beige", .5)),
        "house2": (("stucco_white", .5), ("stucco_cream", .35), ("stone_beige", .15)), "duplex": (("stucco_white", .5), ("stucco_cream", .4), ("stucco_beige", .1)), "house1": (("stucco_cream", 1.0),)}
PANELS = (["#dfe0dd", "#d9d2c4", "#e6e4dc"], ["#cfc6b4", "#dcdcd8"], ["#c9cdd0", "#e4e3de"], ["#d8c8b4", "#e8e4da"]); PATTERN = ("wbws", "wbw", "wbwwbw", "wwb")
PLAIN = ("#ddd6c6", "#e4e1da", "#cfc6b5", "#d6d2ca", "#c8bba6")                                              # walls of the blocks further out


def pick(r, table): k, p = zip(*table); return str(r.choice(k, p=np.array(p) / sum(p)))


def record(T, h):
    """what the kit wants to know about a house"""
    H = T.H; r = rng(H.id, "look", h["id"]); kind = h["kind"]; q = np.array(h["poly"].exterior.coords)[:-1]; g = float(min(T.level(q[:, 0], q[:, 1]))) + .06; n = h["storeys"]; flat = kind not in ("house2", "duplex") or r.random() < .45; rect = h["poly"].minimum_rotated_rectangle; hi = n * STOREY[kind] + (.75 if flat else .1)
    b = dict(id=h["id"], poly=[list(p) for p in q], ground_dz=g, base_z=g - .55, storeys=n, h=hi, z_top=g + hi, roof="flat", roof_mat=pick(r, (("roof_membrane", .7), ("roof_bitumen", .1), ("concrete_light", .2))), arch=kind, seed=int(r.integers(1 << 16)), dist=h["d"], facade=dict(wall=pick(r, WALL[kind])), roof_details=[])
    c = np.array(rect.exterior.coords)[:4]; e = sorted((c[1] - c[0], c[2] - c[1]), key=lambda v: -np.hypot(*v)); m = c.mean(0); u = e[0] / np.hypot(*e[0]); long, short = np.hypot(*e[0]), np.hypot(*e[1])
    if not flat: up = .5 * short * .42; b.update(roof="hip" if r.random() < .6 else "gable", roof_mat="roof_tile_red", ridge=[list(m - u * (long - (short * .9 if b["roof"] == "hip" else 0)) / 2 * .98), list(m + u * (long - (short * .9 if b["roof"] == "hip" else 0)) / 2 * .98)], ridge_h=hi + up, z_top=g + hi + up)
    sun = (H.bearing - 180) % 360; s = vec(sun); flats = {"apartments": n * 2, "commercial": 0, "public": 0}.get(kind, 1); I = h["poly"].buffer(-1.7, join_style="mitre")                    # water heaters look south, in rows
    if flat and flats and not I.is_empty:
        a, w = np.array(s), np.array((-s[1], s[0])); P = np.array(I.exterior.coords); u0, u1, v0, v1 = (P @ w).min(), (P @ w).max(), (P @ a).min(), (P @ a).max(); spots = [w * x + a * y for y in np.arange(v0 + .4, v1, 3.1) for x in np.arange(u0 + .5, u1, 1.9)]; spots = [p for p in spots if I.contains(Point(p))]
        for i in sorted(r.permutation(len(spots))[:min(flats, max(1, len(spots) * 2 // 3))]): b["roof_details"].append(dict(kind="solar_boiler", p=[round(float(v), 2) for v in spots[i]], z=g + hi, rot=round(sun - 90, 1), collectors=1))
    k = dict(level=0 if h["d"] < LEVELS[0] else 1 if h["d"] < LEVELS[1] else 2, wear=float(.05 + .4 * r.random() ** 1.5), panels=PANELS[int(r.integers(len(PANELS)))], pattern=PATTERN[int(r.integers(len(PATTERN)))])
    if kind == "apartments" and r.random() < .3 and h["front"] and h["d"] < 100: k["shops"] = dict(side=.4, d=1.8)
    return b, k


def garden_walls(T):
    """low walls of the near gardens: along the street with a gate and a drive, lower ones towards the neighbours -> [(yard, polygon, middle, angle, length, height, colour)]"""
    out = []
    if not T.walls: return out
    for y in T.yards:
        if not y.get("near") or y.get("house") is None or y["house"].is_empty or y["kind"] in ("commercial", "public"): continue
        r = rng(T.H.id, "wall", y["id"]); x0, y0, x1, y1 = y["poly"].bounds; tone = int(r.integers(5)); h = float(r.uniform(.75, 1.25)); front = y["side"] if y["block"] is not T.own else None; e = .12
        for k, (a, b) in {"S": ((x0, y0 + e), (x1, y0 + e)), "N": ((x1, y1 - e), (x0, y1 - e)), "W": ((x0 + e, y1), (x0 + e, y0)), "E": ((x1 - e, y0), (x1 - e, y1))}.items():
            L = math.dist(a, b); d = ((b[0] - a[0]) / L, (b[1] - a[1]) / L); holes = []; p = 0.0; street = min((abs((a[1] if s.axis == "x" else a[0]) - s.c) - s.half for s in T.streets if (s.axis == "x") == (k in "SN")), default=99) < 6
            if not street and k in "SW" or not street and r.random() < .25: continue                         # one wall between two plots is enough
            if k == front or (street and front is None): m = L * float(r.uniform(.12, .3)); holes = [(m, m + 3.4), (L * .62, L * .62 + 1.2)]
            for u, v in holes + [(L, L)]:
                if u - p > .4:
                    g = LineString([(a[0] + d[0] * p, a[1] + d[1] * p), (a[0] + d[0] * u, a[1] + d[1] * u)]).buffer(WALL_T / 2, cap_style="flat")
                    if not g.intersects(T.air) and not y["house"].intersects(g): m = (p + u) / 2; out.append((y["id"], g, (a[0] + d[0] * m, a[1] + d[1] * m), ang(d), u - p, h if street else h * .8, tone))
                p = v
    return out


def solids(T):
    """houses and garden walls as (polygon, height), for everything that stands or walks between them"""
    return [(h["poly"], b["z_top"] - b["ground_dz"]) for h in T.houses for b in [record(T, h)[0]]] + [(q[1], q[5] + .06) for q in garden_walls(T)]


def quarter(T):
    """blocks beyond the detailed zone: one body per house, windows on the sides that look here, a stair house on the roof"""
    out = {}
    for i, b in enumerate(T.boxes):
        r = rng(T.H.id, "box", i); x0, y0, x1, y1 = b["poly"].bounds; ring = b.get("ring") or ((x0, y0), (x1, y0), (x1, y1), (x0, y1)); g = float(T.level(x0, y0)) + .02; h = b["n"] * 3.0 + .7; d = math.dist(((x0 + x1) / 2, (y0 + y1) / 2), T.c); G = out.setdefault((int(math.floor((x0 - T.c[0]) / 70)), int(math.floor((y0 - T.c[1]) / 70))), Geo()); c = lin(PLAIN[b["tone"]]) * (1 - .16 * r.random()); w = np.array([[*c * .8, .7], [*c * .8, .7], [*c, .95], [*c, .95]]); glass = rgba([1, 1, 1], .9)
        for a, e in zip(ring, (*ring[1:], ring[0])):
            G.quad("mid_wall", (*a, g - .3), (*e, g - .3), (*e, g + h), (*a, g + h), w); L = math.dist(a, e); u = ((e[0] - a[0]) / L, (e[1] - a[1]) / L); n = (u[1], -u[0]); m = ((a[0] + e[0]) / 2, (a[1] + e[1]) / 2)
            if (T.c[0] - m[0]) * n[0] + (T.c[1] - m[1]) * n[1] < 0: continue
            k = max(2, int(L / (3.6 if d < 260 else 5.4))); at = lambda t, z: (a[0] + u[0] * t + n[0] * .06, a[1] + u[1] * t + n[1] * .06, z)
            for f in range(b["n"]):
                for j in range(k):
                    if r.random() < .1: continue
                    t, v = L * (j + .5) / k, .75 if d < 260 else 1.15; z = g + f * 3.0 + .95; G.quad("window_lit" if r.random() < .16 else "window_dark", at(t - v, z), at(t + v, z), at(t + v, z + 1.3), at(t - v, z + 1.3), glass)
        roof = rgba(lin(("#d9d5ca", "#c9c4b8", "#e2dfd6")[int(r.integers(3))]) * .9)
        if len(ring) > 4 or b.get("ring"): G.face("mid_wall", b["poly"], g + h, roof)
        else: G.quad("mid_wall", (x0, y0, g + h), (x1, y0, g + h), (x1, y1, g + h), (x0, y1, g + h), roof)
        if d < 330 and not b.get("ring"): s = ((x0 + x1) / 2 + float(r.uniform(-2, 2)), (y0 + y1) / 2 + float(r.uniform(-1, 1))); G.box((*s, g + h), (3.2, 2.6, 2.2), "mid_wall", rgba(c))
    return [(f"site/quarter_{i + 9}_{j + 9}/house", {"rt": "self"}, G) for (i, j), G in sorted(out.items())]


def build(T):
    """writes both files"""
    other(); K.HOME = np.array(T.c); K.gm.top_z = lambda x, y: T.level(x, y); nodes, inst = [], {}; made = [(h, *record(T, h)) for h in T.houses]; K.House.solid_list = [(b["id"], Polygon(b["poly"]), b["z_top"]) for _, b, _ in made] + [("own", T.H.all, T.H.top)]
    for h, b, k in made:
        f = SIDES.get(h["front"]) or SIDES["S"]; K.bearing2b = lambda v, f=f: (f[0] * math.cos(math.radians(62 - v)) - f[1] * math.sin(math.radians(62 - v)), f[0] * math.sin(math.radians(62 - v)) + f[1] * math.cos(math.radians(62 - v)))       # the kit calls the street side "62"
        s = K.House(b, k); s.prepare(); KINDS[b["arch"]](s); s.solar()
        if s.level: s.geo.plain(); s.px.plain()
        for a, i in s.inst: inst.setdefault(a, []).append(i)
        nodes += [(f"site/{h['id']}/house", {}, s.geo), (f"site/{h['id']}/proxy", {"rt": "proxy"}, s.px)]
    W = {}
    for y, g, at, a, L, h, tone in garden_walls(T):
        G, X = W.setdefault(y, (Geo(), Geo())); c = rgba(tint(PLAIN[tone], "mid_render") * .96); z = float(T.level(*at)); G.box((*at, z - .3), (L, WALL_T, h + .3), "mid_render", c, a, "xXyY"); G.box((*at, z + h), (L + .04, WALL_T + .08, .06), "mid_concrete", rgba(tint("#d9d4c8", "mid_concrete")), a, "xXyYZ"); X.box((*at, z - .3), (L, WALL_T, h + .36), "mid_render", c, a, "xXyYZ")
    nodes += [q for y, (G, X) in W.items() for q in ((f"site/{y}/walls", {}, G), (f"site/{y}/walls_proxy", {"rt": "proxy"}, X))]
    f = ROOT / "assets/geo/site_mid.glb"; f.parent.mkdir(parents=True, exist_ok=True); part = f.with_name(".site_mid.new.glb"); st = save_glb(part, nodes + quarter(T)); planes.apart(str(part)); part.replace(f)                       # two materials in one plane would flicker: the kit has a few such places
    items = [item(a, *i[0:2], i[2], i[3], i[4], i[5]) for a in sorted(inst) for i in inst[a]]; write_list("site_mid", "Water heaters, air conditioners and railings of the neighbours.", items); return dict(file="site_mid", houses=len(made), blocks=len(T.boxes), triangles=st["tris"], mb=st["mb"], things=len(items))
