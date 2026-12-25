"""Lobby seating: velvet tub chair and curved boucle sofa (p11), boucle sofa on a bronze frame (p12)."""
from furniture_lobby_lib import *


def tub_shell(half, hgt, thk, mat, n, m, nose=.09, nn=6, z0=.012, zin=.29, bulge=.018, seams=(), lean=0.0, seed=1, top_r=.10, tuck=.045):
    """wrap-around upholstered back. half = control points of the centre line from the back centre to the right nose (x >= 0),
    hgt(t), thk(t) = top height and half thickness over t = 0 (back centre) … 1 (nose tip)"""
    half = np.asarray(half, float); full = np.concatenate([half[:0:-1] * (-1, 1), half]); C = spline(full, 801); Ls = seglen(C)[-1]
    nz = nose / (Ls / 2); t = np.linspace(-1 + nz, 1 - nz, n); extra = [s + d for s in seams for d in (-.006 / (Ls / 2), 0, .006 / (Ls / 2))]; t = np.array(sorted([v for v in t if all(abs(v - s) > .016 / (Ls / 2) for s in seams)] + extra))
    e = np.sin(np.linspace(0, math.pi / 2, nn + 1))[1:]; t = np.r_[-(1 - nz) - nz * e[::-1], t, (1 - nz) + nz * e]; P = resample(C, 0, at=(t + 1) / 2); T = norm(np.gradient(resample(C, 0, at=np.clip((t + 1) / 2 + np.linspace(-1e-4, 1e-4, 3)[:, None], 0, 1).ravel()).reshape(3, -1, 2), axis=0)[1]); O = np.stack([T[:, 1], -T[:, 0]], 1)      # outward = right of the walking direction (left -> back -> right is CCW)
    u = np.clip((np.abs(t) - (1 - nz)) / nz, 0, 1); k = np.sqrt(np.maximum(0, 1 - u * u)); a = np.abs(t); H = hgt(a) - top_r * (1 - k); th = thk(a); X = np.empty((len(t), m, 3)); q0 = np.linspace(0, 1, 200)
    for i in range(len(t)):
        w, h = th[i], H[i]; r = min(top_r, .45 * h); zi = zin - (zin - .02) * float(smoothstep(.70, .86, a[i])); pts = [(w * .35, z0), (w - .022, z0 + .001), (w - .004, z0 + .03)] + [(w + bulge * math.sin(math.pi * v) ** .9 + lean * (v * (h - r)), z0 + .05 + v * (h - r - z0 - .05)) for v in (.12, .3, .5, .7, .88, 1.0)]
        ang = np.radians([18, 40, 62, 82, 98, 118, 140, 162]); off = lean * (h - r); pts += [(w * np.cos(x) + off * (1 - .3 * (1 - np.cos(x)) / 2), h - r + r * np.sin(x)) for x in ang] + [(-w + off * .6 - .004, h - r - .012), (-w - .010 + off * .3, (h - r) * .55 + zi * .45), (-w - .004, zi)]
        S = spline(np.array(pts), 160); s = seglen(S) / seglen(S)[-1]; X[i, :, :2] = P[i]; d_ = norm(np.gradient(S, axis=0)); w_ = np.r_[0, np.cumsum(np.hypot(np.diff(seglen(S)) / .065, np.degrees(np.arccos(np.clip((d_[1:] * d_[:-1]).sum(1), -1, 1))) / 13))]; q = np.interp(np.linspace(0, w_[-1], m), w_, s)      # rows closer together where the section bends
        if m <= 6: k_ = int(np.argmax(S[:, 1])); z_ = h - .62 * r; q = np.array([s[np.argmax(S[:, 1] > z0 + .02)], *([s[np.argmax(S[:, 1] > h * .45)]] if m == 6 else []), s[np.argmax(S[:, 1] > z_)], s[k_], s[k_ + np.argmax(S[k_:, 1] < z_)], 1.0])      # coarse LOD: rows on the feature lines (foot, bulge, shoulders, crown)
        Y = np.stack([np.interp(q, s, S[:, j]) for j in (0, 1)], 1); X[i, :, :2] += O[i] * (Y[:, 0] * (k[i] if u[i] > 0 else 1))[:, None]; X[i, :, 2] = Y[:, 1]
        if any(abs(t[i] - s_) < 1e-9 for s_ in seams):                 # sewn seam: pulled in 3.5 mm along the surface normal of the section
            d = norm(np.gradient(Y, axis=0)); X[i, :, :2] -= O[i] * (d[:, 1] * .0038)[:, None]; X[i, :, 2] += d[:, 0] * .0038
    sg = np.sign(t)[:, None]; kz = np.clip(1 - X[:, :, 2] / np.maximum(H, .2)[:, None], 0, 1) ** 2; X[:, :, :2] -= (T * sg)[:, None] * (tuck * smoothstep(0, 1, np.clip((np.abs(t) - (1 - 2.2 * nz)) / (2.2 * nz), 0, 1))[:, None] * kz)[:, :, None]
    return grid(X, mat, sa=50 if m > 6 else 120)


