"""Plans of the building as the generators use them: `pt` (plantools, turned to the building of SHOWCASE_ROOT), storeys by role, heights, style.

STATUS keeps its own way (common.json with differences per floor); every other building has one complete file per drawn storey, and what such a file may leave open
(depth of the envelope, mullion lines, heights of doors …) gets its value here, by rule, so that no generator has to ask twice."""
import copy, json, math, os, re, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
import root  # noqa: E402
from root import HOME, OWN, ROOT, WORK, building, read  # noqa: E402,F401
if str(HOME / "pipeline/plan") not in sys.path: sys.path.insert(0, str(HOME / "pipeline/plan"))
import plantools as pt  # noqa: E402
sys.path.insert(0, str(Path(__file__).resolve().parent))
from openings import entrance, fit as windows, unknown  # noqa: E402

DEPTH = {"curtain": .225, "recessed": .225, "punched": .40, "solid": .40}                 # outer line to room side, where a plan does not say
LISTS = pt.LISTS


def style():
    """building.json → style, every value filled in"""
    s = building().get("style") or {}; f = s.get("facade") or {}; r = s.get("roof") or {}; w = f.get("window") or {}
    return {"main": f.get("main") or "curtain", "cladding": f.get("cladding") or "stone_beige_slabs", "frame": f.get("frame") or "metal_coated", "module": f.get("module") or None, "spandrel": f.get("spandrel", True) is not False, "fins": bool(f.get("fins")),
            "sill": float(w.get("sill") or .9), "head": float(w.get("head") or 2.7), "interior": s.get("interior") or "white", "ground": s.get("ground") or "glazed", "plant": r.get("plant", True) is not False, "terrace": bool(r.get("terrace")), "pv": bool(r.get("pv")),
            "tint": f.get("tint"), "canopy": f.get("canopy", True) is not False, "sign": f.get("sign", True) is not False}


def levels():
    """storeys of data/levels.json; every building has a roof: one that is not listed, or that got the plan of an office floor because nobody drew it, gets a plan by rule (rooftop.py)"""
    L = root.levels(); own = {l["plan"] for l in L if l["role"] != "roof"}
    if not any(l["role"] == "roof" for l in L): t = L[-1]; L.append({"id": "roof", "plan": "roof", "role": "roof", "ffl": round(t["ffl"] + t["h"], 3), "h": 2.9, "facade": "roof", "missing": True})
    for l in L:
        if l["role"] == "roof" and l["plan"] in own: l["plan"] = l["id"]; l["missing"] = True
    return L


def plans(*roles): return list(dict.fromkeys(l["plan"] for l in levels() if not roles or l["role"] in roles))


def level(id):
    """entry of levels.json; also for the id of a plan that several storeys share"""
    L = levels(); return next((l for l in L if l["id"] == id), None) or next(l for l in L if l["plan"] == id)


def same(plan):
    """storeys built from one plan"""
    return tuple(l["id"] for l in levels() if l["plan"] == plan)


def ceiling(id):
    """height of the ceilings of a storey: levels[].ceiling, else that of the building; the ground floor of a tall storey leaves .55 m for its ducts"""
    J = read("data/levels.json"); l = level(id); c = float(J["ceiling"])
    if l.get("ceiling"): return float(l["ceiling"])
    if l["role"] == "ground": return max(c, round(l["h"] - J["slab"] - .55, 2))
    return min(c, round(l["h"] - J["slab"] - .12, 2)) if l.get("h") else c


def module(L, want=None):
    """mullion lines of a glazed run: equal bays of about 1.35 m (or the module asked for), the outer ones 45 mm from the ends"""
    e = .045; n = max(1, round((L - 2 * e) / (want or 1.35))); return [round(e + (L - 2 * e) * i / n, 4) for i in range(n + 1)] if L > .5 else []


def reach(f, inner):
    """distance from a run of the facade to the inner line of the storey, None where it cannot be told"""
    if not inner: return None
    a, b = f["a"], f["b"]; L = math.dist(a, b)
    if L < .4: return None
    u = ((b[0] - a[0]) / L, (b[1] - a[1]) / L); n = (-u[1], u[0]); D = []
    for c, d in zip(inner, [*inner[1:], inner[0]]):                                          # parallel edges of the inner line that lie behind this run, weighted with their length
        l = math.dist(c, d)
        if l < .05 or ((d[0] - c[0]) * u[0] + (d[1] - c[1]) * u[1]) / l < .9995: continue
        s0, s1 = ((q[0] - a[0]) * u[0] + (q[1] - a[1]) * u[1] for q in (c, d)); h = (c[0] - a[0]) * n[0] + (c[1] - a[1]) * n[1]; w = min(s1, L) - max(s0, 0)
        if w > .1 and .04 < h < .9: D.append((w, round(h, 3)))
    return max(D)[1] if D and max(D)[0] > .3 * L else None


