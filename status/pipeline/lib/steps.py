"""Steps that run only when what goes into them has changed, side by side as far as the machine allows. Used by showcase.py and bake/light.py.

A step has inputs (files of the building), code (files of status/), options and outputs. Their fingerprint stands in WORK/stages.json; the same fingerprint and all outputs still there = nothing to do.
Everything a command prints goes to WORK/log/<step>.log; the screen shows one line when a step begins or is skipped, one when it ends and, on failure, the end of its log.
Exit codes of a command: 0 = fine, 3 = a question has to be answered first (the last lines say which), anything else = failed.
"""
import ast, contextlib, functools, hashlib, json, os, re, shutil, subprocess, sys, threading, time
from dataclasses import dataclass, field
from pathlib import Path
from root import HOME, ROOT, SCRATCH, WORK

SAY, SPENT = threading.Lock(), threading.local()                                                # SPENT.cpu: seconds of computing time of the commands of the step that runs in this thread


def say(name, text):
    with SAY: print(f"{time.strftime('%H:%M:%S')}  {name:<16} {text}", flush=True)


class Stop(Exception):
    """a step that cannot go on: what went wrong, and what to do now. ask = a person has to answer a question first"""
    def __init__(s, text, todo="", ask=False): super().__init__(text); s.todo, s.ask = todo, ask


@dataclass
class Step:
    name: str
    run: object                                                                                 # command (list) or function(log file) for small things done here
    inputs: list = field(default_factory=list)                                                  # patterns below ROOT; "file.json:a,b" = only these keys of it, "file.json:-a" = all but this one (part()); "library" = names, sizes and times of the library files
    code: list = field(default_factory=list)                                                    # files and folders below status/
    options: dict = field(default_factory=dict)
    out: list = field(default_factory=list)                                                     # patterns below ROOT: what it writes
    after: list = field(default_factory=list)                                                   # names of steps in the same list that must be finished before
    since: list = field(default_factory=list)                                                   # names of steps that write files into which this one writes, too: when they have run, it has to run again
    cpus: int = 1
    gb: float = 1.5                                                                             # memory it may take
    lane: str = ""                                                                              # for tools/heavy
    cap: int = 3600                                                                             # seconds, then it is stopped
    env: dict = field(default_factory=dict)
    spare: str = ""                                                                             # what the showcase goes without when this step fails; the stages behind it run all the same. Empty: they need it
    needs: list = field(default_factory=list)                                                   # patterns below ROOT that must be there, with the stage that writes them: [("data/levels.json", "plan")]


# --- fingerprints ---------------------------------------------------------------------------------------------------------------------------------------------------------------------
_sums, _file, _lock = None, WORK / "sums.json", threading.Lock()


def sha(f):
    """fingerprint of a file; remembered as long as size and time stay the same"""
    global _sums; s = f.stat(); k = os.path.relpath(f, HOME.parent); tag = [s.st_size, s.st_mtime_ns]
    with _lock:
        if _sums is None:
            try: _sums = json.loads(_file.read_text())
            except (OSError, ValueError): _sums = {}
        if (e := _sums.get(k)) and e[:2] == tag: return e[2]
    h = hashlib.sha256(f.read_bytes()).hexdigest()[:20]
    with _lock: _sums[k] = [*tag, h]
    return h


def keep(f, v): f.parent.mkdir(parents=True, exist_ok=True); t = f.with_name(f"{f.name}.{os.getpid()}.tmp"); t.write_text(json.dumps(v, ensure_ascii=False)); t.replace(f)


def found(patterns, base):
    """files that match; work/… is looked up in WORK, wherever that lies"""
    out, home = [], base
    for p in patterns:
        base = WORK.parent if p.startswith("work/") and WORK.name == "work" and home == ROOT else home; q = base / p
        if any(c in p for c in "*?["): out += sorted(f for f in base.glob(p) if f.is_file())
        elif q.is_dir(): out += sorted(f for f in q.rglob("*") if f.is_file() and "__pycache__" not in f.parts and not any(x in ("test", "tests") for x in f.relative_to(q).parts[:-1]) and f.suffix not in (".md", ".pyc") and not f.name.startswith("test_"))
        elif q.is_file(): out.append(q)
    return list(dict.fromkeys(out))


