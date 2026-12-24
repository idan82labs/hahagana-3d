"""Screen contents as geometry: every interface colour is an emissive material (screen_ui_*), so screens glow correctly without textures.
The interface is authored in pixels (1920 x 1080, origin top left). Panels form ONE plane without overlaps (Mosaic); text sits 0.3 mm in front of it."""
from furniture_work_kit import *


class Mosaic:
    """painter's algorithm on rectangles: a later rectangle cuts the earlier ones, the result is a partition of the plane"""
    def __init__(self): self.R = []

    def paint(self, x0, y0, x1, y1, m):
        out = []
        for a0, b0, a1, b1, k in self.R:
            if a1 <= x0 or a0 >= x1 or b1 <= y0 or b0 >= y1: out.append((a0, b0, a1, b1, k)); continue
            if b0 < y0: out.append((a0, b0, a1, y0, k))
            if b1 > y1: out.append((a0, y1, a1, b1, k))
            lo, hi = max(b0, y0), min(b1, y1)
            if a0 < x0: out.append((a0, lo, x0, hi, k))
            if a1 > x1: out.append((x1, lo, a1, hi, k))
        self.R = out + [(x0, y0, x1, y1, m)]


class UI:
    """W x H metres of active area in the local frame of a.face(): x right, y up, z to the viewer"""
    def __init__(self, a, W, H, pw=1920): self.a, self.k, self.W, self.H, self.pw, self.ph = a, W / pw, W, H, pw, H / W * pw; self.M = Mosaic(); self.T = []; self.rng = random.Random(3)

    def r(self, x, y, w, h, m):
        self.M.paint(max(x, 0), max(y, 0), min(x + w, self.pw), min(y + h, self.ph), m)

    def t(self, x, y, w, h, m):
        if self.a.L < 2: self.T.append((x, y, x + w, y + h, m))

    def lines(self, x, y, w, n, lh=24, m="mid", last=.6, hh=.40, words=(28, 110)):
        """n lines of greeked text: words at LOD0, whole lines at LOD1"""
        for i in range(n):
            L = w * (last if i == n - 1 and n > 1 else self.rng.uniform(.93, 1)); yy = y + i * lh
            if self.a.L == 1: self.t(x, yy, L * .96, lh * hh * .9, m)
            elif self.a.L == 0:
                p = 0
                while p < L - 12: q = min(self.rng.uniform(*words), L - p); self.t(x + p, yy, q, lh * hh, m); p += q + lh * .34

    def emit(self, z=0.0, dz=3e-4):
        for R, zz in ((self.M.R, z), (self.T, z + dz)):
            by = defaultdict(list); [by[r[4]].append(r) for r in R]
            for m, L in by.items():
                P = np.array([[(x0, y1), (x1, y1), (x1, y0), (x0, y0)] for x0, y0, x1, y1, _ in L], float).reshape(-1, 2) * self.k; V = np.c_[P[:, 0] - self.W / 2, self.H / 2 - P[:, 1], np.full(len(P), zz)]
                self.a.add(V, [tuple(range(i, i + 4)) for i in range(0, len(V), 4)], "screen_ui_" + m, V[:, :2], np.tile((0, 0, 1.), (len(V), 1)))


def taskbar(u, dark="ink"):
    u.r(0, u.ph - 44, u.pw, 44, dark)
    for i, c in enumerate(("blue", "white", "gold", "green", "grey", "red", "blue")): u.t(u.pw / 2 - 180 + i * 52, u.ph - 33, 22, 22, c)
    u.t(u.pw - 112, u.ph - 32, 82, 8, "grey"); u.t(u.pw - 96, u.ph - 18, 66, 8, "mid"); u.t(18, u.ph - 33, 22, 22, "blue")


