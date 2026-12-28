#!/usr/bin/env python3
"""Checks the stage `shell` on invented houses, about 15 s each: python3 status/pipeline/shell/test_shell.py [box ell slant low tower]      (default: box slant)
or a finished building by its files:                          SHOWCASE_ROOT=buildings/ID python3 status/pipeline/shell/test_shell.py --here

The houses come from plot/sample.py (ground floor set back below the storeys, corners at any angle, no roof drawn); one storey gets rooms without furniture, without windows and without an entrance: what the
rules add there is measured, then every file is checked: materials that exist, no faces of two materials in one plane, no gap between storeys, nothing outside the plan, triangles, instances that stand in rooms."""
import json, math, os, shutil, subprocess, sys, tempfile, time
from pathlib import Path

HERE = Path(__file__).resolve().parent; PIPE = HERE.parent


def rooms(root):
    """a storey as a first sketch would show it: rooms and doors, no windows, no furniture; one pan is turned the wrong way"""
    f = root / "data/plan/L01.json"; P = json.loads(f.read_text()); O = P["outline"]; x0, y0 = min(p[0] for p in O), min(p[1] for p in O); q = lambda a, b, c, d: [[round(x0 + a, 3), round(y0 + b, 3)], [round(x0 + c, 3), round(y0 + b, 3)], [round(x0 + c, 3), round(y0 + d, 3)], [round(x0 + a, 3), round(y0 + d, 3)]]
    P["inner"] = None; P["facade"] = []; r = lambda i, k, n, *a: dict(id=i, kind=k, name_en=n, name_he=n, poly=q(*a)); w = lambda i, k, a, b, c, d, t=.15: dict(id=i, kind=k, a=[x0 + a, y0 + b], b=[x0 + c, y0 + d], t=t)
    d = lambda i, wall, x, y, n, k="single", wide=.9: dict(id=i, kind=k, wall=wall, c=[x0 + x, y0 + y], w=wide, h=2.1, hinge=[x0 + x - wide / 2, y0 + y], open_to=[x0 + x - wide / 2, y0 + y + n * wide])
    from shapely.geometry import Polygon
    P["inner"] = [[round(v, 3) for v in p] for p in list(Polygon(O).buffer(-.3, join_style=2).exterior.coords)[:-1]]
    k = max(range(len(O)), key=lambda i: math.dist(O[i], O[(i + 1) % len(O)])); a, b = O[k], O[(k + 1) % len(O)]; v = [(b[i] - a[i]) / math.dist(a, b) for i in (0, 1)]; at = lambda t, o: [round(a[0] + (b[0] - a[0]) * t + v[1] * o, 4), round(a[1] + (b[1] - a[1]) * t - v[0] * o, 4)]
    P["outline"] = O[:k + 1] + [at(.35, 0), at(.35, .05), at(.7, .05), at(.7, 0)] + O[k + 1:]; P["slab"] = dict(outer=P["outline"], holes=(P.get("slab") or {}).get("holes", []))       # drawn walls of 35 and 30 cm in one front: several pieces outside, one line inside
    P["rooms"] = [r("L01-01", "office", "Office 1", .3, .3, 10.9, 6.7), r("cor", "corridor", "Corridor", .3, 6.85, 14, 8.6), r("m", "wc_m", "WC men", .3, 8.75, 3.3, 13), r("f", "wc_f", "WC women", 3.45, 8.75, 7.2, 13), r("a", "wc_acc", "WC accessible", 7.35, 8.75, 9.4, 10.9), r("st", "stairs", "Stairs", 11.05, .3, 14, 6.7)]
    P["walls"] = [w("w1", "demising", 0.3, 6.775, 14.1, 6.775), w("w2", "demising", 10.975, .3, 10.975, 6.7), w("w3", "core", 14.1, .3, 14.1, 8.7, .2), w("w4", "wc", .3, 8.675, 14, 8.675), w("w5", "wc", 3.375, 8.75, 3.375, 13), w("w6", "wc", 7.275, 8.75, 7.275, 13), w("w7", "wc", 9.475, 8.75, 9.475, 11), w("w8", "wc", .3, 13.075, 9.5, 13.075), w("w9", "wc", 7.35, 10.975, 9.4, 10.975)]
    P["doors"] = [d("d1", "w1", 5, 6.775, -1, wide=1.0), d("d2", "w4", 1.8, 8.675, 1), d("d3", "w4", 5.2, 8.675, 1), d("d4", "w4", 8.4, 8.675, 1), d("d5", "w1", 12.5, 6.775, -1, wide=1.0)]
    P["rooms"].append(dict(r("ll", "lobby", "Lift lobby", 0, 0, 1, 1), poly=[[round(x0 + u, 3), round(y0 + v, 3)] for u, v in ((9.6, 8.8), (11.6, 8.8), (11.6, 9.9), (11.8, 9.9), (11.8, 8.8), (13.9, 8.8), (13.9, 11), (11.8, 11), (11.8, 9.98), (11.6, 9.98), (11.6, 11), (9.6, 11))]))      # two halves with 8 cm between them, as a badly read drawing has them
    P["elevators"] = [dict(id=i, shaft=q(u, 11.2, u + 1.8, 13), car=q(u + .1, 11.3, u + 1.7, 12.9), door=q(u + .4, 11.1, u + 1.4, 11.1)[:2]) for i, u in (("E1", 9.6), ("E2", 12.0))]
    P["stairs"] = [dict(id="st", poly=q(11.05, .3, 14, 6.7), landing=q(11.05, .3, 14, 2.38), rails=[[[round(x0 + u, 3), round(y0 + v, 3)] for u, v in ((13.93, 6), (13.93, .37), (11.12, .37), (11.12, 6))]], flights=[dict(risers=10, up=[0, n], treads=[q(u, y + n * .28 * i, u + 1.35, 0)[:2] for i in range(10)]) for u, y, n in ((12.65, 4.9, -1), (11.05, 2.38, 1))])]
    P["slab"]["holes"] = [*P["slab"]["holes"], q(11.05, .3, 14, 4.9)]; f.write_text(json.dumps(P))
    f = root / "data/offices.json"; f.write_text(json.dumps([dict(id="L01-01", level="L01", index=1, name_en="Office 1", name_he="משרד 1", area=67.8, poly=P["rooms"][0]["poly"], entry=P["doors"][0]["c"], layout_default="open")]))
    f = root / "data/levels.json"; J = json.loads(f.read_text()); J["levels"] = [l for l in J["levels"] if l["role"] != "roof"]
    for l in J["levels"]: l.setdefault("facade", "ground" if l["role"] == "ground" else "typ")
    f.write_text(json.dumps(J)); g = root / "data/plan/L00.json"; P = json.loads(g.read_text())
    for e in P["facade"]: e["doors"] = []
    g.write_text(json.dumps(P))
    # a car park below the house, which goes on below the yard behind it
    x1, y1 = max(p[0] for p in P["outline"]), max(p[1] for p in P["outline"]); x0, y0 = min(p[0] for p in P["outline"]), min(p[1] for p in P["outline"]); box = lambda d: [[x0 + d, y0 + d], [x1 - d, y0 + d], [x1 - d, y1 + 9 - d], [x0 + d, y1 + 9 - d]]
    P.update(level="B01", outline=box(0), inner=box(.3), facade=[], rooms=[dict(id="B01-parking", kind="parking", name_en="Car park", name_he="חניון", poly=box(.3))], walls=[], doors=[], fixtures=[], slab=dict(outer=box(0), holes=[])); (g.parent / "B01.json").write_text(json.dumps(P))
    J["levels"].insert(0, dict(id="B01", ffl=-3.2, h=3.2, role="basement", plan="B01", facade="basement", name_he="מרתף", name_en="Basement")); f.write_text(json.dumps(J))


