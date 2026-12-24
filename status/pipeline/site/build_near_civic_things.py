"""Single things of the civic plots: sheds, pergola, tanks, trailers, roof plant, fences with piers, boulders."""
import math
import numpy as np
from build_near_civic_lib import *
from build_near_civic_lib import _norm
from frames import en2b


def facing(d): return math.degrees(math.atan2(d[1], d[0])) - 90             # rot of an object whose front looks along d


def dish(p, x, y, z, r, az, el=35, mat="civ_white", pole=.5):
    """parabolic aerial on a short pole; az = direction in plan (degrees CCW from +x)"""
    a, e = math.radians(az), math.radians(el); f = np.array([math.cos(a) * math.cos(e), math.sin(a) * math.cos(e), math.sin(e)]); u = np.array([-math.sin(a), math.cos(a), 0]); v = np.cross(f, u); c = np.array([x, y, z + pole]); tube(p, [(x, y, z - .02), (x, y, z + pole)], .022, "steel_galv", 6); R = [(0, 0), (.6, .07), (1, .2)]; n = 14
    P = [[c + (u * math.cos(t) + v * math.sin(t)) * r * q + f * (h * r + .05) for t in np.linspace(0, 2 * math.pi, n + 1)] for q, h in R]
    for i in (0, 1):
        for j in range(n):
            q = [P[i][j], P[i][j + 1], P[i + 1][j + 1], P[i + 1][j]]
            if i == 0: q = [P[0][0], P[1][j + 1], P[1][j]][::-1]; p.tris(mat, q, [(0, 0)] * 3); p.tris(mat, [w - f * .012 for w in q[::-1]], [(0, 0)] * 3, color=(.8, .8, .8, 1))
            else: p.quad(mat, *q[::-1]) if np.cross(q[1] - q[0], q[2] - q[0]) @ f < 0 else p.quad(mat, *q); b = [w - f * .012 for w in q]; p.quad(mat, *(b if np.cross(q[1] - q[0], q[2] - q[0]) @ f < 0 else b[::-1]), color=(.8, .8, .8, 1))
    tube(p, [c + f * .06 - v * r * .9, c + f * r * .75], .009, "civ_white", 4); p.box((*(c + f * r * .78)[:2], (c + f * r * .78)[2] - .03), (.07, .07, .07), "civ_white")


def mast(p, x, y, z, h, r=.022, arms=0, stays=0, R=None):
    tube(p, [(x, y, z - .05), (x, y, z + h * .5)], r, "steel_galv", 6); tube(p, [(x, y, z + h * .5), (x, y, z + h)], r * .6, "steel_galv", 5); box_on(p, "steel_galv", x, y, z - .02, (.22, .22, .06))
    for i in range(arms): q = z + h * (.93 - .1 * i); a = .7 * i; p.beam((x - .35 * math.cos(a), y - .35 * math.sin(a), q), (x + .35 * math.cos(a), y + .35 * math.sin(a), q), .018, .018, "steel_galv")
    for i in range(stays): a = 2 * math.pi * i / stays + .4; tube(p, [(x, y, z + h * .72), (x + 1.6 * math.cos(a), y + 1.6 * math.sin(a), z + .02)], .004, "steel_galv", 3, caps=False)


def vent_box(p, x, y, z, w, h=.62, rot=0, mat="civ_white"):
    """roof ventilator: upstand, dark throat, sheet hood"""
    box_on(p, "roof_bitumen", x, y, z - .02, (w * .8, w * .8, h * .3), rot, 0, "xXyY", (.6, .6, .6, .7)); box_on(p, "metal_black", x, y, z + h * .28, (w * .72, w * .72, h * .32), rot, 0, "xXyY", (.8, .8, .8, .5)); p.box((x, y, z + h * .56), (w, w, h * .44), mat, rot, .012, "xXyYZz")


