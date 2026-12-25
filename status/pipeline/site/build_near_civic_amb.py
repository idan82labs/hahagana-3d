"""Ambulance station: red ribbed mono-pitch roof between two leaning stone fins, open bays, flat main block with a frieze, free sail wall.
Plan measures (u, v): u along the open front from the N corner towards the SW, v into the building."""
from build_near_civic_things import *
from build_near_civic_things import _norm

ID = "ambulance_station"; B = BLD[ID]; Q = parts(ID); PO = [tuple(v) for v in B["poly"]]; L = Loc(PO[5], PO[0]); MR, MT = Q["main"]["roof"]["z"], Q["main"]["z1"]; UW = 15.2
ZF0, ZF1 = Q["fin_ne"]["roof"]["z_low"] + .3, Q["fin_ne"]["roof"]["z_high"]     # fins: front and back height
GZ = lambda: gm.top_z(*L(8, .5))


def roofz(u, v): r = Q["garage"]["roof"]; return lerp(r["z_low"], r["z_high"] - .1, clamp(v / 8.4))


def fin(p, u0, u1, vf0, vf1, vb0, vb1, zf, zb, ops, key):
    """stone fin between the planes u0 (outside, NE) and u1; the front edge runs from vf0 (foot) to vf1 (top), the back edge from vb0 to vb1"""
    zg = min(feet(*L(u, v)) for u in (u0, u1) for v in (.5, 4, 8)); z_ = lambda v: lerp(zf, zb, clamp((v - vf1) / (vb1 - vf1), -.05, 1.05)) + .16 * math.sin(math.pi * clamp((v - vf1) / (vb1 - vf1))); zt0, zt1 = z_(vf1), z_(vb1); fr = lambda z: lerp(vf0, vf1, (z - zg) / (zt0 - zg)); bk = lambda z: lerp(vb0, vb1, (z - zg) / (zt1 - zg))
    o = Face(L(u0, 20), L(u0, 0)); trap(p, o, lambda z: 20 - bk(z), lambda z: 20 - fr(z), zg, lambda s: z_(20 - s), [(20 - q[1], 20 - q[0], q[2], q[3]) for q in ops], zg=zg + .3, key=key + "a")
    i = Face(L(u1, 0), L(u1, 20)); trap(p, i, fr, bk, zg, z_, ops, zg=zg + .3, key=key + "b")
    for f_, s in ((fr, 1), (bk, -1)):                                          # leaning end faces, course by course
        n = 14; zt = zt0 if s > 0 else zt1; R = rng(key, s); B_ = Batch(p, "civ_stone")
        for k in range(n):
            a, b = lerp(zg, zt, k / n), lerp(zg, zt, (k + 1) / n); t = R.uniform(.88, 1); P = [L(u1, f_(a), a), L(u0, f_(a), a), L(u0, f_(b), b), L(u1, f_(b), b)] if s < 0 else [L(u0, f_(a), a), L(u1, f_(a), a), L(u1, f_(b), b), L(u0, f_(b), b)]; c = (t, t * .99, t * .97, .6 + .4 * k / n); B_.add(P, [(0, a), (u1 - u0, a), (u1 - u0, b), (0, b)], [(t * .85, t * .84, t * .82, c[3]), (t * .85, t * .84, t * .82, c[3]), c, c])
        B_.flush()
    vs = np.linspace(vf1 - .03, vb1 + .03, 15); C = [(u, v, z_(v)) for v in vs for u in (u0 - .05, u1 + .05)]; B_ = Batch(p, "civ_coping")
    for k in range(len(vs) - 1):
        a, b = vs[k], vs[k + 1]; za, zb_ = z_(a), z_(b); h = .11; A, B2 = u0 - .05, u1 + .05; w = (1, 1, 1, 1); g = (.8, .8, .78, .8)
        B_.add([L(A, a, za + h), L(B2, a, za + h), L(B2, b, zb_ + h), L(A, b, zb_ + h)], [(0, a), (.5, a), (.5, b), (0, b)], [w] * 4); B_.add([L(A, b, zb_ - .02), L(A, a, za - .02), L(A, a, za + h), L(A, b, zb_ + h)], [(b, 0), (a, 0), (a, h), (b, h)], [g, g, w, w]); B_.add([L(B2, a, za - .02), L(B2, b, zb_ - .02), L(B2, b, zb_ + h), L(B2, a, za + h)], [(a, 0), (b, 0), (b, h), (a, h)], [g, g, w, w])
    B_.add([L(u0 - .05, vs[0], z_(vs[0]) - .02), L(u1 + .05, vs[0], z_(vs[0]) - .02), L(u1 + .05, vs[0], z_(vs[0]) + .11), L(u0 - .05, vs[0], z_(vs[0]) + .11)], [(0, 0), (.5, 0), (.5, .1), (0, .1)], [(.9, .9, .9, .9)] * 4); e = vs[-1]; B_.add([L(u1 + .05, e, z_(e) - .02), L(u0 - .05, e, z_(e) - .02), L(u0 - .05, e, z_(e) + .11), L(u1 + .05, e, z_(e) + .11)], [(0, 0), (.5, 0), (.5, .1), (0, .1)], [(.9, .9, .9, .9)] * 4); B_.flush()
    q = proxy(ID); lo, hi = zg + .3, .1                                         # proxy: six faces
    a0, a1, b0, b1 = fr(lo), fr(zt0), bk(lo), bk(zt1); W = [L(u0, a0, lo), L(u0, b0, lo), L(u0, b1, zt1 + hi), L(u0, a1, zt0 + hi)]; V = [L(u1, a0, lo), L(u1, b0, lo), L(u1, b1, zt1 + hi), L(u1, a1, zt0 + hi)]; q.quad("civ_stone", *W[::-1]); q.quad("civ_stone", *V); q.quad("civ_stone", W[0], V[0], V[3], W[3]); q.quad("civ_stone", V[1], W[1], W[2], V[2]); q.quad("civ_coping", W[3], V[3], V[2], W[2])


