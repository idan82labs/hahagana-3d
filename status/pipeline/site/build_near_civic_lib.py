"""Shared helpers for the buildings across Bar-Yehuda road (fire station, police, ambulance station, Target 5).

Everything is driven by data/site/objects.json (frame B) and ground_model.py.  Own measurements are stored relative to surveyed walls:
Face(a, b) = wall plane with the building on the left of a -> b; s metres from a (left to right seen from outside), d metres outwards,
z absolute in the height datum the survey had on 2026-12-24; Z() moves it when the survey is rebuilt with another plaza height.
"""
import json, math, random, sys
from pathlib import Path
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "pipeline/lib"), str(Path(__file__).resolve().parent)]
from meshkit import Kit, ccw, signed_area, triangulate, _norm                # noqa: E402
import ground_model as gm                                                    # noqa: E402

OBJ = json.loads((ROOT / "data/site/objects.json").read_text())
BLD = {b["id"]: b for b in OBJ["buildings"]}
ITEM = {f["id"]: f for f in OBJ["fences"] + OBJ["walls"]}
DZ = next(p for p in BLD["police"]["parts"] if p["id"] == "main")["z1"] - 11.8
K = Kit(); INST = []; STAMP = {}                                             # STAMP: asset id -> function(part, matrix) for previews


def Z(v): return v + DZ
def parts(bid): return {p["id"]: p for p in BLD[bid]["parts"]}
def feats(bid, kind): return [f for f in BLD[bid]["features"] if f["kind"] == kind]
def rng(*k): return random.Random("|".join(map(str, k)))
def lerp(a, b, t): return a + (b - a) * t
def clamp(v, a=0.0, b=1.0): return a if v < a else b if v > b else v
def wob(s, k=0.0): return .5 + .5 * math.sin(s * 1.7 + k) * math.sin(s * .63 + 1.3 * k + .7) + .12 * math.sin(s * 5.1 + 2 * k)   # smooth 1-D noise, about 0..1
def feet(x, y, below=.3): return min(gm.ground_z(x, y), gm.top_z(x, y)) - below


def inst(asset, x, y, z, rot=0.0, s=1.0, v=0, wd=None):
    it = {"id": asset, "p": [round(float(x), 3), round(float(y), 3)], "z": round(float(z), 3), "rot": round(float(rot) % 360, 1), "s": round(s, 3)}
    if v: it["v"] = v
    if wd: it["wd"] = [round(float(q), 3) for q in wd]
    INST.append(it)


# ---------------------------------------------------------------- wall frame
class Face:
    def __init__(s, a, b, u0=0.0):
        s.a, s.b = np.asarray(a[:2], float), np.asarray(b[:2], float); d = s.b - s.a; s.L = float(np.hypot(*d)); s.u = d / s.L; s.n = np.array([s.u[1], -s.u[0]]); s.u0 = u0
        s.rot = math.degrees(math.atan2(s.n[1], s.n[0])) - 90                # rot of an object whose front (+y) looks outwards

    def P(s, q, z, d=0.0): return (s.a[0] + s.u[0] * q + s.n[0] * d, s.a[1] + s.u[1] * q + s.n[1] * d, z)
    def xy(s, q, d=0.0): return s.P(q, 0, d)[:2]
    def rev(s): return Face(s.b, s.a)


def feat_face(f): return Face(f["a"], f["b"])


class Loc:
    """plan frame of a wall: u along a -> b, v to the left (into the building)"""
    def __init__(s, a, b): s.f = Face(a, b); s.rot = math.degrees(math.atan2(s.f.u[1], s.f.u[0]))
    def __call__(s, u, v, z=None): p = s.f.xy(u, -v); return p if z is None else (*p, z)
    def inv(s, p): d = np.asarray(p[:2], float) - s.f.a; return float(d @ s.f.u), float(-(d @ s.f.n))


# ---------------------------------------------------------------- fast quad batches
class Batch:
    """many flat quads of one material: corners CCW from the front, colours per corner"""
    def __init__(s, part, mat): s.part, s.mat, s.q, s.uv, s.c = part, mat, [], [], []
    def add(s, P, uv, c): s.q.append(P); s.uv.append(uv); s.c.append(c)

    def flush(s):
        if not s.q: return
        q = np.asarray(s.q, float); n = _norm(np.cross(q[:, 1] - q[:, 0], q[:, 2] - q[:, 0])); m = len(q); i = np.arange(m)[:, None, None] * 4 + np.array([[0, 1, 2], [0, 2, 3]])
        s.part.tris(s.mat, q.reshape(-1, 3), np.asarray(s.uv, float).reshape(-1, 2), i.reshape(-1, 3), np.repeat(n, 4, 0), np.clip(np.asarray(s.c, float).reshape(-1, 4), 0, 1)); s.q, s.uv, s.c = [], [], []


