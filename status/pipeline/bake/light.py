#!/usr/bin/env python3
"""Baked light of a building made from its plans (stage `light` of showcase.py).

    SHOWCASE_ROOT=buildings/ID python3 status/pipeline/bake/light.py [--quality draft|full] [--only STEP …] [--jobs N] [--force] [--list]

  light:program   builds rt-bake (Rust) when it is not there or older than its source
  light:scene     WORK/light, the folder the baker takes for its project: data, models without compression, bake.json (place, sun keys, light volume; engine/crates/rt-bake/src/house.rs)
  light:unwrap    coordinates in the light map for shell, facades and partitions (unwrap.py)
  light:seen      a look around from every room (seen.py, rt-bake seen): walls that are missing or would be black become open questions of this stage, many of them stop the run
  light:L01 …     one storey after the other, each with all cores: the light in the map and in the air (rt-bake bake), noise filter and compact files (rt-bake finish)
  light:maps      assets/bake/: manifest.json, *.lm, volume_packed.bin, volume_tint.bin (rt-bake pack)
  light:look      report/light/: every room of every storey by day and in the evening, drawn from the finished files (rt-bake view). To be looked at; metal is black there, and only light from the lamps and the sky is shown
  light:mirrors   assets/bake/probes/: what phones and light computers show in glass and polished floors (rt-bake probes); without it these panes are plain brown in the evening
  full only
  light:rooms     assets/rooms/: the closed storeys on phones (rooms/rooms.py, rt-bake rooms). The program basisu packs their pictures; where it is not there, light:encoder builds it (a minute)
The models with their coordinates go into the app with the stage `pack`, which also measures the light of the sky through the day for phones (data/day.json). STATUS itself is baked by bake_all.sh: the same programs, and a comparison with the light that is there already."""
import argparse, datetime, json, math, os, re, shutil, struct, subprocess, sys, time
from pathlib import Path

HERE = Path(__file__).resolve().parent; sys.path.insert(0, str(HERE.parent / "lib"))
from root import HOME, OWN, ROOT, SCRATCH, WORK, building, levels, read
import steps as S
from steps import Step, Stop

LIGHT, RAW, GEO = WORK / "light", WORK / "raw", "assets/geo"
# pixels of a map (2048 = 4 to 7 cm per texel), samples per texel, of the coarse map with all bounces, per point of the volume
QUALITY = {"draft": dict(size=1024, spp=6, cache=8, probes=16, gb=1.5), "full": dict(size=2048, spp=32, cache=64, probes=128, gb=3.0)}
KEYS = [6 + 40 / 60, 8, 10, 12 + 40 / 60, 15, 17, 18 + 40 / 60]                                 # sun keys of STATUS (src/render/sky.js) …
FIRST = dict(lat=32.7682, lon=35.0507, tz=3.0, date=[2026, 4, 21])                              # … and its place and day


# --- the building in numbers ----------------------------------------------------------------------------------------------------------------------------------------------------------
def plan_files(): return {l["id"]: read(f"data/plan/{l['id']}.json") for l in levels() if l["plan"] == l["id"]}


def hours_from_utc(tz, date, lon):
    if isinstance(tz, (int, float)): return float(tz)
    try:
        from zoneinfo import ZoneInfo; return datetime.datetime(*date, 12, tzinfo=ZoneInfo(tz)).utcoffset().total_seconds() / 3600
    except Exception: return float(round(lon / 15))


def place():
    """where the house stands, by the same rules as src/core/house.js: the frame of the plans wins over building.json"""
    P, F = building().get("place") or {}, read("data/frames.json", {}); g = F.get("local_EN_origin") or {}; d = [int(v) for v in str(P.get("date") or "04-21").split("-")]; date = d if len(d) == 3 else [2026, *d]
    lat, lon = (round(next(v for v in (g.get(k), P.get(k), FIRST[k]) if v is not None), 4) for k in ("lat", "lon")); b = (F.get("building_frame") or {}).get("x_bearing_deg", P.get("bearing"))
    return dict(lat=lat, lon=lon, tz=hours_from_utc(P.get("tz") or "Asia/Jerusalem", date, lon), date=date, bearing=90.0 if b is None else b)


