#!/usr/bin/env python3
"""drawn - furniture by rules for offices whose partitions are drawn, but not their furniture (the recogniser reads walls, doors and rooms, no furniture).

    SHOWCASE_ROOT=buildings/<id> python3 drawn.py [L01 …] [--office 01,07] [--tries 4] [--jobs 3] [--seed 0]

Writes data/layouts.d/<plan>_drawn.json {office: {items, zones, stats}}; options_merge.py puts it into the layout "plan" with "by": "rules": walls and doors stay as drawn. What a room is for comes from its
name; without one from size, daylight and number of doors. Rooms get the furniture of the office options (options_rooms.FURNISH), the floor outside of them what stands there in the layout "open"."""
import json, math, re, sys, time, traceback
import numpy as np
from shapely.geometry import Point, Polygon

import options as X
import options_check as C
import options_extras as E
import options_groups as G
import options_lib as L
import options_merge as M
import options_plan as P
import options_rooms as R
import options_ways as Y
from options_lib import DOOR, Edge, V2, left, parts, unit

#        words in the name of a room, and what it becomes (the first that works)
WORDS = [("board", r"board|הנהלה|דירקטור"), ("meeting", r"meeting|conference|ישיבות|ועידה|דיונים"), ("dental", r"dent|שיניים"), ("imaging", r"x-?ray|imaging|\bct\b|\bmri\b|ultrasound|צילום|רנטגן|הדמיה"), ("treat", r"treat|procedure|surgery|טיפול|ניתוח"),
         ("consult", r"consult|exam|doctor|physician|clinic|רופא|בדיקה|מרפאה|ייעוץ"), ("lab", r"\blab|laborat|מעבד"), ("recovery", r"recover|התאוששות"), ("sterile", r"steril|supply|עיקור"), ("staff", r"kitchen|pantry|tea|staff|break|מטבח|צוות|מנוחה"),
         ("lounge", r"lounge|wait|המתנה|טרקלין"), ("store", r"stor|archive|file|copy|server|\bit\b|comm|clean|closet|מחסן|ארכיון|שרת|תקשורת|צילום מסמכים|ארון"), ("focus", r"phone|focus|quiet|טלפון|שקט"), ("ceo", r"ceo|director|partner|מנכ|שותף"),
         ("private", r"office|manager|secret|משרד|מנהל|מזכיר"), ("team", r"open|team|work|bullpen|פתוח|עבודה")]
HARD = tuple(h for h in C.HARD if h != "facade")                 # where the drawn walls stand is not for this script to judge
NOT = r"\bwc\b|toilet|restroom|shower|duct|shaft|שירותים|מקלחת|פיר"


def given(o, D):
    """rooms of the division: [dict(net, doors [(centre in the wall, unit vector into the room, width, kind of wall, thickness)], name, light)]"""
    lay = R.Layout(o); solid = []
    for w in D["walls"]:
        a, b = V2(*w["a"]), V2(*w["b"]); u = unit(b - a); k = left(u) * w["t"] / 2; f = R.FACE["partition_glass" if "glass" in w["kind"] else "partition"]
        lay.faces += [Edge(a + k, b + k, f), Edge(b - k, a - k, f)]; solid.append(L.pt.wall_poly(w).buffer(.002, join_style=2))
    lay.free = o.P.difference(R.unary_union(solid)) if solid else o.P; W = {w["id"]: w for w in D["walls"]}; out = []; e = .045
    for g in parts(o.P.difference(R.unary_union([q.buffer(e, join_style=2) for q in solid])) if solid else o.P):                  # walls that end a finger's breadth before the next one still part the rooms
        if g.area < 1.2: continue
        net = max(parts(g.buffer(e + .001, join_style=2).intersection(lay.free)), key=lambda q: q.area); net = R.orient(net.simplify(.004), 1.); q = dict(net=net, doors=[], name="", edges=lay.outline(net), out=[d for d in o.doors if net.distance(Point(d.c + d.n * .5)) < .05])
        for d in D["doors"]:
            w = W.get(d.get("wall"))
            if w is None: continue
            u = unit(V2(*w["b"]) - V2(*w["a"]))
            for n in (left(u), -left(u)):
                if net.contains(Point(V2(*d["c"]) + n * (w["t"] / 2 + .25))): q["doors"].append((V2(*d["c"]), n, float(d["w"]), "partition_glass" if "glass" in w["kind"] else "partition", float(w["t"]), d["id"])); break
        for z in D.get("zones") or []:
            if z.get("name_en") or z.get("name_he"):
                if Polygon(z["poly"]).buffer(0).intersection(net).area > .5 * net.area: q["name"] = f"{z.get('name_en') or ''} {z.get('name_he') or ''}".lower()
        q["light"] = sum(e.L if e.kind == "glass" else sum(b - a for a, b in e.win) for e in q["edges"] if e.glazed); out.append(q)
    return lay, out


