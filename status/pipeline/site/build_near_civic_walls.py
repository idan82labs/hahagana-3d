"""Fences, gates, garden and retaining walls of the civic plots and of the office forecourt, boulders on the slope."""
from build_near_civic_things import *
from build_near_civic_things import _norm

BID = "civic_walls"
def part(k="walls"): return K.part(f"site/{BID}/{k}")
def gz(q): return gm.top_z(*q)
def ground_line(path): return [gz(q) for q in path]


def dense(path, step=2.0):
    """points every ~step metres on a path"""
    out = []
    for a, b in zip(path, path[1:]): n = max(1, round(math.hypot(b[0] - a[0], b[1] - a[1]) / step)); out += [tuple(lerp(np.array(a, float), np.array(b, float), i / n)) for i in range(n)]
    return out + [tuple(path[-1])]


def rail_run(iid, asset, h0=1.0, field=2.0, top=None, path=None):
    """instanced railing along a surveyed path; the scale brings the asset to the surveyed height"""
    it = ITEM[iid]; path = path or simplify(it["path"], [0] * len(it["path"]), .10)[0]; s = it["h"] / h0
    for a, b in zip(path, path[1:]):
        f = Face(a, b); k = max(1, round(f.L / field))
        for i in range(k):
            s0, s1 = f.L * i / k, f.L * (i + 1) / k; m = f.xy((s0 + s1) / 2); z = (min(gz(f.xy(s0)), gz(f.xy(s1))) if top is None else top(m)); inst(asset, *m, z, f.rot, s=round(s, 3), wd=((s1 - s0 + .05) if s1 - s0 > .4 else .45, .06))


def pipe_run(iid, rows, mat, r=.024, step=2.0):
    p = part("rails"); it = ITEM[iid]; pts = dense(it["path"], step); z = ground_line(pts); h = it["h"]
    for q, zz in zip(pts, z): p.cyl(tuple(q), r * 1.15, feet(*q), zz + h - .02, mat, seg=7); 
    for t in rows: tube(p, [(*q, zz + h * t) for q, zz in zip(pts, z)], r, mat, 7)


def low_wall(p, path, h, t, mat, below=.3, cap="civ_coping", ds=2.4, capw=.03, caph=.05, pr=True):
    pts = dense(path, 3.0); zt = [gz(q) + h for q in pts]; zb = [min(gm.ground_z(*q), gz(q)) - below for q in pts]; plaster_wall(p, BID, pts, zt, zb, t, mat, cap, ds, capw, caph); return pts, zt


def fence_with_piers(iid, pitch, pw, pd, ph, wallh, asset="civic_picket", mat="civ_stone", s=1.0, skip=()):
    """cream piers, low wall and picket fields between them"""
    p = part(); it = ITEM[iid]; path, _ = simplify(it["path"], [0] * len(it["path"]), .15); low_wall(p, path, wallh, .22, "civ_coping" if mat == "civ_stone" else mat, capw=.02); L_ = [math.hypot(b[0] - a[0], b[1] - a[1]) for a, b in zip(path, path[1:])]; done = []
    for j, (a, b) in enumerate(zip(path, path[1:])):
        f = Face(a, b); n = max(1, round(f.L / pitch)); X = [f.L * i / n for i in range(n + 1)]
        for i, x in enumerate(X):
            q = f.xy(x)
            if any(math.hypot(q[0] - d[0], q[1] - d[1]) < .8 for d in done): continue
            done.append(q); pier(p, BID, *q, f.rot, pw, pd, feet(*q), gz(q) + ph, mat, stone=mat == "civ_stone")
        for x0, x1 in zip(X, X[1:]):
            a0, a1 = x0 + pw / 2, x1 - pw / 2; k = max(1, round((a1 - a0) / 2.0))
            for i in range(k): c0, c1 = lerp(a0, a1, i / k), lerp(a0, a1, (i + 1) / k); m = f.xy((c0 + c1) / 2); inst(asset, *m, min(gz(f.xy(c0)), gz(f.xy(c1))) + wallh + .04, f.rot, s=s, wd=(c1 - c0 + .04, .06)) if c1 - c0 > .35 else None


