"""Building blocks of the ground-floor interiors: slat walls, stone cladding, boards, beams, plank ceilings, lathed goods, shelves, curtains, stairs.

Everything is written into meshkit Parts. Wall pieces use the local frame of l00_plan.Face: x to the right along the wall, y into the wall
(room at y < 0), z up. Wood grain, slats and brushing run along +v in every texture set, so each function lays v along the grain."""
import math, random, sys
from pathlib import Path
import numpy as np
from shapely.geometry import LineString, Point, Polygon, box as sbox
from shapely.geometry.polygon import orient
from shapely.ops import unary_union
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
from meshkit import Kit, Part, ccw, triangulate  # noqa: E402

nrm = lambda v: v / np.maximum(np.linalg.norm(v, axis=-1, keepdims=True), 1e-12)


class Loc(Part):
    """a Part seen through a local frame at (o, z) turned by rot degrees"""
    def __init__(s, part, o=(0, 0), rot=0.0, z=0.0):
        s.p = part; s.name = part.name; s.color = None; c, q = math.cos(math.radians(rot)), math.sin(math.radians(rot)); s.R = np.array([[c, -q, 0], [q, c, 0], [0, 0, 1.0]]); s.o = np.array([o[0], o[1], z], float); s.rot = rot
    office = property(lambda s: s.p.office, lambda s, v: None)
    def tris(s, mat, p, uv, idx=None, n=None, color=None, pane=None):
        p = np.asarray(p, float).reshape(-1, 3) @ s.R.T + s.o; n = None if n is None else np.asarray(n, float).reshape(-1, 3) @ s.R.T
        s.p.tris(mat, p, uv, idx, n, color if color is not None else s.color, pane)
    def w(s, x, y=0.0): q = s.R[:2, :2] @ np.array([x, y], float) + s.o[:2]; return (float(q[0]), float(q[1]))
    def sub(s, x=0, y=0, rot=0, z=0): return Loc(s.p, s.w(x, y), s.rot + rot, s.o[2] + z)


def on(part, face, x=0.0, y=0.0, z=0.0): return Loc(part, face.P(x, y), face.rot, z)


# ------------------------------------------------------------------ faces and boxes
def rect(l, mat, x0, x1, z0, z1, y=0.0, uvo=(0, 0), color=None, turn=False):
    """plane piece that faces the room; turn = grain along x"""
    if x1 - x0 < 1e-5 or z1 - z0 < 1e-5: return
    uv = [(x + uvo[0], z + uvo[1]) for x, z in ((x0, z0), (x1, z0), (x1, z1), (x0, z1))]
    l.quad(mat, (x0, y, z0), (x1, y, z0), (x1, y, z1), (x0, y, z1), [(v, u) for u, v in uv] if turn else uv, color=color)


_AX = ((0, 1), (0, -1), (1, 1), (1, -1), (2, 1), (2, -1))


