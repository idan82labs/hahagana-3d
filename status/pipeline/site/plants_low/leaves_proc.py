"""Procedural leaves with real venation. Works in leaf space: v 0..1 from base to tip along the midrib, s = |lateral| / half width.
Secondary veins are level sets of v0 = v - g(s); distances are metric (field / |gradient|), so vein width is constant whatever the outline does."""
import math
import cv2
import numpy as np
from scipy.interpolate import PchipInterpolator
from scipy.ndimage import map_coordinates
from scipy.spatial import cKDTree
from common import *

PROC = {}
def leaf(*names):
    def deco(f):
        for i, n in enumerate(names): PROC[n] = (lambda rng, i=i: f(rng, i))
        return f
    return deco


def field(rng, n=64):
    """smooth random field sampled at arbitrary coordinates (period n cells)"""
    g = rng.normal(size=(n, n)).astype(np.float32)
    return lambda x, y: map_coordinates(g, [np.asarray(y, np.float32) % n, np.asarray(x, np.float32) % n], order=3, mode="grid-wrap", prefilter=True)


def fbm(rng, x, y, f0=1.0, octaves=4, gain=.5):
    o, a, t = 0, 1, 0
    for k in range(octaves): o = o + a * field(rng)(x * f0 * 2 ** k + 7.3 * k, y * f0 * 2 ** k + 3.1 * k); t += a * a; a *= gain
    return o / math.sqrt(t)


def metric(f, px):
    gy, gx = np.gradient(f); return 1 / np.maximum(np.hypot(gx, gy) * px, 1e-6)       # length units per unit of f


def line(d, w): return np.exp(-(d / np.maximum(w, 1e-9)) ** 2)


def grid(w, h, px):
    """pixel grid in leaf lengths, base at (0,0), y up; px = pixels per leaf length"""
    W, H = int(round(w * px)), int(round(h * px)); x, y = np.meshgrid((np.arange(W) + .5) / px - w / 2, h - (np.arange(H) + .5) / px); return x.astype(np.float32), y.astype(np.float32)


def normal_from(h, px, strength=1.0):
    gy, gx = np.gradient(h * px); n = np.stack([-gx * strength, gy * strength, np.ones_like(h)], -1); return n / np.linalg.norm(n, axis=-1, keepdims=True)


def voronoi(rng, x, y, cell):
    """distance to the border between the two nearest random points (areoles)"""
    x0, x1, y0, y1 = x.min() - cell, x.max() + cell, y.min() - cell, y.max() + cell; gx, gy = np.meshgrid(np.arange(x0, x1, cell), np.arange(y0, y1, cell))
    p = np.stack([gx.ravel(), gy.ravel()], 1) + rng.uniform(-.45, .45, (gx.size, 2)) * cell; d, _ = cKDTree(p).query(np.stack([x.ravel(), y.ravel()], 1), k=2, workers=2)
    return ((d[:, 1] - d[:, 0]) / 2).reshape(x.shape).astype(np.float32)


def pinnate(rng, x, y, half, px, *, veins, a, p=1.15, edge=.05, bend=0.0, jit=.12, ladder=9, areole=.016, wmid=.010, wsec=.0042, wter=.0016, sink=1.0, asym=.35, last=.93):
    """returns dict(s, v0, inside distance d, midrib, secondary, tertiary, areole strengths, height)"""
    xm = bend * np.sin(np.clip(y, 0, 1) * math.pi); u = x - xm; side = np.sign(u) + (u == 0); v = np.clip(y, 0, 1); hw = np.maximum(half(v, side), 1e-4); s = np.abs(u) / hw
    v0 = v - a * np.minimum(s, 1.2) ** p - edge * np.minimum(s, 1.2) ** 7; ds = metric(v0, px); sec = np.zeros_like(x); frac = np.zeros_like(x); idx = np.zeros(x.shape, np.int32)
    for sd in (-1, 1):
        t = np.linspace(-.12, last, veins); t = t + rng.uniform(-1, 1, veins) * jit * (t[1] - t[0]) + (sd > 0) * asym * (t[1] - t[0]); m = side == sd; q = v0[m]; i = np.clip(np.searchsorted(t, q) - 1, 0, veins - 2)
        f = (q - t[i]) / (t[i + 1] - t[i]); d = np.minimum(np.abs(q - t[i]), np.abs(q - t[i + 1])) * ds[m]; sec[m] = line(d, wsec * (1.15 - .75 * np.clip(s[m], 0, 1))); frac[m] = f; idx[m] = i + (sd > 0) * veins
    mid = line(np.abs(u), wmid * (1.05 - .8 * v)); wob = field(rng); T = s * ladder * (1 + .10 * wob(x * 3 + 5, y * 3)) + .9 * (frac - .5) + .16 * wob(x * 13, y * 13) + (idx * 7919 % 97) / 97.0; dt = np.abs(T - np.round(T)) * metric(T + (idx % 2) * 0, px)
    ter = line(np.minimum(dt, .02), wter) * smoothstep(0, .1, s); ar = line(voronoi(rng, x, y, areole), wter * .55)
    puff = np.maximum(np.sin(np.clip(frac, 0, 1) * math.pi), 0) ** .7                                    # lamina bulges between the sunken veins
    h = .010 * puff * smoothstep(0, .15, s) * (1 - .5 * smoothstep(.75, 1, s)) - .0035 * sec - .006 * mid - .0011 * ter - .0004 * ar
    return dict(s=s, v=v, v0=v0, u=u, side=side, hw=hw, sec=sec, mid=mid, ter=ter, ar=ar, frac=frac, idx=idx, h=h * sink)


