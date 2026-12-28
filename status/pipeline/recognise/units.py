"""units - `data/offices.json` and `data/levels.json` from the finished plans (CONTRACT.md 3.2, PIPELINE.md 3.5)."""
import math
import re
import sys
from pathlib import Path

from shapely.geometry import LineString, Point, Polygon
from shapely.ops import unary_union

ROLE = {"ground": ("קומת קרקע", "Ground floor"), "roof": ("גג", "Roof")}
GUESS = {"ground": 4.5, "office": 3.6, "roof": 3.0, "basement": 3.2}


def order(i):
    m = re.fullmatch(r"([A-Za-z]+)(-?\d+)", i)
    if not m:
        return (0, 0, i)
    return (0, (-1 if m.group(1).upper().startswith("B") else 1) * int(m.group(2)), i)


def levels(building, heights, plans, sheets):
    """plans {plan id: applies_to}. -> (levels.json, questions)"""
    given = {l["id"]: l for l in building.get("levels") or [] if l.get("id")}
    read = {l.get("id") or l.get("level"): l for l in (heights or {}).get("levels") or []}
    st = building.get("storeys") or {}
    has = {i: p for p, A in plans.items() for i in A}
    ids = sorted(set(given) | set(has), key=order)
    by = {}
    for s in sheets:
        for i in s.get("applies_to") or [s.get("level")]:
            by.setdefault(i, s.get("role"))
    ask, out, z, no_h = [], [], None, []
    drawn = [i for i in ids if i in has]
    for n, i in enumerate(ids):
        num = order(i)[1]
        role = (given.get(i) or {}).get("role") or by.get(i) or ("basement" if num < 0 else "ground" if num == 0 else "office")
        role = role if role in ("ground", "office", "roof", "basement") else "office"
        h = (given.get(i) or {}).get("h") or (read.get(i) or {}).get("h") or None
        sure = (given.get(i) or {}).get("h") is not None and 1.0 or (read.get(i) or {}).get("sure", .9) if h else 0
        if not h:
            h = st.get(role) or GUESS[role]
            no_h.append((i, role, h))
        plan = has.get(i)
        if plan is None and drawn and role != "roof":          # not drawn: like the nearest storey of its kind; a roof gets one by rule (shell/rooftop.py)
            plan = min(drawn, key=lambda j: abs(order(j)[1] - num))
            ask.append(dict(level=i, what=f"no drawing of {i}", assumed=f"like {plan}", sure=.3, weight=5, answer=f'building.json, sheets: "applies_to" of the sheet that also shows {i}'))
        he, en = ROLE.get(role) or ((f"מרתף {-num}", f"Basement {-num}") if role == "basement" and sum(order(j)[1] < 0 for j in ids) > 1 else ("מרתף", "Basement") if role == "basement" else (f"קומה {num}", f"Floor {num}"))
        out.append(dict(id=i, h=float(h), role=role, plan=plan or i, facade=role if role in ("ground", "roof", "basement") else "typ", name_he=(given.get(i) or {}).get("name_he") or he, name_en=(given.get(i) or {}).get("name_en") or en))
    line = 'building.json: "levels": [' + ", ".join(f'{{"id": "{i}", "role": "{role}", "h": {h}}}' for i, role, h in no_h) + "]"
    for i, role, h in no_h:                                    # one question for all of them
        ask.append(dict(key="heights", level=i, what=f"height of storey {i} ({role}) is not known", many="the heights of {n} storeys are not known ({on})", short=f"{role}: {h} m assumed",
                        assumed=", ".join(f"{i} {h}" for i, _, h in no_h), sure=.4, weight=3 if any(r != "roof" for _, r, _ in no_h) else 1, answer=line))
    base = next((k for k, l in enumerate(out) if l["role"] == "ground"), next((k for k, l in enumerate(out) if order(l["id"])[1] >= 0), 0))
    z = 0.0
    if out and out[base]["role"] != "ground" and order(out[base]["id"])[1] > 0:
        z = float(st.get("ground") or GUESS["ground"]) * 1.0
        ask.append(dict(level=None, what=f"no ground floor among the drawings; the lowest storey is {out[base]['id']}", assumed=f"floor level {z} m", sure=.3, weight=6, answer='a sheet of the ground floor in input/, or building.json "levels"'))
    for k in range(base, len(out)):
        out[k]["ffl"] = round(z, 3)
        z += out[k]["h"]
    z = out[base]["ffl"] if out else 0
    for k in range(base - 1, -1, -1):
        z -= out[k]["h"]
        out[k]["ffl"] = round(z, 3)
    off = [l["h"] for l in out if l["role"] == "office"]
    d = {"_doc": "Heights in metres above the finished ground floor. Written by pipeline/recognise.", "slab": building.get("slab") or .35, "ceiling": building.get("ceiling") or 2.8,
         "storey": max(set(off), key=off.count) if off else GUESS["office"], "levels": [{k: l[k] for k in ("id", "ffl", "h", "role", "plan", "facade", "name_he", "name_en")} for l in out]}
    return d, ask


