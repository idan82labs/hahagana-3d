"""Facade construction kit on top of meshkit.

Every element is described in the frame of a facade run: s = metres along the run a->b, d = depth behind the outer line
(inwards positive, negative = in front of it), z = height. The outside lies to the right of a->b, as in data/plan/*.json.
"""
import json, math, sys, zlib
from pathlib import Path
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "pipeline/lib"))
from meshkit import Kit, ccw, signed_area, triangulate  # noqa: E402

PROBLEMS = []


def problem(msg):
    if msg not in PROBLEMS:
        PROBLEMS.append(msg); print("  ! " + msg)


def read(rel, default=None):
    p = ROOT / rel
    if p.exists():
        return json.loads(p.read_text())
    if default is None:
        raise SystemExit(f"missing {rel}")
    return default


def rnd(*key):
    return (zlib.crc32("|".join(map(str, key)).encode()) % 100003) / 100002


def ao(v, tint=1.0):
    return (tint, tint, tint, v)


# ------------------------------------------------------------------ frame of a run
class Run:
    def __init__(self, f, name=None):
        self.f = f if isinstance(f, dict) else {"id": name or "run", "a": f[0], "b": f[1]}
        self.id = self.f.get("id", name or "run")
        self.a, self.b = np.asarray(self.f["a"][:2], float), np.asarray(self.f["b"][:2], float)
        self.L = float(np.linalg.norm(self.b - self.a))
        self.t = (self.b - self.a) / self.L
        self.n = np.array([self.t[1], -self.t[0]])                      # outward
        self.st = [float(q) for q in self.f.get("stations", [])]

    def xy(self, s, d=0.0): return self.a + self.t * s - self.n * d
    def P(self, s, d, z): q = self.xy(s, d); return (float(q[0]), float(q[1]), z)
    def s_of(self, p): return float((np.asarray(p[:2], float) - self.a) @ self.t)
    def d_of(self, p): return -float((np.asarray(p[:2], float) - self.a) @ self.n)
    def moved(self, d):                                                  # parallel line, d metres behind this one
        return Run({**self.f, "a": list(self.xy(0, d)), "b": list(self.xy(self.L, d))})


def meet(R, d, Q, e):
    """point that lies d behind run R and e behind run Q"""
    A = np.array([-R.n, -Q.n]); r = np.array([d + (-R.n) @ R.a, e + (-Q.n) @ Q.a])
    return np.linalg.solve(A, r)


# ------------------------------------------------------------------ primitives
def orient(r):
    return list(r) if signed_area(r) > 0 else list(r)[::-1]


def soften(ring, e, only=None):
    """45 deg chamfer (leg e) at the vertices of a CCW ring; only = indices to treat (default: convex ones)"""
    out, n = [], len(ring)
    for i, v in enumerate(ring):
        a, b, v = np.asarray(ring[i - 1], float), np.asarray(ring[(i + 1) % n], float), np.asarray(v, float)
        u, w = a - v, b - v; lu, lw = np.linalg.norm(u), np.linalg.norm(w)
        cr = -(u[0] * w[1] - u[1] * w[0])
        if (only is None and cr <= 1e-9) or (only is not None and i not in only) or min(lu, lw) < 2.2 * e:
            out.append(tuple(v)); continue
        out += [tuple(v + u / lu * e), tuple(v + w / lw * e)]
    return out


def vbar(p, R, ring, z0, z1, mat, top=True, bot=True, color=None, skip=(), topmat=None, mats=None):
    """vertical extrusion; ring = [(s, d)…]"""
    r = orient(ring); n = len(r); u = 0.0
    for i in range(n):
        q0, q1 = r[i], r[(i + 1) % n]; w = math.hypot(q1[0] - q0[0], q1[1] - q0[1])
        if w > 1e-6 and not any(f(q0, q1) for f in skip):
            m = next((v for f, v in mats or () if f(q0, q1)), mat); p.quad(m, R.P(*q0, z0), R.P(*q1, z0), R.P(*q1, z1), R.P(*q0, z1), [(u, z0), (u + w, z0), (u + w, z1), (u, z1)], color=color)
        u += w
    if top or bot:
        v, t = triangulate(r)
        for on, z, up in ((top, z1, True), (bot, z0, False)):
            if on:
                p.tris(topmat or mat, [R.P(a, b, z) for a, b in v], v, t if up else t[:, ::-1], np.tile((0, 0, 1.0 if up else -1.0), (len(v), 1)), color)


def hbar(p, R, s0, s1, ring, mat, c0=True, c1=True, color=None, skip=(), mats=None):
    """horizontal extrusion along the run; ring = [(d, z)…]; skip/mats: predicates on an edge (q0, q1)"""
    if s1 - s0 < 1e-4: return
    r = orient(ring); n = len(r); v = 0.0
    for i in range(n):
        q0, q1 = r[i], r[(i + 1) % n]; w = math.hypot(q1[0] - q0[0], q1[1] - q0[1])
        if w > 1e-6 and not any(f(q0, q1) for f in skip):
            m = mat
            for f, mm in (mats or ()):
                if f(q0, q1): m = mm
            dn = q1[1] < q0[1]                                          # keep v pointing up on the visible faces
            uv = [(s0, v + w), (s0, v), (s1, v), (s1, v + w)] if dn else [(s0, v), (s0, v + w), (s1, v + w), (s1, v)]
            p.quad(m, R.P(s0, *q0), R.P(s0, *q1), R.P(s1, *q1), R.P(s1, *q0), uv, color=color)
        v += w
    if c0 or c1:
        k = min(range(n), key=lambda i: r[i][1]); f = r[k:] + r[:k]; cr = [(f[(i + 1) % n][0] - f[i][0]) * (f[(i + 2) % n][1] - f[(i + 1) % n][1]) - (f[(i + 1) % n][1] - f[i][1]) * (f[(i + 2) % n][0] - f[(i + 1) % n][0]) for i in range(n)]
        g, t = (f, np.array([(0, i, i + 1) for i in range(1, n - 1)])) if min(cr) > -1e-12 else triangulate(r)      # convex: fan from the lowest corner
        for on, s, sg in ((c0, s0, -1), (c1, s1, 1)):
            if on:
                nn = (*(R.t * sg), 0)
                p.tris(mat, [R.P(s, a, b) for a, b in g], g, t if sg > 0 else t[:, ::-1], np.tile(nn, (len(g), 1)), color)


