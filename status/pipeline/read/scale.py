"""How large is it? Several sources give candidates for `per_m` (sheet units per metre of the building) and vote.

dims   printed dimensions on their dimension lines (strongest: they agree among themselves or not)
bar    a scale bar: numbers in a row whose positions grow evenly with their values
text   "1:100" with the paper size (right only if the page was not enlarged or reduced)
areas  "101 m2" printed inside a coloured area of that size
levels level marks of a section or elevation: +3.60 above +0.00
doors  the swing of doors: 0.7-1.0 m (weak, but it finds the wrong factor of ten)
units  units of a DXF file
A scale that a person wrote down (building.json, corrections.json) wins over all."""
import math
import re

import numpy as np
from scipy.spatial import cKDTree

import words
from drawing import luma

PT_M = 72 / .0254                                         # points per metre of paper
RATIOS = (10, 20, 25, 50, 75, 100, 125, 150, 200, 250, 300, 400, 500, 750, 1000, 1250, 2000, 2500,
          12, 16, 24, 32, 48, 64, 96, 128, 192, 256, 384, 120, 240, 360, 480, 600)        # inches to the foot: 1/8" = 1'-0" is 1:96
FT = .3048


# ------------------------------------------------------------------------------------------------ dimensions
def _hyp(value, unit, dec):
    """printed number -> [(metres, weight, rounding in metres)]"""
    if unit == "ft":
        return [(value * FT, 1.0, .0032 if dec else .0127)]
    f = {"mm": .001, "cm": .01, "m": 1.0}
    if unit:
        return [(value * f[unit], 1.0, .5 * 10 ** -dec * f[unit])]
    if dec >= 2:
        return [(value, 1.0, .5 * 10 ** -dec), (value * .01, .15, .005 * 10 ** -dec)]
    if dec == 1:
        return [(value, .6, .05), (value * .01, .7, .0005)]
    o = []
    if value >= 10:
        o.append((value * .01, 1.0, .005))
    if value >= 50:
        o.append((value * .001, .9, .0005))
    if value <= 60:
        o.append((value, .3, .5))
    return o