def dirt(s, z, zg, zt, k=0.0, base=.80, head=.90):
    """(tint, ao) of a wall at height z: splash zone above the ground, streaks below the coping"""
    g = clamp((z - zg) / 1.1); g = g * g * (3 - 2 * g); h = clamp((zt - z) / .9); w = wob(s, k)
    return (1 - (1 - base) * (1 - g) * (.55 + .45 * w)) * (1 - (1 - head) * (1 - h) * (.35 + .65 * wob(s * 2.3, k + 3))), .52 + .48 * clamp((z - zg) / .9)


def _cuts(lo, hi, ops, extra, i, j, eps=.004):
    v = {lo, hi, *[q for o in ops for q in (o[i], o[j]) if lo + eps < q < hi - eps], *[q for q in extra if lo + .05 < q < hi - .05]}; v = sorted(v); r = [v[0]]
    for q in v[1:]:
        if q - r[-1] > eps: r.append(q)
    r[-1] = hi; return r


def plain(p, mat, f, s0, s1, z0, z1, ops=(), d=0.0, zg=None, zt=None, k=0.0, base=.80, head=.90, tint=(1, 1, 1), ds=3.2, clean=False):
    """rendered wall with openings (s0, s1, z0, z1): full grid, so there are no T-junctions; dirt and AO in the vertex colour"""
    zg = z0 if zg is None else zg; zt = z1 if zt is None else zt; ops = [o for o in ops if o[1] > s0 and o[0] < s1 and o[3] > z0 and o[2] < z1]
    n = max(1, round((s1 - s0) / ds)); S = _cuts(s0, s1, ops, [lerp(s0, s1, i / n) for i in range(1, n)], 0, 1); Q = _cuts(z0, z1, ops, [zg + .28, zg + 1.05, zt - .8, zt - .25], 2, 3); B = Batch(p, mat)
    def col(s, z):
        t, a = (1, 1) if clean else dirt(s, z, zg, zt, k, base, head)
        return (t * tint[0], t * tint[1] * (.985 + .015 * t), t * tint[2] * (.94 + .06 * t), a)
    for a, b in zip(S, S[1:]):
        for c, e in zip(Q, Q[1:]):
            m, w = (a + b) / 2, (c + e) / 2
            if any(o[0] < m < o[1] and o[2] < w < o[3] for o in ops): continue
            B.add([f.P(a, c, d), f.P(b, c, d), f.P(b, e, d), f.P(a, e, d)], [(f.u0 + a, c), (f.u0 + b, c), (f.u0 + b, e), (f.u0 + a, e)], [col(a, c), col(b, c), col(b, e), col(a, e)])
    B.flush()


def stones(p, f, s0, s1, z0, z1, ops=(), mat="civ_stone", ch=.28, ln=.52, d=0.0, zg=None, zt=None, key="", var=.055, joint=.84, base=.80, head=.88, tint=(1, 1, 1), top=None):
    """coursed ashlar: one quad per stone, own tone, darker lower edge = joint; a plain wall 12 mm behind closes hairline gaps.
    top(s) = upper edge for walls with a curved top"""
    zg = z0 if zg is None else zg; zt = z1 if zt is None else zt; R = rng(key, round(s0, 2), round(z0, 2), f.L); ops = [o for o in ops if o[1] > s0 and o[0] < s1 and o[3] > z0 and o[2] < z1]
    n = max(1, round((z1 - z0) / ch)); h = (z1 - z0) / n; B = Batch(p, mat); k0 = R.random() * 9
    for i in range(n):
        lo, hi = z0 + i * h, z0 + (i + 1) * h; X = [s0 - R.random() * ln * .9]
        while X[-1] < s1: X.append(X[-1] + ln * R.choice((.62, .8, 1, 1, 1.15, 1.4)))
        C = _cuts(lo, hi, ops, (), 2, 3, .012)
        for a, b in zip(X, X[1:]):
            a, b = max(a, s0), min(b, s1)
            if b - a < .01: continue
            t = 1 - abs(R.gauss(0, var)) - (.10 if R.random() < .05 else 0); w = R.uniform(-1, 1); rgb = (t * tint[0] * (1 + .008 * w), t * tint[1], t * tint[2] * (1 - .035 * w - .01))
            for c, e in zip(C, C[1:]):
                m = (c + e) / 2; iv = [(a, b)]
                for o in ops:
                    if o[2] < m < o[3]: iv = [q for x, y in iv for q in ((x, min(y, o[0])), (max(x, o[1]), y)) if q[1] - q[0] > .008]
                for x, y in iv:
                    ex, ey = e, e
                    if top:
                        tx, ty = top(x), top(y)
                        if max(tx, ty) <= c + .004: continue
                        ex, ey = min(e, max(tx, c)), min(e, max(ty, c))
                    def col(s, z):
                        g, ao = dirt(s, z, zg, top(s) if top else zt, k0, base, head); g *= joint + (1 - joint) * clamp((z - lo) / h) ** .7; return (rgb[0] * g, rgb[1] * g, rgb[2] * g * (.95 + .05 * g), ao)
                    B.add([f.P(x, c, d), f.P(y, c, d), f.P(y, ey, d), f.P(x, ex, d)], [(f.u0 + x, c), (f.u0 + y, c), (f.u0 + y, ey), (f.u0 + x, ex)], [col(x, c), col(y, c), col(y, ey), col(x, ex)])
    B.flush()
    if not top: plain(p, mat, f, s0, s1, z0, z1, ops, d - .012, clean=True, tint=(.72, .69, .62), ds=99)


