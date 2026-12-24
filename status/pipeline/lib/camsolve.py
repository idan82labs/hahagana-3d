"""Camera matching for the STATUS model: solve a perspective camera from 2D-3D points, project, intersect pixels with planes.

Frame: B (metres, z up; CONTRACT section 1). Image: pixels, origin top-left, u right, v down; a point (u,v) is continuous
(pixel centres at .5). Camera model = full perspective with free principal point:

    yaw   deg, 0 = looking along +y (plan up), 90 = looking along +x      F = (cos p sin y, cos p cos y, sin p)
    pitch deg, + = up        roll deg, + = camera turned clockwise (horizon falls to the left ... rises to the right)
    f     focal length in pixels (square pixels)
    cx,cy principal point in pixels

`shots.json` form of the same camera: eye, look, fov (vertical, full frame), pp (fraction of the frame from top-left), size.
A camera with vertical shift (architectural "two-point" view) simply has pitch = 0 and pp[1] != 0.5.

Typical use
    from camsolve import Cam, solve
    c, rep = solve(points, size=(1066,730), fix={'pitch':0,'roll':0})       # points = [((x,y,z),(u,v)[,sigma_px[,name]]), ...]
    u, v = c.project((x,y,z));   x,y,z = c.on_plane((u,v), z=0.0);   x,y,z = c.on_plane((u,v), y=0.0)
    c.to_shot() / Cam.from_shot(json_entry)
    python3 camsolve.py                                                     # self test
A coordinate of a control point may be None: then that image axis carries no information (e.g. only u measured -> (u,None)).
"""
import json, math
import numpy as np

NAMES = ("ex", "ey", "ez", "yaw", "pitch", "roll", "f", "cx", "cy")