def side(net, c, n, kind):
    """the straight side of a room that holds a door, as an Edge with the room on its left"""
    p = list(net.exterior.coords); best = None
    for a, b in zip(p[:-1], p[1:]):
        if math.dist(a, b) < .3: continue
        e = Edge(V2(*a), V2(*b), R.FACE[kind]); t, h = (c - e.a) @ e.u, (c - e.a) @ e.n
        if e.n @ n > .9 and -.05 < t < e.L + .05 and abs(h) < .4 and (best is None or abs(h) < best[0]): best = (abs(h), e, t)
    return best and best[1:]


def kinds(q, rng, k, n):
    """types to try for a room"""
    A = q["net"].area; b = q["net"].minimum_rotated_rectangle; s = [math.dist(x, y) for x, y in zip(b.exterior.coords[:-1], b.exterior.coords[1:])]; W = min(s[:2]); light = q["light"] > .7
    if re.search(NOT, q["name"]): return []
    for t, w in WORDS:
        if re.search(w, q["name"]):
            if t == "private" and A > 24: return ["team"]
            return {"board": ["board", "meeting", "huddle"], "meeting": (["board"] if A > 24 else []) + ["meeting", "huddle"], "team": ["team", "private"], "ceo": ["ceo", "private"], "lounge": ["lounge", "huddle"], "staff": ["staff", "huddle", "store"]}.get(t, [t] + ([P.SIMPLER[t]] if t in P.SIMPLER else []))
    if W < 1.5 or A < 3: return ["store"] if A > 1.6 else []
    if len(q["doors"]) + len(q["out"]) > 2 and max(s[:2]) > 2.6 * W: return []                           # a way through
    if not light: return ["store"] if A < 5.5 else ["huddle", "store"] if A < 9 else ["meeting", "huddle", "store"] if A < 22 else ["board", "meeting", "lounge"]
    if A < 7: return ["focus", "huddle"]
    if q.get("meet"): return (["board"] if A > 24 else []) + ["meeting", "huddle", "private"]
    if A > 40: return ["team"]
    return ["ceo", "private", "meeting"] if A > 21 else ["private", "focus"] if A < 21 else ["private", "meeting"]