def doc(u):
    """report with a bar chart, light theme"""
    u.r(0, 0, 1920, 1080, "grey"); u.r(0, 0, 1920, 42, "navy"); u.r(16, 8, 260, 34, "white"); u.r(0, 42, 1920, 56, "white"); u.r(0, 98, 64, 940, "navy"); u.r(64, 98, 270, 940, "white"); u.r(430, 128, 900, 910, "white")
    u.t(34, 20, 150, 9, "ink"); u.t(300, 20, 130, 9, "mid"); u.t(470, 20, 160, 9, "mid")
    for i in range(3): u.t(1800 + i * 38, 18, 12, 12, "grey")
    for i in range(16): u.t(26 + i * 46 + (i // 4) * 26, 59, 22, 22, ("mid", "ink", "mid", "blue")[i % 4])
    u.r(1690, 56, 120, 28, "blue")
    for i in range(7): u.t(22, 126 + i * 62, 20, 20, "gold" if i == 1 else "mid")
    u.r(64, 196, 270, 44, "blue")
    for i in range(13): u.t(112, 126 + i * 44 - 1, 100 + (i * 47) % 90, 10, "white" if i == 2 else "mid"); u.t(84, 126 + i * 44 - 3, 14, 14, "gold" if i == 2 else "grey")
    u.t(500, 178, 520, 24, "navy"); u.t(500, 214, 300, 10, "gold"); u.lines(500, 254, 760, 6); u.lines(500, 418, 760, 4)
    u.r(500, 540, 360, 250, "grey"); u.r(900, 540, 360, 250, "grey")
    for i, (p, q) in enumerate(((.42, .30), (.55, .38), (.50, .52), (.70, .47), (.82, .60), (.94, .71))): x = 524 + i * 54; u.r(x, 770 - 200 * p, 18, 200 * p, "navy"); u.r(x + 20, 770 - 200 * q, 18, 200 * q, "gold")
    for i, p in enumerate((.92, .74, .61, .48, .33)): u.r(924, 566 + i * 42, 300 * p, 20, ("blue", "blue", "green", "gold", "red")[i])
    u.lines(500, 826, 760, 7)
    for y, h in ((128, 210), (360, 330), (712, 326)): u.r(1400, y, 460, h, "white")
    u.t(1430, 156, 170, 12, "ink"); u.t(1430, 196, 210, 44, "navy"); u.t(1430, 264, 120, 12, "green"); u.t(1570, 264, 90, 10, "grey"); [u.r(1688 + i * 24, 284 - h, 15, h, "blue" if i < 5 else "gold") for i, h in enumerate((38, 52, 46, 70, 84, 112))]
    for i in range(6): u.t(1430, 392 + i * 48, 26, 26, ("blue", "gold", "green", "red", "navy", "mid")[i]); u.lines(1474, 396 + i * 48, 330, 1, 22, "mid")
    u.t(1430, 740, 200, 12, "ink"); u.lines(1430, 776, 400, 9, 27); taskbar(u)


def cad(u):
    """floor plan in a drawing program, dark theme"""
    u.r(0, 0, 1920, 1080, "black"); u.r(0, 0, 1920, 34, "ink"); u.r(0, 34, 1920, 78, "grey"); u.r(0, 112, 1920, 28, "ink"); u.r(1580, 140, 340, 860, "ink"); u.r(0, 1000, 1920, 36, "ink")
    for i in range(22): u.t(28 + i * 60 + (i // 5) * 30, 48, 30, 30, ("ink", "mid", "blue", "ink", "mid")[i % 5]); u.t(28 + i * 60 + (i // 5) * 30, 88, 34, 7, "mid")
    for i in range(4): u.t(24 + i * 150, 121, 100, 9, "white" if i == 1 else "mid")
    X, Y, S = 130, 200, 19.4; wall = lambda x0, y0, x1, y1, m="white", t=9: u.r(X + min(x0, x1) * S - t / 2, Y + min(y0, y1) * S - t / 2, abs(x1 - x0) * S + t, abs(y1 - y0) * S + t, m)
    for w in ((0, 0, 71, 0), (0, 0, 0, 27), (0, 27, 32.5, 27), (32.5, 27, 60.5, 27), (60.5, 27, 60.5, 12), (60.5, 12, 71, 12), (71, 12, 71, 0)): wall(*w, t=11)
    for i in range(1, 9): wall(i * 7.8, 0, i * 7.8, 10.6, t=6)
    for i in range(1, 7): wall(i * 8.4, 13, i * 8.4, 27, t=6)
    for i in range(8): wall(i * 7.8 + .8, 10.6, (i + 1) * 7.8 - 1.4, 10.6, t=6); wall((i + 1) * 7.8 - 1.4, 10.6, (i + 1) * 7.8 - .2, 10.6, "gold", 4)
    for i in range(7): wall(i * 8.4 + .8, 13, (i + 1) * 8.4 - 1.4, 13, t=6)
    wall(26, 15.5, 34, 15.5, "blue", 5); wall(26, 22, 34, 22, "blue", 5)
    if u.a.L == 0:
        for i in range(8):
            for j in range(4): x, y = X + (i * 7.8 + 1.6 + (j % 2) * 3.4) * S, Y + (2.2 + (j // 2) * 4.2) * S; u.t(x, y, 30, 15, "mid"); u.t(x + 10, y + 19, 10, 9, "green")
        for i in range(6):
            for j in range(4): x, y = X + (i * 8.4 + 2 + (j % 2) * 3.4) * S, Y + (17 + (j // 2) * 5) * S; u.t(x, y, 30, 15, "mid"); u.t(x + 10, y + 19, 10, 9, "green")
        u.t(X, Y - 36, 71 * S, 3, "red"); [u.t(X + i * 7.8 * S, Y - 44, 3, 18, "red") for i in range(10)]; [u.t(X + i * 7.8 * S + 56, Y - 56, 44, 11, "red") for i in range(9)]
        for i in range(8): u.t(X + i * 7.8 * S + 50, Y + 118, 40, 12, "gold")
    u.t(1604, 160, 130, 12, "white")
    for i in range(17): u.t(1604, 200 + i * 44, 18, 18, ("white", "gold", "blue", "green", "red", "mid")[i % 6]); u.lines(1640, 204 + i * 44, 230, 1, 24, "mid", words=(40, 120))
    u.lines(24, 1012, 620, 1, 26, "grey"); taskbar(u)


def mail(u):
    u.r(0, 0, 1920, 1080, "white"); u.r(0, 0, 1920, 52, "blue"); u.r(560, 10, 640, 32, "white"); u.r(0, 52, 250, 986, "grey"); u.r(250, 52, 1670, 52, "grey"); u.r(780, 104, 3, 934, "grey")
    u.t(24, 20, 130, 14, "white"); u.t(590, 21, 190, 10, "mid"); u.r(24, 74, 200, 40, "blue"); u.t(70, 89, 100, 10, "white"); u.r(0, 176, 250, 40, "white"); u.r(0, 176, 5, 40, "blue")
    for i in range(12): u.t(30, 146 + i * 42, 16, 16, "blue" if i == 1 else "mid"); u.t(62, 149 + i * 42, 70 + (i * 37) % 90, 10, "ink" if i == 1 else "mid")
    for i in range(9): u.t(276 + i * 74, 68, 20, 20, "mid"); u.t(302 + i * 74, 73, 34, 9, "mid")
    u.r(250, 196, 530, 92, "grey"); u.r(250, 196, 5, 92, "blue")
    for i in range(10): y = 104 + i * 92; u.r(272, y + 22, 44, 44, ("gold", "blue", "green", "navy", "red")[i % 5]); u.t(334, y + 16, 130 + (i * 53) % 90, 12, "ink"); u.t(690, y + 17, 60, 9, "mid"); u.lines(334, y + 40, 410, 1, 24, "ink" if i < 3 else "mid"); u.lines(334, y + 63, 400, 1, 22, "mid")
    u.t(830, 140, 560, 24, "ink"); u.r(830, 196, 52, 52, "blue"); u.t(900, 202, 220, 12, "ink"); u.t(900, 226, 320, 9, "mid"); u.lines(830, 296, 960, 5, 27); u.lines(830, 456, 960, 3, 27)
    u.r(830, 560, 470, 270, "navy"); u.r(850, 720, 60, 90, "gold"); u.r(930, 670, 60, 140, "gold"); u.r(1010, 610, 60, 200, "gold"); u.r(1090, 640, 60, 170, "gold"); u.r(1320, 560, 470, 270, "grey"); u.r(1350, 590, 200, 14, "ink"); u.lines(1350, 630, 400, 7, 27); u.lines(830, 870, 960, 5, 27); taskbar(u)


def dash(u):
    """analytics dashboard, dark theme"""
    u.r(0, 0, 1920, 1080, "ink"); u.r(0, 0, 220, 1036, "navy"); u.r(0, 0, 1920, 56, "navy"); u.t(28, 22, 120, 14, "gold"); u.r(0, 140, 220, 44, "blue")
    for i in range(9): u.t(30, 110 + i * 44, 14, 14, "gold" if i == 1 else "mid"); u.t(60, 112 + i * 44, 60 + (i * 41) % 70, 9, "white" if i == 1 else "mid")
    for i in range(4): x = 250 + i * 416; u.r(x, 84, 392, 150, "navy"); u.t(x + 24, 108, 130, 10, "mid"); u.t(x + 24, 136, 170, 40, "white"); u.t(x + 24, 198, 90, 10, ("green", "green", "red", "gold")[i]); [u.r(x + 240 + j * 20, 206 - h, 12, h, ("blue", "green", "red", "gold")[i]) for j, h in enumerate(((30, 44, 38, 62, 74, 90), (60, 52, 66, 58, 80, 96), (90, 70, 74, 52, 48, 36), (40, 48, 60, 64, 80, 78))[i])]
    u.r(250, 260, 1080, 440, "navy"); u.t(276, 286, 220, 13, "white"); [u.t(276, 340 + i * 66, 1030, 2, "mid") for i in range(5)]
    for i in range(24): h = 90 + 120 * (1 + sin(i * .55)) + i * 3; g = h * (.52 + .1 * sin(i * 1.3)); u.r(300 + i * 42, 670 - h, 26, h - g, "blue"); u.r(300 + i * 42, 670 - g, 26, g, "gold")
    u.r(1354, 260, 536, 440, "navy"); u.t(1380, 286, 180, 13, "white"); [(u.t(1380, 336 + i * 44, 130 + (i * 29) % 60, 10, "mid"), u.r(1590, 332 + i * 44, 270 * p, 18, ("green", "green", "blue", "blue", "gold", "gold", "red", "red")[i])) for i, p in enumerate((.96, .88, .73, .66, .52, .41, .30, .18))]
    u.r(250, 726, 1640, 284, "navy"); u.t(276, 750, 200, 13, "white")
    for i in range(6): u.t(276, 790 + i * 36, 12, 12, ("green", "green", "gold", "green", "red", "green")[i]); [u.t(310 + j * 310, 791 + i * 36, 110 + ((i * 5 + j * 3) * 23) % 130, 10, "grey" if j == 0 else "mid") for j in range(5)]
    taskbar(u, "black")


def mfp(u):
    """touch panel of a multifunction printer"""
    u.r(0, 0, u.pw, u.ph, "grey"); u.r(0, 0, u.pw, 130, "navy"); u.r(0, u.ph - 120, u.pw, 120, "ink"); u.t(60, 48, 420, 34, "white"); u.t(u.pw - 260, 48, 200, 34, "mid")
    for i, c in enumerate(("blue", "green", "gold", "navy", "red", "blue", "mid", "green")): x, y = 90 + (i % 4) * 450, 200 + (i // 4) * 400; u.r(x, y, 400, 340, "white"); u.t(x + 130, y + 50, 140, 140, c); u.t(x + 80, y + 250, 240, 34, "ink")
    for i in range(3): u.t(u.pw / 2 - 260 + i * 220, u.ph - 80, 80, 40, "white")


def _simplify(P, e):
    """Douglas-Peucker on a closed outline"""
    P = np.asarray(P, float); k = int(np.argmax(np.linalg.norm(P - P[0], axis=1)))
    def dp(Q):
        if len(Q) < 3: return Q[:-1]
        d = Q[-1] - Q[0]; n = np.linalg.norm(d); h = np.abs(d[0] * (Q[:, 1] - Q[0, 1]) - d[1] * (Q[:, 0] - Q[0, 0])) / n if n > 1e-12 else np.linalg.norm(Q - Q[0], axis=1); i = int(np.argmax(h))
        return Q[:1] if h[i] < e else np.concatenate([dp(Q[:i + 1]), dp(Q[i:])])
    return np.concatenate([dp(P[:k + 1]), dp(np.concatenate([P[k:], P[:1]]))])


def logo(a, w, m, z=0.0, c=(0, 0), eps=.004):
    """STATUS mark (data/brand/logo.json), w metres wide, centred at c"""
    d = json.loads((ROOT / "data/brand/logo.json").read_text()); h = d["aspect_h_over_w"]
    for p in d["mark"]:
        R = [_simplify(p["outer"], eps)] + [_simplify(q, eps) for q in p.get("holes", [])]; R = [r for r in R if len(r) > 2]; q = np.concatenate(R); T = earcut.triangulate_float64(q, np.cumsum([len(r) for r in R]).astype(np.uint32)).reshape(-1, 3)
        V = np.c_[c[0] + q[:, 0] * w, c[1] + (q[:, 1] - h / 2) * w, np.full(len(q), z)]; F = [t if np.cross(V[t[1]] - V[t[0]], V[t[2]] - V[t[0]])[2] > 0 else t[::-1] for t in T]; a.add(V, F, m, V[:, :2], np.tile((0, 0, 1.), (len(V), 1)))


def wall(u):
    """desktop with the STATUS wallpaper"""
    u.r(0, 0, u.pw, u.ph, "navy"); u.r(0, 0, u.pw, 30, "ink"); w = 640; u.r((u.pw - w) / 2, u.ph - 92, w, 70, "ink")
    for i, c in enumerate(("blue", "white", "gold", "green", "grey", "red", "blue", "white", "mid")): u.t((u.pw - w) / 2 + 26 + i * 67, u.ph - 80, 46, 46, c)
    u.t(24, 11, 60, 9, "white"); [u.t(110 + i * 62, 11, 40, 9, "grey") for i in range(5)]; u.t(u.pw - 120, 11, 92, 9, "white")


def far(a, W, H, kind, z, pw, cells):
    """LOD2: the finished interface averaged over a few cells, each in the nearest interface colour. Averaged in display space
    (that is how small details blend on screen), so that a monitor keeps its brightness when the LOD changes"""
    n, m = cells; k = 480 // n * n; h = round(k * H / W / m) * m; u = UI(Asset(0), W, H, pw); globals()[kind](u); D = json.loads((ROOT / f"data/materials.d/{TEAM}.json").read_text()); C = {q[10:]: np.array([int(v["emit"]["color"][i:i + 2], 16) / 255 for i in (1, 3, 5)]) for q, v in D.items() if q.startswith("screen_ui_")}; I = np.zeros((h, k, 3))
    for x0, y0, x1, y1, c in u.M.R + u.T: I[max(0, round(y0 / u.ph * h)):max(round(y1 / u.ph * h), round(y0 / u.ph * h) + (y1 - y0 > 6)), max(0, round(x0 / pw * k)):round(x1 / pw * k)] = C[c]
    G = I.reshape(m, h // m, n, k // n, 3).mean((1, 3)); N = list(C); P = np.array([C[c] for c in N])
    for j in range(m):
        i0, run = 0, None
        for i in range(n + 1):
            if i < n:
                q = int(np.argmin((P - G[j, i]) ** 2 @ (.30, .59, .11)))
            if i == n or (run is not None and q != run): a.flat(rrect((i - i0) * W / n, H / m, c=(((i0 + i) / n - 1) * W / 2, H / 2 - (j + .5) * H / m)), "screen_ui_" + N[run], z); i0 = i
            run = q


def screen(a, W, H, kind, z=0.0, pw=1920, cells=(3, 2)):
    """interface `kind` on the active area W x H at height z of the current a.face() frame"""
    if a.L == 2: return far(a, W, H, kind, z, pw, cells)
    u = UI(a, W, H, pw); globals()[kind](u); u.emit(z)
    if kind == "wall" and a.L < 2: logo(a, W * .15, "screen_ui_gold", z + 4e-4, (0, H * .03), a.q(.003, .008))
