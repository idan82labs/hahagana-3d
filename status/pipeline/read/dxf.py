"""DXF files -> drawing/1 (model space, or paper space when model space is empty).

Every block is flattened once into numbers and then placed by its matrix, so a file with thousands of chairs stays fast.
Coordinates are the file's units. Pen widths come out as on a 1:100 print (see `finish`)."""
import math
import re
from pathlib import Path

import numpy as np

import curves
import shapes
import words
from drawing import Drawing, luma

try:
    import ezdxf
    from ezdxf import colors, recover
    from ezdxf.fonts import fonts
    from ezdxf.path import make_path
except ImportError as x:                                  # the only package that is not in the usual set
    raise SystemExit("DXF files need the package ezdxf: pip install ezdxf") from x

UNIT = {1: ("in", 1 / .0254), 2: ("ft", 1 / .3048), 4: ("mm", 1000.0), 5: ("cm", 100.0), 6: ("m", 1.0), 14: ("dm", 10.0), 10: ("yd", 1 / .9144)}
SKIP = {"POINT", "RAY", "XLINE", "VIEWPORT", "ATTDEF", "3DSOLID", "BODY", "REGION", "SURFACE", "MESH", "LIGHT", "SUN", "OLE2FRAME", "OLEFRAME", "SHAPE",
        "IMAGE", "PDFUNDERLAY", "DWFUNDERLAY", "DGNUNDERLAY", "TOLERANCE", "ACAD_PROXY_ENTITY", "HELIX", "SECTION", "GEODATA"}


class Flat:
    """what one block (or the whole space) paints: numbers in the block's own coordinates.
    A style is (layer, colour, pen, dash); layer None = the layer of the insert, colour None = its colour (BYBLOCK)"""

    def __init__(self):
        self.L, self.Ls = [], []                          # lines and styles
        self.A, self.As = [], []                          # arcs cx cy r a0 a1
        self.F = []                                       # fills: polygon rings, style, extra
        self.T = []                                       # texts
        self.B = []                                       # block names with their matrix
        self.M = []                                       # dimensions: a, b, printed text


