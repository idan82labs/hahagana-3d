"""Single buildings of the neighbourhood that no general recipe fits: event halls, shopping centre, football stand, the municipal house with the deep roof slab, the house rows with cross gables."""
import math

import numpy as np
import shapely
from shapely.geometry import LineString, Point, Polygon, box as sbox

import ground_model as gm
from frames import bearing2b
from build_mid_lib import Geo, Roof, Wall, grid, half, lin, noise, polys, rgba, ring, tint, tris
from build_mid_house import DARK, FRAME_W, GREY, WHITE, House, rot_of
from build_mid_blocks import apartments, duct, flat_body, units


# ================================================================ records cut into several houses
def cut_record(b, bearing, shares, kinds):
    """house of several parts: the footprint cut across its long axis (or across the axis nearest to a bearing); kinds = changes of the record per piece"""
    P = Polygon(b["poly"]).buffer(0); q = P.minimum_rotated_rectangle; c = np.array(q.exterior.coords[:-1]); e = [c[1] - c[0], c[2] - c[1]]; u = max(e, key=lambda v: np.hypot(*v)); u = u / np.hypot(*u); u = u if u[0] > 0 else -u
    if bearing is not None: w = np.array(bearing2b(bearing)); u = max((u, -u, np.array([-u[1], u[0]]), np.array([u[1], -u[0]])), key=lambda v: v @ w)
    x = ring(P.exterior) @ u; x0, L = x.min(), x.max() - x.min(); out = []; t = np.r_[0, np.cumsum(shares)] / sum(shares) * L + x0
    for i, k in enumerate(kinds):
        p = max(polys(half(half(P, u * t[i], u), u * t[i + 1], -u)), key=lambda g: g.area); r = dict(b, poly=ring(p.exterior).tolist(), id=f"{b['id']}.{i}", roof_details=[d for d in b["roof_details"] if "p" in d and t[i] <= np.array(d["p"]) @ u < t[i + 1]]); r.pop("ridge", None); r.update({a: v for a, v in k.items() if a != "recipe"}); r["z_top"] = r["ground_dz"] + r["h"]
        if r["roof"] == "gable": v = np.array([-u[1], u[0]]); y = ring(p.exterior) @ v; m = (y.min() + y.max()) / 2 + k.get("shift", 0); r["ridge"] = [(u * t[i] + v * m).tolist(), (u * t[i + 1] + v * m).tolist()] if not k.get("cross") else [(u * (t[i] + t[i + 1]) / 2 + v * y.min()).tolist(), (u * (t[i] + t[i + 1]) / 2 + v * y.max()).tolist()]; r["ridge_h"] = r["h"] + k.get("rise", 2.4)
        out.append((r, k.get("recipe", {})))
    return out


def pieces(b):
    """[(record, recipe)] for buildings that are really several houses under one outline; None for all others"""
    T = dict(roof="gable", roof_mat="roof_tile_red"); F = dict(roof="flat", roof_mat="roof_membrane"); S = dict(roof="flat", roof_mat="corrugated_white"); w = dict(verge="parapet", over=.2, wall="#e3e0d8", tile="#986a5e")
    i = b["id"]
    if i == "w00": return cut_record(b, None, [1.0, 1.15, .95, 2.0, .35], [dict(F, h=8.4, recipe=dict(w, roof="#dcdad4")), dict(T, h=7.6, rise=2.6, recipe=dict(w)), dict(S, h=8.3, recipe=dict(w, roof="#d8d4c4")), dict(T, h=7.6, rise=2.8, recipe=dict(w)), dict(F, h=6.0, recipe=dict(w, roof="#d5cfc3"))])
    if i == "w05": return cut_record(b, None, [1, 1.1], [dict(F, h=7.6, recipe=dict(w, roof="#dcd9d4")), dict(T, h=6.6, rise=3.0, recipe=dict(w))])
    if i == "s13": return cut_record(b, 242, [1.0, 1.05], [dict(F, h=b["h"] + .5, recipe=dict(roof="#c9b7a3", hood=False, wall="#d8cfbf", skirt=(332, .9, .5))), dict(T, h=b["h"], rise=2.4, cross=True, recipe=dict(wall="#d8cfbf", verge="over", tile="#a36e5f"))])
    if i == "w25": return cut_record(b, None, [1.0, 1.25], [dict(T, h=b["h"], rise=2.0, cross=True, recipe=dict(verge="over", tile="#a06a5c")), dict(F, h=b["h"] + .3, recipe=dict(roof="#cdbfa8"))])
    if i == "u17": return cut_record(b, None, [.7, .95, 1.6], [dict(F, h=b["h"], recipe=dict(roof="#dedad2")), dict(T, h=b["h"] - .4, rise=1.8, cross=True, recipe=dict(tile="#7d5f58")), dict(F, h=b["h"] + .6, recipe=dict(roof="#d9d4ca"))])


