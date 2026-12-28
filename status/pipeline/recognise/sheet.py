"""sheet - one drawing/1 file (PIPELINE.md 3.2) in metres, turned so that its main direction is horizontal, and what its styles mean.

`role` of a style: wall column door window stair lift sanitary furniture dim grid text hatch tiles frame site, or None = decide by geometry.
Layer names decide where there are any; the patterns know English (AIA names, too), Hebrew written both ways, German, French and Spanish."""
import gzip
import json
import math
import re
from pathlib import Path

import cv2
import numpy as np
from shapely import affinity
from shapely.geometry import LineString, Point, Polygon

from geom import Frame, angle180, even_odd, group, length, oriented, polys, settle

ROLES = [                                            # the first that fits decides, so the special ones stand first
    ("dim", r"dim(s|ension)?s?\b|dims|bemass|cote|\bmid(a|ot)\b|מידה|מידות|קוי.?מיד"),
    ("grid", r"grid|\baxis|\baxes|achs|raster|\bziri?m?\b|ציר"),
    ("frame", r"title|ttlb|border|sheet|vport|viewport|frame.?a\d|stamp|legend|logo|defpoints|מסגרת|גליון|כותרת|מקרא"),
    ("text", r"text|txt|anno|note|label|\btag|name|numb|symb|north|area.?(id|name|text)|room.?(id|name|no)|iden|טקסט|כיתוב|שמות|שטחים|הערות"),
    ("hatch", r"hatch|patt|poche|\bfloor.?fin|tile|paving|schraff|ריצוף|האטץ"),
    ("lift", r"lift|elev(ator)?s?\b|evtr|aufzug|ascens|maalit|מעלית|מעליות"),
    ("stair", r"stair|strs|step|trepp|escal|madreg|\brail|מדרג|מעקה"),
    ("door", r"door|\bdr\b|tuer|tür|porte|puerta|delet|dlat|דלת|דלתות"),
    ("window", r"wind(ow)?s?\b|glaz|glass|curt(ain)?|mullion|cwmg|cw\b|fenster|facade|fassad|vitr|halon|chalon|alum|חלון|חלונות|זיגוג|זכוכית|קיר.?מסך|אלומיניום|ויטרינ"),
    ("column", r"col(umn)?s?\b|pillar|pier|stuetz|stütz|amud|עמוד"),
    ("sanitary", r"sanit|sanr|plumb|pfix|fixt|\bwc\b|toilet|bath|sanitar|כלים.?סנ|סניטר|אינסטל"),
    ("furniture", r"furn|\bfn\b|casework|equip|equp|eqpm|ovhd|overhead|f.prot|appl|moeb|möb|mobil|rihut|desk|chair|people|entourage|ריהוט|רהיט|ציוד|נגרות"),
    ("site", r"site|road|street|park(ing)?|car(s)?\b|veh|tree|plant|landsc|topo|lawn|curb|kerb|property|\blot\b|מגרש|כביש|חניה|חנייה|גינון|עצים|פיתוח|רחוב"),
    ("wall", r"wall|\bkir|\bqir|mur\b|wand|pared|muro|partition|parti?\b|mehiz|mechit|gyps|gips|drywall|block|masonry|beton|concr|conc\b|struct|shear|core|mamad|קיר|קירות|מחיצ|גבס|בלוק|בטון|ממ.?ד|קונסטרוק"),
]
ROLES = [(k, re.compile(v, re.I)) for k, v in ROLES]
BUILT = {"wall", "column", "door", "window", "stair", "lift", "sanitary"}
PLAIN = re.compile(r"^(0|1|layer ?\d*|ebene ?\d*|שכבה ?\d*|default|model|none|)$", re.I)


def role_of(layer):
    if not layer or PLAIN.match(layer.strip()):
        return None
    s = re.sub(r"[_$|]", "-", layer)
    s = s.split("-0-")[-1]
    for k, r in ROLES:
        if r.search(s) or r.search(s.replace("-", " ")):
            if k == "hatch":                                       # what is it the hatch of?
                if re.search(r"flor|floor|tile|paving|ri[tz]+uf|ריצוף|רצפה", s, re.I):
                    return "tiles"
                q = role_of(re.sub(r"hatch|patt(ern)?|poche|schraff|האטץ", "", s, flags=re.I).strip("- "))
                return q if q in ("wall", "column", "furniture", "site", "stair") else k
            return k
    return None


