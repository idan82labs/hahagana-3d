"""Geometry kit: tight bendable cards, leaf strips, tubes, flower domes, AO, wind and a small GLB writer.
Plants are built in the B-like local frame (z up, metres, origin on the floor) and written as glTF Y-up (X=x, Y=z, Z=-y).
Vertex data: position f32, normal i8n, uv u16n, COLOR_0 u8n (rgb tint <= 1, a = AO), _WIND u8n (bend, phase)."""
import atexit, json, math, os, signal, struct, sys, zlib
import numpy as np
from scipy.optimize import linprog
from common import *
from bake import unit, frame, rot, curve, along

S = 4096
LAY = json.loads((CACHE / "layout.json").read_text()) if (CACHE / "layout.json").exists() else {}
_alpha, _strip = {}, {}
UP = np.array([0, 0, 1.0])


def alpha(name):
    if name not in _alpha:
        f = CELL / f"{name}.npz"; x, y, w, h = LAY[name]["rect"]
        if f.exists(): _alpha[name] = np.load(f)["a"].astype(np.float32) / 255
        elif (LEAF / f"{name}.npz").exists(): import cv2; _alpha[name] = cv2.resize(np.load(LEAF / f"{name}.npz")["a"].astype(np.float32) / 255, (w, h), interpolation=cv2.INTER_AREA)
        elif (CACHE / "imp" / f"{name}.npz").exists(): _alpha[name] = np.load(CACHE / "imp" / f"{name}.npz")["a"].astype(np.float32) / 255
        else: _alpha[name] = np.ones((h, w), np.float32)
    return _alpha[name]


def uvmap(name, x, y):
    """window metres -> atlas uv (v up)"""
    l = LAY[name]; x0, y0, x1, y1 = l["win"]; rx, ry, rw, rh = l["rect"]; return np.stack([(rx + (x - x0) / (x1 - x0) * rw) / S, 1 - (ry + (y1 - y) / (y1 - y0) * rh) / S], -1)


_DISK = CACHE / "outlines.json"
_disk = json.loads(_DISK.read_text()) if _DISK.exists() else {}
if signal.getsignal(signal.SIGTERM) == signal.SIG_DFL: signal.signal(signal.SIGTERM, lambda *_: sys.exit(1))
@atexit.register
def _keep():
    """outlines are slow to fit: keep them between runs"""
    if _disk.get("_new"):
        _disk.pop("_new"); old = json.loads(_DISK.read_text()) if _DISK.exists() else {}; old.update(_disk); t = _DISK.with_suffix(f".{os.getpid()}"); t.write_text(json.dumps(old)); t.replace(_DISK)


def outline(name, k, ybase=None, thr=.30):
    """tight strip around the opaque pixels: k segments along y -> (y[k+1], xl, xr) in metres"""
    key = (name, k, ybase)
    if key in _strip: return _strip[key]
    if LAY[name]["win"] is None: raise KeyError(f"distance view {name} (run lod2.py, then atlas.py compose)")
    tag = f"3|{name}|{k}|{ybase}|{thr}|{zlib.crc32((alpha(name) * 255).astype(np.uint8).tobytes())}|{zlib.crc32(json.dumps(LAY[name]['win']).encode())}"
    if tag not in _disk: _disk[tag] = [q.tolist() for q in _fit(name, k, ybase, thr)]; _disk["_new"] = 1
    _strip[key] = tuple(np.array(q) for q in _disk[tag]); return _strip[key]


