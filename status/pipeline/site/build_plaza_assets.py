"""Street furniture that only the plaza needs -> assets/street/plaza_*.glb (origin = centre of the foot, z up in B, front = +y; nodes LOD0/LOD1/LOD2)

    python3 status/pipeline/site/build_plaza_assets.py [name …]

parasol_ring   navy and white rings, octagonal, d 2.9 (N corner)            parasol_dark  anthracite, d 2.6 (rear cafe)
lantern        post with a four-sided lantern head, h 3.8 (Bar-Yehuda)      spot          low garden light with an opal dome
uplight        ground light flush with soil or paving                       box           wooden flower box .66 x .45 x .36
table_round    round wooden top d 1.0 on one column (p13)                    chair_wood    wooden chair with a curved back (p13)
bench          hardwood slats on steel, 1.8 m                                block         concrete seat 2.6 m (rear lawn, p10)
set_a, set_b   cups, menu card, sugar bowl for a café table
mound_red, mound_orange   low shrubs closed with flowers
bin            litter bin                                                    hoop          stainless bike stand
pot_tall       dark cylinder d .36, h .9                                     pot_tree      dark pot with a stem and a ring of tiny lamps for a clipped crown
"""
import json, struct, sys

from build_plaza_lib import *                                                  # noqa: F401,F403


def lathe(p, mat, prof, seg, c=(0, 0), color=None, smooth_deg=40):
    """surface of revolution; prof = [(r, z)…] from bottom to top, outside on the right"""
    P = np.array(prof, float); n = len(P); d = np.diff(P, axis=0); l = np.hypot(d[:, 0], d[:, 1]); f = np.stack([d[:, 1], -d[:, 0]], 1) / np.maximum(l, 1e-9)[:, None]; cs = math.cos(math.radians(smooth_deg)); a = np.linspace(0, 2 * np.pi, seg + 1); u = np.r_[0, np.cumsum(l)]
    for i in range(n - 1):
        if l[i] < 1e-7: continue
        na = f[i] + f[i - 1] if i and f[i] @ f[i - 1] > cs else f[i]; nb = f[i] + f[i + 1] if i < n - 2 and f[i] @ f[i + 1] > cs else f[i]; na, nb = na / np.hypot(*na), nb / np.hypot(*nb); V, N, U = [], [], []
        for (r, z), m, w in ((P[i], na, u[i]), (P[i + 1], nb, u[i + 1])):
            V.append(np.c_[c[0] + r * np.cos(a), c[1] + r * np.sin(a), np.full(seg + 1, z)]); N.append(np.c_[m[0] * np.cos(a), m[0] * np.sin(a), np.full(seg + 1, m[1])]); U.append(np.c_[a * max(P[i][0], P[i + 1][0]), np.full(seg + 1, w)])
        k = seg + 1; I = []
        for j in range(seg):
            if P[i][0] > 1e-6: I.append([j, j + 1, k + j + 1])
            if P[i + 1][0] > 1e-6: I.append([j, k + j + 1, k + j])
        p.tris(mat, np.concatenate(V), np.concatenate(U), I, np.concatenate(N), color)


def plank(p, c, size, mat, rot=0.0, bevel=0.0, faces="xXyYzZ", key=0):
    """box of wood, the grain runs along its first dimension; key shifts the pattern"""
    n = len(p.b[mat]["uv"]); p.box(c, size, mat, rot=rot, bevel=bevel, faces=faces); B = p.b[mat]["uv"]; a, b = rnd("grain", key), rnd("niarg", key)
    for i in range(n, len(B)): B[i] = np.c_[B[i][:, 1] + a, B[i][:, 0] + b]


# ------------------------------------------------------------------ parasols
def parasol(K, R, tip, rim, bands, pole, rib, base):
    """octagonal canopy with slack cloth between the ribs; bands = [(from, to, material)…] in fractions of the radius"""
    for lod, (na, nr, seg) in enumerate(((5, 3, 14), (2, 1, 8), (1, 1, 4))):
        p = K.part(f"LOD{lod}"); zc = lambda t: tip - .075 - (tip - .075 - rim) * (.86 * t + .14 * t * t)                                  # height along a rib
        def pt(k, a, t):                                                       # k = panel, a = 0..1 across it, t = 0..1 outwards; the hem is slightly hollow, the cloth sags between the ribs
            A, B = 2 * math.pi * k / 8, 2 * math.pi * (k + 1) / 8; h = 4 * a * (1 - a); q = (1 - a) * np.array([math.cos(A), math.sin(A)]) + a * np.array([math.cos(B), math.sin(B)]); r = R * t * (1 - .035 * h * t); return np.array([*(q * r), zc(t) - .055 * h * t * (1.15 - .5 * t)])
        for k in range(8):
            for f0, f1, m in bands:
                m = m if lod < 2 or len(bands) < 3 else m; g = nr if f1 - f0 > .3 else max(1, nr - 1)
                T = np.linspace(max(f0, .055), f1, g + 1); X = np.array([[pt(k, a, t) for a in np.linspace(0, 1, na + 1)] for t in T]); e = .01
                N = np.array([[np.cross(pt(k, min(a + e, 1), t) - pt(k, max(a - e, 0), t), pt(k, a, t + e) - pt(k, a, t - e)) for a in np.linspace(0, 1, na + 1)] for t in T]); N /= np.linalg.norm(N, axis=2, keepdims=True); N = N * np.sign(N[..., 2:3])
                I = []; w = na + 1
                for i in range(g):
                    for j in range(na): I += [[i * w + j, (i + 1) * w + j, (i + 1) * w + j + 1], [i * w + j, (i + 1) * w + j + 1, i * w + j + 1]]
                uv = np.array([[(R * t * (a - .5) * .77, R * t) for a in np.linspace(0, 1, na + 1)] for t in T]); ao = np.array([[(1, 1, 1, lerp(.82, 1, min(1, 6 * min(a, 1 - a)))) for a in np.linspace(0, 1, na + 1)] for t in T])
                p.tris(m, X.reshape(-1, 3), uv.reshape(-1, 2), I, N.reshape(-1, 3), ao.reshape(-1, 4))
            top, m = bands[-1][1], bands[-1][2]; c = [pt(k, a, 1.0) for a in np.linspace(0, 1, na + 1)]                                        # valance
            for j in range(na):
                dz = [.13 + .018 * math.sin(math.pi * (j + q) / na * 2) ** 2 for q in (0, 1)]; a, b = c[j], c[j + 1]; p.quad(m, (*a[:2], a[2] - dz[0]), (*b[:2], b[2] - dz[1]), tuple(b), tuple(a), uv=[(j * .2, -.13), (j * .2 + .2, -.13), (j * .2 + .2, 0), (j * .2, 0)])
        for k in range(8 if lod < 2 else 0):                                   # ribs and struts
            A = 2 * math.pi * k / 8; d = np.array([math.cos(A), math.sin(A)]); at = lambda t, o=0: (*(d * R * t), zc(t) - .018 - o)
            for t0, t1 in ((.03, .5), (.5, .985)): p.beam(at(t0), at(t1), .018, .022, rib)
            p.beam((*(d * .045), rim - .28), at(.47, .01), .014, .018, rib)
        s = seg; zb = .05 if base else 0
        if lod < 2:
            lathe(p, bands[0][2], [(.20, tip - .115), (.12, tip - .055), (.035, tip - .012)], 8 if lod else 16)                               # vent cap
            lathe(p, pole, [(.024, zb), (.024, tip - .06)], s); lathe(p, "steel_brushed", [(.024, rim - .33), (.047, rim - .33), (.052, rim - .325), (.052, rim - .25), (.047, rim - .245), (.024, rim - .245)], s); lathe(p, "steel_brushed", [(.026, tip - .03), (.026, tip - .008), (.016, tip + .02), (0, tip + .03)], s)
            lathe(p, "steel_brushed", [(.024, 1.04), (.030, 1.045), (.030, 1.11), (.024, 1.115)], s)
        else: p.box((0, 0, zb), (.045, .045, tip - .1 - zb), pole, faces="xXyY")
        n = 28 if lod == 0 else 12 if lod == 1 else 6                                                                                    # round base weight and its sleeve
        lathe(p, base, [(.29, 0), (.30, .008), (.30, .042), (.288, .055), (.06, .060), (.04, .075), (.04, .30), (.034, .305), (.024, .305)], n)


