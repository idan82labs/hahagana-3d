"""Houses, garden walls and fences between 90 and 320 m -> assets/geo/site_mid.glb, data/instances/site_mid.json

python3 build_mid.py [only=id,id…] [out=path.glb]      input: data/site/objects.json (tier 2), data/frames.json, ground_model.py
Nodes: site/<id>/house, site/<id>/proxy (extras rt = proxy: closed boxes for the ray tracing scene).
"""
import json, os, sys, time

import numpy as np
from shapely.geometry import Polygon

from build_mid_lib import ROOT, Geo, save
from build_mid_house import House
from build_mid_blocks import KINDS
from build_mid_data import EXTRAS, RECIPES
from build_mid_special import MAKE, pieces

t0 = time.time(); arg = dict(a.split("=", 1) for a in sys.argv[1:] if "=" in a); O = json.load(open(ROOT / "data/site/objects.json")); only = set(arg["only"].split(",")) if "only" in arg else None
house = [b for b in O["buildings"] if b["tier"] == 2]; House.solid_list = [(b["id"], Polygon(b["poly"]).buffer(0), b.get("z_top", 5)) for b in O["buildings"] if b.get("arch") not in ("pergola",)]
nodes, inst, rows = [], {}, []
for b in house:
    if only and b["id"] not in only: continue
    r = dict(RECIPES.get(b["id"], {}), extras=EXTRAS.get(b["id"], ()))
    if r.get("skip"): continue
    parts = pieces(b); G, X, n = Geo(), Geo(), 0
    if parts: parts[0][1].setdefault("extras", r["extras"]); old = House.solid_list; House.solid_list = [q for q in old if q[0] != b["id"]] + [(p["id"], Polygon(p["poly"]).buffer(0), p["z_top"]) for p, _ in parts]
    for p, k in parts or [(b, r)]:
        s = House(p, k); s.geo, s.px = G, X; s.prepare(); (MAKE.get(p["id"]) or KINDS[p["arch"]])(s); s.solar(); n += len(s.inst)
        for a, i in s.inst: inst.setdefault(a, []).append(i)
    if parts: House.solid_list = old
    if s.level: G.plain(); X.plain()
    nodes.append((f"site/{b['id']}/house", {}, G)); nodes.append((f"site/{b['id']}/proxy", {"rt": "proxy"}, X)); rows.append((G.count(), X.count(), b["id"], b["arch"], b["dist"], n))
if not only or "fences" in only:
    try: from build_mid_fences import build_fences
    except ImportError: build_fences = None
    if build_fences:
        for name, extras, g, items in build_fences(O): nodes.append((name, extras, g)); rows.append((g.count(), 0, name, "fence", 0, len(items))); [inst.setdefault(a, []).append(i) for a, i in items]
out = arg.get("out", str(ROOT / "assets/geo/site_mid.glb")); st = save(out, nodes); V = sum(r[0] for r in rows); X = sum(r[1] for r in rows)
f = arg.get("inst", str(ROOT / "data/instances/site_mid.json")); lines = [f'{{"id":"{a}","p":[{i[0]},{i[1]}],"z":{i[2]},"rot":{i[3]},"s":{i[4]},"v":{i[5]}' + (f',"wd":[{i[6]},{i[7]}]' if len(i) > 6 else "") + "}" for a in sorted(inst) for i in inst[a]]
open(f, "w").write('{"schema":"status-instances/1",\n"frame":"B, z absolute",\n"asset":null,\n"items":[\n' + ",\n".join(lines) + "\n]}\n")
if "-v" in sys.argv: [print(*r) for r in sorted(rows, reverse=True)[:60]]
by = {}
for r in rows: q = by.setdefault(r[3], [0, 0, 0]); q[0] += 1; q[1] += r[0]; q[2] += r[1]
print(out, "nodes", st["nodes"], "| visible", V, "tris, proxies", X, "|", st["mb"], "MB |", {k: len(v) for k, v in inst.items()}, "|", by, "|", st["mats"], f"| {time.time() - t0:.1f} s")
