"""Ground heights around the building.  Frame B, metres, plaza = 0.00.

    from ground_model import ground_z, top_z, surface_z, street_z, surfaces, surface_at

    ground_z(x, y)          reference level: road surface, natural soil, plaza ... (scalar or arrays).  Inside the hero zone it follows the
                            surveyed areas of data/site/ground.json exactly (walls are sharp), outside it reads the 5 m grid.
    top_z(x, y)             the same plus the build-up `dz` of the surface that covers the point: what a foot or a wheel stands on
    surface_z(s, x, y)      top of surface `s` (dict or id), also valid beyond its outline: use it for all vertices of that surface
    street_z(x, y)          road level (dz 0), smooth everywhere: use it for markings, kerbs, poles, vehicles on the road
    grid_z(x, y)            plain bilinear lookup in the 5 m grid
    surface_at(x, y)        the surface dict that covers the point, None outside the hero zone
    drawn_z(x, y)           height of the triangles of assets/geo/site_ground.glb.  Where soil ends above or below a paving the survey has a sharp step, but the
                            ground is drawn as a bank: things that stand on the soil need this height.  top_z where nothing is drawn (our plot, outside the zone)

Data: data/site/levels.json (height fields), data/site/ground.json (areas).  numpy + shapely only.
"""
import json, os
from pathlib import Path

import numpy as np
from shapely import STRtree, points, polygons
from shapely.geometry import Polygon

SITE = Path(os.environ.get("GROUND_SITE_DIR") or Path(__file__).resolve().parents[2] / "data/site")
MESH = Path(os.environ.get("GROUND_MESH") or Path(__file__).resolve().parents[2] / "assets/geo/site_ground.glb")


class Field:
    """regular grid, bilinear, clamped at the border"""
    def __init__(self, d): self.x0, self.y0, self.h, self.z = d["x0"], d["y0"], d["step"], np.asarray(d["z"], float)

    def __call__(self, x, y):
        ny, nx = self.z.shape; u = np.clip((np.asarray(x, float) - self.x0) / self.h, 0, nx - 1); v = np.clip((np.asarray(y, float) - self.y0) / self.h, 0, ny - 1)
        i, j = np.minimum(u.astype(int), nx - 2), np.minimum(v.astype(int), ny - 2); a, b = u - i, v - j; z = self.z
        return (z[j, i] * (1 - a) + z[j, i + 1] * a) * (1 - b) + (z[j + 1, i] * (1 - a) + z[j + 1, i + 1] * a) * b


def rise(r, x, y):
    """crossing ramp r: 0 at the dropped kerb .. 1 where the paving has reached its full height; 1 outside the ramp"""
    x, y = np.broadcast_arrays(np.asarray(x, float), np.asarray(y, float)); P = np.array(r["path"], float); best = np.full(x.shape, np.inf); at = np.zeros(x.shape); s = 0.0
    for a, b in zip(P, P[1:]):
        l = np.hypot(*(b - a)); u = np.clip(((x - a[0]) * (b[0] - a[0]) + (y - a[1]) * (b[1] - a[1])) / l ** 2, 0, 1); d = np.hypot(x - a[0] - u * (b[0] - a[0]), y - a[1] - u * (b[1] - a[1]))
        at = np.where(d < best, s + u * l, at); best = np.minimum(d, best); s += l
    return np.clip(best / r["depth"] + np.maximum(np.maximum(r["s"][0] - at, at - r["s"][1]), 0) / r["flare"], 0, 1)


