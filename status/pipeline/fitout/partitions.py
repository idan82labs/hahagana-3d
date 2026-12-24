#!/usr/bin/env python3
"""Partition walls, glazing and door openings of all office layouts: data/layouts/Lxx.json -> assets/geo/fitout_Lxx.glb

    python3 status/pipeline/fitout/partitions.py [L04 L02 ...] [--force] [--quiet] [--out DIR] [--no-unwrap]

Without arguments: every level that has layouts; a level is skipped when nothing it was made from has changed (checksum of the inputs, kept in the file: asset.extras.fitout).
At the end the lightmap coordinates are written into the new files (pipeline/bake/unwrap.py).
RUN IT AGAIN AFTER EVERY CHANGE OF THE LAYOUTS: as soon as fitout_Lxx.glb exists, the app shows no partitions for layouts that are missing in it.

Nodes  <office>/<layout>         all solid parts: plaster, skirting, profiles, accents        e.g. L04-05/plan
       <office>/<layout>/glass   panes, one quad each with uv 0..1 and _PANE = width, height, random, 4
Frame B like the shell, z = 0 on the finished floor; L06 serves the floors 6 to 10. _OFFICE = index of data/offices.json. UVs in metres, grain along v.
Which walls: every wall and door of the layout, at its drawn place. How they are built: partitions_plan.py (outlines), partitions_parts.py (bodies), partitions_accents.py (wood, felt,
colour, markings). Checks: partitions_check.py. Pictures: partitions_view.py. Doors are not part of the file: the runtime puts the leaves with their frames into the openings.
"""
import argparse, hashlib, json, os, struct, subprocess, sys, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from partitions_plan import ROOT, Fit, Site  # noqa: E402
from partitions_accents import dress, fittings, portals  # noqa: E402
from partitions_parts import Model  # noqa: E402
from meshkit import Kit  # noqa: E402

LAYOUTS = ("plan", "open", "exec", "clinic", "studio", "shell")
LIMIT = 25000                                        # triangles per floor and layout


def layouts(level):
    """[(office, layout, data)], the drawn layout first"""
    f = ROOT / f"data/layouts/{level}.json"; J = json.loads(f.read_text()) if f.exists() else {}; out = []
    for o, L in J.items():
        if o == "common" or not isinstance(L, dict): continue
        out += [(o, k, v) for k, v in L.items() if isinstance(v, dict) and "walls" in v]
    return sorted(out, key=lambda q: LAYOUTS.index(q[1]) if q[1] in LAYOUTS else 9)


def source(level):
    """checksum of everything the model depends on"""
    h = hashlib.sha1(); here = Path(__file__).resolve().parent
    for f in [here / f"partitions{q}.py" for q in ("_plan", "_parts", "_accents")] + [ROOT / f"data/plan/{level}.json", ROOT / "data/plan/common.json", ROOT / "data/offices.json", ROOT / "data/levels.json", ROOT / "pipeline/building/interior_plan.py"]:
        h.update(f.read_bytes() if f.exists() else b"-")
    for o, k, v in layouts(level): h.update(json.dumps([o, k, {q: v.get(q) for q in ("walls", "doors", "zones", "items", "extras")}], sort_keys=True).encode())
    h.update(repr(sorted((i, [round(c, 3) for c in g.bounds]) for i, g, *_ in fittings(level))).encode())
    F = json.loads((ROOT / "data/furniture.json").read_text()); F = F.get("items", F); h.update(json.dumps({k: v.get("sizes") for k, v in F.items() if v.get("sizes")}, sort_keys=True).encode()); return h.hexdigest()[:16]


def head(path):
    b = Path(path).read_bytes(); return json.loads(b[20:20 + struct.unpack_from("<I", b, 12)[0]])


def stamp(path, note):
    """adds a note to the head of the model"""
    b = Path(path).read_bytes(); n = struct.unpack_from("<I", b, 12)[0]; j = json.loads(b[20:20 + n]); j["asset"].setdefault("extras", {}).update(note); t = json.dumps(j, separators=(",", ":")).encode(); t += b" " * (-len(t) % 4); rest = b[20 + n:]
    Path(path).write_bytes(struct.pack("<III", 0x46546C67, 2, 20 + len(t) + len(rest)) + struct.pack("<II", len(t), 0x4E4F534A) + t + rest)


