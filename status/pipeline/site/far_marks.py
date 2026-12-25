"""Landmarks and everything thin of the far view -> work/marks.npz: refinery, tanks, stacks, silos, cooling tower, cranes (one coloured mesh),
pylons, cables, lattice masts, lamp posts (lines with a real width), parked cars, extra lights. Frame B, earth curvature applied.

    python3 far_marks.py

Sources: data/site/objects.json (landmarks measured on the drone panoramas), OpenStreetMap (storage tanks, power lines, parking areas, roads).
"""
import json, math, sys
from pathlib import Path
import numpy as np
from shapely.geometry import LineString, Point, Polygon
from shapely.strtree import STRtree

HERE = Path(__file__).resolve().parent; sys.path[:0] = [str(HERE)]
from far_osm import CACHE, features
from far_terrain import terrain, drop, en2b_np, b2en_np, CENTRE
SITE = HERE.parents[1] / "data/site"; rgb = lambda h: tuple(int(h[i:i + 2], 16) for i in (1, 3, 5)); dist = lambda x, y: math.hypot(x - CENTRE[0], y - CENTRE[1])


class Solid:
    def __init__(self): self.p, self.n, self.c, self.i = [], [], [], []

    def tri(self, P, N, C, I): k = sum(map(len, self.p)); self.p.append(np.asarray(P, float)); self.n.append(np.asarray(N, float)); self.c.append(np.broadcast_to(np.asarray(C, float), (len(P), 3))); self.i.append(np.asarray(I) + k)

    def lathe(self, x, y, prof, col, n=16):
        """prof: [(radius, z)…] from bottom to top; col: one colour or one per ring segment"""
        a = np.arange(n) / n * 2 * np.pi
        for j, ((r0, z0), (r1, z1)) in enumerate(zip(prof, prof[1:])):
            s = np.c_[np.cos(a), np.sin(a)]; k = np.r_[1:n, 0]; dr, dz = r1 - r0, z1 - z0; l = math.hypot(dr, dz) or 1; nz = -dr / l; nh = dz / l; P = np.r_[np.c_[x + s * [r0, r0] + 0, np.full(n, z0)], np.c_[x + s * [r1, r1] + 0, np.full(n, z1)]]; P[:, 0] = np.r_[x + s[:, 0] * r0, x + s[:, 0] * r1]; P[:, 1] = np.r_[y + s[:, 1] * r0, y + s[:, 1] * r1]; N = np.r_[np.c_[s * nh, np.full(n, nz)], np.c_[s * nh, np.full(n, nz)]]; i = np.arange(n); self.tri(P, N, col[j] if isinstance(col, list) else col, np.r_[np.c_[i, k, k + n], np.c_[i, k + n, i + n]] if r1 > .01 else np.c_[i, k, i + n])

    def box(self, x, y, z0, z1, hx, hy, yaw, col):
        c, s = math.cos(yaw), math.sin(yaw); R = np.array([[c, s], [-s, c]]); q = np.array([[-hx, -hy], [hx, -hy], [hx, hy], [-hx, hy]]) @ R + (x, y)
        for j in range(4): a, b = q[j], q[(j + 1) % 4]; d = (b - a) / (np.hypot(*(b - a)) or 1); self.tri([[*a, z0], [*b, z0], [*b, z1], [*a, z1]], [[d[1], -d[0], 0]] * 4, col, [[0, 1, 2], [0, 2, 3]])
        self.tri([[*v, z1] for v in q], [[0, 0, 1]] * 4, col, [[0, 1, 2], [0, 2, 3]])


