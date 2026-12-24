#!/usr/bin/env python3
"""Outlines of the shop signs -> facade_letters.json (metres at x-height 1, baseline at 0, origin at the left end of the text).
Our own flattening of open fonts (SIL OFL / Apache 2.0): Manrope (in assets/ui/fonts), Inter Display, Caladea, Liberation Serif from the system.
Only needed when a text or a font changes; reading Manrope (woff2) needs the python module `brotli`.

A curve becomes chords of equal error (shorter where it bends more). Corners between two chords stand half a sagitta outside of the curve, so that the
polygon swings evenly around the true outline: the same number of points as a polygon with its corners on the curve, half the error. Small convex rounds
get more points than the letter needs, because the back-lit plate behind it runs HALO further out with the same corners.
usage: python3 status/pipeline/building/facade_letters.py [--out FILE]"""
import json, math, sys
from pathlib import Path
import numpy as np
from fontTools.ttLib import TTFont
from fontTools.pens.recordingPen import DecomposingRecordingPen
from shapely.geometry import Polygon
from shapely.ops import unary_union
from shapely.affinity import scale as scale_, translate

HERE = Path(__file__).resolve().parent; ROOT = HERE.parents[1]; SYS = Path("/usr/share/fonts")
MANROPE = ROOT / "assets/ui/fonts/manrope-latin-wght-normal.woff2"; SIGN = json.loads((ROOT / "data/photogrammetry.json").read_text())["signs"]
# text -> (font file, weight of a variable font, letter spacing in units of the x-height)
SIGNS = {
    "coffee": (MANROPE, 500, .10),
    "coffee mate": (MANROPE, 500, .08),
    "sandwich": (SYS / "opentype/inter/InterDisplay-SemiBold.otf", None, .03),
    "art gallery": (SYS / "truetype/liberation/LiberationSerif-Regular.ttf", None, .13),
    "barley-bree": (SYS / "truetype/crosextra/Caladea-Bold.ttf", None, .07),
    "biscuit": (MANROPE, 800, .04),
}
# text -> its sign in data/photogrammetry.json and the key of its extent: the built x-height follows from the width, as in facade_ext.shop_sign
SIZE = {"coffee": ("coffee_SW", "x"), "coffee mate": ("coffee_mate_NE", "text_x"), "sandwich": ("sandwich", "x"), "art gallery": ("art_gallery", "x"), "barley-bree": ("barley_bree", "x"), "biscuit": ("biscuit", "x")}
XH = .43                                                                 # largest x-height that is built, m
HALO = .010                                                              # overhang of the plate behind the letters, m
ERR = .00030                                                             # largest distance between polygon and true outline at the built size, m
SHARP = math.radians(7)                                                  # a larger change of direction is a corner of the letter
FINE = 48                                                                # samples per curve segment


def sample(seg):
    """dense points of one quadratic or cubic segment"""
    t = np.linspace(0, 1, FINE + 1)[:, None]; q = [np.repeat(np.array(p, float)[None], FINE + 1, 0) for p in seg]
    while len(q) > 1: q = [(1 - t) * a + t * b for a, b in zip(q[:-1], q[1:])]
    return q[0]


