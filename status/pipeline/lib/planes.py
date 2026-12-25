#!/usr/bin/env python3
"""Faces of different materials that lie in one plane flicker, because the depth buffer cannot tell which is in front. This step finds them in a finished GLB and moves the smaller patch a hair outwards.

    python3 status/pipeline/lib/planes.py FILE.glb ... [--by .0025] [--least 8] [--dry]

--by     how far a patch moves, in metres: .0005 for furniture and rooms (seen from .5 to 10 m), .0025 for the surroundings (2 mm are told apart at 200 m)
--least  smallest shared area in cm2 that counts
Only drawn parts count (no ray stand-ins, no coarse levels). A patch = the connected triangles of one material in one plane. Positions change in place, nothing else: light map coordinates, indices and order stay.
From Python: planes.apart(path, by=.0025) -> list of what was moved
"""
import json, struct, sys
from collections import defaultdict
import cv2, numpy as np

NUM = {5126: ("f4", 4), 5125: ("u4", 4), 5123: ("u2", 2), 5121: ("u1", 1)}; WIDE = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4}


def drawn(x):
    n = x.get("name", ""); last = n.split("/")[-1]
    return "mesh" in x and not (n.endswith("proxy") or any(w in n for w in ("LOD1", "LOD2", "LOD3")) or last == "rt" or last.startswith("rt_") or (x.get("extras") or {}).get("rt") == "proxy")


class Model:
    def __init__(s, path):
        s.path = path; b = bytearray(open(path, "rb").read()); n = struct.unpack("<I", b[12:16])[0]; s.js = json.loads(b[20:20 + n]); s.bin = b[28 + n:]; s.prims = []; P, M, W, K, V = [], [], [], [], []
        if any(q.get("extensions") for m in s.js["meshes"] for q in m["primitives"]): raise SystemExit(f"{path}: compressed copy, needs the original file")
        for x in s.js["nodes"]:
            if not drawn(x) or any(k in x for k in ("rotation", "scale", "matrix")): continue
            t = np.array(x.get("translation", [0, 0, 0]), float)
            for q in s.js["meshes"][x["mesh"]]["primitives"]:
                pos = s.view(q["attributes"]["POSITION"]); I = s.view(q["indices"])[:, 0].reshape(-1, 3).astype(int); k = len(s.prims); s.prims.append((pos, q["attributes"]["POSITION"])); P.append(pos.astype(float)[I] + t); V.append(I); M += [s.js["materials"][q["material"]]["name"]] * len(I); W += [x["name"]] * len(I); K += [k] * len(I)
        s.P, s.M, s.W, s.K, s.V = np.concatenate(P), np.array(M), np.array(W), np.array(K), np.concatenate(V); c = np.cross(s.P[:, 1] - s.P[:, 0], s.P[:, 2] - s.P[:, 0]); a = np.linalg.norm(c, axis=1); s.n = c / np.maximum(a, 1e-12)[:, None]; s.a = a / 2; s.ok = a > 1e-7

    def view(s, i):
        a = s.js["accessors"][i]; v = s.js["bufferViews"][a["bufferView"]]; t, w = NUM[a["componentType"]]; c = WIDE[a["type"]]
        return np.ndarray((a["count"], c), "<" + t, s.bin, v.get("byteOffset", 0) + a.get("byteOffset", 0), (v.get("byteStride") or w * c, w))

    def pairs(s, least):
        """triangles of different materials in one plane that cover each other: [(i, j, area)]; shared area below `least` (m2, summed over a patch pair) is left out later"""
        P, n, M = s.P, s.n, s.M; lo, hi, c = P.min(1), P.max(1), P.mean(1); cell = defaultdict(list); N3 = [0, 1, 2]
        for i in np.flatnonzero(s.ok):
            a0, b0 = np.floor(lo[i]).astype(int), np.floor(hi[i]).astype(int)
            if np.prod(b0 - a0 + 1) > 4000: b0 = np.minimum(b0, a0 + 60)
            k = tuple(np.round(n[i] * 20).astype(int))
            for x in range(a0[0], b0[0] + 1):
                for y in range(a0[1], b0[1] + 1):
                    for z in range(a0[2], b0[2] + 1): cell[k, x, y, z].append(i)
        cand = set()
        for L in cell.values():
            L = np.array(L); m = M[L]
            if len(L) < 2 or (m == m[0]).all(): continue
            for u, i in enumerate(L):
                J = L[u + 1:]; J = J[M[J] != M[i]]
                if not len(J): continue
                J = J[(n[J] @ n[i] > .99995) & (lo[J] < hi[i] + 1e-4).all(1) & (hi[J] > lo[i] - 1e-4).all(1)]
                if len(J): J = J[np.minimum(np.abs((P[J] - P[i][0]) @ n[i]).max(1), np.abs(((c[J] - c[i]) * n[J]).sum(1))) < 2e-4]; cand.update((min(i, q), max(i, q)) for q in J)
        out = []; turn = lambda w: w if (w[1, 0] - w[0, 0]) * (w[2, 1] - w[0, 1]) - (w[1, 1] - w[0, 1]) * (w[2, 0] - w[0, 0]) > 0 else w[::-1].copy()
        for i, q in cand:
            N = n[i]; r = np.array([0, 0, 1.]) if abs(N[2]) < .9 else np.array([1., 0, 0]); U = np.cross(r, N); U /= np.linalg.norm(U); V = np.cross(N, U); flat = lambda w: turn(np.stack([(w - c[i]) @ U, (w - c[i]) @ V], 1).astype(np.float32) * 1000)
            if "fitout" in str(s.path) and s.W[i].split("/")[:3] != s.W[q].split("/")[:3]: continue            # other layouts of an office are never shown together
            w, _ = cv2.intersectConvexConvex(flat(P[i]), flat(P[q])); w /= 1e6
            if w > 1e-6: out.append((i, q, w))
        return out

    def patches(s):
        """number of the patch of each triangle: connected by shared corners (places, not numbers), same primitive, same plane"""
        p = np.arange(len(s.P)); at = {}
        def root(i):
            while p[i] != i: p[i] = p[p[i]]; i = p[i]
            return i
        for i in np.flatnonzero(s.ok):
            key = tuple(np.round(s.n[i] * 200).astype(int))
            for q in np.round(s.P[i] * 1e4).astype(int): k = (s.K[i], *q, key); j = at.setdefault(k, i); a, b = root(i), root(j); p[max(a, b)] = min(a, b)
        return np.array([root(i) for i in range(len(p))])

    def save(s):
        for q in {i for _, i in s.prims}: v = s.view(q); s.js["accessors"][q].update(min=[float(x) for x in v.min(0)], max=[float(x) for x in v.max(0)])
        j = json.dumps(s.js, separators=(",", ":")).encode(); j += b" " * (-len(j) % 4)
        open(s.path, "wb").write(struct.pack("<4sII", b"glTF", 2, 28 + len(j) + len(s.bin)) + struct.pack("<I4s", len(j), b"JSON") + j + struct.pack("<I4s", len(s.bin), b"BIN\0") + bytes(s.bin))


