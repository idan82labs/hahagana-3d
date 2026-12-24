"""Indoor plants (catalogue group "plant") -> status/assets/furniture/plant_*.glb (furniture frame: origin on the floor, front +y).   usage: python3 indoor.py [id …]"""
import sys
from kit import *
from outdoor import plant, rnd, seq, hemi, tint, perp, roll, PLANTS as OUTDOOR
import outdoor

OUT = ROOT / "assets/furniture"
PLANTS = {}
def iplant(id, *a, **k):
    def deco(f): PLANTS[id] = dict(f=f, name_en=a[0], name_he=a[1], size=a[2], **k); return f
    return deco


H = lambda a, z=0.0: np.array([math.cos(a), math.sin(a), z])


def pot(p, L, rt, rb, h, mat="planter_white", wall=.02, deep=.035, belly=.012, seed="pot"):
    """turned fibre-stone pot: recessed foot, lower edge rounded tangentially into the flared body, soft rim, hollow top with a pebble cover"""
    seg = (40, 20)[L]; t = ([0, .035, .10, .20, .34, .53, .76, .965, 1], [0, .15, .4, .7, 1])[L]; R = lambda q: rb + (rt - rb) * q + belly * np.sin(q * math.pi); z1 = h - .012; f, k = .015, ((rt - rb) + belly * math.pi) / (z1 - .02); k /= math.hypot(1, k); z0 = .008 + f * (1 - k); an = -math.degrees(math.asin(k))
    arc = lambda a: (rb - f * math.cos(math.radians(an)) + f * math.cos(math.radians(a)), .008 + f + f * math.sin(math.radians(a))); body = [(R(q), z0 + (z1 - z0) * q) for q in t]
    prof = [(rb - .030, .0), (rb - .030, .008), arc(-90), arc(-90 + (an + 90) * .4), arc(-90 + (an + 90) * .72)] + body + [(rt - .0015, h - .0055), (rt - .006, h - .0012), (rt - .010, h), (rt - wall + .007, h), (rt - wall + .003, h - .0015), (rt - wall, h - .006), (rt - wall - .003, h - deep - .02)]
    if L: prof = [(rb - f, .0), arc((an - 90) / 2)] + body + [(rt - .008, h), (rt - wall, h - .004), (rt - wall - .003, h - deep - .01)]
    top = h - deep; ri = rt - wall - .0015; p.lathe(mat, prof, seg, (0, 0, 0), 40, ao=lambda r, z: (1 - .42 * math.exp(-z / .055)) * (.55 if abs(r - ri) < .0032 and top - .03 < z < h - .004 else 1)); p.cover("pebbles", (0, 0, top), rt - wall + .001, (20, 12)[L], (3, 2)[L], .005, rnd(seed, "cover"), .92); return top


def pot_far(rt, rb, h, mat="planter_white", at=(0, 0, 0), seg=8):
    q = Plant("fol_indoor"); q.lathe(mat, [(rb, 0), (rt, h), (rt - .02, h)], seg, at, 40); q.cover("pebbles", (0, 0, h - .012), rt - .02, seg, 1, 0, rnd("pf"), .8); return q


