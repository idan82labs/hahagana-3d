"""mass - what is wall material in a drawing: dark fills and hatches that run in strips, or the space between two parallel wall lines."""
import math

import numpy as np
from shapely.geometry import LineString, Point, Polygon, box
from shapely.ops import unary_union

from geom import EMPTY, Frame, angle180, closed, directions, group, join, length, mitre, multi, opened, oriented, polys, rect
from sheet import PLAIN, luma, rgb
from strips import body, strips

NOT_WALL = {"dim", "grid", "frame", "text", "furniture", "site", "sanitary", "lift", "stair", "door", "window", "tiles"}


def strip_stats(G):
    """(length of straight thin strips, share of the area that they are) of a union of polygons"""
    if G.is_empty or G.area < .01:
        return 0.0, 0.0
    S = [s for s in strips(G, .04, .62) if s["u1"] - s["u0"] > 2.2 * (s["v1"] - s["v0"])]
    if not S:
        return 0.0, 0.0
    return sum(s["u1"] - s["u0"] for s in S), unary_union([body(s) for s in S]).area / G.area


def hatched(sheet, f):
    """is a hatched area the inside of a wall? The strokes stand closer than it is wide and do not run along it.
    -> 'wall' | 'lines' (they are the lines of a glass front) | None (furniture, floor)"""
    S = f.get("strokes")
    if not S:
        return "wall"
    out = None
    for p in polys(f["poly"]):
        h = p.length / 4
        w = h - max(0.0, h * h - p.area) ** .5                      # mean width
        r = np.asarray(p.minimum_rotated_rectangle.exterior.coords)
        a, b = r[1] - r[0], r[2] - r[1]
        if p.area > .6 * np.hypot(*a) * np.hypot(*b):               # one straight piece, perhaps with a notch
            w = min(np.hypot(*a), np.hypot(*b))
        a = b if np.hypot(*b) > np.hypot(*a) else a
        along = np.degrees(np.arctan2(a[1], a[0]))
        if len(S) == 1 and w < .4 and abs((S[0][0] - along + 90) % 180 - 90) < 5 and p.length > 6 * w:
            return "lines"
        if min(d for _, d in S) <= .6 * w:
            out = "wall"
    return out


def outlined(sheet, G):
    """a hatch shows about where it was, the lines around it say exactly: the faces between lines that are mostly hatched, whole"""
    if G.is_empty or not len(sheet.lines):
        return G
    from shapely import distance, linestrings, prepare
    from shapely.ops import polygonize
    ok = np.array([sheet.role[k] not in NOT_WALL and not sheet.dash[k] for k in sheet.ls], bool)
    L = linestrings(sheet.lines[ok].reshape(-1, 2, 2))
    prepare(G)
    L = list(L[distance(G, L) < .03])
    dark = [LineString(p.exterior.coords) for f in sheet.fills if not f.get("hatch") and .002 < f["poly"].area < 2 and luma(sheet.styles[f["style"]].get("fill")) < .5 and f["poly"].distance(G) < .02 for p in polys(f["poly"])]
    if not L:
        return G
    out = []
    for q in polygonize(unary_union(L + dark)):
        a = q.intersection(G).area
        if a > .35 * q.area and a < .97 * q.area and q.area < 12:
            out.append(q)
    return closed(unary_union([G, *out]), .0015)


def beside(G, H, deep=.33):
    """share of the thick strips of G that lie along strips of H: cupboards in front of a wall, not walls"""
    n = m = 0.0
    fat = H.buffer(.03, join_style=2)
    for s in strips(G, deep, 1.0):
        L = s["u1"] - s["u0"]
        if L < 1.3 * (s["v1"] - s["v0"]):
            continue
        fr = Frame(s["deg"])
        n += L
        m += any(LineString(fr.back([(s["u0"] + .05, v), (s["u1"] - .05, v)])).intersection(fat).length > .8 * (L - .1) for v in (s["v0"] - .02, s["v1"] + .02)) * L
    return m / n if n else 0.0


def compact(p, lo=.03, hi=1.8):
    """a shape like the section of a column: solid, not long"""
    if not lo < p.area < hi:
        return False
    r = p.minimum_rotated_rectangle
    c = r.exterior.coords
    a, b = sorted((math_dist(c[0], c[1]), math_dist(c[1], c[2])))
    return p.area > .74 * r.area and a > .13 and b < 4.2 * a


def swings(sheet):
    """middles of the door swings (quarter circles of the size of a door)"""
    a = sheet.arcs
    if not len(a):
        return a[:, :2]
    d = a[:, 4] - a[:, 3]
    return a[(a[:, 2] > .55) & (a[:, 2] < 1.3) & (d > 70) & (d < 110)][:, :2]


def at_doors(sheet, G, reach=.22):
    """share of the door swings whose hinge stands at this material; None = too few to say"""
    from shapely import distance, points
    D = swings(sheet)
    if len(D) < 6:
        return None
    return float((distance(points(D), G) < reach).mean())


def rim(sheet, G):
    """the pens that draw most of the outline of this material: {look: its lines}"""
    return {q: m for q, (own, cover, m, on) in pens(sheet, G, box(*G.bounds).buffer(.5, join_style=2)).items() if own > .08 and cover > .6 and len(q) < 3}


def same_pen(sheet, G, q):
    """the doors hang in walls of another filling: is the outline of this material drawn by the pen that draws those walls too? q: share of the doors at the material itself"""
    from shapely import distance, linestrings, points
    D = swings(sheet)
    return any((distance(points(D), unary_union(linestrings(sheet.lines[m].reshape(-1, 2, 2)))) < .1).mean() > max(.4, q + .2) for m in rim(sheet, G).values())


