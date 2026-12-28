"""Interior shell of the storeys: everything that stays when an office is bare.

    python3 status/pipeline/building/interior.py [--level L03[,L04]] [--stale] [--quiet] [--out DIR] [--force]        --stale: only storeys whose sources are newer than their model
A model with light map coordinates is not replaced by a different one, or the storey would lose its baked light. The new one goes in together with its light:
    interior.py --level L02 --out DIR          NEXT=DIR pipeline/bake/bake_all.sh L02          (--force replaces it all the same)

Reads data/plan (common + Lxx), data/layouts/Lxx.json (partitions of the default layout of each office: lamps keep clear of them; key `common`: shelter furniture), data/offices.json,
data/furniture.json, data/materials.json, data/levels.json. Writes
  assets/geo/bld_L01.glb ... bld_L06.glb   nodes <Lxx>/floor slab walls ceiling lights core and proxy (coarse, for reflections only), z = 0 at the finished floor; storeys with the same plan share one (STATUS: L06 serves floors 6-10)
                                           (a model that comes out the same as before keeps its file and with it the light map coordinates added by pipeline/bake/unwrap.py)
  data/instances/bld_L01.json ... L10.json  complete list per storey (own office indices and floor numerals): {"level", "asset": null, "items": [{id, p, z, rot, wd?, office, part, ref}]}
                                            = argument of instancer.add() once grouped by part + office; hide parts "lights" and "ceiling" (and "signs" with z > 2) in the cutaway
  data/lights/L01.json ... L10.json         [{office, c, size, rot, klm, color, kind}] emitting faces that look down (kind = catalogue id or line | joint | lift)
How the pieces meet: slab, floors, walls and ceilings end at the polygon `inner`. Outside of it everything is facade: glazing with its closed panel above z 2.91, solid outer walls
including their inner plaster face, slot piers, balconies and terrace with paving, soffits and balustrades. The blind pocket behind the glazing is open towards that panel.
Walls of node `walls` end at ceiling + 0.17 with a cap (section of the cutaway); what continues above (stairs, shafts, shelters) sits in `ceiling`.
"""
import argparse, json, os, subprocess, sys, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from interior_plan import *  # noqa: E402
import balconies, interior_core, interior_fit, interior_parts, interior_proxy  # noqa: E402

GLB_LEVELS = plans("office") if OWN else plans("office", "ground", "basement"); SAME = {p: tuple(l["id"] for l in levels() if l["plan"] == p) for p in GLB_LEVELS}      # drawn storeys; storeys built from one plan


def plain(level):
    """a storey of another building whose inner walls cannot be made sense of: outline, core and rooms without them, and a note"""
    try: return Level(level)
    except Exception as e:
        import interior_plan as ip
        old = ip.pt.load_level; ip.pt.load_level = lambda id: {**old(id), "walls": [w for w in old(id)["walls"] if w["kind"] in ("core", "mamad", "ext_solid")], "doors": [], "solids": [], "fixtures": []}
        try: L = Level(level)
        finally: ip.pt.load_level = old
        L.problems.append(f"inner walls and doors left out, {e.__class__.__name__}: {e}"); return L


def build(level):
    X = None if OWN else __import__("interior_public"); L = Level(level) if OWN else plain(level); X and X.safely(L, "use of the rooms", X.prepare, L); B = interior_parts.Build(L); B.mats, B.public = json.loads((ROOT / "data/materials.json").read_text()), X
    free_floor(L)
    B.claddings(); B.wall_faces(); B.skirting(); B.outer_skirting(); B.round_columns(); B.floors(); B.slabs(); B.ceilings()
    if X: X.glass_walls(B); X.mats(B)
    for f in (interior_core.stairs, interior_core.lifts, interior_core.shafts, interior_core.fittings): X.safely(L, f.__name__, f, B) if X else f(B)
    F = interior_fit.Fit(B); F.build(); X.safely(L, "coarse model for the light", interior_proxy.build, B, F, interior_fit.OUT) if X else interior_proxy.build(B, F, interior_fit.OUT)
    return L, B, F