# ---------------------------------------------------------------- boxes, sweeps, roofs
def fbox(p, mat, f, s0, s1, z0, z1, d0, d1, faces="FLRTB", col=None, uv=None):
    """box in a wall frame: d0 back .. d1 front; F front, K back, L left (s0), R right, T top, B bottom"""
    P = f.P; c = col
    if "F" in faces: p.quad(mat, P(s0, z0, d1), P(s1, z0, d1), P(s1, z1, d1), P(s0, z1, d1), uv or [(s0, z0), (s1, z0), (s1, z1), (s0, z1)], color=c)
    if "K" in faces: p.quad(mat, P(s1, z0, d0), P(s0, z0, d0), P(s0, z1, d0), P(s1, z1, d0), [(-s1, z0), (-s0, z0), (-s0, z1), (-s1, z1)], color=c)
    if "L" in faces: p.quad(mat, P(s0, z0, d0), P(s0, z0, d1), P(s0, z1, d1), P(s0, z1, d0), [(d0, z0), (d1, z0), (d1, z1), (d0, z1)], color=c)
    if "R" in faces: p.quad(mat, P(s1, z0, d1), P(s1, z0, d0), P(s1, z1, d0), P(s1, z1, d1), [(-d1, z0), (-d0, z0), (-d0, z1), (-d1, z1)], color=c)
    if "T" in faces: p.quad(mat, P(s0, z1, d1), P(s1, z1, d1), P(s1, z1, d0), P(s0, z1, d0), [(s0, -d1), (s1, -d1), (s1, -d0), (s0, -d0)], color=c)
    if "B" in faces: p.quad(mat, P(s0, z0, d0), P(s1, z0, d0), P(s1, z0, d1), P(s0, z0, d1), [(s0, d0), (s1, d0), (s1, d1), (s0, d1)], color=c)


def miters(path, closed):
    q = [np.asarray(v[:2], float) for v in path]; n = len(q); out = []
    nr = lambda i, j: (lambda d: np.array([d[1], -d[0]]) / max(np.hypot(*d), 1e-9))(q[j] - q[i])
    for i in range(n):
        n1 = nr((i - 1) % n, i) if closed or i > 0 else None; n2 = nr(i, (i + 1) % n) if closed or i < n - 1 else None
        n1 = n2 if n1 is None else n1; n2 = n1 if n2 is None else n2; out.append((n1 + n2) / max(.25, 1 + float(n1 @ n2)))
    return q, out


def offset(ring, d, closed=True):
    """ring moved outwards by d (CCW ring: outside = right); vertices stay in step"""
    q, m = miters(ring, closed); return [tuple(a + b * d) for a, b in zip(q, m)]


def sweep(p, mat, path, prof, closed=True, z=None, col=None, ends=True):
    """profile [(d outwards, height)] swept along a plan path with mitred corners; z = base height (number or per point).
    Walk the profile so that the solid lies on the right hand: outer bottom -> outer top -> inner top -> inner bottom.
    col: one rgba, a list per profile point or a function (i path, j profile) -> rgba"""
    q, m = miters(path, closed); n = len(q); zb = [0.0 if z is None else z] * n if np.ndim(z if z is not None else 0) == 0 else list(z); prof = [(float(a), float(b)) for a, b in prof]
    V = [[(*(q[i] + m[i] * d), zb[i] + h) for d, h in prof] for i in range(n)]; vl = np.r_[0, np.cumsum([math.hypot(b[0] - a[0], b[1] - a[1]) for a, b in zip(prof, prof[1:])])]
    cf = (lambda i, j: (1, 1, 1, 1)) if col is None else col if callable(col) else (lambda i, j: col[j]) if np.ndim(col) == 2 else (lambda i, j: col); u = 0.0; B = Batch(p, mat)
    for i in range(n if closed else n - 1):
        k = (i + 1) % n; L = float(np.hypot(*(q[k] - q[i])))
        for j in range(len(prof) - 1): B.add([V[i][j], V[k][j], V[k][j + 1], V[i][j + 1]], [(u, vl[j]), (u + L, vl[j]), (u + L, vl[j + 1]), (u, vl[j + 1])], [cf(i, j), cf(k, j), cf(k, j + 1), cf(i, j + 1)])
        u += L
    B.flush()
    if ends and not closed and len(prof) > 2:
        _, t = triangulate(prof); s = signed_area(prof); pr = ccw(prof)
        for i, first in ((0, True), (n - 1, False)):
            W = [(*(q[i] + m[i] * d), zb[i] + h) for d, h in pr]; tt = t[:, ::-1] if first else t; dr = _norm(q[1] - q[0]) * -1 if first else _norm(q[-1] - q[-2])
            nn = np.array([*dr, 0.0]); a, b, c = (np.array(W[x]) for x in tt[0]); tt = tt if np.cross(b - a, c - a) @ nn > 0 else tt[:, ::-1]
            p.tris(mat, W, [(d, h) for d, h in pr], tt, np.tile(nn, (len(W), 1)), cf(i, 0))