def of_fills(sheet, least=3.0):
    """-> (material, [dict(style, area, run, share, use)]) of the fills that look like walls"""
    by = {}
    kinds = [hatched(sheet, f) if f.get("hatch") and sheet.role[f["style"]] not in ("wall", "column") else "wall" for f in sheet.fills]
    look = lambda f: {(f["style"], round(a % 90 / 3) % 30, round(d, 2)) for a, d in f.get("strokes") or []}      # (a net has two directions, an area bears the name of one)
    seen = set().union(*(look(f) for f, k in zip(sheet.fills, kinds) if k == "wall"))
    for f, k in zip(sheet.fills, kinds):
        if k == "lines":
            sheet.more_lines += [(e, f["style"]) for p in polys(f["poly"]) for e in long_edges(p)]
        elif k is None and (f["poly"].area < .5 or 2 * f["poly"].area < .4 * f["poly"].length) and look(f) & seen:
            k = "wall"                                              # a stub too small for its hatch, a thin wall: the same strokes as in the walls
        if k == "wall":
            by.setdefault((f["style"], bool(f.get("hatch"))), []).append(f)      # (a plot in black only: hatches and solid fills have one style)
    # styles that look the same count as one (a CAD export makes many)
    look = {}
    for (k, h), F in by.items():
        t = sheet.styles[k]
        look.setdefault((t.get("layer"), t.get("fill"), h), []).extend(F)
    rows = []
    for (layer, fill, hatch), F in look.items():
        role = sheet.role[F[0]["style"]]
        if role in NOT_WALL:
            continue
        dark = 1 - luma(fill) if fill else .5
        if dark < .06 and role not in ("wall", "column"):
            continue
        G = closed(unary_union([f["poly"].buffer(0) for f in F]), .0015)
        if hatch:
            G = outlined(sheet, G)
        run, share = strip_stats(G)
        rows.append(dict(layer=layer, fill=fill, hatch=hatch, role=role, area=G.area, run=run, share=share, dark=dark, geom=G, score=run * share * (.2 + dark) * (3 if role == "wall" else 1)))
    rows.sort(key=lambda r: -r["score"])
    use = []
    named = sum(r["run"] for r in rows if r["role"] == "wall") > 12  # the drawing says in its layers which fills are walls
    for r in rows:
        if named and r["role"] is None and not PLAIN.match((r["layer"] or "").strip()):
            r["use"] = False
            continue
        r["use"] = r["role"] in ("wall", "column") or (r["share"] >= .5 and r["run"] >= least and (not use or r["dark"] >= .35 * use[0]["dark"]))
        if r["use"] and use and r["role"] not in ("wall", "column"):
            r["beside"] = beside(r["geom"], unary_union([u["geom"] for u in use]))
            r["use"] = r["beside"] < .6
        if r["use"]:
            use.append(r)
    # pale walls (blocks) beside dark ones (concrete, a hatch): all of them strips, and the doors hang in them
    for r in rows if use and not named else ():
        if not r["use"] and r["role"] is None and r["share"] > .9 and r["run"] > .5 * use[0]["run"]:
            q, q1 = (at_doors(sheet, unary_union([u["geom"] for u in U])) for U in (use, [*use, r]))
            if q is not None and q1 > max(.3, q + .2) or set(rim(sheet, r["geom"])) & set(rim(sheet, unary_union([u["geom"] for u in use]))):      # or one pen draws the outline of both
                r["use"] = True
                use.insert(0 if r["run"] > use[0]["run"] else len(use), r)
    if not use or sum(r["run"] for r in use) < 12:
        return EMPTY, rows
    q = at_doors(sheet, unary_union([r["geom"] for r in use]))
    if q is not None and q < .3 and not same_pen(sheet, unary_union([r["geom"] for r in use]), q):      # bars of the title block, zones, a scale bar: doors hang in walls
        for r in use:
            r["use"] = False
        return EMPTY, rows
    M = closed(unary_union([r["geom"] for r in use]), .0015)
    # dark spots of other styles that stand like columns (solid, compact, .15 .. 1.6 m) count as well
    more = [p for r in rows if not r["use"] and r["dark"] > .5 * use[0]["dark"] for p in polys(r["geom"]) if compact(p)]
    more += [g for g in hollow(sheet, M) if not any(p.intersection(g).area > .5 * p.area for p in more)]
    if more and len(more) < 200:
        M = closed(unary_union([M, *more]), .0015)
        sheet.posts = more
    return faced(sheet, M), rows


def faced(sheet, M):
    """a stone facing, plaster or boards before the hatched core of a wall: where the pen of the walls draws one outline around both, the wall is all that is inside"""
    from shapely import linestrings
    from shapely.ops import polygonize
    R = rim(sheet, M) if len(sheet.lines) else {}
    if not R:
        return M
    L = sheet.lines[np.any(list(R.values()), axis=0)].reshape(-1, 2, 2)
    more = [q for q in polygonize(unary_union(linestrings(L))) if .7 * q.area < q.intersection(M).area < .995 * q.area]
    return closed(unary_union([M, *more]), .0015) if more else M


def hollow(sheet, M):
    """columns drawn as boxes and circles of their own among filled walls: outlines of the pen of the walls or a heavier one, around another pattern than theirs"""
    R = rim(sheet, M) if len(sheet.lines) else {}
    w = .95 * min((q[0] for q in R), default=0)
    if w <= 0:
        return []
    ok = np.array([sheet.role[k] not in NOT_WALL and not sheet.dash[k] and (sheet.styles[k].get("width") or 0) >= w for k in sheet.ls], bool)
    P, held = posts(sheet.lines[ok], M)
    # (what the pen of the walls draws and their hatch fills is a short piece of wall; a heavier pen draws the column over the hatch)
    fat = np.array([sheet.styles[k].get("width") or 0 for k in sheet.ls[ok]]) > 1.25 * w
    heavy = unary_union([g for i, j, g in rings(sheet.lines[ok]) if fat[i]] or [EMPTY]).buffer(.005)
    free = lambda g: heavy.contains(g) or g.intersection(M).area < .5 * g.area
    return [g for g in pillars(sheet, [q[2] for q in P if free(q[2])], held, w) if free(g)]


def long_edges(p):
    c = np.asarray(p.exterior.simplify(.002).coords)[:, :2]
    L = np.hypot(*(c[1:] - c[:-1]).T)
    return [(*c[i], *c[i + 1]) for i in range(len(L)) if L[i] > .4 * L.max()]


def columns(sheet, rows, M):
    """columns that were drawn as shapes of their own (another fill, a layer for columns, a full circle), also where they touch a wall"""
    use = [r for r in rows if r.get("use") and r["role"] != "column" and "score" in r]
    main = max(use, key=lambda r: r["score"], default=None)
    look = lambda f: (sheet.styles[f["style"]].get("layer"), sheet.styles[f["style"]].get("fill"), bool(f.get("hatch")))
    top = {(r["layer"], r["fill"], r["hatch"]) for r in use if r is main or r["run"] > 10}          # the looks that walls have
    out = [p for p in sheet.posts]
    for f in sheet.fills:
        role = sheet.role[f["style"]]
        if role in NOT_WALL or role != "column" and (look(f) in top or not f.get("circle") and (luma(sheet.styles[f["style"]].get("fill")) > .72 or not sheet.styles[f["style"]].get("fill"))):
            continue
        for p in polys(f["poly"]):
            if not .03 < p.area < 3.2 or sides(p)[0] < .15 or sides(p)[1] > 3.2:      # (its own sides: a door leaf in a turned wing is no column)
                continue
            box_ = p.minimum_rotated_rectangle
            if (p.area > .9 * box_.area or f.get("circle")) and (role == "column" or M.intersection(p).area > .9 * p.area) and not any(q.intersection(p).area > .5 * p.area for q in out):
                out.append(p)
    out += [p for p in mixed(sheet, use) if not any(q.intersection(p).area > .5 * p.area for q in out)]
    return out if len(out) < 400 else []


def disc(p):
    """round (or a polygon that stands for it), not the quarter of a disc, which fills its box just as much"""
    return 4 * math.pi * p.area > .88 * p.length ** 2


