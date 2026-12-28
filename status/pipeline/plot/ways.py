"""Where one drives and walks: data/site/traffic.json (cars on the street of the main side and on the one parallel to it behind the house), walk.json (heights for whoever walks around), obstacles.json, manifest.json.

Traffic keeps right. Only streets that do not cross each other have moving cars, so nothing has to give way; the cars come and go 300 m away. Formats: src/world/site_traffic_sim.js, src/nav/world.js, PIPELINE.md 3.8.
"""
from base import *                                                                                          # noqa: F401,F403

REACH, DS = 300.0, 3.0
MIX = (("hatchback", .30), ("sedan", .26), ("sedan_b", .18), ("suv_b", .12), ("suv", .08), ("van", .04), ("taxi", .02))


def traffic(T, G):
    cat = json.loads((HOME / "data/vehicles.json").read_text()); r = rng(T.H.id, "traffic"); q0 = T.side[T.A]; eye = np.array(T.eye["eye"][:2]); paths, cars = [], []; back = T.second(q0)
    for q, limit, n in [(q0, 11.1, 9)] + [(q, 8.3, 5) for q in back]:
        mid = q.t_of(T.c)
        for d, off, tag in q.drives():
            a, b = q.ends(mid, REACH); k = int((b - a) / DS); pts = []
            for i in range(k + 1): x, y = q.at(a + i * DS if d > 0 else b - i * DS, off); pts.append([round(x, 2), round(y, 2), round(float(G.at(x, y)), 3), -1.0, limit])
            paths.append(dict(id=f"{q.id}_{tag}", kind="car", share=1.0 if q is q0 else .5, ds=DS, len=k * DS, stops=[], yields=[], pts=pts)); left = n // 2 + (n % 2 if tag == "up" else 0); s = float(r.uniform(20, 50))
            for _ in range(left):
                name = str(r.choice([m[0] for m in MIX], p=[m[1] for m in MIX])); c = cat[name]; lo, hi = c["bbox"][0], c["bbox"][1]; paints = c.get("paints") or [0]; mix = np.array(c.get("paint_mix") or [1], float)[:len(paints)]; p = np.array(pts[min(int(s / DS), k)][:2])
                if q is q0 and np.hypot(*(p - eye)) < 48 or np.hypot(*(p - np.array(T.c))) < 26: s += 60                             # not in front of the house when the page opens
                if s > k * DS - 12: break                                                                    # a short street has room for fewer
                cars.append((len(paths) - 1, dict(id=name, paint=int(r.choice(paints, p=mix / mix.sum())), len=round(hi[1] - lo[1], 2), wid=round(hi[0] - lo[0], 2), wb=c["wheelbase"], mid=round((lo[1] + hi[1]) / 2, 3), temper=round(float(r.uniform(.88, 1.06)), 2), path=len(paths) - 1, s=round(s, 2), v=round(limit * .9, 1)))); s += float(r.uniform(.75, 1.3)) * k * DS / max(left, 1) * .8
    cars.sort(key=lambda c: math.dist(paths[c[0]]["pts"][int(c[1]["s"] / DS)][:2], T.c))
    save("data/site/traffic.json", json.dumps({"schema": "status-traffic/1", "frame": "B, z absolute", "_doc": "Written by pipeline/plot/ways.py, do not edit. Driving on the right; pts = [x, y, z, crossfall deg, speed limit m/s] every ds metres.", "start": {"t": 0}, "cycles": {}, "signals": []}, ensure_ascii=False)[:-1] + ', "paths": [\n' + ",\n".join(dump(p) for p in paths) + '\n], "vehicles": [\n' + ",\n".join(dump(c) for _, c in cars) + "\n]}\n"); return len(paths), len(cars)


