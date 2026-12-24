"""Downloads the CC0 bark scans (Poly Haven, ambientCG) into cache/src/<id>/ (each in its own directory; only pictures are kept) and writes the credits file.
usage: python3 -I fetch.py [credits]"""
import io, json, sys, urllib.request, zipfile
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import ROOT, SRC

UA = {"User-Agent": "asset-pipeline"}
# id: (site, used for)
WANT = {"bark_willow_02": ("ph", "bark_brown"), "sakura_bark": ("ph", "bark_grey"), "palm_tree_bark": ("ph", "bark_palm"), "japanese_sycamore": ("ph", "bark_eucalyptus")}
KEYS = {"Diffuse": "col", "nor_gl": "nor", "Rough": "rough", "AO": "ao", "Displacement": "disp"}


def get(url): return urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=120).read()


def fetch(i, site):
    d = SRC / i
    if (d / "col.jpg").exists() or (d / "col.png").exists(): return
    d.mkdir(parents=True, exist_ok=True)
    if site == "ph":
        J = json.loads(get(f"https://api.polyhaven.com/files/{i}"))
        for k, o in KEYS.items():
            f = J.get(k, {}).get("2k", {}); e = "png" if k in ("nor_gl", "Displacement") and "png" in f else "jpg"
            if e in f: (d / f"{o}.{e}").write_bytes(get(f[e]["url"])); print(i, o, e, flush=True)
            else: print(i, "has no", k)
    else:
        z = zipfile.ZipFile(io.BytesIO(get(f"https://ambientcg.com/get?file={i}_2K-JPG.zip"))); m = {"Color": "col", "NormalGL": "nor", "Roughness": "rough", "AmbientOcclusion": "ao", "Displacement": "disp"}
        for n in z.namelist():
            k = Path(n).stem.rsplit("_", 1)[-1]
            if k in m and n.lower().endswith(".jpg"): (d / f"{m[k]}.jpg").write_bytes(z.read(n)); print(i, m[k], flush=True)


def credits():
    o = []
    for i, (site, use) in WANT.items():
        if site == "ph": J = json.loads(get(f"https://api.polyhaven.com/info/{i}")); o.append(dict(name=f"Poly Haven: {J.get('name', i)}", author=", ".join(J.get("authors", {})), license="CC0-1.0", url=f"https://polyhaven.com/a/{i}", used_for=f"texture set {use}"))
        else: o.append(dict(name=f"ambientCG: {i}", author="Lennart Demes", license="CC0-1.0", url=f"https://ambientcg.com/view?id={i}", used_for=f"texture set {use}"))
    p = ROOT / "data/credits/trees.json"; p.parent.mkdir(exist_ok=True); p.write_text(json.dumps(o, indent=1, ensure_ascii=False) + "\n"); print(p)


if __name__ == "__main__":
    if sys.argv[1:] == ["credits"]: credits()
    else: [fetch(i, s) for i, (s, _) in WANT.items()]