def whole(r, F):
    """outline of a room that crosses itself → its largest part; False if nothing is left of it"""
    from shapely.geometry import Polygon
    if len(r.get("poly") or []) < 3: F.append(f"{r['id']}: room without an area left out"); return False
    g = Polygon(r["poly"])
    if g.is_valid and g.area > .05: return True
    all_ = abs(g.area); g = max(getattr(g.buffer(0), "geoms", [g.buffer(0)]), key=lambda q: q.area, default=None)
    if g is None or g.area < .05: F.append(f"{r['id']}: room without an area left out"); return False
    r["poly"] = [[round(float(x), 4), round(float(y), 4)] for x, y in g.exterior.coords[:-1]]; r["holes"] = [[[round(float(x), 4), round(float(y), 4)] for x, y in h.coords[:-1]] for h in g.interiors]
    if all_ - g.area > .02 * all_: F.append(f"{r['id']}: outline crossed itself, its largest part taken")     # an outline that only touches itself (the leaf of an open door) loses nothing
    return True


def indoors(P):
    """an outer wall that runs on into the building, between two wings, is a wall of the rooms there: the part inside the inner line gets the kind `core`, otherwise nobody builds it"""
    from shapely.geometry import LineString, Point, Polygon
    I = Polygon(P["inner"]).buffer(0); deep = I.buffer(-.03)
    for w in [w for w in P["walls"] if w["kind"] == "ext_solid" and math.dist(w["a"], w["b"]) > .15]:
        g = LineString([w["a"], w["b"]]).intersection(I)
        for q in getattr(g, "geoms", [g]):
            if q.is_empty or q.intersection(deep).length < .15: continue
            n = f"{w['id']}-in{sum(v['id'].startswith(w['id'] + '-in') for v in P['walls']) + 1}"; P["walls"].append({**w, "id": n, "kind": "core", "a": list(q.coords[0]), "b": list(q.coords[-1])})
            for d in P["doors"]:
                if d.get("wall") == w["id"] and q.distance(Point(d["c"])) < .1: d["wall"] = n


def clear(P):
    """a handrail along a wall ends beside a door, it does not run across"""
    from shapely.geometry import LineString
    from shapely.ops import unary_union
    W = {w["id"]: w for w in P["walls"]}; Z = []
    for d in P["doors"]:
        w = W.get(d.get("wall")); l = math.dist(w["a"], w["b"]) if w else 0
        if l > .01: h = d["w"] / 2 + .06; u = [(q - p) / l for p, q in zip(w["a"], w["b"])]; Z.append(LineString([[c + k * h * t for c, t in zip(d["c"], u)] for k in (-1, 1)]).buffer((w.get("t") or .1) / 2 + .15, cap_style=2))
    Z = unary_union(Z)
    for s in P.get("stairs") or []:
        if s.get("rails"): s["rails"] = [[list(p) for p in q.coords] for R in s["rails"] for g in [LineString(R).difference(Z)] for q in getattr(g, "geoms", [g]) if q.length > .3]


def attempt(F, what, f, *a):
    """a rule that fails leaves the plan as it is, and a note"""
    try: f(*a)
    except Exception as e: F.append(f"{what}: left out, {e.__class__.__name__}: {e}")


