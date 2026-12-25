"""Articulated city bus and lorries. `Box` = rounded box bodies on the same surface and chart tools as the cars (veh_car.py); panes, doors and joints may differ between the
two sides (side = 'r' kerb side | 'l' driver side)."""
from veh_car import *

FAR = [(-60, -1.0), (60, -1.0)]
flat = lambda v: [(-60, v), (60, v)]
BOX = dict(roof=FAR, gh=[(0, .1), (4, .1)], rt=flat(.10), rg=flat(.05), ru=flat(.02), crown=flat(.02), crownr=flat(.02), wrap=flat(0), rise=flat(0), flare=(0, .06, .06), rf=.10, rr=.08, rb=.03, ghp=flat(0), bowg=flat(0), bowr=[(0, 0), (1.4, .0)])
on = lambda v, side: v.get("side") in (None, side)


class Box(Car):
    m = "bus_grey"

    def build(s, k, wheels=True):
        sp, sh, L, q = s.sp, s.sh, k.L, k.q; T = dict(h=q(.06, .16, .5), tol=q(.0008, .005, .05), ang=q(16, 19, 70), lmax=q(.9, 1.6, 9), bend=q(9, None)); s.T_ = T; g = s.gap = sp.get("gap", .008); lip = q((.003, .012), None, None); line = s.S; Sw, Sp = s.seam(); zmax = float(Sp[:, 2].max()) + .02
        o = np.argsort(Sw[:, 0]); g0, gt = lambda t: s.low(t) - .012, lambda t: np.interp(t, Sw[o, 0], Sw[o, 1]) + .012; gs = [g0, *[(lambda z: lambda t: np.clip(np.full(np.shape(t), z), g0(t) + .05, gt(t) - .05))(z) for z in sp.get("levels", ())], gt]; xs = lambda y: np.full(np.shape(y), float(s.S[:, 0].max()) + .012)
        n_ = sp.get("net", 1.7); PW = Lattice(sh, "w", 0, sh.t5, gs, *q((.0018 * n_, 1.6 * n_, (1.2, .5), (.03, .02), .8), (.0035 * n_, 3.5 * n_, (2.4, 1), (.08, .05), .8), (.07, 34, (9, 3), (.25, .2), .7))); PT = Lattice(sh, "t", float(s.S[:, 1].min()) - .012, float(s.S[:, 1].max()) + .012, [lambda y: np.zeros(np.shape(y)), xs], *q((.0018 * n_, 1.6 * n_, (1.2, .5), (.03, .02), .8), (.0035 * n_, 3.5 * n_, (2.4, 1), (.08, .05), .8), (.07, 34, (9, 3), (.25, .2), .7)))
        if L < 2:                                                   # smooth outlines, finer where the surface bends
            for n in (PW, PT): n.bend, n.edge, n.fine, n.dull = q(9, 34), q(.0008, .007), sp.get("fine", (5.0, .04, 3, .006)) if L == 0 else sp.get("fine1"), .45
            PW.turn, PT.turn = 9, None                              # the walls end on tight roundings, where the normals say little
        s.GW, s.GT = copy.copy(PW), copy.copy(PT); s.GW.fine = s.GT.fine = None
        if L == 0 and "flare" in sp: PW.arcs([(sh.ts(ya), s.R) for ya in sp.get("axles", ())], s.arc, (.020, .048, .084, .130, .195))
        W0 = Polygon(np.concatenate([np.array(s.lower()), Sw[::-1]])).buffer(0); W = W0
        for ya in sp.get("axles", ()): W = W.difference(s.arch(ya, s.arc))
        mk = lambda D, side, r: {n: (s.poly(v["at"], v.get("r", r), q(4, 2, 1)), v) for n, v in sp.get(D, {}).items() if on(v, side)}; end = lambda m: (m[:, 0] < 1e-4) | (m[:, 0] > sh.t5 - 1e-4)
        for side in "rl":
            with k.at(sc=(1 if side == "r" else -1, 1, 1)):
                panes, lamp, opn, trim = mk("panes", side, .04), mk("lamps", side, .015), mk("open", side, .02) if L < 2 else {}, mk("trim", side, 0)
                if L > 1: panes = {n: p for n, p in panes.items() if n in ("wind", "side", "back")}; trim = {n: p for n, p in trim.items() if n[:4] != "door"}
                s.back = {n: g for n, (g, v) in panes.items()}; s.lamp = {n: g for n, (g, v) in lamp.items()}; holes = unary_union([g for D in (panes, lamp, opn) for g, v in D.values()] or [Polygon()]); done = holes; order = []
                for n, (gg, v) in reversed(list(trim.items())): p = gg.intersection(W).difference(done.buffer(1e-4) if not done.is_empty else done); order.append((p, v)); done = done.union(gg)            # later entries lie over earlier ones
                body = W.difference(done.buffer(1e-4)); cuts = [(flow if L == 0 else fillet)(s.chart(c["at"]) if isinstance(c["at"][0][0], str) else s.side(c["at"]), c.get("r", .05)) for c in sp.get("cuts", []) if on(c, side)]; cl = unary_union([LineString(c).buffer(g / 2, cap_style="flat", quad_segs=2) for c in cuts]) if cuts and L == 0 else Polygon()
                sh.skin(k, "w", body.difference(cl), s.m, PW, lip=lip if L == 0 else None, open_=lambda m: end(m) | (shapely.distance(shapely.points(m), W0.exterior) < 1e-4), **T)
                for p, v in order: sh.skin(k, "w", p.difference(cl), v.get("m", "car_trim"), PW, off=v.get("off", 0), lip=(.003, .010) if L == 0 and v.get("lip") else None, open_=end, **T)
                for c in cuts:
                    if L < 2: sh.strip(k, "w", c, g + q(.014, .002), "veh_gap", q(-.0095, .0015), tol=q(.002, .006), lmax=.8)
                sh.skin(k, "t", Polygon(np.concatenate([line, [(0, line[-1, 1]), (0, line[0, 1])]])).buffer(0), sp.get("roof_m", s.m), PT, open_=lambda m: m[:, 0] < 1e-4, **T); s.panes(k, PW, side); s.lamps(k, PW, side); s.openings(k, PW, {n: g for n, (g, v) in opn.items()})
                if L < 2:
                    for ya in sp.get("axles", ()): s.well(k, ya)
                    if "lining" in sp:                              # ((y from, y to or "end"), (z from, z to), distance from the skin)
                        (ya, yb), (za, zb), d = sp["lining"]; t0, te = float(sh.ts(ya)), sh.t5 if yb == "end" else float(sh.ts(yb)); s.liner(k, Polygon([(t0, za), (te, za), *[p for p in Sw[o][::-1] if t0 < p[0] < te + 1e-6]]).buffer(0).intersection(sbox(0, za, sh.t5, zb)), [s.full(g, sp["panes"][n].get("frit", .035)) for n, g in s.back.items() if not sp["panes"][n].get("blind")], None, d)
        s.floorpan(k)
        return s

    def well(s, k, ya):
        a = np.linspace(-.25, pi + .25, k.q(13, 7)); r = s.arc + .01; y, z = ya - r * np.cos(a), s.R + r * np.sin(a); X = np.abs(s.sh.pos("w", np.stack([s.sh.ts(y), np.maximum(z, .35)], 1))[:, 0]) - .004; I = np.full(len(a), s.sp.get("well", .62)); c = np.stack([I, y, z], 1)
        with k.ao(.35): k.grid(np.stack([np.stack([X, y, z], 1), c]), "veh_gap", angle=50); k.tris("veh_gap", c, [tuple(range(len(a)))[::-1]])
    def floorpan(s, k):
        t = np.linspace(0, s.sh.t5, k.q(30, 16, 9)); z = s.low(t); P = s.sh.pos("w", np.stack([t, z], 1)); P[0, 0] = P[-1, 0] = 0; ax = s.sp.get("axles", ()); ar = np.array([any(abs(p[1] - a) < s.arc + .05 for a in ax) for p in P]); X = np.where(ar, np.minimum(P[:, 0], s.sp.get("well", .62)), P[:, 0]); V = np.c_[X, P[:, 1], np.full(len(X), float(z.min()) + (.02 if k.L < 2 else 0))]; m = V * (-1, 1, 1); k.tris("veh_chassis", np.concatenate([V, m[::-1][1:-1]]), [tuple(range(2 * len(V) - 2))])
    def panes(s, k, PW, side="r"):
        sh, L, T = s.sh, k.L, s.T_; end = lambda m: (m[:, 0] > sh.t5 - 1e-4) | (m[:, 0] < 1e-4)
        def full(p, a): q = p.buffer(-a); x0, z0, x1, z1 = p.bounds; q = q.union(p.intersection(sbox(sh.t5 - a * 1.6, z0 + a, sh.t5, z1 - a))) if x1 > sh.t5 - 1e-3 else q; return q.union(p.intersection(sbox(0, z0 + a, a * 1.6, z1 - a))) if x0 < 1e-3 else q
        for n, g in s.back.items():
            v = s.sp["panes"][n]
            if L > 1 or v.get("blind"): sh.skin(k, "w", g, v.get("m", "veh_glass_far"), PW if L < 2 else None, off=-.003, lip=(.002, .006) if L == 0 else None, open_=end, **T); continue
            if L: sh.skin(k, "w", g, "glass_car", None, off=-.003, **T); continue      # no printed border from afar
            d = full(g, v.get("frit", .035)); sh.skin(k, "w", g.difference(d), "veh_gloss_black", None, off=-.002, **T); sh.skin(k, "w", d, "glass_car", None, off=-.003, **T)
    def lamps(s, k, PW, side="r"):
        o = s.sp["lamps"]; s.sp = {**s.sp, "lamps": {n: v for n, v in o.items() if on(v, side)}}
        try: Car.lamps(s, k, PW)
        finally: s.sp = {**s.sp, "lamps": o}


