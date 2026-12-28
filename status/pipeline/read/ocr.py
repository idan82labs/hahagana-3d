"""Texts of pictures: rows of small separate shapes are cut out, put under each other on one white sheet and read in one go
by tesseract (if it is installed, with Hebrew and English). Without it the rows are still found, so letters do not become walls.

    R = rows(ink, w)          what may be text: shapes side by side, or above each other when a row runs up or down
    T = read(g, R)            the rows that make sense, as texts of drawing/1 in pixels (y down)"""
import difflib
import math
import os
import re
import shutil
import subprocess
from concurrent.futures import ThreadPoolExecutor

import cv2
import numpy as np
from scipy.spatial import cKDTree

import words

CAP = 34                                                  # height of capitals on the sheet that is read
DIGITS = ("-c", "tessedit_char_whitelist=0123456789.,+-±:/'\"")
LEXICON = set("""משרד משרדים חדר חדרי ישיבות מסדרון מבואה מבואת מעלית מעליות מדרגות שירותים שירותי נשים גברים נכים מטבחון מטבח מרפסת ממ"מ ממ"ד ממ"ק
תקשורת חשמל ארון פיר לובי קבלה כניסה ראשית קומה קומת קומות קרקע גג מרתף טיפוסית תכנית תוכנית חתך חזית קנ"מ מ"ר מ' צפון מחסן אשפה מיזוג גנרטור משאבות
חניה חנייה רחוב עלייה ירידה דרומית צפונית מזרחית מערבית העמדה פיתוח מבנה קיים גינה מדרכה אדן מפלס ניקיון מלתחות מקלחת סלון חנות בית קפה אופניים מוגנת
חדרון פרוזדור מרחב מוגן שינה הורים ילדים רחצה אמבטיה כביסה שרות טכני טכנית שטח נטו ברוטו מקרא הערות גליון בניין פרויקט תאריך
office offices corridor lobby lift elevator stairs stair staircase wc women men shelter room rooms meeting it electrical shaft duct kitchen kitchenette balcony
terrace roof plan plans floor ground typical section elevation scale level north storage store reception entrance entry hall bath bathroom bedroom living dining
closet utility garage parking up dn down exit core mech mechanical server print copy pantry lounge open space conference janitor toilet accessible protected main
retail shop cafe restaurant gym laundry hallway suite unit apartment sqm sq ft site first second third fourth fifth basement mezzanine street garden building
area net gross date drawn checked project title sheet no work workspace desk quiet phone focus training board manager secretary archive library""".split())


def available():
    """languages tesseract can read here, or None"""
    global _LANGS
    if _LANGS == 0:
        _LANGS = None
        exe = shutil.which("tesseract")
        if exe:
            try:
                r = subprocess.run([exe, "--list-langs"], capture_output=True, text=True, timeout=20)
                have = set((r.stdout + r.stderr).split())
                _LANGS = "+".join(v for v in ("heb", "eng") if v in have) or None
            except (OSError, subprocess.SubprocessError):
                pass
    return _LANGS


_LANGS = 0


# ------------------------------------------------------------------------------------------------ rows of shapes
class Row:
    __slots__ = ("ids", "box", "h", "rot", "turns", "sure", "found", "all", "size")

    def __init__(self, ids, box, h, rot, turns, sure):
        self.ids, self.box, self.h = ids, box, h          # numbers of the shapes, x0 y0 x1 y1, height of the letters
        self.rot, self.turns = rot, turns                 # slope of the row (degrees, y down), quarter turns worth trying
        self.sure = sure                                  # looks so much like writing that it is no part of the drawing
        self.found = {}                                   # turn -> (string, confidence, worth)
        self.all = False                                  # all ink of the box is read, not only these shapes
        self.size = None                                  # length and height of a row on a slope


class Rows:
    def __init__(self, rows_, lab, st):
        self.rows, self.lab, self.st = rows_, lab, st

    def mask(self, rows_):
        k = np.zeros(len(self.st), bool)
        for r in rows_:
            k[r.ids] = True
        return k[self.lab]


