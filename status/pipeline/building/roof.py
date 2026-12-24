#!/usr/bin/env python3
"""Roof garden (level L11): python3 status/pipeline/building/roof.py [--draft dir] [--if-changed]

  assets/geo/bld_L11.glb        absolute heights, deck = FFL of L11; nodes L11/slab floor walls ceiling glass frames trim stairs led equipment
  assets/geo/bld_roof_tree_*.glb    potted trees and the blossom tree, instanced assets with LOD0..LOD2
  data/instances/bld_L11.json   doors, lamps, furniture, planters, plants; z above the deck
  data/lights/L11.json          all luminaires for the light baker; z above the deck
  data/materials.d/bld_roof.json, data/gaps/bld_roof.json

Inputs: plan, photogrammetry, levels, furniture catalogue, roof_design.json (roof_data.py). Geometry: roof_parts.py, roof_shell.py, roof_fit.py."""
import argparse, json, math, sys, time
from collections import Counter
from pathlib import Path
import numpy as np
from shapely.geometry import LineString, Point, Polygon, box
from shapely.affinity import rotate, translate
from shapely.ops import unary_union

HERE = Path(__file__).resolve().parent; sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE.parent / "lib"))
import roof_data as rd  # noqa: E402
from roof_data import NOTES, PROBLEMS, ROOT, note, polys, problem  # noqa: E402
from roof_fit import Fit  # noqa: E402
from roof_materials import MATERIALS, TABLE  # noqa: E402
from roof_parts import G  # noqa: E402
from roof_shell import Shell  # noqa: E402
from roof_trees import add_wind  # noqa: E402

BUDGET = 180_000