class Dims:
    """numbers and the pairs of points on lines beside them that they may measure"""

    def __init__(self, D):
        self.D = D
        self.items = []                                   # (text number, s, hypotheses, pairs)
        self.heads = _heads(D)
        todo = [(i, t, words.length(t["s"])) for i, t in enumerate(D.texts) if t.get("conf", 1) > .3]
        ft = feet(D)                                      # on such a sheet a number without marks is a year, a room, a height, but no length
        todo = [q for q in todo if q[2] and (q[2][1] or not ft)]
        if D.source == "mixed":                           # numbers drawn as text measure lines drawn as lines, not those of the picture below
            self._lines([v[:4] for v in D.lines if D.styles[v[4]]["layer"] != "picture"])
            n = len(self.items)
            for q in todo:
                if q[1].get("conf", 1) >= 1:
                    self._text(*q)
            done = {q[0] for q in self.items[n:]}
            todo = [q for q in todo if q[0] not in done]
        self._lines([v[:4] for v in D.lines])
        for q in todo:
            self._text(*q)
        for a, b, s in D.measured:                        # dimension objects of a DXF file know their points
            v = words.length(re.sub(r"[RØ⌀Ø]", "", s))
            if v:
                self.items.append((None, s, _hyp(*v), [(math.dist(a, b), 1.5, np.array(a), np.array(b))]))

    def _lines(self, rows):
        L = np.array(rows, float).reshape(-1, 4)
        d = L[:, 2:] - L[:, :2]
        self.len = np.hypot(d[:, 0], d[:, 1])
        ok = self.len > 1e-9
        self.L, self.len = L[ok], self.len[ok]
        self.u = d[ok] / self.len[:, None]
        self.ang = np.degrees(np.arctan2(self.u[:, 1], self.u[:, 0])) % 180

    def _text(self, i, t, v):
        h, p = t["h"], np.array(t["at"], float)
        a = t["rot"] % 180
        da = np.abs((self.ang - a + 90) % 180 - 90)
        ux, uy = math.cos(math.radians(a)), math.sin(math.radians(a))
        u, n = np.array([ux, uy]), np.array([-uy, ux])
        self.at = p, u, n
        A, B = self.L[:, :2] - p, self.L[:, 2:] - p
        s0, s1, q0, q1 = A @ u, B @ u, A @ n, B @ n
        lo, hi, q = np.minimum(s0, s1), np.maximum(s0, s1), (q0 + q1) / 2
        half = (np.hypot(t["box"][2] - t["box"][0], t["box"][3] - t["box"][1])) / 2
        along = (da < 1.2) & (np.abs(q) < 3.2 * h) & (hi > -half - 8 * h) & (lo < half + 8 * h) & (self.len > .5 * h)
        if not along.any():
            return
        k = np.nonzero(along)[0]
        rows = []                                         # dimension lines beside the number: distance -> pieces
        for j in k[np.argsort(q[k])].tolist():
            if rows and abs(q[j] - rows[-1][0]) < .06 * h:
                rows[-1][1].append(j)
            else:
                rows.append([q[j], [j]])
        pairs = []
        for y, js in rows:
            x0, x1 = min(lo[j] for j in js), max(hi[j] for j in js)
            H = self._on(y, x0, x1, h)                    # the arrow heads of this line; it often ends where they begin
            if H:
                x0, x1 = min(x0, *(k[0] for k in H)), max(x1, *(k[1] for k in H))
            if x1 < -.2 * half or x0 > .2 * half:         # the number stands beside the line, not over it
                if not (x0 < half + 6 * h and x1 > -half - 6 * h and x1 - x0 < 60 * h):
                    continue
            st = self._stations(y, x0, x1, h, q0, q1, s0, s1, da, H)
            ends = {}
            for x, w in st + [(lo[j], .5) for j in js] + [(hi[j], .5) for j in js]:
                key = round(x / (.12 * h))
                if w > ends.get(key, (0, 0))[1]:
                    ends[key] = (x, w)
            E = sorted(ends.values())
            left = [e for e in E if e[0] < -.05 * h][::-1]
            right = [e for e in E if e[0] > .05 * h]
            near = abs(y) / h
            fit = 1.0 if near < 1.9 else .6
            for dl, l in _nearest(left):
                for dr, r in _nearest(right):
                    w = l[1] * r[1] * fit * dl * dr
                    mid = abs(l[0] + r[0]) / max(r[0] - l[0], 1e-9)       # 0: the number stands in the middle
                    w *= 1 if mid < .12 else .8 if mid < .35 else .45
                    if w > .02 and r[0] - l[0] > .8 * h:
                        pairs.append((r[0] - l[0], w, p + u * l[0] + n * y, p + u * r[0] + n * y))
        if pairs:
            pairs.sort(key=lambda x: -x[1])
            self.items.append((i, t["s"], _hyp(*v), pairs[:24]))

    def _on(self, y, x0, x1, h):
        """arrow heads that lie on the line at height y from x0 to x1: [(from, to, tip or None)]"""
        if not len(self.heads):
            return []
        p, u, n = self.at
        d = self.heads[:, :2] - p
        s, q, v, L = d @ u, d @ n, self.heads[:, 2:4] @ u, self.heads[:, 4]
        k = (np.abs(q - y) < .3 * h) & (np.abs(v) > .97) & (L < 3 * h) & (s + L / 2 > x0 - .8 * h) & (s - L / 2 < x1 + .8 * h)
        return [(a - l / 2, a + l / 2, a + math.copysign(l / 2, b) if t else None) for a, b, l, t in zip(s[k].tolist(), v[k].tolist(), L[k].tolist(), self.heads[k, 5].tolist())]

    def _stations(self, y, x0, x1, h, q0, q1, s0, s1, da, H=()):
        """places on the line at height y (in the frame of the text) where a tick, an arrow or an extension line stands"""
        cross = (np.minimum(q0, q1) < y + .25 * h) & (np.maximum(q0, q1) > y - .25 * h) & (da > 15)
        k = np.nonzero(cross)[0]
        dq = q1[k] - q0[k]
        with np.errstate(divide="ignore", invalid="ignore"):
            t = np.clip((y - q0[k]) / dq, 0, 1)
        x = s0[k] + (s1[k] - s0[k]) * t
        ok = (x > x0 - .6 * h) & (x < x1 + .6 * h)
        k, x, t = k[ok], x[ok], t[ok]
        ln, a = self.len[k], da[k]
        tick = (ln < 3.2 * h) & (np.abs(t - .5) < .2) & (a < 80)
        perp = a > 87
        w = np.where(tick, 1.0, np.where(perp & (ln > .5 * h), .75, np.where(ln < 3.2 * h, .3, .15)))
        out = list(zip(x.tolist(), w.tolist()))
        for a, b, tip in H:
            if tip is not None:
                out.append((tip, 1.05))
                continue
            near = [i for i, (x, w) in enumerate(out) if w >= .7 and a - .5 * (b - a) < x < b + .5 * (b - a)]
            for i in near:                                # the line that the arrow points to
                out[i] = (out[i][0], 1.05)
            if not near:
                out += [(a, .6), (b, .6)]
        return out

    # ---------------------------------------------------------------- votes
    def candidates(self):
        """[(per_m, weight, number of the item, tolerance)]"""
        out = []
        for k, (_, _, hyp, pairs) in enumerate(self.items):
            for ln, w, _, _ in pairs:
                for m, hw, rnd in hyp:
                    out.append((ln / m, w * hw, k, rnd / m + .0015 + .03 / ln))
        return out