def rows(ink, w, most=None):
    """groups of shapes that stand in a row like letters"""
    n, lab, st, _ = cv2.connectedComponentsWithStats(ink.astype(np.uint8), connectivity=8)
    x, y, W, H, area = (st[:, i].astype(float) for i in range(5))
    size = max(ink.shape)
    most = most or .03 * size
    big = np.maximum(W, H)
    ok = (big <= most) & (area < .9 * W * H + 30)
    ok[0] = False
    letter = np.nonzero(ok & (big >= max(4 * w, .0022 * size)) & (area >= 2.5 * w * w))[0]
    if len(letter) < 1:
        return Rows([], lab, st)
    cx, cy = x + W / 2, y + H / 2
    P = np.stack([cx[letter], cy[letter]], 1)
    k = min(10, len(letter))
    j = cKDTree(P).query(P, k=k)[1].reshape(len(letter), -1)
    a = np.repeat(np.arange(len(letter)), k)
    b = j.ravel()
    ok = (a != b) & (b < len(letter))
    a, b = a[ok], b[ok]
    p, q = letter[a], letter[b]
    gaps = np.full((2, len(letter)), 1e9)
    links = []
    for up in (0, 1):                                     # 0: letters side by side, 1: above each other
        A, B, a0, b0 = (W, H, x, y) if not up else (H, W, y, x)
        hi, lo = np.maximum(B[p], B[q]), np.minimum(B[p], B[q])
        over = np.minimum(b0[p] + B[p], b0[q] + B[q]) - np.maximum(b0[p], b0[q])
        gap = np.maximum(a0[p], a0[q]) - np.minimum(a0[p] + A[p], a0[q] + A[q])
        good = (hi < 2.4 * lo + 2) & (over > .55 * lo) & (gap > -.3 * hi) & (gap < .75 * hi) & (np.maximum(A[p], A[q]) < 2.4 * hi)
        links.append((a[good], b[good]))
        np.minimum.at(gaps[up], a[good], gap[good])
    way = (gaps[1] < gaps[0]).astype(float)
    for _ in range(2):                                    # neighbours vote for the direction
        s, m = way.copy(), np.ones(len(letter))
        for la, lb in links:
            np.add.at(s, la, way[lb])
            np.add.at(m, la, 1)
        way = np.where(m > 2, np.round(s / m), way)
    up_ = list(range(len(letter)))

    def find(i):
        while up_[i] != i:
            up_[i] = up_[up_[i]]
            i = up_[i]
        return i
    for up, (la, lb) in enumerate(links):
        same = (way[la] == up) & (way[lb] == up)
        for i, m in zip(la[same].tolist(), lb[same].tolist()):
            i, m = find(i), find(m)
            if i != m:
                up_[max(i, m)] = min(i, m)
    G = {}
    for i in range(len(letter)):
        G.setdefault(find(i), []).append(i)
    G = [[letter[g], bool(np.mean(way[g]) > .5) and len(g) > 1] for g in G.values()]
    rest = np.setdiff1d(np.nonzero((big <= most) & (area > max(1, .12 * w * w)))[0], [0])
    slim_ = rest[(big[rest] < .9 * np.median(big[letter])) & (area[rest] > .3 * w * w)]
    G = _words(G, x, y, W, H, slim_)
    G, slopes = _slopes(G, lab, st, w)
    tree = cKDTree(np.stack([cx[rest], cy[rest]], 1))
    out = []
    for ids, up in G:
        B, T = (W, H) if up else (H, W)
        h = float(np.quantile(B[ids], .75))
        box = [x[ids].min(), y[ids].min(), (x + W)[ids].max(), (y + H)[ids].max()]
        # whatever lies inside the row belongs to it: dots, commas, quotes, broken letters
        c = ((box[0] + box[2]) / 2, (box[1] + box[3]) / 2)
        near = rest[tree.query_ball_point(c, math.hypot(box[2] - box[0], box[3] - box[1]) / 2 + .5 * h)]
        ex, ey = (.12 * h, .4 * h) if up else (.4 * h, .12 * h)
        inside = (x[near] >= box[0] - ex) & ((x + W)[near] <= box[2] + ex) & (y[near] >= box[1] - ey) & ((y + H)[near] <= box[3] + ey)
        # legs that hang below the line (the second part of a kof), commas; an underline is much wider
        ex, ey = (.36 * h, 0) if up else (0, .36 * h)
        inside |= (x[near] >= box[0] - ex) & ((x + W)[near] <= box[2] + ex) & (y[near] >= box[1] - ey) & ((y + H)[near] <= box[3] + ey) & (big[near] < .9 * h) & (T[near] < .5 * h)
        first = len(ids)
        more = np.setdiff1d(near[inside], ids)
        if first > 1:                                     # marks behind the last sign, one after the other: 40'-0"
            more = np.concatenate([more, _marks(ids, near[~inside & (big[near] < .62 * h) & (big[near] > .16 * h)], up, h, x, y, W, H)])
        ids = np.concatenate([ids, np.setdiff1d(more, ids)])
        box = [x[ids].min(), y[ids].min(), (x + W)[ids].max(), (y + H)[ids].max()]
        bw, bh = box[2] - box[0], box[3] - box[1]
        rot = 0.0
        if first >= 3 and max(bw, bh) > 2.2 * min(bw, bh):     # letters stand on a slope?
            u, v = (cy[ids[:first]], cx[ids[:first]]) if up else (cx[ids[:first]], cy[ids[:first]])
            weight = area[ids[:first]]
            u, v = u - np.average(u, weights=weight), v - np.average(v, weights=weight)
            f = float((weight * u * v).sum() / max((weight * u * u).sum(), 1e-9))
            if abs(f) > .045:
                rot = math.degrees(math.atan(f)) * (-1 if up else 1)
                h *= math.cos(math.radians(rot))
        turns = [1, 3] if up else [0]
        if first == 1:
            turns = [0] if bh > 1.15 * bw else [0, 1, 3]
        elif first == 2 and max(bw, bh) < 1.5 * min(bw, bh):
            turns = [0, 1, 3]
        even = np.median(np.abs(B[ids[:first]] - np.median(B[ids[:first]]))) < .16 * h + 1
        slim = np.median(T[ids[:first]]) < 1.05 * h
        out.append(Row(ids, tuple(int(v) for v in box), h, rot, turns, bool(first >= 3 and even and slim)))
    return Rows(out + slopes, lab, st)


def _marks(ids, near, up, h, x, y, W, H):
    """signs of feet and inches, dots and dashes that follow a row on its line"""
    a0, a1, b0, b1 = (y, y + H, x, x + W) if up else (x, x + W, y, y + H)
    lo, hi, c0, c1 = a0[ids].min(), a1[ids].max(), b0[ids].min(), b1[ids].max()
    near, out = [i for i in near.tolist() if b0[i] > c0 - .5 * h and b1[i] < c1 + (.5 if up else .3) * h], []
    for _ in range(4):
        q = [i for i in near if -.1 * h < a0[i] - hi < .42 * h or -.1 * h < lo - a1[i] < .42 * h]
        if not q:
            break
        out += q
        near = [i for i in near if i not in q]
        lo, hi = min(lo, a0[q].min()), max(hi, a1[q].max())
    return np.array(out, int)


