"""Height model of the site -> data/site/levels.json, and the list of level jumps -> data/site/ground.json ("steps")
(python3 status/pipeline/site/survey_ground_levels.py ; run after survey_ground.py)

Fields (metres above the plaza, frame B, regular grids, bilinear):
  street   roads, sidewalks, islands: spline through 15 m nodes triangulated from road markings in two panoramas + ortho; own profile for the S street
  terrain  natural ground: thin plate through the lower envelope of the Copernicus surface model, spot heights and the sidewalk edges it meets
  yard / south / verge   the paved yards beside Bar-Yehuda, which lie below / above the road, and the slope between
  plot     lawns, beds and the ramp of our plot, stretched between plaza, sidewalk and yard
  z        the 5 m grid for everybody: the hero zone's surfaces inside, terrain outside
"""
import json, sys
from pathlib import Path

import numpy as np
from scipy import sparse
from scipy.interpolate import RectBivariateSpline
from scipy.ndimage import gaussian_filter, percentile_filter
from scipy.sparse.linalg import spsolve
from shapely.geometry import LineString, Point, Polygon, box

sys.path.insert(0, str(Path(__file__).resolve().parent))
import survey_ground_data as D
from ground_model import SITE, Field, Model

smoothstep = lambda t: (lambda t: t * t * (3 - 2 * t))(np.clip(t, 0, 1))


_SPLINE = RectBivariateSpline(D.STREET_Y, D.STREET_X, np.array(D.STREET_Z) - D.ASL0, kx=3, ky=3)


def street(x, y):
    x, y = np.broadcast_arrays(np.asarray(x, float), np.asarray(y, float)); z = _SPLINE.ev(np.clip(y, -135, 120), np.clip(x, -135, 135))
    S = np.array(D.STREET_S); u = S[-1, :2] - S[0, :2]; u /= np.hypot(*u); t = x * u[0] + y * u[1]; ip = lambda k: np.interp(t, S[:, :2] @ u, S[:, k])        # nearly straight: distance along the mean direction
    d = (x - ip(0)) * u[1] - (y - ip(1)) * u[0]; zs = ip(2) + ip(3) * np.clip(d, -12, 12)
    return z + smoothstep((x - 62) / 38) * smoothstep((-44 - y) / 16) * (zs - z)


def plate(x0, y0, h, nx, ny, P, lam, mem=0.0):
    """smooth grid through weighted points P[(x, y, z, w)]: minimises sum w2 (z - zi)2 + lam bending + mem gradient (index units)"""
    P = np.asarray(P, float); u, v = (P[:, 0] - x0) / h, (P[:, 1] - y0) / h; ok = (u >= 0) & (u <= nx - 1) & (v >= 0) & (v <= ny - 1); P, u, v = P[ok], u[ok], v[ok]
    i, j = np.minimum(u.astype(int), nx - 2), np.minimum(v.astype(int), ny - 2); a, b = u - i, v - j; n = len(P); r = np.arange(n); N = nx * ny
    A = sparse.csr_matrix((np.r_[(1 - a) * (1 - b), a * (1 - b), (1 - a) * b, a * b], (np.r_[r, r, r, r], np.r_[j * nx + i, j * nx + i + 1, (j + 1) * nx + i, (j + 1) * nx + i + 1])), (n, N)); W = sparse.diags(P[:, 3] ** 2)
    I = lambda m: sparse.identity(m, format="csr"); d1 = lambda m: sparse.diags([-1., 1.], [0, 1], (m - 1, m)); d2 = lambda m: sparse.diags([1., -2., 1.], [0, 1, 2], (m - 2, m))
    X2, Y2, XY, X1, Y1 = sparse.kron(I(ny), d2(nx)), sparse.kron(d2(ny), I(nx)), sparse.kron(d1(ny), d1(nx)), sparse.kron(I(ny), d1(nx)), sparse.kron(d1(ny), I(nx))
    M = A.T @ W @ A + lam * (X2.T @ X2 + Y2.T @ Y2 + 2 * XY.T @ XY) + mem * (X1.T @ X1 + Y1.T @ Y1) + 1e-9 * sparse.identity(N)
    return spsolve(M.tocsc(), A.T @ (P[:, 3] ** 2 * P[:, 2])).reshape(ny, nx)