class Cam:
    def __init__(self, ex, ey, ez, yaw, pitch=0.0, roll=0.0, f=1000.0, cx=None, cy=None, size=(1920, 1080)):
        self.size = (float(size[0]), float(size[1]))
        self.p = np.array([ex, ey, ez, yaw, pitch, roll, f,
                           self.size[0] / 2 if cx is None else cx, self.size[1] / 2 if cy is None else cy], float)

    # ---- basics
    def __getattr__(self, k):
        if k in NAMES:
            return float(self.p[NAMES.index(k)])
        raise AttributeError(k)

    @property
    def eye(self):
        return self.p[:3].copy()

    def basis(self):
        y, p, r = np.radians(self.p[3:6])
        F = np.array([math.cos(p) * math.sin(y), math.cos(p) * math.cos(y), math.sin(p)])
        R = np.array([math.cos(y), -math.sin(y), 0.0])
        U = np.cross(R, F)
        c, s = math.cos(r), math.sin(r)
        return c * R - s * U, s * R + c * U, F            # right, up, forward

    def project(self, X, depth=False):
        """(n,3) or (3,) -> pixels; points behind the camera give nan"""
        X = np.asarray(X, float); one = X.ndim == 1; X = np.atleast_2d(X)
        R, U, F = self.basis(); d = X - self.p[:3]
        w = d @ F; ok = w > 1e-6; ww = np.where(ok, w, np.nan)
        uv = np.stack([self.p[7] + self.p[6] * (d @ R) / ww, self.p[8] - self.p[6] * (d @ U) / ww], 1)
        if one: return (uv[0], float(w[0])) if depth else uv[0]
        return (uv, w) if depth else uv

    def ray(self, uv):
        uv = np.asarray(uv, float); one = uv.ndim == 1; uv = np.atleast_2d(uv)
        R, U, F = self.basis()
        d = F + ((uv[:, 0] - self.p[7]) / self.p[6])[:, None] * R - ((uv[:, 1] - self.p[8]) / self.p[6])[:, None] * U
        d /= np.linalg.norm(d, axis=1)[:, None]
        return d[0] if one else d

    def on_plane(self, uv, x=None, y=None, z=None, n=None, d=None):
        """pixel -> point on the plane x=.. | y=.. | z=.. | n.X = d   (nan when the ray does not reach it)"""
        if n is None:
            n = [0.0, 0.0, 0.0]; k, d = [(i, q) for i, q in enumerate((x, y, z)) if q is not None][0]; n[k] = 1.0
        n = np.asarray(n, float); D = self.ray(uv); one = D.ndim == 1; D = np.atleast_2d(D); e = self.p[:3]
        t = (d - n @ e) / (D @ n); t = np.where(t > 0, t, np.nan)
        X = e + t[:, None] * D
        return X[0] if one else X

    def on_vertical(self, uv, a, b):
        """pixel -> point on the vertical plane through the plan points a, b"""
        a, b = np.asarray(a, float)[:2], np.asarray(b, float)[:2]; t = b - a
        n = np.array([t[1], -t[0], 0.0]) / np.hypot(*t)
        return self.on_plane(uv, n=n, d=float(n[:2] @ a))

    def z_on(self, uv, xy):
        """height at which the vertical line through plan point xy crosses the image row of uv (uses v, and u for tilted views)"""
        from scipy.optimize import brentq
        g = lambda z: self.project((xy[0], xy[1], z))[1] - uv[1]
        return brentq(g, -60, 200)

    def matrix(self):
        """3x4 projection matrix P with (u,v,1) ~ P (x,y,z,1)"""
        R, U, F = self.basis(); K = np.array([[self.p[6], 0, self.p[7]], [0, self.p[6], self.p[8]], [0, 0, 1.0]])
        M = np.stack([R, -U, F]); return K @ np.c_[M, -M @ self.p[:3]]

    def scaled(self, s, dx=0.0, dy=0.0, size=None):
        """same camera for a picture resized by s and then shifted by (dx,dy) (crop: dx = -left, dy = -top)"""
        q = self.p.copy(); q[6] *= s; q[7] = q[7] * s + dx; q[8] = q[8] * s + dy
        return Cam(*q, size=size or (self.size[0] * s, self.size[1] * s))

    def moved(self, dz):
        q = self.p.copy(); q[2] += dz; return Cam(*q, size=self.size)

    # ---- shots.json
    @property
    def vfov(self):
        return math.degrees(2 * math.atan(self.size[1] / 2 / self.p[6]))

    def to_shot(self, dist=60.0, nd=3):
        F = self.basis()[2]; look = self.p[:3] + dist * F
        s = {"eye": [round(float(v), nd) for v in self.p[:3]], "look": [round(float(v), nd) for v in look], "fov": round(self.vfov, 3)}
        if abs(self.p[4]) < 1e-9: s["look"][2] = s["eye"][2]
        pp = [self.p[7] / self.size[0], self.p[8] / self.size[1]]
        if max(abs(pp[0] - .5), abs(pp[1] - .5)) > 5e-5: s["pp"] = [round(float(v), 5) for v in pp]
        if abs(self.p[5]) > 1e-3: s["roll"] = round(float(self.p[5]), 3)
        s["size"] = [int(round(v)) for v in self.size]
        return s

    @staticmethod
    def from_shot(s, size=None):
        W, H = size or s.get("size") or (1920, 1080)
        e, l = np.array(s["eye"], float), np.array(s["look"], float); d = l - e; d /= np.linalg.norm(d)
        pp = s.get("pp", [.5, .5]); f = H / 2 / math.tan(math.radians(s["fov"]) / 2)
        return Cam(*e, math.degrees(math.atan2(d[0], d[1])), math.degrees(math.asin(d[2])), s.get("roll", 0.0), f, pp[0] * W, pp[1] * H, size=(W, H))

    def __repr__(self):
        return ("Cam eye(%.2f, %.2f, %.2f) yaw %.2f pitch %.2f roll %.2f f %.1f pp (%.1f, %.1f) size %dx%d vfov %.2f"
                % (*self.p, *self.size, self.vfov))


def residuals(cam, points):
    """list of (name, du, dv) = projected - measured, nan where not measured"""
    out = []
    for i, q in enumerate(points):
        X, uv = q[0], q[1]; P = cam.project(X)
        out.append((q[3] if len(q) > 3 else str(i), P[0] - uv[0] if uv[0] is not None else np.nan, P[1] - uv[1] if uv[1] is not None else np.nan))
    return out


