"""data/building.json for the viewer (PIPELINE.md 3.6): names, place, size, entrance, streets, directions of the facades, facts, and the page "About": what the plans say, what was measured, what is assumed. And window views for offices that have none."""
from sight import *                                                                                          # noqa: F401,F403
from words import *                                                                                          # noqa: F401,F403
sys.path.append(str(HOME / "pipeline/shell"))
import decks                                                                                                 # noqa: E402

lines_of = lines

SITE = {"street": ("the streets", "הרחובות"), "parking": ("the parking", "החניה"), "trees": ("the trees", "העצים")}


class Facts:
    def __init__(s, H, S, T):
        s.H, s.S, s.T = H, S, T; B = s.B = H.B; s.O = T.offices; s.asked = [str(p) for p in B.get("assumed", [])]; s.L = S.around.L; s.levels = read("data/levels.json", {}); s.frames = read("data/frames.json", {})

    def assumed(s, *stem): return any(p == q or p.startswith(q + ".") for p in s.asked for q in stem)

    def extent(s):
        b = s.H.box
        for l in s.H.levels:
            for g in polys(s.H.slab(l)): q = g.bounds; b = (min(b[0], q[0]), min(b[1], q[1]), max(b[2], q[2]), max(b[3], q[3]))
        O = next((g for d in (.3, .8, 1.6) for g in [max(polys(s.H.over.simplify(d)), key=lambda g: g.area)] if len(g.exterior.coords) < 26), s.H.over.convex_hull); c = [round((b[0] + b[2]) / 2, 2), round((b[1] + b[3]) / 2, 2)]; return dict(outline=[[round(x, 2), round(y, 2)] for x, y in list(O.exterior.coords)[:-1]], box=[round(v, 3) for v in b], c=c, r=round(math.hypot(b[2] - b[0], b[3] - b[1]) / 2, 2), top=round(max(s.H.top, max((float(l["ffl"]) + float(l.get("h") or 0) for l in s.H.levels))), 2))

    def brand(s):
        """colour and pictures of the sign. The driver copies them to assets/ui (showcase.py, emblem): the folder input/ is not published"""
        b = s.B.get("brand") or {}; there = lambda k: ROOT / str(b[k]) if b.get(k) and (ROOT / str(b[k])).is_file() else None; logo, mark = there("logo"), there("mark") or there("logo"); out = dict(color=b.get("color") or "#c8a06a", logo=f"assets/ui/logo{logo.suffix.lower()}" if logo else None, mark=f"assets/ui/logo-mark{mark.suffix.lower() if mark else '.svg'}")
        if b.get("light"): out["light"] = b["light"]
        try:
            if logo and logo.suffix.lower() == ".svg": m = re.search(r'viewBox\s*=\s*["\']\s*[-\d.]+[\s,]+[-\d.]+[\s,]+([\d.]+)[\s,]+([\d.]+)', logo.read_text(errors="ignore")[:4000]); out["ratio"] = [round(float(v), 2) for v in m.groups()]
            elif logo: from PIL import Image; out["ratio"] = list(Image.open(logo).size)
        except Exception: pass                                                                              # the viewer has a default
        return out

    def road(s):
        """kerbs of the streets beside the plot and the names we know"""
        if not s.L: return dict(lines=[], labels=[])
        n = (s.B.get("site") or {}).get("streets") or {}; own = [q for q in s.L["streets"] if q["side"]]; lines, labels = [], []; b = s.H.box; mid = ((b[0] + b[2]) / 2, (b[1] + b[3]) / 2); first = next((q for q in own if q["side"] == (s.H.main or {}).get("side")), None) or next((q for q in own if q["main"]), None); a = {k: street_of(v) for k, v in both(s.B.get("address")).items()}
        for q in own:
            if q.get("line"):                                                                                # a street of the map: any line
                l = LineString(q["line"]); t = l.project(Point(mid)); a_, b_ = max(t - 260, 0), min(t + 260, l.length); l = LineString([l.interpolate(v) for v in np.linspace(a_, b_, max(2, int((b_ - a_) / 6)))]); lines += [dict(pts=[[round(x, 2), round(y, 2)] for x, y in g.coords], kind="kerb") for o in (-q["w"] / 2, q["w"] / 2) for g in lines_of(l.offset_curve(o))]; p, u = l.interpolate(max(t - a_ - 3, 0)), l.interpolate(t - a_ + 3); at_, rot = [round(l.interpolate(t - a_).x, 2), round(l.interpolate(t - a_).y, 2)], (math.degrees(math.atan2(u.y - p.y, u.x - p.x)) + 90) % 180 - 90; own_name = dict(he=q.get("name") or q["name_en"], en=q.get("name_en") or q["name"]) if q.get("name") or q.get("name_en") else None
            else: at = lambda t, o: [round(t, 2), round(q["c"] + o, 2)] if q["axis"] == "x" else [round(q["c"] + o, 2), round(t, 2)]; m = mid[0 if q["axis"] == "x" else 1]; lines += [dict(pts=[at(m - 260, o), at(m + 260, o)], kind="kerb") for o in (-q["w"] / 2, q["w"] / 2)]; at_, rot, own_name = at(m, 0), 0 if q["axis"] == "x" else 90, None
            name = n.get(q["side"]) or own_name or (a if q is first and a["en"] else None)
            if name: labels.append(dict(at=at_, rot=round(rot, 1) if rot % 90 else rot, **both(name if isinstance(name, dict) else dict(he=name))))
        return dict(lines=lines, labels=labels)

    def facts(s):
        a = sorted(round(o.get("area") or poly(o["poly"]).area) for o in s.O); F = []; up = [l for l in s.H.levels if l["role"] == "office"]
        if a: F += [dict(n=sum(a), en="m² of offices", he="מ״ר משרדים"), dict(n=len(a), en="offices" if len(a) > 1 else "office", he="משרדים" if len(a) > 1 else "משרד"), dict(n=len(up), en="office floors" if len(up) > 1 else "office floor", he="קומות משרדים" if len(up) > 1 else "קומת משרדים")]
        if len(a) > 1: F.append(dict(en=f"Offices from {a[0]} to {a[-1]} m²", he=f"משרדים מ־{a[0]} עד {a[-1]} מ״ר"))
        use = {r.get("use") or r["kind"] for r in s.H.plan.get("rooms", [])}
        if any(d["cafe"] for d in s.H.doors) or "cafe" in use: F.append(dict(en="A café on the ground floor", he="בית קפה בקומת הקרקע"))
        if use & {"shop", "retail"}: F.append(dict(en="Shops at street level", he="חנויות בקומת הרחוב"))
        if any(r["kind"] == "parking" for l in s.H.levels if l["role"] == "basement" for r in s.H.plans[l["plan"]].get("rooms", [])): F.append(dict(en="An underground car park", he="חניון תת־קרקעי"))
        if "bicycles" in use: F.append(dict(en="A bicycle room", he="חדר אופניים"))
        r = next((r for l in s.H.levels if l["role"] == "roof" and l["id"] in s.S.floors for r in s.S.floors[l["id"]].rooms if r["kind"] in ("terrace", "roof_terrace", "garden")), None)
        if r: F.append(dict(en=f"A roof terrace of {round(r['g'].area)} m²", he=f"מרפסת גג של {round(r['g'].area)} מ״ר"))
        if any(r["kind"].startswith("balcony") for p in s.H.plans.values() for r in p.get("rooms", [])): F.append(dict(en="Balconies on the office floors", he="מרפסות בקומות המשרדים"))
        if any(r["kind"] == "mamad" for p in s.H.plans.values() for r in p.get("rooms", [])): F.append(dict(en="A protected room on every floor" if all(any(r["kind"] == "mamad" for r in s.H.plans[l["plan"]].get("rooms", [])) for l in up) else "Protected rooms", he="מרחב מוגן בכל קומה" if all(any(r["kind"] == "mamad" for r in s.H.plans[l["plan"]].get("rooms", [])) for l in up) else "מרחבים מוגנים"))
        return F

    def light(s):
        """rows of lamps in the soffits of balconies, as `shell` has built them; what building.json says itself wins"""
        own = s.B.get("light") or {}; rows = [] if own.get("balconies") else decks.rows(); return {**({"balconies": rows} if rows else {}), **own}

    def about(s):
        B, H = s.B, s.H; plans = [dict(en="Outlines, walls, doors, stairs, lifts, rooms and areas of the floors, read from the architect’s drawings.", he="קווי המתאר, הקירות, הדלתות, המדרגות, המעליות, החדרים והשטחים של הקומות, כפי שנקראו מתוכניות האדריכל.")]; same = [(l["id"], l["plan"]) for l in H.levels if l["plan"] != l["id"]]
        if same: n = {l["id"]: l for l in H.levels}; plans += [dict(en=f"{n[a].get('name_en') or a} follows the plan of {(n[b].get('name_en') or b).lower() if b in n else b}.", he=f"{n[a].get('name_he') or a} לפי התוכנית של {n[b].get('name_he') or b if b in n else b}.") for a, b in same[:3]]
        heights = s.assumed("storeys", "levels") and not (s.levels.get("from") or any(l.get("from") for l in s.levels.get("levels", [])) or (WORK / "heights.json").exists()); north = s.assumed("place.bearing") and not (s.frames.get("building_frame") or {}).get("from"); survey, open_ = [], []
        if heights: open_.append(dict(en="Storey heights: {ground} m for the ground floor, {storey} m for an office floor. No section was at hand.", he="גובה הקומות: {ground} מ׳ לקומת הקרקע ו־{storey} מ׳ לקומת משרדים. לא היה חתך בחומר שקיבלנו."))
        else: survey.append(dict(en="Storey heights from the drawings: {ground} m for the ground floor, {storey} m for an office floor. The roof is {roof} m above the entrance.", he="גובה הקומות לפי השרטוטים: {ground} מ׳ לקומת הקרקע ו־{storey} מ׳ לקומת משרדים. הגג נמצא {roof} מ׳ מעל הכניסה."))
        if s.assumed("place.lat", "place.lon"): open_.append(dict(en="The place of the building, and with it the path of the sun.", he="מיקום הבניין, ואיתו מסלול השמש."))
        else: survey.append(dict(en="The path of the sun, computed for the place. Sunrise {rise}, sunset {set}.", he="מסלול השמש, מחושב למקום. זריחה {rise}, שקיעה {set}."))
        if north: open_.append(dict(en="The direction of north: the drawings show no north arrow.", he="כיוון הצפון: בשרטוטים אין חץ צפון."))
        open_.append(dict(en="Façade: materials, colours and the division of the windows where the drawings do not show them.", he="החזית: חומרים, גוונים וחלוקת החלונות במקומות שהשרטוטים לא מראים אותם."))
        if (B.get("site") or {}).get("kind", "plot") == "osm" and (ROOT / "data/credits/osm.json").exists(): survey.append(dict(en="Streets and neighbouring buildings from OpenStreetMap; their heights are partly estimated.", he="הרחובות והבניינים השכנים לפי OpenStreetMap; חלק מהגבהים משוערים.")); open_.append(dict(en="Trees, cars, people and street furniture are illustrative.", he="העצים, הרכבים, האנשים וריהוט הרחוב הם להמחשה."))
        else: open_.append(dict(en="The surroundings: streets, neighbouring buildings, parking, trees, cars and people are illustrative, not the real place.", he="הסביבה: הרחובות, הבניינים השכנים, החניה, העצים, הרכבים והאנשים הם להמחשה ולא מראים את המקום האמיתי."))
        open_.append(dict(en="Furniture and materials inside are design proposals, not a specification.", he="הריהוט והחומרים בפנים הם הצעות עיצוב, ולא מפרט.")); return dict(lead=dict(en="This model was made from the building’s floor plans. This page says what comes from the plans and what we filled in.", he="המודל נבנה מתוכניות הקומה של הבניין. כאן כתוב מה נלקח מהתוכניות ומה השלמנו."), plans=plans, survey=survey, assumed=open_, legal=dict(en="For illustration only. Only the signed documents are binding.", he="להמחשה בלבד. מחייבים רק מסמכים חתומים."))

    def views(s):
        """offices.json: a place at the glass for every side of an office that has windows (only where the file has none)"""
        n = 0; F = {}
        for o in s.O:
            if o.get("views") or o["level"] not in s.S.floors: continue
            f = s.S.floors[o["level"]]; g = poly(o["poly"]); out = []
            for q in dict.fromkeys(o.get("facades") or []):
                d = s.T.plan(q); w = [(a, b) for a, b, m in f.glazing if abs((ang(m) - d + 180) % 360 - 180) < 30 and LineString([a, b]).distance(g) < .6]
                if not w: continue
                best = None
                for p in f.places(g, max(.5, math.sqrt(g.area / 200)), .4):
                    t = min(LineString(k).distance(Point(p)) for k in w)
                    if t > 3: continue
                    r, _ = f.rays(np.array(p), np.array([d - 25, d, d + 25])); r = float(r.min()); c = min(r, 20) - 2 * abs(t - 1.5)
                    if best is None or c > best[0]: best = (c, p)
                if best: out.append(dict(id=f"{o['id']}-{q}", eye=[round(best[1][0], 2), round(best[1][1], 2), EYE], look_bearing_plan_deg=round(d, 1), pitch_deg=-2, side=q))
            if out: o["views"] = out; n += 1
        if n: raw = read("data/offices.json", []); save("data/offices.json", json.dumps({**raw, "offices": s.O} if isinstance(raw, dict) else s.O, ensure_ascii=False, indent=1) + "\n")
        return n

    def town(s):
        """what the glass mirrors where no rays are traced (render/glsl/glass_shade.glsl.js, mirrorEnv): share of plots with a house toward +x, south, -x and north, and the usual height, from the houses that stand there"""
        O = read("data/site/obstacles.json", {}); c, R = O.get("centre"), min(O.get("reach") or 0, 230); A, tall = [0.] * 4, []
        if not c or R < 60: return None
        for p in (p for b in O.get("buildings", []) for p in b.get("parts") or [b] if len(p.get("poly") or []) > 2):
            g = poly(p["poly"]); x, y = g.centroid.x - c[0], g.centroid.y - c[1]; h = p.get("h") or (p.get("z1") or 0) - (p.get("z0") or 0)
            if 35 < math.hypot(x, y) < R and h > 2.5: A[(0 if x > 0 else 2) if abs(x) > abs(y) else (1 if y < 0 else 3)] += g.area; tall.append(h)
        plots = math.pi / 4 * (R * R - 35 ** 2) * (15 / 19) ** 2; return dict(share=[round(min(a / plots, .8), 2) for a in A], top=round(sorted(tall)[len(tall) // 2], 1) if tall else 6)

    def all(s):
        H, B, T = s.H, s.B, s.T; d = H.main; name = both(B.get("name") or dict(en=H.id)); tag = both(B.get("tagline")); addr = both(B.get("address")); P = B.get("place") or {}; place = {k: P[k] for k in ("lat", "lon", "tz", "date") if P.get(k) is not None}; a = [o.get("area") or 0 for o in s.O]
        sides = [dict(id=q, bearing=round(T.side(q), 1), en=NAME[point(T.side(q))][0], he=NAME[point(T.side(q))][1]) for q in T.sides()]; text = dict(en=f"{name['en']}: interactive 3D model of the building, its {len(s.O)} offices and its surroundings.", he=f"{name['he']}: מודל תלת־ממד אינטראקטיבי של הבניין, המשרדים והסביבה.")
        W = s.town()
        return {"_doc": "What the viewer has to know about this building besides its models. Written by pipeline/views, do not edit: change building.json. Format: PIPELINE.md 3.6.", "schema": "showcase-view/1", "id": H.id, "name": name, "short": B.get("short") or name["en"], "title": B.get("title") or " · ".join(dict.fromkeys(x for x in (name["he"], name["en"]) if x)), "description": text["en"], "lang": B.get("lang", "he"), "tagline": tag, "address": addr,
                "links": {"website": None, "phone": None, "maps": None, **(B.get("links") or {})}, "brand": s.brand(), "place": {**place, "bearing": round(H.bearing, 2), **({"town": W} if W else {})}, "start": "opening" if "opening" in s.S.out else next(iter(s.S.out), ""), "extent": s.extent(), "entrance": d and dict(level=H.ground["id"], at=list(d["c"]), n=[round(v, 4) for v in d["n"]], w=d["w"], label=[round(d["c"][k] + d["n"][k] * 3.4, 2) for k in (0, 1)]),
                "road": s.road(), "sides": sides, "facts": s.facts(), "drive": B.get("drive") or [], "about": s.about(), "light": s.light()}


def write(F):
    d = F.all(); n = F.views(); save("data/building.json", "{\n" + ",\n".join(f" {dump(k)}: {json.dumps(v, ensure_ascii=False)}" for k, v in d.items()) + "\n}\n"); return d, n


def questions(F):
    """what this stage had to assume: work/views/ask.json (PIPELINE.md 3.7)"""
    B, H = F.B, F.H; P = B.get("place") or {}; Q = []; q = lambda id, what, assumed, sure, answer: Q.append(dict(id=id, what=what, assumed=assumed, sure=sure, answer=answer))
    if not any(both(B.get("name")).values()): q("name", "what is the building called?", H.id, .1, 'building.json: "name": {"en": "…", "he": "…"}')
    if P.get("lat") is None or P.get("lon") is None: q("place", "where does the building stand? The path of the sun and the hour of dusk follow from it", "32.08 N, 34.78 E", .1, 'building.json: "place": {"lat": …, "lon": …}')
    if not any((B.get("links") or {}).values()): q("links", "how can one get in touch? Without website and phone these buttons are left out", "nothing", .5, 'building.json: "links": {"website": "https://…", "phone": "+972…"}')
    if not any(both(B.get("address")).values()): q("address", "address of the building", "none is shown", .4, 'building.json: "address": {"en": "…", "he": "…"}')
    for i, n in enumerate(F.S.notes + F.T.notes): q(f"note{i}", n, "done as well as the place allows", .5, 'building.json: "site"')
    return ask("views", Q)