class Reader:
    def __init__(self, doc, tol=None):
        self.doc, self.flat, self.lay, self.left_out = doc, {}, {}, {}
        for x in doc.layers:
            c = x.dxf.get("true_color")
            rgb = colors.int2rgb(c) if c is not None else self._aci(abs(x.color))
            self.lay[x.dxf.name.lower()] = {"name": x.dxf.name, "off": x.is_off() or x.is_frozen(), "rgb": rgb, "pen": x.dxf.get("lineweight", -3),
                                            "dash": x.dxf.get("linetype", "Continuous"), "plot": x.dxf.get("plot", 1)}
        self.tol = tol or 1.0
        self.fonts = {}
        self.depth = 0

    @staticmethod
    def _aci(i):
        if i in (0, 7, 255, 256):
            return (0, 0, 0)
        return tuple(colors.aci2rgb(i)) if 0 < i < 256 else (0, 0, 0)

    def style(self, e):
        d = e.dxf
        name = d.get("layer", "0")
        layer = None if name == "0" else name
        c = d.get("true_color")
        aci = d.get("color", 256)
        color = tuple(colors.int2rgb(c)) if c is not None else None if aci == 0 else "layer" if aci == 256 else self._aci(aci)
        return (layer, color, d.get("lineweight", -1), d.get("linetype", "BYLAYER"))

    def hidden(self, name):
        q = self.lay.get((name or "0").lower())
        return bool(q and (q["off"] or not q["plot"])) or (name or "").lower() == "defpoints"

    # ------------------------------------------------------------ one block
    def block(self, name):
        key = name.lower()
        if key not in self.flat:
            self.flat[key] = Flat()                       # (a block that contains itself stays empty)
            b = self.doc.blocks.get(name)
            if b is not None and not getattr(b.block, "is_xref", False):
                self.flat[key] = self.space(b, b.block.dxf.get("base_point", (0, 0, 0)))
        return self.flat[key]

    def space(self, entities, base=(0, 0, 0)):
        f = Flat()
        self.depth += 1
        for e in entities:
            try:
                self.entity(e, f)
            except Exception as x:                        # one broken entity does not spoil the drawing
                k = f"{e.dxftype()} ({type(x).__name__})"
                self.left_out[k] = self.left_out.get(k, 0) + 1
        self.depth -= 1
        if base[0] or base[1]:
            f = placed(f, np.array([[1, 0, -base[0]], [0, 1, -base[1]]]), (None, None, -2, "BYBLOCK"))
        return f

    def entity(self, e, f):
        t = e.dxftype()
        if t in SKIP:
            if t not in ("POINT", "ATTDEF", "VIEWPORT", "RAY", "XLINE"):
                self.left_out[t] = self.left_out.get(t, 0) + 1
            return
        d = e.dxf
        if d.get("invisible", 0) or d.get("paperspace", 0) and self.depth == 0:
            return
        if self.hidden(d.get("layer", "0")) and t != "INSERT":
            return
        st = self.style(e)
        if t == "LINE":
            a, b = d.start, d.end
            f.L.append((a.x, a.y, b.x, b.y)), f.Ls.append(st)
        elif t in ("ARC", "CIRCLE"):
            m = _ocs(e)
            c = d.center
            a0, a1 = (d.start_angle, d.end_angle) if t == "ARC" else (0.0, 360.0)
            a1 = a0 + ((a1 - a0) % 360 or 360.0)
            _arc(f, m, c.x, c.y, d.radius, a0, a1, st)
        elif t in ("LWPOLYLINE", "POLYLINE"):
            self.polyline(e, f, st)
        elif t in ("ELLIPSE", "SPLINE"):
            self.path(make_path(e), f, st)
        elif t in ("HATCH", "MPOLYGON"):
            self.hatch(e, f, st)
        elif t in ("SOLID", "TRACE"):
            m = _ocs(e)
            p = [d.get(k) for k in ("vtx0", "vtx1", "vtx3", "vtx2")]
            r = _map(m, [(q.x, q.y) for q in p if q is not None])
            f.F.append(([r.tolist()], st, {}))
        elif t == "3DFACE":
            p = [d.get(k) for k in ("vtx0", "vtx1", "vtx2", "vtx3")]
            for a, b in zip(p, p[1:] + p[:1]):
                if a is not None and b is not None and (a - b).magnitude > 0:
                    f.L.append((a.x, a.y, b.x, b.y)), f.Ls.append(st)
        elif t == "INSERT":
            self.insert(e, f, st)
        elif t in ("TEXT", "ATTRIB"):
            self.text(e, f, st)
        elif t == "MTEXT":
            self.mtext(e, f, st)
        elif t.endswith("DIMENSION"):
            self.dimension(e, f, st)
        elif t == "WIPEOUT":
            r = [(v.x, v.y) for v in e.boundary_path_wcs()] if hasattr(e, "boundary_path_wcs") else []
            if len(r) > 2:
                f.F.append(([r], (st[0], (255, 255, 255), 0, "Continuous"), {"mask": True}))
        elif hasattr(e, "virtual_entities"):              # MLINE, LEADER, MULTILEADER, tables, …
            for q in e.virtual_entities():
                if q.dxf.get("layer", "0") == "0" and d.get("layer"):
                    q.dxf.layer = d.layer
                self.entity(q, f)
        else:
            self.left_out[t] = self.left_out.get(t, 0) + 1

    def path(self, p, f, st):
        """a path of lines and Bezier curves"""
        last = None
        for v in p.flattening(self.tol * .5, segments=8):
            q = (v.x, v.y)
            if last is not None and q != last:
                f.L.append((*last, *q)), f.Ls.append(st)
            last = q

    def polyline(self, e, f, st):
        m = _ocs(e)
        if e.dxftype() == "LWPOLYLINE":
            P = [tuple(v) for v in e.get_points("xyseb")]
            closed = bool(e.closed)
            cw = e.dxf.get("const_width", 0) or 0
            if cw:
                P = [(x, y, cw, cw, b) for x, y, _, _, b in P]
        else:
            if e.is_poly_face_mesh or e.is_polygon_mesh:
                return
            P = [(v.dxf.location.x, v.dxf.location.y, v.dxf.get("start_width", 0) or 0, v.dxf.get("end_width", 0) or 0, v.dxf.get("bulge", 0) or 0) for v in e.vertices
                 if not v.dxf.flags & 16]
            closed = bool(e.is_closed)
            dw = (e.dxf.get("default_start_width", 0) or 0, e.dxf.get("default_end_width", 0) or 0)
            P = [(x, y, a or dw[0], c or dw[1], b) for x, y, a, c, b in P]
        n = len(P)
        if n < 2:
            return
        wide = []
        for i in range(n if closed else n - 1):
            x0, y0, w0, w1, b = P[i]
            x1, y1 = P[(i + 1) % n][:2]
            if x0 == x1 and y0 == y1:
                continue
            arc = None
            if abs(b) > 1e-6:
                arc = _bulge(x0, y0, x1, y1, b)
            if w0 > 0 or w1 > 0:
                wide.append(((x0, y0), (x1, y1), w0, w1, arc))
            elif arc:
                _arc(f, m, *arc, st)
            else:
                q = _map(m, [(x0, y0), (x1, y1)])
                f.L.append((*q[0], *q[1])), f.Ls.append(st)
        if wide:
            self.wide(wide, closed and len(wide) == n, f, m, st)

    def wide(self, W, closed, f, m, st):
        """polylines with a width are painted areas (walls, arrow heads)"""
        from shapely.geometry import LineString
        same = max(max(w[2], w[3]) for w in W) - min(min(w[2], w[3]) for w in W) < 1e-9
        polys = []
        if same:
            chain, w = [W[0][0]], W[0][2]
            for a, b, _, _, arc in W:
                if chain[-1] != a:
                    polys.append(LineString(chain).buffer(w / 2, cap_style="flat", join_style="mitre")) if len(chain) > 1 else None
                    chain = [a]
                if arc:
                    p = curves.arc_points(*arc, tol=arc[2] * .002)
                    p = p if math.hypot(p[0][0] - a[0], p[0][1] - a[1]) < math.hypot(p[-1][0] - a[0], p[-1][1] - a[1]) else p[::-1]
                    chain += [tuple(q) for q in p[1:].tolist()]
                else:
                    chain.append(b)
            polys.append(LineString(chain).buffer(w / 2, cap_style="flat", join_style="mitre"))
        else:
            for (x0, y0), (x1, y1), w0, w1, _ in W:
                ln = math.hypot(x1 - x0, y1 - y0) or 1
                nx, ny = -(y1 - y0) / ln / 2, (x1 - x0) / ln / 2
                polys.append(shapes.Polygon([(x0 + nx * w0, y0 + ny * w0), (x0 - nx * w0, y0 - ny * w0), (x1 - nx * w1, y1 - ny * w1), (x1 + nx * w1, y1 + ny * w1)]).buffer(0))
        for p in shapes.parts(shapes.unary_union([q for q in polys if q is not None])):
            f.F.append(([_map(m, r).tolist() for r in shapes.rings_of(p)], st, {"wide": True}))

    def hatch(self, e, f, st):
        from ezdxf.path import from_hatch
        rings = []
        for p in from_hatch(e):
            r = [(v.x, v.y) for v in p.flattening(self.tol * .5, segments=8)]
            if len(r) > 2:
                rings.append(r)
        if not rings:
            return
        solid = bool(e.dxf.get("solid_fill", 0))
        extra = {} if solid else {"hatch": True, "pattern": str(e.dxf.get("pattern_name", "")), "strokes": self.strokes(e)}
        if solid and e.gradient is not None and getattr(e.gradient, "kind", 0):
            extra["pattern"] = "GRADIENT"
        for p in shapes.ring_polygons(rings, even_odd=e.dxf.get("hatch_style", 0) != 2):
            f.F.append((shapes.rings_of(p), st, extra))

    @staticmethod
    def strokes(e):
        """directions and distances of the lines of a hatch pattern, the closest ones first"""
        out = []
        for ln in getattr(e.pattern, "lines", None) or ():
            t = math.radians(ln.angle)
            gap = abs(-ln.offset[0] * math.sin(t) + ln.offset[1] * math.cos(t))
            if gap > 1e-9 and not any(abs((ln.angle - a + 90) % 180 - 90) < 1 for a, _ in out):
                out.append((ln.angle % 180, gap))
        return sorted(out, key=lambda q: q[1])[:4]

    def insert(self, e, f, st):
        d = e.dxf
        if self.hidden(d.get("layer", "0")) and self.lay.get(d.get("layer", "0").lower(), {}).get("off"):
            return
        g = self.block(d.name)
        sx, sy = d.get("xscale", 1) or 1, d.get("yscale", 1) or 1
        rot = math.radians(d.get("rotation", 0))
        m = _ocs(e)
        c, s = math.cos(rot), math.sin(rot)
        R = np.array([[c * sx, -s * sy], [s * sx, c * sy]])
        rows, cols = max(1, d.get("row_count", 1)), max(1, d.get("column_count", 1))
        for i in range(min(rows, 200)):
            for j in range(min(cols, 200)):
                ox, oy = j * d.get("column_spacing", 0), i * d.get("row_spacing", 0)
                t = np.array([d.insert.x + c * ox - s * oy, d.insert.y + s * ox + c * oy])
                M = np.column_stack([m[:, :2] @ R, m[:, :2] @ t + m[:, 2]])
                q = placed(g, M, st)
                f.L += q.L
                f.Ls += q.Ls
                f.A += q.A
                f.As += q.As
                f.F += q.F
                f.T += q.T
                f.B += q.B
                f.M += q.M
                name = d.name
                if not name.startswith("*") or name.upper().startswith("*U"):
                    f.B.append((self.true_name(e, name), M, st))
        for a in e.attribs:
            if not a.is_invisible and not self.hidden(a.dxf.get("layer", "0")):
                if a.has_embedded_mtext_entity:
                    self.mtext(a.virtual_mtext_entity(), f, self.style(a))
                else:
                    self.text(a, f, self.style(a))

    def true_name(self, e, name):
        """dynamic blocks are stored under names like *U12: the name of the block they were made from"""
        if not name.startswith("*"):
            return name
        try:
            b = self.doc.blocks.get(name).block_record
            for tag in b.get_xdata("AcDbBlockRepBTag"):
                if tag.code == 1005:
                    o = self.doc.entitydb.get(tag.value)
                    return o.dxf.name
        except Exception:
            pass
        return name

    # ------------------------------------------------------------ text
    def width(self, s, h, factor=1.0):
        k = round(h, 6)
        if k not in self.fonts:
            try:
                self.fonts[k] = fonts.make_font("DejaVuSans.ttf", h, 1.0)
            except Exception:
                self.fonts[k] = None
        q = self.fonts[k]
        try:
            return q.text_width(s) * factor * .92
        except Exception:
            return len(s) * h * .82 * factor

    def text(self, e, f, st):
        d = e.dxf
        s = e.plain_text() if hasattr(e, "plain_text") else d.text
        if not s.strip():
            return
        m = _ocs(e)
        h = d.get("height", 1) or 1
        w = self.width(s, h, d.get("width", 1) or 1)
        al, p1, p2 = e.get_placement()
        n = al.name
        p = p1
        rot = d.get("rotation", 0)
        if n in ("ALIGNED", "FIT") and p2 is not None:
            v = p2 - p1
            rot, w = math.degrees(math.atan2(v.y, v.x)), max(v.magnitude, 1e-9)
            x0 = 0
        else:
            x0 = -w / 2 if "CENTER" in n else -w if "RIGHT" in n else 0
        y0 = -h if n.startswith("TOP") else -h / 2 if n.startswith("MIDDLE") else 0
        if n == "MIDDLE":
            x0 = -w / 2
        f.T.append(_text(s, m, (p.x, p.y), rot, x0, y0, w, h, st, d.get("text_generation_flag", 0) & 2))

    def mtext(self, e, f, st):
        d = e.dxf
        h = d.get("char_height", 1) or 1
        lines = []
        wide = d.get("width", 0) or 0
        for s in e.plain_text(split=True):
            s = s.replace("\t", " ").rstrip()
            if wide > 0 and s and self.width(s, h) > wide * 1.15:
                cur = ""
                for q in s.split(" "):
                    if cur and self.width(cur + " " + q, h) > wide * 1.08:
                        lines.append(cur)
                        cur = q
                    else:
                        cur = (cur + " " + q).strip()
                lines.append(cur)
            else:
                lines.append(s)
        hs = [float(v) for v in re.findall(r"\\H([\d.]+);", e.text)]     # sizes set inside the text
        rel = [float(v) for v in re.findall(r"\\H([\d.]+)x;", e.text)]
        if hs and min(hs) > 0:
            h = max(hs) if len(lines) == 1 else h
        elif rel and len(lines) == 1:
            h *= max(rel)
        ap = d.get("attachment_point", 1)
        step = h * 5 / 3 * (d.get("line_spacing_factor", 1) or 1)
        tall = h + step * (len(lines) - 1)
        col, row = (ap - 1) % 3, (ap - 1) // 3
        top = 0 if row == 0 else tall / 2 if row == 1 else tall
        rot = e.get_rotation() if hasattr(e, "get_rotation") else d.get("rotation", 0)
        p = d.insert
        m = np.array([[1.0, 0, 0], [0, 1, 0]])            # MTEXT is in world coordinates
        if d.get("extrusion") is not None and d.extrusion.z < 0:
            m = _ocs(e)
            rot = -rot if d.hasattr("text_direction") else rot
        for i, s in enumerate(lines):
            if s.strip():
                w = self.width(s, h)
                f.T.append(_text(s, m, (p.x, p.y), rot, (0, -w / 2, -w)[col], top - h - i * step, w, h, st, 0))

    def dimension(self, e, f, st):
        shown = None
        g = Flat()
        for q in e.virtual_entities():                    # its picture, as the program drew it
            if q.dxftype() in ("TEXT", "MTEXT") and shown is None:
                shown = (q.plain_text() if q.dxftype() == "TEXT" else " ".join(q.plain_text(split=True))).strip()
            self.entity(q, g)
        n = len(f.T)
        f.L += g.L
        f.Ls += g.Ls
        f.A += g.A
        f.As += g.As
        f.F += g.F
        f.T += g.T
        d = e.dxf
        kind = d.get("dimtype", 0) & 7
        if kind in (0, 1) and d.hasattr("defpoint2") and d.hasattr("defpoint3"):
            a, b, c = d.defpoint2, d.defpoint3, d.defpoint
            if kind == 0:
                t = math.radians(d.get("angle", 0))
                u = (math.cos(t), math.sin(t))
            else:
                v = b - a
                u = (v.x / (v.magnitude or 1), v.y / (v.magnitude or 1))
            s0, s1 = a.x * u[0] + a.y * u[1], b.x * u[0] + b.y * u[1]
            k = c.x * -u[1] + c.y * u[0]
            P = [(s * u[0] - k * u[1], s * u[1] + k * u[0]) for s in (s0, s1)]
            if shown is None:
                shown = d.get("text", "") or ""
            if shown and abs(s1 - s0) > 0:
                f.M.append((P[0], P[1], shown, n if len(f.T) > n else None))