def library_state():
    """name, size and time of every library file the building sees: enough to notice a change"""
    n = []
    for top in ("assets", "data"):
        for d, sub, files in os.walk(ROOT / top):
            for f in files:
                p = os.path.join(d, f)
                if os.path.islink(p):
                    with contextlib.suppress(OSError): s = os.stat(p); n.append((os.path.relpath(p, ROOT), s.st_size, s.st_mtime_ns))
    return sorted(n)


def imports(f):
    """names of the modules that a script imports, also inside functions; what stands in a `try` with an answer to ImportError is optional and left out"""
    T = ast.parse(f.read_text()); soft = {id(n) for t in ast.walk(T) if isinstance(t, ast.Try) and any("ImportError" in ast.dump(h) or "ModuleNotFoundError" in ast.dump(h) for h in t.handlers) for b in t.body for n in ast.walk(b)}; out = set()
    for n in ast.walk(T):
        if id(n) in soft: continue
        if isinstance(n, ast.Import): out |= {a.name.split(".")[0] for a in n.names}
        elif isinstance(n, ast.ImportFrom) and n.module and not n.level: out.add(n.module.split(".")[0])
    return out - set(sys.stdlib_module_names), T


@functools.lru_cache(None)
def reach(*scripts):
    """everything that these scripts of status/pipeline load or, being the entry of a stage (run.py), start as programs of their own → (files below status/, {package that is not ours: scripts that import it})"""
    top = HOME / "pipeline"; ours = {p.stem: p for p in sorted(top.rglob("*.py"), reverse=True)}; todo, seen, need = [HOME / s for s in scripts], set(), {}
    while todo:
        f = todo.pop()
        if f in seen or not f.is_file(): continue
        seen.add(f); names, T = imports(f)
        if f.name == "run.py": todo += [p for n in ast.walk(T) if isinstance(n, ast.Constant) and isinstance(n.value, str) and re.fullmatch(r"[\w/.\-]+\.py", n.value) for p in (f.parent / n.value, top / n.value, HOME / n.value) if p.is_file()]
        for m in names:
            own = next((p for p in (f.parent / f"{m}.py", top / "lib" / f"{m}.py") if p.exists()), ours.get(m))
            if own: todo.append(own)
            else: need.setdefault(m, set()).add(str(f.relative_to(HOME)))
    return sorted(str(f.resolve().relative_to(HOME)) for f in seen), need


def part(name, keys):
    """some keys of a JSON file: "style,slab", or all but some, at any depth: "-views"; of corrections.json the items with (op=scale,shift) or without (op!=scale) certain operations"""
    f = ROOT / name; v = json.loads(f.read_text()) if f.exists() else {}
    if keys.startswith("-"):
        drop = keys[1:].split(","); less = lambda o: {k: less(x) for k, x in o.items() if k not in drop} if isinstance(o, dict) else [less(x) for x in o] if isinstance(o, list) else o; return less(v)
    if keys.startswith("op"): ops = keys.split("=")[1].split(","); return [i for i in v.get("items", []) if (i.get("op") in ops) != ("!=" in keys)]
    return {k: v.get(k) for k in keys.split(",")}