def _slopes(G, lab, st, w):
    """letters that stand alone, but one behind the other on a slope -> the groups without them, their rows"""
    one = [i for i, g in enumerate(G) if len(g[0]) == 1]
    ids = np.array([G[i][0][0] for i in one], int)
    if len(ids) < 3:
        return G, []
    x, y, W, H = (st[ids, i].astype(float) for i in range(4))
    P, s = np.stack([x + W / 2, y + H / 2], 1), np.maximum(W, H)
    up_ = list(range(len(ids)))

    def find(i):
        while up_[i] != i:
            i = up_[i]
        return i
    for i, js in enumerate(cKDTree(P).query_ball_point(P, 1.7 * s)):
        for j in js:
            if j != i and max(s[i], s[j]) < 1.6 * min(s[i], s[j]) and np.hypot(*(P[i] - P[j])) > .45 * min(s[i], s[j]):
                up_[max(find(i), find(j))] = min(find(i), find(j))
    C = {}
    for i in range(len(ids)):
        C.setdefault(find(i), []).append(i)
    rows_, gone = [], set()
    for c in C.values():
        if not 3 <= len(c) <= 60:
            continue
        q = P[c] - P[c].mean(0)
        u = np.linalg.svd(q, full_matrices=False)[2][0]
        u = u if u[0] > 0 else -u
        a, off = q @ u, q @ (-u[1], u[0])
        h = float(np.median(s[c]))
        gap = np.diff(np.sort(a))
        deg = math.degrees(math.atan2(u[1], u[0]))
        if np.abs(off).max() > .3 * h or min(abs(deg), 90 - abs(deg)) < 9 or gap.max() > 2.4 * np.median(gap) or gap.min() < .35 * np.median(gap):
            continue
        lo, hi, t0, t1 = [], [], [], []
        for i in c:                                       # how far each letter reaches along the row and across it
            k = ids[i]
            x0, y0, w_, h_ = st[k, :4]
            v, r = np.nonzero(lab[y0:y0 + h_, x0:x0 + w_] == k)
            m, n = (r + x0) * u[0] + (v + y0) * u[1], -(r + x0) * u[1] + (v + y0) * u[0]
            lo.append(m.min()); hi.append(m.max()); t0.append(n.min()); t1.append(n.max())
        tall = np.array(t1) - t0 + 1
        if np.quantile(tall, .75) < 4 * w or np.median(np.abs(tall - np.median(tall))) > .16 * np.median(tall) + 1:
            continue
        k = ids[c]
        box = (st[k, 0].min(), st[k, 1].min(), (st[k, 0] + st[k, 2]).max(), (st[k, 1] + st[k, 3]).max())
        r = Row(k, tuple(int(v) for v in box), float(np.quantile(tall, .75)), deg, [0, 2], False)
        r.size = (float(max(hi) - min(lo)), float(max(t1) - min(t0)))
        rows_.append(r)
        gone |= {one[i] for i in c}
    return [g for i, g in enumerate(G) if i not in gone], rows_


def _words(G, x, y, W, H, small):
    """groups that follow each other on one line, a word space apart, become one row; between feet and inches stand small marks"""
    for up in (0, 1):
        a0, a1, b0, b1 = (x, x + W, y, y + H) if not up else (y, y + H, x, x + W)
        dots = None
        while True:
            K = [i for i, g in enumerate(G) if g[1] == bool(up) or len(g[0]) == 1]
            if len(K) < 2:
                break
            B = np.array([(a0[g].min(), a1[g].max(), b0[g].min(), b1[g].max(), np.median((b1 - b0)[g]), len(g)) for g in (G[i][0] for i in K)])
            c = (B[:, 2] + B[:, 3]) / 2
            t = cKDTree(np.stack([B[:, 0], c], 1))
            near = t.query_ball_point(np.stack([B[:, 1], c], 1), np.maximum(3.2 * B[:, 4], 4))
            if dots is None:
                dots = cKDTree(np.stack([(a0 + a1)[small] / 2, (b0 + b1)[small] / 2], 1)) if len(small) else False
            up_ = list(range(len(K)))

            def find(i):
                while up_[i] != i:
                    i = up_[i]
                return i
            n = 0
            for i, js in enumerate(near):
                for j in js:
                    h, l = max(B[i, 4], B[j, 4]), min(B[i, 4], B[j, 4])
                    gap = B[j, 0] - B[i, 1]
                    if i == j or not -.2 * h < gap < 3.2 * h or abs(c[i] - c[j]) > .34 * h or l < .5 * h:
                        continue
                    if gap >= .5 * h and dots and (gap >= 1.05 * h or B[i, 5] + B[j, 5] <= 2):
                        m = small[dots.query_ball_point(((B[i, 1] + B[j, 0]) / 2, c[i]), .5 * gap + .3 * h)]
                        m = m[((a0 + a1)[m] / 2 > B[i, 1]) & ((a0 + a1)[m] / 2 < B[j, 0]) & (b0[m] > min(B[i, 2], B[j, 2]) - .5 * h) & (b1[m] < max(B[i, 3], B[j, 3]) + (.5 if up else .3) * h)
                              & (np.maximum(W, H)[m] < .8 * h) & (np.maximum(W, H)[m] > .16 * h)]
                        e = np.array(sorted([(B[i, 0], B[i, 1]), *zip(a0[m], a1[m]), (B[j, 0], B[j, 1])]))
                        near_ = len(m) and (e[1:, 0] - np.maximum.accumulate(e[:, 1])[:-1]).max() < .85 * h and B[i, 5] + B[j, 5] + len(m) > 2
                    else:
                        near_ = gap < 1.05 * h and B[i, 5] + B[j, 5] > 2
                    if near_:
                        p, q = find(i), find(j)
                        if p != q:
                            up_[max(p, q)] = min(p, q)
                            n += 1
            if not n:
                break
            new = {}
            for i in range(len(K)):
                new.setdefault(find(i), []).append(K[i])
            gone = {i for v in new.values() if len(v) > 1 for i in v}
            G = [g for i, g in enumerate(G) if i not in gone] + [[np.concatenate([G[i][0] for i in v]), bool(up)] for v in new.values() if len(v) > 1]
    return G