def parasol_ring(K): parasol(K, 1.45, 2.66, 2.24, [(0, .16, "umbrella_white"), (.16, .42, "pla_cloth_navy"), (.42, .56, "umbrella_white"), (.56, .82, "pla_cloth_navy"), (.82, .92, "umbrella_white"), (.92, 1.0, "pla_cloth_navy")], "alu_white", "alu_white", "granite_steps")
def parasol_dark(K): parasol(K, 1.32, 2.56, 2.20, [(0, .5, "pla_cloth_anthracite"), (.5, 1.0, "pla_cloth_anthracite")], "steel_painted_dark", "steel_painted_dark", "granite_steps")


# ------------------------------------------------------------------ lamps
def lantern(K):
    B, H = "steel_painted_dark", 3.80
    for lod, s in enumerate((20, 10, 5)):
        p = K.part(f"LOD{lod}"); z0 = 3.10
        shaft = [(.115, 0), (.115, .03), (.100, .045), (.100, .34), (.086, .37), (.092, .385), (.092, .405), (.070, .44), (.056, .60), (.050, .62), (.054, .635), (.054, .655), (.046, .67), (.036, 2.86), (.044, 2.875), (.052, 2.89), (.052, 2.91), (.040, 2.93), (.034, 2.99), (.060, 3.02), (.105, 3.045), (.112, 3.055), (.112, 3.07), (0, 3.07)]
        if lod == 1: shaft = [(.115, 0), (.100, .045), (.100, .35), (.092, .40), (.056, .60), (.046, .67), (.036, 2.86), (.052, 2.90), (.034, 2.99), (.112, 3.06), (0, 3.07)]
        if lod == 2: shaft = [(.10, 0), (.10, .40), (.045, .60), (.036, 2.95), (.11, 3.06), (0, 3.07)]
        lathe(p, B, shaft, s)
        if lod == 0:
            for a in range(4): q = math.pi / 4 + a * math.pi / 2; p.box((.085 * math.cos(q) * 1.6, .085 * math.sin(q) * 1.6, 0), (.05, .05, .018), "steel_galv", rot=45 + 90 * a, bevel=.004)
        a0, a1, zt = .115, .185, 3.50; C = [(-1, -1), (1, -1), (1, 1), (-1, 1)]                                                          # tapering glass body
        for i in range(4):
            (x0, y0), (x1, y1) = C[i], C[(i + 1) % 4]; e = .010
            g = [(x0 * a0, y0 * a0, z0), (x1 * a0, y1 * a0, z0), (x1 * a1, y1 * a1, zt), (x0 * a1, y0 * a1, zt)]; p.quad("pla_lantern_glass", *[tuple(np.array(v) * (1 - e * 3, 1 - e * 3, 1)) for v in g])
            if lod < 2: p.beam(g[0], g[3], .018, .018, B, up=(x0, y0, 0)); p.beam(g[3], g[2], .026, .030, B); p.beam(g[0], g[1], .022, .022, B)
            if lod == 0: m0 = lerp(np.array(g[0]), np.array(g[1]), .5); m1 = lerp(np.array(g[3]), np.array(g[2]), .5); p.beam(m0, m1, .008, .010, B)
        roof = [(.235, 3.505), (.245, 3.515), (.245, 3.528), (.13, 3.615), (.10, 3.625), (.10, 3.665), (.075, 3.69), (.03, 3.705), (.018, 3.72), (.030, 3.735), (.034, 3.75), (.026, 3.775), (0, H)] if lod == 0 else [(.24, 3.505), (.245, 3.528), (.12, 3.62), (.09, 3.67), (.02, 3.71), (.03, 3.75), (0, H)] if lod == 1 else [(.245, 3.51), (.10, 3.64), (0, H)]
        p.quad(B, (-.235, .235, 3.5035), (.235, .235, 3.5035), (.235, -.235, 3.5035), (-.235, -.235, 3.5035)); hip(p, B, roof)


