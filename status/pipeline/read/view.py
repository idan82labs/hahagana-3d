"""python3 view.py work/draw/X.json.gz OUT.png [x0 y0 x1 y1] [--over]   what a reader found, drawn anew (for checks)

Fills in their colour, lines black (thin) or by pen width, arcs red, dimensions green, texts blue with their box."""
import sys
from pathlib import Path

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import curves                                             # noqa: E402
from drawing import Drawing                               # noqa: E402

try:
    from PIL import Image, ImageDraw, ImageFont
    FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
except ImportError:
    Image = None


def bgr(h):
    return tuple(int(h[i:i + 2], 16) for i in (5, 3, 1)) if h else (0, 0, 0)


def strokes(im, rings, S, k, c, plain):
    """a hatched area: its lines cut to it; in the check picture on a light ground of its colour"""
    b = np.concatenate(rings) >> 4
    x0, y0 = np.maximum(b.min(0) - 1, 0)
    x1, y1 = np.minimum(b.max(0) + 2, (im.shape[1], im.shape[0]))
    if x1 <= x0 or y1 <= y0:
        return
    m, q = np.zeros((y1 - y0, x1 - x0), np.uint8), np.zeros((y1 - y0, x1 - x0), np.uint8)
    cv2.fillPoly(m, [r - (int(x0) << 4, int(y0) << 4) for r in rings], 255, cv2.LINE_8, 4)
    if not plain:
        q[:] = 70
    w, h = x1 - x0, y1 - y0
    for a, gap in S[:3]:
        d = gap * k
        if d < 2.5:                                       # closer than the pixels: a grey area
            q[:] = np.maximum(q, 110)
            continue
        a = np.radians(a)
        u, n = np.array([np.cos(a), -np.sin(a)]), np.array([np.sin(a), np.cos(a)])
        C = np.array([(0, 0), (w, 0), (0, h), (w, h)]) + (x0, y0)          # lines go on from one area to the next
        for i in range(int(np.floor((C @ n).min() / d)), int(np.ceil((C @ n).max() / d)) + 1):
            p = n * i * d - (x0, y0)
            r = float((np.array([w, h]) / 2 - p) @ u)
            e = np.round(np.stack([p + u * (r - w - h), p + u * (r + w + h)]) * 16).astype(np.int32)
            cv2.line(q, e[0], e[1], 255, 1, cv2.LINE_AA, 4)
    t = (np.minimum(q, m) / 255.0)[:, :, None]
    im[y0:y1, x0:x1] = (im[y0:y1, x0:x1] * (1 - t) + np.array(c) * t).astype(np.uint8)


def render(D, window=None, px=1800, over=None, texts=True, plain=False):
    """`plain`: as the drawing would be printed (the picture of a DXF file), otherwise with colours that show what was read"""
    x0, y0, x1, y1 = window or (0, 0, *D.size)
    k = px / max(x1 - x0, y1 - y0)
    w, h = max(1, round((x1 - x0) * k)), max(1, round((y1 - y0) * k))
    im = np.full((h, w, 3), 255, np.uint8)
    P = lambda q: np.round((np.asarray(q, float).reshape(-1, 2) - (x0, y0)) * (k, -k) * 16 + (0, h * 16)).astype(np.int32)
    if over is not None and D.to_image:
        a, b, c, d, e, f = D.to_image
        M = np.array([[k / a, 0, (-e / a - x0) * k], [0, -k / d, h - (-f / d - y0) * k]])
        im = cv2.warpAffine(over, M, (w, h), flags=cv2.INTER_AREA, borderValue=(255, 255, 255))
        im = (255 - (255 - im.astype(float)) * .45).astype(np.uint8)
    else:
        for f in D.fills:
            c = bgr(D.styles[f["style"]]["fill"])
            if f.get("strokes"):
                strokes(im, [P(r) for r in f["rings"]], f["strokes"], k, c, plain)
            else:
                cv2.fillPoly(im, [P(r) for r in f["rings"]], c, cv2.LINE_AA, 4)
    if over is not None:
        for f in D.fills:
            cv2.polylines(im, [P(r) for r in f["rings"]], True, (0, 150, 255), 1, cv2.LINE_AA, 4)
    for a, b, c, d, s in D.lines:
        st = D.styles[s]
        t = max(1, min(9, round(st["width"] * k)))
        q = P([(a, b), (c, d)])
        cv2.line(im, q[0], q[1], bgr(st["color"]) if not st["dash"] else (200, 120, 0), t, cv2.LINE_AA, 4)
    for cx, cy, r, a0, a1, s in D.arcs:
        st = D.styles[s]
        cv2.polylines(im, [P(curves.arc_points(cx, cy, r, a0, a1, r * .002))], False, bgr(st["color"]) if plain else (0, 0, 230),
                      max(1, min(9, round(st["width"] * k))) if plain else 2, cv2.LINE_AA, 4)
    for m in () if plain else D.dims:
        q = P([m["a"], m["b"]])
        cv2.line(im, q[0], q[1], (60, 160, 0), 2, cv2.LINE_AA, 4)
    for b in () if plain else D.blocks:
        q = P(b["at"])[0]
        cv2.circle(im, q, 64, (200, 0, 200), 2, cv2.LINE_AA, 4)
    if texts and Image is not None:
        p = Image.fromarray(im[:, :, ::-1])
        g = ImageDraw.Draw(p)
        for t in D.texts:
            bx = P([t["box"][:2], t["box"][2:]]) / 16
            if not plain:
                g.rectangle([bx[:, 0].min(), bx[:, 1].min(), bx[:, 0].max(), bx[:, 1].max()], outline=(60, 90, 255))
            f = ImageFont.truetype(FONT, max(4 if plain else 9, min(200 if plain else 40, int(t["h"] * k * 1.35))))
            s, a = t["s"], t.get("rot", 0) % 360
            if plain and abs((a + 180) % 360 - 180) > 1:  # turned text: drawn upright on its own and turned
                q = f.getbbox(s, anchor="ls")
                lab = Image.new("L", (max(1, int(q[2] - q[0]) + 4), max(1, int(q[3] - q[1]) + 4)))
                ImageDraw.Draw(lab).text((2 - q[0], 2 - q[1]), s, fill=255, font=f, anchor="ls")
                lab = lab.rotate(a, expand=True, resample=Image.BICUBIC)
                c = P(t["at"])[0] / 16
                p.paste((0, 0, 0), (int(c[0] - lab.width / 2), int(c[1] - lab.height / 2)), lab)
                continue
            g.text((bx[:, 0].mean(), bx[:, 1].mean()), s, fill=(0, 0, 0) if plain else (0, 30, 220), font=f, anchor="mm")
        im = np.asarray(p)[:, :, ::-1].copy()
    return im


if __name__ == "__main__":
    a = [v for v in sys.argv[1:] if not v.startswith("--")]
    D = Drawing.load(a[0])
    over = None
    if "--over" in sys.argv and D.image:
        p = Path(a[0]).resolve()
        for q in (p.parent / Path(D.image).name, p.parents[2] / D.image):
            if q.exists():
                over = cv2.imread(str(q))
                break
    cv2.imwrite(a[1], render(D, [float(v) for v in a[2:6]] if len(a) >= 6 else None, over=over))
