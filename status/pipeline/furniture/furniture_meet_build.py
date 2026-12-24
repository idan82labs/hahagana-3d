"""Build and check the whole "meet" group (chairs, tables, lounge, wall pieces, booth, rugs, credenza).

    tools/heavy python3 status/pipeline/furniture/furniture_meet_build.py            build everything, then check
    python3 status/pipeline/furniture/furniture_meet_build.py --check [ids]          check the GLBs on disk only
    tools/heavy python3 status/pipeline/furniture/furniture_meet_build.py --twice    build into a temp folder and compare hashes (determinism)
    tools/heavy node status/pipeline/furniture/furniture_meet_sheet.mjs --all --out <dir>    contact sheets, two angles per asset
"""
import hashlib, struct, tempfile
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components
from furniture_meet_kit import *
import furniture_meet_chairs, furniture_meet_tables, furniture_meet_lounge, furniture_meet_wall, furniture_meet_booth

WALL = {"tv_wall", "whiteboard"}                       # hang on the wall, do not touch the floor
HOLLOW = {"phone_booth"}                               # has skins that face inwards on purpose
FLAT_UV = ("fabric", "wood", "rug", "acoustic", "leather", "laminate")


def load(f):
    """-> node name, [(material, attributes, triangles)]"""
    b = open(f, "rb").read(); n = struct.unpack("<I", b[12:16])[0]; J = json.loads(b[20:20 + n]); B = b[28 + n:]; T = {5126: "<f4", 5123: "<u2", 5125: "<u4", 5121: "u1"}; K = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4}
    def acc(i): a = J["accessors"][i]; k = K[a["type"]]; return np.frombuffer(B, T[a["componentType"]], a["count"] * k, J["bufferViews"][a["bufferView"]].get("byteOffset", 0)).reshape(-1, k)
    return [(q["name"], [(J["materials"][p["material"]]["name"], {k: acc(v) for k, v in p["attributes"].items()}, acc(p["indices"]).reshape(-1, 3).astype(int)) for p in J["meshes"][q["mesh"]]["primitives"]]) for q in J["nodes"]]


def inside_out(P, T):
    """closed parts with negative volume"""
    _, inv = np.unique(np.round(P * 2e4).astype(int), axis=0, return_inverse=True); t = inv.ravel()[T]; n = t.max() + 1; r, c = np.r_[t[:, 0], t[:, 1]], np.r_[t[:, 1], t[:, 2]]; _, l = connected_components(coo_matrix((np.ones(len(r)), (r, c)), (n, n)), False); part = l[t[:, 0]]; out = []
    for k in np.unique(part):
        q = t[part == k]; e = np.sort(np.r_[q[:, [0, 1]], q[:, [1, 2]], q[:, [2, 0]]], 1); _, m = np.unique(e, axis=0, return_counts=True); X = P[T[part == k]]; X = X - X.reshape(-1, 3).mean(0); v = np.einsum("ij,ij->i", X[:, 0], np.cross(X[:, 1], X[:, 2])).sum() / 6
        if v < -2e-7 and (m == 2).mean() > .985: out.append((int(len(q)), round(float(v) * 1e6, 1)))
    return out


def z_fights(P, T, mat, eps):
    """area (cm2) of faces that lie within eps of a face of another part and material looking the same way -> {"material/material": area}"""
    from mathutils.bvhtree import BVHTree
    _, inv = np.unique(np.round(P * 2e4).astype(int), axis=0, return_inverse=True); t = inv.ravel()[T]; n = t.max() + 1; r, c = np.r_[t[:, 0], t[:, 1]], np.r_[t[:, 1], t[:, 2]]; part = connected_components(coo_matrix((np.ones(len(r)), (r, c)), (n, n)), False)[1][t[:, 0]]
    X = P[T].astype(float); g = np.cross(X[:, 1] - X[:, 0], X[:, 2] - X[:, 0]); a = np.linalg.norm(g, axis=1); ok = a > 1e-10; N = g / np.maximum(a, 1e-12)[:, None]; tree = BVHTree.FromPolygons(P.astype(float).tolist(), T.tolist(), all_triangles=True); out = {}
    for w in ((1 / 3, 1 / 3, 1 / 3), (.8, .1, .1), (.1, .8, .1), (.1, .1, .8)):
        S = np.einsum("k,ikj->ij", w, X)
        for i in np.where(ok)[0]:
            for _, _, j, d in tree.find_nearest_range(S[i].tolist(), eps):
                if mat[j] != mat[i] and part[j] != part[i] and ok[j] and N[i] @ N[j] > .995: k = "/".join(sorted((mat[i], mat[j]))); out[k] = out.get(k, 0) + a[i] / 2 / 4 / 2 * 1e4; break
    return {k: round(float(v), 1) for k, v in out.items() if v > .3}


