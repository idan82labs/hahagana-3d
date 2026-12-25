"""Pictures of vehicle GLBs for checking (software renderer in vehk.c, no browser, about a second of processor time per view).
python3 veh_view.py sedan,suv --views fq,rq,side --lod 0 --paint 4 --time dusk --mode lit|normals|stripes|clay|ao --w 900 --h 520 --out sheet.png
Views: names below or  x,y,z:tx,ty,tz:fov  separated by blanks."""
import argparse, ctypes, json, struct, sys
import numpy as np
from veh_kit import MAT, ROOT, native, srgb, _f

PAINT = [(.80, .81, .80), (.0055, .006, .007), (.055, .062, .07), (.42, .44, .46), (.013, .042, .12), (.26, .012, .014), (.46, .40, .31), (.012, .05, .032)]
VIEWS = dict(fq=(.75, 1.0, .33, 32), rq=(.8, -1.0, .36, 32), side=(1, 0, .06, 0), left=(-1, 0, .06, 0), front=(0, 1, .06, 0), rear=(0, -1, .06, 0), top=(0, 0, 1, 0), low=(.55, 1, .02, 38), eye=(-.6, 1, .16, 30), fl=(-.75, 1.0, .33, 32), hi=(.6, .9, .9, 32))


def load(path, lod=0, name=None, moved=None):
    """GLB written by this kit -> P N C I M ids"""
    b = open(path, "rb").read(); n = struct.unpack_from("<I", b, 12)[0]; j = json.loads(b[20:20 + n]); o = 28 + n; P, N, C, I, M, ids = [], [], [], [], [], []; k = 0
    def acc(i):
        a = j["accessors"][i]; v = j["bufferViews"][a["bufferView"]]; t = {5126: "<f4", 5121: "u1", 5123: "<u2", 5125: "<u4"}[a["componentType"]]; c = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4}[a["type"]]; return np.frombuffer(b, t, a["count"] * c, o + v["byteOffset"] + a.get("byteOffset", 0)).reshape(a["count"], c)
    def walk(i, at):
        nonlocal k
        q = j["nodes"][i]; at = at + np.array(q.get("translation", (0, 0, 0)))
        if "mesh" in q:
            for p in j["meshes"][q["mesh"]]["primitives"]:
                A = p["attributes"]; X, Y = acc(A["POSITION"]) + at, acc(A["NORMAL"]); m = j["materials"][p["material"]]["name"]; ids.append(m) if m not in ids else 0; t = acc(p["indices"]).reshape(-1, 3); P.append(np.stack([X[:, 0], -X[:, 2], X[:, 1]], 1)); N.append(np.stack([Y[:, 0], -Y[:, 2], Y[:, 1]], 1)); C.append(acc(A["COLOR_0"]) / 255 if "COLOR_0" in A else np.ones((len(X), 4))); I.append(t + k); M.append(np.full(len(t), ids.index(m))); k += len(X)
        for c in q.get("children", []): walk(c, at)
    for i in j["scenes"][j["scene"]]["nodes"]:
        q = j["nodes"][i]["name"]
        if (name and q == name) or (not name and (q == f"LOD{lod}" or not q.startswith("LOD"))): walk(i, np.zeros(3))
    return [np.concatenate(x) for x in (P, N, C, I, M)] + [ids]


def table(ids, paint=0):
    T = np.zeros((len(ids), 16), np.float32)
    for i, m in enumerate(ids):
        d = MAT.get(m) or dict(color="#ff00ff"); c = PAINT[paint] if m == "car_paint" else srgb(d.get("color", "#cccccc")); g = m.startswith("glass_") or "glass" in d.get("flags", []); e = d.get("emit"); T[i, :8] = [*c, d.get("rough", .7), d.get("metal", 0) if m != "car_paint" else (0 if paint in (0, 1, 5) else .45), d.get("coat", 0), g, d.get("opacity", .3)]
        if m == "glass_car": T[i, :3] = (.72, .80, .80); T[i, 7] = .52
        if e: T[i, 8:11] = np.array(srgb(e["color"])) * min(e["knits"], 9)
    return T


