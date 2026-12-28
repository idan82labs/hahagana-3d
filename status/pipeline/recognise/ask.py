"""ask - the open questions (PIPELINE.md 3.7). Few, each one for a person with the sheet in hand, the same question on several places only once;
what nobody can answer or what changes nothing goes into the list of doubts, the last table of the report."""
import hashlib
import json
import math
import re

import numpy as np
from shapely.geometry import Point, Polygon
from shapely.ops import unary_union

from units import order

j = lambda d: json.dumps(d, ensure_ascii=False)
r1 = lambda p: [round(float(v), 1) for v in p]
r2 = lambda p: [round(float(v), 2) for v in p]
OFFICE = re.compile(r"משרד|יחידה|סטודיו|office|suite|\bunit|studio", re.I)
OPEN = {"terrace", "balcony_shared", "balcony_assigned", "shaft", "roof"}      # nobody misses a door there
ROLES = {"ground": "ground", "office": "office", "roof": "roof", "basement": "basement"}


class Asked:
    def __init__(s):
        s.q, s.doubts = {}, []

    def put(s, key, level, what, at=None, many=None, assumed=None, sure=.5, answer="", weight=1.0, short=None, stop=False):
        """one question; those with the same key become one with several places. `many`: its text then, {n} = how many, {on} = on which storeys. `short`: what is said of this place.
        stop: nothing is built before it is settled"""
        g = s.q.setdefault(key, dict(what=what, many=many, assumed=assumed, sure=sure, answer=answer, weight=0.0, places=[]))
        g["weight"] = max(g["weight"], weight * (1.15 - sure) + 100 * stop)
        g["stop"] = g.get("stop") or stop
        p = {"level": level, "at": None if at is None else r2(at)}
        if short:
            p["what"] = short
        if p not in g["places"]:
            g["places"].append(p)

    def doubt(s, level, kind, what, at=None, sure=None):
        s.doubts.append(dict(level=level, kind=kind, what=what, at=None if at is None else r2(at), sure=None if sure is None else round(float(sure), 2)))

    def list(s):
        out = []
        for key, g in s.q.items():
            P = g["places"]
            on = ", ".join(dict.fromkeys(p["level"] for p in P if p["level"]))
            what = g["what"] if len(P) == 1 or not g["many"] else g["many"].format(n=len(P), on=on)
            k = hashlib.md5(f"{key}|{P[0]['level']}|{P[0]['at'] and [round(v) for v in P[0]['at']]}".encode()).hexdigest()[:6]
            while any(q["id"] == k for _, q in out):
                k = hashlib.md5(k.encode()).hexdigest()[:6]
            q = dict(id=k, level=P[0]["level"], what=what, at=P[0]["at"], assumed=g["assumed"], sure=round(float(g["sure"]), 2), answer=g["answer"])
            if len(P) > 1 or P[0].get("what"):
                q["places"] = P
            if g["stop"]:
                q["stop"] = True
            out.append((g["weight"] * (1 + .25 * math.log2(len(P))), q))
        return [q for _, q in sorted(out, key=lambda x: (-x[0], x[1]["id"]))]


def doors_of(P, lay=None):
    return P["doors"] + [d for f in P["facade"] for d in f.get("doors", [])] + [d for o in (lay or {}).values() for d in (o.get("plan") or {}).get("doors", [])]


def fits(r):
    """how far the printed area is from the nearest of the areas that such a number can mean: inside the walls, or to their middle and the outer face. -> (difference in m2, that area)"""
    p = r["area_printed"]
    v = min((x for x in (r["area_poly"], r.get("area_gross"), r.get("area_rooms"), r.get("area_with_balcony")) if x), key=lambda x: abs(x - p))
    return v - p, v


def bad_fit(r):
    d, _ = fits(r)
    return abs(d) > max(.03 * r["area_printed"], .35)


