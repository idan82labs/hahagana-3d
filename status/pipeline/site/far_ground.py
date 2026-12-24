"""Ground pictures of the far view: four nested squares around the building, painted from OSM vectors, field pattern synthesis and Sentinel-2 colours.

    python3 far_ground.py 0 --tile 2      one quarter of a level (about 20 s; 0 1 / 2 3 = upper / lower row)  ->  $FAR_CACHE/work/gnd<k>_<tile>.npz (linear RGB + masks)
    python3 far_ground.py 0 1 2 3 --preview                small pictures only: work/pre<k>.jpg
    far_ground.join(k) puts the quarters together, far_build.py encodes them

level   half size   px     m/px    content
  0        512     4096    0.25    everything painted: lanes, kerbs, rows of crops, tracks, soil, shade under trees and along walls
  1       2048     4096    1.0     the same painter
  2      12288     4096    6.0     satellite, sharpened by classes, main roads and water painted
  3      49152     2048   48       satellite
Row 0 of a picture = largest y (north-east), column 0 = smallest x.  Contains modified Copernicus Sentinel data 2026; map data (c) OpenStreetMap contributors (ODbL).
"""
import math, sys, json
from pathlib import Path
import cv2, numpy as np
from scipy import ndimage as ndi
from shapely.geometry import LineString, Polygon, Point, box
from shapely.ops import unary_union

HERE = Path(__file__).resolve().parent; sys.path[:0] = [str(HERE), str(HERE.parent / "lib")]
from far_osm import CACHE, features
from far_sat import sat
from far_terrain import en2b_np, terrain

CX, CY = 40.0, 17.5
LEVELS = [(512.0, 4096), (2048.0, 4096), (12288.0, 4096), (49152.0, 2048)]
A = lambda *c: np.array(c, np.float32)
smooth = lambda a, b, x: (lambda t: t * t * (3 - 2 * t))(np.clip((x - a) / (b - a), 0, 1))
RW = dict(motorway=3.6, trunk=3.55, primary=3.4, secondary=3.3, tertiary=3.2, motorway_link=4.2, trunk_link=4.2, primary_link=4.0, secondary_link=3.8, tertiary_link=3.6, unclassified=3.0, residential=3.0, living_street=2.8, service=2.4, busway=3.5, road=3, track=1.7)


WIN = [0, 0]                                                  # upper left pixel of the part that is being painted, set by paint()


def noise(shape, n, cell, seed, octaves=3, gain=.5):
    """smooth value noise of a picture n x n pixels, mean 0, about -1..1; cell = size of the largest blobs in pixels; returns the part `shape` at WIN"""
    r = np.random.default_rng(seed); out = np.zeros(shape, np.float32); a = 1.
    for _ in range(octaves):
        m = max(2, int(math.ceil(n / cell)) + 5); g = r.standard_normal((m, m)).astype(np.float32); o = r.random(2) + 1; k = 1 / cell
        out += a * cv2.warpAffine(g, np.array([[k, 0, o[1] + WIN[1] * k], [0, k, o[0] + WIN[0] * k]], np.float64), (shape[1], shape[0]), flags=cv2.INTER_CUBIC | cv2.WARP_INVERSE_MAP, borderMode=cv2.BORDER_REFLECT); a *= gain; cell /= 2.03
        if cell < 1.2: break
    return out * .55


