#!/usr/bin/env python3
"""Keeps the places that the app already knows in the light map, for models that several storeys share.

    keep.py L04 COPY [--bands FILE]

unwrap.py gives equal pieces of a facade their places in the order of the file. A file whose parts were only sorted anew (other materials, new sign letters) therefore gets the same places,
but handed out differently: another id, and the maps of all other storeys with this model would be lost. This step, after unwrap.py and before the light is computed, hands the places out as in the
app: charts are matched by where they are in the building, then models (TEXCOORD_1, id) and atlas (boxes, faces, seams, both images) of the copy are changed together. If a chart has no counterpart of
the same form, nothing is changed and the storey really has a new layout (exit code 1 when other storeys need this model, else 0).
Surfaces of the app that the copy no longer has (something was closed in front of them) are no obstacle, their place stays empty.
A facade that was trimmed a little after its light had been computed has kept its places triangle by triangle (adopt.py), but unwrap.py cuts its changed surfaces anew. If the copy is the very model of
the app and less than a fifth of it is concerned, the layout is made again around the places of the app, and its charts replace the new ones, with the texels that triangles lie on today.
bld_exterior is the model of two storeys, L00 and L11, each with charts of its own: the part of the other one is taken over from the app.
--bands: raw samples (rt-bake bake) that were computed with the layout before the change are moved along."""
import argparse, json, shutil, sys, tempfile, zlib
from pathlib import Path

import cv2
import numpy as np
from scipy.spatial import cKDTree
import unwrap
from tidy import tidy
from unwrap import ROOT, SHARED, Glb, dump, put, sha

PLANES, ROWS = 51, 32                                                            # of a .bands file


def atlas(d, l): return json.loads((d / "pipeline/bake/atlas" / f"{l}.atlas.json").read_text())
def images(d, l): return [cv2.imread(str(d / "pipeline/bake/atlas" / f"{l}.{k}.png"), cv2.IMREAD_UNCHANGED) for k in ("face", "cover")]


def mine(a, F, stem):
    """texels of a model"""
    f = next(i for i, q in enumerate(a["files"]) if Path(q["glb"]).stem == stem); return np.isin(F, [i + 1 for i, x in enumerate(a["faces"]) if a["charts"][x[0]]["file"] == f])


def charts(a, F, stem):
    """per chart of a model: its number, box and mask, and what tells it from the others: directions, where the corner of its box lies in the building, depth and size"""
    f = next(i for i, q in enumerate(a["files"]) if Path(q["glb"]).stem == stem); faces = np.array(a["faces"]); X, out = [], []
    for c in a["charts"]:
        if c["file"] != f: continue
        x0, y0, x1, y1 = c["box"]; i, j = c["faces"]; q = faces[i:j]; m = (F[y0:y1, x0:x1] > i) & (F[y0:y1, x0:x1] <= j); o, u, v, n = (q[0][k:k + 3] for k in (1, 4, 7, 10)); p = o + u * x0 + v * y0
        U, V = u / np.linalg.norm(u), v / np.linalg.norm(v); deep = q[:, 1:4] @ n; X.append([p @ U, p @ V, *(U * 10), *(V * 10), deep.min(), deep.max(), x1 - x0, y1 - y0]); out.append((c, m))
    return np.array(X), out


def neat(p):
    """the model as the copy has it before unwrap.py"""
    with tempfile.TemporaryDirectory() as d: q = Path(d) / p.name; shutil.copyfile(p, q); tidy(q); return Glb(q), q.read_bytes()


def triangles(g, p): return g.get(p["indices"]).reshape(-1, 3).astype(int)


def pairs(g, live):
    """parts with the same vertices in both models: (mesh, primitive) of the first, the same of the second, and the primitive"""
    name = lambda m, k, p: (m.j["meshes"][k[0]]["name"], m.j["materials"][p["material"]]["name"], m.j["accessors"][p["attributes"]["POSITION"]]["count"]); there = {}
    for m, k, p in live.prims(): there.setdefault(name(live, (m, k), p), []).append(((m, k), live.get(p["attributes"]["POSITION"])))
    for m, k, p in g.prims():
        t = next((t for t, x in there.get(name(g, (m, k), p), []) if np.array_equal(x, g.get(p["attributes"]["POSITION"]))), None)
        if t: yield (m, k), t, p


def apart(g, uv, live):
    """parts that both models have: number of vertices compared and the largest distance of their coordinates. Vertices that no triangle uses do not count"""
    n, far = 0, 0.0
    for k, t, p in pairs(g, live):
        if k in uv and t in live.old: i = np.unique(triangles(g, p)); n += len(i); far = max(far, float(np.abs(uv[k][i] - live.old[t][i]).max()))
    return n, far