# ------------------------------------------------------------------------------------------------ numbers
def _ocs(e):
    """2 x 3 matrix from the entity's own plane to the world (mirrored entities have an extrusion of -z)"""
    x = e.dxf.get("extrusion")
    if x is None or (abs(x.x) < 1e-9 and abs(x.y) < 1e-9 and x.z > 0):
        return np.array([[1.0, 0, 0], [0, 1, 0]])
    o = e.ocs()
    a, b = o.to_wcs((1, 0, 0)), o.to_wcs((0, 1, 0))
    z = e.dxf.get("elevation", 0)
    z = z if isinstance(z, (int, float)) else getattr(z, "z", 0)
    c = o.to_wcs((0, 0, z))
    return np.array([[a.x, b.x, c.x], [a.y, b.y, c.y]])


def _map(m, P):
    P = np.asarray(P, float).reshape(-1, 2)
    return P @ m[:, :2].T + m[:, 2]


def _bulge(x0, y0, x1, y1, b):
    """polyline segment with a bulge -> cx, cy, r, a0, a1 (CCW)"""
    dx, dy = x1 - x0, y1 - y0
    c = math.hypot(dx, dy)
    k = (1 - b * b) / (4 * b)
    cx, cy = (x0 + x1) / 2 - dy * k, (y0 + y1) / 2 + dx * k
    r = c * (1 + b * b) / (4 * abs(b))
    a0, a1 = math.degrees(math.atan2(y0 - cy, x0 - cx)), math.degrees(math.atan2(y1 - cy, x1 - cx))
    if b < 0:
        a0, a1 = a1, a0
    return cx, cy, r, a0 % 360, a0 % 360 + (a1 - a0) % 360


