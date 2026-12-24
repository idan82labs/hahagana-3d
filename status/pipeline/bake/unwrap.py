#!/usr/bin/env python3
"""Lightmap coordinates (TEXCOORD_1) for the building and the atlas files for the light baker.

    python3 status/pipeline/bake/unwrap.py [L00 L01 ... L06 L11] [--force] [--src DIR] [--out DIR] [--jobs 2]

One atlas per LEVEL ID, because the app binds one set of maps per level (L07-L10 use L06). A level's surfaces come from several models, see FILES. The model files are
written in place: positions, indices, names and all other data stay byte for byte, the coordinates are appended at the end (asset.extras.lightmap says how much), the
file keeps its date. A level whose models did not change is skipped. --src: folder with newer models (looked up before status/), --out: write there instead of status/.

Written per level to pipeline/bake/atlas/ (not shipped)
  Lxx.atlas.json   size, metres per texel of each class, files (sha1, crc32, bytes, all taken after the coordinates were written), charts, faces, seams
  Lxx.face.png     16 bit, size x size, first row = v 0: 0 = unused, else index of the face + 1, for every texel that filtering can reach
  Lxx.cover.png    16 bit: which of the 4 x 4 sub-cells of a texel (bit x + 4 y) lie on visible surface; 0 = take the value from neighbours of the same chart
Column i, row j <-> uv1 = ((i + .5) / size, (j + .5) / size). Position of the atlas point (s, t) in texels: o + u s + v t of its face, in the coordinates of its model file.
Vertices without lightmap have uv1 = (1, 1) or no TEXCOORD_1 at all.

Who gets texels
  - opaque surfaces that do not glow and that somebody can see: the air in front of them must belong to a room, a stair, a balcony or the open sky (found with vertical lines through
    the model: a surface seen from behind means closed construction, e.g. above the ceiling) and must be deeper than 0.12 m (0.30 m in shafts)
  - at least 0.06 m wide and 0.02 m2 large after joints up to 32 mm have been closed. One chart = everything in one plane that touches, whatever its material, office or node.
    Things up to 32 mm in front of or behind a surface (skirting, panels, battens, frames, ceiling fields) belong to its chart as faces of their own.
  - narrow edges next to a chart (bevels, board edges, top of the skirting, up to 62 mm deep) use the texels of that chart
  - upright round surfaces (columns) are rolled out
Who does not: glass, lamps, letters, leaves, tubes and handrails, handles, door fittings, everything smaller, grooves behind battens and faces to which the modeller gave their own
occlusion (COLOR_0.a < 0.8). They take the irradiance volume or the analytic light.
Charts are never mirrored or stretched by more than 2.5 % and lie straight along the building axes or the facade they belong to; they are not folded around corners, so that light does not
bleed over an edge. Borders lie on texel centres of the large map. Every block of 4 x 4 texels belongs to one chart at most: filtering stays inside the chart at 2048, 1024 and 512,
and block compression never mixes charts.
"""
import argparse, hashlib, json, math, os, struct, sys, time, zlib
from collections import defaultdict
from pathlib import Path

import cv2
import numpy as np
import shapely
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components
from shapely.geometry import MultiPolygon, Polygon, box
from shapely.strtree import STRtree

ROOT = Path(__file__).resolve().parents[2]
VERSION = 1                                   # raise it when the result changes
SIZE, CELL = 2048, 4
CEIL, CUT = 2.95, 3.12                        # finished ceiling; section of the cutaway, where the walls of the floor shells end
NEAR = .032                                   # relief that shares a chart with the surface behind it
EDGE = .062                                   # depth of edges that use the texels of their neighbour
MIN_W, MIN_A = .06, .02
SNAP = .025                                   # largest change of scale that brings the far border to a texel centre
GEO = "assets/geo/"
TYP = "facade_typ"
FILES = {"L00": [("bld_L00", "*"), ("bld_exterior", "L00")], "L01": [("bld_L01", "*"), ("bld_facade_L01", "*")], "L11": [("bld_L11", "*"), ("bld_exterior", "L11")],
         **{l: [(f"bld_{l}", "*"), (f"fitout_{l}", "plan")] for l in ("L02", "L03", "L04", "L05", "L06")}}
OPTIONAL = ("fitout_",)
NO_PART = ("glass", "lights", "led", "signs", "proxy")
HALF = ("mamad", "shaft", "utility", None)    # rooms with half the density; ceilings always, stairs above eye level
MAIN_N = range(110, 38, -2)                   # texels per 2.95 m, the finest that fits is used


def load_json(p): return json.loads(Path(p).read_text())


# ---------------------------------------------------------------------------------------------------------------- GLB
CT = {5120: "i1", 5121: "u1", 5122: "<i2", 5123: "<u2", 5125: "<u4", 5126: "<f4"}
NC = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4}


class Glb:
    """a model without its lightmap coordinates; those it had are in `old`"""

    def __init__(s, path):
        b = Path(path).read_bytes(); n = struct.unpack_from("<I", b, 12)[0]
        s.path, s.j, s.bin, s.old = Path(path), json.loads(b[20:20 + n]), b[28 + n:28 + n + struct.unpack_from("<I", b, 20 + n)[0]], {}
        for m, k, p in s.prims():
            if "TEXCOORD_1" in p["attributes"]: s.old[m, k] = s.get(p["attributes"]["TEXCOORD_1"]).astype(np.float32); del p["attributes"]["TEXCOORD_1"]
        x = s.j["asset"].get("extras", {}).pop("lightmap", None); s.done = x or {}
        if x:
            if not s.j["asset"]["extras"]: del s.j["asset"]["extras"]
            del s.j["accessors"][x["accessors"]:], s.j["bufferViews"][x["views"]:]; s.bin = s.bin[:x["bytes"]]; s.j["buffers"][0]["byteLength"] = x["bytes"]
        s.base = hashlib.sha1(json.dumps(s.j, separators=(",", ":")).encode() + s.bin).hexdigest()

    def prims(s):
        for m, q in enumerate(s.j["meshes"]):
            for k, p in enumerate(q["primitives"]): yield m, k, p

    def get(s, i):
        a = s.j["accessors"][i]; v = s.j["bufferViews"][a["bufferView"]]; c, t = NC[a["type"]], np.dtype(CT[a["componentType"]]); o = v.get("byteOffset", 0) + a.get("byteOffset", 0); st = v.get("byteStride", 0)
        if st and st != c * t.itemsize: r = np.ndarray((a["count"], c), t, s.bin, o, (st, t.itemsize))
        else: r = np.frombuffer(s.bin, t, a["count"] * c, o).reshape(-1, c)
        return r / {1: 255, 2: 65535}[t.itemsize] if a.get("normalized") else r

    def bytes(s, uv, note):
        """file with the coordinates uv = {(mesh, primitive): [n, 2]}"""
        j = json.loads(json.dumps(s.j)); buf = bytearray(s.bin); j["asset"].setdefault("extras", {})["lightmap"] = {**note, "accessors": len(j["accessors"]), "views": len(j["bufferViews"]), "bytes": len(buf)}
        for (m, k), a in sorted(uv.items()):
            buf += b"\0" * (-len(buf) % 4); raw = np.asarray(a, "<f4").tobytes(); j["bufferViews"].append({"buffer": 0, "byteOffset": len(buf), "byteLength": len(raw), "target": 34962}); buf += raw
            j["accessors"].append({"bufferView": len(j["bufferViews"]) - 1, "componentType": 5126, "count": len(a), "type": "VEC2"}); j["meshes"][m]["primitives"][k]["attributes"]["TEXCOORD_1"] = len(j["accessors"]) - 1
        buf += b"\0" * (-len(buf) % 4); j["buffers"][0]["byteLength"] = len(buf); t = json.dumps(j, separators=(",", ":")).encode(); t += b" " * (-len(t) % 4)
        return struct.pack("<III", 0x46546C67, 2, 28 + len(t) + len(buf)) + struct.pack("<II", len(t), 0x4E4F534A) + t + struct.pack("<II", len(buf), 0x004E4942) + bytes(buf)