def sign(p, most=.5):
    """a filled triangle or a slice of a disc that touches nothing: an arrowhead, a black quarter of a level mark, half of a section mark; no part of a building looks like that"""
    if p.area > most or p.interiors:
        return False
    c = np.asarray(p.simplify(.004).exterior.coords)[:-1, :2]
    if len(c) == 3:
        return True
    if p.area > .9 * p.minimum_rotated_rectangle.area or disc(p):
        return False
    v = np.asarray(p.exterior.coords)[:-1, :2]
    d = np.hypot(*(v[:, None] - v[None]).transpose(2, 0, 1))
    i, j = np.unravel_index(d.argmax(), d.shape)
    for q in (*v, (v[i] + v[j]) / 2):                              # the tip of the slice, or the middle of the straight side of a half
        r = np.hypot(*(v - q).T)
        rim, tip = r > .97 * r.max(), r < .04 * r.max()
        if (rim | tip).all() and rim.sum() > 3:
            return True
    return False


def sides(p):
    c = p.minimum_rotated_rectangle.exterior.coords
    return sorted((math_dist(c[0], c[1]), math_dist(c[1], c[2])))


def mixed(sheet, use):
    """columns in the colour of the concrete walls that stand in walls of another colour: compact pieces that repeat, stand on the crossings of the axes,
    look like those that stand free, stick out of the wall"""
    if len({(r["layer"], r["fill"], r["hatch"]) for r in use}) < 2:
        return []
    G, out = [(Frame(d), v) for d, v in axes(sheet)], []
    grid = any(abs(a.u @ b.u) < .5 for a, _ in G for b, _ in G)
    solid = unary_union([p for r in use if not r["hatch"] for p in polys(r["geom"]) if compact(p)])
    for r in use:
        C = [dict(p=p, s=sides(p), c=np.array(p.centroid.coords[0])) for p in polys(r["geom"]) if compact(p) and sides(p)[1] < 2.6 * sides(p)[0]]
        rest = unary_union([q["geom"] for q in use if q is not r])
        for q in C:
            q["free"] = q["p"].distance(rest) > .02
        like = lambda a, b: abs(a["s"][0] - b["s"][0]) < .03 and abs(a["s"][1] - b["s"][1]) < .03
        for q in C:
            same = [o for o in C if o is not q and like(o, q)]
            on = [fr for fr, v in G if abs(fr.to(q["c"])[1] - v) < .3 * q["s"][0] + .02]
            vote = (len(same) >= 2) + (len(same) >= 4) + any(o["free"] for o in same)
            at = any(abs(a.u @ b.u) < .5 for a in on for b in on)
            if not at and (grid and not any(o["free"] for o in same) or r["hatch"] and not solid.is_empty and q["p"].distance(solid) < .03):
                continue                                          # a rest of wall beside a column: in a drawing with axes the columns stand on them; the solid one of two neighbours is the column
            vote += 2 * at
            if vote >= 2 and not q["free"]:                       # what stands free is judged later: it may be a pier between two windows
                out.append(q["p"])
    return out


def cluster(M, near=3.0):
    """the material that stands together as one building; what lies far off (legend, title block, key plan) is left out"""
    P = polys(M)
    if len(P) < 2:
        return M
    B = polys(unary_union([p.convex_hull.buffer(near) for p in P]))
    if len(B) < 2:
        return M
    w = [sum(p.area for p in P if b.contains(p.representative_point())) for b in B]
    i = int(np.argmax(w))
    return multi([p for p in P if B[i].contains(p.representative_point())])


# ------------------------------------------------------------------------------------------------ walls as two parallel lines
def merged(E, who, D, same=.0025, gap=.004):
    """collinear pieces put together: {direction number: [v, u0, u1] sorted by v}"""
    out = {}
    for k, (deg, _) in enumerate(D):
        e = E[who == k]
        if not len(e):
            continue
        fr = Frame(deg)
        A, B = fr.to(e[:, :2]), fr.to(e[:, 2:])
        v = (A[:, 1] + B[:, 1]) / 2
        lo, hi = np.minimum(A[:, 0], B[:, 0]), np.maximum(A[:, 0], B[:, 0])
        g = group(v, same)
        rows = []
        o = np.argsort(g, kind="stable")
        for idx in np.split(o, np.flatnonzero(np.diff(g[o])) + 1):
            c = float(np.average(v[idx], weights=hi[idx] - lo[idx] + 1e-6))
            rows += [(c, a, b) for a, b in join(np.stack([lo[idx], hi[idx]], 1).tolist(), gap)]
        out[k] = np.array(sorted(rows))
    return out


def line_strips(R, t_min=.06, t_max=.46, least=.12):
    """spaces between two neighbouring parallel lines. R [n, 3] rows (v, u0, u1) of one direction -> [(u0, u1, v0, v1, lines below, lines above)]"""
    out = []
    n = len(R)
    x = np.unique(np.round(R[:, 1:].ravel(), 4))
    x = x[np.r_[True, np.diff(x) > .002]]
    if len(x) < 2:
        return []
    cells = {}
    for a, b in zip(x[:-1], x[1:]):
        m = np.flatnonzero((R[:, 1] < (a + b) / 2) & (R[:, 2] > (a + b) / 2))
        v = R[m, 0]
        for i in range(len(m) - 1):
            t = v[i + 1] - v[i]
            if t_min <= t <= t_max:
                below = v[i] - v[i - 1] if i else 9.
                above = v[i + 2] - v[i + 1] if i + 2 < len(m) else 9.
                cells.setdefault((round(v[i], 3), round(v[i + 1], 3)), []).append((a, b, below, above))
    for (v0, v1), C in cells.items():
        C.sort()
        cur = None
        for a, b, p, q in C:
            if cur and a - cur[1] < .003:
                w0, w1 = cur[1] - cur[0], b - a
                cur[4], cur[5] = min(cur[4], p) if w1 > .1 else cur[4], min(cur[5], q) if w1 > .1 else cur[5]
                cur[1] = b
            else:
                if cur:
                    out.append(cur)
                cur = [a, b, v0, v1, p, q]
        if cur:
            out.append(cur)
    return [c for c in out if c[1] - c[0] >= least]