def fence_at(path, S, pw, pd, ph, wallh, mat="civ_plaster_wall", s=1.0):
    """low wall, broad piers with their centres S metres from the start of the path, picket fields between them"""
    p = part(); path = [np.asarray(v, float) for v in path]; low_wall(p, [tuple(v) for v in path], wallh, .22, mat, capw=.02); L_ = [0.0]
    for a, b in zip(path, path[1:]): L_.append(L_[-1] + math.hypot(*(b - a)))
    def pos(t): i = max(0, min(len(L_) - 2, int(np.searchsorted(L_, t)) - 1)); f = Face(path[i], path[i + 1]); return f.xy(t - L_[i]), f.rot
    for t in S: q, r = pos(t); pier(p, BID, *q, r, pw, pd, feet(*q), gz(q) + ph, mat)
    E = [0.0] + [v for t in S for v in (t - pw / 2, t + pw / 2)] + [L_[-1]]
    for e0, e1 in zip(E[::2], E[1::2]):
        C = [e0] + [v for v in L_[1:-1] if e0 + .3 < v < e1 - .3] + [e1]
        for c0, c1 in zip(C, C[1:]):
            k = max(1, round((c1 - c0) / 2)); q = [pos(lerp(c0, c1, i / k))[0] for i in range(k + 1)]
            for u, v in zip(q, q[1:]): f = Face(u, v); inst("civic_picket", *f.xy(f.L / 2), min(gz(u), gz(v)) + wallh + .04, f.rot, s=s, wd=(f.L + .04, .06)) if f.L > .35 else None


def bar_gate(p, f, s0, s1, h, mat="civ_picket", step=.115, z=None, wheels=True):
    """gate leaf: frame, uprights, bottom track"""
    zb = max(gz(f.xy(s)) for s in (s0, (s0 + s1) / 2, s1)) + .06 if z is None else z
    for y in (.04, h * .5, h - .04): fbox(p, mat, f, s0, s1, zb + y - .035, zb + y + .035, -.03, .03, "FKTB")
    for x in (s0, s1 - .06, (s0 + s1) / 2 - .03): fbox(p, mat, f, x, x + .06, zb, zb + h, -.03, .03, "FKLR")
    n = max(2, round((s1 - s0) / step)); b = Batch(p, mat)
    for i in range(1, n): x = lerp(s0, s1, i / n); b.add([f.P(x - .012, zb, .012), f.P(x + .012, zb, .012), f.P(x + .012, zb + h - .02, .012), f.P(x - .012, zb + h - .02, .012)], [(0, 0)] * 4, [(1, 1, 1, .9)] * 4); b.add([f.P(x + .012, zb, -.012), f.P(x - .012, zb, -.012), f.P(x - .012, zb + h - .02, -.012), f.P(x + .012, zb + h - .02, -.012)], [(0, 0)] * 4, [(.9, .9, .9, .9)] * 4)
    b.flush()
    if wheels: fbox(p, "steel_galv", f, s0 - .4, s1 + .4, min(gz(f.xy(s0)), gz(f.xy(s1))) - .06, max(gz(f.xy(s0)), gz(f.xy(s1))) + .015, -.03, .03, "FKT"); [fbox(p, "metal_black", f, x - .07, x + .07, zb - .06, zb + .04, -.025, .025, "FKLR") for x in (s0 + .5, s1 - .5)]


