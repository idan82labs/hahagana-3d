"""Car bodies from side, front and top profiles. `Car(spec)` turns a dictionary of curves into a blended surface and builds all panels, glass, lamps, cabin and wheels
for one level of detail. The dictionaries of the single cars are in veh_cars.py.

Curves of a spec (metres; y forward from the middle between the axles, z up from the road)
  top   [(y, z)]  bonnet, waist and boot lid in the middle of the car        roof [(y, z)]  windscreen, roof and rear window in the middle
  nose  [(z, y)]  front in the middle                                        tail [(z, y)]  rear in the middle;  gate [(z, y)] steep rear end of the cabin (hatchbacks, vans)
  plan  [(y, x)]  half width at the widest height                            sect [(z, d)]  how far the flank stands back from it
  gh    [(z, x)]  half width of the cabin by height, ghp [(y, dx)] along y    bowf, bowr [(x, dy)]  how front and rear curve back towards the corners
  bowfz, bowrz [(z, factor)]  the same bend stronger or weaker by height
  feat  creases  dict(on="s" | "f" | "r", line=[(y or x, z)], y0, y1, fade, s = slope above, dent = (depth, height, width), edge = (step, softness, reach));  pads  raised or sunk rectangles dict(on, a, z, d, e)
  dlo   [(y, z)]  outline of the side windows                                 lid [(x, y)]  outline of bonnet .. boot lid seen from above (ridge = follow the pillars between ya and yb)
"""
import copy
from scipy.interpolate import CubicSpline
from veh_parts import *
from veh_kit import _cap


TABS = "top roof nose tail plan sect gh ghp bowf bowr bowg rt rg ru zb rise cr crr kw gate bzf bzr".split()
_d, _i = ctypes.c_double, ctypes.c_int
class Feat(ctypes.Structure): _fields_ = [(n, _d) for n in "y0 y1 fade s k da dc db ea ek eb on".split()] + [("line", Tab)]
class Bulge(ctypes.Structure): _fields_ = [("h", _d), ("w", _d), ("y0", _d), ("y1", _d), ("x", Tab)]
class Pad(ctypes.Structure): _fields_ = [(n, _d) for n in "on a0 a1 z0 z1 d e ez".split()]
class BodyC(ctypes.Structure): _fields_ = [("t", Tab * len(TABS)), ("yf", _d), ("yr", _d), ("R", _d), ("arc", _d), ("fl", _d * 3), ("rf", _d), ("rr", _d), ("rb", _d), ("rgate", _d), ("waist", _d), ("gate", _i), ("nf", _i), ("nb", _i), ("np", _i), ("f", ctypes.POINTER(Feat)), ("b", ctypes.POINTER(Bulge)), ("p", ctypes.POINTER(Pad))]


polys_l = lambda g: list(g.geoms) if hasattr(g, "geoms") else [g]


class Surface:
    """the blended profile surface; evaluated in vehk.c (bodyF)"""
    def __init__(s, c):
        sp, B = c.sp, BodyC(); s.keep = [c]
        for i, n in enumerate(TABS): B.t[i] = (getattr(c, n) or c.top).tab()
        B.yf, B.yr, B.R, B.arc, B.rf, B.rr, B.rb, B.rgate = c.yf, c.yr, c.R, c.arc, sp.get("rf", .16), sp.get("rr", .14), sp.get("rb", .03), sp.get("rgate", .07); B.waist = sp.get("waist", 0); B.fl = (_d * 3)(*sp.get("flare", (.010, .06, .06))); B.gate = c.gate is not None
        L = [curve(f["line"], .08) for f in sp.get("feat", [])]; F = (Feat * max(1, len(L)))(); X = [curve(np.stack(b["x"], 1), .05) for b in sp.get("bulge", [])]; G = (Bulge * max(1, len(X)))(); s.keep += [L, F, X, G]
        for q, f, l in zip(F, sp.get("feat", []), L): q.y0, q.y1, q.fade, q.s, q.k, q.line = f["y0"], f["y1"], f.get("fade", .3), f.get("s", 0), f.get("k", .005), l.tab(); q.da, q.dc, q.db = f.get("dent", (0, 0, 1)); q.ea, q.ek, q.eb = f.get("edge", (0, 1, 1)); q.on = dict(s=0, f=1, r=2)[f.get("on", "s")]
        for q, b, x in zip(G, sp.get("bulge", []), X): q.h, q.w, q.y0, q.y1, q.x = b["h"], b["w"], b["y0"], b["y1"], x.tab()
        D = sp.get("pads", []); H = (Pad * max(1, len(D)))(*[Pad(dict(s=0, f=1, r=2)[d["on"]], *d["a"], *d["z"], d["d"], *(d["e"] if np.ndim(d.get("e", .01)) else (d.get("e", .01),) * 2)) for d in D]); s.keep.append(H); B.nf, B.nb, B.np, B.f, B.b, B.p = len(L), len(X), len(D), F, G, H; s.B = B; s.lib = native(); assert s.lib is not None and s.lib.body_size() == ctypes.sizeof(BodyC), "vehk.c and BodyC differ"
    _p = staticmethod(lambda a: a.ctypes.data_as(ctypes.POINTER(_d)))
    def solve(s, o, d, L, sign): o, d = np.ascontiguousarray(o, np.float64), np.ascontiguousarray(d, np.float64); out = np.empty_like(o); s.lib.body_solve(ctypes.byref(s.B), s._p(o), s._p(d), len(o), _d(L), _d(sign), s._p(out)); return out
    def normal(s, P, h=4e-4): P = np.ascontiguousarray(P, np.float64).reshape(-1, 3); out = np.empty_like(P); s.lib.body_normal(ctypes.byref(s.B), s._p(P), len(P), _d(h), s._p(out)); return out


def remap(sp, Y, Z, X=1.0, **new):
    """another car from a specification: Y and Z = [(old, new)] stations along the length and the height, X = factor for the width; new = keys that replace the result"""
    f = lambda T: (lambda v: float(np.interp(v, *zip(*sorted(T)))) if sorted(T)[0][0] <= v <= sorted(T)[-1][0] else float(v + (sorted(T)[0][1] - sorted(T)[0][0] if v < sorted(T)[0][0] else sorted(T)[-1][1] - sorted(T)[-1][0])))
    y, z, x, o = f(Y), f(Z), lambda v: v * X, lambda v: v; two = lambda a, b: lambda L: [(a(p), b(q)) for p, q in L]; tag = lambda L: [(p[0], x(p[1])) if p[0] in "FR" else (p[0], y(p[1]), z(p[2])) if p[0] == "s" else (p[0], x(p[1]), z(p[2])) for p in L] if isinstance(L[0][0], str) else [(y(p), z(q)) for p, q in L]
    def lamp(v):
        v = dict(v); v["at"] = tag(v["at"])
        if "bulbs" in v: v["bulbs"] = [(tag([b[0]])[0], *b[1:]) for b in v["bulbs"]]
        for n in ("drl", "light"):
            if n in v: v[n] = [dict(w, at=tag(w["at"])) for w in v[n]]
        for n in ("white", "amber"):
            if n in v: v[n] = [tag(w) for w in v[n]]
        if "bars" in v: v["bars"] = [x(b) for b in v["bars"]]
        return v
    K = dict(top=two(y, z), roof=two(y, z), nose=two(z, y), tail=two(z, y), gate=two(z, y), plan=two(y, x), sect=two(z, o), gh=two(z, x), ghp=two(y, o), bowf=two(x, o), bowr=two(x, o), rise=two(y, o), rt=two(y, o), rg=two(y, o), ru=two(y, o), zb=two(y, z), crown=two(y, o), crownr=two(y, o), wrap=two(y, o),
             feat=lambda L: [dict(q, line=two(y, z)(q["line"]), y0=y(q["y0"]), y1=y(q["y1"])) if q.get("on", "s") == "s" else dict(q, line=two(x, z)(q["line"]), y0=x(q["y0"]), y1=x(q["y1"])) for q in L], pads=lambda L: [dict(q, a=tuple(sorted(map(y if q["on"] == "s" else x, q["a"]))), z=tuple(map(z, q["z"]))) for q in L], bowfz=two(z, o), bowrz=two(z, o), bulge=lambda L: [dict(q, x=([y(v) for v in q["x"][0]], [x(v) for v in q["x"][1]]), y0=y(q["y0"]), y1=y(q["y1"])) for q in L], ridge=lambda t: (y(t[0]), y(t[1])), ridge_deg=lambda L: two(y, o)(L) if np.ndim(L) else L, lid_f=two(x, y), lid_r=two(x, y), hood_y=y, scuttle_y=y, wind_y=y, roof_y=y, deck_y=y, sunroof=lambda t: (y(t[0]), y(t[1]), x(t[2])),
             dlo=two(y, z), posts=lambda L: [tuple(y(v) for v in p) for p in L], post_gap=lambda L: [(y(a), z(b), y(c), z(d)) for a, b, c, d in L], cuts=lambda L: [tag(c) for c in L], lamps=lambda D: {n: lamp(v) for n, v in D.items()}, open=lambda D: {n: lamp(v) for n, v in D.items()}, panes=lambda D: {n: lamp(v) for n, v in D.items()}, trim=lambda D: {n: lamp(v) if "at" in v else v for n, v in D.items()}, cab=lambda t: (y(t[0]), y(t[1]), z(t[2])), floor=z, bulkhead=y, liner=lambda v: v if isinstance(v, str) else y(v), dash=lambda t: (y(t[0]), z(t[1])),
             seats=lambda d: dict(x=x(d["x"]), front=(y(d["front"][0]), z(d["front"][1])), rear=[(y(r[0]), z(r[1]), x(r[2]), *r[3:]) for r in d.get("rear", ())]), shelf=lambda t: (y(t[0]), y(t[1]), z(t[2])), mirror=lambda d: dict(d, foot=(y(d["foot"][0]), z(d["foot"][1]))), handles=two(y, z), plates=lambda L: [(p[0], z(p[1]), *p[2:]) for p in L], wipers=lambda L: [tuple((x(a), y(b)) for a, b in w) for w in L], fin=y, flap=lambda t: (y(t[0]), z(t[1]), t[2]), exhaust=lambda L: [(x(a), y(b), z(c), r) for a, b, c, r in L], wb=lambda v: y(v / 2) - y(-v / 2), cyf=y, cyr=y, zlow=z, xc=x, cabw=x)
    return {**{k: K[k](v) if k in K else v for k, v in sp.items() if k not in new or new[k] is not None and k not in new}, **{k: v for k, v in new.items() if v is not None}}


