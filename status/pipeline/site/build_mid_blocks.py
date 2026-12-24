"""Larger buildings of the neighbourhood: terraced houses, apartment blocks, shops and halls, schools, the football stand. Each function builds one House (build_mid_house.py)."""
import math, zlib

import numpy as np
import shapely
from shapely.geometry import LineString, Point, Polygon, box as sbox

import ground_model as gm
from build_mid_lib import Geo, Roof, Wall, grid, half, lin, noise, polys, rgba, ring, tint, tris
from build_mid_house import DARK, FRAME_W, GREY, HOME, WHITE, House, rot_of, sheet


def flat_body(s, **k):
    """walls and flat roof of a block; returns walls, height of the roof, inner polygon, storeys"""
    z, I = s.flat(s.P, s.zt, mat=s.rmat, **k); walls = s.shell(s.P, s.zt); n = s.b["storeys"]; f0 = s.g + s.r.get("floor", .2); hs = (z - .1 - f0) / n
    for W in walls: W.taken = []
    return walls, z, I, [f0 + hs * i for i in range(n)], hs


def units(s, I, z, n, size=(1.4, 1.2), asset="mid_hvac", seed=0, zone=None):
    """air handling units in rows on a big roof"""
    rng = np.random.default_rng(s.b["seed"] + seed); A = (zone or I).buffer(-1.4); used = []
    if A.is_empty: return
    x0, y0, x1, y1 = A.bounds
    for _ in range(n * 25):
        if len(used) >= n: break
        if used and rng.random() < .75: p = used[int(rng.integers(len(used)))] + s.u * rng.choice([-1, 1]) * 1.75 + np.array([-s.u[1], s.u[0]]) * rng.choice([0, 0, 0, 2.4, -2.4])
        else: p = np.array([rng.uniform(x0, x1), rng.uniform(y0, y1)])
        if A.contains(Point(p)) and all(np.hypot(*(p - q)) > 1.6 for q in used): used.append(p); s.put(asset, p, z, s.ang + rng.choice([0, 180]), 1.0, int(rng.integers(3)))
    return used


def duct(s, pts, z, w=.6, h=.45):
    """sheet metal duct on short legs"""
    for a, b in zip(pts, pts[1:]):
        a, b = np.asarray(a, float), np.asarray(b, float); s.geo.bar((*a, z + .3 + h / 2), (*b, z + .3 + h / 2), w, h, "mid_paint", rgba(GREY * 1.35, .9))