class Wire:
    def __init__(self): self.s, self.c = [], []

    def add(self, a, b, w, col=(140, 142, 142)): self.s.append([*a, *b, w]); self.c.append([*col, 255])

    def lattice(self, x, y, z0, h, wb, wt, panels, col, w=.14, waist=1., yaw=0., faces=4):
        """square lattice tower: legs, rings, diagonals"""
        def at(t, k): r = (wb + (wt - wb) * min(1, t / waist)) * .7071; a = yaw + (k + .5) * math.pi / 2; return np.array([x + r * math.cos(a), y + r * math.sin(a), z0 + t * h])
        T = [1 - (1 - i / panels) ** .85 if False else i / panels for i in range(panels + 1)]
        for i in range(panels):
            for k in range(4): self.add(at(T[i], k), at(T[i + 1], k), w * 1.4, col)
            for k in range(faces): self.add(at(T[i], k), at(T[i + 1], k + 1), w * .7, col); self.add(at(T[i], k + 1), at(T[i + 1], k), w * .7, col); self.add(at(T[i + 1], k), at(T[i + 1], k + 1), w * .7, col)


def pylon(W, x, y, z, h, yaw, kv, col, fine):
    """double-circuit lattice tower, arms across the line; returns the six conductor points and the earth wire"""
    c, s = math.cos(yaw), math.sin(yaw); wb, arm = h * .17, h * (.115 if kv < 300 else .20); W.lattice(x, y, z, h * .97, wb, h * .035, 7 if fine > 1 else 4, col, .16 if fine > 1 else .24, .62, yaw, 4 if fine > 1 else 2) if fine else [W.add([x + dx * wb * .5, y + dy * wb * .5, z], [x + dx * h * .02, y + dy * h * .02, z + h * .95], .5, col) for dx, dy in ((1, 1), (-1, -1))]; tip = []
    for k, t in enumerate((.66, .79, .92)):
        a = arm * (1.15 if k == 1 else 1)
        for sg in (-1, 1):
            e = np.array([x - s * a * sg, y + c * a * sg, z + h * t]); r = np.array([x - s * h * .02 * sg, y + c * h * .02 * sg, 0]); W.add([r[0], r[1], z + h * t], e, .14 if fine else .3, col); fine and W.add([r[0], r[1], z + h * (t + .05)], e, .10, col); tip.append(e - (0, 0, h * .045)); fine and W.add(e, tip[-1], .16, (110, 120, 118))
    return tip + [np.array([x, y, z + h])]


def lines(T, F, W):
    """power lines: towers at the vertices of the ways, cables with a sag"""
    P = {}; n = 0; out = []; seen = set()
    for f in F:
        t = f["tags"]
        if f["kind"] == "line" and t.get("power") in ("line", "minor_line") and t.get("location") != "underground":
            q = np.array(f["line"]); x, y = en2b_np(q[:, 0], q[:, 1]); out.append((t, np.c_[x, y]))
    for t, q in out:
        kv = max([float(v) / 1000 for v in str(t.get("voltage", "161000" if t["power"] == "line" else "22000")).split(";") if v.isdigit()] or [161]); big = t["power"] == "line" and kv > 60; pts = []
        for i, (x, y) in enumerate(q):
            d = dist(x, y)
            if d > (5200 if big else 1500) or d < 215: pts.append(None); continue
            k = (round(x), round(y)); a, b = q[max(0, i - 1)], q[min(len(q) - 1, i + 1)]; v = b - a; yaw = math.atan2(v[1], v[0]); z = float(T.z(x, y)) - float(drop(d)); h = (50 if kv > 300 else 36 if kv > 100 else 26) * (.92 + .16 * ((abs(x) * .37 + abs(y) * .21) % 1)) if big else 11.5
            if big:
                if k in P: pts.append(P[k]); continue
                P[k] = pylon(W, x, y, z, h, yaw, kv, (142, 145, 145), 2 if d < 1500 else 1 if d < 2600 else 0); pts.append(P[k]); n += 1
            else:
                if k in P: pts.append(P[k]); continue
                W.add([x, y, z], [x, y, z + h], .28, (122, 112, 98)); c, s = math.cos(yaw), math.sin(yaw); W.add([x + s * 1.1, y - c * 1.1, z + h - .5], [x - s * 1.1, y + c * 1.1, z + h - .5], .12, (110, 104, 96)); P[k] = [np.array([x + s * u, y - c * u, z + h - .3]) for u in (-1, 0, 1)]; pts.append(P[k])
        for a, b in zip(pts, pts[1:]):
            if a is None or b is None or len(a) != len(b) or min(dist(*a[0][:2]), dist(*b[0][:2])) > (1700 if big else 900): continue
            m = 8 if big else 4
            for u, v in zip(a, b):
                L = np.hypot(*(v - u)[:2]); g = [u + (v - u) * j / m - (0, 0, 4 * (L * L / 9000 if big else L * L / 2600) * (j / m) * (1 - j / m)) for j in range(m + 1)]
                for r, s in zip(g, g[1:]): W.add(r, s, .045 if big else .02, (96, 98, 100))
    print("pylons", n, "wires", len(W.s))


