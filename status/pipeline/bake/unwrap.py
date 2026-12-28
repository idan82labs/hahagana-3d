#!/usr/bin/env python3
"""Lightmap coordinates (TEXCOORD_1) for the building and the atlas files for the light baker.

    python3 status/pipeline/bake/unwrap.py [L00 L01 ... L06 L11] [--jobs 3] [--force] [--src DIR] [--out DIR]

Without a name: all levels. Which there are, what each one is (ground floor, offices, roof) and which facade it has comes from data/levels.json of the building (SHOWCASE_ROOT, else STATUS).
One line per level, levels whose models, plan and materials did not change are skipped, exit code 1 if a level could not be done (it stays as it was, the
others are finished all the same). RUN IT AFTER EVERY REBUILD OF A MODEL: a new model has neither coordinates nor id. The same geometry always gives the same layout and the same id.
--src: folder with newer models (looked up before status/), --out: write there instead of status/. A fresh clone has no atlas files: the first run makes them again.
New rules in this program (VERSION) give new ids, and new ids need new light. So a level in status/ keeps the version of its atlas; a run with --out, the copy for the next bake
(bake_all.sh), takes the newest, and installing the copy brings it here.
Partitions (fitout_Lxx.glb): only those of the layout an office opens with (layout_default in data/offices.json) get coordinates, the other layouts take the irradiance volume.

One atlas per LEVEL ID, because the app binds one set of maps per level (L07-L10 use L06). The surfaces of a level come from several models, see FILES. The models are written in
place: positions, indices, names and all other data stay byte for byte, the coordinates are appended at the end (asset.extras.lightmap says how much), the file keeps its date.
asset.extras.lightmap.id = {level: id} equals files[].id of the atlas: maps baked for another id do not fit this model.

Written per level to pipeline/bake/atlas/ (not shipped, not in git)
  Lxx.atlas.json   size, version, metres per texel of each class, files (id, sha1, crc32, bytes, all taken after the coordinates were written), charts, faces, seams, joints
  Lxx.face.png     16 bit, size x size, first row = v 0: 0 = unused, else index of the face + 1, for every texel that filtering can reach
  Lxx.cover.png    16 bit: which of the 4 x 4 sub-cells of a texel (bit x + 4 y) lie on visible surface; 0 = take the value from neighbours of the same chart. Made without the
                   partitions: what they stand on counts as visible
Column i, row j <-> uv1 = ((i + .5) / size, (j + .5) / size). Position of the atlas point (s, t) in texels: o + u s + v t of its face, in the coordinates of its model file ("at" = height
of that file's zero). Seams: [chart, chart, s, t, s, t, s, t, s, t] = the same line on two surfaces that look like one, so the light has to be the same on both sides; no line where a
wall, a pane or a door stands between them. Joints: the same between shell and partitions, only for maps that contain partitions. Neither is part of the id. Vertices without lightmap have
uv1 = (1, 1) or no TEXCOORD_1.

Who gets texels
  - opaque surfaces inside the building, on its balconies, terraces and roof that do not glow and that somebody can see: there is air in front of them (vertical lines through the model:
    a surface seen from behind means closed construction, e.g. above the ceiling), deeper than 0.12 m (0.30 m in shafts), and nothing covers them
  - at least 0.065 m wide (0.048 m on L00) and 0.02 m2 large after joints up to 52 mm have been closed. One chart = everything in one plane that touches, whatever its material, office or
    node; floors and ceilings end at doors. Things up to 15 mm in front of a surface (skirting, stone panels, ceiling fields) belong to its chart as faces of their own; battens, slat walls
    and tiled decks are one closed front, and so is what shows between them if it lies up to 62 mm behind
  - narrow edges next to a chart (bevels, board edges, top of the skirting, up to 62 mm deep) use the texels of that chart
  - upright round surfaces (columns) are rolled out
Who does not: glass, lamps, letters, leaves, tubes and handrails, handles, door fittings, thinner frames, grooves (COLOR_0.a < 0.8), slabs that only show in a slit. They take the irradiance
volume or the analytic light.
Density: the finest that fits. "main" = rooms, "half" = ceilings, everything above 2.2 m, stairs above eye level, shafts, shelters, technical rooms, strips and metal, "fine" = lobby and
shops of L00. The shell only uses the lower 74 % of the map on levels with partitions, so that its coordinates, its id and the maps without partitions (variant B) stay when partitions change
(in version 3 not always: partitions that touch battens or edges of the shell). The typical facade is the same block in L02 ... L06, because all of them share its model.
Charts are never mirrored or stretched by more than 2.5 % and lie straight along the building axes or the facade they belong to. They are not folded around corners, so that no light
bleeds over an edge. Borders lie on texel centres of the large map. A block of 4 x 4 texels belongs to one chart at most: filtering stays inside the chart at 2048, 1024 and 512, and block
compression never mixes charts.
"""
import os
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
import argparse, fcntl, hashlib, json, math, signal, struct, sys, threading, time, warnings, zlib
from collections import defaultdict
from multiprocessing import get_context
from multiprocessing.connection import wait
from pathlib import Path

import cv2
import numpy as np
import shapely
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components
from shapely.affinity import rotate
from shapely.geometry import Polygon
from shapely.strtree import STRtree

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib")); import root as house
from root import HOME, OWN, ROOT

cv2.setNumThreads(1); warnings.filterwarnings("ignore", category=RuntimeWarning, module="shapely")
VERSION = NEWEST = 5 if OWN else 8            # raise it when the result changes. New ids need new light: in the project a level keeps the version of its atlas, the copy for a new bake (--out) gets the newest
SIZE, CELL = 2048, 4
STOREYS = {l["id"]: l for l in house.levels()}
DRAWN = [l for l in STOREYS.values() if l["plan"] == l["id"]]                  # the others show the maps of the storey whose plan they use
CEIL = house.read("data/levels.json").get("ceiling") or 2.95                   # finished ceiling of the offices: a whole number of texels
NEAR = .0155                                  # relief that shares a chart with the surface behind it
EDGE = .062                                   # depth of edges that use the texels of their neighbour
GAP = .052                                    # joints up to this width are closed: battens become one front, tiles one floor
DEEP, SHAFT = .12, .30                        # narrower gaps in front of a surface are closed construction
MIN_W, MIN_A = .065, .02
SNAP = .025                                   # largest change of scale that brings the far border to a texel centre
GEO = "assets/geo/"
TYP_N = 60                                    # a facade that several drawn storeys share: fixed place, fixed density (texels per ceiling height)
SHELL = .74                                   # share of the map for the shell on levels with partitions: the shell keeps its layout and its id when partitions change


def by_role(**k): return {l["id"]: k[l["role"]] for l in DRAWN if l["role"] in k}
def alike(l): return [q["id"] for q in DRAWN if q["facade"] and q["facade"] == l["facade"]]


def files(l):
    """models with a place in the map of a drawn storey: (name, which part). "typ" = shared with other storeys, a level id = only the nodes of that level"""
    f = l["facade"]; shared = f and len(alike(l)) > 1; out = [(f"bld_{l['id']}", "*")] + [(f"bld_facade_{f}", "*")] * bool(f and not shared)
    if l["role"] == "office" or l["id"] in OFFICES: out.append((f"fitout_{l['id']}", "fitout"))
    if l["role"] in ("ground", "roof") and (OWN or (ROOT / GEO / "bld_exterior.glb").exists()): out.append(("bld_exterior", l["id"]))
    return out + [(f"bld_facade_{f}", "typ")] * bool(shared)


OFFICES = {q["level"] for q in house.read("data/offices.json", [])}
FILES = {l["id"]: files(l) for l in DRAWN}
SHARED = {f"bld_facade_{l['facade']}": alike(l) for l in DRAWN if len(alike(l)) > 1}      # facade: the storeys that have it in their map
THIN = by_role(ground=.048)                   # narrowest strip on a level, else MIN_W: here the profiles of the shop fronts
WHOLE = by_role(ground=.35, roof=.35)         # strips up to this width have texels over their whole length, also where they go behind something (the typical levels do without: 3 of 65000 points matter there)
APART = [l["id"] for l in DRAWN if l["role"] == "office" and l["facade"] and len(alike(l)) < 2]        # an edge looks for its chart among the shell or among the partitions, so that partitions never change the id of the shell; from version 4 on all levels
NOTCH = by_role(roof=4.2)                     # from version 4: recesses of the outline up to twice this width belong to the level, because one looks across them
NO_PART = ("glass", "lights", "led", "signs", "proxy")
HALF = ("mamad", "shaft", "utility")          # rooms with half the density; also ceilings, everything above 2.2 m, stairs above eye level, reveals of doors, metal and strips up to 0.12 m
FINE = by_role(ground=("lobby", "retail"))    # rooms with the finest texels
OUTDOOR = ("balcony_shared", "balcony_assigned", "terrace")
CLASSES = ("fine", "main", "half")
SCALE = by_role(ground=(1, 1.6, 2.8))         # size of the texels of the classes, else (1, 1, 2)
FINEST = by_role(ground=98)                   # texels per ceiling height; the finest density that fits is used
CUT = by_role(ground=3.1, roof=math.inf)      # nobody looks into air that begins above this height (else 2.9), except in stairs and, on the ground floor, above transoms and shelves
UP = np.array([0, 1.0, 0])


def load_json(p): return json.loads(Path(p).read_text())
def sha(*b): h = hashlib.sha1(); [h.update(q) for q in b]; return h.hexdigest()


# ---------------------------------------------------------------------------------------------------------------- GLB
CT = {5120: "i1", 5121: "u1", 5122: "<i2", 5123: "<u2", 5125: "<u4", 5126: "<f4"}
NC = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4}


