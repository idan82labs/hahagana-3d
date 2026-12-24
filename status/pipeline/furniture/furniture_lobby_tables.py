"""Lobby tables: nested round travertine tables (p11), brass side table with jar (p11), stone side table with lobed base and books (p12), architecture book."""
from furniture_lobby_lib import *


def disc_table(D, H, slab, base_d, L, foot=.012):
    """thick stone disc on a stone drum, eased edges, shadow gap at the floor"""
    seg = (72, 32, 14)[L]; e = .006; R, rb = D / 2, base_d / 2
    if L == 2: return [lathe([(0, H - slab), (R, H - slab), (R, H), (0, H)], seg, "travertine"), lathe([(rb, 0), (rb, H - slab)], 10, "travertine")]
    s = 3 if L == 0 else 1
    top = lathe(np.concatenate([[(rb - .02, H - slab)], fillet([(R * .8, H - slab), (R, H - slab), (R, H), (R * .8, H)], [0, e * .7, e, 0], s), [(R * .4, H), (0, H)]]), seg, "travertine", sa=40)
    drum = lathe(fillet([(rb - .03, foot), (rb, foot), (rb, H - slab)], [0, .005, 0], s), (56, 28, 0)[L], "travertine", sa=40).uvs(1, (.37, .21)); pad = lathe([(rb - .025, 0), (rb - .025, foot + .002)], (32, 16)[L], "rubber_black")
    return [top, drum, pad]


def table_l():
    make("lobby_table_l", lambda L: disc_table(1.35, .40, .115, .72, L), note="nests over lobby_table_s: underside of the top z=0.285, small top 0.28; put the small one 0.78 m from the centre, overlap 0.3 m")


def table_s():
    def b(L): return group(disc_table(.80, .28, .105, .54, L), lambda p: p.uvs(1, (.61, .43)))
    make("lobby_table_s", b, note="slides 0.3 m under the top of lobby_table_l")


def side_brass():
    def b(L):
        g, seg = "gold_brushed", (56, 28, 14)[L]; R = .225; o = []
        o.append(lathe([(R - .004, .5), (R - .004, .52), (0, .52)] if L == 2 else np.concatenate([fillet([(R - .012, .504), (R - .003, .504), (R - .003, .5195), (R * .7, .5195)], [0, 0, .002, 0], 2), [(0, .5195)]]), seg, "travertine", sa=40).uvs(1, (.13, .77)))
        if L == 2: return o + [lathe([(0, .499), (R, .499), (R, .515), (R - .004, .515)], seg, g), lathe([(.012, .01), (.012, .5)], 6, g), lathe([(.15, 0), (.15, .012), (0, .012)], 12, g), lathe([(.045, .52), (.045, .575), (0, .58)], 8, g).move(-.05, .03)]
        o.append(lathe(fillet([(0, .496), (R - .02, .496), (R, .502), (R, .5165), (R - .003, .5165), (R - .003, .508)], [0, .01, .0015, .001, 0, 0], (3, 1)[L]), seg, g, sa=40))            # brass tray that holds the stone
        o.append(lathe(fillet([(.03, .492), (.034, .4965)], 0), 24, g)) if 0 else None
        o.append(lathe(fillet([(.013, .010), (.013, .47), (.022, .488), (.05, .4965)], [0, .02, .02, 0], (4, 1)[L]), (20, 10)[L], g, sa=50))                                         # stem with flange
        o.append(lathe(np.concatenate([fillet([(.148, .0), (.150, .003), (.150, .0095), (.146, .0125), (.05, .0135), (.022, .0145), (.0135, .024), (.013, .04)], [0, 0, .001, .001, .004, .006, .006, 0], (2, 1)[L])]), seg, g, sa=30))   # weighted base
        # jar with lid and knob (p11)
        J = [(0, 0), (.044, 0), (.0465, .003), (.0465, .036), (.0465, .0375)]; jar = lathe(fillet(J, [0, .0015, .002, 0, 0], 2), (32, 16)[L], g, sa=30); lid = lathe(fillet([(.0445, .0375), (.0445, .0385), (.0485, .0385), (.0485, .0445), (.030, .0535), (.007, .0565), (.0045, .062), (.0085, .0685), (.0065, .0745), (0, .076)], [0, 0, .001, .002, .01, .003, .002, .003, .003, 0], (3, 1)[L]), (32, 16)[L], g, sa=40)
        o += [q.move(-.055, .035, .5195) for q in (jar, lid)]; return o
    make("lobby_side_brass", b, note="brass jar on the stone top is part of the model")


