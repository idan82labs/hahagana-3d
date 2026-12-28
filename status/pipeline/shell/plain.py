"""Library models without compression. The repository keeps its models packed (tools/pack.mjs), the scripts here want to read their triangles: plain(file) gives the path of a copy with
plain buffers, made once and kept in WORK/plain (not in WORK/raw: that is what the stage `pack` packs into the building's folder, where these models are links to the library). A model that is not packed is given back as it is."""
import json, os, struct, subprocess
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
from root import HOME, ROOT, WORK  # noqa: E402

RAW = WORK / "plain"


def packed(f):
    with open(f, "rb") as h:
        b = h.read(20)
        if len(b) < 20 or b[:4] != b"glTF": return False
        return b"KHR_meshopt_compression" in h.read(struct.unpack("<I", b[12:16])[0])


def place(f):
    """where the plain copy of a file lies: same path below WORK/plain"""
    p = Path(os.path.abspath(f))
    for top in (ROOT, HOME):
        try: return RAW / p.relative_to(top)
        except ValueError: pass
    return RAW / "other" / p.name


def plain(f, *more):
    """path of the plain version of a GLB; more files go through the same run of node"""
    todo = []
    for q in (f, *more):
        q = Path(q)
        if q.is_file() and packed(q) and not ((to := place(q)).exists() and to.stat().st_mtime >= q.stat().st_mtime): todo.append((q, to))
    if todo:
        r = subprocess.run(["node", str(HOME / "pipeline/shell/unpack.mjs")], input=json.dumps([[str(a), str(b)] for a, b in todo]), capture_output=True, text=True)
        if r.returncode: raise SystemExit(f"unpack.mjs: {r.stderr.strip()[-400:]}")
    f = Path(f); return place(f) if f.is_file() and packed(f) else f


def library(kind="furniture"):
    """all models of one kind plain; the folder that holds them below assets/…"""
    F = sorted((ROOT / f"assets/{kind}").glob("*.glb"))
    if F: plain(*F)
    for q in F:                                                                      # the few that are not packed: links, so that one folder has them all
        t = place(q)
        if not t.exists(): t.parent.mkdir(parents=True, exist_ok=True); t.symlink_to(q.resolve())
    return RAW


def slicer(X):
    """plan/L05_check.py cuts the real models into slices: from now on it reads packed ones through their plain copies"""
    if getattr(X, "plain", False): return X
    read = X.triangles

    def triangles(id):
        f = X.ROOT / f"assets/furniture/{id}.glb"; p = plain(f); r = X.ROOT
        if p != f: X.ROOT = p.parents[2]
        try: return read(id)
        finally: X.ROOT = r
    X.triangles, X.plain = triangles, True; return X


if __name__ == "__main__": print(library(*sys.argv[1:]))