def of_lines(sheet, M=EMPTY, use=None, skip=None):
    """walls drawn as two lines. M: material that is known already; use: which lines may be walls; skip: areas without walls (stairs, lift cars).
    -> (material, notes)"""
    L = sheet.lines
    if not len(L):
        return EMPTY, []
    role = np.array([sheet.role[k] or "" for k in sheet.ls])
    wall = role == "wall"
    n = length(L)
    layered = n[wall].sum() > 25
    ok = wall if layered else np.array([r not in NOT_WALL for r in role]) & ~np.array([sheet.dash[k] for k in sheet.ls])
    if use is not None:
        ok &= use
    if skip is not None and not skip.is_empty and not layered:
        from shapely import contains_xy, prepare
        prepare(skip)
        ok &= ~(contains_xy(skip, L[:, 0], L[:, 1]) & contains_xy(skip, L[:, 2], L[:, 3]))
    pens = {}
    if not layered:                                              # without layers: the pen with the longest pairs, and heavier ones
        look = {}
        for k in np.unique(sheet.ls[ok]):
            t = sheet.styles[k]
            look.setdefault((round(t.get("width") or 0, 3), t.get("color")), []).append(k)
        for q, ks in look.items():
            m = ok & np.isin(sheet.ls, ks)
            pens[q] = (score(L[m]), m)
        if not pens:
            return EMPTY, []
        best = max(pens.values(), key=lambda v: v[0])[0]
        top = max((q for q in pens if pens[q][0] >= .35 * best), key=lambda q: (q[0], pens[q][0]))
        zone = box(L[:, [0, 2]].min() - 1, L[:, [1, 3]].min() - 1, L[:, [0, 2]].max() + 1, L[:, [1, 3]].max() + 1)
        light = lambda q, m: sheet.source == "vector" and .5 * top[0] < q[0] < .95 * top[0] and q[1] == top[1] and paired(sheet, (0, 0, m, np.zeros(len(L))), zone, EMPTY)      # partitions in a thinner pen that draws nothing else
        ok = np.any([m for q, (s, m) in pens.items() if q == top or q[0] >= top[0] * .95 and s > .15 * pens[top][0] or light(q, m)], axis=0)
    E = L[ok]
    if not len(E):
        return EMPTY, []
    every = L[~np.isin(role, list(NOT_WALL - {"window", "door"})) & ~sheet.dimline]
    turn = [((x, y), r) for x, y, r, a0, a1 in sheet.arcs if .4 < r < 1.5 and 50 < a1 - a0 < 130]
    G = network(E, M, layered, every, turn)
    P, held = posts(E, G)
    K = pillars(sheet, [g for _, _, g in P], held, .6 * top[0] if not layered and sheet.source == "vector" else 0.0) if len(P) < 300 else []
    left_ = np.ones(len(E), bool)
    for i, j, g in P:
        left_[i:j] = not any(g is k for k in K)
    sheet.no_posts = [g for g in [q[2] for q in P] + held if not any(g is k for k in K)]
    if not left_.all():
        G = network(E[left_], unary_union([M, *K]), layered, every, turn)      # a short bit of wall at a column counts
        G = through(G, K)
    P = K
    sheet.posts = sheet.posts + P
    G = unary_union([G, *P]) if P else G
    return G, [dict(layered=layered, pens={str(k): round(v[0], 1) for k, v in pens.items()}, area=G.area)]


def pens(sheet, M, zone):
    """looks (width, colour) of the pens that draw the outlines of the filled walls: {look: (share of the pen, share of the outline)}, and the lines of every look"""
    import shapely
    L, n = sheet.lines, length(sheet.lines)
    inside = shapely.contains_xy(zone, L[:, 0], L[:, 1]) & shapely.contains_xy(zone, L[:, 2], L[:, 3])
    G = shapely.linestrings(np.stack([L[:, :2], L[:, 2:]], 1))
    rim = M.boundary.buffer(.007)
    shapely.prepare(rim)
    on = np.zeros(len(L))
    near = np.flatnonzero(inside & shapely.intersects(G, rim))
    on[near] = shapely.length(shapely.intersection(G[near], rim))
    look = {}
    for k in np.unique(sheet.ls[inside]):
        if sheet.role[k] in NOT_WALL - {"window"} or sheet.dash[k]:
            continue
        t = sheet.styles[k]
        look.setdefault((round(t.get("width") or 0, 3), t.get("color"), *(["glass"] if sheet.role[k] == "window" else [])), []).append(k)
    out = {}
    for q, ks in look.items():
        m = inside & np.isin(sheet.ls, ks) & ~sheet.dimline
        out[q] = (float(on[m].sum() / max(1e-6, n[m].sum())), float(on[m].sum() / max(1e-6, M.length)), m, on)
        if any(sheet.role[k] == "wall" for k in ks):
            sheet.wall_looks = getattr(sheet, "wall_looks", set()) | {q}
    return out


def paired(sheet, look, zone, M, share=.85, least=8.0):
    """does this pen draw nothing but walls? Most of its lines are the two faces of strips as wide as a wall (short strokes, of letters perhaps, do not count)"""
    own, cover, m, on = look
    n = length(sheet.lines)
    m = m & (on < .8 * n) & (n > .22)
    if n[m].sum() < 2 * least or m.sum() > 3000:
        return False
    L, k = sheet.lines[m], n[m]                                   # quick look first: has each line another one beside it?
    u = (L[:, 2:] - L[:, :2]) / np.maximum(k, 1e-9)[:, None]
    c = (L[:, 2:] + L[:, :2]) / 2
    d = c[None] - c[:, None]
    off = np.abs(d[..., 0] * -u[:, None, 1] + d[..., 1] * u[:, None, 0])
    side = np.abs(d[..., 0] * u[:, None, 0] + d[..., 1] * u[:, None, 1]) < (k[:, None] + k[None]) / 2 - .5 * np.minimum(k[:, None], k[None])
    two = (np.abs(u[:, None, 0] * u[None, :, 1] - u[:, None, 1] * u[None, :, 0]) < .01) & (off > .04) & (off < .32) & side & (np.minimum(k[:, None], k[None]) > .3 * np.maximum(k[:, None], k[None]))
    if k[two.any(1)].sum() < share * k.sum():
        return False
    run = sum(t["u1"] - t["u0"] for p in polys(multi(faces(sheet.lines[m], zone, .36, M)), .0045) for t in strips(p, .045, .3) if t["u1"] - t["u0"] > 4 * (t["v1"] - t["v0"]))
    return run > least and 2 * run > .65 * n[m].sum()


def gaps_in_line(S, more=.03, least=.16):
    """the openings between two pieces of a thick wall: what is drawn there are windows and doors"""
    return [body(dict(deg=a["deg"], u0=a["f1"], u1=b["f0"], v0=min(a["v0"], b["v0"]) - more, v1=max(a["v1"], b["v1"]) + more)) for a in S for b in S
            if a is not b and a["t"] > least and abs(a["deg"] - b["deg"]) < .01 and .2 < b["f0"] - a["f1"] < 9
            and (max(abs(a["v0"] - b["v0"]), abs(a["v1"] - b["v1"])) < .04 or min(a["v1"], b["v1"]) - max(a["v0"], b["v0"]) > .8 * max(a["t"], b["t"]))]      # (one of them may have a facing)