# ------------------------------------------------------------------------------------------------ reading
def read(g, sets, circles=(), rest=None, lang=None):
    """[Rows] -> [(Rows, Row, text)] of what makes sense. `circles`: (x, y, r): one letter in a circle is a grid line.
    `rest`: ink without long lines and solid areas; there the rows look for letters that a line cut off"""
    lang = available() if lang is None else lang
    todo = [(S, r) for S in sets for r in S.rows if r.box[2] - r.box[0] < 5000]
    if not lang or not todo:
        return []
    crops, font = {}, [1.0]

    def cut(i, t):
        if (i, t) not in crops:
            crops[i, t] = _crop(g, todo[i][0].lab, todo[i][1], t)
        return crops[i, t]

    def run(jobs, lang, extra=()):
        jobs = sorted(jobs, key=lambda k: (cut(*k).shape[1], k))
        packs = [jobs[i:i + 60] for i in range(0, len(jobs), 60)]
        out = {}
        with ThreadPoolExecutor(3) as ex:
            for p, got in zip(packs, ex.map(lambda p: _pack([cut(*k) for k in p], lang, extra), packs)):
                out.update({p[i]: v for i, v in got.items()})
        return out

    def note(i, t, s, c):
        r = todo[i][1]
        v = worth(s, c, (cut(i, t).shape[1] - 2 * PAD) / CAP, font[0])
        if t not in r.found or v > r.found[t][2]:
            r.found[t] = (s, c, v)
    best = lambda r: max((v[2] for v in r.found.values()), default=0)
    second = "eng" in lang and lang != "eng"              # numbers are read more reliably without Hebrew

    def flat_rows(jobs):
        first = run(jobs, lang)
        for (i, t), v in first.items():
            note(i, t, *_line(v))
        if second:
            part = [(i, t) for i, t in jobs if best(todo[i][1]) < .8 or re.search(r"\d", todo[i][1].found[t][0])]
            for (i, t), v in run(part, "eng").items():
                note(i, t, *_line(v))
                if (i, t) in first:
                    s, c = _line(_mixed(first[i, t], v))
                    old = todo[i][1].found[t]
                    if len(re.findall(r"\d", s)) > len(re.findall(r"\d", old[0])) and re.sub(r"[\d.,\s]", "", s) == re.sub(r"[\d.,\s]", "", old[0]) and old[2] < 1.3:
                        todo[i][1].found[t] = (old[0], old[1], old[2] - .1)      # digits get lost beside Hebrew letters, none are made up
                    note(i, t, s, c)
    ring = lambda r: any(math.hypot((r.box[0] + r.box[2]) / 2 - x, (r.box[1] + r.box[3]) / 2 - y) < .35 * q and .75 * r.h < q < 2.6 * r.h for x, y, q in circles)
    # ---- first what looks like writing for certain: it tells how high letters are here
    sure = [i for i, (S, r) in enumerate(todo) if S is sets[0] and r.turns == [0] and (r.sure or len(r.ids) > 5 and r.h < 90)]
    flat_rows([(i, 0) for i in sure])
    usual = [_breadth(s) * CAP / max(1, cut(i, 0).shape[1] - 2 * PAD) for i in sure for s, c, v in todo[i][1].found.values() if c > .9 and len(s) >= 4]
    if len(usual) >= 5:                                   # how wide the letters of this drawing are; now a row with letters left out is noticed
        font[0] = float(np.median(usual))
        for i in sure:
            todo[i][1].found = {t: (s, c, worth(s, c, (cut(i, t).shape[1] - 2 * PAD) / CAP, font[0])) for t, (s, c, _) in todo[i][1].found.items()}
    tall = np.array([todo[i][1].h for i in sure if best(todo[i][1]) > .9 and todo[i][1].sure])
    said = [max(todo[i][1].found.values(), key=lambda f: f[2]) for i in sure if todo[i][1].found]
    if lang != "eng" and "eng" in lang and not any(v > .8 and len(words.RTL.findall(s)) > 1 for s, _, v in said) and sum(v > .85 and re.search("[A-Za-z]{3}", s) is not None for s, _, v in said) >= 10:
        lang, second = "eng", False                       # nothing Hebrew on this sheet: letters of furniture shall not become any
        for i in sure:
            todo[i][1].found = {t: f for t, f in todo[i][1].found.items() if not words.RTL.search(f[0])}
    # ---- then the doubtful ones of that height; furniture has all heights
    fits = lambda r: ring(r) or r.sure and len(r.ids) > 3 or len(tall) and (np.abs(tall / r.h - 1) < .17).sum() >= max(1, .02 * len(tall)) or not len(tall) and r.sure
    done = set(sure)
    flat = [(i, 0) for i, (_, r) in enumerate(todo) if i not in done and r.turns == [0] and fits(r)]
    flat_rows(flat)
    flat += [(i, 0) for i in sure]
    other = [(i, t) for i, (_, r) in enumerate(todo) if r.turns != [0] and fits(r) for t in r.turns]
    for (i, t), v in run(other, "eng" if "eng" in lang else lang, DIGITS).items():        # rows up and down are mostly dimensions
        note(i, t, *_line(v, ""))
    again = [(i, t) for i, t in other if best(todo[i][1]) < .92 and len(todo[i][1].ids) > 1]
    for (i, t), v in run(again, lang).items():
        note(i, t, *_line(v))
    if second:
        part = [(i, t) for i, t in flat if .2 < best(todo[i][1]) < .97 and cut(i, t).shape[1] < 7 * CAP and not words.RTL.search(todo[i][1].found.get(t, ("",))[0])]
        for (i, t), v in run(part, "eng", DIGITS).items():
            note(i, t, *_line(v, ""))
    doubt = sorted(((i, 0) for i, _ in flat if todo[i][1].sure and len(todo[i][1].ids) > 3 and best(todo[i][1]) < .8), key=lambda k: (cut(*k).shape[1], k))
    if doubt:                                             # once more in another size: letters with scraps of furniture on them
        small = [cv2.resize(cut(*k), None, fx=.74, fy=.74, interpolation=cv2.INTER_AREA) for k in doubt]
        for k, v in _pack(small, lang, ()).items():
            note(*doubt[k], *_line(v))
    _agree(todo)
    _double(sets, todo)
    if rest is not None:
        n = len(todo)
        old = {}
        for i in range(n):
            q = _longer(todo[i][1], rest, sets[-1].st)
            if q is not None:
                old[len(todo)] = todo[i][1]
                todo.append((sets[-1], q))
        up = [k for k in old if todo[k][1].turns != [0]]
        flat_rows([(k, 0) for k in old if k not in up])
        for (i, t), v in run([(k, t) for k in up for t in todo[k][1].turns], "eng" if "eng" in lang else lang, DIGITS).items():
            note(i, t, *_line(v, ""))
        for k, r in old.items():
            _exchange(todo[k][1], r)
    # ---- what is left out: furniture that looks like a letter, noise
    top = lambda r: max(r.found.values(), key=lambda f: f[2]) if r.found else ("", 0, 0)
    good = np.array([r.h for _, r in todo if r.sure and top(r)[2] > .95])
    out = []
    for S, r in todo:
        if not r.found or "gone" in r.found:
            continue
        t = max(r.found, key=lambda k: (r.found[k][2], -k))
        s, c, v = r.found[t]
        n = len(re.sub(r"\W", "", s))
        near = int((np.abs(good / r.h - 1) < .12).sum())
        rung = ring(r)
        need = .5 if rung and n <= 2 else .97 if n == 1 else .88 if n == 2 else .7
        if s == "N" and t == 0 and any(math.hypot((r.box[0] + r.box[2]) / 2 - x, (r.box[1] + r.box[3]) / 2 - y) < q + 2.5 * r.h and q > .7 * r.h for x, y, q in circles):
            need = .75                                    # a north arrow
        elif s == "N" and t == 0 and len(r.ids) < 12:
            need = .9
        if n == 1 and not rung and not (s == "N" or re.search(r"\d", s) and _in_line(r, todo) >= 2):
            continue                                      # one stroke of a chair looks like a 1: only a digit in line with other numbers counts
        if near < max(1, .03 * len(good)) and not rung and s != "N":      # nothing else is written in this size
            need = 1.03 if n < 5 or t else max(need, .86)
        if _known(_spell(s)) and not r.size:
            need = min(need, .4)
        parts = int((S.st[r.ids, 2:4].max(1) > .2 * r.h).sum())
        if n == 0 or v < need or parts > 3 * len(s) + 4 or len(s) > 2.2 * len(r.ids) + 6 and not r.all:
            continue
        if r.rot and not r.size and n < 5 and v < 1:      # hatches and treads: nothing that short stands a little aslant
            continue
        rot = (90 * t - r.rot) % 360
        out.append((S, r, {"s": _spell(s), "box": r.box, "h": float(r.h), "rot": 0.0 if rot < .01 or rot > 359.99 else rot, "conf": round(min(1.0, c), 2)}))
    return _phrases(out, g, font[0])