def fire_front():
    """retaining wall of the fire yard towards the road: plastered, stepped tops, broad piers, pickets between them"""
    p = part(); it = ITEM["w_fire_ne"]; path = it["path"][::-1]; f = Face(path[0], path[-1]); t = .25; H = [(0, 6.2, 1.55), (6.2, 9.6, 2.05), (10.8, 17.35, 2.1), (18.5, 25.2, 2.6), (26.3, f.L, 3.15)]; P = [(9.6, 10.8, 4.3), (17.35, 18.5, 4.55), (25.2, 26.3, 5.15)]; q = part("rails"); S = np.linspace(0, f.L, 33)
    lo = lambda s: min(z(*f.xy(s, d)) for d in (.5, -t - .5) for z in (gm.ground_z, gm.top_z)); road = Face(f.P(f.L, 0, -t)[:2], f.P(0, 0, -t)[:2])       # the wall holds the yard (d > 0): it starts below the lower ground on the side of the road
    for s0, s1, z in H:
        n = max(1, round((s1 - s0) / 2.2)); g = min(lo(s) for s in np.linspace(s0, s1, 7)); plain(p, "civ_plaster_wall", f, s0, s1, g - .3, Z(z), zg=g, zt=Z(z), k=3, base=.62, head=.86, ds=1.6); r = Face(f.P(s1, 0, -t)[:2], f.P(s0, 0, -t)[:2]); plain(p, "civ_plaster_wall", r, 0, r.L, g - .3, Z(z), zg=min(gz(r.xy(r.L / 2, .4)), Z(z) - .3), k=5, base=.75); fbox(p, "civ_coping", f, s0, s1, Z(z), Z(z) + .07, -t - .04, .05, "FKTB" + ("L" if s0 == 0 else "") + ("R" if s1 == f.L else "")); pbox(BID, [f.xy(s0), f.xy(s1), f.xy(s1, -t), f.xy(s0, -t)], g - .1, Z(z) + .07, "civ_plaster_wall", "civ_coping")
        if s1 == f.L or s0 == 0: e = Face(f.P(0, 0, -t)[:2], f.P(0, 0)[:2]) if s0 == 0 else Face(f.P(f.L, 0)[:2], f.P(f.L, 0, -t)[:2]); plain(p, "civ_plaster_wall", e, 0, t, g - .3, Z(z), zg=g)
        for i in range(int((s1 - s0) / 2.6)):                                  # weep holes
            x = s0 + 1.1 + i * 2.6; disc(p, "metal_black", road, f.L - x, g + .45, .045, .003, 8, .002) if g + .7 < Z(z) else None
        if s0 > 9:
            k = max(1, round((s1 - s0 - .1) / 2.0)); [inst("civic_picket", *f.xy(lerp(s0 + .05, s1 - .05, (i + .5) / k), -t / 2), Z(z) + .07, f.rot, s=1.0, wd=((s1 - s0 - .1) / k + .04, .06)) for i in range(k)]
    for s0, s1, z in P:
        g = min(lo(s0), lo(s1)); d0, d1 = -t - .1, .1; r = [f.xy(s0, d1), f.xy(s1, d1), f.xy(s1, d0), f.xy(s0, d0)]; r = ccw(r)
        for i in range(4): a = Face(r[i], r[(i + 1) % 4]); plain(p, "civ_plaster_wall", a, 0, a.L, g - .3, Z(z), zg=g, k=i + s0, base=.66, head=.84, ds=1.2)
        o = offset(r, .05); p.sides("civ_coping", o, Z(z), Z(z) + .08); p.flat("civ_coping", o, z=Z(z) + .08); p.flat("civ_coping", o, z=Z(z), up=False, color=(.6, .6, .6, .6)); pbox(BID, r, g - .1, Z(z) + .08, "civ_plaster_wall", "civ_coping")