def garage():
    p = K.part(f"site/{ID}/body"); R = rng(ID); g = GZ(); f = Face(L(0, 0), L(UW, 0)); g0 = fg(f); zb0, zb1 = Z(7.0), Z(7.52)
    fin(p, -.5, -.1, .42, .08, 8.35, 9.2, ZF0, ZF1, [(1.4, 3.35, 0, Z(6.25))], "fne"); dr = Face(L(-.5, 3.35), L(-.5, 1.4)); gd = gm.top_z(*dr.xy(dr.L / 2, .4)); door(p, ID, dr, 0, dr.L, gd, Z(6.25), "civ_door_grey", leaves=2, depth=.12, frame="civ_door_grey")
    fin(p, UW + .1, UW + .6, 1.0, -.1, 7.9, 8.65, ZF0, ZF1 - .1, [(2.2, 4.3, 0, Z(6.3)), (4.9, 7.0, 0, Z(6.3))], "fsw")
    # front: stone panel, pier, beam with small white bay plates
    stones(p, f, .0, 2.4, g0 - .3, zb0, [(.55, 1.15, Z(4.4), Z(4.85))], zg=g0, key="amf", ch=.3, ln=.6); louvre(p, f, .55, 1.15, Z(4.4), Z(4.85)); e = Face(f.P(2.4, 0)[:2], f.P(2.4, 0, -.45)[:2]); stones(p, e, 0, .45, g0 - .3, zb0, zg=g0, key="amg", ch=.3); stones(p, Face(f.P(0, 0, -.45)[:2], f.P(0, 0)[:2]), 0, .45, g0 - .3, zb0, zg=g0, key="amh", ch=.3); bk = Face(f.P(2.4, 0, -.45)[:2], f.P(0, 0, -.45)[:2]); plain(p, "civ_plaster_wall", bk, 0, 2.4, g0 - .3, Z(7.4), zg=g0, tint=(.7, .7, .7))
    for s0, s1, v0, v1 in ((8.45, 9.0, 0, .55), (8.45, 9.0, 5.0, 5.5), (13.0, 13.45, 5.0, 5.45), (13.95, 14.4, 2.6, 3.05)):
        r = [L(s0, v0), L(s1, v0), L(s1, v1), L(s0, v1)]; r = ccw(r)
        for i in range(4): a = Face(r[i], r[(i + 1) % 4]); stones(p, a, 0, a.L, g0 - .3, zb0 if v0 == 0 else Z(7.45), zg=g0, key=f"amp{s0}{i}", ch=.3, ln=.5)
    fbox(p, "civ_plaster_wall", f, -.05, UW + .05, zb0, zb1, -.45, .04, "FKLRTB", [(.82, .82, .82, .8), (.82, .82, .82, .8), (.95, .95, .95, 1), (.95, .95, .95, 1)]); fbox(p, "civ_coping", f, -.05, UW + .05, zb1, max(zb1 + .1, roofz(0, .3) + .08), -.3, .1, "FKLRTB", (.6, .58, .55, 1))
    for s in (4.2, 6.85, 10.65, 13.5): fbox(p, "civ_letters_white", f, s - .32, s + .32, zb0 - .08, zb0 + .16, .04, .07, "FLRTB")
    for s in (.7, 8.75): fbox(p, "metal_black", f, s - .09, s + .09, Z(6.4) if s < 1 else zb0 + .05, Z(6.62) if s < 1 else zb0 + .22, 0, .16, "FLRTB")
    # inside: red floor with drain channels, back and side walls, underside of the roof
    F = lambda u, v, z: L(u, v, z); zf = max(gm.top_z(*L(u, v)) for u in (1, 8, 14) for v in (.4, 4, 8)) + .012; ck = [(1, 1, 1, .95), (1, 1, 1, .95), (.6, .6, .6, .45), (.6, .6, .6, .45)]
    for a, b in ((.05, 8.7), (8.7, UW)): p.quad("civ_floor_red", F(a, -.0, zf), F(b, -.0, zf), F(b, 8.4, zf), F(a, 8.4, zf), color=ck)
    p.quad("civ_floor_red", F(UW, -.02, zf), F(.05, -.02, zf), F(.05, -.02, zf - .35), F(UW, -.02, zf - .35), color=(.6, .6, .6, .6)) if np.cross(np.subtract(F(.05, 0, 0), F(UW, 0, 0)), (0, 0, -1)) @ np.array([*f.n, 0]) > 0 else p.quad("civ_floor_red", F(.05, -.02, zf - .35), F(UW, -.02, zf - .35), F(UW, -.02, zf), F(.05, -.02, zf), color=(.6, .6, .6, .6))
    for u in (9.4, 11.4, 13.4): p.quad("metal_black", F(u, .1, zf + .004), F(u + .16, .1, zf + .004), F(u + .16, 8.2, zf + .004), F(u, 8.2, zf + .004), color=(.6, .6, .6, .5))
    w = Face(L(0, 8.35), L(UW, 8.35)); W = [(1.4, 2.4, zf, zf + 2.1), (4.4, 5.8, Z(4.8), Z(5.9)), (7.0, 7.9, zf, zf + 2.1)]; plain(p, "civ_plaster_wall", w, 0, UW, zf - .05, roofz(0, 8.3), W, zg=zf, base=.6, tint=(.72, .71, .69))
    for q in W: door(p, ID, w, *q, "civ_white", wall="civ_plaster_wall") if q[2] == zf else window(p, ID, w, *q, R, wall="civ_plaster_wall", lit=1, blind=0, px=False)
    p.quad("civ_sheet_beige", F(0, .0, roofz(0, 0) - .06), F(0, 8.4, roofz(0, 8.4) - .06), F(UW, 8.4, roofz(0, 8.4) - .06), F(UW, .0, roofz(0, 0) - .06), uv=[(0, 0), (8.4, 0), (8.4, UW), (0, UW)], color=(.6, .6, .6, .45)) if L.f.n @ L.f.n and signed_area([L(0, 0), L(0, 8.4), L(UW, 8.4), L(UW, 0)]) < 0 else p.quad("civ_sheet_beige", F(UW, .0, roofz(0, 0) - .06), F(UW, 8.4, roofz(0, 8.4) - .06), F(0, 8.4, roofz(0, 8.4) - .06), F(0, .0, roofz(0, 0) - .06), color=(.6, .6, .6, .45))
    for v in (2.8, 5.4): p.beam(F(0, v, roofz(0, v) - .16), F(UW, v, roofz(0, v) - .16), .12, .2, "steel_painted_dark")
    for s in (1.6, 5.3, 11.0): fbox(p, "civ_lit_white", w, s, s + 1.2, Z(6.5), Z(6.58), .05, .12, "FB")
    # proxies: roof plane, back wall, panel, beam
    q = proxy(ID); S = [F(-.1, -.05, roofz(0, 0) + .03), F(UW + .1, -.05, roofz(0, 0) + .03), F(UW + .1, 8.4, roofz(0, 8.4) + .03), F(-.1, 8.4, roofz(0, 8.4) + .03)]; S = S if np.cross(np.subtract(S[1], S[0]), np.subtract(S[2], S[0]))[2] > 0 else S[::-1]; q.quad("civ_red", *S); q.quad("civ_plaster_wall", *[(x, y, z - .1) for x, y, z in S[::-1]]); q.quad("civ_plaster_wall", w.P(0, zf), w.P(UW, zf), w.P(UW, Z(8.4)), w.P(0, Z(8.4))); pbox(ID, [L(0, 0), L(2.4, 0), L(2.4, .45), L(0, .45)], g0 - .2, zb0, "civ_stone", "civ_stone"); pbox(ID, [L(0, -.04), L(UW, -.04), L(UW, .45), L(0, .45)], zb0, zb1 + .1, "civ_coping", "civ_coping"); pbox(ID, [L(8.45, 0), L(9, 0), L(9, .55), L(8.45, .55)], g0 - .2, zb0, "civ_stone", "civ_stone")