def sails(S, T):
    """shade sails over playgrounds and school yards: flat eight-sided tents with panels in two colours"""
    f = SITE / "far_extra.json"
    for q in json.loads(f.read_text())["sails"] if f.exists() else []:
        x, y = [float(v) for v in en2b_np(*q["p"])]; z = float(T.z(x, y)) - float(drop(dist(x, y))); r = q["r"]; a = np.arange(8) / 8 * 2 * np.pi; P = np.c_[x + r * np.cos(a), y + r * np.sin(a), np.full(8, z + 3.1)]; top = np.array([x, y, z + 3.1 + r * .3])
        for j in range(8):
            u, v = P[j], P[(j + 1) % 8]; n = np.cross(v - u, top - u); n /= np.linalg.norm(n); S.tri([u, v, top], [n] * 3, rgb(q["colour"][j % 2]), [[0, 1, 2]]); S.tri([u, v, top], [-n] * 3, [c * .5 for c in rgb(q["colour"][j % 2])], [[0, 2, 1]])


def refinery(S, W, L, T, O):
    rng = np.random.default_rng(31); G = [(158, 160, 160), (178, 179, 176), (142, 139, 134), (198, 197, 192), (120, 126, 131)]; z_ = lambda x, y: float(T.z(x, y)) - float(drop(dist(x, y)))
    for l in O:
        x, y = l["p"]; z0 = z_(x, y); top = l["z_top"]; c = rgb(l["colour"]); r = l["w"] / 2; k = l["kind"]
        if k == "chimney":
            r0, r1 = max(1.6, r * .62), max(1.1, r * .4); red = "red" in l.get("note", "") or c[0] > c[2] * 1.5
            if "lattice" in l.get("note", ""): W.lattice(x, y, z0, top - z0, 7, 2.6, 11, (150, 146, 140), .35, 1., .4, 2); S.lathe(x, y, [(.6, z0), (.6, top + 2)], (150, 146, 140), 6)
            else:
                m = 10; pr = [(r0 + (r1 - r0) * i / m, z0 + (top - z0) * i / m) for i in range(m + 1)]; S.lathe(x, y, pr, [((176, 82, 66) if i % 2 else (222, 218, 210)) if red and i > 3 else c for i in range(m)], 12)
            L.append([x, y, top, .5, 255, 40, 22, 2]); L.append([x, y, (z0 + top) / 2, .25, 255, 40, 22, 2])
            for _ in range(13):                              # the process unit around the stack
                u, v = x + rng.normal(0, 38), y + rng.normal(0, 38); h = float(rng.gamma(5, 4.2)); q = G[rng.integers(5)]
                if rng.random() < .62: w = 1 + rng.random() * 1.6 + h * .02; S.lathe(u, v, [(w, z0), (w, z0 + h), (w * .3, z0 + h + w * .6)], q, 9); W.lattice(u, v, z0, h * .95, w * 2.6, w * 2.6, max(2, int(h / 6)), (128, 127, 124), .22, 1., rng.random(), 2) if rng.random() < .4 else 0
                else: a, b = 4 + rng.random() * 9, 4 + rng.random() * 6; S.box(u, v, z0, z0 + h * .4, a * .8, b * .8, .3, q); W.lattice(u, v, z0, h * .8, a * 2, a * 2, max(2, int(h / 5)), (118, 116, 112), .3, 1., .3 + math.pi / 4 * 0, 4)
                if rng.random() < .8: L.append([u, v, z0 + h * rng.uniform(.3, 1), .35 + rng.random() * .9, *((255, 226, 178) if rng.random() < .6 else (255, 178, 96)), 1])
        elif k == "cooling_tower":
            h = top - z0; R = l["w"] / 2; t = np.linspace(0, 1, 13); S.lathe(x, y, [(R * (.60 + .40 * abs((v - .78) / .78) ** 1.7 if v < .78 else .60 + .05 * ((v - .78) / .22) ** 2), z0 + 5 + (h - 5) * v) for v in t], c, 40)
            for j in range(28): a = j / 28 * 2 * np.pi; W.add([x + R * 1.03 * math.cos(a), y + R * 1.03 * math.sin(a), z0], [x + R * math.cos(a + .11), y + R * math.sin(a + .11), z0 + 5.2], .8, c)
            L.append([x, y, top, .6, 255, 40, 22, 2])
        elif k == "tank" and "silo" not in l["id"]: S.lathe(x, y, [(r, z0), (r, top), (.01, top + r * .12)], c, 28)
        elif l["id"] == "silos_white":
            for j in range(6): S.lathe(x + (j - 2.5) * 8.4 * .8, y + (j - 2.5) * 8.4 * .6, [(4.1, z0), (4.1, top - 3), (.01, top)], c, 14)
        elif k == "silo":
            r = min(r, 9.5); n = 2 if "white" in l["id"] or "low_blue" in l["id"] else 1
            if "square" in l["id"]: S.box(x, y, z0, top, r, r * .8, .4, c); S.box(x, y, top, top + 3, r * .5, r * .4, .4, (200, 205, 208))
            else:
                r = r / n
                for j in range(n): u, v = x + (j - (n - 1) / 2) * r * 2.1 * .8, y - (j - (n - 1) / 2) * r * 2.1 * .6; S.lathe(u, v, [(r, z0), (r, top - r * .7), (r * .75, top - r * .22), (.01, top)], [c, c, c] if j == 0 or n == 1 else [(222, 224, 222)] * 3, 18); W.lattice(u + r * .9, v + r * .9, z0, top - z0 + 2, 1.4, 1.4, 9, (120, 122, 122), .12, 1., .4, 2)
            W.add([x, y, top], [x + 26, y - 14, top - 7], .9, (150, 152, 150)); L.append([x, y, top + 1, .5, 255, 214, 150, 1])
        elif k == "plant" and l["id"].startswith("refinery_column"): S.lathe(x, y, [(r * .55, z0), (r * .55, top - 2), (r * .2, top)], c, 16); W.lattice(x, y, z0, top - z0, r * 1.5, r * 1.3, 8, (120, 124, 128), .4, 1., .2, 4)
        elif l["id"] == "factory_white": S.box(x, y, z0, top, r * .8, r * .7, .5, c); S.box(x + 28, y + 14, z0, z0 + 13, 34, 20, .5, c)
        elif l["id"] == "factory_red":                       # white hall with two red panels on the side that faces us
            u = np.array([x - CENTRE[0], y - CENTRE[1]]); u /= np.hypot(*u); v = np.array([-u[1], u[0]]); a = math.atan2(v[1], v[0]); S.box(x, y, z0, top, r, 16, a, (226, 226, 222))
            for o, w, h0, h1 in ((r * .62, r * .27, .42, 0), (-r * .28, r * .24, .16, .06), (-r * .62, r * .13, .26, .12)): S.box(*(np.array([x, y]) - u * 16.2 + v * o), top - (top - z0) * h0, top - (top - z0) * h1 - .8, w, .4, a, (168, 40, 48))
        elif l["id"] == "substation":
            for _ in range(60): u, v = x + rng.uniform(-60, 60), y + rng.uniform(-45, 45); h = rng.uniform(6, 12); W.add([u, v, z0], [u, v, z0 + h], .3, (150, 152, 150)); W.add([u, v, z0 + h], [u + 9, v + 5, z0 + h], .25, (150, 152, 150))
        elif k == "crane":                                    # ship-to-shore cranes of the port
            for j in range(7):
                u, v = x + (j - 3) * 52 * .52, y + (j - 3) * 52 * .85; H = top - z0; b = H * .52
                for a in ((-11, -8), (11, -8), (11, 8), (-11, 8)): W.add([u + a[0], v + a[1], z0], [u + a[0] * .9, v + a[1] * .9, z0 + b], 2.2, c)
                W.add([u - 30, v + 18, z0 + b], [u + 50, v - 30, z0 + b], 3., c) if j % 3 else W.add([u + 6, v - 4, z0 + b], [u + 34, v - 21, z0 + H], 3., c); W.add([u, v, z0 + b], [u, v, z0 + H * .86], 2., c); W.add([u, v, z0 + H * .86], [u + 40, v - 24, z0 + b], 1., c); L.append([u, v, z0 + b, 1.4, 255, 226, 178, 1])
        elif l["id"] == "comm_tower":                         # 500 m away, in the middle of the NE view
            h = top - z0; W.lattice(x, y, z0, h, 4.4, 1.5, 11, (176, 178, 178), .11, .85, .3, 4); S.box(x + 3.6, y + 1, z0, z0 + 2.4, 2.4, 1.3, .3, (205, 205, 200))
            for j in range(9): a = j * 2.1; e = 1.7; S.box(x + e * math.cos(a), y + e * math.sin(a), z0 + h * (.80 + .066 * (j // 3)), z0 + h * (.80 + .066 * (j // 3)) + 2., .17, .1, a + math.pi / 2, (226, 226, 222))
            for j in range(4): a = 1 + j * 1.7; S.lathe(x + 1.5 * math.cos(a), y + 1.5 * math.sin(a), [(.01, z0 + h * (.55 + .05 * j)), (.6, z0 + h * (.55 + .05 * j) + .1), (.6, z0 + h * (.55 + .05 * j) + .9), (.01, z0 + h * (.55 + .05 * j) + 1)], (222, 222, 218), 10)
            W.add([x, y, top], [x, y, top + 3.2], .07, (170, 170, 170)); L.append([x, y, top + 1, .1, 255, 40, 22, 2])
        elif k == "irrigation":                               # lateral move pipe on A-frames
            a = .55
            for j in range(9): u, v = x + (j - 4) * 9.5 * math.cos(a), y + (j - 4) * 9.5 * math.sin(a); g = z_(u, v); u2, v2 = u + 9.5 * math.cos(a), v + 9.5 * math.sin(a); W.add([u, v, g + 3.4], [u2, v2, g + 3.4], .2, c); W.add([u, v, g + 3.4], [(u + u2) / 2, (v + v2) / 2, g + 2.4], .06, c); W.add([(u + u2) / 2, (v + v2) / 2, g + 2.4], [u2, v2, g + 3.4], .06, c); [W.add([u, v, g + 3.4], [u - s * 1.8 * math.sin(a), v + s * 1.8 * math.cos(a), g + .5], .11, c) for s in (-1, 1)]; [S.lathe(u - s * 1.8 * math.sin(a), v + s * 1.8 * math.cos(a), [(.5, g), (.5, g + .5), (.01, g + 1)], (60, 60, 58), 6) for s in (-1, 1)]


def tanks(S, L, T, F):
    n = 0
    for f in F:
        if f["kind"] != "area" or f["tags"].get("man_made") not in ("storage_tank", "silo") : continue
        q = np.array(f["rings"][0]); x, y = en2b_np(q[:, 0], q[:, 1]); P = Polygon(np.c_[x, y]).buffer(0); c = P.centroid; d = dist(c.x, c.y); r = math.sqrt(P.area / math.pi)
        if d > 11000 or d < 330 or r < 2: continue
        h = float(f["tags"].get("height", 0) or 0) if str(f["tags"].get("height", "")).replace(".", "").isdigit() else 0; h = h or min(19, max(6, 5 + r * .55)); z = float(T.z(c.x, c.y)) - float(drop(d)); col = [(222, 220, 212), (206, 206, 200), (232, 231, 226), (190, 188, 180)][n % 4]; S.lathe(c.x, c.y, [(r, z - 1), (r, z + h), (.01, z + h + r * .1)], col, 26 if d < 4000 else 16); n += 1
        if r > 9: a = n * 1.7; L.append([c.x + r * math.cos(a), c.y + r * math.sin(a), z + h + 1, .8, 255, 206, 140, 1])
    print("tanks", n)


def cars(T):
    """parked cars beyond the 320 m that data/instances/site_parked.json covers: along the kerbs of living streets and in the bays of parking areas; x, y, z, heading and (kind, paint, random)"""
    from far_ground import geo, width
    G = geo(); rng = np.random.default_rng(77); C, A = [], []; O = json.loads((SITE / "objects.json").read_text()); B = STRtree([P.buffer(1.2) for t, P in G["building"]]); BP = [P.buffer(1.2) for t, P in G["building"]]
    def put(x, y, yaw):
        d = dist(x, y)
        if d < 322 or d > 1500 or (d > 800 and rng.random() < .35): return
        p = Point(x, y)
        if any(BP[k].contains(p) for k in B.query(p)): return
        C.append([x, y, float(T.z(x, y)) - float(drop(d)), yaw + (math.pi if rng.random() < .5 else 0) + rng.normal(0, .03)]); A.append([0 if rng.random() < .72 else 1 if rng.random() < .8 else 2, rng.choice(10, p=[.34, .17, .15, .12, .07, .05, .04, .03, .02, .01]), rng.integers(256), 0])
    for t, p in G["road"]:
        h = t["highway"]; d = np.hypot(*(p - CENTRE).T).min()
        if d > 1700 or h not in ("residential", "living_street", "unclassified", "service", "tertiary") or t.get("service") in ("driveway", "drive-through"): continue
        L = LineString(p); w = width(t)[0] / 2 - 1.15; s = rng.random() * 6; fill = .62 if h in ("residential", "living_street") else .3
        while s < L.length - 5:
            if rng.random() < fill:
                a, b = np.array(L.interpolate(s).coords[0]), np.array(L.interpolate(s + 1).coords[0]); v = (b - a) / (np.hypot(*(b - a)) or 1)
                for sg in ((-1, 1) if w > 2.6 else (1,)):
                    if rng.random() < .7: q = a + np.array([-v[1], v[0]]) * max(w, 1.6) * sg; put(*q, math.atan2(v[1], v[0]))
            s += 5.6 + rng.exponential(1.2)
    for k, t, P in G["area"]:
        if k != "parking" or P.area < 90 or dist(P.centroid.x, P.centroid.y) > 1700: continue
        r = np.asarray(P.minimum_rotated_rectangle.exterior.coords); e = r[1:3] - r[:2]; l = np.hypot(*e.T); u = e[int(np.argmax(l))] / max(l); v = np.array([-u[1], u[0]]); c = np.array(P.centroid.coords[0]); L_, W_ = max(l) / 2, min(l) / 2; I = P.buffer(-1.5); rows = np.arange(-W_ + 3, W_ - 1, 8.2) if W_ > 7 else [0.]
        for o in rows:
            for s in np.arange(-L_ + 2, L_ - 1, 2.6):
                if rng.random() > .66: continue
                q = c + u * s + v * (o + (2.45 if int(round((o + W_) / 8.2)) % 2 else -2.45) * (W_ > 7) * 0)
                if I.contains(Point(q)): put(*q, math.atan2(v[1], v[0]))
    print("parked cars", len(C)); return np.array(C, "f4").reshape(-1, 4), np.array(A, "u1").reshape(-1, 4)


def posts(W, T):
    """lamp posts along the roads as far as one can tell them apart; same places as the lights"""
    from far_build import lights, doubled
    P, H = lights(T, True); d = np.hypot(P[:, 0] - CENTRE[0], P[:, 1] - CENTRE[1]); n = 0; k = (d < 1300) & ~doubled(P)
    for (x, y, z, s), h in zip(P[k], H[k]): c = (66, 67, 68) if 1.5 < s < 2 else (140, 142, 141); W.add([x, y, z - h], [x, y, z], .2, c); W.add([x, y, z], [x + .9, y + .9, z + .15], .15, c); n += 1     # dark poles on the main roads as beside the building, galvanised ones on the highway and in the side streets
    print("lamp posts", n)


def guards(W, T):
    """guard rails of the highway: a pale line on both sides of each carriageway"""
    from far_ground import geo, width
    n = 0
    for t, p in geo()["road"]:
        if t.get("ref") != "75" or t["highway"] not in ("trunk", "motorway", "primary") or np.hypot(*(p - CENTRE).T).min() > 1500: continue
        L = LineString(p); w = width(t)[0] / 2
        for o in (-w - .35, w + .35):
            q = L.offset_curve(o); q = max(getattr(q, "geoms", [q]), key=lambda g: g.length)
            if q.is_empty: continue
            m = max(1, int(q.length / 22)); g = np.array([q.interpolate(j / m, normalized=True).coords[0] for j in range(m + 1)]); d = np.hypot(*(g - CENTRE).T); z = T.z(g[:, 0], g[:, 1]) - drop(d) + .62
            for j in range(m):
                if 210 < d[j] < 1500: W.add([*g[j], z[j]], [*g[j + 1], z[j + 1]], .32, (176, 178, 178)); n += 1
    print("guard rails", n)


def traffic(T):
    """lanes on which vehicles move: points (x, y, z, distance), start index per lane, (length, speed m/s, vehicles per km, kind 0 street | 1 highway | 2 train)"""
    from far_ground import geo
    W = {}
    for t, p in geo()["road"]:
        r = t.get("ref"); r = r if r in ("75", "705", "752", "772") else "s" if t["highway"] in ("tertiary", "secondary") and t.get("oneway") != "yes" else None
        if r and np.hypot(*(p - CENTRE).T).min() < (3600 if r == "75" else 2400 if r != "s" else 1300): W.setdefault((r, t.get("oneway") == "yes"), []).append((t, p))
    chains = []
    for (r, one), L in W.items():
        L = [(t, p) for t, p in L]
        while L:
            t, c = L.pop(0); lanes = [int(float(t.get("lanes", 2)))] ; go = True
            while go:
                go = False; best = None
                for k, (u, q) in enumerate(L):
                    for q_ in ((q,) if one else (q, q[::-1])):
                        for front in (0, 1):
                            a, b, e = (c[-1], q_[0], c[-1] - c[max(-len(c), -2)]) if not front else (q_[-1], c[0], q_[-1] - q_[max(-len(q_), -2)]); g = q_[1] - q_[0] if not front else c[1] - c[0]; gap = np.hypot(*(a - b)); cs = float(e @ g) / ((np.hypot(*e) or 1) * (np.hypot(*g) or 1))
                            if gap < 3 and cs > .6 and (best is None or cs > best[0]): best = (cs, k, q_, front, u)
                if best: _, k, q_, front, u = best; L.pop(k); c = np.r_[q_[:-1], c] if front else np.r_[c, q_[1:]]; lanes.append(int(float(u.get("lanes", 2)))); go = True
            chains.append((r, one, int(np.median(lanes)), c))
    P, S, I = [], [0], []
    def lane(c, speed, dens, kind, far):
        d = np.hypot(*(c - CENTRE).T); near = (np.abs(c[:, 0]) < 412) & (np.abs(c[:, 1]) < 418) & (kind == 0); ok = (d < far) & ~near; runs = np.split(np.arange(len(c)), np.where(np.diff(ok.astype(int)) != 0)[0] + 1)
        for k in runs:
            if len(k) < 8 or not ok[k[0]]: continue
            q = c[k]; z = T.z(q[:, 0], q[:, 1]) - drop(np.hypot(*(q - CENTRE).T)); z = np.convolve(np.pad(z, 3, mode="edge"), np.ones(7) / 7, "valid"); s = np.r_[0, np.cumsum(np.hypot(*np.diff(q, axis=0).T))]; P.append(np.c_[q, z + .05, s]); S.append(S[-1] + len(q)); I.append([s[-1], speed, dens, kind])
    for r, one, n, c in chains:
        L = LineString(c)
        if L.length < 250: continue
        kind = 1 if r == "75" else 0; v = {"75": 26.5, "705": 16.5, "752": 14., "772": 15.}.get(r, 9.); dens = {"75": 9., "705": 7., "752": 8., "772": 7.}.get(r, 2.2); n = max(2, n) if one else 2
        for i in range(n):
            for rev in ((0,) if one else ((0, 1)[i],)):
                o = -(i - (n - 1) / 2) * 3.55 if one else (-1.7 if not i else 1.7); q = L.offset_curve(o) if abs(o) > .05 else L; q = max(getattr(q, "geoms", [q]), key=lambda g: g.length); m = max(8, int(q.length / 11)); g = np.array([q.interpolate(j / m, normalized=True).coords[0] for j in range(m + 1)]); g = g[::-1] if rev else g; lane(g, v * (1.0 + .10 * i if one else 1), dens * (.75 if i == 0 or not one else 1.), kind, 3600 if kind else 2300)
    R = [p for t, p in geo()["rail"] if t.get("name:en") == "Jezreel Valley Railway" and not t.get("service")]; R.sort(key=lambda p: -p[:, 0].max()); c = R[0] if R[0][0, 0] > R[0][-1, 0] else R[0][::-1]
    for q in R[1:]: q = q if q[0, 0] > q[-1, 0] else q[::-1]; c = np.r_[c, q[1:]] if np.hypot(*(q[0] - c[-1])) < 5 else c
    L = LineString(c); m = int(L.length / 14); lane(np.array([L.interpolate(j / m, normalized=True).coords[0] for j in range(m + 1)]), 27., 0, 2, 3600)
    print("lanes", len(I), "km %.1f" % (sum(i[0] for i in I) / 1000), "vehicles", round(sum(i[0] / 1000 * i[2] for i in I)), [(r, one, n, round(LineString(c).length)) for r, one, n, c in chains if len(c) > 5][:14]); return np.concatenate(P).astype("f4"), np.array(S, "u4"), np.array(I, "f4")


def build():
    T = terrain(); F = features(); O = json.loads((SITE / "objects.json").read_text()); S, W, L = Solid(), Wire(), []; marks = [l for l in O["landmarks"] if l["kind"] not in ("ridge_tower", "apartment_tower", "apartment_slab", "office_tower", "public", "hall", "horizon", "ridge", "skyline", "pylon")]
    sails(S, T); refinery(S, W, L, T, marks); tanks(S, L, T, F); lines(T, F, W); posts(W, T); guards(W, T); c, a = cars(T); la, ls, li = traffic(T)
    R = [i["p"] for i in marks if i["kind"] == "chimney"]; rng = np.random.default_rng(4)                                                                               # lights of the plant between the stacks
    for _ in range(420): p, q = R[rng.integers(len(R))], R[rng.integers(len(R))]; t = rng.random() * .3; x, y = np.array(p) * (1 - t) + np.array(q) * t + rng.normal(0, 45, 2); L.append([x, y, float(T.z(x, y)) - float(drop(dist(x, y))) + rng.uniform(5, 26), .25 + rng.random() ** 2 * 1.6, *((255, 224, 176) if rng.random() < .55 else (255, 176, 92)), 1])
    L = np.array(L, float); np.savez_compressed(CACHE / "work/marks.npz", p=np.concatenate(S.p).astype("f4"), n=np.int8(np.round(np.c_[np.concatenate(S.n), np.zeros(sum(map(len, S.n)))] * 127)), c=np.uint8(np.c_[np.concatenate(S.c), np.full(sum(map(len, S.c)), 255)]), i=np.concatenate(S.i).astype("u4"), w=np.array(W.s, "f4"), wc=np.array(W.c, "u1"), l=L[:, :4].astype("f4"), lc=np.uint8(L[:, 4:]), car=c, car_a=a, lane=la, lane_s=ls, lane_i=li)
    print("triangles", sum(map(len, S.i)), "wires", len(W.s), "lights", len(L))


if __name__ == "__main__": build()
