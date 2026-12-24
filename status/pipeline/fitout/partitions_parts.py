"""From the ground plan of a layout (partitions_plan.Fit) to surfaces: plaster walls with skirting, glazing with profiles, silicone joints and markings, connections to the facade.

Every body is closed except where it stands on the floor construction (feet end 6 mm below the finished floor, above the concrete). Walls and head profiles run through the ceiling and
end with a cap at ceiling + 0.17 like the walls of the shell, so nothing is coplanar with ceiling or floor. Whole wall faces stay single flat faces (lightmaps).
"""
import hashlib, math
import numpy as np
from partitions_plan import CEIL, TOP, box, cross, left, mitre, polys, rect, right, ring, rings, tri, unary_union, unit, LineString, MultiPolygon, Point, Polygon

Z0 = -.006                                            # foot of everything
CH = .005                                             # corner bead of plaster, shaded round
CE = .0015                                            # edge of the aluminium profiles
FOOT, HEAD = .040, .040                               # visible height of the floor and the ceiling profile
SK_H, SK_T = .08, .012                                # skirting, same as in the shell
SILL = .045                                           # height of the rail above a door
ALU = {"dark": "alu_dark", "white": "alu_white", "wood": "wood_oak"}
PANE_W, PANE_MAX = 1.12, 1.40                         # wanted and largest width of a pane
JOINT = .004                                          # silicone between two panes
GLASS, PLASTER, SILICONE, EDGE, GASKET = "glass_partition", "plaster_white", "silicone_joint", "fitout_edge_joint", "fac_gasket"
BARS = (1.05, 2.35)                                   # lower edges of the cross bars in a grid; the upper one continues the rail above the doors


def rnd(*k): return int.from_bytes(hashlib.blake2b(repr([round(q, 3) if isinstance(q, float) else q for q in k]).encode(), digest_size=4).digest(), "little") / 2 ** 32


def straight(r):
    """ring without vertices on straight lines; the solid is on the left"""
    r = [np.array(p, float) for p in r]; again = True
    while again and len(r) > 3:
        again = False
        for i in range(len(r)):
            a, b, c = r[i - 1], r[i], r[(i + 1) % len(r)]; u, v = b - a, c - b; lu, lv = np.hypot(*u), np.hypot(*v)
            if lu < 5e-4 or lv < 5e-4 or (abs(cross(u, v)) / (lu * lv) < 2e-3 and u @ v > 0 and abs(cross(b - a, c - a)) / max(1e-9, np.hypot(*(c - a))) < 6e-4): del r[i]; again = True; break
    return r


class Edge:
    """vertical face p -> q of the plaster outline, room on the right"""
    __slots__ = ("p", "q", "d", "n", "L", "holes", "shut", "c0", "c1", "t0", "t1", "o0", "o1", "paint", "bare")

    def at(s, x, off=0.0): return s.p + s.d * x + s.n * off
    def loc(s, q): v = np.asarray(q, float)[:2] - s.p; return float(v @ s.d), float(v @ s.n)


