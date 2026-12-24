"""Everything of the tree team, in order (every step can be run alone, nothing depends on the machine or the time):
    python3 -I fetch.py ; python3 -I bark.py          bark scans -> assets/tex/bark_*
    python3 build.py cells [prefix …]                 twig cards, modelled leaf by leaf and photographed -> cache/cell
    python3 atlas.py layout ; compose ; encode        -> assets/plants/atlas_trees_*.ktx2
    python3 build.py trees [id …]                     grows the trees -> assets/plants/<id>.glb (LOD0..2) and a review sheet each (SHEET=0: without, 2: short)
    python3 build.py far [id …] ; atlas.py layout far ; compose far ; encode far ; build.py farglb      distance pictures -> trees_far.glb, a node per tree
    python3 build.py data                             materials.d, plants.d, furniture.d (where the instancer looks for the distance trees), gaps
    node ../../../tools/merge-materials.mjs ; node ../../../tools/merge-catalog.mjs
    python3 build.py check                            budgets, materials, normals, faces of every finished file
"""
import json, math, os, sys, time
import numpy as np
from common import *
from treekit import CE, lift, write_glb

OUT = ROOT / "assets/plants"
INFO = CACHE / "info"; INFO.mkdir(exist_ok=True)
# id: (English, Hebrew, species [, form, taxon]) - the last three as in data/site/objects.json, for whoever places the trees
NAMES = {
    "ficus_a": ("Weeping fig street tree, round crown", "פיקוס השדרות, צמרת עגולה", "ficus"), "ficus_b": ("Weeping fig street tree, flat crown", "פיקוס השדרות, צמרת שטוחה", "ficus"),
    "olive_a": ("Old olive tree", "עץ זית עתיק", "olive"), "olive_b": ("Olive tree, short trunk", "עץ זית, גזע נמוך", "olive"), "carob_a": ("Carob tree, wide", "חרוב מצוי, רחב", "carob"), "carob_b": ("Carob tree, small", "חרוב מצוי, קטן", "carob"),
    "eucalyptus_a": ("River red gum, tall", "אקליפטוס המקור, גבוה", "eucalyptus"), "eucalyptus_b": ("River red gum, forked", "אקליפטוס המקור, מפוצל", "eucalyptus"), "cypress_a": ("Italian cypress, slender", "ברוש צריפי, צר", "cypress"), "cypress_b": ("Italian cypress, full", "ברוש צריפי, מלא", "cypress"),
    "broad_cypress_a": ("Old Mediterranean cypress, broad cone", "ברוש מצוי בוגר, חרוט רחב", "cypress", "broad_cone"), "broad_cypress_b": ("Old Mediterranean cypress, two leaders", "ברוש מצוי בוגר, דו־ראשי", "cypress", "broad_cone"), "pine_aleppo_a": ("Aleppo pine", "אורן ירושלים", "pine", "umbrella"), "jacaranda_a": ("Jacaranda, summer foliage", "סיגלון עלי־מימוסה", "jacaranda"),
    "washingtonia_a": ("Mexican fan palm, tall", "וושינגטוניה חסונה, גבוהה", "washingtonia"), "washingtonia_b": ("California fan palm with full skirt", "וושינגטוניה חוטית עם חצאית כפות יבשות", "washingtonia"), "date_palm_a": ("Date palm, tall", "תמר מצוי, גבוה", "date_palm"), "date_palm_b": ("Date palm, medium", "תמר מצוי, בינוני", "date_palm"),
    "canary_palm_a": ("Canary Island date palm, young", "תמר קנרי, צעיר", "date_palm", None, "Phoenix canariensis"), "queen_palm_a": ("Queen palm", "סיאגרוס רומנזוף", "date_palm", None, "Syagrus romanzoffiana"), "blossom_pink_a": ("Judas tree in blossom", "כליל החורש בפריחה", "blossom"), "street_young_a": ("Young street tree with two stakes", "עץ רחוב צעיר עם שתי סמוכות", "street_young")}
