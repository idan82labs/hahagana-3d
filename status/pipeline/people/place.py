"""Places the figures: data/instances/people.json (list for src/world/people.js) and data/people.json (catalogue of the figures).

    python3 place.py            writes both files and prints a table; ends with an error when somebody would stand in the way
    python3 place.py --check    only checks the list that is there

About 60 people, sparsely, where the architect's pictures show them. Outdoors, in the lobby, the shops, on the roof and the balconies by hand (WISHES): a place that
is taken meanwhile moves by up to .9 m to the next free one. In the offices the seats are searched: only the layout an office opens with, desk edge under the hands,
at most every third seat, near the facade. Whoever sits takes place and heading of an existing chair. Everything is read from the data files, so after a change of
the furniture the script is run again. Same input, same output.

Item: { id, p, z, rot, v, t, zone, level, office, layout } (see src/world/people.js). rot: degrees counter-clockwise, at 0 a figure looks along +y.
"""
import hashlib, json, math, struct, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]; DATA = ROOT / "data"; OUT = DATA / "instances/people.json"; CAT = DATA / "people.json"
J = lambda p: json.loads((DATA / p).read_text()); name = lambda i: i["id"].split("/")[-1].replace(".glb", ""); rad = math.radians
BODY, FREE_WAY, FROM_THINGS, FROM_CAMERA, FROM_TRAFFIC, REACH = .28, .90, .60, 3.0, 1.3, .9 # m: half width of a standing person; way that stays beside it; distance outdoors to furniture, plants, doors; cameras of data/shots.json; vehicle paths; how far a wish may move
WALK = {"L07": "L06", "L08": "L06", "L09": "L06", "L10": "L06"} # storeys that share a plan

# ================================================================ who stands where (heading: direction of the look, degrees from +x)
# zone, level, office, group of (figure, x, y, heading, variant, tier); a group moves together. Variant 0 is the blue one in every cloth: only a few wear it. post: stands behind a counter, no way leads past it
WISHES = [
    ("site", None, [("couple_w", -7.25, -12.55, 46, 2, 0), ("couple_m", -6.84, -12.93, 46, 6, 0)]), # on the island, about to cross: foreground of "the entrance", from behind
    ("site", None, [("man_phone", -.95, 1.35, 226, 1, 0)]), # at the glass corner
    ("site", None, [("man_walk", 3.10, -2.45, 178, 6, 0)]), # past the cafe
    ("site", None, [("woman_walk", 9.40, -10.35, 176, 1, 0)]), # pavement of Bar-Yehuda
    ("site", None, [("woman_old", -3.05, -7.65, 228, 7, 0)]), # waits at the kerb of the crossing
    ("site", None, [("man_talk", 16.20, -1.95, 4, 4, 0), ("woman_talk", 17.40, -1.78, 192, 5, 0)]), # talking in front of the shops
    ("site", None, [("woman_dress", 29.70, -1.90, 78, 5, 0)]), ("site", None, [("man_walk", 41.50, -2.75, 3, 4, 0)]), ("site", None, [("woman_walk", 52.60, -2.20, 181, 3, 0)]), # along the shops
    ("site", None, [("woman_scarf", -2.90, 18.70, 292, 1, 0)]), # waits near the lobby
    ("site", None, [("scrubs_m", 59.10, -48.80, -8, 0, 0), ("scrubs_f", 59.22, -49.50, -8, 0, 0)]), # far pavement, as in the dusk picture
    ("site", None, [("man_phone", 29.10, -51.75, 78, 4, 0)]), ("site", None, [("woman_old", 36.60, -51.20, 128, 3, 0)]), # bus stop
    ("site", None, [("barista", -1.75, 3.05, 229, 4, 0)]), # serves the terrace
    ("ground", "L00", [("reception", 7.47, 24.10, 180, 2, 0, "post")]), ("ground", "L00", [("man_talk", 5.68, 24.30, -6, 3, 0)]), # at the desk of the lobby
    ("ground", "L00", [("woman_walk", 3.70, 21.10, 12, 4, 0)]), ("ground", "L00", [("couple_w", 13.60, 29.05, 198, 5, 0)]), # comes in from the revolving door; on the way out of the lift lobby
    ("ground", "L00", [("woman_dress", 11.95, 5.30, 88, 3, 0)]), ("ground", "L00", [("man_stand", 27.60, 8.95, 268, 4, 0)]), # at the counter of the cafe; in the gallery
    ("roof", "L11", [("guest_m", 52.10, 4.10, 28, 0, 0), ("guest_w", 53.12, 4.62, 212, 1, 0)]), ("roof", "L11", [("man_talk", 57.30, 5.55, 100, 5, 0), ("woman_talk", 57.12, 6.78, 282, 7, 0)]),
    ("balcony", "L04", [("rail_m", 21.10, .61, 270, 1, 0)]), ("balcony", "L07", [("woman_talk", 18.70, .72, 262, 3, 0)]), ("balcony", "L01", [("man_phone", 36.20, .42, 256, 6, 0)]),
]
# whoever sits outside the offices: zone, level, (figure, point near the chair, variant)
SEATED = [("site", None, "man_cafe_cup", (-4.38, 1.23), 0), ("site", None, "woman_cafe_talk", (-2.90, 1.02), 7), ("site", None, "woman_cafe_talk", (69.245, -4.238), 4), ("site", None, "man_cafe_cup", (68.413, -3.615), 3),
          ("ground", "L00", "man_laptop", (5.93, 1.79), 3)]