def shared(P):
    """ids of rooms that run into each other without a wall and whose printed areas fit together: where one ends and the next begins is not drawn, so a part of a
    metre in between is no fault"""
    from shapely.geometry import Polygon
    R = [(r, Polygon(r["poly"])) for r in P["rooms"] if r.get("area_printed") and len(r["poly"]) > 2 and not r["kind"].startswith("balcony")]
    up = list(range(len(R)))

    def root(i):
        while up[i] != i:
            i = up[i]
        return i
    for i, (_, g) in enumerate(R):
        for j in range(i):
            h = R[j][1]
            if g.distance(h) < .02 and g.buffer(.02).intersection(h.exterior).length > .6:
                up[root(i)] = root(j)
    out = set()
    for k in {root(i) for i in range(len(R))}:
        Q = [r for i, (r, _) in enumerate(R) if root(i) == k]
        want = sum(r["area_printed"] for r in Q)
        if len(Q) > 1 and min(abs(sum(r.get(key) or r["area_poly"] for r in Q) - want) for key in ("area_poly", "area_gross")) < max(.02 * want, .35):
            out |= {r["id"] for r in Q if abs(fits(r)[0]) < .15 * r["area_printed"]}
    return out


def collect(B, S, rec, plans, lays, stack, checks, heights, roles):
    """everything that is not certain. roles {level: ground | office | roof | basement}. -> Asked"""
    A = Asked()
    for t in rec["bad"]:
        A.put(f"bad {t}", None, t, None, None, "left out", 0, "corrections.json", 12)
    for lv, D in rec["done"].items():
        for n, what in D:
            if what is None:
                A.put("nothing there", lv, f"line {n} of corrections.json found nothing within .5 m of its place", None, "{n} lines of corrections.json found nothing within .5 m of their place", "left out", 0, "corrections.json: look at the coordinates in the picture of the storey", 12, f"line {n}")
    for q in S.get("ask") or []:
        k = re.sub(r"[\d.:]+|'[^']*'", "#", q["what"])
        w = 7 if re.search(r"scale|storey|floor|level|kind", q["what"]) else 4
        A.put(f"sheet {k}", q.get("level"), f"{q.get('sheet') or ''}: {q['what']}".strip(": "), None, q["what"] + " ({n} sheets)", q.get("assumed"), q.get("sure", .5), q.get("answer") or 'building.json, "sheets": the line of this sheet with "level", "applies_to", "scale" or "kind"', w, q.get("sheet"), bool(q.get("stop")))
    for q in rec["asks"] + [dict(q, level=lv) for lv, f in rec["floors"].items() for q in f["asks"]]:
        A.put(q.get("key") or f"{q.get('level')} {q['what']}", q.get("level"), q["what"], q.get("at"), q.get("many"), q.get("assumed"), q.get("sure", .5), q.get("answer", ""), q.get("weight", 1), q.get("short"),
              bool(q.get("stop")) and q.get("level") not in (rec.get("accepted") or []))
    lean = {a.get("ref") for lv, a in rec["align"].items() if a.get("ref") != lv}      # storeys that others were laid on
    for lv, a in rec["align"].items():
        if lv in plans and a.get("n") is not None and (a["score"] < .35 or (a["error"] or 0) > .03 or a["n"] < 6):
            loose = a["n"] < 6 and (roles.get(lv) != "roof" or lv in lean)      # the walls of a whole storey stand nowhere above those of the others: it lies wrongly, or is no storey of this house
            A.put(f"align {lv}", lv, f"does {lv} lie right over {a['ref']}? Their cores look alike by {100 * a['score']:.0f} %, {a['n']} wall faces lie {1000 * (a['error'] or 0):.0f} mm apart", None, None, "as in the picture of the storeys over each other", .3, j({"level": lv, "op": "shift", "by": [0.0, 0.0], "turn": 0}) + ("; if the picture is right: " + j({"level": lv, "op": "accept"}) if loose else ""), 8,
                  stop=loose and lv not in (rec.get("accepted") or []))
    told = cannot_stand(A, plans, rec, roles, {q["sheet"]: q for q in S.get("sheets") or []})
    steps(A, plans, stack, roles, told)
    for lv, P in plans.items():
        if lv not in (rec.get("accepted") or []) and senseless(A, lv, P, lays.get(lv) or {}, (rec["floors"].get(lv) or {}).get("facts") or {}, roles.get(lv)):
            continue                                              # one question instead of twenty about things that are not there
        storey(A, lv, P, lays.get(lv) or {}, roles.get(lv))
        if lv not in (rec.get("accepted") or []):
            one_user(A, lv, P)
    drawn = sorted(plans, key=lambda k: -Polygon(plans[k]["outline"]).area)
    for lv, P in plans.items():
        a, b = Polygon(P["outline"]).area, Polygon(plans[drawn[0]]["outline"]).area
        if a < .3 * b and not any(r["kind"] in OPEN and r["area_poly"] > .2 * b for r in P["rooms"]):
            A.put("small", lv, f"only {a:.0f} m2 of {lv} were found, {drawn[0]} has {b:.0f}: is there more of it, open roof or terrace?", None, None, f"{a:.0f} m2", .3, j({"level": lv, "op": "wall", "a": ["x", "y"], "b": ["x", "y"], "t": .2, "kind": "parapet"}), 6)
    unsettled(A, B, rec, plans, heights, roles)
    for lv, bad in checks.items():
        for t in bad:
            A.doubt(lv, "check of the file", t)
    return A


