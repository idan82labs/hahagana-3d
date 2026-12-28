"""Several plans on one sheet, or side by side in the model space of a DXF file -> one drawing each (`#3a`, `#3b`)."""
import itertools
import math
import re

import numpy as np
import shapely
from scipy import ndimage as ndi

import titles

CELLS = 700                                               # the sheet as a grid of so many cells


def reach(size):
    """the length that gaps and cells are measured by: the longer side, but on a long sheet with many drawings in a row what a usual sheet of this height would have"""
    return min(max(size), 1.6 * min(size)) if min(size) > 0 else max(size)


def split(D, windows=()):
    """-> [D] or its parts, in reading order. `windows`: what the layouts of a DXF show: [(name, box, texts)]"""
    w, h = D.size
    if max(w, h) <= 0 or len(D.lines) + len(D.fills) < 40:
        return [D]
    cell = reach(D.size) / CELLS
    lines = np.array([l[:4] for l in D.lines], float).reshape(-1, 4)
    frame = frames(lines, w, h)
    T = [t for t in titles.titles(D) if t["text"] is not None and t["score"] > .8 and (t["floors"] or t["kind"] in ("section", "elevation", "site"))]
    if windows:
        P = by_windows(D, windows)
        if P:
            return P
    # the title block stands beside the drawings and names several of them in one line: it is none of them, and its lines join nothing
    block = border(D).get("title block")
    if block and ((block[2] - block[0]) * (block[3] - block[1]) > .25 * w * h or sum(within(block, a[:2]) and 70 <= a[4] - a[3] <= 100 and a[2] > .004 * max(w, h) for a in D.arcs) > 2):
        block = None
    if block:
        own = [t for t in T if not within(block, D.texts[t["text"]]["at"])]
        T = own or T
        mid = (lines[:, :2] + lines[:, 2:]) / 2
        m = .003 * max(w, h)
        frame = frame | ((mid > (block[0] - m, block[1] - m)) & (mid < (block[2] + m, block[3] + m))).all(1)
    mask = occupied(D, lines[~frame], cell)
    if block:
        i, j = (max(0, int(v / cell) - 1) for v in block[:2])
        mask[j:int(block[3] / cell) + 2, i:int(block[2] / cell) + 2] = False
    best = None
    for gap in (.012, .02, .006):                         # share of the sheet that separates two drawings
        lab, comps = clusters(mask, max(1, round(gap * CELLS)))
        mains = pick(D, lab, comps, T, cell)
        if len(mains) > 1:
            best = (lab, mains)
            break
    if not best:
        return [D]
    lab, mains = best
    out = cut(D, lab, mains, cell, frame, T, block)
    # two drawings that stand closer to each other than the others: a part with two titles is looked at again by itself
    parts = [r for q in out for r in (split(q) if len(out) > 1 and several(q) else [q])]
    if len(parts) > len(out):
        base = D.sheet if "#" in D.sheet else f"{D.sheet}#"
        for n, q in enumerate(parts):
            q.sheet, q.meta["part"] = base + letter(n), letter(n)
    return parts