def _nearest(E):
    """the ends that a number may measure to, nearest first, with how likely each is: what is no tick or arrow hardly matters
    when one comes behind it"""
    out, f = [], 1.0
    for e in E[:9]:
        out.append((f, e))
        f *= .72 if e[1] >= 1 else .88
        if len(out) >= 4 and (e[1] >= 1 or not any(q[1] >= 1 for q in E[len(out):9])):
            break
    return out


def _heads(D):
    """arrow heads: small dark darts -> (n, 6): middle, direction (towards the tip if one end is clearly sharper), length, 1 = that end is known.
    In a picture the thin tip is lost, only the thick part of the head is there"""
    hs = [t["h"] for t in D.texts]
    out = []
    if hs:
        lo, hi = .25 * min(hs), 3 * float(np.median(hs))
        for f in D.fills:
            c = D.styles[f["style"]]["fill"]
            r = f["rings"][0]
            if not c or not 3 <= len(r) <= 30 or luma(c) > .6:
                continue
            q = np.array(r, float)
            if not lo < float(np.ptp(q, 0).max()) < hi:
                continue
            m = q.mean(0)
            u = np.linalg.svd(q - m, full_matrices=False)[2][0]
            s, n = (q - m) @ u, (q - m) @ (-u[1], u[0])
            L = float(np.ptp(s))
            if L < 1.5 * np.ptp(n):
                continue
            wa, wb = np.ptp(n[s < s.min() + .3 * L]), np.ptp(n[s > s.max() - .3 * L])
            tip = D.styles[f["style"]]["layer"] != "picture" and min(wa, wb) < .5 * max(wa, wb)
            out.append((*(m + u * (s.min() + s.max()) / 2), *(-u if wa < wb else u), L, float(tip)))
    return np.array(out, float).reshape(-1, 6)


def cluster(C, most=6):
    """candidates (value, weight, item, relative tolerance) -> [(value, votes, score)], best first: the values on which the
    most items agree, each item counting once"""
    if not C:
        return []
    v, w, it, tol = (np.array(x) for x in zip(*C))
    g = np.log(v)
    o = np.argsort(g)
    g, w, it, tol = g[o], w[o], it[o], np.minimum(tol[o], .02)
    probe = np.nonzero(w > .25 * w.max())[0]
    if len(probe) > 1500:
        probe = probe[np.argsort(-w[probe])[:1500]]
    res = []
    for i in probe.tolist():
        a, b = np.searchsorted(g, (g[i] - .02, g[i] + .02))
        m = np.abs(g[a:b] - g[i]) <= tol[a:b]
        best = {}
        for k, x in zip(it[a:b][m].tolist(), w[a:b][m].tolist()):
            if x > best.get(k, 0):
                best[k] = x
        res.append((sum(best.values()), len(best), i))
    res.sort(key=lambda r: (-r[0], r[2]))
    out = []
    for sc, n, i in res:
        if any(abs(g[i] - math.log(q[0])) < .012 for q in out):
            continue
        a, b = np.searchsorted(g, (g[i] - .012, g[i] + .012))
        m = np.abs(g[a:b] - g[i]) <= tol[a:b]
        x, ww = g[a:b][m], w[a:b][m] / np.maximum(tol[a:b][m], 1e-4)
        q = np.sort(np.stack([x, ww], 1), 0) if len(x) == 1 else np.stack([x, ww], 1)[np.argsort(x)]
        c = np.cumsum(q[:, 1])
        out.append((float(np.exp(q[np.searchsorted(c, c[-1] / 2), 0])), n, float(sc)))
        if len(out) >= most:
            break
    return out


