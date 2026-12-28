"""Doors, sanitary ware, lamps and signs of one storey as instances of the furniture catalogue, and the lamp list for the ray tracer."""
import json, math, os, re, subprocess, sys, time
import numpy as np
from shapely.geometry import LineString, MultiPolygon, Point, Polygon, box
from shapely.ops import unary_union
from interior_plan import *
from interior_light import Light
from interior_parts import CEIL, GAP, POCKET, TOP, rect_cover

CAT = json.loads((ROOT / "data/furniture.json").read_text())
MAT = json.loads((ROOT / "data/materials.json").read_text())
rot_of = lambda n: round(math.degrees(math.atan2(n[1], n[0])) - 90, 3) % 360          # front (+y of the asset) looks along n
OUT, CUSTOM = ROOT, set()             # root of the generated files, names of the doors made here
STRIPS = {"line": "lamp_common", "lift": "lamp_lift", "joint": "lobby_led"}         # lamps modelled in the shell: material of the glowing face
FIRE = re.compile("stair|shelter|util|liftlobby")
number = lambda level: int(re.sub(r"\D", "", level) or 0)            # numeral of a storey, as on the sign at the lifts


def colour(kind):
    """light colour of a lamp = emission colour of its material, the same in the viewer and in the ray tracer"""
    return next((MAT[m]["emit"]["color"] for m in [STRIPS.get(kind)] + CAT.get(kind, {}).get("materials", []) if (MAT.get(m) or {}).get("emit")), "#ffe0bd")


