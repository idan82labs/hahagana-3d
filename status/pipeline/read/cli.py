#!/usr/bin/env python3
"""Stage `read`: the architect's files -> drawings, scale, floors, heights (PIPELINE.md 3.2 and 4).

    python3 status/pipeline/read/cli.py ROOT [--only plans.pdf#3] [--jobs 2] [--no-ocr]

reads ROOT/input/* and writes ROOT/work/draw/<sheet>.json.gz with its picture, ROOT/work/sheets.json and ROOT/work/heights.json.
What a person wrote into ROOT/building.json ("sheets") and ROOT/corrections.json ("scale") wins over what is read."""
import argparse
import json
import os
import re
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import drawing                                            # noqa: E402
import parts                                              # noqa: E402
import sheets as sh                                       # noqa: E402

PICTURES = {".png", ".jpg", ".jpeg", ".tif", ".tiff", ".bmp", ".webp"}
PX_M, PX_MOST = 100, 9000                                 # pixels per metre and the widest picture


def jobs_of(root, only=None):
    """[(path, page or None)] of every file in input/ (folders below it are for other versions), in a stable order"""
    out, notes = [], []
    folder = root / "input"
    if not folder.is_dir():
        raise SystemExit(f"{folder} is missing: put the architect's files there (PDF, DXF, PNG, JPG)")
    files = sorted(q for q in folder.iterdir() if q.is_file() and not q.name.startswith("."))
    below = sorted(q for q in folder.rglob("*") if q.is_file() and q.parent != folder and not q.name.startswith("."))
    if only and any(str(q.relative_to(folder)) == only.split("#")[0] for q in below):
        files = [q for q in below if str(q.relative_to(folder)) == only.split("#")[0]]
        only = only[len(str(files[0].relative_to(folder))) - len(files[0].name):]
    elif not files:                                       # everything lies in folders: then these count
        files = below
    elif below:
        print(f"read: {len(below)} file(s) in folders below input/ are left out")
    for p in files:
        e = p.suffix.lower()
        if e == ".pdf":
            import pdf
            try:
                d = pdf.open_pdf(p)
            except Exception as x:
                notes.append({"file": str(p.relative_to(root)), "problem": f"cannot be opened: {x}"})
                continue
            if d.needs_pass:
                notes.append({"file": str(p.relative_to(root)), "problem": "is locked with a password: export it again without one"})
                continue
            out += [(p, i + 1) for i in range(d.page_count)]
        elif e == ".dxf" or e in PICTURES:
            out.append((p, None))
        elif e in (".dwg", ".rvt", ".pln", ".skp", ".ifc"):
            q = _converted(p, root)
            if q:
                out.append((q, None))
            else:
                notes.append({"file": str(p.relative_to(root)), "problem": f"{e[1:].upper()} files cannot be read: export the plans as DXF (or as PDF with vectors) "
                              + ("(in AutoCAD: SAVEAS, type 'AutoCAD DXF')" if e == ".dwg" else "") + " and put that file here"})
        elif e not in (".json", ".md", ".txt", ".csv"):
            notes.append({"file": str(p.relative_to(root)), "problem": f"{e or 'files without an ending'}: not a drawing that can be read"})
    if only:
        m = re.fullmatch(r"(.*?)(?:#(\d+)?([a-z]*))?", only)
        name, page = m.group(1), int(m.group(2)) if m.group(2) else None
        out = [(p, n) for p, n in out if (p.name == name or str(p.relative_to(root)) == name) and (page is None or n == page)]
        if not out:
            raise SystemExit(f"no sheet '{only}' in {folder}")
    return out, notes


def _converted(p, root):
    """DWG -> DXF when a converter is installed"""
    import shutil
    import subprocess
    if p.suffix.lower() != ".dwg":
        return None
    out = work_of(root) / "convert" / (p.stem + ".dxf")
    tool = shutil.which("dwg2dxf")
    if not tool:
        return None
    out.parent.mkdir(parents=True, exist_ok=True)
    r = subprocess.run([tool, "-y", "-o", str(out), str(p)], capture_output=True)
    return out if r.returncode == 0 and out.exists() and out.stat().st_size > 500 else None


KINDS = ("plan", "section", "elevation", "site", "detail", "ignore")


def corrections(path):
    """the lines of corrections.json: {"items": [...]}, a list of them, or one alone"""
    d = json.loads(path.read_text("utf-8")) if path.exists() else {}
    if isinstance(d, dict):
        d = d.get("items") or ([d] if d.get("op") else [])
        d = [d] if isinstance(d, dict) else d
    return [c for c in d if isinstance(c, dict)] if isinstance(d, list) else []


