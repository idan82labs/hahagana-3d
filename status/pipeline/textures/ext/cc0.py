"""Poly Haven / ambientCG downloads (CC0), cached outside the repo. scan("dry_ground_rocks", "2k") -> dict of float32 maps + size in metres."""
import io, json, os, sys, time, urllib.request, zipfile
from pathlib import Path
import cv2, numpy as np
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from encode import CACHE, srgb2lin
D = CACHE / "cc0_ext"; UA = {"User-Agent": "texture-pipeline/1.0"}; USED = {}


def _get(url, path):
    if not path.exists():
        for k in range(4):
            try: b = urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=240).read(); break
            except Exception as e:
                if k == 3: raise
                time.sleep(2 ** k)
        path.parent.mkdir(parents=True, exist_ok=True); path.with_suffix(path.suffix + ".part").write_bytes(b); path.with_suffix(path.suffix + ".part").rename(path)
    return path


def _img(p, srgb=False):
    a = cv2.imread(str(p), cv2.IMREAD_UNCHANGED); m = 65535. if a.dtype == np.uint16 else 255.; a = a.astype(np.float32) / m
    if a.ndim == 3: a = a[..., 2::-1]
    return srgb2lin(a) if srgb else a


def scan(i, res="2k", want=("albedo", "normal", "rough", "ao", "height"), size=None):
    d = D / i; out = {}
    if i[0].isupper():                                    # ambientCG
        z = _get(f"https://ambientcg.com/get?file={i}_{res.upper()}-JPG.zip", d / f"{res}.zip"); K = dict(albedo="_Color", normal="_NormalGL", rough="_Roughness", ao="_AmbientOcclusion", height="_Displacement")
        with zipfile.ZipFile(z) as f:
            for n in f.namelist():
                for k, s in K.items():
                    if k in want and s + "." in n: p = d / f"{k}_{res}{Path(n).suffix}"; p.exists() or p.write_bytes(f.read(n)); out[k] = _img(p, k == "albedo")
        USED[i] = dict(name=i, author="ambientCG", license="CC0-1.0", url=f"https://ambientcg.com/a/{i}")
    else:                                                 # Poly Haven
        f = json.loads(_get(f"https://api.polyhaven.com/files/{i}", d / "files.json").read_text()); info = json.loads(_get(f"https://api.polyhaven.com/info/{i}", d / "info.json").read_text()); L = {k.lower(): v for k, v in f.items()}
        for k, c in dict(albedo=("diffuse", "col_1", "col1", "diff"), normal=("nor_gl",), rough=("rough",), ao=("ao",), height=("displacement", "disp")).items():
            n = next((x for x in c if x in L), None)
            if k not in want or n is None: continue
            v = L[n][res]; e = "png" if k in ("height", "normal") and "png" in v else "jpg"; out[k] = _img(_get(v[e]["url"], d / f"{k}_{res}.{e}"), k == "albedo")
        size = size or info["dimensions"][0] / 1000; USED[i] = dict(name=info["name"], author=", ".join(info["authors"]), license="CC0-1.0", url=f"https://polyhaven.com/a/{i}")
    for k in ("rough", "ao", "height"):
        if k in out and out[k].ndim == 3: out[k] = out[k][..., 0]
    if "normal" in out: out["normal"] = out["normal"] * 2 - 1
    out["size"] = size; return out