def spline(pts):
    t, w = zip(*pts); f = PchipInterpolator(t, w); return lambda v: f(np.clip(v, 0, 1)).astype(np.float32)


@leaf("lyrata0", "lyrata1")
def lyrata(rng, i):
    """fiddle-leaf fig: violin outline, 5-7 pairs of strong pale veins, quilted leathery surface"""
    px = 900; x, y = grid(.80, 1.06, px); yy = (y - .045) / 1.0
    L = spline([(0, .005), (.015, .10), (.05, .165), (.12, .195), (.22, .19), (.36, .205), (.50, .27), (.64, .335), (.76, .345), (.87, .295), (.95, .18), (.985, .09), (1, .002)])
    wn = field(rng); half = lambda v, sd: L(v) * (1 + .035 * wn(v * 5 + 9 * (sd > 0) + 3 * i, 0 * v)) + .006 * wn(v * 17 + 5 * sd, 0 * v + 4) * smoothstep(0, .1, v) * smoothstep(1, .93, v)
    P = pinnate(rng, x, yy, half, px, veins=8, last=.735, a=.20, p=1.1, edge=.055, bend=.018 * (1 - 2 * i), ladder=8, areole=.017, wmid=.0125, wsec=.0062, wter=.0021, sink=1.15)
    a = smoothstep(-.002, .002, (1 - P["s"]) * P["hw"]) * (yy > 0) * (yy < 1); pet = smoothstep(.0125, .0095, np.abs(x)) * (yy <= .03) * (y > .004); a = np.maximum(a, pet)
    n1, n2 = fbm(rng, x, y, 5, 4), fbm(rng, x * 1.4, y, 22, 3); base = hexrgb("#3c5c25") * (1 + .10 * n1[..., None] + .05 * n2[..., None]); base = lerp(base, hexrgb("#54763a"), (.35 * smoothstep(.2, 1.6, n1))[..., None])
    top = 1 - smoothstep(.80, .92, yy); tr = 1 - smoothstep(.62, .80, P["v0"]); P["sec"] = P["sec"] * (.25 + .75 * top) * (1 - .45 * smoothstep(.55, 1, P["s"])); P["ter"] = P["ter"] * (.15 + .85 * tr)      # the arches near the tip dissolve into the net
    edge = smoothstep(.93, .99, P["s"])[..., None]; vs = np.clip(.95 * P["mid"] + .72 * P["sec"] + .20 * P["ter"] + .12 * P["ar"], 0, 1)[..., None]
    halo = np.clip(line(np.abs(P["u"]), .03) * .5 + cv2.GaussianBlur(P["sec"], (0, 0), 7) * 1.1, 0, .6)[..., None]
    c = lerp(base, hexrgb("#62803f"), halo * .55); c = lerp(c, hexrgb("#94a666"), vs); c = lerp(c, hexrgb("#7f9150"), edge * .5)
    spot = smoothstep(2.3, 2.8, fbm(rng, x, y, 34, 2))[..., None]; c = lerp(c, hexrgb("#5d5130"), spot * .5); c = np.where(((yy <= .03) & (np.abs(x) < .0135))[..., None], hexrgb("#8e9a5c"), c)
    r = .42 + .05 * n2 + .10 * P["mid"] + .06 * P["sec"]; t = .55 - .35 * np.clip(P["mid"] + .6 * P["sec"], 0, 1) + .08 * P["ar"]
    return np.clip(c, 0, 1), a, normal_from(cv2.GaussianBlur(P["h"], (0, 0), 1.0), px, 1.3), r, t


