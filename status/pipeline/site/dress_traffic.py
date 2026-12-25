"""Moving traffic -> data/site/traffic.json: lanes of the survey as smooth tracks on the ground, signal plan, lenses of the signal heads, vehicles with their opening positions.
The opening moment comes from the simulation itself (src/world/site_traffic_sim.js, run in node by dress_traffic.mjs), so cars queue, turn and keep their distance from the first picture on."""
import subprocess
from collections import Counter

from scipy.ndimage import gaussian_filter1d

from dress_lib import *
from dress_parked import CAT, V, size

FAR = ("hw_se", "hw_nw", "rail"); DS = 3.0
FLEET = "metronit sedan hatchback suv sedan_b taxi hatchback van sedan suv_b sedan_b hatchback sedan suv hatchback sedan_b truck_box sedan suv_b hatchback sedan pickup hatchback sedan_b suv van sedan hatchback suv_b sedan sedan_b hatchback".split()
PAINT = [0, 1, 0, 0, 3, 0, 4, 0, 2, 3, 0, 5, 1, 0, 3, 3, 0, 1, 4, 2, 0, 0, 3, 1, 2, 0, 6, 0, 0, 0, 3, 4]                 # number 9 is the silver one of the two cars in front of the beds (p9)
BASE = dict(sedan=2.70, sedan_b=2.65, hatchback=2.55, suv=2.75, suv_b=2.62, taxi=2.70, van=3.2, pickup=3.1, minibus=3.7, truck_box=4.2, truck_tipper=4.2, metronit=5.4)
# where the architect's pictures show them (brochure p9: articulated bus on the left, dark saloon in the near lane, silver one behind it, two cars in front of the beds; p13: dark saloon at the crossing before the steps;
# p3: dark saloon in the junction, silver one in front of the corner):
# (number in FLEET, way, near this point, m/s, seconds it waits).  STAYS: a couple stands on that crossing (people list), so the car waits for good and nobody else takes its way
STAYS = 1000000
POSE = [(0, "brt_se", (29.7, -35.5), 9.5, 0), (1, "by_se_outer", (71.0, -43.8), 12.5, 0), (8, "by_right_to_ne", (.27, -12.24), 0, STAYS), (4, "by_se_outer", (45.0, -44.3), 11.5, 0), (12, "by_nw_outer", (76.0, -18.3), 12.0, 0), (2, "by_nw_outer", (35.0, -16.7), 11.0, 0), (9, "by_nw_inner", (50.0, -20.3), 11.5, 0),
        (17, "by_nw_inner", (-17.0, -23.7), 11.5, 0), (15, "by_nw_outer", (.5, -17.6), 11.0, 0)]
JUNCTION = (-18.0, -33.0); SECOND = (-5.0, -132.0); PED = 14.0


