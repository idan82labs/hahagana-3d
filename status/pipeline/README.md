# pipeline/: from an architect's plans to a showcase

How people use it: `buildings/README.md`. What goes in and out, all formats, who writes what: `status/PIPELINE.md`. This page: how the driver works and how to add something to it.

| File | Does |
|---|---|
| `showcase.py` | commands `doctor new run status serve release link clean`; the list of stages and what each one reads and writes |
| `lib/root.py`, `../tools/root.mjs` | which building a script works for: `HOME` = status/, `ROOT` = `SHOWCASE_ROOT` or STATUS itself, `WORK`; storeys with their roles |
| `lib/steps.py` | runs steps: fingerprints, order, memory, logs, what to do when one fails |
| `lib/doctor.py`, `requirements.txt`, `setup.sh` | what a computer must have |
| `bake/light.py` | stage `light`: calls `bake/unwrap.py`, `rt-bake` (`engine/crates/rt-bake`), `rooms/rooms.py` |
| `../tools/library.json` | which files of STATUS every building may see (as links); everything else is a building's own |

**A step runs only when it has to.** Its fingerprint is made of its inputs (contents, for some files only certain keys), of its code (everything its entry script imports, and its folder) and of its options, and stands in `work/stages.json`. Same fingerprint and all outputs there: nothing to do. `status` says for each step what has changed. A step that writes into the files of another one (furniture into the storeys) names it in `since` and runs again after it. Steps without a common dependency run side by side as far as cores and memory go; one that the system stops for lack of memory is started again.

**A part of its own** has an entry script (`read/cli.py`, else `run.py`), run with `SHOWCASE_ROOT` set and `status/` as the current folder. `--list` prints names of steps that can run side by side, `--only NAME` runs one. Exit code 0 = fine, 3 = a question has to be answered first (the last lines say which), else failed. It writes raw GLBs to `assets/geo/` (the driver keeps them in `work/raw/`, the baker and `pack` read them there) and never opens a link into the library for writing. A new Python package goes into `requirements.txt`: `lib/test_driver.py` fails when one is missing.

**Light for any building.** `work/light/` is the folder that `rt-bake` takes for its project (`STATUS_DIR`): data, unpacked models and `bake.json` with place, bearing, hours of the sun, grid and heights of the light volume, names of the surroundings (`engine/crates/rt-bake/src/house.rs`). STATUS has no such file and gets the numbers it always had. Storeys without `fitout_<level>.glb` are baked as variant B, with one as A.

| `--quality` | map | samples per texel | what else |
|---|---|---|---|
| `draft` | 1024 px | 6 | mirrors for phones |
| `full` | 2048 px | 32 | mirrors and closed rooms for phones (half a minute a storey; without them a phone draws up to three times the geometry), light of the day for the place, picture behind the loading line |

**Tools for any building** (`--root DIR` or `SHOWCASE_ROOT`): `serve shot preview pack poster limits release visit`. Without it they work on STATUS as before.

Tests: `python3 status/pipeline/lib/test_driver.py` (10 s, standard library), `cd status/engine && cargo test --release -p rt-core -p rt-bake`.
