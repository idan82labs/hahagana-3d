"""PDF pages with vectors -> drawing/1.

MuPDF interprets the page (forms, rotation, optional content, graphics states); here its list of painted paths becomes
lines, arcs, fills and text as they are seen: cut to their clip paths, without what later fills cover."""
import math
import warnings

import numpy as np
import shapely

import curves
import hatch
import parts
import shapes
import words
from drawing import Drawing, luma

with warnings.catch_warnings():
    warnings.simplefilter("ignore")
    import pymupdf

pymupdf.TOOLS.mupdf_display_errors(False)
pymupdf.TOOLS.mupdf_display_warnings(False)

TOL = .02                  # points: what counts as the same place on paper
HAIR = .45                 # points: a filled strip thinner than this is a drawn line


def open_pdf(path):
    return pymupdf.open(str(path))


def read_sheet(path, number, opt):
    """one page of a file -> its drawings"""
    doc = open_pdf(path)
    page = doc[number - 1]
    shown = page.rotation // 90 % 4                       # MuPDF gives paths and glyphs of the page before it is turned
    page.set_rotation(0)
    D = read_page(page, f"{path.name}#{number}")
    import outlines
    note = outlines.read(page, D, opt)
    if note:
        D.meta["outlines"] = note
    if page.get_image_info():
        import raster
        how, im, z = raster.on_page(page, D, opt)
        D.meta["pictures"] = how
        if how == "whole":
            return _scanned(page, D, im, z, shown, opt)
    D = D.turned(-shown)
    turn = D.upright()                                    # a sheet that lies on its side is put upright
    D = D.turned(turn)
    D.meta["turn"] = 90 * turn
    page.set_rotation((90 * (shown - turn)) % 360)        # so the picture has the same corners
    D.meta["page_size"] = [round(page.rect.width, 3), round(page.rect.height, 3)]
    D.meta["outline"] = " | ".join(t[1] for t in doc.get_toc() if t[2] == number)
    out = parts.split(D)
    for q in out:
        q.picture = lambda f, k, q=q: _picture(page, q, f, k)
    return out


def _scanned(page, V, im, z, shown, opt):
    """a page that is one scan -> its drawings, in points of the straightened paper"""
    import raster
    im = np.ascontiguousarray(np.rot90(im, -shown))
    D, im = raster.read_picture(im, V.sheet, opt, 1 / z)
    D.meta["paper"], D.meta["pictures"] = True, "whole"
    D.meta["page_size"] = [round(v, 2) for v in D.size]
    return raster.pictured(parts.split(D), D, im)


def _picture(page, D, f, k):
    x, y = D.origin
    H = page.rect.height
    clip = pymupdf.Rect(x, H - y - D.size[1], x + D.size[0], H - y)
    pix = page.get_pixmap(matrix=pymupdf.Matrix(k, k), clip=clip & page.rect, alpha=False)
    if clip in page.rect:
        return pix.save(f)
    # a drawing whose margin goes over the edge of the paper: white there, or the picture would lie beside its lines
    import cv2
    out = np.full((round(clip.height * k), round(clip.width * k), 3), 255, np.uint8)
    im = np.frombuffer(pix.samples, np.uint8).reshape(pix.h, pix.w, -1)[:, :, 2::-1]
    a, b = max(0, pix.y - round(clip.y0 * k)), max(0, pix.x - round(clip.x0 * k))
    im = im[:out.shape[0] - a, :out.shape[1] - b]
    out[a:a + im.shape[0], b:b + im.shape[1]] = im
    cv2.imwrite(str(f), out)


def _dash(s):
    if not s or s.startswith("[]"):
        return None
    try:
        v = [round(float(x), 3) for x in s[s.index("[") + 1:s.index("]")].split()]
    except ValueError:
        return None
    return v if any(v) else None


