"""Packs everything of the far view: status/assets/far/far.bin.gz (one gzip file: JSON header + typed arrays) and KTX2 textures.

    python3 far_build.py pack                 terrain, city, trees, lights, lines, facade tiles, skyline -> far.bin.gz
    python3 far_build.py tex 0 1 2 3 cards    textures (levels that are not painted at full size yet are taken from a 1024 px draft with --draft)

far.bin.gz, unpacked: u32 length of the header, header {name: [type, offset, count, itemsize]} + "meta", padded to 16 bytes, arrays little endian.
"""
import gzip, json, math, os, shutil, struct, subprocess, sys, tempfile
from pathlib import Path
import cv2, numpy as np

HERE = Path(__file__).resolve().parent; sys.path[:0] = [str(HERE), str(HERE.parent / "textures")]
from far_osm import CACHE
import frames as FR
OUT = Path(os.environ.get("FAR_OUT") or HERE.parents[1] / "assets/far"); SITE = HERE.parents[1] / "data/site"; BASISU = Path(os.environ.get("BASISU", CACHE.parent / "texcache/bin/basisu"))


def put(src, dst):
    """a page that is being loaded sees the old file or the new one, never half of it"""
    n = Path(dst).with_name("." + Path(dst).name + ".new"); shutil.copyfile(src, n); n.replace(dst)


def basisu(img, dst, *opt, mips=True):
    """img: uint8 RGB(A), row 0 = top of the picture = v 1 (stored bottom-up, uploaded without a flip)"""
    with tempfile.TemporaryDirectory(dir=CACHE / "work") as t:
        f = Path(t) / "a.png"; cv2.imwrite(str(f), cv2.cvtColor(img[::-1], cv2.COLOR_RGBA2BGRA if img.shape[2] == 4 else cv2.COLOR_RGB2BGR), [cv2.IMWRITE_PNG_COMPRESSION, 1])
        p = subprocess.run([str(BASISU), "-ktx2", "-max_threads", os.environ.get("JOBS", "2"), *(["-mipmap"] if mips else []), *map(str, opt), "-file", str(f), "-output_file", str(Path(t) / "o.ktx2")], capture_output=True, text=True)
        if p.returncode or not (Path(t) / "o.ktx2").exists(): sys.exit(p.stdout[-2000:] + p.stderr[-2000:])
        put(Path(t) / "o.ktx2", dst)
    print(Path(dst).name, img.shape, round(Path(dst).stat().st_size / 1e6, 2), "MB", flush=True)


def chain(levels, dst, *opt):
    """ready-made mip levels, uint8 RGBA, row 0 = top of the picture; the encoder comes from pipeline/textures/int/build_native.sh"""
    with tempfile.TemporaryDirectory(dir=CACHE / "work") as t:
        f = Path(t) / "a.raw"; f.write_bytes(b"TXR1" + struct.pack("<I", len(levels)) + b"".join(struct.pack("<II", a.shape[1], a.shape[0]) + np.ascontiguousarray(a[::-1]).tobytes() for a in levels))
        p = subprocess.run([str(BASISU.with_name("ktxenc")), "enc", str(f), str(Path(t) / "o.ktx2"), "--uastc", "--plain", "--alpha", *map(str, opt), "--threads", os.environ.get("JOBS", "2")], capture_output=True, text=True)
        if p.returncode or not (Path(t) / "o.ktx2").exists(): sys.exit(p.stdout[-2000:] + p.stderr[-2000:])
        put(Path(t) / "o.ktx2", dst)
    print(Path(dst).name, len(levels), "levels", round(Path(dst).stat().st_size / 1e6, 2), "MB", flush=True)


