"""Traces of use on the asphalt (build_ground.py): streaks of rubber along the lanes, braking marks, oil drops, hairline cracks, sealed joints and detector loops.
Soft marks are thin decals whose outer vertices have exactly the colour of the ground below, so that they have no visible border."""
import math

import numpy as np
import shapely
from shapely import contains_xy
from shapely.geometry import Point

import build_ground_data as D
from build_ground_lib import cum, fbm, noise, normals2, resample, rnd, unit

SEAL = (.036, .035, .034)


def soft_line(M, W, SC, c, w, f, lift, seed=0):
    """darker or lighter line that fades out to both sides and at its ends; f = factor in the middle"""
    c = np.asarray(c, float); n = normals2(c)[0]; s = cum(c); L = s[-1]; e = np.minimum(1, np.minimum(s, L - s) / max(.22 * L, .3)); j = 1 + .35 * noise(s * .6 + seed, np.full(len(s), seed * 1.37), 1, 95); h = (w / 2 * (.45 + .55 * e) * j)[:, None]; o = .28 * h * noise(s * .9 + seed, np.full(len(s), seed * .77), 1, 96)[:, None]
    P = np.stack([c + n * h, c + n * o, c - n * h], 1).reshape(-1, 2); g = np.ones((len(c), 3)); g[:, 1] = 1 + (f - 1) * e * np.clip(.8 + .45 * noise(s * .5 + seed * 3, np.full(len(s), seed * .31), 1, 97), .25, 1.2); i = np.arange(len(c) - 1)[:, None] * 3
    T = np.concatenate([i + [0, 1, 4], i + [0, 4, 3], i + [1, 2, 5], i + [1, 5, 4]]); M.decal(W, SC, P, T, "white", lift, node="site/roads", mat="site_asphalt", col=np.repeat(g.reshape(-1, 1), 3, 1), relative=True)


def runs(W, u, gap):
    """parts of a line that lie fully on the red bus lanes or fully beside them: a streak must not drag one colour into the other"""
    c = resample(u, .4); k = contains_xy(W.beside_red, c[:, 0], c[:, 1]) + 2 * contains_xy(W.on_red, c[:, 0], c[:, 1])
    for q in np.split(np.arange(len(c)), np.flatnonzero(np.diff(k)) + 1):
        if k[q[0]] and len(q) > 4: yield c[q[np.unique(np.round(np.linspace(0, len(q) - 1, max(4 if len(q) > 12 else 3, int(len(q) * .4 / gap) + 2))).astype(int))]]


