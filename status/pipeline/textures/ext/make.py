#!/usr/bin/env python3
"""Build exterior texture sets: status/tools/heavy python3 status/pipeline/textures/ext/make.py <set> [...] | --all | --list
DRAFT=1 writes PNG drafts only ($SCRATCH/textures_ext/out/<set>) and a draft table for matview --png; a later run without DRAFT encodes these approved drafts,
as long as the code of the generator is the same (--fresh: compute again, e.g. after a change in texkit.py). JOBS = encoder threads, TEXRES = working resolution.
<set>:normal or <set>:albedo+arh encodes single maps of an approved draft (steps of a few seconds on a busy machine)."""
import importlib, inspect, json, os, sys, time, zlib
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import cc0
from materials import publish
from texkit import OUT, encode_draft
G = {}
for m in ("gen_paving", "gen_ground", "gen_walls", "gen_metal", "gen_roof"):
    if (Path(__file__).parent / f"{m}.py").exists(): mod = importlib.import_module(m); G.update({k: f for k, f in inspect.getmembers(mod, inspect.isfunction) if f.__module__ == m and not k.startswith("_")})
def sig(n): m = sys.modules[G[n].__module__]; return zlib.crc32("".join(inspect.getsource(f) for f in [G[n]] + [f for k, f in inspect.getmembers(m, inspect.isfunction) if k.startswith("_") and f.__module__ == m.__name__]).encode())


if __name__ == "__main__":
    fresh = "--fresh" in sys.argv; a = [x for x in sys.argv[1:] if x != "--fresh"]; draft = bool(os.environ.get("DRAFT"))
    if not a or a == ["--list"]: print(" ".join(G)); sys.exit()
    for n in (list(G) if a == ["--all"] else a):
        n, _, only = n.partition(":"); only = only.split("+") if only else None
        t = time.time(); f = OUT / n / "stats.json"
        if not draft and not fresh and f.exists() and json.loads(f.read_text()).get("src") == sig(n): encode_draft(n, only)
        elif only: sys.exit(f"{n}: no current draft")
        else:
            cc0.USED.clear(); G[n](); (OUT / n / "sources.json").write_text(json.dumps(list(cc0.USED.values()))); s = json.loads(f.read_text())
            if "TEXRES" not in os.environ: f.write_text(json.dumps(dict(s, src=sig(n))))
        r = publish(draft); print(f"  {time.time() - t:.0f} s | {r[:60]}", flush=True)          # colour factors change with the texture, so the table follows at once