def hip(p, mat, prof):
    """square roof: prof = [(half width, z)…] from the eaves to the tip"""
    C = [(-1, -1), (1, -1), (1, 1), (-1, 1)]; u = 0
    for (a, z0), (b, z1) in zip(prof, prof[1:]):
        l = math.hypot(a - b, z1 - z0)
        for i in range(4):
            (x0, y0), (x1, y1) = C[i], C[(i + 1) % 4]
            if b > 1e-6: p.quad(mat, (x0 * a, y0 * a, z0), (x1 * a, y1 * a, z0), (x1 * b, y1 * b, z1), (x0 * b, y0 * b, z1), uv=[(0, u), (2 * a, u), (2 * a, u + l), (0, u + l)])
            else: p.tris(mat, [(x0 * a, y0 * a, z0), (x1 * a, y1 * a, z0), (0, 0, z1)], [(0, u), (2 * a, u), (a, u + l)])
        u += l


def spot(K):
    for lod, s in enumerate((18, 10, 5)):
        p = K.part(f"LOD{lod}"); lathe(p, "steel_painted_dark", [(.030, -.05), (.030, .012), (.011, .02), (.011, .40), (.030, .412), (.034, .42), (0, .421)], s)
        lathe(p, "pla_garden_lens", [(.026, .421), (.0265, .445), (.020, .458)], s); lathe(p, "steel_painted_dark", [(.030, .458), (.046, .462), (.048, .468), (.036, .484), (0, .492)] if lod < 2 else [(.046, .458), (0, .49)], s)
        p.tris("steel_painted_dark", [(.046 * math.cos(2 * math.pi * i / s), .046 * math.sin(2 * math.pi * i / s), .4615) for i in range(s)], [(0, 0)] * s, [[0, i + 1, i] for i in range(1, s - 1)], np.tile((0, 0, -1.0), (s, 1)))


def uplight(K):
    for lod, s in enumerate((28, 14, 6)):
        p = K.part(f"LOD{lod}"); lathe(p, "handrail_steel", [(.098, -.06), (.098, .004), (.095, .007), (.074, .007), (.072, .004)] if lod == 0 else [(.098, -.03), (.096, .006), (.072, .006)], s); lathe(p, "pla_uplight_lens", [(.072, .003), (0, .003)], s)
        if lod == 0:
            for i in range(3): a = 2 * math.pi * i / 3 + .5; lathe(p, "steel_galv", [(.0055, .007), (.0055, .0095), (.004, .0105), (0, .0105)], 8, c=(.085 * math.cos(a), .085 * math.sin(a)))


# ------------------------------------------------------------------ pots
def box_(K):
    W, D, H = .66, .45, .36; t = .024; m = "pla_wood_box"
    for lod in range(3):
        p = K.part(f"LOD{lod}"); n = 4; hb = (H - .03) / n; bv = .004 if lod == 0 else 0
        for i in range(n if lod < 2 else 1):
            z, h = (.03 + i * hb, hb - .006) if lod < 2 else (.03, H - .03); c = lerp(.86, 1.06, rnd("bx", i)); p.color = (c, c, c, 1)
            for s in (-1, 1): plank(p, (0, s * (D / 2 - t / 2), z), (W, t, h), m, bevel=bv, key=(i, s)); plank(p, (s * (W / 2 - t / 2), 0, z), (D - 2 * t, t, h), m, rot=90, bevel=bv, key=(i, s, 9))
        p.color = None
        if lod < 2:
            for sx in (-1, 1):
                for sy in (-1, 1): p.box((sx * (W / 2 - .02), sy * (D / 2 - .02), 0), (.052, .052, H + .004), "steel_painted_dark", bevel=.003 if lod == 0 else 0, faces="xXyYZ")
        p.box((0, 0, .06), (W - 2 * t, D - 2 * t, H - .10), "mulch", faces="Z")


def pot(p, r, h, s, soil, wall=.022, foot=.86):
    lathe(p, "pot_dark", [(r * foot - .004, 0), (r * foot, .006), (r, h - .012), (r - .005, h - .002), (r - .012, h), (r - wall + .004, h), (r - wall, h - .006), (r - wall - .002, soil - .01)], s)
    lathe(p, "mulch", [(r - wall, soil), (r * .45, soil + .015), (0, soil + .02)], s, color=(1, 1, 1, .8))


def pot_tall(K):
    for lod, s in enumerate((32, 16, 7)): pot(K.part(f"LOD{lod}"), .18, .90, s, .85, foot=.80)


def pot_tree(K):
    """stem from the soil to the crown (.85 … 1.0); lamps on a sphere of r .47 around z 1.36"""
    for lod, s in enumerate((32, 14, 7)):
        p = K.part(f"LOD{lod}"); pot(p, .23, .44, s, .40, foot=.84); z = [.40, .62, .86, 1.12]; x = [(0, 0), (.012, .006), (-.004, .012), (.004, 0)]
        p.tube([(a, b, c) for (a, b), c in zip(x, z)], .019, "bark_brown", seg=(9, 6, 4)[lod], caps=False)
        n = 46 if lod == 0 else 20 if lod == 1 else 0
        for i in range(n):
            t = (i + .5) / n; f = i * 2.39996; e = math.acos(1 - 1.75 * t); r = .475 + .02 * math.sin(i * 7.1); c = (r * math.sin(e) * math.cos(f), r * math.sin(e) * math.sin(f), 1.36 + r * math.cos(e) * .98); d = .0055 if lod == 0 else .009
            q = np.array([(1, 0, 0), (0, 1, 0), (-1, 0, 0), (0, -1, 0), (0, 0, 1), (0, 0, -1)], float); I = [[0, 1, 4], [1, 2, 4], [2, 3, 4], [3, 0, 4], [1, 0, 5], [2, 1, 5], [3, 2, 5], [0, 3, 5]]; p.tris("pla_fairy", q * d + c, np.zeros((6, 2)), I, q)