def compose(o, D, rng, v):
    """furniture of one office -> (Layout, cells) or None"""
    lay, cells = given(o, D); lay.rng = rng
    if not cells: return None
    m = o.main; main = min(cells, key=lambda q: (q["net"].distance(Point(m.c + m.n * .5)) > .05 if m is not None else 0, -q["net"].area)); rooms = [q for q in cells if q is not main]
    small = next((s for lo in (11, 8.4) for s in [[q for q in rooms if lo < q["net"].area < 34 and q["light"] > .7 and not q["name"]]] if len(s) > (1 if lo > 9 else 3)), [])                                          # one room to meet in, if the names do not tell
    if len(small) > 1 and not any(re.search(dict(WORDS)["meeting"], q["name"]) for q in rooms): sorted(small, key=lambda q: (q["doors"][:1] and q["doors"][0][3] != "partition_glass", -q["net"].area))[v % 2 if len(small) > 2 else 0]["meet"] = True
    done, team = [], []
    for k, q in enumerate(sorted(rooms, key=lambda q: -q["net"].area)):
        ds = sorted(q["doors"], key=lambda d: main["net"].distance(Point(d[0])))
        if not ds: continue
        c, n, w, kind, t, _ = ds[0]; f = side(q["net"], c, n, kind)
        if f is None: continue
        for ty in kinds(q, rng, k, len(rooms)):
            if ty == "team": team.append(q); break
            r = R.Room(q["net"], ty, f[0], kind); r.edges = q["edges"]; r.door = {"t": f[1], "w": w}; r.zone = R.ZONE[ty]; r.meta = q; S = lay.room_space(r)
            for d in ds[1:]: S.block([[*(d[0] + d[1] * (d[4] / 2 + .45)), d[2] / 2 + .06, .45, *left(d[1]), 0, 2.1]], DOOR); S.acc.append(tuple(d[0] + d[1] * (d[4] / 2 + .5)))
            if R.FURNISH[ty](r, rng): r.S.zones.append((r.zone, list(q["net"].exterior.coords)[:-1])); done.append(r); break

    def floor(q, big):
        """an open floor with the landings of all its doors"""
        net = q["net"]; S = L.Space(net, q["edges"], o.solids + o.fixtures, (o.entries(net) if q["out"] else []) or [d[0] + d[1] * (d[4] / 2 + .5) for d in q["doors"][:1]], o.axis); S.aisle = lay.aisle
        for d in q["out"]: S.block(d.swing + [d.landing({"entry": 1.5, "shelter": 1.25, "other": 1.2, "terrace": 1.2}[d.role])], DOOR); S.acc.append(tuple(d.c + d.n * .6))
        for d in q["doors"]: S.block([[*(d[0] + d[1] * (d[4] / 2 + .55)), d[2] / 2 + .05, .55, *left(d[1]), 0, 2.1]], DOOR); S.acc.append(tuple(d[0] + d[1] * (d[4] / 2 + .6)))
        lay.S = S; A = net.area
        if big and A > 26: P.open_floor(lay, S, o, rng, v, A, A / 8.8, 1 if A < 105 else 2 if A < 240 else 3); return S
        if big:                                                                  # a small hall in front of the rooms
            if A > 7: P.put_waiting(S, o, rng, 2 if A < 14 else 3, True)
            if A > 13: P.put_reception(S, o, rng, 1.8, 1)
            if not any(re.search(dict(WORDS)["staff"], q["name"]) for q in rooms) and A > 10: lay.water = P.put_kitchen(S, o, rng, 1.2)
            P.dress(S, o, rng, 1 + (A > 14), 1 + (A > 10)); return S
        d = P.fields(S, rng, A / 8.5, kmax=3)
        if d < A / 11: P.more_desks(S, rng, A / 8.8 - d)
        P.storage_walls(S, o, rng, 1 + int(A / 40), ("tall", "low", "shelf")); P.dress(S, o, rng, 1 + int(A / 30), 1 + int(A / 45)); return S
    own = [floor(q, False) for q in team]; S = floor(main, True); return lay, done, own, S, main, team


