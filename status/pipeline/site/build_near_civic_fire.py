"""Fire and rescue station: low office part round a sunken patio, garage with three red sectional gates, solar roofs of 2025, yard with mast, canopy, trailers.
Plan measures (u, v): u along the NW wall from the N corner, v into the building."""
from build_near_civic_things import *
from build_near_civic_things import _norm

ID = "fire_station"; B = BLD[ID]; Q = parts(ID); O = [tuple(v) for v in Q["office"]["poly"]]; G = [tuple(v) for v in Q["garage"]["poly"]]; L = Loc(O[0], O[1])
OT, OR = Q["office"]["z1"], Q["office"]["roof"]["z"]; GT, GR = Q["garage"]["z1"], Q["garage"]["roof"]["z"]; FRONT = feat_face(feats(ID, "gate")[0])
GU = [L.inv(q) for q in G]; UF, UB = (GU[0][0] + GU[3][0]) / 2, (GU[1][0] + GU[2][0]) / 2                                             # garage: front and back edge in u


def zoff(x, y): u = L.inv((x, y))[0]; return OR + .26 * clamp(1 - u / 15.5)      # office roof falls to the SW
def zgar(x, y): u = L.inv((x, y))[0]; return GR + .34 * clamp((UB - u) / (UB - UF))
def fg(f, n=5): return min(gm.top_z(*f.xy(f.L * (i + .5) / n, .3)) for i in range(n))


def gate(p, f, s0, s1, z0, z1, zt, open_=False):
    """sectional gate: red panels with joints, glazed strip of two rows in white frames"""
    d = -.16; z = z1
    def panel(a, b):
        n = max(1, round((b - a) / .55)); h = (b - a) / n
        for i in range(n): c = .97 - .05 * ((i * 7) % 3); fbox(p, "civ_gate_red", f, s0, s1, a + i * h + .006, a + (i + 1) * h - .006, d - .04, d, "FTB", [(c * .86, c * .86, c * .86, .8), (c * .86, c * .86, c * .86, .8), (c, c, c, .9), (c, c, c, .9)]); fbox(p, "civ_graphite_joint", f, s0, s1, a + i * h - .008, a + i * h + .008, d - .03, d - .02, "F")
    panel(max(zt, Z(6.5)) if not open_ else Z(6.52), z1)
    if open_: fbox(p, "metal_black", f, s0, s1, Z(6.47), Z(6.53), d - .05, d + .01, "FTB"); return
    panel(z0 + .03, Z(4.95)); fbox(p, "metal_black", f, s0, s1, z0, z0 + .035, d - .04, d - .005, "FT"); panel(Z(6.1), Z(6.5)); R = rng(ID, s0); n = 4; h0, h1 = Z(4.95), Z(6.1); w = (s1 - s0) / n
    for i in range(n):
        for a, b in ((h0, (h0 + h1) / 2), ((h0 + h1) / 2, h1)): tilted(p, "civ_lit_dim" if R.random() < .1 else R.choice(("civ_glass_a", "civ_glass_b", "civ_glass_green")), f, s0 + i * w + .04, s0 + (i + 1) * w - .04, a + .035, b - .035, d - .03, R, .01)
    for i in range(n + 1): x = s0 + i * w; fbox(p, "civ_white", f, max(s0, x - .045), min(s1, x + .045), h0, h1, d - .035, d + .005, "FLR", (.93, .93, .93, .9))
    for y in (h0, (h0 + h1) / 2, h1): fbox(p, "civ_white", f, s0, s1, y - .035, y + .035, d - .035, d + .008, "FTB", (.95, .95, .95, .9))
    pquad(ID, f, s0, s1, h0, h1, d=.03); fbox(p, "civ_graphite_joint", f, (s0 + s1) / 2 - .1, (s0 + s1) / 2 + .1, z0 + .55, z0 + .6, d, d + .03, "FTB")