def senseless(A, lv, P, lay, f, role):
    """True if what was found cannot be the plan of a floor: then the stage `check` ends here with one question that names the reasons"""
    D, s = doors_of(P, lay), P["source"]
    w = [d["w"] / (2 if d.get("hinge2") else 1) for d in D if d.get("hinge") and d.get("leaf") not in ("cupboard", "cubicle")]
    leaf = float(np.median(w)) if len(w) >= 3 else None
    if f.get("leaf") and (leaf is None or f.get("held", 0) < .3 * f["leaf"][1]):
        leaf = f["leaf"][0]
    if leaf and not .55 < leaf < 1.35:                            # a leaf is .6 to 1.3 m wide in every country
        A.put(f"scale {lv}", lv, f"the scale of {s.get('sheet')} ({lv}) is wrong: its doors would be {leaf:.2f} m wide", None, None, f"{s['per_m']:.4f} units a metre", .05, j({"level": "*", "op": "scale", "sheet": s.get("sheet"), "per_m": round(s["per_m"] * leaf / .9, 4)}) + '  (this value makes them .90 m; better: "scale" of the sheet in building.json, or per_m from a printed dimension)', 14, stop=True)
        return True
    area, W, R = Polygon(P["outline"]).area, len(P["walls"]), sum(r["kind"] not in OPEN for r in P["rooms"])
    why = []
    if role != "roof":
        if f.get("page", 0) > .93:
            why.append("the outer line that was found is the frame of the sheet")
        if W < 8 or not D or area < 30:
            why.append(f"only {W} walls and {len(D)} doors were found, {area:.0f} m2")
        if W > 100 and W > 12 * max(1, R):
            why.append(f"{W} pieces of wall make only {R} rooms")
        if f.get("swings", 0) >= 6 and f["held"] < .4 * f["swings"]:
            why.append(f"{f['swings']} door swings are drawn, {f['held']} doors stand in a wall that was found")
        for k in (0, 1):
            if f.get("span") and f["span"][k] > 1.25 * f["size"][k] + .5:
                why.append(f"a printed dimension of {f['span'][k]:.2f} m is longer than all that was found, {f['size'][k]:.2f} m")
        if f.get("closed", 1) < .6:
            why.append("its outer line is not closed")
    if why:
        A.put(f"senseless {lv}", lv, f"the building was not found on {s.get('sheet')} ({lv}): " + "; ".join(why[:3]), None, None, "nothing is built", .05,
              'a cleaner drawing in input/ (best the PDF or DXF of the drawing program; if several plans stand on this page, give each plan its own page), or building.json, "sheets": "kind", "level", "scale" of this sheet; if the picture in the report is right all the same: corrections.json ' + j({"level": lv, "op": "accept"}), 20, stop=True)
    elif s.get("kind") != "vector":                              # lines of a picture are guessed from its dots: a person looks before anything is built
        A.put(f"picture {lv}", lv, f"{s.get('sheet')} ({lv}) is a picture, no drawing with lines: is what was found right? Compare it with the sheet", None, None, "nothing is built before that", .3,
              "best the PDF or DXF of the drawing program in input/; if the picture in the report is right: corrections.json " + j({"level": lv, "op": "accept"}), 8, stop=True)
    return bool(why)