def whole(l, p, live):
    """bld_exterior.glb of storey l, with the coordinates that the other storey has in the app. None: it has them already or its surfaces have changed"""
    g = Glb(p); want = {k: v for k, v in live.ids.items() if k != l}; other = lambda m, k: not m.j["meshes"][k[0]]["name"].startswith(l + "/")
    if all(g.ids.get(k) == v for k, v in want.items()): return None
    uv = {k: v for k, v in g.old.items() if not other(g, k)}; got = {t: k for k, t, _ in pairs(g, live) if t in live.old and other(live, t)}
    if miss := [live.j["meshes"][t[0]]["name"] for t in live.old if other(live, t) and t not in got and (live.old[t] < .9999).any()]: print(f"{l}: {p.name}, other surfaces than in the app in {', '.join(sorted(set(miss)))}: {', '.join(want)} needs new light with it", flush=True); return None
    print(f"{l}: {p.name}, coordinates of {', '.join(want)} taken over from the app", flush=True); return g.bytes({**uv, **{k: live.old[t] for t, k in got.items()}}, {**g.ids, **want})


def around(l, copy, places, taken):
    """the layout of a storey once more, with the charts of the facade where the app has them. places: (row, column, height, width) in the layout of the copy -> (row, column) in the app, None: the chart goes (two charts can
    begin in the same cell, their forms fit into each other); taken: cells that stay free"""
    real = unwrap.pack

    def pack(charts, n, sheet=None, rows=unwrap.SIZE // unwrap.CELL):
        s = real(charts, n, sheet, rows)
        if sheet is not None or n != unwrap.TYP_N: return s
        key = lambda c: (*c.cell, *c.mask.shape); charts[:] = [c for c in charts if places[key(c)] is not None]
        for c in charts: c.cell = places[key(c)]
        s = unwrap.Sheet(); s.free &= ~taken; return s
    src = {f: p for f, _ in unwrap.FILES[l] for p in [copy / unwrap.GEO / f"{f}.glb"] if p.exists()}; unwrap.pack = pack
    try: r = unwrap.attempt((l, src, unwrap.NEWEST))
    finally: unwrap.pack = real
    if "error" in r or unwrap.install(r, src, copy, copy / "pipeline/bake/atlas"): print(f"{l}: {r.get('error', 'a model of the copy is changing')}", flush=True); sys.exit(1)
    print(r["note"], flush=True)


def lit(live, box, size):
    """which of the 4 x 4 cells of every texel of a box have a triangle of the model on them, as in the image of the coverage"""
    x0, y0, x1, y1 = box; w, h = (x1 - x0) * 4, (y1 - y0) * 4; out = np.zeros((h, w), bool); Y, X = np.mgrid[:h, :w]; P = np.stack((X, Y), -1) / 4 + .125
    for m, k in live.old:
        T = live.old[m, k][triangles(live, live.j["meshes"][m]["primitives"][k])].astype(float) * size - (x0, y0)
        for t in T[(T.max(1) > 0).all(1) & (T.min(1) < (x1 - x0, y1 - y0)).all(1)]:
            e = np.roll(t, -1, 0) - t; d = np.stack([e[i, 0] * (P[..., 1] - t[i, 1]) - e[i, 1] * (P[..., 0] - t[i, 0]) for i in range(3)]); out |= (d >= -1e-6).all(0) | (d <= 1e-6).all(0)
    return (out.reshape(h // 4, 4, w // 4, 4).transpose(0, 2, 1, 3).reshape(h // 4, w // 4, 16) * (1 << np.arange(16))).sum(2).astype(np.uint16)


def put_back(J, F, C, K, G, D, more, same, f, live):
    """adds the charts `more` of atlas K (images G and D) to an atlas. `same`: number of a chart in K -> its number here; f: number of the model"""
    for c, m in more:
        x0, y0, x1, y1 = c["box"]; i, j = c["faces"]; n, k = len(J["charts"]), len(J["faces"]); same[c["id"]] = n; s = np.s_[y0:y1, x0:x1]
        if F[s][m].any(): return False
        F[s][m] = G[s][m] - i + k; C[s][m] = (D[s] & lit(live, c["box"], J["size"]))[m]; J["charts"].append({**c, "id": n, "file": f, "faces": [k, k + j - i]}); J["faces"] += [[n, *q[1:]] for q in K["faces"][i:j]]
    new = {c["id"] for c, _ in more}
    for k in ("seams", "joints"): J[k] += [[same[s[0]], same[s[1]], *s[2:]] for s in K[k] if new & {s[0], s[1]} and s[0] in same and s[1] in same]
    return True


def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); a.add_argument("level"); a.add_argument("copy", type=Path); a.add_argument("--bands", type=Path); a = a.parse_args()
    l, J, (F, C) = a.level, atlas(a.copy, a.level), images(a.copy, a.level); done = False
    for q in J["files"]:
        stem = Path(q["glb"]).stem; here = ROOT / q["glb"]
        if stem == "bld_exterior" and here.exists() and (b := whole(l, a.copy / q["glb"], neat(here)[0])): put(a.copy / q["glb"], b); q.update(sha1=sha(b), crc32=f"{zlib.crc32(b):08x}", bytes=len(b)); done = True
        if stem not in SHARED or not here.exists(): continue
        live, data = neat(here); want = live.ids.get(l); others = [k for k in SHARED[stem] if k != l]
        if not want or want == q["id"]: continue
        # an atlas of the app that belongs to the coordinates of the model in the app
        old = next((k for k in [l, *others] if (ROOT / "pipeline/bake/atlas" / f"{k}.atlas.json").exists() and any(f["id"] == want and Path(f["glb"]).stem == stem for f in atlas(ROOT, k)["files"])), None)
        if not old: print(f"{l}: no atlas for {stem} {want}", flush=True); sys.exit(1)
        K, (G, D) = atlas(ROOT, old), images(ROOT, old); X, new = charts(J, F, stem); Y, known = charts(K, G, stem)
        far, to = cKDTree(Y).query(X); lost = [c for (c, m), d, t in zip(new, far, to) if d > .01 or not np.array_equal(m, known[t][1])]; area = lambda q: sum(c["area"] for c in q)
        if lost and area(lost) < .2 * area(c for c, _ in new) and Glb(a.copy / q["glb"]).base == live.base:
            print(f"{l}: {stem} was trimmed since its light was computed, {len(lost)} new surfaces ({area(lost):.1f} m2) take the places that they have in the app", flush=True)
            cell = lambda c: (c["box"][1] // J["cell"], c["box"][0] // J["cell"]); form = lambda c: ((c["box"][3] - c["box"][1]) // J["cell"], (c["box"][2] - c["box"][0]) // J["cell"]); gone = {c["id"] for c in lost}; blocks = lambda I: I.reshape(I.shape[0] // J["cell"], J["cell"], I.shape[1] // J["cell"], J["cell"]).any((1, 3))
            around(l, a.copy, {(*cell(c), *form(c)): None if c["id"] in gone else cell(known[t][0]) for (c, _), t in zip(new, to)}, blocks(mine(K, G, stem)).astype(np.uint8)); J, (F, C) = atlas(a.copy, l), images(a.copy, l); q = next(x for x in J["files"] if x["glb"] == q["glb"]); X, new = charts(J, F, stem)
        else: lost = []
        far, to = cKDTree(Y).query(X) if 0 < len(X) <= len(Y) else (np.array([9.0]), np.zeros(1, int))      # fewer than in the app is fine: something was closed and covers a surface, its place stays empty
        if far.max() > .01 or len(set(to.tolist())) != len(new) or not all(np.array_equal(m, known[t][1]) for (_, m), t in zip(new, to)):
            print(f"{l}: {stem} has other surfaces than in the app ({len(X)} and {len(Y)} charts, {int((far > .01).sum())} without a counterpart), {', '.join(others)} need new light with it", flush=True); sys.exit(1)
        # texel (x, y) of a chart goes to (x, y) + move
        move = {c["id"]: np.subtract(known[t][0]["box"][:2], c["box"][:2]) for (c, _), t in zip(new, to)}; F2, C2 = F.copy(), C.copy(); src, dst = [], []
        for c, m in new: y, x = np.nonzero(m); x0, y0 = c["box"][:2]; s = (y + y0, x + x0); F2[s] = C2[s] = 0; src.append(np.stack(s)); dst.append(np.stack((s[0] + move[c["id"]][1], s[1] + move[c["id"]][0])))
        src, dst = np.concatenate(src, 1), np.concatenate(dst, 1)
        if F2[tuple(dst)].any() or len(np.unique(dst[0] * F.shape[1] + dst[1])) != dst.shape[1]: print(f"{l}: the places of {stem} in the app are taken", flush=True); sys.exit(1)
        F2[tuple(dst)], C2[tuple(dst)] = F[tuple(src)], C[tuple(src)]
        # coordinates of the model: every block of 4 x 4 texels belongs to one chart, a vertex to the chart its triangles lie on
        size, cell = J["size"], J["cell"]; block = np.zeros((size // cell, size // cell), int); own = np.zeros(len(J["faces"]) + 1, int); own[1:] = [f[0] + 1 for f in J["faces"]]; np.maximum.at(block, (src[0] // cell, src[1] // cell), own[F[tuple(src)]])
        shift = np.zeros((len(J["charts"]) + 1, 2)); [shift.__setitem__(i + 1, m) for i, m in move.items()]; g = Glb(a.copy / q["glb"]); uv = {}; used = np.argwhere(block); near = cKDTree((used[:, ::-1] + .5) * cell)
        for k, w in g.old.items():
            m = g.j["meshes"][k[0]]; w = w.copy(); uv[k] = w
            I = triangles(g, m["primitives"][k[1]]); I = I[(w[I] < .9999).any(2).all(1)]; T = w[I] * size; mid = T.mean(1, keepdims=True); t = np.concatenate((mid, .7 * T + .3 * mid), 1)
            if not len(I): continue
            b = block[tuple(np.moveaxis(np.clip(t[..., ::-1] // cell, 0, size // cell - 1).astype(int), 2, 0))]; vote = ((b[:, :, None] == b[:, None]) & (b[:, :, None] > 0)).sum(2); best = vote.argmax(1); s = np.arange(len(I)); b = np.where(vote[s, best] > 0, b[s, best], block[tuple(used[near.query(mid[:, 0])[1]].T)])
            c = np.zeros(len(w), int); o = np.argsort(vote[s, best], kind="stable"); [c.__setitem__(I[o, i], b[o]) for i in range(3)]; w += (shift[c] / size).astype(np.float32)
        n, off = apart(g, uv, live) if not lost else (0, 0.0); off *= size           # trimmed: the coordinates of the app are taken, see below
        if off > .05: print(f"{l}: {stem} would lie up to {off:.1f} texels beside its places in the app", flush=True); sys.exit(1)
        print(f"{l}: {stem} lies as in the app, {n} vertices compared, at most {off:.3f} texels apart", flush=True)
        if g.base != live.base: data = g.bytes(uv, {**g.ids, **{k: want for k in SHARED[stem]}})
        put(a.copy / q["glb"], data)
        n = sum(bool(m.any()) for m in move.values()); print(f"{l}: {stem} {q['id']} -> {want}, {n} of {len(new)} charts got their places back", flush=True)
        q.update(id=want, sha1=sha(data), crc32=f"{zlib.crc32(data):08x}", bytes=len(data)); F, C = F2, C2
        for c, _ in new: m = move[c["id"]]; c["box"] = [int(c["box"][0] + m[0]), int(c["box"][1] + m[1]), int(c["box"][2] + m[0]), int(c["box"][3] + m[1])]
        for f in J["faces"]:
            if (m := move.get(f[0])) is not None and m.any(): f[1:4] = [round(f[1 + i] - f[4 + i] * float(m[0]) - f[7 + i] * float(m[1]), 6) for i in range(3)]
        for s in J["seams"] + J["joints"]:
            for k in (0, 1):
                if (m := move.get(s[k])) is not None: s[2 + 4 * k:6 + 4 * k] = [round(s[2 + 4 * k + i] + float(m[i % 2]), 3) for i in range(4)]
        if a.bands:                                                              # bands of ROWS rows, one plane after the other
            r = int(max(src[0].max(), dst[0].max())) // ROWS + 1; b = np.memmap(a.bands, "<u2", "r+", shape=(size // ROWS, PLANES, ROWS, size)); v = b[:r].transpose(1, 0, 2, 3).reshape(PLANES, r * ROWS, size).copy(); w = v.copy()
            w[:, src[0], src[1]] = 0; w[:, dst[0], dst[1]] = v[:, src[0], src[1]]; b[:r] = w.reshape(PLANES, r, ROWS, size).transpose(1, 0, 2, 3); b.flush(); print(f"{l}: raw samples of {r * ROWS} rows moved along", flush=True)
        if lost:
            same = {known[t][0]["id"]: c["id"] for (c, _), t in zip(new, to)}; more = [k for i, k in enumerate(known) if i not in set(to.tolist())]
            if not put_back(J, F, C, K, G, D, more, same, J["files"].index(q), live) or not np.array_equal(mine(J, F, stem), mine(K, G, stem)): print(f"{l}: the places of {stem} in the app are taken", flush=True); sys.exit(1)
        done = True
    if done:
        d = a.copy / "pipeline/bake/atlas"; put(d / f"{l}.atlas.json", dump(J))
        for k, i in (("face", F), ("cover", C)): put(d / f"{l}.{k}.png", cv2.imencode(".png", i, [cv2.IMWRITE_PNG_COMPRESSION, 6])[1].tobytes())


if __name__ == "__main__": main()