def _phrases(out, g, font):
    """words of one line that stand further apart than usual (letters set wide, titles) become one text; the rows of the
    others stay in the list with None"""
    word = lambda t: len(re.findall(r"[A-Za-z\u05d0-\u05ea]", t["s"])) > 1 and t["conf"] > .8
    V = [i for i, (_, r, t) in enumerate(out) if word(t) and not r.size and min(t["rot"] % 90, 90 - t["rot"] % 90) < 2]
    F = {}
    for i in V:
        x0, y0, x1, y1 = out[i][2]["box"]
        up = round(out[i][2]["rot"] / 90) % 4
        a, b = {0: ((x0, x1), (y0, y1)), 1: ((-y1, -y0), (x0, x1)), 2: ((-x1, -x0), (-y1, -y0)), 3: ((y0, y1), (-x1, -x0))}[up]
        F.setdefault(up, []).append([a[0], a[1], (b[0] + b[1]) / 2, [i]])
    for up, rows_ in F.items():
        rows_.sort(key=lambda q: q[0])
        k = 0
        while k < len(rows_):
            p = rows_[k]
            h = np.mean([out[i][2]["h"] for i in p[3]])
            best = None
            for q in rows_[k + 1:]:
                if q[0] > p[1] + 4 * h:
                    break
                hq = np.mean([out[i][2]["h"] for i in q[3]])
                wide = max((v[1] - v[0]) / h - _breadth(" ".join(out[i][2]["s"] for i in v[3])) * font for v in (p, q)) / max(1, min(len(out[p[3][0]][2]["s"]), len(out[q[3][0]][2]["s"])) - 1)
                if abs(hq / h - 1) < .14 and abs(q[2] - p[2]) < .22 * h and -.2 * h < q[0] - p[1] < (1.9 + min(1.5, 2 * max(0, wide))) * h:
                    best = q
                    break
            if best:                                      # no wall or frame between them
                box = lambda v: (min(out[i][2]["box"][0] for i in v[3]), min(out[i][2]["box"][1] for i in v[3]), max(out[i][2]["box"][2] for i in v[3]), max(out[i][2]["box"][3] for i in v[3]))
                A, B = box(p), box(best)
                if up % 2 == 0:
                    z = g[max(A[1], B[1]):min(A[3], B[3]), min(A[2], B[2]):max(A[0], B[0])]
                else:
                    z = g[min(A[3], B[3]):max(A[1], B[1]), max(A[0], B[0]):min(A[2], B[2])].T
                if z.size and ((z < .5).mean(0) > .7).any():
                    best = None
            if best:
                p[1], p[3] = max(p[1], best[1]), p[3] + best[3]
                rows_.remove(best)
            else:
                k += 1
        for a, b, _, ids in rows_:
            if len(ids) < 2:
                continue
            T = [out[i][2] for i in ids]
            if any(words.RTL.search(t["s"]) for t in T):
                T = T[::-1]
            t = {**T[0], "s": " ".join(t["s"] for t in T), "h": float(np.mean([t["h"] for t in T])), "conf": min(t["conf"] for t in T),
                 "box": tuple(f(t["box"][k] for t in T) for k, f in enumerate((min, min, max, max)))}
            for n, i in enumerate(ids):
                out[i] = (*out[i][:2], None if n else t)
    return out


def direction(g, R, turns):
    """which of two quarter turns makes the rows R readable (None: neither)"""
    lang = available()
    v = []
    for t in turns:
        crops = [_crop(g, R.lab, r, t) for r in R.rows]
        got = _pack(crops, lang, ())
        v.append(sum(worth(*_line(q), (crops[i].shape[1] - 2 * PAD) / CAP) * len(R.rows[i].ids) for i, q in got.items()))
    n = sum(len(r.ids) for r in R.rows)
    if max(v) < .45 * n:                                  # furniture that looks like letters
        return turns[0] if turns[0] == 0 else None
    return turns[1] if v[1] > 1.15 * v[0] else turns[0]


