#!/usr/bin/env python3
"""Pictures of the partitions for checking, without the app: horizontal sections and views at eye height.

    python3 status/pipeline/fitout/partitions_view.py plan L04 out.png [x0 y0 x1 y1] [--ppm 60] [--z 1.2] [--layout plan]
    python3 status/pipeline/fitout/partitions_view.py room L04 out.png x y bearing [--eye 1.6] [--fov 65] [--size 960x600] [--layout plan] [--no-furniture]
bearing: degrees in the plan, 0 = +x, 90 = +y. --geo: folder with other models (looked up before status/assets/geo)
"""
import argparse, json, math, re, struct, sys
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[2]
CT = {5121: "<u1", 5123: "<u2", 5125: "<u4", 5126: "<f4"}; NC = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4}
DOOR = {"single": "door_office", "wc": "door_office", "glass": "door_glass", "double": "door_double", "sliding": "door_glass", "shelter": "door_shelter"}


class Glb:
    def __init__(s, path):
        b = Path(path).read_bytes(); n = struct.unpack_from("<I", b, 12)[0]; s.j, s.bin = json.loads(b[20:20 + n]), b[28 + n:]
        if "KHR_meshopt_compression" in (s.j.get("extensionsUsed") or []): raise SystemExit(f"{path} is a compressed copy (tools/pack.mjs). Build the original first: the generator of the model writes it.")

    def get(s, i):
        a = s.j["accessors"][i]; v = s.j["bufferViews"][a["bufferView"]]; k = NC[a["type"]]; r = np.frombuffer(s.bin, CT[a["componentType"]], a["count"] * k, v.get("byteOffset", 0) + a.get("byteOffset", 0)).reshape(-1, k)
        return r / {1: 255.0, 2: 65535.0}[r.dtype.itemsize] if a.get("normalized") else r

    def prims(s, keep=None):
        """(node, material, corners [n, 3, 3] in frame B, normals or None, attributes)"""
        for nd in s.j["nodes"]:
            if "mesh" not in nd or (keep and not keep(nd["name"])): continue
            for p in s.j["meshes"][nd["mesh"]]["primitives"]:
                if s.j["accessors"][p["attributes"]["POSITION"]]["componentType"] != 5126: continue
                P = s.get(p["attributes"]["POSITION"]).astype(float); I = s.get(p["indices"]).ravel().astype(int) if "indices" in p else np.arange(len(P)); M = np.array(nd["matrix"]).reshape(4, 4).T if "matrix" in nd else None
                if M is not None: P = P @ M[:3, :3].T + M[:3, 3]
                yield nd["name"], s.j["materials"][p["material"]]["name"], np.stack([P[:, 0], -P[:, 2], P[:, 1]], 1)[I].reshape(-1, 3, 3), p


def section(T, z):
    """segments [n, 2, 2] of a horizontal cut"""
    d = T[:, :, 2] - z; s = d > 0; m = s.any(1) & ~s.all(1); T, d, s = T[m], d[m], s[m]
    if not len(T): return np.zeros((0, 2, 2))
    odd = np.where(s.sum(1) == 1, np.argmax(s, 1), np.argmin(s, 1)); r = np.arange(len(T)); out = []
    for k in (1, 2):
        o = (odd + k) % 3; q = d[r, odd] / (d[r, odd] - d[r, o]); out.append(T[r, odd] + (T[r, o] - T[r, odd]) * q[:, None])
    return np.stack(out, 1)[:, :, :2]


def geo(name, extra=None):
    for d in ([Path(extra)] if extra else []) + [ROOT / "assets/geo"]:
        if (d / name).exists(): return d / name
    return None


def catalogue(): F = json.loads((ROOT / "data/furniture.json").read_text()); return F.get("items", F)