def along(P, step, off=0.0):
    """points every `step` metres on a polyline, shifted to its left"""
    L = LineString(P); s = np.arange(step / 2, L.length, step); g = lambda t: np.array([L.interpolate(float(v)).coords[0] for v in np.clip(t, 0, L.length)]); Q = g(s); T = g(s + .4) - g(s - .4); T /= np.hypot(*T.T)[:, None]
    return Q + np.c_[-T[:, 1], T[:, 0]] * off


def field(x0, y0, h, z, nd=3): return dict(x0=x0, y0=y0, step=h, nx=z.shape[1], ny=z.shape[0], z=np.round(z, nd).tolist())


def dem_ground():
    """Copernicus GLO-30 is a surface model: take its lower envelope relative to the general slope"""
    Z = np.array(D.DEM, float) - D.ASL0; s = D.DEM_STEP; S0 = gaussian_filter(Z, 60 / s, mode="nearest"); r = gaussian_filter(percentile_filter(Z - S0, 25, footprint=np.hypot(*np.mgrid[-2:3, -2:3]) <= 2.01, mode="nearest"), 25 / s, mode="nearest")
    return S0 + r


def terrain(yd):
    x0, y0, h, nx, ny = -400, -420, 5, 177, 173; G = dem_ground(); X, Y = np.meshgrid(D.DEM_X0 + D.DEM_STEP * np.arange(G.shape[1]), D.DEM_Y0 + D.DEM_STEP * np.arange(G.shape[0])); R = box(-110, -115, 190, 150); C = D.CURVES
    P = [(x, y, z, .3 if not R.contains(Point(x, y)) else .2) for x, y, z in zip(X.ravel(), Y.ravel(), G.ravel())]; P += [(x, y, z, 2 * w) for x, y, z, w in D.SPOTS_TERRAIN]
    add = lambda Q, dz, w: P.extend((x, y, float(street(x, y)) + dz, w) for x, y in Q)
    add(along(C["nout"], 3, 3.2), .10, 2); add(along([(-112, -34), (-90, -28.5), (-75, -25)], 3, 4), .10, 2)                       # NW and NE sidewalks: ground meets the paving
    add([p for p in along(C["w_by"], 3, 4.5) if p[1] < -86], .10, 2); add(along(C["ss_s1"], 4, 3.5), .10, 2); add([p for p in along(C["ss_n4"], 4, 9) if p[0] > 153], .10, 2)
    add(along([(-104.7, -115.8), (-63.5, -99.7), (-38.5, -89.7), (-28.5, -86.4)], 3), .05, 1.5); add(along([(74.9, 79.5), (77.2, 77.8), (78.2, 74), (79.2, 71), (80.8, 66.5), (80.2, 62.8)], 1.5), .0, 2)   # W forecourt, E end of the turning circle
    add(along([(143.2, -48), (145.6, -53), (148.8, -60), (151.8, -66.5), (155, -68.6), (164, -67.2), (174.5, -64.2), (190, -58.6)], 2), .0, 3); Y = Field(yd)                        # path E of the parking lot
    P.extend((x, y, float(Y(x, y)) - .05, 1.5) for x, y in along([(119.6, -10), (119.3, 3), (117, 12), (114, 24), (110.5, 38), (111, 50), (109.5, 60), (104, 68), (96, 71.5), (88, 69.5), (81, 66)], 3))    # behind the yard fence
    for x in range(-135, -110, 5): add([(x, y) for y in range(-62, -30, 5)], 0, 1.5)                                              # roads leaving the zone
    for y in range(-135, -115, 5): add([(x, y) for x in range(-18, 10, 5)], 0, 1.5)
    for t in range(0, 26, 5): add([(192 + t, -72 + .3 * t + k) for k in (-4, 0, 4)], 0, 1)
    E = np.array(D.ROAD_E); e = lambda x, k: np.interp(x, E[:, 0], E[:, k])
    for x in range(232, 361, 6): P.extend((x, y, float(e(x, 3)), 1.5) for y in np.linspace(e(x, 1), e(x, 2), 5))                    # next junction E of the bridge
    return field(x0, y0, h, plate(x0, y0, h, nx, ny, P, 1.0))