class Model:
    def __init__(s, fit, kit, index):
        s.F, s.S, s.k = fit, fit.S, kit; name = f"{fit.office}/{fit.key}"; s.M, s.G = kit.part(name), kit.part(name + "/glass"); s.M.office = s.G.office = index; s.index = index
        s.edges = []; s._edges(); s.style = lambda pane: (GLASS, "joint")

    # ------------------------------------------------------------------------------------------------ basics
    def plane(s, mat, p, d, g, off=0.0, u0=0.0, color=None, part=None):
        """flat face: polygon g in (s along d, z), seen from the right of d"""
        n = right(d)
        for q in polys(g):
            v, t = tri(q)
            if len(t): o = p + n * off; (part or s.M).tris(mat, np.c_[o[0] + d[0] * v[:, 0], o[1] + d[1] * v[:, 0], v[:, 1]], np.c_[u0 + v[:, 0], v[:, 1]], t, np.tile((*n, 0), (len(v), 1)), color)

    def flat(s, mat, g, z, up=True, color=None):
        for q in polys(g):
            v, t = tri(q)
            if len(t): s.M.tris(mat, np.c_[v, np.full(len(v), z)], v, t if up else t[:, ::-1], np.tile((0, 0, 1.0 if up else -1.0), (len(v), 1)), color)

    def solid(s, mat, g, z0, z1, ch=CE, top=None, bottom=False, turn=False, part=None):
        """upright body over an outline, its corners slightly rounded; turn = grain across"""
        M = part or s.M
        for q in polys(g):
            caps = []
            for r in rings(q):
                r = straight(r); m = len(r)
                if m < 3: continue
                D = [unit(r[(i + 1) % m] - r[i]) for i in range(m)]; L = [float(np.hypot(*(r[(i + 1) % m] - r[i]))) for i in range(m)]
                C = [ch if ch and math.atan2(cross(D[i - 1], D[i]), D[i - 1] @ D[i]) > .5 and min(L[i - 1], L[i]) > 2.5 * ch else 0.0 for i in range(m)]; cap = []; u = 0.0
                for i in range(m):
                    j = (i + 1) % m; a, b, n = r[i] + D[i] * C[i], r[j] - D[i] * C[j], right(D[i]); cap.append(a); w = float(np.hypot(*(b - a))); uv = [(u, z0), (u + w, z0), (u + w, z1), (u, z1)]
                    M.tris(mat, [(*a, z0), (*b, z0), (*b, z1), (*a, z1)], [(y, x) for x, y in uv] if turn else uv, [[0, 1, 2], [0, 2, 3]], [(*n, 0)] * 4); u += w
                    if C[j]:
                        c, n2 = r[j] + D[j] * C[j], right(D[j]); cap.append(b); w = float(np.hypot(*(c - b))); uv = [(u, z0), (u + w, z0), (u + w, z1), (u, z1)]
                        M.tris(mat, [(*b, z0), (*c, z0), (*c, z1), (*b, z1)], [(y, x) for x, y in uv] if turn else uv, [[0, 1, 2], [0, 2, 3]], [(*n, 0), (*n2, 0), (*n2, 0), (*n, 0)]); u += w
                    elif cap and np.hypot(*(cap[-1] - b)) < 1e-9: pass
                caps.append([tuple(c) for c in cap])
            if caps:
                c = Polygon(caps[0], [h for h in caps[1:] if len(h) > 2]); c = c if c.is_valid else c.buffer(0)
                for z, up_ in ((z1, True), (z0, False)):
                    if up_ or bottom:
                        for f in polys(c): v, t = tri(f); M.tris(top or mat, np.c_[v, np.full(len(v), z)], v, t if up_ else t[:, ::-1], np.tile((0, 0, 1.0 if up_ else -1.0), (len(v), 1)))

    def bar(s, mat, p, q, t, z0, z1, faces="LRTB", part=None):
        """horizontal profile from p to q: L R sides, T top, B bottom, E ends; the grain runs along it"""
        M = part or s.M; p, q = np.asarray(p, float), np.asarray(q, float); d = unit(q - p); n = left(d) * t / 2; w = float(np.hypot(*(q - p))); h = z1 - z0; A = lambda x, k, z: (*(p + d * x + n * k), z)
        for f in faces:
            if f == "L": M.quad(mat, A(w, 1, z0), A(0, 1, z0), A(0, 1, z1), A(w, 1, z1), [(0, w), (0, 0), (h, 0), (h, w)])
            if f == "R": M.quad(mat, A(0, -1, z0), A(w, -1, z0), A(w, -1, z1), A(0, -1, z1), [(0, 0), (0, w), (h, w), (h, 0)])
            if f == "T": M.quad(mat, A(0, -1, z1), A(w, -1, z1), A(w, 1, z1), A(0, 1, z1), [(0, 0), (0, w), (t, w), (t, 0)])
            if f == "B": M.quad(mat, A(0, 1, z0), A(w, 1, z0), A(w, -1, z0), A(0, -1, z0), [(0, 0), (0, w), (t, w), (t, 0)])
            if f == "E": M.quad(mat, A(0, 1, z0), A(0, -1, z0), A(0, -1, z1), A(0, 1, z1)); M.quad(mat, A(w, -1, z0), A(w, 1, z0), A(w, 1, z1), A(w, -1, z1))

    # ------------------------------------------------------------------------------------------------ plaster
    def _edges(s):
        """faces of the plaster outline with their door openings, corner beads and what hides them"""
        F, S = s.F, s.S; s.loops = []
        for q in polys(F.solid):
            loop = []
            for r in rings(q):
                r = straight(r); m = len(r)
                if m < 3: continue
                D = [unit(r[(i + 1) % m] - r[i]) for i in range(m)]; E = []
                for i in range(m):
                    e = Edge(); e.p, e.q, e.d, e.n = r[i], r[(i + 1) % m], D[i], right(D[i]); e.L = float(np.hypot(*(e.q - e.p))); e.t0, e.t1 = math.atan2(cross(D[i - 1], D[i]), D[i - 1] @ D[i]), math.atan2(cross(D[i], D[(i + 1) % m]), D[i] @ D[(i + 1) % m])
                    c = Point(e.at(e.L / 2, .004)); e.shut = S.mass.contains(c) or not S.region.contains(c); e.holes = []; e.paint = []; e.bare = []; E.append(e)
                    for o in F.openings:
                        w = o.wall
                        if abs(cross(w.u, e.d)) > .01: continue
                        x0, y0 = e.loc(w.p(o.lo)); x1, y1 = e.loc(w.p(o.hi))
                        if abs(abs((y0 + y1) / 2) - w.t / 2) > .012 or y0 > 0: continue                     # the axis of the wall lies behind its face
                        lo, hi = max(0.0, min(x0, x1)), min(e.L, max(x0, x1))
                        if hi - lo > .005: e.holes.append((lo, hi, o.h, o))
                for i, e in enumerate(E):
                    soft = lambda k: k > .5 and not e.shut
                    e.c0 = CH if soft(e.t0) and not E[i - 1].shut and min(e.L, E[i - 1].L) > .03 else 0.0; e.c1 = CH if soft(e.t1) and not E[(i + 1) % m].shut and min(e.L, E[(i + 1) % m].L) > .03 else 0.0
                    e.o0, e.o1 = E[i - 1], E[(i + 1) % m]
                loop.append(E); s.edges += E
            s.loops.append(loop)

    def walls(s):
        M = s.M
        for loop in s.loops:
            caps = []
            for E in loop:
                cap = []
                for e in E:
                    u0 = float(e.p @ e.d)
                    if e.L < .02 and not e.holes: s.M.quad(PLASTER, (*e.at(e.c0), Z0), (*e.at(e.L - e.c1), Z0), (*e.at(e.L - e.c1), TOP), (*e.at(e.c0), TOP), [(u0, Z0), (u0 + e.L, Z0), (u0 + e.L, TOP), (u0, TOP)]); g = Polygon()      # steps of a few millimetres
                    else: g = box(e.c0, Z0, e.L - e.c1, TOP)
                    for lo, hi, h, _ in e.holes: g = g.difference(box(lo, Z0 - 1, hi, h))
                    x = e.c0
                    for a, b, mat in sorted(e.paint, key=lambda q: q[0]) + [(e.L, e.L, None)]:
                        if a - x > .001: s.plane(PLASTER, e.p, e.d, g.intersection(box(x, Z0 - 1, a, TOP + 1)), u0=u0)
                        if mat: s.plane(mat, e.p, e.d, g.intersection(box(max(a, e.c0), Z0 - 1, min(b, e.L - e.c1), TOP + 1)), u0=u0); x = b
                    a, b = e.at(e.c0), e.at(e.L - e.c1); cap.append(a)
                    if e.c1:
                        f = e.o1; c = f.at(f.c0); cap.append(b); mat = next((k for x0, x1, k in e.paint if x1 > e.L - .01), None) or PLASTER; w = float(np.hypot(*(c - b)))
                        M.tris(mat, [(*b, Z0), (*c, Z0), (*c, TOP), (*b, TOP)], [(u0 + e.L, Z0), (u0 + e.L + w, Z0), (u0 + e.L + w, TOP), (u0 + e.L, TOP)], [[0, 1, 2], [0, 2, 3]], [(*e.n, 0), (*f.n, 0), (*f.n, 0), (*e.n, 0)])
                caps.append([tuple(c) for c in cap])
            g = Polygon(caps[0], caps[1:]); g = g if g.is_valid else g.buffer(0); s.flat(PLASTER, g, TOP); s.flat(PLASTER, g.difference(unary_union([o.wall.rect(o.lo, o.hi, -.6 * o.wall.t, .6 * o.wall.t) for o in s.F.openings]) if s.F.openings else MultiPolygon()), Z0, False)
        for o in s.F.openings:                                                                           # sides and lintel of the door openings
            w, h = o.wall, o.wall.t / 2; P = lambda x, y, z: (*w.p(x, y), z)
            M.quad(PLASTER, P(o.lo, -h, Z0), P(o.lo, h, Z0), P(o.lo, h, o.h), P(o.lo, -h, o.h)); M.quad(PLASTER, P(o.hi, h, Z0), P(o.hi, -h, Z0), P(o.hi, -h, o.h), P(o.hi, h, o.h)); M.quad(PLASTER, P(o.lo, -h, o.h), P(o.lo, h, o.h), P(o.hi, h, o.h), P(o.hi, -h, o.h))

    def skirting(s):
        S, t, c = s.S, SK_T, min(.004, SK_T / 3); prof = [(t, -.003), (t, SK_H - c), (t - c, SK_H), (0, SK_H)]; run = {}
        for e in s.edges:
            run[id(e)] = iv = []
            if e.shut or e.L < .02: continue
            cut = [(lo - .046, hi + .046) for lo, hi, *_ in e.holes] + list(e.bare); front = rect(e.p, e.d, -.02, e.L + .02, -.03, -.001)
            for g in polys(front.intersection(S.mass)) + polys(front.difference(S.region)): x = [e.loc(v)[0] for v in g.exterior.coords]; cut.append((min(x) - .0115, max(x) + .0115))
            x = 0.0
            for lo, hi in sorted(cut):
                if lo - x > .015: iv.append((x, lo))
                x = max(x, hi)
            if e.L - x > .015: iv.append((x, e.L))
        for e in s.edges:
            for a, b in run[id(e)]:
                n0, n1 = run[id(e.o0)], run[id(e.o1)]; o0, o1 = a > 1e-6 or not n0 or n0[-1][1] < e.o0.L - 1e-6, b < e.L - 1e-6 or not n1 or n1[0][0] > 1e-6          # mitre only where the skirting goes on round the corner
                k0 = 0.0 if o0 else math.tan(max(-1.2, min(1.2, e.t0 / 2))); k1 = 0.0 if o1 else math.tan(max(-1.2, min(1.2, e.t1 / 2)))
                P = lambda x, y, z: (*e.at(x, y), z); u = float(e.p @ e.d)
                for (y0, z0), (y1, z1) in zip(prof[:-1], prof[1:]):
                    w = math.hypot(y1 - y0, z1 - z0); s.M.quad("skirting", P(a - k0 * y0, y0, z0), P(b + k1 * y0, y0, z0), P(b + k1 * y1, y1, z1), P(a - k0 * y1, y1, z1), [(u + a, z0), (u + b, z0), (u + b, z0 + w), (u + a, z0 + w)])
                for x, op, sg in ((a, o0, -1), (b, o1, 1)):
                    if not op: continue
                    R = [P(x, y, z) for y, z in [(0, -.003)] + prof]; T = [[0, i, i + 1] for i in range(1, 4)]; T = T if sg > 0 else [q[::-1] for q in T]
                    s.M.tris("skirting", R, [(y, z) for y, z in [(0, 0)] + prof], T, np.tile((*(e.d * sg), 0), (5, 1)))

    def low_walls(s):
        for w, g in s.F.low:
            s.solid(PLASTER, g, Z0, w.h - .03, ch=CH); b = mitre(g, .010).difference(mitre(s.S.mass, .001)).intersection(s.S.region); s.solid("wood_oak", b, w.h - .03, w.h, ch=.003, bottom=True, turn=True)

    # ------------------------------------------------------------------------------------------------ glazing
    def uprights(s):
        for cls, g in s.F.posts.items(): s.solid(ALU[cls], g, Z0, TOP, ch=.003 if cls == "wood" else CE)
        for g, z, cls in s.F.heads: s.solid(ALU[cls], g, z, TOP, ch=0, bottom=True, turn=True)

    def rails(s):
        for r in s.F.rails:
            d = unit(r["q"] - r["p"]) * .002; p, q, mat = r["p"] - d, r["q"] + d, ALU[r["frame"]]
            if r["at"] == "foot": s.bar(mat, p, q, r["t"] - .006, Z0, FOOT, "LRT")
            elif r["at"] == "head": s.bar(mat, p, q, r["t"] - .006, CEIL - HEAD, TOP, "LRTB")
            else: s.bar(mat, p, q, r["t"] - .002, r["z"], r["z"] + SILL, "LRTB")

    def panes(s):
        for f in s.F.panes:
            p, q = f["p"], f["q"]; W = float(np.hypot(*(q - p))); d = unit(q - p); z0, z1 = (f["z0"] + SILL - .005 if f["z0"] > 0 else FOOT - .005), f["z1"] - HEAD + .005; mat, joint = s.style(f); grid = joint == "grid"; thick = f["t"] - .006
            n = max(1, round(W / (.86 if grid else PANE_W))); n += W / n > PANE_MAX; w = W / n; rows = [(z0, z1)]
            if grid and f["z0"] == 0:
                rows = [(z0, BARS[0] + .004), (BARS[0] + .018, BARS[1] + .004), (BARS[1] + SILL - .004, z1)]
                for z, h in ((BARS[0], .022), (BARS[1], SILL)): s.bar(ALU[f["frame"]], p - d * .002, q + d * .002, thick - .002, z, z + h, "LRTB")
            for i in range(n):
                a, b = i * w + (-.004 if i == 0 else JOINT / 2), (i + 1) * w + (.004 if i == n - 1 else -JOINT / 2); A, B = p + d * a, p + d * b
                for lo, hi in rows: s.pane(mat, A, B, lo, hi)
                if i and joint == "joint": s.joint(p + d * i * w, d, JOINT + .001, .0125, z0, z1)
                elif i: s.post(p + d * i * w, d, .022, thick, z0, z1, ALU[f["frame"]])

    def pane(s, mat, a, b, z0, z1):
        """uv 0..1 over the pane; marked panes count their height from 40 mm below the floor, so that the two rows of dots of the shader (1.02, 1.52) continue those on the door leaves (0.98, 1.48)"""
        w = float(np.hypot(*(b - a))); u = .04 if mat != GLASS else -z0; h = z1 + u; v = (z0 + u) / h
        s.G.quad(mat, (*a, z0), (*b, z0), (*b, z1), (*a, z1), [(0, v), (1, v), (1, 1), (0, 1)], pane=(w, h, rnd(float(a[0]), float(a[1]), z0), 4))

    def joint(s, c, d, a, b, z0, z1):
        """silicone between two panes; its flanks are the polished edges of the glass, seen through the panes"""
        n = left(d) * b / 2; u = d * a / 2; A, B, C, D = c - u - n, c + u - n, c + u + n, c - u + n
        for mat, p, q, w in ((SILICONE, A, B, a), (EDGE, B, C, b), (SILICONE, C, D, a), (EDGE, D, A, b)): s.M.quad(mat, (*p, z0), (*q, z0), (*q, z1), (*p, z1), [(0, z0), (w, z0), (w, z1), (0, z1)])

    def post(s, c, d, a, b, z0, z1, mat):
        """slender upright, four sides"""
        n = left(d); R = [c - d * a / 2 - n * b / 2, c + d * a / 2 - n * b / 2, c + d * a / 2 + n * b / 2, c - d * a / 2 + n * b / 2]; s.M.sides(mat, R, z0, z1)

    def gaskets(s):
        for g in s.F.gaskets: s.solid(GASKET, g, Z0, TOP, ch=0)

    def build(s):
        s.walls(); s.skirting(); s.low_walls(); s.uprights(); s.rails(); s.panes(); s.gaskets(); return s
