#!/usr/bin/env python3
"""Checks the stage `site` by numbers: python3 status/pipeline/plot/test_plot.py [box ell slant low tower map] [--mesh]   (`map`: an invented answer of the map server; about 5 s per sample; --mesh also builds the ground twice)
or for a finished building: SHOWCASE_ROOT=buildings/ID python3 status/pipeline/plot/test_plot.py --here

Every check looks at the written files, not at the variables of the stage: what stands where, on what, at which height, how far from doors, walls and lanes.
"""
import json, os, subprocess, sys, tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent


def check():
    """runs with SHOWCASE_ROOT set"""
    sys.path.insert(0, str(HERE)); import re, math; import numpy as np; import shapely
    from shapely import STRtree
    from base import House, LineString, Point, Polygon, ROOT, merge, poly, read, rect, size
    from osm import surroundings
    from ground import Ground
    import houses
    T = surroundings(House()); H = T.H; G = Ground(T, mesh=False); T.solids = houses.solids(T); bad, n = [], [0]
    def ok(c, *text):
        n[0] += 1
        if not c: bad.append(" ".join(str(t) for t in text))
    L = {k: read(f"data/instances/{k}.json", {}).get("items", []) for k in ("plaza_trees", "plaza_plants", "plaza_furniture", "plaza_lights", "site_trees", "site_street", "site_parked", "site_scrub", "people")}; cat = json.loads((HERE.parents[1] / "data/vehicles.json").read_text()); name = lambda i: i["id"].split("/")[-1].removesuffix(".glb"); at = lambda i: Point(i["p"])
    by = {}
    for c, g, _ in G.flat: by.setdefault(c, []).append(g)
    area = {c: merge(g) for c, g in by.items()}; none = Polygon(); of = lambda *c: merge([area[k] for k in c if k in area]); road, lanes = of("road", "strip", "white"), of("road", "white", "avenue"); lit = of("road", "strip", "white", "bay").buffer(.05); walk = of("walk", "edge", "bed", "kerb"); wall = STRtree([g for g, _ in T.solids]); near = lambda i: math.dist(i["p"], T.c) < 140
    tracks = merge([LineString([q[:2] for q in p["pts"]]).buffer(.01) for p in read("data/site/traffic.json", {})["paths"]])
    trees = L["plaza_trees"] + L["site_trees"]; doors = [LineString([d["c"], (d["c"][0] + d["n"][0] * 2.2, d["c"][1] + d["n"][1] * 2.2)]).buffer(d["w"] / 2 * .9, cap_style="flat") for d in H.doors]
    for i in trees:                                                                                          # trunks off roads, houses and doors; crowns off the house
        p = at(i)
        if not near(i): continue
        ok(not road.contains(p), "tree on the road", i); ok(H.all.distance(p) > 1.5, "tree at the wall", i); ok(not len(wall.query(p, "dwithin", .3)), "tree in a house", i); b = size(i["id"]); ok(H.all.distance(p) > max(b[:2]) / 2 * i.get("s", 1) * .45, "crown in the house", i); ok(not any(d.distance(p) < .6 for d in doors), "tree before a door", i)
    for i in L["site_parked"]:                                                                               # cars in bays
        if name(i) not in cat or name(i) == "bicycle" or not near(i): continue
        (x0, y0, _), (x1, y1, _) = cat[name(i)]["bbox"]; g = rect(*i["p"], i["rot"], x1 - x0, y1 - y0, (y0 + y1) / 2); bay = min(T.bays, key=lambda b: math.dist(b["p"], g.centroid.coords[0])); b = rect(*bay["p"], bay["rot"], bay["w"] + .5, bay["l"] + .3); ok(b.contains(g), "car outside its bay", i); ok(not of("road").buffer(-.25).intersects(g) or bay["kind"] == "lot" or T.kind == "osm", "car on the lane", i); ok(tracks.distance(g) > .95, "parked car in the way of moving ones", i)
    for i in L["site_street"]:
        if "lamp" in name(i) and near(i): ok(walk.contains(at(i)), "lamp not on the pavement", i); u = math.radians(i["rot"] + 90); ok(lit.contains(Point(i["p"][0] + 3.2 * math.cos(u), i["p"][1] + 3.2 * math.sin(u))), "lamp does not light the road", i)
    for k in ("plaza_furniture", "plaza_plants", "site_scrub", "site_street", "plaza_lights"):
        for i in L[k]:
            if near(i): ok(H.foot.distance(at(i)) > .1, "in the house", k, i); ok(k == "site_street" or not road.contains(at(i)), "on the road", k, i); ok(k == "plaza_lights" or not any(d.distance(at(i)) < .05 for d in doors), "before a door", k, i)
    for k, l in L.items():                                                                                   # everything stands on the ground
        for i in l:
            if near(i) and "umbrella" not in i["id"]: z = G.at(*i["p"]); ok(abs(i["z"] - z) < .06 or "drain" in i["id"], f"{k}: {i['z'] - z:+.2f} m off the ground", i)
    P = [i for i in L["people"]]; ok(len(P) >= 4, "too few people", len(P)); [ok(not road.contains(at(i)), "person on the road", i) for i in P]; people = STRtree([at(i) for i in P]) if P else None; things = [at(i) for i in trees + L["plaza_lights"]]
    for p in things: ok(people is None or not len(people.query(p, "dwithin", .3)), "person in a thing", p)
    beds = merge([b["poly"] for b in T.beds]); ok(beds.intersection(of("road", "lot", "bay", "drive")).area < .05, "bed on a road"); ok(all(beds.distance(Point(d["c"][0] + d["n"][0], d["c"][1] + d["n"][1])) > .4 for d in H.doors), "bed before a door")
    from eye import before, corners, seen, TALL, WIDE
    e = T.eye; C, F = corners(H), before(H)
    for a, sky in ((WIDE, (.15, .25)), (4 / 3, (.15, .25)), (TALL, (.15, .40))):                             # the whole house, the ground in front of it, the roof line neither at the edge nor in the middle
        q, w = seen(e["eye"], e["look"], e["fov"], C, a); g, wg = seen(e["eye"], e["look"], e["fov"], F, a); up = (1 - q[:, 1].max()) / 2; ok(np.abs(q).max() <= 1 and w.min() > 0, f"opening view cuts the house at {a:.2f}: {np.abs(q).max(0)}"); ok(g[wg > .5][:, 1].min() > -1, f"opening view: no ground in front of the house at {a:.2f}"); ok(sky[0] <= up <= sky[1], f"opening view: {up:.0%} of the height above the roof line at {a:.2f}")
    high = [i for i in trees if size(i["id"])[2] * i.get("s", 1) > 4]; ok(not any(T.air.contains(at(i)) for i in high), "high tree in the opening view"); ok(sum(T.air.intersection(h["poly"]).area for h in T.houses) < .5, "house in the opening view")
    W = read("data/site/walk.json", {}); g = W["grid"]; z = np.array(g["z"], float); ok(z.shape == (g["ny"], g["nx"]), "walk.json: size"); m = max(abs(z[j, i] - G.at(g["x0"] + i, g["y0"] + j)) for i in range(0, g["nx"], 9) for j in range(0, g["ny"], 7) if not H.foot.buffer(.2).contains(Point(g["x0"] + i, g["y0"] + j))); ok(m < .011, f"walk.json: {m:.3f} m off the ground")
    J = read("data/site/traffic.json", {})
    for p in J["paths"]: q = np.array(p["pts"]); ok(len(q) == p["len"] / p["ds"] + 1, "path length", p["id"]); s = [Point(v[:2]) for v in q if math.dist(v[:2], T.c) < 140]; ok(all(lanes.contains(v) for v in s), "traffic beside the road", p["id"])
    for i, a in enumerate(J["vehicles"]):
        for b in J["vehicles"][:i]: ok(a["path"] != b["path"] or abs(a["s"] - b["s"]) > (a["len"] + b["len"]) / 2 + 2, "two cars start in one place", a["path"], a["s"], b["s"])
    ok(len(J["paths"]) >= 2 and len(J["vehicles"]) >= 4, "traffic"); print(f"  {H.id}: {n[0] - len(bad)} of {n[0]} checks passed; " + ", ".join(f"{k} {len(v)}" for k, v in L.items()))
    for b in bad[:12]: print("   FAIL", b[:230])
    return len(bad)


