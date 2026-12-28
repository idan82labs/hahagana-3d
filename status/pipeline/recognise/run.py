#!/usr/bin/env python3
"""Stages `plan` and `check` of a building (PIPELINE.md section 4).

    SHOWCASE_ROOT=buildings/x python3 pipeline/recognise/run.py [--only L02] [--draw DIR]     work/draw -> data/plan, offices, levels, frames
    SHOWCASE_ROOT=buildings/x python3 pipeline/recognise/run.py --check                        report/: pictures, numbers, questions

Exit: 0 fine, 3 a question has to be answered first (printed last), anything else failed."""
import argparse
import gzip
import json
import os
import re
import subprocess
import sys
import time
import traceback
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

os.environ.setdefault("OMP_NUM_THREADS", "2")
sys.path[:0] = [str(Path(__file__).resolve().parent), str(Path(__file__).resolve().parents[1] / "lib")]
import numpy as np
from root import OWN, ROOT, WORK
from shapely.geometry import Point, Polygon

import correct
import floors
import lists
import units
from floor import Floor
from plan import Places, Plan
from sheet import Sheet
import mass

SIDES = ("N", "NE", "E", "SE", "S", "SW", "W", "NW")


def dump(path, d, wide=False):
    path.parent.mkdir(parents=True, exist_ok=True)
    s = json.dumps(d, ensure_ascii=False, indent=1) if wide else "{\n" + ",\n".join(f' {json.dumps(k)}: ' + ("[\n" + ",\n".join("  " + json.dumps(x, ensure_ascii=False) for x in v) + "\n ]" if isinstance(v, list) and v and isinstance(v[0], dict) else json.dumps(v, ensure_ascii=False)) for k, v in d.items()) + "\n}"
    if path.is_symlink():
        raise SystemExit(f"{path} is a link to the library")
    path.write_text(s + "\n", encoding="utf-8")


def read(path, default):
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else default


def one(job):
    """recognise one sheet (runs in a process of its own)"""
    path, turn, per_m, upper, near, edit = job
    t = time.time()
    f = Floor(Sheet(path, turn=turn, per_m=per_m, near=near))
    f.upper = upper
    f.marks = read(WORK / "openings.json", {})
    under = (edit or {}).get("under")
    if edit:
        f.edit.update({k: v for k, v in edit.items() if k != "under"})
    try:
        f.run(under=None if under is None else Polygon(under))
    except Exception as e:
        if hasattr(f, "M") and f.M.area > 1 or sum(r["run"] for r in getattr(f, "rows", []) if r.get("use")) > 12:      # walls are there: a fault of this program, not of the drawing
            f.lost = f"the recognition stopped with an error ({type(e).__name__}: {e})", traceback.format_exc()
        else:
            f.lost = "no walls were found on it", ""
    f.time["all"] = round(time.time() - t, 2)
    f.sh._img = None
    return f


def many(jobs, workers=3):
    if len(jobs) < 2:
        return [one(j) for j in jobs]
    with ProcessPoolExecutor(min(workers, len(jobs))) as ex:
        return list(ex.map(one, jobs))


