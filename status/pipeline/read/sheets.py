"""What each sheet is: kind, floors, title, scale, north; levels of the whole set; heights of the storeys."""
import math
import re
from pathlib import Path

import heights as hts
import north
import scale
import titles
import words
from drawing import Drawing

SCHEMA = "sheets/1"


def empty(sheet, file, page):
    return {"sheet": sheet, "file": file, "page": page, "part": None, "kind": "ignore", "title": None, "level": None, "applies_to": [],
            "floors": [], "role": None, "printed": [[], None], "scale": None, "per_m": None, "scale_sure": 0.0, "turn": 0, "turned": 0, "north": None, "source": None, "sure": 0.0,
            "why": [], "ask": [], "draw": None, "image": None}


def describe(D, path, said, per_m, opt):
    """one drawing -> its entry; sets the scale of D"""
    marks = levels_in(D)
    line = hts.fit(marks)
    if line:
        D.meta["levels_vote"] = (line[0], len({m["z"] for m in (marks[i] for i in line[2])}))
    page, part = D.meta.get("page"), D.meta.get("part")
    s = empty(D.sheet, D.meta["file"], page)
    s["part"], s["source"], s["turned"] = part, D.source, D.meta.get("turn", 0)
    u = next((said[k] for k in ((path.name, page, part), (path.name, page, None), (path.name, None, None)) if k in said), {})
    s["turn"] = u.get("turn") or 0                        # still to do; what the reader did itself stands in "turned"
    pts = path.suffix.lower() == ".pdf" or bool(D.meta.get("paper"))       # one unit = one point of paper
    user = per_m.get(D.sheet)
    if not user and u.get("scale") and pts:
        user = scale.PT_M / float(u["scale"])
    if u.get("per_m"):
        user = float(u["per_m"])
    s["ask"] += scale.find(D, user, pts, D.meta.get("units_vote"), D.meta.get("ratio_hint"))
    s["per_m"], s["scale"], s["scale_sure"] = D.per_m, D.scale["ratio"], D.scale["confidence"]
    if D.meta.get("note"):
        s["why"].append(D.meta["note"])
    if D.meta.get("outlines"):
        (s["ask"] if "no OCR" in D.meta["outlines"] else s["why"]).append(D.meta["outlines"])
    if D.source != "vector" and not D.texts and not D.meta.get("ocr"):
        s["ask"].append("this sheet is a picture and no OCR is installed: names, numbers and dimensions in it are not read")
    # ---- title, floors, kind
    s["units"] = "ft" if scale.feet(D) else "m"
    T = D.meta.pop("titles", None) or titles.titles(D, path.stem, D.meta.get("outline", ""))
    T = [t for t in T if t["score"] > .9]
    best = next((t for t in T if t["floors"] and t["kind"] == "plan"), None)
    plan = next((t for t in T if t["kind"] == "plan"), None)
    named = next((t for t in T if t["kind"] != "plan" and t["score"] > (plan["score"] - .6 if plan else 0)), None)
    kind_, sure, why = None, .3, s["why"]
    doors = D.scale.get("doors", {}).get("count", 0)
    if named and doors >= 5 and len(marks) < 3 and (named["kind"] in ("section", "elevation") or titles.beside(named["s"])) and named["score"] < 4:
        why.append(f"'{named['s']}' stands on it, but {doors} door swings are drawn")
        named = None                                      # a legend or the name of a department on a plan
    if named and (not plan or named["score"] >= plan["score"] or len(marks) >= 3 and doors < 4):
        kind_, sure, top = named["kind"], min(.95, .55 + .1 * named["score"]), named
    elif best:
        kind_, sure, top = "plan", min(.97, .55 + .12 * best["score"]), best
    elif plan:
        kind_, sure, top = "plan", min(.8, .4 + .1 * plan["score"]), plan
    else:
        top = None
    if top:
        why.append(f"title '{top['s']}' ({top['why']})" + ("" if top["floors"] or kind_ != "plan" else ", it names no floor"))
    content, cwhy = by_content(D, marks, doors)
    if kind_ is None:
        kind_, sure = content or "ignore", (.75 if doors >= 8 else .5) if content else .3
        why.append(cwhy)
        if not content and len(D.lines) > 800:
            s["ask"].append("what is this? Nothing on it says so, it is left out")
    elif content and content != kind_ and kind_ != "ignore":
        if kind_ == "plan" and content == "section" and not best:
            kind_ = content
        sure *= .8
        why.append("but " + cwhy)
    if D.meta.get("pictures") == "photo" and len(D.lines) + len(D.arcs) < 400:
        kind_, sure, best = "ignore", .8, None
        why.append("a photograph or a rendering, no drawing")
    f = best["floors"] if best and kind_ == "plan" else None
    if f:
        s["floors"], s["role"] = f["floors"], f["role"]
        s["typical"] = f["typical"]
    s["printed"] = [list(s["floors"]), s["role"]]
    s["title"] = top["s"] if top else None
    s["kind"], s["sure"], s["why"] = kind_, round(sure, 2), [w for w in why if w]
    if kind_ == "plan" and not f:
        s["ask"].append("which floor is this? no title names one")
        s["sure"] = min(s["sure"], .4)
    s["marks"] = marks
    hint = D.meta.pop("north_hint", None)
    if kind_ in ("plan", "site"):
        s["north"] = north.find(D)
        if hint and (not s["north"] or s["north"]["sure"] < .6 * hint["sure"]):       # the arrow of the whole sheet, not beside this drawing
            s["north"] = {**hint, "sure": round(.85 * hint["sure"], 2), "why": hint["why"] + "; one arrow for the whole sheet", "at": None}
    for k in ("kind", "level", "applies_to"):
        if u.get(k) not in (None, [], ""):
            s[k] = u[k]
            s["sure"] = 1.0
            s.setdefault("said", []).append(k)
    if s.get("said"):
        s["why"].append("building.json says " + ", ".join(s["said"]))
        s["ask"] = [a for a in s["ask"] if not a.startswith("which floor")]
    return s


