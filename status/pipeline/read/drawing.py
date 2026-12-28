"""drawing/1 (PIPELINE.md 3.2): what every reader hands to the recogniser, and its file.

Coordinates are the sheet's own units (PDF points, DXF units, pixels of a straightened scan), y up, origin at the lower
left corner of the part of the sheet that the drawing covers (`origin` = that corner on the whole sheet).
Painting order is kept in `fills`: later ones lie on top. `texts[].at` is the middle of the text, `h` the height of its
capitals, `rot` its reading direction in degrees CCW.
"""
import gzip
import json
import math
import re
from pathlib import Path

SCHEMA = "drawing/1"


def slug(sheet):
    """file name of a sheet: 'plans.pdf#3a' -> 'plans.pdf-3a' (letters of any alphabet stay)"""
    return re.sub(r"[^\w.]+", "-", sheet).strip("-") or "sheet"


def hexcolor(c):
    """(r, g, b) 0..1, grey or None -> '#rrggbb' | None"""
    if c is None:
        return None
    if isinstance(c, str):
        return c.lower()
    c = tuple(c) if hasattr(c, "__len__") else (c,)
    if len(c) == 1:
        c = c * 3
    if len(c) == 4:                                       # CMYK
        k = 1 - c[3]
        c = tuple((1 - v) * k for v in c[:3])
    return "#" + "".join(f"{max(0, min(255, round(v * 255))):02x}" for v in c[:3]) if len(c) >= 3 else None


def luma(h):
    """0 black .. 1 white of '#rrggbb'"""
    if not h:
        return 0.0
    r, g, b = (int(h[i:i + 2], 16) / 255 for i in (1, 3, 5))
    return .299 * r + .587 * g + .114 * b