GAPS = [
    ("Surveyed trees", "Portraits of the individual trees around the plot", "Generic, botanically typical trees in one or two shapes per species; the survey (data/site/objects.json) gives place, height and crown, the asset is scaled to them", .75),
    ("Species near the plot", "No tree list of the municipality; species read from street panoramas and the ortho photo", "ficus = Ficus microcarpa/benjamina, eucalyptus = Eucalyptus camaldulensis, broad cypress = old Cupressus sempervirens, street_young = young broad-leaved street tree", .7),
    ("Blossom tree of the roof terrace (brochure p4, p5)", "The brochure does not name the species", "Judas tree (Cercis siliquastrum) in full flower with a few young leaves, 3.7 m", .6),
    ("Season", "One look per species only", "Summer foliage for all trees, jacaranda without flowers; only the roof tree is in blossom", .8),
    ("Bark", "No CC0 scans of exactly these species", "Closest scans, tinted: willow for olive, pine, carob, cypress and the blossom tree; cherry for ficus, jacaranda and the young street tree; sycamore for eucalyptus; one palm trunk for all palms", .7),
    ("Distance trees (assets/plants/trees_far.glb)", "The instancer has a fixed reach for the third level of vehicles only (REACH.vehicle, 150 m); for plants it is endless, so the fourth level comes on by size alone, from about 1.5 km", "Made like assets/vehicles/far.glb: one file, a node per tree, at most 16 triangles, `far` {glb, node} in data/plants.d/trees.json and data/furniture.d/trees.json; meant for REACH.plant = [38, 90, 260]. Pictures and colours carry the shade of the crown themselves, so material tree_far should get no sun shadow (it would darken the cards, which stand in the middle of the crown)", .8)]


def extent(L, step=.03):
    """opaque size of a tree (the cards are larger than their leaves): x0 y0 z0 x1 y1 z1"""
    from look import atlas, flat
    A, F, fl, _, _ = flat(L); at = atlas(); P = A[:, :3]; lo, hi = P.min(0), P.max(0); o = []
    for a, b, c in ((0, 2, 1), (1, 2, 0)):
        W, H = int((hi[a] - lo[a]) / step) + 2, int((hi[b] - lo[b]) / step) + 2; I = zraster(W, H, np.column_stack([(P[:, a] - lo[a]) / step, (hi[b] - P[:, b]) / step, P[:, c]]), F, A[:, 6:8], at["alpha"], fl)[0] >= 0; x, y = np.nonzero(I.sum(0) > 2)[0], np.nonzero(I.sum(1) > 2)[0]; o.append((lo[a] + x[0] * step, lo[a] + (x[-1] + 1) * step, hi[b] - (y[-1] + 1) * step, hi[b] - y[0] * step))
    return [o[0][0], o[1][0], 0., o[0][1], o[1][1], (o[0][3] + o[1][3]) / 2]