def garage():
    p = K.part(f"site/{ID}/body"); f = FRONT; g = fg(f); gs = sorted(feats(ID, "gate"), key=lambda q: q["s"][0]); ops = [(q["s"][0], q["s"][1], g - .3, q["z"][1]) for q in gs]
    plain(p, "civ_plaster_grey", f, 0, f.L, g - .3, Z(7.72), ops, zg=g, zt=Z(8.9), k=1, base=.72, tint=(.86, .90, .95)); plain(p, "civ_plaster_grey", f, 0, f.L, Z(7.72), GT - .04, d=.03, zg=g - 5, zt=GT, k=2, head=.86, tint=(.9, .94, .99)); fbox(p, "civ_plaster_grey", f, 0, f.L, Z(7.70), Z(7.72), 0, .03, "FB", (.6, .6, .6, .5))
    for q in gs: s0, s1 = q["s"]; reveal(p, "civ_plaster_white", f, s0, s1, g - .02, q["z"][1], 0, -.2, sill=False); gate(p, f, s0, s1, g - .02, q["z"][1], 0, open_=q["s"][0] > 9)
    for s0, s1 in ((0, .65), (4.55, 5.3), (9.1, 9.75), (13.7, f.L)):                                                             # light pier frames
        a, b = s0 + .03, s1 - .03; fbox(p, "civ_white", f, a, a + .05, g, Z(7.62), 0, .035, "FLR", (.86, .88, .9, .9)); fbox(p, "civ_white", f, b - .05, b, g, Z(7.62), 0, .035, "FLR", (.86, .88, .9, .9))
    for q in feats(ID, "alarm_lamp"):
        s = sum(q["s"]) / 2; z = Z(6.6); fbox(p, "taillight", f, s - .09, s + .09, z, z + .2, .05, .2, "FLRTB"); fbox(p, "metal_black", f, s - .1, s + .1, z - .06, z, 0, .2, "FLRTB"); fbox(p, "civ_white", f, s - .16, s + .16, z + .48, z + .66, .12, .34, "FLRTB"); fbox(p, "civ_lit_dim", f, s - .13, s + .13, z + .495, z + .5, .14, .32, "B"); fbox(p, "steel_galv", f, s - .02, s + .02, z + .5, z + .6, 0, .14, "LRTB"); fbox(p, "steel_galv", f, s - .015, s + .015, z - .06 - 2.2, z - .06, 0, .03, "FLR")
    # inside of the open gate: green floor, grey walls, lockers and shelves
    s0, s1 = f.L * .60, f.L - .35; D = 9.0; zf = gm.top_z(*f.xy(11.7, .4)) + .015; dk = lambda q: (q, q, q, .5); P = f.P
    p.quad("civ_floor_green", P(s0, zf, -.02), P(s1, zf, -.02), P(s1, zf, -D), P(s0, zf, -D), color=[(.95, .95, .95, 1), (.95, .95, .95, 1), (.55, .55, .55, .4), (.55, .55, .55, .4)]); p.quad("civ_plaster_grey", P(s0, zf, -D), P(s1, zf, -D), P(s1, Z(8.2), -D), P(s0, Z(8.2), -D), color=(.42, .42, .42, .35)); q = [(.75, .75, .75, .8), (.4, .4, .4, .35), (.35, .35, .35, .3), (.6, .6, .6, .5)]
    p.quad("civ_plaster_grey", P(s1, zf, -D), P(s1, zf, -.2), P(s1, Z(8.2), -.2), P(s1, Z(8.2), -D), color=[q[1], q[0], q[3], q[2]]); p.quad("civ_plaster_grey", P(s0, zf, -.2), P(s0, zf, -D), P(s0, Z(8.2), -D), P(s0, Z(8.2), -.2), color=q); p.quad("civ_plaster_grey", P(s0, g - .3, -.02), P(s1, g - .3, -.02), P(s1, zf, -.02), P(s0, zf, -.02), color=dk(.6)); p.quad("civ_graphite_joint", P(s0, Z(8.2), -D), P(s1, Z(8.2), -D), P(s1, Z(8.2), -.2), P(s0, Z(8.2), -.2), color=dk(.4))
    p.quad("civ_orange", P(11.0, zf + .006, -.3), P(11.12, zf + .006, -.3), P(11.12, zf + .006, -D + .5), P(11.0, zf + .006, -D + .5), color=(1, .9, .4, .8))
    R = rng(ID, "in"); fbox(p, "civ_navy", f, 12.75, s1 - .02, zf, zf + 2.15, -1.7, -.75, "FLT", (.9, .9, .9, .7)); fbox(p, "alu_silver", f, 13.0, 13.04, zf + 1.0, zf + 1.2, -.75, -.72, "FLR")
    for i in range(7): a = s0 + .3 + i * .62; fbox(p, R.choice(("civ_navy", "civ_gate_red", "steel_painted_dark")), f, a, a + .56, zf + .05, zf + 1.95, -D + .1, -D + .65, "FLRT", (.7, .7, .7, .55)); fbox(p, R.choice(("civ_letters_white", "civ_orange", "civ_navy")), f, a + .1, a + .44, zf + 1.0, zf + 1.65, -D + .66, -D + .72, "FLT", (.6, .6, .6, .5))
    for z in (.6, 1.3, 2.0): fbox(p, "steel_galv", f, s1 - .55, s1 - .05, zf + z, zf + z + .04, -6.5, -2.2, "FLTB", (.6, .6, .6, .5)); [fbox(p, R.choice(("civ_orange", "civ_gate_red", "civ_graphite", "civ_letters_white")), f, s1 - .5, s1 - .12, zf + z + .04, zf + z + .04 + R.uniform(.2, .45), -d - .5, -d, "FLT", (.7, .7, .7, .6)) for d in np.arange(2.3, 5.9, .72)]
    # other walls
    se = Face(G[2], G[3]); sw = Face(G[1], G[2]); nw = Face(G[0], G[1])
    for q, k in ((se, 3), (sw, 4)):
        g2 = fg(q); o = [(q.L - 1.6, q.L - .7, g2 - .3, g2 + 2.1), (q.L / 2 - 1.2, q.L / 2 + .2, Z(6.5), Z(7.4))] if k == 3 else [(2.2, 3.4, Z(6.2), Z(7.2)), (6.2, 7.4, Z(6.2), Z(7.2)), (10.4, 11.6, Z(6.2), Z(7.2))]; plain(p, "civ_plaster_white", q, 0, q.L, g2 - .3, GT - .05, o, zg=g2, k=k, base=.7)
        for w in o:
            if w[2] < g2: door(p, ID, q, w[0], w[1], g2, w[3], "civ_white", wall="civ_plaster_white")
            else: window(p, ID, q, *w, rng(ID, k, w[0]), wall="civ_plaster_white", sill="civ_coping", frame="alu_silver", grille="v")
    fbox(p, "civ_coping", se, 0, .28, fg(se) - .3, GT - .05, -.02, .035, "FLR", (.9, .92, .95, .9))
    zq = lambda s: zoff(*nw.xy(s)); plain(p, "civ_plaster_white", nw, 0, nw.L, OR - .1, GT - .05, zg=OR + .1, k=5, base=.78)
    pbox(ID, G, Q["garage"]["z0"] - .5, GT, "civ_plaster_grey", "civ_membrane_white"); [pquad(ID, f, w["s"][0], w["s"][1], a, b, mat=m) for w in gs for a, b, m in (((g, Z(4.95), "civ_gate_red"), (Z(6.1), w["z"][1], "civ_gate_red")) if w["s"][0] < 9 else ((g, Z(6.5), "civ_graphite_joint"), (Z(6.5), w["z"][1], "civ_gate_red")))]


