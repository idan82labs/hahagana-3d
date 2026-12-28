"""Small drawings for the tests: one invented floor, drawn as PDF, DXF and scan, with everything known exactly.

    python3 make.py FOLDER      writes them there to look at

The floor is described once (metres, y up) and painted by a pen for each kind of file."""
import math
import sys
from pathlib import Path

import numpy as np

FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"

W, H = 24.0, 12.0                                         # outer size of the floor
OUT, IN = .30, .10
DOORS = [((4.0, 5.0), .9, 90, 180), ((9.5, 5.0), .8, 0, 90), ((14.0, 7.0), .9, 180, 270), ((20.0, 7.0), 1.0, 270, 360)]      # hinge, width, swing from .. to
LABELS = [("משרד 4", '28 מ"ר', (3.0, 2.6)), ("משרד 5", '27 מ"ר', (9.0, 2.6)), ("חדר ישיבות", '40 מ"ר', (17.5, 2.6)), ("מבואה", '46 מ"ר', (12.0, 6.0)), ("Office 6", "61 m²", (6.0, 9.5))]
COLS = [(6.0, 6.0), (12.0, 9.0), (18.0, 6.0)]


def walls():
    """rings of the wall areas: outer ring with hole, partitions"""
    o, i = OUT, OUT
    w = [[[(0, 0), (W, 0), (W, H), (0, H)], [(o, i), (o, H - i), (W - o, H - i), (W - o, i)]]]
    t = IN
    w += [[[(o, 5 - t / 2), (4.0, 5 - t / 2), (4.0, 5 + t / 2), (o, 5 + t / 2)]], [[(4.9, 5 - t / 2), (9.5, 5 - t / 2), (9.5, 5 + t / 2), (4.9, 5 + t / 2)]],
          [[(10.3, 5 - t / 2), (W - o, 5 - t / 2), (W - o, 5 + t / 2), (10.3, 5 + t / 2)]], [[(o, 7 - t / 2), (13.1, 7 - t / 2), (13.1, 7 + t / 2), (o, 7 + t / 2)]],
          [[(14.0, 7 - t / 2), (20.0, 7 - t / 2), (20.0, 7 + t / 2), (14.0, 7 + t / 2)]], [[(21.0, 7 - t / 2), (W - o, 7 - t / 2), (W - o, 7 + t / 2), (21.0, 7 + t / 2)]],
          [[(6 - t / 2, o), (6 + t / 2, o), (6 + t / 2, 5 - t / 2), (6 - t / 2, 5 - t / 2)]], [[(12 - t / 2, o), (12 + t / 2, o), (12 + t / 2, 5 - t / 2), (12 - t / 2, 5 - t / 2)]]]
    return w


def dims(unit="cm"):
    f = {"cm": lambda v: f"{v * 100:.0f}", "m": lambda v: f"{v:.2f}", "mm": lambda v: f"{v * 1000:.0f}", "ft": feet}[unit]
    o = []
    x = [0, 6.0, 12.0, W]
    for a, b in zip(x, x[1:]):
        o.append(((a, -1.2), (b, -1.2), f(b - a)))
    o.append(((0, -2.0), (W, -2.0), f(W)))
    y = [0, 5.0, 7.0, H]
    for a, b in zip(y, y[1:]):
        o.append(((-1.2, a), (-1.2, b), f(b - a)))
    o.append(((-2.0, 0), (-2.0, H), f(H)))
    return o


