"""Walls and floors that are not there or black: a look around from every room (`rt-bake seen`), before the light is computed (step light:seen of light.py: holes, looks outside where no window is, and what lies buried in something else)
and once more with the finished maps (light:look: whatever stayed dark). No other check sees them: the models are complete files, the light is bright on average, and the test visits stand in few places.
eyes() says from where: every 1.5 m in each room of the plan, away from walls and columns, eyes 1.5 m above the floor. asks() makes open questions of what was found (work/seen/ask.json, work/light/ask.json)"""
import json, math
from shapely import contains_xy
from shapely.geometry import LineString, Point, Polygon
from shapely.ops import unary_union

STEP, AWAY = 1.5, .35
CUPBOARD = .35                                                                                  # half its depth; from there on a closet has a lamp (building/interior_fit.py lights())
SKIP = ("shaft", "elevator", "lift", "balcony", "void", "terrace", "roof")                      # nobody stands there
OUT = ("balcony", "terrace", "roof")
SHARE, AREA, MUCH = .01, .3, .02                                                                # worth a question: 1 % of the looks from a room and 0.3 m2; 2 % of all looks of a storey: something fundamental is wrong


def eyes(P, role="", done=False):
    """{"rooms": {room: [[x, y, 1 if it is open to the sky], …]}, "closed": outlines of what is closed all around} of a storey's plan, frame B
    done (light): without the plant areas of a roof, where the shade between the machines is dark beside a floor in the sun, and without cupboards one cannot step into and boxes on the roof without a door, as over the lifts, which have no lamp"""
    solid = unary_union([LineString([w["a"], w["b"]]).buffer(max(w.get("t") or .1, .05) / 2, cap_style=3) for w in P.get("walls", []) if math.dist(w["a"], w["b"]) > .01] + [Polygon(q["poly"]).buffer(0) for k in ("solids", "elevators", "structures") for q in P.get(k) or [] if len(q.get("poly") or []) > 2])
    E = {}
    for r in P.get("rooms", []):
        if len(r.get("poly") or []) < 3 or r["kind"].startswith(SKIP) or done and (r.get("open_air") or r["kind"] == "utility" and Polygon(r["poly"]).buffer(-CUPBOARD).is_empty): continue
        if done and role == "roof" and sealed(r, P, solid): continue
        sky = int(bool(r.get("open_air")))
        free = Polygon(r["poly"]).buffer(0).difference(solid.buffer(.02)); a = next((q for q in (free.buffer(-AWAY), free.buffer(-AWAY / 2)) if not q.is_empty), None)
        if a is None: continue
        x0, y0, x1, y1 = a.bounds; nx, ny = max(1, math.ceil((x1 - x0) / STEP)), max(1, math.ceil((y1 - y0) / STEP))
        at = [(x0 + (i + .5) * (x1 - x0) / nx, y0 + (j + .5) * (y1 - y0) / ny) for i in range(nx) for j in range(ny)]; at = [p for p in at if contains_xy(a, *p)] or [a.representative_point().coords[0]]
        E[r["id"]] = [[round(float(x), 3), round(float(y), 3), sky] for x, y in at]
    shut = [Polygon(P["outline"]).buffer(.05, join_style=2)] if role != "roof" else [Polygon(r["poly"]).buffer(.5, join_style=2) for r in P["rooms"] if len(r.get("poly") or []) > 2 and not r.get("open_air") and not r["kind"].startswith(OUT)]
    g = unary_union(shut) if shut else Polygon(); return {"rooms": E, "closed": [[[round(float(v), 3) for v in p[:2]] for p in list(q.exterior.coords)[:-1]] for q in getattr(g, "geoms", [g]) if not q.is_empty]}


def sealed(r, P, solid):
    """no door, no window and no gap in its walls: nobody ever looks into this room"""
    p = Polygon(r["poly"]).buffer(0); near = [Point(d["c"]) for d in P.get("doors", []) if d.get("c")] + [LineString([f["a"], f["b"]]) for f in P.get("facade", []) if f.get("windows") or f.get("kind") != "punched"]
    return not any(p.distance(q) < .5 for q in near) and p.boundary.difference(solid.buffer(.2)).length < .3


def asks(R, stage, kinds):
    """results of `rt-bake seen` -> open questions, largest first, the places of a room together"""
    out = []
    for r in R:
        rooms = {}
        for f in r["list"]:
            if f["what"] in kinds and f["share"] >= SHARE and f["area"] >= AREA: rooms.setdefault((f["room"], f["what"]), []).append(f)
        for (room, what), L in rooms.items():
            at = [[round(sum(f[k]) / 2, 2) for k in "xy"] for f in L]; m2 = sum(f["area"] for f in L); name = {f["material"] for f in L}
            out.append((sum(f["share"] for f in L), dict(id=f"{stage}-{r['level']}-{room}-{what}", level=r["level"], at=at[0], places=[dict(level=r["level"], at=q, what=f"{f['material']}, height {f['z'][0]:.1f} to {f['z'][1]:.1f} m") for q, f in zip(at, L)],
                what=f"{room}: the whole room is dark, by day or in the evening" if what == "unlit" else f"{room}: about {m2:.1f} m2 of wall, floor or ceiling " + ({"hole": "are missing, one looks through them", "open": "are missing, one looks outside there and it is no window", "black": "will be black"}.get(what, "got no light")) + f" ({', '.join(sorted(name))})", assumed="left as it is", sure=.2,
                answer=f"there is no lamp and no window: is {room} drawn and named like this on the sheet (report/plan-{r['level']}.jpg)? If not: corrections.json; if it is, a lamp is missing, a fault of the program" if what == "unlit" else f"look at {room} in report/light/{r['level']}_day.jpg and at this place in report/plan-{r['level']}.jpg. Mostly the outer line or a wall of the plan is wrong there: corrections.json; if the plan is right, it is a fault of the program")))
    return [q for _, q in sorted(out, key=lambda q: -q[0])]