def duplex(s):
    """house of the terraced rows: one roof plane that runs lower over the protruding half, white gable walls above the tiles, loggia with pink panels, dark windows"""
    r, b, rng = s.r, s.b, s.rng; r.setdefault("verge", "parapet"); s.wear = r.get("wear", .12 + .3 * rng.random())
    if b["roof"] == "flat" or "ridge" not in b: return s.villa(1.4, 1.2)
    s.frame = [lin("#4a4038"), FRAME_W, lin("#5b5f62")][int(rng.choice(3, p=[.45, .35, .2]))]; f0 = s.g + .15; n = b["storeys"]; hs = (s.zt - f0) / n; s.roofing = R = s.planes(b["roof"]); hip = b["roof"] == "hip"; s.tiled(s.P, R, "over" if hip else "parapet", over=.4 if hip else r.get("over", .22)); street = s.side(62)
    def tops(p, q): pr = R.profile(p, q); g = -.06 if hip or len(pr) < 3 and abs(pr[0][1] - pr[-1][1]) <= .03 * np.hypot(*(q - p)) else .3; return [(a, z + g) for a, z in pr]
    walls = s.shell(s.P, None, tops)
    if not hip: s.gable_caps(walls, R, up=.3)
    pink = str(rng.choice(["#b39a94", "#b8a49a", "#a98d86", "#c9b8ae"])); shut = lambda: float(rng.choice([0, 0, .3, 1], p=[.62, .16, .12, .1])); front = [W.mid @ street for W in walls if W.n @ street > .7 and W.L > 2]; fm = max(front) if front else 0
    def win(W, t, k, w=1.4, h=1.2, sill=.95):
        z = f0 + hs * k + sill
        if t - w / 2 > .2 and t + w / 2 < W.L - .2 and z + h < min(W.tz(t - w / 2), W.tz(t + w / 2)) - .2 and z > W.gz(t) + .3 and s.free(W, t, z + .5): s.window(W, t - w / 2, t + w / 2, z, z + h, W.lv, "sash", shut())
    for W in walls: W.taken = []
    s.bays(walls, f0, hs)
    for W in walls:
        c = W.n @ street; L = W.L
        if L < 1.5: continue
        if c > .7:                                                       # street
            back = fm - W.mid @ street > .8
            if back or L < 3.4:                                          # recessed half: loggia at the first floor
                d = min(1.5, max(1.0, fm - W.mid @ street - .1)); w = L - .15
                if s.free(W, L / 2, f0 + hs + .5): s.balcony(W, L / 2, w, f0 + hs, d, "solid", W.lv, True, "none", pink)
                win(W, L / 2, 2, 1.2, 1.2) if rng.random() < .6 else (s.window(W, L * .5 - .55, L * .5 + .55, f0 + hs * 2 + .1, f0 + hs * 3 - .35, W.lv, "fixed") if L > 1.8 and s.free(W, L / 2, f0 + hs * 2 + 1) else None); (s.window(W, L * .5 - .9, L * .5 + .9, f0 + .1, f0 + 2.3, W.lv, "door", 0) if s.free(W, L / 2, f0 + 1) else None)
            else:
                win(W, L * .6, 2); win(W, L * .38, 1); win(W, L * .8, 1, .9, .7, 1.35); t = L * .45
                if s.free(W, t, f0 + 1.2, 1):
                    s.door(W, L * .2, f0, W.lv, 1.0, 2.1, canopy=False); s.window(W, L * .42, L * .85, f0 + .3, f0 + 2.2, W.lv, "door", 0)
                    if rng.random() < .55 and s.free(W, t, f0 + 2.8, 1.6): s.awning(W, .1, L - .1, f0 + 2.75, 2.2, W.lv, col=str(rng.choice(["#dcdcd6", "#c4c6c4", "#d6cfc0", "#a9acaa"])), legs=True, fall=.5)
        elif c < -.7:                                                    # garden
            m = 2 if L > 5 else 1
            for k in range(n):
                for j in range(m): win(W, L * (j + .5) / m, k, 1.4 if k else 1.9, 1.2 if k else 1.9, .95 if k else .15)
        elif L > 11: s.openings(W, [f0 + hs * k for k in range(n)], hs, 1.4, 1.25, pitch=2.9, prob=.92, ac=.45)                     # long side of a house that stands across the row
        elif s.free(W, L / 2, f0 + hs * 2) or s.free(W, L * .2, f0 + hs * 2) or s.free(W, L * .8, f0 + hs * 2):       # gable ends that stand free
            pk = max(W.top, key=lambda q: q[1]); sg = 1 if (W.b - W.a) @ street > 0 else -1; a = pk[0] + sg * .5; z = pk[1] - 1.9
            if len(W.top) > 2 and .3 < a < L - .3 and s.free(W, a, z): tri_window(s, W, a, a + sg * 1.35, z, 1.25); win(W, a + sg * 2.4, 2, .6, .6, 1.6)
            for k in range(n - 1):
                if rng.random() < .6: win(W, L * float(rng.choice([.25, .5, .72])), k, .7 if rng.random() < .6 else 1.1, 1.0, 1.1)
            if rng.random() < .5 and W.lv < 2 and L > 4: s.ac(W, L * .4, f0 + hs + .4)
    s.finish(walls, .7)