def streaks(M, W, SC):
    """rubber and oil drawn out along the lanes, about .1 to .5 m wide, about four beside each other in every lane"""
    reg = W.road.buffer(-.35); shapely.prepare(reg); rng = np.random.default_rng(77); nl = len(W.G["lanes"]); red = shapely.unary_union([g for g, q in zip(W.polys, W.S) if q["kind"] == "asphalt_red"])
    W.on_red, W.beside_red = red.buffer(-.34), reg.difference(red.buffer(.34)); shapely.prepare(W.on_red); shapely.prepare(W.beside_red)
    for k, ((P, w), stops) in enumerate(zip(W.traffic.paths, W.traffic.stop)):
        c = resample(P, .5); s = cum(c); n = normals2(c)[0]; d = W.plotd(c[:, 0], c[:, 1]); ok = contains_xy(reg, c[:, 0], c[:, 1]) & (d < 78)
        if ok.sum() < 8: continue
        bend = np.abs(np.gradient(np.unwrap(np.arctan2(*np.gradient(c, axis=0).T[::-1]))) / .5); p = ok * np.where(d < 48, 1.0, .32); m = int(p.sum() * .5 / 2.6 * W.traffic.flow[k] * (1.0 if k < nl else .8)); p = p / p.sum()
        for q in range(m):
            i = int(rng.choice(len(c), p=p)); near = d[i] < 45; turn = bend[max(0, i - 8):i + 9].max() > .03; L = rng.uniform(4, 10 if turn else 19); a, b = s[i] - L / 2, s[i] + L / 2; t = np.linspace(max(a, 0), min(b, s[-1]), max(4, int(L / (1.6 if turn else 5)) + 1))
            if t[-1] - t[0] < 2: continue
            o = rng.choice([rng.normal(.80, .22), rng.normal(-.80, .22), rng.normal(0, .5)], p=[.33, .33, .34]); e = min([v - s[i] for v in stops if v - s[i] > -1] or [99]); z = math.exp(-max(e, 0) / 14); u = np.stack([np.interp(t, s, v) for v in c.T], 1) + np.stack([np.interp(t, s, v) for v in n.T], 1) * (o + rng.normal(0, .07) * (t - t[0]) / L)[:, None]
            w = .10 + .42 * rng.random() ** 1.6 if near else rng.uniform(.25, .6); f = 1 - rng.uniform(.12, .36) * (1 + .4 * z) if rng.random() < .68 else 1 + rng.uniform(.08, .26); h = .0022 + .0007 * rng.random()
            for j, v in enumerate(runs(W, u, 1.6 if turn else 5)): soft_line(M, W, SC, v, w, f, h, seed=k * 7.1 + q + .37 * j)
        for e in stops:                                                                      # tyre marks before the stop line
            for q in range(3):
                L = rng.uniform(3, 7); b = e - rng.uniform(.5, 7); a = b - L; o = rng.normal(0, .15)
                if a < 1: continue
                for side in (-.76, .76):
                    if rng.random() < .25: continue
                    t = np.linspace(a, b, 4); u = np.stack([np.interp(t, s, v) for v in c.T], 1) + np.stack([np.interp(t, s, v) for v in n.T], 1) * (o + side)
                    f = rng.uniform(.52, .75)
                    for v in runs(W, u, 2.2) if float(W.plotd(*u[0])) < 60 else (): soft_line(M, W, SC, v, .17, f, .0030, seed=q + side)
    for k, (P, m, spread) in enumerate(D.ARCS):                                              # fine light lines where tyres turn through dust
        c = resample(np.array(D.b(P), float), .5); s = cum(c); n = normals2(c)[0]
        for q in range(m):
            L = rng.uniform(.25, .8) * s[-1]; a = rng.uniform(0, s[-1] - L); t = np.linspace(a, a + L, max(4, int(L / 1.4) + 1)); o = rng.normal(0, spread) + rng.normal(0, .25) * (t - a) / L; u = np.stack([np.interp(t, s, v) for v in c.T], 1) + np.stack([np.interp(t, s, v) for v in n.T], 1) * np.atleast_1d(o)[:, None]
            w, f, h = .06 + .30 * rng.random() ** 2, 1 + rng.uniform(.07, .27), .0031 + .0005 * rng.random()
            for j, v in enumerate(runs(W, u, 1.4)): soft_line(M, W, SC, v, w, f, h, seed=k * 31 + q + .37 * j)


def drops(M, W, SC):
    """drops of oil in the middle of the lanes, close together where cars wait"""
    rng = np.random.default_rng(12); out = []
    for i, ((P, w), stops) in enumerate(zip(W.traffic.paths, W.traffic.stop)):
        c = resample(P, .4); s = cum(c); n = normals2(c)[0]; e = np.min([np.where(q - s > -.5, q - s, 99) for q in stops], axis=0) if stops else np.full(len(c), 99.0); k = np.flatnonzero(rng.random(len(c)) < .05 + .42 * np.exp(-e / 9)); out.append(np.c_[c[k] + n[k] * (rng.normal(0, .26, len(k)))[:, None], .012 + .05 * rng.random(len(k)) ** 2.5 + .02 * np.exp(-e[k] / 9)])
    S = np.concatenate(out); S = S[contains_xy(W.road.buffer(-.3), S[:, 0], S[:, 1]) & (W.plotd(S[:, 0], S[:, 1]) < 48)]; S = S[rng.permutation(len(S))[:620]]
    for x, y, r in S:
        m = 6 if r < .04 else 8; a = np.arange(m) * 2 * math.pi / m + rng.random(); q = r * rng.uniform(.6, 1.25, m); st = rng.uniform(.7, 1.0); P = np.c_[x + np.cos(a) * q, y + np.sin(a) * q * st]; M.decal(W, SC, P, np.c_[np.zeros(m - 2, int), np.arange(1, m - 1), np.arange(2, m)], "white", .0033, node="site/roads", mat="site_asphalt", col=np.full((m, 3), rng.uniform(.38, .66)), relative=True)


