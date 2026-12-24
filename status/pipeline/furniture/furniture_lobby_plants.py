"""Lobby plants: olive tree in a round pot (p11), long planter with areca palms and monstera (p11), clipped tree in a cylindrical pot (p12).   usage: python status/pipeline/furniture/furniture_lobby_plants.py [ids]
Leaves use the team's own atlas (furniture_lobby_foliage.py); near palms are real leaflets, not cards."""
from furniture_lobby_lib import *
from furniture_lobby_foliage import cell, SIZE
F = "foliage_lobby"


def card(base, d, side, w, h, name, seg=2, droop=0.0, center=None, ao=1.0, bendn=.6, cup=0.0, across=1, mirror=False, dv=(0, 0, -1)):
    """leaf card growing from `base` along d; side = direction of its width. center = middle of the crown: normals lean away from it"""
    base, d, side = np.asarray(base, float), norm(d), np.asarray(side, float); side = norm(side - d * (side @ d)); n = np.cross(side, d)
    if center is not None and n @ (base + d * h * .5 - center) < 0: side, n = -side, -n
    u0, v0, u1, v1 = cell(name); s = np.linspace(0, 1, seg + 1); t = np.linspace(-.5, .5, across + 1); P = base + d * h * s[None, :, None] + side * w * t[:, None, None] + np.asarray(dv, float) * (droop * h * s ** 2)[None, :, None] + n * (cup * w * (1 - 4 * t ** 2))[:, None, None]
    U = np.linspace(u1, u0, across + 1) if mirror else np.linspace(u0, u1, across + 1); p = grid(P, F, U=U, V=v0 + (v1 - v0) * s, sa=80); X = p.P
    if center is not None: o = norm(X - center); q = norm(np.cross(np.gradient(P, axis=0) if across > 0 else 0, np.gradient(P, axis=1))).reshape(-1, 3); p.N = norm(q * (1 - bendn) + o * bendn)
    p.ao = ao(X) if callable(ao) else np.full(len(X), float(ao)); return p


def patch(c, n, w, h, name, center, rad=.17, m=2, spin=0.0, ao=1.0, bendn=.55, tint=None):
    """leaf patch laid over a crown like a shallow dome: centre c, outward normal n, rad = radius of its curvature"""
    n = norm(n); a = norm(np.cross(n, (0, 0, 1.0) if abs(n[2]) < .9 else (1.0, 0, 0))); b = np.cross(n, a); a, b = a * math.cos(spin) + b * math.sin(spin), b * math.cos(spin) - a * math.sin(spin); t = np.linspace(-.5, .5, m + 1); u0, v0, u1, v1 = cell(name)
    P = np.asarray(c, float) + a * (w * t)[:, None, None] + b * (h * t)[None, :, None] - n * (((w * t[:, None]) ** 2 + (h * t[None]) ** 2) / (2 * rad))[:, :, None]; p = grid(P, F, U=np.linspace(u0, u1, m + 1), V=np.linspace(v0, v1, m + 1), sa=80); X = p.P; p.N = norm(n * (1 - bendn) + norm(X - center) * bendn + .9 * (X - np.asarray(c)) / rad); p.ao = ao(X) if callable(ao) else np.full(len(X), float(ao))
    if tint is not None: p.C = np.tile(np.asarray(tint, float), (len(X), 1))
    return p


def sprig(base, d, side, l, w, k, center, ao=1.0, tint=None, part=.34):
    """tip of a shoot pointing away from the crown"""
    d, side = norm(d), np.asarray(side, float); side = norm(side - d * (side @ d)); base = np.asarray(base, float); c = cell(f"vine{k % 2}"); X = np.stack([np.stack([base - side * w / 2, base + d * l - side * w / 2]), np.stack([base + side * w / 2, base + d * l + side * w / 2])]); p = grid(X, F, U=[c[0], c[2]], V=[c[1] + (c[3] - c[1]) * part, c[1]], sa=80); q = p.P; p.N = norm(norm(q - center) * .75 + np.cross(side, d) * .25); p.ao = ao(q) if callable(ao) else np.full(len(q), float(ao))
    if tint is not None: p.C = np.tile(np.asarray(tint, float), (len(q), 1))
    return p