@iplant("plant_ficus", "Fiddle-leaf fig", "פיקוס כינורי", (.8, .8, 1.8), pot=(.19, .155, .36))
def _(L):
    p = Plant("fol_indoor", (0, 0, 1.12), (.40, .40, .70), .18, hmax=1.8, wind=(0, .05)); top = pot(p, L, .19, .155, .36); r0 = rnd("fig"); T = np.array([(.006, 0, top - .02), (.012, .004, .52), (-.006, .012, .72), (-.016, .004, .92), (.004, -.006, 1.10), (.022, .002, 1.30), (.014, .012, 1.48), (.006, .010, 1.60)])
    from scipy.interpolate import CubicSpline
    sp = lambda K, n: CubicSpline(np.linspace(0, 1, len(K)), K)(np.linspace(0, 1, n)); main = sp(T, (15, 7)[L]); q, d = along(main, .56); b1 = curve(q, unit([.62, .28, .85]), .50, (-.35, -.10, .9), (7, 4)[L], .05, r0); q, d = along(main, .50); b2 = curve(q, unit([-.60, .40, .80]), .46, (.32, -.15, .9), (7, 4)[L], .05, r0); q, d = along(main, .64); b3 = curve(q, unit([-.05, -.72, .75]), .40, (.0, .40, .9), (6, 4)[L], .05, r0)
    for c, a, b in ((main, .0165, .0075), (b1, .0090, .0052), (b2, .0088, .0050), (b3, .0082, .0050)): p.tube("bark_fig", c, [a, (a + b) / 2 * .97, b], (9, 6)[L], bend=0, rep=.75, cap=True, ao=.85)
    S = [(main, .60, 1.0, 20), (b1, .22, 1.0, 13), (b2, .22, 1.0, 12), (b3, .22, 1.0, 11)]; k = 0
    for c, t0, t1, n in S:
        for j in range(n):
            k += 1; r = rnd("fig", k); f = j / (n - 1); q, d = along(c, t0 + (t1 - t0) * f); a = k * 2.39996 + r.normal() * .2; el = -.30 + 1.42 * f ** 1.3 + r.normal() * .20; g = unit(H(a) * math.cos(el) + UP * math.sin(el)); l = (.205 + .115 * math.sin(math.pi * min(1, .25 + .75 * (1 - f)))) * r.uniform(.88, 1.10); reach = np.linalg.norm((q + g * (l + .03))[:2]); l *= min(1, max(.62, (.41 - np.linalg.norm(q[:2])) / max(1e-3, reach - np.linalg.norm(q[:2])))) if reach > .41 else 1
            if L and j % 5 == 4: continue
            e = q + g * .030; p.tube("petiole", [q, (q + e) / 2 + UP * .002, e], [.0032, .0026], 3, bend=0, ao=.8); p.leaf(f"lyrata{k % 2}", e, g, UP * (1.05 - .6 * f) - H(a) * (.15 + .75 * f) + r.normal(size=3) * .16, l * (1, 1.06)[L], nx=(4, 2)[L], ny=(6, 3)[L], curl=r.uniform(.25, .95) * (1.25 - .7 * f), fold=r.uniform(.10, .30), cup=-.08, wave=r.uniform(.05, .11) if L == 0 else 0, waves=2.4, twist=r.normal() * .18, tint=tint(r, .74, 1, .06) * (np.array([1.0, 1, .86]) if f > .85 else 1), ph=r.random())
    occlude([p], .05, .55, .24, keep=.6, only=("fol_indoor",)); return p


@iplant("plant_monstera", "Monstera", "מונסטרה", (.9, .9, 1.1), pot=(.185, .15, .33))
def _(L):
    p = Plant("fol_indoor", (0, 0, .62), (.46, .46, .52), .15, hmax=1.1, wind=(0, .05)); top = pot(p, L, .185, .15, .33, seed="pm"); n = 18
    for i in range(n):
        r = rnd("mon", i); f = i / (n - 1); a = i * 2.39996 + r.normal() * .18; young = f > .93; b = H(a) * r.uniform(.015, .065) + UP * (top + .004); E = H(a) * (.255 - .20 * f ** 1.3 + r.normal() * .02) + UP * (top + .17 + .61 * f ** .85 + r.normal() * .02); K = b + UP * (E[2] - b[2]) * .72 + H(a) * .02; t = np.linspace(0, 1, (8, 4)[L])[:, None]; st = (1 - t) ** 2 * b + 2 * t * (1 - t) * K + t * t * E
        s = (.30 + .12 * math.sin(math.pi * (.12 + .70 * (1 - f)))) * r.uniform(.94, 1.06) * (.74 if young else 1); el = -.95 + .75 * f + r.normal() * .12 + (.35 if young else 0); aa = a + r.normal() * .28; dr = unit(H(aa) * math.cos(el) + UP * math.sin(el)); s = min(s, (.475 - np.linalg.norm(E[:2])) / max(.25, math.cos(el)) * 1.10)
        p.tube("petiole", st, [.0066, .0052, .0038], (7, 4)[L], bend=0, ph=r.random(), rep=.5); up = unit(UP * (.60 + .45 * f) + H(aa) * (.85 - .55 * f) + r.normal(size=3) * .12); p.leaf("monstera2" if young else f"monstera{i % 2}", E - dr * .004, dr, up, s, nx=(4, 2)[L], ny=(7, 3)[L], curl=r.uniform(.25, .75), fold=-r.uniform(.04, .20), cup=.13, wave=.04 if L == 0 else 0, waves=1.6, twist=r.normal() * .15, tint=tint(r, .74, 1, .05) * (np.array([1, 1, .82]) if young else 1), ph=r.random())
    occlude([p], .05, .55, .24, keep=.6, only=("fol_indoor",)); return p