class Glb:
    """a model without its lightmap coordinates; those it had are in `old`"""

    def __init__(s, path):
        b = Path(path).read_bytes(); n = struct.unpack_from("<I", b, 12)[0]; s.path, s.ids, s.j, s.old = Path(path), {}, json.loads(b[20:20 + n]), {}; s.bin = b[28 + n:28 + n + s.j["buffers"][0]["byteLength"]]      # without the filling bytes at its end
        for m, k, p in s.prims():
            if "TEXCOORD_1" in p["attributes"]: s.old[m, k] = s.get(p["attributes"]["TEXCOORD_1"]).astype(np.float32); del p["attributes"]["TEXCOORD_1"]
        x = s.j["asset"].get("extras", {}).pop("lightmap", None)
        if x:
            s.ids = x.get("id") or {}
            if not s.j["asset"]["extras"]: del s.j["asset"]["extras"]
            del s.j["accessors"][x["accessors"]:], s.j["bufferViews"][x["views"]:]; s.bin = s.bin[:x["bytes"]]; s.j["buffers"][0]["byteLength"] = x["bytes"]
        s.base = sha(json.dumps(s.j, separators=(",", ":")).encode(), s.bin)

    def prims(s):
        for m, q in enumerate(s.j["meshes"]):
            for k, p in enumerate(q["primitives"]): yield m, k, p

    def get(s, i):
        a = s.j["accessors"][i]; v = s.j["bufferViews"][a["bufferView"]]; c, t = NC[a["type"]], np.dtype(CT[a["componentType"]]); o = v.get("byteOffset", 0) + a.get("byteOffset", 0); st = v.get("byteStride", 0)
        r = np.ndarray((a["count"], c), t, s.bin, o, (st, t.itemsize)) if st and st != c * t.itemsize else np.frombuffer(s.bin, t, a["count"] * c, o).reshape(-1, c)
        return r / {1: 255, 2: 65535}[t.itemsize] if a.get("normalized") else r

    def bytes(s, uv, ids):
        """the file with the coordinates uv = {(mesh, primitive): [n, 2]} and ids = {level: id of its layout}"""
        j = json.loads(json.dumps(s.j)); buf = bytearray(s.bin); j["asset"].setdefault("extras", {})["lightmap"] = {"id": ids, "accessors": len(j["accessors"]), "views": len(j["bufferViews"]), "bytes": len(buf)}
        for (m, k), a in sorted(uv.items()):
            buf += b"\0" * (-len(buf) % 4); raw = np.asarray(a, "<f4").tobytes(); j["bufferViews"].append({"buffer": 0, "byteOffset": len(buf), "byteLength": len(raw), "target": 34962}); buf += raw
            j["accessors"].append({"bufferView": len(j["bufferViews"]) - 1, "componentType": 5126, "count": len(a), "type": "VEC2"}); j["meshes"][m]["primitives"][k]["attributes"]["TEXCOORD_1"] = len(j["accessors"]) - 1
        buf += b"\0" * (-len(buf) % 4); j["buffers"][0]["byteLength"] = len(buf); t = json.dumps(j, separators=(",", ":")).encode(); t += b" " * (-len(t) % 4)
        return struct.pack("<III", 0x46546C67, 2, 28 + len(t) + len(buf)) + struct.pack("<II", len(t), 0x4E4F534A) + t + struct.pack("<II", len(buf), 0x004E4942) + bytes(buf)


def put(path, data, date=None):
    path.parent.mkdir(parents=True, exist_ok=True); tmp = path.with_name(f"{path.name}.{os.getpid()}.tmp"); tmp.write_bytes(data)
    if date: os.utime(tmp, ns=(date, date))
    tmp.replace(path)


# ---------------------------------------------------------------------------------------------------------------- polygons
def polys(g):
    if g is None or g.is_empty: return []
    return [g] if g.geom_type == "Polygon" else [q for q in getattr(g, "geoms", []) if q.geom_type == "Polygon" and q.area > 1e-9]


def mitre(g, d): return shapely.buffer(g, d, join_style="mitre", mitre_limit=3)
def quad(g): return g.geom_type == "Polygon" and shapely.get_num_coordinates(g) == 5
def closed(g, d): return g if quad(g) else mitre(mitre(g, d), -d)
def opened(g, d): r = mitre(g, -d); return g if quad(g) and not r.is_empty else mitre(r, d)


def widths(g):
    """narrow side of the smallest rectangle around each polygon"""
    r = shapely.minimum_rotated_rectangle(g); out = np.zeros(len(g)); ok = shapely.get_type_id(r) == 3
    if ok.any(): c = shapely.get_coordinates(r[ok]).reshape(-1, 5, 2); out[ok] = np.minimum(np.linalg.norm(c[:, 1] - c[:, 0], axis=1), np.linalg.norm(c[:, 2] - c[:, 1], axis=1))
    return out


def frame_of(n):
    """axes u, v of a plane with normal n, u x v = n: walls u level and v up, floors u = x, v = plan y; seen from the front nothing is mirrored"""
    if abs(n[1]) > .9999: return np.array([1.0, 0, 0]), np.array([0, 0, -1.0 if n[1] > 0 else 1.0])
    v = UP - n * n[1]; v /= np.linalg.norm(v); return np.cross(v, n), v


class Union:
    def __init__(s, n): s.p = list(range(n))

    def find(s, a):
        while s.p[a] != a: s.p[a] = s.p[s.p[a]]; a = s.p[a]
        return a

    def join(s, a, b):
        a, b = s.find(int(a)), s.find(int(b))
        if a != b: s.p[max(a, b)] = min(a, b)


# ---------------------------------------------------------------------------------------------------------------- pieces of surface
class Pieces:
    """triangles that hang together by their vertices, for all primitives of a level; planar ones become polygons in the axes of their plane"""

    def __init__(s, mats): s.mats, s.prim, s.rows, s.tri = mats, [], [], []

    def add(s, file, glb, node, mesh, k, p, dy):
        name = glb.j["materials"][p["material"]]["name"]; d = s.mats.get(name, {}); fl = d.get("flags") or []; w = node.split("/"); part = w[-1] if file.startswith("fitout") else w[1] if len(w) > 1 else w[0]; at = p["attributes"]
        V = glb.get(at["POSITION"]).astype(float) - (0, dy, 0); I = glb.get(p["indices"]).reshape(-1, 3).astype(np.int64); solid = not (name.startswith("glass_") or "glass" in fl or "foliage" in fl); lamp = bool(d.get("emit")); ok = solid and not lamp and part not in NO_PART
        ao = glb.get(at["COLOR_0"])[:, 3] if "COLOR_0" in at and glb.j["accessors"][at["COLOR_0"]]["type"] == "VEC4" else None
        N = np.cross(V[I[:, 1]] - V[I[:, 0]], V[I[:, 2]] - V[I[:, 0]]); A = np.linalg.norm(N, axis=1) / 2; keep = A > 1e-8
        if not keep.any(): return
        I, N, A = I[keep], N[keep], A[keep]; n = len(V); lab = connected_components(coo_matrix((np.ones(2 * len(I), np.int8), (np.r_[I[:, 0], I[:, 1]], np.r_[I[:, 1], I[:, 2]])), (n, n)), directed=False)[1][I[:, 0]]
        u, lab = np.unique(lab, return_inverse=True); o = np.lexsort((-A, lab)); I, N, A, lab = I[o], N[o], A[o], lab[o]; st = np.searchsorted(lab, np.arange(len(u) + 1)); a = st[:-1]; m = np.add.reduceat(N, a); area = np.add.reduceat(A, a)   # the largest triangle of a piece comes first
        m /= np.maximum(np.linalg.norm(m, axis=1), 1e-12)[:, None]; T = V[I]; e = np.max([np.linalg.norm(T[:, i] - T[:, (i + 1) % 3], axis=1) for i in range(3)], 0); thin = 2 * A / e < 1.5e-3                                                    # height of a sliver: its normal says nothing
        flat = np.minimum.reduceat(np.where(thin, 1, (N / (2 * A[:, None]) * m[lab]).sum(1)), a) > math.cos(math.radians(.8)); h = (T * m[lab][:, None]).sum(2); lo, hi = np.minimum.reduceat(h.min(1), a), np.maximum.reduceat(h.max(1), a)
        flat &= hi - lo < 1.5e-3; dark = np.zeros(len(u), bool) if ao is None else np.maximum.reduceat(ao[I].max(1), a) < .8; one = np.ones(len(u))
        s.rows.append(np.c_[one * len(s.prim), a, st[1:], area, m, (lo + hi) / 2, flat, ok & ~dark, one * solid, one * lamp, np.minimum.reduceat(T.min(1), a), np.maximum.reduceat(T.max(1), a), T[a].mean(1)]); s.tri.append(I)
        s.prim.append(dict(file=file, node=node, part=part, mat=name, mesh=mesh, k=k, V=V, metal=d.get("metal") or 0))

    def finish(s):
        R = np.concatenate(s.rows) if s.rows else np.zeros((0, 21)); s.pi, s.a, s.b = R[:, :3].astype(int).T; s.area, s.n, s.d = R[:, 3], R[:, 4:7], R[:, 7]; s.flat, s.ok, s.solid, s.lamp = R[:, 8:12].astype(bool).T; s.lo, s.hi, s.mid = R[:, 12:15], R[:, 15:18], R[:, 18:21]; s.N = len(R)
        s.file, s.node, s.mat = (np.array([p[k] for p in s.prim] or [""])[s.pi] for k in ("file", "node", "mat")); s.metal = np.array([p["metal"] for p in s.prim] or [0])[s.pi]; s.fit = np.char.startswith(s.file.astype(str), "fitout"); s.poly = np.empty(s.N, object); s.dir = np.full(s.N, -1); s.dirs = []

    def tris(s, i): k = s.pi[i]; return s.prim[k]["V"], s.tri[k][s.a[i]:s.b[i]]

    def planes(s):
        """number of the direction of every planar piece (the largest piece of a direction gives its exact normal, the shell before the partitions) and its outline in the axes of that direction"""
        i = np.where(s.flat & s.solid & (s.area > 4e-4))[0]; o = i[np.lexsort((-s.area[i], s.fit[i]))]; todo = np.ones(len(o), bool); N = s.n[o]
        for a in range(len(o)):
            if not todo[a]: continue
            if s.area[o[a]] < .004: continue
            n = N[a].copy()
            if abs(n[1]) < 2e-3: n[1] = 0
            elif abs(n[1]) > .99999: n[:] = 0, np.sign(n[1]), 0
            n /= np.linalg.norm(n); m = todo & (N @ n > math.cos(math.radians(.4))); m[a] = True; q = np.sort(o[m]); todo[m] = False; u, v = frame_of(n); s.dir[q] = len(s.dirs); s.dirs.append((n, u, v)); s.poly[q] = s.outlines(q, u, v); s.d[q] = [np.mean(s.tris(x)[0][s.tris(x)[1]] @ n) for x in q]

    def outlines(s, idx, u, v):
        out = np.empty(len(idx), object); quads, qi = [], []; frame = lambda V: np.c_[V @ u, V @ v]
        for q, i in enumerate(idx):
            V, I = s.tris(i)
            if len(I) == 2:
                p, r = I.tolist(); a = [x for x in p if x not in r]; b = [x for x in r if x not in p]
                if len(a) == len(b) == 1: k = p.index(a[0]); quads.append(V[[a[0], p[(k + 1) % 3], b[0], p[(k + 2) % 3]]]); qi.append(q); continue
            T = shapely.polygons(frame(V[I.ravel()]).reshape(-1, 3, 2))
            try: g = shapely.coverage_union_all(T) if len(T) > 1 else T[0]; g = g if g.is_valid else shapely.union_all(shapely.make_valid(T))
            except shapely.errors.GEOSException: g = shapely.union_all(shapely.make_valid(T))
            out[q] = g
        if quads: g = shapely.polygons(frame(np.concatenate(quads)).reshape(-1, 4, 2)); bad = ~shapely.is_valid(g); g[bad] = shapely.buffer(g[bad], 0); out[qi] = g
        return out