def block(l, mat, x0, x1, y0, y1, z0, z1, ch=0.003, grain="z", uvo=(0, 0), skip="", color=None):
    """chamfered box; grain = axis of the texture's v; skip = hidden faces out of x- x+ y- y+ z- z+ written as 'l r f b d u' (left, right, front = room side, back, down, up)"""
    lo, hi = np.array([x0, y0, z0], float), np.array([x1, y1, z1], float); sz = hi - lo
    if (sz <= 1e-6).any(): return
    e = min(ch, *(sz * .45)); g = "xyz".index(grain); o1, o2 = [a for a in range(3) if a != g]; hid = {"l": (0, -1), "r": (0, 1), "f": (1, -1), "b": (1, 1), "d": (2, -1), "u": (2, 1)}; hid = {hid[c] for c in skip}
    P, N, T, I = [], [], [], []
    def uvs(Q, k):
        """texture frame of a face whose normal is mostly along axis k"""
        if k == g: return [(q[o1] + uvo[0], q[o2] + uvo[1]) for q in Q]
        a = o1 if k == o2 else o2; return [(q[a] + (0 if a == o1 else sz[o1]) + uvo[0], q[g] + uvo[1]) for q in Q]
    def add(Q, n, k):
        Q = np.array(Q, float); n = np.array(n, float); n /= np.linalg.norm(n)
        if np.cross(Q[1] - Q[0], Q[2] - Q[0]) @ n < 0: Q = Q[::-1]
        b = len(P); P.extend(Q); N.extend([n] * len(Q)); T.extend(uvs(Q, k)); I.extend([[b, b + i, b + i + 1] for i in range(1, len(Q) - 1)])
    end = lambda a, s: hi[a] if s > 0 else lo[a]
    for k, s in _AX:
        if (k, s) in hid: continue
        u, v = [a for a in range(3) if a != k]; Q = []
        for a, b in ((-1, -1), (1, -1), (1, 1), (-1, 1)): q = np.zeros(3); q[k] = end(k, s); q[u] = end(u, a) - a * e; q[v] = end(v, b) - b * e; Q.append(q)
        n = np.zeros(3); n[k] = s; add(Q, n, k)
    if e > 1e-5:
        for k in range(3):
            u, v = [a for a in range(3) if a != k]
            for su in (-1, 1):
                for sv in (-1, 1):
                    if (u, su) in hid and (v, sv) in hid: continue
                    Q = []
                    for t, a in ((-1, 1), (1, 1), (1, 0), (-1, 0)): q = np.zeros(3); q[k] = end(k, t) - t * e; q[u] = end(u, su) - (0 if a else su * e); q[v] = end(v, sv) - (sv * e if a else 0); Q.append(q)
                    n = np.zeros(3); n[u], n[v] = su, sv; add(Q, n, u if u != g else v)
        for a in (-1, 1):
            for b in (-1, 1):
                for c in (-1, 1):
                    if sum(h in hid for h in ((0, a), (1, b), (2, c))) > 1: continue
                    X, Y, Z = end(0, a), end(1, b), end(2, c); add([(X, Y - b * e, Z - c * e), (X - a * e, Y, Z - c * e), (X - a * e, Y - b * e, Z)], (a, b, c), 1 if g != 1 else 0)
    l.tris(mat, P, T, I, N, color)


def plate(l, mat, poly, y, t=.02, ch=.002, uvo=(0, 0), color=None, sides=True, turn=False, uvs=(1, 1)):
    """flat plate in front of the plane y (back at y, face at y - t) from a polygon in (x, z), chamfered front edge; uvs = stretch of the texture"""
    p = orient(poly, 1.0); o = np.array(p.exterior.coords)[:-1]; f = y - t; q = p.buffer(-ch, join_style=2, mitre_limit=8) if ch > 0 else p
    if q.is_empty or q.geom_type != "Polygon": return
    r = np.array(orient(q, 1.0).exterior.coords)[:-1]; U = (lambda a: [(z + uvo[1], x + uvo[0]) for x, z in a]) if turn else (lambda a: [(x * uvs[0] + uvo[0], z * uvs[1] + uvo[1]) for x, z in a])
    v, t3 = triangulate([tuple(c) for c in r], [list(h.coords)[:-1] for h in q.interiors]); l.tris(mat, np.c_[v[:, 0], np.full(len(v), f), v[:, 1]], U(v), t3, np.tile((0, -1, 0), (len(v), 1)), color)
    same = len(r) == len(o)
    if same: k = int(np.argmin(((r - o[0]) ** 2).sum(1))); r = np.roll(r, -k, 0)
    P, T, N, I = [], [], [], []
    for i in range(len(o)):
        a, b = o[i], o[(i + 1) % len(o)]; d = nrm(b - a); n = np.array([d[1], -d[0]])
        def add(Q, nn, uv):
            m = len(P); P.extend(Q); N.extend([nn] * 4); T.extend(uv); I.extend([[m, m + 1, m + 2], [m, m + 2, m + 3]])
        yc = f + (ch if same else 0)
        if same and ch > 0: c, e = r[(i + 1) % len(o)], r[i]; add([(a[0], yc, a[1]), (b[0], yc, b[1]), (c[0], f, c[1]), (e[0], f, e[1])], nrm(np.array([n[0], -1, n[1]])), U([a, b, c, e]))
        if sides: add([(a[0], y, a[1]), (b[0], y, b[1]), (b[0], yc, b[1]), (a[0], yc, a[1])], np.array([n[0], 0, n[1]]), U([a, b, b + n * t, a + n * t]))
    if P: l.tris(mat, P, T, I, N, color)