def check():
    """runs with SHOWCASE_ROOT set"""
    sys.path[:0] = [str(HERE), str(PIPE / "lib"), str(PIPE / "building")]; import numpy as np, planes, plans; from shapely.geometry import LineString, Point, Polygon; from shapely.ops import unary_union
    root = plans.ROOT; bad, n = [], [0]; L = plans.levels(); LIB = json.loads((root / "data/materials.json").read_text()); LIB = LIB.get("materials", LIB); CAT = json.loads((root / "data/furniture.json").read_text()); CAT = CAT.get("items", CAT)
    def ok(c, *text):
        n[0] += 1
        if not c: bad.append(" ".join(str(t) for t in text))
    # ---- what the rules add to a plan
    for p in plans.plans("ground", "office"):
        P = plans.load_level(p); role = plans.level(p)["role"]; rule = [f for f in P["facade"] if f.get("src") == "rule"]
        for f in P["facade"]:
            W = sorted((w["s0"], w["s1"]) for w in f["windows"]); l = math.dist(f["a"], f["b"]); ok(all(a >= -.01 and b <= l + .01 for a, b in W) and all(b[0] > a[1] for a, b in zip(W, W[1:])), p, f["id"], "windows overlap or stand beside the wall", W); ok(all(w["sill"] < w["head"] for w in f["windows"]), p, f["id"], "sill above head")
        if role == "ground": ok(any(f["doors"] for f in P["facade"]) or P["doors"], p, "nobody can enter")
        if rule: ok(any(f["windows"] or f["kind"] == "curtain" for f in rule), p, "no windows by rule")
        for r in P["rooms"]:
            if not r["kind"].startswith("wc") or plans.area(r["poly"]) < 1.2: continue
            g = Polygon(r["poly"]).buffer(.03); F = [f for f in P["fixtures"] if g.contains(Point(f["p"]))]; K = [f["id"] for f in F]; ok(any(k.startswith("wc_pan") for k in K) and any(k.startswith("basin") for k in K), p, r["id"], "WC without pan or basin", K)
            H = [f for f in F if f["id"] in ("wc_pan", "wc_pan_acc", "urinal", "basin_counter", "basin_acc")]; ok(all(math.dist(a["p"], b["p"]) > .45 for i, a in enumerate(H) for b in H[:i]), p, r["id"], "pieces stand in each other")
            for f in H: t = math.radians(f["rot"]); q = LineString([f["p"], (f["p"][0] + math.sin(t) * .6, f["p"][1] - math.cos(t) * .6)]); ok(not g.buffer(-.06).contains(q), p, r["id"], f["id"], "does not hang on a wall", f["p"])
    # ---- hand rails: every bracket ends at the wall beside it, also where the stairs stand at an outer wall
    import types; way = sys.path[:]; import interior, interior_core as ic; sys.path[:] = way; tube = ic.tube; no = lambda *a, **k: None
    for p in plans.plans("ground", "office"):
        lv = interior.plain(p); far = []; part = types.SimpleNamespace(quad=no, box=no, cyl=no, beam=no); ic.tube = lambda t, path, r, *a: far.append(math.dist(path[0][:2], path[-1][:2])) if r == .007 else None
        for d in lv.P.get("stairs", []): ic.rails(types.SimpleNamespace(L=lv, core=part, ceil=part, on=no), ic.Stair(d, lv.h), d)
        ic.tube = tube; ok(not any(d.get("rails") for d in lv.P.get("stairs", [])) or far and max(far) < .26, p, "hand rail held by a wall far away:", sorted({round(f, 2) for f in far})[-4:])
    # ---- the files
    G = root / "assets/geo"; files = sorted(f for f in G.glob("bld_*.glb") if "_int_" not in f.name); names = {l["facade"] for l in L if l.get("facade")}; want = {f"bld_facade_{q}.glb" for q in names} | {f"bld_{p}.glb" for p in plans.plans()} | {"bld_exterior.glb"}; ok(want <= {f.name for f in files}, "files missing:", sorted(want - {f.name for f in files}))
    out = {p: Polygon(plans.load_level(p)["outline"]).buffer(0) for p in plans.plans("ground", "office", "basement")}; wide = unary_union(list(out.values()))
    for f in files:
        if f.name not in want: continue
        m = planes.Model(str(f)); mats = {q["name"] for q in m.js["materials"]}; ok(not mats - set(LIB), f.name, "materials unknown:", sorted(mats - set(LIB))); ok(len(m.P) < 120000, f.name, len(m.P), "triangles"); V = m.P.reshape(-1, 3); ok(np.isfinite(V).all(), f.name, "numbers")
        twin = [r for r in planes.apart(str(f), .0025, 12, dry=True) if r[2] > 25]; ok(len(twin) < 4, f.name, len(twin), "pairs of faces in one plane", twin[:3])
        x0, x1, y0, y1 = V[:, 0].min(), V[:, 0].max(), -V[:, 2].max(), -V[:, 2].min(); b = wide.bounds; ok(x0 > b[0] - 3.2 and y0 > b[1] - 3.2 and x1 < b[2] + 3.2 and y1 < b[3] + 3.2, f.name, "stands far outside the plan", (round(x0, 2), round(y0, 2), round(x1, 2), round(y1, 2)))
        if f.name == "bld_exterior.glb" and any(l["role"] == "basement" for l in L): ok(V[:, 1].min() > -.31, f.name, "hangs from the ceiling of the basement", round(float(V[:, 1].min()), 3))
        if f.name.startswith("bld_facade_") and not f.name.endswith("_roof.glb"): l = next(l for l in L if f"bld_facade_{l['facade']}.glb" == f.name); h = l["h"] - (.30 if l["role"] == "basement" else 0); ok(abs(V[:, 1].max() - h) < .02 and V[:, 1].min() < .005, f.name, "does not fill its storey:", round(float(V[:, 1].min()), 3), round(float(V[:, 1].max()), 3), "of", h)
    # ---- from inside there is a wall or a window at every place of the outer line: plaster for each piece of the front, however it steps
    plaster = 0
    for l in {l["facade"]: l for l in L if l.get("facade") and l["role"] in ("ground", "office")}.values():
        P = plans.load_level(l["id"]); m = planes.Model(str(G / f"bld_facade_{l['facade']}.glb")); mats = m.js["materials"]; kind = {q["name"]: bool(q.get("doubleSided")) or "glass" in q["name"] for q in mats}; soft = np.array([kind[k] for k in m.M]); ring = P["inner"]; A, e1, e2 = m.P[:, 0], m.P[:, 1] - m.P[:, 0], m.P[:, 2] - m.P[:, 0]; hole = []; N = 0
        for a, b in zip(ring, ring[1:] + ring[:1]):
            w = math.dist(a, b); u = np.subtract(b, a) / max(w, 1e-9)
            for s in np.arange(.5, w - .4, .45):
                for z in (.5, 1.5, 2.6):
                    N += 1; p = np.add(a, u * s) + np.array([-u[1], u[0]]) * .3; o, d = np.array([p[0], z, -p[1]]), np.array([u[1], 0, u[0]]); q = np.cross(d, e2); det = (e1 * q).sum(1); k = np.abs(det) > 1e-9; det = np.where(k, det, 1); t = o - A; U = (t * q).sum(1) / det; r = np.cross(t, e1); V = (r @ d) / det; T = (e2 * r).sum(1) / det
                    k &= (U >= -1e-6) & (V >= -1e-6) & (U + V <= 1 + 1e-6) & (T > .01) & (T < 1.2); i = np.flatnonzero(k)
                    if not len(i) or not (soft[i[T[i].argmin()]] or m.n[i[T[i].argmin()]] @ d < 0): hole.append([round(float(v), 2) for v in (*np.add(a, u * s), z)])
        ok(N > 50 and not hole, l["id"], f"no wall inside at {len(hole)} of {N} places:", hole[:4])
        # no piece of that plaster is seen from two rooms, whichever storey stands behind this front: every corner takes the lamps of the room before it (the walls between offices end here too)
        i = [k for k, name in enumerate(m.M) if name == "plaster_white" and abs(m.n[k][1]) < .5]; T = m.P[i]; T = T + (T.mean(1, keepdims=True) - T) * .04 + m.n[i][:, None] * .04; T = np.stack([T[..., 0], -T[..., 2]], -1); twice = []
        for k in (k for k in L if k.get("facade") == l["facade"]):
            R = [(r["id"], Polygon(r["poly"]).buffer(0)) for r in plans.load_level(k["plan"])["rooms"]]; at = lambda p: {name for name, g in R if g.contains(Point(p))}
            twice += [(k["id"], *sorted(q), t.mean(0).round(1).tolist()) for t in T for q in [set.union(*map(at, t))] if len(q) > 1]
        plaster += len(i); ok(not twice, l["id"], f"{len(twice)} pieces of the outer wall belong to two rooms:", twice[:3])
    ok(plaster, "no plaster on the inside of any front")
    for f in sorted((root / "data/instances").glob("bld_*.json")):
        I = json.loads(f.read_text())["items"]; odd = sorted({i["id"] for i in I if not ((root / i["id"]).exists() if "/" in i["id"] else i["id"] in CAT)}); ok(not odd, f.name, "unknown pieces:", odd[:5]); ok(all(wide.buffer(3).contains(Point(i["p"][:2])) for i in I), f.name, "pieces outside the building")
    Q = dict(walls=[dict(id="w", a=[0, 0], b=[5, 0], t=.2)], doors=[dict(id="d", wall="w", c=[1, 0], w=1.0)], stairs=[dict(rails=[[[.6, .175], [4, .175], [4, 2]], [[3, .9], [3, 2]]])]); plans.clear(Q); R = Q["stairs"][0]["rails"]; ok(len(R) == 2 and np.allclose(R[0], [[1.56, .175], [4, .175], [4, 2]]) and np.allclose(R[1], [[3, .9], [3, 2]]), "a handrail runs across a door", R)
    # ---- the stairs come up through the roof: nothing lies above the steps, neither in a roof made by rule nor where the drawn opening reaches 8 cm under a wall; the way out does not lead across the opening
    import roof, rooftop; P, l, z = rooftop.roof(); st = [Polygon(h) for h in P["slab"]["holes"]]; ok(len(st) == len(P["stairs"]) > 0, "roof: no opening for the stairs", st); ok(all(Point(d["c"]).distance(h) > .6 for d in P["doors"] for h in st), "roof: a door opens above the stairs")
    T = plans.load_level(rooftop.tops()[0]["plan"]); ok(np.allclose([Polygon(a).symmetric_difference(b).area for a, b in zip(rooftop.arrivals({**T, "slab": {}}), st)], 0, atol=.75), "roof: opening made from the steps alone")
    f = root / f"data/plan/{l['plan']}.json"; f.write_text(json.dumps({**P, "stairs": [], "slab": {**P["slab"], "holes": []}})); Q = rooftop.roof()[0]; f.unlink(); ok(len(Q["stairs"]) == len(Q["slab"]["holes"]) == len(st) and any("come up" in a for a in Q["assumed"]), "roof: a drawing without the stairs below its stair house closes them", len(Q["stairs"]))
    def lid(P, h):
        keep = roof.roof; roof.roof = lambda: (P, l, z); R = roof.Roof(); R.surfaces(); R.inside(); roof.roof = keep; c = Point(*h.centroid.coords[0]).buffer(.2)
        return sorted({n for n, p in R.K.parts.items() for b in p.b.values() if len(b["p"]) for t in np.concatenate(b["p"])[np.concatenate(b["i"]).reshape(-1, 3)] if np.ptp(t[:, 2]) < .01 and min(abs(t[0, 2]), abs(t[0, 2] - z)) < 1 and Polygon(t[:, :2]).intersects(c)})
    for h in st:
        x0, y0, x1, y1 = h.bounds; far = {**P, "slab": {**P["slab"], "holes": [[[x0 - .08, y0], [x1, y0], [x1, y1], [x0 - .08, y1]]]}}
        for q, name in ((P, "by rule"), (far, "8 cm under a wall")): lies = lid(q, h); ok(not lies, f"roof, opening {name}: something lies above the stairs:", lies)
    # ---- inside the stair houses: a lamp above the last landing, and no plaster above their own ceiling (one strip of the light map for both sides of the roof would let the daylight in)
    import facade; R = roof.Roof(); R.inside(); dark = [r["id"] for h in R.H for r in h["rooms"] if r["kind"] == "stairs" and any(Polygon(r["poly"]).distance(Point(d["c"])) < .5 for d in P["doors"]) and not any(Polygon(r["poly"]).contains(Point(i["c"][:2])) for i in R.lamps)]
    ok(R.H and not dark, "roof: stair houses without a lamp:", dark); low = min(h["h"] for h in R.H); top = max(q[:, 2].max() for p in facade.heads("roof", facade.Look())[1].parts.items() if "proxy" not in p[0] for k, b in p[1].b.items() if "plaster_white" in str(k) for q in b["p"]); ok(top < low - .25, "roof: plaster above the ceiling of the stair houses, up to", top)
    two = unary_union([Polygon([(0, 0), (4, 0), (4, 4), (0, 4)]), Polygon([(5, 0), (7, 0), (7, 2), (5, 2)])]); ok(abs(Polygon(rooftop.ring(two)).area - 16) < 1e-9, "roof: a house with a narrow neck, whose inner line falls apart")
    # ---- a wall on the roof that closes no room (a drawing not read to the end) stands there as a plain block
    keep = rooftop.roof; P, l, rest = keep(); free = Polygon(P["outline"]).buffer(-1.5).difference(unary_union([h["poly"].buffer(1) for h in rooftop.houses(P, 2.9)])); x, y = free.representative_point().coords[0]
    rooftop.roof = lambda: ({**P, "walls": [*P["walls"], dict(id="alone", kind="ext_solid", a=[x - 3, y], b=[x + 3, y], t=.2, h=2.7)]}, l, rest); K = facade.heads("roof", facade.Look())[1]; rooftop.roof = keep
    V = np.concatenate([q for p in K.parts.values() for b in p.b.values() for q in b["p"]]); V = V[(abs(V[:, 0] - x) < 3.01) & (abs(V[:, 1] - y) < .11)]; ok(len(V) and abs(np.ptp(V[:, 0]) - 6) < .02 and abs(V[:, 2].max() - 2.7) < .02, "a wall that stands alone on the roof is not built")
    # ---- lamps below balconies: each one that glows stands in a row that tells the viewer what it lights, on the storey below it; what is more than the six rows of the viewer is built without lamps
    import decks; own = [plans.load_level(q) for q in plans.plans("office")]; seen = plans.load_level
    def glows(name, wide=0):
        """lamps in the soffits of a façade of offices whose storeys all have the same balconies: `wide` of 3 m, 4 m apart, along the longest side"""
        def with_(p):
            P = seen(p); O = P["outline"]
            if plans.level(p)["role"] != "office" or not wide: return P
            i = max(range(len(O)), key=lambda i: math.dist(O[i], O[(i + 1) % len(O)])); a, b = np.array(O[i]), np.array(O[(i + 1) % len(O)]); u = (b - a) / math.dist(a, b); n = np.array([u[1], -u[0]]); at = lambda s, d: [round(float(v), 4) for v in a + u * s + n * d]
            return {**P, "rooms": [r for r in P["rooms"] if not r["kind"].startswith("balcony")] + [dict(id=f"b{k}", kind="balcony", poly=[at(1 + 4 * k, 0), at(1 + 4 * k, 1.6), at(4 + 4 * k, 1.6), at(4 + 4 * k, 0)]) for k in range(wide)]}
        facade.load_level = with_
        try:
            K = facade.planned(name, facade.facades()[name], facade.Look()); K.spare = decks.spare(name); K = K.build(); V = [v for p in K.parts.values() for k, b in p.b.items() if "led_warm" in str(k) for q in b["p"] for v in q]; return np.array(V).reshape(-1, 3), decks.rows(), len(decks.hung())
        finally: facade.load_level = seen
    for name, group in facade.facades().items():
        if group[0]["role"] != "office" or len(facade.facades()) > 4: continue
        side = max(math.dist(a, b) for a, b in zip(own[0]["outline"], own[0]["outline"][1:] + own[0]["outline"][:1]))
        for wide in (2, 7) if len(group) > 1 and side > 29 else (2,) if len(group) > 1 and side > 9 else ():
            V, R, all_ = glows(name, wide); at = [np.add(r["at"], np.multiply(r["step"], i)) for r in R for i in range(r["n"])]; d = np.array([[math.dist(v[:2], p) for p in at] for v in V]) if len(V) and at else np.zeros((0, 1))
            ok(all_ == wide and len(R) == min(wide, 6), name, f"{wide} balconies: {all_} rows of lamps, {len(R)} for the viewer"); ok(len(d) and d.min(1).max() < .07 and d.min(0).max() < .07, name, f"{wide} balconies: lamps beside their rows", len(d) and (round(d.min(1).max(), 2), round(d.min(0).max(), 2)))
            ok(all(r["levels"] == [l["id"] for l in L if l["role"] == "office"][:-1] and abs(r["z"] - (group[0]["h"] - .194)) < .002 for r in R), name, "a row for a storey without lamps above it, or at the wrong height", [(r["levels"], r["z"]) for r in R]); boxes = [Polygon(r["deck"]) for r in R]; ok(all(a.intersection(b).area < .01 for i, a in enumerate(boxes) for b in boxes[:i]), name, "two rows light the same place")
    for q in ("lobby_desk", "lobby_desk_dark", "laptop"): ok(not (root / f"assets/furniture/{q}.glb").is_symlink(), q, "still carries the mark of STATUS")
    # ---- once more after a change: the last run has left its small model with light map coordinates in the place, the storey must come out with the new wall all the same
    if root.name == "box":
        m, p = root / "assets/geo/bld_L01.glb", root / "data/plan/L01.json"; Q = json.loads(p.read_text()); a = Q["rooms"][0]["poly"][0]; x = a[0] + 4
        there = lambda: sum(np.ptp(t[:, 0]) < .01 and abs(abs(t[0, 0] - x) - .075) < .01 and np.ptp(t[:, 1]) > .5 for t in planes.Model(str(m)).P); was = there()
        r = subprocess.run(["node", "--input-type=module", "-e", f"import {{ pack, put }} from '{HERE.parents[1]}/tools/pack.mjs'; put('{m}', pack('{m}', j => {{ (j.asset.extras ||= {{}}).lightmap = {{ id: {{ L01: '0' }}, accessors: j.accessors.length, views: j.bufferViews.length, bytes: 0 }}; }}).data)"], capture_output=True, text=True); ok(r.returncode == 0, "the model could not be packed", r.stderr[-300:])
        Q["walls"].append(dict(id="new", kind="demising", a=[x, a[1]], b=[x, a[1] + 5], t=.15)); p.write_text(json.dumps(Q)); r = subprocess.run([sys.executable, str(HERE / "run.py"), "--only", "floor:L01"], capture_output=True, text=True); ok(r.returncode == 0 and b"KHR_meshopt" not in m.read_bytes()[:200000], "a storey that `pack` had made small was not written again", r.stdout[-300:])
        try: ok(was == 0 and there() >= 4, "a wall that is new in the plan is not in the storey made again", was, there())
        except SystemExit as e: ok(False, "a wall that is new in the plan is not in the storey made again:", e)
    # ---- no drawing of the roof: a storey of its own in the list all the same, with the plan by rule, once
        P = rooftop.roof()[0]; f = root / "data/levels.json"; n0 = len(json.loads(f.read_text())["levels"]); r = [subprocess.run([sys.executable, str(HERE / "rooftop.py")], capture_output=True, text=True)]; J = json.loads(f.read_text()); J["levels"][-1]["plan"] = J["levels"][-2]["plan"]; f.write_text(json.dumps(J))      # a roof that building.json names, with the plan of an office floor
        r.append(subprocess.run([sys.executable, str(HERE / "rooftop.py")], capture_output=True, text=True)); l = json.loads(f.read_text())["levels"]
        ok(len(l) == n0 + 1 and l[-1]["role"] == "roof" and l[-1]["plan"] == l[-1]["id"], "the roof by rule is no storey of the building", r[0].stderr[-300:], l[-1]); R, e, z = rooftop.roof(); ok(e["id"] == l[-1]["id"] and abs(z - (l[-2]["ffl"] + l[-2]["h"])) < .01 and len(R["walls"]) == len(P["walls"]) and len(R["slab"]["holes"]) == len(P["slab"]["holes"]) and len(R["stairs"]) == len(P["stairs"]), "the roof by rule is another one when it is read again", len(R["walls"]), len(P["walls"]), len(R["slab"]["holes"]), len(P["slab"]["holes"]))
    # ---- the top storey stands back by 8 m: the storey below gets a terrace there, up to its outer line, with a balustrade; a storey as large as the one below gets none
        t = [q for q in l if q["role"] == "office"][-1]; Q = json.loads((root / f"data/plan/{t['plan']}.json").read_text()); O = Polygon(Q["outline"]); x0, y0, x1, y1 = O.bounds; cut = lambda q: [[min(a, x1 - 8), b] for a, b in q]
        Q.update(level="back", outline=[list(p) for p in Polygon(cut(Q["outline"])).buffer(0).exterior.coords][:-1], inner=[[min(a, x1 - 8.3), b] for a, b in Q["inner"]], facade=[], slab=None); t.update(plan="back", facade="back"); J["levels"] = l; (root / "data/plan/back.json").write_text(json.dumps(Q)); f.write_text(json.dumps(J)); back = O.difference(Polygon(Q["outline"]))
        def deck(name):
            m = planes.Model(str(facade.make(name) and root / f"assets/geo/bld_facade_{name}.glb")); T = np.stack([m.P[:, :, 0], -m.P[:, :, 2], m.P[:, :, 1]], 2); flat = T[(np.ptp(T[:, :, 2], axis=1) < .002) & (abs(T[:, 0, 2] + .02) < .003)]; return sum(Polygon(t[:, :2]).intersection(back).area for t in flat), T.reshape(-1, 3)
        a, V = deck("back"); c = back.centroid; ok(back.area * .95 < a < back.area * 1.12, "no terrace on the storey below one that stands back", round(a, 1), round(back.area, 1)); far = V[(abs(V[:, 0] - x1) < .2) & (abs(V[:, 1] - c.y) < 2) & (V[:, 2] < 2)]; ok(len(far) and 1 < far[:, 2].max() < 1.2, "no balustrade along the terrace", len(far) and far[:, 2].max())
        ok(deck("typ")[0] < .01, "a terrace on a storey that lies under another one", deck("typ")[0])
    print(f"{root.name}: {n[0]} checks, {len(bad)} failed, {len(files)} files" + "".join(f"\n  ! {b}" for b in bad)); return 1 if bad else 0


