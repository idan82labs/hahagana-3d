#!/usr/bin/env python3
"""Roof garden (level L11): python3 status/pipeline/building/roof.py [--draft dir] [--if-changed]

  assets/geo/bld_L11.glb        absolute heights, deck = FFL of L11; nodes L11/slab floor walls ceiling glass frames trim stairs led equipment proxy (coarse, for ray-traced reflections)
  assets/geo/bld_roof_tree_*.glb    potted trees and the blossom tree, instanced assets with LOD0..LOD2
  data/instances/bld_L11.json   doors, lamps, furniture, planters, plants; z above the deck
  data/lights/L11.json          all luminaires for the light baker; z above the deck
  data/materials.d/bld_roof.json, data/gaps/bld_roof.json

Inputs: plan, photogrammetry, levels, furniture catalogue, roof_design.json (roof_data.py). Geometry: roof_parts.py, roof_shell.py, roof_fit.py, roof_proxy.py."""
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
from roof_proxy import Proxy  # noqa: E402
from roof_shell import Shell  # noqa: E402
import roof_trees  # noqa: E402

BUDGET = 180_000


class Roof(Shell, Fit, Proxy):
    def __init__(s):
        s.D = rd.Data(); s.d = s.D.D; s.g = G(s.D.ffl); s.items, s.lamps, s.obst, s.missing, s.trunks = [], [], [], set(), {}; s.mats = {**TABLE, **MATERIALS}; s.stem_at = [t["p"] for t in s.d["trees"] if t.get("p")]

    def knits(s, id): e = (s.mats.get(id) or {}).get("emit"); return e["knits"] if e else 0.0
    def colour(s, id): e = (s.mats.get(id) or {}).get("emit"); return e["color"] if e else "#ffffff"

    def add(s, id, p, z=0.0, rot=0.0, sc=1.0, wd=None, part="furniture", ref=None):
        if not id.startswith("assets/") and not s.D.has(id): problem(f"asset {id} does not exist ({ref or part})")
        it = {"id": id, "p": [round(float(p[0]), 4), round(float(p[1]), 4)], "z": round(float(z), 4), "rot": round(float(rot) % 360, 2)}
        if abs(sc - 1) > 1e-6: it["s"] = round(float(sc), 4)
        if wd: it["wd"] = [round(float(q), 4) for q in wd]
        it.update(v=len(s.items) % 8, office=0, part=part)
        if ref in ("plan", "layout"): it["ref"] = ref
        s.items.append(it); return it

    def lamp(s, c, z, size, mat, rot=0.0, kind="lamp", dirn=None, area=None, **more):
        """luminaire that is modelled as a glowing surface: flux = pi * luminance of the material * glowing area (knits belong to white, the colour takes its share as in 00_light.json)"""
        a = size[0] * size[1] if area is None else area
        if not s.knits(mat): problem(f"lamp {kind}: material {mat} does not glow")
        s.lamps.append({"office": 0, "c": [round(float(c[0]), 3), round(float(c[1]), 3), round(float(z), 3)], "size": [round(float(v), 3) for v in size], "rot": round(float(rot) % 360, 2), "klm": round(math.pi * s.knits(mat) * a * luminance(s.colour(mat)), 3), "color": s.colour(mat), "kind": kind, **({"dir": dirn} if dirn else {}), **more})

    def fixture(s, id, p, z, rot=0.0, dirn=None):
        """catalogue luminaire: glowing area and height are read from its GLB"""
        area, mat, zc, size = s.D.glow(id, s.mats); s.add(id, p, z=z, rot=rot, part="lights")
        if not area: problem(f"{id} has no glowing surface"); return
        s.lamp(p, z + zc, size, mat, rot, id, dirn, area)

    def build(s):
        for f in ("shapes", "build_blocks", "stair_heads", "build_slab", "build_deck", "build_balustrade", "build_canopies", "build_cladding", "build_screens", "build_tower_screen", "build_planters", "build_trees", "build_furniture", "build_festoon", "build_tech", "extra_items", "build_proxy", "compare_plan", "check"):
            t = time.time(); n = s.g.K.tri_count(); getattr(s, f)(); s.log = getattr(s, "log", []) + [f"{f} {s.g.K.tri_count() - n} tris {time.time() - t:.1f}s"]

    def extra_items(s):
        """objects of plan/L11.json (items, fixtures) and layouts/L11.json (at the top or per area, variant plan); they replace own furniture that stands in their place"""
        L = s.D.layout or {}; todo = [("plan", q) for k in ("items", "fixtures") for q in (s.D.own or {}).get(k, [])] + [("layout", q) for q in (L.get("items", []) if isinstance(L, dict) else L)]
        for k, v in (L.items() if isinstance(L, dict) else ()):
            if not isinstance(v, dict): continue
            v = v if "items" in v else v.get("plan") or {}; todo += [("layout", q) for q in v.get("items", [])]
            for t in ("walls", "doors"):
                if v.get(t): problem(f"layouts/L11.json: {len(v[t])} {t} of {k} are not built, the roof garden takes only items from a layout")
        s.stale = []; todo = [(k, q) for i, (k, q) in enumerate(todo) if not any(q is p or q == p for _, p in todo[:i])]
        if "roof_design" in json.dumps((s.D.own or {}).get("source", "")):          # layout made from the furniture of roof_design.json: nothing to add, it only has to agree
            mine = [i for i in s.items if i["part"] == "furniture"]; near = lambda q, L: any(i["id"] == q["id"] and math.dist(i["p"][:2], q["p"][:2]) < .05 for i in L); theirs = [q for _, q in todo]; s.stale = [f"{q['id']} at {np.round(q['p'][:2], 1).tolist()}" for q in theirs if not near(q, s.items)] + [f"{q['id']} at {np.round(q['p'], 1).tolist()}" for q in mine if theirs and not near(q, theirs)]; return
        for src, q in todo:
            if "id" not in q or "p" not in q: problem(f"{src} item without id or p: {json.dumps(q)[:80]}"); continue
            if not s.D.has(q["id"]) and not q["id"].startswith("assets/"): problem(f"{src} item {q['id']} at {q['p']} is not in the furniture catalogue and is left out"); continue
            if any(i["id"] == q["id"] and math.dist(i["p"], q["p"][:2]) < .6 for i in s.items): continue
            it = s.add(q["id"], q["p"], z=q.get("z", 0), rot=q.get("rot", 0), wd=q.get("wd"), part="furniture", ref=src); f = s.foot_of(it); out = [i for i in s.items if i is not it and i["part"] == "furniture" and i.get("ref") is None and f is not None and s.foot_of(i) is not None and s.foot_of(i).intersection(f).area > .01]
            if out: note(f"{src} item {q['id']} at {q['p'][:2]} replaces " + ", ".join(i["id"] for i in out)); s.items = [i for i in s.items if not any(i is o for o in out)]

    def compare_plan(s):
        """reports what plan/L11.json shows and the model does not have"""
        P = s.D.own
        if not P: return
        rooms = [r for b in s.blocks.values() for r in b.rooms]; solid = s.foot.difference(unary_union([r.poly for r in rooms])).union(s.screen); edge = s.inner.boundary.buffer(.45); lv = unary_union([LineString([q["a"], q["b"]]).buffer(.2) for q in s.d["screens"]["louvred"]]); own = [o for _, o in s.obst]; built = unary_union([solid, edge, lv, LineString(s.rail_path).buffer(.05), *own, *[q.cut for b in s.blocks.values() for q in b.doors]]).buffer(.03); common = closed = 0
        for q in [*P.get("walls", []), *P.get("solids", [])]:
            if "a" in q: g = LineString([q["a"][:2], q["b"][:2]]).buffer(q["t"] / 2, cap_style=2)
            elif q.get("poly"): g = Polygon([p[:2] for p in q["poly"]]).buffer(0)
            elif q.get("c") and q.get("r"): g = Point(q["c"][:2]).buffer(q["r"])
            else: problem(f"plan/L11.json: solid {q.get('id')} has no shape"); continue
            m = g.difference(built).area
            if m > max(.03, .08 * g.area):
                if q.get("src") == "common": common += 1
                else: problem(f"plan/L11.json: {q.get('kind', 'solid')} {q.get('id')} is not in the model ({m:.2f} of {g.area:.2f} m2 missing around {g.centroid.x:.1f}, {g.centroid.y:.1f})")
        have = [(q.c, q.w) for b in s.blocks.values() for q in b.doors] + [((s.d["screens"]["wall"]["gate"]["at"], s.d["screens"]["wall"]["line"][0][1]), s.d["screens"]["wall"]["gate"]["w"])]
        for q in s.d["screens"]["louvred"]: u = np.subtract(q["b"], q["a"]); u = u / np.linalg.norm(u); have.append((np.add(q["a"], u * sum(q["gate"]) / 2), q["gate"][1] - q["gate"][0]))
        for q in P.get("doors", []):
            if q.get("modelled") is False: closed += 1; continue
            d, w = min(((math.dist(c, q["c"][:2]), w) for c, w in have), key=lambda t: t[0])
            if d > .35 or abs(w - q["w"]) > .15:
                if q.get("src") == "common": common += 1
                else: problem(f"plan/L11.json: door {q['id']} at {tuple(np.round(q['c'][:2], 2).tolist())} is not in the model" + (f" (nearest door {d:.2f} m away)" if d > .35 else f" with its width ({w:.2f} instead of {q['w']:.2f} m)"))
        if closed: note(f"plan/L11.json: {closed} doors of closed rooms are drawn in the plan only (modelled = false)")
        if common: note(f"plan/L11.json: {common} walls and doors of the common plan have no counterpart on the roof")
        for k in ("inner", "outline"):
            if P.get(k) and s.D.common.get(k): m = Polygon([p[:2] for p in P[k]]).buffer(0).symmetric_difference(Polygon([p[:2] for p in s.D.common[k]]).buffer(0)).area; m > 1 and problem(f"plan/L11.json: {k} differs by {m:.1f} m2 from common.json; the deck follows common.json because the parapets of bld_exterior.glb do")
        Q = [(q["kind"], q.get("trunk") or q["c"]) for q in P.get("structures", []) if q.get("trunk") or q.get("c")]; bi = s.d["built_in"]          # things with one centre: is the plan as old as the design?
        for id, c, kinds in [*[(q["id"], q["c"], ("pot", "planter")) for q in bi["pots"]], *[(q["id"], q["c"], ("planter",)) for q in bi["planters"] if q["kind"] == "round"], *[(f"pole {i + 1}", q["p"], ("pole",)) for i, q in enumerate(s.d["festoon"]["poles"])], *[(f"tree {k}", c, ("tree", "blossom")) for k, c in s.trunks.items()]]:
            if Q and not any(k in kinds and math.dist(c, p[:2]) < .05 for k, p in Q): s.stale.append(id)
        if s.stale: problem(f"plan/L11.json or layouts/L11.json is older than roof_design.json ({len(s.stale)} things stand elsewhere: {', '.join(sorted(set(s.stale))[:6])}): run pipeline/plan/derived_l11.py")
        other = {k: len(v) for k, v in P.items() if isinstance(v, (list, dict)) and v and k not in ("walls", "solids", "doors", "stairs", "elevators", "rooms", "inner", "outline", "slab", "items", "fixtures", "applies_to", "source", "built_by", "notes", "corners", "facade", "dims", "symbols", "differences", "structures")}
        if other: problem("plan/L11.json: not used by the generator: " + ", ".join(f"{k} ({n})" for k, n in other.items()))

    # ------------------------------------------------------------------ checks
    def foot_of(s, i):
        if i["id"].startswith("assets/"): return None
        c = s.D.cat[i["id"]]; b = c.get("bbox"); w, d = (i.get("wd") or c["size"][:2]); sc = i.get("s", 1); q = box(-w / 2, -d / 2, w / 2, d / 2)
        if i["id"].startswith(("parasol", "roof_table_low", "bar_stool")): q = Point(0, 0).buffer(.33 if i["id"].startswith("parasol") else w / 2, 6)
        return translate(rotate(Polygon([(x * sc, y * sc) for x, y in q.exterior.coords]), i["rot"], origin=(0, 0)), *i["p"])

    def check(s):
        T = s.g.K.tri_count(); s.report = {"tris": T}
        if T > BUDGET: problem(f"{T} triangles, budget {BUDGET}")
        F = [(i, s.foot_of(i)) for i in s.items if i["part"] in ("furniture", "planting", "lights") and i["z"] == 0]; F = [q for q in F if q[1] is not None]; ok = s.free.buffer(.012).difference(LineString(s.rail_path).buffer(s.d["balustrade"]["shoe"]["w"] / 2))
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
        used = {m for p in s.g.K.parts.values() for m in p.b}; un = sorted(used - set(s.mats))
        if un: problem("materials without definition: " + ", ".join(un))
        for m, klm in Counter({k: sum(l["klm"] for l in s.lamps if l["kind"] == k) for k in {l["kind"] for l in s.lamps}}).items(): s.report[f"klm {m}"] = round(klm, 1)

    # ------------------------------------------------------------------ output
    def save(s, out):
        out = Path(out); w = lambda p: (p.parent.mkdir(parents=True, exist_ok=True), p)[1]; f = w(out / "assets/geo/bld_L11.glb"); tmp = f.with_suffix(".tmp"); s.g.K.save(str(tmp), quiet=True); s.kept = same_model(f, tmp); s.report["trees"] = {}
        if s.kept: tmp.unlink(); f.touch()                                      # nothing changed: the file stays, with the light map coordinates in it
        else: tmp.replace(f)
        grown, msg = roof_trees.update(out / "assets/geo", s.assets)
        for m in msg: k, _, t = m.partition(" "); problem(t) if k == "PROBLEM" else note(t) if k == "note" else s.log.append(m)
        for id in s.assets:
            i = grown.get(id)
            if not i: problem(f"tree asset {id} is missing"); continue
            un = sorted(set(i["materials"]) - set(s.mats)); s.report["trees"][id] = [i["tris"], i["size"], f"{i['mb']} MB"]
            if un: problem(f"tree asset {id}: materials without definition: " + ", ".join(un))
        rows = lambda q: ",\n".join(json.dumps(i, separators=(",", ":"), ensure_ascii=False) for i in q); head = {"schema": "status-instances/1", "level": "L11", "frame": "B, z above the finished floor of the level", "inside": False, "asset": None}
        w(out / "data/instances/bld_L11.json").write_text(json.dumps(head, ensure_ascii=False)[:-1] + ', "items": [\n' + rows(s.items) + "\n]}\n"); w(out / "data/lights/L11.json").write_text("[\n" + rows(s.lamps) + "\n]\n")
        if out == ROOT:
            G_ = [{"item": "Roof garden, generator", "what_is_missing": n, "what_we_assumed": None, "confidence": None} for n in [*PROBLEMS, *(q for q in NOTES if "does not exist" in q or "bld_exterior" in q)]] + s.d.get("gaps", []); w(ROOT / "data/gaps/bld_roof.json").write_text(json.dumps(G_, indent=1, ensure_ascii=False) + "\n")
        return f