def into_the_air(P, low=None):
    """doors in the outer wall with no balcony, terrace, stair or roof of the storey below behind them"""
    O = Polygon(P["outline"]).buffer(0)
    floor = [Polygon(r["poly"]).buffer(.3) for r in P["rooms"] if r["kind"] in OPEN or r["kind"].startswith("balcony") or r.get("open_air")] + [Polygon(t["poly"]).buffer(.5) for t in P["stairs"]]
    floor += [Polygon(q).difference(O.buffer(.3)).buffer(.1) for q in ((P.get("slab") or {}).get("outer"), low and low["outline"]) if q]
    out = []
    for f in P["facade"]:
        u = np.subtract(f["b"], f["a"]) / math.dist(f["a"], f["b"])
        for d in f.get("doors", []):
            q = Point(np.array(d["c"]) + .75 * np.array([u[1], -u[0]]))
            if not O.contains(q) and not any(g.contains(q) for g in floor):
                out.append(d)
    return out


def cannot_stand(A, plans, rec, roles, sheets={}):
    """what no building can have, whatever its drawing looks like: doors into the air, lifts and stairs with a storey left out, a storey that ends where its own drawing
    goes on. A person looks at it before anything is built; `accept` says that it is so. -> {(kind, storey)} of what is said here and not again below"""
    ids, ok, told = sorted(plans, key=order), set(rec.get("accepted") or ()), set()
    first = max(order("L00"), min(map(order, ids)))                # the entrance, or the lowest storey that is drawn
    up = [lv for lv in ids if roles.get(lv) != "roof"]
    yes = lambda lv: j({"level": lv, "op": "accept"})

    def other(lv):
        """a plan of something else, taken for a storey"""
        q = sheets.get(plans[lv]["source"].get("sheet")) or {}
        return f"; if '{q.get('title') or q['sheet']}' is no plan of this storey: building.json, \"sheets\": " + j([{"file": q.get("file"), "page": q.get("page"), **({"part": q["part"]} if q.get("part") else {}), "kind": "ignore"}]) if q.get("sure", 1) < .6 else ""
    for low, lv in zip(ids[:-1], ids[1:]):
        D = into_the_air(plans[lv], plans[low]) if lv in up and lv not in ok and order(lv) > first else ()
        for d in D:
            A.put("air", lv, f"a door in the outer wall of {lv} leads into the air, no balcony, terrace or stair lies behind it: is it a window?", d["c"], "{n} doors in the outer walls of {on} lead into the air, no balcony, terrace or stair lies behind them: are they windows?",
                  "doors", .3, "corrections.json, a line for every storey. Windows: " + j({"level": lv, "op": "windows"}) + "; doors: " + yes(lv) + other(lv), 6, stop=len(D) > 2)
    for key, name, get in (("elevators", "lift", lambda e: e["car"]), ("stairs", "stair", lambda t: t["poly"])):
        spots = []                                                 # one entry for each lift: {storey: its place there}
        for lv in ids:
            for e in plans[lv][key]:
                g = Polygon(get(e)).buffer(.3)
                q = next((q for q in spots if lv not in q and any(g.intersection(h).area > .2 * min(g.area, h.area) for h in q.values())), None)
                spots.append({lv: g}) if q is None else q.update({lv: g})
        for lv in up:
            told |= {(key, lv)} if lv in ok else set()
            for q in spots if lv not in ok else ():
                over, under = [i for i in q if order(i) > order(lv)], [i for i in q if order(i) < order(lv)]
                # between two storeys that have it; a lift has to be reached from the entrance; a storey without any stair
                if lv in q or not (over and under or over and key == "elevators" and order(lv) >= first or key == "stairs" and not plans[lv][key]):
                    continue
                told.add((key, lv))
                A.put(f"gap {key}", lv, f"a {name} of {(over + under)[0]} is missing on {lv}: nobody gets on or off there. Where is it?", next(iter(q.values())).centroid.coords[0],
                      "{on}: the " + name + "s that stand above or below are missing there, nobody gets on or off. Where are they?", "none", .1,
                      f"a clearer drawing of the storey in input/, or in corrections.json the walls of its shaft: " + j({"level": lv, "op": "wall", "a": ["x", "y"], "b": ["x", "y"], "t": .2, "kind": "shaft"}) + "; if there is none: " + yes(lv) + other(lv), 9,
                      f"it is on {', '.join(sorted(q, key=order))}", stop=True)
    for lv in up:
        told |= {("part", lv)} if lv in ok else set()
        S = (((rec.get("floors") or {}).get(lv) or {}).get("facts") or {}).get("short") or [] if lv not in ok else []
        for than in dict.fromkeys(q["than"] for q in S):
            T = sorted((q for q in S if q["than"] == than and q["drawn"] > .5), key=lambda q: -q["share"])
            if sum(q["share"] for q in T) > .05:
                told.add(("part", lv))
                for q in T:
                    A.put(f"short {lv}", lv, f"{lv} ends {q['area']:.0f} m2 before {than} does, but its drawing goes on there: which outer wall was not found?", q["at"],
                          f"{lv} is {100 * sum(q['share'] for q in T):.0f} % smaller than {than}, but its drawing goes on there: which outer walls were not found?", "the storey is smaller", .1,
                          "corrections.json: the wall that is missing, " + j({"level": lv, "op": "wall", "a": q["a"], "b": q["b"], "t": q["t"], "kind": "ext_solid"}) + "; if the storey is smaller: " + yes(lv) + other(lv), 9 + 20 * q["share"], f"{q['area']:.0f} m2", stop=True)
                break
    return told