# ------------------------------------------------------------------------------------------------ other sources
_RATIO = re.compile(r"(?<![\d.,:])1\s*[:/]\s*(\d{2,4})(?![\d.,:]|\s*[\"”″'’])")
_US = re.compile(r"(\d+(?:\s*/\s*\d+)?)\s*(?:\"|”|''|in\.?)\s*=\s*(\d+)\s*(?:'|’|ft\.?)")


def ratios(texts):
    """[(ratio, text)] of "1:100", "1/8\" = 1'" """
    out = []
    for t in texts:
        for m in _RATIO.finditer(t["s"]):
            r = int(m.group(1))
            word = re.search(r"קנ|scale|מידה|1\s*:\s*\d", t["s"], re.I)
            if 5 <= r <= 5000 and (r in RATIOS or r % 25 == 0) and word:
                out.append((r, t))
        for m in _US.finditer(t["s"]):
            a = m.group(1).replace(" ", "")
            inch = float(a.split("/")[0]) / float(a.split("/")[1]) if "/" in a and float(a.split("/")[1]) else float(a)
            if inch > 0:
                out.append((float(m.group(2)) * 12 / inch, t))
    return out


PAPER = {"A0": (841, 1189), "A1": (594, 841), "A2": (420, 594), "A3": (297, 420), "A4": (210, 297), "B1": (707, 1000), "B2": (500, 707),
         "ARCH D": (610, 914), "ARCH E": (914, 1219), "ANSI B": (279, 432), "ANSI D": (559, 864), "LETTER": (216, 279)}


def paper(w, h):
    """points -> name of the paper size or None (CAD sheets are often longer than their A size: one side must fit)"""
    a, b = sorted((w / 72 * 25.4, h / 72 * 25.4))
    for n, (p, q) in PAPER.items():
        if abs(a - p) < 4 and abs(b - q) < 4:
            return n
    return None


def bars(D):
    """scale bars: at least three numbers in a row, 0 first, whose places grow evenly with their values -> [(per_m, votes, measured on the bar itself)]"""
    T = []
    for t in D.texts:
        m = re.fullmatch(r"(\d+(?:[.,]\d+)?)\s*(m|מ'|מטר|ft|')?\.?", t["s"].strip(), re.I)
        if re.fullmatch(r"0123(4(5(6(7(89?)?)?)?)?)?", t["s"].strip()):                # the small steps at its beginning, one behind the other
            n, a = len(t["s"].strip()), math.radians(t["rot"])
            c, s = math.cos(a), math.sin(a)
            long = max(t["box"][2] - t["box"][0], t["box"][3] - t["box"][1]) - .7 * t["h"]
            for i in range(n):
                q = (i / (n - 1) - .5) * long
                x, y = t["at"][0] + q * c, t["at"][1] + q * s
                T.append((float(i), {**t, "s": str(i), "at": (x, y), "box": (x - .35 * t["h"], y - .5 * t["h"], x + .35 * t["h"], y + .5 * t["h"])}, ""))
        elif m:
            T.append((float(m.group(1).replace(",", ".")), t, (m.group(2) or "").lower()))
    out = []
    for z, t0, _ in T:
        if z != 0:
            continue
        c, s = math.cos(math.radians(t0["rot"])), math.sin(math.radians(t0["rot"]))
        row = []
        for v, t, un in T:
            dx, dy = t["at"][0] - t0["at"][0], t["at"][1] - t0["at"][1]
            if abs(-dx * s + dy * c) < .5 * t0["h"] and abs(t["rot"] - t0["rot"]) < 1 and dx * c + dy * s >= 0:
                row.append((dx * c + dy * s, v, un))
        row.sort()
        run = [row[0]] if row else []
        for r in row[1:]:
            if r[1] > run[-1][1]:
                run.append(r)
            elif r[1] < run[-1][1] or r[0] - run[-1][0] > t0["h"]:
                break
        if len(run) < 3:
            continue
        x, v = np.array([r[0] for r in run]), np.array([r[1] for r in run])
        units = [r[2] for r in run if r[2]]
        k = (x * v).sum() / (v * v).sum()
        err = np.abs(x - k * v)
        if err.max() < max(.9 * t0["h"], .04 * x.max()) and k > 0:
            k, exact = _steps(D, t0, c, s, x, v, k)
            f = {"ft": 1 / FT, "'": 1 / FT}.get(units[-1], 1.0) if units else _unit(D, t0, x.max(), c, s)
            out.append((float(k * f), len(run), exact))
    return out


