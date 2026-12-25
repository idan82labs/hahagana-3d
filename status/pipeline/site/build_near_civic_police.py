"""Municipal control centre and police: cream ashlar block, free-standing slab with lettering and pierced screen, roof plant, yard.
Plan measures (u, v): u along the NW wall from the N corner, v into the building; read from the 2026 ortho photo and the panoramas."""
from build_near_civic_things import *
from build_near_civic_things import _norm

ID = "police"; B = BLD[ID]; Q = parts(ID); M = [tuple(v) for v in Q["main"]["poly"]]; L = Loc(M[0], M[1]); U = L.f.L                 # U = 23.29
Z0, ZT, ZR = Q["main"]["z0"], Q["main"]["z1"], Q["main"]["roof"]["z"]; OV = 2.2; ZB = ZT - 2.05                                    # storeys end 2.2 m before the SW end, band above cantilevers
SLAB = [tuple(v) for v in Q["ne_panel"]["poly"]]; ZS = Q["ne_panel"]["z1"]
HOLES = """0.06,0.39,0.12 0.06,0.83,0.13 0.06,1.62,0.11 0.06,1.82,0.12 0.12,2.17,0.22 0.16,0.6,0.12 0.16,1.2,0.11 0.16,3.35,0.32 0.17,2.85,0.31 0.26,0.19,0.11 0.26,1.4,0.11 0.27,1.92,0.11 0.31,2.51,0.21 0.36,0.39,0.12
0.36,0.99,0.12 0.46,0.83,0.12 0.51,2.17,0.22 0.52,1.88,0.22 0.56,0.5,0.12 0.56,1.41,0.11 0.56,1.62,0.1 0.62,3.31,0.44 0.65,0.99,0.12 0.66,0.2,0.13 0.68,2.66,0.31 0.75,1.51,0.11 0.76,0.4,0.13 0.76,1.21,0.11
0.76,1.83,0.11 1.02,2.23,0.12 1.03,1.79,0.11 1.05,1.33,0.22 1.11,0.38,0.14 1.11,0.8,0.13 1.11,1.08,0.11 1.21,0.59,0.14 1.26,1.89,0.22 1.27,2.9,0.43 1.31,0.29,0.1 1.31,0.89,0.13 1.32,2.43,0.32 1.41,1.18,0.12
1.41,1.53,0.18 1.45,0.7,0.08 1.52,0.98,0.11 1.52,1.53,0.14 1.53,0.69,0.14 1.6,0.19,0.1 1.65,1.24,0.22 1.65,2.36,0.22 1.67,3.31,0.22 1.7,1.49,0.11 1.7,1.93,0.31 1.71,0.39,0.11 1.71,0.79,0.15 1.71,0.99,0.12
2.02,0.19,0.16 2.02,1.16,0.08 2.03,0.59,0.13 2.06,2.31,0.21 2.07,1.58,0.21 2.12,0.39,0.13 2.12,0.79,0.12 2.16,2.7,0.41 2.23,1.94,0.31 2.27,1.21,0.18 2.33,0.19,0.14 2.42,0.7,0.11 2.42,3.25,0.46 2.52,1.02,0.09
2.53,0.29,0.14 2.56,1.49,0.2 2.56,2.71,0.2 2.57,1.84,0.19 2.61,1.23,0.1 2.62,0.12,0.08 2.63,2.26,0.31 2.67,0.75,0.22 2.72,0.13,0.08 2.72,0.39,0.14 2.93,0.61,0.13 2.93,0.91,0.11 2.98,0.17,0.22 2.98,1.89,0.19
3.02,2.39,0.3 3.07,1.16,0.21 3.12,0.41,0.13 3.12,1.51,0.31 3.17,0.75,0.22 3.22,3.18,0.46 3.27,0.13,0.08 3.32,1.01,0.1 3.32,1.93,0.29 3.33,0.31,0.13 3.39,0.12,0.08 3.43,0.61,0.1 3.49,2.53,0.41 3.52,0.41,0.12
3.53,0.2,0.17 3.55,1.4,0.15 3.57,0.86,0.2 3.62,1.1,0.1 3.63,0.61,0.1 3.66,1.85,0.18 3.72,0.15,0.1 3.9,0.22,0.19 3.96,0.84,0.11 3.97,0.59,0.19 4.02,1.22,0.15 4.08,2.43,0.4 4.12,0.33,0.13 4.15,0.15,0.14
4.15,1.54,0.28 4.24,0.77,0.17 4.24,2,0.26 4.37,0.4,0.17 4.4,2.83,0.18 4.45,3.29,0.46 4.49,1.29,0.14 4.54,2.4,0.23 4.6,1.62,0.15 4.67,0.44,0.11 4.7,0.61,0.11 4.81,0.33,0.11 4.84,1.17,0.12 4.87,1.54,0.14
4.92,0.8,0.12 4.94,1.94,0.3 4.99,0.29,0.12 4.99,0.5,0.1 4.99,2.42,0.36 5.03,1.17,0.17 5.08,0.4,0.18 5.14,1.54,0.26 5.17,0.21,0.1 5.2,0.83,0.13 5.3,3,0.4 5.31,0.5,0.1 5.34,2,0.24 5.37,1.22,0.15
5.37,2.52,0.2 5.48,0.28,0.09 5.48,0.89,0.11 5.5,1.67,0.2 5.54,2.78,0.24 5.57,2.22,0.16 5.59,0.61,0.09 5.59,1.28,0.1"""