def facts(f):
    """what tells, without knowing the building, whether the drawing was understood: read by ask.senseless"""
    sh, O = f.sh, np.asarray(f.outline.exterior.coords)[:, :2] @ f.sh.R                   # upright on the sheet, metres
    size = np.ptp(O, axis=0)
    page = np.array(sh.raw.get("size") or (0, 0), float) / sh.per_m
    X, E, r = sh.arcs, sh.lines, []                            # quarter circles with the leaf drawn from the hinge to one end: doors, whatever the scale says
    for x, y, q, a0, a1 in X[(X[:, 4] - X[:, 3] > 78) & (X[:, 4] - X[:, 3] < 114)][:600] if len(X) and len(E) else []:
        for a in (a0, a1):
            e = np.array([x + q * np.cos(np.radians(a)), y + q * np.sin(np.radians(a))])
            if min((np.hypot(*(E[:, :2] - (x, y)).T) + np.hypot(*(E[:, 2:] - e).T)).min(), (np.hypot(*(E[:, 2:] - (x, y)).T) + np.hypot(*(E[:, :2] - e).T)).min()) < .16 * q:
                r.append(q)
                break
    r = np.sort(r)
    n = [int(((r > v / 1.2) & (r < v * 1.2)).sum()) for v in r]
    span = [0.0, 0.0]                                          # the longest printed dimensions along and across the building
    for q in sh.dims:
        d = np.abs(np.array(q["b"]) - q["a"])
        k = int(d[1] > d[0])
        if d[1 - k] < .02 * d[k]:
            span[k] = max(span[k], float(d[k]))
    box_ = np.ptp(np.asarray(f.outline.exterior.coords), axis=0)
    return dict(swings=len(mass.swings(sh)), held=sum(d["left"] is not None or d["right"] is not None or bool(d.get("glass")) for d in f.D), doors=len(f.D), closed=round(float(getattr(f, "score", 1)), 2),
                page=round(float((size / np.maximum(page, 1e-6)).min()), 3), size=[round(float(v), 2) for v in box_], span=[round(v, 2) for v in span],
                leaf=[round(float(np.median(r[(r > r[int(np.argmax(n))] / 1.2) & (r < r[int(np.argmax(n))] * 1.2)])), 3), max(n)] if len(n) and max(n) >= 5 else None)


def choose(sheets, building):
    """which sheet shows which storey: {level: sheet record}; the later one wins only if it is surer"""
    out = {}
    for s in sheets:
        if s.get("kind") != "plan" or not s.get("level") or not s.get("draw"):
            continue
        o = out.get(s["level"])
        if o is None or (s.get("sure", 0), s.get("scale_sure", 0)) > (o.get("sure", 0), o.get("scale_sure", 0)):
            out[s["level"]] = s
    return dict(sorted(out.items(), key=lambda q: units.order(q[0])))


def twice(sheets, pick):
    """questions: another drawing of about the same size says that it is the same storey"""
    def size(s):
        with gzip.open(ROOT / s["draw"], "rt") as f:
            L = json.load(f)["lines"]
        return sorted(np.ptp(np.percentile(np.array(L, float)[:, :4].reshape(-1, 2) / (s.get("per_m") or 1), (5, 95), axis=0), axis=0)) if L else [0, 0]
    line = lambda s: {"file": s["file"], "page": s.get("page"), **({"part": s["part"]} if s.get("part") else {}), "kind": "ignore"}
    out = []
    for s in sheets:
        o = pick.get(s.get("level"))
        if s.get("kind") != "plan" or not s.get("draw") or o is None or o is s:
            continue
        if all(.7 < (a + .1) / (b + .1) < 1.4 for a, b in zip(size(s), size(o))):
            a, b = (f"'{q.get('title') or ''}' ({q['sheet']})" for q in (o, s))
            out.append(dict(level=s["level"], what=f"{s['level']} is drawn twice: {a} and {b}; taken: {o['sheet']}. Is that the right one?", assumed=o["sheet"], sure=.5, weight=7,
                            answer="building.json: \"sheets\": " + json.dumps([line(s)], ensure_ascii=False) + "; if the other one is right: " + json.dumps([line(o)], ensure_ascii=False)))
    return out