def gable_shed(p, q, z, h, rise, along, wall, roofm, over=.18, ridge="civ_white", door=None):
    """small shed on a quad q (CCW): ridge parallel to the plan direction `along`"""
    q = [np.asarray(v[:2], float) for v in ccw(q)]; e = [q[(i + 1) % 4] - q[i] for i in range(4)]; al = np.asarray(along, float) / np.hypot(*along); k = int(np.argmax([abs(_norm(v) @ al) for v in e[:2]])); q = q[k:] + q[:k]   # q0->q1 is an eave
    zg = min(feet(*v) for v in q); zt = z + h; col = [(.72, .72, .72, .55), (.72, .72, .72, .55), (1, 1, 1, 1), (1, 1, 1, 1)]
    for i in range(4): p.quad(wall, (*q[i], zg), (*q[(i + 1) % 4], zg), (*q[(i + 1) % 4], zt), (*q[i], zt), color=col)
    A, B = (q[1] + q[2]) / 2, (q[3] + q[0]) / 2                             # ridge ends
    for a, b, m in ((q[1], q[2], A), (q[3], q[0], B)): p.tris(wall, [(*a, zt), (*b, zt), (*m, zt + rise)], [(0, 0), (1, 0), (.5, .3)])
    d = _norm(A - B); A1, B1 = A + d * over, B - d * over
    for a, b in ((q[0], q[1]), (q[2], q[3])):
        o = _norm(np.array([(b - a)[1], -(b - a)[0]])); hw = np.hypot(*(a - B)) if np.hypot(*(a - B)) < np.hypot(*(a - A)) else np.hypot(*(a - A)); dz = rise / hw * over; s = 1 if (b - a) @ d > 0 else -1; a1, b1 = a - _norm(b - a) * over + o * over, b + _norm(b - a) * over + o * over; r0, r1 = (B1, A1) if s > 0 else (A1, B1)
        L = float(np.hypot(*(b1 - a1))); W = float(math.hypot(hw + over, rise)); P = [(*a1, zt - dz + .03), (*b1, zt - dz + .03), (*r1, zt + rise + .03), (*r0, zt + rise + .03)]; p.quad(roofm, *P, uv=[(0, 0), (L, 0), (L, W), (0, W)])
        p.quad(roofm, *[(v[0], v[1], v[2] - .035) for v in P[::-1]], color=(.5, .5, .5, .5)); p.quad(roofm, (*a1, zt - dz - .005), (*b1, zt - dz - .005), (*b1, zt - dz + .03), (*a1, zt - dz + .03)); [p.quad(roofm, *(w if k2 else w[::-1])) for k2, w in enumerate(([(P[0][0], P[0][1], P[0][2]), (P[3][0], P[3][1], P[3][2]), (P[3][0], P[3][1], P[3][2] - .035), (P[0][0], P[0][1], P[0][2] - .035)], [(P[1][0], P[1][1], P[1][2]), (P[2][0], P[2][1], P[2][2]), (P[2][0], P[2][1], P[2][2] - .035), (P[1][0], P[1][1], P[1][2] - .035)]))]
    if ridge: p.beam((*B1, zt + rise + .045), (*A1, zt + rise + .045), .26, .02, ridge)
    if door is not None: f = Face(q[door], q[(door + 1) % 4]); fbox(p, "door_steel", f, f.L / 2 - .45, f.L / 2 + .45, z + .02, z + min(2.0, h - .1), 0, .02, "FLRT"); fbox(p, "metal_black", f, f.L / 2 + .33, f.L / 2 + .37, z + .95, z + 1.1, .02, .05, "FLRTB")


def frame_posts(p, pts, z0s, zt, w, mat):
    for (x, y), z in zip(pts, z0s): p.box((x, y, z), (w, w, zt - z), mat, 0, .006, "xXyY")


def pergola(p, q, z, h, mat="civ_white"):
    q = [np.asarray(v[:2], float) for v in ccw(q)]; zt = z + h; [p.box((*v, feet(*v)), (.16, .16, zt - feet(*v)), mat, math.degrees(math.atan2(*(q[1] - q[0])[::-1])), .008, "xXyY") for v in q]
    for i in range(4): p.beam((*q[i], zt - .1), (*q[(i + 1) % 4], zt - .1), .2, .2, mat, bevel=.008)
    for t in (1 / 3, 2 / 3): p.beam((*lerp(q[0], q[1], t), zt - .09), (*lerp(q[3], q[2], t), zt - .09), .12, .14, mat); p.beam((*lerp(q[0], q[3], t), zt - .09), (*lerp(q[1], q[2], t), zt - .09), .12, .14, mat)
    c = sum(q) / 4; f = Face(q[0], q[1])                                    # two plank benches and a table under it
    for i, sg in ((0, 1), (2, -1)):
        g = Face(q[i], q[i + 1 if i < 3 else 0]); zb = gm.top_z(*g.xy(g.L / 2, -.7)); box_on(p, "wood_fence", *g.xy(g.L / 2, -.7), zb + .40, (g.L * .7, .4, .05), g.rot, 0, "xXyYZz"); [box_on(p, "steel_painted_dark", *g.xy(g.L * t, -.7), zb - .05, (.06, .36, .45), g.rot) for t in (.22, .78)]
    zb = gm.top_z(*c); box_on(p, "wood_fence", *c, zb + .7, (1.5, .75, .05), f.rot, 0, "xXyYZz"); [box_on(p, "steel_painted_dark", *f.xy(f.L / 2 + t, -np.hypot(*(q[2] - q[1])) / 2), zb - .05, (.06, .6, .75), f.rot) for t in (-.55, .55)]