def fg(f, n=5): return min(gm.top_z(*f.xy(f.L * (i + .5) / n, .3)) for i in range(n))


def main_block():
    p = K.part(f"site/{ID}/body"); R = rng(ID, "m"); M = [tuple(v) for v in Q["main"]["poly"]]                                        # W corner of the garage back, SW, S, E
    se, ne, sw = Face(M[2], M[3]), Face(M[3], M[0]), Face(M[1], M[2]); zfr = Z(7.0); g = fg(ne)
    big = [(1.5, 3.0), (4.35, 5.85), (6.95, 8.4)]; sm = [(10.75, 11.75), (12.3, 13.3), (15.9, 16.7)]; ops = [(a, b, Z(4.75), Z(6.35)) for a, b in big] + [(a, b, Z(5.2), Z(6.25)) for a, b in sm] + [(8.75, 10.35, g + .02, Z(6.0))]
    stones(p, ne, 0, ne.L, g - .3, zfr, ops, zg=g, key="amn", ch=.3, ln=.62)
    for a, b, c, e in ops[:6]: window(p, ID, ne, a, b, c, e, R, depth=.14, cols=2, grille="v" if e - c > 1.3 else None, lit=.35)
    a, b, c, e = ops[6]; door(p, ID, ne, a, b, c, e, "alu_dark", leaves=2, glazed=True, frame="alu_dark", R=R, depth=.18); fbox(p, "concrete_light", ne, a - .3, b + .3, c - .3, c, 0, 1.2, "FLRT")
    # frieze that projects over the windows, coping
    ze = MT - .08; F2 = lambda f, k, s0=0, s1=None: (fbox(p, "civ_plaster_wall", f, s0, s1 or f.L, zfr, ze, -.02, .14, "FKLR" if k == 2 else "FLR", [(.86, .85, .83, .85), (.86, .85, .83, .85), (.98, .98, .97, 1), (.98, .98, .97, 1)]), fbox(p, "civ_plaster_wall", f, s0, s1 or f.L, zfr - .001, zfr, 0, .14, "B", (.5, .5, .5, .45)))
    nw = Face(M[0], M[1]); plain(p, "civ_plaster_wall", nw, 0, nw.L, g - .3, ze, zg=g, tint=(.8, .8, .8))                         # towards the garage: shows beside the stone fin
    F2(ne, 0); g2 = fg(se); w = next(q for q in feats(ID, "window_rows") if np.allclose(q["a"], M[2], atol=.02)); W = [(w["s"][0] + i * w["pitch"], w["s"][0] + i * w["pitch"] + 1.2, *w["z"]) for i in range(5) if w["s"][0] + i * w["pitch"] + 1.2 < w["s"][1] + .1]; stones(p, se, 0, se.L, g2 - .3, zfr, W, zg=g2, key="ams", ch=.6, ln=1.2); F2(se, 1)
    for o in W: window(p, ID, se, *o, R, depth=.14, cols=2)
    g3 = fg(sw); W = [(12.4, 13.6, Z(4.8), Z(6.0)), (15.4, 16.6, Z(4.8), Z(6.0)), (18.2, 19.4, Z(4.8), Z(6.0))]; W = [o for o in W if o[1] < sw.L]; stones(p, sw, 0, sw.L, g3 - .3, zfr, W, zg=g3, key="amw", ch=.6, ln=1.4); F2(sw, 2)
    for o in W: window(p, ID, sw, *o, R, depth=.14, cols=2)
    # lettering and a plain round badge
    letters(p, "civ_letters", ne, 11.0, 13.3, Z(7.3), .36, "תחנת נשר", d=.2, align="r"); letters(p, "civ_letters", ne, 4.5, 7.3, Z(7.33), .24, "STATION", d=.2, align="l"); disc(p, "civ_letters_red", ne, 8.95, Z(7.5), .3, .2, 20, .03, ring=.2); fbox(p, "civ_letters_red", ne, 8.9, 9.0, Z(7.36), Z(7.64), .17, .2, "F"); fbox(p, "civ_letters_red", ne, 8.81, 9.09, Z(7.45), Z(7.55), .17, .199, "F")
    # ribbed half cylinder that screens the roof ladder, dome canopy below
    s = 17.9; r = .74; n = 26; z0, z1 = Z(5.95), Z(8.35); B_ = Batch(p, "civ_white"); pt = lambda i, q, z: ne.P(s - math.cos(math.pi * i / n) * q, z, math.sin(math.pi * i / n) * q + .16)
    for i in range(n):
        q0 = r + (.02 if i % 2 else -.02); q1 = r + (.02 if (i + 1) % 2 else -.02); c = .62 if i % 2 else .78; B_.add([pt(i, q0, z0), pt(i + 1, q1, z0), pt(i + 1, q1, z1), pt(i, q0, z1)], [(i * .09, z0), (i * .09 + .09, z0), (i * .09 + .09, z1), (i * .09, z1)], [(c * .85, c * .85, c * .85, .8)] * 2 + [(c, c, c, 1)] * 2); B_.add([pt(i + 1, q1 - .02, z0), pt(i, q0 - .02, z0), pt(i, q0 - .02, z1), pt(i + 1, q1 - .02, z1)], [(0, 0)] * 4, [(.6, .6, .6, .5)] * 4)
    B_.flush()
    for i in range(0, n + 1, 3): tube(p, [pt(i, r, z1 - .1), pt(i, r, Z(8.95))], .014, "steel_galv", 4)
    for z in (Z(8.62), Z(8.95)): tube(p, [pt(i, r, z) for i in range(0, n + 1, 2)], .016, "steel_galv", 4)
    for z in (z0 + .3, (z0 + z1) / 2, z1 - .25): tube(p, [pt(i, r + .03, z) for i in range(0, n + 1, 2)], .018, "steel_galv", 4)
    for q in (-.2, .2): tube(p, [ne.P(s + q, z0 - 1.4, .3), ne.P(s + q, Z(9.0), .3)], .018, "steel_galv", 4)
    for z in np.arange(z0 - 1.2, Z(8.9), .3): tube(p, [ne.P(s - .2, z, .3), ne.P(s + .2, z, .3)], .011, "steel_galv", 3)
    D = [[ne.P(s - .75 * math.cos(math.pi * i / 12) * math.cos(a), Z(5.35) + .42 * math.sin(a), .05 + .75 * math.sin(math.pi * i / 12) * math.cos(a)) for i in range(13)] for a in np.linspace(0, 1.4, 6)]
    for i in range(5):
        for j in range(12): q = [D[i][j], D[i][j + 1], D[i + 1][j + 1], D[i + 1][j]]; p.quad("civ_membrane_light", *q, color=(.9, .93, .95, .9)); p.quad("civ_membrane_light", *[tuple(np.array(w_) - np.array([0, 0, .012])) for w_ in q[::-1]], color=(.6, .6, .6, .5))
    for s0, f in ((.3, ne), (14.6, ne), (.4, se), (se.L - .4, se)): gg = fg(f); tube(p, [f.P(s0, zfr + .02, .1), f.P(s0, gg + .2, .1), f.P(s0, gg + .1, .25)], .045, "civ_coping", 6)
    pbox(ID, M, Q["main"]["z0"] - .5, MT, "civ_stone", "civ_membrane_grey")