def bez(p0, p1, p2, n=40):
    t = np.linspace(0, 1, n)[:, None]; return (1 - t) ** 2 * p0 + 2 * t * (1 - t) * p1 + t * t * p2


def nearest(polys, widths, x, y, px):
    """distance to a set of polylines + local width; polys = list of (n,2), widths = list of (n,)"""
    P = np.concatenate([np.stack([np.interp(np.linspace(0, len(p) - 1, 6 * len(p)), np.arange(len(p)), p[:, k]) for k in (0, 1)], 1) for p in polys]); Wd = np.concatenate([np.interp(np.linspace(0, len(w) - 1, 6 * len(w)), np.arange(len(w)), w) for w in widths])
    d, i = cKDTree(P).query(np.stack([x.ravel(), y.ravel()], 1), workers=2); return d.reshape(x.shape).astype(np.float32), Wd[i].reshape(x.shape).astype(np.float32)


@leaf("monstera0", "monstera1", "monstera2")
def monstera(rng, i):
    """Monstera deliciosa: cordate blade, slits between the lateral veins that open to the margin, small holes along the midrib. 2 = younger leaf, few slits"""
    px = 820; x, y = grid(1.06, 1.12, px); H, W = x.shape; young = i == 2; J = np.array([0.0, .30]); to = lambda p: np.stack([(p[:, 0] + W / px / 2) * px, (H / px - p[:, 1]) * px], 1)
    # outline as polar radius around a point above the petiole junction, right side then mirrored with small asymmetry
    R = spline([(0, .735), (.045, .675), (.12, .60), (.25, .535), (.40, .50), (.55, .475), (.68, .445), (.79, .41), (.88, .365), (.94, .30), (.975, .22), (1, .10)]); c0 = np.array([0, .37]); wn = field(rng)
    def margin(th, sd): return c0 + np.stack([np.sin(th) * sd, np.cos(th)], -1) * (R(np.asarray(th) / math.pi) * (1 + np.sin(th) * (.022 * wn(np.asarray(th) * 2.2 + 11 * (sd > 0) + i * 5, 0 * np.asarray(th)) + .025 * sd * (1 - 2 * (i % 2)))))[..., None]
    th = np.linspace(0, math.pi, 240); poly = np.concatenate([margin(th, 1), margin(th[::-1], -1)]); alpha = np.zeros((H, W), np.uint8); S = 4; big = np.zeros((H * S, W * S), np.uint8); cv2.fillPoly(big, [np.round(to(poly) * S).astype(np.int32)], 255)
    veins, widths, holes = [], [], []
    for sd in (1, -1):
        n = 8; y0 = np.concatenate([[.30, .30, .302, .315], np.linspace(.36, .92, n)]) + (sd > 0) * .012; te = np.concatenate([[2.86, 2.50, 2.14, 1.80], np.linspace(1.50, .20, n)]); te = te + rng.uniform(-.035, .035, len(te)); vs = []
        for k, (yb, t) in enumerate(zip(y0, te)):
            e = margin(np.array([t]), sd)[0]; b = np.array([0, yb]); mid = (b + e) / 2; out = np.array([sd * .10 * (1 if k > 3 else .75), -.055 if k > 3 else -.01 - .03 * (k < 2)]); p = bez(b, mid + out * (1 - .5 * k / len(te)), e); vs.append(p); veins.append(p); widths.append(np.linspace(.0066, .0016, len(p)) * (1 if k > 1 else .8))
        for k in range(len(vs) - 1):
            a, b = vs[k], vs[k + 1]; m = (a + b) / 2; dirn = np.gradient(m, axis=0); nrm = np.stack([-dirn[:, 1], dirn[:, 0]], 1); nrm /= np.linalg.norm(nrm, axis=1, keepdims=True); gap = np.linalg.norm(a - b, axis=1); L = np.linspace(0, 1, len(m))
            if (young and rng.random() < .62) or k == len(vs) - 2 and rng.random() < .5: pass
            else:
                t0 = rng.uniform(.40, .56) + (.16 if young else 0) + (.10 if k == 0 else 0); wm = rng.uniform(.13, .20) * (0.7 if young else 1); prof = wm * gap * np.sqrt(np.clip((L - t0) / .16, 0, 1)) * (1 + .30 * smoothstep(.70, 1, L)); q = L >= t0; ext = np.concatenate([m[q], [m[-1] + (m[-1] - m[-4]) * 1.5]]); pr = np.concatenate([prof[q], [prof[-1] * 1.5]]); nn = np.concatenate([nrm[q], nrm[-1:]])
                cv2.fillPoly(big, [np.round(to(np.concatenate([ext + nn * pr[:, None], (ext - nn * pr[:, None])[::-1]])) * S).astype(np.int32)], 0)
            if not young and k > 2 and rng.random() < .8:
                t = rng.uniform(.17, .25); j = int(t * len(m)); q = to(m[j:j + 1])[0] * S; an = math.degrees(math.atan2(-dirn[j, 1], dirn[j, 0])); r = gap[j] * rng.uniform(.17, .24); cv2.ellipse(big, (int(q[0]), int(q[1])), (int(r * 1.9 * px * S), int(r * .85 * px * S)), an, 0, 360, 0, -1)
    ker = lambda r: cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r + 1, 2 * r + 1)); big = cv2.morphologyEx(big, cv2.MORPH_OPEN, ker(30)); big = cv2.GaussianBlur(big, (0, 0), 3.0); alpha = cv2.resize(big, (W, H), interpolation=cv2.INTER_AREA).astype(np.float32) / 255; a = smoothstep(.25, .75, alpha)
    mp = np.stack([np.zeros(60), np.linspace(.30, 1.10, 60)], 1); dm = np.abs(x) + 9 * (y < .30); dv, wv = nearest(veins, widths, x, y, px); mid = line(dm, .0105 * (1.1 - .85 * np.clip((y - .3) / .8, 0, 1))); sec = line(dv, wv); inner = cv2.distanceTransform((a > .5).astype(np.uint8), cv2.DIST_L2, 5) / px
    big1, ar = line(voronoi(rng, x, y, .042), .0016), line(voronoi(rng, x, y, .014), .0009); a = np.maximum(a, smoothstep(.0155, .0125, np.abs(x)) * (y < .31) * (y > .012))
    n1, n2 = fbm(rng, x, y, 4, 4), fbm(rng, x, y, 26, 3); c = hexrgb("#33561f") * (1 + .10 * n1[..., None] + .04 * n2[..., None]); hal = np.clip(cv2.GaussianBlur(sec, (0, 0), 7) * 1.2 + line(dm, .028) * .5, 0, .7)[..., None]
    c = lerp(c, hexrgb("#4f7c30"), hal * .6); c = lerp(c, hexrgb("#93b061"), np.clip(.95 * mid + .62 * sec + .13 * big1 + .06 * ar, 0, 1)[..., None]); c = lerp(c, hexrgb("#6f8f42"), (smoothstep(.007, .001, inner) * .5)[..., None]); c = np.where(((np.abs(x) < .017) & (y < .30))[..., None], hexrgb("#6f8d45"), c)
    if young: c = c * np.array([1.24, 1.2, 1.05], np.float32)
    puff = smoothstep(0, .045, dv) * smoothstep(0, .02, inner); h = .010 * puff - .0045 * sec - .007 * mid - .0008 * big1 - .00025 * ar
    return np.clip(c, 0, 1), a, normal_from(cv2.GaussianBlur(h.astype(np.float32), (0, 0), 1.0), px, 1.2), .33 + .05 * n2 + .12 * mid + .06 * sec, .6 - .35 * np.clip(mid + .6 * sec, 0, 1) + .06 * ar