def limb(path, radii, seg, mat="bark_brown", flute=0.0, lobes=3, twist=2.2, key="l", rough=.0, caps=False):
    """irregular branch / trunk: cross-section with lobes that wind up around the axis"""
    P = np.asarray(path, float); T, S, U, _ = frames(P); R = np.asarray(radii, float) * np.ones(len(P)); th = np.linspace(0, TAU, seg, endpoint=False); s = seglen(P); fl = np.asarray(flute, float) * np.ones(len(P))
    X = np.stack([P + (S * math.cos(a) - U * math.sin(a)) * (R * (1 + fl * np.cos(lobes * a + twist * s / .3) + .4 * fl * np.cos((lobes + 2) * a - 1.7 * twist * s / .3 + 1)))[:, None] for a in th]); g = grid(X, mat, cu=True, U=th.tolist() + [TAU] if False else np.r_[th, TAU] * float(R.mean()), V=s, sa=75, w="angle")
    if rough: displace(g, lambda q, N: rough * noise3(q, 26, 3, 2))
    return g.uvs(1, rnd_off(key))


ICO = None
def pebble(c, r, key):
    """20-sided stone"""
    global ICO
    if ICO is None: a = (1 + 5 ** .5) / 2; V = norm(np.array([(-1, a, 0), (1, a, 0), (-1, -a, 0), (1, -a, 0), (0, -1, a), (0, 1, a), (0, -1, -a), (0, 1, -a), (a, 0, -1), (a, 0, 1), (-a, 0, -1), (-a, 0, 1)])); ICO = V, np.array([(0, 11, 5), (0, 5, 1), (0, 1, 7), (0, 7, 10), (0, 10, 11), (1, 5, 9), (5, 11, 4), (11, 10, 2), (10, 7, 6), (7, 1, 8), (3, 9, 4), (3, 4, 2), (3, 2, 6), (3, 6, 8), (3, 8, 9), (4, 9, 5), (2, 4, 11), (6, 2, 10), (8, 6, 7), (9, 8, 1)])
    g = rng(key); V, T = ICO; P = V * (1 + g.uniform(-.14, .14, (12, 1))) * r * np.array([1, g.uniform(.68, .95), g.uniform(.48, .68)]); p = Piece(P, T, np.zeros((20, 3, 2)), "lobby_prop_matte", 180, "angle"); p.rz(g.uniform(0, 360)).rx(g.uniform(-16, 16)); uv_box(p); return p.tint(["#cfc1a6", "#bcab8e", "#d9cdb7", "#a99a80", "#c6b59a", "#b3a48c"][int(g.integers(6))], .06, key).move(*c)


