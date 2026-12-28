"""A small drawing kit for the test drawings: a list of entities on layers, written as a plotted PDF or as a DXF file.

Entities stand in metres (drawings of the building) or millimetres (the sheet itself).  The PDF writer works like the plot driver of a CAD
program: whole numbers at 1200 dpi, one stroke for every line, solid hatches as fills, pattern hatches as single lines, text with embedded
fonts whose glyphs stand in the order seen on paper (Hebrew runs reversed), numbers and words as text objects of their own.
The DXF writer gives real entities: LINE, LWPOLYLINE, ARC, CIRCLE, ELLIPSE, HATCH, TEXT, INSERT, DIMENSION; units mm.
"""
import math, re
import numpy as np
from shapely import affinity
from shapely.geometry import LineString, Polygon
from shapely.ops import unary_union

GREY = lambda v: (v, v, v)
K = GREY(0)
# layer: pen in mm, colour, dashes in mm, colour number and line type in DXF
LAYERS = {
    "S-CONC": (.50, K, None, 7), "S-CONC-PATT": (.05, GREY(.55), None, 8), "A-WALL-EXT": (.50, K, None, 7), "A-WALL-EXT-PATT": (.09, GREY(.30), None, 8), "A-WALL": (.35, K, None, 7), "A-WALL-PATT": (.05, GREY(.80), None, 9),
    "A-PART": (.25, K, None, 4), "A-GLAZ": (.18, (0, .25, .60), None, 5), "A-GLAZ-MULL": (.25, K, None, 5), "A-DOOR": (.25, K, None, 3), "A-DOOR-SWING": (.13, GREY(.2), None, 3), "A-DOOR-TAG": (.13, GREY(.2), None, 3),
    "A-STRS": (.18, K, None, 2), "A-STRS-HIDN": (.13, GREY(.35), (1.2, .8), 2), "A-LIFT": (.18, K, None, 2), "P-SANR": (.18, (0, .20, .55), None, 5), "A-FLOR-PATT": (.05, (.55, .65, .75), None, 9), "I-FURN": (.13, GREY(.45), None, 8),
    "S-GRID": (.13, (.80, 0, 0), (6, 1, 1, 1), 1), "S-GRID-IDEN": (.25, (.80, 0, 0), None, 1), "A-DIMS": (.13, (0, .32, .12), None, 3), "A-ROOM-NAME": (.13, K, None, 7), "A-ROOM-AREA": (.13, (.45, 0, .45), None, 6), "A-ANNO": (.18, K, None, 7), "A-ANNO-SECT": (.70, K, (8, 2, 1.5, 2), 1),
    "A-OVHD": (.13, GREY(.25), (2, 1.2), 8), "S-COLS": (.35, K, None, 7), "S-COLS-PATT": (.05, GREY(.12), None, 7), "A-ROOF": (.25, K, None, 7), "A-ROOF-FINE": (.09, GREY(.45), None, 8), "A-REVC": (.35, (.85, 0, 0), None, 1), "F-PROT": (.18, (.85, 0, 0), None, 1), "M-EQPM": (.18, (.25, .25, .25), None, 8),
    "C-PROP": (.70, (.70, 0, .5), (9, 2, 1.5, 2, 1.5, 2), 6), "C-ROAD": (.25, GREY(.25), None, 8), "C-NEIG": (.18, GREY(.45), (2.5, 1.2), 8), "L-PLNT": (.13, (.15, .45, .15), None, 3), "C-GRID": (.13, GREY(.5), None, 8), "SHEET": (.50, K, None, 7), "SHEET-FINE": (.18, K, None, 7),
    "A-ELEV": (.18, K, None, 7), "A-ELEV-HEVY": (.50, K, None, 7), "A-ELEV-FINE": (.09, GREY(.35), None, 8), "A-GRND": (.70, K, None, 7),
}
DIR = "/usr/share/fonts/truetype/liberation/"
FONTS = dict(sans="LiberationSans-Regular.ttf", bold="LiberationSans-Bold.ttf", serif="LiberationSerif-Bold.ttf", ital="LiberationSans-Italic.ttf")