def loop(p, R, s0, s1, z0, z1, prof, mat, color=None, sides="brtl", closed=False):
    """profile swept round the rectangle s0..s1 x z0..z1 with mitred corners. prof = [(o, d)…], o = distance from the edge
    towards the middle. An open profile must run so that the visible side is on its right (outside -> front -> opening)."""
    q = list(prof)
    if closed and signed_area(q) < 0: q = q[::-1]
    c = lambda o: [(s0 + o, z0 + o), (s1 - o, z0 + o), (s1 - o, z1 - o), (s0 + o, z1 - o)]
    n = len(q); u = 0.0
    for i in range(n if closed else n - 1):
        (o0, d0), (o1, d1) = q[i], q[(i + 1) % n]; w = math.hypot(o1 - o0, d1 - d0)
        if w < 1e-6: continue
        A, B = c(o0), c(o1)
        for k, nm in enumerate("brtl"):
            if nm not in sides: continue
            j = (k + 1) % 4; l0 = math.dist(A[k], A[j])
            uv = [(0, u), (l0, u), (l0, u + w), (0, u + w)] if nm in "bt" else [(u, 0), (u, l0), (u + w, l0), (u + w, 0)]
            p.quad(mat, R.P(A[k][0], d0, A[k][1]), R.P(A[j][0], d0, A[j][1]), R.P(B[j][0], d1, B[j][1]), R.P(B[k][0], d1, B[k][1]), uv, color=color)
        u += w


def bead(p, R, s0, s1, z0, z1, gl, w=.008, o=.004):
    """glazing gaskets on both sides of a pane at depth gl"""
    for a, b in ((gl - o, gl - .0006), (gl + .0006, gl + o)): loop(p, R, s0, s1, z0, z1, [(0, a), (w, a), (w, b), (0, b)], "fac_gasket")


def rect(p, R, s0, s1, z0, z1, d, mat, out=True, color=None):
    """upright rectangle parallel to the facade, seen from outside (out) or from the room"""
    if s1 - s0 < 1e-5 or z1 - z0 < 1e-5: return
    if out: p.quad(mat, R.P(s0, d, z0), R.P(s1, d, z0), R.P(s1, d, z1), R.P(s0, d, z1), [(s0, z0), (s1, z0), (s1, z1), (s0, z1)], color=color)
    else: p.quad(mat, R.P(s1, d, z0), R.P(s0, d, z0), R.P(s0, d, z1), R.P(s1, d, z1), [(-s1, z0), (-s0, z0), (-s0, z1), (-s1, z1)], color=color)


def flat(p, R, s0, s1, d0, d1, z, mat, up=True, color=None):
    """horizontal rectangle"""
    if s1 - s0 < 1e-5 or d1 - d0 < 1e-5: return
    q = [R.P(s0, d0, z), R.P(s1, d0, z), R.P(s1, d1, z), R.P(s0, d1, z)]; uv = [(s0, d0), (s1, d0), (s1, d1), (s0, d1)]
    if not up: q, uv = q[::-1], uv[::-1]
    p.quad(mat, *q, uv, color=color)


def cross(p, R, s, d0, d1, z0, z1, mat, plus=True, color=None):
    """upright rectangle across the facade, facing +s or -s"""
    if d1 - d0 < 1e-5 or z1 - z0 < 1e-5: return
    q = [R.P(s, d0, z0), R.P(s, d1, z0), R.P(s, d1, z1), R.P(s, d0, z1)]; uv = [(d0, z0), (d1, z0), (d1, z1), (d0, z1)]
    if not plus: q, uv = [q[1], q[0], q[3], q[2]], [uv[1], uv[0], uv[3], uv[2]]
    p.quad(mat, *q, uv, color=color)


def pane(p, R, s0, s1, z0, z1, d, mat="glass_facade", kind=0, key=()):
    p.pane(R.xy(s0, d), R.xy(s1, d), z0, z1, mat, kind, rnd(R.id, *key))


def panel(p, R, s0, s1, z0, z1, d, mat, e=.003, back=.014, color=None):
    """cladding panel: face at depth d, chamfered edge, returns down to depth d+back"""
    if min(s1 - s0, z1 - z0) < 4 * e: return
    rect(p, R, s0 + e, s1 - e, z0 + e, z1 - e, d, mat, True, color)
    loop(p, R, s0, s1, z0, z1, [(0, d + back), (0, d + e), (e, d)], mat, color)


def panels(p, R, ss, zs, d, mat, gap=.006, jm="fac_joint", back=.014, skip=None, tint=.02, key="", color=1.0):
    """grid of cladding panels between the joint lines ss and zs with a dark joint behind them"""
    g = gap / 2
    for i, (a, b) in enumerate(zip(ss[:-1], ss[1:])):
        for j, (lo, hi) in enumerate(zip(zs[:-1], zs[1:])):
            if skip and skip((a + b) / 2, (lo + hi) / 2): continue
            t = color * (1 - tint * rnd(R.id, key, i, j))
            panel(p, R, a + g, b - g, lo + g, hi - g, d, mat, back=back, color=(t, t, t, 1))
            loop(p, R, a, b, lo, hi, [(0, d + back - .001), (g, d + back - .001)], jm)


# ------------------------------------------------------------------ curtain wall
class Sys:
    """section of a curtain-wall system (metres behind the outer line)"""
    def __init__(self, **k): self.__dict__.update(k)


OUTER = Sys(name="outer", cap=(0.0, .114), wf=.05, neck=.034, glass=.150, frame=(.164, .225), wi=.060, tr=(.040, .114), flush=False)
FLUSH = Sys(name="flush", cap=(0.0, .014), wf=.05, neck=.034, glass=.020, frame=(.045, .225), wi=.050, tr=(0.0, .014), flush=True)


JOINT = .002                                                             # half width of the visible unit joint at a storey line: from the street both caps read as one light line


def system(f):
    g = (f.get("profile") or {}).get("glass")
    return FLUSH if g and g[0] < .05 else OUTER


def posts(R, ends=("wall", "wall"), gap=.25, lo=0.0, hi=None):
    """-> list of (s, kind) with kind fin | half0 | half1 (end mullion), list of narrow closing strips"""
    hi = R.L if hi is None else hi; S = sorted(q for q in R.st if lo - .04 < q < hi + .04); out, fill = [(q, "fin") for q in S], []
    for side, e in ((0, lo), (1, hi)):
        g = (S[0] - lo if side == 0 else hi - S[-1]) if S else 9
        if ends[side] == "corner" and S:
            if g > .6: problem(f"{R.id}: first mullion {g:.2f} m from the corner")
            continue
        if g > gap: out.append((e, "half" + str(side)))
        elif g > .029: fill.append((lo, S[0] - .025) if side == 0 else (S[-1] + .025, hi))
    return sorted(out), fill


NECK, SEAL = "alu_fin_side", .012     # neck between cap and glass: same sheet as the side of the cap; beside it one thin dark line (brochure page 13, 3840 px: 1 to 2 cm)