def feet(m):
    i = round(m / .0254 * 2) / 2
    ft, inch = int(i // 12), i % 12
    return f"{ft}'-{int(inch)}" + (" 1/2" if inch % 1 else "") + '"'


def visual(s):
    """how a line of Hebrew looks from left to right"""
    import re
    if not re.search(r"[\u05d0-\u05ea]", s):
        return s
    p = re.findall(r"[+\-±]?\d+(?:[.,:\-–/]\d+)*|[A-Za-z][A-Za-z0-9]*|.", s)
    return "".join(q.translate(str.maketrans("()", ")(")) if len(q) == 1 else q for q in reversed(p))


def floor(pen, title="תכנית קומה 2", unit="cm", hatch=False, ratio='קנ"מ 1:100', at=(0, 0), scalebar=True, furniture=True):
    """paints the floor with its lower left corner at `at`"""
    ox, oy = at
    P = lambda q: (q[0] + ox, q[1] + oy)
    for rings in walls():
        pen.area([[P(q) for q in r] for r in rings], "A-WALL", hatch)
    for c in COLS:
        pen.disc(P(c), .25, "A-COLS")
    for (x, y), w, a0, a1 in DOORS:
        pen.arc(P((x, y)), w, a0, a1, "A-DOOR")
        t = math.radians(a0 if (a0 // 90) % 2 else a1)
        pen.line(P((x, y)), P((x + w * math.cos(t), y + w * math.sin(t))), "A-DOOR")
    for k in range(10):                                   # stairs
        pen.line(P((21.0 + .28 * k, 9.0)), P((21.0 + .28 * k, 10.2)), "A-STRS")
    if furniture:
        for x in (1.0, 2.6, 7.0):
            pen.block("DESK", P((x, 1.0)), 0)
    for a, b, s in dims(unit):
        pen.dim(P(a), P(b), s, "A-DIMS")
    for s, q, p in LABELS:
        pen.text(s, P((p[0], p[1] + .25)), .25, 0, "A-TEXT")
        pen.text(q, P((p[0], p[1] - .25)), .2, 0, "A-TEXT")
    pen.text(title, P((W / 2, -4.0)), .5, 0, "A-TITL")
    if ratio:
        pen.text(ratio, P((W / 2, -4.9)), .3, 0, "A-TITL")
    if scalebar:
        for i, v in enumerate((0, 1, 2, 5)):
            pen.text(str(v) + ("" if v < 5 else " m"), P((v, -5.6)), .22, 0, "A-TITL")
            pen.line(P((v, -5.3)), P((v, -5.1)), "A-TITL")
        pen.line(P((0, -5.3)), P((5, -5.3)), "A-TITL")
    # north arrow: circle, needle, letter at its tip; north is 30 degrees left of up
    c = P((27.0, 10.0))
    pen.arc(c, .8, 0, 360, "A-NRTH")
    n = math.radians(120)
    tip = (c[0] + .8 * math.cos(n), c[1] + .8 * math.sin(n))
    pen.line((c[0] - .8 * math.cos(n), c[1] - .8 * math.sin(n)), tip, "A-NRTH")
    e = (-math.sin(n) * .2, math.cos(n) * .2)
    pen.area([[tip, (c[0] + e[0], c[1] + e[1]), (c[0] - e[0], c[1] - e[1])]], "A-NRTH")
    pen.text("N", (c[0] + 1.15 * math.cos(n), c[1] + 1.15 * math.sin(n)), .3, 0, "A-NRTH")


def section(pen, at=(0, 0), title="חתך א-א", marks=((0, "±0.00", "קומת קרקע"), (4.8, "+4.80", "קומה 1"), (8.4, "+8.40", "קומה 2"), (12.0, "+12.00", "גג"))):
    ox, oy = at
    P = lambda q: (q[0] + ox, q[1] + oy)
    for z, s, n in marks:
        pen.area([[P((0, z - .3)), P((15, z - .3)), P((15, z)), P((0, z))]], "A-WALL")
        pen.line(P((15.5, z)), P((18.0, z)), "A-LEVL")
        pen.text(s, P((17.0, z + .25)), .25, 0, "A-LEVL")
        pen.text(n, P((7.0, z + 1.2)), .25, 0, "A-TEXT")
    for x in (0, 7.4, 14.8):
        pen.area([[P((x, 0)), P((x + .2, 0)), P((x + .2, marks[-1][0])), P((x, marks[-1][0]))]], "A-WALL")
    for z in range(0, 14):                                # hatched ground and balustrades: more lines than nothing
        pen.line(P((-2 + z, -.6)), P((-2.3 + z, -.9)), "A-GRND")
        pen.line(P((z, marks[-1][0])), P((z, marks[-1][0] + 1.1)), "A-RAIL")
        for q in marks[:-1]:
            pen.line(P((z + .5, q[0] + 1)), P((z + .5, q[0] + 2.4)), "A-GLAZ")
    pen.text(title, P((7, -2.0)), .5, 0, "A-TITL")


# ------------------------------------------------------------------------------------------------ pens
class PdfPen:
    """a page as a CAD program would write it; `order`: how Hebrew is stored ('visual', 'letters' = one by one, logical)"""

    def __init__(self, page, ratio=100, origin=(120, 200), order="visual", outlines=False):
        self.p, self.k, self.o, self.order, self.outlines = page, 72 / .0254 / ratio, origin, order, outlines
        page.insert_font("he", fontfile=FONT)
        import pymupdf
        self.f, self.m = pymupdf.Font(fontfile=FONT), pymupdf

    def q(self, p):
        return self.m.Point(self.o[0] + p[0] * self.k, self.p.rect.height - self.o[1] - p[1] * self.k)

    def line(self, a, b, layer, w=.35):
        self.p.draw_line(self.q(a), self.q(b), color=(0, 0, 0), width=w)

    def area(self, rings, layer, hatch=False):
        s = self.p.new_shape()
        for r in rings:
            s.draw_polyline([self.q(v) for v in r + r[:1]])
        if hatch:
            s.finish(color=(0, 0, 0), width=.5)
            s.commit()
            self.hatch(rings)
        else:
            s.finish(fill=(.45, .48, .52), color=(0, 0, 0), width=.5, even_odd=True)
            s.commit()

    def hatch(self, rings, step=.12):
        """lines at 45 degrees every 12 cm, cut to the area, each a path of its own"""
        from shapely.geometry import LineString, Polygon
        g = Polygon(rings[0], rings[1:])
        x0, y0, x1, y1 = g.bounds
        t = x0 - y1
        while t < x1 - y0:
            c = LineString([(t + y0, y0), (t + y1, y1)]).intersection(g)
            for q in ([c] if c.geom_type == "LineString" else getattr(c, "geoms", ())):
                if q.geom_type == "LineString" and q.length > 1e-6:
                    self.line(q.coords[0], q.coords[-1], "", .15)
            t += step * math.sqrt(2)

    def disc(self, c, r, layer):
        self.p.draw_circle(self.q(c), r * self.k, color=(0, 0, 0), fill=(.45, .48, .52), width=.3)

    def arc(self, c, r, a0, a1, layer):
        n = max(1, math.ceil((a1 - a0) / 90 - 1e-9))
        s = self.p.new_shape()
        for i in range(n):
            u, v = (math.radians(a0 + (a1 - a0) * j / n) for j in (i, i + 1))
            h = 4 / 3 * math.tan((v - u) / 4) * r
            A, B = (c[0] + r * math.cos(u), c[1] + r * math.sin(u)), (c[0] + r * math.cos(v), c[1] + r * math.sin(v))
            s.draw_bezier(self.q(A), self.q((A[0] - h * math.sin(u), A[1] + h * math.cos(u))), self.q((B[0] + h * math.sin(v), B[1] - h * math.cos(v))), self.q(B))
        s.finish(color=(0, 0, 0), width=.25, closePath=False)
        s.commit()

    def text(self, s, p, h, rot, layer):
        size = h * self.k / .73
        v = visual(s)
        w = self.f.text_length(v, size)
        a = math.radians(rot)
        c = self.q(p)
        x, y = c.x - w / 2 * math.cos(a) - h * self.k / 2 * -math.sin(a) * -1, c.y + w / 2 * math.sin(a) + h * self.k / 2 * math.cos(a)
        mat = self.m.Matrix(rot)
        glyphs = []
        for ch in v:
            glyphs.append((ch, x, y))
            q = self.f.text_length(ch, size)
            x, y = x + q * math.cos(a), y - q * math.sin(a)
        if self.order == "letters":                       # stored in reading order, each letter at its place
            for ch, gx, gy in reversed(glyphs):
                if ch != " ":
                    self.p.insert_text((gx, gy), ch, fontname="he", fontfile=FONT, fontsize=size, morph=(self.m.Point(gx, gy), mat))
        else:
            self.p.insert_text(glyphs[0][1:], v, fontname="he", fontfile=FONT, fontsize=size, morph=(self.m.Point(*glyphs[0][1:]), mat))

    def dim(self, a, b, s, layer):
        self.line(a, b, layer, .18)
        ln = math.dist(a, b)
        u = ((b[0] - a[0]) / ln, (b[1] - a[1]) / ln)
        n = (-u[1], u[0])
        for q in (a, b):
            self.line((q[0] - .1 * (u[0] + n[0]), q[1] - .1 * (u[1] + n[1])), (q[0] + .1 * (u[0] + n[0]), q[1] + .1 * (u[1] + n[1])), layer, .5)
            self.line((q[0] - .25 * n[0], q[1] - .25 * n[1]), (q[0] + .5 * n[0], q[1] + .5 * n[1]), layer, .18)
        self.text(s, ((a[0] + b[0]) / 2 + .22 * n[0], (a[1] + b[1]) / 2 + .22 * n[1]), .2, math.degrees(math.atan2(u[1], u[0])), layer)

    def block(self, name, p, rot):
        for a, b in desk():
            self.line((p[0] + a[0], p[1] + a[1]), (p[0] + b[0], p[1] + b[1]), "I-FURN", .15)


def desk():
    r = [(0, 0), (1.4, 0), (1.4, .7), (0, .7)]
    c = [(.45, .8), (.95, .8), (.95, 1.25), (.45, 1.25)]
    return [(a[i], a[(i + 1) % 4]) for a in (r, c) for i in range(4)]


class DxfPen:
    """units: drawing units per metre"""

    def __init__(self, doc, k=100.0):
        self.d, self.m, self.k = doc, doc.modelspace(), k
        for n, c, w in (("A-WALL", 7, 50), ("A-COLS", 7, 50), ("A-DOOR", 3, 25), ("A-STRS", 8, 18), ("A-DIMS", 1, 13), ("A-TEXT", 2, 18), ("A-TITL", 7, 35), ("A-NRTH", 7, 25),
                        ("I-FURN", 9, 13), ("A-LEVL", 1, 18), ("A-GRND", 8, 13), ("A-RAIL", 8, 13), ("A-GLAZ", 4, 18)):
            if n not in doc.layers:
                doc.layers.add(n, color=c, lineweight=w)
        if "DESK" not in doc.blocks:
            b = doc.blocks.new("DESK")
            for p, q in desk():
                b.add_line([v * k for v in p], [v * k for v in q])
        if "DOOR90" not in doc.blocks:                    # a door of 1 unit width, scaled when inserted
            b = doc.blocks.new("DOOR90")
            b.add_line((0, 0), (0, 1))
            b.add_arc((0, 0), 1, 0, 90)

    def q(self, p):
        return (p[0] * self.k, p[1] * self.k)

    def line(self, a, b, layer, w=0):
        self.m.add_line(self.q(a), self.q(b), dxfattribs={"layer": layer})

    def area(self, rings, layer, hatch=False):
        h = self.m.add_hatch(color=8, dxfattribs={"layer": layer})
        if hatch:
            h.set_pattern_fill("ANSI31", scale=self.k * .02)
        for i, r in enumerate(rings):
            h.paths.add_polyline_path([self.q(v) for v in r], is_closed=True, flags=1 if i == 0 else 16)
            self.m.add_lwpolyline([self.q(v) for v in r], close=True, dxfattribs={"layer": layer})

    def disc(self, c, r, layer):
        self.m.add_circle(self.q(c), r * self.k, dxfattribs={"layer": layer})
        h = self.m.add_hatch(color=8, dxfattribs={"layer": layer})
        h.paths.add_edge_path().add_arc(self.q(c), r * self.k, 0, 360)

    def arc(self, c, r, a0, a1, layer):
        if layer == "A-DOOR":
            return
        if a1 - a0 >= 360:
            self.m.add_circle(self.q(c), r * self.k, dxfattribs={"layer": layer})
        else:
            self.m.add_arc(self.q(c), r * self.k, a0, a1, dxfattribs={"layer": layer})

    def text(self, s, p, h, rot, layer):
        from ezdxf.enums import TextEntityAlignment
        if layer == "A-TEXT":
            self.m.add_mtext(s, dxfattribs={"layer": layer, "char_height": h * self.k, "insert": self.q(p), "attachment_point": 5, "rotation": rot})
        else:
            self.m.add_text(s, height=h * self.k, rotation=rot, dxfattribs={"layer": layer}).set_placement(self.q(p), align=TextEntityAlignment.MIDDLE_CENTER)

    def dim(self, a, b, s, layer):
        v = abs(b[1] - a[1]) > abs(b[0] - a[0])
        d = self.m.add_linear_dim(base=self.q(a), p1=self.q(a), p2=self.q(b), angle=90 if v else 0, text=s, dimstyle="EZDXF",
                                  override={"dimtxt": .2 * self.k, "dimtsz": .1 * self.k, "dimtad": 1, "dimgap": .05 * self.k, "dimexe": .1 * self.k, "dimexo": .05 * self.k},
                                  dxfattribs={"layer": layer})
        d.render()

    def block(self, name, p, rot):
        self.m.add_blockref(name, self.q(p), dxfattribs={"layer": "I-FURN", "rotation": rot})

    def doors(self, at=(0, 0)):
        for (x, y), w, a0, a1 in DOORS:
            self.m.add_blockref("DOOR90", self.q((x + at[0], y + at[1])), dxfattribs={"layer": "A-DOOR", "xscale": w * self.k, "yscale": w * self.k, "rotation": a0})


def pdf(path, pages=1, ratio=100, size=(1190.55, 841.89), rotate=0, plans=1, title="תכנית קומה {}", **kw):
    import pymupdf
    d = pymupdf.open()
    pen = {k: kw.pop(k) for k in ("order",) if k in kw}
    for n in range(pages):
        p = d.new_page(width=size[0], height=size[1])
        k = 72 / .0254 / ratio
        for i in range(plans):
            at = (160 + i * (W + 12) * k, 260)
            floor(PdfPen(p, ratio, at, **pen), title=title.format(n * plans + i + 1), ratio=kw.get("ratio_text", f'קנ"מ 1:{ratio}'), **{a: b for a, b in kw.items() if a != "ratio_text"})
        if rotate:
            p.set_rotation(rotate)
    d.save(str(path), garbage=3, deflate=True, no_new_id=True)
    return path


def dxf(path, k=100.0, insunits=5, plans=1, unit="cm", hatch=False, titles=None, sec=False, gap=14.0):
    import ezdxf
    d = ezdxf.new("R2010", setup=True)
    d.header["$INSUNITS"] = insunits
    pen = DxfPen(d, k)
    names = titles or [f"תכנית קומה {i + 1}" for i in range(plans)]
    for i in range(plans):
        at = (i * (W + gap), 0)
        floor(pen, title=names[i], unit=unit, hatch=hatch, ratio=None, scalebar=False, at=at)
        pen.doors(at)
    if sec:
        section(pen, at=(plans * (W + gap), 0))
    d.saveas(str(path))
    return path


def scan(path, dpi=200, turn=1.3, noise=6, source=None, **kw):
    """the PDF printed, put crookedly on a scanner, saved as a picture"""
    import cv2
    import pymupdf
    tmp = Path(str(path) + ".tmp.pdf")
    pdf(tmp, **kw) if source is None else None
    d = pymupdf.open(str(source or tmp))
    m = d[0].get_pixmap(dpi=dpi, colorspace=pymupdf.csGRAY)
    im = np.frombuffer(m.samples, np.uint8).reshape(m.h, m.w).copy()
    tmp.unlink(missing_ok=True)
    M = cv2.getRotationMatrix2D((m.w / 2, m.h / 2), turn, 1)
    im = cv2.warpAffine(im, M, (m.w, m.h), flags=cv2.INTER_AREA, borderValue=255)
    rng = np.random.default_rng(5)
    shade = np.linspace(0, 14, m.w)[None]                 # the lid was not closed
    im = np.clip(cv2.GaussianBlur(im, (0, 0), .7) * .93 + 8 - shade + rng.normal(0, noise, im.shape), 0, 255).astype(np.uint8)
    cv2.imwrite(str(path), im, [cv2.IMWRITE_JPEG_QUALITY, 85] if str(path).endswith("jpg") else [])
    return path


if __name__ == "__main__":
    out = Path(sys.argv[1])
    out.mkdir(parents=True, exist_ok=True)
    pdf(out / "one.pdf")
    pdf(out / "two on one.pdf", plans=2, size=(2384, 1684), hatch=True, unit="m", order="letters")
    pdf(out / "rotated.pdf", rotate=90, title="Level {:02d}", unit="ft", ratio_text="SCALE 1:100")
    dxf(out / "cm.dxf")
    dxf(out / "mm.dxf", k=1000.0, insunits=4, plans=3, unit="mm", hatch=True, sec=True, titles=["Ground floor plan", "תכנית קומה טיפוסית 1-3", "תכנית גג"])
    scan(out / "scan.png")