def _path(items):
    """items of a path -> subpaths, each a list of ('l', p, q) and ('c', p, a, b, q)"""
    subs, cur, last = [], [], None
    for it in items:
        k = it[0]
        if k == "l" or k == "c":
            if last is None or abs(it[1][0] - last[0]) > 1e-3 or abs(it[1][1] - last[1]) > 1e-3:
                cur = []
                subs.append(cur)
            cur.append(it)
            last = it[-1]
            continue
        if k == "re":
            x0, y0, x1, y1 = it[1]
            q = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
        else:                                             # 'qu': ul, ur, ll, lr
            u = it[1]
            q = [tuple(u[0]), tuple(u[1]), tuple(u[3]), tuple(u[2])]
        subs.append([("l", q[i], q[(i + 1) % 4]) for i in range(4)])
        cur, last = [], None
    return subs


def _ring(sub):
    pts = [sub[0][1]]
    for it in sub:
        if it[0] == "l":
            pts.append(it[2])
        else:
            pts.extend(curves.flatten(np.array(it[1:]), TOL).tolist())
    return pts


class _Clips:
    """the stack of clip paths and groups of the page: every painted thing gets the number of its clip"""

    def __init__(self, page_box):
        self.all = [(page_box, None)]                     # (box, polygon or None = the box itself)
        self.stack = []                                   # (level, number of the clip, see-through?)

    def state(self, level):
        while self.stack and self.stack[-1][0] >= level:
            self.stack.pop()
        return self.stack[-1][1:] if self.stack else (0, False)

    def push(self, d):
        num, glass = self.state(d["level"])
        if d["type"] == "group":
            glass = glass or d.get("opacity", 1) < .95 or d.get("blendmode", "Normal") not in ("Normal", None)
            self.stack.append((d["level"], num, glass))
            return
        old, shape = self.all[num]
        s = d.get("scissor") or (0, 0, 0, 0)
        b = (max(old[0], s[0]), max(old[1], s[1]), min(old[2], s[2]), min(old[3], s[3]))
        items = d.get("items") or ()
        if not (len(items) == 1 and items[0][0] == "re"):
            subs = _path(items)
            if subs and not _is_box(subs):
                g = shapes.unary_union(shapes.ring_polygons([_ring(q) for q in subs], d.get("even_odd")))
                shape = g if shape is None else shape.intersection(g)
        self.all.append((b, shape))
        self.stack.append((d["level"], len(self.all) - 1, glass))


def _is_box(subs):
    if len(subs) != 1 or len(subs[0]) not in (3, 4) or any(i[0] != "l" for i in subs[0]):
        return False
    return all(abs(i[1][0] - i[2][0]) < 1e-3 or abs(i[1][1] - i[2][1]) < 1e-3 for i in subs[0])