def bays(s, W, z0, z1, pitch, col, glass="window_dark", w=.3, d=.35, off=.06, lit=.08):
    """glass wall between slender columns"""
    n = max(1, round(W.L / pitch)); g = W.L / n
    for i in range(n):
        a, b = g * i + w / 2, g * (i + 1) - w / 2; W.quad(s.geo, "window_lit" if s.rng.random() < lit else glass, a, b, z0, z1, off, rgba([1, 1, 1], .75)); W.quad(s.px, glass, a, b, z0, z1, .04, rgba([1, 1, 1]))
        if W.lv < 2:
            m = (a + b) / 2; W.quad(s.geo, "mid_paint", m - .03, m + .03, z0, z1, off + .02, rgba(col * .8)); 
            for h in (z0 + (z1 - z0) * .5,): W.quad(s.geo, "mid_paint", a, b, h - .03, h + .03, off + .02, rgba(col * .8))
    for i in range(n + 1): t = min(max(g * i, w / 2), W.L - w / 2); W.shelf(s.geo, "mid_paint", t - w / 2, t + w / 2, z0 - .3, z1, d, rgba(col, .95), "flr")


def tent_hall(s):
    """event hall under a low tent roof: white fascia, membrane of peeling red paint, glass between white columns"""
    P, r = s.P, s.r; over = 1.5; O = P.buffer(over, join_style="mitre", mitre_limit=2); I = P.buffer(-3.2, join_style="mitre"); zt = s.zt; zr = s.g + s.b.get("ridge_h", s.b["h"] + 1.6); red, pale = tint(r.get("red", "#a8604e"), "mid_membrane"), tint("#ddd3c9", "mid_membrane"); white = rgba(tint("#e9e7e2", "mid_render"), .95); seed = s.b["seed"]
    rim = r.get("rim"); cc = np.array(P.centroid.coords[0])
    def col(v):
        m = v.mean(0); n = float(noise(m[0], m[1], seed, 9) * .8 + noise(m[0], m[1], seed + 3, 3) * .35); k = (1.0 if O.exterior.distance(Point(m)) > rim + n * 1.5 or (m - cc) @ s.side(152) > 9 else 0.0) if rim else 1.0 if n > .22 else 0.0; k = np.clip(k + .12 * noise(v[:, 0], v[:, 1], seed + 7, 4), 0, 1)[:, None]
        return np.c_[np.clip(red * (1 - k) + pale * k, 0, 1) * (1 + .1 * noise(v[:, 0], v[:, 1], seed + 5, 3))[:, None], np.ones(len(v))]
    ro = ring(O.exterior)
    for a, b in zip(ro, np.roll(ro, -1, 0)): s.geo.quad("mid_render", (*a, zt - 1.0), (*b, zt - 1.0), (*b, zt), (*a, zt), white); s.px.quad("mid_render", (*a, zt - 1.0), (*b, zt - 1.0), (*b, zt), (*a, zt), white)
    s.geo.face("mid_render", O, zt - 1.0, rgba(white[:3] * .75, .5), up=False); s.px.face("mid_render", O, zt - 1.0, rgba(white[:3] * .75), up=False)
    # roof surface: steep skirt from the eaves to an inner ring, then a flat crown
    D = O.exterior; dm = I.centroid.distance(I.exterior) if False else max(D.distance(Point(q)) for q in np.array(I.exterior.coords)) ; top = lambda x, y: np.array([zt + (zr - zt) * min(1.0, (1 - (1 - min(1.0, D.distance(Point(a, b)) / 9.0)) ** 2.2)) for a, b in zip(np.atleast_1d(x), np.atleast_1d(y))])
    for p in grid(O, 1.8, s.u): s.geo.face("mid_membrane", p, top, col, u=s.u)
    for p in grid(O, 9, s.u): s.px.face("mid_membrane", p, top, rgba(red * .6 + pale * .4))
    walls = s.shell(P, zt - .9, mat="mid_paint", rgb=lin("#2e2a27")); c = lin("#eceae4"); f1 = s.g + 4.3
    for W in walls:
        W.taken = []; glazed = W.n[0] < -.5
        if W.L < 3: continue
        if glazed: bays(s, W, f1 - 3.9, zt - 1.0, 4.4, c); W.shelf(s.geo, "mid_paint", 0, W.L, f1 - .25, f1 + .1, .5, rgba(c * .9), "ftb")
        else:
            bays(s, W, f1 + .2, zt - 1.1, 3.2, lin("#4a3a2e"), w=.18, d=.12); bays(s, W, f1 - 3.4, f1 - .3, 3.2, lin("#4a3a2e"), w=.18, d=.12)
    s.finish(walls, .7, .1)