def one_user(A, lv, P):
    """many small rooms without the word office on them: rooms of one user, not offices for rent"""
    R = [r for r in P["rooms"] if r["kind"] == "office"]
    small = [r for r in R if r["area_poly"] < 30 and not (r.get("printed") and OFFICE.search(f"{r['name_he']} {r['name_en']}"))]
    if len(small) >= 8 and len(small) > .6 * len(R):
        A.put(f"one user {lv}", lv, f"{len(small)} rooms of {np.median([r['area_poly'] for r in small]):.0f} m2 on {lv} would each become an office for rent: are they rooms of one user?", small[0]["label"], None, f"{len(small)} offices", .1,
              "if each is let on its own: corrections.json " + j({"level": lv, "op": "accept"}) + "; if not: a line for every room that is no office, " + j({"level": lv, "op": "set", "what": "room", "at": ["x", "y"], "value": {"kind": "utility"}}), 15, stop=True)


def storey(A, lv, P, lay, role):
    D = doors_of(P, lay)
    # areas
    asked, open_ = set(), shared(P)
    for r in P["rooms"]:
        if r.get("area_printed") and bad_fit(r) and r["kind"] not in ("roof",) and r["id"] not in open_:
            d, v = fits(r)
            asked.add(r["id"])
            A.put("area", lv, f"{r['name_he'] or r['name_en']} ({r['id']}): {r['area_printed']:g} m2 are printed, {v:.1f} m2 were found: which wall is missing or too much?", r["label"], "{n} rooms are not as large as printed: which walls are missing or too much?", f"{v:.1f} m2", .4,
                  j({"level": lv, "op": "wall", "a": ["x", "y"], "b": ["x", "y"], "t": .1, "kind": "partition"}) + " or " + j({"level": lv, "op": "remove", "what": "wall", "at": ["x", "y"]}), min(6, 2 + abs(d) / 10), f"{r['id']}: {r['area_printed']:g} printed, {v:.1f} found")
    for r in P["rooms"]:
        if r["id"] in asked:
            continue
        if r.get("sure", 1) < .65 and not r.get("area_printed") and r["area_poly"] > 5 and not r["kind"].startswith("balcony"):
            A.put("what", lv, f"what is this area of {r['area_poly']:.0f} m2?", r["label"], "what are these {n} areas ({on})?", f"{r['name_en']} ({r['kind']})", r["sure"], j({"level": lv, "op": "set", "what": "room", "at": r1(r["label"]), "value": {"kind": r["kind"], "name_he": r["name_he"], "name_en": r["name_en"]}}), min(4, .8 + r["area_poly"] / 60), f"{r['area_poly']:.0f} m2, taken for {r['kind']}")
        elif r.get("sure", 1) < .65:
            A.doubt(lv, r["kind"], f"{r['name_en']}, {r['area_poly']:.1f} m2 ({r['id']})", r["label"], r["sure"])
    # rooms that nothing leads into
    C = [Point(d["c"]) for d in D] + [Point(np.mean(e["door"], 0)) for e in P["elevators"]]
    inside = [dict(id=f"{i} {z['kind']}", kind=z["kind"], poly=z["poly"], label=r2(Polygon(z["poly"]).representative_point().coords[0]), area_poly=z["area"], name_en=z.get("name_en") or z["kind"]) for i, o in lay.items() for z in (o.get("plan") or {}).get("zones", [])]
    for r in P["rooms"] + inside:
        if r["kind"] in OPEN or r["area_poly"] < 2 or r.get("open_air") or r["id"] in asked:
            continue
        g = Polygon(r["poly"]).exterior
        if not any(g.distance(c) < .5 for c in C):
            A.put("no door", lv, f"where is the door of this room ({r['name_en']}, {r['area_poly']:.0f} m2)?", r["label"], "where are the doors of these {n} rooms?", "none", .3, j({"level": lv, "op": "door", "at": ["x", "y"], "w": .9, "kind": "single", "hinge": "left", "swing": "in"}), 2.5 if r["kind"] == "office" else 1.6, f"{r['id']}, {r['area_poly']:.0f} m2")
    for e in P["elevators"]:                                     # no office begins at a lift
        q = Point(np.mean(e["door"], 0))
        r = next((r for r in P["rooms"] if r["kind"] == "office" and Polygon(r["poly"]).distance(q) < .5), None)
        if r:
            A.put(f"lift into {lv} {r['id']}", lv, f"the lifts open straight into {r['id']}: is the wall of a lobby missing?", q.coords[0], None, "no lobby", .4, j({"level": lv, "op": "wall", "a": ["x", "y"], "b": ["x", "y"], "t": .1, "kind": "partition_glass"}), 3)
    # windows whose height nobody wrote down
    n = [(np.array(f["a"]) + (np.array(f["b"]) - f["a"]) / math.dist(f["a"], f["b"]) * (w["s0"] + w["s1"]) / 2).round(2).tolist() for f in P["facade"] if f["kind"] == "punched" for w in f["windows"] if "sill" not in w]
    where, n = n[0] if 0 < len(n) < 4 else None, len(n)
    if n:
        A.put("sills", lv, f"how high do the windows of {lv} stand? {n} have no size beside them", where, "how high do the windows stand? On {on} some have no size beside them", "sill and head as in building.json, style.facade.window", .4, 'building.json: "style": {"facade": {"window": {"sill": .9, "head": 2.7}}}', 1.6, f"{n} windows")
    for d in D:
        if d.get("sure", 1) < .6:
            A.doubt(lv, "door", f"{d['id']}, {d['w']:.2f} m", d["c"], d["sure"])
    for w in P["walls"]:
        if w.get("sure", 1) < .6 and not w.get("cubicle"):
            A.doubt(lv, "wall", f"{w['id']}, {math.dist(w['a'], w['b']):.1f} m, {100 * w['t']:.0f} cm", np.mean([w["a"], w["b"]], 0), w["sure"])