def solve(points, size, init=None, fix=None, prior=None, loss="soft_l1", f_scale=1.5, lines=None, verbose=False):
    """Least-squares camera.
    points : [((x,y,z), (u|None, v|None)[, sigma_px[, name]]), ...]
    lines  : [((x,y,z)a, (x,y,z)b, (u,v)[, sigma]), ...]  measured pixel lies somewhere on the projected 3D line a-b
    init   : Cam or list of Cam (default: a grid of yaws/positions around the points)
    fix    : {'pitch':0,'roll':0,'cx':...}    prior : {'cx':(533,40), ...} value, sigma
    returns (Cam, report) with report = rms_px, max_px, n, sigma{param}, cov, residuals
    """
    from scipy.optimize import least_squares
    fix = dict(fix or {}); prior = dict(prior or {}); W, H = size; lines = lines or []
    X = np.array([q[0] for q in points], float).reshape(-1, 3)
    M = np.array([[np.nan if a is None else a for a in q[1]] for q in points], float).reshape(-1, 2)
    S = np.array([q[2] if len(q) > 2 and q[2] else 1.0 for q in points], float)
    LA = np.array([l[0] for l in lines], float).reshape(-1, 3); LB = np.array([l[1] for l in lines], float).reshape(-1, 3)
    LM = np.array([l[2] for l in lines], float).reshape(-1, 2); LS = np.array([l[3] if len(l) > 3 else 1.0 for l in lines], float)
    free = [n for n in NAMES if n not in fix]; good = np.isfinite(M)
    scale = dict(ex=10, ey=10, ez=3, yaw=5, pitch=3, roll=1, f=100, cx=20, cy=20)

    def make(q):
        full = dict(zip(free, q)); full.update(fix); return Cam(*[full[n] for n in NAMES], size=size)

    def res(q):
        c = make(q); uv, w = c.project(X, depth=True) if len(X) else (np.zeros((0, 2)), np.zeros(0))
        r = ((uv - M) / S[:, None])[good]; r = np.where(np.isfinite(r), r, 1e4)
        if len(LA):
            a, b = c.project(LA), c.project(LB); t = b - a; L = np.hypot(*t.T)
            e = ((LM[:, 0] - a[:, 0]) * t[:, 1] - (LM[:, 1] - a[:, 1]) * t[:, 0]) / L / LS; r = np.r_[r, np.where(np.isfinite(e), e, 1e4)]
        return np.r_[r, [(getattr(c, k) - v) / s for k, (v, s) in prior.items()]]

    if init is None:
        c0 = X.mean(0); init = []
        for yaw in range(0, 360, 30):
            for D in (60, 110):
                a = math.radians(yaw)
                for f in (.8, 1.6):
                    init.append(Cam(c0[0] - D * math.sin(a), c0[1] - D * math.cos(a), c0[2] + (0 if "pitch" in fix else 20), yaw, 0, 0, f * W, size=size))
    elif isinstance(init, Cam): init = [init]
    best = None
    for c in init:
        q0 = [getattr(c, n) for n in free]
        try: r = least_squares(res, q0, x_scale=[scale[n] for n in free], loss=loss, f_scale=f_scale, max_nfev=400)
        except Exception as e:
            if verbose: print("start failed", e)
            continue
        if best is None or r.cost < best.cost: best = r
    cam = make(best.x); e = res(best.x); nm = int(good.sum()) + len(LA); dof = max(1, nm - len(free))
    s2 = max(1e-12, float((np.clip(e[:nm], -5, 5) ** 2).sum()) / dof)
    C = np.linalg.pinv(best.jac.T @ best.jac) * max(s2, 1e-9)
    uv = cam.project(X) if len(X) else np.zeros((0, 2)); d = (uv - M)
    px = d[good]
    if len(LA): px = np.r_[px, e[int(good.sum()):nm] * LS]
    rep = dict(rms_px=float(np.sqrt((px ** 2).mean())), max_px=float(np.abs(px).max()), n=nm, chi2_dof=s2,
               sigma={n: float(math.sqrt(max(0, C[i, i]))) for i, n in enumerate(free)}, cov=C, free=free,
               residuals=[(q[3] if len(q) > 3 else str(i), *[round(float(t), 2) for t in d[i]]) for i, q in enumerate(points)])
    return cam, rep