# offices: storey -> groups; two at one desk: the first on its chair, the second as a visitor
OFFICES = {"L01": [("meet_w", "meet_m")], "L02": [("desk_type_m",), ("desk_phone",)], "L03": [("desk_lean", "meet_w"), ("desk_type_w",)], "L04": [("desk_type_m",), ("desk_lean",), ("desk_phone",)], "L05": [("desk_type_w",), ("desk_type_m",)],
           "L06": [("desk_type_w",), ("desk_phone",), ("desk_lean",)], "L07": [("desk_type_m",), ("desk_type_w",), ("desk_phone",)], "L08": [("desk_type_m",), ("desk_lean",)], "L09": [("desk_type_w",), ("desk_phone",), ("desk_type_m",)], "L10": [("desk_type_w",), ("desk_lean",)]}
FIRST = {"desk_type_m": 3, "desk_type_w": 1, "desk_phone": 6, "desk_lean": 4, "meet_w": 2, "meet_m": 4} # colours of the first of each figure, every further one three on
# seat -> chairs with that height, desk edge in front of the middle of the seat (m), greatest angle between chair and desk, screen in front of it, tables with room for the knees
WORK, MEET, CAFE = ("desk_bench", "desk_exec"), ("desk_bench", "table_meeting", "table_meeting_s", "table_round_150", "table_round_120"), ("cafe_table_wood", "cafe_table_sq")
FIT = {"desk_type_w": (("chair_task",), .135, .215, 6, True, WORK), "desk_type_m": (("chair_task",), .135, .215, 6, True, WORK), "desk_phone": (("chair_task",), .135, .225, 10, False, WORK), "desk_lean": (("chair_task",), .135, .30, 12, False, WORK),
       "meet_m": (("chair_visitor", "chair_meeting"), .135, .30, 12, False, MEET), "meet_w": (("chair_visitor", "chair_meeting"), .135, .30, 12, False, MEET), "man_cafe_cup": (("cafe_chair",), .10, .46, 35, False, CAFE), "woman_cafe_talk": (("cafe_chair",), .10, .40, 20, False, CAFE), "man_laptop": (("cafe_chair",), .10, .40, 12, False, CAFE)}
SEATS = {"chair_task": .47, "chair_meeting": .46, "chair_visitor": .47, "cafe_chair": .45} # measured on the models, middle of the seat under load
TABLES = ("desk", "table"); NO_TABLE = ("coffee", "side", "low", "lamp", "tray", "clutter", "divider", "changing")
POLES = ("parasol", "umbrella", "lamp", "tree", "signal", "sign", "mast", "pole", "palm", "olive_a", "olive_b", "ficus_a", "ficus_b", "cypress", "jacaranda", "washingtonia", "carob", "pine", "bollard", "lantern", "spot", "uplight") # only the foot is in the way


