"""Facts about catalogue models read from their GLB files: bounding box, footprint and light output (B frame, front = +y)."""
import json, math, struct
from functools import lru_cache
from pathlib import Path
import numpy as np
ROOT = Path(__file__).resolve().parents[2]
MAT = json.loads((ROOT / "data/materials.json").read_text())
CAT = json.loads((ROOT / "data/furniture.json").read_text()); CAT = CAT.get("items", CAT)


OUT = [ROOT]                                                  # further roots for assets made during the build (ids with a path)


def file(id): return next((r / id for r in OUT[::-1] if (r / id).exists()), ROOT / id) if "/" in id else ROOT / f"assets/furniture/{id}.glb"


@lru_cache(None)
def load(id):
    """{material: (positions Nx3 in B, triangle indices)} of LOD0"""
    f = file(id); b = f.read_bytes(); n = struct.unpack("<I", b[12:16])[0]; j = json.loads(b[20:20 + n]); q = memoryview(b)[28 + n:]; out = {}
    node = next((x for x in j["nodes"] if x.get("name") == "LOD0"), j["nodes"][0]); T = {5120: "i1", 5121: "u1", 5122: "<i2", 5123: "<u2", 5125: "<u4", 5126: "<f4"}
    def acc(i, w):
        a = j["accessors"][i]; v = j["bufferViews"][a["bufferView"]]; o = v.get("byteOffset", 0) + a.get("byteOffset", 0); t = np.dtype(T[a["componentType"]]); st = v.get("byteStride") or t.itemsize * w
        r = np.frombuffer(q, np.uint8, count=st * (a["count"] - 1) + t.itemsize * w, offset=o); r = np.stack([r[k * st:k * st + t.itemsize * w] for k in range(a["count"])]) if st != t.itemsize * w else r.reshape(-1, t.itemsize * w)
        r = np.frombuffer(r.tobytes(), t).reshape(-1, w).astype(float); return r / np.iinfo(t).max if a.get("normalized") else r
    s, tr = np.array(node.get("scale", (1, 1, 1)), float), np.array(node.get("translation", (0, 0, 0)), float)
    for p in j["meshes"][node["mesh"]]["primitives"]:
        v = acc(p["attributes"]["POSITION"], 3) * s + tr; v = np.stack([v[:, 0], -v[:, 2], v[:, 1]], 1); i = acc(p["indices"], 1).astype(int).reshape(-1, 3) if "indices" in p else np.arange(len(v)).reshape(-1, 3)
        m = j["materials"][p["material"]]["name"]; P, I = out.get(m, (np.zeros((0, 3)), np.zeros((0, 3), int))); out[m] = (np.concatenate([P, v]), np.concatenate([I, i + len(P)]))
    return out


@lru_cache(None)
def box(id):
    """(x0, y0, z0, x1, y1, z1)"""
    P = np.concatenate([p for p, _ in load(id).values()]); return tuple(P.min(0)) + tuple(P.max(0))


@lru_cache(None)
def light(id):
    """dict(klm, color, c = centre of the emitting surface, size = its extent in plan, channel) or None"""
    F, C, E, ch = 0.0, np.zeros(3), [], None; best = 0
    for m, (p, i) in load(id).items():
        e = (MAT.get(m) or {}).get("emit")
        if not e or e["channel"] in ("screen", "sign"): continue
        a, b, c = p[i[:, 0]], p[i[:, 1]], p[i[:, 2]]; A = np.linalg.norm(np.cross(b - a, c - a), axis=1) / 2; f = math.pi * e["knits"] * A.sum(); F += f; C += (((a + b + c) / 3) * A[:, None]).sum(0) / max(A.sum(), 1e-9) * f; E.append(p)
        if f > best: best, ch, col = f, e["channel"], e["color"]
    if not F: return None
    P = np.concatenate(E); return dict(klm=F, color=col, c=C / F, size=(P[:, 0].max() - P[:, 0].min(), P[:, 1].max() - P[:, 1].min()), channel=ch)


def repaint(id, swap, tag):
    """copy of a model with other material ids {old: new} -> id of the copy (path below status/)"""
    b = file(id).read_bytes(); n = struct.unpack("<I", b[12:16])[0]; j = json.loads(b[20:20 + n])
    for m in j["materials"]: m["name"] = swap.get(m["name"], m["name"])
    t = json.dumps(j, separators=(",", ":")).encode(); t += b" " * (-len(t) % 4); q = struct.pack("<III", 0x46546C67, 2, 20 + len(t) + len(b) - 20 - n) + struct.pack("<II", len(t), 0x4E4F534A) + t + b[20 + n:]
    stem = Path(id).stem.replace("bld_int_", ""); right = "_r" * stem.endswith("_r"); stem = stem[:-2] if right else stem; c = CAT.get(id, {})
    if "opening" in c: t = c.get("wall") or sum(c["wall_fit"]) / 2; stem += "_w{:.0f}_h{:.0f}_t{:.0f}".format(*(v * 1000 for v in (*c["opening"], t)))      # the viewer reads the size and the side of the hinges from the name
    name = f"assets/geo/bld_int_{stem}_{tag}{right}.glb"; f = OUT[-1] / name
    if not f.exists() or f.read_bytes() != q: f.write_bytes(q)
    return name


if __name__ == "__main__":
    for k in sorted(CAT):
        try: l = light(k)
        except Exception as e: print(k, "ERROR", e); continue
        if l and (k.startswith(("lamp", "chand", "lobby", "cafe", "display", "retail", "exit", "revol", "elev"))): print(f"{k:28s} {l['klm']:.3f} klm {l['color']} {l['channel']} c={np.round(l['c'], 2).tolist()} size={np.round(l['size'], 2).tolist()} box={np.round(box(k), 2).tolist()}")
