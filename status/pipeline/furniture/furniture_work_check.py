"""Checks every exported GLB of the work/decor group (reads the files, not the generators): python3 furniture_work_check.py [ids] ; exit code 1 on errors.
Structure (nodes, attributes, known material ids, nothing embedded), triangle budgets, size against the catalogue, floor contact, winding, visible back faces,
metric UVs, wood grain along the boards, no turn of weave or grain inside a smooth surface, and the FRONT DIRECTION of every asset by a feature that only sits on one side."""
import json, math, struct, sys
from pathlib import Path
import numpy as np
import bpy                                      # noqa: F401  (provides mathutils)
from mathutils import Vector
from mathutils.bvhtree import BVHTree

R = Path(__file__).resolve().parents[2]; MAT = json.loads((R / "data/materials.json").read_text()); MAT = MAT.get("materials", MAT); CAT = json.loads((R / "data/furniture_catalog.json").read_text()); FR = json.loads((R / "data/furniture.d/furniture_work.json").read_text())
CT = {5121: "u1", 5123: "<u2", 5125: "<u4", 5126: "<f4"}; NC = dict(SCALAR=1, VEC2=2, VEC3=3, VEC4=4); up = lambda v: np.stack([v[:, 0], -v[:, 2], v[:, 1]], 1)      # glTF y-up -> z-up


def load(p):
    b = open(p, "rb").read(); n = struct.unpack("<I", b[12:16])[0]; J = json.loads(b[20:20 + n]); B = b[28 + n:]
    def acc(i): a = J["accessors"][i]; v = J["bufferViews"][a["bufferView"]]; t = np.dtype(CT[a["componentType"]]); k = NC[a["type"]]; o = v.get("byteOffset", 0) + a.get("byteOffset", 0); st = v.get("byteStride") or t.itemsize * k; x = np.lib.stride_tricks.as_strided(np.frombuffer(B, "u1", st * (a["count"] - 1) + t.itemsize * k, o), (a["count"], t.itemsize * k), (st, 1)).copy().view(t).reshape(-1, k).astype(float); return x / np.iinfo(t).max if a.get("normalized") else x
    L = {}
    for nd in J["nodes"]:
        if "mesh" not in nd: continue
        q = []
        for pr in J["meshes"][nd["mesh"]]["primitives"]: A = pr["attributes"]; ix = acc(pr["indices"]).astype(int).reshape(-1, 3); q.append(dict(m=J["materials"][pr["material"]]["name"], miss=[k for k in ("POSITION", "NORMAL", "TEXCOORD_0", "COLOR_0") if k not in A], P=up(acc(A["POSITION"])), N=up(acc(A["NORMAL"])), U=acc(A["TEXCOORD_0"]) * [1, -1] + [0, 1], C=acc(A["COLOR_0"]), I=ix))
        L[nd["name"]] = q
    return J, L


def components(P, I):
    """connected components over welded positions -> list of triangle index arrays"""
    _, w = np.unique(np.round(P, 6), axis=0, return_inverse=True); w = w.ravel(); T = w[I]; par = np.arange(w.max() + 1)
    def find(x):
        while par[x] != x: par[x] = par[par[x]]; x = par[x]
        return x
    for a, b, c in T: ra, rb, rc = find(a), find(b), find(c); par[rb] = ra; par[find(rc)] = ra
    r = np.array([find(t[0]) for t in T]); return [np.nonzero(r == k)[0] for k in np.unique(r)]


mean = lambda L, *ms: np.concatenate([q["P"][q["I"]].mean(1) for q in L if q["m"] in ms or any(m.endswith("*") and q["m"].startswith(m[:-1]) for m in ms)]).mean(0)
def nrm(L, *ms):
    """area-weighted mean normal of the parts in these materials"""
    s = np.zeros(3)
    for q in L:
        if q["m"] in ms or any(m.endswith("*") and q["m"].startswith(m[:-1]) for m in ms): t = q["P"][q["I"]]; s += np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]).sum(0)
    return s / np.linalg.norm(s)
