"""Four-storey office building at the junction (Target 5): curtain wall with a perforated band, two graphite panel towers, corner portico,
roof plant, rear wing, parking deck.  Plan measures (u, v): u along the first front (SE -> NW), v into the building."""
from build_near_civic_things import *
from build_near_civic_things import _norm

ID = "target5"; B = BLD[ID]; Q = parts(ID); O = [tuple(v) for v in B["poly"]]; L = Loc(O[1], O[2]); n_ = len(O)
ZR = Q["main"]["roof"]["z"]; ZC = Q["main"]["z1"]; ZT = Q["se_tower"]["z1"]; SE_T = [tuple(v) for v in Q["se_tower"]["poly"]]; NW_T = [tuple(v) for v in Q["nw_tower"]["poly"]]
GLASS_ = ("civ_glass_navy", "civ_glass_navy", "civ_glass_navy_b", "civ_glass_a"); LITS = ("civ_lit_white", "civ_lit_warm", "civ_lit_white", "civ_lit_dim")
UP = [Z(v) for v in (8.0, 8.7, 10.2, 11.75, 13.3, 14.8, 16.3, 17.7)]; LOW = [Z(v) for v in (3.05, 4.3, 5.55, 6.8)]


def fg(f, n=5, d=.3): return min(gm.top_z(*f.xy(f.L * (i + .5) / n, d)) for i in range(n))
def fz(f, s): return gm.top_z(*f.xy(clamp(s, .1, f.L - .1), .25))


def panels(p, f, s0, s1, z0, z1, ops=(), pw=1.52, ph=.75, d=0.0, mat="civ_graphite", zg=None, key="", zbase=None, gap=.006):
    """composite sheets with open 12 mm joints over a dark back"""
    ops = [o for o in ops if o[1] > s0 and o[0] < s1 and o[3] > z0 and o[2] < z1]; zg = z0 if zg is None else zg; zb = Z(-.6) if zbase is None else zbase; R = rng(key, f.L, s0, z0); n = max(1, round((s1 - s0) / pw)); S = [lerp(s0, s1, i / n) for i in range(n + 1)]; k0 = math.floor((z0 - zb) / ph); Y = [zb + ph * k for k in range(k0, k0 + int((z1 - z0) / ph) + 3)]; Y = sorted({z0, z1, *[y for y in Y if z0 + .12 < y < z1 - .12]}); X = sorted({*S, *[q for o in ops for q in o[:2] if s0 < q < s1]}); H = sorted({*Y, *[q for o in ops for q in o[2:4] if z0 < q < z1]}); tone = {}; b = Batch(p, mat)
    for a, c in zip(X, X[1:]):
        for e, g in zip(H, H[1:]):
            m, w = (a + c) / 2, (e + g) / 2
            if c - a < .02 or g - e < .02 or any(o[0] < m < o[1] and o[2] < w < o[3] for o in ops): continue
            i, j = sum(m > q for q in S), sum(w > q for q in Y); t = tone.setdefault((i, j), 1 - abs(R.gauss(0, .035))); a1 = a + (gap if a in S else 0); c1 = c - (gap if c in S else 0); e1 = e + (gap if e in Y else 0); g1 = g - (gap if g in Y else 0); lv = lambda z: .5 + .5 * clamp((z - zg) / 1.2); sh = lambda z: 1 - .14 * (1 - clamp((z - zg) / .8))
            b.add([f.P(a1, e1, d), f.P(c1, e1, d), f.P(c1, g1, d), f.P(a1, g1, d)], [(a1, e1), (c1, e1), (c1, g1), (a1, g1)], [(t * sh(e1),) * 3 + (lv(e1),)] * 2 + [(t * sh(g1),) * 3 + (lv(g1),)] * 2)
    b.flush(); plain(p, "civ_graphite_joint", f, s0, s1, z0, z1, ops, d - .02, clean=True, ds=99)


def soffit_reveal(p, f, o, dep, mat="civ_graphite", c=.75): reveal(p, mat, f, *o, 0, -dep, c, c * .7)