def _similar(m):
    """a matrix that turns, mirrors and scales evenly -> (scale, turn in degrees, mirrored?) or None"""
    a, b, c, d = m[0, 0], m[0, 1], m[1, 0], m[1, 1]
    s, t = math.hypot(a, c), math.hypot(b, d)
    if s <= 0 or abs(s - t) > 1e-3 * max(s, t) or abs(a * b + c * d) > 1e-3 * s * t:
        return None
    return s, math.degrees(math.atan2(c, a)), a * d - b * c < 0


def _arc(f, m, cx, cy, r, a0, a1, st):
    if r <= 0:
        return
    q = _similar(m)
    if q is None:                                         # squeezed: an ellipse, given as short lines
        t = np.radians(np.linspace(a0, a1, max(8, int((a1 - a0) / 7.5)) + 1))
        P = _map(m, np.stack([cx + r * np.cos(t), cy + r * np.sin(t)], 1)).tolist()
        for a, b in zip(P, P[1:]):
            f.L.append((*a, *b)), f.Ls.append(st)
        return
    s, turn, mir = q
    c = _map(m, [(cx, cy)])[0]
    if a1 - a0 >= 359.999:
        a, b = 0.0, 360.0
    elif mir:
        a, b = turn - a1, turn - a0
    else:
        a, b = turn + a0, turn + a1
    if b - a < 360:
        a, b = a % 360, a % 360 + b - a
    f.A.append((float(c[0]), float(c[1]), r * s, a, b)), f.As.append(st)


