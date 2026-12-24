#!/usr/bin/env python3
"""options_merge - puts the office options into data/layouts/Lxx.json.

    python3 options_merge.py [L04 ...]          default: every floor that has sources

HOW THE FILES SURVIVE A REBUILD.  data/layouts/Lxx.json belongs to the plans team: their builders write it from scratch with the layout "plan"
(partitions and furniture as drawn).  The office options are therefore never edited there.  Their sources are

    data/layouts.d/Lxx_<layout>.json    { "<office id>": { walls, doors, items, zones, stats } }      layout = open exec clinic studio shell
    data/layouts.d/Lxx_extras.json      { "<office id>": { extras: [items], stats } }                 dressing of the drawn layout "plan"
    data/layouts.d/L01_plan.json        floor 1 only (the brochure draws no furniture there): the medical centre

all written by options.py.  merge() copies them into data/layouts/Lxx.json and touches nothing but the keys named above: "plan" keeps every wall, door,
item and zone of the plans team, it only gets the two additional keys "extras" (never mixed into "items": the check against the brochure reads those) and
"stats".  plantools.save_plan() calls merge() after each plan build, options.py after each run; running it again changes nothing.  The file is replaced in
one step (temporary file + rename) because the app and other builders read it at any time, and a plan that was written meanwhile is read again."""
import json, math, os, sys
from pathlib import Path

DATA = Path(__file__).resolve().parents[2] / "data"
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
        if k in OPTIONS or k == "extras" or (k == "plan" and level == "L01"):
            out[k] = {o: v for o, v in json.loads(f.read_text(encoding="utf-8")).items() if not o.startswith("_")}
    return out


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
        for o, v in D.items():
            p = v.get("plan") if isinstance(v, dict) else None
            if isinstance(p, dict) and o != "common" and "plan" not in S:
                p = v["plan"] = {a: b for a, b in p.items() if a not in ("extras", "stats")}
                p.update({a: b for a, b in S["extras"].get(o, {}).items() if a in ("extras", "stats")})
    rank = {k: i for i, k in enumerate(ORDER)}
    return {o: dict(sorted(v.items(), key=lambda e: rank.get(e[0], 99))) if isinstance(v, dict) and o != "common" else v
            for o, v in sorted(D.items(), key=lambda e: e[0] == "common")}


def merge(level):
    """merge the sources of one floor into data/layouts/<level>.json -> True if the file changed"""
    S, f = sources(level), DATA / f"layouts/{level}.json"
    if not S:
        return False
    stamp = lambda: (lambda s: (s.st_mtime_ns, s.st_size))(f.stat()) if f.exists() else None
    for _ in range(6):
        was = stamp()
        text = dumps(combine(json.loads(f.read_text(encoding="utf-8")) if was else {}, S))
        if stamp() == was:                                     # otherwise a plan builder wrote in between: read it again
            return write(f, text)
    raise RuntimeError(f"{f.name} changes all the time")


if __name__ == "__main__":
    for lv in sys.argv[1:] or sorted({f.name.split("_")[0] for f in SRC.glob("L*_*.json")}):
        print(lv, "merged" if merge(lv) else "unchanged")