# ------------------------------------------------------------------ wall finishes
def intervals(x0, x1, cuts):
    """[x0, x1] without the cuts"""
    out, c = [], x0
    for a, b in sorted(cuts):
        if a > c + 1e-4: out.append((c, min(a, x1)))
        c = max(c, b)
    if c < x1 - 1e-4: out.append((c, x1))
    return [(a, b) for a, b in out if b - a > 1e-4]


def slats(l, x0, x1, z0, z1, y=0.0, pitch=.095, w=.072, d=.03, mat="wood_slats", back="bld_joint_dark", ch=.004, seed=1, holes=(), gap=.0, tone=.10, v0=0.0):
    """vertical battens in front of a dark backing; holes = [(x0, x1, z0, z1)]: battens stop there"""
    n = max(1, round((x1 - x0) / pitch)); p = (x1 - x0) / n; w = min(w, p * .85); r = np.random.default_rng(seed); yb = y - .004
    for q in polys2(sbox(x0, z0, x1, z1).difference(unary_union([sbox(h[0], h[2], h[1], h[3]) for h in holes]))) if holes else [sbox(x0, z0, x1, z1)]:
        v, tr = triangulate(list(q.exterior.coords)[:-1], [list(h.coords)[:-1] for h in q.interiors]); l.tris(back, np.c_[v[:, 0], np.full(len(v), yb), v[:, 1]], v, tr, np.tile((0, -1, 0), (len(v), 1)), (1, 1, 1, .45))
    f = yb - d; prof = np.array([(-w / 2, yb), (-w / 2, f + ch), (-w / 2 + ch, f), (w / 2 - ch, f), (w / 2, f + ch), (w / 2, yb)]); seg = np.diff(prof, axis=0); ln = np.hypot(*seg.T); nn = np.c_[seg[:, 1], -seg[:, 0]] / ln[:, None]; per = np.r_[0, np.cumsum(ln)]
    P, T, N, C = [], [], [], []
    for i in range(n):
        cx = x0 + (i + .5) * p; zs = intervals(z0, z1, [(h[2], h[3]) for h in holes if h[0] - w / 2 < cx < h[1] + w / 2]); u0, v = r.random() * 1.2, r.random() * 1.2 + v0; k = 1 - tone * r.random()
        for a, b in zs:
            for j in range(5):
                (xa, ya), (xb, yb_) = prof[j], prof[j + 1]; P += [(cx + xa, ya, a), (cx + xb, yb_, a), (cx + xb, yb_, b), (cx + xa, ya, b)]; T += [(u0 + per[j], a + v), (u0 + per[j + 1], a + v), (u0 + per[j + 1], b + v), (u0 + per[j], b + v)]
                N += [(nn[j, 0], nn[j, 1], 0)] * 4; ao = (.42, 1, 1, .42) if j == 0 else (1, .42, .42, 1) if j == 4 else (1, 1, 1, 1); C += [(k, k, k, q) for q in ao]
            if a > .3: P += [(cx - w / 2, yb, a), (cx + w / 2, yb, a), (cx + w / 2, f, a), (cx - w / 2, f, a)]; T += [(0, 0), (w, 0), (w, d), (0, d)]; N += [(0, 0, -1)] * 4; C += [(k, k, k, .8)] * 4
    m = len(P) // 4; q = np.arange(m)[:, None] * 4; I = np.concatenate([q + [0, 1, 2], q + [0, 2, 3]], 1).reshape(-1, 3)
    if m: l.tris(mat, P, T, I, N, np.array(C))


