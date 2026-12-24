"""Rebuilds the whole set: indoor plants (catalogue group "plant") and low outdoor planting + foliage atlas "atlas_low".
usage: python3 build.py [step …]     steps (default = all, cached work is skipped):
  fetch    CC0 scans -> cache                      leaves   single leaves (scans + procedural)
  sprigs   modelled sprigs / flower heads, baked   atlas    pack + compose
  views    distance views of the finished plants   plants   GLBs with LOD0-2 -> assets/plants, assets/furniture
  encode   atlas_low_*.ktx2                        data     materials, plants.d, furniture.d, credits, gaps + merge
Run the long steps through status/tools/heavy.  Cache: $SCRATCH/plants_low/cache (or $PLANTS_LOW_CACHE).
After changing a plant: outdoor.py / indoor.py <id>, lod2.py, atlas.py compose, the plant again, calibrate.py <id> (colour of LOD1/2 -> gain.json), the plant again, encode, data.
Pictures: view.mjs with a small json file (own viewer with atlas, bent normals and shadows)."""
import json, subprocess, sys
import numpy as np
from common import *

STEPS = ["fetch", "leaves", "sprigs", "atlas", "views", "plants", "encode", "data"]
sh = lambda *a: subprocess.run([sys.executable, *a], cwd=HERE, check=True)
def fetch(): sh("fetch.py")
def leaves(): (LEAF / "leaves.json").exists() or sh("leaves.py")
def sprigs(): sh("sprigs.py")
def atlas(): sh("atlas.py", "layout", "compose")
def views(): sh("lod2.py"); sh("atlas.py", "compose")
def encode(): sh("atlas.py", "encode")


def plants():
    sh("outdoor.py"); sh("indoor.py")


