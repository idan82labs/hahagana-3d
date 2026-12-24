#!/usr/bin/env python3
"""Outlines of the shop signs -> facade_letters.json (metres at x-height 1, baseline at 0, origin at the left end of the text).
Our own flattening of open fonts (SIL OFL / Apache 2.0): Manrope (in assets/ui/fonts), Inter Display, Caladea, Carlito, Liberation Serif from the system.
Only needed when a text or a font changes; reading Manrope (woff2) needs the python module `brotli`.
usage: python3 status/pipeline/building/facade_letters.py"""
import json, math, sys
from pathlib import Path
from fontTools.ttLib import TTFont
from fontTools.pens.recordingPen import DecomposingRecordingPen
from shapely.geometry import Polygon
from shapely.ops import unary_union
from shapely.affinity import scale as scale_, translate

HERE = Path(__file__).resolve().parent; ROOT = HERE.parents[1]; SYS = Path("/usr/share/fonts")
MANROPE = ROOT / "assets/ui/fonts/manrope-latin-wght-normal.woff2"
# text -> (font file, weight of a variable font, letter spacing in units of the x-height)
SIGNS = {
    "coffee": (MANROPE, 500, .10),
    "coffee mate": (MANROPE, 500, .08),
    "sandwich": (SYS / "opentype/inter/InterDisplay-SemiBold.otf", None, .03),
    "art gallery": (SYS / "truetype/liberation/LiberationSerif-Regular.ttf", None, .13),
    "barley-bree": (SYS / "truetype/crosextra/Caladea-Bold.ttf", None, .07),
    "biscuit": (MANROPE, 800, .04),
}
TOL = .006                                                               # chord error, x-heights


def curve(p, seg):
    """flatten one quadratic or cubic segment"""
    n = max(2, min(14, math.ceil(math.sqrt(sum(math.dist(a, b) for a, b in zip(seg[:-1], seg[1:])) / (8 * TOL * p)))))
    out = []
    for i in range(1, n + 1):
        q = list(seg); t = i / n
        while len(q) > 1: q = [((1 - t) * a[0] + t * b[0], (1 - t) * a[1] + t * b[1]) for a, b in zip(q[:-1], q[1:])]
        out.append(q[0])
    return out


def glyph(gs, name, unit):
    pen = DecomposingRecordingPen(gs); gs[name].draw(pen); C, c, P = [], [], (0, 0)
    for op, a in pen.value:
        if op == "moveTo": c = [a[0]]; P = a[0]
        elif op == "lineTo": c.append(a[0]); P = a[0]
        elif op == "curveTo": c += curve(unit, [P, *a]); P = a[-1]
        elif op == "qCurveTo":
            on = a[-1]; off = list(a[:-1])
            if on is None: s = ((off[-1][0] + off[0][0]) / 2, (off[-1][1] + off[0][1]) / 2); c = [s]; P = s; on = s
            for i, q in enumerate(off):
                e = on if i == len(off) - 1 else ((q[0] + off[i + 1][0]) / 2, (q[1] + off[i + 1][1]) / 2); c += curve(unit, [P, q, e]); P = e
            if not off: c.append(on); P = on
        elif op in ("closePath", "endPath"):
            if len(c) > 2: C.append(c)
            c = []
    area = lambda r: sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(r, r[1:] + r[:1])) / 2
    if not C: return None
    big = max(C, key=lambda r: abs(area(r))); sg = 1 if area(big) > 0 else -1
    solid = unary_union([Polygon(r).buffer(0) for r in C if area(r) * sg > 0]); holes = [Polygon(r).buffer(0) for r in C if area(r) * sg < 0]
    return solid.difference(unary_union(holes)) if holes else solid


def text(t, file, wght, track):
    f = TTFont(str(file))
    if wght:
        from fontTools.varLib.instancer import instantiateVariableFont
        f = instantiateVariableFont(f, {"wght": wght})
    gs, cmap, hmtx = f.getGlyphSet(), f.getBestCmap(), f["hmtx"]; x0 = glyph(gs, cmap[ord("x")], f["head"].unitsPerEm / 2); xh = x0.bounds[3]; x = 0.0; out = []
    for i, ch in enumerate(t):
        n = cmap[ord(ch)]; g = glyph(gs, n, xh)
        if g is not None:
            q = translate(scale_(g, 1 / xh, 1 / xh, origin=(0, 0)), x, 0).simplify(TOL * .35)
            out += [q] if q.geom_type == "Polygon" else list(q.geoms)
        x += hmtx[n][0] / xh + track
    lo = min(g.bounds[0] for g in out); hi = max(g.bounds[2] for g in out); r = lambda c: [[round(a - lo, 4), round(b, 4)] for a, b in list(c.coords)[:-1]]
    return {"font": f["name"].getDebugName(1) or Path(file).stem, "width": round(hi - lo, 4), "shapes": [{"outer": r(g.exterior), "holes": [r(h) for h in g.interiors]} for g in out if g.area > 1e-5]}


if __name__ == "__main__":
    res = {t: text(t, *v) for t, v in SIGNS.items()}
    for t, v in res.items(): print(f"{t:12s} {v['font']:22s} width/x-height {v['width']:.3f}  shapes {len(v['shapes'])}  points {sum(len(s['outer']) + sum(map(len, s['holes'])) for s in v['shapes'])}")
    (HERE / "facade_letters.json").write_text(json.dumps(res, separators=(",", ":"))); print("ok")
