"""Storey heights from the level marks of sections, elevations and plans -> work/heights.json."""
import math
import re

import numpy as np

import titles

SCHEMA = "heights/1"
TALL = 9.                                                  # metres above the last floor that a roof with its stairs, lifts and machines can reach


def fit(marks):
    """marks [{"z", "at"}] of one drawing -> (per_m, y of z = 0, marks that lie on that line) from heights on paper, or None"""
    M = [(m["z"], m["at"][1]) for m in marks]
    best = None
    for i, (z0, y0) in enumerate(M):
        for z1, y1 in M[i + 1:]:
            if abs(z1 - z0) < .8 or (y1 - y0) * (z1 - z0) <= 0:
                continue
            k = (y1 - y0) / (z1 - z0)
            c = y0 - k * z0
            on = [j for j, (z, y) in enumerate(M) if abs(y - c - k * z) < .22 * k]
            zs = {round(M[j][0], 2) for j in on}
            sc = len(zs) + .01 * len(on)
            if len(zs) >= 3 and (best is None or sc > best[0]):
                best = (sc, on)
    if not best:
        return None
    on = best[1]
    z, y = np.array([M[j][0] for j in on]), np.array([M[j][1] for j in on])
    k, c = np.polyfit(z, y, 1)
    return float(k), float(c), on


def names(D):
    """[(floor words, y, x, text)] of a section or elevation: 'קומה 1', 'Level 2', 'גג'"""
    out = []
    for t in D.texts:
        f = titles.floors(t["s"])
        if f and len(t["s"]) < 40 and len(f["floors"]) <= 1:
            out.append((f, t["at"][1], t["at"][0], t["s"]))
    return out


def table(D, marks):
    """one section or elevation -> [{"n": number of the floor or 'roof', "z", "s", "at", "why"}]: the floor level of every storey"""
    f = fit(marks)
    if not f:
        return [], None
    k, c, on = f
    M = sorted((marks[j] for j in on), key=lambda m: m["z"])
    levels = []
    for m in M:                                           # one entry per height
        if levels and abs(m["z"] - levels[-1]["z"]) < .02:
            levels[-1]["n_marks"] += 1
        else:
            levels.append({**m, "n_marks": 1})
    N = names(D)
    if not N:
        return [], (k, c)
    # a name stands beside the mark of its floor or in the room above it; which of the two fits all names better?
    best = None
    for mode in ("beside", "above"):
        got, err = {}, 0.0
        for fl, y, x, s in N:
            z = (y - c) / k
            key = "roof" if fl["role"] == "roof" else "mezzanine" if fl["role"] == "mezzanine" else fl["floors"][0] if fl["floors"] else None
            if key is None:
                continue
            if mode == "beside":
                m = min(levels, key=lambda q: abs(q["z"] - z))
                e = abs(m["z"] - z)
            else:
                low = [q for q in levels if q["z"] <= z + .1]
                if not low:
                    continue
                m = max(low, key=lambda q: q["z"])
                e = max(0.0, z - m["z"] - 3.2) + .25
            if key not in got or e < got[key][1]:
                got[key] = (m, e, s)
        for key in [n for n, v in got.items() if any(o != n and w[0]["z"] == v[0]["z"] and w[1] < v[1] for o, w in got.items())]:
            del got[key]                                  # two names at one mark: the mark of the farther one could not be read
        zs = sorted((9999 if n == "roof" else n, v[0]["z"]) for n, v in got.items() if n != "mezzanine")
        up = all(a[1] < b[1] - 1.5 for a, b in zip(zs, zs[1:]))
        err = sum(min(v[1], 3) for v in got.values()) / max(len(got), 1) + (0 if up else 5)
        if got and (best is None or err < best[0] - 1e-9):
            best = (err, got, mode, up)
    if not best or not best[3]:
        return [], (k, c)
    return [{"n": n, "z": m["z"], "s": m["s"], "at": m["at"], "why": f"{'beside' if best[2] == 'beside' else 'under'} '{s}'"} for n, (m, e, s) in best[1].items()], (k, c)


def of_plan(D, marks):
    """the floor level written in a plan: the mark that is written most often, then the highest one"""
    if not marks:
        return None
    zs = {}
    for m in marks:
        zs.setdefault(round(m["z"], 2), []).append(m)
    z = max(zs, key=lambda v: (len(zs[v]), v))
    return zs[z][0], len(zs[z]) / len(marks), len(marks)