def rosette(seed, count, radius, lean, length, sx=1.0, sy=1.0):
    """upright leaves in rings -> (x, y, outward lean, length, facing angle)"""
    r = rnd(seed, "ros"); o = []
    for q, n in enumerate(count):
        a0 = r.uniform(0, 6.283)
        for i in range(n): a = a0 + 2 * math.pi * (i + r.uniform(-.13, .13)) / n; R = radius[q] * r.uniform(.94, 1.06); o.append((R * math.cos(a) * sx, R * math.sin(a) * sy, lean[q] * r.uniform(.75, 1.25), length[q] * r.uniform(.90, 1.04), a))
    return o


@iplant("plant_snake", "Snake plant", "סנסיווריה", (.4, .4, .95), pot=(.165, .135, .30))
def _(L):
    p = Plant("fol_indoor", (0, 0, .58), (.18, .18, .42), .10, hmax=.95, wind=(0, .02)); top = pot(p, L, .165, .135, .30, seed="ps")
    for i, (x, y, e, l, face) in enumerate(rosette("snk", (3, 6, 9), (.018, .056, .100), (.03, .10, .235), (.655, .60, .47))):      # leaves stand in rings, face outwards and do not cut each other
        r = rnd("snk", i); d = unit(H(face) * e + UP + r.normal(size=3) * .012); l = min(l * r.uniform(.80, 1.04) + .02, (.975 - top) / d[2] * .995); p.leaf(f"snake{i % 3}", np.array([x, y, top - .022]), d, H(face + r.normal() * .16) * (1 if i % 2 else -1), l, nx=(4, 2)[L], ny=(9, 4)[L], curl=r.uniform(-.10, .10), fold=r.uniform(.22, .46), twist=r.normal() * .30, wave=.05 if L == 0 else 0, waves=1.3, wide=r.uniform(.88, 1.08), thick=.007 if L == 0 else 0, tint=tint(r, .82, 1, .03), ph=r.random())
    occlude([p], .035, .4, .22, keep=.6, only=("fol_indoor",)); return p


def frond(p, L, base, d, length, a, r, nl=15, wl=.036, ll=.34, droop=1.0, tnt=1, leafs=("kentia0", "kentia1"), t0=.26, vee=.35):
    """arching pinnate leaf with real leaflets"""
    h = H(a); ra = curve(base, d, length, h * .52 * droop - UP * .50 * droop, (10, 5)[L], .015, r); p.tube("petiole", ra, [.0062, .0040, .0016], (5, 3)[L], bend=0, rep=.5); T = tint(r, .74, 1, .05) * tnt; n = (nl, max(6, int(nl * .55)))[L]; ph = r.random()
    for j in range(n):
        t = t0 + (1 - t0 - .01) * (j / (n - 1)) ** .92; q, g = along(ra, t); F = frame(g, UP); e = (t - t0) / (1 - t0); s = ll * (math.sin(math.pi * (.20 + .74 * e)) ** .8) * r.uniform(.93, 1.07); op = 1.02 - .62 * e
        for sd in (-1, 1): dr = unit(g * math.cos(op) + F[:, 0] * sd * math.sin(op) + F[:, 2] * vee * (1 - .5 * e)); p.card(leafs[j % 2], q, dr, unit(F[:, 2] - F[:, 0] * sd * vee * .6 + r.normal(size=3) * .06), s / .52, (3, 2)[L], r.uniform(.45, .95) * droop, tint=T * r.uniform(.9, 1), ph=ph, wide=wl / .052 * (1, 1.7)[L] * .52 / s * (.55 + .45 * s / ll), bend=.10, ao=1)