def flat_canopy(p, q, z, h, mat, post="steel_galv", t=.06, w=.07, fall=.12, edge="civ_white"):
    """sheet roof on four posts, slight fall"""
    q = [np.asarray(v[:2], float) for v in ccw(q)]; hs = [z + h, z + h, z + h - fall, z + h - fall]; [p.box((*lerp(v, sum(q) / 4, .06), feet(*v)), (w, w, a - feet(*v)), post, 0, 0, "xXyY") for v, a in zip(q, hs)]; P = [(*v, a) for v, a in zip(q, hs)]; L, W = np.hypot(*(q[1] - q[0])), np.hypot(*(q[2] - q[1]))
    p.quad(mat, *[(x, y, a + t) for x, y, a in P], uv=[(0, 0), (0, L), (W, L), (W, 0)]); p.quad(mat, *P[::-1], uv=[(W, 0), (W, L), (0, L), (0, 0)], color=(.6, .6, .6, .6))
    for i in range(4): a, b = P[i], P[(i + 1) % 4]; p.quad(edge, a, b, (*b[:2], b[2] + t), (*a[:2], a[2] + t)); p.beam((*a[:2], a[2] - .05), (*b[:2], b[2] - .05), .05, .08, post)


def container(p, x, y, z, size, rot, mat, roofm=None, door=True):
    w, d, h = size; box_on(p, mat, x, y, z + .12, (w, d, h - .12), rot, .015, "xXyYZ"); c, s = math.cos(math.radians(rot)), math.sin(math.radians(rot)); T = lambda u, v: (x + u * c - v * s, y + u * s + v * c)
    for u in (-.4, .4):
        for v in (-.4, .4): a = T(u * w, v * d); box_on(p, "concrete_light", *a, feet(*a), (.25, .2, z + .12 - feet(*a)), rot, 0, "xXyY")
    p.box((x, y, z + h), (w + .1, d + .1, .05), roofm or mat, rot, 0, "xXyYZz")
    if door: f = Face(T(-w / 2, -d / 2), T(w / 2, -d / 2)); fbox(p, "door_steel", f, w * .15, w * .15 + .85, z + .14, z + min(2.05, h - .1), 0, .02, "FLRT")


def ibc(p, x, y, z, rot, R):
    """1000 l tank in a wire cage on a pallet"""
    box_on(p, "wood_fence", x, y, z, (1.18, .98, .13), rot, 0, "xXyYZ", (.8, .8, .8, .8)); box_on(p, "plastic_white", x, y, z + .14, (1.12, .92, .9), rot, .06, "xXyYZ", (.93, .94, .9, 1)); c, s = math.cos(math.radians(rot)), math.sin(math.radians(rot)); T = lambda u, v, h: (x + u * c - v * s, y + u * s + v * c, z + h)
    p.cyl(T(0, 0, 0)[:2], .11, z + 1.03, z + 1.1, "metal_black", seg=10, top="metal_black")
    for h in (.3, .55, .8, 1.02):
        r = [(-.59, -.49), (.59, -.49), (.59, .49), (-.59, .49)]
        for a, b in zip(r, r[1:] + r[:1]): p.beam(T(*a, h), T(*b, h), .016, .016, "steel_galv")
    for u in np.linspace(-.59, .59, 6): [p.beam(T(u, v, .12), T(u, v, 1.03), .014, .014, "steel_galv") for v in (-.49, .49)]
    for v in np.linspace(-.3, .3, 4): [p.beam(T(u, v, .12), T(u, v, 1.03), .014, .014, "steel_galv") for u in (-.59, .59)]


