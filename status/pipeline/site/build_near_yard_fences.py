"""Fences, gates, walls and stone rows of the yard and of the cemetery beside it.  Lines come from data/site/objects.json, feet from the ground model."""
from build_near_yard_lib import *
from build_near_yard_lib import _norm
import build_near_yard_data as D


def line(i):
    f = LINE[i]; p = f.get("path") or f.get("pts"); return f, Path2([q[:2] for q in p], f["z"] if isinstance(f.get("z"), list) else None)


def straight(path, tol=.05):
    """corner stations of a path after merging nearly straight runs"""
    from shapely.geometry import LineString
    q = np.array(LineString(path.p).simplify(tol).coords); return [float(path.s[np.argmin(np.hypot(*(path.p - v).T))]) for v in q]


def off(path, s, t):
    d = path.dir(np.clip(np.asarray(s, float), 0, path.L - 1e-6)); return path.at(s) + np.stack([d[..., 1], -d[..., 0]], -1) * np.asarray(t, float)[..., None]


def border(out=.13):
    """line of the fence towards our plot, NE end to sidewalk: the plot edge of plot.json (plaza team) set out by `out`, so that nothing of the yard reaches into our walls"""
    from shapely.geometry import LineString, Point, Polygon
    from shapely.ops import substring
    w = line("f_yard_nw")[1]; P = Polygon(json.loads((ST / "data/site/plot.json").read_text())["poly"]); R = P.exterior; a, b = R.project(Point(w.p[0])), R.project(Point(w.p[-1])); q = substring(R, a, b) if a < b else LineString(substring(R, b, a).coords[::-1]); c = min((q.offset_curve(v, join_style=2) for v in (out, -out)), key=lambda g: g.intersection(P).length)
    c = np.array(c.coords); c = c if np.hypot(*(c[0] - w.p[0])) < np.hypot(*(c[-1] - w.p[0])) else c[::-1]; return Path2(np.array(LineString(c).simplify(.02).coords))


def inner():
    """dividing fence: today's line from the road corner (data module) to the rear fence"""
    from shapely.geometry import LineString
    from shapely.ops import substring
    q = LineString([F.en2b(*v) for v in D.INNER]); e = q.intersection(LineString(line("f_yard_se")[1].p)); return Path2(np.array(substring(q, 0, q.project(e) - .06).coords if not e.is_empty else q.coords))


def ahead(w, d):
    """path with its first leg made longer by d"""
    q = w.p.copy(); q[0] -= _norm(q[1] - q[0]) * d; return Path2(q, w.z)


def posts(p, path, S, h, t, w=.06, mat="yard_rust", c="#5a3f30", tip=0.0, side=1, below=.4):
    """square posts beside a fence, optionally with a tip leaning over (barbed wire arm)"""
    for s in S:
        x = off(path, s, t); d = path.dir(np.array([min(s, path.L - 1e-6)]))[0]; g = float(gz(*x)); r = math.degrees(math.atan2(d[1], d[0])); p.box((*x, g - below), (w, w, h + below), K(p, mat, c, .9 + .25 * rnd(s, 3)), r, faces="xXyYZ")
        if tip: y = off(path, s, t + side * tip * .75); p.beam((*x, g + h - .03), (*y, g + h + tip * .7), w * .8, w * .8, K(p, mat, c, .9 + .3 * rnd(s, 4)))


def rail(p, path, z, t, w, h, mat, c, step=2.5, zf=None, S=None):
    """horizontal bar along a path at height z above the ground"""
    S = np.unique(np.r_[np.linspace(0, path.L, max(2, int(round(path.L / step)) + 1)), path.s]) if S is None else np.asarray(S, float); X = off(path, S, t); Z = gz(X[:, 0], X[:, 1]) + z if zf is None else zf(S) + z; m = K(p, mat, c)
    for a, b, u, v in zip(X[:-1], X[1:], Z[:-1], Z[1:]): p.beam((*a, u), (*b, v), w, h, m)