# ---------------------------------------------------------------------------------------------------------------- plan
class Plan:
    """room in front of a surface; inside or outside the building"""

    @staticmethod
    def read(level):
        if not OWN: return load_json(ROOT / f"data/plan/{level}.json")           # complete in itself; STATUS has what its storeys have in common in a file of its own
        sys.path[:0] = [str(HOME / "pipeline/plan"), str(HOME / "pipeline/lib")]; import plantools as pt; return pt.load_level(level)

    def __init__(s, level):
        P = s.read(level); s.level, s.role = level, STOREYS[level]["role"]; s.layouts = {q["id"]: q.get("layout_default") or "plan" for q in load_json(ROOT / "data/offices.json") if q["level"] == level}; s.rooms = [{"id": e["id"], "kind": "shaft", "poly": e["shaft"]} for e in P.get("elevators", []) if e.get("shaft")] + [r for r in P.get("rooms", []) if len(r.get("poly") or []) > 2]; g = [Polygon(r["poly"]).buffer(0) for r in s.rooms]; s.tree = STRtree(g) if g else None
        W = {w["id"]: np.subtract(w["b"], w["a"]) for w in P.get("walls", [])}; s.doors = np.array([[*d["c"], *(W[d["wall"]] / np.linalg.norm(W[d["wall"]])), d["w"] / 2 + .02, d["h"] + .02] for d in P.get("doors", []) if d.get("wall") in W]).reshape(-1, 6)      # centre, direction, half the width, height: the leaves are not part of the models, but the light is baked with closed doors
        if not P.get("outline"): P = s.read([l["id"] for l in DRAWN if l["role"] == "office"][-1])
        s.tall, s.duct = (shapely.union_all([mitre(q, .05) for q, r in zip(g, s.rooms) if r["kind"] == k]) for k in ("stairs", "shaft")); s.inner = Polygon(P["inner"]); s.zone = shapely.union_all([Polygon(P["outline"]).buffer(0)] + [mitre(q, .05) for q, r in zip(g, s.rooms) if r["kind"] in OUTDOOR]); s.zone = closed(s.zone, NOTCH[level]) if VERSION > 3 and level in NOTCH else s.zone; s.key = json.dumps([P["outline"], P["inner"], [[r["id"], r["kind"], r["poly"]] for r in s.rooms]] + [q for q in [sorted(s.layouts.items())] if set(s.layouts.values()) - {"plan"}])

    def at(s, XY):
        out = np.full(len(XY), -1)
        if s.tree is not None: q, k = s.tree.query(shapely.points(XY), predicate="intersects"); out[q[::-1]] = k[::-1]
        return out

    def kind(s, k): return s.rooms[k]["kind"] if k >= 0 else None

    def opens(s, node): w = node.split("/"); return s.layouts.get(w[0], "plan") in w      # partitions: only the layout an office opens with has a lightmap


def xy(P): return P[:, [0, 2]] * (1, -1)


# ---------------------------------------------------------------------------------------------------------------- what can be seen?
class Air:
    """vertical lines through the model: which stretches of a line are room, which are construction"""

    def __init__(s, S, plan, more=()):
        i = np.where((S.dir >= 0) & (np.abs(S.n[:, 1]) > .35) & (S.area > .003) & ~S.fit)[0]; g = []
        for x in i: n, u, v = S.dirs[S.dir[x]]; g.append(shapely.transform(S.poly[x], lambda c: xy(c[:, :1] * u + c[:, 1:] * v + n * S.d[x])))      # outline in plan
        s.poly = np.array(g + [m[0] for m in more], object); s.n = np.array([S.dirs[S.dir[x]][0] for x in i] + [m[1] for m in more], float).reshape(-1, 3); s.d = np.r_[S.d[i], [m[2] for m in more]]; s.tree = STRtree(s.poly); s.more = len(more) > 0; s.plan, s.cut = plan, CUT.get(plan.level, 2.9); s.bar = widths(s.poly) < .35

    def open(s, XY, bars=True):
        """(point, from, to) of the stretches with air that somebody can look into"""
        k, q = STRtree(shapely.points(XY)).query(s.poly, predicate="intersects"); n = s.n[k]; z = (s.d[k] - n[:, 0] * XY[q, 0] + n[:, 2] * XY[q, 1]) / n[:, 1]; g = np.sign(n[:, 1]); o = np.lexsort((z - g * 1.5e-4, q)); q, z, g, k = q[o], z[o], g[o], k[o]      # solids that touch: the lower one ends first
        m = len(q); f = np.r_[True, q[1:] != q[:-1]] if m else np.zeros(0, bool); l = np.r_[f[1:], True] if m else f; a = np.where(~l & (g > 0))[0]; a = a[g[a + 1] < 0]; F, T, none = f & (g < 0), l & (g > 0), np.setdiff1d(np.arange(len(XY)), q)
        c, top = np.where(shapely.contains_xy(s.plan.tall, XY), math.inf, s.cut), np.where(shapely.contains_xy(s.plan.duct, XY), 3.3, math.inf); Q = np.r_[q[F], q[T], q[a], none].astype(int); A = np.r_[np.full(F.sum(), -math.inf), z[T], z[a], np.full(len(none), -math.inf)]; B = np.r_[z[F], np.full(T.sum(), math.inf), z[a + 1], np.full(len(none), math.inf)]; B = np.minimum(B, top[Q]); see = A < c[Q]
        if bars and s.plan.role == "ground":                                      # above a transom or a shelf: seen if the room beside it reaches that high
            i = np.where(np.r_[np.zeros(F.sum(), bool), s.bar[k[T]], s.bar[k[a]], np.zeros(len(none), bool)] & ~see & (B - A > .05))[0]
            for w in np.arange(8) * math.pi / 4:
                i = i[~see[i]]; P = XY[Q[i]] + .28 * np.array([math.cos(w), math.sin(w)]); j = np.where(shapely.contains_xy(s.plan.inner, P))[0]
                if len(j): u, e, f = s.open(P[j], False); m = np.minimum(f, B[i[j[u]]]) - np.maximum(e, A[i[j[u]]]) > .05; see[i[j[u[m]]]] = True
        m = see & (B - A > .05); return Q[m], A[m], B[m]

    def clip(s, g, z, up):
        """part of the level polygon g (in plan) at height z that has air in front"""
        k = s.tree.query(g, predicate="intersects"); k = k[np.abs(s.n[k, 1]) > .9999]; h = s.d[k] / s.n[k, 1]; f = np.sign(s.n[k, 1]); e = (h - z) * up; m = (e > -2e-4) & ~((np.abs(e) < 3e-4) & (f == up)); k, h, f, e = k[m], h[m], f[m], e[m]; r = np.round(e / 5e-4) * 2 + (f != up); out = []; cut = math.inf if s.plan.tall.contains(shapely.point_on_surface(g)) else s.cut
        for x in np.unique(r):                                                   # one level after the other, starting at the surface
            if g.is_empty: break
            m = r == x; b = shapely.union_all(s.poly[k[m]])
            if x % 2 and e[m].min() > .05 and min(z, h[m].min()) < cut: out.append(g.intersection(b))
            g = g.difference(b)
        return shapely.union_all(out + ([g] if up < 0 or z < cut else []))


def runs(x, w, a, b):
    """boxes of columns at x (width w) with the ranges a..b; equal neighbours become one"""
    o = np.lexsort((x, b, a)); x, a, b = x[o], a[o], b[o]; f = np.r_[True, (np.diff(x) > 1.5 * w) | (np.diff(x) < -1e-9) | (np.abs(np.diff(a)) > .004) | (np.abs(np.diff(b)) > .004)]; i = np.where(f)[0]; j = np.r_[i[1:], len(x)] - 1
    return shapely.box(x[i] - w / 2 - 1e-4, a[i], x[j] + w / 2 + 1e-4, b[i])