def read_page(page, sheet):
    """-> Drawing of the whole page (scale, floors and parts are found later)"""
    W, H = page.rect.width, page.rect.height
    D = Drawing(sheet, "vector", (W, H))
    clips = _Clips((0.0, 0.0, W, H))
    L, Ls, Lc, Lq = [], [], [], []                        # lines: ends, style, clip, order
    C, Cs, Cc, Cq = [], [], [], []                        # curves
    F = []                                                # fills: rings, style, clip, order, opaque
    order = 0
    for d in page.get_cdrawings(extended=True):
        ty = d["type"]
        if ty in ("clip", "group"):
            clips.push(d)
            continue
        order += 1
        num, glass = clips.state(d["level"])
        b = clips.all[num][0]
        r = d["rect"]
        if r[0] > b[2] or r[2] < b[0] or r[1] > b[3] or r[3] < b[1] or b[0] >= b[2] or b[1] >= b[3]:
            continue
        subs = _path(d["items"])
        layer = d.get("layer") or ""
        if "f" in ty and d.get("fill") is not None and (d.get("fill_opacity") is None or d["fill_opacity"] > .03):
            F.append(([_ring(q) for q in subs], d.get("even_odd"), D.style(layer, 0, None, d["fill"]), num, order,
                      not glass and (d.get("fill_opacity") or 1) > .95))
        if "s" in ty and d.get("color") is not None and (d.get("stroke_opacity") is None or d["stroke_opacity"] > .03):
            st = D.style(layer, d.get("width") or 0, d["color"], None, _dash(d.get("dashes")))
            for q in subs:
                for it in q:
                    if it[0] == "l":
                        L.append((*it[1], *it[2]))
                        Ls.append(st), Lc.append(num), Lq.append(order)
                    else:
                        C.append(it[1:])
                        Cs.append(st), Cc.append(num), Cq.append(order)
                if d.get("closePath") and q and (abs(q[0][1][0] - q[-1][-1][0]) > 1e-3 or abs(q[0][1][1] - q[-1][-1][1]) > 1e-3):
                    L.append((*q[-1][-1], *q[0][1]))
                    Ls.append(st), Lc.append(num), Lq.append(order)

    boxes = np.array([c[0] for c in clips.all], float)
    L = np.array(L, float).reshape(-1, 4)
    Ls, Lc, Lq = np.array(Ls, int), np.array(Lc, int), np.array(Lq, int)
    arcs, aseq = [], []
    if C:                                                 # ---- curves: arcs, straight ones, free ones (as short lines)
        P = np.array(C, float).reshape(-1, 4, 2)
        Cs, Cc, Cq = np.array(Cs, int), np.array(Cc, int), np.array(Cq, int)
        kind, A = curves.bezier_arcs(P, TOL)
        add = [np.concatenate([P[kind == 2, 0], P[kind == 2, 3]], 1)]
        who = [np.nonzero(kind == 2)[0]]
        for i in np.nonzero(kind == 0)[0].tolist():
            q = np.vstack([P[i, :1], curves.flatten(P[i], TOL)])
            add.append(np.concatenate([q[:-1], q[1:]], 1))
            who.append(np.full(len(q) - 1, i))
        who = np.concatenate(who).astype(int)
        L = np.concatenate([L, *add])
        Ls, Lc, Lq = np.concatenate([Ls, Cs[who]]), np.concatenate([Lc, Cc[who]]), np.concatenate([Lq, Cq[who]])
        for i in np.nonzero(kind == 1)[0].tolist():
            for a in _clip_arc(A[i], clips.all[Cc[i]]):
                arcs.append((*a, int(Cs[i])))
                aseq.append(int(Cq[i]))
    # ---- lines: cut to the clips
    ok = np.hypot(L[:, 2] - L[:, 0], L[:, 3] - L[:, 1]) > 1e-4
    L, Ls, Lc, Lq = L[ok], Ls[ok], Lc[ok], Lq[ok]
    if len(L):
        L, ok = shapes.clip_lines(L, boxes[Lc])
        L, Ls, Lc, Lq = L[ok], Ls[ok], Lc[ok], Lq[ok]
        for num in np.unique(Lc).tolist():
            g = clips.all[num][1]
            if g is not None:
                L, Ls, Lc, Lq = _cut(L, Ls, Lc, Lq, num, g)
    # ---- fills
    fills, thin = [], []
    for rings, eo, st, num, o, solid in F:
        b, g = clips.all[num]
        for p in shapes.ring_polygons(rings, eo):
            x0, y0, x1, y1 = p.bounds
            if x0 < b[0] - TOL or y0 < b[1] - TOL or x1 > b[2] + TOL or y1 > b[3] + TOL:
                p = p.intersection(shapes.box(*b))
            if g is not None and not p.is_empty and not g.contains(p):
                p = p.intersection(g)
            for q in shapes.parts(p):
                t = shapes.thin_line(q, HAIR)
                if t:
                    s = D.styles[st]
                    thin.append((t[:4], D.style(s["layer"], t[4], s["fill"]), o))
                elif q.area > 1e-4:
                    fills.append([q, st, o, solid])
    if thin:
        L = np.concatenate([L, np.array([t[0] for t in thin])])
        Ls, Lq = np.concatenate([Ls, [t[1] for t in thin]]).astype(int), np.concatenate([Lq, [t[2] for t in thin]]).astype(int)
    # ---- what later fills cover is not seen
    covers = [f for f in fills if f[3] and f[0].area > 1]
    L, src = shapes.hide_lines(L, Lq, [f[0] for f in covers], [f[2] for f in covers])
    Ls = Ls[src] if len(L) else Ls[:0]
    fills = _seen(fills, D)
    keep, areas = hatch.find(L, Ls, [q["width"] for q in D.styles], max(W, H))
    L, Ls = L[keep], Ls[keep]
    for p, st, solid, ang, gap in areas:
        q = D.styles[st]
        fills.append([p, D.style(q["layer"], 0, None, q["color"]), 1 << 30, False, None if solid else [[round(-ang % 180, 2), round(gap, 4)]]])
    keep, more = curves.lines_to_arcs(L, Ls, TOL, max(W, H) * .02)
    L, Ls = L[keep], Ls[keep]
    arcs = [a for a, o in zip(arcs, aseq) if not _arc_hidden(a, o, covers)] + more
    arcs = curves.merge_arcs(arcs, TOL)
    # ---- y up
    D.lines = [(a, H - b, c, H - e, s) for (a, b, c, e), s in zip(L.tolist(), Ls.tolist())]
    D.arcs = [(x, H - y, r, (-b) % 360, (-b) % 360 + b - a, s) if b - a < 360 else (x, H - y, r, 0.0, 360.0, s) for x, y, r, a, b, s in arcs]
    for p, st, _, _, *more in fills:
        f = {"rings": shapes.rings_of(shapely.transform(p, lambda a: np.stack([a[:, 0], H - a[:, 1]], 1))), "style": st}
        if more and more[0]:
            f["hatch"], f["strokes"] = True, more[0]
        rings = f["rings"]
        c = shapes.as_circle(rings[0], TOL * 2) if len(rings) == 1 else None
        if c:
            f["circle"] = c
        D.fills.append(f)
    D.texts = read_text(page, D, covers)
    return D