def curtain(p, f, s0, s1, band=True, shop=True, key="", pitch=1.52, end=(True, True), ztop=None, units=None):
    """stick curtain wall: leaning panes, silver caps, perforated band, double-height shopfront"""
    R = rng(ID, key); n = max(1, round((s1 - s0) / pitch)); w = (s1 - s0) / n; ztop = ZC - .2 if ztop is None else ztop; X = [s0 + i * w for i in range(n + 1)]; rows = [*(LOW if band else [Z(v) for v in (3.05, 4.3, 5.55, 6.8)]), *([UP[0]] if band else [Z(7.6)]), *UP[1:-1], ztop]; g = [fz(f, x) for x in X]
    # rooms that are lit in the evening: runs of 2-5 bays on one floor
    lit = {}
    for fl in ((8.0, 11.0), (11.0, 14.5), (14.5, 18)):
        i = 0
        while i < n: k = R.randint(2, 5); on = R.random() < .24; t = R.choice(LITS); lit.update({(fl, j): t for j in range(i, min(n, i + k)) if on}); i += k
    for i in range(n):
        a, b = X[i], X[i + 1]
        for r, (z0, z1) in enumerate(zip([None, *rows], rows)):
            if z0 is None: continue
            if band and abs(z0 - LOW[-1]) < 1e-6: continue
            zm = (z0 + z1) / 2 - DZ; t = next((v for (fl, j), v in lit.items() if j == i and fl[0] < zm < fl[1]), None); blind = zm > 8.7 and R.random() < .05; tilted(p, t if t and R.random() < .9 else R.choice(GLASS_), f, a, b, z0, z1, 0, R, .0055, (1, 1, 1, .95))
            if blind: q = lerp(z1, z0, R.uniform(.3, 1)); fbox(p, "civ_blind", f, a + .04, b - .04, q, z1 - .03, 0, .004, "F", (.30, .31, .33, .5))
    if band:                                                                  # light perforated sheets in a flat frame
        for i in range(n): c = R.uniform(.93, 1); fbox(p, "civ_band", f, X[i] + .012, X[i + 1] - .012, LOW[-1] + .02, UP[0] - .02, 0, .05, "FTB", (c, c, c, .95), [(z, s) for s, z in ((X[i], LOW[-1]), (X[i + 1], LOW[-1]), (X[i + 1], UP[0]), (X[i], UP[0]))])
        fbox(p, "civ_graphite_joint", f, s0, s1, LOW[-1], UP[0], -.01, .01, "F")
    # caps
    e0 = s0 if end[0] else s0 + .03
    for i, x in enumerate(X): a, b = max(s0, x - .026), min(s1, x + .026); fbox(p, "civ_mullion", f, a, b, g[i] - .05, ztop, 0, .075, "FLR", (.93, .94, .95, .9)); 
    for z in rows[1:] if not shop else rows: fbox(p, "civ_mullion", f, s0, s1, z - .026, z + .026, 0, .068, "FTB", (.9, .91, .92, .9))
    # ground floor
    U = units or []; done = set()
    for i in range(n):
        a, b = X[i], X[i + 1]; u = next((q for q in U if q[0] <= i < q[1]), None); z0 = min(g[i], g[i + 1])
        if u and i == u[0]:
            c, e = X[u[0]], X[u[1]]; m = (c + e) / 2; pan = u[2] if len(u) > 2 else "door"; fbox(p, "civ_band", f, c + .03, e - .03, Z(3.08), Z(4.27), 0, .06, "FLRTB", (.80, .81, .82, .9), [(v, s) for s, v in ((c, 3), (e, 3), (e, 4.3), (c, 4.3))])
            for x0, x1 in ((c, m), (m, e)): tilted(p, R.choice(("civ_glass_a", "civ_lit_dim", "window_dark")), f, x0 + .08, x1 - .04, z0 + .1, Z(2.98), -.12, R, .004); [fbox(p, "alu_silver", f, q0, q1, y0, y1, -.13, -.06, "FLRTB", (.92, .92, .92, .85)) for q0, q1, y0, y1 in ((x0 + .02, x0 + .09, z0, Z(3.02)), (x1 - .06, x1 + .0, z0, Z(3.02)), (x0 + .09, x1 - .06, z0 + .01, z0 + .12), (x0 + .09, x1 - .06, Z(2.92), Z(3.02)))]; h = x1 - .13 if x0 == c else x0 + .13; fbox(p, "alu_silver", f, h - .015, h + .015, z0 + .85, z0 + 1.5, -.06, .01, "FLRTB")
            reveal(p, "alu_silver", f, c + .02, e - .02, z0 - .02, Z(3.04), .05, -.13, .8, .6, sill=False)
        if not u:
            tilted(p, "civ_lit_white" if R.random() < .12 else R.choice(("civ_glass_a", "civ_glass_navy", "window_dark")), f, a, b, z0 + .1, Z(3.05), 0, R, .004)
            if R.random() < .18: tilted(p, "civ_blind", f, a + .1, b - .1, Z(.9), Z(2.4), .004, R, 0, (.5, .52, .55, .7))
        if i == 0 or i == n - 1 or R.random() < 2: fbox(p, "steel_painted_dark", f, a, b, z0 - .35, z0 + .1, -.2, .04, "FT", (.8, .8, .8, .6))
    for i in (0, *[q for u in U for q in u[:2]], n):                          # wide silver posts between the shop units
        fbox(p, "alu_silver", f, max(s0, X[i] - .06), min(s1, X[i] + .06), g[i] - .1, Z(3.05), 0, .1, "FLR", (.9, .9, .9, .85))
    k = max(1, round((s1 - s0) / 4.56))                                       # proxies per floor and room
    for i in range(k):
        a, b = lerp(s0, s1, i / k), lerp(s0, s1, (i + 1) / k)
        for z0, z1 in ((min(g) + .05, LOW[-1]), (UP[0], UP[3]), (UP[3], UP[5]), (UP[5], ztop)): pquad(ID, f, a + .05, b - .05, z0 + .04, z1 - .04, lit=R.random() < .15, d=.09)
    if band: pquad(ID, f, s0, s1, LOW[-1] + .02, UP[0] - .02, d=.09, mat="alu_silver")


def corner_windows(p, f, s0, s1, cols, perf):
    """green corner glazing of the SE tower"""
    R = rng(ID, "corner", s0); Y = [lerp(Z(8.65), Z(15.5), i / 7) for i in range(8)]; w = (s1 - s0) / cols
    for i in range(cols):
        for j, (a, b) in enumerate(zip(Y, Y[1:])):
            x0, x1 = s0 + i * w, s0 + (i + 1) * w
            if f is FSE and i == perf and j in (2, 6): fbox(p, "civ_band", f, x0, x1, a, b, -.08, -.05, "F", (.97, .97, .97, .9), [(z, s) for s, z in ((x0, a), (x1, a), (x1, b), (x0, b))])
            else: tilted(p, "civ_lit_warm" if R.random() < .12 else "civ_glass_green" if f is FSE else R.choice(("civ_glass_navy", "civ_glass_green")), f, x0, x1, a, b, -.08, R, .006, (1, 1, 1, .85))
    for i in range(cols + 1): x = s0 + i * w; fbox(p, "civ_mullion", f, max(s0, x - .03), min(s1, x + .03), Y[0], Y[-1], -.08, -.01, "FLR", (.93, .94, .95, .9))
    for y in Y: fbox(p, "civ_mullion", f, s0, s1, max(Y[0], y - .03), min(Y[-1], y + .03), -.08, -.012, "FTB", (.93, .94, .95, .9))
    [pquad(ID, f, s0, s1, a, b) for a, b in ((Y[0], Y[3]), (Y[3], Y[7]))]


FNE, FSE = Face(O[0], O[1]), Face(O[14], O[0]); F1, F2, F3 = Face(O[1], O[2]), Face(O[2], O[3]), Face(O[3], O[4]); FN, FW = Face(O[4], O[5]), Face(O[5], O[6])