def _user(root, notes):
    """what a person settled: {(file, page, part): entry of building.json "sheets"}, {sheet: per_m}. They are written by hand: "1:100", "Plan" and 1 for
    a storey are understood, and what is not is said, for whoever wrote it believes that he has answered"""
    said, per_m, b = {}, {}, {}
    if (root / "building.json").exists():
        b = json.loads((root / "building.json").read_text("utf-8"))
        for s in b.get("sheets") or ():
            s, no = dict(s), []
            for k, read in (("scale", _ratio), ("kind", _kind), ("level", sh.level_said), ("page", int)):
                if s.get(k) not in (None, ""):
                    try:
                        s[k] = read(s[k])
                    except (ValueError, TypeError):
                        no.append(f'"{k}": {json.dumps(s.pop(k), ensure_ascii=False)}')
            if s.get("applies_to"):
                try:
                    s["applies_to"] = [sh.level_said(v) for v in (s["applies_to"] if isinstance(s["applies_to"], list) else [s["applies_to"]])]
                except (ValueError, TypeError):
                    no.append(f'"applies_to": {json.dumps(s.pop("applies_to"), ensure_ascii=False)}')
            name = Path(str(s.get("file") or "")).name
            if no:
                notes.append({"file": name or "building.json", "problem": f"building.json says {', '.join(no)}: not understood and left out (storeys are L00, L01, B01, a scale is 100 or \"1:100\", kinds are {', '.join(KINDS)})"})
            said[(name, s.get("page"), s.get("part") or None)] = s
    for c in corrections(root / "corrections.json"):
        if c.get("op") == "scale" and c.get("sheet") and c.get("per_m"):
            per_m[c["sheet"]] = float(c["per_m"])
    return said, per_m, b


def _ratio(v):
    """100, "100", "1:100", "1/100" -> 100.0"""
    if isinstance(v, str):
        m = re.fullmatch(r"(?:1\s*[:/]\s*)?(\d+(?:[.,]\d+)?)", v.strip())
        v = m.group(1).replace(",", ".") if m else "?"
    v = float(v)
    if not 5 <= v <= 5000:
        raise ValueError(v)
    return v


def _kind(v):
    v = str(v).strip().lower()
    v = {"floor plan": "plan", "floorplan": "plan", "roof": "plan", "roof plan": "plan", "site plan": "site", "facade": "elevation", "none": "ignore", "nothing": "ignore"}.get(v, v)
    if v not in KINDS:
        raise ValueError(v)
    return v


def _unused(said, found):
    """answers that fit no drawing"""
    out = []
    for file, page, part in said:
        S = [s for s in found if Path(s["file"]).name == file]
        if not any((page is None or s["page"] == page) and (part is None or page is not None and s.get("part") == part) for s in S):
            have = sorted({s["sheet"] for s in S or found})
            out.append({"file": file or "building.json", "problem": f'building.json, "sheets": the line for {file or "no file"}' + (f", page {page}" if page else "") + (f", part {part}" if part else "")
                        + " fits no drawing and changes nothing. There are " + ", ".join(have[:8]) + (" ..." if len(have) > 8 else "")})
    return out


def read_one(root, path, page, said, per_m, opt):
    """all drawings of one page or file -> [entry of sheets.json]"""
    t0 = time.time()
    e = path.suffix.lower()
    if e == ".pdf":
        import pdf
        ds = pdf.read_sheet(path, page, opt)
    elif e == ".dxf":
        import dxf
        ds = dxf.read_file(path, opt)
    else:
        import raster
        ds = raster.read_file(path, opt)
    out = []
    for D in ds:
        D.meta["file"] = str(path.relative_to(root)) if path.is_relative_to(root) else str(path)
        D.meta["page"] = page
        s = sh.describe(D, path, said, per_m, opt)
        if hasattr(D, "finish"):
            D.finish()
        out.append(_write(root, D, s, path, page))
    print(f"  {path.name}{'#%d' % page if page else ''}: {len(ds)} drawing(s), {time.time() - t0:.1f} s", flush=True)
    return out


def work_of(root):
    """folder for everything the stages hand to each other: ROOT/work, or SHOWCASE_WORK"""
    return Path(os.environ["SHOWCASE_WORK"]).expanduser().resolve() if os.environ.get("SHOWCASE_WORK") else root / "work"


def _name(root, f):
    return str(f.relative_to(root)) if f.is_relative_to(root) else str(f)


