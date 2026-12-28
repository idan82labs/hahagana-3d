"""Named views -> data/shots.json (format: PIPELINE.md 3.9). Order in the file = order in the menu. Nothing is typed in: every camera is searched for, judged by what it sees."""
from sight import *                                                                                          # noqa: F401,F403

T = lambda he, en: dict(title_he=he, title_en=en)


def name_of(l): return l.get("name_he") or l["id"], l.get("name_en") or l["id"]
def good(v): return None if v is None else {k: ([round(float(q), 3) for q in x] if isinstance(x, (list, tuple)) else x) for k, x in v.items()}


class Shots:
    def __init__(s, H):
        s.H, s.sky, s.around, s.out, s.notes = H, Sky(H.B, H.bearing), Around(H), {}, []; s.P, s.F = corners(H), before(H); s.L = s.around.L; s.A = s.L["corner"][0] if s.L else (H.main or {"side": "S"})["side"]; s.Bs = s.L["corner"][1] if s.L else "E" if s.A in "SN" else "S"; s.floors = {l["id"]: Floor(H, l) for l in H.levels if H.plans[l["plan"]]}
        s.street(); s.air(); s.inside()

    def add(s, name, group, v, time, title, **more):
        if v: s.out[name] = {**good(v), "time": round(float(time), 2), "group": group, **more, **title}

    def ground(s, x, y):
        d = s.H.all.distance(Point(x, y)); return s.H.ground["ffl"] - .02 - min(max(.01 * (d - 1.5), 0), .16)

    # ------------------------------------------------------------------ outside
    def best(s, side, prefer, highs=(1.72, 3.2, 5.5, 9.0, 14.0, 20.0, 27.0), lens=52, other=None):
        """place in front of a side with the freest sight: angles about its normal, distances, heights"""
        x0, y0, x1, y1 = s.H.box; c = np.array([(x0 + x1) / 2, (y0 + y1) / 2]); n = np.array(SIDES[side], float); base = c + n * ((x1 - x0) / 2 if side in "EW" else (y1 - y0) / 2); best = None; long, deep = (y1 - y0, x1 - x0) if side in "EW" else (x1 - x0, y1 - y0); far = max(78, 1.35 * long, 2.2 * s.H.top); spread = 52 if long < 2.5 * deep else 68   # upright the whole length has to fit in: from further away or more along it
        for a in np.arange(-spread, spread + 1, 8.0):
            u = np.array(vec(ang(n) + a))
            for r in np.arange(14, far, max(4.0, far / 24)):
                p = base + u * r
                for h in highs:
                    e = (float(p[0]), float(p[1]), s.ground(*p) + h); q = frame(e, s.P, s.F)
                    if not q or q[1] > MOST or q[2] > 20 or s.around.inside(e, 1.6): continue
                    cost = .06 * max(0, q[1] - lens) + abs(a - prefer) / 55 + .05 * h + .004 * r + 2 * max(0, .5 - q[3]) + (1.5 if s.around.over(e) else 0)
                    if best is not None and cost > best[0]: continue
                    cost += 5 * s.around.hidden(e) + 2 * s.around.cut(e) + 4 * s.around.foreground(e, *q[:2])     # a roof in front of the ground floor spoils the picture, and so does a garden wall along its lower edge or a neighbour beside the camera
                    if other is not None and math.dist(e[:2], other[:2]) < 14: cost += 1.2
                    if best is None or cost < best[0]: best = (cost, e, q)
        if not best: return None
        look, fov = best[2][:2]; return dict(eye=best[1], look=look, fov=fov, hidden=round(s.around.hidden(best[1]), 2))

    def street(s):
        H, sky = s.H, s.sky; eye = s.L and s.L["eye"]
        if eye: v = dict(eye=eye["eye"], look=eye["look"], fov=eye["fov"])
        else: v = s.best(s.A, 30 if (SIDES[s.A][0] * SIDES[s.Bs][1] - SIDES[s.A][1] * SIDES[s.Bs][0]) > 0 else -30); v and v.pop("hidden")
        s.add("opening", "street", v, sky.dusk, T("הבניין בערב", "The building at dusk")); turn = 1 if (SIDES[s.A][0] * SIDES[s.Bs][1] - SIDES[s.A][1] * SIDES[s.Bs][0]) > 0 else -1; s.turn = turn; done = v["eye"] if v else None
        for name, side, prefer, title in (("front", s.A, -22 * turn, T("החזית הראשית", "Main façade")), ("rear", OPPOSITE[s.A], 26, T("החזית האחורית", "Rear façade"))):
            v = s.best(side, prefer, other=done)
            if v: h = v.pop("hidden"); h > .25 and s.notes.append(f"{name}: {h:.0%} of the façade is hidden"); s.add(name, "street", v, sky.hour_for(ang((-SIDES[side][0], -SIDES[side][1])) + 180, 60, 25) if name == "rear" else sky.hour_for(ang(SIDES[side]), 50, 25), title)
        if H.main: s.add("entrance", "street", s.door(H.main), sky.dusk - .1, T("הכניסה", "Entrance"))
        c = next((d for d in H.doors if d["cafe"]), None)
        if c: s.add("cafe", "street", s.terrace(c), sky.dusk - .12, T("בית הקפה", "Café"))

    def door(s, d, near=(7.0, 9.0, 11.0, 13.0), off=(28, -28, 18, -18, 38, -38), fov=50):
        """the main door from the forecourt, a little from the side"""
        c, n = np.array(d["c"]), np.array(d["n"]); best = None
        for r in near:
            for a in off:
                p = c + np.array(vec(ang(n) + a)) * r; e = (float(p[0]), float(p[1]), s.ground(*p) + 1.65)
                if s.H.all.distance(Point(e[:2])) < 1.5 or s.around.inside(e) or s.blocked(e, (*c, 1.6)): continue
                cost = abs(r - 10) * .1 + abs(abs(a) - 28) / 60 + (0 if a * s.turn > 0 else .15)
                if best is None or cost < best[0]: best = (cost, e)
        if best is None: p = c + n * 9; best = (0, (float(p[0]), float(p[1]), s.ground(*p) + 1.65))
        return dict(eye=best[1], look=(float(c[0]), float(c[1]), best[1][2] + 1.1), fov=fov)

    def blocked(s, a, b):
        """something that stands on the ground (bed, bench, car, tree) near the line of sight?"""
        L = LineString([a[:2], b[:2]]); return any(L.distance(Point(t[:2])) < t[3] * .7 and t[2] - t[4] < 2.6 for t in s.around.trees if abs(t[0] - a[0]) < 25 and abs(t[1] - a[1]) < 25) or any(L.distance(Point(q["p"])) < .5 or math.dist(q["p"], a[:2]) < 1.6 for q in s.things())

    def things(s):
        if not hasattr(s, "_things"): s._things = [i for n in ("plaza_furniture", "site_parked", "people", "plaza_lights", "site_street") for i in read(f"data/instances/{n}.json", {}).get("items", []) if s.H.all.distance(Point(i["p"])) < 25]
        return s._things

    def terrace(s, d):
        q = next(iter((s.L or {}).get("seats", [])), None); c = np.array(d["c"]); n = np.array(d["n"]); m = np.array([(q["box"][0] + q["box"][2]) / 2, (q["box"][1] + q["box"][3]) / 2]) if q else c + n * 2.5; best = None
        for r in (6.0, 7.5, 9.0):
            for a in (-65, 65, -50, 50, -35, 35):
                p = m + np.array(vec(ang(n) + a)) * r; e = (float(p[0]), float(p[1]), s.ground(*p) + 1.6)
                if s.H.all.distance(Point(e[:2])) < 1.2 or s.around.inside(e) or any(math.dist(i["p"], e[:2]) < 1.9 for i in s.things()): continue
                k = abs(r - 7.5) * .15 + abs(abs(a) - 55) / 60 + (0 if (c - m) @ (p - m) < 0 else .1)
                if best is None or k < best[0]: best = (k, e)
        return best and dict(eye=best[1], look=(float(m[0]), float(m[1]), best[1][2] - .1), fov=46)

    def air(s):
        H, sky = s.H, s.sky; x0, y0, x1, y1 = H.box; c = np.array([(x0 + x1) / 2, (y0 + y1) / 2]); w = np.hypot(x1 - x0, y1 - y0); high = H.top; A, B = np.array(SIDES[s.A], float), np.array(SIDES[s.Bs], float)
        for name, t0, el, k, time, title in (("aerial_dusk", 34, 27, 1.55, sky.dusk + .05, T("מהאוויר בערב", "From the air at dusk")), ("aerial_day", 56, 34, 1.75, sky.hour_for(ang(A * -1 - B * .5), 125, 30), T("מהאוויר ביום", "From the air by day"))):
            best = None
            for t in np.arange(t0 - 10, min(t0 + 36, 77), 5.0):                                              # a long low house more from its end: else it is a line in the picture
                u = A * math.cos(math.radians(t)) + B * math.sin(math.radians(t)); r = max(w, high * 1.6) * k
                for _ in range(12):                                                                          # as far away as a calm lens needs
                    p = c + u * r * math.cos(math.radians(el)); e = (float(p[0]), float(p[1]), float(high * .55 + r * math.sin(math.radians(el)))); q = frame(e, s.P, s.F, 1.15)
                    if q and q[1] < 46: break
                    r *= 1.12
                if q: cost = abs(t - t0) / 60 + 2.5 * max(0, .5 - q[3]); best = min(best or (9,), (cost, t, e, q), key=lambda v: v[0])
            if best: s.add(name, "air", dict(eye=best[2], look=best[3][0], fov=best[3][1]), time, title)
        roof = next((l for l in H.levels if l["role"] == "roof" and l["id"] in s.floors), None)
        if not roof: return
        F = s.floors[roof["id"]]; g = F.room("terrace", "roof_terrace", "garden", "roof") or next((r for r in sorted(F.rooms, key=lambda r: -r["g"].area) if r["kind"] not in ("stairs", "shaft", "utility", "elevator", "lobby")), None); z = F.z
        if g:
            v = F.view(g["g"], half=40, want=(c + (A + B) * 60, 3.0), inside=True)
            if v: s.add("roof", "air", F.shot(v, 62, 8, pitch=-2), sky.set - .5, T("מרפסת הגג", "Roof terrace"), level=roof["id"])
        e = c + (A * .75 + B * .5) * max(w * .5, 14); up = max(w * .55, 16); Q = [(x, y, z) for x, y in [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]]; e = (float(e[0]), float(e[1]), z + up); look, fov = fit(e, Q, (.8, .9)); s.add("top", "air", dict(eye=e, look=look, fov=min(fov, 70)), sky.hour_for(ang(-A), 110, 40), T("הגג מלמעלה", "The roof from above"), level=roof["id"])

    # ------------------------------------------------------------------ inside
    def inside(s):
        H, sky = s.H, s.sky; G0 = s.floors.get(H.ground["id"]); off = [l for l in H.levels if l["role"] == "office" and l["id"] in s.floors]
        if G0:
            r = G0.room("lobby")
            if r:
                m = H.main; v = G0.view(r["g"], want=(r["g"].centroid.coords[0], .5)); s.add("lobby", "inside", G0.shot(v, 64), 17.0, T("הלובי", "Lobby"), level=H.ground["id"])
        if off:
            l = off[len(off) // 2]; F = s.floors[l["id"]]; e = [q for q in F.p.get("elevators", []) if q.get("door")]
            if e: v = s.lifts(F, e); s.add("lifts", "inside", v, 11.0, T("מבואת המעליות", "Lift lobby"), level=l["id"])
            r = F.room("corridor", best=lambda r: max(r["g"].bounds[2] - r["g"].bounds[0], r["g"].bounds[3] - r["g"].bounds[1]))
            if r: v = s.along(F, r["g"]); s.add("corridor", "inside", v, 11.0, T("מסדרון טיפוסי", "Typical corridor"), level=l["id"])
        O = read("data/offices.json", []); O = O if isinstance(O, list) else O.get("offices", [])
        for l in off:
            F = s.floors[l["id"]]; q = [o for o in O if o["level"] == l["id"]]
            if not q: continue
            o = s.pick(F, q); g = poly(o["poly"]); he, en = name_of(l); no = o.get("no") or o["id"].split("-")[-1]; a = F.view(g, lookout=True, d=.4)
            if a: s.add(f"office_{l['id']}_out", "inside", F.shot(a, 66), sky.hour_for(a["az"], 65, 18), T(f"{he}, משרד {no}: מבט החוצה", f"{en}, office {no}: looking out"), level=l["id"], office=o["id"], out=True)
            b = F.view(g, near=2.6, want=(g.centroid.coords[0], 1.5), d=.4)
            if b: s.add(f"office_{l['id']}_in", "inside", F.shot(b, 66, pitch=-4), 11.0, T(f"{he}, משרד {no}", f"{en}, office {no}"), level=l["id"], office=o["id"], out=False)

    def pick(s, F, O):
        """the office one would show: a good size (120 to 260 m2), light from two sides, towards the shown corner"""
        x = np.array([SIDES[s.A][0] + SIDES[s.Bs][0], SIDES[s.A][1] + SIDES[s.Bs][1]], float); c = np.array(s.H.all.centroid.coords[0]); return max(O, key=lambda o: (-abs(math.log(max(o.get("area") or poly(o["poly"]).area, 5) / 170)) + .5 * min(len(o.get("facades") or [1]), 3) + .02 * float((np.array(o.get("centroid") or poly(o["poly"]).centroid.coords[0]) - c) @ x), o["id"]))

    def lifts(s, F, E):
        """standing opposite the lift doors, a little from the side"""
        d = np.mean([np.mean(np.array(e["door"]), 0) for e in E], 0); e = E[0]; c = np.array(poly(e["shaft"]).centroid.coords[0]); a, b = np.array(e["door"][0]), np.array(e["door"][1]); n = np.array(unit((b[1] - a[1], a[0] - b[0]))); n = n if n @ (c - a) < 0 else -n; best = None; U = areas(unary_union([r["g"] for r in F.rooms if r["kind"] in ("lobby", "corridor")]).buffer(.35))
        for r in np.arange(1.6, 7.1, .4):
            for t in np.arange(-62, 63, 6.0):
                p = d + np.array(vec(ang(n) + t)) * r
                if not U.contains(Point(p)) or not shapely.intersects_xy(F.free(U, .4), *p): continue
                q = F.rays(p, np.array([ang(d - p)]))[0][0]
                if q < r - .5: continue
                k = abs(r - 4.2) * .35 + abs(abs(t) - 35) / 50
                if best is None or k < best[0]: best = (k, p)
        if best is None: return None
        p = best[1]; return dict(eye=(*p, F.z + 1.55), look=(*d, F.z + 1.45), fov=60)

    def along(s, F, g):
        """the longest look down a corridor"""
        A = np.arange(0, 360, 3.0); best = None
        for p in F.places(g, .4, .45):
            r, _ = F.rays(np.array(p), A); i = int(np.argmax(np.minimum(r, 24))); side = min(r[(i + 30) % len(A)], r[(i - 30) % len(A)]); k = min(r[i], 24) + 2 * min(side, .8)
            if best is None or k > best[0] + 1e-9: best = (k, p, float(A[i]))
        return best and F.shot(dict(p=best[1], az=best[2]), 60, 6, 1.58, -1.5)


def write(S):
    doc = "Named cameras: eye, look [x, y, z] in frame B (metres, z absolute), fov = vertical degrees for 16:9. Written by pipeline/views, do not edit; order = order in the menu."; save("data/shots.json", "{\n" + ",\n".join([f' "_doc": {dump(doc)}'] + [f" {dump(k)}: {dump(v)}" for k, v in S.out.items()]) + "\n}\n"); return list(S.out)
