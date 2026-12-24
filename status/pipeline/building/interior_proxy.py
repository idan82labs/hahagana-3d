"""Coarse stand-in of a storey for ray-traced reflections: node <Lxx>/proxy, extras {"rt": "proxy"}. Floors, ceilings, walls with closed doors, columns and the glowing
faces of the lamps; stairs, shafts, lift cars and cupboards stay out (nothing reflective looks into them), the envelope has its own stand-in."""
import json, math, struct
import numpy as np
from shapely.geometry import Point, box
from interior_plan import *
from interior_parts import CEIL, FLOOR, STONE, WALL, style

SEEN = {*COMMON, *WET, "office", "mamad"}
_leaf = {}


def leaf(id, root):
    """material with the largest area in the coarsest version of a door"""
    if id not in _leaf:
        f = next((p for p in (root / id, ROOT / id, ROOT / f"assets/furniture/{id}.glb") if p.is_file()), None); best = {}
        if f:
            b = f.read_bytes(); n = struct.unpack("<I", b[12:16])[0]; g = json.loads(b[20:20 + n]); bin = b[28 + n:]
            for nd in g["nodes"]:
                if "mesh" not in nd or "LOD2" not in (nd.get("name") or "LOD2"): continue
                for p in g["meshes"][nd["mesh"]]["primitives"]:
                    get = lambda i, t, k: np.frombuffer(bin, t, g["accessors"][i]["count"] * k, g["bufferViews"][g["accessors"][i]["bufferView"]].get("byteOffset", 0) + g["accessors"][i].get("byteOffset", 0)).reshape(-1, k)
                    I = get(p["indices"], {5121: "<u1", 5123: "<u2", 5125: "<u4"}[g["accessors"][p["indices"]]["componentType"]], 1).ravel()
                    if g["accessors"][p["attributes"]["POSITION"]]["componentType"] != 5126: continue
                    P = get(p["attributes"]["POSITION"], "<f4", 3)[I].reshape(-1, 3, 3); m = g["materials"][p["material"]]["name"]
                    best[m] = best.get(m, 0) + float(np.linalg.norm(np.cross(P[:, 1] - P[:, 0], P[:, 2] - P[:, 0]), axis=1).sum())
        _leaf[id] = max(best, key=best.get) if best else "door_steel"
    return _leaf[id]


def build(B, F, root):
    L = B.L; X = B.k.part(f"{L.level}/proxy", rt="proxy")
    for r in L.rooms:
        if r.kind not in SEEN: continue
        B.on(r); g = clean(r.poly.simplify(.012)); h = B.holes_of(r); g = g if h is None else g.difference(h); x0, y0, x1, y1 = r.poly.bounds
        B.flat(X, FLOOR.get("wet" if style(r) == "wet" else r.kind, "concrete_polished"), g, .003); B.flat(X, "ceiling_acoustic" if r.kind == "office" else "ceiling_gypsum", g, CEIL, up=False)
    for f in L.faces:
        if f.room is None or f.room.kind not in SEEN or f.L < .03: continue
        st = style(f.room); mat, tint, _ = WALL[st]; g = box(0, 0, f.L, CEIL); B.on(f.room)
        for lo, hi, z0, z1, o in f.notch: g = g.difference(box(lo - (1 if lo < .001 else 0), z0 - 1 if z0 <= 0 else z0, hi + (1 if hi > f.L - .001 else 0), z1))
        B.plane(X, STONE if st == "lift_lobby" else mat, f.p, f.d, g, (float(f.p @ f.d), 0), color=None if st == "lift_lobby" else tint)
    ids = {i.get("ref"): i["id"] for i in F.items if i["part"] == "doors"}
    for o in L.open:
        m = leaf(ids[o.id], root) if o.id in ids else None
        if m is None: continue
        for k, r in ((1, o.rp), (-1, o.rm)):
            if r is None or r.kind not in SEEN: continue
            B.on(r); n = o.n * k; d = np.array([-n[1], n[0]]); p = o.c - d * o.w / 2 + n * (o.t / 2 - .002); B.plane(X, m, p, d, box(0, 0, o.w, min(o.h, CEIL)))
    for q in L.round: c, rad = q["c"], q["r"]; B.on(L.room_at((c[0] + rad + .05, c[1] + rad * .2), .3)); B.edges(X, "steel_clad_column", Point(c).buffer(rad, 3), 0, CEIL)
    for l in F.lamps:
        if l.get("kind") == "lift": continue
        w, d = l["size"]; a = math.radians(l["rot"]); u, v = np.array([math.cos(a), math.sin(a)]) * w / 2, np.array([-math.sin(a), math.cos(a)]) * d / 2; c = np.array(l["c"][:2]); z = min(l["c"][2], CEIL) - .004
        if l["c"][2] > CEIL + .1: continue
        X.office = l["office"]; P = [c - u - v, c + u - v, c + u + v, c - u + v]
        X.tris("lamp_office" if l["office"] else "lamp_common", [(*q, z) for q in P], [(0, 0), (w, 0), (w, d), (0, d)], [[0, 2, 1], [0, 3, 2]], [(0, 0, -1)] * 4)
    X.office = 0; B.on(0)