def _unit(D, t0, long, c, s):
    """metres or feet: the word beside the bar, else what the dimensions of the sheet are in"""
    best = None
    for t in D.texts:
        m = re.search(r"\b(feet|foot|ft)\b|\b(met(?:er|re)s?|m)\b|(מטר|מ')", t["s"], re.I)
        if m:
            dx, dy = t["at"][0] - t0["at"][0], t["at"][1] - t0["at"][1]
            u, v = dx * c + dy * s, abs(-dx * s + dy * c)
            if -8 * t0["h"] < u < long + 8 * t0["h"] and v < 8 * t0["h"]:
                d = v + .1 * abs(u - long / 2)
                if best is None or d < best[0]:
                    best = d, 1 / FT if m.group(1) else 1.0
    if best:
        return best[1]
    return 1 / FT if feet(D) else 1.0


def feet(D):
    """the numbers of this sheet are feet and inches"""
    ft = sum(1 for t in D.texts if (words.length(t["s"]) or (0, ""))[1] == "ft")
    return ft >= 3 or any(re.search(r"\bfeet\b|\bsq\.? ?ft\b|\d\s*SF\b", t["s"], re.I) for t in D.texts) and ft > 0


def _steps(D, t0, c, s, x, v, k):
    """the numbers stand only roughly over the steps of the bar: scale from its own edges -> (units per step, found)"""
    h, p = t0["h"], t0["at"]
    P = [((l[0], l[1]), (l[2], l[3])) for l in D.lines] + [(q[i - 1], q[i]) for f in D.fills if len(f["rings"][0]) < 200 for q in (f["rings"][0],) for i in range(len(q))]
    P = np.array(P, float).reshape(-1, 2, 2) - p
    U, V = P[:, :, 0] * c + P[:, :, 1] * s, -P[:, :, 0] * s + P[:, :, 1] * c
    up = (np.abs(U[:, 0] - U[:, 1]) < .08 * h) & (np.abs(V[:, 0] - V[:, 1]) > .15 * h) & (np.abs(V).min(1) < 3 * h) & (np.abs(V).max(1) < 6 * h) & (U[:, 0] > -2 * h) & (U[:, 0] < x.max() + 3 * h)
    E = np.unique(np.round(U[up].mean(1) / (.04 * h))) * .04 * h
    if len(E) < 3:
        return k, False
    best = (0, 0, k)
    for a in E[np.abs(E) < 1.3 * h]:
        for b in E[np.abs(E - x.max()) < 1.6 * h]:
            q = (b - a) / v.max()
            if q <= 0 or abs(q / k - 1) > .12:
                continue
            off = np.abs(E[None, :] - (a + q * v)[:, None]).min(1)
            n = int((off < .1 * h).sum())
            if (n, -off.sum()) > best[:2]:
                best = (n, -float(off.sum()), q)
    return (best[2], True) if best[0] >= max(3, .6 * len(v)) else (k, False)


_AREA = re.compile(r"(\d{1,5}(?:[.,]\d{1,2})?)\s*(?:מ\s*[\"”״']{1,2}\s*ר|m²|m2|sqm|sq\.?\s*m|מטר)", re.I)