# ------------------------------------------------------------------ café table and chair of the entrance picture
def table_round(K):
    """round wooden top d 1.0 on one column"""
    for lod, s in enumerate((48, 20, 8)):
        p = K.part(f"LOD{lod}"); R = .50; e = [(0, .712), (R - .03, .712), (R - .006, .720), (R, .727), (R, .742), (R - .006, .748), (R - .012, .75)] if lod == 0 else [(0, .712), (R - .006, .715), (R, .745), (R - .008, .75)] if lod == 1 else [(0, .715), (R, .72), (R, .75)]
        lathe(p, "wood_walnut", e, s); r = e[-1][0]; a = np.linspace(0, 2 * np.pi, s, endpoint=False); V = np.c_[r * np.cos(a), r * np.sin(a), np.full(s, .75)]; p.tris("wood_walnut", V, V[:, :2], [[0, i, i + 1] for i in range(1, s - 1)], np.tile((0, 0, 1.0), (s, 1)))
        q = max(6, s // 2); lathe(p, "metal_black", [(.27, 0), (.275, .004), (.275, .012), (.262, .020), (.06, .034), (.036, .06), (.032, .10), (.032, .66), (.05, .69), (.16, .706), (.16, .712)] if lod < 2 else [(.27, 0), (.27, .015), (.032, .05), (.032, .71)], q)


def chair_wood(K):
    """wooden chair with a curved back (front = +y, seat .46)"""
    m = "wood_walnut"
    for lod in range(3):
        p = K.part(f"LOD{lod}"); g = (8, 5, 4)[lod]; w, d = .225, .215
        def plate(z0, z1, k, ch):
            c = [(w, d, 0), (-w, d, 90), (-w * .9, -d, 180), (w * .9, -d, 270)]; r = .055; o = []
            for x, y, a0 in c:
                for i in range(k + 1): a = math.radians(a0 + 90 * i / k); o.append((x - math.copysign(r, x) + r * math.cos(a), y - math.copysign(r, y) + r * math.sin(a)))
            p.prism(o, z0, z1, m, top=m, bottom=m, smooth_deg=40, chamfer=ch)
        plate(.432, .462, (5, 2, 1)[lod], .006 if lod == 0 else 0)
        L = [((sx * .185, sy * .175, .434), (sx * .205, sy * (.20 if sy > 0 else .235), 0)) for sx in (-1, 1) for sy in (-1, 1)]
        for a, b in L: p.tube([a, tuple(lerp(np.array(a), np.array(b), .5)), b], .0165 if lod < 2 else .018, m, seg=g, caps=lod == 0)
        if lod < 2:
            for a, b in ((0, 1), (2, 3)): p.tube([tuple(lerp(np.array(L[a][0]), np.array(L[a][1]), .45)), tuple(lerp(np.array(L[b][0]), np.array(L[b][1]), .45))], .010, m, seg=g, caps=False)
            p.beam((-.17, .17, .418), (.17, .17, .418), .018, .040, m); p.beam((-.17, -.17, .418), (.17, -.17, .418), .018, .040, m)
        for sx in (-1, 1): p.tube([(sx * .185, -.185, .43), (sx * .19, -.215, .60), (sx * .192, -.262, .80)], .0145, m, seg=g, caps=lod == 0)
        n = (10, 5, 2)[lod]; at = lambda q, z, o: ((.215 * q), -.225 - (z - .60) * .20 - .055 * (1 - q * q) + o, z)                                     # back rest: band bent in plan, leaning back
        for z0, z1 in ((.655, .815),) if lod else ((.655, .815), (.555, .595)):
            for i in range(n):
                q0, q1 = -1 + 2 * i / n, -1 + 2 * (i + 1) / n; F, B_ = [at(q, z, .007) for q, z in ((q0, z0), (q1, z0), (q1, z1), (q0, z1))], [at(q, z, -.007) for q, z in ((q0, z0), (q1, z0), (q1, z1), (q0, z1))]; uv = [(z0, q0 * .22), (z0, q1 * .22), (z1, q1 * .22), (z1, q0 * .22)]
                nm = lambda q, s: tuple(np.array([.11 * q / .215, 1, .20]) * s / np.linalg.norm([.11 * q / .215, 1, .20])); T = lambda P, idx, nn, u: p.tris(m, P, u, idx, nn)
                T(F, [[0, 2, 1], [0, 3, 2]], [nm(-q0, 1), nm(-q1, 1), nm(-q1, 1), nm(-q0, 1)], uv); T(B_, [[0, 1, 2], [0, 2, 3]], [nm(-q0, -1), nm(-q1, -1), nm(-q1, -1), nm(-q0, -1)], uv)
                if lod < 2: T([F[3], F[2], B_[2], B_[3]], [[0, 2, 1], [0, 3, 2]], np.tile((0, 0, 1.0), (4, 1)), uv); T([F[0], F[1], B_[1], B_[0]], [[0, 1, 2], [0, 2, 3]], np.tile((0, 0, -1.0), (4, 1)), uv)
            if lod < 2:
                for q, sg in ((-1, -1), (1, 1)): P = [at(q, z0, .007), at(q, z1, .007), at(q, z1, -.007), at(q, z0, -.007)]; p.tris(m, P, [(0, 0), (0, .1), (.014, .1), (.014, 0)], [[0, 1, 2], [0, 2, 3]] if sg > 0 else [[0, 2, 1], [0, 3, 2]], np.tile((float(sg), 0, 0), (4, 1)))


# ------------------------------------------------------------------ what stands on the tables (origin = table top)
def cup(p, x, y, s, full=.8, a=0.0):
    """espresso cup on a saucer, handle towards a; the finest level (32 sides) has rounded lips and a round handle"""
    c = (x, y); fine = s > 20
    lathe(p, "ceramic_white", [(.030, 0), (.034, .002), (.0625, .0104), (.0665, .0124), (.0670, .0136), (.0655, .0143), (.047, .0082), (.031, .0050), (.029, .0042), (0, .0042)] if fine else [(.030, 0), (.040, .002), (.066, .011), (.067, .0135), (.042, .007), (0, .0045)], s, c=c, smooth_deg=75 if fine else 40)
    I = [(.0367, .0590), (.0353, .0470), (.0325, .0300)] if fine else [(.0365, .0595), (.034, .036)]; lathe(p, "ceramic_white", ([(.0195, .0044), (.0212, .0066), (.0290, .0155), (.0355, .0340), (.0382, .0520), (.0390, .0584), (.0380, .0599)] if fine else [(.020, .006), (.026, .010), (.036, .034), (.039, .0595)]) + I, s, c=c, smooth_deg=75 if fine else 40)
    z = max(.010 + .046 * full, .037); r = float(np.interp(z, [q[1] for q in I[::-1]], [q[0] for q in I[::-1]])); V = [(x + r * math.cos(2 * math.pi * i / s), y + r * math.sin(2 * math.pi * i / s), z) for i in range(s)]; p.tris("coffee", V, [(0, 0)] * s, [[0, i, i + 1] for i in range(1, s - 1)], np.tile((0, 0, 1.0), (s, 1)))
    if fine: p.tube([(x + math.cos(a) * u, y + math.sin(a) * u, w) for u, w in [(.041 + .0165 * math.cos(math.radians(q)), .0350 + .0135 * math.sin(math.radians(q))) for q in (106, 78, 50, 22, -6, -34, -62, -90)] + [(.0305, .0196)]], .003, "ceramic_white", seg=8, caps=False)


# letters of the menu card as strokes in a cell of height 1: (width, [lines])
STROKES = {"A": (.66, [[(0, 0), (.33, 1), (.66, 0)], [(.13, .34), (.53, .34)]]), "C": (.58, [[(.58, 1), (0, 1), (0, 0), (.58, 0)]]), "D": (.60, [[(0, 0), (0, 1), (.38, 1), (.60, .74), (.60, .26), (.38, 0), (0, 0)]]), "E": (.52, [[(.52, 1), (0, 1), (0, 0), (.52, 0)], [(0, .52), (.44, .52)]]),
           "F": (.50, [[(.50, 1), (0, 1), (0, 0)], [(0, .52), (.42, .52)]]), "K": (.58, [[(0, 0), (0, 1)], [(.56, 1), (0, .42)], [(.17, .58), (.58, 0)]]), "L": (.48, [[(0, 1), (0, 0), (.48, 0)]]), "M": (.76, [[(0, 0), (0, 1), (.38, .36), (.76, 1), (.76, 0)]]), "N": (.62, [[(0, 0), (0, 1), (.62, 0), (.62, 1)]]),
           "O": (.62, [[(0, 0), (0, 1), (.62, 1), (.62, 0), (0, 0)]]), "S": (.54, [[(.54, 1), (0, 1), (0, .53), (.54, .53), (.54, 0), (0, 0)]]), "T": (.60, [[(0, 1), (.60, 1)], [(.30, 1), (.30, 0)]]), "U": (.60, [[(0, 1), (0, 0), (.60, 0), (.60, 1)]]),
           "0": (.50, [[(0, 0), (0, 1), (.50, 1), (.50, 0), (0, 0)]]), "1": (.20, [[(0, .80), (.20, 1), (.20, 0)]]), "2": (.50, [[(0, 1), (.50, 1), (.50, .53), (0, .53), (0, 0), (.50, 0)]]), "3": (.50, [[(0, 1), (.50, 1), (.50, 0), (0, 0)], [(.10, .53), (.50, .53)]]), "4": (.52, [[(0, 1), (0, .42), (.52, .42)], [(.40, 1), (.40, 0)]]), "8": (.50, [[(0, 0), (0, 1), (.50, 1), (.50, 0), (0, 0)], [(0, .53), (.50, .53)]]),
           "ת": (.74, [[(0, 1), (.74, 1), (.74, 0)], [(.18, 1), (.18, .12), (0, 0)]]), "פ": (.62, [[(.10, .56), (.32, .56)], [(.10, .56), (.10, 1), (.62, 1), (.62, 0), (0, 0)]]), "ר": (.58, [[(0, 1), (.58, 1), (.58, 0)]]), "י": (.18, [[(0, 1), (.18, 1), (.18, .56)]]), "ט": (.68, [[(0, 1), (0, 0), (.68, 0), (.68, 1), (.38, 1), (.38, .70)]])}


def words(txt, u, v, h, w, at="l", gap=.30):
    """strokes of a line of capitals: h = height, w = stroke, at = l, r or c -> [((u, v), (u, v), stroke)…]; Hebrew words are given in the order in which they stand from left to right"""
    L = [STROKES[k] if k in STROKES else (.35, []) for k in txt]; W_ = (sum(k[0] for k in L) + gap * (len(L) - 1)) * h; u -= dict(l=0, r=W_, c=W_ / 2)[at]; o = []
    for b, S_ in L: o += [((u + p[0] * h, v + p[1] * h), (u + q[0] * h, v + q[1] * h), w) for s in S_ for p, q in zip(s[:-1], s[1:])]; u += (b + gap) * h
    return o


def menu(lod):
    """print of the menu card, 104 x 148 mm, origin = middle of the lower edge: heading, four dishes with prices, a drawn cup"""
    D = [("COFFEE", "12"), ("TEA", "10"), ("CAKE", "24"), ("SALAD", "38")]; V = [.0850, .0715, .0580, .0445]
    if lod: return [((-.020, .1235), (.020, .1235), .0045), ((-.030, .1035), (.030, .1035), .0008)] + [q for (a, _), v in zip(D, V) for q in (((-.037, v + .003), (-.037 + .0052 * len(a), v + .003), .0022), ((.031, v + .003), (.037, v + .003), .0022))]
    o = words("טירפת", 0, .1165, .0135, .0019, "c", .24) + words("MENU", 0, .1075, .0048, .0008, "c", .55) + [((-.030, .1015), (.030, .1015), .0008)]
    for (a, b), v in zip(D, V): o += words(a, -.037, v, .0062, .0010) + words(b, .037, v, .0062, .0010, "r") + [((-.037 + .0062 * (sum(STROKES[k][0] + .30 for k in a)) + .001, v), (.0285, v), .0006)]
    k = [(-.0085, .0300), (-.0075, .0225), (-.0040, .0190), (.0040, .0190), (.0075, .0225), (.0085, .0300), (-.0085, .0300)]; h = [(.0082, .0280), (.0120, .0270), (.0115, .0235), (.0072, .0225)]; o += [(p, q, .0008) for p, q in [*zip(k[:-1], k[1:]), *zip(h[:-1], h[1:])]] + [((-.0125, .0162), (.0125, .0162), .0008)]
    for x in (-.0032, .0032): s = [(x, .0325), (x + .0012, .0345), (x - .0008, .0370), (x + .0004, .0392)]; o += [(p, q, .0006) for p, q in zip(s[:-1], s[1:])]
    e, f, g = .0475, .0050, .1405; return o + [((-e, f), (e, f), .0007), ((e, f), (e, g), .0007), ((e, g), (-e, g), .0007), ((-e, g), (-e, f), .0007)]


def tent(p, x, y, rot, lod, w=.052, h=.145, d=.030):
    """folded card on its two lower edges, printed on both sides"""
    t = np.array([math.cos(rot), math.sin(rot), 0]); n = np.array([math.sin(rot), -math.cos(rot), 0]); o = np.array([x, y, 0])
    for s in (1, -1):
        a, b, T = o + n * d * s, t * s, np.array([0, 0, h]); up = (o + T - a) / np.linalg.norm(o + T - a); m = np.cross(b, up); P = lambda u, v, e=.0: tuple(a + b * u + up * v + m * e); H = float(np.linalg.norm(o + T - a)); p.quad("paper", P(-w, 0), P(w, 0), P(w, H), P(-w, H))
        if lod == 0: p.quad("paper", P(w, 0, -.0004), P(-w, 0, -.0004), P(-w, H, -.0004), P(w, H, -.0004))
        for A, B, k in menu(lod): A, B = np.array(A), np.array(B); q = (B - A) / np.hypot(*(B - A)); r = np.array([-q[1], q[0]]) * k / 2; A, B = A - q * k * .45, B + q * k * .45; p.quad("veh_plate_ink", *[P(*c, .0005) for c in (A - r, B - r, B + r, A + r)])


def set_table(K, cups, card, jar):
    for lod, s in enumerate((32, 8)):
        p = K.part(f"LOD{lod}")
        for x, y, full, a in cups: cup(p, x, y, s, full, a)
        for x, y, r in card: tent(p, x, y, r, lod)
        for x, y in jar: lathe(p, "ceramic_matte", [(.030, 0), (.036, .006), (.040, .050), (.033, .062), (.036, .066), (.036, .070), (0, .072)], s, c=(x, y))
    p = K.part("LOD2")
    for x, y, _, _ in cups: p.box((x, y, 0), (.075, .075, .05), "ceramic_white", faces="xXyYZ")
    for x, y, r in card: p.box((x, y, 0), (.10, .03, .14), "paper", rot=math.degrees(r), faces="xXyY")


def set_a(K): set_table(K, [(-.17, .11, .85, .6), (.19, -.10, .55, 3.9)], [], [(.02, .06)])
def set_b(K): set_table(K, [(.15, .13, .8, 1.2)], [(-.06, .02, .5)], [(-.16, .10)])


# ------------------------------------------------------------------ benches, bin, bike stand
def bench(K):
    """seat of five hardwood slats on two flat-bar frames, 1.80 x .44 x .455"""
    for lod in range(3):
        p = K.part(f"LOD{lod}"); n = 5 if lod < 2 else 1; w = (.44 - .012 * (n - 1)) / n
        for i in range(n): y = -.22 + w / 2 + i * (w + .012); c = lerp(.88, 1.06, rnd("bench", i)); p.color = (c, c, c, 1); plank(p, (0, y, .415), (1.80, w, .040), "wood_ipe", bevel=.004 if lod == 0 else 0, key=i)
        p.color = None
        for sx in (-.66, .66):
            for y in (-.19, .19): p.box((sx, y, 0), (.012, .055, .403), "steel_painted_dark", faces="xXyY")
            p.box((sx, 0, .403), (.050, .42, .012), "steel_painted_dark")
            if lod < 2: p.box((sx, 0, 0), (.09, .42, .008), "steel_painted_dark", faces="xXyYZ")


def block(K):
    """solid concrete seat 2.60 x .52 x .45 with a shadow gap"""
    for lod in range(3): p = K.part(f"LOD{lod}"); p.box((0, 0, -.12), (2.50, .42, .18), "concrete_fair", faces="xXyY"); p.box((0, 0, .06), (2.60, .52, .39), "concrete_fair", bevel=(.012, .008, 0)[lod])


def bin_(K):
    """litter bin .42 x .42 x .98: dark sheet steel, slot on two sides; the lid too: in stainless steel it showed the sky as a bright blue plate"""
    for lod in range(3):
        p = K.part(f"LOD{lod}"); b = .008 if lod == 0 else 0; d = "steel_painted_dark"; p.box((0, 0, 0), (.36, .36, .05), "metal_black", faces="xXyY"); p.box((0, 0, .05), (.42, .42, .68), d, bevel=b)
        if lod < 2:
            for sx in (-1, 1):
                for sy in (-1, 1): p.box((sx * .19, sy * .19, .73), (.04, .04, .18), d, faces="xXyY")
            p.box((0, 0, .731), (.34, .34, .012), "metal_black", faces="Z")
        else: p.box((0, 0, .73), (.40, .40, .18), "metal_black", faces="xXyY")
        p.box((0, 0, .91), (.44, .44, .035), d, bevel=b)


def hoop(K):
    """stainless bike stand, .75 wide, .80 high, along x"""
    for lod, (g, k) in enumerate(((12, 7), (7, 4), (4, 1))):
        p = K.part(f"LOD{lod}"); r = .16; w, h = .375 - .024, .80 - .024; P = [(-w, 0, 0), (-w, 0, h - r)] + [(-w + r - r * math.cos(a), 0, h - r + r * math.sin(a)) for a in np.linspace(0, math.pi / 2, k + 1)[1:]] + [(w - r + r * math.sin(a), 0, h - r + r * math.cos(a)) for a in np.linspace(0, math.pi / 2, k + 1)] + [(w, 0, 0)]
        p.tube(P, .024, "handrail_steel", seg=g, caps=False)
        if lod < 2:
            for x in (-w, w): lathe(p, "handrail_steel", [(.055, 0), (.055, .005), (.025, .007)], 14 if lod == 0 else 8, c=(x, 0))


ASSETS = dict(parasol_ring=parasol_ring, parasol_dark=parasol_dark, lantern=lantern, spot=spot, uplight=uplight, box=box_, pot_tall=pot_tall, pot_tree=pot_tree, table_round=table_round, chair_wood=chair_wood, bench=bench, block=block, bin=bin_, hoop=hoop, set_a=set_a, set_b=set_b)


# ------------------------------------------------------------------ flowering mounds
HEADS = ((.274, .835, .345, .876),)                                            # uv window of the orange and yellow flower heads in the atlas of the low plants


def glb_lods(f):
    """arrays of a plant asset: [(name, {P, N, UV, C, W}, faces)] and its material"""
    import struct
    T = {5120: "i1", 5121: "u1", 5122: "<i2", 5123: "<u2", 5125: "<u4", 5126: "<f4"}; W = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4}; b = Path(f).read_bytes(); n = struct.unpack("<I", b[12:16])[0]; j = json.loads(b[20:20 + n]); q = b[28 + n:]
    def acc(i):
        c = j["accessors"][i]; v = j["bufferViews"][c["bufferView"]]; w = W[c["type"]]; t = np.dtype(T[c["componentType"]]); o = v.get("byteOffset", 0) + c.get("byteOffset", 0); st = v.get("byteStride") or t.itemsize * w; k = c["count"]
        return np.frombuffer(np.lib.stride_tricks.as_strided(np.frombuffer(q, np.uint8, count=st * (k - 1) + t.itemsize * w, offset=o), (k, t.itemsize * w), (st, 1)).tobytes(), t).reshape(-1, w)
    out = []
    for m in j["meshes"]: p = m["primitives"][0]; a = p["attributes"]; out.append((m["name"], dict(P=acc(a["POSITION"]).astype(float), N=acc(a["NORMAL"]) / 127., UV=acc(a["TEXCOORD_0"]) / 65535., C=acc(a["COLOR_0"]) / 255., W=acc(a["_WIND"]) / 255.), acc(p["indices"]).reshape(-1, 3).astype(int)))
    return out, j["materials"][0]


