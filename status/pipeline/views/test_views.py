#!/usr/bin/env python3
"""Checks the stage `views` by numbers: python3 status/pipeline/views/test_views.py [hadas5 box ell slant low tower]   (20 to 40 s each: it runs `site` first, without models)
or for a finished building: SHOWCASE_ROOT=buildings/ID python3 status/pipeline/views/test_views.py --here

Looks at the written files: whole house in the picture on a wide screen and on a phone, nothing in front of the lens, cameras indoors on free floor, walks through real doors, every text in both languages, the same files twice.
"""
import json, os, shutil, subprocess, sys, tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent; PLOT = HERE.parent / "plot"; TRUTH = HERE.parents[2] / "buildings/hadas5"


def check():
    """runs with SHOWCASE_ROOT set"""
    sys.path.insert(0, str(HERE)); import numpy as np
    from sight import Around, Floor, House, LineString, Point, Sky, TALL, WIDE, ang, before, corners, curve, merge, poly, read, seen
    H = House(); A = Around(H); S = read("data/shots.json"); T = read("data/tours.json"); B = read("data/building.json"); P, near = corners(H), before(H, 3.0); sky = Sky(H.B, H.bearing); bad, n = [], [0]
    def ok(c, *text):
        n[0] += 1
        if not c: bad.append(" ".join(str(t) for t in text))
    def both(d, what): ok(all(isinstance(d.get(k), str) and d[k].strip() for k in ("en", "he")), "text missing in a language:", what, d)
    fl = {l["id"]: Floor(H, l) for l in H.levels if H.plans[l["plan"]]}; shots = {k: v for k, v in S.items() if k[0] != "_"}; ground = H.ground["ffl"]
    def stands(p, lv, d, what): F = fl[lv]; q = Point(p); ok(F.out.contains(q) and (F.stop.is_empty or F.stop.distance(q) > d) or lv == H.ground["id"] and H.foot.distance(q) > .2, f"{what}: no room for a person at {p[0]:.2f} {p[1]:.2f}, {F.stop.distance(q):.2f} m")
    ok(next(iter(shots)) == B["start"], "the first view is not the opening view"); need = {"opening", "aerial_day", "aerial_dusk", "top"}; ok(need <= set(shots), "views missing:", need - set(shots))
    for k, v in shots.items():
        ok(v["group"] in ("street", "air", "inside") and v["title_he"] and v["title_en"] and 20 < v["fov"] < 100 and 4 < v["time"] < 24, "shot", k, v); ok(np.linalg.norm(np.subtract(v["eye"], v["look"])) > 1, "looks at itself", k)
        if v["group"] == "inside": F = fl[v["level"]]; stands(v["eye"][:2], v["level"], .28, k); ok(1.2 < v["eye"][2] - F.z < 2.1, "height of the eye", k); r = F.rays(np.array(v["eye"][:2]), np.array([ang((v["look"][0] - v["eye"][0], v["look"][1] - v["eye"][1]))]))[0][0]; ok(r > 1.4, f"{k}: a wall {r:.1f} m in front of the lens"); continue
        ok(k in ("roof",) or not A.inside(v["eye"], .8), "stands in something", k)
        if k in ("opening", "aerial_dusk", "aerial_day", "front", "rear"):
            for a, sky_ in ((WIDE, (.15, .25)), (4 / 3, (.15, .25)), (TALL, (.15, .40))):                    # the whole house, 3 m of ground before it, the roof line not at the edge and not in the middle
                q, w = seen(v["eye"], v["look"], v["fov"], P, a); g, wg = seen(v["eye"], v["look"], v["fov"], near, a); up = (1 - q[:, 1].max()) / 2; ok(np.abs(q).max() < 1.0 and w.min() > 0, f"{k}: the house is cut off at {a:.2f}: {np.abs(q).max(0).round(2)}"); ok(g[wg > .5][:, 1].min() > -1, f"{k}: no ground in front of the house at {a:.2f}"); ok(sky_[0] <= up <= sky_[1], f"{k}: {up:.0%} of the height above the roof line at {a:.2f}")
            h = A.hidden(v["eye"]); ok(h < (.12 if k == "opening" else .4), f"{k}: {h:.0%} of the façade is hidden")
    if "opening" in shots: e = shots["opening"]["eye"]; ok(1.4 < e[2] - ground < 3.2, "opening view: height of the eye", e); ok(H.all.distance(Point(e[:2])) > 9, "opening view: too near")
    offices = {o["id"]: o for o in (lambda O: O if isinstance(O, list) else O.get("offices", []))(read("data/offices.json", []))}; lev = {l["id"] for l in H.levels}; out = Floor.outside(next(iter(fl.values())))
    for l in H.levels:
        if l["role"] == "office" and any(o["level"] == l["id"] for o in offices.values()): ok(any(v.get("level") == l["id"] and v.get("office") and v["out"] for v in shots.values()), "no view out of an office on", l["id"])
    for t in T["tours"]:
        for k in ("name", "about"): both({"en": t[f"{k}_en"], "he": t[f"{k}_he"]}, t["id"])
        ok(t["steps"] and t["steps"][0].get("cut"), "tour does not begin with a cut", t["id"])
        for s in t["steps"]:
            i = f"{t['id']}/{s['id']}"; both(s, i); both({"en": s["title_en"], "he": s["title_he"]}, i); ok(4 <= s["dur"] <= 30 and 4 < s["time"][0] <= s["time"][1] < 24, "time", i); ok(all(q in offices for q in [s.get("office")] if q), "office unknown", i); ok(all(q in lev for q in [s.get("under"), (s.get("set") or {}).get("level")] if q), "storey unknown", i)
            for k in s["track"] if isinstance(s["track"], list) else [s["track"]]:
                if k["kind"] == "keys": ok(not any(A.inside(p, .5) for p in curve(k["keys"], 40)[:, :3]), "the camera flies through something", i); ok(all(np.linalg.norm(np.subtract(q["eye"], q["look"])) > 1 for q in k["keys"]), "looks at itself", i)
                if k["kind"] == "arc": M = [(k["c"][0] + r * np.cos(np.radians(a)), k["c"][1] + r * np.sin(np.radians(a)), z) for a, r, z in zip(np.linspace(*k["a"], 30), np.linspace(*k["r"], 30), np.linspace(*k["z"], 30))]; ok((s.get("set") or {}).get("cutaway") or not any(A.inside(p, 1.0) for p in M), "the camera flies through something", i)
                if k["kind"] == "walk":
                    q = [p for p in k["pts"] if isinstance(p, list)]
                    for p in q: stands(p, k["level"], .28, i)
                    for a, b in zip(q, q[1:]): F = fl[k["level"]]; w = F.way(a, b, None if F.out.contains(Point(a)) and F.out.contains(Point(b)) else out); ok(w is not None, "no way on foot", i, a, b); ok(w is None or w < 1.9 * np.hypot(a[0] - b[0], a[1] - b[1]) + 2, f"a long way round ({w})", i)
    x0, y0, x1, y1 = B["extent"]["box"]; ok(all(x0 - .01 <= x <= x1 + .01 and y0 - .01 <= y <= y1 + .01 for x, y, _ in P), "extent"); names = dict(zip(("North", "North-east", "East", "South-east", "South", "South-west", "West", "North-west"), range(0, 360, 45)))
    for s in B["sides"]: ok(s["en"] in names and abs((names[s["en"]] - s["bearing"] + 180) % 360 - 180) <= 22.6, "direction", s)
    for f in B["facts"] + B["about"]["plans"] + B["about"]["survey"] + B["about"]["assumed"] + [B["about"]["lead"], B["about"]["legal"], B["name"]]: both(f, "building.json")
    for o in offices.values(): ok(o.get("views") or not o.get("facades"), "office without a window view", o["id"])
    W = B["place"].get("town"); ok(W and len(W["share"]) == 4 and all(0 <= v <= .8 for v in W["share"]) and max(W["share"]) > .05 and 2.5 < W["top"] < 60, "building.json: the houses that the glass mirrors:", W)
    print(f"  {H.id}: {n[0] - len(bad)} of {n[0]} checks passed; {len(shots)} views, {len(T['tours'])} tours, {sum(len(t['steps']) for t in T['tours'])} steps, dusk {sky.dusk:.2f}")
    for b in bad[:16]: print("   FAIL", b[:260])
    return len(bad)


