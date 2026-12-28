#!/usr/bin/env python3
"""A showcase of a building from its plans, step by step: what goes in, what comes out and who does what stands in status/PIPELINE.md, how to work with it in buildings/README.md.

    showcase.py doctor                       what this computer lacks, and how to install it
    showcase.py new ID [--plans FILE …] [--add] [--name NAME] [--name-he NAME] [--lat DEG --lon DEG] [--bearing DEG] [--storeys N]     folder buildings/ID with a first building.json
    showcase.py run ID [--from STAGE] [--to STAGE] [--only STAGE,…] [--quality draft|full] [--jobs N] [--force]                the stages that have something to do
                       stages: read plan check shell fitout site views light pack test
                       --plans truth: takes truth/data instead of reading drawings (tests)
    showcase.py status ID                    what has run, what would run now and why
    showcase.py serve ID [--port 8080] [--lan]                                                                                 look at it; --lan: for a phone in the same network, too
    showcase.py release ID --out DIR [--no-check]                                                                              a folder for any web server, opened once in a browser to see that it works
    showcase.py link ID                      links to the library and to the viewer (made anew by every other command)
    showcase.py clean ID [--all]             removes what can be made again: caches and raw samples; --all: everything but the source

ID is a name below buildings/ or the path of any folder.
"""
import argparse, json, os, re, shutil, subprocess, sys, time
from pathlib import Path

HERE = Path(__file__).resolve().parent; HOME = HERE.parent; REPO = HOME.parent; sys.path[:0] = [str(HERE / "lib"), str(HERE / "bake")]
VENV = REPO / "buildings/.venv"                                                                 # made by setup.sh where the system's Python does not take packages
if (VENV / "bin/python").exists() and sys.prefix == sys.base_prefix: os.execv(VENV / "bin/python", [str(VENV / "bin/python"), *sys.argv])


def folder(name):
    """ID or path → the building's folder"""
    p = Path(name).expanduser(); q = p.resolve() if p.is_dir() or len(p.parts) > 1 else REPO / "buildings" / name
    if q == HOME: raise SystemExit("this is STATUS itself; the driver only works on other buildings")
    if not re.fullmatch(r"[a-z0-9][a-z0-9_-]*", q.name): raise SystemExit(f"{q.name}: small letters, digits, - and _ only (the name stands in addresses)")
    return q


def lines(v, at=0, wide=150):
    """JSON for people: whatever fits into one line stands in one line"""
    one = json.dumps(v, ensure_ascii=False)
    if not isinstance(v, (dict, list)) or not v or (at and len(one) + at <= wide): return one
    pad = " " * (at + 1); body = [f"{json.dumps(k, ensure_ascii=False)}: {lines(x, at + 1, wide - len(k))}" for k, x in v.items()] if isinstance(v, dict) else [lines(x, at + 1, wide) for x in v]
    a, b = "{}" if isinstance(v, dict) else "[]"; return f"{a}\n{pad}" + f",\n{pad}".join(body) + f"\n{' ' * at}{b}"


def save(f, v): f.parent.mkdir(parents=True, exist_ok=True); t = f.with_name(f.name + ".tmp"); t.write_text(lines(v) + "\n"); t.replace(f)
def env(root): return {**os.environ, "SHOWCASE_ROOT": str(root)}


# --- new ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------
KINDS = {".pdf", ".dxf", ".dwg", ".png", ".jpg", ".jpeg", ".tif", ".tiff"}
OTHERS = {".dwf": "a DWF", ".dwfx": "a DWF", ".rvt": "a Revit model", ".ifc": "an IFC model", ".pln": "an ArchiCAD model", ".skp": "a SketchUp model"}