def fire_gate():
    """sliding gate 2.4 m high: leaf from the broad pier of the front wall to a tall guide portal, behind it the braced tail (heights and line measured in two drone panoramas)"""
    p = part("rails"); a = np.array(ITEM["w_fire_gate"]["path"][0]); f = Face(a + (-.07, -3.05), a + (-.2, 7.4)); T, N = 2.85, f.L; top = lambda s: lerp(Z(4.1), Z(3.8), clamp((s - T) / (N - T), 0, 1)); m = "civ_picket"
    for s0, s1 in ((T, (T + N) / 2), ((T + N) / 2, N)):
        for d0, d1 in ((0, .09), (1.2, 1.26), (2.24, 2.4)): p.beam(f.P(s0, top(s0) - (d0 + d1) / 2), f.P(s1, top(s1) - (d0 + d1) / 2), .09, d1 - d0, m)
    for s_ in (T + .04, (T + N) / 2, N - .04): p.beam(f.P(s_, top(s_) - 2.4), f.P(s_, top(s_)), .08, .08, m)
    n = round((N - T) / .115); B_ = Batch(p, m)
    for i in range(1, n):
        x = lerp(T, N, i / n); z1 = top(x) - .05; z0 = z1 - 2.25
        for sg in (1, -1): B_.add([f.P(x - sg * .014, z0, sg * .014), f.P(x + sg * .014, z0, sg * .014), f.P(x + sg * .014, z1, sg * .014), f.P(x - sg * .014, z1, sg * .014)], [(0, 0)] * 4, [(1, 1, 1, .9) if sg > 0 else (.9, .9, .9, .9)] * 4)
    B_.flush(); zt = top(T); q = [(0.05, zt + .08), (T, zt - .02), (T, zt - 2.3), (0.05, zt - 2.1)]
    for u, v in ((0, 1), (3, 2), (0, 3), (1, 3)): p.beam(f.P(*q[u]), f.P(*q[v]), .07, .08, "steel_galv")
    for d in (-.2, .2): x, y = f.xy(T, d); box_on(p, "steel_galv", x, y, feet(x, y), (.1, .1, Z(4.5) - feet(x, y)), f.rot, 0, "xXyYZ")
    p.beam(f.P(T, Z(4.46), -.25), f.P(T, Z(4.46), .25), .1, .1, "steel_galv"); x, y = f.xy(T - 1.1, .35); box_on(p, "civ_white", x, y, feet(x, y), (.45, .32, .95), f.rot, .02, "xXyYZ")       # motor box
    fbox(p, "steel_galv", f, 0, N, min(gz(f.xy(s_)) for s_ in (T, N)) - .1, max(gz(f.xy(s_)) for s_ in (T, 6, N)) + .012, -.05, .05, "FKT"); fbox(p, "civ_orange", f, lerp(T, N, .4), lerp(T, N, .4) + .4, top(6) - 1.2, top(6) - .92, .03, .034, "FK")


def fire_corner():
    """saw-tooth wall beside the drive: three full panels, short picket fields between them; along HaShalom a fence with broad piers. Offsets from the survey's corner point, read from a drone panorama almost straight above"""
    p = part(); a = np.array(ITEM["w_fire_drive"]["path"][0]); W = lambda u, v: tuple(a + (u, v))
    for u0, u1, v, z in ((0, 2.75, .12, 4.08), (2.32, 5.85, 2.18, 4.08), (5.36, 9.35, 3.65, 4.0)): pts = dense([W(u0, v), W(u1, v)], 1.5); plaster_wall(p, BID, pts, [Z(z)] * len(pts), [feet(*q) for q in pts], .33, "civ_plaster_wall", "civ_coping", 1.4, .015, .05)
    for u, v0, v1 in ((2.7, .28, 2.02), (5.75, 2.34, 3.5)): fence_at([W(u, v0), W(u, v1)], [], 0, 0, 0, .8, s=1.05)
    rest = [tuple(v) for v in ITEM["w_fire_nw"]["path"] if v[1] < a[1] - 21]; fence_at([W(.45, -.05), W(.45, -19.6)] + rest, [5.8, 12.15, 18.5], 1.5, .4, 2.7, .8)


def bar_barrier():
    """long white sliding barrier across the entrance of the fire yard"""
    p = part("rails"); it = ITEM["f_fire_bar"]; f = Face(it["path"][0], it["path"][-1]); z = max(gz(f.xy(s)) for s in (0, f.L / 2, f.L)); n = 10
    for i in range(n): s0, s1 = f.L * i / n, f.L * (i + 1) / n; fbox(p, "civ_letters_white" if i % 2 else "civ_red", f, s0, s1, z + .88, z + 1.0, -.05, .05, "FKTB")
    fbox(p, "civ_white", f, 0, f.L, z + .3, z + .36, -.03, .03, "FKTB"); [fbox(p, "civ_white", f, s - .03, s + .03, z + .1, z + .9, -.03, .03, "FKLR") for s in np.linspace(.1, f.L - .1, 7)]
    for s in (-.3, f.L + .3): x, y = f.xy(s); box_on(p, "civ_graphite", x, y, feet(x, y), (.18, .3, 1.25 + gz((x, y)) - feet(x, y)), f.rot, .01, "xXyYZ")


