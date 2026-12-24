"""Single buildings of the neighbourhood that no general recipe fits: event halls, shopping centre, football stand, the municipal house with the deep roof slab, the house rows with cross gables."""
import math

import numpy as np
import shapely
from shapely.geometry import LineString, Point, Polygon, box as sbox

import ground_model as gm
from frames import bearing2b
from build_mid_lib import Geo, Roof, Wall, grid, half, lin, noise, polys, rgba, ring, tint, tris
from build_mid_house import DARK, FRAME_W, GREY, WHITE, House, rot_of
from build_mid_data import RECIPES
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
    T = dict(roof="gable", roof_mat="roof_tile_red"); F = dict(roof="flat", roof_mat="roof_membrane"); S = dict(roof="flat", roof_mat="corrugated_white"); w = dict(verge="parapet", over=.2, wall="#e6e5e1", tile="#8b6355", socle=(62, 0, 3.0, "#8a6b69"))
    i = b["id"]
    if i == "w00": return cut_record(b, None, [1.0, 1.15, .95, 2.0, .35], [dict(F, h=8.4, recipe=dict(w, roof="#dbd7c6")), dict(T, h=7.6, rise=2.6, recipe=dict(w)), dict(S, h=8.3, recipe=dict(w, roof="#ccc6ae")), dict(T, h=7.6, rise=2.8, recipe=dict(w)), dict(F, h=6.0, recipe=dict(w, roof="#c2bcad"))])
    if i == "w05": return cut_record(b, None, [1, 1.1], [dict(F, h=7.6, recipe=dict(w, roof="#dbd4c6")), dict(T, h=6.6, rise=3.0, recipe=dict(w))])
    if i == "s13": return cut_record(b, 242, [1.0, 1.05], [dict(F, h=b["h"] + .5, recipe=dict(roof="#b09f8b", hood=False, wall="#ebeae6", band=(1.05, "#7a4a42"), skirt=(332, .9, .5))), dict(T, h=b["h"], rise=2.4, cross=True, recipe=dict(wall="#ebeae6", verge="over", tile="#906455"))])
    if i == "w25": return cut_record(b, None, [1.0, 1.25], [dict(T, h=b["h"], rise=2.0, cross=True, recipe=dict(verge="over", tile="#906455")), dict(F, h=b["h"] + .3, recipe=dict(roof="#b5a890"))])
    if i == "g11": return whole(b, dict(RECIPES["g11"]))
    if i == "u17": return cut_record(b, None, [.7, .95, 1.6], [dict(F, h=b["h"], recipe=dict(roof="#e1d7c1")), dict(T, h=b["h"] - .4, rise=1.8, cross=True, recipe=dict(tile="#735a50")), dict(F, h=b["h"] + .6, recipe=dict(roof="#cfc5b5"))])


def whole(b, r, rows=2, pitch=2.6):
    """block of flats as a full rectangle with water heaters in rows (the outline of the survey ends too early)"""
    q = Polygon(b["poly"]).minimum_rotated_rectangle; c = np.array(q.exterior.coords[:4]); e = [c[1] - c[0], c[2] - c[1]]; u, v = sorted(e, key=lambda k: -np.hypot(*k)); L, D = np.hypot(*u), np.hypot(*v); u, v = u / L, v / D; m = c.mean(0); rng = np.random.default_rng(b["seed"]); z = round(b["ground_dz"] + b["h"] - .6, 3); g = math.degrees(math.atan2(v[1], v[0])) - 90; g = g if v @ np.array(bearing2b(200)) > 0 else g + 180
    n = int(L / pitch); p = [m + u * ((i + .5) / n - .5) * (L - 3) + v * (((i % rows) - (rows - 1) / 2) * D * .42 + rng.uniform(-.4, .4)) for i in range(n)]; return [(dict(b, poly=c.tolist(), roof_details=[dict(kind="solar_boiler", p=k.round(3).tolist(), z=z, rot=round(g + rng.uniform(-8, 8), 1), collectors=1) for k in p]), r)]