def light(sheet, M, S, skip=None, dots=(), fronts=(), look=None, cars=(), steps=()):
    """walls without a filling in a drawing whose other walls are filled -> (white partitions, thin partitions: glass, boards; both as polygons).
    Two parallel lines of one pen; a white wall begins at a wall, a thin one has a wall, a door or another one at both ends.
    M: the filled walls, S: their straight pieces, skip: areas of stairs and lifts, dots: mullions, fronts: glass fronts at which a partition may end,
    look: function that finds the fronts: all of them for drawings with one pen for walls and fronts, look(True) only those with nothing before them,
    cars: of lifts; thin strips before them are the leaves of their doors, what touches them is the air in the shaft,
    steps: flights of stairs; beside a flight stands a wall, between two of them is the well"""
    from shapely import STRtree
    if not len(sheet.lines) or M.is_empty:
        return EMPTY, []
    zone = box(*M.bounds).buffer(.5, join_style=2)
    sheet.wall_looks = set()                                      # pens of layers with walls in their name
    P = pens(sheet, M, zone)
    wall = [q for q, (own, cover, m, on) in P.items() if cover > .08 and own > .3 and len(q) < 3]
    if not wall:                                                  # filled walls without an outline: any pen may draw the light ones
        use = {q for q in P if (q[0] == 0 or q[0] >= .8 * max(q[0] for q in P)) and len(q) < 3}
        more = {q for q in P if len(q) < 3 and paired(sheet, P[q], zone, M)}
        use |= more
        if more and look is not None and not len(fronts):
            fronts = look()
        hang = .24 if len(fronts) else .16
    else:
        w0, tone = min(q[0] for q in wall), np.mean([rgb(q[1]) for q in wall], 0)
        use = {q for q in P if len(q) < 3 and (q in wall or np.abs(rgb(q[1]) - tone).max() < .25 and q[0] >= .42 * w0)}
        hang = .24 if len(fronts) else .16
        fronts = look(True) if look is not None and not len(fronts) else fronts
    use |= sheet.wall_looks & set(P)
    n = length(sheet.lines)
    leafs, tips = [], []
    for cx, cy, r, a0, a1 in sheet.arcs:
        if .4 < r < 1.4 and 50 < a1 - a0 < 130:
            tips.append((cx, cy))
            for a in (a0, a1):
                q = np.radians(a)
                tips.append((cx + r * np.cos(q), cy + r * np.sin(q)))
                leafs.append(LineString([(cx, cy), tips[-1]]).buffer(.075, cap_style=2))
    bad = unary_union(gaps_in_line(S) + leafs + ([skip] if skip is not None else []))
    stair = unary_union([mitre(f, .35) for f in steps]) if len(steps) else EMPTY
    a = sheet.arcs
    a = a[(a[:, 2] < .16) & (a[:, 4] - a[:, 3] > 60) & (a[:, 4] - a[:, 3] < 120)] if len(a) else a
    t = np.radians((a[:, 3] + a[:, 4]) / 2) if len(a) else None
    corners = STRtree([Point(p) for p in a[:, :2] + a[:, 2:3] * np.stack([np.cos(t), np.sin(t)], 1)]) if len(a) else None      # rounded: basins, pans, furniture
    rows = []
    for q, (own, cover, m, on) in P.items():
        m = m & (on < .8 * n)
        if n[m].sum() < 2 or m.sum() > 3000:
            continue
        for p in polys(multi(faces(sheet.lines[m], zone, .36 if q in use else .13, M))):
            h = p.length / 4
            w = h - max(0.0, h * h - p.area) ** .5
            by = [f for f in steps if f.distance(p) < .05] if w > .1 else ()
            if p.area < .0045 or p.intersection(bad if len(by) != 1 or p.intersection(by[0]).area > .05 * p.area else bad.difference(stair)).area > .5 * p.area:
                continue
            if corners is not None and p.area < .6 and len(corners.query(p.buffer(.03), "intersects")) >= 2:
                continue
            if w >= .015 and not any(p.length < c.length and p.within(c.buffer(.65)) and (w < .08 or p.exterior.intersection(c.buffer(.015)).length > .3 and p.area / w < .85 * (c.length / 2 - c.area ** .5)) for c in cars):
                rows.append(dict(p=p, w=w, run=p.area / w, pen=q, main=q in use))
    if len(fronts):
        F = unary_union(list(fronts))
        rows = [r for r in rows if r["p"].intersection(F).area < .5 * r["p"].area]
    rows = panes(rows, M) if sheet.source == "vector" else rows   # (in a picture three lines are as often two that were read twice)
    if not rows:
        return EMPTY, []
    # beside each other: glazing, shelves, counters; a strip along a wall: a lining, a cupboard, a sill
    tree, fat = STRtree([r["p"] for r in rows]), mitre(M, .012)
    keep = []
    for i, r in enumerate(rows):
        near = [j for j in tree.query(r["p"].buffer(.01)) if j != i and (rows[j]["w"] > .045 or rows[j]["w"] > .5 * r["w"]) and stacked(r["p"], rows[j]["p"])] if r["run"] > .15 else []
        if near and max(rows[j]["run"] for j in near) > .45 * r["run"] or r["p"].exterior.intersection(fat).length > .28 * r["p"].length:
            continue
        keep.append(r)
    G = polys(closed(unary_union([r["p"] for r in keep if r["main"] and r["w"] >= .05]), .012))
    G = [p for p in G if strip_stats(p)[1] > .5 and strip_stats(p)[0] > .1]
    base, good = unary_union([M, *dots, *fronts]), []

    def grow(done):
        nonlocal G
        while True:
            hit = [p for p in G if p.distance(done) < .06]
            if not hit:
                return done
            G = [p for p in G if not any(p is h for h in hit)]
            good.extend(hit)
            done = unary_union([done, *hit])
    base = grow(base)
    glass = thin_ones([r for r in keep if not (r["main"] and r["w"] >= .05)], base, S, dots, np.array(tips).reshape(-1, 2), hang)
    if glass:
        base = grow(unary_union([base, *(body(t) for t in glass)]))
    # stretches between two doors stand alone: in line with a good one
    line = [s for p in good for s in strips(p, .04, .4)]
    for p in G:
        for s in strips(p, .04, .4):
            if s["u1"] - s["u0"] > .1 and any(abs(s["deg"] - t["deg"]) < .1 and abs(s["v0"] - t["v0"]) < .012 and abs(s["v1"] - t["v1"]) < .012 and max(t["u0"] - s["u1"], s["u0"] - t["u1"]) < 2.4 for t in line):
                good.append(p)
                break
    good = [p for p in good if strip_stats(p)[0] > .25 or p.area > .02]
    out = EMPTY
    if good:                                                      # led on to the wall they begin at
        g = closed(unary_union([M, *(mitre(p, .001) for p in good)]), .03).difference(M)
        out = multi([p for p in polys(opened(g, .01)) if any(p.intersects(q) for q in good)])
    return out, glass


def panes(rows, M):
    """three lines close together, two thin strips of one pen and one width side by side with nothing else beside them: one partition (a board on either side, a pane between two beads).
    Between the ends of two walls the same is a window"""
    from shapely import STRtree

    def window(p):
        L, w, deg, c = oriented(p)
        fr = Frame(deg)
        u0, u1, v0, v1 = fr.local(p)
        ends = []
        for a, b in ((u0 - .12, u0 - .005), (u1 + .005, u1 + .12)):      # (a frame may stand between them)
            g = [fr.local(q) for q in polys(fr.box(a, b, v0 - .5, v1 + .5).intersection(M))]
            ends.append(max((q[3] - q[2] for q in g if q[2] < v0 + .01 and q[3] > v1 - .01), default=0))
        return L < 2.2 and 1.5 * (v1 - v0) < min(ends) < .62      # (at the corner of two wings one end is the side of a wall; glass between thin partitions is one of them)
    I = [i for i, r in enumerate(rows) if r["w"] < .05 and r["run"] > .15]
    if len(I) < 2:
        return rows
    tree = STRtree([r["p"] for r in rows])
    by = {i: [j for j in tree.query(rows[i]["p"].buffer(.01)) if j != i and stacked(rows[i]["p"], rows[j]["p"])] for i in I}
    gone, out = set(), []
    for i in I:
        if len(by[i]) != 1 or i in gone:
            continue
        j = by[i][0]
        a, b = rows[i], rows[j]
        if by.get(j) == [i] and a["pen"] == b["pen"] and abs(a["w"] - b["w"]) < .012 and a["w"] + b["w"] < .085 and abs(a["run"] - b["run"]) < .1 * a["run"]:
            p = max(polys(closed(unary_union([a["p"], b["p"]]), .003)), key=lambda g: g.area)
            if not window(p):
                gone |= {i, j}
                out.append(dict(a, p=p, w=a["w"] + b["w"]))
    return [r for i, r in enumerate(rows) if i not in gone] + out