def settle(sheets, building, drawings):
    """all sheets together -> heights/1"""
    L, marks, ask = {}, [], []
    ids = {}                                              # number of a floor -> level id
    for s in sheets:
        if s["kind"] == "plan":
            for i in s["applies_to"]:
                n = "roof" if s["role"] == "roof" else int(re.sub(r"\D", "", i) or 0) * (-1 if i.startswith("B") else 1)
                ids[n] = i
    for s in sheets:
        for m in s.get("marks", ()):
            marks.append({"sheet": s["sheet"], "z": m["z"], "s": m["s"], "at": m["at"]})
        D = drawings.get(s["sheet"])
        if s["kind"] in ("section", "elevation") and s.get("marks") and D is not None:
            T, line = table(D, s["marks"])
            for t in T:
                i = ids.get(t["n"]) or ("L%02d" % t["n"] if isinstance(t["n"], int) and t["n"] >= 0 else "B%02d" % -t["n"] if isinstance(t["n"], int) else None)
                if i is None and t["n"] == "roof":
                    i = "roof"
                if i:
                    L.setdefault(i, []).append({"z": t["z"], "sheet": s["sheet"], "s": t["s"], "at": t["at"], "why": t["why"], "w": 1.0 if s["kind"] == "section" else .9})
        elif s["kind"] == "plan" and s.get("marks") and len(s["applies_to"]) == 1:
            own = [m for m in s["marks"] if not m.get("floors")]              # "±0.00 = floor of the ground floor" is a note, on every sheet
            r = of_plan(D, own or s["marks"])
            if r:
                m, share, n = r
                L.setdefault(s["applies_to"][0], []).append({"z": m["z"], "sheet": s["sheet"], "s": m["s"], "at": m["at"], "why": "level written in the plan", "w": .8 * share ** .5})
    out = []
    for i, c in L.items():
        by = {}
        for q in c:
            by.setdefault(round(q["z"], 2), []).append(q)
        z = max(by, key=lambda v: sum(q["w"] for q in by[v]))
        good = by[z]
        sure = min(.98, 1 - math.prod(1 - .8 * q["w"] for q in good))
        if len(by) > 1:
            sure *= .75
            ask.append({"level": i, "what": "different floor levels are written: " + ", ".join(f"{v:+.2f} ({by[v][0]['sheet']})" for v in sorted(by)), "assumed": z, "sure": round(sure, 2)})
        out.append({"id": i, "z": z, "h": None, "sure": round(sure, 2), "from": [{k: q[k] for k in ("sheet", "s", "at", "why")} for q in good]})
    out.sort(key=lambda v: v["z"])
    order = [v["id"] for v in out if v["id"] != "roof"]
    if order != sorted(order, key=lambda i: (i[0] != "B", int(re.sub(r"\D", "", i) or 0) * (-1 if i[0] == "B" else 1))):
        ask.append({"what": "the heights do not grow with the floors: " + ", ".join(f"{v['id']} {v['z']:+.2f}" for v in out), "assumed": None, "sure": .2})
    known = {v["id"]: v for v in out}
    for a, b in zip(out, out[1:]):
        na, nb = (int(re.sub(r"\D", "", v["id"]) or 99) for v in (a, b))
        steps = nb - na if a["id"][0] == b["id"][0] == "L" and nb > na else 1
        d = b["z"] - a["z"]
        if steps == 1:
            a["h"] = round(d, 3)
        else:                                             # floors in between that nothing is written about: even steps
            a["h"] = round(d / steps, 3)
            for j in range(1, steps):
                i = f"L{na + j:02d}"
                if i not in known:
                    out.append({"id": i, "z": round(a["z"] + d * j / steps, 3), "h": round(d / steps, 3), "sure": .6, "from": [], "why": f"evenly between {a['id']} and {b['id']}"})
            ask.append({"what": f"no level is written for the floors between {a['id']} and {b['id']}", "assumed": f"storeys of {d / steps:.2f} m", "sure": .6})
    out.sort(key=lambda v: v["z"])
    fronts = {s["sheet"] for s in sheets if s["kind"] in ("section", "elevation")}
    top = max((m["z"] for m in marks if (m["sheet"] in fronts or not fronts) and (not out or m["z"] <= out[-1]["z"] + TALL)), default=None)      # what stands higher is no part of the house: a height above the sea, a neighbour, a mast
    if out and top is not None and top > out[-1]["z"] + .3:
        out[-1]["h"] = round(top - out[-1]["z"], 3)
        out[-1]["top"] = top
    for v in out:
        if v["h"] is not None and not 2.2 <= v["h"] <= 9 and v is not out[-1]:
            ask.append({"level": v["id"], "what": f"a storey of {v['h']:.2f} m is unusual", "assumed": v["h"], "sure": .4})
    missing = [i for i in sorted(set(ids.values())) if i not in {v["id"] for v in out}]
    if missing and (out or any(s["kind"] in ("section", "elevation") for s in sheets)):
        ask.append({"what": "no height found for " + ", ".join(missing), "assumed": "values of building.json", "sure": .3})
    elif not out:
        ask.append({"what": "no section, elevation or level mark gives the storey heights", "assumed": "values of building.json", "sure": .3})
    return {"schema": SCHEMA, "levels": out, "top": top, "marks": marks, "ask": ask}