def superell(n, a, b, z0, z1, ev, ep, zc=.5):
    """soft block: superellipsoid on a quad sphere. n = divisions (nx, ny, nz); ev = roundness of the profile (top, bottom), ep = roundness in plan (0 box … 1 ellipsoid)"""
    n = (n, n, n) if np.isscalar(n) else n; G = [np.tan(np.linspace(-1, 1, k + 1) * math.pi / 4) for k in n]; P, T = [], []
    for ax in range(3):
        u, w = (ax + 1) % 3, (ax + 2) % 3
        for s in (-1, 1):
            o = len(P); A, B = np.meshgrid(G[u], G[w], indexing="ij"); v = np.empty((A.size, 3)); v[:, ax] = s; v[:, u] = A.ravel(); v[:, w] = B.ravel(); P += list(v); k = n[w] + 1
            for i in range(n[u]):
                for j in range(n[w]): q = [o + i * k + j, o + (i + 1) * k + j, o + (i + 1) * k + j + 1, o + i * k + j + 1]; q = q if s > 0 else q[::-1]; T += [[q[0], q[1], q[2]], [q[0], q[2], q[3]]]
    d = np.array(P); e = np.where(d[:, 2] >= 0, *ev) if not np.isscalar(ev) else np.full(len(d), ev); f = ((np.abs(d[:, 0]) ** (2 / ep) + np.abs(d[:, 1]) ** (2 / ep)) ** (ep / e) + np.abs(d[:, 2]) ** (2 / e)) ** (-e / 2); q = d * f[:, None]
    h = z1 - z0; z = q[:, 2]; Z = np.where(z >= 0, zc * h + z * (1 - zc) * h, zc * h + z * zc * h) + z0; return q[:, 0] * a, q[:, 1] * b, Z, np.array(T)


def soft_low(n, a, b, ep, rings, mat):
    """coarse soft block for LOD2: superellipse outlines (scale, z) from the floor up, closed by a cap; the bottom edge stays level"""
    t = (np.arange(n) + .5) * TAU / n; c, s = np.cos(t), np.sin(t); E = np.stack([a * np.sign(c) * np.abs(c) ** ep, b * np.sign(s) * np.abs(s) ** ep], 1)
    X = np.stack([np.stack([np.r_[E[i] * k, z] for k, z in rings] + [np.array([0, 0, rings[-1][1] + .014])]) for i in range(n)]); return grid(X, mat, cu=True, sa=120)


def finish(p, seam=None, var=.05, seed=0, grain=(0, 0, 1)):
    """metric unwrap + nap variation as vertex tint"""
    p = unwrap(p, seam, grain); f = noise3(p.P, 3.1, seed, 2); g = noise3(p.P, 9.0, seed + 5, 1); v = np.clip(1 - var + var * (.75 * f + .35 * g), 0, 1); p.C = np.repeat(v[:, None], 3, 1); return p