def cladding(l, x0, x1, z0, z1, courses, mat="stone_beige", seed=1, holes=(), y=0.0, t=.03, joint=.008, ch=.003, widths=(.32, .45, .6, .9, 1.2, 1.5), keep=(), back="bld_joint_dark", tone=.05, tile=2.4, sides=False):
    """large stone slabs in uneven widths with open dark joints. courses = heights of the bed joints, keep = x positions that must be butt joints, holes = [(x0, x1, z0, z1)]"""
    r = random.Random(seed); zs = [z0] + [c for c in courses if z0 + .15 < c < z1 - .15] + [z1]; H = [sbox(a - 0, c, b + 0, d) for a, b, c, d in holes]; hu = unary_union(H) if H else None
    for q in polys2(sbox(x0, z0, x1, z1).difference(hu.buffer(-.002, join_style=2)) if hu is not None else sbox(x0, z0, x1, z1)):
        v, tr = triangulate(list(q.exterior.coords)[:-1], [list(h.coords)[:-1] for h in q.interiors]); l.tris(back, np.c_[v[:, 0], np.full(len(v), y - t + .010), v[:, 1]], v, tr, np.tile((0, -1, 0), (len(v), 1)), (1, 1, 1, .5))
    prev = []
    for a, b in zip(zs[:-1], zs[1:]):
        must = sorted({round(k, 4) for k in keep if x0 + .02 < k < x1 - .02} if any(h[2] < b - .01 and h[3] > a + .01 for h in holes) or not holes else set()); xs = [x0]
        for m in must + [x1]:
            while m - xs[-1] > max(widths) * .72:
                w = r.choice(widths) * r.uniform(.96, 1.04)
                if m - xs[-1] - w < min(widths) * .8: w = (m - xs[-1]) * r.choice((.42, .5, .61)) if m - xs[-1] > .8 else m - xs[-1]
                if any(abs(xs[-1] + w - p) < .06 for p in prev) and r.random() < .6: w += .13
                if m - xs[-1] - w < .12: break
                xs.append(xs[-1] + w)
            xs.append(m)
        prev = xs
        for p, q in zip(xs[:-1], xs[1:]):
            g = sbox(p + (joint / 2 if p > x0 + 1e-6 else 0), a + (joint / 2 if a > z0 + 1e-6 else 0), q - (joint / 2 if q < x1 - 1e-6 else 0), b - (joint / 2 if b < z1 - 1e-6 else 0))
            if hu is not None: g = g.difference(hu)
            for s in polys2(g):
                if s.area < 4e-4 or min(s.bounds[2] - s.bounds[0], s.bounds[3] - s.bounds[1]) < .012: continue
                k = 1 - tone * r.random(); plate(l, mat, s, y, t, ch, (r.random() * tile, r.random() * tile), (k, k * r.uniform(.985, 1), k * r.uniform(.96, 1), 1), sides)


def polys2(g):
    if g.is_empty: return []
    return [g] if g.geom_type == "Polygon" else [p for q in getattr(g, "geoms", []) for p in polys2(q)]


def panels(l, x0, x1, z0, z1, mat, nx=None, w=1.2, rows=(), y=0.0, t=.018, joint=.004, ch=.0015, holes=(), seed=1, tile=1.2, tone=.04, back="bld_joint_dark", turn=False):
    """even veneer / metal / mirror panels with shadow joints"""
    n = nx or max(1, round((x1 - x0) / w)); zs = [z0] + [c for c in rows if z0 < c < z1] + [z1]; r = random.Random(seed); hu = unary_union([sbox(a, c, b, d) for a, b, c, d in holes]) if holes else None
    g = sbox(x0, z0, x1, z1)
    for q in polys2(g.difference(hu.buffer(-.002, join_style=2)) if hu is not None else g): v, tr = triangulate(list(q.exterior.coords)[:-1], [list(h.coords)[:-1] for h in q.interiors]); l.tris(back, np.c_[v[:, 0], np.full(len(v), y - t + .008), v[:, 1]], v, tr, np.tile((0, -1, 0), (len(v), 1)), (1, 1, 1, .5))
    for i in range(n):
        a, b = x0 + (x1 - x0) * i / n, x0 + (x1 - x0) * (i + 1) / n
        for c, d in zip(zs[:-1], zs[1:]):
            g = sbox(a + joint / 2 * (i > 0), c + joint / 2 * (c > z0), b - joint / 2 * (i < n - 1), d - joint / 2 * (d < z1)); g = g.difference(hu) if hu is not None else g
            for s in polys2(g): k = 1 - tone * r.random(); plate(l, mat, s, y, t, ch, (r.random() * tile, r.random() * tile), (k, k, k, 1), True, turn)


