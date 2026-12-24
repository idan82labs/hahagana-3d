"""Builds assets/geo/site_near_civic.glb + data/instances/site_civic.json (and the catalogue assets, material tints).
    python3 build_near_civic.py [police fire amb t5 walls] [--out x.glb]     no names = everything"""
import importlib, json, sys, time
import build_near_civic_lib as lib
import build_near_civic_assets, build_near_civic_mats

MODS = ["police", "fire", "amb", "t5", "walls"]
if __name__ == "__main__":
    a = sys.argv[1:]; out = lib.ROOT / "assets/geo/site_near_civic.glb"; full = True
    if "--out" in a: i = a.index("--out"); out = a[i + 1]; del a[i:i + 2]
    names = a or MODS; full = not a; t = time.time()
    if full: build_near_civic_assets.build(); build_near_civic_mats.build()
    for n in names: importlib.import_module(f"build_near_civic_{n}").build(); print(f"{n:8s} {lib.K.tri_count():7d} tris  {len(lib.INST):4d} instances  {time.time() - t:5.1f} s")
    lib.tidy(lib.K); lib.K.save(out); I = {"schema": "status-instances/1", "frame": "B, z absolute", "asset": None, "items": lib.INST}
    s = json.dumps(I, separators=(",", ":")).replace("},{", "},\n{").replace('"items":[', '"items":[\n'); (lib.ROOT / "data/instances/site_civic.json" if full else lib.Path(str(out).replace(".glb", ".json"))).write_text(s)
    for k, q in lib.K.parts.items(): print(f"  {k:28s} {q.tri_count():7d}  {len([1 for b in q.b.values() if b['i']]):2d} mats {'proxy' if q.extras.get('rt') == 'proxy' else ''}")