class Car:
    def __init__(s, sp):
        s.sp = sp; g = lambda k, d=None: sp.get(k, d); s.wb = sp["wb"]; s.yf, s.yr = s.wb / 2, -s.wb / 2; s.R = sp["R"]; s.ax = sp.get("axles", (s.yf, s.yr)); s.arc = g("arch", s.R + .035)
        C = lambda k, sm, d=None: curve(sp.get(k, d), sm); s.top, s.roof, s.nose, s.tail = C("top", g("sm_top", .05)), C("roof", g("sm_roof", .055)), C("nose", .022), C("tail", .02); s.gate = C("gate", .03) if g("gate") else None; s.plan, s.sect, s.gh, s.ghp = C("plan", .12), C("sect", .022), C("gh", .03), C("ghp", .12, [(0, 0)])
        s.bowf, s.bowr = C("bowf", .05), C("bowr", .05); s.bowg = C("bowg", .05, [(0, 0), (.3, .008), (.5, .03), (.65, .07), (.9, .16)]); s.rt, s.rg, s.ru = C("rt", .06), C("rg", .06), C("ru", .06, [(0, .02)]); s.zb = C("zb", .05); s.rise = C("rise", .15, [(0, 0)]); s.cr = C("crown", .1, [(0, .12)]); s.crr = C("crownr", .1, [(0, .12)]); s.kw = C("wrap", .15, [(-1, -.25), (1, .33)]); s.bzf, s.bzr = C("bowfz", .05, [(0, 1), (2, 1)]), C("bowrz", .05, [(0, 1), (2, 1)])
        s.sh = Shell(Surface(s), g("xc", .45), g("cyf"), g("cyr"), g("cR", .43), 1.4, g("ztop", 2.2)); s.S = s.outline(); assert s.S[0, 1] > s.sh.yf + .02 and s.S[-1, 1] < s.sh.yr - .02, "cyf / cyr must lie inside of the outline of the middle panels"

    # ------------------------------------------------------------ helpers
    def ridge(s, y, deg):
        """half width at which the cross-section at y has turned by deg from the vertical (outer edge of screens and roof)"""
        y = np.atleast_1d(y); x = np.linspace(.12, s.sp.get("xmax", .9), 90); U = np.stack(np.broadcast_arrays(x[None], y[:, None]), -1); P = s.sh.pos("t", U); N = s.sh.nrm(P).reshape(len(y), len(x), 3); a = np.degrees(np.arctan2(N[..., 0], N[..., 2])); d = np.interp(y, *zip(*sorted(deg))) if np.ndim(deg) else np.full(len(y), deg); out = []
        for i in range(len(y)): k = np.nonzero(a[i] > d[i])[0]; j = k[0] if len(k) else len(x) - 1; out.append(x[j] if j == 0 else np.interp(d[i], [a[i, j - 1], a[i, j]], [x[j - 1], x[j]]))
        return np.array(out)
    def above(s, p, deg=42):
        """moves points of the outline towards the middle of the car until they lie on the upper side and not on the front or rear face"""
        p = np.array(p, float); d = np.sign(p[:, 1] - (s.sh.yf + s.sh.yr) / 2); p0 = p.copy(); u = np.r_[0, np.cumsum(np.linalg.norm(np.diff(p, axis=0), axis=1))]
        for _ in range(70):
            n = s.sh.nrm(s.sh.pos("t", p)); q = s.sh.nrm(s.sh.pos("t", p - np.c_[np.zeros(len(p)), d] * .006)); bad = np.minimum(n[:, 2], q[:, 2] + .1) < cos(rad(deg))
            if not bad.any(): break
            p[bad, 1] -= d[bad] * .003
        m = np.abs(p[:, 1] - p0[:, 1]); return np.c_[p0[:, 0], p0[:, 1] - d * (m * np.exp(-((u[:, None] - u) / .25) ** 2)).max(1)]      # the neighbours follow, so that the line keeps its sweep
    def outline(s):
        """edge between the middle panels (bonnet, screens, roof, boot lid) and the sides, seen from above, from the front to the rear"""
        sp = s.sp; ya, yb = sp["ridge"]; y = np.linspace(ya, yb, 26); x = s.ridge(y, sp.get("ridge_deg", 32)); x = np.convolve(np.r_[2 * x[0] - x[3:0:-1], x, 2 * x[-1] - x[-2:-5:-1]], np.array([1, 3, 6, 7, 6, 3, 1]) / 27, "valid"); m = np.stack([CubicSpline(y[::-1], x[::-1])(np.linspace(ya, yb, 126)), np.linspace(ya, yb, 126)], 1); f, r = s.above(sp["lid_f"]), s.above(sp["lid_r"])
        A = flow(np.concatenate([f, m[2:3]]), sp.get("lid_rad", .07), wide=(60, 95)); B = flow(np.concatenate([m[-3:-2], r]), sp.get("lid_rad_r", sp.get("lid_rad", .07)), wide=(50, 90)); A, B = soften(A)[:-1], soften(B[::-1])[::-1][1:]; q = np.concatenate([A, m[2:-2], B]); d = np.linalg.norm(np.diff(q, axis=0), axis=1); q = np.array(LineString(q[np.r_[True, d > .002]]).segmentize(.03).coords)
        for _ in range(9):                                          # the line is used in both charts: points close enough together that both chords are the same
            P = s.sh.pos("t", q); W = np.stack([s.sh.of(P), P[:, 2]], 1); m = (q[1:] + q[:-1]) / 2; bad = np.nonzero(np.linalg.norm(s.sh.pos("w", (W[1:] + W[:-1]) / 2) - s.sh.pos("t", m), axis=1) > 3e-4)[0]
            if not len(bad): break
            q = np.insert(q, bad + 1, m[bad], axis=0)
        return q
    def _t(s, val, z, k, lo, hi):
        t = np.linspace(lo, hi, 60); z = np.asarray(z, float); val = np.asarray(val, float); o = np.empty(len(z)); U = np.stack(np.broadcast_arrays(t[None], z[:, None]), -1); P = s.sh.pos("w", U).reshape(len(z), len(t), 3)[..., k]
        for i in range(len(z)): p = P[i]; o[i] = np.interp(val[i], p, t) if p[-1] > p[0] else np.interp(val[i], p[::-1], t[::-1])
        return o
    def side(s, pts):
        """(y, z) in the side view -> chart"""
        p = np.asarray(pts, float).reshape(-1, 2); t = s.sh.ts(p[:, 0]); f = p[:, 0] > s.sh.yf; r = p[:, 0] < s.sh.yr
        if f.any(): t[f] = s._t(p[f, 0], p[f, 1], 1, s.sh.t1 * .5, s.sh.t2)
        if r.any(): t[r] = s._t(p[r, 0], p[r, 1], 1, s.sh.t3, s.sh.t4 + s.sh.xc * .5)
        return np.stack([t, p[:, 1]], 1)
    def front(s, pts):
        """(x, z) seen on the front -> chart"""
        p = np.asarray(pts, float).reshape(-1, 2); t = p[:, 0].copy(); c = p[:, 0] > s.sh.xc
        if c.any(): t[c] = s._t(p[c, 0], p[c, 1], 0, s.sh.t1, s.sh.t2)
        return np.stack([t, p[:, 1]], 1)
    def rear(s, pts):
        p = np.asarray(pts, float).reshape(-1, 2); t = s.sh.t5 - p[:, 0]; c = p[:, 0] > s.sh.xc
        if c.any(): t[c] = s._t(p[c, 0], p[c, 1], 0, s.sh.t3, s.sh.t4)
        return np.stack([t, p[:, 1]], 1)
    def chart(s, pts):
        """points marked by their view: ('s', y, z), ('f', x, z), ('r', x, z), or ('F', x), ('R', x) = on the outline of the middle panels in front or at the rear"""
        return np.concatenate([s.edge(*p) if p[0] in "FR" else dict(s=s.side, f=s.front, r=s.rear)[p[0]]([p[1:]]) for p in pts])
    def edge(s, end, x, up=-.0015):
        Sw, Sp = s.seam(); Sw, Sp = (Sw, Sp) if end == "F" else (Sw[::-1], Sp[::-1]); n = int(np.argmax(np.diff(Sp[:, 0]) <= 0)) + 1; return np.array([[np.interp(x, Sp[:n, 0], Sw[:n, 0]), np.interp(x, Sp[:n, 0], Sw[:n, 1]) + up]])
    def poly(s, pts, r=.0, seg=3):
        q = s.chart(pts) if isinstance(pts[0][0], str) else np.asarray(pts, float); n = len(q)
        if not np.ndim(r) and r <= 0: return Polygon(q).buffer(0)
        if seg < 2: return Polygon(fillet(q, r, seg, True)).buffer(0)
        for m, half in ((0., sbox(0, -1, s.sh.t5 / 2, 9)), (s.sh.t5, sbox(s.sh.t5 / 2, -1, s.sh.t5, 9))):         # an outline that crosses the middle of the car is continued on the other side and cut there: no corner in the middle
            i = np.nonzero(np.abs(q[:, 0] - m) < 1e-4)[0]
            if len(i) == 2 and n > 3 and i[1] - i[0] in (1, n - 1):
                o = np.roll(np.arange(n), -i[1] if i[1] - i[0] == 1 else 0); q = q[o]; q[[0, -1], 0] = m; R = (np.full(n, r) if np.ndim(r) == 0 else np.asarray(r, float))[o]; return Polygon(flow(np.concatenate([q, q[-2:0:-1] * (-1, 1) + (2 * m, 0)]), np.r_[R, R[-2:0:-1]], True)).buffer(0).intersection(half)
        return Polygon(flow(q, r, True)).buffer(0)
    def seam(s): P = s.sh.pos("t", s.S); return np.stack([s.sh.of(P), P[:, 2]], 1), P

    # ------------------------------------------------------------ building
    def build(s, k):
        s.fine = k.L == 0
        k.alias = {"car_paint": s.sp["paint"]} if s.sp.get("paint") else {}; sp, sh = s.sp, s.sh; L = k.L; q = k.q; T = dict(h=q(.04, .11, .3), tol=q(.00025, .0045, .032), ang=q(11, 17, 62), lmax=q(.34, .6, 2.4), bend=q(5, None)); s.T_ = T; gap = sp.get("gap", .0045); lip = q((.0022, .010), None, None); s.gap = gap; line = s.S; Sw, Sp = s.seam(); zmax = float(Sp[:, 2].max()) + .02
        zl = lambda t: np.interp(t, *zip(*sp["bottom"])) if "bottom" in sp else None
        # mesh lines: between the lower edge, the two lines of the flank, the waist and the outline of the middle panels
        yt = lambda t: np.interp(t, [sh.t2, sh.t3], [sh.yf, sh.yr]); o = np.argsort(Sw[:, 0]); zs = lambda t: np.interp(t, Sw[o, 0], Sw[o, 1]); F_ = sorted([curve(f["line"], .08) for f in sp.get("feat", []) if f.get("on", "s") == "s"][:2], key=lambda f: float(f(0))); dl = np.array(sp["dlo"]); i = np.argsort(dl[:, 0]); belt = lambda t: np.interp(yt(t), *zip(*sp["belt"])) if "belt" in sp else np.full(np.shape(t), dl[:, 1].min() + .012); ends = {}
        for e, D in (("f", sh.t1), ("r", sh.t4)):                   # crease lines of front and rear: z of the line by t
            L_ = [curve(f["line"], .08) for f in sp.get("feat", []) if f.get("on") == e][:1]; Z = [d["z"][1] for d in sp.get("pads", []) if d["on"] == e and d["a"][1] > .6][:1]; tt = np.linspace(0, sh.t2, 30) if e == "f" else np.linspace(sh.t3, sh.t5, 30); up = None
            if L_:
                z = np.full(30, float(L_[0](.5)))
                for _ in range(3): z = L_[0](sh.pos("w", np.stack([tt, z], 1))[:, 0])
                up = (tt, z)
            ends[e] = (None if not Z else ((tt[0], tt[-1]), (Z[0], Z[0])), up)
        g0 = lambda t: s.low(t) - .012; gt = lambda t: zs(t) + .012; gs = [g0]
        def crease(i, f):
            def z(t):
                v = f(yt(t)); a, b = ends["f"][i], ends["r"][i]; stp = lambda a, b, x: (lambda q: q * q * (3 - 2 * q))(np.clip((x - a) / (b - a), 0, 1))
                if a: v = lerp(np.interp(t, *a), v, stp(sh.t1 + .55 * (sh.t2 - sh.t1), sh.t2 + .2, t))
                return lerp(v, np.interp(t, *b), stp(sh.t3 - .2, sh.t3 + .45 * (sh.t4 - sh.t3), t)) if b else v
            return z
        for i, f in enumerate(F_): gs.append((lambda f, p: lambda t: np.clip(f(t), p(t) + .04, lerp(p(t), gt(t), .68)))(crease(i, f), gs[-1]))
        if L == 0 and len(F_) == 2: w = .0115; gs[2:] = [(lambda t, g=gs[2], p=gs[1]: np.maximum(g(t) - w, p(t) + .012)), (lambda t, g=gs[2], p=gs[1]: np.maximum(g(t), p(t) + .02)), (lambda t, g=gs[2], p=gs[1]: np.maximum(g(t) + w, p(t) + .03))]      # both feet of the sharp crease are mesh lines, too
        gb = (lambda p: lambda t: np.minimum(np.maximum(belt(t), p(t) + .02), lerp(p(t), gt(t), .55)))(gs[-1]); gs = gs + [gb, gt] if L < 2 else [gs[0], gs[-1], gt]
        n_ = sp.get("net", 1.0); n_ = (n_ if L == 0 else 1.0) if np.ndim(n_) == 0 else n_[L]; n_ *= 1.55 if L == 1 else 1; PW = Lattice(sh, "w", 0, sh.t5, gs, *q((.0018 * n_, 1.7 * n_, (.40, .20), (.030, .016), .82), (.009 * n_, 8 * n_, (.8, .4), (.09, .05), .75), (.07 * n_, 40 * n_, (2.4, 1.2), (.32 * n_, .22 * n_), .6))); so = np.argsort(s.S[:, 1]); xs = lambda y: np.interp(y, s.S[so, 1], np.maximum(s.S[so, 0], .05)) + .012; PT = Lattice(sh, "t", float(s.S[:, 1].min()) - .012, float(s.S[:, 1].max()) + .012, [lambda y: np.zeros(np.shape(y)), xs], *q((.0018 * n_, 1.7 * n_, (.36, .24), (.032, .020), .80), (.009 * n_, 8 * n_, (.8, .5), (.09, .06), .75), (.07 * n_, 40 * n_, (2.4, 1.2), (.32 * n_, .26 * n_), .6)))
        s.PI = Lattice(sh, "w", 0, sh.t5, gs, *q((.010, 16, (.9, .5), (.10, .07), .78), (.016, 24, (1.3, .7), (.15, .11), .75))) if L < 2 else None      # coarse nets for the inside of the doors and for dull plastic
        PM = Lattice(sh, "w", 0, sh.t5, gs, .003, 4, (.7, .34), (.055, .035), .78) if L == 0 else PW
        if L == 0:
            PW.arcs([(sh.ts(ya), s.R) for ya in s.ax], s.arc)
            for n in (PW, PT, PM): n.bend, n.edge = 5, T["tol"]        # outlines: pieces that turn by 5 degrees at most
        if L == 1:                                                  # the finest model on phones
            for n in (PW, PT): n.bend, n.edge, n.fine, n.dull = 17, .0030, sp.get("fine1", (12, .065, 2, .016)), sp.get("dull", 1.25 * s.R)
        if L == 0:
            PM.bend, PM.edge = 7, .0005
            PW.fine = PT.fine = sp.get("fine", (2.3, .009, 7, .0026, .007, .12)); PW.dull = sp.get("dull", 1.25 * s.R)
            for d in sp.get("pads", []): a0, a1 = d["a"]; z0, z1 = d["z"]; e, ez = d["e"] if np.ndim(d.get("e", .01)) else (d.get("e", .01),) * 2; x = dict(f=(a0 - e, a1 + e), r=(sh.t5 - a1 - e, sh.t5 - a0 + e), s=(float(sh.ts(a1)) - e, float(sh.ts(a0)) + e))[d["on"]]; PW.calm += ((x[0], z0 - ez, x[1], z1 + ez),)
        s.GW, s.GT = copy.copy(PW), copy.copy(PT)
        if L == 0: s.GW.fine = s.GT.fine = (5.0, .035, 2, .005)
        if L == 1: s.GW.fine = s.GT.fine = None
        # ---- flank ring: sides, front and rear below and outside of the outline
        low = [(t, z) for t, z in s.lower()]; ring = np.concatenate([np.array(low), Sw[::-1]]); W = Polygon(ring).buffer(0); W0 = W
        for ya in s.ax: W = W.difference(s.arch(ya, s.arc))
        dlo = Polygon(s.side(flow(sp["dlo"], sp.get("dlo_r", .03), True) if L < 2 else fillet(sp["dlo"], sp.get("dlo_r", .03), 1, True))).buffer(0); dlo = dlo.intersection(W0.buffer(-sp.get("pillar", .012))).buffer(-.015).buffer(.015, quad_segs=q(12, 2, 1)); s.dlo = dlo; holes = [dlo]; s.items = []
        lamp = {n: s.poly(v["at"], v.get("r", .015), q(3, 2, 1)) for n, v in sp["lamps"].items() if L < 2 or v["kind"] != "plain"}; s.lamp = lamp; holes += list(lamp.values()); s.back = {n: s.poly(v["at"], v.get("r", .03), q(4, 2, 1)) for n, v in sp.get("panes", {}).items()}; holes += list(s.back.values()); cut = {n: s.poly(v["at"], v.get("r", .02), q(3, 2, 1)) for n, v in sp.get("open", {}).items() if (L == 0 or v.get("kind") != "plate") and (L < 2 or n == "grille")}; holes += list(cut.values()); trim = {n: s.poly(v["at"], v.get("r", .0), 2) if "at" in v else s.trimpoly(v, W0) for n, v in sp.get("trim", {}).items() if L < 2 or not v.get("fine")}
        body = W.difference(unary_union(holes)); tr = unary_union([g for g in trim.values()]) if trim else None
        cuts = [s.chart(c) if isinstance(c[0][0], str) else s.side(c) for c in sp.get("cuts", [])]; cuts = [flow(c, sp.get("cut_r", .05)) for c in cuts]; inside = s.full(W0, .001).difference(unary_union([dlo, *(g.buffer(-.0005) for g in (*lamp.values(), *s.back.values()))])); cuts = [max(polys_l(LineString(c).intersection(inside)), key=lambda l: l.length) for c in cuts]; cuts = s.cuts = [np.array(c.coords) for c in cuts]                # joints end at the edge of the flank
        if tr is not None: body = body.difference(tr.buffer(-.0005))
        seam_open = lambda m: np.min([np.abs(np.hypot(m[:, 0] - sh.ts(ya), m[:, 1] - s.R) - s.arc) for ya in s.ax], 0) > .004        # only the wheel arches show a rim
        shut = unary_union([dlo.buffer(.004), *(g.buffer(.0005) for g in (*lamp.values(), *s.back.values(), *cut.values()))])
        with k.both():
            if L == 0: body = body.difference(unary_union([LineString(c).buffer(gap / 2, cap_style="flat", join_style="round", quad_segs=4) for c in cuts])) if cuts else body
            sh.skin(k, "w", body, "car_paint", PW, lip=lip, open_=seam_open, **T)
            if tr is not None:
                for n, g in trim.items():                           # lies on the paint: baked shade of its rim would show as blotches round it
                    v = sp["trim"][n]
                    with k.ghost(): sh.skin(k, "w", g.intersection(W).difference(unary_union(holes)), v.get("m", "car_trim"), PM if v.get("m", "car_trim") in ("car_trim", "veh_alloy") else PW, off=v.get("off", .002), lip=q((.0025, .008), None, None) if v.get("w") else None, **T)
            for c in cuts:
                if L == 0: sh.skin(k, "w", LineString(c).simplify(.001).buffer(gap / 2 + .009, cap_style="flat", join_style="mitre").difference(shut), "veh_gap", None, off=-.0036, h=.010, tol=.0012, lmax=.45, ang=16)
                elif L == 1: sh.strip(k, "w", c, gap + .002, "veh_gap", .0065, h=.012, tol=.0025, lmax=.7)          # clear of the coarse skin, which stands up to 4 mm out in the hollows
            s.centre(k, PT, line); s.windows(k, PW); s.panes(k, PW); s.openings(k, PW, cut)
            if L == 1:
                with k.ghost(), k.ao(.9): s.lamps(k, PW)            # flat layers there: no shade from one on the other
            else: s.lamps(k, PW)
            if L < 2: s.wells(k)
        if sp.get("wheels", True): s.wheels(k)
        s.under(k)
        if L < 2: s.cabin(k); s.extras(k)
        else: [f(s, k) for f in sp.get("more", ())]
        return s

    def lower(s):
        """lower edge of the flank in the chart"""
        t = np.linspace(0, s.sh.t5, 60); return [(a, float(z)) for a, z in zip(t, s.low(t))]
    def low(s, t):
        y = np.interp(t, [0, s.sh.t1, s.sh.t2, s.sh.t3, s.sh.t4, s.sh.t5], [s.sh.yf + .4, s.sh.yf + .3, s.sh.yf, s.sh.yr, s.sh.yr - .3, s.sh.yr - .4]); return s.zb(y) + s.sp.get("rb", .03) * .35
    def arch(s, ya, r, down=True):
        a = np.linspace(-.22, pi + .22, 120); p = np.stack([s.sh.ts(ya) + r * np.cos(a), s.R + r * np.sin(a)], 1); p = np.concatenate([p, [(p[-1, 0] + .01, -.1), (p[0, 0] - .01, -.1)]]); return Polygon(p)
    def trimpoly(s, v, W):
        """arch and sill mouldings"""
        g = []; w = v["w"]
        for ya in s.ax: g.append(s.arch(ya, s.arc + w).intersection(sbox(-1, v.get("z0", 0), 20, 5)))
        if v.get("sill"): g.append(sbox(s.sh.ts(s.yf), -1, s.sh.ts(s.yr), v["sill"]))
        if v.get("bumper"): f, r = v["bumper"]; g += [sbox(-1, -1, s.sh.ts(s.yf), f), sbox(s.sh.ts(s.yr), -1, 20, r)]
        return unary_union(g).intersection(W).buffer(.02).buffer(-.02).intersection(W)

    def centre(s, k, PT, line):
        """bonnet, scuttle, windscreen, roof, rear window, boot lid"""
        sp, sh, q, L, T = s.sp, s.sh, k.q, k.L, s.T_; g = s.gap; O = Polygon(np.concatenate([line, [(0, line[-1, 1]), (0, line[0, 1])]])).buffer(0); O = O.buffer(-g if L < 2 else 0, join_style="mitre"); O = unary_union([O, O.intersection(sbox(0, -9, .3, 9)).buffer(0)]).union(sbox(0, line[-1, 1] + g, .02, line[0, 1] - g)); op = lambda m: m[:, 0] < 1e-4
        band = lambda f, y0, y1: O.intersection(Polygon([(0, f(0, y0)), *[(x, f(x, y0)) for x in np.linspace(.05, 1.1, 12)], *[(x, f(x, y1)) for x in np.linspace(1.1, .05, 12)], (0, f(0, y1))]).buffer(0))
        fw = lambda x, y: y - x * x * sp.get("wrap_line", .30); fr = lambda x, y: y + x * x * sp.get("wrap_line_r", .22); flat = lambda x, y: y - x * x * sp.get("roof_line", .10); yh, yc, yw, yt = sp["hood_y"], sp["scuttle_y"], sp["wind_y"], sp.get("roof_y", -9)
        paint = [band(fw, 9, yh)]; seal = []; glass = [band(fw, yc, yw)]; roof = [flat, yw, yt]
        rf = O.intersection(Polygon([(0, fw(0, yw)), *[(x, fw(x, yw)) for x in np.linspace(.05, 1.1, 12)], *[(x, fr(x, yt)) for x in np.linspace(1.1, .05, 12)], (0, yt)]).buffer(0))
        sh.skin(k, "t", paint[0], "car_paint", PT, **T); sh.skin(k, "t", band(fw, yh - g, yc + .002), "car_trim", s.GT, off=-.006, **T)
        rf2 = rf
        if sp.get("sunroof") and L < 2: a, b, c = sp["sunroof"]; so = Polygon(rrect(2 * c, a - b, .06, q(12, 1), (0, (a + b) / 2))).intersection(sbox(0, -9, 9, 9)); rf2 = rf.difference(so); sh.skin(k, "t", so.buffer(-.003).union(so.intersection(sbox(0, b + .003, .1, a - .003))), "veh_glass_far", s.GT, off=-.001, lip=q((.002, .008), None), open_=op, **T)
        sh.skin(k, "t", rf2, "car_paint", PT, **T)
        if "deck_y" in sp:
            yb = sp["deck_y"]; glass.append(O.intersection(Polygon([(0, yt), *[(x, fr(x, yt)) for x in np.linspace(.05, 1.1, 12)], *[(x, fr(x, yb)) for x in np.linspace(1.1, .05, 12)], (0, yb)]).buffer(0))); lid = O.intersection(Polygon([(0, yb), *[(x, fr(x, yb)) for x in np.linspace(.05, 1.1, 12)], (1.1, -9), (0, -9)]).buffer(0)); hole = sp.get("bed"); sh.skin(k, "t", lid if hole is None else lid.difference(Polygon(rrect(2 * hole[2], hole[0] - hole[1], .03, 2, (0, (hole[0] + hole[1]) / 2)))), "car_paint", PT, **T)
        s.ceil = unary_union([rf, *glass]).buffer(.004).intersection(O)              # roof and frames of the screens: get an inside in cabin()
        for i, p in enumerate(glass):
            if L > 1: sh.skin(k, "t", p, "veh_glass_far", PT, off=-.003, **T); continue
            inner = p.buffer(-.006).union(p.intersection(sbox(0, p.bounds[1] + .006, .02, p.bounds[3] - .006))); b = sp.get("frit", .035); day = inner.buffer(-b).union(inner.intersection(sbox(0, inner.bounds[1] + b * 1.6, .06, inner.bounds[3] - b)))
            s.ceil = s.ceil.difference(day); sh.skin(k, "t", p.difference(inner), "veh_seal", s.GT, off=-.004, **T); sh.skin(k, "t", inner.difference(day), "veh_gloss_black", None if L else s.GT, off=-.004, **T); sh.skin(k, "t", day, "glass_car", s.GT, off=-.0045, **T)
        # what shows in the joints
        if L < 2: sh.strip(k, "t", line, q(.024, .011), "veh_gap", q(-.0036, .0035), tol=q(.0012, .002), lmax=.45)
        if L == 0: sh.strip(k, "t", [(0, yh), *[(x, fw(x, yh)) for x in np.linspace(.05, .95, 10) if x < np.interp(yh, line[::-1, 1], line[::-1, 0]) - .01]], .03, "veh_gap", -.009)
        s.fw, s.fr = fw, fr

    def windows(s, k, PW):
        sp, sh, q, L, T = s.sp, s.sh, k.q, k.L, s.T_; dlo = s.dlo
        if L > 1:
            sh.skin(k, "w", dlo, "veh_glass_far", PW, off=-.003, **T); return
        bars = [Polygon(s.side([(a0, .3), (b0, .3), (b1, 2.6), (a1, 2.6)])) for a0, b0, a1, b1 in sp["posts"]]; B = unary_union(bars); inner = dlo.buffer(-.016); f = sp.get("frame")
        sh.skin(k, "w", dlo.difference(inner), f or "veh_seal", s.GW, off=-.002 if not f else .0015, lip=(.002, .006) if L == 0 else None, **T); post = inner.intersection(B); sh.skin(k, "w", post, "veh_gloss_black", None, off=-.003, **T); sh.skin(k, "w", inner.difference(B), "glass_car", None if L else s.GW, off=-.006, **T)
        for g in polys(inner.difference(B)):
            if L == 0: sh.skin(k, "w", g.difference(g.buffer(-.009)), "veh_seal", None, off=-.0045, **T)
        for y in sp.get("post_gap", ()): sh.strip(k, "w", s.side([(y[0], y[1]), (y[2], y[3])]), .006, "veh_gap", -.0022)
        # dark inside of the doors and pillars, seen through the other windows
        lin = sp.get("liner", sp["cab"][1]); t0, te = float(sh.ts(sp["cab"][0])), sh.t5 if lin == "end" else float(sh.ts(lin)); W = Polygon(np.concatenate([[(t0, sp["cab"][2]), (te, sp["cab"][2])], [p for p in s.seam()[0][::-1] if t0 < p[0] < te + 1e-6]])).buffer(0)
        s.liner(k, W, [*polys(inner.difference(B)), *(s.day(n, g)[1] for n, g in s.back.items() if not sp["panes"][n].get("blind"))], s.PI)

    def liner(s, k, W, holes, net=None, depth=.045):
        """inside of doors and pillars: without it one looks through the unseen backs of the panels at the street; short walls lead from it to the panes"""
        with k.ao(.5):
            s.sh.skin(k, "w", W.difference(unary_union(holes)) if holes else W, "veh_cabin", net, off=-depth, flip=True, h=k.q(.10, .16), tol=k.q(.004, .020), ang=k.q(25, 80), lmax=k.q(.5, 1.4))
            if k.L == 0:
                for g in holes:
                    if g.difference(W).area < 2e-4: s.recess(k, "veh_cabin", g, [(0, .004), (0, depth + .002)], .16, .004)

    def full(s, p, a):
        """polygon made smaller by a, but not at the middle of the car"""
        t5 = s.sh.t5; x0, z0, x1, z1 = p.bounds; q = p.buffer(-a)
        if x1 > t5 - 1e-3: q = q.union(p.intersection(sbox(t5 - a * 1.6, z0 + a, t5, z1 - a)))
        return q.union(p.intersection(sbox(0, z0 + a, a * 1.6, z1 - a))) if x0 < 1e-3 else q
    def day(s, n, g): i = s.full(g, .006) if s.fine else g; return i, s.full(i, s.sp["panes"][n].get("frit", .028))

    def panes(s, k, PW):
        """single panes in the shell: rear window of a tailgate, side windows of a bus"""
        sh, L, T, q = s.sh, k.L, s.T_, k.q; end = lambda m: (m[:, 0] > sh.t5 - 1e-4) | (m[:, 0] < 1e-4)
        for n, g in s.back.items():
            v = s.sp["panes"][n]
            if L > 1: sh.skin(k, "w", g, v.get("m", "veh_glass_far"), None, off=-.003, open_=end, **T); continue
            i, d = s.day(n, g); F = {**T, "bend": q(9, None), "tol": q(.0006, .0045)}; sh.skin(k, "w", g.difference(i), "veh_seal", None, off=-.003, **F); sh.skin(k, "w", i.difference(d), "veh_gloss_black", None, off=-.003, **F); sh.skin(k, "w", d, "veh_glass_far" if v.get("blind") else "glass_car", None if L else s.GW, off=-.0035, **T)

    def lamps(s, k, PW):
        sp, sh, q, L, T = s.sp, s.sh, k.q, k.L, s.T_
        for n, v in sp["lamps"].items():
            if n not in s.lamp: continue
            g = s.lamp[n]; kind = v["kind"]
            if L > 1: sh.skin(k, "w", g, {"head": "headlight", "tail": "taillight"}.get(kind, v.get("m", "veh_red")), None, off=-.002, **T); continue
            if kind == "plain": sh.skin(k, "w", g, v.get("m", "veh_red"), None, off=-.002, lip=q((.002, .006), None), **T); continue
            d = v.get("depth", .05); P0 = sh.on("w", np.array(g.exterior.coords)[:-1]); c = np.array(g.centroid.coords[0]); C, Nc = (a[0] for a in sh.eval("w", [c]))
            if kind == "head":
                if L == 0:
                    d = v.get("depth", .066)
                    with k.ao(.42): s.bowl(k, g, d, v.get("m", "car_trim"))
                    sh.skin(k, "w", g.buffer(-.0015), "veh_lens", s.GW, off=-.0015, lip=(.002, .006), **T)
                    for u in v["bulbs"]: p, nn = (a[0] for a in sh.eval("w", s.chart([u[0]]))); projector(k, p - nn * .012 - np.array((0, .010, 0)), (.10, 1, -.02), u[1], "headlight" if len(u) < 3 else u[2], square=v.get("square", 2.0), ring=v.get("ring", "chrome"))
                    for w in v.get("drl", ()): P, N = s.guide(w["at"], .02, g=g); r = w.get("r", .006); k.sweep(P - N * .012, [(-r * 1.25, -.008), (-r * .9, .001), (-r * .35, .0042), (r * .35, .0042), (r * .9, .001), (r * 1.25, -.008)], "veh_drl", shut=False, up=N, scale=np.linspace(1, w.get("end", .7), len(P)), angle=60, tint=(.66, .69, .72))
                    for w in v.get("fins", ()): P, N = s.guide(w["at"], .02, g=g); h = w.get("w", .012) / 2; k.sweep(P - N * .022, [(-h, -.010), (h, -.010), (h, .006), (-h, .006)], w.get("m", "veh_chrome_soft"), up=N)
                else:
                    d = v.get("depth", .060)
                    with k.ao(.45): s.recess(k, "car_trim", g, [(.001, .002), (.009, d)], .10, .0035); sh.skin(k, "w", g.buffer(-.007), "car_trim", None, off=-d, **T)
                    for u in v["bulbs"]: p, nn = (a[0] for a in sh.eval("w", s.chart([u[0]]))); projector(k, p - nn * .012 - np.array((0, .010, 0)), (.10, 1, -.02), u[1], "headlight" if len(u) < 3 else u[2], square=v.get("square", 2.0), ring=v.get("ring", "chrome"))
                    for w in v.get("drl", ()): c = s.chart(w["at"]); sh.strip(k, "w", flow(c, .02) if len(c) > 2 else c, w.get("r", .006) * 2.0, "veh_drl", -.008, h=.015, tol=.003, tint=(.70, .73, .76))
                    sh.skin(k, "w", g, "veh_lens", s.GW, off=-.0015, **T)
            if kind == "tail":
                li = v.get("light", ())
                if L == 0:
                    d = v.get("depth", .036)
                    with k.ao(.6): s.bowl(k, g, d, "veh_tail")
                    with k.ao(.8): s.flutes(k, g.buffer(-.012), d - .001, "veh_tail", .012, .0028)
                    own = [(s.poly(w, .006).intersection(g.buffer(-.004)), m, t_) for n_, m, t_ in (("white", "veh_white_lens", (1, 1, 1)), ("amber", "veh_amber", (1, 1, 1))) for w in v.get(n_, ())]
                    sh.skin(k, "w", g.buffer(-.0015).difference(unary_union([o[0] for o in own])) if own else g.buffer(-.0015), "veh_lens_red", s.GW, off=-.0015, lip=(.002, .006), **T)
                    for o, m, t_ in own:
                        with k.ao(.8): s.recess(k, "veh_chrome_soft", o, [(0, .0012), (.0012, .004), (.004, .020)]); s.flutes(k, o.buffer(-.003), .019, m, .0065, .0012, t_)
                        sh.skin(k, "w", o.buffer(-.0008), "veh_lens", None, off=-.0012, **T)
                    for w in li:
                        if w["w"] > .04:                            # broad light panel: follows the bend of the cover
                            e = LineString(s.chart(w["at"])).buffer(w["w"] / 2, cap_style="flat").intersection(g.buffer(-.011)); e = e.buffer(-.012).buffer(.012, quad_segs=3)
                            with k.ao(.8): sh.skin(k, "w", e.buffer(.005, quad_segs=3), "veh_chrome_soft", None, off=-.017, lip=(.002, .012), tint=(.75, .75, .77), **T)
                            with k.ao(.95): sh.skin(k, "w", e, "veh_tail_guide", None, off=-.009, lip=(.004, .006), **T)
                            continue
                        P, N = s.guide(w["at"], .025, g=g, clear=.004 + w["w"] / 2); h = w["w"] / 2; b = max(h * .24, .0028)
                        with k.ao(.8): k.sweep(P - N * .016, [(-h - b, -.014), (-h - b, .001), (-h, .005), (h, .005), (h + b, .001), (h + b, -.014)], "veh_chrome_soft", shut=False, up=N, angle=30, tint=(.75, .75, .77))                         # bright trough that carries the light guide
                        k.sweep(P - N * .011, [(-h, -.003), (-h * .8, .0035), (-h * .3, .0058), (h * .3, .0058), (h * .8, .0035), (h, -.003)], "veh_tail_guide", shut=False, up=N, angle=60)
                else:
                    with k.ao(.7): s.recess(k, "veh_tail", g, [(.001, .002), (.008, .030)], .10, .0035); sh.skin(k, "w", g.buffer(-.006), "veh_tail", None, off=-.030, **T)
                    for w in li:                                    # the coarse cover cuts the bends by up to 12 mm: light guides behind it would come through in white. Here they lie on top, in the red they have through the cover
                        c = s.chart(w["at"]); c = flow(c, .025) if len(c) > 2 else c; t = unit(np.gradient(c, axis=0)); o = np.stack([-t[:, 1], t[:, 0]], 1) * w["w"] / 4; wide = w["w"] > .04
                        for e in (c - o, c + o) if wide else (c,): sh.strip(k, "w", e, w["w"] / (2 if wide else 1), "veh_tail_guide", .003, h=.015, tol=.0015, tint=(.70, .045, .035))
                    sh.skin(k, "w", g, "veh_lens_red", s.GW, off=-.0015, **T)
                    for w in v.get("white", ()): sh.skin(k, "w", s.poly(w, .006).intersection(g), "veh_white_lens", s.GW, off=.003, **T)
                    for w in v.get("amber", ()): sh.skin(k, "w", s.poly(w, .006).intersection(g), "veh_amber", s.GW, off=.003, **T)
    def flutes(s, k, g, depth, m, pitch=.016, h=.0045, tint=None):
        """upright ribs of a reflector in the chart polygon g, `depth` below the skin"""
        for g in polys(g):
            x0, _, x1, _ = g.bounds; n = max(3, int((x1 - x0) / pitch) * 2 + 1); L = []
            for i, x in enumerate(np.linspace(x0 + 1e-3, x1 - 1e-3, n)):
                l = max(polys_l(g.intersection(LineString([(x, -1), (x, 9)]))), key=lambda e: e.length); z = [c[1] for c in l.coords]; P, N = s.sh.eval("w", [(x, min(z)), (x, max(z))]); L.append(P - N * (depth - (i % 2) * h))
            L = np.array(L); f = np.cross(L[1, 0] - L[0, 0], L[0, 1] - L[0, 0]) @ s.sh.nrm(L[:1, 0])[0] < 0; k.grid(L, m, flip=bool(f), angle=80, tint=tint)
    def guide(s, at, r, step=.028, g=None, clear=.006):
        """line in a lamp: points of the skin and their normals, close enough together for a smooth rod; it ends where it comes too close to the edge of the lamp g"""
        c = s.chart(at); c = flow(c, r) if len(c) > 2 else c; q = np.array(LineString(c).segmentize(.004).coords)
        if g is not None:
            i = shapely.points(q); e = np.where(shapely.contains(g, i), shapely.distance(g.exterior, i), 0); i = np.nonzero(e >= min(clear, .6 * e.max()))[0]; q = q[i[0]:i[-1] + 1]
        P, N = s.sh.eval("w", q); e = np.diff(P, axis=0); l = np.linalg.norm(e, axis=1); u = e / np.maximum(l, 1e-9)[:, None]; w = np.r_[0, np.degrees(np.arccos(np.clip(np.sum(u[1:] * u[:-1], 1), -1, 1)))]; c = np.r_[0, np.cumsum(np.maximum(l / step, np.minimum(w / 7, l / .005)))]; n = max(1, int(np.ceil(c[-1]))); i = np.unique(np.searchsorted(c, np.linspace(0, c[-1], n + 1) - 1e-9)); return P[i], N[i]
    def recess(s, k, m, g, rows, h=.045, tol=.001, floor=None):
        """walls of a recess below the rim of the polygon g (chart): rows = [(distance inwards, depth)] from the outside to the floor; they face the middle of the opening; floor(points, normals) -> depth of the last row. Returns the lower rim"""
        sh = s.sh; r = sh.ring("w", np.array(shapely.geometry.polygon.orient(g, 1).exterior.coords)[:-1], h, tol); n = len(r); c = (r[:, 0] < 1e-4) | (r[:, 0] > sh.t5 - 1e-4); nx, pv = np.roll(r, -1, 0), np.roll(r, 1, 0); a, b = c & np.roll(c, -1), c & np.roll(c, 1); nx[a], pv[b] = pv[a] * (-1, 1) + r[a] * (2, 0), nx[b] * (-1, 1) + r[b] * (2, 0)      # where the rim meets the middle of the car it goes on as its mirror image
        t = nx - pv; e = np.stack([-t[:, 1], t[:, 0]], 1); e /= np.maximum(np.linalg.norm(e, axis=1), 1e-9)[:, None]; P, N = sh.eval("w", r); D = sh.pos("w", r + e * .002) - P; I = unit(D - N * np.sum(D * N, 1)[:, None])
        i = np.arange(n); j = np.roll(i, -1); ok = ~(c[i] & c[j]); i, j = i[ok], j[ok]; R = np.array(rows, float); low = R[-1, 1] if floor is None else floor(P + I * R[-1, 0], N)[:, None]; dep = lambda w: low if w == len(R) - 1 else R[w, 1]
        d = np.diff(R, axis=0); d /= np.linalg.norm(d, axis=1)[:, None]; X, M, F = [], [], []; o = 0
        for q in range(len(d)):                                     # one strip per step; neighbouring strips share the normal when the edge between them is soft
            for w, z in ((q, q - 1), (q + 1, q + 1)):
                v = d[q] + (d[z] if 0 <= z < len(d) and d[q] @ d[z] > .6 else (np.array([1, 0.]) if z < 0 and d[q][0] > .5 else 0)); X.append(P + I * R[w, 0] - N * dep(w)); M.append(unit(I * v[1] + N * v[0]))
            F.append(np.r_[np.c_[i, j, n + j], np.c_[i, n + j, n + i]] + o); o += 2 * n
        X, M, F = np.concatenate(X), np.concatenate(M), np.concatenate(F); f = np.cross(X[F[:, 1]] - X[F[:, 0]], X[F[:, 2]] - X[F[:, 0]]); F = F[:, ::-1] if np.sum(f * M[F[:, 0]]) < 0 else F; k.raw(m, X, M, F); return X[-n:][~(a & b)]
    def bowl(s, k, g, d, m, wall=None):
        """housing of a lamp: rim, walls that lean inwards, floor"""
        s.recess(k, wall or m, g, [(.001, .002), (.004, .012), (.011, d)]); s.sh.skin(k, "w", g.buffer(-.007), m, None, off=-d)
    def openings(s, k, PW, cut):
        """grille and air intakes"""
        sp, sh, q, L, T = s.sp, s.sh, k.q, k.L, s.T_
        for n, g in cut.items():
            v = sp["open"][n]
            if L > 1: sh.skin(k, "w", g, "veh_gap" if v.get("kind") != "plate" else "car_paint", None, off=-.004, **T); continue
            d = v.get("depth", .035); flat = v.get("kind") == "plate"
            if flat:                                                # pressed bed of a number plate: its floor is flat and leans like the plate
                A = sh.pos("w", np.array(g.exterior.coords)[:-1]); xc = 0. if np.abs(A[:, 0]).min() < 1e-3 else (A[:, 0].min() + A[:, 0].max()) / 2; zc = (A[:, 2].min() + A[:, 2].max()) / 2; y0, t = s.rest("r", zc, xc, -d); n = unit(np.array((0, -1, t))); p = np.array((0, -y0 + .001, zc))
                Q = s.recess(k, "car_paint", g, [(0, 0), (.0025, .0008), (.0055, .004), (.0065, d)], floor=lambda X, N: np.maximum(((X - p) @ n) / np.maximum(N @ n, .5), .0055)); lo, hi = Q.min(0), Q.max(0); c = (lo + hi) / 2; e = hi - c; f = 1 - .012 / e[2]; o = np.array((0. if xc == 0 else c[0], np.interp(c[2], Q[np.argsort(Q[:, 2]), 2], Q[np.argsort(Q[:, 2]), 1]), c[2]))
                m = len(Q); i = np.arange(m); j = np.roll(i, -1); V = np.r_[Q, o + (Q - o) * (1 - .012 / (hi[0] - o[0]), f, f)]; F = [(a, b, m + b, m + a) for a, b in zip(i, j)] + [tuple(m + i)]; up = np.cross(V[j[0]] - V[i[0]], V[m + j[0]] - V[i[0]]) @ n
                k.tris("car_paint", V, F if up > 0 else [q[::-1] for q in F], 20); continue
            sh.skin(k, "w", g.buffer(.004) if L == 0 else g, v.get("back", "veh_gap"), None, off=-d if L == 0 else -.003, **{**T, "h": .1})
            if L == 0: s.recess(k, v.get("wall", "car_trim"), g, [(0, .001), (.002, .009), (.002, d + .002)])
            x0, z0, x1, z1 = g.bounds
            if v.get("kind") == "slats":
                nz = v.get("n", 6)
                for i in range(1, nz):
                    z = lerp(z0, z1, i / nz)
                    for l in (lambda e: e.geoms if hasattr(e, "geoms") else [e])(LineString([(-1, z), (30, z)]).intersection(g)):
                        if l.length < .03: continue
                        if L == 0: P, N = sh.eval("w", l.segmentize(.14).coords); h = v.get("th", .010) / 2; k.sweep(P - N * v.get("in_", .016), [(-h, -.010), (h, -.010), (h - .002, .007), (-h + .002, .007)], v.get("m", "veh_gloss_black"), up=N, caps=(False, False))
                        else: sh.strip(k, "w", np.array(l.coords), v.get("th", .010) * 1.2, v.get("m", "veh_gloss_black"), .001)
                for x in v.get("bars", ()):
                    if L == 0: P, N = sh.eval("w", s.front([(x, z0 + .004), (x, (z0 + z1) / 2), (x, z1 - .004)])); k.sweep(P - N * (v.get("in_", .016) + .003), [(-.004, -.010), (.004, -.010), (.003, .006), (-.003, .006)], v.get("m", "veh_gloss_black"), up=N, caps=(False, False))
            if v.get("frame"):
                m, w = v["frame"]; r = np.array(shapely.geometry.polygon.orient(g, 1).exterior.coords)[:-1]; mid = r[:, 0] < 1e-4; zm = r[mid, 1]; i0 = int(np.nonzero(mid & ~np.roll(mid, -1))[0][0]) + 1 if x0 < 1e-3 else 0; r = np.roll(r[:, :2], -i0, 0); r = r[r[:, 0] >= 1e-4] if x0 < 1e-3 else r; r = np.r_[[(0, zm[np.argmin(abs(zm - r[0, 1]))])], r, [(0, zm[np.argmin(abs(zm - r[-1, 1]))])]] if x0 < 1e-3 else np.r_[r, r[:1]]
                if L == 0: P, N = sh.eval("w", LineString(r).simplify(.00018).segmentize(.04).coords); k.sweep(P, [(-w / 2, -.006), (-w / 2 * .8, .003), (0, .0055), (w / 2 * .8, .003), (w / 2, -.006)], m, up=N, shut=False, caps=(False, False), angle=50)
                else: sh.strip(k, "w", r, w, m, .0015)

    def wells(s, k):
        """dark wheel houses"""
        for ya in s.ax:
            y, z, X = s.house(ya, s.arc + .012, k.q(37, 7)); X = X - .012; I = np.full(len(y), s.sp.get("well", .52)); c = np.stack([I, y, z], 1)
            with k.ao(.35): k.grid(np.stack([np.stack([X, y, z], 1), c]), "veh_gap", angle=50); k.tris("veh_gap", c, [tuple(range(len(c)))[::-1]])      # matt: the sun must not glance off the lining
    def deck(s, y):
        """height of the floor at y: 30 mm above the lower edge of the skin"""
        return s.low(s.sh.ts(y)) + .030
    def house(s, ya, r, n):
        """section of the lining of a wheel house: a little past the floor, but not below the edge of the skin"""
        a0, a1 = (float(np.arcsin(np.clip((s.R - h + .004) / r, min(.2474, (s.R - h + .030) / r), .75))) for h in (s.deck(ya + v * r) for v in (-1, 1))); a = np.linspace(-a0, pi + a1, n); y, z = ya - r * np.cos(a), s.R + r * np.sin(a); t = s.sh.ts(y)
        return y, z, np.abs(s.sh.pos("w", np.stack([t, np.maximum(z, s.low(t) + .012)], 1))[:, 0])
    def pan(s, k, m, n, well, axles, r):
        """floor: closes the body from below. It lies against the inner side of the skin, 30 mm above its lower edge, so that it does not show from outside and no sun gets past it, and ends at the linings of the wheel houses (radius r)"""
        sh, far = s.sh, k.L > 1; t = np.linspace(0, sh.t5, n); P = sh.pos("w", np.stack([t, s.low(t) + (0 if far else .030)], 1)); P[0, 0] = P[-1, 0] = 0
        c = P if far else np.array(LineString(P).simplify(k.q(.0015, .005)).coords); g = Polygon(np.concatenate([c[:, :2], (c[:, :2] * (-1, 1))[::-1][1:-1]])).buffer(0); g = g if far else g.buffer(-.0015, join_style="mitre", mitre_limit=2)
        for ya in axles:
            y0, y1 = (ya + v * (np.sqrt(r * r - (s.R - s.deck(ya + v * r)) ** 2) - .002) for v in (-1, 1)); g = g.difference(unary_union([sbox(well + .002, y0, 9, y1), sbox(-9, y0, -well - .002, y1)]))
        g = shapely.geometry.polygon.orient(max(polys(g), key=lambda q: q.area), 1); o = np.array(g.exterior.coords)[:-1]; line = LineString(c[:, :2]); u = np.r_[0, np.cumsum(np.linalg.norm(np.diff(c[:, :2], axis=0), axis=1))]
        z = np.full(len(o), float(P[:, 2].min())) if far else np.interp([line.project(shapely.Point(abs(x), y)) for x, y in o], u, c[:, 2]); k.tris(m, np.c_[o, z], _cap(np.c_[o, 0 * z], range(len(o)))[:, ::-1])          # seen from below

    def under(s, k):
        """floor and exhaust"""
        sp, sh = s.sp, s.sh; s.pan(k, "veh_chassis" if k.L < 2 else "car_trim", k.q(104, 56, 9), sp.get("well", .52), s.ax, s.arc + .012)
        if k.L == 0:
            for q in sp.get("exhaust", ()): x, y, z, r = q; k.cyl((x, y + .14, z), (x, y, z), r, "chrome", 14, caps=False); k.cyl((x, y + .12, z), (x, y + .02, z), r - .004, "veh_gap", 14)
    def wheels(s, k):
        sp = s.sp
        for n, x, y in (("fr", 1, s.yf), ("fl", -1, s.yf), ("rr", 1, s.yr), ("rl", -1, s.yr)): wheel(k, n, x * (sp["track"] / 2), y, s.R, sp["tw"], sp["rim"], sp.get("wheel", "five_twin"), m=sp.get("rim_m", "veh_alloy"), seg=sp.get("wheel_seg") if k.L == 0 else None)

    def cabin(s, k):
        sp, sh, L = s.sp, s.sh, k.L; c = sp["seats"]; zf = sp.get("floor", .30); y0, y1 = sp["cab"][0], sp["cab"][1]; w = sp.get("cabw", .66)
        with k.ao(.55):
            k.box((0, (y0 + y1) / 2, zf - .02), (2 * w + .1, y0 - y1, .03), "veh_cabin", 0, 0)
            if sp.get("bulkhead") is not None:                         # wall behind the seats of a van, as wide and high as the body there
                y = sp["bulkhead"]; t = float(sh.ts(y)); Sw = s.seam()[0]; o = np.argsort(Sw[:, 0]); A = sh.pos("w", np.c_[np.full(6, t), np.linspace(zf - .05, float(np.interp(t, Sw[o, 0], Sw[o, 1])) - .004, 6)]); R = np.concatenate([A, sh.pos("t", np.c_[np.linspace(A[-1, 0] - .03, 0, 5), np.full(5, y)])])[:, [0, 2]] - (.012, .012); R = np.r_[R, (R * (-1, 1))[::-1][1:]][::-1]
                k.tris("veh_cabin", np.c_[R[:, 0], np.full(len(R), y), R[:, 1]], [tuple(range(len(R)))])
            # headliner
            with k.both(): sh.skin(k, "t", s.ceil, "veh_headliner", None, off=-.032, flip=True, h=.2, tol=.004, ang=25, lmax=.6)
            if sp.get("liner") == "end" and y1 < s.yr:                 # floor of the boot, above the wheels
                P, N = sh.eval("w", np.c_[np.linspace(float(sh.ts(y1 + .06)), sh.t5, 9), np.full(9, 2 * s.R + .05)]); R = (P - N * .03)[:, :2]; R[-1, 0] = 0; R = np.r_[R, (R[:-1] * (-1, 1))[::-1]]; k.tris("veh_cabin", np.c_[R, np.full(len(R), 2 * s.R + .05)], [tuple(range(len(R)))[::-1]])
            y, z = sp["dash"]; wd = max(w, min(w + .22, float(sh.pos("w", np.c_[np.full(3, sh.ts(y + .05)), [zf + .04, (zf + z) / 2, z]])[:, 0].min()) - .048)); X = np.linspace(-wd, wd, k.q(9, 5)); gy = np.linspace(y - .1, y + .9, 60); D = []
            for x in X:                                             # its front edge follows the glass
                h = sh.pos("t", np.c_[np.full(60, abs(x)), gy])[:, 2]; ye = gy[max(0, int(np.argmax(h < z + .045)) - 1)] - .02 if (h < z + .045).any() else gy[-1]; ye = max(min(ye, y + .52), y + .12); D.append([(np.sign(x) * min(abs(x), float(sh.pos("w", [(sh.ts(a), b)])[0, 0]) - .03), a, b) for a, b in ((ye, z - .02), (lerp(y, ye, .55), z + .032), (y + .08, z + .03), (y - .02, z - .01), (y - .03, z - .09), (y + .03, z - .20), (y + .10, zf))])
            k.loft(D, "veh_cabin", angle=35)
            if L == 0: k.box((-.36, y + .02, z + .045), (.34, .16, .07), "veh_cabin", .03, 1); k.box((0, y - .025, z + .06), (.27, .018, .15), "screen_off", .006, 1, rx=-8); k.box((0, y - .035, z - .08), (.26, .02, .10), "veh_gloss_black", .006, 1)
            k.box((0, (c["front"][0] + y) / 2 + .1, zf + .13), (.24, y - c["front"][0] + .30, .27), "veh_cabin", .03, 1 if L == 0 else 0); steering(k, (-c["x"], y - .16, z - .015), .185, sp.get("wheel_tilt", 24)); k.tube([(-c["x"], y - .14, z - .02), (-c["x"], y + .1, z - .10)], .035, "veh_cabin", 6)
            for x in (-c["x"], c["x"]): seat(k, (x, c["front"][0], c["front"][1]))
            for r in c.get("rear", ()):
                y, z, w2 = r[:3]
                with k.at((0, y, z)):
                    k.box((0, .23, .06), (w2, .50, .15), "veh_seat", .05, k.q(1, 0), rx=5)
                    with k.at((0, -.01, .08), rx=r[3] if len(r) > 3 else 22):
                        k.box((0, 0, .29), (w2, .13, .58), "veh_seat", .05, k.q(1, 0))
                        for x in (-w2 * .31, 0, w2 * .31): k.box((x, .005, .64), (.24, .09, .14), "veh_seat", .04, k.q(1, 0) if len(c["rear"]) < 3 else 0)
            if "shelf" in sp: a, b, z = sp["shelf"]; k.box((0, (a + b) / 2, z), (2 * w - .06, a - b, .02), "veh_cabin", 0, 0)

    def rest(s, side, z, x=0.0, off=0.0, h=.112):
        """plane on which a number plate stands at height z of the front ('f') or rear ('r'): it touches the points that stand out most and leans with the surface -> distance from the middle of the car, slope"""
        X, Z = np.abs(x + np.array([-.255, -.13, .0, .13, .255])), np.linspace(z - h / 2, z + h / 2, 5); d = 1 if side == "f" else -1; P = s.sh.pos("w", (s.front if d > 0 else s.rear)([(a, b) for a in X for b in Z])).reshape(5, 5, 3); y = (P[..., 1] * d).max(0) + off; t = float(np.clip((y[0] - y[-1]) / h, -.10, .25)); return float(max(y + (Z - z) * t)) + .003, t

    def plate(s, k, side, z, x=0.0, off=0.0, w=.520, h=.112):
        y, t = s.rest(side, z, x, off, h); d = 1 if side == "f" else -1; plate(k, (x, d * y, z), 0 if d > 0 else 180, math.degrees(math.atan(t)), w, h)

    def extras(s, k):
        with k.ghost(): s.fittings(k)
        for f in s.sp.get("more", ()): f(s, k)

    def spoiler(s, k, l=.10, w=.50, t=.022, m="car_paint"):
        """lip that lengthens the roof over the rear window, with the third brake lamp"""
        Sw, Sp = s.seam(); Sp = Sp[::-1]; n = int(np.argmax(np.diff(Sp[:, 0]) <= 0)) + 1; L = []
        for x in np.linspace(-w, w, k.q(9, 5)):
            a = abs(x); E = np.array([np.interp(a, Sp[:n, 0], Sp[:n, c]) for c in range(3)]); f = 1 - .4 * (a / w) ** 3; F = s.sh.pos("t", [(a, E[1] + .09)])[0]; G = s.sh.pos("w", s.rear([(a, E[2] - .05)]))[0]
            L.append([(x, F[1], F[2] - .002), (x, E[1] + .01, E[2] + .008 + .004 * f), (x, E[1] - l * f, E[2] - .010), (x, E[1] - l * f + .006, E[2] - .010 - t), (x, G[1] + .004, G[2])])
        k.loft(L, m, angle=40); k.box((0, L[len(L) // 2][2][1] - .001, L[len(L) // 2][2][2] - .012), (.24, .006, .012), "veh_red", 0, 0)

    def fittings(s, k):
        sp, sh, L = s.sp, s.sh, k.L; mi = sp["mirror"]; P, N = sh.eval("w", s.side([mi["foot"]])); c = P[0] + np.array(mi.get("d", (.135, -.01, .055)))
        with k.both(): mirror(k, c, mi.get("size", (.205, .115, .140)), mi.get("m", "car_paint"), foot=P[0] - N[0] * .01)
        for y, z in sp.get("handles", ()):
            with k.both(): P, N = sh.eval("w", s.side([(y, z)])); handle(k, P[0], N[0])
        for p in sp.get("plates", ()): s.plate(k, *p[:2], p[2] if len(p) > 2 else 0.0, .013 if L else p[3] if len(p) > 3 else 0.0)
        if "wipers" in sp:
            for a, b, pv in sp["wipers"]: C = np.concatenate([lerp(np.array(a), np.array(b), np.linspace(0, 1, k.q(9, 3))[:, None]), [pv]]); P, N = sh.eval("t", np.c_[np.abs(C[:, 0]), C[:, 1]]); sx = np.where(C[:, :1] < 0, -1, 1) * (1, 0, 0) + (0, 1, 1); P, N = P * sx, N * sx; wiper(k, P[0], P[-2], P[-1], N[0], (P[:-1], N[:-1]))
        if "fin" in sp and L == 0:
            y = sp["fin"]; z = float(sh.pos("t", [(0, y)])[0, 2]); H = [(0, .0), (.25, .30), (.55, .72), (.8, .98), (.95, .98), (1, .55), (1, 0)]; L3 = [[(x * w, y + .085 - .17 * a, z - .004 + .062 * b) for a, b in H] for x, w in ((-1, .016), (-.4, .0125), (.4, .0125), (1, .016))]; pts = []
            for a, h in ((0, .0), (.2, .25), (.45, .6), (.7, .92), (.9, 1.0), (1.0, .7)): wd = .022 * (1 - .15 * a); pts.append([(-wd, y + .09 - .18 * a, z - .006), (-wd * .5, y + .09 - .18 * a, z + .055 * h * .75), (0, y + .09 - .18 * a, z + .055 * h), (wd * .5, y + .09 - .18 * a, z + .055 * h * .75), (wd, y + .09 - .18 * a, z - .006)])
            k.loft(pts, "car_paint", angle=60)
        if sp.get("roof_rail"):
            a, b = sp["rail"]; y = np.linspace(a, b, k.q(10, 8)); x = np.interp(-y, -s.S[:, 1], s.S[:, 0]) - .045; P = sh.pos("t", np.c_[x, y]); h = np.full(len(y), .038); h[[0, -1]] = -.004; y2 = P[:, 1].copy(); P = P + np.c_[np.zeros(len(y)), np.zeros(len(y)), h]
            with k.both(): k.sweep(fillet(P, .03, k.q(2, 1)), rrect(.030, .022, .008, k.q(1, 0)), sp.get("rail_m", "alu_silver"), up=(0, 0, 1))
        if sp.get("spoiler"): s.spoiler(k, **sp["spoiler"])
        if "flap" in sp and L == 0: y, z, a = sp["flap"]; c = s.side([(y, z)])[0]; r = rrect(a, a * .92, a * .22, 3, tuple(c)); sh.strip(k, "w", np.r_[r, r[:1]], .0045, "veh_gap", .0017, h=.02, tol=.0007)