def finish(front, flank, mat):
    """materials of a cap profile: silver front edge with its chamfers, dark flanks (the renders show both); other colours stay as they are"""
    return [(flank, "alu_fin_side"), (front, "alu_fin")] if mat == "alu_white" else None


def curtain(K, R, sys_, rows, ends=("wall", "wall"), doors=(), blocked=(), z_top_panel=None, nodes=None, lo=0.0, hi=None, key="", frame_mat="alu_white", in_mat="alu_white", no_fin=(), lids=True, seal_mat="fac_joint", cell_mat=None, room=(None, None), free=None, neck_mat=None, door_fn=None):
    """unitised curtain wall.
    rows = [(z0, z1, what, joint_below, joint_above)], what: vision | spandrel | retail | screen
    joints: stack (unit joint at a storey line: half cap + dark sleeve) | cap (full transom) | seal (flush silicone joint) | base | foot (room for a kerb of the caller's own) | head | none
    """
    G, F = K.part(nodes["glass"]), K.part(nodes["frames"]); hi = R.L if hi is None else hi; W = sys_.wf / 2; N = sys_.neck / 2; I = sys_.wi / 2; neck_mat = neck_mat or NECK
    P, fills = posts(R, ends, lo=lo, hi=hi); zb, zt = rows[0][0], rows[-1][1]
    zj0 = zb + (JOINT if rows[0][3] == "stack" else 0); zj1 = zt - (JOINT if rows[-1][4] == "stack" else 0)
    cap0, cap1 = sys_.cap; e = .004 if cap1 - cap0 > .05 else .003; f0, f1 = sys_.frame; gl = sys_.glass
    # ---- mullions
    for s, kind in P:
        a, b = max(lo, s - W), min(hi, s + W)
        if kind == "half0": a, b = s, s + W
        if kind == "half1": a, b = s - W, s
        if b - a > .012 and not any(abs(s - q) < .03 for q in no_fin):
            na, nb = (a, s + N) if kind == "half0" else (s - N, b) if kind == "half1" else (max(lo, s - N), min(hi, s + N)); neck = gl - cap1 > .001 and nb - na > .004
            vbar(F, R, [(a, cap1), (a, cap0 + e), (a + e, cap0), (b - e, cap0), (b, cap0 + e), (b, cap1)], zj0, zj1, frame_mat, skip=[lambda q0, q1: neck and q0[1] == cap1 == q1[1]],
                 mats=finish(lambda q0, q1: max(q0[1], q1[1]) < cap0 + e + 1e-6, lambda q0, q1: abs(q0[0] - q1[0]) < 1e-9, frame_mat))
            if neck:                      # neck between the outer cap and the room-side profile
                for q, plus in ((na, False), (nb, True)): cross(F, R, q, cap1, f0, zj0, zj1, neck_mat, plus, ao(.55))
                for q0, q1 in ((a, na), (nb, b)): 
                    if q1 - q0 > .001: rect(F, R, q0, q1, zj0, zj1, cap1, neck_mat, False)
    # ---- cells
    Q = [q for q, _ in P]; zones = []
    for z0, z1, what, jb, ja in rows: zones.append((z0, z1, what, jb, ja))
    clr = {"stack": .026, "cap": .024, "seal": .009, "base": .110, "foot": .110, "head": .030, "none": 0.0}
    for i, (sa, sb) in enumerate(zip(Q[:-1], Q[1:])):
        ka, kb = P[i][1], P[i + 1][1]; ga = sa + (N - .004 if ka == "fin" else N); gb = sb - (N - .004 if kb == "fin" else N)
        ia, ib = max(lo, sa + (I if ka == "fin" else sys_.wi * .7)), min(hi, sb - (I if kb == "fin" else sys_.wi * .7)); mid = (sa + sb) / 2
        blk = any(q0 - .01 < mid < q1 + .01 for q0, q1 in blocked); dr = next((q for q in doors if sa - .06 < q["s"] < sb + .06 and q["s"] - q["w"] / 2 < mid < q["s"] + q["w"] / 2), None)
        for j, (z0, z1, what, jb, ja) in enumerate(zones):
            g0, g1 = z0 + clr[jb], z1 - clr[ja]; k = (key, i, j)
            if dr and j == dr.get("row", 0):
                (door_fn or door)(K, R, sa, sb, z0, z1, g1, dr, sys_, nodes, k, frame_mat, in_mat); continue
            if what == "blank" and free and free(sa, sb): what = "spandrel"
            if blk or what == "blank":
                panel(F, R, sa + N + .001, sb - N - .001, g0, g1, gl - .004, "fac_panel", e=.004, back=.03)
                rect(F, R, sa, sb, z0, z1, f1 - .002, "panel_white", False)
                continue
            if what in ("vision", "retail"):
                mat = (cell_mat or {}).get(what) or ("glass_retail" if what == "retail" else "glass_facade"); pane(G, R, ga, gb, g0, g1, gl, mat, 2 if what == "retail" else 0, k)
                w = SEAL                                                 # edge seal: dark frame printed on the glass edge
                loop(F, R, ga, gb, g0, g1, [(0, gl + .003), (w, gl + .003), (w, gl + .006), (0, gl + .006)], "fac_gasket")
            else:                                                        # shadow box; next to a corner it stops at the mitre of the two back panels
                scr = what == "screen"; bk = f1 - .008; m = "fac_screen_back" if scr else "spandrel_navy"
                x0 = max(sa + I, room[0] * bk / f1) if i == 0 and ends[0] == "corner" and room[0] else sa + I; x1 = min(sb - I, R.L - (R.L - room[1]) * bk / f1) if i == len(Q) - 2 and ends[1] == "corner" and room[1] else sb - I
                pane(G, R, ga, gb, g0, g1, gl, "glass_facade" if scr else "glass_spandrel", 1, k)
                loop(F, R, ga, gb, g0, g1, [(0, gl + .003), (SEAL, gl + .003)], "fac_gasket")
                rect(F, R, x0, x1, z0, z1, bk, m, True, ao(.8))
                for sd, d in (("rl", f0 - .002), ("bt", gl + .001)): loop(F, R, x0, x1, z0 + .012, z1 - .012, [(0, d), (0, bk)], m, ao(.6), sides=sd)
                rect(F, R, sa, x0, z0, z1, f0 - .002, "fac_gasket", True, ao(.7)); rect(F, R, x1, sb, z0, z1, f0 - .002, "fac_gasket", True, ao(.7))
    # ---- transoms, inner frames
    vis = [(z0, z1) for z0, z1, w, *_ in zones if w in ("vision", "retail")]
    bounds = [(zones[0][0], "", zones[0])] + [(a[1], "m", b) for a, b in zip(zones[:-1], zones[1:])] + [(zones[-1][1], "t", zones[-1])]
    for i, (sa, sb) in enumerate(zip(Q[:-1], Q[1:])):
        ka, kb = P[i][1], P[i + 1][1]; a, b = sa + W, sb - W; ia, ib = max(lo, sa + I), min(hi, sb - I); mid = (sa + sb) / 2
        if i == 0 and ends[0] == "corner" and room[0] is not None: ia = max(ia, room[0] + POST - .002)      # rails end at the room-side corner post
        if i == len(Q) - 2 and ends[1] == "corner" and room[1] is not None: ib = min(ib, room[1] - POST + .002)
        dr = next((q for q in doors if sa - .06 < q["s"] < sb + .06 and q["s"] - q["w"] / 2 < mid < q["s"] + q["w"] / 2), None)
        t0, t1 = sys_.tr
        for z, pos, (zz0, zz1, what, jb, ja) in bounds:
            jt = jb if pos in ("", "m") else ja
            if dr and pos == "" and dr.get("row", 0) == 0: continue
            if jt == "stack": h = (z + JOINT, z + .030) if pos == "" else (z - .030, z - JOINT)
            elif jt == "cap": h = (z - .028, z + .028)
            elif jt == "base": h = None                                  # continuous kerb, see below
            elif jt == "head": h = (z - .036, z)
            else: h = None
            if h and b - a > .02:
                e0, e1 = (.001 if jt == "stack" and pos == "" else .003), (.001 if jt == "stack" and pos != "" else .003)      # finer edge at the unit joint
                hbar(F, R, a, b, [(t1, h[0]), (t1, h[1]), (t0 + e1, h[1]), (t0, h[1] - e1), (t0, h[0] + e0), (t0 + e0, h[0])], frame_mat, False, False,
                     mats=finish(lambda q0, q1: max(q0[0], q1[0]) < t0 + max(e0, e1) + 1e-6, lambda q0, q1: abs(q0[1] - q1[1]) < 1e-9, frame_mat))
                if gl - t1 > .001:
                    dq, wq = (f0 + .002, N) if jt == "cap" else (gl, W)  # between two panes the seal runs through to the room-side frame
                    for zq, up in ((h[0] + .006, False), (h[1] - .006, True)):
                        if (jt == "stack" and (up != (pos == ""))): continue
                        flat(F, R, sa + wq, sb - wq, t1, dq, zq, "fac_gasket", up, ao(.6))
            if jt == "seal":                                             # flush silicone joint
                rect(F, R, sa + N, sb - N, z - .010, z + .010, gl - .002, seal_mat)
                rect(F, R, sa + N, sb - N, z - .012, z + .012, gl + .004, "fac_gasket", False); rect(F, R, sa + N, sb - N, z - .012, z + .012, gl + .0032, "fac_gasket")
                flat(F, R, sa + N, sb - N, gl + .004, f0 + .002, z - .012, "fac_gasket", False, ao(.6))      # and closes the slot between glass and frame
        # inner rails of the vision zones
        for z0, z1 in vis:
            if dr and z0 <= zones[0][0] + 1e-6 and dr.get("row", 0) == 0: rails = [(z1, "u")]
            else: rails = [(z0, "l"), (z1, "u")]
            for z, tp in rails:
                inner = any(abs(z - q) < 1e-6 for v in vis for q in v if v != (z0, z1))
                if tp == "l": h = (z - .03, z + .03) if inner else (max(z, zones[0][0]), z + .070)
                else:
                    if inner: continue
                    h = (z - .062, z + .004)
                hbar(F, R, ia, ib, [(f0, h[0]), (f1 - .003, h[0]), (f1 - .001, h[0] + .002), (f1 - .001, h[1] - .002), (f1 - .003, h[1]), (f0, h[1])], in_mat, False, False, mats=[(lambda q0, q1: q0[0] == f0 == q1[0], "fac_gasket")])
    # ---- inner mullions: two half profiles with the open unit joint between them
    glz = [(lambda q0, q1: q0[1] == f0 == q1[1], "fac_gasket")]
    for s, kind in P:
        a, b = max(lo, s - I), min(hi, s + I)
        if kind == "half0": a, b = s, s + sys_.wi * .7
        if kind == "half1": a, b = s - sys_.wi * .7, s
        if any(abs(s - q) < .03 for q in no_fin): continue
        for z0, z1 in vis:
            lo_, hi_ = max(z0, zones[0][0]), z1 + .004
            if kind == "fin" and s - I >= lo - .001 and s + I <= hi + .001:
                for sg in (-1, 1):
                    x0, x1 = sorted((s + sg * .0015, s + sg * I)); c = .002; vbar(F, R, [(x0, f0), (x1, f0), (x1, f1 - c), (x1 - c, f1), (x0 + c, f1), (x0, f1 - c)], lo_, hi_, in_mat, False, False, mats=glz)
                rect(F, R, s - .0015, s + .0015, lo_, hi_, f1 - .006, "fac_joint", False); rect(F, R, s - .0015, s + .0015, lo_, hi_, f0 + .004, "fac_gasket")
            else: vbar(F, R, [(a, f0), (b, f0), (b, f1), (a, f1)], lo_, hi_, in_mat, False, False, mats=glz)
    if rows[0][3] == "base": kerb(K, R, P, W, rows[0][0], sys_, ends, [q for q in doors if q.get("row", 0) == 0], nodes, frame_mat, lo, hi)
    # ---- closing strips at walls
    for a, b in fills:
        vbar(F, R, [(a, .06 if not sys_.flush else .002), (b, .06 if not sys_.flush else .002), (b, f1 - .002), (a, f1 - .002)], zj0, zj1, frame_mat)
    # ---- unit joint: sleeve at the bottom, lid on top (also light-tight against the slab edge)
    zb, zt = rows[0][0], rows[-1][1]
    if rows[0][3] == "stack":
        d0 = sys_.tr[0] + (.003 if sys_.flush else .012); hbar(F, R, max(lo, Q[0] - W), min(hi, Q[-1] + W), [(d0, zb - JOINT), (f1, zb - JOINT), (f1, zb + JOINT), (d0, zb + JOINT)], "fac_joint")
        for s, kind in P if not sys_.flush else ():                      # the fins stand further out than the transoms
            a, b = max(lo, s if kind == "half0" else s - W) + .002, min(hi, s if kind == "half1" else s + W) - .002
            if b - a < .008 or any(abs(s - q) < .03 for q in no_fin): continue
            rect(F, R, a, b, zb - JOINT, zb + JOINT, cap0 + .006, "fac_joint"); cross(F, R, a, cap0 + .006, d0, zb - JOINT, zb + JOINT, "fac_joint", False); cross(F, R, b, cap0 + .006, d0, zb - JOINT, zb + JOINT, "fac_joint", True)
    l1 = zt - JOINT - .0005; l0 = l1 - .002
    if lids and rows[-1][4] == "stack": hbar(F, R, max(lo, Q[0]), min(hi, Q[-1]), [(gl - .03, l0), (f1, l0), (f1, l1), (gl - .03, l1)], "steel_galv", False, False, mats=[(lambda q0, q1: q0[1] == l0 == q1[1], "fac_gasket")])
    # ---- room side above the vision zone: closed white panel up to the slab of the next storey
    if z_top_panel:
        z0, z1 = z_top_panel; r0, r1 = (v if v is not None else w for v, w in zip(room, (lo, hi)))
        hbar(F, R, r0, r1, [(f1 - .008, z0), (f1 + .001, z0), (f1 + .001, z1), (f1 - .008, z1)], "panel_white", False, False, skip=[lambda q0, q1: q0[0] == q1[0] and q0[0] < f1 - .004])      # 1 mm in front of the frames