def tex(names, draft):
    import far_ground as g
    for k in names:
        if k == "cards":
            import far_treecards as c
            L = c.levels(np.load(CACHE / "work/cards_rgb.npy"), np.load(CACHE / "work/cards_nrm.npy")); q = lambda v: np.uint8(np.clip(v, 0, 1) * 255 + .5)
            chain([np.dstack([g.srgb8(a[..., :3] * 2.5, False), q(c.stored(a[..., 3]))]) for a, _ in L], OUT / "cards_rgb.ktx2", "--srgb", "--rdo", 1.0); chain([q(np.dstack([n[..., :3] * .5 + .5, n[..., 3]])) for _, n in L], OUT / "cards_nrm.ktx2", "--rdo", 1.5); continue
        k = int(k)
        if draft: z = np.load(CACHE / "work/trees.npz"); C, M = g.paint(k, np.c_[z["p"][:, :2], z["r"]], 1024); M = {a: np.uint8(b * 255) for a, b in M.items()}
        else: C, M = g.join(k) if (CACHE / f"work/gnd{k}_0.npz").exists() else g.paint(k)
        if k > 1: M["water"] = np.maximum(M["water"], g.sea(k, C.shape[0]))
        a = np.where(M["water"] > 127, 255, np.minimum(M["wood"] // 2, 110)).astype(np.uint8) if k < 2 else np.maximum(M["water"], 0).astype(np.uint8); basisu(np.dstack([g.srgb8(C * SCALE[k], True), a]), OUT / f"gnd{k}.ktx2", "-etc1s", "-q", 160 if k == 0 else 140, "-comp_level", 1 if draft else 2)


CARS = 920.                                                   # parked cars farther than this are only painted on the ground (metres from the building)
SCALE = [2.0, 2.0, 2.0, 2.0]                                  # stored reflectance = real * scale (dark ground uses the range of 8 bit better)


def tree_pick(z):
    """random number of a tree, which also picks its picture: the upper half shows the wide form of cypresses and palms"""
    q = np.random.default_rng(2).integers(0, 256, len(z["s"])); r = z["r"] / z["h"]; w = np.where(z["s"] == 4, r > .104, r > .24); return np.where((z["s"] == 4) | (z["s"] == 6), q % 128 + 128 * w, q)


def lights(T, masts=False):
    """street lamps along the roads (x, y, z of the lamp, strength), thinned with the distance; house lights far away are derived in the browser"""
    from far_ground import geo, width
    from far_terrain import drop, CENTRE
    from shapely.geometry import LineString
    from far_ground import URBAN
    from shapely import STRtree, points
    from scipy.spatial import cKDTree
    P = []; rng = np.random.default_rng(8); town = STRtree([g for k, t, g in geo()["area"] if k in URBAN]); homes = cKDTree([g.centroid.coords[0] for t, g in geo()["building"]])
    for t, p in geo()["road"]:
        h = t["highway"]; d = np.hypot(*(p - CENTRE).T).min()
        if h in ("track", "service", "busway") and d > 700 or h == "track" or t.get("lit") == "no" or d > 12000: continue
        big = h in ("motorway", "trunk", "primary", "secondary", "motorway_link", "trunk_link", "primary_link"); step = (42 if big else 33) * (1 if d < 3000 else 1.7 if d < 6000 else 2.6 if big else 4); L = LineString(p); w = width(t)[0] / 2 + .8
        S_ = np.arange(step * rng.random(), L.length, step)
        if not big and t.get("lit") != "yes" and len(S_): q = np.array([L.interpolate(s).coords[0][:2] for s in S_]); k = homes.query_ball_point(q, 60, return_length=True) >= 5; k[town.query(points(q), predicate="within")[0]] = True; S_ = S_[k]   # no lamps in the woods and fields
        for s in S_:
            a, b = np.array(L.interpolate(s).coords[0]), np.array(L.interpolate(min(L.length, s + 1)).coords[0]); v = b - a; n = np.hypot(*v); v = np.array([-v[1], v[0]]) / n if n > .1 else np.array([0, 1.]); q = a + v * w * (1 if int(s / step) % 2 or big else -1); P.append((*q, *((13.5, 2.2) if t.get("ref") == "75" else (11., 1.6) if big else (7.5, .8))))
    from far_ground import extra, to_b
    for e, n, h, c in extra().get("lamps", []): P.append((*to_b([[e, n]])[0], h, c))   # yards, bus depot, training pitch
    P = np.array(P); d = np.hypot(*(P[:, :2] - CENTRE).T); k = (d > 160); P, d = P[k], d[k]; H = P[:, 2].copy(); P[:, 2] += T.z(P[:, 0], P[:, 1]) - drop(d); return (P.astype("f4"), H) if masts else P.astype("f4")


def doubled(P):
    """lamps that the model of the neighbourhood shows itself, with mast and light (they stay in the list: their place in it decides their colour; the map of light on the ground needs them)"""
    from scipy.spatial import cKDTree
    q = np.array([x["p"][:2] for x in json.loads((SITE / "objects.json").read_text())["street"] if x["asset"].startswith(("lamp_", "stadium"))]); return cKDTree(q).query(P[:, :2])[0] <= 26


def shades(T):
    """rough blocks of what the neighbours' team draws and of STATUS itself: they only throw shadows on the far ground (footprints, foot height, top)"""
    from shapely.geometry import Polygon
    P, S, R = [], [0], []
    for b in json.loads((SITE / "objects.json").read_text())["buildings"]:
        p = np.array(b["poly"], float); q = Polygon(p).simplify(.4); p = np.asarray(q.exterior.coords)[:-1] if q.geom_type == "Polygon" and not q.is_empty else p; p = p if Polygon(p).exterior.is_ccw else p[::-1]; z = b["ground_dz"]; P.append(p); S.append(S[-1] + len(p)); R.append([z - 1, z, b["z_top"]])
    for p, t in (([[0, 0], [71, 0], [71, 28], [0, 28]], 45.9), ([[6, 7], [26, 7], [26, 27.5], [6, 27.5]], 49.3), ([[30, 7], [60.5, 7], [60.5, 18], [30, 18]], 49.3)): P.append(np.array(p, float)); S.append(S[-1] + 4); R.append([-3, 0, t])
    n = len(R); r = np.zeros((n, 10), "f4"); r[:, :3] = R; r[:, 6] = 9999; r[:, 7] = 3; return np.concatenate(P).astype("<f4"), np.array(S, "<u4"), r


def lamp_map(L, half=2048., n=1024):
    """illuminance of the street lamps on the ground (lux), square-root coded: warm (sodium) and white lamps apart"""
    out = np.zeros((2, n, n), np.float32); q = 2 * half / n
    for i, (x, y, z, s) in enumerate(L):
        u, v = (x - 40 + half) / q - .5, (17.5 + half - y) / q - .5
        if not (-9 < u < n + 9 and -9 < v < n + 9): continue
        h = 10.5 if s > 1 else 7.; I = 3300. if s > 1 else 1500.; r = int(math.ceil(34 / q)); i0, j0 = int(round(v)), int(round(u)); a, b = np.arange(max(0, i0 - r), min(n, i0 + r + 1)), np.arange(max(0, j0 - r), min(n, j0 + r + 1))
        if not len(a) or not len(b): continue
        d2 = ((a[:, None] - v) ** 2 + (b[None] - u) ** 2) * q * q + 1.5; out[1 if (i * 7919) % 100 < 45 else 0][np.ix_(a, b)] += I * h / (h * h + d2) ** 1.5 * np.clip(1.15 - np.sqrt(d2) / 34, 0, 1)
    return np.uint8(np.clip(np.sqrt(out / 80.), 0, 1) * 255 + .5).transpose(1, 2, 0)[::-1]


def heights(T):
    """ground heights for the navigation (dm): 256 x 256 cells of 4 m and of 48 m around the building"""
    out = []
    for half, n in ((512., 257), (6144., 257)): g = np.linspace(-half, half, n); X, Y = np.meshgrid(40 + g, 17.5 + g); out.append(np.int16(np.round(T.z(X, Y) * 10)))
    return np.stack(out)


def pack():
    from far_terrain import terrain, horizon, en2b_np, b2en_np, drop
    T = terrain(); A = {}; m = np.load(CACHE / "work/terrain_mesh.npz"); V, N, t = m["V"], m["N"], m["t"]
    order = np.argsort(np.floor(((np.arctan2(V[t].mean(1)[:, 1] - 14, V[t].mean(1)[:, 0] - 35) + 2 * np.pi) % (2 * np.pi)) / (np.pi / 3)) * 1e6 + np.hypot(V[t].mean(1)[:, 0], V[t].mean(1)[:, 1]) / 1e2, kind="stable"); t = t[order]       # six sectors, near to far
    sec = np.floor(((np.arctan2(V[t].mean(1)[:, 1] - 14, V[t].mean(1)[:, 0] - 35) + 2 * np.pi) % (2 * np.pi)) / (np.pi / 3)).astype(int); A["ter_p"] = V.astype("<f4"); A["ter_n"] = np.int8(np.round(np.c_[N, np.zeros(len(N))] * 127)); A["ter_i"] = t.astype("<u4"); A["ter_s"] = np.searchsorted(sec, np.arange(7)).astype("<u4")
    A["horizon"] = m["H"].astype("<f4"); c = np.load(CACHE / "work/city.npz"); A["city_p"] = c["p"].astype("<f4"); A["city_s"] = c["start"].astype("<u4"); A["city_r"] = c["rec"].astype("<f4"); A["city_c"] = c["col"]
    z = np.load(CACHE / "work/trees.npz"); A["tree"] = np.c_[z["p"], z["h"]].astype("<f4"); A["tree_a"] = np.c_[np.clip(z["r"] / 12 * 255, 0, 255), z["s"], z["v"] * 255, tree_pick(z)].astype("u1"); A["fac"] = np.load(CACHE / "work/facades.npy"); A["lamp"] = lights(T); A["lampmap"] = lamp_map(A["lamp"]); A["lamp"][doubled(A["lamp"]), 2] = -9900.; A["shade_p"], A["shade_s"], A["shade_r"] = shades(T); A["hgt"] = heights(T).astype("<i2")
    if (CACHE / "work/sunvis.npy").exists(): A["sunvis"] = np.load(CACHE / "work/sunvis.npy")
    if (CACHE / "work/marks.npz").exists():
        mk = np.load(CACHE / "work/marks.npz"); near = np.hypot(mk["car"][:, 0] - 35, mk["car"][:, 1] - 14) < CARS
        for k, v in mk.items(): A["mk_" + k] = v[near] if k in ("car", "car_a") else v
    H, o = {}, 0
    for k, v in A.items(): H[k] = [v.dtype.str.lstrip("<|"), o, int(v.size), int(v.size // len(v)) if len(v) else 1]; o += (v.nbytes + 15) & ~15
    H["meta"] = dict(origin=FR._F["origin_local_EN"], centre=[35.0, 14.0], ground=[[40.0, 17.5], [512, 2048, 12288, 49152]], scale=SCALE, facades=list(A["fac"].shape)); h = json.dumps(H).encode(); h += b" " * ((-(len(h) + 4)) % 16); raw = struct.pack("<I", len(h)) + h + b"".join(v.tobytes() + b"\0" * (-v.nbytes % 16) for v in A.values()); OUT.mkdir(exist_ok=True); f = OUT / "far.bin.gz"; g = CACHE / "work/far.bin.gz"; g.write_bytes(gzip.compress(raw, 9, mtime=0)); put(g, f)
    print("far.bin.gz", round(len(raw) / 1e6, 2), "MB ->", round(f.stat().st_size / 1e6, 2), "MB", {k: v.shape for k, v in A.items()})


if __name__ == "__main__":
    a = sys.argv[1:]
    if a[:1] == ["pack"]: pack()
    elif a[:1] == ["tex"]: tex([k for k in a[1:] if not k.startswith("--")], "--draft" in a)
