"""Quick look at GLBs without a browser: contact sheets drawn by the software renderer in street_fast.c (sun with shadows, analytic sky, vertex occlusion, optional textures).

    python3 street_view.py --ids lamp_double,traffic_light --views q,f,l,t --out sheet.png
    python3 street_view.py --shots shots.json --out sheet.png        [{ "items": [{ "glb", "p": [x, y, z], "rot", "s", "lod" }], "cam", "look" | "dir", "fov", "ortho", "label", "time", "mode" }]
options: --lod 0|1|2, --tile 640x480, --cols 4, --ss 2, --time day|dusk, --mode pbr|clay|ao|back (back: faces seen from behind are red), --fov, --look x,y,z, --cam x,y,z, --zoom 1.0, --bg on|off
Textures: PNG masters <folder>/<set>/{albedo,normal,arh}.png in STREET_TEX (several folders with ':'), optional.
"""
import ctypes, json, os, struct, sys
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw, ImageFont
import street_kit as K

CT = {5120: "i1", 5121: "u1", 5122: "<i2", 5123: "<u2", 5125: "<u4", 5126: "<f4"}; NC = dict(SCALAR=1, VEC2=2, VEC3=3, VEC4=4); TS = 256
VIEWS = dict(q=(.62, .8, .38), Q=(-.62, .8, .38), b=(-.62, -.8, .38), B=(.62, -.8, .38), f=(0, 1, .1), k=(0, -1, .1), l=(-1, 0, .1), r=(1, 0, .1), t=(0, .001, 1), u=(.5, .7, -.5), e=(.35, 1, .02))


def load(path):
    """GLB -> {node name: dict(P, N, U, C, M)} triangle soups, z up"""
    b = Path(path).read_bytes(); n = struct.unpack("<I", b[12:16])[0]; J = json.loads(b[20:20 + n]); B = b[28 + n:]; out = {}
    def acc(i): a = J["accessors"][i]; v = J["bufferViews"][a["bufferView"]]; t = np.dtype(CT[a["componentType"]]); k = NC[a["type"]]; o = v.get("byteOffset", 0) + a.get("byteOffset", 0); st = v.get("byteStride") or t.itemsize * k; x = np.lib.stride_tricks.as_strided(np.frombuffer(B, "u1", st * (a["count"] - 1) + t.itemsize * k, o), (a["count"], t.itemsize * k), (st, 1)).copy().view(t).reshape(-1, k).astype(np.float32); return x / np.iinfo(t).max if a.get("normalized") else x
    for nd in J["nodes"]:
        if "mesh" not in nd: continue
        q = []; tr = np.array(nd.get("translation", (0, 0, 0)), np.float32)
        for pr in J["meshes"][nd["mesh"]]["primitives"]:
            A = pr["attributes"]; ix = acc(pr["indices"]).astype(int).reshape(-1, 3); up = lambda v: np.stack([v[:, 0], -v[:, 2], v[:, 1]], 1); P = up(acc(A["POSITION"]) + tr)[ix]; c = acc(A["COLOR_0"]) if "COLOR_0" in A else np.ones((len(acc(A["POSITION"])), 4), np.float32)
            c = np.c_[c, np.ones(len(c), np.float32)] if c.shape[1] == 3 else c; q.append(dict(P=P, N=up(acc(A["NORMAL"]))[ix], U=acc(A["TEXCOORD_0"])[ix] if "TEXCOORD_0" in A else np.zeros((len(ix), 3, 2), np.float32), C=c[ix], M=[J["materials"][pr["material"]]["name"]] * len(ix)))
        out[nd["name"]] = {k: (sum((x[k] for x in q), []) if k == "M" else np.concatenate([x[k] for x in q])) for k in "PNUCM"}
    return out


_tex = {}
def texture(name):
    if name in _tex: return _tex[name]
    for d in (os.environ.get("STREET_TEX") or "").split(":"):
        p = Path(d) / name
        if d and (p / "albedo.png").exists():
            g = lambda f, m: np.asarray(Image.open(p / f).convert(m).resize((TS, TS), Image.LANCZOS), np.float32) / 255; a = g("albedo.png", "RGB"); a = np.where(a <= .04045, a / 12.92, ((a + .055) / 1.055) ** 2.4); nm = g("normal.png", "RGB") * 2 - 1; h = g("arh.png", "RGB"); _tex[name] = np.concatenate([a, nm[..., :2], h[..., :2]], 2).astype(np.float32); return _tex[name]
    _tex[name] = None; return None


