#!/usr/bin/env python3
"""Gives a rebuilt model the light map coordinates that the app already has, when its surfaces were only cut a little or moved by some centimetres. The maps of all storeys stay valid.

    adopt.py MODEL.glb NEW.glb OUT.glb [--far .45] [--atlas L04]        MODEL: the one in the app, NEW: fresh from its generator, OUT: NEW with the coordinates and ids of MODEL

unwrap.py would hand out new places, and new places need new light, for every storey that uses the model. Here every triangle looks for its own light in the old model, in the same node:
  same     the same three corners: their coordinates
  moved    the same triangle up to `far` away: the coordinates it had there
  cut      no such triangle: the chart of the nearest surface with the same direction (at most 5 cm in front of it or behind it), continued in a straight line; charts are never distorted
  beside   with --extend .2: the light at the nearest edge of a surface of the same material in the same plane, at most .2 m away (a board that goes on where the old one ended)
What finds nothing stays without light map (uv1 = 1, 1) and takes the irradiance volume. --atlas: checks against the atlas of a storey that every triangle lies on texels of the model.
Light that has changed because of the new shape is not in the maps: for larger changes unwrap.py and a new bake are the right way."""
import argparse, json, sys
from collections import Counter, defaultdict
from pathlib import Path

import cv2
import numpy as np
from unwrap import ROOT, Glb, put


def parts(g, uv):
    """per node: triangles with corners [n, 3, 3], direction, material, coordinates [n, 3, 2], address (mesh, primitive, vertex indices)"""
    name = {q["mesh"]: q["name"] for q in g.j["nodes"] if "mesh" in q}; shift = {q["mesh"]: np.array(q.get("translation", (0, 0, 0)), float) for q in g.j["nodes"] if "mesh" in q}; out = defaultdict(list)
    for m, k, p in g.prims():
        P = g.get(p["attributes"]["POSITION"]).astype(float) + shift[m]; I = g.get(p["indices"]).reshape(-1, 3).astype(int); T = P[I]; n = np.cross(T[:, 1] - T[:, 0], T[:, 2] - T[:, 0]); a = np.linalg.norm(n, axis=1); n = n / np.maximum(a, 1e-12)[:, None]
        w = uv.get((m, k)) if uv is not None else None; out[name[m]].append((T, n, np.full(len(T), g.j["materials"][p["material"]]["name"]), w[I] if w is not None else np.ones((len(T), 3, 2)), np.c_[np.full(len(T), m), np.full(len(T), k), I], a / 2))
    return {k: [np.concatenate([q[i] for q in v]) for i in range(6)] for k, v in out.items()}


def linear(T, W, n):
    """coordinates as a linear function of the place on the plane of triangle T: matrix [2, 3], offset [2]"""
    e, f = T[1] - T[0], T[2] - T[0]; M = np.stack([e, f, n]); D = np.stack([W[1] - W[0], W[2] - W[0], np.zeros(2)]); A = np.linalg.solve(M, D).T; return A, W[0] - A @ T[0]


def distance(p, T, n):
    """from a point to triangles [k, 3, 3] with the directions n, measured in their planes"""
    q = p - ((p - T[:, 0]) * n).sum(1)[:, None] * n; best = np.full(len(T), np.inf); inside = np.ones(len(T), bool)
    for i in range(3):
        a, b = T[:, i], T[:, (i + 1) % 3]; e = b - a; t = np.clip(((q - a) * e).sum(1) / np.maximum((e * e).sum(1), 1e-12), 0, 1); best = np.minimum(best, np.linalg.norm(q - a - t[:, None] * e, axis=1)); inside &= (np.cross(e, q - a) * n).sum(1) > -1e-9
    return np.where(inside, 0, best)