def spills(M, W, SC):
    """larger soft spots: dried cement, oil"""
    for j, (e, n, l, w, h, col, k) in enumerate(D.SPILLS):
        p, q = np.array(D.b([(e, n), (e + math.sin(math.radians(h)), n + math.cos(math.radians(h)))])); t = unit(q - p); v = np.array([-t[1], t[0]]); a = np.arange(14) * 2 * math.pi / 14; R = [(0, 1.0), (.45, .9), (.75, .5), (1.12, 0.0)]; P, K = [], []
        for r, g in R:
            for i, b in enumerate(a if r else a[:1]): f = r * (1 + .30 * float(noise(math.cos(b) * 1.3 + j * 3, math.sin(b) * 1.3, 1, 99))); P.append(p + t * math.cos(b) * l * f + v * math.sin(b) * w * f); K.append(g * k * (1 + .3 * float(noise(i * 1.7, r * 5 + j, 1, 98)) * (g < 1)))
        m = len(a); i = np.arange(m); o = (i + 1) % m; T = [np.c_[0 * i, 1 + i, 1 + o]] + [np.concatenate([np.c_[1 + c * m + i, 1 + (c + 1) * m + i, 1 + (c + 1) * m + o], np.c_[1 + c * m + i, 1 + (c + 1) * m + o, 1 + c * m + o]]) for c in range(2)]; K = np.clip(K, 0, 1); K[1 + 2 * m:] = 0
        M.decal(W, SC, np.array(P), np.concatenate(T), "white", .0020, node="site/roads", mat="site_asphalt", col=np.c_[np.broadcast_to(np.array(col), (len(P), 3)), K], relative=True)


def seals(M, W, SC):
    """bitumen: joints between the strips of the road, detector loops; in the coarse version only close to the building"""
    near = lambda c: bool(W.close(*c.mean(0))) if W.lo else float(W.plotd(*c.mean(0))) < 75; reg = W.road.buffer(-.12); shapely.prepare(reg)
    for i, (P, w) in enumerate(W.traffic.paths[:len(W.G["lanes"])]):
        if rnd(i, 0, 61) > .62: continue
        c = resample(P, .8); n = normals2(c)[0]; o = (w / 2 - .22) * (1 if rnd(i, 1, 61) > .5 else -1); c = c + n * (o + .05 * noise(c[:, 0], c[:, 1], .35, 8))[:, None]; s = cum(c); a = rnd(i, 2, 61) * 6
        while a < s[-1] - 3:
            L = 4 + 16 * rnd(i, int(a * 10), 62); m = (s >= a) & (s <= a + L)
            if m.sum() > 3 and near(c[m]): M.ribbon(W, SC, c[m], .024 + .020 * rnd(i, int(a * 10), 65), "white", .0036, node="site/roads", mat="site_asphalt", col=np.array(SEAL) * 1.5, ragged=.010)
            a += L + 2 + 9 * rnd(i, int(a * 10), 63)
    for i, (L, w) in enumerate(D.LOOPS):
        c = resample(np.array(D.b(L)), 1.2 if W.lo else .32, True); c = c + np.stack([noise(c[:, 0], c[:, 1], .9, 5 + i), noise(c[:, 0], c[:, 1], .9, 55 + i)], 1) * .02; m = contains_xy(reg, c[:, 0], c[:, 1]); cut = np.flatnonzero(np.diff(m.astype(int))) + 1
        for q in np.split(np.arange(len(c)), cut):
            if len(q) < 3 or not m[q[0]] or (W.lo and not near(c[q])): continue
            M.ribbon(W, SC, c[q], w, "white", .0036 + .0003 * (i % 3), node="site/roads", mat="site_asphalt", col=np.array(SEAL) * (1.0 + .5 * rnd(i, 3, 64)), ragged=w * .55)
            if W.lo: continue
            g = c[q]; soft_line(M, W, SC, g[::2] if len(g) > 6 else g, .16, .80, .0024, seed=i)                      # smear around the joint


