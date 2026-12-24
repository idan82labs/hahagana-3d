"""Ground plan of the partitions of one office layout: from the wall and door lists of data/layouts to clean outlines, before anything becomes 3-D.

Rules of construction (all measures in metres)
  plaster   all full-height plaster walls of a layout become one outline (T, L, X and slanted junctions disappear in it), pushed 5 mm into the shell walls so that no light gap remains.
            Where a plaster wall meets a glazed front it runs through to the outer face of the front; the glazing stands between the plaster ends.
  glazing   a line of panes between uprights. Uprights stand where two glazed walls meet, at wall ends, at free ends and on both sides of a door; next to a door they are as deep as the
            wall the door model was made for, so that its frame wraps them (furniture.json: `sizes`, chosen by the rule of src/world/lib/fitout.js).
  facade    a wall never ends on a pane: it stops 50 mm in front of the glazing with a slim end profile and a gasket on the mullion. Walls between two mullions turn off along the
            glazing to the nearest one: with a narrow pane, or a closed profile if there is no room for a pane. Solid outer walls are touched directly.
Coordinates: building frame B. Axis coordinate s runs from a to b, y to the left of a -> b.
"""
import json, math, sys
from pathlib import Path
import numpy as np
from shapely.geometry import LineString, MultiPolygon, Point, Polygon, box
from shapely.ops import unary_union

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "pipeline/building"))
from interior_plan import CEIL, LAP, Level, left, mitre, polys, rect, right, ring, rings, tri, unit  # noqa: E402,F401

TOP = CEIL + .17                      # upper end of the shell's walls = section of the cutaway
SINK = .005                           # how far walls reach into the shell
JAMB = .045                           # visible width of an upright beside a door
TIMBER, DEEP = .090, .150             # portal around a door: width and depth of its timber jambs
UPRIGHT, CHANNEL = .040, .028         # width of an upright at a free end / of the profile against a wall
MIN_PANE, MAX_PANE = .10, 1.25        # narrower: closed profile; wider: divided
F_GAP, F_DEEP = .010, .050            # facade: gasket between mullion and end profile; depth where the wall itself stops
F_HALF = .022                         # half of the contact on a mullion
LOW = 2.5                             # walls below this height do not reach the ceiling

cross = lambda a, b: float(a[0] * b[1] - a[1] * b[0])
nice = lambda p: np.round(p, 2).tolist()


def tidy(g, close=.008, drop=.0015):
    """closes gaps up to 2 x close and drops slivers; corners and faces keep their place"""
    g = mitre(mitre(mitre(g, close), -close - drop), drop); return MultiPolygon([Polygon(p.exterior.simplify(4e-4).coords, [h.simplify(4e-4).coords for h in p.interiors if Polygon(h).area > 1e-4]) for p in polys(g)])


# ---------------------------------------------------------------------------------------------------------------- shell of a level, seen by a partition
class Facade:
    """one straight piece of the outer wall: s along a -> b (room on the left), y = distance from the room face of the envelope"""

    def __init__(s, f):
        s.id, s.curtain = f["id"], f["kind"] != "punched"; s.a, b = np.array(f["a"], float), np.array(f["b"], float); s.u = unit(b - s.a); s.n = left(s.u); s.L = float(math.dist(s.a, b)); s.D = f["profile"]["inner"]
        s.o = s.a + s.n * s.D; w = f.get("windows") or []
        if s.curtain: s.grip = [(m - F_HALF, m + F_HALF) for m in f["stations"]] + [(p + .003, q - .003) for p, q in f.get("posts") or []]
        else:
            s.grip = []; x = 0.0
            for q in sorted(w, key=lambda q: q["s0"]): s.grip.append((x, q["s0"])); x = q["s1"]
            s.grip.append((x, s.L))
        s.doors = [(float((np.array(d["c"], float) - s.a) @ s.u), d["w"] / 2 - .02) for d in f.get("doors") or []]

    def at(s, x, y): return s.o + s.u * x + s.n * y
    def loc(s, p): q = np.asarray(p, float)[:2] - s.o; return float(q @ s.u), float(q @ s.n)
    def rect(s, x0, x1, y0, y1): return rect(s.o, s.u, x0, x1, y0, y1)