# ------------------------------------------------------------------------------------------------ articulated bus, 18.75 x 2.55 x 3.2 m
Y1, Y2, YJ, Y3 = 2.95, -2.95, -4.72, -9.80                       # axles and joint; origin in the middle of the front half's axles
FY, RY0, RY1 = 5.66, -4.08, -13.09                               # front end, rear end of the front half, rear end of the bus
_sec = [(.20, .035), (.32, .012), (.55, 0), (1.0, 0), (1.7, .006), (2.3, .022), (2.7, .045), (3.0, .07)]


def _win(ys, z0=1.02, z1=2.36, side=None, **k): return {f"w{side or ''}{i}": dict(at=[("s", a, z0), ("s", b, z0), ("s", b, z1), ("s", a, z1)], r=.06, frit=.03, side=side, **k) for i, (a, b) in enumerate(ys)}
def _door(n, a, b, z0=.38, z1=2.36):
    """double door between y = a (front) and b: two glazed leaves"""
    m = (a + b) / 2; P = {f"d{n}{i}": dict(at=[("s", p - .05, z0 + .09), ("s", q + .05, z0 + .09), ("s", q + .05, z1 - .06), ("s", p - .05, z1 - .06)], r=.07, frit=.02, side="r") for i, (p, q) in enumerate(((a, m), (m, b)))}
    T = {f"door{n}": dict(at=[("s", a, z0), ("s", b, z0), ("s", b, z1 + .02), ("s", a, z1 + .02)], r=.03, m="veh_gloss_black", side="r")}; C = [dict(at=[("s", a, z0), ("s", a, z1 + .03), ("s", b, z1 + .03), ("s", b, z0)], side="r", r=.04), dict(at=[("s", m, z0), ("s", m, z1 + .02)], side="r")]; return P, T, C