# ================================================================ geometry
def turn(x, y, deg): c, s = math.cos(rad(deg)), math.sin(rad(deg)); return x * c - y * s, x * s + y * c
def local(o, deg, p): return turn(p[0] - o[0], p[1] - o[1], -deg)


class Thing:
    """footprint: turned box (hx > 0) or circle (hx = 0)"""
    def __init__(s, what, x, y, rot=0, hx=0, hy=0, r=0): s.what, s.x, s.y, s.rot, s.hx, s.hy, s.r = what, x, y, rot, hx, hy, r; s.reach = math.hypot(hx, hy) + r
    def dist(s, p):
        """distance to the outline, negative inside"""
        x, y = local((s.x, s.y), s.rot, p); dx, dy = abs(x) - s.hx, abs(y) - s.hy
        return (math.hypot(max(dx, 0), max(dy, 0)) + min(max(dx, dy), 0) if s.hx else math.hypot(x, y)) - s.r
    def ray(s, p, d):
        """way along the unit vector d until it is touched"""
        t = 0.0
        while t < 4:
            q = s.dist((p[0] + d[0] * t, p[1] + d[1] * t))
            if q < .01: return t
            t += q
        return 9.0


def wall(what, a, b, t): return Thing(what, (a[0] + b[0]) / 2, (a[1] + b[1]) / 2, math.degrees(math.atan2(b[1] - a[1], b[0] - a[0])), math.dist(a, b) / 2 + 1e-6, max(t, .02) / 2)
def ring(what, poly): return [wall(what, a, b, .02) for a, b in zip(poly, poly[1:] + poly[:1])]
def within(poly, p):
    c = False
    for (x0, y0), (x1, y1) in zip(poly, poly[1:] + poly[:1]):
        if (y0 > p[1]) != (y1 > p[1]) and p[0] < (x1 - x0) * (p[1] - y0) / (y1 - y0) + x0: c = not c
    return c


_box = {}
def box(path):
    """size and lowest point of a model from the head of its file"""
    if path not in _box:
        b = (ROOT / path).read_bytes()[:1 << 21]; g = json.loads(b[20:20 + struct.unpack("<I", b[12:16])[0]]); lo, hi = [9e9] * 3, [-9e9] * 3
        for m in g["meshes"][:1]:
            for q in m["primitives"]: a = g["accessors"][q["attributes"]["POSITION"]]; n = {5126: 1, 5122: 32767, 5120: 127}[a["componentType"]] if a.get("normalized") else 1; lo = [min(u, v / n) for u, v in zip(lo, a["min"])]; hi = [max(u, v / n) for u, v in zip(hi, a["max"])]
        s = next((n.get("scale", [1, 1, 1]) for n in g["nodes"] if n.get("mesh") == 0), [1, 1, 1]); _box[path] = [(hi[0] - lo[0]) * s[0], (hi[2] - lo[2]) * s[2], hi[1] * s[1]]
    return _box[path]


FURN, STREET = J("furniture.json"), J("street.json")
def thing(i, floor=0.0):
    """what a list item puts in the way of somebody who stands on `floor`; None: nothing (rugs, lamps at the ceiling, pictures)"""
    n = name(i); size = (FURN.get(n) or STREET.get(n) or {}).get("size") or (box(i["id"]) if "/" in i["id"] and (ROOT / i["id"]).exists() else None); s = i.get("s", 1) or 1; z = (i.get("z") or 0) - floor
    if not size: return None
    h = size[2] * s; w = i.get("wd") or [None, None]; hx, hy = (w[0] or size[0] * s) / 2, (w[1] or size[1] * s) / 2; x, y = i["p"]; plant = "/plants/" in i["id"]
    if z > 1.9 or z + h < .10 or (h < .06 and z < .3): return None
    if any(k in n for k in POLES) and not any(k in n for k in ("table", "chair", "planter", "pot", "trough")): return Thing(n, x, y, r=min(.30, max(hx, hy)))
    return Thing(n, x, y, r=min(hx, hy) * .8) if plant else Thing(n, x, y, i.get("rot", 0), hx, hy)


