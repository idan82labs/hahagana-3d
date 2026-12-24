"""Parts shared by the street furniture generators: footings, flanges, masts, LED heads, brackets, lettering and sign plates."""
from functools import lru_cache
from street_kit import *

FONT = os.environ.get("STREET_FONT") or "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf"      # SIL OFL 1.1, has Latin and Hebrew
CONC = "concrete_light"
cr2 = lambda a, b: a[0] * b[1] - a[1] * b[0]


def bez(a, b, c, d, n):
    """cubic Bezier through n + 1 points"""
    t = np.linspace(0, 1, n + 1)[:, None]; a, b, c, d = (np.asarray(p, float) for p in (a, b, c, d)); return a * (1 - t) ** 3 + 3 * b * t * (1 - t) ** 2 + 3 * c * t * t * (1 - t) + d * t ** 3


def plate(a, ring, t, m, z=0.0, ch=0.0, **k):
    """flat plate cut from a 2-D outline, in the local xy plane, from z to z + t"""
    p = [(ch, z), (0, z + ch), (0, z + t - ch), (ch, z + t)] if ch else [(0, z), (0, z + t)]; return a.slab(ring, p, m, **k)


def bolt(a, p, r=.012, h=.03, m="street_galv", washer=True):
    """anchor bolt end with nut and washer, standing on p"""
    with a.at(p):
        big = r > .008; z = .003 if washer else 0                          # small ones without chamfers
        if washer: a.cyl((0, 0, 0), r * 2.1, .003, m, seg=10 if big else 8, caps=(False, True))
        a.cyl((0, 0, z), r * 1.75, r * 1.5, m, seg=6, ch=r * .18 * big, caps=(False, True)); a.cyl((0, 0, z + r * 1.5), r, max(h - r * 1.5, .004), m, seg=8 if big else 6, ch=r * .25 * big, caps=(False, True))


def footing(a, w=.5, z=.05, d=None, m=CONC, r=.03):
    """concrete foot that rises a little above the ground"""
    d = d or w
    if a.L == 2: return
    a.slab(rrect(w, d, r if a.L == 0 else 0, 2), [(0, -.12), (0, z - .012), (.012, z)] if a.L == 0 else [(0, -.1), (0, z)], m, caps=(False, True))


def flange(a, r, m, s=.34, z=.05, t=.02, gus=.13, bolts=True, bm="street_galv"):
    """square base plate with anchor bolts and four gussets; returns the height of its top"""
    if a.L == 2: return 0.0
    if a.L == 1: a.box((0, 0, z), (s, s, t), m, r=0); return z + t
    a.slab(rrect(s - .03, s - .03, .02, 2), [(0, z - .004), (0, z + .012)], CONC, caps=(False, False)); z += .012; a.slab(rrect(s, s, .02, 3), [(.002, z), (0, z + .002), (0, z + t - .002), (.002, z + t)], m); z += t; e = s / 2 - .05
    if bolts: [bolt(a, (x * e, y * e, z), .012, .045, bm) for x in (-1, 1) for y in (-1, 1)]
    if gus:
        for k in range(4):
            with a.at(rz=90 * k):
                with a.at((0, .004, 0), rx=90): plate(a, [(r * .92, z), (s / 2 - .015, z), (s / 2 - .015, z + .02), (r * .96 + .01, z + gus), (r * .92, z + gus)], .008, m)
    a.lathe([(r + .007, z), (r + .001, z + .007)], m, seg=20); return z


def hatch(a, r, z0, z1, m, ang=62, face=0.0, r1=None):
    """service door of a mast: curved cover with a gap around it and a triangular lock; face = direction in degrees from +y"""
    if a.L: return
    r1 = r1 or r; n = 6
    def patch(da, dz, o): t = np.radians(90 + np.linspace(ang / 2 + da, -ang / 2 - da, n + 1)); return np.array([[((lerp(r, r1, (z - z0) / (z1 - z0)) + o) * cos(q), (lerp(r, r1, (z - z0) / (z1 - z0)) + o) * sin(q), z) for z in (z0 - dz, z1 + dz)] for q in t])
    with a.at(rz=face):
        with a.fixed_ao(.35): a.grid(patch(3.0, .005, .0012), "street_cable", flip=True)
        a.grid(patch(0, 0, .0042), m, thick=.004, flip=True, angle=40); zl = lerp(z0, z1, .5)
        with a.at((0, lerp(r, r1, .5) + .0045, zl), rx=-90): a.cyl((0, 0, 0), .011, .004, "street_galv", seg=10, ch=.001, caps=(False, True)); a.flat(circle(.0055, 3), "street_cable", .0044)