def bays(s, W, z0, z1, pitch, col, glass="window_dark", w=.3, d=.35, off=.06, lit=.08, t0=0.0, t1=None):
    """glass wall between slender columns, from t0 to t1 along the wall"""
    t1 = W.L if t1 is None else t1; n = max(1, round((t1 - t0) / pitch)); g = (t1 - t0) / n
    for i in range(n):
        a, b = t0 + g * i + w / 2, t0 + g * (i + 1) - w / 2; W.quad(s.geo, "window_lit" if s.rng.random() < lit else glass, a, b, z0, z1, off, rgba([1, 1, 1], .75)); W.quad(s.px, glass, a, b, z0, z1, .04, rgba([1, 1, 1]))
        if W.lv < 2: m = (a + b) / 2; W.quad(s.geo, "mid_paint", m - .03, m + .03, z0, z1, off + .02, rgba(col * .8)); W.quad(s.geo, "mid_paint", a, b, (z0 + z1) / 2 - .03, (z0 + z1) / 2 + .03, off + .02, rgba(col * .8))
    for i in range(n + 1): t = min(max(t0 + g * i, w / 2), W.L - w / 2); W.shelf(s.geo, "mid_paint", t - w / 2, t + w / 2, z0 - .3, z1, d, rgba(col, .95), "flr")


def tent_hall(s):
    """event hall under a low tent roof: white fascia, membrane with red paint that has peeled off in large pieces, glass between white columns"""
    O, r = s.P, s.r; P = max(polys(O.buffer(-1.5, join_style="mitre")), key=lambda q: q.area); zt = s.zt; zr = s.g + s.b.get("ridge_h", s.b["h"] + 1.6); red, plum, pale, sand = (tint(c, "mid_membrane") for c in ("#874c3d", "#805d5a", "#d9d2c8", "#c2aa86")); white = rgba(tint("#e9e7e2", "mid_render"), .95); seed = s.b["seed"] % 997
    base, L = r["patch"]; c0 = np.array(P.centroid.coords[0]); U = shapely.unary_union([Polygon(np.array(q) + c0).buffer(0) for q in L]); edge = O.exterior
    def col(v, k):
        d = np.array([edge.distance(Point(q)) for q in v]); n = noise(v[:, 0], v[:, 1], seed, 7)[:, None]; m = noise(v[:, 0], v[:, 1], seed + 5, 2.6)[:, None]
        c = red * (1 - np.clip(.45 + n, 0, 1)) + plum * np.clip(.45 + n, 0, 1) if k else pale * (1 - (w := np.clip(1.1 - d / 2.6, 0, 1)[:, None] * np.clip(.35 + n + m * .5, 0, 1))) + sand * w
        return np.c_[np.clip(c * (1 + .09 * m), 0, 1), np.ones(len(v))]
    ro = ring(O.exterior)
    for a, b in zip(ro, np.roll(ro, -1, 0)): s.geo.quad("mid_render", (*a, zt - 1.0), (*b, zt - 1.0), (*b, zt), (*a, zt), white); s.px.quad("mid_render", (*a, zt - 1.0), (*b, zt - 1.0), (*b, zt), (*a, zt), white)
    s.geo.face("mid_render", O, zt - 1.0, rgba(white[:3] * .75, .5), up=False); s.px.face("mid_render", O, zt - 1.0, rgba(white[:3] * .75), up=False)
    # roof surface: white rim, steep skirt, then a flat crown
    top = lambda x, y: np.array([zt + (zr - zt) * min(1.0, (1 - (1 - min(1.0, edge.distance(Point(a, b)) / 9.0)) ** 2.2)) for a, b in zip(np.atleast_1d(x), np.atleast_1d(y))]); I = O.buffer(-.9, join_style="mitre")
    for q in polys(O.difference(I)): s.geo.face("mid_membrane", q, top, rgba(pale * 1.03), u=s.u)
    for p in grid(I, 2.5, s.u):
        for k, z in ((base != "red", p.intersection(U)), (base == "red", p.difference(U))):
            for q in polys(z):
                if q.area > .02: s.geo.face("mid_membrane", q, top, lambda v, k=k: col(v, k), u=s.u)
    for p in grid(O, 9, s.u): s.px.face("mid_membrane", p, top, rgba(red * .7 + pale * .3 if base == "red" else pale))
    walls = s.shell(P, zt - .9, mat="mid_paint", rgb=lin("#2e2a27")); c = lin("#eceae4"); f1 = s.g + 4.3
    for W in walls:
        W.taken = []; glazed = W.n[0] < -.5
        if W.L < 3: continue
        if glazed: bays(s, W, f1 - 3.9, zt - 1.0, 4.4, c); W.shelf(s.geo, "mid_paint", 0, W.L, f1 - .25, f1 + .1, .5, rgba(c * .9), "ftb")
        else: bays(s, W, f1 + .2, zt - 1.1, 3.2, lin("#4a3a2e"), w=.18, d=.12); bays(s, W, f1 - 3.4, f1 - .3, 3.2, lin("#4a3a2e"), w=.18, d=.12)
    s.finish(walls, .7, .1)


