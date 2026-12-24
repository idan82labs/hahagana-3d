"""Atlas of the people: heads, hands and limbs of twelve skins, eyes, hair, shoes, small things -> assets/plants/atlas_people_{albedo,normal,arh}.ktx2

    python3 atlas.py compose        pictures of the CC0 skins, hair and shoes -> one atlas in $PEOPLE_TMP/atlas (brows, lashes, beards, sneakers are painted here)
    python3 atlas.py encode         KTX2 with own mip levels
Each cell copies one rectangle of a source picture, so the texture coordinates of a part follow by scaling: cell(name)(uv of the source, v down) -> uv of the atlas.
"""
import hashlib, inspect, json, os, struct, subprocess, sys
import numpy as np
from PIL import Image
from kit import ROOT, TMP, PACK, F32, Bvh, normals, unit, smoothstep
from body import Body, base, bound

N = 2048; PAD = 5; OUT = TMP / "atlas"; HEAD = (.6290, .1340, .9965, .8640); HAND = (.3590, .7980, .5580, .9990); LIMB = (.0, .018, .765, .868); S2L = lambda c: np.where(c <= .04045, c / 12.92, ((np.maximum(c, 0) + .055) / 1.055) ** 2.4); L2S = lambda c: np.where(c <= .0031308, c * 12.92, 1.055 * np.maximum(c, 1e-9) ** (1 / 2.4) - .055)
SK = {"ycm": "young_caucasian_male/young_lightskinned_male_diffuse", "ycm2": "young_caucasian_male2/young_lightskinned_male_diffuse2", "mcm": "middleage_caucasian_male/middleage_lightskinned_male_diffuse", "ocm": "old_caucasian_male/old_lightskinned_male_diffuse", "yam": "young_african_male/young_darkskinned_male_diffuse", "mam": "middleage_asian_male/middleage_lightskinned_male_diffuse2",
      "ycf": "young_caucasian_female/young_lightskinned_female_diffuse", "ycf2": "young_caucasian_female2/young_lightskinned_female_diffuse2", "mcf": "middleage_caucasian_female/middleage_lightskinned_female_diffuse", "ocf": "old_caucasian_female/old_lightskinned_female_diffuse", "yaf": "young_african_female/young_darkskinned_female_diffuse", "maf": "middleage_asian_female/middleage_lightskinned_female_diffuse2"}
# face: skin, brows (file, colour, strength), beard (0 none … 1 full, colour), stubble, lips (tint, strength), saturation and brightness of the skin
FACES = {
    "m1": dict(skin="mcm", brow="006", hair=(.045, .032, .024), stubble=.42, sat=.84, root="short02"), "m2": dict(skin="ycm", brow="009", hair=(.030, .021, .016), beard=.92, sat=.88, root="culturalibre_hair_02"), "m3": dict(skin="ocm", brow="005", hair=(.30, .28, .26), stubble=.18, sat=.82, root="short04"),
    "m4": dict(skin="ycm2", brow="006", hair=(.030, .022, .017), beard=.80, sat=.86, root="short01"), "m5": dict(skin="yam", brow="009", hair=(.012, .010, .009), stubble=.35, sat=.78), "m6": dict(skin="mam", brow="005", hair=(.055, .042, .032), stubble=.30, sat=.85, root="short01"),
    "f1": dict(skin="ycf2", brow="001", hair=(.040, .026, .018), lips=((.52, .16, .15), .35), sat=.88, root="ponytail01"), "f2": dict(skin="ycf", brow="010", hair=(.060, .036, .022), lips=((.50, .15, .14), .28), sat=.86, root="long01"), "f3": dict(skin="mcf", brow="002", hair=(.14, .09, .055), lips=((.50, .12, .13), .40), sat=.84, root="toigo_curled_under_bob"),
    "f4": dict(skin="maf", brow="001", hair=(.030, .020, .015), lips=((.42, .11, .11), .40), sat=.88, root="toigo_blunt_bob"), "f5": dict(skin="yaf", brow="010", hair=(.012, .009, .008), lips=((.28, .07, .07), .30), sat=.72, root="afro01"), "f6": dict(skin="ocf", brow="002", hair=(.20, .17, .15), lips=((.48, .16, .16), .30), sat=.82, root="short04")}
HAIR = {"short01": 372, "short02": 372, "short04": 330, "culturalibre_hair_02": 360, "toigo_blunt_bob": 440, "long01": 420, "ponytail01": 420, "afro01": 330}
SAME = {"toigo_curled_under_bob": "toigo_blunt_bob"} # styles that share one picture
SHOES = {"oxford": ("shoes01", "shoes01_diffuse", 236), "black": ("shoes04", "shoes04_diffuse", 200), "sneaker": ("shoes05", None, 236), "runner": ("shoes05", None, 236), "flats": ("toigo_ballet_flats", "BalletFlats", 150)}


