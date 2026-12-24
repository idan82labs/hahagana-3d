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

    def grid(self, k):
        """frame B coordinates of every k-th pixel"""
        return np.meshgrid(self.x0 + (np.arange(0, self.shape[1], k) + .5) * self.ss / self.s, self.y1 - (np.arange(0, self.shape[0], k) + .5) * self.ss / self.s)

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
        t = dict(f["tags"], _id=f["id"])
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


HOMES = {"residential"}; WORKS = {"industrial", "commercial", "retail", "works", "fuel", "depot", "garages"}; SCHOOL = {"school", "kindergarten", "university", "college", "place_of_worship", "hospital", "sports_centre", "community_centre"}; BARE = {"construction", "farmyard", "quarry", "brownfield", "landfill"}
URBAN = HOMES | WORKS | SCHOOL | BARE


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
    U, crop, wood, orch, zw, zs, zb = [P.mask() for _ in range(7)]
    for k, t, q in G["area"]:
        if not q.intersects(P.box): continue
        if k in URBAN:
            P.fill(U, q)
            for z, m in ((WORKS, zw), (SCHOOL, zs), (BARE, zb)): P.fill(m, q, 255 if k in z else 0)
        elif k == "farmland": P.fill(crop, q); P.fill(U, q, 0)
        elif k in ("forest", "wood", "scrub"): P.fill(wood, q); P.fill(U, q, 0)
        elif k == "orchard": P.fill(orch, q)
        elif k in ("meadow", "grass", "park", "cemetery"): P.fill(U, q, 0)
    u, cr, wd, zw, zs, zb = [P.down(q).astype(np.float32) / 255 for q in (U, crop, wood, zw, zs, zb)]
    if level < 2: L_ = C.mean(-1); C *= np.where(L_ > .16, (.16 + .30 * (L_ - .16)) / np.maximum(L_, .01), 1.)[..., None]   # white sheds and glaring soil of the 10 m picture would lie on the meadows like clouds
    P.scrub = np.zeros(P.shape, np.float32)
    if level:                                                 # steep slopes with some green are scrub and pines: seen from the side the crowns hide the pale soil that the satellite sees from above
        x, y = P.grid(8); T = terrain(); h = (0, 30., 60., 200.)[level]; q = np.hypot(T.z(x + h, y) - T.z(x - h, y), T.z(x, y + h) - T.z(x, y - h)) / (2 * h) if level > 1 else np.hypot(T.z(x + h, y) - T.z(x - h, y), T.z(x, y + h) - T.z(x, y - h)) / (2 * h) * smooth(420, 760, np.hypot(x - 35, y - 14))
        a = cv2.resize((smooth(.09, .22, q)).astype(np.float32), P.shape[::-1], interpolation=cv2.INTER_LINEAR) * smooth(.10, .32, green) * .8 * (1 if level > 1 else 1 - u); P.scrub = a * .7
        for X in (C, S2): X += (A(.062, .078, .038) * (.7 + 1.6 * np.minimum(X.mean(-1, keepdims=True), .25)) - X) * a[..., None]
    # --- plants and soil: blotches
    C *= np.clip(1 + (.10 * fine + .13 * mid + .05 * big) * (1 - .55 * cr), .45, 1.7)[..., None]
    land(P, C, S2, s, N, fine, mid, level) if level < 3 else None
    wd = np.maximum(wd, P.scrub); hide = np.clip(1.4 * wd, 0, 1)
    bb = P.box.bounds; near = lambda p: p[:, 0].max() > bb[0] - 9 and p[:, 0].min() < bb[2] + 9 and p[:, 1].max() > bb[1] - 9 and p[:, 1].min() < bb[3] + 9
    side, asp, asp2, trk, mark, yel, red, P.hw = [P.mask() for _ in range(8)]; streets(P, G, level, near, side, asp, asp2, trk, mark, yel, red)
    if level < 2:
        rows(P, C, G, s); B = P.mask(); [P.fill(B, q) for t, q in G["building"] if q.intersects(P.box)]; [P.fill(B, q) for q in houses_extra()]
        yards(C, s, P.down(B), np.maximum(P.down(asp), P.down(asp2)), u, zw, zs, zb, N, fine, mid)
    # --- water
    W = P.mask(); [P.fill(W, q) for t, q in G["water"]]; wet = P.down(W).astype(np.float32) / 255; bank = np.clip(cv2.GaussianBlur(wet, (0, 0), 5 * s) * 2.2, 0, 1) * (1 - wet) if level < 2 else 0 * wet
    C += (A(.128, .118, .064) * (1 + .3 * mid)[..., None] - C) * (bank * .7)[..., None]   # reeds and tamarisks
    for t, p in G["stream"]:
        if level < 2 and t.get("waterway") in ("river", "canal"): P.line(W, p, 9)
    # --- areas
    K = {}; tracks(P, C, S2, near, s, fine, mid, N(3, 43, 3)) if level < 2 else None
    for q in extra().get("areas", []) if level < 2 else []: K.setdefault(q["kind"] + "_" + q["surface"], []).append(Polygon(np.c_[en2b_np(*np.array(q["ring"]).T)]))
    for k, t, q in G["area"]:
        if q.intersects(P.box) and level < 2: K.setdefault({"parking": "parking", "pitch": "pitch_" + str(t.get("surface", t.get("sport", ""))), "playground": "playground", "swimming_pool": "pool", "pedestrian": "paved", "school": "paved2", "track": "tartan"}.get(k, "-"), []).append(q)
    for k, L in K.items():
        c = {"parking": A(.125, .125, .125), "playground": A(.30, .2, .13), "pool": A(.05, .26, .36), "paved": A(.32, .30, .27), "tartan": A(.24, .07, .045)}.get(k)
        if k == "pitch_worn": c = A(.150, .135, .058) + (A(.085, .125, .042) - A(.150, .135, .058)) * smooth(-.3, .5, N(22, 31))[..., None]
        elif k.startswith("pitch_"): c = A(.065, .13, .04) if any(z in k for z in ("grass", "turf", "soccer")) else A(.13, .17, .2) if "tennis" in k or "basket" in k else A(.25, .21, .15)
        if c is None: continue
        m = P.mask(); [P.fill(m, q) for q in L]; put(m, c * (1 + .06 * fine + .06 * mid)[..., None], .92)
        if k.startswith("pitch_"): m = P.mask(); [lines_of_pitch(P, m, q) for q in L]; put(m, A(.55, .56, .52), .35 if k == "pitch_worn" else .8)
    # --- paths, tracks, roads
    veiled = lambda m, a: P.down(m).astype(np.float32) / 255 * (1 - a * hide); put(veiled(side, .9), A(.36, .33, .29) * (1 + .07 * fine)[..., None], .9); put(veiled(trk, .85), A(.36, .29, .20) * (1 + .1 * fine + .08 * mid)[..., None], .75 if level < 2 else .5)   # crowns hide the tracks in the woods
    tone = (1 + .07 * fine + .10 * mid + .08 * N(25, 21))[..., None]; put(veiled(asp2, .6), A(.150, .143, .130) * tone); put(asp, A(.132, .129, .124) * tone); put(P.hw, A(.176, .171, .160) * tone); put(red, A(.300, .088, .084) * tone); put(mark, A(.62, .62, .6), .85); put(yel, A(.62, .43, .07), .85)
    if level < 2: parked(P, C)
    # --- railway: ballast, sleepers as a tone, rails
    bal, rail = P.mask(), P.mask()
    for t, p in G["rail"]:
        if near(p) and level < 3:
            P.line(bal, p, 5.2 if level > 1 else 7.)
            if level < 2: L = LineString(p); [P.line(rail, np.asarray(z.coords), .16) for o in (-.75, .75) for q in [L.offset_curve(o)] for z in getattr(q, "geoms", [q]) if not z.is_empty]
    put(bal, A(.21, .185, .16) * (1 + .12 * fine)[..., None], .95); put(rail, A(.09, .075, .065), .9)
    # --- houses: dark seam around the walls, roof colour inside (seen only where a building is not drawn)
    if level < 2:
        b = P.down(B).astype(np.float32) / 255; ao = np.maximum(cv2.GaussianBlur(b, (0, 0), 1.6 * s), .8 * cv2.GaussianBlur(b, (0, 0), 5 * s)); C *= (1 - .45 * ao * (1 - b))[..., None]; C += (A(.42, .40, .37) - C) * (b * .9)[..., None]
        if trees is not None and len(trees):
            m = P.mask()
            for x, y, r in trees:
                if bb[0] - 9 < x < bb[2] + 9 and bb[1] - 9 < y < bb[3] + 9: cv2.circle(m, tuple(int(v * 16) for v in P.uv([(x, y)])[0]), int(r * 1.05 * P.s * 16), 255, -1, cv2.LINE_AA, 4)
            q = P.down(m).astype(np.float32) / 255; q = cv2.GaussianBlur(q, (0, 0), .9 * s + .3); C *= (1 - .5 * q)[..., None]
    # --- keep the average colour of the satellite outside the painted roads
    if level < 2:
        solid = np.maximum.reduce([P.down(q).astype(np.float32) / 255 for q in (asp, asp2, side, bal)]); keep = np.clip(1 - solid, 0, 1) * (1 - wet) * (1 - b); g = 9 * s; bl = lambda q: cv2.GaussianBlur(q, (0, 0), g); d = bl(keep) + 1e-3
        r = np.stack([bl(np.minimum(S2[..., i], .17 + .3 * (S2[..., i] - .17))) / np.maximum(bl(C[..., i]), .004) for i in range(3)], -1); C *= 1 + (np.clip(r, .45, 1.9) - 1) * (keep * (.12 + .7 * (1 - u)))[..., None]
    wet = np.maximum(wet, P.down(W).astype(np.float32) / 255); C += (A(.012, .028, .034) - C) * wet[..., None]
    return np.clip(C, .003, .85), dict(water=wet, wood=np.clip(np.maximum(wd, 0), 0, 1), green=green)


