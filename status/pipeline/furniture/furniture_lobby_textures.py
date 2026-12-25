"""Picture sets of the lobby furniture team (drawn here, nothing photographic): chalk menus, paintings, printed matter -> assets/tex/lobby_{chalk,art,print}, olive bark (lobby_bark) and a dark brown marble (lobby_marble).
usage: status/tools/heavy python status/pipeline/furniture/furniture_lobby_textures.py [chalk art print bark marble] [--png]      (--png = only write the picture to the scratch folder)
Pictures are drawn at 2048 (row 0 = top) and reduced by pipeline/textures/encode.py. REGIONS gives the UV rectangles (u0, v0, u1, v1; v up) used by the models."""
import json, math, os, subprocess, sys, tarfile, tempfile
from pathlib import Path
import cv2, numpy as np
from PIL import Image, ImageDraw, ImageFont
HERE = Path(__file__).resolve().parent; ROOT = HERE.parents[1]; S = Path(os.environ.get("SCRATCH") or tempfile.gettempdir()) / "furniture_lobby"
sys.path.insert(0, str(ROOT / "pipeline/textures")); sys.path.insert(0, str(HERE))
import furniture_keys                   # legends of the keyboards
MAT = json.loads((ROOT / "data/materials.json").read_text())
N = 2048
# pixel rectangles (x0, y0, x1, y1) in the 2048 picture, row 0 = top
PX = {"chalk_wide": (0, 0, 2048, 1248), "chalk_tall": (0, 1256, 1184, 2048), "chalk_small": (1192, 1256, 2048, 2048),
      "art_a": (0, 0, 2048, 1463), "art_b": (0, 1471, 860, 2048), "art_c": (868, 1471, 2048, 2048),
      "dir": (0, 0, 1860, 744), "cover_a": (0, 752, 440, 1337), "keys": furniture_keys.BOX, "cover_c": (896, 752, 1336, 1337), "caption": (1344, 752, 1860, 1010), "open": (1344, 1018, 1860, 1337),
      "mag": (0, 1356, 512, 2036), "bag": (1040, 1356, 1400, 1876), "card": (1408, 1356, 1868, 1636), "label": (1408, 1644, 1868, 1876), "spines": (1868, 0, 2048, 1344), "aio": (1040, 1884, 1400, 2036), "caption_b": (1408, 1884, 1868, 2036), "white": (1880, 1400, 2036, 1560), "dark": (1880, 1572, 2036, 1732), "kraft": (1880, 1744, 2036, 1904)}