def glb_write(f, lods, material):
    """same layout as the plant assets (quantised, bend and phase in _WIND)"""
    import struct
    buf, views, accs, meshes = bytearray(), [], [], []
    def acc(a, ct, ty, target, norm=False, pad=0, mm=False):
        while len(buf) % 4: buf.append(0)
        e = {"componentType": ct, "count": a.size if ty == "SCALAR" else len(a), "type": ty}
        if norm: e["normalized"] = True
        if mm: e["min"], e["max"] = a.min(0).tolist(), a.max(0).tolist()
        if pad: a = np.concatenate([a, np.zeros((len(a), pad), a.dtype)], 1)
        views.append({"buffer": 0, "byteOffset": len(buf), "byteLength": a.nbytes, "target": target, **({"byteStride": a.shape[1] * a.itemsize} if target == 34962 else {})}); buf.extend(a.tobytes()); accs.append({"bufferView": len(views) - 1, **e}); return len(accs) - 1
    q = lambda a, m, ty: np.clip(np.round(a * m), -m if ty == np.int8 else 0, m).astype(ty)
    for name, g, I in lods: a = {"POSITION": acc(g["P"].astype("<f4"), 5126, "VEC3", 34962, mm=True), "NORMAL": acc(q(g["N"], 127, np.int8), 5120, "VEC3", 34962, True, 1), "TEXCOORD_0": acc(q(g["UV"], 65535, np.dtype("<u2")), 5123, "VEC2", 34962, True), "COLOR_0": acc(q(g["C"], 255, np.uint8), 5121, "VEC4", 34962, True), "_WIND": acc(q(g["W"], 255, np.uint8), 5121, "VEC2", 34962, True, 2)}; meshes.append({"name": name, "primitives": [{"attributes": a, "indices": acc(I.astype("<u2").reshape(-1, 1), 5123, "SCALAR", 34963), "material": 0}]})
    while len(buf) % 4: buf.append(0)
    j = json.dumps({"asset": {"version": "2.0", "generator": "build_plaza_assets"}, "extensionsUsed": ["KHR_mesh_quantization"], "extensionsRequired": ["KHR_mesh_quantization"], "scene": 0, "scenes": [{"nodes": list(range(len(meshes)))}], "nodes": [{"name": m["name"], "mesh": i} for i, m in enumerate(meshes)], "meshes": meshes, "materials": [material], "accessors": accs, "bufferViews": views, "buffers": [{"byteLength": len(buf)}]}, separators=(",", ":")).encode(); j += b" " * (-len(j) % 4)
    f.parent.mkdir(parents=True, exist_ok=True); f.write_bytes(struct.pack("<III", 0x46546C67, 2, 28 + len(j) + len(buf)) + struct.pack("<II", len(j), 0x4E4F534A) + j + struct.pack("<II", len(buf), 0x004E4942) + bytes(buf))