def first(a, root):
    """a first building.json: everything a viewer needs has a sensible value, and what nobody has said stands in `assumed`"""
    said = lambda v, other: other if v is None else v; name = said(a.name, re.sub(r"[-_]", " ", root.name).title()); A = []
    def take(path, v, other):
        if v is None: A.append(path)
        return said(v, other)
    b = {"schema": "showcase-building/1", "id": root.name, "name": {"en": take("name.en", a.name, name), "he": take("name.he", a.name_he, name)}, "tagline": {"en": "", "he": ""}, "address": {"en": said(a.address, ""), "he": said(a.address_he, "")},
         "links": {"website": a.website, "phone": None, "maps": None}, "brand": {"color": said(a.color, "#c8a06a"), "logo": None},
         "place": {"lat": take("place.lat", a.lat, 32.08), "lon": take("place.lon", a.lon, 34.79), "tz": said(a.tz, "Asia/Jerusalem"), "date": "04-21", "bearing": take("place.bearing", a.bearing, 90.0)},
         "sheets": [], "storeys": {"ground": take("storeys.ground", a.ground_h, 4.8), "office": take("storeys.office", a.office_h, 3.6), "count": a.storeys}, "slab": .35, "ceiling": 2.8,
         "style": {"facade": {"main": take("style.facade.main", a.facade, "curtain"), "cladding": "stone_beige_slabs", "frame": "metal_coated", "module": None, "spandrel": True, "fins": False, "window": {"sill": .9, "head": 2.7}},
                   "interior": "white", "roof": {"plant": True, "terrace": False, "pv": True}, "ground": take("style.ground", None, "glazed")},
         "site": {"kind": "plot", "street": None, "parking": None, "trees": 14}}
    if a.storeys is None: A.append("storeys.count"); del b["storeys"]["count"]
    return {**b, "assumed": A + ["slab", "ceiling"]}


def new(a):
    root = folder(a.id); known = root / "building.json"; plans = {re.sub(r"[^\w.\-]+", "_", f.name): f for f in (Path(f).expanduser() for f in a.plans or [])}
    for f in plans.values(): # everything is asked before anything is written
        kind = f.suffix.lower()
        if not f.exists(): raise SystemExit(f"{f}: not there")
        if kind in OTHERS: raise SystemExit(f"{f.name}: {OTHERS[kind]} cannot be read. Ask the architect for the floor plans as DXF, or as a PDF exported from the drawing program")
        if kind not in KINDS: raise SystemExit(f"{f.name}: plans come as PDF, DXF, PNG, JPG or TIFF")
        if kind == ".dwg": raise SystemExit(f"{f.name}: please save the DWG as DXF first (any CAD program, or the free ODA File Converter)")
    there = sorted(p.name for p in (root / "input").glob("*") if p.suffix.lower() in KINDS and p.name not in plans)
    if plans and there and not a.add: raise SystemExit(f"{short(root)} is a building already, with {', '.join(there)}; nothing was changed. Another building needs another short name. If these are more sheets of the same one: the same command with --add")
    (root / "input").mkdir(parents=True, exist_ok=True)
    for name, f in plans.items():
        if f.resolve() != (root / "input" / name).resolve(): shutil.copyfile(f, root / "input" / name)
    if known.exists() and not a.force: print(f"{known}: is there already and stays as it is")
    else: save(known, first(a, root)); print(f"{known}: written; please look at the values listed under \"assumed\"")
    if not (root / "corrections.json").exists(): save(root / "corrections.json", {"schema": "showcase-corrections/1", "items": []})
    link(root); got = sorted(p.name for p in (root / "input").iterdir() if p.suffix.lower() in KINDS)
    print(f"plans in input/: {', '.join(got) or 'none yet'}\nnext: {'' if got else 'put the plans into ' + str(root / 'input') + ', then '}python3 {short(__file__)} run {a.id}")


def short(p):
    p = Path(p).resolve()
    try: return p.relative_to(Path.cwd())
    except ValueError: return p


# --- links --------------------------------------------------------------------------------------------------------------------------------------------------------------------------
def pattern(p):
    p = re.sub(r"([.+^$()|\[\]\\])", r"\\\1", p); p = re.sub(r"\{([^}]*)\}", lambda m: "(" + m[1].replace(",", "|") + ")", p); return re.compile(p.replace("**", "\0").replace("*", "[^/]*").replace("\0", ".*") + r"\Z")


def library():
    """names of the files of status/ that every building may see (tools/library.json)"""
    L = json.loads((HOME / "tools/library.json").read_text()); yes, no = ([pattern(p) for p in L[k]] for k in ("files", "not")); out = []
    for top in sorted({p.split("/")[0] for p in L["files"]}):
        for d, sub, files in os.walk(HOME / top):
            sub.sort(); r = os.path.relpath(d, HOME).replace(os.sep, "/")
            out += [n for f in sorted(files) if any(p.match(n := f"{r}/{f}") for p in yes) and not any(p.match(n) for p in no)]
    return L["code"], out