POST = .045                                                              # leg of the room-side corner post beyond the mitre point
KERB = (-.040, .115, -.030)                                              # z from, z to, front (photogrammetry: base_sill)


def kerb(K, R, P, W, z, sys_, ends, doors, nodes, mat, lo, hi):
    """white kerb profile below the glass: runs through in front of the mullions, interrupted at the doors"""
    F = K.part(nodes["frames"]); Q = [q for q, _ in P]; z0, z1, pr = KERB; t1, gl = sys_.cap[1], sys_.glass; seg = []
    for sa, sb in zip(Q[:-1], Q[1:]):
        if any(q["s"] - q["w"] / 2 < (sa + sb) / 2 < q["s"] + q["w"] / 2 for q in doors): continue
        if seg and abs(seg[-1][1] - sa) < 1e-6: seg[-1][1] = sb
        else: seg.append([sa, sb])
    for a, b in seg:
        c0, c1 = not (ends[0] == "corner" and a == Q[0]), not (ends[1] == "corner" and b == Q[-1]); a, b = ((a - W - .002 if a - W - .002 > lo else lo + .002) if c0 else a), ((b + W + .002 if b + W + .002 < hi else hi - .002) if c1 else b)      # 2 mm past the fin or 2 mm short of the end of the run: the side of the fin and the end of the kerb must not share a plane
        hbar(F, R, a, b, [(t1 + .001, z + z0), (t1 + .001, z + z1), (pr + .004, z + z1), (pr, z + z1 - .004), (pr, z + z0)], mat, c0, c1)
        if gl - t1 > .001: flat(F, R, a, b, t1, gl, z + z1 - .006, "fac_gasket", True, ao(.6))