def runs(s):
    """a line of text as the plot driver writes it: pieces of one direction, from left to right as seen on paper (numbers and Latin words keep their order, Hebrew runs are reversed)"""
    tok = [[t, "R" if "\u0590" <= t[0] <= "\u05ff" else "L" if t[0].isalpha() else "N" if any(c.isdigit() for c in t) else " "] for t in re.findall(r"[\u0590-\u05ff]+(?:[\"'][\u0590-\u05ff]+)*|[A-Za-z][A-Za-z.]*|[+±-]?\d+(?:[.,:/x-]\d+)*[%²]?|.", s)]
    strong = [k for _, k in tok if k in "RL"]
    if "R" not in strong: return [s]
    last = None
    for q in tok:                                                  # a number after a Latin word belongs to it, a gap between two Latin words too
        if q[1] == "N" and last == "L": q[1] = "L"
        last = q[1] if q[1] in "RL" else last
    for i, q in enumerate(tok):
        if q[1] == " " and 0 < i < len(tok) - 1 and tok[i - 1][1] == tok[i + 1][1] == "L": q[1] = "L"
    flip = str.maketrans("()[]<>", ")(][><")
    def rtl(t):
        out = []
        for w, k in reversed(t):
            v = w if k in "LN" else w[::-1].translate(flip)
            if out and (out[-1][1] == "L") == (k == "L") and k != "N" and out[-1][1] != "N": out[-1][0] = (v + out[-1][0]) if k == "L" else out[-1][0] + v
            else: out.append([v, k])
        return [w for w, _ in out]
    if strong[0] == "R": return rtl(tok)
    a, b = min(i for i, q in enumerate(tok) if q[1] == "R"), max(i for i, q in enumerate(tok) if q[1] == "R"); join = lambda t: "".join(w for w, _ in t); tail = tok[b + 1:]; n = 0
    while n < len(tail) and tail[n][1] in " N": n += 1             # numbers behind the Hebrew words belong to them
    return [t for t in (join(tok[:a]), *rtl(tok[a:b + 1 + n]), join(tail[n:])) if t]


class T:
    """turn, scale, mirror, move: p -> o + (a c; b d) p"""
    def __init__(s, a=1., b=0., c=0., d=1., e=0., f=0.): s.m = (a, b, c, d, e, f)
    @staticmethod
    def of(p=(0, 0), rot=0., sx=1., sy=1.): c, q = math.cos(math.radians(rot)), math.sin(math.radians(rot)); return T(c * sx, q * sx, -q * sy, c * sy, p[0], p[1])
    def __call__(s, p): a, b, c, d, e, f = s.m; return (a * p[0] + c * p[1] + e, b * p[0] + d * p[1] + f)
    def __mul__(s, o): a, b, c, d, e, f = s.m; A, B, C, D, E, F = o.m; return T(a * A + c * B, b * A + d * B, a * C + c * D, b * C + d * D, a * E + c * F + e, b * E + d * F + f)
    scale = property(lambda s: math.hypot(s.m[0], s.m[1])); rot = property(lambda s: math.degrees(math.atan2(s.m[1], s.m[0]))); flip = property(lambda s: s.m[0] * s.m[3] - s.m[1] * s.m[2] < 0)


class Dwg:
    """a drawing: entities in the order in which they were put in"""
    def __init__(s): s.e, s.dims = [], []
    def line(s, L, *p, close=False): s.e.append(("line", L, [(float(q[0]), float(q[1])) for q in p], close)); return s
    def rect(s, L, x0, y0, x1, y1): return s.line(L, (x0, y0), (x1, y0), (x1, y1), (x0, y1), close=True)
    def arc(s, L, c, r, a0, a1): s.e.append(("arc", L, tuple(c), r, a0, a1)); return s
    def circle(s, L, c, r): s.e.append(("arc", L, tuple(c), r, 0, 360)); return s
    def ell(s, L, c, rx, ry, rot=0): s.e.append(("ell", L, tuple(c), rx, ry, rot)); return s
    def text(s, L, p, t, h=2.5, rot=0, al="m", font="sans"): s.e.append(("text", L, tuple(p), str(t), h, rot, al, font)); return s
    def ins(s, L, block, p, rot=0, sx=1, sy=1): s.e.append(("ins", L, block, tuple(p), rot, sx, sy)); return s

    def fill(s, L, g, col=None):
        """solid hatch: a shapely area or a list of points"""
        g = Polygon(g) if isinstance(g, (list, tuple)) else g
        for q in getattr(g, "geoms", [g]):
            if q.geom_type == "Polygon" and q.area > 1e-6: s.e.append(("fill", L, [list(r.coords)[:-1] for r in (q.exterior, *q.interiors)], col))
        return s

    def outline(s, L, g):
        """the edges of an area as single lines, as they are left after trimming"""
        for q in getattr(g, "geoms", [g]):
            if q.geom_type != "Polygon": continue
            for r in (q.exterior, *q.interiors):
                c = [p for p in Polygon(r).simplify(1e-4).exterior.coords]
                for a, b in zip(c, c[1:]): s.line(L, a, b)
        return s

    def hatch(s, L, g, step, angle, name="ANSI31"): s.e.append(("hatch", L, g, step, angle, name)); return s

    def dim(s, a, b, at, ang=0, ext=None, h=2.0, txt=None, cm=True):
        """linear dimension between the points a and b; its line runs through `at` in the direction ang; ext = fixed length of the extension lines (mm on paper) or None = up to the points"""
        u = np.array((math.cos(math.radians(ang)), math.sin(math.radians(ang)))); l = abs(float((np.array(b) - a) @ u)); v = round(l * 200) / 2; t = txt or f"{v:g}"
        s.e.append(("dim", "A-DIMS", tuple(a), tuple(b), tuple(at), ang, ext, h, t)); s.dims.append(dict(printed_cm=v, a=[round(float(q), 3) for q in a], b=[round(float(q), 3) for q in b])); return s