def office():
    p = K.part(f"site/{ID}/body"); n = len(O); ws = {}
    for q in feats(ID, "window") + feats(ID, "window_strip") + feats(ID, "door"): i = min(range(n), key=lambda i: math.hypot(O[i][0] - q["a"][0], O[i][1] - q["a"][1])); ws.setdefault(i, []).append(q)
    for i in range(n):
        if i == 6: continue                                                   # the garage stands there
        f = Face(O[i], O[(i + 1) % n]); g = fg(f); W = ws.get(i, []); ops = [(max(.02, q["s"][0]), min(f.L - .02, q["s"][1]), g if q["kind"] == "door" else q["z"][0], q["z"][1]) for q in W]; stone = i in (7, 8, 9); wm = "civ_stone" if stone else "civ_plaster_white"
        if stone: stones(p, f, 0, f.L, g - .3, OT - .05, ops, zg=g, key=f"fo{i}", ch=.25, ln=.5, var=.045)
        else: plain(p, wm, f, 0, f.L, g - .3, OT - .05, ops, zg=g, k=i, base=.72)
        for q, o in zip(W, ops):
            R = rng(ID, i, o[0])
            if q["kind"] == "window_strip": window(p, ID, f, *o, R, cols=round((o[1] - o[0]) / 1.1), rows=3, frame="steel_painted_dark", wall=wm, sill="civ_coping", depth=.1, lit=.35, blind=.6); fbox(p, "civ_plaster_white", f, o[0], o[1], o[2] - .35, o[2] - .03, 0, .06, "FLRT", (.95, .95, .95, .9)); [fbox(p, "civ_letters_red", f, o[0], o[1], z - .03, z + .03, -.09, -.03, "FTB", (.45, .42, .42, 1)) for z in np.linspace(o[2] + .03, o[3] - .03, 4)]
            elif q["kind"] == "door": door(p, ID, f, *o[:2], g + .02, o[3], "civ_blue_door", wall=wm, frame="civ_white"); fbox(p, "concrete_light", f, o[0] - .15, o[1] + .15, g - .25, g + .02, 0, .5, "FLRT")
            else: window(p, ID, f, *o, R, wall=wm, sill="civ_coping", frame="alu_silver", cols=2 if o[1] - o[0] > .8 else 1, depth=.1, lit=.3)
    # cat ladder on the yard side, lettering and badge towards the junction
    q = feats(ID, "cat_ladder")[0]; f = feat_face(q); a, b = q["s"]; z0, z1 = q["z"]
    for s in (a, b): tube(p, [f.P(s, z0 - .1, .16), f.P(s, z1 + .3, .16), f.P(s, z1 + .42, -.1)], .02, "civ_white", 5); [fbox(p, "civ_white", f, s - .015, s + .015, z, z + .04, 0, .16, "LRTB") for z in np.arange(z0 + .5, OT - .1, 1.4)]
    for z in np.arange(z0 + .15, z1 + .2, .28): tube(p, [f.P(a, z, .16), f.P(b, z, .16)], .012, "civ_white", 4)
    q = feats(ID, "sign")[0]; f = feat_face(q); s0, s1 = q["s"]; m = (s0 + s1) / 2; letters(p, "civ_letters_red", f, s0, m - .45, q["z"][0] + .06, .42, "תחנת נשר", align="r"); letters(p, "civ_letters_red", f, m + .45, s1, q["z"][0] + .06, .42, "כבאות והצלה", align="l"); disc(p, "civ_letters_red", f, m, (q["z"][0] + q["z"][1]) / 2, .3, .06, 20)
    # downpipes
    for i, s in ((8, .25), (8, 8.6), (0, 14.2), (3, 3.2)): f = Face(O[i], O[i + 1]); g = fg(f); tube(p, [f.P(s, OT - .3, -.03), f.P(s, OT - .3, .09), f.P(s, g + .25, .09), f.P(s, g + .12, .24)], .045, "civ_white", 6); [fbox(p, "steel_galv", f, s - .06, s + .06, z, z + .03, 0, .1, "FLRTB") for z in (g + .8, (g + OT) / 2, OT - .8)]
    ring = [O[i] for i in range(n)]; pbox(ID, ring, Q["office"]["z0"] - .8, OT, "civ_plaster_white", "civ_membrane_white")