def trees(ids):
    import cv2, species
    from look import sheet
    (CACHE / "sheet").mkdir(exist_ok=True); src = max(f.stat().st_mtime for f in [HERE / f"{m}.py" for m in ("species", "skeleton", "treekit", "common")] + [ATL / "atlas_trees.json"]); force = "force" in ids; ids = [i for i in ids if i != "force"]
    for n in ids or species.TREES:
        if not force and (INFO / f"{n}.json").exists() and (INFO / f"{n}.json").stat().st_mtime > src and (OUT / f"{n}.glb").exists(): print(n, "is up to date", flush=True); continue
        t = time.time(); T = species.TREES[n]["f"](); e = extent(T["lods"][0]); k = T["size"][0] / e[5]
        for l in T["lods"]:
            for m in l.values():
                for a in m.a: a[:, :3] *= k; a[:, 11] = lift(a[:, 11])          # design height = height of the opaque tree; occlusion as the renderer needs it
        b = [v * k for v in e]; tris, box = write_glb(OUT / f"{n}.glb", T["lods"]); np.savez_compressed(GLB / f"{n}.npz", **{f"{m}|{k}": v for m, q in T["lods"][0].items() for k, v in zip("af", (q.done()[0].astype(np.float32), q.done()[1].astype(np.int32)))}, ids=np.array(CE.ids))
        (INFO / f"{n}.json").write_text(json.dumps(dict(lods=tris, bbox=b, materials=sorted({m for l in T["lods"] for m in l}), bytes=(OUT / f"{n}.glb").stat().st_size)))
        if os.environ.get("SHEET") != "0": cv2.imwrite(str(CACHE / "sheet" / f"{n}.jpg"), sheet(T, n, short=os.environ.get("SHEET") == "2"), [cv2.IMWRITE_JPEG_QUALITY, 88])
        print(f"{n}: {tris} triangles, fit {T.get('match')}, {b[3] - b[0]:.1f} x {b[4] - b[1]:.1f} x {b[5]:.1f} m, {(OUT / f'{n}.glb').stat().st_size / 1e6:.2f} MB, {time.time() - t:.0f} s", flush=True)


# ---------------------------------------------------------------- materials
def materials():
    import cv2
    from atlas import lay
    L = lay()["cells"]; c = lambda h: hexlin(h)
    def mean(names): z = [np.load(next(d / f"{n}.npz" for d in (CELL,) if (d / f"{n}.npz").exists())) for n in names]; w = [q["a"].astype(float) / 255 for q in z]; return (sum((srgb2lin(q["rgb"] / 255.) * a[..., None]).sum((0, 1)) for q, a in zip(z, w)) / sum(a.sum() for a in w)) * .80
    def leaf(names, **k): return {**dict(set=None, atlas="atlas_trees", tile=1, color="#ffffff", rough=.6, roughTex=1, metal=0, normal=.9, spec=.3, coat=0, coatRough=.05, sheen=0, emit=None, flags=["foliage", "two_sided"], alphaTest=.5, translucency=.3, slot=None, avg=[round(float(v), 4) for v in mean(names)]), **k}
    def bark(set_, tile, rough, color="#ffffff", normal=1.0, avg=(.2, .17, .13)): return dict(set=set_, tile=tile, color=color, rough=rough, roughTex=1, metal=0, normal=normal, spec=.4, coat=0, coatRough=.05, sheen=0, emit=None, flags=[], alphaTest=0, translucency=0, slot=None, avg=[round(float(a * b), 4) for a, b in zip(avg, hexlin(color))])
    def plain(color, rough, spec=.5): return dict(set=None, tile=1, color=color, rough=rough, roughTex=0, metal=0, normal=0, spec=spec, coat=0, coatRough=.05, sheen=0, emit=None, flags=[], alphaTest=0, translucency=0, slot=None, avg=[round(float(v), 4) for v in hexlin(color)])
    br, gr, pa, eu = (.217, .172, .130), (.33, .305, .268), (.33, .285, .228), (.47, .415, .335)
    M = {"bark_brown": bark("bark_brown", 1.0, .93, "#f2ece6", avg=br), "bark_grey": bark("bark_grey", 1.0, .86, "#e6e2da", avg=gr), "bark_palm": bark("bark_palm", 1.0, .90, "#eee6da", avg=pa), "bark_eucalyptus": bark("bark_eucalyptus", 1.1, .72, avg=eu), "bark_olive": bark("bark_brown", .8, .93, "#fcfdff", 1.1, br), "bark_pine": bark("bark_brown", 1.0, .93, "#f5d2ba", 1.1, br), "bark_cypress": bark("bark_brown", 1.0, .93, "#fff6ea", avg=br),
            "leaf_ficus": leaf(["ficus0", "ficus1", "ficus2"]), "leaf_olive": leaf(["olive0", "olive1", "olive2"]), "leaf_carob": leaf(["carob0", "carob1", "carob2"]), "leaf_eucalyptus": leaf(["eucb0", "eucb1"]), "leaf_cypress": leaf(["cypress0", "cypress1"]), "leaf_pine": leaf(["pineb0", "pineb1"]), "leaf_jacaranda": leaf(["jac1", "jac2"]), "leaf_street": leaf(["street0", "street1"]), "petal_blossom": leaf(["blossom0", "blossom1"]),
            "leaf_date": leaf(["date0", "date1"]), "leaf_syagrus": leaf(["syag0"]), "leaf_washingtonia": leaf(["wash0", "wash1"]), "leaf_palm_dead": leaf(["wash_dead0", "wash_dead1"]), "palm_petiole": plain("#827c46", .55), "wood_stake": {**plain("#c3ab88", .74), "set": "wood_oak", "tile": 1.2, "roughTex": 1, "normal": 1.2, "grain": True, "avg": [.418, .312, .190]}, "tree_far": leaf(["ficus0", "euc0", "olive0"], atlas="atlas_trees_far")}
    for k, (r, t, s) in LEAFMAT.items(): M[k].update(rough=r, translucency=t, spec=s)
    for k, c in LEAF.items(): M[k]["color"] = "#" + "".join(f"{round(float(v) * 255):02x}" for v in lin2srgb(c)); M[k]["avg"] = [round(a * b, 4) for a, b in zip(M[k]["avg"], c)]
    return M