def thin_ones(rows, base, S, dots, tips, beside=.16):
    """thin double lines that stand between walls: glass partitions, boards. Both ends must be held by a wall, a door or another one of them.
    beside: how far a leaf may hang beside the partition"""
    from shapely import STRtree
    T = []
    by = {}
    for r in rows:
        by.setdefault(r["pen"], []).append(r["p"])
    for pen, P in by.items():                                      # posts cut glass walls into short pieces: joined first
        for p in polys(closed(unary_union(P), .035)):
            T += [dict(t, pen=pen) for t in strips(p, .012, .12) if t["u1"] - t["u0"] > .22]
    D = np.array([d.centroid.coords[0] for d in dots]).reshape(-1, 2)
    keep, front = [], []
    for t in T:
        fr, L = Frame(t["deg"]), t["u1"] - t["u0"]
        if len(D):                                                # between mullions: the glass of a front
            q = fr.to(D)
            if ((q[:, 0] > t["u0"] - .15) & (q[:, 0] < t["u1"] + .15) & (q[:, 1] > t["v0"] - .13) & (q[:, 1] < t["v1"] + .13)).sum() >= 2:
                front.append(t)
                continue
        side = False                                              # along a wall at the depth of a counter or a cupboard
        for w in S:
            if abs((w["deg"] - t["deg"] + 90) % 180 - 90) > .2:
                continue
            u0, u1, v0, v1 = fr.local(body(w))
            if min(u1, t["u1"]) - max(u0, t["u0"]) > .75 * L and (-.02 < t["v0"] - v1 < .78 or -.02 < v0 - t["v1"] < .78):
                side = True
        if not side:
            keep.append(t)
    # the last pane of a front has a mullion on one side only: no longer than the pane beside it, in line with it
    pane = lambda t, f: abs((f["deg"] - t["deg"] + 90) % 180 - 90) < .2 and abs(f["v0"] - t["v0"]) < .01 and abs(f["v1"] - t["v1"]) < .01 and max(f["u0"] - t["u1"], t["u0"] - f["u1"]) < .12 and t["u1"] - t["u0"] < f["u1"] - f["u0"] + .01
    T = [t for t in keep if not any(pane(t, f) for f in front)]
    if not T:
        return []
    B = [body(t) for t in T]
    tree = STRtree(B)
    ends = []                                                      # per strip and end: held by a wall or door | numbers of the strips that hold it
    for i, t in enumerate(T):
        fr, v = Frame(t["deg"]), (t["v0"] + t["v1"]) / 2
        row = []
        for u, k in ((t["u0"], -1), (t["u1"], 1)):
            e = fr.box(min(u, u + k * .06), max(u, u + k * .06), t["v0"], t["v1"])
            q = np.abs(fr.to(tips) - (u, v)) if len(tips) else np.zeros((0, 2))      # hinges and tips of leaves
            fix = e.intersects(base) or bool(((q[:, 0] < .16) & (q[:, 1] < beside) & (np.hypot(*q.T) < max(.16, beside))).any())
            row.append((fix, [j for j in tree.query(e) if j != i and B[j].intersects(e)]))
        ends.append(row)
    ok = np.ones(len(T), bool)
    while True:
        bad = [i for i in np.flatnonzero(ok) if not all(fix or any(ok[j] for j in js) for fix, js in ends[i])]
        if not bad:
            break
        ok[bad] = False
    # and one of those that hang together stands at a wall
    seen = {i for i in np.flatnonzero(ok) if any(fix for fix, _ in ends[i])}
    while True:
        more = {i for i in np.flatnonzero(ok) if i not in seen and any(j in seen for _, js in ends[i] for j in js)}
        if not more:
            break
        seen |= more
    return [T[i] for i in sorted(seen)]


def rings(E, most=40, eps=.003):
    """closed outlines that were drawn in one go: [(first, last + 1, Polygon)] of lines that follow each other"""
    out, i, n = [], 0, len(E)
    while i < n:
        j = i
        while j + 1 < n and j - i < most and abs(E[j + 1, 0] - E[j, 2]) < eps and abs(E[j + 1, 1] - E[j, 3]) < eps:
            j += 1
            if abs(E[j, 2] - E[i, 0]) < eps and abs(E[j, 3] - E[i, 1]) < eps:
                break
        if j - i >= 2 and abs(E[j, 2] - E[i, 0]) < eps and abs(E[j, 3] - E[i, 1]) < eps:
            g = Polygon(E[i:j + 1, :2])
            if g.is_valid and g.area > 1e-4:
                out.append((i, j + 1, g))
            i = j + 1
        else:
            i += 1
    return out


def posts(E, G):
    """boxes as large as columns: ([(first line, last + 1, polygon)], boxes in the wall). G: walls found with all lines: a box with wall all round it is a shaft,
    or a column in the corner of the walls"""
    out, held = [], []
    for i, j, g in rings(E):
        r = g.minimum_rotated_rectangle
        c = r.exterior.coords
        a, b = sorted((math_dist(c[0], c[1]), math_dist(c[1], c[2])))
        if .18 <= a and b <= 2.2 and b < 3.2 * a and a * b < 1.8 and g.area > .9 * r.area:
            rim = mitre(g, .05).difference(mitre(g, .015))
            if rim.intersection(G).area > .6 * rim.area:
                held.append(g)
                continue
            out.append((i, j, g))
    return out, held


def through(G, K):
    """walls run on behind a column that was drawn over them"""
    add = []
    S = strips(G, .06, .47) if K else []
    for k in K:
        near = [q for q in S if q["u1"] - q["u0"] > .15 and body(q).distance(k) < .02]
        for n, a in enumerate(near):
            fr = Frame(a["deg"])
            u0, u1, v0, v1 = fr.local(k)
            for b in near[n + 1:]:
                if abs((a["deg"] - b["deg"] + 90) % 180 - 90) > .3:
                    continue
                x0, x1, y0, y1 = fr.local(body(b))
                lo, hi = sorted(((a["u0"], a["u1"]), (x0, x1)))
                if abs(a["v0"] - y0) < .02 and abs(a["v1"] - y1) < .02 and hi[0] - lo[1] > .02 and lo[1] > u0 - .03 and hi[0] < u1 + .03:
                    add.append(fr.box(lo[1] - .002, hi[0] + .002, max(a["v0"], y0), min(a["v1"], y1)))
    return multi([unary_union([G, *add])]) if add else G