def look(S, air, plan):
    """S.see: 0 = nobody sees the piece, 1 = all of it, 2 = part of it; S.reg = the part that needs texels, S.vis = the part that is seen"""
    S.see = np.zeros(S.N, int); S.reg = S.poly.copy(); S.vis = np.empty(S.N, object); S.zone = shapely.contains_xy(plan.zone, *xy(S.mid + S.n * .12).T)
    if VERSION > 3 and plan.level in NOTCH: S.zone |= (S.n[:, 1] > .7) & shapely.contains_xy(mitre(plan.zone, 1.1), *xy(S.mid).T)       # copings and gravel strips on the outer edge
    on = (S.dir >= 0) & S.solid & ~S.lamp & S.zone
    if not air.more: on &= (S.n[:, 1] > -.5) | (S.mid[:, 1] > -.01)               # the underside of a slab lies in the ceiling void of the storey below
    if plan.role == "ground": on &= (S.hi[:, 1] > .005) | (S.n[:, 1] > .5)       # foundations
    # covered by something flat right in front; S.link = what shows through the slits between battens or tiles, with these; S.back = covered by something that is less than EDGE away
    S.link, S.back = [], np.zeros(S.N, bool)
    for k in np.unique(S.dir[on]):
        w = np.where(S.dir == k)[0]; G, d = S.poly[w], S.d[w]; a, b = STRtree(G).query(G, predicate="intersects"); e = d[b] - d[a]; m = (e > 4e-4) & (e < DEEP) & on[w[a]] & (S.fit[w[a]] | ~S.fit[w[b]]) & ~S.lamp[w[b]]; a, b, e = a[m], b[m], e[m]; o = np.lexsort((b, a)); a, b, e = a[o], b[o], e[o]
        i = np.where(np.r_[True, a[1:] != a[:-1]])[0] if len(a) else np.zeros(0, int)
        for x, y in zip(i, np.r_[i[1:], len(a)]):
            z = a[x]; q = e[x:y] <= NEAR; F = [closed(shapely.union_all(G[b[x:y][q]]), GAP / 2)] if q.any() else []
            if (~q).any(): F.append(opened(closed(shapely.union_all(G[b[x:y][~q]]), GAP / 2), .05))
            r = opened(G[z].difference(shapely.union_all(F)), .0012); S.reg[w[z]] = r; h = b[x:y][(e[x:y] > NEAR) & (e[x:y] <= EDGE)]
            if r.area < max(.03 * G[z].area, 1e-4): on[w[z]] = False; S.back[w[z]] = e[x:y].max() <= EDGE
            elif len(h) > 1: u = shapely.union_all(G[h]); v = closed(u, GAP / 2).intersection(G[z]).area; S.link += [(w[z], w[h])] if v - u.intersection(G[z]).area > .004 * v else []
    n = np.array([S.dirs[k][0] if k >= 0 else (0, 0, 0) for k in S.dir], float).reshape(-1, 3); idx = np.where(on)[0]; lying = np.abs(n[idx, 1]) > .35; S.room = np.full(S.N, -1); S.room[idx] = plan.at(xy(S.mid[idx] + n[idx] * .08)); B = shapely.bounds(S.reg[idx])

    # floors, ceilings, slopes: points on the surface
    def points(g, st):
        x0, y0, x1, y1 = g.bounds; st = max(st, math.sqrt((x1 - x0) * (y1 - y0) / 30000)); X, Y = np.meshgrid(x0 + (np.arange(max(1, math.ceil((x1 - x0) / st))) + .5) * st, y0 + (np.arange(max(1, math.ceil((y1 - y0) / st))) + .5) * st); shapely.prepare(g); m = shapely.contains_xy(g, X, Y); c = np.c_[X[m], Y[m]]
        return (c if len(c) else shapely.get_coordinates(shapely.point_on_surface(g))), st

    def strip(i): return plan.level in WHOLE and widths(np.array([S.reg[i]], object))[0] < WHOLE[plan.level]
    def seen(P): q, a, b = air.open(xy(P)); r = np.zeros(len(P), bool); r[q[(P[q, 1] > a) & (P[q, 1] < b)]] = True; return r
    def at(i, c): k, u, v = S.dirs[S.dir[i]]; return c[:, :1] * u + c[:, 1:] * v + k * (S.d[i] + .02)

    def patch(i, g, st):
        """seen part of the polygon g on piece i as squares"""
        c, w = points(g, st); c = c[seen(at(i, c))]; return shapely.union_all(runs(c[:, 0], w, c[:, 1] - w / 2, c[:, 1] + w / 2 + 1e-4)).intersection(g) if len(c) else Polygon()
    big = lying & (shapely.area(S.reg[idx]) > .15); i = idx[lying & ~big]; S.see[i] = seen(S.mid[i] + n[i] * .02); i = idx[big]; C = [points(S.reg[x], .24)[0] for x in i]
    if len(i):
        ok = seen(np.concatenate([at(x, c) for x, c in zip(i, C)])); st = np.r_[0, np.cumsum([len(c) for c in C])]
        for x, p, q in zip(i, st, st[1:]):
            r = ok[p:q].mean(); S.see[x] = 0 if r == 0 else 1 if r == 1 else 2
            if S.see[x] < 2: continue
            if abs(n[x, 1]) > .9999:                                             # exact, except below stairs and ramps
                up = np.sign(n[x, 1]); f = lambda c: c * (1, up); G = shapely.transform(S.reg[x], f); g = opened(air.clip(G, S.d[x] * up, up), .02); w = G.intersection(shapely.union_all(air.poly[[k for k in air.tree.query(G, predicate="intersects") if abs(air.n[k, 1]) < .9999]]))
                g = shapely.transform(g, f); g = shapely.union_all([g] + [patch(x, shapely.transform(q, f), .06) for q in polys(w) if q.area > .1])
            else: g = patch(x, S.reg[x], .09)
            S.see[x] = 0 if g.area < max(MIN_A, .015 * S.area[x]) else 1 if g.area > .985 * S.reg[x].area else 2      # slabs that only show in a slit stay without
            if S.see[x] == 2: S.vis[x] = g; S.reg[x] = S.reg[x] if strip(x) else mitre(g, .1).intersection(S.reg[x])
    # walls: vertical lines close to the surface and further away (above shelves and counters)
    t = ~lying & (S.area[idx] > 1e-3); i = idx[t]; x0, y0, x1, y1 = B[t].T; m = np.clip(np.round((x1 - x0) / .12), 1, 250).astype(int); r = np.repeat(np.arange(len(i)), m); w = (x1 - x0) / m; x = x0[r] + (np.arange(len(r)) - np.repeat(np.cumsum(m) - m, m) + .5) * w[r]
    if not len(i): return
    N, U, V = (np.array([S.dirs[k][j] for k in S.dir[i]]) for j in range(3)); Q = []; low = np.minimum(.02, .3 * (y1 - y0))
    for t in (.045, .3, .7): q, a, b = air.open(xy(U[r] * x[:, None] + V[r] * ((y0 + y1) / 2)[r][:, None] + N[r] * (S.d[i][r] + t)[:, None])); p = r[q]; z = N[p, 1] * (S.d[i][p] + t); a, b = np.maximum((a - z) / V[p, 1], y0[p]), np.minimum((b - z) / V[p, 1], y1[p]); g = b - a > low[p]; Q.append((q[g], a[g], b[g]))
    q, a, b = (np.concatenate(z) for z in zip(*Q)); mid, half = np.full(len(x), np.nan), np.zeros(len(x)); mid[q[::-1]] = (a + b)[::-1] / 2; half[q[::-1]] = (b - a)[::-1] / 2; p = r[q]; full = np.zeros(len(x)); full[q[(a < y0[p] + .012) & (b > y1[p] - .012)]] = 1; whole = np.bincount(r, full, len(i)) == m; o = np.argsort(p, kind="stable"); q, a, b, p = q[o], a[o], b[o], p[o]; st = np.searchsorted(p, np.arange(len(i) + 1))
    for z, e in enumerate(i):
        if whole[z]: S.see[e] = 1; continue
        s = slice(st[z], st[z + 1])
        if s.start == s.stop: continue
        g = shapely.union_all(runs(x[q[s]], w[z], a[s], b[s])).intersection(S.reg[e])
        if g.area > .02 * S.reg[e].area: S.see[e] = 2; S.vis[e] = g; S.reg[e] = S.reg[e] if strip(e) else mitre(g, .25).intersection(S.reg[e])
    # ... and nothing upright that faces them within a hand's breadth
    up = np.where((S.dir >= 0) & (np.abs(n[:, 1]) < .1) & (S.area > .02) & ~S.fit)[0]; b = shapely.bounds(S.poly[up]); Uu, Vu = (np.array([S.dirs[k][j] for k in S.dir[up]]).reshape(-1, 3) for j in (1, 2)); c = n[up] * S.d[up][:, None]; tree = STRtree(shapely.linestrings(np.stack([xy(c + Uu * b[:, :1]), xy(c + Uu * b[:, 2:3])], 1)))
    j = np.tile(np.arange(len(x)), 3); y = np.concatenate([mid + f * half for f in (0, -.6, .6)]); g = ~np.isnan(y) & (S.see[i[r[j]]] > 0) & ((m[r[j]] < 25) | ((j * 7919) % m[r[j]] < 24)); j, y = j[g], y[g]; g = shapely.contains_xy(S.reg[i[r[j]]], x[j], y); j, y = j[g], y[g]; p = r[j]
    P = U[p] * x[j][:, None] + V[p] * y[:, None] + N[p] * S.d[i[p]][:, None]; far = np.array([SHAFT if plan.role != "roof" and plan.kind(k) in ("shaft", None) else DEEP for k in S.room[i]])[p]; s, t = tree.query(shapely.linestrings(np.stack([xy(P + N[p] * .004), xy(P + N[p] * far[:, None])], 1)), predicate="intersects")
    f = (n[up[t]] * N[p[s]]).sum(1); g = f < -.5; s, t, f = s[g], t[g], f[g]; X = P[s] + N[p[s]] * ((S.d[up[t]] - (P[s] * n[up[t]]).sum(1)) / f)[:, None]; g = shapely.contains_xy(S.poly[up[t]], (X * Uu[t]).sum(1), (X * Vu[t]).sum(1)); hit = np.zeros(len(j)); hit[s[g]] = 1
    S.see[i[np.bincount(p, hit, len(i)) > .85 * np.maximum(1, np.bincount(p, minlength=len(i)))]] = 0


# ---------------------------------------------------------------------------------------------------------------- charts
class Chart:
    """region = everything that needs texels, vis = what is seen of it (None = all), layers = [(offset along n, polygon)] from the front to the back; all in the axes u, v"""
    round = lying = False
    turn = 0.0
    vis = n = None
    scale = (1, 1, 2)

    def __init__(s, **k): s.edges = []; s.__dict__.update(k)


def planar_charts(S, plan):
    out = []; thin = THIN.get(plan.level, MIN_W)
    for k in np.unique(S.dir[(S.see > 0) & S.ok]):
        idx = np.where((S.dir == k) & (S.see > 0) & S.ok)[0]; n, u, v = S.dirs[k]; G, d = S.reg[idx], S.d[idx]; area, W, fit, lying = shapely.area(G), widths(G), S.fit[idx], abs(n[1]) > .7; kind = [plan.kind(q) for q in S.room[idx]]
        cls = np.array([2 if n[1] < -.5 or q in HALF or q is None and w < .4 or q == "stairs" and z > 2.2 or m > .9 else 0 if q in FINE.get(plan.level, ()) else 1 for q, w, z, m in zip(kind, W, S.mid[idx, 1], S.metal[idx])])
        big = (area > .05) & (W > thin); tree = STRtree(G); U = Union(len(idx)); a, b = tree.query(G, predicate="dwithin", distance=GAP); m = (a < b) & (np.abs(d[a] - d[b]) <= NEAR) & (fit[a] == fit[b]); a, b = a[m], b[m]
        # large pieces of one class that touch; floors and ceilings only along a good part of their outline, so that rooms stay apart at their doors
        m = big[a] & big[b] & (cls[a] == cls[b]); A, B = a[m], b[m]; tile = (S.mat[idx[A]] == S.mat[idx[B]]) & (np.abs(d[A] - d[B]) < 1e-3); m = shapely.distance(G[A], G[B]) < np.where(tile, GAP / 2, .0125); A, B, tile = A[m], B[m], tile[m]
        if lying and len(A): touch = shapely.length(shapely.intersection(shapely.boundary(G[A]), mitre(G[B], .014))); m = (touch > np.minimum(.25 * np.minimum(shapely.length(G[A]), shapely.length(G[B])), 2.6)) | tile & (np.minimum(shapely.area(G[A]), shapely.area(G[B])) < 1.5); A, B = A[m], B[m]
        for p, q in zip(A, B): U.join(p, q)
        pos = {int(x): j for j, x in enumerate(idx)}
        for x, f in S.link:
            for y in f if int(x) in pos else (): U.join(pos[int(x)], pos.get(int(y), pos[int(x)]) if VERSION < 4 or S.fit[x] == S.fit[y] else pos[int(x)])
        # small ones (joints, skirting, battens, frames) go to the large neighbour they share most with, the rest among themselves
        m = big[a] != big[b]; A, B = np.where(big[a], a, b)[m], np.where(big[a], b, a)[m]; host = np.full(len(idx), -1)
        if len(A): near = shapely.area(shapely.intersection(mitre(G[B], .02), G[A])); o = np.lexsort((A, -near, B)); f = np.r_[True, B[o][1:] != B[o][:-1]]; host[B[o][f]] = A[o][f]
        for q in np.where(host >= 0)[0]: U.join(host[q], q)
        m = ~big[a] & ~big[b] & (host[a] < 0) & (host[b] < 0)
        for p, q in zip(a[m], b[m]): U.join(p, q)
        root = np.array([U.find(i) for i in range(len(idx))])
        for r in np.unique(root):
            w = np.where(root == r)[0]; g = closed(shapely.union_all(G[w]), GAP / 2)
            if g.area < MIN_A or opened(g, thin / 2 - .0005).area < max(MIN_A, .25 * g.area): continue
            main = w[np.argmax(area[w])]; i = idx[w]; c = Chart(S=S, n=n, u=u, v=v, pieces=i, region=g, cls=2 if min(S.lo[x][1] for x in i) > 2.2 or opened(g, .06).area < .3 * g.area else int(cls[main]), room=int(S.room[idx[main]]), lying=lying, main=int(idx[main]), turn=turn_of(g) if lying else 0.0); o = np.round(d[w] / 5e-4).astype(int)
            c.layers = [(float(np.mean(d[w][o == x])), shapely.union_all(G[w][o == x])) for x in np.unique(o)[::-1]]; ab = np.concatenate([(lambda V, I: np.c_[V[I.ravel()] @ u, V[I.ravel()] @ v])(*S.tris(x)) for x in i]); ab = turned(ab, -c.turn); c.ext = (*ab.min(0), *ab.max(0))
            if (S.see[i] == 2).any(): c.vis = closed(shapely.union_all([S.vis[x] if S.see[x] == 2 else S.reg[x] for x in i]), GAP / 2)
            out.append(c)
    return out