def pillow(w, h, t, mat, L, seed=0, tint=None, n=None):
    """loose square cushion standing in the x-z plane, thickness along y, sewn edge with ears, soft creases"""
    n = n or (16, 9, 3)[L]; x = np.sin(np.linspace(-1, 1, n + 1) * math.pi / 2); X, Y = np.meshgrid(x, x, indexing="ij"); ed = (1 - np.abs(X) ** 2.6) * (1 - np.abs(Y) ** 2.6); th = t / 2 * ed ** .5; pin = 1 - .075 * (1 - np.abs(X) ** 2) * np.abs(Y) ** 6 ; pin2 = 1 - .075 * (1 - np.abs(Y) ** 2) * np.abs(X) ** 6; U, V = X * w / 2 * pin2 * np.sqrt(1 - .20 * Y ** 4 * X ** 2), Y * h / 2 * pin * np.sqrt(1 - .20 * X ** 4 * Y ** 2)
    q = np.stack([U.ravel() * 6, V.ravel() * 6, np.zeros(U.size)], 1); c = noise3(q, 1.0, seed, 2).reshape(U.shape); rad = np.sin(np.arctan2(Y, X) * 9 + 3 * c) * (np.abs(np.maximum(np.abs(X), np.abs(Y))) ** 3) * (1 - np.maximum(np.abs(X), np.abs(Y)) ** 8); o = []
    for s in (-1, 1):
        d = th * (1 + .10 * c * ed) + .0035 * rad * (1 if L == 0 else 0); G = np.stack([U, s * d, V], -1); p = grid(G, mat, U=(x + 1) * w / 2, V=(x + 1) * h / 2, sa=75 if L < 2 else 120, convex=0 if L < 2 else -s)
        if L == 0:                                                  # the cloth falls steeply to the piping: a flat mapping drew the loops out up to 6 times there, this one stays below 1.25. Both sides share it, they are mirror images: so the points of the seam stay one
            if s < 0: q = unwrap(p.copy()); uv, tri = q.UV, p.T; assert len(q.T) == len(p.T) and np.abs(q.P[q.T] - p.P[p.T]).max() < 1e-4
            assert np.array_equal(p.T, tri); p.UV = uv.copy()
        p = p if s < 0 else p.flip(); o.append(p)
    p = merge(o); 
    if L == 0: e = np.concatenate([np.stack([U[:, 0], V[:, 0]], 1), np.stack([U[-1], V[-1]], 1)[1:], np.stack([U[::-1, -1], V[::-1, -1]], 1)[1:], np.stack([U[0, ::-1], V[0, ::-1]], 1)[1:-1]]); o = [p, tube(np.stack([e[:, 0], np.zeros(len(e)), e[:, 1]], 1), .0032, mat, 5, closed=True)]; p = merge(o); p.sa = 75
    v = .97 + .03 * noise3(p.P, 5, seed + 3); p.C = np.repeat(v[:, None], 3, 1) * (lin(tint) if tint else 1); return p


def loaf(a, b, z0, z1, ev, ep, zc, nu=170, nv=260):
    """dense surface of a superellipsoid with its poles left and right: i from -x to +x, j from the back over the top and the front to the floor"""
    th = np.linspace(.02, math.pi - .02, nu); ph = np.linspace(-.35, 1.5 * math.pi, nv); d = np.stack([-np.cos(th)[:, None] * np.ones(nv), -np.sin(th)[:, None] * np.cos(ph), np.sin(th)[:, None] * np.sin(ph)], -1)
    e = np.where(d[..., 2] >= 0, *ev); f = ((np.abs(d[..., 0]) ** (2 / ep) + np.abs(d[..., 1]) ** (2 / ep)) ** (ep / e) + np.abs(d[..., 2]) ** (2 / e)) ** (-e / 2); q = d * f[..., None]; h = z1 - z0; z = q[..., 2]
    return np.stack([q[..., 0] * a, q[..., 1] * b, np.where(z >= 0, zc * h + z * (1 - zc) * h, zc * h + z * zc * h) + z0], -1)


def dense(G, fn):
    """lift a dense surface along its normals"""
    n = norm(np.cross(np.gradient(G, axis=0), np.gradient(G, axis=1))); return G + n * fn(G.reshape(-1, 3), n.reshape(-1, 3)).reshape(G.shape[:2])[..., None]


def dress(p, var, seed, grain=(0, 0, 1)):
    """metric unwrap + nap tint of a piece with fixed normals"""
    q = finish(Piece(p.P, p.T, p.UV, p.mat, p.sa, p.w), None, var, seed, grain); assert len(q.T) == len(p.T); same = np.abs(q.P[q.T] - p.P[p.T]).max(); assert same < 1e-4, same
    return soup(q, p.CN, q.C[q.T] * p.CD[..., None])