# ------------------------------------------------------------------ olive tree
def olive_tree():
    C = np.array([.045, .0, 2.09]); A = np.array([.64, .62, .69]); g0 = rng("olive9"); zt = .585
    trunk = spline([(-.03, .01, zt - .03), (-.020, .010, .70), (.022, -.004, .83), (.030, -.022, .95), (.068, -.010, 1.06), (.052, .008, 1.16), (.020, .010, 1.26)], 27 if False else 18); Tt = trunk[-1]
    limbs, subs, twigs = [], [], []
    for i, (az, el, ln) in enumerate(((12, 40, .66), (82, 47, .60), (150, 44, .64), (222, 42, .62), (296, 50, .60), (40, 74, .72), (200, 72, .70))):
        az += g0.normal(0, 6); j = 15 - i % 3 * 2; s0, r0 = trunk[j], trunk[j - 3]; d = np.array([math.cos(math.radians(az)) * math.cos(math.radians(el)), math.sin(math.radians(az)) * math.cos(math.radians(el)), math.sin(math.radians(el))]); w = norm(np.cross(d, (0, 0, 1)) + g0.normal(0, .3, 3)); pts = [r0, r0 * .35 + s0 * .65 + d * .022, s0 + d * ln * .30 + w * .020, s0 + d * ln * .62 - w * .025 + np.array([0, 0, .03]), s0 + d * ln + w * .02 + np.array([0, 0, .10])]; P = spline(pts, 12); limbs.append(P)
        for k in range(5):
            q = .38 + .60 * k / 4; b = P[int(q * 11)]; o = norm((b - C) / A + (0, 0, .25)); dd = norm(.45 * d + .75 * o + g0.normal(0, .42, 3)); l2 = g0.uniform(.20, .34); w2 = norm(np.cross(dd, (0, 0, 1)) + 1e-3); S = spline([b, b + dd * l2 * .5 + w2 * g0.normal(0, .02), b + dd * l2 + np.array([0, 0, .03])], 5); subs.append(S)
    pts = np.concatenate([np.concatenate([S[1:] for S in subs]), np.concatenate([P[6:] for P in limbs])]); n = 250
    for i in range(n):
        # tips spread over the crown: random target in the ellipsoid shell, start on the nearest branch point
        v = norm(g0.normal(0, 1, 3)); r = g0.uniform(.42, 1.0) ** .55; q = C + A * v * r; bump = 1 + .10 * math.sin(3 * math.atan2(v[1], v[0]) + 1.2) + .08 * math.sin(5 * v[2] + 2 * v[0]); q = C + (q - C) * bump
        if q[2] < C[2] - .42 * (1 + .3 * v[0]): q[2] = C[2] - .42 + g0.uniform(-.05, .12)
        b = pts[np.argmin(np.linalg.norm(pts - (q - norm(q - C) * .20), axis=1) + g0.uniform(0, .07, len(pts)))]; d = q - b; l = np.linalg.norm(d); d = norm(norm(d) + .30 * norm((q - C) / A) + np.array([0, 0, .16]) + g0.normal(0, .16, 3)); twigs.append((b if l < .36 else q - norm(q - b) * .33, d, g0.normal(0, 1, 3), g0.uniform(.82, 1.12), int(g0.integers(4)), g0.uniform(0, .16)))
    tb = np.array([t[0] + norm(t[1]) * .05 for t in twigs]); subs = [S for S in subs if (np.linalg.norm(tb[None] - S[2:, None], axis=2).min(0) < .13).sum() >= 5 and S[-1][2] > C[2] - .50]
    ao = lambda X: np.clip(.34 + .66 * smoothstep(.30, .98, np.linalg.norm((X - C) / A, axis=1)) * (1 - .22 * smoothstep(.1, -.6, (X[:, 2] - C[2]) / A[2])), .25, 1)
    def bark(p):                                                              # olive bark: grey ridges, brown furrows, darker towards the shoots
        t = np.clip(.5 + .9 * noise3(p.P * (1, 1, .35), 17, 5, 3), 0, 1)[:, None]; p.C = (np.array([.78, .70, .62]) * (1 - t) + np.array([1, .97, .93]) * t) * np.clip(1.10 - .30 * smoothstep(1.2, 1.9, p.P[:, 2]), 0, 1)[:, None]; return p
    def b(L):
        o = [pot((56, 28, 10)[L], L)]; o.append(lathe([(.341, zt - .012), (0, zt - .006)], (40, 20, 10)[L], "gravel").tint("#e6d6b8"))
        if L == 0:
            g = rng("peb"); k = 0
            while k < 104:
                r, a = .33 * math.sqrt(g.random()), g.uniform(0, TAU); x, y = r * math.cos(a), r * math.sin(a)
                if math.hypot(x + .02, y - .01) < .075 or r > .325: continue
                o.append(pebble((x, y, zt - .002 + g.uniform(-.002, .004)), g.uniform(.010, .021), f"p{k}")); k += 1
        tr = trunk if L == 0 else trunk[::2] if L == 1 else trunk[[1, 9, 17]]; s = np.linspace(0, 1, len(tr)); r = np.interp(s, [0, .08, .22, .42, .62, .85, 1], [.112, .084, .062, .068, .055, .066, .030]); o.append(bark(limb(tr, r, (26, 11, 5)[L], "lobby_bark", flute=np.interp(s, [0, .2, .5, 1], [.30, .16, .20, .12]) if L < 2 else 0, key="t", rough=.008 if L == 0 else 0)))
        for i, P in enumerate(limbs): Q = P if L == 0 else P[[0, 3, 7, 11]] if L == 1 else P[[1, 11]]; o.append(bark(limb(Q, np.interp(np.linspace(0, 1, len(Q)), [0, .10, .22, .36, 1], [.024, .044, .041, .030, .0085]) if L < 2 else [.046, .0085], (9, 5, 3)[L], "lobby_bark", flute=.14 if L == 0 else 0, key=i))) if L < 2 or i < 5 else None
        if L < 2:
            for i, S in enumerate(subs[::1 if L == 0 else 2]): o.append(bark(limb(S if L == 0 else S[::2], np.linspace(.0095, .0036, 5 if L == 0 else 3), (5, 3)[L], "lobby_bark", key=("s", i))))
        T = twigs if L == 0 else twigs[::2] if L == 1 else twigs[:48]; k = (1, 1.32, 1.95)[L]
        for i, (p, d, side, sc, v, dr) in enumerate(T):
            w, h = SIZE["olive0"]; q = p if L == 0 else p - norm(d) * h * sc * (k - 1) * .55; o.append(card(q, d, side, w * sc * k, h * sc * k, f"olive{v}", (3, 1, 1)[L], dr, C, ao, mirror=i % 2 == 0))
            if L < 2: o.append(card(q, d, np.cross(d, side), w * sc * k * .95, h * sc * k * .95, f"olive{(v + 1) % 4}", (3, 1)[L], dr, C, ao, mirror=i % 3 == 0))
        return o
    make("lobby_olive", b, ao_dist=.35, limit=15500, note="olive tree in a stone pot, brochure p11")


