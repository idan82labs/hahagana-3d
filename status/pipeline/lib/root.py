"""Where a script finds its building (PIPELINE.md section 2).

    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib")); from root import HOME, ROOT, WORK

HOME  status/: code, engine, library of furniture, plants, materials …
ROOT  the building's folder, laid out like status/: environment variable SHOWCASE_ROOT, otherwise HOME (then it is STATUS)
WORK  drawings, masks, raw models, logs, caches: SHOWCASE_WORK, otherwise ROOT/work (STATUS: the scratch folder used so far)

Read and write `ROOT / "data/…"` and `ROOT / "assets/…"`; library files are there, too, as links (tools/library.json): never write to those.
"""
import json, os
from pathlib import Path

HOME = Path(__file__).resolve().parents[2]
ROOT = Path(os.environ["SHOWCASE_ROOT"]).expanduser().resolve() if os.environ.get("SHOWCASE_ROOT") else HOME
OWN = ROOT == HOME                                                       # STATUS itself
SCRATCH = Path(os.environ.get("SCRATCH") or "/tmp/claude-0/s/725425805060/scratchpad")      # scratch folder of the machine where STATUS is made; other computers have none
WORK = Path(os.environ["SHOWCASE_WORK"]).expanduser().resolve() if os.environ.get("SHOWCASE_WORK") else ROOT / "work" if not OWN else SCRATCH if SCRATCH.is_dir() else HOME / "work"


def read(name, default=None):
    """a JSON file of the building; `default` if it is not there (no default: an error that says which file is missing)"""
    f = ROOT / name
    if f.exists(): return json.loads(f.read_text())
    if default is None: raise SystemExit(f"{f}: not there")
    return default


def building():
    """building.json, {} for STATUS"""
    return read("building.json", {})


def levels():
    """storeys of data/levels.json, lowest first. `role` (ground, office, roof, basement), `plan` and `facade` (name in assets/geo/bld_facade_<name>.glb, None = no such file) are always there: a file without
    them is an older one of STATUS, whose first storey is the ground floor, whose last is the roof and whose first floor has a front of its own"""
    L = [dict(l) for l in read("data/levels.json")["levels"]]
    for i, l in enumerate(L):
        end = i in (0, len(L) - 1); l.setdefault("role", ("roof" if i else "ground") if end else "office"); l.setdefault("plan", l["id"]); l.setdefault("facade", None if end else "L01" if i == 1 else "typ")
    return L


def plans(*roles):
    """ids of the drawn storeys, lowest first, each once (storeys that look the same share one plan); with roles only those"""
    return list(dict.fromkeys(l["plan"] for l in levels() if not roles or l["role"] in roles))