def panels(p, path, S, h, front, back=None, seed=0, horizontal=False, tilt=.05, uneven=.05, lift=.03, dirt=.45, rust=.5, missing=(), t=0.0, colours=None, bent=.0, mat="yard_corr"):
    """flat ribbed sheets between the stations S, ribs in the texture; every sheet has its own height, tilt and shade; both faces"""
    m = MATS[mat]["_avg"]; pal = colours or [front]
    for i, (a, b) in enumerate(zip(S[:-1], S[1:])):
        if i in missing: continue
        q = np.array([a, b]); X = off(path, q, t + np.array([0, 0])); g = gz(X[:, 0], X[:, 1]); r = lambda k: rnd(i, seed, k); c0 = lin(pal[int(r(1) * len(pal)) % len(pal)]) * (.93 + .14 * r(2)); tl = np.array([r(3) - .5, r(4) - .5]) * tilt * 2; hh = h + (np.array([r(5), r(6)]) - .5) * uneven * 2 * (2.5 if horizontal else 1); n = path.dir(q[:1])[0]; n = np.array([n[1], -n[0]]); bend = bent * ss(.72, .95, r(7)) * (r(8) - .3) * 2
        fr = np.array([0, .12, .45, 1.0]) if not bend else np.array([0, .12, .4, .6, .8, 1.0]); z = g[:, None] + lift + (hh[:, None] - lift) * fr; ofs = tl[:, None] * fr + bend * np.maximum(0, fr - .45) ** 1.5 * np.array([[1.0], [.25]]); P = np.concatenate([X[:, None] + ofs[..., None] * n, (z - .5 * bend ** 2 * np.maximum(0, fr - .45) ** 2)[..., None]], -1); uv = np.stack([np.broadcast_to(q[:, None], z.shape), z], -1) if not horizontal else np.stack([z - g[:, None], np.broadcast_to(q[:, None], z.shape)], -1)
        for sg in (1, -1):
            c = np.broadcast_to(c0 if sg > 0 or back is None else lin(back) * (.93 + .14 * r(9)), P.shape).copy(); h0 = z - g[:, None]; c = mix(c, lin("#7b7466"), np.clip(dirt * np.exp(-h0 / .35) * (.5 + r(10)), 0, .9)); c = mix(c, lin("#7a4a2b"), np.clip(rust * np.exp(-h0 / .12) * ss(.25, .8, r(11)), 0, .85)); N = np.r_[n, 0] * sg; grid(p, mat, P + N * .006, uv, np.concatenate([np.clip(c / m, 0, 1), (1 - .35 * np.exp(-h0 / .3))[..., None]], -1), N=N, flip=sg < 0)


def yard_nw(k):
    """ribbed sheets on our border: posts with angled arms and barbed wire on the yard side"""
    h = line("f_yard_nw")[0]["h"]; w = border(); p = k.part("site/fences/yard_nw"); C = list(w.s); base = lambda s: gz(*w.at(s).T)
    for a, b in zip(C[:-1], C[1:]):                                                                                                      # right side of the path = our plot
        wf = WF(w.at(a), w.at(b)); zb = lambda s, wf=wf: gz(*wf.xy(s).T); sheet_wall(p, "yard_sheet", wf, 0, wf.L, lambda s, zb=zb: zb(s) - .12, lambda s, zb=zb: zb(s) + h, "#e9eef0", pitch=.23, h=.026, cut=(.62, .09, .20, .09), dz=(0, .16, 1), seed=int(a) + 201, var=.035, rust=.45, foot=.4, colours=["#eef0ee", "#e4ebee", "#d5e2ea", "#e9ecec", "#dbe5ea"]); corr(p, wf, 0, wf.L, lambda s, zb=zb: zb(s) - .06, lambda s, zb=zb: zb(s) + h - .01, "#c9cdcb", 202, True, -.002, ds=1.25)
    S = np.arange(.3, w.L, 2.5); posts(p, w, S, h - .02, -.06, .06, tip=.42, side=-1)
    for z in (.45, h - .30): rail(p, w, z, -.03, .04, .05, "yard_rust", "#6b4a38")
    rail(p, w, h - .02, -.005, .035, .025, "yard_rust", "#6e4634"); c = col("yard_steel", "#6c625a")
    for q, z in ((.16, .13), (.31, .28)): X = np.c_[off(w, S, -.06 - q), base(S) + h + z]; mid = (X[:-1] + X[1:]) / 2 - [0, 0, .05]; bars(p, "yard_steel", X[:-1], mid, .003, c, n=3); bars(p, "yard_steel", mid, X[1:], .003, c, n=3)
    for s0, s1 in ((3, 9), (19.5, 27), (33, 41), (46, 53)):                                                                              # loose coils
        t = np.arange(0, (s1 - s0) / .55 * 6) * 2 * math.pi / 6; s = s0 + t / (2 * math.pi) * .55; X = np.c_[off(w, s, -.24 + .20 * np.cos(t)), base(s) + h + .16 + .20 * np.sin(t)]; bars(p, "yard_steel", X[:-1], X[1:], .0032, c, n=3)
    s = 1.05; x = off(w, s, -.10); p.beam((*x, base(np.array([s]))[0] - .4), (*x, base(np.array([s]))[0] + h + 1.55), .07, .07, K(p, "yard_steel", "#2f2d2c")); y = off(w, s, -.32); z = float(base(np.array([s]))[0]) + h + 1.2; p.beam((*x, z), (*y, z + .05), .03, .03, K(p, "yard_steel", "#2f2d2c")); p.box((*y, z - .02), (.20, .12, .14), K(p, "yard_sheet", "#e8e8e2"), 20)   # lamp post at the gate to the shop
    x = k.part("site/fences/yard_nw_rt", rt="proxy"); slab_path(x, w, lambda s: base(s) - .3, lambda s: base(s) + h, .05, "yard_sheet", col("yard_sheet", "#dfe6e9"))