def door_items(lay, cat):
    """doorItems() of src/world/lib/fitout.js: [(asset, x, y, rot, opening width)]"""
    out = []
    if any("door" in (i.get("id") or "") for i in lay.get("items") or []): return out
    W = {w["id"]: w for w in lay.get("walls") or []}
    for d in lay.get("doors") or []:
        w = W.get(d.get("wall")); t = math.atan2(w["b"][1] - w["a"][1], w["b"][0] - w["a"][0]) if w else 0.0; n = (-math.sin(t), math.cos(t)); o = d.get("open_to"); rot = math.degrees(t); c = d["c"]
        if o and (o[0] - c[0]) * n[0] + (o[1] - c[1]) * n[1] < 0: rot += 180
        r = math.radians(rot); base = DOOR.get(d.get("kind", "single"), "door_office"); h = d.get("hinge"); rgt = base != "door_double" and h and (h[0] - c[0]) * math.cos(r) + (h[1] - c[1]) * math.sin(r) > 0; T = w["t"] if w else .1; best, k = base, 1e9
        for q in cat.get(base, {}).get("sizes") or []:
            v = abs(q[2] - T) * 8 + abs(q[0] - d["w"])
            if v < k - 1e-9: k, best = v, q[3]
        out.append((best + "_r" if rgt and best + "_r" in cat else best, c[0], c[1], rot, d["w"], d["id"]))
    return out


def place(asset, x, y, rot, w=None, cat=None, lod=None, z=0.0, cache={}):
    """triangles of a catalogue model in frame B: [(material, T)]; w = wanted width (only the borders move, as in the instancer)"""
    if asset not in cache:
        f = ROOT / f"assets/furniture/{asset}.glb"; g = Glb(f) if f.exists() else None; cache[asset] = [(n, m, T) for n, m, T, _ in g.prims()] if g else []
    L = cache[asset]; lods = sorted({m.group(0) for n, *_ in L for m in [re.search(r"LOD\d", n)] if m}); want = None if not lods else lods[min(len(lods) - 1, lod or 0)]; c, s = math.cos(math.radians(rot)), math.sin(math.radians(rot)); out = []
    e = (cat or {}).get(asset) or {}; hx = max(abs(e["bbox"][0][0]), abs(e["bbox"][1][0])) if e.get("bbox") else None; own = (e.get("opening") or [None])[0]; dx = (w - own) / 2 if w and own and e.get("stretch") else 0.0; border = e.get("border", .14)
    for n, m, T in L:
        if want and want not in n: continue
        if "proxy" in n: continue
        T = T.copy()
        if dx and hx: T[:, :, 0] += np.where(np.abs(T[:, :, 0]) > hx - border, np.sign(T[:, :, 0]) * dx, T[:, :, 0] / max(1e-6, hx - border) * dx)
        out.append((m, np.stack([x + T[:, :, 0] * c - T[:, :, 1] * s, y + T[:, :, 0] * s + T[:, :, 1] * c, T[:, :, 2] + z], 2)))
    return out


COL = {"plaster_white": "#c9731a", "skirting": "#d9a066", "alu_dark": "#1f2a44", "alu_white": "#d02090", "glass_partition": "#1a9fd6", "silicone_joint": "#00a060", "fac_gasket": "#ff0000", "metal_black": "#000000"}