def roofs():
    p = K.part(f"site/{ID}/roof"); PA = (5.05, 13.6, 4.5, None); vg = [L.inv(q)[1] for q in (G[0], G[1])]; t = .2
    # office roof with the patio left out
    f = Face(G[1], G[0]); gl = lambda u: lerp(L.inv(G[0])[1], L.inv(G[1])[1], (u - L.inv(G[0])[0]) / (L.inv(G[1])[0] - L.inv(G[0])[0])); u0, u1, v0 = PA[:3]; wall = [(u0, gl(u0)), (u0, v0), (u1, v0), (u1, gl(u1))]
    W = [L(*q) for q in wall]; from_shp = [L(u0, gl(u0) + .01), L(u0, v0), L(u1, v0), L(u1, gl(u1) + .01)]
    from shapely.geometry import Polygon
    R0 = Polygon(O).buffer(-.02).difference(Polygon(from_shp)); R0 = R0 if R0.geom_type == "Polygon" else max(R0.geoms, key=lambda g: g.area); roof(p, "civ_membrane_white", ccw(list(R0.exterior.coords)[:-1]), 0, 1.0, "fireoff", ao0=.6, stain=.6, edge=.5, slope=zoff)
    n = len(O); path = [O[(7 + i) % n] for i in range(n)]                      # from the garage corner round to the garage corner
    sweep(p, "civ_coping", path, [(.02, OT - .06), (.03, OT - .05), (.03, OT), (-t - .02, OT), (-t - .02, OT - .05)], False); inn = offset(path, -t, False)
    for a, b in zip(inn[1:], inn): f2 = Face(a, b); plain(p, "civ_plaster_white", f2, 0, f2.L, OR - .02, OT - .05, zg=OR, base=.7, k=f2.L)
    # patio: walls, dark gap, ribbed sheets, split units
    zt = OR + .65; wp = [L(u0, gl(u0)), L(u0, v0), L(u1, v0), L(u1, gl(u1))]; ip = [L(u0 + .25, gl(u0) - .02), L(u0 + .25, v0 + .25), L(u1 - .25, v0 + .25), L(u1 - .25, gl(u1) - .02)]
    for a, b in zip(wp, wp[1:]): f2 = Face(a, b); plain(p, "civ_plaster_white", f2, 0, f2.L, OR - .02, zt - .04, zg=OR + .1, base=.72, k=f2.L + 2)
    for a, b in zip(ip[1:], ip): f2 = Face(a, b); plain(p, "civ_plaster_white", f2, 0, f2.L, Z(5), zt - .04, zg=Z(6.5), base=.5, k=f2.L + 5, tint=(.93, .92, .88))
    sweep(p, "civ_coping", wp, [(.03, zt - .05), (.03, zt), (-.28, zt), (-.28, zt - .05)], False); q0 = [ip[0], ip[1], ip[2], ip[3]]; p.flat("civ_plaster_grey", ccw(q0), z=Z(5), color=(.45, .43, .4, .3)); f2 = Face(G[1], G[0]); nwf = Face(G[0], G[1]); plain(p, "civ_plaster_white", nwf, 0, nwf.L, Z(5), OR - .08, zg=Z(6.5), base=.5)
    S = [(6.4, 5.9), (11.9, 5.9), (11.9, 11.1), (6.4, 11.1)]; za, zb = Z(7.18), Z(6.92); h = lambda v: lerp(za, zb, (v - 5.9) / 5.2); r = [L(u, v, h(v)) for u, v in S]; r = r if signed_area([q[:2] for q in r]) > 0 else r[::-1]
    n2 = 22; us = [6.4 + 5.5 * i / n2 for i in range(n2 + 1)]                 # sheets as real ribs, seen from the upper floors across the road
    for i in range(n2):
        a, b = us[i], us[i + 1]; m0, m1 = lerp(a, b, .74), lerp(a, b, .82); prof = [(a, 0), (m0, 0), (m1, .045), (lerp(a, b, .92), .045), (b, 0)]
        for (x0, h0), (x1, h1) in zip(prof, prof[1:]): c = .93 if h0 == h1 == 0 else 1.0; qd = [L(x0, 11.1, zb + h0), L(x1, 11.1, zb + h1), L(x1, 5.9, za + h1), L(x0, 5.9, za + h0)]; nn = np.cross(np.subtract(qd[1], qd[0]), np.subtract(qd[2], qd[0])); p.quad("civ_white", *(qd if nn[2] > 0 else qd[::-1]), color=(c, c, c * .98, 1 if h0 or h1 else .85))
    for a, b in zip(r, r[1:] + r[:1]): p.quad("civ_white", (*a[:2], a[2] - .5), (*b[:2], b[2] - .5), b, a, color=[(.4, .4, .4, .4), (.4, .4, .4, .4), (.8, .8, .8, .8), (.8, .8, .8, .8)])
    pbox(ID, [q[:2] for q in r], Z(5), Z(7.05), "civ_plaster_white", "civ_white")
    for u, v, rr in ((6.0, 10.2, 90), (6.1, 8.3, 90), (5.9, 7.1, 90), (12.5, 8.2, -90), (12.6, 6.6, -90), (6.9, 5.4, 0), (11.7, 5.3, 0), (9.0, 11.6, 180)): inst("civic_ac", *L(u, v), Z(6.35), L.rot + rr, .92)
    box_on(p, "civ_white", *L(9.4, 12.5), Z(6.7), (2.9, .5, .55), L.rot, .01)
    # garage roof, coping, hood
    from build_near_civic_assets import MW, ML
    GI = [tuple(q) for q in offset(ccw(G), -.22)]; roof(p, "civ_membrane_white", GI, 0, 1.15, "firegar", ao0=.6, stain=.62, edge=.5, slope=zgar); sweep(p, "civ_coping", ccw(G), [(.02, GT - .06), (.03, GT - .05), (.03, GT), (-.25, GT), (-.25, GT - .05)], True)
    for a, b in zip(GI[1:] + GI[:1], GI): f2 = Face(a, b); plain(p, "civ_plaster_white", f2, 0, f2.L, GR - .02, GT - .05, zg=GR + .1, base=.7, k=f2.L)
    hx = next(q for q in B["roof_details"] if q["kind"] == "roof_hood"); c = L(9.4, 20.0); zh = zgar(*c); box_on(p, "civ_plaster_white", *c, zh - .05, (1.5, 1.5, .5), L.rot, .01, "xXyYZ", (.95, .95, .95, .9)); LU = lambda u, v, z: L(9.4 + u, 20.0 + v, z)
    for sg in (-1, 1):                                                        # two leaning sheet flaps with cheeks
        a = [LU(-.8, sg * .02, zh + 1.12), LU(.8, sg * .02, zh + 1.12), LU(.8, sg * .95, zh + .72), LU(-.8, sg * .95, zh + .72)]; nn = np.cross(np.subtract(a[1], a[0]), np.subtract(a[2], a[0])); a = a if nn[2] > 0 else a[::-1]; p.quad("civ_white", *a); p.quad("civ_white", *[(x, y, z - .03) for x, y, z in a[::-1]], color=(.6, .6, .6, .5))
    for u in (-.72, .72): p.beam(LU(u, -.7, zh + .4), LU(u, 0, zh + 1.08), .04, .04, "civ_white"); p.beam(LU(u, .7, zh + .4), LU(u, 0, zh + 1.08), .04, .04, "civ_white")
    box_on(p, "metal_black", *c, zh + .45, (1.2, 1.2, .3), L.rot, 0, "xXyY", (.6, .6, .6, .5))
    # solar modules: portrait 10 degrees in rows that lean to and fro, flat ones along the edges
    rot = lambda up: L.rot + (0 if up else 180)
    for r_, (va, up) in enumerate(((13.95, 1), (16.42, 0), (18.95, 1), (21.42, 0), (23.72, 1))):
        for k in range(8):
            u = 4.8 + 1.155 * (k + .5); v = va + 1.14
            if r_ == 2 and 8.2 < u < 10.5: continue
            q = L(u, v); inst("civic_pv_t10", *q, zgar(*q), rot(up))
    def off_(us_, v, up, a="civic_pv_t10", dz=0.0): [inst(a, *L(u, v), zoff(*L(u, v)) + dz, rot(up)) for u in us_]
    off_([.75 + 1.155 * k for k in range(13)], 1.72, 1); [inst("civic_pv", *L(2.55 + 2.3 * k, 3.55), zoff(*L(2.55 + 2.3 * k, 3.55)) + .22, rot(1)) for k in range(5)]; off_([.1 + 1.155 * k for k in range(4)], 11.5, 1); off_([-.02, 1.15], 9.15, 0); off_([1.25 + 1.155 * k for k in range(3)], 5.95, 0); [inst("civic_pv", *L(15.05, 4.2 + 1.16 * k), zoff(*L(15, 5)) + .2, rot(1)) for k in range(6)]
    # solar water heater, wires, antenna
    d = next(q for q in B["roof_details"] if q["kind"] == "solar_boiler"); x, y = L(3.0, 8.45); z = zoff(x, y); a = math.radians(L.rot); U, V = np.array([math.cos(a), math.sin(a)]), np.array([-math.sin(a), math.cos(a)]); W_ = lambda q, r, h: (x + U[0] * q + V[0] * r, y + U[1] * q + V[1] * r, z + h)
    p.cyl((x, y), .27, z + .75, z + 1.75, "civ_white", seg=16, top="civ_white", bottom="civ_white", r1=.27); p.cyl((x, y), .28, z + 1.75, z + 1.82, "alu_silver", seg=16, top="alu_silver", r1=.1); [tube(p, [W_(.22 * math.cos(t), .22 * math.sin(t), -.02), W_(.2 * math.cos(t), .2 * math.sin(t), .8)], .018, "steel_galv", 5) for t in (.8, 2.4, 3.9, 5.5)]
    c4 = [W_(-1.75, -.5, .22), W_(-1.75, .5, .22), W_(-.35, .5, .95), W_(-.35, -.5, .95)]; nn = np.cross(np.subtract(c4[1], c4[0]), np.subtract(c4[2], c4[0])); c4 = c4 if nn[2] > 0 else c4[::-1]; p.quad("civ_glass_navy", *c4); nn = _norm(np.cross(np.subtract(c4[1], c4[0]), np.subtract(c4[2], c4[0]))); lo = [tuple(np.array(q) - nn * .07) for q in c4]
    for i in range(4): j = (i + 1) % 4; p.quad("alu_silver", lo[i], lo[j], c4[j], c4[i]); p.beam(tuple(np.array(c4[i]) + nn * .005), tuple(np.array(c4[j]) + nn * .005), .05, .02, "alu_silver")
    p.quad("alu_silver", *lo[::-1], color=(.5, .5, .5, .5)); [p.beam(W_(-1.6, r, 0), W_(-1.6, r, .22), .035, .035, "steel_galv") for r in (-.4, .4)]; [p.beam(W_(-.45, r, 0), W_(-.45, r, .85), .035, .035, "steel_galv") for r in (-.4, .4)]; tube(p, [W_(-.35, 0, .95), W_(-.1, .05, 1.2), W_(-.05, 0, 1.5)], .02, "metal_black", 5)
    q = next(q for q in B["roof_details"] if q["kind"] == "antenna"); mast(p, *q["p"], q["z"] - .1, q["h"], arms=2); [tube(p, [L(*w, zoff(*L(*w)) + .03) for w in ws], .02, "plastic_white", 5) for ws in ([(3.3, 8.6), (4.2, 8.1), (5.0, 7.7)], [(14, 5), (13.9, 8), (14.2, 11)], [(8, 3.9), (10.2, 4.3), (12, 4.1), (13.3, 3.2)])]