def trailer(p, x, y, z, rot, tarp="civ_red_tarp"):
    """single-axle trailer, tarpaulin box 1.4 x 2.4 m, draw bar to -y"""
    c, s = math.cos(math.radians(rot)), math.sin(math.radians(rot)); T = lambda u, v, h: (x + u * c - v * s, y + u * s + v * c, z + h); B = lambda m, u, v, h, sz, **k: box_on(p, m, *T(u, v, h), sz, rot, **k)
    B("steel_galv", 0, 0, .42, (1.42, 2.4, .3), bevel=.01); L, W, h0, h1 = 1.18, .69, .72, 1.5
    P = [(-W, -L), (W, -L), (W, L), (-W, L)]; Q = [(-W + .05, -L + .05), (W - .05, -L + .05), (W - .05, L - .05), (-W + .05, L - .05)]
    for i in range(4): j = (i + 1) % 4; p.quad(tarp, T(*P[i], h0), T(*P[j], h0), T(*Q[j], h1), T(*Q[i], h1), color=[(.8, .8, .8, .8), (.8, .8, .8, .8), (1, 1, 1, 1), (1, 1, 1, 1)])
    for a, b in ((-1, 0), (0, 1)):                                            # tarpaulin roof with a ridge
        U = (Q[0][0], 0) if a < 0 else (0, Q[1][0]); H = (h1, h1 + .14) if a < 0 else (h1 + .14, h1); p.quad(tarp, T(U[0], Q[0][1], H[0]), T(U[1], Q[0][1], H[1]), T(U[1], Q[2][1], H[1]), T(U[0], Q[2][1], H[0]))
    for v, d in ((Q[0][1], 1), (Q[2][1], -1)): t = [T(Q[0][0], v, h1), T(Q[1][0], v, h1), T(0, v, h1 + .14)]; p.tris(tarp, t if d > 0 else t[::-1], [(0, 0), (1, 0), (.5, .2)])
    for u in (-.8, .8):
        a, b = T(u - .09, .1, .3), T(u + .09, .1, .3); p.tube([a, b], .3, "tyre", 14); p.tube([lerp(np.array(a), np.array(b), -.03), lerp(np.array(a), np.array(b), 1.03)], .15, "steel_galv", 10); B("metal_black", u, .1, .62, (.24, .8, .04), faces="xXyYZz")
    p.beam(T(-.5, -1.2, .45), T(0, -2.1, .45), .06, .08, "steel_galv"); p.beam(T(.5, -1.2, .45), T(0, -2.1, .45), .06, .08, "steel_galv"); tube(p, [T(0, -1.9, .5), T(0, -1.9, -.02)], .03, "steel_galv", 6); p.beam(T(0, -2.1, .45), T(0, -2.35, .45), .07, .07, "metal_black")
    for u in (-.6, .6): B("taillight", u, 1.21, .5, (.16, .03, .1))


def big_bag(p, x, y, z, rot, R, s=1.0, top=.85):
    """white bulk bag, soft shape"""
    n = 12; lv = [(0, .36), (.12, .46), (.45, .5), (.75, .46), (top, .38), (top + .03, .2)]; a0 = math.radians(rot); V = []
    for h, r in lv:
        row = []
        for i in range(n): t = 2 * math.pi * i / n; q = r * (1 + .16 * abs(math.sin(2 * t)) ** 1.5) * R.uniform(.96, 1.04) * s; row.append((x + q * math.cos(t + a0), y + q * math.sin(t + a0), z - .03 + h * s * R.uniform(.98, 1.03)))
        V.append(row)
    P = [q for r in V for q in r]; I = []
    for i in range(len(lv) - 1):
        for j in range(n): k = (j + 1) % n; I += [[i * n + j, i * n + k, (i + 1) * n + k], [i * n + j, (i + 1) * n + k, (i + 1) * n + j]]
    P.append((x, y, z + (top - .08) * s)); c = len(P) - 1; I += [[(len(lv) - 1) * n + j, (len(lv) - 1) * n + (j + 1) % n, c] for j in range(n)]; smooth(p, "plastic_white", P, I, col=lambda q: (.92, .92, .88, .6 + .4 * clamp((q[2] - z) / .4)))
    for i in range(4): t = a0 + math.pi / 4 + i * math.pi / 2; b = (x + .42 * s * math.cos(t), y + .42 * s * math.sin(t)); p.beam((*b, z + top * s * .9), (x + .3 * s * math.cos(t + .2), y + .3 * s * math.sin(t + .2), z + (top + .16) * s), .06, .012, "civ_blue")