def blank_sign(p, f, s0, s1, z0, z1, mat, d0=.04, d1=.14, line=None):
    """plain sign panel on spacers (no names, no logos)"""
    fbox(p, mat, f, s0, s1, z0, z1, d0, d1, "FKLRTB", (.96, .96, .96, .95)); fbox(p, "metal_black", f, s0 + .1, s1 - .1, z0 + .1, z1 - .1, 0, d0, "LRTB")
    if line: fbox(p, line, f, s0 + .15, s1 - .15, z0 + .1, z0 + .16, d1, d1 + .004, "F")


def se_tower():
    p = K.part(f"site/{ID}/front"); R = rng(ID, "se"); g = min(fg(FNE), fg(FSE)); zt = ZT - .06; po = Z(4.3); pn, ps = feats(ID, "portico")[1]["s"][1], feats(ID, "portico")[0]["s"][0]; cs, cn = feats(ID, "corner_window")
    win = [(q["s"][0], q["s"][1], *q["z"]) for q in feats(ID, "window") if np.allclose(q["a"], O[14], atol=.02)]; lv = [(q["s"][0], q["s"][1], *q["z"]) for q in feats(ID, "louvre")]
    cwS, cwN = (cs["s"][0], FSE.L, *cs["z"]), (0, cn["s"][1], *cn["z"]); col = .9
    panels(p, FSE, 0, FSE.L, g - .3, zt, [*win, *lv, cwS, (ps, FSE.L, g - 1, po)], zg=g, key="se"); panels(p, FNE, 0, FNE.L, g - .3, zt, [cwN, (0, pn, g - 1, po)], zg=g, key="ne")
    for o in win: window(p, ID, FSE, *o, R, depth=.12, wall="civ_graphite", sill="alu_silver", frame="alu_silver", cols=2, lit=.6, blind=0)
    for o in lv: louvre(p, FSE, *o, mat="alu_silver", wall="civ_graphite")
    corner_windows(p, FSE, *cwS[:2], 2, 0); corner_windows(p, FNE, *cwN[:2], 4, -1); reveal(p, "civ_graphite", FSE, cwS[0], cwS[1] + .2, cwS[2], cwS[3], 0, -.09, .8, .6); reveal(p, "civ_graphite", FNE, -.2, cwN[1], cwN[2], cwN[3], 0, -.09, .8, .6)
    c = np.array(O[0]); fbox(p, "civ_mullion", FNE, -.02, .05, cwN[2], cwN[3], -.08, .0, "FLR", (.9, .9, .9, .9))
    # portico: soffit, back walls, square column, entrance with a round badge
    dv = 3.6; T = Loc(O[0], O[1]); zs = po; P_ = lambda u, v, z: T(u, v, z); us = FSE.L - ps                                       # opening depth along the SE side
    r = [T(0, 0), T(pn, 0), T(pn, us), T(0, us)]; r = ccw(r); p.flat("civ_graphite", r, z=zs, up=False, color=(.62, .62, .62, .5))
    a = Face(T(0, us), T(pn, us)); b = Face(T(pn, us), T(pn, 0)); ent = (1.5, 3.9, g + .02, Z(2.5)); panels(p, a, 0, a.L, g - .3, zs, [ent], zg=g, key="pa"); panels(p, b, 0, b.L, g - .3, zs, zg=g, key="pb"); door(p, ID, a, *ent, "alu_dark", leaves=2, glazed=True, frame="alu_dark", wall="civ_graphite", R=R); tilted(p, "civ_lit_warm", a, ent[0], ent[1], Z(2.5), Z(3.6), .005, R, 0); fbox(p, "alu_dark", a, ent[0] - .05, ent[1] + .05, Z(2.47), Z(2.55), 0, .05, "FTB"); disc(p, "civ_letters_red", a, ent[1] + .55, Z(2.1), .3, .06, 20); letters(p, "civ_letters_white", a, ent[1] + .4, ent[1] + .72, Z(1.95), .3, "B", d=.075, thick=.01)
    e = Face(T(0, us), T(0, us - .02)); q = [T(0, 0), T(col, 0), T(col, col), T(0, col)]; q = ccw(q)
    for i in range(4): f = Face(q[i], q[(i + 1) % 4]); panels(p, f, 0, f.L, g - .3, zs, pw=.9, zg=g, key=f"col{i}")
    for u, v in ((1.8, 1.2), (3.9, 1.2)): c = T(u, v); p.cyl(c, .11, zs - .015, zs - .002, "civ_lit_warm", seg=12, bottom="civ_lit_warm")
    fbox(p, "civ_lit_white", FSE, ps + .4, ps + .75, zs + .12, zs + .2, 0, .06, "FLRB")
    # signs become plain panels
    s = feats(ID, "sign"); blank_sign(p, FSE, *s[0]["s"], Z(18.95), Z(19.85), "civ_letters_white", line="civ_letters"); blank_sign(p, FSE, s[1]["s"][0], s[1]["s"][1], Z(16.85), Z(17.7), "civ_letters_white"); blank_sign(p, FSE, *s[2]["s"], Z(14.8), Z(15.5), "civ_sign_blue"); blank_sign(p, FNE, *s[3]["s"], Z(18.15), Z(19.45), "civ_letters_white", .1, .22)
    for ss, z in ((1.9, 12.3), (8.6, 5.6), (6.3, 9.2)): fbox(p, "alu_silver", FSE, ss, ss + .16, Z(z), Z(z + .2), 0, .14, "FLRTB")
    # free-standing letter on the paving
    q = next(q for q in B["free"] if q["kind"] == "steel_letters" and q["text"] == "B"); big_letter(p, q, "metal_black", Loc(O[0], O[1])(2.45, -1.67))
    pbox(ID, [T(0, 0), T(FNE.L, 0), (T(FNE.L, FSE.L)), T(0, FSE.L)], po, ZR, "civ_graphite", "civ_membrane_white"); pbox(ID, [T(0, us), T(FNE.L, us), T(FNE.L, FSE.L), T(0, FSE.L)], g - .3, po, "civ_graphite", "civ_graphite"); pbox(ID, [T(pn, 0), T(FNE.L, 0), T(FNE.L, us), T(pn, us)], g - .3, po, "civ_graphite", "civ_graphite"); pbox(ID, q_ := [T(0, 0), T(col, 0), T(col, col), T(0, col)], g - .3, po, "civ_graphite", "civ_graphite"); K.parts[f"site/{ID}/rt"].flat("civ_graphite", r, z=po, up=False); [pquad(ID, f, a_, b_, z0, z1, mat=m) for f, a_, b_, z0, z1, m in ((FSE, *s[0]["s"], Z(18.95), Z(19.85), "plastic_white"), (FSE, *s[1]["s"], Z(16.85), Z(17.7), "plastic_white"), (FNE, *s[3]["s"], Z(18.15), Z(19.45), "plastic_white"))]