def pot(seg, L):
    prof = fillet([(.0, .003), (.255, .003), (.352, .105), (.374, .33), (.371, .640), (.343, .640), (.340, .55)], [0, .11, .10, .30, .010, .006, 0], (6, 2, 1)[L]) if L < 2 else np.array([(.262, .0), (.372, .20), (.371, .640), (.343, .640), (.341, .57)])
    return lathe(prof, seg, "stone_beige", sa=50)


# ------------------------------------------------------------------ areca palms
def frond_path(p, az, e0, e1, ln, n=11):
    e = np.radians(e0 + (e1 - e0) * np.linspace(0, 1, n) ** 1.35); h = np.array([math.cos(math.radians(az)), math.sin(math.radians(az)), 0]); d = np.cos(e)[:, None] * h + np.sin(e)[:, None] * np.array([0, 0, 1.0]); return np.concatenate([[np.asarray(p, float)], np.asarray(p, float) + np.cumsum(d[:-1] * ln / (n - 1), 0)])


def leaflets(P, ln, key, L, pairs):
    """real leaflets left and right of the rachis"""
    g = rng(key); n = len(P); sp = np.linspace(0, 1, n); at = lambda t: np.array([np.interp(t, sp, P[:, k]) for k in range(3)]); V, T, UV, AO = [], [], [], []; T_, S_, U_, _ = frames(P, up=(0, 0, 1))
    for i in range(pairs):
        t = .25 + .74 * (i / (pairs - 1)) ** .92; b = at(t); d = norm(at(min(1, t + .03)) - at(t - .03)); sd = norm(np.cross(d, (0, 0, 1)) if abs(d[2]) < .995 else S_[0]); up = np.cross(sd, d); s = (t - .25) / .75; l0 = ln * .43 * (.42 + .58 * math.sin(math.pi * min(1, s * .92 + .10)) ** .7) * (1 - .25 * s); an = math.radians(60 - 40 * s)
        for q in (-1, 1):
            l = l0 * g.uniform(.90, 1.06); a = an + g.normal(0, .06); lift = math.radians(26 + g.normal(0, 8)); e = norm(d * math.cos(a) + (sd * q * math.cos(lift) + up * math.sin(lift)) * math.sin(a)); w = .0125 * (1 - .3 * s) * g.uniform(.9, 1.1); wd = norm(np.cross(e, up * math.cos(lift) - sd * q * math.sin(lift))) * q; dr = g.uniform(.10, .30); k = len(V); c = cell(f"blade{int(g.integers(3))}", 3)
            for f, ww, vv in ((0, .30, 0), (.34, 1.0, .30), (.70, .74, .66)):
                m = b + e * l * f + np.array([0, 0, -1.0]) * dr * l * f ** 2.2; V += [m - wd * w * ww, m + wd * w * ww]; UV += [(c[0], c[1] + (c[3] - c[1]) * vv), (c[2], c[1] + (c[3] - c[1]) * vv)]
            V.append(b + e * l * .985 + np.array([0, 0, -1.0]) * dr * l); UV.append(((c[0] + c[2]) / 2, c[3])); F_ = [(0, 1, 3), (0, 3, 2), (2, 3, 5), (2, 5, 4), (4, 5, 6)]; T += [tuple(k + x for x in f) for f in F_]; AO += [.62, .62, .85, .85, 1, 1, 1]
    V, T, UV = np.array(V), np.array(T), np.array(UV); nn, _ = tri_normals(V, T); fl = nn[:, 2] < 0; T[fl] = T[fl][:, ::-1]; return Piece(V, T, UV[T], F, 80, "angle", ao=np.array(AO))