def guard():
    """without a building the stages must not write: tried in a throw-away folder, where a guard that fails could do no harm"""
    code = "import sys; sys.path.insert(0, sys.argv[1]); import base; base.HOME = base.ROOT\ntry: base.save('data/x.json', '{}')\nexcept SystemExit: raise SystemExit(0)\nraise SystemExit(1)"
    with tempfile.TemporaryDirectory() as t: r = subprocess.run([sys.executable, "-c", code, str(HERE)], env={**os.environ, "SHOWCASE_ROOT": t}, capture_output=True, text=True); return r.returncode == 0 and not list(Path(t).iterdir())


def unsaid(run):
    """nobody has said where street and parking lot are: they follow the main door"""
    code = "import sys, json; sys.path.insert(0, %r); from base import House, building; B = building()\nfor site in json.loads(sys.argv[1]): H = House({**B, 'site': site}); print(H.main['side'], *H.street, *H.parking or '-')" % str(HERE)
    with tempfile.TemporaryDirectory() as t:
        from sample import sample; root = sample(Path(t) / "box", "box"); back = next(d["c"] for f in json.loads((root / "data/plan/L00.json").read_text())["facade"] for d in f["doors"] if d["kind"] == "single")
        r = run(root, "-c", code, json.dumps([dict(street=["S"], parking=["E"]), dict(street=None, parking=None), dict(street=None, parking=None, entrance=back), dict(), dict(street=["N", "E"], parking=None), dict(street=["S"], parking=[])]))
    good = "S S E|S S E|N N E|S S -|S N E W|S S -"; have = "|".join(r.stdout.split("\n")[:-1]); print("  street and parking follow the main door:", "ok" if have == good else f"FAIL {have} instead of {good} {r.stderr[-300:]}"); return have == good