def _bus(front):
    P, T, C = {}, {}, []; band = lambda a, b, side=None: dict(at=[("s", a, .985), ("s", b, .985), ("s", b, 2.50), ("s", a, 2.50)], r=0, m="veh_gloss_black", side=side)
    if front:
        T["skirt"] = dict(at=[("f", 0, .1), ("r", 0, .1), ("r", 0, .985), ("s", 5.05, .985), *[("f", x, .90 + .055 * x * x) for x in (1.0, .8, .6, .4, .2, 0)]], r=0, m="bus_red"); T["band"] = dict(band(4.95, 0), at=[("s", 4.95, .985), ("r", 0, .985), ("r", 0, 2.50), ("s", 4.95, 2.50)]); doors = [("a", 5.02, 3.90), ("b", .70, -.72)]; L = [(3.55, 2.32), (2.28, 1.02), (.96, -.30), (-.36, -1.62), (-1.68, -2.94), (-3.0, -3.80)]; R = [(3.72, 2.36), (2.30, .94), (-.96, -2.32), (-2.38, -3.80)]
        P["wind"] = dict(at=[("f", 0, .98), ("f", .95, .98), ("s", 5.22, 1.10), ("s", 5.16, 2.36), ("f", .95, 2.40), ("f", 0, 2.40)], r=[0, .10, .10, .10, .10, 0], frit=.05); P["sign"] = dict(at=[("f", 0, 2.46), ("f", .92, 2.46), ("f", .90, 2.80), ("f", 0, 2.82)], r=[0, .05, .05, 0], blind=True, m="veh_gloss_black"); P["drv"] = dict(at=[("s", 4.95, 1.02), ("s", 3.70, 1.02), ("s", 3.70, 2.36), ("s", 4.95, 2.36)], r=.07, side="l")
        C += [dict(at=[("s", 4.92, .28), ("s", 4.92, .98)], side="l"), dict(at=[("f", 0, .60), ("f", .73, .605)]), dict(at=[("s", 5.10, .70), ("s", 4.92, .70)], side="l"), dict(at=[("s", 5.10, .70), ("s", 5.02, .70)], side="r"), dict(at=[("s", 3.62, .28), ("s", 3.62, .98)], side="l"), dict(at=[("s", 1.10, .28), ("s", 1.10, .98)], side="l"), dict(at=[("s", -.3, .28), ("s", -.3, .98)], side="l"), dict(at=[("s", -1.7, .28), ("s", -1.7, .98)])]
    else:
        T["skirt"] = dict(at=[("f", 0, .1), ("r", 0, .1), ("r", 0, .985), ("f", 0, .985)], r=0, m="bus_red"); T["band"] = dict(band(0, 0), at=[("f", 0, .985), ("s", -12.72, .985), ("s", -12.72, 2.50), ("f", 0, 2.50)]); doors = [("c", -6.30, -7.72), ("d", -11.0, -12.42)]; L = [(-5.72, -7.02), (-7.08, -8.38), (-8.44, -9.74), (-9.80, -11.10), (-11.16, -12.46)]; R = [(-7.96, -9.30), (-9.36, -10.76)]
        P["back"] = dict(at=[("r", 0, 1.45), ("r", .88, 1.45), ("r", .86, 2.28), ("r", 0, 2.30)], r=[0, .09, .09, 0]); P["rsign"] = dict(at=[("r", 0, 2.40), ("r", .40, 2.40), ("r", .40, 2.62), ("r", 0, 2.62)], r=[0, .03, .03, 0], blind=True, m="veh_gloss_black"); C += [dict(at=[("r", 0, .62), ("r", .92, .62), ("r", .92, 1.36), ("r", 0, 1.36)], r=.05), dict(at=[("s", -8.9, .28), ("s", -8.9, .98)]), dict(at=[("s", -11.0, .28), ("s", -11.0, .98)], side="l"), dict(at=[("s", -12.3, .28), ("s", -12.3, .98)], side="l")]
    for n, a, b in doors: p, t, c = _door(n, a, b); P.update(p); T.update(t); C += c
    P.update(_win(L, side="l")); P.update(_win(R, side="r")); ya, yb = (FY, RY0) if front else (-5.36, RY1); m = (ya + yb) / 2
    return dict(BOX, net=2.7, fine=(6.0, .05, 2, .008), fine1=(30, .16, 5, .050), lining=((5.0, yb + .03) if front else (ya - .03, "end"), (.97, 2.52), .025), wb=5.9, axles=(Y1, Y2) if front else (Y3,), R=.485, arch=.545, well=.86, xc=.70, cR=.45, cyf=ya - .72, cyr=yb + .72, ztop=3.6, zlow=.2, panes=P, trim=T, cuts=C, roof_m="bus_grey",
        top=[(yb - 1, 2.93), (ya + 1, 2.93)], plan=[(yb - 1, 1.275), (ya + 1, 1.275)], sect=_sec, zb=flat(.27), rt=flat(.14), crown=flat(.03), nose=[(.15, FY - .07), (.35, FY - .02), (.60, FY), (1.0, FY - .005), (1.6, FY - .035), (2.2, FY - .085), (2.6, FY - .14), (3.0, FY - .22)] if front else [(.2, ya), (3, ya)], tail=[(.2, yb), (3, yb)] if front else [(.2, yb + .06), (.5, yb), (1.3, yb + .005), (2.2, yb + .05), (3.0, yb + .13)],
        bowf=[(0, 0), (.4, .022), (.8, .095), (1.05, .19), (1.275, .36)] if front else [(0, 0), (1.3, 0)], bowr=[(0, 0), (1.3, 0)] if front else [(0, 0), (.6, .02), (1.0, .06), (1.275, .12)], rf=.14 if front else .02, rr=.02 if front else .13, ridge=(ya - .62, yb + .30 if front else yb + .55) if front else (ya - .12, yb + .5), ridge_deg=42, xmax=1.27, lid_f=[(0, ya - .33), (.7, ya - .40), (1.0, ya - .50)] if front else [(0, ya - .03), (1.0, ya - .03)], lid_r=[(1.0, yb + .03), (0, yb + .03)] if front else [(1.0, yb + .32), (.7, yb + .27), (0, yb + .25)], lid_rad=.12,
        lamps=dict(head=dict(kind="head", r=.05, at=[("f", .70, .60), ("f", 1.02, .58), ("s", 5.12, .62), ("s", 5.08, .84), ("f", 1.0, .86), ("f", .74, .80)], bulbs=[(("f", .82, .70), .055), (("f", .985, .72), .055)], drl=[dict(at=[("f", .74, .625), ("f", 1.0, .605), ("s", 5.16, .64)], r=.008)])) if front else dict(tail=dict(kind="tail", r=.05, at=[("r", 1.02, .95), ("r", 1.16, .95), ("r", 1.16, 1.75), ("r", 1.02, 1.75)], light=[dict(at=[("r", 1.09, 1.42), ("r", 1.09, 1.70)], w=.07)], white=[[("r", 1.04, .97), ("r", 1.15, .97), ("r", 1.15, 1.09), ("r", 1.04, 1.09)]], amber=[[("r", 1.04, 1.13), ("r", 1.15, 1.13), ("r", 1.15, 1.32), ("r", 1.04, 1.32)]])),
        open=dict(low=dict(kind="slats", n=3, at=[("f", 0, .34), ("f", .52, .34), ("f", .55, .47), ("f", 0, .48)], r=[0, .03, .03, 0], depth=.05, th=.010)) if front else dict(eng=dict(kind="slats", n=9, at=[("s", -11.9, .42), ("s", -12.75, .42), ("s", -12.75, .90), ("s", -11.9, .90)], r=.04, side="l", depth=.04, th=.014)))


def bellows(k, y0, y1, sg):
    """half of the joint: folds between y0 and y1 (sg = +1: the front half's part)"""
    n = k.q(8, 4, 1); L = []; o = lambda w, h, y: (lambda r: np.c_[r[:, 0], np.full(len(r), y), r[:, 1] + 1.62])(rrect(2 * w, 2 * h, .16, k.q(3, 2, 0)))
    for i in range(n):
        for f, d in ((0, .05), (.2, 0), (.6, 0), (.8, .05)) if k.L == 0 else ((0, .05), (.4, 0)) if k.L == 1 else ((0, 0),): L.append(o(1.235 - d, 1.255 - d, lerp(y0, y1, (i + f) / n)))
    L.append(o(1.185 if k.L < 2 else 1.235, 1.205 if k.L < 2 else 1.255, y1)); k.loft(L, "veh_bellows", caps=(False, k.L > 1), angle=35)


def bus_wheels(k, y, node, R, dual=False, pre=""):
    for sg, n in ((1, "r"), (-1, "l")): heavy_wheel(k, f"{pre}{n}", sg, y, R, node, dual)


def inner_tyre(k, R, w, rim, drop, seg):
    """second tyre of a twin wheel, hardly seen"""
    a = np.arange(seg) * tau / seg - pi / 2; c = lambda r: np.stack([r * np.cos(a), np.maximum(r * np.sin(a), -(R - drop))], 1); tyre_rings(k, [(x * w, c(r)) for x, r in (((-.5, rim), (-.5, R - .03), (-.4, R), (.4, R), (.5, R - .03), (.5, rim)) if k.L == 0 else ((-.5, R - drop), (.5, R - drop)))], R, rim, w, "lorry")


def heavy_wheel(k, name, sg, y, R, node=None, dual=False, track=1.115, w=.285, rim=.292, m="veh_alloy", drop=.010):
    """22.5 inch lorry or bus wheel: convex on the steered axle, deep on the driven one"""
    at = (sg * track, y, R - drop); seg = k.q(64, 18, 7)
    with k.into(f"{node + ':' if node else ''}tyre_{name}", at), k.at(at):
        for o in ((0, -.335) if dual and k.L < 2 else (0,)):                 # the inner one of a twin wheel is a plain band further away
            with k.at((o * sg, 0, 0), sc=(sg if k.L < 2 else 1, 1, 1)):
                if k.L < 2: inner_tyre(k, R, w, rim, drop, k.q(24, 12)) if o else tyre(k, R, w, rim, drop, seg, kind="lorry", sg=sg)
                else: c = circle(R, seg, a0=pi / seg); c[:, 1] = np.maximum(c[:, 1], -(R - drop)); a, b = (-w / 2 - (.335 if dual and sg > 0 else 0), w / 2 + (.335 if dual and sg < 0 else 0)); tyre_rings(k, [(a * sg, c * .3), (a * sg, c), (b * sg, c), (b * sg, c * .4)] if sg > 0 else [(-b, c * .3), (-b, c), (-a, c), (-a, c * .4)], R, rim, abs(b - a), "lorry", sg, sg, 30)
    with k.into(f"{node + ':' if node else ''}wheel_{name}", at), k.at(at, rz=0 if sg > 0 else 180):
        d = -.13 if dual else .105; s2 = k.q(32, 14, 8); X = w / 2
        if k.L > 1: c = circle(rim, seg, a0=pi / seg) * .95; k.tris(m, np.c_[np.full(seg, X + .004), c], [tuple(range(seg))], tint=(.5, .5, .51)); return
        k.lathe([(rim + .012, X - .012), (rim + .012, X + .002), (rim - .004, X + .002), (rim - .018, X - .02), (rim - .030, lerp(X, d, .5) if dual else .03), (rim - .045, d + (.0 if dual else -.02)), (.175, d + .015), (.155, d + (.01 if dual else .03)), (.150, d + (.10 if dual else .055)), (.12, d + (.125 if dual else .075)), (0, d + (.13 if dual else .08))] if k.L == 0 else [(rim, X), (rim - .04, d), (.15, d + .02), (0, d + .09)], m, s2, 35, axis="x")
        if k.L == 0:
            for i in range(10): a = tau * i / 10; k.lathe([(.014, d + .010), (.014, d + .045), (0, d + .045)], "veh_disc", 6, 30, c=(0, .205 * cos(a), .205 * sin(a)), axis="x")
            for i in range(10): a = tau * (i + .5) / 10; r = circle(.026, 8, (.238 * cos(a), .238 * sin(a))); k.tris("veh_gap", np.c_[np.full(8, d + (.012 if dual else .004)) + .004, r], [tuple(range(8))])