def tracks():
    out = []
    for t in O["traffic_paths"]:
        if t["id"] in FAR: continue
        l = PATHS[t["id"]]; n = int(l.length / .5); q = np.array([l.interpolate(i * l.length / n).coords[0] for i in range(n + 1)]); m = 12
        pad = np.r_[2 * q[0] - q[m:0:-1], q, 2 * q[-1] - q[-2:-m - 2:-1]]; q = gaussian_filter1d(pad, 2.2, axis=0)[m:-m]; q[0], q[-1] = l.coords[0], l.coords[-1]                  # rounds the kinks of the survey, moves the line by less than 7 cm
        d = np.r_[0, np.cumsum(np.hypot(*np.diff(q, axis=0).T))]; k = int(d[-1] // DS); s = np.arange(k + 1) * DS; x, y = np.interp(s, d, q[:, 0]), np.interp(s, d, q[:, 1]); h = np.unwrap(np.arctan2(np.gradient(y), np.gradient(x)))
        w = .76; zl, zr = GM.street_z(x - w * np.sin(h), y + w * np.cos(h)), GM.street_z(x + w * np.sin(h), y - w * np.cos(h)); z = (zl + zr) / 2; far = np.array([not in_zone(a, b, 4) for a, b in zip(x, y)]); zs = gaussian_filter1d(z, 2.0); z = np.where(far, zs, z); roll = np.degrees(np.arctan((zr - zl) / (2 * w))); roll = gaussian_filter1d(roll, 1.0)
        c = np.abs(np.gradient(gaussian_filter1d(h, .8)) / DS); top = float(t["speed_ms"]); top = max(top, 13.9) if t["id"].startswith(("by_", "hs_", "ne_", "hst_")) else top; v = np.minimum(np.sqrt((1.5 if t["type"] == "bus" else 2.1) / np.maximum(c, 1e-4)), top)
        for i in range(len(v) - 2, -1, -1): v[i] = min(v[i], math.sqrt(v[i + 1] ** 2 + 2 * 1.5 * DS))
        proj = LineString(np.c_[x, y]); st = [dict(s=round(proj.project(l.interpolate(a["s"])), 2), g=a["group"]) for a in t.get("stop_at", [])]; ye = [round(proj.project(l.interpolate(a)), 2) for a in t.get("yield_at", [])]
        out.append(dict(id=t["id"], kind=t["type"], share=t["share"], ds=DS, len=round(k * DS, 2), stops=st, yields=ye, pts=[[round(float(a), 2), round(float(b), 2), round(float(e), 3), round(float(r), 2), round(float(u), 1)] for a, b, e, r, u in zip(x, y, z, roll, v)]))
    return out


def plan():
    """signal groups: green window within the cycle, seconds"""
    S = O["signal_groups"]; out = {}
    for k in ("cycle_s", "cycle_w2_s"):
        t = 0; L = sum(q[1] for q in S[k])
        for names, d in S[k]:
            if "yellow" not in names:
                for n in names.split(","): out[n] = dict(len=L, green=[t, t + d], shift=0 if k == "cycle_s" else 31)
            t += d
    out.update(FLASH=dict(fixed="flash"), GO=dict(fixed="green"), STOP=dict(fixed="red")); return out


def group(o, sym, rot):
    """signal group that a head belongs to: from the direction it faces and the note of the survey"""
    x, y = o["p"]; r = wrap(rot); note = o.get("note") or ""; along = 45 < abs(r) < 135; one, two = math.dist(o["p"], JUNCTION) < 45, math.dist(o["p"], SECOND) < 32
    if "slip lane" in note: return "FLASH"
    if one: return ("BY_LEFT" if "left turn" in note else "BRT" if "diamond" in note else "BY") if along else ("HS_RIGHT" if sym == "right" or note.startswith("right turn") else "HS")
    if two: return "W2_SIDE" if along else "W2_LEFT" if sym == "left" else "W2"
    if x > 200: return "GO" if along and y < 0 else "STOP"                                                      # junction further towards Nesher: Bar-Yehuda keeps its green
    return "STOP" if along else "GO"                                                                             # third junction up the hill: HaShalom keeps its green


def signals(T):
    """lenses of every head: position of the upper lens, distance of the next one below, radius, direction, group"""
    J = opt("data/instances/site_street.json", {"items": []}); R = opt("data/street.json", {}); out, rep, odd = [], Counter(), []; lines = [(t, LineString([p[:2] for p in t["pts"]])) for t in T]
    for q in J["items"]:
        if q.get("part") not in ("head", "head_arm", "ped"): continue
        o = O["street"][q["src"]]; m = R[q["id"].split("/")[-1][:-4]]["lens"]; s = q.get("s", 1); a = math.radians(q["rot"]); at = lambda k: [q["p"][0] + s * (m[k][0] * math.cos(a) - m[k][1] * math.sin(a)), q["p"][1] + s * (m[k][0] * math.sin(a) + m[k][1] * math.cos(a)), q["z"] + s * m[k][2]]; p = at("red")
        e = dict(p=[round(v, 3) for v in p], rot=q["rot"], r=round(m["r"] * s, 3), dz=round((m["red"][2] - m["amber" if "amber" in m else "green"][2]) * s, 3))
        if q["part"] == "ped":                                                                                  # people walk towards the head: which streams do they cross on the last metres?
            f = np.array([-math.sin(a), math.cos(a)]); w = LineString([np.array(o["p"]) + f * .6, np.array(o["p"]) + f * PED]); g = set()
            for t, l in lines:
                i = l.intersection(w)
                if i.is_empty: continue
                c = l.project(i if i.geom_type == "Point" else i.geoms[0]); b = [k for k in t["stops"] if -2 < c - k["s"] < 48]
                if b: g.add(max(b, key=lambda k: k["s"])["g"])
            if not g: g = {"BY" if abs(wrap(q["rot"])) < 45 or abs(wrap(q["rot"])) > 135 else "HS"}; odd.append((q["src"], q["p"]))
            e["ped"] = sorted(g); rep["ped " + "+".join(sorted(g))] += 1
        else: e["g"] = group(o, q.get("sym"), q["rot"]); rep[e["g"]] += 1
        if q.get("sym"): e["sym"] = q["sym"]
        out.append(e)
    return out, {"heads": dict(rep), "pedestrian heads without a stream nearby": odd}


def fleet():
    out = []
    for i, n in enumerate(FLEET):
        c = CAT.get(n, {}); W, L, mid = size(n); mix = c.get("paint_mix") or []; p = PAINT[i % len(PAINT)]; p = p if not mix or (p < len(mix) and mix[p]) else 0
        e = dict(id=n, paint=p, len=round(L, 2), wid=round(W, 2), wb=c.get("wheelbase") or BASE[n], mid=round(mid, 3), temper=round(.9 + .2 * ((i * 7) % 11) / 10, 2))
        if n == "metronit": e["bus"] = True
        out.append(e)
    return out


def twins(T, V, near=40.0):
    """pairs of the opening moment that look equal (same paint, same model or hatchback and small SUV) on the same or on neighbouring lanes, less than 40 m apart"""
    at = lambda v: LineString([q[:2] for q in T[v["path"]]["pts"]]).interpolate(v["s"]); way = lambda v: T[v["path"]]["id"].rsplit("_", 1)[0]; look = lambda v: (v["id"].replace("suv_b", "hatchback"), v["paint"]); L = [v for v in V if v["path"] >= 0 and not v.get("bus")]
    return [[a["id"], b["id"], a["paint"], [T[a["path"]]["id"], a["s"]], [T[b["path"]]["id"], b["s"]]] for i, b in enumerate(L) for a in L[:i] if look(a) == look(b) and way(a) == way(b) and at(a).distance(at(b)) < near]


def build():
    T = tracks(); closed = {w for _, w, _, _, h in POSE if h == STAYS}; T = [{**t, "share": 0} if t["id"] in closed else t for t in T]; sig, rep = signals(T); F = fleet(); data = dict(cycles=plan(), paths=T, signals=sig, vehicles=F)
    ids = [t["id"] for t in T]; pose = [dict(i=i, path=ids.index(w), s=round(LineString([q[:2] for q in T[ids.index(w)]["pts"]]).project(Point(p)), 2), v=v, hold=h) for i, w, p, v, h in POSE]; first = {q["i"]: k for k, q in enumerate(pose)}
    tmp = json.dumps({**data, "pose": pose}); p = subprocess.run(["node", str(HERE / "dress_traffic.mjs")], input=tmp, capture_output=True, text=True, timeout=300)
    if p.returncode: raise SystemExit(p.stderr[-3000:])
    r = json.loads(p.stdout); by = {q["i"]: q for q in r["vehicles"]}; order = sorted(range(len(F)), key=lambda i: (first.get(i, 99), by[i]["near"])); vs = [{**F[i], "path": by[i]["path"], "s": by[i]["s"], "v": by[i]["v"], **({"hold": by[i]["hold"]} if by[i].get("hold") else {})} for i in order]
    head = dict(schema="status-traffic/1", frame="B, z absolute", _doc="Written by pipeline/site/dress_traffic.py, do not edit. paths: driving on the right, pts = [x, y, z, crossfall deg (right side up), speed limit m/s] every ds metres; stops: signal group g at s (front bumper stops before it); yields: give way at s. cycles: green window in seconds within len. signals: p = centre of the upper (red) lens, dz = pitch of the lenses, rot = direction they face, g = group, ped = streams that must stand. vehicles: opening state at time start.t; path = index, s = middle of the vehicle, its origin lies at s - mid, wb = wheelbase, v m/s, hold = seconds it lets people cross; the first ones are those of the architect's pictures, then the nearest to the building.",
                start=dict(t=r["t"]), cycles=data["cycles"])
    f = OUT / "data/site/traffic.json"; f.parent.mkdir(parents=True, exist_ok=True); row = lambda L: ",\n".join(json.dumps(q, separators=(",", ":"), ensure_ascii=False) for q in L); t = json.dumps(head, separators=(",", ":"), ensure_ascii=False)[:-1] + ',\n"paths":[\n' + row(T) + '\n],\n"signals":[\n' + row(sig) + '\n],\n"vehicles":[\n' + row(vs) + "\n]}\n"
    if not f.exists() or f.read_text() != t: f.write_text(t)
    return data, {"paths": len(T), "km": round(sum(q["len"] for q in T) / 1000, 1), "points": sum(len(q["pts"]) for q in T), **rep, "equal cars close together": twins(T, vs), "opening": r["report"], "kB": round(len(t) / 1024), "stderr": p.stderr[-1500:]}


if __name__ == "__main__": print(json.dumps(build()[1], ensure_ascii=False, indent=1))