def roofs():
    p = K.part(f"site/{ID}/roof"); M = [tuple(v) for v in Q["main"]["poly"]]; T = lambda u, v, z: L(u, v, z); ribbed(p, "civ_red_sheet", T, -.08, UW + .08, .27, 8.3, lambda u, v: roofz(u, v) + .02, pitch=.3, h=.05, dirt_=.16, key=2, vs=4)
    for u0, u1 in ((-.1, .06), (UW - .06, UW + .1)): P = [T(u0, 0, roofz(0, 0) + .09), T(u1, 0, roofz(0, 0) + .09), T(u1, 8.3, roofz(0, 8.3) + .09), T(u0, 8.3, roofz(0, 8.3) + .09)]; p.quad("civ_white", *(P if np.cross(np.subtract(P[1], P[0]), np.subtract(P[2], P[0]))[2] > 0 else P[::-1]))
    c = [M[0], M[1], M[2], M[3]]; a = L.inv(M[0]), L.inv(M[1]), L.inv(M[2]), L.inv(M[3]); ring = ccw([L(.1, 8.75), L(UW - .1, 8.75), M[2], M[3]])
    # curb between the two roofs with a gutter
    zc = roofz(0, 8.4); fbox(p, "civ_coping", Face(L(-.1, 8.35), L(UW + .1, 8.35)), 0, UW + .2, MR - .1, zc + .14, -.32, .012, "FKTLR", (.95, .95, .94, .95)); fbox(p, "metal_black", Face(L(-.1, 8.35), L(UW + .1, 8.35)), .3, UW - .1, zc + .14, zc + .146, -.24, -.1, "T", (.7, .7, .7, .7))
    v1 = min(a[2][1], a[3][1]) - .1; ub = lambda v: lerp(a[0][0], a[3][0], (v - a[0][1]) / (a[3][1] - a[0][1])); ue = lambda v: lerp(a[1][0], a[2][0], (v - a[1][1]) / (a[2][1] - a[1][1]))
    from shapely.geometry import Polygon
    n = 13; zr = lambda u, v: MR + .12 * clamp((UW - u) / UW) + .0                                                                       # sheets in lanes along u, falling to the SW
    ribbed(p, "civ_sheet_plain", lambda q, w, z: L(w, q, z), 8.68, v1, .16, UW - .22, lambda q, w: zr(w, q), pitch=.42, h=.03, flat=.72, dirt_=.2, key=5, vs=4)
    P = [T(7.1, 8.8, zr(7.6, 0) + .036), T(8.1, 8.8, zr(7.6, 0) + .036), T(8.1, v1 - .3, zr(7.6, 0) + .036), T(7.1, v1 - .3, zr(7.6, 0) + .036)]; P = P if np.cross(np.subtract(P[1], P[0]), np.subtract(P[2], P[0]))[2] > 0 else P[::-1]; p.quad("civ_coping", *P, color=(.79, .775, .73, .95))
    path = [M[1], M[2], M[3], M[0]]; t = .28; f0 = Face(M[1], M[2]); m0 = f0.xy(8.6); sweep(p, "civ_coping", [m0, M[2], M[3], M[0]], [(.14, MT - .1), (.18, MT - .08), (.18, MT), (-t - .03, MT), (-t - .03, MT - .08)], False); inn = offset([m0, M[2], M[3], M[0]], -t, False)
    for x, y in zip(inn[1:], inn): f = Face(x, y); plain(p, "civ_plaster_white", f, 0, f.L, MR - .05, MT - .05, zg=MR, base=.72, k=f.L)
    # low white strip and split units in the gap beside the sail wall
    for v, rr, s_, a_ in ((19.3, 90, 1, "civic_ac"), (18.2, 90, 1, "civic_ac"), (13.9, 0, 1, "civic_ac"), (12.6, 90, .92, "civic_ac"), (11.4, 90, .92, "civic_ac")): inst(a_, *L(UW - .28 + (.2 if rr else 0), v), MR + .1, L.rot + rr, s_)
    for v0, v1_ in ((10.9, 14.3), (17.4, 20.0)): box_on(p, "steel_galv", *L(UW - .05, (v0 + v1_) / 2), MR + .02, (.7, v1_ - v0, .06), L.rot, 0, "xXyYZ")
    box_on(p, "civ_graphite", *L(14.0, 17.2), MR + .05, (1.0, .7, .35), L.rot + 12, .02, "xXyYZ")
    # lattice frame lying on the roof, vents, conduit
    c = (14.2, 11.2); z = zr(14, 0) + .07; w = .85
    for a_, b_ in (((-w, -w), (w, -w)), ((w, -w), (w, w)), ((w, w), (-w, w)), ((-w, w), (-w, -w)), ((-w, -.42), (w, -.42)), ((-w, -.42), (0, w)), ((w, -.42), (0, w)), ((-w, .42), (w, .42)), ((-w, .42), (0, -w)), ((w, .42), (0, -w))): p.beam(L(c[0] + a_[0], c[1] + a_[1], z), L(c[0] + b_[0], c[1] + b_[1], z), .07, .05, "civ_white")
    x, y = L(6.6, 13.3); z = zr(6.6, 0); p.cyl((x, y), .16, z - .05, z + .5, "civ_graphite", seg=12); p.cyl((x, y), .33, z + .5, z + .58, "civ_white", seg=16, top="civ_white", bottom="civ_white", r1=.28); tube(p, [(x, y, z + .55), (x, y, z + 1.25)], .05, "metal_black", 6); tube(p, [L(7.6, 16.4, z), L(7.6, 16.4, z + .95), L(7.45, 16.45, z + 1.05), L(7.25, 16.5, z + .92)], .045, "metal_black", 6); tube(p, [L(7.6, 16.4, z + .06), L(6.8, 16.3, z + .06), L(6.75, 16.8, z + .06)], .03, "metal_black", 5); tube(p, [L(6.5, 13.2, z + .05), L(5.6, 11.8, z + .05), L(4.4, 10.2, z + .05), L(4.2, 9.0, z + .05)], .015, "metal_black", 4)
    for q in [q for q in B["free"] if q["kind"] == "flag_pole"]: nat = "national" in q["note"]; u = 1.2 if nat else 2.0; flag_pole(p, *L(u, 9.3), MR, q["h"], "civ_flag_white" if nat else "civ_flag_orange", national=nat, key="a", wind=-140, size=(1.3, .9))
    dish(p, *L(2.4, 10.2), MR, .35, 250)