def yard_se(k):
    """tall blue-grey sheets, dark frame on the yard side (right of the path)"""
    f, w = line("f_yard_se"); h = f["h"]; p = k.part("site/fences/yard_se"); S = np.linspace(0, w.L, int(round(w.L)) + 1); panels(p, w, S, h, "#b9ccd4", "#aebfc6", seed=211, tilt=.015, uneven=.03, colours=["#b9ccd4", "#c3d2d8", "#aec4ce", "#c9d3d5"], lift=-.1)
    P = np.arange(.2, w.L, 2.5); posts(p, w, P, h - .05, .07, .07, "yard_steel", "#3b3a39"); [rail(p, w, z, .035, .05, .06, "yard_steel", "#3f3f3e", 5.0) for z in (.5, 1.55, h - .3)]
    for s in P[2::5]: a, b = off(w, s, .07), off(w, s, .9); p.beam((*a, float(gz(*a)) + 2.0), (*b, float(gz(*b)) - .2), .05, .05, K(p, "yard_steel", "#3b3a39"))
    x = k.part("site/fences/yard_se_rt", rt="proxy"); b = lambda s: gz(*w.at(s).T); slab_path(x, w, lambda s: b(s) - .3, lambda s: b(s) + h, .05, "yard_sheet", col("yard_sheet", "#b9ccd4"))