def fronts(L, plans):
    """names of the façades (`facade` of the storeys that let offices), by what the plans show: storeys with the same outer line, height, windows, glass, doors and balconies share one; the largest group is
    `typ`, every other one is called after its lowest storey. A storey that stands back has a front of its own, because the terrace on the roof of the one below belongs to it. -> [(storey, m2 that lie open below it, is a terrace drawn there)]"""
    U = [l for l in L["levels"] if l["role"] not in ("roof", "basement")]
    Q = lambda p: Polygon(p).buffer(0)
    wide = lambda g, t=.15: g.buffer(-t, join_style=2).buffer(t, join_style=2).area      # without strips narrower than twice t: the noise of the drawings

    def look(l):
        P, W, D, G = plans[l["plan"]], [], [], []
        for f in P["facade"]:
            a, b = f["a"], f["b"]
            n = math.dist(a, b) or 1
            at = lambda s: (a[0] + (b[0] - a[0]) * s / n, a[1] + (b[1] - a[1]) * s / n)
            W += [(*at((w["s0"] + w["s1"]) / 2), w["s1"] - w["s0"], w.get("sill") or 0, w.get("head") or 0) for w in f.get("windows") or []]
            D += [(*d["c"], d["w"], 0, 0) for d in f.get("doors") or []]
            G += [LineString([a, b])] * (f["kind"] in ("curtain", "recessed") and n > .5)
        B = [Q(r["poly"]) for r in P["rooms"] if r["kind"].startswith(("balcony", "terrace"))]
        return dict(o=Q(P["outline"]), B=B, b=unary_union(B), W=W, D=D, G=unary_union(G), h=l["h"])
    pairs = lambda A, B: len(A) == len(B) and all(any(math.dist(p[:2], q[:2]) < .3 and abs(p[2] - q[2]) < .25 and abs(p[3] - q[3]) + abs(p[4] - q[4]) < .2 for q in B) for p in A)
    alike = lambda a, b: (abs(a["h"] - b["h"]) < .06 and wide(a["o"].symmetric_difference(b["o"])) < .3 and wide(a["b"].symmetric_difference(b["b"])) < .3 and pairs(a["W"], b["W"]) and pairs(a["D"], b["D"])
                          and all(p["G"].difference(q["G"].buffer(.4)).length < 1 for p, q in ((a, b), (b, a))))
    groups, open_ = [], []
    for low, l in zip([None, *U], U):
        if l["role"] != "office" or l["plan"] not in plans:
            continue
        v = look(l)
        free = 0
        if low and low["plan"] in plans:
            roof = Q(plans[low["plan"]]["outline"])
            lies = [q for q in v["B"] if q.intersection(roof).area > .7 * q.area]      # a drawn terrace stands on the roof below, a balcony hangs in the air (shell/facade.py lying())
            gap = roof.difference(v["o"]).difference(unary_union([q for q in v["B"] if q not in lies]).buffer(.02))
            free = wide(gap)
            if free > 1:
                open_.append((l["id"], round(free, 1), unary_union(lies).intersection(gap).area > .5 * free))
        g = None if free > 1 else next((g for g in groups if g[1] and alike(g[1], v)), None)
        g[0].append(l) if g else groups.append(([l], None if free > 1 else v))
    if groups:
        most = max(groups, key=lambda g: len(g[0]))[0]
        for g, _ in groups:
            for l in g:
                l["facade"] = "typ" if g is most else g[0]["id"]
    return open_