def sail():
    """free wall outside the SW side with an arched top, white below, and one square opening"""
    p = K.part(f"site/{ID}/body"); q = [tuple(v) for v in Q["sail_sw"]["poly"]]; I = [L.inv(v) for v in q]; u0 = sum(i[0] for i in I) / 4; v0, v1 = 8.45, max(i[1] for i in I) + .1; du = (I[2][0] - I[1][0]) / max(1e-6, I[2][1] - I[1][1]); f = Face(L(u0 + du * (v1 - 14) - .22, v1), L(u0 + du * (v0 - 14) - .22, v0)); f = f if f.n @ L.f.u < 0 else f.rev(); Ln = f.L; t = .44; g = min(feet(*f.xy(Ln * k, -.2)) for k in (.1, .5, .9))
    top = lambda s: Z(9.35) + .5 * math.sin(math.pi * clamp(s / Ln, -.02, 1.02)); op = [(5.5 / 12.42 * Ln, 7.05 / 12.42 * Ln, Z(7.9), Z(9.15))]; W = Z(8.55)
    plain(p, "civ_plaster_white", f, 0, Ln, g, W, op, zg=g + .3, zt=99, k=3); stones(p, f, 0, Ln, W, Z(9.95), op, zg=g - 9, key="sail", top=top, ch=.3, ln=.6); b = Face(f.P(Ln, 0, -t)[:2], f.P(0, 0, -t)[:2]); o2 = [(Ln - op[0][1], Ln - op[0][0], *op[0][2:])]; stones(p, b, 0, Ln, g, Z(9.95), o2, zg=g + .3, key="sailb", top=lambda s: top(Ln - s), ch=.6, ln=1.2)
    a, c, z0, z1 = op[0]; fbox(p, "civ_coping", f, a - .08, c + .08, z0 - .1, z0, -t - .03, .03, "FKLRTB"); fbox(p, "civ_coping", f, a - .08, c + .08, z1, z1 + .1, -t - .03, .03, "FKLRTB"); [fbox(p, "civ_coping", f, x - .04, x + .04, z0, z1, -t - .03, .03, "FKLR") for x in (a - .04, c + .04)]
    for s, F1 in ((0, Face(f.P(0, 0, -t)[:2], f.P(0, 0)[:2])), (Ln, Face(f.P(Ln, 0)[:2], f.P(Ln, 0, -t)[:2]))): stones(p, F1, 0, t, g, top(s), zg=g + .3, key=f"saile{s:.0f}")
    n = 14; B_ = Batch(p, "civ_coping"); w = (1, 1, 1, 1)
    for i in range(n):
        s0, s1 = lerp(-.04, Ln + .04, i / n), lerp(-.04, Ln + .04, (i + 1) / n); a_, b_ = top(s0), top(s1); P = lambda s, z, d: f.P(s, z, d); B_.add([P(s0, a_ + .1, .05), P(s1, b_ + .1, .05), P(s1, b_ + .1, -t - .05), P(s0, a_ + .1, -t - .05)], [(s0, 0), (s1, 0), (s1, .5), (s0, .5)], [w] * 4); B_.add([P(s0, a_ - .02, .05), P(s1, b_ - .02, .05), P(s1, b_ + .1, .05), P(s0, a_ + .1, .05)], [(s0, 0), (s1, 0), (s1, .1), (s0, .1)], [(.8, .8, .8, .8)] * 2 + [w] * 2); B_.add([P(s1, b_ - .02, -t - .05), P(s0, a_ - .02, -t - .05), P(s0, a_ + .1, -t - .05), P(s1, b_ + .1, -t - .05)], [(s0, 0), (s1, 0), (s1, .1), (s0, .1)], [(.8, .8, .8, .8)] * 2 + [w] * 2)
    B_.flush(); [fbox(p, "civ_coping", F1, -.05, t + .05, top(s) - .02, top(s) + .1, 0, .04, "F") for s, F1 in ((0, Face(f.P(0, 0, -t)[:2], f.P(0, 0)[:2])), (Ln, Face(f.P(Ln, 0)[:2], f.P(Ln, 0, -t)[:2])))]
    pbox(ID, [f.xy(0), f.xy(a), f.xy(a, -t), f.xy(0, -t)], g + .1, Z(9.6), "civ_stone", "civ_coping"); pbox(ID, [f.xy(c), f.xy(Ln), f.xy(Ln, -t), f.xy(c, -t)], g + .1, Z(9.6), "civ_stone", "civ_coping"); pbox(ID, [f.xy(a), f.xy(c), f.xy(c, -t), f.xy(a, -t)], g + .1, z0, "civ_stone", "civ_coping")