@leaf("snake0", "snake1", "snake2")
def snake(rng, i):
    """Sansevieria trifasciata 'Laurentii': marbled cross bands, golden margins, fine channels along the leaf"""
    px = 1024; x, y = grid(.105, 1.0, px); hw = spline([(0, .022), (.06, .026), (.25, .040), (.5, .046), (.72, .043), (.87, .030), (.95, .016), (.985, .0065), (1, .0012)]); w = hw(y); cx = .004 * np.sin(y * 5 + i * 2); u = x - cx; d = w - np.abs(u); a = smoothstep(-.0009, .0009, d) * (y > .001)
    lx, ly = field(rng), field(rng); X, Y = u / .046, y; warp = lx(X * .9 + 3, Y * 22) * 1.3 + ly(X * 3.2, Y * 40) * .55 + field(rng)(X * 9, Y * 40) * .22; b = field(rng)(X * .22 + 11, Y * 55 + warp) + .6 * field(rng)(X * .5, Y * 118 + warp * 1.7) + .22 * field(rng)(X * 7, Y * 190)
    dens = .30 * field(rng)(0 * X + 5, Y * 6); band = smoothstep(-.35, .95, b + dens); g0, g1 = hexrgb("#27401f"), hexrgb("#7d9868"); fine = field(rng)(X * 14, Y * 6) * .06 + field(rng)(X * 40, Y * 3) * .03; c = lerp(g0, g1, (band * .70)[..., None]) * (1 + fine[..., None])
    mw = .0095 + .0030 * field(rng)(0 * y + 3 + 5 * np.sign(u), y * 7) + .0012 * field(rng)(np.sign(u) * 7 + 5, y * 30); m = smoothstep(mw + .0010, mw - .0010, d); str_ = field(rng)(X * 22, Y * 4); c = lerp(c, hexrgb("#d2c465") * (1 + .05 * str_[..., None]), m[..., None]); c = lerp(c, hexrgb("#6f7a33"), (smoothstep(.0016, .0004, d) * .7)[..., None])
    c = lerp(c, c * hexrgb("#c9cfae"), smoothstep(.10, 0, y)[..., None]); c = lerp(c, hexrgb("#7a6a40"), smoothstep(.985, 1.0, y)[..., None]); h = .0010 * np.cos(X * 26 + .3 * lx(X, Y * 5)) * smoothstep(0, .02, d) + .0006 * lx(X * 9, Y * 20)
    return np.clip(c, 0, 1), a, normal_from(h, px, .8), .40 + .05 * band + .03 * str_, np.full_like(x, .25) + .25 * m