# ================================================================ storeys
class Storey:
    def __init__(s, level):
        s.level = level; s.solid, s.things, s.doors, s.chairs, s.tables = [], [], [], [], []; pl = J(f"plan/{WALK.get(level, level) or 'L00'}.json"); s.plan = pl; s.ffl = next((q["ffl"] for q in J("levels.json")["levels"] if q["id"] == level), 0.0)
        s.solid += [wall(q["id"], q["a"], q["b"], q["t"]) for q in pl["walls"]] + [wall(q["id"], q["a"], q["b"], .25) for q in pl.get("facade", [])]
        for q in pl.get("solids", []): s.solid += ring(q["id"], q["poly"]) if "poly" in q else [Thing(q["id"], *q["c"], r=q["r"])]
        for q in pl.get("doors", []) + [d for f in pl.get("facade", []) for d in f.get("doors", [])]: s.doors.append((q["c"], q.get("w", .9)))
        if level: s.lists([f"bld_{level}"])
        else:
            s.lists(["plaza_furniture", "plaza_plants", "plaza_trees", "plaza_lights", "site_street", "site_trees", "site_yard", "site_parked", "site_scrub"]); g = J("site/ground.json"); s.traffic = [[p[:2] for p in q["pts"]] for q in J("site/traffic.json")["paths"]]
            for q in g["walls"]: s.solid += [wall(q["id"], a, b, q.get("w", .2)) for a, b in zip(q["path"], q["path"][1:])]
            s.stairs = [[*q["foot"], *q["top"][::-1]] for q in g["stairs"]]
    def lists(s, names):
        for n in names:
            f = DATA / f"instances/{n}.json"
            for i in json.loads(f.read_text())["items"] if f.exists() else []:
                if isinstance(i, dict) and "id" in i: s.put(i)
    def put(s, i):
        n = name(i)
        if n in SEATS: s.chairs.append(i)
        if any(k in n for k in TABLES) and not any(k in n for k in NO_TABLE) and n in {**FURN, **STREET}: s.tables.append(i)
        t = thing(i)  if s.level else thing(i, ground(*i["p"]) if abs(i["p"][0]) < 90 and abs(i["p"][1]) < 90 else (i.get("z") or 0))
        if t and n not in ("elevator_call",): s.things.append(t)

    # -------------------------------------------------------- rules
    def stand(s, p, post=False):
        """reason why nobody can stand at p, or None"""
        near = [t for t in s.solid + s.things if math.hypot(t.x - p[0], t.y - p[1]) < t.reach + 2.4]
        for t in near:
            d = t.dist(p)
            if d < (.17 if post else BODY + (.0 if "rail" in t.what else .06)): return f"touches {t.what} ({d:.2f})"
            if not s.level and t in s.things and d < FROM_THINGS + .10: return f"too near to {t.what} ({d:.2f})"
        for c, w in s.doors:
            if math.dist(c, p) < w / 2 + FROM_THINGS: return f"in a door ({math.dist(c, p):.2f})"
        if post: return None
        ways = [min([9.0] + [t.ray(p, (math.cos(rad(a)), math.sin(rad(a)))) for t in near]) - BODY for a in range(0, 360, 15)]
        for k in range(12):
            if max(ways[k], ways[k + 12]) < FREE_WAY: return f"narrow way ({ways[k]:.2f} and {ways[k + 12]:.2f} m, direction {k * 15})"
        if not s.level:
            q = surface(*p); m = min(seg(p, a, b) for l in s.traffic for a, b in zip(l, l[1:]))
            if not q or q.get("group") not in ("sidewalk", "island") and not q["kind"].startswith(("paver", "stone", "concrete_light")): return f"stands on {q and q['kind']}"
            if m < FROM_TRAFFIC: return f"in the traffic ({m:.2f})"
            if any(within(q, p) for q in s.stairs): return "on the stairs"
            e = [surface(p[0] + .35 * math.cos(rad(a)), p[1] + .35 * math.sin(rad(a))) for a in range(0, 360, 45)]
            if any(not q or q["kind"].startswith("asphalt") and q.get("group") not in ("sidewalk", "island") for q in e): return "over the kerb"
        return None

    def room(s, p): return next((r["id"] for r in s.plan.get("rooms", []) if within(r["poly"], p)), None) if s.level else None

    def edge(s, c):
        """table in front of a chair: (way from the middle of the seat to its edge, angle, table)"""
        best = None; f = turn(0, 1, c.get("rot", 0))
        for t in s.tables:
            if math.dist(t["p"], c["p"]) > 2.6: continue
            z = (FURN.get(name(t)) or STREET.get(name(t)))["size"]; w = t.get("wd") or [None, None]; k = t.get("s", 1) or 1; o = Thing("", *t["p"], r=z[0] / 2 * k) if "round" in name(t) else Thing("", *t["p"], t.get("rot", 0), (w[0] or z[0] * k) / 2, (w[1] or z[1] * k) / 2); d = o.dist(c["p"])
            if d < -.05: continue
            r = o.ray(c["p"], f) if d > .01 else 0.0; a = 0 if "round" in name(t) else (t.get("rot", 0) - c.get("rot", 0) + 45) % 90 - 45
            if r < 1.0 and (best is None or r < best[0]): best = (r, a, t)
        return best