def coping(p, mat, ring, t, z, h=.05, over=.03, closed=True, col=(1, 1, 1, 1)):
    """flat coping on a wall: outer face on the ring, wall thickness t inwards, slight overhang both sides"""
    sweep(p, mat, ring, [(over - .012, z), (over, z), (over, z + h), (-t - over, z + h), (-t - over, z), (-t - over + .012, z)], closed, col=col)


def roof(p, mat, ring, z, cell=1.6, key="r", stain=.12, edge=.7, ao0=.55, holes=(), uv_org=(0, 0), tint=(1, 1, 1), slope=None):
    """roof surface with worn patches and darker edges in the vertex colour (grid clipped by the outline)"""
    from shapely.geometry import Polygon, box
    from shapely import distance, points
    P = Polygon(ring, [h for h in holes]); a = np.asarray(ring[0][:2], float); b = np.asarray(ring[1][:2], float); u = (b - a) / np.hypot(*(b - a)); w = np.array([-u[1], u[0]]); T = lambda x, y: (a[0] + u[0] * x + w[0] * y, a[1] + u[1] * x + w[1] * y)
    L = lambda q: ((q[0] - a[0]) * u[0] + (q[1] - a[1]) * u[1], (q[0] - a[0]) * w[0] + (q[1] - a[1]) * w[1]); O = Polygon([L(q) for q in ring], [[L(q) for q in h] for h in holes]).buffer(0); x0, y0, x1, y1 = O.bounds; R = rng(key); ph = [R.uniform(0, 9) for _ in range(6)]
    def col(x, y, d):
        n = .5 + .25 * math.sin(x * .9 + ph[0] + 1.7 * math.sin(y * .5 + ph[1])) + .25 * math.sin(y * 1.3 + ph[2] + 1.3 * math.sin(x * .7 + ph[3])); e = clamp(d / edge); t = 1 - stain * (1 - n) ** 2 - .16 * (1 - e) * (.4 + .6 * n); return (t * tint[0], t * tint[1] * (.96 + .04 * t), t * tint[2] * (.88 + .12 * t), ao0 + (1 - ao0) * e)
    nx, ny = max(1, round((x1 - x0) / cell)), max(1, round((y1 - y0) / cell)); V, UV, C, I = [], [], [], []; ext = O.boundary
    for i in range(nx):
        for j in range(ny):
            c = O.intersection(box(lerp(x0, x1, i / nx), lerp(y0, y1, j / ny), lerp(x0, x1, (i + 1) / nx), lerp(y0, y1, (j + 1) / ny)))
            for g in getattr(c, "geoms", [c]):
                if g.geom_type != "Polygon" or g.area < 1e-4: continue
                v, t = triangulate(list(g.exterior.coords)[:-1], [list(h.coords)[:-1] for h in g.interiors]); dd = distance(points(v), ext); k = len(V)
                for (x, y), q in zip(v, dd): V.append((*T(x, y), z if slope is None else slope(x, y))); UV.append((x, y)); C.append(col(x, y, float(q)))
                I += (t + k).tolist()
    V, I = np.array(V), np.array(I); nn = np.zeros((len(V), 3)); fn = np.cross(V[I[:, 1]] - V[I[:, 0]], V[I[:, 2]] - V[I[:, 0]])
    for c in range(3): np.add.at(nn, I[:, c], fn)
    p.tris(mat, V, UV, I, _norm(nn), np.clip(C, 0, 1))


def tube(p, path, r, mat, seg=6, **k): p.tube(path, r, mat, seg, **k)