def book(w, d, h, cover, pages="paper", L=0, cu=None, spine=-1, key="b"):
    """hard-cover book lying flat, spine at -x (spine=-1) ; cover colour as tint"""
    t = .0028; o = []
    if L == 2: return [cbox((0, 0, 0), (w, d, h), "lobby_prop_matte", 0).tint(cover)]
    o.append(cbox((.004, 0, t), (w - .012, d - .008, h - 2 * t), pages, .001 if L == 0 else 0))
    sec = fillet([(w / 2, h), (-w / 2 + .004, h), (-w / 2 - .001, h * .5), (-w / 2 + .004, 0), (w / 2, 0), (w / 2, t), (-w / 2 + .0065, t), (-w / 2 + .003, h * .5), (-w / 2 + .0065, h - t), (w / 2, h - t)], [.0006, .004, .012, .004, .0006, .0006, .002, .01, .002, .0006], (2, 1)[L], True)
    c = prism(Polygon(sec), [(0, -d / 2), (0, d / 2)], "lobby_prop_matte", "lobby_prop_matte", "lobby_prop_matte", sa=40); c = merge([c]); c.xf(np.array([[1, 0, 0], [0, 0, -1], [0, 1, 0]], float)); uv_box(c); o.append(c.tint(cover)); return o


def leaves(w, d, z0, z1, key, mat="paper"):
    """cut edges of a bound block (spine at +x): signatures that stand some tenths of a millimetre in or out, a dark line between them"""
    g = rng(key); z = np.r_[0, np.cumsum(g.uniform(.9, 1.7, max(3, int((z1 - z0) / .0014))))]; z = z0 + (z1 - z0) * z / z[-1]; S, C = [], []
    for a, b in zip(z, z[1:]): o, c = g.uniform(-.0004, 0), g.uniform(.90, 1); S += [(o, a + .00010), (o, b - .00010), (-.0010, b)]; C += [c, c, .30]
    S, C = S[:-1], C[:-1]; P = [(w / 2, d / 2, 0, 1), (-w / 2, d / 2, -1, 1), (-w / 2, -d / 2, -1, -1), (w / 2, -d / 2, 0, -1)]; X = np.array([[(x + nx * s, y + ny * s, h) for s, h in S] for x, y, nx, ny in P])
    return grid(X, mat, sa=20, C=np.repeat(np.tile(np.array(C)[None, :, None], (4, 1, 1)), 3, 2))


def side_stone():
    def b(L):
        o = []; seg = (64, 32, 14)[L]; R = .225
        o.append(lathe([(0, .465), (R, .465), (R, .5), (0, .5)] if L == 2 else np.concatenate([[(.1, .468)], fillet([(R * .85, .468), (R - .004, .470), (R, .478), (R, .494), (R - .006, .5), (R * .8, .5)], [0, .006, .004, .004, .008, 0], (3, 1)[L]), [(0, .5)]]), seg, "travertine", sa=50))
        # lobed barrel: r(theta) = superposed 5 lobes with sharp creases, swelling in the middle
        nu, nv = ((80, 40, 10)[L], (13, 7, 3)[L]); nl = 5; th = np.linspace(0, TAU, nu, endpoint=False); z = np.linspace(0, 1, nv); z = .5 - .5 * np.cos(z * math.pi) if L == 0 else z
        lob = np.abs(np.cos(th * nl / 2)) ** .55 if L < 2 else np.ones(nu); prof = .118 + .036 * np.sin(math.pi * np.clip(z * .94 + .03, 0, 1)) ** .8; r = prof[None] * (1 - .17 * (1 - lob[:, None]) * (.55 + .45 * np.sin(math.pi * z)[None]))
        X = np.stack([r * np.cos(th)[:, None], r * np.sin(th)[:, None], np.broadcast_to(.008 + z * .462, r.shape)], -1); o.append(grid(X, "travertine", cu=True, sa=65, U=seglen(np.c_[.145 * np.cos(th), .145 * np.sin(th)], True)).uvs(1, (.29, .53)))
        if L < 2: o.append(lathe([(.1, 0), (.1, .012)], 24, "rubber_black"))
        o += group(book(.225, .30, .036, "#2f4a63", L=L), lambda p: p.rz(97).move(.01, .015, .5)); o += group(book(.205, .275, .030, "#26282b", L=L), lambda p: p.rz(80).move(.005, .01, .536)); return o
    make("lobby_side_stone", b, note="two books on top are part of the model")