def leaks(P, T, res=.0015):
    """light leaks: shadow passes draw back faces, so every ray that meets the piece must also meet a back face -> worst open area over five sun directions: (cm2, share of the silhouette, direction)"""
    from PIL import Image, ImageDraw, ImageFilter
    X = P[T].astype(float)[:, :, [0, 2, 1]] * [1, -1, 1]; g = np.cross(X[:, 1] - X[:, 0], X[:, 2] - X[:, 0]); worst = (0., 0., None)
    for d in ((.55, .62, .85), (-.55, -.60, .85), (-.7, .5, .45), (.05, -.9, .5), (.02, .03, 1.)):
        w = norm(np.array(d)); u = norm(np.cross([0, 1, 0] if abs(w[1]) < .9 else [1, 0, 0], w)); v = np.cross(w, u); Q = np.stack([X @ u, X @ v], -1); lo = Q.reshape(-1, 2).min(0) - 4 * res; Q = (Q - lo) / res; sz = tuple(int(k) for k in np.ceil(Q.reshape(-1, 2).max(0)) + 5); back = g @ w < 0; im = []
        for sel in (np.ones(len(T), bool), back):
            i = Image.new("1", sz); D = ImageDraw.Draw(i); [D.polygon([tuple(k) for k in q], fill=1) for q in Q[sel].tolist()]; im.append(i.convert("L"))
        a = np.array(im[0].filter(ImageFilter.MinFilter(5))) > 0; b = np.array(im[1]) > 0; area = float((a & ~b).sum()) * res * res * 1e4
        if area > worst[0]: worst = (area, float((a & ~b).sum() / max(1, a.sum())), d)
    return worst


def holes(P, T, wall=False, res=.006):
    """what a camera would see through: from 13 directions the first surface on every ray must be a front face -> worst area in cm2, its direction and a sample point"""
    from mathutils.bvhtree import BVHTree
    X = P[T].astype(float)[:, :, [0, 2, 1]] * [1, -1, 1]; g = np.cross(X[:, 1] - X[:, 0], X[:, 2] - X[:, 0]); ok = np.linalg.norm(g, axis=1) > 1e-10; X, n_ = X[ok], norm(g[ok]); tree = BVHTree.FromPolygons(X.reshape(-1, 3).tolist(), np.arange(len(X) * 3).reshape(-1, 3).tolist(), all_triangles=True); worst = (0., None, None)
    for az, el in [(22.5 + 45 * k, 12) for k in range(8)] + [(90 * k, 38) for k in range(4)] + [(80, 89)]:
        a, e = rad(az), rad(el); w = np.array([math.cos(a) * math.cos(e), math.sin(a) * math.cos(e), math.sin(e)])
        if wall and w[1] < .05: continue
        u = norm(np.cross([0, 0, 1.], w)); v = np.cross(w, u); Q = np.stack([X @ u, X @ v], -1).reshape(-1, 2); lo, hi = Q.min(0), Q.max(0); n = 0; at = None; down = (-w).tolist()
        for i in np.arange(lo[0] + res * .37, hi[0], res):
            for j in np.arange(lo[1] + res * .61, hi[1], res):
                h, _, f, _ = tree.ray_cast((u * i + v * j + w * 9).tolist(), down)
                if f is not None and n_[f] @ w < -.03: n += 1; at = h
        if n * res * res * 1e4 > worst[0]: worst = (n * res * res * 1e4, (az, el), [round(c, 2) for c in at])
    return worst