def steps(A, plans, stack, roles, told=()):
    for lv, P in plans.items():
        for t in P["stairs"]:
            at = np.mean(t["poly"], 0)
            if t.get("sure", 1) < .6:
                A.put(f"up {t['id']}", lv, f"which way does the stair {t['id'].split('-')[0]} go up?", at, "which way does the stair " + t["id"].split("-")[0] + " go up ({on})?", t["direction_up"], t["sure"], j({"level": lv, "op": "set", "what": "stairs", "at": r1(at), "value": {"direction_up": [-v + 0.0 for v in t["direction_up"]]}}), 1.5)
            elif t.get("sure", 1) < .8:
                A.doubt(lv, "stairs", f"{t['id']}: {t['risers']} risers", at, t["sure"])
    up = [lv for lv in plans if roles.get(lv) != "roof"]
    none = [lv for lv in up if not plans[lv]["stairs"]]
    if len(up) > 1 or len(plans) > 1:
        for lv in [lv for lv in none if ("stairs", lv) not in told]:
            A.put("no stairs", lv, f"no stairs were found on {lv}: where are they?", None, "no stairs were found on {on}: where are they?", "none", .3, 'a clearer drawing of the storey in input/, or building.json "sheets" if this is not a floor plan', 5)
    through(A, plans, stack, roles, told)