# brightness of the wall of a joint over the depth below the surface of the cushion (m)
TONE = ((-.030, -.003, .008, .017), (.07, .15, .48, 1))


def armchair():
    M = "velvet_taupe"
    def b(L):
        n, m, nn = ((58, 31, 7), (25, 15, 4), (9, 5, 2))[L]
        half = [(0, -.372), (.17, -.362), (.315, -.300), (.405, -.185), (.430, -.045), (.424, .075), (.405, .178)]
        hgt = curve([0, .2, .38, .55, .72, .88, 1], [.72, .716, .692, .640, .572, .525, .505]); hg = lambda a: np.array([np.mean(hgt(np.clip(x + np.linspace(-.09, .09, 9), 0, 1))) for x in np.atleast_1d(a)])
        sh = tub_shell(half, hg, curve([0, .5, 1], [.078, .086, .092]), M, n, m, nose=.095, nn=nn, seams=(-.46, .46) if L == 0 else (), bulge=.020, zin=.30, top_r=.108)
        if L == 2:
            s = soft_low(12, .468, .425, .62, [(.90, .012), (.985, .07), (1, .22), (.93, .34), (.66, .405)], M); s.P[:, 1] += .05; s.P[:, 2] -= .024 * smoothstep(-.1, .5, s.P[:, 1]) * smoothstep(.2, .42, s.P[:, 2]); return [finish(sh, None, .05, 2), finish(s, None, .05, 7, (0, 1, 0))]
        displace(sh, lambda q, N: .0022 * noise3(q, 7.5, 3, 2)); sh = finish(sh, None, .05, 2)
        G = loaf(.468, .425, .012, .425, (.52, .26), .70, .40); x, y, z = G[..., 0], G[..., 1] + .05, G[..., 2]; f = smoothstep(-.1, .5, y); z = z - .024 * f * smoothstep(.2, .42, z) + .012 * (1 - (x / .47) ** 2) * smoothstep(.3, .42, z) * (1 - f)
        G = dense(np.stack([x, y, z], -1), lambda q, N: (.0030 * noise3(q * (1, 1, .6), 6.5, 9, 2) + .0020 * np.sin(q[:, 0] * 46 + 2.4 * noise3(q, 5, 2)) * smoothstep(-.02, -.20, q[:, 1])) * smoothstep(0, .08, q[:, 2]))
        s = nest(G, np.stack(np.meshgrid(np.arange(G.shape[0]), np.arange(G.shape[1]), indexing="ij"), -1), sh, M, gap=.006, step=(.036, .090)[L], chord=(.0007, .004)[L], size=((.026, .080), (.06, .20))[L], rows=((60, 30, 0), (0,))[L], key=3); fn = s.fn; s = dress(s, .05, 7, (0, 1, 0))
        sh = cut(sh, fn, ((-.003, .008), (.004,))[L], TONE, -.034, (None, .35)[L])
        o = [sh, s]
        if L == 0: o.append(prism(Polygon(fillet([(-.34, -.33), (.34, -.33), (.36, .30), (-.36, .30)], .16, 6, True)), [(0, 0), (0, .02)], "plastic_black"))
        return o
    make("lobby_armchair", b, note="faces +y; velvet tub chair of brochure p11", ao_dist=.35)


def bend(P, R):
    """bend a straight body along x around a vertical axis at (0, +R): y stays the radial offset"""
    P = np.asarray(P, float); a = P[..., 0] / R; r = R - P[..., 1]; return np.stack([r * np.sin(a), R - r * np.cos(a), P[..., 2]], -1)