def put(path, data, date=None):
    path.parent.mkdir(parents=True, exist_ok=True); tmp = path.with_name(f"{path.name}.{os.getpid()}.tmp"); tmp.write_bytes(data)
    if date: os.utime(tmp, ns=(date, date))
    tmp.replace(path)


# ---------------------------------------------------------------------------------------------------------------- pieces of surface
class Pieces:
    """triangles that hang together by their vertices, for all primitives of a level: planar ones become polygons"""

    def __init__(s, mats):
        s.mats, s.prim, s.rows, s.tri, s.P = mats, [], [], [], []

    def add(s, file, glb, node, mesh, k, p, dy):
        name = glb.j["materials"][p["material"]]["name"]; d = s.mats.get(name, {}); fl = d.get("flags") or []; part = node.split("/")[-1] if file.startswith("fitout") else node.split("/")[1] if "/" in node else node
        V = glb.get(p["attributes"]["POSITION"]).astype(float) - (0, dy, 0); I = glb.get(p["indices"]).reshape(-1, 3).astype(np.int64)
        glass = name.startswith("glass_") or "glass" in fl; leaf = "foliage" in fl; ok = not (glass or leaf or d.get("emit") or part in NO_PART)
        ao = glb.get(p["attributes"]["COLOR_0"])[:, 3] if "COLOR_0" in p["attributes"] and s_vec4(glb, p) else None
        a, b, c = V[I[:, 0]], V[I[:, 1]], V[I[:, 2]]; N = np.cross(b - a, c - a); A = np.linalg.norm(N, axis=1) / 2; keep = A > 1e-8
        if not keep.any(): return
        I, N, A = I[keep], N[keep], A[keep]; n = len(V); lab = connected_components(coo_matrix((np.ones(2 * len(I), np.int8), (np.r_[I[:, 0], I[:, 1]], np.r_[I[:, 1], I[:, 2]])), (n, n)), directed=False)[1][I[:, 0]]
        u, lab = np.unique(lab, return_inverse=True); o = np.argsort(lab, kind="stable"); I, N, A, lab = I[o], N[o], A[o], lab[o]; st = np.searchsorted(lab, np.arange(len(u) + 1)); m = np.add.reduceat(N, st[:-1]); area = np.add.reduceat(A, st[:-1])
        ln = np.linalg.norm(m, axis=1); m = m / np.maximum(ln, 1e-12)[:, None]; e = np.max([np.linalg.norm(V[I[:, i]] - V[I[:, (i + 1) % 3]], axis=1) for i in range(3)], 0); thin = 2 * A / e < 1.5e-3   # height of a sliver: its normal says nothing
        flat = np.minimum.reduceat(np.where(thin, 1, (N / (2 * A[:, None]) * m[lab]).sum(1)), st[:-1]) > math.cos(math.radians(.8)); h = np.stack([(V[I[:, i]] * m[lab]).sum(1) for i in range(3)]); lo, hi = np.minimum.reduceat(h.min(0), st[:-1]), np.maximum.reduceat(h.max(0), st[:-1])
        flat &= hi - lo < 1.5e-3; dark = np.zeros(len(u), bool) if ao is None else np.minimum.reduceat(np.min([ao[I[:, i]] for i in range(3)], 0), st[:-1]) < .8
        k0 = len(s.prim); s.prim.append(dict(file=file, node=node, part=part, mat=name, mesh=mesh, k=k, V=V, metal=d.get("metal") or 0))
        for i in range(len(u)): s.rows.append((k0, len(s.tri), st[i], st[i + 1], area[i], *m[i], (lo[i] + hi[i]) / 2, flat[i], ok and not dark[i]))
        s.tri.append(I)

    def finish(s):
        R = np.array([r[4:9] for r in s.rows]).reshape(-1, 5); s.area, s.n, s.d = R[:, 0], R[:, 1:4], R[:, 4]; s.flat, s.ok = (np.array([r[k] for r in s.rows], bool) for k in (9, 10)); s.pi = np.array([r[0] for r in s.rows]); s.N = len(s.rows)
        s.part = np.array([s.prim[k]["part"] for k in s.pi]); s.node = np.array([s.prim[k]["node"] for k in s.pi]); s.file = np.array([s.prim[k]["file"] for k in s.pi]); s.mat = np.array([s.prim[k]["mat"] for k in s.pi])

    def tris(s, i): k, t, a, b = s.rows[i][:4]; return s.prim[k]["V"], s.tri[t][a:b]

    def polygons(s, idx, frame):
        """outlines of planar pieces in the plane coordinates frame(points) -> [n, 2]"""
        out = np.empty(len(idx), object); quads, qi = [], []
        for q, i in enumerate(idx):
            V, I = s.tris(i)
            if len(I) == 2 and I[0, 0] == I[1, 0] and I[0, 2] == I[1, 1]: quads.append(V[[I[0, 0], I[0, 1], I[0, 2], I[1, 2]]]); qi.append(q); continue
            T = shapely.polygons(frame(V[I.ravel()]).reshape(-1, 3, 2))
            try: g = shapely.coverage_union_all(T) if len(T) > 1 else T[0]; g = g if g.is_valid else shapely.union_all(shapely.make_valid(T))
            except shapely.errors.GEOSException: g = shapely.union_all(shapely.make_valid(T))
            out[q] = g
        if quads: g = shapely.polygons(frame(np.concatenate(quads)).reshape(-1, 4, 2)); bad = ~shapely.is_valid(g); g[bad] = shapely.buffer(g[bad], 0); out[qi] = g
        return out