class Model:
    def __init__(self, levels, ground):
        self.f = {k: Field(v) for k, v in levels["fields"].items()}; self.grid = Field(levels) if "z" in levels else None
        self.zone = ground["zone"]; self.surfaces = ground["surfaces"]; self.by_id = {s["id"]: s for s in self.surfaces}; self.stairs = ground["stairs"]; self.ramps = {r["id"]: r for r in ground.get("ramps", [])}
        self.poly = [Polygon(s["poly"], s["holes"]) for s in self.surfaces]; self.tree = STRtree(self.poly); base = lambda i: i.split("~")[0].split(".")[0]
        self.mouths = [(set(m["ids"]), np.array(m["p"], float), np.array(sorted({s["dz"] for s in self.surfaces if base(s["id"]) in m["ids"]}))) for m in levels.get("mouths", [])]

    def ref(self, name, x, y):
        x, y = np.broadcast_arrays(np.asarray(x, float), np.asarray(y, float))
        if name == "plaza": return np.zeros(x.shape)
        if name == "stairs":                                                   # inclined plane through the nosings of the nearest flight
            best = None
            for f in self.stairs:
                a, b = np.array(f["foot"], float); d = (f["risers"] - 1) * f["tread"]; s = (x - a[0]) * f["up"][0] + (y - a[1]) * f["up"][1]; t = b - a; L = np.hypot(*t); u = ((x - a[0]) * t[0] + (y - a[1]) * t[1]) / L
                off = np.maximum(np.maximum(-u, u - L), 0); r = (f["z_top"] - f["z_foot"]) / f["risers"]; z = np.clip(f["z_foot"] + r + (f["z_top"] - f["z_foot"] - r) * s / d, f["z_foot"], f["z_top"])
                best = (off, z) if best is None else (np.minimum(off, best[0]), np.where(off < best[0], z, best[1]))
            return best[1]
        return self.f[name](x, y)

    def mouth(self, i, dz, x, y):
        """correction near the drive of a yard for a surface or a kerb line (id i, dz above the reference field): it meets the pavement there without a step.  All parts of a
        drive follow the same curve, so that the kerbs and strips beside it sink into the pavement together with it"""
        x, y, dz = np.broadcast_arrays(np.asarray(x, float), np.asarray(y, float), np.asarray(dz, float)); out = np.zeros(x.shape); i = i.split("/")[0].split("~")[0].split(".")[0]
        for ids, p, own in self.mouths:
            if i not in ids: continue
            m = (x > p[:, 0].min() - 5) & (x < p[:, 0].max() + 5) & (y > p[:, 1].min() - 5) & (y < p[:, 1].max() + 5)
            if not m.any(): continue
            d = np.hypot(x[m][:, None] - p[:, 0], y[m][:, None] - p[:, 1]); w = 1 / (d + .01) ** 4; t = (w * p[:, 2]).sum(1) / w.sum(1); u = np.clip(d.min(1) / np.maximum(1.5, 14 * np.abs(t[:, None] - own).max(1)), 0, 1); out[m] = (t - dz[m]) * (1 - u * u * (3 - 2 * u))
        return out

    def dz(self, s, x, y):
        """build-up of surface s above its reference; not constant at the dropped kerbs of the crossings"""
        if self.mouths and s["ref"] in ("south", "yard"): return s["dz"] + self.mouth(s["id"], s["dz"], x, y)
        return s["dz"] * rise(self.ramps[s["ramp"]], x, y) if "ramp" in s else s["dz"]

    def index(self, x, y):
        """index of the covering surface, -1 outside"""
        x, y = np.atleast_1d(np.asarray(x, float)).ravel(), np.atleast_1d(np.asarray(y, float)).ravel(); out = np.full(len(x), -1)
        q, s = self.tree.query(points(x, y), predicate="intersects"); out[q[::-1]] = s[::-1]; return out

    def _eval(self, x, y, top):
        x, y = np.broadcast_arrays(np.asarray(x, float), np.asarray(y, float)); sh = x.shape; x, y = x.ravel(), y.ravel(); k = self.index(x, y); z = np.zeros(len(x)); o = k < 0
        if o.any(): z[o] = self.grid(x[o], y[o])
        for i in np.unique(k[~o]):
            m = k == i; s = self.surfaces[i]; z[m] = self.ref(s["ref"], x[m], y[m]) + (self.dz(s, x[m], y[m]) if top else 0)
        return z.reshape(sh) if sh else float(z[0])

    def ground_z(self, x, y): return self._eval(x, y, False)
    def top_z(self, x, y): return self._eval(x, y, True)

    def surface_z(self, s, x, y):
        s = self.by_id[s] if isinstance(s, str) else s; z = self.ref(s["ref"], x, y) + self.dz(s, x, y); return z if np.ndim(z) else float(z)