@iplant("plant_palm", "Kentia palm", "דקל קנטיה", (1.1, 1.1, 2.0), pot=(.21, .17, .38))
def _(L):
    p = Plant("fol_indoor", (0, 0, 1.15), (.55, .55, .85), .15, hmax=2.0, wind=(0, .12)); top = pot(p, L, .21, .17, .38, seed="pk"); k = 0
    for i in range(5):
        r = rnd("ken", i); a = i * 2.39996 + .4; b = H(a) * r.uniform(.02, .075) + UP * (top - .01); c = curve(b, unit(H(a) * r.uniform(.05, .16) + UP), r.uniform(.16, .42), (0, 0, .5), (5, 3)[L], .02, r); p.tube("cane", c, [.0125, .0095], (8, 5)[L], bend=0, rep=.6, ao=.75); m = (3, 2, 2, 2, 2)[i]
        for j in range(m):
            k += 1; q, d = along(c, 1 - .08 * j); aa = a + j * 2.3 + r.normal() * .3; f = j / max(1, m - 1); e = .03 + .16 * f + .06 * r.random(); l = r.uniform(1.12, 1.42) * (1 - .16 * f); g = unit(H(aa) * e + UP); lim = 1.99 - q[2]; frond(p, L, q - d * .01, g, min(l, lim * 1.12), aa, r, 15, .036, .31, r.uniform(.75, 1.1))
        if i in (0, 2, 3): aa = a + 1.2 + i; q, d = along(c, .72); frond(p, L, q, unit(H(aa) * .42 + UP), r.uniform(.64, .76), aa, r, 12, .034, .25, 1.15)
        # rolled young spear
        q, d = along(c, 1); p.card("kentia0", q, unit(d + r.normal(size=3) * .06), H(a), .9, 1, .05, wide=.45, tint=(.9, 1, .75), ph=r.random(), ao=.9)
    occlude([p], .07, .45, .26, keep=.5, only=("fol_indoor",)); return p


def vines(p, L, starts, seed, n_node, leafsize, path, tnt=(.76, 1.0), grid=((4, 4), (2, 3)), fine=True):
    """pothos vines: path(i, r) -> polyline; heart-shaped leaves at every node on a short petiole"""
    for i in range(starts):
        r = rnd(seed, i); pts = path(i, r); p.tube("petiole", pts[::(1, 2)[L]], [.0025, .0017], 4 if fine and L == 0 else 3, bend=0, rep=.4, ph=i * .37)
        for j in range(n_node):
            t = (j + .6) / n_node; q, d = along(pts, t); sd = 1 if j % 2 else -1; o = q[:2] - p.c[:2]; o = np.r_[unit(np.r_[o, 1e-6])[:2], 0]; F = frame(d, UP + o * .7); up = unit(UP * .8 + o * .75 + r.normal(size=3) * .22); dr = unit(d * r.uniform(.25, .9) + F[:, 0] * sd * r.uniform(.4, 1.0) + F[:, 2] * .25); e = q + unit(F[:, 0] * sd * .6 + up * .8 + d * .3) * r.uniform(.022, .042); s = leafsize * r.uniform(.78, 1.12) * (1 - .42 * t ** 3); s_ = s
            if L and (i * 7 + j) % 3 == 2: continue
            p.tube("petiole", [q, (q + e) / 2 + UP * .003, e] if fine and L == 0 else [q, e], [.0017, .0014], 3, bend=0, ao=.8); p.leaf(f"pothos{(i + j) % 3}", e, dr, up, s_ * (1, 1.15)[L], nx=grid[L][0], ny=grid[L][1], curl=r.uniform(.35, .95), fold=-r.uniform(.05, .22), cup=.16, twist=r.normal() * .2, tint=tint(r, *tnt, .05), ph=r.random())


@iplant("plant_pothos", "Pothos", "פוטוס", (.45, .45, .4), pot=(.092, .074, .150), note="stands on shelves, cabinets and desks (origin = underside of the pot, ceramic_white); leaves, stems and pebbles use atlas_low")
def _(L):
    p = Plant("fol_indoor", (0, 0, .14), (.21, .21, .22), .15, hmax=.4, wind=(0, .03)); top = pot(p, L, .092, .074, .150, mat="ceramic_white", wall=.008, deep=.018, belly=.006, seed="pp")
    def path(i, r):
        a = i * 2.39996 + .3; short = i % 3 == 0; b = H(a) * .035 + UP * top; rim = H(a) * .097 + UP * (.168 + .02 * r.random())
        if short: q = H(a + r.normal() * .3) * r.uniform(.06, .12); return curve(b, unit(q * 4 + UP), r.uniform(.13, .20), H(a) * .7 - UP * .2, 7, .05, r)
        z = r.uniform(.022, .05); e = H(a + r.normal() * .25) * r.uniform(.150, .185); K = np.array([b, (b + rim) / 2 + UP * .015, rim, H(a) * .118 + UP * .13, H(a) * .130 + UP * .075, e * .92 + UP * (z + .012), e * 1.0 + UP * z]); from scipy.interpolate import CubicSpline; return CubicSpline(np.linspace(0, 1, 7), K)(np.linspace(0, 1, 10))
    vines(p, L, 13, "poth", 6, .088, path)
    for m in p.m["fol_indoor"].P: m[:, 2] = np.maximum(m[:, 2], .003)
    occlude([p], .025, .5, .26, keep=.6, only=("fol_indoor",)); return p