def sea(level, n=None):
    """the Mediterranean is not an area of the map: height zero in the elevation model and dark in the infrared"""
    half, N = LEVELS[level]; n = n or N; m = n // 2; T = terrain(); out = np.zeros((m, m), np.float32); g = (np.arange(m) + .5) / m * 2 * half - half
    for i in range(0, m, 256): X, Y = np.meshgrid(CX + g, CY - g[i:i + 256]); out[i:i + 256] = smooth(1.6, .5, T.z(X, Y) + T.asl0) * smooth(.12, .05, sat().refl(X, Y)[1])
    out[smooth(.3, .7, cv2.blur(out, (9, 9))) < .02] = 0; return np.uint8(cv2.resize(out, (n, n), interpolation=cv2.INTER_LINEAR) * 255 + .5)


def streets(P, G, level, near, side, asp, asp2, trk, mark, yel, red):
    """masks of footpaths, carriageways, tracks and lane lines"""
    for t, p in G["path"]:
        if near(p) and level < 2: P.line(side if t["highway"] != "path" else trk, p, 1.9 if t["highway"] != "path" else 1.4)
    for t, p in G["road"]:
        if not near(p): continue
        h = t["highway"]; w, k, lw = width(t)
        if h == "busway" or h == "service" and t.get("bus") in ("yes", "designated"): P.line(asp, p, 4.6); P.line(red, p, 3.5); continue   # lanes of the Metronit
        if level == 2 and h in ("service", "track", "residential", "living_street", "unclassified") : continue
        if h == "track": P.line(trk, p, 3.4); continue
        if level < 2 and h in ("residential", "tertiary", "secondary", "living_street", "unclassified"): P.line(side, p, w + 3.6)
        P.line(asp if h in ("motorway", "trunk", "primary", "secondary", "motorway_link", "trunk_link", "primary_link") else asp2, p, w)
        if t.get("ref") == "75": P.line(P.hw, p, w)              # worn, sunlit concrete-grey surface of the highway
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