def point(at, to):
    """link at → to (relative, so that the repository can be moved); a real file that stands there stays"""
    want = os.path.relpath(to, at.parent)
    if at.is_symlink():
        if os.readlink(at) == want: return 0
        at.unlink()
    elif at.exists(): return 0
    at.parent.mkdir(parents=True, exist_ok=True); at.symlink_to(want); return 1


def link(root, quiet=False):
    """links to the viewer, to three.js and to every file of the library; links to files that are gone or no longer belong to the library go"""
    code, files = library(); n = sum(point(root / p, HOME / p) for p in code + files); point(root.parent / "vendor", REPO / "vendor"); have = set(files); gone = 0
    for top in ("assets", "data"):
        for d, sub, names in os.walk(root / top):
            for f in names + [s for s in sub if os.path.islink(os.path.join(d, s))]:
                p = Path(d) / f; r = p.relative_to(root).as_posix()
                if p.is_symlink() and r not in have and Path(os.path.abspath(p.parent / os.readlink(p))).is_relative_to(HOME): p.unlink(); gone += 1
    emblem(root)
    if not quiet: print(f"{root.name}: {len(code) + len(files)} links to the viewer and the library ({n} new, {gone} removed)")
    return n + gone


def emblem(root):
    """assets/ui/logo-mark.svg, the sign in the browser's tab: brand.mark or brand.logo of building.json (a file in the building's folder), else the outline of a floor in the building's colour"""
    b = json.loads((root / "building.json").read_text()) if (root / "building.json").exists() else {}; B = b.get("brand") or {}; ui = root / "assets/ui"
    for k, name in (("logo", "logo"), ("mark", "logo-mark"), ("logo", "logo-mark")):
        f = root / B[k] if B.get(k) else None
        if f and f.is_file() and f.parent != ui and not (name == "logo-mark" and k == "logo" and B.get("mark")): ui.mkdir(parents=True, exist_ok=True); shutil.copyfile(f, ui / (name + f.suffix.lower()))
    if (ui / "logo-mark.svg").exists() and (B.get("mark") or B.get("logo")): return
    P = sorted((root / "data/plan").glob("L*.json")); O = json.loads(P[min(1, len(P) - 1)].read_text()).get("outline") if P else None; O = O or [[0, 0], [30, 0], [30, 18], [0, 18]]
    x0, y0 = (min(p[k] for p in O) for k in (0, 1)); w, h = (max(p[k] for p in O) - v for k, v in ((0, x0), (1, y0))); s = 84 / max(w, h, 1); at = lambda p: f"{50 + (p[0] - x0 - w / 2) * s:.1f} {50 - (p[1] - y0 - h / 2) * s:.1f}"
    t = f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100"><path fill="{B.get("color") or "#c8a06a"}" d="M{"L".join(map(at, O))}Z"/></svg>\n'; ui.mkdir(parents=True, exist_ok=True); f = ui / "logo-mark.svg"
    if not f.exists() or f.read_text() != t: f.write_text(t)


# --- look at it ---------------------------------------------------------------------------------------------------------------------------------------------------------------------
def serve(a):
    root = folder(a.id)
    if not root.is_dir(): raise SystemExit(f"{root}: there is no such building; `new` makes one")
    link(root, True); sys.exit(subprocess.call(["node", str(HOME / "tools/serve.mjs"), str(a.port), *(["--lan"] if a.lan else [])], env=env(root)))


# --- stages -------------------------------------------------------------------------------------------------------------------------------------------------------------------------
PY, PLAN, NEED = sys.executable, ["data/plan/*.json", "data/levels.json", "data/frames.json", "data/offices.json"], [("data/levels.json", "plan"), ("data/plan/*.json", "plan")]
HOUSE = [*PLAN[:3], "data/offices.json:-views"]                                                  # the plans as input; what the stage `views` adds to the offices does not make the others run again
AFTER = {"read": [], "plan": ["read"], "check": ["plan"], "shell": ["plan"], "fitout": ["shell"], "site": ["plan"], "views": ["fitout", "site"], "light": ["shell", "fitout", "site"], "pack": ["light", "views"], "test": ["pack"]}   # a stage waits for those it builds on, as far as they run at all


def engine(root):
    """lib/steps.py for this building"""
    os.environ["SHOWCASE_ROOT"] = str(root); import steps; return steps