def door(K, R, sa, sb, z0, z1, g1, dr, sys_, nodes, key, frame_mat, in_mat):
    """glazed door in a curtain-wall bay: frame, one leaf or two, overlight, pull handles"""
    G, F = K.part(nodes["glass"]), K.part(nodes["frames"]); W = sys_.wf / 2; gl = sys_.glass; h = min(dr["h"], g1 - z0 - .02); a, b = sa + W + .002, sb - W - .002
    if "leaf" in dr: a, b = dr["leaf"]
    d0, d1 = gl - .045, gl + .060; lm = dr.get("mat", in_mat)
    zh = z0 + h
    if g1 - zh > .10:                                                    # overlight
        hbar(F, R, sa + W, sb - W, [(d0, zh), (d1 + .02, zh), (d1 + .02, zh + .055), (d0, zh + .055)], frame_mat, False, False)
        pane(G, R, sa + W, sb - W, zh + .052, g1, gl, dr.get("glass", "glass_facade"), dr.get("kind", 0), (*key, "o"))
        loop(F, R, sa + W, sb - W, zh + .055, g1, [(0, gl + .003), (.018, gl + .003), (.018, gl + .006), (0, gl + .006)], "fac_gasket")
    else: hbar(F, R, sa + W, sb - W, [(d0, zh), (d1 + .02, zh), (d1 + .02, g1 + .012), (d0, g1 + .012)], frame_mat, False, False)
    for q0, q1 in ((sa + W, a), (b, sb - W)):
        if q1 - q0 > .004: vbar(F, R, [(q0, d0), (q1, d0), (q1, d1), (q0, d1)], z0, zh, frame_mat)
    hbar(F, R, sa + W, sb - W, [(d0 - .03, z0 - .02), (d1 + .06, z0 - .02), (d1 + .06, z0 + .006), (d1 + .05, z0 + .012), (d0 - .02, z0 + .012), (d0 - .03, z0 + .006)], "alu_silver", False, False)
    n = 2 if dr.get("double") else 1; w = (b - a) / n
    def seal(s0, s1, y0, y1, t=.005):                                    # rubber in the gaps around the leaves: no daylight past a closed door
        for d, out in ((gl - t, True), (gl + t, False)): rect(F, R, s0, s1, y0, y1, d, "fac_gasket", out)
    s0, s1 = (sa + W if a - sa - W <= .004 else a), (sb - W if sb - W - b <= .004 else b)
    seal(s0, a + .004, z0 + .012, zh); seal(b - .004, s1, z0 + .012, zh); seal(a + .004, b - .004, z0 + .012, z0 + .016); seal(a + .004, b - .004, zh - .004, zh)
    if n == 2: seal((a + b) / 2 - .004, (a + b) / 2 + .0035, z0 + .016, zh - .004, .020)      # sits on the first leaf and opens with it (src/world/lib/doors.js finds leaves by position)
    for i in range(n):
        x0, x1 = a + i * w + .004, a + (i + 1) * w - .004; y0, y1 = z0 + .016, zh - .004; t, bt = .062, .105; c0, c1 = gl - .024, gl + .024
        # leaf frame: mitred ring, deeper bottom rail
        loop(F, R, x0, x1, y0, y1, [(0, c1 - .003), (0, c0 + .003), (.003, c0), (t - .003, c0), (t, c0 + .003), (t, gl - .004)], lm)
        loop(F, R, x0, x1, y0, y1, [(t, gl + .004), (t, c1 - .003), (t - .003, c1), (.003, c1), (0, c1 - .003)], lm)
        for d, out in ((c0 - .001, True), (c1 + .001, False)): rect(F, R, x0 + t, x1 - t, y0 + t, y0 + bt, d + (.002 if out else -.002), lm, out)
        flat(F, R, x0 + t, x1 - t, c0 + .001, c1 - .001, y0 + bt, lm)
        pane(G, R, x0 + t - .004, x1 - t + .004, y0 + bt - .004, y1 - t + .004, gl, "glass_door", 5, (*key, "d", i))
        bead(F, R, x0 + t, x1 - t, y0 + bt, y1 - t, gl, .007)
        lock = (i == 1) if n == 2 else dr.get("hinge", 0) > (a + b) / 2   # handle on the side opposite to the hinge
        hs = (x0 + t / 2) if lock else (x1 - t / 2); hl = dr.get("pull", .50); zc = z0 + 1.05 if hl < 1 else z0 + .75 + hl / 2
        for d, sg in ((c0, -1), (c1, 1)):
            dd = d + sg * .055; path = [R.P(hs, dd, zc - hl / 2), R.P(hs, dd, zc + hl / 2)]
            F.tube(path, .0125, "handrail_steel", seg=10)
            for zz in (zc - hl / 2 + .06, zc + hl / 2 - .06): F.tube([R.P(hs, d - sg * .001, zz), R.P(hs, dd, zz)], .008, "handrail_steel", seg=8, caps=False)
        if n == 1:                                                       # lock plate and hinges
            for d, out in ((c0 - .002, True), (c1 + .002, False)): rect(F, R, hs - .016, hs + .016, z0 + .72, z0 + .78, d, "handrail_steel", out)
        hx = x1 - .002 if lock else x0 + .002
        for zz in (z0 + .22, z0 + h * .55, zh - .22): vbar(F, R, [(hx - .012, c1), (hx + .012, c1), (hx + .012, c1 + .016), (hx - .012, c1 + .016)], zz, zz + .11, "alu_silver", color=ao(1, .85))