def by_content(D, marks, doors):
    """kind from what is drawn when no title says it"""
    if len(marks) >= 3 and doors < 4:
        x, y = [m["at"][0] for m in marks], [m["at"][1] for m in marks]
        order = sorted(marks, key=lambda m: m["at"][1])
        up = all(a["z"] <= b["z"] + .01 for a, b in zip(order, order[1:]))
        if up and max(y) - min(y) > .5 * (max(x) - min(x)):
            return "section", f"{len(marks)} level marks above each other and no door swings"
    if doors >= 3:
        return "plan", f"{doors} door swings are drawn"
    if len(D.lines) + len(D.fills) < 60:
        return "ignore", "hardly any lines"
    return None, "neither title nor doors nor level marks"


# ------------------------------------------------------------------------------------------------ level marks
def levels_in(D):
    """level marks '+3.60' of a drawing: [{"z", "s", "at", "name"}]; `name` = floor words beside the mark"""
    out = []
    for t in D.texts:
        z = words.level_mark(t["s"])
        if z is None or abs(z) > 400:
            continue
        out.append({"z": round(z, 3), "s": t["s"], "at": [round(v, 3) for v in t["at"]], "h": t["h"]})
    if out:
        names = [(t, titles.floors(t["s"])) for t in D.texts]
        names = [(t, f) for t, f in names if f]
        for m in out:
            f = titles.floors(re.sub(r"[+\-±]\s*\d+[.,]\d+", " ", m["s"]))
            if not f:
                near = [(abs(t["at"][1] - m["at"][1]) + .05 * abs(t["at"][0] - m["at"][0]), t, f) for t, f in names if abs(t["at"][1] - m["at"][1]) < 3 * m["h"]]
                f = min(near, key=lambda n: n[0])[2] if near else None
            m["floors"] = f
            del m["h"]
    return out


# ------------------------------------------------------------------------------------------------ the whole set
def level_id(n):
    return f"L{n:02d}" if n >= 0 else f"B{-n:02d}"