def main():
    a = sys.argv[1:]
    if "--here" in a or os.environ.get("SHELL_TEST"): return check()
    sys.path[:0] = [str(PIPE), str(PIPE / "lib"), str(PIPE / "plot")]; os.environ.pop("SHOWCASE_ROOT", None); from sample import sample; import showcase; bad = 0
    for shape in [q for q in a if q[0] != "-"] or ("box", "slant"):
        t = time.time(); top = Path(tempfile.mkdtemp(prefix="shell-")); root = top / shape
        try:
            sample(root, shape); rooms(root); showcase.link(root, quiet=True); (top / "vendor").unlink(missing_ok=True); env = {**os.environ, "SHOWCASE_ROOT": str(root), "SHELL_TEST": "1"}
            r = subprocess.run([sys.executable, str(HERE / "run.py"), "--jobs", "2"], env=env, capture_output=True, text=True)
            if r.returncode: print(f"{shape}: run.py failed\n" + "\n".join(q for q in r.stdout.splitlines() if "FAILED" in q or q.startswith("  ") and "Error" in q)); bad += 1; continue
            r = subprocess.run([sys.executable, __file__, "--here"], env=env, capture_output=True, text=True); bad += r.returncode != 0; print((r.stdout + (r.stderr[-1500:] if " checks, " not in r.stdout else "")).strip() + f", {time.time() - t:.0f} s")
        finally: shutil.rmtree(top, ignore_errors=True)
    return 1 if bad else 0


if __name__ == "__main__": sys.exit(main())