def daylight(p):
    """sunrise and sunset in local hours, to a minute or two"""
    n = datetime.date(*p["date"]).timetuple().tm_yday; g = 2 * math.pi / 365 * (n - .5)
    eq = 229.18 * (.000075 + .001868 * math.cos(g) - .032077 * math.sin(g) - .014615 * math.cos(2 * g) - .040849 * math.sin(2 * g)); dec = .006918 - .399912 * math.cos(g) + .070257 * math.sin(g) - .006758 * math.cos(2 * g) + .000907 * math.sin(2 * g) - .002697 * math.cos(3 * g) + .00148 * math.sin(3 * g)
    la = math.radians(p["lat"]); c = (math.cos(math.radians(90.833)) - math.sin(la) * math.sin(dec)) / (math.cos(la) * math.cos(dec)); h = math.degrees(math.acos(max(-.99, min(.99, c)))) / 15; noon = 12 - eq / 60 - p["lon"] / 15 + p["tz"]
    return noon - h, noon + h


def sun_keys(p):
    """the seven hours whose sun is baked: at the same parts of the day as in STATUS. None = the same hours, within six minutes"""
    (a, b), (c, d) = daylight(FIRST), daylight(p); K = [round(c + (k - a) / (b - a) * (d - c), 3) for k in KEYS]
    return None if max(abs(x - y) for x, y in zip(K, KEYS)) < .1 else K


def grid(plans):
    """points of the light volume: one per square metre, over all storeys and their balconies; wider apart for very large houses"""
    P = [q for f in plans.values() for q in [*(f.get("outline") or []), *((f.get("slab") or {}).get("outer") or []), *(c for r in f.get("rooms", []) for c in r.get("poly") or [])]]; lo, hi = [min(p[k] for p in P) for k in (0, 1)], [max(p[k] for p in P) for k in (0, 1)]
    step = max(1.0, math.ceil(math.sqrt((hi[0] - lo[0]) * (hi[1] - lo[1]) / 6000) * 4) / 4); o = [math.floor(v) - .5 for v in lo]; return dict(origin=o, step=step, size=[math.ceil((h - v) / step) + 1 for h, v in zip(hi, o)])