def luminance(color):
    """of an sRGB colour #rrggbb, white = 1"""
    r, g, b = (((int(color[i:i + 2], 16) / 255 + .055) / 1.055) ** 2.4 for i in (1, 3, 5)); return .2126 * r + .7152 * g + .0722 * b


def model(path):
    """JSON and binary part of a GLB without the light map coordinates that pipeline/bake/unwrap.py appends (asset.extras.lightmap: where they begin)"""
    b = path.read_bytes(); n = int.from_bytes(b[12:16], "little"); j = json.loads(b[20:20 + n]); d = b[28 + n:]; x = (j["asset"].get("extras") or {}).pop("lightmap", None)
    if x:
        if not j["asset"]["extras"]: del j["asset"]["extras"]
        for m in j["meshes"]:
            for p in m["primitives"]: p["attributes"].pop("TEXCOORD_1", None)
        del j["accessors"][x["accessors"]:], j["bufferViews"][x["views"]:]; d = d[:x["bytes"]]; j["buffers"][0]["byteLength"] = x["bytes"]
    return j, d


def same_model(a, b):
    try: return model(a) == model(b)
    except (OSError, ValueError, KeyError): return False                        # none there yet, or damaged


def write_materials():
    f = ROOT / "data/materials.d/bld_roof.json"; txt = '{\n"_doc": "Finishes of the roof garden, written by pipeline/building/roof.py",\n' + ",\n".join(f"{json.dumps(k)}: {json.dumps(v)}" for k, v in MATERIALS.items()) + "\n}\n"
    if not f.exists() or f.read_text() != txt: f.write_text(txt); note("data/materials.d/bld_roof.json changed: run node status/tools/merge-materials.mjs")


