#!/usr/bin/env python3
"""Stage `fitout`: furniture of the common rooms, layouts of all offices with furniture and partitions, from data/plan, data/offices.json and what the drawing already gave (data/layouts).

    SHOWCASE_ROOT=buildings/<id> python3 status/pipeline/fitout/run.py [--level L02] [--jobs 3] [--tries 6] [--list | --only NAME]
One step per drawn storey (floor:<plan>), each a process of its own that needs no other one; the stage `shell` has to be done. Exit code 0 = fine, 1 = a step failed.

Order inside a storey: common rooms (commons.py) -> layouts to choose from (options.py, a second and third round for what found no place) -> drawn ones: furniture for
partitions that are drawn without (drawn.py), plants and small things for drawn furniture (options_extras.py)
-> the storey once more with furniture and lamps that fit all this (building/interior.py) -> partitions (partitions.py) -> everything rests on its table and touches its wall (options_merge.py)."""
import argparse, json, os, subprocess, sys, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
HERE = Path(__file__).resolve().parent; sys.path[:0] = [str(HERE.parent / "shell"), str(HERE)]
from plans import OWN, ROOT, WORK, levels, plans, read  # noqa: E402
KINDS = ("open", "exec", "clinic", "studio", "shell")


BROKEN, LOST = [], {"commons.py": "the furniture of lobbies, corridors, toilets and utility rooms", "options.py": "some of the furniture to choose from", "drawn.py": "the furniture for the drawn partitions", "options_extras.py": "plants and small things", "interior.py": "the storey with its walls, floors and lamps", "partitions.py": "the partitions inside the offices", "options_merge.py": "the list of layouts"}


def call(name, cmd, tail=6, must=False):
    """one script; if it fails the storey goes on without its result (plain rooms, fewer layouts) and says so, unless nothing could stand without it"""
    t = time.time(); r = subprocess.run([sys.executable, str(HERE.parent / cmd[0]), *cmd[1:]], capture_output=True, text=True); L = r.stdout.strip().splitlines()
    print(f"[{name}] {cmd[0].split('/')[-1]} {' '.join(cmd[1:])}: {time.time() - t:.1f} s{'' if r.returncode == 0 else ' FAILED'}\n" + "".join(f"  {q}\n" for q in (L[-tail:] if tail else []) + (r.stderr.strip().splitlines()[-25:] if r.returncode else [])), end="", flush=True)
    if r.returncode and must: raise SystemExit(1)
    if r.returncode: BROKEN.append(cmd[0].split("/")[-1])
    return L


def missing(plan):
    """offices without one of the layouts -> [(number of the office, layout)]"""
    O = [o["id"] for o in read("data/offices.json", []) if o["id"].startswith(plan + "-")]; have = {k: read(f"data/layouts.d/{plan}_{k}.json", {}) for k in KINDS}
    return [(o.split("-", 1)[1], k) for o in O for k in KINDS if o not in have[k]]


def floor(plan, tries, jobs):
    n = f"floor:{plan}"; offices = any(o["id"].startswith(plan + "-") for o in read("data/offices.json", []))
    call(n, ["fitout/commons.py", plan], 30)
    if offices:
        for k in KINDS:                                                                           # made for other walls: away with it
            f = ROOT / f"data/layouts.d/{plan}_{k}.json"; f.exists() and f.unlink()
        call(n, ["fitout/options.py", plan, "--tries", str(tries), "--jobs", str(jobs)], 0)
        for seed in (1, 2):
            for no, k in missing(plan): call(n, ["fitout/options.py", plan, "--office", no, "--layout", k, "--tries", str(tries * 2 * seed), "--jobs", str(jobs), "--seed", str(seed)], 4)
        D = [v["plan"] for k, v in read(f"data/layouts/{plan}.json", {}).items() if k.startswith(plan + "-") and (v or {}).get("plan")]
        if any(p.get("walls") and (not p.get("items") or p.get("by") == "rules") for p in D): call(n, ["fitout/drawn.py", plan, "--jobs", str(jobs)], 12)
        if any(p.get("items") and p.get("by") != "rules" for p in D): call(n, ["fitout/options_extras.py", plan], 0)
    call(n, ["building/interior.py", "--level", plan], 8, must=not (ROOT / f"assets/geo/bld_{plan}.glb").exists())
    if offices: call(n, ["fitout/partitions.py", plan, "--force"], 6)
    call(n, ["fitout/options_merge.py", plan], 3); left = missing(plan) if offices else []
    f = WORK / f"fitout_{plan}.json"; f.parent.mkdir(parents=True, exist_ok=True); f.write_text(json.dumps({"plan": plan, "missing": left, "failed": BROKEN}))
    ask = WORK / f"fitout_{plan}/ask.json"; ask.parent.mkdir(exist_ok=True); ask.write_text(json.dumps([dict(id=f"fitout_{plan}-{b[:-3]}", level=plan, what=f"{LOST.get(b, b)} could not be made anew ({b} failed)", at=None, assumed="the storey goes on without, or with what the last run left", sure=.1, answer=f"the reason is in work/log/fitout_floor_{plan}.log") for b in dict.fromkeys(BROKEN)], ensure_ascii=False) + "\n")
    if BROKEN: print(f"[{n}] ! went on without: " + ", ".join(dict.fromkeys(BROKEN)))
    if left: print(f"[{n}] no layout found: " + ", ".join(f"{plan}-{a} {b}" for a, b in left))


def main():
    a = argparse.ArgumentParser(); a.add_argument("--level"); a.add_argument("--only"); a.add_argument("--list", action="store_true"); a.add_argument("--jobs", type=int, default=3); a.add_argument("--tries", type=int, default=6); a = a.parse_args()
    if OWN: sys.exit("SHOWCASE_ROOT is not set: the layouts of STATUS are made by options.py and partitions.py")
    S = [p for p in plans("ground", "office", "basement") if not a.level or any(a.level in (l["id"], l["plan"]) and l["plan"] == p for l in levels())]
    if a.list: print("\n".join(f"floor:{p}" for p in S)); return 0
    if a.only:
        if a.only[6:] not in S: sys.exit(f"no step {a.only}; there are: {' '.join('floor:' + p for p in S)}")
        t = time.time(); floor(a.only[6:], a.tries, a.jobs if "--jobs" in sys.argv else 1); print(f"[{a.only}] done in {time.time() - t:.0f} s"); return 0
    t = time.time()
    with ThreadPoolExecutor(max(1, a.jobs)) as X: bad = sum(X.map(lambda p: subprocess.run([sys.executable, __file__, "--only", f"floor:{p}", "--tries", str(a.tries)]).returncode != 0, S))
    print(f"fitout: {len(S)} storeys in {time.time() - t:.0f} s" + (f", {bad} FAILED" if bad else "")); return 1 if bad else 0


if __name__ == "__main__": sys.exit(main())
