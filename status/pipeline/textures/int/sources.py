"""CC0 source fetcher (Poly Haven, ambientCG) with an on-disk cache outside the repo.

    from sources import ph, acg
    maps = ph("oak_veneer_01", "2k")          # -> {"albedo": float32 HxWx3 linear, "normal": +Y-up HxWx3, "rough", "ao", "height"} (missing maps are absent)
    maps = acg("Travertine009", "2K-JPG")

Cache: $TEXCACHE (default $SCRATCH/texcache)/cc0/<id>/. Downloads are data only, never executed. Generic User-Agent, nothing personal in the requests.
"""
import io, json, os, urllib.request, zipfile
from pathlib import Path
import numpy as np, cv2

CACHE = Path(os.environ.get("TEXCACHE", os.environ.get("SCRATCH", "/tmp/claude-0/s/725425805060/scratchpad") + "/texcache")) / "cc0"
UA = {"User-Agent": "texture-pipeline/1.0"}
USED = {}                      # id -> credit record, collected by make.py


def _get(url, timeout=180):
    for k in range(3):
        try: return urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=timeout).read()
        except Exception as e: err = e
    raise RuntimeError(f"{url}: {err}")


def srgb2lin(x): x = np.asarray(x, np.float32); return np.where(x <= .04045, x / 12.92, ((x + .055) / 1.055) ** 2.4).astype(np.float32)
def lin2srgb(x): x = np.clip(np.asarray(x, np.float32), 0, 1); return np.where(x <= .0031308, x * 12.92, 1.055 * x ** (1 / 2.4) - .055).astype(np.float32)


def _read(p):
    im = cv2.imread(str(p), cv2.IMREAD_UNCHANGED)
    if im is None: raise RuntimeError(f"cannot read {p}")
    im = im.astype(np.float32) / (65535. if im.dtype == np.uint16 else 255.)
    if im.ndim == 3: im = im[..., :3][..., ::-1]
    return im


def _pack(d):
    o = {}
    for k, p in d.items():
        im = _read(p)
        if k == "albedo": o[k] = srgb2lin(im if im.ndim == 3 else np.repeat(im[..., None], 3, 2))
        elif k == "normal": n = im * 2 - 1; o[k] = n / np.maximum(np.linalg.norm(n, axis=2, keepdims=True), 1e-6)
        else: o[k] = im if im.ndim == 2 else im[..., 0]
    return o


def ph(aid, res="2k", maps=("albedo", "normal", "rough", "ao", "height")):
    d = CACHE / aid; d.mkdir(parents=True, exist_ok=True); j = d / "files.json"
    if not j.exists(): j.write_bytes(_get(f"https://api.polyhaven.com/files/{aid}"))
    f = json.loads(j.read_text()); i = d / "info.json"
    if not i.exists(): i.write_bytes(_get(f"https://api.polyhaven.com/info/{aid}"))
    info = json.loads(i.read_text()); USED[aid] = dict(name=info["name"], author=", ".join(info["authors"]), license="CC0 1.0", url=f"https://polyhaven.com/a/{aid}")
    names = {"albedo": ("Diffuse", "col_1", "diffuse"), "normal": ("nor_gl",), "rough": ("Rough", "rough"), "ao": ("AO", "ao"), "height": ("Displacement", "disp")}; out = {}
    for m in maps:
        n = next((x for x in names[m] if x in f), None)
        if n is None: continue
        r = res if res in f[n] else sorted(f[n])[0]; fmts = f[n][r]; ext = "png" if m in ("height", "normal") and "png" in fmts else "jpg" if "jpg" in fmts else sorted(fmts)[0]
        p = d / f"{m}_{r}.{ext}"
        if not p.exists(): p.write_bytes(_get(fmts[ext]["url"]))
        out[m] = p
    r = _pack(out); r["size"] = info["dimensions"][0] / 1000; return r


def acg(aid, res="2K-JPG", maps=("albedo", "normal", "rough", "ao", "height", "metal")):
    d = CACHE / aid; d.mkdir(parents=True, exist_ok=True); z = d / f"{res}.zip"
    if not z.exists(): z.write_bytes(_get(f"https://ambientcg.com/get?file={aid}_{res}.zip"))
    USED[aid] = dict(name=aid, author="ambientCG (Lennart Demes)", license="CC0 1.0", url=f"https://ambientcg.com/a/{aid}")
    keys = {"_Color.": "albedo", "_NormalGL.": "normal", "_Roughness.": "rough", "_AmbientOcclusion.": "ao", "_Displacement.": "height", "_Metalness.": "metal"}; out = {}
    with zipfile.ZipFile(z) as zf:
        for n in zf.namelist():
            for k, m in keys.items():
                if k in n and m in maps:
                    p = d / f"{m}_{res}{Path(n).suffix.lower()}"
                    if not p.exists(): p.write_bytes(zf.read(n))
                    out[m] = p
    return _pack(out)