def fg(f, n=5): return min(gm.top_z(*f.xy(f.L * (i + .5) / n, .3)) for i in range(n))


def body():
    p = K.part(f"site/{ID}/body"); R = rng(ID); nw, sw, se, ne2, ne1 = Face(M[0], M[1]), None, None, Face(M[3], M[4]), Face(M[4], M[5]); a = L(U - OV, 0); V = L.inv(M[2])[1]; b = L(U - OV, V); se = Face(b, M[3]); sw = Face(a, b)
    # ---- NW wall
    ops = [(f["s"][0], f["s"][1], *f["z"]) for f in feats(ID, "window") if np.allclose(f["a"], M[0], atol=.02)]; lv = [(f["s"][0], f["s"][1], *f["z"]) for f in feats(ID, "louvre")]; g = fg(nw)
    stones(p, nw, 0, U - OV, g - .3, ZB, ops + lv, zg=g, zt=ZB + .2, key="pnw")
    for o in ops:
        tall = o[3] - o[2] > 3; window(p, ID, nw, *o, R, depth=.16, cols=1 if tall else 2, rows=4 if tall else 1, split=None if tall else (.3,), grille="v", lit=.35 if tall else .2)
    for o in lv: louvre(p, nw, *o)
    # ---- NE wall left of the slab, two by two windows
    g = fg(ne2); ops = [(f["s"][0], f["s"][1], *f["z"]) for f in feats(ID, "window") if np.allclose(f["a"], M[3], atol=.02)]; stones(p, ne2, 0, ne2.L, g - .3, ZT - .05, ops, zg=g, key="pne")
    for o in ops: window(p, ID, ne2, *o, R, depth=.14, cols=2, grille="h", lit=.3)
    for z in (4.95, 5.6, 8.35, 9.0): fbox(p, "metal_black", ne2, .32, .42, Z(z), Z(z + .16), 0, .03, "FLRTB")                        # small wall lights
    fbox(p, "civ_white", ne2, .5, .62, Z(10.25), Z(10.34), 0, .22, "FLRTB"); p.box((*ne2.xy(.56, .3), Z(10.14)), (.1, .24, .12), "civ_white", ne2.rot, .01)       # camera
    # ---- NE wall right of the slab as far as the N corner: plain stone, its courses go on round the corner into the NW wall; it begins behind the slab, at the back of the niche .9 m wide
    fs = Face(SLAB[2], SLAB[3]); nr = Face(M[5], M[0]); nb = Face(fs.xy(fs.L - .9, -1.64), M[5])
    for z0, z1 in ((fg(nw) - .3, ZB), (ZB, ZB + .45), (ZB + .45, ZT - .05)): stones(p, nr, 0, nr.L, z0, z1, zg=fg(nr), zt=ZT, key="pnr"); stones(p, nb, 0, nb.L, z0, z1, zg=fg(nr), key="pnb", tint=(.74, .74, .74), top=lambda _: ZR - .1)
    # ---- SE and SW walls (not visible from the road)
    for f, sg, nm in ((se, "se", 1), (sw, "sw", 2)):
        g = fg(f); ops = []; w = next((q for q in feats(ID, "window_rows") if np.allclose(q["b"], M[3], atol=.02)), None) if sg == "se" else None
        if w:
            n = int((min(w["s"][1], f.L) - w["s"][0]) / w["pitch"]); ops = [(w["s"][0] + i * w["pitch"], w["s"][0] + i * w["pitch"] + w["size"][0], z, z + w["size"][1]) for i in range(n + 1) for z in (w["z"][0], w["z"][1] - w["size"][1]) if w["s"][0] + i * w["pitch"] + 1.2 < f.L]
        else: ops = [(f.L / 2 - 1.6, f.L / 2 + 1.6, g, g + 2.5), (1.5, 2.6, Z(4.4), Z(6.05)), (4, 5.1, Z(4.4), Z(6.05)), (f.L - 2.8, f.L - 1.7, Z(4.4), Z(6.05)), (1.5, 2.6, Z(7.6), Z(8.95)), (4.2, 5.3, Z(7.6), Z(8.95)), (7, 8.1, Z(7.6), Z(8.95)), (9.8, 10.9, Z(7.6), Z(8.95)), (12.6, 13.7, Z(7.6), Z(8.95))]
        stones(p, f, 0, f.L, g - .3, ZB if sg == "sw" else ZT - .05, ops, zg=g, key="p" + sg, ch=.55, ln=1.25)
        for o in ops:
            if o[2] == g: door(p, ID, f, *o, "door_steel", leaves=4, glazed=True, depth=.25, R=R)
            else: window(p, ID, f, *o, R, depth=.14, cols=2, grille="v", lit=.2)
    # ---- cantilevered band with string course, coping, inner side of the parapet
    top = [M[1], M[2]]; f0 = Face(M[1], M[2]); stones(p, nw, 0, U, ZB + .45, ZT - .05, zg=ZB - 9, key="pb1"); stones(p, nw, 0, 2.39, ZB, ZB + .45, zg=ZB - 9, key="pb0"); stones(p, f0, 0, f0.L, ZB + .45, ZT - .05, zg=ZB - 9, key="pb2", ch=.4, ln=1.2)
    sb = Face(M[2], M[3]); stones(p, sb, 0, OV, ZB + .45, ZT - .05, zg=ZB - 9, key="pb3", ln=.8)
    band = [L(2.39, 0), M[1], M[2], L(U - OV - .0, V)]; sweep(p, "civ_coping", band, [(-.02, 0), (.16, 0), (.16, .34), (.10, .40), (.10, .45), (-.02, .45)], False, z=ZB, col=[(.7, .7, .68, .7), (.82, .82, .8, .8), (1, 1, 1, 1), (.9, .9, .88, 1), (.85, .85, .83, .9), (.85, .85, .83, .8)])
    fr = nw; g = fg(nw); fbox(p, "civ_coping", fr, 2.39, 2.74, g - .3, ZB, 0, .16, "FLR", [(.8, .8, .78, .6), (.8, .8, .78, .6), (.97, .97, .96, 1), (.97, .97, .96, 1)])
    p.flat("civ_plaster_white", [L(U - OV, 0), M[1], M[2], L(U - OV, V)], z=ZB, up=False, color=(.8, .8, .8, .55))
    # conduits and pipes on the NW wall
    for s0, s1, z0, z1 in ((3.7, 3.8, 4.35, 6.4), (3.05, 3.8, 6.32, 6.42), (3.72, 4.4, 4.3, 4.4), (18.0, 18.07, 3.0, 5.2)): fbox(p, "civ_white", nw, s0, s1, Z(z0), Z(z1), 0, .07, "FLRTB")
    fbox(p, "civ_white", nw, 3.9, 4.75, Z(3.55), Z(4.1), 0, .3, "FLRTB")
    # ---- free-standing slab in front of the NE wall
    f = Face(SLAB[2], SLAB[3]); g = fg(f); t = .45; stones(p, f, 0, f.L, g - .3, ZS - .05, zg=g, key="pslab", var=.045)
    ends = Face(f.P(f.L, 0)[:2], f.P(f.L, 0, -t)[:2]), Face(f.P(0, 0, -1.62)[:2], f.P(0, 0)[:2]); stones(p, ends[0], 0, t, g - .3, ZS - .05, zg=g, key="ps1"); stones(p, ends[1], 0, ends[1].L, g - .3, ZT - .05, zg=g, key="ps2"); stones(p, Face(f.P(0, 0, -t)[:2], f.P(0, 0)[:2]), 0, t, ZT - .05, ZS - .05, zg=g - 9, key="ps4")
    bk = Face(f.P(f.L, 0, -t)[:2], f.P(0, 0, -t)[:2]); plain(p, "civ_plaster_white", bk, 0, bk.L, ZR - .1, ZS - .05, zg=ZR)
    rc = Face(f.P(f.L - .9, 0, -t)[:2], f.P(f.L - .9, 0, -1.64)[:2]); plain(p, "civ_plaster_grey", rc, 0, rc.L, g - .3, ZR + .4, zg=g, tint=(.62, .62, .62)); plain(p, "civ_plaster_grey", bk, 0, .9, g - .3, ZR - .1, zg=g, tint=(.6, .6, .6)); p.flat("civ_plaster_grey", [f.xy(f.L, -t), f.xy(f.L - .9, -t), f.xy(f.L - .9, -1.64), f.xy(f.L, -1.64)][::-1], z=ZR - .1, up=False, color=(.6, .6, .6, .4))
    sl = [f.xy(0), f.xy(f.L), f.xy(f.L, -t), f.xy(0, -t)]; p.prism(sl[::-1] if signed_area(sl) < 0 else sl, ZS - .05, ZS + .01, "civ_coping", "civ_coping", chamfer=.01)
    fl = [f.xy(.0, -t), f.xy(f.L - .9, -t), f.xy(f.L - .9, -1.64), f.xy(.0, -1.64)]; roof(p, "civ_membrane_grey", ccw(fl), ZR, 1.2, "slabroof", ao0=.45, edge=.5)
    cp = Face(f.P(f.L - .9, 0, -t)[:2], f.P(f.L - .9, 0, -1.64)[:2]); fbox(p, "civ_plaster_white", cp, 0, cp.L, ZR, ZR + .4, -.2, 0, "FKT")
    # screen with square holes, dark behind
    s = feats(ID, "screen")[0]; s0, s1 = s["s"]; z0, z1 = s["z"]; w0 = 2.641 - 2.621; fbox(p, "civ_perf", f, s0, s1, z0, z1, 0, .10, "FLRTB", [(.86, .87, .9, .9), (.86, .87, .9, .9), (1, 1, 1, 1), (1, 1, 1, 1)])
    for h in HOLES.split():
        a, c, q = map(float, h.split(",")); x, y = s0 + w0 + a, z0 + .02 + c; q = min(q, 2 * (x - s0) - .02, 2 * (s1 - x) - .02, 2 * (y - z0) - .02, 2 * (z1 - y) - .02) / 2
        if q > .02: fbox(p, "civ_graphite_joint", f, x - q, x + q, y - q, y + q, .1, .104, "F", (1, 1, 1, .4)); fbox(p, "metal_black", f, x - q, x + q, y + q - min(.05, q * .45), y + q, .1, .1055, "F", (.3, .3, .3, .3)) if q > .1 else None
    for x in np.arange(s0 + 1.44, s1 - .2, 1.44): fbox(p, "metal_black", f, x - .003, x + .003, z0, z1, .1, .1045, "F", (.7, .7, .7, .8))    # sheet joints
    # lettering and round badges (own neutral pattern, no emblem)
    sg = feats(ID, "sign")[0]; letters(p, "civ_letters", f, sg["s"][0], sg["s"][1], Z(12.0), .36, "מוקד ופיקוח עירוני", align="l"); letters(p, "civ_letters", f, sg["s"][0], sg["s"][1], Z(11.42), .36, "מוקד עירוני - משטרה", align="l")
    disc(p, "civ_letters", f, 1.05, Z(11.86), .44, .05, 24, .03, ring=.33); [fbox(p, "civ_letters", f, 1.05 - .025, 1.05 + .025, Z(11.86) - .33, Z(11.86) + .33, .02, .05, "F")]; fbox(p, "civ_letters", f, .72, 1.38, Z(11.86) - .025, Z(11.86) + .025, .02, .049, "F"); disc(p, "civ_letters", f, 1.05, Z(11.86), .12, .055, 12)
    disc(p, "alu_dark", f, 8.62, Z(11.95), .33, .05, 20); disc(p, "alu_silver", f, 8.62, Z(11.95), .24, .056, 20, .004)
    ac_ = feats(ID, "ac_unit"); inst("civic_ac", *f.xy(7.52, .42), gm.top_z(*f.xy(7.52, .42)) + .02, f.rot); inst("civic_ac", *nw.xy(17.94, .24), Z(4.92), nw.rot); [p.beam(nw.P(x, Z(4.9), 0), nw.P(x, Z(4.9), .45), .04, .04, "steel_galv") for x in (17.64, 18.24)]
    # ---- ray tracing proxies
    pbox(ID, [L(0, 0), L(U - OV, 0), L(U - OV, V), M[3]], Z0 - .5, ZB, "civ_stone", "civ_membrane_grey"); pbox(ID, [M[0], M[1], M[2], M[3]], ZB, ZT, "civ_stone", "civ_membrane_grey"); K.parts[f"site/{ID}/rt"].flat("civ_stone", ccw([L(U - OV, 0), M[1], M[2], L(U - OV, V)]), z=ZB, up=False)
    pbox(ID, SLAB, Z0 - .3, ZS, "civ_stone", "civ_stone"); pquad(ID, f, s0, s1, z0, z1, mat="civ_perf")