def chords(P, closed, tol, d_):
    """polygon corners for a smooth piece of outline given by dense points; its ends stay where they are. d_ = overhang of the plate, signed: > 0 if a left turn is convex"""
    d = np.diff(P, axis=0); L = np.hypot(*d.T); keep = np.r_[True, L > 1e-9]; P = P[keep]; d = np.diff(P, axis=0); L = np.hypot(*d.T); s = np.r_[0, np.cumsum(L)]; a = np.unwrap(np.arctan2(d[:, 1], d[:, 0]))
    if s[-1] < 1e-9: return P[:1]
    turn = np.diff(a, append=a[0] + round((a[-1] - a[0]) / (2 * math.pi)) * 2 * math.pi if closed else a[-1]); k = turn / np.maximum((L + np.r_[L[1:], L[0] if closed else L[-1]]) / 2, 1e-12)
    k = np.r_[k[-1] if closed else k[0], k]; k = np.convolve(np.pad(k, 3, mode="wrap" if closed else "edge"), np.ones(7) / 7, "valid"); w = np.sqrt(np.abs(k) * (1 + np.maximum(0, k * d_))); u = np.r_[0, np.cumsum((w[1:] + w[:-1]) / 2 * L)]              # chords of equal error have equal steps in u
    if u[-1] < 1e-6: return np.array([P[0], P[-1]])
    at = lambda q: np.stack([np.interp(q, u, P[:, 0]), np.interp(q, u, P[:, 1])], 1)
    if tol < 1e-3: return P                                              # finer than the samples (used to measure the error)
    need = u[-1] / (4 * math.sqrt(tol))                                     # steps: sagitta = step² / 8, half of it is the error
    for n in range(3 if closed else 1, 400):
        if n < (need if closed else need + .38 if n > 1 else need * 1.41): continue
        if closed: q = u[-1] * np.arange(n + 1) / n
        elif n < 3: q = np.linspace(0, u[-1], n + 1)
        else: e = .81; q = np.r_[0, e + np.arange(n - 1), n - 2 + 2 * e] * u[-1] / (n - 2 + 2 * e)                          # end chords start on the curve and are a little shorter
        C = at(q); m = at((q[1:] + q[:-1]) / 2); e = np.diff(C, axis=0); le = np.maximum(np.hypot(*e.T), 1e-12); nr = np.stack([e[:, 1], -e[:, 0]], 1) / le[:, None]; sag = ((m - (C[1:] + C[:-1]) / 2) * nr).sum(1)[:, None] * nr       # sagitta of every chord as a vector
        V = C.copy(); V[1:-1] += (sag[:-1] + sag[1:]) / 4
        if closed: V[0] += (sag[-1] + sag[0]) / 4; V[-1] = V[0]
        if gap(P, V) <= tol: break
    return V


def gap(P, V):
    """largest distance of the points P from the polyline V"""
    a, b = V[:-1], V[1:]; d = b - a; q = np.maximum((d ** 2).sum(1), 1e-18); t = np.clip(((P[:, None] - a[None]) * d[None]).sum(2) / q, 0, 1); return float(np.sqrt((((a[None] + t[..., None] * d[None]) - P[:, None]) ** 2).sum(2).min(1)).max())


def outline(segs, tol, d_):
    """closed list of segments (2 points = line, 3 or 4 = curve) -> polygon; smooth neighbours are joined first"""
    head = lambda s, k: (lambda v: math.atan2(v[1], v[0]))(next((v for v in ((np.subtract(s[j], s[0]) if k == 0 else np.subtract(s[-1], s[-1 - j])) for j in range(1, len(s))) if np.hypot(*v) > 1e-9), (1.0, 0.0)))
    turn = lambda a, b: abs((head(b, 0) - head(a, -1) + math.pi) % (2 * math.pi) - math.pi)
    segs = [s for s in segs if max(math.dist(p, s[0]) for p in s[1:]) > 1e-9]; n = len(segs); cut = [len(segs[i]) == 2 or len(segs[i - 1]) == 2 or turn(segs[i - 1], segs[i]) > SHARP for i in range(n)]              # does a new piece begin with segment i?
    if not any(cut): return [tuple(p) for p in chords(np.concatenate([sample(s)[:-1] for s in segs] + [np.array(segs[0][:1], float)]), True, tol, d_)[:-1]]
    i0 = cut.index(True); segs = segs[i0:] + segs[:i0]; cut = cut[i0:] + cut[:i0]; out = []; run = []
    for i in range(n + 1):
        if run and (i == n or cut[i]):
            out += [tuple(run[0][0])] if len(run[0]) == 2 else [tuple(p) for p in chords(np.concatenate([sample(s)[:-1] for s in run] + [np.array(run[-1][-1:], float)]), False, tol, d_)[:-1]]; run = []
        if i < n: run.append(segs[i])
    return out