def plan(level, out, box=None, ppm=60, z=1.2, layout="plan", extra=None, office=None, shell=True):
    lay = json.loads((ROOT / f"data/layouts/{level}.json").read_text()); cat = catalogue(); f = geo(f"fitout_{level}.glb", extra)
    if box is None: box = (-1, -1, 73, 40)
    x0, y0, x1, y1 = box; ss = 2; k = ppm * ss; W, H = int((x1 - x0) * k), int((y1 - y0) * k); im = Image.new("RGB", (W, H), "white"); D = ImageDraw.Draw(im); X = lambda p: ((p[0] - x0) * k, (y1 - p[1]) * k)
    inside = lambda S: S[((S[:, :, 0].max(1) > x0) & (S[:, :, 0].min(1) < x1) & (S[:, :, 1].max(1) > y0) & (S[:, :, 1].min(1) < y1))]
    def seg(S, col, w=1):
        for a, b in inside(S): D.line([X(a), X(b)], fill=col, width=w)
    for q in range(int(math.floor(x0)), int(math.ceil(x1)) + 1): D.line([X((q, y0)), X((q, y1))], fill="#eeeeee"); D.text((X((q, y1))[0] + 3, 2), str(q), fill="#999999")
    for q in range(int(math.floor(y0)), int(math.ceil(y1)) + 1): D.line([X((x0, q)), X((x1, q))], fill="#eeeeee"); D.text((2, X((x0, q))[1] + 1), str(q), fill="#999999")
    if shell:
        for name, col in ((f"bld_{level}.glb", "#909090"), ("bld_facade_L01.glb" if level == "L01" else "bld_facade_typ.glb", "#7088c0")):
            g = geo(name, extra)
            if g:
                for n, m, T, _ in Glb(g).prims(lambda n: "proxy" not in n and "ceiling" not in n and "lights" not in n): seg(section(T, z), "#9ed0ea" if "glass" in m else col, 1)
    for off, L in lay.items():
        q = L.get(layout) if isinstance(L, dict) else None
        if not isinstance(q, dict) or (office and off != office): continue
        for a, x, y, rot, w, i in door_items(q, cat):
            for m, T in place(a, x, y, rot, w, cat): seg(section(T, z), "#22aa22" if "glass" not in m else "#66dd99", 1)
    if f:
        for n, m, T, _ in Glb(f).prims(lambda n: f"/{layout}" in n and (not office or n.startswith(office + "/"))): seg(section(T, z), COL.get(m, "#8a2be2"), 2)
    for off, L in lay.items():
        q = L.get(layout) if isinstance(L, dict) else None
        if not isinstance(q, dict) or (office and off != office): continue
        if k > 50:
            for w in q["walls"]: D.line([X(w["a"]), X(w["b"])], fill="#ff9999", width=1)
            for w in q["walls"]: D.text(X([(w["a"][i] + w["b"][i]) / 2 for i in (0, 1)]), w["id"].split("-", 2)[-1], fill="#aa0000")
            for d in q["doors"]: D.text(X((d["c"][0] + .05, d["c"][1] - .1)), d["id"].split("-", 2)[-1], fill="#008800")
    im = im.resize((W // ss, H // ss), Image.LANCZOS); im.save(out); return im.size


# ---------------------------------------------------------------------------------------------------------------- small z-buffer renderer
def look(eye, bearing, pitch=0.0):
    a, b = math.radians(bearing), math.radians(pitch); f = np.array([math.cos(a) * math.cos(b), math.sin(a) * math.cos(b), math.sin(b)]); r = np.array([math.sin(a), -math.cos(a), 0.0]); return np.stack([r, np.cross(r, f), f])


class Raster:
    def __init__(s, w, h, eye, bearing, pitch=0.0, fov=65):
        s.w, s.h, s.eye, s.R = w, h, np.asarray(eye, float), look(eye, bearing, pitch); s.f = w / 2 / math.tan(math.radians(fov) / 2); s.z = np.zeros((h, w)); s.c = np.zeros((h, w, 3)) + np.array([.62, .74, .86]); s.id = np.full((h, w), -1); s.glass = []; s.near = .05

    def clip(s, V):
        """camera triangles cut at the near plane"""
        k = V[:, :, 2] > s.near; n = k.sum(1); out = [V[n == 3]]
        for m in (1, 2):
            for t, q in zip(V[n == m], k[n == m]):
                i = int(np.argmax(q)) if m == 1 else int(np.argmin(q)); a, b, c = t[i], t[(i + 1) % 3], t[(i + 2) % 3]; cut = lambda p, r: p + (r - p) * ((s.near - p[2]) / (r[2] - p[2]))
                if m == 1: out.append(np.array([[a, cut(a, b), cut(a, c)]]))
                else: d, e = cut(b, a), cut(c, a); out.append(np.array([[d, b, c], [d, c, e]]))
        return np.concatenate(out)

    def add(s, T, col, shade=True, glass=0.0):
        """T [n, 3, 3] in frame B; col rgb 0..1 linear"""
        if not len(T): return
        N = np.cross(T[:, 1] - T[:, 0], T[:, 2] - T[:, 0]); ln = np.linalg.norm(N, axis=1); ok = ln > 1e-12; T, N = T[ok], N[ok] / ln[ok][:, None]; V = (T - s.eye) @ s.R.T; far = V[:, :, 2].max(1) > s.near; T, N, V = T[far], N[far], V[far]
        lim = s.w / 2 / s.f * 1.02; limy = s.h / 2 / s.f * 1.02; z = np.maximum(V[:, :, 2], 1e-6); vis = ~((V[:, :, 0] > lim * z).all(1) | (V[:, :, 0] < -lim * z).all(1) | (V[:, :, 1] > limy * z).all(1) | (V[:, :, 1] < -limy * z).all(1) & (V[:, :, 2] > 0).all(1)); T, N, V = T[vis], N[vis], V[vis]
        L = .52 + .20 * N[:, 2] + .16 * np.abs(N[:, 0]) + .06 * N[:, 1]                    # light from above, every direction of wall has its own tone
        whole = (V[:, :, 2] > s.near).all(1)
        for i in range(len(V)):
            C = [V[i]] if whole[i] else s.clip(V[i:i + 1]); base = np.asarray(col) * (L[i] if shade else 1.0)
            for c in C: s.tri(c, base, glass)

    def tri(s, c, col, glass):
        x, y, iz = s.w / 2 + s.f * c[:, 0] / c[:, 2], s.h / 2 - s.f * c[:, 1] / c[:, 2], 1 / c[:, 2]; x0, x1, y0, y1 = max(0, int(x.min())), min(s.w - 1, int(x.max()) + 1), max(0, int(y.min())), min(s.h - 1, int(y.max()) + 1)
        if x0 > x1 or y0 > y1: return
        ar = (x[1] - x[0]) * (y[2] - y[0]) - (x[2] - x[0]) * (y[1] - y[0])
        if abs(ar) < 1e-9: return
        X, Y = np.meshgrid(np.arange(x0, x1 + 1) + .5, np.arange(y0, y1 + 1) + .5); a = ((x[1] - X) * (y[2] - Y) - (x[2] - X) * (y[1] - Y)) / ar; b = ((x[2] - X) * (y[0] - Y) - (x[0] - X) * (y[2] - Y)) / ar; g = 1 - a - b; Z = a * iz[0] + b * iz[1] + g * iz[2]
        sub = np.s_[y0:y1 + 1, x0:x1 + 1]; m = (a >= -1e-9) & (b >= -1e-9) & (g >= -1e-9) & (Z > s.z[sub])
        if not m.any(): return
        if glass: s.glass.append((sub, m, Z, col, glass)); return
        s.z[sub] = np.where(m, Z, s.z[sub]); fog = 1.0; s.c[sub] = np.where(m[..., None], col * fog, s.c[sub])

    def image(s):
        c = s.c.copy(); z = s.z; d = np.where(z > 0, 1 / np.maximum(z, 1e-9), 60.0); ao = np.ones_like(d)                 # dark corners: compares depths around each pixel
        for r in (3, 7, 14):
            o = np.zeros_like(d)
            for dx, dy in ((r, 0), (-r, 0), (0, r), (0, -r)): q = np.roll(d, (dy, dx), (0, 1)); o += np.clip((d - q) / (.03 * d) * (d - q < .6), 0, 1)
            ao -= .055 * o
        e = np.zeros_like(d); iz = z                                                                     # thin dark lines where the surface bends or jumps
        for dx, dy in ((1, 0), (0, 1)): q = np.roll(iz, (dy, dx), (0, 1)) + np.roll(iz, (-dy, -dx), (0, 1)) - 2 * iz; e = np.maximum(e, np.abs(q) / np.maximum(iz, 1e-6))
        c *= (np.clip(ao, .3, 1) * (1 - .35 * np.clip(e * 60, 0, 1)))[..., None]
        for sub, m, Z, col, k in sorted(s.glass, key=lambda q: q[2].mean()): v = m & (Z > z[sub]); c[sub] = np.where(v[..., None], c[sub] * (1 - k) + np.asarray(col) * k, c[sub])
        c = np.clip(c, 0, 1) ** (1 / 2.2); return Image.fromarray((c * 255 + .5).astype("u1"))


def materials(): return {k: v for k, v in json.loads((ROOT / "data/materials.json").read_text()).items() if isinstance(v, dict)}


def colour(mats, m):
    d = mats.get(m) or {}; a = d.get("avg")
    if a: return np.array(a[:3], float)
    c = d.get("color") or "#8f8c87"; return np.array([(int(c[i:i + 2], 16) / 255) ** 2.2 for i in (1, 3, 5)])


def room(level, out, x, y, bearing, eye=1.6, pitch=-4, fov=65, size=(960, 600), layout="plan", extra=None, furniture=True, reach=14.0, shell=True):
    mats = materials(); cat = catalogue(); R = Raster(*size, (x, y, eye), bearing, pitch, fov); lay = json.loads((ROOT / f"data/layouts/{level}.json").read_text()); near = lambda T: T[np.hypot(T[:, :, 0] - x, T[:, :, 1] - y).min(1) < reach] if len(T) else T
    G = [geo(f"fitout_{level}.glb", extra)] + ([geo(f"bld_{level}.glb", extra), geo("bld_facade_L01.glb" if level == "L01" else "bld_facade_typ.glb", extra)] if shell else [])
    for i, f in enumerate(G):
        if not f: continue
        for n, m, T, _ in Glb(f).prims(lambda n: "proxy" not in n and (i > 0 or f"/{layout}" in n)):
            if i and len(T) > 4000 and ("slab" in n): continue
            T = T if len(T) < 60 else near(T); g = "glass" in m; R.add(T, colour(mats, m) if not g else np.array([.55, .72, .70]), shade=not m.startswith("led"), glass=.10 if g else 0.0)
    for off, L in lay.items():
        q = L.get(layout) if isinstance(L, dict) else None
        if not isinstance(q, dict): continue
        P = [(a, X, Y, r, w, 0.0) for a, X, Y, r, w, _ in door_items(q, cat)]
        if furniture: P += [(i["id"], *i["p"][:2], i.get("rot") or 0, None, i.get("z") or 0.0) for i in q.get("items") or [] if i.get("p")]
        for a, X, Y, r, w, z in P:
            if math.hypot(X - x, Y - y) > reach * .7: continue
            for m, T in place(a, X, Y, r, w, cat, lod=1 if w is None else 0, z=z): g = "glass" in m; R.add(T, colour(mats, m), glass=.10 if g else 0.0)
    R.image().save(out); return R


def main():
    a = argparse.ArgumentParser(); a.add_argument("what", choices=("plan", "room")); a.add_argument("level"); a.add_argument("out"); a.add_argument("nums", nargs="*", type=float); a.add_argument("--ppm", type=float, default=60); a.add_argument("--z", type=float, default=1.2)
    a.add_argument("--layout", default="plan"); a.add_argument("--geo"); a.add_argument("--office"); a.add_argument("--eye", type=float, default=1.6); a.add_argument("--pitch", type=float, default=-4); a.add_argument("--fov", type=float, default=65); a.add_argument("--size", default="960x600"); a.add_argument("--no-furniture", action="store_true"); a = a.parse_args()
    if a.what == "plan": print(plan(a.level, a.out, a.nums or None, a.ppm, a.z, a.layout, a.geo, a.office))
    else: room(a.level, a.out, *a.nums[:3], eye=a.eye, pitch=a.pitch, fov=a.fov, size=tuple(map(int, a.size.split("x"))), layout=a.layout, extra=a.geo, furniture=not a.no_furniture)


if __name__ == "__main__": main()
