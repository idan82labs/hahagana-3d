"""Houses of the neighbourhood: volumes, tiled and flat roofs, windows, balconies, awnings, things on roofs and walls. Used by build_mid.py.

A house is built from its record in objects.json (tier 2) and an optional recipe (build_mid_data.py). Level of detail by distance:
0 = reveals, frames, sills, railings;  1 = flat windows with frames;  2 = windows as single faces.  Walls looking away from our building get one level less.
"""
import math, zlib

import numpy as np
import shapely
from shapely.geometry import LineString, Point, Polygon, box as sbox

import ground_model as gm
from build_mid_data import ROOF
from frames import bearing2b
from build_mid_lib import Geo, Roof, Wall, grid, half, lin, noise, polys, rgba, ring, tint

NEAR, MIDDLE = 190, 245                                                 # limits of the levels of detail, metres from our building
HOME = np.array([35.0, 14.0])                                            # middle of our building: the side of a house that looks here gets the detail
WALLS = dict(stucco_white="#ebeae6", stucco_cream="#dfd7c7", stucco_grey="#bfbbb3", stucco_pink="#d9bfba", stucco_lightblue="#a9c8da", stucco_beige="#d3c8b3", stone_beige="#d6c6a8", corrugated_white="#dededa", corrugated_grey="#a6a9a8", corrugated_red="#b4492f",
             corrugated_green="#6fa56a", wood_dark="#4b382b", metal_white="#e8e8e4", concrete_fair="#b9b5ab", concrete_light="#c6c2b8")
TILES = ["#a2735a", "#9c6d57", "#a87a62", "#966450"]
ROOFS = dict(roof_membrane="#dcd8cd", roof_bitumen="#a3a29f", concrete_light="#bdb8ad", corrugated_white="#dedfdb", corrugated_grey="#a9acab", corrugated_red="#a8452f", corrugated_green="#6fa56a", paver_grey="#c9c2b4", roof_membrane_red="#b4604a", roof_tile_red="#a4614a", roof_tile_dark="#74483a")
WHITE, FRAME_W, GREY, DARK = lin("#eeece6"), lin("#e9e8e4"), lin("#a7a8a6"), lin("#35363a")


def sheet(m): return m.startswith("corrugated") or m.startswith("metal")
def foot(x, y): return min(float(gm.top_z(x + a, y + b)) for a, b in ((0, 0), (.3, 0), (-.3, 0), (0, .3), (0, -.3))) - .32         # height of a post's lower end
def rot_of(n): return round((math.degrees(math.atan2(n[1], n[0])) - 90 + 180) % 360 - 180, 1)


