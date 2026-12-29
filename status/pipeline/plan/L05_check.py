#!/usr/bin/env python3
"""L05_check - does the furniture of data/layouts/L05.json really fit?  Uses the real models, not their bounding boxes.

    python3 L05_check.py [office no ...]
    python3 L05_check.py --settle [office no ...]      nearest free place, counted from the drawn one, of every chair that touches something
                                                       -> NUDGE in L05_data.py

Every model (assets/furniture/<id>.glb, finest LOD; the repository holds packed copies: "node tools/pack.mjs --unpack assets/furniture DIR", then FURNITURE=DIR) is cut into horizontal slices of 25 mm; the outline of each slice is stretched like the
renderer does (wd, s), turned and placed.  Reported are
  wall     a slice reaches more than TOL into a wall, partition, column or the facade
  pair     two objects overlap by more than TOL at the same height (chairs may stand under a table, not in its legs)
  faces    a chair does not look at its desk or table
  swing    an object stands in the way of a door leaf"""
import json, math, os, pickle, struct, sys
from collections import Counter
from pathlib import Path

import cv2
import numpy as np
import shapely
from shapely import affinity
from shapely.geometry import LineString, Point, Polygon
from shapely.ops import unary_union
from shapely.strtree import STRtree

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import plantools as pt  # noqa: E402

ROOT, DZ, PX, TOL = pt.ROOT, .025, 250, .006
MODELS = Path(os.environ.get("FURNITURE") or ROOT / "assets/furniture")
CAT = json.loads((ROOT / "data/furniture.json").read_text())
_T = {5120: np.int8, 5121: np.uint8, 5122: np.int16, 5123: np.uint16, 5125: np.uint32, 5126: np.float32}
_N = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4}


def triangles(id):
    """(n,3,3) triangles of LOD0 in the plan frame of the object: x right, y front, z up"""
    b = (MODELS / f"{id}.glb").read_bytes()
    n = struct.unpack("<I", b[12:16])[0]
    j, bin_ = json.loads(b[20:20 + n]), b[28 + n:]

    def acc(i):
        a = j["accessors"][i]
        v = j["bufferViews"][a["bufferView"]]
        t, k, o = _T[a["componentType"]], _N[a["type"]], v.get("byteOffset", 0) + a.get("byteOffset", 0)
        s = v.get("byteStride") or k * np.dtype(t).itemsize
        r = np.lib.stride_tricks.as_strided(np.frombuffer(bin_, np.uint8, offset=o, count=(a["count"] - 1) * s + k * np.dtype(t).itemsize), (a["count"], k * np.dtype(t).itemsize), (s, 1))
        return np.frombuffer(r.tobytes(), t).reshape(a["count"], k)

    def local(q):
        if "matrix" in q:
            return np.array(q["matrix"], float).reshape(4, 4).T
        M = np.eye(4)
        x, y, z, w = q.get("rotation", (0, 0, 0, 1))
        M[:3, :3] = np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)], [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)], [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]]) * np.array(q.get("scale", (1, 1, 1)))
        M[:3, 3] = q.get("translation", (0, 0, 0))
        return M
    out = []

    def walk(i, M):
        q = j["nodes"][i]
        M = M @ local(q)
        if "mesh" in q:
            for p in j["meshes"][q["mesh"]]["primitives"]:
                v = acc(p["attributes"]["POSITION"]).astype(float) @ M[:3, :3].T + M[:3, 3]
                f = acc(p["indices"]).ravel().astype(int) if "indices" in p else np.arange(len(v))
                out.append(v[f].reshape(-1, 3, 3))
        for c in q.get("children", []):
            walk(c, M)
    root = [i for i, q in enumerate(j["nodes"]) if q.get("name") == "LOD0"] or j["scenes"][0]["nodes"]
    for i in root:
        walk(i, np.eye(4))
    t = np.concatenate(out)
    return np.stack([t[..., 0], -t[..., 2], t[..., 1]], -1)


_slices = {}
BACK = ("cabinet", "shelf_wall", "credenza", "kitchen_counter")   # models without a back