def shot(mesh, view, w=900, h=520, paint=0, dusk=False, mode="lit", ground=True, ss=2, lights=None, ev=None, cull=True, sky="steps", sun=(.55, .5, .8)):
    P, N, C, I, M, ids = mesh; T = table(ids, paint); lo, hi = P.min(0), P.max(0); c = (lo + hi) / 2; s = hi - lo; name = view if isinstance(view, str) else ""
    if name in VIEWS:
        x, y, z, f = VIEWS[name]; d = np.array((x, y, z)); d = d / np.linalg.norm(d)
        if f: R = np.linalg.norm(s) / 2; e = c + d * R / np.sin(np.radians(f) / 2) * .80 * max(1, 1.6 * h / w); v = [*e, *(c - (0, 0, s[2] * .06)), f, 0]
        else: up = np.array((0, 1, 0)) if abs(z) > .9 else np.array((0, 0, 1)); r = np.cross(d, up); d = d * (1, 1, 1 if abs(z) > .9 else 0); v = [*(c + d / np.linalg.norm(d) * 20), *c, 0, max(s @ np.abs(up), s @ np.abs(r) * h / w) * 1.08]; ground = False
    else: a, b, f = view.split(":"); v = [*map(float, a.split(",")), *map(float, b.split(",")), abs(float(f)) if float(f) > 0 else 0, -float(f) if float(f) < 0 else 0]
    o = [dusk, dict(lit=0, normals=1, stripes=2, clay=3, ao=4)[mode], ev or (1.5 if dusk else .62), ground, ss, (1 if dusk else .25) if lights is None else lights, cull, sky == "flat"]; out = np.zeros((h, w, 3), np.uint8); ip = lambda a: np.ascontiguousarray(a, np.int32).ctypes.data_as(ctypes.POINTER(ctypes.c_int))
    keep = [np.ascontiguousarray(q, np.float32) for q in (P, N, C, T, np.array(v), np.array(o, float), np.array(sun, float))]; ii, mm = np.ascontiguousarray(I, np.int32), np.ascontiguousarray(M, np.int32); native().render(_f(keep[0]), _f(keep[1]), _f(keep[2]), ip(ii), ip(mm), len(I), _f(keep[3]), _f(keep[4]), w, h, _f(keep[5]), _f(keep[6]), out.ctypes.data_as(ctypes.POINTER(ctypes.c_ubyte))); return out


def sheet(jobs, out, cols=2):
    from PIL import Image
    im = [shot(**j) for j in jobs]; h, w = im[0].shape[:2]; n = len(im); r = (n + cols - 1) // cols; S = Image.new("RGB", (cols * w, r * h), "#222")
    for i, a in enumerate(im): S.paste(Image.fromarray(a), (i % cols * w, i // cols * h))
    S.save(out); print(out, S.size)


if __name__ == "__main__":
    a = argparse.ArgumentParser(); a.add_argument("ids"); a.add_argument("--views", default="fq rq side front"); a.add_argument("--lod", default="0"); a.add_argument("--paint", default="4"); a.add_argument("--time", default="day"); a.add_argument("--mode", default="lit"); a.add_argument("--w", type=int, default=800); a.add_argument("--h", type=int, default=480); a.add_argument("--cols", type=int, default=2); a.add_argument("--ss", type=int, default=2); a.add_argument("--dir", default=str(ROOT / "assets/vehicles")); a.add_argument("--ev", type=float); a.add_argument("--lights", type=float, help="brightness of the lamps, 0 = parked car"); a.add_argument("--nocull", action="store_true"); a.add_argument("--sky", default="steps", help="flat = level skyline: shows whether mirrored lines bend because of the body or because of the surroundings"); a.add_argument("--out", default="sheet.png"); a = a.parse_args(); J = []
    for i in a.ids.split(","):
        for l in a.lod.split(","):
            m = load(i if i.endswith(".glb") else f"{a.dir}/{i}.glb", int(l)); print(i, "LOD", l, len(m[3]), "triangles", np.round(m[0].min(0), 3), np.round(m[0].max(0), 3))
            for v in a.views.split():
                for p in a.paint.split(","): J.append(dict(mesh=m, view=v, w=a.w, h=a.h, paint=int(p), dusk=a.time == "dusk", mode=a.mode, ss=a.ss, ev=a.ev, lights=a.lights, sky=a.sky, cull=not a.nocull))
    sheet(J, a.out, a.cols)
