#!/usr/bin/env python3
"""The examination: every test drawing is read and recognised from nothing but its file, then measured. One line each.

    python3 status/pipeline/plantest/exam.py [main office permit pages dxf scan library offices | FOLDER …] [--work DIR] [--accept | --min]

main     hadas5_plans.pdf, the real input, with the building.json of Hadas 5 (whose assumed heights and bearing are wrong on purpose)
office   the same building drawn by "another office" (draw_b.py), permit by a third one, all floors on one long sheet (draw_c.py), pages the same with a page for every floor, dxf the same as DXF, scan its floor 1 as an old scan; library, offices: two real sheets, of which only some
         numbers are known (real/expect.json).  All these get a building.json that holds the file name and nothing else.
FOLDER   any other building whose exact plan is known: building.json, input/ and truth/data/ as in buildings/hadas5; its name is the name of the folder
A storey that was not recognised counts as missing.  Folders, logs, tables and pictures: DIR/<name>/ (default: work/exam of Hadas 5), DIR/exam.json.  About ten minutes on four free cores.
    --accept  keeps the numbers in exam.json beside this file as the state that must not get worse
    --min     exit code 1 if something is worse than there (walls by more than .01, a count by more than one)
"""
import argparse, hashlib, json, os, shutil, subprocess, sys, time
from pathlib import Path

HERE = Path(__file__).resolve().parent; HOME = HERE.parents[1]; H5 = HOME.parent / "buildings/hadas5"; sys.path.insert(0, str(HERE))
import compare as C                                                                     # noqa: E402
import real_check                                                                       # noqa: E402

ALT = H5 / "input/alternatives"
SET = dict(main=H5 / "input/hadas5_plans.pdf", office=ALT / "hadas5_other_office.pdf", permit=ALT / "hadas5_permit_sheet.pdf", pages=ALT / "hadas5_permit_pages.pdf", dxf=ALT / "hadas5_floors.dxf", scan=ALT / "hadas5_floor1_scan.png", library=HERE / "real" / real_check.E["library"]["file"], offices=HERE / "real" / real_check.E["offices"]["file"])
OWN = {} # name: folder of a building of its own
COUNT = ("doors", "windows", "rooms", "columns", "stairs", "lifts", "fittings", "names", "numbers", "mullions")


def run(name, D):
    """a building folder of its own, read, recognised, checked; the exit codes (3 = a question must be answered first). A sheet is not read again while the file and the reader are the same"""
    R = D / name; f = SET[name]; t = time.time(); about = (OWN.get(name, H5) / "building.json").read_text() if name == "main" or name in OWN else json.dumps({"schema": "showcase-building/1", "id": name, "name": {"en": name, "he": name}, "sheets": [{"file": f"input/{f.name}"}]})
    key = hashlib.md5(b"".join([f.read_bytes(), about.encode(), *(p.read_bytes() for p in sorted((HOME / "pipeline/read").glob("*.py")))])).hexdigest(); same = (R / "read.key").exists() and (R / "read.key").read_text() == key
    if same: [shutil.rmtree(R / k, ignore_errors=True) for k in ("data", "report", "compare")]
    else: shutil.rmtree(R, ignore_errors=True); (R / "input").mkdir(parents=True); shutil.copy(f, R / "input"); (R / "building.json").write_text(about)
    env = {k: v for k, v in os.environ.items() if k != "SHOWCASE_WORK"} | {"SHOWCASE_ROOT": str(R)}; codes = []
    for n, c in (("read", ["read/cli.py", "--jobs", "1"]), ("plan", ["recognise/run.py"]), ("check", ["recognise/run.py", "--check"])):
        if n == "read" and same: codes.append(0); continue
        with open(R / f"{n}.log", "w") as log: codes.append(subprocess.run([sys.executable, str(HOME / "pipeline" / c[0]), *c[1:]], cwd=HOME, env=env, stdout=log, stderr=subprocess.STDOUT).returncode)
        if codes[-1]: break
        if n == "read": (R / "read.key").write_text(key)
    q = R / "report/questions.json"; return dict(codes=codes, s=round(time.time() - t), questions=len(json.loads(q.read_text())) if q.exists() else None)


def measure(name, R):
    if name in real_check.E: return dict(real=real_check.check(name, R))
    try: r = C.compare(OWN.get(name, H5) / "truth", R, ["L01"] if name == "scan" else None, out=R / "compare", quiet=True)
    except SystemExit: return dict(total=None)
    (R / "compare/table.txt").write_text(r["table"] + "\n"); return dict(total=r["total"], offices=[(r["building"].get("offices") or {}).get(k) for k in ("found", "true")])


def worse(new, old):
    """what got worse against the accepted numbers"""
    a, b = new.get("total"), old.get("total")
    if not b: return []
    if not a: return ["no plan"]
    return [f"{k} {a[k]} (was {b[k]})" for k in ("iou",) if a[k] < b[k] - .01] + [f"{k} {a[k][0]:g} (was {b[k][0]:g})" for k in COUNT if a[k][0] < b[k][0] - 1] + [f"{k}: {a[k][2]} too many (was {b[k][2]})" for k in COUNT if len(a[k]) > 2 and a[k][2] > b[k][2] + 1]


def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); a.add_argument("names", nargs="*", default=[]); a.add_argument("--work", type=Path, default=H5 / "work/exam"); a.add_argument("--accept", action="store_true"); a.add_argument("--min", action="store_true"); a = a.parse_args()
    D = a.work.resolve(); f = D / "exam.json"; res = json.loads(f.read_text()) if f.exists() else {}; keep = HERE / "exam.json"; old = json.loads(keep.read_text()) if keep.exists() else {}; bad = 0
    for i, n in enumerate(a.names):
        if n in SET: continue
        b = Path(n).resolve()
        if not (b / "building.json").exists(): sys.exit(f"{n}: neither a drawing of the set nor the folder of a building")
        sheets = {q["file"] for q in json.loads((b / "building.json").read_text())["sheets"]}
        if b.name in SET or len(sheets) != 1: sys.exit(f"{n}: needs a name of its own and one file with all its sheets")
        a.names[i] = b.name; OWN[b.name] = b; SET[b.name] = b / sheets.pop()
    for n in a.names or SET:
        if not SET[n].exists(): print(f"{n:8} not here: {SET[n].name} (real/LICENSES.md says where it is)"); continue
        r = run(n, D); r.update(measure(n, D / n)); res[n] = r; f.write_text(json.dumps(res, indent=1, ensure_ascii=False, default=float) + "\n"); w = worse(r, old.get(n, {})); bad += bool(w)
        print(f"{n:8} {r['s']} s, exit {r['codes']}, {r['questions']} questions | " + (C.line(r["total"]) if r.get("total") else "no plan" if "real" not in r else ", ".join(f"{k} {v}" for k, v in r["real"].items())) + (f" | WORSE: {'; '.join(w)}" if w else ""), flush=True)
    if a.accept: keep.write_text(json.dumps({**old, **{n: {k: v for k, v in res[n].items() if k != "s"} for n in a.names or SET if n in res}}, indent=1, ensure_ascii=False, default=float) + "\n")
    return bool(a.min and bad)


if __name__ == "__main__": sys.exit(main())