def lines_of_pitch(P, m, q):
    """touch lines, halfway line, centre circle and penalty areas, by the size of the pitch"""
    r = np.asarray(q.minimum_rotated_rectangle.exterior.coords)[:4]; a, b = r[1] - r[0], r[3] - r[0]
    if np.hypot(*a) < np.hypot(*b): a, b = b, a
    o = r[0]; la, lb = np.hypot(*a), np.hypot(*b); a, b = a / la, b / lb; i = 1.2 if la < 60 else 3.; pt = lambda u, v: o + a * u + b * v; w = .06 if la < 40 else .13; box_ = lambda u0, v0, u1, v1: P.line(m, np.array([pt(u0, v0), pt(u1, v0), pt(u1, v1), pt(u0, v1), pt(u0, v0)]), w); box_(i, i, la - i, lb - i); P.line(m, np.array([pt(la / 2, i), pt(la / 2, lb - i)]), w)
    k = min(1, lb / 68); t = np.linspace(0, 2 * np.pi, 40); P.line(m, np.array([pt(la / 2 + 9.15 * k * np.cos(x), lb / 2 + 9.15 * k * np.sin(x)) for x in t]), w)
    if la > 40: box_(i, lb / 2 - 20 * k, i + 16.5 * k, lb / 2 + 20 * k); box_(la - i - 16.5 * k, lb / 2 - 20 * k, la - i, lb / 2 + 20 * k)