def heights():
    """three heights above the floor for the points of the volume: up to 2.6 m under usual ceilings, up to the lamps in halls"""
    f = read("data/levels.json"); usual, storey = f.get("ceiling") or 2.95, f.get("storey") or 3.8; L = levels(); three = lambda top: [.4, round((.4 + top) / 2, 2), round(top, 2)]
    if not f.get("storey"): h = sorted(l["h"] for l in L if l["role"] == "office") or [3.8]; storey = h[len(h) // 2]
    clear = {l["id"]: l.get("ceiling") or (l["h"] - .75 if l["role"] != "roof" and l["h"] > storey + .6 else usual) for l in L}
    H = {"*": [.4, 1.5, 2.6] if 2.75 <= usual <= 3.15 else three(max(1.6, usual - .3))}; H |= {k: three(.88 * c) for k, c in clear.items() if c > usual + .5}
    for l in L:                                                                                 # the houses on a roof are lower: a point above their ceilings would see the sky, and it lights the upper half of their doors
        if l["role"] == "roof" and l["h"] - .55 < H["*"][2] and any(len(r.get("poly") or []) > 2 and not r.get("open_air") and r["kind"] not in ("terrace", "shaft") for r in read(f"data/plan/{l['plan']}.json", {}).get("rooms", [])): H[l["id"]] = three(max(1.6, l["h"] - .55))
    return H


def box(f):
    """lowest and highest corner of a model (x, up, -y), from the limits in its accessors"""
    b = f.read_bytes(); j = json.loads(b[20:20 + struct.unpack_from("<I", b, 12)[0]]); lo, hi = [1e9] * 3, [-1e9] * 3
    for n in j.get("nodes", []):
        if "mesh" not in n: continue
        t = n.get("translation", [0, 0, 0])
        for p in j["meshes"][n["mesh"]]["primitives"]: a = j["accessors"][p["attributes"]["POSITION"]]; lo = [min(u, v + w) for u, v, w in zip(lo, a["min"], t)]; hi = [max(u, v + w) for u, v, w in zip(hi, a["max"], t)]
    return lo, hi


def around():
    """the surroundings: names of assets/geo/site_*.glb, lists of what stands in front of the lower storeys, height of the plain beyond"""
    geo = sorted((RAW / GEO).glob("site_*.glb")); site = [f.stem[5:] for f in geo if not f.stem.endswith("_lo")]; m = read("data/site/manifest.json", {}); names = [q["file"] for q in m.get("lists", []) if q.get("stands")] if m else ["site_trees", "site_street", "site_plants", "plaza_trees", "plaza_furniture"]
    low = min([0.0, *(box(RAW / GEO / f"site_{s}.glb")[0][1] for s in site)]); return dict(site=site, front=[n for n in names if (ROOT / f"data/instances/{n}.json").exists()], land=round(low - .05, 2))


def settings():
    p = place(); K = sun_keys(p); return {"grid": grid(plan_files()), "heights": heights(), "place": p, **({"keys": K} if K else {}), **around()}


# --- the folder the baker works in ----------------------------------------------------------------------------------------------------------------------------------------------------
def pieces(front):
    """models that stand in the building: everything the lists of the storeys name, and all doors, of which the baker picks the size that fits"""
    C, ids = read("data/furniture.json", {}), set(); ids |= {k for k in C if k.startswith("door_") and isinstance(C[k], dict)}
    def walk(v):
        if isinstance(v, dict):
            for k in ("id", "asset"):
                if isinstance(v.get(k), str): ids.add(v[k])
            for q in v.values(): walk(q)
        elif isinstance(v, list):
            for q in v: walk(q)
    for f in [*(ROOT / "data/layouts").glob("*.json"), *(ROOT / "data/instances").glob("bld_*.json"), *(ROOT / f"data/instances/{n}.json" for n in front)]: walk(json.loads(f.read_text()))
    for k in list(ids):
        ids |= {s[3] for s in (C.get(k) or {}).get("sizes", []) if len(s) > 3} if isinstance(C.get(k), dict) else set()
    P = {k if "/" in k or k.endswith(".glb") else (C.get(k) or {}).get("glb") or f"assets/furniture/{k}.glb" for k in ids}; return sorted(p for p in P if (ROOT / p).is_file())


def plain(names, log):
    """models without compression in WORK/raw: the own ones are there already, those of the library are unpacked when somebody needs them"""
    todo = []
    for n in names:
        a, b = ROOT / n, RAW / n
        if b.exists() and b.stat().st_mtime >= a.stat().st_mtime: continue
        if S.packed(a): todo.append(n)
        else: S.link_or_copy(a.resolve(), b)
    if not todo: return 0
    with open(log, "a") as h:
        for d in sorted({os.path.dirname(n) for n in todo}):                                    # links to just these files, so that one call does a whole folder
            t = WORK / "unpack"; shutil.rmtree(t, ignore_errors=True); t.mkdir(parents=True)
            for n in todo:
                if os.path.dirname(n) == d: (t / os.path.basename(n)).symlink_to((ROOT / n).resolve())
            r = subprocess.run(["node", str(HOME / "tools/pack.mjs"), "--unpack", str(t), str(RAW / d), "--quiet"], stdout=h, stderr=subprocess.STDOUT); shutil.rmtree(t)
            if r.returncode: raise Stop(f"models of {d} could not be unpacked, see {S.short(log)}")
    now = S.time.time()
    for n in todo: os.utime(RAW / n, (now, now))
    return len(todo)


def scene(log):
    A = LIGHT / "assets"; (A / "geo").mkdir(parents=True, exist_ok=True)
    if not (LIGHT / "data").is_symlink(): (LIGHT / "data").symlink_to(ROOT / "data")
    own = settings(); got = plain(pieces(own["front"]), log)
    for l in levels():                                                                          # heights of the roof's models count from the ground (CONTRACT section 4), those of all others from their floor
        f = RAW / GEO / f"bld_{l['id']}.glb"
        if l["plan"] == l["id"] and l["ffl"] > 3 and f.exists() and (box(f)[0][1] > l["ffl"] / 2) != (l["role"] == "roof"): raise Stop(f"{GEO}/{f.name}: its lowest point is at {box(f)[0][1]:.2f} m, but the model of {'a roof' if l['role'] == 'roof' else 'a storey'} has its heights {'above the ground' if l['role'] == 'roof' else 'above its own floor'}", "the stage `shell` has to write it differently")
    for d in RAW.glob("assets/*"):
        t = A / d.name
        if d.name != "geo" and not t.is_symlink(): t.symlink_to(d)
    have = {f.name for f in (RAW / GEO).glob("*.glb")}; made = lambda n: re.match(r"(bld_[A-Z]\d|bld_facade_|bld_exterior|fitout_)", n)
    for n in have:
        if not made(n) and not ((A / "geo" / n).exists() and os.path.samefile(A / "geo" / n, RAW / GEO / n)): S.link_or_copy(RAW / GEO / n, A / "geo" / n)
    for f in (A / "geo").glob("*.glb"):
        if f.name not in have: f.unlink()
    S.keep(LIGHT / "bake.json", own); g = own["grid"]
    with open(log, "a") as h: h.write(f"{len(have)} models of the house, {got} pieces unpacked, volume {g['size'][0]} x {g['size'][1]} points every {g['step']} m, bearing {own['place']['bearing']}, sun keys {'as usual' if 'keys' not in own else own['keys']}\n")


def unwrap(names, jobs):
    def run(log):
        S.call([sys.executable, HERE / "unwrap.py", *names, "--src", RAW, "--out", LIGHT, "--jobs", jobs], log, jobs, "bake", 3000, name="light:unwrap")
        for f in (RAW / GEO).glob("*.glb"):                                                     # a facade of nobody's: as it is
            if not (LIGHT / GEO / f.name).exists(): S.link_or_copy(f, LIGHT / GEO / f.name)
    return run


# --- the baker ------------------------------------------------------------------------------------------------------------------------------------------------------------------------
def program():
    """path of rt-bake; it need not be there yet"""
    return Path(os.environ.get("RT_BAKE") or S.target() / "release/rt-bake")


def build(log):
    if os.environ.get("RT_BAKE"): log.write_text("RT_BAKE says which one\n"); return
    if not shutil.which("cargo"): raise Stop("cargo is not there, the light baker cannot be built", "install Rust (https://rustup.rs), then once more; `showcase.py doctor` lists everything that is missing")
    S.call(["bash", "-c", "cd engine && cargo build --release -p rt-bake"], log, 4, "build", 2400, name="light:program")


def baker(args, log, jobs, name, cap=7200): S.call([program(), *args, "--threads", jobs], log, jobs, "bake", cap, {"STATUS_DIR": str(LIGHT)}, name)


def look_round(L, jobs, log, done):
    """looks from every room; done: with the finished light, else what will be missing or black. Open questions, and a stop if there is much of it"""
    import seen
    stage, kinds = ("light", ("dark", "unlit")) if done else ("seen", ("hole", "open", "black")); t, R = LIGHT / "seen", []; roof = {q["id"] for q in json.loads((ROOT / "data/levels.json").read_text())["levels"] if q["role"] == "roof"}; shutil.rmtree(t, ignore_errors=True); t.mkdir(parents=True)
    for l, v in L:
        E = seen.eyes(json.loads((ROOT / f"data/plan/{l}.json").read_text()), "roof" if l in roof else "", done)
        if not E["rooms"]: continue
        (t / f"{l}.eyes").write_text(json.dumps(E)); baker(["seen", "--level", l, "--variant", v, "--eyes", t / f"{l}.eyes", "--o", t / f"{l}.json", *(["--bake", ROOT / "assets/bake"] if done else [])], log, jobs, f"light:{stage}", 1800); R.append(json.loads((t / f"{l}.json").read_text()))
    Q = seen.asks(R, stage, kinds); S.keep(WORK / stage / "ask.json", Q); shutil.rmtree(t); say = "; ".join(f"{q['level']} {q['what']}" for q in Q[:4])
    if bad := [r["level"] for r in R if sum(r[k] for k in kinds if k != "unlit") > seen.MUCH]: raise Stop(f"walls or floors are {'dark' if done else 'missing or would be black'} in {', '.join(bad)}: {say}", f"the places are in work/{stage}/ask.json; put the plan right in corrections.json (report/index.html shows it), then once more")
    with open(log, "a") as h: h.write(f"{sum(r['looks'] for r in R)} looks from {sum(r['places'] for r in R)} places: " + (f"warning, {say}" if Q else "light on all walls, floors and ceilings" if done else "all walls, floors and ceilings are there") + "\n")


def storey(l, v, q, jobs):
    """light of one storey. An interrupted run goes on where it stopped; when it is finished only what `pack` needs stays (raw samples: 50 to 400 MB)"""
    def run(log):
        o = ["--level", l, "--variant", v, "--size", q["size"], "--work", LIGHT]
        baker(["bake", *o, "--spp", q["spp"], "--cache-spp", q["cache"], "--probes", q["probes"], "--budget", 10 ** 6], log, jobs, f"light:{l}", 14400)
        baker(["finish", *o, "--as", q["size"], "--out", LIGHT / "files", "--materials", ROOT / "data/materials.json", "--against", LIGHT / "files", "--against-atlas", LIGHT / "pipeline/bake/atlas", "--tidy"], log, jobs, f"light:{l}")
        for f in LIGHT.glob(f"{l}{v}.*"):
            if f.suffix in (".cache", ".near", ".maps", ".bands", ".probes", ".part", ".key"): f.unlink()
        S.call([program(), "pack", "--packed", "--work", LIGHT, "--out", LIGHT / "files"], log, 1, "none", 600, {"STATUS_DIR": str(LIGHT)}, f"light:{l}")       # the storey above looks at the light on the stairs below
    return run


def maps(quality):
    def run(log):
        S.call([program(), "pack", "--packed", "--work", LIGHT, "--out", LIGHT / "files"], log, 1, "none", 600, {"STATUS_DIR": str(LIGHT)}, "light:maps"); F, T = LIGHT / "files", ROOT / "assets/bake"
        m, own = json.loads((F / "manifest.json").read_text()), json.loads((LIGHT / "bake.json").read_text()); m["quality"] = quality
        if own.get("keys"): m["sunKeys"] = own["keys"]                                          # else those of src/render/sky.js
        named = {f for e in m["lightmaps"].values() if isinstance(e, dict) for v in "AB" for f in e["lm"].get(v, [])} | {m["volume"]["file"], m["volume"]["tints"]}
        deep = {l["id"] for l in levels() if l["role"] == "basement"}                           # no daylight gets there: its lamps count
        if dark := [k for k, e in m["lightmaps"].items() if isinstance(e, dict) for s in e["scale"].values() if max(s[3][:3] if k in deep else s[0] + s[1]) < 1e-3]: raise Stop(f"the maps of {', '.join(dark)} are black: closed rooms without lamps, or a model that covers everything")
        T.mkdir(parents=True, exist_ok=True)
        for f in sorted(named): S.link_or_copy(F / f, T / f)
        S.keep(T / "manifest.json", m)
        for f in [*T.glob("*.lm"), *T.glob("volume*.bin"), *F.glob("*.lm")]:
            if f.name not in named and not f.is_symlink(): f.unlink()
        with open(log, "a") as h: h.write(f"{len(m['lightmaps'])} storeys, {sum((T / f).stat().st_size for f in named) / 1e6:.1f} MB in assets/bake\n")
    return run


def look(L, jobs, w=480, across=3):
    """a page of pictures for each storey, with the names of the rooms: whoever checks the light need not open the viewer for every room"""
    def run(log):
        from PIL import Image, ImageDraw
        t, to = LIGHT / "look", ROOT / "report/light"; shutil.rmtree(t, ignore_errors=True); shutil.rmtree(to, ignore_errors=True); t.mkdir(parents=True); to.mkdir(parents=True)
        for l, v in L:
            at = log.stat().st_size if log.exists() else 0; baker(["view", "--level", l, "--variant", v, "--bake", ROOT / "assets/bake", "--sheet", "--w", w, "--across", across, "--aa", 2, "--o", t / f"{l}.png"], log, jobs, "light:look")
            with open(log, errors="replace") as h: h.seek(at); names = re.findall(r"^(\d+),(\d+): (.*?), --cam", h.read(), re.M)
            for k in ("day", "night"):
                p = Image.open(t / f"{l}_{k}.png").convert("RGB"); d = ImageDraw.Draw(p)
                for r, c, n in names: x, y = int(c) * w + 7, int(r) * (w * 9 // 16) + 5; d.text((x + 1, y + 1), n, fill="black"); d.text((x, y), n, fill="white")
                p.save(to / f"{l}_{k}.jpg", quality=86)
        shutil.rmtree(t); look_round(L, jobs, log, True)
    return run


def mirrors(L, jobs):
    def run(log):
        t = LIGHT / "probes"; shutil.rmtree(t, ignore_errors=True)
        for l, v in L: baker(["probes", "--level", l, "--variant", v, "--bake", ROOT / "assets/bake", "--o", t], log, jobs, "light:mirrors")
        to = ROOT / "assets/bake/probes"; shutil.rmtree(to, ignore_errors=True); to.mkdir(parents=True)
        for f in t.iterdir(): shutil.move(str(f), to / f.name)
    return run


def closed(L, q, jobs):
    """light models of the storeys for phones"""
    def run(log):
        if not (basisu := tool("basisu")): raise Stop("the program basisu is missing", "`showcase.py doctor` says how to get it")
        t = LIGHT / "rooms"; shutil.rmtree(t, ignore_errors=True); py = [sys.executable, HOME / "pipeline/rooms/rooms.py"]; role = {l["id"]: l["role"] for l in levels()}; own = [l for l, v in L if v == "A" and role[l] == "office"]
        S.call([*py, "plan", *own, "--out", t], log, 1, "bake", name="light:rooms")
        for l in own:
            if (t / f"{l}.json").exists(): baker(["rooms", "--level", l, "--variant", "A", "--bake", ROOT / "assets/bake", "--planes", t / f"{l}.json", "--o", t / f"{l}.bin", "--aa", 4, "--spp", 48], log, jobs, "light:rooms")
        S.call([*py, "pack", "--raw", t, "--out", ROOT / "assets/rooms", "--basisu", basisu], log, jobs, "batch", name="light:rooms"); shutil.rmtree(t)
    return run


def tool(name):
    """a program that is not a package: from the path or from the folder where it was built (BASISU=…)"""
    return os.environ.get(name.upper()) or shutil.which(name) or next((str(p) for p in (SCRATCH / "texcache/bin" / name, S.target() / "encoder/bin" / name) if p.exists()), None) or ""


# --- the list of steps ----------------------------------------------------------------------------------------------------------------------------------------------------------------
def steps(quality="draft", jobs=None):
    S.gather(); q, jobs = QUALITY[quality], jobs or os.cpu_count() or 4; L = [l for l in levels() if l["plan"] == l["id"]]; every = levels(); at = [l["id"] for l in every]; work = os.path.relpath(LIGHT, ROOT); raw = os.path.relpath(RAW, ROOT)
    dark = [l["id"] for l in L if not (RAW / GEO / f"bld_{l['id']}.glb").exists()]; L = [l for l in L if l["id"] not in dark]
    if not L: raise Stop("there are no models of the storeys yet", f"showcase.py run {ROOT.name} --from shell")
    if dark: S.say("light", f"without {', '.join(dark)}: no model {GEO}/bld_{dark[0]}.glb")
    V = {l["id"]: "A" if (RAW / GEO / f"fitout_{l['id']}.glb").exists() else "B" for l in L}; code = ["pipeline/bake/light.py", "pipeline/lib/root.py"]; rust = ["engine/Cargo.toml", "engine/Cargo.lock", "engine/crates/rt-core/src", "engine/crates/rt-bake/src", "engine/crates/lm-codec/src"]
    out = [Step("light:program", build, code=rust, cpus=min(jobs, 4), gb=2),
           Step("light:scene", scene, inputs=["data/plan/*.json", "data/levels.json", "data/frames.json", "building.json:place", "data/layouts/*.json", "data/instances/*.json", "data/furniture.json", "data/site/manifest.json", f"{raw}/{GEO}/*.glb"], code=code + ["tools/pack.mjs"], out=[f"{work}/bake.json"], gb=1),
           Step("light:unwrap", unwrap([l["id"] for l in L], min(jobs, 3)), inputs=["data/plan/*.json", "data/levels.json", "data/offices.json:-views", "data/materials.json", f"{raw}/{GEO}/bld_[A-Z][0-9]*.glb", f"{raw}/{GEO}/bld_facade_*.glb", f"{raw}/{GEO}/bld_exterior.glb", f"{raw}/{GEO}/fitout_*.glb"], code=["pipeline/bake/unwrap.py", "pipeline/lib/root.py"], out=[f"{work}/pipeline/bake/atlas/*.json"], after=["light:scene"], cpus=min(jobs, 3), gb=4)]
    out.append(Step("light:seen", lambda log: look_round([(l["id"], V[l["id"]]) for l in L], jobs, log, False), inputs=["data/plan/*.json", "data/materials.json", f"{work}/bake.json", f"{work}/pipeline/bake/atlas/*.json", f"{raw}/{GEO}/bld_*.glb", f"{raw}/{GEO}/fitout_*.glb"], code=["pipeline/bake/seen.py"] + rust[2:],
                    out=["work/seen/ask.json"], after=["light:program", "light:unwrap"], cpus=jobs, gb=2, cap=3600)); last = "light:seen"
    for l in L:
        i = at.index(l["id"]); near = [every[k] for k in (i - 1, i, i + 1) if 0 <= k < len(every)]; plans = list(dict.fromkeys([n["plan"] for n in near])); ids = [n["id"] for n in near]; v = V[l["id"]]; name = f"light:{l['id']}"
        out.append(Step(name, storey(l["id"], v, q, jobs), inputs=["data/levels.json", "data/offices.json:-views", "data/materials.json", "data/furniture.json", f"{work}/bake.json", f"{work}/pipeline/bake/atlas/{l['id']}.*", *(f"{raw}/{GEO}/{k}_{p}.glb" for p in plans for k in ("bld", "fitout")),
                        f"{raw}/{GEO}/bld_facade_*.glb", f"{raw}/{GEO}/bld_exterior.glb", f"{raw}/{GEO}/site_*.glb", f"data/layouts/{l['id']}.json", *(f"data/instances/bld_{k}.json" for k in ids)], code=rust[2:], options={k: q[k] for k in ("size", "spp", "cache", "probes")},
                        out=[f"{work}/{l['id']}{v}.json", f"{work}/{l['id']}{v}.air", f"{work}/files/{l['id']}{v}_*.lm"], after=["light:program", "light:unwrap", *([last] if last else [])], cpus=jobs, gb=q["gb"], cap=21600)); last = name
    all_ = [f"light:{l['id']}" for l in L]; LV = [(l["id"], V[l["id"]]) for l in L]; baked = ["assets/bake/manifest.json", "assets/bake/*.lm", "assets/bake/volume*.bin"]
    out.append(Step("light:maps", maps(quality), inputs=[f"{work}/*.json", f"{work}/*.air", f"{work}/files/*.lm", "data/levels.json", "data/materials.json"], code=code, options={"quality": quality}, out=baked, after=all_, gb=1))
    out.append(Step("light:look", look(LV, jobs), inputs=baked + ["data/plan/*.json"], code=code + rust[2:] + ["pipeline/bake/seen.py"], out=["report/light/*.jpg", f"{work}/ask.json"], after=["light:maps"], cpus=jobs, gb=2, cap=3600))
    out.append(Step("light:mirrors", mirrors(LV, jobs), inputs=baked + ["data/plan/*.json"], code=code + rust[2:], out=["assets/bake/probes/*"], after=["light:maps"], cpus=jobs, gb=2.5, cap=14400))
    if quality != "full": return out
    if any(v == "A" for _, v in LV):
        # only in the list when it is not there, and then it always runs. Without a network or a C++ compiler the showcase goes on without these pictures
        if not tool("basisu"): out.append(Step("light:encoder", ["bash", "-c", 'pipeline/textures/build_basisu.sh && rm -rf "$TEXCACHE/src"'], code=["pipeline/textures/build_basisu.sh"], options={"not there": time.strftime("%F %T")}, env={"TEXCACHE": str(S.target() / "encoder"), "JOBS": str(min(jobs, 4))},
                                               cpus=min(jobs, 4), gb=2, lane="build", cap=1200, spare="the program that packs the rooms for phones"))
        out.append(Step("light:rooms", closed(LV, q, jobs), inputs=baked + ["data/plan/*.json", "data/layouts/*.json", "data/offices.json:-views"], code=code + rust[2:] + ["pipeline/rooms/rooms.py"], out=["assets/rooms/*"], after=["light:mirrors", "light:encoder"], cpus=jobs, gb=2.5, cap=14400,
                        spare="the rooms that phones show behind closed windows"))
    return out


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); p.add_argument("--quality", choices=list(QUALITY), default="draft"); p.add_argument("--only", nargs="*"); p.add_argument("--jobs", type=int); p.add_argument("--force", action="store_true"); p.add_argument("--list", action="store_true"); a = p.parse_args()
    if OWN: raise SystemExit("this is STATUS itself: bake_all.sh does its light")
    try: L = steps(a.quality, a.jobs)
    except Stop as e: raise SystemExit(f"{e}\n→ {e.todo}")
    if a.list: print("\n".join(s.name for s in L)); return
    if a.only: L = [s for s in L if s.name in a.only or s.name.split(":")[1] in a.only]
    r = S.graph(L, S.Machine(a.jobs), a.force)
    for n, e in r.items():
        if isinstance(e, Exception): S.say(n, f"STOPPED: {e}" + (f"\n{'':10}→ {e.todo}" if getattr(e, "todo", "") else ""))
    sys.exit(any(isinstance(e, Exception) for e in r.values()))


if __name__ == "__main__": main()