def police_side():
    fence_at(simplify(ITEM["f_police_nw"]["path"], [0] * len(ITEM["f_police_nw"]["path"]), .15)[0], [8.6, 17.5, 26.5, 35.4], 1.2, .35, 2.2, .35)
    fence_with_piers("f_police_sw", 3.0, .6, .4, 2.25, .35)
    p = part("rails"); it = ITEM["f_police_gate"]; f = Face(it["path"][0], it["path"][-1]); bar_gate(p, f, .3, f.L - 2.7, 1.85); bar_gate(p, f, f.L - 2.3, f.L - .3, 1.85, wheels=False); q = part()
    for s in (f.L - 2.5, f.L): x, y = f.xy(s); pier(q, BID, x, y, f.rot, .4, .4, feet(x, y), gz((x, y)) + 2.25, "civ_stone", stone=True)
    w = ITEM["f_police_sw"]["path"]
    for i, c in ((0, "civ_flag_white"), (1, "civ_flag_orange"), (2, "civ_flag_white")): x, y = w[i]; flag_pole(q, x, y, gz((x, y)) + 2.3, 2.6, c, r=.022, size=(1.05, .7), national=c.endswith("white"), key=f"fp{i}", wind=-150)
    # border to the ambulance yard: pickets on a low wall as far as the bins, then a full wall (the survey's line lies up to 0.8 m beside the one of the 2026 aerial photo)
    D = [tuple(v) for v in BLD["police"]["poly"]]; X = Loc(D[1], D[2]); V = [tuple(X(*v)) for v in ((20.42, 26.7), (20.3, 15), (20.15, 3), (20.05, -6.85), (19.88, -10.5))]; picket_run(q, V[:4])
    pts = dense(V[3:], 1.9); plaster_wall(q, BID, pts, [gz(v) + 2.15 for v in pts], [feet(*v) for v in pts], .22, "civ_plaster_wall", "civ_coping", 1.6, .03, .05)
    # back of the yards towards the slope: pickets on a low wall, the first part beside the ambulance station is a full wall
    path = [tuple(v) for v in ITEM["f_station_ne"]["path"]]; cut = tuple(lerp(np.array(path[2]), np.array(path[3]), .47)); pts = dense(path[:3] + [cut], 2.6); plaster_wall(q, BID, pts, [gz(v) + 1.75 for v in pts], [feet(*v) for v in pts], .22, "civ_plaster_wall", "civ_coping", 1.4); picket_run(q, [cut] + path[3:])


def foot(pts, i, d=.45):
    """foot of a wall at point i of its line: below the lower ground of both sides, because some of these walls hold a yard"""
    k = min(i, len(pts) - 2); f = Face(pts[k], pts[k + 1]); return min(feet(*f.xy(f.L if i > k else 0, e)) for e in (-d, 0, d))


def picket_run(q, path, h=.42):
    path, _ = simplify(path, [0] * len(path), .1); pts = dense(path, 2.0); base = lambda v: max(gz(v), gz((v[0], v[1] - .5))); zt = [base(v) + h for v in pts]; plaster_wall(q, BID, pts, zt, [foot(pts, i) for i in range(len(pts))], .22, "civ_plaster_wall", "civ_coping", 2.0, .02, .04)
    for a, b, za, zb in zip(pts, pts[1:], zt, zt[1:]): f = Face(a, b); inst("civic_picket", *f.xy(f.L / 2), min(za, zb) + .04, f.rot, s=.95, wd=(f.L + .05, .06))


