#!/usr/bin/env python3
"""Outlines of letters for the name on the building: `line("Hadas 5")` → polygons, capital height 1, baseline at 0, origin at the left end.

letters.json is our own flattening of two open fonts (SIL Open Font License, status/assets/ui/fonts): Manrope for Latin and digits, Assistant for Hebrew. It is only made again
when the fonts change (`python3 status/pipeline/shell/letters.py --make`, needs fontTools and brotli); reading it needs neither."""
import json, math, sys
from pathlib import Path
from shapely.affinity import translate
from shapely.geometry import Polygon
from shapely.ops import unary_union

HERE = Path(__file__).resolve().parent; FILE = HERE / "letters.json"; FONTS = HERE.parents[1] / "assets/ui/fonts"
WANT = [("assistant-hebrew-wght-normal.woff2", 640, "".join(chr(c) for c in range(0x5D0, 0x5EB)) + "־׳״"),
        ("manrope-latin-wght-normal.woff2", 620, "".join(chr(c) for c in range(0x21, 0x7F)) + "·–&")]
TOL = .0035                                                              # largest distance of a chord from its curve, capital height = 1
_table = {}


def flatten(ops, tol):
    """pen recording → closed rings; every curve in chords of equal error, their corners half a sagitta outside, so that the area stays"""
    rings, now, p = [], [], None
    def curve(f, n, a, b):
        now.extend(f((i + 1) / n) for i in range(n))
    for op, q in ops:
        if op == "moveTo": now = [q[0]]; p = q[0]
        elif op == "lineTo": now.append(q[0]); p = q[0]
        elif op == "qCurveTo":
            pts = list(q)
            if pts[-1] is None: continue
            on = []
            for i, c in enumerate(pts[:-1]): e = pts[-1] if i == len(pts) - 2 else ((c[0] + pts[i + 1][0]) / 2, (c[1] + pts[i + 1][1]) / 2); on.append((c, e))
            for c, e in on:
                a = p; d = math.hypot(a[0] - 2 * c[0] + e[0], a[1] - 2 * c[1] + e[1]); n = max(1, math.ceil(math.sqrt(d / 4 / tol) * .8)); curve(lambda t, a=a, c=c, e=e: tuple((1 - t) ** 2 * a[k] + 2 * t * (1 - t) * c[k] + t * t * e[k] for k in (0, 1)), n, a, e); p = e
        elif op == "curveTo":
            a, (b, c, e) = p, q; d = max(math.hypot(a[0] - 2 * b[0] + c[0], a[1] - 2 * b[1] + c[1]), math.hypot(b[0] - 2 * c[0] + e[0], b[1] - 2 * c[1] + e[1])); n = max(1, math.ceil(math.sqrt(.75 * d / tol) * .8))
            curve(lambda t: tuple((1 - t) ** 3 * a[k] + 3 * t * (1 - t) ** 2 * b[k] + 3 * t * t * (1 - t) * c[k] + t ** 3 * e[k] for k in (0, 1)), n, a, e); p = e
        elif op in ("closePath", "endPath"):
            r = [v for i, v in enumerate(now) if i == 0 or math.dist(v, now[i - 1]) > 1e-6]
            if len(r) > 1 and math.dist(r[0], r[-1]) < 1e-6: r.pop()
            if len(r) > 2: rings.append(r)
            now = []
    return rings


def make():
    from fontTools.pens.recordingPen import DecomposingRecordingPen
    from fontTools.ttLib import TTFont
    from fontTools.varLib.instancer import instantiateVariableFont
    out = {}
    for f, w, chars in WANT:
        t = instantiateVariableFont(TTFont(FONTS / f), {"wght": w}); g, cm = t.getGlyphSet(), t.getBestCmap(); probe = "H" if ord("H") in cm else "ה"
        def rec(ch): p = DecomposingRecordingPen(g); g[cm[ord(ch)]].draw(p); return p.value
        cap = max(y for r in flatten(rec(probe), 1) for _, y in r) * (1.0 if probe == "H" else 1.03)     # Hebrew letters a touch lower than Latin capitals beside them
        for ch in chars:
            if ord(ch) not in cm: continue
            R = [(sum(p[0] * q[1] - q[0] * p[1] for p, q in zip(r, r[1:] + r[:1])), Polygon([(x / cap, y / cap) for x, y in r]).buffer(0)) for r in flatten(rec(ch), TOL * cap)]; way = math.copysign(1, max(R, key=lambda q: abs(q[0]))[0])
            gone = unary_union([q for k, q in R if k * way > 0]).difference(unary_union([q for k, q in R if k * way < 0]))      # strokes of a variable font overlap: the turning direction tells letter from counter
            P = [q.simplify(TOL / 4) for q in (gone.geoms if hasattr(gone, "geoms") else [gone]) if q.geom_type == "Polygon" and q.area > 1e-5]
            out[ch] = {"w": round(g[cm[ord(ch)]].width / cap, 4), "p": [[[[round(x, 4), round(y, 4)] for x, y in r.coords[:-1]] for r in (q.exterior, *q.interiors)] for q in P]}
    FILE.write_text(json.dumps({"_doc": "Letters flattened from Manrope and Assistant (SIL OFL 1.1): w = advance, p = polygons [outer, holes…], capital height 1. Made by letters.py --make", "glyphs": out}, ensure_ascii=False, separators=(",", ":")) + "\n")
    print(len(out), "glyphs", FILE.stat().st_size // 1024, "KB")


def visual(text):
    """logical → visual order for one line: Hebrew from right to left, numbers and Latin words inside it from left to right"""
    he = lambda c: "֐" <= c <= "׿"
    if not any(map(he, text)): return text
    out, word, rtl = [], "", next((he(c) for c in text if c.isalpha()), True)
    runs, cur = [], None
    for c in text:
        k = "h" if he(c) else "l" if c.isalnum() else None
        if k is None: k = "n"
        if cur and (cur[0] == k): cur[1] += c
        else: cur = [k, c]; runs.append(cur)
    runs = [(k, s[::-1] if k != "l" else s) for k, s in runs]; return "".join(s for _, s in (runs[::-1] if rtl else runs))


def line(text, space=.05):
    """(polygons, width) of one line of text; unknown letters are left out and reported by the third value"""
    if not _table: _table.update(json.loads(FILE.read_text())["glyphs"])
    x, out, bad = 0.0, [], []
    for c in visual(text):
        if c == " ": x += .34; continue
        g = _table.get(c)
        if not g: bad.append(c); continue
        out += [translate(Polygon(p[0], p[1:]), x) for p in g["p"]]; x += g["w"] + space
    if not out: return [], 0.0, bad
    lo = min(p.bounds[0] for p in out); hi = max(p.bounds[2] for p in out); return [translate(p, -lo) for p in out], hi - lo, bad


if __name__ == "__main__":
    if "--make" in sys.argv: make()
    else:
        for t in sys.argv[1:] or ["Hadas 5", "הדס 5"]: P, w, bad = line(t); print(t, "->", visual(t), len(P), "polygons", round(w, 2), "wide", sum(len(p.exterior.coords) + sum(len(r.coords) for r in p.interiors) for p in P), "points", bad or "")