def _seat(k, x, y, w=.43, z=.36, m="veh_seat_bus"):
    """shell seat of a city bus: one bent profile, a little narrower at the top, on a foot"""
    pr = [(.42, .40), (.44, .425), (.41, .455), (.10, .435), (.045, .47), (-.045, 1.00), (-.075, 1.08), (-.115, 1.09), (-.125, 1.04), (-.035, .44), (.0, .395)] if k.L == 0 else [(.43, .40), (.43, .45), (.06, .44), (-.08, 1.09), (-.12, 1.07), (0, .40)]
    k.loft([[(x + sg * w / 2 * (1 - .16 * max(0, v - .8) / .3), y + u, z + v) for u, v in pr] for sg in (-1, 1)], m, angle=45)
    if k.L == 0: k.box((x, y + .15, z + .20), (.05, .22, .42), "veh_chassis", 0, 0)


def metronit(k):
    F, B = Box(_bus(True)), Box(_bus(False)); J = (0, YJ, 0)
    for n, c in (("front", F), ("rear", B)):
        at = (0, 0, 0) if n == "front" else J
        with k.into(n, at):
            c.build(k); y0, y1 = (FY - .10, RY0) if n == "front" else (-5.36, RY1 + .08); q = k.q
            # end walls at the joint
            ye = RY0 if n == "front" else -5.36; o = rrect(2.46, 2.52, .16, q(4, 2, 0), (0, 1.62)); i = rrect(1.7, 2.15, .12, q(4, 2, 0), (0, 1.50)); w = Polygon(o, [i] if k.L < 2 else []); sgn = 1 if n == "front" else -1
            with k.at((0, ye + .001 * sgn, 0), rx=90): k.flat(w, 0, "veh_bellows", up=n == "front")
            bellows(k, ye, YJ, sgn)
            if n == "front":                                        # behind the folds two pieces of a drum about the joint: they close the gap that opens on the outer side of a bend, up to 30 degrees
                k.fixed = .5; a = np.radians(np.linspace(-31, 31, q(29, 7, 4))); r = 1.172 - (.034 * (np.arange(len(a)) % 2) if k.L == 0 else 0)
                for sd in (1, -1):
                    A = np.c_[sd * r * np.cos(a), YJ + r * np.sin(a)]; k.slab(np.r_[A, np.c_[sd * 1.10 * np.cos(a[::-1]), YJ + 1.10 * np.sin(a[::-1])]] if k.L < 2 else np.r_[A, [(0, YJ)]], .40, 2.80, "veh_bellows")
                    if k.L < 2: [k.slab(np.r_[A, [(0, YJ)]], z, z + .015, "veh_bellows") for z in (.385, 2.80)]
                k.fixed = None
            # roof units
            for a, b, h, wd in (((2.6, .1, .27, 1.9), (-1.0, -3.2, .22, 1.7)) if n == "front" else ((-6.2, -8.8, .27, 1.9), (-9.6, -12.5, .20, 1.7))): k.box((0, (a + b) / 2, 2.90 + h / 2), (wd, a - b, h), "bus_grey", .07, q(2, 1, 0), taper=(.93, .97))
            if k.L > 1: continue
            with k.ao(.62):
                yy0, yy1 = y0 - .25, y1 + .05; a, b = (FY - .55, RY0 + .004) if n == "front" else (-5.364, RY1 + .42); k.box((0, (a + b) / 2, .335), (2.44, a - b, .04), "veh_cabin", 0, 0); k.box((0, (a + b) / 2, 2.78), (2.30, a - b, .03), "veh_headliner", 0, 0)          # floor and ceiling end before the rounded corners
                for x in (-.62, .62): k.box((x, (yy0 + yy1) / 2 - .3, 2.752), (.14, yy0 - yy1 - 1.2, .022), "veh_bus_light", 0, 0)

                def Wi(a, b, z0, z1, side):
                    """lining between y = a and b, not across the wheel arches"""
                    c = [(a, b)]
                    for ya in (Y1, Y2, Y3) if z0 < 1 else (): c = [t for u, v in c for t in ([(u, v)] if ya - .6 > u or ya + .6 < v else [(u, ya + .6), (ya - .6, v)]) if t[0] - t[1] > .05]
                    for u, v in c: k.box((side * (1.232 if z0 < 1 else 1.165), (u + v) / 2, (z0 + z1) / 2), (.03, u - v, z1 - z0), "veh_headliner", 0, 0)          # the walls lean inwards above the windows
                solid = [(3.85, .75), (-.78, RY0 + .004)] if n == "front" else [(-5.40, -6.25), (-7.76, -10.95), (-12.46, -12.72)]
                for a, b in solid: Wi(a, b, .34, 1.0, 1)
                Wi(yy0 + (0 if n == "rear" else -.3), yy1 + .24 * (n == "rear"), .34, 1.0, -1); [Wi(yy0 - .3, yy1 + .25 * (n == "rear"), 2.38, 2.78, sd) for sd in (1, -1)]
                for ya in c.sp["axles"]:
                    for x in (-1, 1): k.box((x * .98, ya, .64), (.46, 1.15, .60), "veh_cabin", .04, q(1, 0))
                for y in (np.arange(3.2, -3.6, -.80) if n == "front" else np.arange(-5.9, -12.6, -.80)):
                    zf = .36 + (.42 if min(abs(y - a) for a in c.sp["axles"]) < .72 else 0)
                    [_seat(k, *p, z=zf) for p in (((-.99, y), (-.55, y)) if k.L == 0 else ((-.77, y, .87),))]
                    if not any(a + .25 > y > b - .35 for a, b in ((5.02, 3.90), (.70, -.72), (-6.30, -7.72), (-11.0, -12.42))): [_seat(k, *p, z=zf) for p in (((.55, y), (.99, y)) if k.L == 0 else ((.77, y, .87),))]
                for y in ((3.75, .82, -.84, -2.6) if n == "front" else (-6.2, -7.8, -9.6, -10.9)):
                    for x in (-.32, .32): k.cyl((x, y, .35), (x, y, 2.76), .017, "veh_pole_yellow", q(8, 4), caps=False)
                    k.cyl((1.0, y, .35), (1.0, y, 2.76), .017, "veh_pole_yellow", q(8, 4), caps=False)
                if n == "front": seat(k, (-.72, 3.95, .62)); steering(k, (-.72, 4.72, 1.18), .24, 55); k.box((0, 5.02, .86), (2.2, .36, .42), "veh_cabin", .08, q(1, 0)); k.box((-.18, 4.2, .95), (.05, 1.3, 1.2), "veh_cabin", .02, 0); k.box((-.72, 3.72, 1.35), (1.05, .05, 2.0), "veh_cabin", 0, 0)
                else: k.box((0, -12.80, .88), (1.96, .30, 1.10), "veh_cabin", .03, 0)
            # signs, plates, mirrors, wipers
            if n == "front":
                sign_led(k, [(0, 0)], (0, FY - .150, 2.64), 1.2, .20, tilt=8); plate(k, (0, FY + .006, .535), 0, 0)
                for x in (-1, 1):
                    P = np.array((x * 1.18, 5.16, 2.34)); k.tube([P, P + (x * .16, .20, .03), P + (x * .24, .30, -.10)], .016, "car_trim", q(8, 5), .06, q(3, 1)); k.box(P + (x * .24, .31, -.36), (.17, .10, .42), "car_trim", .04, q(2, 1)); k.box(P + (x * .24, .258, -.36), (.145, .006, .38), "mirror_silver", 0, 0)
                for x in (-.55, .45): Q = F.sh.pos("w", F.front([(abs(x) + .42, 1.03), (abs(x) + .38, 1.08), (abs(x), .99)])); Q[:, 0] *= np.sign(x); wiper(k, Q[0] + (0, .0, .02), Q[1] + (0, 0, .75), Q[2], (0, 1, .05))
            else: plate(k, (0, RY1 - .008, .72), 180, 0); sign_led(k, [(0, 0)], (0, RY1 + .085, 2.51), .5, .14, yaw=180, tilt=-6, short=True)
    for n, y, node, dual in (("1", Y1, "front", False), ("2", Y2, "front", True), ("3", Y3, "rear", True)):
        for sg, sd in ((1, "r"), (-1, "l")): heavy_wheel(k, n + sd, sg, y, .485, node, dual, track=1.115)