def whole(S, script, since=None, **k):
    """the steps of a part: one for each name that `script --list` prints, or a single one. since(name) = steps after whose run it has to run again. Its code: everything it imports, and its folder"""
    f = HOME / script; stage = k.pop("stage"); names = []; k["code"] = [os.path.dirname(script), *S.reach(script)[0]]
    if not f.exists(): S.say(stage, f"left out: status/{script} is not there"); return []
    if re.search(r"[\"']--list[\"']", f.read_text()):
        r = subprocess.run([PY, str(f), "--list"], cwd=HOME, env=env(S.ROOT), capture_output=True, text=True)
        if r.returncode: raise S.Stop(f"{script} --list failed:\n    " + "\n    ".join((r.stderr or r.stdout).strip().splitlines()[-8:]))
        names = r.stdout.split()
    return [S.Step(f"{stage}:{n}" if n else stage, [PY, script, *(["--only", n] if n else [])], since=since(n) if since else [], **k) for n in names or [None]]


def read_(S, o):
    if not any(p.suffix.lower() in KINDS for p in (S.ROOT / "input").glob("*")): raise S.Stop("there are no plans in input/", f"put PDF, DXF, PNG or JPG files into {S.ROOT / 'input'}")
    return whole(S, "pipeline/read/cli.py", stage="read", inputs=["input/**/*", "building.json:sheets,levels,storeys,place", "corrections.json:op=scale"], out=["work/draw/*", "work/sheets.json"], gb=3)


def plan_(S, o):
    if o.plans:                                                                                 # exact plans of a test building instead of what was read
        src = Path(o.plans) if Path(o.plans).is_dir() else S.ROOT / o.plans / "data"
        if not src.is_dir(): raise S.Stop(f"{src} is not there")
        def take(log):
            n = 0
            for f in sorted(src.rglob("*.json")):
                to = S.ROOT / "data" / f.relative_to(src); to.parent.mkdir(parents=True, exist_ok=True); t = to.with_name(to.name + ".new"); shutil.copyfile(f, t); t.replace(to); n += 1
            for f in (S.ROOT / "data/plan").glob("*.json"):
                if not (src / "plan" / f.name).exists(): f.unlink()
            (S.ROOT / "report/questions.json").unlink(missing_ok=True); log.write_text(f"{n} files from {src}\n")       # questions about drawings that nobody uses now
            r = subprocess.run([PY, "pipeline/shell/rooftop.py"], cwd=HOME, env=env(S.ROOT), capture_output=True, text=True)      # plans without a roof get one by rule
            if r.returncode: raise S.Stop("the roof by rule could not be made: " + r.stderr.strip()[-600:])
        return [S.Step("plan", take, inputs=[f"{os.path.relpath(src, S.ROOT)}/**/*.json"], options={"plans": os.path.relpath(src.resolve(), S.ROOT)}, out=PLAN)]
    return whole(S, "pipeline/recognise/run.py", stage="plan", inputs=["work/draw/*.json.gz", "work/sheets.json", "building.json", "corrections.json"], out=PLAN + ["report/questions.json"], gb=3, needs=[("work/sheets.json", "read")])


def check_(S, o):
    if o.plans: S.say("check", "left out: exact plans, no drawings to compare them with"); return []
    return [S.Step("check", [PY, "pipeline/recognise/run.py", "--check"], inputs=HOUSE + ["work/draw/*", "work/sheets.json", "building.json", "corrections.json"], code=["pipeline/recognise"], out=["report/*"], needs=NEED, gb=3)]


