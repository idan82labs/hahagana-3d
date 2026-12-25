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


# two-wheelers: not in the survey, their places are chosen here; phones do without them (t = 2, see site.js)
BIKES = ((0, -.25, 1, 5), (2, -.25, 181, 1))                                                                 # at the stands of the plaza: which stand, counted from the revolving door; metres beside it (+ = left, seen from the plaza); turn (180 = rear wheel first); paint
KICK = (1.17, .40, 4)                                                                                        # kick scooter (picture p. 13): metres along the planter wall from the first lantern towards the stairs, metres from the wall, turn
MOPED = (80.05, 20.45, 271)                                                                                  # scooter between two of the vehicles parked beside our plot
FREE = dict(bicycle=(.64, 1.8), kick_scooter=(.6, 1.3), scooter=(1.0, 2.3))                                  # room they need


def two_wheelers(done, notes):
    out, S = [], {s["id"]: g for s, g in SURF}; L = [q for f in ("plaza_furniture", "plaza_lights", "people", "site_street") for q in opt(f"data/instances/{f}.json", {"items": []})["items"] if q.get("id") and "level" not in q]; things = [(q["id"], Point(q["p"][:2]).buffer(.22)) for q in L if "hoop" not in q["id"]]
    def put(n, x, y, rot, v=0):
        r = rect(x, y, rot, *FREE[n]); hit = next((i for i, g in things if g.intersects(r)), None) or next(("a parked car" for d in done if d.intersects(r)), None) or HOUSE.hit(r)
        if hit: notes.append((n, [round(x, 2), round(y, 2)], f"left out, in the way: {hit}")); return
        a, b = CAT.get(n, {}).get("axles") or (.5, -.5); c, s = math.cos(math.radians(rot)), math.sin(math.radians(rot)); f, k = (top_z(x - q * s, y + q * c) for q in (a, b)); up = math.degrees(math.atan((f - k) / (a - b)))
        e = item(V(n), x, y, k - (f - k) * b / (a - b), rot, 1, v | 8, t=2); out.append(e); e.update({"tilt": [round(up, 1), 0]} if abs(up) > .3 else {})                                      # both wheels on the ground; upright on its own stand
    kerb = LineString([q[:2] for q in next(c for c in G["curbs"] if c["id"] == "k_plaza_hedge")["path"]]); stands = [q for q in L if q["id"].endswith("plaza_hoop.glb")]
    for i, side, turn, v in BIKES:                                                                           # square to the kerb of the planting, wheel .16 m before it
        if i >= len(stands): notes.append(("bicycle", "no such stand", i)); continue
        (x, y), a = stands[i]["p"][:2], math.radians(stands[i]["rot"]); u = math.cos(a), math.sin(a); u = u if kerb.distance(Point(x + u[0], y + u[1])) < kerb.distance(Point(x - u[0], y - u[1])) else (-u[0], -u[1])
        m = Point(x, y).distance(kerb.intersection(LineString([(x, y), (x + 3 * u[0], y + 3 * u[1])]))) - .16 - size("bicycle")[1] / 2; put("bicycle", x + m * u[0] - side * u[1], y + m * u[1] + side * u[0], math.degrees(math.atan2(u[1], u[0])) - 90 + turn, v)
    W = LineString([q[:2] for q in next(w for w in G["walls"] if w["id"] == "wall_nw")["path"]]); W = W if S["steps_a"].distance(Point(W.coords[-1])) < S["steps_a"].distance(Point(W.coords[0])) else W.reverse(); end = Point(W.coords[-1])
    s = W.project(min((Point(q["p"][:2]) for q in L if "lantern" in q["id"]), key=end.distance, default=W.interpolate(W.length - 2.9))) + KICK[0]; a, b = W.interpolate(s - .45), W.interpolate(s + .45); l = a.distance(b); t = (b.x - a.x) / l, (b.y - a.y) / l; m = (a.x + b.x) / 2, (a.y + b.y) / 2; o = t[1], -t[0]
    if S["bed_hedge_nw"].contains(Point(m[0] + o[0] * .5, m[1] + o[1] * .5)): o = -o[0], -o[1]               # the side of the pavement
    put("kick_scooter", m[0] + o[0] * KICK[1], m[1] + o[1] * KICK[1], math.degrees(math.atan2(t[1], t[0])) - 90 + KICK[2])
    x, y, rot = MOPED; ok = lambda a, b: not any(rect(a, b, rot, *FREE["scooter"]).intersects(d) for d in done) and not FENCES.hit(rect(a, b, rot, *FREE["scooter"])); put("scooter", *(free_spot(x, y, ok, 1.2, .1) or (x, y)), rot, paint("scooter", None, rng(x, y, "two")))
    return out


# in the middle of the view `rear`, where four of eight were the same silver saloon: place -> model, paint
CHOSEN = {(48.8, 64.3): ("suv_b", 1), (50.5, 66.1): ("hatchback", 4), (67.0, 62.6): ("sedan_b", 2)}
BESIDE = 10.0                                                                                                # metres: equal cars further apart are no twins