def hall_white(s):
    """service block between the event halls, its roof is full of coolers (they come with the recipe)"""
    walls, z, I, floors, hs = flat_body(s, cell=4.0)
    for W in walls:
        if W.L >= 4: s.openings(W, floors, hs, 1.6, 1.2, 1.1, 5.0, "none", .6, .1)
    s.finish(walls, .92)


def stone_mall(s):
    """shopping centre: beige stone with small square slots, dark glass strips; one part carries the parking deck with the opening of its ramp, the other one the plant (recipe)"""
    deck = s.b["roof"] == "parking_deck"; c0 = np.array(s.P.centroid.coords[0]); H = Polygon(np.array(s.r["hole"]) + c0).buffer(0) if "hole" in s.r else None; mat = "mid_concrete" if deck else "mid_membrane"
    z, I = s.flat(s.P, s.zt, par=1.1, mat=mat, cell=4.5, patches=not deck, hole=H); walls = s.shell(s.P, s.zt); n = s.b["storeys"]; f0 = s.g + .2; hs = (z - .1 - f0) / n; floors = [f0 + hs * i for i in range(n)]; rng = s.rng
    for i, W in enumerate(walls):
        W.taken = []
        if W.L < 4: continue
        glass = (.62, .97) if s.facing(W.n, W.mid) > .1 and W.L > 14 else (.2, .5) if W.L > 9 else (0, 0)
        if glass[1]: bays(s, W, floors[0] + .5, z - .5, 3.0, lin("#3a3d3e"), w=.12, d=.05, t0=W.L * glass[0], t1=W.L * glass[1])
        n = max(1, int(W.L / 3.6)); g = W.L / n
        for k, f in enumerate(floors):
            for j in range(n):
                t = g * (j + .5)
                if not s.free(W, t, f + 1.5) or glass[0] * W.L - 1.5 < t < glass[1] * W.L + 1.5: continue
                for x in (-.8, .8): W.quad(s.geo, "window_dark", t + x - .3, t + x + .3, f + 1.6, f + 2.2, .04, rgba([1, 1, 1], .8))
                if rng.random() < .35: W.quad(s.geo, s.glass(), t - 1.4, t + 1.4, f + .3, f + 1.3, .04, rgba([1, 1, 1], .8)); W.quad(s.px, "window_dark", t - 1.4, t + 1.4, f + .3, f + 1.3, .03, rgba([1, 1, 1]))
    if H is not None:                                                    # ramp: floor below the deck, walls down to it, low wall around it
        H = max(polys(H.intersection(s.roofs[0][0])), key=lambda q: q.area); q = ring(H.exterior); lo = z - 3.2; c = tint("#8f8a84", "mid_concrete"); w = tint("#c6b8a2", "mid_render"); s.geo.face("mid_concrete", H, lo, rgba(c, .7)); s.px.face("mid_concrete", H, lo, rgba(c))
        for a, b in zip(q, np.roll(q, -1, 0)):
            d = (b - a) / np.hypot(*(b - a)); o = np.array([d[1], -d[0]]) * .22; s.geo.quad("mid_render", (*b, lo), (*a, lo), (*a, z + .85), (*b, z + .85), np.array([rgba(w * .7, .55), rgba(w * .7, .55), rgba(w), rgba(w)])); s.px.quad("mid_render", (*b, lo), (*a, lo), (*a, z + .85), (*b, z + .85), rgba(w))
            s.geo.quad("mid_render", (*(a + o), z), (*(b + o), z), (*(b + o), z + .85), (*(a + o), z + .85), rgba(w)); s.geo.quad("mid_render", (*(a + o), z + .85), (*(b + o), z + .85), (*b, z + .85), (*a, z + .85), rgba(w * 1.05))
    s.finish(walls, .92)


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