def hairlines(M, W, SC):
    """thin open cracks"""
    rng = np.random.default_rng(31); x0, y0, x1, y1 = W.plot.bounds; reg = W.road.buffer(-.5); shapely.prepare(reg); n = 0
    while n < 70:
        p = np.array([rng.uniform(x0 - 38, x1 + 30), rng.uniform(y0 - 45, y1 + 15)])
        if not reg.contains(Point(*p)) or float(W.plotd(*p)) > 42: n += .2; continue
        n += 1; a = rng.uniform(0, 6.28); Q = [p]
        for k in range(int(rng.uniform(6, 34))): a += rng.normal(0, .32); Q.append(Q[-1] + .16 * np.array([math.cos(a), math.sin(a)]))
        Q = np.array(Q); m = contains_xy(reg, Q[:, 0], Q[:, 1]); Q = Q[:np.argmin(m) if not m.all() else len(Q)]
        if len(Q) > 4: w = rng.uniform(.004, .010); M.ribbon(W, SC, Q, w, "white", .0030, node="site/roads", mat="site_asphalt", col=(.040, .038, .036), ragged=w * .4)


def chips(M, W, SC):
    """the few frayed places along the rims of the red lanes, which are sharp otherwise: bites of 2 to 9 cm in the colour of the asphalt beside them, in groups"""
    if W.lo: return
    for k, (g, q, o) in enumerate(zip(W.polys, W.S, W.own)):
        if not o or q["kind"] != "asphalt_red": continue
        for r, l in enumerate(shapely.get_parts(shapely.boundary(g))):
            c = resample(np.array(l.coords), .1); s = cum(c); n = normals2(c)[0]; n = n * (1 if contains_xy(g, *(c[len(c) // 2] + n[len(c) // 2] * .05)) else -1); at = lambda v: (np.stack([np.interp(v, s, c[:, j]) for j in (0, 1)], 1), unit(np.stack([np.interp(v, s, n[:, j]) for j in (0, 1)], 1))); a = 2 + 5 * rnd(k, r, 71)
            while a < s[-1] - 3:
                i = int(a * 10); m = 2 + int(4 * rnd(i, k, 72)); big = .45 + .55 * rnd(i, k, 73)                                         # one group
                for j in range(m):
                    L = (.07 + .36 * rnd(i, j, 74) ** 1.6) * (.6 + .6 * big); D = (.020 + .070 * rnd(i, j, 75) ** 1.4) * big; u = np.linspace(a, a + L, max(4, int(L / .045) + 1)); p, v = at(u)
                    if a + L > s[-1] - 1 or float(W.plotd(*p[0])) > 55: break
                    t = (u - a) / L; d = D * np.sin(math.pi * np.clip(t, .04, .96)) ** .5 * (.45 + .75 * rnd(np.arange(len(u)), i + j, 76)); d[[0, -1]] = .002; e = len(u); x = np.arange(e - 1); col = W.mesh_z.color(*(p - v * .09).T)
                    if np.hypot(*(p[-1] - p[0])) > .9 * L and (W.near_curb(p[:, 0], p[:, 1], 2.0) > .4).all() and contains_xy(W.driven, *(p - v * .09).T).all() and not contains_xy(g, *(p - v * .09).T).any(): M.decal(W, SC, np.r_[p - v * .012, p + v * d[:, None]], np.r_[np.c_[x, x + 1, x + 1 + e], np.c_[x, x + 1 + e, x + e]], "white", .0026, node="site/roads", mat="site_asphalt", col=np.r_[col, col])
                    a += L + .05 + .5 * rnd(i, j, 77) ** 2
                a += 3 + 16 * rnd(i, k, 78)


def build(M, W, SC): streaks(M, W, SC); spills(M, W, SC); drops(M, W, SC); chips(M, W, SC); seals(M, W, SC); hairlines(M, W, SC)
