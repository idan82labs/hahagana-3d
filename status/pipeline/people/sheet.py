"""Picture sheet for judging: every figure at 3 m (front and back), 12 m and 40 m, in the size it has on a 1080 line screen with a 50 degree lens.
    python3 sheet.py OUT.jpg ID[:variant] …      reads $PEOPLE_TMP/fig/<id>.pkl"""
import json, pickle, sys
import numpy as np
from PIL import Image, ImageDraw
from kit import *
import atlas
from materials import M

lin = lambda h: tuple(float(atlas.S2L(np.float32(int(h[i:i + 2], 16) / 255))) for i in (1, 3, 5))
def table(v=0):
    T = {}
    for k, d in M.items():
        if k[0] == "_": continue
        T[k] = dict(rgb=lin(d["variants"][v & 7] if "variants" in d else d["color"]), rough=d["rough"], tile=d["tile"], nrm=d["normal"], alpha=d.get("alphaTest", 0), spec=d["spec"], trans=d.get("translucency", 0), sheen=d["sheen"], set="people" if d.get("atlas") else d["set"], atlas=1 if d.get("atlas") else 0)
    return T
_t = {}
def tex(n):
    if n not in _t: _t[n] = atlas.textures("people") if n == "people" else tuple(np.asarray(Image.open(TMP / f"sets/{n}_{m}.png").convert("RGB")) for m in ("albedo", "normal", "arh"))
    return _t[n]


def shot(ms, v, dist, ang, w, h, spp=5, look=None, light=None, fov=50, lines=1080, side=0):
    """w x h pixels cut from a picture of `lines` lines"""
    a = np.radians(ang); q = np.concatenate([m.p for m in ms]); z = look if look is not None else (q[:, 2].max() + q[:, 2].min()) / 2; c = np.array([(q[:, 0].max() + q[:, 0].min()) / 2 + side, (q[:, 1].max() + q[:, 1].min()) / 2, z]); eye = np.array([c[0] + np.sin(a) * dist, c[1] + np.cos(a) * dist, 1.62]); hh = 2 * np.tan(np.radians(fov / 2)) * dist * h / lines; return picture(ms, c, eye, hh, w, h, table(v), tex, spp=spp, light=light)


if __name__ == "__main__":
    out, *ids = sys.argv[1:]; W, H = 400, 760; S = Image.new("RGB", ((2 * W + 230) * len(ids), H), "white"); d = ImageDraw.Draw(S)
    for i, n in enumerate(ids):
        n, v = (n.split(":") + ["0"])[:2]; A = pickle.load(open(TMP / f"fig/{n}.pkl", "rb")); v = int(v); x = i * (2 * W + 230); S.paste(shot(A[0], v, 3, 28, W, H), (x, 0)); S.paste(shot(A[0], v, 3, 205, W, H), (x + W, 0)); s = shot(A[0], v, 12, 28, 110, 200); S.paste(s, (x + 2 * W, 0)); S.paste(shot(A[0], v, 12, 205, 110, 200), (x + 2 * W + 112, 0)); S.paste(shot(A[1], v, 20, 28, 110, 130), (x + 2 * W, 205)); S.paste(shot(A[2], v, 60, 28, 110, 60), (x + 2 * W, 340)); S.paste(s.resize((220, 400), Image.LANCZOS).crop((0, 0, 220, 355)), (x + 2 * W, 405)); d.text((x + 4, 4), n, fill="black"); d.text((x + 2 * W + 4, 4), "12 m", fill="black"); d.text((x + 2 * W + 4, 208), "20 m LOD1", fill="black"); d.text((x + 2 * W + 4, 342), "60 m LOD2", fill="black"); d.text((x + 2 * W + 4, 408), "12 m x2", fill="black")
    S.save(out, quality=90); print(out)