def _text(s, m, p, rot, x0, y0, w, h, st, mirrored):
    c, q = math.cos(math.radians(rot)), math.sin(math.radians(rot))
    R = np.array([[c, -q], [q, c]])
    M = np.column_stack([m[:, :2] @ R, _map(m, [p])[0]])
    return {"s": s, "m": M, "box": (x0, y0, x0 + w, y0 + h), "h": h, "style": st, "mir": bool(mirrored)}


def placed(g, M, st):
    """a flattened block placed by the matrix M (2 x 3); what is on layer 0 or 'by block' takes the style of the insert"""
    f = Flat()
    memo = {}

    def sty(s):
        r = memo.get(s)
        if r is None:
            layer, color, pen, dash = s
            if layer is None:
                layer = st[0]
                if color == "layer":
                    color = st[1] if st[0] is None else "layer"
            if color is None:
                color = st[1]
            r = memo[s] = (layer, color, st[2] if pen == -2 else pen, st[3] if str(dash).upper() == "BYBLOCK" else dash)
        return r
    if g.L:
        L = np.asarray(g.L, float)
        a, b = L[:, :2] @ M[:, :2].T + M[:, 2], L[:, 2:] @ M[:, :2].T + M[:, 2]
        f.L = np.concatenate([a, b], 1).tolist()
        f.Ls = [sty(s) for s in g.Ls]
    for a, s in zip(g.A, g.As):
        _arc(f, M, *a, sty(s))
    q = _similar(M) or (math.sqrt(abs(np.linalg.det(M[:, :2]))), 0.0, False)
    turn = lambda x: {**x, "strokes": [((q[1] - a if q[2] else q[1] + a) % 180, d * q[0]) for a, d in x["strokes"]]} if x.get("strokes") else x
    f.F = [([_map(M, r).tolist() for r in rings], sty(s), turn(x)) for rings, s, x in g.F]
    f.T = [{**t, "m": np.column_stack([M[:, :2] @ t["m"][:, :2], _map(M, [t["m"][:, 2]])[0]]), "style": sty(t["style"])} for t in g.T]
    f.B = [(n, np.column_stack([M[:, :2] @ m[:, :2], _map(M, [m[:, 2]])[0]]), sty(s)) for n, m, s in g.B]
    f.M = [(*_map(M, [a, b]).tolist(), s, None) for a, b, s, _ in g.M]
    return f


