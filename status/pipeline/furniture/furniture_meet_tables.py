"""Meeting tables (three lengths of one family), round tables, side/coffee tables and the high table.

    python3 status/pipeline/furniture/furniture_meet_tables.py [ids]

Table tops: laminate or oak board with a slim visible edge and a wide under-bevel; oak grain runs along x.
table_meeting_s / table_meeting / table_meeting_l cover 1.7-2.3 / 2.3-3.3 / 3.3-4.8 m, so the runtime never stretches one mesh by more than about 20 %.
"""
from furniture_meet_kit import *


def edge_profile(z1, th, under, face, L, r=.0022):
    """(inset, z) bottom -> top: under-bevel, vertical face, softened arris"""
    z0 = z1 - th; zf = z1 - face
    if L == 0: return [(under, z0), (.0012, zf - .0008), (0, zf + .0008), (0, z1 - r), (r * .3, z1 - r * .3), (r, z1)]
    if L == 1: return [(under, z0), (0, zf), (0, z1 - .0015), (.0015, z1)]
    return [(under, z0), (0, z1)]


def seg_ring(w, d, r, n, x0, x1, ins, z):
    """one segment x0..x1 of a rounded-rectangle table top; edges that lie on a joint are not inset"""
    hx, hy = w / 2, d / 2; out = []
    for k, (sx, sy) in enumerate(((1, 1), (-1, 1), (-1, -1), (1, -1))):
        end = (sx > 0 and abs(x1 - hx) < 1e-6) or (sx < 0 and abs(x0 + hx) < 1e-6)
        if end:
            rr = max(r - ins, .001)
            for a in np.linspace(k * math.pi / 2, (k + 1) * math.pi / 2, n + 1): out.append((sx * (hx - ins - rr) + rr * math.cos(a), sy * (hy - ins - rr) + rr * math.sin(a), z))
        else: out.append(((x1 if sx > 0 else x0), sy * (hy - ins), z))
    return np.array(out)


def table_top(w, d, z1, L, joints=(), material="wood_oak", r=.055, th=.026, under=.022, face=.010, edge=None):
    n = (8, 3, 1)[L]; g = .0009 if L == 0 else 0; xs = [-w / 2, *(joints if L == 0 else ()), w / 2]; objs = []; pr = edge_profile(z1, th, under, face, L)
    for k, (a, b) in enumerate(zip(xs, xs[1:])):
        x0, x1 = a + (g if k else 0), b - (g if k < len(xs) - 2 else 0); objs.append(slab_rings(f"top{k}", [seg_ring(w, d, r, n, x0, x1, i, z) for i, z in pr], material, edge, angle=46))
    return objs


def cable_box(x, z1, L, k=0, y=0.):
    """flush power/data unit: frame, two brushed flaps, brush slit; module below the board"""
    if L == 2: return []
    w, d = .330, .132; objs = [slab(f"cbframe{k}", rrect(w, d, .010, (4, 1)[L], x, y), [(0, z1 - .001), (0, z1 + .0013), (.0012, z1 + .0024)] if L == 0 else [(0, z1 - .001), (0, z1 + .0024)], "alu_dark", angle=50, bottom=False)]
    if L == 0:
        for sg in (-1, 1): objs.append(slab(f"flap{k}{sg}", rrect(w - .024, .0475, .004, 2, x, y + sg * .0305), [(0, z1 + .0020), (0, z1 + .0035), (.0010, z1 + .0043)], "alu_silver", angle=50, bottom=False))
        objs.append(bar(f"brush{k}", (x, y, z1 + .0005), (w - .030, .0100, .0030), "plastic_black", 0)); objs.append(bar(f"notch{k}", (x, y + .0100, z1 + .0032), (.046, .0070, .0023), "metal_black", 0))
    objs.append(bar(f"module{k}", (x, y, z1 - .090), (w - .030, d - .022, .066), "alu_dark", .002 if L == 0 else 0)); return objs