def smooth(p, mat, P, I, uv=None, col=None):
    P, I = np.asarray(P, float), np.asarray(I); N = np.zeros_like(P); fn = np.cross(P[I[:, 1]] - P[I[:, 0]], P[I[:, 2]] - P[I[:, 0]])
    for c in range(3): np.add.at(N, I[:, c], fn)
    p.tris(mat, P, P[:, :2] + P[:, 2:3] * .7 if uv is None else uv, I, _norm(N), None if col is None else np.array([col(q) for q in P]))


def boulder(p, x, y, z, size, rot, R, mat="civ_boulder"):
    """rough limestone block: chamfered box with shaken corners"""
    w, d, h = (s / 2 for s in size); c, s = math.cos(math.radians(rot)), math.sin(math.radians(rot)); V = []
    for sx in (-1, 1):
        for sy in (-1, 1):
            for sz in (-1, 1): V.append((sx * w * R.uniform(.78, 1), sy * d * R.uniform(.78, 1), sz * h * R.uniform(.8, 1)))
    V += [(sg * (w * R.uniform(1, 1.1)) if a == 0 else R.uniform(-.1, .1) * w, sg * (d * R.uniform(1, 1.12)) if a == 1 else R.uniform(-.1, .1) * d, sg * (h * R.uniform(1, 1.1)) if a == 2 else R.uniform(-.1, .1) * h) for a in range(3) for sg in (-1, 1)]
    from scipy.spatial import ConvexHull
    H = ConvexHull(V); V = np.array(V); T = H.simplices.copy(); m = V.mean(0)
    for i, t in enumerate(T):
        a, b, e = V[t]
        if np.cross(b - a, e - a) @ (a - m) < 0: T[i] = t[::-1]
    P = np.array([(x + q[0] * c - q[1] * s, y + q[0] * s + q[1] * c, z + h + q[2]) for q in V]); tn = R.uniform(.62, 1); hue = R.uniform(-.03, .14) if R.random() < .4 else R.uniform(-.03, .05)
    p.tris(mat, P[T].reshape(-1, 3), (P[T].reshape(-1, 3)[:, :2] + P[T].reshape(-1, 3)[:, 2:3] * .8), color=np.array([(tn, tn * (1 - hue * .5), tn * (1 - hue * 1.6), .45 + .55 * clamp((q[2] - z) / (1.2 * h))) for q in P[T].reshape(-1, 3)]))


# ---------------------------------------------------------------- fences and walls along a surveyed path
def resample(path, zs, step=None):
    q = [np.asarray(v, float) for v in path]; s = np.r_[0, np.cumsum([np.hypot(*(b - a)) for a, b in zip(q, q[1:])])]; return q, s, np.asarray(zs if zs is not None else [0] * len(q), float)


def at(q, s, zs, t):
    i = min(max(int(np.searchsorted(s, t, side="right")) - 1, 0), len(q) - 2); u = (t - s[i]) / max(s[i + 1] - s[i], 1e-9); return lerp(q[i], q[i + 1], u), lerp(zs[i], zs[i + 1], u)


def simplify(path, zs, tol=.12):
    """drop survey points that lie on a straight run (plan)"""
    from shapely.geometry import LineString
    L = LineString(path).simplify(tol); keep = [i for i, v in enumerate(path) if any(math.hypot(v[0] - c[0], v[1] - c[1]) < 1e-6 for c in L.coords)]; return [path[i] for i in keep], [zs[i] for i in keep]


def pickets(path, zs, asset="civic_picket", field=2.0, W=2.06, step=.0, skip=(), top=None):
    """instanced fence fields along a path: every straight run is divided into fields of about 2 m, each level, following the ground in steps"""
    path, zs = simplify(path, zs); n = 0
    for (a, b), (za, zb) in zip(zip(path, path[1:]), zip(zs, zs[1:])):
        f = Face(a, b); k = max(1, round(f.L / field))
        for i in range(k):
            s0, s1 = f.L * i / k, f.L * (i + 1) / k; m = f.xy((s0 + s1) / 2)
            if any(u[0] < s0 + (s1 - s0) / 2 < u[1] for u in skip): continue
            z = min(lerp(za, zb, s0 / f.L), lerp(za, zb, s1 / f.L)) if top is None else top; inst(asset, *m, z, f.rot, wd=(s1 - s0 + W - 2.0, .06)); n += 1
    return n