def outline(m, lo, back):
    """polygons of one slice: the faces cut by it and what they enclose"""
    y, x = np.nonzero(m)
    if back:
        m[max(0, y.min() - 1):y.min() + 3, x.min():x.max() + 1] = 255
    m = cv2.resize(m, None, fx=2, fy=2, interpolation=cv2.INTER_NEAREST)       # a face seen edge-on is one pixel wide
    c, hy = cv2.findContours(m, cv2.RETR_TREE, cv2.CHAIN_APPROX_NONE)
    lev = np.zeros(len(c), int)
    for i in range(len(c)):
        j = hy[0][i][3]
        while j >= 0:
            lev[i], j = lev[i] + 1, hy[0][j][3]
    for i in np.argsort(lev):                                      # odd level = area behind a closed line: 1 inside, 3 hollow, 5 inside ...
        if lev[i] % 4 == 1:
            cv2.drawContours(m, c, i, 255, -1)
            for j in range(len(c)):                                # hollow parts of a frame stay open
                if lev[j] == lev[i] + 2 and hy[0][hy[0][j][3]][3] == i:
                    cv2.drawContours(m, c, j, 0, -1)
                    cv2.drawContours(m, c, j, 255, 1)
    g = []
    c, hy = cv2.findContours(m, cv2.RETR_CCOMP, cv2.CHAIN_APPROX_SIMPLE)
    q = lambda r: (r[:, 0] + .5) / 2 / PX + lo - .5 / PX
    for i, r in enumerate(c):
        if hy[0][i][3] < 0 and len(r) > 2:
            hole, h = [], hy[0][i][2]
            while h >= 0:
                if len(c[h]) > 2:
                    hole.append(q(c[h]))
                h = hy[0][h][0]
            g.append(Polygon(q(r), hole).buffer(0))
    return shapely.set_precision(unary_union(g).simplify(.002), .0005)


def slices(id):
    """{slice number: outline of the model between k*DZ and (k+1)*DZ}, kept in the scratch folder until the model changes"""
    if id in _slices:
        return _slices[id]
    f = pt.CACHE / f"slices2_{id}_{(MODELS / f'{id}.glb').stat().st_mtime_ns}.pkl"
    if f.exists():
        _slices[id] = pickle.loads(f.read_bytes())
        return _slices[id]
    t = triangles(id)
    lo, hi = t[..., :2].reshape(-1, 2).min(0) - .02, t[..., :2].reshape(-1, 2).max(0) + .02
    W, H = (np.ceil((hi - lo) * PX)).astype(int) + 1
    z0, z1 = t[..., 2].min(1), t[..., 2].max(1)
    out = {}
    for k in range(int(math.floor(z0.min() / DZ + 1e-6)), int(math.ceil(z1.max() / DZ - 1e-6))):
        a, b = k * DZ + 1e-4, (k + 1) * DZ - 1e-4
        q = t[(z1 > a) & (z0 < b)]
        if not len(q):
            continue
        p = [q]                                                    # corners inside the slice + cuts of the edges with its two planes
        ok = [(q[..., 2] >= a) & (q[..., 2] <= b)]
        n = np.roll(q, -1, 1)
        for z in (a, b):
            d = n[..., 2] - q[..., 2]
            s = np.where(np.abs(d) > 1e-9, (z - q[..., 2]) / np.where(np.abs(d) > 1e-9, d, 1), -1)
            p.append(q + (n - q) * s[..., None])
            ok.append((s >= 0) & (s <= 1))
        p, ok = np.concatenate(p, 1)[..., :2], np.concatenate(ok, 1)
        p = np.where(ok[..., None], p, p[np.arange(len(p)), ok.argmax(1)][:, None])
        c = p.mean(1, keepdims=True)
        o = np.argsort(np.arctan2(p[..., 1] - c[..., 1], p[..., 0] - c[..., 0]), 1)
        p = np.take_along_axis(p, o[..., None], 1)
        m = np.zeros((H, W), np.uint8)
        for r in np.round((p - lo) * PX * 16).astype(np.int32)[ok.any(1)]:
            cv2.fillConvexPoly(m, r, 255, shift=4)
        out[k] = outline(m, lo, id.startswith(BACK))
    _slices[id] = out
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_bytes(pickle.dumps(out))
    return out


_shapes = {}


def shape(id, wd=None, s=1.):
    """({slice: outline}, their union) in the frame of the object, stretched like src/render/glsl/uber_vertex.glsl.js and scaled by s"""
    if s != 1:
        key = (id, *(wd or ()), "s", s)
        if key not in _shapes:
            out = {}
            for k, g in shape(id, wd and [q / s for q in wd])[0].items():
                for z in range(math.floor(k * s + 1e-6), math.ceil((k + 1) * s - 1e-6)):
                    out.setdefault(z, []).append(affinity.scale(g, s, s, origin=(0, 0)))
            out = {k: shapely.union_all(g) for k, g in out.items()}
            _shapes[key] = out, shapely.union_all([shapely.set_precision(g, .0005) for g in out.values()], grid_size=.0005)
        return _shapes[key]
    c = CAT[id]
    (x0, y0, _), (x1, y1, _) = c.get("bbox") or ((-c["size"][0] / 2, -c["size"][1] / 2, 0), (c["size"][0] / 2, c["size"][1] / 2, 0))
    hx, hy = max(-x0, x1), max(-y0, y1)
    b = c.get("border") or min(.14, .3 * min(hx, hy))
    dx = dy = 0
    if wd and c.get("stretch"):
        dx = round((wd[0] - 2 * hx) / 2, 4)
        dy = round((wd[1] - 2 * hy) / 2, 4) if c["stretch"] == "wd" else 0
    if (id, dx, dy) in _shapes:
        return _shapes[id, dx, dy]

    def f(v, h, d):
        a, i = np.abs(v), max(h - b, .3 * h)
        return np.sign(v) * np.where(a > i, a + d, a * (i + d) / i)
    out = {}
    for k, g in slices(id).items():
        if dx or dy:
            g = shapely.transform(g.segmentize(.05), lambda c: np.stack([f(c[:, 0], hx, dx), f(c[:, 1], hy, dy)], 1)).buffer(0)
        out[k] = g
    u = shapely.union_all([shapely.set_precision(g, .0005) for g in out.values()], grid_size=.0005)
    _shapes[id, dx, dy] = out, u
    return out, u