def s_vec4(glb, p): return glb.j["accessors"][p["attributes"]["COLOR_0"]]["type"] == "VEC4"


def frame_of(n):
    """axes u, v of a plane with normal n, u x v = n: walls u level and v up, floors u = x, v = plan y; seen from the front nothing is mirrored"""
    n = np.asarray(n, float)
    if abs(n[1]) > .9999: return np.array([1.0, 0, 0]), np.array([0, 0, -1.0 if n[1] > 0 else 1.0])
    v = np.array([0, 1.0, 0]) - n * n[1]; v /= np.linalg.norm(v); return np.cross(v, n), v


def polys(g):
    if g is None or g.is_empty: return []
    if g.geom_type == "Polygon": return [g]
    return [q for q in getattr(g, "geoms", []) if q.geom_type == "Polygon" and q.area > 1e-9]


def mitre(g, d): return g.buffer(d, join_style="mitre", mitre_limit=3)
def closed(g, d): return mitre(mitre(g, d), -d)


class Union:
    def __init__(s, n): s.p = list(range(n))

    def find(s, a):
        while s.p[a] != a: s.p[a] = s.p[s.p[a]]; a = s.p[a]
        return a

    def join(s, a, b):
        a, b = s.find(a), s.find(b)
        if a != b: s.p[max(a, b)] = min(a, b)


# ---------------------------------------------------------------------------------------------------------------- where is air?
class Air:
    """vertical lines through the model: which stretches of a line are room, which are construction"""

    def __init__(s, S, level):
        i = np.where(S.flat & (np.abs(S.n[:, 1]) > .35) & (S.area > .003))[0]; s.poly = S.polygons(i, lambda V: V[:, [0, 2]] * (1, -1)); s.n, s.d = S.n[i], S.d[i]; s.tree = STRtree(s.poly)
        s.cut = math.inf if level == "L11" else 3.2 if level == "L00" else 2.9      # nobody looks into air that begins above this height, except where it reaches further down

    def lines(s, XY):
        """(point, z, +1 up | -1 down) of all surfaces above and below the points [n, 2], sorted"""
        q, k = s.tree.query(shapely.points(XY), predicate="intersects"); n = s.n[k]; z = (s.d[k] - n[:, 0] * XY[q, 0] + n[:, 2] * XY[q, 1]) / n[:, 1]; g = np.sign(n[:, 1]); o = np.lexsort((z + g * 2e-4, q)); return q[o], z[o], g[o]

    def open(s, XY):
        """(point, from, to) of the stretches with air that somebody can look into"""
        XY = np.asarray(XY, float); q, z, g = s.lines(XY); m = len(q); f = np.r_[True, q[1:] != q[:-1]] if m else np.zeros(0, bool); l = np.r_[f[1:], True] if m else f
        Q, A, B = [], [], []; a = f & (g < 0); Q.append(q[a]); A.append(np.full(a.sum(), -math.inf)); B.append(z[a]); a = l & (g > 0); Q.append(q[a]); A.append(z[a]); B.append(np.full(a.sum(), math.inf))
        a = np.where(~l & (g > 0))[0]; a = a[g[a + 1] < 0]; Q.append(q[a]); A.append(z[a]); B.append(z[a + 1]); none = np.setdiff1d(np.arange(len(XY)), q); Q.append(none); A.append(np.full(len(none), -math.inf)); B.append(np.full(len(none), math.inf))
        Q, A, B = map(np.concatenate, (Q, A, B)); k = (A < s.cut) & (B - A > .05); return Q[k], A[k], B[k]


# ---------------------------------------------------------------------------------------------------------------- plan
class Plan:
    """room in front of a surface; inside or outside the building"""

    def __init__(s, level):
        sys.path[:0] = [str(ROOT / "pipeline/plan"), str(ROOT / "pipeline/lib")]; import plantools as pt
        P = pt.load_level(level); s.rooms = [r for r in P.get("rooms", []) if len(r.get("poly") or []) > 2]; s.tree = STRtree([Polygon(r["poly"]).buffer(0) for r in s.rooms]) if s.rooms else None
        if not P.get("outline"): P = {**pt.load_level("L06"), "doors": []}
        s.outline = Polygon(P["outline"]); s.inner = Polygon(P["inner"]); s.doors = [np.array(d["c"], float) for d in P.get("doors", []) if d.get("c")]

    def at(s, XY):
        out = np.full(len(XY), -1)
        if s.tree is not None: q, k = s.tree.query(shapely.points(XY), predicate="intersects"); out[q[::-1]] = k[::-1]
        return out


# ---------------------------------------------------------------------------------------------------------------- charts
class Chart:
    """surface = [(offset along n, polygon)] in the axes u, v; region = everything that needs texels"""
    round = None

    def __init__(s, **k): s.__dict__.update(k)


def widths(g):
    """narrow side of the smallest rectangle around each polygon"""
    r = shapely.minimum_rotated_rectangle(g); out = np.zeros(len(g)); ok = shapely.get_type_id(r) == 3
    if ok.any(): c = shapely.get_coordinates(r[ok]).reshape(-1, 5, 2); out[ok] = np.minimum(np.linalg.norm(c[:, 1] - c[:, 0], axis=1), np.linalg.norm(c[:, 2] - c[:, 1], axis=1))
    return out


def directions(S):
    """number of the direction of every planar piece; the largest piece of a direction gives its exact normal"""
    i = np.where(S.flat & S.ok)[0]; o = i[np.argsort(-S.area[i], kind="stable")]; todo = np.ones(len(o), bool); out = np.full(S.N, -1); N = []
    for a in range(len(o)):
        if not todo[a]: continue
        if S.area[o[a]] < .004: break
        n = S.n[o[a]].copy()
        if abs(n[1]) < 2e-3: n[1] = 0
        elif abs(n[1]) > .99999: n[:] = 0, np.sign(n[1]), 0
        n /= np.linalg.norm(n); m = todo & (S.n[o] @ n > math.cos(math.radians(.4))); out[o[m]] = len(N); N.append(n); todo[m] = False
    return out, np.array(N)