def inside(R, prev=None, nxt=None, d=.225, dp=.225, dn=.225):
    """(s0, s1) of the room side of run R between its neighbours at mitred corners (None = ends at a wall)"""
    return (R.s_of(meet(prev, dp, R, d)) if prev else None, R.s_of(meet(R, d, nxt, dn)) if nxt else None)


def end_station(R, Q, sr, back=.045):
    """last mullion of run R before a corner with run Q: its glass has to stay `back` behind the outer line of Q (matters at acute corners)"""
    d = sr.glass + .012; s = R.L - .045
    while Q.d_of(R.xy(s - sr.neck / 2, d)) < back and s > R.L - .6: s -= .005
    return s


def wedge(R, Q, a, b, dr, dq, cut=None):
    """plan ring of a corner: depths dr = (d0, d1) behind run R from s = a to the corner, dq behind run Q from the corner to s = b; any convex angle.
    cut = two plan points: the tip outside this line is taken off"""
    from shapely.geometry import Polygon
    from shapely.ops import unary_union
    st = lambda X, d0, d1, s0, s1: Polygon([X.xy(s0, d0), X.xy(s1, d0), X.xy(s1, d1), X.xy(s0, d1)])
    g = unary_union([st(R, *dr, a, R.L + 9).intersection(st(Q, dq[0], 99, -99, 99)), st(Q, *dq, -9, b).intersection(st(R, dr[0], 99, R.L - 99, R.L + 99))])
    if cut is not None: C = Run(cut); g = g.intersection(st(C, 0, 99, -99, 99))
    g = g.buffer(1e-5, join_style=2).buffer(-1e-5, join_style=2).simplify(2e-5); g = max(g.geoms, key=lambda q: q.area) if hasattr(g, "geoms") else g
    return orient([tuple(map(float, q)) for q in list(g.exterior.coords)[:-1]])


WORLD = Run(((0, 0), (1, 0)), "world")          # s = x, d = y: plan coordinates


def corner(K, R, Q, sr, sq, sa, sb, z0, z1, nodes, blunt=None, stack=(True, True), mat="alu_white", in_mat="alu_white", inner=(None, None)):
    """corner unit of two curtain walls (convex). R ends, Q starts at the corner; sr, sq = systems; sa, sb = stations of the fins it replaces"""
    F = K.part(nodes["frames"]); w = sr.wf / 2; za, zb = z0 + (JOINT if stack[0] else 0), z1 - (JOINT if stack[1] else 0); n = sr.neck / 2
    cut = (R.xy(sa + w + blunt, 0), Q.xy(sb - w - blunt, 0)) if blunt else None; near = lambda v: min(abs(R.d_of(v)), abs(Q.d_of(v))) < .0056
    vbar(F, WORLD, soften(wedge(R, Q, sa - w, sb + w, (0, sr.cap[1]), (0, sq.cap[1]), cut), .005), za, zb, mat,
         mats=finish(lambda q0, q1: near(q0) and near(q1), lambda q0, q1: all(abs(R.s_of(v) - sa + w) < 1e-4 for v in (q0, q1)) or all(abs(Q.s_of(v) - sb - w) < 1e-4 for v in (q0, q1)), mat))
    vbar(F, WORLD, wedge(R, Q, sa - n, sb + n, (sr.cap[1] - .002, sr.glass + .012), (sq.cap[1] - .002, sq.glass + .012)), za, zb, "fac_gasket", False, False, ao(.6))
    f = (sr.frame, sq.frame); M = meet(R, f[0][1], Q, f[1][1]); xa = min(sa - sr.wi / 2, R.s_of(M) - POST); xb = max(sb + sq.wi / 2, Q.s_of(M) + POST); zi = (inner[0] if inner[0] is not None else z0, inner[1] if inner[1] is not None else z1)
    at = lambda q0, q1: any(abs(X.d_of(q0) - v[0]) < 1e-4 and abs(X.d_of(q1) - v[0]) < 1e-4 for X, v in ((R, f[0]), (Q, f[1])))
    vbar(F, WORLD, wedge(R, Q, xa, xb, *f), zi[0], zi[1], in_mat, False, False, mats=[(at, "fac_gasket")]); o = [v[0] - .002 for v in f]
    for lo, hi in ((za, zi[0]), (zi[1], zb)):
        if hi - lo > .02:
            for q0, q1 in ((R.xy(xa, o[0]), meet(R, o[0], Q, o[1])), (meet(R, o[0], Q, o[1]), Q.xy(xb, o[1]))): F.quad("fac_gasket", (*q0, lo), (*q1, lo), (*q1, hi), (*q0, hi))
    if stack[0]: vbar(F, WORLD, wedge(R, Q, sa - w + .02, sb + w - .02, (.02, sr.frame[1]), (.02, sq.frame[1]), None if not blunt else [q - (R.n + Q.n) * .015 for q in cut]), z0 - JOINT, z0 + JOINT, "fac_joint")