def tri_window(s, W, t0, t1, z, h):
    """triangular opening under the verge of a gable, upright side at t0"""
    o = .05; g = s.geo; P = W.p; a, b, c = P(t0, o, z), P(t1, o, z), P(t0, o, z + h); f = lambda x, y, q, m, C: g.add(m, np.array([x, y, q] if t1 > t0 else [y, x, q]), (*W.n, 0), None, C, [[0, 1, 2]]); f(a, b, c, "mid_paint", rgba(WHITE)); q = np.sign(t1 - t0) * .09
    f(P(t0 + q, o + .02, z + .09), P(t1 - q * 2.4, o + .02, z + .09), P(t0 + q, o + .02, z + h - .22), "window_dark", rgba([1, 1, 1], .7)); W.taken.append((min(t0, t1), max(t0, t1), z, z + h))


def apartments(s):
    walls, z, I, floors, hs = flat_body(s) if s.b["roof"] == "flat" else (None,) * 5; rng = s.rng
    if walls is None: return s.villa(1.3, 1.2)
    pal = [lin(c) for c in s.r.get("panels", ["#dfe0dd", "#d9d2c4", "#e6e4dc"])]; busy = [d["p"] for d in s.b["roof_details"] if "p" in d]; shops = s.r.get("shops")
    for W in walls:
        lv = W.lv; long = W.L > 9
        if not long: s.openings(W, floors, hs, .9, 1.1, 1.0, 3.6, prob=.8, ac=.25); continue
        n = max(3, round(W.L / 3.4)); g = W.L / n; pat = s.r.get("pattern", "wbws"); f0 = 1 if shops and s.facing(W.n, W.mid) > shops.get("side", -1) else 0
        if f0: shopfronts(s, W, floors[0], hs, shops)
        for i in range(n):
            k = pat[i % len(pat)]; t = g * (i + .5); c = pal[int(rng.integers(len(pal)))]
            if k == "s":                                                 # stair: strip of small windows between the floors
                for f in floors[f0:]: s.window(W, t - .55, t + .55, f + 1.7, f + 2.5, lv, "fixed")
                continue
            if k == "b" and s.level < 2 or k == "b":
                w = min(g - .5, 3.1); d = 1.25
                for j, f in enumerate(floors[f0:]):
                    W.shelf(s.geo, "mid_render", t - w / 2, t + w / 2, f - .15, f + 1.0, d, rgba(c, .95), "ftblr" if lv < 2 else "ftlr"); W.quad(s.px, "mid_render", t - w / 2, t + w / 2, f - .15, f + 1.0, d, rgba(c)); q = rng.random()
                    if q < .5:                                           # closed with white shutters or glass
                        a = rgba(lin("#e4e4df"), .9); W.shelf(s.geo, "mid_paint", t - w / 2 + .03, t + w / 2 - .03, f + 1.0, f + hs - .16, d - .04, a, "flr"); W.quad(s.px, "mid_paint", t - w / 2, t + w / 2, f + 1.0, f + hs - .16, d - .04, a); m = 3
                        for e in range(m):
                            if rng.random() < .45: x0 = t - w / 2 + w * e / m + .06; W.quad(s.geo, "window_dark", x0, x0 + w / m - .12, f + 1.08, f + hs - .3, d, rgba([1, 1, 1], .9))
                    else: W.quad(s.geo, s.glass(), t - w * .36, t + w * .36, f + .05, f + 2.2, .05, rgba([1, 1, 1], .55)); W.quad(s.px, "window_dark", t - w * .36, t + w * .36, f + 1.0, f + 2.2, .04, rgba([1, 1, 1]))
                    if j == len(floors) - f0 - 1: W.shelf(s.geo, "mid_render", t - w / 2, t + w / 2, f + hs - .16, f + hs, d, rgba(W.rgb, .95), "ftb")
                continue
            for j, f in enumerate(floors[f0:]):
                w = 1.3; s.window(W, t - w / 2, t + w / 2, f + .95, f + 2.15, lv)
                if rng.random() < .5 and lv < 2: s.ac(W, t, f + .2)
    c = np.array(s.P.centroid.coords[0]); ends = shapely.affinity.rotate(s.P, -s.ang, origin=s.P.centroid).bounds; l = ends[2] - ends[0]; v = np.array([-s.u[1], s.u[0]]); m = max(1, round(l / 14)); k = rgba(s.wall * .97, .95)
    for i in range(1, m):                                                # low walls between the stairs
        q = c + s.u * l * (i / m - .5); f = LineString([q - v * 40, q + v * 40]).intersection(I)
        if f.geom_type == "LineString" and f.length > 3: a, b = [np.array(x) for x in f.coords]; s.geo.box((*((a + b) / 2), z), (.2, f.length, .55), "mid_render", k, s.ang)
    for i in range(m):                                                   # exits to the roof: small boxes beside the dividing walls
        q = c + s.u * (l * ((i + .5) / m - .5)); q = min((q + s.u * x + v * y for x in np.arange(-5, 5.1, 1) for y in (-2.6, 0, 2.6)), key=lambda p: sum(np.hypot(*(p - b)) < 2.2 for b in busy) + 9 * (not I.contains(Point(p).buffer(1.2)))); s.geo.box((*q, z), (1.5, 1.5, .8), "mid_render", k, s.ang); busy.append(q)
    s.clutter(I, z, max(3, int(s.P.area / 110)), busy); s.finish(walls, .92)