def drive_walls():
    """mouth of the ambulance drive: high stone wall with a barred opening, sliding gate, low stone wall in front of the bins; the garden fence goes on beside it"""
    p = part(); g = part("rails"); a, b = ITEM["w_drive"]["path"][0], ITEM["w_drive"]["path"][-1]; f = Face(a, b); L1 = 8.55; t = .24; z0 = max(gz(f.xy(s, d)) for s in (.5, 4, 8) for d in (.6, -.6)); H = z0 + 2.25; o0, o1, h0, h1 = 5.75, 8.05, .12, 1.95
    r = Face(f.xy(f.L, -t), f.xy(0, -t)); zb = min(gz(f.xy(s, d)) for s in (0, 4, 8.5) for d in (.4, -.6)) - .3
    for w, S in ((f, lambda u: u), (r, lambda u: f.L - u)):                       # both faces with the opening
        lo, hi = sorted((S(o0), S(o1))); e0, e1 = sorted((S(0), S(L1)))
        for s0, s1, y0, y1 in ((e0, lo, zb, H), (hi, e1, zb, H), (lo, hi, zb, z0 + h0), (lo, hi, z0 + h1, H)): stones(p, w, s0, s1, y0, y1, zg=z0, key=f"dw{s0:.1f}{y0:.1f}", ch=.3, ln=.62)
    for s_, y0, y1, side in ((o0, h0, h1, "R"), (o1, h0, h1, "L")): fbox(p, "civ_stone", f, s_ - .001 if side == "L" else s_, s_ if side == "L" else s_ + .001, z0 + y0, z0 + y1, -t, 0, side)
    p.quad("civ_coping", f.P(o0, z0 + h0, 0), f.P(o1, z0 + h0, 0), f.P(o1, z0 + h0, -t), f.P(o0, z0 + h0, -t)); p.quad("civ_stone", f.P(o0, z0 + h1, -t), f.P(o1, z0 + h1, -t), f.P(o1, z0 + h1, 0), f.P(o0, z0 + h1, 0), color=(.6, .6, .6, .5))
    for s_, sg in ((0, "L"), (L1, "R")): e = Face(f.P(0, 0, -t)[:2], f.P(0, 0)[:2]) if sg == "L" else Face(f.P(L1, 0)[:2], f.P(L1, 0, -t)[:2]); plain(p, "civ_stone", e, 0, t, zb, H, zg=z0)
    fbox(p, "civ_coping", f, -.04, L1 + .04, H, H + .07, -t - .05, .05, "FKLRTB"); pbox(BID, ccw([f.xy(0), f.xy(L1), f.xy(L1, -t), f.xy(0, -t)]), zb + .2, H + .07, "civ_stone", "civ_coping")
    for y in (h0 + .02, h1 - .07): fbox(g, "civ_white", f, o0, o1, z0 + y, z0 + y + .05, -.14, -.09, "FKTB")       # white bars in the opening
    for i in range(20): x = lerp(o0 + .06, o1 - .06, i / 19); fbox(g, "civ_white", f, x - .01, x + .01, z0 + h0, z0 + h1, -.125, -.105, "FKLR")
    bar_gate(g, f, L1 + .12, f.L - .25, 1.95, "civ_picket", .12); xy = f.xy(f.L - .05); pier(p, BID, *xy, f.rot, .3, .3, feet(*xy), gz(xy) + 2.1, "civ_stone", stone=True)
    D = [tuple(v) for v in BLD["police"]["poly"]]; X = Loc(D[1], D[2])               # the yard has the axes of the police building
    pts = [tuple(X(u, -6.95)) for u in (20.1, 22.6, 25.0)]; zt = [max(gz(v) for v in pts) + 1.15] * 3; plaster_wall(p, BID, pts, zt, [feet(*v) for v in pts], .2, "civ_stone", "civ_coping", .8)
    for u, c in ((20.9, "civ_bin"), (21.7, "civ_bin"), (22.5, "civ_bin"), (23.4, "civ_navy")): x, y = X(u, -7.55); box_on(p, c, x, y, gz((x, y)) - .3, (.55, .6, 1.3), X.rot + 4 * math.sin(u * 9), .02); box_on(p, c, x, y, gz((x, y)) + 1.0, (.6, .66, .05), X.rot + 4 * math.sin(u * 9), .015)
    # picket fence along the pavement, with the open garden gate in the middle; a small store in the garden
    for q in ([(34.35, -9.13), (43.0, -8.0), (51.6, -6.98)], [(53.25, -6.92), (65.0, -5.4)]):
        w = [tuple(X(*v)) for v in q]; low_wall(p, w, .28, .18, "civ_plaster_wall", capw=.015, caph=.03)
        for k in (0, -1): pier(p, BID, *w[k], X.rot, .3, .3, feet(*w[k]), gz(w[k]) + 2.0, "civ_stone", stone=True)
        for c, d in zip(w, w[1:]):
            e = Face(c, d); n = max(1, round(e.L / 2)); [inst("civic_picket", *e.xy(e.L * (i + .5) / n), min(gz(e.xy(e.L * i / n)), gz(e.xy(e.L * (i + 1) / n))) + .3, e.rot, s=.85, wd=(e.L / n + .05, .06)) for i in range(n)]
    q = [tuple(X(*v)) for v in ((37.7, -5.75), (39.65, -5.75), (39.65, -3.1), (37.7, -3.1))]; gable_shed(p, q, max(gz(v) for v in q), 1.9, .4, X.f.n, "alu_silver", "corrugated_grey", .12); x, y = X(41.5, -4.3); box_on(p, "civ_white", x, y, feet(x, y), (.95, .95, 1.25), X.rot, .02)