def frame(l, x0, x1, z0, z1, y0, y1, mat, w=.05, ch=.003, sill=False):
    """portal lining: two jambs and a head (and a sill) around the opening x0..x1, z0..z1, from y0 (room side) to y1"""
    block(l, mat, x0 - w, x0, y0, y1, z0, z1 + w, ch, "z", skip="b"); block(l, mat, x1, x1 + w, y0, y1, z0, z1 + w, ch, "z", skip="b"); block(l, mat, x0, x1, y0, y1, z1, z1 + w, ch, "x", skip="blr")
    if sill: block(l, mat, x0, x1, y0, y1, z0 - w, z0, ch, "x", skip="blr")


def skirting(l, x0, x1, mat="skirting", h=.08, t=.012, y=0.0, z=0.0):
    if x1 - x0 < .01: return
    f = y - t; c = .004; uv = lambda a, b: [(a, x0), (a, x1), (b, x1), (b, x0)]
    l.quad(mat, (x0, f, z), (x1, f, z), (x1, f, z + h - c), (x0, f, z + h - c), uv(0, h)); l.quad(mat, (x0, f, z + h - c), (x1, f, z + h - c), (x1, f + c, z + h), (x0, f + c, z + h), uv(h, h + c)); l.quad(mat, (x0, f + c, z + h), (x1, f + c, z + h), (x1, y, z + h), (x0, y, z + h), uv(h, h + t))
    for x, s in ((x0, 1), (x1, -1)): l.quad(mat, *([(x, y, z), (x, f, z), (x, f, z + h), (x, y, z + h)][::s]))


# ------------------------------------------------------------------ ceilings (world frame)
def down(part, mat, poly, z, rot=0.0, org=(0, 0), color=None, up=False):
    """horizontal surface(s) that face down; rot (degrees) turns the texture"""
    for p in polys2(poly):
        if p.area > 1e-4: part.flat(mat, list(p.exterior.coords)[:-1], [list(h.coords)[:-1] for h in p.interiors], z, up, math.radians(rot), org, color)


def drop(part, mat, poly, z0, z1, ch=.012, bottom=None, u0=0.0, rot=None):
    """body that hangs below z1 with a chamfered lower edge (beams, bulkheads, canopies)"""
    for p in polys2(poly):
        p = orient(p, 1.0); o = list(p.exterior.coords)[:-1]; q = p.buffer(-ch, join_style=2, mitre_limit=4) if ch else p; part.sides(mat, o, z0 + ch, z1, u0=u0)
        for h in p.interiors: part.sides(mat, list(h.coords)[:-1], z0, z1)
        r = list(orient(q, 1.0).exterior.coords)[:-1] if q.geom_type == "Polygon" and not q.is_empty else []
        if ch and len(r) == len(o):
            k = int(np.argmin([math.dist(a, o[0]) for a in r])); r = r[k:] + r[:k]
            for i in range(len(o)): j = (i + 1) % len(o); part.quad(mat, (*r[i], z0), (*r[j], z0), (*o[j], z0 + ch), (*o[i], z0 + ch))
        else: r = o; part.sides(mat, o, z0, z0 + ch) if ch else None
        a = 0.0 if rot is None else math.radians(rot); part.flat(bottom or mat, r, [list(h.coords)[:-1] for h in p.interiors], z0, False, a)


def lines(poly, rot, pitch, first=None):
    """parallel lines across a polygon: [(offset, polygon-local origin, unit u, unit n)]; rot = direction of the lines"""
    u = np.array([math.cos(math.radians(rot)), math.sin(math.radians(rot))]); n = np.array([-u[1], u[0]]); c = np.array(poly.exterior.coords) if poly.geom_type == "Polygon" else np.concatenate([np.array(p.exterior.coords) for p in polys2(poly)])
    lo, hi = (c @ n).min(), (c @ n).max(); s0, s1 = (c @ u).min() - 1, (c @ u).max() + 1; q = first if first is not None else (lo + hi) / 2; q -= math.floor((q - lo) / pitch) * pitch; out = []
    while q < hi - 1e-6: out.append(q); q += pitch
    return out, u, n, s0, s1