def pack(sizes, W, H):
    free, pos = [(0, 0, W, H)], {}
    for n, (w, h) in sorted(sizes.items(), key=lambda q: (-max(q[1]), -min(q[1]), q[0])):
        best = min(((min(fw - w, fh - h), max(fw - w, fh - h), y, x) for x, y, fw, fh in free if fw >= w and fh >= h), default=None)
        if best is None: raise SystemExit(f"atlas full at {n} {w}x{h}; {sum(a * b for a, b in sizes.values()) / W / H:.2f} of the area wanted")
        y, x = best[2:]; pos[n] = (x, y); new = []
        for fx, fy, fw, fh in free:
            if x >= fx + fw or x + w <= fx or y >= fy + fh or y + h <= fy: new.append((fx, fy, fw, fh)); continue
            if x > fx: new.append((fx, fy, x - fx, fh))
            if x + w < fx + fw: new.append((x + w, fy, fx + fw - x - w, fh))
            if y > fy: new.append((fx, fy, fw, y - fy))
            if y + h < fy + fh: new.append((fx, y + h, fw, fy + fh - y - h))
        free = []
        for r in sorted(set(new), key=lambda r: -r[2] * r[3]):
            if not any(r[0] >= q[0] and r[1] >= q[1] and r[0] + r[2] <= q[0] + q[2] and r[1] + r[3] <= q[1] + q[3] for q in free): free.append(r)
    return pos


_L = None
def cell(name):
    """uv of the source picture (v down, 0..1) -> uv of the atlas"""
    global _L
    if _L is None: _L = json.loads((OUT / "layout.json").read_text())
    c = _L[name]; x, y, w, h = c["at"]; a, b, d, e = c["src"]; return lambda uv: np.stack([(x + (uv[:, 0] - a) / (d - a) * w) / N, (y + (uv[:, 1] - b) / (e - b) * h) / N], 1).astype(F32)
def spot(name):
    """one point in the middle of a plain cell"""
    global _L
    if _L is None: cell("white")
    x, y, w, h = _L[name]["at"]; return np.array([(x + w / 2) / N, (y + h / 2) / N], F32)


def crop(im, src, size):
    W, H = im.size; return im.crop((int(src[0] * W), int(src[1] * H), int(np.ceil(src[2] * W)), int(np.ceil(src[3] * H)))).resize(size, Image.LANCZOS)


def raster(tri, attr, w, h):
    """triangles in pixels (n, 3, 2) with attributes (n, 3, k) -> picture (h, w, k), mask"""
    k = attr.shape[2]; o = np.zeros((h, w, k), F32); m = np.zeros((h, w), bool)
    for t, a in zip(tri, attr):
        x0, y0 = np.maximum(np.floor(t.min(0)).astype(int) - 1, 0); x1, y1 = np.minimum(np.ceil(t.max(0)).astype(int) + 1, (w - 1, h - 1))
        if x1 < x0 or y1 < y0: continue
        X, Y = np.meshgrid(np.arange(x0, x1 + 1) + .5, np.arange(y0, y1 + 1) + .5); d = (t[1, 1] - t[2, 1]) * (t[0, 0] - t[2, 0]) + (t[2, 0] - t[1, 0]) * (t[0, 1] - t[2, 1])
        if abs(d) < 1e-9: continue
        u = ((t[1, 1] - t[2, 1]) * (X - t[2, 0]) + (t[2, 0] - t[1, 0]) * (Y - t[2, 1])) / d; v = ((t[2, 1] - t[0, 1]) * (X - t[2, 0]) + (t[0, 0] - t[2, 0]) * (Y - t[2, 1])) / d; s = 1 - u - v; e = -.02; q = (u >= e) & (v >= e) & (s >= e)
        o[y0:y1 + 1, x0:x1 + 1][q] = (u[..., None] * a[0] + v[..., None] * a[1] + s[..., None] * a[2])[q]; m[y0:y1 + 1, x0:x1 + 1] |= q
    return o, m


def noise(h, w, seed, s=1.0, along=1.0):
    from scipy.ndimage import gaussian_filter
    q = gaussian_filter(np.random.default_rng(seed).standard_normal((h, w)), (s * along, s), mode="wrap"); return q / q.std()


_R = {}
def ref(sex):
    if sex not in _R: _R[sex] = _ref(sex)
    return _R[sex]
def _ref(sex):
    """a neutral head: position of every texel of the head chart, rim of the eyes, texture coordinates of the base points"""
    b = Body(sex, 35, .5, .5, 1.78 if sex == "m" else 1.66); v = np.stack([b.uv[:, 0], 1 - b.uv[:, 1]], 1); c = v[b.fw].mean(1); head = (c[:, 0] > .635) & (c[:, 1] > .137) & (c[:, 1] < .853); sock = (c[:, 0] < .16) & (c[:, 1] > .35) & (c[:, 1] < .47); uvp = np.zeros((b.nb, 2)); uvp[b.f[head].ravel()] = v[b.fw[head].ravel()]; rim = np.intersect1d(b.f[head], b.f[sock]); return b, head, v, uvp, rim


