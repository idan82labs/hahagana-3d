"""Goods of the yard: catalogue assets (LOD0-2) for everything that occurs often, builders for the single things that stay in the site GLB.

Assets stand on z = 0, centred on their footprint, long side along local x, front to +y.  No company names or logos: prints are plain colour bands."""
from build_near_yard_lib import *
from build_near_yard_lib import _norm
from build_near_yard_fences import border, line, off


def place(p, fn, x, y, z, rot=0.0, *a, **k):
    """build a local object with fn(part, ...) and add it to part p at x, y, z, turned by rot degrees"""
    t = Kit().part("t"); fn(t, *a, **k); c, s = math.cos(math.radians(rot)), math.sin(math.radians(rot)); R = np.array([[c, s, 0], [-s, c, 0], [0, 0, 1]])
    for m, b in t.b.items():
        q = p.b[m]; P = np.concatenate(b["p"]) @ R + [x, y, z]; q["p"].append(P); q["n"].append(np.concatenate(b["n"]) @ R)
        for i in ("uv", "c", "o", "pane"): q[i].append(np.concatenate(b[i]))
        q["i"].append(np.concatenate(b["i"]) + q["k"]); q["k"] += len(P)


def cube(p, mat, x0, x1, y0, y1, z0, z1, c, faces="xXyYZ", ao=(1.0, 1.0)):
    """axis-parallel box with its own ambient occlusion at the lower and the upper edge"""
    C = lambda z: np.r_[c[:3], c[3] * (ao[0] if z == z0 else ao[1])]; V = {"x": ((x0, y1, z0), (x0, y0, z0), (x0, y0, z1), (x0, y1, z1)), "X": ((x1, y0, z0), (x1, y1, z0), (x1, y1, z1), (x1, y0, z1)), "y": ((x0, y0, z0), (x1, y0, z0), (x1, y0, z1), (x0, y0, z1)), "Y": ((x1, y1, z0), (x0, y1, z0), (x0, y1, z1), (x1, y1, z1)), "Z": ((x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1)), "z": ((x0, y1, z0), (x1, y1, z0), (x1, y0, z0), (x0, y0, z0))}
    for f in faces: q = V[f]; uv = [(a[0], a[1]) if f in "zZ" else ((a[1], a[2]) if f in "xX" else (a[0], a[2])) for a in q]; p.quad(mat, *q, uv=uv, color=np.array([C(a[2]) for a in q]))


# ---------------------------------------------------------------- pallets, bags, blocks
def pallet(p, lod=0, x=1.2, y=1.0, z=0.0, seed=0, tone="#b79c78"):
    """timber pallet 1.2 x 1.0 x 0.144"""
    w = "yard_wood"; c = lambda i, k=1.0: col(w, tone, k * (.82 + .3 * rnd(i, seed, 2)))
    if lod == 2: cube(p, w, -x / 2, x / 2, -y / 2, y / 2, z, z + .144, col(w, tone, .8), "xXyYZ", (.5, 1)); return
    n = 5 if lod == 1 else 7; bw = .14 if lod == 1 else .098
    for i in range(n): u = -x / 2 + bw / 2 + (x - bw) * i / (n - 1) + (.012 * (rnd(i, seed) - .5) if 0 < i < n - 1 else 0); cube(p, w, u - bw / 2, u + bw / 2, -y / 2, y / 2, z + .122, z + .144, c(i), "xXyYZz" if lod == 0 else ("xXZz" if lod == 3 else "xXyYZ"), (.8, 1))
    for j in (-1, 0, 1):
        v = j * (y / 2 - .05)
        if lod: cube(p, w, -x / 2, x / 2, v - .05, v + .05, z, z + .122, c(j + 9, .75), "xXyY", (.45, .7)); continue
        cube(p, w, -x / 2, x / 2, v - .05, v + .05, z + .10, z + .122, c(j + 9, .85), "xXyYz", (.6, .7)); cube(p, w, -x / 2, x / 2, v - .05, v + .05, z, z + .022, c(j + 19, .85), "xXyYZ", (.45, .6))
        for u in (-x / 2 + .07, 0, x / 2 - .07): cube(p, w, u - .07, u + .07, v - .05, v + .05, z + .022, z + .10, c(u * 9 + j + 29, .8), "xXyY", (.5, .6))


def pillow(p, mat, c, sx, sy, sz, rot, tint, bulge=.05, n=8, print_c=None):
    """filled bag: rounded slab, three rings and a top centre"""
    a = np.arange(n) * 2 * math.pi / n + math.pi / n; e = lambda k: np.stack([np.sign(np.cos(a)) * np.abs(np.cos(a)) ** .45 * sx / 2 * k, np.sign(np.sin(a)) * np.abs(np.sin(a)) ** .45 * sy / 2 * k], 1); R = [np.c_[e(.93), np.zeros(n)], np.c_[e(1 + bulge), np.full(n, sz * .45)], np.c_[e(.84), np.full(n, sz * .93)], np.array([[0, 0, sz * 1.03]])]; P = np.concatenate(R); ca, sa = math.cos(math.radians(rot)), math.sin(math.radians(rot)); P = np.stack([P[:, 0] * ca - P[:, 1] * sa + c[0], P[:, 0] * sa + P[:, 1] * ca + c[1], P[:, 2] + c[2]], 1); I = []
    for r in (0, 1):
        for j in range(n): k = (j + 1) % n; I += [[r * n + j, r * n + k, r * n + n + k], [r * n + j, r * n + n + k, r * n + n + j]]
    I += [[2 * n + j, 2 * n + (j + 1) % n, 3 * n] for j in range(n)]; ce = np.array([c[0], c[1], c[2] + sz * .4]); N = _norm((P - ce) * [1, 1, 2.6]); C = np.tile(np.r_[tint, 1.0], (len(P), 1)); C[:n, 3] = .45; C[:n, :3] *= .8; C[n:2 * n, 3] = .9; p.tris(mat, P, P[:, :2] + P[:, 2:], I, N, C)