def tonemap(x):
    """filmic curve close to the look of the app at neutral exposure"""
    x = np.maximum(x, 0) * 1.05; y = (x * (2.51 * x + .03)) / (x * (2.43 * x + .59) + .14); y = np.clip(y, 0, 1); return np.where(y <= .0031308, y * 12.92, 1.055 * y ** (1 / 2.4) - .055)


def render(items, W, H, cam=None, look=None, dir=None, fov=30, ortho=0, time="day", mode="pbr", ss=2, zoom=1.0, floor=True, sun=None, floor_z=0.0, ev=1.0, bg=True):
    S = []
    for it in items:
        L = load(it["glb"]); s = L.get(f"LOD{it.get('lod', 0)}") or next(iter(L.values())); a = np.radians(it.get("rot", 0)); R = np.array([[np.cos(a), -np.sin(a), 0], [np.sin(a), np.cos(a), 0], [0, 0, 1]], np.float32); S.append((s["P"] @ R.T * it.get("s", 1) + np.array(it.get("p", (0, 0, 0)), np.float32), s["N"] @ R.T, s["U"], s["C"], s["M"]))
    P, N, U, C = (np.concatenate([x[i] for x in S]).astype(np.float32) for i in range(4)); M = sum((x[4] for x in S), []); lo, hi = P.reshape(-1, 3).min(0), P.reshape(-1, 3).max(0); c = np.array(look if look is not None else (lo + hi) / 2, float); r = np.linalg.norm(hi - lo) / 2
    fw = None
    if cam is None: d = np.array(VIEWS[dir] if isinstance(dir, str) else dir or VIEWS["q"], float); d /= np.linalg.norm(d); eye = c + d * (r / np.sin(np.radians(fov / 2)) * 1.0 / zoom)
    else: eye = np.array(cam, float)
    fw = c - eye; fw /= np.linalg.norm(fw); rt = np.cross(fw, (0, 0, 1)); rt = np.array([1., 0, 0]) if np.linalg.norm(rt) < 1e-3 else rt / np.linalg.norm(rt); up = np.cross(rt, fw)
    ids = list(dict.fromkeys(M)); mi = {m: i for i, m in enumerate(ids)}; T, tl, rows = [], [], []; dusk = time == "dusk"
    for m in ids:
        d = K.MATS.get(m) or dict(color="#ff00ff"); col = np.array(K.srgb(d.get("color", "#cccccc")), np.float32); s = np.array([x == m for x in M]); tx = -1
        if mode == "clay": col[:] = .5; d = dict(rough=.75)
        elif d.get("set"):
            t = texture(d["set"])
            if t is not None: tx = len(T); T.append(t); tl.append(d.get("tile", 1))
            elif d.get("avg"): col = np.array(d["avg"], np.float32)
        C[s, :, :3] = (1 if mode == "clay" else C[s, :, :3]) * col; e = d.get("emit"); em = np.array(K.srgb(e["color"])) * min(e["knits"], 60) * (1 if dusk or e["channel"] not in ("street", "vehicle", "facade") else .0) * .35 if e else np.zeros(3)
        if mode == "ao": C[s, :, :3] = C[s, :, 3:4]
        fl = d.get("flags") or []; rows.append([d.get("rough", .7), d.get("metal", 0), d.get("spec", .5), *em, 3 if d.get("glass") else 1 if "two_sided" in fl or "foliage" in fl else 0, tx])
    if mode == "back":
        ctr = P.mean(1); V = eye - ctr; g = np.cross(P[:, 1] - P[:, 0], P[:, 2] - P[:, 0]); bk = (g * V).sum(1) < 0; C[..., :3] = np.where(bk[:, None, None], np.array([1, 0, 0]), np.array([.35, .35, .35])); against = ((N * g[:, None]).sum(2) < 0).any(1); C[against, :, :3] = (1, .7, 0); rows = [[.8, 0, .2, 0, 0, 0, 1, -1] for _ in rows]
    mt = np.array([mi[m] for m in M], np.int32)
    if floor:
        q = max(r * 14, 6); g = np.array([[(-q, -q), (q, -q), (q, q)], [(-q, -q), (q, q), (-q, q)]], np.float32) + c[:2].astype(np.float32); G = np.dstack([g, np.full((2, 3), floor_z - .002, np.float32)]); P = np.r_[P, G]; N = np.r_[N, np.tile(np.array([0, 0, 1], np.float32), (2, 3, 1))]; U = np.r_[U, g]; C = np.r_[C, np.tile(np.array([.2, .195, .185, 1], np.float32), (2, 3, 1))]; rows.append([.9, 0, .4, 0, 0, 0, 2, -1]); mt = np.r_[mt, [len(rows) - 1] * 2].astype(np.int32)
    sd = np.array(sun or ((-.75, .55, .22) if dusk else (.55, .62, .72)), float); sd /= np.linalg.norm(sd); li = [*sd, *((.55, .33, .18) if dusk else (3.3, 3.05, 2.7)), *((.34, .27, .25) if dusk else (.62, .72, .86)), *((.05, .09, .18) if dusk else (.16, .32, .66)), *((.05, .05, .055) if dusk else (.22, .21, .19))]
    f = lambda a: np.ascontiguousarray(a, np.float32); p, n, u, cc, rw, cm, l = f(P), f(N), f(U), f(C), f(rows), f([*eye, *rt, *up, *fw, np.tan(np.radians(fov / 2)), ortho / 2]), f(li); tx = f(np.stack(T)) if T else f(np.zeros((1, 1, 1, 7))); ti = f(tl or [1]); out = np.zeros((H, W, 4), np.float32)
    K.fast().st_render(K.fp(p), K.fp(n), K.fp(cc), K.fp(u), K.fp(mt, ctypes.c_int), len(p), K.fp(rw), K.fp(cm), K.fp(l), K.fp(tx), K.fp(ti), TS, W, H, ss, 2048, K.fp(out)); img = (tonemap(out[..., :3] * ev * (1.6 if dusk else 1)) * 255).astype("u1"); return Image.fromarray(img), len(P) - 2 * floor, hi - lo