def roofs():
    p = K.part(f"site/{ID}/roof"); V = L.inv(M[2])[1]; t = .3; ring = [M[0], M[1], M[2], M[3], M[4], M[5]]
    # parapet: open towards the strip behind the slab
    path = [M[5], M[0], M[1], M[2], M[3], M[4]]; sweep(p, "civ_coping", path, [(.02, ZT - .06), (.03, ZT - .05), (.03, ZT + .01), (-t - .03, ZT + .01), (-t - .03, ZT - .05)], False)
    inn = offset(path, -t, False); lo = [ZR, ZR, ZR, ZR, ZR, ZR]
    k1 = U - 2.4                                                              # the strip above the cantilever lies 0.9 m lower
    for i in range(5):
        a, b = inn[i + 1], inn[i]; f = Face(a, b); lowside = i in (2,); plain(p, "civ_plaster_white", f, 0, f.L, ZR - (.95 if i in (1, 2, 3) else 0), ZT - .05, zg=ZR - (.95 if lowside else 0), k=i, base=.7, head=.86)
    for i, q in ((0, M[5]), (5, M[4])): a, b = np.array(path[i]), np.array(inn[i]); p.quad("civ_plaster_white", *(((*a, ZR), (*b, ZR), (*b, ZT - .05), (*a, ZT - .05)) if i else ((*b, ZR), (*a, ZR), (*a, ZT - .05), (*b, ZT - .05))))
    KU = 19.2; low = [(k1, .3), (U - .3, .3), (U - .3, V - .3), (k1, V - .3), (k1, 10.5), (KU, 10.5), (KU, 5.2), (k1, 5.2)]
    hi = [(.3, .3), (k1 - .25, .3), (k1 - .25, 4.95), (KU - .25, 4.95), (KU - .25, 10.75), (k1 - .25, 10.75), (k1 - .25, V - .3), (.3, V - .3)]
    v0, v1 = L.inv(M[5])[1], L.inv(M[4])[1]; main = [*hi, (.3, v1), (-.02, v1), (-.02, v0), (.3, v0)]; roof(p, "civ_membrane_grey", [L(*q) for q in main], ZR, 1.15, "polroof", ao0=.5, stain=.1); roof(p, "civ_membrane_grey", [L(*q) for q in low], ZR - .95, 1.1, "pollow", ao0=.4, edge=1.0)
    kerb = [(k1 - .125, V - .3), (k1 - .125, 10.625), (KU - .125, 10.625), (KU - .125, 5.075), (k1 - .125, 5.075), (k1 - .125, .3)]; kp = [L(*q) for q in kerb]
    sweep(p, "civ_plaster_white", kp, [(.125, 0), (.125, .42), (-.125, .42), (-.125, -.95)], False, z=ZR, col=[(.72, .72, .7, .6), (.98, .98, .97, 1), (.98, .98, .97, 1), (.6, .6, .6, .4)])
    if signed_area([(*q,) for q in kerb]) == 0: pass
    # light weld seams of the membrane, 1 m apart
    for i in range(1, 21):
        u = .3 + i * 1.02
        for a, b in ([(.35, V - .35)] if u < KU - .3 else [(.35, 4.9), (10.8, V - .35)] if u < k1 - .3 else []):
            for c, d in ([(a, 4.5), (11.2, b)] if 7.2 < u < 12.1 else [(a, b)]): p.quad("civ_membrane_white", *[L(*q, ZR + .004) for q in ((u - .04, c), (u + .04, c), (u + .04, d), (u - .04, d))], color=(.9, .9, .88, .95))
    # raised skylight slab in the middle
    s = Q["skylight"]["poly"]; s = ccw([(7.45, 4.75), (11.85, 4.75), (11.85, 10.9), (7.45, 10.9)]); r = [L(*q) for q in s]; r = ccw(r); zt = Q["skylight"]["z1"]; plain_ring(p, "roof_bitumen", r, ZR, zt - .3, (.62, .64, .68)); o = offset(r, .16); p.sides("civ_white", o, zt - .3, zt); p.flat("civ_white", o, z=zt - .3, up=False, color=(.5, .5, .5, .4)); roof(p, "civ_membrane_white", o, zt, 1.1, "sky", ao0=.95, stain=.1); pbox(ID, o, ZR, zt, "civ_white", "civ_membrane_white")
    # box recess at the SW end, ventilators, trays, masts
    b = [(15.5, .3), (17.4, .3), (17.4, 2.5), (15.5, 2.5)]; r = [L(*q) for q in b]; sweep(p, "civ_plaster_white", [L(15.5, .3), L(15.5, 2.5), L(17.4, 2.5), L(17.4, .3)][::-1], [(.1, 0), (.1, .75), (-.1, .75), (-.1, 0)], False, z=ZR, col=[(.72, .72, .7, .6), (1, 1, 1, 1), (1, 1, 1, 1), (.6, .6, .6, .5)])
    for u, v, w in ((3.1, 9.1, 1.2), (7.1, 12.2, .9), (13.45, 12.2, .9), (8.2, 3.35, .85), (12.6, 5.5, 1.0)): vent_box(p, *L(u, v), ZR, w, .62 if w < 1.1 else .75, L.rot)
    for u, v, w, d, h in ((7.5, 1.5, .95, 1.2, .35), (12.25, 10.2, .6, .8, .5)): box_on(p, "civ_white", *L(u, v), ZR, (w, d, h), L.rot, .01)
    tray = lambda q, w=.22: sweep(p, "steel_galv", [L(*v) for v in q], [(w / 2, 0), (w / 2, .1), (-w / 2, .1), (-w / 2, 0)], False, z=ZR + .1); tray([(12.9, 4.7), (13.4, 5.15), (18.8, 5.15)]); tray([(3.9, 1.0), (3.9, 1.95)]); tray([(6.75, 11.6), (6.75, 14.9)], .15); [box_on(p, "concrete_light", *L(u, 5.15), ZR, (.3, .2, .1), L.rot, 0, "xXyY") for u in np.arange(13.8, 18.8, 1.6)]
    for u, v, h, n, st in ((12.05, 4.1, 4.4, 1, 3), (0.6, 14.9, 3.2, 3, 0), (13.3, 7.3, 1.6, 2, 0), (20.6, .9, 1.4, 1, 0)): mast(p, *L(u, v), ZR, h, arms=n, stays=st)
    a = next(r for r in B["roof_details"] if r["kind"] == "antenna"); mast(p, *a["p"], ZR, a["h"], arms=2, stays=3)
    for u, v, r, az in ((3.3, 3.9, .42, 250), (17.9, 4.55, .45, 255), (22.7, 12.6, .4, 250), (13.4, 1.0, .35, 255)): dish(p, *L(u, v), ZR if u < 20 else ZT - .75, r, az)
    # ---- solar fields: one gently inclined plane each, falling away from the junction (v+)
    from build_near_civic_assets import MW, ML
    MP, NP = 1.155, 2.30; sl = math.tan(math.radians(3)); face = L.rot        # long side along u, low edge at +v
    def field(u0, cols, v0, rows, zlow=.24):
        for c in range(cols):
            for r in range(rows): u, v = u0 + NP * (c + .5), v0 + MP * (r + .5); inst("civic_pv", *L(u, v), ZR + zlow + sl * (rows * MP - (r + 1) * MP), face)
            for q in (.22, .78):                                              # two rails per column on short posts
                u = u0 + NP * (c + q); a, b = L(u, v0 - .05, ZR + zlow + sl * rows * MP - .03), L(u, v0 + rows * MP + .05, ZR + zlow - .03); p.beam(a, b, .045, .05, "alu_silver")
                for k in range(0, rows + 1, 2): v = v0 + MP * min(k + .1, rows - .1); h = zlow + sl * (rows * MP - (v - v0)) - .05; box_on(p, "steel_galv", *L(u, v), ZR, (.05, .05, h), L.rot, 0, "xXyY"); box_on(p, "concrete_light", *L(u, v), ZR, (.25, .25, .08), L.rot, 0, "xXyYZ")
    H = .24 + sl * 11 * MP                                                      # field A in three columns of different length share one plane
    def cols(u, v0, rows, vref, zref): 
        for r in range(rows): v = v0 + MP * (r + .5); inst("civic_pv", *L(u + NP / 2, v), ZR + zref + sl * (vref - (v + MP / 2)), face)
        for q in (.22, .78):
            w = u + NP * q; p.beam(L(w, v0 - .05, ZR + zref + sl * (vref - v0) - .03), L(w, v0 + rows * MP + .05, ZR + zref + sl * (vref - v0 - rows * MP) - .03), .045, .05, "alu_silver")
            for k in range(0, rows + 1, 2): v = v0 + MP * min(k + .1, rows - .1); box_on(p, "steel_galv", *L(w, v), ZR, (.05, .05, zref + sl * (vref - v) - .05), L.rot, 0, "xXyY"); box_on(p, "concrete_light", *L(w, v), ZR, (.25, .25, .08), L.rot, 0, "xXyYZ")
    A0 = 2.1; cols(4.22, A0, 11, 14.85, .24); cols(1.9, A0 + 7 * MP, 4, 14.85, .24); cols(1.9, A0, 5, 14.85, .24); cols(-.42, A0 + MP, 4, 14.85, .24)
    cols(14.3, 3.4, 10, 14.95, .24); cols(16.6, 3.4, 10, 14.95, .24); cols(7.9, 11.45, 3, 14.95, .24); cols(10.2, 11.45, 3, 14.95, .24); cols(10.95, .95, 2, 3.25, .2)
    cols(20.55, 5.2, 4, 9.85, .5); [inst("civic_pv", *L(21.95, v), ZR + .42, L.rot + 90) for v in (11.45, 13.75)]; inst("civic_pv", *L(19.9, 12.1), ZR + .2, L.rot + 90); inst("civic_pv", *L(10.35, 2.1), ZR + .2, L.rot + 90)
    # ---- split units (positions of 2026)
    AR = L.rot                                                                # front +v -> rot = L.rot, front +u -> -90
    for u, v in ((-.7, 3.2), (-.7, 5.55), (-.7, 6.45), (-.75, 7.35), (.75, 14.2), (.78, 13.05), (.9, 11.8), (19.72, 9.6), (19.72, 8.55), (19.75, 7.45), (19.72, 6.3), (21.1, 4.6)): inst("civic_ac", *L(u, v), ZR if u < 19 else ZR - .95 if u < 20.5 else ZR, AR - 90)
    for u in (4.1, 9.2, 10.3, 13.4, 14.6, 16.0, 17.2): inst("civic_ac", *L(u, V - .62), ZR, AR + 180)
    for u in (4.1, 9.1, 10.2, 12.3, 13.35, 14.6): inst("civic_ac", *L(u, .62), ZR, AR)
    for i, (u, v) in enumerate(((1.2, 14.6), (1.4, 12.4), (-.3, 4.6), (18.7, 9))): tube(p, [L(u, v, ZR + .1), L(u + .5, v - .3, ZR + .05), L(u + .9, v + .4, ZR + .05), L(u + 1.6, v + .1, ZR + .04)], .025, "plastic_white", 5)
    for q in [f for f in B["free"] if f["kind"] == "flag_pole"]: flag_pole(p, *q["p"], ZT - .4, q["h"] + .3, "civ_flag_white" if "national" in q["note"] else "civ_flag_orange", national="national" in q["note"], key="pf", wind=-150)