def steps(p):
    """three curved steps in front of entrance A; the surveyed ground has no edge there, so they lie on it as flat stone rings, with their handrails"""
    X = Loc(O[4], O[5]); C = np.array((4.1, -1.3)); at_ = lambda r, a: X(*(C + r * np.array((math.cos(a), math.sin(a))))); A = np.linspace(math.radians(-112), math.radians(20), 19)
    def ring(r0, r1, h, mat, col):
        for a, b in zip(A, A[1:]):
            q = [at_(r0, a), at_(r1, a), at_(r1, b), at_(r0, b)]; z = [gm.top_z(*v) for v in q]; p.quad(mat, *[(*v, z_ + h) for v, z_ in zip(q, z)], color=col); p.quad(mat, (*q[1], z[1] - .3), (*q[2], z[2] - .3), (*q[2], z[2] + h), (*q[1], z[1] + h), color=(.62, .6, .57, .7))
    for r in (2.35, 2.98, 3.36): ring(r, r + .34, .05, "civ_coping", (.97, .95, .91, .95))
    for a in (-88, -38, 8):
        a = math.radians(a); P = [(*at_(r, a), gm.top_z(*at_(r, a))) for r in (2.45, 3.85)]; tube(p, [(P[0][0], P[0][1], P[0][2] - .3), (P[0][0], P[0][1], P[0][2] + .95), (P[1][0], P[1][1], P[1][2] + .85), (P[1][0], P[1][1], P[1][2] - .3)], .02, "steel_galv", 5)


def big_letter(p, q, mat, at_):
    x, y = at_; a = math.radians(q["rot"] - 90); c, s = math.cos(math.radians(q["rot"])), math.sin(math.radians(q["rot"])); h = q["h"] * .66; w = h * .8; z = gm.top_z(x, y)          # the survey doubles their height: 1.6 m in three photos
    for sg in (1, -1): f = Face((x - sg * c * w / 2, y - sg * s * w / 2), (x + sg * c * w / 2, y + sg * s * w / 2)); letters(p, mat, f, 0, w, z + .02, h, q["text"], d=.11, thick=.22 if sg > 0 else .0)
    p.box((x, y, z - .3), (w * 1.05, .34, .32), "steel_painted_dark", q["rot"], .01, "xXyYZ")


def screens():
    """panel screens above the roof: white inside with steel stays"""
    p = K.part(f"site/{ID}/roof"); t = .22
    for ring, sides, stay in (([O[13], O[14], O[0], O[1]], None, "SE"), ([O[4], O[5], O[6]], None, "NW")):
        path = [np.array(v) for v in ring]
        if stay == "SE": path[0] = path[1] + _norm(np.array(SE_T[2]) - path[1]) * 6.0
        else: path[2] = path[1] + _norm(path[2] - path[1]) * FW.L
        sweep(p, "civ_graphite", path, [(.02, ZT - .06), (.03, ZT - .05), (.03, ZT), (-t - .02, ZT), (-t - .02, ZT - .05)], False, col=(1.0, 1, 1, 1)); inn = offset(path, -t, False)
        for a, b in zip(inn[1:], inn):
            f = Face(a, b); plain(p, "civ_plaster_white", f, 0, f.L, ZR - .02, ZT - .05, zg=ZR, base=.78, k=f.L)
            for s in np.arange(1.2, f.L - .5, 2.4): p.beam(f.P(s, ZR + 1.9, 0), f.P(s, ZR + .03, 1.1), .05, .05, "steel_galv"); box_on(p, "concrete_light", *f.xy(s, 1.1), ZR, (.3, .3, .1), f.rot, 0, "xXyYZ")
        for e, i in ((path[0], 0), (path[-1], -1)): d = _norm(np.subtract(path[1], path[0])) if i == 0 else _norm(np.subtract(path[-1], path[-2])); o, q = np.array(path[i]), np.array(inn[i]); P = [(*o, ZR), (*q, ZR), (*q, ZT - .05), (*o, ZT - .05)]; p.quad("civ_graphite", *(P if i == 0 else P[::-1])[::1])
        pr = proxy(ID)
        for a, b, c, d in zip(path, path[1:], inn, inn[1:]): a, b, c, d = map(tuple, (a, b, c, d)); pr.quad("civ_graphite", (*a, ZR), (*b, ZR), (*b, ZT), (*a, ZT)); pr.quad("civ_plaster_white", (*d, ZR), (*c, ZR), (*c, ZT), (*d, ZT)); pr.quad("civ_graphite", (*a, ZT), (*b, ZT), (*d, ZT), (*c, ZT))