def sign_led(k, _, c, w, h, yaw=0, tilt=0, short=False):
    """amber display: rows of dashes that read as lettering"""
    with k.at(c, rz=yaw), k.at(rx=90 - tilt if yaw == 0 else 90 + tilt):
        if k.L: k.flat(Polygon(rrect(w * .8, h * .55, .0, 1)), 0, "veh_led_amber"); return
        X = np.linspace(-w / 2, w / 2, 9 if short else 15)
        for i, x in enumerate(X[:-1]):
            d = X[1] - X[0]
            if i in ((2,) if short else (2, 9)): continue
            for f in ((0, 1, 2) if i % 3 else (0, 2)): k.flat(Polygon(rrect(d * .62, h * .14, 0, 1, (x + d / 2, h * (.40 - .40 * f)))), 0, "veh_led_amber")
            for g in ((-1, 1) if i % 2 else (1,)): k.flat(Polygon(rrect(d * .16, h * .94, 0, 1, (x + d / 2 + g * d * .23, 0))), .0004, "veh_led_amber")


# ------------------------------------------------------------------------------------------------ lorries
def cab(W, yf, H, zb, R, big):
    """cab over the front axle: yf = front end; W width, H roof height, zb lower edge"""
    w = W / 2; y0 = yf - (2.05 if big else 1.75); z = lambda f: lerp(zb, H, f); ax = yf - (1.42 if big else 1.15); zw, zt = z(.50), z(.87)
    return dict(BOX, lining=((yf - .34, y0 + .10), (zb + .44, 9), .035), wb=2 * ax, axles=(ax,), R=R, arch=R + .06, well=w - .42, xc=w * .45, cR=.40, cyf=yf - .86, cyr=y0 + .45, ztop=H + .6, zlow=zb - .1, ax=ax, y0=y0,
        top=[(y0 - 1, H - .02), (y0 + .6, H), (yf - .8, H - .01), (yf - .3, H - .07), (yf + 1, H - .5)], plan=[(y0 - 1, w), (yf - .9, w), (yf - .2, w - .03), (yf + .5, w - .12)], sect=[(zb - .1, .02), (zb + .1, 0), (z(.45), 0), (z(.6), .012), (z(.8), .045), (z(1), .085)], zb=flat(zb), rt=flat(.13), rf=.17, rr=.05,
        nose=[(zb - .1, yf - .03), (zb + .15, yf), (z(.30), yf - .004), (z(.46), yf - .03), (z(.62), yf - .11), (z(.78), yf - .22), (z(.92), yf - .36), (z(1.05), yf - .52)], tail=[(0, y0), (4, y0)], bowf=[(0, 0), (.4, .015), (.7, .05), (.95, .115), (1.25, .24)], ridge=(yf - .85, y0 + .12), ridge_deg=42, xmax=w - .02, lid_f=[(0, yf - .62), (.6, yf - .66), (.82 * w, yf - .74)], lid_r=[(.8 * w, y0 + .06), (0, y0 + .06)], lid_rad=.1,
        panes=dict(wind=dict(at=[("f", 0, zw), ("f", w * .74, zw), ("s", yf - .40, zw + .06), ("s", yf - .50, zt - .04), ("f", w * .70, zt), ("f", 0, zt + .01)], r=[0, .08, .08, .08, .08, 0], frit=.04), side=dict(at=[("s", yf - .62, zw - .02), ("s", y0 + .34, zw + .03), ("s", y0 + .34, zt - .05), ("s", yf - .76, zt - .05), ("s", yf - .60, zw + .22)], r=.05, frit=.025)),
        cuts=[dict(at=[("s", yf - .545, zw + .25), ("s", yf - .555, zw - .10), ("s", yf - .58, z(.12))], r=.05), dict(at=[("s", y0 + .24, z(.05)), ("s", y0 + .24, zt), ("s", yf - .80, zt + .02), ("s", yf - .55, zw + .24)], r=.06), dict(at=[("f", 0, z(.44)), ("f", w * .80, z(.44)), ("f", w * .84, z(.133))], r=.05)],
        trim=dict(bump=dict(at=[("f", 0, 0), ("s", yf - .60, 0), ("s", yf - .60, z(.13)), ("f", 0, z(.13))], r=0, m="car_trim")), lamps=dict(head=dict(kind="head", r=.035, at=[("f", w * .60, z(.045)), ("f", w * .85, z(.045)), ("s", yf - .30, z(.055)), ("s", yf - .32, z(.155)), ("f", w * .82, z(.165)), ("f", w * .60, z(.145))], bulbs=[(("f", w * .68, z(.095)), .055), (("f", w * .83, z(.10)), .050)], drl=[dict(at=[("f", w * .62, z(.055)), ("f", w * .84, z(.055))], r=.007)])),
        open=dict(grille=dict(kind="slats", n=6, at=[("f", 0, z(.20)), ("f", w * .66, z(.20)), ("f", w * .70, z(.24)), ("f", w * .66, z(.41)), ("f", 0, z(.42))], r=[0, .04, .03, .04, 0], depth=.06, th=.022, in_=.020)))