def glb(path):
    """-> [(lod, material, uv, colour, triangle area, faces)]"""
    import struct
    b = path.read_bytes(); n = struct.unpack_from("<I", b, 12)[0]; j = json.loads(b[20:20 + n]); B = b[28 + n:]; T = {5126: ("<f4", 1), 5123: ("<u2", 65535), 5125: ("<u4", 1), 5121: ("u1", 255), 5120: ("i1", 127)}; K = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4}
    def acc(i):
        a = j["accessors"][i]; v = j["bufferViews"][a["bufferView"]]; t, q = T[a["componentType"]]; c = K[a["type"]]; dt = np.dtype(t); s = v.get("byteStride", dt.itemsize * c); r = np.lib.stride_tricks.as_strided(np.frombuffer(B, dt, offset=v["byteOffset"], count=(v["byteLength"]) // dt.itemsize), (a["count"], c), (s, dt.itemsize)); return r / q if a.get("normalized") else r.astype(float)
    for l, m in enumerate(j["meshes"]):
        for p in m["primitives"]:
            P, F = acc(p["attributes"]["POSITION"]), acc(p["indices"]).reshape(-1, 3).astype(int); q = P[F]; yield l, j["materials"][p["material"]]["name"], acc(p["attributes"]["TEXCOORD_0"]), acc(p["attributes"]["COLOR_0"]), np.linalg.norm(np.cross(q[:, 1] - q[:, 0], q[:, 2] - q[:, 0]), axis=1) / 2, F


def measure(path):
    """bounding box of LOD0 in the building frame (z up) and triangles per LOD"""
    import struct
    b = path.read_bytes(); j = json.loads(b[20:20 + struct.unpack_from("<I", b, 12)[0]]); A = j["accessors"]; q = [A[p["attributes"]["POSITION"]] for p in j["meshes"][0]["primitives"]]; lo, hi = np.min([a["min"] for a in q], 0), np.max([a["max"] for a in q], 0); lo, hi = np.array([lo[0], -hi[2], lo[1]]), np.array([hi[0], -lo[2], hi[1]])
    return dict(size=[round(float(v), 2) for v in hi - lo], bbox=[lo.round(3).tolist(), hi.round(3).tolist()], lods=[sum(A[p["indices"]]["count"] for p in m["primitives"]) // 3 for m in j["meshes"]])


def averages(files):
    """area weighted mean albedo per foliage material (opaque texels x tint) and the materials of every file"""
    A = np.load(CACHE / "atlas/albedo.npy"); S = A.shape[0]; acc, used = {}, {}; rng = np.random.default_rng(1)
    for f in files:
        for l, m, U, C, ar, F in glb(f):
            used.setdefault(f.stem, set()).add(m)
            if l or not m.startswith("fol_"): continue
            r1, r2 = np.sqrt(rng.random((len(F), 6))), rng.random((len(F), 6)); w = np.stack([1 - r1, r1 * (1 - r2), r1 * r2], -1); uv = np.einsum("fsk,fkc->fsc", w, U[F]); c = np.einsum("fsk,fkc->fsc", w, C[F])[..., :3]; t = A[np.clip(((1 - uv[..., 1]) * S).astype(int), 0, S - 1), np.clip((uv[..., 0] * S).astype(int), 0, S - 1)].astype(np.float32); k = (t[..., 3] > .5) * ar[:, None]; s = acc.setdefault(m, [np.zeros(3), 0.0]); s[0] += (srgb2lin(t[..., :3]) * c * k[..., None]).sum((0, 1)); s[1] += k.sum()
    return {m: (s / n).tolist() for m, (s, n) in acc.items() if n}, used


GAPS = [
    ("Species and positions of the planting", "The brochure renders show plant types but no planting plan or species list", "Mediterranean species that match the pictures and grow in Nesher: lavender, Mexican bush sage, rosemary, euryops, lantana, pentas, agapanthus, fountain grass, blue fescue, New Zealand flax, boxwood, mastic, bougainvillea, ivy, silver dichondra", .6),
    ("Plant sizes", "No sizes in the brochure", "Read from the renders on p. 9, 10, 13 and 14 against door height and people: lavender mounds 1.2-1.4 m wide, clipped balls 1.5 m, other shrubs 0.8-1.4 m", .55),
    ("Indoor plants and pots", "Only the lobby (p. 11, 12) shows indoor planting, offices are not shown with product data", "Common office plants in plain off-white fibre-stone pots with natural pebbles; pot shape is our own design", .5),
    ("Season", "The renders show everything in flower at once", "All flowering plants are modelled in full bloom; the wild grass is dry (May to October)", .7),
]


def data():
    import atlas as at, bake, indoor, materials, outdoor, sprigs as sp
    D = ROOT / "data"; dump = lambda f, o: (f.parent.mkdir(parents=True, exist_ok=True), f.write_text(json.dumps(o, ensure_ascii=False, indent=1) + "\n")); src = {"plants": outdoor.PLANTS, "furniture": indoor.PLANTS}
    avg, used = averages([ROOT / f"assets/{k}/{i}.glb" for k, P in src.items() for i in P]); materials.write(avg)
    def rec(id, d, folder): r = dict(name_en=d["name_en"], name_he=d["name_he"], **measure(ROOT / f"assets/{folder}/{id}.glb"), glb=f"assets/{folder}/{id}.glb", materials=sorted(used[id])); r.update({k: d[k] for k in ("stretch", "origin", "spacing") if d.get(k)}); return r
    dump(D / "plants.d/plants_low.json", {id: rec(id, d, "plants") for id, d in outdoor.PLANTS.items()})
    note = "leaves, stems and pebbles use atlas_low, the pot is modelled with a tiling material (planter_white / ceramic_white)"
    dump(D / "furniture.d/plants_low.json", {id: {**rec(id, d, "furniture"), "group": "plant", "slots": [], "stretch": d.get("stretch"), "mount": "floor", "note": d.get("note", note)} for id, d in indoor.PLANTS.items()})
    # scans that really went into the atlas: replay the sprigs without rendering them
    for n, c in sp.CARDS.items(): c["f"](bake.Scene(n), c["i"])
    names = set(at.BIG) | set(bake._alpha); from leaves import SCAN; src = {}
    for n in names:
        if n in SCAN: src.setdefault(SCAN[n][0], set()).add(n)
    cr = []
    for i in sorted(src):
        f = SRC / i / "info.json"; use = "leaf scans, cut out, recoloured and re-rendered as sprigs in foliage atlas atlas_low"
        if f.exists(): q = json.loads(f.read_text()); cr.append(dict(name=q["name"], author=", ".join(q["authors"]), license="CC0-1.0", url=f"https://polyhaven.com/a/{i}", used_for=use))
        else: cr.append(dict(name=i, author="ambientCG", license="CC0-1.0", url=f"https://ambientcg.com/a/{i}", used_for=use))
    dump(D / "credits/plants_low.json", cr); dump(D / "gaps/plants_low.json", [dict(item=a, what_is_missing=b, what_we_assumed=c, confidence=d) for a, b, c, d in GAPS]); print(len(cr), "CC0 sources,", len(names), "leaves;", {k: [round(x, 3) for x in v] for k, v in avg.items()})
    for t in ("merge-materials.mjs", "merge-catalog.mjs"): print(subprocess.run(["node", str(ROOT / "tools" / t)], capture_output=True, text=True, check=True).stdout.strip()[-400:])


if __name__ == "__main__":
    for s in sys.argv[1:] or STEPS: print("==", s, flush=True); globals()[s]()