STYLE = "building.json:style,slab,ceiling,name,brand"
def shell_(S, o): return whole(S, "pipeline/shell/run.py", stage="shell", inputs=HOUSE + [STYLE], out=["work/shell/ask.json", "assets/geo/bld_[!i]*.glb", "data/instances/bld_*.json", "data/lights/*.json", *(f"assets/furniture/{n}.glb" for n in ("lobby_desk", "lobby_desk_dark", "laptop"))], needs=NEED, gb=1.2)       # these three with the building's name instead of the mark of STATUS
def fitout_(S, o): return whole(S, "pipeline/fitout/run.py", stage="fitout", inputs=HOUSE + [STYLE], since=lambda n: ["plan", f"shell:{n}"], out=["assets/geo/fitout_*.glb", "data/layouts/*.json"], needs=[*NEED, ("assets/geo/bld_*.glb", "shell")], gb=1)      # writes the storeys of `shell` again, with their furniture
def site_(S, o): return whole(S, "pipeline/plot/run.py", stage="site", inputs=HOUSE + ["building.json:id,site,place,style,brand"], out=["assets/geo/site_*.glb", "assets/far/*", "data/instances/site_*.json", "data/instances/plaza_*.json", "data/instances/people.json", "data/site/*.json"], needs=NEED, gb=1.2)
def views_(S, o): return whole(S, "pipeline/views/run.py", stage="views", inputs=HOUSE + ["building.json", "data/layouts/*.json", "data/site/*.json", "work/site/layout.json", "data/instances/plaza_*.json", "data/instances/site_*.json"], since=lambda n: ["plan"], out=["data/shots.json", "data/tours.json", "data/building.json"], needs=NEED, lane="quick")


def light_(S, o):
    import light; return light.steps(o.quality, o.jobs)


def pack_(S, o):
    """small models for the web; full: also what a browser has to measure or draw in advance. After every run of a stage that writes models: it has put its raw ones in the place of the small ones"""
    own = [f"work/raw/{os.path.relpath(f, S.ROOT)}" for f in sorted((S.ROOT / "assets").rglob("*.glb")) if not f.is_symlink()]      # the building's own models; those of the library are packed already
    L, day = [S.Step("pack", ["node", "tools/pack.mjs", "--building", "--quiet"], inputs=[*own, "work/light/assets/geo/*.glb"], code=["tools/pack.mjs"], since=[n for n in S.book() if n.split(":")[0] in ("shell", "fitout", "site")], out=[], gb=2, lane="batch")], "src/render/sky/bake-day.mjs"
    if o.quality != "full": return L
    if "SHOWCASE_ROOT" in (HOME / day).read_text(): L.append(S.Step("pack:day", ["node", day], inputs=["data/building.json", "data/site/*.json"], code=["src/render/sky"], out=["data/day.json"], after=["pack"], needs=[*NEED, ("data/building.json", "views")], cpus=2, gb=4, lane="look", cap=7200))      # light of the sky through the day of this place, for phones; without it the viewer turns that of STATUS
    return [*L, S.Step("pack:poster", ["node", "tools/poster.mjs", "--frames", "12"], spare="the picture behind the loading line", inputs=["data/shots.json", "data/building.json", *HOUSE, *own, "assets/bake/*"], code=["src", "tools/poster.mjs"], out=["assets/poster/*"], after=["pack", "pack:day"], cpus=3, gb=5, lane="look", cap=7200)]


def test_(S, o):
    """like a visitor with a computer and like one with a phone: one browser at a time (each step takes all cores), and what one of them finds does not keep the other from looking"""
    k = dict(inputs=["data/**/*.json", "assets/geo/*.glb", "assets/bake/*", "library"], code=["src", "index.html", "style.css", "tools/visit.mjs"], needs=NEED, cpus=99, gb=4, lane="look", cap=7200)
    return [S.Step(f"test:{w}", ["node", "tools/visit.mjs", "--only", w, *(["--q", "medium"] if w == "desk" and o.quality == "full" else [])], out=[f"report/visit/{w}_*.jpg"], **k) for w in ("desk", "phone")]


STAGES = {"read": read_, "plan": plan_, "check": check_, "shell": shell_, "fitout": fitout_, "site": site_, "views": views_, "light": light_, "pack": pack_, "test": test_}


# --- between the stages ---------------------------------------------------------------------------------------------------------------------------------------------------------------
def after(S, stage, before):
    """what has to be done when a stage has written something: second place for raw models, own materials and furniture joined with those of the library, files of storeys that are gone removed"""
    root = S.ROOT
    if stage == "plan":
        keep = {l["id"] for l in json.loads((root / "data/levels.json").read_text())["levels"]}
        for f in [f for p in ("data/plan/@.json", "data/l[ia]*/@.json", "data/instances/bld_@.json", "assets/geo/bld_@.glb", "assets/geo/fitout_@.glb", "assets/bake/@.lm", "assets/rooms/@") for f in root.glob(p.replace("@", "[BLM][0-9]*"))]:
            if (m := re.search(r"[BLM]\d+", f.name)) and m[0] not in keep: f.unlink()
    S.gather(); join(S); emblem(root); new = [n for n, *k in S.library_state() if (n, *k) not in before]
    if new: S.say(stage, f"WARNING: files of the library of status/ have changed meanwhile: {' '.join(new[:4])}{f' and {len(new) - 4} more' if len(new) > 4 else ''}. If this stage did it, it wrote through a link; a building's own things need own files")