def forecourt():
    """planter of split-face blocks with a smooth coping, soil inside"""
    p = part(); it = ITEM["w_t5_planter"]; ring = [tuple(v) for v in it["path"][:-1]]; ring = ccw(ring); t = .3; inn = offset(ring, -t); pts = [gz(v) for v in ring]; low = [min(gm.ground_z(*v), gm.top_z(*v)) for v in ring]; n = len(ring); h = it["h"]
    # height: the coping stays level with the forecourt railing's foot
    zt = [min(low[i], Z(-1.32)) + h for i in range(n)]; zt = [sum(zt[(i + k) % n] for k in (-1, 0, 1)) / 3 for i in range(n)]; R = rng("planter")
    for i in range(n):
        j = (i + 1) % n; a, b = ring[i], ring[j]; f = Face(a, b); m = max(1, round(f.L / .5)); B_ = Batch(p, "civ_stone"); z0 = min(low[i], low[j]) - .3
        for k in range(m):
            s0, s1 = f.L * k / m, f.L * (k + 1) / m; T0, T1 = lerp(zt[i], zt[j], s0 / f.L), lerp(zt[i], zt[j], s1 / f.L); g0, g1 = lerp(low[i], low[j], s0 / f.L), lerp(low[i], low[j], s1 / f.L)
            for u0, u1 in ((-.5, .02), (.02, .5), (.5, 1)):
                c = R.uniform(.82, 1); y = lambda u, lo, hi: lerp(lo, hi, u) if u >= 0 else lo - .3; q = [f.P(s0, y(u0, g0, T0)), f.P(s1, y(u0, g1, T1)), f.P(s1, y(u1, g1, T1)), f.P(s0, y(u1, g0, T0))]; B_.add(q, [(s0, q[0][2]), (s1, q[1][2]), (s1, q[2][2]), (s0, q[3][2])], [(c * .84, c * .83, c * .8, .6)] * 2 + [(c, c, c * .99, .95)] * 2)
        B_.flush(); g = Face(inn[j], inn[i]); plain(p, "civ_stone", g, 0, g.L, min(zt[i], zt[j]) - .4, min(zt[i], zt[j]), zg=-99, ds=9)
    sweep(p, "civ_coping", ring, [(.03, 0), (.03, .06), (-t - .02, .06), (-t - .02, 0)], True, z=zt); pr = proxy(BID)
    for i in range(n): j = (i + 1) % n; a, b, c, d = ring[i], ring[j], inn[j], inn[i]; pr.quad("civ_stone", (*a, low[i] - .1), (*b, low[j] - .1), (*b, zt[j] + .06), (*a, zt[i] + .06)); pr.quad("civ_coping", (*a, zt[i] + .06), (*b, zt[j] + .06), (*c, zt[j] + .06), (*d, zt[i] + .06))
    m = np.mean(zt) - .12; soil = K.part("site/civic_yards/soil", rt="ground"); from shapely.geometry import Polygon
    S = Polygon(inn).buffer(0); S = max(getattr(S, "geoms", [S]), key=lambda g: g.area); Rz = lambda x, y: _near(ring, zt, x, y) - .10; roof(soil, "mulch", ccw(list(S.exterior.coords)[:-1]), 0, 1.2, "soil", slope=Rz, ao0=.6)
    # railing on the coping towards the forecourt
    f_ = ITEM["f_t5_planter"]; path, _ = simplify(f_["path"], [0] * len(f_["path"]), .08)
    for a, b in zip(path, path[1:]):
        f = Face(a, b); k = max(1, round(f.L / 2)); [inst("civic_rail", *f.xy(f.L * (i + .5) / k, 0), _near(ring, zt, *f.xy(f.L * (i + .5) / k)) + .05, f.rot, wd=(f.L / k + .05, .06)) for i in range(k)]


