"""Wall and floor pieces: display, whiteboard, acoustic panel, slatted panel (extra), rugs, credenza.

    python3 status/pipeline/furniture/furniture_meet_wall.py [ids]

Wall-mounted pieces: footprint centred on the origin, the wall plane is y = -depth/2, front = +y.
"""
from furniture_meet_kit import *


def vslab(name, outline, y0, y1, material, ch=.0015, seg=1, grain="x", angle=50, edge=None, bottom=True, prof=None):
    """board standing in the x-z plane: outline = (x, z) points; front face at y1"""
    pr = prof or [(ch, 0), (0, ch), (0, y1 - y0 - ch), (ch, y1 - y0)] if ch else [(0, 0), (0, y1 - y0)]
    o = slab(name, outline, pr, material, edge, grain, angle, bottom=bottom); return stand(o, y0)


def stand(o, y0=0.):
    """x, y, z -> x, z(up), y(front): rotates a flat board so that its top faces +y without mirroring it"""
    N = corner_normals(o) if o.data.has_custom_normals else None; m = Matrix(((-1, 0, 0, 0), (0, 0, 1, y0), (0, 1, 0, 0), (0, 0, 0, 1))); o.data.transform(m)
    if N is not None: o.data.normals_split_custom_set((N @ np.array(m.to_3x3().transposed())).tolist())
    return o


# ================================================================= display
@asset("tv_wall", mount="wall", wall_y=-.030, note="75 inch display with a conference bar below, on a slim wall mount; wall plane y = -0.03, screen centre z = 1.5, faces +y")
def tv_wall(L):
    w, h, zc, y0, y1 = 1.650, .945, 1.500, -.030, .030; objs = []; r = .006
    if L == 2:
        return [box("tv", (0, .0055, zc - h / 2), (w, .043, h), "metal_black", 0), mesh("scr", [(w / 2 - .01, .0305, zc - h / 2 + .014), (-w / 2 + .01, .0305, zc - h / 2 + .014), (-w / 2 + .01, .0305, zc + h / 2 - .01), (w / 2 - .01, .0305, zc + h / 2 - .01)], [(0, 1, 2, 3)], "screen_off", angle=30), box("bar", (0, -.002, zc - h / 2 - .085), (.62, .055, .060), "plastic_black", 0)]
    n = (4, 1)[L]; rim = rrect(w, h, r, n, 0, zc); zb = zc - h / 2
    # housing: slim front ring in dark bronze, body stepped back
    objs.append(vslab("housing", rrect(w, h, r, n, 0, zc), .0020, .0255, "metal_black", .0012 if L == 0 else 0)); objs.append(vslab("body", rrect(w * .62, h * .62, .02, n, 0, zc - .04), -.0200, .0025, "plastic_black", .004 if L == 0 else 0))
    # bezel: four mitred bars, screen glass set 1.2 mm back
    b, bb = .0075, .0130; outer, inner = rrect(w, h, r, n, 0, zc), rrect(w - 2 * b, h - b - bb, .0015, n, 0, zc + (bb - b) / 2); m = len(outer)
    rows = [np.c_[outer[:, 0], np.full(m, .0252), outer[:, 1]], np.c_[outer[:, 0], np.full(m, .0292), outer[:, 1]], np.c_[outer[:, 0] * (1 - .0010 / (w / 2)), np.full(m, .0300), zc + (outer[:, 1] - zc) * (1 - .0010 / (h / 2))], np.c_[inner[:, 0], np.full(m, .0300), inner[:, 1]], np.c_[inner[:, 0], np.full(m, .0282), inner[:, 1]]]
    objs.append(grid("bezel", np.array(rows).transpose(1, 0, 2), "metal_black", close_u=True, angle=40, flip=True))
    q = inner; objs.append(mesh("screen", np.c_[q[:, 0], np.full(m, .0284), q[:, 1]], [list(range(m))[::-1]], "screen_off", np.c_[-q[:, 0], q[:, 1]], 30))
    objs.append(bar("mount", (0, -.0245, zc - .20), (.70, .0110, .40), "metal_black", 0)); objs.append(bar("led", (w / 2 - .09, .0296, zb + .0045), (.018, .0010, .0024), "plastic_grey", 0)) if L == 0 else None
    # conference bar: camera, microphones, speaker mesh
    zq = zb - .092; bw, bh = .640, .062
    body = rrect(bw, bh, .029, (8, 3)[L], 0, zq + bh / 2); objs.append(vslab("soundbar", body, -.0290, .0270, "plastic_black", .004 if L == 0 else .002, angle=50))
    if L == 0:
        objs.append(vslab("barmesh", rrect(bw - .010, bh - .010, .024, 8, 0, zq + bh / 2), .0262, .0284, "mesh_black", 0))
        for x, rr, mt in ((0, .0225, "metal_black"),): objs.append(ydisc("cam", x, zq + bh / 2, .0278, [(rr, 0), (rr, .0022), (rr - .003, .0036), (rr - .0060, .0030), (rr - .0070, .0010)], mt, 28)); objs.append(ydisc("lens", x, zq + bh / 2, .0284, [(.0150, 0), (.0150, .0004), (.0120, .0016), (.0060, .0026)], "screen_off", 24))
        objs.append(ydisc("status", .052, zq + bh / 2, .0282, [(.0022, 0), (.0022, .0006)], "plastic_grey", 10)); objs.append(bar("barmount", (0, -.0270, zq + .012), (.20, .006, .19), "metal_black", 0))
    return objs