def trough(p, L, w, d, h, r=.035, wall=.022, deep=.04, mat="planter_white"):
    """box planter with rounded corners, chamfered rim, shadow gap at the floor"""
    def loop(o, z, k):
        a = []; R = max(r - o, .002); X, Y = w / 2 - o, d / 2 - o
        for sx, sy, a0 in ((1, 1, 0), (-1, 1, 90), (-1, -1, 180), (1, -1, 270)):
            for j in range(k + 1): t = math.radians(a0 + 90 * j / k); a.append((sx * (X - R) + R * math.cos(t), sy * (Y - R) + R * math.sin(t), math.cos(t), math.sin(t)))
        a.append(a[0]); a = np.array(a); return np.c_[a[:, :2], np.full(len(a), z)], np.c_[a[:, 2:], np.zeros(len(a))]
    prof = [(.0, .020), (.0, h - .006), (.0018, h - .0018), (.006, h), (wall - .006, h), (wall - .0018, h - .0018), (wall, h - .006), (wall, h - deep - .02)] if L == 0 else [(0, .02), (0, h - .003), (.003, h), (wall - .003, h), (wall, h - .003), (wall, h - deep - .01)]; k = (5, 2)[L]; prev = None; m = p.mesh(mat); nz = [0]
    for i in range(len(prof) - 1):
        (o0, z0), (o1, z1) = prof[i], prof[i + 1]; A, n0 = loop(o0, z0, k); B, _ = loop(o1, z1, k); do, dz = o1 - o0, z1 - z0; l = math.hypot(do, dz); N = n0 * (dz / l) + UP * (do / l); u = np.r_[0, np.cumsum(np.linalg.norm(np.diff(A[:, :2], axis=0), axis=1))]; n = len(A); inside = o0 >= wall - 1e-6; ao = lambda z: (.55 if inside else 1) * (.6 + .4 * min(1, z / .06)); V = np.r_[A, B]; U = np.r_[np.c_[u, A[:, 2]], np.c_[u, B[:, 2]]] if abs(dz) > abs(do) else V[:, :2]; F = [t for j in range(n - 1) for t in ((j, j + 1, n + j + 1), (j, n + j + 1, n + j))]; m.add(V, np.r_[N, N], U, np.c_[np.ones((2 * n, 3)), np.r_[np.full(n, ao(z0)), np.full(n, ao(z1))]], (0, 0), F)
    A, n0 = loop(.018, 0, 2); B, _ = loop(.018, .021, 2); n = len(A); p.mesh("plastic_black").add(np.r_[A, B], np.r_[n0, n0], np.r_[A[:, :2], B[:, :2]], (1, 1, 1, .5), (0, 0), [t for j in range(n - 1) for t in ((j, j + 1, n + j + 1), (j, n + j + 1, n + j))]); A, _ = loop(.0, .020, k); c = np.array([[0, 0, .020]]); n = len(A); p.mesh(mat).add(np.r_[A, c], np.tile(-UP, (n + 1, 1)), np.r_[A[:, :2], c[:, :2]], (1, 1, 1, .3), (0, 0), [(j + 1, j, n) for j in range(n - 1)])
    p.cover_box("pebbles", w / 2 - wall + .001, d / 2 - wall + .001, h - deep, 3, .004, rnd("tr"), .92); return h - deep