def _write(root, D, s, path, page):
    f = work_of(root) / "draw" / drawing.slug(D.sheet)
    f.parent.mkdir(parents=True, exist_ok=True)
    k = min(PX_M / D.per_m if D.per_m else 4000 / max(D.size), PX_MOST / max(D.size))
    D.picture(str(f) + ".png", k)
    D.image = _name(root, Path(str(f) + ".png"))
    D.to_image = [k, 0, 0, -k, 0, k * D.size[1]]
    D.meta["kind"], D.meta["title"] = s["kind"], s["title"]
    s["border"] = D.meta["border"] = parts.aside(D)       # after everything that reads the title block
    D.save(str(f) + ".json.gz")
    s.update({"draw": _name(root, Path(str(f) + ".json.gz")), "image": D.image,
              "counts": {k: len(getattr(D, k)) for k in ("lines", "arcs", "fills", "texts", "blocks", "dims")}})
    return s


def run(root, options=None):
    """-> list of the sheets (entries of work/sheets.json). options: dict with only, jobs, ocr; it gets "blocking": what must be
    answered before the plans can be used"""
    root, opt = Path(root).resolve(), {"only": None, "jobs": 2, "ocr": True, **(options or {})}
    jobs, notes = jobs_of(root, opt["only"])
    said, per_m, building = _user(root, notes)
    work = work_of(root)
    work.mkdir(parents=True, exist_ok=True)
    print(f"read: {len(jobs)} sheet(s) in {root / 'input'}", flush=True)
    found = []
    if opt["jobs"] > 1 and len(jobs) > 1:
        from concurrent.futures import ProcessPoolExecutor
        with ProcessPoolExecutor(min(opt["jobs"], len(jobs))) as ex:
            for r in ex.map(_safe, [(root, p, n, said, per_m, opt) for p, n in jobs]):
                found += r
    else:
        for p, n in jobs:
            found += _safe((root, p, n, said, per_m, opt))
    f = work / "sheets.json"
    if opt["only"] and f.exists():                        # the others stay as they were read
        new = {s["sheet"] for s in found}
        gone = {(s["file"], s["page"]) for s in found}
        found += [s for s in json.loads(f.read_text("utf-8"))["sheets"] if s["sheet"] not in new and (s["file"], s["page"]) not in gone]
        found.sort(key=lambda s: (s["file"], s["page"] or 0, s.get("part") or ""))
    if found and not opt["only"]:
        notes += _unused(said, found)
    import same
    same.settle(found, lambda name: root / name)
    data = sh.settle(found, building, notes)
    _tidy(work / "draw", data["sheets"])
    f.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", "utf-8")
    heights = sh.heights(data["sheets"], building, root)
    (work / "heights.json").write_text(json.dumps(heights, ensure_ascii=False, indent=1) + "\n", "utf-8")
    for s in data["sheets"]:
        print(f"  {s['sheet']:<24} {s['kind']:<9} {','.join(s['applies_to']) or '-':<12} {('1:%g' % s['scale']) if s['scale'] else 'per_m %.4g' % s['per_m'] if s['per_m'] else 'no scale':<12} "
              f"{s['sure']:.2f}  {s['title'] or ''}", flush=True)
    for n in notes:
        print(f"  ! {n['file']}: {n['problem']}")
    opt["blocking"] = sh.blocking(data["sheets"], notes)
    if options is not None:
        options["blocking"] = opt["blocking"]
    return data["sheets"]


def _tidy(folder, sheets):
    """drawings of earlier runs that no sheet uses any more go away"""
    used = {Path(s["draw"]).name[:-len(".json.gz")] for s in sheets if s["draw"]}
    for f in folder.glob("*") if folder.is_dir() else ():
        for e in (".json.gz", ".png"):
            if f.name.endswith(e) and f.name[:-len(e)] not in used:
                f.unlink()


def _safe(a):
    try:
        return read_one(*a)
    except Exception as x:                                # one bad sheet does not stop the others
        import traceback
        root, path, page = a[:3]
        traceback.print_exc()
        name = path.name + (f"#{page}" if page else "")
        return [{**sh.empty(name, str(path.relative_to(root)) if path.is_relative_to(root) else str(path), page), "kind": "ignore",
                 "why": [f"could not be read: {type(x).__name__}: {x}"], "ask": [f"{name} could not be read: {type(x).__name__}: {x}"]}]


def main(argv=None):
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("root", nargs="?", default=os.environ.get("SHOWCASE_ROOT", "."))
    a.add_argument("--only", help="one sheet: plans.pdf#3 or level2.dxf")
    a.add_argument("--jobs", type=int, default=2)
    a.add_argument("--no-ocr", action="store_true")
    o = a.parse_args(argv)
    opt = {"only": o.only, "jobs": o.jobs, "ocr": not o.no_ocr}
    run(Path(o.root), opt)
    for q in opt["blocking"]:
        print("? " + q, flush=True)
    return 3 if opt["blocking"] else 0                    # 3 = something must be answered first


if __name__ == "__main__":
    sys.exit(main())