# ------------------------------------------------------------------------------------------------ the file
def load(path):
    try:
        doc = ezdxf.readfile(str(path))
    except (ezdxf.DXFStructureError, ezdxf.DXFError, UnicodeDecodeError, ValueError):
        doc, _ = recover.readfile(str(path))
    return doc


def read_space(doc, space, sheet):
    """-> (Drawing of the whole space in file units, the reader)"""
    r = Reader(doc)
    unit = doc.header.get("$INSUNITS", 0)
    guess = UNIT.get(unit, (None, None))[1]
    r.tol = .002 * guess if guess else .5                 # curves become lines no farther than 2 mm from them
    f = r.space(space)
    D = Drawing(sheet, "vector")
    memo = {}

    def sty(s, fill=False):
        k = (s, fill)
        if k not in memo:
            layer, color, pen, dash = s
            q = r.lay.get((layer or "0").lower(), {})
            rgb = q.get("rgb", (0, 0, 0)) if color in ("layer", None) else color
            c = tuple(v / 255 for v in rgb)
            if not fill and luma("#%02x%02x%02x" % tuple(rgb)) > .93:
                c = (0, 0, 0)                             # white lines are meant for a black screen
            p = q.get("pen", -3) if pen == -1 else pen
            p = 25 if p < 0 else p
            ln = q.get("dash", "Continuous") if str(dash).upper() in ("BYLAYER", "BYBLOCK") else dash
            memo[k] = D.style(q.get("name", layer or "0"), 0 if fill else p / 100, None if fill else c, c if fill else None, None if fill else _pattern(doc, ln))
        return memo[k]
    ok = lambda s: not r.hidden(s[0])
    D.lines = [(*map(float, l), sty(s)) for l, s in zip(f.L, f.Ls) if ok(s)]
    arcs = [(*a, sty(s)) for a, s in zip(f.A, f.As) if ok(s)]
    if D.lines:                                           # splines and curves that were exploded into short lines
        L = np.array([l[:4] for l in D.lines])
        S = np.array([l[4] for l in D.lines])
        size = float(max(np.ptp(L[:, [0, 2]]), np.ptp(L[:, [1, 3]])))
        keep, more = curves.lines_to_arcs(L, S, r.tol * 2, min(size * .02, (guess or 1000) * 1.0))
        D.lines = [l for l, k in zip(D.lines, keep.tolist()) if k]
        arcs += more
    D.arcs = curves.merge_arcs(arcs, r.tol)
    masks = []
    for rings, s, x in f.F:
        if not ok(s) and not x.get("mask"):
            continue
        g = {"rings": rings, "style": sty(s, True)}
        g.update({k: v for k, v in x.items() if k in ("hatch", "pattern", "strokes")})
        if len(rings) == 1:
            c = shapes.as_circle(rings[0], r.tol * 2)
            if c:
                g["circle"] = c
        if x.get("mask"):
            masks.append(rings[0])
        D.fills.append(g)
    texts = [t for t in f.T if ok(t["style"])]
    strings = words.decode_old([t["s"] for t in texts])
    if visual_order(strings):
        strings = [words.logical(s) for s in strings]
    for t, s in zip(texts, strings):
        s = words.clean(s)
        if s:
            D.texts.append(_place(t, s, sty(t["style"])))
    for n, m, s in f.B:
        if ok(s):
            q = _similar(m)
            sx, sy = math.hypot(m[0, 0], m[1, 0]), math.hypot(m[0, 1], m[1, 1])
            if np.linalg.det(m[:, :2]) < 0:
                sy = -sy
            D.blocks.append({"name": n, "at": [float(m[0, 2]), float(m[1, 2])], "rot": round(math.degrees(math.atan2(m[1, 0], m[0, 0])) % 360, 3),
                             "sx": round(sx, 5), "sy": round(sy, 5), "layer": s[0] or "0", "even": q is not None})
    D.measured = [(tuple(a), tuple(b), s) for a, b, s, _ in f.M]
    return D, r, unit