def move(g, it):
    return affinity.translate(affinity.rotate(g, it.get("rot", 0), origin=(0, 0)), *it["p"])


def placed(it):
    """{slice: outline in the building frame}"""
    z = int(round(it.get("z", 0) / DZ))
    return {k + z: move(g, it) for k, g in shape(it["id"], it.get("wd"), it.get("s", 1.))[0].items()}


def depth(g):
    """how deep an overlap is: width of the widest place"""
    if g.is_empty or g.area < 1e-5:
        return 0.
    lo, hi = 0., .3
    for _ in range(9):
        m = (lo + hi) / 2
        lo, hi = (lo, m) if g.buffer(-m).is_empty else (m, hi)
    return 2 * lo


def swing(d):
    out = []
    for h, cl, op in pt.door_swing(d):
        a0, a1 = (math.degrees(math.atan2(q[1] - h[1], q[0] - h[0])) for q in (cl, op))
        k, r = (a1 - a0 + 180) % 360 - 180, math.dist(h, op)
        out.append(Polygon([h] + [(h[0] + r * math.cos(math.radians(a0 + k * s)), h[1] + r * math.sin(math.radians(a0 + k * s))) for s in np.linspace(0, 1, 13)]))
    return out


TABLES = ("desk_bench", "desk_exec", "desk_return", "reception_desk", "reception_desk_s", "table_meeting", "table_meeting_s", "table_round_150")


def check(level="L05", only=()):
    P = json.loads((ROOT / f"data/plan/{level}.json").read_text())
    Y = json.loads((ROOT / f"data/layouts/{level}.json").read_text())
    shell = [pt.wall_poly(w) for w in P["walls"] if pt.full_height(w)] + [pt.solid_poly(s) for s in P["solids"]] + [Polygon(P["outline"]).buffer(.4).difference(Polygon(P["inner"]))]
    out, n = [], Counter()
    for off, L in Y.items():
        if "plan" not in L or only and off.split("-")[1].lstrip("0") not in only:
            continue
        q = L["plan"]
        solid = unary_union(shell + [pt.wall_poly(w) for w in q["walls"]])
        I = [i for i in q["items"] if (MODELS / f"{i['id']}.glb").exists()]
        S = [placed(i) for i in I]
        U = [move(shape(i["id"], i.get("wd"), i.get("s", 1.))[1], i) for i in I]
        tag = lambda k: f"{I[k]['id']} ({I[k]['p'][0]:.2f}, {I[k]['p'][1]:.2f})"
        for k, s in enumerate(S):
            n["objects"] += 1
            if U[k].intersects(solid):
                d = max(depth(g.intersection(solid)) for g in s.values())
                if d > TOL:
                    out.append((off, "wall", tag(k), round(d, 3)))
        T = STRtree(U)
        for a in range(len(I)):
            for b in T.query(U[a]):
                if b <= a or {I[a]["id"], I[b]["id"]} & {"pc_monitor"}:
                    continue
                n["pairs"] += 1
                d, z = max(((depth(S[a][k].intersection(S[b][k])), k) for k in S[a].keys() & S[b].keys()), default=(0, 0))
                if d > TOL:
                    out.append((off, "pair", f"{tag(a)} / {tag(int(b))} at z {z * DZ:.2f}", round(d, 3)))
        tables = [k for k, i in enumerate(I) if i["id"] in TABLES]
        for k, i in enumerate(I):
            if i["id"] in ("chair_task", "chair_meeting", "chair_visitor"):
                n["chairs"] += 1
                a = math.radians(i["rot"] + 90)
                ray = LineString([i["p"], (i["p"][0] + .75 * math.cos(a), i["p"][1] + .75 * math.sin(a))])
                hit = [t for t in tables if ray.intersects(U[t])]
                if not hit:
                    out.append((off, "faces", tag(k) + f" rot {i['rot']}: no table in front", 0))
                elif i["id"] == "chair_task" and min(abs((i["rot"] - I[t]["rot"] + 180) % 360 - 180) for t in hit) > 25:
                    out.append((off, "faces", tag(k) + f" rot {i['rot']}: not at the user's side of its desk", 0))
        for d in q["doors"] + [d for d in P["doors"] if d.get("office") == off]:
            for g in swing(d):
                n["leaves"] += 1
                for k in T.query(g):
                    e = depth(U[k].intersection(g))
                    if e > .02:
                        out.append((off, "swing", f"{d['id']}: {tag(int(k))}", round(e, 3)))
    return out, n