def pickup(k):
    """double cab (car shell) and load bed (box shell) on one frame"""
    from veh_cars import PICK_CAB; sp = PICK_CAB; c = Car(sp); c.build(k); q = k.q; a, b = -.885, -2.885; w = .925; zt = 1.165; Z = lambda f: f
    B = Box(dict(BOX, wb=3.09, axles=(-1.545,), R=.385, arch=.435, well=.60, xc=.48, cR=.36, cyf=a - .15, cyr=b + .50, ztop=1.8, zlow=.3, top=[(b - 1, zt), (a + 1, zt)], plan=[(b - .3, .885), (b + .3, .915), (-1.545, w), (a + 1, .918)], sect=[(.36, .05), (.44, .022), (.55, .006), (.75, 0), (1.0, .004), (1.12, .016), (1.3, .05)], zb=[(b, .50), (-1.5, .44), (0, .42)], rt=flat(.035), crown=flat(0), flare=(.014, .06, .08), nose=[(.2, a), (3, a)], bowf=[(0, 0), (1, 0)], rf=.02,
        tail=[(.4, b + .05), (.55, b + .012), (.7, b), (1.0, b + .006), (1.2, b + .02)], bowr=[(0, 0), (.5, .012), (.7, .035), (.85, .08), (.95, .14)], rr=.08, ridge=(a - .06, b + .20), ridge_deg=40, xmax=.95, lid_f=[(0, a - .02), (.8, a - .02)], lid_r=[(.82, b + .093), (.70, b + .058), (.50, b + .036), (0, b + .024)], lid_rad=.05, panes={}, trim=dict(clad=dict(at=[("r", 0, .3), ("r", .70, .3), ("s", -2.30, .3), ("s", -2.30, .60), ("r", .7, .66), ("r", 0, .66)], r=0, m="car_trim", off=.008)),
        cuts=[dict(at=[("r", .735, .68), ("r", .735, zt - .014)], r=0)], open={}, lamps=dict(tail=dict(kind="tail", r=.02, at=[("r", .775, .74), ("s", -2.74, .74), ("s", -2.73, 1.10), ("r", .775, 1.10)], light=[dict(at=[("r", .845, .98), ("r", .845, 1.07)], w=.09)], white=[[("r", .785, .755), ("s", -2.75, .755), ("s", -2.75, .85), ("r", .785, .85)]], amber=[]))))
    B.m = "car_paint"; hole = Polygon(rrect(1.50, 1.78, .05, q(3, 1, 0), (0, (a + b) / 2 + .005))); skin = B.sh.skin
    def cut(kk, ch, g, m, *A, **K): return skin(kk, ch, g.difference(hole) if ch == "t" else g, m, *A, **K)
    B.sh.skin = cut; B.build(k); r = np.array(shapely.geometry.polygon.orient(hole, 1).exterior.coords)[:-1]; n = len(r)
    with k.ao(.55 if k.L else None): k.tris("car_trim", np.r_[np.c_[r, np.full(n, zt - .006)], np.c_[r, np.full(n, .70)]], [(i, (i + 1) % n, n + (i + 1) % n, n + i) for i in range(n)], 50); k.flat(hole, .70, "car_trim")
    if k.L < 2:
        for x in (-1, 1):
            k.box((x * (w - .10), (a + b) / 2 - .02, zt + .004), (.11, a - b - .22, .022), "car_trim", .008, q(1, 0)); k.box((x * .55, -1.545, .80), (.40, .95, .20), "car_trim", .05, q(1, 0))
        k.box((0, b - .045, .56), (1.62, .14, .13), "car_trim", .03, q(2, 0))
        with k.both(): B.sh.strip(k, "t", [(.737, b + .026), (.737, b + .116)], .006, "veh_gap", .0008, h=.01, tol=.0004)               # gap beside the tailgate, seen from above
        with k.ghost(): plate(k, (0, b - .010, .815), 180, -2); k.box((0, b - .002, 1.02), (.16, .012, .05), "veh_gloss_black", .006, q(1, 0))
        for y in np.linspace(b + .3, a - .2, 5): k.box((0, y, .706), (1.38, .06, .012), "car_trim", 0, 0)
        for x in (-.30, .30): k.tube([(x * 2.15, a - .05, zt + .0), (x * 1.95, a - .12, 1.72), (0, a - .12, 1.74)], .028, "veh_gloss_black", q(8, 5), .12, q(4, 2), caps=(True, False))
    k.box((0, -.9, .42), (1.1, 3.6, .14), "veh_chassis", 0, 0)
    for n, x, y in (("fr", 1, c.yf), ("fl", -1, c.yf), ("rr", 1, c.yr), ("rl", -1, c.yr)): wheel(k, n, x * sp["track"] / 2, y, .385, sp["tw"], sp["rim"], sp["wheel"])


class Cab(Box):
    m = "car_paint"


def lorry(k, W, yf, H, zb, R, big, y1, axles, paint="car_paint", back=0):
    """cab, frame and running gear; returns the height of the frame's upper edge. y1 = rear end of the frame, axles = [y, …] of the rear, back = tanks and batteries that much further to the rear"""
    c = Cab(cab(W, yf, H, zb, R, big)); c.m = paint; q = k.q; w = W / 2; ax = c.sp["ax"]; y0 = c.sp["y0"]; c.build(k); zt = R * 2 + .02 if big else .92; h = .24
    for x in (-.40, .40): k.box((x, (yf - .5 + y1) / 2, zt - h / 2), (.08, yf - .5 - y1, h), "veh_chassis", 0, 0)
    if k.L < 2:
        for y in np.linspace(y0 - .1, y1 + .05, 6): k.box((0, y, zt - h / 2), (.74, .09, h * .7), "veh_chassis", 0, 0)
        with k.ao(.55): k.box((0, (yf - .35 + y0) / 2, zb + .42), (W - .2, yf - .5 - y0, .05), "veh_cabin", 0, 0); [seat(k, (x, y0 + .42, zb + .50)) for x in (-w * .55, w * .55)]; k.box((0, yf - .62, zb + .78), (W - .3, .42, .36), "veh_cabin", .07, q(1, 0)); steering(k, (-w * .55, yf - .92, zb + 1.02), .23, 50); k.box((0, y0 + .10, (zb + H) / 2 + .1), (W - .16, .04, H - zb - .5), "veh_headliner", 0, 0); k.box((0, (yf - .9 + y0) / 2, H - .12), (W - .4, yf - 1.1 - y0, .04), "veh_headliner", 0, 0)
        for sg in (-1, 1):
            for z_, o in ((zb - .08, .0), (zb - .34, .06)) if big else ((zb - .10, 0),): k.box((sg * (w - .17 - o), yf - .66, z_), (.28, .42, .05), "car_trim", .012, q(1, 0))
            if big: k.box((sg * (w - .20), yf - .43, zb - .19), (.34, .035, .40), "car_trim", .012, q(1, 0)); k.box((sg * (w - .37), yf - .66, zb - .19), (.03, .44, .40), "car_trim", 0, 0)
            a = np.array((sg * (w - .05), yf - .52, lerp(zb, H, .84))); k.tube([a, a + (sg * .16, .12, .02), a + (sg * .20, .14, -.10)], .015, "car_trim", q(8, 4), .05, q(3, 1)); k.box(a + (sg * .22, .15, -.38), (.20, .11, .44), "car_trim", .04, q(2, 0)); k.box(a + (sg * .22, .092, -.38), (.17, .006, .40), "mirror_silver", 0, 0); k.box(a + (sg * .22, .15, -.74), (.20, .11, .20), "car_trim", .04, q(2, 0))
            S = lambda y, z: c.sh.pos("w", c.side([(y, z)]))[0] * (sg, 1, 1); p = S(y0 + .36, lerp(zb, H, .42)); handle(k, p, (sg, 0, 0), l=.17, m="car_trim")
            # mudguards, tank, side guard
            for ya in axles if len(axles) < 2 else [sum(axles) / 2]:
                rr = R + .07; g = [(ya + rr * cos(a), R + rr * sin(a)) for a in np.linspace(rad(15), rad(165), q(9, 5))] if len(axles) < 2 else [(axles[0] + rr * cos(a), R + rr * sin(a)) for a in np.linspace(rad(10), pi / 2, q(6, 3))] + [(axles[1] + rr * cos(a), R + rr * sin(a)) for a in np.linspace(pi / 2, rad(170), q(6, 3))]
                g = np.array(g); k.loft([np.c_[np.full(len(g) * 2, x), np.r_[g, g[::-1] * 1.0 + (0, .012)]] for x in (sg * (w - .60), sg * (w - .02))], "car_trim", angle=30)
            ye = max(axles) + R + .15; ya = ax - R - .2
            if sg > 0: k.box((sg * (w - .34), (y0 + ye) / 2 + .25 * (y0 - ye) - .1 - back, zt - .36), (.56, (y0 - ye) * .42, .52), "alu_silver" if big else "car_trim", .10, q(3, 1)); 
            else: k.box((sg * (w - .34), y0 - .55 - back, zt - .34), (.54, .62, .48), "car_trim", .03, q(1, 0)); k.cyl((sg * (w - .30), y0 - 1.05 - back, zt - .36), (sg * (w - .30), y0 - 1.75 - back, zt - .36), .17, "veh_disc", q(16, 8), ch=.03)
            for z_ in (.50, .76): k.box((sg * (w - .04), (y0 - .15 + ye) / 2, z_), (.03, y0 - .15 - ye, .10), "alu_silver", .008, q(1, 0))
            k.box((sg * (w - .22), y1 + .02, zt - .30), (.42, .05, .14), "car_trim", .01, 0); k.box((sg * (w - .16), y1 - .012, zt - .30), (.15, .02, .11), "taillight", .008, q(1, 0)); k.box((sg * (w - .305), y1 - .012, zt - .30), (.10, .02, .11), "veh_amber", .008, q(1, 0)); k.box((sg * (w - .16), min(axles) - R - .12, .42), (.40, .02, .46), "veh_mudflap", 0, 0)
        k.box((0, y1 + .075, zt - .30), (W - .50, .06, .09), "veh_chassis", .006, 0)
        for x in (-.40, .40): k.box((x, y1 + .10, (.46 + zt - .20) / 2), (.07, .06, zt - .20 - .46), "veh_chassis", 0, 0)
        k.box((0, y1 + .06, .50), (W - .1, .08, .12), "car_trim", .012, q(1, 0)); plate(k, (0, y1 - .012, zt - .33), 180, 0); plate(k, (0, yf + .008, lerp(zb, H, .06)), 0, 0)
        for x in (-w * .42, w * .30): Q = c.sh.pos("w", c.front([(abs(x) + .34, lerp(zb, H, .505)), (abs(x) + .30, lerp(zb, H, .52)), (abs(x), lerp(zb, H, .485))])); Q[:, 0] *= np.sign(x); wiper(k, Q[0] + (0, .01, .02), Q[0] + (-.62 * np.sign(x) * np.sign(x) if x > 0 else .62, .03, .06), Q[2], (0, 1, .15))
    else: k.box((0, (y0 + y1) / 2, (zt + .30) / 2 + .05), (W - .5, y0 - y1, zt - .30), "veh_chassis", 0, 0); [k.box((x * (w - .15), y1 - .01, zt - .30), (.2, .02, .12), "taillight", 0, 0) for x in (-1, 1)]
    for sg, n in ((1, "r"), (-1, "l")):
        heavy_wheel(k, "f" + n, sg, ax, R, None, False, track=w - .16, w=.29 if big else .22, rim=.292 if big else .222, m="veh_rim_white" if not big else "veh_alloy")
        for i, ya in enumerate(axles): heavy_wheel(k, f"{i + 1}{n}", sg, ya, R, None, True, track=w - .16, w=.27 if big else .21, rim=.292 if big else .222, m="veh_rim_white" if not big else "veh_alloy")
    return zt, y0, c


