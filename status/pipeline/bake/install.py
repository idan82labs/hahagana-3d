#!/usr/bin/env python3
"""Last step of bake_all.sh: brings the models a storey was baked with, its maps, the irradiance volume and manifest.json into the app together.

    install.py L04 COPY --note                                          remember which models the app has now (when the frozen copy is made)
    install.py L04 COPY --rt-bake PROGRAM --work DIR [--out assets/bake] [--now]
    install.py L03,L04,L05 COPIES --rt-bake PROGRAM --work DIR --now     several storeys in one go: their maps wait in "ready", each has passed the comparison; COPIES holds one copy per storey

A model is only exchanged if the one in the app has other light map coordinates than the copy. If somebody has put a third version there since the copy was made, it is not overwritten:
the coordinates are made for that version (unwrap.py); if its surfaces lie in the same places of the map, it is installed, if not, nothing is and the storey needs a new bake. Nor is anything installed if the light differs too much from what the app shows now (`rt-bake test`; if the difference is wanted: ANYWAY=1). Everything is
copied next to its place first and then renamed, the manifest last, so the app never sees models and maps that do not belong together.
As long as there is a file "hold" in the work folder, only calls with --now install anything: somebody wants to look at the finished rooms first (rt-bake view --sheet)."""
import argparse, hashlib, json, os, shutil, struct, subprocess, sys, tempfile
from pathlib import Path
from tidy import tidy

ROOT = Path(__file__).resolve().parents[2]


def ids(p):
    """{storey: id of the atlas} of a model"""
    try:
        with open(p, "rb") as f: h = f.read(20); return json.loads(f.read(struct.unpack("<I", h[12:16])[0]))["asset"]["extras"]["lightmap"]["id"]
    except (OSError, KeyError, ValueError, struct.error): return {}


def shape(p):
    """fingerprint of everything in a model but the light map coordinates"""
    from unwrap import Glb
    with tempfile.TemporaryDirectory() as d: q = Path(d) / "m.glb"; shutil.copyfile(p, q); tidy(q); return Glb(q).base


def stamp(p): return (p.stat().st_mtime_ns, p.stat().st_size) if p.exists() else None


def renew(l, copy, m, work):
    """the app has a newer version of model m than the copy: the same light map coordinates for it. False if they come out differently"""
    with tempfile.TemporaryDirectory(dir=work) as d:
        d = Path(d); (d / "assets/geo").mkdir(parents=True); (d / "pipeline/bake").mkdir(parents=True); (d / "data").symlink_to((copy / "data").resolve()); shutil.copytree(copy / "pipeline/bake/atlas", d / "pipeline/bake/atlas")
        for p in (copy / "assets/geo").glob("*.glb"): (d / "assets/geo" / p.name).symlink_to(p.resolve())
        for p in (copy / "assets").iterdir():
            if p.name != "geo": (d / "assets" / p.name).symlink_to(p.resolve())
        q = d / m; q.unlink(); shutil.copyfile(ROOT / m, q); tidy(q)
        r = subprocess.run([sys.executable, ROOT / "pipeline/bake/unwrap.py", l, "--src", d, "--out", d])
        if r.returncode or ids(q) != ids(copy / m): return False
        shutil.copyfile(q, copy / m)
        for p in (d / "pipeline/bake/atlas").glob(f"{l}.*"): shutil.copyfile(p, copy / "pipeline/bake/atlas" / p.name) # same layout, notes on the new file
        return True


def compared(l, files, out):
    """fingerprints of the maps of a storey that waits and of those of the app it was compared with"""
    sha = lambda ps: {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(ps)}
    return {"new": sha(p for p in files.glob(f"{l}[AB]*") if p.suffix in (".json", ".air", ".lm")), "old": sha(out.glob(f"{l}[AB]*.lm"))}


