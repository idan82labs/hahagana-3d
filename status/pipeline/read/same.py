"""Scale of a plan without dimensions, from other plans of the same building: outer walls, stairs and lifts stand above each
other, so the walls of two sheets are laid over each other at many scales; the one at which they coincide is right."""
import cv2
import numpy as np

import scale
from drawing import Drawing, luma


def walls(D):
    """dark areas of a drawing: [(ring, holes)] in sheet units"""
    out = []
    for f in D.fills:
        c = D.styles[f["style"]]["fill"]
        if c and luma(c) < .62 or f.get("hatch"):
            r = np.array(f["rings"][0], float)
            if np.ptp(r, 0).max() > .004 * max(D.size):
                out.append((r, [np.array(q, float) for q in f["rings"][1:]]))
    return out


def _mask(W, k, n, c):
    """walls painted with k pixels per unit into n x n pixels, point c of the sheet in the middle; sum of squares = 1"""
    im = np.zeros((n, n), np.uint8)
    for r, holes in W:
        cv2.fillPoly(im, [np.round(((q - c) * k + n / 2) * 16).astype(np.int32) for q in (r, *holes)], 1, cv2.LINE_8, 4)
    im = cv2.GaussianBlur(im.astype(np.float32), (0, 0), 1.2)
    im -= im.mean()
    return im / max(float(np.sqrt((im * im).sum())), 1e-9)


class _Walls:
    def __init__(s, D, per_m):
        s.W, s.per_m = walls(D), per_m
        P = np.concatenate([r for r, _ in s.W] or [np.zeros((1, 2))])
        s.c, s.size = (P.min(0) + P.max(0)) / 2, float(np.ptp(P, 0).max()) / per_m


def _curve(A, B, scales, px):
    """how well B at each of the scales coincides with A (best place for each): 0..1"""
    n = cv2.getOptimalDFTSize(int(1.5 * max(A.size, B.size) / px))
    F = np.conj(np.fft.rfft2(_mask(A.W, 1 / (A.per_m * px), n, A.c)))
    return np.array([float(np.fft.irfft2(F * np.fft.rfft2(_mask(B.W, 1 / (q * px), n, B.c)), (n, n)).max()) for q in scales])


def fit(refs, B, span=.17):
    """refs: _Walls with known scales, B with a guess -> (scale of B, how well it coincides 0..1, how sure) or None"""
    refs = [A for A in refs if len(A.W) > 7 and .5 < A.size / max(B.size, 1e-9) < 2]
    if not refs or len(B.W) < 8:
        return None
    size = max(A.size for A in refs + [B])
    S = B.per_m * np.geomspace(1 - span, 1 / (1 - span), 75)
    V = np.array([_curve(A, B, S, size / 330) for A in refs])
    total = lambda V: (V - np.median(V, 1, keepdims=True)).sum(0)         # the storeys vote together: a partition that fits by chance fits on one
    v = total(V)
    i = int(np.argmax(v))
    far = np.abs(np.log(S / S[i])) > .02
    clear, high = 1 - float(v[far].max()) / max(float(v[i]), 1e-9), float(v[i]) / len(refs)
    if clear < .15 or high < .11 or V[:, i].max() < .35:   # a low top: other outlines, other walls
        return None
    use = [refs[k] for k in np.argsort(-V[:, i])[:2]]
    T = S[i] * np.linspace(.988, 1.012, 25)
    u = total(np.array([_curve(A, B, T, size / 850) for A in use]))
    j = int(np.argmax(u))
    q = T[j]
    if 0 < j < len(T) - 1 and u[j - 1] + u[j + 1] < 2 * u[j]:               # top of the parabola through three values
        q += (T[1] - T[0]) * .5 * (u[j - 1] - u[j + 1]) / (u[j - 1] - 2 * u[j] + u[j + 1])
    return float(q), float(V[:, i].max()), min(.88, .6 + .4 * clear + .6 * high)


def settle(found, path):
    """plans whose scale is not sure get it from the plans of the set whose scale is. found: entries of sheets.json,
    path: function (name of a drawing) -> file"""
    P = [s for s in found if s["kind"] == "plan" and s["draw"] and s["per_m"]]
    good = sorted((s for s in P if s["scale_sure"] >= .9), key=lambda s: -s["scale_sure"])[:3]
    weak = [s for s in P if s["scale_sure"] < .7]
    if not good or not weak:
        return
    refs = [_Walls(Drawing.load(path(g["draw"])), g["per_m"]) for g in good]
    for s in weak:
        B = Drawing.load(path(s["draw"]))
        r = fit(refs, _Walls(B, s["per_m"]))
        if not r:
            s["why"].append("laid over the plans with a sure scale no scale fits clearly better than the others")
            continue
        q, v, sure = r
        points = s["file"].lower().endswith(".pdf") or bool(B.meta.get("paper"))
        off, first = q / s["per_m"] - 1, "+".join(B.scale.get("agree", ())) or "the first guess"
        B.per_m = q
        B.scale["candidates"].insert(0, {"from": "floors", "per_m": round(q, 6), "votes": len(refs)})
        B.scale.update({"ratio": scale._ratio(q, points), "from": "floors", "agree": ["floors"], "confidence": round(sure, 2)})
        B.dims = scale.matched(scale.Dims(B), q)
        B.save(path(s["draw"]))
        s["ask"] = [a for a in s["ask"] if not a.startswith("scale not sure")]
        s["per_m"], s["scale"], s["scale_sure"] = q, B.scale["ratio"], round(sure, 2)
        s["counts"]["dims"] = len(B.dims)
        s["why"].append(f"scale from {', '.join(g['sheet'] for g in good)}: at {scale._say(q, points)} the walls lie above each other ({v:.0%}); {first} alone: {abs(off):.1%} {'smaller' if off > 0 else 'larger'}")