if __name__ == "__main__":
    a = argparse.ArgumentParser(); a.add_argument("--draft", help="write below this folder instead of status/"); a.add_argument("--if-changed", action="store_true"); a.add_argument("--level"); a.add_argument("--plan", help="test: this file instead of data/plan/L11.json"); a.add_argument("--layout", help="test: this file instead of data/layouts/L11.json"); a = a.parse_args()
    if a.plan: rd.PLAN = Path(a.plan)
    if a.layout: rd.LAYOUT = Path(a.layout)
    out = Path(a.draft) if a.draft else ROOT; t = time.time(); R = Roof(); f = out / "assets/geo/bld_L11.glb"
    src = [p for p in R.D.files + list(HERE.glob("roof*.py")) + [ROOT / "assets/geo/bld_exterior.glb", rd.PLAN, rd.LAYOUT] if p.exists()]
    if a.if_changed and f.exists() and f.stat().st_mtime > max(p.stat().st_mtime for p in src): print("bld_L11 is up to date"); sys.exit(0)
    if out == ROOT: write_materials()
    R.build(); f = R.save(out); n = {k: p.tri_count() for k, p in R.g.K.parts.items()}; c = Counter(i["part"] for i in R.items)
    print(f"L11: {sum(n.values())} tris {n}, {f.stat().st_size / 1e6:.2f} MB, {len(R.items)} instances {dict(c)}, {len(R.lamps)} lamps {sum(l['klm'] for l in R.lamps):.0f} klm, {R.slabs} deck slabs, {R.n_battens} battens, {R.n_ribs} ribs, {R.n_blades} blades, {R.n_bulbs} bulbs on {R.cable_len:.0f} m, {R.n_pv} PV modules, {time.time() - t:.1f} s"); print("  same model as before" if R.kept else "  NEW model: the baked light belongs to the old one. pipeline/bake/bake_all.sh L11 makes coordinates and light again and installs both together"); print("  " + "; ".join(R.log)); print("  " + json.dumps(R.report))
    for q in NOTES: print("  note:", q)
    for q in PROBLEMS: print("  PROBLEM:", q)
