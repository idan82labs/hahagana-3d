#!/usr/bin/env python3
"""Partition walls, glazing and door openings of all office layouts: data/layouts/Lxx.json -> assets/geo/fitout_Lxx.glb

    python3 status/pipeline/fitout/partitions.py [L04 L02 ...] [--force] [--out DIR] [--quiet]

Without arguments: every level that has layouts; a level is skipped when nothing it was made from has changed (checksum of the inputs, kept in the file: asset.extras.fitout).
RUN IT AGAIN AFTER EVERY CHANGE OF THE LAYOUTS: as soon as fitout_Lxx.glb exists, the app shows no partitions for layouts that are missing in it.

Nodes  <office>/<layout>         all solid parts: plaster, skirting, profiles, accents        e.g. L04-05/plan
       <office>/<layout>/glass   panes, one quad each with uv 0..1 and _PANE = width, height, random, 4
Frame B like the shell, z = 0 on the finished floor; L06 serves the floors 6 to 10. _OFFICE = index of data/offices.json. UVs in metres, grain along v.
Which walls: every wall and door of the layout, at its drawn place. How they are built: partitions_plan.py (outlines), partitions_parts.py (bodies), partitions_accents.py (wood, felt,
colour, markings). Checks: partitions_check.py. Pictures: partitions_view.py. Doors are not part of the file: the runtime puts the leaves with their frames into the openings.
"""
import argparse, hashlib, json, os, struct, sys, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from partitions_plan import ROOT, Fit, Site  # noqa: E402
from partitions_accents import dress, portals  # noqa: E402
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
    for f in [here / f"partitions{q}.py" for q in ("", "_plan", "_parts", "_accents")] + [ROOT / f"data/plan/{level}.json", ROOT / "data/plan/common.json", ROOT / "data/offices.json", ROOT / "data/levels.json", ROOT / "pipeline/building/interior_plan.py"]:
        h.update(f.read_bytes() if f.exists() else b"-")
    for o, k, v in layouts(level): h.update(json.dumps([o, k, {q: v.get(q) for q in ("walls", "doors", "zones", "items", "extras")}], sort_keys=True).encode())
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


def gaps(found):
    """data/gaps/fitout_partitions.json: standing assumptions and what the last run complained about"""
    f = ROOT / "data/gaps/fitout_partitions.json"; old = json.loads(f.read_text()) if f.exists() else []; keep = [g for g in old if g.get("level") not in found]
    f.write_text(json.dumps(keep + [{"item": p.split(":")[0], "what_is_missing": p, "what_we_assumed": "built as described", "confidence": .5, "level": lv} for lv, P in found.items() for p in P], ensure_ascii=False, indent=1) + "\n")


def main():
    a = argparse.ArgumentParser(); a.add_argument("levels", nargs="*"); a.add_argument("--force", action="store_true"); a.add_argument("--quiet", action="store_true"); a.add_argument("--out"); a = a.parse_args()
    out = Path(a.out) if a.out else ROOT / "assets/geo"; levels = a.levels or [f"L0{i}" for i in range(1, 7) if (ROOT / f"data/layouts/L0{i}.json").exists()]; found = {}
    for lv in levels:
        f = out / f"fitout_{lv}.glb"
        if not layouts(lv): print(f"{lv}: no layouts"); continue
        if not a.force and f.exists() and head(f)["asset"].get("extras", {}).get("fitout", {}).get("source") == source(lv): print(f"{lv}: up to date"); continue
        found[lv] = build(lv, out, a.quiet)[0]
    if found and not a.out: gaps(found)


if __name__ == "__main__": main()
