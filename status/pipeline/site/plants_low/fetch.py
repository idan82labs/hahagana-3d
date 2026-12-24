"""Downloads the CC0 leaf / flower scans (ambientCG, Poly Haven) that are used as raw material for the foliage atlas.
Nothing from here is shipped as is: the scans are cut into single leaves (leaves.py), arranged on modelled sprigs (sprigs.py) and re-rendered to our own atlas.
usage: python3 fetch.py            -> $CACHE/src/<id>/{color,normal,rough,opacity,trans}.png"""
import io, json, os, sys, urllib.request, zipfile
from concurrent.futures import ThreadPoolExecutor
from PIL import Image
from common import SRC

ACG = {k: "2K-JPG" for k in "LeafSet001 LeafSet002 LeafSet004 LeafSet005 LeafSet013 LeafSet014 LeafSet017 LeafSet018 LeafSet022 LeafSet023 LeafSet024 LeafSet025 LeafSet029 Foliage001 Foliage002 Foliage003 Foliage004 Foliage006 Foliage007 Foliage008".split()}
PH = "shrub_01 shrub_02 shrub_03 shrub_04 searsia_lucida wild_rooibos_bush flower_ursinia flower_gazania celandine_01 periwinkle_plant grass_bermuda_01 grass_medium_02 othonna_cerarioides shrub_sorrel_01 dandelion_01".split()


def get(u):
    return urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "asset-pipeline"}), timeout=170).read()


def acg(i, res):
    out = SRC / i
    if (out / "color.png").exists(): return i
    out.mkdir(exist_ok=True); z = zipfile.ZipFile(io.BytesIO(get(f"https://ambientcg.com/get?file={i}_{res}.zip")))
    for n, m in {"Color": "color", "NormalGL": "normal", "Roughness": "rough", "Opacity": "opacity", "Scattering": "trans", "Displacement": "height"}.items():
        f = [x for x in z.namelist() if x.endswith(f"_{n}.jpg")]
        if f: Image.open(io.BytesIO(z.read(f[0]))).convert("RGB" if m in ("color", "normal") else "L").save(out / f"{m}.png")
    return i


def ph(i):
    out = SRC / i; out.mkdir(exist_ok=True)
    if not (out / "info.json").exists(): (out / "info.json").write_bytes(get(f"https://api.polyhaven.com/info/{i}"))      # authors for the credits
    if (out / "color.png").exists(): return i
    d = json.loads(get(f"https://api.polyhaven.com/files/{i}"))
    for n, m in {"nor_gl": "normal", "Rough": "rough", "Alpha": "opacity", "opacity": "opacity", "Mask": "mask", "translucency": "trans", "Displacement": "height", "Diffuse": "color"}.items():
        v = d.get(n, {}).get("2k") or d.get(n, {}).get("1k")
        if not v: continue
        f = v.get("png") or v.get("jpg") or v.get("jpeg"); Image.open(io.BytesIO(get(f["url"]))).convert("RGB" if m in ("color", "normal") else "L").save(out / f"{m}.png")
    return i


if __name__ == "__main__":
    with ThreadPoolExecutor(4) as ex:
        for r in ex.map(lambda k: acg(k, ACG[k]), ACG): print(r, flush=True)
        for r in ex.map(ph, PH): print(r, flush=True)