def together(a):
    """the maps of several storeys at the same moment, so that new and old light never stand side by side. Only for maps: a storey with other models is installed on its own"""
    names, prev, stage, out = a.level.split(","), a.work / "prev", a.work / "stage", ROOT / a.out
    shutil.rmtree(stage, ignore_errors=True); stage.mkdir()
    for p in prev.glob("L??[AB].*"): shutil.copy2(p, stage / p.name)
    for l in names:
        ready = a.work / "ready" / l; mark = ready / "compared.json"
        if not mark.exists() or json.loads(mark.read_text()) != compared(l, ready, out): sys.exit(f"{l}: not compared with the maps the app has now, nothing installed (install.py {l} without --now)")
        for f in json.loads((a.copy / l / f"pipeline/bake/atlas/{l}.atlas.json").read_text())["files"]:
            if ids(ROOT / f["glb"]).get(l) != ids(a.copy / l / f["glb"]).get(l): sys.exit(f"{l}: {f['glb']} has other places in the map, nothing installed (install this storey on its own)")
        for p in ready.glob(f"{l}[AB]*"): shutil.copy2(p, stage / p.name)
    env = {k: v for k, v in os.environ.items() if k != "STATUS_DIR"}; subprocess.run([a.rt_bake, "pack", "--packed", "--work", stage, "--out", stage], check=True, env=env)
    man, now = json.loads((stage / "manifest.json").read_text()), json.loads((out / "manifest.json").read_text()); air = [man["volume"][k] for k in ("file", "tints")]
    if lost := [k for k in [*now["lightmaps"], *names] if k not in man["lightmaps"]]: sys.exit(f"nothing installed, {', '.join(lost)} would lose their light")
    named = {f for e in man["lightmaps"].values() if isinstance(e, dict) for v in "AB" for f in e["lm"].get(v, [])}; own = {f for f in named if f[:3] in names}
    if gone := [f for f in named - own if not (out / f).exists()]: sys.exit(f"nothing installed, maps of other storeys are missing in {out}: {', '.join(sorted(gone))}")
    new = [(stage / f, out / f) for f in [*sorted(own), *air, "manifest.json"] if not (out / f).exists() or (stage / f).read_bytes() != (out / f).read_bytes()]
    for s, d in new: shutil.copyfile(s, d.with_name(d.name + ".new"))
    for _, d in new: os.replace(d.with_name(d.name + ".new"), d)
    for l in names:
        for p in stage.glob(f"{l}[AB].*"): shutil.copy2(p, prev / p.name)
        shutil.rmtree(a.work / "ready" / l)
    print(f"{', '.join(names)}: installed together, {sum(d.suffix == '.lm' for _, d in new)} map files, {len(man['lightmaps'])} storeys in the manifest", flush=True)


