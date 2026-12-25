"""Gets the source data of the people: MakeHuman base mesh, morph targets, rig and weights, skins, hair, shoes. All of it CC0, see data/credits/people.json.

    python3 -I fetch.py            into $PEOPLE_TMP (see kit.py); what is there already and has the right checksum is not loaded again

Only data files are unpacked (.obj .mhclo .png .json .gz .npz .mhmat and the licence texts), each one checked to stay inside its folder. No program of the packages is unpacked or run.
"""
import hashlib, os, re, urllib.request, zipfile
from pathlib import Path

TMP = Path(os.environ.get("PEOPLE_TMP", "/tmp/claude-0/s/725425805060/scratchpad/people")); PACKS = "https://files.makehumancommunity.org/asset_packs"
# folder, address, sha256, where to, which files
SOURCES = [
    ("dl/anny-0.6.2-py3-none-any.whl", "https://pypi.org/simple/anny/", "bad70bdc2be0dfa9880d60129c3a1339678f08f493184f637dc2825c3e27b8d2", "anny", r"^anny/data/mpfb2/"), # the data folder of MPFB 2, CC0 (LICENSE.md beside it)
    ("packs/makehuman_system_assets_cc0.zip", f"{PACKS}/makehuman_system_assets/makehuman_system_assets_cc0.zip", "b542127a8e25547c7c29c19f2d1d2adb9a664c80396ecd694095dbc8028a0107", "data", r"^(packs|skins|eyes|eyebrows|hair)/|^clothes/shoes|LICEN|README"),
    ("packs/hair01_cc0.zip", f"{PACKS}/hair01/hair01_cc0.zip", "49445d69848a313ec41a9970f6a0fe4bcf925c9f1c6ef40a76f119c2e07940c9", "data", r"^packs/|^hair/(toigo_blunt_bob|toigo_curled_under_bob|culturalibre_hair_02)/"),
    ("packs/shoes01_cc0.zip", f"{PACKS}/shoes01/shoes01_cc0.zip", "ded3f70428505eabbf1f6d7b5f61196a7366ef20757103d276ad0ed336c35ada", "data", r"^packs/|^clothes/toigo_ballet_flats/"),
]
KINDS = (".obj", ".mhclo", ".png", ".jpg", ".json", ".gz", ".npz", ".mhmat", ".txt", ".md", ".target")


def digest(f):
    h = hashlib.sha256()
    with open(f, "rb") as s:
        for b in iter(lambda: s.read(1 << 20), b""): h.update(b)
    return h.hexdigest()


def load(url, f):
    """one file; a simple index of the package archive is searched for the file name first"""
    ask = lambda u: urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "asset-fetch/1.0"}), timeout=120)
    if url.endswith("/simple/anny/"): url = next(u for u in re.findall(r'href="([^"#]+)', ask(url).read().decode()) if u.endswith(f.name))
    t = f.with_suffix(".part")
    with ask(url) as r, open(t, "wb") as o:
        for b in iter(lambda: r.read(1 << 20), b""): o.write(b)
    t.rename(f)


def main():
    for name, url, sha, to, want in SOURCES:
        f = TMP / name; f.parent.mkdir(parents=True, exist_ok=True)
        if not f.exists() or digest(f) != sha: load(url, f)
        if digest(f) != sha: raise SystemExit(f"{name}: wrong checksum, not unpacked")
        n = 0; out = (TMP / to).resolve()
        with zipfile.ZipFile(f) as z:
            for i in z.infolist():
                p = (out / i.filename).resolve()
                if i.is_dir() or not i.filename.lower().endswith(KINDS) or not re.search(want, i.filename) or out not in p.parents or p.exists(): continue
                p.parent.mkdir(parents=True, exist_ok=True); p.write_bytes(z.read(i)); n += 1
        print(f"{name}: {n} new files in {to}/")


if __name__ == "__main__": main()
