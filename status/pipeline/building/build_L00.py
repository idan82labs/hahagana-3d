#!/usr/bin/env python3
"""Ground-floor interiors -> assets/geo/bld_L00.glb, data/instances/bld_L00.json, data/lights/L00.json

    python3 status/pipeline/building/build_L00.py [--plan FILE --layout FILE] [--out DIR] [--only lobby,shops,core]

A new model has no light map coordinates: run status/pipeline/bake/unwrap.py L00 (or bake_all.sh L00) afterwards; the baked light stays valid as long as the geometry is the same.

Reads data/plan/L00.json, data/layouts/L00.json, data/levels.json, data/materials.json, data/furniture.json. Rooms get their character from kind, name and
position; walls, floors, slab and ceilings end on the `inner` polygon of the plan (facade team: everything outside of it)."""
import argparse, json, sys, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from l00_ctx import *  # noqa: E402
import l00_finish, l00_lobby  # noqa: E402


def structure(C, caps):
    """concrete slab under the finishes; caps: section through the walls (made with the cores otherwise)"""
    g = C.g; P = g.P.get("slab") or {}; H = [Polygon(h) for h in P.get("holes", [])]; body = g.clip.difference(unary_union(H)) if H else g.clip
    down(C.slab, "concrete_light", body, -FIN, up=True); down(C.slab, "concrete_light", body, -SLAB)
    for p in polys(body):
        p = orient(p, 1.0); C.slab.sides("concrete_light", ring(p.exterior.coords), -SLAB, -FIN)
        for h in p.interiors: C.slab.sides("concrete_light", ring(h.coords), -SLAB, -FIN)
    if caps: down(C.walls, "concrete_light", g.mass, CUT, up=True)


def dump(path, head, items):
    path.parent.mkdir(parents=True, exist_ok=True); rows = ",\n".join(json.dumps(i, separators=(",", ":"), ensure_ascii=False) for i in items); tmp = path.with_suffix(".tmp")
    tmp.write_text("[\n" + rows + "\n]\n" if head is None else json.dumps(head, ensure_ascii=False)[:-1] + f', "items": [\n{rows}\n]}}\n'); tmp.replace(path)


def main():
    a = argparse.ArgumentParser(); a.add_argument("--plan"); a.add_argument("--layout"); a.add_argument("--out"); a.add_argument("--only", default="lobby,shops,core"); a.add_argument("--level", default="L00"); a = a.parse_args(); t = time.time(); only = a.only.split(",")
    if "L00" not in a.level.split(","): return 0
    g = Ground(a.plan, a.layout); C = Ctx(g); structure(C, "core" not in only); items = l00_lobby.lobby(C)
    if "shops" in only:
        import l00_shops; l00_shops.shops(C)
    if "core" in only:
        import l00_core; l00_core.core(C, a.plan, a.layout, a.out)
    placed = {(i["id"], round(i["p"][0], 2), round(i["p"][1], 2)) for i in C.items}
    for k, i in g.items():
        if any(i is q for q in C.skip): continue
        if (i["id"], round(i["p"][0], 2), round(i["p"][1], 2)) in placed: continue
        lamp = i["id"].startswith(("lamp_", "chandelier", "lobby_leaf"))
        if lamp: l00_lobby.hang(C, i["id"], i["p"], i.get("rot", 0), i.get("z"), i.get("s"), k, {q: i.get(q) for q in ("v",) if i.get(q)} or None)
        else: C.add(i["id"], i["p"], i.get("rot", 0), i.get("z", 0) or (l00_lobby.SCREEN_UP if i["id"] == "lobby_screen" else 0), i.get("wd"), ref=k, more={q: i.get(q) for q in ("v", "s")})
    l00_finish.glazed(C); l00_finish.wall_ends(C); l00_finish.snap(C)
    C.lit_furniture(); root = Path(a.out) if a.out else ROOT; f = root / "assets/geo/bld_L00.glb"; f.parent.mkdir(parents=True, exist_ok=True); tmp = f.with_suffix(".tmp"); C.k.save(tmp, quiet=True); tmp.replace(f)
    dump(root / "data/instances/bld_L00.json", {"schema": "status-instances/1", "level": "L00", "frame": "B, z above the finished floor of the level", "asset": None}, C.items); dump(root / "data/lights/L00.json", None, C.lamps)
    n = {p.name.split("/")[1]: p.tri_count() for p in C.k.parts.values()}; print(f"L00: {sum(n.values())} tris {n}, {f.stat().st_size / 1e6:.2f} MB, {len(C.items)} instances, {len(C.lamps)} lamps {sum(l['klm'] for l in C.lamps):.0f} klm, {time.time() - t:.1f} s")
    for r in g.rooms:
        if r.style: print("   ", r)
    for p in dict.fromkeys(g.problems): print("  !", p)
    for p in dict.fromkeys(g.notes): print("  -", p)
    return 0


if __name__ == "__main__": sys.exit(main())