def extra(): f = HERE.parents[1] / "data/site/far_extra.json"; return json.loads(f.read_text()) if f.exists() else {}
def to_b(line): return np.c_[en2b_np(*np.array(line, float).T)]
def houses_extra(): return [Polygon(to_b(q["ring"])) for q in extra().get("buildings", [])]


SURF = dict(sand=(.262, .216, .165), scrub=(.150, .135, .072), soil=(.225, .165, .112), dirt=(.262, .182, .122), gravel=(.300, .265, .220), dry=(.205, .162, .092), meadow=(.078, .114, .034), yard=(.150, .133, .108), track=(.290, .230, .170), lot=(.222, .172, .122), fresh=(.092, .152, .034), maquis=(.070, .086, .040))   # measured albedos of the ground team, so that both meet without a change of colour
def land(P, C, S2, s, N, fine, mid, level):
    """open land around the plot: outlines measured on the aerial map, filled with the painter's own colours, ragged edges, wheel tracks"""
    E = extra(); hexc = lambda h: np.array([((v / 255 + .055) / 1.055) ** 2.4 if v > 10 else v / 3294.6 for v in (int(h[i:i + 2], 16) for i in (1, 3, 5))], np.float32); r1, r2 = N(14, 41), N(4, 42, 3); lum = C.mean(-1, keepdims=True)
    for q in E.get("fields", []):                             # as in the drone panorama; the pattern of the crop is drawn later over it
        g = Polygon(to_b(q["ring"]))
        if not g.intersects(P.box): continue
        m = P.mask(); P.fill(m, g); m = P.down(m).astype(np.float32)[..., None] / 255; c = hexc(q["colour"]) * np.clip((lum / max(1e-3, float((lum * m).sum() / max(m.sum(), 1)))) ** .5, .8, 1.25) * (1 + .10 * r1 + .05 * mid)[..., None]
        for X in (C, S2): X += (c - X) * m
    if level > 1: return
    for q in E.get("patches", []):
        g = Polygon(to_b(q["ring"]))
        if not g.intersects(P.box): continue
        m = P.mask(); P.fill(m, g); m = cv2.GaussianBlur(P.down(m).astype(np.float32) / 255, (0, 0), 3.5 * s); k = q["surface"]; a = smooth(.36, .62, m + (.22 * r1 + .16 * r2) * np.minimum(1, 4 * m * (1.02 - m) + .25)); c = np.array(SURF[k], np.float32) * (1 + .10 * fine + .11 * mid + .10 * r1)[..., None]
        if k == "meadow": x, y = P.grid(8); c = c + (A(*SURF["fresh"]) * (1 + .10 * fine + .11 * mid)[..., None] - c) * cv2.resize(smooth(165, 340, np.hypot(x - 35, y - 14)).astype(np.float32), P.shape[::-1], interpolation=cv2.INTER_LINEAR)[..., None]   # the wet winter meadows farther out are fresher than the trodden ground at the plot
        if k == "fresh": c = c + (A(.165, .160, .058) - c) * (smooth(.22, .6, r1 + .35 * r2) * .6)[..., None]; c = c + (A(.040, .058, .020) - c) * (smooth(.20, .42, N(5, 45, 3)) * .55)[..., None]
        elif k == "lot": c = c + (A(.300, .250, .185) * (1 + .1 * fine)[..., None] - c) * (smooth(.0, .4, r2 + .4 * r1) * .55)[..., None]; c = c + (A(.085, .125, .034) - c) * (smooth(.38, .66, r2 + .5 * r1) * .7)[..., None]
        elif k in ("meadow", "dry"): o = A(.20, .165, .095) if k == "meadow" else A(.085, .108, .04); c = c + (o * (1 + .1 * fine)[..., None] - c) * (smooth(.18, .5, r1 + .35 * r2) * (.45 if k == "meadow" else .8))[..., None]; a = a * .85
        elif k == "maquis": P.scrub = np.maximum(P.scrub, a * .8); c = c + (A(.125, .145, .060) - c) * (smooth(.2, .5, r1 + .3 * r2) * .6)[..., None]
        elif k == "scrub": P.scrub = np.maximum(P.scrub, a * .5); c = c + (A(*SURF["meadow"]) - c) * smooth(-.15, .3, r1)[..., None]; c = c + (A(*SURF["soil"]) - c) * (smooth(.30, .55, r2 + .3 * r1) * .8)[..., None]; c = c + (A(.034, .047, .019) - c) * (smooth(.12, .34, N(6.5, 44, 3)) * .9)[..., None]
        elif k in ("soil", "dirt"): c = c + (A(.082, .108, .038) * (1 + .15 * fine)[..., None] - c) * (smooth(.06, .40, r2 + .55 * r1) * .8)[..., None]
        for X in (C, S2): X += (c - X) * a[..., None]


