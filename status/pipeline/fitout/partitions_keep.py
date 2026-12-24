"""Puts a model together from the layouts of several models without decoding them: every number is copied as raw bytes.

Why: the light of a storey is baked for exactly one geometry with exactly one set of lightmap coordinates. The layout of an office that carries this light (the one that is shown first, see
`lit`) therefore stays as it is in the installed file, byte for byte, while the other layouts are renewed; and layouts whose inputs have not changed need not be built again.

    Glb(path).layouts           {"L04-05/plan": [(node, mesh, [(rest of the primitive, material, {attribute: accessor}, indices)])]}, accessor = (description, target, bytes)
    Glb(path).lit(default)      names of the layouts that carry baked light; default = {office: layout shown first}
    mark(nodes)                 checksum of a layout, compose() writes a model, proof(a, b) compares the lit layouts of b with those of a

Order of the file as in pipeline/bake/unwrap.py: the lightmap coordinates are the last accessors, asset.extras.lightmap says where they begin. That program writes the same bytes again as long as
it finds the same coordinates.
"""
import hashlib, json, struct
from pathlib import Path

SIZE = {5120: 1, 5121: 1, 5122: 2, 5123: 2, 5125: 4, 5126: 4}
WIDTH = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4}
UV1 = "TEXCOORD_1"


def head(path):
    b = Path(path).read_bytes(); return json.loads(b[20:20 + struct.unpack_from("<I", b, 12)[0]])


class Packed(ValueError):
    """the compressed copy that tools/pack.mjs makes for the repository and the release: right for the app, but its numbers cannot be taken over byte for byte"""


def packed(path): return "KHR_meshopt_compression" in (head(path).get("extensionsUsed") or [])


class Glb:
    def __init__(s, path):
        if packed(path): raise Packed(f"{path} is a compressed copy")
        b = Path(path).read_bytes(); n = struct.unpack_from("<I", b, 12)[0]; s.j, s.bin = json.loads(b[20:20 + n]), b[28 + n:]; s.extras = s.j["asset"].get("extras") or {}; s.light = (s.extras.get("lightmap") or {}).get("id"); s.layouts = {}
        for i in s.j["scenes"][s.j.get("scene", 0)]["nodes"]:
            q = s.j["nodes"][i]; m = s.j["meshes"][q["mesh"]]
            if "children" in q: raise ValueError(f"{q['name']}: not a plain node")
            P = [({k: v for k, v in p.items() if k not in ("attributes", "indices", "material")}, s.j["materials"][p["material"]], {k: s.accessor(a) for k, a in p["attributes"].items()}, s.accessor(p["indices"])) for p in m["primitives"]]
            s.layouts.setdefault("/".join(q["name"].split("/")[:2]), []).append(({k: v for k, v in q.items() if k != "mesh"}, {k: v for k, v in m.items() if k != "primitives"}, P))

    def accessor(s, i):
        a = s.j["accessors"][i]; v = s.j["bufferViews"][a["bufferView"]]; w = SIZE[a["componentType"]] * WIDTH[a["type"]]; o = v.get("byteOffset", 0) + a.get("byteOffset", 0)
        if v.get("byteStride", w) != w or "sparse" in a: raise ValueError("accessor with gaps")
        return {k: q for k, q in a.items() if k not in ("bufferView", "byteOffset")}, v.get("target"), s.bin[o:o + w * a["count"]]

    def lit(s, default):
        """those with lightmap coordinates; if an office has none at all (only glass, for example), the layout that is shown first"""
        if not s.light: return []
        have = {n for n, q in s.layouts.items() if any(UV1 in p[2] for *_, P in q for p in P)}; some = {n.split("/")[0] for n in have}
        return [n for n in s.layouts if n in have or (n.split("/")[0] not in some and n.split("/")[1] == default.get(n.split("/")[0], "plan"))]