def _pattern(doc, name):
    if not name or str(name).lower() in ("continuous", "bylayer", "byblock"):
        return None
    try:
        lt = doc.linetypes.get(name)
        v = [abs(t.value) for t in lt.pattern_tags.tags if t.code == 49]
        return [round(x, 4) for x in v[:8]] or None
    except Exception:
        return [1, 1]


def _place(t, s, style):
    m, (x0, y0, x1, y1) = t["m"], t["box"]
    if t["mir"]:
        x0, x1 = -x1, -x0
    P = _map(m, [(x0, y0), (x1, y0), (x1, y1), (x0, y1)])
    k = math.sqrt(abs(np.linalg.det(m[:, :2]))) or 1
    u = m[:, 0] if np.linalg.det(m[:, :2]) > 0 else -m[:, 0]        # text in a mirrored block is read the right way round
    c = P.mean(0)
    return {"s": s, "at": (float(c[0]), float(c[1])), "h": float(t["h"] * k), "rot": math.degrees(math.atan2(u[1], u[0])) % 360,
            "box": (float(P[:, 0].min()), float(P[:, 1].min()), float(P[:, 0].max()), float(P[:, 1].max())), "conf": 1.0, "style": style}


_FINAL = "םןץףך"


def visual_order(S):
    """Hebrew stored from left to right as it looks? Final letters stand at the beginning of words then"""
    first = last = 0
    for s in S:
        for w in re.findall(r"[\u05d0-\u05ea]{2,}", s):
            first += w[0] in _FINAL
            last += w[-1] in _FINAL
    known = sum(1 for s in S for w in ("משרד", "קומה", "קומת", "תכנית", "תוכנית", "מבואה", "מעלית", "מדרגות", "חדר") if w in s)
    turned = sum(1 for s in S for w in ("משרד", "קומה", "קומת", "תכנית", "תוכנית", "מבואה", "מעלית", "מדרגות", "חדר") if w[::-1] in s)
    return first + 2 * turned > last + 2 * known