def one(job):
    v, no, tries, seed = job; t = time.process_time()
    try:
        o, LV, sh = X._office(v, no); D = {k: o.drawn.get(k) or [] for k in ("walls", "doors", "zones")}; best = None
        for k in range(tries):
            rng = np.random.default_rng([seed, k, int(o.raw["index"]), 77]); c = compose(o, D, rng, k)
            if c is None: continue
            lay, done, own, S, main, team = c; items = [i for r in done for i in r.S.items] + [i for q in own for i in q.items] + S.items; ring = lambda g: list(g.exterior.coords)[:-1]
            zones = [z for r in done for z in r.S.zones] + [z for q in own for z in q.zones] + S.zones + [("open", ring(q["net"])) for q in (main, *team)]; zones = [(a, z) for a, b in zones for z in [P._clip(b, o.P)] if z]
            q = X.export(o, "plan", [], [], items, zones); q["walls"], q["doors"] = D["walls"], D["doors"]; rep = C.check(o, q, "own", shell=sh)
            if any(r[0] in HARD for r in rep): q, rep = X.mend(o, q, "own", rep, sh)
            hard = sum(r[0] in HARD for r in rep); s = 100 * hard + .3 * (len(rep) - hard) - .5 * q["stats"]["desks"] - len(done) - .02 * len(items)
            if best is None or s < best[0]: best = (s, q, rep, k)
        if best is None: return job, None, [("fail", "nothing to furnish", 0)], 0
        q, rep = E.tidy(o, best[1], "own", best[2], sh); q, rep = Y.widen(o, q, "own", rep, sh); q, rep = E.tidy(o, q, "own", rep, sh)
        for _ in range(4):                                                      # what still touches something goes, rather than the whole room
            bad = {x.split(" in ")[0].split(" at door ")[0].replace(" stands outside the office", "") for r in rep if r[0] in HARD for x in r[1].split(" / ")[-1:]}
            if not bad: break
            q = {**q, "items": [i for i in q["items"] if C.tag(i) not in bad]}; rep = C.check(o, q, "own", shell=sh)
        q["stats"] = M.numbers(q["items"], [(z["kind"], z["poly"]) for z in q["zones"]], o.area); C.save(); return job, q, rep, time.process_time() - t
    except Exception: return job, None, [("fail", traceback.format_exc(), 0)], time.process_time() - t


def bare(D):
    """partitions or doors are drawn, but no furniture (or it came from here)"""
    return bool(D) and bool(D.get("walls") or D.get("doors")) and (not D.get("items") or D.get("by") == "rules")


def run(level, offices=None, tries=4, jobs=3, seed=0, write=True, say=print):
    O, LV = L.load(level); X._cache[level] = ({o.id: o for o in O}, LV, C.shell_of(LV)); R.Layout.level = LV; J = [(level, o.id, tries, seed) for o in sorted(O, key=lambda o: -o.area) if bare(o.drawn) and (not offices or o.id.split("-")[1] in offices)]; out = {}
    f = M.SRC / f"{level}_drawn.json"; ids = [o.id for o in O if bare(o.drawn)]; old = json.loads(f.read_text()) if f.exists() else {}
    for (_, no, *_), q, rep, sec in L.many(one, J, jobs):
        st = (q or {}).get("stats", {}); hard = [r for r in rep if r[0] in HARD + ("fail",)]; say(f"{no}: {len((q or {}).get('items', []))} pieces, {st.get('desks')} desks, {st.get('rooms')} rooms, hard {len(hard)} soft {len(rep) - len(hard)} {sec:.1f} s", flush=True)
        for r in hard: say("     ", *r, flush=True)
        if q and not hard: out[no] = q
    if write:
        old.update({k: {a: b for a, b in q.items() if a not in ("walls", "doors")} for k, q in out.items()}); have = {k: old[k] for k in ids if k in old}
        if have: M.write(f, M.dumps(have))
        elif f.exists(): f.unlink()
        M.merge(level)
    return out


if __name__ == "__main__":
    a = sys.argv[1:]; opt = lambda k, d: a[a.index(k) + 1] if k in a else d
    for v in [x for x in a if x in L.floors()] or L.floors(): run(v, opt("--office", "").split(",") if "--office" in a else None, int(opt("--tries", 4)), int(opt("--jobs", 3)), int(opt("--seed", 0)))
