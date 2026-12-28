#!/usr/bin/env python3
"""Furniture of the library that carries the mark of STATUS, made again for this building: without the mark, the reception desks with the name of the building instead.

    SHOWCASE_ROOT=buildings/<id> python3 status/pipeline/shell/brand.py
Writes real files assets/furniture/{lobby_desk,lobby_desk_dark,laptop}.glb in place of the links to the library (a file of the building's own stays when the links are made anew)."""
import json, os, struct, sys
from pathlib import Path
import numpy as np
sys.path.insert(0, str(Path(__file__).resolve().parent))
import letters
from plain import plain
from plans import HOME, OWN, ROOT, building
from meshkit import triangulate
#         where the mark is, in the axes of the file: material, lowest and highest corner; where the name goes: centre x, height of the baseline, distance of the face, largest width, height of the capitals
MARKS = {"lobby_desk": [("gold_brushed", (.66, .38, -1), (1.42, 1.02, -.5488))], "lobby_desk_dark": [("gold_brushed", (-.45, .27, -1), (.45, 1.02, -.4380))],
         "laptop": [("chrome", (-1, -1, -1), (1, 1, 1)), ("screen_ui_gold", (-.026, .10, -1), (.0245, .16, 1))]}
NAME = {"lobby_desk": (1.02, .70, .5497, .95, .115), "lobby_desk_dark": (0., .62, .4405, 1.3, .16)}


def read(f):
    b = f.read_bytes(); n = struct.unpack("<I", b[12:16])[0]; return json.loads(b[20:20 + n]), bytearray(b[28 + n:])


def write(f, j, B):
    j["buffers"] = [{"byteLength": len(B)}]; t = json.dumps(j, separators=(",", ":"), ensure_ascii=False).encode(); t += b" " * (-len(t) % 4); B = bytes(B) + b"\0" * (-len(B) % 4); tmp = f.with_name(f".{f.name}.{os.getpid()}")
    tmp.write_bytes(struct.pack("<4sII", b"glTF", 2, 28 + len(t) + len(B)) + struct.pack("<I4s", len(t), b"JSON") + t + struct.pack("<I4s", len(B), b"BIN\0") + B); os.replace(tmp, f)      # takes the place of the link, not of its target


def make(id, text):
    j, B = read(plain(HOME / f"assets/furniture/{id}.glb")); A, V = j["accessors"], j["bufferViews"]; names = [m["name"] for m in j["materials"]]; gone = 0

    def get(i, t, k): v = V[A[i]["bufferView"]]; return np.frombuffer(bytes(B), t, A[i]["count"] * k, v.get("byteOffset", 0) + A[i].get("byteOffset", 0)).reshape(-1, k)

    def add(a, t, kind, target, **k):
        while len(B) % 4: B.append(0)
        V.append({"buffer": 0, "byteOffset": len(B), "byteLength": a.nbytes, "target": target}); B.extend(a.tobytes()); A.append({"bufferView": len(V) - 1, "componentType": t, "count": len(a) if kind != "SCALAR" else a.size, "type": kind, **k}); return len(A) - 1
    for nd in j["nodes"]:
        if "mesh" not in nd: continue
        P = j["meshes"][nd["mesh"]]["primitives"]; like = None
        for p in list(P):
            I = get(p["indices"], {5121: "<u1", 5123: "<u2", 5125: "<u4"}[A[p["indices"]]["componentType"]], 1).reshape(-1, 3).astype("<u4"); X = get(p["attributes"]["POSITION"], "<f4", 3); keep = np.ones(len(I), bool); like = like or p
            for m, lo, hi in MARKS[id]:
                if names[p["material"]] == m: keep &= ~((X[I] > lo).all((1, 2)) & (X[I] < hi).all((1, 2)))
            if keep.all(): continue
            gone += int((~keep).sum())
            if keep.any(): p["indices"] = add(I[keep].ravel(), 5125, "SCALAR", 34963)
            else: P.remove(p)
        if id in NAME and text and (nd.get("name") or "LOD0")[-1] in "01":
            G, w, _ = letters.line(text); cx, z0, y, W, cap = NAME[id]; k = min(cap, W / w); t = .012; v, n, f = [], [], []
            for g in G:                                                          # front faces look along +y of the plan = -z of the file; read from there x runs to the left
                q = lambda c: (cx + w * k / 2 - c[0] * k, z0 + c[1] * k); rs = [[q(c) for c in r.coords[:-1]] for r in (g.exterior, *g.interiors)]; a, T = triangulate(rs[0], rs[1:]); b = len(v); v += [(x, z, -(y + t)) for x, z in a]; n += [(0, 0, -1)] * len(a); f += [[b + e for e in x] for x in T]
                if nd.get("name", "LOD0").endswith("0"):
                    for r in rs:
                        for c, d in zip(r, r[1:] + r[:1]): e = np.subtract(d, c); h = np.array([e[1], -e[0]]) / max(1e-9, np.hypot(*e)); b = len(v); v += [(*c, -y), (*d, -y), (*d, -(y + t)), (*c, -(y + t))]; n += [(*h, 0)] * 4; f += [[b, b + 1, b + 2], [b, b + 2, b + 3]]
            v, n, f = np.array(v, "<f4"), np.array(n, "<f4"), np.array(f, "<u4"); s = np.einsum("ij,ij->i", np.cross(v[f[:, 1]] - v[f[:, 0]], v[f[:, 2]] - v[f[:, 0]]), n[f[:, 0]]); f[s < 0] = f[s < 0][:, ::-1]; c = np.full((len(v), 4), 255, "u1"); C = like["attributes"].get("COLOR_0"); at = {"POSITION": add(v, 5126, "VEC3", 34962, min=[float(q) for q in v.min(0)], max=[float(q) for q in v.max(0)]), "NORMAL": add(n, 5126, "VEC3", 34962), "TEXCOORD_0": add(np.array(v[:, :2], "<f4"), 5126, "VEC2", 34962)}
            if C is not None: at["COLOR_0"] = add(c, 5121, "VEC4", 34962, normalized=True)
            if "gold_brushed" not in names: names.append("gold_brushed"); j["materials"].append({"name": "gold_brushed"})
            q = next((p for p in P if names[p["material"]] == "gold_brushed" and False), None); P.append({"attributes": at, "indices": add(f.ravel(), 5125, "SCALAR", 34963), "material": names.index("gold_brushed"), "mode": 4})
    f = ROOT / f"assets/furniture/{id}.glb"; f.parent.mkdir(parents=True, exist_ok=True); write(f, j, B); return gone


if __name__ == "__main__":
    if OWN: sys.exit("SHOWCASE_ROOT is not set: the library itself keeps its mark")
    N = building().get("name") or {}; text = N.get("en") or N.get("he") or ""
    for id in MARKS: print(f"{id}: {make(id, text)} triangles of the mark taken away" + (f", \"{text}\" put on" if id in NAME and text else ""))
