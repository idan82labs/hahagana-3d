#!/usr/bin/env python3
"""Build interior texture sets. usage: status/tools/heavy python3 status/pipeline/textures/int/make.py <set> [<set> ...] | --all | --list
Env: CLEVEL (ETC1S effort, 2 draft / 4 final), NOENC=1 (PNG previews only), TEXOUT (staging folder instead of assets/tex), SCRATCH, TEXCACHE."""
import importlib, inspect, json, os, sys, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import texkit, sources
G = {}
for m in ("sets_stone", "sets_wood", "sets_textile", "sets_surface"):
    if (texkit.HERE / f"{m}.py").exists():
        mod = importlib.import_module(m); G.update({k: f for k, f in inspect.getmembers(mod, inspect.isfunction) if f.__module__ == m and not k.startswith("_")})
if __name__ == "__main__":
    a = sys.argv[1:]
    if not a or a == ["--list"]: print(" ".join(sorted(G))); sys.exit()
    if os.environ.get("NOENC"): _p = texkit.pack; [setattr(sys.modules[m], "pack", lambda *x, **k: _p(*x, **{**k, "encode": False})) for m in list(sys.modules) if m.startswith("sets_")]
    names = sorted(G) if a == ["--all"] else a; cr = texkit.HERE / "credits_used.json"
    for n in names:
        sources.USED.clear(); t = time.time(); G[n](); 
        j = json.loads(cr.read_text()) if cr.exists() else {}; j[n] = [dict(v) for v in sources.USED.values()]; cr.write_text(json.dumps(j, indent=1, sort_keys=True))
