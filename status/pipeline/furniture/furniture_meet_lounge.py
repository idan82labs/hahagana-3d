"""Lounge pieces: armchair, two/three-seat sofa, corner sofa, pouf.
Loose cushions are cloth-simulated (sewn panels, inner pressure, shortened seam thread -> puckers), then slumped and pressed softly
against deck, arms, rest and neighbours, so no two cushions are alike.

    python3 status/pipeline/furniture/furniture_meet_lounge.py [ids]
"""
from furniture_meet_kit import *

WELT = .0038


# ------------------------------------------------------------------ cushions (dense sources, shared by the LODs)
def done(o, loops):
    relax(o, 1, .35, keep=[i for l in loops for i in l]); refine(o, 1); return stash(o)


def seat_cushion(key, x0, x1, y0, y1, z, h, seed, r=.034, pressure=.30, shrink=.018, dent=.006, sides=(1, 1), front=False, mat="fabric_a", shape=None):
    """boxed seat cushion on the deck z, filling x0..x1, y0..y1; pressed flat where it touches (rear always, sides / front optional)"""
    def go():
        g = rng("seat", seed); w, d = x1 - x0 + .010, y1 - y0 + .006; o, top, bot = cushion_mesh("seat", w, d, h, r=r, step=.0255, border=5, material=mat); rest0 = verts(o); crumple(o, seed); inflate(o, pressure=pressure * g.uniform(.93, 1.08), shrink=shrink, bend=2.6, tension=25, frames=26, quality=5)
        V = verts(o); strip = np.arange(len(V)) >= o["strip"]
        for ax, sg, lim in ((0, 1, w / 2), (0, -1, w / 2), (1, 1, d / 2)): n = np.eye(3)[ax] * sg; V = press(V, n * (lim - .005), n, .006, (strip & (rest0[:, ax] * sg > lim - .001)).astype(float))      # boxing may wrinkle, but not cave in
        a = rad(g.uniform(-.3, .3)); c, s = math.cos(a), math.sin(a); V[:, :2] = V[:, :2] @ np.array([[c, s], [-s, c]]); cx, cy = (x0 + x1) / 2, (y0 + y1) / 2; V += [cx, cy, z + .012]
        if dent: V[:, 2] -= (V[:, 2] > z + h * .6) * dent * g.uniform(.6, 1.3) * np.exp(-((V[:, 0] - cx - g.uniform(-.05, .05))**2 + (V[:, 1] - cy - g.uniform(-.01, .06))**2) / .20**2)
        V = press(V, (0, 0, z + .001), (0, 0, 1), .012); V = press(V, (0, y0, 0), (0, 1, 0), .008)
        if sides[0]: V = press(V, (x0 + .0005, 0, 0), (1, 0, 0), .005)
        if sides[1]: V = press(V, (x1 - .0005, 0, 0), (-1, 0, 0), .005)
        if front: V = press(V, (0, y1 - .0005, 0), (0, -1, 0), .005)
        if shape: V = shape(V)
        set_verts(o, V); return done(o, (top, bot)), top, bot
    return memo(key, go)