# ---------------------------------------------------------------- windows
PX = {}                                                                       # building -> proxy part
def proxy(bid): return K.part(f"site/{bid}/rt", rt="proxy")
def pquad(bid, f, s0, s1, z0, z1, lit=False, d=.028, mat=None): proxy(bid).quad(mat or ("window_lit" if lit else "window_dark"), f.P(s0, z0, d), f.P(s1, z0, d), f.P(s1, z1, d), f.P(s0, z1, d))
def pbox(bid, ring, z0, z1, wall, top): q = proxy(bid); q.sides(wall, ccw(ring), z0, z1); q.flat(top, ccw(ring), z=z1)


def tilted(p, mat, f, s0, s1, z0, z1, d, R, amp=.006, col=(1, 1, 1, 1)):
    """glass pane as one quad that leans a few minutes of arc, so that every pane mirrors something else"""
    a, b = R.uniform(-amp, amp), R.uniform(-amp, amp); w, h = (s1 - s0) / 2, (z1 - z0) / 2; q = lambda s, z, x, y: f.P(s, z, d + a * x * w + b * y * h)
    p.quad(mat, q(s0, z0, -1, -1), q(s1, z0, 1, -1), q(s1, z1, 1, 1), q(s0, z1, -1, 1), [(0, 0), (s1 - s0, 0), (s1 - s0, z1 - z0), (0, z1 - z0)], color=col)


def reveal(p, mat, f, s0, s1, z0, z1, d0, d1, c0=.86, c1=.62, sill=True, sides="LR"):
    """faces of an opening; a side that is left out belongs to a window that goes round the corner"""
    A, B = (c0, c0, c0 * .97, .85), (c1, c1, c1 * .97, .5); P = f.P; C = [A, B, B, A]; D = [B, A, A, B]
    if "L" in sides: p.quad(mat, P(s0, z0, d0), P(s0, z0, d1), P(s0, z1, d1), P(s0, z1, d0), color=C)
    if "R" in sides: p.quad(mat, P(s1, z0, d1), P(s1, z0, d0), P(s1, z1, d0), P(s1, z1, d1), color=D)
    p.quad(mat, P(s0, z1, d0), P(s0, z1, d1), P(s1, z1, d1), P(s1, z1, d0), color=C)
    if sill: p.quad(mat, P(s0, z0, d1), P(s0, z0, d0), P(s1, z0, d0), P(s1, z0, d1), color=D)


GLASS = ("window_dark", "civ_glass_a", "civ_glass_b"); LIT = ("civ_lit_warm", "civ_lit_white", "civ_lit_dim")


def window(p, bid, f, s0, s1, z0, z1, R, d=0.0, depth=.12, frame="alu_dark", fw=.055, fd=.05, cols=2, rows=1, sill="civ_stone", wall="civ_stone", lit=.15, blind=.3, grille=None, glass=None, split=None, px=True):
    """window in a wall opening: reveals, frame, mullions, sill, panes that mirror differently, some blinds, optional grille ('v' upright bars, 'h' slats)"""
    reveal(p, wall, f, s0, s1, z0, z1, d, d - depth, sill=not sill); g = d - depth + .012; F = d - depth + fd; on = R.random() < lit
    if sill: fbox(p, sill, f, s0 - .03, s1 + .03, z0 - .035, z0 + .012, d - depth, d + .045, "FTLRB", (.93, .93, .92, .9))
    X = [s0 + fw + (s1 - s0 - 2 * fw) * i / cols for i in range(cols + 1)]; Y = [z0 + fw + (z1 - z0 - 2 * fw) * j / rows for j in range(rows + 1)] if not split else [z0 + fw, *[z0 + (z1 - z0) * q for q in split], z1 - fw]
    bl = R.uniform(.25, .95) if R.random() < blind else 0
    for a, b in zip(X, X[1:]):
        for c, e in zip(Y, Y[1:]): tilted(p, (LIT[int(R.random() * 2.2) % 3] if on else glass or R.choice(GLASS)), f, a, b, c, e, g, R, col=(1, 1, 1, .8))
    if bl: fbox(p, "civ_blind", f, X[0], X[-1], lerp(Y[-1], Y[0], bl), Y[-1], g, g + .006, "F", (.62, .62, .6, .6))
    fc = (.95, .95, .95, .8)
    for a, b, c, e in ((s0, s1, z0, z0 + fw), (s0, s1, z1 - fw, z1), (s0, s0 + fw, z0 + fw, z1 - fw), (s1 - fw, s1, z0 + fw, z1 - fw)): fbox(p, frame, f, a, b, c, e, g, F, "F" + ("T" if c == z0 and b - a > fw * 2 else "B" if e == z1 and b - a > fw * 2 else "R" if a == s0 else "L"), fc)
    for x in X[1:-1]: fbox(p, frame, f, x - fw * .5, x + fw * .5, z0 + fw, z1 - fw, g, F - .008, "FLR", fc)
    for y in Y[1:-1]: fbox(p, frame, f, s0 + fw, s1 - fw, y - fw * .45, y + fw * .45, g, F - .004, "FTB", fc)
    if grille == "v":
        n = max(2, round((s1 - s0) / .125))
        for i in range(1, n): x = lerp(s0, s1, i / n); fbox(p, "steel_painted_dark", f, x - .008, x + .008, z0 + .01, z1 - .01, d - .03, d - .014, "FL")
        for q in (.04, .36, .68, .96): y = lerp(z0, z1, q); fbox(p, "steel_painted_dark", f, s0, s1, y - .012, y + .012, d - .034, d - .01, "FT")
    elif grille == "h":
        n = max(3, round((z1 - z0) / .13))
        for i in range(1, n): y = lerp(z0, z1, i / n); fbox(p, "steel_painted_dark", f, s0, s1, y - .013, y + .013, d - .03, d - .012, "FT")
        for q in (.0, .5, 1): x = lerp(s0 + .02, s1 - .02, q); fbox(p, "steel_painted_dark", f, x - .017, x + .017, z0, z1, d - .034, d - .008, "FL")
    if px: pquad(bid, f, s0, s1, z0, z1, on, d + .028)


