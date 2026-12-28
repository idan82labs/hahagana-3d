"""Guided tours -> data/tours.json (format: PIPELINE.md 3.9): arrival, the building from outside, an office floor, one day. A step that the building has no place for (no lobby, no terrace, one layout only) is left out.

Outside, every camera path is tried at several distances and heights and the freest one is taken (sight.Around); on foot the points must be connected through real doors (sight.Floor.way).
"""
from sight import *                                                                                          # noqa: F401,F403
from words import *                                                                                          # noqa: F401,F403

r3 = lambda v: [round(float(q), 3) for q in v]
key = lambda eye, look, fov: dict(eye=r3(eye), look=r3(look), fov=round(float(fov), 1))


class Tours:
    def __init__(s, H, S):
        s.H, s.S, s.sky, s.around, s.floors, s.notes, s.left = H, S, S.sky, S.around, S.floors, [], []; b = H.box; s.c = np.array([(b[0] + b[2]) / 2, (b[1] + b[3]) / 2]); s.R = math.hypot(b[2] - b[0], b[3] - b[1], H.top) / 2; s.mid = H.top * .46; O = read("data/offices.json", []); s.offices = O if isinstance(O, list) else O.get("offices", [])
        s.office_levels = [l for l in H.levels if l["role"] == "office"]; s.tours = [t for t in (s.arrival(), s.building(), s.floor(), s.day()) if t]

    def step(s, id, title, text, dur, time, track, **more): return dict(id=id, title_he=title[0], title_en=title[1], he=text[0], en=text[1], dur=dur, time=[round(float(t), 2) for t in time], **more, track=track)
    def tour(s, id, icon, name, about, levels, steps):
        steps = [q for q in steps if q and q.get("track")]
        if not steps: s.left.append(id); return None
        steps[0]["cut"] = True; return dict(id=id, icon=icon, name_he=name[0], name_en=name[1], about_he=about[0], about_en=about[1], levels=levels, steps=steps)

    # ------------------------------------------------------------------ on foot
    def arrival(s):
        H, S = s.H, s.S; d = H.main; F = s.floors.get(H.ground["id"])
        if not d or not F: return None
        c, n = np.array(d["c"]), np.array(d["n"]); u = np.array([-n[1], n[0]]); E = np.array(S.out["opening"]["eye"]) if "opening" in S.out else np.array([*(c + n * 30), 1.7]); u = u if u @ (E[:2] - c) > 0 else -u; out = F.outside(); start = way = None
        for r in (13.5, 11.5, 15.5, 9.5, 7.5):                                                               # a place on the pavement from which one can walk to the door
            for k in (11, 8, 14, 5, -6, -10):
                p = c + n * r + u * k; q = None if s.around.inside((*p, float(S.ground(*p)) + 1.7)) else F.way(p, c + n * 1.4, out)
                if q: start = p; way = q; break
            if start is not None: break
        steps = []; T = s.sky.dusk; g = lambda p, h: float(S.ground(p[0], p[1])) + h; door = (*c, F.z + 2.4); name = d["room"] == "lobby"
        if start is not None:
            a = np.array(E); far = a[:2] + unit(a[:2] - s.c) * np.array(8.0); top = max(9.0, H.top * .55); q = frame((*far, top), S.P, S.F); K = [key((*far, top), *(q[:2] if q and q[1] < MOST else ((*s.c, s.mid), 48))), key((*(a[:2] * .62 + start * .38), max(3.4, top * .42)), (*(s.c * .5 + c * .5), s.mid * .8), 54), key((*start, g(start, 1.7)), (*c, F.z + 3.6), 60)]
            if s.crowded(K): K = s.descent(K[0], K[-1]) if not s.around.inside(K[0]["eye"]) and s.descent(K[0], K[-1]) else [key((*a[:2], g(a, 1.75)), S.out["opening"]["look"], S.out["opening"]["fov"]), key((*start, g(start, 1.7)), (*c, F.z + 3.6), 60)] if not s.crowded([key((*a[:2], g(a, 1.75)), (*s.c, 5), 50), key((*start, g(start, 1.7)), (*c, 5), 50)]) else K[-1:] + [key((*(start + n * 3 + u), g(start, 1.75)), (*c, F.z + 3.6), 58)][::-1]
            steps.append(s.step("street", ("מהרחוב", "From the street"), s.house_text(), 12, (T - .5, T - .3), dict(kind="keys", keys=K), cut=True)); f = F.near(c + n * 2.9 + u * 1.5, out); steps.append(s.step("entrance", ("הכניסה", "The entrance"), s.door_text(d), 12, (T - .3, T - .2), dict(kind="walk", level=H.ground["id"], pts=[r3(start), r3(f)], fov=62, ahead=6, eye=1.7, poi=[dict(s=0, w=.3, at=r3((*c, F.z + 5))), dict(s=1, w=.35, at=r3(door), hold=True)])))
        v = S.out.get("lobby")
        if v and name:
            P = np.array(v["eye"][:2]); a, b = F.near(c + n * 1.7, out), F.near(c - n * 2.2)
            if F.way(b, P): steps.append(s.step("lobby", ("הלובי", "The lobby"), s.lobby_text(F), 12, (T - .2, T - .1), dict(kind="walk", level=H.ground["id"], pts=[r3(steps[-1]["track"]["pts"][-1])] * (len(steps) > 1) + [r3(a), r3(b), r3(P)], fov=62, ahead=4, poi=[dict(s=0, w=.2, at=r3(door)), dict(s=1, w=.4, at=r3((*(P + (np.array(v["look"][:2]) - P) * 1.6), F.z + 1.7)), hold=True)])))
            e = [q for q in F.p.get("elevators", []) if q.get("door")]; h = S.lifts(F, e) if e else None
            if h and F.way(P, h["eye"][:2]) and len(steps) and steps[-1]["id"] == "lobby": m = len(e); up = len([l for l in H.levels if l["ffl"] > F.z + .1 and any(q.get("door") and not q.get("overrun") for q in H.plans[l["plan"]].get("elevators", []))]); steps.append(s.step("lifts", ("המעליות", "The lifts"), (f"{many(m, 'מעלית', 'מעליות', True)} אל {many(up, 'קומה', 'קומות', True) if up > 1 else 'הקומה שמעל'}.", f"{some(m, 'lift', 'lifts', True)} to {some(up, 'floor', 'floors')} above."), 9, (T - .1, T), dict(kind="walk", level=H.ground["id"], pts=[r3(P), r3(h["eye"][:2])], fov=62, ahead=3, poi=[dict(s=0, w=.3, at=r3((*(P + (np.array(v["look"][:2]) - P) * 1.6), F.z + 1.7))), dict(s=.96, w=.42, at=r3(h["look"]), hold=True)]), door="elevator"))
        return s.tour("arrival", "door", ("הגעה לבניין", "Arrival"), ("מהרחוב, דרך הכניסה והלובי, עד המעליות" if len(steps) > 3 else "מהרחוב אל הבניין", "From the street through the lobby to the lifts" if len(steps) > 3 else "From the street into the building"), [H.ground["id"]], steps)

    def crowded(s, K):
        """does the way of a camera through its keys touch a tree, a house or the building?"""
        return any(s.around.inside(p) for p in curve(K)[:, :3])

    def descent(s, a, b):
        """from the key a high up to the key b on foot: the shortest free way with one more key above the street in front of b; None if there is none"""
        E = np.array(b["eye"]); A_ = np.array(a["eye"]); best = None
        for d in (7, 12, 18, 26):
            for t in range(0, 360, 20):
                for z in (3.5, 6, 10, 15):
                    p = E + (*(np.array(vec(t)) * d), z); q = (E - p)[:2]; turn = abs((ang(p[:2] - A_[:2]) - ang(q) + 180) % 360 - 180); c = np.linalg.norm(A_ - p) + np.linalg.norm(p - E) + .25 * turn
                    if best is not None and c >= best[0] or z > A_[2]: continue
                    q = frame(p, s.S.P, s.S.F); k = key(p, q[0], q[1]) if q and q[1] < MOST else key(p, np.array(a["look"]) * .35 + np.array(b["look"]) * .65, (a["fov"] + 2 * b["fov"]) / 3)
                    if not s.crowded([a, k, b]): best = (c, k)
        return best and [a, best[1], b]

    # ------------------------------------------------------------------ through the air
    def orbit(s, a0, a1, els=(24, 20, 28, 33, 16), k=(1.0, 1.12, .92, 1.25), fov=46):
        """arc about the house: angles (plan), the freest of several heights and distances; lens and look as in the pictures of the whole house (eye.frame) -> track, share of the house that is hidden on average"""
        best = None; D = s.R / math.tan(math.radians(fov) / 2)
        for i, el in enumerate(els):
            for j, q in enumerate(k):
                r = D * q; e = math.radians(el); P = [(*(s.c + np.array(vec(a)) * r * k_), s.mid + r * math.sin(e) * z_) for a, k_, z_ in zip(np.linspace(a0, a1, 25), np.linspace(1.08, 1, 25) * math.cos(e), np.linspace(1.05, 1, 25) + .05 * s.mid / (r * math.sin(e)) * np.linspace(1, 0, 25))]
                if any(s.around.inside(p, 2.0) for p in P): continue
                Q = [frame(p, s.S.P, s.S.F) for p in P[::4]]
                if any(v is None or v[1] > MOST for v in Q): continue
                h = float(np.mean([s.around.hidden(p) for p in P[::6]])); f = max(v[1] for v in Q); c = h * 4 + .12 * i + .1 * j + .04 * max(0, f - fov - 2)
                if best is None or c < best[0] - 1e-9: best = (c, r, el, h, P, Q, f)
        if best is None: return None, 1.0
        _, r, el, h, P, Q, f = best; e = math.radians(el); z = s.mid + r * math.sin(e); A, B = np.array(Q[0][0]), np.array(Q[-1][0])
        wide = max(float(np.abs(seen(p, A + (B - A) * u, f, s.S.P, w)[0]).max()) for u, p in zip(np.linspace(0, 1, 25), P) for w in (WIDE, TALL)); f = f if wide < .985 else 2 * math.degrees(math.atan(math.tan(math.radians(f) / 2) * wide / .97)); f = round(f, 1)       # on the way between both ends nothing may be cut either
        return dict(kind="arc", c=r3(s.c), r=[round(r * math.cos(e) * 1.08, 2), round(r * math.cos(e), 2)], a=[round(float(a0), 1), round(float(a1), 1)], z=[round(z * 1.05, 2), round(z, 2)], look=[r3(A), r3(B)], fov=[f, f]), h

    def building(s):
        H, S = s.H, s.S; A, B = SIDES[S.A], SIDES[S.Bs]; b = H.box; T = s.sky.dusk; steps = []; a0 = ang(A); t = 1 if (B[0] * -A[1] + B[1] * A[0]) > 0 else -1; tr, h = s.orbit(a0 - 38 * t, a0 + 62 * t); w, d = round(b[2] - b[0]), round(b[3] - b[1]); high = round(H.top - H.ground["ffl"])
        if tr: steps.append(s.step("aerial", ("מבט מהאוויר", "From the air"), (f"הבניין תופס שטח של {max(w, d)} על {min(w, d)} מטר, וגובהו {high} מטר.", f"The building covers {max(w, d)} by {min(w, d)} metres and is {high} metres high."), 15, (T - .5, T - .15), tr, cut=True))
        L = (b[2] - b[0]) if A[1] else (b[3] - b[1]); n = np.array(A, float); u = np.array([-n[1], n[0]]) * t; base = s.c + n * ((b[3] - b[1]) / 2 if A[1] else (b[2] - b[0]) / 2); best = None                    # along the main facade, from the shown corner to the far end
        for z in (.52, .62, .72, .42, .85):
            for r in (13, 16, 11, 19, 23):
                P = [base + n * (r + 7 * (1 - q) ** 2) + u * (L * (.62 - 1.18 * q)) for q in (0, .33, .66, 1)]; K = [key((*p, H.top * z), (*(p - n * (r + 7 * (1 - q) ** 2) - u * L * .3), H.top * (z - .03)), 52) for p, q in zip(P, (0, .33, .66, 1))]
                if s.crowded(K): continue
                c = float(np.mean([s.around.hidden(k["eye"]) for k in K])) * 3 + abs(r - 13) * .03 + abs(z - .55)
                if best is None or c < best[0]: best = (c, K)
        if best: run = max((f for l in s.office_levels[:1] for f in H.plans[l["plan"]].get("facade", []) if H.side((f["b"][1] - f["a"][1], f["a"][0] - f["b"][0])) == S.A), key=lambda f: math.dist(f["a"], f["b"]), default=None); glass = bool(run) and run["kind"] == "curtain"; L = math.dist(run["a"], run["b"]) if run else L; steps.append(s.step("facade", ("קיר המסך", "The curtain wall") if glass else ("החזית הראשית", "The main façade"), (f"{'קיר מסך' if glass else 'חזית'} באורך {round(L)} מטר לכיוון {NAME[point(H.compass(ang(A)))][1]}.", f"{'A curtain wall' if glass else 'A façade'} {round(L)} metres long, facing {NAME[point(H.compass(ang(A)))][0].lower()}."), 14, (T - .15, T), dict(kind="keys", keys=best[1]), link=True))
        v = S.out.get("roof")
        if v:
            F = s.floors[v["level"]]; g = F.room("terrace", "roof_terrace", "garden", "roof"); P = np.array(v["eye"][:2]); q = P + (np.array(v["look"][:2]) - P) / math.dist(v["look"][:2], P) * 4.5; q = F.near(q, None, .5); area = round(g["g"].area) if g else 0
            if g and math.dist(P, q) > 1 and F.way(P, q): steps.append(s.step("roof", ("מרפסת הגג", "The roof terrace"), (f"מרפסת של {area} מ״ר על הגג.", f"A terrace of {area} m² on the roof."), 12, (s.sky.set - .7, s.sky.set - .4), dict(kind="walk", level=v["level"], pts=[r3(P), r3(q)], fov=58, ahead=8, poi=[dict(s=0, w=.6, at=r3(P + (np.array(v["look"][:2]) - P) * 4) + [round(F.z + 1.2, 2)])]), cut=True))
        return s.tour("building", "building", ("הבניין מבחוץ", "The building"), ("מהאוויר ולאורך החזית" + (", ועד הגג" if len(steps) > 2 else ""), "From the air and along the façade" + (", up to the roof" if len(steps) > 2 else "")), [v["level"]] if v and len(steps) > 2 else [], steps)

    # ------------------------------------------------------------------ an office floor
    def floor(s):
        H, S = s.H, s.S; full = [l for l in s.office_levels if l["id"] in s.floors and sum(o["level"] == l["id"] for o in s.offices)]
        if not full: return None
        l = max(full, key=lambda l: (min(sum(o["level"] == l["id"] for o in s.offices), 4), -abs(l["ffl"] - H.top / 2))); F = s.floors[l["id"]]; O = [o for o in s.offices if o["level"] == l["id"]]; o = S.pick(F, O); size = lambda o: round(o.get("area") or poly(o["poly"]).area); no = lambda o: o.get("no") or o["id"].split("-")[-1]; he, en = l.get("name_he") or l["id"], l.get("name_en") or l["id"]; a = sorted(size(q) for q in O)
        A = ang(SIDES[S.A]); t = 1 if (SIDES[S.Bs][0] * -SIDES[S.A][1] + SIDES[S.Bs][1] * SIDES[S.A][0]) > 0 else -1; b = H.box; W = math.hypot(b[2] - b[0], b[3] - b[1]); e = [(*(s.c + np.array(vec(A + q * t)) * W * k * .62), F.z + W * k * .82) for q, k in ((-34, 1.28), (6, .98))]; look = r3((*s.c, F.z)); tr = dict(kind="arc", c=r3(s.c), r=[round(W * 1.28 * .62, 2), round(W * .98 * .62, 2)], a=[round(A - 34 * t, 1), round(A + 6 * t, 1)], z=[round(e[0][2], 2), round(e[1][2], 2)], look=[look, look], fov=[44, 46]); T = 16.2
        steps = [s.step("floor", (he, en), (f"{many(len(O), 'משרד', 'משרדים')}, מ־{a[0]} עד {a[-1]} מ״ר." if len(O) > 1 else f"משרד אחד, {a[0]} מ״ר.", f"{some(len(O), 'office', 'offices', True)}, from {a[0]} to {a[-1]} m²." if len(O) > 1 else f"One office of {a[0]} m²."), 11, (T, T + .2), tr, cut=True, set=dict(cutaway=l["id"], level=l["id"], office=None, explode=0))]; view = lambda o: [q["side"] for q in o.get("views") or []]; wide = lambda o: max(o.get("views") or [], key=lambda q: -abs(((s.bearing(q) - H.compass(ang(np.add(SIDES[S.A], SIDES[S.Bs]))) + 180) % 360) - 180), default=None)
        steps.append(s.step("enter", (f"משרד {no(o)}", f"Office {no(o)}"), (f"{size(o)} מ״ר" + (f", עם חלונות לכיוון {join([NAME[point(s.side(q))][1] for q in dict.fromkeys(o.get('facades') or [])], 'he')}." if o.get("facades") else "."), f"{size(o)} m²" + (f", with windows to the {join([NAME[point(s.side(q))][0].lower() for q in dict.fromkeys(o.get('facades') or [])], 'en')}." if o.get("facades") else ".")), 9, (T + .2, T + .4), dict(kind="drop", office=o["id"], **{"from": key(e[1], look, 46)}), set=dict(cutaway=l["id"], office=o["id"]), endSet=dict(cutaway=None), under=l["id"])); v = wide(o)
        if v:
            w = lambda o, v: dict(office=o["id"], at="window", side=v["side"]); d = point(s.bearing(v)); steps.append(s.step("view", (f"המבט ל{NAME[d][1]}", f"Looking {NAME[d][0].lower()}"), s.window_text(F, v), 11, (T + .4, T + 1.0), [dict(kind="walk", pts=[dict(office=o["id"], at="room"), w(o, v)], fov=66, ahead=3), dict(kind="pan", eye=w(o, v), turn=22, el=[None, -1.7], fov=[None, 62])], set=dict(cutaway=None)))
            other = [(q, x) for q in O for x in q.get("views") or [] if abs((s.bearing(x) - s.bearing(v) + 180) % 360 - 180) > 70 and q is not o]
            if other: q, x = min(other, key=lambda k: math.dist(k[1]["eye"][:2], v["eye"][:2])); d = point(s.bearing(x)); steps.append(s.step("across", (f"המבט ל{NAME[d][1]}", f"Looking {NAME[d][0].lower()}"), (f"משרד {no(q)}, {size(q)} מ״ר, בצד השני של הקומה.", f"Office {no(q)}, {size(q)} m², on the other side of the floor."), 12, (T + 1.0, T + 1.3), [dict(kind="pan", eye=w(q, x), turn=26, el=[-1, -2], fov=[66, 62])], cut=True, set=dict(office=q["id"])))
        lay = read(f"data/layouts/{l['plan']}.json", {}).get(o["id"].replace(l["id"], l["plan"]), {}); names = [k for k in ("plan", "open", "exec", "studio", "team", "clinic") if isinstance(lay.get(k), dict)]; pal = [p for p in ("oak", "graphite", "sand", "olive") if p in palettes()] or [None]
        if len(names) > 1: m = min(len(names), 4); steps.append(s.step("fitout", ("אותו משרד, אחרת", "One office, several layouts"), (f"{many(m, 'חלופה', 'חלופות', True)} לחלוקה ולריהוט, וארבע ערכות חומרים.", f"{some(m, 'layout', 'layouts', True)}, with different materials."), 5 * m, (T + 1.3, T + 1.6), dict(kind="pan", eye=dict(office=o["id"], at="room"), sweep=13, el=[-3, -3], fov=[68, 66]), cut=True, set=dict(office=o["id"], cutaway=None), office=o["id"], layouts=[[round(i / m, 2), names[i], pal[i % len(pal)]] for i in range(m)]))
        return s.tour("offices", "office", ("קומת משרדים", "An office floor"), (f"{he}: {'משרדים, מבטים מהחלונות' if len(O) > 1 else 'המשרד, המבט מהחלונות'}{' וחלופות תכנון' if len(names) > 1 else ''}", f"{en}: {'offices, the views from the windows' if len(O) > 1 else 'the office, the view from the windows'}{' and layouts' if len(names) > 1 else ''}"), [l["id"]], steps)

    # ------------------------------------------------------------------ one day
    def day(s):
        S, sky, H = s.S, s.sky, s.H; E = S.out.get("opening"); aim = ang(np.array(E["eye"][:2]) - s.c) if E else ang(np.add(SIDES[S.A], SIDES[S.Bs])); steps = []; near = lambda a, b: b + (a - b + 180) % 360 - 180; lit = lambda t: sorted({point(s.side(q)) for q in s.sides() if abs((s.plan(q) - sky.at(t)[0] + 180) % 360 - 180) < 75}, key=SIDES8.index)
        rise = next((t for t in np.arange(4, 9, .05) if sky.at(t)[1] > 3), 6.5); front = lambda t, k: near(sky.at(t)[0], aim) + k                                                       # the camera stands beside the sun: the sides that one sees are lit
        def face(t): L = lit(t)[:2]; return (("החזיתות " if len(L) > 1 else "החזית ") + join([ADJ_HE[q] for q in L], "he"), join([NAME[q][0].lower() for q in L], "en") + (" façades" if len(L) > 1 else " façade")) if L else (("הבניין", "building"))
        a = front(rise + 1.6, 0); k = 1 if near(aim, a) > a else -1; tr, _ = s.orbit(a + 10 * k, a + 42 * k, (15, 20, 25, 31)); f = face(rise + 1.6)
        if tr: steps.append(s.step("morning", ("בוקר", "Morning"), (f"השמש זורחת ומאירה את {f[0]}.", f"The sun rises and lights the {f[1]}."), 12, (rise, rise + 3.2), tr, cut=True))
        noon = 12 + (sky.off - sky.lon / 15); sun = lambda t: near(sky.at(t)[0], aim); half = lambda t, k: aim + (sun(t) - aim) * k                                                    # from the shown corner towards the sun
        tr, _ = s.orbit(half(noon + 1.5, .75), half(noon + 1.5, .3), (30, 34, 26, 22)); f = face(noon + 1.5)
        if tr: steps.append(s.step("noon", ("צהריים", "Midday"), (f"בצהריים השמש על {f[0]}.", f"At midday the sun is on the {f[1]}."), 10, (noon - 1, noon + 2.4), tr, cut=True))
        f = face(sky.set - 1.2); tr, _ = s.orbit(half(sky.set - 1, .62), half(sky.set - 1, .08), (18, 22, 14, 27))
        if tr: steps.append(s.step("golden", ("שעת הזהב", "Golden hour"), (f"אור נמוך וחם על {f[0]}.", f"Low, warm light on the {f[1]}."), 12, (sky.set - 1.7, sky.set - .1), tr, cut=True))
        if E and tr:
            w = math.radians(tr["a"][1]); p = (*(s.c + np.array([math.cos(w), math.sin(w)]) * tr["r"][1]), tr["z"][1]); K = s.descent(key(p, tr["look"][1], tr["fov"][1]), key(E["eye"], E["look"], E["fov"])) or [key(np.array(E["eye"]) + (0, 0, 2.2), E["look"], E["fov"] + 3), key(E["eye"], E["look"], E["fov"])]
            steps.append(s.step("evening", ("ערב", "Evening"), ("האורות נדלקים בבניין וברחוב.", "The lights come on in the building and in the street."), 14, (sky.set - .1, sky.dusk + 1.2), dict(kind="keys", keys=K), link=True))
        return s.tour("day", "sun", ("יום אחד בבניין", "One day"), ("מהזריחה ועד הדלקת האורות", "From sunrise until the lights come on"), [], steps)

    # ------------------------------------------------------------------ facts and texts
    def sides(s): return s.normals() and list(s._n)
    def normals(s):
        """façade name -> direction in the plan (mean of its runs)"""
        if not hasattr(s, "_n"):
            s._n = {}
            for p in s.H.plans.values():
                for f in p.get("facade", []):
                    if f.get("side"): v = s._n.setdefault(f["side"], np.zeros(2)); v += np.array([f["b"][1] - f["a"][1], f["a"][0] - f["b"][0]])
            s._n = {k: ang(v) for k, v in s._n.items() if np.hypot(*v) > .1}
        return s._n
    def plan(s, q): return s.normals().get(q, ang(SIDES.get(q, (0, -1))))
    def side(s, q): return s.H.compass(s.plan(q))
    def bearing(s, v): return s.H.compass(float(v.get("look_bearing_plan_deg", s.plan(v.get("side")))))

    def house_text(s):
        n = len([l for l in s.H.levels if l["role"] in ("ground", "office")]); k = len(s.offices); use = [r.get("use") or r["kind"] for r in s.H.plan.get("rooms", [])]; cafe = any(d["cafe"] for d in s.H.doors) or "cafe" in use; shop = sum(u in ("shop", "retail") for u in use) - (0 if "cafe" in use or not cafe else 1); he, en = [], []
        if cafe: he.append("בית קפה"); en.append("a café")
        if shop > 0: he.append("חנות" if shop == 1 else "חנויות"); en.append("a shop" if shop == 1 else "shops")
        return f"{many(n, 'קומה', 'קומות', True)}, {many(k, 'משרד', 'משרדים')}" + (f", ו{join(he, 'he')} בקומת הקרקע." if he else "."), f"{some(n, 'storey', 'storeys', True)}, {some(k, 'office', 'offices')}" + (f", with {join(en, 'en')} on the ground floor." if en else ".")

    def door_text(s, d):
        b = point(s.H.compass(ang(d["n"]))); q = Point(d["c"][0] + d["n"][0] * .9, d["c"][1] + d["n"][1] * .9); roof = s.H.over.contains(q); return f"הכניסה הראשית פונה ל{NAME[b][1]}" + (", תחת הקומות שמעליה." if roof else "."), f"The main entrance faces {NAME[b][0].lower()}" + (", sheltered by the floors above." if roof else ".")

    def lobby_text(s, F):
        r = F.room("lobby"); a = round(r.get("area_printed") or r["g"].area); h = s.H.ground["h"]; return f"לובי של {a} מ״ר. גובה הקומה {h:g} מטר.", f"A lobby of {a} m². The storey is {h:g} metres high."

    def window_text(s, F, v):
        f = next((f for f in F.p.get("facade", []) if f.get("side") == v.get("side")), {}); w = [q for q in f.get("windows", []) if q.get("head") and q.get("sill") is not None]
        if f.get("kind") == "curtain": return "זכוכית מהרצפה עד התקרה.", "Glass from floor to ceiling."
        if w: q = max(w, key=lambda q: (q["s1"] - q["s0"]) * (q["head"] - q["sill"])); return f"חלונות ברוחב {q['s1'] - q['s0']:.2g} מטר, מגובה {q['sill']:.2g} מטר.", f"Windows {q['s1'] - q['s0']:.2g} metres wide, from {q['sill']:.2g} metres up."
        return "", ""


def palettes(): p = read("data/palettes.json", {}); p = p.get("palettes", p); return p if isinstance(p, dict) else {q.get("id"): q for q in p}
def write(t): save("data/tours.json", json.dumps({"_doc": "Tours of the interface. Written by pipeline/views, do not edit. Metres and plan angles (degrees, counter-clockwise from +x); z absolute.", "schema": "showcase-tours/1"}, ensure_ascii=False)[:-1] + ', "tours": [\n' + ",\n".join("  " + json.dumps({k: v for k, v in q.items() if k != "steps"}, ensure_ascii=False)[:-1] + ', "steps": [\n' + ",\n".join("    " + dump(x) for x in q["steps"]) + "\n  ]}" for q in t.tours) + "\n]}\n"); return {q["id"]: [x["id"] for x in q["steps"]] for q in t.tours}
