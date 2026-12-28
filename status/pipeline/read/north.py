"""The north arrow: a small symbol of its own with an N (or a Hebrew word for north) beside it, or a block with such a name."""
import math
import re

import numpy as np

_LETTER = re.compile(r"^(?:N|צ|'?צפון'?|north|נ|n)\.?$", re.I)
_BLOCK = re.compile(r"north|צפון|compass|n[_\- ]?arrow|arrow[_\- ]?n\b|nord", re.I)


def find(D):
    """-> {"deg": direction of north CCW from +x of the sheet, "sure", "why", "at"} or None"""
    best = None
    size = max(D.size) or 1
    for t in D.texts:
        if not _LETTER.match(t["s"].strip()) or t["s"].strip() == "n" and t["h"] < 1:
            continue
        r = _symbol(D, t, size)
        if r and (best is None or r["sure"] > best["sure"]):
            best = r
    for b in D.blocks:
        if _BLOCK.search(b["name"]):
            r = {"deg": (b["rot"] + 90) % 360, "sure": .6, "why": f"block '{b['name']}' turned by {b['rot']:g} degrees", "at": list(b["at"])}
            if best is None or best["sure"] < .6:
                best = r
            elif _diff(best["deg"], r["deg"]) < 4:
                best["sure"] = min(.98, best["sure"] + .1)
                best["why"] += " and " + r["why"]
    if best is None:
        best = _shape_only(D, size)
    if best:
        best["deg"] = round(best["deg"] % 360, 2)
        best["sure"] = round(best["sure"], 2)
        best["at"] = [round(v, 3) for v in best["at"]]
    return best


def _diff(a, b):
    return abs((a - b + 180) % 360 - 180)


def _near(D, p, r):
    """what lies within r of p: lines, arcs, small fills (as arrays of points)"""
    L = [l for l in D.lines if math.hypot(l[0] - p[0], l[1] - p[1]) < r and math.hypot(l[2] - p[0], l[3] - p[1]) < r]
    A = [a for a in D.arcs if math.hypot(a[0] - p[0], a[1] - p[1]) + a[2] < 1.25 * r]
    F = []
    for f in D.fills:
        q = np.asarray(f["rings"][0], float)
        if len(q) < 200 and (np.hypot(*(q - p).T) < r).all():
            F.append(q)
    return L, A, F


def _symbol(D, t, size):
    p, h = np.array(t["at"], float), t["h"]
    best = None
    for k in (5, 8, 12):
        L, A, F = _near(D, p, k * h)
        if len(L) + len(A) + len(F) < 1 or len(L) > 400:
            continue
        L = [l for l in L if math.hypot(l[2] - l[0], l[3] - l[1]) > .3 * h]
        cand = []
        rings = sorted((a for a in A if a[4] - a[3] >= 300 and a[2] > .8 * h), key=lambda a: -a[2])
        c = None
        if rings:                                         # a circle with the letter at its edge or outside
            c = np.array(rings[0][:2])
            d = p - c
            if .3 * rings[0][2] < np.hypot(*d) < 2.6 * rings[0][2] + 2 * h:
                cand.append((math.degrees(math.atan2(d[1], d[0])), .7, "letter beside a circle"))
        # the tip of an arrow: a triangle or dart with a sharp corner, or a broad arrow drawn as an outline
        tips = []
        for q in F:
            s = _tip(q)
            if s:
                tips.append(s)
        for q in F + _loops([l for l in L if math.hypot(l[2] - l[0], l[3] - l[1]) > .7 * h], .5 * h):
            s = _broad(q, 1.5 * h)
            if s:
                cand.append((s[1], .82, "outline of an arrow"))
        # the needle: the longest straight line of the symbol
        long = max(L, key=lambda l: math.hypot(l[2] - l[0], l[3] - l[1]), default=None)
        if long is not None and math.hypot(long[2] - long[0], long[3] - long[1]) > 1.8 * h:
            a, b = np.array(long[:2]), np.array(long[2:4])
            if np.hypot(*(a - p)) < np.hypot(*(b - p)):
                a, b = b, a                               # b is the end near the letter
            u = b - a
            deg = math.degrees(math.atan2(u[1], u[0]))
            off = abs((u[0] * (p - a)[1] - u[1] * (p - a)[0]) / np.hypot(*u))
            ahead = (p - a) @ u / (u @ u)
            if off < 1.6 * h and ahead > .5:
                cand.append((deg, .72, "needle that points to the letter"))
        c = _beside(t, L, A, F, h) if len(t["s"]) == 1 else None
        side = math.degrees(math.atan2(*(p - c)[::-1])) if c is not None else None
        for tip, deg, sharp in tips:
            to = p - tip
            along = math.degrees(math.atan2(to[1], to[0]))
            fits = _diff(along, deg) < 40 or np.hypot(*to) < 1.2 * h
            if side is not None:                          # beside a symbol of many parts: a scrap of it is no arrow
                fits = _diff(side, deg) < 25 or _diff(t["rot"] + 90, deg) < 12
            cand.append((deg, (.74 if fits else .35) * (1 if sharp < 50 else .85), "arrow head"))
        if t["rot"] and min(_diff(t["rot"], v) for v in (0, 90, 180, 270)) > 2:
            cand.append((t["rot"] + 90, .55, "the letter is turned with the arrow"))
            for deg, _, why in cand[:-1]:                 # the word stands at the tail of the arrow: only the axis counts
                if "outline" in why and _diff(deg, t["rot"] + 270) < 12:
                    cand[-1] = (t["rot"] + 270, .55, "the word is turned with the arrow")
        if side is not None:
            up = t["rot"] + 90
            cand.append((up, .62, "letter upright over a small symbol") if _diff(side, up) < 12 else (side, .5, "letter beside a small symbol"))
        if not cand:
            continue
        # directions that support each other
        for deg, w, why in cand:
            same = [q for q in cand if _diff(q[0], deg) < 12]
            exact = max(same, key=lambda q: (("needle" in q[2]) * .2 + ("arrow" in q[2]) * .1 + q[1]))
            sure = 1 - np.prod([1 - q[1] for q in same])
            r = {"deg": exact[0], "sure": float(min(.97, sure)) * (.95 if k > 8 else 1), "why": "; ".join(sorted({q[2] for q in same})) + f" ('{t['s']}')", "at": [float(p[0]), float(p[1])]}
            if best is None or r["sure"] > best["sure"] + 1e-9:
                best = r
        if best and best["sure"] > .85:
            break
    return best


