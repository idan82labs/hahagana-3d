#!/usr/bin/env python3
"""corrections - what was measured or corrected by hand after a floor plan had been generated.

    python3 pipeline/plan/corrections.py record DIR     DIR/plan/Lxx.json = raw output of the generators (PLAN_RAW=1 python3 pipeline/plan/L02_build.py ... in a copy of
                                                        this folder); everything in which data/plan/Lxx.json differs is written to corrections.json
    python3 pipeline/plan/corrections.py show           the list in words

data/plan/*.json is the authority: walls, doors and rooms there were checked against the brochure after they had been generated. plantools.save_plan() puts these
corrections into everything the generators write, so that a rebuild gives the checked floor and not the first draft of it.
Form of corrections.json: { "L02": { "walls[A-wcf-cub-5]": {the whole entry} | null = the entry goes, "notes_level": the whole value } }; entries without an id are
addressed by their place in the list ("dims[16]"). The furniture of an office as drawn (data/layouts) is treated in the same way: { "layouts/L02": { "L02-16": { "items[5]": ... } } };
its extras come from data/layouts.d and are put back by options_merge.py."""
import json, os, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent; FILE = HERE / "corrections.json"; DATA = HERE.parents[1] / "data/plan"
def ident(L): return isinstance(L, list) and bool(L) and all(isinstance(e, dict) for e in L)
def named(L): ids = [e.get("id") for e in L]; return all(ids) and len(set(ids)) == len(ids)


def same(a, b):
    if isinstance(a, dict) and isinstance(b, dict): return a.keys() == b.keys() and all(same(a[k], b[k]) for k in a)
    if isinstance(a, list) and isinstance(b, list): return len(a) == len(b) and all(same(x, y) for x, y in zip(a, b))
    return a == b or (type(a) in (int, float) and type(b) in (int, float) and abs(a - b) < 6e-4)


def differences(live, raw):
    out = {}
    for k in [*raw, *(k for k in live if k not in raw)]:
        a, b = live.get(k), raw.get(k)
        if same(a, b): continue
        if ident(a) and ident(b) and named(a) == named(b) and (named(a) or len(a) == len(b)):
            key = (lambda i, e: e["id"]) if named(a) else (lambda i, e: i); A, B = {key(i, e): e for i, e in enumerate(a)}, {key(i, e): e for i, e in enumerate(b)}
            for i in [*B, *(i for i in A if i not in B)]:
                if not same(A.get(i), B.get(i)): out[f"{k}[{i}]"] = A.get(i)
        else: out[k] = a
    return out


def apply(level, P):
    return P if os.environ.get("PLAN_RAW") or not FILE.exists() else patch(P, json.loads(FILE.read_text(encoding="utf-8")).get(level, {}))


def patch(P, changes):
    for path, v in changes.items():
        k, _, i = path.partition("["); i = i[:-1]
        if not i:
            if v is None: P.pop(k, None)
            else: P[k] = v
            continue
        L = P.get(k) or []; at = next((n for n, e in enumerate(L) if e.get("id") == i), None) if not L or named(L) else int(i)
        if at is None: P[k] = [*L, *([v] if v is not None else [])]
        else: P[k] = L[:at] + ([v] if v is not None else []) + L[at + 1:]
    return P


def drawn(L): return {o: v["plan"] for o, v in L.items() if isinstance(v, dict) and isinstance(v.get("plan"), dict)}


def apply_layout(level, L):
    if os.environ.get("PLAN_RAW") or not FILE.exists(): return L
    for o, c in json.loads(FILE.read_text(encoding="utf-8")).get(f"layouts/{level}", {}).items():
        if o in L: L[o] = {**L[o], "plan": patch(dict(L[o]["plan"]), c)}
    return L


def main(a):
    if a[:1] == ["record"]:
        out = {}
        for f in sorted((Path(a[1]) / "plan").glob("*.json")):
            if f.stem != "registration" and (DATA / f.name).exists() and (d := differences(json.loads((DATA / f.name).read_text(encoding="utf-8")), json.loads(f.read_text(encoding="utf-8")))): out[f.stem] = d
        for f in sorted((Path(a[1]) / "layouts").glob("*.json")):
            live, raw = [drawn(json.loads(p.read_text(encoding="utf-8"))) for p in (DATA.parent / "layouts" / f.name, f)]
            if d := {o: q for o in raw if o in live and (q := {k: v for k, v in differences(live[o], raw[o]).items() if k not in ("extras", "options")})}: out[f"layouts/{f.stem}"] = d
        FILE.write_text("{\n" + ",\n".join(f' "{l}": {{\n' + ",\n".join(f"  {json.dumps(k)}: {json.dumps(v, ensure_ascii=False, separators=(',', ':'))}" for k, v in d.items()) + "\n }" for l, d in out.items()) + "\n}\n", encoding="utf-8")
    for l, d in json.loads(FILE.read_text(encoding="utf-8")).items(): print(l, len(d), "corrections:", ", ".join(d))


if __name__ == "__main__": main(sys.argv[1:])