def south():
    C = D.CURVES; P = [(x, y, z, 2 * w) for x, y, z, w in D.SPOTS_SOUTH]; add = lambda Q, dz, w: P.extend((x, y, float(street(x, y)) + dz, w) for x, y in Q)
    add([p for p in along(C["s_by"], 2, 2.9) if p[1] < -61 and p[0] < 52], .10, 2); add(along([(53.6, -98.2), (67.2, -98.3)], 1.5), .02, 4); add(along(C["ss_n2"], 2, .3), .0, 2); add(along(C["ss_n3"], 2, 1.4), .05, 2)
    add(along([(82, -99.9), (86, -99.3), (90.2, -97.1)], 1), .0, 4)
    add(along([(122.6, -50), (121.4, -64.5), (124.0, -73.3), (126.7, -73.1), (128.4, -82.9)], 2), .0, 2)
    return field(-10, -130, 5, plate(-10, -130, 5, 30, 18, P, .4))


def yard():
    P = [(x, y, z, 2 * w) for x, y, z, w in D.SPOTS_YARD]; Q = along([(53.0, 57.5), (59, 59.3), (63, 61.5), (69.6, 58.6), (71.2, 59.6), (76.5, 61.9), (79.8, 63.5)], 1.5); P += [(x, y, float(street(x, y)), 4) for x, y in Q]
    return field(45, -25, 5, plate(45, -25, 5, 18, 22, P, .4))


def verge():
    n = np.array(D.VERGE_N, float); X = np.arange(9, 128, 1.0); path = Polygon(next(a[4] for a in D.AREAS if a[0] == "s_path")); P = []
    for x in X:
        g = path & LineString([(x, -60), (x, -40)])
        if g.is_empty: continue
        y = g.bounds[1]; P.append((x, y, float(street(x, y)) + .13 + np.interp(x, n[:, 0], n[:, 1]), 3))
    S = np.array(D.VERGE_S, float); L = LineString(S[:, :2]); s = [L.project(Point(p)) for p in S[:, :2]]
    for t in np.arange(0, L.length, 1.0): p = L.interpolate(t); P.append((p.x, p.y, float(np.interp(t, s, S[:, 2])), 3))
    return field(5, -67.5, 2.5, plate(5, -67.5, 2.5, 57, 12, P, .15, .05))


def plot(yd):
    """beds, lawn bank and ramp: membrane between plaza edge, sidewalk and yard (0.5 m grid)"""
    C = D.CURVES; P = []; edge = np.array(C["plot_edge"]); k = lambda p: int(np.argmin(np.hypot(*(edge - np.array(p)).T))); add = lambda Q, z, w=3: P.extend((x, y, float(zz), w) for (x, y), zz in zip(Q, np.broadcast_to(z, len(Q))))
    st = lambda Q, d: np.array([float(street(*q)) + d for q in Q])
    Q = along(edge[:k((-4.6, 32.6)) + 1], .4); add(Q, st(Q, .11)); Q = along(edge[k((2.0, -5.35)):], .4); add(Q, st(Q, .11))
    Q = along(D.BALUSTRADE, .4); add(Q, -.10); f = np.array(D.FUNNEL); add([(x, D.FRONT_Y) for x in np.arange(3.4, 78.9, .4) if not f[:, 0].min() < x < f[:, 0].max()], -.05); add(along(D.FUNNEL, .3), .0)
    Q = along([D.FLIGHT_B["foot"][1], (2.886, -3.922)], .2); add(Q, np.linspace(-.98, -.05, len(Q))); add(along(D.SE_WALL, .4), -.05)
    Q = along(C["plot_se"], .4); add(Q, Field(yd)(Q[:, 0], Q[:, 1]) + .05)
    return field(-10, -14, .5, plate(-10, -14, .5, 189, 149, P, .3, 1.0))