def plaster_wall(p, bid, path, zt, zb, t, mat, cap="civ_coping", ds=2.4, capw=.04, caph=.06, both=True, key=0.0):
    """wall along a path; zt, zb = top and foot per point"""
    q = [np.asarray(v, float) for v in path]; f0 = 0.0
    for side in ((1, -1) if both else (1,)):
        r = offset(q, side * t / 2, False)
        for i in range(len(q) - 1):
            a, b, za, zb_ = (i, i + 1, 0, 0) if side > 0 else (i + 1, i, 0, 0); f = Face(r[a], r[b]); n = max(1, round(f.L / ds)); B = Batch(p, mat)
            for k in range(n):
                s0, s1 = f.L * k / n, f.L * (k + 1) / n
                for u0, u1 in ((0, .12), (.12, .8), (.8, 1)):
                    P, C = [], []
                    for s, u in ((s0, u0), (s1, u0), (s1, u1), (s0, u1)):
                        lo, hi = lerp(zb[a], zb[b], s / f.L), lerp(zt[a], zt[b], s / f.L); z = lerp(lo, hi, u); g, ao = dirt(s + a * 3, z, lo + .3, hi, key + side, .74, .86); P.append(f.P(s, z)); C.append((g, g * .985, g * .95, ao))
                    B.add(P, [(s0, P[0][2]), (s1, P[1][2]), (s1, P[2][2]), (s0, P[3][2])], C)
            B.flush()
    for i, d in ((0, -1), (-1, 1)):
        e = _norm(q[1] - q[0]) if i == 0 else _norm(q[-1] - q[-2]); m = np.array([e[1], -e[0]]) * t / 2; a, b = (q[i] - m, q[i] + m) if d < 0 else (q[i] + m, q[i] - m); p.quad(mat, (*a, zb[i]), (*b, zb[i]), (*b, zt[i]), (*a, zt[i]))
    if cap: sweep(p, cap, q, [(t / 2 + capw, 0), (t / 2 + capw, caph), (-t / 2 - capw, caph), (-t / 2 - capw, 0)], False, z=list(zt)); w = t / 2 + capw
    pr = proxy(bid)
    for i in range(len(q) - 1):
        a, b = q[i], q[i + 1]; m = np.array([(b - a)[1], -(b - a)[0]]) / np.hypot(*(b - a)) * t / 2
        pr.quad(mat, (*(a + m), zb[i]), (*(b + m), zb[i + 1]), (*(b + m), zt[i + 1] + caph), (*(a + m), zt[i] + caph)); pr.quad(mat, (*(b - m), zb[i + 1]), (*(a - m), zb[i]), (*(a - m), zt[i] + caph), (*(b - m), zt[i + 1] + caph)); pr.quad(cap or mat, (*(a + m), zt[i] + caph), (*(b + m), zt[i + 1] + caph), (*(b - m), zt[i + 1] + caph), (*(a - m), zt[i] + caph))


def pier(p, bid, x, y, rot, w, d, zb, zt, mat, cap="civ_coping", stone=False, over=.03, h=.06):
    c, s = math.cos(math.radians(rot)), math.sin(math.radians(rot)); T = lambda u, v: (x + u * c - v * s, y + u * s + v * c); r = [T(-w / 2, -d / 2), T(w / 2, -d / 2), T(w / 2, d / 2), T(-w / 2, d / 2)]; zg = zb + .3
    for i in range(4):
        f = Face(r[i], r[(i + 1) % 4])
        if stone: stones(p, f, 0, f.L, zb, zt, ch=.28, ln=.45, zg=zg, key=f"pier{x:.1f}{i}")
        else: plain(p, mat, f, 0, f.L, zb, zt, zg=zg, k=x)
    p.box((x, y, zt), (w + 2 * over, d + 2 * over, h), cap, rot, .01, "xXyYZz"); pbox(bid, r, zb, zt + h, mat, cap)