def mark(nodes, light=True):
    """checksum of everything in a layout: names, materials, descriptions and bytes; light=False: lightmap coordinates apart"""
    h = hashlib.sha1()
    for node, mesh, P in nodes:
        h.update(json.dumps([node, mesh, len(P)], sort_keys=True).encode())
        for rest, mat, at, ix in P:
            h.update(json.dumps([rest, mat], sort_keys=True).encode())
            for k, (a, target, raw) in [*sorted((k, q) for k, q in at.items() if light or k != UV1), ("", ix)]: h.update(json.dumps([k, a, target, len(raw)], sort_keys=True).encode()); h.update(raw)
    return h.hexdigest()


def triangles(nodes): return sum(ix[0]["count"] for *_, P in nodes for *_, ix in P) // 3


def proof(a, b, default={}):
    """([what differs], {what was compared}): the layouts of b that carry baked light must be the same in a, in the same order, with the same coordinates and the same lightmap id"""
    A, B = (q if isinstance(q, Glb) else Glb(q) for q in (a, b)); L = B.lit(default); bad = []
    if not B.light or A.light != B.light: bad.append(f"lightmap id {A.light} and {B.light}")
    if [n for n in A.layouts if n in L] != L or set(A.lit(default)) != set(L): bad.append("not the same layouts, or in another order")
    bad += [f"{n}: differs" for n in L if n in A.layouts and mark(A.layouts[n]) != mark(B.layouts[n])]
    P = [p for n in L for *_, q in B.layouts[n] for p in q]; acc = [x for *_, at, ix in P for x in (*at.values(), ix)]
    return bad, dict(layouts=len(L), primitives=len(P), accessors=len(acc), with_lightmap=sum(UV1 in p[2] for p in P), bytes=sum(len(x[2]) for x in acc), id=B.light)


def compose(path, layouts, extras, light=None):
    """writes the layouts [[nodes], ...] in this order; light = lightmap id that stays valid, without it the lightmap coordinates are left out"""
    buf, views, accs, mats, nodes, meshes, last = bytearray(), [], [], {}, [], [], []

    def put(q):
        a, target, raw = q; buf.extend(b"\0" * (-len(buf) % 4)); views.append({"buffer": 0, "byteOffset": len(buf), "byteLength": len(raw), **({"target": target} if target else {})}); buf.extend(raw); accs.append({"bufferView": len(views) - 1, **a}); return len(accs) - 1
    for node, mesh, prims in (q for L in layouts for q in L):
        P = []
        for rest, mat, at, ix in prims:
            p = {"attributes": {k: put(a) for k, a in at.items() if k != UV1}, "indices": put(ix), "material": mats.setdefault(json.dumps(mat), len(mats)), **rest}; P.append(p)
            if UV1 in at: last.append((p["attributes"], at[UV1]))
        meshes.append({**mesh, "primitives": P}); nodes.append({"name": node["name"], "mesh": len(meshes) - 1, **{k: v for k, v in node.items() if k != "name"}})
    if light:
        extras = {**extras, "lightmap": {"id": light, "accessors": len(accs), "views": len(views), "bytes": len(buf)}}
        for at, q in last: at[UV1] = put(q)
    buf.extend(b"\0" * (-len(buf) % 4)); j = {"asset": {"version": "2.0", "generator": "status meshkit", "extras": extras}, "scene": 0, "scenes": [{"nodes": list(range(len(nodes)))}], "nodes": nodes, "meshes": meshes, "materials": [json.loads(m) for m in mats], "accessors": accs, "bufferViews": views, "buffers": [{"byteLength": len(buf)}]}
    t = json.dumps(j, separators=(",", ":")).encode(); t += b" " * (-len(t) % 4)
    Path(path).write_bytes(struct.pack("<III", 0x46546C67, 2, 28 + len(t) + len(buf)) + struct.pack("<II", len(t), 0x4E4F534A) + t + struct.pack("<II", len(buf), 0x004E4942) + bytes(buf))
