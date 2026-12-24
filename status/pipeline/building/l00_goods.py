"""Small things on shelves and counters: bottles, jars, cups, bread, boxes, books; shelves and racks. Local frame of a wall face (room at y < 0)."""
from l00_ctx import *

WOODS = ("wood_oak", "wood_walnut")
TINT = ((.93, .90, .84), (.72, .55, .38), (.36, .42, .33), (.86, .80, .70), (.62, .30, .20), (.25, .29, .33), (.95, .93, .90), (.80, .66, .44))
tint = lambda r, k=None: (*(TINT[r.randrange(len(TINT)) if k is None else k]), 1)


def bottle(l, x, y, z, r, h=None, mat=None, seg=8, label=True):
    h = h or r.uniform(.26, .33); R = r.uniform(.034, .042); mat = mat or r.choice(("bld_glass_amber", "bld_glass_green", "bld_glass_amber", "bld_glass_clear")); n = R * .36
    lathe(l, mat, (x, y, z), [(R * .9, 0), (R, .008), (R, h * .60), (n, h * .76), (n, h * .93), (n * 1.25, h * .935), (n * 1.25, h), (0, h)], seg)
    if label: q = R + .0008; lathe(l, "bld_label", (x, y, z), [(q, h * .16), (q, h * .46)], seg, tint(r, r.choice((0, 3, 6, 7, 5))))
    return 2 * R + r.uniform(.006, .02)


def jar(l, x, y, z, r, seg=10):
    R, h = r.uniform(.045, .06), r.uniform(.12, .20); c = r.choice(((.55, .33, .16, 1), (.30, .17, .08, 1), (.82, .70, .48, 1), (.45, .44, .22, 1)))
    lathe(l, "bld_bread", (x, y, z), [(R, 0), (R, h * .72), (R * .92, h * .80)], seg, c); lathe(l, "bld_glass_clear", (x, y, z), [(R * .92, h * .80), (R * .84, h * .88)], seg); lathe(l, "wood_oak", (x, y, z), [(R * .88, h * .88), (R * .88, h), (0, h)], seg)
    return 2 * R + .012


def cups(l, x, y, z, r, seg=10):
    n = r.randint(1, 4); R = .042; c = r.choice(((.96, .95, .92, 1), (.96, .95, .92, 1), (.30, .34, .33, 1)))
    for i in range(n): b = z + i * .034; lathe(l, "ceramic_white" if "ceramic_white" in MAT else "bld_label", (x, y, b), [(R * .60, 0), (R * .92, .03), (R, .07)] + ([(R * .94, .07), (R * .7, .02), (0, .02)] if i == n - 1 else []), seg, c)
    return 2 * R + .02


def box(l, x, y, z, r):
    w, d, h = r.uniform(.07, .15), r.uniform(.07, .14), r.uniform(.10, .24); block(l, "bld_label", x - w / 2, x + w / 2, y - d / 2, y + d / 2, z, z + h, .002, skip="d", color=tint(r)); return w + .01


def books(l, x, y, z, r):
    n = r.randint(3, 6); q = x - n * .016
    for i in range(n): w, h, d = r.uniform(.018, .036), r.uniform(.19, .27), .16; block(l, "bld_label", q, q + w - .001, y - d / 2, y + d / 2, z, z + h, .0015, skip="d", color=tint(r)); q += w
    return n * .032 + .03


def bowl(l, x, y, z, r, seg=12):
    R = r.uniform(.08, .12); lathe(l, "wood_walnut" if r.random() < .5 else "bld_wicker", (x, y, z), [(R * .5, 0), (R * .85, .035), (R, .085), (R * .94, .085), (R * .8, .04), (0, .02)], seg); return 2 * R + .02


def loaf(l, x, y, z, r, a=.13, b=.065, h=.075, rot=0.0, mat="bld_bread"):
    """one loaf: flattened ellipsoid, scored crust by colour"""
    c = np.array(r.choice(((.62, .36, .15), (.70, .45, .22), (.52, .28, .11), (.78, .56, .32)))); P, N, C, I = [], [], [], []; m, n = 10, 4; k, s = math.cos(rot), math.sin(rot)
    for i in range(n + 1):
        t = math.pi / 2 * i / n
        for j in range(m + 1):
            p = 2 * math.pi * j / m; q = (a * math.cos(t) ** .8 * math.cos(p), b * math.cos(t) ** .8 * math.sin(p), h * math.sin(t)); v = nrm(np.array((q[0] / a ** 2, q[1] / b ** 2, q[2] / h ** 2 + .3 / h))); P.append((x + q[0] * k - q[1] * s, y + q[0] * s + q[1] * k, z + q[2])); N.append((v[0] * k - v[1] * s, v[0] * s + v[1] * k, v[2])); f = 1.0 + .35 * (math.sin(q[0] * 55) > .75) * (t > .6) - .25 * (i == 0); C.append((*np.clip(c * f, 0, 1), 1))
    for i in range(n):
        for j in range(m): q = i * (m + 1) + j; I += [(q, q + 1, q + m + 2), (q, q + m + 2, q + m + 1)] if i < n - 1 else [(q, q + 1, q + m + 1)]
    l.tris(mat, P, [(p[0], p[1]) for p in P], I, N, np.array(C))