@leaf("kentia0", "kentia1")
def kentia(rng, i):
    """single leaflet of a Howea frond: parallel veins, strong midrib, acuminate tip"""
    px = 900; x, y = grid(.085, 1.0, px); hw = spline([(0, .009), (.04, .016), (.15, .027), (.35, .035), (.55, .034), (.75, .025), (.9, .012), (.97, .005), (1, .0008)]); w = hw(y); u = x - .003 * np.sin(y * 4 + 2 * i); d = w - np.abs(u); a = smoothstep(-.0009, .0009, d); X = u / .035
    n = fbm(rng, X * 1.5, y * 5, 1, 3); st = field(rng)(X * 16, y * 2.2) * .6 + field(rng)(X * 34, y * 3) * .4; c = hexrgb("#3f6126") * (1 + .09 * n[..., None] + .07 * st[..., None]); mid = line(np.abs(u), .0022 * (1.1 - .7 * y)); sec = line(np.abs(np.abs(u) / np.maximum(w, 1e-4) - .55) * w, .0009)
    c = lerp(c, hexrgb("#7f9a4a"), np.clip(mid * .85 + sec * .35, 0, 1)[..., None]); c = lerp(c, hexrgb("#8f7a45"), (smoothstep(.955, .995, y) * .8)[..., None]); c = lerp(c, hexrgb("#6a8a3c"), (smoothstep(.0022, .0005, d) * .4)[..., None])
    return np.clip(c, 0, 1), a, normal_from(-.0016 * mid + .0005 * np.cos(X * 40) - .004 * np.abs(X), px, .8), .45 + .05 * st, .62 - .3 * mid