def yard_inner(k):
    """dividing fence from the road corner: sliding gate of dark-red sheets, its red frame with crossed braces, then grey-white sheets on a black grid behind the profile racks; left of the path = asphalt yard"""
    h = line("f_yard_inner")[0]["h"]; w = inner(); p = k.part("site/fences/yard_inner"); b = lambda s: gz(*w.at(s).T); bl, red, bright = "#2a2a2a", "#782a30", "#ab5648"; A, B1, B2, C1, C2 = D.GATE_S
    panels(p, w, np.linspace(.06, A - .04, 2), h - .10, "#d3d6d3", "#c3c7c5", seed=221, tilt=0, uneven=0, lift=.12)                                    # end bay: translucent sheets in a black frame
    for s in (.03, A - .02): x = off(w, s, -.03); g = float(gz(*x)); p.beam((*x, g - .35), (*x, g + h), .08, .08, K(p, "yard_steel", bl))
    for z in (.10, .85, 1.6, h - .04): rail(p, w, z, -.04, .05, .05, "yard_steel", bl, S=[0, A])
    q = np.linspace(.2, A - .15, 6); X = off(w, q, -.045); g = gz(X[:, 0], X[:, 1]); bars(p, "yard_steel", np.c_[X, g + .12], np.c_[X, g + h - .06], .006, col("yard_steel", bl))
    for s0, s1, t, dh in ((A, B1, 0.0, 0.0), (B1, B2, -.14, .06)):                                                                              # two red leaves, the second one runs before the first
        wf = WF(off(w, s0, t), off(w, s1, t)); zb = lambda s, wf=wf: gz(*wf.xy(s).T); sheet_wall(p, "yard_sheet", wf, 0, wf.L, lambda s, zb=zb: zb(s) + .10, lambda s, zb=zb: zb(s) + h - .08 + dh, red, pitch=.2, cut=(.5, .1, .3, .1), h=.03, seed=224 + int(s0), both=True, inner="#83303a", rust=.9, foot=.5, var=.10, dz=(0, .15, 1)); z0, z1 = (float(zb(np.array([v]))[0]) for v in (0.0, wf.L))
        for s, z in ((.03, z0), (wf.L - .03, z1)): p.beam((*wf.xy(s, -.05), z + .02), (*wf.xy(s, -.05), z + h + dh), .07, .07, K(p, "yard_rust", "#862f31"))
        for z in (.12, 1.15): p.beam((*wf.xy(0, -.05), z0 + z), (*wf.xy(wf.L, -.05), z1 + z), .05, .07, K(p, "yard_rust", "#862f31"))
        p.beam((*wf.xy(0, -.02), z0 + h - .03 + dh), (*wf.xy(wf.L, -.02), z1 + h - .03 + dh), .12, .08, K(p, "yard_rust", bright)); p.beam((*wf.xy(.06, -.08), z0 + .2), (*wf.xy(wf.L - .06, -.08), z1 + h - .15), .035, .035, K(p, "yard_rust", "#64292a")); p.beam((*wf.xy(wf.L - .06, -.08), z1 + .2), (*wf.xy(.06, -.08), z0 + h - .15), .035, .035, K(p, "yard_rust", "#64292a"))
    x = off(w, B1, -.10); g = float(gz(*x)); p.beam((*x, g - .4), (*x, g + h + .12), .13, .13, K(p, "yard_rust", "#97353a"))
    panels(p, w, np.linspace(B2 + .04, C1 - .04, 5), h - .14, "#cfd3d1", "#bfc4c3", seed=223, tilt=.01, uneven=.02, lift=.1, colours=["#cfd3d1", "#c3cacb", "#d9dad6"]); wf = WF(off(w, B2, -.06), off(w, C1, -.06)); z0, z1 = float(gz(*wf.xy(0))), float(gz(*wf.xy(wf.L))); m = K(p, "yard_rust", "#862f31")
    for s in (.04, wf.L - .04): g = float(gz(*wf.xy(s))); p.beam((*wf.xy(s), g - .35), (*wf.xy(s), g + h), .10, .10, m)
    for z, cc in ((.10, "#742c2d"), (h - .05, bright)): p.beam((*wf.xy(0), z0 + z), (*wf.xy(wf.L), z1 + z), .07, .08, K(p, "yard_rust", cc))
    for u0, u1, a, c in ((.05, .5, .15, h - .15), (.5, .05, .15, h - .15), (.5, .95, .15, h - .15), (.95, .5, .15, h - .15)): p.beam((*wf.xy(wf.L * u0, -.03), z0 + (z1 - z0) * u0 + a), (*wf.xy(wf.L * u1, -.03), z0 + (z1 - z0) * u1 + c), .04, .04, K(p, "yard_rust", "#4c2620"))
    p.beam((*wf.xy(wf.L / 2), (z0 + z1) / 2 - .1), (*wf.xy(wf.L / 2), (z0 + z1) / 2 + h), .06, .06, K(p, "yard_steel", bl))
    N = w.L; panels(p, w, np.linspace(C1 + .04, N, int(N - C1) + 1), h - .1, "#d8dbd8", "#c5c9c6", seed=222, tilt=.02, uneven=.05, colours=["#dcdfdc", "#ced4d5", "#e2e3df", "#bfc6c8"], rust=.8, dirt=.6)
    S = np.arange(C2, N, 2.5); posts(p, w, S[::2], h + .05, -.06, .07, "yard_steel", bl, tip=.32, side=-1); posts(p, w, S[1::2], h + .02, -.06, .07, "yard_steel", bl); [rail(p, w, z, -.04, .04, .05, "yard_steel", bl, S=np.r_[C1, S, N]) for z in (.35, 1.0, 1.65, h - .12)]
    q = np.concatenate([np.arange(B2 + .15, C1 - .1, .28), np.arange(C1 + .1, C2, .28), np.arange(N - 9.5, N, .28)]); X = off(w, q, -.03); g = gz(X[:, 0], X[:, 1]); bars(p, "yard_steel", np.c_[X, g + .15], np.c_[X, g + h - .1], .005, col("yard_steel", bl), n=3)                       # welded mesh, only where it can be seen
    for z in (.45, .75, 1.25, 1.5, 1.95): rail(p, w, z, -.03, .008, .008, "yard_steel", bl, S=[B2 + .1, (B2 + C1) / 2, C1, C2]); rail(p, w, z, -.03, .008, .008, "yard_steel", bl, S=np.linspace(N - 9.5, N, 5))
    for s, t in D.TALL_POSTS:                                                                                                                        # thin tall posts with an arm to the lot
        x, y = off(w, s, .12), off(w, s, .68); g = float(gz(*x)); p.beam((*x, g - .4), (*x, g + t), .05, .05, K(p, "yard_steel", "#5d6062")); p.beam((*x, g + t - .02), (*y, g + t + .22), .04, .04, K(p, "yard_steel", "#5d6062"))
    x = k.part("site/fences/yard_inner_rt", rt="proxy"); [slab_path(x, Path2(w.at(np.array(r))), lambda s, r=r: gz(*w.at(s + r[0]).T) - .3, lambda s, r=r: b(s + r[0]) + h - .1, .05, "yard_sheet", col("yard_sheet", c_)) for r, c_ in (((0, A), "#c6c9c6"), ((A, B2), red), ((B2, C1), "#a9a19d"), ((C1, 20, N), "#d0d3d0"))]