def build(level, out, quiet=False):
    t = time.time(); key = source(level); S = Site(level); kit, problems, notes, tris = Kit(), [], [], {}
    for o, k, lay in layouts(level):
        ix = S.L.ix.get(o)
        if ix is None: problems.append(f"{o}: not in data/offices.json, no office number"); ix = 0
        F = Fit(S, o, k, lay, portals); M = Model(F, kit, ix); dress(M); M.build(); tris[k] = tris.get(k, 0) + sum(kit.parts[n].tri_count() for n in (f"{o}/{k}", f"{o}/{k}/glass")); problems += F.problems; notes += F.notes
    for k, n in tris.items():
        if n > LIMIT: problems.append(f"{level}/{k}: {n} triangles, more than {LIMIT}")
    out.mkdir(parents=True, exist_ok=True); f = out / f"fitout_{level}.glb"; tmp = out / f"fitout_{level}.glb.{os.getpid()}.tmp"; kit.save(tmp, quiet=True); stamp(tmp, {"fitout": {"source": key, "layouts": sorted(tris), "triangles": tris}}); tmp.replace(f)
    print(f"{level}: triangles {tris}, {f.stat().st_size / 1e6:.2f} MB, {len(problems)} problems, {time.time() - t:.1f} s")
    if not quiet:
        for p in problems: print("  !", p)
        for p in notes: print("  -", p)
    return problems, notes


STANDING = [                                         # what no drawing tells: (item, missing, assumed, confidence)
    ("construction of the partitions", "The brochure plans show partitions as lines: solid or glazed, thickness 50 or 100 mm, nothing about the product.", "Plaster walls painted white with the skirting of the shell; framed glazing with 12 mm glass, slim dark profiles of 40 mm at floor and ceiling, panes of about 1.1 m with silicone joints, in every third office slim bars. All walls and front profiles run up through the ceiling, like the walls of the shell.", .7),
    ("wall ends at the facade", "About half of the drawn walls end between two mullions of the glass facade.", "The wall keeps its drawn place, stops 50 mm in front of the glazing and turns off along it to the nearest mullion: with a narrow pane, or with a closed profile where less than 150 mm are missing.", .75),
    ("door heads", "Heights of doors and fields above them are not drawn.", "Openings follow the leaves of the furniture catalogue (2.35 m glazed, 2.12 m solid), a pane above glass doors, plaster above solid doors.", .7),
    ("accents and markings", "The plans say nothing about wall finishes inside the offices.", "Chosen by room: one accent wall in meeting rooms (felt, veneer, slats or colour), wood behind reception desks where there is a wall, a coloured wall in about a quarter of the private offices, dots or a frosted band on part of the glazing. They use the slot materials of the palettes. No baffles below the ceiling: they would hit the lamps.", .5),
    ("low walls", "Two low walls in office L03-08 have no height in the drawing.", "Height as in the layout data, timber cap of 30 mm.", .6)]


def gaps(found):
    """data/gaps/fitout_partitions.json: standing assumptions and what the last run of each level complained about"""
    f = ROOT / "data/gaps/fitout_partitions.json"; old = json.loads(f.read_text()) if f.exists() else []; keep = [g for g in old if g.get("level") and g["level"] not in found]
    door = "The opening keeps its drawn place and width, the frame of the door closes the joint."; new = [{"item": p.split(": ")[0], "what_is_missing": p.split(": ", 1)[1], "what_we_assumed": door if "beside the opening" in p else "Built as far as possible, see the message.", "confidence": .6 if "beside the opening" in p else .4, "level": lv} for lv, P in found.items() for p in P]
    f.write_text(json.dumps([dict(zip(("item", "what_is_missing", "what_we_assumed", "confidence"), q)) for q in STANDING] + sorted(keep + new, key=lambda g: g["item"]), ensure_ascii=False, indent=1) + "\n")


def unwrap(levels):
    """lightmap coordinates for the light baker, written into the models by its own tool; the same geometry keeps the same coordinates"""
    if levels: subprocess.run([str(ROOT / "tools/heavy"), sys.executable, str(ROOT / "pipeline/bake/unwrap.py"), *levels, "--jobs", "1"], check=False, env={"HEAVY_LANE": "bake", **os.environ})


def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); a.add_argument("levels", nargs="*"); a.add_argument("--force", action="store_true"); a.add_argument("--quiet", action="store_true"); a.add_argument("--out"); a.add_argument("--no-unwrap", action="store_true"); a = a.parse_args()
    out = Path(a.out) if a.out else ROOT / "assets/geo"; levels = a.levels or [f"L0{i}" for i in range(1, 7) if (ROOT / f"data/layouts/L0{i}.json").exists()]; found, flat = {}, []
    for lv in levels:
        f = out / f"fitout_{lv}.glb"
        if not layouts(lv): print(f"{lv}: no layouts"); continue
        note = head(f)["asset"].get("extras", {}) if f.exists() else {}
        if not a.force and note.get("fitout", {}).get("source") == source(lv): print(f"{lv}: up to date"); flat += [lv] if "lightmap" not in note else []; continue
        found[lv] = build(lv, out, a.quiet)[0]; flat.append(lv)
    if a.out: return
    if found: gaps(found)
    if not a.no_unwrap: unwrap(flat)


if __name__ == "__main__": main()