def apart(path, by=.0025, least=8, dry=False, rounds=4):
    moved = []
    for _ in range(rounds):
        m = Model(path); L = m.pairs(least)
        if not L: break
        pt = m.patches(); area = np.bincount(pt, m.a, len(m.P)); S = defaultdict(float)
        for i, q, w in L: a, b = pt[i], pt[q]; S[(a, b) if (area[a], a) < (area[b], b) else (b, a)] += w          # the smaller patch comes first and moves
        S = {k: w for k, w in S.items() if w * 1e4 >= least}
        if not S: break
        go = {a for a, _ in S}; stay = {b for _, b in S}; go = {a for a in go if a not in stay} or go                 # in a stack of three the smallest goes first, the next one in the next round
        for a in go:
            T = np.flatnonzero(pt == a); k = m.K[T[0]]; v = np.unique(m.V[T]); n = m.n[T[0]]; f = [b for (x, b) in S if x == a][0]; e = m.P[T].mean((0, 1)); moved.append((m.M[a], m.M[f], round(sum(w for (x, _), w in S.items() if x == a) * 1e4, 1), [round(float(x), 2) for x in (e[0], -e[2], e[1])], m.W[a]))
            if not dry: m.prims[k][0][v] += (n * by).astype("f4")
        if dry: break
        m.save()
    return moved


if __name__ == "__main__":
    a = sys.argv[1:]; opt = lambda n, d: float(a.pop(a.index(n) + 1)) if n in a else d; by, least = opt("--by", .0025), opt("--least", 8.)
    for f in (x for x in a if x.endswith(".glb")):
        R = apart(f, by, least, "--dry" in a); print(f"{f.split('/')[-1]}: {len(R)} patches moved, {sum(r[2] for r in R):.0f} cm2 shared")
        if "-v" in a: [print("   ", *r) for r in sorted(R, key=lambda r: -r[2])[:20]]