def axes(sheet, least=6.0):
    """the grid lines of the drawing: [(direction, v)] of long dashed or dash-dotted lines and of the lines of a grid layer"""
    from geom import directions
    L = sheet.lines
    if not len(L):
        return []
    n = length(L)
    m = np.array([sheet.dash[k] or sheet.role[k] == "grid" for k in sheet.ls], bool) | sheet.dimline & (n < 6)
    if n[m].sum() < 2 * least:
        return []
    D, who = directions(L[m], tol=.2, least=least)
    out = []
    for k, (deg, _) in enumerate(D):
        fr = Frame(deg)
        e, w = L[m][who == k], n[m][who == k]
        v = (fr.to(e[:, :2])[:, 1] + fr.to(e[:, 2:])[:, 1]) / 2
        g = group(v, .01)
        out += [(deg, float(np.average(v[g == j], weights=w[g == j] + 1e-6))) for j in range(g.max() + 1) if w[g == j].sum() > least]
    return out


def pillars(sheet, boxes, held=(), pen=0.0):
    """which hollow boxes and circles are columns: they repeat, stand in rows, at the crossings of the axes, with a cross inside; fixtures and grid bubbles do not.
    pen: circles of a thinner pen lie below the cut: seats of chairs, tables, trees"""
    X, L = [], sheet.lines
    for g in [*boxes, *held]:
        r = g.minimum_rotated_rectangle.exterior.coords
        a, b = sorted((math_dist(r[0], r[1]), math_dist(r[1], r[2])))
        X.append(dict(g=g, c=np.array(g.centroid.coords[0]), a=a, b=b, round=False, need=4 if any(g is h for h in held) else 2))
    for i, (x, y, r, a0, a1) in enumerate(sheet.arcs):
        if a1 - a0 > 350 and .1 <= r <= .7 and sheet.role[sheet.as_[i]] not in NOT_WALL and (sheet.styles[sheet.as_[i]].get("width") or 0) >= pen and not any(q["round"] and math_dist(q["c"], (x, y)) < .05 for q in X):
            X.append(dict(g=Point(x, y).buffer(r, 24), c=np.array([x, y]), a=2 * r, b=2 * r, round=True, need=2))
    if not X:
        return []
    G = [(Frame(d), v) for d, v in axes(sheet)]
    ends = np.vstack([L[:, :2], L[:, 2:]]) if len(L) else np.zeros((0, 2))
    out = []
    for q in X:
        c, g = q["c"], q["g"]
        like = [o for o in X if o is not q and o["round"] == q["round"] and abs(o["a"] - q["a"]) < .02 and abs(o["b"] - q["b"]) < .02]
        on = [fr for fr, v in G if abs(fr.to(c)[1] - v) < .06]
        vote = 2 if any(abs(p.u @ o.u) < .5 for p in on for o in on) else 0
        vote += (len(like) >= 2) + (len(like) >= 4)
        vote += any(abs(o["c"][0] - c[0]) < .05 for o in like) and any(abs(o["c"][1] - c[1]) < .05 for o in like)
        fat = g.buffer(-.02)
        if len(L) and not fat.is_empty:                           # diagonals inside
            m = np.hypot(*((L[:, :2] + L[:, 2:]) / 2 - c).T) < .1 * q["b"] + .02
            d = L[m]
            d = d[(length(d) > .7 * q["b"]) & (length(d) < (1.1 if q["round"] else 1.6) * q["b"])]      # (a cross that sticks out of a circle is the sign of a level)
            vote += 2 * (len({round(float(a) / 20) for a in angle180(d)}) >= 2) if len(d) >= 2 else 0
        if any(g.contains(Point(t["at"])) and len(t["s"].strip()) < 5 for t in sheet.texts):
            vote -= 5
        near = [a for a in sheet.arcs if math_dist(a[:2], c) < q["b"] and .02 < a[2] < .45 and not (q["round"] and math_dist(a[:2], c) < .05) and fat.contains(Point(a[0] + a[2] * np.cos(np.radians(a[3])), a[1] + a[2] * np.sin(np.radians(a[3]))))]
        vote -= 3 * (len(near) > 0)                                # a bowl inside
        if vote >= q["need"]:
            out.append(g)
    return out


def score(E):
    """length of neighbouring parallel pairs of one pen (m), short ones do not count"""
    E = E[length(E) > .25]
    if not len(E):
        return 0.0
    D, who = directions(E, tol=.3, least=.4)
    s = 0.0
    for k, R in merged(E, who, D).items():
        for u0, u1, v0, v1, p, q in line_strips(R):
            if u1 - u0 > 3 * (v1 - v0) and min(p, q) > .5 * (v1 - v0):
                s += u1 - u0
    return s


EPS = .004                  # half the width a line is given to close hair gaps (m)


def faces(E, zone, widest=.47, M=EMPTY):
    """areas between lines that are nowhere wider than `widest`, and the narrow arms of wider ones: what walls look like from inside"""
    ink = unary_union([LineString([e[:2], e[2:]]).buffer(EPS, cap_style=3) for e in E] + [M])
    out = []
    for p in polys(zone.difference(ink)):
        if p.area < 2e-4:
            continue
        r = p.length / 4 - (max(0, (p.length / 4) ** 2 - p.area)) ** .5          # mean width of a long shape
        core = EMPTY if r < .2 * widest and p.area < .05 else opened(p, widest / 2 - EPS)
        T = p if core.is_empty else p.difference(mitre(core, .002))
        for q in polys(T, 2e-4):
            if core.is_empty:
                out.append(mitre(q, EPS + 1e-4))
                continue
            for x in polys(opened(q, .012), 2e-4):               # what is left in the corner of a small step is a triangle, no wall
                if x.area > .1 or x.area > .62 * x.minimum_rotated_rectangle.area:
                    out.append(mitre(x, EPS + 1e-4))
    return out


def stacked(a, b, share=.6):
    """two thin areas that lie beside each other along their long sides"""
    if a.distance(b) > .01:
        return False
    e = a.boundary.intersection(b.buffer(.006, join_style=2))
    n = e.length
    return n > .3 and n > share * min(a.length, b.length) / 2 * .9