def louvre(p, f, s0, s1, z0, z1, mat="alu_dark", d=0.0, wall="civ_stone"):
    reveal(p, wall, f, s0, s1, z0, z1, d, d - .07); fbox(p, "steel_painted_dark", f, s0, s1, z0, z1, d - .1, d - .07, "F"); n = max(3, round((z1 - z0) / .085)); h = (z1 - z0) / n
    for i in range(n): y = z0 + i * h; p.quad(mat, f.P(s0, y + .01, d - .006), f.P(s1, y + .01, d - .006), f.P(s1, y + h, d - .055), f.P(s0, y + h, d - .055))


def door(p, bid, f, s0, s1, z0, z1, mat, d=0.0, depth=.1, frame="alu_silver", wall="civ_stone", leaves=1, glazed=False, R=None):
    reveal(p, wall, f, s0, s1, z0, z1, d, d - depth, sill=False); g = d - depth + .02
    for a, b, c, e in ((s0, s1, z1 - .05, z1), (s0, s0 + .05, z0, z1 - .05), (s1 - .05, s1, z0, z1 - .05)): fbox(p, frame, f, a, b, c, e, g - .02, g + .03, "FLRB", (.95, .95, .95, .8))
    w = (s1 - s0 - .1) / leaves
    for i in range(leaves):
        a = s0 + .05 + i * w
        if glazed: tilted(p, "civ_glass_a", f, a + .06, a + w - .06, z0 + .1, z1 - .11, g, R or rng(s0)); [fbox(p, frame, f, x, y, c, e, g, g + .02, "FLRTB") for x, y, c, e in ((a, a + .06, z0 + .02, z1 - .05), (a + w - .06, a + w, z0 + .02, z1 - .05), (a + .06, a + w - .06, z0 + .02, z0 + .1), (a + .06, a + w - .06, z1 - .11, z1 - .05))]
        else: fbox(p, mat, f, a + .004, a + w - .004, z0 + .015, z1 - .055, g - .02, g + .012, "FLRT", [(.8, .8, .8, .7), (.8, .8, .8, .7), (1, 1, 1, .85), (1, 1, 1, .85)])
        x = a + (.1 if i % 2 and leaves > 1 else w - .1); fbox(p, "alu_silver", f, x - .012, x + .012, z0 + .98, z0 + 1.12, g + .012, g + .055, "FLRTB")
    if glazed: pquad(bid, f, s0, s1, z0, z1)


# ---------------------------------------------------------------- lettering
_font = {}
def glyph_polys(text, height):
    """polygons (outer, holes) of a line of bold sans letters, x to the right, total width; Hebrew is laid out right to left"""
    from fontTools.ttLib import TTFont
    from fontTools.pens.recordingPen import DecomposingRecordingPen
    from shapely.geometry import Polygon
    f = _font.setdefault("f", TTFont("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf")); gs, cm, hm = f.getGlyphSet(), f.getBestCmap(), f["hmtx"]
    he = any("\u0590" <= c <= "\u05ff" for c in text); text = text[::-1] if he else text; k = height / (1120 if he else 1493); x = 0.0; out = []
    for ch in text:
        g = cm.get(ord(ch))
        if g is None: x += 700 * k; continue
        pen = DecomposingRecordingPen(gs); gs[g].draw(pen); C, cur, last = [], [], None
        for op, a in pen.value:
            if op == "moveTo": cur = [a[0]]; last = a[0]
            elif op == "lineTo": cur.append(a[0]); last = a[0]
            elif op == "qCurveTo":
                pts = list(a); on = []
                for i, q in enumerate(pts[:-1]): e = pts[-1] if i == len(pts) - 2 else ((q[0] + pts[i + 1][0]) / 2, (q[1] + pts[i + 1][1]) / 2); on.append((q, e))
                for q, e in on: cur += [tuple((1 - t) ** 2 * last[i] + 2 * t * (1 - t) * q[i] + t * t * e[i] for i in (0, 1)) for t in (.5, 1)]; last = e
            elif op == "closePath" and len(cur) > 2: C.append(cur)
        rings = [[(x + q[0] * k, q[1] * k) for q in c] for c in C]; rings = [ccw(r) for r in rings]; pol = [Polygon(r).buffer(0) for r in rings]; order = sorted(range(len(rings)), key=lambda i: -pol[i].area); used = set()
        for i in order:
            if i in used: continue
            hs = [j for j in order if j != i and j not in used and pol[i].contains(pol[j].representative_point()) and pol[j].area < pol[i].area]; used |= {i, *hs}; out.append((rings[i], [rings[j] for j in hs]))
        x += hm[g][0] * k
    return out, x


