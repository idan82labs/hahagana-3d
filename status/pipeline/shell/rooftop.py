"""The roof as a plan: which storey it is, its parapets, the head houses above stairs and lifts. If the drawings have no roof plan, one is made here by rule (and says so).

A roof plan is a status-plan like all others: walls `parapet` (glass: true = balustrade of a terrace, screen: true = screen of the plant area), `ext_solid` with h = walls of the head houses,
rooms terrace | utility with open_air | stairs, lobby, utility, shaft inside the head houses, structures (tech, tank, pv, walkway …)."""
import json, math
import numpy as np
from shapely.affinity import rotate
from shapely.geometry import LineString, MultiPoint, MultiPolygon, Point, Polygon, box
from shapely.ops import unary_union
from plans import *  # noqa: F401,F403
from plans import pt

mit = lambda g, d: g.buffer(d, join_style=2, mitre_limit=4)
def polys(g, least=1e-3): return [q for q in (g.geoms if hasattr(g, "geoms") else [g]) if q.geom_type == "Polygon" and q.area > least]
def ring(g): g = max(g.geoms, key=lambda q: q.area) if hasattr(g, "geoms") else g; r = [tuple(map(float, q)) for q in list(g.exterior.coords)[:-1]]; a = sum(p[0] * q[1] - q[0] * p[1] for p, q in zip(r, r[1:] + r[:1])); return r if a > 0 else r[::-1]
def poly(r): return Polygon(r["poly"], r.get("holes") or []).buffer(0)
def solid(w): return pt.wall_poly(w)


def tops():
    """(top storey with rooms, roof level or None)"""
    L = [l for l in levels() if l["role"] != "roof"]; return L[-1], next((l for l in levels() if l["role"] == "roof"), None)


def roof():
    """→ (plan, level entry, floor level of the roof). A building without a roof storey in its list gets the plan by rule all the same: parapet and head houses belong to every building"""
    top, l = tops(); z = float(l["ffl"]); f = ROOT / f"data/plan/{l['plan']}.json"
    if f.exists():
        P = load_level(l["plan"]); P.setdefault("assumed", [])
        try:
            H = houses(P, height(l)); [poly(r) for r in P["rooms"]]; come_up(P, load_level(top["plan"]), H)
            if P["walls"] or P["rooms"] or P.get("structures"): return P, l, z            # an outline alone is no roof plan
        except Exception as e: l["odd"] = f"the drawn roof plan cannot be used, {e.__class__.__name__}: {e}"
    P = invent(top)
    if l.get("odd"): P["assumed"].append(l["odd"])
    if l.get("missing"): P["assumed"].append(f"levels.json has no roof with a plan of its own: the page needs an entry {{\"id\": \"{l['id']}\", \"role\": \"roof\", \"plan\": \"{l['plan']}\", \"facade\": \"roof\", \"ffl\": {z}}}")
    return P, l, z


def height(l): return float(l.get("h") or 2.9)


def open_air(r): return bool(r.get("open_air")) or r["kind"] == "terrace" or r["kind"].startswith("balcony")


def houses(P, h):
    """head houses of the roof as small plans of their own (outline, inner, runs with doors, rooms), heights h unless the walls say otherwise"""
    W = [w for w in P["walls"] if w["kind"] == "ext_solid"]; R = [r for r in P["rooms"] if not open_air(r) and r["kind"] not in ("office",)]
    if not W: return []
    S = unary_union([solid(w) for w in P["walls"] if w["kind"] != "parapet"]); own = unary_union([*[poly(r) for r in R], *[Polygon(e["shaft"]).buffer(0) for e in P["elevators"] if e.get("shaft")]]); G = mit(mit(unary_union([S, own]), .13), -.13); own = mit(mit(own, .16), -.16); out = []
    for i, g in enumerate(polys(G.buffer(0), 1.0)):
        g = Polygon(g.exterior).simplify(.004); inner = max(polys(own.intersection(mit(g, -.1))) or [mit(g, -.2)], key=lambda q: q.area).simplify(.004); o = ring(g); f = []
        for k, (a, b) in enumerate(zip(o, o[1:] + o[:1])):
            e = LineString([a, b]); D = []; t = np.subtract(b, a) / max(1e-9, math.dist(a, b)); n = np.array([-t[1], t[0]])
            for d in P["doors"]:
                w = next((w for w in W if w["id"] == d.get("wall")), None); c = np.array(d["c"], float); off = float((c - a) @ n); s = float((c - a) @ t)
                if e.length > .5 and -.1 < off < .5 and .3 < s < e.length - .3 and (w or d.get("wall") is None): D.append({**d, "s0": s - d["w"] / 2, "s1": s + d["w"] / 2})
            f.append({"id": f"h{i}-{k}", "kind": "punched", "a": list(a), "b": list(b), "stations": [], "windows": [], "doors": D, "depth": .2, "profile": {}})
        wh = [w["h"] for w in W if w.get("h") and solid(w).intersects(g)]; out.append({"outline": o, "inner": ring(inner), "facade": f, "walls": [w for w in P["walls"] if solid(w).intersects(mit(g, -.02))], "rooms": [r for r in P["rooms"] if not open_air(r) and mit(g, .02).contains(poly(r))], "doors": [], "solids": [], "h": max(wh) if wh else h, "poly": g})
    return out