def _cut(L, Ls, Lc, Lq, num, g):
    """lines of clip `num` cut to the polygon g"""
    i = np.nonzero(Lc == num)[0]
    G = shapely.linestrings(L[i].reshape(-1, 2, 2))
    shapely.prepare(g)
    inside = shapely.contains_properly(g, G)
    rest = i[~inside]
    keep = np.ones(len(L), bool)
    keep[rest] = False
    new, who = [], []
    X = shapely.intersection(G[~inside], g)
    for k, q in zip(rest.tolist(), X.tolist()):
        for s in ([q] if q.geom_type == "LineString" else getattr(q, "geoms", ())):
            if s.geom_type == "LineString" and s.length > 1e-3:
                new.append((*s.coords[0], *s.coords[-1]))
                who.append(k)
    k = np.nonzero(keep)[0]
    src = np.concatenate([k, np.array(who, int)])
    return np.concatenate([L[k], np.array(new, float).reshape(-1, 4)]), Ls[src], Lc[src], Lq[src]


def _clip_arc(a, clip):
    """an arc cut to its clip (box, polygon) -> arcs"""
    cx, cy, r, a0, a1 = (float(v) for v in a)
    b, g = clip
    if g is None and cx - r >= b[0] and cx + r <= b[2] and cy - r >= b[1] and cy + r <= b[3]:
        return [(cx, cy, r, a0, a1)]
    n = max(8, int((a1 - a0) / 2))
    t = np.linspace(a0, a1, n + 1)
    m = np.radians((t[:-1] + t[1:]) / 2)
    x, y = cx + r * np.cos(m), cy + r * np.sin(m)
    ok = (x >= b[0] - TOL) & (x <= b[2] + TOL) & (y >= b[1] - TOL) & (y <= b[3] + TOL)
    if g is not None:
        ok &= shapely.contains_xy(g, x, y)
    if ok.all():
        return [(cx, cy, r, a0, a1)]
    out, i = [], 0
    while i < n:
        if ok[i]:
            j = i
            while j < n and ok[j]:
                j += 1
            out.append((cx, cy, r, float(t[i]), float(t[j])))
            i = j
        i += 1
    return out