def back_cushion(key, w, hh, t, seed, x, y, floor, rz=0., lean=10., rest=(4., .25), free=(None, None), pressure=.40, shrink=.030, mat="fabric_a", sag=.012):
    """boxed back cushion standing on the seat (height `floor`) and leaning on the rest.  (x, y) = middle of the rest's face at seat height, front = +y rotated by rz;
    rest = (lean of the rest in degrees, its height above the seat); free = distance to the neighbour on the sitter's left / right"""
    def go():
        g = rng("back", seed); o, top, bot = cushion_mesh("back", w + .016, hh, t, r=.050, step=.0262, border=4, material=mat); crumple(o, seed, .0022); inflate(o, pressure=pressure * g.uniform(.92, 1.1), shrink=shrink, bend=1.3, tension=22, frames=26, quality=5)
        V = verts(o); zc = t / 2; u, v = V[:, 0] / w, V[:, 1] / hh; V[:, 2] = zc + (V[:, 2] - zc) * (1 - .30 * v); V[:, 1] -= sag * g.uniform(.6, 1.4) * sstep(-.1, .5, v) * (1 - (2 * np.clip(u + g.uniform(-.08, .08), -.5, .5))**2) + .010 * (v + .5)**2   # filling sinks to the bottom, top edge drops
        V[:, 0] *= 1 - .022 * (v + .5); V[:, 2] -= .020 * (v + .5)**2; V[:, 1] += hh / 2; V = upright(V, lean + g.uniform(-1, 1), roll=g.uniform(-.7, .7), t=(0, .030, floor + .012))
        a = rad(rest[0]); fade = 1 - sstep(rest[1] - .01, rest[1] + .10, V[:, 2] - floor); V = press(V, (0, .001, floor), (0, math.cos(a), math.sin(a)), .010, fade); V = press(V, (0, 0, floor + .001), (0, 0, 1), .016)
        for d, n in zip(free, (-1, 1)):
            if d is not None: V = press(V, (n * d, 0, 0), (-n, 0, 0), .006)
        a = rad(rz + g.uniform(-.6, .6)); c, s = math.cos(a), math.sin(a); V[:, :2] = V[:, :2] @ np.array([[c, s], [-s, c]]) + [x, y]; set_verts(o, V); return done(o, (top, bot)), top, bot
    return memo(key, go)


def scatter(key, w, h, seed, x, y, floor, rz=0., lean=18., roll=0., behind=10., pressure=1.8, mat="fabric_b", plump=1.):
    """knife-edge scatter cushion leaning on whatever stands behind it (a face leaning back by `behind` degrees through (x, y))"""
    def go():
        g = rng("scatter", seed); o, per = pillow_mesh("pillow", w, h, step=.0225, material=mat, r=.030, ears=.040); crumple(o, seed, .0035, 3.); inflate(o, pressure=pressure * g.uniform(.9, 1.1), shrink=.040, bend=.6, tension=16, frames=26, quality=5)
        V = verts(o); v = V[:, 1] / h; V[:, 2] *= plump * (1 - .28 * v); V[:, 1] -= .016 * sstep(0, .5, v) * (1 - (2 * np.clip(V[:, 0] / w, -.5, .5))**2); V[:, 1] += h / 2; V = upright(V, lean, roll=roll, t=(0, .030, 0)); V[:, 2] -= np.percentile(V[:, 2], 1.5) - .004
        V = press(V, (0, 0, 0), (0, 0, 1), .018); a = rad(behind); V = press(V, (0, .001, 0), (0, math.cos(a), math.sin(a)), .012); a = rad(rz); c, s = math.cos(a), math.sin(a); V[:, :2] = V[:, :2] @ np.array([[c, s], [-s, c]]) + [x, y]; V[:, 2] += floor; set_verts(o, V); return done(o, (per,)), per
    return memo(key, go)


def runs(P, N, keep):
    """visible stretches of a closed seam"""
    k = np.array([bool(keep(p)) for p in P])
    if k.all(): return [(P, N, True)]
    if not k.any(): return []
    s = int(np.argmin(k)); k, P, N = np.roll(k, -s), np.roll(P, -s, 0), np.roll(N, -s, 0); out, i = [], 0
    while i < len(k):
        if k[i]:
            j = i
            while j < len(k) and k[j]: j += 1
            if j - i > 3: out.append((P[i:j], N[i:j], False))
            i = j
        else: i += 1
    return out


def put(src, L, tris, name, loops=(), welt=WELT, tol=.0010, drop=None, keep=lambda p: True, sides=4):
    """LOD copy of a simulated cushion plus the welts on its seams; tris = budget (LOD0) or panel divisions (LOD1)"""
    if L: return subsample(src, *tris, name, rear="rim" if name.startswith("seat") else True)
    objs = [reduce(src, tris, name, drop)]
    if L == 0:
        V = verts(src); n = np.empty(len(src.data.vertices) * 3, "f4"); src.data.vertices.foreach_get("normal", n); N = n.reshape(-1, 3)
        for k, l in enumerate(loops):
            for q, (P, M, cl) in enumerate(runs(V[l], N[l], keep)): objs.append(cord(f"{name}w{k}{q}", P + M * welt * .40, welt, src.data.materials[0].name, sides, closed=cl, tol=tol))
    return objs