def places(D):
    """the drawings of a page before anything is read on it, and how each is turned -> (grid of numbers, cell, {number: degrees}); 0 = the rest of the paper"""
    w, h = D.size
    lines = np.array([l[:4] for l in D.lines], float).reshape(-1, 4)
    if max(w, h) <= 0 or len(lines) < 40:
        return None
    cell = reach(D.size) / CELLS
    off = frames(lines, w, h)
    block = border(D).get("title block")
    if block:
        off |= ((lines[:, :2] + lines[:, 2:]) / 2 > block[:2]).all(1) & ((lines[:, :2] + lines[:, 2:]) / 2 < block[2:]).all(1)
    mask = occupied(D, lines[~off], cell)
    if block:
        mask[max(0, int(block[1] / cell) - 1):int(block[3] / cell) + 2, max(0, int(block[0] / cell) - 1):int(block[2] / cell) + 2] = False
    lab, C = clusters(mask, max(1, round(.012 * CELLS)))
    ink = max((c[2] for c in C), default=0)
    C = [c for c in C if c[2] > .05 * ink]
    if not C:
        return None
    near = np.where(np.isin(lab, [c[0] for c in C]) & mask, lab, 0)
    far, idx = ndi.distance_transform_edt(near == 0, return_indices=True)
    near = np.where(far < .03 * CELLS, near[idx[0], idx[1]], 0)
    if block:
        near[max(0, int(block[1] / cell) - 1):int(block[3] / cell) + 2, max(0, int(block[0] / cell) - 1):int(block[2] / cell) + 2] = 0
    d = lines[:, 2:] - lines[:, :2]
    n = np.hypot(*d.T)
    a = np.degrees(np.arctan2(d[:, 1], d[:, 0])) % 90
    m = np.clip(((lines[:, :2] + lines[:, 2:]) / 2 / cell).astype(int), 0, [near.shape[1] - 1, near.shape[0] - 1])
    own = near[m[:, 1], m[:, 0]]
    turn = {}
    for c in C:
        k = (own == c[0]) & (n > 6 * cell) & ~off
        if not k.any():
            turn[c[0]] = 0.0
            continue
        v = np.histogram(a[k], np.arange(0, 90.5, .5), weights=n[k])[0]
        v = v + np.roll(v, 1)
        b = float(np.argmax(v)) * .5                      # the fullest degree
        q = (a[k] - b + 45) % 90 - 45
        q, u = q[np.abs(q) < 1], n[k][np.abs(q) < 1]
        t = (b + float(np.average(q, weights=u)) + 45) % 90 - 45
        turn[c[0]] = 0.0 if abs(t) < .3 else t
    return near, cell, turn


def several(D):
    """the titles of two different drawings, both written as large as titles are, on one: [text, text] or []"""
    T = [t for t in titles.titles(D) if t["text"] is not None and t["score"] > .8 and (t["floors"] or t["kind"] in ("section", "elevation", "site"))]
    T = [t for t in T if t["score"] > .6 * max(q["score"] for q in T)]
    by = {}
    for t in T:
        by.setdefault((tuple(t["floors"]["floors"]) + (t["floors"]["role"],) if t["floors"] else (), t["kind"]), t["s"])
    return list(by.values()) if len(by) > 1 else []


def merged(D):
    """was a second drawing lost in this one? Titles of two that stand apart and not in the title block -> [text, text] or []"""
    b = border(D).get("title block")
    if not several(D):
        return []
    T = [t for t in titles.titles(D) if t["text"] is not None and t["score"] > .8 and (t["floors"] or t["kind"] in ("section", "elevation", "site")) and not (b and within(b, D.texts[t["text"]]["at"]))]
    top = max((t["score"] for t in T), default=0)
    key = lambda t: (tuple(t["floors"]["floors"]) + (t["floors"]["role"],) if t["floors"] else (), t["kind"])
    at = lambda t: np.array(D.texts[t["text"]]["at"])
    for t in T:
        for q in T:
            if t["score"] == top and q["score"] > .6 * top and key(q) != key(t) and np.abs(at(t) - at(q)).max() > .2 * reach(D.size):
                return [t["s"], q["s"]]
    return []


def frames(L, w, h):
    """lines of sheet borders: long ones, straight along the sheet, with everything on one side or next to such a line"""
    if not len(L):
        return np.zeros(0, bool)
    dx, dy = np.abs(L[:, 2] - L[:, 0]), np.abs(L[:, 3] - L[:, 1])
    H, V = (dy < 1e-3 * dx) & (dx > .55 * w), (dx < 1e-3 * dy) & (dy > .55 * h)
    y, x = (L[:, 1] + L[:, 3]) / 2, (L[:, 0] + L[:, 2]) / 2
    return H & ((y < .08 * h) | (y > .92 * h)) | V & ((x < .08 * w) | (x > .92 * w))