def far(ids):
    """portraits and cards of the distance trees (needs assets of `trees`)"""
    import far as f
    for n in ids or NAMES:
        g = GLB / f"{n}.npz"; m = f.MESH / f"{n}.npz"
        if not g.exists() or (m.exists() and m.stat().st_mtime > g.stat().st_mtime): continue
        t = time.time(); f.keep(n, f.make(n)); print(f"{n}: portraits {time.time() - t:.0f} s", flush=True)


def farglb(ids):
    """distance GLBs (needs the layout of the far atlas)"""
    import far as f
    L = [n for n in ids or NAMES if (f.MESH / f"{n}.npz").exists()]; print("distance trees", dict(zip(L, f.glb(L))), flush=True)


def data():
    M = materials(); (ROOT / "data/materials.d/trees.json").write_text("{\n" + ",\n".join(f' "{k}": {json.dumps(v)}' for k, v in M.items()) + "\n}\n"); D = {}; p = OUT / "trees_far.glb"; far = {}
    if p.exists(): b = p.read_bytes(); J = json.loads(b[20:20 + int.from_bytes(b[12:16], "little")]); far = {q["name"]: J["accessors"][J["meshes"][q["mesh"]]["primitives"][0]["indices"]]["count"] // 3 for q in J["nodes"]}
    for n, (en, he, sp, *more) in NAMES.items():
        f = INFO / f"{n}.json"
        if not f.exists(): continue
        i = json.loads(f.read_text()); b = i["bbox"]; D[n] = dict(name_en=en, name_he=he, species=sp, **{k: v for k, v in zip(("form", "taxon"), more) if v}, size=[round(b[3] - b[0], 2), round(b[4] - b[1], 2), round(b[5], 2)], bbox=[[round(v, 3) for v in b[:3]], [round(v, 3) for v in b[3:]]], lods=i["lods"], glb=f"assets/plants/{n}.glb", materials=i["materials"])
        if n in far: D[n]["lods"] = i["lods"] + [far[n]]; D[n]["far"] = dict(glb="assets/plants/trees_far.glb", node=n)                       # like data/vehicles.json
    C = {n: {**{k: v for k, v in q.items() if k in ("name_en", "name_he", "size", "bbox", "lods", "glb", "materials", "far")}, "group": "tree", "slots": [], "stretch": None} for n, q in D.items()}
    for f, q in (("plants.d", D), ("furniture.d", C)): (ROOT / f"data/{f}/trees.json").write_text("{\n" + ",\n".join(f' "{k}": {json.dumps(v, ensure_ascii=False)}' for k, v in q.items()) + "\n}\n")
    print(len(D), "trees"); (ROOT / "data/gaps/trees.json").write_text(json.dumps([dict(item=a, what_is_missing=b, what_we_assumed=c, confidence=d) for a, b, c, d in GAPS], ensure_ascii=False, indent=1) + "\n")


def check(ids):
    """every finished file against CONTRACT 3.x: levels and budgets, known materials, finite numbers, unit normals, faces that look the way their normals do, no empty triangles, uv inside the atlas, foot on the ground"""
    from treekit import read_glb
    known = json.loads((ROOT / "data/materials.json").read_text()); far = OUT / "trees_far.glb"; total = 0
    def one(M, cap):
        e = []; t = sum(len(f) for _, f in M.values()); e += [f"{t} > {cap} triangles"] if t > cap else []
        for m, (a, f) in M.items():
            P, N = a[f][..., :3], a[f][..., 3:6]; g = np.cross(P[:, 1] - P[:, 0], P[:, 2] - P[:, 0]); A = np.linalg.norm(g, axis=1) / 2; against = float(A[(g * N.sum(1)).sum(1) < 0].sum() / A.sum()); ln = np.linalg.norm(a[:, 3:6], axis=1)
            e += [f"{m}: unknown material"] * (m not in known) + [f"{m}: not finite"] * (not np.isfinite(a).all()) + [f"{m}: normals {ln.min():.2f} .. {ln.max():.2f}"] * bool(ln.min() < .95 or ln.max() > 1.05) + [f"{m}: {(A < 1e-9).sum()} empty triangles"] * bool((A < 1e-9).sum() > .002 * len(f)) + [f"{m}: {against:.1%} of the area faces against its normals"] * (against > (.03 if a[0, 14] >= 0 else .004)) + [f"{m}: uv outside of the atlas"] * bool(a[0, 14] >= 0 and (a[:, 6:8].min() < 0 or a[:, 6:8].max() > 1)) + [f"{m}: black vertices"] * bool((a[:, 8:11].max(1) < .02).any())
        return t, e
    for n in ids or NAMES:
        L = [read_glb(OUT / f"{n}.glb", l) for l in range(3)]; r = [one(M, c) for M, c in zip(L, (22000, 5000, 700))]; P = np.concatenate([a[:, :3] for a, _ in L[0].values()]); box = P.max(0) - P.min(0); e = [f"LOD{l} {q}" for l, (_, k) in enumerate(r) for q in k] + [f"foot at {P[:, 2].min():.2f} m"] * bool(P[:, 2].min() > 0 or P[:, 2].min() < -.6); total += bool(e)
        print(f"{n:16s} {str([t for t, _ in r]):20s} {box[0]:5.1f} x {box[1]:4.1f} x {P[:, 2].max():4.1f} m  {(OUT / f'{n}.glb').stat().st_size / 1e6:.2f} MB  {'; '.join(e) or 'ok'}", flush=True)
    if far.exists():
        b = far.read_bytes(); J = json.loads(b[20:20 + int.from_bytes(b[12:16], "little")]); t = {q["name"]: sum(J["accessors"][p["indices"]]["count"] // 3 for p in J["meshes"][q["mesh"]]["primitives"]) for q in J["nodes"]}; print("trees_far.glb", len(t), "trees, triangles", sorted(set(t.values())), "missing:", [n for n in NAMES if n not in t] or "none"); total += max(t.values()) > 16
    print("all in order" if not total else f"{total} files with findings"); return total


if __name__ == "__main__":
    c, *a = sys.argv[1:]; {"cells": lambda a: __import__("twigs").main(a), "trees": trees, "far": far, "farglb": farglb, "data": lambda a: data(), "check": check}[c](a)