def _loops(L, near):
    """closed outlines made of single lines -> [corners (n, 2)]"""
    P, at = [], []
    for l in L:
        k = []
        for p in ((l[0], l[1]), (l[2], l[3])):
            i = next((i for i, q in enumerate(P) if math.hypot(p[0] - q[0], p[1] - q[1]) < near), None)
            if i is None:
                P.append(p)
                i = len(P) - 1
            k.append(i)
        if k[0] != k[1]:
            at.append(tuple(k))
    N = {}
    for a, b in set(at) - {(b, a) for a, b in at if a < b}:
        N.setdefault(a, set()).add(b)
        N.setdefault(b, set()).add(a)
    out, seen = [], set()
    for i in N:
        if i in seen or len(N[i]) != 2:
            continue
        path, last, j = [i], None, i
        while True:
            q = [k for k in N[j] if k != last]
            if len(N[j]) != 2 or not q or len(path) > 14:
                path = None
                break
            last, j = j, q[0]
            if j == i:
                break
            path.append(j)
        if path and len(path) > 2:
            seen |= set(path)
            out.append(np.array([P[k] for k in path], float))
    return out


def _broad(q, least):
    """a broad arrow (shaft and head in one outline): it is the same on both sides of the line through its tip -> (tip, direction) or None"""
    q = _corners(q)
    n = len(q)
    if not 5 <= n <= 9 or np.ptp(q, 0).max() < least:
        return None
    if ((q - q[0])[:, 0] * np.roll(q - q[0], -1, 0)[:, 1] - (q - q[0])[:, 1] * np.roll(q - q[0], -1, 0)[:, 0]).sum() < 0:
        q = q[::-1]
    size, best = np.ptp(q, 0).max(), None
    for i in range(n):
        a, b = q[i - 1] - q[i], q[(i + 1) % n] - q[i]
        la, lb = np.hypot(*a), np.hypot(*b)
        if abs(la - lb) > .08 * size or a[0] * b[1] - a[1] * b[0] > 0:            # both sides of the tip are equal and it sticks out
            continue
        far = [abs(np.hypot(*(q[(i + k) % n] - q[i])) - np.hypot(*(q[i - k] - q[i]))) for k in range(2, n // 2 + 1)]
        u = -(a / la + b / lb)
        turn = math.degrees(math.acos(max(-1, min(1, (a @ b) / (la * lb)))))
        if max(far) < .08 * size and np.hypot(*u) > .3 and turn < 125 and any(_reflex(q, k) for k in range(n)):
            if best is None or la > best[2]:
                best = (q[i], math.degrees(math.atan2(u[1], u[0])), la)
    return best[:2] if best else None


def _reflex(q, i):
    a, b = q[i] - q[i - 1], q[(i + 1) % len(q)] - q[i]
    return a[0] * b[1] - a[1] * b[0] < 0


def _beside(t, L, A, F, h):
    """middle of a small symbol of its own that stands beside a letter, nothing else near it"""
    X = [((l[0], l[1]), (l[2], l[3])) for l in L] + [((a[0] - a[2], a[1] - a[2]), (a[0] + a[2], a[1] + a[2])) for a in A if a[4] - a[3] > 60] + [(tuple(q.min(0)), tuple(q.max(0))) for q in F]
    if len(X) < 4:
        return None
    B = np.array([(min(a[0], b[0]), min(a[1], b[1]), max(a[0], b[0]), max(a[1], b[1])) for a, b in X])
    b = np.array(t["box"], float)
    out = ~((B[:, 0] > b[0] - .1 * h) & (B[:, 1] > b[1] - .1 * h) & (B[:, 2] < b[2] + .1 * h) & (B[:, 3] < b[3] + .1 * h))      # not the strokes of the letter
    B = B[out]
    wide = np.maximum(B[:, 2] - B[:, 0], B[:, 3] - B[:, 1])
    B = B[(wide < 6 * h) | (np.minimum(B[:, 2] - B[:, 0], B[:, 3] - B[:, 1]) > .1 * wide)]             # no underlines, no frames
    if len(B) < 4:
        return None
    gap = lambda p, q: np.maximum(np.maximum(p[..., 0] - q[..., 2], q[..., 0] - p[..., 2]), np.maximum(p[..., 1] - q[..., 3], q[..., 1] - p[..., 3]))
    on = gap(B, b) < 1.2 * h
    while True:
        more = np.array([on[i] or (on & (gap(B, B[i]) < .5 * h)).any() for i in range(len(B))])
        if (more == on).all():
            break
        on = more
    if on.sum() < 4:
        return None
    x0, y0, x1, y1 = B[on, 0].min(), B[on, 1].min(), B[on, 2].max(), B[on, 3].max()
    if max(x1 - x0, y1 - y0) > 9 * h or max(x1 - x0, y1 - y0) < 1.2 * h or max(x1 - x0, y1 - y0) > 3 * min(x1 - x0, y1 - y0) + h:
        return None
    return np.array([(x0 + x1) / 2, (y0 + y1) / 2])


def _tip(q):
    """a polygon of 3 or 4 corners with one sharp corner -> (corner, direction in degrees, angle of the corner)"""
    q = _corners(q)
    n = len(q)
    if n not in (3, 4):
        return None
    ang = []
    for i in range(n):
        a, b = q[i - 1] - q[i], q[(i + 1) % n] - q[i]
        c = (a @ b) / max(np.hypot(*a) * np.hypot(*b), 1e-12)
        ang.append(math.degrees(math.acos(max(-1, min(1, c)))))
    i = int(np.argmin(ang))
    if ang[i] > 65 or sorted(ang)[1] < ang[i] + 6:
        return None
    a, b = q[i - 1] - q[i], q[(i + 1) % n] - q[i]
    u = -(a / np.hypot(*a) + b / np.hypot(*b))
    return q[i], math.degrees(math.atan2(u[1], u[0])), ang[i]


def _corners(q):
    """ring without the points that lie on a straight line"""
    out = []
    n = len(q)
    for i in range(n):
        a, b = q[i] - q[i - 1], q[(i + 1) % n] - q[i]
        la, lb = np.hypot(*a), np.hypot(*b)
        if la > 1e-9 and lb > 1e-9 and abs(a[0] * b[1] - a[1] * b[0]) > .03 * la * lb:
            out.append(q[i])
    return np.array(out).reshape(-1, 2)


def _shape_only(D, size):
    """no letter that can be read: a dart in a circle, on its own, only one of them (marks of sections have a letter and come in pairs)"""
    import scipy.ndimage as ndi

    import parts
    cell = size / parts.CELLS
    L = np.array([l[:4] for l in D.lines], float).reshape(-1, 4)
    m = parts.occupied(D, L[~parts.frames(L, *D.size)], cell)
    big = ndi.binary_dilation(m, np.ones((5, 5), bool))
    lab, n = ndi.label(big)
    found = []
    for i, s in enumerate(ndi.find_objects(lab), 1):
        w, h = s[1].stop - s[1].start, s[0].stop - s[0].start
        if not (10 < max(w, h) < .11 * parts.CELLS and min(w, h) > 5):
            continue
        x0, y0, x1, y1 = s[1].start * cell, s[0].start * cell, s[1].stop * cell, s[0].stop * cell
        F = [np.asarray(f["rings"][0], float) for f in D.fills if x0 <= f["rings"][0][0][0] <= x1 and y0 <= f["rings"][0][0][1] <= y1]
        k = sum(1 for l in D.lines if x0 <= l[0] <= x1 and y0 <= l[1] <= y1)
        if not F or len(F) > 12 or k > 60:
            continue
        T = [t for t in (_tip(q) for q in F if len(q) < 60) if t]
        ext = max(x1 - x0, y1 - y0)
        T = [t for t in T if t[2] < 60]
        if not T:
            continue
        tip, deg, sharp = max(T, key=lambda t: np.hypot(*(t[0] - (np.array([x0 + x1, y0 + y1]) / 2))))
        c = np.array([x0 + x1, y0 + y1]) / 2
        to = tip - c
        ring = any(a[4] - a[3] >= 300 and np.hypot(a[0] - c[0], a[1] - c[1]) < .3 * ext and .2 * ext < a[2] < .75 * ext for a in D.arcs)
        word = any(x0 - .5 * ext < t["at"][0] < x1 + .5 * ext and y0 - .5 * ext < t["at"][1] < y1 + .5 * ext for t in D.texts)
        if np.hypot(*to) > .25 * ext and ring and not word:
            found.append({"deg": math.degrees(math.atan2(to[1], to[0])), "sure": .35, "why": "a small arrow in a circle, without a letter that could be read", "at": [float(c[0]), float(c[1])]})
    return found[0] if len(found) == 1 else None