class House:
    solids = None                                                        # STRtree of all buildings, set by build_mid.py: no windows into the neighbour's wall
    solid_list = []

    def __init__(s, b, r=None):
        s.b, s.r = b, dict(r or {}); s.id = b["id"]; s.rng = np.random.default_rng(zlib.crc32(b["id"].encode())); s.geo, s.px = Geo(), Geo(); s.inst = []; s.stat = dict(windows=0); s.roofs, s.rooms = [], []           # (inner outline, height) of the flat roofs, (outline, height) of rooms on them
        s.level = s.r.get("level", 0 if b["dist"] < NEAR else 1 if b["dist"] < MIDDLE else 2); s.P = Polygon(b["poly"]).buffer(0); s.P = max(polys(s.P), key=lambda q: q.area); s.ring = ring(s.P.exterior); s.g = b["ground_dz"]; s.base = b["base_z"]; s.zt = s.g + b["h"]
        w = b["facade"]["wall"]; s.wear = s.r.get("wear", float(np.clip(s.rng.beta(2, 2.6), .08, .95))); s.wmat = "mid_sheet" if sheet(w) else "mid_slabs" if w == "stone_beige" else "mid_wood" if w == "wood_dark" else "mid_concrete" if w.startswith("concrete") else "mid_render"
        c = s.r.get("wall") or WALLS.get(w, "#e4dfd2"); s.wall = tint(c, s.wmat) * (1.0 - .14 * s.wear * s.rng.random()) * (.97 + .05 * s.rng.random()) * (1 + .025 * (s.rng.random(3) - .5)); s.frame = FRAME_W if s.rng.random() < .8 else lin("#6b5a4a") if s.rng.random() < .4 else GREY
        s.shutter = [lin("#e6e5df"), lin("#d9d6cc"), lin("#b9bab6"), lin("#cfc3ab")][int(s.rng.choice(4, p=[.5, .2, .18, .12]))]; s.par = b.get("par", .45 if b["arch"] in ("house1", "house2", "duplex") else .6 if b["arch"] in ("apartments", "commercial", "public") else .1); s.neigh = [k for k, (i, q, z) in enumerate(House.solid_list) if i != s.id and q.distance(s.P) < 1.2]

    # ------------------------------------------------------------ helpers
    def lvl(s, W):
        """detail of a wall: one level less when it looks away from our building"""
        d = HOME - W.mid; c = W.n @ d / max(np.hypot(*d), 1e-6); return min(2, s.level + (c < -.25))
    def facing(s, n, p=None): d = HOME - (np.array(s.P.centroid.coords[0]) if p is None else p); return float(np.asarray(n) @ d / np.hypot(*d))
    def free(s, W, t, z, d=.5):
        """is there air in front of the wall at (t, z)?"""
        p = Point(*W.p(t, d, z)[:2]); return not any(z < House.solid_list[k][2] and House.solid_list[k][1].contains(p) for k in s.neigh)
    def put(s, asset, p, z, rot, scale=1.0, var=0): s.inst.append((asset, [round(float(p[0]), 3), round(float(p[1]), 3), round(float(z), 3), round(float(rot), 1), round(float(scale), 3), int(var)]))
    def glass(s): return "window_lit" if s.rng.random() < .15 else "window_dark"

    # ------------------------------------------------------------ windows
    def window(s, W, s0, s1, z0, z1, lv, kind="sash", shut=None, col=None):
        """opening in the wall with glass, frame, sill and roller shutter. kind: sash, door (glazed door to a balcony or garden), slit, fixed"""
        geo, rng, w, h = s.geo, s.rng, s1 - s0, z1 - z0; s.stat["windows"] += 1; fr = rgba(s.frame, .92); g = s.glass(); wc = rgba(W.rgb * .93, .72); u = .07 if w > .8 else .05
        shut = (float(rng.choice([0, 0, .35, .6, 1.0], p=[.38, .14, .16, .14, .18])) if shut is None else shut) if kind in ("sash", "door") else 0; n = 1 if w < .8 else 2 if w < 2.0 else 3; xs = np.linspace(s0 + u / 2, s1 - u / 2, n + 1)
        if lv == 0:
            W.holes.append((s0, s1, z0, z1)); d = .12; P = W.p; M = W.mat
            geo.quad(M, P(s0, 0, z0), P(s0, -d, z0), P(s0, -d, z1), P(s0, 0, z1), wc); geo.quad(M, P(s1, -d, z0), P(s1, 0, z0), P(s1, 0, z1), P(s1, -d, z1), wc)
            geo.quad(M, P(s0, 0, z1), P(s0, -d, z1), P(s1, -d, z1), P(s1, 0, z1), rgba(W.rgb * .9, .6)); geo.quad("mid_paint", P(s0, -d, z0), P(s0, 0, z0), P(s1, 0, z0), P(s1, -d, z0), rgba(WHITE * .85, .85))
            W.quad(geo, "mid_paint", s0, s1, z0, z1, -d, fr); zs = z1 - h * shut
            if shut < 1:
                for a, b in zip(xs, xs[1:]): W.quad(geo, g, a + u / 2, b - u / 2, z0 + u, zs - (u if shut == 0 else 0), -d + .015, rgba([1, 1, 1], .8))
            if shut > 0: W.quad(geo, "mid_paint", s0, s1, zs, z1, -.045, np.array([[*s.shutter * .8, .85]] * 2 + [[*s.shutter, .7]] * 2)); geo.quad("mid_paint", P(s0, -d, zs), P(s1, -d, zs), P(s1, -.045, zs), P(s0, -.045, zs), rgba(s.shutter * .4, .5))
            if kind == "sash": W.shelf(geo, "mid_paint", s0 - .05, s1 + .05, z0 - .05, z0, .06, rgba(WHITE * (.92 - .2 * s.wear), .95), "ft")
        elif lv == 1:
            W.quad(geo, "mid_paint", s0, s1, z0, z1, .03, fr); zs = z1 - h * shut
            if shut < 1:
                for a, b in zip(xs, xs[1:]): W.quad(geo, g, a + u / 2, b - u / 2, z0 + u, zs - u, .055, rgba([1, 1, 1], .85))
            if shut > 0: W.quad(geo, "mid_paint", s0 - .02, s1 + .02, zs, z1 + .03, .07, rgba(s.shutter, .9))
        else:
            zs = z1 - h * shut
            if shut < 1: W.quad(geo, g, s0, s1, z0, zs, .05, rgba([1, 1, 1], .9))
            if shut > 0: W.quad(geo, "mid_paint", s0, s1, zs, z1, .05, rgba(s.shutter, .9))
        if shut < .9: W.quad(s.px, g, s0, s1, z0, z1 - h * shut, .03, rgba([1, 1, 1], 1))

    def door(s, W, t, z0, lv, w=1.0, h=2.1, col=None, canopy=True):
        """front door with leaf, canopy and a step down to the ground"""
        geo = s.geo; c = lin(col) if col else [lin("#5a4130"), lin("#6d6f70"), lin("#8c8f8f"), lin("#7a5a3c"), lin("#3e4a46")][int(s.rng.integers(5))]; s0, s1 = t - w / 2, t + w / 2; P = W.p
        if lv == 0:
            W.holes.append((s0, s1, z0, z0 + h)); wc = rgba(W.rgb * .9, .65); d = .14; geo.quad(W.mat, P(s0, 0, z0), P(s0, -d, z0), P(s0, -d, z0 + h), P(s0, 0, z0 + h), wc); geo.quad(W.mat, P(s1, -d, z0), P(s1, 0, z0), P(s1, 0, z0 + h), P(s1, -d, z0 + h), wc); geo.quad(W.mat, P(s0, 0, z0 + h), P(s0, -d, z0 + h), P(s1, -d, z0 + h), P(s1, 0, z0 + h), wc)
            W.quad(geo, "mid_paint", s0, s1, z0, z0 + h, -d, rgba(c, .8))
        elif lv == 1: W.quad(geo, "mid_paint", s0, s1, z0, z0 + h, .04, rgba(c, .8))
        else: W.quad(geo, "mid_paint", s0, s1, z0, z0 + h, .05, rgba(c, .8))
        if canopy and lv < 2: W.shelf(geo, "mid_concrete", s0 - .25, s1 + .25, z0 + h + .15, z0 + h + .27, .85, rgba(tint("#cfcabf", "mid_concrete"), .9), "ftblr")
        g = float(W.gz(t))
        if lv < 2 and z0 - g > .08: W.shelf(geo, "mid_concrete", s0 - .3, s1 + .3, g - .3, z0, 1.0, rgba(tint("#b9b4a8", "mid_concrete"), .85), "ftlr"); W.shelf(geo, "mid_concrete", s0 - .3, s1 + .3, g - .3, (z0 + g) / 2, 1.35, rgba(tint("#b9b4a8", "mid_concrete"), .8), "ftlr") if z0 - g > .25 else None

    def ac(s, W, t, z):
        if s.free(W, t, z): s.put("mid_ac", W.p(t, 0, 0)[:2], z, W.rot + s.rng.uniform(-1, 1), 1.0, int(s.rng.integers(3)))

    # ------------------------------------------------------------ balconies, awnings
    def balcony(s, W, t, w, z, d=1.3, kind=None, lv=0, door=True, cover=None, col=None, legs=False, wing=0.0):
        """slab with parapet or railing in front of the wall, glazed door behind; cover: awning | slab | None"""
        geo, P = s.geo, W.p; kind = kind or s.rng.choice(["solid", "bars", "glass"], p=[.6, .3, .1]); s0, s1 = t - w / 2, t + w / 2; c = W.rgb if col is None else tint(col, "mid_render"); cc = rgba(c, .95); slab = .16
        W.shelf(geo, W.mat if W.mat != "mid_sheet" else "mid_render", s0, s1, z - slab, z, d, rgba(c * .95, .9), "ftblr"); h = 1.0
        if door: s.window(W, t - min(w * .36, 1.1), t + min(w * .36, 1.1), z + .02, z + 2.12, lv, "door")
        if kind == "solid":
            e = .1; W.quad(geo, "mid_render", s0, s1, z, z + h, d, cc); geo.quad("mid_render", P(s0, 0, z), P(s0, d, z), P(s0, d, z + h), P(s0, 0, z + h), cc); geo.quad("mid_render", P(s1, d, z), P(s1, 0, z), P(s1, 0, z + h), P(s1, d, z + h), cc)
            if lv < 2:
                k = rgba(c * .8, .55); geo.quad("mid_render", P(s1 - e, d - e, z), P(s0 + e, d - e, z), P(s0 + e, d - e, z + h), P(s1 - e, d - e, z + h), k); geo.quad("mid_render", P(s0 + e, d - e, z), P(s0 + e, 0, z), P(s0 + e, 0, z + h), P(s0 + e, d - e, z + h), k); geo.quad("mid_render", P(s1 - e, 0, z), P(s1 - e, d - e, z), P(s1 - e, d - e, z + h), P(s1 - e, 0, z + h), k)
                q = rgba(np.minimum(c * 1.05, 1)); a, b = z + h, [(s0, 0), (s0, d), (s1, d), (s1, 0), (s1 - e, 0), (s1 - e, d - e), (s0 + e, d - e), (s0 + e, 0)]
                for i, j, k2, l in ((0, 7, 6, 1), (1, 6, 5, 2), (2, 5, 4, 3)): geo.quad("mid_render", *[P(b[m][0], b[m][1], a) for m in (i, j, k2, l)][::-1], q)
        elif kind == "glass":
            for a, b in ((P(s0, d, z + .06), P(s1, d, z + .06)), (P(s0, 0, z + .06), P(s0, d, z + .06)), (P(s1, d, z + .06), P(s1, 0, z + .06))): geo.quad("window_dark", a, b, (*b[:2], z + h), (*a[:2], z + h), rgba([1, 1, 1], 1)); geo.bar((*a[:2], z + h), (*b[:2], z + h), .05, .04, "mid_paint", rgba(GREY))
        else:
            q = rgba(DARK * 1.3 if s.rng.random() < .5 else FRAME_W * .9)
            for (a, b) in (((s0, d), (s1, d)), ((s0, 0), (s0, d)), ((s1, d), (s1, 0))):
                A, B = P(*a, z), P(*b, z); geo.bar((*A[:2], z + h), (*B[:2], z + h), .05, .04, "mid_paint", q, 3); geo.bar((*A[:2], z + .1), (*B[:2], z + .1), .04, .03, "mid_paint", q, 1)
                n = max(1, int(math.dist(A[:2], B[:2]) / (.125 if lv == 0 else .3))); 
                for i in range(n + 1): f = i / n; x, y = A[0] + (B[0] - A[0]) * f, A[1] + (B[1] - A[1]) * f; e = np.array([B[0] - A[0], B[1] - A[1], 0]) / math.dist(A[:2], B[:2]) * (.009 if lv == 0 else .02); m = np.array([x, y, 0]); geo.quad("mid_paint", m - e + (0, 0, z + .1), m + e + (0, 0, z + .1), m + e + (0, 0, z + h), m - e + (0, 0, z + h), q)
        if legs:
            for x in (s0 + .15, s1 - .15): g = float(W.gz(x)) - .3; q = P(x, d - .15, g); geo.box(q, (.25, .25, z - slab - g), "mid_render", rgba(c * .9, .85), W.rot, "xXyY")
        if cover == "awning": s.awning(W, s0 - .1, s1 + .1, z + 2.55, d + .5, lv)
        elif cover == "slab": W.shelf(geo, "mid_render", s0, s1, z + 2.6, z + 2.74, d, cc, "ftblr")
        W.quad(s.px, "mid_render", s0, s1, z - slab, z + (h if kind == "solid" else 0), d, cc); W.shelf(s.px, "mid_render", s0, s1, z - slab, z + (h if kind == "solid" else .02), d, cc, "tlr")

    def balusters(s, W, z, h=.85, off=-.1, col="#dcd9d0"):
        """balustrade of concrete posts along the top of a wall"""
        c = rgba(lin(col), .95); w, g = (.1, .24) if W.lv == 0 else (.17, .42); n = max(2, int(W.L / g)); s.geo.bar(W.p(0, off, z + h - .05), W.p(W.L, off, z + h - .05), .18, .1, "mid_paint", c)
        for i in range(n): x = W.L * (i + .5) / n; W.quad(s.geo, "mid_paint", x - w / 2, x + w / 2, z, z + h - .1, off, c); q, P = w / 2, W.p; s.geo.quad("mid_paint", P(x + q, off - .02, z), P(x - q, off - .02, z), P(x - q, off - .02, z + h - .1), P(x + q, off - .02, z + h - .1), rgba(c[:3] * .85, .8))

    def bay(s, W, t, w, d, z0, z1, col, rows=2):
        """closed balcony in another colour that stands out from the wall, wide windows in front and at the sides"""
        c = tint(col, "mid_render"); W.shelf(s.geo, "mid_render", t - w / 2, t + w / 2, z0, z1, d, rgba(c, .92), "ftblr"); W.shelf(s.px, "mid_render", t - w / 2, t + w / 2, z0, z1, d, rgba(c), "ftblr"); W.taken.append((t - w / 2, t + w / 2, z0, z1)); h = (z1 - z0) / rows; P = W.p
        for i in range(rows):
            a, b, e, f = t - w / 2 + .25, t + w / 2 - .25, z0 + h * i + 1.0, z0 + h * (i + 1) - .35; W.quad(s.geo, "mid_paint", a - .06, b + .06, e - .06, f + .06, d + .02, rgba(FRAME_W, .9)); m = max(1, round((b - a) / 1.1)); g = (b - a) / m
            for j in range(m): W.quad(s.geo, s.glass(), a + g * j + .04, a + g * (j + 1) - .04, e, f, d + .04, rgba([1, 1, 1], .85))
            W.quad(s.px, "window_dark", a, b, e, f, d + .03, rgba([1, 1, 1]))
            for x, q in ((t - w / 2 - .02, 1), (t + w / 2 + .02, -1)):
                if d > .9: s.geo.quad(s.glass(), *[P(x, y, z) for y, z in ((.2, e), (d - .25, e), (d - .25, f), (.2, f))][::q], rgba([1, 1, 1], .8))

    def awning(s, W, s0, s1, z, d, lv=0, mat="mid_sheet", col=None, fall=.32, legs=False):
        """sloping sheet roof fixed to the wall at height z"""
        geo, P = s.geo, W.p; c = rgba(tint(col or str(s.rng.choice(["#dfe0dc", "#e6e4dc", "#cfd1ce", "#b9bdbc"])), mat), .95); e = .05; a, b, k, l = P(s0, d, z - fall), P(s1, d, z - fall), P(s1, 0, z), P(s0, 0, z); L = math.hypot(d, fall); w = s1 - s0
        geo.quad(mat, a, b, k, l, c, [(0, 0), (w, 0), (w, L), (0, L)]); dn = lambda q: (q[0], q[1], q[2] - e); geo.quad(mat, dn(l), dn(k), dn(b), dn(a), rgba(c[:3] * .6, .6), [(0, 0), (w, 0), (w, L), (0, L)]); q = rgba(WHITE * .9, .9); geo.quad("mid_paint", dn(a), dn(b), b, a, q); geo.quad("mid_paint", dn(l), dn(a), a, l, q); geo.quad("mid_paint", dn(b), dn(k), k, b, q)
        if legs:
            for x in ([s0 + .08, s1 - .08] if w < 4 else [s0 + .08, (s0 + s1) / 2, s1 - .08]): g = float(W.gz(x)) - .3; geo.box(P(x, d - .1, g), (.08, .08, z - fall - g - .04), "mid_paint", rgba(GREY, .85), W.rot, "xXyY")
        s.px.quad("mid_sheet", a, b, k, l, c); s.px.quad("mid_sheet", l, k, b, a, rgba(c[:3] * .6, .6))

    # ------------------------------------------------------------ roofs
    def tiled(s, P, roof, verge="over", over=.45, eave=.35, thick=.16, split=None, cols=None, noise_size=2.6):
        """tiles on the planes of `roof` over footprint P. verge: over = tiles run past the gable, parapet = white wall edge above the tiles"""
        geo, lv = s.geo, s.level; O = P.buffer(over, join_style="mitre", mitre_limit=3) if verge == "over" else s.eaves_only(P, roof, over); u0 = np.array([1.0, 0]); cols = list(cols or [s.tile]); seed = zlib.crc32(s.id.encode()) % 9973
        zones = [(O, cols[0])] if split is None else [(half(O, split[0], split[1]), cols[0]), (half(O, split[0], -np.asarray(split[1])), cols[1 % len(cols)])]
        for Z, c in zones:
            for i, q in ((i, q) for z in polys(Z) for i, q in roof.parts(z)):
                o, z0, g, k = roof.pl[i]; u = np.array([g[1], -g[0]]); base = tint(c, "mid_tile")
                def col(v, base=base): f = 1 + .13 * noise(v[:, 0], v[:, 1], seed, 2.2) + .07 * noise(v[:, 0], v[:, 1], seed + 1, 5); w = .5 + .5 * noise(v[:, 0], v[:, 1], seed + 2, 3.1); old = np.array([.9, 1.06, 1.12]); return np.c_[np.clip(base * f[:, None] * (1 + (old - 1) * (w * s.wear)[:, None]), 0, 1), np.ones(len(v))]
                for p in grid(q, 0 if lv == 2 else noise_size, u): geo.face("mid_tile", p, lambda x, y, i=i: roof.one(i, x, y), col, u=u)
                s.px.face("mid_tile", q, lambda x, y, i=i: roof.one(i, x, y), rgba(base), u=u)
        # rim: fascia and gutter, underside
        r = ring(O.exterior); fc = rgba(WHITE * (.9 - .25 * s.wear), .9); dark = rgba(s.wall * .8, .55)
        for a, b in zip(r, np.roll(r, -1, 0)):
            pr = roof.profile(a, b); L = np.hypot(*(b - a)); d = (b - a) / L; n = np.array([d[1], -d[0]]); flat = abs(pr[0][1] - pr[-1][1]) < .02 and len(pr) == 2
            for (s0, z0), (s1, z1) in zip(pr, pr[1:]):
                A, B = a + d * s0, b if s1 == pr[-1][0] else a + d * s1; F, G = A + n * .012, B + n * .012; geo.quad("mid_paint", (*F, z0 - thick), (*G, z1 - thick), (*G, z1 + .02), (*F, z0 + .02), fc); s.px.quad("mid_paint", (*A, z0 - thick), (*B, z1 - thick), (*B, z1), (*A, z0), fc)
            if flat and lv < 2 and L > 1.5: z = pr[0][1]; w = .11; geo.quad("mid_paint", (*(a + n * w), z - .13), (*(b + n * w), z - .13), (*(b + n * w), z - .02), (*(a + n * w), z - .02), rgba(GREY * 1.15, .95)); geo.quad("mid_paint", (*(a + n * w), z - .02), (*(b + n * w), z - .02), (*b, z - .03), (*a, z - .03), rgba(GREY * .5, .7))
        for q in polys(O.difference(P.buffer(-.02))): 
            for i, p in roof.parts(q): geo.face("mid_render", p, lambda x, y, i=i: roof.one(i, x, y) - thick, dark, up=False)
        # ridges and hips
        cap = rgba(tint(cols[0], "mid_tile") * (1.18 if s.rng.random() < .6 else .8), 1); w = .13
        for i in range(len(roof.pl)):
            for j in range(i):
                l = s.crease(roof, i, j, O)
                if l is None: continue
                a, b = l; d = (b - a) / max(np.hypot(*(b - a)), 1e-6); n = np.array([-d[1], d[0]]); za, zb = float(roof.z(*a)), float(roof.z(*b)); up = .075
                for sg in (1, -1):
                    m = n * w * sg; e = lambda p, off: float(min(roof.z(*(p + off)), roof.z(*p))) + .012; A, B, C, D = (*(a + m), e(a, m)), (*(b + m), e(b, m)), (*b, zb + up), (*a, za + up); geo.quad("mid_tile", *((A, B, C, D) if sg < 0 else (B, A, D, C)), cap)
        return O

    def eaves_only(s, P, roof, over):
        """footprint widened only where the roof edge is level (eaves); the gables end flush with the wall"""
        q = [P]
        for a, b in zip(ring(P.exterior), np.roll(ring(P.exterior), -1, 0)):
            pr = roof.profile(a, b); L = np.hypot(*(b - a))
            if L > .3 and len(pr) == 2 and abs(pr[0][1] - pr[1][1]) < .03 * L: d = (b - a) / L; n = np.array([d[1], -d[0]]); q.append(Polygon([a - n * .01, b - n * .01, b + n * over, a + n * over]))
        u = shapely.unary_union(q).buffer(.004, join_style="mitre").buffer(-.004, join_style="mitre"); return max(polys(u), key=lambda p: p.area)

    def crease(s, roof, i, j, O):
        """line in which planes i and j meet, as far as it is a ridge or hip of the roof"""
        (oi, zi, gi, ki), (oj, zj, gj, kj) = roof.pl[i], roof.pl[j]; d = gi * ki - gj * kj; c = zj - zi + oi @ gi * ki - oj @ gj * kj; l = np.hypot(*d)
        if l < 1e-6: return None
        o = d / l * (c / l); t = np.array([-d[1], d[0]]) / l; L = LineString([o - t * 400, o + t * 400]).intersection(O)
        if L.is_empty or L.length < .3: return None
        L = max(getattr(L, "geoms", [L]), key=lambda g: g.length); a, b = np.array(L.coords[0]), np.array(L.coords[-1]); k = np.linspace(0, 1, 41); q = a + (b - a) * k[:, None]; ok = roof.one(i, q[:, 0], q[:, 1]) <= roof.z(q[:, 0], q[:, 1]) + .004
        if ok.sum() < 3: return None
        m = np.flatnonzero(ok); return q[m[0]], q[m[-1]]

    def flat(s, P, zt, par=None, mat="mid_membrane", col=None, lip=.04, tp=.16, cell=2.6, patches=True, hole=None):
        """flat roof behind a parapet: coping, inner face, membrane with stains"""
        geo, lv = s.geo, s.level; par = s.par if par is None else par; zr = zt - par; c = tint(col or s.roof, mat); seed = zlib.crc32(s.id.encode()) % 9973; I = P.buffer(-tp, join_style="mitre", mitre_limit=2.5); I = max(polys(I), key=lambda q: q.area) if polys(I) else P; O = P.buffer(lip, join_style="mitre", mitre_limit=2.5) if lip else P; w = rgba(np.minimum(s.wall * 1.04, 1) * (1 - .22 * s.wear), 1)
        cm = s.wmat if s.wmat != "mid_sheet" else "mid_render"
        for q in polys(O.difference(I)): geo.face(cm, q, zt, w)
        ro, ri = ring(O.exterior), ring(I.exterior)
        if lip:
            for a, b in zip(ro, np.roll(ro, -1, 0)): geo.quad(cm, (*a, zt - .07), (*b, zt - .07), (*b, zt), (*a, zt), rgba(w[:3] * .93, .95))
        dk = rgba(s.wall * .82, .7)
        for a, b in zip(ri, np.roll(ri, -1, 0)): geo.quad(cm, (*b, zr), (*a, zr), (*a, zt), (*b, zt), np.array([dk, dk, w, w]))
        B = I.exterior; s.roofs.append((I, zr)); I = I if hole is None else max(polys(I.difference(hole)), key=lambda q: q.area)
        def tone(v):
            d = np.array([B.distance(Point(p)) for p in v]); f = 1 + .10 * noise(v[:, 0], v[:, 1], seed, 2.4) + .08 * noise(v[:, 0], v[:, 1], seed + 5, 6); e = np.clip(d / .9, 0, 1); k = (1 - (.16 + .3 * s.wear) * (1 - e)) * f; stain = np.clip(noise(v[:, 0], v[:, 1], seed + 9, 3.4) - .15, 0, 1) * s.wear; t = np.array([1, .95, .86]); return np.c_[np.clip(c * k[:, None] * (1 - stain[:, None] * (1 - t * .72)), 0, 1), .72 + .28 * e]
        inner = polys(I.buffer(-.7, join_style="mitre")) if lv < 2 and I.area > 14 else []; zones = [(I, 1.0)]
        if patches and I.area > 45 and s.rng.random() < .6:              # part of the roof painted at another time
            v = s.u if s.rng.random() < .6 else np.array([-s.u[1], s.u[0]]); e = ring(I.exterior) @ v; o = v * (e.min() + (e.max() - e.min()) * s.rng.uniform(.3, .7)); k = np.array([1, .97, .92]) * s.rng.uniform(.74, .92) if s.rng.random() < .75 else np.array([1.06, 1.07, 1.09]); zones = [(half(I, o, v), 1.0), (half(I, o, -v), k)]
        for q in inner + polys(I.difference(shapely.unary_union(inner)) if inner else I):
            for Z, k in zones:
                for r in polys(q.intersection(Z)):
                    for p in grid(r, 0 if lv == 2 else cell, s.u): geo.face(mat, p, zr, (lambda v, k=k: np.clip(tone(v) * np.r_[np.ones(3) * k, 1], 0, 1)), u=s.u)
        if patches and lv < 2 and I.area > 90 and s.rng.random() < .3:   # low divider on the roof
            v = np.array([-s.u[1], s.u[0]]); c0 = np.array(I.centroid.coords[0]) + s.u * s.rng.uniform(-2, 2); l = LineString([c0 - v * 60, c0 + v * 60]).intersection(I)
            if l.geom_type == "LineString" and l.length > 3: a, b = [np.array(q) for q in l.coords]; geo.box((*((a + b) / 2), zr), (.15, l.length, .5), cm, rgba(s.wall * .97, .95), s.ang)
        s.px.face(mat, I, zr, rgba(c), u=s.u)
        for q in polys(P.difference(I)): s.px.face(cm, q, zt, w)
        for a, b in zip(ri, np.roll(ri, -1, 0)): s.px.quad(cm, (*b, zr), (*a, zr), (*a, zt), (*b, zt), dk)
        return zr, I

    # ------------------------------------------------------------ volume with walls
    def shell(s, P, zt, tops=None, base=None, mat=None, rgb=None, cuts=(), skip=(), split=None):
        """walls around footprint P up to zt (or tops(a, b) -> profile). Returns Wall objects; holes are added before finish()"""
        out = []; r = ring(P.exterior)
        for a, b in zip(r, np.roll(r, -1, 0)):
            pts = [a, b]
            if split is not None: o, n = split[0], np.asarray(split[1]); f, g = (a - o) @ n, (b - o) @ n; pts = [a, a + (b - a) * f / (f - g), b] if f * g < -1e-3 else pts
            for p, q in zip(pts, pts[1:]):
                L = np.hypot(*(q - p))
                if L < .06: continue
                W = Wall(p, q, 0, tops(p, q) if tops else [(0, zt), (L, zt)], seed=s.b["seed"]); W.base = min(float(W.g.min()) - .35, s.base + .1) if base is None else base; W.mat = mat or s.wmat; k = 0 if split is None or ((p + q) / 2 - split[0]) @ np.asarray(split[1]) > 0 else 1; W.rgb = (s.wall if rgb is None else rgb[k] if isinstance(rgb, (list, tuple)) else rgb) * (.97 + .06 * s.rng.random()); W.zone = k; W.lv = s.lvl(W); out.append(W)
        return out

    def finish(s, walls, eave_ao=.7, streak=None):
        if "socle" in s.r:                                               # lower storeys of the side that looks to a bearing in another colour: (bearing, from, to, colour)
            q, h0, h1, c = s.r["socle"]; v = s.side(q); c = rgba(lin(c), .92)
            for W in walls:
                if W.n @ v > .7 and W.L > .8: o = polys(sbox(0, min(W.base, s.g) if h0 <= 0 else s.g + h0, W.L, s.g + h1).difference(shapely.unary_union([h if isinstance(h, Polygon) else sbox(h[0], h[2], h[1], h[3]) for h in W.holes]) if W.holes else Polygon())); [W.quad(s.geo, "mid_paint", *(lambda b: (b[0], b[2], b[1], b[3]))(p.bounds), .012, c) for q2 in o for p in ([q2] if q2.area > .97 * sbox(*q2.bounds).area else [k for x0, x1 in zip(sorted({x for x, _ in q2.exterior.coords} | {x for r in q2.interiors for x, _ in r.coords}), sorted({x for x, _ in q2.exterior.coords} | {x for r in q2.interiors for x, _ in r.coords})[1:]) for k in polys(q2.intersection(sbox(x0, -99, x1, 999)))])]
        for W in walls:
            W.build(s.geo, W.mat, W.rgb, dirt=.05 + .24 * s.wear, streak=(.05 + .5 * s.wear ** 1.5) if streak is None else streak, level=W.lv, eave_ao=eave_ao)
            p = [W.p(t, 0, W.base) for t in (0, W.L)]; c = rgba(W.rgb)
            tp = W.top; 
            for (s0, z0), (s1, z1) in zip(tp, tp[1:]): s.px.quad(W.mat, W.p(s0, 0, W.base), W.p(s1, 0, W.base), W.p(s1, 0, z1), W.p(s0, 0, z0), c)

    def openings(s, W, floors, hs, w=1.35, h=1.2, sill=.95, pitch=3.3, ground="mixed", prob=.88, ac=.3, margin=.55, zmax=None):
        """rhythm of windows on a wall: floors = [z of the finished floor], hs = storey height"""
        rng = s.rng; n = int((W.L - 2 * margin + pitch - w) / pitch)
        if n < 1: return
        gap = W.L / n
        for k, z in enumerate(floors):
            for i in range(n):
                t = gap * (i + .5) + rng.uniform(-.12, .12) * (gap - w) * 1.2; ww, hh, sl = w * float(rng.choice([1, 1, .8, 1.15])), h, sill
                if rng.random() > prob: continue
                if rng.random() < .14: ww, hh, sl = .62, .62, 1.55
                door = k == 0 and ground == "mixed" and rng.random() < .3 and abs(z - W.gz(t)) < .5
                if door: ww, hh, sl = 1.7, 2.1, .02
                z0 = z + sl; z1 = z0 + hh
                if z0 < W.gz(t) + .25 and not door: z0 = float(W.gz(t)) + .45; 
                if z1 - z0 < .5 or t - ww / 2 < .25 or t + ww / 2 > W.L - .25 or z1 > float(min(W.tz(t - ww / 2), W.tz(t + ww / 2))) - .2: continue
                if not (s.free(W, t - ww / 2, z0) and s.free(W, t + ww / 2, z0)): continue
                if any(a < t + ww / 2 + .15 and b > t - ww / 2 - .15 and c < z1 + .1 and d > z0 - .1 for a, b, c, d in W.taken): continue
                s.window(W, t - ww / 2, t + ww / 2, z0, z1, W.lv, "door" if door else "sash"); W.taken.append((t - ww / 2, t + ww / 2, z0, z1))
                if rng.random() < ac and ww > 1 and W.lv < 2 and not door: x = t + (ww / 2 + .55) * rng.choice([-1, 1]) if rng.random() < .5 else t; y = z0 - .72 if x == t else z0 + .1; (s.ac(W, x, y) if .5 < x < W.L - .5 and y > W.gz(x) + .6 else None)

    # ------------------------------------------------------------ things on the roof
    def hood(s, c, size, z, h=2.35, door=None):
        """stair box on a flat roof"""
        w = rgba(s.wall * .97, .9); s.geo.box((*c, z), (size[0], size[1], h), s.wmat if s.wmat != "mid_sheet" else "mid_render", w, s.ang, "xXyY"); k = rgba(tint(s.roof, "mid_membrane") * .95); s.geo.box((*c, z + h), (size[0] + .2, size[1] + .2, .14), "mid_membrane", dict(Z=k, x=w, X=w, y=w, Y=w, z=w), s.ang, "xXyYZ"); s.px.box((*c, z), (size[0], size[1], h + .14), "mid_render", w, s.ang)
        a = math.radians(s.ang); f = np.array([math.cos(a), math.sin(a)]); n = np.array([-f[1], f[0]]); sg = 1 if s.facing(n) > 0 else -1; p = np.array(c) + n * sg * (size[1] / 2 + .04); e = f * .42 * -sg
        s.geo.quad("mid_paint", (*(p - e), z + .05), (*(p + e), z + .05), (*(p + e), z + 2.0), (*(p - e), z + 2.0), rgba([.32, .33, .33], .8))

    def clutter(s, I, z, n=None, busy=()):
        """air conditioners, vents, pipes on a flat roof, away from the solar heaters"""
        rng = s.rng; A = I.buffer(-.7); 
        if A.is_empty or s.level > 1: return
        x0, y0, x1, y1 = A.bounds; used = [np.asarray(p) for p in busy]
        def spot(r):
            for _ in range(14):
                p = np.array([rng.uniform(x0, x1), rng.uniform(y0, y1)])
                if A.contains(Point(p)) and all(np.hypot(*(p - q)) > r for q in used): used.append(p); return p
        for _ in range(int(rng.integers(0, 3) + (I.area > 110)) if n is None else n):
            p = spot(1.7)
            if p is not None: s.put("mid_ac", p, z + .12, s.ang + rng.choice([0, 90, 180, 270]) + rng.uniform(-4, 4), 1.0, int(rng.integers(3)))
        for _ in range(int(rng.integers(1, 4))):
            p = spot(.9)
            if p is not None: h = rng.uniform(.4, .8); s.geo.box((*p, z), (.32, .32, h), "mid_render", rgba(s.wall * .85, .85), s.ang)
        if rng.random() < .35:
            p = spot(1.2)
            if p is not None: s.put("mid_dish", p, z, rot_of(np.array([-.35, -.94])) + rng.uniform(-8, 8), rng.uniform(.8, 1.1))

    def blocks(s, I, z, busy):
        """raised parts of a larger flat roof"""
        if I.area < 120 or s.level > 1 or s.r.get("clean"): return
        for _ in range(int(s.rng.integers(0, 3))):
            w, d, h = s.rng.uniform(2.5, 5.5), s.rng.uniform(2.2, 4.5), s.rng.uniform(.35, 1.1); x0, y0, x1, y1 = I.bounds
            for _ in range(20):
                p = np.array([s.rng.uniform(x0, x1), s.rng.uniform(y0, y1)])
                if I.contains(Point(p).buffer(math.hypot(w, d) / 2)) and all(np.hypot(*(p - q)) > math.hypot(w, d) / 2 + 1.3 for q in busy): k = rgba(s.wall * .98, .92); s.geo.box((*p, z), (w, d, h), "mid_render", k, s.ang, "xXyY"); s.geo.box((*p, z), (w, d, h), "mid_membrane", rgba(tint(s.roof, "mid_membrane") * s.rng.uniform(.85, 1.08)), s.ang, "Z"); s.px.box((*p, z), (w, d, h), "mid_render", k, s.ang); busy.append(p); break

    def skirt(s, bearing, w, rise=1.0, col="#906152"):
        """strip of roof tiles along the edge that looks to the bearing"""
        v = s.side(bearing); r = s.ring; c = rgba(tint(col, "mid_tile")); z = s.zt + .02
        for a, b in zip(r, np.roll(r, -1, 0)):
            d = b - a; L = np.hypot(*d); n = np.array([d[1], -d[0]]) / L
            if n @ v < .7 or L < 1: continue
            o, i = n * .35, -n * w; s.geo.quad("mid_tile", (*(a + o), z - .15), (*(b + o), z - .15), (*(b + i), z + rise), (*(a + i), z + rise), c); s.geo.quad("mid_render", (*(b + i), z - .5), (*(a + i), z - .5), (*(a + i), z + rise), (*(b + i), z + rise), rgba(s.wall)); e = rgba(s.wall * .95); s.geo.add("mid_render", [(*(a + i), z - .3), (*(a + o), z - .15), (*(a + i), z + rise)], (*(-d / L), 0), None, e, [[0, 1, 2]]); s.geo.add("mid_render", [(*(b + o), z - .15), (*(b + i), z - .3), (*(b + i), z + rise)], (*(d / L), 0), None, e, [[0, 1, 2]]); s.px.quad("mid_tile", (*(a + o), z), (*(b + o), z), (*(b + i), z + rise), (*(a + i), z + rise), c)

    def solar(s):
        """water heaters and collectors of the survey, small roofs of the recipe"""
        for e in s.r.get("extras", ()): s.extra(*e)
        for d in s.b["roof_details"]:
            if d["kind"] == "solar_boiler":
                if hasattr(s, "roofing"): s.on_tiles(d)
                else: s.put(f"mid_boiler_{2 if d.get('collectors', 1) > 1 else 1}", d["p"], next((z for q, z in s.rooms if q.contains(Point(d["p"]))), s.roof_at(d["p"])[1] if s.roofs else d["z"]), d["rot"], 1.0, int(s.rng.integers(3)))
            elif d["kind"] == "solar": s.field(d)
    def on_tiles(s, d):
        """collectors lying on the tiles, the white tank stands above them"""
        p = np.array(d["p"], float); R = s.roofing; i = int(np.argmin([R.one(k, *p) for k in range(len(R.pl))])); o, z0, g, k = R.pl[i]; u = np.array([-g[1], g[0]]); n = max(1, d.get("collectors", 1)); c = 1 / math.sqrt(1 + k * k); h = .98 * c; q = p - g * .35
        for j in range(n):
            m = q + u * ((j - (n - 1) / 2) * 1.08); K = lambda a, b, e: (*(m + u * a + g * b), float(R.one(i, *(m + g * b))) + e); a, b = .5, h; f = rgba(GREY * 1.1)
            s.geo.quad("mid_paint", K(a, -b, .17), K(a, b, .17), K(-a, b, .17), K(-a, -b, .17), f); s.geo.quad("window_dark", K(a - .05, -b + .05, .178), K(a - .05, b - .05, .178), K(-a + .05, b - .05, .178), K(-a + .05, -b + .05, .178), rgba([1, 1, 1]))
            for A, B in (((a, -b), (a, b)), ((a, b), (-a, b)), ((-a, b), (-a, -b)), ((-a, -b), (a, -b))): s.geo.quad("mid_paint", K(*A, .04), K(*B, .04), K(*B, .17), K(*A, .17), f)
        t = q + g * (h + .42); t = t if s.P.contains(Point(t)) else p; s.put("mid_tank", t, float(R.z(*t)), d["rot"], 1.0, int(s.rng.integers(3)))

    def field(s, d):
        """photovoltaic field: rows of tilted modules on a flat roof, or modules flush with the tiles"""
        P = Polygon(d["poly"]).buffer(0); a = math.radians(d["face_rot"] + 90); f = np.array([math.cos(a), math.sin(a)]); u = np.array([-f[1], f[0]]); tilt = math.radians(d.get("tilt") or 0); c = np.array(P.centroid.coords[0]); q = ring(P.exterior) - c; x, y = q @ u, q @ -f
        if hasattr(s, "roofing"):                                         # flush with the roof
            for i, p in s.roofing.parts(P): o, z, g, k = s.roofing.pl[i]; s.geo.face("solar_panel", p, lambda X, Y, i=i: s.roofing.one(i, X, Y) + .1, rgba([1, 1, 1]), u=(g[1], -g[0])); s.px.face("solar_panel", p, lambda X, Y, i=i: s.roofing.one(i, X, Y) + .1, rgba([1, 1, 1]))
            return
        m = 1.72; dep = m * math.cos(tilt) + .55; n = max(1, int((y.max() - y.min()) / dep)); st = (y.max() - y.min()) / n
        for i in range(n):
            y0 = y.min() + st * (i + .5) - m * math.cos(tilt) / 2; W = LineString([c + u * 50 - f * (y0 + m / 2), c - u * 50 - f * (y0 + m / 2)]).intersection(P)
            if W.is_empty or W.length < 1: continue
            t = [(np.array(k) - c) @ u for k in W.coords]; x0, x1 = min(t), max(t); nm = max(1, int((x1 - x0) / 1.148)); x1 = x0 + nm * 1.148; z0 = d["z"] + .18; z1 = z0 + m * math.sin(tilt); K = lambda a, b, z: (*(c + u * a - f * b), z); y1 = y0 + m * math.cos(tilt)
            s.geo.quad("solar_panel", K(x1, y0, z0), K(x0, y0, z0), K(x0, y1, z1), K(x1, y1, z1), rgba([1, 1, 1]), [(0, 0), (nm * 1.148, 0), (nm * 1.148, 1.722), (0, 1.722)]); s.geo.quad("mid_paint", K(x0, y1, z0 - .18), K(x1, y1, z0 - .18), K(x1, y1, z1 - .02), K(x0, y1, z1 - .02), rgba(GREY * .55, .7)); s.px.quad("solar_panel", K(x1, y0, z0), K(x0, y0, z0), K(x0, y1, z1), K(x1, y1, z1), rgba([1, 1, 1]))

    def spot(s, e):
        """rectangle of a recipe line (kind, dx, dy, w, d, rot …) in frame B"""
        c = np.array(s.P.centroid.coords[0]) + e[1:3]; a = math.radians(s.ang if e[5] is None else e[5]); u, v = np.array([math.cos(a), math.sin(a)]), np.array([-math.sin(a), math.cos(a)]); return Polygon([c + u * x * e[3] / 2 + v * y * e[4] / 2 for x, y in ((-1, -1), (1, -1), (1, 1), (-1, 1))])

    def taken(s):
        """places on the roof that the recipe has already given away"""
        return [np.array(p) for e in s.r.get("extras", ()) if e[-1] == "r" and e[0] != "zone" for q in [s.spot(e).buffer(.3)] for p in (lambda b: [(x, y) for x in np.arange(b[0], b[2] + .1, 1.4) for y in np.arange(b[1], b[3] + .1, 1.4) if q.contains(Point(x, y))])(q.bounds)]

    def roof_at(s, c):
        for I, z in s.roofs:
            if I.contains(Point(c)): return I, z
        return s.roofs[0] if s.roofs else (s.P, s.zt)

    def room(s, c, w, d, rot, z, h, col, windows=True):
        """upper storey or stair room on a flat roof: rendered walls, parapet, a window or door on every long side"""
        a = math.radians(rot); u, v = np.array([math.cos(a), math.sin(a)]), np.array([-math.sin(a), math.cos(a)]); geo = s.geo; k = tint(col, "mid_render"); w1, w0 = rgba(k, 1), rgba(k * .86, .78); m = "mid_render"; K = lambda x, y, q: (*(c + u * x + v * y), q); X, Y = w / 2, d / 2; C = [(-X, -Y), (X, -Y), (X, Y), (-X, Y)]; t = .13; i = [(math.copysign(X - t, x), math.copysign(Y - t, y)) for x, y in C]; r = z + h - .22
        for (p, q), (pi, qi) in zip(zip(C, C[1:] + C[:1]), zip(i, i[1:] + i[:1])):
            geo.quad(m, K(*p, z), K(*q, z), K(*q, z + h), K(*p, z + h), np.array([w0, w0, w1, w1])); geo.quad(m, K(*p, z + h), K(*q, z + h), K(*qi, z + h), K(*pi, z + h), w1); geo.quad(m, K(*qi, r), K(*pi, r), K(*pi, z + h), K(*qi, z + h), w0)
            e = np.subtract(q, p); L = float(np.hypot(*e)); n = u * e[1] / L - v * e[0] / L; f = s.facing(n)
            if not windows or h < 2 or L < 2.4 or f < -.35: continue
            door = f > .5 and L > 3; ww, wh, sill = (1.5, 2.05, .05) if door else (1.1, 1.0, 1.0); g = np.array(p) + e / L * L * s.rng.uniform(.38, .62); o = np.array([e[1], -e[0]]) / L; q0, q1 = g - e / L * ww / 2, g + e / L * ww / 2
            geo.quad("mid_paint", K(*(q0 - e / L * .06 + o * .02), z + sill - .05), K(*(q1 + e / L * .06 + o * .02), z + sill - .05), K(*(q1 + e / L * .06 + o * .02), z + sill + wh + .05), K(*(q0 - e / L * .06 + o * .02), z + sill + wh + .05), rgba(FRAME_W)); geo.quad(s.glass(), K(*(q0 + o * .035), z + sill), K(*(q1 + o * .035), z + sill), K(*(q1 + o * .035), z + sill + wh), K(*(q0 + o * .035), z + sill + wh), rgba([1, 1, 1], .8)); s.px.quad("window_dark", K(*(q0 + o * .03), z + sill), K(*(q1 + o * .03), z + sill), K(*(q1 + o * .03), z + sill + wh), K(*(q0 + o * .03), z + sill + wh), rgba([1, 1, 1]))
        geo.quad("mid_membrane", *[K(*q, r) for q in i], rgba(tint(col, "mid_membrane") * .92, .95), [(p[0], p[1]) for p in i]); s.px.box((*c, z), (w, d, h), m, w1, rot); s.rooms.append((Polygon([c + u * x + v * y for x, y in C]), r))

    def extra(s, kind, dx, dy, w, d, rot=0.0, h=2.6, col="#dfe0dc", z=None):
        """small roofs, tents and roof furniture of the recipes, placed from the middle of the house; z = above the ground of the house, "r" = on its flat roof.
        garden: sail (tent on four posts), sail2 (two colours), tarp (sagging), sheet (corrugated), box, pool; roof: zone (other colour), room, units (coolers), crate, duct, frame, tub, junk"""
        rot = s.ang if rot is None else rot; c = np.array(s.P.centroid.coords[0]) + (dx, dy); a = math.radians(rot); u, v = np.array([math.cos(a), math.sin(a)]), np.array([-math.sin(a), math.cos(a)]); I, zr = s.roof_at(c) if z == "r" else (None, 0); g = float(gm.top_z(*c)) if z is None else zr if z == "r" else s.g + z; K = lambda x, y, q: (*(c + u * x * w / 2 + v * y * d / 2), q); C = [(-1, -1), (1, -1), (1, 1), (-1, 1)]; geo = s.geo; m = "mid_paint"; k = lin(col) if len(col) > 2 else None; T = g + h; rng = s.rng
        if kind == "zone":
            c0 = tint(col, "mid_membrane"); sd = int(rng.integers(999)); tone = lambda q: np.c_[np.clip(c0 * (1 + .12 * noise(q[:, 0], q[:, 1], sd, 2.2) + .08 * noise(q[:, 0], q[:, 1], sd + 3, 6))[:, None], 0, 1), np.full(len(q), .95)]; R = Polygon([K(x, y, 0)[:2] for x, y in C]).intersection(I.buffer(-.02))
            for q in polys(R):
                for p in grid(q, 0 if s.level == 2 else 2.8, u): geo.face("mid_membrane", p, zr + .015, tone, u=u)
                s.px.face("mid_membrane", q, zr + .015, rgba(c0), u=u)
            return
        if kind == "stripes":                                            # rows of slabs with dark joints
            n = max(2, int(d / 1.15)); J = I.buffer(-.1)
            for i in range(n):
                y = -1 + 2 * (i + .5) / n; f = LineString([K(-1, y, 0)[:2], K(1, y, 0)[:2]]).intersection(J)
                for q in getattr(f, "geoms", [f]):
                    if q.length > 1: A, B = [np.array(x) for x in q.coords]; o = v * .2; geo.quad("mid_paint", (*(A - o), zr + .02), (*(B - o), zr + .02), (*(B + o), zr + .02), (*(A + o), zr + .02), rgba(k * rng.uniform(.85, 1.15), .9))
            return
        if kind == "room": s.room(c, w, d, rot, g, h, col); return
        if kind == "units":
            nx, ny = max(1, round(w / 1.27)), max(1, round(d / 1.12)); sc = min(w / nx / 1.25, d / ny / 1.08)
            for i in range(nx):
                for j in range(ny): s.put("mid_hvac", c + u * w * ((i + .5) / nx - .5) + v * d * ((j + .5) / ny - .5), g, rot, sc, int(rng.integers(3)))
            s.px.box((*c, g), (w, d, 1.2 * sc), "mid_paint", rgba(GREY), rot); return
        if kind == "crate": geo.box((*c, g), (w, d, h), "mid_paint", dict(x=rgba(k * .8, .85), X=rgba(k * .85, .85), y=rgba(k * .8, .85), Y=rgba(k * .9, .85), Z=rgba(k)), rot, "xXyYZ"); s.px.box((*c, g), (w, d, h), "mid_paint", rgba(k), rot); return
        if kind == "duct": geo.bar(K(-1, 0, g + .3 + h / 2), K(1, 0, g + .3 + h / 2), d, h, "mid_paint", rgba(k, .92)); [geo.box((*K(x, 0, 0)[:2], g), (.12, d * .8, .32), "mid_paint", rgba(GREY * .6, .7), rot, "xXyY") for x in (-.8, 0, .8)]; s.px.box((*c, g + .3), (w, d, h), "mid_paint", rgba(k), rot); return
        if kind == "frame":
            q = rgba(k)
            for x, y in C + [(0, -1), (0, 1)]: geo.box((*K(x, y, 0)[:2], g), (.16, .16, h), "mid_paint", q, rot, "xXyY")
            for A, B in [((-1, -1), (1, -1)), ((1, -1), (1, 1)), ((1, 1), (-1, 1)), ((-1, 1), (-1, -1)), ((0, -1), (0, 1)), ((-1, 0), (1, 0)), ((-.5, -1), (-.5, 1)), ((.5, -1), (.5, 1))]: geo.bar(K(*A, T), K(*B, T), .2, .26, "mid_paint", q)
            return
        if kind == "tub":
            n = 10; R = [K(math.cos(2 * math.pi * i / n), math.sin(2 * math.pi * i / n), 0)[:2] for i in range(n)]
            for A, B in zip(R, R[1:] + R[:1]): geo.quad(m, (*A, g), (*B, g), (*B, T), (*A, T), rgba(k, .8))
            geo.face(m, Polygon(R), T, rgba(k * 1.6)); s.px.box((*c, g), (w * .85, d * .85, h), m, rgba(k), rot); return
        if kind == "junk":
            for _ in range(54):
                x, y = rng.uniform(-1, 1, 2); q = K(x, y, 0)[:2]
                if I is not None and not I.buffer(-.3).contains(Point(q)): continue
                b = rng.uniform(.25, 1.3, 2); f = lin(str(rng.choice(["#a8a29a", "#8d857a", "#c9c6bf", "#6f655a", "#7a4f3a", "#4d5f78", "#b9a78c", "#5d5a55", "#d8d6d0"]))); geo.box((*q, g), (b[0], b[1], rng.uniform(.12, h)), m, rgba(f, .85), rng.uniform(0, 180), "xXyYZ")
            s.px.box((*c, g), (w * .7, d * .7, h * .35), m, rgba(k), rot); return
        if kind == "box": geo.box((*c, g - (.3 if z is None else 0)), (w, d, h + (.3 if z is None else 0)), "mid_render", rgba(tint(col, "mid_render"), .95), rot); s.px.box((*c, g), (w, d, h), "mid_render", rgba(tint(col, "mid_render")), rot); return
        if kind == "pool": geo.box((*c, g - .3), (w + .8, d + .8, .36), "mid_concrete", rgba(tint("#d8d2c4", "mid_concrete")), rot, "xXyYZ"); geo.box((*c, g), (w, d, .09), "mid_paint", rgba(k), rot, "Z"); return
        two = kind == "sail2"; kind = "sail" if two else kind
        if kind == "sheet": m = "mid_sheet"; k = tint(col, m)
        n = 4 if kind == "tarp" else 1; f = lambda x, y: {"sail": T, "sheet": T + .12 * y, "tarp": T - .28 * (1 - x * x) * (1 - y * y) + .12 * x * y}[kind]
        if kind == "sail":
            top = (*c, T + min(w, d) * .22)
            for j, ((x0, y0), (x1, y1)) in enumerate(zip(C, C[1:] + C[:1])): sh = rgba((lin("#4b3f86") if two and j % 2 else k) * (1.0 if y0 + y1 < 0 else .88)); A, B = K(x0, y0, T), K(x1, y1, T); nn = np.cross(np.subtract(B, A), np.subtract(top, A)); geo.add("mid_paint", [A, B, top], nn / np.linalg.norm(nn), None, sh, [[0, 1, 2]]); geo.add("mid_paint", [B, A, top], -nn / np.linalg.norm(nn), None, rgba(sh[:3] * .55, .7), [[0, 1, 2]]); geo.quad("mid_paint", (*A[:2], T - .3), (*B[:2], T - .3), B, A, sh)
        else:
            q = np.linspace(-1, 1, n + 1)
            for x0, x1 in zip(q, q[1:]):
                for y0, y1 in zip(q, q[1:]):
                    P4 = [K(x, y, f(x, y)) for x, y in ((x0, y0), (x1, y0), (x1, y1), (x0, y1))]; e = rgba(k * (.93 + .1 * rng.random()) if n > 1 else k); uv = [(x0 * w / 2, y0 * d / 2), (x1 * w / 2, y0 * d / 2), (x1 * w / 2, y1 * d / 2), (x0 * w / 2, y1 * d / 2)]; geo.quad(m, *P4, e, uv); geo.quad(m, *[(p[0], p[1], p[2] - .03) for p in P4[::-1]], rgba(k * .5, .6), uv[::-1])
        s.px.quad("mid_paint", *[K(x, y, T) for x, y in C], rgba(lin(col))); s.px.quad("mid_paint", *[K(x, y, T - .03) for x, y in C[::-1]], rgba(lin(col) * .5))
        for x, y in C:
            p = K(x * .96, y * .96, 0); g0 = foot(p[0], p[1]) if z is None else g
            if f(x, y) - .04 - g0 > .1: geo.box((p[0], p[1], g0), (.08, .08, f(x, y) - .04 - g0), "mid_paint", rgba(GREY * .8, .85), rot, "xXyY")

    # ------------------------------------------------------------ whole houses
    def axis(s, bearing=None):
        q = s.P.minimum_rotated_rectangle; c = np.array(q.exterior.coords[:-1]); e = [c[1] - c[0], c[2] - c[1]]; u = max(e, key=lambda v: np.hypot(*v)); u = u / np.hypot(*u); s.u = u if u[0] >= 0 else -u; s.ang = math.degrees(math.atan2(s.u[1], s.u[0])); return s.u

    def planes(s, form):
        """roof planes from ridge line, eaves and ridge height of the record"""
        b = s.b; q = s.ring; r0, r1 = [np.array(p, float) for p in s.r.get("ridge", b["ridge"])]; u = (r1 - r0) / max(np.hypot(*(r1 - r0)), 1e-6)
        if "ridge" in s.r and s.r["ridge"] is None: pass
        v = np.array([-u[1], u[0]]); c = (r0 + r1) / 2; zr, ze = s.g + b["ridge_h"], s.g + b["h"]; d = (q - c) @ v; t = (q - c) @ u; pl = [(c, zr, -v, (zr - ze) / max(d.max(), .5)), (c, zr, v, (zr - ze) / max(-d.min(), .5))]
        if form == "hip": m = np.hypot(*(r1 - r0)) / 2; pl += [(c + u * m, zr, -u, (zr - ze) / max(t.max() - m, .5)), (c - u * m, zr, u, (zr - ze) / max(-t.min() - m, .5))]
        s.ridge_u, s.ridge_c = u, c; return Roof(pl)

    def prepare(s):
        if s.r.get("pipes"): s.zt -= .6; s.par = .3                      # balustrade instead of a high parapet
        s.axis(); m = s.b["roof_mat"]; c = ROOFS.get(m, "#d8d4ca"); s.tile = s.r.get("tile") or ROOF.get(s.id) or (str(s.rng.choice(TILES)) if m == "roof_tile_red" else c); s.roof = s.r.get("roof") or ROOF.get(s.id) or c; s.rmat = s.r.get("rmat") or ("mid_sheet" if sheet(m) else "mid_bitumen" if m == "roof_bitumen" else "mid_concrete" if m == "concrete_light" else "mid_membrane"); return s

    def side(s, bearing):
        """unit vector in frame B of a compass bearing"""
        return np.array(bearing2b(bearing))

    def cut(s, P, bearing, frac):
        """polygon -> (part towards the bearing with this share of the depth, the rest, point and normal of the cut)"""
        n = s.side(bearing); e = [s.u, np.array([-s.u[1], s.u[0]])]; n = max([v * k for v in e for k in (1, -1)], key=lambda v: v @ n); q = ring(P.exterior) @ n; o = n * (q.max() - (q.max() - q.min()) * frac); f = lambda g: max(polys(g), key=lambda k: k.area); return f(half(P, o, n)), f(half(P, o, -n)), o, n

    def villa(s, w, h):
        b, r, rng = s.b, s.r, s.rng; form = r.get("form", b["roof"]); n = r.get("storeys", b["storeys"]); floor0 = s.g + r.get("floor", .15); tiled = form in ("gable", "hip") and "ridge" in b
        if not tiled: return s.villa_flat(w, h, n, floor0)
        top = s.zt; hs = (top - floor0) / n; floors = [floor0 + hs * k for k in range(n)]; split = None; verge = r.get("verge", "over" if form == "hip" or rng.random() < .75 else "parapet")
        if verge == "over":                                              # the surveyed outline is that of the roof: the walls stand further in
            q = polys(s.P.buffer(-r.get("over", .4), join_style="mitre")); s.P = max(q, key=lambda k: k.area) if q else s.P; s.ring = ring(s.P.exterior)
        low = []; step = None
        if "terrace" in r:                                               # ground floor that stands out towards a bearing, with a terrace and a balustrade on it
            tr = r["terrace"]; lo, hi, o, k = s.cut(s.P, tr["to"], tr["part"]); step = (o, k, s.g + tr["h"]); s.flat(lo, step[2], .1, "mid_slabs", tr.get("col", "#b3a690"), patches=False); low = [W for W in s.shell(lo, step[2]) if W.n @ k > -.99 or abs((W.a - o) @ k) > .02]; s.P = hi; s.ring = ring(hi.exterior)
            for W in low: s.balusters(W, step[2])
        s.roofing = R = s.planes(form); cols = [s.tile]; rgb = None
        if "halves" in r:                                                # (bearing, tiles there, tiles of the other half, wall there, wall of the other half)
            k = r["halves"]; v = s.side(k[0]); u = s.ridge_u * (1 if s.ridge_u @ v > 0 else -1); split = (s.ridge_c + u * r.get("split_at", 0.0), u); cols = [k[1], k[2]]; rgb = [tint(c, s.wmat) * (1 - .1 * s.wear) for c in k[3:5]] if len(k) > 4 else None
        s.tiled(s.P, R, verge, over=r.get("over", .4 if verge == "over" else .22), split=split, cols=cols); up = .28
        def tops(p, q): pr = R.profile(p, q); g = up if verge == "parapet" and (len(pr) > 2 or abs(pr[0][1] - pr[-1][1]) > .03 * np.hypot(*(q - p))) else -.06; return [(a, z + g) for a, z in pr]
        walls = s.shell(s.P, None, tops, split=split, rgb=rgb)
        if verge == "parapet": s.gable_caps(walls, R)
        if step:
            for W in walls:
                if W.n @ step[1] > .99: W.g = np.full(len(W.g), step[2]); W.base = step[2] - .1
        for W in walls + low: W.taken = []
        s.dress(walls + low, floors, hs, w, h); s.finish(walls + low, .62)

    def villa_flat(s, w, h, n, floor0):
        """flat roofs; recipe step = dict(to = bearing, part = share, h = parapet above the ground, n = storeys) lowers one side of the house"""
        r, rng = s.r, s.rng; st = r.get("step"); bodies = [(s.P, s.zt, n, None)]; walls = []; busy = [d["p"] for d in s.b["roof_details"] if "p" in d]; rm = s.rmat
        if st: lo, hi, o, k = s.cut(s.P, st["to"], st["part"]); bodies = [(hi, s.zt, n, (o, k, s.g + st["h"] - st.get("par", s.par))), (lo, s.g + st["h"], st.get("n", 1), (o, -k, None))]
        for i, (P, zt, m, c) in enumerate(bodies):
            z, I = s.flat(P, zt, st.get("par") if st and i else None, mat=st.get("mat", rm) if st and i else rm, col=st.get("col") if st and i else None); hs = (zt - (s.par if not (st and i) else st.get("par", s.par)) - floor0) / m; W = s.shell(P, zt)
            for q in list(W):
                if c and q.n @ c[1] > .99 and abs((q.a - c[0]) @ c[1]) < .02:
                    if c[2] is None: W.remove(q)                         # the lower part leans against the higher one
                    else: q.g = np.full(len(q.g), c[2]); q.base = c[2] - .1
            for q in W:
                q.taken = []; (s.balusters(q, zt, .65) if r.get("pipes") and i == 0 else None)
                if "band" in r and i == 0: q.quad(s.geo, "mid_paint", 0, q.L, zt - r["band"][0], zt - .06, .03, rgba(lin(r["band"][1]), .95)); q.taken.append((0, q.L, zt - r["band"][0], zt))
            if i == 0 and r.get("hood", False):
                q = np.array(P.centroid.coords[0]) + s.u * rng.uniform(-.2, .2) * math.sqrt(P.area)
                if all(np.hypot(*(q - p)) > 2.6 for p in busy) and I.contains(Point(q).buffer(1.9)): s.hood(q, (2.5, 3.0), z); busy.append(q)
            if i == 0: busy += s.taken(); s.blocks(I, z, busy); (s.skirt(*r["skirt"]) if "skirt" in r else None)
            if i == 0 or not r.get("clean"): s.clutter(I, z, r.get("acs") if i == 0 else 0, busy)
            s.dress(W, [floor0 + hs * k for k in range(m)], hs, w, h, main=i == 0); walls += W
        s.finish(walls, .92)

    def bays(s, walls, z0, hs):
        """closed balconies of the recipe: wall = bearing, t = place along the wall 0..1, w, d, floors = (first, number)"""
        for q in s.r.get("bays", ()):
            W = s.wall_to(walls, q["wall"])
            if W is not None: f, m = q.get("floors", (1, 2)); w = min(q["w"], W.L); s.bay(W, float(np.clip(q["t"] * W.L, w / 2, W.L - w / 2)), w, q["d"], z0 + hs * f - .15, z0 + hs * (f + m) - .15, q["col"], m)

    def dress(s, walls, floors, hs, w, h, main=True):
        """doors, balconies, windows and wall units of a villa"""
        (s.bays(walls, floors[0], hs) if main else None); r, rng = s.r, s.rng; big = [W for W in walls if W.L > 3.2 and s.free(W, W.L / 2, floors[0] + 1)]
        if not big: return
        seen = sorted(big, key=lambda W: -(s.facing(W.n, W.mid) + .04 * W.L)); D = r.get("door", 1)
        if D and main:
            W = seen[int(rng.integers(min(2, len(seen))))]; t = float(np.clip(W.L * rng.uniform(.2, .8), .9, W.L - .9)); g = float(W.gz(t)); z = floors[0] if abs(floors[0] - g) < 1.0 else g + .1
            if z + 2.3 < W.tz(t): s.door(W, t, z, W.lv); W.taken.append((t - .8, t + .8, z - .2, z + 2.4))
        for spec in [] if not main else r.get("balconies", None) if r.get("balconies") is not None else ([dict()] if len(floors) > 1 and rng.random() < .6 else []):
            W = spec.get("wall") and s.wall_to(walls, spec["wall"]) or seen[0]; wd = min(spec.get("w", rng.uniform(2.6, 4.2)), W.L - .4); t = float(np.clip(spec.get("t", rng.uniform(.3, .7)) * W.L, wd / 2 + .15, W.L - wd / 2 - .15)); z = floors[spec.get("floor", 1)]
            if s.free(W, t, z, 1.2): s.balcony(W, t, wd, z, spec.get("d", 1.35), spec.get("kind"), W.lv, True, spec.get("cover", rng.choice(["awning", "none"], p=[.45, .55])), spec.get("col"), spec.get("legs", rng.random() < .25)); W.taken.append((t - wd / 2, t + wd / 2, z - .3, z + 2.75)); W.taken.append((t - wd / 2, t + wd / 2, z - .3, z + 2.75))
        for spec in [] if not main else r.get("awnings", None) if r.get("awnings") is not None else ([dict()] if rng.random() < .4 and s.level < 2 else []):
            W = spec.get("wall") and s.wall_to(walls, spec["wall"]) or seen[int(rng.integers(min(2, len(seen))))]; wd = min(spec.get("w", rng.uniform(2.4, 5)), W.L - .2); t = float(np.clip(spec.get("t", rng.uniform(.3, .7)) * W.L, wd / 2, W.L - wd / 2)); z = floors[spec.get("floor", 0)] + spec.get("z", 2.55)
            if s.free(W, t, z, 1.5) and z < W.tz(t) + .1: s.awning(W, t - wd / 2, t + wd / 2, z, spec.get("d", 2.2), W.lv, col=spec.get("col"), legs=spec.get("legs", spec.get("floor", 0) == 0))
        for W in walls:
            if W.L > 1.7: s.openings(W, floors, hs, w, h, prob=.86 if s.facing(W.n, W.mid) > -.3 else .6)

    def wall_to(s, walls, bearing):
        """longest wall that looks towards a compass bearing"""
        v = s.side(bearing); k = [W for W in walls if W.n @ v > .7]; return max(k, key=lambda W: W.L) if k else None

    def gable_caps(s, walls, R, t=.2, up=.28):
        """white edge of a gable or party wall that stands above the tiles"""
        for W in walls:
            tp = W.top
            if len(tp) == 2 and abs(tp[0][1] - tp[1][1]) < .03 * W.L: continue
            c, k = rgba(np.minimum(W.rgb * 1.02, 1) * (1 - .25 * s.wear)), rgba(W.rgb * .85, .7)
            for (s0, z0), (s1, z1) in zip(tp, tp[1:]):
                P = W.p; s.geo.quad("mid_render", P(s0, 0, z0), P(s1, 0, z1), P(s1, -t, z1), P(s0, -t, z0), c); s.geo.quad("mid_render", P(s1, -t, z1 - up - .1), P(s0, -t, z0 - up - .1), P(s0, -t, z0), P(s1, -t, z1), k)

    # ------------------------------------------------------------ sheds and pergolas
    def do_shed(s):
        b, r, rng = s.b, s.r, s.rng; form = b["roof"]; col = tint(s.roof, s.rmat); A = s.P.area; th = .07
        if form == "shed":
            a, c = [np.array(p) for p in b["low_edge"]]; d = (c - a) / np.hypot(*(c - a)); up = np.array([-d[1], d[0]]); k = (s.ring - a) @ up; up, k = (up, k) if k.max() > -k.min() else (-up, -k); R = Roof([(a, s.zt - b["roof_fall"], up, b["roof_fall"] / max(k.max(), .5))])
        else: R = Roof([(s.ring[0], s.zt, s.u, 0.0)])
        light = s.rmat == "mid_sheet"; u = np.array([R.pl[0][2][1], -R.pl[0][2][0]]); O = s.P.buffer(.18 if light else .1, join_style="mitre"); seed = b["seed"]
        def tone(v): f = 1 + .10 * noise(v[:, 0], v[:, 1], seed, 2.0) - .22 * s.wear * np.clip(noise(v[:, 0], v[:, 1], seed + 3, 2.6), 0, 1); rust = np.clip(noise(v[:, 0], v[:, 1], seed + 7, 1.7) - .35, 0, 1)[:, None] * s.wear * light; return np.c_[np.clip(col * f[:, None] * (1 - rust * (1 - np.array([.62, .36, .22]))), 0, 1), np.ones(len(v))]
        pat = r.get("sheets", light and rng.random() < .4); cells = grid(O, 0 if s.level == 2 else (2.0 if A < 60 else 3.0), u)
        for p in cells: q = (1 if not pat or rng.random() > .16 else rng.uniform(.72, .95)); s.geo.face(s.rmat, p, lambda x, y: R.z(x, y), lambda v, q=q: tone(v) * np.array([q, q, q, 1]), u=u)
        s.geo.face(s.rmat, O, lambda x, y: R.z(x, y) - th, rgba(col * .5, .5), up=False, u=u); s.px.face(s.rmat, O, lambda x, y: R.z(x, y), rgba(col), u=u); s.px.face(s.rmat, O, lambda x, y: R.z(x, y) - th, rgba(col * .5), up=False, u=u); o = ring(O.exterior); e = rgba(np.minimum(lin("#cfd0cc"), 1) * (.95 - .3 * s.wear), .95)
        for a, c in zip(o, np.roll(o, -1, 0)): za, zc = float(R.z(*a)), float(R.z(*c)); s.geo.quad("mid_paint", (*a, za - th - .06), (*c, zc - th - .06), (*c, zc + .015), (*a, za + .015), e)
        carport = r.get("open", "car port" in b["description"] and "Car port, garden" not in b["description"] or (rng.random() < .3 and A < 60 and light)); walls = s.shell(s.P, None, lambda p, q: [(t, z - th) for t, z in R.profile(p, q)])
        for W in walls: W.taken = []
        if carport:                                                       # posts, one closed side
            back = min(walls, key=lambda W: s.facing(W.n, W.mid) - .05 * W.L); s.finish([back] if rng.random() < .6 else [], .6); r0 = ring(s.P.buffer(-.12, join_style="mitre").exterior) if polys(s.P.buffer(-.12)) else s.ring
            for a, c in zip(r0, np.roll(r0, -1, 0)):
                L = np.hypot(*(c - a)); n = max(1, int(L / 3.2))
                for i in range(n): p = a + (c - a) * i / n; g = foot(*p); s.geo.box((*p, g), (.09, .09, float(R.z(*p)) - th - g), "mid_paint", rgba(GREY * .9, .85), s.ang, "xXyY"); 
                za, zc = float(R.z(*a)) - th, float(R.z(*c)) - th; s.geo.bar((*a, za - .06), (*c, zc - .06), .06, .12, "mid_paint", rgba(GREY * .8, .7))
            return
        W = max(walls, key=lambda W: s.facing(W.n, W.mid) * 3 + .1 * min(W.L, 8)); z = float(W.gz(W.L / 2)) + .05; h = min(2.3 if A > 25 else 2.0, float(W.tz(W.L / 2)) - z - .25)
        if W.L > 1.6 and h > 1.5:
            wd = min(W.L - .6, 2.6 if A > 25 else 1.1); s.leaf(W, W.L * rng.uniform(.4, .6), wd, z, h)
            for V in walls:
                if V.L > 3.5 and V.lv < 2 and rng.random() < .7: t = V.L * (.2 if V is W else .5); (s.window(V, t - .5, t + .5, z + 1.3, min(z + 2.0, float(V.tz(t)) - .15), V.lv, "fixed") if (V is not W or V.L > wd + 3) and float(V.tz(t)) - z > 2.2 and s.free(V, t, z + 1.5) else None)
        s.finish(walls, .7)

    def leaf(s, W, t, w, z, h, col=None):
        """steel gate or garage door in front of the wall"""
        c = lin(col) if col else [lin("#d5d6d2"), lin("#8f9494"), lin("#5e6a70"), lin("#a58d6b"), lin("#6b4a35")][int(s.rng.choice(5, p=[.35, .25, .15, .1, .15]))]; W.quad(s.geo, "mid_sheet", t - w / 2, t + w / 2, z, z + h, .035 if W.lv < 2 else .05, np.array([[*c * .75, .75]] * 2 + [[*c, .9]] * 2)); W.quad(s.px, "mid_sheet", t - w / 2, t + w / 2, z, z + h, .03, rgba(c))

    def do_pergola(s):
        """posts, beams and slats or sheets, open below"""
        b, r, rng = s.b, s.r, s.rng; zt = s.zt; c = rgba(lin(r.get("wood", str(rng.choice(["#e8e6df", "#7a5a40", "#8f7355"])))), .95); P = s.P; u = s.u; v = np.array([-u[1], u[0]]); cover = r.get("cover", b["roof_mat"]); o = np.array(P.centroid.coords[0])
        q = (s.ring - o); x, y = q @ u, q @ v; solid = rng.random() < .5 if "solid" not in r else r["solid"]
        if solid:
            for p in grid(P, 0 if s.level == 2 else 2.4, u): f = 1 if rng.random() > .2 else .8; s.geo.face(s.rmat, p, zt, rgba(tint(s.roof, s.rmat) * f * (.92 + .08 * rng.random())), u=u)
            s.geo.face(s.rmat, P, zt - .05, rgba(tint(s.roof, s.rmat) * .5, .5), up=False, u=u)
        else:
            st = .33 if s.level < 2 else .7
            for t in np.arange(x.min() + .1, x.max(), st):
                L = LineString([o + u * t + v * (y.min() - 1), o + u * t + v * (y.max() + 1)]).intersection(P)
                for l in getattr(L, "geoms", [L]):
                    if l.length > .4: a, e = np.array(l.coords[0]), np.array(l.coords[-1]); s.geo.bar((*a, zt), (*e, zt), .05 if s.level < 2 else .1, .12, "mid_paint", c, 4)
        s.px.face("mid_sheet", P, zt, c); s.px.face("mid_sheet", P, zt - .05, rgba(c[:3] * .6), up=False); I = P.buffer(-.15, join_style="mitre"); r0 = ring(max(polys(I), key=lambda k: k.area).exterior) if polys(I) else s.ring
        for a, e in zip(r0, np.roll(r0, -1, 0)):
            L = np.hypot(*(e - a)); n = max(1, round(L / 2.8)); s.geo.bar((*a, zt - .14), (*e, zt - .14), .08, .16, "mid_paint", c)
            for i in range(n): p = a + (e - a) * i / n; g = foot(*p); s.geo.box((*p, g), (.12, .12, zt - .1 - g), "mid_paint", rgba(c[:3] * .95, .85), s.ang, "xXyY")