def parked(P, C):
    """cars farther away than the browser draws them: shadow, body, dark windows"""
    f = CACHE / "work/marks.npz"
    if not f.exists(): return
    z = np.load(f); c, kind = z["car"], z["car_a"]; b = P.box.bounds; k = (c[:, 0] > b[0]) & (c[:, 0] < b[2]) & (c[:, 1] > b[1]) & (c[:, 1] < b[3]) & (np.hypot(c[:, 0] - 35, c[:, 1] - 14) > 440); c, kind = c[k], kind[k]
    PAINT = [(.72, .72, .70)] * 3 + [(.36, .37, .38), (.14, .145, .15), (.02, .02, .022), (.03, .06, .16), (.30, .025, .02), (.10, .16, .22), (.42, .36, .27)]
    def box(m, q, x0, x1, w, off=0.): u = np.array([math.cos(q[3]), math.sin(q[3])]); v = np.array([-u[1], u[0]]); o = q[:2] + off * np.array([.35, .5]); cv2.fillPoly(m, [np.int32(np.round(P.uv([o + u * x0 - v * w, o + u * x1 - v * w, o + u * x1 + v * w, o + u * x0 + v * w]) * 16))], 255, cv2.LINE_AA, 4)
    def put(m, col, a): C.__iadd__((A(*col) - C) * (P.down(m).astype(np.float32) / 255 * a)[..., None])
    m = P.mask(); [box(m, q, -2.4, 2.4, 1.1, 1.) for q in c]; put(m, (.03, .03, .032), .6)
    for i, col in enumerate(PAINT):
        if i in (1, 2): continue
        m = P.mask(); [box(m, q, -2.2, 2.2, .9) for q, t in zip(c, kind) if t[1] == i or i == 0 and t[1] < 3]; put(m, col, 1.)
    m = P.mask(); [(box(m, q, .35, 1.05, .75), box(m, q, -1.75, -1.15, .75)) for q in c]; put(m, (.02, .024, .03), .75)


