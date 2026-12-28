#!/usr/bin/env python3
"""options_merge - puts the office options into data/layouts/Lxx.json.

    python3 options_merge.py [L04 ...]          default: every floor that has sources

HOW THE FILES SURVIVE A REBUILD.  data/layouts/Lxx.json belongs to the plans team: their builders write it from scratch with the layout "plan"
(partitions and furniture as drawn).  The office options are therefore never edited there.  Their sources are

    data/layouts.d/Lxx_<layout>.json    { "<office id>": { walls, doors, items, zones, stats } }      layout = open exec clinic studio shell
    data/layouts.d/Lxx_extras.json      { "<office id>": { for, extras: [items] } }                   dressing of the drawn layout "plan"; `for` is the
                                        fingerprint of the drawing it was made for: when the plans team changes an office, merge() dresses that office
                                        again (options_extras.py, about a second), so that no plant ends up in a moved cupboard
    data/layouts.d/L01_plan.json        floor 1 only (the brochure draws no furniture there): the medical centre
    data/layouts.d/Lxx_rooms.json, Lxx_drawn.json    other buildings only: common rooms (commons.py), furniture for drawn partitions (drawn.py)

all written by options.py.  merge() copies them into data/layouts/Lxx.json and touches nothing but the keys named above: "plan" keeps every wall, door,
item and zone of the plans team, it only gets the two additional keys "extras" (never mixed into "items": the check against the brochure reads those) and
"stats" (counted anew from the drawing at every merge).  plantools.save_plan() calls merge() after each plan build, options.py after each run; running it again changes nothing.  The file is replaced in
one step (temporary file + rename) because the app and other builders read it at any time, and a plan that was written meanwhile is read again.
Last step: options_settle.py, what stands on a table touches it and what hangs on a wall touches the wall."""
import hashlib, json, math, os, sys
from pathlib import Path

import options_settle
from options_settle import OWN, ROOT

DATA = ROOT / "data"
SRC = DATA / "layouts.d"
OPTIONS = ("open", "exec", "clinic", "studio", "shell")
ORDER = ("plan",) + OPTIONS


def _r3(v):
    if isinstance(v, bool) or v is None or isinstance(v, (int, str)):
        return v
    if isinstance(v, dict):
        return {k: _r3(x) for k, x in v.items()}
    if isinstance(v, (list, tuple)):
        return [_r3(x) for x in v]
    v = round(float(v), 3)
    if not math.isfinite(v):
        raise ValueError("a coordinate is not a number")
    return int(v) if v == int(v) else v


def dumps(P):
    """same text as plantools.save_plan(): metres with 3 decimals, one entry per line"""
    js = lambda v: json.dumps(v, ensure_ascii=False, separators=(", ", ":"))

    def block(v, ind):
        if isinstance(v, list) and v and isinstance(v[0], dict):
            return "[\n" + ",\n".join(ind + " " + js(e) for e in v) + "\n" + ind + "]"
        if isinstance(v, dict) and any(isinstance(x, (dict, list)) and len(js(x)) > 150 for x in v.values()):
            return "{\n" + ",\n".join(f'{ind} "{k}": {block(x, ind + " ")}' for k, x in v.items()) + "\n" + ind + "}"
        return js(v)
    P = _r3(P)
    return "{\n" + ",\n".join(f' "{k}": {block(v, " ")}' for k, v in P.items()) + "\n}\n"


def write(path, text):
    """replace a file in one step; an unchanged file keeps its date"""
    path = Path(path)
    if path.exists() and path.read_text(encoding="utf-8") == text:
        return False
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    try:
        tmp.write_text(text, encoding="utf-8")
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)
    return True


def sources(level):
    """{layout: {office: ...}} of a floor, "extras" included; empty when nobody has made options for it"""
    out = {}
    for f in sorted(SRC.glob(f"{level}_*.json")):
        k = f.stem.split("_", 1)[1]
        if k in OPTIONS or k == "extras" or (k == "plan" and OWN and level == "L01") or (k in ("rooms", "drawn") and not OWN):
            out[k] = {o: v for o, v in json.loads(f.read_text(encoding="utf-8")).items() if not o.startswith("_")}
    return out


def fingerprint(plan):
    """of the drawn partitions, doors and furniture of one office, as drawn: not as settled (options_settle.py)"""
    def drawn(i):
        w = i.get("from")
        return i if w is None else {**{k: v for k, v in i.items() if k != "from"}, "p": w[:2], **({"z": w[2]} if len(w) > 2 else {})}
    plan = {**plan, "items": [drawn(i) for i in plan.get("items", [])]}
    return hashlib.sha1(json.dumps(_r3([plan.get(k, []) for k in ("walls", "doors", "items")]), sort_keys=True).encode()).hexdigest()[:12]