def round_charts(S, air, plan):
    """upright curved surfaces rolled out: one flat face per facet"""
    out = {}
    for i in np.where(~S.flat & S.ok & (S.area > .25) & shapely.contains_xy(plan.zone, *xy(S.mid).T))[0]:
        V, I = S.tris(i); N = np.cross(V[I[:, 1]] - V[I[:, 0]], V[I[:, 2]] - V[I[:, 0]]); N /= np.maximum(np.linalg.norm(N, axis=1), 1e-12)[:, None]; r = S.hi[i] - S.lo[i]
        if np.abs(N[:, 1]).max() > .02 or max(r[0], r[2]) < .16: continue
        # walk over the triangles, u grows along the horizontal distance to the right as seen from the front
        near = defaultdict(list); U = {int(I[0, 0]): 0.0}; todo, seen, bad = [0], {0}, False; E = np.cross(UP, N)
        for t, q in enumerate(I):
            for x in q: near[int(x)].append(t)
        while todo:
            t = todo.pop(0); q = [int(x) for x in I[t]]; x0 = next(x for x in q if x in U)
            for x in q:
                w = U[x0] + float((V[x] - V[x0]) @ E[t]); bad |= abs(U.setdefault(x, w) - w) > 2e-3
                for y in near[x]:
                    if y not in seen: seen.add(y); todo.append(y)
        if bad or len(seen) < len(I): continue
        u0 = min(U.values()); ring = np.round(N, 3) + 0.0; key = (tuple(np.round(S.lo[i][[0, 2]], 2)), tuple(np.round(r[[0, 2]], 2)), len(np.unique(ring, axis=0))); c = out.get(key)
        if c is None: k = int(plan.at(xy((V[I[0]].mean(0) + N[0] * .1)[None]))[0]); c = out[key] = Chart(S=S, pieces=[], cls=2 if plan.kind(k) in HALF else 0 if plan.kind(k) in FINE.get(plan.level, ()) else 1, room=k, main=int(i), roll={}, facets={}, round=True)
        c.pieces.append(int(i)); c.roll[int(i)] = {x: w - u0 for x, w in U.items()}
        for n in np.unique(ring, axis=0):
            t = np.where((ring == n).all(1))[0]; g = shapely.union_all(shapely.polygons(np.array([[(U[int(q)] - u0, V[q][1]) for q in I[x]] for x in t]))); c.facets.setdefault(tuple(n), dict(n=N[t[0]], x=V[I[t[0]][0]], u=U[int(I[t[0]][0])] - u0, g=[]))["g"].append(g)
    for c in out.values():
        for f in c.facets.values(): f["g"] = shapely.union_all(f["g"]); f["e"] = np.cross(UP, f["n"])
        c.pieces = np.array(c.pieces); c.region = closed(shapely.union_all([f["g"] for f in c.facets.values()]), GAP / 2); c.ext = c.region.bounds; y0, w, y1 = c.ext[1:]; B = []
        for f in c.facets.values(): a, _, b, _ = f["g"].bounds; q, lo, hi = air.open(xy((f["x"] + f["e"] * ((a + b) / 2 - f["u"]) + f["n"] * .06)[None])); B += [shapely.box(a, max(p, y0), b, min(q, y1)) for p, q in zip(lo, hi) if min(q, y1) > max(p, y0)]
        g = shapely.union_all(B); c.vis = closed(g, GAP / 2) if g.area < .995 * c.region.area else None; o = sorted(c.facets.values(), key=lambda f: f["g"].centroid.x); a, b = o[0], o[-1]; c.ring = np.linalg.norm((a["x"] - a["e"] * a["u"] - b["x"] - b["e"] * (w - b["u"])) * (1, 0, 1)) < .004
    return [c for c in out.values() if c.vis is None or c.vis.area > .05]


def edges(S, charts, strict, apart):
    """narrow faces beside a chart (bevels, board edges, top of the skirting) and what lies close behind it take its texels; of a new building also bevels in the joint of a wall corner, which count as not seen"""
    used = np.zeros(S.N, bool)
    for c in charts: used[c.pieces] = True
    rest = np.where(S.flat & S.ok & ~used & (((S.dir < 0) | (S.see > 0) | (not OWN)) & (S.area / np.maximum((S.hi - S.lo).max(1), 1e-6) < EDGE + .01) | S.back))[0]; by = defaultdict(list)
    for k, c in enumerate(charts):
        if not c.round: by[int(S.dir[c.main]), apart and bool(S.fit[c.main])].append(k)
    if not len(rest): return
    whole = shapely.convex_hull if strict else lambda g: g                        # also between its corners
    T = [S.tris(i) for i in rest]; VV = np.concatenate([V[I.ravel()] for V, I in T]); m = np.array([I.size for _, I in T]); st = np.r_[0, np.cumsum(m)][:-1]; own = np.repeat(np.arange(len(rest)), m); best = np.full(len(rest), 1.7); who = np.full(len(rest), -1)
    for (k, _), ks in by.items():
        n, u, v = S.dirs[k]; h = VV @ n; h0, h1 = np.minimum.reduceat(h, st), np.maximum.reduceat(h, st); P = np.c_[VV @ u, VV @ v]; q, t = STRtree([charts[x].region for x in ks]).query(shapely.points(np.c_[S.mid[rest] @ u, S.mid[rest] @ v]), predicate="dwithin", distance=.012); lo, hi, fit = (np.array(z) for z in zip(*[(charts[x].layers[-1][0], charts[x].layers[0][0], S.fit[charts[x].main]) for x in ks]))
        m = (h0[q] > lo[t] - EDGE) & (h1[q] < hi[t] + EDGE) & (fit[t] == S.fit[rest[q]]); q, t = q[m], t[m]
        if not len(q): continue
        near = np.array([mitre(charts[x].region, .03 if OWN else .065) for x in ks], object); shapely.prepare(near); m = shapely.covers(near[t], whole(shapely.multipoints(shapely.points(P), indices=own))[q]); q, t = q[m], t[m]      # all of it, else the light of other charts would show
        for a, b, w in zip(q, t, 1 - S.n[rest[q]] @ n + np.abs((h0 + h1)[q] / 2 - hi[t]) * 4):
            if w < best[a] - 1e-9: best[a], who[a] = w, ks[b]
    for a in np.where(who >= 0)[0]: charts[who[a]].edges.append(int(rest[a]))


# ---------------------------------------------------------------------------------------------------------------- place on the texel grid
def turn_of(g):
    """direction of the longest walls of a floor or ceiling, modulo 90 degrees; the building axes unless a slanted facade clearly rules"""
    e = np.concatenate([np.diff(np.array(r.coords), axis=0) for p in polys(g) for r in [p.exterior, *p.interiors]] or [np.zeros((1, 2))]); l = np.hypot(*e.T); a = np.degrees(np.arctan2(e[:, 1], e[:, 0])) % 90; near = lambda w: np.abs((a - w + 45) % 90 - 45) < .5
    w = max(a[np.argsort(-l, kind="stable")[:6]], key=lambda w: l[near(w)].sum())
    if min(w, 90 - w) < .5 or l[near(w)].sum() < 1.6 * l[near(0)].sum(): return 0.0
    w = a[np.argmax(np.where(near(w), l, 0))]; return float(w if w < 45 else w - 90)


def turned(ab, deg):
    if not deg: return ab
    w = math.radians(deg); return np.c_[ab[:, 0] * math.cos(w) - ab[:, 1] * math.sin(w), ab[:, 0] * math.sin(w) + ab[:, 1] * math.cos(w)]