# ------------------------------------------------------------------ a roof plan by rule
def biggest(free, step=.5, least=2.0, ratio=(1, 9), turn=0.0):
    """largest upright rectangle inside a shape, on a raster (coordinates turned by -turn)"""
    g = rotate(free, -turn, origin=(0, 0), use_radians=True); x0, y0, x1, y1 = g.bounds; nx, ny = max(1, int((x1 - x0) / step)), max(1, int((y1 - y0) / step)); from shapely.prepared import prep
    p = prep(g); ok = np.array([[p.contains(box(x0 + i * step, y0 + j * step, x0 + (i + 1) * step, y0 + (j + 1) * step)) for i in range(nx)] for j in range(ny)]); H = np.zeros(nx, int); best = (0, None)
    for j in range(ny):
        H = np.where(ok[j], H + 1, 0); st = []
        for i in range(nx + 1):
            h = H[i] if i < nx else 0
            while st and H[st[-1]] >= h:
                k = H[st.pop()]; w = i - (st[-1] + 1 if st else 0); a, b = w * step, k * step
                if min(a, b) >= least and a * b > best[0]: best = (a * b, (x0 + (i - w) * step, y0 + (j + 1 - k) * step, x0 + i * step, y0 + (j + 1) * step))
            st.append(i)
    return best[1]


def come_up(P, T, H):
    """stairs of the top storey `T` with a house above them on the drawn roof `P`, which does not show them: they come up all the same"""
    house, have = unary_union([h["poly"] for h in H] or [Polygon()]), unary_union([Polygon(q["poly"]) for q in P["stairs"] if q.get("poly")] or [Polygon()])
    for q in T["stairs"]:
        g = Polygon(q["poly"]).buffer(0)
        if q.get("flights") and house.intersection(g).area > .8 * g.area and have.intersection(g).area < .3 * g.area:
            P["stairs"] = [*P["stairs"], q]; P["slab"] = {**(P.get("slab") or {"outer": P["outline"]}), "holes": [*((P.get("slab") or {}).get("holes") or []), *arrivals({**T, "stairs": [q]})]}; P["assumed"].append(f"stairs {q.get('id')}: not on the drawing of the roof, they come up as on the storey below")


def arrivals(T):
    """the openings in the roof through which the stairs of the top storey come up: as in the floor of that storey, else around their steps and half landings"""
    out = []
    for q in T["stairs"]:
        if not q.get("flights"): continue
        have = [h for h in (T.get("slab") or {}).get("holes") or [] if Polygon(q["poly"]).buffer(.1).contains(Polygon(h).centroid)]
        out += have or [ring(MultiPoint([p for f in q["flights"] for t in f["treads"] for p in t] + list(q.get("landing") or [])).minimum_rotated_rectangle)]
    return out