class Drawing:
    def __init__(self, sheet, source="vector", size=(0, 0), origin=(0, 0)):
        self.sheet, self.source, self.size, self.origin = sheet, source, tuple(size), tuple(origin)
        self.per_m, self.scale = None, None
        self.styles, self._style = [], {}
        self.lines, self.arcs, self.fills, self.texts, self.blocks = [], [], [], [], []
        self.dims = []                                    # printed dimensions with their lines, see scale.py
        self.measured = []                                # (a, b, printed text) of the dimension objects of a DXF file, not saved
        self.image = self.to_image = None
        self.meta = {}                                    # further keys of the file (file, page, title, …)

    def style(self, layer="", width=0.0, color=None, fill=None, dash=None):
        k = (layer or "", round(float(width or 0), 3), hexcolor(color), hexcolor(fill), tuple(dash) if dash else None)
        i = self._style.get(k)
        if i is None:
            i = self._style[k] = len(self.styles)
            self.styles.append({"layer": k[0], "width": k[1], "color": k[2], "fill": k[3], "dash": list(k[4]) if k[4] else None})
        return i

    # ---------------------------------------------------------------- moving and cutting
    def moved(self, dx, dy):
        """everything by (dx, dy); the origin on the sheet moves the other way"""
        o = self.like(self.sheet, self.size, (self.origin[0] - dx, self.origin[1] - dy))
        o.lines = [(a + dx, b + dy, c + dx, d + dy, s) for a, b, c, d, s in self.lines]
        o.arcs = [(x + dx, y + dy, r, a, b, s) for x, y, r, a, b, s in self.arcs]
        o.fills = [_shift_fill(f, dx, dy) for f in self.fills]
        o.texts = [_shift_text(t, dx, dy) for t in self.texts]
        o.blocks = [{**b, "at": [b["at"][0] + dx, b["at"][1] + dy]} for b in self.blocks]
        o.dims = [{**d, "a": [d["a"][0] + dx, d["a"][1] + dy], "b": [d["b"][0] + dx, d["b"][1] + dy]} for d in self.dims]
        o.measured = [((a[0] + dx, a[1] + dy), (b[0] + dx, b[1] + dy), s) for a, b, s in self.measured]
        if self.to_image:
            a, b, c, d, e, f = self.to_image
            o.to_image = [a, b, c, d, e - a * dx - c * dy, f - b * dx - d * dy]
        return o

    def turned(self, q):
        """the whole sheet turned by q quarter turns against the clock; the corner of the sheet stays (0, 0)"""
        q %= 4
        w, h = self.size
        if not q:
            return self
        f = {1: lambda x, y: (h - y, x), 2: lambda x, y: (w - x, h - y), 3: lambda x, y: (y, w - x)}[q]
        a = 90 * q
        o = self.like(self.sheet, (h, w) if q % 2 else (w, h), self.origin)
        o.lines = [(*f(x0, y0), *f(x1, y1), s) for x0, y0, x1, y1, s in self.lines]
        o.arcs = [(*f(x, y), r, b, c, s) if c - b >= 360 else (*f(x, y), r, (b + a) % 360, (b + a) % 360 + c - b, s) for x, y, r, b, c, s in self.arcs]
        o.fills = [{**g, "rings": [[f(*p) for p in ring] for ring in g["rings"]], **({"strokes": [[(b + a) % 180, d] for b, d in g["strokes"]]} if g.get("strokes") else {}), **({"circle": [*f(*g["circle"][:2]), g["circle"][2]]} if g.get("circle") else {})} for g in self.fills]
        for t in self.texts:
            (x0, y0), (x1, y1) = f(*t["box"][:2]), f(*t["box"][2:])
            o.texts.append({**t, "at": f(*t["at"]), "rot": (t.get("rot", 0) + a) % 360, "box": (min(x0, x1), min(y0, y1), max(x0, x1), max(y0, y1))})
        o.blocks = [{**b, "at": list(f(*b["at"])), "rot": (b.get("rot", 0) + a) % 360} for b in self.blocks]
        o.dims = [{**d, "a": list(f(*d["a"])), "b": list(f(*d["b"]))} for d in self.dims]
        o.measured = [(f(*x), f(*y), s) for x, y, s in self.measured]
        return o

    def upright(self):
        """quarter turns that make most of its writing stand upright (0 = it does, or nobody can tell)"""
        n = [0.0] * 4
        for t in self.texts:
            r = t.get("rot", 0) % 360 / 90
            k = round(r)
            if abs(r - k) < .06:
                letters = sum(c.isalpha() for c in t["s"])
                n[k % 4] += t["h"] * (letters if letters > 2 else .2) * t.get("conf", 1)
        # numbers of dimensions stand upright and on their side: only words count much
        k = max(range(4), key=lambda i: (n[i], -i))
        return (-k) % 4 if n[k] > .7 * sum(n) and n[k] > 0 else 0

    def like(self, sheet, size, origin):
        """an empty drawing with the same styles"""
        o = Drawing(sheet, self.source, size, origin)
        o.per_m, o.scale, o.image, o.to_image, o.meta = self.per_m, self.scale, self.image, self.to_image, dict(self.meta)
        o.styles, o._style = self.styles, self._style
        return o

    # ---------------------------------------------------------------- file
    def decimals(self):
        """a tenth of a millimetre of the building, or six digits when the scale is not known"""
        if self.per_m:
            return max(0, min(6, math.ceil(4 - math.log10(self.per_m))))
        return max(0, min(6, 5 - int(math.log10(max(*self.size, 1e-3)))))

    def data(self):
        n = self.decimals()
        r = lambda v: round(float(v), n)
        p = lambda q: [r(q[0]), r(q[1])]
        fills = []
        for f in self.fills:
            g = {"rings": [[p(q) for q in ring] for ring in f["rings"]], "style": f["style"]}
            g.update({k: ([r(v) for v in f[k]] if k == "circle" else f[k]) for k in ("circle", "hatch", "pattern") if f.get(k)})
            if f.get("strokes"):                          # a hatch: directions and distances of its lines
                g["strokes"] = [[round(a % 180, 2), r(d)] for a, d in f["strokes"]]
            fills.append(g)
        texts = [{"s": t["s"], "at": p(t["at"]), "h": r(t["h"]), "rot": round(t.get("rot", 0) % 360, 2),
                  "box": [r(v) for v in t["box"]], "conf": round(t.get("conf", 1), 2),
                  **{k: t[k] for k in ("layer", "style") if t.get(k) is not None}} for t in self.texts]
        d = {"schema": SCHEMA, "sheet": self.sheet, **self.meta, "source": self.source, "size": p(self.size), "origin": p(self.origin),
             "per_m": None if not self.per_m else round(self.per_m, 6), "scale": self.scale, "styles": self.styles,
             "lines": [[r(a), r(b), r(c), r(e), int(s)] for a, b, c, e, s in self.lines],
             "arcs": [[r(x), r(y), r(q), round(a, 3), round(b, 3), int(s)] for x, y, q, a, b, s in self.arcs],
             "fills": fills, "texts": texts,
             "blocks": [{**b, "at": p(b["at"]), "rot": round(b.get("rot", 0), 3)} for b in self.blocks],
             "dims": [{**m, "a": p(m["a"]), "b": p(m["b"])} for m in self.dims],
             "image": self.image, "to_image": None if not self.to_image else [round(v, 7) for v in self.to_image]}
        return d

    def save(self, path):
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        s = json.dumps(self.data(), ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode()
        with open(path, "wb") as f:                       # no time stamp and no name: the same input gives the same bytes
            with gzip.GzipFile(filename="", mode="wb", compresslevel=6, fileobj=f, mtime=0) as z:
                z.write(s)
        return path

    @classmethod
    def load(cls, path):
        with gzip.open(path, "rt", encoding="utf-8") as f:
            d = json.load(f)
        o = cls(d["sheet"], d["source"], d["size"], d.get("origin", (0, 0)))
        o.per_m, o.scale, o.styles = d["per_m"], d["scale"], d["styles"]
        o._style = {(s["layer"], s["width"], s["color"], s["fill"], tuple(s["dash"]) if s["dash"] else None): i for i, s in enumerate(d["styles"])}
        o.lines, o.arcs = [tuple(v) for v in d["lines"]], [tuple(v) for v in d["arcs"]]
        o.fills, o.texts, o.blocks, o.dims = d["fills"], d["texts"], d["blocks"], d.get("dims", [])
        o.image, o.to_image = d["image"], d["to_image"]
        known = {"schema", "sheet", "source", "size", "origin", "per_m", "scale", "styles", "lines", "arcs", "fills", "texts", "blocks", "dims", "image", "to_image"}
        o.meta = {k: v for k, v in d.items() if k not in known}
        return o


def _shift_fill(f, dx, dy):
    g = {**f, "rings": [[(x + dx, y + dy) for x, y in ring] for ring in f["rings"]]}
    if f.get("circle"):
        g["circle"] = [f["circle"][0] + dx, f["circle"][1] + dy, f["circle"][2]]
    return g


def _shift_text(t, dx, dy):
    b = t["box"]
    return {**t, "at": (t["at"][0] + dx, t["at"][1] + dy), "box": (b[0] + dx, b[1] + dy, b[2] + dx, b[3] + dy)}