def frame_leg(x, L, top_w, foot_w, z1, sec=(.052, .026), z0=.009, r=.030, name="leg", lean=0., material="metal_white"):
    """closed trapezoid frame of flat steel tube in the y-z plane at x; foot plates below"""
    if L == 2: z0 = 0.
    zt, zb = z1 - sec[1] / 2, z0 + sec[1] / 2; q = [(foot_w / 2 - sec[1] / 2, zb), (top_w / 2 - sec[1] / 2, zt), (-top_w / 2 + sec[1] / 2, zt), (-foot_w / 2 + sec[1] / 2, zb)]; P = []
    for i in range(4):
        a, b, c = (np.array(q[(i + k) % 4]) for k in (-1, 0, 1)); u, v = norm(a - b), norm(c - b); t = r / math.tan(math.acos(float(u @ v)) / 2); s, e = b + u * t, b + v * t
        if L == 2: P.append(b); continue
        m = (6, 2)[L]; w = [((1 - f)**2 * s + 2 * f * (1 - f) * b + f * f * e) for f in np.linspace(0, 1, m + 1)]; P += w
        if L == 0: n2 = np.array(q[(i + 2) % 4]); un = norm(b - c); e2 = c + un * t; P += [e + (e2 - e) * f for f in (.12, .5, .88)]
    P = np.array(P); P3 = np.c_[x + lean * (P[:, 1] - zb) / (zt - zb), P]; S = rrect(sec[0], sec[1], .0040, 1) if L == 0 else rrect(sec[0], sec[1], .0001, 0)[:4]
    if L: S = np.array([(1, 1), (-1, 1), (-1, -1), (1, -1)]) * np.array(sec) / 2
    objs = [sweep(name, P3, S, material, start=(1, 0, 0), closed=True, angle=40)]
    if L == 2: V = verts(objs[0]); V[:, 2] -= (V[:, 2] < zb) * V[:, 2].min(); set_verts(objs[0], V)      # mitred bar down to the floor
    if L == 0:
        for sg in (-1, 1): objs += [lathe(f"{name}foot{sg}", [(.0150, 0), (.0165, .0015), (.0165, .0065), (.0060, .0080), (.0060, .0100)], "plastic_black", 14, 50, (x, sg * (foot_w / 2 - .060), 0), close_top=False)]
    elif L == 1:
        for sg in (-1, 1): objs.append(bar(f"{name}foot{sg}", (x, sg * (foot_w / 2 - .060), 0), (.030, .030, .0100), "plastic_black", 0))
    return objs


def cable_spine(x, y, z1, L):
    """segmented cable riser from the floor to the tray"""
    if L == 2: return []
    objs = [lathe("spinebase", [(.055, 0), (.055, .006), (.050, .009), (.020, .010)], "plastic_black", (20, 8)[L], 40, (x, y, 0))]
    if L == 0:
        n = 15; h = (z1 - .010) / n
        for i in range(n): objs.append(bar(f"link{i}", (x, y, .010 + i * h), (.034, .058, h * .74), "plastic_black", 0))
        objs.append(bar("core", (x, y, .008), (.020, .044, z1 - .008), "plastic_black", 0))
    else: objs.append(bar("core", (x, y, .008), (.030, .052, z1 - .008), "plastic_black", 0))
    return objs


def meeting_table(w, d, L, legs, joints, boxes, foot, top=None):
    z1 = .740; th = .026; zu = z1 - th; objs = table_top(w, d, z1, L, joints); sec = (.056, .028)
    for i, x in enumerate(legs): objs += frame_leg(x, L, foot - .13, foot, zu - .0405, sec, name=f"leg{i}", lean=(0 if abs(x) < .01 else math.copysign(.012, x)))
    lx = max(legs) + .036
    for sg in (-1, 1): objs.append(bar(f"beam{sg}", (0, sg * (foot * .5 - .215), zu - .040), (2 * lx, .050, .040), "metal_white", (.003, 0, 0)[L]))          # rails under the board
    if L == 0:
        for i, x in enumerate(legs):
            for sg in (-1, 1): objs.append(bar(f"pad{i}{sg}", (x, sg * (foot * .5 - .115), zu - .012), (.070, .110, .012), "metal_white", .0015))              # mounting plates
    objs += [o for i, x in enumerate(boxes) for o in cable_box(x, z1, L, i)]
    if L == 0: objs += [bar(f"joint{i}", (x, 0, z1 - .020), (.012, d - .060, .0165), "plastic_black", 0) for i, x in enumerate(joints)]          # tongue in the joint, keeps light from leaking through
    if L < 2:   # folded cable tray between the frames
        ln = max(.5, 2 * max(legs) - .36); sec_ = [(-.085, .055), (-.070, .055), (-.055, 0), (.055, 0), (.070, .055), (.085, .055), (.085, .0565), (.069, .0565), (.054, .0015), (-.054, .0015), (-.069, .0565), (-.085, .0565)]
        objs.append(sweep("tray", [(-ln / 2, 0, zu - .118), (ln / 2, 0, zu - .118)], [(-x, z) for x, z in sec_][::-1], "metal_white", up=(0, 0, 1), angle=30)); objs += cable_spine(0. if len(legs) == 2 else .36, 0, zu - .112, L)
        if L == 0:      # tray hangers, clear of the power modules
            hx = next(x for x in np.arange(ln / 2 - .08, 0, -.02) if all(abs(abs(b) - x) > .18 for b in boxes)); objs += [bar(f"hang{sg}", (sg * hx, 0, zu - .064), (.030, .215, .064), "metal_white", 0) for sg in (-1, 1)]
    return objs


