"""Leaf library: cuts single leaves / flowers / twigs out of the CC0 scans (upright, tip up, normal map rotated with the leaf)
and draws the big indoor leaves procedurally (outline, midrib, secondary and tertiary veins, blotches, gloss).
Every leaf = LEAF/<name>.npz { rgb (sRGB 0..1, bled), a, n (tangent normal -1..1, +y up), r (roughness), t (translucency) } + LEAF/leaves.json {name:{px:[w,h], mean:[linear rgb]}}
usage: python3 leaves.py [name-prefix …]"""
import json, math, sys, zlib
import cv2
import numpy as np
from PIL import Image
from common import *

H_MAX = 640
T = {"u": 90, "ur": 45, "r": 0, "dr": -45, "d": -90, "dl": -135, "l": 180, "ul": 135}
#  name: (scan, component index (reading order), rough direction of the tip in the scan, refine with PCA)
SCAN = {
    **{f"box{i}": ("LeafSet002", i, "u", 0) for i in range(6)},
    **{f"ivyd{k}": ("LeafSet017", i, "u", 0) for k, i in enumerate((2, 0, 5))},
    **{f"ivyl{k}": ("LeafSet029", i, "r", 0) for k, i in enumerate((0, 2, 5, 6))},
    **{f"lant{k}": ("shrub_03", i, "u", 0) for k, i in enumerate((2, 4, 6, 10))},
    **{f"salv{k}": ("shrub_02", i, "u", 1) for k, i in enumerate((4, 1, 7))},
    **{f"pist{k}": ("searsia_lucida", i, d, 1) for k, (i, d) in enumerate(((3, "ul"), (5, "ur"), (6, "ul"), (7, "ul"), (8, "ur")))},
    **{f"need{i}": ("wild_rooibos_bush", i, "ul", 0) for i in range(4)},
    "ursl0": ("flower_ursinia", 24, "r", 1), "ursl1": ("flower_ursinia", 26, "dr", 1), "daisy0": ("flower_ursinia", 4, "u", 0),
    "gaz0": ("flower_gazania", 19, "u", 0), "gaz1": ("flower_gazania", 21, "u", 0), "gazl0": ("flower_gazania", 17, "l", 1),
    **{f"vinl{k}": ("periwinkle_plant", i, d, 1) for k, (i, d) in enumerate(((17, "ur"), (18, "ur"), (6, "r"), (5, "r")))},
    "vinf0": ("periwinkle_plant", 10, "u", 0), "vinf1": ("periwinkle_plant", 15, "u", 0),
    **{f"berm{k}": ("grass_bermuda_01", i, "u", 0) for k, i in enumerate((0, 1, 4, 5, 6, 7, 12, 13, 14, 2))},
    **{f"blade{k}": ("grass_medium_02", i, "u", 0) for k, i in enumerate((0, 2, 3, 4, 5))},
    **{f"dryb{k}": ("grass_medium_02", i, "u", 0) for k, i in enumerate((1, 6, 7))},
    **{f"glau{k}": ("othonna_cerarioides", i, d, 1) for k, (i, d) in enumerate(((2, "r"), (4, "r"), (5, "l"), (6, "u")))},
    **{f"strap{k}": ("Foliage008", i, "r", 0) for k, i in enumerate((0, 3, 5, 4, 6))},
    **{f"reed{k}": ("Foliage001", i, "u", 0) for k, i in enumerate((0, 1, 3, 7))},
    **{f"seed{i}": ("Foliage002", i, "u", 0) for i in range(4)},
    **{f"brome{i}": ("Foliage003", i, "u", 0) for i in range(4)},
    **{f"spk{k}": ("Foliage004", i, "u", 0) for k, i in enumerate((1, 2, 4, 8, 10))},
    **{f"tuft{k}": ("Foliage007", i, "u", 0) for k, i in enumerate((0, 1, 2, 3, 7, 8, 9))},
    **{f"dog{i}": ("LeafSet018", i, "u", 0) for i in range(3)},
    **{f"heart{k}": ("LeafSet023", i, "r", 1) for k, i in enumerate((1, 3, 4, 5))},
    **{f"lilac{k}": ("LeafSet004", i, "u", 0) for k, i in enumerate((1, 2, 5))},
    **{f"beech{k}": ("LeafSet024", i, "u", 0) for k, i in enumerate((0, 1, 2, 3, 5))},
    **{f"ger{k}": ("LeafSet025", i, "u", 0) for k, i in enumerate((0, 1, 3, 5, 7))},
    **{f"rhod{k}": ("LeafSet022", i, "u", 0) for k, i in enumerate((1, 2, 5))},
    "lanc0": ("LeafSet013", 4, "u", 0), "lanc1": ("LeafSet013", 3, "u", 0),
    **{f"horn{k}": ("LeafSet001", i, "u", 0) for k, i in enumerate((0, 1, 4, 5))},
    **{f"twig{k}": ("searsia_lucida", i, d, 0) for k, (i, d) in enumerate(((10, "l"), (11, "u"), (13, "u")))},
}
# leaves that carry artefacts of a baked UV layout: opening radius (px in the scan) that cuts thin streaks
OPEN = {"shrub_02": 5, "shrub_03": 5, "flower_ursinia": 1, "shrub_04": 4}