def olive_shoot(P, key, L, nodes, ll=.056, lw=.0125, t0=.30, r=.0017, tint=((.62, .68, .60), (1.0, 1.0, .96))):
    """cut olive shoot for a vase: thin stem with opposite pairs of modelled lanceolate leaves, each folded along its midrib"""
    g = rng(key); P = spline(P, (13, 7, 4)[L]); n = len(P); sp = np.linspace(0, 1, n); at = lambda t: np.array([np.interp(t, sp, P[:, k]) for k in range(3)]); V, T, UV, AO, C = [], [], [], [], []
    o = [limb(P, np.linspace(r, r * .45, n), (5, 3, 3)[L], "lobby_bark", key=key)]; nodes = (nodes, (nodes + 1) // 2, (nodes + 1) // 2)[L]; T0, T1 = np.array(tint)
    for i in range(nodes + 1):
        s = i / nodes; t = t0 + (1 - t0) * s ** .95; b = at(t); d = norm(at(min(1, t + .02)) - at(t - .04)); a0 = norm(np.cross(d, (.31, .17, .93))); b0 = np.cross(d, a0); ph = i * math.pi / 2 + g.normal(0, .35) + .4
        for q in ((0,) if i == nodes else (0, 1)):                              # the shoot ends in one single leaf
            an = math.radians(g.normal(6, 4) if i == nodes else 56 - 26 * s + g.normal(0, 7)); rd = a0 * math.cos(ph + q * math.pi) + b0 * math.sin(ph + q * math.pi); e = norm(d * math.cos(an) + rd * math.sin(an)); up = norm(d - e * (d @ e) + (0 if i < nodes else rd)); up = norm(up - e * (up @ e)); wd = np.cross(e, up)
            l = ll * (.62 + .42 * math.sin(math.pi * min(1, .22 + .70 * s))) * g.uniform(.88, 1.10) * (1, 1.12, 1.2)[L]; w = lw * g.uniform(.86, 1.12) * (1, 1.45, 2.0)[L] / 2; cu = g.uniform(.02, .16); k = len(V); mid = lambda f: b + e * l * f - up * cu * l * f * f - np.array([0, 0, .06]) * l * f * f
            st = ((.20, .72), (.48, 1.0), (.78, .66)) if L == 0 else ((.45, 1.0),); V.append(b); UV.append((0, 0)); AO.append(.70)
            for f_, ww in st:
                m = mid(f_); rim = [m - wd * w * ww + up * w * ww * .30, m, m + wd * w * ww + up * w * ww * .30] if L == 0 else [m - wd * w * ww, m + wd * w * ww]; V += rim; UV += [(x, l * f_) for x in np.linspace(-w * ww, w * ww, len(rim))]; AO += [.80 + .2 * f_] * len(rim)
            V.append(mid(1.0)); UV.append((0, l)); AO.append(1.0); m = 3 if L == 0 else 2; e_ = k + 1 + m * len(st); F_ = [(k, k + 1 + j + 1, k + 1 + j) for j in range(m - 1)]
            for r_ in range(len(st) - 1):
                for j in range(m - 1): p, u = k + 1 + r_ * m + j, k + 1 + (r_ + 1) * m + j; F_ += [(p, p + 1, u + 1), (p, u + 1, u)]
            F_ += [(e_ - m + j, e_ - m + j + 1, e_) for j in range(m - 1)]; T += F_; C += [T0 + (T1 - T0) * g.uniform(0, 1)] * (e_ + 1 - k)
    V, T, UV = np.array(V), np.array(T), np.array(UV); q = Piece(V, T, UV[T], "lobby_olive_leaf", 80, "angle", ao=np.array(AO)); q.C = np.array(C); return o + [q]


def areca(base, height, canes, fronds, key, L):
    """clump of canes with arching fronds"""
    g = rng(key); o = []; base = np.asarray(base, float); k = 0
    for i in range(canes):
        a = TAU * i / canes + g.normal(0, .3); r = g.uniform(.02, .075); b = base + (r * math.cos(a), r * math.sin(a), -.02); hc = height * g.uniform(.16, .40) * (1.25 if i == 0 else 1); lean = np.array([math.cos(a), math.sin(a), 0]) * hc * g.uniform(.10, .26); top = b + lean + (0, 0, hc); P = spline([b, b + lean * .35 + (0, 0, hc * .5), top], (6, 3, 2)[L]); c = cell("cane", 3)
        if L == 2 and i < 3: q = limb(np.array([P[0], P[1] + lean * .3 + (0, 0, .14 * height)]), [.018, .010], 3, F, key=(key, i)); s = q.UV; s[..., 0] = (c[0] + c[2]) / 2; s[..., 1] = c[1] + (c[3] - c[1]) * (s[..., 1] - s[..., 1].min()) / max(np.ptp(s[..., 1]), 1e-6); q.ao = np.full(len(q.P), .6); o.append(q)
        if L < 2: q = limb(P, np.linspace(.0135, .0095, len(P)), (8, 5)[L], F, key=(key, i)); s = q.UV; s[..., 0] = c[0] + (c[2] - c[0]) * (s[..., 0] - s[..., 0].min()) / max(np.ptp(s[..., 0]), 1e-6); s[..., 1] = c[1] + (c[3] - c[1]) * (s[..., 1] - s[..., 1].min()) / max(np.ptp(s[..., 1]), 1e-6); q.ao = np.full(len(q.P), .72); o.append(q)
        nf = fronds // canes + (i < fronds % canes)
        for j in range(nf):
            az = math.degrees(a) + (j - (nf - 1) / 2) * 118 / max(1, nf - 1) + g.normal(0, 16) if nf > 1 else math.degrees(a); up_ = j == nf // 2; ln = height * g.uniform(.58, .76) * (1.05 if up_ else .92); P = frond_path(top - (0, 0, .02), az, g.uniform(80, 87) if up_ else g.uniform(66, 78), g.uniform(18, 42) if up_ else g.uniform(-28, 12), ln)
            c = cell("stem", 3); k += 1
            if L == 2 and k % 2: continue
            if L < 2:
                Q = P if L == 0 else P[::5]; q = limb(Q, np.interp(np.linspace(0, 1, len(Q)), [0, .25, 1], [.0060, .0042, .0012]), 3, F, key=(key, i, j)); s = q.UV; s[..., 0] = c[0] + (c[2] - c[0]) * (s[..., 0] - s[..., 0].min()) / max(np.ptp(s[..., 0]), 1e-6); s[..., 1] = c[1] + (c[3] - c[1]) * (s[..., 1] - s[..., 1].min()) / max(np.ptp(s[..., 1]), 1e-6); q.ao = np.full(len(q.P), .85); o.append(q)
            if L == 0: o.append(leaflets(P, ln, (key, i, j), L, 25))
            else:                                                                 # frond card with a V fold, follows the rachis
                nm = f"frond{k % 2}"; u0, v0, u1, v1 = cell(nm); Q = P[2:][:: 2 if L == 1 else 4]; Q = np.concatenate([Q, P[-1:]]) if len(Q) < 2 or np.linalg.norm(Q[-1] - P[-1]) > 1e-6 else Q; T_ = norm(np.gradient(Q, axis=0)); S_ = norm(np.cross(T_, (0, 0, 1.0))); U_ = np.cross(S_, T_); w = ln * .36; X = np.stack([Q - S_ * w * .90 + U_ * w * .32, Q, Q + S_ * w * .90 + U_ * w * .32]); s = seglen(Q); p = grid(X, F, U=[u0, (u0 + u1) / 2, u1], V=v0 + (v1 - v0) * s / s[-1], sa=80); nn, _ = tri_normals(p.P, p.T)
                if nn[:, 2].mean() < 0: p.flip()
                p.ao = np.full(len(p.P), .9); o.append(p)
    return o


def monstera(base, d, size, name, L, key, ao=.95):
    """leaf on an arching petiole"""
    g = rng(key); base, d = np.asarray(base, float), norm(d); hz = norm(d * (1, 1, 0)); top = base + d * size * g.uniform(.75, 1.15); o = []; c = cell("stem", 3)
    if L == 0: P = spline([base, base + d * size * .5 + (0, 0, size * .12), top], 5); q = limb(P, np.linspace(.0042, .0030, 5), 4, F, key=key); s = q.UV; s[..., 0] = c[0] + (c[2] - c[0]) * (s[..., 0] - s[..., 0].min()) / max(np.ptp(s[..., 0]), 1e-6); s[..., 1] = c[1] + (c[3] - c[1]) * (s[..., 1] - s[..., 1].min()) / max(np.ptp(s[..., 1]), 1e-6); q.ao = np.full(len(q.P), .6); o.append(q)
    e = norm(hz + np.array([0, 0, g.uniform(-.75, -.15)])); sd = norm(np.cross(hz, (0, 0, 1.0)) + np.array([0, 0, g.normal(0, .18)])); w = size * SIZE[name][0] / SIZE[name][1]; nu, nv = ((7, 6), (3, 3), (2, 2))[L]; u0, v0, u1, v1 = cell(name); s, t = np.linspace(0, 1, nv), np.linspace(-.5, .5, nu); n = np.cross(sd, e); n = n if n[2] > 0 else -n
    X = top + e * size * (s - .13)[None, :, None] + sd * w * t[:, None, None] + n * (size * (.10 * np.abs(t[:, None]) * 1.6 - .16 * (s[None] - .2) ** 2 + .012 * np.sin(9 * t[:, None] + 5 * s[None])))[:, :, None]; p = grid(X, F, U=np.linspace(u0, u1, nu), V=v0 + (v1 - v0) * s, sa=80); nn, _ = tri_normals(p.P, p.T)
    if nn[:, 2].mean() < 0: p.flip()
    p.ao = np.full(len(p.P), ao); o.append(p); return o


def planter_palm():
    W, D, H = 2.4, .8, .42; t = .035; zs = H - .05
    def b(L):
        o = []; R = fillet([(-W / 2, -D / 2), (W / 2, -D / 2), (W / 2, D / 2), (-W / 2, D / 2)], .11, (8, 4, 2)[L], True); Ri = fillet([(-W / 2 + t, -D / 2 + t), (W / 2 - t, -D / 2 + t), (W / 2 - t, D / 2 - t), (-W / 2 + t, D / 2 - t)], .075, (8, 4, 2)[L], True)
        o.append(prism(R, [(.004, .014), (0, .018), (0, H - .006), (.0018, H - .0018), (.006, H)] if L == 0 else [(0, .014), (0, H)], "stone_beige", sa=40)); rim = Polygon(inset(R, .006 if L == 0 else 0)).difference(Polygon(inset(Ri, -.004 if L == 0 else 0))); o.append(prism(rim, [(0, H)], None, top="stone_beige"))
        o.append(prism(Ri, [(0, zs - .02), (0, H - .004), (-.0035, H)] if L == 0 else [(0, zs - .02), (0, H)], "stone_beige", sa=40).flip())
        if L < 2: o.append(prism(inset(R, .02), [(0, 0), (0, .016)], "metal_black"))
        soil = prism(Ri, [(0, zs)], None, top="soil"); o.append(soil)
        o += areca((.42, -.06, zs), 1.98, 6 if L == 0 else 5, 15, "palmA", L); o += areca((-.58, .02, zs), 1.42, 4, 10, "palmB", L)
        g = rng("under"); n = (17, 12, 5)[L]
        for i in range(n):                                                        # monstera around the clumps
            x = -1.0 + 2.0 * (i + .5) / 17 if L == 0 else -1.0 + 2.0 * (i + .5) / n; y = (.20 if i % 3 else -.16) + g.normal(0, .05); a = g.uniform(35, 145) if i % 3 else g.uniform(-140, -40); o += monstera((x, y * .7, zs - .01), (math.cos(math.radians(a)) * .75, math.sin(math.radians(a)) * .8, 1.05), g.uniform(.19, .29) * (1, 1.1, 1.35)[L], "monstera0" if i % 4 else "monstera1", L, ("m", i))
        cen = np.array([0, 0, -.6]); m = (96, 46, 12)[L]
        for i in range(m):                                                        # ground cover: tilted tufts, higher in the middle
            q = (i + .5) / m; x = (W / 2 - .13) * (2 * ((i * .61803) % 1) - 1); y = (D / 2 - .10) * (2 * ((i * .7548777) % 1) - 1); k = (.62, .85, 1.75)[L] * g.uniform(.85, 1.15); w, h = SIZE["cover0"][0] * k, SIZE["cover0"][1] * k; tl = np.array([g.normal(0, .35), g.normal(0, .35) + .5 * y / D, 0]); d = norm(np.array([math.cos(i * 2.4), math.sin(i * 2.4), 0]) + (0, 0, g.uniform(-.1, .45))); sd = norm(np.cross(d, norm(np.array([0, 0, 1.0]) + tl))); z = zs + .045 + .05 * (1 - (2 * y / D) ** 2) + g.uniform(-.015, .035); o.append(card(np.array([x, y, z]) - d * h * .5, d, sd, w, h, f"cover{i % 2}", 1, 0, np.array([x, y, z - .5]), .72 + .28 * g.random(), .75))
        for i in range((44, 20, 0)[L]):                                           # shoots that creep over the rim
            u = i / (44, 20)[L]; side = 1 if i % 5 else -1; x = (W / 2 - .16) * (2 * ((i * .61803 + .3) % 1) - 1); e = np.array([g.normal(0, .15), side, 0]); y = side * (D / 2 - .10)
            if i % 11 == 0: x, y, e = (W / 2 - .10) * (1 if i % 2 else -1), g.uniform(-.2, .2), np.array([1.0 if i % 2 else -1.0, g.normal(0, .15), 0])
            l = .10 + .27 * g.random() ** 1.3; w = .080 * g.uniform(.9, 1.25); e = norm(e); sd = np.cross(e, (0, 0, 1.0)); edge = np.array([x, y, 0]) + e * ((D / 2 - abs(y)) if abs(e[1]) > .5 else (W / 2 - abs(x))); p0 = np.array([x, y, H + .035]); p1 = edge + e * .004 + (0, 0, H + .022); p2 = edge + e * .024 + (0, 0, H - .035); p3 = p2 + e * .004 + (0, 0, -l * .45); p4 = p2 + e * .010 + (0, 0, -l * .85); Q = np.array([p0, p1, p2, p3, p4] if L == 0 else [p0, p1, p4]); s = seglen(Q); c = cell(f"vine{i % 2}"); X = np.stack([Q - sd * w / 2, Q + sd * w / 2]); p = grid(X, F, U=[c[0], c[2]], V=c[3] - (c[3] - c[1]) * s / max(s[-1], .30), sa=80); nn, ar = tri_normals(p.P, p.T); out = np.tile(e + (0, 0, .6), (len(nn), 1))
            if np.einsum("ij,ij->i", nn, out).mean() < 0: p.flip()
            p.N = norm(np.tile(e * .8 + np.array([0, 0, .55]), (len(p.P), 1))); p.ao = np.full(len(p.P), .9); o.append(p)
        for p in flat(o):                                                         # stands in front of a wall: leaves that reach behind y = -0.40 lie flat against it, long ones in front stay short of the walkway
            if p.mat == F: y = p.P[:, 1]; y = np.where(y < -.28, -.28 - .115 * (1 - np.exp(-(-.28 - y) / .115)), y); p.P[:, 1] = np.where(y > .50, .50 + .24 * (1 - np.exp(-(y - .50) / .24)), y); x = p.P[:, 0]; ax = np.abs(x); p.P[:, 0] = np.where(ax > 1.10, np.sign(x) * (1.10 + .22 * (1 - np.exp(-(ax - 1.10) / .22))), x)
        return o
    make("lobby_planter_palm", b, ao_dist=.3, limit=15500, note="long stone planter, taller palm at +x, brochure p11")


# ------------------------------------------------------------------ clipped tree
def planter_round():
    C = np.array([0, 0, 1.17]); A = np.array([.385, .385, .30])
    def b(L):
        o = []; R = .255; H = .80; g = rng("ball")
        prof = fillet([(0, .003), (R - .006, .003), (R, .008), (R, H - .19), (R - .004, H - .187), (R - .004, H - .183), (R, H - .180), (R, H), (R - .026, H), (R - .026, H - .06)], [0, .002, .002, .001, 0, 0, .001, .007, .004, 0], 2) if L == 0 else np.array([(0, .003), (R, .003), (R, H), (R - .026, H), (R - .026, H - .06)]); o.append(lathe(prof, (48, 24, 12)[L], "stone_beige", sa=40)); o.append(lathe([(R - .024, H - .05), (0, H - .045)], (32, 16, 8)[L], "soil"))
        if L < 2:
            for i in range(5): a = i * 1.35; e = np.array([math.cos(a) * .17, math.sin(a) * .17, 1.12]); P = spline([(math.cos(a) * .022, math.sin(a) * .022, H - .06), (math.cos(a + .4) * .03, math.sin(a + .4) * .03, H + .13), e], 6 if L == 0 else 3); o.append(limb(P, np.linspace(.013, .005, len(P)), (6, 4)[L], key=("b", i)))
        else: o.append(limb(np.array([(0, 0, H - .06), (0, 0, C[2] - .1)]), [.03, .045], 4, key="b"))
        ao = lambda X: np.clip(.34 + .66 * smoothstep(.62, 1.04, np.linalg.norm((X - C) / A, axis=1)) * (1 - .34 * smoothstep(.1, -.8, (X[:, 2] - C[2]) / A[2])), .22, 1); lump = lambda v: 1 + .045 * math.sin(3 * math.atan2(v[1], v[0]) + 2.2 * v[2]) + .035 * math.sin(5 * v[2] + 2.6 * v[0])
        fib = lambda i, n: (lambda z: np.array([math.sqrt(max(0, 1 - z * z)) * math.cos(i * 2.39996), math.sqrt(max(0, 1 - z * z)) * math.sin(i * 2.39996), z]))(1 - 2 * (i + .5) / n); W, H_ = SIZE["box0"]
        n = (54, 0, 0)[L]                                                         # dark inside
        for i in range(n): v = fib(i, n); o.append(patch(C + A * v * .74, v + g.normal(0, .25, 3), W * .86, H_ * .86, f"box{i % 2}", C, .3, 1, i, .34))
        n = (250, 84, 34)[L]; k = (.60, .98, 1.45)[L]                             # clipped surface: small domes, slightly tilted
        for i in range(n): v = fib(i, n); s = lump(v) * g.uniform(.90, .99); sc = k * g.uniform(.85, 1.15); o.append(patch(C + A * v * s, v / A + g.normal(0, (.62, .5, .3)[L], 3), W * sc, H_ * sc, f"box{i % 2}", C, (.15, .25, .3)[L], (2, 2, 1)[L], g.uniform(0, TAU), ao, tint=[g.uniform(.82, 1)] * 3))
        n = (620, 130, 0)[L]                                                      # shoots that have grown out since the last cut
        for i in range(n):
            v = fib(i + .37, n); d = norm(v / A * .38 + g.normal(0, .42, 3) + (0, 0, .25)); l = g.uniform(.055, .105) * (1, 1.5)[L]; e = g.normal(0, 1, 3); q = C + A * v * lump(v) * .93; t = g.uniform(.8, 1.0); o.append(sprig(q, d, e, l, l * .72, i, C, ao, (t * .98, t * .80, t * .60)))
        return o
    make("lobby_planter_round", b, ao_dist=.3, note="clipped tree in a cylindrical stone pot, brochure p12", extra=dict(name_en="Round planter with clipped tree", name_he="עציץ עגול עם עץ מעוצב"))


if __name__ == "__main__": run({"lobby_olive": olive_tree, "lobby_planter_palm": planter_palm, "lobby_planter_round": planter_round})