def ydisc(name, x, z, y, prof, material, seg):
    """small turned part facing +y; prof = (radius, height in front of y)"""
    o = lathe(name, prof, material, seg, 40); o.data.transform(Matrix(((1, 0, 0, x), (0, 0, 1, y), (0, -1, 0, z), (0, 0, 0, 1)))); return o


# ================================================================= whiteboard
@asset("whiteboard", mount="wall", wall_y=-.025, note="wall plane y = -0.025; bottom edge of the frame at z = 0.90; aluminium frame with rounded corners, pen tray with markers and eraser")
def whiteboard(L):
    w, h, z0, y0, y1 = 1.80, 1.20, .90, -.025, .005; zc = z0 + h / 2; objs = []; f = .016; r = .022
    if L == 2:
        return [box("frame", (0, -.013, z0), (w, .024, h), "alu_silver", 0), mesh("face", [(w / 2 - f, .0015, z0 + f), (-w / 2 + f, .0015, z0 + f), (-w / 2 + f, .0015, z0 + h - f), (w / 2 - f, .0015, z0 + h - f)], [(0, 1, 2, 3)], "whiteboard", angle=30), box("tray", (0, .006, z0 - .012), (.62, .058, .014), "alu_silver", 0)]
    n = (5, 2)[L]; O = rrect(w, h, r, n, 0, zc); I = rrect(w - 2 * f, h - 2 * f, .006, n, 0, zc); m = len(O); k = lambda P, y: np.c_[P[:, 0], np.full(m, y), P[:, 1]]; mid = O * .30 + I * .70; mid2 = O * .82 + I * .18
    rows = [k(O, y0), k(O, .0005), k(mid2, .0046), k(mid, .0050), k(I, .0010), k(I, -.0030)] if L == 0 else [k(O, y0), k(O, .003), k(mid, .005), k(I, -.003)]
    objs.append(grid("frame", np.array(rows).transpose(1, 0, 2), "alu_silver", close_u=True, angle=40, flip=True)); q = rrect(w - 2 * f + .004, h - 2 * f + .004, .006, 1, 0, zc); objs.append(mesh("face", np.c_[q[:, 0], np.full(len(q), -.0024), q[:, 1]], [list(range(len(q)))[::-1]], "whiteboard", np.c_[-q[:, 0], q[:, 1]], 30))
    objs.append(mesh("rear", k(O, y0), [list(range(m))], "alu_silver", angle=30))
    # tray: folded profile, end caps
    tw = .64; sec = np.array([(.0030, .010), (.0300, .0100), (.0315, .0000), (.0335, .0000), (.0560, .0012), (.0620, .0085), (.0635, .0080), (.0580, -.0010), (.0335, -.0022), (.0295, -.0022), (.0030, -.0022)]) if L == 0 else np.array([(.003, .010), (.030, .010), (.032, 0), (.060, .008), (.058, -.002), (.003, -.002)])
    objs.append(sweep("tray", [(-tw / 2, -.004, z0 + .002), (tw / 2, -.004, z0 + .002)], sec * [-1, 1], "alu_silver", up=(0, 0, 1), angle=30))
    if L == 0:
        for sg in (-1, 1): objs.append(bar(f"cap{sg}", (sg * (tw / 2 + .002), .029, z0 - .002), (.005, .064, .016), "plastic_grey", .0015))
        for i, (x, a, mt) in enumerate(((-.215, 2, "plastic_black"), (-.070, -1, "paint_blue"), (.070, 1.5, "door_red"), (.205, -2.5, "steel_painted_green"))):   # markers lying in the tray
            y, z = .0420, z0 + .0115; prof = [(.0062, 0), (.0070, .001), (.0070, .040), (.0074, .0405), (.0074, .088), (.0080, .0885), (.0080, .126), (.0072, .128)]
            for (a0, a1, mm) in ((0, 3, mt), (3, 5, "plastic_white"), (5, 8, mt)):
                p = lathe(f"pen{i}{a0}", prof[a0:a1 + (1 if a1 < 8 else 0)], mm, 12, 50, close_bottom=a0 == 0, close_top=a1 == 8); p.data.transform(Matrix.Translation((x - .064, y, z)) @ Matrix.Rotation(rad(a), 4, "Z") @ Matrix.Rotation(rad(90), 4, "Y")); objs.append(p)
        objs.append(bar("eraser", (.288 - .02, .0405, z0 + .0028), (.066, .032, .0090), "acoustic_felt", .0015)); objs.append(bar("eraserback", (.288 - .02, .0405, z0 + .0119), (.068, .034, .0130), "plastic_grey", .0040, 2))
        for i, (x, z, mt) in enumerate(((-.79, zc + .47, "plastic_black"), (-.745, zc + .475, "paint_blue"), (-.70, zc + .465, "door_red"))): objs.append(ydisc(f"mag{i}", x, z, -.0024, [(.0135, 0), (.0135, .0050), (.0120, .0066), (.0060, .0072)], mt, 20))
    return objs