def nw_tower():
    p = K.part(f"site/{ID}/front"); R = rng(ID, "nw"); g, gw = fg(FN), fg(FW); zt = ZT - .06; sl = feats(ID, "glazed_slot")[0]; o = (*sl["s"], g - .3, sl["z"][1]); win = [(q["s"][0], q["s"][1], *q["z"]) for q in feats(ID, "window") if np.allclose(q["a"], O[5], atol=.02)]
    panels(p, FN, 0, FN.L, g - .3, zt, [o], zg=g, key="nn"); panels(p, FW, 0, FW.L, gw - .3, zt, win, zg=gw, key="nw")
    for w in win: window(p, ID, FW, *w, R, depth=.12, wall="civ_graphite", sill="alu_silver", frame="alu_silver", cols=2)
    reveal(p, "civ_graphite", FN, o[0], o[1], g, o[3], 0, -.14, .8, .6, sill=False); Y = [Z(v) for v in (2.35, 3.9, 5.45, 7.0, 8.55, 10.1, 11.65, 13.2, 14.4)] + [o[3]]; m = (o[0] + o[1]) / 2
    for i, (a, b) in enumerate(((o[0], m), (m, o[1]))):
        for y0, y1 in zip([g + .05, *Y], Y): tilted(p, "civ_lit_warm" if R.random() < .3 else R.choice(GLASS_), FN, a, b, y0, y1, -.12, R, .006)
        if i == 0: [fbox(p, "alu_silver", FN, x0, x1, y0, y1, -.12, -.05, "FLRTB", (.92, .92, .92, .9)) for x0, x1, y0, y1 in ((a + .04, a + .12, g, Y[0]), (b - .1, b - .02, g, Y[0]), (a + .12, b - .1, g + .01, g + .12), (b - .2, b - .16, g + .9, g + 1.4))]
    for x in (o[0], m, o[1]): fbox(p, "civ_mullion", FN, max(o[0], x - .03), min(o[1], x + .03), g, o[3], -.12, -.04, "FLR", (.93, .94, .95, .9))
    for y in Y[:-1]: fbox(p, "civ_mullion", FN, o[0], o[1], y - .03, y + .03, -.12, -.045, "FTB", (.93, .94, .95, .9))
    [pquad(ID, FN, o[0], o[1], a, b, lit=l_) for a, b, l_ in ((g, Y[1], 1), (Y[1], Y[4], 0), (Y[4], Y[7], 0), (Y[7], o[3], 0))]
    disc(p, "civ_letters_red", FN, o[0] + .8, Z(1.75), .3, -.02, 20); letters(p, "civ_letters_white", FN, o[0] + .63, o[0] + .97, Z(1.6), .3, "A", d=-.008, thick=.01)
    s = feats(ID, "sign")[4]; blank_sign(p, FN, *s["s"], Z(19.0), Z(19.8), "civ_letters_white", line="civ_letters"); pquad(ID, FN, *s["s"], Z(19.0), Z(19.8), d=.15, mat="plastic_white")
    for ss, z in ((1.6, 3.0), (7.0, 3.0), (7.9, 3.0)): fbox(p, "alu_silver", FN, ss, ss + .2, Z(z), Z(z + .14), 0, .2, "FLRTB")
    big_letter(p, next(q for q in B["free"] if q["kind"] == "steel_letters" and q["text"] == "A"), "civ_navy", Loc(O[4], O[5])(1.64, -.87)); steps(p)
    pbox(ID, NW_T, g - .3, ZR, "civ_graphite", "civ_membrane_white")


def fronts():
    p = K.part(f"site/{ID}/front"); hose = lambda f, s: (fbox(p, "civ_red", f, s, s + .65, fz(f, s) + .1, fz(f, s) + 1.5, 0, .14, "FLRTB"), fbox(p, "civ_letters_white", f, s + .2, s + .45, fz(f, s) + .9, fz(f, s) + 1.1, .14, .144, "F"))
    curtain(p, F1, 0, F1.L, key="f1", units=[(1, 3), (6, 8), (10, 12)]); curtain(p, F2, 0, F2.L, band=False, key="f2"); curtain(p, F3, 0, F3.L, key="f3", units=[(1, 3), (5, 7), (9, 11), (13, 15), (18, 20), (22, 24), (26, 28)])
    for f, s in ((F1, 5.35), (F1, 12.95), (F1, 20.4), (F3, 6.4), (F3, 18.6), (F3, 32.2), (F3, 43.4)): hose(f, s)
    path = [O[1], O[2], O[3], O[4]]; sweep(p, "civ_graphite", path, [(.0, ZC - .2), (.1, ZC - .2), (.12, ZC - .02), (.12, ZC), (-.28, ZC), (-.28, ZC - .12)], False)
    r = K.part(f"site/{ID}/roof"); inn = offset(path, -.28, False)
    for a, b in zip(inn[1:], inn): f = Face(a, b); plain(r, "civ_plaster_white", f, 0, f.L, ZR - .02, ZC - .1, zg=ZR, base=.8, k=f.L)
    M = [tuple(v) for v in Q["main"]["poly"]]; pbox(ID, M, min(fg(F1), fg(F3)) - .3, ZC - .05, "window_dark", "civ_membrane_white")