def steps(G, M):
    """edges between neighbouring surfaces whose tops differ by more than 3 cm (kerbs of the road excepted): [x, y, z low, z high], high side on the left"""
    from shapely.ops import linemerge
    S = G["surfaces"]; g = M.poly; out = []
    for i in range(len(S)):
        for j in M.tree.query(g[i]):
            if j <= i or S[i]["ref"] == S[j]["ref"]: continue
            e = g[i].boundary.intersection(g[j].boundary)
            if e.length < .2: continue
            e = linemerge([q for q in getattr(e, "geoms", [e]) if q.geom_type == "LineString"]) if e.geom_type != "LineString" else e
            for q in getattr(e, "geoms", [e]):
                c = np.array(q.coords); s = np.unique(np.r_[np.arange(0, q.length, 1.0), [q.project(Point(p)) for p in c], q.length]); c = np.array([q.interpolate(t).coords[0] for t in s])
                a, b = M.surface_z(S[i], c[:, 0], c[:, 1]), M.surface_z(S[j], c[:, 0], c[:, 1])
                if np.abs(a - b).max() < .03: continue
                hi = i if (a - b).mean() > 0 else j; k = len(c) // 2; m = (c[k - 1] + c[k]) / 2; t = c[k] - c[k - 1]; t /= np.hypot(*t)
                if not g[hi].buffer(.002).contains(Point(m + .01 * np.array([-t[1], t[0]]))): c, a, b = c[::-1], a[::-1], b[::-1]                         # high side on the left, like the kerbs
                out.append(dict(low=S[j if hi == i else i]["id"], high=S[hi]["id"], path=np.round(np.c_[c, np.minimum(a, b), np.maximum(a, b)], 3).tolist()))
    return out


if __name__ == "__main__":
    G = json.loads((SITE / "ground.json").read_text()); xs, ys = np.arange(-130, 200.1, 2.5), np.arange(-130, 165.1, 2.5)
    F = dict(street=field(-130, -130, 2.5, street(*np.meshgrid(xs, ys)))); F["yard"] = yard(); F["terrain"], F["south"], F["verge"], F["plot"] = terrain(F["yard"]), south(), verge(), plot(F["yard"])
    T = Field(F["terrain"]); L = dict(fields=F); M = Model(L, G)
    gx, gy = np.arange(-400, 480.1, 5), np.arange(-420, 440.1, 5); X, Y = np.meshgrid(gx, gy); Z = T(X, Y); m = (X >= -110) & (X <= 190) & (Y >= -115) & (Y <= 150); Z[m] = M.ground_z(X[m], Y[m]); E = np.array(D.ROAD_E); m = (X > 190) & (X < D.BRIDGE["x1"]) & (Y > np.interp(X, E[:, 0], E[:, 1])) & (Y < np.interp(X, E[:, 0], E[:, 2])); Z[m] = D.BRIDGE["z_road"]
    L = {"_doc": "Ground heights in metres above the plaza (0.00), frame B. `z` = 5 m grid, rows from south to north, z[j][i] at (x0+i*step, y0+j*step), bilinear in between; road surface on roads, soil elsewhere, sidewalks +0.13 come on top (dz in ground.json). "
                 "`fields` = exact reference surfaces of the hero zone, see pipeline/site/ground_model.py. The bridge deck of Bar-Yehuda (145.8 < x < 227, z 2.81) is in the grid, the ground below it is fields.terrain.",
         "frame": "B", "asl0": D.ASL0, "asl_datum": "EGM2008 (Copernicus DEM)", "asl0_sigma": .5, "x0": -400, "y0": -420, "step": 5, "nx": len(gx), "ny": len(gy), "z": np.round(Z, 3).tolist(), "fields": F}
    M = Model(L, G); G["steps"] = steps(G, M)
    import survey_ground
    survey_ground.write(G)
    # smaller file: the terrain field is only needed around the hero zone
    f = F["terrain"]; i0, i1, j0, j1 = 52, 122, 56, 116; z = np.array(f["z"])[j0:j1 + 1, i0:i1 + 1]; F["terrain"] = field(-400 + 5 * i0, -420 + 5 * j0, 5, z)
    with (SITE / "levels.json").open("w") as o:
        rows = lambda d, ind: "{" + ", ".join(f"{json.dumps(k)}: {json.dumps(v)}" for k, v in d.items() if k != "z") + ', "z": [\n' + ",\n".join(ind + json.dumps(r, separators=(",", ":")) for r in d["z"]) + "]}"
        o.write("{\n" + ",\n".join(f"{json.dumps(k)}: {json.dumps(v)}" for k, v in L.items() if k not in ("z", "fields")) + ',\n"z": [\n' + ",\n".join(json.dumps(r, separators=(",", ":")) for r in L["z"]) + '],\n"fields": {\n' + ",\n".join(f"{json.dumps(k)}: {rows(v, '')}" for k, v in F.items()) + "}\n}\n")
    json.loads((SITE / "levels.json").read_text()); print("levels.json", round((SITE / "levels.json").stat().st_size / 1024), "kB   z", Z.min(), Z.max(), "  steps", len(G["steps"]))
