"""Ground heights from the hero zone to the horizon, frame B, metres above the plaza (no earth curvature here, see drop()).

    from far_terrain import terrain
    T = terrain()            # cached
    T.z(x, y)                bare ground (Copernicus DSM without buildings and trees; near the building the surveyed heights of ground_model)
    T.dsm(x, y)              surface model as delivered
    drop(r)                  how far a point at distance r sinks below the tangent plane (earth curvature minus refraction)

Copernicus DEM GLO-30 (c) DLR e.V. 2010-2014 and (c) Airbus Defence and Space GmbH 2014-2018, provided under COPERNICUS by the European Union and ESA.
"""
import json, math, os, pickle, sys
from pathlib import Path
import numpy as np
from scipy import ndimage as ndi

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "lib")]
import frames as FR
from far_osm import CACHE

SITE = HERE.parents[1] / "data/site"
R_EARTH, REFRACTION = 6371000.0, 0.13
CENTRE = (35.0, 14.0)                                     # middle of the building in B


def drop(r): return np.asarray(r, float) ** 2 / (2 * R_EARTH) * (1 - REFRACTION)


def b2en_np(x, y):
    bx, by = math.radians(FR._F["building_frame"]["x_bearing_deg"]), math.radians(FR._F["building_frame"]["y_bearing_deg"]); E0, N0 = FR._F["origin_local_EN"]
    return E0 + np.asarray(x) * math.sin(bx) + np.asarray(y) * math.sin(by), N0 + np.asarray(x) * math.cos(bx) + np.asarray(y) * math.cos(by)


def en2b_np(e, n):
    bx, by = math.radians(FR._F["building_frame"]["x_bearing_deg"]), math.radians(FR._F["building_frame"]["y_bearing_deg"]); E0, N0 = FR._F["origin_local_EN"]; de, dn = np.asarray(e) - E0, np.asarray(n) - N0
    return de * math.sin(bx) + dn * math.cos(bx), de * math.sin(by) + dn * math.cos(by)


_tr = {}
def b2ll_np(x, y, crs=4326):
    from pyproj import Transformer
    if crs not in _tr: _tr[crs] = Transformer.from_crs(2039, crs, always_xy=True)
    e, n = b2en_np(x, y); o = FR._F["local_EN_origin"]; return _tr[crs].transform(e + o["itm_E0"], n + o["itm_N0"])


class Dsm:
    TILES = ("N32_00_E034_00", "N32_00_E035_00", "N33_00_E035_00")

    def __init__(self):
        import rasterio
        self.t = []
        for k in self.TILES:
            with rasterio.open(CACHE / f"dem/Copernicus_DSM_COG_10_{k}_DEM.tif") as r: self.t.append((r.bounds, r.transform, r.read(1)))

    def __call__(self, lon, lat):
        lon, lat = np.broadcast_arrays(np.asarray(lon, float), np.asarray(lat, float)); out = np.zeros(lon.shape)
        for b, T, A in self.t:
            m = (lon >= b.left) & (lon < b.right) & (lat > b.bottom) & (lat <= b.top)
            if m.any(): out[m] = ndi.map_coordinates(A, [(lat[m] - T.f) / T.e - .5, (lon[m] - T.c) / T.a - .5], order=1, mode="nearest")
        return out


class Grid:
    """regular grid centred on CENTRE, bilinear"""
    def __init__(self, half, h):
        n = int(round(2 * half / h)) + 1; self.h, self.half, self.n = h, half, n; self.x0, self.y0 = CENTRE[0] - half, CENTRE[1] - half
        self.X, self.Y = np.meshgrid(self.x0 + np.arange(n) * h, self.y0 + np.arange(n) * h)

    def at(self, Z, x, y, order=1): return ndi.map_coordinates(Z, [(np.asarray(y, float) - self.y0) / self.h, (np.asarray(x, float) - self.x0) / self.h], order=order, mode="nearest")

    def inside(self, x, y, margin=0): return (np.abs(np.asarray(x) - CENTRE[0]) < self.half - margin) & (np.abs(np.asarray(y) - CENTRE[1]) < self.half - margin)