FRONT = dict(       # id: (what proves the direction, value that must be > 0)
    chair_task=("mesh back behind the seat", lambda L: mean(L, "fabric_a")[1] - mean(L, "mesh_black")[1] - .15), desk_bench=("cable tray and leads at the far side (+y)", lambda L: mean(L, "rubber_black")[1] - .1),
    desk_sitstand=("handset under the user's edge (-y)", lambda L: -mean(L, "screen_ui_ink")[1] - .3), desk_exec=("lock on the user side (-y)", lambda L: -mean(L, "steel_brushed")[1] - .25), desk_return=("file labels face the user (-y)", lambda L: -mean(L, "steel_brushed")[1] - .1), desk_divider=("symmetric", lambda L: 1),
    pedestal=("lock on the drawer side (+y)", lambda L: max(q["P"][:, 1].max() for q in L if q["m"] == "steel_brushed") - .26), cabinet_low=("lock on the doors (+y)", lambda L: mean(L, "steel_brushed")[1] - .2), cabinet_tall=("file labels at the open side (+y)", lambda L: mean(L, "steel_brushed")[1] - .1),
    shelf_wall=("file rings at the open side (+y)", lambda L: mean(L, "steel_brushed")[1] - .05), lockers=("locks on the doors (+y)", lambda L: mean(L, "steel_brushed")[1] - .2), pc_monitor=("screen faces the user (-y)", lambda L: -nrm(L, "screen_ui_*")[1] - .95), pc_monitor_b=("screen faces the user (-y)", lambda L: -nrm(L, "screen_ui_*")[1] - .95),
    pc_dual=("screens face the user (-y)", lambda L: -nrm(L, "screen_ui_*")[1] - .95), laptop=("screen faces the user (-y)", lambda L: -nrm(L, "screen_ui_*")[1] - .9), printer_mfp=("touch panel faces the operator (+y)", lambda L: nrm(L, "screen_ui_white", "screen_ui_grey")[1] - .6), desk_lamp=("light reaches towards the user (-y)", lambda L: -mean(L, "lamp_office")[1] - .05),
    desk_clutter_a=("notebook near the user, pots behind", lambda L: mean(L, "coffee")[1]), desk_clutter_b=("calendar in front of the plant", lambda L: mean(L, "leaf_decor")[1] - .05), waste_bin=("round", lambda L: 1), coat_stand=("round", lambda L: 1), vase_branch=("round", lambda L: 1), floor_lamp=("round, lead at the back (-y)", lambda L: -mean(L, "plastic_black")[1]),
    books_stack=("thick spines at +y", lambda L: max(q["P"][:, 1].max() for q in L if q["m"] == "book_cover") - .1), shelf_decor=("print leans on the wall side (-y)", lambda L: -mean(L, "metal_black")[1]), wall_art_a=("picture faces the room (+y)", lambda L: nrm(L, "art_paint")[1] - .8), wall_art_b=("picture faces the room (+y)", lambda L: nrm(L, "art_paint")[1] - .8), wall_art_c=("picture faces the room (+y)", lambda L: nrm(L, "art_paint")[1] - .8))


DIRECTED = ("fabric_", "mesh_", "metal_brushed")          # texture sets with a visible direction (wood: grain test, its boards meet in real joints)
def turns(q, lim=35):
    """metres of edge inside a smooth surface across which weave / grain changes direction (a patch that is mapped differently shows as a stain)"""
    t, u = q["P"][q["I"]], q["U"][q["I"]]; e1, e2 = t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]; du, dv = u[:, 1] - u[:, 0], u[:, 2] - u[:, 0]; g = np.cross(e1, e2); a = np.linalg.norm(g, axis=1); det = du[:, 0] * dv[:, 1] - du[:, 1] * dv[:, 0]
    ok = (a > 1e-8) & (np.abs(det) > 1e-10); G = (e2 * du[:, :1] - e1 * dv[:, :1]) * np.sign(det)[:, None]; G /= np.maximum(np.linalg.norm(G, axis=1), 1e-20)[:, None]; g = g / np.maximum(a, 1e-20)[:, None]
    _, w = np.unique(np.round(q["P"], 5), axis=0, return_inverse=True); T = w.ravel()[q["I"]]; ed = np.sort(np.concatenate([T[:, [0, 1]], T[:, [1, 2]], T[:, [2, 0]]]), 1); f = np.tile(np.arange(len(T)), 3); ln = np.concatenate([np.linalg.norm(t[:, j] - t[:, i], axis=1) for i, j in ((0, 1), (1, 2), (2, 0))])
    o = np.lexsort(ed.T); ed, f, ln = ed[o], f[o], ln[o]; k = np.nonzero((ed[1:] == ed[:-1]).all(1))[0]; x, y = f[k], f[k + 1]; k_ = ok[x] & ok[y] & ((g[x] * g[y]).sum(1) > .94) & (np.abs((G[x] * G[y]).sum(1)) < math.cos(math.radians(lim)))
    return float(ln[k][k_].sum())