def _near(ring, zt, x, y):
    w = [1 / (((x - a) ** 2 + (y - b) ** 2) ** 1.5 + 1e-6) for a, b in ring]; return sum(q * z for q, z in zip(w, zt)) / sum(w)


ROW = [(-2.2, .2), (-5, .35), (-8.2, .05), (-11.5, -.55), (-14.8, -1.35), (-18.2, -1.77), (-21.6, -2.4), (-24.9, -2.8)]   # rest of the row up to the bus stop, measured from the first surveyed stone
EDGE = [(-27.3, -3.14), (-33.1, -3.1), (-38.9, -3.3), (-44.7, -3.27), (-49.0, -3.5), (-52.4, -3.68), (-55.0, -3.85), (-56.4, -4.4), (-57.3, -5.5), (-57.7, -6.7)]   # edging of dark split stone from there round the corner of the junction


def edging():
    p = part(); a = np.array(ITEM["w_boulders"]["path"][0]); pts = dense([tuple(a + v) for v in EDGE], .5); R = rng("edging")
    for u, v in zip(pts, pts[1:]):
        f = Face(u, v); g = gz(f.xy(f.L / 2, .25)); top = max(g + .36, gz(f.xy(f.L / 2, -.25)) + .05) + R.uniform(-.015, .015); z = g - .3; c = R.uniform(.72, 1); p.color = (c, c, c, .9); box_on(p, "civ_basalt", *f.xy(f.L / 2), z, (f.L - .02, .2 + R.uniform(-.02, .02), top - z), f.rot + R.uniform(-1.5, 1.5), .018, "xXyYZ")
    p.color = None


def boulders():
    """two rough courses of limestone blocks on the slope behind the sidewalk, five shapes turned and scaled"""
    from build_near_civic_assets import ROCKS
    it = ITEM["w_boulders"]; R = rng("boulder"); a = np.array(it["path"][0]); path = [tuple(a + v) for v in ROW[::-1]] + [tuple(v) for v in it["path"]]; q, s, zs = resample(path, None); L_ = s[-1]; last = None
    for row, off in enumerate((0.0, .45)):
        t = R.uniform(0, .5)
        while t < L_ - .3:
            k = R.choice([k for k in ROCKS if k != last]); last = k; sc = R.uniform(.9, 1.1); w, _, h = (v * sc for v in ROCKS[k])
            (x, y), _ = at(q, s, zs, min(L_, t + w / 2)); (x2, y2), _ = at(q, s, zs, min(L_, t + w / 2 + .3)); d = _norm(np.array([x2 - x, y2 - y]) + 1e-9); m = np.array([d[1], -d[0]]); m = m if gz((x + m[0], y + m[1])) < gz((x - m[0], y - m[1])) else -m                      # m points downhill
            c = np.array([x, y]) - m * (off + R.uniform(-.07, .07)); g = min(gm.top_z(*(c + m * .3)), gm.top_z(*c)); z = g - .32 if row == 0 else g + R.uniform(.24, .32); r = math.degrees(math.atan2(d[1], d[0])) + R.uniform(-6, 6) + (180 if R.random() < .5 else 0)
            if row == 0 or R.random() < .95: inst(f"civic_rock_{k}", *c, z, r, s=sc)
            t += w * .95

def build():
    rail_run("f_t5_kerb", "civic_rail_arc"); rail_run("f_t5_lot", "civic_rail", path=[tuple(ITEM["f_t5_lot"]["path"][-1]), tuple(np.add(ITEM["f_t5_lot_end"]["path"][-1], (.25, .05)))]); rail_run("f_t5_lot_end", "civic_rail"); rail_run("f_fire_side", "civic_rail"); pipe_run("f_t5_ramp", (.98, .55), "steel_painted_dark"); pipe_run("f_hashalom_rail", (.98, .55), "steel_galv")
    police_side(); drive_walls(); fire_front(); fire_gate(); bar_barrier(); forecourt(); boulders(); edging()
    fire_corner()
