"""Lamps, signals, signs, poles and all other surveyed street objects -> data/instances/site_street.json.  The street team chooses model and place (data/street_items.json), this script takes over what nobody else builds,
puts every foot on the ground and out of the carriageway and gives the signal heads dark lenses as soon as src/world/site_traffic.js exists, which lights them; until then the models with a burning lens stay."""
from collections import Counter, defaultdict

from dress_lib import *

OTHERS = ("goods", "forklift", "skip_container")                                                              # part of the building-materials yard (site_yard)
ROADSIDE = ("roundabout_island", "metronit_station", "manhole", "sign_gantry", "rail", "canopy", "shade", "barrel")  # may stand on or beside asphalt


def build():
    J = opt("data/street_items.json", {"items": [], "missing": {}}); live = exists("src/world/site_traffic.js"); parts = defaultdict(list); out, rep, notes = [], Counter(), []
    for q in J["items"]:
        n = q["id"].split("/")[-1][:-4]
        if n.startswith(OTHERS): rep["(yard)"] += 1; continue
        parts[q.get("src", id(q))].append((n, q))
    for src, L in parts.items():
        o = O["street"][src] if isinstance(src, int) and src < len(O["street"]) else None; n0, base = min(L, key=lambda a: (a[1].get("part") in ("arm", "head", "head_arm", "disc", "top"), a[1]["z"])); x, y = base["p"]; dx = dy = 0.0; free = n0.startswith(ROADSIDE) or base.get("part") in ("arm", "head", "head_arm", "disc", "top")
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
    write_list("site_street", "Street lamps, signals, signs, masts and the other surveyed street objects.", out)
    return out, {"street": len(out), "kinds": dict(rep), "notes": notes, "still without model": J["missing"]}


if __name__ == "__main__": print(json.dumps(build()[1], ensure_ascii=False, indent=1))