def check(id_):
    seed = json.loads((ROOT / "data/furniture_catalog.json").read_text()).get(id_); bad = []; n = []; dens = {}
    for name, prims in load(ROOT / f"assets/furniture/{id_}.glb"):
        P = np.concatenate([a["POSITION"] for _, a, _ in prims]); off = 0; T = []; flipped = 0
        for m, a, t in prims:
            T.append(t + off); off += len(a["POSITION"]); p, N, U = a["POSITION"], a["NORMAL"], a["TEXCOORD_0"]; g = np.cross(p[t[:, 1]] - p[t[:, 0]], p[t[:, 2]] - p[t[:, 0]]); flipped += int((np.einsum("ij,ij->i", g, N[t].mean(1)) < 0).sum())
            d = np.stack([U[t[:, 1]] - U[t[:, 0]], U[t[:, 2]] - U[t[:, 0]]], 1); r = float(np.sqrt(np.abs(d[:, 0, 0] * d[:, 1, 1] - d[:, 0, 1] * d[:, 1, 0]).sum() / np.linalg.norm(g, axis=1).sum()))
            if name == "LOD0": dens[m] = round(r, 2)
            if name != "LOD2" and m.startswith(FLAT_UV) and not .75 < r < 1.3: bad.append(f"{name} {m}: UV scale {r:.2f}")
            if m not in MATS: bad.append(f"unknown material {m}")
        T = np.concatenate(T); n.append(len(T)); lo, hi = P.min(0), P.max(0); z0 = float(lo[1])
        if flipped > 4: bad.append(f"{name}: {flipped} triangles against their normals")
        if id_ not in WALL and not -.0005 <= z0 <= .003: bad.append(f"{name}: lowest point at {z0:.4f}")
        if id_ not in HOLLOW and (q := inside_out(P, T)): bad.append(f"{name}: inside-out parts {q[:3]}")
        if (z := z_fights(P, T, np.concatenate([[m] * len(t) for m, _, t in prims]), {"LOD0": .00015, "LOD1": .0003, "LOD2": .0008}[name])): bad.append(f"{name}: coplanar faces (cm2) {z}")
        solid = np.concatenate([[not m.startswith("glass")] * len(t) for m, _, t in prims]); lk = leaks(P, T[solid])
        k = int(name[3])      # both limits: slivers of a few mm along a 2.8 m sofa are thinner than a shadow texel, the same area under a chair is not
        if lk[0] > (3, 8, 40)[k] and lk[1] > (.002, .005, .01)[k] and not id_.startswith("rug"): bad.append(f"{name}: light leak {lk[0]:.1f} cm2 ({lk[1]:.2%} of the silhouette) from {lk[2]}")
        hl = holes(P, T[solid], id_ in WALL or id_.startswith("acoustic"))
        if hl[0] > (2, 8, 40)[int(name[3])]: bad.append(f"{name}: open to the eye {hl[0]:.1f} cm2 from az/el {hl[1]} at {hl[2]}")
        if name == "LOD0" and seed:
            for k, (a, b) in enumerate(((lo[0], hi[0]), (-hi[2], -lo[2]))):
                if abs((b - a) - seed["size"][k]) > max(.045, .08 * seed["size"][k]): bad.append(f"size {'wd'[k]} {b - a:.3f} vs {seed['size'][k]}")
    if n[0] > 15000: bad.append(f"LOD0 {n[0]} > 15000")
    if n[1] > max(.4 * n[0], 700): bad.append(f"LOD1 {n[1]}")
    if n[2] > 250: bad.append(f"LOD2 {n[2]} > 250")
    print(f"{id_:22s} {str(n):22s} {'OK' if not bad else 'CHECK  ' + ' | '.join(bad)}", flush=True); return not bad


if __name__ == "__main__":
    args = sys.argv[1:]; ids = [a for a in args if not a.startswith("-")] or list(ASSETS)
    if "--twice" in args:
        same = True
        with tempfile.TemporaryDirectory() as d:
            for i in ids:
                build(i, d, log=False); h = [hashlib.sha256(open(f, "rb").read()).hexdigest()[:12] for f in (f"{d}/{i}.glb", ROOT / f"assets/furniture/{i}.glb")]; same &= h[0] == h[1]; print(f"{i:22s} {h[0]} {'same' if h[0] == h[1] else 'DIFFERS ' + h[1]}", flush=True)
        sys.exit(not same)
    if "--check" not in args:
        for i in ids: build(i)
    ok = [check(i) for i in ids]; print(f"{sum(ok)}/{len(ok)} pass"); sys.exit(not all(ok))
