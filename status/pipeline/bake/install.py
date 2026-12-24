#!/usr/bin/env python3
"""Last step of bake_all.sh: brings the models a storey was baked with, its maps, the irradiance volume and manifest.json into the app together.

    install.py L04 COPY --note                                          remember which models the app has now (when the frozen copy is made)
    install.py L04 COPY --rt-bake PROGRAM --work DIR [--out assets/bake] [--now]

A model is only exchanged if the one in the app has other light map coordinates than the copy. If somebody has put a third version there since the copy was made, nothing is installed:
that storey needs a new bake. Nor is anything installed if the light differs too much from what the app shows now (`rt-bake test`; if the difference is wanted: ANYWAY=1). Everything is
copied next to its place first and then renamed, the manifest last, so the app never sees models and maps that do not belong together.
As long as there is a file "hold" in the work folder, only calls with --now install anything: somebody wants to look at the finished rooms first (rt-bake view --sheet)."""
import argparse, json, os, shutil, struct, subprocess, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def ids(p):
    """{storey: id of the atlas} of a model"""
    try:
        with open(p, "rb") as f: h = f.read(20); return json.loads(f.read(struct.unpack("<I", h[12:16])[0]))["asset"]["extras"]["lightmap"]["id"]
    except (OSError, KeyError, ValueError, struct.error): return {}


def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); a.add_argument("level"); a.add_argument("copy", type=Path); a.add_argument("--note", action="store_true"); a.add_argument("--now", action="store_true"); a.add_argument("--rt-bake"); a.add_argument("--work", type=Path); a.add_argument("--out", type=Path, default=Path("assets/bake")); a = a.parse_args()
    l, note, out = a.level, a.copy / "before.json", ROOT / a.out; atlas = json.loads((a.copy / f"pipeline/bake/atlas/{l}.atlas.json").read_text()); models = [f["glb"] for f in atlas["files"]]
    if a.note: note.write_text(json.dumps({m: ids(ROOT / m) for m in models})); return
    before, change = json.loads(note.read_text()), []
    for m in models:
        new, here = ids(a.copy / m), ids(ROOT / m)
        if here == new: continue
        if here != before[m]: sys.exit(f"{l}: {m} has been replaced since the copy was made, nothing installed. Bake the storey again (FRESH=1)")
        change.append(m); shell = Path(m).stem
        if shell.startswith("bld_L"): change += [f for f in (f"data/instances/{shell}.json", f"data/lights/{shell[4:]}.json") if (a.copy / f).exists() and (not (ROOT / f).exists() or (a.copy / f).read_bytes() != (ROOT / f).read_bytes())]
    # maps and manifest for the models as they will be
    drafts = a.copy / "install"; shutil.rmtree(drafts, ignore_errors=True); drafts.mkdir()
    for m in change:
        if m.endswith(".glb"): shutil.copyfile(a.copy / m, drafts / Path(m).name)
    env = {k: v for k, v in os.environ.items() if k != "STATUS_DIR"}; files = a.work / "files"; subprocess.run([a.rt_bake, "pack", "--work", a.work, "--out", files, "--geo", drafts], check=True, env=env)
    man = json.loads((files / "manifest.json").read_text()); dark = [k for k, e in man["lightmaps"].items() if isinstance(e, dict) for s in e["scale"].values() if max(s[0] + s[1]) < 1e-3]
    if dark: sys.exit(f"{l}: the maps of {', '.join(dark)} are black, nothing installed")
    if not os.environ.get("ANYWAY"):                                            # the variant that was finished last
        v = max("AB", key=lambda v: (a.work / f"{l}{v}.json").stat().st_mtime if (a.work / f"{l}{v}.json").exists() else 0)
        test = subprocess.run([a.rt_bake, "test", "--level", l, "--variant", v, "--files", files, "--against", ROOT / a.out, "--against-atlas", ROOT / "pipeline/bake/atlas"], env=dict(os.environ, STATUS_DIR=str(a.copy)))
        if test.returncode: sys.exit(f"{l}: nothing installed")
    lost = [k for k in (json.loads((out / "manifest.json").read_text())["lightmaps"] if (out / "manifest.json").exists() else {}) if k not in man["lightmaps"]]
    if lost: sys.exit(f"{l}: nothing installed, {', '.join(lost)} would lose their light: maps in {files} for models that are not installed yet. Install these storeys first")
    if (a.work / "hold").exists() and not a.now: print(f"{l}: finished, waits for a look at its rooms (rt-bake view --sheet --bake {files}); then install.py ... --now", flush=True); return
    named = {f for e in man["lightmaps"].values() if isinstance(e, dict) for v in "AB" for f in e["lm"].get(v, [])}
    todo = [(a.copy / f, ROOT / f) for f in change] + [(files / f, out / f) for f in sorted(named) + ["volume.bin", "volume_tint.bin", "manifest.json"] if not (out / f).exists() or (files / f).read_bytes() != (out / f).read_bytes()]
    if change: todo = [(p, ROOT / "pipeline/bake/atlas" / p.name) for p in sorted((a.copy / "pipeline/bake/atlas").glob(f"{l}.*"))] + todo
    new = [(b.with_name(b.name + ".new"), b) for _, b in todo]
    for (src, _), (tmp, _) in zip(todo, new): tmp.parent.mkdir(parents=True, exist_ok=True); shutil.copyfile(src, tmp)
    for tmp, b in new: os.replace(tmp, b)
    for f in out.glob("*.lm"):                                                  # of sizes or variants that are no longer used
        if f.name not in named: f.unlink()
    print(f"{l}: installed {', '.join(Path(f).name for f in change) or 'no models'}, {sum(b.suffix == '.lm' for _, b in new)} map files, {len(man['lightmaps'])} storeys in the manifest", flush=True)


main()