def plan_stage(only=None, say=print):
    t0 = time.time()
    B = read(ROOT / "building.json", {})
    S = read(WORK / "sheets.json", None)
    if S is None:
        raise SystemExit("work/sheets.json is missing: run the stage `read` first")
    items, bad = correct.load(ROOT / "corrections.json")
    scale = {q["sheet"]: float(q["per_m"]) for q in items if q["op"] == "scale"}
    pick = choose(S["sheets"], B)
    if only:
        pick = {k: v for k, v in pick.items() if k in only}
    use, asks, no_scale = {}, twice(S["sheets"], pick), []
    for lv, s in pick.items():
        k = scale.get(s["sheet"]) or s.get("per_m")
        (use.__setitem__(lv, (s, k)) if k else no_scale.append((lv, s)))
    if not use:
        print(f"no plan with a known scale among {len(S['sheets'])} sheets: corrections.json: " + '{"op": "scale", "sheet": "…", "per_m": …}')
        return 3
    dump(WORK / "openings.json", lists.read(ROOT / s["draw"] for s in S["sheets"] if s.get("draw") and (ROOT / s["draw"]).exists()))
    first = max(units.order("L00"), min(map(units.order, use)))                    # the lowest storey that is drawn, if the entrance floor is not
    jobs = {lv: (str(ROOT / s["draw"]), s.get("turn") or 0, k, units.order(lv) > first, None, None) for lv, (s, k) in use.items()}
    F = dict(zip(jobs, many(list(jobs.values()))))
    lost = [(lv, use[lv][0], *f.lost) for lv, f in F.items() if getattr(f, "lost", None)]
    if len(lost) == len(F):
        import report
        return report.lost(lost, say)
    for lv, s, why, trace in lost:                            # a storey that cannot be read is a question, the others go on
        if trace:
            (WORK / f"recognise_{lv}.err").write_text(trace, encoding="utf-8")
        say(f"{lv}: {s['sheet']}: {why}: left out")
        top = s.get("role") == "roof"
        asks.append(dict(key=f"lost {lv}", level=lv, what=f"no plan could be made of {s['sheet']} ({lv}{', the roof' if top else ''}): {why}", assumed="a flat roof over the storey below" if top else "the building has no such storey",
                         sure=.3 if top else 0.0, weight=9, stop=not top, answer="a clearer drawing of it in input/, best the PDF or DXF of the drawing program with nothing else on the page" + ("" if top else '; if it may be left out: corrections.json {"level": "%s", "op": "accept"}' % lv)))
        for d in (F, use, jobs):
            d.pop(lv)
    for lv, f in F.items():
        say(f"{lv}: {f.sh.name}: {len(f.walls)} walls, {len(f.D)} doors, {len(f.lifts)} lifts, {len(f.stairs)} stairs, {len(f.regions)} areas, {f.outline.area:.0f} m2 ({f.time['all']} s)")
    # one frame for all
    sure = {lv: 1.0 if s["sheet"] in scale else s.get("scale_sure", .5) for lv, (s, k) in use.items()}
    role = {lv: s.get("role") for lv, (s, k) in use.items()}
    P, ref, info = floors.align(F, sure, say)
    along = floors.askew(F, P)                                # a house with two directions: every page of it is read along the same one
    if along:
        for lv, near in along.items():
            jobs[lv] = (*jobs[lv][:4], near, None)
        for lv, f in zip(along, many([jobs[lv] for lv in along])):
            if getattr(f, "lost", None):
                jobs[lv], along[lv] = (*jobs[lv][:4], None, None), None
            else:
                say(f"  {lv} again, along the walls that most of the other storeys run along: {len(f.walls)} walls, {len(f.D)} doors")
                F[lv] = f
        P, ref, info = floors.align(F, sure, say)
    # what goes through the building and is missing on one storey is looked for again there
    more, odd = floors.through(F, P, role)
    if more:
        for lv, f in zip(more, many([(*jobs[lv][:-1], h) for lv, h in more.items()])):
            if not getattr(f, "lost", None):
                n = [len(h) for h in more[lv].values()]
                say(f"  {lv} again: {n[0]} lifts, {n[1]} flights of stairs, {n[2]} columns that other storeys show at places where this one has walls")
                F[lv] = f
    axis = (B.get("place") or {}).get("axis")
    G, turned = floors.frame_of(F, P, role, axis)
    pose = {lv: G.after(p) for lv, p in P.items()}
    for q in items:                                            # shift: moves a storey after everything else
        if q["op"] == "shift":
            for lv in pose:
                if q["level"] in ("*", lv):
                    a = np.radians(float(q.get("turn") or 0))
                    R = np.array([[np.cos(a), -np.sin(a)], [np.sin(a), np.cos(a)]]) if a else np.eye(2)
                    pose[lv] = floors.Pose(R, q.get("by") or (0, 0)).after(pose[lv])
    # a roof is drawn again over the outline of the storey below, now that its place is known
    roofs = {}
    for lv in F:
        low = [i for i in F if units.order(i) < units.order(lv) and role[i] != "roof"]
        if role[lv] == "roof" and low:
            q = pose[max(low, key=units.order)](np.asarray(F[max(low, key=units.order)].outline.exterior.coords)[:-1])
            roofs[lv] = ((q - pose[lv].t) @ pose[lv].R) / pose[lv].k
    for lv, f in zip(roofs, many([(*jobs[lv][:-1], {"under": q}) for lv, q in roofs.items()])):
        if getattr(f, "lost", None):
            asks.append(dict(level=lv, what=f"the roof on {use[lv][0]['sheet']} could not be read: {f.lost[0]}", assumed="taken as a storey like the others", sure=.3, weight=3, answer="a clearer drawing of the roof in input/"))
        else:
            F[lv] = f
    # compass
    place = B.get("place") or {}
    to_plan = lambda lv, deg: (deg + F[lv].sh.turn + np.degrees(np.arctan2(pose[lv].R[1, 0], pose[lv].R[0, 0]))) % 360      # a direction on the sheet in the frame of the building
    north = [(use[lv][0]["north"].get("sure", .5), to_plan(lv, use[lv][0]["north"]["deg"])) for lv in use if use[lv][0].get("north")]
    bearing = place.get("bearing")
    if bearing is None or "place.bearing" in (B.get("assumed") or []):       # nothing said, nothing drawn: up on the sheet is north
        bearing = round(to_plan(min(use, key=units.order), 90) % 360, 1)
    if north and not place.get("fixed"):
        bearing = round(max(north)[1] % 360, 1)                  # north at angle a in the plan: +x points to compass direction a
    if not north and not place.get("fixed"):
        if not any("north" in q["what"] for q in S.get("ask") or []):      # the reader asks it already
            asks.append(dict(level=None, what="where is north? no north arrow was found", assumed=f"+x of the plan points to {bearing} degrees", sure=.3, weight=4, answer='building.json: "place": {"bearing": …, "fixed": true}'))
    side = lambda v: SIDES[int(round(((bearing - np.degrees(np.arctan2(v[1], v[0]))) % 360) / 45)) % 8]
    # corrections in the frame that the drawings gave: recognised again where the drawing itself changes
    reg = {"lift": Places(lambda i: f"E{i + 1}"), "stairs": Places(lambda i: f"{chr(65 + i % 26)}-stairs", 2.2)}
    applies = {lv: [lv] + [i for i in use[lv][0].get("applies_to") or [] if i != lv] for lv in use}
    seats(F, pose, reg)
    plans, done = {}, {}

    tall = heights_of(B, use, applies)
    low = min((i for lv in use for i in applies[lv]), key=units.order)

    def make(lv, f, name=None, app=None):
        p = Plan(f, pose[lv].k * pose[lv].R, pose[lv].t, name or lv, app or applies[lv], side, reg, None if role[lv] == "roof" else tall.get(name or lv), low in (app or applies[lv]))
        return p, p.build()
    draft = {}
    for lv, f in F.items():
        draft[lv] = make(lv, f)
    work = []
    for lv in F:
        mine = [q for q in items if q["op"] not in ("scale", "shift", "accept") and (q.get("level") in ("*", lv) or q.get("sheet") == use[lv][0]["sheet"])]
        work.append((lv, lv, applies[lv], mine))
        for other in applies[lv][1:]:                            # a storey that shares the drawing but has lines of its own gets a plan of its own
            own = [q for q in items if q["op"] not in ("scale", "shift", "accept") and q.get("level") == other]
            if own:
                work[-1] = (lv, lv, [i for i in work[-1][2] if i != other], mine)
                work.append((lv, other, [other], [q for q in mine if q.get("level") == "*"] + own))
    again, jobs2 = [], []
    none = dict(lifts=[], flights=[], columns=[])
    for src, name, app, mine in work:
        e, d = correct.edits(mine, draft[src][1], pose[src]) if mine else (None, [])
        done.setdefault(name, []).extend(d)
        redo = e and any(e.values())
        again.append((src, name, app, mine, redo))
        if redo:
            jobs2.append((*jobs[src][:-1], {**e, "under": roofs[src]} if src in roofs else {**e, **more.get(src, none)}))
    R2 = iter(many(jobs2)) if jobs2 else iter(())
    keepers = {}
    for src, name, app, mine, redo in again:
        f = next(R2) if redo else F[src]
        p, d = make(src, f, name, app) if redo or name != src or app != applies[src] else draft[src]
        if mine:
            done[name] += correct.finish(mine, d)
        plans[name], keepers[name] = d, (p, f, src)
    floors.overruns(plans, {lv: role[keepers[lv][2]] for lv in plans})
    floors.climbs(plans, {lv: role[keepers[lv][2]] for lv in plans})
    for lv, d, at in floors.flush(plans):
        asks.append(dict(key="flush", level=lv, what=f"the outer wall of {lv} is drawn {100 * d:.0f} cm beside the one below: is that a ledge?", many="{n} outer walls are drawn a few centimetres beside those below ({on}): are these ledges?", at=at,
                         assumed="no, they stand flush", sure=.7, weight=1, short=f"{100 * d:.0f} cm", answer="nothing if they stand flush"))
    floors.recessed(plans)
    for lv, d in plans.items():
        s, k = use[keepers[lv][2]]
        layouts(lv, d, keepers[lv][0].layouts)
        d["source"].update(sheet=s["sheet"], title=s.get("title"), pose=[round(float(v), 8) for v in (*(pose[keepers[lv][2]].k * pose[keepers[lv][2]].R).ravel(), *pose[keepers[lv][2]].t)], **({"along": round(along[keepers[lv][2]], 6)} if along.get(keepers[lv][2]) is not None else {}))
        dump(ROOT / "data/plan" / f"{lv}.json", d)
    L, q = units.levels(B, read(WORK / "heights.json", {}), {k: d["applies_to"] for k, d in plans.items()}, [dict(use[keepers[k][2]][0], level=k, applies_to=d["applies_to"]) for k, d in plans.items()])
    asks += q
    for lv, m2, drawn in units.fronts(L, plans):
        if not drawn:
            asks.append(dict(key=f"open below {lv}", level=lv, what=f"{lv} stands back from the storey below: what is on the {m2:.0f} m2 of roof there?", assumed="a terrace with paving and a glass balustrade", sure=.6, weight=2, answer="nothing if that will do"))
    dump(ROOT / "data/levels.json", L)
    O = units.offices(L, plans)
    (ROOT / "data/offices.json").write_text(json.dumps(O, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")
    lat, lon = place.get("lat"), place.get("lon")
    dump(ROOT / "data/frames.json", {"units": "m", "building_frame": {"origin": "lower left corner of the box around all outlines, finished ground floor", "x_bearing_deg": bearing, "y_bearing_deg": round((bearing - 90) % 360, 2), **({"from": "north arrow"} if north else {})},
                                    "origin_local_EN": [0, 0], "local_EN_origin": {"lat": lat, "lon": lon}, "plan_pixels": {"raster": "none", "base_page": None, "origin_px": [0, 0], "m_per_px": 0.01}, "three_world": "X=x, Y=z, Z=-y"}, True)
    if not any(l["role"] == "roof" and l["plan"] in plans for l in L["levels"]):       # it needs the files above
        r = subprocess.run([sys.executable, str(Path(__file__).resolve().parent.parent / "shell/rooftop.py")], capture_output=True, text=True)
        if r.returncode:
            raise SystemExit("the roof by rule could not be made: " + r.stderr.strip()[-600:])
        top = json.loads(r.stdout.strip().splitlines()[-1])["roof"]
        say(f"{top}: no drawing of the roof, made by rule")
        if not any(str(q.get("key", "")).startswith("lost") and "the roof" in q["what"] for q in asks) and not any(s.get("role") == "roof" for _, s in no_scale):      # its drawing could not be used: that question is there already
            asks.append(dict(key="no roof", level=top, what="no drawing shows the roof", assumed="flat, a parapet of 1.1 m, houses above the stairs and lifts, plant behind a screen, solar panels", sure=.5, weight=3,
                             answer='a plan of the roof in input/, or building.json: "style": {"roof": {"plant": true, "terrace": false, "pv": true}}; nothing if this will do'))
    for lv, s in no_scale:
        asks.append(dict(level=lv, what=f"{s['sheet']} has no scale, it was left out", assumed=None, sure=0, weight=9, answer=f'corrections.json: {{"level": "*", "op": "scale", "sheet": "{s["sheet"]}", "per_m": …}}'))
    lines = lambda lv: pose[keepers[lv][2]](keepers[lv][1].sh.lines.reshape(-1, 2)).reshape(-1, 4)
    short = floors.cut_short(plans, {lv: (lambda lv=lv: lines(lv)) for lv in plans}, {lv: role[keepers[lv][2]] for lv in plans})
    rep = dict(ref=ref, turned=turned, bearing=bearing, north=bool(north or place.get("fixed")), align={k: v for k, v in info.items()}, asks=asks, bad=bad, done=done,
               floors={lv: dict(asks=[{**a, "at": None if a["at"] is None else [round(float(v), 2) for v in pose[keepers[lv][2]](a["at"])]} for a in keepers[lv][1].asks + getattr(keepers[lv][0], "asks", [])], time=keepers[lv][1].time, facts={**facts(keepers[lv][1]), "short": short.get(lv, [])}) for lv in plans}, accepted=sorted({q["level"] for q in items if q["op"] == "accept"}), seconds=round(time.time() - t0, 1))
    dump(WORK / "recognise.json", rep, True)
    say(f"{len(plans)} plans, {len(O)} offices, {time.time() - t0:.0f} s")
    return 0


def heights_of(B, use, applies):
    """{storey: height} as far as the section or building.json say it"""
    L, _ = units.levels(B, read(WORK / "heights.json", {}), applies, [dict(use[lv][0], level=lv, applies_to=applies[lv]) for lv in use])
    return {l["id"]: l["h"] for l in L["levels"]}


def layouts(lv, d, drawn):
    """the partitions drawn inside offices: layout `plan` of data/layouts/<plan>.json; what the fit-out stage added to offices that are still there stays"""
    f = ROOT / "data/layouts" / f"{lv}.json"
    old, new = read(f, {}), {}
    for r in d["rooms"]:
        if r["kind"] == "office":
            new[r["id"]] = {"plan": drawn.get(r["id"]) or {"walls": [], "doors": [], "items": [], "zones": []}, **{k: v for k, v in (old.get(r["id"]) or {}).items() if k != "plan"}}
        elif r["id"] in old:
            new[r["id"]] = old[r["id"]]                           # furniture of lobbies, shops and shared rooms comes from the fit-out alone
    if new:
        dump(f, new)
    elif f.exists():
        f.unlink()


LETTER = str.maketrans("אבגדהוזחטי", "ABCDEFGHIJ")


def sign(t):
    """the letter or number of a stair or a lift in its name: 'STAIRS A', 'מדרגות ב', 'מעלית 2' """
    for x in (t["en"], t["he"]) if t else ():
        m = re.search(r"(?:^|[\s.#-])([A-Za-zא-י]|\d{1,2})\W*$", x)
        if m:
            return m.group(1).upper().translate(LETTER)
    return None


def seats(F, pose, reg):
    """lifts and stairs get their names in one go: those on the drawing first, then in reading order of the storey with most of them"""
    def lifts(f):
        T = [t for t in f.labels if t["kind"] == "lift"]
        return [(l["c"], sign(min((t for t in T if l["car"].buffer(.4).contains(Point(t["at"]))), key=lambda t: np.hypot(*(np.array(t["at"]) - l["c"])), default=None))) for l in f.lifts]

    def stairs(f):
        return [(r["poly"].centroid.coords[0], sign(next((t for t in r["labels"] if t["kind"] == "stairs"), None))) for r in f.regions if r["stairs"]]
    for key, get, form in (("lift", lifts, lambda x: f"E{x}"), ("stairs", stairs, lambda x: f"{x}-stairs")):
        L = {lv: [(pose[lv](c), x) for c, x in get(f)] for lv, f in F.items()}
        for lv in sorted(L, key=lambda i: -len(L[i])):
            for p, x in sorted((q for q in L[lv] if q[1]), key=lambda q: q[1]):
                reg[key](p, form(x))
        for lv in sorted(L, key=lambda i: -len(L[i])):
            for p, _ in sorted(L[lv], key=lambda q: (round(q[0][0] / 3), round(q[0][1], 1))):
                reg[key](p)


def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("--check", action="store_true")
    a.add_argument("--only", nargs="*")
    a = a.parse_args()
    if OWN:
        raise SystemExit("STATUS has plans measured by hand, they are not written over: set SHOWCASE_ROOT to the folder of a building")
    if a.check:
        import report
        return report.stage()
    return plan_stage(a.only)


if __name__ == "__main__":
    sys.exit(main())