def rear():
    p = K.part(f"site/{ID}/rear"); R = rng(ID, "rear"); M = [tuple(v) for v in Q["main"]["poly"]]; g = Z(-.6)
    # rendered back wall of the slab, edge by edge from the NW tower to the SE tower; the lowest part is hidden by the deck
    for i in range(4, 8):
        f = Face(M[i], M[(i + 1) % len(M)]); ops = []
        if f.L > 9: n = int((f.L - 1.5) / 3.05); ops = [(1.2 + 3.05 * k, 1.2 + 3.05 * k + 1.9, Z(z), Z(z + 1.45)) for k in range(n) for z in (10.4, 14.2)]
        plain(p, "civ_plaster_white", f, 0, f.L, Z(8.2), ZC - .06, ops, zg=Z(8.8), k=i, base=.78); [window(p, ID, f, *o, R, wall="civ_plaster_white", sill="civ_coping", cols=2, frame="alu_dark", px=i == 7) for o in ops]
        f2 = Face(M[i], M[(i + 1) % len(M)]); fbox(p, "civ_coping", f2, 0, f2.L, ZC - .06, ZC, -.25, .03, "FKTB")
    ft = Face(SE_T[2], SE_T[3]); panels(p, ft, 0, ft.L, Z(8.6), ZR + .5, key="stb"); fbox(p, "civ_graphite", ft, 0, ft.L - 0, ZR + .5, ZR + .56, -.25, .03, "FKT")
    f3 = Face(NW_T[2], NW_T[3]); panels(p, f3, 0, f3.L, Z(8.0), ZR + .5, key="ntb")
    # lower wing: white stone, three rows of square windows, ribbed roof
    W = [tuple(v) for v in Q["rear_wing"]["poly"]]; q = feats(ID, "window_rows")[0]; zt = Q["rear_wing"]["z1"]
    for i in range(4):
        f = Face(W[i], W[(i + 1) % 4]); gg = fg(f) if i < 3 else Z(8); ops = []
        if np.allclose(W[i], q["a"], atol=.05): ops = [(q["s"][0] + k * q["pitch"], q["s"][0] + k * q["pitch"] + .9, z, z + .9) for k in range(9) for z in (Z(2.2), Z(5.7), Z(9.3)) if q["s"][0] + k * q["pitch"] + .9 < f.L]
        elif i == 0: ops = [(x, x + .9, z, z + .9) for x in (1.6, 4.9) for z in (Z(2.2), Z(5.7), Z(9.3))]
        stones(p, f, 0, f.L, max(gg - .3, Z(3)), zt - .2, ops, mat="civ_stone_white", zg=gg, key=f"rw{i}", ch=.5, ln=1.0, joint=.93, var=.02); [window(p, ID, f, *o, R, depth=.12, wall="civ_stone_white", sill="civ_coping", cols=1, frame="alu_dark") for o in ops]
        if gg < Z(2): panels(p, f, 0, f.L, gg - .3, Z(3), [o for o in ops if o[2] < Z(3)], zg=gg, d=.01, key=f"rwb{i}")
        fbox(p, "steel_painted_dark", f, -.1, f.L + .1, zt - .2, zt + .1, -.3, .25, "FKTB")
    X = Loc(W[1], W[2]); D = -X.inv(W[0])[1] if X.inv(W[0])[1] < 0 else X.inv(W[0])[1]; r = Q["rear_wing"]["roof"]; ribbed(p, "civ_white", lambda u, v, z: X(u, v, z), .2, X.f.L - .2, .1, D - .1, lambda u, v: lerp(r["z_low"], r["z_high"], v / D) + .12, pitch=.33, h=.04, key=8, vs=1); pbox(ID, W, Z(-1.2), zt, "civ_stone_white", "civ_white")
    for k in ("rear_terrace_1", "rear_terrace_2"):
        T = [tuple(v) for v in Q[k]["poly"]]; z1 = Q[k]["z1"]; zr = Q[k]["roof"]["z"]
        for a, b in zip(T, T[1:] + T[:1]):
            f = Face(a, b); gg = min(fg(f), Z(2.9)); plain(p, "civ_plaster_white", f, 0, f.L, gg - .3, z1 - .05, zg=gg, k=f.L)
        i2 = offset(ccw(T), -.2); [plain(p, "civ_plaster_white", Face(b, a), 0, Face(b, a).L, zr, z1 - .05, zg=zr, ds=9) for a, b in zip(i2, i2[1:] + i2[:1])]; coping(p, "civ_coping", ccw(T), .2, z1 - .05); roof(p, "roof_bitumen", ccw(i2), zr, 2.4, k); pbox(ID, T, Z(-1.2), z1, "civ_plaster_white", "roof_bitumen")
    deck(p, R)


def deck(p, R):
    D = [tuple(v) for v in Q["deck"]["poly"]]; zt = Q["deck"]["z1"]; zd = Q["deck"]["roof"]["z"]; f = Face(O[12], O[13]); fe = Face(D[7], D[8]); X = Loc(D[7], D[6])                                                          # SE end, X: u along the SW edge towards NW, v outwards
    # SE end: graphite sheets with a long slot and a white door, SW side rendered
    e = Face(D[7], D[8]); g = fg(e); q = feats(ID, "window")[-1]; dr = next(w for w in feats(ID, "door")); ops = [(q["s"][0], q["s"][1], *q["z"]), (dr["s"][0], dr["s"][1], g - .3, g + 2.15)]; ops = [(max(.3, a), min(e.L - .2, b), c, d) for a, b, c, d in ops]; panels(p, e, 0, e.L, g - .3, zt - .06, ops, zg=g, key="dke"); o = ops[0]; reveal(p, "civ_plaster_white", e, *o, 0, -.35, .9, .7); fbox(p, "metal_black", e, o[0], o[1], o[2], o[3], -.36, -.35, "F", (.6, .6, .6, .5)); door(p, ID, e, ops[1][0], ops[1][1], g, g + 2.15, "civ_white", wall="civ_graphite", leaves=2); fbox(p, "civ_letters_white", e, ops[1][0], ops[1][1] - .3, g + 2.6, g + 2.85, 0, .05, "FLRTB")
    j = Face(D[8], O[14]); panels(p, j, 0, j.L, g - .3, zt - .06, zg=g, key="dkj")
    s = Face(D[6], D[7]); gs = fg(s); plain(p, "civ_plaster_white", s, 0, s.L, gs - .3, zt - .05, zg=gs, k=4, ds=5); w = Face(D[5], D[6]); gw = fg(w); plain(p, "civ_plaster_white", w, 0, w.L, gw - .3, gw + 1.6, zg=gw, k=5)
    ring = [D[8], D[7], D[6], D[5]]; path = [D[5], D[6], D[7], D[8]]; t = .22; sweep(p, "civ_coping", path, [(.02, zt - .06), (.03, zt - .05), (.03, zt), (-t - .02, zt), (-t - .02, zt - .05)], False)
    inn = offset(path, -t, False); N = max(1, round(Face(inn[1], inn[2]).L / 4)); [plain(p, "civ_plaster_white", Face(b, a), 0, Face(b, a).L, Z(2.5) if i == 1 else zd - .02, zt - .05, zg=zd, ds=5, k=i) for i, (a, b) in enumerate(zip(inn, inn[1:])) if i]
    # floor with the ramp to the NW
    Y = Loc(O[14], SE_T[2]); from shapely.geometry import Polygon
    ring = Polygon(D).buffer(-.15).buffer(0); zf = lambda x, y: (lambda u: zd if u < 32 else lerp(zd, Z(3.0), clamp((u - 32) / 36)))(L.inv((x, y))[0]); g_ = max(getattr(ring, "geoms", [ring]), key=lambda q_: q_.area); roof(p, "concrete_light", ccw(list(g_.exterior.coords)[:-1]), 0, 2.4, "deck", ao0=.6, slope=zf, tint=(.92, .92, .9))
    pb = next(r for r in B["roof_details"] if r["kind"] == "parking_bays"); a, b = np.array(pb["path"][0]), np.array(pb["path"][1]); u = _norm(b - a); v = np.array([-u[1], u[0]]); L0 = np.hypot(*(b - a)); [p.quad("civ_letters_white", *[(*(a + u * (x + dx) + v * y), zd + .012) for dx, y in ((-.05, .3), (.05, .3), (.05, 5.2), (-.05, 5.2))]) for x in np.arange(0, L0 + .1, 2.5)]
    S = [tuple(v) for v in Q["deck_stair"]["poly"]]; zs = Q["deck_stair"]["z1"]
    for a, b in zip(S, S[1:] + S[:1]): f = Face(a, b); o = [(f.L / 2 - .5, f.L / 2 + .5, zd, zd + 2.1)] if f.L > 4 else []; plain(p, "civ_plaster_white", f, 0, f.L, zd - 5, zs, o, zg=zd, k=f.L); [door(p, ID, f, *w_, "civ_graphite", wall="civ_plaster_white") for w_ in o]
    o = offset(ccw(S), .2); p.sides("civ_white", o, zs, zs + .16); p.flat("civ_white", o, z=zs + .16); p.flat("civ_white", o, z=zs, up=False, color=(.6, .6, .6, .5)); pbox(ID, [D[8], D[0], D[4], D[5], D[6], D[7]], Z(-.6), zd, "civ_plaster_white", "concrete_light"); pbox(ID, S, zd, zs + .16, "civ_plaster_white", "civ_white")
    pr = proxy(ID); [pr.quad("civ_plaster_white" if i != 2 else "civ_graphite", (*a, zd - 1), (*b, zd - 1), (*b, zt), (*a, zt)) or pr.quad("civ_plaster_white", (*b, zd - 1), (*a, zd - 1), (*a, zt), (*b, zt)) for i, (a, b) in enumerate(zip(path, path[1:]))]
    b_ = B["free"][-1]; r = [tuple(v) for v in ccw(b_["poly"])]; zb = max(gm.top_z(*v) for v in r); gb = min(feet(*v) for v in r)
    for i in range(4): f = Face(r[i], r[(i + 1) % 4]); w_ = [(f.L / 2 - .5, f.L / 2 + .5, zb + .02, zb + 2.1)] if i == 1 else []; plain(p, "civ_plaster_white", f, 0, f.L, gb, zb + b_["h"], w_, zg=zb); [door(p, ID, f, *q_, "civ_graphite", wall="civ_plaster_white") for q_ in w_]
    o = offset(r, .12); p.sides("civ_coping", o, zb + b_["h"], zb + b_["h"] + .12); p.flat("civ_coping", o, z=zb + b_["h"] + .12); pbox(ID, r, gb, zb + b_["h"], "civ_plaster_white", "civ_white")