class Paper:
    """drawing surface in B metres: n x n pixels of a level, of which rows i0.. and columns j0.. (h x w) are painted"""
    def __init__(self, half, n, ss=1, win=None):
        self.half, self.n, self.ss = half, n, ss; self.win = i0, j0, h, w = win or (0, 0, n, n); self.s = n * ss / (2 * half); q = 2 * half / n; self.x0, self.y1 = CX - half + j0 * q, CY + half - i0 * q; self.box = box(self.x0, self.y1 - h * q, self.x0 + w * q, self.y1); self.shape = (h, w)

    def uv(self, p): p = np.asarray(p, float); return np.c_[(p[:, 0] - self.x0) * self.s - .5, (self.y1 - p[:, 1]) * self.s - .5]

    def mask(self): return np.zeros((self.shape[0] * self.ss, self.shape[1] * self.ss), np.uint8)

    def down(self, m): return m if self.ss == 1 else cv2.resize(m, self.shape[::-1], interpolation=cv2.INTER_AREA)

    def fill(self, m, g, v=255):
        if g.is_empty: return
        for q in getattr(g, "geoms", [g]):
            if q.geom_type != "Polygon" or not q.intersects(self.box): continue
            q = q.intersection(self.box.buffer(20)) if not self.box.buffer(20).contains(q) else q
            for k in getattr(q, "geoms", [q]):
                if k.geom_type == "Polygon": cv2.fillPoly(m, [np.int32(np.round(self.uv(r.coords) * 16)) for r in (k.exterior, *k.interiors)], int(v), cv2.LINE_AA, 4)

    def line(self, m, p, w, v=255):
        """polyline w metres wide; lines thinner than a pixel keep their energy"""
        t = w * self.s; cv2.polylines(m, [np.int32(np.round(self.uv(p) * 16))], False, int(v * min(1, t)), max(1, int(round(t))), cv2.LINE_AA, 4)


def dash(p, on, off, start=0.):
    L = LineString(p); s, out = start, []
    while s < L.length:
        a, b = s, min(L.length, s + on)
        if b - a > .3:
            from shapely.ops import substring
            out.append(np.asarray(substring(L, a, b).coords))
        s += on + off
    return out


def width(t):
    h = t.get("highway"); lw = RW.get(h, 3.0)
    try: n = float(t.get("lanes", ""))
    except ValueError: n = {"motorway": 2, "trunk": 2, "primary": 2, "secondary": 2 if t.get("oneway") == "yes" else 2, "tertiary": 2, "residential": 2, "unclassified": 2, "living_street": 2}.get(h, 1 if t.get("oneway") == "yes" or h in ("service", "track") or h.endswith("_link") else 2)
    if h == "service": n = 2 if t.get("service") not in ("driveway", "parking_aisle") else 1.4
    if h == "track": n = 2
    extra = {"motorway": 3.4, "trunk": 3.2, "motorway_link": 1.5, "trunk_link": 1.5, "primary": .8, "residential": 2.2 if t.get("oneway") != "yes" else 1.6}.get(h, .4); return n * lw + extra, n, lw


_geo = None
def geo():
    """OSM features as shapely geometries in B, by theme"""
    global _geo
    if _geo: return _geo
    G = dict(road=[], rail=[], area=[], building=[], water=[], stream=[], path=[], wall=[], treerow=[])
    for f in features():
        t = f["tags"]
        if f["kind"] == "line":
            p = np.array(f["line"]); x, y = en2b_np(p[:, 0], p[:, 1]); p = np.c_[x, y]
            if len(p) < 2 or t.get("tunnel") == "yes": continue
            h = t.get("highway")
            if h in RW: G["road"].append((t, p))
            elif h in ("footway", "path", "steps", "cycleway", "pedestrian"): G["path"].append((t, p))
            elif t.get("railway") in ("rail",): G["rail"].append((t, p))
            elif t.get("waterway"): G["stream"].append((t, p))
            elif t.get("barrier"): G["wall"].append((t, p))
            elif t.get("natural") == "tree_row": G["treerow"].append((t, p))
        elif f["kind"] == "area":
            R = []
            for r in f["rings"]: q = np.array(r); x, y = en2b_np(q[:, 0], q[:, 1]); R.append(np.c_[x, y])
            if len(R[0]) < 3: continue
            P = Polygon(R[0], [h for h in R[1:] if len(h) > 2])
            if not P.is_valid: P = P.buffer(0)
            if P.is_empty: continue
            if "building" in t: G["building"].append((t, P))
            elif t.get("natural") == "water" or t.get("landuse") in ("reservoir", "basin") or t.get("water"): G["water"].append((t, P))
            else:
                k = t.get("landuse") or t.get("natural") or t.get("leisure") or t.get("amenity") or t.get("man_made") or t.get("highway")
                if k: G["area"].append((k, t, P))
    G["area"].sort(key=lambda q: -q[2].area); _geo = G; return G


URBAN = {"residential", "industrial", "commercial", "retail", "school", "kindergarten", "university", "college", "place_of_worship", "construction", "hospital", "sports_centre", "community_centre", "works", "fuel", "farmyard"}