def filled(P, id):
    """a plan with everything the generators need; what was missing stands in P["filled"]"""
    P = copy.deepcopy(P); s = style(); F = P["filled"] = []
    for k in LISTS:
        P[k] = [e for e in P.get(k) or [] if isinstance(e, dict)]
        for e in P[k]: e.setdefault("src", "own")
    l = next((l for l in levels() if id in (l["id"], l["plan"])), {})
    for k in ("outline", "inner"):                                                       # counterclockwise like the runs of the facade: `reach` compares directions
        if (q := P.get(k)) and sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(q, [*q[1:], q[0]])) < 0: P[k] = q[::-1]
    for i, r in enumerate(P["rooms"]): r.setdefault("id", f"{id}-r{i + 1}")
    P["rooms"] = [r for r in P["rooms"] if whole(r, F)]                                  # first of all: the rules for windows and doors below ask where the rooms are
    for f in P["facade"]: f.setdefault("kind", "curtain")
    if l.get("role") in ("ground", "office") and unknown(P): attempt(F, "windows by rule", windows, P, s, l["role"], l.get("h"))
    for f in P["facade"]:
        k = f.setdefault("kind", "curtain"); L = math.dist(f["a"], f["b"])
        d, given = reach(f, P.get("inner")), f.get("depth")                                  # the outer wall is as thick as the way to the rooms, whatever the run says
        if d and (not given or abs(d - given) > .012):
            f["depth"] = d; f["profile"] = {**(f.get("profile") or {}), "inner": d}
            if given: F.append(f"{f.get('id')}: depth {d} as far as the inner line, not {given}")
        elif not given: f["depth"] = (f.get("profile") or {}).get("inner") or DEPTH.get(k, .225); F.append(f"{f.get('id')}: depth {f['depth']}")
        p = f.setdefault("profile", {}) or {}; f["profile"] = p; p.setdefault("inner", f["depth"]); f.setdefault("doors", []); f.setdefault("windows", []); f.setdefault("stations", [])
        if k != "punched" and not f.get("stations"): f["stations"] = module(L, s["module"]); F.append(f"{f.get('id')}: {len(f['stations'])} mullion lines")
        for w in f["windows"]:
            if w.get("sill") is None: w["sill"] = s["sill"]
            if w.get("head") is None: w["head"] = s["head"]
        for d in f["doors"]: d.setdefault("h", 2.35); d.setdefault("kind", "glass")
    attempt(F, "entrance by rule", entrance, P, l.get("role"))
    if P.get("inner") and l.get("role") != "roof": attempt(F, "outer walls that run on inside", indoors, P)
    for i, d in enumerate(P["doors"]): d.setdefault("id", f"d{i + 1}"); d.setdefault("h", 2.3 if d.get("kind") == "elevator" else 2.12); d.setdefault("kind", "single")
    attempt(F, "handrails end at doors", clear, P)
    P["slab"] = {"outer": P["outline"], "holes": [], **(P.get("slab") or {})}; P["level"] = id; P.setdefault("inner", P["outline"])
    if any(r["kind"].startswith("wc") for r in P["rooms"]): import wet; attempt(F, "WC by rule", wet.fit, P)
    return P


def load_level(id, own=None, common=None):
    """plan of a storey (or of the plan several storeys share)"""
    if own is None:
        f = ROOT / f"data/plan/{id}.json"; f = f if f.exists() else ROOT / f"data/plan/{level(id)['plan']}.json"
        if not f.exists(): raise SystemExit(f"{f}: not there")
        own = json.loads(f.read_text())
    return filled(own, id)


# what a room is used for: `use` of the plan, otherwise its kind and the words of its name
USE = [("cafe", r"cafe|café|coffee|restaurant|bistro|קפה|מסעד|בר "), ("bikes", r"bicycle|bike|אופני"), ("waste", r"waste|refuse|garbage|bin room|אשפ|פסול"), ("changing", r"changing|locker|dressing|shower|מלתח|מקלח"),
       ("it", r"\bit\b|server|comm|telecom|תקשורת|שרת"), ("electric", r"electr|switch|meter|חשמל|מונים"), ("pumps", r"pump|water tank|sprinkler|משאב|מאגר"), ("mail", r"mail|post|דואר"), ("cleaning", r"clean|janitor|ניקיון|ניקוי"),
       ("store", r"stor(e|age)|depot|archive|מחסן|ארכיון|אחסון"), ("kitchen", r"kitchen|pantry|tea|מטבח"), ("meeting", r"meeting|conference|board|ישיבות|ועידה|דיונים"), ("office", r"management|office|admin|ניהול|הנהלה|משרד"),
       ("gallery", r"gallery|showroom|exhibition|גלרי|תצוג"), ("shop", r"shop|store|retail|market|pharmac|bank|חנות|מסחר|בית מרקחת|בנק")]
QUIET = ("stairs", "shaft", "office", "balcony_shared", "balcony_assigned", "terrace")            


def area(q): return abs(sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(q, [*q[1:], q[0]]))) / 2


def use(r, role="office"):
    """what a room is for; None = leave it empty"""
    k = r["kind"]; name = f"{r.get('name_en') or ''} {r.get('name_he') or ''}".lower(); u = (r.get("use") or "").lower()
    if k in QUIET or r.get("open_air") or k.startswith("lift"): return None
    if k == "lobby": return "lobby" if role == "ground" and area(r["poly"]) > 24 else "landing"
    if k == "corridor": return "corridor"
    if k in ("wc_m", "wc_f", "wc_acc"): return "wc"
    if k == "mamad": return "shelter"
    for n, w in USE:
        if u and re.search(w, u): return n
    for n, w in USE:
        if (n != "store" or k != "retail") and re.search(w, name): return n
    return {"retail": "shop", "management": "office", "meeting": "meeting", "cafe": "cafe"}.get(k, "store" if k == "utility" else None)


def floors():
    """drawn storeys that have offices, lowest first"""
    O = {o["level"] for o in read("data/offices.json", [])}; return [p for p in plans() if p in O]


if not OWN: pt.ROOT, pt.DATA, pt.CACHE, pt.load_level = ROOT, ROOT / "data", WORK / "cache", load_level