def through(A, plans, stack, roles, told=()):
    """a lift, a stair, a column and the outer line go on from storey to storey: what stops is said, one question for a kind"""
    c = lambda o: np.array(o["c"]) if o.get("c") else np.mean(o["poly"], 0)
    get = {"lifts": lambda P: [(np.mean(e["car"], 0), Polygon(e["car"])) for e in P["elevators"]],
           "stairs": lambda P: [(np.mean(t["poly"], 0), Polygon(t["poly"])) for t in P["stairs"]],
           "columns": lambda P: [(c(o), None) for o in P["solids"] if o["kind"] == "column"]}
    up = [lv for lv in plans if roles.get(lv) != "roof"]
    n = sum(len(plans[lv].get("applies_to") or [lv]) for lv in up)
    lifts = [lv for lv in up if plans[lv]["elevators"]]
    if n > 2 and not lifts:
        A.put("no lifts", up[0], f"no lift was found on any of the {n} storeys: is there one?", None, None, "none", .3, 'a clearer drawing in input/, or a line for the walls of its shaft: ' + j({"level": up[0], "op": "wall", "a": ["x", "y"], "b": ["x", "y"], "t": .2, "kind": "core"}), 4)
    for lv in up if lifts else []:
        if lv not in lifts and ("elevators", lv) not in told:
            A.put("no lifts here", lv, f"no lift was found on {lv}, but on {', '.join(lifts)}: does it not stop here?", None, "no lifts were found on {on}, but on other storeys: do they not stop there?", "none", .3, 'nothing if it is so; otherwise a clearer drawing of the storey in input/', 5)
    for r in stack:                                               # not what ends below the roof
        if roles.get(r["b"]) == "roof":
            continue
        for a, b, where in ((r["a"], r["b"], "above"), (r["b"], r["a"], "below")):
            P, Q = plans[a], plans[b]
            O = Polygon(Q["outline"]).buffer(-.05)
            for k, name in (("lifts", "lift"), ("stairs", "stair"), ("columns", "column")):
                X, Y = get[k](P), get[k](Q)
                if not Y or (dict(lifts="elevators").get(k, k), b) in told:
                    continue                                      # none at all there: asked above, or a storey without columns
                for p, g in X:
                    if any(math.dist(p, q) < .5 or h is not None and h.buffer(.3).contains(Point(p)) for q, h in Y) or where == "below" and not O.contains(Point(p)):
                        continue                                  # (the same stair can be drawn with other flights)
                    if k == "columns" and not O.contains(Point(p)):
                        continue                                  # the storey above is smaller
                    if k == "columns":
                        A.put("columns", b, f"a column of {a} is not on {b}: does it end there, or is it hidden in a wall?", p, "{n} columns stand on one storey but not on the next ({on}): do they end there, or are they hidden in walls?", "as in the pictures", .4,
                              "nothing if the picture is right; one too much: " + j({"level": a, "op": "remove", "what": "column", "at": r1(p)}), 3, f"on {a}, not on {b}")
                    else:
                        A.put(f"ends {k}", b, f"a {name} of {a} is not on {b}: does it end there?", p, "{n} " + name + "s do not go on to the next storey ({on}): do they end there?", "it ends there", .4,
                              "nothing if it ends; otherwise look at the picture of the storey: a clearer drawing, or a line for its walls", 4, f"on {a}, not on {b}")
        if r["core"] is not None and r["core"] < .6:
            A.put("core", r["b"], f"only {100 * r['core']:.0f} % of the thick walls of {r['a']} and {r['b']} stand over each other: is one of them read wrongly?", None, "the thick walls of storeys that follow each other do not stand over each other ({on}): is one of them read wrongly?", "as in the pictures", .4, "look at the picture of both storeys; " + j({"level": r["b"], "op": "shift", "by": [0.0, 0.0], "turn": 0}), 4, f"{100 * r['core']:.0f} % over {r['a']}")
        # a part of the floor that is on one storey only
        P, Q = plans[r["a"]], plans[r["b"]]
        full = lambda P: Polygon(P["outline"]).buffer(0)
        air = lambda P: unary_union([Polygon(q["poly"]).buffer(.35) for q in P["rooms"] if q["kind"] in OPEN or q["kind"].startswith("balcony") or q.get("open_air")] or [Polygon()])
        for lack, A_, B_, S in ((r["b"], P, Q, r["a"]), (r["a"], Q, P, r["b"])):
            if ("part", lack) in told or roles.get(S) == "basement" and roles.get(lack) != "basement":      # a car park goes on below the yard
                continue
            for g in getattr(full(A_).difference(full(B_).union(air(B_))).buffer(-.6), "geoms", None) or [full(A_).difference(full(B_).union(air(B_))).buffer(-.6)]:
                g = g.buffer(.6)
                if g.area > 6:
                    at = g.representative_point().coords[0]
                    A.put(f"part {S}|{lack}", lack, f"{g.area:.0f} m2 of {S} are not on {lack}: is the storey smaller there, or was a part of it not found?", at, "{n} parts of " + S + " are not on " + lack + ": is the storey smaller there, or were they not found?", "it is smaller", .4,
                          "nothing if the picture is right; otherwise the wall that is missing: " + j({"level": lack, "op": "wall", "a": ["x", "y"], "b": ["x", "y"], "t": .2, "kind": "ext_solid"}), 3 + min(5, g.area / 20), f"{g.area:.0f} m2")