def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); a.add_argument("model"); a.add_argument("new"); a.add_argument("out"); a.add_argument("--far", type=float, default=.45); a.add_argument("--atlas"); a.add_argument("--alias", default="", help="alu_fin_side=fac_gasket,...: a surface that has changed its material looks for its light under the old name too"); a.add_argument("--extend", type=float, default=0, metavar="M"); a = a.parse_args()
    O, N = Glb(a.model), Glb(a.new); old, new = parts(O, O.old), parts(N, None); uv = {}; count = Counter(); size = Counter(); odd = []
    for m, k, p in N.prims():
        n = N.j["accessors"][p["attributes"]["POSITION"]]["count"]
        if any("TEXCOORD_1" in s for s in (q["attributes"] for q in N.j["meshes"][m]["primitives"])): sys.exit(f"{a.new} has light map coordinates already")
        uv[m, k] = np.ones((n, 2), np.float32)
    r = lambda v: tuple(np.round(v, 3).ravel() + 0.0); alias = dict(q.split("=") for q in a.alias.split(",") if q)
    LT, Ln, Lm, LW = (np.concatenate([q[k][(q[3] < .9999).any((1, 2))] for q in old.values()]) for k in range(4)) if a.extend else (None,) * 4

    def beside(T, n, mat):
        """coordinates of the nearest points of a lit surface of the same kind in the same plane"""
        k = np.nonzero((Lm == mat) & (Ln @ n > .999) & (np.abs(((T.mean(0) - LT[:, 0]) * Ln).sum(1)) < .004))[0]; W = []
        if not len(k): return None
        d = distance(T.mean(0), LT[k], Ln[k]); j = k[int(d.argmin())]; A, b = linear(LT[j], LW[j], Ln[j]); chart = k[np.linalg.norm(((LT[k] @ A.T + b) - LW[k]).reshape(len(k), -1), axis=1) < 1e-3]   # all triangles of that chart
        for p in T:
            best = (a.extend, None)
            for i in chart:
                q = p - ((p - LT[i][0]) @ Ln[i]) * Ln[i]; c = [q] if distance(p, LT[i][None], Ln[i][None])[0] < 1e-6 else [u + np.clip((q - u) @ (v - u) / max((v - u) @ (v - u), 1e-12), 0, 1) * (v - u) for u, v in zip(LT[i], np.roll(LT[i], -1, 0))]
                m = min(c, key=lambda x: np.linalg.norm(x - q)); e = np.linalg.norm(m - q); best = (e, m) if e < best[0] else best
            if best[1] is None: return None
            W.append(A @ best[1] + b)
        return np.array(W)

    for node, (T, n, mat, _, at, area) in new.items():
        if node not in old: count["new node " + node] += len(T); continue
        OT, On, Om, OW, _, _ = old[node]; same, form = {}, defaultdict(list)
        for i in range(len(OT)): same.setdefault((Om[i], *r(OT[i])), i); form[(Om[i], *r(OT[i][1:] - OT[i][0]))].append(i)
        lit = np.nonzero((OW < .9999).any((1, 2)))[0]
        for i in range(len(T)):
            names = (mat[i], alias[mat[i]]) if mat[i] in alias else (mat[i],); j = next((same[k] for k in ((m, *r(T[i])) for m in names) if k in same), None); w = None; how = "same"
            if j is None:
                q = [k for m in names for k in form.get((m, *r(T[i][1:] - T[i][0])), ())]; how = "moved"
                if q: d = np.linalg.norm(OT[q][:, 0] - T[i][0], axis=1); j = q[int(d.argmin())] if d.min() <= a.far else None
            if j is not None: w = OW[j]
            else:
                how = "cut"; near = lit[(On[lit] @ n[i] > .999) & (np.abs(((T[i].mean(0) - OT[lit][:, 0]) * On[lit]).sum(1)) < .05)] if len(lit) else lit
                if len(near):
                    d = distance(T[i].mean(0), OT[near], On[near]); j = near[int(d.argmin())]
                    if d.min() < .05: A, b = linear(OT[j], OW[j], On[j]); w = T[i] @ A.T + b; odd.append((node, mat[i], round(float(area[i]), 3), round(float(d.min()), 3)))
            if w is None and a.extend: w = beside(T[i], n[i], mat[i]); how = "beside"
            if w is None: count["none"] += 1; size["none"] += area[i]; continue
            if (w > .9999).all(): how += ", without map"
            count[how] += 1; size[how] += area[i]
            for c in range(3): uv[at[i][0], at[i][1]][at[i][2 + c]] = w[c]
    keep = {k: v for k, v in uv.items() if (v < .9999).any()}; put(Path(a.out), N.bytes(keep, O.ids)); print("triangles:", ", ".join(f"{k} {v} ({size[k]:.2f} m2)" for k, v in count.most_common()))
    for node, m, s, d in sorted(odd, key=lambda q: -q[2])[:12]: print(f"  cut: {node} {m} {s} m2, {d} m from the old surface")
    if a.atlas:
        J = json.loads((ROOT / f"pipeline/bake/atlas/{a.atlas}.atlas.json").read_text()); F = cv2.imread(str(ROOT / f"pipeline/bake/atlas/{a.atlas}.face.png"), cv2.IMREAD_UNCHANGED); S = J["size"]; f = next(i for i, q in enumerate(J["files"]) if Path(q["glb"]).stem == Path(a.model).stem); mine = np.array([0] + [int(J["charts"][q[0]]["file"] == f) for q in J["faces"]]) if J["charts"][0]["id"] == 0 else None
        off = n = 0
        for (m, k), w in keep.items():
            I = N.get(N.j["meshes"][m]["primitives"][k]["indices"]).reshape(-1, 3).astype(int); I = I[(w[I] < .9999).any((1, 2))]; c = w[I].mean(1) * S; x, y = np.clip(c.astype(int), 0, S - 1).T; g = np.max([F[np.clip(y + dy, 0, S - 1), np.clip(x + dx, 0, S - 1)] for dx in (-1, 0, 1) for dy in (-1, 0, 1)], 0); ok = g > 0 if mine is None else mine[g] > 0; n += len(I); off += int((~ok).sum())
        print(f"atlas {a.atlas}: {n} triangles with light map, {off} of them beside the texels of the model")


if __name__ == "__main__": main()