def yard():
    p = K.part(f"site/{ID}/yard"); path = [L(-2.55, .1), L(-2.75, 8.1), L(-6.0, 8.3)]; t = .3; zt = Z(5.98); r = [offset(path, s * t / 2, False) for s in (1, -1)]
    for q, s in ((r[0], 1), (r[1], -1)):
        for i in range(2):
            a, b = (q[i], q[i + 1]) if s > 0 else (q[i + 1], q[i]); f = Face(a, b); g = fg(f); stones(p, f, 0, f.L, g - .3, zt, zg=g, key=f"afw{s}{i}", ch=.3, ln=.6)
    for i, k in ((0, 0), (2, 1)): a, b = (r[1][i], r[0][i]) if k == 0 else (r[0][i], r[1][i]); f = Face(a, b); g = fg(f); stones(p, f, 0, f.L, g - .3, zt, zg=g, key=f"afe{i}", ch=.3)
    sweep(p, "civ_coping", path, [(t / 2 + .05, 0), (t / 2 + .05, .1), (-t / 2 - .05, .1), (-t / 2 - .05, 0)], False, z=zt)
    for a, b in zip(path, path[1:]): f = Face(a, b); r_ = [f.xy(0, t / 2), f.xy(0, -t / 2), f.xy(f.L, -t / 2), f.xy(f.L, t / 2)]; pbox(ID, r_, fg(f) - .2, zt + .1, "civ_stone", "civ_coping")
    c = L(18.75, 6.9); z = gm.top_z(*c); container(p, *c, z, (2.5, 2.0, 2.3), L.rot, "civ_graphite"); c = L(18.5, 9.7); box_on(p, "civ_white", *c, feet(*c), (1.0, .7, 1.2 + gm.top_z(*c) - feet(*c)), L.rot, .02, "xXyYZ")


def build(): garage(); main_block(); roofs(); sail(); yard()