def _rs(x, size, mode):
    y = cv2.resize(x, size, interpolation=mode); return y[..., None] if y.ndim == 2 else y


def bleed(rgb, a):
    """grow colours under the transparent area (push-pull); rgb = (h,w,c)"""
    w = (a > .5).astype(np.float32)[..., None]; pyr = [(rgb.astype(np.float32) * w, w)]
    while min(pyr[-1][0].shape[:2]) > 2:
        c, m = pyr[-1]; s = (max(1, c.shape[1] // 2), max(1, c.shape[0] // 2)); pyr.append((_rs(c, s, cv2.INTER_AREA), _rs(m, s, cv2.INTER_AREA)))
    c, m = pyr[-1]; f = c / np.maximum(m, 1e-6)
    for c, m in pyr[-2::-1]: f = _rs(f, (c.shape[1], c.shape[0]), cv2.INTER_LINEAR); mm = np.clip(m, 0, 1); f = f * (1 - mm) + np.where(m > 1e-6, c / np.maximum(m, 1e-6), 0) * mm
    return np.where(w > .5, rgb, f)


def comps(src, minarea=600):
    a = np.array(Image.open(SRC / src / "opacity.png").convert("L")); n, lab, st, _ = cv2.connectedComponentsWithStats((a > 110).astype(np.uint8), connectivity=8)
    o = [(k, *st[k]) for k in range(1, n) if st[k][4] >= minarea]; o.sort(key=lambda q: (q[2] // 120, q[1])); return a, lab, o


_maps = {}
def load(src):
    if src not in _maps:
        d = SRC / src; g = lambda f, m: np.asarray(Image.open(d / f).convert(m), np.float32) / 255 if (d / f).exists() else None
        _maps.clear(); _maps[src] = (g("color.png", "RGB"), g("normal.png", "RGB"), g("rough.png", "L"), g("trans.png", "L"), comps(src))
    return _maps[src]


def scan(name):
    src, idx, tip, pca = SCAN[name]; col, nor, rough, trans, (alpha, lab, comp) = load(src); k, x, y, w, h, _ = comp[idx]
    H, W = col.shape[:2]; m = (lab == k)
    if src in OPEN:
        r = OPEN[src]; ker = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r + 1, 2 * r + 1)); q = cv2.morphologyEx(m.astype(np.uint8), cv2.MORPH_OPEN, ker)
        n, l2, st, _ = cv2.connectedComponentsWithStats(q); q = l2 == 1 + int(np.argmax(st[1:, 4])); m &= cv2.dilate(q.astype(np.uint8), ker) > 0
    m = cv2.dilate(m.astype(np.uint8), np.ones((3, 3), np.uint8)) > 0
    a = (alpha.astype(np.float32) / 255) * m; ys, xs = np.nonzero(a > .4); ang = T[tip]
    if pca:
        p = np.stack([xs, -ys], 1).astype(np.float64); p -= p.mean(0); v = np.linalg.eigh(p.T @ p)[1][:, 1]; d = np.array([math.cos(math.radians(ang)), math.sin(math.radians(ang))])
        if v @ d < 0: v = -v
        ang = math.degrees(math.atan2(v[1], v[0]))
    rot = 90 - ang; cx, cy = (xs.min() + xs.max()) / 2, (ys.min() + ys.max()) / 2; c, s = math.cos(math.radians(rot)), math.sin(math.radians(rot))
    q = np.stack([(xs - cx) * c + (cy - ys) * s * -1, (xs - cx) * s + (cy - ys) * c], 1)            # rotated, y up
    x0, x1, y0, y1 = q[:, 0].min() - 3, q[:, 0].max() + 3, q[:, 1].min() - 3, q[:, 1].max() + 3; f = min(1.0, H_MAX / (y1 - y0)); ow, oh = int(round((x1 - x0) * f)), int(round((y1 - y0) * f))
    u, v = np.meshgrid((np.arange(ow) + .5) / f + x0, y1 - (np.arange(oh) + .5) / f); mx = (u * c + v * s + cx).astype(np.float32); my = (cy - (-u * s + v * c)).astype(np.float32)
    sm = lambda im: cv2.remap(cv2.GaussianBlur(im, (0, 0), max(.01, .45 / f)) if f < .8 else im, mx, my, cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)
    A = np.clip(sm(a), 0, 1); rgb = np.clip(sm(col), 0, 1); n = sm(nor) * 2 - 1; n = np.stack([n[..., 0] * c - n[..., 1] * s, n[..., 0] * s + n[..., 1] * c, np.maximum(n[..., 2], .05)], -1)
    n = cv2.GaussianBlur(n, (0, 0), .6); r = np.clip(sm(rough), .15, 1) if rough is not None else np.full(A.shape, .6, np.float32); t = np.clip(sm(trans), 0, 1) if trans is not None else None
    if t is None: g = cv2.cvtColor(rgb.astype(np.float32), cv2.COLOR_RGB2GRAY); t = np.clip(.75 + (g - g[A > .5].mean()) * .8, .3, 1)
    else: t = np.clip(t / max(.05, np.percentile(t[A > .5], 90)), .2, 1)
    return rgb, A, n, r, t


def save(name, rgb, a, n, r, t):
    rgb = bleed(rgb.astype(np.float32), a); n = bleed(n.astype(np.float32), a); n /= np.maximum(np.linalg.norm(n, axis=-1, keepdims=True), 1e-6); m = a > .5; mean = srgb2lin(rgb[m]).mean(0)
    rows = np.nonzero(m.any(1))[0]; bot = m[max(0, rows.max() - max(2, len(rows) // 60)):rows.max() + 1]; xs = np.nonzero(bot.any(0))[0]
    np.savez_compressed(LEAF / f"{name}.npz", rgb=(rgb * 255 + .5).astype(np.uint8), a=(np.clip(a, 0, 1) * 255 + .5).astype(np.uint8), n=((n * .5 + .5) * 255 + .5).astype(np.uint8), r=(np.clip(r, 0, 1) * 255 + .5).astype(np.uint8), t=(np.clip(t, 0, 1) * 255 + .5).astype(np.uint8))
    return {"px": [a.shape[1], a.shape[0]], "mean": [round(float(x), 5) for x in mean], "base": [round(float(xs.mean() / a.shape[1]), 4), round(1 - float(rows.max() + 1) / a.shape[0], 4)]}


def main(pref):
    idx = LEAF / "leaves.json"; J = json.loads(idx.read_text()) if idx.exists() else {}
    names = [k for k in SCAN if not pref or any(k.startswith(p) for p in pref)]; names.sort(key=lambda k: SCAN[k][0])
    for k in names: J[k] = save(k, *scan(k))
    from leaves_proc import PROC
    for k, f in PROC.items():
        if not pref or any(k.startswith(p) for p in pref): J[k] = save(k, *f(np.random.default_rng(zlib.crc32(k.encode()))))
    idx.write_text(json.dumps(J, indent=0)); print(len(J), "leaves")


if __name__ == "__main__": main(sys.argv[1:])