class Site:
    """what the partitions of a level stand between"""

    def __init__(s, level):
        s.L = L = level if isinstance(level, Level) else Level(level); s.level = L.level; s.mass = L.mass; s.hard = mitre(L.mass, -SINK); s.facades = [Facade(f) for f in L.P["facade"] if not f.get("screen")]
        s.region = mitre(L.inner, LAP).difference(unary_union([f.rect(-.002, f.L + .002, -1, F_DEEP) for f in s.facades if f.curtain])); s.region = max(polys(s.region), key=lambda p: p.area)
        s.outer = unary_union([f.rect(-.002, f.L + .002, -1, F_DEEP + .02) for f in s.facades if f.curtain])
        s.doors = {}                                                                 # door models: base -> [(w, h, wall, id)]
        F = json.loads((ROOT / "data/furniture.json").read_text()); F = F.get("items", F)
        for k, v in F.items():
            if v.get("sizes"): s.doors[k] = [tuple(q) for q in v["sizes"]]

    def door_model(s, kind, w, t):
        """same choice as doorId() in src/world/lib/fitout.js -> (id, width, height, thickness of the wall)"""
        base = {"single": "door_office", "wc": "door_office", "glass": "door_glass", "double": "door_double", "sliding": "door_glass", "shelter": "door_shelter"}.get(kind, "door_office"); best, c = None, 1e9
        for q in s.doors.get(base, [(.95, 2.35 if base == "door_glass" else 2.12, .08 if base == "door_glass" else .10, base)]):
            k = abs(q[2] - t) * 8 + abs(q[0] - w)
            if k < c - 1e-9: best, c = q, k
        return best[3], best[0], best[1], best[2]


# ---------------------------------------------------------------------------------------------------------------- walls and doors of a layout
class Wall:
    def __init__(s, w):
        s.id, s.d = w["id"], w; s.a, s.b = np.array(w["a"][:2], float), np.array(w["b"][:2], float); s.t = float(w["t"]); s.u = unit(s.b - s.a); s.n = left(s.u); s.L = float(math.dist(s.a, s.b)); s.h = float(w.get("h") or 9)
        s.kind = "low" if s.h < LOW else "glass" if w["kind"] in ("partition_glass", "glass") else "solid"; s.doors = []; s.ids = [s.id]; s.e0 = s.e1 = 0.0; s.stop = []; s.x0, s.x1 = -9.0, s.L + 9.0

    def p(s, x, y=0.0): return s.a + s.u * x + s.n * y
    def loc(s, q): q = np.asarray(q, float)[:2] - s.a; return float(q @ s.u), float(q @ s.n)
    def rect(s, x0=None, x1=None, y0=None, y1=None):
        return rect(s.a, s.u, max(-s.e0, s.x0) if x0 is None else x0, min(s.L + s.e1, s.x1) if x1 is None else x1, -s.t / 2 if y0 is None else y0, s.t / 2 if y1 is None else y1)

    def __repr__(s): return f"<{s.id} {s.kind} {s.L:.2f}>"


class Door:
    def __init__(s, d, wall, site):
        s.id, s.d, s.kind, s.wall = d["id"], d, d.get("kind", "single"), wall; s.w, s.h = float(d["w"]), float(d["h"]); s.x, s.y = wall.loc(d["c"]); s.model, _, s.mh, s.deep = site.door_model(s.kind, s.w, wall.t)
        s.lo, s.hi = s.x - s.w / 2, s.x + s.w / 2; s.portal = False; s.side = JAMB