def optics(a, W, L, nx, ny, m="street_led", z=0.0, h=.003, dim=.40, c=(0, 0)):
    """LED module seen through its cover: one small raised optic per LED (local xy plane, looking to +z). The pattern is in the vertex colours and in the relief, so it shows by day; at night the whole face glows"""
    x, y = (np.linspace(-q / 2, q / 2, 2 * n + 1) + o for q, n, o in ((W, nx, c[0]), (L, ny, c[1]))); i, j = np.meshgrid(np.arange(len(x)), np.arange(len(y)), indexing="ij"); on = (i % 2 == 1) & (j % 2 == 1); P = np.stack([x[i], y[j], z + h * on], 2); P = P.reshape(-1, 3); k = len(y)
    F, T = [], []
    for u in range(1, len(x), 2):
        for v in range(1, len(y), 2):
            q = [(u + p) * k + v + r for p, r in ((-1, -1), (0, -1), (1, -1), (1, 0), (1, 1), (0, 1), (-1, 1), (-1, 0))]; o = u * k + v
            for e in range(8): F.append((o, q[e], q[(e + 1) % 8])); T += [1.0, dim, dim]
    a.add(P, F, m, P[:, :2], angle=180, weight="angle", tint=np.array(T)[:, None] * np.ones(3))


def pocket_text_ok(): return Path(FONT).exists()


# ------------------------------------------------------------------ lettering: outlines of an open font as flat triangles
@lru_cache(None)
def _font():
    from fontTools.ttLib import TTFont
    f = TTFont(FONT); return f, f.getGlyphSet(), f.getBestCmap(), f["head"].unitsPerEm, f["hmtx"]


@lru_cache(None)
def glyph(ch, n=3):
    """closed contours (N x 2, em = 1) and the advance of one character; n = points per curve piece"""
    from fontTools.pens.basePen import BasePen
    f, gs, cm, em, hm = _font()
    class Pen(BasePen):
        def __init__(s): super().__init__(gs); s.C = []
        def _moveTo(s, p): s.C.append([p])
        def _lineTo(s, p): s.C[-1].append(p)
        def _qCurveToOne(s, c, p): a = s.C[-1][-1]; s.C[-1] += [((1 - t) ** 2 * a[0] + 2 * t * (1 - t) * c[0] + t * t * p[0], (1 - t) ** 2 * a[1] + 2 * t * (1 - t) * c[1] + t * t * p[1]) for t in (np.arange(1, n + 1) / n).tolist()]
        def _curveToOne(s, c, d, p): a = s.C[-1][-1]; s.C[-1] += [tuple((1 - t) ** 3 * a[i] + 3 * t * (1 - t) ** 2 * c[i] + 3 * t * t * (1 - t) * d[i] + t ** 3 * p[i] for i in (0, 1)) for t in (np.arange(1, n + 1) / n).tolist()]
        def _closePath(s): pass
        def _endPath(s): pass
    if ord(ch) not in cm: raise SystemExit(f"no glyph for {ch!r}")
    g = cm[ord(ch)]; p = Pen(); gs[g].draw(p); out = []
    for c in p.C:
        q = np.array(c, float) / em
        if len(q) > 1 and np.allclose(q[0], q[-1]): q = q[:-1]
        q = q[np.linalg.norm(q - np.roll(q, 1, 0), axis=1) > 1e-4]
        if len(q) > 2: out.append(q)
    return out, hm[g][0] / em


def is_heb(s): return any("\u0590" <= c <= "\u05ff" for c in s)


def visual(s):
    """logical order -> left to right order on the plate: Hebrew runs right to left, digits and Latin inside keep their direction"""
    if not is_heb(s): return s
    import re
    return "".join(x[::-1] if re.fullmatch(r"[0-9A-Za-z.,:%+-]+", x) and len(x) > 1 else x for x in reversed(re.findall(r"[0-9A-Za-z][0-9A-Za-z.,:%+-]*|.", s))).translate(str.maketrans("()", ")("))


def text_width(s, h, track=0.0): return sum(glyph(c)[1] + track for c in s) * h - track * h


@lru_cache(None)
def _tris(ch, n):
    """triangulated glyph: vertices, triangles"""
    C, adv = glyph(ch, n)
    if not C: return None
    from shapely.geometry import Polygon
    A = [Polygon(c).buffer(0) for c in C]; order = sorted(range(len(C)), key=lambda i: -A[i].area); outer, V, T, k = [], [], [], 0
    for i in order:                                 # counters are the contours that lie inside an outer one
        for o in outer:
            if A[o["i"]].contains(A[i].representative_point()) and not any(A[h].contains(A[i].representative_point()) for h in o["h"]): o["h"].append(i); break
        else: outer.append(dict(i=i, h=[]))
    for o in outer:
        R = [_c(C[o["i"]], True)] + [_c(C[h], False) for h in o["h"]]; q = np.concatenate(R)
        for a, b, c in earcut.triangulate_float64(q, np.cumsum([len(r) for r in R]).astype(np.uint32)).reshape(-1, 3).tolist():
            if cr2(q[b] - q[a], q[c] - q[a]) < 0: b, c = c, b
            T.append((k + a, k + b, k + c))
        V.append(q); k += len(q)
    return np.concatenate(V), T