def _longer(r, rest, st):
    """the same row with whatever stands before and after it on its line: letters that touch something are missing in it"""
    if not r.found or "gone" in r.found or r.rot:
        return None
    t = max(r.found, key=lambda k: (r.found[k][2], -k))
    s, c, v = r.found[t]
    if v < .55 or len(re.sub(r"\W", "", s)) < 2:
        return None
    up, h, b = t % 2 == 1, r.h, r.box
    a0, a1, c0, c1 = (b[1], b[3], b[0], b[2]) if up else (b[0], b[2], b[1], b[3])
    size = rest.shape[0] if up else rest.shape[1]
    lo, hi = max(0, int(c0 - .08 * h)), int(c1 + .08 * h) + 1
    far0, far1 = max(0, int(a0 - 12 * h)), min(size, int(a1 + 12 * h))
    band = rest[far0:far1, lo:hi].any(1) if up else rest[lo:hi, far0:far1].any(0)

    def walk(i, step):
        gap, last = 0, i
        while 0 <= i < len(band) and gap < .62 * h:
            if band[i]:
                last, gap = i, 0
            else:
                gap += 1
            i += step
        return last
    p, q = far0 + walk(a0 - far0, -1), far0 + walk(a1 - 1 - far0, 1) + 1
    if (a0 - p) + (q - a1) < .3 * h:
        return None
    box = (lo, p, hi, q) if up else (p, lo, q, hi)
    m = .15 * h
    x, y, W, H = (st[:, i] for i in range(4))
    ids = np.nonzero((x >= box[0] - m) & (y >= box[1] - m) & (x + W <= box[2] + m) & (y + H <= box[3] + m))[0]
    n = Row(ids, tuple(int(k) for k in box), r.h, 0.0, [t] if up else [0], False)
    n.all = True
    return n


def _exchange(new, old):
    """the longer row counts if it is at least as good and says what the shorter one says"""
    top = lambda r: max(r.found.values(), key=lambda f: f[2]) if r.found else ("", 0, 0)
    a, b = top(new), top(old)
    bare = lambda s: re.sub(r"[^\w]", "", s)
    s = _spell(re.sub(r"(^|\s)[|/\\\-_=—(){}\[\] ]+(?=\s|$)", " ", a[0]).strip("|/\\-_ "))
    x, y = bare(s), bare(b[0])
    same = sum(m.size for m in difflib.SequenceMatcher(None, x, y).get_matching_blocks())
    known = lambda s: sum(q.lower() in LEXICON for q in s.split())
    if len(x) > len(y) and same >= .6 * len(y) and (a[2] > max(.6, b[2] - .12) or a[2] > .5 and known(s) > known(b[0])):
        new.found = {k: (s, *f[1:]) if f is a else f for k, f in new.found.items()}
        old.found = {"gone": ("", 0, 0)}
    else:
        new.found = {"gone": ("", 0, 0)}


def _known(s):
    """nothing but usual words of plans, at least one of four letters or more, and numbers"""
    W = re.findall(r"[^\W\d_][^\W\d_\"']*", s)
    return bool(W) and all(q.lower() in LEXICON for q in W) and max(map(len, W)) >= 4


def _double(sets, todo):
    """the same writing found twice, before and after lines were taken away: the one that says more stays"""
    top = lambda r: max(r.found.values(), key=lambda f: f[2]) if r.found else ("", 0, 0)
    for n in range(1, len(sets)):
        A = [r for S, r in todo if any(S is q for q in sets[:n]) and "gone" not in r.found]
        B = [r for S, r in todo if S is sets[n]]
        if not A or not B:
            continue
        X = np.array([r.box for r in A], float)
        own = (X[:, 2] - X[:, 0]) * (X[:, 3] - X[:, 1])
        for b in B:
            x0, y0, x1, y1 = b.box
            w, h = np.minimum(X[:, 2], x1) - np.maximum(X[:, 0], x0), np.minimum(X[:, 3], y1) - np.maximum(X[:, 1], y0)
            k = np.nonzero((w > 0) & (h > 0) & (w * h > .5 * np.minimum(own, (x1 - x0) * (y1 - y0))))[0].tolist()
            k = [i for i in k if A[i].found and "gone" not in A[i].found]
            if not k:
                continue
            s, c, v = top(b)
            a = max((top(A[i]) for i in k), key=lambda f: f[2])
            say = sum(len(re.sub(r"\W", "", top(A[i])[0])) for i in k if top(A[i])[2] > .6)
            both = re.sub(r"\W", "", s)
            if len(both) > say and (v > min(.85, a[2] - .12) or v > .4 and _known(s) and (len(both) > say + 2 or re.sub(r"\W", "", a[0]) in both)):
                for i in k:
                    A[i].found = {"gone": ("", 0, 0)}
            else:
                b.found = {"gone": ("", 0, 0)}


def _in_line(r, todo):
    """how many numbers of the same size stand on the same line as r"""
    y, x, h = (r.box[1] + r.box[3]) / 2, (r.box[0] + r.box[2]) / 2, r.h
    n = 0
    for _, q in todo:
        if q is not r and abs(q.h / h - 1) < .15 and 0 in q.found and abs((q.box[1] + q.box[3]) / 2 - y) < .25 * h and abs((q.box[0] + q.box[2]) / 2 - x) < 25 * h:
            n += q.found[0][2] > .9 and re.fullmatch(r"\d+([.,]\d+)?", q.found[0][0]) is not None
    return n


def _agree(todo):
    """a number that can be read both ways (06 and 90, 081 and 180) goes with the rows beside it"""
    V = [(i, r) for i, (_, r) in enumerate(todo) if 1 in r.found and 3 in r.found]
    if len(V) < 2:
        return
    P = np.array([((r.box[0] + r.box[2]) / 2, (r.box[1] + r.box[3]) / 2) for _, r in V])
    d = np.array([r.found[1][2] - r.found[3][2] for _, r in V])
    h = float(np.median([r.h for _, r in V]))
    for k, js in enumerate(cKDTree(P * (1, .25)).query_ball_point(P * (1, .25), 3 * h)):      # a chain of dimensions stands in one column
        if abs(d[k]) < .2:
            m = float(np.clip(d[js], -.4, .4).sum() - np.clip(d[k], -.4, .4))
            if abs(m) > .3:
                r = V[k][1]
                t = 1 if m > 0 else 3
                s, c, v = r.found[t]
                r.found[t] = (s, c, max(f[2] for f in r.found.values()) + .01)


