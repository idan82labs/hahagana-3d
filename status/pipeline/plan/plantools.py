#!/usr/bin/env python3
"""plantools - digitising toolkit for the STATUS floor plans (team Plans).

All coordinates are metres in the building frame B (CONTRACT section 1): x along the SW facade towards SE,
y plan-up towards NE.  `page` arguments accept a brochure page number (17..22) or a level id ("L02").

QUICK START (python)
    import sys; sys.path.insert(0, "/home/user/hahagana-3d/status/pipeline/plan"); import plantools as pt
    img = pt.crop("L02", 0, 0, 24, 14, 62, grid=1, out="/tmp/x.png")      # look at the plan (then Read the png)
    w   = pt.snap_line("L02", (0.2, 8.05), (6.6, 8.05))                   # -> {'a','b','t','t_nom','rms','coverage','gaps',...}
    P   = pt.load_level("L02")                                            # common.json + differences + L02.json, merged
    W   = pt.tidy_walls(my_walls, P)                                      # extend/trim ends: corners, T-joints, columns, facade
    r   = pt.net_poly(P, seed=(3, 4))                                     # room polygon (wall face to wall face) around a point
    A   = pt.gross_areas(P)                                               # areas by the brochure's rule, to compare with area_printed
    hits= pt.find_symbols("L02", "chair_task", region=(0, 0, 24, 14))     # furniture symbols with centre + rot

QUICK START (shell)
    plantools.py crop L02 out.png x0 y0 x1 y1 [ppm] [--grid 1] [--dims] [--layer clean|full]
    plantools.py stack out.png x0 y0 x1 y1 [ppm] [--pages 18,19,20]       same region of several pages under each other
    plantools.py overlay L02 out.png [x0 y0 x1 y1] [--ppm 60] [--no-layout] [--layout plan]
    plantools.py audit L02                                                machine check, table + pass/fail counts
    plantools.py dims L02 | labels L02                                    printed dimensions / printed room labels, exact, in B
    plantools.py snap L02 ax ay bx by [--search .12] [--t .15]
    plantools.py symbols L02 chair_task [x0 y0 x1 y1] [--angles 0,90,180,270]
    plantools.py templates [--build]                                      list (or re-cut) the symbol templates
    plantools.py room L02 x y                                             net polygon + net/gross area around a point
    plantools.py merge L02 out.json                                       write the merged level (common + own file)

RASTERS  pages 18-21 = raster line work (tiles) + vector dimensions/text;  page 22 = one raster, no dimensions;
    page 17 = pure vector CAD (exact, `vec17()` returns its paths in B).  layer="clean" (default) shows the line work only,
    "full" the printed page.  Raster line positions are quantised to about +-1 cm; the vector dimensions are exact to 2 mm.
WALLS    a wall is the rectangle a->b x t (flat ends).  Ends are already extended/trimmed so that the plain union of all
    rectangles and solids is the plan's poche: no mitring needed.  Walls run THROUGH door openings; a door names its wall
    and cuts w metres (clear width) centred on c.
ROOMS    `poly` is the net polygon (between wall faces, columns not cut out), `area_poly` its area, `area_gross` the area by
    the brochure's rule, which is what `area_printed` must be compared with (see AREA RULE at `gross_areas`).
LEVELS   floors 2-10: data/plan/common.json holds everything shared (its "scope" says what), "differences"[level] the ops for the
    pages that deviate; Lxx.json only adds, replaces (same id) or drops ("remove":["id",..]) entries.  Always read a level
    with load_level(), never the two files by hand.  L07-L10 use L06.json.  L01 (and L00, L11) are complete on their own.
KEYS beyond CONTRACT 3.1  walls: h (own height if the wall does not reach the ceiling), cubicle;  doors: hinge2/open_to2 (second
    leaf), leaf (door|cupboard|cubicle), lift;  rooms: area_poly (net), area_gross (brochure rule), area_with (rooms that the same
    label covers), area_check:false (label cannot be checked), label (text position), holes;  facade: side, depth, profile, piers,
    windows[].sash (vent|fixed|open), blocked;  fixtures/symbols: uid, room;  everywhere: "assumed":true = not on the plan,
    "drawn":false = the page omits it although it must exist, note.
"""
import copy, importlib, json, math, os, pickle, re, sys, warnings
from collections import Counter
from pathlib import Path

import cv2
import numpy as np
from scipy.ndimage import map_coordinates
from shapely.geometry import LineString, MultiPolygon, Point, Polygon, box
from shapely.ops import unary_union

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "pipeline/lib"))
import frames as F  # noqa: E402

SCRATCH = Path(os.environ.get("SCRATCH", "/tmp/claude-0/s/725425805060/scratchpad"))
WORK = SCRATCH / "plans"
CACHE = WORK / "cache"
TPL_DIR = WORK / "templates"
PDF = SCRATCH / "pdf/src.pdf"
DATA = ROOT / "data"
PAGE = {"L01": 17, "L02": 18, "L03": 19, "L04": 20, "L05": 21, "L06": 22, "L07": 22, "L08": 22, "L09": 22, "L10": 22}
LEVEL = {17: "L01", 18: "L02", 19: "L03", 20: "L04", 21: "L05", 22: "L06"}
EXTENT = (-1.0, -1.2, 73.0, 40.0)            # region that contains every floor
_REG = json.loads((DATA / "plan/registration.json").read_text())
LISTS = ("walls", "solids", "doors", "facade", "stairs", "elevators", "rooms", "fixtures", "symbols", "dims")
key_of = lambda lst, e: e.get("uid") if lst in ("fixtures", "symbols") else e.get("id")      # a fixture's "id" is its catalogue id


def page_of(p):
    return PAGE[p] if isinstance(p, str) and p in PAGE else int(p)


def level_of(p):
    return p if isinstance(p, str) and p.startswith("L") else LEVEL[int(p)]


# --------------------------------------------------------------------------------------------------------------- pages
_mem = {}


def _fitz():
    if "pdf" not in _mem:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            import pymupdf
        _mem["pdf"] = (pymupdf, pymupdf.open(str(PDF)))
    return _mem["pdf"]


def reg(page):
    """raster registration: (u0, v0, m_per_px); u = u0 + x/mpp, v = v0 - y/mpp in continuous px (array index = u - 0.5)"""
    page = page_of(page)
    u0, v0 = F.b2px(page, 0.0, 0.0)
    return u0, v0, F.m_per_px(page)