def occupied(D, L, cell):
    """grid of cells that hold ink (texts do not count: titles stand between the drawings)"""
    ny, nx = int(D.size[1] / cell) + 3, int(D.size[0] / cell) + 3
    m = np.zeros((ny, nx), bool)
    import cv2
    im = np.zeros((ny, nx), np.uint8)
    P = lambda a: np.round(np.asarray(a, float) / cell).astype(np.int32)
    if len(L):
        cv2.polylines(im, list(P(L).reshape(-1, 2, 2)), False, 1)
    for f in D.fills:
        r = np.asarray(f["rings"][0], float)
        a = np.ptp(r, axis=0)
        if a[0] * a[1] < .5 * D.size[0] * D.size[1]:      # not the coloured paper
            cv2.polylines(im, [P(r)], True, 1)
    for x, y, r, a0, a1 in (a[:5] for a in D.arcs):       # only the piece that is drawn: the circle of a flat arc reaches far into the next drawing
        if r < 2 * cell:
            cv2.circle(im, tuple(P((x, y)).tolist()), 1, 1)
        elif r * math.radians(a1 - a0) < 2 * max(D.size):
            t = np.radians(np.linspace(a0, a1, 3 + int(r * math.radians(a1 - a0) / cell / 2)))
            cv2.polylines(im, [P(np.stack([x + r * np.cos(t), y + r * np.sin(t)], 1))], False, 1)
    m |= im > 0
    return m