def sofa_curved():
    M, R = "boucle_cream", 3.5
    def b(L):
        n, m, nn = ((76, 30, 7), (32, 14, 4), (9, 5, 2))[L]
        flat_half = np.array([(0, -.415), (.35, -.415), (.70, -.408), (.95, -.372), (1.105, -.265), (1.165, -.11), (1.168, .04), (1.150, .17)]); half = bend(np.c_[flat_half, np.zeros(len(flat_half))], R)[:, :2]; half[0, 0] = 0
        hgt = curve([0, .3, .52, .68, .80, .92, 1], [.74, .737, .717, .662, .592, .537, .515]); hg = lambda a: np.array([np.mean(hgt(np.clip(x + np.linspace(-.07, .07, 9), 0, 1))) for x in np.atleast_1d(a)])
        sh = tub_shell(half, hg, curve([0, .6, 1], [.095, .100, .100]), M, n, m, nose=.11, nn=nn, seams=(-.55, 0, .55) if L == 0 else (), bulge=.024, zin=.30, top_r=.125, tuck=.05)
        # seat: loaf (section in y-z along x) with round ends that reach into the arms, three panels with sewn seams
        W2, e, js, cy, cz = 1.215, .24, (-.42, .42), .05, .20; end = lambda x: np.sqrt(np.maximum(0, 1 - np.clip((np.abs(x) - (W2 - e)) / e, 0, 1) ** 2.6)) ** (1 / 1.3)
        def loft(xs, S, pill=.006):
            j = np.abs(xs[:, None] - js).min(1); d = norm(np.gradient(S, axis=0)); Y = S[None] - np.stack([-d[:, 1], d[:, 0]], 1)[None] * (pill * np.exp(-(j / .05) ** 2))[:, None, None]; k = end(xs)[:, None]; return bend(np.stack([xs[:, None] * np.ones(len(S)), cy + (Y[..., 0] - cy) * (.25 + .75 * k), np.where(Y[..., 1] > cz, cz + (Y[..., 1] - cz) * (.35 + .65 * k), Y[..., 1])], -1), R)
        if L == 2: s = grid(loft(np.array([-1.215, -1.14, -.78, -.26, .26, .78, 1.14, 1.215]), np.array([(-.40, .412), (-.10, .424), (.20, .420), (.405, .330), (.445, .205), (.415, .015)])), M, sa=75, convex=1); o = [finish(sh, None, .035, 12), finish(s, None, .035, 17, (0, 1, 0))]
        else:
            displace(sh, lambda q, N: .0028 * noise3(q, 6.0, 13, 2) * smoothstep(1.2, .9, np.abs(q[:, 0]))); sh = finish(sh, None, .035, 12)
            q = np.sin(np.linspace(0, math.pi / 2, 90))[1:] ** (2 / 2.6) * e; xs = np.r_[-(W2 - e) - q[::-1], np.linspace(-(W2 - e), W2 - e, 281), (W2 - e) + q]; S = spline(np.array([(-.36, .20), (-.36, .36), (-.27, .415), (-.05, .428), (.17, .422), (.32, .394), (.415, .322), (.445, .220), (.438, .115), (.412, .035), (.37, .010), (.20, .010)]), 200)
            G = dense(loft(xs, S), lambda q, N: .0042 * noise3(q * (1, 1, .7), 5.0, 19, 2) * smoothstep(0, .08, q[:, 2])); uv = np.stack([xs[:, None] * np.ones(len(S)), np.ones((len(xs), 1)) * seglen(S)], -1)
            s = nest(G, uv, sh, M, gap=.006, z0=.0130, step=(.040, .100)[L], chord=(.0009, .005)[L], size=((.026, .085), (.07, .22))[L], rows=((60, 30, 0), (0,))[L], seams=[(j, .010, .0042) for j in js] if L == 0 else (), key=5); fn = s.fn; s = dress(s, .035, 17, (0, 1, 0))
            sh = cut(sh, fn, ((-.003, .008), (.004,))[L], TONE, -.034, (None, .35)[L]); o = [sh, s]
        for (x, y, rz, rx, ry, z), w, c, sd in (((.70, -.185, 171, -24, 4, .612), .44, "#efe2d3", 4), ((-.76, -.165, 190, -27, -6, .600), .42, "#f5efe6", 8)): o.append(pillow(w, w * .97, .20, M, L, sd, c).ry(ry).rx(rx).rz(rz).move(*bend(np.array([x, y, z]), R)))
        if L == 0: base = bend(np.c_[fillet([(-1.05, -.36), (1.05, -.36), (1.05, .24), (-1.05, .24)], .2, 8, True), np.zeros(36)], R)[:, :2]; o.append(prism(Polygon(base), [(0, 0), (0, .02)], "plastic_black"))
        dy = -.02; return group(o, lambda p: p.move(0, dy))
    make("lobby_sofa", b, note="faces +y (concave side); two loose cushions; brochure p11", ao_dist=.35)