def free_floor(L):
    """floor that belongs to no room of the plan: treated as an unnumbered office so that nothing stays open"""
    g = L.inner.difference(unary_union([mitre(r.poly, .02) for r in L.rooms] + [L.mass, L.ext])); out = [p for p in polys(mitre(mitre(g, -.08), .08)) if p.area > .3]
    for i, p in enumerate(out):
        L.problems.append(f"{p.area:.1f} m2 of floor around {np.round(p.representative_point().coords[0], 1).tolist()} belong to no room, built as office without number")
        L.rooms.append(Room({"id": f"{L.src}-free{i + 1}", "kind": "office"}, orient(p, 1.0), 0)); L.rooms[-1].big = False
    if out: L.by_id = {r.id: r for r in L.rooms}; L._faces_again()
    return out


def storey_of(F, L, level):
    """fittings of another storey with the same plan: office indices and floor numerals change"""
    a, b = f"_{interior_fit.number(L.level)}", f"_{interior_fit.number(level)}"; own = {o.replace(L.level, level, 1): i for o, i in L.ix.items() if o.startswith(L.level + "-")}; ix = {0: 0, **{i: L.ix[o] for o, i in own.items() if o in L.ix}}; G = type("G", (), {})()
    for o in own:
        if o not in L.ix: L.problems.append(f"office {o} has no entry in data/offices.json, though {level} shares the plan of {L.level}")
    name = lambda i: "sign_floor" + b if i == "sign_floor" + a else i
    G.items = [{**i, "id": name(i["id"]), "office": ix.get(i["office"], 0)} for i in F.items]; G.lamps = [{**l, "office": ix.get(l["office"], 0)} for l in F.lamps]; return G


def dump(path, head, key, items):
    path.parent.mkdir(parents=True, exist_ok=True); rows = ",\n".join(json.dumps(i, separators=(",", ":"), ensure_ascii=False) for i in items); tmp = path.with_suffix(".tmp")
    tmp.write_text("[\n" + rows + "\n]\n" if head is None else json.dumps(head, ensure_ascii=False)[:-1] + f', "{key}": [\n{rows}\n]}}\n'); tmp.replace(path)


def model(path):
    """JSON and binary part of a GLB without the light map coordinates that pipeline/bake/unwrap.py appends (asset.extras.lightmap: where they begin)"""
    b = path.read_bytes(); n = int.from_bytes(b[12:16], "little"); j = json.loads(b[20:20 + n]); d = b[28 + n:]; x = j["asset"].get("extras", {}).pop("lightmap", None)
    if x:
        if not j["asset"]["extras"]: del j["asset"]["extras"]
        for m in j["meshes"]:
            for p in m["primitives"]: p["attributes"].pop("TEXCOORD_1", None)
        del j["accessors"][x["accessors"]:], j["bufferViews"][x["views"]:]; d = d[:x["bytes"]]; j["buffers"][0]["byteLength"] = x["bytes"]
    return j, d


def same_model(a, b):
    try: return model(a) == model(b)
    except (OSError, ValueError, KeyError): return False                        # none there yet, or damaged


def lit(path):
    """does the model in place carry light map coordinates? Then the app has baked light for it or a bake is under way (pipeline/bake/install.py brings model and light
    in together and refuses if somebody has replaced the model since)"""
    try: b = path.read_bytes(); return "lightmap" in json.loads(b[20:20 + int.from_bytes(b[12:16], "little")])["asset"].get("extras", {})
    except (OSError, ValueError, KeyError): return False


def recolour(path):
    """lamps stay where they are and take the present colour of their material; the file keeps its date, or bake_all.sh would prefer it to a newer version in NEXT"""
    old = json.loads(path.read_text()); new = [{**l, "color": interior_fit.colour(l["kind"])} for l in old]
    if new != old: t = path.stat().st_mtime; dump(path, None, None, new); os.utime(path, (t, t))