def read_file(path, opt):
    """a DXF file -> its drawings (floors side by side are taken apart)"""
    import parts
    doc = load(path)
    msp = doc.modelspace()
    D, r, unit = read_space(doc, msp, path.name)
    if len(D.lines) + len(D.fills) + len(D.arcs) < 20:    # everything drawn in a layout
        best = None
        for lay in doc.layouts:
            if lay.name != "Model":
                q = read_space(doc, lay, path.name)
                if best is None or len(q[0].lines) > len(best[0].lines):
                    best = q
        if best and len(best[0].lines) > len(D.lines):
            D, r, unit = best
    if r.left_out:
        D.meta["left_out"] = r.left_out
    name, per_m = UNIT.get(unit, (None, None))
    if per_m:
        D.meta["units_vote"] = (per_m, .8)
    D.meta["units"] = name
    xs = [v for l in D.lines for v in (l[0], l[2])] or [v for t in D.texts for v in (t["at"][0],)] or [0, 1]
    ys = [v for l in D.lines for v in (l[1], l[3])] or [v for t in D.texts for v in (t["at"][1],)] or [0, 1]
    D = D.moved(-min(xs), -min(ys))
    D.size = (max(xs) - min(xs), max(ys) - min(ys))
    out = parts.split(D, windows(doc, D) if msp else [])
    for q in out:
        q.styles = [dict(s) for s in q.styles]
        q.picture = lambda f, k, q=q: _picture(q, f, k)
        q.finish = lambda q=q: finish(q)
    return out


def finish(D):
    """line weights are millimetres on paper: they become file units as on a 1:100 print, when the scale is known"""
    for s in D.styles:
        s["width"] = round(s["width"] * .1 * (D.per_m or 0), 4)


def windows(doc, D):
    """what the layouts show of model space: [(name, box in D, texts of the layout)]"""
    out = []
    for lay in doc.layouts:
        if lay.name == "Model":
            continue
        T = [e.dxf.text if e.dxftype() == "TEXT" else e.plain_text() for e in lay.query("TEXT MTEXT")]
        for ins in lay.query("INSERT"):
            T += [a.dxf.text for a in ins.attribs]
        for v in lay.query("VIEWPORT"):
            d = v.dxf
            if d.get("id", 2) == 1 or d.get("status", 1) == 0 or not d.get("view_height"):
                continue
            h = d.view_height
            w = h * d.width / d.height if d.height else h
            c = d.view_center_point
            t = d.get("view_target_point", (0, 0, 0))
            x, y = c.x + t[0] - D.origin[0], c.y + t[1] - D.origin[1]
            if d.get("view_twist_angle", 0) % 90 == 0:
                if d.get("view_twist_angle", 0) % 180 == 90:
                    w, h = h, w
                out.append((lay.name, (x - w / 2, y - h / 2, x + w / 2, y + h / 2), [words.clean(s) for s in T if s.strip()], w * h))
    out.sort(key=lambda v: -v[3])
    return [v[:3] for v in out]


def _picture(D, f, k):
    import cv2

    import view
    im = view.render(D, px=max(D.size) * k, plain=True)
    cv2.imwrite(f, im)


__all__ = ["read_file", "Path"]
