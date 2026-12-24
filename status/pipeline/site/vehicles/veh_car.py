"""Car bodies from side, front and top profiles. `Car(spec)` turns a dictionary of curves into a blended surface and builds all panels, glass, lamps, cabin and wheels
for one level of detail. The dictionaries of the single cars are in veh_cars.py.

Curves of a spec (metres; y forward from the middle between the axles, z up from the road)
  top   [(y, z)]  bonnet, waist and boot lid in the middle of the car        roof [(y, z)]  windscreen, roof and rear window in the middle
  nose  [(z, y)]  front in the middle                                        tail [(z, y)]  rear in the middle;  gate [(z, y)] steep rear end of the cabin (hatchbacks, vans)
  plan  [(y, x)]  half width at the widest height                            sect [(z, d)]  how far the flank stands back from it
  gh    [(z, x)]  half width of the cabin by height, ghp [(y, dx)] along y    bowf, bowr [(x, dy)]  how front and rear curve back towards the corners
  dlo   [(y, z)]  outline of the side windows                                 lid [(x, y)]  outline of bonnet .. boot lid seen from above (ridge = follow the pillars between ya and yb)
"""
from veh_parts import *


class Car:
    def __init__(s, sp):
        s.sp = sp; g = lambda k, d=None: sp.get(k, d); s.wb = sp["wb"]; s.yf, s.yr = s.wb / 2, -s.wb / 2; s.R = sp["R"]
        C = lambda k, sm, d=None: curve(sp.get(k, d), sm); s.top, s.roof, s.nose, s.tail = C("top", g("sm_top", .05)), C("roof", g("sm_roof", .055)), C("nose", .022), C("tail", .02); s.gate = C("gate", .03) if g("gate") else None; s.plan, s.sect, s.gh, s.ghp = C("plan", .12), C("sect", .022), C("gh", .03), C("ghp", .12, [(0, 0)])
        s.bowf, s.bowr = C("bowf", .05), C("bowr", .05); s.bowg = C("bowg", .05, [(0, 0), (.3, .008), (.5, .03), (.65, .07), (.9, .16)]); s.rt, s.rg, s.ru = C("rt", .06), C("rg", .06), C("ru", .06, [(0, .02)]); s.zb = C("zb", .05); s.rise = C("rise", .15, [(0, 0)]); s.cr = C("crown", .1, [(0, .12)]); s.crr = C("crownr", .1, [(0, .12)]); s.kw = C("wrap", .15, [(-1, -.25), (1, .33)])
        d = lambda f, q, h=.004: 1 / np.sqrt(1 + ((f(q + h) - f(q - h)) / (2 * h)) ** 2)
        T = np.linspace(-4, 4, 1600); s._ct, s._cr = d(s.top, T, .01), d(s.roof, T, .01); X = np.linspace(0, 1.4, 300); s._cf, s._cb, s._cg = d(s.bowf, X), d(s.bowr, X), d(s.bowg, X); s.T, s.X = T, X
        s.feat = [dict(f, line=curve(f["line"], .08)) for f in g("feat", [])]; s.arc = g("arch", s.R + .035)
        s.sh = Shell(s.F, g("xc", .45), g("cyf"), g("cyr"), g("cR", .43), 1.4, g("ztop", 2.2)); s.S = s.outline()

    # ------------------------------------------------------------ the surface
    def F(s, P):
        x, y, z = np.abs(P[..., 0]), P[..., 1], P[..., 2]; sp = s.sp; zr = z - s.rise(y); X = s.plan(y) - s.sect(zr); x2 = x * x
        for f in s.feat:
            q = z - f["line"](y); w = sstep(f["y0"], f["y0"] + f.get("fade", .3), y) * (1 - sstep(f["y1"] - f.get("fade", .3), f["y1"], y))
            if f.get("s"): X = X - w * f["s"] * softplus(q, f.get("k", .005))
            if f.get("dent"): a, c, b = f["dent"]; X = X - w * a * np.exp(-((q - c) / b) ** 2)
            if f.get("edge"): a, k, b = f["edge"]; X = X + w * a / (1 + np.exp(-q / k)) * np.exp(-np.maximum(q, 0) / b)
        fl = sp.get("flare", (.010, .06, .06))
        for ya in (s.yf, s.yr): d = np.sqrt((y - ya) ** 2 + (z - s.R) ** 2) - s.arc; X = X + fl[0] * np.exp(-(np.maximum(d - .01, 0) / fl[1]) ** 2) * sstep(-.10, -.02, d + .02) * (1 - sstep(.0, .25, z - s.R - s.arc))
        a = (x - X) * .97; f = (y - s.nose(z) + s.bowf(x)) * np.interp(x, s.X, s._cf); r = (s.tail(z) + s.bowr(x) - y) * np.interp(x, s.X, s._cb); t = (z - s.top(y) + s.cr(y) * x2)
        for h in sp.get("bulge", ()): t = t - h["h"] * sstep(-h["w"], h["w"], x - np.interp(y, *h["x"])) * sstep(h["y0"] - .15, h["y0"] + .15, y)
        t = t * np.interp(y, s.T, s._ct); low = smax(smax(a, f, sp.get("rf", .16)), r, sp.get("rr", .14)); low = smax(low, t, s.rt(y)); low = smax(low, s.zb(y) - z, sp.get("rb", .03))
        Y = y + x2 * s.kw(y); g = (z - s.roof(Y) + s.crr(y) * x2) * np.interp(Y, s.T, s._cr); u = smax((x - s.gh(z) - s.ghp(y)) * .95, g, s.rg(y))
        if s.gate is not None: u = smax(u, (s.gate(z) + s.bowg(x) - y) * np.interp(x, s.X, s._cg), sp.get("rgate", .07))
        return smin(low, u, s.ru(y))

    # ------------------------------------------------------------ helpers
    def ridge(s, y, deg):
        """half width at which the cross-section at y has turned by deg from the vertical (outer edge of screens and roof)"""
        y = np.atleast_1d(y); x = np.linspace(.12, s.sp.get("xmax", .9), 90); U = np.stack(np.broadcast_arrays(x[None], y[:, None]), -1); P = s.sh.pos("t", U); N = s.sh.nrm(P).reshape(len(y), len(x), 3); a = np.degrees(np.arctan2(N[..., 0], N[..., 2])); d = np.interp(y, *zip(*sorted(deg))) if np.ndim(deg) else np.full(len(y), deg); out = []
        for i in range(len(y)): k = np.nonzero(a[i] > d[i])[0]; j = k[0] if len(k) else len(x) - 1; out.append(x[j] if j == 0 else np.interp(d[i], [a[i, j - 1], a[i, j]], [x[j - 1], x[j]]))
        return np.array(out)
    def outline(s):
        """edge between the middle panels (bonnet, screens, roof, boot lid) and the sides, seen from above, from the front to the rear"""
        sp = s.sp; ya, yb = sp["ridge"]; y = np.linspace(ya, yb, 26); x = s.ridge(y, sp.get("ridge_deg", 32)); x = np.convolve(np.r_[2 * x[0] - x[3:0:-1], x, 2 * x[-1] - x[-2:-5:-1]], np.array([1, 3, 6, 7, 6, 3, 1]) / 27, "valid"); m = np.stack([x, y], 1); f, r = np.array(sp["lid_f"], float), np.array(sp["lid_r"], float); A = fillet(np.concatenate([f, m[:1]]), sp.get("lid_rad", .07), 4)[:-1]; B = fillet(np.concatenate([m[-1:], r]), sp.get("lid_rad_r", sp.get("lid_rad", .07)), 4)[1:]; q = np.concatenate([A, m, B]); d = np.linalg.norm(np.diff(q, axis=0), axis=1); return q[np.r_[True, d > .004]]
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
        """points marked by their view: ('s', y, z), ('f', x, z), ('r', x, z)"""
        return np.concatenate([dict(s=s.side, f=s.front, r=s.rear)[p[0]]([p[1:]]) for p in pts])
    def poly(s, pts, r=.0, seg=3): q = s.chart(pts) if isinstance(pts[0][0], str) else np.asarray(pts, float); return Polygon(fillet(q, r, seg, True) if np.ndim(r) or r > 0 else q).buffer(0)
    def seam(s): P = s.sh.pos("t", s.S); return np.stack([s.sh.of(P), P[:, 2]], 1), P

    # ------------------------------------------------------------ building
    def build(s, k):
        sp, sh = s.sp, s.sh; L = k.L; q = k.q; T = dict(h=q(.035, .10, .3), tol=q(.0007, .0035, .015), ang=q(7, 16, 40), lmax=q(.22, .6, 1.6)); s.T_ = T; gap = sp.get("gap", .0045); lip = q((.0022, .010), None, None); s.gap = gap; line = s.S; Sw, Sp = s.seam(); zmax = float(Sp[:, 2].max()) + .02
        zl = lambda t: np.interp(t, *zip(*sp["bottom"])) if "bottom" in sp else None
        # chart points
        PW = sh.points("w", (0, sp.get("zlow", .15), sh.t5, zmax), *q((.0007, 2.6, .20, .004, 11), (.004, 9, .45, .02, 7), (.02, 40, .9, .1, 3)))
        xm = float(s.S[:, 0].max()) + .02; PT = sh.points("t", (0, float(s.S[:, 1].min()) - .02, xm, float(s.S[:, 1].max()) + .02), *q((.0007, 2.6, .20, .006, 10), (.004, 9, .45, .03, 6), (.02, 40, .9, .1, 3)))
        # ---- flank ring: sides, front and rear below and outside of the outline
        low = [(t, z) for t, z in s.lower()]; ring = np.concatenate([np.array(low), Sw[::-1]]); W = Polygon(ring).buffer(0); W0 = W
        for ya in (s.yf, s.yr): W = W.difference(s.arch(ya, s.arc))
        dlo = Polygon(s.side(fillet(sp["dlo"], sp.get("dlo_r", .03), q(4, 2, 1), True))).buffer(0); s.dlo = dlo; holes = [dlo]; s.items = []
        lamp = {n: s.poly(v["at"], v.get("r", .015), q(3, 2, 1)) for n, v in sp["lamps"].items()}; s.lamp = lamp; holes += list(lamp.values()); cut = {n: s.poly(v["at"], v.get("r", .02), q(3, 2, 1)) for n, v in sp.get("open", {}).items()}; holes += list(cut.values()); trim = {n: s.poly(v["at"], v.get("r", .0), 2) if "at" in v else s.trimpoly(v, W0) for n, v in sp.get("trim", {}).items()}
        body = W.difference(unary_union(holes)); tr = unary_union([g for g in trim.values()]) if trim else None
        cuts = [s.chart(c) if isinstance(c[0][0], str) else s.side(c) for c in sp.get("cuts", [])]; cuts = [fillet(c, sp.get("cut_r", .05), 4) for c in cuts]; s.cuts = cuts
        if tr is not None: body = body.difference(tr.buffer(-.0005))
        mid = lambda m: (m[:, 0] < 1e-4) | (m[:, 0] > sh.t5 - 1e-4) | (np.abs(shapely.distance(shapely.points(m), W0.exterior)) < 1e-4) & (m[:, 1] < sp.get("open_z", .5))
        seam_open = lambda m: (m[:, 0] < 1e-4) | (m[:, 0] > sh.t5 - 1e-4)
        with k.both():
            if L == 0: body = body.difference(unary_union([LineString(c).buffer(gap / 2, cap_style="flat", join_style="round", quad_segs=2) for c in cuts])) if cuts else body
            sh.skin(k, "w", body.buffer(-gap / 2 if L == 0 else 0) if False else body, "car_paint", PW, lip=lip, open_=seam_open, **T)
            if tr is not None:
                for n, g in trim.items(): v = sp["trim"][n]; sh.skin(k, "w", g.intersection(W).difference(unary_union(holes)), v.get("m", "car_trim"), PW, off=v.get("off", .002), lip=q((.0025, .008), None, None), open_=seam_open, **T)
            for c in cuts:
                if L == 0: sh.strip(k, "w", c, gap + .012, "veh_gap", -.0085, tol=.0015)
                elif L == 1: sh.strip(k, "w", c, gap + .002, "veh_gap", .0012, tol=.003, lmax=.5)
            s.centre(k, PT, line); s.windows(k, PW); s.lamps(k, PW); s.openings(k, PW, cut)
            if L < 2: s.wells(k)
        s.wheels(k); s.under(k)
        if L < 2: s.cabin(k); s.extras(k)
        return s

    def lower(s):
        """lower edge of the flank in the chart"""
        t = np.linspace(0, s.sh.t5, 60); return [(a, float(z)) for a, z in zip(t, s.low(t))]
    def low(s, t):
        y = np.interp(t, [0, s.sh.t1, s.sh.t2, s.sh.t3, s.sh.t4, s.sh.t5], [s.sh.yf + .4, s.sh.yf + .3, s.sh.yf, s.sh.yr, s.sh.yr - .3, s.sh.yr - .4]); return s.zb(y) + s.sp.get("rb", .03) * .35
    def arch(s, ya, r, down=True):
        a = np.linspace(-.22, pi + .22, 26); p = np.stack([s.sh.ts(ya) + r * np.cos(a), s.R + r * np.sin(a)], 1); p = np.concatenate([p, [(p[-1, 0] + .01, -.1), (p[0, 0] - .01, -.1)]]); return Polygon(p)
    def trimpoly(s, v, W):
        """arch and sill mouldings"""
        g = []; w = v["w"]
        for ya in (s.yf, s.yr): g.append(s.arch(ya, s.arc + w).intersection(sbox(-1, v.get("z0", 0), 20, 5)))
        if v.get("sill"): g.append(sbox(s.sh.ts(s.yf), -1, s.sh.ts(s.yr), v["sill"]))
        if v.get("bumper"): f, r = v["bumper"]; g += [sbox(-1, -1, s.sh.ts(s.yf), f), sbox(s.sh.ts(s.yr), -1, 20, r)]
        return unary_union(g).intersection(W).buffer(.02).buffer(-.02).intersection(W)

    def centre(s, k, PT, line):
        """bonnet, scuttle, windscreen, roof, rear window, boot lid"""
        sp, sh, q, L, T = s.sp, s.sh, k.q, k.L, s.T_; g = s.gap; O = Polygon(np.concatenate([line, [(0, line[-1, 1]), (0, line[0, 1])]])).buffer(0); O = O.buffer(-g / 2 if L < 2 else 0, join_style="mitre"); O = unary_union([O, O.intersection(sbox(0, -9, .3, 9)).buffer(0)]).union(sbox(0, line[-1, 1] + g / 2, .02, line[0, 1] - g / 2)); lip = q((.0022, .010), None, None); op = lambda m: m[:, 0] < 1e-4
        band = lambda f, y0, y1: O.intersection(Polygon([(0, f(0, y0)), *[(x, f(x, y0)) for x in np.linspace(.05, 1.1, 12)], *[(x, f(x, y1)) for x in np.linspace(1.1, .05, 12)], (0, f(0, y1))]).buffer(0))
        fw = lambda x, y: y - x * x * sp.get("wrap_line", .30); fr = lambda x, y: y + x * x * sp.get("wrap_line_r", .22); flat = lambda x, y: y - x * x * sp.get("roof_line", .10); yh, yc, yw, yt = sp["hood_y"], sp["scuttle_y"], sp["wind_y"], sp["roof_y"]
        paint = [band(fw, 9, yh)]; seal = []; glass = [band(fw, yc, yw)]; roof = [flat, yw, yt]
        rf = O.intersection(Polygon([(0, fw(0, yw)), *[(x, fw(x, yw)) for x in np.linspace(.05, 1.1, 12)], *[(x, fr(x, yt)) for x in np.linspace(1.1, .05, 12)], (0, yt)]).buffer(0)); edge = lambda p: p.difference(p.buffer(-.012).union(sbox(-1, -9, .001, 9))); cut = lambda p, a: p.intersection(p.buffer(-a).union(sbox(-1, -9, a * 1.5, 9).intersection(p.buffer(-a).union(p)))) if False else p
        sh.skin(k, "t", paint[0], "car_paint", PT, lip=lip, open_=op, **T); sh.skin(k, "t", band(fw, yh - g, yc + .002), "car_trim", PT, off=-.006, **T)
        rf2 = rf
        if sp.get("sunroof") and L < 2: a, b, c = sp["sunroof"]; so = Polygon(rrect(2 * c, a - b, .06, q(4, 1), (0, (a + b) / 2))).intersection(sbox(0, -9, 9, 9)); rf2 = rf.difference(so); sh.skin(k, "t", so.buffer(-.003).union(so.intersection(sbox(0, b + .003, .1, a - .003))), "veh_glass_far", PT, off=-.001, lip=q((.002, .008), None), open_=op, **T)
        sh.skin(k, "t", rf2, "car_paint", PT, lip=lip, open_=op, **T)
        if "deck_y" in sp:
            yb = sp["deck_y"]; glass.append(O.intersection(Polygon([(0, yt), *[(x, fr(x, yt)) for x in np.linspace(.05, 1.1, 12)], *[(x, fr(x, yb)) for x in np.linspace(1.1, .05, 12)], (0, yb)]).buffer(0))); lid = O.intersection(Polygon([(0, yb), *[(x, fr(x, yb)) for x in np.linspace(.05, 1.1, 12)], (1.1, -9), (0, -9)]).buffer(0)); hole = sp.get("bed"); sh.skin(k, "t", lid if hole is None else lid.difference(Polygon(rrect(2 * hole[2], hole[0] - hole[1], .03, 2, (0, (hole[0] + hole[1]) / 2)))), "car_paint", PT, lip=lip, open_=op, **T)
        for i, p in enumerate(glass):
            if L > 1: sh.skin(k, "t", p, "veh_glass_far", PT, off=-.003, **T); continue
            inner = p.buffer(-.006).union(p.intersection(sbox(0, p.bounds[1] + .006, .02, p.bounds[3] - .006))); b = sp.get("frit", .035); day = inner.buffer(-b).union(inner.intersection(sbox(0, inner.bounds[1] + b * 1.6, .06, inner.bounds[3] - b)))
            sh.skin(k, "t", p.difference(inner), "veh_seal", PT, off=-.004, **T); sh.skin(k, "t", inner.difference(day), "veh_gloss_black", None if L else PT, off=-.004, **T); sh.skin(k, "t", day, "glass_car", PT, off=-.0045, **T)
        # what shows in the joints
        if L < 2: sh.strip(k, "t", line, q(.022, .012), "veh_gap", q(-.0095, .0012), tol=q(.0015, .004), lmax=.4)
        if L == 0: sh.strip(k, "t", [(0, yh), *[(x, fw(x, yh)) for x in np.linspace(.05, .95, 10) if x < np.interp(yh, line[::-1, 1], line[::-1, 0]) - .01]], .03, "veh_gap", -.012)
        s.fw, s.fr = fw, fr

    def windows(s, k, PW):
        sp, sh, q, L, T = s.sp, s.sh, k.q, k.L, s.T_; dlo = s.dlo
        if L > 1:
            sh.skin(k, "w", dlo, "veh_glass_far", PW, off=-.003, **T); return
        bars = [Polygon(s.side([(a0, .3), (b0, .3), (b1, 2.6), (a1, 2.6)])) for a0, b0, a1, b1 in sp["posts"]]; B = unary_union(bars); inner = dlo.buffer(-.016); f = sp.get("frame")
        sh.skin(k, "w", dlo.difference(inner), f or "veh_seal", PW, off=-.002 if not f else .0015, lip=(.002, .006) if L == 0 else None, **T); post = inner.intersection(B); sh.skin(k, "w", post, "veh_gloss_black", None, off=-.003, **T); sh.skin(k, "w", inner.difference(B), "glass_car", None if L else PW, off=-.006, **T)
        for g in polys(inner.difference(B)):
            if L == 0: sh.skin(k, "w", g.difference(g.buffer(-.009)), "veh_seal", None, off=-.0045, **T)
        for y in sp.get("post_gap", ()): sh.strip(k, "w", s.side([(y[0], y[1]), (y[2], y[3])]), .006, "veh_gap", -.0022)
        # dark inside of the doors and pillars, seen through the other windows
        W = Polygon(np.concatenate([[(sh.ts(sp["cab"][0]), sp["cab"][2]), (sh.ts(sp["cab"][1]), sp["cab"][2])], [p for p in s.seam()[0][::-1] if sh.ts(sp["cab"][0]) < p[0] < sh.ts(sp["cab"][1])]])).buffer(0)
        with k.ao(.5): sh.skin(k, "w", W.difference(inner.difference(B)).buffer(-.004), "veh_cabin", None, off=-.045, flip=True, h=.12, tol=.004, ang=25, lmax=.5)

    def lamps(s, k, PW):
        sp, sh, q, L, T = s.sp, s.sh, k.q, k.L, s.T_
        for n, v in sp["lamps"].items():
            g = s.lamp[n]; kind = v["kind"]
            if L > 1: sh.skin(k, "w", g, {"head": "headlight", "tail": "taillight"}.get(kind, v.get("m", "veh_red")), None, off=-.002, **T); continue
            if kind == "plain": sh.skin(k, "w", g, v.get("m", "veh_red"), None, off=-.002, lip=q((.002, .006), None), **T); continue
            d = v.get("depth", .05); P0 = sh.on("w", np.array(g.exterior.coords)[:-1]); c = np.array(g.centroid.coords[0]); C, Nc = (a[0] for a in sh.eval("w", [c]))
            if kind == "head":
                if L == 0:
                    s.bowl(k, g, d, "veh_alloy_dark"); sh.skin(k, "w", g.buffer(-.0015), "veh_lens", None, off=-.0015, lip=(.002, .006), **T)
                    for u in v["bulbs"]: p, nn = (a[0] for a in sh.eval("w", s.chart([u[0]]))); dr = unit(np.array((.10, 1, -.02))); bulb(k, p - nn * .022 - np.array((0, .012, 0)), dr, u[1], "headlight" if len(u) < 3 else u[2])
                    for w in v.get("drl", ()): c = s.chart(w["at"]) if len(w["at"]) < 3 else fillet(s.chart(w["at"]), .02, 3); P, N = sh.eval("w", LineString(c).segmentize(.03).coords); k.sweep(P - N * .016, circle(w.get("r", .006), 6), "veh_drl", up=N, scale=np.linspace(1, w.get("end", .7), len(P)))
                else:
                    sh.skin(k, "w", g, "veh_alloy_dark", None, off=-.004, **T)
                    for u in v["bulbs"]: p, nn = (a[0] for a in sh.eval("w", s.chart([u[0]]))); r = circle(u[1] * .8, 8, s.chart([u[0]])[0]); sh.skin(k, "w", Polygon(r).intersection(g), "headlight" if len(u) < 3 else u[2], None, off=.001, **T)
                    for w in v.get("drl", ()): sh.strip(k, "w", s.chart(w["at"]), w.get("r", .006) * 2.2, "veh_drl", .0015)
            if kind == "tail":
                li = v.get("light", ()); red = g
                if L == 0:
                    s.bowl(k, g, .03, "veh_red"); sh.skin(k, "w", g.buffer(-.0015), "veh_lens_red", None, off=-.0015, lip=(.002, .006), **T)
                    for w in li: c = s.chart(w["at"]); c = fillet(c, .025, 3) if len(c) > 2 else c; P, N = sh.eval("w", LineString(c).segmentize(.03).coords); k.sweep(P - N * .010, [(-w["w"] / 2, -.005), (w["w"] / 2, -.005), (w["w"] / 2 - .003, .004), (-w["w"] / 2 + .003, .004)], "taillight", up=N)
                else:
                    sh.skin(k, "w", g, "veh_red", None, off=-.001, **T)
                    for w in li: sh.strip(k, "w", s.chart(w["at"]), w["w"], "taillight", .0015)
                for w in v.get("white", ()): sh.skin(k, "w", s.poly(w, .006).intersection(g), "veh_white_lens", None, off=.0008, lip=q((.0015, .002), None), **T)
                for w in v.get("amber", ()): sh.skin(k, "w", s.poly(w, .006).intersection(g), "veh_amber", None, off=.0008, lip=q((.0015, .002), None), **T)
    def bowl(s, k, g, d, m):
        """recess: walls from the rim inwards and a floor"""
        sh = s.sh; r = sh.ring("w", np.array(shapely.geometry.polygon.orient(g, 1).exterior.coords)[:-1], .04, .001); i = np.array(shapely.geometry.polygon.orient(g, 1).centroid.coords[0]); r2 = i + (r - i) * .93; P, N = sh.eval("w", r); Q, M = sh.eval("w", r2); Q = Q - M * d; n = len(r); k.tris(m, np.r_[P - N * .002, Q], [(j, (j + 1) % n, n + (j + 1) % n, n + j) for j in range(n)], 50); sh.skin(k, "w", Polygon(r2).buffer(0), m, None, off=-d)
    def openings(s, k, PW, cut):
        """grille and air intakes"""
        sp, sh, q, L, T = s.sp, s.sh, k.q, k.L, s.T_
        for n, g in cut.items():
            v = sp["open"][n]
            if L > 1: sh.skin(k, "w", g, "veh_gap" if v.get("kind") != "plate" else "car_paint", None, off=-.004, **T); continue
            d = v.get("depth", .035); sh.skin(k, "w", g.buffer(.004 if L == 0 else 0), v.get("back", "veh_gap"), None, off=-d if L == 0 else -.003, **{**T, "h": .1})
            if L == 0:
                r = sh.ring("w", np.array(shapely.geometry.polygon.orient(g, 1).exterior.coords)[:-1], .05, .001); P, N = sh.eval("w", r); a = np.arange(len(r)); b = np.roll(a, -1); ok = ~((r[a, 0] < 1e-4) & (r[b, 0] < 1e-4)); m = len(r); V = np.r_[P - N * .009, P - N * (d + .002)]; k.tris(v.get("wall", "car_trim"), V, [(x, y, m + y, m + x) for x, y in zip(a[ok], b[ok])], 50)
            x0, z0, x1, z1 = g.bounds
            if v.get("kind") == "slats":
                nz = v.get("n", 6)
                for i in range(1, nz): z = lerp(z0, z1, i / nz); l = LineString([(-1, z), (30, z)]).intersection(g); 
                for i in range(1, nz):
                    z = lerp(z0, z1, i / nz)
                    for l in (lambda e: e.geoms if hasattr(e, "geoms") else [e])(LineString([(-1, z), (30, z)]).intersection(g)):
                        if l.length < .03: continue
                        if L == 0: P, N = sh.eval("w", l.segmentize(.10).coords); k.sweep(P - N * v.get("in_", .016), [(-.012, -v.get("th", .010) / 2), (.010, -v.get("th", .010) / 2), (.012, 0), (.010, v.get("th", .010) / 2), (-.012, v.get("th", .010) / 2)], v.get("m", "veh_gloss_black"), up=(0, 0, 1), caps=(False, False)) if False else k.sweep(P - N * v.get("in_", .016), [(-v.get("th", .010) / 2, -.010), (v.get("th", .010) / 2, -.010), (v.get("th", .010) / 2 - .002, .007), (-v.get("th", .010) / 2 + .002, .007)], v.get("m", "veh_gloss_black"), up=N, caps=(False, False))
                        else: sh.strip(k, "w", np.array(l.coords), v.get("th", .010) * 1.2, v.get("m", "veh_gloss_black"), .001)
                for x in v.get("bars", ()):
                    if L == 0: P, N = sh.eval("w", s.front([(x, z0 + .004), (x, (z0 + z1) / 2), (x, z1 - .004)])); k.sweep(P - N * (v.get("in_", .016) + .003), [(-.004, -.010), (.004, -.010), (.003, .006), (-.003, .006)], v.get("m", "veh_gloss_black"), up=N, caps=(False, False))
            if v.get("frame"):
                m, w = v["frame"]; r = np.array(shapely.geometry.polygon.orient(g, 1).exterior.coords)[:-1]; r = r[~(r[:, 0] < 1e-4)] if x0 < 1e-3 else r; i0 = np.argmax(np.linalg.norm(np.diff(np.r_[r[-1:], r], axis=0), axis=1)) if x0 < 1e-3 else 0; r = np.roll(r, -i0, 0); r = np.r_[[(0, r[0, 1])], r, [(0, r[-1, 1])]] if x0 < 1e-3 else np.r_[r, r[:1]]
                if L == 0: P, N = sh.eval("w", LineString(r).simplify(.0008).segmentize(.08).coords); k.sweep(P, [(-w / 2, -.006), (w / 2, -.006), (w / 2 * .8, .003), (0, .0055), (-w / 2 * .8, .003)], m, up=N, closed=False, caps=(False, False), angle=50)
                else: sh.strip(k, "w", r, w, m, .0015)

    def wells(s, k):
        """dark wheel houses"""
        for ya in (s.yf, s.yr):
            a = np.linspace(-.25, pi + .25, k.q(13, 7)); r = s.arc + .012; y, z = ya - r * np.cos(a), s.R + r * np.sin(a); X = np.abs(s.sh.pos("w", np.stack([s.sh.ts(y), np.maximum(z, .25)], 1))[:, 0]) - .012; I = np.full(len(a), s.sp.get("well", .52)); k.grid(np.stack([np.stack([X, y, z], 1), np.stack([I, y, z], 1)]), "car_trim", angle=50); c = np.r_[np.stack([I, y, z], 1)]; k.tris("car_trim", c, [tuple(range(len(c)))[::-1]])
    def under(s, k):
        """floor pan: closes the body from below"""
        sp, sh = s.sp, s.sh; n = k.q(26, 14, 9); t = np.linspace(0, sh.t5, n); z = s.low(t); P = sh.pos("w", np.stack([t, z], 1)); P[0, 0] = P[-1, 0] = 0; ar = np.array([min(abs(p[1] - s.yf), abs(p[1] - s.yr)) < s.arc + .02 for p in P]); X = np.where(ar, np.minimum(P[:, 0], sp.get("well", .52)), P[:, 0]); V = np.c_[X, P[:, 1], P[:, 2] + .012]; o = np.argsort(-V[:, 1], kind="stable"); m = V * (-1, 1, 1); R = np.concatenate([V, m[::-1][1:-1]]); k.tris("veh_chassis" if k.L < 2 else "car_trim", np.c_[R[:, :2], np.full(len(R), float(z.min()) + .02 if k.L < 2 else float(z.min()))], [tuple(range(len(R)))])
        if k.L == 0:
            for q in sp.get("exhaust", ()): x, y, z, r = q; k.lathe([(r - .003, -.09), (r - .003, 0), (r, .002), (r + .001, -.002), (r + .001, -.12)][::-1], "chrome", 16, 40, (x, z, y) if False else (0, 0, 0)) if False else k.cyl((x, y + .14, z), (x, y, z), r, "chrome", 14, caps=False); k.cyl((x, y + .12, z), (x, y + .02, z), r - .004, "veh_gap", 14)
    def wheels(s, k):
        sp = s.sp
        for n, x, y in (("fr", 1, s.yf), ("fl", -1, s.yf), ("rr", 1, s.yr), ("rl", -1, s.yr)): wheel(k, n, x * (sp["track"] / 2), y, s.R, sp["tw"], sp["rim"], sp.get("wheel", "five_twin"), m=sp.get("rim_m", "veh_alloy"))

    def cabin(s, k):
        sp, sh, L = s.sp, s.sh, k.L; c = sp["seats"]; zf = sp.get("floor", .30); y0, y1 = sp["cab"][0], sp["cab"][1]; w = sp.get("cabw", .66)
        with k.ao(.55):
            k.box((0, (y0 + y1) / 2, zf - .02), (2 * w + .1, y0 - y1, .03), "veh_cabin", 0, 0)
            # headliner
            O = [(p[0] - .02, p[1]) for p in s.S if sp["roof_y"] + .02 < p[1] < sp["wind_y"] - .02]
            if len(O) > 3:
                with k.both(): sh.skin(k, "t", Polygon([(0, O[0][1]), *O, (0, O[-1][1])]).buffer(0), "veh_headliner", None, off=-.032, flip=True, h=.2, tol=.004, ang=25, lmax=.6)
            y, z = sp["dash"]; pr = np.array([(y + .52, z - .02), (y + .30, z + .035), (y + .08, z + .03), (y - .02, z - .01), (y - .03, z - .09), (y + .03, z - .20), (y + .10, zf)]); X = np.linspace(-w, w, 3); k.loft([np.c_[np.full(len(pr), x), pr] for x in X], "veh_cabin", angle=35)
            if L == 0: k.box((-.36, y + .02, z + .045), (.34, .16, .07), "veh_cabin", .03, 1); k.box((0, y - .025, z + .06), (.27, .018, .15), "screen_off", .006, 1, rx=-8); k.box((0, y - .035, z - .08), (.26, .02, .10), "veh_gloss_black", .006, 1)
            k.box((0, (c["front"][0] + y) / 2 + .1, zf + .13), (.24, y - c["front"][0] + .30, .27), "veh_cabin", .03, 1 if L == 0 else 0); steering(k, (-c["x"], y - .16, z - .015), .185, sp.get("wheel_tilt", 24)); k.tube([(-c["x"], y - .14, z - .02), (-c["x"], y + .1, z - .10)], .035, "veh_cabin", 6)
            for x in (-c["x"], c["x"]): seat(k, (x, c["front"][0], c["front"][1]))
            for r in c.get("rear", ()):
                y, z, w2 = r[:3]
                with k.at((0, y, z)):
                    k.box((0, .23, .06), (w2, .50, .15), "veh_seat", .05, k.q(1, 0), rx=5)
                    with k.at((0, -.01, .08), rx=r[3] if len(r) > 3 else 22):
                        k.box((0, 0, .29), (w2, .13, .58), "veh_seat", .05, k.q(1, 0))
                        for x in (-w2 * .31, 0, w2 * .31): k.box((x, .005, .64), (.24, .09, .14), "veh_seat", .04, k.q(1, 0))
            if "shelf" in sp: a, b, z = sp["shelf"]; k.box((0, (a + b) / 2, z), (2 * w - .06, a - b, .02), "veh_cabin", 0, 0)

    def extras(s, k):
        sp, sh, L = s.sp, s.sh, k.L; mi = sp["mirror"]; P, N = sh.eval("w", s.side([mi["foot"]])); c = P[0] + np.array(mi.get("d", (.135, -.01, .055)))
        with k.both(): mirror(k, c, mi.get("size", (.205, .115, .140)), mi.get("m", "car_paint"), foot=P[0] - N[0] * .01)
        for y, z in sp.get("handles", ()):
            with k.both(): P, N = sh.eval("w", s.side([(y, z)])); handle(k, P[0], N[0])
        for p in sp.get("plates", ()): plate(k, *p) if len(p) < 4 else plate(k, *p[:3], w=p[3], h=p[4])
        if "wipers" in sp:
            for a, b, pv in sp["wipers"]: Q = sh.pos("t", np.abs([a, b, pv])); Q[:, 0] *= np.sign([a[0], b[0], pv[0]]); n = sh.nrm(Q[:1])[0]; wiper(k, Q[0], Q[1], Q[2], n)
        if "fin" in sp and L == 0:
            y = sp["fin"]; z = float(sh.pos("t", [(0, y)])[0, 2]); H = [(0, .0), (.25, .30), (.55, .72), (.8, .98), (.95, .98), (1, .55), (1, 0)]; L3 = [[(x * w, y + .085 - .17 * a, z - .004 + .062 * b) for a, b in H] for x, w in ((-1, .016), (-.4, .0125), (.4, .0125), (1, .016))]; pts = []
            for a, h in ((0, .0), (.2, .25), (.45, .6), (.7, .92), (.9, 1.0), (1.0, .7)): wd = .022 * (1 - .15 * a); pts.append([(-wd, y + .09 - .18 * a, z - .006), (-wd * .5, y + .09 - .18 * a, z + .055 * h * .75), (0, y + .09 - .18 * a, z + .055 * h), (wd * .5, y + .09 - .18 * a, z + .055 * h * .75), (wd, y + .09 - .18 * a, z - .006)])
            k.loft(pts, "car_paint", angle=60)
        for f in sp.get("more", ()): f(s, k)