def classes(rgb, nir, k, seed=3):
    """k-means on colour + infrared; returns centres and memberships (soft, at the resolution of the input)"""
    h, w = nir.shape; X = np.concatenate([np.sqrt(rgb), .7 * np.sqrt(nir)[..., None]], -1).reshape(-1, 4).astype(np.float32); r = np.random.default_rng(seed); s = X[r.integers(0, len(X), 20000)]
    _, _, C = cv2.kmeans(s, k, None, (3, 30, 1e-4), 2, cv2.KMEANS_PP_CENTERS); return X.reshape(h, w, 4), C


def satellite(pap, k, seed=3, mix=.85):
    """satellite colours in the window; field edges sharpened: every 10 m pixel belongs softly to k colour classes, the memberships are enlarged and the strongest wins"""
    half, n = pap.half, pap.n; i0, j0, h, w = pap.win; m = int(min(n, 2 * half / 10)); f = m / n; g = (np.arange(m) + .5) / m * 2 * half - half; X, Y = np.meshgrid(CX + g, CY - g); rgb, nir = sat().refl(X, Y)
    M_ = np.array([[f, 0, (j0 + .5) * f - .5], [0, f, (i0 + .5) * f - .5]], np.float64); up = lambda q, i=cv2.INTER_CUBIC: cv2.warpAffine(q.astype(np.float32), M_, (w, h), flags=i | cv2.WARP_INVERSE_MAP, borderMode=cv2.BORDER_REPLICATE)
    soft = np.stack([up(rgb[..., i]) for i in range(3)], -1); ni = up(nir)
    if not k: return np.clip(soft, .004, .9), ni
    F, C = classes(rgb, nir, k, seed); best = np.full((h, w), -9., np.float32); lab = np.zeros((h, w), np.uint8); D = ((F[:, :, None] - C[None, None]) ** 2).sum(-1); M = np.exp(-D / (2 * .028 ** 2)); M /= M.sum(-1, keepdims=True) + 1e-9
    for i in range(k): u = cv2.GaussianBlur(up(M[..., i]), (0, 0), max(.6, 2.0 * n / (2 * half))); q = u > best; best[q] = u[q]; lab[q] = i
    near = M.argmax(-1); crisp = (C[:, :3] ** 2)[lab]; e = (C[:, :3] ** 2)[near]; e = np.stack([cv2.blur(e[..., i], (3, 3)) for i in range(3)], -1); r3 = np.stack([cv2.blur(rgb[..., i], (3, 3)) for i in range(3)], -1); q = np.clip(r3 / np.maximum(e, .004), .5, 2.); crisp = crisp * np.stack([up(q[..., i], cv2.INTER_LINEAR) for i in range(3)], -1)
    return np.clip(soft * (1 - mix) + crisp * mix, .004, .9), ni