def clusters(mask, gap):
    """things nearer to each other than `gap` cells belong together -> labels, [(number, box, cells)]"""
    k = 2 * (gap // 2) + 1
    big = ndi.binary_dilation(mask, np.ones((k, k), bool)) if k > 1 else mask
    lab, n = ndi.label(big, np.ones((3, 3), int))
    out = []
    count = np.bincount(lab[mask], minlength=n + 1)
    for i, s in enumerate(ndi.find_objects(lab), 1):
        out.append((i, (s[1].start, s[0].start, s[1].stop, s[0].stop), int(count[i])))
    return lab, out


def pick(D, lab, comps, T, cell):
    """the clusters that are drawings of their own: [(number, box, title)] or [] when the sheet is one drawing"""
    if len(comps) < 2:
        return []
    area = lambda b: (b[2] - b[0]) * (b[3] - b[1])
    top = max(area(c[1]) for c in comps)
    ink = max(c[2] for c in comps)
    C = [c for c in comps if area(c[1]) > .07 * top and c[2] > .06 * ink and min(c[1][2] - c[1][0], c[1][3] - c[1][1]) > .03 * CELLS]
    if len(C) < 2:
        return []
    doors = {c[0]: 0 for c in C}
    for a in D.arcs:
        if 70 <= a[4] - a[3] <= 100:
            x, y = a[0] / cell, a[1] / cell
            for c in C:
                b = c[1]
                if b[0] <= x <= b[2] and b[1] <= y <= b[3]:
                    doors[c[0]] += 1
                    break
    # a title block or a legend: many texts, few lines, at the edge of the sheet
    def like(b, o):
        return all(abs((b[k + 2] - b[k]) - (o[k + 2] - o[k])) < .03 * max(o[2] - o[0], o[3] - o[1]) for k in (0, 1))

    def table(c):
        b = c[1]
        if sum(like(b, o[1]) for o in C) >= 3:             # itself and two more of the same size: plans of one building on the same axes
            return False
        texts = sum(1 for t in D.texts if b[0] <= t["at"][0] / cell <= b[2] and b[1] <= t["at"][1] / cell <= b[3])
        edge = max(b[2] / (D.size[0] / cell), 1 - b[0] / (D.size[0] / cell), b[3] / (D.size[1] / cell), 1 - b[1] / (D.size[1] / cell)) > .93
        return edge and texts > 5 and things.get(c[0], 0) < 6 * texts and things.get(c[0], 0) < .25 * max(things.values())
    things = {}
    mids = [((l[0] + l[2]) / 2, (l[1] + l[3]) / 2) for l in D.lines] + [(a[0], a[1]) for a in D.arcs]
    if mids:
        q = np.clip((np.array(mids) / cell).astype(int), 0, [lab.shape[1] - 1, lab.shape[0] - 1])
        things = dict(enumerate(np.bincount(lab[q[:, 1], q[:, 0]], minlength=lab.max() + 1).tolist()))
        C = [c for c in C if not table(c)]
        if len(C) < 2:
            return []
    # every title goes to the drawing it stands under, over or in
    named = {}
    for t in T:
        q = D.texts[t["text"]]
        x, y = q["at"][0] / cell, q["at"][1] / cell
        best = None
        for c in C:
            b = c[1]
            dx = max(b[0] - x, x - b[2], 0)
            dy = max(b[1] - y, y - b[3], 0)
            d = dx * 1.6 + dy + (0 if y < b[1] + .1 * (b[3] - b[1]) else 4)      # titles are usual below the drawing
            if d < .16 * CELLS and (best is None or d < best[0]):
                best = (d, c[0])
        if best:
            named.setdefault(best[1], []).append((t["score"] - best[0] * .02, t))
    title = {k: max(v, key=lambda s: s[0])[1] for k, v in named.items()}
    keys = {(tuple(t["floors"]["floors"]) + (t["floors"]["role"],) if t["floors"] else (), t["kind"]) for t in title.values()}
    with_title = [c for c in C if c[0] in title]
    # one whose title was not understood is a drawing all the same, if it has doors or the size of one that has a title
    more = [c for c in C if c[0] not in title and c[2] > .2 * ink and (doors[c[0]] >= 3 or any(like(c[1], o[1]) for o in with_title))]
    # the title stands in a chain of dimensions below the plan: it is the plan's title
    for c in list(with_title):
        far = lambda o: max(o[1][0] - c[1][2], c[1][0] - o[1][2], 0) + max(o[1][1] - c[1][3], c[1][1] - o[1][3], 0)
        slim = lambda b: min(b[2] - b[0], b[3] - b[1])
        own = min((o for o in more if (o[2] > 3 * c[2] or slim(c[1]) < .3 * slim(o[1])) and doors[o[0]] >= 3 and far(o) < .06 * CELLS), key=far, default=None)
        if title[c[0]]["kind"] == "plan" and not doors[c[0]] and own:
            title[own[0]] = title.pop(c[0])
            with_title, more = [o for o in with_title if o is not c] + [own], [o for o in more if o is not own]
    if len(with_title) >= 2 and len(keys) >= 2 or with_title and more and _apart(with_title + more):
        return [(c[0], c[1], title.get(c[0])) for c in with_title + more]
    # no titles: drawings of about the same size that all have doors
    P = [c for c in C if doors[c[0]] >= 3]
    if len(P) >= 2:
        a = [max(c[1][2] - c[1][0], c[1][3] - c[1][1]) for c in P]
        if min(a) > .6 * max(a) and _apart(P):
            return [(c[0], c[1], title.get(c[0])) for c in P]
    return []


def _apart(P):
    for i, a in enumerate(P):
        for b in P[i + 1:]:
            p, q = a[1], b[1]
            if min(p[2], q[2]) - max(p[0], q[0]) > 0 and min(p[3], q[3]) - max(p[1], q[1]) > 0:
                return False
    return True


def within(b, p):
    return b[0] <= p[0] <= b[2] and b[1] <= p[1] <= b[3]


def cut(D, lab, mains, cell, frame, T, block=None):
    """every element goes to the nearest of the main clusters, those of the title block to none"""
    near = np.zeros(lab.shape, int)
    for i, (num, _, _) in enumerate(mains, 1):
        near[lab == num] = i
    idx = ndi.distance_transform_edt(near == 0, return_distances=False, return_indices=True)
    near = near[idx[0], idx[1]]
    for i, (_, _, t) in enumerate(mains, 1):              # the title comes along even if it stands nearer to another one
        if t:
            b = D.texts[t["text"]]["box"]
            near[max(0, int(b[1] / cell)):int(b[3] / cell) + 1, max(0, int(b[0] / cell)):int(b[2] / cell) + 1] = i

    if block:
        near[max(0, int(block[1] / cell)):int(block[3] / cell) + 2, max(0, int(block[0] / cell)):int(block[2] / cell) + 2] = 0

    def where(x, y):
        return near[np.clip((np.asarray(y) / cell).round().astype(int), 0, near.shape[0] - 1), np.clip((np.asarray(x) / cell).round().astype(int), 0, near.shape[1] - 1)]
    L = np.array([l[:4] for l in D.lines], float).reshape(-1, 4)
    wl = where((L[:, 0] + L[:, 2]) / 2, (L[:, 1] + L[:, 3]) / 2) if len(L) else np.zeros(0, int)
    wl = np.where(frame, 0, wl)
    ends = np.stack([where(L[:, 0], L[:, 1]), where(L[:, 2], L[:, 3])]) if len(L) else np.zeros((2, 0), int)
    wl = np.where((ends[0] != ends[1]) & (np.hypot(L[:, 2] - L[:, 0], L[:, 3] - L[:, 1]) > .3 * reach(D.size)), 0, wl)      # borders between them
    wa = where([a[0] for a in D.arcs], [a[1] for a in D.arcs]) if D.arcs else []
    wf = [int(where(*np.mean(f["rings"][0], axis=0))) for f in D.fills]
    wt = [int(where(*t["at"])) for t in D.texts]
    wb = [int(where(*b["at"])) for b in D.blocks]
    wm = [int(where((m[0][0] + m[1][0]) / 2, (m[0][1] + m[1][1]) / 2)) for m in D.measured]
    ratio = shared_ratio(D)
    import north
    arrow = north.find(D)                                 # one north arrow for the whole sheet stands in the title block
    order = sorted(range(len(mains)), key=lambda i: reading(mains, i))
    out = []
    for n, i in enumerate(order):
        k = i + 1
        q = D.like(D.sheet + letter(n) if "#" in D.sheet else f"{D.sheet}#{letter(n)}", D.size, D.origin)
        q.lines = [l for l, v in zip(D.lines, wl.tolist()) if v == k]
        q.arcs = [a for a, v in zip(D.arcs, wa) if v == k]
        q.fills = [f for f, v in zip(D.fills, wf) if v == k]
        q.texts = [t for t, v in zip(D.texts, wt) if v == k]
        q.blocks = [b for b, v in zip(D.blocks, wb) if v == k]
        q.measured = [m for m, v in zip(D.measured, wm) if v == k]
        q.meta["part"] = letter(n)
        if ratio:
            q.meta["ratio_hint"] = ratio
        if arrow:
            q.meta["north_hint"] = arrow
        out.append(crop(q))
    return out


def reading(mains, i):
    """rows from top to bottom, in a row from left to right"""
    b = mains[i][1]
    hs = [m[1][3] - m[1][1] for m in mains]
    row = round(-(b[1] + b[3]) / 2 / (.6 * max(hs)))
    return row, b[0]


def letter(n):
    return chr(97 + n) if n < 26 else letter(n // 26 - 1) + letter(n % 26)


def shared_ratio(D):
    """"1:100" of the title block, when the whole sheet has one ratio only"""
    import scale
    r = {round(v, 3) for v, _ in scale.ratios(D.texts)}
    return r.pop() if len(r) == 1 else None


def bounds(D):
    x, y = [], []
    for l in D.lines:
        x += (l[0], l[2])
        y += (l[1], l[3])
    for a in D.arcs:
        x += (a[0] - a[2], a[0] + a[2])
        y += (a[1] - a[2], a[1] + a[2])
    for f in D.fills:
        r = np.asarray(f["rings"][0], float)
        x += (float(r[:, 0].min()), float(r[:, 0].max()))
        y += (float(r[:, 1].min()), float(r[:, 1].max()))
    for t in D.texts:
        x += (t["box"][0], t["box"][2])
        y += (t["box"][1], t["box"][3])
    return (min(x), min(y), max(x), max(y)) if x else (0, 0, *D.size)


def crop(D, margin=.01):
    """the drawing with its corner at (0, 0)"""
    x0, y0, x1, y1 = bounds(D)
    m = margin * max(x1 - x0, y1 - y0)
    size = (x1 - x0 + 2 * m, y1 - y0 + 2 * m)
    q = D.moved(m - x0, m - y0)
    q.size = size
    return q


def by_windows(D, windows):
    """layouts whose windows show different places of model space -> a drawing for each"""
    W = []
    for name, b, texts in windows:
        a = (b[2] - b[0]) * (b[3] - b[1])
        if any(_overlap(b, o[1]) > .5 * min(a, (o[1][2] - o[1][0]) * (o[1][3] - o[1][1])) for o in W):
            continue
        n = sum(1 for l in D.lines if b[0] <= (l[0] + l[2]) / 2 <= b[2] and b[1] <= (l[1] + l[3]) / 2 <= b[3])
        if n > .04 * len(D.lines):
            W.append((name, b, texts, n))
    if len(W) < 2 or sum(w[3] for w in W) < .6 * len(D.lines):
        return None
    W.sort(key=lambda w: (round(-w[1][3] / (w[1][3] - w[1][1])), w[1][0]))
    out = []
    for i, (name, b, texts, _) in enumerate(W):
        q = D.like(f"{D.sheet}#{letter(i)}", D.size, D.origin)
        inside = lambda x, y: b[0] <= x <= b[2] and b[1] <= y <= b[3]
        q.lines = [l for l in D.lines if inside((l[0] + l[2]) / 2, (l[1] + l[3]) / 2)]
        q.arcs = [a for a in D.arcs if inside(a[0], a[1])]
        q.fills = [f for f in D.fills if inside(*np.mean(f["rings"][0], axis=0))]
        q.texts = [t for t in D.texts if inside(*t["at"])]
        q.blocks = [k for k in D.blocks if inside(*k["at"])]
        q.measured = [m for m in D.measured if inside(*m[0])]
        q.meta["part"] = letter(i)
        q.meta["outline"] = " | ".join([name, *[t for t in texts if titles.floors(t) or titles.kind(t)][:4]])
        out.append(crop(q))
    return out


def _overlap(a, b):
    return max(0, min(a[2], b[2]) - max(a[0], b[0])) * max(0, min(a[3], b[3]) - max(a[1], b[1]))


__all__ = ["split", "crop", "bounds", "math"]


# ------------------------------------------------------------------------------------------------ frame and title block
def _long(D, least):
    """long lines along the sheet, put together from their pieces: [(place, from, to)] of the level and of the upright ones"""
    w, h = D.size
    S = [np.array([l[:4] for l in D.lines], float).reshape(-1, 4)]
    for f in D.fills:                                     # frames of scans are areas: their long edges
        for r in f["rings"]:
            q = np.asarray(r, float)
            e = np.hstack([q, np.roll(q, -1, 0)])
            S.append(e[np.abs(e[:, 2:] - e[:, :2]).max(1) > .004 * max(w, h)])
    S = np.vstack(S)
    out = []
    for a, b, size in ((0, 1, h), (1, 0, w)):             # along x, along y
        along, off = np.abs(S[:, a + 2] - S[:, a]), np.abs(S[:, b + 2] - S[:, b])
        k = (off < .012 * along) & (along > .004 * max(w, h))
        c = (S[k, b] + S[k, b + 2]) / 2
        lo, hi = np.minimum(S[k, a], S[k, a + 2]), np.maximum(S[k, a], S[k, a + 2])
        o, tol, rows = np.argsort(c, kind="stable"), .0012 * max(w, h), []
        i = 0
        c, lo, hi = c[o], lo[o], hi[o]
        while i < len(c):
            j = int(np.searchsorted(c, c[i] + tol, "right"))
            p = np.argsort(lo[i:j], kind="stable") + i
            x0, x1 = lo[p[0]], hi[p[0]]
            for q in p[1:].tolist():
                if lo[q] > x1 + .012 * max(w, h):
                    if x1 - x0 > least:
                        rows.append((float(c[i:j].mean()), float(x0), float(x1)))
                    x0, x1 = lo[q], hi[q]
                x1 = max(x1, hi[q])
            if x1 - x0 > least:
                rows.append((float(c[i:j].mean()), float(x0), float(x1)))
            i = j
        out.append(rows)
    return out


def aside(D):
    """the frame of the sheet and its title block -> {"frame": box, "title block": box} (what was found). Their lines, areas and
    texts get the layers "sheet border" and "title block", so nobody takes them for walls and rooms"""
    res = border(D)
    if res:
        _relabel(D, res, .004 * max(D.size))
    if max(D.size) > 0 and len(D.lines) + len(D.fills) >= 30:
        _marks(D)
    return {k: [round(float(v), 3) for v in b] for k, b in res.items()}


def border(D):
    """where the frame of the sheet and its title block are"""
    w, h = D.size
    big = max(w, h)
    if big <= 0 or len(D.lines) + len(D.fills) < 30:
        return {}
    H, V = _long(D, .12 * min(w, h))
    P = np.array([t["at"] for t in D.texts], float).reshape(-1, 2)
    word = np.array([len(re.sub(r"\W", "", t["s"])) > 2 for t in D.texts], bool)        # A, B, 1, 2 along the edge of the paper are its grid
    t = .012 * big

    def sides(rows, size, across, low):
        """lines near this edge that run along most of it, the innermost first; half of it is enough close to the edge"""
        q = [r for r in rows if (r[0] if low else size - r[0]) < .09 * size and r[2] - r[1] > (.7 if (r[0] if low else size - r[0]) > .03 * size else .4) * across]
        return sorted(q, key=lambda r: -r[0] if low else r[0])[:6]
    res = {}
    box = [0.0, 0.0, w, h]
    best = None
    left, right, under, over = sides(V, w, h, True), sides(V, w, h, False), sides(H, h, w, True), sides(H, h, w, False)
    for l, r in itertools.product(left, right):
        ends = [(None, min(l[1], r[1]), max(l[2], r[2]))]
        for b, o in itertools.product(under or ends, over or ends):
            if b[0] is None and o[0] is None:
                continue
            x0, x1 = l[0], r[0]
            y0, y1 = b[1] if b[0] is None else b[0], o[2] if o[0] is None else o[0]
            near = lambda u, v: abs(u - v) < 2.5 * t
            long = sum(near(q[1], c) + near(q[2], d) for q, c, d in ((l, y0, y1), (r, y0, y1), (b, x0, x1), (o, x0, x1)) if q[0] is not None)
            if long < (7 if b[0] is not None and o[0] is not None else 5):
                continue
            out = int((((P < (x0, y0)) | (P > (x1, y1))).any(1) & word).sum()) if len(P) else 0
            s = (x1 - x0) * (y1 - y0)
            if out <= max(2, .06 * len(P)) and s > .6 * w * h and (best is None or s < best[0]):       # a building has its dimensions outside
                best = s, [x0, y0, x1, y1]
    if best:
        box = res["frame"] = best[1]
    x0, y0, x1, y1 = box
    W, G = x1 - x0, y1 - y0
    swing = np.array([a[:2] for a in D.arcs if 60 < a[4] - a[3] < 110 and D.per_m and .5 < a[2] / D.per_m < 1.4], float).reshape(-1, 2)
    L = np.array([l[:4] for l in D.lines], float).reshape(-1, 4)
    mid = (L[:, :2] + L[:, 2:]) / 2
    inside = lambda Q, b: ((Q >= (b[0], b[1])) & (Q <= (b[2], b[3]))).all(1) if len(Q) else np.zeros(0, bool)
    cand = []
    if "frame" in res:                                    # a strip along one side, or a box in a corner
        for c, a, b in V:
            if a < y0 + 2 * t and b > y1 - 2 * t:
                cand += [(c, y0, x1, y1)] if x1 - c < .32 * W else [(x0, y0, c, y1)] if c - x0 < .32 * W else []
            for d, e, f in H:
                if abs(d - b) < 2 * t and a < y0 + 2 * t and d - y0 < .6 * G:           # its upper left or upper right corner
                    if abs(e - c) < 2 * t and f > x1 - 2 * t and x1 - c < .5 * W:
                        cand.append((c, y0, x1, d))
                    if abs(f - c) < 2 * t and e < x0 + 2 * t and c - x0 < .5 * W:
                        cand.append((x0, y0, c, d))
        for c, a, b in H:
            if a < x0 + 2 * t and b > x1 - 2 * t:
                cand += [(x0, y0, x1, c)] if c - y0 < .3 * G else [(x0, c, x1, y1)] if y1 - c < .2 * G else []
    best = None
    for b in cand:
        if min(b[2] - b[0], b[3] - b[1]) < .015 * big:
            continue
        n, k = int(inside(P, b).sum()), int(inside(mid, b).sum())
        if n >= 3 and inside(swing, b).sum() == 0 and k < .4 * len(L) and n < .75 * len(P):
            s = (b[2] - b[0]) * (b[3] - b[1])
            if best is None or s > best[0]:
                best = s, b
    if best:
        res["title block"] = list(best[1])
    return res


def _relabel(D, res, m):
    new = {}

    def style(i, name):
        if (i, name) not in new:
            s = D.styles[i]
            new[i, name] = D.style(name, s["width"], s["color"], s["fill"], s["dash"])
        return new[i, name]

    def place(x0, y0, x1, y1):
        b = res.get("frame")
        if b and (x1 < b[0] + m or x0 > b[2] - m or y1 < b[1] + m or y0 > b[3] - m
                  or x0 < b[0] + m and x1 > b[2] - m and y0 < b[1] + m and y1 > b[3] - m):
            return "sheet border"
        b = res.get("title block")
        return "title block" if b and x0 > b[0] - m and y0 > b[1] - m and x1 < b[2] + m and y1 < b[3] + m else None
    for i, l in enumerate(D.lines):
        n = place(min(l[0], l[2]), min(l[1], l[3]), max(l[0], l[2]), max(l[1], l[3]))
        if n:
            D.lines[i] = (*l[:4], style(l[4], n))
    for i, a in enumerate(D.arcs):
        n = place(a[0] - a[2], a[1] - a[2], a[0] + a[2], a[1] + a[2])
        if n:
            D.arcs[i] = (*a[:5], style(a[5], n))
    for f in D.fills:
        q = np.asarray(f["rings"][0], float)
        n = place(*q.min(0), *q.max(0))
        if n and not (n == "sheet border" and len(f["rings"]) == 1 and np.ptp(q, 0).min() > .5 * min(D.size)):          # not the paper itself
            f["style"] = style(f["style"], n)
    for t in D.texts:
        n = place(t["at"][0], t["at"][1], t["at"][0], t["at"][1])
        if n:
            t["layer"] = n
            t["style"] = style(t["style"], n) if t.get("style") is not None else D.style(n, 0, None, "#000000")


def _marks(D):
    """dark triangles that stand alone are section marks and arrow heads, no columns: they get the layer 'symbol'"""
    if not D.per_m:
        return
    box = [(*np.min(f["rings"][0], 0), *np.max(f["rings"][0], 0)) for f in D.fills]
    B = np.array(box, float).reshape(-1, 4)
    tri, m = [], .02 * D.per_m
    for i, f in enumerate(D.fills):
        s = D.styles[f["style"]]
        if len(f["rings"]) > 1 or f.get("hatch") or not s["fill"] or s["layer"] not in ("", "picture") or sum(int(s["fill"][k:k + 2], 16) for k in (1, 3, 5)) > 380:
            continue
        q = np.asarray(f["rings"][0], float)
        size = np.ptp(q, 0).max() / D.per_m
        if not .35 < size < 1.6:                          # arrow heads of stairs are smaller, the recogniser needs them
            continue
        p = shapely.Polygon(q).simplify(.03 * size * D.per_m)
        if len(p.exterior.coords) == 4 and .35 < p.area / max(1e-9, p.minimum_rotated_rectangle.area) < .65:
            b = B[i]
            near = (B[:, 0] < b[2] + m) & (B[:, 2] > b[0] - m) & (B[:, 1] < b[3] + m) & (B[:, 3] > b[1] - m)
            if not any(j != i and shapely.Polygon(D.fills[j]["rings"][0]).buffer(0).distance(p) < m for j in np.flatnonzero(near).tolist()):
                tri.append(f)
    for f in tri if len(tri) < 25 else ():
        s = D.styles[f["style"]]
        f["style"] = D.style("symbol", s["width"], s["color"], s["fill"], s["dash"])