def band(u, n, s0, s1, a, b): return Polygon([tuple(u * s + n * t) for s, t in ((s0, a), (s1, a), (s1, b), (s0, b))])


def planks(part, poly, z, rot=0.0, w=.14, mat="wood_ash", gap=.005, t=.012, seed=1, L=(1.8, 3.6), tone=.12, back="bld_joint_dark", bz=.012):
    """timber ceiling: boards along rot with open grooves in front of a dark plane"""
    r = random.Random(seed); poly = poly.buffer(-.001); down(part, back, poly, z + bz); ls, u, n, s0, s1 = lines(poly, rot, w); a = math.radians(rot)
    for q in ls:
        s = s0 - r.random() * 2
        while s < s1:
            e = s + r.uniform(*L); g = poly.intersection(band(u, n, s, e - .002, q + gap / 2, q + w - gap / 2)); k = 1 - tone * r.random(); o = np.array([r.random() * 3, r.random() * 3]); s = e
            for p in polys2(g):
                if p.area < 2e-3: continue
                p = orient(p, 1.0); c = list(p.exterior.coords)[:-1]; d = np.array([-math.sin(a), math.cos(a)]); part.flat(mat, c, [list(h.coords)[:-1] for h in p.interiors], z, False, a - math.pi / 2, tuple(o), (k, k, k * r.uniform(.94, 1), 1))
                m = len(c); V = [np.array(v) for v in c]                                                                      # long edges only
                for i in range(m):
                    x, y = V[i], V[(i + 1) % m]
                    if abs(float(nrm(y - x) @ n)) < .1 and np.hypot(*(y - x)) > .05: part.quad(mat, (*y, z + bz), (*x, z + bz), (*x, z), (*y, z), [(0, 0), (0, 1), (.012, 1), (.012, 0)], color=(k * .6, k * .6, k * .6, .5))


def baffles(part, poly, z0, z1, rot=0.0, pitch=.2, w=.045, mat="wood_walnut", seed=1, tone=.12):
    """open ceiling of upright battens"""
    r = random.Random(seed); ls, u, n, s0, s1 = lines(poly, rot, pitch); a = math.atan2(u[1], u[0])
    for q in ls:
        for p in polys2(poly.intersection(band(u, n, s0, s1, q - w / 2, q + w / 2))):
            c = np.array(p.exterior.coords); s = c @ u
            if s.max() - s.min() < .1: continue
            k = 1 - tone * r.random(); l = Loc(part, tuple(u * s.min() + n * q), math.degrees(a)); block(l, mat, 0, s.max() - s.min(), -w / 2, w / 2, z0, z1, .003, "x", (r.random(), r.random() * 3), color=(k, k, k, 1))


# ------------------------------------------------------------------ turned goods, soft goods
def spin(l, mat, prof, seg=28, sharp=30.0, color=None):
    """solid of revolution around the local x axis; prof = [(x, r), ...] from left to right, outside above; edges above `sharp` degrees stay crisp"""
    pr = np.array(prof, float); d = np.diff(pr, axis=0); L = np.hypot(*d.T); nn = np.c_[-d[:, 1], d[:, 0]] / np.maximum(L, 1e-9)[:, None]; A = np.linspace(0, 2 * math.pi, seg + 1); ca, sa = np.cos(A), np.sin(A); P, N, T, I = [], [], [], []; v, w, cs, big = 0.0, seg + 1, math.cos(math.radians(sharp)), pr[:, 1].max()
    for i in range(len(d)):
        if L[i] < 1e-7: continue
        na = nrm(nn[i] + nn[i - 1]) if i and nn[i] @ nn[i - 1] > cs else nn[i]; nb = nrm(nn[i] + nn[i + 1]) if i < len(d) - 1 and nn[i] @ nn[i + 1] > cs else nn[i]; b = len(P)
        for (x, r), m, vv in ((pr[i], na, v), (pr[i + 1], nb, v + L[i])):
            for j in range(w): P.append((x, r * ca[j], r * sa[j])); N.append((m[0], m[1] * ca[j], m[1] * sa[j])); T.append((A[j] * big, vv))
        for j in range(seg):
            if pr[i + 1, 1] > 1e-6: I.append((b + j, b + w + j + 1, b + w + j))
            if pr[i, 1] > 1e-6: I.append((b + j, b + j + 1, b + w + j + 1))
        v += L[i]
    l.tris(mat, P, T, I, N, color)