def shopfronts(s, W, z, hs, o):
    """row of shops: dark glass, sign panels, awnings"""
    n = max(2, round(W.L / 5.2)); g = W.L / n; C = [lin(c) for c in ["#8f4a40", "#3f5f7d", "#cfcdc6", "#d8d6cf", "#56625a", "#e2e0da", "#c9b48a", "#d8d6cf"]]
    for i in range(n):
        a, b = g * i + .3, g * (i + 1) - .3; W.quad(s.geo, "mid_paint", a, b, z - .1, z + 2.75, .03, rgba(GREY * .6, .6)); 
        for k in range(3): e = (b - a) / 3; W.quad(s.geo, "window_lit" if s.rng.random() < .3 else "window_dark", a + e * k + .06, a + e * (k + 1) - .06, z + .1, z + 2.6, .07, rgba([1, 1, 1], .7))
        W.quad(s.px, "window_dark", a, b, z, z + 2.6, .04, rgba([1, 1, 1])); c = C[int(s.rng.integers(len(C)))]; W.shelf(s.geo, "mid_paint", a, b, z + 2.8, z + 3.35, .16, rgba(c, .9), "ftblr"); W.quad(s.px, "mid_paint", a, b, z + 2.8, z + 3.35, .16, rgba(c))
        s.awning(W, g * i + .05, g * (i + 1) - .05, z + 2.78, o.get("d", 2.4), W.lv, col=["#dcdad2", "#c9c8c2", "#d8c9b0", "#a9b8c0"][int(s.rng.integers(4))], fall=.45, legs=True)


def commercial(s):
    walls, z, I, floors, hs = flat_body(s); rng = s.rng; glass = s.r.get("strip", .55)
    for W in walls:
        if W.L < 3: continue
        for k, f in enumerate(floors):
            n = max(1, round(W.L / 4.2)); g = W.L / n; h0, h1 = (.35, 2.7) if k == 0 else (.95, min(2.3, hs - .7))
            for i in range(n):
                t = g * (i + .5)
                if rng.random() > .8 or not s.free(W, t, f + 1.2): continue
                w = g * (.8 if k == 0 else .72)
                if W.gz(t) > f + h0 - .1: continue
                s.window(W, t - w / 2, t + w / 2, f + h0, f + h1, W.lv, "fixed")
    units(s, I, z, s.r.get("units", max(3, int(s.P.area / 90)))); s.finish(walls, .92)


def public(s):
    walls, z, I, floors, hs = flat_body(s)
    for W in walls: s.openings(W, floors, hs, 2.2, 1.4, .95, 3.6, "none", .85, .15)
    s.clutter(I, z, max(2, int(s.P.area / 120)), [d["p"] for d in s.b["roof_details"] if "p" in d]); s.finish(walls, .92)


def stadium(s): commercial(s)


KINDS = dict(duplex=duplex, apartments=apartments, commercial=commercial, public=public, stadium=stadium, house1=lambda s: s.villa(1.2, 1.1), house2=lambda s: s.villa(1.4, 1.2), shed=lambda s: s.do_shed(), pergola=lambda s: s.do_pergola())