# ------------------------------------------------------------------ sofas
ARM, Z0, ZD, ARM_H, BACK_T, BACK_H, LEAN = .125, .128, .272, .575, .135, .680, .030


def tilt(ax, at, s=-1):
    """rest leans back towards the top: verts beyond `at` along axis ax move by -LEAN"""
    def f(V): V = V.copy(); V[:, ax] += np.where(V[:, ax] > at, s * LEAN * np.clip((V[:, 2] - ZD) / (BACK_H - ZD), 0, 1)**1.2, 0); return V
    return f


def block(name, lo, hi, L, r=.030, bulge=.006, deform=None, welt=None, step=(.115, .24, 9), mat="fabric_a", keep=lambda p: True):
    o, loops = soft_box(name, lo, hi, r, mat, L, step[L], bulge, deform=deform); objs = [o]
    if L == 0 and welt:
        P, N = loops[welt]
        for q, (A, B, cl) in enumerate(runs(P, N, keep)): objs.append(cord(f"{name}w{q}", A + B * .0012, WELT, mat, 4, closed=cl, tol=.0012))
    return objs


def legs(spec, L, seg=16):
    out = []
    for i, (x, y, sx, sy) in enumerate(spec): out += turned_leg(f"leg{i}", x, y, Z0, L, .0225, .0130, (sx, sy), seg=seg)
    return out


def seat_tri(L, w, d): return int(1150 * w * d / .60) if L == 0 else (max(6, round(w / .075)) + 1, max(6, round(d / .080)) + 1)


def sofa(L, key, W, D, H, n, pillows):
    hx, hy = W / 2, D / 2; objs = block("rest", (-hx, -hy, Z0), (hx, -hy + BACK_T, BACK_H), L, deform=tilt(1, -hy + BACK_T * .5), welt="+z")
    for sg in (-1, 1): x0, x1 = sorted((sg * hx, sg * (hx - ARM))); objs += block(f"arm{sg}", (x0, -hy + BACK_T - .012, Z0), (x1, hy, ARM_H), L, bulge=.007, welt="+y")
    objs += block("rail", (-hx + ARM + .001, -hy + BACK_T - .03, Z0), (hx - ARM - .001, hy - .006, ZD), L, r=.014, bulge=.003, step=(.45, .9, 9))
    lx, ly = hx - .115, hy - .095; objs += legs([(-lx, ly, -.022, .018), (lx, ly, .022, .018), (-lx, -ly, -.022, -.018), (lx, -ly, .022, -.018)] + ([(0, ly + .02, 0, 0), (0, -ly, 0, 0)] if n > 2 else []), L, 16 if n < 3 else 12)
    xs = np.linspace(-hx + ARM, hx - ARM, n + 1); y0 = -hy + BACK_T; y1 = hy - .004; th = .116; zs = ZD + th + .034
    if L == 2:
        for i in range(n):
            objs.append(soft_box(f"s{i}", (xs[i] + .006, y0, ZD), (xs[i + 1] - .006, hy + .004, zs - .008), .02, "fabric_a", 2)[0])
            o = soft_box(f"b{i}", (xs[i] + .012, 0, 0), (xs[i + 1] - .012, .175, H - zs + .012), .02, "fabric_a", 2)[0]; o.data.transform(Matrix.Translation((0, y0 + .012, zs - .012)) @ Matrix.Rotation(rad(9), 4, "X")); objs.append(o)
        return objs
    for i in range(n):
        src, top, bot = seat_cushion(f"s{i}", xs[i], xs[i + 1], y0, y1, ZD, th, (key, i)); objs += put(src, L, seat_tri(L, xs[1] - xs[0], .75), f"seat{i}", (top, bot), drop=lambda c, nn: nn.z < -.6 and c.z < ZD + .02 and c.y < y1 - .035, keep=lambda p: p[1] > y0 + .12 and (p[2] > ZD + .05 or p[1] > y1 - .03))
        w = xs[i + 1] - xs[i] - .012; b, bt, bb = back_cushion(f"b{i}", w, H - zs + .010, .092, (key, "b", i), (xs[i] + xs[i + 1]) / 2, y0 + .004, zs - .008, free=(w / 2 + .005, w / 2 + .005)); objs += put(b, L, (860 if n < 3 else 800, (11, 7))[L], f"back{i}", (bt, bb), tol=.0010 if n < 3 else .0020, keep=lambda p: p[2] > zs + .03 and (p[1] > y0 + .06 or p[2] > BACK_H - .04), drop=lambda c, nn: nn.y < -.5 and c.z < BACK_H - .06)
    for k, (x, y, rz, lean, roll) in enumerate(pillows):
        p, per = scatter(f"p{k}", .455, .455, (key, "p", k), x, y, zs - .010, rz, lean, roll); objs += put(p, L, (640, (9, 9))[L], f"pillow{k}", (per,), .0030, .0022)
    return objs


