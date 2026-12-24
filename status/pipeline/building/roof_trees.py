#!/usr/bin/env python3
"""Potted trees and the blossom tree of the roof garden: instanced assets with LOD0..LOD2, origin on the soil, z up.

They are grown with the tree kit of pipeline/site/trees: branches by space colonisation, twigs from its atlas (atlas_trees), LOD1 and LOD2 fitted to the covered area and the mean light of LOD0.
Parameters: roof_design.json (own_trees).  roof.py calls update(); the growing runs in a process of its own because the modules of the kit have everyday names:
  python3 roof_trees.py job.json [--sheet folder] [--force]      job = {"out": folder of the GLBs, "trees": {id: parameters}}
A tree is grown again only when its parameters, wood(), grow(), fit() or the layout of the atlas changed (stamp in the GLB); --force after improvements of the kit."""
import hashlib, inspect, json, shutil, struct, subprocess, sys, tempfile
from pathlib import Path
import numpy as np

HERE = Path(__file__).resolve().parent
KIT = HERE.parent / "site/trees"
NAME = "bld_roof_tree_{}.glb"


def head(f):
    """JSON part of a GLB"""
    b = Path(f).open("rb"); n = struct.unpack("<5I", b.read(20))[3]; return json.loads(b.read(n))


def info(f):
    """what a finished tree holds: triangles per level, materials, size (w, d, h), stamp"""
    j = head(f); A = j["accessors"]; prim = [p for m in j["meshes"] for p in m["primitives"]]; box = [A[p["attributes"]["POSITION"]] for p in j["meshes"][0]["primitives"]]; lo, hi = (np.array([a[k] for a in box]) for k in ("min", "max")); d = hi.max(0) - lo.min(0)
    return {"tris": [sum(A[p["indices"]]["count"] // 3 for p in m["primitives"]) for m in j["meshes"]], "materials": sorted({j["materials"][p["material"]]["name"] for p in prim}), "size": [round(float(v), 2) for v in (d[0], d[2], hi.max(0)[1])], "mb": round(Path(f).stat().st_size / 1e6, 2), **next((n["extras"] for n in j["nodes"] if n.get("extras")), {})}


def update(out, trees):
    """grows what is missing or outdated below `out`; returns {id: info} and the messages of the process"""
    out = Path(out); out.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", suffix=".json") as f:
        json.dump({"out": str(out), "trees": trees}, f); f.flush(); p = subprocess.run([sys.executable, __file__, f.name], capture_output=True, text=True)
    msg = [q for q in p.stdout.splitlines() if q.strip()]
    if p.returncode: msg.append(f"PROBLEM trees could not be grown: {(p.stderr.strip().splitlines() or ['no message'])[-1]}")
    return {id: info(out / NAME.format(id)) for id in trees if (out / NAME.format(id)).exists()}, msg


# ---------------------------------------------------------------- growing (own process)
def wood(id, q):
    """leaf clouds and the branches that reach them; the crown stands over the origin, the foot at -off.  keep = {y, z}: nothing grows above z behind y (edge of the pergola)"""
    import skeleton as K, species as S
    from common import UP, rng_of, unit
    r = rng_of("roof", id, q["seed"]); H, W, low, sq = q["h"], q["d"], q["low"], q.get("squash", .85); off = np.array([*q.get("off", (0, 0)), 0.0]); b = q["cloud"][1] * .30 + q["twigs"]["scale"][1] * .12                          # clouds and twigs reach beyond the envelope
    zc = low + (H - low) * q["belly"]; cc = np.array([0, 0, zc]); env = K.ellipsoid(cc, W / 2 - b, (W / 2 - b) * .97, H - zc - b, max(.12, zc - low - b * .6), q.get("power", 2.2), q.get("rag", .12), q["seed"]); C, R = K.clumps(r, q["clouds"], env, q["cloud"], q.get("inner", .15), q.get("gap", .9), squash=sq); keep = q.get("keep")
    if keep:                                                     # clouds at the edge move out of the forbidden corner, like a pruned crown
        ky, kz = keep["y"] - off[1], keep["z"]; dy, dz = C[:, 1] + R * .9 + b - ky, C[:, 2] + R * sq + b - kz; m = (dy > 0) & (dz > 0); C[:, 1] -= np.where(m & (dy <= dz), dy, 0); C[:, 2] -= np.where(m & (dy > dz), dz, 0)
    # stem or stump, then one limb per group of clouds
    sk = K.Skeleton(); foot = -off; f = q["fork"]; step = q["step"]; bend = q.get("bend", .04); n = q["limbs"] if q["stems"] == 1 else q["stems"]; top = foot + (r.normal() * bend, r.normal() * bend, f)
    tp = K.spline([foot - UP * .15, foot, foot * .62 + top * .38 + (r.normal() * bend, r.normal() * bend, 0), top], step); zz = np.unique(np.r_[-.15, 0, .03, .07, .12, .19, np.arange(.27, f, max(.08, f / 14)), f]); zz = zz[zz <= f]; tp = np.column_stack([np.interp(zz, tp[:, 2], tp[:, k]) for k in (0, 1)] + [zz]); fork = sk.path(tp, tag=7); nt = len(sk.P); p0 = sk.P[fork]
    az = np.arctan2(C[:, 1], C[:, 0]); az = (az + r.uniform(0, 6.283)) % 6.283; order = np.argsort(az)
    for g in np.array_split(order, n):
        m = C[g].mean(0); t = p0 + (m - p0) * q["reach"] * r.uniform(.85, 1.1); l = np.linalg.norm(t - p0); a = unit((m - p0) * (1, 1, 0)); mid = p0 + (t - p0) * .45 + (UP * .16 - a * .10) * l * q.get("arch", 1.0) + r.normal(size=3) * l * .05; sk.path(K.spline([p0, mid, t], step), fork)
    A, _ = K.cloud(C, R, r, q["per"], squash=(1, 1, sq)); A = A[A[:, 2] > low * .8]; sk.grow(A, r, step, q["di"], q["dk"], first=max(1, nt - 1), trop=(0, 0, .05)); sk.tag[nt:] = [0] * (len(sk.P) - nt); sk.finish(q.get("tip", .0036), q["girth"], keep=nt, smooth=6); S.taper(sk, nt, .18); S.set_phase(sk, C, R)
    return r, sk, C, R, cc


def grow(id, q):
    """tree of the kit from the wood of wood()"""
    import species as S, treekit as T
    H, W, low, sq, r0, tw, ca = q["h"], q["d"], q["low"], q.get("squash", .85), q["girth"], q["twigs"], q["cards"]; r, sk, C, R, cc = wood(id, q); cr = np.array([W / 2, W / 2, (H - low) / 2])
    if not hasattr(S, "_branches"): S._branches = S.branches
    S.branches = lambda *a, rmin=.0045, **k: S._branches(*a, rmin=rmin * min(1.0, r0 / .10), **k)          # the kit drops thin wood from LOD1 and LOD2 by the measure of street trees
    tone = [r.normal() for _ in range(len(C))]; tn = S.tone_of(*q["tone"]); tints = lambda P, k, r_: np.clip(tn(P, k, r_, float(np.clip(((P - cc) / cr)[2] * .5 + .5, 0, 1)), tone[int(k)]), 0, 1); w = tw.get("lay", dict(branch=.6, out=.7, rand=.5, up=.15))
    thin = (sk.R <= tw["rmax"]) & (sk.P[:, 2] > low * .7) & (sk.par >= 0); run = np.linalg.norm(sk.P - sk.P[np.maximum(sk.par, 0)], axis=1)[thin].sum(); gap = .92 * run / max(50, ca[0] - 2 * sum(not k for k in sk.kids))          # twigs share the length of the thin branches
    cd = S.leafcards(sk, C, R, tw["cells"], r, ca[0], cc, tw["rmax"], gap, tw["scale"], w, tw.get("curl", (-.1, .5)), tints=tints, tip_n=2, z0=low * .7, squash=(1, 1, sq)); placed = len(cd); S.fill(cd, C, R, cc, tw["cells"], r, q.get("fill", 0), tw.get("fill_scale", (1, 1)), tints, H=H); fd = T.Field(cd, q.get("field", .20))
    bn = S.blend_normals(C, R, cc, cr, .62, (1, 1, sq)); L = T.Mesh(); T.foliage(L, cd, bn, (2, 1), .72, fd, ao=(.13, 1.0, .9), shade=.18); B = T.Mesh(); ph = [(k, s, r.uniform(0, 6.283)) for k, s in ((3, .3), (5, .2))]; foot = S.rootfoot(r, 5, r0 * .55, r0 * 1.8, r0 * 1.1); fl = S.flutes(((2, .5), (3, .4)), .10, .8, .5, .04, q["seed"]); fr = (.14, max(.05, r0 * 1.6), ph)
    S.branches(sk, B, 1.0, q["wood"][0], (q.get("sides", 14), 3), flare=fr, bumps=lambda th, l, P: fl(th, l, P) + foot(th, l, P), bumps_r=r0 * .7, wind=S.wind_of(sk), r=r); T.occlude_bark(B, fd)
    t = S.lower(dict(lods=[{q["leaf"]: L, q["bark"]: B}], size=(H, W), sk=sk, cards=cd, clumps=(C, R), field=fd, normals=bn, r=r, crown=(cc, cr), flare=fr), q["leaf"], q["bark"], 1.0, bend=.72, n1=(q["wood"][1], ca[1]), n2=(q["wood"][2], ca[2])); t["placed"] = (placed, ca[0]); t["gap"] = gap; return t


def fit(t, q):
    """brings the opaque tree to the measured height and width, moves the foot to the origin and trims the corner that belongs to the pergola"""
    from build import extent
    from treekit import Mesh
    off = np.array([*q.get("off", (0, 0)), 0.0]); leaf = [{q["leaf"]: l[q["leaf"]]} for l in t["lods"]]; e = extent(leaf[0]); k = np.array([2 * q["d"] / (e[3] - e[0] + e[4] - e[1])] * 2 + [q["h"] / e[5]]); msg = []; keep = q.get("keep"); cut = []
    if max(k.max(), 1 / k.min()) > 1.12: msg.append(f"note the grown crown is {e[3] - e[0]:.2f} x {e[4] - e[1]:.2f} m wide and {e[5]:.2f} m high, stretched by {k[0]:.2f} / {k[2]:.2f}")
    for l in t["lods"]:
        for m, g in list(l.items()):
            for a in g.a: a[:, :3] = a[:, :3] * k; a[:, 3:6] /= k; a[:, 3:6] /= np.linalg.norm(a[:, 3:6], axis=1)[:, None]; a[:, :3] += off * k * (1, 1, 0)
            if keep:
                a, f = g.done(); bad = (a[:, 1] > keep["y"]) & (a[:, 2] > keep["z"]); x = bad[f].any(1)
                if m == q["leaf"]: n = Mesh(); n.a, n.f, n.n = [a], [f[~x]], len(a); n.k = [np.zeros(int((~x).sum()))]; l[m] = n; cut.append(int(x.sum()))
                elif x.any(): msg.append(f"PROBLEM {int(x.sum())} triangles of {m} grow into the edge of the pergola")
    e = extent({q["leaf"]: t["lods"][0][q["leaf"]]}); t["box"] = [round(float(v), 2) for v in e]
    if cut: msg.append(f"note {cut} leaf triangles trimmed at the edge of the pergola")
    if t["placed"][0] < t["placed"][1] * .97: msg.append(f"note only {t['placed'][0]} of {t['placed'][1]} twigs found a place")
    return msg


def tidy(t, bark):
    """drops bark triangles that fold over inside a fork"""
    from treekit import Mesh
    for l in t["lods"]:
        a, f = l[bark].done(); g = np.cross(a[f[:, 1], :3] - a[f[:, 0], :3], a[f[:, 2], :3] - a[f[:, 0], :3]); bad = (g * a[f, 3:6].sum(1)).sum(1) <= 0
        if bad.any(): m = Mesh(); m.a, m.f, m.n = [a], [f[~bad]], len(a); m.k = [np.full(int((~bad).sum()), -1)]; l[bark] = m


def main(job, sheets=None):
    sys.path.insert(0, str(KIT)); import common, treekit
    lay = common.ATL / "atlas_trees.json"; out = Path(job["out"]); store = common.SCRATCH / "building/roof_trees"; store.mkdir(parents=True, exist_ok=True)
    if not lay.exists(): print(f"PROBLEM the trees stay as they are: {lay} is missing (pipeline/site/trees/atlas.py)"); return
    base = hashlib.sha256(b"".join([lay.read_bytes()] + [inspect.getsource(f).encode() for f in (wood, grow, fit)])); force = "--force" in sys.argv
    for id, q in job["trees"].items():
        h = base.copy(); h.update(json.dumps([id, q], sort_keys=True).encode()); st = h.hexdigest()[:16]; f = out / NAME.format(id); c = store / f"{id}_{st}.glb"
        if f.exists() and info(f).get("stamp") == st and not sheets and not force: continue
        if not c.exists() or sheets or force:
            t = grow(id, q); msg = fit(t, q); tidy(t, q["bark"])
            for m in msg: print(m.replace("PROBLEM ", f"PROBLEM tree {id}: ").replace("note ", f"note tree {id}: "))
            tmp = c.with_suffix(".tmp"); treekit.write_glb(tmp, t["lods"], extras={"stamp": st, "atlas": hashlib.sha256(lay.read_bytes()).hexdigest()[:16], "crown": t["box"]}); tmp.replace(c)
            if sheets:
                import cv2, look
                Path(sheets).mkdir(parents=True, exist_ok=True); cv2.imwrite(str(Path(sheets) / f"{id}.jpg"), look.sheet(t, id), [cv2.IMWRITE_JPEG_QUALITY, 90])
            print(f"grown {id}: {[sum(m.tris for m in l.values()) for l in t['lods']]} triangles, crown {t['box']}, a twig every {t['gap'] * 1000:.0f} mm, fit {t.get('match')}")
        shutil.copyfile(c, f.with_suffix(".tmp")); f.with_suffix(".tmp").replace(f)


if __name__ == "__main__":
    main(json.loads(Path(sys.argv[1]).read_text()), sys.argv[sys.argv.index("--sheet") + 1] if "--sheet" in sys.argv else None)
