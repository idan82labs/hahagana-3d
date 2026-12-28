#!/usr/bin/env python3
"""Partition walls, glazing and door openings of all office layouts: data/layouts/Lxx.json -> assets/geo/fitout_Lxx.glb

    python3 status/pipeline/fitout/partitions.py [L04 L02 ...] [--plan] [--force] [--quiet] [--out DIR] [--no-unwrap]

Without arguments: every level that has layouts. Only layouts whose inputs have changed are built again, the others are copied (checksums in the file: asset.extras.fitout.keys).
RUN IT AGAIN AFTER EVERY CHANGE OF THE LAYOUTS: for layouts that are missing in the file the app shows only simple walls.

BAKED LAYOUTS STAY AS THEY ARE, byte for byte: the layout of each office that carries lightmap coordinates in the installed file (the one that is shown first) keeps the geometry its light was
computed for. The other layouts are never baked and always renewed. Baked layouts that data or scripts would change by now are listed in the output and in the file (asset.extras.fitout.kept).
--plan renews them too and writes new lightmap coordinates (pipeline/bake/unwrap.py). The baked light of such a level is void from then on, so do that only together with the next bake.
With --out the result goes to DIR and nothing in assets/geo changes; baked layouts are still taken from assets/geo.
IN A FRESH CLONE assets/geo holds compressed copies (tools/pack.mjs). They count as up to date as long as nothing has changed. After a change a level without baked light is built completely; one
with baked light is left alone with a message, because its baked layouts cannot be taken over from a compressed copy: put the original back, or use --plan and bake again.

Nodes  <office>/<layout>         all solid parts: plaster, skirting, profiles, accents        e.g. L04-05/plan
       <office>/<layout>/glass   panes, one quad each with uv 0..1 and _PANE = width, height, random, 4
Frame B like the shell, z = 0 on the finished floor; L06 serves the floors 6 to 10. _OFFICE = index of data/offices.json. UVs in metres, grain along v.
Which walls: every wall and door of the layout, at its drawn place. How they are built: partitions_plan.py (outlines), partitions_parts.py (bodies), partitions_accents.py (wood, felt,
colour, markings). Checks: partitions_check.py. Pictures: partitions_view.py. Doors are not part of the file: the runtime puts the leaves with their frames into the openings.
"""
import argparse, hashlib, json, os, shutil, subprocess, sys, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from partitions_plan import HOME, OWN, ROOT, Fit, Site  # noqa: E402
from partitions_accents import dress, fittings, portals  # noqa: E402
from partitions_keep import Glb, compose, head, mark, packed, proof, triangles  # noqa: E402
from partitions_parts import Model  # noqa: E402
from meshkit import Kit  # noqa: E402
from plans import floors  # noqa: E402

LAYOUTS = ("plan", "open", "exec", "clinic", "studio", "shell")
LIMIT = 25000                                        # triangles per floor and layout


def layouts(level):
    """[(office, layout, data)], the drawn layout first"""
    f = ROOT / f"data/layouts/{level}.json"; J = json.loads(f.read_text()) if f.exists() else {}; out = []; have = None if OWN else {q["id"] for q in offices()}      # common rooms of other buildings have furniture there, no partitions
    for o, L in J.items():
        if o == "common" or not isinstance(L, dict) or have is not None and o not in have: continue
        out += [(o, k, v) for k, v in L.items() if isinstance(v, dict) and "walls" in v]
    return sorted(out, key=lambda q: LAYOUTS.index(q[1]) if q[1] in LAYOUTS else 9)


def offices():
    O = json.loads((ROOT / "data/offices.json").read_text()); return O if isinstance(O, list) else O.get("offices", list(O.values()))


def first(level):
    """{office: layout that is shown first}"""
    return {q["id"]: q.get("layout_default") or "plan" for q in offices() if q["id"].startswith(level)}