class Roof(Shell, Fit):
    def __init__(s):
        s.D = rd.Data(); s.d = s.D.D; s.g = G(s.D.ffl); s.items, s.lamps, s.obst, s.missing, s.trunks = [], [], [], set(), {}; s.mats = {**TABLE, **MATERIALS}; s.stem_at = [t["p"] for t in s.d["trees"] if t.get("p")]

    def knits(s, id): e = (s.mats.get(id) or {}).get("emit"); return e["knits"] if e else 0.0
    def colour(s, id): e = (s.mats.get(id) or {}).get("emit"); return e["color"] if e else "#ffffff"

    def add(s, id, p, z=0.0, rot=0.0, sc=1.0, wd=None, part="furniture", ref=None):
        if not id.startswith("assets/") and not s.D.has(id): problem(f"asset {id} does not exist ({ref or part})")
        it = {"id": id, "p": [round(float(p[0]), 4), round(float(p[1]), 4)], "z": round(float(z), 4), "rot": round(float(rot) % 360, 2)}
        if abs(sc - 1) > 1e-6: it["s"] = round(float(sc), 4)
        if wd: it["wd"] = [round(float(q), 4) for q in wd]
        it.update(v=len(s.items) % 8, office=0, part=part); s.items.append(it); return it

    def lamp(s, c, z, size, klm, color, rot=0.0, kind="lamp", up=False, dirn=None):
        q = {"office": 0, "c": [round(float(c[0]), 3), round(float(c[1]), 3), round(float(z), 3)], "size": [round(float(v), 3) for v in size], "rot": round(float(rot) % 360, 2), "klm": round(float(klm), 3), "color": color, "kind": kind}
        if up or dirn: q["dir"] = dirn or [0, 0, 1]
        s.lamps.append(q)

    def strip_lamp(s, c, z, length, w, rot, klm_m, kind): s.lamp(c, z, (length, w), klm_m * length, s.colour("led_warm"), rot, kind)

    def build(s):
        for f in ("shapes", "build_blocks", "stair_heads", "build_slab", "build_deck", "build_balustrade", "build_canopies", "build_cladding", "build_screens", "build_tower_screen", "build_planters", "build_trees", "build_furniture", "build_festoon", "build_tech", "extra_items", "check"):
            t = time.time(); n = s.g.K.tri_count(); getattr(s, f)(); s.log = getattr(s, "log", []) + [f"{f} {s.g.K.tri_count() - n} tris {time.time() - t:.1f}s"]

    def extra_items(s):
        """objects of plan/L11.json and layouts/L11.json"""
        for src in (s.D.own, s.D.layout):
            for q in (src or {}).get("items", []):
                if "id" not in q or "p" not in q: problem(f"layout item without id or p: {json.dumps(q)[:80]}"); continue
                if any(i["id"] == q["id"] and math.dist(i["p"], q["p"][:2]) < .6 for i in s.items): continue
                s.add(q["id"], q["p"], z=q.get("z", 0), rot=q.get("rot", 0), wd=q.get("wd"), part="furniture", ref="layout")

    # ------------------------------------------------------------------ checks
    def foot_of(s, i):
        if i["id"].startswith("assets/"): return None
        c = s.D.cat[i["id"]]; b = c.get("bbox"); w, d = (i.get("wd") or c["size"][:2]); sc = i.get("s", 1); q = box(-w / 2, -d / 2, w / 2, d / 2)
        if i["id"].startswith(("parasol", "roof_table_low", "bar_stool")): q = Point(0, 0).buffer(.33 if i["id"].startswith("parasol") else w / 2, 6)
        return translate(rotate(Polygon([(x * sc, y * sc) for x, y in q.exterior.coords]), i["rot"], origin=(0, 0)), *i["p"])

    def check(s):
        T = s.g.K.tri_count(); s.report = {"tris": T}
        if T > BUDGET: problem(f"{T} triangles, budget {BUDGET}")
        F = [(i, s.foot_of(i)) for i in s.items if i["part"] in ("furniture", "planting", "lights") and i["z"] == 0]; F = [q for q in F if q[1] is not None]; ok = s.free.buffer(.012)
        for i, f in F:
            if not ok.contains(f): problem(f"{i['id']} at {i['p']} leaves the deck or cuts a wall ({f.difference(ok).area:.2f} m2)")
            for n, o in s.obst:
                if o.intersection(f).area > .004 and not (n.startswith("group") and i["part"] == "furniture" and "chair" in i["id"] and o.intersection(f).area < .05): problem(f"{i['id']} at {i['p']} stands in {n}")
        for a in range(len(F)):
            for b in range(a + 1, len(F)):
                (i, f), (j, h) = F[a], F[b]
                if f.intersects(h):
                    v = f.intersection(h).area; seat = {i["id"], j["id"]}
                    if v > .004 and not (any("parasol" in q for q in seat) and any("table" in q or "dining" in q for q in seat)) and not (v < .06 and any("chair" in q or "stool" in q for q in seat) and any("table" in q or "bar" in q for q in seat)): problem(f"{i['id']} {i['p']} and {j['id']} {j['p']} overlap ({v:.3f} m2)")
        obst = unary_union([o for _, o in s.obst] + [f for _, f in F]); free = s.free.difference(obst.buffer(.4)); parts = sorted(polys(free), key=lambda q: -q.area); reach = sum(q.area for q in parts[:1]) / max(1e-6, sum(q.area for q in parts)); s.report["walkable_connected"] = round(reach, 3)
        if reach < .97: note(f"free floor for a person 0.8 m wide: {len(parts)} parts, the largest holds {reach:.0%}: " + ", ".join(f"{q.area:.0f} m2 at {q.centroid.x:.0f},{q.centroid.y:.0f}" for q in parts[1:6] if q.area > 1))
        for n in sorted(s.missing): problem(f"plant asset {n} does not exist yet; the instances are written anyway")
        used = {m for k in [s.g.K, *[k for k, _ in s.assets.values()]] for p in k.parts.values() for m in p.b}; un = sorted(used - set(s.mats))
        if un: problem("materials without definition: " + ", ".join(un))
        for m, klm in Counter({k: sum(l["klm"] for l in s.lamps if l["kind"] == k) for k in {l["kind"] for l in s.lamps}}).items(): s.report[f"klm {m}"] = round(klm, 1)

    # ------------------------------------------------------------------ output
    def save(s, out):
        out = Path(out); w = lambda p: (p.parent.mkdir(parents=True, exist_ok=True), p)[1]; f = w(out / "assets/geo/bld_L11.glb"); tmp = f.with_suffix(".tmp"); s.g.K.save(str(tmp), quiet=True); tmp.replace(f); s.report["trees"] = {}
        for id, (k, q) in s.assets.items(): t = out / f"assets/geo/bld_roof_tree_{id}.glb"; k.save(str(tmp), quiet=True); add_wind(tmp, q["h"], q["d"] / 2, .5 if q["kind"] == "petals" else .42); tmp.replace(t); s.report["trees"][id] = [k.parts[f"LOD{i}"].tri_count() for i in range(3)] + [k.info["size"], round(k.info["top"], 2), f"{t.stat().st_size / 1e6:.2f} MB"]
        rows = lambda q: ",\n".join(json.dumps(i, separators=(",", ":"), ensure_ascii=False) for i in q); head = {"schema": "status-instances/1", "level": "L11", "frame": "B, z above the finished floor of the level", "inside": False, "asset": None}
        w(out / "data/instances/bld_L11.json").write_text(json.dumps(head, ensure_ascii=False)[:-1] + ', "items": [\n' + rows(s.items) + "\n]}\n"); w(out / "data/lights/L11.json").write_text("[\n" + rows(s.lamps) + "\n]\n")
        if out == ROOT:
            G_ = [{"what": n, "level": "L11"} for n in NOTES] + s.d.get("gaps", []); w(ROOT / "data/gaps/bld_roof.json").write_text(json.dumps(G_, indent=1, ensure_ascii=False) + "\n")
        return f