def table_set():
    """what lies on the large table on p11: architecture magazine, round white vase with olive shoots"""
    from furniture_lobby_textures import uv as reg; from furniture_lobby_plants import olive_shoot
    def b(L):
        o = []; w, d, h = .230, .305, .017; m = []; t = .0004 if L == 0 else .0009; P = "lobby_print"                              # soft cover: pages between two printed sheets, glued square spine
        def face(z, name, up):
            u0, v0, u1, v1 = reg(name, 3); q = quad((w / 2, d / 2, z), (-w / 2, d / 2, z), (-w / 2, -d / 2, z), (w / 2, -d / 2, z), P, uv=[(u0, v0), (u1, v0), (u1, v1), (u0, v1)]); return q if up else q.flip()
        if L < 2: m += [leaves(w - .0006, d - .0006, t, h - t, "mag") if L == 0 else cbox((-.0012, 0, t), (w - .0034, d - .003, h - 2 * t), "paper", 0, faces="xyY"), cbox((0, 0, 0), (w, d, t), "lobby_prop_gloss", 0, faces="xyYz").tint("#e9e6df"), cbox((0, 0, h - t), (w, d, t), "lobby_prop_gloss", 0, faces="xyY").tint("#f4f3ef"), cbox((w / 2 - t / 2, 0, 0), (t, d, h), "lobby_prop_gloss", 0, faces="XyY").tint("#f4f3ef"), face(h + .0001, "mag", True)]
        else: m += [cbox((0, 0, 0), (w, d, h - .0002), "paper", 0, faces="xXyY"), face(h, "mag", True)]
        o += group(m, lambda p: p.rz(-24).move(.27, .10))
        R = .152; k = spline([(.078, .0), (.128, .036), (R, .108), (.126, .180), (.062, .215), (.0365, .228), (.0375, .243)], (21, 11, 5)[L]); vx, vy = -.10, -.10    # 0.30 m wide, as on the brochure table
        v = lathe(np.concatenate([[(.072, .0015)], k, [(.0330, .2436), (.0285, .226), (.0285, .120)]]) if L == 0 else np.concatenate([k, [(0, .236)]]), (48, 24, 10)[L], "ceramic_matte", sa=70); v.C = np.ones((len(v.P), 3)); o.append(v.move(vx, vy))
        q = lambda *p: [(vx + x, vy + y, z) for x, y, z in p]                                              # two olive shoots, the taller one forked
        o += olive_shoot(q((-.016, .006, .125), (.012, -.002, .245), (.050, -.012, .34), (.078, -.030, .45), (.120, -.036, .555)), "s1", L, 9, t0=.40)
        o += olive_shoot(q((.022, -.004, .272), (.085, .022, .325), (.155, .045, .355), (.232, .060, .385)), "s2", L, 7, ll=.052, t0=.24, r=.0013)
        o += olive_shoot(q((.016, -.008, .125), (-.010, .004, .245), (-.045, .030, .315), (-.095, .046, .375), (-.150, .050, .430)), "s3", L, 8, t0=.53)
        return o
    make("lobby_table_set", b, mount="table", ao_dist=.12, note="extra: magazine and vase of brochure p11, origin on the table top; stands on lobby_table_l (z=0.40)", extra=dict(name_en="Magazine and vase with olive branch", name_he="מגזין ואגרטל עם ענף זית"))


if __name__ == "__main__": run({"lobby_table_set": table_set, "lobby_table_l": table_l, "lobby_table_s": table_s, "lobby_side_brass": side_brass, "lobby_side_stone": side_stone})