KIND = dict(bottle=bottle, jar=jar, cups=cups, box=box, books=books, bowl=bowl)


def goods(l, x0, x1, z, d, r, what=("cups", "jar", "box", "bowl"), dens=.8, y1=0.0):
    """fills a shelf of depth d (back at y1) from left to right with gaps"""
    x = x0 + .05
    while x < x1 - .07:
        if r.random() > dens: x += r.uniform(.10, .30); continue
        k = r.choice(what); w = dict(bottle=.05, jar=.07, cups=.06, box=.09, books=.10, bowl=.13)[k]
        if x + 2 * w > x1: break
        x += w; KIND[k](l, x, y1 - d * r.uniform(.42, .58), z, r); x += w + r.uniform(0, .03)


def shelf(l, x0, x1, z, d=.24, t=.03, mat="wood_oak", bracket="metal_black", y=0.0, led=None, C=None):
    """board on steel brackets, optional light strip under the front edge"""
    block(l, mat, x0, x1, y - d, y, z - t, z, .003, "x", (z, x0), skip="b"); n = max(2, round((x1 - x0) / .9) + 1)
    if bracket:
        for i in range(n): x = x0 + .08 + (x1 - x0 - .16) * i / (n - 1); block(l, bracket, x - .012, x + .012, y - d * .9, y, z - t - .008, z - t, .001, "y", skip="bu"); block(l, bracket, x - .012, x + .012, y - .008, y, z - t - .16, z - t - .008, .001, skip="b")
    if led: a = Loc(C.led, l.w(0, 0), l.rot, l.o[2]); q = z - t - .004; a.quad(led, (x0 + .03, y - .05, q), (x0 + .03, y - .035, q), (x1 - .03, y - .035, q), (x1 - .03, y - .05, q))


def rack(C, l, x0, x1, z0, z1, rows, d=.32, mat="wood_oak", back=None, what=("bottle",), dens=.9, seed=1, frame_="wood_oak", bays=None, led=None, y=0.0):
    """shelf unit: sides, uprights, boards, goods; back = material of the rear panel (may be a light panel)"""
    r = random.Random(seed); n = bays or max(1, round((x1 - x0) / 1.0)); w = .03
    if back: rect(l, back, x0 + .01, x1 - .01, z0 + .01, z1 - .01, y - .012)
    for i in range(n + 1): x = x0 + (x1 - x0 - w) * i / n; block(l, frame_, x, x + w, y - d, y, z0, z1, .003, "z", (x, seed), skip="b")
    H = [z0 + (z1 - z0 - w) * k / rows for k in range(rows + 1)]
    for k, z in enumerate(H):
        for i in range(n):
            a, b = x0 + (x1 - x0 - w) * i / n + w, x0 + (x1 - x0 - w) * (i + 1) / n; block(l, mat, a, b, y - d + .006, y - .012 if back else y, z, z + w * .8, .002, "x", (z, i * .7), skip="blr")
            if k < rows and what: goods(l, a, b, z + w * .8, d - .05, r, what, dens, y - .03)


def picture(C, W, x, z, w, h, r, y=0.0, mat="metal_black", t=.022):
    """framed print: passe-partout and a few colour fields"""
    l = W.lo if z + h < CUT + .4 else W.hi; block(l, mat, x - w / 2, x + w / 2, y - t, y - .001, z, z + h, .002, skip="b"); f = y - t - .0008; b = .022; rect(l, "bld_label", x - w / 2 + b, x + w / 2 - b, z + b, z + h - b, f, color=(.93, .92, .89, 1)); m = b + min(w, h) * .13
    X0, X1, Z0, Z1 = x - w / 2 + m, x + w / 2 - m, z + m, z + h - m; q = f - .0006
    for i in range(r.randint(2, 4)):
        a, c = sorted((r.uniform(X0, X1), r.uniform(X0, X1))); e, g = sorted((r.uniform(Z0, Z1), r.uniform(Z0, Z1)))
        if c - a > .04 and g - e > .04: rect(l, "bld_label", a, c, e, g, q - i * .0004, color=tint(r))
