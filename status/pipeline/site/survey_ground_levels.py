"""Height model of the site -> data/site/levels.json, and the list of level jumps -> data/site/ground.json ("steps")
(python3 status/pipeline/site/survey_ground_levels.py ; run after survey_ground.py)

Fields (metres above the plaza, frame B, regular grids, bilinear):
  street   roads, sidewalks, islands: spline through 15 m nodes triangulated from road markings in two panoramas + ortho; own profile for the S street
  terrain  natural ground: thin plate through the lower envelope of the Copernicus surface model, spot heights and the sidewalk edges it meets
  yard / south / verge   the paved yards beside Bar-Yehuda, which lie below / above the road, and the slope between
  plot     lawns, beds and the ramp of our plot, stretched between plaza, sidewalk and the retaining wall towards the yard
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
import survey_ground_place as place                 # may move D, therefore before anything reads it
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
    x0, y0, h, nx, ny = -400 - place.S[0], -420 - place.S[1], 5, 177, 173; G = dem_ground(); X, Y = np.meshgrid(D.DEM_X0 + D.DEM_STEP * np.arange(G.shape[1]), D.DEM_Y0 + D.DEM_STEP * np.arange(G.shape[0])); R = box(D.ZONE[0], D.ZONE[2], D.ZONE[1], D.ZONE[3]); C = D.CURVES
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
    return field(45, -25, 2.5, plate(45, -25, 2.5, 35, 43, P, 1.6))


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
    """beds, lawn bank and ramp: membrane between plaza edge, sidewalk and south-east border (0.5 m grid), guide lines in PLOT["levels"]"""
    P = []; Y = Field(yd); base = dict(street=street, yard=Y, abs=lambda x, y: 0 * x, lawn_se=lambda x, y: np.interp(y + place.S[1], *np.array(D.LAWN_SE).T))
    for path, kind, v, h in D.PLOT["levels"]:
        Q = along(path, h); t = np.linspace(0, 1, len(Q)); (k0, k1), (v0, v1) = (a if isinstance(a, tuple) else (a, a) for a in (kind, v)); P += [(x, y, z, 3) for (x, y), z in zip(Q, (1 - t) * (base[k0](*Q.T) + v0) + t * (base[k1](*Q.T) + v1))]
    x0, y0, nx, ny = D.PLOT["grid"]; return field(x0, y0, .5, plate(x0, y0, .5, nx, ny, P, .3, 1.0))


def thin(P, tol=.002):
    """drop vertices of a polyline (any dimension) that lie within tol of the straight line"""
    if len(P) < 3: return P
    a, d = P[0], P[-1] - P[0]; u = np.clip((P[:, :2] - a[:2]) @ d[:2] / max(d[:2] @ d[:2], 1e-12), 0, 1); e = np.abs(P - a - u[:, None] * d).max(1); k = int(e.argmax())
    return np.r_[thin(P[:k + 1], tol)[:-1], thin(P[k:], tol)] if e[k] > tol else P[[0, -1]]


def steps(G, M):
    """vertical faces between neighbouring surfaces (kerbs excepted, they close their own edge): [x, y, z low, z high], high side on the left"""
    from shapely import unary_union
    from shapely.ops import linemerge
    S = G["surfaces"]; g = M.poly; out = []; kerb = unary_union([LineString(c["path"] + c["path"][:1] if c["closed"] else c["path"]).buffer(.03) for c in G["curbs"]])
    for i in range(len(S)):
        for j in M.tree.query(g[i]):
            if j <= i or S[i]["ref"] == S[j]["ref"] and S[i]["dz"] == S[j]["dz"] and S[i].get("ramp") == S[j].get("ramp"): continue
            e = g[i].boundary.intersection(g[j].boundary)
            if S[i]["ref"] == S[j]["ref"] and not e.is_empty: e = e.difference(kerb)
            e = [q for q in getattr(e, "geoms", [e]) if q.geom_type == "LineString"]
            if sum(q.length for q in e) < .05: continue
            e = linemerge(e) if len(e) > 1 else e[0]
            for q in getattr(e, "geoms", [e]):
                c = np.array(q.coords); s = np.unique(np.round(np.r_[np.arange(0, q.length, 1.0), [q.project(Point(p)) for p in c], q.length], 4)); c = np.array([q.interpolate(t).coords[0] for t in s])
                xb = G["bridge"]["x0"]; under = "terrain" in (S[i]["ref"], S[j]["ref"]) and S[i]["ref"] != S[j]["ref"]
                if under and c[:, 0].min() < xb < c[:, 0].max(): c = np.concatenate([np.r_[[p], [p + (n - p) * (xb - p[0]) / (n[0] - p[0])]] if (p[0] - xb) * (n[0] - xb) < 0 else [p] for p, n in zip(c, c[1:])] + [c[-1:]]); s = np.r_[0, np.cumsum(np.hypot(*np.diff(c, axis=0).T))]
                a, b = M.surface_z(S[i], c[:, 0], c[:, 1]), M.surface_z(S[j], c[:, 0], c[:, 1]); d = a - b
                if np.abs(d).max() < .008: continue
                t = np.diff(c, axis=0); m = (c[1:] + c[:-1]) / 2 + .01 * np.c_[-t[:, 1], t[:, 0]] / np.diff(s)[:, None]; k = np.argsort(-np.diff(s))[:9]                # which side is on the left: vote of the longest pieces
                left = i if sum(g[i].distance(Point(p)) < g[j].distance(Point(p)) for p in m[k]) * 2 > len(k) else j
                Q = np.c_[c, a, b]; cut = [k for k in range(1, len(d)) if d[k - 1] * d[k] < 0]                                  # the higher side changes: separate pieces
                for k in cut[::-1]: u = d[k - 1] / (d[k - 1] - d[k]); Q = np.insert(Q, k, Q[k - 1] + (Q[k] - Q[k - 1]) * u, 0)
                k = [0, *[n + 1 + v for v, n in enumerate(k - 1 for k in cut)], len(Q) - 1]; k = sorted({*k, *(np.flatnonzero(np.abs(Q[1:-1, 0] - xb) < 1e-6) + 1 if under else ())})      # and at the bridge joint
                for u, v in zip(k, k[1:]):
                    R = Q[u:v + 1]; r = R[:, 2] - R[:, 3]
                    if np.abs(r).max() < .008: continue
                    hi = i if r.sum() > 0 else j; R = R if hi == left else R[::-1]
                    deck = under and R[:, 0].min() > xb - .01 and np.abs(r).max() > 1.3
                    out.append(dict(low=S[j if hi == i else i]["id"], high=S[hi]["id"], **({"bridge": True} if deck else {}), path=np.round(thin(np.c_[R[:, :2], R[:, 2:].min(1), R[:, 2:].max(1)]), 3).tolist()))
    return out


def mouths(G, M):
    """drives (survey_ground_data.MOUTHS): points on the line where the yard meets the pavement [x, y, height of the pavement above the reference field of the yard]"""
    from shapely import unary_union
    from shapely.ops import linemerge
    S = G["surfaces"]; base = lambda i: i.split("~")[0].split(".")[0]; kerb = unary_union([LineString(c["path"] + c["path"][:1] if c["closed"] else c["path"]).buffer(.03) for c in G["curbs"]]); out = []
    for ids, to in D.MOUTHS:
        P = []; ref = None
        for i, a in enumerate(S):
            if base(a["id"]) not in ids: continue
            for j in M.tree.query(M.poly[i]):
                if base(S[j]["id"]) not in to: continue
                e = M.poly[i].boundary.intersection(M.poly[j].boundary).difference(kerb); e = [q for q in getattr(e, "geoms", [e]) if q.geom_type == "LineString" and not q.is_empty]
                if sum(q.length for q in e) < .3: continue
                e = linemerge(e) if len(e) > 1 else e[0]; ref = a["ref"]
                for q in getattr(e, "geoms", [e]):
                    c = np.array([q.interpolate(t).coords[0] for t in np.linspace(0, q.length, max(2, round(q.length / .3) + 1))]); d = M.surface_z(S[j], c[:, 0], c[:, 1]) - M.ref(a["ref"], c[:, 0], c[:, 1]); P += [(x, y, v) for (x, y), v in zip(c, d) if abs(v - a["dz"]) < .35]
        side = unary_union([M.poly[i] for i, a in enumerate(S) if base(a["id"]) in ids]).buffer(.2); beside = sorted({c["id"].split("/")[0].split("~")[0] for c in G["curbs"] if c["ref"] == ref and LineString(c["path"]).within(side.buffer(.3))})
        if P: out.append(dict(ids=[*ids, *beside], ref=ref, p=np.round(sorted(set(P)), 3).tolist()))                # with the kerb lines along them
    return out


def table(M):
    """a few heights for people: top of the paving, metres relative to the plaza"""
    P = [(f"foot_{f['id']}", [(a + b) / 2 - .15 * u for a, b, u in zip(*f["foot"], f["up"])], "sidewalk at the foot of the steps") for f in M.stairs] + [(i, place.out(p), t) for i, p, t in D.LEVEL_POINTS]
    return dict(_doc="The height model is data/site/levels.json + pipeline/site/ground_model.py; here only a few points (top of the surface). ASL = above sea level", plaza=0.0, asl0=D.ASL0, asl_datum="EGM2008 (Copernicus DEM)", asl0_sigma=.5,
                points=[dict(id=i, p=np.round(p, 2).tolist(), z=round(M.top_z(*p), 2), what=t) for i, p, t in P])


if __name__ == "__main__":
    G = json.loads((SITE / "ground.json").read_text()); sx, sy = place.S; xs, ys = np.arange(-130, 200.1, 2.5), np.arange(-130, 165.1, 2.5)
    F = dict(street=field(-130, -130, 2.5, street(*np.meshgrid(xs, ys)))); F["yard"] = yard(); F["terrain"], F["south"], F["verge"], F["plot"] = terrain(F["yard"]), south(), verge(), plot(F["yard"])
    for f in F.values(): f["x0"], f["y0"] = round(f["x0"] + sx, 3), round(f["y0"] + sy, 3)                                           # from here on frame B
    for f in G["stairs"]: f["z_foot"] = round(float(np.mean(street(*np.array(place.into(along(f["foot"], .2))).T))) + .13, 3)                        # the flights start at the sidewalk: 7 equal risers of .11-.13
    T = Field(F["terrain"]); L = dict(fields=F); M = Model(L, G)
    gx, gy = np.arange(-400, 480.1, 5), np.arange(-420, 440.1, 5); X, Y = np.meshgrid(gx, gy); Z = T(X, Y); a, b, c, d = G["zone"]; m = (X >= a) & (X <= b) & (Y >= c) & (Y <= d); Z[m] = M.ground_z(X[m], Y[m])
    E = np.array(D.ROAD_E); m = (X > b) & (X < D.BRIDGE["x1"] + sx) & (Y > np.interp(X - sx, E[:, 0], E[:, 1]) + sy) & (Y < np.interp(X - sx, E[:, 0], E[:, 2]) + sy); Z[m] = D.BRIDGE["z_road"]
    L = {"_doc": "Ground heights in metres above the plaza (0.00), frame B. `z` = 5 m grid, rows from south to north, z[j][i] at (x0+i*step, y0+j*step), bilinear in between; road surface on roads, soil elsewhere, sidewalks +0.13 come on top (dz in ground.json). "
                 f"`fields` = exact reference surfaces of the hero zone, see pipeline/site/ground_model.py. The bridge deck of Bar-Yehuda ({G['bridge']['x0']} < x < {G['bridge']['x1']}, z {D.BRIDGE['z_road']}) is in the grid, the ground below it is fields.terrain.",
         "frame": "B", "asl0": D.ASL0, "asl_datum": "EGM2008 (Copernicus DEM)", "asl0_sigma": .5, "x0": -400, "y0": -420, "step": 5, "nx": len(gx), "ny": len(gy), "z": np.round(Z, 3).tolist(), "fields": F}
    L["mouths"] = mouths(G, Model(L, G)); M = Model(L, G); G["steps"] = steps(G, M); G["levels"] = table(M)
    import survey_ground
    survey_ground.write(G)
    # smaller file: the terrain field is only needed around the hero zone
    f = F["terrain"]; i0, i1, j0, j1 = 52, 122, 56, 116; z = np.array(f["z"])[j0:j1 + 1, i0:i1 + 1]; F["terrain"] = field(-400 + 5 * i0, -420 + 5 * j0, 5, z)
    with (SITE / "levels.json").open("w") as o:
        rows = lambda d, ind: "{" + ", ".join(f"{json.dumps(k)}: {json.dumps(v)}" for k, v in d.items() if k != "z") + ', "z": [\n' + ",\n".join(ind + json.dumps(r, separators=(",", ":")) for r in d["z"]) + "]}"
        o.write("{\n" + ",\n".join(f"{json.dumps(k)}: {json.dumps(v)}" for k, v in L.items() if k not in ("z", "fields")) + ',\n"z": [\n' + ",\n".join(json.dumps(r, separators=(",", ":")) for r in L["z"]) + '],\n"fields": {\n' + ",\n".join(f"{json.dumps(k)}: {rows(v, '')}" for k, v in F.items()) + "}\n}\n")
    json.loads((SITE / "levels.json").read_text()); print("levels.json", round((SITE / "levels.json").stat().st_size / 1024), "kB   z", Z.min(), Z.max(), "  steps", len(G["steps"]))