def invent(top):
    """roof plan by rule: parapet all around, head houses over stairs and lifts, plant area behind a screen, solar panels, terrace if building.json wants one"""
    T = load_level(top["plan"]); s = style(); o = Polygon(T["outline"]); t, hp, hh, w = .2, 1.1, 2.9, .2; A = ["roof plan: drawn by rule, none in the drawings", f"parapet {hp} m"]; r = ring(o)
    P = {"schema": "status-plan/1", "level": "roof", "outline": T["outline"], "inner": ring(mit(o, -t)), "slab": {"outer": T["outline"], "holes": arrivals(T)}, "walls": [], "solids": [], "doors": [], "facade": [], "stairs": [q for q in T["stairs"] if q.get("flights")], "elevators": [], "rooms": [], "fixtures": [], "symbols": [], "structures": [], "assumed": A, "head": hh}
    base = np.subtract(*reversed(max(zip(r, r[1:] + r[:1]), key=lambda e: math.dist(*e)))); turn = math.atan2(base[1], base[0]) % (math.pi / 2)
    for i, (a, b) in enumerate(zip(r, r[1:] + r[:1])): u = np.subtract(b, a) / math.dist(a, b); n = np.array([-u[1], u[0]]) * t / 2; P["walls"].append({"id": f"parapet-{i + 1}", "kind": "parapet", "a": list(map(float, a + n)), "b": list(map(float, b + n)), "t": t, "h": hp})
    core = [Polygon(q["poly"]) for q in T["stairs"] if q.get("poly")] or [poly(q) for q in T["rooms"] if q["kind"] == "stairs"]; lift = [Polygon(e["shaft"]) for e in T["elevators"] if e.get("shaft")]; G = mit(mit(unary_union([mit(q, w) for q in core + lift]), .6), -.6).intersection(o) if core or lift else Polygon(); taken = []; stand = unary_union(core).difference(unary_union([Polygon(q) for q in P["slab"]["holes"]])) if core else Polygon()
    for i, g in enumerate(polys(G, 2)):
        q = Polygon(g.exterior).simplify(.01); c = ring(q); taken.append(q); inn = mit(q, -w); free = mit(o, -t).difference(q); P["doors"] += []; best = None
        for k, (a, b) in enumerate(zip(c, c[1:] + c[:1])):
            u = np.subtract(b, a) / math.dist(a, b); n = np.array([-u[1], u[0]]) * w / 2; id = f"head-{i + 1}-{k + 1}"; P["walls"].append({"id": id, "kind": "ext_solid", "a": list(map(float, a + n)), "b": list(map(float, b + n)), "t": w, "h": hh})
            way = LineString([a + n * 5, b + n * 5]).intersection(mit(stand, -.05))      # half a metre inside: where the floor goes on to this wall, not above the steps
            for e in (e for e in getattr(way, "geoms", [way]) if e.geom_type == "LineString" and e.length > 1.3):
                m = np.array(e.interpolate(.5, normalized=True).coords[0]) - n * 5; room = LineString([m, m - n / (w / 2) * 3]).intersection(free).length; best = max(best or (0,), (room, id, tuple(m + n), tuple(u), tuple(-n / (w / 2))))
        if best and best[0] > 1:
            _, id, c0, u, out_ = best; h0 = np.array(c0) - np.array(u) * .51 + np.array(out_) * .1; P["doors"].append({"id": f"door-{i + 1}", "kind": "single", "wall": id, "c": list(map(float, c0)), "w": 1.1, "h": 2.12, "hinge": list(map(float, h0)), "open_to": list(map(float, h0 + np.array(out_) * 1.02))})
        P["rooms"].append({"id": f"head-{i + 1}", "kind": "stairs", "poly": ring(inn), "name_en": "Stairs", "name_he": "מדרגות"})
    free = mit(o, -t - .9).difference(unary_union([mit(q, 1.1) for q in taken]) if taken else Polygon()); cs, sn = math.cos(turn), math.sin(turn); at = lambda x, y: [float(x * cs - y * sn), float(x * sn + y * cs)]; quad = lambda b: [at(b[0], b[1]), at(b[2], b[1]), at(b[2], b[3]), at(b[0], b[3])]
    if s["terrace"]:
        b = biggest(free, .5, 4, turn=turn)
        if b:
            x0, y0, x1, y1 = b; k = min(1, 70 / ((x1 - x0) * (y1 - y0))); b = (x0, y0, x0 + (x1 - x0) * k, y1) if x1 - x0 > y1 - y0 else (x0, y0, x1, y0 + (y1 - y0) * k); q = quad(b); P["rooms"].append({"id": "roof-terrace", "kind": "terrace", "poly": q, "name_en": "Roof terrace", "name_he": "מרפסת גג"})
            P["walls"] += [{"id": f"rail-{i + 1}", "kind": "parapet", "a": a, "b": c, "t": .05, "h": 1.1, "glass": True} for i, (a, c) in enumerate(zip(q, q[1:] + q[:1]))]; free = free.difference(mit(Polygon(q), .8)); A.append("terrace on the roof: place and size by rule")
    area = o.area
    if s["plant"]:
        b = biggest(free, .5, 3.5, turn=turn)
        if b:
            x0, y0, x1, y1 = b; want = max(24.0, min(90.0, .07 * area)); d = min(5.0, x1 - x0, y1 - y0); l = min(max(x1 - x0, y1 - y0), max(d, want / d)); lie = x1 - x0 >= y1 - y0; b = (x1 - l, y1 - d, x1, y1) if lie else (x1 - d, y1 - l, x1, y1); q = quad(b)
            P["rooms"].append({"id": "roof-plant", "kind": "utility", "open_air": True, "poly": q, "name_en": "Plant area", "name_he": "אזור מערכות"}); P["walls"] += [{"id": f"screen-{i + 1}", "kind": "parapet", "a": a, "b": c, "t": .1, "h": 2.0, "screen": True} for i, (a, c) in enumerate(zip(q, q[1:] + q[:1]))]
            free = free.difference(mit(Polygon(q), .9)); A.append("plant area on the roof: place and size by rule")
            n = max(2, min(8, round(area / 260))); L = l - 1.6; put = (lambda u, v, a, e: quad((b[0] + .8 + u, b[1] + v, b[0] + .8 + u + a, b[1] + v + e))) if lie else (lambda u, v, a, e: quad((b[0] + v, b[1] + .8 + u, b[0] + v + e, b[1] + .8 + u + a)))
            m = int(min(n, L // 1.65)); P["structures"] += [{"id": f"vrf-{i + 1}", "kind": "tech", "poly": put(i * 1.65 + .1, d - 1.5, 1.3, .8), "z0": .1, "z1": 1.8} for i in range(m)]; a = min(4.2, L * .62); P["structures"].append({"id": "ahu", "kind": "tech", "poly": put(.1, .8, a, 1.5), "z0": .1, "z1": 1.9})
            if L - a > 2.4: c = put(a + .5, .75, 1.8, 1.8); P["structures"].append({"id": "tank", "kind": "tank", "c": list(map(float, np.mean(c, 0))), "r": .85, "z0": .1, "z1": 1.95})
    if s["pv"]:
        for i in range(2):
            b = biggest(free, .5, 3, turn=turn)
            if not b: break
            P["structures"] += solar(b, turn, quad, i); free = free.difference(mit(Polygon(quad(b)), .6))
        A.append("solar panels: rows by rule")
    P["rooms"].append({"id": "roof-gravel", "kind": "utility", "open_air": True, "poly": P["inner"], "holes": [], "name_en": "Roof", "name_he": "גג", "rest": True}); return P


def compass(word="S"):
    """plan direction (radians, counter-clockwise from +x) of a compass word, from the bearing of the plan's +x axis"""
    x = float((read("data/frames.json", {}).get("building_frame") or {}).get("x_bearing_deg", (building().get("place") or {}).get("bearing", 90.0))); return math.radians(x - {"N": 0, "NE": 45, "E": 90, "SE": 135, "S": 180, "SW": 225, "W": 270, "NW": 315}.get(word, 180))


def solar(b, turn, quad, i, rows=6):
    """rows of modules in a rectangle, long side across the direction of the sun at noon"""
    x0, y0, x1, y1 = b; up = abs(math.sin(compass("S") - turn)) > .7; w, d = (x1 - x0, y1 - y0) if up else (y1 - y0, x1 - x0); pitch = 2.3; n = min(rows, int((d - .3) // pitch)); m = min(8, int(w // 1.16)); out = []
    for k in range(n):
        u0, v0 = (w - m * 1.16) / 2, (d - n * pitch) / 2 + k * pitch + .6; r = (x0 + u0, y0 + v0, x0 + u0 + m * 1.16, y0 + v0 + 1.1) if up else (x0 + v0, y0 + u0, x0 + v0 + 1.1, y0 + u0 + m * 1.16); out.append({"id": f"pv-{i + 1}-{k + 1}", "kind": "pv", "poly": quad(r), "modules": m, "tilt": 14, "faces": "S", "z0": .2, "z1": .48})
    return out


def add():
    """no drawing shows the roof: it becomes a storey of data/levels.json like any other, with its plan by rule in data/plan, so that the baker, the viewer and everybody else find it; also a roof that building.json names and no sheet shows → its id, None if there is a drawn one"""
    f = ROOT / "data/levels.json"; J = json.loads(f.read_text()); L = J["levels"]; l = next((l for l in L if l["role"] == "roof"), None); t = [q for q in L if q is not l][-1]; p = l and ROOT / f"data/plan/{l['plan']}.json"
    if l and p.exists() and l["plan"] not in {q["plan"] for q in L if q is not l} and (json.loads(p.read_text()).get("source") or {}).get("kind") != "rule": return None
    if not l: l = {"id": f"L{max([int(q['id'][1:]) for q in L if q['id'][0] == 'L' and q['id'][1:].isdigit()] or [0]) + 1:02d}", "ffl": round(t["ffl"] + t["h"], 3), "h": 2.9, "role": "roof", "plan": "", "facade": "roof", "name_he": "גג", "name_en": "Roof"}; L.append(l)
    id = l["plan"] = l["id"]; P = invent(t); P.update(level=id, applies_to=[id], source={"kind": "rule"}, symbols=[], dims=[]); (ROOT / f"data/plan/{id}.json").write_text(json.dumps(P, ensure_ascii=False, separators=(",", ":"), default=float) + "\n")
    f.write_text(json.dumps({k: v for k, v in J.items() if k != "levels"}, ensure_ascii=False)[:-1] + ', "levels": [\n' + ",\n".join("  " + json.dumps(l, ensure_ascii=False) for l in L) + "\n]}\n"); return id


if __name__ == "__main__": print(json.dumps({"roof": add()}))      # the stage `plan` calls it last