def seg(p, a, b): ux, uy = b[0] - a[0], b[1] - a[1]; t = max(0, min(1, ((p[0] - a[0]) * ux + (p[1] - a[1]) * uy) / max(ux * ux + uy * uy, 1e-9))); return math.hypot(a[0] + ux * t - p[0], a[1] + uy * t - p[1])
def _ground():
    sys.path.insert(0, str(ROOT / "pipeline/site")); sys.dont_write_bytecode = True; import ground_model; return ground_model
G = _ground(); ground = lambda x, y: float(G.top_z(x, y)); surface = lambda x, y: G.surface_at(x, y)

_st = {}
def storey(level):
    if level not in _st: _st[level] = Storey(level)
    return _st[level]


SHOTS = [(k, v["eye"]) for k, v in J("shots.json").items() if isinstance(v, dict) and "eye" in v]
def camera(level, p, z=None):
    """a named camera within 3 m of the figure"""
    h = (storey(level).ffl if level else z if z is not None else ground(*p)) + 1.2; return next((k for k, e in SHOTS if math.dist(e, (*p, h)) < FROM_CAMERA), None)


# ================================================================ standing
FIGS = {}
def figure(n):
    """size of a finished figure"""
    if n not in FIGS: f = ROOT / f"assets/people/{n}.glb"; FIGS[n] = [round(v, 3) for v in box(f"assets/people/{n}.glb")] if f.exists() else None
    return FIGS[n]


def item(fig, zone, level, p, rot, v, t, z=0.0, office=None, layout=None):
    o = {"id": f"assets/people/{fig}.glb", "p": [round(p[0], 3), round(p[1], 3)], "z": round(z, 3), "rot": round((rot + 180) % 360 - 180, 1), "v": v, "t": t, "zone": zone}
    for k, x in (("level", level), ("office", office), ("layout", layout)):
        if x: o[k] = x
    return o


def standing(log):
    out = []
    for zone, level, group in WISHES:
        s = storey(level); best = None; mid = [sum(g[k] for g in group) / len(group) for k in (1, 2)]
        for r in [0] + [REACH * k / 12 for k in range(1, 13)]:
            for a in ((0, 180) if zone == "balcony" else range(0, 360, 15)) if r else (0,): # at a railing only along it
                dx, dy = r * math.cos(rad(a)), r * math.sin(rad(a)); why = None
                for g in group:
                    p = (g[1] + dx, g[2] + dy); why = why or ("another room" if s.room(p) != s.room(g[1:3]) else None) or s.stand(p, len(g) > 6 and g[6] == "post") or (lambda c: f"camera {c}" if c else None)(camera(level, p)) or next((f"beside {name(o)}" for o in out if o.get("level") == level and math.dist(o["p"], p) < .9), None)
                if not r: first = why
                if not why: best = (dx, dy); break
            if best: break
        if not best: log.append(f"LEFT OUT {[g[0] for g in group]}: {first}"); continue
        if best != (0.0, 0.0): log.append(f"moved {[g[0] for g in group]} by {math.hypot(*best):.2f} m: {first}")
        for g in group: p = (g[1] + best[0], g[2] + best[1]); out.append(item(g[0], zone, level, p, g[3] - 90, g[4], g[5], ground(*p) if not level else 0.0))
    return out