def sheet(shots, W=640, H=480, cols=4, out="sheet.png", ss=2):
    rows = -(-len(shots) // cols); im = Image.new("RGB", (W * cols, H * rows), "#777"); d = ImageDraw.Draw(im)
    try: ft = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 13)
    except OSError: ft = None
    for i, s in enumerate(shots):
        lab = s.pop("label", None); t, n, sz = render(W=W, H=H, ss=s.pop("ss", ss), **s); x, y = i % cols * W, i // cols * H; im.paste(t, (x, y)); lab = (lab or "+".join(Path(q["glb"]).stem for q in s["items"][:3])) + f"  {n}  {sz[0]:.2f} x {sz[1]:.2f} x {sz[2]:.2f}"; d.rectangle((x, y, x + d.textlength(lab, ft) + 10, y + 19), fill="#222"); d.text((x + 5, y + 2), lab, fill="#fff", font=ft); d.rectangle((x, y, x + W - 1, y + H - 1), outline="#555")
    Path(out).parent.mkdir(parents=True, exist_ok=True); im.save(out, quality=93); print(out, im.size)


if __name__ == "__main__":
    a, k = {}, None
    for x in sys.argv[1:]:
        if x.startswith("--"): k = x[2:]; a[k] = True
        elif k: a[k] = x; k = None
    v3 = lambda q: [float(t) for t in a[q].split(",")] if q in a else None; W, H = map(int, a.get("tile", "640x480").split("x")); glb = lambda i: i if "/" in i else str(K.OUT / f"{i}.glb")
    if "shots" in a:
        S = json.loads(Path(a["shots"]).read_text() if os.path.exists(a["shots"]) else a["shots"])
        for s in S: [q.update(glb=glb(q["glb"])) for q in s["items"]]
    else:
        ids = [q for i in a["ids"].split(",") for q in (sorted(p.stem for p in K.OUT.glob(i + ".glb")) if "*" in i else [i])]; S = [dict(items=[dict(glb=glb(i), lod=int(l))], dir=v, label=f"{i} {v} L{l}") for i in ids for v in a.get("views", "q").split(",") for l in str(a.get("lod", 0)).split(",")]
    for s in S:
        for q in ("time", "mode"): s.setdefault(q, a.get(q, dict(time="day", mode="pbr")[q]))
        for q in ("fov", "zoom", "ortho", "ev"):
            if q in a: s.setdefault(q, float(a[q]))
        for q in ("cam", "look", "sun"):
            if q in a: s.setdefault(q, v3(q))
        if a.get("floor") == "off": s["floor"] = False
    sheet(S, W, H, int(a.get("cols", min(4, len(S)))), a.get("out", "sheet.png"), int(a.get("ss", 2)))