def join(S, quiet=False):
    """own fragments in data/materials.d and data/furniture.d: then materials.json and furniture.json are files of the building, joined from the library's fragments and its own"""
    for d, tool in (("materials", "merge-materials.mjs"), ("furniture", "merge-catalog.mjs")):
        own = any(not f.is_symlink() for f in (S.ROOT / f"data/{d}.d").glob("*.json")); to = S.ROOT / f"data/{d}.json"; step = S.Step(f"join:{d}", ["node", f"tools/{tool}"], inputs=[f"data/{d}.d/*.json"], code=[f"tools/{tool}"], out=[f"data/{d}.json"], lane="none")
        if own and (to.is_symlink() or S.stale(step)):
            if to.is_symlink(): to.unlink()                                                     # the tool must not write through the link
            S.do(step, S.Machine(), force=True)
        elif not own and to.exists() and not to.is_symlink(): to.unlink(); point(to, HOME / f"data/{d}.json")


# --- run --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------
def chosen(a):
    N = list(STAGES)
    for v in (a.from_, a.to, *(a.only.split(",") if a.only else [])):
        if v and v not in N: raise SystemExit(f"{v}: there is no such stage ({' '.join(N)})")
    if a.only: return [n for n in N if n in a.only.split(",")]
    return N[N.index(a.from_) if a.from_ else 0:(N.index(a.to) if a.to else len(N) - 1) + 1]


def run(a):
    import threading
    root = folder(a.id)
    if not (root / "building.json").exists(): raise SystemExit(f"{root}: there is no such building; `showcase.py new {a.id} --plans FILE` makes one")
    todo = chosen(a); a.plans = a.plans or None; healthy(root, todo, a.quality); link(root, True); S = engine(root); S.gather()
    if a.plans and "read" in todo: todo.remove("read")
    M, done, C, t0 = S.Machine(a.jobs), {}, threading.Condition(), time.time(); S.say(root.name, f"{' '.join(todo)}; quality {a.quality}, {M.jobs} jobs, {M.most:.0f} GB")

    def one(n):
        with C: C.wait_for(lambda: all(x in done for x in ancestors(n) if x in todo)); bad = [x for x in ancestors(n) if x in done and not isinstance(done[x], dict)]
        try:
            if bad: raise S.Stop(f"not started, because {bad[0]} did not finish")
            before = S.library_state(); L = STAGES[n](S, a); r = S.graph(L, M, a.force); fail = next((e for e in r.values() if isinstance(e, Exception) and not str(e).startswith("not started")), None)
            if any(v is True for v in r.values()): after(S, n, before)
            if fail: raise fail
        except S.Stop as e: r = e; S.say(n, f"{'WAITS FOR AN ANSWER' if e.ask else 'STOPPED'}: {e}" + (f"\n{'':10}→ {e.todo}" if e.todo else ""))
        except Exception as e: import traceback; r = e; S.say(n, "STOPPED: " + traceback.format_exc())
        with C: done[n] = r; C.notify_all()
    T = [threading.Thread(target=one, args=(n,), daemon=True) for n in todo]; [t.start() for t in T]
    for t in T:
        while t.is_alive(): t.join(.5)
    bad = [n for n in todo if not isinstance(done[n], dict)]; ran = [n for n in todo if isinstance(done[n], dict) and any(done[n].values())]
    b = S.book(); cpu = sum(b.get(k, {}).get("cpu", 0) for n in ran for k, v in done[n].items() if v is True)
    print(f"\n{root.name}: {S.span(time.time() - t0)}{f' ({S.span(cpu)} of computing time)' if cpu > 20 else ''}; {'new: ' + ', '.join(ran) if ran else 'nothing was out of date'}{'; stopped: ' + ', '.join(bad) if bad else ''}")
    questions(root, S)
    if bad: print(f"then: python3 {short(__file__)} run {a.id} --from {bad[0]}"); sys.exit(2 if any(getattr(done[n], 'ask', False) for n in bad) else 1)
    if "check" in todo and (root / "report/index.html").exists(): print(f"look at {short(root / 'report/index.html')} and at every picture in it; what is wrong is put right in corrections.json")
    if todo[-1] in ("views", "light", "pack", "test"): print(f"look at it: python3 {short(__file__)} serve {a.id}")