def in_line(P, good, L, swings_=()):
    """pieces that stand alone but in line with others of the same thickness, windows or a door drawn between them: numbers of those that are walls.
    P: polygons, good: numbers of the sure ones, L: all lines, swings_: [(hinge, radius)]"""
    from glass import across
    S = []
    for i, p in enumerate(P):
        if p.area > 1.2 and i not in good:
            continue
        L_, w, deg, c = oriented(p)
        if p.area > .9 * L_ * w and i not in good:                  # a box may be a short piece of a wall in either direction
            for d, x, y in ((deg, L_, w), ((deg + 90) % 180, w, L_)):
                u, v = Frame(d).to(np.array(c, float))
                S += [(i, dict(deg=d, u0=u - x / 2, u1=u + x / 2, v0=v - y / 2, v1=v + y / 2))] if .06 <= y <= .55 and x > .08 else []
        else:
            S += [(i, q) for q in strips(p, .06, .47) if q["u1"] - q["u0"] > .15 and (i in good or body(q).area > .4 * p.area)]
    up = {i: i for i in range(len(P))}

    def root(i):
        while up[i] != i:
            i = up[i]
        return i
    # rounded coordinates turn short pieces by a tenth of a degree: all are measured in the frame of the longest one of that direction
    main, lanes = [], []
    for i, q in sorted(S, key=lambda x: x[1]["u0"] - x[1]["u1"]):
        a = float(q["deg"]) % 180
        d = next((d for d in main if abs((d - a + 90) % 180 - 90) < .4), None)
        if d is None:
            d = a
            main.append(a)
        c = Frame(d).to(Frame(q["deg"]).back([[(q["u0"] + q["u1"]) / 2, (q["v0"] + q["v1"]) / 2]])[0])[1]
        t = (q["v1"] - q["v0"]) / 2
        if t > .045 and not any(o[0] == d and abs(o[1] - c + t) < .015 and abs(o[2] - c - t) < .015 for o in lanes):
            lanes.append((d, c - t, c + t))
    x0, y0, x1, y1 = L[:, [0, 2]].min(), L[:, [1, 3]].min(), L[:, [0, 2]].max(), L[:, [1, 3]].max()
    far = 2 * max(abs(x0), abs(x1), abs(y0), abs(y1))
    some = [i for i, p in enumerate(P) if i in good or p.area < 1.2]
    n = length(L)
    for d, v0, v1 in lanes:                                     # what fills the lane between two faces from edge to edge is a piece of that wall, whatever hangs on it
        fr = Frame(d)
        lane = fr.box(-far, far, v0, v1)
        A = []
        for i in some:
            if not P[i].intersects(lane):
                continue
            for g in polys(P[i].intersection(lane), 1e-3):
                u0, u1, w0, w1 = fr.local(g)
                if u1 - u0 < .08 or w1 - w0 < .9 * (v1 - v0):
                    continue
                k = .06 * (v1 - v0)
                part = [fr.local(x)[:2] for x in polys(fr.box(u0, u1, v0 + k, v1 - k).difference(g), 2e-5)]        # where it does not reach from face to face
                x = u0
                for a, b in join(part, 1e-3) + [(u1, u1)]:
                    if a - x > .08:
                        A.append((x, a, i))
                    x = max(x, b)
        if len(A) < 2 or max(b - a for a, b, _ in A) < .4:
            continue
        A.sort()
        v = fr.to((L[:, :2] + L[:, 2:]) / 2)[:, 1]
        m = L[(v > v0 - .06) & (v < v1 + .06) & (n > .05)]
        H = [(fr.to(c), r) for c, r in swings_]
        for (_, a1, i), (b0, _, j) in zip(A[:-1], A[1:]):
            g = b0 - a1
            if i == j or not .1 < g < 4.5 or root(i) == root(j):
                continue
            share, k, vs = across(m, fr, a1, b0, v0, v1, .02)
            hang = [r for (u, v), r in H if v0 - .15 < v < v1 + .15 and min(abs(u - a1), abs(u - b0)) < .15]
            if share > .8 and k > 1 and max(vs) - min(vs) > min(.045, .3 * (v1 - v0)) or any(abs(r - g) < .2 for r in hang) or len(hang) > 1 and abs(sum(hang[:2]) - g) < .25:
                up[root(i)] = root(j)
    C = {}
    for i in up:
        C.setdefault(root(i), []).append(i)
    return {i for q in C.values() if len(q) > 1 and (any(i in good for i in q) or len(q) > 2) for i in q}


def network(E, M=EMPTY, layered=False, every=None, swings_=()):
    """the thin areas between the lines E that hang together as walls do; every: all lines of the drawing, swings_: hinges and radii of its doors"""
    zone = box(E[:, [0, 2]].min() - 1, E[:, [1, 3]].min() - 1, E[:, [0, 2]].max() + 1, E[:, [1, 3]].max() + 1)
    F = faces(E, zone)
    if not F:
        return EMPTY
    rows = []
    for p in F:
        r = p.minimum_rotated_rectangle.exterior.coords
        a, b = sorted((math_dist(r[0], r[1]), math_dist(r[1], r[2])))
        h = p.length / 4
        w = h - max(0.0, h * h - p.area) ** .5                                    # mean width
        rows.append(dict(p=p, L=b, B=a, w=w, run=p.area / max(w, 1e-3)))
    from shapely import STRtree
    tree = STRtree([r["p"] for r in rows])
    small, side = [], []
    if not layered:
        # areas beside each other: glazing between jambs, linings, shelves, counters
        drop = set()
        near = {i: [j for j in tree.query(r["p"].buffer(.01)) if j != i and stacked(r["p"], rows[j]["p"])] for i, r in enumerate(rows)}
        peers = {i: [j for j in J if rows[j]["run"] > rows[i]["run"] / 2.2] for i, J in near.items()}
        for i, J in peers.items():
            if not J:
                continue
            if max(rows[j]["run"] for j in J) > 2.2 * rows[i]["run"]:             # a short thing beside a long wall
                drop.add(i)
            elif len(J) >= 2 or any(len(peers[j]) >= 2 for j in J):               # three and more side by side
                drop.add(i)
        small = [rows[i]["p"] for i in drop if rows[i]["p"].area < .4]
        side = [rows[i]["p"] for i in drop if rows[i]["w"] > .02]
    for r in rows:
        r["thin"] = r["w"] < .045
    rows = [r for i, r in enumerate(rows) if not r["thin"] and (layered or i not in drop)]
    if small and rows:                                                        # bits of a column or a lining inside the wall
        U = unary_union([r["p"] for r in rows]).buffer(.008, join_style=2)
        rows += [dict(p=q) for q in small if q.exterior.intersection(U).length > .6 * q.exterior.length]
    G = closed(unary_union([r["p"] for r in rows] + ([M] if not M.is_empty else [])), .006)
    # small things that stand alone are furniture; piers between windows hang together through the glazing lines
    H = polys(closed(unary_union([G, *side]), .006)) if side else polys(G)
    run = {}
    of = {}
    for i, p in enumerate(polys(G)):
        r = strip_stats(p)[0] or p.area / .3
        k = next((k for k, h in enumerate(H) if h.contains(p.representative_point())), -1 - i)
        of[i] = k
        run[k] = run.get(k, 0) + r
    size = {k: max(h.bounds[2] - h.bounds[0], h.bounds[3] - h.bounds[1]) for k, h in enumerate(H)}
    P = polys(G)
    good = {i for i, p in enumerate(P) if layered and p.area > .01 or not M.is_empty and p.intersects(M) or run[of[i]] > 2.4 and size.get(of[i], 9) > 1.6}
    if every is not None and len(good) < len(P):
        good |= in_line(P, good, every, swings_)
    return multi([P[i] for i in sorted(good)])


def math_dist(a, b):
    return ((a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2) ** .5