def main():
    a = sys.argv[1:]
    if "--here" in a: raise SystemExit(1 if check() else 0)
    fails = 0; run = lambda root, *q: subprocess.run([sys.executable, *map(str, q)], env={**os.environ, "SHOWCASE_ROOT": str(root)}, capture_output=True, text=True); names = ("data/shots.json", "data/tours.json", "data/building.json", "data/offices.json")
    for shape in [q for q in a if q[0] != "-"] or (["hadas5"] if TRUTH.is_dir() else []) + ["box"]:
        with tempfile.TemporaryDirectory() as t:
            root = Path(t) / shape
            if shape == "hadas5": shutil.copytree(TRUTH / "truth/data", root / "data"); shutil.copy(TRUTH / "building.json", root)
            else: sys.path.insert(0, str(PLOT)); from sample import sample; sample(root, shape)
            files = []
            for turn in range(2):
                for f in (PLOT / "run.py", "--only", "things"), (HERE / "run.py",):
                    if turn and "--only" in f: continue
                    r = run(root, *f)
                    if r.returncode: print(r.stdout[-600:], r.stderr[-1800:]); fails += 1
                files.append([(root / f).read_bytes() if (root / f).exists() else b"" for f in names])
            if files[0] != files[1]: fails += 1; print("   FAIL not reproducible")
            r = run(root, __file__, "--here"); print(r.stdout.rstrip(), r.stderr[-1800:]); fails += r.returncode != 0
    print("ok" if not fails else f"{fails} failed"); raise SystemExit(1 if fails else 0)


if __name__ == "__main__": main()