def triangulate(obs):
    """[(cam,(u,v)[,sigma_px]), ...] -> (point, sigma_xyz, rms_px): nearest point to all rays, then reprojection least squares"""
    from scipy.optimize import least_squares
    A = np.zeros((3, 3)); b = np.zeros(3)
    for c, uv, *_ in obs:
        d = c.ray(uv); P = np.eye(3) - np.outer(d, d); A += P; b += P @ c.eye
    X0 = np.linalg.solve(A, b)
    g = lambda X: np.concatenate([(c.project(X) - np.asarray(uv, float)) / (s[0] if s else 1.0) for c, uv, *s in obs])
    r = least_squares(g, X0); C = np.linalg.pinv(r.jac.T @ r.jac)
    return r.x, np.sqrt(np.diag(C)), float(np.sqrt((r.fun ** 2).mean()))


def rectify(img, cam, x0, y0, x1, y1, ppm, z=0.0, plane=None):
    """resample a picture onto a horizontal plane (z) -> image with x right, y up, ppm px/m.
    plane = (origin, ax, ay): any plane; image x runs along ax, y along ay (3D unit vectors) and x0..y1 are in that system"""
    import cv2
    W, H = int(round((x1 - x0) * ppm)), int(round((y1 - y0) * ppm)); P = cam.matrix()
    if plane is None: O, ax, ay = np.array([0, 0, z], float), np.array([1.0, 0, 0]), np.array([0, 1.0, 0])
    else: O, ax, ay = [np.asarray(v, float) for v in plane]
    G = np.array([[ax[0], ay[0], O[0]], [ax[1], ay[1], O[1]], [ax[2], ay[2], O[2]], [0, 0, 1.0]])
    A = np.array([[1 / ppm, 0, x0 + .5 / ppm], [0, -1 / ppm, y1 - .5 / ppm], [0, 0, 1.0]])
    Hm = P @ G @ A; Hm = np.array([[1, 0, -.5], [0, 1, -.5], [0, 0, 1.0]]) @ Hm
    out = cv2.warpPerspective(img, Hm, (W, H), flags=cv2.WARP_INVERSE_MAP | cv2.INTER_CUBIC, borderValue=(40, 40, 40))
    yy, xx = np.mgrid[0:H, 0:W]; w = Hm[2, 0] * xx + Hm[2, 1] * yy + Hm[2, 2]; out[w <= 0] = 40
    return out


def load_shots():
    from pathlib import Path
    return json.loads((Path(__file__).resolve().parents[2] / "data/shots.json").read_text())


if __name__ == "__main__":
    t = Cam(-30, -50, 3.2, 25, 0, 0, 900, 540, 610, size=(1181, 732)); rng = np.random.default_rng(1)
    pts = [((x, y, z), t.project((x, y, z)) + rng.normal(0, .3, 2)) for x, y in ((0, 0), (0, 27), (15, 0), (24, 0), (71, 0)) for z in (0, 6.9, 25.9, 44)]
    c, r = solve(pts, t.size, fix={"pitch": 0, "roll": 0}); print(c, "\nrms %.2f" % r["rms_px"], {k: round(v, 3) for k, v in r["sigma"].items()})
    assert np.hypot(*(c.eye - t.eye)[:2]) < .6 and r["rms_px"] < .5
    c2 = Cam.from_shot(json.loads(json.dumps(c.to_shot()))); X = np.array([[10, 5, 20.], [60, 0, 3]])
    assert np.abs(c2.project(X) - c.project(X)).max() < .05
    assert np.allclose(c.on_plane(c.project((12, 7, 0)), z=0), (12, 7, 0), atol=1e-6)
    assert np.allclose(c.on_vertical(c.project((30, 12, 9)), (0, 12), (5, 12)), (30, 12, 9), atol=1e-6)
    t3 = Cam(-60, -70, 60, 30, -20, 1.0, 1100, size=(1600, 900)); X = np.array([33., 14, 45])
    p, s, e = triangulate([(t, t.project(X)), (t3, t3.project(X))]); assert np.allclose(p, X, atol=1e-5)
    print("camsolve ok")