def faces(size):
    """(name, albedo linear, roughness) of the heads"""
    from scipy.spatial import cKDTree
    from scipy.ndimage import gaussian_filter
    w, h = size; W, H = w * 2, h * 2; R = {}; out = {}; code = "".join(inspect.getsource(f) for f in (faces, roots, raster, noise, grow)); (TMP / "cache/faces").mkdir(parents=True, exist_ok=True)
    keep = {n: TMP / "cache/faces" / (hashlib.sha1(f"{code}{size}{n}{sorted(d.items())}{SK[d['skin']]}".encode()).hexdigest()[:20] + ".npz") for n, d in FACES.items()} # a face that has not changed is not computed again
    for n, f in keep.items():
        if f.exists(): z = np.load(f); out[n] = (z["a"], z["r"])
    for sex in {n[0] for n in FACES if n not in out}:
        b, head, v, uvp, rim = ref(sex); to = lambda uv: np.stack([(uv[..., 0] - HEAD[0]) / (HEAD[2] - HEAD[0]) * W, (uv[..., 1] - HEAD[1]) / (HEAD[3] - HEAD[1]) * H], -1); P, M = raster(to(v[b.fw[head]]), b.p[b.f[head]], W, H); eye = b.head["eye.L"]; R[sex] = (b, P, M, uvp, rim, to, eye)
    for n, d in FACES.items():
        if n in out: continue
        b, P, M, uvp, rim, to, eye = R[n[0]]; im = crop(Image.open(PACK / "skins" / (SK[d["skin"]] + ".png")).convert("RGB"), HEAD, (W, H)); a = S2L(np.asarray(im, F32) / 255); g = a @ np.array([.3, .6, .1], F32); a = g[..., None] + (a - g[..., None]) * d["sat"]; hc = np.array(d["hair"], F32); x, y, z = np.abs(P[..., 0]), P[..., 1], P[..., 2]; seed = int(n[1]) + (10 if n[0] == "f" else 0)
        chin = b.tail["jaw"]; mouth = eye[2] - .60 * (eye[2] - chin[2])
        red = smoothstep(.10, .22, (np.asarray(im, F32)[..., 0] - np.asarray(im, F32)[..., 1]) / 255 - np.median((np.asarray(im, F32)[..., 0] - np.asarray(im, F32)[..., 1])[M]) / 255); lips = gaussian_filter(red * (np.abs(z - mouth) < .022) * (x < .034) * (y > eye[1] - .01), 1.0)
        if d.get("lips"): c, s = d["lips"]; k = (lips * s)[..., None]; a = a * (1 - k) + k * np.array(c, F32) * (a @ np.array([.3, .6, .1], F32))[..., None] / max(1e-3, float((a @ np.array([.3, .6, .1], F32))[lips > .5].mean() if (lips > .5).any() else .3)) * .9
        ear = -.012 + eye[1] - .085; side = smoothstep(eye[1] - .012, ear, y); linez = mouth + .012 + side * (eye[2] - mouth - .012); zone = smoothstep(linez + .008, linez - .006, z) * smoothstep(chin[2] - .055, chin[2] - .022, z) * smoothstep(ear - .004, ear + .016, y) * (1 - np.clip(lips * 1.6, 0, 1)); zone *= 1 - .9 * np.exp(-((x - .0) / .012) ** 2 - ((z - (mouth - .016)) / .006) ** 2) * .3
        cheek = np.exp(-((x - .036) / .016) ** 2 - ((z - (mouth + .018)) / .013) ** 2) * (y > eye[1] - .02); zone = zone * (1 - .85 * cheek)
        st = d.get("stubble", 0)
        if st: k = zone[..., None] * st * (.52 + .16 * noise(H, W, seed, .8)[..., None]).clip(0, 1); a = a * (1 - k) + (a * np.array([.42, .46, .52], F32) + hc * .3) * k
        if d.get("beard"): q = smoothstep(.12, .75, zone + .05 * noise(H, W, seed + 40, 1.0, 2.2)); k = (q * d["beard"] * (.92 + .10 * noise(H, W, seed + 41, .75, 2.5)).clip(.5, 1))[..., None]; a = a * (1 - k) + (hc * (1.25 + .30 * noise(H, W, seed + 42, .8, 3)[..., None]).clip(.5, 2.4) + a * .05) * k
        if d.get("scalp"): top = smoothstep(eye[2] + .055, eye[2] + .072, z + .25 * np.clip(eye[1] - .03 - y, 0, .1)); k = (top * d["scalp"] * (.9 + .2 * noise(H, W, seed + 43, .7)).clip(.3, 1))[..., None]; a = a * (1 - k) + (hc * 1.6 + a * .12) * k
        # brows: the cards of the CC0 set, drawn into the skin
        p, F, uv, FW, _ = bound(b, PACK / f"eyebrows/eyebrow{d['brow']}"); D = np.load(TMP / f"cache/parts/eyebrow{d['brow']}.npz"); q = np.einsum("nk,nkj->nj", D["w"] / D["w"].sum(1, keepdims=True), uvp[D["i"]]); o, m = raster(to(q[F]), uv[FW], W, H); t = np.asarray(Image.open(PACK / f"eyebrows/eyebrow{d['brow']}/eyebrow{d['brow']}.png").convert("RGBA").resize((512, 512), Image.LANCZOS), F32) / 255; i, j = np.clip(((1 - o[..., 1]) * 512).astype(int), 0, 511), np.clip((o[..., 0] * 512).astype(int), 0, 511); k = gaussian_filter(np.where(m, t[i, j, 3], 0), .6 if n[0] == "m" else 1.0)[..., None] * (.92 if n[0] == "m" else .66); a = a * (1 - k) + (hc * 1.15) * k
        if d.get("root"): k = roots(n[0], d["root"], W, H)[..., None] * (.95 + .05 * noise(H, W, seed + 44, .8, 4)[..., None]).clip(.75, 1); a = a * (1 - k) + (hc * (1.0 + .25 * noise(H, W, seed + 45, .7, 5)[..., None]).clip(.5, 1.8) + a * .02) * k
        # lashes: a dark line along the lids, stronger above
        r = b.p[rim]; r = r[np.abs(r[:, 0]) > .008]; dist = cKDTree(r).query(P[M])[0]; e = np.zeros((H, W), F32); e[M] = dist; e[~M] = 1; mid = eye[2] + .0005; up_ = smoothstep(mid - .002, mid + .003, z); k = np.exp(-(e / (.0014 if n[0] == "f" else .0015)) ** 2) * (.18 + .62 * up_) * (.95 if n[0] == "f" else .7); k = k[..., None]; a = a * (1 - k) + np.array([.018, .012, .010], F32) * k; sh = np.exp(-(e / .007) ** 2)[..., None] * .08; a = a * (1 - sh * np.array([.7, 1, 1.05], F32))
        a = grow(a, M.astype(F32)); rough = np.full((H, W), .56, F32) - .10 * lips + (.18 * zone * (d.get("beard", 0) > 0)); q8 = np.asarray(Image.fromarray((np.clip(L2S(a), 0, 1) * 255 + .5).astype(np.uint8)).resize((w, h), Image.LANCZOS), F32) / 255; out[n] = (S2L(q8), np.asarray(Image.fromarray((rough * 255).astype(np.uint8)).resize((w, h), Image.BILINEAR), F32) / 255); np.savez(keep[n], a=out[n][0], r=out[n][1])
    return out