def areas(D):
    """areas printed inside a coloured area -> [(per_m, weight, item, tolerance)]. In a picture the colour ends at the walls,
    while the printed number mostly includes them: a rough measure only"""
    import shapely
    T = []
    for t in D.texts:
        m = _AREA.search(t["s"])
        if m and 2 <= float(m.group(1).replace(",", ".")) < 20000:
            T.append((float(m.group(1).replace(",", ".")), t))
    if len(T) < 2 or not D.fills:
        return []
    F = np.array([shapely.Polygon(f["rings"][0], f["rings"][1:]) for f in D.fills], object)
    page = D.size[0] * D.size[1]
    A = shapely.area(F)
    big = np.nonzero((A > page * 2e-4) & (A < page * .6))[0]
    out = []
    for i, (v, t) in enumerate(T):
        inside = [k for k in big.tolist() if shapely.contains_xy(F[k], *t["at"])]
        for k in inside[-2:]:                             # the topmost ones
            n = sum(1 for _, u in T if shapely.contains_xy(F[k], *u["at"]))
            if n == 1:                                    # the area holds one label only
                rough = D.styles[D.fills[k]["style"]]["layer"] == "picture"
                out.append((math.sqrt(A[k] / v) * (1.06 if rough else 1), 1.0, i, .06 if rough else .03 + .25 / v))
    return out


def swings(D):
    """door swings: arcs of about a quarter circle with the leaf drawn from the hinge to one end -> (radii, True); without
    leaves any quarter circles -> (radii, False)"""
    A = [a for a in D.arcs if 70 <= a[4] - a[3] <= 100]
    if not A:
        return [], False
    S = [l[:4] for l in D.lines]
    for f in D.fills:                                     # leaves drawn with their thickness
        r = f["rings"][0]
        if len(r) < 13:
            S += [(*r[i - 1], *r[i]) for i in range(len(r))]
    S = np.array(S, float).reshape(-1, 4)
    ln = np.hypot(S[:, 2] - S[:, 0], S[:, 3] - S[:, 1])
    lo, hi = .75 * min(a[2] for a in A), 1.3 * max(a[2] for a in A)
    S, ln = S[(ln > lo) & (ln < hi)], ln[(ln > lo) & (ln < hi)]
    if not len(S):
        return [a[2] for a in A], False
    S, ln = np.concatenate([S, S[:, [2, 3, 0, 1]]]), np.concatenate([ln, ln])
    T = cKDTree(S[:, :2])
    out = []
    for cx, cy, r, a0, a1, _ in A:
        k = np.array(T.query_ball_point((cx, cy), .22 * r), int)
        k = k[(ln[k] > .78 * r) & (ln[k] < 1.25 * r)] if len(k) else k
        if len(k):
            e = [(cx + r * math.cos(math.radians(t)), cy + r * math.sin(math.radians(t))) for t in (a0, a1)]
            if min(np.hypot(*(S[k, 2:] - p).T).min() for p in e) < .2 * r:
                out.append(r)
    return (out, True) if len(out) >= 3 else (out + [a[2] for a in A if a[2] not in out], False)


def door_likelihood(R, per_m):
    """how well radii look like doors at this scale, 0..1"""
    if not R:
        return .5
    w = np.array(R) / per_m
    good = np.interp(w, [.3, .45, .6, .7, .85, 1.0, 1.1, 1.3, 1.6], [0, .35, .7, .9, 1, 1, .7, .2, 0])
    top = np.quantile(w, .8)
    return float(good.mean() * np.interp(top, [.5, .68, .8, 1.05, 1.2, 1.5], [.1, .6, 1, 1, .6, .1]))


