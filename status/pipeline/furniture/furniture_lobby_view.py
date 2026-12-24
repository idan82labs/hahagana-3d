"""Look at the models: one labelled sheet of preview renders.
usage: python furniture_lobby_view.py id[,id…] [--views 3q,front,back,close] [--lods] [--clay] [--time dusk] [--w 560 --h 420] [--cols 3] [--out sheet.png]
views: 3q 3qb front back left right top low closeN or "dx,dy,dz[@fov]" (direction from the object to the camera) or "cam:x,y,z>x,y,z[@fov]" """
import json, os, subprocess, sys, tempfile
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont
HERE = Path(__file__).resolve().parent; ROOT = HERE.parents[2]; S = Path(os.environ.get("SCRATCH") or tempfile.gettempdir()) / "furniture_lobby"
DIR = {"3q": "0.75,0.85,0.42", "3ql": "-0.75,0.85,0.42", "3qb": "0.7,-0.85,0.45", "3qbl": "-0.7,-0.85,0.45", "front": "0.001,1,0.12", "back": "0.001,-1,0.12", "left": "-1,0.001,0.12", "right": "1,0.001,0.12", "top": "0.001,0.05,1", "low": "0.6,0.9,0.05", "under": "0.5,0.7,-0.6"}


def shoot(jobs, heavy=True):
    f = S / f"jobs_{abs(hash(json.dumps(jobs))) % 10 ** 9}.json"; f.write_text(json.dumps(jobs)); page = ["/status/pipeline/furniture/furniture_lobby_preview.html"] if (HERE / "furniture_lobby_preview.html").exists() else []
    r = subprocess.run(([str(ROOT / "status/tools/heavy")] if heavy else []) + ["node", str(HERE / "furniture_lobby_shots.mjs"), str(f)] + page, capture_output=True, text=True); f.unlink(missing_ok=True); print(r.stdout[-6000:] if "-v" in sys.argv else "", r.stderr[-3000:], end=""); return r.returncode


def sheet(jobs, out, cols=3, label=True):
    ims = [(j, Image.open(j["out"]).convert("RGB")) for j in jobs if Path(j["out"]).exists()]; w, h = max(i.width for _, i in ims), max(i.height for _, i in ims); rows = -(-len(ims) // cols); im = Image.new("RGB", (w * cols, h * rows), "#444"); d = ImageDraw.Draw(im); ft = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 13)
    for k, (j, i) in enumerate(ims):
        x, y = k % cols * w, k // cols * h; im.paste(i, (x, y))
        if label: d.text((x + 6, y + 4), j.get("label", ""), fill="#ffd040", font=ft, stroke_width=2, stroke_fill="#000")
    im.save(out); print(out, im.size)


def job(aid, view, k, **kw):
    g = aid if aid.endswith(".glb") else f"status/assets/furniture/{aid}.glb"; j = {"glb": g, "out": str(S / f"tmp/{Path(aid).stem}_{os.getpid()}_{k}.png"), "label": f"{Path(aid).stem} {view}", "floor": 1, **kw}; Path(j["out"]).unlink(missing_ok=True); v = view
    if "@" in v: v, j["fov"] = v.split("@")
    if v.startswith("cam:"): j["cam"], j["look"] = v[4:].split(">")
    else: j["dir"] = DIR.get(v, v)
    return j


def scene(items, view, out, **kw):
    """items = [(id or glb path, x, y, z, rot)…] in one picture"""
    j = job(items[0][0], view, 0, **kw); g = lambda i: i if i.endswith(".glb") else f"status/assets/furniture/{i}.glb"; j.update(glb=",".join(g(i[0]) for i in items), off=";".join(f"{i[1]},{i[2]},{i[3] if len(i) > 3 else 0}" for i in items), rot=";".join(str(i[4] if len(i) > 4 else 0) for i in items), out=str(out)); return j


if __name__ == "__main__":
    a = sys.argv[1:]; opt = {}; ids = []
    while a:
        x = a.pop(0)
        if x.startswith("--"): opt[x[2:]] = a.pop(0) if a and not a[0].startswith("--") and x not in ("--lods", "--clay", "--wire", "--nofloor", "--ao", "--room", "--backs") else True
        elif "=" in x: ids.append(x)                                              # own views for one id: "id=view|view|…"
        elif not x.startswith("-"): ids += [i for i in x.split(",") if i]
    kw = {k: (int(opt[k]) if k in "wh" else opt[k]) for k in ("w", "h", "time", "clay", "wire", "bg", "ev", "fov", "lod", "sun", "ao", "room", "env", "n", "soft", "backs", "hide") if k in opt}; kw.setdefault("w", 560); kw.setdefault("h", 420)
    if "nofloor" in opt: kw["floor"] = 0
    views = opt.get("views", "3q,3qb").split(";" if ";" in opt.get("views", "") else ","); jobs = []
    for i in ids:
        i, own = (i.split("=")[0], i.split("=")[1].split("|")) if "=" in i else (i, views)
        for v in own:
            for l in ((0, 1, 2) if "lods" in opt else (kw.get("lod", 0),)): jobs.append(job(i, v, len(jobs), **{**kw, "lod": l})); jobs[-1]["label"] += f" L{l}"
    shoot(jobs); sheet(jobs, opt.get("out", str(S / "sheet.png")), int(opt.get("cols", 3)))