def _build_clean(page):
    """raster tiles of the page only (no dimension lines, no text), on the 300-dpi page grid"""
    fz, d = _fitz()
    p = d[page - 1]
    K, W, H = 300 / 72, 4167, 2500
    out = np.full((H, W, 3), 255, np.uint8)
    for i in p.get_image_info(xrefs=True):
        if i["xref"] == 288:                 # page furniture (logo strip), not the plan
            continue
        ex = d.extract_image(i["xref"])
        pm = fz.Pixmap(d, i["xref"])
        if pm.colorspace is None or pm.colorspace.n != 3 or pm.alpha:
            pm = fz.Pixmap(fz.csRGB, pm)
        a = np.frombuffer(pm.samples, np.uint8).reshape(pm.h, pm.w, pm.n)[..., :3][..., ::-1]
        if ex.get("smask"):                  # transparent page background -> white
            sm = fz.Pixmap(d, ex["smask"])
            al = np.frombuffer(sm.samples, np.uint8).reshape(sm.h, sm.w, -1)[..., :1].astype(np.float32) / 255
            if al.shape[:2] == a.shape[:2]:
                a = np.clip(a * al + 255 * (1 - al), 0, 255).astype(np.uint8)
        x0, y0, x1, y1 = i["bbox"]
        sx, sy = (x1 - x0) * K / pm.w, (y1 - y0) * K / pm.h
        A = np.float64([[sx, 0, x0 * K + .5 * sx - .5], [0, sy, y0 * K + .5 * sy - .5]])
        xa, xb = max(0, round(x0 * K)), min(W, round(x1 * K))
        ya, yb = max(0, round(y0 * K)), min(H, round(y1 * K))
        if xb <= xa or yb <= ya:
            continue
        A[0, 2] -= xa
        A[1, 2] -= ya
        out[ya:yb, xa:xb] = cv2.warpAffine(a, A, (xb - xa, yb - ya), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
    return out


def page_image(page, layer="clean"):
    """300-dpi BGR page raster. layer 'full' = printed page, 'clean' = line work without dimensions and labels"""
    page = page_of(page)
    if page == 17:
        layer = "full"
    key = (page, layer)
    if key not in _mem:
        if layer == "full":
            _mem[key] = cv2.imread(str(SCRATCH / f"pdf/pages/p-{page}.png"))
        else:
            f = CACHE / f"clean-{page}.png"
            if not f.exists():
                CACHE.mkdir(parents=True, exist_ok=True)
                tmp = f.with_name(f".{os.getpid()}-{f.name}")
                cv2.imwrite(str(tmp), _build_clean(page))
                os.replace(tmp, f)
            _mem[key] = cv2.imread(str(f))
        assert _mem[key] is not None, f"cannot read page {page}"
    return _mem[key]


def _decorate(o, x0, y0, x1, y1, ppm, grid, labels=True):
    H, W = o.shape[:2]
    ov = o.copy()
    gx = np.arange(math.ceil(x0 / grid - 1e-9), math.floor(x1 / grid + 1e-9) + 1) * grid
    gy = np.arange(math.ceil(y0 / grid - 1e-9), math.floor(y1 / grid + 1e-9) + 1) * grid
    col = lambda g: (0, 0, 255) if abs(g / (5 * grid) - round(g / (5 * grid))) < 1e-6 else (0, 140, 255)
    for g in gx:
        i = int(round((g - x0) * ppm)); cv2.line(ov, (i, 0), (i, H), col(g), 1)
    for g in gy:
        j = int(round((y1 - g) * ppm)); cv2.line(ov, (0, j), (W, j), col(g), 1)
    o[:] = cv2.addWeighted(ov, .4, o, .6, 0)
    if labels:
        for g in gx:
            cv2.putText(o, f"{g:.4g}", (int(round((g - x0) * ppm)) + 2, 12), cv2.FONT_HERSHEY_SIMPLEX, .42, (0, 0, 200), 1, cv2.LINE_AA)
        for g in gy:
            cv2.putText(o, f"{g:.4g}", (2, int(round((y1 - g) * ppm)) - 3), cv2.FONT_HERSHEY_SIMPLEX, .42, (200, 0, 0), 1, cv2.LINE_AA)


def crop(page, x0, y0, x1, y1, px_per_m=100, grid=None, layer="clean", dims=False, out=None):
    """Region of a plan as BGR image, geometrically exact: pixel (i,j) shows x = x0+(i+.5)/ppm, y = y1-(j+.5)/ppm.
    grid = spacing of a labelled metre grid (e.g. 1 or 0.5); dims=True draws the printed dimensions; out = png path."""
    page = page_of(page)
    x0, x1, y0, y1 = min(x0, x1), max(x0, x1), min(y0, y1), max(y0, y1)
    W, H = int(round((x1 - x0) * px_per_m)), int(round((y1 - y0) * px_per_m))
    u0, v0, m = reg(page)
    if page == 17:                           # render the vectors at the requested scale
        fz, d = _fitz()
        K = 72 / 300
        z = px_per_m * m / K                 # output px per point
        X0, Y0 = (u0 + x0 / m) * K, (v0 - y1 / m) * K
        pm = d[16].get_pixmap(matrix=fz.Matrix(z, z), clip=fz.Rect(X0, Y0, X0 + (x1 - x0) / m * K, Y0 + (y1 - y0) / m * K), alpha=False)
        a = np.frombuffer(pm.samples, np.uint8).reshape(pm.h, pm.w, 3)[..., ::-1]
        # get_pixmap snaps the clip to whole pixels: undo the sub-pixel shift
        A = np.float64([[1, 0, X0 * z - pm.x], [0, 1, Y0 * z - pm.y]])
        o = cv2.warpAffine(a, A, (W, H), flags=cv2.WARP_INVERSE_MAP | cv2.INTER_LINEAR, borderValue=(255, 255, 255))
    else:
        s = 1 / m / px_per_m
        A = np.float64([[s, 0, u0 + (x0 + .5 / px_per_m) / m - .5], [0, s, v0 - (y1 - .5 / px_per_m) / m - .5]])
        src = page_image(page, layer)
        if s > 1.5:                          # shrinking: low-pass first
            src = cv2.GaussianBlur(src, (0, 0), .35 * s)
        o = cv2.warpAffine(src, A, (W, H), flags=cv2.WARP_INVERSE_MAP | (cv2.INTER_CUBIC if s < 1 else cv2.INTER_LINEAR), borderValue=(255, 255, 255))
    if grid:
        _decorate(o, x0, y0, x1, y1, px_per_m, float(grid))
    if dims:
        _draw_dims(o, _dims_of(page), x0, y1, px_per_m)
    if out:
        cv2.imwrite(str(out), o)
    return o


def stack(pages, x0, y0, x1, y1, px_per_m=80, grid=1, dims=False, out=None):
    """the same region of several pages under each other (page number in red)"""
    r = []
    for p in pages:
        o = crop(p, x0, y0, x1, y1, px_per_m, grid=grid, dims=dims)
        cv2.putText(o, f"p{page_of(p)}", (30, 34), cv2.FONT_HERSHEY_SIMPLEX, .8, (0, 0, 255), 2, cv2.LINE_AA)
        r += [o, np.zeros((4, o.shape[1], 3), np.uint8)]
    o = np.vstack(r[:-1])
    if out:
        cv2.imwrite(str(out), o)
    return o


# ------------------------------------------------------------------------------------------------- vector content
def vec17():
    """page 17 (floor 1) vectors in B: list of dict(k, type 'f'|'s'|'fs', fill, color, width, items) with items
    ('l',p,q) line, ('c',p0,p1,p2,p3) Bezier, ('re',x0,y0,x1,y1) rectangle, ('qu',p,q,r,s) quad. Wall poche fill is
    (.443,.486,.537); thin black lines (furniture, doors, glazing) have width .06"""
    if "v17" not in _mem:
        f = CACHE / "vec17.pkl"
        if f.exists():
            _mem["v17"] = pickle.loads(f.read_bytes())
        else:
            _, d = _fitz()
            q = _REG["17"]["vec"]
            B = lambda P: ((P.x - q["x0_pt"]) * q["cm_per_pt"] / 100, (q["y0_pt"] - P.y) * q["cm_per_pt"] / 100)
            out = []
            for k, x in enumerate(d[16].get_drawings()):
                its = []
                for it in x["items"]:
                    if it[0] in "lc":
                        its.append((it[0],) + tuple(B(P) for P in it[1:]))
                    elif it[0] == "re":
                        a, b = B(it[1].tl), B(it[1].br)
                        its.append(("re", min(a[0], b[0]), min(a[1], b[1]), max(a[0], b[0]), max(a[1], b[1])))
                    elif it[0] == "qu":
                        its.append(("qu",) + tuple(B(P) for P in (it[1].ul, it[1].ur, it[1].lr, it[1].ll)))
                out.append(dict(k=k, type=x["type"], fill=tuple(round(v, 3) for v in (x.get("fill") or ())),
                                color=tuple(round(v, 3) for v in (x.get("color") or ())), width=x.get("width"), items=its))
            CACHE.mkdir(parents=True, exist_ok=True)
            f.write_bytes(pickle.dumps(out))
            _mem["v17"] = out
    return _mem["v17"]


_NUM = re.compile(r"\d{2,4}$")
_CTRL = re.compile(r"[\u200e\u200f\u202a-\u202e\s]+")


def _text(page):
    """[(string, x, y, dir)] of the page's text lines, centre in page points"""
    key = ("txt", page)
    if key not in _mem:
        _, d = _fitz()
        o = []
        for b in d[page - 1].get_text("rawdict")["blocks"]:
            for l in b.get("lines", []):
                t = "".join(c["c"] for s in l["spans"] for c in s["chars"])
                q = l["bbox"]
                o.append((_CTRL.sub(" ", t).strip(), (q[0] + q[2]) / 2, (q[1] + q[3]) / 2, l["dir"]))
        _mem[key] = o
    return _mem[key]


def _dims_of(page):
    """[(printed cm | None, a, b, exact length cm)] of the page's dimension lines, in B"""
    key = ("dims", page)
    if key in _mem:
        return _mem[key]
    r = []
    if page in (18, 19, 20, 21):
        _, d = _fitz()
        q = _REG[str(page)]["vec"]
        K = q["cm_per_pt"]
        seg = []
        for x in d[page - 1].get_drawings():
            if x["type"] == "s" and .225 <= (x.get("width") or 0) < .3:
                seg += [(np.array((i[1].x, i[1].y)), np.array((i[2].x, i[2].y))) for i in x["items"] if i[0] == "l"]
        L = [float(np.linalg.norm(b - a)) for a, b in seg]
        c = Counter((round(p[0], 2), round(p[1], 2)) for (a, b), l in zip(seg, L) if .6 < l < .72 for p in (a, b))
        ends = np.array([k for k, v in c.items() if v >= 2])
        near = lambda p: int(np.hypot(*(ends - p).T).min() < .03)
        nums = [(int(t), x, y) for t, x, y, _ in _text(page) if _NUM.match(t) and int(t) >= 50]
        used, cand = set(), []
        for (a, b), l in zip(seg, L):
            if l < 2.6:
                continue
            n = near(a) + near(b)
            if n and not any((np.allclose(a, u[0], atol=.02) and np.allclose(b, u[1], atol=.02)) or
                             (np.allclose(a, u[1], atol=.02) and np.allclose(b, u[0], atol=.02)) for u in cand):
                cand.append((a, b, l, n))
        cand.sort(key=lambda u: -u[3])       # lines with ticks at both ends choose their number first
        for a, b, l, n in cand:
            val, u, best = l * K, (b - a) / l, None
            for i, (v, x, y) in enumerate(nums):
                if abs(v - val) > max(1.6, .004 * val) or (n < 2 and i in used):
                    continue
                w = np.array((x, y)) - a
                t, dist = w @ u, abs(w[0] * u[1] - w[1] * u[0])
                if -12 < t < l + 12 and dist < 12:
                    sc = dist + abs(t - l / 2) / l * 3 + (5 if i in used else 0)
                    if best is None or sc < best[0]:
                        best = (sc, i)
            if best:
                used.add(best[1])
            elif n < 2:
                continue
            P = [((p[0] - q["x0_pt"]) * K / 100, (q["y0_pt"] - p[1]) * K / 100) for p in (a, b)]
            P.sort(key=lambda p: (round(p[0], 2), round(p[1], 2)))
            r.append((nums[best[1]][0] if best else None, P[0], P[1], val))
        _mem[("dims_unused", page)] = [((x - q["x0_pt"]) * K / 100, (q["y0_pt"] - y) * K / 100, v)
                                       for i, (v, x, y) in enumerate(nums) if i not in used and v >= 50]
    _mem[key] = r
    return r


def newer(level):
    """the numbers of a floor whose plan is younger than the brochure: Lxx_data.py with DIMS and LABELS; None for the others"""
    f = Path(__file__).resolve().parent / f"{level}_data.py"
    if not f.exists() or "\nDIMS = " not in f.read_text(encoding="utf-8"):
        return None
    if str(f.parent) not in sys.path:
        sys.path.insert(0, str(f.parent))
    return importlib.import_module(f"{level}_data")


def dims(level):
    """Every printed dimension of a level as schema entries {"printed_cm","a","b","measured"}: the end points come from the
    vector layer and are exact (2 mm); `measured` is their distance in metres."""
    N = newer(level)
    if N:
        return [{"printed_cm": v, "a": [ax, ay], "b": [bx, by], "measured": round(math.hypot(bx - ax, by - ay), 3)} for v, ax, ay, bx, by in N.DIMS]
    return [{"printed_cm": v, "a": [round(float(c), 3) for c in a], "b": [round(float(c), 3) for c in b], "measured": round(float(l) / 100, 3)}
            for v, a, b, l in sorted(_dims_of(page_of(level)), key=lambda q: -(q[0] or q[3]))]


# page 22 is a raster without text layer: labels read from the plan
LABELS22 = [("1", 235, 13.5, 30.3), ("2", 201, 33.0, 20.0), ("3", 380, 53.5, 14.6), ("4", 421, 30.6, 13.4), ("5", 311, 4.7, 16.3),
            (None, 109, 17.1, 16.6), (None, 66, 35.9, 16.7), (None, 34, 10.1, 23.6), (None, 32, 42.2, 13.5), (None, 25, 47.7, 11.0), (None, 25, 31.4, 32.8),
            (None, 23, 10.5, 13.2), (None, 21, 21.0, 13.0), (None, 19, 19.5, 1.2), (None, 16, 16.1, 9.7)]


def labels(level):
    """Printed room labels: [{"no": "4"|None, "area": 101, "p": [x,y]}] in B. On pages 18, 19, 21 the Hebrew words are
    drawings and only the numbers are text, so `no` is None for lobbies, WCs, shelters and balconies."""
    if newer(level):
        return [{"no": n, "area": a, "p": [x, y]} for n, a, x, y in newer(level).LABELS]
    page = page_of(level)
    if page == 22:
        return [{"no": n, "area": a, "p": [x, y]} for n, a, x, y in LABELS22]
    q, T, out = _REG[str(page)]["vec"], _text(page), []
    K = q["cm_per_pt"] / 100
    for t, x, y, dr in T:
        ax = np.array(dr, float)             # reading direction (labels in the wing are rotated)
        up = np.array((ax[1], -ax[0]))       # towards the line above, page points
        area = no = None
        rel = [(s, np.array((X - x, Y - y)) @ ax, np.array((X - x, Y - y)) @ up) for s, X, Y, _ in T]
        m = re.search(r'(\d+)\s*מ["”]ר$', t) or re.search(r'מ["”]ר\s*(\d+)$', t)
        if m:                                # pages 17 and 20: proper text
            area = int(m.group(1))
            name = min([(abs(al), s) for s, al, ab in rel if 3 < ab < 8.5 and abs(al) < 25], default=(0, ""))[1]
            n = re.search(r"\d+", name) if "משרד" in name else None
            no = n.group(0) if n else None
        elif t == '"':
            c = [(abs(al), s) for s, al, ab in rel if abs(al) < 14 and abs(ab) < 1.5 and s.isdigit()]
            area = int(min(c)[1]) if c else None
            c = [(abs(al), s) for s, al, ab in rel if abs(al) < 22 and 5 < ab < 8.5 and re.fullmatch(r"\d{1,2}(\.\d)?|A", s)]
            no = min(c)[1] if c else None
        if area:
            out.append({"no": no, "area": area, "p": [round((x - q["x0_pt"]) * K, 2), round((q["y0_pt"] - y) * K, 2)]})
    return sorted(out, key=lambda o: (o["no"] is None, -o["area"]))


# ------------------------------------------------------------------------------------------------------- snap_line
PEN = {17: .006, 18: .030, 19: .031, 20: .029, 21: .030, 22: .080}      # drawn pen width of wall outlines, m (calibrated on the core)
T_STD = (.04, .05, .10, .12, .15, .20, .25, .30, .32, .40)               # wall thicknesses that occur in the vector plan
_DARK = 105                                                              # office fill < 80, wall fill > 130 (255 - grey)


def _grey(page):
    key = ("grey", page)
    if key not in _mem:
        if page == 17:                       # 600 px/m would be huge: a 100 px/m render is exact enough (vectors: use vec17)
            f = CACHE / "grey17.png"
            if not f.exists():
                cv2.imwrite(str(f), crop(17, *EXTENT, 100))
            _mem[key] = 255 - cv2.cvtColor(cv2.imread(str(f)), cv2.COLOR_BGR2GRAY).astype(np.float32)
        else:
            _mem[key] = 255 - cv2.cvtColor(page_image(page), cv2.COLOR_BGR2GRAY).astype(np.float32)
    return _mem[key]


def sample(page, X, Y):
    """darkness (0 white .. 255 black) of the clean raster at B coordinates (arrays), bilinear"""
    page = page_of(page)
    g = _grey(page)
    if page == 17:
        c = ((EXTENT[3] - np.asarray(Y)) * 100 - .5, (np.asarray(X) - EXTENT[0]) * 100 - .5)
    else:
        u0, v0, m = reg(page)
        c = (v0 - np.asarray(Y) / m - .5, u0 + np.asarray(X) / m - .5)
    return map_coordinates(g, c, order=1, mode="nearest")


def _runs(p, n, thr):
    """[(lo, hi)] sub-pixel intervals of profile p(n) above thr"""
    up = p > thr
    k = np.flatnonzero(up[1:] != up[:-1])
    x = n[k] + (thr - p[k]) / (p[k + 1] - p[k]) * (n[k + 1] - n[k])
    if up[0]:
        x = np.r_[n[0], x]
    if up[-1]:
        x = np.r_[x, n[-1]]
    return [(float(a), float(b)) for a, b in zip(x[::2], x[1::2])]


def _band(p, n, search, t, pen):
    """best wall band in a profile -> (lo, hi, kind) of the outer drawn edges or None"""
    R = [r for r in _runs(p, n, _DARK) if r[1] - r[0] > .008]
    c = []
    for i, (a, b) in enumerate(R):
        w = b - a
        c.append((a, b, "poche" if w > pen + .035 else "line"))
        for a2, b2 in R[i + 1:]:             # two thin lines with a light gap: hollow wall / glass partition / frame
            if w < .07 and b2 - a2 < .07 and .05 < b2 - a < .5 and b2 - a > w + (b2 - a2) + .015:
                c.append((a, b2, "double"))
    best = None
    for a, b, k in c:
        off = abs((a + b) / 2)
        if off > search + .02:
            continue
        if t:
            sc = 2 * abs(b - a - pen * (k != "line") - t) + off
        else:
            sc = off + {"poche": 0, "double": .06, "line": .10}[k] - (.03 if k == "poche" else 0)
        if best is None or sc < best[0]:
            best = (sc, a, b, k)
    return best and best[1:]


def snap_line(page, a, b, search=0.12, t=None, step=0.01, pen=None):
    """Refine a rough wall / line segment a-b (B metres, any angle) on the plan raster.

    search  how far (m) the true centre line may be from the rough one;  t  expected thickness if several candidates are near
    returns dict or None:
      a, b      refined centre line at the same stations (perpendicular feet of the given ends), 4 decimals
      ext       (a, b) prolonged/shortened to where the dark wall band really starts and ends (within 0.45 m)
      t, t_nom  measured thickness (pen width removed) and nearest standard thickness
      kind      'poche' filled wall | 'double' two lines with a light gap | 'line' single line (t = 0)
      off, rot  movement of the mid point (m, + = left of a->b) and change of direction (deg)
      rms       straightness residual of the centre line (m);  coverage  share of the length where the band exists
      gaps      [(s0,s1)] openings (doors, windows) along a->b in metres from a, longer than 0.15 m
    typical accuracy: position +-0.8 cm, thickness +-1.5 cm (raster is quantised to 2 cm/px, averaged along the wall)"""
    page = page_of(page)
    pen = PEN[page] if pen is None else pen
    a0, b0 = np.array(a, float), np.array(b, float)
    A, B = a0.copy(), b0.copy()
    L0 = float(np.linalg.norm(b0 - a0))
    if L0 < .06:
        return None
    half = search + (t or .3) / 2 + .15
    n = np.arange(-half, half + 1e-9, .0025)
    lo = hi = kind = None
    for it in range(3):
        L = float(np.linalg.norm(B - A))
        u = (B - A) / L
        v = np.array((-u[1], u[0]))
        s = np.arange(step / 2, L, step)
        X = A[0] + u[0] * s[:, None] + v[0] * n
        Y = A[1] + u[1] * s[:, None] + v[1] * n
        D = sample(page, X, Y)
        sr = search if it == 0 else .035
        nc = max(1, int(round(L / .25)))
        ch = []                              # (s, centre) per 25 cm chunk
        for q in np.array_split(np.arange(len(s)), nc):
            g = _band(np.median(D[q], 0), n, sr, t if it == 0 else (hi - lo - pen * (kind != "line")), pen)
            if g:
                ch.append((s[q].mean(), (g[0] + g[1]) / 2, g[1] - g[0], g[2]))
        if not ch:
            return None
        if it == 0:                          # most common kind of band wins, centre lines by Theil-Sen
            k = Counter(c[3] for c in ch).most_common(1)[0][0]
            ch = [c for c in ch if c[3] == k] or ch
        S, C = np.array([c[0] for c in ch]), np.array([c[1] for c in ch])
        if len(S) >= 3 and L > .6:
            i, j = np.triu_indices(len(S), 1)
            m = np.median((C[j] - C[i]) / (S[j] - S[i]))
            if abs(m) * L > 2 * search + .1:
                m = 0
            q = np.median(C - m * S)
            ok = np.abs(C - m * S - q) < .02
            if ok.sum() >= 3:
                m, q = np.polyfit(S[ok], C[ok], 1)
            rms = float(np.sqrt(np.mean((C[ok] - m * S[ok] - q) ** 2))) if ok.any() else 9.
        else:
            m, q, rms = 0., float(np.median(C)), float(np.std(C))
        A, B = A + v * q, A + u * L + v * (q + m * L)
        # exact edges from the median profile along the refined line
        L = float(np.linalg.norm(B - A)); u = (B - A) / L; v = np.array((-u[1], u[0]))
        D = sample(page, A[0] + u[0] * s[:, None] + v[0] * n, A[1] + u[1] * s[:, None] + v[1] * n)
        w0 = float(np.median([c[2] for c in ch]))
        mid = np.median(D, 0)
        g = _band(mid, n, .04, w0 - pen * (k != "line"), pen)
        if g is None:                        # mostly openings: use the chunks that have the wall
            rows = np.concatenate([q for q in np.array_split(np.arange(len(s)), nc) if min(abs(s[q].mean() - S)) < 1e-6])
            g = _band(np.median(D[rows], 0), n, .04, w0 - pen * (k != "line"), pen)
        if g is None:
            break
        lo, hi, kind = g
        c = (lo + hi) / 2
        A, B, lo, hi = A + v * c, B + v * c, lo - c, hi - c
    if lo is None:
        return None
    L = float(np.linalg.norm(B - A)); u = (B - A) / L; v = np.array((-u[1], u[0]))
    e = .45
    s = np.arange(-e + step / 2, L + e, step)
    if kind == "double":
        q = np.r_[np.linspace(lo, lo + pen, 5), np.linspace(hi - pen, hi, 5)]
    elif kind == "poche":
        q = np.linspace(lo * .55, hi * .55, 7)
    else:
        q = np.linspace(lo * .4, hi * .4, 3)
    on = np.median(sample(page, A[0] + u[0] * s[:, None] + v[0] * q, A[1] + u[1] * s[:, None] + v[1] * q), 1) > _DARK - 10
    on = cv2.morphologyEx(on.astype(np.uint8)[None], cv2.MORPH_CLOSE, np.ones((1, 5), np.uint8))[0].astype(bool)
    inside = (s > 0) & (s < L)
    gaps, i = [], 0
    ii = np.flatnonzero(inside)
    while i < len(ii):
        if not on[ii[i]]:
            j = i
            while j + 1 < len(ii) and not on[ii[j + 1]]:
                j += 1
            if (j - i + 1) * step > .15:
                gaps.append((round(float(s[ii[i]] - step / 2), 3), round(float(s[ii[j]] + step / 2), 3)))
            i = j + 1
        else:
            i += 1

    def end(i, d):                           # walk to the end of the band
        if on[i]:
            while 0 <= i + d < len(on) and on[i + d]:
                i += d
            return s[i] + d * step / 2
        while 0 <= i - d < len(on) and not on[i - d]:
            i -= d
        return s[i] - d * step / 2 if 0 <= i < len(on) else 0.
    i0, i1 = int(np.argmin(abs(s - step))), int(np.argmin(abs(s - L + step)))
    ea, eb = end(i0, -1), end(i1, 1)
    w = hi - lo - pen * (kind != "line")
    d0 = (b0 - a0) / L0
    return {"a": [round(float(c), 4) for c in A], "b": [round(float(c), 4) for c in B],
            "ext": [[round(float(c), 4) for c in A + u * ea], [round(float(c), 4) for c in A + u * eb]],
            "t": 0. if kind == "line" else round(w, 4), "t_nom": 0. if kind == "line" else min(T_STD, key=lambda q: abs(q - w)),
            "kind": kind, "off": round(float(((A + B) / 2 - (a0 + b0) / 2) @ np.array((-d0[1], d0[0]))), 4),
            "rot": round(math.degrees(math.atan2(d0[0] * u[1] - d0[1] * u[0], d0 @ u)), 3), "rms": round(rms, 4),
            "coverage": round(float(on[inside].mean()), 3), "gaps": gaps}


# --------------------------------------------------------------------------------------------------------- symbols
# seed = one clean instance: (page, x, y, rot in the plan, width, depth);  canonical template: rot 0, front = +y (CONTRACT 1)
TEMPLATES = {
    "chair_task": dict(lines=[(-.268, -.262, .268, -.262), (.268, -.262, .268, .262), (.268, .262, -.268, .262), (-.268, .262, -.268, -.262),
                              (-.268, -.142, .268, -.142)], size=(.54, .53), item="chair_task",
                       note="square seat, the narrow bar is the back rest; front = away from the bar (towards the desk)"),
    "chair_meeting": dict(seed=(18, 33.100, 8.555, 0, .47, .54), item="chair_meeting", avg=(18, (0, 90, 180, 270)),
                          note="white rounded seat, thin band = back rest; front = away from the band. The pair of visitor chairs at "
                               "executive desks (chair_visitor) is the same block turned about +-9 deg"),
    "laptop": dict(seed=(18, 28.545, 7.735, 120, .50, .46), item="pc_monitor", avg=(18, (30, 330, 60, 300, 120, 240, 150, 210)),
                   note="black band = keyboard edge towards the user, hatched triangle = monitor stand behind; front = user looks from "
                        "the band to the stand. On desks it is turned +-30 deg to the chair. Use pc_monitor or laptop"),
    "armchair": dict(seed=(18, 12.655, 9.930, 270, .66, .66), item="armchair_lounge", avg=None,
                     note="square seat with back and two arms (double lines); front = the single line side"),
    "sink_drainer": dict(seed=(18, 1.245, 8.375, 0, .95, .49), item="kitchen_counter", avg=None, mirror=True,
                         note="kitchenette sink with drainer (counter); front = away from the wall"),
    "wc_pan": dict(seed=(17, 8.842, 11.170, 0, .36, .56), item="wc_pan", avg=None, note="p is the pan centre; back at -y"),
    "basin": dict(seed=(17, 9.185, 13.997, 180, .52, .40), item="basin_counter", avg=None, note="counter basin, tap at the wall; front = away from the wall"),
    "round_60": dict(circle=.58, item="side_table_round", note="round table 0.58 m"),
    "round_70": dict(circle=.68, item="side_table_round", note="round table 0.68 m"),
}
_TP = 100                                    # template resolution, px per metre
_TM = .05                                    # margin around the symbol


def _ink(grey):
    """thin dark line work 0..1: black-hat of a grey image (0.2 m kernel), so room and wall fills vanish"""
    page_px = grey[1]
    g = grey[0].astype(np.float32)
    k = int(round(.2 / page_px)) | 1
    h = cv2.morphologyEx(g, cv2.MORPH_BLACKHAT, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (k, k)))
    return np.clip((h - 14) / 120, 0, 1)


