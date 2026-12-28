"""ask - the open questions (PIPELINE.md 3.7). Few, each one for a person with the sheet in hand, the same question on several places only once;
what nobody can answer or what changes nothing goes into the list of doubts, the last table of the report."""
import hashlib
import json
import math
import re

import numpy as np
from shapely.geometry import Point, Polygon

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
        A.put(f"sheet {k}", q.get("level"), f"{q.get('sheet') or ''}: {q['what']}".strip(": "), None, q["what"] + " ({n} sheets)", q.get("assumed"), q.get("sure", .5), q.get("answer") or 'building.json, "sheets": the line of this sheet with "level", "applies_to", "scale" or "kind"', w, q.get("sheet"))
    for q in rec["asks"] + [dict(q, level=lv) for lv, f in rec["floors"].items() for q in f["asks"]]:
        A.put(q.get("key") or f"{q.get('level')} {q['what']}", q.get("level"), q["what"], q.get("at"), q.get("many"), q.get("assumed"), q.get("sure", .5), q.get("answer", ""), q.get("weight", 1), q.get("short"))
    for lv, a in rec["align"].items():
        if lv in plans and a.get("n") is not None and (a["score"] < .35 or (a["error"] or 0) > .03 or a["n"] < 6):
            A.put(f"align {lv}", lv, f"does {lv} lie right over {a['ref']}? Their cores look alike by {100 * a['score']:.0f} %, {a['n']} wall faces lie {1000 * (a['error'] or 0):.0f} mm apart", None, None, "as in the picture of the storeys over each other", .3, j({"level": lv, "op": "shift", "by": [0.0, 0.0], "turn": 0}), 8)
    steps(A, plans, stack, roles)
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
              'a cleaner drawing in input/ (best the PDF or DXF of the drawing program), or building.json, "sheets": "kind", "level", "scale" of this sheet; if the picture in the report is right all the same: corrections.json ' + j({"level": lv, "op": "accept"}), 20, stop=True)
    return bool(why)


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
    asked = set()
    for r in P["rooms"]:
        if r.get("area_printed") and bad_fit(r) and r["kind"] not in ("roof",):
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
    n = sum("sill" not in w for f in P["facade"] if f["kind"] == "punched" for w in f["windows"])
    if n:
        A.put("sills", lv, f"how high do the windows of {lv} stand? {n} have no size beside them", None, "how high do the windows stand? On {on} some have no size beside them", "sill and head as in building.json, style.facade.window", .4, 'building.json: "style": {"facade": {"window": {"sill": .9, "head": 2.7}}}', 1.6, f"{n} windows")
    for d in D:
        if d.get("sure", 1) < .6:
            A.doubt(lv, "door", f"{d['id']}, {d['w']:.2f} m", d["c"], d["sure"])
    for w in P["walls"]:
        if w.get("sure", 1) < .6 and not w.get("cubicle"):
            A.doubt(lv, "wall", f"{w['id']}, {math.dist(w['a'], w['b']):.1f} m, {100 * w['t']:.0f} cm", np.mean([w["a"], w["b"]], 0), w["sure"])


def steps(A, plans, stack, roles):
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
        for lv in none:
            A.put("no stairs", lv, f"no stairs were found on {lv}: where are they?", None, "no stairs were found on {on}: where are they?", "none", .3, 'a clearer drawing of the storey in input/, or building.json "sheets" if this is not a floor plan', 5)
    for r in stack:                                               # one that stops halfway, not one that ends below the roof
        if roles.get(r["b"]) == "roof":
            continue
        for k, name in (("lifts", "lift"), ("stairs", "stair")):
            if not r[k]["n"][1]:
                continue                                          # none at all up there: asked above
            for p in r[k]["alone"]:
                if k == "stairs" and any(Polygon(t["poly"]).buffer(.3).contains(Point(p)) for t in plans[r["b"]]["stairs"]):
                    continue                                      # the same stair, drawn with other flights
                A.put(f"ends {k}", r["b"], f"a {name} of {r['a']} is not on {r['b']}: does it end there?", p, "{n} " + name + "s are missing on the storey above ({on}): do they end there?", "it ends there", .5, "nothing if it ends; otherwise look at the picture of the storey: a clearer drawing, or a line for its walls", 2)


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