def files(root): return {str(f.relative_to(root)): f.read_bytes() for d in ("data/instances", "data/site", "assets/geo", "work/site") for f in sorted((root / d).glob("*")) if f.is_file()}


def main():
    a = sys.argv[1:]; run = lambda root, *q: subprocess.run([sys.executable, *map(str, q)], env={**os.environ, "SHOWCASE_ROOT": str(root)}, capture_output=True, text=True)
    if "--here" in a: raise SystemExit(1 if check() else 0)
    fails = 0 if guard() else 1; print("  writes only into a building's folder:", "ok" if not fails else "FAIL"); sys.path.insert(0, str(HERE)); fails += not unsaid(run)
    for shape in [q for q in a if q[0] != "-"] or ("box", "ell", "slant", "low", "tower", "map"):
        with tempfile.TemporaryDirectory() as t:
            root = Path(t) / shape; sys.path.insert(0, str(HERE)); from sample import as_map, sample
            as_map(sample(root, "box", kind="osm", parking=("N",))) if shape == "map" else sample(root, shape); steps = ("things",) + (("ground", "houses") if "--mesh" in a else ()); one = None
            for turn in (0, 1):                                                                              # twice: the same input gives the same files
                for s in steps:
                    r = run(root, HERE / "run.py", "--only", s)
                    if r.returncode: print(r.stdout[-600:], r.stderr[-1500:]); fails += 1
                two = files(root); same = one is None or one == two; one = two
            if not same: fails += 1; print("   FAIL not reproducible")
            r = run(root, __file__, "--here"); print(r.stdout.rstrip(), r.stderr[-1500:]); fails += r.returncode != 0
    print("ok" if not fails else f"{fails} failed"); raise SystemExit(1 if fails else 0)


if __name__ == "__main__": main()
