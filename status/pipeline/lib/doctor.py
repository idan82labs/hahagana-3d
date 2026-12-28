"""What a computer must have for a new building: what is there, what is missing and the command that puts it right (`showcase.py doctor`). `showcase.py run` asks it first, for the stages it is going to run.
Needs nothing but Python itself. Linux or macOS; on Windows inside WSL."""
import json, os, re, shutil, subprocess, sys
from dataclasses import dataclass
from importlib import metadata
from pathlib import Path
from root import HOME
import steps as S

REPO, MAC, HERE = HOME.parent, sys.platform == "darwin", Path(__file__).resolve().parents[1]
NEED, PYTHON, NODE, RUST = HERE / "requirements.txt", (3, 12), (20, 0), (1, 80)
SETUP, DRAW = "bash status/pipeline/setup.sh", {"read", "plan", "check"}                        # stages that only read drawings


@dataclass
class Line:
    what: str
    state: str                                                                                  # ok | missing: a stage cannot run | later: a stage makes it itself | extra: only better with it
    text: str
    do: str = ""                                                                                # the command that puts it right


def out(*cmd, wait=60):
    """what a program prints, '' if it is not there"""
    try: return subprocess.run(cmd, capture_output=True, text=True, timeout=wait, check=True).stdout.strip()
    except (OSError, subprocess.SubprocessError): return ""


def number(text): m = re.search(r"(\d+)\.(\d+)(?:\.(\d+))?", text); return tuple(int(v) for v in m.groups() if v) if m else (0, 0)
def dots(v): return ".".join(map(str, v))


def pinned():
    """{package: version} of requirements.txt"""
    return dict(re.match(r"([\w.\-]+)==([\w.]+)", l).groups() for l in NEED.read_text().splitlines() if re.match(r"[\w.\-]+==", l))


def python():
    v = sys.version_info[:3]; how = "brew install python@3.13" if MAC else "sudo apt-get install python3.13 python3.13-venv  (or https://www.python.org/downloads/)"
    yield Line("Python", "ok" if v >= PYTHON else "missing", f"{dots(v)} ({sys.executable})" + ("" if v >= PYTHON else f", {dots(PYTHON)} or newer is needed"), "" if v >= PYTHON else how)
    if v < PYTHON: return                                                                       # what is missing for the wrong one helps nobody
    have, lack, other = 0, [], []
    for p, want in pinned().items():
        try: got = metadata.version(p); have += 1; other += [f"{p} {got} instead of {want}"] if re.sub(r"[.+]?(post|local).*", "", got) != want else []
        except metadata.PackageNotFoundError: lack.append(f"{p}=={want}")
    yield Line("Python packages", "missing" if lack else "ok", f"{have} of {have + len(lack)} of status/pipeline/requirements.txt" + (f", missing: {' '.join(lack)}" if lack else "") + (f"; other versions than tried: {', '.join(other)}" if other else ""), f"{sys.executable} -m pip install -r status/pipeline/requirements.txt   (or {SETUP}, which can also make a folder of its own for them)" if lack else "")


def node():
    v = number(out("node", "--version")); ok = v >= NODE
    yield Line("Node", "ok" if ok else "missing", dots(v) if v > (0, 0) else "not there" if not ok else "", "" if ok else "brew install node" if MAC else "https://nodejs.org/en/download (version 22), or: curl -fsSL https://deb.nodesource.com/setup_22.x | sudo bash - && sudo apt-get install nodejs")


def rust():
    """the light baker is built once; afterwards nothing of this is needed until its source changes"""
    prog = Path(os.environ.get("RT_BAKE") or S.target() / "release/rt-bake"); src = [f for c in ("rt-core", "rt-bake", "lm-codec") for f in (HOME / "engine/crates" / c / "src").rglob("*.rs")]; there = prog.exists(); old = there and not os.environ.get("RT_BAKE") and max(f.stat().st_mtime for f in src) > prog.stat().st_mtime
    v = number(out("cargo", "--version")); cc = any(shutil.which(c) for c in ("cc", "gcc", "clang")); need = "ok" if there and not old else "missing"
    yield Line("Rust (cargo)", "ok" if v >= RUST else need if need == "ok" else "missing", dots(v) if v > (0, 0) else "not there" + (", but the light baker is built already" if need == "ok" else ""), "" if v >= RUST or need == "ok" else "curl --proto '=https' --tlsv1.2 -sSf https://sh.rustup.rs | sh   (https://rustup.rs)")
    yield Line("C compiler (Rust links with it)", "ok" if cc or need == "ok" else "missing", "there" if cc else "not there", "" if cc or need == "ok" else "xcode-select --install" if MAC else "sudo apt-get install build-essential")
    yield Line("light baker rt-bake", "ok" if there and not old else "later", str(prog) if there and not old else f"{'older than its source' if there else 'not built yet'}, the stage `light` does it (about two minutes)", "" if there and not old else SETUP)