def yard():
    p = K.part(f"site/{ID}/yard"); R = rng(ID, "yard")
    for q in B["free"]:
        k = q["kind"]
        if k == "shade_canopy": net(p, q["poly"], q["h"], R)
        elif k == "shed":
            P = q["poly"]; flat_canopy(p, P, max(gm.top_z(*v) for v in P), q["h"] - .1, "corrugated_white", post="steel_galv"); r = ccw(P); cz = min(gm.top_z(*v) for v in r)
            for (x, y, w, d, h, m) in ((.3, .35, 1.2, .8, 1.1, "civ_graphite"), (.65, .3, .9, .7, .8, "civ_gate_red"), (.6, .72, 1.4, .6, 1.5, "steel_painted_dark")): a, b = lerp(np.array(r[0]), np.array(r[1]), x), lerp(np.array(r[3]), np.array(r[2]), x); c = lerp(a, b, y); box_on(p, m, *c, feet(*c, .3), (w, d, h + .3), Face(r[0], r[1]).rot, .01, "xXyYZ", (.85, .85, .85, .6))
        elif k == "ladder_mast": hose_mast(p, *q["p"], q["h"], q["rot"] if "rot" in q else L.rot)
        elif k == "lamp_post_red":
            x, y = q["p"]; z = gm.top_z(x, y); p.cyl((x, y), .07, feet(x, y), z + q["h"], "civ_red", seg=10, top="civ_red"); p.cyl((x, y), .13, z - .3, z + .35, "civ_red", seg=10, top="civ_red", r1=.1); c = np.mean([v["p"] for v in B["free"] if v["kind"] == "lamp_post_red"], 0); d = _norm(c - np.array([x, y])); r = facing(d); p.beam((x, y, z + q["h"] - .05), (x + d[0] * .35, y + d[1] * .35, z + q["h"] + .02), .05, .05, "civ_white"); box_on(p, "civ_white", x + d[0] * .55, y + d[1] * .55, z + q["h"] + .0, (.3, .62, .08), r, .015, "xXyYZz"); box_on(p, "civ_lit_white", x + d[0] * .58, y + d[1] * .58, z + q["h"] - .004, (.2, .4, .005), r, 0, "z")
        elif k == "ibc_tanks":
            x, y = q["p"]; a = math.radians(q["rot"]); u = np.array([math.cos(a), math.sin(a)])
            for i in (-1, 0, 1): c = np.array([x, y]) + u * i * 1.22; z = gm.top_z(*c); ibc(p, *c, z, q["rot"] + R.uniform(-3, 3), R)
            c = np.array([x, y]) - u * .61; z = gm.top_z(*c); box_on(p, "civ_letters_white", *c, z + 1.06, (2.35, 1.1, .03), q["rot"], .01, "xXyYZ")
            v = np.array([-u[1], u[0]]); s = 1 if (np.array([35.0, -66.0]) - c) @ u > 0 else -1; t = np.array([x, y]) + u * s * 3.4; z = gm.top_z(*t); box_on(p, "wood_fence", *t, z + .68, (.9, .7, .05), q["rot"] + 12); [box_on(p, "wood_fence", *(t + u * a_ + v * b_), z - .2, (.07, .07, .89), q["rot"] + 12, 0, "xXyY") for a_ in (-.35, .35) for b_ in (-.25, .25)]
            for d_, rr in ((u * 1.0 + v * .1, 95), (-u * .95 - v * .15, -80)): c = t + d_; box_on(p, "wood_fence", *c, z + .4, (.5, .5, .05), q["rot"] + rr); [box_on(p, "wood_fence", *(c + u * a_ + v * b_), z - .2, (.05, .05, .61), q["rot"], 0, "xXyY") for a_ in (-.2, .2) for b_ in (-.2, .2)]; e = _norm(d_); box_on(p, "wood_fence", *(c + e * .25), z + .42, (.5, .05, .5), facing(e))
        elif k == "bin": x, y = q["p"]; z = gm.top_z(x, y); w, d, h = q["size"]; box_on(p, "civ_white", x, y, z + .08, (w, d, h - .08), q["rot"], .02, "xXyYz"); box_on(p, "metal_black", x, y, z + h - .02, (w - .1, d - .1, .015), q["rot"], 0, "Z", (.6, .6, .6, .5)); box_on(p, "metal_black", x, y, z - .02, (w - .2, d - .2, .1), q["rot"], 0, "xXyY")
        elif k == "big_bag": x, y = q["p"]; [big_bag(p, x + a_, y + b_, gm.top_z(x + a_, y + b_), 20 * a_, R, s_) for a_, b_, s_ in ((-.45, .15, 1.0), (.5, -.12, 1.08))]
        elif k == "trailer": x, y = q["p"]; z = gm.top_z(x, y); trailer(p, x, y, z, q["rot"]); pbox(ID, box_ring(x, y, 1.4, 2.4, q["rot"]), z + .3, z + 1.6, "civ_red_tarp", "civ_red_tarp")
        elif k == "booth":
            r = [tuple(v) for v in ccw(q["poly"])]; z = max(gm.top_z(*v) for v in r); g = min(feet(*v) for v in r)
            for i in range(4):
                f = Face(r[i], r[(i + 1) % 4]); big = f.L > 2.4; w = (f.L * .15, f.L * .85, z + 1.0, z + 2.0) if big else (f.L * .3, f.L * .3 + .8, z + .05, z + 2.0) if i in (1, 0) else (f.L * .25, f.L * .75, z + 1.0, z + 2.0); plain(p, "civ_plaster_white", f, 0, f.L, g, z + q["h"], [w], zg=z)
                if w[2] < z + .5: door(p, ID, f, *w, "civ_white", wall="civ_plaster_white", depth=.06)
                else: window(p, ID, f, *w, R, wall="civ_plaster_white", sill="civ_coping", depth=.08, lit=1, blind=0)
            o = offset(r, .22); p.sides("civ_white", o, z + q["h"], z + q["h"] + .1); p.flat("civ_white", o, z=z + q["h"] + .1); p.flat("civ_white", o, z=z + q["h"], up=False, color=(.6, .6, .6, .5)); pbox(ID, r, g, z + q["h"] + .1, "civ_plaster_white", "civ_white")
        elif k == "flag_pole": x, y = q["p"]; z = gm.top_z(x, y); nat = "national" in q["note"]; flag_pole(p, x, y, z, q["h"], "civ_flag_white" if nat or "white" in q["note"] else "civ_flag_red" if "civ_flag_red" in MATS else "civ_red_tarp", national=nat, key="f", wind=-150)
    # green tarpaulin roll beside the kerb at the office corner
    f = Face(O[7], O[8]); a = np.array(f.xy(f.L + .5, 0)); b = np.array(f.xy(f.L + 4.6, -.7)); z0, z1 = gm.top_z(*a), gm.top_z(*b)
    for i, (o, r) in enumerate(((0, .2), (.34, .16), (-.3, .13))): e = _norm(b - a); m = np.array([e[1], -e[0]]) * o; pts = [(*(lerp(a, b, t) + m + np.array([math.sin(t * 9 + i) * .05] * 2)), lerp(z0, z1, t) + r * .8) for t in np.linspace(.04 * i, 1 - .05 * i, 6)]; tube(p, pts, r, "civ_tarp_green", 8)