# ------------------------------------------------------------------ LED line
def led_h(K, R, s0, s1, d, z, node, w=.10, proud=.012, c0=True, c1=True, mat="led_white"):
    """luminous line along the run: opal diffuser in a slim aluminium profile; d = depth of the face it sits on"""
    L, F = K.part(node), K.part(node.split("/")[0] + "/trim"); h = w / 2
    hbar(L, R, s0, s1, [(d + .004, z - h), (d + .004, z + h), (d - proud + .003, z + h), (d - proud, z + h - .003), (d - proud, z - h + .003), (d - proud + .003, z - h)], mat, c0, c1, skip=[lambda a, b: a[0] == b[0] == d + .004])
    for z0, z1 in ((z - h - .006, z - h), (z + h, z + h + .006)):
        hbar(F, R, s0, s1, [(d + .002, z0), (d + .002, z1), (d - proud - .002, z1), (d - proud - .002, z0)], "alu_silver", c0, c1, skip=[lambda a, b: a[0] == b[0] == d + .002])


def led_v(K, R, s, z0, z1, d, node, w=.10, proud=.012, top=True, bot=True):
    L, F = K.part(node), K.part(node.split("/")[0] + "/trim"); h = w / 2
    vbar(L, R, [(s - h, d + .004), (s - h, d - proud + .003), (s - h + .003, d - proud), (s + h - .003, d - proud), (s + h, d - proud + .003), (s + h, d + .004)], z0, z1, "led_white", top, bot, skip=[lambda a, b: a[1] == b[1] == d + .004])
    for a, b in ((s - h - .006, s - h), (s + h, s + h + .006)):
        vbar(F, R, [(a, d + .002), (a, d - proud - .002), (b, d - proud - .002), (b, d + .002)], z0, z1, "alu_silver", top, bot, skip=[lambda q, r: q[1] == r[1] == d + .002])


# ------------------------------------------------------------------ balustrade
def balustrade(K, a, b, z, h, nodes, joints=None, pitch=2.0, rail="alu_dark", shoe=True, ends=(True, True), key="", glass_t=.0215, shoe_h=.09):
    """frameless glass balustrade between two plan points (centre line); a->b with the outside on the right.
    joints = positions along the line; otherwise equal panels of about `pitch`"""
    R = Run((a, b), f"bal{key}"); G, F = K.part(nodes["glass"]), K.part(nodes["frames"])
    if not joints: n = max(1, round(R.L / pitch)); joints = [R.L * i / n for i in range(1, n)]
    J = [0.0, *sorted(q for q in joints if .15 < q < R.L - .15), R.L]; zs = z + (shoe_h if shoe else .06); zt = z + h
    if shoe:                                                             # aluminium base channel with a slot for the glass
        hw = .034; c = .004
        hbar(F, R, 0, R.L, [(-hw, z - .004), (hw, z - .004), (hw, zs - c), (hw - c, zs), (.014, zs), (.014, zs - .012), (-.014, zs - .012), (-.014, zs), (-hw + c, zs), (-hw, zs - c)], "alu_silver", *ends)
    for i, (s0, s1) in enumerate(zip(J[:-1], J[1:])):
        pane(G, R, s0 + (.006 if i else .002), s1 - (.006 if i < len(J) - 2 else .002), zs - .011, zt - .018, 0.0, "glass_balustrade", 3, (key, i))
    for s in J[1:-1]:                                                    # dark clamp profile in the glass joint
        vbar(F, R, [(s - .009, -.013), (s + .009, -.013), (s + .009, .013), (s - .009, .013)], zs - .010, zt - .020, rail, False, False)
    r = [(-.021, zt - .030), (-.010, zt - .030), (-.010, zt - .019), (.010, zt - .019), (.010, zt - .030), (.021, zt - .030), (.021, zt - .004), (.017, zt), (-.017, zt), (-.021, zt - .004)]
    hbar(F, R, 0, R.L, r, rail, *ends)
    return R


def downlight(K, x, y, z, node, r=.062, mat="led_warm", ring="alu_white"):
    """recessed downlight in a soffit at height z; the soffit needs a hole, see light_holes"""
    p, t = K.part(node), K.part(node.split("/")[0] + "/trim"); n = 20
    c = [(math.cos(2 * math.pi * i / n), math.sin(2 * math.pi * i / n)) for i in range(n)]
    p.flat(mat, [(x + r * .80 * a, y + r * .80 * b) for a, b in c], z=z + .006, up=False)
    for i in range(n):
        (a0, b0), (a1, b1) = c[i], c[(i + 1) % n]; q = lambda k, h, u, v: (x + k * u, y + k * v, h)
        t.quad(ring, q(r, z - .003, a1, b1), q(r, z - .003, a0, b0), q(r * .82, z - .003, a0, b0), q(r * .82, z - .003, a1, b1))
        t.quad(ring, q(r + .003, z + .002, a1, b1), q(r + .003, z + .002, a0, b0), q(r, z - .003, a0, b0), q(r, z - .003, a1, b1))
        t.quad("fac_gasket", q(r * .82, z - .003, a1, b1), q(r * .82, z - .003, a0, b0), q(r * .82, z + .007, a0, b0), q(r * .82, z + .007, a1, b1))


def light_holes(lights, r=.055):
    from shapely.geometry import Point
    from shapely.ops import unary_union
    return unary_union([Point(*q).buffer(r, quad_segs=5) for q in lights]) if len(lights) else None


# ------------------------------------------------------------------ polygons
def poly_diff(a, b):
    from shapely.geometry import Polygon
    from shapely.ops import unary_union
    A = Polygon(a).buffer(0); B = unary_union([Polygon(q).buffer(0) for q in b]) if b else None
    D = A.difference(B) if B is not None else A
    return [g for g in (D.geoms if hasattr(D, "geoms") else [D]) if g.area > 1e-4]


def flat_poly(p, mat, g, z, up=True, color=None, uv_rot=0.0, uv_org=(0, 0)):
    p.flat(mat, list(g.exterior.coords)[:-1], [list(h.coords)[:-1] for h in g.interiors], z, up, uv_rot, uv_org, color)


# ------------------------------------------------------------------ profiles swept along a plan polyline (mitred corners)
class Trail:
    """polyline in plan, outside on the right of the walking direction; x(i, end, d) = mitred point d behind the line"""
    def __init__(self, pts, closed=False):
        self.pts = [np.asarray(p[:2], float) for p in pts]; n = len(self.pts); self.closed = closed
        self.r = [Run((self.pts[i], self.pts[(i + 1) % n])) for i in range(n if closed else n - 1)]

    def end(self, i, hi, d):
        j = i + 1 if hi else i - 1; n = len(self.r)
        if not self.closed and not 0 <= j < n: return self.r[i].xy(self.r[i].L if hi else 0, d)
        A, B = (self.r[i], self.r[j % n]) if hi else (self.r[j % n], self.r[i])
        if abs(A.t[0] * B.t[1] - A.t[1] * B.t[0]) < 1e-6: return self.r[i].xy(self.r[i].L if hi else 0, d)
        return meet(A, d, B, d)