@asset("table_meeting", variants={"table_meeting_s": [1.7, 2.3], "table_meeting": [2.3, 3.3], "table_meeting_l": [3.3, 4.8]}, note="8-10 seats; oak top in two halves, two flush power units, steel frame legs 0.45 m in from the ends; pick the variant whose width range contains the wanted width, then scale")
def table_meeting(L): return meeting_table(2.8, 1.1, L, (-.94, .94), (0.,), (-.62, .62), .80)


@asset("table_meeting_s", name_en="Meeting table, short", name_he="שולחן ישיבות קצר", stretch="wd", note="short version of table_meeting (4-6 seats) for widths 1.7-2.3 m")
def table_meeting_s(L): return meeting_table(2.0, 1.0, L, (-.60, .60), (), (0.,), .72)


@asset("table_meeting_l", name_en="Meeting table, long", name_he="שולחן ישיבות ארוך", stretch="wd", note="long version of table_meeting (12-14 seats) for widths 3.3-4.8 m; top in three parts, three frames")
def table_meeting_l(L): return meeting_table(4.0, 1.2, L, (-1.52, 0., 1.52), (-.68, .68), (-1.24, 0., 1.24), .86)


# ================================================================= round tables
@asset("table_round_120", note="4-6 seats; laminate top with oak lipping on a tulip column")
def table_round_120(L):
    n = (64, 28, 12)[L]; z1 = .740; objs = [slab("top", circle(.600, n), edge_profile(z1, .025, .026, .009, L), "laminate_white", "wood_oak", angle=46)]
    pr = [(.300, 0), (.3040, .0015), (.3050, .0040), (.3030, .0068), (.2900, .0092), (.2400, .0135), (.1700, .0200), (.1050, .0340), (.0660, .0600), (.0470, .1050), (.0410, .1700), (.0390, .2700), (.0385, .4200), (.0395, .5600), (.0440, .6350), (.0560, .6780), (.0800, .7010), (.1050, .7060)] if L == 0 else \
         [(.3040, 0), (.3040, .0065), (.2000, .0170), (.0800, .0480), (.0430, .1400), (.0385, .4200), (.0440, .6350), (.1050, .7060)] if L == 1 else [(.3040, 0), (.3000, .010), (.0420, .100), (.0400, .7100)]
    objs.append(lathe("tulip", pr, "metal_white", (44, 20, 8)[L], 50, close_top=False))
    if L < 2:   # cast spider that carries the board
        for k in range(4):
            a = rad(45 + 90 * k); c, s = math.cos(a), math.sin(a); objs.append(sweep(f"arm{k}", [(.03 * c, .03 * s, .7070), (.38 * c, .38 * s, .7110)], rrect(.040, .014, .003, 1 if L == 0 else 0)[:8 if L == 0 else 4], "metal_white", up=(0, 0, 1), scale=[1, .7], angle=40))
    return objs