def _inkmap(page):
    key = ("ink", page)
    if key not in _mem:
        _mem[key] = _ink((255 - _grey(page), .01 if page == 17 else reg(page)[2]))
    return _mem[key]


def _ink_at(page, X, Y):
    I = _inkmap(page)
    if page == 17:
        mx, my = (X - EXTENT[0]) * 100 - .5, (EXTENT[3] - Y) * 100 - .5
    else:
        u0, v0, m = reg(page)
        mx, my = u0 + X / m - .5, v0 - Y / m - .5
    return cv2.remap(I, np.asarray(mx, np.float32), np.asarray(my, np.float32), cv2.INTER_LINEAR, borderValue=0)


def _patch(page, x, y, rot, w, d, ppm):
    """ink patch of size (w,d) centred on (x,y), turned so that rot becomes 0 (front up)"""
    c, s = math.cos(math.radians(rot)), math.sin(math.radians(rot))
    W, H = int(round(w * ppm)), int(round(d * ppm))
    LX, LY = np.meshgrid((np.arange(W) + .5) / ppm - w / 2, d / 2 - (np.arange(H) + .5) / ppm)
    return _ink_at(page, x + c * LX - s * LY, y + s * LX + c * LY)


def build_templates(verbose=False):
    """cut the symbol templates from the plans into $SCRATCH/plans/templates (never into the repo)"""
    TPL_DIR.mkdir(parents=True, exist_ok=True)
    info = {}
    for name, q in TEMPLATES.items():
        if "lines" in q:                     # drawn from its measured line positions
            (w, d), cnt = q["size"], 0
            W, H = int(round((w + 2 * _TM) * _TP)), int(round((d + 2 * _TM) * _TP))
            X, Y = np.meshgrid((np.arange(W) + .5) / _TP - w / 2 - _TM, d / 2 + _TM - (np.arange(H) + .5) / _TP)
            T = np.zeros((H, W), np.float32)
            for x0, y0, x1, y1 in q["lines"]:
                L = math.hypot(x1 - x0, y1 - y0)
                k = np.clip(((X - x0) * (x1 - x0) + (Y - y0) * (y1 - y0)) / L ** 2, 0, 1)
                T = np.maximum(T, .8 * np.exp(-(np.hypot(X - x0 - k * (x1 - x0), Y - y0 - k * (y1 - y0)) / .016) ** 2)).astype(np.float32)
            size = q["size"]
        elif "circle" in q:
            r, w = q["circle"] / 2, q["circle"] + 2 * _TM
            n = int(round(w * _TP))
            xx = (np.arange(n) + .5) / _TP - w / 2
            T = np.exp(-((np.hypot(*np.meshgrid(xx, xx)) - r) / .014) ** 2).astype(np.float32)
            size, cnt = (q["circle"], q["circle"]), 0
        else:
            pg, x, y, rot, w, d = q["seed"]
            size = (w, d)
            T = _patch(pg, x, y, rot, w + 2 * _TM, d + 2 * _TM, _TP)
            cnt = 1
            if q.get("avg"):                 # average the best instances on the page: background lines fade out
                _save_tpl(name, T, size, q, cnt)
                H = find_symbols(q["avg"][0], name, q["avg"][1], thr=.62)[:40]
                if len(H) >= 5:
                    P = np.array([_patch(q["avg"][0], h["p"][0], h["p"][1], h["rot"], w + 2 * _TM, d + 2 * _TM, _TP) for h in H])
                    T, cnt = np.mean(np.sort(P, 0)[len(P) // 5:len(P) - len(P) // 5], 0), len(H)
        info[name] = _save_tpl(name, T, size, q, cnt)
        if verbose:
            print(name, size, "instances", cnt)
    (TPL_DIR / "templates.json").write_text(json.dumps(info, indent=1, ensure_ascii=False))
    return info


def _save_tpl(name, T, size, q, cnt):
    cv2.imwrite(str(TPL_DIR / f"{name}.png"), np.clip(255 - T * 255, 0, 255).astype(np.uint8))
    _mem[("tpl", name)] = T
    return {"file": f"{name}.png", "px_per_m": _TP, "size": [size[0], size[1]], "item": q["item"], "front": "+y (up in the png)",
            "symmetric": "circle" in q, "mirror": bool(q.get("mirror")), "instances_averaged": cnt, "note": q["note"]}


def templates(verbose=True):
    """list the templates: name -> real size [w,d], matching furniture id, how to recognise the front"""
    f = TPL_DIR / "templates.json"
    if not f.exists():
        build_templates()
    info = json.loads(f.read_text())
    if verbose:
        for k, v in info.items():
            print(f"{k:14s} {v['size'][0]:.2f} x {v['size'][1]:.2f} m  -> {v['item']:18s} {v['note']}")
    return info


def find_symbols(page, template, angles=None, region=None, thr=.55, sep=.6, refine=True):
    """Find a repeating CAD block.  template: name in templates() or a grey/BGR patch at 100 px/m drawn at rot 0 (front up)
    angles  rotations to try (deg, CONTRACT convention); default every 10 deg.  Offices along the slanted N facade are turned
            by 20.27 deg, along the SE facade by 22.11 deg: pass e.g. [20.3+k*90 for k in range(4)] for speed and safety
    region  (x0,y0,x1,y1); thr  score limit (normalised correlation; clean hits .65-.95, crossed by desk lines .5-.65)
    sep     minimum distance of two hits as share of the smaller symbol side
    returns [{"p":[x,y],"rot":deg,"score":s,"mirror":bool}] sorted by score, centre accurate to about 1 cm / 2 deg"""
    page = page_of(page)
    mirror = False
    if isinstance(template, str):
        T = _mem.get(("tpl", template))
        if T is None:
            if template not in TEMPLATES:
                raise ValueError(f"unknown symbol '{template}', known: " + ", ".join(sorted(TEMPLATES)))
            templates(False)
            T = _mem[("tpl", template)] = 1 - cv2.imread(str(TPL_DIR / f"{template}.png"), 0).astype(np.float32) / 255
        q = TEMPLATES[template]
        info = {"size": q.get("size") or (q["seed"][4:6] if "seed" in q else (q["circle"],) * 2), "symmetric": "circle" in q, "mirror": q.get("mirror")}
        mirror = bool(info.get("mirror"))
        size = info["size"]
        if info.get("symmetric"):
            angles = [0]
    else:
        g = cv2.cvtColor(template, cv2.COLOR_BGR2GRAY) if template.ndim == 3 else template
        T = _ink((g, 1 / _TP))
        size = (T.shape[1] / _TP - 2 * _TM, T.shape[0] / _TP - 2 * _TM)
    angles = list(range(0, 360, 10)) if angles is None else list(angles)
    x0, y0, x1, y1 = region or EXTENT
    pp = 50
    pad = .5
    W, H = int(round((x1 - x0 + 2 * pad) * pp)), int(round((y1 - y0 + 2 * pad) * pp))
    I = _ink_at(page, *np.meshgrid(x0 - pad + (np.arange(W) + .5) / pp, y1 + pad - (np.arange(H) + .5) / pp))
    I = cv2.GaussianBlur(I, (0, 0), .018 * pp)
    hits = []

    # coarse pass: normalised correlation under a disc (the same for every angle, so its sums are needed only once)
    R = math.ceil(.46 * math.hypot(size[0] + _TM, size[1] + _TM) * pp)
    q = np.arange(-R, R + 1) / pp * _TP
    QX, QY = np.meshgrid(q, -q)
    disc = (np.hypot(QX, QY) <= (R + .3) / pp * _TP).astype(np.float32)
    N = float(disc.sum())
    S1 = cv2.matchTemplate(I, disc, cv2.TM_CCORR)
    S2 = cv2.matchTemplate(I * I, disc, cv2.TM_CCORR)
    var = np.maximum(S2 - S1 * S1 / N, 0)
    for mi in ([False, True] if mirror else [False]):
        TT = cv2.GaussianBlur(T[:, ::-1].copy() if mi else T, (0, 0), .018 * _TP)
        h, w = TT.shape
        for a in angles:
            c, s = math.cos(math.radians(a)), math.sin(math.radians(a))
            lx, ly = c * QX + s * QY, -s * QX + c * QY
            t = cv2.remap(TT, (lx + w / 2 - .5).astype(np.float32), (h / 2 - ly - .5).astype(np.float32), cv2.INTER_LINEAR, borderValue=0)
            t = (t - float((t * disc).sum()) / N) * disc
            e = float((t * t).sum())
            C = cv2.matchTemplate(I, t.astype(np.float32), cv2.TM_CCORR)
            S = C / np.sqrt(e * np.maximum(var, .25 * e)) * np.clip(C / e / .65, 0, 1)
            r = int(.12 * pp)
            pk = (S >= cv2.dilate(S, np.ones((2 * r + 1, 2 * r + 1)))) & (S > thr - .17)
            for j, i in zip(*np.nonzero(pk)):
                hits.append([float(S[j, i]), x0 - pad + (i + R + .5) / pp, y1 + pad - (j + R + .5) / pp, float(a), mi])
    hits.sort(key=lambda h: -h[0])
    keep, dmin = [], sep * min(size)
    for h in hits:
        if all(math.hypot(h[1] - k[1], h[2] - k[2]) > dmin for k in keep):
            keep.append(h)
    out = []
    w, d = size[0] + 2 * _TM, size[1] + 2 * _TM
    n = lambda v: (v - v.mean()) / (v.std() + 1e-6)
    for sc, x, y, a, mi in keep:
        if refine:
            TT = cv2.GaussianBlur(T[:, ::-1].copy() if mi else T, (0, 0), 1.5)
            tn, ts = n(TT), float(TT.std())
            hh, ww = TT.shape
            jj, ii = np.indices(TT.shape)    # eight sectors: every part of the symbol has to be there, a wall line is not a chair
            sec = (np.floor(np.degrees(np.arctan2(hh / 2 - jj, ii - ww / 2)) / 45 + .5).astype(int) % 8).ravel()
            tk = np.bincount(sec, TT.ravel(), 8)
            tk_ok = tk > .04 * tk.sum()

            def score(x, y, a):
                P = cv2.GaussianBlur(_patch(page, x, y, a, ww / _TP, hh / _TP, _TP), (0, 0), 1.5)
                b = float(((P - P.mean()) * tn).mean())
                part = np.bincount(sec, np.minimum(P, 1.5 * TT).ravel(), 8)[tk_ok] / tk[tk_ok]
                return b / (float(P.std()) + 1e-6) * min(1., b / ts / .75) * float(np.clip(part / .45, 0, 1).mean()) ** 1.5
            best = (score(x, y, a), x, y, a)
            if best[0] < thr - .22:
                continue
            sym = isinstance(template, str) and "circle" in TEMPLATES.get(template, {})
            for dp, da in ((.02, 5), (.01, 2.5), (.005, 1.2), (.0025, .6)):
                while True:
                    c = [(score(best[1] + i * dp, best[2] + j * dp, best[3] + k * da), best[1] + i * dp, best[2] + j * dp, best[3] + k * da)
                         for i, j, k in ((1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0)) + (() if sym else ((0, 0, 1), (0, 0, -1)))]
                    m = max(c)
                    if m[0] <= best[0] + 1e-4 or math.hypot(m[1] - x, m[2] - y) > .12 or abs(m[3] - a) > 14:
                        break
                    best = m
            sc, x, y, a = best
        if sc >= thr and x0 <= x <= x1 and y0 <= y <= y1:
            out.append({"p": [round(float(x), 3), round(float(y), 3)], "rot": round(float(a) % 360, 1), "score": round(float(sc), 3), **({"mirror": True} if mi else {})})
    out.sort(key=lambda h: -h["score"])
    fin = []
    for h in out:
        if all(math.hypot(h["p"][0] - k["p"][0], h["p"][1] - k["p"][1]) > dmin for k in fin):
            fin.append(h)
    return fin


# ----------------------------------------------------------------------------------------------- plan JSON + geometry
def load_level(level, own=None, common=None):
    """The complete plan of a level: common.json (if it applies) + its differences[level] + Lxx.json (or `own`, a dict).
    In Lxx.json an entry with the id of a common entry replaces it, "remove":["id",..] drops common entries, any other key
    (outline, inner, slab, ...) overrides.  Fixtures and symbols are matched by "uid", because their "id" / "name" is the
    catalogue id.  Every returned entry has "src": "common" | "own"."""
    key = "L06" if level in ("L07", "L08", "L09", "L10") else level
    f = DATA / f"plan/{key}.json"
    if own is None:
        own = json.loads(f.read_text()) if f.exists() else {}
    fc = DATA / "plan/common.json"
    if common is None:
        common = json.loads(fc.read_text()) if fc.exists() else {}
    P = {}
    if level in common.get("applies_to", []):
        P = copy.deepcopy(common)
        diff = P.pop("differences", {}).get(key, [])
        for k in LISTS:
            for e in P.get(k, []):
                e["src"] = "common"
        for d in diff:                       # {"op":"remove|replace|add","list":..,"id":..,"value":{..}} | {"op":"set","key":..,"value":..} | {"note":..}
            if d.get("op") == "set":
                P[d["key"]] = d["value"]
            elif d.get("op"):
                k = d["list"]
                L = P.setdefault(k, [])
                i = next((j for j, e in enumerate(L) if key_of(k, e) == d["id"]), len(L))
                L[i:i + 1] = [] if d["op"] == "remove" else [{("uid" if k in ("fixtures", "symbols") else "id"): d["id"], **d["value"], "src": "common"}]
        P["notes_level"] = [d["note"] for d in diff if d.get("note")]
        for r in P.get("rooms", []):         # labels of shared rooms differ by a square metre from floor to floor
            by = r.get("area_printed_by_level") or {}
            r["area_printed"] = by.get(key, r.get("area_printed"))
    drop = set(own.get("remove", []))
    for k in LISTS:
        mine = [dict(e, src="own") for e in own.get(k, [])]
        ids = {key_of(k, e) for e in mine if key_of(k, e)} | drop
        if k in P or mine:
            P[k] = [e for e in P.get(k, []) if key_of(k, e) not in ids] + mine
    for k, v in own.items():
        if k not in LISTS and k != "remove":
            P[k] = v
    P["level"] = level
    return P


def rect(a, b, t):
    """rectangle polygon of a wall with centre line a-b and thickness t"""
    a, b = np.array(a, float), np.array(b, float)
    u = (b - a) / max(1e-9, np.linalg.norm(b - a))
    v = np.array((-u[1], u[0])) * t / 2
    return Polygon([a - v, b - v, b + v, a + v])


def wall_poly(w):
    return rect(w["a"], w["b"], w["t"])


def solid_poly(s):
    return Point(s["c"]).buffer(s["r"], 48) if "r" in s else Polygon(s["poly"])


def full_height(w):
    """False for railings/parapets and walls with an own height below 2.5 m (toilet cubicles, cistern boxing): they do not bound rooms"""
    return w.get("kind") != "parapet" and (w.get("h") or 9) >= 2.5


def poche(P, kinds=None, solids=True):
    """union of all full-height walls (running through their doors) and solids"""
    g = [wall_poly(w) for w in P.get("walls", []) if (kinds is None or w["kind"] in kinds) and full_height(w)]
    if solids:
        g += [solid_poly(s) for s in P.get("solids", [])]
    return unary_union([q.buffer(1e-4, join_style=2) for q in g]) if g else Polygon()


def floor_inner(P):
    """floor area inside the facade construction: P["inner"] if given, else the outline"""
    return Polygon(P.get("inner") or P["outline"])


OUTSIDE = ("balcony_shared", "balcony_assigned", "terrace")


def _polys(g):
    return [] if g.is_empty else [q for q in (g.geoms if hasattr(g, "geoms") else [g]) if q.geom_type == "Polygon"]


def round_poly(g, nd=3, tol=.002):
    """shapely polygon -> CCW list without repeated end point, collinear points removed"""
    g = Polygon(g.exterior).simplify(tol) if hasattr(g, "exterior") else Polygon(g)
    c = list(g.exterior.coords)[:-1]
    if g.exterior.is_ccw is False:
        c = c[::-1]
    n, out = len(c), []
    for i in range(n):
        (ax, ay), (bx, by), (cx, cy) = c[i - 1], c[i], c[(i + 1) % n]
        if abs((bx - ax) * (cy - by) - (by - ay) * (cx - bx)) > 2e-4 * max(1e-9, math.hypot(cx - ax, cy - ay)) * 5:
            out.append([round(bx, nd), round(by, nd)])
    k = min(range(len(out)), key=lambda i: (round(out[i][0] + out[i][1], 2), out[i][0]))
    return out[k:] + out[:k]


def net_poly(P, seed, cuts=(), columns=False, extra_walls=()):
    """Net polygon of the room around seed=(x,y): the part of the floor between wall faces.
    cuts     [(p,q),..] virtual closures where rooms are open to each other (corridor/lobby limits), zero width
    columns  False: free-standing columns are ignored (they stay inside the polygon), True: they are cut out if at the edge
    returns {"poly", "area", "holes"} or None when the seed is inside a wall"""
    walls = [wall_poly(w) for w in list(P.get("walls", [])) + list(extra_walls) if full_height(w)]
    sol = [solid_poly(s) for s in P.get("solids", []) if columns or s.get("kind") != "column"]
    g = floor_inner(P).difference(unary_union([q.buffer(1e-4, join_style=2) for q in walls + sol]))
    for p, q in cuts:
        g = g.difference(LineString([p, q]).buffer(5e-4, cap_style=2))
    for q in _polys(g):
        if q.contains(Point(seed)):
            q = q.buffer(3e-4, join_style=2)
            c = round_poly(q)
            return {"poly": c, "area": round(Polygon(c).area, 2), "holes": [round_poly(Polygon(h)) for h in q.interiors if Polygon(h).area > .002]}
    return None


def tidy_walls(walls, others=(), tol=.12):
    """Close the joints: every end of `walls` that stops near another wall is moved along its own axis - to the FAR face at an
    L-corner, to the centre line at a T-joint - so that the plain union of the rectangles has no notches.  `others` = the merged
    plan (load_level(): its walls, its columns/piers and the inner line of the facade are used) or a list of walls and solids.
    An end near a column or the facade is put exactly on their face.  Returns new dicts; ends further than tol from anything
    stay where they are.  Give walls without door gaps: a wall runs through its doors."""
    ring = None
    if isinstance(others, dict):
        ring = others.get("inner")
        others = others.get("walls", []) + others.get("solids", [])
    faces = [solid_poly(o).exterior for o in others if "a" not in o] + ([Polygon(ring).exterior] if ring else [])
    others = [o for o in others if "a" in o]
    out = [dict(w, a=list(map(float, w["a"])), b=list(map(float, w["b"]))) for w in walls]
    ref = [dict(w) for w in out] + [dict(w) for w in others if w.get("id") not in {x.get("id") for x in out}]
    for i, w in enumerate(out):
        a, b = np.array(ref[i]["a"], float), np.array(ref[i]["b"], float)
        L = np.linalg.norm(b - a)
        u = (b - a) / L
        for end, p, d in (("a", a, -u), ("b", b, u)):
            best = None
            for j, o in enumerate(ref):
                if j == i:
                    continue
                c, e = np.array(o["a"], float), np.array(o["b"], float)
                M = np.linalg.norm(e - c)
                if M < 1e-6:
                    continue
                v = (e - c) / M
                den = d[0] * v[1] - d[1] * v[0]
                if abs(den) < .26:           # nearly parallel
                    continue
                r = c - p
                s = (r[0] * v[1] - r[1] * v[0]) / den          # distance along d to the other's centre line
                k = (r[0] * d[1] - r[1] * d[0]) / den          # position on the other wall
                ht = o["t"] / 2 / abs(den)
                if not (-ht - tol - w["t"] < s < ht + tol) or not (-w["t"] / 2 - tol < k < M + w["t"] / 2 + tol):
                    continue
                corner = min(k, M - k) < w["t"] / 2 + tol
                cand = (abs(s), s + (ht if corner else 0))
                if best is None or cand < best:
                    best = cand
            step = best[1] if best else None
            if step is None:                 # no wall there: a column, pier or the facade?
                ray = LineString([p - d * min(tol + .05, L / 2), p + d * (tol + .05)])
                k = [(np.array(g.coords[0]) - p) @ d for f in faces if f.distance(Point(p)) < tol + .05 for g in getattr(f.intersection(ray), "geoms", [f.intersection(ray)])
                     if not g.is_empty and g.geom_type in ("Point", "LineString")]
                step = min(k, key=abs) if k else None
            if step is not None:
                q = p + d * step
                w[end] = [round(float(q[0]), 3), round(float(q[1]), 3)]
    return out


def gross_areas(P, res=.02):
    """Areas by the brochure's rule: {room id: m2}, the number to compare with area_printed.

    AREA RULE: a printed area is measured to the CENTRE LINES of the demising, corridor and core walls and to the OUTER facade
    line; columns, piers and inner partitions are not deducted, no share of common areas is added.  Proof: exact axis polygons
    of all 18 offices of page 18 differ from the labels by +0.05 m2 on average, rms 0.30, max 0.79; the areas between the
    wall faces would be 3-5 % too small.  The label of a lobby or corridor contains the service cupboards that open to it.
    Implementation: every point of the floor that belongs to no room (walls, facade zone) goes to the nearest room, up to
    0.45 m (error 0.1-0.2 m2).  Lift shafts and parts of the floor that are not digitised yet count as neighbours."""
    from scipy.ndimage import distance_transform_edt
    x0, y0, x1, y1 = Polygon(P["outline"]).buffer(.3).bounds
    W, H = int((x1 - x0) / res) + 1, int((y1 - y0) / res) + 1
    lab = np.zeros((H, W), np.int32)
    f = 256
    px = lambda c: np.round(((np.asarray(c, float) - (x0, y0)) / res - .5) * f).astype(np.int32)
    R = P.get("rooms", [])
    for g in _polys(free_floor(P)):          # no room there yet
        cv2.fillPoly(lab, [px(list(q.coords)[:-1]) for q in (g.exterior, *g.interiors)], len(R) + 1, shift=8)
    for e in P.get("elevators", []):
        cv2.fillPoly(lab, [px(e["shaft"])], len(R) + 1, shift=8)
    for i, r in enumerate(R):
        cv2.fillPoly(lab, [px(r["poly"])], i + 1, shift=8)
    m = np.zeros((H, W), np.uint8)
    cv2.fillPoly(m, [px(P["outline"])], 1, shift=8)
    d, ix = distance_transform_edt(lab == 0, return_indices=True)
    full = np.where(d * res < .45, lab[ix[0], ix[1]], 0) * m
    n = np.bincount(full.ravel(), minlength=len(R) + 2)
    return {r["id"]: round(float(n[i + 1]) * res * res, 1) for i, r in enumerate(R)}


def free_floor(P):
    """parts of the floor (inside the facade) that belong to no wall, solid, lift or room, slivers removed"""
    g = floor_inner(P).difference(unary_union([poche(P)] + [Polygon(r["poly"]).buffer(.004) for r in P.get("rooms", []) if r["kind"] not in OUTSIDE] +
                                              [Polygon(e["shaft"]) for e in P.get("elevators", [])]))
    return MultiPolygon([q for q in _polys(g.buffer(-.02).buffer(.02, join_style=2)) if q.area > .1])


# --------------------------------------------------------------------------------------------------------- overlay
_COL = {"core": (200, 60, 0), "mamad": (160, 0, 160), "demising": (0, 0, 230), "partition": (0, 120, 255), "partition_glass": (230, 180, 0),
        "wc": (0, 150, 0), "ext_solid": (120, 40, 0), "parapet": (60, 90, 130), "shaft": (110, 110, 110)}
_RCOL = {"office": (255, 200, 140), "corridor": (190, 230, 255), "lobby": (150, 215, 255), "mamad": (230, 170, 230), "wc_m": (180, 230, 180),
         "wc_f": (180, 230, 180), "wc_acc": (180, 230, 180), "stairs": (200, 200, 255), "shaft": (200, 200, 200), "balcony_shared": (170, 220, 200),
         "balcony_assigned": (170, 220, 200), "terrace": (170, 220, 200), "utility": (215, 200, 180)}


def _catalog():
    if "cat" not in _mem:
        c = json.loads((DATA / "furniture.json").read_text())
        for f in sorted((DATA / "furniture.d").glob("*.json")) if (DATA / "furniture.d").exists() else []:
            try:
                for k, v in json.loads(f.read_text()).items():
                    if isinstance(v, dict):
                        c.setdefault(k, {}).update({q: v[q] for q in ("size",) if q in v})
            except Exception:                # a colleague is writing the file right now
                pass
        _mem["cat"] = c
    return _mem["cat"]


def _draw_dims(o, D, x0, y1, ppm):
    P = lambda p: (int(round((p[0] - x0) * ppm)), int(round((y1 - p[1]) * ppm)))
    for v, a, b, _ in D:
        p, q = P(a), P(b)
        cv2.line(o, p, q, (255, 0, 255), 1, cv2.LINE_AA)
        for z in (p, q):
            cv2.drawMarker(o, z, (255, 0, 255), cv2.MARKER_CROSS, 11, 1)
        cv2.putText(o, str(v), ((p[0] + q[0]) // 2, (p[1] + q[1]) // 2 - 2), cv2.FONT_HERSHEY_SIMPLEX, .45, (255, 0, 255), 1, cv2.LINE_AA)


def door_swing(d):
    """[(hinge, closed tip, open tip)] of the leaves of a door entry"""
    out = []
    for h, o in ((d.get("hinge"), d.get("open_to")), (d.get("hinge2"), d.get("open_to2"))):
        if h and o:
            r = math.dist(h, o)
            c = np.array(d["c"], float) - h
            n = np.linalg.norm(c)
            out.append((h, tuple(np.array(h) + c / n * r) if n > 1e-6 else o, o))
    return out


def overlay(page, plan=None, layout=None, out_png=None, region=None, px_per_m=60, show=("rooms", "walls", "doors", "facade", "items", "dims", "ids"),
            layout_id="plan", grid=1, layer="clean", background=True):
    """Draw the digitised level over the plan.  plan / layout: dict, json path, or None = the level's files (merged).
    region (x0,y0,x1,y1) default whole floor.  show: subset of rooms, walls, doors, facade, items, dims, ids."""
    level = level_of(page)
    P = plan if isinstance(plan, dict) else json.loads(Path(plan).read_text()) if plan else load_level(level)
    if layout is None:
        f = DATA / f"layouts/{'L06' if level in ('L07', 'L08', 'L09', 'L10') else level}.json"
        layout = json.loads(f.read_text()) if f.exists() else {}
    elif not isinstance(layout, dict):
        layout = json.loads(Path(layout).read_text())
    x0, y0, x1, y1 = region or EXTENT
    ppm = px_per_m
    o = crop(page_of(page), x0, y0, x1, y1, ppm, layer=layer)
    if not background:
        o[:] = 255
    f = 16
    Q = lambda c: np.round((np.asarray(c, float) - (x0, y1)) * (ppm, -ppm) * f).astype(np.int32)
    aa = dict(lineType=cv2.LINE_AA, shift=4)
    txt = lambda s, p, col, k=.42: cv2.putText(o, s, (int((p[0] - x0) * ppm) - int(4.2 * len(s) * k / .42 * .8), int((y1 - p[1]) * ppm)), cv2.FONT_HERSHEY_SIMPLEX, k, col, 1, cv2.LINE_AA)

    def fill(polys, col, al):
        ov = o.copy()
        for p in polys:
            cv2.fillPoly(ov, [Q(p)], col, **aa)
        o[:] = cv2.addWeighted(ov, al, o, 1 - al, 0)
    if "rooms" in show:
        for k in {r["kind"] for r in P.get("rooms", [])}:
            fill([r["poly"] for r in P["rooms"] if r["kind"] == k], _RCOL.get(k, (220, 220, 220)), .35)
        for r in P.get("rooms", []):
            cv2.polylines(o, [Q(r["poly"])], True, (150, 90, 60), 1, **aa)
    if "outline" in P:
        cv2.polylines(o, [Q(P["outline"])], True, (255, 0, 0), 1, **aa)
        if P.get("inner"):
            cv2.polylines(o, [Q(P["inner"])], True, (255, 130, 60), 1, **aa)
    for h in (P.get("slab") or {}).get("holes", []):
        cv2.polylines(o, [Q(h)], True, (120, 120, 0), 1, **aa)
    W = list(P.get("walls", []))
    D = [(d, P) for d in P.get("doors", [])]
    items = [(i, None) for i in P.get("fixtures", [])]
    if "items" in show:
        for off, L in layout.items():
            q = L.get(layout_id) if isinstance(L, dict) else None
            if q:
                W += q.get("walls", [])
                D += [(d, q) for d in q.get("doors", [])]
                items += [(i, off) for i in q.get("items", [])]
    if "walls" in show:
        for k in {w["kind"] for w in W}:
            g = [np.array(wall_poly(w).exterior.coords)[:-1] for w in W if w["kind"] == k]
            fill(g, _COL.get(k, (0, 0, 0)), .30)
            for p in g:
                cv2.polylines(o, [Q(p)], True, _COL.get(k, (0, 0, 0)), 1, **aa)
        g = [np.array(solid_poly(s).exterior.coords)[:-1] for s in P.get("solids", [])]
        fill(g, (200, 0, 200), .25)
        for p in g:
            cv2.polylines(o, [Q(p)], True, (200, 0, 200), 1, **aa)
        for e in P.get("elevators", []):
            for k in ("shaft", "car"):
                if e.get(k):
                    cv2.polylines(o, [Q(e[k])], True, (0, 130, 130), 1, **aa)
            cv2.line(o, *map(tuple, Q(e["door"]).tolist()), (0, 0, 255), 2, **aa)
        for s in P.get("stairs", []):
            for fl in s.get("flights", []):
                for t in fl.get("treads", []):
                    cv2.line(o, *map(tuple, Q(t).tolist()), (0, 110, 200), 1, **aa)
    if "facade" in show:
        for r in P.get("facade", []):
            a, b = np.array(r["a"], float), np.array(r["b"], float)
            u = (b - a) / np.linalg.norm(b - a); v = np.array((-u[1], u[0]))
            for s in r.get("stations", []):
                cv2.line(o, *map(tuple, Q([a + u * s - v * .12, a + u * s + v * .3]).tolist()), (0, 0, 255), 1, **aa)
            for w in r.get("windows", []):
                cv2.polylines(o, [Q([a + u * w["s0"] - v * .06, a + u * w["s1"] - v * .06, a + u * w["s1"] + v * .02, a + u * w["s0"] + v * .02])], True, (255, 80, 0), 2, **aa)
            D += [(d, P) for d in r.get("doors", [])]
    if "doors" in show:
        ww = {w.get("id"): w for w in W}
        for d, _ in D:
            w = ww.get(d.get("wall"))
            c = np.array(d["c"], float)
            u = np.array((1., 0.))
            if w:
                u = np.array(w["b"], float) - w["a"]
            elif d.get("hinge"):
                u = c - d["hinge"]
            elif d.get("dir"):
                u = np.array(d["dir"], float)
            u = u / max(1e-9, np.linalg.norm(u))
            cv2.line(o, *map(tuple, Q([c - u * d["w"] / 2, c + u * d["w"] / 2]).tolist()), (0, 170, 0), 3, **aa)
            for h, cl, op in door_swing(d):
                a0, a1 = (math.degrees(math.atan2(q[1] - h[1], q[0] - h[0])) for q in (cl, op))
                k = (a1 - a0 + 180) % 360 - 180
                r = math.dist(h, op)
                arc = [(h[0] + r * math.cos(math.radians(a0 + k * t)), h[1] + r * math.sin(math.radians(a0 + k * t))) for t in np.linspace(0, 1, 13)]
                cv2.polylines(o, [Q([h] + arc[::-1])], False, (0, 170, 0), 1, **aa)
    if "items" in show:
        cat = _catalog()
        for i, off in items:
            sz = (cat.get(i["id"]) or {}).get("size", [.5, .5, 1])
            w, d = i.get("wd") or sz[:2]
            a = math.radians(i.get("rot", 0)); R = np.array([[math.cos(a), -math.sin(a)], [math.sin(a), math.cos(a)]])
            pt_ = lambda q: np.asarray(q, float) @ R.T + i["p"]
            col = (0, 100, 0) if off is None else (180, 0, 90)
            cv2.polylines(o, [Q(pt_([(-w / 2, -d / 2), (w / 2, -d / 2), (w / 2, d / 2), (-w / 2, d / 2)]))], True, col, 1, **aa)
            cv2.line(o, *map(tuple, Q(pt_([(0, 0), (0, d / 2 + .1)])).tolist()), col, 1, **aa)
        for s in P.get("symbols", []):
            if s.get("poly"):
                cv2.polylines(o, [Q(s["poly"])], True, (120, 60, 160), 1, **aa)
    if grid:
        _decorate(o, x0, y0, x1, y1, ppm, grid)
    if "dims" in show:
        _draw_dims(o, _dims_of(page_of(page)), x0, y1, ppm)
    if "ids" in show:
        for r in P.get("rooms", []):
            q = Polygon(r["poly"]).representative_point()
            c = r.get("label") or (q.x, q.y)
            txt(r["id"], c, (60, 0, 0)); txt(f"{r.get('area_printed') or ''}|{r.get('area_gross') or r.get('area_poly') or ''}", (c[0], c[1] - 14 / ppm), (60, 0, 0), .36)
        if ppm >= 90:
            for w in W:
                if w.get("id"):
                    txt(w["id"], ((w["a"][0] + w["b"][0]) / 2, (w["a"][1] + w["b"][1]) / 2), (0, 0, 120), .34)
    if out_png:
        cv2.imwrite(str(out_png), o)
    return o


# ----------------------------------------------------------------------------------------------------- writing plan files
def _r3(v):
    if isinstance(v, (float, np.floating)):
        v = round(float(v), 3)
        return int(v) if v == int(v) else v
    if isinstance(v, np.integer):
        return int(v)
    if isinstance(v, dict):
        return {k: _r3(x) for k, x in v.items()}
    if isinstance(v, (list, tuple, np.ndarray)):
        return [_r3(x) for x in v]
    return v


def save_plan(path, P):
    """write a plan / layout JSON: metres with 3 decimals, one entry per line (so that diffs stay readable)"""
    js = lambda v: json.dumps(v, ensure_ascii=False, separators=(", ", ":"))

    def block(v, ind):
        if isinstance(v, list) and v and isinstance(v[0], dict):
            return "[\n" + ",\n".join(ind + " " + js(e) for e in v) + "\n" + ind + "]"
        if isinstance(v, dict) and any(isinstance(x, (dict, list)) and len(js(x)) > 150 for x in v.values()):
            return "{\n" + ",\n".join(f'{ind} "{k}": {block(x, ind + " ")}' for k, x in v.items()) + "\n" + ind + "}"
        return js(v)
    if Path(path).parent == DATA / "plan":     # what was corrected by hand after the first run (corrections.json)
        import corrections; P = corrections.apply(Path(path).stem, dict(P))
    if Path(path).parent == DATA / "layouts": import corrections; P = corrections.apply_layout(Path(path).stem, dict(P))
    P = _r3({k: v for k, v in P.items()})
    Path(path).write_text("{\n" + ",\n".join(f' "{k}": {block(v, " ")}' for k, v in P.items()) + "\n}\n", encoding="utf-8")
    if Path(path).parent == DATA / "layouts":  # the office options have their own sources (data/layouts.d): put them back, or a rebuild of "plan" would lose them
        try: sys.path.append(str(ROOT / "pipeline/fitout")); import options_merge; options_merge.merge(Path(path).stem)
        except Exception as e: print(f"WARNING: office options not merged into {path}: {e!r}", file=sys.stderr)


def room_entry(P, id, kind, name_he, seed, area_printed=None, cuts=(), columns=False, **more):
    """complete `rooms` entry; polygon and net area are computed from the walls in P (see net_poly)"""
    q = net_poly(P, seed, cuts, columns)
    if q is None:
        raise ValueError(f"{id}: seed {seed} lies inside a wall or outside the floor")
    r = {"id": id, "kind": kind, "name_he": name_he, "area_printed": area_printed, "poly": q["poly"], "area_poly": q["area"], **more}
    if q["holes"]:
        r["holes"] = q["holes"]
    return r


# --------------------------------------------------------------------------------------------------------------- audit


def _ref_lines(P):
    """lines a printed dimension can refer to: [(p, q, name)]"""
    L = []
    for w in P.get("walls", []):
        if not full_height(w):
            continue
        a, b = np.array(w["a"], float), np.array(w["b"], float)
        u = (b - a) / np.linalg.norm(b - a)
        v = np.array((-u[1], u[0])) * w["t"] / 2
        f = " FACE" if w["kind"] == "demising" else " face"      # dimensions go to the axis of demising walls, to axis or face of core walls
        L += [(a, b, w["id"] + " axis"), (a + v, b + v, w["id"] + f), (a - v, b - v, w["id"] + f)]
        L += [(a - v, a + v, w["id"] + " end"), (b - v, b + v, w["id"] + " end")]
    ring = lambda c, n: [(np.array(c[i], float), np.array(c[(i + 1) % len(c)], float), n) for i in range(len(c))]
    L += ring(P["outline"], "outline")
    if P.get("inner"):
        L += ring(P["inner"], "inner face")
    for s in P.get("solids", []):
        c = list(solid_poly(s).exterior.coords)[:-1]
        if len(c) <= 12:
            L += ring(c, s["id"])
            if len(c) == 4:
                c = np.array(c)
                L += [((c[0] + c[1]) / 2, (c[2] + c[3]) / 2, s["id"] + " axis"), ((c[1] + c[2]) / 2, (c[3] + c[0]) / 2, s["id"] + " axis")]
    for r in (P.get("slab") or {}).get("outer") and [P["slab"]["outer"]] or []:
        L += ring(r, "slab edge")
    for f in P.get("facade", []):
        a, b = np.array(f["a"], float), np.array(f["b"], float)
        u = (b - a) / np.linalg.norm(b - a)
        v = np.array((-u[1], u[0]))
        d = f.get("depth", .3)
        for s in f.get("stations", []):
            L.append((a + u * s, a + u * s + v * d, f"{f['id']} mullion {s:.2f}"))
        for w in f.get("windows", []):
            L += [(a + u * w[k], a + u * w[k] + v * d, f"{f['id']} window edge") for k in ("s0", "s1")]
        L.append((a + v * d, b + v * d, f["id"] + " inner face"))
        L.append((a + v * d / 2, b + v * d / 2, f["id"] + " axis"))
    return L


def _facade_nodes(P):
    """places where a wall meets the facade: [(corner points of wall x facade zone, direction of the wall, name)].  The CAD
    dimensions of slanted fronts were picked by hand somewhere in this small area (axis or face of the wall, outer line, glass or
    inner line); a dimension that crosses the wall at right angles does not need this, it ends on the axis"""
    if not P.get("inner"):
        return []
    zone = Polygon(P["outline"]).difference(Polygon(P["inner"]))
    out = []
    for w in P.get("walls", []):
        if not full_height(w) or w["kind"] == "ext_solid":
            continue
        a, b = np.array(w["a"], float), np.array(w["b"], float)
        u = (b - a) / np.linalg.norm(b - a)
        g = rect(a - u * .5, b + u * .5, w["t"]).intersection(zone)
        for q in _polys(g):
            if q.area > .004 and min(q.distance(Point(a)), q.distance(Point(b))) < .05:
                out.append((np.array(q.exterior.coords[:-1]), u, w["id"] + " at the facade"))
    return out


def check_dims(P, level, reach=.30, side=1.2, far=4.5):
    """printed dimensions against the digitised lines: [{printed_cm, measured (cm), delta, a, b, refs}]; delta None = no line at an end.
    Each end looks for, in this order of preference: a line that passes within `side` of it, a corner of the core walls, a corner of
    the outline or a wall/facade node up to `far` metres aside, a column across the room if it fits within 12 mm.  A ref in capitals
    ("L02-w17 FACE") means that the end lies on the face of a demising wall, where the axis is expected."""
    L = _ref_lines(P)
    if not L:
        return []
    A = np.array([l[0] for l in L]); B_ = np.array([l[1] for l in L])
    own = {s["id"] for s in P.get("solids", [])}
    side_ = np.array([side if l[2].split(" ")[0] not in own else 15. for l in L])         # columns are also dimensioned across the room
    pen = np.array([.02 if l[2].endswith("FACE") else 0. for l in L])
    V = B_ - A
    ln = np.maximum(np.hypot(*V.T), 1e-9)
    V = V / ln[:, None]
    O = [np.array(p, float) for p in P["outline"]]
    C = O + [np.array(p, float) for p in (P.get("slab") or {}).get("outer") or []]
    for i in range(len(O)):                  # theoretical corners: outline edges prolonged by up to a metre
        for j in range(i):
            p, r, q_, t = O[i], O[(i + 1) % len(O)] - O[i], O[j], O[(j + 1) % len(O)] - O[j]
            den = r[0] * t[1] - r[1] * t[0]
            if abs(den) > .2 * np.linalg.norm(r) * np.linalg.norm(t):
                x = p + r * (((q_ - p)[0] * t[1] - (q_ - p)[1] * t[0]) / den)
                if min(np.linalg.norm(x - c) for c in O) < 1:
                    C.append(x)
    C = np.array(C)
    K = np.array([c for g in _polys(poche(P, {w["kind"] for w in P.get("walls", [])} - {"demising"})) for h in (g.exterior, *g.interiors) for c in h.coords[:-1]] or [(1e3, 1e3)])      # corners of the walls
    N = _facade_nodes(P)
    out = []
    for q in dims(level):
        if not q["printed_cm"]:
            continue
        a, b = np.array(q["a"]), np.array(q["b"])
        u = (b - a) / np.linalg.norm(b - a)
        v = np.array((-u[1], u[0]))
        off, ref = [], []
        for e in (a, b):
            den = u[0] * V[:, 1] - u[1] * V[:, 0]
            ok = np.abs(den) > .35
            r = A - e
            with np.errstate(divide="ignore", invalid="ignore"):
                s = np.where(ok, (r[:, 0] * V[:, 1] - r[:, 1] * V[:, 0]) / den, 9.)       # along the dimension
                k = np.where(ok, (r[:, 0] * u[1] - r[:, 1] * u[0]) / den, 1e3)            # along the line
            gap = np.maximum(np.maximum(-k, k - ln), 0)
            c = np.abs(s) + pen + np.where(gap < .05, 0, np.where(gap <= side, .004 + .01 * gap, .014 + .001 * gap))      # lines that really pass there win ties
            c[(np.abs(s) > reach) | (gap > side_) | (gap > side) & ((np.abs(s) > .012) | (np.abs(den) < .995))] = 9
            i = int(np.argmin(c))
            best = (c[i], float(s[i]), L[i][2]) if c[i] < 9 else (9, None, None)
            for M, n, z in ((C, "corner of the outline", far), (K, "corner of the walls", side)):
                t, w = (M - e) @ u, np.abs((M - e) @ v)
                c = np.where((np.abs(t) < (.03 if z == far else .015)) & (w < z), np.abs(t) + .010 + .002 * w, 9)
                i = int(np.argmin(c))
                if c[i] < best[0]:
                    best = (c[i], float(t[i]), n)
            for g, h, n in N:
                if abs(u[0] * h[1] - u[1] * h[0]) > .97:
                    continue
                t, w = (g - e) @ u, (g - e) @ v
                w = 0 if w.min() < 0 < w.max() else np.abs(w).min()
                d = t.min() if t.min() > 0 else min(0, t.max())
                if abs(d) < .03 and w < far and abs(d) + .014 + .002 * w < best[0]:
                    best = (abs(d) + .014 + .002 * w, float(d), n)
            off.append(best[1])
            ref.append(best[2])
        m = None if None in off else (q["measured"] + off[1] - off[0]) * 100
        out.append({"printed_cm": q["printed_cm"], "measured": m and round(m, 1), "delta": None if m is None else round(m - q["printed_cm"], 1),
                    "a": q["a"], "b": q["b"], "refs": ref})
    return out


def _joint_gaps(walls, others, lo=.004, hi=.10):
    """wall ends that stop just short of what they should touch: [(id, end point, gap)]"""
    G = [(w.get("id"), wall_poly(w)) for w in list(walls) + [o for o in others if isinstance(o, dict) and "a" in o]]
    S = [o for o in others if not isinstance(o, dict)] + [solid_poly(o) for o in others if isinstance(o, dict) and "a" not in o]
    out = []
    for w in walls:
        if w.get("cubicle"):
            continue
        me = wall_poly(w)
        near = [g for i, g in G if i != w.get("id") and g.distance(me) < hi] + [g for g in S if g.distance(me) < hi]
        a, b = np.array(w["a"], float), np.array(w["b"], float)
        u = (b - a) / max(1e-9, np.linalg.norm(b - a))
        v = np.array((-u[1], u[0])) * w["t"] / 2 * .9
        for p, d in ((a, -u), (b, u)):
            e = LineString([p - v, p + v])
            if any(g.distance(e) <= lo for g in near):
                continue
            ahead = rect(p, p + d * hi, w["t"] * .9)      # only what lies in front of the end counts, not a wall it has passed
            g = min((g.distance(e) for g in near if g.intersects(ahead)), default=9)
            if g < hi:
                out.append((w.get("id"), [round(float(c), 3) for c in p], round(g, 3)))
    return out


def _check_doors(doors, walls, tol=.08):
    ww = {w.get("id"): w for w in walls}
    ok, bad = 0, []
    for d in doors:
        w = ww.get(d.get("wall"))
        e = []
        if w is None:
            e.append(f"wall {d.get('wall')!r} does not exist")
        else:
            a, b, c = (np.array(q, float) for q in (w["a"], w["b"], d["c"]))
            L = np.linalg.norm(b - a); u = (b - a) / L
            s, off = (c - a) @ u, abs((c - a) @ np.array((-u[1], u[0])))
            if off > max(tol, w["t"] / 2):
                e.append(f"{off:.2f} m off the wall axis")
            if s - d["w"] / 2 < -.03 or s + d["w"] / 2 > L + .03:
                e.append("runs past the end of its wall")
        lim = (.25, 3.2) if d["kind"] in ("double", "sliding", "glass") or d.get("leaf") == "cupboard" else (.5, 1.7)
        if not lim[0] <= d["w"] <= lim[1]:
            e.append(f"width {d['w']}")
        for h, o in ((d.get("hinge"), d.get("open_to")), (d.get("hinge2"), d.get("open_to2"))):
            if h and math.dist(h, d["c"]) > d["w"] / 2 + .35:
                e.append("hinge far from the opening")
            if h and o and not .15 < math.dist(h, o) < 1.6:
                e.append(f"leaf length {math.dist(h, o):.2f}")
        if e:
            bad.append(f"{d.get('id')}: " + ", ".join(e))
        else:
            ok += 1
    return ok, bad


def audit(level, plan=None, layout=None, verbose=True, dim_tol=3.0, area_tol=(1.0, .012)):
    """Machine check of a level (common + own file merged; layouts/Lxx.json "plan" partitions too).
    Prints a compact table and returns {"level","pass","fail","checks":{name:{"pass","fail","detail":[..]}}}.
    dim_tol cm;  area_tol (m2, share of the area) for offices, the larger one counts; other rooms 1.5 m2 or 5 %.
    What each check means:
      dims       both ends of a printed dimension are moved to the nearest digitised line (wall axis/face, column, mullion, facade);
                 the distance between those lines must equal the printed number.  A few were picked at odd points in the CAD: after
                 a look at the plan copy such a dimension to the file's "dims" with "explained": "why" and it is no longer counted
      areas      gross_areas() (brochure rule) against the printed label;  labels = every printed area belongs to a room
      polygons   simple, counter-clockwise, no repeated point, inside the slab;  overlap = rooms do not overlap each other or walls
      filling    rooms + walls + solids + lifts + facade zone cover the whole outline
      doors      door sits on the wall it names, plausible width and swing;  joints = no wall end stops 0.4-10 cm short of a neighbour
      facade     stations increase and lie on the run, windows do not overlap;  ids = unique ids, office references exist
      layout     drawn office partitions: doors on walls, joints, items inside their office and in the catalogue"""
    P = plan if isinstance(plan, dict) else load_level(level)
    C = {}
    R = P.get("rooms", [])
    offices = any(r["kind"] == "office" for r in R)          # without them (only common.json exists) half of the checks wait

    def put(name, ok, bad, note=""):
        C[name] = {"pass": int(ok), "fail": len(bad), "note": note, "detail": bad}
    # printed dimensions
    D = check_dims(P, level) if P.get("outline") else []
    if D:
        told = [d for d in P.get("dims", []) if d.get("explained")]
        known = [d for d in D if (d["delta"] is None or abs(d["delta"]) > dim_tol or "FACE" in d["refs"][0] + d["refs"][1]) and any(t["printed_cm"] == d["printed_cm"] and math.dist(t["a"], d["a"]) < .1 for t in told)]
        D = [d for d in D if d not in known]
        got = [d for d in D if d["delta"] is not None]
        bad = [f"{d['printed_cm']} printed, {d['measured']} drawn ({d['delta']:+.1f} cm)  {d['a']} - {d['b']}  [{d['refs'][0]} | {d['refs'][1]}]"
               for d in got if abs(d["delta"]) > dim_tol]
        bad += [f"{d['printed_cm']} printed, {d['measured']} drawn, but it ends on the face of a wall and not on its axis: is the wall half its thickness off?  {d['a']} - {d['b']}  [{d['refs'][0]} | {d['refs'][1]}]"
                for d in got if abs(d["delta"]) <= dim_tol and "FACE" in d["refs"][0] + d["refs"][1]]
        bad += [f"{d['printed_cm']} printed: nothing digitised at {d['a'] if d['refs'][0] is None else d['b']}" for d in D if d["delta"] is None]
        e = np.array([d["delta"] for d in got] or [0])
        put("dims", len(D) - len(bad), bad if offices else [], f"rms {np.sqrt(np.mean(e ** 2)):.1f} cm, max {np.abs(e).max():.1f} cm over {len(got)}" + (f", {len(known)} more explained in the file" if known else "") if offices else f"of {len(D)}, the others need the level file")
    # areas
    if R and P.get("outline"):
        G = gross_areas(P)
        ok, bad, e = 0, [], []
        for r in R:
            if not r.get("area_printed") or r.get("area_check") is False:
                continue
            g = r.get("area_gross") if r["kind"] in OUTSIDE and r.get("area_gross") else G[r["id"]]
            g += sum(G.get(i, 0) for i in r.get("area_with", []))          # label that covers several rooms
            d = g - r["area_printed"]
            if r["kind"] == "office":
                e.append(d)
            tol = area_tol if r["kind"] == "office" else (1.5, .05)
            if abs(d) <= max(tol[0], tol[1] * r["area_printed"]):
                ok += 1
            else:
                bad.append(f"{r['id']} {r['kind']}: printed {r['area_printed']}, drawn {g:.1f} ({d:+.1f} m2)")
        put("areas", ok, bad, f"offices: mean {np.mean(e):+.2f}, rms {np.sqrt(np.mean(np.square(e))):.2f} m2 ({len(e)})" if e else "")
        bad, ok = [], 0
        for l in labels(level):
            q = Point(l["p"])
            r = [x for x in R if Polygon(x["poly"]).buffer(.3).contains(q)]
            m = [x for x in R if x.get("area_printed") == l["area"] and Polygon(x["poly"]).distance(q) < 4]
            if m or any(x.get("area_check") is False for x in r):
                ok += 1
            else:
                bad.append(f"label {l['no'] or ''} {l['area']} m2 at {l['p']} has no room with that area" + (f" (there: {r[0]['id']} {r[0].get('area_printed')})" if r else ""))
        put("labels", ok, bad if offices else [], "" if offices else f"of {ok + len(bad)}, the others need the level file")
    # polygons
    ok, bad = 0, []
    slab = Polygon((P.get("slab") or {}).get("outer") or P.get("outline") or [(0, 0), (1, 0), (1, 1)]).buffer(.03)
    for n, c, chk in [("outline", P.get("outline"), 0), ("inner", P.get("inner"), 0), ("slab", (P.get("slab") or {}).get("outer"), 0)] + \
            [(r["id"], r["poly"], 1) for r in R] + [(s["id"], s["poly"], 0) for s in P.get("solids", []) if s.get("poly")]:
        if not c:
            continue
        g = Polygon(c)
        e = [t for t, b in (("self-intersecting", not g.is_valid), ("clockwise", g.is_valid and not g.exterior.is_ccw), ("repeated end point", len(c) > 1 and c[0] == c[-1]),
                            ("outside the slab", bool(chk) and g.is_valid and g.difference(slab).area > .02),
                            ) if b]
        ok, bad = (ok, bad + [f"{n}: " + ", ".join(e)]) if e else (ok + 1, bad)
    for r in R:
        a = Polygon(r["poly"], r.get("holes") or None).area
        if r.get("area_poly") is not None and min(abs(a - r["area_poly"]), abs(Polygon(r["poly"]).area - r["area_poly"])) > .06:
            bad.append(f"{r['id']}: area_poly {r['area_poly']} but the polygon has {a:.2f}")
    put("polygons", ok, bad)
    # overlaps and filling
    if R:
        W = poche(P)
        q = [(r["id"], r["kind"], Polygon(r["poly"], r.get("holes") or None).buffer(0)) for r in R]
        bad = [f"{a[0]} / {b[0]}: {a[2].intersection(b[2]).area:.2f} m2" for i, a in enumerate(q) for b in q[i + 1:]
               if a[2].intersects(b[2]) and a[2].intersection(b[2]).area > .02]
        WW = poche(P, solids=False)
        bad += [f"{i} / walls: {g.intersection(WW).area:.2f} m2" for i, k, g in q if k not in OUTSIDE and g.intersection(WW).area > .05]
        put("overlap", len(q) - len(bad), bad)
        O, N = Polygon(P["outline"]), floor_inner(P)
        full = unary_union([g for _, k, g in q] + [W] + [Polygon(e["shaft"]) for e in P.get("elevators", [])] + [solid_poly(s) for s in P.get("solids", [])] + [O.difference(N)])
        rest = [g for g in _polys(O.difference(full.buffer(.004)).buffer(-.01).buffer(.01)) if g.area > .03]
        put("filling", 1 - bool(rest), [f"{g.area:.2f} m2 without room at ({g.representative_point().x:.2f}, {g.representative_point().y:.2f})" for g in sorted(rest, key=lambda g: -g.area)] if offices else [],
            f"{100 * (1 - sum(g.area for g in rest) / O.area):.2f} % of the outline covered" + ("" if offices else " (no offices yet: not counted)"))
    # doors, joints
    walls = P.get("walls", [])
    ok, bad = _check_doors([d for d in P.get("doors", [])], walls)
    put("doors", ok, bad)
    zone = [Polygon(P["outline"]).buffer(.35).difference(floor_inner(P))] if P.get("outline") else []
    J = _joint_gaps([w for w in walls if full_height(w)], [s for s in P.get("solids", [])] + zone)
    put("joints", 2 * len(walls) - len(J), [f"{i}: end {p} stops {g * 100:.1f} cm short" for i, p, g in J])
    # facade
    ok, bad = 0, []
    for f in P.get("facade", []):
        L = math.dist(f["a"], f["b"])
        s = f.get("stations", [])
        w = f.get("windows", [])
        e = []
        if any(b - a < .02 for a, b in zip(s, s[1:])):
            e.append("stations not increasing")
        if s and (s[0] < -.03 or s[-1] > L + .25):         # a first fin may be let into its pier, at a re-entrant corner the last post stands behind the corner
            e.append(f"stations outside 0..{L:.3f}")
        if any(q["s1"] <= q["s0"] or q["s0"] < -.01 or q["s1"] > L + .01 for q in w) or any(b["s0"] < a["s1"] for a, b in zip(w, w[1:])):
            e.append("windows overlap or leave the run")
        for d in f.get("doors", []):
            u = (np.array(f["b"], float) - f["a"]) / L
            r = np.array(d["c"], float) - f["a"]
            if not -.05 < r @ u < L + .05 or abs(r @ np.array((-u[1], u[0]))) > .45:
                e.append(f"door {d.get('id')} not on the run")
        ok, bad = (ok, bad + [f"{f['id']}: " + ", ".join(e)]) if e else (ok + 1, bad)
    put("facade", ok, bad)
    # ids
    ids = Counter((k, e.get("id")) for k in ("walls", "solids", "doors", "facade", "stairs", "elevators", "rooms") for e in P.get(k, []))
    bad = [f"{k[0]}: id {k[1]!r} used {n} times" for k, n in ids.items() if n > 1 and k[1]] + [f"{k[0]}: {n} entries without id" for k, n in ids.items() if not k[1]]
    rid = {r["id"] for r in R}
    bad += [f"wall {w['id']}: office {w['office']} does not exist" for w in walls if w.get("office") and w["office"] not in rid]
    put("ids", len(ids), bad)
    # layouts
    if layout is None:
        f = DATA / f"layouts/{'L06' if level in ('L07', 'L08', 'L09', 'L10') else level}.json"
        layout = json.loads(f.read_text()) if f.exists() else {}
    if layout:
        cat = _catalog()
        ok, bad = 0, []
        for off, L in layout.items():
            q = L.get("plan") if isinstance(L, dict) else None
            if not q:
                continue
            r = next((x for x in R if x["id"] == off), None)
            if r is None:
                bad.append(f"{off}: no such room")
                continue
            o1, b1 = _check_doors(q.get("doors", []), q.get("walls", []) + walls)
            J = _joint_gaps([w for w in q.get("walls", []) if full_height(w)], [w for w in walls if full_height(w)] + list(P.get("solids", [])) + zone)
            b1 += [f"{i}: end {p} stops {g * 100:.1f} cm short" for i, p, g in J]
            g = Polygon(r["poly"]).buffer(.12)
            for it in q.get("items", []):
                if it["id"] not in cat:
                    b1.append(f"unknown item {it['id']}")
                elif not g.contains(Point(it["p"])):
                    b1.append(f"{it['id']} at {it['p']} lies outside")
                else:
                    o1 += 1
            ok += o1
            bad += [f"{off} {b}" for b in b1]
        put("layout", ok, bad)
    res = {"level": level, "pass": sum(c["pass"] for c in C.values()), "fail": sum(c["fail"] for c in C.values()), "checks": C}
    if verbose:
        print(f"AUDIT {level}  (page {page_of(level)})   pass {res['pass']}   fail {res['fail']}")
        for k, c in C.items():
            print(f"  {k:9s} {c['pass']:4d} ok {c['fail']:3d} bad  {c['note']}")
        for k, c in C.items():
            for t in c["detail"][:40]:
                print(f"    {k}: {t}")
            if len(c["detail"]) > 40:
                print(f"    {k}: ... {len(c['detail']) - 40} more")
    return res


# ----------------------------------------------------------------------------------------------------------------- CLI
def main(argv=None):
    import argparse
    ap = argparse.ArgumentParser(description="STATUS plan digitising toolkit", formatter_class=argparse.RawDescriptionHelpFormatter, epilog=__doc__)
    sp = ap.add_subparsers(dest="cmd", required=True)

    def add(name, *pos, **opt):
        p = sp.add_parser(name)
        for a, kw in pos:
            p.add_argument(a, **kw)
        for a, kw in opt.items():
            p.add_argument("--" + a.replace("_", "-"), **kw)
        return p
    box4 = ("region", dict(nargs="*", type=float, help="x0 y0 x1 y1 in metres"))
    ppm = dict(type=float, default=60)
    add("crop", ("page", {}), ("out", {}), box4, ppm=ppm, grid=dict(type=float, default=1), layer=dict(default="clean"), dims=dict(action="store_true"))
    add("stack", ("out", {}), box4, ppm=ppm, pages=dict(default="18,19,20,21,22"), grid=dict(type=float, default=1), dims=dict(action="store_true"))
    add("overlay", ("page", {}), ("out", {}), box4, ppm=ppm, grid=dict(type=float, default=1), no_layout=dict(action="store_true"), layout=dict(default="plan"),
        show=dict(default="rooms,walls,doors,facade,items,dims,ids"), no_plan_image=dict(action="store_true"))
    for c in ("audit", "dims", "labels"):
        add(c, ("page", {}))
    add("snap", ("page", {}), ("pts", dict(nargs=4, type=float)), search=dict(type=float, default=.12), t=dict(type=float))
    add("symbols", ("page", {}), ("template", {}), box4, angles=dict(default=""), thr=dict(type=float, default=.55))
    add("templates", build=dict(action="store_true"))
    add("room", ("page", {}), ("pts", dict(nargs=2, type=float)))
    add("merge", ("page", {}), ("out", {}))
    # allow "crop L02 out.png x0 y0 x1 y1 ppm": a fifth number is the scale; negative coordinates are fine
    args = list(sys.argv[1:] if argv is None else argv)
    args = [" " + a if re.fullmatch(r"-\d*\.?\d+", a) else a for a in args]
    a = ap.parse_args(args)
    a.page = getattr(a, "page", None)
    a.page = int(a.page) if a.page and a.page.isdigit() else a.page
    reg_ = list(getattr(a, "region", None) or [])
    if len(reg_) == 5:
        a.ppm = reg_.pop()
    reg_ = tuple(reg_) if len(reg_) == 4 else None
    if a.cmd == "crop":
        crop(a.page, *(reg_ or EXTENT), a.ppm, grid=a.grid or None, layer=a.layer, dims=a.dims, out=a.out)
    elif a.cmd == "stack":
        stack([int(p) if p.isdigit() else p for p in a.pages.split(",")], *(reg_ or EXTENT), a.ppm, grid=a.grid or None, dims=a.dims, out=a.out)
    elif a.cmd == "overlay":
        overlay(a.page, None, {} if a.no_layout else None, a.out, reg_, a.ppm, show=a.show.split(","), layout_id=a.layout, grid=a.grid or None, background=not a.no_plan_image)
    elif a.cmd == "audit":
        return 1 if audit(level_of(a.page))["fail"] else 0
    elif a.cmd == "dims":
        for d in dims(a.page):
            print(f"{str(d['printed_cm']):>5s} cm  {d['a']} - {d['b']}  exact {d['measured']:.3f} m")
    elif a.cmd == "labels":
        for l in labels(a.page):
            print(f"{l['no'] or '-':>4s} {l['area']:>5d} m2  at {l['p']}")
    elif a.cmd == "snap":
        print(json.dumps(snap_line(a.page, a.pts[:2], a.pts[2:], a.search, a.t)))
    elif a.cmd == "symbols":
        H = find_symbols(a.page, a.template, [float(v) for v in a.angles.split(",")] if a.angles else None, reg_, a.thr)
        print("\n".join(json.dumps(h) for h in H) + f"\n{len(H)} hits")
    elif a.cmd == "templates":
        if a.build:
            build_templates(True)
        templates()
    elif a.cmd == "room":
        P = load_level(level_of(a.page))
        q = net_poly(P, a.pts)
        if q is None:
            print("inside a wall")
            return 1
        r = {"id": "?", "kind": "office", "poly": q["poly"]}
        P["rooms"] = [x for x in P.get("rooms", []) if not Polygon(x["poly"]).intersects(Polygon(q["poly"]).buffer(-.05))] + [r]
        print(json.dumps({**q, "area_gross": gross_areas(P)["?"]}))
    elif a.cmd == "merge":
        save_plan(a.out, load_level(level_of(a.page)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
