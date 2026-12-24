"""Roof garden, part 2: planters, trees, planting, furniture, string lights, technical zone."""
import math
import numpy as np
from shapely.geometry import LineString, MultiPolygon, Point, Polygon, box
from shapely.geometry.polygon import orient
from shapely.ops import unary_union
from roof_data import note, polys, problem, rect, ring
from roof_parts import mitre, right, unit

rot_of = lambda n: math.degrees(math.atan2(-n[0], n[1])) % 360


class Fit:
    """mixin of roof.Roof"""

    # ------------------------------------------------------------------ planters
    def planter_shapes(s):
        if getattr(s, "_pl", None): return s._pl
        s._pl = {}
        for q in s.d["built_in"]["planters"]:
            if q["kind"] == "round": g = Point(q["c"]).buffer(q["r"], 12)
            elif q["kind"] == "rect": (x0, y0), (x1, y1) = q["rect"]; g = rect(x0, y0, x1, y1)
            elif q["kind"] == "poly": g = Polygon(q["poly"]).buffer(0)
            else: problem(f"planter {q['id']}: kind {q['kind']} is unknown"); continue
            if q.get("round"): g = mitre(g, -q["round"]).buffer(q["round"], 6)
            if not s.free.buffer(.01).contains(g): problem(f"planter {q['id']} leaves the deck ({g.difference(s.free).area:.2f} m2)")
            s._pl[q["id"]] = g
        return s._pl

    def build_planters(s):
        g, d = s.g, s.d["built_in"]; T, led = g.part("trim"), g.part("led"); s.soil = {}; sh = s.planter_shapes()
        for q in d["planters"]:
            if q["id"] not in sh: continue
            a = sh[q["id"]]; seat = q.get("seat"); g.planter(T, led, a, q["h"], q["mat"], q.get("led", True), .09 if q["kind"] == "round" else .06 if q["mat"] != "wood_ipe" else .045); s.soil[q["id"]] = (mitre(a, -.08), q["h"] - .05); s.fill(q["plants"], mitre(a, -.1), q["h"] - .05, q["id"])
            if q.get("led", True): L = a.exterior.length; c = a.centroid.coords[0]; s.lamps.append({"office": 0, "c": [round(c[0], 3), round(c[1], 3), .023], "size": [.022, round(L, 2)], "rot": 0, "klm": round(math.pi * s.knits("led_warm") * .022 * L, 3), "color": s.colour("led_warm"), "kind": "plinth line", "ring": [[round(v, 3) for v in p] for p in ring(mitre(a, -.033).exterior.coords)] if q["kind"] != "round" else {"c": q["c"], "r": q["r"] - .033}})
            if seat:          # curved timber bench on steel brackets around the planter
                r0, r1 = q["r"] + .02, q["r"] + .46; n = 14; w = (seat[1] - seat[0]) / n
                for i in range(n): a0 = seat[0] + i * w; col = g.tone(.75, 1.0, .04); T.color = col; g.lathe(T, q["c"], [(r0, .41), (r1, .41), (r1 + .004, .414), (r1 + .004, .446), (r1, .45), (r0, .45), (r0, .41)], "wood_ipe", 3, arc=(a0 + .14, a0 + w - .14)); T.color = None
                for i in range(0, n + 1, 2):
                    t = math.radians(min(seat[1] - 2, max(seat[0] + 2, seat[0] + i * w))); u = (math.cos(t), math.sin(t)); c = np.array(q["c"]); g.beam(T, (*(c + np.multiply(u, r0 - .01)), .39), (*(c + np.multiply(u, r1 - .05)), .39), .05, .04, "pergola_dark"); g.beam(T, (*(c + np.multiply(u, r1 - .09)), .37), (*(c + np.multiply(u, r1 - .09)), 0), .05, .04, "pergola_dark", up=(*u, 0))
        for q in d["pots"]:
            z = g.pot(T, q["c"], q["r"], q["h"], q["mat"]); s.soil[q["id"]] = (Point(q["c"]).buffer(q["r"] - .08), z); s.obst.append((q["id"], Point(q["c"]).buffer(q["r"])))
            if q["id"] in s.d["pot_plants"]: s.mix(s.d["pot_plants"][q["id"]], q["c"], z)
        for q in d["benches"]:
            (x, y), (w, dp), h, r = q["c"], q["size"], q["h"], q["rot"]; n = 5; b = (dp - .008 * (n - 1)) / n
            for i in range(n): T.color = g.tone(.75, 1.0, .04); s.long(T, (x, y - dp / 2 + b / 2 + i * (b + .008), h - .035), (w, b, .035), "wood_ipe", r); T.color = None
            for e in (-1, 1): g.box(T, (x + e * (w / 2 - .25), y, 0), (.06, dp - .06, h - .037), "pergola_dark", r, .004)
            s.obst.append((q["id"], rect(x - w / 2, y - dp / 2, x + w / 2, y + dp / 2)))
        for id, a in sh.items(): s.obst.append((id, a))
        for q in s.d["planter_assets"]:
            id, p, r = q["asset"], q["p"], q.get("rot", 0); size = s.D.cat[id]["size"]; w = q.get("wd", size[0]); s.add(id, p, rot=r, wd=[w, size[1]] if abs(w - size[0]) > .01 else None, part="planting", ref=q.get("_doc")); zs = .75 if id == "planter_square" else .65
            if "row" in q:
                n = len(q["row"]); u = (math.cos(math.radians(r)), math.sin(math.radians(r)))
                for i, (a, sc) in enumerate(q["row"]): t = (i + .5) / n * (w - .25) - (w - .25) / 2; s.plant(a, (p[0] + u[0] * t, p[1] + u[1] * t), zs - .02, sc * s.g.rnd.uniform(.93, 1.07))
            elif "plants" in q: s.mix(q["plants"], p, zs - .02)
            lw = 2 * (w + size[1]) - .2; s.lamps.append({"office": 0, "c": [round(p[0], 3), round(p[1], 3), .03], "size": [.02, round(lw, 2)], "rot": r, "klm": round(math.pi * s.knits("led_warm") * .02 * lw, 3), "color": s.colour("led_warm"), "kind": "plinth line"})

    def long(s, p, c, size, mat, rot):
        """board with the grain along its length (x)"""
        g = s.g; w, d, h = size; u = (math.cos(math.radians(rot)), math.sin(math.radians(rot))); g.beam(p, (c[0] - u[0] * w / 2, c[1] - u[1] * w / 2, c[2] + h / 2), (c[0] + u[0] * w / 2, c[1] + u[1] * w / 2, c[2] + h / 2), d, h, mat, bevel=.003)

    # ------------------------------------------------------------------ plants
    def plant(s, id, p, z, sc, rot=None):
        if s.D.plant(id) is None: s.missing.add(id)
        s.add(f"assets/plants/{id}.glb", p, z=z, rot=s.g.rnd.uniform(0, 360) if rot is None else rot, sc=sc, part="planting")

    def mix(s, name, p, z):
        m = s.d["plants"][name]["items"]; id, _, a, b = s.g.rnd.choices(m, [q[1] for q in m])[0]; s.plant(id, p, z, s.g.rnd.uniform(a, b))

    def fill(s, name, shape, z, where):
        """plants a bed: dart throwing with a distance that follows the size of the plants, higher ones first and towards the middle"""
        if name not in s.d["plants"]: problem(f"planting mix {name} of {where} is unknown"); return
        q = s.d["plants"][name]; m = q["items"]; n = max(1, round(q["density"] * shape.area)); x0, y0, x1, y1 = shape.bounds; done = []; R = s.g.rnd
        for _ in range(n * 30):
            if len(done) >= n: break
            c = (R.uniform(x0, x1), R.uniform(y0, y1)); P = Point(c)
            if not shape.contains(P): continue
            id, _, a, b = R.choices(m, [i[1] for i in m])[0]; e = min(1.0, shape.exterior.distance(P) / .35); sc = R.uniform(a, b) * (.8 + .2 * e); w = (s.D.plant(id) or (1, 1, 1, 0))[0] * sc * .36
            if any(math.dist(c, o) < w + r for o, r in done): continue
            if any(math.dist(c, t) < .16 for t in s.stem_at): continue
            done.append((c, w * .8)); s.plant(id, c, z, sc)

    # ------------------------------------------------------------------ trees
    def build_trees(s):
        for t in s.d["trees"]:
            if t["in"] not in s.soil: problem(f"tree {t['id']}: container {t['in']} does not exist"); continue
            shape, z = s.soil[t["in"]]; p = t.get("p") or list(shape.centroid.coords[0]); sp = s.d["species"].get(t["species"])
            if not Point(p).within(shape.buffer(.02)): problem(f"tree {t['id']} stands outside of its container {t['in']}")
            if sp is None: problem(f"tree {t['id']}: species {t['species']} is unknown"); continue
            id = next((a for a in sp["assets"] if s.D.plant(a)), None); s.tree_top = max(getattr(s, "tree_top", 0), t["top"]); s.trunks[t["id"]] = p
            if id:
                w, d, h, _ = s.D.plant(id); sc = min((t["top"] - z) / h, 1.35 * t["crown_d"] / max(w, d)); s.plant(id, p, z, sc); continue
            s.fallback.add(t["species"]); s.own_tree(t, sp, p, z)

    def own_tree(s, t, sp, p, z):
        """stem and boughs modelled here, crown = clumps of existing low plants"""
        g, R = s.g, s.g.rnd; T = g.part("trees"); r = t["crown_d"] / 2; clumps = [c for c in sp["clumps"] if s.D.plant(c)] or sp["clumps"][:1]; top = t["top"]
        if "stems" in t:          # spreading multi-stem tree
            c = np.array(t["crown"]); low = t["low"]; n = 30; cz = low + (top - low) * .45; ends = []; keep = t.get("keep_below")
            for i in range(n):
                f = (i + .5) / n; e = math.asin(1 - 1.62 * f); a = i * 2.39996 + .5; k = .80 if i % 4 else .45; q = np.array([c[0] + r * k * math.cos(e) * math.cos(a), c[1] + r * k * math.cos(e) * math.sin(a), cz + (top - low) * .47 * math.sin(e) * (1.0 if i % 4 else .6)]); sc = R.uniform(.62, .86) * r / 2.5; id = clumps[i % len(clumps)]; h = (s.D.plant(id) or (2, 2, 1.2, 0))[2] * sc
                if keep and q[1] + .55 * sc > keep["y"] and q[2] + h * .5 > keep["z"]: continue
                ends.append(q); s.plant(id, q[:2], q[2] - h * .5, sc)
            k = t["stems"]; tips = [[] for _ in range(k)]; base = np.array([*p, z]); az = [math.atan2(q[1] - p[1], q[0] - p[0]) for q in ends]; order = np.argsort(az)
            for j, i in enumerate(order): tips[min(k - 1, j * k // len(order))].append(ends[i])
            for j, q in enumerate(tips):
                if not q: continue
                m = np.mean(q, 0); a = 2 * math.pi * j / k; b0 = base + (.13 * math.cos(a), .13 * math.sin(a), -.05); fork = base * .52 + m * .48; fork[2] = z + (m[2] - z) * .62; mid = b0 * .55 + fork * .45 + (R.uniform(-.12, .12), R.uniform(-.12, .12), .12); P = s.spline([b0, mid, fork], 7); g.limb(T, P, np.linspace(.085, .05, len(P)), sp["bark"], 9, False)
                for e in q:
                    m1 = fork * .5 + np.array(e) * .5 + (R.uniform(-.1, .1), R.uniform(-.1, .1), R.uniform(.02, .16)); Q = s.spline([fork - (0, 0, .02), m1, e], 5); g.limb(T, Q, np.linspace(.036, .009, len(Q)), sp["bark"], 6, False)
            return
        id0 = clumps[0]; w, _, h, _ = s.D.plant(id0) or (1.5, 1.5, 1.2, 0); H = min(2 * r * 1.05, top - z - .5); cz = top - H / 2; lean = (R.uniform(-.06, .06), R.uniform(-.06, .06)); crown = np.array([p[0] + lean[0], p[1] + lean[1], cz]); multi = 3 if t.get("bushy") else 1
        for j in range(multi): a = 2 * math.pi * j / multi + 1; o = .09 if multi > 1 else 0; P = s.spline([(p[0] + o * math.cos(a), p[1] + o * math.sin(a), z - .05), (p[0] + o * 1.6 * math.cos(a) + R.uniform(-.03, .03), p[1] + o * 1.6 * math.sin(a), (z + cz) / 2), crown + (o * 3 * math.cos(a), o * 3 * math.sin(a), .1)], 6); g.limb(T, P, np.linspace(.036 + .012 * r, .018, len(P)), sp["bark"], 8, False)
        n = 7 if t.get("bushy") else 5 if t["species"] == "standard" else 4
        for i in range(n):          # overlapping clumps, the lower ones wider
            f = (i + .5) / n; a = i * 2.39996; e = -.75 + 1.5 * f; k = .5 if i else 0; q = crown + (r * k * math.cos(a) * math.cos(e), r * k * math.sin(a) * math.cos(e), H * .30 * math.sin(e)); sc = (1.25 if n > 4 else 1.45) * r / w * R.uniform(.92, 1.08) * (1.0 if n > 4 else .95); id = clumps[i % len(clumps)]; hh = (s.D.plant(id) or (1, 1, h, 0))[2] * sc; q[2] = min(max(q[2], cz - H / 2 + hh / 2), top - hh / 2); s.plant(id, q[:2], q[2] - hh / 2, sc)

    @staticmethod
    def spline(P, n):
        """quadratic curve through three points"""
        a, m, b = [np.asarray(q, float) for q in P]; c = 2 * m - (a + b) / 2; t = np.linspace(0, 1, n)[:, None]; return (1 - t) ** 2 * a + 2 * t * (1 - t) * c + t * t * b

    # ------------------------------------------------------------------ furniture
    def build_furniture(s):
        d, g = s.d["furniture"], s.g; T = g.part("trim"); R = g.rnd
        for q in d["groups"]:
            c = q["c"]; n = q["n"]; grp = f"group {c[0]:.1f},{c[1]:.1f}"
            if q["table"] == "cafe_table_round": s.round_table(c); s.obst.append((grp, Point(c).buffer(.42)))
            else: s.add(q["table"], c, rot=R.choice((0, 0, 3, -4)), part="furniture", ref=grp)
            for i in range(n):
                a = q["a0"] + (q["span"] / n * i if q["span"] >= 360 else q["span"] / max(1, n - 1) * i) + R.uniform(-7, 7); r = q["r"] + R.uniform(-.03, .07); t = math.radians(a); s.add(q["chair"], (c[0] + r * math.cos(t), c[1] + r * math.sin(t)), rot=a + 90 + R.uniform(-9, 9), part="furniture", ref=grp)
        for q in d["sets"]: s.add(q["id"], q["p"], rot=q["rot"], sc=q.get("s", 1), wd=q.get("wd"), part="furniture", ref=q.get("_doc") or q["src"])
        for q in d["parasols"]: s.add("parasol_white", q["p"], rot=R.uniform(0, 45), sc=q["s"], part="furniture")
        for x, y, r in d["bollards"]: s.add("bollard_light", (x, y), rot=r, part="lights"); s.lamp((x, y), .45, (.06, .4), .25, s.colour("led_warm"), r, "bollard", dirn=[-math.sin(math.radians(r)), math.cos(math.radians(r)), 0])
        w = s.d["bar_wings"]          # side counters of the bar
        for x in w["x"]:
            y0, y1 = w["y"]; h, t, b = w["h"], w["top"], w["w"]; m = (y0 + y1) / 2; g.box(T, (x, m, .1), (b - .08, y1 - y0, h - t - .1), "laminate_dark", 0, .002); g.box(T, (x, m, 0), (b - .16, y1 - y0 - .02, .1), "panel_dark"); g.box(T, (x, m, h - t), (b, y1 - y0 + .02, t), "terrazzo", 0, .004); sg = -1 if x < sum(w["x"]) / 2 else 1; n = round((y1 - y0) / .06)
            for i in range(n): T.color = g.tone(.75, 1, .04); g.box(T, (x + sg * (b / 2 - .03), y0 + (i + .5) * (y1 - y0) / n, .1), (.022, .04, h - t - .1), "wood_ipe", 0, .002); T.color = None
            s.obst.append(("bar wing", rect(x - b / 2, y0, x + b / 2, y1)))

    def round_table(s, c):
        g = s.g; T = g.part("trim"); g.lathe(T, c, [(.445, .712), (.45, .716), (.45, .732), (.446, .736)], "terrazzo", 28); g.flat(T, "terrazzo", Point(c).buffer(.446, 7), .736); g.flat(T, "terrazzo", Point(c).buffer(.445, 7), .712, False); g.cyl(T, c, .03, .02, .70, "metal_black", 12); g.lathe(T, c, [(.24, 0), (.24, .008), (.05, .024), (.03, .03)], "metal_black", 24); g.cyl(T, c, .16, .70, .711, "metal_black", 16, bottom="metal_black")

    # ------------------------------------------------------------------ string lights
    def build_festoon(s):
        d, g = s.d["festoon"], s.g; T, led = g.part("trim"), g.part("led"); s.n_bulbs = 0; s.cable_len = 0.0
        for q in d["poles"]:
            p, h = q["p"], q["h"]; k = Point(p).within(s.kerb.buffer(.0)); z = s.d["balustrade"]["kerb"] if k else 0.0
            if not k and p[1] < min(v[1] for v in s.D.common["inner"]) + .1: p = [p[0], .36]          # pole foot on the deck, not on the glass line
            g.cyl(T, p, .032, z + .012, h - .02, "pergola_dark", 12); g.cyl(T, p, .034, h - .02, h, "pergola_dark", 12, top="pergola_dark", r1=.02); g.cyl(T, p, .1, z, z + .012, "pergola_dark", 16, top="pergola_dark"); g.tube(T, [(p[0] - .05, p[1], h - .07), (p[0] + .05, p[1], h - .07)], .006, "steel_brushed", 6); s.obst.append(("pole", Point(p).buffer(.1)))
        for q in d["strings"]:
            for a, b in zip(q["path"][:-1], q["path"][1:]):
                P = g.catenary(a, b, q["sag"], d["spacing"]); s.cable_len += float(np.linalg.norm(np.diff(P, axis=0), axis=1).sum()); g.tube(T, P, d["cable_r"], "rubber_black", 4, False); lit = P[1:-1] if a is not q["path"][0] else P[1:]
                for c in lit:
                    if s.foot.buffer(-.02).contains(Point(c[:2])): problem(f"string light bulb at {np.round(c, 2).tolist()} is inside a wall"); continue
                    g.bulb(T, led, c, d["bulb_r"]); s.n_bulbs += 1; s.lamps.append({"office": 0, "c": [round(float(c[0]), 3), round(float(c[1]), 3), round(float(c[2]) - .05 - d["bulb_r"], 3)], "size": [2 * d["bulb_r"]] * 2, "rot": 0, "klm": d["klm"], "color": s.colour("bulb_warm"), "kind": "bulb"})

    # ------------------------------------------------------------------ technical zone
    def build_tech(s):
        d, g = s.d["tech"], s.g; E, z0 = g.part("equipment"), -.045; used = []

        def claim(name, shape):
            if not s.tech.buffer(.02).contains(shape): problem(f"technical zone: {name} leaves the zone by {shape.difference(s.tech).area:.2f} m2")
            for n, o in used:
                if o.intersection(shape).area > .01: problem(f"technical zone: {name} overlaps {n}")
            used.append((name, shape))
        for w in d["walkway"]: g.prism(E, LineString(w).buffer(.3, cap_style=2, join_style=2).intersection(s.tech), z0 + .001, z0 + .03, "rubber_black", "paver_grey")
        for q in d["condensers"]:
            for i in range(q["n"]): x = q["p"][0] + i * q["pitch"]; claim("condenser", rect(x - .62, q["p"][1] - .4, x + .62, q["p"][1] + .4)); s.condenser(E, (x, q["p"][1]), q["rot"], z0)
            x0, x1, y = q["p"][0] - .7, q["p"][0] + (q["n"] - 1) * q["pitch"] + .7, q["p"][1]
            for e in (-.3, .3): g.beam(E, (x0, y + e, z0 + .06), (x1, y + e, z0 + .06), .08, .08, "steel_galv")
        for q in d["ahu"]: x, y = q["p"]; w, dp, h = q["size"]; claim("air handling unit", rect(x - w / 2, y - dp / 2, x + w / 2, y + dp / 2)); s.ahu(E, q["p"], q["size"], z0)
        for q in d["heaters"]: x, y = q["p"]; w, dp, h = q["size"]; claim("heat pump", rect(x - w / 2, y - dp / 2, x + w / 2, y + dp / 2)); s.ahu(E, q["p"], q["size"], z0)
        for q in d["ducts"]: s.duct(E, q["path"], q["size"], z0)
        for q in d["tanks"]:
            c, r, h = q["p"], q["r"], q["h"]; claim("tank", Point(c).buffer(r)); g.cyl(E, c, r + .08, z0, .10, "concrete_light", 24, top="concrete_light"); prof = [(r - .03, .1), (r, .14)]
            for i in range(5): z = .14 + (h - .3) * (i + .5) / 5; prof += [(r, z - .05), (r + .02, z - .025), (r + .02, z + .025), (r, z + .05)]
            prof += [(r, h - .16), (r * .86, h - .05), (r * .45, h + .03), (.22, h + .05)]; g.lathe(E, c, prof, "plastic_white", 28); g.cyl(E, c, .24, h + .045, h + .1, "plastic_grey", 16, top="plastic_grey"); a = unit(np.subtract((21, 26), c)); P = np.array(c) + a * (r - .02); g.tube(E, [(*P, .3), (*(P + a * .3), .3), (*(P + a * .3), z0 + .1)], .03, "steel_galv", 8)
        for x, y, r in d["fans"]: claim("roof fan", Point(x, y).buffer(r + .04)); g.box(E, (x, y, z0), (2 * r + .1, 2 * r + .1, .34), "steel_galv", 0, .006); g.lathe(E, (x, y), [(r * .8, .295), (r * .8, .4), (r * 1.15, .42), (r * 1.2, .5), (r * .9, .62), (r * .4, .68), (1e-3, .69)], "alu_silver", 20)
        for x, y, h in d["vents"]: g.cyl(E, (x, y), .055, z0, h, "plastic_grey", 12); g.lathe(E, (x, y), [(.055, h - .05), (.1, h - .02), (.1, h + .02), (1e-3, h + .06)], "plastic_grey", 12); g.lathe(E, (x, y), [(.16, z0 + .002), (.07, z0 + .06), (.055, z0 + .12)], "roof_membrane", 12)
        s.pv(E, d["pv"], claim); w = .3
        for q in d["trays"]:
            sh = LineString(q["path"]).buffer(q["w"] / 2, cap_style=2, join_style=2); z = q["z"]; g.flat(E, "steel_galv", sh, z); g.flat(E, "steel_galv", sh, z - .003, False); lip = sh.difference(mitre(sh, -.004)); g.prism(E, lip, z, z + .06, "steel_galv", "steel_galv")
            for a, b in zip(q["path"][:-1], q["path"][1:]):
                L = math.dist(a, b); u = unit(np.subtract(b, a)); n = right(u)
                for k in range(3): o = (-.08, 0, .07)[k]; g.tube(E, [(*(np.add(a, n * o)), z + .022), (*(np.add(b, n * o)), z + .022)], (.018, .014, .02)[k], ("rubber_black", "steel_galv", "rubber_black")[k], 6, False)
                for t in np.arange(.5, L, 1.6): c = np.add(a, u * t); g.box(E, (*c, z0), (.36 if abs(u[1]) > .5 else .08, .08 if abs(u[1]) > .5 else .36, .05), "rubber_black"); g.box(E, (*c, z0 + .05), (.04, .04, z - z0 - .053), "steel_galv")
        q = d["ladder"]; (x, y), n = q["p"], np.array(q["n"], float); u = np.array([n[1], -n[0]]); H = s.d["blocks"]["top"]; b = np.array([x, y]) + n * .22          # access ladder to the pavilion roof
        for e in (-.24, .24): g.tube(E, [(*(b + u * e), z0), (*(b + u * e), H + .9), (*(b + u * e - n * .25), H + 1.02), (*(b + u * e - n * .55), H + .9), (*(b + u * e - n * .55), H + .02)], .02, "steel_galv", 8)
        for z in np.arange(.28, H + .3, .28): g.tube(E, [(*(b - u * .24), z), (*(b + u * .24), z)], .013, "steel_galv", 6, False)
        for z in (.9, 2.2, 3.3):
            for e in (-.24, .24): g.beam(E, (*(b + u * e), z), (*(b + u * e - n * .21), z), .04, .006, "steel_galv")
        q = d["mast"]; g.cyl(E, q["p"], .02, s.d["blocks"]["top"] - .1, s.d["blocks"]["top"] + q["h"], "steel_galv", 8, r1=.006); s.tech_used = used

    def condenser(s, E, c, rot, z0):
        g = s.g; sg = 1 if rot == 0 else -1; x, y = c; w, d, h = 1.24, .76, 1.66; z = z0 + .1; g.box(E, (x, y, z), (w, d, h), "panel_white", 0, .012); k = .006
        for f, m in ((sg, "metal_black"),):          # coil grille on the front, seams on the sides
            yy = y + f * (d / 2 + .003); P = [(x - .52, yy, z + .42), (x + .52, yy, z + .42), (x + .52, yy, z + h - .16), (x - .52, yy, z + h - .16)]; g.q(E, "mesh_black", *(P if f < 0 else P[::-1]))
            for i in range(9): zz = z + .5 + i * (h - .72) / 8; g.box(E, (x, y + f * (d / 2 + .012), zz), (1.06, .014, .012), "panel_white")
        g.lathe(E, (x, y), [(.34, z + h - .001), (.335, z + h + .07), (.31, z + h + .08), (.29, z + h + .06), (.285, z + h + .012)], "plastic_grey", 20); g.flat(E, "mesh_black", Point(x, y).buffer(.287, 5), z + h + .03); g.cyl(E, (x, y), .07, z + h + .03, z + h + .05, "plastic_grey", 10, top="plastic_grey")
        for i in range(4): a = math.radians(45 * i + 10); g.beam(E, (x - .29 * math.cos(a), y - .29 * math.sin(a), z + h + .052), (x + .29 * math.cos(a), y + .29 * math.sin(a), z + h + .052), .008, .008, "plastic_grey")
        for e in (-.05, .05): g.tube(E, [(x + .45 + e, y - sg * (d / 2 - .01), z + .22), (x + .45 + e, y - sg * (d / 2 + .12), z + .22), (x + .45 + e, y - sg * (d / 2 + .12), z0 + .03)], .02, "rubber_black", 6)

    def ahu(s, E, c, size, z0):
        g = s.g; x, y = c; w, d, h = size; z = z0 + .16; n = max(2, round(w / 1.15)); m = w / n
        for e in (-1, 1): g.beam(E, (x - w / 2, y + e * (d / 2 - .06), z0 + .08), (x + w / 2, y + e * (d / 2 - .06), z0 + .08), .1, .15, "steel_galv")
        g.box(E, (x, y, z), (w, d, h - .16), "panel_white", 0, .01)
        for i in range(n):
            a = x - w / 2 + (i + .5) * m
            for f in (-1, 1): g.box(E, (a, y + f * (d / 2 + .009), z + .06), (m - .05, .018, h - .28), "panel_white", 0, .006); g.box(E, (a + m * .32, y + f * (d / 2 + .03), z + h * .42), (.03, .03, .12), "metal_black", 0, .004)
        for f in (-1, 1): 
            px = x + f * (w / 2 + .004); P = [(px, y - f * (d / 2 - .15), z + .3), (px, y + f * (d / 2 - .15), z + .3), (px, y + f * (d / 2 - .15), z + h - .4), (px, y - f * (d / 2 - .15), z + h - .4)]; g.q(E, "mesh_black", *P)
            for i in range(8): g.box(E, (x + f * (w / 2 + .03), y, z + .33 + i * (h - .76) / 8), (.05, d - .3, .01), "alu_silver")
        g.box(E, (x, y, z + h - .16), (w + .1, d + .1, .03), "alu_silver", 0, .006)

    def duct(s, E, path, size, z0):
        """rectangular duct with flanges, bends mitred through the corner points"""
        g = s.g; w, h = size
        for i, (a, b) in enumerate(zip(path[:-1], path[1:])):
            a, b = np.array(a, float), np.array(b, float); L = float(np.linalg.norm(b - a)); u = (b - a) / L; vert = abs(u[2]) > .5; ext = w / 2; a2 = a - u * (ext if i else 0); b2 = b + u * (ext if i < len(path) - 2 else 0); upv = (0, 0, 1) if not vert else (1, 0, 0); g.beam(E, a2, b2, w if not vert else h, h if not vert else w, "steel_galv", up=upv, bevel=.004); n = max(1, round(L / 1.2))
            for k in range(1, n): c = a + u * L * k / n; g.beam(E, c - u * .012, c + u * .012, (w if not vert else h) + .05, (h if not vert else w) + .05, "steel_galv", up=upv)
            if not vert:
                for t in np.arange(.8, L, 2.4):
                    c = a + u * t; r = right(u[:2])
                    for e in (-1, 1): q = c[:2] + r * e * (w / 2 + .04); g.box(E, (*q, z0), (.04, .04, c[2] - h / 2 - z0), "steel_galv")
                    g.beam(E, (*(c[:2] - r * (w / 2 + .06)), c[2] - h / 2 - .02), (*(c[:2] + r * (w / 2 + .06)), c[2] - h / 2 - .02), .04, .04, "steel_galv")

    def pv(s, E, q, claim):
        """rows along y on low racks; every module shows one of the 3 x 2 modules of the texture"""
        g = s.g; mw, ml = q["module"]; t = math.radians(q["tilt"]); y0, y1 = q["y"]; n = int((y1 - y0 + .02) / (ml + .02)); lo = q["low"]; s.n_pv = 0; dx, dz = mw * math.cos(t), mw * math.sin(t); T = 3 * mw
        for x in q["x"]:
            claim("photovoltaic row", rect(x - dx / 2, y0, x + dx / 2, y1))
            for i in range(n):
                a = y0 + i * (ml + .02); b = a + ml; hi, l = (x - dx / 2, lo + dz), (x + dx / 2, lo); nrm = np.array([math.sin(t), 0, math.cos(t)]); P = [(hi[0], a, hi[1]), (l[0], a, l[1]), (l[0], b, l[1]), (hi[0], b, hi[1])]; U = g.rnd.randrange(3) * mw; V = g.rnd.randrange(2) * ml; g.q(E, "solar_panel", *P, [(U, V), (U + mw, V), (U + mw, V + ml), (U, V + ml)]); D = [tuple(np.subtract(p, nrm * .035)) for p in P]; g.q(E, "plastic_white", *D[::-1]); s.n_pv += 1
                for k in range(4): j = (k + 1) % 4; g.q(E, "alu_silver", D[k], D[j], P[j], P[k])
            for k in range(n + 1):
                yy = min(max(y0 + k * (ml + .02) - .01, y0 + .15), y0 + n * (ml + .02) - .17); g.box(E, (x, yy, -.045), (dx + .1, .16, .05), "concrete_light", 0, .004); g.beam(E, (x - dx / 2 + .06, yy, .0), (x - dx / 2 + .06, yy, lo + dz - .06), .04, .04, "alu_silver"); g.beam(E, (x + dx / 2 - .06, yy, .0), (x + dx / 2 - .06, yy, lo - .025), .04, .04, "alu_silver"); g.beam(E, (x - dx / 2, yy, lo + dz - .06), (x + dx / 2, yy, lo - .055), .04, .04, "alu_silver")