def _c(r, ccw): return r if (area2(r) > 0) == ccw else r[::-1]


def text(a, s, h, m, x=0.0, y=0.0, z=0.0, align="c", track=0.0, tint=None, n=None, sx=1.0, raw=False):
    """lettering in the local xy plane (z towards the viewer). h = em height (capitals are .73 h); s in logical order; align l / c / r around x; y = base line"""
    s = s if raw else visual(s); w = text_width(s, h * sx, track); cx = x - {"l": 0, "c": w / 2, "r": w}[align]; n = n or a.q(3, 1, 1); V, F, k = [], [], 0
    for ch in s:
        t = _tris(ch, n)
        if t: q, T = t; V.append(np.c_[q[:, 0] * h * sx + cx, q[:, 1] * h + y, np.full(len(q), z)]); F += [tuple(i + k for i in f) for f in T]; k += len(q)
        cx += (glyph(ch)[1] + track) * h * sx
    if V: V = np.concatenate(V); a.add(V, F, m, V[:, :2], np.tile((0, 0, 1.), (3 * len(F), 1)), tint=tint)
    return w


def shape(a, rings, m, z=0.0, tint=None):
    """flat print with holes: rings = [outer, hole, ...] in the local xy plane"""
    R = [_c(np.asarray(r, float), i == 0) for i, r in enumerate(rings)]; q = np.concatenate(R); F = []
    for i, j, k in earcut.triangulate_float64(q, np.cumsum([len(r) for r in R]).astype(np.uint32)).reshape(-1, 3).tolist():
        if cr2(q[j] - q[i], q[k] - q[i]) < 0: j, k = k, j
        F.append((i, j, k))
    V = np.c_[q, np.full(len(q), z)]; return a.add(V, F, m, q, np.tile((0, 0, 1.), (3 * len(F), 1)), tint=tint)


def arrow(p, q, w, hw, hl):
    """outline of a straight arrow from p to q: shaft width w, head width hw, head length hl"""
    p, q = np.asarray(p, float), np.asarray(q, float); d = unit(q - p); n = np.array([-d[1], d[0]]); s = q - d * hl; return np.array([p - n * w / 2, s - n * w / 2, s - n * hw / 2, q, s + n * hw / 2, s + n * w / 2, p + n * w / 2])


# ------------------------------------------------------------------ sign plates (local frame: x right, y up, z to the viewer, 0 = back of the plate)
def sign_plate(a, ring, m, t=.003, back="street_galv", rim=True, folded=.012):
    """aluminium sign blank: print colour m on the front, bare metal behind, folded edge"""
    if a.L == 2: a.slab(ring, [(0, 0), (0, .012)], back, top=m); return .012
    if a.L == 1: a.slab(ring, [(0, 0), (0, folded)], back, top=m); return folded
    a.slab(ring, [(.004, 0), (0, .002), (0, folded - .002), (.0015, folded)], back, top=m); return folded


def clamp(a, r, z, y0, m="street_galv", w=.09):
    """pipe clamp that holds a plate in front of a round post (post axis = z, plate back at y0 > r)"""
    if a.L: return
    a.lathe([(r + .0005, z - .015), (r + .004, z - .015), (r + .004, z + .015), (r + .0005, z + .015)], m, seg=16); a.box((0, (r + y0) / 2 + .001, z - .011), (w, y0 - r, .022), m, r=.002)
    for s in (-1, 1): a.cyl((s * (r + .013), -.012, z), .004, .03, m, seg=6, axis="y")


def post(a, h, r=.03, m="street_galv", z0=0.0, cap=True, seg=(16, 8, 4), foot=True):
    """round steel post set in the pavement, with plastic cap"""
    if foot and a.L == 0: a.lathe([(r + .05, z0), (r + .045, z0 + .012), (r + .004, z0 + .02), (r, z0 + .02)], CONC, seg=16)
    a.cyl((0, 0, z0 - (.05 if a.L < 2 else 0)), r, h - z0 + (.05 if a.L < 2 else 0), m, seg=a.q(*seg), caps=(False, True))
    if cap and a.L == 0: a.lathe([(r + .003, h - .02), (r + .003, h + .002), (r - .004, h + .009), (0, h + .011)], "street_black", seg=16)