def healthy(root, stages, quality):
    """stops at the start, not in the middle, when the computer lacks something that these stages need"""
    engine(root); import doctor; L = doctor.look(stages, root, quality); bad = [l for l in L if l.state == "missing"]
    if low := [l for l in L if l.what == "free memory" and l.state != "ok"]: doctor.show(low)
    if bad: print("this computer is not ready yet:"); doctor.show(bad); print(f"\nall at once: {doctor.SETUP}"); sys.exit(1)


def ancestors(n):
    out = []
    for p in AFTER[n]: out += [p, *ancestors(p)]
    return list(dict.fromkeys(out))


def questions(root, S, most=5):
    """values that were assumed, most important first: the list of the stage `check`, to which the driver adds those of the later stages (work/<stage>/ask.json), so that report/questions.json has them all"""
    f = root / "report/questions.json"; Q = json.loads(f.read_text()) if f.exists() else []; Q = Q.get("questions", []) if isinstance(Q, dict) else Q; later = {a.parent.name: json.loads(a.read_text()) for a in sorted(S.WORK.glob("*/ask.json"))}
    drawn = [q for q in Q if str(q.get("id", "")).split("-")[0] not in later]; more = [q for l in later.values() for q in l]
    if more and drawn + more != Q: f.parent.mkdir(exist_ok=True); f.write_text("[\n" + ",\n".join(" " + json.dumps(q, ensure_ascii=False) for q in drawn + more) + "\n]\n")
    if not (drawn or more): return
    print(f"{len(drawn + more)} open questions (report/questions.json)" + (", the most important ones:" if len(drawn) > most or len(more) > most else ":"))
    for q in drawn[:most] + more[:most]:
        sure, was = q.get("sure"), q.get("assumed"); print(f"  - {q['level'] + ' ' if q.get('level') else ''}{q.get('what')}" + (f": taken {json.dumps(was, ensure_ascii=False)}" if was is not None else "") + (f" (sure: {sure})" if sure is not None else "") + (f"\n      {q['answer']}" if q.get("answer") else ""))


def status(a):
    root = folder(a.id); link(root, True); S = engine(root); B = S.book(); a.plans = a.plans or None; print(f"{root}")
    for n, f in STAGES.items():
        if a.plans and n in ("read", "check"): continue
        try: L = f(S, a)
        except Exception as e: print(f"  {n:<20} cannot run: {(str(e) or type(e).__name__).splitlines()[0]}"); continue
        for s in L:
            e, why = B.get(s.name), S.stale(s); print(f"  {s.name:<20} {'up to date' if not why else ('failed: ' + e.get('why', '')[:90]) if e and not e.get('ok') else 'to do: ' + why:<60} {e['at'] + ', ' + S.span(e['seconds']) + (f" ({S.span(e['cpu'])} of computing time)" if e.get('cpu', 0) > 20 else '') if e else ''}")
    questions(root, S)


# --- hand it on, clean up ---------------------------------------------------------------------------------------------------------------------------------------------------------------
def release(a):
    root, to = folder(a.id), Path(a.out).expanduser().resolve(); S = engine(root)
    if not (root / "data/levels.json").exists(): raise SystemExit(f"{a.id}: nothing has been built yet; first: python3 {short(__file__)} run {a.id}")
    if to.exists() and any(to.iterdir()) and not (to / "index.html").exists(): raise SystemExit(f"{to}: is not empty and no release; please name another folder")
    link(root, True); healthy(root, ["test"] if a.check else ["views"], "draft"); t = to.with_name(f"{to.name}.new"); shutil.rmtree(t, ignore_errors=True)      # beside the old one: a release that fails leaves it as it is
    r = subprocess.run(S.heavy(["node", str(HOME / "tools/release.mjs"), "--root", str(root), "--out", str(t), "--name", a.name or time.strftime(f"{root.name}-%Y%m%d"), *(["--check", "--shot", str(root / "report/release.png")] if a.check else []), *(["--plain"] if a.plain else [])]), cwd=HOME, env={**env(root), "HEAVY_LANE": "look" if a.check else "batch"})
    if r.returncode: raise SystemExit(f"the release did not work, see above ({t})")
    shutil.rmtree(to, ignore_errors=True); t.replace(to); n = sum(f.stat().st_size for f in to.rglob("*") if f.is_file()) / 1e6
    print(f"\n{to}: {n:.0f} MB, for any web server; to try it: python3 -m http.server 8090 -d {short(to)}" + (f"\npicture of the opened release: {short(root / 'report/release.png')}" if a.check else ""))