def butt(path, i, e=.0015):
    """copy of a Trail whose segment i runs on to the face of segment i + 1 instead of ending at the mitre (the next segment is a thin return)"""
    q = Trail(path.pts, path.closed); base = q.end
    q.end = lambda k, hi, d: meet(q.r[i], d, q.r[i + 1], e) if k == i and hi else base(k, hi, d)
    return q


def sweep(p, path, ring, mat, c0=True, c1=True, skip=(), color=None, cuts=None, gap=.006, back=None, mats=None, seg=None):
    """closed profile ring = [(d, z)…] along a Trail. cuts = panel length: open joints with a dark backing"""
    if not isinstance(path, Trail): path = Trail(path)
    r = orient(ring); n = len(r)
    for i, R in enumerate(path.r):
        if seg is not None and i not in seg: continue
        k = max(1, round(R.L / cuts)) if cuts else 1; ends = [(None if q == 0 else R.L * q / k + gap / 2, None if q == k - 1 else R.L * (q + 1) / k - gap / 2) for q in range(k)]
        for m, (sa, sb) in enumerate(ends):
            A = [path.end(i, False, d) if sa is None else R.xy(sa, d) for d, _ in r]; B = [path.end(i, True, d) if sb is None else R.xy(sb, d) for d, _ in r]; v = 0.0
            for e in range(n):
                q0, q1 = r[e], r[(e + 1) % n]; f = (e + 1) % n; w = math.hypot(q1[0] - q0[0], q1[1] - q0[1])
                if w > 1e-6 and not any(g(q0, q1) for g in skip):
                    u = lambda P: R.s_of(P); mm = next((x for g, x in (mats or ()) if g(q0, q1)), mat)
                    dn = q1[1] < q0[1]; va, vb = (v + w, v) if dn else (v, v + w)
                    p.quad(mm, (*A[e], q0[1]), (*A[f], q1[1]), (*B[f], q1[1]), (*B[e], q0[1]), [(u(A[e]), va), (u(A[f]), vb), (u(B[f]), vb), (u(B[e]), va)], color=color)
                v += w
            g, t = triangulate(r)
            first, last = sa is not None or (not path.closed and i == 0 and c0), sb is not None or (not path.closed and i == len(path.r) - 1 and c1)
            for on, s, sg in ((first, sa if sa is not None else 0, -1), (last, sb if sb is not None else R.L, 1)):
                if on: p.tris(mat, [R.P(s, a, b) for a, b in g], g, t if sg > 0 else t[:, ::-1], np.tile((*(R.t * sg), 0), (len(g), 1)), color)
            if seg is not None:                                          # mitred end next to a segment with another profile
                for on, X, sg in ((sa is None and not first and i - 1 not in seg, 0, -1), (sb is None and not last and i + 1 not in seg, 1, 1)):
                    if on:
                        q = [(*path.end(i, bool(X), a), b) for a, b in g]; m = path.end(i, bool(X), 1.0) - path.end(i, bool(X), 0.0); nn = np.array([-m[1], m[0]]) / np.linalg.norm(m); nn = nn if nn @ R.t * sg > 0 else -nn
                        p.tris(mat, q, g, t if sg > 0 else t[:, ::-1], np.tile((*nn, 0), (len(g), 1)), color)
        if cuts and k > 1:
            from shapely.geometry import Polygon as Pg
            g = Pg(r).buffer(-.010, join_style=2)
            for h in (g.geoms if hasattr(g, "geoms") else [g]):
                if h.is_empty: continue
                for q in range(1, k): hbar(p, R, R.L * q / k - gap / 2 - .001, R.L * q / k + gap / 2 + .001, list(h.exterior.coords)[:-1], "fac_joint", False, False)


def led_path(K, path, d, z, node, w=.11, proud=.012, c0=True, c1=True):
    if not isinstance(path, Trail): path = Trail(path)
    L, F = K.part(node), K.part(node.split("/")[0] + "/trim"); h = w / 2; back = lambda a, b: abs(a[0] - b[0]) < 1e-9 and a[0] > d
    sweep(L, path, [(d + .004, z - h), (d + .004, z + h), (d - proud + .003, z + h), (d - proud, z + h - .003), (d - proud, z - h + .003), (d - proud + .003, z - h)], "led_white", c0, c1, skip=[back])
    for a, b in ((z - h - .006, z - h), (z + h, z + h + .006)): sweep(F, path, [(d + .002, a), (d + .002, b), (d - proud - .002, b), (d - proud - .002, a)], "alu_silver", c0, c1, skip=[back])


def balustrade_path(K, pts, z, h, nodes, pitch=2.0, rail="alu_dark", joints=None, c0=True, c1=True, key="", shoe_h=.09, side=None):
    """frameless balustrade along a polyline: base channel, one glass pane per panel, dark joint clamps, slim top rail"""
    P = Trail(pts); G, F = K.part(nodes["glass"]), K.part(nodes["frames"]); zs = z + shoe_h; zt = z + h; hw, c = .034, .004
    sweep(F, P, [(-hw, z - .004), (hw, z - .004), (hw, zs - c), (hw - c, zs), (.014, zs), (.014, zs - .012), (-.014, zs - .012), (-.014, zs), (-hw + c, zs), (-hw, zs - c)], "alu_silver", c0, c1)
    for i, R in enumerate(P.r):
        js = [q for q in (joints[i] if joints and i < len(joints) and joints[i] else []) if .3 < q < R.L - .3]
        if not js: n = max(1, round(R.L / pitch)); js = [R.L * q / n for q in range(1, n)]
        J = [0.0, *sorted(js), R.L]; e0, e1 = (.02 if i else .002), (.02 if i < len(P.r) - 1 else .002)
        R.id = f"bal{key}{i}"
        for q, (a, b) in enumerate(zip(J[:-1], J[1:])): pane(G, R, a + (.006 if q else e0), b - (.006 if q < len(J) - 2 else e1), zs - .011, zt - .018, 0.0, "glass_balustrade", 3, (q,))
        for s in J[1:-1]: vbar(F, R, [(s - .009, -.013), (s + .009, -.013), (s + .009, .013), (s - .009, .013)], zs - .010, zt - .020, rail, False, False)
        for s in ([0.0] if i else []): vbar(F, R, [(s - .015, -.015), (s + .015, -.015), (s + .015, .015), (s - .015, .015)], zs - .010, zt - .020, rail, False, False)
    r = [(-.021, zt - .030), (-.010, zt - .030), (-.010, zt - .019), (.010, zt - .019), (.010, zt - .030), (.021, zt - .030), (.021, zt - .004), (.017, zt), (-.017, zt), (-.021, zt - .004)]
    sweep(F, P, r, rail, c0, c1)