_NUMBER = re.compile(r"(?:[+\-±]?\d{1,4}(?:[.,]\d{1,3})?|\d{1,4}[/x]\d{1,4}|1:\d{2,4}|\d{1,3}(?:[.,]\d{1,2})?\s*(?:מ\"ר|m²|sqm|cm|mm|m\b|מ'))")


_FEET = re.compile(r"\d{1,3}'-\d{1,2}(?: \d/\d{1,2})?\"")


def _feet(s):
    """feet and inches however the marks came out: 40'-0', '0-'32 (read from the right), 23 - 6" """
    t = re.sub(r"^[|lI!]\s*(?=\d)", "1", s.strip().replace("’", "'"))
    if not re.search(r"['\"]", t) or re.search(r"[^\d\s'\"\-–—~=*/.]", t):
        return s
    W = []
    for q in t.split():
        if re.match(r"['\"\-]", q) and re.search(r"\d$", q) and re.search(r"['\"]", q):
            q = "".join(p if p[0].isdigit() else p[::-1] for p in reversed(re.findall(r"\d+|\D+", q)))
        W.append(q)
    m = re.fullmatch(r"(\d{1,3})\s*['\"]{0,2}\s*[-–—~=]+\s*(\d{1,2})(?:\s+(\d)\s*/\s*(\d{1,2}))?\s*['\"*.]{0,3}", " ".join(W)) or \
        re.fullmatch(r"(\d{1,3})['\"]{1,2}[-–—~=.]*(\d{1,2})()()['\"*.]{0,3}", "".join(W))
    if not m or int(m.group(2)) > 11 or m.group(4) and int(m.group(3)) >= int(m.group(4)):
        return s
    return f"{m.group(1)}'-{m.group(2)}" + (f" {m.group(3)}/{m.group(4)}" if m.group(4) else "") + '"'


def _breadth(s):
    """about how wide a string is, in heights of its capitals"""
    n = 0.0
    for q in s:
        n += .39 if q in " .,:;'|/\\-()Iil1!" and q != "1" else .5 if q == '"' else 1.15 if q in "WM" else .92 if q.isupper() else .72 if q.islower() else .45 if q in "יון" else .78
    return n


def worth(s, c, width, font=1.0):
    """confidence, better for what plans usually say, worse for scribbles. `width`: of the row, in heights of its letters;
    `font`: how much wider than _breadth says"""
    t = s.strip()
    if not re.search(r"\w", t):
        return 0.0
    v = c
    if _NUMBER.fullmatch(t):
        v += .1
        if re.match(r"0\d", t):                           # a number upside down
            v -= .3
        elif re.fullmatch(r"\d+[05]", t):
            v += .03
    W = [q for q in re.split(r"[\s/,:;()]+", t) if len(re.sub(r"[^\w\"']", "", q)) > 1 and not re.fullmatch(r"[\d.,+\-±x]+", q)]
    known = sum(q.lower().strip(".-") in LEXICON for q in W)
    if W:
        v += .12 * known / len(W)
    v -= .12 * len(re.findall(r"[|_—=€@©~\\\[\]{}<>?!₪&%^*#°»«]", t)) + (.25 if re.search(r"[A-Za-z][\u05d0-\u05ea]|[\u05d0-\u05ea][A-Za-z]", t) else 0)
    foot = _FEET.fullmatch(t) is not None
    v += .3 * foot                                        # nothing that is no dimension comes out like that
    if c > .35 and re.search(r"\d\s*[\"']{1,2}\s*=\s*1\s*['’=-]", t):
        return max(v, .8)                                 # 3/32" = 1'-0"
    r = (_breadth(t) + .9 * foot) / font / max(width, .3)
    v -= 1.5 * max(0, .82 - r) + .8 * max(0, r - 1.4 - .5 / len(t))       # fewer letters than there is room for, or more
    if re.search(r"[a-z][A-Z]", t) and not known:
        v -= .1
    return max(0.0, v)


def _mixed(A, B):
    """words of a row read with Hebrew (A) and without (B): its numbers from where they fit better. Beside Hebrew letters
    digits get lost, so a number that only B has is taken as well"""
    wide = lambda q: q[1] - q[0]
    num = lambda q: re.fullmatch(r"[+\-±]?\d[\d.,:/x]*", q[3]) is not None
    fit = lambda q: q[2] - (.4 if abs(_breadth(q[3]) * CAP - wide(q)) > (.36 * wide(q) if num(q) else .42 * wide(q) + 6) else 0)
    over = lambda p, q: min(p[1], q[1]) - max(p[0], q[0])
    out = list(A)
    for n in sorted((q for q in B if num(q) and fit(q) > .55), key=lambda q: q[0]):
        hit = [q for q in out if over(n, q) > .5 * min(wide(n), wide(q))]
        if any(words.RTL.search(q[3]) for q in hit):
            continue
        if not hit or max(fit(q) for q in hit) < fit(n) or len(n[3]) > sum(len(q[3]) for q in hit):
            out = [q for q in out if q not in hit] + [n]
    for i, q in enumerate(out):
        o = [p for p in B if over(p, q) > .5 * min(wide(p), wide(q))]
        if len(o) == 1 and re.fullmatch(r"m[?2²'\"*]?|M|m2", o[0][3]) and len(q[3]) < 4 and not words.RTL.search(q[3]):
            out[i] = (*o[0][:3], "m²" if len(o[0][3]) > 1 else "m")
    return out


def _spell(s):
    """a word that is one letter away from exactly one usual word of plans is that word"""
    def fix(m):
        w = m.group()
        k = w.lower()
        if k in LEXICON or len(k) < 3:
            return w
        rtl = bool(words.RTL.search(k))
        if len(k) == 3 or rtl:                            # its first letter hangs on a line: שרד 3
            near = [q for q in LEXICON if q[1:] == k] if rtl else []
            if len(near) == 1 or len(k) == 3:
                near = near if len(near) == 1 else [q for q in LEXICON if q[:-1] == k] if rtl else []
                return near[0] if len(near) == 1 else w
            near = [q for q in LEXICON if q[:-1] == k]    # its last letter is lost: שירותי גברי
            if len(near) == 1:
                return near[0]
        near = [q for q in LEXICON if len(q) == len(k) and sum(a != b for a, b in zip(q, k)) == 1 and bool(words.RTL.search(q)) == rtl]
        if len(near) != 1:
            return w
        return near[0].upper() if w.isupper() else near[0].capitalize() if w[0].isupper() else near[0]
    return re.sub(r"[A-Za-z\u05d0-\u05ea]{3,}", fix, s)