def write_materials():
    f = ROOT / "data/materials.d/bld_roof.json"; txt = '{\n"_doc": "Finishes of the roof garden, written by pipeline/building/roof.py",\n' + ",\n".join(f"{json.dumps(k)}: {json.dumps(v)}" for k, v in MATERIALS.items()) + "\n}\n"
    if not f.exists() or f.read_text() != txt: f.write_text(txt); note("data/materials.d/bld_roof.json changed: run node status/tools/merge-materials.mjs")


if __name__ == "__main__":
    a = argparse.ArgumentParser(); a.add_argument("--draft", help="write below this folder instead of status/"); a.add_argument("--if-changed", action="store_true"); a.add_argument("--level"); a = a.parse_args(); out = Path(a.draft) if a.draft else ROOT; t = time.time(); R = Roof(); f = out / "assets/geo/bld_L11.glb"
    src = [p for p in R.D.files + list(HERE.glob("roof*.py")) + [ROOT / "assets/geo/bld_exterior.glb", ROOT / "data/plan/L11.json", ROOT / "data/layouts/L11.json"] if p.exists()]
    if a.if_changed and f.exists() and f.stat().st_mtime > max(p.stat().st_mtime for p in src): print("bld_L11 is up to date"); sys.exit(0)
    if out == ROOT: write_materials()
    R.build(); f = R.save(out); n = {k: p.tri_count() for k, p in R.g.K.parts.items()}; c = Counter(i["part"] for i in R.items)
    print(f"L11: {sum(n.values())} tris {n}, {f.stat().st_size / 1e6:.2f} MB, {len(R.items)} instances {dict(c)}, {len(R.lamps)} lamps {sum(l['klm'] for l in R.lamps):.0f} klm, {R.slabs} deck slabs, {R.n_battens} battens, {R.n_ribs} ribs, {R.n_blades} blades, {R.n_bulbs} bulbs on {R.cable_len:.0f} m, {R.n_pv} PV modules, {time.time() - t:.1f} s"); print("  " + "; ".join(R.log)); print("  " + json.dumps(R.report))
    for q in NOTES: print("  note:", q)
    for q in PROBLEMS: print("  PROBLEM:", q)
