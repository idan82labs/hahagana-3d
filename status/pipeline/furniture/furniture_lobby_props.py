"""Small things for the cafe and the shops: crockery, jars, bags, pastries, machines, vases, books, textiles. All functions return pieces standing on z = 0, centred, front +y; L = LOD."""
from furniture_lobby_lib import *
from furniture_lobby_textures import uv as reg, PX
from furniture_lobby_walls import pic
G, MT, PR = "lobby_prop_gloss", "lobby_prop_matte", "lobby_print"


def S(L, a, b=None, c=None): return (a, b or max(6, a // 2), c or max(4, a // 4))[L]


# ------------------------------------------------------------------ crockery
def cup(L, r=.041, h=.058, mat="ceramic_white", handle=True, saucer=False, fill=None, ang=0, fine=True, hollow=True, foot=False):
    """cappuccino cup (r = rim radius), handle towards +x; foot = closed underside for cups that stand upside down"""
    n = S(L, 20) if fine else S(L, 13, 8, 5); o = []; z = .009 if saucer else 0
    if L == 0 and not fine: p = [(r * .60, 0), (r * .63, .006), (r * .93, h * .55), (r, h), (r - .003, h), (r * .84, h * .5), (0, h * .4)][:None if hollow else 5]
    elif L == 0: p = fillet([(0, .003), (r * .50, .003), (r * .54, 0), (r * .60, 0), (r * .62, .006), (r * .93, h * .55), (r, h), (r - .0028, h), (r * .87, h * .52), (r * .52, .010), (0, .008)], [0, 0, .001, .001, .004, .02, .001, .001, .02, .008, 0], (2 if True else 1))
    elif L == 1: p = [(r * .6, 0), (r * .93, h * .55), (r, h), (r - .004, h), (0, h * .55)]
    else: p = [(r * .62, 0), (r, h), (0, h)]
    if foot: p = [(0, .001)] + list(p)
    o.append(lathe(p, n, mat, sa=60))
    if fill and L < 2: o.append(lathe([(r * .955, h - .0085), (r * .55, h - .0075), (0, h - .0075)], n, G).tint(fill))
    if handle and L < 2: t = spline([(r * .90, 0, h * .84), (r * 1.38, 0, h * .86), (r * 1.56, 0, h * .56), (r * 1.20, 0, h * .30), (r * .80, 0, h * .30)], (9 if fine else 6, 4)[L]); o.append(tube(t, .0036, mat, (6 if fine else 4, 3)[L], caps=False))
    group(o, lambda q: q.move(0, 0, z * .55))
    if saucer: o.append(lathe([(0, .002), (.036, .002), (.040, 0), (.046, 0), (.074, .0105), (.0745, .0125), (.050, .0052), (.030, .0045), (0, .0045)] if L == 0 else [(.045, 0), (.074, .012), (0, .006)], n, mat, sa=60))
    return group(o, lambda q: q.rz(ang))


def cups(L, k=4, r=.041, h=.058, key="c", mat="ceramic_white"):
    """tower of nested cups"""
    g = rng(key); o = []
    if L == 2: return [lathe([(r * .7, 0), (r, h * .8), (r, h + (k - 1) * h * .52), (0, h + (k - 1) * h * .52)], 7, mat)]
    for i in range(k): o += group(cup(L, r, h, mat, True, ang=g.uniform(-40, 220) if i else g.uniform(20, 80), fine=False, hollow=i == k - 1), lambda q: q.move(g.uniform(-.001, .001), 0, i * h * .52))
    return o


def paper_cups(L, k=9, r=.040, h=.105, col="#f2efe8", band="#b98f61"):
    """stack of take-away cups, upside down"""
    n = S(L, 14); o = []; p = .0085; t = h + (k - 1) * p
    if L == 2: return [lathe([(r, 0), (r * .92, t), (0, t)], 6, MT).tint(col)]
    z = 0; P = []
    for i in range(k): P += [(r + .0016, i * p + .0006), (r - .0004, i * p + .0050)] if L == 0 else [(r + .001, i * p), (r - .001, i * p + p * .7)]
    z = (k - 1) * p; P += [(r * .96, z + .018), (r * .715, z + h - .002), (r * .70, z + h), (r * .66, z + h), (r * .655, z + h - .006), (0, z + h - .006)]; o.append(lathe(P, n, MT, sa=40).tint(col)); return o


def takeaway(L, col="#b98f61", lid="#232323"):
    n = S(L, 18); o = [lathe([(0, 0), (.029, 0), (.030, .002), (.0405, .107), (.0425, .109), (.0425, .112), (0, .112)] if L == 0 else [(.029, 0), (.041, .11), (0, .11)], n, MT, sa=40).tint("#efebe2")]
    if L < 2: o += [lathe([(.0326, .024), (.0333, .025), (.0382, .076), (.0378, .077)], n, MT).tint(col), lathe([(.0435, .108), (.0442, .110), (.0442, .115), (.0415, .117), (.0405, .127), (.037, .128), (.036, .124), (0, .124)] if L == 0 else [(.044, .108), (.044, .115), (.04, .127), (0, .125)], n, G, sa=40).tint(lid)]
    return o


def plates(L, k=8, r=.105, mat="ceramic_white"):
    n = S(L, 18, 12, 7)
    if L == 2: return [lathe([(r * .7, 0), (r, k * .0075 + .012), (0, k * .0075 + .012)], n, mat)]
    P = [(0, 0), (r * .60, 0)]
    for i in range(k): P += [(r, i * .0075 + .0125), (r * .975, i * .0075 + .0160)] if L == 0 else [(r, i * .0075 + .013), (r * .97, i * .0075 + .016)]
    z = (k - 1) * .0075; P += [(r * .66, z + .0055), (0, z + .005)]; return [lathe(P, n, mat, sa=50)]


def bowl_stack(L, k=3, r=.075, mat="ceramic_matte", col=None):
    n = S(L, 17); o = []
    for i in range(k if L < 2 else 1):
        z = i * .020; p = lathe(([(r * .45, z), (r * .82, z + .026), (r, z + .062), (r - .0035, z + .062)] + ([(r * .78, z + .028), (r * .3, z + .010), (0, z + .010)] if i == k - 1 else [(r * .86, z + .036)])) if L == 0 else [(r * .45, z), (r, z + .062), (0, z + .02)], n, mat, sa=60); o.append(p.tint(col) if col else p)
    return o


def jar(L, r=.055, h=.16, mat="ceramic_white", lid="wood_oak", label=False, tint=None):       # label = True or the name of a printed label
    """storage jar with a turned lid"""
    n = S(L, 16, 10, 6); p = lathe([(r * .94, .0), (r, .005), (r, h * .86), (r * .87, h * .97)] if L == 0 else [(r, 0), (r, h * .88), (r * .87, h * .97)] if L == 1 else [(r, 0), (r, h * .88), (r * .86, h * .94), (0, h)], n, mat, sa=45); o = [p.tint(tint) if tint else p]
    if lid: o.append(lathe([(r * .85, h * .965), (r * .93, h * .965), (r * .95, h + .017), (r * .92, h + .020), (r * .20, h + .021), (r * .22, h + .036), (0, h + .045)] if L == 0 else [(r * .85, h * .965), (r * .94, h * .965), (r * .94, h + .02), (r * .2, h + .021), (r * .2, h + .043), (0, h + .043)] if L == 1 else [(r * .9, h), (r * .9, h + .03), (0, h + .03)], n if L < 2 else 6, lid, sa=45))
    if label and L < 2:                                                       # printed label, wraps 100 degrees around the front
        u0, v0, u1, v1 = reg(label if isinstance(label, str) else "label", 3); m = (9, 5)[L]; a = np.radians(np.linspace(140, 40, m)); hh = r * 1.7 * .5; z0 = h * .22; rl = r + .0006 if L == 0 else r * 1.05; P = np.stack([np.stack([rl * np.cos(a), rl * np.sin(a), np.full(m, z)], 1) for z in (z0, z0 + hh)], 1); q = grid(P[::-1] if False else P, PR, U=np.linspace(u1, u0, m), V=[v0, v1], sa=70); nn, _ = tri_normals(q.P, q.T); q = q.flip() if nn[:, 1].mean() < 0 else q; o.append(q)
    return o


def bottle(L, r=.036, h=.30, col="#7a3d12", lab="#efe7d6", pump=True):
    """syrup bottle with label and pump"""
    n = S(L, 14, 8, 6); o = [lathe([(r * .92, 0), (r, .007), (r, h * .56), (r * .90, h * .64), (r * .42, h * .75), (r * .36, h * .82), (r * .36, h * .90)] if L == 0 else [(r, 0), (r, h * .58), (r * .38, h * .76), (r * .36, h * .9), (0, h * .9)], n, G, sa=50).tint(col)]
    if L < 2: o.append(lathe([(r + .0008, h * .14), (r + .0008, h * .47)], n, MT).tint(lab)); o.append(lathe([(r * .44, h * .88), (r * .46, h * .885), (r * .46, h * .945), (r * .2, h * .955), (0, h * .955)], S(L, 8, 5), MT).tint("#1d1d1f"))
    if pump and L == 0: o += [tube([(0, 0, h * .95), (0, 0, h * 1.055)], .0035, MT, 5, caps=False).tint("#1d1d1f"), tube([(0, 0, h * 1.05), (0, .012, h * 1.062), (0, .040, h * 1.045), (0, .046, h * 1.02)], .0042, MT, 5).tint("#1d1d1f")]
    return o


def coffee_bag(L, w=.085, d=.055, h=.21, dark=True, key="b"):
    """side-gusset bag, folded top with tin tie, printed label"""
    g = rng(key); c = "#2c2521" if dark else "#c09a6c"
    if L == 2: return [cbox((0, 0, 0), (w, d, h * .92), MT, 0).tint(c)]
    zs = np.array([0, .10, .35, .62, .80, .90, .93]) * h; wd = np.array([.96, 1, 1.0, 1, 1, 1, 1]) * w / 2; dp = np.array([.96, 1.05, 1.06, .92, .55, .16, .10]) * d / 2; m = 4 if L == 0 else 1; X = []
    for z, a, b in zip(zs, wd, dp):
        ring = [(a, -b), (a * .985, 0), (a, b)] + [(a - 2 * a * k / m, b * (1 + .06 * math.sin(math.pi * k / m))) for k in range(1, m)] + [(-a, b), (-a * .985, 0), (-a, -b)] + [(-a + 2 * a * k / m, -b * (1 + .06 * math.sin(math.pi * k / m))) for k in range(1, m)]; gus = .016 * max(0, (z / h - .45) / .5); ring = [(x - math.copysign(gus, x) if abs(y) < 1e-9 else x, y) for x, y in ring]; X.append([(x, y, z) for x, y in ring])
    X = np.array(X).transpose(1, 0, 2); p = grid(X, MT, cu=True, sa=38).tint(c); o = [p, cbox((0, 0, h * .925), (w, .0085, .022), MT, .001 if L == 0 else 0).tint(c)]
    if L == 0: displace(p, lambda q, N: .0010 * noise3(q, 38, 3, 2)); o.append(cbox((0, .0052, h * .934), (w + .016, .0022, .0045), MT, 0).tint("#d9b56a" if dark else "#2c2521"))
    lw = w * .76; u0, v0, u1, v1 = reg("bag", 6); lh = lw * (PX["bag"][3] - PX["bag"][1]) / (PX["bag"][2] - PX["bag"][0]); z0 = h * .12; k = 5 if L == 0 else 3; X = np.linspace(lw / 2, -lw / 2, k); Zz = np.linspace(z0, z0 + lh, k)       # label follows the bulge of the bag
    y = np.array([[np.interp(z, zs, dp) * (1 + .06 * math.sin(math.pi * (.5 - x / w))) + (.0014 if L == 0 else .003) for z in Zz] for x in X]); q = grid(np.stack([np.repeat(X[:, None], k, 1), y, np.repeat(Zz[None], k, 0)], -1), PR, U=np.linspace(u0, u1, k), V=np.linspace(v0, v1, k), sa=80); nn, _ = tri_normals(q.P, q.T); o.append(q.flip() if nn[:, 1].mean() < 0 else q); return o


# ------------------------------------------------------------------ pastries
# level .5 = second row of a display at LOD0: same look as level 0, a third of its triangles
def berry(L, r=.0066, col="#8a1522", var=0.0, key=0):
    """round fruit that sits half sunk: the upper half of a ball with 12 sides"""
    return lathe([(r, 0), (r * .71, r * .71), (0, r)] if L == 0 else [(r, 0), (0, r)], 12 if L == 0 else 5, G, sa=80).tint(col, var, key)


def _chips(g, k, R, top, col, s=.0054):
    """chocolate chips / sugar pearls as small three-sided points; top(r) = height of the surface"""
    o = []
    for _ in range(k): a, r = g.uniform(0, TAU), R * math.sqrt(g.uniform(.02, 1)); o.append(lathe([(s, -.0014), (0, s * .36)], 4, MT, sa=20).scale(1, .78, 1).tint(col).rz(g.uniform(0, 120)).move(r * math.cos(a), r * math.sin(a), top(r)))
    return o


def _crust(p, a, b, key, f=22, lo=.0):
    """two-tone baked colour from noise and upward facing"""
    n, ar = tri_normals(p.P, p.T); acc = np.zeros_like(p.P); [np.add.at(acc, p.T[:, k], n * ar[:, None]) for k in range(3)]; up = norm(acc)[:, 2]; t = np.clip(.45 + .45 * up + .35 * noise3(p.P, f, sum(map(ord, str(key))) % 97, 2) - lo, 0, 1)[:, None]; p.C = lin(a) * (1 - t) + lin(b) * t; return p


def croissant(L, key="cr", l=.15):
    """rolled dough: a broad band in the middle and four on each side (second row of a display: three) that slip under each other. The edges stand 2 to 3 mm proud, slightly slanted and dark from the egg glaze, what comes out from under them is pale. Open underneath: it lies on a board"""
    mid = L == .5; L = int(L); g = rng(("croissant", key)); sd = int(g.integers(97)); m = 6 if mid else (8, 5, 4)[L]; R = l * .42; cuts = ((.17, .42, .68) if mid else (.15, .37, .57, .76), (.18, .52), ())[L]; e = [*cuts, 1.0]
    half = [(0, .0008, .62)]                                                 # rings from the middle to the tip: position t, proud of the envelope, share of brown
    for c, d in zip(e, e[1:]): half += [(c, .0014, 1.0), (c, -.0014, -.40)] + ([((c + d) / 2, .0006, .52)] if L == 0 and not mid else [])
    t, dr, br = np.array([(-a, b, c) for a, b, c in half[:0:-1]] + half + [(1, 0, .7)]).T if cuts else np.array([(a, 0, .45) for a in np.linspace(-1, 1, 6)]).T
    if cuts: t, dr, br = np.r_[-1, t], np.r_[0, dr], np.r_[.7, br]
    ph = np.radians(np.linspace(218, -38, m + 1)); t = np.clip(t[:, None] - .045 * np.sign(t)[:, None] * np.sin(np.abs(t) * math.pi)[:, None] * np.cos(ph + .5), -1, 1); a = 1.25 * t; r = l * (.206 * (1 - np.abs(t) ** 2.3) ** .75 + .012); r = r + dr[:, None] * np.sqrt(r / (.21 * l))
    T = norm(np.stack([1.25 * np.cos(a), -.85 * np.sin(a)], -1)); z = r * (.5 + np.where(np.sin(ph) > 0, .95, .8) * np.sin(ph)); X = np.stack([R * 1.25 * np.sin(a) - T[..., 1] * r * np.cos(ph), R * .85 * (np.cos(a) - .55) + T[..., 0] * r * np.cos(ph), np.maximum(z, 0)], -1); p = grid(X, G, sa=60); assert len(p.P) == X.shape[0] * X.shape[1]
    if L == 0: displace(p, lambda v, N: .0007 * noise3(v, 95, sd, 2))
    k = np.clip((br[:, None] * (.55 + .5 * np.clip(np.sin(ph), 0, 1))).ravel() + .22 * noise3(p.P, 42, sd, 2), -.4, 1)[:, None]; pale, flank, ridge = lin("#e2ab66"), lin("#be7d3c"), lin("#6e3a16"); p.C = np.where(k < 0, flank * (1 + k / .4) - pale * k / .4, flank * (1 - k) + ridge * k); return [p]


def bun(L, r=.045, h=.05, a="#8f4f1c", b="#d08a3e", key="bn", seeds=0):
    p = lathe([(0, 0), (r * .8, .0), (r * .98, h * .25), (r, h * .42), (r * .86, h * .74), (r * .5, h * .95), (0, h)], S(L, 16, 9, 6), MT, sa=75); o = [_crust(p, a, b, key)]
    if seeds and L == 0:
        g = rng(key)
        for i in range(seeds): t, k = g.uniform(0, TAU), g.uniform(.05, .62); x, y = r * k * math.cos(t), r * k * math.sin(t); z = h * (1 - .58 * k ** 2.4); o.append(lathe([(0, 0), (.0022, .0008), (0, .0018)], 4, MT).tint("#efe2c2").scale(1.6, 1, 1).rz(g.uniform(0, 180)).move(x, y, z - .0006))
    return o


def muffin(L, dark=False, key="mf"):
    mid = L == .5; L = int(L); n = 11 if mid else S(L, 18, 9, 6); q = lathe([(.024, .001), (.0315, .040)], n, MT, sa=30).tint("#3a2a20" if dark else "#e8dcc4")
    if L == 0 and not mid: th = np.arctan2(q.P[:, 1], q.P[:, 0]); k = 1 + .035 * np.cos(th * n / 2); q.P[:, 0] *= k; q.P[:, 1] *= k
    t = lathe([(.0315, .038), (.0390, .045), (.0365, .056), (.022, .0675), (0, .072)] if mid else [(.0315, .038), (.0385, .043), (.0395, .050), (.032, .062), (.016, .070), (0, .072)], n, MT, sa=75); displace(t, lambda v, N: .0022 * noise3(v, 70, 5, 2)) if L == 0 else None; o = [q, _crust(t, "#3b2114" if dark else "#a8642a", "#5f3a24" if dark else "#dca55c", key)]
    if mid: o += _chips(rng(key), 6, .027, lambda r: .0712 - 9.5 * r * r, "#24130b" if not dark else "#efe3cd")
    elif L == 0:
        g = rng(key)
        for i in range(7): a, r = g.uniform(0, TAU), g.uniform(.004, .027); o.append(cbox((r * math.cos(a), r * math.sin(a), .0705 - 9.5 * r * r - .003), (.007, .006, .005), MT, 0, rot=g.uniform(0, 90), faces="xXyYZ").tint("#24130b" if not dark else "#efe3cd"))
    return o


def tart(L, key="ta", fruit=("#a51226", "#c22236", "#2c2350")):
    mid = L == .5; L = int(L); n = 12 if mid else S(L, 20, 10, 6); w = lathe([(.036, 0), (.046, .020), (.0435, .0205), (.040, .015)] if L < 2 else [(.036, 0), (.046, .02), (0, .02)], n, MT, sa=35)
    if L == 0: th = np.arctan2(w.P[:, 1], w.P[:, 0]); k = 1 + .025 * np.cos(th * n / 2) * (np.hypot(w.P[:, 0], w.P[:, 1]) > .03); w.P[:, 0] *= k; w.P[:, 1] *= k
    if L == 2: c = lin("#f3e2ae") * .45 + lin(fruit[0]) * .30 + lin(fruit[-1]) * .25; q = lathe([(.0405, .0202), (0, .0215)], n, MT, sa=35); q.C = np.tile(c, (len(q.P), 1)); return [_crust(w, "#a9682c", "#d9a05a", key), q]      # cream and berries as one mean colour
    o = [_crust(w, "#a9682c", "#d9a05a", key)]
    if L < 2:
        o.append(lathe([(.0415, .0165), (.030, .019), (0, .0195)], n, G).tint("#f3e2ae")); g = rng(key)
        n_ = 8 if mid else 7 if L == 0 else 4
        for i in range(n_): r = .031 * math.sqrt((i + .3) / n_) if L == 0 else .020; a = i * 2.39996; c = fruit[int(g.integers(len(fruit)))]; o.append((berry(0, .0086, c, .15, (key, i)) if L == 0 and not mid else lathe([(.0074, .001), (.0078, .0066), (0, .0128)], 4, G, sa=80).tint(c, .15, (key, i)).move(0, 0, -.0005)).move(r * math.cos(a), r * math.sin(a), .0180))
    return o


def sponge(q, col, scale=2.3):
    """crumb: the looped cloth at 0.4 of its size has loops and gaps of 0.5 to 2 mm; tinted to the colour of the dough"""
    q.mat = "boucle_cream"; q.uvs(scale); q.C = np.tile(np.minimum(lin(col) / np.array([.797, .754, .659]), 1), (len(q.P), 1)); return q


def cake(L, r=.115, h=.085, layers=("#4f2c18", "#f1e4c8"), top="#f6efe0", cut=60, key="ca", deco="#8a1522", stand=True):
    """layer cake with a missing slice on a footed plate: layers of sponge with crumb, cream between them"""
    o = []; z = .0
    if stand: o.append(lathe([(.055, 0), (.058, .004), (.020, .018), (.014, .045), (.018, .064), (.138, .072), (.142, .080), (.136, .079), (0, .079)] if L == 0 else [(.055, 0), (.014, .03), (.014, .06), (.142, .07), (.142, .08), (0, .08)] if L == 1 else [(.05, 0), (.03, .07), (.142, .07), (.142, .08)], S(L, 26, 14, 7), "ceramic_white", sa=45)); z = .079
    n = S(L, 24, 12, 6); a0, a1 = 90 + cut / 2, 90 + 360 - cut / 2; skin = []; b = lathe([(r, 0), (r + .001, h * .5), (r, h - .008), (r - .006, h - .001), (0, h)] if L < 2 else [(r, 0), (r, h), (0, h)], n, MT, a0=a0, a1=a1, sa=50).tint(top); o.append(b.move(0, 0, z)); m = 5 if L < 2 else 1
    for ang in (a0, a1):
        c, s = math.cos(math.radians(ang)), math.sin(math.radians(ang)); nx = np.array([s, -c, 0]) * (1 if ang == a0 else -1); R2 = np.array([(0, 0), (r, 0), (r + .001, h * .5), (r, h - .008), (r - .006, h - .001), (0, h)]); F = np.array([[0, i, i + 1] for i in range(1, 5)]); P = np.stack([c * R2[:, 0], s * R2[:, 0], z + R2[:, 1]], 1)
        if tri_normals(P, F)[0].mean(0) @ nx < 0: F = F[:, ::-1]
        if L < 2: skin.append(Piece(P, F, R2[F], MT).tint(top))                  # icing seen from the side
        for i in range(m): z0, z1 = z + (h - .004) * i / m, z + (h - .004) * (i + 1) / m; q = quad((0, 0, z0), (c * (r - .003), s * (r - .003), z0), (c * (r - .003), s * (r - .003), z1), (0, 0, z1), MT).tint(layers[i % 2]); q = q.flip() if (ang == a0) == (True) else q; o.append(sponge(q, layers[0]) if L < 2 and i % 2 == 0 else q)
    for q in o[-2 * m:]:                                                      # cut faces look into the gap
        nn, _ = tri_normals(q.P, q.T); d = np.array([0, 1, 0]); (q.flip() if nn[0] @ (d - q.P.mean(0) * 0) < 0 else None); q.P += tri_normals(q.P, q.T)[0][0] * (.0004 if q.mat != MT else .0012)
    o += skin
    if L < 2:
        for i in range(8 if L == 0 else 5):
            a = math.radians(a0 + 18 + (360 - cut - 36) * i / (7 if L == 0 else 4)); x, y = (r - .020) * math.cos(a), (r - .020) * math.sin(a); o.append(lathe([(.010, 0), (.0085, .005), (.004, .010), (0, .013)], S(L, 7, 4), MT, sa=70).tint(top).move(x, y, z + h - .001)); o.append(berry(0, .0074, deco, .12, (key, i)).move(x, y, z + h + .0075)) if L == 0 else None
    return o


def slice_(L, layers=("#5a321c", "#f1e4c8"), top="#f6efe0", h=.075, r=.115, ang=38, key="sl"):
    o = []; m = 5 if L < 2 else 2; a = math.radians(ang / 2); pts = [(0, -r / 2), (r * math.sin(-a), r * math.cos(a) - r / 2), (0, r - r / 2 + .001), (r * math.sin(a), r * math.cos(a) - r / 2)]; P = [pts[0], pts[3], pts[2], pts[1]]
    for i in range(m): z0, z1 = h * i / m, h * (i + 1) / m; q = prism(P, [(0, z0), (0, z1)], MT, top=MT if i == m - 1 else None, sa=30); q = merge(flat(q)); q.tint(layers[i % 2] if i < m - 1 else top); o.append(q)
    if L == 0: o.append(lathe([(0, 0), (.0065, .003), (.007, .008), (0, .0125)], 8, G, sa=80).tint("#a51226").move(0, r * .22, h - .001))
    return o


def cookie(L, key="co"):
    mid = L == .5; L = int(L); g = rng(key); p = lathe([(.037, 0), (.040, .005), (.031, .0115), (0, .0122)] if mid else [(.036, 0), (.040, .005), (.037, .010), (.018, .0125), (0, .012)] if L < 2 else [(.04, 0), (.038, .011), (0, .012)], 11 if mid else S(L, 14, 8, 7), MT, sa=70); displace(p, lambda v, N: .0016 * noise3(v, 60, 3, 2)) if L == 0 else None; o = [_crust(p, "#9a5a26", "#cf9450", key)]
    if mid: o += _chips(g, 7, .029, lambda r: .0118, "#27140b", .0050)
    elif L == 0:
        for i in range(8): a, r = g.uniform(0, TAU), .030 * math.sqrt(g.random()); o.append(cbox((r * math.cos(a), r * math.sin(a), .0088), (.007, .006, .0055), MT, 0, rot=g.uniform(0, 90), faces="xXyYZ").tint("#27140b"))
    return o


def baguette(L, key="sw", l=.21):
    """filled baguette lying along x"""
    mid = L == .5; L = int(L); o = []; n, m = (9, 7) if mid else ((13, 9), (7, 6), (4, 4))[L]; prof = lambda x: .030 * (1 - np.abs(x) ** 4) ** .5 + .004; t = np.sin(np.linspace(-math.pi / 2, math.pi / 2, n)) * .4 + np.linspace(-1, 1, n) * .6 if L < 2 else np.array([-1, -.80, .80, 1]); r = prof(t)
    for half, z0, sq, col in ((0, 0, .62, ("#9c5a20", "#c98a44")), (1, .036, .85, ("#a7651f", "#dba455"))): p = tube(np.stack([t * l / 2, np.zeros(n), np.full(n, .0)], 1), r, MT, m, sa=70, up=(0, 0, 1)); p.P[:, 2] = np.where(p.P[:, 2] > 0, p.P[:, 2] * (sq if half else .25), p.P[:, 2] * (.25 if half else sq)); p.P[:, 1] *= 1.15; o.append(_crust(p.move(0, 0, z0 + (.018 if not half else 0)), *col, (key, half), 24))
    if L < 2:
        for z, c, w, a in ((.0245, "#5f8a34", .038, .0055), (.0275, "#f2e6c8", .036, .002), (.0300, "#b9312b", .035, .003)): X = np.array([[(x * l / 2 * .965, s * (min(w, 1.15 * prof(x * .965) + .0015) + a * math.sin(9 * x * 3 + s) * (1 - x ** 6)), z + (.0025 * math.sin(23 * x + 2 * s) if a > .004 else 0)) for s in (-1, 1)] for x in np.sin(np.linspace(-math.pi / 2, math.pi / 2, 11 if mid else 15 if L == 0 else 5))]); q = grid(X.transpose(1, 0, 2)[::-1], MT, sa=70).tint(c); q2 = q.copy().flip(); q2.P[:, 2] -= .0012; o += [q] if mid else [q, q2]
    else: o.append(cbox((0, 0, .022), (l * .86, .074, .011), MT, 0, faces="xXyY").tint("#96603f"))
    return o


def tray(L, w, d, mat="steel_brushed", h=.012):
    """shallow tray with a turned-up rim"""
    if L == 2: return [cbox((0, 0, 0), (w, d, h * .6), mat, 0, faces="xXyYZ")]
    r = fillet([(-w / 2, -d / 2), (w / 2, -d / 2), (w / 2, d / 2), (-w / 2, d / 2)], .012, (3, 1)[L], True); lv = [(.004, 0), (.0, h)]; return flat([prism(r, lv, mat, sa=40), prism(r, [(.0047, .0012), (0, h)], mat, sa=40).flip(), prism(inset(r, .0047), [(0, .0012)], None, top=mat)])


def card(name, w, h, col, deg=14):
    """printed card, 1.2 mm thick, leaning back, readable from +y; lower front edge at the origin"""
    u0, v0, u1, v1 = reg(name, 3); q = quad((w / 2, 0, 0), (-w / 2, 0, 0), (-w / 2, 0, h), (w / 2, 0, h), PR, uv=[(u0, v0), (u1, v0), (u1, v1), (u0, v1)]); return group([q, cbox((0, -.0007, 0), (w, .0012, h), MT, 0, faces="xXyZ").tint(col)], lambda p: p.rx(deg))


def tag(L, name="card", w=.075, h=.046):
    """price card on a small foot"""
    if L == 2: return []
    return group(card(name, w, h, "#e9e5da"), lambda p: p.move(0, 0, .004)) + ([cbox((0, -.004, 0), (w * .5, .016, .006), "metal_black", .001)] if L == 0 else [])


# ------------------------------------------------------------------ machines
def bar_grid(w, d, z, h=.004, pitch=.008, bar=.003, rim=.004, mat="steel_brushed"):
    """cup grid of a drip tray, centre at the origin, top at z: rim, round bars along x (two faces each with round normals) over a dark floor"""
    o = [quad((-w / 2, -d / 2, z - h + .0002), (w / 2, -d / 2, z - h + .0002), (w / 2, d / 2, z - h + .0002), (-w / 2, d / 2, z - h + .0002), "metal_black")]; a, b = np.array([(-w / 2, -d / 2), (w / 2, -d / 2), (w / 2, d / 2), (-w / 2, d / 2)]), None; b = a - np.sign(a) * rim
    for i in range(4):
        j = (i + 1) % 4; o += [quad((*a[i], z - h), (*a[j], z - h), (*a[j], z), (*a[i], z), mat), quad((*a[i], z), (*a[j], z), (*b[j], z), (*b[i], z), mat), quad((*b[j], z - h), (*b[i], z - h), (*b[i], z), (*b[j], z), mat)]
    n = int((d - 2 * rim) / pitch); X = w / 2 - rim; t = bar / 2; P, N, U = [], [], []
    for k in range(n):
        y = (k - (n - 1) / 2) * pitch; q = np.array([(-X, y - t, z - .0004 - t), (X, y - t, z - .0004 - t), (X, y, z - .0004), (-X, y, z - .0004), (X, y + t, z - .0004 - t), (-X, y + t, z - .0004 - t)]); m = np.array([(0, -.85, .53), (0, -.85, .53), (0, 0, 1), (0, 0, 1), (0, .85, .53), (0, .85, .53)])
        for f in ((0, 1, 2), (0, 2, 3), (3, 2, 4), (3, 4, 5)): P.append(q[list(f)]); N.append(m[list(f)]); U.append(q[list(f)][:, :2] + (.013 * k, 0))
    P = np.array(P); o.append(Piece(P.reshape(-1, 3), np.arange(3 * len(P)).reshape(-1, 3), np.array(U), mat, 60, N=np.array(N).reshape(-1, 3))); return o


def espresso(L, w=.72, lean=False):
    """two-group espresso machine, barista side +y; lean = without cups"""
    o = []; d, h = .42, .46; B, St = "bronze_dark", "steel_brushed"; be = (.006, .003, 0)[L]
    if L == 2: return [cbox((0, -.02, .05), (w, d - .08, h - .05), St, 0), cbox((0, 0, 0), (w - .06, d, .05), "plastic_black", 0)]
    o += [cbox((0, -.115, .055), (w - .04, .185, h - .095), St, be), cbox((0, .035, .055), (w - .04, .30, .048), St, be)] + (group(bar_grid(w - .075, .255, .1075), lambda q: q.move(0, .035)) if L == 0 else [cbox((0, .035, .1035), (w - .075, .255, .004), "metal_black", 0)])   # back body, drip tray, grid
    R = fillet([(-.21, .055), (.175, .055), (.185, .11), (-.02, .20), (-.015, .335), (.155, .375), (.155, h - .035), (.12, h), (-.21, h)], [0, .02, .03, .08, .06, .02, .02, .02, .02], (3, 1)[L], True)
    for s in (-1, 1): p = prism(Polygon(R), [(0, 0), (.0, .018)] if L else [(.003, 0), (0, .003), (0, .017), (.003, .020)], B, B, B, sa=40); o += [q.xf(np.array([[0, 0, 1], [1, 0, 0], [0, 1, 0]], float)).move(s * (w / 2 - .01) - .010) for q in flat(p)]
    o += [cbox((0, .055, .335), (w - .04, .20, .085), St, be), cbox((0, -.03, h - .040), (w - .04, .34, .018), St, .002 if L == 0 else 0)]                                   # head, cup rail tray
    if L == 0:
        o.append(cbox((0, .1565, .352), (w - .10, .003, .050), "screen_off", .001)); o += [cbox((x, .1585, .371), (.026, .0012, .010), m, 0, faces="xXYzZ") for x, m in ((-.20, "led_status_white"), (-.15, "led_status_white"), (.15, "led_status_white"), (.20, "led_status_white"), (0, "led_status_blue"))]
        rail = fillet([(-w / 2 + .03, -.185), (w / 2 - .03, -.185), (w / 2 - .03, .125), (-w / 2 + .03, .125)], .03, 4, True); o.append(tube(np.c_[rail, np.full(len(rail), h + .018)], .0045, "chrome", 6, closed=True)); o += [tube([(x, y, h - .022), (x, y, h + .018)], .004, "chrome", 6, caps=False) for x in (-w / 2 + .068, 0, w / 2 - .068) for y in (-.185, .125)]
    for x in (-.155, .155):                                                    # groups with portafilters
        n = (18, 10)[L]; o.append(lathe([(0, .262), (.034, .262), (.036, .266), (.036, .300), (.030, .306), (.030, .336)], n, "chrome", sa=40).move(x, .085)); o.append(lathe([(0, .232), (.012, .232), (.028, .240), (.0335, .246), (.0335, .264), (0, .264)], n, "chrome", sa=40).move(x, .085)); o.append(tube([(x, .115, .253), (x, .150, .250), (x, .162, .248), (x, .245, .236), (x, .252, .235)], [.006, .007, .0125, .0140, .009], "plastic_black", (10, 6)[L]))
        if L == 0: o += [tube([(x + s * .004, .085, .236), (x + s * .014, .085, .226), (x + s * .016, .085, .214)], .005, "chrome", 7) for s in (-1, 1)]
    for s in (-1, 1):
        P = spline([(s * (w / 2 - .055), .13, .34), (s * (w / 2 - .050), .175, .325), (s * (w / 2 - .062), .188, .25), (s * (w / 2 - .075), .180, .145)], (9, 4)[L]); o.append(tube(P, .0052, "chrome", (8, 5)[L])); o.append(lathe([(0, 0), (.017, 0), (.019, .003), (.019, .016), (.015, .020), (0, .020)], (14, 8)[L], "plastic_black", sa=40).rx(-90).move(s * (w / 2 - .055), .157, .395))
    if L == 0: o += [lathe([(.017, 0), (.018, .038), (.022, .055)], 9, "rubber_black").move(x, y, 0) for x in (-w / 2 + .07, w / 2 - .07) for y in (-.16, .13)]
    else: o += [cbox((x, -.01, 0), (.04, .3, .055), "rubber_black", 0) for x in (-w / 2 + .07, w / 2 - .07)]
    g = rng("esp"); k = 0
    for i in range(0 if lean else 6 if L == 0 else 4):                        # cups warming on top, upside down
        for j in range(2):
            x = -.27 + i * (.108 if L == 0 else .18)
            if L == 0 and (i, j) in ((1, 1), (4, 0)): continue
            o += group(cup(L, .036, .050, "ceramic_white", True, ang=g.uniform(0, 360), fine=False, foot=True), lambda q: q.rx(180, (0, 0, .025)).move(x, -.125 + j * .115, h - .022))
    return o


def grinder(L):
    """on-demand grinder with a bean hopper, front +y; level .5 = level 1 with the front details of level 0"""
    full = L < 1; L = 1 if L == .5 else L; o = [cbox((0, 0, .012), (.15, .20, .30), "metal_black", (.012, .006, 0)[L])]; n = S(L, 20, 14, 6)
    if L < 2:
        o += [cbox((0, .115, .012), (.13, .12, .020), "metal_black", .006), cbox((0, 0, 0), (.13, .17, .014), "rubber_black", 0), cbox((0, .1003, .250), (.080, .0015, .038), "screen_off", 0, faces="xXYzZ")]      # tray, feet, display
        o += [cbox((0, .112, .194), (.046, .052, .040), "metal_black", .004), lathe([(0, 0), (.011, 0), (.020, .050)], n, "metal_black", sa=50).move(0, .116, .146)]                                         # outlet below the display
    if full:
        o += [quad((a, .1023, z0), (b, .1023, z0), (b, .1023, z1), (a, .1023, z1), m) for a, b, z0, z1, m in ((.027, .018, .262, .279, "screen_ui_white"), (.014, .005, .262, .279, "screen_ui_white"), (-.003, -.012, .262, .279, "screen_ui_white"), (.030, -.016, .2555, .2575, "screen_ui_gold"))]
        o += [cbox((x, .122, .116), (.007, .048, .007), "steel_brushed", 0, faces="xXYzZ") for x in (-.030, .030)]                                                                                    # fork that holds the portafilter
    o.append(lathe([(.045, .312), (.050, .325), (.082, .385), (.084, .470), (.080, .474), (0, .474)] if L < 2 else [(.05, .31), (.084, .39), (.084, .47), (0, .47)], n, G, sa=40).tint("#2e1a10")); o.append(lathe([(.086, .468), (.087, .470), (.087, .482), (.083, .485), (0, .485)] if L == 0 else [(.087, .468), (.087, .485), (0, .485)], n, "plastic_black", sa=40)); return o


def pos(L):
    """touch till on a stand, screen towards -y (staff), customer display towards +y"""
    o = []; w, h = .36, .245; b = .003 if L == 0 else 0
    if L == 2: return [cbox((0, 0, 0), (.2, .16, .02), "metal_black", 0), cbox((0, 0, .06), (w, .03, h), "metal_black", 0).rx(-20, (0, 0, .15))]
    o += [cbox((0, .012, 0), (.20, .18, .012), "alu_silver", .003 if L == 0 else 0), cbox((0, .050, .010), (.060, .024, .128), "alu_silver", b)]     # the column ends in a hinge behind the leaning screen
    u = [cbox((0, .019, .070), (.076, .024, .054), "plastic_black", b, faces="xXYzZ"), cbox((0, 0, 0), (w, .016, h), "plastic_black", .004 if L == 0 else 0), quad((-w / 2 + .010, -.0085, .012), (w / 2 - .010, -.0085, .012), (w / 2 - .010, -.0085, h - .012), (-w / 2 + .010, -.0085, h - .012), "screen_ui_white")]
    if L == 0:
        c = ["screen_ui_gold", "screen_ui_navy", "screen_ui_mid", "screen_ui_green", "screen_ui_grey", "screen_ui_red"]; y = -.0092
        for i in range(4):
            for j in range(3): x0 = -w / 2 + .018 + i * .051; z0 = .020 + j * .062; o_ = quad((x0, y, z0), (x0 + .046, y, z0), (x0 + .046, y, z0 + .056), (x0, y, z0 + .056), c[(i * 2 + j) % 6]); u.append(o_)
        x0 = -w / 2 + .018 + 4 * .051; x1 = w / 2 - .016; u += [quad((x0, y, z), (x0 + (x1 - x0) * f, y, z), (x0 + (x1 - x0) * f, y, z + .005), (x0, y, z + .005), "screen_ui_ink") for z, f in ((.205, .8), (.192, .6), (.179, .72), (.166, .5), (.153, .66))] + [quad((x0, y, .020), (x1, y, .020), (x1, y, .052), (x0, y, .052), "screen_ui_green")]
    o += group(u, lambda p: p.move(0, 0, .055).rx(-24, (0, 0, .055)))
    v = [cbox((0, 0, 0), (.19, .010, .115), "plastic_black", b), quad((.088, .0056, .008), (-.088, .0056, .008), (-.088, .0056, .107), (.088, .0056, .107), "screen_ui_navy")] + ([quad((.050, .0062, .045), (-.050, .0062, .045), (-.050, .0062, .068), (.050, .0062, .068), "screen_ui_white")] if L == 0 else []); o += group(v, lambda p: p.rx(14).move(0, .105, .030)); o.append(cbox((0, .075, .080), (.040, .030, .018), "plastic_black", 0, faces="xXzZ")); return o


def card_reader(L):
    if L == 2: return []
    o = [cbox((0, 0, 0), (.080, .145, .022), "plastic_black", .006 if L == 0 else 0), quad((-.030, .012, .0225), (.030, .012, .0225), (.030, .058, .0225), (-.030, .058, .0225), "screen_ui_blue")]
    if L == 0: o += [cbox((-.024 + i * .024, -.048 + j * .0145, .0215), (.018, .010, .0025), "plastic_grey", 0, faces="xXyYZ") for i in range(3) for j in range(4)]
    return group(o, lambda p: p.rx(18).rz(180).move(0, 0, .024))


def faucet(L, mat="metal_black"):
    P = spline([(0, 0, 0), (0, 0, .24), (0, .035, .315), (0, .10, .335), (0, .165, .305), (0, .180, .235)], (13, 8, 5)[L]); o = [tube(P, .0125, mat, (9, 6, 4)[L])]
    if L < 2: o += [lathe([(.026, 0), (.026, .005), (.018, .009), (.018, .05), (0, .05)], S(L, 12), mat, sa=40), tube([(.018, 0, .035), (.055, 0, .046)], [.006, .0045], mat, (8, 5)[L])]
    return o


# ------------------------------------------------------------------ shop goods
def vase(L, kind=0, h=.28, tint="#e9e2d4", mat="ceramic_matte"):
    p = [[(.045, 0), (.075, .25), (.085, .50), (.060, .78), (.028, .90), (.034, 1.0)], [(.040, 0), (.060, .10), (.105, .35), (.095, .62), (.045, .82), (.040, .92), (.052, 1.0)], [(.050, 0), (.052, .30), (.048, .60), (.036, .80), (.020, .92), (.022, 1.0)], [(.070, 0), (.095, .18), (.100, .42), (.088, .70), (.075, .88), (.078, 1.0)]][kind]; P = np.array(p) * (h / .28 if h < .28 else 1, h); C = spline(P, (12, 7, 4)[L]); r1, z1 = C[-1]; ri = max(.004, min(r1 - .011, C[C[:, 1] > z1 - .065][:, 0].min() - .005)); q = np.concatenate([[(0, .001), (C[0][0] * .9, 0)], C, [(r1 - .005, z1), (ri, z1 - .05), (0, z1 - .052)]]) if L == 0 else np.concatenate([C, [(0, z1 - .02)]]); v = lathe(q, S(L, 22, 11, 7), mat, sa=60)
    return [v.tint(tint)]


def boxes(L, dims, cols, key="bx"):
    o = []; z = 0; g = rng(key)
    for (w, d, h), c in zip(dims, cols):
        a = g.uniform(-6, 6); x = g.uniform(-.008, .008); o.append(cbox((x, 0, z), (w, d, h), MT, (.0025, 0, 0)[L], rot=a).tint(c))
        if L == 0: o.append(cbox((x, 0, z + h * .62), (w + .003, d + .003, .0012), MT, 0, rot=a, faces="xXyY").tint("#6f6656" if c != "#2a2d30" else "#101113"))
        z += h
    return o


def textiles(L, k=4, w=.30, d=.24, cols=("#c9b79c", "#8d9a8a", "#e6dfd2", "#7c4a34"), key="tx"):
    """folded blankets"""
    o = []; z = 0; g = rng(key)
    for i in range(k):
        h = g.uniform(.030, .040); c = cols[i % len(cols)]
        if L == 2: o.append(cbox((0, 0, z), (w, d, h), MT, 0).tint(c)); z += h; continue
        m = (2, 1)[L]
        for j in range(m):
            hh = h / m; q = hh / 2; dd, ww = d * g.uniform(.97, 1), w * g.uniform(.98, 1); e = [(q * math.cos(t), q * math.sin(t)) for t in np.linspace(-math.pi / 2, math.pi / 2, (5, 3)[L])]; sec = [(dd / 2 - q + a, c_) for a, c_ in e] + [(0, q * 1.10)] * (L == 0) + [(-dd / 2 + q - a, -c_) for a, c_ in e] + [(0, -q * .9)] * (L == 0)
            x = np.linspace(-ww / 2, ww / 2, (5, 2)[L]); p = sweep(np.c_[x, np.full(len(x), g.uniform(-.003, .003)), z + j * hh + q + (.0022 if L == 0 else 0) * np.sin(x * 17 + i * 2 + j)], np.array(sec) * (-1, 1), MT, sa=70)
            v = .90 + .10 * noise3(p.P * (1, 1, 2.0), 30, i); p.C = lin(c) * v[:, None]; o.append(p)
        z += h
    return o


def candle(L, r=.038, h=.09, tint="#3d4a3c"):
    n = S(L, 20); o = [lathe([(0, .001), (r - .002, .001), (r, .003), (r, h), (r - .0025, h), (r - .003, h - .014), (0, h - .014)] if L == 0 else [(r, 0), (r, h), (0, h - .01)], n, G, sa=40).tint(tint)]
    if L < 2: o.append(lathe([(r + .0004, h * .22), (r + .0004, h * .72)], n, MT, a0=50, a1=130).tint("#efe7d6"))
    return o


def books_row(L, n=9, key="br", w=None, hr=(.21, .29)):
    """standing books, spines towards +y; returns (pieces, width)"""
    g = rng(key); o = []; x = 0; pal = ["#7d3b2c", "#2d4257", "#c9b38c", "#3d4a3c", "#e4ddd0", "#a56a3c", "#1f2226", "#8a8f94", "#d1c4ad", "#54402f", "#6d7f8c", "#b8472f"]
    for i in range(n):
        t, h, d = g.uniform(.016, .042), g.uniform(*hr), g.uniform(.15, .20); q = int(g.integers(12)); xc = x + t / 2; y = -d / 2 + g.uniform(-.012, 0)
        if L == 0:
            o += [cbox((xc, y - .001, .0025), (t - .005, d - .008, h - .005), "paper", 0, faces="xXyZ"), cbox((xc - t / 2 + .0011, y, 0), (.0022, d, h), MT, 0).tint(pal[q]), cbox((xc + t / 2 - .0011, y, 0), (.0022, d, h), MT, 0).tint(pal[q])]; u0, v0, u1, v1 = reg("spines"); dv = (v1 - v0) / 12; b = v1 - (q + 1) * dv; y1 = y + d / 2; m = 3; X = [(xc + t / 2 * math.cos(a), y1 - .002 + .0035 * math.sin(a)) for a in np.linspace(0, math.pi, m + 1)]; P = np.stack([np.c_[X, np.zeros(m + 1)], np.c_[X, np.full(m + 1, h)]], 1); f = grid(P, PR, sa=80); s = f.UV; T = f.P[f.T]; s[..., 0] = u0 + (u1 - u0) * (.03 + .94 * (1 - T[..., 2] / h)); s[..., 1] = b + dv * (.06 + .88 * ((xc + t / 2 - T[..., 0]) / t)); nn, _ = tri_normals(f.P, f.T); f = f.flip() if nn[:, 1].mean() < 0 else f; o.append(f)
        else: o.append(cbox((xc, y, 0), (t, d, h), MT, 0, faces="xXYZ").tint(pal[q]))
        x += t + .0012
    return group(o, lambda p: p.move(-x / 2)), x


def cover_book(L, name, w=.24, d=None, h=.022, cover="#e8e1d3"):
    """lying coffee-table book with a printed cover, readable from +y"""
    x0, y0, x1, y1 = PX[name]; d = d or w * (y1 - y0) / (x1 - x0); u0, v0, u1, v1 = reg(name, 3); o = [cbox((0, 0, 0), (w, d, h), MT, 0, faces="xXyYz").tint(cover)] if L else [cbox((-.002, 0, .0025), (w - .008, d - .008, h - .005), "paper", 0, faces="xXyY"), cbox((0, 0, 0), (w, d, .0025), MT, 0).tint(cover), cbox((0, 0, h - .0025), (w, d, .0024), MT, 0).tint(cover), cbox((w / 2 - .0012, 0, 0), (.0024, d, h), MT, 0).tint(cover)]
    o.append(quad((w / 2, d / 2, h), (-w / 2, d / 2, h), (-w / 2, -d / 2, h), (w / 2, -d / 2, h), PR, uv=[(u0, v0), (u1, v0), (u1, v1), (u0, v1)])); return o


def dome(L, r=.15, h=.17, base="wood_oak"):
    """glass cloche on a round board; goods go to z = 0.02"""
    n = S(L, 24, 12, 8); o = [lathe([(r + .012, 0), (r + .018, .003), (r + .018, .017), (r + .015, .020), (0, .020)] if L == 0 else [(r + .018, 0), (r + .018, .02), (0, .02)], n, base, sa=40)]
    if L < 2: q = lathe(spline([(r, .0205), (r, h * .55), (r * .86, h * .86), (r * .45, h * 1.05), (.012, h * 1.10)], (9, 5)[L]), n, "glass_partition", sa=70); q.pane = (TAU * r, h * 1.4, .4, 4); o += [q, lathe([(.006, h * 1.09), (.008, h * 1.13), (.017, h * 1.18), (.016, h * 1.25), (0, h * 1.28)], S(L, 14, 8), "lobby_glass_edge", sa=60)]
    return o


def pitcher(L, r=.042, h=.105):
    """steel milk jug"""
    n = S(L, 18, 9, 6); o = [lathe([(0, .0), (r * .96, 0), (r, .004), (r * 1.02, h * .35), (r * .80, h * .80), (r * .84, h), (r * .80, h), (r * .76, h * .8), (r * .9, h * .4), (0, h * .38)] if L == 0 else [(r, 0), (r * .82, h * .8), (r * .84, h), (0, h * .7)], n, "steel_brushed", sa=60)]
    if L < 2: o.append(tube(spline([(r * .80, 0, h * .90), (r * 1.65, 0, h * .92), (r * 1.55, 0, h * .30), (r * .98, 0, h * .30)], (9, 5)[L]), .004, "steel_brushed", (6, 4)[L]))
    return o


def kettle(L):
    """gooseneck kettle"""
    n = S(L, 20, 10, 6); o = [lathe([(.074, 0), (.078, .005), (.070, .06), (.052, .115), (.044, .124), (.010, .130), (.014, .148), (0, .152)] if L < 2 else [(.078, 0), (.05, .12), (0, .13)], n, "metal_black", sa=45)]
    if L < 2: o += [tube(spline([(.066, 0, .035), (.105, 0, .045), (.112, 0, .100), (.128, 0, .142), (.150, 0, .146)], (11, 6)[L]), [.0075] + [.0052] * ((11, 6)[L] - 1), "metal_black", (8, 5)[L]), tube(spline([(-.050, 0, .112), (-.095, 0, .118), (-.112, 0, .085), (-.108, 0, .030)], (9, 5)[L]), .0085, "wood_walnut", (8, 5)[L])]
    return o


def brewer(L):
    """filter coffee machine with a thermal jug, front +y"""
    b = (.006, .003, 0)[L]; o = [cbox((0, -.03, 0), (.20, .30, .035), "metal_black", b), cbox((0, -.13, .035), (.19, .10, .36), "steel_brushed", b), cbox((0, -.03, .33), (.20, .30, .105), "metal_black", b)]; n = S(L, 18, 9, 6)
    o.append(lathe([(0, .036), (.070, .036), (.073, .042), (.073, .20), (.052, .245), (.050, .262), (.030, .270), (0, .272)] if L < 2 else [(.073, .036), (.073, .2), (.05, .26), (0, .27)], n, "steel_brushed", sa=45).move(0, .025))
    if L < 2: o += [tube(spline([(0, .070, .235), (0, .128, .235), (0, .135, .150), (0, .098, .100)], (9, 5)[L]), .0075, "plastic_black", (8, 5)[L]), lathe([(.062, .300), (.062, .332), (0, .332)], n, "plastic_black").move(0, .025), lathe([(0, .30), (.062, .30)], n, "plastic_black").flip().move(0, .025), cbox((0, .1205, .365), (.09, .0015, .035), "screen_off", 0, faces="xXYzZ")]
    if L == 0: o.append(cbox((-.02, .1218, .377), (.03, .0008, .010), "led_status_green", 0, faces="Y"))
    return o


def pot_plant(L, r=.065, h=.11, vines=9, key="pp", tint="#d9d0c0"):
    """small pot with trailing shoots"""
    from furniture_lobby_plants import card, cell, F, SIZE
    g = rng(key); o = [lathe([(r * .74, 0), (r * .78, .004), (r, h - .004), (r, h), (r - .006, h), (r - .008, h - .012), (0, h - .012)] if L == 0 else [(r * .76, 0), (r, h), (0, h - .01)], S(L, 22), "ceramic_matte", sa=45).tint(tint)]; C = np.array([0, 0, h - .05])
    for i in range((11, 6, 3)[L]): a = i * 2.39996; d = norm(np.array([math.cos(a), math.sin(a), g.uniform(.2, 1.1)])); k = (.42, .6, .95)[L]; w, hh = SIZE["cover0"][0] * k, SIZE["cover0"][1] * k; o.append(card(np.array([0, 0, h + .012]) + d * r * .25, d, np.cross(d, g.normal(0, 1, 3)), w * .75, hh, f"cover{i % 2}", 1, .15, C, .85, .7))
    for i in range((vines, vines // 2, 0)[L]):
        a = i * TAU / vines + g.normal(0, .3); e = np.array([math.cos(a), math.sin(a), 0]); 
        if e[1] < -.5: continue
        l = g.uniform(.16, .36); s = np.array([-e[1], e[0], 0]); w = .062; Q = np.array([e * r * .3 + (0, 0, h + .02), e * r * 1.02 + (0, 0, h + .028), e * (r + .030) + (0, 0, h - .02), e * (r + .034) + (0, 0, h - l * .5), e * (r + .030) + (0, 0, h - l)]); Q = Q if L == 0 else Q[[0, 1, 2, 4]]; c = cell(f"vine{i % 2}"); ss = seglen(Q); X = np.stack([Q - s * w / 2, Q + s * w / 2]); p = grid(X, F, U=[c[0], c[2]], V=c[3] - (c[3] - c[1]) * ss / ss[-1], sa=80); nn, _ = tri_normals(p.P, p.T); p = p.flip() if (nn @ (e + (0, 0, .4))).mean() < 0 else p; p.N = norm(np.tile(e * .8 + np.array([0, 0, .5]), (len(p.P), 1))); p.ao = np.full(len(p.P), .9); o.append(p)
    return o


def at(pieces, x=0, y=0, z=0, rot=0.0, s=None):
    """place a prop"""
    return group(flat(pieces), lambda p: (p.scale(s) if s else p).rz(rot).move(x, y, z))