def plain_ring(p, mat, ring, z0, z1, tint=(1, 1, 1)):
    for a, b in zip(ring, ring[1:] + ring[:1]): f = Face(a, b); plain(p, mat, f, 0, f.L, z0, z1, tint=tint, base=.7)


def yard():
    p = K.part(f"site/{ID}/yard"); R = rng(ID, "yard"); P_ = [tuple(v) for v in B["poly"]]; X = Loc(P_[1], P_[2]); off = np.array(X(-.3, 0)) - np.array(X(0, 0))
    q = [tuple(X(*v)) for v in ((18.0, 2.35), (19.75, 2.35), (19.8, 4.1), (18.05, 4.1))]; flat_canopy(p, q, max(gm.top_z(*v) for v in q), 2.15, "civ_membrane_light", post="civ_white")   # light awning beside the fence (2026 aerial photo)
    for q in B["free"]:
        k = q["kind"]
        if k == "shed" and q["mat"] == "alu_silver": c = np.mean(q["poly"], 0); q = {**q, "poly": [tuple(c + (np.array(v) - c) * .87 + off) for v in q["poly"]]}   # the survey gives the edge of its roof and puts it into the fence
        if k == "shed": r = np.array(q["ridge"][1]) - np.array(q["ridge"][0]); d = (-r[1], r[0]) if q["mat"] == "alu_silver" else r; gable_shed(p, q["poly"], q["z"], q["h"] - .45, .45, d, "roof_sheet" if "corrugated" in q["mat"] else "alu_silver", "corrugated_grey", door=2); pbox(ID, q["poly"], q["z"] - .3, q["z"] + q["h"] - .2, "corrugated_grey", "corrugated_grey")
        elif k == "canopy": flat_canopy(p, q["poly"], q["z"], q["h"], "corrugated_grey", edge="roof_sheet")
        elif k == "pergola": pergola(p, q["poly"], q["z"], q["h"])
        elif k == "box": box_on(p, "civ_white", *q["p"], feet(*q["p"]), (q["size"][0], q["size"][1], q["size"][2] + .3), q["rot"], .01)
        elif k == "water_tank": x, y = q["p"]; w, d, h = q["size"]; z = gm.top_z(x, y); container(p, x, y, z, (w, d, h), q["rot"], "civ_white"); pbox(ID, box_ring(x, y, w, d, q["rot"]), z - .2, z + h, "civ_white", "civ_white")
        elif k == "container": x, y = q["p"]; w, d, h = q["size"]; z = gm.top_z(x, y); container(p, x, y, z, (w, d, h), q["rot"], "corrugated_white", "civ_white"); pbox(ID, box_ring(x, y, w, d, q["rot"]), z - .2, z + h, "civ_white", "civ_white")


def box_ring(x, y, w, d, rot): c, s = math.cos(math.radians(rot)), math.sin(math.radians(rot)); return [(x + u * c - v * s, y + u * s + v * c) for u, v in ((-w / 2, -d / 2), (w / 2, -d / 2), (w / 2, d / 2), (-w / 2, d / 2))]


def build(): body(); roofs(); yard()