def yard_gate(k):
    """open gate leaves at the road corner: one with sheets behind a wire grid, one of black tubes and bars"""
    h = line("f_yard_gate")[0]["h"]; p = k.part("site/fences/yard_gate"); x = k.part("site/fences/yard_gate_rt", rt="proxy"); a, b = (np.array(F.en2b(*v)) + np.array(F.bearing2b(152.0)) * D.INTO_YARD["gate"] for v in D.GATE); full = WF(a, b); g = max(float(gz(*a)), float(gz(*b))) + .06; m = K(p, "yard_steel", "#1f1f20"); C = col("yard_steel", "#1f1f20")
    _gate_lamp(p, full.xy(-.12, .10), g, h)
    for i, wf in enumerate((WF(full.xy(0), full.xy(full.L * .495)), WF(full.xy(full.L * .505), full.xy(full.L)))):
        L = wf.L
        for s in (.03, L - .03): wf.box(p, K(p, "yard_steel", "#5a2a24" if i and s > 1 else "#1f1f20"), s - .035, s + .035, -.035, .035, g - (.4 if (s > 1) == bool(i) else 0), g + h)
        for z in (0, h * .5, h - .06): wf.box(p, m, 0, L, -.03, .03, g + z, g + z + .06)
        s = np.arange(.16, L - .05, .15 if i else .22); o = np.zeros(len(s)); bars(p, "yard_steel", wf.P(s, o - .02, g + .03), wf.P(s, o - .02, g + h - .03), .007, C, n=3); z = np.arange(.2, h - .1, .18 if i else .36); bars(p, "yard_steel", wf.P(0 * z, 0 * z - .02, g + z), wf.P(0 * z + L, 0 * z - .02, g + z), .007, C, n=3)
        if i: _gate_sheets(p, wf, .07, L - .07, g + .55, g + h - .04, g, "#b7b3a6", 311); wf.box(p, K(p, "yard_sheet", "#cf5a2c"), L * .28, L * .28 + .95, -.07, -.06, g + 1.02, g + 1.62, "oi"); wf.box(p, K(p, "yard_sheet", "#f1f0ec"), L * .28 + .1, L * .28 + .85, -.075, -.055, g + 1.22, g + 1.42, "oi")   # sign without its words
        else: p.beam(wf.P(.05, .03, g + .1), wf.P(L * .5, .03, g + h * .5), .04, .04, m); wf.box(p, m, L * .30, L * .62, -.02, .02, g + .25, g + .29); wf.box(p, m, L * .30, L * .62, -.02, .02, g + .95, g + .99); [wf.box(p, m, q, q + .04, -.02, .02, g + .25, g + .97) for q in (L * .30, L * .62)]; _gate_sheets(p, wf, L * .66, L - .07, g + h * .52, g + h - .04, g, "#bcbfba", 312)
        wf.box(x, K(x, "yard_sheet", "#c9ccca"), 0, L, -.03, .03, g + (.05 if i else h * .5), g + h, "oilrt")


def _gate_sheets(p, wf, s0, s1, z0, z1, g, c, seed):
    """sheets of a gate leaf, both faces, cut to equal widths near 1.25 m, held by tubes at the joints and along the lower edge"""
    n = max(1, int(round((s1 - s0) / 1.25))); j = (s1 - s0) / n; boards(p, wf, s0, s1, z0, z1, .045, 1, c, seed, j, .05, 13, .85, .75, .9, "#6b5146"); boards(p, wf, s0, s1, z0, z1, .035, -1, c, seed + 5, j, .16, 11, .85, .75, .9, "#6b5146", False)
    wf.box(p, K(p, "yard_rust", "#5a3428"), s0, s1, .0, .062, z0 - .03, z0 + .02, "oitb"); [wf.box(p, K(p, "yard_rust", "#5a3428", .9 + .2 * rnd(q, seed)), q - .03, q + .03, -.012, .030, g + .06, z1, "oilr") for q in s0 + j * np.arange(1, n)]


def _gate_lamp(p, a, g, h): p.box((*a, g - .4), (.08, .08, h + .75), K(p, "yard_steel", "#2b2b2c")); p.box((*a, g + h + .35), (.34, .16, .36), K(p, "yard_sheet", "#eceeec"), 20)