def unsettled(A, B, rec, plans, heights, roles):
    """what somebody typed into building.json without being sure: only what the drawings do not settle, in three questions at most"""
    read = {l.get("id") for l in (heights or {}).get("levels") or [] if l.get("h")} | {l.get("id") for l in B.get("levels") or [] if l.get("h")}
    known = lambda role: all(lv in read for lv, r in roles.items() if r == role)
    settled = {"place.bearing": rec.get("north"), "storeys.count": True, "style.facade.main": True, "style.ground": "ground" in roles.values()}
    G = {"heights": [], "place": [], "look": []}
    for k in B.get("assumed") or []:
        if settled.get(k) or k.startswith("storeys.") and known(k.split(".")[1]):
            continue
        v = B
        for x in k.split("."):
            v = v.get(x) if isinstance(v, dict) else next((q for q in v if isinstance(q, dict) and q.get("id") == x), None) if isinstance(v, list) else None
        G["heights" if k.split(".")[0] in ("storeys", "slab", "ceiling", "levels") else "place" if k.split(".")[0] in ("place", "site") else "look"].append((k, v))
    say = lambda v: ", ".join(map(str, v)) if isinstance(v, list) else json.dumps(v, ensure_ascii=False) if isinstance(v, dict) else f"{v:g}" if isinstance(v, (int, float)) and not isinstance(v, bool) else str(v)
    for g, text, w in (("heights", "heights that no drawing says", 2.5), ("place", "the plot", 2.0), ("look", "how the building looks", 1.4)):
        if G[g]:
            A.put(f"assumed {g}", None, f"{text}: is this right? " + "; ".join(f"{k} {say(v)}" for k, v in G[g]), None, None, dict(G[g]), .5, 'building.json: write the right values there and take ' + ", ".join(f'"{k}"' for k, _ in G[g]) + ' off "assumed"', w)