def clean(a):
    """raw light samples and unpacked library models; nothing that would make a stage run again. --all: everything that the stages have made"""
    root = folder(a.id); S = engine(root); size = lambda: sum(f.lstat().st_size for f in root.rglob("*") if f.is_file() and not f.is_symlink()); was = size()
    if a.all:
        given = json.loads((root / "building.json").read_text()).get("brand") or {} if (root / "building.json").exists() else {}; given = {f: f.read_bytes() for k in ("logo", "mark") if given.get(k) and (f := root / given[k]).is_file()}
        for d in ("data", "assets", "work", "report"): shutil.rmtree(root / d, ignore_errors=True)       # links go, what they point to stays
        for f, b in given.items(): f.parent.mkdir(parents=True, exist_ok=True); f.write_bytes(b)            # a logo belongs to the source, wherever somebody has put it
    else:
        for f in [f for e in ("cache", "near", "maps", "bands", "probes", "part", "key") for f in (S.WORK / "light").glob(f"[BLM][0-9]*.{e}")]: f.unlink()
        shutil.rmtree(S.WORK / "unpack", ignore_errors=True)
        for f in (S.WORK / "raw").rglob("*.glb"):
            if not (mine := root / f.relative_to(S.WORK / "raw")).exists() or mine.is_symlink(): f.unlink()       # of the library; a building's own model has no other copy without compression
    link(root, True); print(f"{root.name}: {(was - size()) / 1e6:.0f} MB removed, {size() / 1e6:.0f} MB left")


def doctor_(a): engine(REPO / "buildings"); import doctor; sys.exit(doctor.main(REPO / "buildings"))


def main():
    p = argparse.ArgumentParser(prog="showcase.py", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); s = p.add_subparsers(dest="do", required=True, metavar="doctor|new|run|status|serve|release|link|clean")
    q = s.add_parser("new"); q.add_argument("id"); q.add_argument("--plans", nargs="+", metavar="FILE"); q.add_argument("--force", action="store_true", help="write building.json anew"); q.add_argument("--add", action="store_true", help="more sheets for a building that is there already")
    for k in ("name", "name-he", "address", "address-he", "website", "color", "tz"): q.add_argument("--" + k)
    for k in ("lat", "lon", "bearing", "ground-h", "office-h"): q.add_argument("--" + k, type=float)
    q.add_argument("--storeys", type=int, help="number of floors above the ground floor's level, that one included, without the roof"); q.add_argument("--facade", choices=["curtain", "punched", "bands"]); q.set_defaults(run=new)
    q = s.add_parser("link"); q.add_argument("id"); q.set_defaults(run=lambda a: link(folder(a.id)))
    q = s.add_parser("serve"); q.add_argument("id"); q.add_argument("--port", type=int, default=8080); q.add_argument("--lan", action="store_true"); q.set_defaults(run=serve)
    for k, f in (("run", run), ("status", status)):
        q = s.add_parser(k); q.add_argument("id"); q.add_argument("--from", dest="from_"); q.add_argument("--to"); q.add_argument("--only"); q.add_argument("--quality", choices=["draft", "full"], default="draft"); q.add_argument("--jobs", type=int); q.add_argument("--force", action="store_true"); q.add_argument("--plans", help="folder with exact plans instead of drawings: truth"); q.set_defaults(run=f)
    q = s.add_parser("release"); q.add_argument("id"); q.add_argument("--out", required=True); q.add_argument("--name", help="stands in the page as the number of the version"); q.add_argument("--plain", action="store_true", help="files keep the names of their sources"); q.add_argument("--no-check", dest="check", action="store_false"); q.set_defaults(run=release)
    q = s.add_parser("clean"); q.add_argument("id"); q.add_argument("--all", action="store_true"); q.set_defaults(run=clean); s.add_parser("doctor").set_defaults(run=doctor_)
    a = p.parse_args(); a.run(a)


if __name__ == "__main__": main()