def paint(level, trees=None, n=None, win=None):
    half = LEVELS[level][0]; n = n or LEVELS[level][1]; ss = 1 if level == 0 else 2; P = Paper(half, n, ss, win); WIN[:] = P.win[:2]; s = n / (2 * half); G = geo(); C, nir = satellite(P, 14 if level < 2 else 0); N = lambda m, sd, o=4: noise(P.shape, n, max(2.5, m * s), sd, o)
    put = lambda m, col, a=1.: C.__iadd__((np.asarray(col, np.float32) - C) * ((P.down(m).astype(np.float32) / 255 * a)[..., None] if m.dtype == np.uint8 else (m * a)[..., None]))
    S2 = C.copy(); green = smooth(.18, .5, (nir - C[..., 0]) / (nir + C[..., 0] + 1e-4)); fine = N(1.6, 1, 3); mid = N(9, 2); big = N(60, 3)
    U = P.mask(); crop = P.mask(); wood = P.mask(); orch = P.mask(); yard = P.mask()
    for k, t, q in G["area"]:
        if not q.intersects(P.box): continue
        if k in URBAN: P.fill(U, q)
        elif k == "farmland": P.fill(crop, q); P.fill(U, q, 0)
        elif k in ("forest", "wood", "scrub"): P.fill(wood, q); P.fill(U, q, 0)
        elif k == "orchard": P.fill(orch, q)
        elif k in ("meadow", "grass", "park", "cemetery", "quarry"): P.fill(U, q, 0)
        elif k == "industrial": P.fill(yard, q)
    u, cr, wd = [P.down(q).astype(np.float32) / 255 for q in (U, crop, wood)]
    # --- plants and soil: blotches
    C *= np.clip(1 + (.10 * fine + .13 * mid + .05 * big) * (1 - .55 * cr), .45, 1.7)[..., None]
    if level < 2:
        rows(P, C, G, s)
        # --- built-up ground between the houses: paving, bare soil, dry and green grass, all scaled to what the satellite sees on average
        a = N(7, 11) + .35 * fine; b = N(11, 12) + .3 * fine; pav, soil, dry, grass = A(.30, .275, .24), A(.23, .175, .12), A(.24, .205, .115), A(.075, .115, .035)
        yardc = np.where((a > .25)[..., None], pav, np.where((b > .28)[..., None], soil, np.where((b > -.25)[..., None], grass, dry))) * (1 + .12 * fine + .1 * mid)[..., None]; C += (yardc - C) * (u * .85)[..., None]; del yardc, a, b
    # --- water
    W = P.mask(); [P.fill(W, q) for t, q in G["water"]]; wet = P.down(W).astype(np.float32) / 255; bank = np.clip(cv2.GaussianBlur(wet, (0, 0), 5 * s) * 2.2, 0, 1) * (1 - wet) if level < 2 else 0 * wet
    C += (A(.105, .125, .05) * (1 + .3 * mid)[..., None] - C) * (bank * .6)[..., None]
    for t, p in G["stream"]:
        if level < 2 and t.get("waterway") in ("river", "canal"): P.line(W, p, 9)
    # --- areas
    K = {}
    for k, t, q in G["area"]:
        if q.intersects(P.box) and level < 2: K.setdefault({"parking": "parking", "pitch": "pitch_" + str(t.get("surface", t.get("sport", ""))), "playground": "playground", "swimming_pool": "pool", "pedestrian": "paved", "school": "paved2", "track": "tartan"}.get(k, "-"), []).append(q)
    for k, L in K.items():
        c = {"parking": A(.125, .125, .125), "playground": A(.30, .2, .13), "pool": A(.05, .26, .36), "paved": A(.32, .30, .27), "tartan": A(.24, .07, .045)}.get(k)
        if k.startswith("pitch_"): c = A(.065, .13, .04) if any(z in k for z in ("grass", "turf", "soccer")) else A(.13, .17, .2) if "tennis" in k or "basket" in k else A(.25, .21, .15)
        if c is None: continue
        m = P.mask(); [P.fill(m, q) for q in L]; put(m, c * (1 + .06 * fine + .06 * mid)[..., None], .92)
    # --- paths, tracks, roads
    side, asp, asp2, trk, mark, yel, med = [P.mask() for _ in range(7)]; bb = P.box.bounds; near = lambda p: p[:, 0].max() > bb[0] - 9 and p[:, 0].min() < bb[2] + 9 and p[:, 1].max() > bb[1] - 9 and p[:, 1].min() < bb[3] + 9
    for t, p in G["path"]:
        if near(p) and level < 2: P.line(side if t["highway"] != "path" else trk, p, 1.9 if t["highway"] != "path" else 1.4)
    for t, p in G["road"]:
        if not near(p): continue
        h = t["highway"]; w, k, lw = width(t)
        if level == 2 and h in ("service", "track", "residential", "living_street", "unclassified") : continue
        if h == "track": P.line(trk, p, 3.6 if level < 2 else 5); continue
        if level < 2 and h in ("residential", "tertiary", "secondary", "living_street", "unclassified"): P.line(side, p, w + 3.6)
        P.line(asp if h in ("motorway", "trunk", "primary", "secondary", "motorway_link", "trunk_link", "primary_link") else asp2, p, w)
        if level < 2 and h in ("motorway", "trunk", "primary", "secondary", "tertiary"):
            L = LineString(p); one = t.get("oneway") == "yes"; k = int(round(k))
            for i in range(k + 1):
                o = (i - k / 2) * lw; q = L.offset_curve(o) if abs(o) > .01 else L
                for z in getattr(q, "geoms", [q]):
                    if z.is_empty or z.length < 2: continue
                    c = np.asarray(z.coords)
                    if 0 < i < k:
                        if one or i != k / 2: [P.line(mark, d, .15) for d in dash(c, 3 if h != "motorway" else 6, 6)]
                        else: P.line(mark, c, .3)
                    elif h in ("motorway", "trunk", "primary"): P.line(yel if (i == 0) == one or not one else mark, c, .18)
    put(side, A(.36, .33, .29) * (1 + .07 * fine)[..., None], .9); put(trk, A(.36, .29, .20) * (1 + .1 * fine + .08 * mid)[..., None], .75)
    tone = (1 + .07 * fine + .10 * mid + .08 * N(25, 21))[..., None]; put(asp2, A(.128, .125, .12) * tone); put(asp, A(.10, .10, .10) * tone); put(mark, A(.62, .62, .6), .85); put(yel, A(.62, .43, .07), .85)
    # --- railway: ballast, sleepers as a tone, rails
    bal, rail = P.mask(), P.mask()
    for t, p in G["rail"]:
        if near(p) and level < 3:
            P.line(bal, p, 5.2)
            if level < 2: L = LineString(p); [P.line(rail, np.asarray(z.coords), .16) for o in (-.75, .75) for q in [L.offset_curve(o)] for z in getattr(q, "geoms", [q]) if not z.is_empty]
    put(bal, A(.21, .185, .16) * (1 + .12 * fine)[..., None], .95); put(rail, A(.09, .075, .065), .9)
    # --- houses: dark seam around the walls, roof colour inside (seen only where a building is not drawn)
    if level < 2:
        B = P.mask(); [P.fill(B, q) for t, q in G["building"]]; b = P.down(B).astype(np.float32) / 255; ao = np.maximum(cv2.GaussianBlur(b, (0, 0), 1.6 * s), .8 * cv2.GaussianBlur(b, (0, 0), 5 * s)); C *= (1 - .45 * ao * (1 - b))[..., None]; C += (A(.42, .40, .37) - C) * (b * .9)[..., None]
        if trees is not None and len(trees):
            m = P.mask()
            for x, y, r in trees:
                if bb[0] - 9 < x < bb[2] + 9 and bb[1] - 9 < y < bb[3] + 9: cv2.circle(m, tuple(int(v * 16) for v in P.uv([(x, y)])[0]), int(r * 1.05 * P.s * 16), 255, -1, cv2.LINE_AA, 4)
            q = P.down(m).astype(np.float32) / 255; q = cv2.GaussianBlur(q, (0, 0), .9 * s + .3); C *= (1 - .5 * q)[..., None]
    # --- keep the average colour of the satellite outside the painted roads
    if level < 2:
        solid = np.maximum.reduce([P.down(q).astype(np.float32) / 255 for q in (asp, asp2, side, bal)]); keep = np.clip(1 - solid, 0, 1) * (1 - wet); g = 9 * s; bl = lambda q: cv2.GaussianBlur(q, (0, 0), g); d = bl(keep) + 1e-3
        r = np.stack([bl(S2[..., i]) / np.maximum(bl(C[..., i]), .004) for i in range(3)], -1); C *= 1 + (np.clip(r, .45, 1.9) - 1) * (keep * (.35 + .5 * (1 - u)))[..., None]
    wet = np.maximum(wet, P.down(W).astype(np.float32) / 255); C += (A(.012, .028, .034) - C) * wet[..., None]
    return np.clip(C, .003, .85), dict(water=wet, wood=np.clip(np.maximum(wd, 0), 0, 1), green=green)