MATS = json.loads((ROOT / "data/materials.d/site_near_civic.json").read_text()) if (ROOT / "data/materials.d/site_near_civic.json").exists() else {}
MATS = MATS.get("materials", MATS)
def box_ring(x, y, w, d, rot): c, s = math.cos(math.radians(rot)), math.sin(math.radians(rot)); return [(x + u * c - v * s, y + u * s + v * c) for u, v in ((-w / 2, -d / 2), (w / 2, -d / 2), (w / 2, d / 2), (-w / 2, d / 2))]


def net(p, poly, h, R):
    """sagging shade net on four posts, scalloped edges"""
    r = [np.array(v[:2], float) for v in ccw(poly)]; zs = [gm.top_z(*v) + h * k for v, k in zip(r, (1.0, .9, .82, .94))]; n = 9; V = []; UV = []
    for i in range(n + 1):
        for j in range(n + 1): a, b = i / n, j / n; w = [(1 - a) * (1 - b), a * (1 - b), a * b, (1 - a) * b]; c = sum(q * k for q, k in zip(r, w)); e = 4 * a * (1 - a), 4 * b * (1 - b); pull = .16 * (e[0] * (1 - e[1]) + e[1] * (1 - e[0])); m = sum(r) / 4; c = c + (m - c) * pull * .5; V.append((*c, sum(q * k for q, k in zip(zs, w)) - .34 * e[0] * e[1] - .10 * (e[0] + e[1]) + .03 * math.sin(a * 21) * e[1])); UV.append((a * 5, b * 5))
    I = []
    for i in range(n):
        for j in range(n): a, b, c, d = i * (n + 1) + j, (i + 1) * (n + 1) + j, (i + 1) * (n + 1) + j + 1, i * (n + 1) + j + 1; I += [[a, b, c], [a, c, d]]
    cl = lambda k: (lambda q: (lambda t: (t, t, t, .9))(k * (.86 + .14 * math.sin(q[0] * 2.3 + q[1]))) ); smooth(p, "civ_net", V, I, UV, cl(1)); smooth(p, "civ_net", [(x, y, z - .012) for x, y, z in V], np.array(I)[:, ::-1], UV, cl(.7))
    for i, (q, z) in enumerate(zip(r, zs)): p.cyl(tuple(q), .045, feet(*q), z + .05, "civ_red" if i % 2 else "steel_galv", seg=8, top="metal_black"); j = (i + 1) % 4; tube(p, [(*q, z), (*(q + (r[j] - q) * .5), (z + zs[j]) / 2 - .1), (*r[j], zs[j])], .008, "metal_black", 3, caps=False)