def class_of(plan, S, idx, n, U, level):
    """(density class, room) of pieces with the common normal n: the room in front of them"""
    c = np.array([shapely.get_coordinates(shapely.point_on_surface(g))[0] for g in U]); u, v = frame_of(n); d = S.d[idx]; P = c[:, :1] * u + c[:, 1:] * v + d[:, None] * n + n * .08; k = plan.at(P[:, [0, 2]] * (1, -1)); y = P[:, 1]
    kind = [plan.rooms[q]["kind"] if q >= 0 else None for q in k]; half = np.array([n[1] < -.5 or q in HALF or (q == "stairs" and h > 2.2) for q, h in zip(kind, y)]) if level != "L11" else np.zeros(len(k), bool)
    return half | (np.array([S.prim[q]["metal"] for q in S.pi[idx]]) > .9), k


def planar_charts(S, plan, level):
    dirs, Ns = directions(S); charts = []; S.poly = np.empty(S.N, object)
    for k, n in enumerate(Ns):
        idx = np.where(dirs == k)[0]; u, v = frame_of(n); G = S.polygons(idx, lambda V: np.c_[V @ u, V @ v]); S.poly[idx] = G; d = np.array([np.mean(S.tris(i)[0][S.tris(i)[1]] @ n) for i in idx]); S.d[idx] = d
        W = widths(G); half, room = class_of(plan, S, idx, n, G, level); big = (S.area[idx] > .05) & (W > MIN_W); lying = abs(n[1]) > .7; tree = STRtree(G); a, b = tree.query(G, predicate="dwithin", distance=.012); m = (a < b) & (np.abs(d[a] - d[b]) <= NEAR); a, b = a[m], b[m]; U = Union(len(idx))
        if not len(idx): continue
        # large pieces of one class that touch; floors and ceilings only along a good part of their outline, so that rooms stay apart at their doors
        m = big[a] & big[b] & (half[a] == half[b]); A, B = a[m], b[m]
        if lying and len(A):
            per = np.minimum(shapely.length(G[A]), shapely.length(G[B])); touch = shapely.length(shapely.intersection(shapely.boundary(G[A]), shapely.buffer(G[B], .014))); over = shapely.area(shapely.intersection(G[A], G[B])) > .3 * np.minimum(shapely.area(G[A]), shapely.area(G[B])); m = over | (touch > np.minimum(.25 * per, 2.6)); A, B = A[m], B[m]
        for p, q in zip(A, B): U.join(int(p), int(q))
        # small ones (joints, skirting, battens, frames) go to the large neighbour they share most with, the rest among themselves
        m = big[a] != big[b]; A, B = np.where(big[a], a, b)[m], np.where(big[a], b, a)[m]; host = np.full(len(idx), -1)
        if len(A):
            near = shapely.area(shapely.intersection(shapely.buffer(G[B], .02), G[A])); o = np.lexsort((A, -near, B)); f = np.r_[True, B[o][1:] != B[o][:-1]]; host[B[o][f]] = A[o][f]
            for q in np.where(host >= 0)[0]: U.join(int(host[q]), int(q))
        m = ~big[a] & ~big[b] & (host[a] < 0) & (host[b] < 0)
        for p, q in zip(a[m], b[m]): U.join(int(p), int(q))
        root = np.array([U.find(i) for i in range(len(idx))])
        for r in np.unique(root):
            w = np.where(root == r)[0]; g = closed(shapely.union_all(G[w]), .016)
            if g.area < MIN_A or mitre(mitre(g, -MIN_W / 2 + .001), MIN_W / 2).area < MIN_A: continue
            main = w[np.argmax(S.area[idx[w]])]; charts.append(Chart(n=n, u=u, v=v, pieces=idx[w], region=g, half=bool(half[main]), room=int(room[main]), lying=lying, main=int(idx[main])))
    return charts


def layers_of(S, c):
    """faces of a chart: one per depth, front ones hide what lies behind; pieces that only show in grooves lose their texels"""
    o = np.round(S.d[c.pieces] / 5e-4).astype(int); c.layers = []; front = None; keep = np.ones(len(c.pieces), bool); S.poly_c = None
    for k in np.unique(o)[::-1]:
        w = np.where(o == k)[0]; g = shapely.union_all(S.poly[c.pieces[w]])
        if front is not None:
            for q in w: keep[q] = S.poly[c.pieces[q]].difference(front).area > .03 * S.poly[c.pieces[q]].area
            g = shapely.union_all(S.poly[c.pieces[w[keep[w]]]]) if keep[w].any() else Polygon()
        if not g.is_empty: c.layers.append((float(np.mean(S.d[c.pieces[w]])), g))
        front = closed(g if front is None else shapely.union_all([front, g]), .016)
    c.hidden, c.pieces = c.pieces[~keep], c.pieces[keep]; c.region = front if front is not None else c.region


def round_charts(S, plan, level):
    """upright curved surfaces rolled out: one flat face per facet"""
    out = {}
    for i in np.where(~S.flat & S.ok & (S.area > .25))[0]:
        V, I = S.tris(i); a, b, c = V[I[:, 0]], V[I[:, 1]], V[I[:, 2]]; N = np.cross(b - a, c - a); N /= np.maximum(np.linalg.norm(N, axis=1), 1e-12)[:, None]
        if np.abs(N[:, 1]).max() > .02: continue
        r = np.ptp(V[I.ravel()][:, [0, 2]], axis=0)
        if r.max() < .16: continue
        # roll out: walk over the triangles, u grows along the horizontal distance to the right as seen from the front
        near = defaultdict(list); U = {int(I[0, 0]): 0.0}; todo, seen = [0], {0}
        for t, q in enumerate(I):
            for x in q: near[int(x)].append(t)
        E = np.cross([0, 1.0, 0], N); bad = False
        while todo:
            t = todo.pop(0); q = [int(x) for x in I[t]]; x0 = next(x for x in q if x in U)
            for x in q:
                w = U[x0] + float((V[x] - V[x0]) @ E[t])
                if x in U and abs(U[x] - w) > 2e-3: bad = True
                U.setdefault(x, w)
                for y in near[x]:
                    if y not in seen: seen.add(y); todo.append(y)
        if bad or len(seen) < len(I): continue
        u0 = min(U.values()); key = (tuple(np.round(V[I.ravel()][:, [0, 2]].min(0), 2)), tuple(np.round(r, 2)), len(np.unique(np.round(N, 4), axis=0))); F = {}
        for t in range(len(I)): x = [int(q) for q in I[t]]; F.setdefault(tuple(np.round(N[t], 4)), []).append([(U[q] - u0, V[q][1]) for q in x])
        g = [(n, shapely.union_all(shapely.polygons(np.array(T)))) for n, T in F.items()]; c = out.get(key)
        if c is None: q = V[I[0]].mean(0) + N[0] * .1; k = int(plan.at(np.array([[q[0], -q[2]]]))[0]); c = out[key] = Chart(n=None, u=None, v=None, pieces=[], region=None, half=bool(plan.rooms and (k < 0 or plan.rooms[k]["kind"] in HALF)), room=k, lying=False, main=int(i), roll={}, facets=defaultdict(list), round=True)
        c.pieces.append(int(i)); c.roll[int(i)] = {x: w - u0 for x, w in U.items()}
        for n, p in g: x = V[I[np.argmax(np.round(N, 4) @ np.array(n))][0]]; c.facets[n].append((p, x, U[int(I[np.argmax(np.round(N, 4) @ np.array(n))][0])] - u0))
    for c in out.values(): c.pieces = np.array(c.pieces); c.region = closed(shapely.union_all([p for f in c.facets.values() for p, *_ in f]), .016); c.hidden = np.zeros(0, int)
    return list(out.values())