def truck_box(k):
    W, H, yf, y1 = 2.20, 2.42, 3.05, -4.10; zt, y0, c = lorry(k, W, yf, H, .52, .39, False, y1, [-1.92]); q = k.q; w, a, b, z0, z1 = 1.14, y0 - .10, y1 - .02, zt + .10, 3.22
    for y in np.arange(a - .3, b, -.6): k.box((0, y, zt + .05), (2.1, .08, .10), "veh_chassis", 0, 0) if k.L < 2 else None
    with k.ao(.97): k.box((0, (a + b) / 2, (z0 + z1) / 2), (2 * w, a - b, z1 - z0), "veh_box_white", .012, q(1, 0, 0))          # its corners lie under the edge profiles, shade taken there would darken the whole side
    if k.L < 2:
        e = .045; m = "alu_silver"
        for x in (-1, 1):
            for y in (a, b): k.box((x * (w - e / 2 + .006), y - (e / 2 - .006) * (1 if y == a else -1), (z0 + z1) / 2), (e, e, z1 - z0 + .01), m, .008, q(1, 0))
            for z in (z0, z1): k.box((x * (w - e / 2 + .006), (a + b) / 2, z - (e / 2 - .006) * (1 if z == z1 else -1)), (e, a - b + .008, e), m, .008, q(1, 0))
            k.box((x * (w + .003), (a + b) / 2, z0 + .10), (.012, a - b - .1, .09), m, .003, 0)
            for y in np.linspace(a - .4, b + .4, 4): k.box((x * (w + .010), y, z0 + .03), (.012, .09, .035), "veh_amber", .004, 0)
        for z in (z0, z1):
            for y in (a, b): k.box((0, y - (e / 2 - .006) * (1 if y == a else -1), z - (e / 2 - .006) * (1 if z == z1 else -1)), (2 * w + .008, e, e), m, .008, q(1, 0))
        k.box((0, b - .004, (z0 + z1) / 2), (.012, .006, z1 - z0 - .1), "veh_gap", 0, 0)
        for x in (-.72, -.18, .18, .72):
            k.cyl((x, b - .030, z0 + .05), (x, b - .030, z1 - .05), .013, "steel_galv", q(8, 5)); k.box((x, b - .03, z0 + .55), (.05, .03, .10), "steel_galv", .006, 0)
            for z in (z0 + .06, z0 + .9, z1 - .5, z1 - .06): k.box((x, b - .02, z), (.07, .035, .04), "steel_galv", .004, 0)
        for x in (-1, 1): k.box((x * (w - .12), b - .008, z1 - .02), (.10, .02, .03), "veh_red", .004, 0); k.box((x * (w - .15), a + .01, z1 - .02), (.08, .02, .03), "veh_white_lens", .004, 0)
        k.box((0, a + .16, z1 - .42), (1.35, .34, .62), "veh_box_white", .05, q(2, 0)); k.box((0, a + .335, z1 - .42), (1.1, .012, .42), "veh_gap", 0, 0)
        for z in np.linspace(z1 - .60, z1 - .24, 7): k.box((0, a + .342, z), (1.094, .016, .03), "car_trim", 0, 0, rx=25)