def ribbed(p, mat, T, u0, u1, v0, v1, z, pitch=.3, h=.045, flat=.62, tint=(1, 1, 1), dirt_=.12, key=0.0, vs=3):
    """ribbed sheet roof as geometry: ribs run along v; T(u, v, z) -> B; z(u, v) = height of the sheet"""
    n = max(1, round((u1 - u0) / pitch)); w = (u1 - u0) / n; B = Batch(p, mat); up = None
    for i in range(n):
        a = u0 + i * w; prof = [(a, 0, .8), (a + w * flat, 0, .8), (a + w * (flat + .1), h, 1), (a + w * .9, h, 1), (a + w, 0, .8)]
        for (x0, h0, c0), (x1, h1, c1) in zip(prof, prof[1:]):
            for k in range(vs):
                va, vb = lerp(v0, v1, k / vs), lerp(v0, v1, (k + 1) / vs); q = [(x0, va, h0, c0), (x1, va, h1, c1), (x1, vb, h1, c1), (x0, vb, h0, c0)]; P = [T(u, v, z(u, v) + g) for u, v, g, _ in q]
                if up is None: up = np.cross(np.subtract(P[1], P[0]), np.subtract(P[2], P[0]))[2] > 0
                C = [(lambda t: (t * tint[0], t * tint[1], t * tint[2], c))((1 - dirt_ * (1 - clamp(wob(u * .8 + v * .5, key) * .8 + .2 * wob(v * 2.1, key + i)))) * (.93 + .07 * c)) for u, v, _, c in q]; uv = [(u, v) for u, v, _, _ in q]
                B.add(P if up else P[::-1], uv if up else uv[::-1], C if up else C[::-1])
    B.flush()


def trap(p, f, left, right, z0, top, ops=(), mat="civ_stone", ch=.3, ln=.6, d=0.0, zg=None, key="", var=.05, joint=.84, base=.8):
    """ashlar wall with leaning ends and a curved top: left(z), right(z) = limits in s, top(s) = upper edge"""
    zg = z0 if zg is None else zg; R = rng(key, f.L); zm = max(top(left(z0)), top(right(z0)), max(top(lerp(left(z0), right(z0), t)) for t in np.linspace(-.1, 1.1, 13))); n = max(1, round((zm - z0) / ch)); h = (zm - z0) / n; B = Batch(p, mat)
    for i in range(n):
        lo, hi = z0 + i * h, z0 + (i + 1) * h; a0, a1, b0, b1 = left(lo), left(hi), right(lo), right(hi); m0, m1 = max(a0, a1), min(b0, b1); X = [m0 + ln * R.uniform(.25, .9)]
        while X[-1] < m1 - ln * .4: X.append(X[-1] + ln * R.choice((.7, .9, 1, 1, 1.2, 1.4)))
        X = [x for x in X if x < m1 - .12]; E = [(a0, a1), *[(x, x) for x in X], (b0, b1)]; C = _cuts_(lo, hi, ops)
        for (x0, x1), (y0, y1) in zip(E, E[1:]):
            t = 1 - abs(R.gauss(0, var)) - (.1 if R.random() < .05 else 0); w = R.uniform(-1, 1); rgb = (t * (1 + .008 * w), t, t * (1 - .035 * w - .01))
            for c, e in zip(C, C[1:]):
                m = (c + e) / 2; L_ = lambda z: lerp(x0, x1, (z - lo) / h); R_ = lambda z: lerp(y0, y1, (z - lo) / h); iv = [(L_, R_)]
                for o in ops:
                    if o[2] < m < o[3]: iv = [q for A, Z_ in iv for q in ((A, (lambda z, Z_=Z_: min(Z_(z), o[0]))), ((lambda z, A=A: max(A(z), o[1])), Z_)) if q[1](m) - q[0](m) > .01]
                for A, Z_ in iv:
                    xa, xb = A(c), Z_(c); ta, tb = top(A(e)), top(Z_(e))
                    if max(ta, tb) <= c + .004: continue
                    ea, eb = min(e, max(ta, c)), min(e, max(tb, c)); xc, xd = Z_(eb), A(ea)
                    def col(s_, z): g, ao = dirt(s_, z, zg, top(s_), .3, base, .88); g *= joint + (1 - joint) * clamp((z - lo) / h) ** .7; return (rgb[0] * g, rgb[1] * g, rgb[2] * g * (.95 + .05 * g), ao)
                    B.add([f.P(xa, c, d), f.P(xb, c, d), f.P(xc, eb, d), f.P(xd, ea, d)], [(xa, c), (xb, c), (xc, eb), (xd, ea)], [col(xa, c), col(xb, c), col(xc, eb), col(xd, ea)])
    B.flush()


def _cuts_(lo, hi, ops):
    v = sorted({lo, hi, *[q for o in ops for q in (o[2], o[3]) if lo + .012 < q < hi - .012]}); return v