@asset("table_round_150", note="8 seats; laminate top with oak lipping on a fluted oak drum, power grommet in the centre")
def table_round_150(L):
    n = (76, 32, 14)[L]; z1 = .740; objs = [slab("top", circle(.750, n), edge_profile(z1, .028, .030, .010, L), "laminate_white", "wood_oak", angle=46)]; N = 34; R = .285; dep = .0085
    if L == 0:
        k = np.arange(N * 6); a = 2 * math.pi * k / (N * 6); f = (k % 6) / 6; r = R - dep + dep * np.array([0, .55, .93, 1., .93, .55])[k % 6]
    elif L == 1: k = np.arange(N * 2); a = 2 * math.pi * k / (N * 2); r = R - dep * .85 * (k % 2)
    else: k = np.arange(12); a = 2 * math.pi * k / 12; r = np.full(12, R - .003)
    C = np.stack([r * np.cos(a), r * np.sin(a)], 1); zs = [.042, .20, .55, .700] if L == 0 else [.042, .700]; G = np.array([np.c_[C, np.full(len(C), z)] for z in zs]).transpose(1, 0, 2); per = arclen(np.stack([R * np.cos(a), R * np.sin(a)], 1), True)
    uv = np.stack([np.repeat(np.array(zs)[None], len(C) + 1, 0), np.repeat(per[:, None], len(zs), 1)], -1); objs.append(grid("drum", G, "wood_oak", close_u=True, uv=uv, angle=50 if L else 38))
    objs.append(lathe("plinth", [(.262, 0), (.262, .042)], "metal_black", (36, 18, 10)[L], close_top=False)); objs.append(lathe("collar", [(.300, .0415), (.300, .0460)], "metal_black", (36, 18, 10)[L], 50)) if L == 0 else None
    if L: objs.append(mesh("drumbase", G[:, 0], [list(range(len(G)))[::-1]], "wood_oak", G[:, 0, :2], 30))
    objs.append(lathe("head", [(.286, .698), (.286, .7125)], "metal_black", (36, 18, 10)[L], 50, close_top=False)) if L < 2 else None
    if L < 2: objs += grommet(0, 0, z1, L)
    return objs


def grommet(x, y, z1, L, r=.040, name="grommet"):
    if L: return [lathe(name, [(r, z1 - .001), (r, z1 + .003)], "alu_dark", 12, 50, (x, y, 0), close_bottom=False)]
    return [lathe(name, [(r, z1 - .001), (r, z1 + .0016), (r - .0014, z1 + .0030), (r - .006, z1 + .0034), (r - .0066, z1 + .0022), (r - .0072, z1 + .0022), (r - .0078, z1 + .0032)], "alu_dark", 28, 40, (x, y, 0), close_bottom=False), bar(name + "slot", (x, y - r * .30, z1 + .0030), (r * .9, .007, .0010), "plastic_black", 0)]


@asset("side_table_round", note="oak tray top on a bent-steel tripod")
def side_table_round(L):
    z1 = .450; R = .300; lip = .010
    pr = [(.262, z1 - .034), (.288, z1 - .028), (.2985, z1 - .014), (.3000, z1 - .004), (.2992, z1 - .0008), (.2972, z1), (.2948, z1 - .0010), (.2925, z1 - .0050), (.2880, z1 - .0095), (.2800, z1 - lip)] if L == 0 else [(.262, z1 - .034), (.2985, z1 - .012), (.2990, z1), (.2940, z1), (.2850, z1 - lip)] if L == 1 else [(.262, z1 - .034), (.300, z1)]
    n = (64, 28, 12)[L]; C = circle(1, n); objs = [slab_rings("top", [np.c_[C * r, np.full(n, z)] for r, z in pr], "wood_oak", angle=40)]
    zt = z1 - .0345; k = (12, 5, 3)[L]
    for i in range(3):
        a = rad(90 + 120 * i); c, s = math.cos(a), math.sin(a); K = np.array([(.030, zt - .0060), (.120, zt - .0060), (.170, zt - .012), (.196, zt - .040), (.2100, zt - .10), (.2380, .200), (.2660, .0060 if L == 0 else 0)]); P = spline(K, (22, 9)[L]) if L < 2 else K[[0, 3, 6]]
        objs.append(sweep(f"leg{i}", np.c_[P[:, 0] * c, P[:, 0] * s, P[:, 1]], circle(.0072 if L < 2 else .009, (10, 5, 3)[L]), "metal_white", start=(-s, c, 0), angle=60, caps=L < 2)); V = verts(objs[-1]); V[:, 2] = np.maximum(V[:, 2], 0); set_verts(objs[-1], V)
        if L == 0: objs.append(cylinder(f"glide{i}", (.2660 * c, .2660 * s, 0), .0095, .0065, "plastic_black", 12))
    if L < 2:
        q = circle(.206, (36, 14)[L]); objs.append(sweep("ring", np.c_[q, np.full(len(q), .270)], circle(.0050, (8, 4)[L]), "metal_white", closed=True, angle=70)); objs.append(lathe("plate", [(.070, zt - .0035), (.070, zt + .0008)], "metal_white", (24, 10)[L], 50, close_top=False))
    return objs