def letters(p, mat, f, s0, s1, z0, height, text, d=.06, thick=.03, align="c", col=(1, 1, 1, 1), backing=False):
    """flat cut letters on spacers in front of a wall; text squeezed to the field s0..s1"""
    G, w = glyph_polys(text, height); q = min(1.0, (s1 - s0) / w); x0 = {"c": (s0 + s1 - w * q) / 2, "l": s0, "r": s1 - w * q}[align]
    for o, hs in G:
        v, t = triangulate(o, hs); P = [f.P(x0 + x * q, z0 + y, d) for x, y in v]; p.tris(mat, P, v, t, np.tile((*f.n, 0.0), (len(P), 1)), col)
        for r in [ccw(o), *[ccw(h)[::-1] for h in hs]]:
            B = Batch(p, mat)
            for a, b in zip(r, r[1:] + r[:1]): B.add([f.P(x0 + a[0] * q, z0 + a[1], d), f.P(x0 + a[0] * q, z0 + a[1], d - thick), f.P(x0 + b[0] * q, z0 + b[1], d - thick), f.P(x0 + b[0] * q, z0 + b[1], d)], [(0, 0)] * 4, [col] * 4)
            B.flush()


def disc(p, mat, f, s, z, r, d=.05, seg=20, thick=.03, col=(1, 1, 1, 1), ring=0.0):
    a = [2 * math.pi * i / seg for i in range(seg)]; P = lambda q, e: [f.P(s + q * math.cos(t), z + q * math.sin(t), e) for t in a]; o = P(r, d)
    if ring: [p.quad(mat, o[i], o[(i + 1) % seg], P(ring, d)[(i + 1) % seg], P(ring, d)[i], color=col) for i in range(seg)]
    else: p.tris(mat, o, [(r * math.cos(t), r * math.sin(t)) for t in a], [[0, i, i + 1] for i in range(1, seg - 1)], np.tile((*f.n, 0.0), (seg, 1)), col)
    b = P(r, d - thick)
    for i in range(seg): j = (i + 1) % seg; p.quad(mat, b[i], b[j], o[j], o[i], color=col)


def tidy(kit):
    """last pass over every bucket: triangles without area go, equal vertices are shared, vertices without a normal take that of their triangles"""
    for part in kit.parts.values():
        for mat, b in part.b.items():
            if not b["i"]: continue
            p, n, uv, c, o, pn, i = (np.concatenate(b[k]) for k in ("p", "n", "uv", "c", "o", "pane", "i")); i = i.reshape(-1, 3); fn = np.cross(p[i[:, 1]] - p[i[:, 0]], p[i[:, 2]] - p[i[:, 0]]); keep = np.linalg.norm(fn, axis=1) > 2e-7; i, fn = i[keep], fn[keep]
            if not len(i): b.update(p=[], n=[], uv=[], c=[], o=[], pane=[], i=[], k=0); continue
            s = np.zeros_like(p)
            for k in range(3): np.add.at(s, i[:, k], fn)
            bad = np.linalg.norm(n, axis=1) < .5; n[bad] = s[bad]; still = np.linalg.norm(n, axis=1) < 1e-12
            if still.any():
                f = np.zeros_like(p)
                for k in range(3): f[i[:, k]] = fn
                n[still] = f[still]
            n = _norm(n); key = np.column_stack([np.round(p * 1e4), np.round(n * 500), np.round(uv * 2048), np.round(c * 255), o, np.round(pn * 1e4)]).astype(np.int64); _, first, inv = np.unique(key, axis=0, return_index=True, return_inverse=True); used = np.unique(inv.reshape(-1)[i]); m = np.full(len(first), -1); m[used] = np.arange(len(used)); f = first[used]
            b.update(p=[p[f]], n=[n[f]], uv=[uv[f]], c=[c[f]], o=[o[f]], pane=[pn[f]], i=[m[inv.reshape(-1)[i]]], k=len(f))


