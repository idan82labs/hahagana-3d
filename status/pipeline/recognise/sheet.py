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
from shapely.geometry import Point, Polygon

from geom import Frame, angle180, even_odd, length, polys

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


def main_angle(E, L):
    """the angle (-45..45] of the direction and its right angle in which most length runs"""
    if not len(E):
        return 0.0
    a = angle180(E) % 90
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
    def __init__(s, path, turn=0, per_m=None):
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
        s.skew = main_angle(E[m], np.minimum(n[m], 30.)) if m.any() else 0.0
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
        s.guess()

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
        s.dimline = (cov > .9 * np.maximum(n, .05)) | dash_dot(s.lines, n)
        colors = {}
        s.even = set()                                          # styles taken for tiles only because of their even distances: may be steps as well
        for k, t in enumerate(s.styles):
            m = s.ls == k
            total = n[m].sum()
            if s.role[k] is not None or total < 1:
                continue
            if cov[m].sum() > .35 * total:
                s.role[k] = "dim"
                colors[t.get("color")] = 1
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