@iplant("plant_trough", "Planter trough", "אדנית", (1.2, .35, 1.1), stretch="w")
def _(L):
    p = Plant("fol_indoor", (0, 0, .62), (.60, .20, .46), .12, hmax=1.1, wind=(0, .02)); z = trough(p, L, 1.2, .35, .45)
    for g in range(9):
        rc = rnd("trc", g); xc, yc = -.485 + .97 * g / 8 + rc.normal() * .010, rc.uniform(-.030, .030); hg = rc.uniform(.84, 1.03)
        for i, (x, y, e, l, face) in enumerate(rosette(f"trs{g}", (3, 7), (.014, .050), (.03, .16), (.66, .54), 1.15, .95)):
            r = rnd("trs", g, i); d = unit(H(face) * e * np.array([1, .6, 1]) + UP + r.normal(size=3) * .012); l = min(l * hg * r.uniform(.76, 1.04) + .02, (1.115 - z) / d[2] * .985); p.leaf(f"snake{(i + g) % 3}", (xc + x, yc + y, z - .020), d, H(face + r.normal() * .16) * (1 if i % 2 else -1), l, nx=(2, 1)[L], ny=(7, 3)[L], curl=r.uniform(-.10, .10), fold=r.uniform(.25, .50), twist=r.normal() * .32, wide=r.uniform(.90, 1.14), wave=.04 if L == 0 else 0, waves=1.3, tint=tint(r, .82, 1, .03), ph=r.random())
    def path(i, r):
        x = -.53 + 1.06 * (i + .5) / 20; s = 1 if i % 2 else -1; b = np.array([x, s * .06, z]); return curve(b, unit([r.normal() * .5, s * .55, .9]), r.uniform(.15, .22), (r.normal() * .3, s * .55, -1.35), 7, .05, r)
    c0 = p.c.copy(); vines(p, L, 20, "trv", 5, .100, path, grid=((2, 3), (2, 2)), fine=False); p.c = c0
    occlude([p], .04, .5, .24, keep=.6, only=("fol_indoor",)); return p


def far_with_pot(id, make, **k):
    def f(lod0):
        from lod2 import mound
        q = make(); m = mound(id, PLANTS[id], lod0, body=False, **k); m.wind = (0, 0); return [q, m]
    return f


def far_trough(lod0):
    from views import HEAD
    q = Plant("fol_indoor"); X, Y, H1 = .6, .175, .45
    for s, n in ((np.array([(-X, -Y), (X, -Y)]), (0, -1, 0)), (np.array([(X, -Y), (X, Y)]), (1, 0, 0)), (np.array([(X, Y), (-X, Y)]), (0, 1, 0)), (np.array([(-X, Y), (-X, -Y)]), (-1, 0, 0))): V = np.array([(*s[0], .0), (*s[1], .0), (*s[1], H1), (*s[0], H1)]); q.mesh("planter_white").add(V, np.tile(n, (4, 1)).astype(float), np.c_[V[:, :2] @ np.abs(np.array([n[1], n[0]])), V[:, 2]], np.c_[np.ones((4, 3)), [.6, .6, 1, 1]], (0, 0), [(0, 1, 2), (0, 2, 3)])
    m = Plant("fol_indoor", (0, 0, .6), (.7, .25, .5), .5, hmax=1.1, wind=(0, .02))
    for i, (y, s) in enumerate(((-.05, 0), (.05, 0))): p = "plant_trough_s0"; m.card(p, (0, y, 0), UP, (0, -1 if i == 0 else 1, 0), 1.0, 3, cols=2, ao=.85, tint=(HEAD,) * 3)
    m.card("plant_trough_s1", (0, 0, 0), UP, (1, 0, 0), 1.0, 2, ao=.85, tint=(HEAD,) * 3); m.card("plant_trough_s1", (.3, 0, 0), UP, (1, 0, 0), 1.0, 2, ao=.85, tint=(HEAD,) * 3); m.card("plant_trough_s1", (-.3, 0, 0), UP, (1, 0, 0), 1.0, 2, ao=.85, tint=(HEAD,) * 3); return [q, m]


for id, (rt, rb, h) in {k: d["pot"] for k, d in PLANTS.items() if "pot" in d}.items(): PLANTS[id]["far"] = far_with_pot(id, lambda rt=rt, rb=rb, h=h, mat="ceramic_white" if id == "plant_pothos" else "planter_white": pot_far(rt, rb, h, mat), n=3, k=2 if id != "plant_palm" else 3)
PLANTS["plant_trough"]["far"] = far_trough


def build(ids=None):
    outdoor.OUT = OUT; outdoor.PLANTS = PLANTS; return outdoor.build(ids)


if __name__ == "__main__": build(sys.argv[1:])