# ---------------------------------------------------------------- single things
def flag_pole(p, x, y, z, h, cloth=None, r=.035, size=(1.5, 1.0), wind=-35.0, key="", base=None, national=False):
    """tapered steel pole with ball, halyard and a hanging-flying cloth (folded sheet, both sides drawn)"""
    p.cyl((x, y), r, z - .35, z + h * .55, "alu_white", seg=8); p.cyl((x, y), r * .8, z + h * .55, z + h, "alu_white", seg=8, top="alu_white"); p.cyl((x, y), r * 1.5, z + h, z + h + .07, "alu_silver", seg=8, top="alu_silver", bottom="alu_silver", r1=r * .9)
    if base is None: p.box((x, y, z - .02), (.2, .2, .05), "steel_galv")
    if not cloth: return
    R = rng(key, x); w, H = size; n, m = 7, 3; a = math.radians(wind + R.uniform(-12, 12)); u = np.array([math.cos(a), math.sin(a)]); v = np.array([-u[1], u[0]]); ph = R.uniform(0, 6); top = z + h - .1; droop = R.uniform(.25, .5)
    def pt(i, j):
        t, q = i / n, j / m; amp = .16 * w * t ** .7; o = amp * math.sin(2 * math.pi * 1.35 * t + ph + q * .7); x1 = w * t * (1 - .10 * t) ; return np.array([x + u[0] * (x1 + r) + v[0] * o, y + u[1] * (x1 + r) + v[1] * o, top - H * q - droop * w * t ** 1.6 * (1 - .25 * q)])
    for side in (1, -1):
        P = np.array([pt(i, j) for i in range(n + 1) for j in range(m + 1)]); I = []; N = np.zeros_like(P)
        for i in range(n):
            for j in range(m): a_, b, c, d = i * (m + 1) + j, i * (m + 1) + j + 1, (i + 1) * (m + 1) + j + 1, (i + 1) * (m + 1) + j; I += [[a_, b, c], [a_, c, d]] if side > 0 else [[a_, c, b], [a_, d, c]]
        I = np.array(I); fn = np.cross(P[I[:, 1]] - P[I[:, 0]], P[I[:, 2]] - P[I[:, 0]])
        for c in range(3): np.add.at(N, I[:, c], fn)
        N = _norm(N); off = N * .004; UV = [(i / n * w, -j / m * H) for i in range(n + 1) for j in range(m + 1)]; shade = [(lambda q: (q, q, q, .95))(.86 + .14 * math.cos(2 * math.pi * 1.35 * i / n + ph)) for i in range(n + 1) for j in range(m + 1)]; p.tris(cloth, P + off, UV, I, N, np.array(shade))
        if national:                                                          # two stripes and the hexagram as thin sheets that follow the folds
            def at(tu, tv): i, j = min(n - 1, int(tu * n)), min(m - 1, int(tv * m)); a1, b1 = tu * n - i, tv * m - j; g = lambda s, t: P[s * (m + 1) + t]; return (g(i, j) * (1 - a1) + g(i + 1, j) * a1) * (1 - b1) + (g(i, j + 1) * (1 - a1) + g(i + 1, j + 1) * a1) * b1 + N[min(len(N) - 1, round(tu * n) * (m + 1) + round(tv * m))] * .012
            def strip(A, B, wd):                                              # a segment in flag units (metres) as a thin quad
                A, B = np.array(A), np.array(B); dd = B - A; L = np.hypot(*dd); e = np.array([-dd[1], dd[0]]) / L * wd / 2; c4 = [A - e, B - e, B + e, A + e]; Q = [at(clamp(q[0] / w, 0, .999), clamp(q[1] / H, 0, .999)) for q in c4]; nq = np.cross(Q[1] - Q[0], Q[2] - Q[0]); Q = Q if nq @ N[len(N) // 2] > 0 else Q[::-1]; p.quad("civ_flag_blue", *Q)
            for y0 in (.17, .83):
                for i in range(n): strip((w * i / n, H * y0), (w * (i + 1) / n, H * y0), H * .13)
            for s0 in (0, 1):
                T = [(w / 2 + .2 * H * math.sin(math.radians(120 * k + 180 * s0)), H / 2 - .2 * H * math.cos(math.radians(120 * k + 180 * s0))) for k in range(3)]
                for k in range(3): strip(T[k], T[(k + 1) % 3], H * .035)


def box_on(p, mat, x, y, z, size, rot=0, bevel=0, faces="xXyYZ", col=None):
    c0 = p.color
    if col: p.color = col
    p.box((x, y, z), size, mat, rot, bevel, faces); p.color = c0