def precast(k):
    """weathered concrete panel fence between the open shed and the cemetery road, posts out of line"""
    p = k.part("site/walls/precast"); w = Path2(np.array([F.en2b(*v) for v in D.PRECAST])); n = max(2, int(round(w.L / 2.05))); S = np.linspace(0, w.L, n + 1); H = 1.62; m = "yard_concrete"
    X = np.array([off(w, s, .05 * (rnd(s, 1, 291) - .5)) for s in S]); G = np.array([float(gz(*v)) for v in X])
    for i in range(n):
        a, b = X[i], X[i + 1]; g = min(G[i], G[i + 1]); q = WF(a, b); up = .05 * (rnd(i, 2, 292) - .5)
        for j in range(3): z0, z1 = g - (.35 if j == 0 else 0) + j * .53 + up, g + (j + 1) * .53 - .012 + up; t = .012 * (rnd(i, j, 293) - .5); q.box(p, K(p, m, "#9d9a92", .82 + .3 * rnd(i, j, 294), .85 if j else .6), .06, q.L - .06, t - .03, t + .03, z0, z1, "oit")
    for s, x, g in zip(S, X, G): d = path_rot(w, s); p.box((*x, g - .4), (.13, .15, H + .47 + .05 * rnd(s, 5, 295)), K(p, m, "#8f8c84", .85 + .3 * rnd(s, 6, 296)), d, faces="xXyYZ")
    slab_path(k.part("site/walls/precast_rt", rt="proxy"), w, lambda s: gz(*w.at(s).T) - .3, lambda s: gz(*w.at(s).T) + H, .07, m, col(m, "#9a978f"))


def path_rot(w, s): d = w.dir(np.array([min(max(s, 0), w.L - 1e-6)]))[0]; return math.degrees(math.atan2(d[1], d[0]))


def hashalom(k):
    """white sheets laid with horizontal ribs round the turning loop, upright ones along the road; right of the path = street side"""
    f, w = line("f_hashalom_loop"); h = f["h"]; p = k.part("site/fences/hashalom"); s0 = 132.0; n = int((s0) / 1.0); A = np.linspace(0, s0, n + 1); near = np.linspace(s0, w.L, int((w.L - s0) / 2.7) + 1); n2 = len(near) - 1
    panels(p, w, A, h, "#e6e8e6", "#cfd2d0", seed=231, colours=["#e6e8e6", "#dfe3e3", "#eceeec", "#e6e8e6", "#c9d9e2", "#e1e2dd"], tilt=.03, uneven=.04); panels(p, w, near, h, "#eceeec", "#d3d6d4", seed=232, horizontal=True, tilt=.10, uneven=.09, colours=["#eceeec", "#e3e7e8", "#f0f1ef", "#dfe6ea", "#e9ebe9"], bent=.75, missing=(int(n2 * .62),), rust=.3)
    posts(p, w, np.arange(.5, s0, 5.0), h - .05, -.06, .07, "yard_rust", "#6d5a4c"); posts(p, w, near, h + .12, -.07, .07, "yard_rust", "#4e3a30"); [rail(p, w, z, -.035, .04, .05, "yard_wood", "#8f7d66", 5.0, S=np.linspace(0, s0, 27)) for z in (h - .45,)]
    m = MATS["yard_corr"]["_avg"]
    for i, (s, z, r_, c) in enumerate(((150, .9, .5, "#2f6f9a"), (171, 1.0, .45, "#3a3d42"), (196.5, 1.1, .55, "#7a2f55"), (224, .8, .5, "#3d6f4b"))):                                    # sprayed scribbles, illegible
        a = np.linspace(0, 1, 15); q = s + (a - .5) * r_ * 3.4; zz = z + .22 * np.sin(a * 21 + i) + .10 * np.sin(a * 47); X = np.c_[off(w, q, .085), gz(*w.at(q).T) + zz]; d = np.gradient(X, axis=0); v = _norm(np.cross(d, np.r_[off(w, q[:1], 1.0)[0] - off(w, q[:1], 0.0)[0], 0])); grid(p, "yard_sheet", np.stack([X - v * .035, X + v * .035], 1), np.zeros((15, 2, 2)), col("yard_sheet", c), N=np.r_[off(w, q[:1], 1.0)[0] - off(w, q[:1], 0.0)[0], 0], flip=True)
    x = k.part("site/fences/hashalom_rt", rt="proxy"); b = lambda s: gz(*w.at(s).T); slab_path(x, w, lambda s: b(s) - .1, lambda s: b(s) + h, .05, "yard_sheet", col("yard_sheet", "#e6e8e6"), 9.0)