def roots(sex, style, W, H):
    """shade of the hair roots on the scalp: where the hair of a style covers the skin, with a soft edge"""
    from scipy.ndimage import gaussian_filter, maximum_filter
    b, head, v, uvp, rim = ref(sex); w, h = W // 2, H // 2; to = lambda uv: np.stack([(uv[..., 0] - HEAD[0]) / (HEAD[2] - HEAD[0]) * w, (uv[..., 1] - HEAD[1]) / (HEAD[3] - HEAD[1]) * h], -1); nr = normals(b.p[:b.nb], b.f); o, m = raster(to(v[b.fw[head]]), np.concatenate([b.p[b.f[head]], nr[b.f[head]]], 2), w, h)
    p, F, uv, FW, _ = bound(b, PACK / "hair" / style); d = PACK / "hair" / style; f = [q for q in sorted(d.glob("*.png")) if not any(k in q.name.lower() for k in ("norm", "spec"))][0]; A = np.asarray(Image.open(f).convert("RGBA").resize((1024, 1024), Image.BILINEAR))[..., 3]; A = np.full_like(A, 255) if A.min() > 230 else A
    P, N_ = o[m][:, :3], unit(o[m][:, 3:]); B = Bvh(p, F); c = np.zeros(len(P), bool); org = P - N_ * .004; left = np.full(len(P), .034)
    for _ in range(5):
        t, q, r = B.rays(org, N_, .034); ok = (t >= 0) & (r < left); i = FW[np.maximum(t, 0)]; u = uv[i[:, 0]] * (1 - q[:, :1] - q[:, 1:]) + uv[i[:, 1]] * q[:, :1] + uv[i[:, 2]] * q[:, 1:]; a = A[np.clip(((1 - u[:, 1]) * 1024).astype(int), 0, 1023), np.clip((u[:, 0] * 1024).astype(int), 0, 1023)]; c |= ok & (a > 90); org = org + N_ * np.where(ok, r + 2e-5, 9)[:, None].astype(float); left = np.where(ok, left - r, 0)
    k = np.zeros((h, w), F32); k[m] = c
    from scipy.ndimage import grey_closing; k = grey_closing(k, (31, 31)) * m # no bald spots where the cards have gaps
    if style in ("long01", "toigo_blunt_bob", "toigo_curled_under_bob"): # hanging hair: only the scalp, not cheeks and neck
        e, ch = b.head["eye.L"], b.tail["jaw"]; k[m] *= P[:, 2] > np.interp(P[:, 1], e[1] + np.array([-.17, -.12, -.095, -.055, -.022, 0]), [ch[2] + .045, ch[2] + .055, e[2] + .012, e[2] + .024, e[2] + .050, e[2] + .056])
    k = gaussian_filter(maximum_filter(k, 3), 2.6); return np.asarray(Image.fromarray(k).resize((W, H), Image.BILINEAR), F32)