def contours(gs, name):
    """segments of every closed contour of a glyph in font units"""
    pen = DecomposingRecordingPen(gs); gs[name].draw(pen); C, c, P, P0 = [], [], (0, 0), (0, 0)
    for op, a in pen.value:
        if op == "moveTo": c = []; P = P0 = a[0]
        elif op == "lineTo": c.append([P, a[0]]); P = a[0]
        elif op == "curveTo": c.append([P, *a]); P = a[-1]
        elif op == "qCurveTo":
            on = a[-1]; off = list(a[:-1])
            if on is None: P = P0 = on = ((off[-1][0] + off[0][0]) / 2, (off[-1][1] + off[0][1]) / 2)
            for i, q in enumerate(off):
                e = on if i == len(off) - 1 else ((q[0] + off[i + 1][0]) / 2, (q[1] + off[i + 1][1]) / 2); c.append([P, q, e]); P = e
            if not off: c.append([P, on]); P = on
        elif op in ("closePath", "endPath"):
            if math.dist(P, P0) > 1e-9: c.append([P, P0])
            if len(c) > 1: C.append(c)
            c = []
    return C


def glyph(gs, name, unit, tol=1e-9, halo=0.0):
    """tol, halo in units of `unit` font units"""
    area = lambda r: sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(r, r[1:] + r[:1])) / 2
    C = contours(gs, name)
    if not C: return None
    big = max((area([tuple(p) for s in c for p in sample(s)[:-1]]) for c in C), key=abs); sg = 1 if big > 0 else -1; C = [outline(c, tol * unit, sg * halo * unit) for c in C]; C = [c for c in C if len(c) > 2]
    solid = unary_union([Polygon(r).buffer(0) for r in C if area(r) * sg > 0]); holes = [Polygon(r).buffer(0) for r in C if area(r) * sg < 0]
    return solid.difference(unary_union(holes)) if holes else solid


def text(t, file, wght, track, err=ERR):
    f = TTFont(str(file))
    if wght:
        from fontTools.varLib.instancer import instantiateVariableFont
        f = instantiateVariableFont(f, {"wght": wght})
    gs, cmap, hmtx = f.getGlyphSet(), f.getBestCmap(), f["hmtx"]; x0 = glyph(gs, cmap[ord("x")], f["head"].unitsPerEm / 2); xh = x0.bounds[3]; adv = [hmtx[cmap[ord(ch)]][0] / xh + track for ch in t]
    lo, hi = glyph(gs, cmap[ord(t[0])], xh).bounds[0] / xh, sum(adv[:-1]) + glyph(gs, cmap[ord(t[-1])], xh).bounds[2] / xh; e = SIGN[SIZE[t][0]][SIZE[t][1]]; k = min(XH, abs(e[1] - e[0]) / (hi - lo)); x = 0.0; out = []          # k = built x-height
    for i, ch in enumerate(t):
        n = cmap[ord(ch)]; g = glyph(gs, n, xh, err / k, HALO / k)
        if g is not None:
            q = translate(scale_(g, 1 / xh, 1 / xh, origin=(0, 0)), x, 0).simplify(1e-4)
            out += [q] if q.geom_type == "Polygon" else list(q.geoms)
        x += adv[i]
    r = lambda c: [[round(a - lo, 5), round(b, 5)] for a, b in list(c.coords)[:-1]]
    return {"font": f["name"].getDebugName(1) or Path(file).stem, "width": round(hi - lo, 4), "shapes": [{"outer": r(g.exterior), "holes": [r(h) for h in g.interiors]} for g in out if g.area > 1e-5]}


if __name__ == "__main__":
    res = {t: text(t, *v) for t, v in SIGNS.items()}; out = Path(sys.argv[sys.argv.index("--out") + 1]) if "--out" in sys.argv else HERE / "facade_letters.json"
    for t, v in res.items(): print(f"{t:12s} {v['font']:22s} width/x-height {v['width']:.3f}  shapes {len(v['shapes'])}  points {sum(len(s['outer']) + sum(map(len, s['holes'])) for s in v['shapes'])}")
    out.write_text(json.dumps(res, separators=(",", ":"))); print("ok", out)