def _views():
    """view spots are found by the script that made those of STATUS"""
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "plan"))
    import offices
    return offices.views


def widest(runs, poly, most=4):
    """the fronts of the (at most four) sides on which a room has the most glass: more view spots than that nobody needs"""
    n = {}
    for r in runs:
        if r.get("a") and r.get("b"):
            n[r["side"]] = n.get(r["side"], 0) + LineString([r["a"], r["b"]]).buffer(.6).intersection(poly).area
    keep = sorted(n, key=lambda k: -n[k])[:most]
    return [r for r in runs if r["side"] in keep]


def offices(levels_, plans):
    views, out, printed = _views(), [], set()
    for lv in levels_["levels"]:
        P = plans.get(lv["plan"])
        if P is None or lv["role"] in ("roof", "basement"):
            continue
        L = lv["id"]
        outline = Polygon(P["outline"]).buffer(0)
        rooms = sorted((r for r in P["rooms"] if r["kind"] == "office" and re.search(r"-\d+[A-Za-z]?$", r["id"])), key=lambda r: r["id"])
        for r in rooms:
            poly = Polygon(r["poly"], r.get("holes")).buffer(0)
            oid = r["id"].replace(lv["plan"], L, 1)
            v, sides = views(oid, poly, dict(P, facade=widest(P["facade"], poly)), {}, outline)
            ds = [d for d in P["doors"] if d.get("office") == r["id"] and d.get("c")]
            m = poly.centroid if poly.contains(poly.centroid) else poly.representative_point()
            entry = [round(m.x, 3), round(m.y, 3)]
            if ds:
                c = Point(ds[0]["c"])
                ring = [Point(c.x + math.cos(t * math.pi / 8) * .9, c.y + math.sin(t * math.pi / 8) * .9) for t in range(16)]
                ring = [p for p in ring if poly.contains(p)]
                if ring:
                    p = max(ring, key=poly.exterior.distance)
                    entry = [round(p.x, 3), round(p.y, 3)]
            o = dict(index=len(out) + 1, id=oid, level=L, no=str(r.get("no") or int(re.search(r"(\d+)", r["id"].split("-")[-1]).group(1))), area=r.get("area_printed") or round(r.get("area_gross") or r["area_poly"]),
                     poly=r["poly"], centroid=[round(m.x, 3), round(m.y, 3)], entry=entry, doors=[d["id"] for d in ds], facades=sides, views=v, layout_default="plan" if (P.get("drawn") or {}).get(r["id"]) else "open")
            if r.get("holes"):
                o["holes"] = r["holes"]
            if not r.get("area_printed"):
                o["area_source"] = "measured"
            if lv["plan"] != L:
                o["like"] = r["id"]
            bal = [b for b in P["rooms"] if b["kind"] == "balcony_assigned" and b.get("office") == r["id"]]
            if bal:
                o["balcony"] = dict(room=bal[0]["id"], area=bal[0].get("area_printed") or round(bal[0]["area_poly"]))
            out.append(o)
            if r.get("no"):
                printed.add(oid)
    return numbered(out, printed)


def numbered(offices_, printed):
    """an office without a number in the drawing gets the next one in the style of its storey: after 001, 002, 003 comes 004 and not 4. printed: ids of those whose number stands there"""
    for L in dict.fromkeys(o["level"] for o in offices_):
        O = [o for o in offices_ if o["level"] == L]
        K = [re.fullmatch(r"(.*?)(\d+)", o["no"]) for o in O if o["id"] in printed]
        if not K or not all(K) or len({m[1] for m in K}) > 1:                       # no style to follow
            continue
        wide = max(len(m[2]) for m in K) if any(m[2][0] == "0" for m in K) else 1
        n = max(int(m[2]) for m in K)
        for o in O:
            if o["id"] not in printed:
                n += 1
                o["no"] = f"{K[0][1]}{n:0{wide}d}"
    return offices_