def settle(found, building, notes):
    """floors of all sheets together -> ids of levels, questions"""
    ask = []
    P = [s for s in found if s["kind"] == "plan"]
    for s in P:                                           # begin with what is printed: the other sheets may have changed since the last run
        s.setdefault("printed", [list(s["floors"]), s["role"]])
        s["floors"], s["role"] = list(s["printed"][0]), s["printed"][1]
        for k in ("guessed", "copy_of"):
            s.pop(k, None)
    if P and sum(s.get("units") == "ft" for s in P) * 2 > len(P) and not any(s["role"] == "ground" for s in P) and any(1 in s["floors"] for s in P):
        for s in P:                                       # from here on 0 is the ground floor whatever the sheets call it
            s["floors"] = [n - 1 if n > 0 else n for n in s["floors"]]
            s["role"] = "ground" if s["floors"] == [0] else s["role"]
        ask.append({"what": "is the first floor the ground floor, as usual in drawings with feet and inches?", "assumed": "yes", "sure": .8})
    given = {lv.get("id"): lv for lv in building.get("levels") or ()} if isinstance(building.get("levels"), list) else {}
    nums = sorted({n for s in P for n in s["floors"]})
    ground = any(s["role"] == "ground" for s in P)
    if nums and not ground and min([n for n in nums if n >= 0] or [0]) == 1:
        ask.append({"what": "no sheet is called ground floor: is floor 1 the ground floor or the first one above it?", "assumed": "the first one above it", "sure": .6})
    top = max([n for n in nums if n >= 0], default=None)
    roof_id = next((i for i, lv in given.items() if lv.get("role") == "roof"), None)
    typical = [s for s in P if s.get("typical") and not s["floors"]]
    if typical:                                           # "typical floor" without numbers: the floors no other sheet shows
        have = {n for s in P for n in s["floors"]}
        count = len([1 for lv in given.values() if lv.get("role") == "office"]) or None
        want = [int(re.sub(r"\D", "", i)) for i, lv in given.items() if lv.get("role") == "office" and re.fullmatch(r"L\d+", i)] if count else []
        free = [n for n in want if n not in have] or [n for n in range(1, (top or 0) + 1) if n not in have]
        for s in typical:
            s["floors"] = free or [(top or 0) + 1]
            s["sure"] = min(s["sure"], .6)
            s["ask"].append("typical floor without numbers: taken for " + ", ".join(level_id(n) for n in s["floors"]))
        top = max([n for s in P for n in s["floors"] if n >= 0], default=top)
    bare = [s for s in P if not s["floors"] and not s["role"] and not s.get("typical") and not s.get("said")]
    have = {n for s in P for n in s["floors"]}
    for s in bare:                                        # sheets that name no floor: in the order of the pages, from below
        n = 0 if 0 not in have and not have else next(k for k in range(1, 99) if k not in have)
        have.add(n)
        s["floors"], s["guessed"] = [n], True
        s["role"] = "ground" if n == 0 else None
        s["ask"] = [a for a in s["ask"] if not a.startswith("which floor")] + [f"which floor is this? No title names one, taken for {level_id(n)}" + (" (the ground floor)" if n == 0 else "")]
    top = max([n for n in have if n >= 0], default=top)
    for s in P:
        if "applies_to" in s.get("said", ()) or "level" in s.get("said", ()):
            s["applies_to"] = s["applies_to"] or [s["level"]]
            s["level"] = s["level"] or s["applies_to"][0]
            continue
        if s["role"] == "roof":
            s["applies_to"] = [roof_id or level_id((top if top is not None else 0) + 1)]
        elif s["role"] == "mezzanine":
            s["applies_to"] = ["M00"]
        else:
            s["applies_to"] = [level_id(n) for n in s["floors"]]
        s["level"] = s["applies_to"][0] if s["applies_to"] else None
    seen = {}
    for s in P:                                           # two sheets for one floor: the surer one counts, the other stays as a copy
        for i in list(s["applies_to"]):
            o = seen.get(i)
            if o is None or s["sure"] * (.5 + s["scale_sure"]) > o["sure"] * (.5 + o["scale_sure"]) + 1e-9:
                seen[i] = s
    for s in P:
        for i in s["applies_to"]:
            if seen[i] is not s:
                s.setdefault("copy_of", {})[i] = seen[i]["sheet"]
    nums = sorted(have)
    n = [k for k in range(min([0] + nums), (top or 0) + 1)] if nums else []
    lost = [level_id(k) for k in n if level_id(k) not in seen]
    if lost:
        ask.append({"what": "no plan shows " + ", ".join(lost), "assumed": "built like the nearest floor", "sure": .3})
    if P and not any(s["north"] and s["north"]["sure"] >= .5 for s in found):
        deg = (building.get("place") or {}).get("bearing")
        ask.append({"what": "where is north? no north arrow was found", "assumed": f"building.json: the plan's +x axis looks to {deg:g} degrees" if deg is not None else "up on the sheet",
                    "sure": .5 if deg is not None else .2})
    for s in found:
        for a in s["ask"]:
            ask.append({"sheet": s["sheet"], "what": a, "assumed": s["level"] if a.startswith(("which floor", "typical")) else s["scale"] or s["per_m"], "sure": s["sure"] if a.startswith("which") else s["scale_sure"]})
    for m in notes:
        ask.append({"sheet": m["file"], "what": m["problem"], "assumed": None, "sure": 0.0})
    return {"schema": SCHEMA, "sheets": found, "levels": sorted(seen), "ask": ask}


def blocking(found, notes):
    """what must be answered before anything can be built: [sentence]"""
    P = [s for s in found if s["kind"] == "plan"]
    out = []
    if not P:
        out.append("no sheet of input/ was recognised as a floor plan" + (": " + "; ".join(f"{m['file']} {m['problem']}" for m in notes) if notes else
                   ': name one in building.json, "sheets": [{"file": "input/x.pdf", "page": 1, "kind": "plan", "level": "L00"}]'))
    for s in P:
        if s["applies_to"] and not s.get("copy_of") and s["scale_sure"] < .45:
            out.append(f"{s['sheet']} ({', '.join(s['applies_to'])}): the scale is not known" + (f", 1:{s['scale']:g} is a guess" if s["scale"] else "")
                       + f'. Write it into building.json, "sheets": [{{"file": "{s["file"]}", "page": {s["page"] or "null"}, "scale": 100}}], or the length of something on the drawing into corrections.json (op "scale", per_m)')
    return out


def heights(found, building, root):
    need = [s for s in found if s.get("marks") and s["draw"]]
    return hts.settle(found, building, {s["sheet"]: Drawing.load(root / s["draw"]) for s in need})


__all__ = ["describe", "settle", "blocking", "heights", "empty", "math", "Path"]