def walk(T, G):
    """heights every metre between the houses on the other side of the streets"""
    B = T.own["outer"].buffer(16, join_style="mitre").intersection(T.zone).bounds; x0, y0, x1, y1 = (math.floor(v) for v in B); X, Y = np.arange(x0, x1 + 1.0), np.arange(y0, y1 + 1.0); gx, gy = (g.ravel() for g in np.meshgrid(X, Y)); z = np.full(len(gx), np.nan)
    for cls, g, k in reversed(G.flat):
        a, b, c, d = g.bounds; i = np.flatnonzero(np.isnan(z) & (gx >= a) & (gx <= c) & (gy >= b) & (gy <= d))
        if len(i): i = i[shapely.intersects_xy(g, gx[i], gy[i])]
        if len(i): z[i] = G.z(cls, gx[i], gy[i], k)
    z = np.where(np.isnan(z), T.H.ground["ffl"], z).reshape(len(Y), len(X)); rows = ",\n".join("[" + ",".join(f"{v:.2f}".replace("-0.", "-.").replace("0.", ".") if abs(v) >= .005 else "0" for v in row) + "]" for row in z).replace("[.", "[0.").replace(",.", ",0.").replace("-.", "-0.")
    save("data/site/walk.json", '{"schema": "showcase-walk/1", "_doc": "Written by pipeline/plot/ways.py, do not edit.", "limits": ' + dump([x0 + 1, y0 + 1, x1 - 1, y1 - 1]) + ',\n"grid": {"x0": ' + f'{x0}, "y0": {y0}, "step": 1, "nx": {len(X)}, "ny": {len(Y)}, "z": [\n{rows}\n]}}}}\n'); return z.shape


def obstacles(T, D):
    """what one walks around and what does not stand in a list of things: houses, walls, beds, parked cars"""
    near = lambda g: g.distance(Point(T.c)) < 130; ring = lambda g: [[round(x, 2), round(y, 2)] for x, y in list(g.exterior.coords)[:-1]]; O = [dict(id=f"bed_{i}", poly=ring(g), top=.9 if b["kind"] != "hedge" else 1.1) for i, b in enumerate(T.beds) for g in polys(b["poly"], .3)]
    O += [dict(id=f"car_{i}", poly=ring(g), top=round(h, 2)) for i, (g, h, _) in enumerate(D.parked) if near(g)]; ids = {h["id"] for h in T.houses}; O += [dict(id=f"wall_{i}", poly=ring(g), top=round(h, 2)) for i, (g, h) in enumerate(T.solids) if h < 2.2 and near(g)]
    H = [dict(id=h["id"], ground_dz=round(float(T.level(*h["poly"].centroid.coords[0])), 2), poly=ring(h["poly"]), h=round(next((k for g, k in T.solids if g is h["poly"]), 3.0 * h["storeys"]), 2)) for h in T.houses if near(h["poly"])]; assert ids
    save("data/site/obstacles.json", json.dumps({"schema": "showcase-obstacles/1", "_doc": "Written by pipeline/plot/ways.py, do not edit. Trees, lamps and seats are known from data/instances (manifest.json: stands).", "centre": [round(v, 2) for v in T.c], "reach": 130})[:-1] + ', "obstacles": [\n' + ",\n".join(dump(o) for o in O) + '\n], "buildings": [\n' + ",\n".join(dump(h) for h in H) + "\n]}\n"); return len(O), len(H)


LISTS = (("plaza_plants", 2, False), ("plaza_furniture", 2.1, True), ("plaza_lights", 2.2, True), ("plaza_trees", 2.3, True), ("site_trees", 3.2, True), ("site_street", 3.3, True), ("site_parked", 3.6, False), ("site_scrub", 4.1, False), ("site_mid", 4.2, False))
def manifest(T):
    save("data/site/manifest.json", json.dumps({"schema": "showcase-site/1", "_doc": "Written by pipeline/plot/ways.py, do not edit.", "models": [{"file": "site_ground", "order": 0, "ground": True, "cells": True, "shadow": False, "lo": False}, {"file": "site_mid", "order": 4, "cells": True, "shadow": True}],
                                               "lists": [{"file": f, "order": o, "stands": s} for f, o, s in LISTS], "traffic": True, "far": False}, indent=1) + "\n")