# ================================================================ seated
def sit(fig, s, c):
    """reason why this figure does not fit on the chair, or None"""
    kinds, lo, hi, ang, _, tables = FIT[fig]
    if name(c) not in kinds: return "wrong chair"
    e = s.edge(c); return "no table" if not e else f"at {name(e[2])}" if name(e[2]) not in tables else f"edge at {e[0]:.2f}" if not lo <= round(e[0], 3) <= hi else f"angle {e[1]:.0f}" if abs(e[1]) > ang else None


def terraces(log):
    out = []
    for zone, level, fig, near, v in SEATED:
        s = storey(level); c = min(s.chairs, key=lambda c: math.dist(c["p"], near)); why = "no chair there" if math.dist(c["p"], near) > .6 else sit(fig, s, c)
        if why: log.append(f"LEFT OUT {fig} at {near}: {why}"); continue
        out.append(item(fig, zone, level, c["p"], c.get("rot", 0), v, 0, c.get("z", 0.0)))
    return out


def rooms(level):
    """offices of a storey with the layout they open with: chairs, tables, walls"""
    L = J(f"layouts/{WALK.get(level, level)}.json"); key = {k.split("-", 1)[1].lstrip("0"): k for k in L if "-" in k}; out = []
    for o in J("offices.json"):
        if o["level"] != level or o["index"] <= 0: continue
        lay = o.get("layout_default") or "plan"; q = L.get(key.get(o["id"].split("-", 1)[1].lstrip("0")), {}).get(lay)
        if not q: continue
        s = Storey.__new__(Storey); s.level = level; s.solid = [wall(w["id"], w["a"], w["b"], w.get("t", .1)) for w in q.get("walls", [])] + storey(level).solid; s.things, s.chairs, s.tables, s.doors = [], [], [], [(d["c"], d.get("w", .9)) for d in q.get("doors", [])]; s.items = q.get("items", []) + q.get("extras", [])
        for i in s.items: s.put(i)
        out.append((o, lay, s))
    return out


def facade(level, p):
    """distance to the facade and the side it is on"""
    return min(((seg(p, f["a"], f["b"]), f["side"]) for f in storey(level).plan.get("facade", []) if f["kind"] != "punched"), default=(9.0, "")) # behind the small windows of the north side nobody is seen


def screen(s, c):
    """a screen straight in front of the chair"""
    for i in s.items:
        if "monitor" in i["id"] or i["id"] == "laptop":
            x, y = local(c["p"], c.get("rot", 0), i["p"])
            if abs(x) < .14 and .40 < y < .95: return True
    return False


def offices(log):
    out, used = [], {}; count = {}; noise = lambda *a: int(hashlib.sha1("|".join(map(str, a)).encode()).hexdigest()[:6], 16) / 0xffffff
    for level, groups in OFFICES.items():
        R = rooms(level); taken = set()
        for group in groups:
            best = None
            for o, lay, s in R:
                if o["id"] in taken or len(group) + 0 > len(s.chairs) // 3: continue
                eyes = [v["eye"] for v in o.get("views", [])]
                for c in s.chairs:
                    if sit(group[0], s, c) or FIT[group[0]][4] and not screen(s, c): continue
                    seats = [c]; table = s.edge(c)[2]
                    if len(group) > 1: # the visitor across the same desk
                        q = [d for d in s.chairs if d is not c and not sit(group[1], s, d) and s.edge(d)[2] is table and math.dist(d["p"], c["p"]) > 1.0]
                        if not q: continue
                        seats.append(min(q, key=lambda d: noise(level, *d["p"])))
                    d, side = facade(level, c["p"])
                    if d > (4.6 if level == "L01" else 3.6) or any(w.dist(q["p"]) < .30 for w in s.solid for q in seats if abs(w.x - q["p"][0]) + abs(w.y - q["p"][1]) < w.reach * 2 + 1): continue
                    if any(camera(level, q["p"]) for q in seats) or any(math.dist(e[:2], q["p"]) < 2.2 for e in eyes for q in seats): continue
                    if any(math.dist(i["p"], q["p"]) < 8 for i in out if i["level"] == level for q in seats): continue
                    above = sum(max(0, 9 - math.dist(i["p"], c["p"])) * .4 / k for i in out for k in [abs(int(i["level"][1:]) - int(level[1:]))] if 0 < k < 5); note = d * .7 + {"SW": 0, "SE": .8, "NW": .5}.get(side, 1.8) + above + (1 if len(group) > 1 else 0) * 0 + 2.6 * noise(o["id"], *c["p"]) + 1.2 * used.get(side, 0) * .25
                    if best is None or note < best[0]: best = (note, o, lay, s, seats, side)
            if not best: log.append(f"LEFT OUT {group} on {level}: no seat"); continue
            _, o, lay, s, seats, side = best; taken.add(o["id"]); used[side] = used.get(side, 0) + 1
            for fig, c in zip(group, seats): v = count.get(fig, 0); count[fig] = v + 1; out.append(item(fig, "office", level, c["p"], c.get("rot", 0), (v * 3 + FIRST[fig]) % 8, 1, c.get("z", 0.0) or 0.0, o["id"], lay))
    return out