class Fit:
    """partitions of one office in one layout"""

    def __init__(s, site, office, key, lay, portals=None):
        s.S, s.office, s.key, s.lay = site, office, key, lay; s.problems, s.notes = [], []; s.walls, s.doors = [], []
        s.uprights = []                 # (outline, material class 'dark' | 'white' | 'wood')
        s.heads = []                    # (outline, lower edge, class): closed panels above a portal
        s.panes = []                    # dict(p, q = ends, z0, z1, wall, t, frame): one straight pane field, undivided
        s.rails = []                    # dict(p, q, t, z0, z1, frame): horizontal profiles
        s.gaskets = []                  # outlines
        s.ends = []                     # wall ends at the facade, for the checks
        s._read(); s._merge(); s._reach(); s._plaster(); s._portals(portals); s._glazing(); s._facade(); s._join()

    def bad(s, m): s.problems.append(f"{s.office}/{s.key}: {m}")

    # ------------------------------------------------------------------ input
    def _read(s):
        seen = set()
        for w in s.lay.get("walls") or []:
            try: q = Wall(w)
            except (KeyError, TypeError, ValueError, IndexError) as e: s.bad(f"wall {w.get('id')}: {type(e).__name__} {e}, left out"); continue
            if not (np.isfinite(q.a).all() and np.isfinite(q.b).all() and np.isfinite(q.t)) or q.L < .03 or not .02 <= q.t <= .5: s.bad(f"wall {q.id}: length {q.L:.3f}, thickness {q.t}: left out"); continue
            if q.id in seen: s.bad(f"wall {q.id}: id used twice")
            if w.get("kind") not in ("partition", "partition_glass"): s.bad(f"wall {q.id}: kind {w.get('kind')} built as {'glazing' if q.kind == 'glass' else 'plaster'}")
            seen.add(q.id); s.walls.append(q)
        by = {w.id: w for w in s.walls}
        for d in s.lay.get("doors") or []:
            w = by.get(d.get("wall"))
            if w is None:
                c = Point(d["c"]); w = min(s.walls, key=lambda q: q.rect().distance(c), default=None)
                if w is None or w.rect().distance(c) > .05: s.bad(f"door {d.get('id')}: wall {d.get('wall')} does not exist, no opening"); continue
                s.bad(f"door {d.get('id')}: wall {d.get('wall')} does not exist, opening put into {w.id}")
            q = Door(d, w, s.S)
            if abs(q.y) > .03: s.bad(f"door {q.id}: centre {q.y * 1000:+.0f} mm beside the axis of {w.id}")
            if q.lo < -.02 or q.hi > w.L + .02: s.bad(f"door {q.id}: opening reaches {max(-q.lo, q.hi - w.L) * 1000:.0f} mm beyond the end of {w.id}")
            if abs(q.h - q.mh) > .02: s.bad(f"door {q.id}: height {q.h}, the model {q.model} is {q.mh} high: opening made for the model"); q.h = q.mh
            if w.kind == "low": s.bad(f"door {q.id}: in the low wall {w.id}, left out"); continue
            w.doors.append(q); s.doors.append(q)
        for i, d in enumerate(s.doors):
            for e in s.doors[i + 1:]:
                if e.wall is d.wall and min(d.hi, e.hi) - max(d.lo, e.lo) > .002: s.bad(f"doors {d.id} and {e.id} overlap")

    def _merge(s):
        """glazed walls that continue each other become one line, so that panes are divided over the whole length"""
        G = [w for w in s.walls if w.kind == "glass"]; again = True
        while again:
            again = False
            for i, v in enumerate(G):
                for w in G[i + 1:]:
                    if abs(v.t - w.t) > .004 or abs(cross(v.u, w.u)) > .012: continue
                    x0, y0 = v.loc(w.a); x1, y1 = v.loc(w.b); lo, hi = min(x0, x1), max(x0, x1)
                    if max(abs(y0), abs(y1)) > .008 or lo > v.L + .03 or hi < -.03: continue
                    a, b = min(0.0, lo), max(v.L, hi); q = Wall({**v.d, "a": v.p(a).tolist(), "b": v.p(b).tolist()}); q.ids = v.ids + w.ids; q.doors = v.doors + w.doors
                    for d in q.doors: d.wall = q; d.x, d.y = q.loc(d.d["c"]); d.lo, d.hi = d.x - d.w / 2, d.x + d.w / 2
                    s.walls = [q if k is v else k for k in s.walls if k is not w]; G = [k for k in s.walls if k.kind == "glass"]; again = True; break
                if again: break

    def _reach(s):
        """how far each wall has to be drawn beyond its ends to touch what it is meant to touch"""
        S = s.S; solid = [w for w in s.walls if w.kind == "solid"]; glass = [w for w in s.walls if w.kind == "glass"]
        for w in s.walls:
            for end in (0, 1):
                e, d = (w.b, w.u) if end else (w.a, -w.u); ext = 0.0; hit = []
                for y in (-w.t / 2 + .001, 0, w.t / 2 - .001):                                                  # axis and both faces: slanted contacts, and faces that pass beside the shell wall
                    p = e + w.n * y; g = LineString([p - d * .004, p + d * (w.t + .08)]).intersection(S.mass)
                    if S.mass.contains(Point(p)): hit.append(0.0)
                    elif not g.is_empty: hit.append(g.distance(Point(p)))
                if hit and min(hit) < .06: ext = max(hit) + SINK + .001
                if not S.region.contains(Point(e + d * .03)): ext = max(ext, .6)
                for q in solid + glass:                                                                         # plaster runs to the far face of the wall it ends in, glazing to the axis of the other glazing
                    if q is w or abs(cross(q.u, w.u)) < .26 or w.kind == "low" or (w.kind == "glass" and q.kind == "solid"): continue
                    x, y = q.loc(e); k = float(d @ q.n)
                    if not (-q.t / 2 - .04 < x < q.L + q.t / 2 + .04 and abs(y) < q.t / 2 + .04): continue
                    if w.kind == "glass": ext = max(ext, min(.16, max(0.0, -y / k))); continue
                    if q.kind == "glass" and abs(cross(q.u, w.u)) < .77 and min(abs(x), abs(q.L - x)) < .12:          # flat bend from plaster to glazing: the plaster ends square, the glazing starts there
                        if x < q.L / 2: q.e0 = max(q.e0, .04)
                        else: q.e1 = max(q.e1, .04)
                        continue
                    far = [(math.copysign(q.t / 2, k) - float((e + w.n * z - q.a) @ q.n)) / k for z in (-w.t / 2, w.t / 2)]; ext = max(ext, min(.3, max(0.0, *far))); w.stop.append(q.rect(x - .5, x + .5, *sorted((math.copysign(q.t / 2, k), math.copysign(q.t / 2 + .6, k)))).intersection(rect(e, d, -w.t, .7, -.5, .5)))
                if end: w.e1 = max(w.e1, ext)
                else: w.e0 = max(w.e0, ext)

    # ------------------------------------------------------------------ plaster
    def _keep(s, w, g):
        """pieces of the lengthened wall that belong to the wall itself, not to the far side of what it touches"""
        r = w.rect(0, w.L); return [p for p in polys(g) if p.area > 2e-4 and p.intersection(r).area > .25 * p.area]

    def _plaster(s):
        S, G = s.S, []; s.low = []
        for w in s.walls:
            if w.kind == "glass": continue
            P = s._keep(w, w.rect().difference(unary_union([S.hard] + w.stop)).intersection(S.region))
            if not P: s.bad(f"wall {w.id}: lies completely inside the shell, not built"); continue
            lost = 1 - sum(p.area for p in P) / max(1e-9, w.rect(0, w.L).area)
            if lost > .6 and w.L > .4: s.notes.append(f"{s.office}/{s.key}: {lost:.0%} of wall {w.id} lies inside shell walls or columns")
            if w.kind == "low": s.low += [(w, p) for p in P]
            else: G += P
        g = unary_union([mitre(p, 1e-4) for p in G]) if G else MultiPolygon(); s.solid = tidy(mitre(g, -1e-4)) if G else g
        if G:                                                                                                   # no dark slits between a partition and a shell wall
            both = unary_union([s.solid, S.mass]); slit = [p for p in polys(mitre(mitre(both, .0249), -.0249).difference(mitre(both, 1e-4)).intersection(S.region)) if p.area > 3e-4 and p.distance(s.solid) < 1e-3 and p.area > .5 * p.minimum_rotated_rectangle.area]
            for p in slit: b = p.bounds; s.notes.append(f"{s.office}/{s.key}: slit of {2e3 * p.area / p.length:.0f} mm beside a shell wall closed at {nice(b[:2])}")
            if slit: s.solid = tidy(unary_union([s.solid] + [mitre(p, .0015) for p in slit]).difference(S.hard).intersection(S.region))
            thin = mitre(mitre(s.solid, -.009), .009); gone = [p for p in polys(s.solid.difference(mitre(thin, .001))) if p.area > 4e-4]
            for p in gone: s.notes.append(f"{s.office}/{s.key}: strip of {2e3 * p.area / p.length:.0f} mm beside a shell wall left out at {nice(p.bounds[:2])}")
            if gone: s.solid = tidy(s.solid.difference(unary_union([mitre(p, .002) for p in gone])))
        s.openings = []
        for d in s.doors:
            if d.wall.kind != "solid": continue
            w = d.wall; hole = w.rect(d.lo, d.hi)
            if hole.difference(mitre(s.solid, .002)).area > .02 * hole.area or s.S.mass.intersection(hole).area > .02 * hole.area: s.bad(f"door {d.id}: the opening in {w.id} is not completely inside the wall")
            s.openings.append(d)

    # ------------------------------------------------------------------ glazing
    def _portals(s, choose):
        """timber portals around the doors named by `choose(fit)`, where there is room for them"""
        want = set(choose(s)) if choose else set(); other = unary_union([s.solid, s.S.mass])
        for d in s.doors:
            if d.id not in want or d.wall.kind != "glass": continue
            w = d.wall; side = JAMB + TIMBER; zone = [w.rect(d.lo - side - MIN_PANE - .04, d.lo - .05, -DEEP / 2 - .1, DEEP / 2 + .1), w.rect(d.hi + .05, d.hi + side + MIN_PANE + .04, -DEEP / 2 - .1, DEEP / 2 + .1)]
            if d.lo - side - MIN_PANE < .04 or d.hi + side + MIN_PANE > w.L - .04 or any(z.intersects(other) or not s.S.region.contains(z) or any(z.intersects(q.rect()) for q in s.walls if q is not w) or any(z.intersects(w.rect(e.lo, e.hi)) for e in w.doors if e is not d) for z in zone): continue
            d.portal, d.side = True, side

    def _glazing(s):
        S = s.S; G = [w for w in s.walls if w.kind == "glass"]; block = unary_union([s.solid, S.mass]); s.joints = []
        for i, v in enumerate(G):                                                                               # uprights where glazed walls meet
            for w in G[i + 1:]:
                c = cross(v.u, w.u)
                if abs(c) > .26:
                    x = cross(w.a - v.a, w.u) / c; p = v.p(x); y = w.loc(p)[0]
                    if not (-v.e0 - .035 <= x <= v.L + v.e1 + .035 and -w.e0 - .035 <= y <= w.L + w.e1 + .035): continue
                    if abs(c) < .77 and min(abs(x), abs(v.L - x)) < .16 and min(abs(y), abs(w.L - y)) < .16:       # a bend: short upright instead of the long wedge
                        kv, kw = (1 if x < v.L / 2 else -1), (1 if y < w.L / 2 else -1)
                        for q, z, k in ((v, x, kv), (w, y, kw)): q.x0, q.x1 = (max(q.x0, z), q.x1) if k > 0 else (q.x0, min(q.x1, z))      # nothing sticks out beyond the bend
                        s.joints.append(unary_union([v.rect(*sorted((x, x + kv * .035))), w.rect(*sorted((y, y + kw * .035)))]).convex_hull)
                    else: s.joints.append(v.rect(x - .4, x + .4).intersection(w.rect(y - .4, y + .4)))
                else:
                    for p, k in ((v.a, -1), (v.b, 1)):
                        for q, m in ((w.a, -1), (w.b, 1)):
                            if math.dist(p, q) < .05: s.joints.append(unary_union([v.rect(0, .02) if k < 0 else v.rect(v.L - .02, v.L), w.rect(0, .02) if m < 0 else w.rect(w.L - .02, w.L)]).convex_hull)
        s.joints = [p for q in s.joints for p in polys(q.difference(block)) if p.area > 2e-4 and p.area > .3 * q.area]; J = unary_union([mitre(q, .0005) for q in s.joints]) if s.joints else MultiPolygon()
        for q in s.joints: s.uprights.append((q, "dark"))
        stop = unary_union([block, J])
        for w in G:
            P = s._keep(w, w.rect().difference(mitre(stop, .0002)).intersection(S.region)); h = w.t / 2
            if not P and not J.intersects(w.rect(0, w.L)): s.bad(f"glazed wall {w.id}: lies completely inside other walls, not built"); continue
            taken = []
            for p in P:
                iv = []
                for y in (h - .001, -h + .001):
                    g = LineString([w.p(-w.e0 - .01, y), w.p(w.L + w.e1 + .01, y)]).intersection(p); x = [w.loc(c)[0] for q in getattr(g, "geoms", [g]) if q.geom_type == "LineString" for c in q.coords]
                    if x: iv.append((min(x), max(x)))
                if len(iv) < 2: s.notes.append(f"{s.office}/{s.key}: remnant of {w.id} at {nice(p.centroid.coords[0])} left out"); continue
                lo, hi = max(iv[0][0], iv[1][0]), min(iv[0][1], iv[1][1]); a, b = min(iv[0][0], iv[1][0]), max(iv[0][1], iv[1][1])
                if max(lo - a, b - hi) > .2: s.bad(f"glazed wall {w.id}: runs along another wall at {nice(p.centroid.coords[0])}")
                kinds = []
                for x, o, k in ((lo, a, -1), (hi, b, 1)):
                    q = Point(w.p(x + k * (abs(x - o) / 2 + .006))); kinds.append("post" if J.distance(q) < .002 else ("facade" if S.outer.distance(q) < .01 else "wall") if not S.region.contains(q) else "wall" if block.distance(q) < .002 else "free")
                s._run(w, p, lo, hi, a, b, kinds, block); taken += [d for d in w.doors if d.lo > lo - .03 and d.hi < hi + .03]
            for d in w.doors:
                if d not in taken: s.bad(f"door {d.id}: its opening in {w.id} is cut by another wall")

    def _run(s, w, piece, lo, hi, a, b, kinds, block):
        """one stretch of glazing between two solids: uprights, rails and panes"""
        reach = mitre(block, -.003); cut = lambda q: [p for p in polys(q.difference(reach).intersection(s.S.region)) if p.area > 1e-5]
        up = lambda x0, x1, deep=None: s.uprights.extend((p, "dark") for p in cut(w.rect(x0, x1, -(deep or w.t) / 2, (deep or w.t) / 2)))
        wide = {"wall": CHANNEL, "free": UPRIGHT, "facade": 0.0, "post": 0.0}; x0, x1 = lo + wide[kinds[0]], hi - wide[kinds[1]]      # at the facade the end profile is the upright
        D = sorted((d for d in w.doors if d.lo > lo - .03 and d.hi < hi + .03), key=lambda d: d.x)
        for k, near, o, side in ((kinds[0], x0, a, -1), (kinds[1], x1, b, 1)):
            if D: near = min(near, D[0].lo) if side < 0 else max(near, D[-1].hi)                                  # a door right at the wall: nothing may stand in its opening, its own frame closes the rest
            if k == "post":                                                                                     # wedge between a square pane end and a slanted upright
                if abs(near - o) > .001: s.uprights.append((piece.intersection(w.rect(*sorted((o + side * .001, near - side * .001)))).buffer(0), "dark"))
                continue
            e = o + side * (.004 if k == "wall" else 0); n = near - (side * .001 if k == "facade" else 0)
            if (n - e) * side < -.003: up(*sorted((e, n)))
        cur, last, field = x0, None, []
        for d in D: field.append((cur, d.lo - d.side, last, d)); cur, last = d.hi + d.side, d
        field.append((cur, x1, last, None))
        for d in D:                                                                                             # beside a door: an upright as deep as the wall of the door model, in a portal also a timber jamb
            up(d.lo - JAMB, d.lo, d.deep); up(d.hi, d.hi + JAMB, d.deep)
            if d.portal:
                for x in (d.lo - d.side, d.hi + JAMB): s.uprights.append((w.rect(x, x + TIMBER, -DEEP / 2, DEEP / 2), "wood"))
                s.heads.append((w.rect(d.lo - JAMB - .002, d.hi + JAMB + .002, -DEEP / 2 + .001, DEEP / 2 - .001), d.h + .040, "wood"))
        for p, q, l, r in field:                                                                                # l, r = doors at the ends of the field
            if q - p < MIN_PANE:                                                                                # no room for a pane: one closed profile
                e0, e1 = p - .002 if l else a - (.004 if kinds[0] == "wall" else 0), q + .002 if r else b + (.004 if kinds[1] == "wall" else 0); room = (r.lo if r else hi) - (l.hi if l else lo)
                if (l or r) and room < .012: s.bad(f"door {(l or r).id}: only {max(0, room) * 1000:.0f} mm beside the opening")
                if e1 - e0 > .003: up(e0, e1, max([d.deep for d in (l, r) if d and not d.portal] or [w.t]))
                continue
            s.panes.append(dict(p=w.p(p), q=w.p(q), z0=0.0, z1=CEIL, wall=w, t=w.t, frame="dark", ends=("door" if l else kinds[0], "door" if r else kinds[1])))
            for at in ("foot", "head"): s.rails.append(dict(p=w.p(p), q=w.p(q), t=w.t, at=at, frame="dark"))
        for d in D:                                                                                             # above the door: rail, pane, head rail
            s.rails.append(dict(p=w.p(d.lo), q=w.p(d.hi), t=d.deep, at="door", z=d.h, frame="dark"))
            if d.portal: continue
            s.rails.append(dict(p=w.p(d.lo), q=w.p(d.hi), t=w.t, at="head", frame="dark")); s.panes.append(dict(p=w.p(d.lo), q=w.p(d.hi), z0=d.h, z1=CEIL, wall=w, t=w.t, frame="dark", ends=("door", "door"), over=d))

    # ------------------------------------------------------------------ facade
    def _facade(s):
        S = s.S; bands = unary_union([w.rect() for w in s.walls if w.kind == "glass"]) if any(w.kind == "glass" for w in s.walls) else MultiPolygon(); done = []
        for f in S.facades:
            if not f.curtain: continue
            y = F_DEEP + .0015; ln = LineString([f.at(.05, y), f.at(f.L - .05, y)])
            for g, cls in ((s.solid, "white"), (bands.difference(unary_union([s.solid, S.mass])).intersection(S.region), "dark")):
                h = ln.intersection(g)
                for q in getattr(h, "geoms", [h]):
                    if q.geom_type != "LineString" or q.length < .02: continue
                    x = sorted(f.loc(c)[0] for c in q.coords); done.append([f, x[0], x[-1], cls])
        done = [e for e in done if s._first(e)]
        for i, (f, x0, x1, cls) in enumerate(done):
            m = (x0 + x1) / 2; others = [(e[1], e[2]) for j, e in enumerate(done) if j != i and e[0] is f]
            best = None
            for g0, g1 in f.grip:
                over = min(x1, g1) - max(x0, g0)
                if over > .026: best = (0, g0, g1); break
                lo, hi = (x1, g1) if g0 > m else (g0, x0); way = LineString([f.at(lo, .03), f.at(hi, .03)])
                if any(min(hi, b) - max(lo, a) > .03 for a, b in others) or any(min(hi, c + w) - max(lo, c - w) > .01 for c, w in f.doors): continue
                hit = way.distance(S.mass) < .012; d = hi - lo + (2 if hit else 0)
                if best is None or d < best[0]: best = (d, g0, g1)
            if best is None: s.bad(f"wall end at {nice(f.at(m, 0))}: no mullion of {f.id} can be reached"); continue
            d, g0, g1 = best; gm = (g0 + g1) / 2; s.ends.append(dict(facade=f.id, x=m, w=x1 - x0, to=gm, kind="direct" if d == 0 else "", at=f.at(m, F_DEEP).tolist()))
            k = .003 if cls == "white" else 0.0; e0, e1 = x0 + k, x1 - k; put = lambda a, b, y0=F_GAP, y1=F_DEEP + .002: s.uprights.append((f.rect(a, b, y0, y1), cls))
            if d == 0: put(e0, e1); a, b = max(e0, g0) + .004, min(e1, g1) - .004; s.gaskets.append(f.rect(a, b, -.0005, F_GAP + .002)); continue
            c0, c1 = gm - .025, gm + .025; gap = (c0 - e1) if gm > m else (e0 - c1); s.gaskets.append(f.rect(gm - .016, gm + .016, -.0005, F_GAP + .002))
            if gap < .15: put(min(e0, c0), max(e1, c1)); s.ends[-1]["kind"] = "closed"; continue
            s.ends[-1]["kind"] = "pane"; put(e0, e1); put(c0, c1, F_GAP, F_DEEP); p, q = (e1, c0) if gm > m else (c1, e0); ym = (F_GAP + F_DEEP) / 2
            s.panes.append(dict(p=f.at(p, ym), q=f.at(q, ym), z0=0.0, z1=CEIL, wall=None, t=F_DEEP - F_GAP, frame=cls, ends=("post", "post"), facade=f.id))
            for at in ("foot", "head"): s.rails.append(dict(p=f.at(p, ym), q=f.at(q, ym), t=F_DEEP - F_GAP, at=at, frame=cls))

    def _first(s, e):
        """no end profile where the shell already has one: a wall end that touches a shell wall beside it on the same mullion needs none, but keeps it here for the closed corner"""
        return e[2] - e[1] > .02

    # ------------------------------------------------------------------ outlines of the uprights
    def _join(s):
        s.posts = {}
        for cls in ("dark", "white", "wood"):
            P = [mitre(p, 1e-4) for p, c in s.uprights if c == cls and not p.is_empty]
            if P: s.posts[cls] = tidy(mitre(unary_union(P), -1e-4), close=.002, drop=.0008)

    def zones_at(s, p, reach=.35):
        """kinds of the zones on both sides of a wall point"""
        out = []
        for z in s.lay.get("zones") or []:
            q = z.get("_shape")
            if q is None: q = z["_shape"] = Polygon(z["poly"]).buffer(0)
            if q.distance(Point(p)) < reach: out.append(z)
        return out