def iris(a, color):
    """natural colours: brown without red, hazel instead of green; whites a little brighter; a small light in every eye"""
    h, w = a.shape[:2]; y, x = np.mgrid[0:h, 0:w]; x, y = (x + .5) / w * .4 - .2, (y + .5) / h * .4 - .2; r = np.hypot(x, y); l = a @ np.array([.3, .6, .1], F32); k = smoothstep(.112, .100, r); tone = dict(brown=(1.75, .92, .46), green=(1.05, 1.02, .58), grey=(.92, 1.02, 1.10))[color]; m = float(l[(r < .095) & (r > .045)].mean()); lv = dict(brown=.075, green=.13, grey=.20)[color]
    ir = (l / m).clip(0, 2.2)[..., None] * lv * np.array(tone, F32); ir = ir * (1 - .45 * smoothstep(.080, .104, r))[..., None]; wh = l / float(l[r > .13].mean()); out = (wh.clip(.6, 1.15)[..., None] * np.array([.60, .555, .525], F32)) * (1 - k[..., None]) + ir * k[..., None]; g = np.exp(-(((x + .030) / .014) ** 2 + ((y + .034) / .014) ** 2) ** 2)[..., None] * .85; return out * (1 - g) + .85 * g


def relief(lum, s):
    """normal map from brightness (strands, seams)"""
    dx = np.gradient(lum, axis=1); dy = np.gradient(lum, axis=0); n = np.dstack([-dx * s, dy * s, np.ones_like(lum)]); return n / np.linalg.norm(n, axis=2, keepdims=True)


def grow(rgb, a):
    """colour under transparent texels: from the opaque neighbours"""
    from scipy.ndimage import gaussian_filter
    w = a.copy(); c = rgb * w[..., None]; o = rgb.copy(); hole = a < .35; acc, ww = c.copy(), w.copy()
    for s in (1, 2, 4, 8, 16): b = np.dstack([gaussian_filter(c[..., i], s) for i in range(3)]); bw = gaussian_filter(w, s); k = (bw > .02) & hole; o[k] = b[k] / bw[k][:, None]; hole &= ~k
    if hole.any(): o[hole] = (c.sum((0, 1)) / max(w.sum(), 1e-6))
    return o


