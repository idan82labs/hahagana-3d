#!/usr/bin/env python3
"""Build exterior texture sets: status/tools/heavy python3 status/pipeline/textures/ext/make.py <set> [...] | --all | --list
DRAFT=1 writes PNG drafts only ($SCRATCH/textures_ext/out/<set>) and a draft table for matview --png, JOBS = encoder threads."""
import importlib, inspect, json, os, sys, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import cc0
from materials import publish
from texkit import OUT
G = {}
for m in ("gen_paving", "gen_ground", "gen_walls", "gen_metal", "gen_roof"):
    if (Path(__file__).parent / f"{m}.py").exists(): mod = importlib.import_module(m); G.update({k: f for k, f in inspect.getmembers(mod, inspect.isfunction) if f.__module__ == m and not k.startswith("_")})
if __name__ == "__main__":
    a = sys.argv[1:]
    if not a or a == ["--list"]: print(" ".join(G)); sys.exit()
    for n in (list(G) if a == ["--all"] else a):
        cc0.USED.clear(); t = time.time(); G[n](); (OUT / n / "sources.json").write_text(json.dumps(list(cc0.USED.values())))
        r = publish(bool(os.environ.get("DRAFT"))); print(f"  {time.time() - t:.0f} s | {r[:60]}", flush=True)          # colour factors change with the texture, so the table follows at once