PAD = 14


def _crop(g, lab, r, turn):
    """one row, black on white, nothing else in it, upright, capitals CAP pixels high"""
    m = max(4, int(.4 * r.h))
    b = r.box
    x0, y0, x1, y1 = max(0, b[0] - m), max(0, b[1] - m), min(g.shape[1], b[2] + m), min(g.shape[0], b[3] + m)
    q = lab[y0:y1, x0:x1]
    if r.all:
        q = q > 0
        q[:max(0, b[1] - y0)] = q[b[3] - y0:] = q[:, :max(0, b[0] - x0)] = q[:, b[2] - x0:] = False
    q = q.astype(np.uint8) if r.all else np.isin(q, r.ids).astype(np.uint8)
    v = g[y0:y1, x0:x1]
    paper = float(np.quantile(v, .85)) if v.size else 1.0
    dark = float(np.quantile(v[q > 0], .15)) if q.any() else 0.0
    q = cv2.dilate(q, np.ones((3, 3), np.uint8)) > 0
    v = np.where(q, np.clip((v - dark) / max(paper - dark, .1), 0, 1), 1.0)
    k = CAP / max(r.h, 1)
    bw, bh = b[2] - b[0], b[3] - b[1]
    a = math.radians(r.rot)
    c, s = abs(math.cos(a)), abs(math.sin(a))
    if r.size:
        bw, bh = r.size
    elif r.rot:                                           # length of the row itself, from its upright box
        L = max(bw, bh) / c - r.h * s
        bw, bh = (L, r.h * 1.35) if bw >= bh else (r.h * 1.35, L)
    W, H = (bw, bh) if turn % 2 == 0 else (bh, bw)
    W, H = int(W * k) + 2 * PAD, int(H * k) + 2 * PAD
    # picture of the crop: its x axis runs along the row
    t = a + math.radians(-90 * turn)
    ux, uy = math.cos(t), math.sin(t)
    cx, cy = (b[0] + b[2]) / 2 - x0 - .5, (b[1] + b[3]) / 2 - y0 - .5
    M = np.array([[ux / k, -uy / k, 0], [uy / k, ux / k, 0]])
    M[:, 2] = (cx, cy) - M[:, :2] @ ((W - 1) / 2, (H - 1) / 2)
    if k < .7:
        v = cv2.GaussianBlur(v, (0, 0), .4 / k)
    o = cv2.warpAffine((v * 255).astype(np.uint8), M, (W, H), flags=cv2.INTER_CUBIC | cv2.WARP_INVERSE_MAP, borderValue=255)
    return o


def _pack(crops, lang, extra):
    """rows read together -> {number of the row: words (x0, x1, confidence, string)}"""
    at, y = [], 40
    for c in crops:
        at.append((y, y + c.shape[0]))
        y += c.shape[0] + 16
    im = np.full((y + 40, max(400, max(c.shape[1] for c in crops) + 80)), 255, np.uint8)
    for c, (a, b) in zip(crops, at):
        im[a:b, 40:40 + c.shape[1]] = c
    got = {}
    for x0, y0, x1, y1, c, s in _run(im, lang, 6, extra):
        y = (y0 + y1) / 2
        i = min(range(len(at)), key=lambda i: max(at[i][0] - y, y - at[i][1], 0) * 1000 + abs(y - sum(at[i]) / 2))
        if at[i][0] - 6 <= y <= at[i][1] + 6:
            got.setdefault(i, []).append((x0, x1, c, s))
    return got


def _run(im, lang, psm, extra=()):
    """tesseract -> [(x0, y0, x1, y1, confidence, word)]"""
    r = subprocess.run([shutil.which("tesseract"), "stdin", "stdout", "-l", lang, "--psm", str(psm), "--dpi", "300", *extra, "tsv"], capture_output=True, timeout=300,
                       input=cv2.imencode(".pgm", im)[1].tobytes(), env={**os.environ, "OMP_THREAD_LIMIT": "1"})
    out = []
    for ln in r.stdout.decode("utf-8", "replace").splitlines()[1:]:
        v = ln.split("\t")
        if len(v) >= 12 and v[0] == "5" and v[11].strip():
            x, y, w, h = map(int, v[6:10])
            out.append((x, y, x + w, y + h, float(v[10]) / 100, v[11].strip()))
    return out


def _line(v, space=" "):
    """words of one row -> (string in reading order, confidence)"""
    v = sorted(q for q in v if q[2] >= 0)
    if not v:
        return "", 0.0
    if any(words.RTL.search(q[3]) for q in v):            # each word is in reading order already: only the row is turned round
        run, out = [], []
        for q in v:                                       # Latin words side by side keep their order
            if re.search(r"[A-Za-z]", q[3]) and not words.RTL.search(q[3]):
                run.append(q[3])
            else:
                if run:
                    out.append(" ".join(run))
                    run = []
                out.append(q[3])
        if run:
            out.append(" ".join(run))
        s = " ".join(reversed(out))
    else:
        s = space.join(q[3] for q in v)
    s = re.sub(r"(?<=\d)\s*m\s*[?*'°\"”]+$", " m²", words.clean(s).replace("”", '"').replace("“", '"').replace("״", '"').replace("׳", "'"))
    s = re.sub(r"מ\s?[\"']{1,2}\s?ר|מ'יר|מיר(?=$)|(?<=\d )ס?מ[י'\"]{1,3}ר(?![\u05d0-\u05ea])", 'מ"ר', s)
    s = _feet(re.sub(r"(?<=[\u05d0-\u05ea]{3})[,.]?(?=\d)|(?<=\d)(?=[\u05d0-\u05ea])", " ", s))
    n = np.array([len(q[3]) for q in v], float)
    return s, float((np.array([q[2] for q in v]) * n).sum() / n.sum())