def sacks(p, lod=0, tint="#e9e7e2", stripe="#b8433c", layers=6, mat="yard_film", h=.125, seed=0, base=True, second=None):
    """pallet with bags, five in a layer, alternating"""
    if base: pallet(p, lod, seed=seed)
    z = .144 if base else 0; t0 = col(mat, tint)[:3]; t1 = col(mat, second)[:3] if second else t0; st = col("yard_plastic", stripe)
    if lod == 2: cube(p, mat, -.58, .58, -.49, .49, z, z + layers * h, np.r_[t0 * .92, 1], ao=(.5, 1)); return
    if lod == 1:
        for i in range(layers // 2 + layers % 2): g = i * 2 * h; hh = min(2 * h, layers * h - g); pillow(p, mat, (0, 0, z + g), 1.17, .99, hh, 0, t0 * (.9 + .15 * rnd(i, seed)), .02, 12)
        cube(p, "yard_plastic", -.35, .35, -.507, .507, z + .16, z + layers * h - .12, st, "yY"); return
    for i in range(layers):
        L = [(-.4, .25, 90), (0, .25, 90), (.4, .25, 90), (-.3, -.3, 0), (.3, -.3, 0)] if i % 2 == 0 else [(-.4, -.25, 90), (0, -.25, 90), (.4, -.25, 90), (-.3, .3, 0), (.3, .3, 0)]
        for j, (x, y, r) in enumerate(L):
            k = rnd(i, j, seed); pillow(p, mat, (x + .02 * (k - .5), y + .02 * (rnd(j, i, seed) - .5), z + i * h), .60, .41, h * 1.08, r + 4 * (k - .5), (t0 if rnd(i, j, seed, 4) > .35 else t1) * (.86 + .2 * k), .03)
            s = 1 if y > 0 else -1; yy = s * .512; X = (.13 if r else .20) * (.8 + .4 * k); zz = z + i * h + h * .22; q = [(x - X, yy, zz), (x + X, yy, zz), (x + X, yy, zz + h * .42), (x - X, yy, zz + h * .42)]; p.quad("yard_plastic", *(q if s < 0 else q[::-1]), color=st)


def wrapped(p, lod=0, tint="#dcd6cf", second="#b8453d", layers=7, h=.125, seed=0):
    """pallet of bags in stretch film: one soft body, a bulge per layer, pale streaks of the film, knot on top"""
    pallet(p, lod, seed=seed); z = .144; H = layers * h; f = "yard_film"; t0, t1 = lin(tint), lin(second)
    if lod == 2: cube(p, f, -.58, .58, -.49, .49, z, z + H, np.r_[np.clip((t0 * .75 + t1 * .25) / .94, 0, 1), 1], ao=(.5, 1)); return
    n, m = ((28, layers * 2 + 1), (12, 5))[lod]; a = np.linspace(0, 2 * math.pi, n + 1) + .05; v = np.linspace(0, 1, m); A, V = np.meshgrid(a, v, indexing="ij"); sq = (np.abs(np.cos(A)) ** 9 + np.abs(np.sin(A)) ** 9) ** (-1 / 9); b = 1 + (.018 * np.sin(V * layers * 2 * math.pi - 1.2) if lod == 0 else 0) + .035 * (vn(np.cos(A) * 2 + 5, V * 4 + np.sin(A) * 2, seed) - .5) - .06 * ss(.88, 1, V); P = np.stack([np.cos(A) * sq * .585 * b, np.sin(A) * sq * .495 * b, z + V * H], -1); P[-1] = P[0]
    L = np.floor(V * layers * .999); w = ss(.45, .6, vn(np.round(np.cos(A) * 2.4 + 9 + L * .5), np.round(np.sin(A) * 2.4) + L * 3.7, seed + 1)); c = t0 * (1 - w[..., None]) + t1 * w[..., None]; c = c * (.86 + .22 * vn(L * 3.1, np.cos(A) * 3 + 4, seed + 2))[..., None]; k = np.clip(.42 * ss(.45, .75, fbm(np.cos(A) * 3 + V * 5, np.sin(A) * 3 + V * 2.5, seed + 3)) + .22, 0, .75); c = mix(c, lin("#e6eaec"), k); ao = np.clip(.72 + .28 * np.sin(V * layers * 2 * math.pi - 1.2), .5, 1) * (.55 + .45 * V ** .5) if lod == 0 else .55 + .45 * V ** .5
    grid(p, f, P, np.stack([A * .5, P[..., 2]], -1), np.concatenate([np.clip(c / .94, 0, 1), ao[..., None]], -1), flip=True); R = np.array([1, .62, .2, 0]) if lod == 0 else np.array([1, 0]); A2, R2 = np.meshgrid(a, R, indexing="ij"); rim = P[:, -1]; Q = np.stack([rim[:, None, 0] * R2, rim[:, None, 1] * R2, z + H + np.interp(R2, [0, .2, .62, 1], [.09, .035, .025, 0]) + .03 * (vn(np.cos(A2) * R2 * 4, np.sin(A2) * R2 * 4 + 7, seed + 5) - .5) * (R2 < .95)], -1); Q[-1] = Q[0]; c = t0 * .7 + t1 * .3; k = np.clip(.35 + .5 * vn(np.cos(A2) * R2 * 5, np.sin(A2) * R2 * 5, seed + 6), 0, .8); grid(p, f, Q, Q[..., :2], np.concatenate([np.clip(mix(np.broadcast_to(c, Q.shape), lin("#eceff0"), k) / .94, 0, 1), np.ones(k.shape + (1,))], -1), flip=True)


def blocks(p, lod=0, seed=0, layers=5, tone="#a9a7a1", nx=3, ny=5, top=()):
    """hollow concrete blocks 0.4 x 0.2 x 0.2, stacked to a cube; top = (i, j) places of single blocks lying on it"""
    m = "yard_concrete"; X, Y = nx * .4 / 2, ny * .2 / 2; H = layers * .2; dk = col(m, "#5a5853", 1, .45)
    if lod == 2: cube(p, m, -X, X, -Y, Y, 0, H, col(m, tone, .92), ao=(.55, 1)); return
    for k in range(layers):
        g = .010 * (rnd(k, seed, 3) - .5); z0, z1, a = k * .2, k * .2 + .2, (.62 if k == 0 else .84, 1.0)
        if lod: cube(p, m, -X + g, X + g, -Y + g, Y + g, z0, z1, col(m, tone, .90 + .16 * rnd(k, seed)), "xXyYZ" if k == layers - 1 else "xXyY", a); continue
        for i in range(nx): [cube(p, m, -X + i * .4 + g, -X + i * .4 + .4 + g, -Y + g, Y + g, z0, z1, col(m, tone, .86 + .22 * rnd(i, k, ord(q), seed)), q, a) for q in "yY"]
        for j in range(ny): [cube(p, m, -X + g, X + g, -Y + j * .2 + g, -Y + j * .2 + .2 + g, z0, z1, col(m, tone, .84 + .22 * rnd(j, k + 9, ord(q), seed)), q, a) for q in "xX"]
        if k == layers - 1: cube(p, m, -X + g, X + g, -Y + g, Y + g, z0, z1, col(m, tone, 1.04), "Z")
    for i in range(nx * 2):
        for j in range(ny):
            if (i // 2, j) in top: continue
            x, y = -X + .1 + i * .2, -Y + .1 + j * .2; p.quad(m, (x - .070, y - .062, H + .002), (x + .070, y - .062, H + .002), (x + .070, y + .062, H + .002), (x - .070, y + .062, H + .002), color=dk)
    for i, j in top:
        x, y = -X + .2 + i * .4 + .02 * (rnd(i, j, seed + 5) - .5), -Y + .1 + j * .2; cube(p, m, x - .196, x + .196, y - .096, y + .096, H, H + .197, col(m, tone, .84 + .26 * rnd(i, j + 7, seed)), "xXyYZ", (.7, 1))
        if lod == 0: [p.quad(m, (u - .070, y - .062, H + .199), (u + .070, y - .062, H + .199), (u + .070, y + .062, H + .199), (u - .070, y + .062, H + .199), color=dk) for u in (x - .1, x + .1)]


# ---------------------------------------------------------------- packs of boards
BOARDS = dict(print=("#cbbfa9", "#3a7fbd", "#8f877c", "#6d6458", "#dfe9f0"), pinkprint=("#cda99d", "#4a7fae", "#b39a90", "#7a5a50", "#e6ecef"), teal=("#2f7f78", "#cfe3df", "#6f9f99", "#e6efec", "#2b6b66"), white=("#e6e8e4", "#dfe4df", "#dfe3df", "#2f4f47", "#26282a"), navy=("#2b3f86", "#b5352f", "#8fc7bb", "#e9ebee", "#e9ebee"),
              grey=("#c3bdb2",) * 2 + ("#aca395", None, None), mauve=("#b59aa9",) * 2 + ("#94607f", None, None), green=("#79b3ab",) * 2 + ("#3b968d", None, None), beige=("#cdb3a0",) * 2 + ("#c09a86", None, None), pink=("#d79fc3",) * 2 + ("#de6fb6", None, None), blue=("#5c97c0",) * 2 + ("#4a87b3", None, None))


def boards(p, lod=0, kind="print", h=.47, bearers=True, top_bearers=False, X=1.25, Y=.625, seed=0):
    """pack of boards 2.5 x 1.25 m on bearers; printed film as plain colour bands"""
    a, b, t, d1, d2 = BOARDS[kind]; m, w = "yard_board", "yard_wood"; z = .07 if bearers else 0; printed = d1 is not None; f = "yard_film" if printed else m
    if lod == 2: cube(p, m, -X, X, -Y, Y, 0, z + h, col(m, mix_hex(a, b)), "xXyY", (.6, 1)); cube(p, m, -X, X, -Y, Y, 0, z + h, col(m, t), "Z"); return
    if bearers:
        if lod: cube(p, w, -X + .1, X - .1, -Y + .06, Y - .06, 0, z, col(w, "#4d4336", 1, .4), "xXyY")
        else: [cube(p, w, x - .045, x + .045, -Y + .01, Y - .01, 0, z, col(w, "#b39a76", .8 + .3 * rnd(x, seed)), "xXyY", (.5, .6)) for x in (-1.05, -.35, .35, 1.05)]; cube(p, w, -X + .15, X - .15, -Y + .12, Y - .12, 0, z, col(w, "#2f2a24", 1, .3), "xXyY")
    if printed or lod:
        cube(p, f, -X, X, -Y, Y, z, z + h * .46, col(f, b), "xXyY", (.7, 1)); cube(p, f, -X, X, -Y, Y, z + h * .46, z + h, col(f, a), "xXyY")
    else:
        n = 6
        for i in range(n): e = lambda k: .009 * (rnd(i, k, seed) - .5); g = .0025; cube(p, m, -X + e(1), X + e(2), -Y + e(3), Y + e(4), z + h * i / n + g, z + h * (i + 1) / n, col(m, a, .88 + .2 * rnd(i, seed, 7)), "xXyY", (.72, 1))
        cube(p, m, -X + .02, X - .02, -Y + .02, Y - .02, z, z + h - .01, col(m, a, .4, .5), "xXyY")
    n = 4 if lod == 0 else 1; xs, ys = np.linspace(-X, X, n + 1), np.linspace(-Y, Y, max(2, n // 2 + 1)); P = np.stack([*np.meshgrid(xs, ys, indexing="ij"), np.full((len(xs), len(ys)), z + h)], -1); k = .90 + .2 * fbm(P[..., 0] * 1.3 + seed, P[..., 1] * 1.3, 5 + seed); C = np.concatenate([np.clip(lin(t) * k[..., None] / .94, 0, 1), np.ones(k.shape + (1,))], -1); grid(p, m if not (printed and kind in ("teal", "white")) else f, P, P[..., :2], C, N=(0, 0, 1.0))
    if lod: return
    if printed:                                                                                                                         # abstract print: dashes on both bands, a label, film folds
        o = .003; c1, c2 = col(f, d1), col(f, d2)
        for s in (-1, 1):
            Q = lambda x0, x1, z0, z1, c: p.quad(f, *(((x0, s * (Y + o), z0), (x1, s * (Y + o), z0), (x1, s * (Y + o), z1), (x0, s * (Y + o), z1)) if s < 0 else ((x1, s * (Y + o), z0), (x0, s * (Y + o), z0), (x0, s * (Y + o), z1), (x1, s * (Y + o), z1))), color=c)
            for i in range(5): x = -X + .10 + i * .49; Q(x, x + .30 + .06 * (i % 2), z + h * .64, z + h * .80, c1); Q(x + .05, x + .36, z + h * .16, z + h * .30, c2)
            Q(-.08, .08, z + h * .38, z + h * .66, col(f, "#f3f4f3")); Q(-.05, .05, z + h * .44, z + h * .50, col(f, "#4d5a66"))
            for i in range(1, 5): x = -X + i * .5; Q(x - .004, x + .004, z + .01, z + h - .01, col(f, mix_hex(a, "#3b3a38"), 1, .8))
        for s in (-1, 1):
            for y in (-.42, .12): q = ((s * (X + o), y, z + h * .62), (s * (X + o), y + .28, z + h * .62), (s * (X + o), y + .28, z + h * .80), (s * (X + o), y, z + h * .80)); p.quad(f, *(q if s > 0 else q[::-1]), color=c1)
    if top_bearers: [cube(p, w, x - .04, x + .04, -Y + .03, Y - .03, z + h, z + h + .05, col(w, "#b7a284"), "xXyYZ") for x in (-.95, .05, .9)]


def mix_hex(a, b, t=.5): v = lin(a) * (1 - t) + lin(b) * t; c = np.where(v <= .0031308, v * 12.92, 1.055 * v ** (1 / 2.4) - .055); return "#" + "".join(f"{int(round(q * 255)):02x}" for q in c)


# ---------------------------------------------------------------- big bags
def bigbag(p, lod=0, fill="#e9e7e0", seed=0, h=.98, tone="#bcbdb8"):
    """woven bulk bag, bulging, open on top with the inner film and four loops"""
    n, m = ((20, 7), (12, 4), (4, 2))[lod]; a = np.linspace(0, 2 * math.pi, n + 1) + (math.pi / 4); v = np.linspace(0, 1, m); A, V = np.meshgrid(a, v, indexing="ij"); sq = 1 / np.maximum(np.abs(np.cos(A)), np.abs(np.sin(A))) if lod == 2 else (np.abs(np.cos(A)) ** 5 + np.abs(np.sin(A)) ** 5) ** -.2; bl = 1 + .075 * np.sin(np.clip(V, 0, 1) * math.pi) + (.035 * (fbm(np.cos(A) * 3 + seed * 5, V * 4 + np.sin(A) * 3, seed) - .5) * 2 if lod < 2 else 0); r = .47 * sq * bl; z = V * h * (1 + (.05 * (vn(np.cos(A) * 2 + 7, np.sin(A) * 2, seed + 2) - .5) if lod < 2 else 0)); P = np.stack([np.cos(A) * r, np.sin(A) * r, z], -1); P[-1] = P[0]
    f = .5 + .5 * np.sin(A * 13 + seed); c = lin(tone) * (.80 + .24 * f * (1 - .6 * V) + .10 * V)[..., None]; c = mix(c, lin("#9b9484"), .35 * np.exp(-V / .10)); grid(p, "yard_fabric", P, np.stack([A * .5, z], -1), np.concatenate([np.clip(c / .839, 0, 1), np.clip(.48 + .52 * V ** .5 - .22 * (1 - f) * (lod == 0), .25, 1)[..., None]], -1), flip=True)
    if lod == 2: cube(p, "yard_film", -.46, .46, -.46, .46, 0, h, col("yard_film", mix_hex(fill, tone)), "Z"); return
    k = 5 if lod == 0 else 3; R = np.linspace(1, 0, k); A2, R2 = np.meshgrid(a, R, indexing="ij"); rim = P[:, -1]; hh = np.interp(R2, [0, .55, .85, 1], [.05, .03, -.10, 0]) + .10 * (vn(np.cos(A2) * R2 * 4 + 3, np.sin(A2) * R2 * 4 + seed, seed + 7) - .5) * (R2 < .95); Q = np.stack([rim[:, None, 0] * R2, rim[:, None, 1] * R2, rim[:, None, 2] * R2 + h * (1 - R2) + hh], -1); Q[-1] = Q[0]; w = ss(.95, .55, R2); c = lin(tone) * (1 - w[..., None]) + lin(fill) * w[..., None]; c = c * (.8 + .4 * vn(np.cos(A2) * R2 * 5, np.sin(A2) * R2 * 5 + 3, seed + 9))[..., None]; grid(p, "yard_film", Q, Q[..., :2], np.concatenate([np.clip(c / .94, 0, 1), np.clip(.55 + .45 * (1 - np.abs(R2 - .8) * 2), .4, 1)[..., None]], -1), flip=True)
    if lod == 0:
        for i in range(4):
            q = math.pi / 4 + i * math.pi / 2; e = np.array([math.cos(q), math.sin(q)]) * .56; t = np.array([-math.sin(q), math.cos(q)]); L = [np.r_[e - t * .10, h - .22], np.r_[e * 1.0 - t * .09, h + .02], np.r_[e * (.86 + .2 * rnd(i, seed)) - t * .05, h + .17 * rnd(i, seed, 2) + .04], np.r_[e * (.84 + .2 * rnd(i, seed)) + t * .05, h + .17 * rnd(i, seed, 2) + .03], np.r_[e + t * .09, h + .01], np.r_[e + t * .10, h - .22]]; L = np.array(L); bars(p, "yard_fabric", L[:-1], L[1:], .020, col("yard_fabric", "#dfe0da"))


# ---------------------------------------------------------------- steel profiles and racks
def profiles(p, lod=0, L=3.0, nx=6, nz=7, w=.095, h=.058, seed=0, tone="#b4c0c5", strap="#dfe3e0", bearers=True, spread=.05):
    """bundle of galvanised channel profiles, open ends"""
    m = "yard_galv"; W, H = nx * w, nz * h; z0 = .06 if bearers else 0; dk = col("yard_steel", "#26292b", 1, .5)
    if lod == 2: cube(p, m, -L / 2, L / 2, -W / 2, W / 2, 0, z0 + H, col(m, tone, .9), ao=(.6, 1)); return
    if bearers: [cube(p, "yard_wood", x - .04, x + .04, -W / 2 - .02, W / 2 + .02, 0, z0, col("yard_wood", "#a48b69"), "xXyY", (.5, .7)) for x in ((-L * .33, L * .33) if lod else (-L * .38, 0, L * .38))]
    if lod == 1:
        cube(p, m, -L / 2, L / 2, -W / 2, W / 2, z0, z0 + H, col(m, tone), "yYZ", (.75, 1)); cube(p, "yard_steel", -L / 2, L / 2, -W / 2, W / 2, z0, z0 + H, col("yard_steel", "#6f777a", 1, .8), "xX")
        for x in (-L * .3, L * .3): cube(p, "yard_plastic", x - .015, x + .015, -W / 2 - .004, W / 2 + .004, z0, z0 + H + .004, col("yard_plastic", strap), "yYZ")
        return
    for k in range(nz):
        e = lambda q: spread * (rnd(k, q, seed) - .5); x0, x1, y0, dy = -L / 2 + e(1), L / 2 + e(2), -W / 2 + .3 * e(3), W; z = z0 + k * h; c = col(m, tone, .86 + .26 * rnd(k, seed, 5)); cube(p, m, x0, x1, y0, y0 + dy, z + .003, z + h, c, "yY", (.80, 1)); cube(p, m, x0, x1, y0, y0 + dy, z + .003, z + h, col(m, tone, .75), "xX")
        for i in range(nx): a, b = y0 + i * w + .006, y0 + (i + 1) * w - .006; [p.quad("yard_steel", *((( x, a, z + .010), (x, b, z + .010), (x, b, z + h - .006), (x, a, z + h - .006)) if s > 0 else ((x, b, z + .010), (x, a, z + .010), (x, a, z + h - .006), (x, b, z + h - .006))), color=dk) for x, s in ((x1 + .001, 1), (x0 - .001, -1))]
        if k == nz - 1:
            for i in range(nx): a = y0 + i * w; r = rnd(i, k, seed); d = .012 * r; cube(p, m, x0 + spread * (r - .5), x1 + spread * (rnd(i, 3, seed) - .5), a + .004, a + w - .004, z + h - .002, z + h + .004 + d, col(m, tone, .92 + .2 * r), "yYZxX", (.6, 1))
            cube(p, m, x0, x1, y0, y0 + dy, z, z + h - .002, col(m, tone, .62, .75), "Z")
    for x in (-L * .36, -L * .05, L * .33): cube(p, "yard_plastic", x - .012, x + .012, -W / 2 - .012, W / 2 + .012, z0 - .002, z0 + H + .020, col("yard_plastic", strap), "yYZ")


def rack(p, lod=0, L=2.64, D=1.15, H=2.35, levels=(.42, 1.05, 1.68), seed=0, tone="#5c6266"):
    """two-post cantilever rack, arms towards +y, welded from beams"""
    m = "yard_steel"; c = col(m, tone); r = col("yard_rust", "#6a4a38")
    for i, x in enumerate((-L / 2, L / 2)):
        if lod == 2: cube(p, m, x - .06, x + .06, -.06, .06, 0, H, c); [cube(p, m, x - .04, x + .04, 0, D, z, z + .10, c, "xXYZ") for z in levels]; continue
        for q in (-1, 1): cube(p, m, x - .06, x + .06, q * .052 - .008, q * .052 + .008, 0, H, col(m, tone, .95 + .1 * i), "xXyYZ", (.7, 1))
        cube(p, m, x - .005, x + .005, -.05, .05, 0, H, col(m, tone, .8), "xXZ"); cube(p, m, x - .06, x + .06, -.30, D, 0, .10, c, "xXyYZ", (.6, 1))
        for z in levels:
            p.color = c; p.beam((x, .05, z + .05), (x, D, z + .09), .08, .10, m)
            if lod == 0: cube(p, m, x - .02, x + .02, D - .03, D, z + .13, z + .24, c); cube(p, "yard_rust", x - .045, x + .045, .06, .075, z - .03, z + .16, r)
        if lod == 0: p.color = r; p.beam((x, -.28, .08), (x, -.05, 1.0), .05, .05, "yard_rust")
    if lod < 2: p.color = c; [p.beam((-L / 2, -.02, z), (L / 2, -.02, z), .06, .06, m) for z in (.25, H - .12)]


def bucket(p, x, y, z, body, lid, r=.145, h=.30, seg=8, lod=0):
    """paint bucket: tapered body, wider lid"""
    a = np.arange(seg + 1) * 2 * math.pi / seg; c, s = np.cos(a), np.sin(a); R = lambda q, zz: np.stack([x + c * q, y + s * q, np.full(seg + 1, z + zz)], -1); b, l = col("yard_plastic", body), col("yard_plastic", lid)
    grid(p, "yard_plastic", np.stack([R(r * .88, 0), R(r, h)], 1), np.zeros((seg + 1, 2, 2)), np.stack([np.tile(np.r_[b[:3], .55], (seg + 1, 1)), np.tile(b, (seg + 1, 1))], 1), flip=True); G = [R(r * 1.06, h - .01), R(r * 1.03, h + .035), R(0, h + .03)][lod:]; grid(p, "yard_plastic", np.stack(G, 1), np.zeros((seg + 1, len(G), 2)), l, flip=True)


def buckets(p, lod=0, nx=4, ny=4, nz=3, body=(), lid=(), seed=0, drop=()):
    """pallet with rows of buckets; the inner ones of the lower layers are left out"""
    pallet(p, lod, nx * .30 + .02, ny * .30 + .02, seed=seed); X, Y = nx * .15 - .01, ny * .15 - .01
    if lod == 2: cube(p, "yard_plastic", -X, X, -Y, Y, .146, .146 + nz * .335, col("yard_plastic", body[0], .85), "xXyY", (.5, 1)); cube(p, "yard_plastic", -X, X, -Y, Y, .146, .146 + nz * .335, col("yard_plastic", lid[0]), "Z"); return
    for k in range(nz):
        for i in range(nx):
            for j in range(ny):
                if (i, j, k) in drop or (0 < i < nx - 1 and 0 < j < ny - 1 and k < nz - 1): continue
                b = body[int(rnd(i, j, k, seed) * len(body)) % len(body)]; l = lid[int(rnd(j, i, k, seed + 1) * len(lid)) % len(lid)]; bucket(p, (i - (nx - 1) / 2) * .30 + .02 * (rnd(i, j, k) - .5), (j - (ny - 1) / 2) * .30 + .02 * (rnd(j, k, i) - .5), .146 + k * .345, b, l, seg=8 if lod == 0 else 5, lod=lod)


def cartons(p, lod=0, L=3.05, W=.62, H=.46, seed=0, tone="#aaa395"):
    """long grey-brown cartons on battens, two straps"""
    m = "yard_board"; z = .05
    if lod == 2: cube(p, m, -L / 2, L / 2, -W / 2, W / 2, 0, z + H, col(m, tone, .92), ao=(.6, 1)); return
    [cube(p, "yard_wood", x - .045, x + .045, -W / 2, W / 2, 0, z, col("yard_wood", "#8a7558"), "xXyY", (.5, .6)) for x in ((-1.1, 1.1) if lod else (-1.25, -.4, .4, 1.25))]; n = 1 if lod else 5
    for i in range(n): x0, x1 = -L / 2 + L * i / n, -L / 2 + L * (i + 1) / n; k = .93 + .12 * rnd(i, seed); g = .006 * (rnd(i, seed, 2) - .5); cube(p, m, x0, x1, -W / 2 + g, W / 2 + g, z, z + H, col(m, tone, k), "yYZ", (.75, 1))
    cube(p, m, -L / 2, L / 2, -W / 2, W / 2, z, z + H, col(m, tone, .85), "xX", (.7, 1)); [cube(p, "yard_plastic", x - .015, x + .015, -W / 2 - .008, W / 2 + .008, z - .002, z + H + .005, col("yard_plastic", "#d8d9d4"), "yYZ") for x in (-.8, .8)]


# ---------------------------------------------------------------- catalogue
LEVELS = {"yard_rack": (.42, 1.05, 1.68), "yard_rack_tall": (.52, 1.22, 1.92)}                  # height of the arms
ASSETS = {
    "yard_pallet": (pallet, {}, (1.2, 1.0, .144), "Timber pallet", "משטח עץ"), "yard_pallet_old": (pallet, dict(tone="#85776a", seed=5), (1.2, 1.0, .144), "Old timber pallet", "משטח עץ ישן"),
    "yard_blocks": (blocks, {}, (1.2, 1.0, 1.0), "Stack of hollow concrete blocks", "ערימת בלוקים"), "yard_blocks_low": (blocks, dict(layers=3, seed=4, tone="#b1aea7", top=((0, 3), (0, 4), (1, 4), (2, 4))), (1.2, 1.0, .8), "Low stack of hollow concrete blocks", "ערימת בלוקים נמוכה"),
    "yard_blocks_open": (blocks, dict(seed=9, tone="#a5a39c", top=((0, 3), (0, 4), (1, 3), (1, 4))), (1.2, 1.0, 1.2), "Opened stack of hollow concrete blocks", "ערימת בלוקים פתוחה"),
    **{f"yard_boards_{k}": (boards, dict(kind=k, seed=i), (2.5, 1.25, .54), f"Pack of boards, {n}", "חבילת לוחות") for i, (k, n) in enumerate(dict(print="beige and blue print", pinkprint="pink and blue print", teal="teal print", white="white print", navy="blue and red print", grey="grey", mauve="mauve", green="green", beige="beige").items())},
    "yard_sacks_white": (sacks, dict(tint="#e6e2df", stripe="#b8433c", layers=8), (1.2, 1.0, 1.15), "Pallet of bags, white", "משטח שקים לבן"), "yard_sacks_grey": (sacks, dict(tint="#b9b1a4", stripe="#5f6e78", layers=7, mat="yard_board", seed=2), (1.2, 1.0, 1.02), "Pallet of cement bags", "משטח שקי מלט"),
    "yard_sacks_green": (sacks, dict(tint="#9fae52", second="#c3c99a", stripe="#e8e6dc", layers=6, seed=3), (1.2, 1.0, .90), "Pallet of bags, green", "משטח שקים ירוק"), "yard_sacks_blue": (sacks, dict(tint="#8fbccf", second="#dfe7ea", stripe="#4a87a8", layers=7, seed=4), (1.2, 1.0, 1.02), "Pallet of bags, light blue", "משטח שקים תכלת"), "yard_sacks_pink": (sacks, dict(tint="#cf5a5f", second="#e3b9b6", stripe="#e9e6e2", layers=7, seed=6), (1.2, 1.0, 1.02), "Pallet of bags in red film", "משטח שקים אדום"),
    "yard_sacks_film": (wrapped, dict(tint="#ded8d3", second="#b9473f", layers=7, seed=11), (1.2, 1.0, 1.02), "Pallet of bags in stretch film", "משטח שקים בניילון"), "yard_sacks_filmblue": (wrapped, dict(tint="#cfdde4", second="#5b9cbd", layers=6, seed=12), (1.2, 1.0, .90), "Pallet of light-blue bags in stretch film", "משטח שקים תכלת בניילון"),
    **{f"yard_bigbag_{k}": (bigbag, dict(fill=c, seed=i + 1), (1.0, 1.0, 1.0), f"Bulk bag, {k}", "ביג בג") for i, (k, c) in enumerate(dict(white="#eceae4", yellow="#dcd79a", green="#8fc3ab", blue="#8db6d6").items())},
    "yard_profiles": (profiles, {}, (3.0, .57, .47), "Bundle of steel profiles", "צרור פרופילים"), "yard_profiles_long": (profiles, dict(L=3.85, nx=5, nz=8, seed=3, w=.10, h=.055, tone="#bcc6ca"), (3.85, .5, .50), "Long bundle of steel profiles", "צרור פרופילים ארוך"), "yard_profiles_flat": (profiles, dict(L=3.0, nx=13, nz=7, w=.105, h=.05, seed=7, tone="#a9b8bf", strap="#8fb3a4", spread=.02), (3.0, 1.37, .41), "Flat pack of steel profiles", "חבילת פרופילים שטוחה"),
    "yard_buckets_red": (buckets, dict(body=("#5470a8", "#4a62a0", "#dfe2e6", "#9fb0cf"), lid=("#d11f2b", "#c81e2a"), seed=1), (1.22, 1.22, 1.18), "Pallet of buckets, red lids", "משטח דליים, מכסים אדומים"),
    "yard_buckets_black": (buckets, dict(nx=6, body=("#e4e5e3", "#d7dad8", "#e9eae8", "#8fae9d"), lid=("#1b1b1d", "#232325"), seed=2), (1.82, 1.22, 1.18), "Pallet of buckets, black lids", "משטח דליים, מכסים שחורים"),
    "yard_buckets_small": (buckets, dict(nx=3, nz=2, body=("#e4e5e3", "#d9dbd9"), lid=("#1b1b1d", "#202022"), seed=3, drop=((0, 0, 1), (1, 2, 1), (2, 3, 1), (0, 3, 1))), (.92, 1.22, .84), "Small pallet of buckets", "משטח דליים קטן"),
    "yard_cartons": (cartons, dict(seed=2), (3.05, .62, .51), "Long cartons", "קרטונים ארוכים"),
    "yard_rack": (rack, {}, (2.76, 1.45, 2.35), "Cantilever rack", "מתקן זרועות"), "yard_rack_tall": (rack, dict(H=2.95, levels=LEVELS["yard_rack_tall"]), (2.76, 1.45, 2.95), "Tall cantilever rack", "מתקן זרועות גבוה"),
}
HEIGHT = {k: v[2][2] for k, v in ASSETS.items()}; HEIGHT["yard_blocks_low"], HEIGHT["yard_blocks_open"] = .6, 1.0   # without the single blocks on top


def build_assets(used, quiet=True):
    """catalogue GLBs of the ids in `used` -> fragment for data/furniture.d"""
    cat = {}
    for n in sorted(used):
        fn, kw, size, en, he = ASSETS[n]; k = Kit(); lods = []
        for l in (0, 1, 2): q = k.part(f"LOD{l}"); fn(q, l, **kw); lods.append(q.tri_count())
        k.save(str(ST / f"assets/furniture/{n}.glb"), quiet=quiet); cat[n] = dict(name_en=en, name_he=he, group="site", size=list(size), glb=f"assets/furniture/{n}.glb", lods=lods, slots=[], stretch=None, materials=sorted({m for q in k.parts.values() for m in q.b}), note="goods of the building-materials yard next door; colours in COLOR_0")
    return cat


# ---------------------------------------------------------------- single things of the site GLB (local frame: long side x, front +y, floor z = 0)
def wheel(p, x, y, r, w, seg=16, hub="#c9c7be"):
    """tyre with rim, axle along local y"""
    a = np.arange(seg + 1) * 2 * math.pi / seg; R = lambda q, v: np.stack([x + np.cos(a) * q, np.full(seg + 1, y + v), r + np.sin(a) * q], -1); s = 1 if y > 0 else -1; prof = [(r * .55, w / 2 * .7), (r * .60, w / 2), (r * .93, w / 2), (r, w / 2 * .7), (r, -w / 2 * .7), (r * .93, -w / 2), (r * .5, -w / 2)]; G = np.stack([R(q, v * s) for q, v in prof], 1); grid(p, "yard_plastic", G, np.zeros(G.shape[:2] + (2,)), col("yard_plastic", "#2b2a28"), flip=s > 0); G = np.stack([R(0, w / 2 * .55 * s), R(r * .56, w / 2 * .72 * s)], 1); grid(p, "yard_steel", G, np.zeros(G.shape[:2] + (2,)), col("yard_steel", hub), flip=s > 0)


def forklift(p, paint="#e2a91f", film=False, lift=.12):
    """counterbalance truck 2.5 t: forks to +x, 1.2 wide, 2.15 high"""
    m, st, pl = "yard_sheet", "yard_steel", "yard_plastic"; Y = K(p, m, paint); W = .56
    extr(p, [(-1.28, .42), (-1.20, .30), (-.62, .30), (-.62, 1.02), (-1.12, 1.02), (-1.30, .80)], -W, W, m, col(m, paint))                                 # counterweight
    extr(p, [(-.62, .24), (.62, .24), (.62, .62), (.30, .62), (.24, .52), (-.12, .52), (-.12, .96), (-.62, .98)], -W + .04, W - .04, m, col(m, paint, .97)); extr(p, [(-.60, .98), (-.14, .96), (-.14, 1.01), (-.60, 1.03)], -W + .10, W - .10, pl, col(pl, "#232323"))
    extr(p, [(-1.14, 1.02), (-.62, 1.02), (-.66, 1.08), (-1.08, 1.08)], -W + .12, W - .12, st, col(st, "#2a2a2a"))
    for s in (-1, 1): wheel(p, .52, s * (W - .02), .33, .24); wheel(p, -.92, s * (W - .02), .26, .20); extr(p, [(.12, .50), (.14, .70), (.90, .72), (.92, .50)], s * (W - .16) - .09, s * (W - .16) + .09 + (.0), m, col(m, paint, .9)); extr(p, [(-1.0 + .0, .56), (-.70, .56), (-.70, .60), (-1.0, .60)], s * W - .004, s * W + .004, pl, col(pl, "#2a2a28"))
    extr(p, [(-.52, 1.03), (-.10, 1.03), (-.10, 1.12), (-.52, 1.12)], -.24, .24, pl, col(pl, "#1f1f1f")); extr(p, [(-.56, 1.08), (-.46, 1.08), (-.60, 1.55), (-.70, 1.55)], -.22, .22, pl, col(pl, "#1f1f1f"))                           # seat
    p.color = col(st, "#1f1f1f"); p.beam((.42, 0, .60), (.26, 0, 1.18), .06, .06, st); wheel_ring(p, (.22, 0, 1.22), .17, (-.45, 0, .9))
    for s in (-1, 1): p.color = col(st, "#232424"); p.beam((.48, s * .50, .62), (.22, s * .47, 2.10), .06, .06, st); p.beam((-.98, s * .50, 1.0), (-.62, s * .47, 2.10), .06, .06, st); p.beam((.22, s * .47, 2.10), (-.62, s * .47, 2.10), .06, .06, st)
    for i in range(7): x = .22 - .14 * i; p.beam((x, -.47, 2.11), (x, .47, 2.11), .025, .03, st)
    lc = "#c9c8c0"; p.color = col(st, lc); tube_y(p, (-1.02, 0, 1.24), .16, .80, lc)                                                                          # gas bottle
    for s in (-1, 1):
        for x, w in ((.80, .10), (.90, .08)): p.color = col(st, "#26272a"); p.box((x, s * (.36 if x < .85 else .28), .12), (.07, w, 2.0), st)
        p.color = col(st, "#8d9194"); p.box((.80, s * .20, .30), (.05, .05, 1.75), st, bevel=0); p.color = col(st, "#5b5d5e"); p.beam((1.03, s * .24, lift + .02), (2.05, s * .24, lift + .02), .11, .035, st); p.beam((1.02, s * .24, lift), (1.02, s * .24, lift + .62), .11, .04, st)
    for z in (1.98, 1.05): p.color = col(st, "#26272a"); p.beam((.84, -.36, z), (.84, .36, z), .08, .08, st)
    c = "#e6e6e2" if film else "#2a2b2d"; p.color = col(st, c)                                                                                               # load backrest
    for z in (lift + .12, lift + .45, lift + 1.12): p.beam((.99, -.54, z), (.99, .54, z), .035, .05, st)
    for i in range(9): y = -.54 + .135 * i; p.beam((.99, y, lift + .45), (.99, y, lift + 1.12), .022, .022, st)
    for s in (-1, 1): p.color = col(pl, "#e8e2cf"); p.box((.30, s * .44, 2.0), (.06, .12, .09), pl)
    p.color = col(pl, "#d98a1c"); p.cyl((-.55, .0), .05, 2.13, 2.22, pl, 8)
    if film: q = ([(.24, -.47, 2.14), (.24, .47, 2.145), (-.64, .47, 2.14), (-.64, -.47, 2.15)], "#b8bcbb", .8), ([(-.64, .47, 2.13), (-.64, -.47, 2.13), (-1.0, -.50, 1.1), (-1.0, .50, 1.1)], "#c3c7c6", 1); [p.quad("yard_film", *x[::e], color=col("yard_film", hx, k)) for x, hx, k in q for e in (1, -1)]                 # film over the cab, both faces


def extr(p, pts, y0, y1, mat, c):
    """polygon in the x-z plane (counter-clockwise seen from -y) extruded from y0 to y1"""
    P, T = triangulate(pts); n = len(P); p.color = c; A, B = np.c_[P[:, 0], np.full(n, y0), P[:, 1]], np.c_[P[:, 0], np.full(n, y1), P[:, 1]]; C = np.tile(c, (n, 1)); p.tris(mat, A, P, T, np.tile([0, -1.0, 0], (n, 1)), C); p.tris(mat, B, P, T[:, ::-1], np.tile([0, 1.0, 0], (n, 1)), C)
    for i in range(n): j = (i + 1) % n; p.quad(mat, A[j], A[i], B[i], B[j], color=c)


def tube_y(p, c, r, L, hx, seg=12, mat="yard_steel"):
    """lying cylinder along local y"""
    a = np.arange(seg + 1) * 2 * math.pi / seg; R = lambda q, y: np.stack([c[0] + np.cos(a) * q, np.full(seg + 1, c[1] + y), c[2] + np.sin(a) * q], -1); G = np.stack([R(0, -L / 2), R(r * .8, -L / 2), R(r, -L / 2 + r * .25), R(r, L / 2 - r * .25), R(r * .8, L / 2), R(0, L / 2)], 1); grid(p, mat, G, np.stack([np.repeat(a[:, None] * r, 6, 1), np.tile([0, .1, .2, L, L + .1, L + .2], (seg + 1, 1))], -1), col(mat, hx))


def wheel_ring(p, c, r, axis, seg=10):
    ax = _norm(np.array(axis, float)); u = _norm(np.cross(ax, [0, 1.0, 0])); v = np.cross(ax, u); a = np.arange(seg) * 2 * math.pi / seg; X = np.array(c) + r * (np.cos(a)[:, None] * u + np.sin(a)[:, None] * v); bars(p, "yard_plastic", X, np.roll(X, -1, 0), .014, col("yard_plastic", "#1c1c1c")); bars(p, "yard_plastic", X[::5], np.tile(c, (2, 1)), .012, col("yard_plastic", "#1c1c1c"))


def skip(p, paint="#263652"):
    """roll-off container 4.65 x 2.1 x 1.4: few wide ribs, pale worn rim, tall tail with raking posts at local -x, rust-brown inside, boards, film and rubble in it"""
    m = "yard_sheet"; L, W0, H = 2.28, .97, 1.34; c = col(m, paint); z0 = .16; dirt = weather(m, paint, 311, foot=.5, foot_h=.25, foot_c="#6e6252", top=.35, top_h=.15, top_c="#6b4a35", var=.25); inn = weather(m, "#5e5347", 312, foot=.6, foot_c="#8c7f6d", top=.6, top_h=.25, top_c="#33456b", var=.3); rim = col(m, "#6d829e")
    for s in (-1, 1):
        w = WF((-L, -W0), (L, -W0)) if s < 0 else WF((L, W0), (-L, W0)); skin(p, m, w, 0, 2 * L, z0, H, c=dirt, zg=0.0, ds=.5, dz=.4); skin(p, m, WF(*(((L, -W0 + .05), (-L, -W0 + .05)) if s < 0 else ((-L, W0 - .05), (L, W0 - .05)))), 0, 2 * L, z0 + .05, H, c=inn, zg=0.0, ds=.6, dz=.4)
        for i in range(5): x = -L + .06 + i * (2 * L - .12) / 4; cube(p, m, x - .06, x + .06, min(s * W0, s * (W0 + .08)), max(s * W0, s * (W0 + .08)), z0 - .02, H - .02, col(m, paint, .85 + .2 * rnd(i, s + 3)), "xXyYZz")
        cube(p, m, -L, L, min(s * (W0 - .06), s * (W0 + .09)), max(s * (W0 - .06), s * (W0 + .09)), H - .03, H + .05, rim, "xXyYZz"); cube(p, "yard_steel", -L + .1, L - .2, s * .45 - .06, s * .45 + .06, 0, z0, col("yard_steel", "#4a4038"), "xXyY"); cube(p, "yard_steel", -L + .1, -L + .34, s * .66 - .06, s * .66 + .06, -.02, .16, col("yard_steel", "#3b3632"), "xXyYZ")
        p.color = col(m, paint, .9); p.beam((-L - .04, s * (W0 - .06), 0), (-L - .16, s * (W0 - .02), H + .22), .14, .16, m); p.beam((-L + .9, s * (W0 + .05), H), (-L - .12, s * (W0 + .02), H + .20), .06, .07, m)                                   # tail
    for s in (-1, 1): w = WF((L, -W0), (L, W0)) if s > 0 else WF((-L, W0), (-L, -W0)); skin(p, m, w, 0, 2 * W0, z0, H - (.0 if s > 0 else .28), c=dirt, zg=0.0, ds=.6, dz=.4); wi = WF((L - .05, W0), (L - .05, -W0)) if s > 0 else WF((-L + .05, -W0), (-L + .05, W0)); skin(p, m, wi, 0, 2 * W0, z0 + .05, H - (.0 if s > 0 else .28), c=inn, zg=0.0, ds=.6, dz=.4); zt = H if s > 0 else H - .28; cube(p, m, min(s * (L - .05), s * (L + .08)), max(s * (L - .05), s * (L + .08)), -W0 - .08, W0 + .08, zt - .02, zt + .06, rim, "xXyYZz"); [cube(p, m, min(s * L, s * (L + .07)), max(s * L, s * (L + .07)), y - .05, y + .05, z0, zt, c, "xXyY") for y in (-.5, .5)]
    cube(p, m, -L + .04, L - .04, -W0 + .04, W0 - .04, z0, z0 + .06, col(m, "#6d6455", .8, .5), "Z"); heap(p, "yard_concrete", (-.5, 0, .30), 1.75, .92, .78, 0, "#a39a8c", 313, 18, 7, .45, .5); r = np.random.default_rng(314)
    for i in range(18): x, y = r.uniform(-1.9, 1.5), r.uniform(-.68, .68); z = .68 + .48 * math.exp(-((x + .5) / 1.2) ** 2 - (y / .8) ** 2); a, b = r.uniform(.15, .5, 2); cc = lin(("#d9d5cc", "#c4b8a2", "#b99a72", "#d7cdb9", "#e6e4dd", "#a87f56", "#8ba6bd")[i % 7]); u = _norm(np.r_[r.normal(0, 1, 2), r.normal(0, .5)]); v = _norm(np.cross(u, [r.normal(0, .4), r.normal(0, .4), 1.0])); q = np.array([x, y, z]); n = np.cross(u, v); p.color = np.r_[np.clip(cc / .94, 0, 1), .9]; [p.quad("yard_board", *(Q if s > 0 else Q[::-1])) for s in (1, -1) for Q in [[q - u * a - v * b * .6 + n * .006 * s, q + u * a - v * b * .6 + n * .006 * s, q + u * a + v * b * .6 + n * .006 * s, q - u * a + v * b * .6 + n * .006 * s]]]
    heap(p, "yard_film", (-.9, .1, .80), .72, .52, .42, 20, "#5f86c4", 315, 14, 6, .8, .6, "#27406f"); heap(p, "yard_film", (-.1, -.25, .86), .62, .42, .38, 50, "#eceeea", 316, 14, 6, .8, .4); p.color = col("yard_plastic", "#4f7fb4"); p.beam((1.0, -.35, .5), (1.35, .15, 1.15), .16, .08, "yard_plastic")


def ladder_frame(p, L=3.75, paint="#e59a1c"):
    """yellow steel frame with rungs, lying on battens"""
    m = "yard_sheet"; c = col(m, paint)
    for s in (-1, 1): cube(p, m, -L / 2, L / 2, s * .40 - .035, s * .40 + .035, .22, .36, c, "xXyYZz", (.8, 1)); cube(p, m, -L / 2, L / 2, s * .40 - .05, s * .40 + .05, .345, .36, col(m, paint, 1.06), "xXyYZ")
    for i in range(10): x = -L / 2 + .16 + i * (L - .32) / 9; cube(p, m, x - .055, x + .055, -.37, .37, .27, .315, col(m, paint, .9 + .15 * rnd(i, 3)), "xXZz")
    cube(p, m, L / 2 - .10, L / 2, -.62, -.36, .26, .33, col(m, "#c9551f"), "xXyYZz")
    for x in (-1.2, .1, 1.3): cube(p, "yard_wood", x - .05, x + .05, -.75, .75, 0, .10, col("yard_wood", "#a58a66"), "xXyYZ", (.5, 1)); cube(p, "yard_wood", x - .04, x + .04, -.55, .55, .10, .22, col("yard_wood", "#927a5c"), "xXyYZ", (.6, .9))


def planks(p, n, L, W, z0, seed, tones=("#b89c74", "#9c8462", "#c9b08a", "#84715a"), messy=.12, layers=3):
    """loose timber heap"""
    for k in range(layers):
        for i in range(n): a = messy * (rnd(i, k, seed) - .5) * 2; y = (i / max(1, n - 1) - .5) * W + .05 * (rnd(i, k, seed, 2) - .5); l = L * (.7 + .3 * rnd(i, k, seed, 3)); z = z0 + .03 + k * .055; dx = .3 * (rnd(k, i, seed) - .5); p.color = col("yard_wood", tones[int(rnd(i, k, seed, 5) * 4) % 4], .85 + .3 * rnd(k, i, 4)); p.beam((dx - l / 2 * math.cos(a), y - l / 2 * math.sin(a), z), (dx + l / 2 * math.cos(a), y + l / 2 * math.sin(a), z + .04 * (rnd(i, 7, k) - .5)), .10, .045, "yard_wood")


def drape(p, mat, x, y, z0, z1, c, seed=0, n=17, m=9, shade="#5e6468", messy=.05, hem=.35):
    """film or tarpaulin thrown over a stack of 2x by 2y: flat top with folds, hanging sides"""
    a = np.linspace(0, 2 * math.pi, n); t = np.linspace(0, 1, m); A, T = np.meshgrid(a, t, indexing="ij"); sq = (np.abs(np.cos(A)) ** 8 + np.abs(np.sin(A)) ** 8) ** -.125; r = np.interp(T, [0, .5, 1], [0, 1, 1.05]); f = np.sin(A * 9 + seed) * .5 + .5 * np.sin(A * 17 + 2 * seed); w = ss(.45, 1, T); X, Y = np.cos(A) * sq * r * (x + messy * f * w), np.sin(A) * sq * r * (y + messy * f * w); lo = z1 - (z1 - z0) * (hem + (1 - hem) * vn(A * 1.6, seed, 9)); Z = np.where(T <= .5, z1 + .05 * (fbm(X * 5 + seed, Y * 5, 3) - .3), z1 + (lo - z1) * (T - .5) * 2); P = np.stack([X, Y, Z], -1); P[-1] = P[0]; k = np.clip(.72 + .5 * fbm(X * 6 + Z * 5, Y * 6 + Z * 3, seed + 1) + .12 * f * w, .3, 1.25); C = np.clip(mix(lin(c) * np.ones(k.shape + (3,)), lin(shade), np.clip(.8 - k, 0, .6)) * k[..., None] / MATS[mat]["_avg"], 0, 1); grid(p, mat, P, P[..., :2], np.concatenate([C, np.clip(.7 + .3 * k, 0, 1)[..., None]], -1))


def cloth(p, c, rot, l, w, hx, seed=0):
    """hanging end of a tarpaulin: twisted strip with folds, both faces"""
    u, v = np.meshgrid(np.linspace(-1, 1, 7), np.linspace(0, 1, 8), indexing="ij"); k = w / 2 * (1 - .55 * v + .25 * np.sin(v * 5 + seed)); f = .05 * np.sin(u * 5 + v * 4 + seed); X, Y = u * k, .02 + .10 * v ** .5 + f * (.3 + v); a = math.radians(rot - 90); P = np.stack([c[0] + X * math.cos(a) - Y * math.sin(a), c[1] + X * math.sin(a) + Y * math.cos(a), c[2] - l * v - .03 * np.cos(u * 4)], -1); q = np.clip(.75 + 5 * f, .4, 1.2); C = np.concatenate([np.clip(lin(hx) * q[..., None] / .94, 0, 1), np.clip(q, 0, 1)[..., None]], -1); grid(p, "yard_film", P, np.stack([X, l * v], -1), C); grid(p, "yard_film", P, np.stack([X, l * v], -1), C * [.7, .7, .7, 1], flip=True)


def curl(p, X, r, hx, mat="yard_plastic"): X = np.asarray(X, float); bars(p, mat, X[:-1], X[1:], r, col(mat, hx))


def tilted(p, fn, e, n, h, bearing, tx, ty):
    """place(...) with the thing leaning: tx, ty = degrees about its long and its short side, h = height of its middle over the ground"""
    t = Kit().part("t"); fn(t); x, y = F.en2b(e, n); a, b, c = math.radians(rot_b(bearing)), math.radians(tx), math.radians(ty); Rz = np.array([[math.cos(a), -math.sin(a), 0], [math.sin(a), math.cos(a), 0], [0, 0, 1]]); Rx = np.array([[1, 0, 0], [0, math.cos(b), -math.sin(b)], [0, math.sin(b), math.cos(b)]]); Ry = np.array([[math.cos(c), 0, math.sin(c)], [0, 1, 0], [-math.sin(c), 0, math.cos(c)]]); R = (Rz @ Rx @ Ry).T; low = min(float((np.concatenate(v["p"]) @ R)[:, 2].min()) for v in t.b.values()); z = float(gz(x, y)) + max(h, .0 - low - .02)
    for m, v in t.b.items():
        q = p.b[m]; P = np.concatenate(v["p"]) @ R + [x, y, z]; q["p"].append(P); q["n"].append(np.concatenate(v["n"]) @ R)
        for i in ("uv", "c", "o", "pane"): q[i].append(np.concatenate(v[i]))
        q["i"].append(np.concatenate(v["i"]) + q["k"]); q["k"] += len(P)


def _grid_crate(t):                                                                                                                          # white plastic pallet with six openings
    m = "yard_plastic"; c = col(m, "#dcdbd2"); [cube(t, m, x - .05, x + .05, -.5, .5, 0, .15, c, "xXyYZz") for x in (-.6, -.2, .2, .6)]; [cube(t, m, -.65, .65, y - .06, y + .06, .01, .145, c, "xXyYZz") for y in (-.45, 0, .45)]


def singles(k, S, S2, PILE_, z):
    """all single things of the yard, S in EN, S2 along the fence, PILE_ = leaning pallets; z(x, y, half length, half width, rot) = height of the floor"""
    p = k.part("site/yard_goods/things"); q = k.part("site/yard_goods/trucks")

    w, x_ = border(), k.part("site/yard_goods/rt", rt="proxy")

    def spot(n):
        if n in S: e, nn, b = S[n]; return (*F.en2b(e, nn), rot_b(b))
        s, d, turn = S2[n]; q = off(w, np.array(s), -d); v = w.dir(np.array([s]))[0]; return (*q, math.degrees(math.atan2(v[1], v[0])) + turn)

    def at(n, fn, *a, part=p, r=.5, dz=0.0, **kw): x, y, rot = spot(n); place(part, fn, x, y, z(x, y, r, r, rot) + dz, rot, *a, **kw)
    at("forklift_yellow", forklift, "#dda21c", True, part=q, r=.8, dz=-.01); at("forklift_orange", forklift, "#d5492a", False, part=q, r=.8, dz=-.01); at("skip", skip, part=q, r=1.5); at("ladder_frame", ladder_frame, r=1.2)
    at("mat_shop", lambda t: cube(t, "yard_fabric", -.42, .42, -.30, .30, 0, .02, col("yard_fabric", "#465c2e"), "xXyYZ")); at("mat_office", lambda t: cube(t, "yard_fabric", -1.1, 1.1, -.9, .9, 0, .02, col("yard_fabric", "#46602e"), "xXyYZ"))

    def ropes(t):
        for i, (hx, r) in enumerate((("#b9a182", .30), ("#d5d3cc", .24), ("#8f8574", .35), ("#c8b48f", .20))): a = np.linspace(0, 2 * math.pi * 2.6, 34); rr = r * (1 + .35 * vn(a * .8, i, 5)); curl(t, np.c_[.25 * math.cos(i * 2.1) + np.cos(a) * rr, .16 * math.sin(i * 2.1) + np.sin(a) * rr * .8, .02 + .05 * vn(a * 1.3, i, 8)], .009, hx)
    at("ropes", ropes)

    def white_bags(t):
        sacks(t, 0, "#93a24e", "#e5e3d8", 2, seed=8, second="#b7bf8c")
        for x, y, r in ((-.28, .1, 20), (.30, -.08, -35)): heap(t, "yard_film", (x, y, .38), .30, .27, .62, r, "#ebecea", int(r) + 330, 12, 7, .35, .3, "#9aa1a6")
    at("white_bags", white_bags)

    def blue_bags(t):
        pallet(t, 0, tone="#cdb592", seed=9)
        for x, y, r, s in ((-.25, .22, 10, 0), (.28, .12, 80, 1), (-.1, -.25, -20, 2), (.15, .02, 40, 3)): pillow(t, "yard_film", (x, y, .146 + (.12 if s == 3 else 0)), .62, .42, .13, r, col("yard_film", ("#8fc0d2", "#79aec5")[s % 2])[:3], .06)
    at("blue_bags", blue_bags)

    def pink_boards(t):
        z1 = HEIGHT["yard_boards_navy"]; [cube(t, "yard_board", -1.28, 1.28, -.60, .60, z1 + .03 + i * .045, z1 + .072 + i * .045, col("yard_board", ("#cfcac3", "#c5c0b8", "#e09cc8", "#dd84bd")[i]), "xXyYZ", (.75, 1)) for i in range(4)]; cube(t, "yard_board", -1.27, 1.27, -.6, .6, z1 + .19, z1 + .215, col("yard_board", "#e08cc4"), "xXyYZ")
        for x in (-.85, .8): cube(t, "yard_wood", x - .025, x + .025, -.35, .30, z1 + .215, z1 + .245, col("yard_wood", "#cdb189"), "xXyYZ")
        drape(t, "yard_film", 1.29, .66, .05, z1 + .012, "#c9d2d8", 7, 25, 9, "#4b5464", .05, .7)
    at("pink_boards", pink_boards)

    def dotted(t):
        cube(t, "yard_film", -1.45, 1.45, -.16, .16, .05, .92, col("yard_film", "#efeef0"), "xXyYZ", (.6, 1)); o = .163
        for i in range(24):
            for j in range(3): x, zz = -1.38 + i * .12 + .06 * (j % 2), .20 + j * .24; [t.quad("yard_film", *(((x - .025, s * o, zz), (x + .025, s * o, zz), (x + .025, s * o, zz + .05), (x - .025, s * o, zz + .05)) if s < 0 else ((x + .025, s * o, zz), (x - .025, s * o, zz), (x - .025, s * o, zz + .05), (x + .025, s * o, zz + .05))), color=col("yard_film", "#a88cc0")) for s in (-1, 1)]
        cube(t, "yard_film", -1.46, -1.40, -.165, .165, .05, .925, col("yard_film", "#d8662a"), "xyYZ"); cube(t, "yard_wood", -1.2, 1.2, -.14, .14, 0, .05, col("yard_wood", "#a58a66"), "xXyY")
    at("dotted_box", dotted, r=.9)
    at("white_bundle", lambda t: (cube(t, "yard_film", -1.4, 1.4, -.20, .20, .12, .44, col("yard_film", "#e3e6e6"), "xXyYZ", (.7, 1)), [cube(t, "yard_plastic", x - .02, x + .02, -.205, .205, .12, .445, col("yard_plastic", "#5b6f86"), "yYZ") for x in (-1.0, 0, 1.0)], [cube(t, "yard_wood", x - .05, x + .05, -.3, .3, 0, .12, col("yard_wood", "#98815f"), "xXyYZ") for x in (-.9, .9)]), r=.9)
    at("rolls", lambda t: [tube_y(t, (-.60 + i * .40, 0, .20 + .146), .19, 1.45, ("#e7eceb", "#5aa7a4")[0 if i % 1 == 0 else 1], 12, "yard_film") or tube_y(t, (-.60 + i * .40, -.42, .346), .194, .42, "#3f9c98", 12, "yard_film") for i in range(4)] and pallet(t, 0, 1.6, 1.2, seed=6))
    at("tarp_blue", lambda t: (heap(t, "yard_film", (0, 0, 0), .66, .60, .82, 15, "#1e6fd0", 321, 18, 8, .55, .5, "#12376e"), curl(t, [(-.6, .1, .3), (-.2, .3, .72), (.3, .1, .78), (.62, -.1, .3)], .008, "#e9edf2")))
    
    def tarp_red(t):
        heap(t, "yard_film", (.06, .04, .97), .66, .54, .22, 25, "#b5604a", 317, 24, 9, .50, .8, "#5b2013", .0); heap(t, "yard_film", (-.22, -.14, .97), .42, .34, .24, 60, "#bf7358", 318, 16, 6, .55, .8, "#6b2a17"); drape(t, "yard_film", .64, .54, .10, 1.012, "#9a4a38", 12, 29, 9, "#4e1c12", .10, .05)
        for x, y, r, l, w, sd in ((.52, .46, 38, .98, .42, 1), (-.55, -.40, 215, .45, .5, 2)): cloth(t, (x, y, 1.02), r, l, w, "#ad5a45", sd)
    at("tarp_red", tarp_red); 

    def film_heap(t):                                                                                                                        # filled sacks and film of the board packs, blue and white
        r = np.random.default_rng(391); tones = ("#dfe3ea", "#b7c5de", "#8ea6cf", "#e9e9e6", "#c9d3e4", "#7f98c6")
        for i in range(15): a, d = r.uniform(0, 6.283), r.uniform(.0, 1.0) ** .6; z = .42 * (1 - d) * (i % 2) - .03; heap(t, "yard_film", (1.15 * d * math.cos(a), .85 * d * math.sin(a), z), r.uniform(.34, .52), r.uniform(.28, .42), r.uniform(.40, .62), math.degrees(a), tones[i % 6], 392 + i, 11, 5, .30, .25, "#6b7fa6", 0, 1.8)
        heap(t, "yard_fabric", (1.55, -1.15, -.03), .46, .42, .62, 0, "#b9a183", 410, 12, 6, .3, .3, "#7b6650")
    at("film_heap", film_heap)

    def wall_things(t):
        cube(t, "yard_sheet", -.75, .75, -.28, .28, .04, .07, col("yard_sheet", "#d9dcdc"), "xXyYZ"); [cube(t, "yard_steel", -.55 + i * .42, -.35 + i * .42, -.06, .10, .07, .072, col("yard_steel", "#55585a"), "Z") for i in range(3)]
        for i in range(6): t.color = col("yard_wood", ("#c9ae84", "#b0946d")[i % 2], .9 + .2 * rnd(i, 4)); t.beam((-1.1 + .1 * i, .55 + .13 * i, .05 + .03 * (i % 2)), (.55 + .12 * rnd(i, 2), .40 + .16 * i, .08 + .04 * (i % 3)), .10, .03, "yard_wood")
    at("wall_things", wall_things); at("dark_timber", lambda t: planks(t, 9, 3.4, 1.25, 0, 349, ("#5b4e40", "#6c5d4b", "#4c4238", "#7a6a55"), .10, 6), r=.9)
    for e, n, h, b, tx, ty, tone, lod in PILE_: tilted(p, lambda t: pallet(t, 1 if lod else 3, tone=tone, seed=int(e * 100 + h * 10)), e, n, h, b, tx, ty)
    tilted(p, _grid_crate, 86.15, -68.25, .16, 24, -14, 4); tilted(p, lambda t: cube(t, "yard_plastic", -.42, .42, -.24, .24, 0, .05, col("yard_plastic", "#4489b8"), "xXyYZz"), 86.75, -67.75, .03, 35, 3, 2)
    at("film_white", lambda t: (heap(t, "yard_film", (0, 0, 0), 1.25, .75, .85, 20, "#e6e9ec", 325, 18, 8, .7, .5, "#8895a5"),)); at("tarp_office", lambda t: (cube(t, "yard_wood", -1.0, 1.0, -.7, .7, 0, .85, col("yard_wood", "#8a745a"), "xXyY", (.4, .8)), drape(t, "yard_film", 1.08, .78, .1, .88, "#1f66bd", 13, 25, 9, "#133a70", .06, .45)))

    def charger(t):
        m = "yard_steel"; cube(t, m, -.42, .42, -.33, .33, .08, 1.02, col(m, "#5a5d60"), "xXyYZ", (.6, 1)); cube(t, m, -.44, .44, -.35, .35, .0, .10, col(m, "#38393a"), "xXyYZ"); [cube(t, m, x - .03, x + .03, y - .03, y + .03, 1.02, 1.30, col(m, "#2b2320"), "xXyYZ") for x in (-.3, 0, .3) for y in (-.2, .2)]; cube(t, m, -.36, .36, -.25, -.18, 1.16, 1.24, col("yard_steel", "#5a3527"), "xXyYZz"); cube(t, "yard_plastic", -.25, .25, -.336, -.332, .45, .75, col("yard_plastic", "#c8c6bd"), "y")
    at("charger", charger)

    def crate(t):                                                                                                                            # closed plywood crate on the pink-brown pack, blue film in it
        w = "yard_board"; c = col(w, "#d8cfbf")
        for s in (-1, 1): cube(t, w, -.60, .60, min(s * .47, s * .50), max(s * .47, s * .50), .10, .78, c, "xXyYZz"); cube(t, w, min(s * .57, s * .60), max(s * .57, s * .60), -.47, .47, .10, .78, col(w, "#cbbfab"), "xXyYZz"); [cube(t, "yard_wood", x - .04, x + .04, min(s * .50, s * .525), max(s * .50, s * .525), .06, .80, col("yard_wood", "#c5ad86"), "xXyYZ") for x in (-.52, 0, .52)]
        [cube(t, "yard_wood", x - .05, x + .05, -.48, .48, 0, .10, col("yard_wood", "#a98f6b"), "xXyY", (.5, .8)) for x in (-.5, 0, .5)]; heap(t, "yard_film", (0, 0, .28), .55, .45, .52, 0, "#5f86b8", 331, 12, 6, .6, .5)
    at("crate", crate, dz=HEIGHT["yard_boards_beige"]); at("timber", lambda t: planks(t, 11, 2.7, 1.9, 0, 341, ("#9a8a72", "#b9b3a6", "#83735d", "#c9c6bd"), .45, 9), r=.9)
    at("blue_boards", lambda t: ([cube(t, "yard_board", -1.25, 1.25, -.62, .62, .07 + i * .115, .18 + i * .115, col("yard_board", ("#8b98a3", "#9aa5ad", "#4c86b6", "#3f7db2", "#5b93bd")[i], .92 + .14 * rnd(i, 2)), "xXyY", (.8, 1)) for i in range(5)], cube(t, "yard_board", -1.25, 1.25, -.62, .62, .5, .645, col("yard_board", "#a9b9cb"), "Z"), cube(t, "yard_board", .55, 1.27, -.635, .635, .645, .66, col("yard_board", "#d5dade"), "xXyYZ"), cube(t, "yard_wood", -1.1, 1.1, -.5, .5, 0, .07, col("yard_wood", "#6d5b45"), "xXyY")), r=.9)

    def blue_frames(t):                                                                                                                      # painted frames and poles thrown on a heap
        r = np.random.default_rng(381)
        for i in range(22): a = r.normal(0, .35); l = r.uniform(1.6, 3.4); x, y = r.uniform(-1.0, 1.0), r.uniform(-.75, .75); z = .04 + .42 * r.uniform(0, 1) * (1 - abs(y)); d = np.array([math.cos(a), math.sin(a)]) * l / 2; t.color = col("yard_steel", ("#3a5b9a", "#4a6cae", "#2f4a80", "#7f8896")[i % 4]); t.beam((x - d[0], y - d[1], z), (x + d[0], y + d[1], max(.03, z + r.normal(0, .12))), .05, .05, "yard_steel")
        [cube(t, "yard_sheet", -2.6 + .5 * i, -.4 + .5 * i, 1.0 + .3 * i, 2.1 + .3 * i, .02 + .04 * i, .05 + .04 * i, col("yard_sheet", ("#b9ced8", "#a6c1cd")[i]), "xXyYZ") for i in range(2)]
    at("blue_frames", blue_frames, r=1.2)

    def red_stack(t):                                                                                                                        # stacked red-brown frames
        for i in range(8):
            a = .10 * (rnd(i, 5) - .5); u, v = np.array([math.cos(a), math.sin(a)]), np.array([-math.sin(a), math.cos(a)]); z = .06 + i * .17; t.color = col("yard_rust", ("#a04a35", "#8a3d2c", "#b35a41")[i % 3])
            for e in (-.62, 0, .62): t.beam((*(u * e - v * .48), z), (*(u * e + v * .48), z), .06, .06, "yard_rust")
            for e in (-.45, .45): t.beam((*(v * e - u * .68), z + .06), (*(v * e + u * .68), z + .06), .06, .06, "yard_rust")
    at("red_stack", red_stack)

    def debris(t):                                                                                                                           # behind the dividing fence: orange net, bags, a black tub
        for x, y, rx, h, hx, sd in ((-1.5, 0, .55, .30, "#cf6a35", 1), (-.6, .1, .5, .42, "#e4e2dc", 2), (.35, -.05, .55, .28, "#d9733a", 3), (1.2, .1, .45, .34, "#dedbd3", 4), (2.0, 0, .5, .22, "#c9632f", 5)): heap(t, "yard_film", (x, y, -.03), rx, .36, h, 15 * sd, hx, 385 + sd, 12, 6, .8, .5, "#7c5a46")
        a = np.arange(11) * 2 * math.pi / 10; R = lambda q, z: np.stack([.75 + np.cos(a) * q, .62 + np.sin(a) * q, np.full(11, z)], -1); C = col("yard_plastic", "#2c2d2e"); grid(t, "yard_plastic", np.stack([R(.20, 0), R(.27, .42)], 1), np.zeros((11, 2, 2)), C, flip=True); grid(t, "yard_plastic", np.stack([R(.27, .42), R(.24, .42), R(.0, .10)], 1), np.zeros((11, 3, 2)), C * [.6, .6, .6, .6], flip=True)
    at("debris", debris)

    def red_poles(t):                                                                                                                        # folded orange-red poles of the curtain beside the canopy
        for i in range(11): y = -.32 + .064 * i; a = .10 * (rnd(i, 1) - .5); t.color = col("yard_rust", ("#c25a33", "#a9452a", "#8c4a33", "#77706a")[i % 4]); t.beam((-2.0 + .3 * rnd(i, 2), y, .06 + .09 * (i % 3)), (2.0 - .4 * rnd(i, 3), y + a * 3, .06 + .09 * (i % 3) + .05), .07, .07, "yard_rust")
    at("red_poles", red_poles, r=.9)

    def leaning(t):                                                                                                                          # rusty rack and black frames at the south corner
        for i in range(3):
            y = i * .16; c = ("#8a4a2c", "#3b3734", "#7c4029")[i]
            for x in (-.9 + .1 * i, .9 - .1 * i): t.color = col("yard_rust", c); t.beam((x, y + .75, 0), (x, y, 1.75 - .1 * i), .05, .05, "yard_rust")
            for j in range(5): f = j / 4; t.beam((-.9 + .1 * i, y + .75 * (1 - f), 1.75 * f + .02), (.9 - .1 * i, y + .75 * (1 - f), 1.75 * f + .02), .04, .04, "yard_rust")
        planks(t, 7, 2.2, 1.0, 0, 345, messy=.5, layers=3)
    at("leaning", leaning); at("offcuts", lambda t: planks(t, 7, 1.6, 1.0, 0, 347, ("#c9b08a", "#a97a4e", "#d8d5cc", "#8a6a4c"), .6, 3))
    at("trestle_bundle", lambda t: (cube(t, "yard_film", -2.2, 2.2, -.45, .45, .45, .85, col("yard_film", "#dfe4e8"), "xXyYZz", (.7, 1)), [cube(t, "yard_wood", x - .06, x + .06, -.55, .55, 0, .45, col("yard_wood", "#8d775a"), "xXyY", (.5, .8)) for x in (-1.5, 0, 1.5)]), r=1.2)
    for n, fn in FENCE_THINGS.items(): at(n, fn, r=.4)
    for x, y, r in ((-.32, .1, 20), (.22, -.12, -35), (.05, .38, 80), (.62, .25, 10)): at("rubble_bags", lambda t: heap(t, "yard_film", (x, y, -.02), .27, .24, .55, r, "#ebe9e2", int(r) + 370, 12, 6, .4, .4, "#8f8c84"))
    at("film_shed", lambda t: (heap(t, "yard_film", (0, 0, -.02), .75, .50, .62, 0, "#dfe3e4", 375, 18, 8, .85, .5, "#6b7478"), heap(t, "yard_fabric", (.2, -.75, -.02), .55, .4, .9, 0, "#8a3a30", 376, 14, 7, .6, .5, "#3c1612")))
    for n, x0, x1, y0, y1, h, hx in (("forklift_yellow", -1.25, .65, -.55, .55, 1.0, "#dda21c"), ("forklift_yellow", .76, .96, -.45, .45, 2.1, "#3a3a38"), ("forklift_orange", -1.25, .65, -.55, .55, 1.0, "#d5492a"), ("forklift_orange", .76, .96, -.45, .45, 2.1, "#3a3a38"), ("skip", -2.4, 2.3, -1.05, 1.05, 1.36, "#27406f")): x, y, rot = spot(n); place(x_, cube, x, y, z(x, y, .8, .8, rot), rot, "yard_sheet", x0, x1, y0, y1, .1, h, col("yard_sheet", hx))


def _leaf(t):                                                                                                                                # orange mesh leaf leaning at the lamp post
    m = "yard_plastic"; o = "#e4581c"; [cube(t, m, x - .02, x + .02, -.02, .02, .05, 1.25, col(m, o), "xXyYZ") for x in (-.35, .35)]; [cube(t, m, -.35, .35, -.015, .015, z, z + .04, col(m, o), "xXyYZz") for z in (.08, .45, .83, 1.2)]
    x = np.linspace(-.30, .30, 9); o0 = np.zeros(9); bars(t, m, np.c_[x, o0, o0 + .1], np.c_[x, o0, o0 + 1.22], .008, col(m, o), n=3); cube(t, "yard_wood", -.55, -.45, -.05, .05, 0, 1.0, col("yard_wood", "#7d5a41"), "xXyYZ")


def _trestles(t):
    w = "yard_wood"; c = col(w, "#d1b486")
    for x in (-.55, .60):
        for s in (-1, 1): t.color = c; t.beam((x - .02, s * .34, 0), (x + .02, 0, 1.02), .05, .035, w)
        t.beam((x, -.24, .32), (x, .24, .32), .04, .03, w)
    t.color = col(w, "#c2a273"); t.beam((-.62, 0, .98), (.68, 0, .98), .06, .035, w)
    for x, y, r in ((-.2, .05, 10), (.25, -.08, 80), (.02, .28, 40)): pillow(t, "yard_film", (x, y, 0), .55, .36, .14, r, col("yard_film", "#e7e6e1")[:3], .06)


def _tyre(t): a = np.arange(14) * 2 * math.pi / 14; t.color = col("yard_plastic", "#2c2b29"); t.tube([(math.cos(q) * .25, math.sin(q) * .25, .10) for q in a], .10, "yard_plastic", 7, closed=True)


FENCE_THINGS = dict(gate_leaf=_leaf, trestles=_trestles, tyre=_tyre, beam_old=lambda t: (cube(t, "yard_wood", -.95, .95, -.09, .09, 0, .16, col("yard_wood", "#7d6852"), "xXyYZ", (.6, 1)), cube(t, "yard_wood", -.7, 1.1, .12, .24, 0, .07, col("yard_wood", "#9a8468"), "xXyYZ", (.6, 1))),
                    tarp_brown=lambda t: (heap(t, "yard_film", (0, 0, -.02), .84, .62, .60, 0, "#bf5a30", 361, 15, 6, .55, .5, "#6b2f1c"), heap(t, "yard_fabric", (.08, -.05, .38), .52, .42, .30, 10, "#7a5a49", 362, 12, 5, .5, .5, "#3b2a21")), tarp_orange=lambda t: heap(t, "yard_film", (0, 0, -.02), .82, .62, .58, 0, "#e88a24", 363, 15, 6, .6, .5, "#8a4312"),
                    film_a=lambda t: (heap(t, "yard_film", (-.15, 0, -.02), .55, .42, .48, 0, "#e9ebea", 364, 12, 6, .7, .4, "#8b959a"), pillow(t, "yard_film", (.50, .05, 0), .42, .5, .30, 8, col("yard_film", "#dfe6ea")[:3], .08)), film_b=lambda t: heap(t, "yard_film", (0, 0, -.02), .75, .42, .40, 0, "#eceeec", 365, 13, 5, .7, .4, "#8b959a"),
                    film_c=lambda t: (heap(t, "yard_film", (0, 0, -.02), .70, .42, .34, 0, "#e6e4e2", 366, 13, 5, .7, .4, "#a3525a"), pillow(t, "yard_film", (.22, .02, .24), .5, .34, .13, 15, col("yard_film", "#c9636b")[:3], .06)), film_dark=lambda t: heap(t, "yard_film", (0, 0, -.02), .62, .46, .34, 0, "#33363b", 367, 14, 6, .7, .4, "#0f1012"),
                    pack_white=lambda t: ([cube(t, "yard_wood", x - .045, x + .045, -.36, .36, 0, .10, col("yard_wood", "#8d775a"), "xXyY", (.5, .7)) for x in (-.95, 0, .95)], cube(t, "yard_film", -1.22, 1.22, -.38, .38, .10, .60, col("yard_film", "#f0f1ee"), "xXyYZ", (.7, 1)), cube(t, "yard_film", -1.225, 1.225, -.385, .385, .33, .36, col("yard_film", "#3a3b3d"), "xXyY"), cube(t, "yard_board", -.9, 1.15, -.30, .34, .60, .66, col("yard_board", "#e9e8e3"), "xXyYZ")))


def rot_b(bearing): v = F.bearing2b(bearing); return math.degrees(math.atan2(v[1], v[0]))


# ---------------------------------------------------------------- instances
def places(data, canopy):
    """list of catalogue instances (id, x, y, z, rot)"""
    out = []

    def low(x, y, a, b, rot, keep=.35, b0=None):
        c, s = math.cos(math.radians(rot)), math.sin(math.radians(rot)); q = [(x + c * u - s * v, y + s * u + c * v) for u in (-a, a) for v in (-b if b0 is None else b0, b)]; g = [float(gz(*t)) for t in q]; return min(g) + keep * (max(g) - min(g))

    def add(i, x, y, z, rot, jit=0): out.append(dict(id=i, p=[round(float(x), 3), round(float(y), 3)], z=round(float(z), 3), rot=round(float(rot) % 360, 1), s=1, v=0))
    for q in data.PLACES:
        i, e, n, b = q[:4]; cnt = q[4] if len(q) > 4 else 1; up = q[5] if len(q) > 5 else 0; x, y = F.en2b(e, n); r = rot_b(b); a, w = ASSETS[i][2][0] / 2, ASSETS[i][2][1] / 2; z = low(x, y, a, w, r); h = HEIGHT[i]; z += up * (HEIGHT["yard_boards_print"] if i.startswith("yard_boards") else 1) if up else 0
        for j in range(cnt): k = rnd(j, e, n); add(i, x + .03 * (k - .5) * (j > 0), y + .03 * (rnd(n, j, e) - .5) * (j > 0), z + j * h, r + (180 if rnd(e, j, 2) > .5 and "rack" not in i else 0) + (8 if "pallet" in i else 1.6) * (k - .5) * (j > 0))
    w = border()
    for i, t, d, turn, *q in data.ALONG:                                                                                                    # goods along the fence towards our plot
        x, y = off(w, np.array(t), -d); v = w.dir(np.array([t]))[0]; r = math.degrees(math.atan2(v[1], v[0])) + turn; a, u = ASSETS[i][2][0] / 2, ASSETS[i][2][1] / 2; z = low(x, y, a, u, r) + (q[1] if len(q) > 1 else 0)
        for j in range(q[0] if q else 1): k = rnd(j, t, d); add(i, x + .03 * (k - .5) * (j > 0), y, z + j * HEIGHT[i], r + 1.4 * (k - .5) * (j > 0))
    along = [(*off(w, np.array(t), -.24), math.degrees(math.atan2(*w.dir(np.array([t]))[0][::-1])), L) for t, L in data.RACKS_ALONG]
    for A, S in ((("yard_rack"), [(*F.en2b(e, n), rot_b(b), L) for e, n, b, L in data.RACKS] + along), (("yard_rack_tall"), [(*F.en2b(e, n), rot_b(b), L) for e, n, b, L in data.RACKS_TALL])):
        for x, y, r, L in S:
            c, s = math.cos(math.radians(r)), math.sin(math.radians(r)); z = low(x, y, 1.3, 1.0, r, b0=0); add(A, x, y, z - .02, r)                       # posts to tips of the feet: behind the posts begins the plaza wall
            for i, l, d, u in L: zz = z - .02 + (.10 if l == 0 else LEVELS[A][l - 1] + .13) + .005; add(i, x + c * u - s * d, y + s * u + c * d, zz, r + 180 * (rnd(x, l, d) > .5))
    for bay, row, L in data.CANOPY:
        x, y, rot = canopy(bay, row); z = low(x, y, 1.2, .6, rot)
        for i, c in L:
            for j in range(c): k = rnd(bay, row, z, j); add(i, x + .05 * (k - .5), y + .06 * (rnd(j, bay, row, 3) - .5), z, rot + 180 * (k > .5) + 1.2 * (k - .5)); z += HEIGHT[i]
    f, w = line("f_median_se_ne"); S = np.linspace(0, w.L, 140); Z = tz(*w.at(S).T); Z = np.convolve(np.pad(Z, 4, mode="edge"), np.ones(9) / 9, "valid"); n = int(round(w.L / 2.0)); q = np.linspace(0, w.L, n + 1)   # railing in the planted median: the civic team's picket railing
    for a, b in zip(q[:-1], q[1:]): (x0, y0), (x1, y1) = w.at(np.array([a, b])); add("civic_rail", (x0 + x1) / 2, (y0 + y1) / 2, np.interp((a + b) / 2, S, Z) - .02, math.degrees(math.atan2(y1 - y0, x1 - x0))); out[-1]["wd"] = [round(math.hypot(x1 - x0, y1 - y0) + .05, 3), .06]
    return out


def export(data, canopy):
    """assets, places and catalogue fragment"""
    I = places(data, canopy); U = {q["id"] for q in I} & set(ASSETS); cat = build_assets(U); (ST / "data/furniture.d/site_yard.json").write_text("{\n" + ",\n".join(json.dumps(k) + ": " + json.dumps(v, ensure_ascii=False) for k, v in cat.items()) + "\n}\n")
    (ST / "data/instances/site_yard.json").write_text('{"schema":"status-instances/1",\n"frame":"B, z absolute",\n"asset":null,\n"items":[\n' + ",\n".join(json.dumps(q, separators=(",", ":")) for q in I) + "\n]}\n")
    for f in (ST / "assets/furniture").glob("yard_*.glb"):
        if f.stem not in U: f.unlink()                                                                                                    # assets of an earlier state that nothing uses any more
    print(f"{len(I)} instances of {len(U)} assets, {sum(cat[q['id']]['lods'][0] for q in I if q['id'] in cat)} triangles at LOD0, {sum(cat[q['id']]['lods'][1] for q in I if q['id'] in cat)} at LOD1, {sum((ST / v['glb']).stat().st_size for v in cat.values()) / 1e6:.2f} MB of assets")