def luma(h):
    """0 black .. 1 white of '#rrggbb'; no colour: black (a pen)"""
    if not h:
        return 0.0
    r, g, b = (int(h[i:i + 2], 16) / 255 for i in (1, 3, 5))
    return .299 * r + .587 * g + .114 * b


def rgb(h):
    return np.array([int(h[i:i + 2], 16) / 255 for i in (1, 3, 5)]) if h else np.zeros(3)


def main_angle(E, L, near=None):
    """the angle (-45..45] of the direction and its right angle in which most length runs. near: only what lies within half a degree of this angle counts"""
    if not len(E):
        return 0.0
    a = angle180(E) % 90
    m = None if near is None else np.abs((a - near + 45) % 90 - 45) < .5
    if m is not None and m.any():
        a, L = a[m], L[m]
    h, _ = np.histogram(a, 1800, (0, 90), weights=L)
    h = np.convolve(np.r_[h[-3:], h, h[:3]], np.ones(7), "valid")
    c = (int(h.argmax()) + .5) * .05
    d = (a - c + 45) % 90 - 45
    for w in (.3, .12, .05):
        m = np.abs(d) < w
        if m.any():
            c = (c + float((d[m] * L[m] ** 2).sum() / (L[m] ** 2).sum())) % 90
            d = (a - c + 45) % 90 - 45
    c = c - 90 if c > 45 else c
    return 0.0 if abs(c) < .004 else c


def even_floor(E, n, least=8.0):
    """True if most of the lines of one pen stand at even distances like the joints of tiles (two directions) or boards (many, close)"""
    if n.sum() < least:
        return False
    from geom import directions, group
    D, who = directions(E, tol=.3, least=.15)
    good, steps = 0.0, []
    for k, (deg, _) in enumerate(D[:6]):
        m = who == k
        fr = Frame(deg)
        v = (fr.to(E[m, :2])[:, 1] + fr.to(E[m, 2:])[:, 1]) / 2
        g = group(v, .004)
        x = np.array([np.average(v[g == j], weights=n[m][g == j] + 1e-6) for j in range(g.max() + 1)])
        w = np.array([n[m][g == j].sum() for j in range(g.max() + 1)])
        d = np.diff(x)
        if len(d) < 4:
            continue
        h, e = np.histogram(d[(d > .04) & (d < 1.3)], 316, (.04, 1.3))
        if not h.sum():
            continue
        h2 = h[:-1] + h[1:]
        st = (e[int(h2.argmax())] + e[int(h2.argmax()) + 2]) / 2
        ok = np.abs(d - st) < .006
        if ok.sum() >= 4:
            steps.append((st, int(ok.sum()), deg))
            good += w[np.r_[ok, False] | np.r_[False, ok]].sum()
    if good < .6 * n.sum():
        return False
    return any(st < .22 and c >= 14 for st, c, _ in steps) or any(abs((a[2] - b[2] + 90) % 180 - 90) > 80 and abs(a[0] - b[0]) < .03 * a[0] + .004 for i, a in enumerate(steps) for b in steps[:i])


def dash_dot(L, n, least=6.0):
    """axes drawn as single dashes: pieces on one line, long and short ones in turn, with even gaps as short as the short ones. -> mask"""
    from geom import directions, group
    out = np.zeros(len(L), bool)
    m = np.flatnonzero(n > .1)
    if len(m) < 5:
        return out
    D, who = directions(L[m], tol=.15, least=.1)
    for k, (deg, _) in enumerate(D[:8]):
        i = m[who == k]
        fr = Frame(deg)
        A, B = fr.to(L[i, :2]), fr.to(L[i, 2:])
        g = group((A[:, 1] + B[:, 1]) / 2, .003)
        o = np.argsort(g, kind="stable")
        for q in np.split(o, np.flatnonzero(np.diff(g[o])) + 1):
            if len(q) < 5:
                continue
            a, b = np.minimum(A[q, 0], B[q, 0]), np.maximum(A[q, 0], B[q, 0])
            r = np.argsort(a)
            a, b, q = a[r], b[r], q[r]
            gap, d = a[1:] - b[:-1], b - a
            for lo in range(len(q) - 4):                         # runs of even gaps
                hi = lo
                while hi < len(gap) and .02 < gap[hi] and abs(gap[hi] - gap[lo]) < .04 * gap[lo] + .004:
                    hi += 1
                w = d[lo:hi + 1]
                mid = w[1:-1]                                     # the first and the last may be cut
                if hi - lo < 4 or b[hi] - a[lo] < least or len(mid) < 3:
                    continue
                short = mid < 2.2 * gap[lo]
                if short.any() and (~short).any() and mid[~short].min() > 2.5 * mid[short].max() and np.ptp(mid[~short]) < .12 * mid.max() and not (short[1:] & short[:-1] & np.r_[False, short[:-2]]).any() and not (~short[1:] & ~short[:-1]).any():
                    out[i[q[lo:hi + 1]]] = True
    return out