def hall_white(s):
    """large white flat roof with a grey rim, cooling units and ducts along two sides (z1), or crowded all over (z3)"""
    walls, z, I, floors, hs = flat_body(s, cell=4.0); c = lin("#ebe9e3"); full = s.r.get("full")
    for W in walls:
        if W.L < 4: continue
        if s.facing(W.n, W.mid) > .3 and not full: bays(s, W, floors[0] + .2, floors[1] + hs - 1.2, 4.6, c)
        else: s.openings(W, floors, hs, 1.6, 1.2, 1.1, 5.0, "none", .6, .1)
    if full: Z = [I]
    else: r = ring(s.P.exterior); Z = [Polygon(I).intersection(LineString([a, b]).buffer(7)) for a, b in zip(r, np.roll(r, -1, 0)) if (lambda d: (d[1] / np.hypot(*d), -d[0] / np.hypot(*d)))(b - a)[1] < -.2 or (b - a)[1] < -20]
    for k, q in enumerate(Z):
        for p in polys(q): units(s, I, z, s.r.get("units", 12), seed=k, zone=p)
    q = np.array(I.centroid.coords[0]); v = np.array([-s.u[1], s.u[0]])
    for k in (-1, 1):
        a, b = q + s.u * 9 * k - v * 6, q + s.u * 9 * k + v * 6
        if I.contains(LineString([a, b])): duct(s, [a, b], z); duct(s, [b, b + s.u * 4 * k], z) if I.contains(Point(b + s.u * 4 * k)) else None
    if full:
        for k in range(4):
            p = q + s.u * (k * 2.2 - 3) + v * 3
            if I.contains(Point(p).buffer(1)): s.geo.box((*p, z), (1.3, 1.3, 1.6), "mid_paint", rgba(lin("#e9eaea")), s.ang)
    s.finish(walls, .92)


def stone_mall(s):
    """shopping centre: beige stone with small square slots, dark glass strips, parking deck or a roof crowded with units"""
    deck = s.b["roof"] == "parking_deck"; walls, z, I, floors, hs = flat_body(s, par=1.1, mat="mid_concrete" if deck else "mid_membrane", col="#b7ada0" if deck else None, cell=4.0) if False else _mall_body(s, deck); rng = s.rng
    for i, W in enumerate(walls):
        if W.L < 4: continue
        if i % 3 == 1 and W.L > 5: bays(s, W, floors[0] + .5, z - .4, 3.0, lin("#3a3d3e"), w=.12, d=.05)
        else:
            n = max(1, int(W.L / 3.6)); g = W.L / n
            for k, f in enumerate(floors):
                for j in range(n):
                    t = g * (j + .5)
                    if not s.free(W, t, f + 1.5): continue
                    for x in (-.8, .8): W.quad(s.geo, "window_dark", t + x - .3, t + x + .3, f + 1.6, f + 2.2, .04, rgba([1, 1, 1], .8))
                    if rng.random() < .35: W.quad(s.geo, s.glass(), t - 1.4, t + 1.4, f + .3, f + 1.3, .04, rgba([1, 1, 1], .8)); W.quad(s.px, "window_dark", t - 1.4, t + 1.4, f + .3, f + 1.3, .03, rgba([1, 1, 1]))
    if deck:                                                             # painted bays
        c = rgba(lin("#dcdbd5")); u, v = s.u, np.array([-s.u[1], s.u[0]]); q = np.array(I.centroid.coords[0])
        for row in (-1, 0, 1):
            for k in range(-9, 10):
                a, b = q + u * k * 2.5 + v * (row * 11 - 2.4), q + u * k * 2.5 + v * (row * 11 + 2.4)
                if I.contains(LineString([a, b]).buffer(.3)): s.geo.quad("mid_paint", (*(a - u * .05), z + .012), (*(a + u * .05), z + .012), (*(b + u * .05), z + .012), (*(b - u * .05), z + .012), c)
    else:
        units(s, I, z, s.r.get("units", 34)); q = np.array(I.centroid.coords[0])
        for k in (-1, 0, 1):
            a, b = q + s.u * (k * 8 - 3), q + s.u * (k * 8 + 3)
            if I.contains(LineString([a, b]).buffer(.6)): duct(s, [a, b], z, .8, .6)
    s.finish(walls, .92)