# ---------------------------------------------------------------------------------------------------------------- what can be seen of a chart
def to3(c, ab, d): return ab[:, :1] * c.u + ab[:, 1:] * c.v + np.asarray(d).reshape(-1, 1) * c.n


def seen(S, charts, air, plan, level):
    """visible part of every chart as a polygon `vis` (None = all of it), drops charts nobody can see"""
    up = np.where(S.flat & (np.abs(S.n[:, 1]) < .1) & (S.area > .02))[0]; seg = []                      # upright pieces as lines in plan: closed gaps in front of a wall
    for i in up: V, I = S.tris(i); q = V[I.ravel()]; e = np.array([-S.n[i][2], S.n[i][0]]); w = q[:, [0, 2]] @ e; a, b = q[np.argmin(w)], q[np.argmax(w)]; seg.append(((a[0], -a[2]), (b[0], -b[2]), q[:, 1].min(), q[:, 1].max()))
    lines = shapely.linestrings(np.array([s[:2] for s in seg])); lo, hi = np.array([s[2] for s in seg]), np.array([s[3] for s in seg]); tree = STRtree(lines); out = []
    for c in charts:
        c.vis = None
        if c.round: out.append(c); continue
        x0, y0, x1, y1 = c.region.bounds; dmax = c.layers[0][0]; kind = plan.rooms[c.room]["kind"] if c.room >= 0 else None
        if c.lying or abs(c.n[1]) > .35:
            st = max(.12, math.sqrt((x1 - x0) * (y1 - y0) / 4000)); X, Y = np.meshgrid(np.arange(x0 + st / 2, x1, st) if x1 - x0 > st else [(x0 + x1) / 2], np.arange(y0 + st / 2, y1, st) if y1 - y0 > st else [(y0 + y1) / 2]); ab = np.c_[X.ravel(), Y.ravel()]; ab = ab[shapely.contains_xy(c.region, ab)]
            if not len(ab): ab = np.array(c.region.representative_point().coords)
            P = to3(c, ab, np.full(len(ab), dmax)) + c.n * .02; q, a, b = air.open(P[:, [0, 2]] * (1, -1)); ok = np.zeros(len(ab), bool); m = (P[q, 1] > a) & (P[q, 1] < b); ok[q[m]] = True; share = ok.mean()
            if share < .03: continue
            if share < .97: h = st * .5; g = shapely.union_all(shapely.box(*(ab[ok] - h).T, *(ab[ok] + h).T)); c.vis = g.intersection(c.region)
            if share < .6: c.region = mitre(c.vis, .1).intersection(c.region)
        else:
            m = max(2, int((x1 - x0) / .06)); xs = x0 + (np.arange(m) + .5) * (x1 - x0) / m; Q = []; w = (x1 - x0) / m
            for t in (.03, .3, .7):                                                                       # .03: in front of the wall; further away: above shelves and counters
                P = to3(c, np.c_[xs, np.zeros(m)], np.full(m, dmax)) + c.n * t; q, a, b = air.open(P[:, [0, 2]] * (1, -1)); Q.append((q, a, b))
            q, a, b = (np.concatenate(z) for z in zip(*Q)); k = c.v[1]; base = c.n[1] * dmax; a, b = (np.clip((z - base) / k, y0 - 1, y1 + 1) for z in (a, b)); m = b > a
            g = shapely.union_all(shapely.box(xs[q[m]] - w / 2 - 1e-4, a[m], xs[q[m]] + w / 2 + 1e-4, b[m])); g = g.intersection(c.region); share = g.area / c.region.area
            if share < .03: continue
            deep = .30 if kind in ("shaft", None) else .12; f = shapely.point_on_surface(g); cs = np.array([(xs[i], shapely.get_coordinates(f)[0, 1]) for i in range(0, len(xs), max(1, len(xs) // 24))]); cs = cs[shapely.contains_xy(g, cs)] if len(cs) else cs
            if not len(cs): cs = shapely.get_coordinates(f)
            P = to3(c, cs, np.full(len(cs), dmax)); A, B = P + c.n * .004, P + c.n * deep; r, t = tree.query(shapely.linestrings(np.stack([A[:, [0, 2]] * (1, -1), B[:, [0, 2]] * (1, -1)], 1)), predicate="intersects"); m = (P[r, 1] > lo[t]) & (P[r, 1] < hi[t])
            if len(np.unique(r[m])) > .85 * len(cs): continue
            if share < .985: c.vis = g
        out.append(c)
    return out


def outside(S, charts, plan, level):
    """drops surfaces that look at the street: they are lit by the sky model"""
    if level == "L11": return charts
    keep = []; zone = plan.outline
    for c in charts:
        i = c.main; V, I = S.tris(i); q = V[I[np.argmax(S.area[i])  if False else 0]].mean(0); n = S.n[i] if not c.round else np.zeros(3); p = q + n * .12
        if zone.contains(shapely.points(p[0], -p[2])) or level == "L01" and c.room >= 0 and plan.rooms[c.room]["kind"] == "terrace": keep.append(c)
    return keep


# ---------------------------------------------------------------------------------------------------------------- place on the texel grid
def turn_of(g):
    """direction of the longest walls of a floor or ceiling, modulo 90 degrees; the building axes unless a slanted facade clearly rules"""
    L = defaultdict(float)
    for p in polys(g):
        for r in [p.exterior, *p.interiors]:
            c = np.array(r.coords); e = np.diff(c, axis=0); l = np.hypot(*e.T); a = np.degrees(np.arctan2(e[:, 1], e[:, 0])) % 90
            for x, w in zip(a, l): L[round((x + .2) % 90 / .4) * .4 % 90] += w
    if not L: return 0.0
    a = max(L, key=lambda k: L[k]); base = sum(w for k, w in L.items() if min(k, 90 - k) < .5)
    if min(a, 90 - a) < .5 or L[a] < 1.6 * base: return 0.0
    ang = [];
    for p in polys(g):
        c = np.array(p.exterior.coords); e = np.diff(c, axis=0); l = np.hypot(*e.T); q = np.degrees(np.arctan2(e[:, 1], e[:, 0])) % 90; m = np.abs((q - a + 45) % 90 - 45) < .5; ang += [(l[i], q[i]) for i in np.where(m)[0]]
    a = max(ang)[1]; return a if a < 45 else a - 90


def grid(c, rho):
    """scale and origin: atlas texel = (a - a0) / ru + 2.5 inside the block of cells of the chart; returns its cells as a mask"""
    r = rho * (2 if c.half else 1); g = c.region
    if c.turn: g = shapely.affinity.rotate(g, -c.turn, origin=(0, 0))
    x0, y0, x1, y1 = g.bounds; up = not c.lying and (c.round or abs(c.n[1]) < .1)

    def axis(lo, hi, fix):
        w = (hi - lo) / r; k = max(1, round(w)); s = w / k if abs(w / k - 1) <= SNAP and not fix else 1.0; return r * s
    c.ru, c.rv = axis(x0, x1, False), axis(y0, y1, up and abs(y0) < .1 and y1 > 2.8); c.a0, c.b0 = x0, y0 if not (up and abs(y0) < .1) else 0.0
    if up and abs(y0) < .1 and y0 < c.b0 - .51 * c.rv: c.b0 = y0
    w, h = (x1 - c.a0) / c.ru, (y1 - c.b0) / c.rv; nx, ny = math.ceil((w + 4.5 - 1e-6) / CELL), math.ceil((h + 4.5 - 1e-6) / CELL); c.g = g
    if g.area > .998 * (x1 - x0) * (y1 - y0): return np.ones((ny, nx), bool)
    q = mitre(g, .25 * r); B = fill([(p, 1) for p in polys(q)], lambda V: ((V[:, 0] - c.a0) / c.ru + 2.5, (V[:, 1] - c.b0) / c.rv + 2.5), nx * CELL + 4, ny * CELL + 4, 2)     # two samples per texel
    H = B[:(ny * CELL + 4) * 2, :(nx * CELL + 4) * 2]; H = H.reshape(H.shape[0] // 4, 4, H.shape[1] // 4, 4).any((1, 3))                                                              # half cells
    H = np.pad(H, ((1, 1), (1, 1))); M = np.zeros((ny, nx), bool)
    for i in range(4):
        for j in range(4): M |= H[i:i + 2 * ny:2, j:j + 2 * nx:2][:ny, :nx]
    return M


def fill(parts, to, w, h, k):
    """rasterises polygons [(polygon, _)]: True where the centre of a sample (k per texel and axis) is inside; w, h in texels"""
    W, H = w * k, h * k; T = np.zeros((H, W + 1), np.int8); X0, Y0, X1, Y1 = [], [], [], []
    for p, _ in parts:
        for r in [p.exterior, *p.interiors]: x, y = to(np.asarray(r.coords)); X0.append(x[:-1]); X1.append(x[1:]); Y0.append(y[:-1]); Y1.append(y[1:])
    if not X0: return T[:, :W] > 0
    x0, y0, x1, y1 = (np.concatenate(q) * k - .5 for q in (X0, Y0, X1, Y1)); a, b = np.ceil(np.minimum(y0, y1) - 1e-7).astype(int), np.ceil(np.maximum(y0, y1) - 1e-7).astype(int); a, b = np.clip(a, 0, H), np.clip(b, 0, H); n = b - a; m = n > 0
    x0, y0, x1, y1, a, n = (q[m] for q in (x0, y0, x1, y1, a, n)); e = np.repeat(np.arange(len(n)), n); y = np.arange(n.sum()) - np.repeat(np.cumsum(n) - n, n) + a[e]; x = x0[e] + (y - y0[e]) / (y1[e] - y0[e]) * (x1[e] - x0[e]); c = np.clip(np.ceil(x - 1e-7).astype(int), 0, W)
    np.add.at(T, (y, c), 1); return (np.cumsum(T, 1, dtype=np.int32)[:, :W] & 1) > 0


def rects(M):
    """cover of a mask by rectangles (y, x, h, w); may overlap"""
    if M.all(): return [(0, 0, *M.shape)]
    out = []; L = M.copy(); H, W = M.shape
    while L.any():
        y, x = np.argwhere(L)[0]; w = 1
        while x + w < W and M[y, x + w]: w += 1
        h = 1
        while y + h < H and M[y + h, x:x + w].all(): h += 1
        while x > 0 and M[y:y + h, x - 1].all(): x -= 1; w += 1
        out.append((y, x, h, w)); L[y:y + h, x:x + w] = False
        if len(out) > 60: return None
    return out


class Sheet:
    """free cells of the atlas"""

    def __init__(s, n): s.n = n; s.free = np.ones((n, n), np.uint8); s.free[0, 0] = s.free[-1, -1] = 0       # uv (0, 0) and (1, 1) mean "no lightmap" elsewhere

    def place(s, M):
        """lowest, then leftmost position (y, x), or None"""
        h, w = M.shape
        if h > s.n or w > s.n: return None
        R = rects(M)
        if R is None:
            f = np.fft.irfft2(np.fft.rfft2(1 - s.free, (s.n * 2, s.n * 2)) * np.conj(np.fft.rfft2(M, (s.n * 2, s.n * 2))))[:s.n - h + 1, :s.n - w + 1]; ok = f < .5
        else:
            ok = None
            for y, x, a, b in R:
                e = cv2.erode(s.free, np.ones((a, b), np.uint8), anchor=(0, 0), borderType=cv2.BORDER_CONSTANT, borderValue=0)[y:y + s.n - h + 1, x:x + s.n - w + 1]; ok = e if ok is None else ok & e
                if not ok.any(): return None
        k = int(np.argmax(ok))
        if not ok.ravel()[k]: return None
        y, x = divmod(k, s.n - w + 1); s.free[y:y + h, x:x + w] &= ~M; return y, x


def pack(charts, rho, start=None):
    s = Sheet(SIZE // CELL)
    if start is not None: s.free &= start
    M = [grid(c, rho) for c in charts]
    if sum(int(m.sum()) for m in M) > s.free.sum(): return None
    for i in sorted(range(len(charts)), key=lambda i: (-(min(M[i].shape) > 40), -M[i].shape[0], -M[i].shape[1], charts[i].key)):
        p = s.place(M[i])
        if p is None: return None
        charts[i].cell = p; charts[i].mask = M[i]
    return s


# ---------------------------------------------------------------------------------------------------------------- output
def texel(c, ab):
    """plane coordinates -> atlas texels"""
    ab = np.asarray(ab, float)
    if c.turn: w = math.radians(-c.turn); ab = np.c_[ab[:, 0] * math.cos(w) - ab[:, 1] * math.sin(w), ab[:, 0] * math.sin(w) + ab[:, 1] * math.cos(w)]
    return np.c_[(ab[:, 0] - c.a0) / c.ru + 2.5 + c.cell[1] * CELL, (ab[:, 1] - c.b0) / c.rv + 2.5 + c.cell[0] * CELL]


def face_frame(c, d, n=None, at=None):
    """o, u, v, n: position of the atlas point (s, t)"""
    w = math.radians(c.turn); s0, t0 = 2.5 + c.cell[1] * CELL, 2.5 + c.cell[0] * CELL
    if c.round: u = np.cross([0, 1.0, 0], n); v = np.array([0, 1.0, 0]); x, a = at; o = x - u * a - v * x[1]; n = np.asarray(n, float); U, V = u, v
    else: U, V = c.u * math.cos(w) + c.v * math.sin(w), -c.u * math.sin(w) + c.v * math.cos(w); n = c.n; o = n * d
    du, dv = U * c.ru, V * c.rv; return o + U * c.a0 + V * c.b0 - du * s0 - dv * t0, du, dv, n


def rasterise(charts):
    F = np.zeros((SIZE, SIZE), np.uint16); C = np.zeros((SIZE, SIZE), np.uint16); faces = []; clash = 0
    for ci, c in enumerate(charts):
        ny, nx = c.mask.shape; y, x = c.cell[0] * CELL, c.cell[1] * CELL; w, h = nx * CELL, ny * CELL; f0 = len(faces); loc = np.zeros((h, w), np.uint16); cov = np.zeros((h * 4, w * 4), bool)
        def to(V): q = texel(c, V); return q[:, 0] - x, q[:, 1] - y
        L = [(face_frame(c, d), g) for d, g in c.layers[::-1]] if not c.round else [(face_frame(c, 0, n, f[0][1:]), shapely.union_all([p for p, *_ in f])) for n, f in c.facets.items()]
        for fr, g in L:
            B = fill([(p, 1) for p in polys(g if c.round else closed(g, .016))], to, w, h, 4); faces.append([ci, *np.concatenate(fr)]); loc[B.reshape(h, 4, w, 4).any((1, 3))] = len(faces); cov |= B
        cov |= fill([(p, 1) for p in polys(c.region)], to, w, h, 4)
        if c.vis is not None: cov &= fill([(p, 1) for p in polys(c.vis)], to, w, h, 4)
        main = f0 + 1 + int(np.argmax([g.area for _, g in L])); inside = np.kron(c.mask, np.ones((CELL, CELL), bool))
        if (loc == 0).any() and (loc > 0).any(): near = cv2.distanceTransformWithLabels((loc == 0).astype(np.uint8), cv2.DIST_L2, 5, labelType=cv2.DIST_LABEL_PIXEL)[1]; val = np.zeros(near.max() + 1, np.uint16); val[near[loc > 0]] = loc[loc > 0]; loc = val[near]
        loc[loc == 0] = main; bits = (cov.reshape(h, 4, w, 4).transpose(0, 2, 1, 3).reshape(h, w, 16) * (1 << np.arange(16))).sum(2).astype(np.uint16); bits[~inside] = 0; q = F[y:y + h, x:x + w]; clash += int((q[inside] > 0).sum()); q[inside] = loc[inside]; C[y:y + h, x:x + w][inside] = bits[inside]; c.faces = (f0, len(faces)); c.cover = int(np.unpackbits(bits.view(np.uint8)).sum()) / 16
    if clash: raise SystemExit(f"{clash} texels belong to two charts")
    return F, C, faces


def coordinates(S, charts):
    """uv1 of every primitive that takes part"""
    UV = {}
    def of(i):
        p = S.prim[S.pi[i]]; k = (p["file"], p["mesh"], p["k"])
        if k not in UV: UV[k] = np.ones((len(p["V"]), 2))
        return UV[k]
    for c in charts:
        for i in c.pieces:
            V, I = S.tris(i); x = np.unique(I); ab = np.c_[[c.roll[int(i)][int(q)] for q in x], V[x, 1]] if c.round else np.c_[V[x] @ c.u, V[x] @ c.v]; of(i)[x] = texel(c, ab) / SIZE
        for i in c.edges: V, I = S.tris(i); x = np.unique(I); of(i)[x] = np.clip(texel(c, np.c_[V[x] @ c.u, V[x] @ c.v]), 1, SIZE - 1.5) / SIZE
    return UV


def edges(S, charts):
    """narrow faces beside a chart (bevels, board edges, reveals of frames) take its texels"""
    used = np.zeros(S.N, bool)
    for c in charts: used[c.pieces] = True; used[c.hidden] = True; c.edges = []
    rest = np.where(S.flat & S.ok & ~used)[0]
    if not len(rest): return
    ext = np.array([np.sort(np.ptp(V[I.ravel()], axis=0)) for V, I in map(S.tris, rest)]); mid = np.array([V[I.ravel()].mean(0) for V, I in map(S.tris, rest)]); best = np.full(len(rest), 9.0); who = np.full(len(rest), -1); by = defaultdict(list)
    small = S.area[rest] / np.maximum(ext[:, 2], 1e-6) < EDGE + .01
    for k, c in enumerate(charts):
        if not c.round: by[tuple(np.round(c.n, 6))].append(k)
    for n, ks in by.items():
        n = charts[ks[0]].n; u, v = charts[ks[0]].u, charts[ks[0]].v; tree = STRtree([mitre(charts[k].region, .008) for k in ks]); H = np.array([[(V[I.ravel()] @ n).min(), (V[I.ravel()] @ n).max()] for V, I in map(S.tris, rest)]); q, t = tree.query(shapely.points(np.c_[mid @ u, mid @ v]), predicate="intersects")
        lo, hi = np.array([charts[k].layers[-1][0] for k in ks]), np.array([charts[k].layers[0][0] for k in ks]); m = small[q] & (H[q, 0] > lo[t] - EDGE) & (H[q, 1] < hi[t] + EDGE); q, t = q[m], t[m]; cost = 1 - S.n[rest[q]] @ n + np.abs(H[q].mean(1) - hi[t]) * 4
        for a, b, w in zip(q, t, cost):
            if w < best[a]: best[a], who[a] = w, ks[b]
    for a in np.where((who >= 0) & (best < 1.7))[0]: charts[who[a]].edges.append(int(rest[a]))


def build(level, src, note):
    """everything up to the packed atlas"""
    lv = {l["id"]: l for l in load_json(ROOT / "data/levels.json")["levels"]}[level]; mats = load_json(ROOT / "data/materials.json"); S = Pieces(mats); G = {}
    for name, part in FILES[level]:
        p = src(name)
        if p is None: continue
        g = G[name] = Glb(p); dy = lv["ffl"] if level == "L11" else 0
        for nd in g.j["nodes"]:
            if "mesh" not in nd or (nd.get("extras") or {}).get("rt") == "proxy": continue
            if part not in ("*", "plan") and not nd["name"].startswith(part + "/") or part == "plan" and "plan" not in nd["name"].split("/"): continue
            for k, q in enumerate(g.j["meshes"][nd["mesh"]]["primitives"]): S.add(name, g, nd["name"], nd["mesh"], k, q, dy)
    S.finish(); note(f"{S.N} pieces"); plan = Plan(level); air = Air(S, level); charts = planar_charts(S, plan, level); note(f"{len(charts)} planes")
    for c in charts: layers_of(S, c)
    charts = outside(S, [c for c in charts if c.layers], plan, level); charts = seen(S, charts, air, plan, level) + outside(S, round_charts(S, plan, level), plan, level); note(f"{len(charts)} charts")
    for c in charts: c.vis = getattr(c, "vis", None); c.turn = turn_of(c.region) if c.lying else 0.0; c.key = (S.file[c.main], S.node[c.main], c.main)
    edges(S, charts); note("edges"); return lv, G, S, plan, charts


def unwrap(level, src, out, force=False, quiet=False):
    t0 = time.time(); log = []
    def note(x): log.append(f"{x} {time.time() - t0:.1f}")
    lv, G, S, plan, charts = build(level, src, note)
    for n in MAIN_N:
        s = pack(charts, CEIL / n)
        if s is not None: break
    else: raise SystemExit(f"{level}: does not fit")
    note(f"packed {n}"); charts.sort(key=lambda c: c.cell); F, C, faces = rasterise(charts); note("raster"); UV = coordinates(S, charts); A = ROOT if out is None else out; names = list(G); rho = CEIL / n; dy = lv["ffl"] if level == "L11" else 0; files = []
    for name, g in G.items():
        uv = {k: v for k, v in g.old.items() if FILES[level][[f for f, _ in FILES[level]].index(name)][1] not in ("*", "plan") and not g.j["meshes"][k[0]]["name"].startswith(level + "/")}; uv.update({k[1:]: v for k, v in UV.items() if k[0] == name}); st = g.path.stat()
        b = g.bytes(uv, {"version": VERSION}); f = A / GEO / f"{name}.glb"; put(f, b, st.st_mtime_ns); files.append({"glb": f"{GEO}{name}.glb", "sha1": hashlib.sha1(b).hexdigest(), "crc32": f"{zlib.crc32(b):08x}", "bytes": len(b), "base": g.base, "nodes": sorted({q["node"] for q in S.prim if q["file"] == name}), "at": 0.0 if level in ("L00", "L11") else lv["ffl"], "variant": "A" if name.startswith("fitout") else None})
    r5 = lambda v: [round(float(q), 6) for q in v]; X = []
    for i, c in enumerate(charts):
        y, x = c.cell; h, w = c.mask.shape; kind = "round" if c.round else "floor" if c.n[1] > .7 else "ceiling" if c.n[1] < -.7 else "slope" if abs(c.n[1]) > .1 else "wall"
        X.append({"id": i, "kind": kind, "class": "half" if c.half else "main", "file": names.index(S.file[c.main]), "nodes": sorted({str(S.node[q]) for q in c.pieces}), "room": plan.rooms[c.room]["id"] if c.room >= 0 else None, "box": [x * CELL, y * CELL, (x + w) * CELL, (y + h) * CELL], "area": round(c.region.area, 3), "faces": list(c.faces)})
    if dy:
        for f in faces: f[2] += dy
    J = {"schema": "status-atlas/1", "level": level, "size": SIZE, "low": 512, "cell": CELL, "ffl": lv["ffl"], "version": VERSION, "files": files, "classes": {"main": round(rho, 5), "half": round(2 * rho, 5)}, "charts": X, "faces": [[f[0], *r5(f[1:])] for f in faces], "seams": []}
    D = A / "pipeline/bake/atlas"; put(D / f"{level}.face.png", cv2.imencode(".png", F, [cv2.IMWRITE_PNG_COMPRESSION, 6])[1].tobytes()); put(D / f"{level}.cover.png", cv2.imencode(".png", C, [cv2.IMWRITE_PNG_COMPRESSION, 6])[1].tobytes())
    rows = lambda k: "[\n" + ",\n".join(json.dumps(q, separators=(",", ":")) for q in J[k]) + "\n]"; head = {k: v for k, v in J.items() if k not in ("charts", "faces", "seams")}; put(D / f"{level}.atlas.json", (json.dumps(head)[:-1] + "".join(f', "{k}": {rows(k)}' for k in ("charts", "faces", "seams")) + "}\n").encode()); note("written")
    print(f"{level}: {len(charts)} charts, {len(faces)} faces, {rho * 100:.2f} cm per texel, {100 * (F > 0).mean():.0f} % of the atlas used, {100 * (C > 0).mean():.0f} % with light" + ("" if quiet else "  [" + ", ".join(log) + "]"))
    return J, S, charts, F, C


def main():
    a = argparse.ArgumentParser(); a.add_argument("levels", nargs="*"); a.add_argument("--force", action="store_true"); a.add_argument("--src", action="append", default=[]); a.add_argument("--out"); a.add_argument("--jobs", type=int, default=1); a = a.parse_args()
    roots = [Path(p) for p in a.src] + [ROOT]

    def src(name):
        for r in roots:
            p = r / GEO / f"{name}.glb"
            if p.exists(): return p
        if name.startswith(OPTIONAL): return None
        raise SystemExit(f"{GEO}{name}.glb is missing")
    for l in a.levels or list(FILES): unwrap(l, src, Path(a.out) if a.out else None, a.force)


if __name__ == "__main__": main()