def rows(P, C, G, s):
    """crops: tractor lanes every 18-24 m, drill rows, uneven growth; direction = long side of each field"""
    for k, t, q in G["area"]:
        if k not in ("farmland", "orchard") or not q.intersects(P.box) or q.area < 1500: continue
        r = np.asarray(q.minimum_rotated_rectangle.exterior.coords); e = r[1:] - r[:-1]; i = int(np.argmax(np.hypot(*e.T))); d = e[i] / np.hypot(*e[i]); nx = np.array([-d[1], d[0]]); b = q.intersection(P.box).bounds; p0, p1 = P.uv([(b[0], b[3]), (b[2], b[1])]) / P.ss
        x0, y0, x1, y1 = max(0, int(p0[0])), max(0, int(p0[1])), min(P.shape[1], int(p1[0]) + 1), min(P.shape[0], int(p1[1]) + 1)
        if x1 - x0 < 3 or y1 - y0 < 3: continue
        m = np.zeros((y1 - y0, x1 - x0), np.uint8); cv2.fillPoly(m, [np.int32(np.round((P.uv(c.coords) / P.ss - (x0, y0)) * 16)) for c in (q.exterior, *q.interiors)] if q.geom_type == "Polygon" else [np.int32(np.round((P.uv(g.exterior.coords) / P.ss - (x0, y0)) * 16)) for g in q.geoms], 255, cv2.LINE_AA, 4)
        X, Y = np.meshgrid(P.x0 + (np.arange(x0, x1) + .5) / s, P.y1 - (np.arange(y0, y1) + .5) / s); a = (X * nx[0] + Y * nx[1]).astype(np.float32); h = abs(hash((round(q.centroid.x), round(q.centroid.y)))) % 997; w = m.astype(np.float32) / 255
        if k == "farmland":
            lane = np.abs((a + h) % 21. - 10.5); f = 1 - .30 * np.exp(-((lane - .95) / .32) ** 2); drill = .07 * np.sin(a * 2 * np.pi / 1.5) if s > 1.5 else 0; strip = .05 * np.sin(a * .3 + h) + .035 * np.sign(np.sin(a * 2 * np.pi / 84 + h)); f = f + drill + strip
        else: f = 1 - .35 * (np.cos(a * 2 * np.pi / 5.5) > .1) * (.6 + .4 * np.cos(a * 2 * np.pi / 5.5))
        C[y0:y1, x0:x1] *= (1 + (f - 1) * w)[..., None]


