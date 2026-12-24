"""Parked vehicles of the survey (objects.json -> vehicles_parked) -> data/instances/site_parked.json.  variant = paint + 8 (lights off).
As long as the runtime has no traffic, the vehicles of its opening moment (data/site/traffic.json) stand in this list too, with their lights on."""
from collections import Counter

from dress_lib import *

V = lambda n: f"assets/vehicles/{n}.glb"
KIND = {"car": (("sedan", .34), ("hatchback", .31), ("sedan_b", .19), ("suv_b", .16)), "suv": (("suv", .6), ("suv_b", .4)), "van": (("van", 1),), "ambulance": (("van", 1),), "pickup": (("pickup", 1),), "truck": (("truck_box", .5), ("truck_tipper", .5)), "minibus": (("minibus", 1),)}
DESIGN = dict(sedan=(1.80, 4.62), sedan_b=(1.78, 4.45), hatchback=(1.75, 4.05), suv=(1.90, 4.70), suv_b=(1.84, 4.40), van=(2.0, 5.3), pickup=(1.88, 5.3), minibus=(2.05, 6.9), taxi=(1.75, 4.43), metronit=(2.55, 18.75), truck_box=(2.4, 7.5), truck_tipper=(2.5, 7.8))


CAT = opt("data/vehicles.json", {})


def size(n):
    """width without mirrors, length, how far the middle of the body lies in front of the origin (midway between the axles)"""
    b = CAT.get(n, {}).get("bbox") or box_of(V(n)); return (*DESIGN[n], 0.0) if b is None else (b[1][0] - b[0][0], b[1][1] - b[0][1], (b[0][1] + b[1][1]) / 2)


def paint(n, seen, r):
    """the colour seen on the aerial picture, or one from the usual mix of this model"""
    c = CAT.get(n, {}); mix = np.array(c.get("paint_mix") or [1.0], float)
    if isinstance(seen, int) and (seen in c.get("paints", []) or not c): return seen
    return int(r.choice(len(mix), p=mix / mix.sum()))


def seat(x, y, rot, l):
    """height of the road at the middle and the slope under the car: along (deg, nose up), across (deg, right side up)"""
    c, s = math.cos(math.radians(rot)), math.sin(math.radians(rot)); a, w = l * .3, .76; q = {(i, j): top_z(x + i * w * c - j * a * s, y + i * w * s + j * a * c) for i in (-1, 1) for j in (-1, 1)}
    return sum(q.values()) / 4, math.degrees(math.atan((q[1, 1] + q[-1, 1] - q[1, -1] - q[-1, -1]) / (4 * a))), math.degrees(math.atan((q[1, 1] + q[1, -1] - q[-1, 1] - q[-1, -1]) / (4 * w))), max(q.values()) - min(q.values())


def build():
    out, rep, notes, done = [], Counter(), [], []; lanes = Area([(k, l.buffer(.95, cap_style="flat")) for k, l in PATHS.items() if k not in ("hw_se", "hw_nw", "rail")]); slope = 0
    for q in O["vehicles_parked"]:
        x, y = q["p"]; r = rng(x, y, "car"); k = KIND.get(q["type"])
        if k is None: rep["(" + q["type"] + ", no model)"] += 1; notes.append((q["type"], q["p"], q["variant"])); continue
        w = np.array([b for _, b in k], float); n = k[r.choice(len(k), p=w / w.sum())][0]; W, L, mid = size(n); rot = q["rot"]
        if q["type"] == "car" and r.random() < .16: rot += 180                                                       # some reverse into the bay: nose or tail cannot be told apart on the picture
        def ok(a, b): s = rect(a, b, rot, W, L); return not lanes.hit(s) and not HOUSE.hit(s) and not FENCES.hit(rect(a, b, rot, W, L, -.15)) and not OURS.contains(Point(a, b)) and all(not s.intersects(d) for d in done[-60:] + [d for d in done if d.distance(s) < 1])
        p = free_spot(x, y, ok, 1.2, .15)
        if p is None: rep["(no room)"] += 1; notes.append((q["type"], q["p"], "lane " + str(lanes.hit(rect(x, y, rot, W, L))) + ", house " + str(HOUSE.hit(rect(x, y, rot, W, L))) + ", fence " + str(FENCES.hit(rect(x, y, rot, W, L, -.15))))); continue
        a = math.radians(rot); c = p; p = (p[0] + mid * math.sin(a), p[1] - mid * math.cos(a)); z, up, side, dz = seat(*p, rot, L); slope = max(slope, dz); v = paint(n, q["variant"], r); done.append(rect(*c, rot, W, L)); rep[n] += 1; rep["(shifted)"] += c != (x, y)
        e = item(V(n), *p, z, rot, 1, v | 8)
        if max(abs(up), abs(side)) > .4: e["tilt"] = [round(up, 1), round(side, 1)]
        out.append(e)
    if not exists("src/world/site_traffic.js"):
        t = opt("data/site/traffic.json", {"vehicles": []}); n = 0
        for v in t["vehicles"]:
            if v["path"] < 0: continue
            p = t["paths"][v["path"]]; S = np.arange(len(p["pts"])) * p["ds"]; q = np.array(p["pts"], float).T; m = v["s"] - v["mid"]; at = lambda s: [float(np.interp(s, S, q[k])) for k in range(4)]; b, f = at(m - v["wb"] / 2), at(m + v["wb"] / 2); l = math.dist(b[:2], f[:2])
            e = item(V(v["id"]), (b[0] + f[0]) / 2, (b[1] + f[1]) / 2, (b[2] + f[2]) / 2, math.degrees(math.atan2(f[1] - b[1], f[0] - b[0])) - 90, 1, v["paint"]); e["tilt"] = [round(math.degrees(math.atan2(f[2] - b[2], l)), 1), round((b[3] + f[3]) / 2, 1)]; out.append(e); n += 1
        rep["(standing traffic)"] = n
    write_list("site_parked", "Parked vehicles of the survey, radius 320 m. tilt = [nose up, right side up] in degrees.", out)
    return out, {"parked": len(out), "models": dict(rep), "largest height difference under the wheels": round(slope, 2), "notes": notes}


if __name__ == "__main__": print(json.dumps(build()[1], ensure_ascii=False, indent=1))