def cemetery_nw(k):
    """pale-blue sheets on wooden posts, uneven, some bent, bushes grow through"""
    p = k.part("site/fences/cemetery_nw"); x = k.part("site/fences/cemetery_nw_rt", rt="proxy")
    for j, i in enumerate(("f_cemetery_nw", "f_cemetery_nw_b")):
        f, w = line(i); S = np.linspace(0, w.L, int(w.L) + 1); miss = [int(rnd(q, 5, j) * len(S)) for q in range(3)] if j else []; panels(p, w, S, f["h"], "#a9c4d2", "#a3b4bb", seed=241 + j, colours=["#a9c4d2", "#b6cdd8", "#9ab9c9", "#c5d2d6"], tilt=.14, uneven=.16, bent=.7, rust=.7, dirt=.6, missing=miss); posts(p, w, np.arange(.1, w.L, 2.4), f["h"] - .1, -.08, .09, "yard_wood", "#7f6c55"); [rail(p, w, z, -.03, .04, .08, "yard_wood", "#85725b", 4.8) for z in (.5, f["h"] - .4)]
        b = lambda s, w=w: gz(*w.at(s).T); slab_path(x, w, lambda s: b(s) - .1, lambda s: b(s) + f["h"] - .1, .05, "yard_sheet", col("yard_sheet", "#a9c4d2"))


def stone_wall_yard(k):
    """rubble wall between the lower gravel lot and the sidewalk (right of the path), light coping with the railing"""
    f, w = line("w_yard_stone"); fr, rw = line("f_sidewalk_ne"); w, rw = ahead(w, .5), ahead(rw, .5); T = .36; S = np.linspace(0, w.L, 60); r = tz(*off(w, S, .42).T); r = np.minimum(np.maximum(r, np.interp(S, w.s, rw.z) - .6), np.interp(S, w.s, rw.z) + .3); r = np.convolve(np.pad(r, 3, mode="edge"), np.ones(7) / 7, "valid"); top = lambda s: np.interp(s, S, r) + .10; lot = lambda s: np.minimum(gz(*off(w, s, -.55).T), top(s) - .35)
    p = k.part("site/walls/yard_stone"); left = Path2(off(w, w.s.clip(0, w.L - 1e-6), -T / 2)); q = lambda s: s / left.L * w.L; rubble(p, left, lambda s: top(q(s)) - .10, lambda s: lot(q(s)) - .06, (.48, .33), 251, -1, .045, ("#b8ab95", "#b0a48c", "#beb39d", "#aea18a", "#b7a98f", "#c1b6a1", "#ab9e87"), mortar="#b6ab97", dirt=.2, base=.35, var=(.90, 1.07))
    s = np.linspace(0, w.L, 46); cw = T / 2 + .06; P = lambda t, z: np.c_[off(w, s, t), top(s) + z]; prof = [(cw - .10, -.45), (cw - .10, -.10), (cw, -.10), (cw, -.012), (cw - .012, 0), (-cw + .012, 0), (-cw, -.012), (-cw, -.10), (-T / 2, -.10)]; u = 0
    for i, ((a, za), (b, zb)) in enumerate(zip(prof[:-1], prof[1:])):
        G = np.stack([P(a, za), P(b, zb)], 1); d = math.hypot(b - a, zb - za); c = mix(np.broadcast_to(lin("#d8d3c7"), (len(s), 2, 3)), lin("#8a8274"), .45 * ss(.4, .8, vn(s[:, None] * 1.1, u, 252)) * (.6 if i == 4 else 1)); grid(p, "yard_concrete", G, np.stack([np.broadcast_to(s[:, None], (len(s), 2)), np.broadcast_to([u, u + d], (len(s), 2))], -1), np.concatenate([np.clip(c / .805, 0, 1), np.full((len(s), 2, 1), .7 if i in (0, 1, 7) else 1.0)], -1), flip=True); u += d
    q = k.part("site/walls/sidewalk_railing"); pickets(q, rw, top, fr["h"], c="#41352f")
    x = k.part("site/walls/yard_stone_rt", rt="proxy"); slab_path(x, w, lambda s: lot(s) - .35, top, T, "yard_stone", col("yard_stone", "#cbb994")); rails(x, rw, top, fr["h"], "#41352f")