def keys(level, lay=None):
    """{office/layout: checksum of everything its partitions depend on}"""
    h = hashlib.sha1(); here = Path(__file__).resolve().parent; J = lambda q: json.dumps(q, sort_keys=True).encode()
    for f in [here / f"partitions{q}.py" for q in ("_plan", "_parts", "_accents")] + [ROOT / "data/levels.json", HOME / "pipeline/building/interior_plan.py"]: h.update(f.read_bytes() if f.exists() else b"-")
    for f in (ROOT / f"data/plan/{level}.json", ROOT / "data/plan/common.json"): h.update(J({k: v for k, v in json.loads(f.read_text()).items() if not k.startswith("notes") and k != "dims"}) if f.exists() else b"-")
    h.update(repr(sorted((i, [round(c, 3) for c in g.bounds]) for i, g, *_ in fittings(level))).encode()); F = json.loads((ROOT / "data/furniture.json").read_text()); F = F.get("items", F); h.update(J({k: v.get("sizes") for k, v in F.items() if v.get("sizes")}))
    c = h.hexdigest(); ix = {q["id"]: q["index"] for q in offices()}; box = lambda v: {i["id"]: (F.get(i["id"]) or {}).get("bbox") for q in ("items", "extras") for i in v.get(q) or [] if i.get("id")}
    return {f"{o}/{k}": hashlib.sha1(J([c, ix.get(o), box(v), [v.get(q) or [] for q in ("walls", "doors", "zones", "items", "extras")]])).hexdigest()[:12] for o, k, v in (layouts(level) if lay is None else lay)}


def build(level, out, quiet=False, plan=False, force=False):
    """brings one model up to date; [messages] of the whole level, None if nothing had to be done"""
    t = time.time(); f, here = out / f"fitout_{level}.glb", ROOT / f"assets/geo/fitout_{level}.glb"; data = layouts(level); K, D = keys(level, data), first(level)
    if here.exists() and packed(here) and not OWN: baked = None                               # what `pack` made of the last run; its light is made anew with these walls
    elif here.exists() and packed(here):                                                     # a fresh clone: the repository holds compressed copies
        e = head(here)["asset"].get("extras") or {}; H = (e.get("fitout") or {}).get("keys") or {}; new = [n for n in K if H.get(n) != K[n]]
        if not (plan or force or new) and (not f.exists() or packed(f)):
            if f.resolve() != here.resolve(): out.mkdir(parents=True, exist_ok=True); shutil.copyfile(here, f)
            print(f"{level}: up to date (compressed copy from the repository)"); return None
        if (e.get("lightmap") or {}).get("id") and not plan: raise SystemExit(f"{level}: nothing written. {len(new)} layouts are older than data or scripts ({' '.join(new[:6])}{' ...' if len(new) > 6 else ''}), but assets/geo/fitout_{level}.glb is the compressed copy from the repository: the layouts with baked light cannot be taken over from it.\nEither put the original file back, or renew the whole level with --plan and bake its light again (pipeline/bake).")
        baked = None
    else: baked = Glb(here) if here.exists() else None
    old = Glb(f) if f.exists() and not packed(f) else baked
    note = (old.extras.get("fitout") or {}) if old else {}; H = note.get("keys") or {}; kept = set(note.get("kept") or []) if H else set(); lit = [n for n in baked.lit(D) if n in K] if baked else []
    todo = [n for n in K if force or H.get(n) != K[n] or (plan and n in kept)]
    if not todo and f.exists() and list(H) == list(K) and (plan or not lit or not proof(old, baked, D)[0]): print(f"{level}: up to date{behind(sorted(kept))}"); return None
    out.mkdir(parents=True, exist_ok=True); tmp = out / f"fitout_{level}.glb.{os.getpid()}.tmp"; kit, problems, notes = Kit(), [p for p in note.get("problems") or [] if p.split(": ")[0] in K and p.split(": ")[0] not in todo], []; S = Site(level) if todo else None
    for o, k, lay in data:
        if f"{o}/{k}" not in todo: continue
        ix = S.L.ix.get(o)
        if ix is None: problems.append(f"{o}/{k}: office is not in data/offices.json, no office number"); ix = 0
        try: F = Fit(S, o, k, lay, portals); M = Model(F, kit, ix); dress(M); M.build(); problems += F.problems; notes += F.notes
        except Exception as e:
            if OWN: raise
            problems.append(f"{o}/{k}: partitions left out or unfinished, {e.__class__.__name__}: {e}")      # other buildings: the office stays open, the storey goes on
    if todo: kit.save(tmp, quiet=True)
    new = Glb(tmp).layouts if todo else {}; L = {n: (new if n in todo else old.layouts).get(n, []) for n in K}                                                             # as data and scripts have it now
    other = [n for n in lit if (n not in todo and n in kept) or mark(L[n], False) != mark(baked.layouts[n], False)]; carry = bool(lit) and not (plan and other)
    if carry: L.update({n: baked.layouts[n] for n in lit})
    kept = other if carry else []; tris = {}
    for n, q in L.items(): k = n.split("/")[1]; tris[k] = tris.get(k, 0) + triangles(q)
    problems += [f"{level}/{k}: {n} triangles, more than {LIMIT}" for k, n in tris.items() if n > LIMIT]; compose(tmp, L.values(), {"fitout": {"layouts": sorted(tris), "triangles": tris, "kept": kept, "problems": problems, "keys": K}}, baked.light if carry else None)
    if carry and (bad := proof(tmp, here, D)[0]): tmp.unlink(); raise SystemExit(f"{level}: nothing written, layouts with baked light would change: {bad}")
    OWN or __import__("planes").apart(str(tmp), .0005)                       # faces of two materials in one plane
    tmp.replace(f); print(f"{level}: {len(todo)} of {len(K)} layouts built, triangles {tris}, {f.stat().st_size / 1e6:.2f} MB, {len(problems)} problems, {time.time() - t:.1f} s{behind(kept)}")
    if not quiet:
        for p in problems: print("  !", p)
        for p in notes: print("  -", p)
    return problems