def pebble(n, w=1.2, d=.70):
    """soft asymmetric pebble outline (CCW), exactly w x d"""
    K = np.array([(.60, .02), (.53, .21), (.30, .335), (.02, .315), (-.26, .335), (-.50, .235), (-.60, .02), (-.52, -.20), (-.28, -.325), (.04, -.350), (.34, -.300), (.545, -.165)]); P = resample(spline(K, 480, closed=True), n, closed=True)
    lo, hi = P.min(0), P.max(0); return (P - (lo + hi) / 2) / (hi - lo) * [w, d]


@asset("coffee_table_organic", note="pebble shaped oak top on three turned conical legs")
def coffee_table_organic(L):
    z1 = .380; n = (72, 30, 14)[L]; O = pebble(n); pr = [(.050, z1 - .034), (.030, z1 - .0325), (.012, z1 - .026), (.0030, z1 - .0165), (.0002, z1 - .0080), (.0008, z1 - .0030), (.0030, z1 - .0006), (.0062, z1)] if L == 0 else [(.045, z1 - .034), (.004, z1 - .018), (0, z1 - .004), (.004, z1)] if L == 1 else [(.030, z1 - .034), (0, z1)]
    objs = [slab("top", O, pr, "wood_oak", angle=60)]; zt = z1 - .0335
    for i, (x, y, tx, ty) in enumerate(((-.335, .070, -.040, .012), (.110, -.150, .008, -.030), (.345, .110, .036, .022))):
        prf = [(.0340, .004), (.0365, .008), (.0400, .050), (.0510, .200), (.0580, zt - .006), (.0570, zt)] if L == 0 else [(.0365, 0), (.0580, zt)]
        o = lathe(f"leg{i}", prf, "wood_oak", (28, 12, 6)[L], 50, grain="u", close_top=False); V = verts(o); f = (1 - V[:, 2] / zt)[:, None]; set_verts(o, V + np.c_[np.full(len(V), x), np.full(len(V), y), np.zeros(len(V))] + f * np.array([tx, ty, 0])); objs.append(o)
        if L == 0: objs.append(cylinder(f"felt{i}", (x + tx, y + ty, 0), .030, .005, "plastic_black", 18)); objs.append(lathe(f"collar{i}", [(.0592, zt - .0045), (.0592, zt + .0006)], "metal_black", 28, 50, (x, y, 0), close_top=False))
    return objs


@asset("table_high", note="standing / bar-height table for 6-8 stools; footrail on both long sides, two power grommets")
def table_high(L):
    w, d, z1, th = 2.4, .80, 1.050, .040; zu = z1 - th; objs = table_top(w, d, z1, L, (), r=.018, th=th, under=.0035, face=.036); sec = (.060, .030); xl = .985; fw = .660
    for i, x in enumerate((-xl, xl)): objs += frame_leg(x, L, fw, fw, zu - .0002, sec, name=f"leg{i}", r=.024)
    for sg in (-1, 1):
        objs.append(bar(f"rail{sg}", (0, sg * (fw / 2 - .015), .275), (2 * xl - sec[0] + .002, .024, .040), "metal_white", (.0035, 0, 0)[L], 1)); objs.append(bar(f"apron{sg}", (0, sg * (fw / 2 - .110), zu - .0405), (2 * xl - sec[0] + .002, .024, .040), "metal_white", (.0025, 0, 0)[L], 1)) if L < 2 else None
        if L == 0: objs.append(bar(f"wear{sg}", (0, sg * (fw / 2 - .015), .3146), (2 * xl - .30, .018, .0022), "steel_brushed", .0008))                     # stainless wear strip on the footrail
    if L < 2:
        objs.append(bar("tray", (0, 0, zu - .060), (1.30, .150, .003), "metal_white", 0))
        for sg in (-1, 1): objs.append(bar(f"tl{sg}", (0, sg * .0735, zu - .060), (1.30, .003, .060), "metal_white", 0)); objs += grommet(sg * .55, 0, z1, L, name=f"gr{sg}")
    return objs


if __name__ == "__main__": run()