# ================================================================= acoustic panels
@asset("acoustic_panel", mount="wall", wall_y=-.025, note="PET felt panel, wall plane y = -0.025, stands on the floor line; vertical V-grooves in a 3-field rhythm; tiles side by side")
def acoustic_panel(L):
    """12 mm back board + 24 mm relief: ribs whose width changes across the panel, two horizontal breaks"""
    w, h, y0, y1 = 1.200, 2.400, -.025, .025; objs = [bar("back", (0, y0 + .006, 0), (w, .012, h), "acoustic_felt", .0015 if L == 0 else 0, grain="z")]
    if L == 2: return [box("p", (0, -.003, 0), (w, .044, h), "acoustic_felt", 0)]
    cuts = [0, .62, 1.58, h]; n = 24; g = .0050
    for f in range(3):
        a, b = cuts[f] + (.0 if f == 0 else g / 2), cuts[f + 1] - (.0 if f == 2 else g / 2); ph = (0, 1, 0)[f]
        for i in range(n // 2):
            wide = (i + ph) % 2 == 0; c = -w / 2 + w / (n // 2) * (i + .5); cw = w / (n // 2) - g; dep = .036 if wide else .024; objs.append(vrib(f"rib{f}{i}", c, cw, a, b, y0 + .0115, y0 + .0115 + dep, .0095 if L == 0 else .008, L))
    return objs


def vrib(name, c, w, z0, z1, y0, y1, ch, L, material="acoustic_felt"):
    """felt block with rounded long edges and soft ends"""
    s = [(w / 2, y0), (w / 2, y1 - ch), (w / 2 - ch * .29, y1 - ch * .29), (w / 2 - ch, y1), (-w / 2 + ch, y1), (-w / 2 + ch * .29, y1 - ch * .29), (-w / 2, y1 - ch), (-w / 2, y0)] if L == 0 else [(w / 2, y0), (w / 2, y1 - ch), (w / 2 - ch, y1), (-w / 2 + ch, y1), (-w / 2, y1 - ch), (-w / 2, y0)]
    s = np.array(s); m = len(s); e = .0050 if L == 0 else 0; zs = [z0, z0 + e, z1 - e, z1] if e else [z0, z1]; ins = [e, 0, 0, e] if e else [0, 0]; V = []; lm = arclen(s)
    for z, k in zip(zs, ins): V += [(c + x * (1 - k / (w / 2)), y - (k if y > y0 + 1e-6 else 0), z) for x, y in s]
    F, W = [], []
    for a in range(len(zs) - 1):
        for i in range(m - 1): F.append([a * m + i, a * m + i + 1, (a + 1) * m + i + 1, (a + 1) * m + i]); W += [(lm[i] + c, zs[a]), (lm[i + 1] + c, zs[a]), (lm[i + 1] + c, zs[a + 1]), (lm[i] + c, zs[a + 1])]
    t = (len(zs) - 1) * m; F.append(list(range(m))[::-1]); W += [tuple(s[i]) for i in range(m)][::-1]; F.append([t + i for i in range(m)]); W += [tuple(q) for q in s]
    return weight_normals(mesh(name, V, F, material, np.array(W), 50))      # area weighted: the soft ends must not tint the long faces


@asset("acoustic_slats", group="meet", name_en="Slatted acoustic panel", name_he="פאנל אקוסטי מסרגלי עץ", stretch="w", mount="wall", wall_y=-.025, note="extra asset: oak slats on felt like the lobby wall of the brochure; same size and origin as acoustic_panel")
def acoustic_slats(L):
    w, h, y0 = 1.200, 2.400, -.025; objs = [bar("back", (0, y0 + .005, 0), (w, .010, h), "acoustic_felt", 0, grain="z")]; n = 30; p = w / n
    if L == 2:
        k = 12; p = w / k; return objs + [bar(f"s{i}", (-w / 2 + p * (i + .5), .008, 0), (p * .66, .034, h), "wood_oak", 0, grain="z") for i in range(k)]
    for i in range(n):
        s = bar(f"slat{i}", (-w / 2 + p * (i + .5), .0085, 0), (.0265, .0330, h), "wood_oak", .0016 if L == 0 else 0, grain="z"); objs.append(s)
        if L == 0: k = .90 + .16 * rng("slat", i).random(); set_tint(s, (k, k * .99, k * .97))
    return objs


# ================================================================= rugs
def rug_wave(x, y, seed): return .0012 * fbm(x, y, seed, 2, .9)


@asset("rug_rect", note="low loop rug with a woven border tape; 12 mm thick; scale freely")
def rug_rect(L):
    w, d, t = 2.40, 1.70, .012; b = .030
    if L == 2: return [slab("tape", rrect(w, d, .012, 1), [(0, 0), (.004, .0070)], "fabric_b", angle=40), slab("rug", rrect(w - 2 * b, d - 2 * b, .002, 1), [(0, .006), (0, t)], "rug_beige", angle=40, bottom=False)]
    objs = []; X, Y = w / 2 - b, d / 2 - b; F = [(-X, -.46, -Y, .18, .93), (-X, -.46, .18, Y, 1.03), (-.46, .60, -Y, Y, 1.), (.60, X, -Y, -.30, 1.03), (.60, X, -.30, Y, .88)]      # carved composition: five fields between grooves
    if L == 1: F = [(-X, X, -Y, Y, 1.)]
    for i, (x0, x1, y0, y1, k) in enumerate(F):
        e = (.0035, .010) if L == 0 else (); xs, ys = stations(x0, x1, (.24, .8)[L], e), stations(y0, y1, (.24, .8)[L], e); A, B = np.meshgrid(xs, ys, indexing="ij"); q = np.minimum.reduce([A - x0, x1 - A, B - y0, y1 - B])
        z = t - .0042 * (1 - bull(q, .010)) + rug_wave(A, B, "rug") * sstep(0, .2, q); objs.append(set_tint(grid(f"pile{i}", np.stack([A, B, z], 2), "rug_beige", uv=np.stack([A, B], 2)), (k, k * .995, k * .985)))
    # border tape: rounded, folded around the edge, mitred corners
    P = rrect(w - b, d - b, .0220, (4, 1)[L]); P = resample_keep(P, .22 if L == 0 else .8); q = b / 2; sec = np.array([(q, 0), (q, .0040), (q - .0030, .0088), (q - .0090, .0106), (-q + .0040, .0104), (-q - .0010, .0084), (-q - .0010, 0)]) if L == 0 else np.array([(q, 0), (q, .006), (q - .006, .0106), (-q, .009), (-q, 0)])
    # section x = outward
    N = np.roll(P, -1, 0) - np.roll(P, 1, 0); N = norm(np.stack([N[:, 1], -N[:, 0]], 1)); G = np.array([[(*(P[i] + N[i] * s), z) for s, z in sec] for i in range(len(P))]); per = arclen(P, True); ls = arclen(sec); uv = np.stack([np.repeat(per[:, None], len(sec), 1), np.repeat(ls[None], len(per), 0)], -1)
    objs.append(grid("tape", G, "fabric_b", close_u=True, uv=uv, angle=50)); return objs


def resample_keep(P, step):
    out = []
    for a, b in zip(P, np.roll(P, -1, 0)): k = max(1, int(round(np.linalg.norm(b - a) / step))); out += [a + (b - a) * i / k for i in range(k)]
    return np.array(out)


@asset("rug_round", note="round tufted rug with carved concentric rings; 12 mm thick")
def rug_round(L):
    R, t = 1.100, .012
    if L == 2: return [slab("rug", circle(R, 20), [(0, 0), (.004, t)], "rug_beige", angle=40)]
    n = (72, 30)[L]; rings = (.28, .52, .76, .94); g = .0045; rs = [(R, .0004), (R, .0050), (R - .0030, .0098), (R - .0100, t)] if L == 0 else [(R, .0004), (R - .004, .010), (R - .012, t)]
    for k in rings[::-1]: rs += [(R * k + .010, t), (R * k + .0045, t - .0010), (R * k, t - g), (R * k - .0045, t - .0010), (R * k - .010, t)] if L == 0 else [(R * k, t - .001)]
    rs.append((.10, t)); C = circle(1, n); G = np.array([[(*(C[i] * r), z + (rug_wave(C[i, 0] * r, C[i, 1] * r, "rr") if z > .009 else 0)) for r, z in rs] for i in range(n)]); objs = []; tone = (1., .92, 1.02, .95, 1.03)
    cut = [0] + [k for k, (r, z) in enumerate(rs) if z < t - .003 and z > .006 and r < R * .97] + [len(rs) - 1] if L == 0 else [0, len(rs) - 1]      # one tone per ring, split in the grooves
    for q, (a, b) in enumerate(zip(cut, cut[1:])): g = G[:, a:b + 1]; k = tone[q] if L == 0 else .98; objs.append(set_tint(grid(f"ring{q}", g, "rug_beige", close_u=True, uv=np.concatenate([g[..., :2], g[:1, :, :2]], 0)), (k, k * .995, k * .985)))
    cap = G[:, -1]; c = np.vstack([cap, [[0, 0, t + (rug_wave(np.zeros(1), np.zeros(1), "rr")[0])]]]); objs.append(set_tint(mesh("cap", c, [(i, (i + 1) % n, n) for i in range(n)], "rug_beige", c[:, :2]), (tone[len(cut) - 2],) * 3 if L == 0 else (.98,) * 3)); return objs


# ================================================================= credenza
@asset("credenza", note="sideboard with two tambour sliding doors and an open centre bay; doors face +y; steel sled legs")
def credenza(L):
    w, d, h, zb, t = 1.600, .450, .720, .135, .022; objs = []; y0, y1 = -d / 2, d / 2; wd = "wood_oak"
    if L == 2:
        objs = [bar("c", (0, 0, zb), (w, d, h - zb), wd, 0, grain="z"), box("bay", (0, .003, zb + t), (.34, d, h - zb - 2 * t), "laminate_dark", 0)]; return objs + [box(f"l{s}", (s * .62, 0, 0), (.03, d - .06, zb), "metal_white", 0) for s in (-1, 1)]
    c = .0014 if L == 0 else 0
    objs += [bar("top", (0, 0, h - t), (w, d, t), wd, c, 1, grain="x"), bar("bottom", (0, 0, zb), (w, d, t), wd, c, 1, grain="x")] + [bar(f"side{s}", (s * (w / 2 - t / 2), 0, zb + t), (t, d - .0004, h - zb - 2 * t), wd, c, 1, grain="z") for s in (-1, 1)]
    objs.append(bar("rear", (0, y0 + .010, zb + t), (w - 2 * t, .008, h - zb - 2 * t), wd, 0, grain="x")); zi0, zi1 = zb + t, h - t; bay = .340; dw = (w - 2 * t - bay) / 2
    for s in (-1, 1): objs.append(bar(f"div{s}", (s * (bay / 2 + .009), -.012, zi0), (.018, d - .050, zi1 - zi0), wd, c, 1, grain="z"))
    # open bay: shelf, magazines and a small box
    objs.append(bar("shelf", (0, -.020, zi0 + .245), (bay - .0010, d - .070, .018), wd, c, 1, grain="x"))
    for s in (-1, 1):   # tambour fronts between the carcass and the dividers
        x0 = s * (bay / 2 + .018 + (dw - .018) / 2); fw = dw - .018 - .004; objs.append(bar(f"door{s}", (x0, y1 - .030, zi0 + .003), (fw, .014, zi1 - zi0 - .006), wd, 0, grain="z")); n = 22 if L == 0 else 11; p = fw / n
        rib = [(-.42, 0), (-.40, .55), (-.22, .92), (0, 1), (.22, .92), (.40, .55), (.42, 0)] if L == 0 else [(-.42, 0), (-.2, 1), (.2, 1), (.42, 0)]
        for i in range(n):
            xc = x0 - fw / 2 + p * (i + .5); yb = y1 - .0232; V = [(xc + a * p, yb + b * .0085, z) for z in (zi0 + .004, zi1 - .004) for a, b in rib]; m = len(rib); F = [[k + 1, k, k + m, k + 1 + m] for k in range(m - 1)] + [list(range(m)), list(range(2 * m - 1, m - 1, -1))]; W = [(v[2], v[0]) for f in F for v in (V[q] for q in f)]
            objs.append(mesh(f"r{s}{i}", V, F, wd, np.array(W) + rng("tamb", s, i).uniform(0, 1, 2), 60))
        gx = s * (bay / 2 + .018 + .040); objs.append(bar(f"pull{s}", (gx, y1 - .0132, (zi0 + zi1) / 2 - .080), (.012, .010, .160), "metal_black", .002 if L == 0 else 0))
    if L == 0:
        for i, (hh, ww, dd, mt, a) in enumerate(((.012, .215, .285, "paper", 3), (.010, .210, .280, "paint_accent", -2), (.014, .205, .275, "paper", 1.5))): objs.append(bar(f"mag{i}", (-.030, .035, zi0 + .001 + sum((.012, .010, .014)[:i])), (ww, dd, hh), mt, .0006, rot=a))
        objs.append(bar("box", (.045, .010, zi0 + .2632), (.200, .270, .085), "fabric_b", .003)); objs.append(bar("boxlid", (.045, .010, zi0 + .3484), (.206, .276, .024), "fabric_b", .003)); objs.append(bar("binder", (-.095, .010, zi0 + .2632), (.052, .260, .205 - .020), "laminate_dark", .002)); objs.append(cylinder("port", (.0, y0 + .0145, zi0 + .10), .030, .002, "metal_black", 20, axis="Y"))
    # steel sled legs with cross rail
    for s in (-1, 1):
        x = s * .620; z = np.array([zb + .001, .0135]); P = np.array([(x, y1 - .055, zb - .004), (x, y1 - .055, .0100), (x, y0 + .055, .0100), (x, y0 + .055, zb - .004)]); objs.append(sweep(f"sled{s}", fillet(P, .018, (4, 1)[L]), rrect(.012, .020, .0024, 1) if L == 0 else rrect(.012, .020, .001, 0), "metal_white", start=(1, 0, 0), angle=45)); objs.append(bar(f"plate{s}", (x, 0, zb - .004), (.050, d - .080, .0045), "metal_white", 0))
    return objs


def fillet(P, r, n):
    """round the corners of a 3-D polyline"""
    P = np.asarray(P, float); out = [P[0]]
    for a, b, c in zip(P, P[1:], P[2:]):
        u, v = norm(a - b), norm(c - b); t = r / math.tan(math.acos(float(np.clip(u @ v, -1, 1))) / 2); s, e = b + u * t, b + v * t; out += [(1 - f)**2 * s + 2 * f * (1 - f) * b + f * f * e for f in np.linspace(0, 1, n + 1)]
    return np.array(out + [P[-1]])


if __name__ == "__main__": run()