def fit(r, region, m):
    """moves a surveyed roof house inwards until it stands clear of the parapet"""
    from shapely.geometry import Point
    from shapely.ops import nearest_points
    G = region.buffer(-m); r = [np.array(v[:2], float) for v in r]
    for _ in range(4):
        d = [np.array(nearest_points(G, Point(v))[0].coords[0]) - v for v in r]; k = max(d, key=lambda v: np.hypot(*v))
        if np.hypot(*k) < .01: break
        r = [v + k for v in r]
    return [tuple(v) for v in r]


def roofs():
    p = K.part(f"site/{ID}/roof"); R = rng(ID, "roof"); from shapely.geometry import Polygon
    from shapely.ops import unary_union
    U_ = unary_union([Polygon(q).buffer(.02) for q in (Q["main"]["poly"], SE_T, NW_T)]).buffer(-.12); U_ = U_ if U_.geom_type == "Polygon" else max(U_.geoms, key=lambda g: g.area); roof(p, "civ_membrane_light", ccw(list(U_.exterior.coords)[:-1]), ZR, 1.6, "t5roof", ao0=.55, stain=.10, edge=.7)
    for u in np.arange(-8, 76, 1.06):                                         # membrane laps, 1.06 m apart
        l = U_.intersection(__import__("shapely").geometry.LineString([L(u, -7.5), L(u, 16)]))
        for s in getattr(l, "geoms", [l]):
            if s.length < .5: continue
            a, b = s.coords[0], s.coords[-1]; q = np.array(L(.025, 0)) - np.array(L(0, 0)); p.quad("civ_membrane_grey", *(lambda P: P if np.cross(np.subtract(P[1], P[0]), np.subtract(P[2], P[0]))[2] > 0 else P[::-1])([(*(np.array(a) - q), ZR + .004), (*(np.array(a) + q), ZR + .004), (*(np.array(b) + q), ZR + .004), (*(np.array(b) - q), ZR + .004)]), color=(.92, .92, .92, .95))
    # penthouses: white boxes with a low ribbed roof, grey door, vent grilles
    for i, q in enumerate(r for r in B["roof_details"] if r["kind"] == "penthouse"):
        r = fit(ccw(q["poly"]), U_, .45); z0, z1 = ZR, q["z"][1]; k = max(range(4), key=lambda j: Face(r[j], r[(j + 1) % 4]).L)
        for j in range(4): f = Face(r[j], r[(j + 1) % 4]); o = [(f.L / 2 - .45, f.L / 2 + .45, z0 + .12, z0 + 2.05)] if j == (k + 1) % 4 else [(f.L * .3, f.L * .3 + .9, z0 + 1.2, z0 + 1.7)] if j == k else []; plain(p, "civ_plaster_white", f, 0, f.L, z0 - .02, z1, o, zg=z0, k=i + j); [door(p, ID, f, *w, "civ_graphite", wall="civ_plaster_white") if w[3] - w[2] > 1 else louvre(p, f, *w, wall="civ_plaster_white") for w in o]
        X = Loc(r[k], r[(k + 1) % 4]); D = X.inv(r[(k + 2) % 4])[1]; ribbed(p, "civ_white", lambda u, v, z, X=X: X(u, v, z), -.15, X.f.L + .15, -.15, D + .15, lambda u, v: z1 + .1 + .1 * v / D, pitch=1.0, h=.022, key=i, vs=1); ov = [X(-.15, -.15), X(X.f.L + .15, -.15), X(X.f.L + .15, D + .15), X(-.15, D + .15)]; p.sides("civ_white", ccw(ov), z1 - .02, z1 + .11); p.flat("civ_white", ccw(ov), z=z1 - .02, up=False, color=(.6, .6, .6, .5)); pbox(ID, r, z0, z1 + .15, "civ_plaster_white", "civ_white")
    # outdoor units, generator, trays
    RR = L.rot
    for u, v, a in [(10.7 + .98 * i, 3.2, 180) for i in range(4)] + [(52.6 + 1.32 * i, -1.5, 180) for i in range(4)] + [(61.9 + 1.32 * i, -2.1, 180) for i in range(3)] + [(61.7, -4.0, 180)]: inst("civic_vrf" if u > 20 or a else "civic_ac", *L(u, v), ZR, RR + a, .92 if u < 20 else 1.0)
    for i in range(4): inst("civic_ac", *L(58.3 + 1.15 * i, -4.9), ZR, RR + 180, .9)
    g = next(r for r in B["roof_details"] if r["kind"] == "generator"); c = L(58.65, 2.2); container(p, *c, ZR, (4.9, 1.85, 2.15), RR, "civ_white", door=False); [louvre_box(p, Face(L(58.65 + sg * 2.46, 2.2 - .8 * sg), L(58.65 + sg * 2.46, 2.2 + .8 * sg)) if sg < 0 else Face(L(58.65 + 2.46, 2.2 - .8), L(58.65 + 2.46, 2.2 + .8)), ZR + .5, ZR + 1.9) for sg in (1,)]; p.cyl(L(57.0, 2.2), .09, ZR + 2.15, ZR + 2.75, "steel_galv", seg=8); pbox(ID, [L(56.2, 1.27), L(61.1, 1.27), L(61.1, 3.13), L(56.2, 3.13)], ZR, ZR + 2.2, "civ_white", "civ_white")
    c = L(64.35, 3.8); box_on(p, "civ_blue", *c, ZR + .15, (2.3, 1.15, 1.25), RR, .02, "xXyYZ"); box_on(p, "steel_galv", *c, ZR, (2.4, 1.25, .15), RR, 0, "xXyY"); [box_on(p, "metal_black", *L(64.35 + x, 3.8), ZR + 1.4, (.5, .8, .02), RR, 0, "Z") for x in (-.6, .1)]; c = L(66.35, 3.75); box_on(p, "civ_white", *c, ZR, (1.25, 1.1, 1.9), RR, .02, "xXyYZ")
    tray = lambda q, w=.3: (sweep(p, "steel_galv", [L(*v) for v in q], [(w / 2, 0), (w / 2, .12), (-w / 2, .12), (-w / 2, 0)], False, z=ZR + .14), [box_on(p, "concrete_light", *L(*lerp(np.array(a), np.array(b), t)), ZR, (.45, .2, .14), RR, 0, "xXyY") for a, b in zip(q, q[1:]) for t in (.15, .5, .85)])
    tray([(-.5, 11.6), (10.6, 11.6), (10.6, 4.2), (13.5, 4.2)]); tray([(52, -2.6), (55.3, -2.6), (55.4, -5.5), (66, -5.6)])
    for u, v, w, h in ((2.5, 8.2, .8, .7), (2.3, 5.7, .8, .7), (.8, 12.6, .9, .6), (30.5, 2.0, .5, .3), (41, -1.5, .5, .3), (24.5, 8.5, .5, .25), (47, 6, .5, .3), (35, 9.5, .45, .3)): box_on(p, "civ_white", *L(u, v), ZR, (w, w, h), RR, .01, "xXyYZ")
    for u, v, h in ((28.5, 1.4, .9), (44.5, 1.0, .7), (19.5, 6.6, .6), (49.0, -3.0, .8)): x, y = L(u, v); p.cyl((x, y), .06, ZR, ZR + h, "metal_black", seg=8); p.cyl((x, y), .11, ZR + h, ZR + h + .06, "metal_black", seg=8, top="metal_black", bottom="metal_black")
    # white balustrade and small concrete feet along the SW edge
    q = next(r for r in B["roof_details"] if r["kind"] == "guard_rail"); a, b = [np.array(v, float) for v in q["path"]]; f = Face(b, a); f = f if f.n @ L.f.n < 0 else f.rev(); zt = ZC; d = -.35
    for z in (.12, 1.02): p.beam(f.P(0, zt + z, d), f.P(f.L, zt + z, d), .045, .045, "civ_white")
    b_ = Batch(p, "civ_white"); N = round(f.L / .13)
    for i in range(N + 1):
        s = f.L * i / N; w = .022 if i % 19 == 0 else .008; b_.add([f.P(s - w, zt + (0 if i % 19 == 0 else .12), d + .01), f.P(s + w, zt + (0 if i % 19 == 0 else .12), d + .01), f.P(s + w, zt + 1.0, d + .01), f.P(s - w, zt + 1.0, d + .01)], [(0, 0)] * 4, [(1, 1, 1, .95)] * 4); b_.add([f.P(s + w, zt + (0 if i % 19 == 0 else .12), d - .01), f.P(s - w, zt + (0 if i % 19 == 0 else .12), d - .01), f.P(s - w, zt + 1.0, d - .01), f.P(s + w, zt + 1.0, d - .01)], [(0, 0)] * 4, [(.9, .9, .9, .9)] * 4)
    b_.flush()
    for u in np.arange(2.5, 41, 5.06): box_on(p, "civ_coping", *L(u, 11.6 + .0 * u), ZR, (.35, .35, .3), RR, .01, "xXyYZ")
    for u, v in ((-1.5, .4), (3.5, .4), (12.4, .4), (21.0, .4)): x, y, z = L(u, v - .1, ZC); p.beam((x, y, z), L(u, v - .7, z + .35), .04, .04, "steel_galv"); box_on(p, "civ_graphite", *L(u, v - .75), z + .28, (.4, .16, .3), RR + 180, .01)


def louvre_box(p, f, z0, z1): f = f if True else f; louvre(p, f, .1, f.L - .1, z0, z1, mat="civ_graphite", wall="civ_white")


def build(): se_tower(); nw_tower(); fronts(); screens(); rear(); roofs()