def piping(pts, mat, closed=True, r=.0032):
    return tube(pts, r, mat, 5, closed=closed).ghost()


def sofa_leg():
    """p12: slab arms and back with piped edges, one bench cushion, loose cushions, bronze frame with splayed blade legs"""
    M, B = "boucle_cream", "bronze_dark"; W, D = 2.2, .95; z0, aw, ah, bh = .180, .235, .605, .66
    def b(L):
        o = []; sg = (3, 2, 1)[L]; co = lambda a, c, d: (a, c, d)[L]
        def soft(c, size, r, bulge, core, key, mat=M, tint=None):
            p = rbox((0, 0, 0), size, r, mat, sg, bulge, core, uv=False, sa=75)
            if L < 2: displace(p, lambda q, N: .0025 * noise3(q + 3.7 * key, 7, key, 2))
            uv_box(p, rnd_off(key)); v = np.clip(.965 + .035 * noise3(p.P, 4, key, 2), 0, 1); p.C = np.repeat(v[:, None], 3, 1) * (lin(tint) if tint else 1); return p.move(*c)
        iw = W - 2 * aw
        if L == 2:
            T = lambda c, s_, t="#f7f4ee": o.append(cbox(c, s_, M, .03, sa=75).tint(t))
            for sx in (-1, 1): T((sx * (W / 2 - aw / 2 - .006), 0, z0), (aw, D - .015, ah - z0))
            T((0, -D / 2 + .11, z0), (iw + .02, .20, bh - z0)); T((0, .075, z0 + .004), (iw + .01, D - .19, .264)); o.append(cbox((0, -.19, .44), (iw - .12, .16, .36), M, 0, faces="xXYZ").rx(-14, (0, -.17, .43)).tint("#efe6da"))
            o.append(cbox((0, 0, z0 - .018), (W - .06, D - .06, .018), B, 0, faces="xXyY"))
            for sx in (-1, 1):
                for sy in (-1, 1): o.append(cbox((sx * (W / 2 - .05), sy * (D / 2 - .06), 0), (.026, .02, z0), B, 0, faces="xXyY"))
            return o
        body = []
        for sx in (-1, 1):                                                          # arms: slightly flared slabs
            a = soft((0, 0, 0), (aw, D - .015, ah - z0), .055, (.010, .008, .010), co((1, 5, 3), (1, 2, 2), 1), 11 + sx); k = a.P[:, 2] / (ah - z0); a.P[:, 0] += sx * .012 * k; body.append(a.move(sx * (W / 2 - aw / 2 - .012), .0, z0))
            if L == 0:                                                              # piping: outline of the front and the outer face, snapped to the upholstery
                x0, x1 = sx * (W / 2 - aw + .004), sx * (W / 2 - .018); q = fillet([(x0, z0 + .03), (x1, z0 + .03), (x1, ah - .034), (x0, ah - .034)], .042, 5, True); q = subdivide(q, .10); q[:, 0] += sx * .012 * (q[:, 1] - z0) / (ah - z0); o.append(piping(snap(np.stack([q[:, 0], np.full(len(q), D / 2 + .01), q[:, 1]], 1), a, .0010), M))
                q = fillet([(-D / 2 + .045, z0 + .045), (D / 2 - .050, z0 + .045), (D / 2 - .050, ah - .045), (-D / 2 + .045, ah - .045)], .060, 6, True); q = subdivide(q, .10); o.append(piping(snap(np.stack([np.full(len(q), sx * (W / 2 + .03)), q[:, 0], q[:, 1]], 1), a, .0010), M))
        bk = soft((0, 0, 0), (iw + .03, .20, bh - z0), .06, (0, .012, .010), co((7, 1, 2), (3, 1, 1), 1), 21); bk.P[:, 1] -= .035 * bk.P[:, 2] / (bh - z0) * 0 + 0; body.append(bk.move(0, -D / 2 + .108, z0))
        base = soft((0, .06, z0 + .004), (iw + .02, D - .20, .125), .035, (0, .006, 0), co((4, 1, 1), (2, 1, 1), 1), 31); body.append(base)
        cu = soft((0, .085, z0 + .118), (iw - .006, D - .235, .150), .060, (.004, .016, .020), co((9, 4, 1), (4, 2, 1), 1), 41); body.append(cu)
        o += [cut(p, signed([q for q in body if q is not p]), ((.0040, .0150), (.0090,))[L], ((-.0010, .0030, .0070, .0150), (.10, .22, .62, 1)), -.025) for p in body]      # joints: both sides get darker towards the bottom; what lies deep in a neighbour is left out
        if L == 0:
            for z in (z0 + .118 + .030, z0 + .118 + .120): yf = .085 + (D - .235) / 2; q = fillet([(-iw / 2 + .002, yf - .13), (-iw / 2 + .002, yf + .004), (iw / 2 - .002, yf + .004), (iw / 2 - .002, yf - .13)], [0, .062, .062, 0], 5); q = subdivide(q, .075, False); o.append(piping(snap(np.c_[q, np.full(len(q), z)], cu, .0012), M, False))
        n = 4 if L < 2 else 0
        for i, (x, w, rz, rx, ry, c) in enumerate(((-.62, .50, 184, -21, 3, "#fbf7f0"), (-.20, .46, 176, -25, -5, "#efe4d6"), (.24, .47, 186, -22, 4, "#f7f0e6"), (.66, .50, 174, -20, -3, "#ece0d0"))[:n]): o.append(pillow(w, w * .88, .19, M, L, 50 + i, c, (12, 6)[L]).ry(ry).rx(rx).rz(rz).move(x, -.155 + .02 * (i % 2), .632 if i % 3 else .640))
        # frame: rail + four splayed blade legs flowing out of the corners
        rx_, ry_ = W / 2 - .045, D / 2 - .05; ring = fillet([(-rx_, -ry_), (rx_, -ry_), (rx_, ry_), (-rx_, ry_)], .05, (4, 2, 1)[L], True)
        o.append(sweep(np.c_[ring, np.full(len(ring), z0 - .009)], fillet([(-.016, -.009), (.016, -.009), (.016, .009), (-.016, .009)], .002, 1, True) if L == 0 else [(-.016, -.009), (.016, -.009), (.016, .009), (-.016, .009)], B, closed=True, sa=30))
        for sx in (-1, 1):
            for sy in (-1, 1):
                top = np.array([sx * (rx_ - .035), sy * (ry_ - .02), z0 - .006]); bot = np.array([sx * (rx_ + .020), sy * (ry_ + .012), 0.0]); mid = top + (bot - top) * .22 + np.array([sx * .012, sy * .006, .004]); C = spline([top - np.array([sx * .045, 0, .001]), top, mid, bot], (12, 6, 2)[L]) if L < 2 else np.array([top, bot])
                wd = np.interp(np.linspace(0, 1, len(C)), [0, .25, .4, 1], [.55, 1.25, 1, .62])
                if L < 2: X = np.array([[c + np.array([dx * w, dy, 0]) for dx, dy in ((-.019, -.011), (.019, -.011), (.019, .011), (-.019, .011))] for c, w in zip(C, wd)]); X[-1, :, 2] = .003; X[-2, :, 2] = np.maximum(X[-2, :, 2], .006)
                else: X = np.array([[c + np.array([dx * w, dy, 0]) for dx, dy in ((-.019, -.011), (.019, -.011), (.019, .011), (-.019, .011))] for c, w in zip(C, (1.1, .62))])
                g = grid(X, B, cv=True, sa=40); g = g if check(merge([g])) is None and np.einsum("ij,ij->i", tri_normals(g.P, g.T)[0], g.P[g.T].mean(1) - g.P.mean(0) * (1, 1, 0) - (0, 0, 1) * g.P[g.T].mean(1)[:, 2:]).mean() > 0 else g.flip(); o.append(g)
                if L == 0: o.append(cbox((bot[0], bot[1], 0), (.022, .02, .004), "plastic_black", .001))
        return o
    make("lobby_sofa_leg", b, note="faces +y; four loose back cushions; brochure p12", ao_dist=.35)


if __name__ == "__main__": run({"lobby_armchair": armchair, "lobby_sofa": sofa_curved, "lobby_sofa_leg": sofa_leg})