def tracks(P, C, S2, near, s, fine, mid, r2):
    """farm tracks: two worn lanes, a paler middle with some grass"""
    for q in extra().get("tracks", []):
        p = to_b(q["line"])
        if not near(p): continue
        t = np.r_[0, np.cumsum(np.hypot(*np.diff(p, axis=0).T))]; f = np.linspace(0, t[-1], int(t[-1] / 4) + 2); p = np.c_[np.interp(f, t, p[:, 0]), np.interp(f, t, p[:, 1])]; k = 5; pad = np.r_[np.repeat(p[:1], k, 0), p, np.repeat(p[-1:], k, 0)]; w = np.hanning(2 * k + 3)[1:-1]; w /= w.sum(); p = np.c_[np.convolve(pad[:, 0], w, "valid"), np.convolve(pad[:, 1], w, "valid")]
        m = P.mask(); P.line(m, p, q["w"]); a = P.down(m).astype(np.float32) / 255; c = np.array(SURF["track" if q.get("surface", "soil") == "soil" else "sand"], np.float32) * (1 + .10 * fine + .08 * mid)[..., None]; b = P.mask(); P.line(b, p, q["w"] * .28); g = P.down(b).astype(np.float32) / 255 * smooth(-.1, .35, r2); a = np.clip(a * (1 + .5 * r2), 0, 1) * .92
        c = c + (A(.10, .115, .05) - c) * (g * .55)[..., None]
        for X in (C, S2): X += (c - X) * a[..., None]


def yards(C, s, house, road, u, works, school, bare, N, fine, mid):
    """ground between the houses: paved strip along the walls, forecourts at the street, hedges on the plot borders, shrubs, lawn and dry earth; concrete yards between the workshops"""
    dist, lab = cv2.distanceTransformWithLabels((house < 128).astype(np.uint8), cv2.DIST_L2, 5, labelType=cv2.DIST_LABEL_CCOMP); db = dist / s; dr = cv2.distanceTransform((road < 128).astype(np.uint8), cv2.DIST_L2, 5) / s
    lab = lab.astype(np.float32); edge = ((np.abs(cv2.Sobel(lab, cv2.CV_32F, 1, 0)) + np.abs(cv2.Sobel(lab, cv2.CV_32F, 0, 1))) > 0).astype(np.float32); edge = cv2.GaussianBlur(edge, (0, 0), max(.5, .35 * s)) * smooth(1.2, 2.5, db); del dist, lab
    g1, g2, g3, g4 = N(6, 11, 3), N(13, 12, 3), N(2.4, 13, 2), N(8, 14, 3); mix = lambda a, b, t: a + (b - a) * t[..., None]; near = smooth(26, 9, db)
    pave = np.maximum(smooth(.9, -.7, db - 2.0 - 1.6 * g1), smooth(.25, .5, g4) * smooth(13, 5, dr)); shrub = np.clip(np.maximum(smooth(-.02, .28, g1 + .45 * g3), edge * (g2 > -.35)), 0, 1)
    tile = (1 + .10 * fine + .10 * g2)[..., None]; col = mix(np.broadcast_to(A(.165, .135, .09), C.shape), np.broadcast_to(A(.075, .102, .036), C.shape), smooth(-.25, .3, g2)); col = mix(col, np.broadcast_to(A(.030, .044, .017), C.shape), shrub * .85); col = mix(col, A(.215, .20, .178) * tile, pave * (1 - .8 * edge)); w = np.maximum(u * (1 - works) * (1 - bare), near * (1 - u) * .8) * (1 - .35 * u * smooth(30, 60, db)); C += (col * (1 + .10 * fine + .08 * mid)[..., None] - C) * (w * .92)[..., None]
    stain = smooth(.1, .6, g1 + .4 * g3); con = mix(A(.225, .215, .195) * tile, np.broadcast_to(A(.115, .11, .10), C.shape), np.clip(smooth(.05, .3, g2) + .5 * smooth(9, 3, dr), 0, 1)); con = mix(con, con * .72, stain); con = mix(con, np.broadcast_to(A(.085, .10, .042), C.shape), smooth(.35, .6, g4) * smooth(5, 11, db)); C += (con - C) * (u * works * .92)[..., None]
    yard = mix(A(.23, .205, .17) * tile, np.broadcast_to(A(.075, .105, .037), C.shape), smooth(.05, .3, g2)); C += (yard - C) * (u * school * .7 * (1 - works))[..., None]
    soil = mix(A(.235, .185, .13) * tile, np.broadcast_to(A(.12, .11, .06), C.shape), smooth(.2, .5, g1)); C += (soil - C) * (u * bare * .75)[..., None]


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