def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); a.add_argument("level"); a.add_argument("copy", type=Path); a.add_argument("--note", action="store_true"); a.add_argument("--now", action="store_true"); a.add_argument("--rt-bake"); a.add_argument("--work", type=Path); a.add_argument("--out", type=Path, default=Path("assets/bake")); a = a.parse_args()
    if "," in a.level: return together(a)
    l, note, out = a.level, a.copy / "before.json", ROOT / a.out; atlas = json.loads((a.copy / f"pipeline/bake/atlas/{l}.atlas.json").read_text()); models = [f["glb"] for f in atlas["files"]]
    if a.note: note.write_text(json.dumps({m: {"id": ids(ROOT / m), "shape": shape(ROOT / m) if (ROOT / m).exists() else None} for m in models})); return
    # What the app shows now is known from the notes in "prev"; pack sees these and the new ones of this storey, whatever else is finished or under way in the work folder.
    prev, ready, stage = a.work / "prev", a.work / "ready" / l, a.work / "stage"; first = not prev.exists(); prev.mkdir(exist_ok=True)
    notes = lambda of, which: [p for p in sorted(of.glob(f"{which}[AB].*")) if p.suffix in (".json", ".air")]
    of, maps = (ready, ready) if a.now and ready.exists() else (a.work, a.work / "files")
    shutil.rmtree(stage, ignore_errors=True); stage.mkdir()
    for p in notes(a.work if first else prev, "L??") + notes(of, l): shutil.copy2(p, stage / p.name)
    for p in maps.glob(f"{l}[AB]_*.lm"): shutil.copy2(p, stage / p.name)
    before, change, seen = json.loads(note.read_text()), [], {m: stamp(ROOT / m) for m in models}; fresh = (a.copy / "next.txt").read_text().split("\n") if (a.copy / "next.txt").exists() else [] # what the copy took from NEXT
    for m in models:
        here = ids(ROOT / m)
        if here.get(l) and here.get(l) == ids(a.copy / m).get(l): continue      # the places of this storey are those of the app; what other storeys have in the model is their own affair
        if Path(m).stem == "bld_exterior" and (ROOT / m).exists(): # model of two storeys: the coordinates of the other one as they are in the app now
            from keep import neat, whole
            if b := whole(l, a.copy / m, neat(ROOT / m)[0]): (a.copy / m).write_bytes(b)
        new = ids(a.copy / m)
        if here == new: continue
        if (ROOT / m).exists() and shape(ROOT / m) not in (before[m].get("shape"), shape(a.copy / m)):
            print(f"{l}: {m} has been changed since the copy was made", flush=True)
            if not renew(l, a.copy, m, a.work): sys.exit(f"{l}: its surfaces have other places in the map now, nothing installed. Bake the storey again (FRESH=1)")
        change.append(m); shell = Path(m).stem
        # lists of things and lamps are data of the shell: only with a shell that was handed over together with them
        if shell.startswith("bld_L"): change += [f for f in (f"data/instances/{shell}.json", f"data/lights/{shell[4:]}.json") if m in fresh and f in fresh and (not (ROOT / f).exists() or (a.copy / f).read_bytes() != (ROOT / f).read_bytes())]
    # maps and manifest for the models as they will be
    drafts = a.copy / "install"; shutil.rmtree(drafts, ignore_errors=True); drafts.mkdir()
    for m in change:
        if m.endswith(".glb"): shutil.copyfile(a.copy / m, drafts / Path(m).name)
    env = {k: v for k, v in os.environ.items() if k != "STATUS_DIR"}; subprocess.run([a.rt_bake, "pack", "--packed", "--work", stage, "--out", stage, "--geo", drafts], check=True, env=env)
    man = json.loads((stage / "manifest.json").read_text()); air = [man["volume"][k] for k in ("file", "tints")]; dark = [k for k, e in man["lightmaps"].items() if isinstance(e, dict) for s in e["scale"].values() if max(s[0] + s[1]) < 1e-3]
    if dark: sys.exit(f"{l}: the maps of {', '.join(dark)} are black, nothing installed")
    if l not in man["lightmaps"]: sys.exit(f"{l}: the maps do not belong to the models, nothing installed")
    if not os.environ.get("ANYWAY"):
        v = max("AB", key=lambda v: (stage / f"{l}{v}.json").stat().st_mtime if (stage / f"{l}{v}.json").exists() else 0) # the variant that was finished last
        test = subprocess.run([a.rt_bake, "test", "--level", l, "--variant", v, "--files", stage, "--against", out, "--against-atlas", ROOT / "pipeline/bake/atlas", *(["--except", os.environ["EXCEPT"]] if os.environ.get("EXCEPT") else [])], env=dict(os.environ, STATUS_DIR=str(a.copy)))
        if test.returncode: sys.exit(f"{l}: nothing installed")
        lost = [k for k in (json.loads((out / "manifest.json").read_text())["lightmaps"] if (out / "manifest.json").exists() else {}) if k not in man["lightmaps"]]
        if lost: sys.exit(f"{l}: nothing installed, {', '.join(lost)} would lose their light, because {prev} knows nothing about them (ANYWAY=1: install all the same)")
    if (a.work / "hold").exists() and not a.now:
        shutil.rmtree(ready, ignore_errors=True); ready.mkdir(parents=True)
        for p in notes(stage, l) + [stage / f for f in (*air, "manifest.json")] + list(stage.glob("*.lm")): shutil.copy2(p, ready / p.name)
        if not os.environ.get("ANYWAY"): (ready / "compared.json").write_text(json.dumps(compared(l, ready, out)))
        print(f"{l}: finished, waits in {ready} for a look at its rooms (rt-bake view --sheet --bake {ready}); then install.py ... --now", flush=True); return
    named = {f for e in man["lightmaps"].values() if isinstance(e, dict) for v in "AB" for f in e["lm"].get(v, [])}; own = {f for f in named if f.startswith(l)}
    if gone := [f for f in named - own if not (out / f).exists()]: sys.exit(f"{l}: nothing installed, maps of other storeys are missing in {out}: {', '.join(sorted(gone))}")
    todo = [(a.copy / f, ROOT / f) for f in change] + [(stage / f, out / f) for f in sorted(own) + [*air, "manifest.json"] if not (out / f).exists() or (stage / f).read_bytes() != (out / f).read_bytes()]
    if change: todo = [(p, ROOT / "pipeline/bake/atlas" / p.name) for p in sorted((a.copy / "pipeline/bake/atlas").glob(f"{l}.*"))] + todo
    new = [(b.with_name(b.name + ".new"), b) for _, b in todo]
    for (src, _), (tmp, _) in zip(todo, new): tmp.parent.mkdir(parents=True, exist_ok=True); shutil.copyfile(src, tmp)
    if late := [m for m in change if m in seen and stamp(ROOT / m) != seen[m]]: # by somebody else, while the maps were compared
        for tmp, _ in new: tmp.unlink()
        sys.exit(f"{l}: nothing installed, {', '.join(late)} has just been changed. Start again")
    for tmp, b in new: os.replace(tmp, b)
    for f in [*out.glob("*.lm"), *out.glob("volume*.bin")]:                     # of sizes, variants or forms that are no longer used
        if f.name not in named.union(air): f.unlink()
    if any(f.startswith("data/instances/") for f in change): subprocess.run([sys.executable, ROOT / "pipeline/building/balconies.py"], check=True, stdout=subprocess.DEVNULL) # adds the furniture of the balconies
    for p in notes(stage, "L??" if first else l): shutil.copy2(p, prev / p.name)
    shutil.rmtree(ready, ignore_errors=True)
    print(f"{l}: installed {', '.join(Path(f).name for f in change) or 'no models'}, {sum(b.suffix == '.lm' for _, b in new)} map files, {len(man['lightmaps'])} storeys in the manifest", flush=True)


main()