class Fit(Light):
    POCKET = POCKET

    def __init__(s, B):
        s.B, s.L, s.items, s.lamps = B, B.L, [], []
        s.missing = set()
        s.layout = B.layout
        if not any(B.drawn(r) for r in s.L.rooms if r.kind == "office") and (OWN or any(r.kind == "office" for r in s.L.rooms)): s.L.notes.append(f"no partitions in data/layouts/{s.L.src}.json: office lamps follow the facade grid alone")
        s.common = unary_union([r.poly for r in s.L.rooms if r.kind in COMMON])

    def add(s, id, p, n=None, rot=None, z=0.0, wd=None, office=0, part="fittings", ref=None, **k):
        if not OWN and "/" not in id and not (ROOT / f"assets/furniture/{id}.glb").exists(): s.missing.add(id); return None        # belongs to STATUS alone, or not yet made
        if id not in CAT and "/" not in id and not (ROOT / f"assets/furniture/{id}.glb").exists(): s.L.problems.append(f"asset {id} ({ref or ''}) is not in the catalogue"); return None
        it = {"id": id, "p": [round(float(p[0]), 4), round(float(p[1]), 4)], "z": round(float(z), 4), "rot": round(float(rot if rot is not None else rot_of(n)), 2) % 360, "office": int(office), "part": part}
        if wd: it["wd"] = [round(float(q), 4) for q in wd]
        if ref: it["ref"] = ref
        it.update(k); s.items.append(it); return it

    # ------------------------------------------------------------------------------------------------ doors
    def pick(s, base, w, h, t, hand, sign=None):
        """asset of family `base` for an opening w x h in a wall t; sign: "e" electricity, "f" fire hose on service doors; (cost, id, exact?, ...)"""
        best = None
        for k, v in CAT.items():
            if "opening" not in v or not (k == base or k.startswith(base + "_")) or k.endswith("_r") != (hand == "r") or not (ROOT / f"assets/furniture/{k}.glb").exists(): continue
            mark = v.get("sign") or (k[-1] if base == "door_shaft" and k[-2:] in ("_e", "_f") else None)
            if mark not in (None, sign): continue
            ow, oh = v["opening"]; lo, hi = v["wall_fit"]
            dw, dh, dt = ow - w, abs(oh - h), max(lo - t, t - hi, 0.0)
            ok = -.0155 < dw < .0355 and dh < .031 and dt < .004
            cost = abs(dw) * (1 if dw >= -.0155 else 6) + dh * 1.5 + dt * 1.2 + (0 if ok else 1) + .001 * (mark != sign)
            if best is None or cost < best[0]: best = (cost, k, ok, dw, oh - h, dt)
        return best

    def custom_door(s, base, o, hand):
        """exact-fit door from the generator of the furniture catalogue for sizes the catalogue lacks -> path of the asset"""
        w, h, t = round(o.w, 2), round(o.h, 2), round(o.t, 2)                    # whole centimetres: few different files, the rest disappears under the frame
        name = f"assets/geo/bld_int_{base}_w{w * 1000:.0f}_h{h * 1000:.0f}_t{t * 1000:.0f}{'_r' if hand == 'r' else ''}.glb"; f = OUT / name; gen = HOME / "pipeline/furniture/furniture_service_build.py"; CUSTOM.add(f.name)
        if not f.exists() or f.stat().st_mtime < (gen.parent / "furniture_service_doors.py").stat().st_mtime:
            for go in range(3):                                                 # the generator belongs to another team and may be saved right now: try again
                tmp = f if OWN else f.with_name(f".{os.getpid()}.{f.name}")        # storeys of other buildings are built side by side and may want the same door
                r = subprocess.run([sys.executable, str(gen), "--custom", base, f"w={w:.3f}", f"h={h:.3f}", f"t={t:.3f}", f"hand={hand}", f"out={tmp}"], capture_output=True, text=True, cwd=gen.parent)
                if not r.returncode and tmp is not f and tmp.exists(): tmp.replace(f)
                if not r.returncode and f.exists(): break
                time.sleep(2)
            else: s.L.problems.append(f"door {o.id}: {o.w:.3f}x{o.h:.2f} t{o.t:.3f} has no matching asset and the generator failed ({r.returncode}): {(r.stderr or r.stdout).strip()[-160:]}"); return None
        return name

    def doors(s):
        L = s.L
        for o in L.open:
            rm, rp = o.rm, o.rp; kinds = {r.kind for r in (rm, rp) if r}; d = o.d; roles = {r.role for r in (rm, rp) if r}
            if o.kind == "elevator": base = "elevator_door"
            elif o.kind == "shelter": base = "door_shelter"
            elif o.kind == "wc": base = "door_office"
            elif o.kind in ("glass", "sliding"): base = "door_glass"
            elif o.kind == "double": base = "door_shaft" if o.h < 2.2 and (kinds & {"utility", "shaft", "wc_acc", "wc_m", "wc_f"} or o.w < 1.25) else "door_double"
            elif o.kind == "single": base = "door_steel" if FIRE.search(o.id) or "office" not in kinds else "door_entry"      # fire doors to stairs, shelters, lift lobby B and service rooms
            else: L.problems.append(f"door {o.id}: unknown kind {o.kind}, left as an open passage"); continue
            to = d.get("open_to"); sign = None
            if o.kind == "elevator": n = o.n if rm and rm.kind == "lift" else -o.n
            elif to is None: n = o.n if (rp and rp.kind not in COMMON) else -o.n
            else: n = o.n if (np.array(to) - o.c) @ o.n > 0 else -o.n
            if base == "door_shaft":
                cup = min((r for r in (rm, rp) if r and r.kind == "utility"), key=lambda r: r.poly.area, default=None)
                if cup is not None:                                             # opens out of the cupboard
                    n = o.n if cup is rm else -o.n; name = cup.d.get("name_he") or ""; hose = any(q["id"] == "fire_cabinet" and q.get("room") == cup.id for q in L.P.get("fixtures", []))
                    sign = "f" if hose or "כיבוי" in name else "e" if "חשמל" in name else None
            x = np.array([n[1], -n[0]]); hand = "r" if base in ("door_office", "door_entry", "door_steel", "door_shelter", "door_glass") and d.get("hinge") and (np.array(d["hinge"]) - o.c) @ x > 0 else "l"
            q = s.pick(base, o.w, o.h, o.t, hand, sign)
            if not q: L.problems.append(f"door {o.id}: no asset of family {base}"); continue
            id = q[1] if q[2] else s.custom_door(base, o, hand) or q[1]
            office = next((r.office for r in (rm, rp) if r and r.kind == "office"), 0)
            s.add(id, o.c, n, office=office if o.kind != "elevator" else 0, part="doors", ref=o.id); o.front = n

    def leaf_face(s, id, z, side):
        """how far the front (side 1) or back (-1) of a door leaf stands off the middle of the wall, on the axis at height z"""
        d = []
        for _, P in asset_tris(id, "LOD0", OUT):
            a, b, c = (P[:, i, :2].astype(float) - (.013, z) for i in range(3)); X = lambda u, v: u[:, 0] * v[:, 1] - u[:, 1] * v[:, 0]; w = np.stack([X(b, c), X(c, a), X(a, b)], 1); k = w.sum(1); ok = (abs(k) > 1e-9) & ((w * np.sign(k)[:, None]) >= 0).all(1)
            d += (-(w[ok] * P[ok, :, 2]).sum(1) / k[ok] * side).tolist()
        return max(d) if d else None

    # ------------------------------------------------------------------------------------------------ helpers for wall-mounted things
    def solid_all(s):
        if not hasattr(s, "_solid"): s._solid = unary_union([s.L.mass, s.L.ext, s.L.piers] + [pt.wall_poly(w) for w in s.L.low if w["kind"] != "parapet" and not w.get("cubicle")])
        return s._solid

    def back(s, p, n, reach=.6, low=True):
        """distance from p backwards (against n) to the next masonry face"""
        g = LineString([p, np.asarray(p) - np.asarray(n) * reach]).intersection(s.solid_all() if low else s.L.mass)
        return None if g.is_empty else float(Point(p).distance(g))

    def wall_item(s, id, p, n, depth_plan, room, wd=None, ref=None, high=False, **k):
        """snap the back of an item to the wall behind it; p = centre of the plan footprint"""
        v = CAT.get(id, {}); D = v.get("size", [0, depth_plan])[1]; n = np.asarray(n, float); p = np.asarray(p, float)
        b = s.back(p, n, max(.6, depth_plan / 2 + .25), low=not high)
        if b is None or abs(b - depth_plan / 2) > .14:
            s.L.notes.append(f"{ref or id} at {np.round(p, 2).tolist()}: wall {'not found' if b is None else f'{b - depth_plan / 2:+.2f} m away'} behind it"); c = p - n * depth_plan / 2
        else: c = p - n * b
        return s.add(id, c + n * (D / 2 + .001), n, wd=wd, office=room.office if room else 0, part=k.pop("part", "sanitary"), ref=ref, **k)

    # ------------------------------------------------------------------------------------------------ sanitary
    def sanitary(s):
        L = s.L
        for i, f in enumerate(L.P.get("fixtures", [])):
            r = L.by_id.get(f.get("room")) or L.room_at(f["p"], .3); a = math.radians(f.get("rot", 0) + 90); n = np.array([math.cos(a), math.sin(a)]); id = f["id"]; wd = f.get("wd"); ref = f.get("uid") or f"{f.get('room')}:{id}:{i}"
            if id == "wc_pan" and wd and wd[1] > .64: id = "wc_pan_acc"
            v = CAT.get(id)
            if id in ("table_meeting", "chair_meeting") or (v and not v.get("mount") and "sanitary" not in str(v.get("group")) and v.get("group") != "service"): s.add(id, f["p"], rot=f.get("rot", 0), wd=wd, part="furniture", ref=ref, **{k: f[k] for k in ("v", "s") if k in f}); continue
            if v is None: L.problems.append(f"fixture {id} in {f.get('room')} has no asset"); continue
            if "variants" in v and f.get("v"): id = v["variants"][int(f["v"])] if int(f["v"]) < len(v["variants"]) else id; v = CAT[id]
            depth = (wd or v["size"])[1]; stretch = v.get("stretch"); bb = v["bbox"]; W = 2 * max(abs(bb[0][0]), abs(bb[1][0])); D = 2 * max(abs(bb[0][1]), abs(bb[1][1]))
            sw = [wd[0] + W - v["size"][0], D] if stretch and wd and abs(wd[0] - v["size"][0]) > .004 else None
            if "wall" in (v.get("mount") or ""): s.wall_item(id, f["p"], n, depth, r, wd=sw, ref=ref, high=id in ("mirror_wall",) or bool(f.get("z")), z=f.get("z", 0))
            else: s.add(id, f["p"], n, z=f.get("z", 0), wd=sw, office=r.office if r else 0, part="sanitary", ref=ref)
        s.cubicles(); s.symbols()

    def cubicles(s):
        L = s.L; rows = {}
        for d in L.cubicle_doors: rows.setdefault(d["wall"], []).append(d)
        for wid, ds in rows.items():
            w = L.walls.get(wid) or next((q for q in L.low if q["id"] == wid), None)
            if not w: L.problems.append(f"cubicle row {wid} has no wall"); continue
            a, b = np.array(w["a"], float), np.array(w["b"], float); u = unit(b - a); d0 = ds[0]; n = left(u)
            if d0.get("open_to") is not None and (np.array(d0["open_to"]) - np.array(d0["c"])) @ n > 0: n = -n        # n = out of the cubicle
            x = np.array([n[1], -n[0]]); org = np.array(d0["c"], float); room = L.room_at(org - n * .4, .3) or L.room_at(org + n * .4, .3)
            seps = []
            for q in L.low:
                if not q.get("cubicle") or q["id"] == wid: continue
                m = (np.array(q["a"], float) + np.array(q["b"], float)) / 2; e = unit(np.array(q["b"], float) - np.array(q["a"], float))
                if abs(e @ n) > .95 and abs(float((m - org) @ n) + .75) < .45: seps.append((float((m - org) @ x), "panel"))
            xs = [float((np.array(d["c"]) - org) @ x) for d in ds]
            for k in (-1, 1):                                                  # masonry at both ends of the row, 0.7 m behind the fronts
                far = (min(xs) if k < 0 else max(xs)); g = LineString([org + x * far - n * .5, org + x * (far + k * 1.2) - n * .5]).intersection(s.solid_all())
                if not g.is_empty: seps.append((far + k * float(Point(org + x * far - n * .5).distance(g)), "wall"))
            seps.sort()
            for d, xc in sorted(zip(ds, xs), key=lambda q: q[1]):
                lo = max((q for q in seps if q[0] < xc), default=None); hi = min((q for q in seps if q[0] > xc), default=None)
                if not lo or not hi: L.problems.append(f"cubicle {d['id']}: no side wall found"); continue
                w_ = hi[0] - lo[0]; base = "wc_partition_w92" if abs(w_ - .92) < abs(w_ - .90) else "wc_partition"; W0 = .92 if base.endswith("92") else .90
                id = base + ("_front" if lo[1] == "wall" else ""); v = CAT[id]; bb = v["bbox"]; W = 2 * max(abs(bb[0][0]), abs(bb[1][0])); D = 2 * max(abs(bb[0][1]), abs(bb[1][1]))
                s.add(id, org + x * (lo[0] + hi[0]) / 2 - n * .75, n, wd=[W + w_ - W0, D] if abs(w_ - W0) > .004 else None, part="sanitary", ref=d["id"])
            last = max(xs); hi = min((q for q in seps if q[0] > last), default=None)
            if hi and hi[1] == "panel": s.add("wc_partition_end", org + x * hi[0] - n * .75, n, part="sanitary", ref=wid + ":end")

    def symbols(s):
        L = s.L; known = {"vanity_counter", "balustrade_corner", "shower_tray", "shower_seat", "grab_bar", "folding_changing_table", "emergency_toilet", "ceiling_batten", "tactile_strip", "air_grille", "vent_sleeve", "riser_box", "inner_panel"}; s.batten_rooms = set()
        for i, y in enumerate(L.P.get("symbols", [])):
            nm, g = y["name"], Polygon(y["poly"]); r = L.by_id.get(y.get("room")); ref = y.get("uid") or f"{y.get('room')}:{nm}:{i}"; c = np.array(g.centroid.coords[0])
            if nm not in known:
                if g.intersection(L.inner).area > 1e-4: L.problems.append(f"symbol {nm} in {y.get('room')} is not modelled")
                else: L.notes.append(f"symbol {nm} in {y.get('room')} lies outside of the shell and belongs to the facade")
                continue
            if nm in ("vanity_counter", "balustrade_corner", "tactile_strip", "air_grille", "vent_sleeve", "riser_box", "inner_panel"): continue        # part of the basin modules, of the facade, of interior_core.fittings
            R = np.array(ring(g.minimum_rotated_rectangle.exterior.coords)); e = [(math.dist(R[k], R[(k + 1) % 4]), unit(R[(k + 1) % 4] - R[k])) for k in (0, 1)]; (l, u), (w, v) = sorted(e, key=lambda q: -q[0])
            if nm == "ceiling_batten":
                s.batten_rooms.add(y.get("room")); s.lamp("lamp_linear_120", c, math.degrees(math.atan2(u[1], u[0])), L.top - .006 if r and r.kind == "mamad" else CEIL, 0, ref=ref); continue
            if nm == "emergency_toilet": s.add("emergency_toilet", c, rot=y.get("rot", 0), part="shelter", ref=ref); continue
            # facing: away from the nearest wall, for bars and seats across their long side
            best = None
            for n in ((v, -v) if nm != "shower_tray" else (u, -u, v, -v)):
                b = s.back(c, n, 1.2)
                if b is not None and (best is None or b < best[0]): best = (b, n)
            if best is None: L.problems.append(f"{ref}: no wall near {nm}"); continue
            n = best[1]; depth = w if nm != "shower_tray" else abs(float((R.max(0) - R.min(0)) @ np.abs(n)))
            if nm == "shower_tray":
                x = np.array([n[1], -n[0]]); ext = [np.ptp(R @ x), np.ptp(R @ n)]
                s.add("shower_tray", c, n, wd=ext, part="sanitary", ref=ref); s.wall_item("shower_set", c, n, ext[1], r, ref=ref + ":set"); continue
            id = {"shower_seat": "shower_seat", "grab_bar": "grab_bar", "folding_changing_table": "changing_table"}[nm]
            sw = [l, .08] if id == "grab_bar" else None
            if id == "changing_table": p = c - n * (best[0] - .001 - .055); s.add(id, c - n * (best[0] - .0555), n, part="sanitary", ref=ref)
            else: s.add(id, c - n * (best[0] - CAT[id]["size"][1] / 2 - .001), n, wd=sw, part="sanitary", ref=ref)

    # ------------------------------------------------------------------------------------------------ lamps
    def lamp(s, id, p, rot, z, office=0, wd=None, ref=None):
        it = s.add(id, p, rot=rot, z=z, wd=wd, office=office, part="lights", ref=ref)
        if not it: return
        v = CAT[id]; bb = v["bbox"]; L0 = v.get("light") or {"lm": 1000}
        size = [(wd or [bb[1][0] - bb[0][0]])[0], bb[1][1] - bb[0][1]]; k = size[0] / (bb[1][0] - bb[0][0])
        s.lamps.append(dict(office=int(office), c=[round(float(p[0]), 3), round(float(p[1]), 3), round(z + bb[0][2], 3)], size=[round(size[0], 3), round(size[1], 3)], rot=round(rot % 360, 2), klm=round(L0["lm"] / 1000 * k, 3),
                            color=colour(id), kind=id))

    def lights(s):
        B, L = s.B, s.L
        for r in L.rooms:
            if r.kind == "office": s.office_lamps(r); s.ceiling_kit(r)
            elif r.kind in WET:
                k = max(1, round(r.poly.area / 2.4)); s.downlights(r.poly.difference(s.solid_all()), k, .45)
            elif r.kind == "utility" and r.poly.area > 3: s.lamp("lamp_linear_120", r.poly.representative_point().coords[0], 0 if np.ptp(np.array(r.poly.bounds)[[0, 2]]) > np.ptp(np.array(r.poly.bounds)[[1, 3]]) else 90, CEIL, 0, ref=r.id)
            elif r.kind == "utility" and not OWN and not r.poly.buffer(-.35).is_empty: s.downlights(r.poly.difference(s.solid_all()), 1, .3)      # a closet that one can step into (STATUS has none)
            elif r.kind == "mamad" and r.id not in getattr(s, "batten_rooms", set()):
                for x0, y0, x1, y1 in rect_cover(r.poly):
                    w, h = x1 - x0, y1 - y0; k = max(1, round(w * h / 8))
                    if w * h < 3: continue
                    for i in range(k): t = (i + .5) / k; s.lamp("lamp_linear_120", (x0 + w * t, (y0 + y1) / 2) if w > h else ((x0 + x1) / 2, y0 + h * t), 90 if w > h else 0, L.top - .006, 0, ref=r.id)
        U = unary_union([mitre(r.poly, .004) for r in L.rooms if r.kind in COMMON and r.role not in ("lift", "hall")]); U = mitre(mitre(U, .006), -.01).difference(L.mass)
        for p in polys(U):                                                     # parts of the common area without a light line
            rest = mitre(p.difference(unary_union([mitre(b, 1.15) for b in B.lines] or [Polygon()])), -.35)
            for q in polys(rest):
                if q.area > .15: s.downlights(mitre(q, .35).intersection(p), max(1, round(q.area / 2.2)), .3)
        for r in L.rooms:
            if r.role == "lift":
                x0, y0, x1, y1 = r.poly.bounds; w, h = x1 - x0, y1 - y0; k = max(2, round(max(w, h) / 1.55))
                for i in range(k):
                    for q in (-.5, .5): t = (i + .5) / k; s.lamp("lamp_downlight", ((x0 + x1) / 2 + q * 1.1, y0 + h * t) if h > w else (x0 + w * t, (y0 + y1) / 2 + q * 1.1), 0, CEIL, 0, ref=r.id)
        for d in L.P.get("stairs", []):                                        # stairs: battens under the slab above the arrival and under the half landing
            r = L.by_id.get(d["id"]); F = d["flights"]; land = Polygon(d["landing"]) if d.get("landing") else None; hole = unary_union([Polygon(q) for q in L.P["slab"]["holes"]])
            a = (r.poly if r else Polygon(d["poly"])).difference(hole)
            if a.area > .5: q = max(polys(mitre(a, -.2)) or [a], key=lambda q: q.area); c = q.centroid.coords[0]; x0, y0, x1, y1 = q.bounds; s.lamp("lamp_linear_120", c, 0 if x1 - x0 > y1 - y0 else 90, L.top, 0, ref=d["id"])
            if land is not None: rh = L.h / sum(f["risers"] for f in F); z = F[0]["risers"] * rh - .20; c = land.centroid.coords[0]; x0, y0, x1, y1 = land.bounds; s.lamp("lamp_linear_120", c, 0 if x1 - x0 > y1 - y0 else 90, z, 0, ref=d["id"] + ":landing")

        if B.public: B.public.lamps(s)

    def downlights(s, g, k, edge):
        """k downlights spread evenly over a region"""
        for p in polys(g):
            q = mitre(p, -edge); q = q if q.area > .02 else mitre(p, -edge * .5); G = s.lattice(q, .15, np.array(q.centroid.coords[0]), np.array([1.0, 0])) if not q.is_empty else np.zeros((0, 2))
            m = max(1, round(k * p.area / max(1e-6, sum(x.area for x in polys(g)))))
            if len(G) == 0: s.lamp("lamp_downlight", p.representative_point().coords[0], 0, CEIL, 0); continue
            m = min(m, len(G)); C = G[np.linspace(0, len(G) - 1, m).astype(int)].astype(float)
            for _ in range(12): a = np.argmin(((G[:, None] - C[None]) ** 2).sum(-1), 1); C = np.array([G[a == i].mean(0) if (a == i).any() else C[i] for i in range(m)])
            for c in C:
                c = c if p.covers(Point(c).buffer(.08)) else G[np.argmin(((G - c) ** 2).sum(1))]; s.lamp("lamp_downlight", c, 0, CEIL, 0)

    # ------------------------------------------------------------------------------------------------ signs, call panels, safety
    def signs(s):
        B, L = s.B, s.L; lv = number(L.level); num = lambda r: r.id.split("-")[-1].lstrip("0")
        for o in L.open:
            rs = [(o.rm, -o.n), (o.rp, o.n)]; com = next(((r, n) for r, n in rs if r and r.kind in COMMON), None); oth = next((r for r, _ in rs if r and (com is None or r is not com[0])), None)
            if not com or not oth: continue
            r, n = com; x = np.array([n[1], -n[0]]); hinge = np.array(o.d["hinge"] if o.d.get("hinge") else o.c); side = -1 if (hinge - o.c) @ x > 0 else 1; face = o.c + n * o.t / 2
            f = next((f for f in L.faces if f.room is r and any(q[4] is o for q in f.notch)), None)
            if o.kind == "single" and oth.kind == "office":
                id = f"sign_office_{num(oth)}"
                if o.id in B.portal: g, c, t = B.portal[o.id]; p = g.p + g.d * c + g.n * t
                else: p = face + x * side * (o.w / 2 + .19)
                if id in CAT or (ROOT / f"assets/furniture/{id}.glb").exists(): s.add(id, p, n, office=oth.office, part="signs", ref=o.id)
                m = -n; q = o.c + m * o.t / 2 + x * side * (o.w / 2 + .30)
                if L.mass.distance(Point(q - m * .02)) < .001 and oth.poly.covers(Point(q + m * .05)): s.add("wall_switch", q, m, office=oth.office, part="fittings", ref=o.id)
                q = o.c + m * o.t / 2 + x * side * (o.w / 2 + .46)
                if L.mass.distance(Point(q - m * .02)) < .001 and oth.poly.covers(Point(q + m * .05)): s.add("thermostat", q, m, office=oth.office, part="fittings", ref=o.id)
            if oth.kind in WET and o.kind in ("wc", "single", "double"):
                id = {"wc_m": "sign_wc_m", "wc_f": "sign_wc_f", "wc_acc": "sign_wc_acc"}[oth.kind]
                w = (CAT.get(id) or {}).get("size", [.15])[0] / 2; done = False
                for sd in (side, -side) if f is not None else ():              # beside the frame, 18 cm from the opening or centred on what a short wall leaves
                    c = float((face + x * sd * o.w / 2 - f.p) @ f.d); k = 1 if float(x * sd @ f.d) > 0 else -1
                    end = min([f.L] + [a - .05 for a, *_ in f.notch if a > c + .01]) if k > 0 else max([0.0] + [q[1] + .05 for q in f.notch if q[1] < c - .01]); room = abs(end - c) - .05
                    if room < 2 * w + .02: continue
                    p = f.p + f.d * (c + k * min(max(.18, .05 + w + .01), .05 + room / 2 if room < .28 else .18)); s.add(id, p, n, part="signs", ref=o.id); done = True; break
                if not done:                                                   # no room beside the door: on the leaf
                    t = s.leaf_face(next((i["id"] for i in s.items if i.get("ref") == o.id and i["part"] == "doors"), ""), 1.55, 1 if o.front @ n > 0 else -1)
                    if t is not None: s.add(id, o.c + n * t, n, part="signs", ref=o.id)
                    else: L.problems.append(f"{id}: no place at door {o.id}")
            if oth.kind == "stairs" and r.poly.area > 1:
                p = o.c + n * (o.t / 2 + .55)
                if r.poly.covers(Point(p).buffer(.2)): s.add("exit_sign", p, rot=math.degrees(math.atan2(n[1], n[0])), z=CEIL, part="signs", ref=o.id)
        # lift walls: one call panel between two lifts, the floor number above it
        done = set()
        for f in L.faces:
            ev = sorted((q for q in f.notch if q[4].kind == "elevator"), key=lambda q: q[0])
            if not ev or f.room is None: continue
            t = max([c[2] for c in B.clad.get(id_(f), [])] or [0])
            if len(ev) > 1: c = (ev[0][1] + ev[1][0]) / 2
            else: c = ev[0][1] + .30 if ev[0][1] + .45 < f.L else ev[0][0] - .30
            p = f.p + f.d * c + f.n * t; s.add("elevator_call", p, f.n, part="signs", ref=ev[0][4].id)
            s.add(f"sign_floor_{lv}", p + f.d * 0, f.n, part="signs", ref="floor")
        s.safety()

    def safety(s):
        """hose reel cabinet with extinguisher on a free piece of wall close to the main stairs"""
        B, L = s.B, s.L; best = None
        if any(i["id"] == "fire_cabinet" for i in s.items): return               # drawn in the plan
        st = [o for o in L.open if any(r and r.kind == "stairs" for r in (o.rm, o.rp))]
        if not st: return
        for o in st[:2]:
            best = None
            for f in L.faces:
                if f.room is None or f.room.kind not in COMMON or f.room.role or f.room.poly.area < 3: continue
                iv = s.B.free_iv(f, .14)
                for a, b in iv:
                    for x0, x1, t in B.clad.get(id_(f), []):
                        if x0 < b and x1 > a: (a, b) = (x1 + .02, b) if x0 - a < b - x1 else (a, x0 - .02)
                    if b - a < 1.05: continue
                    c = min(max(float((o.c - f.p) @ f.d), a + .52), b - .52); p = f.p + f.d * c; d = math.dist(p, o.c)
                    q = rect(p, f.d, -.5, .5, -1.25, -.02) if left(f.d) @ f.n < 0 else rect(p, f.d, -.5, .5, .02, 1.25)
                    if d < 14 and (best is None or d < best[0]) and f.room.poly.covers(q) and all(Point(p).distance(Point(z["p"])) > 1.2 for z in s.items if z["id"] == "fire_cabinet"): best = (d, p, f.n)
            if best: s.add("fire_cabinet", best[1] + best[2] * (.125 + .001), best[2], part="fittings", ref="safety:" + o.id)

    def furniture(s):
        """things the plan draws in the shelters and lobbies (key `common` of the layout file)"""
        L = s.L; C = s.layout.get("common") or {}; C = C.get("plan", C) if isinstance(C, dict) else {}
        have = {(i["id"], round(i["p"][0], 1), round(i["p"][1], 1)) for i in s.items}
        for i in C.get("items", []):
            if (i["id"], round(i["p"][0], 1), round(i["p"][1], 1)) in have or i["id"].startswith("lamp_"): continue
            k = {q: i[q] for q in ("v", "s") if q in i}; s.add(i["id"], i["p"], rot=i.get("rot", 0), z=i.get("z", 0), wd=i.get("wd"), part="furniture", ref="common", **k)
        if C.get("walls"): L.notes.append(f"layout common has {len(C['walls'])} walls that are not built here")
        for r in L.rooms if not OWN else ():                                     # other buildings: every room that is no office has its furniture under its own name
            q = (s.layout.get(r.id) or {}).get("plan") or {} if r.kind != "office" else {}
            for i in q.get("items", []) + q.get("extras", []):
                if not i["id"].startswith("lamp_"): s.add(i["id"], i["p"], rot=i.get("rot", 0), z=i.get("z", 0), wd=i.get("wd"), part="furniture", ref=r.id, **{k: i[k] for k in ("v", "s") if k in i})

    def build(s):
        for f in (s.doors, s.sanitary, s.lights, s.signs, s.furniture): s.B.public.safely(s.L, f.__name__, f) if s.B.public else f()
        if s.missing: s.L.notes.append(f"left out, not in the library of this building: {', '.join(sorted(s.missing))}")
        for l in s.B.lamps: s.lamps.append({**l, "c": [round(float(q), 3) for q in l["c"]], "size": [round(float(q), 3) for q in l["size"]], "rot": round(float(l["rot"]) % 360, 2), "klm": round(float(l["klm"]), 3), "color": colour(l["kind"])})


id_ = id
