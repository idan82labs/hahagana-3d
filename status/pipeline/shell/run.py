#!/usr/bin/env python3
"""Stage `shell`: storeys, façades, ground floor, roof from data/plan, data/levels.json and building.json.

    SHOWCASE_ROOT=buildings/<id> python3 status/pipeline/shell/run.py [--level L02] [--jobs 3] [--list | --only NAME]
Every step is a process of its own and needs no other one: facade:<name>, floor:<plan>, exterior, roof, models (furniture that carries the mark of STATUS in the library, without it), notes (what had to be taken by rule, as open questions). Exit code 0 = fine, 1 = a step failed."""
import argparse, os, subprocess, sys, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
HERE = Path(__file__).resolve().parent; sys.path.insert(0, str(HERE))
from plans import OWN, ROOT, levels, plans  # noqa: E402


def steps(level=None):
    from facade import facades
    keep = lambda L: not level or any(l["id"] == level or l["plan"] == level for l in L); S = {}
    for n, L in facades().items(): keep(L) and S.setdefault(f"facade:{n}", ["shell/facade.py", n])
    if keep([l for l in levels() if l["role"] in ("ground", "roof")]): S["exterior"] = ["shell/exterior.py"]
    if keep([l for l in levels() if l["role"] == "roof"]): S["roof"] = ["shell/roof.py"]
    if not level: S["models"] = ["shell/brand.py"]; S["notes"] = ["shell/notes.py"]
    for p in plans("ground", "office", "basement"): keep([l for l in levels() if l["plan"] == p]) and S.setdefault(f"floor:{p}", ["building/interior.py", "--level", p])
    return S


def run(name, cmd):
    t = time.time(); r = subprocess.run([sys.executable, str(HERE.parent / cmd[0]), *cmd[1:]], capture_output=True, text=True, env=os.environ)
    print(f"[{name}] {time.time() - t:.1f} s{'' if r.returncode == 0 else ' FAILED'}\n" + "".join(f"  {q}\n" for q in (r.stdout + (r.stderr if r.returncode else "")).strip().splitlines()[-40 if r.returncode else -14:]), end="", flush=True); return r.returncode


def main():
    a = argparse.ArgumentParser(); a.add_argument("--level"); a.add_argument("--only"); a.add_argument("--list", action="store_true"); a.add_argument("--jobs", type=int, default=3); a = a.parse_args()
    if OWN: sys.exit("SHOWCASE_ROOT is not set: STATUS has scripts of its own for its envelope, ground floor and roof")
    S = steps(a.level)
    if a.list: print("\n".join(S)); return 0
    if a.only:
        if a.only not in S: sys.exit(f"no step {a.only}; there are: {' '.join(S)}")
        S = {a.only: S[a.only]}
    t = time.time()
    with ThreadPoolExecutor(max(1, a.jobs)) as X: bad = sum(X.map(lambda q: run(*q) != 0, S.items()))
    G = ROOT / "assets/geo"; print(f"shell: {len(S)} steps in {time.time() - t:.0f} s, {sum(f.stat().st_size for f in G.glob('bld_*.glb')) / 1e6:.1f} MB in {G}" + (f", {bad} FAILED" if bad else "")); return 1 if bad else 0


if __name__ == "__main__": sys.exit(main())