def _fit(name, k, ybase, thr):
    a = alpha(name) > thr; h, w = a.shape; l = LAY[name]; x0, y0, x1, y1 = l["win"]; rows = np.where(a.any(1))[0]; L = np.array([np.argmax(r) for r in a[rows]], float) - .7; R = np.array([w - np.argmax(r[::-1]) for r in a[rows]], float) + .7; yy = rows + .5; top, bot = rows[0] - .7, rows[-1] + 1.7
    if ybase is not None: bot = (y1 - ybase) / (y1 - y0) * h
    g = max(1, len(yy) // 90)
    if g > 1: q = [np.s_[i:i + g] for i in range(0, len(yy), g)]; yy, L, R = np.array([[yy[i][0], yy[i][-1]] for i in q]).ravel(), np.repeat([L[i].min() for i in q], 2), np.repeat([R[i].max() for i in q], 2)
    def solve(lv):
        n = len(lv); j = np.clip(np.searchsorted(lv, yy, side="right") - 1, 0, n - 2); t = (yy - lv[j]) / np.maximum(lv[j + 1] - lv[j], 1e-6); A = np.zeros((len(yy), n)); A[np.arange(len(yy)), j] = 1 - t; A[np.arange(len(yy)), j + 1] += t; wt = np.zeros(n); d = np.diff(lv); wt[:-1] += d / 2; wt[1:] += d / 2
        a_ = linprog(-wt - 1e-6, A_ub=A, b_ub=L, bounds=(-3, w + 3), method="highs"); b_ = linprog(wt + 1e-6, A_ub=-A, b_ub=-R, bounds=(-3, w + 3), method="highs"); return (np.inf, None) if a_.status or b_.status else (wt @ b_.x - wt @ a_.x, (a_.x, b_.x))
    base = np.linspace(top, bot, k + 1); best = (*solve(base), base); rng = np.random.default_rng(zlib.crc32(name.encode()) + k)
    for i in range(0 if k == 1 else 22 * (k - 1)):
        lv = best[2].copy(); q = rng.integers(1, k); lo, hi = lv[q - 1], lv[q + 1]; m = .12 * (hi - lo); lv[q] = rng.uniform(lo + m, hi - m) if i % 2 else np.clip(lv[q] + rng.normal() * .12 * (hi - lo), lo + m, hi - m); c = solve(lv)
        if c[0] < best[0]: best = (*c, lv)
    xl, xr = best[1]; xl, xr = np.minimum(xl, xr - .5), xr; f = lambda q: x0 + q / w * (x1 - x0); r = (y1 - best[2] / h * (y1 - y0), f(xl), f(xr)); return tuple(q[::-1].copy() for q in r)


def opaque(name, k, ybase=None):
    """opaque share of the tight card"""
    key = ("cov", name, k, ybase)
    if key not in _strip: y, xl, xr = outline(name, k, ybase); x0, y0, x1, y1 = LAY[name]["win"]; _strip[key] = min(1.0, float((alpha(name) > .5).mean()) * (x1 - x0) * (y1 - y0) / max(1e-9, float(np.trapezoid(xr - xl, y))))
    return _strip[key]


class Mesh:
    """one material"""
    def __init__(s): s.P, s.N, s.U, s.C, s.W, s.F, s.K, s.n = [], [], [], [], [], [], [], 0
    def add(s, P, N, U, C, W, F, cov=1.0):
        n = len(P); C = np.broadcast_to(np.asarray(C, float), (n, 4)) if np.ndim(C) < 2 else C; W = np.broadcast_to(np.asarray(W, float), (n, 2)) if np.ndim(W) < 2 else W
        s.P.append(np.asarray(P, float)); s.N.append(unit_rows(N)); s.U.append(np.asarray(U, float)); s.C.append(np.array(C, float)); s.W.append(np.array(W, float)); s.F.append(np.asarray(F, np.int64).reshape(-1, 3) + s.n); s.K.append(np.full(len(s.F[-1]), cov)); s.n += n; return s
    def arrays(s): return tuple(np.concatenate(q) for q in (s.P, s.N, s.U, s.C, s.W, s.F)) if s.n else None
    @property
    def tris(s): return sum(len(f) for f in s.F)


def unit_rows(v): v = np.asarray(v, float); return v / np.maximum(np.linalg.norm(v, axis=-1, keepdims=True), 1e-9)
def grid_faces(nx, ny): return np.array([t for j in range(ny) for i in range(nx) for k in [j * (nx + 1) + i] for t in ((k, k + 1, k + nx + 2), (k, k + nx + 2, k + nx + 1))])


class Plant:
    """collects meshes per material; `centre`, `radii` describe the volume used for bent normals and analytic AO"""
    def __init__(s, mat, centre=(0, 0, 0), radii=(1, 1, 1), bend=.6, ao=(.30, .55, 1.0), wind=(.0, .5), hmax=1.0): s.m, s.mat, s.c, s.r, s.bend, s.ao, s.wind, s.h = {}, mat, np.asarray(centre, float), np.asarray(radii, float), bend, ao, wind, hmax
    def mesh(s, mat=None): return s.m.setdefault(mat or s.mat, Mesh())
    def outward(s, P): return unit_rows((P - s.c) / s.r ** 2)
    def depth(s, P): return np.linalg.norm((P - s.c) / s.r, axis=-1)          # 0 centre .. 1 surface
    def shade(s, P, k=1.0):
        """analytic occlusion: dark inside and near the ground"""
        a, d0, b = s.ao; q = smoothstep(d0 - .25, 1.0, s.depth(P)); g = smoothstep(-.02, .30 * s.h, P[:, 2]); return np.clip((a + (b - a) * q) * (.55 + .45 * g) * k, .05, 1)
    def sway(s, P): return s.wind[0] + (s.wind[1] - s.wind[0]) * np.clip(P[:, 2] / s.h, 0, 1.2) ** 1.4

    def _finish(s, m, P, G, U, F, tint, ph, ao, bend, wind, out=None, cov=1.0):
        B = s.outward(P) if out is None else np.broadcast_to(out, P.shape); b = s.bend if bend is None else bend; sg = np.sign((G * B).sum(1).mean() or 1.0)
        if sg < 0: G = -G; F = np.asarray(F)[:, ::-1]                                  # front side looks outwards
        N = unit_rows(G) * (1 - b) + B * b; A = s.shade(P) if ao is None else np.broadcast_to(ao, len(P)); W = s.sway(P) if wind is None else np.broadcast_to(wind, len(P)); m.add(P, N, U, np.c_[np.broadcast_to(np.asarray(tint, float), (len(P), 3)), A], np.c_[np.clip(W, 0, 1), np.full(len(P), ph % 1)], F, cov)

    def card(s, name, at, dir, up, scale=1.0, k=2, curl=0.0, fold=0.0, twist=0.0, tint=(1, 1, 1), ph=0.0, ao=None, bend=None, wind=None, mat=None, cols=1, ybase=None, wide=1.0, side=0.0, out=None):
        """bendable tight card: stem base at `at`, growing along `dir`, face towards `up`; curl = bend away from `up` (rad); fold = V along the middle"""
        y, xl, xr = outline(name, k, ybase); cols = 2 if fold else cols; q = np.linspace(0, 1, cols + 1); X = xl[:, None] * (1 - q) + xr[:, None] * q; Yu = np.repeat(y[:, None], cols + 1, 1); U = uvmap(name, X.ravel(), Yu.ravel()); L = max(1e-6, y[-1]); t = Yu / L; Y = Yu * scale; X = X * scale * wide; Z = np.abs(X) * math.sin(fold); X = X * math.cos(fold) + side * t ** 2 * L * scale
        a = curl * np.maximum(t, 0)
        if abs(curl) > 1e-3: R = L * scale / curl; Y1, Z1 = np.where(t > 0, R * np.sin(a), Y), np.where(t > 0, -R * (1 - np.cos(a)), 0)
        else: Y1, Z1 = Y, np.zeros_like(Y)
        Y2, Z2 = Y1 + Z * np.sin(a), Z1 + Z * np.cos(a); nx = -np.sign(X - side * t ** 2 * L * scale) * math.sin(fold) if fold else np.zeros_like(X); ny, nz = np.sin(a), np.cos(a)
        if twist: c, w = np.cos(twist * t), np.sin(twist * t); X, Z2 = X * c - Z2 * w, X * w + Z2 * c; nx, nz = nx * c - nz * w, nx * w + nz * c
        M = frame(dir, up); P = np.stack([X, Y2, Z2], -1).reshape(-1, 3) @ M.T + np.asarray(at, float); G = np.stack([np.broadcast_to(nx, X.shape), np.broadcast_to(ny, X.shape), np.broadcast_to(nz, X.shape)], -1).reshape(-1, 3) @ M.T
        s._finish(s.mesh(mat), P, G, U, grid_faces(cols, k), tint, ph, ao, bend, wind, out, opaque(name, k, ybase))

    def ribbon(s, name, pts, width, up=UP, tint=(1, 1, 1), ph=0.0, ao=None, bend=None, wind=None, mat=None, fold=0.0, roll=0.0, t0=0.0, t1=1.0, wscale=None, out=None, straight=False):
        """long leaf along a polyline; the outline of the leaf cell gives the width profile, `width` = full width of the leaf (None = real), straight = the picture shows a curved leaf: follow its midline"""
        pts = np.asarray(pts, float); k = len(pts) - 1; l = LAY[name]; key = ("rib", name, k, t0, t1)
        if key not in _strip: y, xl, xr = outline_uniform(name, k, t0, t1); _strip[key] = (y, xl, xr)
        y, xl, xr = _strip[key]; full = (xr - xl).max(); f = 1.0 if width is None else width / full; T = np.gradient(pts, axis=0); cols = 2; V, G, U = [], [], []
        for i in range(k + 1):
            M = frame(T[i], up); sd, nr = M[:, 0], M[:, 2]; r = roll * i / k
            if r: sd, nr = sd * math.cos(r) + nr * math.sin(r), nr * math.cos(r) - sd * math.sin(r)
            w = f * (wscale(i / k) if wscale else 1); mid = (xl[i] + xr[i]) / 2 if straight else 0.0
            for x, sg in ((xl[i], -1), (mid if fold else (xl[i] + xr[i]) / 2, 0), (xr[i], 1)):
                V.append(pts[i] + sd * (x - mid) * w * math.cos(fold) + nr * abs(x - mid) * w * math.sin(fold)); G.append(nr * math.cos(fold) - sd * sg * math.sin(fold)); U.append(uvmap(name, np.array([x]), np.array([y[i]]))[0])
        if not fold: V = [v for j, v in enumerate(V) if j % 3 != 1]; G = [v for j, v in enumerate(G) if j % 3 != 1]; U = [v for j, v in enumerate(U) if j % 3 != 1]; cols = 1
        s._finish(s.mesh(mat), np.array(V), np.array(G), np.array(U), grid_faces(cols, k), tint, ph, ao, bend, wind, out)

    def tube(s, name, pts, r, seg=6, tint=(1, 1, 1), ph=0.0, ao=None, wind=None, mat=None, rep=None, cap=False, bend=0.0):
        """stem or trunk; the strip cell wraps once around, v runs back and forth along the length (rep = metres per strip)"""
        pts = np.asarray(pts, float); n = len(pts); r = np.interp(np.linspace(0, 1, n), np.linspace(0, 1, np.size(r)), np.atleast_1d(r)) if np.size(r) != n else np.asarray(r, float); d = np.r_[0, np.cumsum(np.linalg.norm(np.diff(pts, axis=0), axis=1))]; rx, ry, rw, rh = LAY[name]["rect"]; rep = rep or max(d[-1], 1e-6); T = np.gradient(pts, axis=0) if n > 2 else np.repeat((pts[1] - pts[0])[None], 2, 0); q = np.cross(T[0], (.31, .17, .93) if abs(unit(T[0])[2]) < .9 else (1, 0, 0)); V, G, U = [], [], []
        for i in range(n):
            t = unit(T[i]); q = unit(q - t * (q @ t)); b = np.cross(t, q); v = d[i] / rep; v = v % 2; v = 2 - v if v > 1 else v
            for j in range(seg + 1): a = 2 * math.pi * j / seg; g = q * math.cos(a) + b * math.sin(a); V.append(pts[i] + g * r[i]); G.append(g); U.append(((rx + j / seg * rw) / S, 1 - (ry + (1 - v) * rh) / S))
        F = [t for i in range(n - 1) for j in range(seg) for k in [i * (seg + 1) + j] for t in ((k, k + 1, k + seg + 2), (k, k + seg + 2, k + seg + 1))]; V, G, U = np.array(V), np.array(G), np.array(U)
        if cap: c = len(V); V = np.r_[V, pts[-1:]]; G = np.r_[G, [unit(T[-1])]]; U = np.r_[U, U[c - 1:c]]; F += [(c - seg - 1 + j, c - seg + j, c) for j in range(seg)]
        m = s.mesh(mat); B = s.outward(V); N = unit_rows(G) * (1 - bend) + B * bend; A = s.shade(V) if ao is None else np.broadcast_to(ao, len(V)); W = s.sway(V) if wind is None else np.broadcast_to(wind, len(V)); m.add(V, N, U, np.c_[np.broadcast_to(np.asarray(tint, float), (len(V), 3)), A], np.c_[np.clip(W, 0, 1), np.full(len(V), ph % 1)], F)

    def dome(s, name, at, axis, r, h=.35, n=6, rings=1, tint=(1, 1, 1), ph=0.0, ao=None, bend=None, wind=None, mat=None, a0=0.0, out=None):
        """flower head / rosette: round cell mapped from above onto a shallow dome of radius r, height h*r"""
        M = frame(np.cross(axis, (.37, .83, .21)), axis); x0, y0, x1, y1 = LAY[name]["win"]; R = min(x1 - x0, y1 - y0) / 2; V, G, U = [np.zeros(3)], [np.array([0, 0, 1.0])], [uvmap(name, np.array([(x0 + x1) / 2]), np.array([(y0 + y1) / 2]))[0]]; e = 1 / math.cos(math.pi / n) if n < 8 else 1.03
        for q in range(1, rings + 1):
            f = q / rings
            for j in range(n): a = a0 + 2 * math.pi * (j + .5 * (q % 2)) / n; c, d = math.cos(a), math.sin(a); g = f * (e if q == rings else 1); V.append(np.array([c * g * r, d * g * r, -h * r * f * f])); G.append(np.array([c * h * 1.6 * f, d * h * 1.6 * f, 1])); g = min(g, 1.0) if n >= 8 else g; U.append(uvmap(name, np.array([(x0 + x1) / 2 + c * g * R]), np.array([(y0 + y1) / 2 + d * g * R]))[0])
        F = [(0, 1 + j, 1 + (j + 1) % n) for j in range(n)]
        for q in range(1, rings):
            b, c = 1 + (q - 1) * n, 1 + q * n; o = 0 if q % 2 else 1
            for j in range(n): i, i2, k, k2 = b + j, b + (j + 1) % n, c + (j + o) % n, c + (j + 1 + o) % n; F += [(i, c + (j - 1 + o) % n if q % 2 else k, k2 if not q % 2 else k), (i, k if q % 2 else k2, i2)]
        P = np.array(V) @ M.T + np.asarray(at, float); s._finish(s.mesh(mat), P, np.array(G) @ M.T, np.array(U), F, tint, ph, ao, bend, wind, out)


    def leaf(s, name, at, dir, up, length, *, nx=2, ny=5, curl=0.0, fold=0.0, cup=0.0, wave=0.0, waves=3.0, twist=0.0, side=0.0, wide=1.0, thick=0.0, tint=(1, 1, 1), ph=0.0, ao=None, bend=None, wind=None, mat=None, droop=None, y0=None):
        """single big leaf as a curved grid (nx columns, ny rows) cut to the outline of its cell.
        curl = bend away from `up` over the length (rad, droop = exponent), fold = V along the midrib, cup = rounding across, wave = undulating margin (share of the width), thick = thickness of fleshy leaves (adds a back sheet)"""
        y, xl, xr = outline(name, ny, y0); L = y[-1]; k = length / L; q = np.linspace(-1, 1, nx + 1); xm = np.zeros_like(y); X = np.where(q < 0, xm[:, None] + (xl[:, None] - xm[:, None]) * -q, xm[:, None] + (xr[:, None] - xm[:, None]) * q); Yu = np.repeat(y[:, None], nx + 1, 1); U = uvmap(name, X.ravel(), Yu.ravel()); W = float((xr - xl).max()) * k * wide / 2
        def pos(X, Y, off=0.0):
            t = np.clip(Y / L, 0, 1); x = X * k * wide; f = x / max(W, 1e-6); Zl = np.abs(x) * math.sin(fold) - cup * W * f ** 2 + wave * W * np.sin(t * waves * 2 * math.pi + ph * 6.283 + np.sign(x) * 1.1) * f ** 2 * np.sin(np.clip(t, 0, 1) * math.pi) ** .5 + off; xx = x * math.cos(fold) + side * length * t ** 2; a = curl * t ** (droop or 1.0); n = 24; ts = np.linspace(0, 1, n + 1); an = curl * ts ** (droop or 1.0); cy = np.r_[0, np.cumsum(np.cos((an[1:] + an[:-1]) / 2))] / n * length; cz = -np.r_[0, np.cumsum(np.sin((an[1:] + an[:-1]) / 2))] / n * length
            yy = np.interp(t, ts, cy) + np.where(Y < 0, Y * k, 0); zz = np.interp(t, ts, cz); yy = yy + Zl * np.sin(a); zz = zz + Zl * np.cos(a)
            if twist: c, w = np.cos(twist * t), np.sin(twist * t); xx, zz = xx * c - zz * w, xx * w + zz * c
            return np.stack([xx, yy, zz], -1)
        e = 1e-3 * L; M = frame(dir, up); prof = lambda X: thick * np.sqrt(np.maximum(0, 1 - (X * k * wide / max(W, 1e-6)) ** 2) + .02); P = pos(X, Yu, prof(X) / 2 if thick else 0.0); G = np.cross(pos(X + e, Yu) - pos(X - e, Yu), pos(X, Yu + e) - pos(X, Yu - e)); F = grid_faces(nx, ny); sheets = [(P, G, F)]
        if thick: sheets.append((pos(X, Yu, -prof(X) / 2), -G, F[:, ::-1]))
        for P, G, F in sheets:
            P = P.reshape(-1, 3) @ M.T + np.asarray(at, float); G = unit_rows(G.reshape(-1, 3)) @ M.T; m = s.mesh(mat); b = s.bend if bend is None else bend; B = s.outward(P); N = G * (1 - b) + B * b * np.sign((G * B).sum(1, keepdims=True) + 1e-9) if b else G; A = np.full(len(P), 1.0 if ao is None else ao); Wd = s.sway(P) if wind is None else np.broadcast_to(wind, len(P)) if np.ndim(wind) == 0 else np.interp(Yu.ravel() / L, [0, 1], wind); m.add(P, N, U, np.c_[np.broadcast_to(np.asarray(tint, float), (len(P), 3)), A], np.c_[np.clip(Wd, 0, 1), np.full(len(P), ph % 1)], F, opaque(name, ny, y0))

    def lathe(s, mat, prof, seg=40, at=(0, 0, 0), crease=35, tint=(1, 1, 1), ao=None, sx=1.0, sy=1.0, flip=False):
        """surface of revolution; prof = [(r, z)…] from the outside bottom upwards; metric uv; ao = value or function(r, z)"""
        prof = np.asarray(prof, float); d = np.diff(prof, axis=0); l = np.maximum(np.linalg.norm(d, axis=1), 1e-9); n = np.stack([d[:, 1], -d[:, 0]], 1) / l[:, None]; sv = np.r_[0, np.cumsum(l)]; R0 = prof[:, 0].max(); V, N, U, C, F = [], [], [], [], []; base = 0; at = np.asarray(at, float)
        nv = [[n[max(i - 1, 0)], n[min(i, len(n) - 1)]] for i in range(len(prof))]
        for i in range(1, len(prof) - 1):
            if n[i - 1] @ n[i] > math.cos(math.radians(crease)): v = unit(n[i - 1] + n[i]); nv[i] = [v, v]
        for i in range(len(prof) - 1):
            for e, (pt, nn) in enumerate(((prof[i], nv[i][1]), (prof[i + 1], nv[i + 1][0]))):
                for j in range(seg + 1): a = 2 * math.pi * j / seg; c, w = math.cos(a), math.sin(a); V.append((pt[0] * c * sx, pt[0] * w * sy, pt[1])); N.append((nn[0] * c / sx, nn[0] * w / sy, nn[1])); U.append((a * R0, sv[i + e]) if abs(d[i, 1]) > abs(d[i, 0]) * .3 else (pt[0] * c, pt[0] * w)); C.append(1.0 if ao is None else ao(pt[0], pt[1]) if callable(ao) else ao)
            for j in range(seg): k = base + j; F += [(k, k + 1, k + seg + 2), (k, k + seg + 2, k + seg + 1)]
            base += 2 * (seg + 1)
        V, N, U, F = np.array(V) + at, np.array(N), np.array(U), np.array(F); q = V[F]; keep = np.linalg.norm(np.cross(q[:, 1] - q[:, 0], q[:, 2] - q[:, 0]), axis=1) > 1e-9; F = F[keep]; F = F[:, ::-1] if flip else F; N = -N if flip else N; s.mesh(mat).add(V, N, U, np.c_[np.broadcast_to(np.asarray(tint, float), (len(V), 3)), C], (0, 0), F)

    def cover(s, name, at, r, n=16, rings=3, bump=.004, rng=None, ao=None, edge=.62):
        """round ground cover (pebbles) seen from above, real scale, slightly uneven"""
        x0, y0, x1, y1 = LAY[name]["win"]; c = np.array([(x0 + x1) / 2, (y0 + y1) / 2]); a0 = rng.uniform(0, 6.283); V, U, A = [np.array([0, 0, bump])], [c], [1.0]; F = [(0, 1 + j, 1 + (j + 1) % n) for j in range(n)]
        for q in range(1, rings + 1):
            f = q / rings; b, e = 1 + (q - 2) * n, 1 + (q - 1) * n
            for j in range(n): a = 2 * math.pi * j / n; d = np.array([math.cos(a), math.sin(a)]) * f * r; V.append(np.array([*d, 0 if q == rings else bump * rng.uniform(-.6, 1.2)])); U.append(c + rot(UP, a0)[:2, :2] @ d); A.append(1.0 if q < rings else edge)
            if q > 1: F += [t for j in range(n) for j2 in [(j + 1) % n] for t in ((b + j, e + j, e + j2), (b + j, e + j2, b + j2))]
        V, U = np.array(V) + np.asarray(at, float), np.array(U); s.mesh().add(V, np.tile(UP, (len(V), 1)), uvmap(name, U[:, 0], U[:, 1]), np.c_[np.ones((len(V), 3)), np.array(A) * (1 if ao is None else ao)], (0, 0), F)

    def cover_box(s, name, x, y, z, nx=3, bump=.003, rng=None, ao=1.0, edge=.62):
        """the same for a rectangular trough (half sizes x, y): nx mirrored tiles"""
        x0, y0, x1, y1 = LAY[name]["win"]; w = 2 * x / nx; k = min((x1 - x0) / w, (y1 - y0) / (2 * y), 1.0)
        for i in range(nx):
            gx, gy = np.meshgrid(np.linspace(0, 1, 4), np.linspace(0, 1, 4)); P = np.stack([-x + (i + gx) * w, -y + gy * 2 * y, z + np.where((gy > 0) & (gy < 1), bump * (1 + rng.normal(size=gx.shape) * .3), 0)], -1).reshape(-1, 3); u = gx if i % 2 else 1 - gx; U = uvmap(name, ((x0 + x1) / 2 + (u - .5) * w * k).ravel(), ((y0 + y1) / 2 + (gy - .5) * 2 * y * k).ravel()); s.mesh().add(P, np.tile(UP, (16, 1)), U, np.c_[np.ones((16, 3)), np.where((gy > 0) & (gy < 1), 1, edge).ravel() * ao], (0, 0), grid_faces(3, 3))


def outline_uniform(name, k, t0=0.0, t1=1.0, thr=.30):
    """extents of the leaf at k+1 equal steps, conservative between them"""
    a = alpha(name) > thr; h, w = a.shape; x0, y0, x1, y1 = LAY[name]["win"]; rows = np.where(a.any(1))[0]; top, bot = rows[0] - .5, rows[-1] + 1.5; ys = bot + (top - bot) * np.linspace(t0, t1, k + 1); xl, xr = [], []; H = abs(ys[1] - ys[0]) * .5
    for y in ys:
        r = a[max(0, int(y - H)):max(1, int(y + H) + 1)]; c = np.where(r.any(0))[0]
        if len(c) == 0: c = np.array([w // 2])
        xl.append(c[0] - .7); xr.append(c[-1] + 1.7)
    f = lambda q: x0 + np.array(q) / w * (x1 - x0); return y1 - ys / h * (y1 - y0), f(xl), f(xr)


def occlude(plants, cell=.05, k=.55, lo=.16, gamma=1.0, solid=(), ground=.0, dirs=26, keep=.35, only=None):
    """ambient occlusion from the leaf area density: transmission of the canopy along `dirs` directions around each vertex normal -> COLOR_0.a
    solid = [(centre, radius)…] opaque balls; ground = z of the soil (rays going below count as open, the sky model darkens them); keep = share of the previous (analytic) value"""
    A, Cn = [], []
    for p in plants:
        for n, m in p.m.items():
            a = m.arrays()
            if a is None: continue
            P, F, K = a[0], a[5], np.concatenate(m.K); q = P[F]; A.append(np.linalg.norm(np.cross(q[:, 1] - q[:, 0], q[:, 2] - q[:, 0]), axis=1) * .5 * K); Cn.append(q.mean(1))
    A, Cn = np.concatenate(A), np.concatenate(Cn); lo3 = Cn.min(0) - 2 * cell; dim = np.ceil((Cn.max(0) + 2 * cell - lo3) / cell).astype(int) + 1; D = np.zeros(dim); i = ((Cn - lo3) / cell).astype(int); np.add.at(D, tuple(i.T), A); D /= cell ** 3
    from scipy.ndimage import gaussian_filter, map_coordinates
    D = gaussian_filter(D, .7); g = np.arange(dirs) + .5; z = 1 - 2 * g / dirs; a = 2.399963 * g; W = np.stack([np.cos(a) * np.sqrt(1 - z * z), np.sin(a) * np.sqrt(1 - z * z), z], 1); R = float(np.linalg.norm(dim * cell)) * .5; ns = max(6, int(R / cell / 1.5)); ds = R / ns
    for p in plants:
        for nm, m in p.m.items():
            if m.n == 0 or (only and nm not in only): continue
            P, N = np.concatenate(m.P), np.concatenate(m.N); T = np.zeros((len(P), dirs))
            for j, w in enumerate(W):
                tau = np.zeros(len(P))
                for q in range(ns):
                    X = P + w * (q + .6) * ds; ok = X[:, 2] > ground; tau += np.where(ok, map_coordinates(D, ((X - lo3) / cell - .5).T, order=1, mode="constant"), 0) * ds
                T[:, j] = np.exp(-k * tau)
                for c, r in solid: b = P - np.asarray(c); bw = b @ w; dd = bw ** 2 - (b * b).sum(1) + r * r; T[:, j] *= ~((dd > 0) & (-bw + np.sqrt(np.maximum(dd, 0)) > 1e-3) & (bw < 0))
            c = np.maximum(N @ W.T, 0) + .12; v = (T * c).sum(1) / c.sum(1); v = np.clip(lo + (1 - lo) * v ** gamma, 0, 1); s0 = 0
            for C in m.C: n = len(C); C[:, 3] = np.clip(v[s0:s0 + n] * (1 - keep + keep * np.clip(C[:, 3] * 1.15, 0, 1)), .04, 1); s0 += n


def normalise_tint(plants, top=1.0):
    """COLOR_0.rgb must stay within 0..1 (it is stored in 8 bits)"""
    for p in plants:
        for m in p.m.values():
            for C in m.C: C[:, :3] = np.clip(C[:, :3], 0, top)


# ------------------------------------------------------------------ GLB
def merge(plants):
    """-> {material: arrays}"""
    o = {}
    for p in plants:
        for k, m in p.m.items():
            a = m.arrays()
            if a: o.setdefault(k, []).append(a)
    return {k: tuple(np.concatenate([q[i] for q in v]) if i < 5 else np.concatenate([q[5] + sum(len(z[0]) for z in v[:j]) for j, q in enumerate(v)]) for i in range(6)) for k, v in o.items()}


def write_glb(path, lods, extras=None):
    """lods = [ {material: (P,N,U,C,W,F)}, … ]  (P in z-up metres)"""
    buf = bytearray(); views, acc, meshes, nodes, mats = [], [], [], [], []
    def view(b, stride=None, target=34962): 
        while len(buf) % 4: buf.append(0)
        v = {"buffer": 0, "byteOffset": len(buf), "byteLength": len(b), "target": target}
        if stride: v["byteStride"] = stride
        buf.extend(b); views.append(v); return len(views) - 1
    def access(v, ct, n, ty, norm=False, **k): acc.append({"bufferView": v, "componentType": ct, "count": n, "type": ty, **({"normalized": True} if norm else {}), **k}); return len(acc) - 1
    for i, L in enumerate(lods):
        prims = []
        for name, (P, N, U, C, W, F) in L.items():
            P = np.stack([P[:, 0], P[:, 2], -P[:, 1]], 1).astype("<f4"); N = np.stack([N[:, 0], N[:, 2], -N[:, 1]], 1); N = N / np.maximum(np.linalg.norm(N, axis=1, keepdims=True), 1e-9); n = len(P); i8 = np.zeros((n, 4), np.int8); i8[:, :3] = np.round(N * 127); u16 = np.round(np.clip(U, 0, 1) * 65535).astype("<u2"); c8 = np.round(np.clip(C, 0, 1) * 255).astype(np.uint8); w8 = np.zeros((n, 4), np.uint8); w8[:, :2] = np.round(np.clip(W, 0, 1) * 255); F = F.astype("<u2" if n < 65536 else "<u4")
            if name not in mats: mats.append(name)
            uv = access(view(u16.tobytes(), 4), 5123, n, "VEC2", True) if name.startswith("fol_") else access(view(U.astype("<f4").tobytes(), 8), 5126, n, "VEC2")
            prims.append({"attributes": {"POSITION": access(view(P.tobytes(), 12), 5126, n, "VEC3", min=P.min(0).tolist(), max=P.max(0).tolist()), "NORMAL": access(view(i8.tobytes(), 4), 5120, n, "VEC3", True), "TEXCOORD_0": uv, "COLOR_0": access(view(c8.tobytes(), 4), 5121, n, "VEC4", True), "_WIND": access(view(w8.tobytes(), 4), 5121, n, "VEC2", True)}, "indices": access(view(F.tobytes(), None, 34963), 5123 if n < 65536 else 5125, F.size, "SCALAR"), "material": mats.index(name)})
        meshes.append({"name": f"LOD{i}", "primitives": prims}); nodes.append({"name": f"LOD{i}", "mesh": i})
    while len(buf) % 4: buf.append(0)
    j = {"asset": {"version": "2.0", "generator": "plants_low"}, "extensionsUsed": ["KHR_mesh_quantization"], "extensionsRequired": ["KHR_mesh_quantization"], "scene": 0, "scenes": [{"nodes": list(range(len(nodes)))}], "nodes": nodes, "meshes": meshes, "materials": [{"name": m, "doubleSided": True, "pbrMetallicRoughness": {"metallicFactor": 0, "roughnessFactor": .7}} for m in mats], "accessors": acc, "bufferViews": views, "buffers": [{"byteLength": len(buf)}]}
    if extras: j["asset"]["extras"] = extras
    t = json.dumps(j, separators=(",", ":")).encode(); t += b" " * (-len(t) % 4); Path(path).parent.mkdir(parents=True, exist_ok=True); Path(path).write_bytes(struct.pack("<4sII", b"glTF", 2, 12 + 8 + len(t) + 8 + len(buf)) + struct.pack("<I4s", len(t), b"JSON") + t + struct.pack("<I4s", len(buf), b"BIN\0") + bytes(buf)); return Path(path).stat().st_size