def layout(T):
    """what the stage `views` wants to know about the place"""
    q = T.side; save("work/site/layout.json", json.dumps(dict(schema="plot-layout/1", eye=T.eye, corner=[T.A, T.Bs], plot=[round(v, 2) for v in T.P], air=[[round(x, 2), round(y, 2)] for x, y in T.air.exterior.coords], block=[round(v, 2) for v in T.own["outer"].bounds],
        streets=[dict(id=s.id, side=s.own, axis=s.axis, w=s.w, walk=list(s.walk), main=s.main, **(dict(c=round(s.c, 2)) if s.axis else dict(line=[[round(x, 2), round(y, 2)] for x, y in s.line.coords], name=s.name, name_en=s.en))) for s in dict.fromkeys(q.values())], doors=[dict(d, c=list(d["c"]), n=[round(v, 4) for v in d["n"]]) for d in T.H.doors], seats=[dict(side=s["side"], box=[round(v, 2) for v in s["poly"].bounds]) for s in T.seats],
        park=[round(v, 2) for v in T.park.bounds] if T.park is not None else None, lots=[[round(v, 2) for v in g.bounds] for g in T.lot_ground], houses=[dict(id=h["id"], box=[round(v, 2) for v in h["poly"].bounds], h=round(next((k for g, k in T.solids if g is h["poly"]), 3.0 * h["storeys"]), 2)) for h in T.houses], notes=T.notes), ensure_ascii=False, indent=1) + "\n")


def questions(T):
    """what this stage had to assume about the place"""
    H, o = T.H, T.B.get("site") or {}; Q = []; d = H.main; name = dict(S="bottom", N="top", W="left", E="right")
    if d is None: Q.append(dict(id="door", level=H.ground["id"], what="no door leads out of the ground floor: where is the main entrance?", assumed=f"none; the front is the {name[T.A]} side of the plan", sure=.1, answer='corrections.json: {"level": "%s", "op": "door", "at": [x, y], "w": 1.8, "kind": "sliding"}' % H.ground["id"]))
    elif H.main_sure < .9: Q.append(dict(id="door", level=H.ground["id"], what=f"which of the {len(H.doors)} doors to the outside is the main entrance?", at=list(d["c"]), assumed=f"the {d['kind'] or 'widest'} door on the {name[d['side']]} side of the plan", sure=H.main_sure, answer='building.json: "site": {"entrance": [x, y]}'))
    if not H.said("street"): Q.append(dict(id="street", what="which sides of the plan face a street?", assumed=f"the {name[H.street[0]]} one" + (", where the main entrance is" if d else ""), sure=round(.3 + .4 * (H.main_sure if d else 0), 2), answer='building.json: "site": {"street": ["%s"]}' % H.street[0]))
    if not H.said("parking") and o.get("parking") is None: Q.append(dict(id="parking", what="is there a parking lot, and on which side?", assumed=f"yes, on the {name[H.parking[0]]} side" if H.parking else "none", sure=.3, answer='building.json: "site": {"parking": ["N"]}, or [] for none'))
    if not o.get("corner"): Q.append(dict(id="corner", what="which corner of the house should the opening view show?", assumed=f"where the {name[T.A]} and the {name[T.Bs]} side of the plan meet", sure=.6, answer=f'building.json: "site": {{"corner": "{T.A}{T.Bs}"}}'))
    if T.kind != "osm": Q.append(dict(id="town", what="streets, neighbours, trees and heights around the house are invented (rules, not a survey)", assumed="a plot in a small town", sure=.2, answer='building.json: "site": {"kind": "osm"} and the right "place" take them from the map'))
    if T.kind == "osm":
        g = T.guess
        if g["width"]: Q.append(dict(id="widths", what=f"how wide are the streets? The map gives no width for {g['width']} of {len(T.streets)}", assumed="the usual width for their kind (residential 7 m, main street 10 to 13 m)", sure=.6, answer="nothing to do, unless a street looks wrong: then add its width to the map"))
        if g["storeys"]: Q.append(dict(id="heights", what=f"how high are the neighbours? The map gives no height for {g['storeys']} of {len(T.houses)} houses near by", assumed="3 to 5 storeys for blocks of flats, 2 for houses", sure=.4, answer="nothing to do, unless a house looks wrong: then add its storeys to the map"))
        if T.left_out: Q.append(dict(id="old", what=f"{len(T.left_out)} houses of the map stand where the building will be", assumed="they are gone", sure=.8, answer='building.json: "place" and north, if the building is in the wrong spot'))
    for i, n in enumerate(T.notes): Q.append(dict(id=f"note{i}", what=n, assumed="done as well as the room allows", sure=.4, answer='building.json: "site"'))
    return ask("site", Q)