def settle(level="L05", only=(), free=.005, far=.05):
    """{office: {(x, y) drawn: (dx, dy)}}: smallest step that frees a chair from the furniture, walls and other chairs around it"""
    import L05_data as D
    P = json.loads((ROOT / f"data/plan/{level}.json").read_text())
    Y = json.loads((ROOT / f"data/layouts/{level}.json").read_text())
    shell = [pt.wall_poly(w) for w in P["walls"] if pt.full_height(w)] + [pt.solid_poly(s) for s in P["solids"]] + [Polygon(P["outline"]).buffer(.4).difference(Polygon(P["inner"]))]
    out = {}
    for off, L in Y.items():
        no = off.split("-")[1].lstrip("0") if "plan" in L else None
        if no is None or only and no not in only:
            continue
        I = [i for i in L["plan"]["items"] if i["id"] != "pc_monitor" and (MODELS / f"{i['id']}.glb").exists()]
        solid = unary_union(shell + [pt.wall_poly(w) for w in L["plan"]["walls"]])
        drawn = lambda p: next(([*map(float, a)] for a, b in D.NUDGE.get(no, {}).items() if math.dist((a[0] + b[0], a[1] + b[1]), p) < .002), [float(q) for q in p])
        step = [(0., 0.)] + [(r * math.cos(a), r * math.sin(a)) for r in np.arange(.0025, far + 1e-6, .0025) for a in np.linspace(0, 2 * math.pi, 24, endpoint=False)]
        for turn in range(3):
            again = False
            for i in I:
                if not i["id"].startswith("chair"):
                    continue
                was = i.setdefault("was", drawn(i["p"]))            # steps are counted from the drawn place
                old, i["p"] = i["p"], was
                near = [j for j in I if j is not i and math.dist(i["p"], j["p"]) < .35 + max((j.get("wd") or [.6])[0], .6) / 2 + (.45 if "round" in j["id"] else 0)]
                N, me = [placed(j) for j in near], placed(i)
                N.append({k: solid.intersection(Point(i["p"]).buffer(.6)) for k in me})
                hot = sorted(((n, k) for n in range(len(N)) for k in N[n].keys() & me.keys()), key=lambda q: -me[q[1]].intersection(N[q[0]][q[1]]).area)
                best = (9, 0, 0, 9)
                for dx, dy in step:
                    worst, r = 0, .2 * math.hypot(dx, dy)          # no free place in reach: a step has to be worth it
                    for h, (n, k) in enumerate(hot):
                        g = affinity.translate(me[k], dx, dy)
                        if g.intersects(N[n][k]):
                            worst = max(worst, depth(g.intersection(N[n][k])))
                            if worst > free and worst + r >= best[0]:
                                hot.insert(0, hot.pop(h))
                                break
                    else:
                        best = worst + r, dx, dy, worst
                        if worst <= free:
                            break
                _, dx, dy, e = best
                i["p"] = [round(was[0] + dx, 3), round(was[1] + dy, 3)]
                again |= i["p"] != old
                out.setdefault(no, {})[tuple(was)] = (round(dx, 3) + 0., round(dy, 3) + 0.)
                if e > free + .0015:
                    print("  no free place:", off, i["id"], i["p"], round(e, 3), flush=True)
            if not again:
                break
        out[no] = {a: b for a, b in out.get(no, {}).items() if b != (0, 0)}
        if out[no]:
            print(f'    "{no}": {{' + ", ".join(f"({a[0]:.3f}, {a[1]:.3f}): ({b[0]:.3f}, {b[1]:.3f})" for a, b in out[no].items()) + "},", flush=True)
    return out


if __name__ == "__main__":
    if "--settle" in sys.argv:
        settle(only=[a for a in sys.argv[1:] if a.isdigit()])
        sys.exit()
    N, R = Counter(), []
    for no in sys.argv[1:] or [str(k) for k in range(1, len(D.OFFICES) + 1)]:
        r, n = check(only=[no])
        for q in r:
            print(*q, flush=True)
        N, R = N + n, R + r
    print(dict(N), "findings:", dict(Counter(q[1] for q in R)))