@asset("sofa_2", note="two-seat lounge sofa; back rest at -y, sitters look to +y; seat height 0.43")
def sofa_2(L): return sofa(L, "s2", 1.70, .88, .78, 2, [(-.515, -.120, -20, 20, 4)])


@asset("sofa_3", note="three-seat lounge sofa; back rest at -y, sitters look to +y; seat height 0.43")
def sofa_3(L): return sofa(L, "s3", 2.30, .90, .78, 3, [(-.815, -.125, -22, 20, -4), (.800, -.125, 19, 19, 5)])


@asset("sofa_corner", note="L-shaped sofa: main run along -y (sitters look to +y), return along -x with an open end at +y (sitters look to +x); arm at +x; seat depth 0.77, seat height 0.43")
def sofa_corner(L):
    hx, hy = 1.40, 1.00; xi, yi = -hx + BACK_T, -hy + BACK_T; xr, yf = -.500, -.100; objs = block("restA", (-hx, -hy, Z0), (hx, yi, BACK_H), L, deform=tilt(1, -hy + BACK_T * .5), welt="+z", step=(.21, .4, 9)); f = tilt(0, -hx + BACK_T * .5)
    objs += block("restB", (-hx, yi - .012, Z0), (xi, hy, BACK_H), L, deform=lambda V: np.where((V[:, 1] > yi + .02)[:, None], f(V), V), welt="+y", step=(.21, .4, 9)); objs += block("arm", (hx - ARM, yi - .012, Z0), (hx, yf, ARM_H), L, bulge=.007, welt="+y")
    objs += block("deckA", (xi - .03, yi - .03, Z0), (hx - ARM - .001, yf - .006, ZD), L, r=.014, bulge=.003, step=(.50, .9, 9)); objs += block("deckB", (xi - .03, yf - .030, Z0), (xr - .006, hy - .006, ZD), L, r=.014, bulge=.003, step=(.50, .9, 9))
    objs += legs([(-hx + .11, -hy + .10, -.02, -.02), (hx - .11, -hy + .10, .02, -.02), (hx - .11, yf - .10, .02, .02), (-hx + .11, hy - .11, -.02, .02), (xr - .10, hy - .11, .02, .02)] + ([(.36, -hy + .10, 0, 0), (.36, yf - .08, 0, 0), (xr - .09, yf + .05, 0, 0)] if L < 2 else []), L, 10)
    th, zs = .116, ZD + .150; xm = (xr + hx - ARM) / 2; x1 = hx - ARM; H = .76
    if L == 2:
        for i, (a, b) in enumerate((((xi, yi, ZD), (x1 - .004, yf, zs - .008)), ((xi, yf + .004, ZD), (xr, hy, zs - .008)))): objs.append(soft_box(f"s{i}", a, b, .02, "fabric_a", 2)[0])
        for i, (w, t, rz) in enumerate(((x1 - xi - .02, ((xi + x1) / 2, yi + .012), 0), (1.50, (xi + .012, yi + .98), -90))):
            o = soft_box(f"b{i}", (-w / 2, 0, 0), (w / 2, .175, H - zs + .012), .02, "fabric_a", 2)[0]; o.data.transform(Matrix.Translation((*t, zs - .012)) @ Matrix.Rotation(rad(rz), 4, "Z") @ Matrix.Rotation(rad(9), 4, "X")); objs.append(o)
        return objs
    low = lambda c, nn: nn.z < -.6 and c.z < ZD + .02 and c.y < hy - .035 and not (c.x > xr - .035 and c.y > yf - .035); up = lambda p: p[0] > xi + .13 and p[1] > yi + .12
    for i, (a, b, c, d, sides, fr, kp) in enumerate(((xi, xr, yi, yf, (1, 1), True, lambda p: up(p) and p[2] > ZD + .06), (xr, xm, yi, yf - .004, (1, 1), False, lambda p: p[1] > yi + .12 and (p[2] > ZD + .05 or p[1] > yf - .034)), (xm, x1, yi, yf - .004, (1, 1), False, lambda p: p[1] > yi + .12 and (p[2] > ZD + .05 or p[1] > yf - .034)), (xi, xr - .004, yf, hy - .004, (1, 0), False, lambda p: p[0] > xi + .12 and (p[2] > ZD + .05 or p[0] > xr - .034 or p[1] > hy - .034)))):
        src, top, bot = seat_cushion(f"s{i}", a, b, c, d, ZD, th, ("sc", i), sides=sides, front=fr); objs += put(src, L, (seat_tri(0, (b - a), (d - c) * .52), seat_tri(1, (b - a) * .85, (d - c) * .85))[L], f"seat{i}", (top, bot), drop=low, keep=kp, tol=.0034, sides=3)
    wb = lambda ax, r0: (lambda p: p[2] > zs + .03 and (p[ax] > r0 + .06 or p[2] > BACK_H - .04)); fl = zs - .008; hh = H - zs + .010
    for i, (w, x, y, rz) in enumerate(((xr - xi - .012, (xi + xr) / 2, yi + .004, 0), (xm - xr - .012, (xr + xm) / 2, yi + .004, 0), (x1 - xm - .012, (xm + x1) / 2, yi + .004, 0), (.560, xi + .004, yf - .285, -90), (.940, xi + .004, yf + .474, -90))):
        b, bt, bb = back_cushion(f"b{i}", w, hh, .092, ("sc", "b", i), x, y, fl, rz, free=(w / 2 + .005, w / 2 + .005)); ax = 0 if rz else 1; objs += put(b, L, (int(600 * (.72 + .36 * (w - .56))), (max(7, round(w / .085)) + 1, 7))[L], f"back{i}", (bt, bb), keep=wb(ax, xi if rz else yi), drop=(lambda c, nn: nn.x < -.5 and c.z < BACK_H - .06) if rz else (lambda c, nn: nn.y < -.5 and c.z < BACK_H - .06), tol=.0042, sides=3)
    for k, (x, y, rz, lean, roll) in enumerate(((hx - ARM - .245, yi + .175, 20, 20, 5), (xi + .275, yi + .275, -45, 22, 3), (xi + .185, yf + .70, -104, 21, -4))):
        p, per = scatter(f"p{k}", .455, .455, ("sc", "p", k), x, y, zs - .010, rz, lean, roll); objs += put(p, L, (430, (8, 8))[L], f"pillow{k}", (per,), .0030, .0034)
    return objs