def truck_tipper(k):
    W, H, yf, y1 = 2.50, 3.02, 4.05, -4.35; zt, y0, c = lorry(k, W, yf, H, .72, .52, True, y1, [-1.55, -2.92]); q = k.q; m = "veh_tipper_grey"; a, b, z0, z1 = y0 - .22, y1 - .25, zt + .16, 2.62; w, w0 = 1.25, 1.02
    for x in (-.42, .42): k.box((x, (a + b) / 2, zt + .08), (.12, a - b - .2, .14), m, 0, 0)
    sec = lambda o, top: [(-w + o, top), (-w + o, z0 + .34 + o * .3), (-w0 + o, z0 + o), (w0 - o, z0 + o), (w - o, z0 + .34 + o * .3), (w - o, top)]
    A, B = sec(0, z1), sec(.045, z1); O = np.array(A + B[::-1]); k.loft([np.c_[O[:, 0], np.full(len(O), y), O[:, 1]] for y in (a, b + .08)], m, angle=30)
    F = np.array(A); th = .05; k.loft([np.c_[F[:, 0], np.full(len(F), y), F[:, 1]] for y in (a + .002, a - th)], m, angle=30); k.loft([np.c_[F[:, 0] * .985, np.full(len(F), y), F[:, 1] + (0, 0, .0, .0, 0, 0)] for y in (b + .078, b + .02)], m, angle=30)
    with k.ao(.5): k.loft([np.array([(x, y, z) for x, z in [(-1.16, z1 - .28), (1.16, z1 - .28), (1.16, z1 - .30), (-1.16, z1 - .30)]]) for y in (a - .06, b + .09)], "veh_tipper_load", angle=30) if k.L > 1 else heap(k, a - .06, b + .09, z1 - .33)
    # canopy over the cab
    L = [(-1.18, 0), (1.18, 0), (1.18, .05), (-1.18, .05)]; k.loft([[(x, a + .0, z1 - .02 + z) for x, z in L], [(x * .97, a + .55, z1 + .42 + z) for x, z in L], [(x * .92, a + 1.35, z1 + .46 + z) for x, z in L]], m, angle=30)
    for sg in (-1, 1): k.tris(m, [(sg * 1.18, a + .0, z1 - .02), (sg * 1.145, a + .55, z1 + .45), (sg * 1.18, a - .55, z1 - .02), (sg * 1.14, a - .0, z1 - .02), (sg * 1.105, a + .55, z1 + .45), (sg * 1.14, a - .55, z1 - .02)], [(0, 1, 2)[::-sg], (3, 4, 5)[::sg], (1, 2, 5, 4)[::sg], (0, 1, 4, 3)[::-sg]], 20)
    if k.L < 2:
        for sg in (-1, 1):
            for y in np.linspace(a - .10, b + .16, 8): k.loft([[(sg * x, y + d, z) for x, d, z in p] for p in ([(w - .002, -.05, z1 - .10), (w - .002, .05, z1 - .10), (w + .055, .035, z1 - .12), (w + .055, -.035, z1 - .12)], [(w - .002, -.05, z0 + .36), (w - .002, .05, z0 + .36), (w + .055, .035, z0 + .38), (w + .055, -.035, z0 + .38)], [(w0 + .02, -.05, z0 + .01), (w0 + .02, .05, z0 + .01), (w0 + .075, .035, z0 - .02), (w0 + .075, -.035, z0 - .02)])], m, angle=30)
            k.box((sg * (w + .02), (a + b) / 2, z1 - .05), (.12, a - b, .12), m, .015, q(1, 0)); k.cyl((sg * (w - .05), b + .02, z1 + .02), (sg * (w + .10), b + .02, z1 + .02), .045, "veh_chassis", q(12, 6))
        for x in (-.8, 0, .8): k.box((x, b + .0, (z0 + z1) / 2 + .05), (.10, .07, z1 - z0 - .25), m, .012, q(1, 0))
        k.box((0, b + .0, z1 - .06), (2.4, .10, .12), m, .015, q(1, 0)); k.box((0, b + .0, z0 + .08), (2.05, .10, .12), m, .015, q(1, 0)); k.cyl((0, a + .16, zt - .02), (0, a + .16, z1 - .25), .10, "veh_chassis", q(16, 8)); k.cyl((0, a + .16, z1 - .25), (0, a + .16, z1 + .05), .075, "chrome", q(14, 8))


def heap(k, y0, y1, z):
    """gravel load: low cone rows"""
    n, m = k.q(14, 7), k.q(8, 4); r = np.random.default_rng(5); P = np.array([[(lerp(-1.17, 1.17, j / m), lerp(y0, y1, i / n), z + .34 * (1 - (2 * j / m - 1) ** 2) * (.55 + .45 * abs(sin(3.1 * i / n * pi))) * min(1, 6 * min(i, n - i) / n) + (r.random() - .5) * .05) for j in range(m + 1)] for i in range(n + 1)]); k.grid(P, "veh_tipper_load", angle=70, flip=False)


def truck_crane(k):
    W, H, yf, y1 = 2.50, 2.92, 4.15, -4.35; zt, y0, c = lorry(k, W, yf, H, .72, .50, True, y1, [-2.05], back=.65); q = k.q; a, b, z = y0 - 1.15, y1 - .10, zt + .20; k.box((0, (a + b) / 2, z - .06), (2.48, a - b, .12), "veh_chassis", .01, 0); o = "veh_crane"
    for x in (-.42, .42): k.box((x, (a + b) / 2, zt + .05), (.12, a - b - .1, .12), "veh_chassis", 0, 0)
    n = q(9, 1, 1); wd = (2.42 / n)
    for i in range(n): k.box((-1.21 + (i + .5) * wd, (a + b) / 2, z + .018), (wd - q(.008, 0), a - b - .06, .036), "wood_pallet" if "wood_pallet" in MAT else "wood_oak", .004 if k.L == 0 else 0, 0, tint=(.62 + .1 * (i % 3), .58 + .08 * (i % 2), .52))
    for x in (-1, 1): k.box((x * 1.235, (a + b) / 2, z + .20), (.035, a - b, .40), "alu_silver", .008, q(1, 0)); [k.box((x * 1.262, y, z + .16), (.03, .07, .50), "veh_chassis", .006, 0) for y in np.linspace(a - .05, b + .05, 5)] if k.L < 2 else None
    k.box((0, b + .0, z + .20), (2.5, .035, .40), "alu_silver", .008, q(1, 0)); k.box((0, a, z + .545), (2.5, .05, 1.11), "veh_tipper_grey", .01, q(1, 0))
    if k.L < 2: [k.box((x, a - .035, z + .55), (.05, .03, 1.06), "veh_tipper_grey", 0, 0) for x in np.linspace(-1.05, 1.05, 6)]
    # loader crane, folded behind the cab
    yc = (y0 + a) / 2 - .02; k.box((0, yc, zt + .16), (2.3, .42, .34), o, .03, q(1, 0)); k.cyl((0, yc, zt + .3), (0, yc, zt + 1.75), .19, o, q(18, 10, 6), r2=.15); k.box((0, yc, zt + 1.80), (.34, .36, .36), o, .05, q(1, 0))
    k.loft([[(x, yc + d, zt + h) for d, h in ((-.12, 1.72 + e), (.12, 1.72 + e), (.12, 2.02 + e), (-.12, 2.02 + e))] for x, e in ((-1.12, -.42), (.15, .06))], o, angle=30); k.loft([[(x, yc + d + .02, zt + h) for d, h in ((-.10, e), (.10, e), (.10, .24 + e), (-.10, .24 + e))] for x, e in ((-1.14, 1.22), (1.05, .62))], o, angle=30)
    if k.L < 2:
        k.cyl((.10, yc - .16, zt + .75), (-.62, yc - .16, zt + 1.72), .07, "veh_chassis", q(12, 6)); k.cyl((-.95, yc + .15, zt + 1.62), (.2, yc + .15, zt + 1.18), .05, "chrome", q(12, 6)); k.cyl((-1.13, yc - .16, zt + 1.42), (-1.13, yc + .16, zt + 1.42), .10, "veh_chassis", q(14, 8)); k.tube([(1.02, yc + .02, zt + .66), (1.06, yc + .02, zt + .45), (1.0, yc + .02, zt + .38)], .022, "veh_disc", q(8, 5), .05)
        for x in (-1, 1): k.box((x * 1.10, yc, zt - .15), (.14, .20, .80), o, .02, q(1, 0)); k.cyl((x * 1.10, yc, zt - .55), (x * 1.10, yc, zt - .62), .11, "veh_chassis", q(14, 8), ch=.01); k.box((x * 1.16, yc - .22, zt + .45), (.10, .10, .36), "car_trim", .01, 0)
        for i in range(4): k.box((-.06 + i * .04, yc - .20, zt + .62), (.022, .03, .16), "veh_chassis", .004, 0)


HEAVY = dict(pickup=pickup, metronit=metronit, truck_box=truck_box, truck_tipper=truck_tipper, truck_crane=truck_crane)