def unlike(cars, fits):
    """neighbours (the two nearest cars) never share model and colour: such a car is drawn again, if possible in the colour seen on the aerial picture. Its body stays where it stands and hardly grows, because people walk past it"""
    C = np.array([q["c"] for q in cars]); D = [np.hypot(*(C - p).T) for p in C]; two = [[j for j in np.argsort(d)[:3] if j != i and d[j] < BESIDE][:2] for i, d in enumerate(D)]; near = [set(t) | {j for j, u in enumerate(two) if i in u} for i, t in enumerate(two)]
    same = lambda i, n, v: any((cars[j]["n"], cars[j]["v"]) == (n, v) for j in near[i]); again, left = 0, []
    for at, (n, v) in CHOSEN.items():
        i = int(np.argmin(np.hypot(*(C - at).T))); cars[i].update(n=n, v=v, chosen=math.dist(C[i], at) < .6)
    for i, q in enumerate(cars):
        if q.get("chosen") or not same(i, q["n"], q["v"]): continue
        r = rng(*q["c"], "unlike"); k = KIND[q["type"]]; w = np.array([b for _, b in k], float); W, L, _ = size(q["n"])
        for t in range(120):
            n = k[r.choice(len(k), p=w / w.sum())][0]; v = paint(n, q["seen"] if t < 40 else None, r); a, b, _ = size(n)
            if a < W + .06 and b < L + .15 and not same(i, n, v) and fits(i, a, b): q.update(n=n, v=v); again += 1; break
        else: left.append(q["c"])
    return again, left


def build():
    out, rep, notes, done, cars = [], Counter(), [], [], []; lanes = Area([(k, l.buffer(.95, cap_style="flat")) for k, l in PATHS.items() if k not in ("hw_se", "hw_nw", "rail")]); slope = 0
    for q in O["vehicles_parked"]:
        x, y = q["p"]; r = rng(x, y, "car"); k = KIND.get(q["type"])
        if k is None: rep["(" + q["type"] + ", no model)"] += 1; notes.append((q["type"], q["p"], q["variant"])); continue
        w = np.array([b for _, b in k], float); n = k[r.choice(len(k), p=w / w.sum())][0]; W, L, mid = size(n); rot = q["rot"]
        if q["type"] == "car" and r.random() < .16: rot += 180                                                       # some reverse into the bay: nose or tail cannot be told apart on the picture
        def ok(a, b): s = rect(a, b, rot, W, L); return not lanes.hit(s) and not HOUSE.hit(s) and not FENCES.hit(rect(a, b, rot, W, L, -.15)) and not OURS.contains(Point(a, b)) and all(not s.intersects(d) for d in done[-60:] + [d for d in done if d.distance(s) < 1])
        p = free_spot(x, y, ok, 1.2, .15)
        if p is None: rep["(no room)"] += 1; notes.append((q["type"], q["p"], "lane " + str(lanes.hit(rect(x, y, rot, W, L))) + ", house " + str(HOUSE.hit(rect(x, y, rot, W, L))) + ", fence " + str(FENCES.hit(rect(x, y, rot, W, L, -.15))))); continue
        cars.append(dict(c=p, rot=rot, type=q["type"], n=n, v=paint(n, q["variant"], r), seen=q["variant"])); done.append(rect(*p, rot, W, L)); rep["(shifted)"] += p != (x, y)
    def fits(i, W, L): s = rect(*cars[i]["c"], cars[i]["rot"], W, L); return not lanes.hit(s) and not HOUSE.hit(s) and not FENCES.hit(rect(*cars[i]["c"], cars[i]["rot"], W, L, -.15)) and not any(s.intersects(d) for j, d in enumerate(done) if j != i)
    rep["(drawn again beside its twin)"], left = unlike(cars, fits); notes += [("twin", c, "no other model or colour fits") for c in left]
    for i, q in enumerate(cars):
        n, rot, c = q["n"], q["rot"], q["c"]; W, L, mid = size(n); done[i] = rect(*c, rot, W, L); rep[n] += 1; a = math.radians(rot); p = (c[0] + mid * math.sin(a), c[1] - mid * math.cos(a)); z, up, side, dz = seat(*p, rot, L); slope = max(slope, dz)
        e = item(V(n), *p, z, rot, 1, q["v"] | 8)
        if max(abs(up), abs(side)) > .4: e["tilt"] = [round(up, 1), round(side, 1)]
        out.append(e)
    two = two_wheelers(done, notes); out += two; rep["(two-wheelers)"] = len(two)
    if not exists("src/world/site_traffic.js"):
        t = opt("data/site/traffic.json", {"vehicles": []}); n = 0
        for v in t["vehicles"]:
            if v["path"] < 0: continue
            p = t["paths"][v["path"]]; S = np.arange(len(p["pts"])) * p["ds"]; q = np.array(p["pts"], float).T; m = v["s"] - v["mid"]; at = lambda s: [float(np.interp(s, S, q[k])) for k in range(4)]; b, f = at(m - v["wb"] / 2), at(m + v["wb"] / 2); l = math.dist(b[:2], f[:2])
            e = item(V(v["id"]), (b[0] + f[0]) / 2, (b[1] + f[1]) / 2, (b[2] + f[2]) / 2, math.degrees(math.atan2(f[1] - b[1], f[0] - b[0])) - 90, 1, v["paint"]); e["tilt"] = [round(math.degrees(math.atan2(f[2] - b[2], l)), 1), round((b[3] + f[3]) / 2, 1)]; out.append(e); n += 1
        rep["(standing traffic)"] = n
    write_list("site_parked", "Parked vehicles of the survey, radius 320 m, and four two-wheelers at chosen places. tilt = [nose up, right side up] in degrees.", out)
    return out, {"parked": len(out), "models": dict(rep), "largest height difference under the wheels": round(slope, 2), "notes": notes}


if __name__ == "__main__": print(json.dumps(build()[1], ensure_ascii=False, indent=1))