@leaf("pothos0", "pothos1", "pothos2")
def pothos(rng, i):
    """Epipremnum aureum: lop-sided heart, arcuate veins, golden marbling that follows the veins"""
    px = 640; x, y = grid(.86, 1.12, px); yy = (y - .10) / 1.0; A = .05 * (1 - 2 * (i % 2))
    hw = spline([(0, .02), (.012, .13), (.045, .235), (.10, .315), (.19, .372), (.30, .385), (.44, .350), (.58, .283), (.72, .196), (.84, .110), (.93, .046), (.975, .016), (1, .001)]); wn = field(rng)
    sinus = .10 * np.exp(-(x / .055) ** 2); half = lambda v, sd: hw(v) * (1 + A * sd) * (1 + .02 * wn(v * 4 + 5 * sd, 0 * v)); P = pinnate(rng, x, yy, half, px, veins=10, a=.25, p=1.35, edge=.05, bend=.03 * (1 - 2 * (i % 2)), ladder=7, areole=.02, wmid=.009, wsec=.0036, wter=.0014, sink=.45)
    a = smoothstep(-.002, .002, np.minimum((1 - P["s"]) * P["hw"], yy - sinus * .75)); a = np.maximum(a, smoothstep(.013, .010, np.abs(x - .02 * yy)) * (yy < .09) * (y > .004))
    n1, n2 = fbm(rng, x, y, 4, 4), fbm(rng, x, y, 26, 3); c = hexrgb("#47752a") * (1 + .09 * n1[..., None] + .04 * n2[..., None]); st = field(rng)(P["s"] * 2.0 + 9 * P["side"], P["v0"] * 24) + .6 * field(rng)(P["s"] * 5 + 4 * P["side"], P["v0"] * 60) + .35 * field(rng)(x * 60, y * 60) - .15
    st = st + .5 * field(rng)(x * 5 + 3, y * 5); amt = (.42, .02, .80)[i]; var = smoothstep(1.15 - amt * .8, 2.35 - amt * .8, st); var2 = smoothstep(.45 - amt * .8, 1.7 - amt * .8, st) * .55; c = lerp(c, hexrgb("#86a546"), var2[..., None]); c = lerp(c, hexrgb("#d9d58d"), (var * .92)[..., None])
    c = lerp(c, hexrgb("#8fb059"), np.clip(.7 * P["mid"] + .35 * P["sec"] + .08 * P["ter"], 0, 1)[..., None]); c = np.where((yy < .02)[..., None] & (np.abs(x)[..., None] < .014), hexrgb("#7f9d4c"), c)
    return np.clip(c, 0, 1), a, normal_from(cv2.GaussianBlur(P["h"], (0, 0), 1.2), px, 1.0), .30 + .05 * n2 + .1 * P["mid"], .72 - .3 * P["mid"] + .1 * var


@leaf("phorm0", "phorm1")
def phormium(rng, i):
    """New Zealand flax: long strap leaf with cream margin stripes and a thin red-brown edge"""
    px = 1100; x, y = grid(.062, 1.0, px); hw = spline([(0, .013), (.2, .019), (.5, .0235), (.75, .021), (.9, .013), (.97, .005), (1, .0008)]); w = hw(y); d = w - np.abs(x); a = smoothstep(-.0008, .0008, d); X = x / .0235
    st = field(rng)(X * 9, y * 2) + .6 * field(rng)(X * 22, y * 2.6); c = hexrgb("#63803c") * (1 + .09 * st[..., None]); e = np.abs(x) / np.maximum(w, 1e-4); m = smoothstep(.52, .60, e + .05 * field(rng)(X * 3, y * 9)); thin = smoothstep(.55, 1.2, field(rng)(X * 7 + 20, y * 1.2)) * .7
    c = lerp(c, hexrgb("#d8cf97") * (1 + .04 * st[..., None]), np.clip(m * (.9 if i == 0 else .55) + thin * .5, 0, 1)[..., None]); c = lerp(c, hexrgb("#7a4a30"), (smoothstep(.0013, .0003, d) * .8)[..., None]); mid = line(np.abs(x), .0016)
    return np.clip(c, 0, 1), a, normal_from(-.003 * mid - .003 * np.abs(X) + .0004 * np.cos(X * 30), px, .8), .5 + .04 * st, .45 + .2 * m


@leaf("silver0", "silver1", "silver2")
def silver(rng, i):
    """woolly silver leaf (Helichrysum / Senecio): felted, veins only as soft relief"""
    px = 420; x, y = grid(.62, 1.05, px); hw = spline([(0, .018), (.10, .03), (.25, .12), (.45, .23), (.62, .265), (.78, .225), (.9, .13), (.97, .055), (1, .004)]); wn = field(rng); half = lambda v, sd: hw(v) * (1 + .05 * wn(v * 8 + 5 * sd + i, 0 * v)); P = pinnate(rng, x, y, half, px, veins=8, a=.2, areole=.03, wmid=.014, wsec=.007, wter=.004)
    a = smoothstep(-.003, .003, (1 - P["s"]) * P["hw"]); fuzz = rng.normal(size=x.shape).astype(np.float32); fuzz = cv2.GaussianBlur(fuzz, (0, 0), .8); fuzz /= fuzz.std(); n1 = fbm(rng, x, y, 6, 3)
    c = hexrgb("#a3ab9b") * (1 + .06 * n1[..., None] + .05 * fuzz[..., None]); c = lerp(c, hexrgb("#87947c"), (.35 * P["sec"] + .3 * P["mid"])[..., None]); return np.clip(c, 0, 1), a, normal_from(P["h"] * .9 + .0006 * fuzz, px, 1.0), np.full_like(x, .92), np.full_like(x, .5)