def spiral_duct(l, L, R, top, wall=(False, False), mat="steel_galv", pitch=.137, seam=(.007, .002), seg=24, hang=2.3):
    """round duct along the local x axis from 0 to L: tube, flat lock seam as a helix (width, height; steep edge of the fold on one side, roof that runs out on the sheet on the other; left out on the upper side), couplings, clamps on two rods up to z = top;
    wall = ends that go into a wall behind a collar, the others are capped"""
    x0, x1 = -.02 * wall[0], L + .02 * wall[1]; e = .005; w, h = seam
    spin(l, mat, ([(x0, R)] if wall[0] else [(0, 0), (0, R - e), (e, R)]) + ([(x1, R)] if wall[1] else [(L - e, R), (L, R - e), (L, 0)]), seg, color=(.86, .86, .86, 1))
    n = int((L - .06) / pitch * seg); a = np.arange(n + 1) * 2 * math.pi / seg; x = .03 + pitch * a / (2 * math.pi); ca, sa = np.cos(a), np.sin(a); P, N = np.zeros((n + 1, 4, 3)), np.zeros((n + 1, 4, 3))
    for k, (dx, r, nx, nr) in enumerate(((-w / 2, R - .0005, -.96, .28), (-w / 2 + .0004, R + h, -.96, .28), (-w / 2 + .0004, R + h, -.10, .995), (w / 2, R + .0002, .45, .893))): P[:, k] = np.c_[x + dx, r * ca, r * sa]; N[:, k] = np.c_[np.full(n + 1, nx), nr * ca, nr * sa]
    low = np.where(np.sin((a[:-1] + a[1:]) / 2) < .8)[0]; q = low[:, None] * 4; I = np.concatenate([np.concatenate([q + [k, k + 5, k + 1], q + [k, k + 4, k + 5]]) for k in (0, 2)]); gap = np.where(np.diff(low) > 1)[0]; ends = np.concatenate([low[np.r_[0, gap + 1], None] * 4 + [0, 1, 3], low[np.r_[gap, -1], None] * 4 + 4 + [0, 3, 1]]); T = np.stack([np.repeat((a * R)[:, None], 4, 1), np.tile((0, h, h, h + w), (n + 1, 1))], -1)
    l.tris(mat, P.reshape(-1, 3), T.reshape(-1, 2), I, N.reshape(-1, 3), np.tile([(.5, .5, .5, .55), (.8, .8, .8, .85), (1, 1, 1, 1), (.72, .72, .72, .7)], (n + 1, 1))); l.tris(mat, P.reshape(-1, 3), T.reshape(-1, 2), ends, color=(.6, .6, .6, .7))
    m = max(1, round(L / 3.0))
    for i in range(1, m): c = L * i / m; spin(l, mat, [(c - .04, R + .0003), (c - .038, R + .0055), (c + .038, R + .0055), (c + .04, R + .0003)])
    for on_, p in ((wall[0], [(-.02, R + .045), (.022, R + .045), (.022, R)]), (wall[1], [(L - .022, R), (L - .022, R + .045), (L + .02, R + .045)])): on_ and spin(l, mat, p)
    m = max(2, round(L / hang)); r = R + .016
    for i in range(m):
        c = L * (i + .5) / m + .11; spin(l, "metal_black", [(c - .013, R + .0005), (c - .013, R + .0062), (c + .013, R + .0062), (c + .013, R + .0005)])
        for k in (-1, 1): block(l, "metal_black", c - .013, c + .013, *sorted((k * (R + .004), k * (R + .026))), -.004, .004, .001); l.tube([(c, k * r, -.012), (c, k * r, top)], .004, "metal_black", 6)