def _arc_hidden(a, o, covers):
    cx, cy, r, a0, a1, _ = a
    t = np.radians(np.linspace(a0, a1, 7)[1:-1])
    P = np.stack([cx + r * np.cos(t), cy + r * np.sin(t)], 1)
    for p, _, q, _ in covers:
        if q > o:
            b = p.bounds
            if b[0] <= P[:, 0].min() and b[2] >= P[:, 0].max() and b[1] <= P[:, 1].min() and b[3] >= P[:, 1].max() and shapely.contains_xy(p, P).all():
                return True
    return False


def _seen(fills, D):
    """dark fills lose what later lighter fills cover (a door opening painted over a wall); light ones stay whole"""
    if not fills:
        return fills
    G = np.array([f[0] for f in fills], object)
    tree = shapely.STRtree(G)
    out = []
    lum = [luma(D.styles[f[1]]["fill"]) for f in fills]
    a, b = tree.query(G, predicate="intersects")
    hit = {}
    for i, j in zip(a.tolist(), b.tolist()):
        if fills[j][2] > fills[i][2] and fills[j][3] and D.styles[fills[j][1]]["fill"] != D.styles[fills[i][1]]["fill"]:
            hit.setdefault(i, []).append(j)
    for i, f in enumerate(fills):
        js = hit.get(i)
        if not js or lum[i] > .8:
            if js and any(G[j].contains(G[i]) for j in js):
                continue                                  # nothing of it is seen
            out.append(f)
            continue
        p = shapely.difference(G[i], shapely.union_all(G[js]))
        out += [[q, *f[1:]] for q in shapes.parts(p) if q.area > 1e-3 and 2 * q.area / q.length > .05]
    return out


def _visible_glyphs(page):
    """{(code, x, y)} of the glyphs inside the page and its clip paths"""
    out = set()
    for b in page.get_text("rawdict", flags=pymupdf.TEXT_MEDIABOX_CLIP)["blocks"]:
        for ln in b.get("lines", ()):
            for s in ln["spans"]:
                for c in s["chars"]:
                    out.add((round(c["origin"][0], 1), round(c["origin"][1], 1)))
    return out


def read_text(page, D, covers=()):
    H = page.rect.height
    glyphs = []
    seen = _visible_glyphs(page)
    for s in page.get_texttrace():
        if s.get("opacity", 1) < .03 or s.get("type") == 3 and D.source == "vector":
            continue                                      # invisible text lies over scans (see raster.py)
        dx, dy = s["dir"]
        size = s["size"]
        rot = float(np.degrees(np.arctan2(-dy, dx)))
        c, q = abs(dx), abs(dy)
        st = D.style(s.get("layer") or "", 0, None, s.get("color"))
        for ch in s["chars"]:
            u, _, (x, y), b = ch[0], ch[1], ch[2], ch[3]
            if ch[1] == -1 and glyphs and u > 0 and math.hypot(glyphs[-1]["x"] - x, glyphs[-1]["y"] - H + y) < 1.5 * size:
                glyphs[-1]["c"] += chr(u)                 # second letter of a ligature
                continue
            if (round(x, 1), round(y, 1)) not in seen:
                continue
            w = (b[2] - b[0] - size * q) / c if c > q else (b[3] - b[1] - size * c) / q
            glyphs.append({"c": chr(u) if u > 0 else "\ufffd", "x": x, "y": H - y, "rot": rot, "w": max(0.0, w), "size": size,
                           "layer": s.get("layer") or None, "style": st})
    return words.assemble(glyphs)
