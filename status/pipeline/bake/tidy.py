#!/usr/bin/env python3
"""tidy.py <model.glb …>: puts the light map coordinates of patched models back to the end of the file

unwrap.py writes TEXCOORD_1 behind everything else and notes in asset.extras.lightmap where that part begins, so that the next run can cut it off. Scripts that change a
finished model (another lamp material, new letters on a sign) append their data behind it; unwrap.py would then cut off geometry. Rewrites such a file: used geometry first,
coordinates last, unused data gone. Coordinates, their ids and everything visible stay the same. Files in order are left alone."""
import json, struct, sys
from pathlib import Path


def tidy(path):
    """True if the file had to be rewritten"""
    path = Path(path); b = path.read_bytes(); n = struct.unpack_from("<I", b, 12)[0]; j = json.loads(b[20:20 + n]); bin = b[28 + n:]
    x = j["asset"].get("extras", {}).get("lightmap")
    if not x: return False
    prims = [p for m in j["meshes"] for p in m["primitives"]]
    uv = {p["attributes"]["TEXCOORD_1"] for p in prims if "TEXCOORD_1" in p["attributes"]}
    geo = {i for p in prims for i in [*(v for k, v in p["attributes"].items() if k != "TEXCOORD_1"), *([p["indices"]] if "indices" in p else [])]}
    if uv & geo: raise SystemExit(f"{path}: light map coordinates that are also something else")
    if all(i < x["accessors"] for i in geo) and all(i >= x["accessors"] for i in uv): return False
    A, V, out = j["accessors"], j["bufferViews"], bytearray()
    acc, views, at, va = [], [], {}, {}

    def view(i):
        if i not in va:
            v = dict(V[i]); o = v.get("byteOffset", 0); out.extend(b"\0" * (-len(out) % 4)); v["byteOffset"] = len(out); out.extend(bin[o:o + v["byteLength"]]); va[i] = len(views); views.append(v)
        return va[i]
    for q in j.get("images", []):
        if "bufferView" in q: q["bufferView"] = view(q["bufferView"])
    for i in sorted(geo): at[i] = len(acc); acc.append({**A[i], "bufferView": view(A[i]["bufferView"])})
    note = {"id": x["id"], "accessors": len(acc), "views": len(views), "bytes": len(out)}; va.clear()
    for i in sorted(uv): at[i] = len(acc); acc.append({**A[i], "bufferView": view(A[i]["bufferView"])})
    for p in prims:
        p["attributes"] = {k: at[v] for k, v in p["attributes"].items()}
        if "indices" in p: p["indices"] = at[p["indices"]]
    out.extend(b"\0" * (-len(out) % 4)); j["accessors"], j["bufferViews"], j["buffers"][0]["byteLength"] = acc, views, len(out); j["asset"]["extras"]["lightmap"] = note
    t = json.dumps(j, separators=(",", ":")).encode(); t += b" " * (-len(t) % 4); s = path.stat()
    tmp = path.with_name(path.name + ".tidy"); tmp.write_bytes(struct.pack("<III", 0x46546C67, 2, 28 + len(t) + len(out)) + struct.pack("<II", len(t), 0x4E4F534A) + t + struct.pack("<II", len(out), 0x004E4942) + bytes(out))
    import os; os.utime(tmp, ns=(s.st_atime_ns, s.st_mtime_ns)); tmp.replace(path); return True


if __name__ == "__main__":
    for p in sys.argv[1:]:
        if tidy(p): print(f"{p}: light map coordinates put back to the end")