def bare(Z, h, win, sigma_trend, sigma):
    """lower envelope of a surface model: grey opening of the residual against a smooth trend, so that slopes are not cut"""
    t = ndi.gaussian_filter(Z, sigma_trend / h); r = Z - t; k = max(3, int(round(win / h)) | 1); f = np.hypot(*np.mgrid[-(k // 2):k // 2 + 1, -(k // 2):k // 2 + 1]) <= k / 2
    return t + ndi.gaussian_filter(np.minimum(r, ndi.grey_opening(r, footprint=f)), sigma / h)


class Terrain:
    def __init__(self):
        L = json.loads((SITE / "levels.json").read_text()); self.asl0 = L["asl0"]; dsm = Dsm(); self.g = []
        lv = np.asarray(L["z"], float); self.lev = (L["x0"], L["y0"], L["step"], lv)
        for half, h, win, trend, sig in ((3600, 10, 60, 90, 12), (13000, 30, 90, 150, 24), (48000, 100, 0, 0, 0)):
            G = Grid(half, h); Z = dsm(*b2ll_np(G.X, G.Y)) - self.asl0; S = Z.copy()
            if win: Z = bare(ndi.gaussian_filter(Z, 8 / h), h, win, trend, sig)
            self.g.append([G, Z.astype("f4"), S.astype("f4")])
        G, Z, S = self.g[0]; x0, y0, st, q = self.lev; ny, nx = q.shape                       # surveyed heights near the building, blended over the outer 90 m
        u, v = (G.X - x0) / st, (G.Y - y0) / st; e = np.minimum(np.minimum(u, nx - 1 - u), np.minimum(v, ny - 1 - v)) * st; w = np.clip(e / 90, 0, 1); w = w * w * (3 - 2 * w)
        m = e > 0; Q = ndi.map_coordinates(q, [v[m], u[m]], order=1, mode="nearest"); Z[m] = Z[m] * (1 - w[m]) + Q * w[m]
        f = SITE / "far.json"; P = np.array(json.loads(f.read_text()).get("ground", []) if f.exists() else [], float).reshape(-1, 3)         # feet of buildings read off the panorama: the elevation data still contains part of the houses
        if len(P):
            x, y = en2b_np(P[:, 0], P[:, 1]); dz = np.clip(P[:, 2] - G.at(Z, x, y), -12, 0); a = np.zeros_like(Z); b = np.zeros_like(Z)
            for i, j, k in zip(x, y, dz): g = np.exp(-((G.X - i) ** 2 + (G.Y - j) ** 2) / (2 * 30. ** 2)); a += g * k; b += g
            Z += (a / np.maximum(1, b)).astype(Z.dtype)

    def near(self, x, y):
        """5 m survey grid and its weight"""
        x0, y0, st, q = self.lev; ny, nx = q.shape; u, v = (np.asarray(x, float) - x0) / st, (np.asarray(y, float) - y0) / st; e = np.minimum(np.minimum(u, nx - 1 - u), np.minimum(v, ny - 1 - v)) * st; w = np.clip(e / 90, 0, 1)
        return ndi.map_coordinates(q, [v, u], order=1, mode="nearest"), w * w * (3 - 2 * w)

    def _at(self, k, x, y):
        x, y = np.broadcast_arrays(np.asarray(x, float), np.asarray(y, float)); G2, *A2 = self.g[2]; z = G2.at(A2[k], x, y)
        for i, band in ((1, 1500), (0, 400)):
            G, *A = self.g[i]; d = np.maximum(np.abs(x - CENTRE[0]), np.abs(y - CENTRE[1])); w = np.clip((G.half - d) / band, 0, 1); m = w > 0
            if m.any(): z[m] = z[m] * (1 - w[m]) + G.at(A[k], x[m], y[m]) * w[m]
        return z

    def z(self, x, y):
        xx, yy = np.broadcast_arrays(np.atleast_1d(np.asarray(x, float)), np.atleast_1d(np.asarray(y, float))); z = self._at(0, xx, yy); q, w = self.near(xx, yy); z = z * (1 - w) + q * w
        return z if np.ndim(x) or np.ndim(y) else float(z[0])

    def dsm(self, x, y): z = self._at(1, np.atleast_1d(x), np.atleast_1d(y)); return z if np.ndim(x) or np.ndim(y) else float(z[0])


def terrain(refresh=False):
    p = CACHE / "work/terrain.pkl"; stamp = (os.path.getmtime(SITE / "levels.json"), os.path.getmtime(SITE / "far.json") if (SITE / "far.json").exists() else 0, FR._F["origin_local_EN"], os.path.getmtime(__file__))
    if p.exists() and not refresh:
        d = pickle.loads(p.read_bytes())
        if d[0] == stamp: T = Terrain.__new__(Terrain); T.__dict__.update(d[1]); return T
    T = Terrain(); p.write_bytes(pickle.dumps((stamp, T.__dict__))); return T


def viewshed(T, eye=120., margin=12., na=1440, rmax=47500.):
    """(azimuths, radii, visible) seen from high above the building; used to spend triangles only where somebody can look"""
    az = (np.arange(na) + .5) / na * 2 * np.pi; r = np.geomspace(100, rmax, 520); R, A_ = np.meshgrid(r, az); x, y = CENTRE[0] + R * np.cos(A_), CENTRE[1] + R * np.sin(A_)
    h = T.dsm(x, y) - drop(R); t = (h - eye) / R; mx = np.maximum.accumulate(t, axis=1); v = t + margin / R >= mx; return az, r, ndi.binary_dilation(v, iterations=2)


def sunvis(T, n=160, half=12000.):
    """local sunrise and sunset (hours / 24, half floats) behind the hills on 21 April for n x n places; sun path = work/sun.json, written by src/render/sky/solar.js"""
    S = np.array(json.loads((CACHE / "work/sun.json").read_text())); g = (np.arange(n) + .5) / n * 2 * half - half; X, Y = np.meshgrid(CENTRE[0] + g, CENTRE[1] + g); z0 = T.z(X, Y) + 6; out = np.zeros((n, n, 2), np.float32); r = np.geomspace(60, 24000, 46)
    for k, (S_, sign) in enumerate(((S[S[:, 0] < 12.6], 1), (S[S[:, 0] >= 12.6], -1))):
        w = S_[(S_[:, 2] > -.5) & (S_[:, 2] < 32)]; A = np.linspace(w[:, 1].min(), w[:, 1].max(), 9); Hz = []
        for az in A:
            b = np.radians(az - FR._F["building_frame"]["x_bearing_deg"]); ux, uy = np.cos(b), -np.sin(b); h = np.full((n, n), -.6, np.float32)
            for q in r: h = np.maximum(h, np.degrees(np.arctan2(T._at(0, X + ux * q, Y + uy * q) - drop(q) - z0, q)))
            Hz.append(h)
        Hz = np.stack(Hz); t = np.full((n, n), np.nan, np.float32)
        for hour, az, el in (w if sign > 0 else w[::-1]):                                # first minute after sunrise / last before sunset
            f = np.clip((az - A[0]) / (A[-1] - A[0]) * 8, 0, 7.999); i = int(f); h = Hz[i] * (1 - f + i) + Hz[i + 1] * (f - i); m = np.isnan(t) & (el > h); t[m] = hour - .5 * .05 * sign
        t[np.isnan(t)] = 12.6; out[..., k] = ndi.gaussian_filter(t, .6)
    return (out / 24).astype(np.float16).view(np.uint16)


def horizon(T, eye=26., na=720):
    """elevation angle (degrees) of the real skyline per bearing, from mid height of the building"""
    b = np.radians(np.arange(na) / na * 360); r = np.geomspace(250, 47500, 700); R, B = np.meshgrid(r, b); e0, n0 = b2en_np(*CENTRE); x, y = en2b_np(e0 + R * np.sin(B), n0 + R * np.cos(B)); return np.degrees(np.arctan2(T.dsm(x, y) - drop(R) - eye, R)).max(1)


def water_levels(T):
    """[(polygon, level)] of lakes and ponds"""
    from far_ground import geo
    out = []
    for t, q in geo()["water"]:
        c = q.centroid; d = math.hypot(c.x - CENTRE[0], c.y - CENTRE[1])
        if q.area < 900 or d > 12000: continue
        p = np.asarray((q.exterior if q.geom_type == "Polygon" else max(q.geoms, key=lambda g: g.area).exterior).coords); out.append((q, float(np.percentile(T.z(p[:, 0], p[:, 1]), 20)) - .25))
    return out


def mesh(T, scale=1.0):
    """adaptive triangle net: vertices (x, y, z) with earth curvature, triangles; hole = the hero ground, whose edge heights are met exactly"""
    import ground_model as gm
    from scipy.spatial import Delaunay
    from shapely import contains_xy
    from shapely.ops import unary_union
    M = gm.model(); U = unary_union([p.buffer(.02) for p in M.poly]).buffer(-.02).simplify(.05); U = max(getattr(U, "geoms", [U]), key=lambda g: g.area); L = U.exterior; n = int(L.length); s = np.arange(n) / n * L.length
    E = np.array([L.interpolate(q).coords[0] for q in s]); E = np.concatenate([E, np.asarray(L.coords)[:-1]]); _, k = np.unique(np.round(E, 2), axis=0, return_index=True); E = E[np.sort(k)]; c = np.array([U.centroid.x, U.centroid.y]); I = c + (E - c) * (1 - .15 / np.hypot(*(E - c).T))[:, None]
    ze = np.array([float(M.ground_z(*q)) for q in I]); print("hero edge", len(E), "z %.2f..%.2f" % (ze.min(), ze.max()))
    az, vr, vis = viewshed(T); P = []; r, i = 150., 0; rng = np.random.default_rng(5)
    while r < 47000:
        d = np.interp(np.log(r), np.log([150, 400, 900, 1600, 3000, 6000, 12000, 47000]), [6, 10, 18, 30, 48, 95, 190, 620]) * scale; m = int(round(2 * np.pi * r / d)); a = (np.arange(m) + (i % 2) * .5) / m * 2 * np.pi; j = np.clip(np.searchsorted(vr, r), 0, len(vr) - 1); v = vis[(a / (2 * np.pi) * len(az)).astype(int) % len(az), j]
        keep = v | ((np.arange(m) % 4 == 0) & (i % 4 == 0)) | (r < 500); rr = r + d * .22 * rng.uniform(-1, 1, m); P.append(np.c_[CENTRE[0] + rr * np.cos(a), CENTRE[1] + rr * np.sin(a)][keep]); r += d * .9; i += 1
    a = np.arange(180) / 180 * 2 * np.pi; P.append(np.c_[CENTRE[0] + 47400 * np.cos(a), CENTRE[1] + 47400 * np.sin(a)]); P = np.concatenate(P)
    from shapely import distance, points
    g = points(P); dU = distance(g, U); P = P[(dU > 3.5)]
    for off, st in ((1.4, 2.), (4.5, 4.)): q = U.buffer(off, join_style=2).exterior; P = np.concatenate([P[distance(points(P), q) > .45 * st], [q.interpolate(t).coords[0] for t in np.arange(0, q.length, st)]])
    V = np.concatenate([E, P]); z = T.z(V[:, 0], V[:, 1]); tz = T.z(E[:, 0], E[:, 1])
    from scipy.spatial import cKDTree
    d, k = cKDTree(E).query(V); w = np.exp(-(d / 7.) ** 2); z = z + (ze - tz)[k] * w; z[:len(E)] = ze
    for q, lv in water_levels(T): b = q.bounds; m = (V[:, 0] > b[0]) & (V[:, 0] < b[2]) & (V[:, 1] > b[1]) & (V[:, 1] < b[3]); m[m] = contains_xy(q, V[m, 0], V[m, 1]); z[m] = lv
    far = np.hypot(*(V - CENTRE).T); sea = (T.dsm(V[:, 0], V[:, 1]) + T.asl0 < .6) & (far > 3500); z[sea] = -T.asl0
    D = Delaunay(V); t = D.simplices; m = V[t].mean(1); t = t[~contains_xy(U.buffer(-.02), m[:, 0], m[:, 1])]; a = V[t]; ar = (a[:, 1, 0] - a[:, 0, 0]) * (a[:, 2, 1] - a[:, 0, 1]) - (a[:, 2, 0] - a[:, 0, 0]) * (a[:, 1, 1] - a[:, 0, 1]); t = t[np.abs(ar) > 1e-3]; ar = ar[np.abs(ar) > 1e-3]; t[ar < 0] = t[ar < 0][:, ::-1]
    # normals of the smooth ground, before the curvature is applied
    h = np.clip(far * .012, 3, 300); gx = (T.z(V[:, 0] + h, V[:, 1]) - T.z(V[:, 0] - h, V[:, 1])) / (2 * h); gy = (T.z(V[:, 0], V[:, 1] + h) - T.z(V[:, 0], V[:, 1] - h)) / (2 * h); gx[sea] = gy[sea] = 0; N = np.c_[-gx, -gy, np.ones(len(V))]; N /= np.linalg.norm(N, axis=1)[:, None]
    return np.c_[V, z - drop(far)], N, t


if __name__ == "__main__":
    from far_terrain import terrain, bare                  # so that the cache holds the classes of the importable module
    T = terrain("--refresh" in sys.argv); G, Z, S = T.g[0]; print("asl0", T.asl0, [(g[0].half, g[0].h, round(float(g[1].min()), 1), round(float(g[1].max()), 1)) for g in T.g])
    q, w = T.near(G.X, G.Y); m = w > .99; d = (bare(S, 10, 60, 90, 12) - q)[m]; print("bare DSM minus survey: mean %.2f, median %.2f, sigma %.2f" % (d.mean(), np.median(d), d.std()))
    from far_terrain import mesh, horizon, sunvis
    if "--sun" in sys.argv: v = sunvis(T); np.save(CACHE / "work/sunvis.npy", v); h = v.view(np.float16) * 24.; print("sunrise, sunset at the building %.2f %.2f, earliest sunset %.2f, latest %.2f" % (*h[80, 80], h[..., 1].min(), h[..., 1].max())); sys.exit()
    V, N, t = mesh(T); r = np.hypot(V[:, 0] - 35, V[:, 1] - 14)[t].min(1); print("vertices", len(V), "triangles", len(t), "by distance", np.histogram(r, [0, 300, 700, 1500, 3000, 6000, 12000, 50000])[0]); H = horizon(T); np.savez(CACHE / "work/terrain_mesh.npz", V=V.astype("f4"), N=N.astype("f4"), t=t.astype("u4"), H=H)
    print("skyline every 30 deg of bearing", H[::60].round(1))
