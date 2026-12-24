"""Lamps, signals, signs, poles and all other surveyed street objects -> data/instances/site_street.json.  The street team chooses model and place (data/street_items.json), this script takes over what nobody else builds,
puts every foot on the ground and out of the carriageway and gives the signal heads dark lenses as soon as src/world/site_traffic.js exists, which lights them; until then the models with a burning lens stay."""
from collections import Counter, defaultdict

from dress_lib import *

OTHERS = ("goods", "forklift", "skip_container")                                                              # part of the building-materials yard (site_yard)
ROADSIDE = ("roundabout_island", "metronit_station", "manhole", "sign_gantry", "rail", "canopy", "shade", "barrel")  # may stand on or beside asphalt

EYES = [(s["eye"], s["look"]) for k, s in opt("data/shots.json", {}).items() if k in ("dusk_corner", "entrance", "cafe")]


def in_sight(x, y):
    """a post here would stand as a thick bar right before one of the architect's cameras (whose pictures show none)"""
    for e, l in EYES:
        h = math.atan2(l[1] - e[1], l[0] - e[0]); dx, dy = x - e[0], y - e[1]; f, r = dx * math.cos(h) + dy * math.sin(h), dx * math.sin(h) - dy * math.cos(h)
        if math.hypot(dx, dy) < 13 and f > .2 and abs(r) < 1.7 * f: return True
    return False


def same(src, p):
    """number of the surveyed object at p: the survey may have got new entries since the street team placed its models"""
    S = O["street"]; near = lambda k, d: k < len(S) and math.dist(S[k]["p"], p) < d
    if near(src, .05): return src
    k = min(range(len(S)), key=lambda k: math.dist(S[k]["p"], p)); return k if near(k, .05) else src if near(src, 4) else None


def clear_view(out, notes):
    """lamp posts and masts right before a named camera go a few metres further along their median or pavement, with everything that hangs on them"""
    for q in [q for q in out if "signal" not in q["id"]]:
        b = box_of(q["id"]); x, y = q["p"]
        if b is None or b[1][2] * q.get("s", 1) < 3 or not in_sight(x, y): continue
        s, s0, plot = surface_at(x, y), {"id": "-"}, lambda s: s["id"].split(".")[0].split("~")[0]; w = s and free_spot(x, y, lambda a, c: not in_sight(a, c) and not ROAD.hit(Point(a, c), .45) and plot((surface_at(a, c) or s0)) == plot(s) and all(math.dist(o["p"], (a, c)) > 1.4 or math.dist(o["p"], (x, y)) < .5 for o in out), 14, .25)
        if not w: notes.append((q["id"], q["p"], "stands before a camera, no other place")); continue
        dx, dy, dz = w[0] - x, w[1] - y, top_z(*w) - top_z(x, y); notes.append((q["id"].split("/")[-1], q["p"], "moved out of the view of a camera by %.1f m" % math.hypot(dx, dy)))
        for o in out:
            if math.dist(o["p"], (x, y)) < .5: o["p"] = [round(o["p"][0] + dx, 2), round(o["p"][1] + dy, 2)]; o["z"] = round(o["z"] + dz, 3)


def step_aside(out, notes):
    """signals for people on foot right before the entrance camera: up to 1.6 m along their crossing, until they no longer stand before the steps and the waiting car"""
    for e, l in [(s["eye"], s["look"]) for k, s in opt("data/shots.json", {}).items() if k == "entrance"]:
        h = math.atan2(l[1] - e[1], l[0] - e[0])
        def side(x, y): dx, dy = x - e[0], y - e[1]; f = dx * math.cos(h) + dy * math.sin(h); return abs(dx * math.sin(h) - dy * math.cos(h)) / f if f > .2 else 9
        for q in [q for q in out if "/ped_" in q["id"] and math.dist(q["p"], e[:2]) < 9 and side(*q["p"]) < 1.02]:
            x, y = q["p"]; best = (side(x, y), x, y)
            for r in np.arange(.1, 1.61, .1):
                for a in np.arange(0, 2 * math.pi, .2):
                    u, v = x + r * math.cos(a), y + r * math.sin(a); s = surface_at(u, v); k = min(side(u, v), 1.02)
                    if k > best[0] + .015 and s and s["group"] == "island" and not ROAD.hit(Point(u, v), .3) and all(o is q or math.dist(o["p"], (u, v)) > .8 for o in out): best = (k, u, v)
            notes.append((q["id"].split("/")[-1], q["p"], "stepped aside by %.1f m" % math.dist((x, y), best[1:]))); q["p"] = [round(best[1], 2), round(best[2], 2)]; q["z"] = round(q["z"] + top_z(*best[1:]) - top_z(x, y), 3)


def build():
    J = opt("data/street_items.json", {"items": [], "missing": {}}); live = exists("src/world/site_traffic.js"); parts = defaultdict(list); out, rep, notes = [], Counter(), []
    for q in J["items"]:
        n = q["id"].split("/")[-1][:-4]
        if n.startswith(OTHERS): rep["(yard)"] += 1; continue
        parts[q.get("src", id(q))].append((n, q))
    for src, L in parts.items():
        n0, base = min(L, key=lambda a: (a[1].get("part") in ("arm", "head", "head_arm", "disc", "top"), a[1]["z"])); x, y = base["p"]; src = same(src, base["p"]) if isinstance(src, int) and "part" in base else None; o = None if src is None else O["street"][src]; dx = dy = 0.0; free = n0.startswith(ROADSIDE) or base.get("part") in ("arm", "head", "head_arm", "disc", "top")
        p = Point(x, y)
        if OURS.contains(p) or HOUSE.hit(p): rep["(on our plot or in a house)"] += 1; notes.append((n0, base["p"], HOUSE.hit(p) or "plot")); continue
        if not free and in_zone(x, y):
            hit = ROAD.hit(p, .3)
            if hit:
                w = free_spot(x, y, lambda a, b: not ROAD.hit(Point(a, b), .3), 2.5, .1)
                if w is None: notes.append((n0, base["p"], "stands in " + hit)); rep["(in the road)"] += 1; continue
                dx, dy = w[0] - x, w[1] - y; rep["(moved to the kerb)"] += 1
            z = top_z(x + dx, y + dy)
        else: z = None
        dz = 0 if z is None else z - (o["z"] if o else base["z"])
        if abs(dz) > .6: notes.append((n0, base["p"], "height differs by %.2f" % dz))
        for n, q in L:
            a = q["id"]
            if live and q.get("part") in ("head", "head_arm", "ped"):
                b = a[:-4].replace("_green", "").replace("_red", ""); b = "_".join(w for w in b.split("_") if w not in ("left", "right", "ahead")); a = b + "_off.glb"
            out.append(item(a, q["p"][0] + dx, q["p"][1] + dy, q["z"] + dz, q["rot"], q.get("s", 1), q.get("v", 0))); rep[n] += 1
            if q.get("part") in ("head", "head_arm", "ped"): out[-1].update(src=src, part=q["part"]); out[-1].update({"sym": q["sym"]} if q.get("sym") else {})
    clear_view(out, notes); step_aside(out, notes); write_list("site_street", "Street lamps, signals, signs, masts and the other surveyed street objects.", out)
    return out, {"street": len(out), "kinds": dict(rep), "notes": notes, "still without model": J["missing"]}


if __name__ == "__main__": print(json.dumps(build()[1], ensure_ascii=False, indent=1))
