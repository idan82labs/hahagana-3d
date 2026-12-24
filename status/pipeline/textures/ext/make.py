#!/usr/bin/env python3
"""Build exterior texture sets: status/tools/heavy python3 status/pipeline/textures/ext/make.py <set> [...] | --all | --list
DRAFT=1 writes PNG drafts only ($SCRATCH/textures_ext/out/<set>), JOBS = encoder threads."""
import importlib, inspect, json, sys, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import cc0
G = {}
for m in ("gen_paving", "gen_ground", "gen_walls", "gen_metal", "gen_roof"):
    if (Path(__file__).parent / f"{m}.py").exists(): mod = importlib.import_module(m); G.update({k: f for k, f in inspect.getmembers(mod, inspect.isfunction) if f.__module__ == m and not k.startswith("_")})
if __name__ == "__main__":
    a = sys.argv[1:]
    if not a or a == ["--list"]: print(" ".join(G)); sys.exit()
    for n in (list(G) if a == ["--all"] else a):
        cc0.USED.clear(); t = time.time(); G[n]()
        from texkit import OUT
        (OUT / n / "sources.json").write_text(json.dumps(list(cc0.USED.values()))); print(f"  {time.time() - t:.0f} s", flush=True)