def check(id):
    E, W = [], []; J, L = load(R / f"assets/furniture/{id}.glb"); f = FR.get(id)
    if f is None: return ["no record in data/furniture.d"], [], ""
    if list(sorted(L)) != ["LOD0", "LOD1", "LOD2"]: E.append(f"nodes {list(L)}")
    if J.get("images") or J.get("textures"): E.append("embedded textures")
    n = [sum(len(q["I"]) for q in L[k]) for k in ("LOD0", "LOD1", "LOD2")]
    if n != f["lods"]: E.append(f"lods in the record {f['lods']} != file {n}")
    if n[0] > 15000: E.append(f"LOD0 {n[0]} > 15000")
    if n[2] > 250: E.append(f"LOD2 {n[2]} > 250")
    if not .08 <= n[1] / n[0] <= .45: W.append(f"LOD1 is {n[1] / n[0]:.0%} of LOD0")
    boxes = []
    for k, qs in sorted(L.items()):
        A = np.concatenate([q["P"] for q in qs]); boxes.append((A.min(0), A.max(0)))
        for q in qs:
            if q["m"] not in MAT: E.append(f"{k}: unknown material {q['m']}")
            if q["miss"]: E.append(f"{k}/{q['m']}: missing {q['miss']}")
            if not all(np.isfinite(q[x]).all() for x in "PNUC"): E.append(f"{k}/{q['m']}: NaN")
            t = q["P"][q["I"]]; g = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]); ar = np.linalg.norm(g, axis=1) / 2; bad = ar < 1e-11
            if bad.sum() > .02 * len(ar) + 2: W.append(f"{k}/{q['m']}: {bad.sum()} degenerate triangles")
            d = np.einsum("ij,ikj->ik", g / np.maximum(ar * 2, 1e-20)[:, None], q["N"][q["I"]]); neg = ((d < -.05).any(1) & ~bad).mean()
            if neg > .004: W.append(f"{k}/{q['m']}: {neg:.1%} of the triangles have a normal against the winding")
            if abs(np.linalg.norm(q["N"], axis=1) - 1).max() > .02: E.append(f"{k}/{q['m']}: normals not unit length")
            if (MAT.get(q["m"], {}).get("set") or "").startswith(DIRECTED) and k != "LOD2" and (z := turns(q)) > .10: W.append(f"{k}/{q['m']}: texture direction turns inside a smooth surface along {z:.2f} m")
            if k == "LOD0" and (~bad).any():
                u = q["U"][q["I"]]; ua = np.abs(np.cross(np.c_[u[:, 1] - u[:, 0], np.zeros(len(u))], np.c_[u[:, 2] - u[:, 0], np.zeros(len(u))])[:, 2]) / 2; r = math.sqrt(ua[~bad].sum() / ar[~bad].sum())
                if not .75 <= r <= 1.3: W.append(f"{q['m']}: {r:.2f} uv per metre")
                if q["m"].startswith("wood"):
                    lo = 0; tot = 0
                    for c in components(q["P"], q["I"]):
                        p = t[c].reshape(-1, 3); a = ar[c].sum()
                        if len(c) < 6 or a < .002: continue
                        ev, ax = np.linalg.eigh(np.cov((p - p.mean(0)).T)); 
                        if ev[2] < 6 * ev[1]: continue               # only clearly elongated boards
                        e1, e2 = t[c, 1] - t[c, 0], t[c, 2] - t[c, 0]; du, dv = u[c, 1] - u[c, 0], u[c, 2] - u[c, 0]; det = du[:, 0] * dv[:, 1] - du[:, 1] * dv[:, 0]; ok = np.abs(det) > 1e-14
                        G = (e2 * du[:, :1] - e1 * dv[:, :1])[ok] / det[ok, None]; G /= np.maximum(np.linalg.norm(G, axis=1), 1e-12)[:, None]; al = np.abs(G @ ax[:, 2]); s = np.linalg.norm(np.cross(np.cross(e1[ok], e2[ok]) / np.maximum(np.linalg.norm(np.cross(e1[ok], e2[ok]), axis=1), 1e-12)[:, None], ax[:, 2]), axis=1); face = s > .5; w = ar[c][ok]; tot += w[face].sum(); lo += w[face & (al < .7)].sum()
                    if tot and lo / tot > .06: W.append(f"{q['m']}: grain across the board on {lo / tot:.0%} of the elongated wood")
    lo, hi = boxes[0]; s = hi - lo
    if id in CAT:
        for i, x in enumerate("wdh"):
            if abs(s[i] - CAT[id]["size"][i]) > max(.10 * CAT[id]["size"][i], .025): W.append(f"{x} {s[i]:.3f} (catalogue {CAT[id]['size'][i]})")
        if CAT[id].get("stretch") != f.get("stretch"): E.append(f"stretch {f.get('stretch')} != catalogue {CAT[id].get('stretch')}")
    if np.abs(np.array([lo, hi]) - np.array(f["bbox"])).max() > .002: E.append("bbox in the record differs from the file")
    if not id.startswith("wall_art") and not -.0075 < lo[2] < .0015: E.append(f"lowest point z = {lo[2]:.4f}")
    if np.abs((lo + hi)[:2] / 2).max() > .035: W.append(f"footprint centre off by {(lo + hi)[:2] / 2}")
    for k, (a, b) in zip(("LOD1", "LOD2"), boxes[1:]):
        if max(np.abs(a - lo).max(), np.abs(b - hi).max()) > .035: W.append(f"{k} outline differs by {max(np.abs(a - lo).max(), np.abs(b - hi).max()) * 1000:.0f} mm")
    for k in ("LOD0", "LOD1", "LOD2"):         # first hits of rays from outside must be front faces
        V, F, one = [], [], []; o = 0
        for q in L[k]: V.append(q["P"]); F.append(q["I"] + o); o += len(q["P"]); one += ["two_sided" not in MAT.get(q["m"], {}).get("flags", [])] * len(q["I"])
        V = np.concatenate(V); F = np.concatenate(F); T = BVHTree.FromPolygons([tuple(v) for v in V], F.tolist(), all_triangles=True); g = np.random.default_rng(1); c = (lo + hi) / 2; rad = np.linalg.norm(s) * .75 + .1; hit = back = 0; where = {}
        for _ in range(9000):
            d = g.normal(size=3); d /= np.linalg.norm(d); tgt = lo + (hi - lo) * g.random(3)
            if id.startswith("wall_art"): d[1] = abs(d[1]) + .02        # never seen from inside the wall
            elif tgt[2] + d[2] * rad < .002: d[2] = abs(d[2])           # nor from below the floor / the desk top
            e = tgt + d * rad; h = T.ray_cast(Vector(e), Vector(-d), rad * 3)
            if h[0] is None: continue
            hit += 1
            if h[1].dot(Vector(-d)) > 1e-3 and one[h[2]]:
                back += 1; i = 0; r = h[2]
                for q in L[k]:
                    if r < len(q["I"]): where[q["m"]] = where.get(q["m"], 0) + 1; break
                    r -= len(q["I"])
        if back / max(hit, 1) > .0025: W.append(f"{k}: {back / hit:.2%} of the visible surface is a back face {where}")
    what, fn = FRONT[id]; v = fn(L["LOD0"]); 
    if not v > 0: E.append(f"FRONT: '{what}' fails ({v:.3f})")
    return E, W, f"{n[0]:6d}{n[1]:6d}{n[2]:5d}  {s[0]:.3f} x {s[1]:.3f} x {s[2]:.3f}  front ok: {what}"


if __name__ == "__main__":
    ids = sys.argv[1:] or list(FRONT); bad = 0; need = [k for k, v in CAT.items() if isinstance(v, dict) and v.get("group") in ("work", "decor")]
    for i in ids:
        E, W, t = check(i); bad += len(E); print(f"{'FAIL' if E else 'warn' if W else 'ok  '} {i:15s} {t}"); [print("       ERROR", e) for e in E]; [print("       -", w) for w in W]
    if not sys.argv[1:]: print("missing from the catalogue groups work/decor:", [k for k in need if not (R / f"assets/furniture/{k}.glb").exists() or k not in FR] or "none"); print("total size", round(sum((R / f"assets/furniture/{i}.glb").stat().st_size for i in ids) / 1e6, 2), "MB,", len(ids), "assets,", bad, "errors")
    sys.exit(bad > 0)