def compose():
    from scipy.ndimage import gaussian_filter
    OUT.mkdir(parents=True, exist_ok=True); cells = {}; head = (256, 508); add = lambda n, src, size: cells.__setitem__(n, dict(src=[float(x) for x in src], size=[int(size[0]), int(size[1])]))
    for n in FACES: add("head_" + n, HEAD, head); add("hand_" + n, HAND, (128, 130)); add("limb_" + n, LIMB, (72, 80))
    for e in ("brown", "green", "grey"): add("eye_" + e, (.703 - .20, .295 - .20, .703 + .20, .295 + .20), (112, 112))
    ub = {}
    for h, s in HAIR.items():
        v = []
        for q in [h] + [a for a, e in SAME.items() if e == h]: p, F, uv, W, _ = bound(ref("f")[0], PACK / "hair" / q); v.append(np.stack([uv[:, 0], 1 - uv[:, 1]], 1)[W])
        ub[h] = np.concatenate(v); v = ub[h].reshape(-1, 2); lo, hi = np.clip(v.min(0) - .003, 0, 1), np.clip(v.max(0) + .003, 0, 1); r = (hi - lo); k = s / r.max(); add("hair_" + h, (*lo, *hi), np.maximum(8, np.round(r * k)))
    for n, (f, t, s) in SHOES.items():
        b = ref("f" if n == "flats" else "m")[0]; p, F, uv, W, _ = bound(b, PACK / "clothes" / f); v = np.stack([uv[:, 0], 1 - uv[:, 1]], 1)[np.unique(W)]; lo, hi = np.clip(v.min(0) - .003, 0, 1), np.clip(v.max(0) + .003, 0, 1); r = hi - lo; add("shoe_" + n, (*lo, *hi), np.round(r * s / r.max()))
    for n, s in (("white", (24, 24)), ("gloss", (24, 24)), ("metal", (24, 24)), ("screen", (96, 64)), ("keys", (112, 64)), ("card", (48, 64)), ("kippa", (112, 112)), ("strand", (160, 200)), ("grain", (128, 128))): add(n, (0, 0, 1, 1), s)
    pos = pack({n: ((c["size"][0] + 2 * PAD + 3) // 4 * 4, (c["size"][1] + 2 * PAD + 3) // 4 * 4) for n, c in cells.items()}, N, N); A = np.zeros((N, N, 4), F32); A[..., :3] = .3; A[..., 3] = 1; Q = np.zeros((N, N, 3), F32); Q[..., 2] = 1; M = np.zeros((N, N, 3), F32); M[..., 0] = 1; M[..., 1] = .5
    for n, c in cells.items(): c["at"] = [pos[n][0] + PAD, pos[n][1] + PAD, *c["size"]]
    def put(n, rgb, a=None, nor=None, rough=None, occ=None, tr=0.0):
        x, y, w, h = cells[n]["at"]; s = np.s_[y - PAD:y + h + PAD, x - PAD:x + w + PAD]; e = lambda q: np.pad(np.broadcast_to(np.asarray(q, F32), (h, w) + np.asarray(q).shape[2:]) if np.ndim(q) != 3 else q, ((PAD, PAD), (PAD, PAD)) + ((0, 0),) * (np.ndim(q) == 3), mode="edge"); A[s][..., :3] = e(rgb)
        A[s][..., 3] = 1 if a is None else np.pad(a, PAD)
        if nor is not None: Q[s] = e(nor)
        M[s][..., 0] = 1 if occ is None else e(occ); M[s][..., 1] = .5 if rough is None else e(rough); M[s][..., 2] = tr
    fa = faces(head); W8 = np.array([.3, .6, .1], F32)
    for n, (a, r) in fa.items():
        put("head_" + n, a, nor=relief(gaussian_filter(a @ W8, .5), .55), rough=r, tr=1.0); im = Image.open(PACK / "skins" / (SK[FACES[n]["skin"]] + ".png")).convert("RGB")
        for q, src in (("hand_", HAND), ("limb_", LIMB)): c = S2L(np.asarray(crop(im, src, tuple(cells[q + n]["size"])), F32) / 255); g = (c @ W8)[..., None]; put(q + n, g + (c - g) * FACES[n]["sat"], nor=relief(c @ W8, .8), rough=np.full(c.shape[:2], .56), tr=1.0)
    for e in ("brown", "green", "grey"): c = cells["eye_" + e]; a = S2L(np.asarray(crop(Image.open(PACK / f"eyes/materials/{e}_eye.png").convert("RGB"), c["src"], tuple(c["size"])), F32) / 255); put("eye_" + e, iris(a, e), rough=np.full(a.shape[:2], .16))
    for h in HAIR:
        d = PACK / "hair" / h; f = [p for p in sorted(d.glob("*.png")) if not any(k in p.name.lower() for k in ("norm", "spec"))][0]; c = cells["hair_" + h]; im = Image.open(f).convert("RGBA"); im = im.resize((2048, 2048), Image.LANCZOS) if im.size[0] > 2048 else im; q = np.asarray(im, F32) / 255; W, H = im.size; s = c["src"]; q = q[int(s[1] * H):int(np.ceil(s[3] * H)), int(s[0] * W):int(np.ceil(s[2] * W))]; w, hh = c["size"]
        import cv2
        t = (ub[h] - [s[0], s[1]]) / [s[2] - s[0], s[3] - s[1]] * [q.shape[1], q.shape[0]]; k4 = 4; use = cv2.resize(raster(t / k4, np.zeros((len(t), 3, 1)), q.shape[1] // k4 + 1, q.shape[0] // k4 + 1)[1].astype(np.uint8), (q.shape[1], q.shape[0]), interpolation=cv2.INTER_NEAREST); use = cv2.dilate(use, np.ones((9, 9), np.uint8)) # nothing outside of the used charts (the sources carry a text there)
        a = q[..., 3] * use; a = np.ones_like(a) * use if h == "toigo_blunt_bob" and a.min() > .9 else a; k = np.maximum(a, .004)[..., None]; col = cv2.resize(S2L(q[..., :3]) * k, (w, hh), interpolation=cv2.INTER_AREA); al = cv2.resize(a, (w, hh), interpolation=cv2.INTER_AREA); col = col / np.maximum(cv2.resize(k[..., 0], (w, hh), interpolation=cv2.INTER_AREA), 1e-4)[..., None]; l = col @ W8; lo = gaussian_filter(l * al, 14) / np.maximum(gaussian_filter(al, 14), 1e-3); l2 = l / np.maximum(lo, 1e-4); l2 = np.clip(1 + (l2 - 1) * 1.05, .28, 1.9) * np.clip((lo / max(1e-4, float((lo * al).sum() / al.sum()))) ** .35, .7, 1.35); g = grow(np.repeat((l2 * .46).clip(0, 1)[..., None], 3, 2), al); al = np.clip((al - .5) * 1.25 + .56, 0, 1); put("hair_" + h, g, a=al, nor=relief(gaussian_filter(np.where(al > .3, l2, 1), .5), .9), rough=np.clip(.52 - .05 * (l2 - 1), .4, .62), occ=np.clip(.55 + .45 * l2, .5, 1))
    for n, (f, t, s) in SHOES.items():
        c = cells["shoe_" + n]; w, hh = c["size"]
        if t: a = S2L(np.asarray(crop(Image.open(PACK / f"clothes/{f}/{t}.png").convert("RGB"), c["src"], (w, hh)), F32) / 255); l = a @ W8; a = l[..., None] + (a - l[..., None]) * .8 if n == "oxford" else a * .9 + .004; put("shoe_" + n, a, nor=relief(L2S(l), 1.2), rough=np.full((hh, w), .50 if n == "oxford" else .42)); continue
        # plain sneakers: own drawing over the mesh (sole, upper, sock, laces)
        b = ref("m")[0]; p, F, uv, FW, _ = bound(b, PACK / "clothes" / f); v = np.stack([uv[:, 0], 1 - uv[:, 1]], 1); s = c["src"]; to = np.stack([(v[:, 0] - s[0]) / (s[2] - s[0]) * w, (v[:, 1] - s[1]) / (s[3] - s[1]) * hh], 1); P, m = raster(to[FW], p[F], w, hh); x, y, z = np.abs(P[..., 0]) - abs(b.head["foot.L"][0]), P[..., 1], P[..., 2] - p[:, 2].min(); sole = smoothstep(.030, .027, z); sock = smoothstep(.093, .097, z + .10 * np.clip(y - .02, 0, .1)); up_ = np.array([.27, .27, .265] if n == "sneaker" else [.050, .058, .080], F32); toe = smoothstep(.150, .156, y + .3 * (z - .03)) * (z < .058); a = np.full((hh, w, 3), up_, F32) * (1 + .03 * noise(hh, w, 3, 1.0)[..., None]); a = a * (1 - sole[..., None]) + np.array([.70, .69, .66], F32) * sole[..., None]; line = np.exp(-((z - .0315) / .0016) ** 2) + .7 * np.exp(-((z - .012) / .0012) ** 2); a *= (1 - .60 * np.clip(line, 0, 1))[..., None]; seam = np.exp(-(((y - .150) + .3 * (z - .03)) / .0016) ** 2) * (z > .032) * (z < .06) + np.exp(-((y - .012 + .5 * (z - .06)) / .0016) ** 2) * (z > .032) * (z < .085); a *= (1 - .45 * np.clip(seam, 0, 1))[..., None]
        lace = smoothstep(.026, .022, np.abs(x + .004)) * smoothstep(.055, .062, y) * smoothstep(.125, .118, y) * (z > .045); stripe = (np.sin(y * 2 * np.pi / .0135) > .1) * lace; a = a * (1 - lace[..., None] * .35); a = a * (1 - stripe[..., None]) + np.array([.62, .61, .58], F32) * stripe[..., None]; a = a * (1 - sock[..., None]) + np.array([.55, .55, .56], F32) * sock[..., None]; a[~m] = up_; put("shoe_" + n, a, nor=relief(a @ W8, 2.0), rough=np.full((hh, w), .62))
    f = lambda n: cells[n]["at"][2:]; full = lambda n, c: np.full((f(n)[1], f(n)[0], 3), c, F32)
    put("white", full("white", .80), rough=np.full((24, 24), .5)); put("gloss", full("gloss", .80), rough=np.full((24, 24), .12)); put("metal", full("metal", .80), rough=np.full((24, 24), .25))
    w, h = f("screen"); a = full("screen", (.55, .60, .66)); a[:8] = (.10, .13, .20); rg = np.random.default_rng(5)
    for y in range(14, h - 6, 5): a[y:y + 2, 8:8 + int(rg.uniform(.35, .85) * (w - 16))] = (.16, .18, .22)
    put("screen", a, rough=np.full((h, w), .15)); w, h = f("keys"); a = full("keys", .42); Y, X = np.mgrid[0:h, 0:w]; k = (X % 8 > 1) & (Y % 8 > 1) & (X > 6) & (X < w - 7) & (Y > 5) & (Y < 40); a[k] = .035; a[44:60, 38:74] = .36; put("keys", a, rough=np.full((h, w), .4))
    w, h = f("card"); a = full("card", .82); a[:14] = (.05, .16, .30); a[20:42, 14:34] = (.40, .34, .30); a[47:50, 9:39] = .2; a[54:56, 14:34] = .4; put("card", a, rough=np.full((h, w), .3)); w, h = f("kippa"); y, x = np.mgrid[0:h, 0:w]; x, y = (x + .5) / w * 2 - 1, (y + .5) / h * 2 - 1; r, t = np.hypot(x, y), np.arctan2(y, x); q = .5 + .5 * np.sin(r * 88 + .5 * np.sin(t * 60)); rim = smoothstep(.70, .72, r) * smoothstep(.93, .91, r) * (np.abs(((t * 18 / np.pi) % 1) - .5) * 2 > np.abs(r - .815) / .10); a = np.repeat((.30 + .16 * q)[..., None], 3, 2) * (1 - .0 * rim[..., None]) + rim[..., None] * .42; put("kippa", a, nor=relief(q, .5), rough=np.full((h, w), .62))
    w, h = f("strand"); q = noise(h, w, 7, .9, 26); q = q * .7 + .5 * noise(h, w, 8, 2.2, 40); l2 = np.clip(1 + .30 * q, .3, 1.8); put("strand", np.repeat((l2 * .46)[..., None], 3, 2), nor=relief(l2, .9), rough=np.full((h, w), .52)); w, h = f("grain"); q = noise(h, w, 9, .9) + noise(h, w, 10, 2.2) * .6; put("grain", np.repeat((.72 * (1 + .05 * q))[..., None], 3, 2), nor=relief(q, .10), rough=np.full((h, w), .5))
    np.savez(OUT / "atlas.npz", A=A, N=Q, M=M); (OUT / "layout.json").write_text(json.dumps(cells)); Image.fromarray((np.clip(L2S(A[..., :3] * (.25 + .75 * A[..., 3:])), 0, 1) * 255).astype(np.uint8)).save(OUT / "atlas.jpg", quality=88); print("atlas", len(cells), "cells", round(sum((c["size"][0] + 10) * (c["size"][1] + 10) for c in cells.values()) / N / N, 3), "of the area")


def textures(name):
    """for the picture renderer: 8 bit arrays"""
    z = np.load(OUT / "atlas.npz"); u = lambda a: (np.clip(a, 0, 1) * 255 + .5).astype(np.uint8); return np.dstack([u(L2S(z["A"][..., :3])), u(z["A"][..., 3])]), u(z["N"] * .5 + .5), u(z["M"])


def chain(m):
    """mip levels: colour weighted by the cover, cover of thin strands kept, roughness raised by lost normal detail"""
    z = np.load(OUT / "atlas.npz"); L = json.loads((OUT / "layout.json").read_text()); a = z["A"][..., 3].copy(); half = lambda x: (x[::2, ::2] + x[1::2, ::2] + x[::2, 1::2] + x[1::2, 1::2]) / 4; X = [z["A"][..., :3]] if m == "albedo" else [z["N"]] if m == "normal" else [z["M"], z["N"]]; o, k = [], 1; hc = {n: c["at"] for n, c in L.items() if n.startswith("hair_")}; want = {n: float((a[y:y + h, x:x + w] > .45).mean()) for n, (x, y, w, h) in hc.items()}
    while True:
        if m == "albedo":
            b = a.copy()
            if k > 1:
                for n, (x, y, w, h) in hc.items():
                    q = np.s_[y // k:max(y // k + 1, (y + h) // k), x // k:max(x // k + 1, (x + w) // k)]; c = b[q]
                    if c.size > 3: b[q] = np.clip(c * np.clip(.45 / max(.03, np.quantile(c, 1 - min(1, want[n]))), .8, 5), 0, 1)
            o.append(np.dstack([L2S(np.clip(X[0], 0, 1)), np.clip(b, 0, 1)]))
        elif m == "normal": o.append(X[0] / np.maximum(np.linalg.norm(X[0], axis=2, keepdims=True), 1e-6) * .5 + .5)
        else: Q = X[0]; o.append(np.clip(np.dstack([Q[..., 0], np.sqrt(np.clip(Q[..., 1] ** 2 + .3 * (1 - np.minimum(1, np.linalg.norm(X[1], axis=2))), 0, 1)), Q[..., 2]]), 0, 1))
        if a.shape[0] <= 4: return o
        w = np.maximum(a, .02)[..., None]; W = half(w); X = [half(x * w) / W for x in X]; a = half(a); k *= 2


def _dds(path, levels):
    h, w = levels[0].shape[:2]; pf = struct.pack("<8I", 32, 0x41, 0, 32, 0xFF, 0xFF00, 0xFF0000, 0xFF000000)
    with open(path, "wb") as f:
        f.write(b"DDS " + struct.pack("<7I", 124, 0x2100F, h, w, w * 4, 0, len(levels)) + b"\0" * 44 + pf + struct.pack("<5I", 0x401008, 0, 0, 0, 0))
        for l in levels: l = l if l.shape[2] == 4 else np.dstack([l, np.ones(l.shape[:2])]); f.write((np.clip(l, 0, 1) * 255 + .5).astype(np.uint8).tobytes())


OPT = {"albedo": ("-etc1s", "-force_alpha", "-q", 235, "-comp_level", 1), "normal": ("-uastc", "-linear", "-no_alpha", "-uastc_level", 1, "-uastc_rdo_l", 3.0, "-uastc_rdo_d", 2048, "-ktx2_zstandard_level", 18), "arh": ("-etc1s", "-linear", "-no_alpha", "-q", 150, "-comp_level", 1)}


def encode(*maps):
    """pictures are stored bottom-up like all sets of the project; the normal and the arh map have half the size"""
    B = os.environ.get("BASISU", str(TMP.parent / "texcache/bin/basisu"))
    for m in OPT:
        if maps and m not in maps: continue
        C = chain(m); C = C if m == "albedo" else C[1:]; t = OUT / f"{m}.dds"; _dds(t, [l[::-1] for l in C]); f = OUT / f"atlas_people_{m}.ktx2"; f.unlink(missing_ok=True); r = subprocess.run([B, "-ktx2", "-max_threads", os.environ.get("JOBS", "2"), *map(str, OPT[m]), "-file", str(t), "-output_file", str(f)], capture_output=True, text=True); t.unlink()
        if r.returncode or not f.exists(): sys.exit(r.stdout[-2000:] + r.stderr[-2000:])
        g = ROOT / "assets/plants" / f.name; q = g.with_suffix(".part"); q.write_bytes(f.read_bytes()); q.replace(g); print(g.name, C[0].shape, f"{g.stat().st_size / 1048576:.2f} MB", flush=True)


if __name__ == "__main__": {"compose": compose, "encode": encode}[sys.argv[1]](*sys.argv[2:])