def hatch_lines(g, step, angle, origin=(0, 0)):
    """a pattern of parallel lines cut to an area"""
    if g.is_empty: return []
    r = affinity.rotate(g, -angle, origin=origin); x0, y0, x1, y1 = r.bounds; y = math.ceil((y0 - origin[1]) / step) * step + origin[1]; L = []
    while y < y1: L.append(LineString([(x0 - 1, y), (x1 + 1, y)])); y += step
    if not L: return []
    c = affinity.rotate(unary_union(L).intersection(r), angle, origin=origin); return [list(q.coords) for q in getattr(c, "geoms", [c]) if q.geom_type == "LineString" and q.length > 1e-4]


# ------------------------------------------------------------------ PDF
class Plot:
    """one sheet of a PDF; sizes in mm, origin lower left"""
    U = 1200 / 25.4

    def __init__(s, canvas, W, H, turned=False):
        """turned: plotted on a portrait page that the viewer turns by 90 degrees"""
        s.c, s.W, s.H = canvas, W, H; mm = 72 / 25.4; canvas.setPageSize((W * mm, H * mm)); s.base = T(0, 1, -1, 0, H, 0) if turned else T(); canvas.setPageRotation(90 if turned else 0)      # counter-clockwise on the page, turned back by the viewer
        s.pen = None; s.mono = None; s.wd = 1.

    # raw strokes
    def q(s, p): x, y = s.base(p); return f"{round(x * s.U)} {round(y * s.U)}"
    def raw(s, t): s.c._code.append(t)
    def open(s): s.raw("q .06 0 0 .06 0 0 cm 1 J 1 j"); s.pen = None
    def close(s): s.raw("Q")

    def use(s, L):
        w, col, dash, *_ = LAYERS[L]; w = w * s.wd; col = (0, 0, 0) if s.mono and L != "A-FLOR-PATT" else col; k = (w, col, dash)
        if k == s.pen: return
        s.raw(f"{w * s.U:.0f} w {col[0]:.2f} {col[1]:.2f} {col[2]:.2f} RG {'[' + ' '.join(f'{d * s.U:.0f}' for d in dash) + '] 0 d' if dash else '[] 0 d'}"); s.pen = k

    def path(s, p, close=False): s.raw(f"{s.q(p[0])} m " + " ".join(f"{s.q(q)} l" for q in p[1:]) + (" s" if close else " S"))

    def bezier(s, m, a0, a1):
        """part of the unit circle, put to its place by m"""
        n = max(1, math.ceil(abs(a1 - a0) / 90 - 1e-6)); st = math.radians(a1 - a0) / n; k = 4 / 3 * math.tan(st / 4); a = math.radians(a0); t = f"{s.q(m((math.cos(a), math.sin(a))))} m"
        for _ in range(n):
            b = a + st; ca, sa, cb, sb = math.cos(a), math.sin(a), math.cos(b), math.sin(b); t += " " + " ".join(s.q(m(p)) for p in ((ca - k * sa, sa + k * ca), (cb + k * sb, sb - k * cb), (cb, sb))) + " c"; a = b
        s.raw(t + " S")

    def width(s, t, h, font): return sum(s.c.stringWidth(r, font, h) for r in runs(t))

    def text(s, p, t, h, rot, al, font, col):
        """h = height of the capitals in mm"""
        size = h / .688 * 72 / 25.4; w = [s.c.stringWidth(r, font, size) for r in runs(t)]; W = sum(w); mm = 72 / 25.4; x, y = s.base(p); r = math.radians(rot + s.base.rot); u, v = np.array((math.cos(r), math.sin(r))), np.array((-math.sin(r), math.cos(r)))
        o = np.array((x, y)) * mm + u * {"m": -W / 2, "l": 0, "r": -W}[al] - v * h * mm / 2; s.raw(f"{col[0]:.2f} {col[1]:.2f} {col[2]:.2f} rg")
        for q, k in zip(runs(t), w):
            if q.strip(): b = s.c.beginText(); b.setFont(font, size); b.setTextTransform(u[0], u[1], v[0], v[1], o[0], o[1]); b.textOut(q); s.c.drawText(b)
            o = o + u * k

    def place(s, dwg, at=(0, 0), scale=100., turn=0., blocks=None, skip=(), only=None):
        """a drawing in metres on the sheet: its zero point at `at` (mm), 1 : scale, turned; scale 1000 = the drawing is in mm"""
        k = 1000. / scale; m = T.of(at, turn, k, k); late = []; s.open()
        for e in dwg.e:
            if e[1] in skip or (only and e[1] not in only): continue
            s.put(e, m, blocks or {}, late, k)
        s.close()
        for q in late: s.text(*q)
        s.raw("0 0 0 rg")

    def put(s, e, m, B, late, k, layer=None):
        kind, L = e[0], e[1] or layer; col = (0, 0, 0) if s.mono else LAYERS[L][1]
        if kind == "line": s.use(L); s.path([m(p) for p in e[2]], e[3])
        elif kind == "arc":
            s.use(L); c, r = m(e[2]), e[3] * m.scale; f = -1 if m.flip else 1; a0, a1 = sorted((m.rot + f * e[4], m.rot + f * e[5])); s.bezier(T(r, 0, 0, r, *c), a0, a1)
        elif kind == "ell": s.use(L); s.bezier(m * T.of(e[2], e[5], e[3], e[4]), 0, 360)
        elif kind == "fill":
            g = e[3] or (LAYERS[L][1] if not s.mono else s.mono.get(L, LAYERS[L][1]))
            if g == "none": return
            s.raw(f"{g[0]:.2f} {g[1]:.2f} {g[2]:.2f} rg " + " ".join(f"{s.q(m(r[0]))} m " + " ".join(f"{s.q(m(p))} l" for p in r[1:]) + " h" for r in e[2]) + " f*")
        elif kind == "hatch":
            s.use(L)
            for a in (e[4], e[4] + 90) if e[5] == "NET" else (e[4],):
                for c in hatch_lines(e[2], e[3], a): s.path([m(p) for p in c])
        elif kind == "text": late.append((m(e[2]), e[3], e[4], e[5] + m.rot, e[6], e[7], col))
        elif kind == "ins":
            t = m * T.of(e[3], e[4], e[5], e[6])
            for q in B[e[2]].e: s.put(q, t, B, late, k, L)
        elif kind == "dim": s.dimension(e, m, late, col)

    def dimension(s, e, m, late, col):
        _, L, a, b, at, ang, ext, h, t = e; s.use(L); a, b, at = (np.array(m(p)) for p in (a, b, at)); r = math.radians(ang + m.rot); u, v = np.array((math.cos(r), math.sin(r))), np.array((-math.sin(r), math.cos(r)))
        A, B = at + u * ((a - at) @ u), at + u * ((b - at) @ u); l = np.linalg.norm(B - A); s.path([A, B])
        for p, q in ((a, A), (b, B)):
            d = float((p - q) @ v); g = np.sign(d) if abs(d) > .1 else 1; end = q + v * (g * ext if ext else d - g * min(1.5, abs(d)) if abs(d) > 1.5 else 0); s.path([q - v * g * 1.2, end])
        s.raw(f"{.35 * s.U:.0f} w"); s.pen = None
        for q in (A, B): s.path([q - (u + v) * .9, q + (u + v) * .9])
        size = h / .688 * 72 / 25.4; w = s.width(t, size, "sans") * 25.4 / 72; c = (A + B) / 2; up = 1 if -90.5 < (rot := (math.degrees(r) + 180) % 360 - 180) <= 89.5 else -1; rot = rot if up > 0 else rot + 180; n = v * up
        lift = h / 2 + .7; c = c + n * (lift if w < l - .4 else lift + h + .5); late.append((tuple(c), t, h, rot, "m", "sans", col))