def hose_mast(p, x, y, h, rot):
    """red steel mast for drying hoses, lattice ladder beside it, cross arm with pulleys and ropes"""
    a = math.radians(rot); u = np.array([math.cos(a), math.sin(a)]); v = np.array([-u[1], u[0]]); z = gm.top_z(x, y); q = np.array([x, y]); box_on(p, "civ_red", x, y, feet(x, y), (.25, .25, h + z - feet(x, y)), rot, .01, "xXyYZ"); box_on(p, "concrete_light", x, y, feet(x, y), (.7, .7, z + .12 - feet(x, y)), rot, .02, "xXyYZ"); zt = z + h
    c = q; p.beam((*(c - u * .75), zt - .12), (*(c + u * .75), zt - .12), .12, .16, "civ_red"); p.beam((*(c - u * .5), zt - .2), (*c, zt - .75), .06, .06, "civ_red"); p.beam((*(c + u * .5), zt - .2), (*c, zt - .75), .06, .06, "civ_red")
    for s in (-.65, -.3, .3, .65): e = c + u * s; box_on(p, "metal_black", *e, zt - .34, (.05, .12, .14), rot); tube(p, [(*e, zt - .3), (*(e + v * .06), z + 1.3), (*(q + u * s * .25 + v * .14), z + 1.0)], .007, "steel_galv", 3, caps=False)
    l = q + u * .42 + v * .05                                                  # white ladder
    for s in (-.18, .18): tube(p, [(*(l + v * s), z - .02), (*(l + v * s), z + 6.4)], .02, "civ_white", 5)
    for i in range(22): zz = z + .25 + i * .28; tube(p, [(*(l - v * .18), zz), (*(l + v * .18), zz)], .012, "civ_white", 4)
    for zz in (1.2, 3.4, 5.6): p.beam((*(q + u * .1), z + zz), (*(l + v * .0), z + zz), .03, .03, "civ_white")


def build(): garage(); office(); roofs(); yard()