def behind(kept):
    """remark on layouts that are older than data and scripts"""
    return f"; kept as baked, renew with --plan for the next bake: {' '.join(kept)}" if kept else ""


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
    f.parent.mkdir(parents=True, exist_ok=True); f.write_text(json.dumps([dict(zip(("item", "what_is_missing", "what_we_assumed", "confidence"), q)) for q in STANDING if OWN or q[0] != "low walls"] + sorted(keep + new, key=lambda g: g["item"]), ensure_ascii=False, indent=1) + "\n")


def unwrap(levels):
    """lightmap coordinates for the light baker, written into the models by its own tool; the same geometry keeps the same coordinates"""
    if levels: subprocess.run([str(HOME / "tools/heavy"), sys.executable, str(HOME / "pipeline/bake/unwrap.py"), *levels, "--jobs", "1"], check=False, env={"HEAVY_LANE": "bake", **os.environ})


def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); a.add_argument("levels", nargs="*"); a.add_argument("--plan", action="store_true"); a.add_argument("--force", action="store_true"); a.add_argument("--quiet", action="store_true"); a.add_argument("--out"); a.add_argument("--no-unwrap", action="store_true"); a = a.parse_args()
    out = Path(a.out) if a.out else ROOT / "assets/geo"; levels = a.levels or [v for v in floors() if (ROOT / f"data/layouts/{v}.json").exists()]; found, dark, failed = {}, [], []
    if not OWN and os.environ.get("SHOWCASE_LEVEL") != ",".join(levels):        # the height of the ceilings is a constant of the process: one for each storey
        return max(subprocess.run([sys.executable, __file__, v, *(f"--{k}" for k in ("plan", "force", "quiet") if getattr(a, k)), *(["--out", a.out] if a.out else [])], env={**os.environ, "SHOWCASE_LEVEL": v}).returncode for v in levels)
    for lv in levels:
        if not layouts(lv): print(f"{lv}: no layouts"); continue
        try: p = build(lv, out, a.quiet, a.plan, a.force)
        except SystemExit as e: print(e); failed.append(lv); continue
        if p is not None: found[lv] = p
        if not packed(out / f"fitout_{lv}.glb") and not (head(out / f"fitout_{lv}.glb")["asset"]["extras"].get("lightmap") or {}).get("id"): dark.append(lv)      # no lightmap coordinates yet
    if a.out: return int(bool(failed))
    if found: gaps(found)
    if OWN and not a.no_unwrap: unwrap(dark)                                     # other buildings: stage `light`
    return int(bool(failed))


if __name__ == "__main__": sys.exit(main())