def fonts():
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    for k, f in FONTS.items():
        if k not in pdfmetrics.getRegisteredFontNames(): pdfmetrics.registerFont(TTFont(k, DIR + f))


# ------------------------------------------------------------------ DXF
class Dxf:
    def __init__(s, blocks, scale=100.):
        import ezdxf
        s.doc = d = ezdxf.new("R2013", setup=True, units=4); s.msp = d.modelspace(); s.sc = scale; d.header["$INSUNITS"] = 4; d.header["$MEASUREMENT"] = 1; d.header["$LTSCALE"] = 1; d.header["$DIMSCALE"] = scale
        for n, p in (("AXIS", [6, 1, 1, 1]), ("HIDDEN100", [2, 1.2])): d.linetypes.add(n, [sum(p) * scale] + [v * scale * (1 if i % 2 == 0 else -1) for i, v in enumerate(p)])
        for n, (w, col, dash, aci) in LAYERS.items(): d.layers.add(n, color=aci, linetype="AXIS" if dash and len(dash) > 2 else "HIDDEN100" if dash else "Continuous", lineweight=min((0, 5, 9, 13, 15, 18, 20, 25, 30, 35, 40, 50, 53, 60, 70), key=lambda q: abs(q - w * 100)))
        d.styles.add("ARIAL", font="arial.ttf"); t = d.dimstyles.new("ARCH-100"); a = t.dxf
        a.dimtxsty = "ARIAL"; a.dimscale = scale; a.dimtxt = 2.; a.dimtsz = .9; a.dimasz = .9; a.dimexo = 1.5; a.dimexe = 1.2; a.dimgap = .7; a.dimtad = 1; a.dimlfac = .1; a.dimdec = 1; a.dimrnd = .5; a.dimzin = 8; a.dimtih = 0; a.dimtoh = 0
        for n, b in blocks.items():
            k = d.blocks.new(name=n)
            for e in b.e: s.put(k, e, T.of((0, 0), 0, 1000, 1000), blocks, True)
        s.blocks = blocks

    def place(s, dwg, at=(0, 0), skip=()):
        m = T.of((at[0] * 1000, at[1] * 1000), 0, 1000, 1000)
        for e in dwg.e:
            if e[1] not in skip: s.put(s.msp, e, m, s.blocks)

    def put(s, to, e, m, B, inside=False):
        kind, L = e[0], e[1] or "0"; A = dict(layer=L); P = lambda p: tuple(round(v, 3) for v in m(p))
        if kind == "line": to.add_line(P(e[2][0]), P(e[2][1]), dxfattribs=A) if len(e[2]) == 2 and not e[3] else to.add_lwpolyline([P(p) for p in e[2]], close=e[3], dxfattribs=A)
        elif kind == "arc": to.add_circle(P(e[2]), e[3] * m.scale, dxfattribs=A) if e[5] - e[4] >= 360 else to.add_arc(P(e[2]), e[3] * m.scale, e[4], e[5], dxfattribs=A)
        elif kind == "ell":
            a, b, r = (e[3], e[4], e[5]) if e[3] >= e[4] else (e[4], e[3], e[5] + 90); t = math.radians(r); to.add_ellipse(P(e[2]), major_axis=(a * m.scale * math.cos(t), a * m.scale * math.sin(t)), ratio=max(1e-3, b / a), dxfattribs=A)
        elif kind in ("fill", "hatch"):
            rings = [e[2]] if kind == "fill" else [[list(r.coords)[:-1] for r in (q.exterior, *q.interiors)] for q in getattr(e[2], "geoms", [e[2]]) if q.geom_type == "Polygon"]
            for g in rings:
                h = to.add_hatch(color=256, dxfattribs=A)
                if kind == "hatch": h.set_pattern_fill(e[5], scale=e[3] * 1000 / 3.175, angle=e[4] - 45 if e[5] == "ANSI31" else e[4])
                for i, r in enumerate(g): h.paths.add_polyline_path([P(p) for p in r], is_closed=True, flags=1 if i == 0 else 16)
        elif kind == "text":
            t = to.add_text(e[3], height=e[4] * s.sc, rotation=e[5], dxfattribs=dict(A, style="ARIAL")); from ezdxf.enums import TextEntityAlignment as TA; t.set_placement(P(e[2]), align={"m": TA.MIDDLE_CENTER, "l": TA.MIDDLE_LEFT, "r": TA.MIDDLE_RIGHT}[e[6]])
        elif kind == "ins": to.add_blockref(e[2], P(e[3]), dxfattribs=dict(A, rotation=e[4], xscale=e[5], yscale=e[6]))
        elif kind == "dim":
            _, _, a, b, at, ang, ext, h, t = e; to.add_linear_dim(base=P(at), p1=P(a), p2=P(b), angle=ang, dimstyle="ARCH-100", text="<>", dxfattribs=dict(layer=L)).render()