class Drawn:
    """the triangles of the drawn ground seen from above"""
    def __init__(self, path):
        b = path.read_bytes(); n = int.from_bytes(b[12:16], "little"); g = json.loads(b[20:20 + n]); T = []
        def acc(i):
            a = g["accessors"][i]; v = g["bufferViews"][a["bufferView"]]; o = 28 + n + v.get("byteOffset", 0) + a.get("byteOffset", 0); t = np.dtype({5126: "<f4", 5125: "<u4", 5123: "<u2"}[a["componentType"]]); c = {"SCALAR": 1, "VEC3": 3}[a["type"]]; s = v.get("byteStride") or c * t.itemsize
            return np.ndarray((a["count"], c), t, b, o, (s, t.itemsize))
        for d in g["nodes"]:
            if "mesh" in d and "/rt" not in d["name"]:
                for q in g["meshes"][d["mesh"]]["primitives"]: P = acc(q["attributes"]["POSITION"]); T.append(np.stack([P[:, 0], -P[:, 2], P[:, 1]], 1)[acc(q["indices"]).ravel()].reshape(-1, 3, 3).astype(float))
        T = np.concatenate(T); a, e, f = T[:, 0], T[:, 1] - T[:, 0], T[:, 2] - T[:, 0]; k = e[:, 0] * f[:, 1] - e[:, 1] * f[:, 0]; m = k > 1e-7                       # faces that look up
        self.a, self.k, T = a[m], k[m], T[m]; self.e, self.f = e[m], f[m]; self.tree = STRtree(polygons(T[:, :, :2]))

    def __call__(self, x, y):
        """height of the uppermost face, nan where there is none"""
        x, y = np.atleast_1d(np.asarray(x, float)).ravel(), np.atleast_1d(np.asarray(y, float)).ravel(); q, t = self.tree.query(points(x, y), predicate="intersects"); a, e, f = self.a[t], self.e[t], self.f[t]
        u, v = x[q] - a[:, 0], y[q] - a[:, 1]; i, j = (u * f[:, 1] - v * f[:, 0]) / self.k[t], (v * e[:, 0] - u * e[:, 1]) / self.k[t]; z = np.full(len(x), -np.inf); np.maximum.at(z, q, a[:, 2] + i * e[:, 2] + j * f[:, 2])
        return np.where(np.isfinite(z), z, np.nan)


_m = _d = None


def model():
    global _m
    if _m is None: _m = Model(json.loads((SITE / "levels.json").read_text()), json.loads((SITE / "ground.json").read_text()))
    return _m


def _s(z): return z if np.ndim(z) else float(z)
def ground_z(x, y): return model().ground_z(x, y)
def top_z(x, y): return model().top_z(x, y)
def surface_z(s, x, y): return model().surface_z(s, x, y)
def street_z(x, y): return _s(model().f["street"](x, y))
def grid_z(x, y): return _s(model().grid(x, y))
def surfaces(): return model().surfaces


def drawn_z(x, y):
    global _d
    if _d is None: _d = Drawn(MESH)
    t = np.asarray(model().top_z(x, y), float); z = _d(*np.broadcast_arrays(x, y)).reshape(t.shape); return _s(np.where(np.isnan(z), t, z)) if t.ndim else float(t if np.isnan(z) else z)


def surface_at(x, y): k = model().index(x, y)[0]; return model().surfaces[k] if k >= 0 else None


if __name__ == "__main__":
    import sys
    x, y = map(float, sys.argv[1:3]); s = surface_at(x, y)
    print(f"ground {ground_z(x, y):+.3f}  top {top_z(x, y):+.3f}  street {street_z(x, y):+.3f}  grid {grid_z(x, y):+.3f}  surface {s and (s['id'], s['kind'], s['ref'], s['dz'])}")
