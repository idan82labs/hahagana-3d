"""Doors, sanitary ware, lamps and signs of one storey as instances of the furniture catalogue, and the lamp list for the ray tracer."""
import json, math, subprocess, sys
import cv2
import numpy as np
import shapely
from scipy.ndimage import minimum_filter1d
from shapely.geometry import LineString, MultiPolygon, Point, Polygon, box
from shapely.ops import unary_union
from interior_plan import *
from interior_parts import CEIL, GAP, POCKET, TOP, rect_cover

CAT = json.loads((ROOT / "data/furniture.json").read_text())
MAT = json.loads((ROOT / "data/materials.json").read_text())
rot_of = lambda n: round(math.degrees(math.atan2(n[1], n[0])) - 90, 3) % 360          # front (+y of the asset) looks along n
OUT, CUSTOM = ROOT, set()             # root of the generated files, names of the doors made here
LAYOUT = lambda lv: ROOT / f"data/layouts/{lv}.json"


class Fit:
    def __init__(s, B):
        s.B, s.L, s.items, s.lamps = B, B.L, [], []
        f = LAYOUT(s.L.src); s.layout = json.loads(f.read_text()) if f.exists() else {}
        if not s.layout: s.L.problems.append(f"data/layouts/{s.L.src}.json is missing: ceiling lamps placed without regard to the drawn partitions, no shelter furniture")
        s.common = unary_union([r.poly for r in s.L.rooms if r.kind in COMMON])

    def add(s, id, p, n=None, rot=None, z=0.0, wd=None, office=0, part="fittings", ref=None, **k):
        if id not in CAT and "/" not in id and not (ROOT / f"assets/furniture/{id}.glb").exists(): s.L.problems.append(f"asset {id} ({ref or ''}) is not in the catalogue"); return None
        it = {"id": id, "p": [round(float(p[0]), 4), round(float(p[1]), 4)], "z": round(float(z), 4), "rot": round(float(rot if rot is not None else rot_of(n)), 2) % 360, "office": int(office), "part": part}
        if wd: it["wd"] = [round(float(q), 4) for q in wd]
        if ref: it["ref"] = ref
        it.update(k); s.items.append(it); return it

    # ------------------------------------------------------------------------------------------------ doors
    def pick(s, base, w, h, t, hand):
        """asset of family `base` for an opening w x h in a wall t; (id, exact?)"""
        best = None
        for k, v in CAT.items():
            if "opening" not in v or not (k == base or k.startswith(base + "_")) or k.endswith("_r") != (hand == "r"): continue
            ow, oh = v["opening"]; lo, hi = v["wall_fit"]
            dw, dh, dt = ow - w, abs(oh - h), max(lo - t, t - hi, 0.0)
            ok = -.0155 < dw < .0355 and dh < .031 and dt < .004
            cost = abs(dw) * (1 if dw >= -.0155 else 6) + dh * 1.5 + dt * 1.2 + (0 if ok else 1)
            if best is None or cost < best[0]: best = (cost, k, ok, dw, oh - h, dt)
        return best

    def custom_door(s, base, o, hand):
        """exact-fit door from the generator of the furniture catalogue for sizes the catalogue lacks -> path of the asset"""
        name = f"assets/geo/bld_{base}_w{o.w * 1000:.0f}_h{o.h * 1000:.0f}_t{o.t * 1000:.0f}{'_r' if hand == 'r' else ''}.glb"; f = OUT / name; gen = ROOT / "pipeline/furniture/furniture_service_build.py"; CUSTOM.add(f.name)
        if not f.exists() or f.stat().st_mtime < (gen.parent / "furniture_service_doors.py").stat().st_mtime:
            r = subprocess.run([sys.executable, str(gen), "--custom", base, f"w={o.w:.3f}", f"h={o.h:.3f}", f"t={o.t:.3f}", f"hand={hand}", f"out={f}"], capture_output=True, text=True, cwd=gen.parent)
            if r.returncode or not f.exists(): s.L.problems.append(f"door {o.id}: {o.w:.3f}x{o.h:.2f} t{o.t:.3f} has no matching asset and the generator failed: {r.stderr.strip()[-160:]}"); return None
        return name

    def doors(s):
        L = s.L
        for o in L.open:
            rm, rp = o.rm, o.rp; kinds = {r.kind for r in (rm, rp) if r}; d = o.d; roles = {r.role for r in (rm, rp) if r}
            if o.kind == "elevator": base = "elevator_door"
            elif o.kind == "shelter": base = "door_shelter"
            elif o.kind == "wc": base = "door_office"
            elif o.kind in ("glass", "sliding"): base = "door_glass"
            elif o.kind == "double": base = "door_double" if o.h > 2.2 else "door_shaft"
            elif o.kind == "single": base = "door_entry" if "office" in kinds else "door_steel"       # fire doors to stairs, shelters and service rooms
            else: L.problems.append(f"door {o.id}: unknown kind {o.kind}, left as an open passage"); continue
            if o.kind == "elevator":
                e = next((r for r in (rm, rp) if r and r.kind == "lift"), None); n = o.n if e is rm else -o.n
            else:
                to = d.get("open_to")
                if to is None: n = o.n if (rp and rp.kind not in COMMON) else -o.n
                else: n = o.n if (np.array(to) - o.c) @ o.n > 0 else -o.n
                if base == "door_shaft": n = o.n if (rm and rm.kind == "utility" and not (rp and rp.kind == "utility" and rp.poly.area < rm.poly.area)) else -o.n      # opens out of the cupboard
            x = np.array([n[1], -n[0]]); hand = "r" if base in ("door_office", "door_entry", "door_steel", "door_shelter", "door_glass") and d.get("hinge") and (np.array(d["hinge"]) - o.c) @ x > 0 else "l"
            q = s.pick(base, o.w, o.h, o.t, hand)
            if not q: L.problems.append(f"door {o.id}: no asset of family {base}"); continue
            id = q[1] if q[2] else s.custom_door(base, o, hand) or q[1]
            office = next((r.office for r in (rm, rp) if r and r.kind == "office"), 0)
            s.add(id, o.c, n, office=office if o.kind != "elevator" else 0, part="doors", ref=o.id); o.front = n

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
            if "wall" in (v.get("mount") or ""): s.wall_item(id, f["p"], n, depth, r, wd=sw, ref=ref, high=id in ("mirror_wall",))
            else: s.add(id, f["p"], n, wd=sw, office=r.office if r else 0, part="sanitary", ref=ref)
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
        L = s.L; known = {"vanity_counter", "balustrade_corner", "shower_tray", "shower_seat", "grab_bar", "folding_changing_table", "emergency_toilet", "ceiling_batten", "tactile_strip", "air_grille", "vent_sleeve", "riser_box"}; s.batten_rooms = set()
        for i, y in enumerate(L.P.get("symbols", [])):
            nm, g = y["name"], Polygon(y["poly"]); r = L.by_id.get(y.get("room")); ref = y.get("uid") or f"{y.get('room')}:{nm}:{i}"; c = np.array(g.centroid.coords[0])
            if nm not in known: L.problems.append(f"symbol {nm} in {y.get('room')} is not modelled"); continue
            if nm in ("vanity_counter", "balustrade_corner", "tactile_strip", "air_grille", "vent_sleeve", "riser_box"): continue        # part of the basin modules, of the facade, of interior_core.fittings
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
        v = CAT[id]; bb = v["bbox"]; L0 = v.get("light") or {"lm": 1000}; em = [m for m in v.get("materials", []) if (MAT.get(m) or {}).get("emit")]
        size = [(wd or [bb[1][0] - bb[0][0]])[0], bb[1][1] - bb[0][1]]; k = size[0] / (bb[1][0] - bb[0][0])
        s.lamps.append(dict(office=int(office), c=[round(float(p[0]), 3), round(float(p[1]), 3), round(z + bb[0][2], 3)], size=[round(size[0], 3), round(size[1], 3)], rot=round(rot % 360, 2), klm=round(L0["lm"] / 1000 * k, 3),
                            color=(MAT[em[0]]["emit"]["color"] if em else "#fff1dc"), kind=id))

    def frame(s, r):
        """raster (4 cm) of an office in the frame of its facade: distance to walls, to the partitions of layout `plan`, and the rooms these form"""
        B, L = s.B, s.L; org, u, mod, f = B.grid_of(r); n = left(u); lay = ((s.layout.get(r.id) or {}).get("plan") or {}); P = unary_union([pt.wall_poly(w) for w in lay.get("walls", []) if pt.full_height(w)] or [Polygon()])
        free = r.poly.difference(unary_union([L.mass, B.pocket])); q = Q = type("Q", (), {})(); Q.org, Q.u, Q.n, Q.mod, Q.P, Q.free = org, u, n, mod, P, free; g = Q.g = .04
        tile = mod / 2 if mod < 1.5 else mod / 4 if mod > 1.9 else .6; Q.tile = tile if .45 < tile < .75 else .6
        C = np.concatenate([np.array(k.exterior.coords) for k in polys(free)])[:, :2] - org; Q.x0, Q.x1, Q.y0, Q.y1 = (C @ u).min(), (C @ u).max(), (C @ n).min(), (C @ n).max()
        W, H = int((Q.x1 - Q.x0) / g) + 5, int((Q.y1 - Q.y0) / g) + 5

        def mask(G):
            m = np.zeros((H, W), np.uint8)
            for k in polys(G):
                for j, c in enumerate([k.exterior, *k.interiors]):
                    c = np.array(c.coords)[:, :2] - org; cv2.fillPoly(m, [np.round(np.c_[(c @ u - Q.x0) / g + 2, (c @ n - Q.y0) / g + 2] * 16).astype(np.int32)], 0 if j else 1, shift=4)
            return m
        Q.m = mask(free); Q.dt = cv2.distanceTransform(np.pad(Q.m, 1), cv2.DIST_L2, 5)[1:-1, 1:-1] * g; Q.dp = cv2.distanceTransform(1 - mask(P), cv2.DIST_L2, 5) * g if not P.is_empty else np.full((H, W), 99.0, np.float32)
        Q.lab = cv2.connectedComponents((Q.m & (Q.dp > .07) & (Q.dt > .07)).astype(np.uint8), connectivity=4)[1]; k = int(.75 / g); F = MultiPolygon([q for q in B.fields if q.intersects(free)]); df = np.maximum(cv2.distanceTransform(np.pad(mask(F), 1), cv2.DIST_L2, 5)[1:-1, 1:-1] * g + .14, 0) if not F.is_empty else Q.dt; df = np.where(df < .15, 0, df) if not F.is_empty else df
        Q.lamp = np.minimum(minimum_filter1d(np.minimum(Q.dt, df), 2 * k + 1, axis=0, mode="constant"), minimum_filter1d(Q.dp, 2 * k + 1, axis=0, mode="nearest") + .05)
        Q.at = lambda x, y: (np.clip(np.round((np.asarray(y) - Q.y0) / g + 2).astype(int), 0, H - 1), np.clip(np.round((np.asarray(x) - Q.x0) / g + 2).astype(int), 0, W - 1))
        Q.world = lambda x, y: org + u * x + n * y; Q.xy = lambda i, j: ((np.asarray(j) - 2) * g + Q.x0, (np.asarray(i) - 2) * g + Q.y0); return Q

    def office_lamps(s, r):
        """rows across the main facade on every second module, one fitting per 7-9 m2, clear of the partitions of layout `plan`"""
        B, A = s.B, r.poly.area; Q = r.q = s.frame(r); mod, tile = Q.mod, Q.tile; pu = mod * 2 if mod < 1.5 else mod if mod > 1.9 else 2.7; pv = max(tile * 3, round(8.0 / pu / tile) * tile); depth = Q.y1 - max(0.0, Q.y0)
        rows = max(1, round(depth / pv)); step = max(tile, round(depth / rows / tile) * tile) if rows < 5 else pv; clear = .195
        sh = np.array(sorted([(a * tile / 2, b * tile / 2) for a in range(-3, 4) for b in range(-4, 5)], key=lambda q: abs(q[0]) * 1.6 + abs(q[1]))); best = None
        for par in (.5, 0.0) if mod < 1.5 else (0.0,):                            # lamps between or on the mullion axes, whichever clears the partitions better
            for yo in (.5, .35, .65):
                got, miss = [], 0
                for i in range(math.floor(Q.x0 / pu) - 1, math.ceil(Q.x1 / pu) + 2):
                    for j in range(int(depth / step) + 2):
                        x, y = (i + par) * pu, (j + yo) * step; k = Q.at(x, y)
                        if not (Q.x0 < x < Q.x1 and Q.y0 < y < Q.y1) or not Q.m[k]: continue
                        X, Y = x + sh[:, 0], y + sh[:, 1]; w = Q.at(X, Y); ok = (Q.lamp[w] > clear) & ((Q.lab[k] == 0) | (Q.lab[w] == Q.lab[k]))
                        for g in got[-60:]: ok &= (np.abs(X - g[0]) > 1.0) | (np.abs(Y - g[1]) > 1.75)
                        q = np.flatnonzero(ok)
                        if len(q): got.append((X[q[0]], Y[q[0]], abs(sh[q[0]]).sum()))
                        else: miss += 1
                cost = sum(g[2] for g in got) + 1.2 * miss + 1.5 * abs(len(got) - A / 8.0) + (.4 if yo != .5 else 0)
                if best is None or cost < best[0] - 1e-6: best = (cost, got)
        pts = [(g[0], g[1]) for g in best[1]]; ang = math.degrees(math.atan2(Q.n[1], Q.n[0])); out = []

        def put(id, x, y, a): p = Q.world(x, y); s.lamp(id, p, a, B.board_z(p), r.office); out.append(p)
        for x, y in pts: put("lamp_linear", x, y, ang)
        for c in range(1, Q.lab.max() + 1):                                      # rooms of the drawn layout without a lamp of their own, and far corners
            I = np.argwhere(Q.lab == c)
            if len(I) * Q.g ** 2 < 1.1: continue
            I = I[(I % 4 == 0).all(1)] if len(I) > 400 else I; X, Y = Q.xy(I[:, 0], I[:, 1]); k = (I[:, 0], I[:, 1]); room = np.minimum(Q.dt, Q.dp)[k]; area = (Q.lab == c).sum() * Q.g ** 2
            D = np.full(len(I), 9.0)
            for q in pts:
                if Q.lab[Q.at(*q)] == c: D = np.minimum(D, np.hypot(X - q[0], Y - q[1]))
            have = sum(Q.lab[Q.at(*q)] == c for q in pts); want = max(1, round(area / 9.5))
            while have < want:
                if have and D.max() < 2.0: break
                score = np.minimum(D, 3.2) + .35 * np.minimum(1.2, room); opt = [(Q.lamp[k] > clear) if area > 6 else np.zeros(len(I), bool), room > .42, room > .10]; m = next((i for i, o in enumerate(opt) if (o & (D > (2.0 if have else -1))).any()), None)
                if m is None: break
                q = int(np.argmax(np.where(opt[m], score, -9))); id = ("lamp_linear", "lamp_panel", "lamp_downlight_office")[m]; put(id, X[q], Y[q], ang); pts.append((X[q], Y[q])); D = np.minimum(D, np.hypot(X - X[q], Y - Y[q])); have += 1
        return out

    def lattice(s, c, d, org, u):
        n = left(u); q = mitre(c, -.12)
        if q.is_empty: return np.zeros((0, 2))
        C = np.concatenate([np.array(k.exterior.coords) for k in polys(q)])[:, :2] - org; a, b = C @ u, C @ n; I, J = np.meshgrid(np.arange(math.floor(a.min() / d), math.ceil(a.max() / d) + 1), np.arange(math.floor(b.min() / d), math.ceil(b.max() / d) + 1))
        P = org + np.outer(I.ravel() * d, u) + np.outer(J.ravel() * d, n); return P[shapely.contains_xy(q, P[:, 0], P[:, 1])]

    def lights(s):
        B, L = s.B, s.L
        for r in L.rooms:
            if r.kind == "office": r.lamps = s.office_lamps(r); s.ceiling_kit(r)
            elif r.kind in WET:
                k = max(1, round(r.poly.area / 2.4)); s.downlights(r.poly.difference(s.solid_all()), k, .45)
            elif r.kind == "utility" and r.poly.area > 3: s.lamp("lamp_linear_120", r.poly.representative_point().coords[0], 0 if np.ptp(np.array(r.poly.bounds)[[0, 2]]) > np.ptp(np.array(r.poly.bounds)[[1, 3]]) else 90, CEIL, 0, ref=r.id)
            elif r.kind == "mamad" and r.id not in getattr(s, "batten_rooms", set()):
                for x0, y0, x1, y1 in rect_cover(r.poly):
                    w, h = x1 - x0, y1 - y0; k = max(1, round(w * h / 8))
                    if w * h < 3: continue
                    for i in range(k): t = (i + .5) / k; s.lamp("lamp_linear_120", (x0 + w * t, (y0 + y1) / 2) if w > h else ((x0 + x1) / 2, y0 + h * t), 90 if w > h else 0, L.top - .006, 0, ref=r.id)
        U = unary_union([mitre(r.poly, .004) for r in L.rooms if r.kind in COMMON and r.role != "lift"]); U = mitre(mitre(U, .006), -.01).difference(L.mass)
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
            if a.area > .5: c = max(polys(mitre(a, -.2)) or [a], key=lambda q: q.area).centroid.coords[0]; s.lamp("lamp_linear_120", c, 0, L.top, 0, ref=d["id"])
            if land is not None: rh = L.h / sum(f["risers"] for f in F); z = F[0]["risers"] * rh - .20; c = land.centroid.coords[0]; x0, y0, x1, y1 = land.bounds; s.lamp("lamp_linear_120", c, 0 if x1 - x0 > y1 - y0 else 90, z, 0, ref=d["id"] + ":landing")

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

    def ceiling_kit(s, r):
        """air diffusers between the lamps, sprinklers, smoke detectors"""
        if not r.lamps: return
        Q = r.q; t = Q.tile; free = mitre(Q.free, -.35); G = s.lattice(free, t, Q.org + Q.u * t / 2 + Q.n * t / 2, Q.u)
        if not len(G): return
        far = lambda p: np.hypot(*(G - p).T); T = np.min([far(p) for p in r.lamps], 0); E = (G - Q.org); ok = Q.dp[Q.at(E @ Q.u, E @ Q.n)] > .38
        for id, area, clear in (("diffuser_ac", 22, .75), ("smoke_detector", 45, .45), ("sprinkler", 12, .40)):
            if r.poly.area < 6 and id == "diffuser_ac": continue
            M = np.full(len(G), 9.0)
            for _ in range(max(1, round(r.poly.area / area))):
                c = np.where((T > clear) & ok, M + .15 * np.minimum(2.0, T), -1); k = int(np.argmax(c))
                if c[k] < 0: break
                p = G[k]; M = np.minimum(M, far(p)); T = np.minimum(T, far(p)); s.add(id, p, rot=math.degrees(math.atan2(Q.u[1], Q.u[0])), z=s.B.board_z(p), office=r.office, part="ceiling")

    # ------------------------------------------------------------------------------------------------ signs, call panels, safety
    def signs(s):
        B, L = s.B, s.L; lv = int(L.level[1:]); num = lambda r: r.id.split("-")[-1].lstrip("0")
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
                for sd in (side, -side):
                    p = face + x * sd * (o.w / 2 + .18)
                    if f is not None and .09 < float((p - f.p) @ f.d) < f.L - .09 and not any(a - .1 < float((p - f.p) @ f.d) < b + .1 for a, b, *_ in f.notch): s.add(id, p, n, part="signs", ref=o.id); break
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

    def build(s):
        s.doors(); s.sanitary(); s.lights(); s.signs(); s.furniture()
        for l in s.B.lamps: s.lamps.append({**l, "c": [round(float(q), 3) for q in l["c"]], "size": [round(float(q), 3) for q in l["size"]], "rot": round(float(l["rot"]) % 360, 2), "klm": round(float(l["klm"]), 3)})


id_ = id