CARDS = {"choc": ("עוגת שוקולד", "28"), "vanilla": ("עוגת וניל", "26"), "tart": ("טארט פירות", "22"), "muffin": ("מאפינס", "16"), "sandwich": ("כריך הבית", "34"), "cookie": ("עוגיות", "12")}      # price cards, three rows of two, below them two more jar labels
PX.update({f"card_{k}": (520 + i % 2 * 256, 1356 + i // 2 * 172, 520 + i % 2 * 256 + 250, 1356 + i // 2 * 172 + 152) for i, k in enumerate(CARDS)}); PX.update(label_coffee=(520, 1880, 770, 2006), label_sugar=(776, 1880, 1026, 2006))


def uv(name, pad=0.0):
    x0, y0, x1, y1 = PX[name]; return (x0 + pad) / N, 1 - (y1 - pad) / N, (x1 - pad) / N, 1 - (y0 + pad) / N


FONTS = {"amatic": "@fontsource/amatic-sc@5.3.1", "assistant": "@fontsource/assistant@5.3.1", "gveret": "@fontsource/gveret-levin@5.3.1", "manrope": "@fontsource/manrope@5.3.2"}
_f = {}
def font(fam, sub, wt, size):
    """open fonts (OFL) from npm, cached in the scratch folder"""
    k = f"{fam}-{sub}-{wt}"; ttf = S / f"fonts/{k}.ttf"
    if not ttf.exists():
        from fontTools.ttLib import TTFont
        pk, ver = FONTS[fam].rsplit("@", 1); base = pk.split("/")[1]; tg = S / f"fonts/fontsource-{base}-{ver}.tgz"; tg.parent.mkdir(parents=True, exist_ok=True)
        if not tg.exists(): subprocess.run(["npm", "pack", "--silent", FONTS[fam]], cwd=tg.parent, check=True)
        with tarfile.open(tg) as t: d = t.extractfile(f"package/files/{base}-{sub}-{wt}-normal.woff").read()
        (S / "fonts/tmp.woff").write_bytes(d); f = TTFont(S / "fonts/tmp.woff"); f.flavor = None; f.save(ttf)
    return _f.setdefault((k, size), ImageFont.truetype(str(ttf), size))


is_he = lambda c: "\u0590" <= c <= "\u05ff"
def text(im, xy, s, fam, wt, size, fill=255, anchor="l", track=0, latin=None):
    """mixed Hebrew / Latin line, visual order computed here (Hebrew right to left, digits and Latin runs kept). im = PIL image; anchor l|c|r"""
    he = any(map(is_he, s)); runs = []
    for c in s:
        k = is_he(c) if c not in " .,:-'\"/" else None
        if runs and (k is None or runs[-1][0] == k or runs[-1][0] is None): runs[-1][1] += c; runs[-1][0] = k if runs[-1][0] is None else runs[-1][0]
        else: runs.append([k, c])
    out = [(bool(k), r[::-1] if k else (r[len(r.rstrip()):] + r.rstrip() if he else r)) for k, r in (runs[::-1] if he else runs)]; sub = {True: "hebrew", False: "latin"}; F = {k: font(latin if (latin and not k) else fam, sub[k], wt if not (latin and not k) else min(700, max(400, wt)), size) for k in {k for k, _ in out}}
    d = ImageDraw.Draw(im); w = sum(sum(F[k].getlength(c) + track for c in r) for k, r in out); x = xy[0] - (0 if anchor == "l" else w / 2 if anchor == "c" else w)
    for k, r in out:
        for c in r: d.text((x, xy[1]), c, font=F[k], fill=fill, anchor="ls"); x += F[k].getlength(c) + track
    return w


def noise(n, scale, seed, oct=4):
    r = np.random.default_rng(seed); o = np.zeros((n, n), np.float32); a = 1.0; t = 0
    for k in range(oct):
        s = max(2, int(scale * 2 ** k)); o += a * cv2.resize(r.standard_normal((s, s)).astype(np.float32), (n, n), interpolation=cv2.INTER_CUBIC); t += a * a; a *= .55
    return o / math.sqrt(t)


def srgb(h): return np.array([int(h[i:i + 2], 16) / 255 for i in (1, 3, 5)], np.float32)
def lin(x): x = np.asarray(x, np.float32); return np.where(x <= .04045, x / 12.92, ((x + .055) / 1.055) ** 2.4).astype(np.float32)


def normal_from(h, k):
    """height (row 0 = top) in arbitrary units * k = slope per pixel -> OpenGL normal"""
    gx = cv2.Sobel(h, cv2.CV_32F, 1, 0, ksize=3) / 8 * k; gy = cv2.Sobel(h, cv2.CV_32F, 0, 1, ksize=3) / 8 * k; n = np.dstack([-gx, gy, np.ones_like(h)]); return n / np.linalg.norm(n, axis=2, keepdims=True)


def put(name, alb, nrm, ao, rough, hgt, r0, png):
    S.mkdir(parents=True, exist_ok=True); (S / "tex").mkdir(exist_ok=True)
    a = np.where(alb <= .0031308, alb * 12.92, 1.055 * np.maximum(alb, 1e-9) ** (1 / 2.4) - .055); cv2.imwrite(str(S / f"tex/{name}.png"), np.round(np.clip(a, 0, 1)[:, :, ::-1] * 255).astype(np.uint8)); cv2.imwrite(str(S / f"tex/{name}_n.png"), np.round((nrm[:, :, ::-1] * .5 + .5) * 255).astype(np.uint8))
    if png: return
    from encode import mips, encode_set
    encode_set(name, mips(alb, nrm, ao, rough, hgt, r0), rdo=1.0, only=os.environ.get("ONLY") and os.environ["ONLY"].split(","))        # ONLY=albedo leaves the other maps alone


# ------------------------------------------------------------------ chalk
class Chalk:
    """hand-drawn chalk layer; coordinates in pixels of a region"""
    def __init__(s, w, h, seed): s.w, s.h = w, h; s.r = np.random.default_rng(seed); s.L = {}
    def lay(s, c): return s.L.setdefault(c, np.zeros((s.h, s.w), np.float32))
    def line(s, pts, t=5, c="w", wob=1.4, closed=False, smooth=True):
        P = np.asarray(pts, np.float32)
        if closed: P = np.concatenate([P, P[:1]])
        if smooth and len(P) > 2:
            Q = np.concatenate([P[-2:-1], P, P[1:2]]) if closed else np.concatenate([2 * P[:1] - P[1:2], P, 2 * P[-1:] - P[-2:-1]]); o = []
            for i in range(len(P) - 1): a, b, d, e = Q[i:i + 4]; u = np.linspace(0, 1, 14, endpoint=False)[:, None]; o.append(.5 * (2 * b + (d - a) * u + (2 * a - 5 * b + 4 * d - e) * u ** 2 + (3 * b - a - 3 * d + e) * u ** 3))
            P = np.concatenate(o + [P[-1:]])
        n = len(P); k = np.linspace(0, n / 6, n); ph = s.r.uniform(0, 6.3, 4); P = P + wob * np.stack([np.sin(k + ph[0]) + .6 * np.sin(2.3 * k + ph[1]), np.sin(1.1 * k + ph[2]) + .6 * np.sin(2.7 * k + ph[3])], 1); L = s.lay(c); m = np.zeros((s.h, s.w), np.uint8)
        for i in range(n - 1): cv2.line(m, tuple(np.round(P[i] * 16).astype(int)), tuple(np.round(P[i + 1] * 16).astype(int)), 255, max(1, int(round(t * (1 + .18 * math.sin(k[i] * 1.7 + ph[0]))))), cv2.LINE_AA, 4)
        np.maximum(L, m.astype(np.float32) / 255 * s.r.uniform(.82, 1), out=L)
    def ell(s, c, rx, ry, t=5, a0=0, a1=360, rot=0, col="w", n=28): a = np.radians(np.linspace(a0, a1, n)); q = np.stack([rx * np.cos(a), ry * np.sin(a)], 1); r = math.radians(rot); s.line(q @ np.array([[math.cos(r), math.sin(r)], [-math.sin(r), math.cos(r)]]) + c, t, col)
    def fill(s, pts, c="w", k=.35):
        """hatched / rubbed area"""
        m = np.zeros((s.h, s.w), np.uint8); cv2.fillPoly(m, [np.round(np.asarray(pts, np.float32) * 16).astype(np.int32)], 255, cv2.LINE_AA, 4); L = s.lay(c); np.maximum(L, m.astype(np.float32) / 255 * k, out=L)
    def text(s, xy, t, fam, wt, size, c="w", anchor="l", track=0, k=1.0, latin=None):
        im = Image.new("L", (s.w, s.h), 0); w = text(im, xy, t, fam, wt, size, 255, anchor, track, latin); L = s.lay(c); np.maximum(L, np.asarray(im, np.float32) / 255 * k, out=L); return w
    # little drawings, (x, y) = centre, z = half size
    def cup(s, x, y, z, steam=True, art=True):
        s.ell((x, y - .35 * z), z, .24 * z, 5); s.line([(x - z, y - .35 * z), (x - .92 * z, y + .15 * z), (x - .55 * z, y + .62 * z), (x, y + .72 * z), (x + .55 * z, y + .62 * z), (x + .92 * z, y + .15 * z), (x + z, y - .35 * z)], 6); s.line([(x + .96 * z, y - .12 * z), (x + 1.35 * z, y - .16 * z), (x + 1.42 * z, y + .2 * z), (x + .78 * z, y + .36 * z)], 5); s.ell((x, y + .82 * z), 1.35 * z, .2 * z, 5, 0, 180); s.ell((x, y + .80 * z), 1.35 * z, .16 * z, 4, 180, 360)
        if art: s.line([(x - .30 * z, y - .36 * z), (x, y - .28 * z), (x + .30 * z, y - .36 * z)], 4); s.line([(x - .18 * z, y - .42 * z), (x, y - .36 * z), (x + .18 * z, y - .42 * z)], 4)
        if steam:
            for d in (-.4, 0, .4): s.line([(x + d * z, y - .75 * z), (x + (d + .14) * z, y - 1.0 * z), (x + (d - .1) * z, y - 1.28 * z), (x + (d + .08) * z, y - 1.55 * z)], 4)
    def bean(s, x, y, z, rot): s.ell((x, y), z, .66 * z, 5, rot=rot, n=20); r = math.radians(rot); q = np.array([(-.95, 0), (-.4, .18), (.3, -.18), (.95, 0)]) * z; s.line(q @ np.array([[math.cos(r), math.sin(r)], [-math.sin(r), math.cos(r)]]) + (x, y), 4)
    def croissant(s, x, y, z):
        a = np.radians(np.linspace(200, 340, 15)); o = np.stack([x + z * np.cos(a) * 1.15, y + .55 * z + z * np.sin(a)], 1); b = np.radians(np.linspace(330, 210, 11)); i = np.stack([x + .62 * z * np.cos(b) * 1.1, y + .62 * z + .52 * z * np.sin(b)], 1); s.line(np.concatenate([o, i]), 6, closed=True)
        for t in (228, 250, 270, 290, 312): c, d = math.cos(math.radians(t)), math.sin(math.radians(t)); s.line([(x + 1.13 * z * c, y + .55 * z + .98 * z * d), (x + .92 * z * c + .06 * z, y + .57 * z + .78 * z * d), (x + .72 * z * c, y + .62 * z + .55 * z * d)], 4)
    def mokapot(s, x, y, z):
        s.line([(x - .52 * z, y + z), (x - .38 * z, y + .12 * z), (x + .38 * z, y + .12 * z), (x + .52 * z, y + z)], 6, closed=True, smooth=False); s.line([(x - .38 * z, y + .08 * z), (x - .56 * z, y - .72 * z), (x + .50 * z, y - .72 * z), (x + .38 * z, y + .08 * z)], 6, closed=True, smooth=False); s.line([(x - .56 * z, y - .72 * z), (x - .84 * z, y - .60 * z), (x - .50 * z, y - .38 * z)], 5, smooth=False); s.line([(x - .5 * z, y - .76 * z), (x, y - .98 * z), (x + .46 * z, y - .76 * z)], 5); s.ell((x, y - 1.06 * z), .08 * z, .08 * z, 5); s.line([(x + .50 * z, y - .62 * z), (x + .98 * z, y - .58 * z), (x + .92 * z, y + .02 * z), (x + .80 * z, y + .06 * z), (x + .82 * z, y - .42 * z), (x + .47 * z, y - .44 * z)], 5)
        for d in (-.2, .2): s.line([(x + d * z * .8, y + .16 * z), (x + d * z * 1.25, y + .96 * z)], 3)
    def dripper(s, x, y, z):
        s.line([(x - .72 * z, y - .8 * z), (x - .18 * z, y), (x + .18 * z, y), (x + .72 * z, y - .8 * z)], 6, closed=True, smooth=False); s.line([(x - .42 * z, y + .06 * z), (x + .42 * z, y + .06 * z)], 6); s.line([(x - .40 * z, y + .10 * z), (x - .62 * z, y + .75 * z), (x - .50 * z, y + z), (x + .50 * z, y + z), (x + .62 * z, y + .75 * z), (x + .40 * z, y + .10 * z)], 6); s.line([(x - .56 * z, y + .62 * z), (x, y + .66 * z), (x + .56 * z, y + .62 * z)], 4); s.fill([(x - .54 * z, y + .66 * z), (x + .54 * z, y + .66 * z), (x + .48 * z, y + .95 * z), (x - .48 * z, y + .95 * z)], "w", .28)
        for d in (-.3, 0, .3): s.line([(x + d * z, y - .72 * z), (x + d * .45 * z, y - .14 * z)], 3)
    def cake(s, x, y, z): s.line([(x - z, y - .25 * z), (x + .55 * z, y - .72 * z), (x + z, y - .32 * z), (x + z, y + .42 * z), (x - z, y + .62 * z)], 6, closed=True, smooth=False); s.line([(x - z, y - .25 * z), (x + z, y - .32 * z)], 5); s.line([(x - .98 * z, y + .20 * z), (x - .5 * z, y + .12 * z), (x, y + .18 * z), (x + .5 * z, y + .06 * z), (x + .98 * z, y + .06 * z)], 5); s.ell((x + .32 * z, y - .78 * z), .16 * z, .15 * z, 5); s.line([(x + .34 * z, y - .92 * z), (x + .46 * z, y - 1.12 * z)], 4)
    def branch(s, x, y, z, d=1, n=6):
        P = [(x + d * i * z / n * 1.2, y - .22 * z * math.sin(i / n * 2.6)) for i in range(n + 1)]; s.line(P, 4)
        for i in range(1, n + 1):
            for q in (-1, 1): p = np.array(P[i]); e = p + np.array([d * .16 * z, q * .17 * z]); m = (p + e) / 2; o = np.array([-(e - p)[1], (e - p)[0]]) * .28; s.line([p, m + o, e, m - o], 3.4, closed=True)
    def ribbon(s, x, y, w, h):
        s.line([(x - w / 2, y - h / 2), (x + w / 2, y - h / 2), (x + w / 2, y + h / 2), (x - w / 2, y + h / 2)], 6, closed=True, smooth=False)
        for q in (-1, 1): s.line([(x + q * w / 2, y - .22 * h), (x + q * (w / 2 + .75 * h), y - .22 * h), (x + q * (w / 2 + .45 * h), y + .28 * h), (x + q * (w / 2 + .75 * h), y + .78 * h), (x + q * (w / 2 - .25 * h), y + .78 * h), (x + q * (w / 2 - .25 * h), y + h / 2)], 5, smooth=False)
    def frame(s, m, t=5):
        s.line([(m, m), (s.w - m, m), (s.w - m, s.h - m), (m, s.h - m)], t, closed=True, smooth=False); m2 = m + 16; s.line([(m2, m2), (s.w - m2, m2), (s.w - m2, s.h - m2), (m2, s.h - m2)], 3, closed=True, smooth=False)
    def out(s, base="#23272a", seed=1):
        n = max(s.w, s.h); g = noise(n, 9, seed, 5)[:s.h, :s.w]; f = np.random.default_rng(seed).standard_normal((s.h, s.w)).astype(np.float32); f1 = cv2.GaussianBlur(f, (0, 0), 1.1); f1 /= f1.std(); f2 = cv2.GaussianBlur(f, (0, 0), 2.6); f2 /= f2.std()
        A = np.ones((s.h, s.w, 3), np.float32) * lin(srgb(base)); wipe = cv2.GaussianBlur(np.random.default_rng(seed + 9).standard_normal((s.h, s.w)).astype(np.float32), (0, 0), sigmaX=150, sigmaY=16); wipe /= wipe.std(); dust = np.clip(.020 + .010 * g + .0045 * wipe, 0, .1); A += dust[..., None] * np.array([1, .99, .96]); H = np.zeros((s.h, s.w), np.float32); col = {"w": "#f3f1ea", "y": "#ecc96a", "o": "#e39a63", "g": "#a9c79a", "b": "#9cc3d6"}
        for c, L in s.L.items():
            halo = cv2.GaussianBlur(L, (0, 0), 14) * .055; a = np.clip(L * (1.02 + .42 * f1 + .22 * f2) - .22, 0, 1) * .93; a = np.clip(cv2.GaussianBlur(a, (0, 0), .7) + halo, 0, .95); A = A * (1 - a[..., None]) + a[..., None] * lin(srgb(col[c])); H = np.maximum(H, a)
        return A, H


def chalk(png):
    A = np.zeros((N, N, 3), np.float32); H = np.zeros((N, N), np.float32)
    # ---- wide board (p13 / p14): lettering in the middle, drawings around it
    x0, y0, x1, y1 = PX["chalk_wide"]; c = Chalk(x1 - x0, y1 - y0, 3); c.frame(34); W, Hh = c.w, c.h; m = W / 2
    c.text((m, 306), "COFFEE", "amatic", 700, 272, anchor="c", track=26); c.ribbon(m, 404, 520, 104); c.text((m, 440), "קפה טרי כל היום", "amatic", 700, 98, "y", "c", 3)
    c.branch(m - 345, 410, 190, -1); c.branch(m + 345, 410, 190, 1); c.mokapot(250, 268, 136); c.cup(1800, 300, 108); c.croissant(300, 560, 125); c.dripper(1780, 640, 150)
    for x, y, r in ((130, 455, 30), (455, 180, 25), (1560, 170, 27), (1945, 470, 24), (1590, 470, 24), (452, 455, 23)): c.bean(x, y, 24, r * 7)
    L = [("אספרסו", "9"), ("מקיאטו", "10"), ("אמריקנו", "12"), ("הפוך קטן", "13"), ("הפוך גדול", "16"), ("קפה קר", "17")]; R = [("קרואסון חמאה", "14"), ("קרואסון שקדים", "18"), ("עוגת גזר", "26"), ("כריך בריאות", "34"), ("סלט הבית", "44"), ("לימונדה", "15")]
    for (q, xr, xl) in ((L, 1540, 1080), (R, 985, 505)):
        for i, (a, b) in enumerate(q):
            y = 600 + i * 92; w = c.text((xr, y), a, "gveret", 400, 74, "w", "r"); w2 = c.text((xl, y), b, "amatic", 700, 80, "y", "l"); xs = np.arange(xl + w2 + 26, xr - w - 16, 21)
            for d in xs: c.line([(d, y - 8), (d + 4, y - 8)], 4, wob=.3)
    c.line([(1032, 540), (1036, 800), (1030, 1075)], 4); c.line([(505, 1112), (900, 1119), (1300, 1110), (1540, 1115)], 4); c.text((m - 10, 1180), "good coffee · good day", "gveret", 400, 54, "o", "c", 1)
    c.cake(268, 885, 128); c.cup(1790, 985, 92, False); c.branch(130, 1135, 230, 1); c.branch(1925, 1166, 150, -1); a, h = c.out(seed=5); A[y0:y1, x0:x1] = a; H[y0:y1, x0:x1] = h
    # ---- tall board (stored lying: top of the board = left side of the region)
    x0, y0, x1, y1 = PX["chalk_tall"]; c = Chalk(y1 - y0, x1 - x0, 7); W, Hh = c.w, c.h; m = W / 2; c.frame(26); c.text((m, 212), "תפריט", "amatic", 700, 210, anchor="c", track=8); c.line([(150, 250), (m, 262), (W - 150, 248)], 5, "y"); c.text((m, 330), "MENU", "amatic", 700, 70, "y", "c", 14); c.cup(146, 312, 34); c.croissant(W - 146, 292, 52)
    for i, (a, b) in enumerate([("אספרסו", "9"), ("הפוך", "13"), ("אמריקנו", "12"), ("קפה קר", "17"), ("קרואסון", "14"), ("עוגת היום", "26"), ("כריך טרי", "34"), ("סלט הבית", "44")]):
        y = 446 + i * 77; w = c.text((W - 90, y), a, "gveret", 400, 62, "w", "r"); w2 = c.text((92, y), b, "amatic", 700, 68, "y")
        for d in np.arange(92 + w2 + 22, W - 90 - w - 14, 19): c.line([(d, y - 7), (d + 3, y - 7)], 3.6, wob=.3)
    c.branch(m - 40, Hh - 72, 165, -1); c.branch(m + 40, Hh - 72, 165, 1); c.bean(m, Hh - 76, 20, 30); a, h = c.out(seed=11); a, h = np.rot90(a, 1), np.rot90(h, 1); A[y0:y1, x0:x1] = a; H[y0:y1, x0:x1] = h
    # ---- small sign
    x0, y0, x1, y1 = PX["chalk_small"]; c = Chalk(x1 - x0, y1 - y0, 9); m = c.w / 2; c.frame(24); c.text((m, 200), "היום", "amatic", 700, 170, "y", "c", 6); c.cake(m, 370, 120); c.text((m, 590), "קפה + מאפה", "gveret", 400, 108, "w", "c"); c.text((m, 720), "24", "amatic", 700, 150, "o", "c", 6); a, h = c.out(seed=17); A[y0:y1, x0:x1] = a; H[y0:y1, x0:x1] = h
    g = noise(N, 60, 4, 4); put("lobby_chalk", A, normal_from(cv2.GaussianBlur(H, (0, 0), 1.2) + .05 * g, .55), np.ones((N, N), np.float32), np.clip(.86 + .10 * H, 0, 1), np.clip(.3 + .6 * H, 0, 1), .9, png)


# ------------------------------------------------------------------ paintings
def paint(w, h, seed, ground, shapes, strokes=1.0):
    """painted picture: every shape is a field f(X, Y) > 0 inside (about metres of a 1 m high picture), filled with bristle strokes and cut with a slightly wavering edge.
    shapes = [(field, colours, stroke angle function(x, y), length, width, edge softness)…]"""
    r = np.random.default_rng(seed); C = np.ones((h, w, 3), np.float32) * lin(srgb(ground)); Z = np.zeros((h, w), np.float32); Y, X = np.mgrid[0:h, 0:w].astype(np.float32); X, Y = X / h, Y / h
    n1 = noise(max(w, h), 14, seed, 3)[:h, :w] * .0022; n2 = cv2.GaussianBlur(r.standard_normal((h, w)).astype(np.float32), (0, 0), 1.2) * .0022
    for fld, cols, ang, ln, wd, soft in shapes:
        F = fld(X, Y) + n1; M = F > -.012; cols = [lin(srgb(c)) for c in cols]; ys, xs = np.nonzero(M); base0 = np.mean(cols, 0); C2 = np.ones_like(C) * base0; Z2 = np.zeros_like(Z)
        for k in range(int(strokes * len(xs) / (ln * wd * h * h) * 4.5)):
            i = r.integers(len(xs)); x, y = xs[i] / h, ys[i] / h; L, B = ln * r.uniform(.6, 1.3), wd * r.uniform(.6, 1.2); a = ang(x, y) + r.normal(0, .13); cv = r.normal(0, .35); m = 16; t = np.linspace(-.5, .5, m); th = a + cv * t; p = np.stack([np.cumsum(np.cos(th)), np.cumsum(np.sin(th))], 1) * L / m; p += np.array([x, y]) - p[m // 2]; nx, ny = -np.sin(th), np.cos(th)
            col = cols[r.integers(len(cols))] * r.uniform(.93, 1.06); nb = max(5, int(B * h / 2.2)); wet = r.uniform(.5, 1)
            for b in np.linspace(-.5, .5, nb):
                q = np.stack([p[:, 0] + nx * b * B, p[:, 1] + ny * b * B], 1) * h; j, e = r.uniform(0, .25), 1 - r.uniform(0, .35); q = q[int(j * m):max(int(e * m), int(j * m) + 2)]; P = [np.round(q * 16).astype(np.int32)]; f = 1 + r.normal(0, .045); tk = int(r.integers(1, 4)); cv2.polylines(C2, P, False, tuple(float(v) for v in np.clip(col * f, 0, 1)), tk, cv2.LINE_AA, 4); cv2.polylines(Z2, P, False, float(.10 * wet + r.uniform(0, .10) * (1 - (2 * b) ** 2 * .5)), tk, cv2.LINE_AA, 4)
        m = np.clip(.5 + (F + n2 * soft) * h / (1.2 + 5 * soft), 0, 1); C = C * (1 - m[..., None]) + C2 * m[..., None]; ridge = np.exp(-(F * h / 3.5) ** 2) * .10 * (m > .3); Z = Z * (1 - m) + (Z2 + ridge + .02) * m
    return C, Z - cv2.GaussianBlur(Z, (0, 0), 40)


# fields
circ = lambda cx, cy, r: (lambda X, Y: r - np.hypot(X - cx, Y - cy))
arch = lambda cx, top, r, bot: (lambda X, Y: np.where(Y < top + r, r - np.hypot(X - cx, Y - top - r), np.minimum(r - np.abs(X - cx), bot - Y)))
def pebble(cx, cy, rx, ry, rot=0.0, e=2.4, sk=0.0):
    def f(X, Y): c, s = math.cos(rot), math.sin(rot); x, y = X - cx, Y - cy; u, v = (x * c + y * s) / rx, (-x * s + y * c) / ry; u = u * (1 + sk * v); return (1 - (np.abs(u) ** e + np.abs(v) ** e) ** (1 / e)) * min(rx, ry)
    return f
below = lambda g: (lambda X, Y: Y - g(X))
band = lambda f, t: (lambda X, Y: t / 2 - np.abs(f(X, Y)))
cut = lambda f, g: (lambda X, Y: np.minimum(f(X, Y), g(X, Y)))


def art(png):
    A = np.zeros((N, N, 3), np.float32); Z = np.zeros((N, N), np.float32); D = lambda d: (lambda x, y: math.radians(d)); full = lambda X, Y: np.ones_like(X); around = lambda cx, cy: (lambda x, y: math.atan2(y - cy, x - cx) + math.pi / 2)
    def place(n, img): x0, y0, x1, y1 = PX[n]; A[y0:y1, x0:x1] = img[0]; Z[y0:y1, x0:x1] = img[1]
    # A 1.4 x 1.0: quiet large forms - clay arch, ink pebble, sand, sage, one ochre disc, two drawn arcs
    a = [(full, ["#ebe4d8", "#e6ddcf", "#efe9de", "#e9e0d1"], D(12), .34, .060, .3),
         (pebble(.20, .70, .27, .24, .3, 2.2), ["#b4b8a4", "#acb19b", "#bcc0ad"], D(70), .20, .036, .4),
         (arch(.50, .13, .235, 1.2), ["#bd7f60", "#c58a6b", "#b67757", "#c98f71"], D(88), .26, .042, .35),
         (arch(.50, .245, .125, 1.2), ["#d8b296", "#deba9f", "#d2a98b"], D(90), .22, .034, .35),
         (pebble(1.02, .585, .295, .245, -.28, 2.5, .12), ["#2c3843", "#323f4b", "#26313b", "#374551"], D(-16), .24, .040, .4),
         (circ(1.155, .225, .098), ["#c99d57", "#d0a663", "#c2944d"], around(1.155, .225), .11, .022, .3),
         (below(lambda X: .845 + .035 * np.sin(2.3 * X + 2.6)), ["#dccbb0", "#d5c2a4", "#e2d3bb"], D(-3), .32, .042, .45),
         (cut(band(circ(.76, .60, .385), .0052), lambda X, Y: np.minimum(X - .53, .82 - Y)), ["#22282d", "#2a3036"], around(.76, .60), .12, .006, .5),
         (cut(band(circ(.76, .60, .420), .0032), lambda X, Y: np.minimum(X - .60, .78 - Y)), ["#b98d49", "#c79b58"], around(.76, .60), .12, .005, .5)]
    x0, y0, x1, y1 = PX["art_a"]; place("art_a", paint(x1 - x0, y1 - y0, 5, "#e8e0d2", a))
    # B sea, haze and sand
    b = [(full, ["#dfe2de", "#d6dcda", "#e7e5dc", "#cfd8d8"], D(2), .36, .050, .3), (below(lambda X: .30 + .02 * np.sin(2 * X)), ["#c6d1d3", "#bccacd", "#d3d9d6"], D(2), .36, .045, 2.0), (below(lambda X: .485 + 0 * X), ["#5b8191", "#527888", "#668b99", "#4a6f80"], D(0), .36, .026, .25), (below(lambda X: .615 + .004 * np.sin(9 * X)), ["#7ea0a6", "#8aabaf", "#7397a0"], D(-1), .30, .022, 1.2), (below(lambda X: .705 + .010 * np.sin(5 * X + 1)), ["#f1efe8", "#e9e8e0"], D(-2), .24, .018, .8), (below(lambda X: .745 + .014 * np.sin(4 * X + .6)), ["#ddceb2", "#d4c3a4", "#e4d7bf"], D(-3), .32, .042, .5)]
    x0, y0, x1, y1 = PX["art_b"]; place("art_b", paint(x1 - x0, y1 - y0, 15, "#d9dcd8", b))
    # C ridges in the haze
    R = lambda b0, a, k, p: below(lambda X: b0 - a * (np.sin(k * X + p) + .45 * np.sin(2.3 * k * X + 1.7 * p) + .2 * np.sin(5.1 * k * X + p)))
    q = [(full, ["#f0e7da", "#ece2d3", "#f3ecdf", "#efe0cc"], D(4), .34, .055, .3), (circ(1.50, .27, .082), ["#e2b98b", "#e8c39a"], around(1.5, .27), .09, .02, .4), (R(.47, .050, 2.1, .4), ["#d3d9d4", "#ccd4cf"], D(-8), .24, .034, .5), (R(.56, .055, 2.7, 2.3), ["#b4c2bd", "#adbcb7"], D(10), .24, .034, .5), (R(.66, .050, 3.1, 4.0), ["#8fa39f", "#879c98", "#98aba6"], D(-7), .24, .032, .45), (R(.77, .045, 2.4, 5.2), ["#667f7e", "#5f7877", "#6f8887"], D(8), .24, .032, .4), (R(.89, .040, 3.4, .9), ["#3f5757", "#385050", "#475f5e"], D(-5), .24, .032, .4)]
    x0, y0, x1, y1 = PX["art_c"]; place("art_c", paint(x1 - x0, y1 - y0, 25, "#efe6d8", q))
    yy, xx = np.mgrid[0:N, 0:N].astype(np.float32); weave = .5 * (np.sin(xx * math.pi / 2.6) * np.sign(np.sin(yy * math.pi / 5.2)) + np.sin(yy * math.pi / 2.6) * np.sign(np.sin(xx * math.pi / 5.2))); ht = Z * 5.5 + .10 * weave; ao = np.clip(1 - .7 * np.maximum(0, cv2.GaussianBlur(ht, (0, 0), 3) - ht), .65, 1)
    put("lobby_art", np.clip(A * ao[..., None] ** .4, 0, 1), normal_from(cv2.GaussianBlur(ht, (0, 0), .8), 1.3), ao, np.clip(.55 + .08 * noise(N, 30, 8, 4), .35, .8), np.clip(.5 + .5 * ht, 0, 1), .55, png)


# ------------------------------------------------------------------ printed matter
CW, CH = 372, 124                                        # one name plate in pixels; the "dir" region holds 5 x 6 of them
PLATES = {**{f"o{i}": (i - 1, 1) for i in range(1, 19)}, "blank": (18, 1), "clinics": (20, 2), "retail": (22, 1), "cafe": (23, 1), "lobby": (25, 1), "roof": (26, 1), "o2.1": (28, 1), "o8.1": (29, 1)}
def plate_uv(k, pad=3):
    """uv rectangle of a name plate: o1…o18, o2.1, o8.1, blank, clinics, retail, cafe, lobby, roof"""
    c, w = PLATES[k]; x, y = c % 5 * CW, c // 5 * CH; return (x + pad) / N, 1 - (y + CH - pad) / N, (x + w * CW - pad) / N, 1 - (y + pad) / N


def printset(png):
    A = np.ones((N, N, 3), np.float32); R = np.full((N, N), .5, np.float32); H = np.full((N, N), .5, np.float32); rr = np.random.default_rng(2); im = Image.new("RGB", (N, N), "#d9d4c9"); d = ImageDraw.Draw(im); d.rectangle([0, 0, 1864, 748], fill="#efe9dc")
    txt = {**{f"o{i}": (f"משרד {i}", f"Office {i}") for i in (*range(1, 19), 2.1, 8.1)}, "clinics": ("מרפאות וקליניקות", "Clinics"), "retail": ("מסחר", "Retail"), "cafe": ("בית קפה", "Café"), "lobby": ("לובי", "Lobby"), "roof": ("גג", "Rooftop")}
    for k, (hb, en) in txt.items(): c, w = PLATES[k]; x, y = c % 5 * CW, c // 5 * CH; text(im, (x + w * CW - 24, y + 79), hb, "assistant", 700, 52, "#1f1a14", "r", 0); text(im, (x + (12 if "." in en else 24), y + 76), en, "manrope", 600, 23 if "." in en else 27, "#5a5042", "l", 0)
    # two book covers: arcs, horizon
    x0, y0, x1, y1 = PX["cover_a"]; d.rectangle([x0, y0, x1, y1], fill="#e8e1d3"); c = (x0 + x1) / 2
    for q, col in ((190, "#bd7f60"), (145, "#d9b295"), (100, "#2f3c47"), (56, "#c99d57")): d.pieslice([c - q, y0 + 330 - q, c + q, y0 + 330 + q], 180, 360, fill=col); d.rectangle([c - q, y0 + 329, c + q, y0 + 430], fill=col)
    text(im, (x0 + 34, y0 + 92), "FORM", "manrope", 800, 66, "#22262a", "l", 8); text(im, (x0 + 34, y1 - 52), "stone / light / space", "manrope", 500, 25, "#4c4a45")
    x0, y0, x1, y1 = PX["cover_c"]; d.rectangle([x0, y0, x1, y1], fill="#f3f1ec"); d.rectangle([x0 + 36, y0 + 40, x1 - 36, y0 + 400], fill="#9db0ad"); d.polygon([(x0 + 36, y0 + 400), (x0 + 36, y0 + 280), (x0 + 170, y0 + 220), (x0 + 300, y0 + 290), (x1 - 36, y0 + 200), (x1 - 36, y0 + 400)], fill="#5b7472"); d.polygon([(x0 + 36, y0 + 400), (x0 + 36, y0 + 345), (x0 + 220, y0 + 300), (x1 - 36, y0 + 350), (x1 - 36, y0 + 400)], fill="#33494a"); text(im, (x0 + 36, y0 + 478), "HORIZON", "manrope", 800, 56, "#26323d", "l", 3); text(im, (x0 + 36, y0 + 530), "landscape & architecture", "manrope", 500, 25, "#5c6467")
    x0, y0, x1, y1 = PX["caption"]; d.rectangle([x0, y0, x1, y1], fill="#fbfaf6"); text(im, (x1 - 36, y0 + 84), "ללא כותרת", "assistant", 700, 50, "#1f2224", "r"); text(im, (x1 - 36, y0 + 140), "שמן על בד", "assistant", 500, 36, "#5c5f61", "r"); text(im, (x0 + 36, y0 + 196), "Untitled, oil on canvas", "manrope", 500, 31, "#5c5f61")
    x0, y0, x1, y1 = PX["open"]; d.rectangle([x0, y0, x1, y1], fill="#22262a"); c = (x0 + x1) / 2; text(im, (c, y0 + 150), "פתוח", "assistant", 700, 120, "#f1ece1", "c", 3); text(im, (c, y0 + 250), "OPEN", "manrope", 700, 66, "#c9a45c", "c", 14)
    # architecture magazine (p11)
    x0, y0, x1, y1 = PX["mag"]; w, h = x1 - x0, y1 - y0; d.rectangle([x0, y0, x1, y1], fill="#f4f3ef"); text(im, (x0 + w / 2, y0 + 88), "ARCHITECTURE", "manrope", 800, 60, "#16171a", "c", 2); gx, gy = x0 + 26, y0 + 118; gw, gh = w - 52, h - 210; g = np.linspace(0, 1, gh)[:, None] * np.ones((1, gw)); G = Image.fromarray(np.uint8(205 - 70 * g)); im.paste(G.convert("RGB"), (gx, gy))
    p = lambda u, v: (gx + u * gw, gy + v * gh); d.polygon([p(.04, .80), p(.52, .14), p(.98, .62), p(.98, .92), p(.04, .92)], fill="#5a5d62"); d.polygon([p(.04, .80), p(.52, .14), p(.60, .92), p(.04, .92)], fill="#8c8f94"); d.polygon([p(0, .92), p(1, .92), p(1, 1), p(0, 1)], fill="#3e4044")
    for q in range(17): t = q / 17; a, b = (.04 + .48 * t, .80 - .66 * t), (.04 + .56 * t, .92); d.line([p(*a), p(*b)], fill="#6b6e73", width=3)
    for q in range(1, 9): t = q / 9; d.line([p(.04 + .0 * t, .80 + .12 * t), p(.52 + .08 * t, .14 + .78 * t)], fill="#777a7f", width=3); d.line([p(.52 + .08 * t, .14 + .78 * t), p(.98, .62 + .30 * t)], fill="#43464a", width=3)
    text(im, (x0 + 28, y1 - 46), "OFFICE BUILDINGS", "manrope", 700, 27, "#16171a", "l", 2); text(im, (x1 - 28, y1 - 46), "No. 12", "manrope", 500, 27, "#54575c", "r")
    # coffee bag label, price card, jar label
    x0, y0, x1, y1 = PX["bag"]; c = (x0 + x1) / 2; d.rectangle([x0, y0, x1, y1], fill="#f1ece1"); d.rectangle([x0 + 16, y0 + 16, x1 - 16, y1 - 16], outline="#2a2521", width=5); text(im, (c, y0 + 150), "COFFEE", "manrope", 800, 66, "#2a2521", "c", 6); text(im, (c, y0 + 235), "קפה טרי", "assistant", 700, 62, "#2a2521", "c"); d.ellipse([c - 62, y0 + 280, c + 62, y0 + 372], fill="#7a4a2b"); d.line([(c - 56, y0 + 330), (c - 10, y0 + 318), (c + 14, y0 + 334), (c + 56, y0 + 322)], fill="#f1ece1", width=9); text(im, (c, y0 + 440), "250 g", "manrope", 600, 40, "#2a2521", "c")
    x0, y0, x1, y1 = PX["card"]; c = (x0 + x1) / 2; d.rectangle([x0, y0, x1, y1], fill="#fbf9f3"); text(im, (c, y0 + 120), "קרואסון", "assistant", 700, 92, "#2a2521", "c"); text(im, (c, y0 + 226), "14 ₪" if 0 else "14", "manrope", 700, 84, "#a5562f", "c"); x0, y0, x1, y1 = PX["label"]; c = (x0 + x1) / 2; d.rectangle([x0, y0, x1, y1], fill="#2a2d2c"); text(im, (c, y0 + 150), "TEA", "manrope", 700, 96, "#efe9dc", "c", 14)
    for k, (t, pr) in CARDS.items(): x0, y0, x1, y1 = PX[f"card_{k}"]; c = (x0 + x1) / 2; d.rectangle([x0, y0, x1, y1], fill="#fbf9f3"); text(im, (c, y0 + 64), t, "assistant", 700, 44, "#2a2521", "c"); text(im, (c, y0 + 126), pr, "manrope", 700, 48, "#a5562f", "c")
    for k in ("coffee", "sugar"): x0, y0, x1, y1 = PX[f"label_{k}"]; c = (x0 + x1) / 2; d.rectangle([x0, y0, x1, y1], fill="#2a2d2c"); text(im, (c, y0 + 80), k.upper(), "manrope", 700, 44, "#efe9dc", "c", 7)
    cols = ["#7d3b2c", "#2d4257", "#c9b38c", "#3d4a3c", "#e4ddd0", "#a56a3c", "#1f2226", "#8a8f94", "#d1c4ad", "#54402f", "#6d7f8c", "#b8472f"]; x0, y0, x1, y1 = PX["spines"]
    for q in range(12): yy = y0 + q * 112; d.rectangle([x0, yy, x1, yy + 111], fill=cols[q]); d.rectangle([x0 + 14, yy + 34, x0 + 96, yy + 50], fill="#efe6d2" if q not in (2, 4, 8) else "#3a3026"); d.rectangle([x0 + 14, yy + 62, x0 + 70, yy + 70], fill="#efe6d2" if q not in (2, 4, 8) else "#3a3026"); d.line([(x0 + 120, yy), (x0 + 120, yy + 111)], fill="#d9b56a", width=5)
    x0, y0, x1, y1 = PX["aio"]; d.rectangle([x0, y0, x1, y1], fill="#c9a45c"); x0, y0, x1, y1 = PX["caption_b"]; d.rectangle([x0, y0, x1, y1], fill="#fbfaf6"); text(im, (x1 - 26, y0 + 58), "לולאה", "assistant", 700, 46, "#1f2224", "r"); text(im, (x1 - 26, y0 + 112), "אבן", "assistant", 500, 34, "#5c5f61", "r"); text(im, (x0 + 26, y0 + 110), "Loop, stone", "manrope", 500, 30, "#5c5f61")
    for n, c in (("white", "#f4f2ec"), ("dark", "#1d1f22"), ("kraft", "#b98f61")): d.rectangle(PX[n], fill=c)
    A = lin(np.asarray(im, np.float32) / 255).copy(); L = A.mean(2); x0, y0, x1, y1 = PX["dir"]; m = cv2.GaussianBlur((L < .25).astype(np.float32), (0, 0), 1.0); H[y0:y1, x0:x1] = .5 - .35 * m[y0:y1, x0:x1]; R[y0:y1, x0:x1] = .36 + .25 * m[y0:y1, x0:x1]; f = cv2.GaussianBlur(rr.standard_normal((N, N)).astype(np.float32), (0, 0), 1.3); f /= f.std()
    x0, y0, x1, y1 = PX["kraft"]; A[y0:y1, x0:x1] *= (1 + .045 * f[y0:y1, x0:x1])[..., None]; A *= (1 + .006 * f)[..., None]
    x0, y0, x1, y1 = PX["keys"]; m = furniture_keys.draw(text)[..., None]; A[y0:y1, x0:x1] = lin(srgb("#d5d8da")) * m + np.array(MAT["plastic_black"]["avg"], np.float32) * (1 - m)        # key tops: the mean colour of plastic_black, light print
    put("lobby_print", np.clip(A, 0, 1), normal_from(H, 1.0), np.ones((N, N), np.float32), R, H, .5, png)


# ------------------------------------------------------------------ olive bark (tiles both ways, 0.5 m)
def bark(png):
    from scipy.ndimage import gaussian_filter as gf; from scipy.spatial import cKDTree
    n = 1024; r = np.random.default_rng(31); nz = lambda sy, sx: (lambda q: (q / q.std()).astype(np.float32))(gf(r.standard_normal((n, n)), (sy, sx), mode="wrap")); Y, X = np.mgrid[0:n, 0:n] / n; wx, wy = .012 * nz(70, 22) + .004 * nz(22, 9), .020 * nz(60, 30)
    def cells(cu, cv, seed, jit=.85):
        g = np.random.default_rng(seed); P = np.stack([(np.repeat(np.arange(cu), cv) + .5 + jit * (g.random(cu * cv) - .5)) % cu, (np.tile(np.arange(cv), cu) + .5 * (np.repeat(np.arange(cu), cv) % 2) + jit * (g.random(cu * cv) - .5)) % cv], 1); d, i = cKDTree(P, boxsize=[cu, cv]).query(np.stack([((X + wx) * cu % cu).ravel(), ((Y + wy) * cv % cv).ravel()], 1), k=2); return (d[:, 1] - d[:, 0]).reshape(n, n), g.random(cu * cv)[i[:, 0]].reshape(n, n)
    st = lambda a, b, x: (lambda t: t * t * (3 - 2 * t))(np.clip((x - a) / (b - a), 0, 1)); e1, c1 = cells(10, 4, 5); e2, c2 = cells(26, 11, 9); fib = nz(26, 1.6); grain = nz(1.3, 1.0); low = nz(90, 60); fur = st(.02, .42, e1); crk = st(.02, .30, e2)
    H = .52 * fur * (.75 + .25 * c1) + .30 * crk * (.55 + .45 * c2) + .045 * fib + .012 * grain; H = np.clip((H - H.min()) / (np.percentile(H, 99.8) - H.min()), 0, 1).astype(np.float32); H = gf(H, .8, mode="wrap"); k = 9.0; gx, gy = (np.roll(H, -1, 1) - np.roll(H, 1, 1)) / 2 * k, (np.roll(H, -1, 0) - np.roll(H, 1, 0)) / 2 * k; nrm = np.dstack([-gx, gy, np.ones_like(H)]); nrm /= np.linalg.norm(nrm, axis=2, keepdims=True)
    cav = np.clip(1 - 2.4 * np.clip(gf(H, 9, mode="wrap") - H, 0, 1), .25, 1); C = lambda h: lin(srgb(h)); t = np.clip(H * 1.15 + .10 * fib * .5 + .10 * (c2 - .5), 0, 1)[..., None]; A = C("#2b2119") * (1 - st(0, .45, t)) + C("#6d5c4b") * st(0, .45, t); u = st(.45, 1.0, t); A = A * (1 - u) + C("#988c7c") * u; w = np.clip(.5 + .35 * low, 0, 1)[..., None]; A = A * (1 - .30 * w) + A * np.array([1.10, .90, .74]) * .30 * w * 1.05; li = (st(.9, 2.0, low + .35 * nz(12, 12)) * st(.45, .8, H))[..., None] * .45; A = A * (1 - li) + C("#9da08c") * li; A = np.clip(A * (1 + .05 * grain)[..., None], 0, 1)
    put("lobby_bark", A.astype(np.float32), nrm.astype(np.float32), cav.astype(np.float32), np.clip(.86 + .08 * (1 - H), 0, 1).astype(np.float32), H, .9, png)


def marble(png):
    """dark brown marble: warm mottled ground, brecciated patches, a net of fine light veins and some long diagonal ones (front of the page 12 desk), 1.5 m, seamless"""
    from scipy.ndimage import gaussian_filter as gf; from scipy.spatial import cKDTree
    n = 1024; r = np.random.default_rng(77); nz = lambda s: (lambda q: (q / q.std()).astype(np.float32))(gf(r.standard_normal((n, n)), s, mode="wrap")); Y, X = np.mgrid[0:n, 0:n] / n; st = lambda a, b, x: (lambda t: t * t * (3 - 2 * t))(np.clip((x - a) / (b - a), 0, 1))
    wx, wy = .020 * nz(80) + .008 * nz(26) + .0022 * nz(7), .020 * nz(80) + .008 * nz(26) + .0022 * nz(7)
    def cells(k, seed, w=1.0):
        g = np.random.default_rng(seed); P = np.zeros((0, 2))
        for q in g.random((k * 9, 2)):                                                       # random centres, but never two close together
            if len(P) < k and (not len(P) or np.linalg.norm((P - q + .5) % 1 - .5, axis=1).min() > .58 / math.sqrt(k)): P = np.concatenate([P, [q]])
        k = len(P); d, i = cKDTree(P, boxsize=1).query(np.stack([((X + w * wx) % 1).ravel(), ((Y + w * wy) % 1).ravel()], 1), k=2); return ((d[:, 1] - d[:, 0]).reshape(n, n) * math.sqrt(k)).astype(np.float32), g.random(k)[i[:, 0]].reshape(n, n).astype(np.float32)
    e1, c1 = cells(34, 3); e2, c2 = cells(210, 4); e3, c3 = cells(1300, 5, 1.3); low, mid, fine, grain = nz(120), nz(30), nz(6), nz(1.2)
    line = lambda e, w: np.clip(1 - e / np.maximum(w, 1e-4), 0, 1) ** 1.4
    v1 = line(e1, .013 + .020 * st(-.2, 1.8, nz(40))) * st(-.5, .7, nz(70)); v2 = line(e2, .026 + .036 * st(0, 2, nz(22))) * st(.35, 1.4, nz(46)); v3 = line(e3, .08) * st(.7, 1.8, nz(38)) * .55
    def long(a, b, amp, wd, thr): p = (a * X + b * Y) * 2 * math.pi + amp * nz(75) + .16 * nz(18) + .05 * nz(6); g = np.hypot(np.roll(p, -1, 1) - p, np.roll(p, -1, 0) - p); g = np.where(g > 1, .02, g); return np.clip(1 - np.abs(np.sin(p)) / np.maximum(g, .004) / (wd * (1 + .6 * nz(30)).clip(.35, 2.4)), 0, 1) ** 1.2 * st(thr, thr + .9, nz(64))      # width in pixels
    v4 = np.maximum(long(1, 1, .9, 1.9, -.1), long(2, -1, .8, 1.7, .3)); dark = line(e2, .06) * st(.2, 1.2, nz(50)) * .5
    C = lambda h: lin(srgb(h)); t = np.clip(.45 + .07 * low + .09 * mid + .06 * fine + .13 * (c1 - .5) + .20 * (c2 - .5) + .13 * (c3 - .5), 0, 1)[..., None]; A = C("#2a1e16") * (1 - st(0, .5, t)) + C("#493729") * st(0, .5, t); u = st(.5, 1, t); A = A * (1 - u) + C("#6f5441") * u
    A = A * (1 - .55 * dark[..., None]) * (1 + .035 * grain)[..., None]; V = np.clip(np.maximum.reduce([.55 * v1, .46 * v2, .32 * v3, .60 * v4]) * (1 + .15 * fine), 0, .85)[..., None]; A = np.clip(A * (1 - V) + C("#c8ab8b") * V, 0, 1); V = V[..., 0]
    H = np.clip(.62 + .05 * mid - .30 * V - .18 * dark + .012 * fine, 0, 1).astype(np.float32); put("lobby_marble", A.astype(np.float32), normal_from(gf(H, .7, mode="wrap").astype(np.float32), 1.1).astype(np.float32), np.ones((n, n), np.float32), np.clip(.30 + .10 * V + .03 * mid + .02 * fine, .16, .6).astype(np.float32), H, .30, png)


if __name__ == "__main__":
    a = [x for x in sys.argv[1:] if not x.startswith("-")]; png = "--png" in sys.argv
    for n, f in (("chalk", chalk), ("art", art), ("print", printset), ("bark", bark), ("marble", marble)):
        if not a or n in a: f(png); print(n, "done", flush=True)