def stale(root, lv):
    """is a source of this storey newer than what was written from it, or has a lamp changed its colour?"""
    D = ROOT / "data"; src = [D / p for p in (f"plan/{lv}.json", "plan/common.json", f"layouts/{lv}.json", "offices.json", "levels.json", "furniture.json")] + [p for p in Path(__file__).resolve().parent.glob("interior*.py") if p.stem != "interior_check"]
    out = [root / f"assets/geo/bld_{lv}.glb"] + [root / f"data/{k}{q}.json" for q in SAME.get(lv, (lv,)) for k in ("instances/bld_", "lights/")]
    if not all(p.exists() for p in out) or min(p.stat().st_mtime for p in out) < max(p.stat().st_mtime for p in src if p.exists()): return True
    return any(l["color"] != interior_fit.colour(l["kind"]) for p in out if p.parent.name == "lights" for l in json.loads(p.read_text()))


def main():
    a = argparse.ArgumentParser(); a.add_argument("--level", default=",".join(GLB_LEVELS)); a.add_argument("--stale", action="store_true"); a.add_argument("--quiet", action="store_true"); a.add_argument("--force", action="store_true"); a.add_argument("--out"); a = a.parse_args(); bad = 0
    root = Path(a.out) if a.out else ROOT; interior_fit.OUT = root; each = a.level.split(",")
    if not OWN and os.environ.get("SHOWCASE_LEVEL") != a.level:                 # the height of the ceilings is a constant of the process
        return max(subprocess.run([sys.executable, __file__, "--level", lv, *(["--stale"] if a.stale else []), *(["--quiet"] if a.quiet else []), *(["--force"] if a.force else []), *(["--out", a.out] if a.out else [])], env={**os.environ, "SHOWCASE_LEVEL": lv}).returncode for lv in each)
    for lv in each:
        if a.stale and not stale(root, lv): print(f"{lv}: up to date"); continue
        t = time.time(); L, B, F = build(lv); (root / "assets/geo").mkdir(parents=True, exist_ok=True); f = root / f"assets/geo/bld_{lv}.glb"; tmp = f.with_suffix(".tmp"); B.k.save(tmp, quiet=True); OWN or __import__("planes").apart(str(tmp), .0005)
        kept = same_model(f, tmp)                                               # nothing changed: the file stays as it is, with the light map coordinates in it
        if not kept and not a.force and OWN and lit(f):                         # in every other building `light` and `pack` come after this and do theirs anew
            for q in SAME.get(lv, (lv,)): recolour(root / f"data/lights/{q}.json")
            tmp.unlink(); print(f"{lv}: NOT WRITTEN. The sources give a different model, but the one in place has light map coordinates. For the next bake: interior.py --level {lv} --out DIR, then NEXT=DIR pipeline/bake/bake_all.sh {lv}"); continue
        if kept: tmp.unlink()
        os.utime(f if kept else tmp, (t, t)); kept or tmp.replace(f)            # dated when reading began: --stale then sees sources saved meanwhile
        for q in SAME.get(lv, (lv,)):
            G = F if q == lv else storey_of(F, L, q)
            dump(root / f"data/instances/bld_{q}.json", {"schema": "status-instances/1", "level": q, "frame": "B, z above the finished floor of the level", "asset": None}, "items", G.items + (balconies.items(q) if OWN else [])); dump(root / f"data/lights/{q}.json", None, None, G.lamps)
        n = {p.name.split("/")[1]: p.tri_count() for p in B.k.parts.values()}
        print(f"{lv}: {sum(n.values())} tris {n}, {f.stat().st_size / 1e6:.2f} MB, {len(F.items)} instances, {len(F.lamps)} lamps {sum(l['klm'] for l in F.lamps):.0f} klm, offices {'from offices.json' if L.final_ix else 'PROVISIONAL'}, {time.time() - t:.1f} s, {'same model as before' if kept else f'NEW model: its light map coordinates have to be made again, pipeline/bake/unwrap.py {lv}'}")
        if not a.quiet:
            for p in dict.fromkeys(L.problems): print("  !", p)
            for p in dict.fromkeys(L.notes): print("  -", p)
        bad += len(L.problems)
    used = "".join(f.read_text() for f in (root / "data/instances").glob("bld_[A-Z]*.json"))
    for f in (root / "assets/geo").glob("bld_int_*.glb"):                      # doors that no storey uses any more; young ones stay: the ground floor makes its doors first and lists them last
        if f.name not in used and time.time() - f.stat().st_mtime > 7200: f.unlink()
    return 0


if __name__ == "__main__": sys.exit(main())