class Sheet:
    def __init__(s, path, turn=0, per_m=None, near=None):
        """near: angle on the sheet (degrees) of the walls that are to run along the axes; without it the direction with the most lines is taken"""
        d = path if isinstance(path, dict) else json.loads(gzip.open(path, "rt", encoding="utf-8").read())
        s.raw, s.name, s.source = d, d["sheet"], d.get("source", "vector")
        s.per_m = float(per_m or d.get("per_m") or 0)
        if not s.per_m:
            raise ValueError(f"{s.name}: no scale")
        s.styles = d["styles"]
        s.role = [role_of(t.get("layer")) for t in s.styles]
        s.fillcolor = [t.get("fill") for t in s.styles]
        s.dash = [bool(t.get("dash")) for t in s.styles]
        k = 1 / s.per_m
        L = np.array([v[:4] for v in d["lines"]], float).reshape(-1, 4) * k
        s.ls = np.array([v[4] for v in d["lines"]], int)
        A = np.array([v[:5] for v in d["arcs"]], float).reshape(-1, 5)
        A[:, :3] *= k
        s.as_ = np.array([v[5] for v in d["arcs"]], int)
        F = []
        for i, f in enumerate(d["fills"]):
            g = Point(f["circle"][0] * k, f["circle"][1] * k).buffer(f["circle"][2] * k, 32) if f.get("circle") else even_odd([np.asarray(r, float)[:, :2] * k for r in f["rings"] if len(r) >= 3])
            if not g.is_empty:
                F.append({"poly": g, "style": f["style"], "at": i, "hatch": f.get("hatch"), "strokes": [[a, d * k] for a, d in f.get("strokes") or []], "circle": [v * k for v in f["circle"]] if f.get("circle") else None})
        T = [{**t, "at": [v * k for v in t["at"]], "h": t["h"] * k, "box": [v * k for v in t["box"]], "rot": t.get("rot", 0)} for t in d.get("texts", [])]
        # straighten: the drawing may stand at any angle on its sheet
        E = [L]
        for f in F:
            for p in polys(f["poly"]):
                if len(p.exterior.coords) < 200:
                    c = np.asarray(p.exterior.coords)[:, :2]
                    E.append(np.hstack([c[:-1], c[1:]]))
        E = np.vstack(E)
        n = length(E)
        m = n > .5
        s.skew = main_angle(E[m], np.minimum(n[m], 30.), near) if m.any() else 0.0
        s.turn = float(turn or 0) - s.skew
        fr = Frame(-s.turn if abs(s.turn) > 1e-9 else 0)       # its axes in the sheet are the axes of the plan
        q = round(-s.turn / 90)
        if abs(-s.turn - 90 * q) < 1e-9:                        # exact right angles stay exact
            c, z = [(1., 0.), (0., 1.), (-1., 0.), (0., -1.)][q % 4]
            fr.u, fr.n = np.array([c, z]), np.array([-z, c])
        s.R = np.stack([fr.u, fr.n])                            # plan = R @ sheet metres
        s.lines = np.hstack([L[:, :2] @ s.R.T, L[:, 2:] @ s.R.T])
        c = A[:, :2] @ s.R.T
        s.arcs = np.column_stack([c, A[:, 2], A[:, 3] + s.turn, A[:, 4] + s.turn]) if len(A) else np.zeros((0, 5))
        aff = [s.R[0, 0], s.R[0, 1], s.R[1, 0], s.R[1, 1], 0, 0]
        for f in F:
            if abs(s.turn) > 1e-12:
                f["poly"] = affinity.affine_transform(f["poly"], aff)
                f["strokes"] = [[(a + s.turn) % 180, d] for a, d in f["strokes"]]
                if f["circle"]:
                    f["circle"][:2] = (s.R @ f["circle"][:2]).tolist()
        s.fills = F
        for t in T:
            t["at"] = (s.R @ t["at"]).tolist()
            x0, y0, x1, y1 = t["box"]
            b = np.array([(x0, y0), (x1, y0), (x1, y1), (x0, y1)]) @ s.R.T
            t["box"] = [*b.min(0), *b.max(0)]
            t["rot"] = (t["rot"] + s.turn) % 360
        s.texts = T
        s.blocks = [{**b, "at": (s.R @ (np.array(b["at"], float) * k)).tolist(), "rot": b.get("rot", 0) + s.turn} for b in d.get("blocks", [])]
        s.dims = [{**q, "a": (s.R @ (np.array(q["a"], float) * k)).tolist(), "b": (s.R @ (np.array(q["b"], float) * k)).tolist()} for q in d.get("dims", [])]
        s._img = None
        s.more_lines, s.posts, s.no_posts = [], [], []          # lines taken back from hatches; boxes and circles that are columns, boxes that are not (mass.py)
        s.dimline = np.zeros(len(s.lines), bool)
        s.house = settle(s.lines[length(s.lines) > .4]) if len(s.lines) else []
        s.leaf_boxes = s.open_leaves()
        s.guess()

    def open_leaves(s):
        """filled thin boxes that run from the centre of a door swing to one of its ends are the leaves of doors, not walls, whatever their colour. They leave the fills"""
        A = s.arcs[(s.arcs[:, 2] > .26) & (s.arcs[:, 2] < 1.75) & (s.arcs[:, 4] - s.arcs[:, 3] > 50) & (s.arcs[:, 4] - s.arcs[:, 3] < 200)] if len(s.arcs) else s.arcs
        out = []
        for f in s.fills if len(A) else ():
            x0, y0, x1, y1 = f["poly"].bounds
            if f.get("hatch") or f["circle"] or max(x1 - x0, y1 - y0) > 1.9 or f["poly"].area > .2:
                continue
            L, w, deg, c = oriented(f["poly"])
            if not (.3 < L < 1.8 and w < .1 and w < .2 * L):
                continue
            u = Frame(deg).u * L / 2
            near = w / 2 + .07
            m = (A[:, 2] > L - .35) & (A[:, 2] < L) & (np.hypot(*(A[:, :2] - c).T) < L)
            wide = f["poly"].buffer(.03)                      # one shape with pieces of its frame: the swing says how far the leaf goes
            if any(wide.contains(LineString([(x, y), (x + r * math.cos(math.radians(t)), y + r * math.sin(math.radians(t)))])) for x, y, r, a0, a1 in A[m].tolist() for t in (a0, a1)):
                out.append(f)
                continue
            for a, b in ((c - u, c + u), (c + u, c - u)):
                m = (np.abs(A[:, 2] - L) < .12) & (np.hypot(*(A[:, :2] - a).T) < near)
                if any(math.dist(b, (x + r * math.cos(math.radians(t)), y + r * math.sin(math.radians(t)))) < near for x, y, r, a0, a1 in A[m].tolist() for t in (a0, a1)):
                    out.append(f)
                    break
        gone = {id(f) for f in out}
        s.fills = [f for f in s.fills if id(f) not in gone]
        return out

    def dim_parts(s, n):
        """ticks and extension lines at the ends of the printed dimensions -> mask"""
        out = np.zeros(len(n), bool)
        if not len(n):
            return out
        L, mm = s.lines, 2.8346 / s.per_m                         # a millimetre on paper
        mid, u = (L[:, :2] + L[:, 2:]) / 2, (L[:, 2:] - L[:, :2]) / np.maximum(n, 1e-9)[:, None]
        for q in s.dims:
            a, b = np.array(q["a"]), np.array(q["b"])
            d = math.dist(a, b)
            if d < .05:
                continue
            for p in (a, b):
                r = mid - p
                out |= (n < 6 * mm) & (np.hypot(*r.T) < .3 * n + .3 * mm)
                far = np.abs((r * u).sum(1)) - n / 2
                on = (np.abs(u @ ((b - a) / d)) < .02) & (np.abs(r[:, 0] * u[:, 1] - r[:, 1] * u[:, 0]) < .3 * mm) & (far < 5 * mm)
                for i in np.flatnonzero(on & (n > .3)):           # a pane between two lines is what was measured, no line of the dimension: closer than any two measured points, or running on to both sides
                    q = mid - mid[i]
                    off = np.abs(q[:, 0] * u[i, 1] - q[:, 1] * u[i, 0])
                    on[i] = not ((np.abs(q @ u[i]) < .05) & (np.abs(n - n[i]) < .05) & (np.abs(u @ u[i]) > .9998) & (off > .004) & (off < (.06 if far[i] < -5 * mm else .03))).any()
                out |= on
        return out

    def arrow_lines(s, n):
        """a line with arrow heads at its ends and between them is a chain of dimensions, also when its numbers could not be read; with the lines that lead to its arrows -> mask"""
        out = np.zeros(len(n), bool)
        mm = 2.8346 / s.per_m                                     # a millimetre on paper
        H = []
        for f in s.fills:
            p = f["poly"]
            if f.get("hatch") or not .15 * mm * mm < p.area < 6 * mm * mm or p.geom_type != "Polygon" or len(p.exterior.simplify(.05 * mm).coords) != 4 or luma(s.styles[f["style"]].get("fill")) > .6:
                continue
            c = np.asarray(p.exterior.simplify(.05 * mm).coords)[:3]
            k = max(range(3), key=lambda i: min(math.dist(c[i], c[i - 1]), math.dist(c[i], c[i - 2])))      # the tip, and the middle of the short side
            m = (c[k - 1] + c[k - 2]) / 2
            if math.dist(c[k], m) > 1.5 * math.dist(c[k - 1], c[k - 2]):
                H.append((*c[k], *m, math.degrees(math.atan2(*(c[k] - m)[::-1])) % 180))
        if len(H) < 4 or not len(n):
            return out
        H = np.array(H)
        A, B = s.lines[:, :2], s.lines[:, 2:]
        way, left_ = angle180(s.lines), np.ones(len(H), bool)
        pen = np.array([t.get("width") or 0 for t in s.styles])[s.ls]
        while left_.sum() >= 2:
            deg = H[left_][0, 4]
            near = (n > 8 * mm) & (np.abs((way - deg + 90) % 180 - 90) < 1)      # the lines tell the direction better than the small heads
            if near.any():
                o = np.flatnonzero(near)[np.argsort((way[near] - deg + 90) % 180 - 90)]
                deg = float(way[o[np.searchsorted(np.cumsum(n[o]), n[o].sum() / 2)]])
            fr = Frame(deg)
            mine = left_ & (np.abs((H[:, 4] - deg + 90) % 180 - 90) < 1.2)
            mine[np.flatnonzero(left_)[0]] = True
            P = fr.to(H[:, :2])
            v = group(P[mine, 1], .25 * mm)
            a, b = fr.to(A), fr.to(B)
            flat, up = np.abs(a[:, 1] - b[:, 1]) < .3 * mm, np.abs(a[:, 0] - b[:, 0]) < .3 * mm
            for g in np.unique(v):
                q = P[np.flatnonzero(mine)[v == g]]
                if len(q) < 2 or np.ptp(q[:, 0]) < 8 * mm:
                    continue
                y, u0, u1 = float(np.median(q[:, 1])), q[:, 0].min(), q[:, 0].max()
                if len(q) < 4:                                    # one dimension: two heads that point away from each other at the ends of a line
                    foot = fr.to(H[np.flatnonzero(mine)[v == g], 2:4])[:, 0]
                    if foot[q[:, 0].argmin()] < u0 or foot[q[:, 0].argmax()] > u1:
                        continue
                on = flat & (np.abs((a[:, 1] + b[:, 1]) / 2 - y) < .3 * mm) & (np.maximum(a[:, 0], b[:, 0]) > u0 - 5 * mm) & (np.minimum(a[:, 0], b[:, 0]) < u1 + 5 * mm)
                if n[on].sum() < (.5 if len(q) >= 4 else .85) * (u1 - u0):
                    continue
                lo, hi = np.minimum(a[:, 1], b[:, 1]), np.maximum(a[:, 1], b[:, 1])
                end = np.minimum(np.abs(lo - y), np.abs(hi - y)) < 4 * mm
                at = up & end & (lo < y + .5 * mm) & (hi > y - .5 * mm) & (pen <= 1.3 * np.median(pen[on]) + 1e-6)      # drawn with the same pen; a wall may end there, too
                k = np.flatnonzero(at)
                k = k[np.abs(((a[k, 0] + b[k, 0]) / 2)[:, None] - q[None, :, 0]).min(1) < .35 * mm] if len(k) else k
                out |= on
                out[k] = True
            left_ &= ~mine
        return out

    def guess(s):
        """what styles without a telling layer are for: dimension lines (they lie under printed dimensions), tiles and floor boards (even distances)"""
        n = length(s.lines)
        cov = np.zeros(len(n))
        for q in s.dims:
            a, b = np.array(q["a"]), np.array(q["b"])
            d = math.dist(a, b)
            if d < .05:
                continue
            fr = Frame(math.degrees(math.atan2(b[1] - a[1], b[0] - a[0])))
            A, B = fr.to(s.lines[:, :2]) - fr.to(a), fr.to(s.lines[:, 2:]) - fr.to(a)
            m = (np.abs(A[:, 1]) < .01) & (np.abs(B[:, 1]) < .01)
            cov[m] += np.maximum(0, np.minimum(np.maximum(A[m, 0], B[m, 0]), d) - np.maximum(np.minimum(A[m, 0], B[m, 0]), 0))
        built = np.array([r in BUILT for r in s.role] or [False])[s.ls] if len(n) else np.zeros(0, bool)      # its layer says that it is a wall, a door ..: it may lie under a dimension
        s.dimline = (cov > .9 * np.maximum(n, .05)) & ~built | dash_dot(s.lines, n) | s.arrow_lines(n) & ~built
        colors, parts = {}, s.dim_parts(n)
        s.even = set()                                          # styles taken for tiles only because of their even distances: may be steps as well
        for k, t in enumerate(s.styles):
            m = s.ls == k
            total = n[m].sum()
            if s.role[k] is not None or total < 1:
                continue
            if cov[m].sum() > .35 * total and n[m & ~s.dimline & ~parts].sum() < .2 * total:
                s.role[k] = "dim"
                colors[t.get("color")] = 1
            elif cov[m].sum() > .1 * total:                       # the same pen draws steps, lifts, rails, too: only the lines of the dimensions go
                s.dimline |= m & parts
            elif even_floor(s.lines[m], n[m]):
                s.role[k] = "hatch"
                s.even.add(k)
        for k, t in enumerate(s.styles):                          # ticks and arrows in the colour of the dimension lines
            if s.role[k] is None and t.get("color") in colors and luma(t.get("color")) > .02:
                m = s.ls == k
                if m.any() and np.median(n[m]) < .5:
                    s.role[k] = "dim"

    # ---------------------------------------------------------------- picture
    def matrix(s):
        """[2, 3] plan metres -> pixels of the picture"""
        a, b, c, d, e, f = s.raw["to_image"]
        M = np.array([[a, c], [b, d]]) @ (np.linalg.inv(s.R) * s.per_m)
        return np.column_stack([M, [e, f]])

    def picture(s, root=None):
        """BGR picture of the sheet or None"""
        if s._img is None and s.raw.get("image"):
            p = Path(s.raw["image"])
            for q in ([p] if p.is_absolute() else [Path(r) / p for r in (root or [Path.cwd()])]):
                if q.exists():
                    s._img = cv2.imdecode(np.frombuffer(q.read_bytes(), np.uint8), cv2.IMREAD_COLOR)
                    break
        return s._img

    def crop(s, x0, y0, x1, y1, ppm=100, root=None, border=(255, 255, 255)):
        """part of the sheet in plan coordinates: pixel (i, j) shows x0 + (i + .5) / ppm, y1 - (j + .5) / ppm"""
        img = s.picture(root)
        W, H = max(1, int(round((x1 - x0) * ppm))), max(1, int(round((y1 - y0) * ppm)))
        if img is None:
            return np.full((H, W, 3), 255, np.uint8)
        M = s.matrix()
        A = M[:, :2] @ np.array([[1 / ppm, 0], [0, -1 / ppm]])
        o = M[:, :2] @ np.array([x0 + .5 / ppm, y1 - .5 / ppm]) + M[:, 2] - .5
        k = math.sqrt(abs(np.linalg.det(A)))
        src = cv2.GaussianBlur(img, (0, 0), .35 * k) if k > 1.5 else img
        return cv2.warpAffine(src, np.column_stack([A, o]), (W, H), flags=cv2.WARP_INVERSE_MAP | (cv2.INTER_CUBIC if k < 1 else cv2.INTER_LINEAR), borderValue=border)