def rails(x, w, foot, h, c):
    """proxy of a picket railing: rails and posts only"""
    S = np.linspace(0, w.L, int(w.L / 6) + 2); C = col("yard_steel", c); q = lambda z: np.c_[w.at(S), foot(S) + z]; [bars(x, "yard_steel", q(z)[:-1], q(z)[1:], r, C) for z, r in ((h - .06, .035), (.10, .02))]; s = np.linspace(0, w.L, int(w.L / 2) + 1); bars(x, "yard_steel", np.c_[w.at(s), foot(s)], np.c_[w.at(s), foot(s) + h], .03, C)


def cemetery_walls(k):
    """rubble wall along the road to the stadium, white barrier at the old track, rows of field stones"""
    f, w = line("w_cemetery_se"); T = .45; S = np.linspace(0, w.L, 90); cem, road = gz(*off(w, S, .7).T), tz(*off(w, S, -.8).T); t = np.clip(np.maximum(road + .62, cem + 1.0), cem + .9, cem + 2.3); t = np.convolve(np.pad(t, 3, mode="edge"), np.ones(7) / 7, "valid"); top = lambda s: np.interp(s, S, t); p = k.part("site/walls/cemetery_se"); tint = ("#cbbda3", "#b9a988", "#d6cbb6", "#a8977a", "#c4b9a4")
    a = Path2(off(w, w.s.clip(0, w.L - 1e-6), T / 2)); rubble(p, a, lambda s: top(s / a.L * w.L) - .06, lambda s: gz(*a.at(s).T) - .05, (.95, .54), 261, 1, .06, tint, dirt=.45, base=.35); b = Path2(off(w, w.s.clip(0, w.L - 1e-6), -T / 2)); rubble(p, b, lambda s: top(s / b.L * w.L) - .06, lambda s: np.minimum(tz(*b.at(s).T), top(s / b.L * w.L) - .3) - .05, (1.25, .62), 262, -1, .05, tint, dirt=.45, base=.35)
    s = np.linspace(0, w.L, 60); jag = lambda s: top(s) - .06 + .05 * (vn(s * 1.6, 0, 263) - .3); G = np.stack([np.c_[off(w, s, v), jag(s)] for v in (T / 2 + .03, -T / 2 - .03)], 1); c = mix(np.broadcast_to(lin("#c9bea8"), (60, 2, 3)), lin("#7f7663"), .7 * vn(s[:, None] * 1.3, [[0, 5.0]], 264)); grid(p, "yard_stone", G, np.stack([np.repeat(s[:, None], 2, 1), np.tile([0, T], (60, 1))], -1), np.concatenate([np.clip(c / .784, 0, 1), np.ones((60, 2, 1))], -1), N=(0, 0, 1.0)); x = k.part("site/walls/cemetery_rt", rt="proxy"); slab_path(x, w, lambda s: gz(*off(w, s, .5).T) - .3, top, T, "yard_stone", col("yard_stone", "#c4b699"), 9)
    f, w = line("w_gate_track"); wf = WF(w.p[0], w.p[-1]); g = float(gz(*w.p.T).min()); p = k.part("site/walls/gate_track"); t = .2
    for q in (wf, WF(wf.xy(wf.L, -t), wf.xy(0, -t))): skin(p, "yard_concrete", q, 0, q.L, g - .35, g + f["h"], ds=.6, dz=.3, c=weather("yard_concrete", "#e9e7e1", 265, foot=.5, top=.3))
    [wf.box(p, K(p, "yard_concrete", "#e3e0d9"), s0, s0 + .001, -t, 0, g - .35, g + f["h"], e) for s0, e in ((0, "l"), (wf.L, "r"))]; wf.box(p, K(p, "yard_concrete", "#e9e7e1"), 0, wf.L, -t, 0, g + f["h"] - .01, g + f["h"], "t"); wf.box(x, K(x, "yard_concrete", "#e9e7e1"), 0, wf.L, -t, 0, g - .3, g + f["h"], "oilrt")
    p = k.part("site/walls/stone_rows")
    for j, i in enumerate(("w_cem_track_nw", "w_cem_track_se", "w_cem_row_w", "w_cem_row_e", "w_cem_row_s", "w_cem_row_t")):
        f, w = line(i); r = np.random.default_rng(270 + j); n = int(w.L / (.58 if j > 1 else .62)); s = np.sort(r.uniform(0, w.L, n)); q = off(w, np.minimum(s, w.L - 1e-3), r.normal(0, .10 if j < 2 else .22, n)); stones(p, np.c_[q, gz(q[:, 0], q[:, 1])], r.uniform(.18, .42 if j < 2 else .52, n), 280 + j)


ALL = (yard_nw, yard_se, yard_inner, yard_gate, hashalom, cemetery_nw, stone_wall_yard, precast, cemetery_walls)
def fences(k): [f(k) for f in ALL]