def srgb8(C, dither=True):
    v = np.where(C <= .0031308, C * 12.92, 1.055 * np.maximum(C, 1e-6) ** (1 / 2.4) - .055) * 255; return np.clip(v + (.5 if not dither else np.random.default_rng(1).random(C.shape[:2], np.float32)[..., None]), 0, 255).astype(np.uint8)


MARGIN = 96


def tile(level, i, trees):
    """quarter i of a level with a margin, so that blurs meet without a seam"""
    n = LEVELS[level][1]; q = n // 2; r, c = (i // 2) * q, (i % 2) * q; r0, c0 = max(0, r - MARGIN), max(0, c - MARGIN); r1, c1 = min(n, r + q + MARGIN), min(n, c + q + MARGIN); C, M = paint(level, trees, win=(r0, c0, r1 - r0, c1 - c0)); sl = np.s_[r - r0:r - r0 + q, c - c0:c - c0 + q]
    np.savez(CACHE / f"work/gnd{level}_{i}.npz", c=C[sl].astype(np.float16), **{k: (v[sl] * 255 + .5).astype(np.uint8) for k, v in M.items()})


def join(level):
    q = [np.load(CACHE / f"work/gnd{level}_{i}.npz") for i in range(4)]; f = lambda k: np.concatenate([np.concatenate([q[0][k], q[1][k]], 1), np.concatenate([q[2][k], q[3][k]], 1)], 0); return f("c").astype(np.float32), {k: f(k) for k in q[0].files if k != "c"}


if __name__ == "__main__":
    import time
    lv = [int(a) for a in sys.argv[1:2] if a.isdigit()] if "--tile" in sys.argv else [int(a) for a in sys.argv[1:] if a.isdigit()] or [0, 1, 2, 3]; tp = CACHE / "work/trees.npz"; tr = None
    if tp.exists(): z = np.load(tp); tr = np.c_[z["p"][:, :2], z["r"]]
    if "--tile" in sys.argv:
        t = time.time(); i = int(sys.argv[sys.argv.index("--tile") + 1]); tile(lv[0], i, tr); print(lv[0], i, round(time.time() - t, 1), "s")
    else:                                                     # quarter size, picture only
        for k in lv: t = time.time(); C, M = paint(k, tr, 1024); cv2.imwrite(str(CACHE / f"work/pre{k}.jpg"), srgb8(np.clip(C * 2.2, 0, 1), False)[..., ::-1], [1, 92]); print(k, "mean", C.mean((0, 1)).round(3), round(time.time() - t, 1), "s", flush=True)