# ================================================================ files
def catalogue():
    from figures import FIGS as F
    out = {k: {"glb": f"assets/people/{k}.glb", "size": figure(k), "pose": f["pose"], **({"seat_h": f["seat"]} if f.get("seat") else {}), "tags": f["tags"]} for k, f in F.items() if figure(k)}
    CAT.write_text("{\n" + ",\n".join(f" {json.dumps(k)}: {json.dumps(v)}" for k, v in out.items()) + "\n}\n"); return out


def check(items):
    """the rules once more on the finished list"""
    bad = []; R = {}
    for i in items:
        n, lv = name(i), i.get("level"); s = storey(lv)
        if i.get("office"): R.setdefault(lv, {o["id"]: (o, l, s) for o, l, s in rooms(lv)}); _, lay, s = R[lv][i["office"]]; bad += [f"{n} {i['office']}: layout {i['layout']}"] if lay != i["layout"] else []
        if n in FIT:
            c = min(s.chairs, key=lambda c: math.dist(c["p"], i["p"])); why = sit(n, s, c) or (f"{math.dist(c['p'], i['p']):.2f} m from its chair" if math.dist(c["p"], i["p"]) > .005 or abs((c.get("rot", 0) - i["rot"] + 180) % 360 - 180) > .1 else None)
        else: why = s.stand(i["p"], n == "reception")
        why = why or (lambda c: f"camera {c}" if c else None)(camera(lv, i["p"], i["z"]))
        if why: bad.append(f"{n} {i.get('office') or lv or 'site'} {i['p']}: {why}")
        for k in items:
            if k is not i and k["id"] == i["id"] and (k["v"] == i["v"] and len([q for q in items if q["id"] == i["id"]]) <= 8 or k.get("level") == lv and math.dist(k["p"], i["p"]) < 15): bad.append(f"{n} twice: {i['p']} {k['p']}")
    return sorted(set(bad))


if __name__ == "__main__":
    if "--check" in sys.argv: L = json.loads(OUT.read_text())["items"]; bad = check(L); print(len(L), "people,", len(bad), "faults"); print("\n".join(bad)); sys.exit(bool(bad))
    log = []; L = standing(log) + terraces(log) + offices(log); order = ["site", "ground", "roof", "balcony", "office"]; L.sort(key=lambda i: order.index(i["zone"])); missing = sorted({name(i) for i in L if not figure(name(i))}); bad = check(L)
    head = {"schema": "status-instances/1", "frame": "B, z above the finished floor of `level`, absolute without level", "_doc": "People. Written by pipeline/people/place.py; do not edit, run the script again.", "asset": None, "cast": True}
    OUT.write_text(json.dumps(head)[:-1] + ', "items": [\n' + ",\n".join("  " + json.dumps(i) for i in L) + "\n]}\n"); c = catalogue()
    for i in L: print(f"{name(i):16}", (i.get("office") or i.get("level") or "site").ljust(8), f"{i['p'][0]:8.2f} {i['p'][1]:8.2f} {i['z']:6.2f} rot {i['rot']:7.1f} v{i['v']} t{i['t']}", i["zone"])
    print("\n".join(log)); print(len(L), "people,", len({i["id"] for i in L}), "different figures,", len(c), "in the catalogue; not built yet:", missing or "none"); print("faults:", bad or "none"); sys.exit(bool(bad))