def numbers(items, zones, area):
    """the figures the interface shows, counted like src/ui/data.js; zones = [(kind, polygon)]"""
    n = lambda *k: sum(i["id"].startswith(k) for i in items)
    desks, seats, treat = n("desk_bench", "desk_exec", "desk_sitstand"), n("chair_meeting", "bar_stool"), n("exam_bed", "dental_chair")
    z = {}
    for k, q in zones:
        if k != "open":
            z[k] = z.get(k, 0) + abs(sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(q, [*q[1:], q[0]]))) / 2
    z = {k: round(float(a), 1) for k, a in z.items()}
    rooms = sum(k in ("private", "meeting", "clinic") for k, _ in zones)
    return {"desks": desks, "seats": seats, "treat": treat, "rooms": rooms, "zones": z, **({"density": round(float(area) / desks, 1)} if desks > 2 else {})}


def combine(D, S):
    """D = content of data/layouts/Lxx.json, S = sources(): new content"""
    D = {o: dict(v) if isinstance(v, dict) else v for o, v in D.items()}
    for k in ORDER:                                            # the sources are complete: what is no longer in them goes
        if k in S:
            for o, v in D.items():
                if isinstance(v, dict) and o not in S[k]:
                    v.pop(k, None)
            for o, v in S[k].items():
                D.setdefault(o, {})[k] = v
    if "extras" in S:
        A = {o["id"]: o["area"] for o in json.loads((DATA / "offices.json").read_text(encoding="utf-8"))}
        for o, v in D.items():
            p = v.get("plan") if isinstance(v, dict) else None
            if isinstance(p, dict) and o != "common" and "plan" not in S:
                p = v["plan"] = {a: b for a, b in p.items() if a not in ("extras", "stats")}
                e = S["extras"].get(o, {})
                if e.get("for") == fingerprint(p):
                    p["extras"] = e["extras"]
                p["stats"] = numbers(p.get("items", []), [(z["kind"], z["poly"]) for z in p.get("zones", [])], A.get(o, 0))
    for o, v in S.get("rooms", {}).items():                    # common rooms (commons.py): complete ones where nothing is drawn, additions where something is
        p = (D.get(o) or {}).get("plan")
        if "items" in v and (not p or p.get("by") == "rules" or not p.get("items")):
            D[o] = {**(D.get(o) or {}), "plan": {"walls": [], "doors": [], "items": v["items"], "zones": [], **{k: p[k] for k in ("walls", "doors", "zones") if p and p.get(k)}, "by": "rules"}}
        elif "extras" in v and p:
            D[o]["plan"] = {**p, "extras": v["extras"]}
    for o, v in S.get("drawn", {}).items():                    # drawn partitions without furniture (drawn.py): walls and doors stay, the rest is made by rules
        p = (D.get(o) or {}).get("plan")
        if p and (p.get("by") == "rules" or not p.get("items")):
            D[o]["plan"] = {**p, **v, "by": "rules"}
    if not OWN:                                                # an office with nothing drawn in it has no layout "as planned"
        for v in D.values():
            if isinstance(v, dict) and isinstance(p := v.get("plan"), dict) and not any(p.get(k) for k in ("walls", "doors", "items")):
                v.pop("plan")
    rank = {k: i for i, k in enumerate(ORDER)}
    return {o: dict(sorted(v.items(), key=lambda e: rank.get(e[0], 99))) if isinstance(v, dict) and o != "common" else v
            for o, v in sorted(D.items(), key=lambda e: e[0] == "common")}


def stale(D, S):
    """offices whose drawing has changed since their extras were made"""
    return [o for o, e in S.get("extras", {}).items() if isinstance(D.get(o), dict) and "plan" in D[o] and e.get("for") != fingerprint(D[o]["plan"])]


def merge(level, dress=True):
    """merge the sources of one floor into data/layouts/<level>.json -> True if the file changed"""
    S, f = sources(level), DATA / f"layouts/{level}.json"
    if not S:
        return False
    stamp = lambda: (lambda s: (s.st_mtime_ns, s.st_size))(f.stat()) if f.exists() else None
    for _ in range(6):
        was = stamp()
        D = json.loads(f.read_text(encoding="utf-8")) if was else {}
        D2 = combine(D, S)
        options_settle.settle(level, D2, fresh=[k for k in S if k != "extras"])
        text = dumps(D2)
        if stamp() == was:                                     # otherwise a plan builder wrote in between: read it again
            done, old = write(f, text), stale(D, S) if dress else []
            if old:
                try:
                    import options_extras
                    options_extras.run(level, [o.split("-", 1)[1] for o in old])          # calls merge(level, dress=False)
                except Exception as e:
                    print(f"WARNING: {level}: extras of {', '.join(old)} left out, run options_extras.py {level}: {e!r}", file=sys.stderr)
            return done or bool(old)
    raise RuntimeError(f"{f.name} changes all the time")


if __name__ == "__main__":
    for lv in sys.argv[1:] or sorted({f.name.split("_")[0] for f in SRC.glob("[BLM][0-9]*_*.json")}):
        print(lv, "merged" if merge(lv) else "unchanged")