def mound(name, green, seed, leaf=(.80, .74, .62), src="shrub_orange_a"):
    """low shrub under a closed coat of flowers, as in front of the shops on the client's pictures: leaves of the plant team's lantana, its flower heads spread over the whole dome.
    green = range of the green channel of the tint: .15 red … .8 orange"""
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import connected_components
    R = np.random.default_rng(seed); lods, mat = glb_lods(ROOT / f"assets/plants/{src}.glb"); out, proto, wide = [], None, 1.0; unit = lambda v: v / np.maximum(np.linalg.norm(v, axis=-1, keepdims=True), 1e-9)
    cloud = lods[0][1]["P"]; h = cloud[:, 1].max(); c0 = np.array([(cloud[:, 0].min() + cloud[:, 0].max()) / 2, .16 * h, (cloud[:, 2].min() + cloud[:, 2].max()) / 2]); rel = cloud - c0; rr = np.linalg.norm(rel, axis=1); ru = rel / np.maximum(rr, 1e-9)[:, None]
    for l, (lod, g, I) in enumerate(lods):
        n = len(g["P"]); lab = connected_components(coo_matrix((np.ones(3 * len(I)), (I.ravel(), np.roll(I, 1, 1).ravel())), (n, n)), directed=False)[1]; k = lab.max() + 1; cnt = np.bincount(lab, minlength=k); uv = np.stack([np.bincount(lab, g["UV"][:, i], k) / cnt for i in (0, 1)], 1); head = np.zeros(k, bool)
        for a, b, c, d in HEADS: head |= (uv[:, 0] > a) & (uv[:, 0] < c) & (uv[:, 1] > b) & (uv[:, 1] < d)
        flower = head.copy()
        if l < 2 and not head.any(): raise SystemExit("flower heads not found: has the atlas of the low plants changed? see HEADS")
        if l < 2: head |= (R.uniform(size=k) < .34) & (np.bincount(lab[I[:, 0]], minlength=k) == (8, 2)[l])                 # leaves that the flowers hide
        use = ~head[lab]; new = np.cumsum(use) - 1; P, N, UV, C, W = [[g[q][use]] for q in ("P", "N", "UV", "C", "W")]; C[0] = C[0] * ((*leaf, 1) if l < 2 else (.95, .55, .45, 1)); F = [new[I[use[I[:, 0]]]]]; m = len(P[0])
        if l < 2:                                                              # pattern: a head of this level, lying flat round its centre
            s = sorted((np.flatnonzero(lab == i) for i in np.flatnonzero(flower & (uv[:, 0] < .30))), key=lambda v: np.ptp(g["P"][v], 0).max()); s = s[len(s) // 2]; q = g["P"][s] - g["P"][s].mean(0); nn = unit(g["N"][s].mean(0)); e = unit(np.cross(nn, (0, 0, 1.) if abs(nn[2]) < .9 else (1., 0, 0))); B = np.stack([e, np.cross(nn, e), nn], 1); at = {v: i for i, v in enumerate(s)}
            proto = (q @ B, g["N"][s] @ B, g["UV"][s], np.array([[at[v] for v in f] for f in I if f[0] in at])); wide = np.ptp(proto[0][:, :2], 0).max()
        else: a, b, c, d = .2805, .8415, .3085, .8695; r = wide / 2; proto = (np.array([(-r, -r, 0), (r, -r, 0), (r, r, 0), (-r, r, 0.)]), np.tile((0, 0, 1.), (4, 1)), np.array([(a, b), (c, b), (c, d), (a, d)]), np.array([[0, 1, 2], [0, 2, 3]]))
        cnt, size_ = ((480, .066), (235, .096), (64, .205))[l]; u = (np.arange(cnt) + .5) / cnt; y = 1 - .98 * u; az = np.arange(cnt) * 2.39996 + R.uniform(0, 6); q = np.sqrt(np.maximum(0, 1 - y * y)); D = unit(np.stack([q * np.cos(az), y, q * np.sin(az)], 1) + R.normal(0, .085, (cnt, 3)))
        for d in D:
            if R.uniform() > lerp(.45, 1, min(1, max(0, d[1]) / .45)): continue                          # greener towards the foot
            near = ru @ d > math.cos(.16)
            if near.sum() < 4: continue
            p = c0 + d * np.quantile(rr[near], .93) * (R.uniform(.94, 1.02) if l < 2 else .97)
            if p[1] < .07: continue
            nn = unit(d + np.array([0, .30, 0]) + R.normal(0, .16, 3)); e = unit(np.cross(nn, unit(R.normal(size=3)))); B = np.stack([e, np.cross(nn, e), nn], 1); s = size_ / wide * (R.uniform(.62, 1.30) if l < 2 else R.uniform(.85, 1.2)); gr = lerp(green[0], green[1], R.beta(1.5, 1.5)); lit = R.uniform(.86, 1); ao = lerp(.62, 1, min(1, p[1] / (.6 * h)))
            v, vn, vt, f = proto; P.append(p + (v * s) @ B.T); N.append(unit(vn @ B.T * .6 + d * .4)); UV.append(vt); C.append(np.tile((lit, lit * gr, lit * gr * .8, ao), (len(v), 1))); W.append(np.tile((.10 + .28 * p[1] / h, R.uniform()), (len(v), 1))); F.append(f + m); m += len(v)
        out.append((lod, dict(zip(("P", "N", "UV", "C", "W"), map(np.concatenate, (P, N, UV, C, W)))), np.concatenate(F)))
    f = OUT / f"assets/street/plaza_{name}.glb"; glb_write(f, out, mat); a = out[0][1]["P"]; print(f"{f}: {[len(i) for _, _, i in out]} tris, size {[round(float(q), 2) for q in np.ptp(a, 0)[[0, 2, 1]]]}, {f.stat().st_size / 1e6:.2f} MB")


def bollard():
    """the bollard of the roof garden with a brighter light panel of its own: 2.8 kcd/m2 on 75 x 560 mm fading downwards are about 60 cd, what garden bollards of this
    size give; the ones on the roof keep the light line's 0.6, their light is baked"""
    src, dst = OUT / "assets/furniture/bollard_light.glb", OUT / "assets/street/plaza_bollard.glb"; b = src.read_bytes(); n = struct.unpack("<I", b[12:16])[0]; g = json.loads(b[20:20 + n])
    for m in g["materials"]:
        if m["name"] == "led_warm": m["name"] = "pla_bollard_panel"
    j = json.dumps(g, separators=(",", ":")).encode(); j += b" " * (-len(j) % 4); rest = b[20 + n:]; dst.write_bytes(struct.pack("<4sII", b"glTF", 2, 20 + len(j) + len(rest)) + struct.pack("<I4s", len(j), b"JSON") + j + rest)
    print(f"{dst}: {dst.stat().st_size} bytes")


MOUNDS = dict(mound_red=((.09, .33), 3), mound_orange=((.36, .80), 4))


if __name__ == "__main__":
    for n, f in ASSETS.items():
        if sys.argv[1:] and n not in sys.argv[1:]: continue
        K = Kit(); f(K); save(K, f"assets/street/plaza_{n}.glb"); print("    ", {k: v.tri_count() for k, v in K.parts.items()})
    for n, q in MOUNDS.items():
        if not sys.argv[1:] or n in sys.argv[1:]: mound(n, *q)
    if not sys.argv[1:] or "bollard" in sys.argv[1:]: bollard()
