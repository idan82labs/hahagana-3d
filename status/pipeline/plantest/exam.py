#!/usr/bin/env python3
"""The examination: every test drawing is read and recognised from nothing but its file, then measured. One line each.

    python3 status/pipeline/plantest/exam.py [NAME | FOLDER …] [--work DIR] [--accept | --min]          without a name: all of them

main     hadas5_plans.pdf, the real input, with the building.json of Hadas 5 (whose assumed heights and bearing are wrong on purpose)
ofek3    ofek3_plans.pdf, the real input of the second building, with its building.json
Other hands and files; they get a building.json that holds the file name and nothing else:
office   Hadas 5 by "another office" (draw_b.py); permit by a third one, all floors on one long sheet, pages the same with a page for every floor (draw_c.py); plot by a fourth one, letters as strokes, two plans on a page (draw_d.py); dxf as DXF; scan its floor 1 as an old scan
ofek3_dxf, ofek3_plot, ofek3_permit, ofek3_tender   Ofek 3 as DXF, by the fourth hand, as a permit sheet of 3.4 m by a fifth one (draw_e.py), as a tender set by a sixth one (draw_f.py)
library, offices   two real sheets, of which only some numbers are known (real/expect.json)
FOLDER   any other building whose exact plan is known: building.json, input/ and truth/data/ as in buildings/hadas5; its name is the name of the folder
A storey that was not recognised counts as missing.  Folders, logs, tables and pictures: DIR/<name>/ (default: work/exam of Hadas 5), DIR/exam.json.  About ten minutes on four free cores.
    --accept  keeps the numbers in exam.json beside this file as the state that must not get worse
    --min     exit code 1 if something is worse than there (walls by more than .01, a count by more than one, walls inside offices by more than 3 m)
"""
import argparse, hashlib, json, os, shutil, subprocess, sys, time
from pathlib import Path

HERE = Path(__file__).resolve().parent; HOME = HERE.parents[1]; H5, O3 = (HOME.parent / "buildings" / k for k in ("hadas5", "ofek3")); sys.path.insert(0, str(HERE))
import compare as C                                                                     # noqa: E402
import real_check                                                                       # noqa: E402

ALT, ALT3 = H5 / "input/alternatives", O3 / "input/alternatives"
SET = dict(main=H5 / "input/hadas5_plans.pdf", office=ALT / "hadas5_other_office.pdf", permit=ALT / "hadas5_permit_sheet.pdf", pages=ALT / "hadas5_permit_pages.pdf", dxf=ALT / "hadas5_floors.dxf", plot=ALT / "hadas5_plot.pdf",
           ofek3=O3 / "input/ofek3_plans.pdf", ofek3_dxf=ALT3 / "ofek3_floors.dxf", ofek3_plot=ALT3 / "ofek3_plot.pdf", ofek3_permit=ALT3 / "ofek3_permit_sheet.pdf", ofek3_tender=ALT3 / "ofek3_tender.pdf", scan=ALT / "hadas5_floor1_scan.png", library=HERE / "real" / real_check.E["library"]["file"], offices=HERE / "real" / real_check.E["offices"]["file"])
OWN = dict(ofek3=O3)                                                                    # name: folder of a building of its own, whose building.json is used
house = lambda n: OWN.get(n) or (O3 if n.startswith("ofek3_") else H5)                  # the building that a drawing shows
COUNT = ("doors", "windows", "rooms", "columns", "stairs", "landings", "lifts", "fittings", "names", "numbers", "mullions")


def run(name, D):
    """a building folder of its own, read, recognised, checked; the exit codes (3 = a question must be answered first). A sheet is not read again while the file and the reader are the same"""
    R = D / name; f = SET[name]; t = time.time(); about = (house(name) / "building.json").read_text() if name == "main" or name in OWN else json.dumps({"schema": "showcase-building/1", "id": name, "name": {"en": name, "he": name}, "sheets": [{"file": f"input/{f.name}"}]})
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
    try: r = C.compare(house(name) / "truth", R, ["L01"] if name == "scan" else None, out=R / "compare", quiet=True)
    except SystemExit: return dict(total=None)
    (R / "compare/table.txt").write_text(r["table"] + "\n"); return dict(total=r["total"], offices=[(r["building"].get("offices") or {}).get(k) for k in ("found", "true")])


def worse(new, old):
    """what got worse against the accepted numbers"""
    a, b = new.get("total"), old.get("total")
    if not b: return []
    if not a: return ["no plan"]
    return [f"{k} {a[k]} (was {b[k]})" for k in ("iou",) if a[k] < b[k] - .01] + [f"{k} {a[k][0]:g} (was {b[k][0]:g})" for k in COUNT if k in b and a[k][0] < b[k][0] - 1] + [f"{k}: {a[k][2]} too many (was {b[k][2]})" for k in COUNT if k in b and len(a[k]) > 2 and a[k][2] > b[k][2] + 1] + [f"{n} inside offices {a[k][0]:g} (was {b[k][0]:g})" for k, n, d in (("inner_m", "m of wall", 3), ("inner_doors", "doors", 1)) if k in a and k in b and a[k][0] < b[k][0] - d]


def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); a.add_argument("names", nargs="*", default=[]); a.add_argument("--work", type=Path, default=H5 / "work/exam"); a.add_argument("--accept", action="store_true"); a.add_argument("--min", action="store_true"); a = a.parse_args()
    D = a.work.resolve(); f = D / "exam.json"; res = json.loads(f.read_text()) if f.exists() else {}; keep = HERE / "exam.json"; old = json.loads(keep.read_text()) if keep.exists() else {}; bad = 0
    for i, n in enumerate(a.names):
        if n in SET: continue
        b = Path(n).resolve()
        if b.name in OWN and OWN[b.name].resolve() == b: a.names[i] = b.name; continue
        if not (b / "building.json").exists(): sys.exit(f"{n}: neither a drawing of the set nor the folder of a building")
        sheets = {q["file"] for q in json.loads((b / "building.json").read_text())["sheets"]}
        if b.name in SET or len(sheets) != 1: sys.exit(f"{n}: needs a name of its own and one file with all its sheets")
        a.names[i] = b.name; OWN[b.name] = b; SET[b.name] = b / sheets.pop()
    for n in a.names or SET:
        if not SET[n].exists(): print(f"{n:12} not here: {SET[n].name} (real/LICENSES.md says where it is)"); continue
        r = run(n, D); r.update(measure(n, D / n)); res[n] = r; f.write_text(json.dumps(res, indent=1, ensure_ascii=False, default=float) + "\n"); w = worse(r, old.get(n, {})); bad += bool(w)
        print(f"{n:12} {r['s']} s, exit {r['codes']}, {r['questions']} questions | " + (C.line(r["total"]) if r.get("total") else "no plan" if "real" not in r else ", ".join(f"{k} {v}" for k, v in r["real"].items())) + (f" | WORSE: {'; '.join(w)}" if w else ""), flush=True)
    if a.accept: keep.write_text(json.dumps({**old, **{n: {k: v for k, v in res[n].items() if k != "s"} for n in a.names or SET if n in res}}, indent=1, ensure_ascii=False, default=float) + "\n")
    return bool(a.min and bad)


if __name__ == "__main__": sys.exit(main())