def grid(c, rho):
    """scale and origin of a chart (atlas texel = (a - a0) / ru + 2.5 inside its block); returns its cells as a mask"""
    r = rho * c.scale[c.cls]; g = rotate(c.region, -c.turn, origin=(0, 0)) if c.turn else c.region; x0, y0, x1, y1 = g.bounds; foot = not c.lying and abs(y0) < .1 and (c.round or abs(c.n[1]) < .1)      # walls: the floor line lies on a texel centre

    def axis(w): k = max(1, round(w / r)); return w / k if abs(w / k / r - 1) <= SNAP else r
    c.ru, c.rv = axis(x1 - x0), r if foot and y1 > 2.8 else axis(y1 - y0); c.a0, c.b0 = x0, 0.0 if foot and y0 > -.51 * r else y0; nx, ny = math.ceil(((x1 - c.a0) / c.ru + 4.5 - 1e-6) / CELL), math.ceil(((y1 - c.b0) / c.rv + 4.5 - 1e-6) / CELL)
    if g.area > .998 * (x1 - x0) * (y1 - y0): return np.ones((ny, nx), bool)
    B = fill(polys(mitre(g, .25 * r)), lambda V: ((V[:, 0] - c.a0) / c.ru + 2.5, (V[:, 1] - c.b0) / c.rv + 2.5), nx * CELL + 4, ny * CELL + 4, 2); H = np.pad(B.reshape(B.shape[0] // 4, 4, B.shape[1] // 4, 4).any((1, 3)), 1); M = np.zeros((ny, nx), bool)      # half cells
    for i in range(4):
        for j in range(4): M |= H[i:i + 2 * ny:2, j:j + 2 * nx:2][:ny, :nx]      # every cell whose value filtering at 512 can reach
    return M


def fill(parts, to, w, h, k):
    """rasterises polygons: True where the centre of a sample (k per texel and axis) is inside; w, h in texels"""
    W, H = w * k, h * k; out = np.zeros((H, W), bool); up = lambda q, n: np.clip(np.ceil(q - 1e-7).astype(int), 0, n)
    for r in (r for p in parts for r in [p.exterior, *p.interiors]):
        x, y = (q * k - .5 for q in to(np.asarray(r.coords))); x0, x1, y0, y1 = up(x.min(), W), up(x.max(), W), up(y.min(), H), up(y.max(), H)
        if x1 <= x0 or y1 <= y0: continue
        if len(x) == 5 and np.minimum(np.abs(np.diff(x)), np.abs(np.diff(y))).max() < 1e-6: out[y0:y1, x0:x1] ^= True; continue
        a, b = up(np.minimum(y[:-1], y[1:]), H), up(np.maximum(y[:-1], y[1:]), H); n = b - a; e = np.repeat(np.arange(len(n)), n); j = np.arange(n.sum()) - np.repeat(np.cumsum(n) - n, n) + a[e]; c = x[e] + (j - y[e]) / (y[e + 1] - y[e]) * (x[e + 1] - x[e])
        T = np.zeros((y1 - y0, x1 - x0 + 1), np.uint8); np.add.at(T.ravel(), (j - y0) * T.shape[1] + np.clip(np.ceil(c - 1e-7).astype(int), x0, x1) - x0, 1); out[y0:y1, x0:x1] ^= (np.bitwise_xor.accumulate(T, 1)[:, :-1] & 1) > 0      # every crossing flips what follows
    return out


def rects(M):
    """cover of a mask by rectangles (y, x, h, w), None if it takes too many"""
    if M.all(): return [(0, 0, *M.shape)]
    out = []; L = M.copy(); H, W = M.shape
    while L.any():
        y, x = divmod(int(np.argmax(L)), W); w = h = 1
        while x + w < W and M[y, x + w]: w += 1
        while y + h < H and M[y + h, x:x + w].all(): h += 1
        while x > 0 and M[y:y + h, x - 1].all(): x -= 1; w += 1
        out.append((y, x, h, w)); L[y:y + h, x:x + w] = False
        if len(out) > 40: return None
    return out


class Sheet:
    """free cells of the atlas"""

    def __init__(s): s.n = SIZE // CELL; s.free = np.ones((s.n, s.n), np.uint8); s.free[0, 0] = s.free[-1, -1] = 0       # uv (0, 0) and (1, 1) mean "no lightmap" elsewhere

    def place(s, M, lim):
        """lowest, then leftmost position (y, x) within lim = (y0, x0, y1, x1), or None"""
        h, w = M.shape; y0, x0, y1, x1 = max(0, lim[0]), max(0, lim[1]), min(s.n - h, lim[2]), min(s.n - w, lim[3])
        if y1 < y0 or x1 < x0: return None
        R = rects(M); ok = None
        if R is None: ok = (np.fft.irfft2(np.fft.rfft2(1.0 - s.free, (s.n * 2, s.n * 2)) * np.conj(np.fft.rfft2(M.astype(float), (s.n * 2, s.n * 2))))[y0:y1 + 1, x0:x1 + 1] < .5).astype(np.uint8)
        else:
            for y, x, a, b in R:
                e = cv2.erode(s.free, np.ones((a, b), np.uint8), anchor=(0, 0), borderType=cv2.BORDER_CONSTANT, borderValue=0)[y + y0:y + y1 + 1, x + x0:x + x1 + 1]; ok = e if ok is None else ok & e
                if not ok.any(): return None
        k = int(np.argmax(ok))
        if not ok.flat[k]: return None
        y, x = divmod(k, ok.shape[1]); y, x = y + y0, x + x0; s.free[y:y + h, x:x + w] &= ~M; return y, x


def pack(charts, n, sheet=None, rows=SIZE // CELL):
    """places all charts with n texels per 2.95 m in the lower rows of the sheet; None if they do not fit"""
    s = Sheet()
    if sheet is not None: s.free &= sheet.free
    top = s.free[rows:].copy(); s.free[rows:] = 0
    M = [grid(c, CEIL / n) for c in charts]
    if sum(int(m.sum()) for m in M) > s.free.sum(): return None
    for i in sorted(range(len(charts)), key=lambda i: (min(M[i].shape) <= 40, -M[i].shape[0], -M[i].shape[1], i)):
        c = charts[i]; a0, b0, a1, b1 = c.ext; low = [((q - o) / r + 2.5) / CELL for q, o, r in ((b0, c.b0, c.rv), (a0, c.a0, c.ru))]; high = [(SIZE * .9998 - (q - o) / r - 2.5) / CELL for q, o, r in ((b1, c.b0, c.rv), (a1, c.a0, c.ru))]      # hidden parts may lie over other charts, but not beside the map
        p = s.place(M[i], [math.ceil(-q) for q in low] + [math.floor(q) for q in high])
        if p is None: return None
        c.cell, c.mask = p, M[i]
    s.free[rows:] = top; return s


def best_pack(charts, finest, sheet=None, rows=SIZE // CELL):
    """the finest density that fits"""
    lo, hi = 8, finest + 1; free = int((sheet or Sheet()).free[:rows].sum())
    while hi - lo > 1: m = (lo + hi) // 2; lo, hi = (m, hi) if sum(int(grid(c, CEIL / m).sum()) for c in charts) < .99 * free else (lo, m)      # by area first
    for n in range(lo, 7, -1):
        s = pack(charts, n, sheet, rows)
        if s is not None: return n, s
    raise SystemExit("the charts do not fit")


# ---------------------------------------------------------------------------------------------------------------- output
def texel(c, ab):
    """plane coordinates -> atlas texels"""
    ab = turned(ab, -c.turn); return np.c_[(ab[:, 0] - c.a0) / c.ru + 2.5 + c.cell[1] * CELL, (ab[:, 1] - c.b0) / c.rv + 2.5 + c.cell[0] * CELL]


def face_frame(c, d=0.0, f=None):
    """o, u, v, n: position of the atlas point (s, t)"""
    s0, t0 = 2.5 + c.cell[1] * CELL, 2.5 + c.cell[0] * CELL
    if f: U, V, n = f["e"], UP, f["n"]; o = f["x"] - U * f["u"] - V * f["x"][1]
    else: w = math.radians(c.turn); U, V, n = c.u * math.cos(w) + c.v * math.sin(w), c.v * math.cos(w) - c.u * math.sin(w), c.n; o = n * d
    return o + U * (c.a0 - c.ru * s0) + V * (c.b0 - c.rv * t0), U * c.ru, V * c.rv, n


def rasterise(charts):
    F, C, faces, clash = np.zeros((SIZE, SIZE), np.uint16), np.zeros((SIZE, SIZE), np.uint16), [], 0
    for ci, c in enumerate(charts):
        ny, nx = c.mask.shape; y, x = c.cell[0] * CELL, c.cell[1] * CELL; w, h = nx * CELL, ny * CELL; f0 = len(faces); loc = np.zeros((h, w), np.uint16); to = lambda V: (lambda q: (q[:, 0] - x, q[:, 1] - y))(texel(c, V)); inside = np.kron(c.mask, np.ones((CELL, CELL), bool))
        L = [(face_frame(c, f=f), f["g"]) for f in c.facets.values()] if c.round else [(face_frame(c, d), closed(g, GAP / 2)) for d, g in c.layers[::-1]]; cov = fill(polys(c.region), to, w, h, 4)
        for fr, g in L: faces.append([ci, *np.concatenate(fr)]); loc[fill(polys(g), to, w, h, 4).reshape(h, 4, w, 4).any((1, 3)) if len(L) > 1 else slice(None)] = len(faces)
        if c.vis is not None: cov &= fill(polys(c.vis), to, w, h, 4)
        if not loc.any(): loc[:] = f0 + 1 + int(np.argmax([g.area for _, g in L]))
        elif not loc.all(): near = cv2.distanceTransformWithLabels((loc == 0).astype(np.uint8), cv2.DIST_L2, 5, labelType=cv2.DIST_LABEL_PIXEL)[1]; val = np.zeros(near.max() + 1, np.uint16); val[near[loc > 0]] = loc[loc > 0]; loc = val[near]
        bits = (cov.reshape(h, 4, w, 4).transpose(0, 2, 1, 3).reshape(h, w, 16) * (1 << np.arange(16))).sum(2).astype(np.uint16); q = F[y:y + h, x:x + w]; clash += int((q[inside] > 0).sum()); q[inside] = loc[inside]; C[y:y + h, x:x + w][inside] = bits[inside]; c.faces = (f0, len(faces))
    if clash: raise SystemExit(f"{clash} texels belong to two charts")
    if len(faces) > 65000: raise SystemExit(f"{len(faces)} faces are too many for 16 bit")
    return F, C, faces


def coordinates(charts):
    """uv1 of every primitive that takes part: {(file, mesh, primitive): [n, 2]}"""
    UV = {}

    def of(S, i):
        p = S.prim[S.pi[i]]; k = (p["file"], p["mesh"], p["k"])
        if k not in UV: UV[k] = np.ones((len(p["V"]), 2))
        return UV[k]
    for c in charts:
        S = c.S; y, x = c.cell[0] * CELL, c.cell[1] * CELL; h, w = c.mask.shape
        for i in c.pieces: V, I = S.tris(i); q = I.ravel(); of(S, i)[q] = texel(c, np.c_[[c.roll[int(i)][int(k)] for k in q], V[q, 1]] if c.round else np.c_[V[q] @ c.u, V[q] @ c.v]) / SIZE
        for i in c.edges: V, I = S.tris(i); q = I.ravel(); of(S, i)[q] = np.clip(texel(c, np.c_[V[q] @ c.u, V[q] @ c.v]), (x + 1, y + 1), (x + w * CELL - 1, y + h * CELL - 1)) / SIZE
    return UV


def blocked(S, P, Q):
    """does something, glass too, cross the straight way from P to Q?"""
    b, a = STRtree(shapely.box(*np.minimum(P, Q)[:, [0, 2]].T, *np.maximum(P, Q)[:, [0, 2]].T)).query(shapely.box(*S.lo[:, [0, 2]].T, *S.hi[:, [0, 2]].T))
    m = (S.lo[b, 1] <= np.maximum(P, Q)[a, 1]) & (S.hi[b, 1] >= np.minimum(P, Q)[a, 1]); a, b = a[m], b[m]; st = np.r_[np.flatnonzero(np.r_[True, b[1:] != b[:-1]]), len(b)] if len(b) else [0]; out = np.zeros(len(P), bool)
    for x, y in zip(st, st[1:]):
        V, I = S.tris(b[x]); A = V[I[:, 0]]; e, f = V[I[:, 1]] - A, V[I[:, 2]] - A; k = a[x:y]; d = (Q - P)[k][:, None]; h = np.cross(d, f[None]); g = (e * h).sum(2); g = np.where(np.abs(g) < 1e-12, np.inf, g)
        s = P[k][:, None] - A; c = np.cross(s, e[None]); u, v, r = (s * h).sum(2) / g, (d * c).sum(2) / g, (f * c).sum(2) / g; out[k] |= ((u > -1e-6) & (v > -1e-6) & (u + v < 1 + 1e-6) & (r > 0) & (r < 1)).any(1)
    return out


def shut(doors, P, Q):
    """does the way from P to Q cross a door leaf (4 cm thick)?"""
    d = doors[None]; along, over = ([(xy(X)[:, None, 0] - d[..., 0]) * a + (xy(X)[:, None, 1] - d[..., 1]) * b for X in (P, Q)] for a, b in ((d[..., 2], d[..., 3]), (-d[..., 3], d[..., 2])))
    return ((np.minimum(*over) < .02) & (np.maximum(*over) > -.02) & (np.abs(over[0] - over[1]) > .02) & (np.abs(along[0] + along[1]) / 2 < d[..., 4]) & ((P + Q)[:, None, 1] / 2 < d[..., 5])).any(1)


def seams(charts, doors):
    """lines where two charts meet on what looks like one surface (change of density, flush joints up to 15 mm apart in depth, end of a room) and where a column closes: the light has to be the
    same on both sides. No line where a wall, a pane or a closed door stands between them. Second list: shell and partition, for maps that contain both"""
    lines, rings = [], []; by = defaultdict(list)
    for i, c in enumerate(charts):
        if not c.round: by[id(c.S), int(c.S.dir[c.main])].append(i)
        elif c.ring: _, y0, w, y1 = (c.vis or c.region).bounds; w = c.region.bounds[2]; rings.append([i, i, *texel(c, np.array([[0, y0], [0, y1], [w, y0], [w, y1]])).ravel()])
    for ks in by.values():
        G = np.array([charts[k].vis or charts[k].region for k in ks], object); a, b = STRtree(G).query(G, predicate="dwithin", distance=.012); m = a < b
        for i, j in zip(a[m], b[m]):
            A, B = charts[ks[i]], charts[ks[j]]
            if min(abs(p - q) for p, _ in A.layers for q, _ in B.layers) > NEAR: continue
            g = shapely.intersection(shapely.boundary(G[i]), mitre(G[j], .013)); g = shapely.simplify(shapely.line_merge(g) if g.geom_type == "MultiLineString" else g, .003)
            for l in getattr(g, "geoms", [g]):
                P = np.array(l.coords) if l.geom_type == "LineString" else []
                for p, q in zip(P, P[1:]):
                    x = shapely.points((p + q) / 2); da, db = ([d for d, f in c.layers if f.distance(x) < .014] for c in (A, B)); r = np.hypot(*(q - p))
                    if r < .15 or not da or not db or min(abs(s - t) for s in da for t in db) > NEAR: continue
                    n = max(1, round(r / .25)); w = np.array([p[1] - q[1], q[0] - p[0]]) / r; reach = 2 * max(A.ru, A.rv, B.ru, B.rv); k = np.arange(n); X = p + (q - p) * ((k + .5) / n)[:, None]; w = -w if shapely.distance(G[i], shapely.points(X[n // 2] + w * .03)) < shapely.distance(G[i], shapely.points(X[n // 2] - w * .03)) else w
                    far = [np.select([shapely.dwithin(H, shapely.points(X + s * w * reach * f), .01) for f in (1, .5, .25)], [reach, reach / 2, reach / 4], .02) for H, s in ((G[i], -1), (G[j], 1))]      # as far as the first texels of a map with 1024 texels reach
                    lines.append((ks[i], ks[j], p, q, n, X - w * far[0][:, None], X + w * far[1][:, None], max(da + db)))
    if lines:
        P, Q = [], []; all_ = {id(c.S): c.S for c in charts}.values()
        for i, j, p, q, n, a, b, d in lines:
            n, u, v = charts[i].S.dirs[int(charts[i].S.dir[charts[i].main])]
            for h in (.03, .12): P.append(a[:, :1] * u + a[:, 1:] * v + n * (d + h)); Q.append(b[:, :1] * u + b[:, 1:] * v + n * (d + h))
        P, Q = np.concatenate(P), np.concatenate(Q); bad = np.any([blocked(S, P, Q) for S in all_] + [shut(doors, P, Q)], 0); at = 0
    out, more = [], []
    for i, j, p, q, n, *_ in lines:
        ok = ~(bad[at:at + n] | bad[at + n:at + 2 * n]); at += 2 * n; f = np.flatnonzero(np.diff(np.r_[False, ok, False])); A, B = charts[i], charts[j]
        for x, y in zip(f[::2], f[1::2]): e = p + (q - p) * np.array([[x / n], [y / n]]); (out if A.S.fit[A.main] == B.S.fit[B.main] else more).append([i, j, *texel(A, e).ravel(), *texel(B, e).ravel()])
    return out + rings, more


# ---------------------------------------------------------------------------------------------------------------- levels
def load(S, G, name, part, src, dy, plan=None):
    if not src.get(name): return
    g = G[name] = Glb(src[name])
    for nd in g.j["nodes"]:
        w = nd["name"].split("/")
        if "mesh" not in nd or (nd.get("extras") or {}).get("rt") == "proxy" or part == "fitout" and not plan.opens(nd["name"]) or part not in ("*", "fitout", "typ") and w[0] != part: continue
        for k, q in enumerate(g.j["meshes"][nd["mesh"]]["primitives"]): S.add(name, g, nd["name"], nd["mesh"], k, q, dy)


def charts_of(S, plan, more=()):
    S.finish(); S.planes(); air = Air(S, plan, more); look(S, air, plan); c = planar_charts(S, plan) + round_charts(S, air, plan); edges(S, c, plan.level in WHOLE, VERSION > 3 or plan.level in APART); return c


def share(S, charts):
    """visible opaque surface with and without lightmap in m2; tubes and tiny parts count as visible"""
    has = np.zeros(S.N, bool)
    for c in charts: has[c.pieces] = True; has[c.edges] = True
    a = np.array([S.area[i] if S.dir[i] < 0 else 0 if not S.see[i] else (S.vis[i] if S.see[i] == 2 else S.reg[i]).area for i in range(S.N)]); return float(a[has].sum()), float(a[~has & S.zone & S.solid & ~S.lamp].sum())


def inputs(plan, mats, models):
    """fingerprint of everything besides the geometry: plan and those materials that occur in the models (their JSON parts)"""
    use = {q["name"] for j in models for q in j.get("materials", [])}; m = [(k, bool(d.get("emit")), sorted(set(d.get("flags") or []) & {"glass", "foliage"}), (d.get("metal") or 0) > .9) for k, d in sorted(mats.items()) if k in use]; return sha(json.dumps([VERSION, SIZE, m]).encode(), plan.key.encode())


def compute(job):
    """everything about one level except writing"""
    level, src = job; t0 = time.time(); lv = STOREYS[level]; mats = load_json(ROOT / "data/materials.json"); plan = Plan(level); dy = lv["ffl"] if lv["role"] == "roof" else 0; G = {}; S, T = Pieces(mats), Pieces(mats); typ, sheet, classes, done = [], None, {}, []
    high = lambda f: 0 if f.startswith("bld_facade_") else dy                                      # the models of a roof count their heights from the ground, but not a facade that stands on it
    for name, part in FILES[level]: load(T if part == "typ" else S, G, name, part, src, high(name), plan)
    if T.prim:
        ref = Plan(alike(lv)[-1]); lid = ref.inner if OWN else ref.inner.difference(shapely.union_all([Plan(q).tall for q in alike(lv)]))      # stairs at the front: no ceiling, the wall is seen up to the next storey
        typ = charts_of(T, ref, [(ref.inner, (0, 1, 0), 0), *[(q, (0, -1, 0), -(CEIL + .17)) for q in ([lid] if OWN else polys(lid))]]); k = next(k for k in range(TYP_N, 0, -4) if (sheet := pack(typ, k)) is not None); classes = {"facade": CEIL / k, "facade_half": 2 * CEIL / k}; done.append(share(T, typ))      # floor and ceiling of an office behind the glass
        for c in typ: c.name = "facade"
    charts = charts_of(S, plan); done.append(share(S, charts)); t1 = time.time(); scale = SCALE.get(level, (1, 1, 2))
    for c in charts: c.scale, c.name = scale, "fitout" if S.fit[c.main] else ""
    fit = [c for c in charts if c.name]; shell = [c for c in charts if not c.name]; n, sheet = best_pack(shell, FINEST.get(level, 74), sheet, round(SIZE / CELL * (SHELL if any(p == "fitout" for _, p in FILES[level]) else 1))); classes = {**{CLASSES[k]: CEIL / n * scale[k] for k in sorted({c.cls for c in shell})}, **classes}
    if fit: n = best_pack(fit, n, sheet)[0]; classes.update(fitout=CEIL / n, fitout_half=2 * CEIL / n)
    t2 = time.time()
    charts = sorted(typ + charts, key=lambda c: c.cell); F, C, faces = rasterise(charts); UV = coordinates(charts); names = [f for f, _ in FILES[level] if f in G]; X = []
    for i, c in enumerate(charts):
        y, x = c.cell; h, w = c.mask.shape; kind = "round" if c.round else "floor" if c.n[1] > .7 else "ceiling" if c.n[1] < -.7 else "slope" if abs(c.n[1]) > .1 else "wall"
        X.append({"id": i, "kind": kind, "class": c.name + "_half" * (c.cls == 2) if c.name else CLASSES[c.cls], "file": names.index(c.S.file[c.main]), "nodes": sorted({str(c.S.node[q]) for q in c.pieces}), "room": (ref if c.S is T else plan).rooms[c.room]["id"] if c.room >= 0 else None, "box": [x * CELL, y * CELL, (x + w) * CELL, (y + h) * CELL], "area": round(c.region.area, 3), "faces": list(c.faces)})
    for f in faces: f[2] += high(names[X[int(f[0])]["file"]])
    rank = {f: {m: i for i, m in enumerate(sorted({q["mesh"] for q in g.j["nodes"] if "mesh" in q and plan.opens(q["name"])}))} for f, g in G.items() if f.startswith("fitout")}

    def ident(f):
        """changes with the coordinates of this level in the file and with the position of its charts, not with colours; other layouts in a file with partitions do not matter"""
        return sha(*[repr(k).encode() + v for k, v in sorted(((rank[f][k[1]] if f in rank else k[1], k[2]), v.astype("<f4").tobytes()) for k, v in UV.items() if k[0] == f)], (np.round([q[1:] for c in charts if c.S.file[c.main] == f for q in faces[slice(*c.faces)]], 3) + 0.0).tobytes())[:8]
    a, b = (sum(q) for q in zip(*done)); J = {"schema": "status-atlas/1", "version": VERSION, "level": level, "size": SIZE, "low": SIZE // CELL, "cell": CELL, "ffl": lv["ffl"], "inputs": inputs(plan, mats, [g.j for g in G.values()]), "coverage": round(a / (a + b), 4), "classes": {k: round(v, 5) for k, v in classes.items()},
        "files": [{"glb": f"{GEO}{f}.glb", "id": ident(f), "base": G[f].base, "nodes": sorted({q["node"] for q in S.prim + T.prim if q["file"] == f}), "at": lv["ffl"] - high(f), "variant": "A" if f.startswith("fitout") else None} for f in names],
        "charts": X, "faces": [[f[0], *[round(float(q), 6) for q in f[1:]]] for f in faces], **{k: [[a, b, *[round(float(q), 3) for q in s]] for a, b, *s in v] for k, v in zip(("seams", "joints"), seams(charts, plan.doors))}}
    well = [r["id"] for r in plan.rooms if r["kind"] == "stairs" and not r["id"].endswith("-stairs")]
    if well: J["stairs"] = well                                                  # the baker knows stairwells by their name, others have to be told
    return dict(level=level, J=J, F=F, C=C, UV=UV, note=f"{level}: {len(charts)} charts, {len(faces)} faces, {len(J['seams'])} seams, {', '.join(f'{k} {100 * v:.1f}' for k, v in classes.items())} cm per texel, {100 * J['coverage']:.1f} % of the visible surface, map {100 * (F > 0).mean():.0f} % used, {100 * (C > 0).mean():.0f} % lit  ({t1 - t0:.1f} + {t2 - t1:.1f} + {time.time() - t2:.1f} s)")


def dump(J):
    """one line per chart, face and seam"""
    rows = lambda k: "[\n" + ",\n".join(json.dumps(q, separators=(",", ":")) for q in J[k]) + "\n]"; big = ("charts", "faces", "seams", "joints"); return (json.dumps({k: v for k, v in J.items() if k not in big})[:-1] + "".join(f', "{k}": {rows(k)}' for k in big) + "}\n").encode()


def child(job, pipe):
    """one level in a process of its own, which ends when its parent ends, whatever the reason"""
    up = os.getppid(); signal.signal(signal.SIGTERM, signal.SIG_DFL)

    def watch():
        while os.getppid() == up: time.sleep(1)
        os._exit(1)
    threading.Thread(target=watch, daemon=True).start(); pipe.send(attempt(job)); pipe.close()


def results(jobs, n):
    """(job, result) as they come, n processes at a time; a process that dies gives an error, not a standstill"""
    if min(n, len(jobs)) < 2: yield from ((j, attempt(j)) for j in jobs); return
    c, todo, run = get_context("fork"), list(jobs), {}
    try:
        while todo or run:
            while todo and len(run) < n: a, b = c.Pipe(False); p = c.Process(target=child, args=(todo[0], b), daemon=True); p.start(); b.close(); run[a] = todo.pop(0), p
            for a in wait(list(run)):
                j, p = run.pop(a)
                try: r = a.recv()
                except EOFError: r = dict(level=j[0], error="its process was killed", again=True)
                a.close(); p.join(); yield j, r
    finally:
        for _, p in run.values(): p.terminate()


def stamp(src): return {n: (p.stat().st_mtime_ns, p.stat().st_size) for n, p in src.items()}


def attempt(job):
    """one level: the result of compute(), or in "error" why there is none"""
    global VERSION; level, src, VERSION = job; job = level, src
    try: was = stamp(src)
    except OSError as e: return dict(level=level, error=str(e), again=True)
    try: return dict(compute(job), was=was)
    except (Exception, SystemExit) as e: time.sleep(1); return dict(level=level, error=f"{type(e).__name__}: {e}" if not isinstance(e, SystemExit) else str(e), again=any(not p.exists() for p in src.values()) or stamp(src) != was)      # a model that is just being written


def locked(path, note=None):
    """an open file that nobody else can lock before this program ends or closes it"""
    f = os.open(path, os.O_RDONLY | (0 if Path(path).is_dir() else os.O_CREAT), 0o644)
    try: fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        if note: print(note, file=sys.stderr, flush=True)
        fcntl.flock(f, fcntl.LOCK_EX)
    return f


def install(r, src, A, D):
    """writes the models and the atlas of a level, or nothing at all: then the name of the model that is not the same any more"""
    l, J, was = r["level"], r["J"], stamp(src); info, todo = {}, []
    for q in J["files"]:
        name = Path(q["glb"]).stem; T, o = A / q["glb"], src[name]; g = Glb(o); uv = {k[1:]: v for k, v in r["UV"].items() if k[0] == name}; t = Glb(T) if T.exists() else g; ids = {k: q["id"] for k in SHARED.get(name, [l])}
        if g.base != q["base"]: return name
        if name == "bld_exterior" and t.base == g.base: uv = {**{k: v for k, v in t.old.items() if not g.j["meshes"][k[0]]["name"].startswith(l + "/")}, **uv}; ids = dict(sorted({**t.ids, **ids}.items()))      # what belongs to the other level
        b = g.bytes(uv, ids); q.update(sha1=sha(b), crc32=f"{zlib.crc32(b):08x}", bytes=len(b)); info[name] = q
        if not T.exists() or T.read_bytes() != b: todo.append((name, T, b, was[name][0] if T == o else max(was[name][0] + 10**9, T.stat().st_mtime_ns + 10**7 if T.exists() else 0)))      # keeps the date; a copy in an overlay folder has to be newer than the original, and than the copy with other coordinates it replaces: the packer and the driver go by size and date
    if stamp(src) != was: return next(n for n, w in stamp(src).items() if w != was[n])
    for name, T, b, date in todo:
        if stamp({name: src[name]})[name] != was[name]: return name
        put(T, b, date)
    for k in "FC": put(D / f"{l}.{dict(F='face', C='cover')[k]}.png", cv2.imencode(".png", r[k], [cv2.IMWRITE_PNG_COMPRESSION, 6])[1].tobytes())
    put(D / f"{l}.atlas.json", dump(J)); o = D / f"{next((k for k in FILES if k != l and ('bld_exterior', k) in FILES[k]), '-')}.atlas.json"
    if ("bld_exterior", l) in FILES[l] and o.exists():                           # bld_exterior in the other atlas: the file has changed, the coordinates there have not
        K = load_json(o); q = next(q for q in K["files"] if q["glb"].endswith("bld_exterior.glb")); n = info["bld_exterior"]
        if q["base"] == n["base"] and q["sha1"] != n["sha1"]: q.update({k: n[k] for k in ("sha1", "crc32", "bytes")}); put(o, dump(K))


def version(f, new):
    """a level that is baked anew gets the newest layout, else it keeps the one its light belongs to"""
    try: return NEWEST if new else load_json(f).get("version", 3)
    except (OSError, ValueError): return NEWEST


def current(l, src, A, D, mats):
    """do models, plan and materials still belong to the atlas that is there?"""
    f = D / f"{l}.atlas.json"
    if not all(q.exists() for q in (f, D / f"{l}.face.png", D / f"{l}.cover.png")): return False
    J = load_json(f); old = {Path(q["glb"]).stem: q for q in J["files"]}; T = {n: A / GEO / f"{n}.glb" for n in src}
    if set(old) != set(src) or not all(T[n].exists() and sha(T[n].read_bytes()) == old[n]["sha1"] for n in src): return False
    G = [Glb(p) for p in src.values()]; return all(g.base == old[n]["base"] for n, g in zip(src, G)) and J.get("inputs") == inputs(Plan(l), mats, [g.j for g in G])


def main():
    global VERSION; a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); a.add_argument("levels", nargs="*", metavar="LEVEL"); a.add_argument("--force", action="store_true"); a.add_argument("--src", action="append", default=[]); a.add_argument("--out"); a.add_argument("--jobs", type=int, default=3); a = a.parse_args()
    levels = list(dict.fromkeys(a.levels)) or list(FILES); roots = [Path(p) for p in a.src] + [ROOT]; A = Path(a.out) if a.out else ROOT; D = A / "pipeline/bake/atlas"; bad = 0
    if set(levels) - set(FILES): a = ", ".join(sorted(set(levels) - set(FILES))); sys.exit(f"unknown level {a}, there are {' '.join(FILES)}")
    D.mkdir(parents=True, exist_ok=True); mats = load_json(ROOT / "data/materials.json"); mine = [locked(D / f".{l}.lock", f"{l}: another run is working on it, waiting") for l in sorted(levels)]      # every level once at a time, always in this order
    signal.signal(signal.SIGTERM, lambda *_: sys.exit("stopped"))
    for turn in range(4):                                                        # models that are written while this runs: once more
        jobs, late = [], []
        for l in levels:
            src = {f: p for f, _ in FILES[l] for p in [next((p for r in roots for p in (r / GEO / f"{f}.glb", r / f"{f}.glb") if p.exists()), None)] if p}; gone = [f for f, _ in FILES[l] if f not in src and not f.startswith("fitout")]
            VERSION = v = version(D / f"{l}.atlas.json", a.out)
            try: fresh = not a.force and not gone and current(l, src, A, D, mats)
            except Exception: fresh = False                                      # half a file: compute() says what is wrong with it
            if gone: print(f"{l}: FAILED, no {', '.join(f'{GEO}{f}.glb' for f in gone)}", flush=True); bad += 1
            elif fresh: print(f"{l}: up to date", flush=True)
            else: jobs.append((l, src, v))
        for (l, src, _), r in results(jobs, a.jobs):
            name = None
            if "error" not in r:
                both = locked(D)                                                 # some models belong to several levels: only one writes
                try: name = install(r, src, A, D)
                except (Exception, SystemExit) as e: r = dict(error=f"{type(e).__name__}: {e}", again=not all(p.exists() for p in src.values()) or stamp(src) != r["was"])
                os.close(both)
            if (name or r.get("again")) and turn < 3: late.append(l)
            elif name or "error" in r: print(f"{l}: FAILED, {r['error'] if 'error' in r else f'{name} is changing all the time'}", flush=True); bad += 1
            else: print(r["note"] + ("" if len(src) == len(FILES[l]) else ", no partitions yet"), flush=True)
        if not late: break
        levels = late; time.sleep(10)
    sys.exit(bad > 0)


if __name__ == "__main__": main()