def lathe(l, mat, c, prof, seg=16, color=None, sharp=30.0, u=1.0):
    """solid of revolution around the vertical axis through c = (x, y, z); prof = [(r, z), ...] from bottom to top, outside; edges above `sharp` degrees stay crisp"""
    pr = np.array(prof, float); d = np.diff(pr, axis=0); L = np.hypot(*d.T); nn = np.c_[d[:, 1], -d[:, 0]] / np.maximum(L, 1e-9)[:, None]; A = np.linspace(0, 2 * math.pi, seg + 1); ca, sa = np.cos(A), np.sin(A); P, N, T, I = [], [], [], []; v = 0.0; cs = math.cos(math.radians(sharp))
    for i in range(len(d)):
        if L[i] < 1e-7: continue
        na = nrm(nn[i] + nn[i - 1]) if i and nn[i] @ nn[i - 1] > cs else nn[i]; nb = nrm(nn[i] + nn[i + 1]) if i < len(d) - 1 and nn[i] @ nn[i + 1] > cs else nn[i]; b = len(P)
        for (r, z), m, vv in ((pr[i], na, v), (pr[i + 1], nb, v + L[i])):
            for j in range(seg + 1): P.append((c[0] + r * ca[j], c[1] + r * sa[j], c[2] + z)); N.append((m[0] * ca[j], m[0] * sa[j], m[1])); T.append((A[j] * max(pr[:, 0].max(), 1e-3) * u, vv))
        w = seg + 1
        for j in range(seg):
            if pr[i, 0] > 1e-6: I.append((b + j, b + j + 1, b + w + j + 1))
            if pr[i + 1, 0] > 1e-6 or pr[i, 0] <= 1e-6: I.append((b + j, b + w + j + 1, b + w + j)) if pr[i + 1, 0] > 1e-6 else None
        v += L[i]
    l.tris(mat, P, T, I, N, color)


def curtain(l, x0, x1, z0, z1, y=-.12, mat="bld_curtain_linen", wave=.16, amp=.045, seg=6, seed=1):
    """gathered curtain, both sides visible"""
    r = random.Random(seed); n = max(2, round((x1 - x0) / wave)); m = n * seg; xs = np.linspace(x0, x1, m + 1); ph = np.cumsum([2 * math.pi / seg * r.uniform(.8, 1.2) for _ in range(m + 1)]); k = 1 + .25 * np.sin(np.linspace(0, 9, m + 1) + r.random() * 6); Y = lambda a: y + a * amp * k * np.sin(ph)
    top, bot = Y(.55), Y(1.15); L = np.r_[0, np.cumsum(np.hypot(np.diff(xs), np.diff(bot)))]; P = np.concatenate([np.c_[xs, bot, np.full(m + 1, z0)], np.c_[xs, top, np.full(m + 1, z1)]]); d = np.gradient(np.c_[xs, bot], axis=0); n2 = nrm(np.c_[d[:, 1], -d[:, 0]]); N = np.c_[n2, np.zeros(m + 1)]; N = np.concatenate([N, N])
    T = np.concatenate([np.c_[L, np.full(m + 1, z0)], np.c_[L, np.full(m + 1, z1)]]); i = np.arange(m)[:, None]; I = np.concatenate([i + [0, 1, m + 2], i + [0, m + 2, m + 1]]); l.tris(mat, P, T, I, N)


def ribbon(l, mat, pts, w, z, up=False):
    """flat strip of width w along a polyline at height z (light lines, floor inlays)"""
    P = np.array(pts, float)
    for a, b in zip(P[:-1], P[1:]):
        d = nrm(b - a); n = np.array([-d[1], d[0]]) * w / 2; q = [(*(a - n), z), (*(b - n), z), (*(b + n), z), (*(a + n), z)]; l.quad(mat, *(q if up else q[::-1]))