# ------------------------------------------------------------------------------------------------ the vote
def find(D, user=None, paper_points=True, units=None, ratio_hint=None):
    """sets D.per_m, D.scale, D.dims -> list of things to ask"""
    ask, cand = [], []
    dims = Dims(D)
    C = dims.candidates()
    top = cluster(C)
    R, leaves = swings(D)
    n = len(dims.items)
    name = paper(*D.meta.get("page_size", D.size)) if paper_points else None
    # every source as (from, per_m, votes, weight, relative tolerance)
    src = []
    for q, votes, sc in top[:6]:
        share = votes / max(n, 1)
        if votes >= 2:
            src.append(("dims", q, votes, min(3.0, .35 * sc) * (.4 + .6 * min(1, share * 1.6)), .004))
    if paper_points:
        for r, t in ratios(D.texts):
            src.append(("text", PT_M / r, 1, 1.0 if name else .55, .006))
        if ratio_hint:
            src.append(("text", PT_M / ratio_hint, 1, .6, .006))
    for k, votes, exact in bars(D):
        src.append(("bar", k, votes, 1.4, .008) if exact else ("bar", k, votes, 1.1, .03))
    rough = D.source != "vector"
    for q, votes, sc in cluster(areas(D), 2):
        if votes >= 2 or not src:
            src.append(("areas", q, votes, .2, .1) if rough else ("areas", q, votes, min(1.2, .3 * sc), .03))
    lv = D.meta.pop("levels_vote", None)                  # level marks of a section: heights against places on paper
    if lv:
        src.append(("levels", lv[0], lv[1], min(2.0, .5 * lv[1]), .02))
    if units:
        src.append(("units", units[0], 1, units[1], .001))
    if not paper_points and D.source == "vector":         # DXF files are drawn in one of these units, whatever their header says
        src += [("units", v, 0, .3, .001) for v in (1000.0, 100.0, 1.0, 1 / .0254, 1 / FT) if not units or v != units[0]]
    probe = [s[1] for s in src if s[4] < .1 or not R]
    if R and not probe:                                   # nothing but doors: the usual scale that suits them best
        med = float(np.quantile(R, .75)) / .9
        if paper_points and name:
            best = max(RATIOS, key=lambda r: door_likelihood(R, PT_M / r) - .02 * abs(math.log(PT_M / r / med)))
            probe.insert(0, PT_M / best)
        else:
            probe.insert(0, med)
        src.append(("doors", probe[0], len(R), .3, .12))
    if not probe:
        D.scale = {"ratio": None, "from": None, "confidence": 0.0, "candidates": []}
        if user:
            D.per_m = user
            D.scale.update({"from": "user", "confidence": 1.0, "ratio": _ratio(user, paper_points)})
        else:
            ask.append("no scale found: no dimensions, no scale text, no scale bar, no doors")
        return ask
    big = max(D.size)
    res = {}
    for q in probe:
        s = 0
        for f, v, votes, w, tol in src:
            e = abs(math.log(q / v))
            if e < tol:
                s = s + w
            elif f in ("bar", "areas", "levels") and e < 2 * tol:
                s = s + w * .5
        like = door_likelihood(R, q) if leaves or len(R) >= 2 and not D.texts else .5
        size = big / q                                    # metres shown on the sheet
        plaus = float(np.interp(math.log10(size), [.3, .9, 1.2, 2.6, 3.0, 3.6], [.05, .5, 1, 1, .5, .05]))
        res[q] = s * (.25 + .75 * like) * plaus
    best = max(res, key=lambda q: (res[q], -q))
    dim = [s for s in src if s[0] == "dims" and abs(math.log(best / s[1])) < .01]
    if dim:
        best = dim[0][1]
        exact = [s[1] for s in src if s[0] == "bar" and s[4] < .01 and abs(math.log(best / s[1])) < .012]
        if exact and _spread(dims, best) > .003:          # drawn by hand: the bar is more exact than the lines
            best = exact[0]
    agree = sorted({s[0] for s in src if abs(math.log(best / s[1])) < max(s[4], .01)})
    conf = _confidence(best, src, agree, R if leaves else [], n)
    other = {s[0] for s in src} - set(agree) - {"doors"}
    strong = [s for s in src if s[0] in other and s[0] != "dims" and s[4] < .1]
    if strong and {s[0] for s in strong} == {"text"} and conf > .8 and "dims" in agree and max(s[2] for s in dim) >= 4:
        D.meta["note"] = f"the page is not printed at the scale it names ({_say(strong[0][1], True)}): its dimensions say {_say(best, True)}"
    elif strong and not user:
        ask.append("the sources of the scale disagree: " + ", ".join(f"{s[0]} says {_say(s[1], paper_points)}" for s in strong[:3])
                   + f"; taken {_say(best, paper_points)} from {'+'.join(agree) or 'the best guess'}")
        conf = min(conf, .9 if "dims" in agree and conf > .9 else .55)
    good = max((s[2] for s in dim), default=0)            # two signs that know nothing of each other, or it is asked
    signs = [a for a in agree if a not in ("doors", "user")] + (["many dimensions"] if good >= 8 and good >= .4 * n else []) + (["doors"] if leaves and len(R) >= 3 and door_likelihood(R, best) > .55 else [])
    if len(signs) < 2:
        conf = min(conf, .65)
    if user:
        if abs(math.log(best / user)) > .01 and conf > .8:
            ask.append(f"the scale given by hand ({_say(user, paper_points)}) is not what the drawing says ({_say(best, paper_points)} from {'+'.join(agree)})")
        best, conf, agree = user, 1.0, ["user"]
    D.per_m = float(best)
    odd = []                                              # what every plan can be checked with
    if len(R) >= 4 and leaves and door_likelihood(R, best) < .3:
        odd.append(f"the {len(R)} doors would be {float(np.median(R)) / best:.2f} m wide")
    if not 4 < big / best < 1500:
        odd.append(f"the whole sheet would show {big / best:.3g} m")
    if odd and not user:
        conf = min(conf, .5)
    seen, cs = set(), []
    for f, v, votes, w, tol in sorted(src, key=lambda s: -s[3]):
        k = (f, round(math.log(v) / .003))
        if k not in seen:
            seen.add(k)
            cs.append({"from": f, "per_m": round(v, 6), "votes": votes})
    order = ("user", "dims", "bar", "text", "units", "levels", "areas", "doors")
    D.scale = {"ratio": _ratio(best, paper_points), "from": min(agree, key=order.index) if agree else "doors", "agree": agree,
               "confidence": round(conf, 2), "candidates": cs[:12]}
    R = [r for r in R if .55 < r / best < 1.6]
    if R and leaves:
        D.scale["doors"] = {"count": len(R), "width": round(float(np.median(R)) / best, 3)}
    if conf < .7 or odd:
        ask.append(f"scale not sure ({_say(best, paper_points)} from {'+'.join(agree) or 'doors'}, {conf:.0%})" + (": " + " and ".join(odd) if odd else ""))
    D.dims = matched(dims, D.per_m)
    return ask