def _mall_body(s, deck):
    z, I = s.flat(s.P, s.zt, par=1.1, mat="mid_concrete" if deck else "mid_membrane", col="#b7ada0" if deck else None, cell=4.5); walls = s.shell(s.P, s.zt); n = s.b["storeys"]; f0 = s.g + .2; hs = (z - .1 - f0) / n
    for W in walls: W.taken = []
    return walls, z, I, [f0 + hs * i for i in range(n)], hs


def stand(s):
    """football stand: steps rising from the pitch (long straight edge) to the curved rear wall"""
    r = s.ring; e = max(range(len(r)), key=lambda i: np.hypot(*(r[(i + 1) % len(r)] - r[i]))); a, b = r[e], r[(e + 1) % len(r)]; d = (b - a) / np.hypot(*(b - a)); n = np.array([-d[1], d[0]]); D = float(((r - a) @ n).max()); lo, hi = s.g + 1.4, s.zt - 1.0; N = 22; c = tint("#c9c3b6", "mid_concrete"); seats = [lin("#e6e7e6"), lin("#3f6ea6")]
    for i in range(N):
        y0, y1 = D * i / N, D * (i + 1) / N; z = lo + (hi - lo) * i / (N - 1); st = half(half(s.P, a + n * y0, n), a + n * y1, -n)
        for p in polys(st):
            s.geo.face("mid_concrete", p, z, rgba(c * (.9 + .1 * s.rng.random()))); s.px.face("mid_concrete", p, z, rgba(c)) if i % 3 == 0 else None
        l = LineString([a + n * y0 - d * 300, a + n * y0 + d * 300]).intersection(s.P)
        for g in getattr(l, "geoms", [l]):
            if g.length < 1: continue
            p, q = [np.array(k) for k in g.coords]; p, q = (p, q) if (q - p) @ d > 0 else (q, p); h = (hi - lo) / (N - 1); s.geo.quad("mid_concrete", (*p, z - h), (*q, z - h), (*q, z), (*p, z), rgba(c * .7, .7))
            if 1 < i < N - 2:
                L = g.length; m = max(1, int(L / 9))
                for k in range(m): f0, f1 = (k + .06) / m, (k + .94) / m; A, B = p + (q - p) * f0 + n * .35, p + (q - p) * f1 + n * .35; s.geo.quad("mid_paint", (*A, z + .02), (*B, z + .02), (*B, z + .42), (*A, z + .42), rgba(seats[(k // 2 + i // 4) % 2] * .9, .9)); s.geo.quad("mid_paint", (*A, z + .42), (*B, z + .42), (*(B + n * .3), z + .46), (*(A + n * .3), z + .46), rgba(seats[(k // 2 + i // 4) % 2]))
    prof = lambda p, q: [(t * np.hypot(*(q - p)), min(s.zt, lo + (s.zt - lo) * max(0.0, float((p + (q - p) * t - a) @ n)) / D + .9)) for t in (0, .5, 1)]
    walls = s.shell(s.P, None, prof, rgb=c * 1.08)
    for W in walls:
        W.taken = []; h = W.tz(W.L / 2) - W.gz(W.L / 2)
        if h > 5 and W.L > 5:                                            # tall openings between piers
            m = max(1, round(W.L / 4.2)); g = W.L / m
            for k in range(m): t0, t1 = g * k + .45, g * (k + 1) - .45; z1 = min(W.tz(t0), W.tz(t1)) - 1.6; z0 = max(W.gz(t0), W.gz(t1)) + .4; (W.quad(s.geo, "mid_paint", t0, t1, z0, z1, .05, rgba([.05, .055, .06], .7)), W.quad(s.px, "window_dark", t0, t1, z0, z1, .04, rgba([1, 1, 1]))) if z1 - z0 > 1.5 else None
    s.finish(walls, .95, .25)
    for i, (p, q) in enumerate(zip(r, np.roll(r, -1, 0))):               # inner face of the rear wall above the top row
        if i == e: continue
        t = prof(p, q); A, B = p + (0, 0), q + (0, 0)
        for (s0, z0), (s1, z1) in zip(t, t[1:]): u = (q - p) / np.hypot(*(q - p)); m = np.array([-u[1], u[0]]) * .3; x, y = p + u * s0, p + u * s1; s.geo.quad("mid_concrete", (*(y + m), z1 - 2), (*(x + m), z0 - 2), (*(x + m), z0), (*(y + m), z1), rgba(c * .9, .9)); s.geo.quad("mid_concrete", (*x, z0), (*y, z1), (*(y + m), z1), (*(x + m), z0), rgba(c))


def slab_house(s):
    """municipal building of the 1970s: a deep projecting concrete slab on two storeys, dark strips of glass, one tall slit"""
    zt = s.zt; O = s.P; I = O.buffer(-1.25, join_style="mitre"); c = tint("#c9c3b5", "mid_concrete"); k = tint(s.r.get("wall", "#ddd2ba"), "mid_render"); th = .55; seed = s.b["seed"]; ro = ring(O.exterior)
    def tone(v): f = 1 + .12 * noise(v[:, 0], v[:, 1], seed, 3) + .06 * noise(v[:, 0], v[:, 1], seed + 2, 1.2); return np.c_[np.clip(tint(s.roof, "mid_membrane") * f[:, None], 0, 1), np.ones(len(v))]
    for a, b in zip(ro, np.roll(ro, -1, 0)): s.geo.quad("mid_concrete", (*a, zt - th), (*b, zt - th), (*b, zt), (*a, zt), rgba(c)); s.px.quad("mid_concrete", (*a, zt - th), (*b, zt - th), (*b, zt), (*a, zt), rgba(c))
    J = max(polys(O.buffer(-.35, join_style="mitre")), key=lambda q: q.area)
    for q in polys(O.difference(J)): s.geo.face("mid_concrete", q, zt, rgba(np.minimum(c * 1.08, 1)))
    for a, b in zip(ring(J.exterior), np.roll(ring(J.exterior), -1, 0)): s.geo.quad("mid_concrete", (*b, zt - .3), (*a, zt - .3), (*a, zt), (*b, zt), rgba(c * .8, .8))
    for q in grid(J, 2.4, s.u): s.geo.face("mid_membrane", q, zt - .3, tone, u=s.u)
    s.geo.face("mid_concrete", O, zt - th, rgba(c * .62, .6), up=False); s.px.face("mid_concrete", O, zt - th, rgba(c * .6), up=False); s.px.face("mid_membrane", O, zt, rgba(tint(s.roof, "mid_membrane")))
    walls = s.shell(I, zt - th, rgb=k, mat="mid_render"); f0 = s.g + .3; hs = (zt - th - f0) / 2
    for i, W in enumerate(walls):
        W.taken = []; f = s.facing(W.n, W.mid)
        if W.L < 1.6: continue
        if f > .2 and W.L > 5:
            s.window(W, W.L * .12, W.L * .12 + .55, f0 + .8, zt - th - .5, W.lv, "fixed"); a, b = W.L * .28, W.L * .94
            for z0, z1 in ((f0 + 1.0, f0 + 2.1), (f0 + hs + .9, f0 + hs + 2.1)):
                m = max(1, round((b - a) / 1.7)); g = (b - a) / m; [s.window(W, a + g * j + .04, a + g * (j + 1) - .04, z0, z1, W.lv, "fixed") for j in range(m)]
        else: s.openings(W, [f0, f0 + hs], hs, 1.6, 1.0, 1.1, 3.4, "none", .8, .3)
    s.clutter(J, zt - .3, 4); s.finish(walls, .55)


def shallow_hall(s):
    """workshop with a shallow roof (default shed form is enough), kept here for its own openings"""
    s.do_shed()


MAKE = dict(z1=tent_hall, g11=apartments, z3=hall_white, z2=tent_hall, z4=stone_mall, z4b=stone_mall, stadium_w=stand, s02=slab_house)