def browser():
    """playwright and its Chromium, the way tools/browser.mjs looks for them"""
    js = "const m=await import(process.argv[1]);const b=await m.launch();console.log(b.version());await b.close()"; v = out("node", "--input-type=module", "-e", js, (HOME / "tools/browser.mjs").as_uri(), wait=240)       # a busy computer takes its time
    yield Line("browser for the test pictures", "ok" if v else "missing", f"Chromium {v} (playwright)" if v else "playwright or its Chromium is not there", "" if v else f"{SETUP} browser   (or npm install -g playwright && npx playwright install --with-deps chromium)")


def room(place, T):
    p = Path(place)
    while not p.exists(): p = p.parent
    free = shutil.disk_usage(p).free / 1e9; yield Line("free disk space", "ok" if free > 1.5 else "missing", f"{free:.1f} GB; a building of five storeys takes .2 to .6 GB, the programs up to 2.5 GB more", "" if free > 1.5 else "showcase.py clean ID removes what can be made again")
    m = S.memory(); ok = m > (3 if T & {"light", "test"} else 1); yield Line("free memory", "ok" if ok else "extra", f"{m:.1f} GB; light and test pictures take up to 4 GB", "" if ok else "close other programs, or run with --jobs 1")      # no reason to stop: it may be free again when it is needed


def extras():
    import light                                                                                # knows where basisu may lie
    b = light.tool("basisu"); can = shutil.which("g++") and shutil.which("make") and shutil.which("curl"); yield Line("basisu", "ok" if b else "extra", b or ("not built yet: --quality full does it by itself, a minute" if can else "not there, and curl, make or a C++ compiler is missing to build it: --quality full leaves out the rooms that phones show behind closed windows"), "" if b or can else "xcode-select --install" if MAC else "sudo apt-get install g++ make curl")
    t = out("tesseract", "--list-langs").split(); ok = {"heb", "eng"} <= set(t); yield Line("tesseract", "ok" if ok else "extra", "with Hebrew and English" if ok else "not there or without Hebrew: words on scanned plans are not read, everything else is", "" if ok else "brew install tesseract tesseract-lang" if MAC else "sudo apt-get install tesseract-ocr tesseract-ocr-heb")
    d = shutil.which("dwg2dxf"); yield Line("dwg2dxf", "ok" if d else "extra", d or "not there: plans in DWG have to be saved as DXF or PDF first", "" if d else "brew install libredwg" if MAC else "https://www.gnu.org/software/libredwg (or save the drawing as DXF)")


def look(stages=None, place=HOME, quality="full", all_=False):
    """lines for the stages that are going to run (None = all of them)"""
    T = set(stages or ["light", "test"]); L = list(python())
    if T - DRAW: L += node()
    if "light" in T: L += rust()
    if ("test" in T or ("pack" in T and quality == "full")) and all(l.state == "ok" for l in L if l.what == "Node"): L += browser()
    L += room(place, T)
    if all_: L += extras()
    return L


MARK = {"ok": "ok     ", "missing": "MISSING", "later": "to do  ", "extra": "extra  "}


def show(L):
    for l in L: print(f"{MARK[l.state]}  {l.what:<31} {l.text}" + (f"\n{'':11}→ {l.do}" if l.do else ""))


def main(place):
    L = look(place=place, all_=True); show(L); bad = [l for l in L if l.state in ("missing", "later")]
    print("\neverything is there" if not bad else f"\n{len(bad)} to put right: the lines after the arrows, or all at once: {SETUP}" + ("; the rest only makes some things better" if any(l.state == "extra" for l in L) else "")); return 1 if bad else 0