def _spread(dims, q):
    """how far the dimension lines are from what is printed on them (median)"""
    off = [min((abs(ln / m / q - 1) for ln, w, *_ in pairs for m, *_ in hyp if w > .2), default=1) for _, _, hyp, pairs in dims.items]
    off = [v for v in off if v < .02]
    return float(np.median(off)) if off else 0.0


def _confidence(q, src, agree, R, n):
    p = 1.0
    for f in agree:
        s = max((s for s in src if s[0] == f and abs(math.log(q / s[1])) < max(s[4], .01)), key=lambda s: s[2])
        if f == "dims":
            share = s[2] / max(n, 1)
            p *= 1 - min(.98, .45 + .06 * s[2]) * min(1, .35 + 1.3 * share)
        else:
            p *= 1 - {"bar": .75, "text": .6, "units": .7, "levels": .8, "areas": .55 if s[4] < .1 else .25, "doors": .35}.get(f, .3) * (1 if f != "areas" or s[2] >= 3 else .7)
    c = 1 - p
    if len(R) >= 3 and len(agree) < 3:                    # three sources that agree need no doors (an elevation has none)
        like = door_likelihood(R, q)
        c = c * (.35 + .65 * min(1, like / .55))
    return max(.05, min(.99, c))


def matched(dims, per_m):
    """the printed dimensions whose lines fit the scale, for the checks: {"s", "m" printed metres, "a", "b", "text"}"""
    out = []
    for i, s, hyp, pairs in dims.items:
        best = None
        for ln, w, a, b in pairs:
            for m, hw, rnd in hyp:
                e = abs(ln / per_m - m)
                if e < max(.012 * m, 1.6 * rnd, .012) and e < .06 * m:
                    sc = w * hw * (1 - .5 * e / max(.012 * m, 1.6 * rnd, .012))
                    if best is None or sc > best[0]:
                        best = (sc, m, a, b)
        if best:
            out.append({"s": s, "m": round(best[1], 4), "a": [float(v) for v in best[2]], "b": [float(v) for v in best[3]], "text": i})
    return out


def _ratio(per_m, paper_points):
    """1:x on paper; a round number when it is one"""
    if not paper_points:
        return None
    r = PT_M / per_m
    n = min(RATIOS, key=lambda v: abs(math.log(v / r)))
    return n if abs(n / r - 1) < .006 else round(r, 1)


def _say(per_m, paper_points):
    return f"1:{_ratio(per_m, True):g}" if paper_points else f"{per_m:.4g} units per metre"