def prints(step):
    """{what: fingerprint} of everything that decides about the result of a step"""
    P, of = {}, lambda v: hashlib.sha256(json.dumps(v, sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:20]
    for p in step.inputs:
        if p == "library": P[p] = of(library_state())
        elif ":" in p: P[p] = of(part(*p.split(":", 1)))
        else: P.update({os.path.relpath(f, ROOT): sha(f) for f in found([p], ROOT)})
    P.update({"status/" + os.path.relpath(f, HOME): sha(f) for f in found(step.code, HOME)}); P.update({f"option {k}": v for k, v in step.options.items()})
    if step.since: b = book(); P.update({f"the last run of {n}": (b.get(n) or {}).get("at") for n in step.since})
    return P


# --- the book: what ran when with which fingerprints -----------------------------------------------------------------------------------------------------------------------------------
BOOK = WORK / "stages.json"
_book = threading.Lock()


def book():
    try: return json.loads(BOOK.read_text())
    except (OSError, ValueError): return {}


def note(name, entry):
    with _book:
        b = book()
        if entry is None: b.pop(name, None)
        else: b[name] = entry
        keep(BOOK, b)
    with _lock:
        if _sums: keep(_file, _sums)


def stale(step, P=None):
    """why a step has to run, None if it does not"""
    e = book().get(step.name)
    if not e: return "has never run"
    if not e.get("ok"): return "did not finish last time"
    P = P or prints(step); was = e["prints"]; new = [k for k in P if was.get(k) != P[k]]; gone = [k for k in was if k not in P]
    if new or gone: k = (new or gone); return f"{k[0]} {'has changed' if new and k[0] in was else 'is new' if new else 'is gone'}" + (f" (and {len(new) + len(gone) - 1} more)" if len(new) + len(gone) > 1 else "")
    lost = [f for f in e.get("out", []) if not (ROOT / f).exists()]; return f"{lost[0]} is missing" if lost else None


# --- the machine --------------------------------------------------------------------------------------------------------------------------------------------------------------------
def memory():
    """GB that programs can still take"""
    with contextlib.suppress(OSError, ValueError, StopIteration):
        return int(next(l for l in Path("/proc/meminfo").read_text().splitlines() if l.startswith("MemAvailable")).split()[1]) / 2 ** 20
    with contextlib.suppress(OSError, ValueError, subprocess.CalledProcessError): return int(subprocess.check_output(["sysctl", "-n", "hw.memsize"])) / 2 ** 30 * .7
    return 8.0


class Machine:
    """hands out cores and memory: a step that wants more than there is waits until it can have all"""
    def __init__(s, jobs=None, gb=None): s.jobs = jobs or os.cpu_count() or 4; s.most = gb or max(2.0, memory() * .9); s.free, s.room, s.c = s.jobs, s.most, threading.Condition()

    @contextlib.contextmanager
    def take(s, cpus, gb):
        cpus, gb = min(cpus, s.jobs), min(gb, s.most)
        with s.c: s.c.wait_for(lambda: s.free >= cpus and s.room >= gb); s.free -= cpus; s.room -= gb
        try: yield cpus
        finally:
            with s.c: s.free += cpus; s.room += gb; s.c.notify_all()


def target():
    """folder where cargo puts its programs: the shared one of this machine if there is one (engine/.cargo/config.toml), else engine/target"""
    return Path(os.environ.get("CARGO_TARGET_DIR") or (SCRATCH / "cargo-target" if SCRATCH.is_dir() else HOME / "engine/target"))


def heavy(cmd):
    """a machine that many people share has a queue (tools/heavy); others do not"""
    d = Path(os.environ.get("HEAVY_DIR") or SCRATCH / "locks")
    return [str(HOME / "tools/heavy"), *cmd] if d.is_dir() and not os.environ.get("HEAVY_HELD") else cmd


HINTS = [(r"No module named '?([\w.]+)", "the Python package {0} is missing: `showcase.py doctor` says how to install it"), (r"([\w-]+): (?:command )?not found|No such file or directory: '([\w-]+)'", "the program {0} is missing: `showcase.py doctor` says how to install it"),
         (r"No space left on device", "the disk is full: `showcase.py clean ID` removes what can be made again"), (r"MemoryError|Cannot allocate memory", "there was not enough memory: try again with --jobs 1")]


def tail(f, n=14):
    try: L = [l.rstrip()[:240] for l in f.read_text(errors="replace").splitlines() if l.strip()]
    except OSError: return []
    return L[-n:]


def call(cmd, log, cpus=1, lane="", cap=3600, env=None, name="", again=2):
    """runs a command, everything it prints goes to the log; every minute the screen shows its last line. A command that the system has killed for lack of memory is started `again`. Raises Stop"""
    E = {**os.environ, "SHOWCASE_ROOT": str(ROOT), "SHOWCASE_WORK": str(WORK), "CARGO_TARGET_DIR": str(target()), "PYTHONUNBUFFERED": "1", "SHOWCASE_JOBS": str(cpus), "HEAVY_MAX": str(cap), **({"HEAVY_LANE": lane} if lane else {}), **(env or {})}
    log.parent.mkdir(parents=True, exist_ok=True)
    with open(log, "a") as f:
        begin = f.tell(); f.write(f"\n--- {time.strftime('%F %T')}  {' '.join(map(str, cmd))}\n"); f.flush()
        try: p = subprocess.Popen(heavy([str(c) for c in cmd]) if lane != "none" else [str(c) for c in cmd], cwd=HOME, env=E, stdout=f, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL)
        except FileNotFoundError as e: raise Stop(f"{e.filename} is not there", hint(str(e)))
        t = told = time.time(); shown = ""
        try:
            while True:
                done, state, use = os.wait4(p.pid, os.WNOHANG)                                      # and not p.wait(): it tells what the command and everything it started has cost
                if done: p.returncode = os.waitstatus_to_exitcode(state); SPENT.cpu = getattr(SPENT, "cpu", 0) + use.ru_utime + use.ru_stime; break
                now = time.time(); time.sleep(min(.5, .02 + (now - t) / 20))
                if now - told > 60:
                    told = now; last = (tail(log, 1) or [""])[0]
                    if last != shown and not last.startswith("---"): say(name, f"… {round((now - t) / 60)} min: {last[:110]}"); shown = last
                if now - t > cap * 2: p.terminate(); p.wait(); raise Stop(f"stopped after {round((now - t) / 60)} minutes")
        except KeyboardInterrupt: p.terminate(); p.wait(); raise
    if p.returncode == 0:                                                                       # a program that prints a missing package and goes on has left something out
        with open(log, errors="replace") as f: f.seek(begin); lost = re.search(r".*No module named .*", f.read())
        if lost: raise Stop(f"it went on without a Python package, so its result is not complete: {lost[0].strip()[:200]}", hint(lost[0]))
        return
    if p.returncode in (-9, 137) and again and time.time() - t < cap: say(name, "stopped by the system, there was not enough memory: once more in half a minute"); time.sleep(30); return call(cmd, log, cpus, lane, cap, env, name, again - 1)
    end = tail(log); text = "\n".join("    " + l for l in end)
    if p.returncode == 3: raise Stop("a question has to be answered first:\n" + text, "write the answer into building.json or corrections.json and run it again", ask=True)
    raise Stop((f"stopped by the system (signal {-p.returncode if p.returncode < 0 else p.returncode - 128}), usually for lack of memory" if p.returncode < 0 or p.returncode in (137, 143) else "stopped, it took too long" if p.returncode == 124 else f"failed (exit code {p.returncode})") + f", the end of {short(log)}:\n{text}", hint("\n".join(end)))


def hint(text):
    for r, h in HINTS:
        if m := re.search(r, text): return h.format(next((g for g in m.groups() if g), "") if m.groups() else "")
    return ""


def short(p):
    try: return str(Path(p).relative_to(Path.cwd()))
    except ValueError: return str(p)


def span(s): return f"{s:.1f} s" if s < 10 else f"{s:.0f} s" if s < 100 else f"{s / 60:.1f} min"


def do(step, machine, force=False, log=None):
    """runs one step if it has to. True: it ran"""
    for p, stage in step.needs:
        if not found([p], ROOT): raise Stop(f"{p} is missing", f"it is written by the stage `{stage}`: showcase.py run {ROOT.name} --from {stage}")
    P = prints(step); why = "--force" if force else stale(step, P)
    if not why: say(step.name, "nothing has changed"); return False
    log = log or WORK / "log" / (re.sub(r"[^\w.-]+", "_", step.name) + ".log"); log.parent.mkdir(parents=True, exist_ok=True); log.write_text(""); note(step.name, None)
    with machine.take(step.cpus, step.gb) as cpus:
        t = time.time(); SPENT.cpu = 0; say(step.name, f"runs: {why}")
        try: step.run(log) if callable(step.run) else call(step.run, log, cpus, step.lane, step.cap, step.env, step.name)
        except Stop as e: note(step.name, {"ok": False, "ask": e.ask, "at": time.strftime("%F %T"), "seconds": round(time.time() - t, 1), "why": str(e).split("\n")[0]}); raise
        t = time.time() - t
    note(step.name, {"ok": True, "at": time.strftime("%F %T"), "seconds": round(t, 1), "cpu": round(SPENT.cpu, 1), "prints": P, "out": [os.path.relpath(f, ROOT) for f in found(step.out, ROOT)]}); warn = sum(bool(re.search(r"\bwarn", l, re.I)) for l in log.read_text(errors="replace").splitlines())
    last = next((l for l in reversed(tail(log, 6)) if not l.startswith("---")), ""); say(step.name, f"done in {span(t)}{f' ({span(SPENT.cpu)} of computing time)' if SPENT.cpu > 20 else ''}{f', {warn} warnings' if warn else ''}{': ' + last[:130] if last else ''}"); return True


def graph(steps, machine, force=False, begun=None):
    """runs steps in the order of their `after`, side by side where they do not depend on each other. Returns {name: True (ran) | False (nothing to do) | Stop}"""
    done, lock = {}, threading.Condition(); names = {s.name for s in steps}

    def one(s):
        with lock: lock.wait_for(lambda: all(a in done for a in s.after if a in names)); bad = [a for a in s.after if isinstance(done.get(a), Exception)]
        try: r = Stop(f"not started, because {bad[0]} did not finish") if bad else do(s, machine, force)
        except Stop as e: r = e
        except Exception as e: r = Stop(f"{type(e).__name__}: {e}")
        if isinstance(r, Exception) and s.spare: say(s.name, f"WITHOUT {s.spare}: {str(r).splitlines()[0]}"); r = False
        with lock: done[s.name] = r; lock.notify_all()
    T = [threading.Thread(target=one, args=(s,), daemon=True) for s in steps]; [t.start() for t in T]
    for t in T:
        while t.is_alive(): t.join(.5)
    return done


def link_or_copy(a, b):
    """the same file in a second place without its space on the disk, where the file system can do that"""
    b.parent.mkdir(parents=True, exist_ok=True); t = b.with_name(b.name + ".new"); t.unlink(missing_ok=True)
    try: os.link(a, t)
    except OSError: shutil.copy2(a, t)
    t.replace(b)


def packed(f):
    """is a model compressed (tools/pack.mjs)? Then the baker and the builders cannot read it"""
    with open(f, "rb") as h: b = h.read(20); return b"KHR_meshopt_compression" in h.read(int.from_bytes(b[12:16], "little"))


def gather():
    """the building's raw models get their second place in WORK/raw, which `pack` never touches; what is gone from the building goes there, too"""
    raw = WORK / "raw"
    for f in ROOT.glob("assets/**/*.glb"):
        to = raw / f.relative_to(ROOT)
        if not f.is_symlink() and not packed(f) and not (to.exists() and os.path.samefile(f, to)): link_or_copy(f, to)
    for f in raw.glob("assets/geo/*.glb"):
        if not (ROOT / f.relative_to(raw)).exists(): f.unlink()