@asset("sofa_corner_r", group="meet", name_en="Corner sofa, mirrored", name_he="ספה פינתית, ראי", stretch=None, note="mirror image of sofa_corner: return along +x with the open end at +y, arm at -x")
def sofa_corner_r(L): return [mirror(o, 0, o.name + "_m") for o in sofa_corner(L)]


# ------------------------------------------------------------------ armchair
def shell_band(L):
    """upholstered band around the seat: plan = U centreline with a rounded section and half-round arm ends"""
    z0, t, a, b, yf = .165, .086, .3045, .3045, .235; th = np.linspace(0, math.pi, 60); p = 2.7; U = np.array([(a, yf)] + [(a * np.sign(math.cos(q)) * abs(math.cos(q))**(2 / p), -b * abs(math.sin(q))**(2 / p)) for q in th] + [(-a, yf)]); U = resample(spline(U, 600), 1200); sl = arclen(U); Ln = sl[-1]
    n = (40, 16, 8)[L]; seams = (.5 - .125, .5 + .125); s = np.linspace(0, 1, n + 1); s = np.array(sorted(set(np.round(np.concatenate([s, *([k - .0045, k, k + .0045] for k in (seams if L == 0 else ()))]), 5)))); C = np.stack([np.interp(s * Ln, sl, U[:, k]) for k in (0, 1)], 1); T = np.gradient(U, axis=0); T = norm(np.stack([np.interp(s * Ln, sl, T[:, k]) for k in (0, 1)], 1)); N = np.stack([-T[:, 1], T[:, 0]], 1)     # walking right arm -> rear -> left arm: left of the way is ... outside
    if (N[len(N) // 2] @ np.array([0, -1.])) < 0: N = -N
    k = (6, 3, 2)[L]; ph = np.linspace(0, math.pi, k + 1)[1:-1]; ring, cen, si, lat = [], [], [], []
    for i in range(len(s)): ring.append(N[i]); cen.append(C[i]); si.append(s[i]); lat.append(1.)
    for q in ph: ring.append(N[-1] * math.cos(q) + T[-1] * math.sin(q)); cen.append(C[-1]); si.append(1.); lat.append(math.cos(q))
    for i in range(len(s))[::-1]: ring.append(-N[i]); cen.append(C[i]); si.append(s[i]); lat.append(-1.)
    for q in ph: ring.append(-N[0] * math.cos(q) - T[0] * math.sin(q)); cen.append(C[0]); si.append(0.); lat.append(-math.cos(q))
    ring, cen, si, lat = map(np.array, (ring, cen, si, lat)); q = np.abs(si - .5) * 2; h = lerp(.760, .612, sstep(.20, .80, q)) - .016 * sstep(.72, 1., q); lean = lerp(.030, .010, sstep(.2, .7, q)); out = np.array([N[int(np.argmin(np.abs(s - v)))] for v in si]); R = .046
    rows = [(j, 0.) for j in ((0, .03, .22, .45, .68, .88, 1.), (0, .3, .7, 1.), (0, 1.))[L]] + [(1., rad(w)) for w in ((20, 40, 60, 78, 90), (35, 65, 90), (50, 90))[L]]; G = np.zeros((len(ring), len(rows), 3)); sn = np.array([min(abs(v - w) for w in seams) for v in si])
    for r, (j, w) in enumerate(rows):
        z = z0 + (h - R - z0) * j + R * math.sin(w); tk = t / 2 * (1.06 - .16 * j) * math.cos(w); pad = np.where(lat < 0, .010, .005) * math.sin(math.pi * min(1, j * .94)) * (math.cos(w)) * np.abs(lat); g = 0.
        if L == 0: g = -.0030 * np.exp(-(sn / .003)**2) * (lat > .5) * math.cos(w)**.5 + .0011 * fbm(cen[:, 0] * 1.3 + ring[:, 0] * .1, cen[:, 1] * 1.3 + z, "band", 2, 1.9) * math.cos(w)
        if j == 0 and r == 0: tk -= .006
        P = cen + ring * (tk + pad + g)[:, None] + out * (lean * ((z - z0) / .55)**1.3)[:, None]; G[:, r] = np.c_[P, z]
    o = grid("band", G, "fabric_b", close_u=True, flip=True, angle=60 if L else 75); objs = [o]; m = len(s)
    objs.append(mesh("bandbot", G[:, 0], [list(range(len(G)))], "plastic_black", G[:, 0, :2], 30))
    if L == 0:   # welt: up the front of the left/right arm end, along the outer top edge
        c0, c1 = m + 1, len(ring) - 2; r = len(rows) - 5; K = len(ring); row = np.array([G[i % K, r] for i in range(c1, K + c0 + 1)]); ls = arclen(row); rho = .038
        def surf(l, d):   # l = way along the top edge from the riser, d = depth below the edge, both on the surface
            u = float(np.interp(l, ls, np.arange(len(row)))); i = min(int(u), len(row) - 2); out_ = []
            for c in (i, i + 1): q = G[(c + c1) % K, :r + 1][::-1]; out_.append(np.array([np.interp(d, arclen(q), q[:, k]) for k in range(3)]) + np.array([*ring[(c + c1) % K], 0]) * .0010)
            return out_[0] * (1 - (u - i)) + out_[1] * (u - i)
        a_ = np.linspace(0, math.pi / 2, 7); dmax = arclen(G[c1, :r + 1])[-1] - .012; way = [(0, d) for d in np.linspace(dmax, rho, 8)[:-1]] + [(rho * (1 - math.cos(q)), rho * (1 - math.sin(q))) for q in a_]; way += [(l, 0) for l in np.linspace(rho, ls[-1] - rho, 90)[1:-1]] + [(ls[-1] - l, d) for l, d in way[::-1]]
        objs.append(cord("bandwelt", np.array([surf(*q) for q in way]), WELT, "fabric_b", 5, closed=False, tol=.0007))
    return objs


@asset("armchair_lounge", note="low tub chair: band rising from the arms (0.60) to the back (0.76), loose seat cushion (0.43), kidney cushion; opens to +y")
def armchair_lounge(L):
    objs = shell_band(L); zb, zd = .165, .285; w = .2585
    for i, (x, y, sx, sy) in enumerate(((.225, .205, .020, .020), (-.225, .205, -.020, .020), (.200, -.215, .018, -.020), (-.200, -.215, -.018, -.020))): objs += turned_leg(f"leg{i}", x, y, zb, L, .0205, .0120, (sx, sy))
    # seat platform: rear follows the band, front gently bowed and padded
    n = (14, 6, 2)[L]; fr = [(w + .012 - 2 * (w + .012) * k / n, (.274 if L == 1 else .262) + .034 * (1 - (2 * k / n - 1)**2)) for k in range(n + 1)]; O = np.array([((w + .012) * np.sign(math.cos(q)) * abs(math.cos(q))**.74, -(w + .012) * abs(math.sin(q))**.74) for q in np.linspace(math.pi, 0, (10, 7, 4)[L])] + fr); r = .016
    pr = [(r, zb), (r * .3, zb + r * .3), (0, zb + r), (-.003, (zb + zd) / 2), (0, zd - r), (r * .3, zd - r * .3), (r, zd)] if L == 0 else [(0, zb + .004), (0, zd)]; objs.append(slab("platform", O, pr, "fabric_b", angle=60, weighted=False))
    if L == 2: return objs + [slab("seat", rrect(.51, .59, .08, 1, 0, .045), [(0, zd), (0, zd + .125), (.02, zd + .147)], "fabric_b", angle=50)]
    def d_shape(V):   # rear corners follow the band
        q = np.clip((-V[:, 1] - .05) / .22, 0, 1); lim = w * (1 - .50 * q**2.6); s = np.sign(V[:, 0]); ax = lim - soft_clamp(lim - np.abs(V[:, 0]), .008); V[:, 0] = s * ax; V[:, 1] += .030 * (1 - (V[:, 0] / w)**2) * sstep(.10, .32, V[:, 1]) - .012; return V
    src, top, bot = seat_cushion("seat", -w, w, -.262, .318, zd, .112, "arm", r=(.17, .045), mat="fabric_b", shape=d_shape, sides=(0, 0), pressure=.34); objs += put(src, L, (1250, (10, 11))[L], "seat", (top, bot), tol=.0006, drop=lambda c, nn: nn.z < -.6 and c.z < zd + .02 and c.y < .225 + .034 * (1 - (c.x / .27)**2), keep=lambda p: p[1] > -.13 and (p[2] > zd + .05 or p[1] > .15))
    p, per = scatter("pk", .400, .270, "kid", .012, -.232, zd + .132, 3, 15, -2, behind=5., mat="fabric_a", pressure=1.9); objs += put(p, L, (460, (9, 7))[L], "kidney", (per,), .0028, .0012); return objs


# ------------------------------------------------------------------ pouf
@asset("pouf", note="upholstered drum: eight wall panels between two piping seams, crowned top, leather carry loop at +x")
def pouf(L):
    R, z1, z2 = .2435, .030, .362; n = (72, 24, 14)[L]; K = 8; A = np.linspace(0, 2 * math.pi, n, endpoint=False); d = np.abs((A * K / (2 * math.pi) + .5) % 1 - .5) / K * 2 * math.pi * R; objs = []
    fold = lambda a, z, f, s: fbm(np.cos(a) * R * f, np.sin(a) * R * f, s, 2, 1.5)
    if L == 0: A = np.sort(np.concatenate([np.linspace(0, 2 * math.pi, 48, endpoint=False), *[2 * math.pi * k / K + np.array([-.030, .030]) for k in range(K)]])); n = len(A); d = np.abs((A * K / (2 * math.pi) + .5) % 1 - .5) / K * 2 * math.pi * R
    js = ((0, .05, .16, .32, .5, .68, .84, .95, 1.), (0, .2, .5, .8, 1), (0, .5, 1))[L]; G = np.zeros((n, len(js), 3))
    for r, j in enumerate(js):
        z = z1 + (z2 - z1) * j; b = .0085 * math.sin(math.pi * j)**.7 + .001; e = min(j, 1 - j); rr = R + b * (1 if L else .55 + .45 * sstep(0, .055, d))
        if L == 0: rr = rr - .0034 * np.exp(-(d / .0045)**2) + .0020 * fold(A, z, 5.5, "f1") * math.exp(-e / .14) + .0016 * fold(A, z, 1.6, "f2") * (j * (1 - j) * 4)
        G[:, r] = np.c_[rr * np.cos(A), rr * np.sin(A), np.full(n, z)]
    objs.append(grid("wall", G, "fabric_b", close_u=True, angle=None))
    qs = ((0, .035, .10, .20, .36, .58, .80), (0, .10, .35, .7), (0, .4))[L]; T = np.zeros((n, len(qs), 3)); e0 = np.linalg.norm(G[:, -1, :2], axis=1)
    for r, q in enumerate(qs):
        rad_ = e0 * (1 - q); z = z2 + .054 * bull(q, 1.0)**.9 - .006 * math.exp(-((1 - q) / .4)**2); zz = np.full(n, z)
        if L == 0 and r: zz = zz + .0022 * fold(A, z, 6., "t1") * math.exp(-q / .12) * min(1, q / .035) + .0022 * fbm(np.cos(A) * rad_, np.sin(A) * rad_, "t2", 2, 3.)
        T[:, r] = np.c_[rad_ * np.cos(A), rad_ * np.sin(A), zz]
    zc = z2 + .054 - .006 + (.0022 * float(fbm(np.zeros(1), np.zeros(1), "t2", 2, 3.)[0]) if L == 0 else 0); V = np.vstack([T.transpose(1, 0, 2).reshape(-1, 3), [[0, 0, zc]]]); F = [(a * n + i, a * n + (i + 1) % n, (a + 1) * n + (i + 1) % n, (a + 1) * n + i) for a in range(len(qs) - 1) for i in range(n)] + [((len(qs) - 1) * n + i, (len(qs) - 1) * n + (i + 1) % n, len(V) - 1) for i in range(n)]
    objs.append(mesh("top", V, F, "fabric_b", V[:, :2], None)); objs.append(lathe("plinth", [(.212, 0), (.212, .024), (.236, .0285), (.243, z1)] if L == 0 else [(.212, 0), (.225, z1 - .001), (.2435, z1)], "plastic_black", (36, 24, 14)[L], 40, close_top=False))
    if L == 0:
        a = np.linspace(0, 2 * math.pi, 60, endpoint=False)      # piping runs smoothly across the ends of the wall seams
        for nm, z in (("p1", z2), ("p0", z1)): rr = R + .0032 + .0020 * fold(a, z, 5.5, "f1"); objs.append(cord(nm, np.c_[rr * np.cos(a), rr * np.sin(a), np.full(60, z)], .0046, "fabric_b", 5))
        y = np.linspace(-1, 1, 11); ang = y * .32; bow = .030 * np.cos(y * math.pi / 2)**.8; rr = R + .0065 + bow; objs.append(sweep("loop", np.c_[rr * np.cos(ang), rr * np.sin(ang), .318 + .012 * np.cos(y * math.pi / 2)], rrect(.0032, .026, .0012, 1), "leather_tan", start=(1, 0, 0), angle=40))
        for s in (-1, 1): a = s * .315; objs.append(cylinder(f"rivet{s}", ((R + .0085) * math.cos(a), (R + .0085) * math.sin(a), .318), .0045, .004, "metal_black", 10, axis="X"))
    return objs


if __name__ == "__main__": run()
