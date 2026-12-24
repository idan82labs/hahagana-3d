"""Garden walls, screens, sheet fences and railings of the wider neighbourhood (objects.json: fences, walls). Used by build_mid.py."""
import math, zlib

import numpy as np

import ground_model as gm
from frames import en2b
from build_mid_lib import Geo, lin, noise, rgba, tint

FENCES = "f_bridge_ne f_bridge_sw f_median_se_sw f_median_nw f_hst_ne f_s_yard f_s_garden f_dirt_road f_lot_e f_road_ne f_nw_a f_nw_b f_nw_c f_nw_d f_nw_e f_corner_rail f_houses_street_w f_houses_s1 f_houses_s1b f_houses_s1c f_houses_s1d f_old_a f_old_b f_old_c f_old_d f_old_e f_old_f f_old_g f_old_h f_old_i f_old_j".split()
WALLS = "w_bridge_ne w_bridge_sw w_gallery w_roundabout".split()
FALLEN = dict(f_old_d=(142, 182), f_old_e=(167.5, 168.8))                          # sheets on the ground, local E, N
STEEL = dict(steel_painted_green="mid_railing_green", metal_brown="mid_railing_brown")
SHEET = dict(corrugated_grey="#a9adac", corrugated_white="#dcdcd6", corrugated_blue="#3f73a3")
UP = np.array([0, 0, 1.0])


class Path:
    """polyline with heights, walked by length"""
    def __init__(s, f): s.p = np.array(f["path"], float); s.z = np.array(f["z"], float); d = np.hypot(*np.diff(s.p, axis=0).T); keep = np.r_[True, d > 1e-3]; s.p, s.z = s.p[keep], s.z[keep]; s.s = np.r_[0, np.cumsum(np.hypot(*np.diff(s.p, axis=0).T))]; s.L = s.s[-1]
    def at(s, t): return np.array([np.interp(t, s.s, s.p[:, 0]), np.interp(t, s.s, s.p[:, 1])]), float(np.interp(t, s.s, s.z))
    def dir(s, t): a, b = s.at(max(0, t - .15))[0], s.at(min(s.L, t + .15))[0]; d = b - a; return d / max(np.hypot(*d), 1e-9)
    def nor(s, t): d = s.dir(t); return np.array([d[1], -d[0]])                       # right hand side of the walk
    def stations(s, step): n = max(1, round(s.L / step)); return np.unique(np.round(np.r_[np.linspace(0, s.L, n + 1), s.s], 3))


def band(g, mat, P, S, lo, hi, off, C0, C1, both=0.0, u0=0.0):
    """standing strip along stations S between the heights lo and hi (arrays, relative to the ground line); off = distance to the right; both = also the back, that far away"""
    Q, N = [P.at(t) for t in S], [P.nor(t) for t in S]
    for i in range(len(S) - 1):
        for sg, o in ((1, off), (-1, off - both)) if both is not None else ((1, off),):
            a, b = Q[i][0] + N[i] * o, Q[i + 1][0] + N[i + 1] * o; z0, z1 = Q[i][1], Q[i + 1][1]; A, B, C, D = (*a, z0 + lo[i]), (*b, z1 + lo[i + 1]), (*b, z1 + hi[i + 1]), (*a, z0 + hi[i]); uv = [(S[i] + u0, z0 + lo[i]), (S[i + 1] + u0, z1 + lo[i + 1]), (S[i + 1] + u0, z1 + hi[i + 1]), (S[i] + u0, z0 + hi[i])]
            c = np.array([C0[i], C0[i + 1], C1[i + 1], C1[i]])
            if sg > 0: g.quad(mat, A, B, C, D, c, uv)
            else: g.quad(mat, B, A, D, C, c[[1, 0, 3, 2]], [uv[1], uv[0], uv[3], uv[2]])


def top(g, mat, P, S, h, off, w, C):
    Q, N = [P.at(t) for t in S], [P.nor(t) for t in S]
    for i in range(len(S) - 1): a, b = Q[i], Q[i + 1]; g.quad(mat, (*(a[0] + N[i] * off), a[1] + h[i]), (*(b[0] + N[i + 1] * off), b[1] + h[i + 1]), (*(b[0] + N[i + 1] * (off - w)), b[1] + h[i + 1]), (*(a[0] + N[i] * (off - w)), a[1] + h[i]), C[i])


def ends(g, mat, P, h, off, w, c):
    for t, sg, k in ((0, 1, 0), (P.L, -1, -1)): q, z = P.at(t); n = P.nor(t); a, b = q + n * (off - w), q + n * off; a, b = (a, b) if sg > 0 else (b, a); g.quad(mat, (*a, z - .3), (*b, z - .3), (*b, z + h[k]), (*a, z + h[k]), c)


def rail(P, asset, items):
    """railing fields of about 2 m: tilted with the slope and scaled to the length, on level ground stretched"""
    n = max(1, round(P.L / 2.0)); l = P.L / n; post = .14 if asset.endswith("green") else .05
    for i in range(n):
        (p, z0), (q, z1) = P.at(l * i), P.at(l * (i + 1)); d = q - p; t = math.degrees(math.atan2(z1 - z0, math.hypot(*d))); m = (p + q) / 2
        items.append((asset, [round(float(m[0]), 3), round(float(m[1]), 3), round(float(z0 + z1) / 2, 3), round(math.degrees(math.atan2(d[1], d[0])), 2), *((round(l / 2, 3), 0, f'"tilt":[0,{t:.2f}]') if abs(t) > .3 else (1, 0, f'"wd":[{l + post:.3f},{post}]'))]))


def stone(g, P, rng, h, w, col, ruin=False, mat="mid_stone", step=1.6, cope=None, foot=.35):
    """masonry wall w thick, centred on the path; ruin = broken top"""
    S = P.stations(step); n = len(S); H = np.full(n, h) if not ruin else np.clip(h * (.55 + .5 * noise(S, S * 0, int(rng.integers(999)), 7) + .22 * rng.random(n)), .15, h * 1.15); c = tint(col, mat); f = (.86 + .2 * rng.random(n))[:, None]; lo = np.c_[np.clip(c * f * np.array([.74, .7, .62]), 0, 1), np.full(n, .55)]; md = np.c_[np.clip(c * f, 0, 1), np.full(n, 1.0)]
    band(g, mat, P, S, np.full(n, -foot), np.minimum(.25, H * .5), w / 2, lo, md, w); band(g, mat, P, S, np.minimum(.25, H * .5), H, w / 2, md, md, w); tc = [rgba(c * x) for x in (.9 + .2 * rng.random(n))]
    if cope: q = tint(cope, "mid_concrete"); band(g, "mid_concrete", P, S, H, H + .08, w / 2 + .04, np.tile(rgba(q * .9), (n, 1)), np.tile(rgba(q), (n, 1)), w + .08); top(g, "mid_concrete", P, S, H + .08, w / 2 + .04, w + .08, [rgba(q)] * n); ends(g, "mid_concrete", P, H + .08, w / 2, w, rgba(q * .8))
    else: top(g, mat, P, S, H, w / 2, w, tc); ends(g, mat, P, H, w / 2, w, rgba(c * .85))
    return S, H


def sheets(g, P, rng, h, col):
    """vertical ribbed sheets, 1 m wide in pairs, uneven upper edge, posts behind"""
    n = max(1, round(P.L / 2.0)); l = P.L / n; c = tint(col, "mid_sheet")
    for i in range(n):
        S = np.unique(np.r_[l * i, [k for k in P.s if l * i + .2 < k < l * (i + 1) - .2], l * (i + 1)]); m = len(S); f = rng.uniform(.86, 1.06) if rng.random() > .12 else rng.uniform(.6, .8); k = np.clip(c * f, 0, 1); hh = h + rng.uniform(-.04, .04); lo = np.tile(rgba(k * np.array([.72, .6, .5]), .6), (m, 1)); hi = np.tile(rgba(k, 1), (m, 1)); band(g, "mid_sheet", P, S, np.full(m, -.1), np.full(m, .3), 0.0, lo, hi, .03); band(g, "mid_sheet", P, S, np.full(m, .3), np.full(m, hh), 0.0, hi, hi, .03)
        if i % 1 == 0: q, z = P.at(l * i); e = P.nor(l * i); g.box((*(q - e * .08), z - .3), (.06, .06, h + .25), "mid_paint", rgba(lin("#7d8080"), .8), 0, "xXyY")


def sheet(g, a, b, za, zb, e, h0, h1, lean, c, curl=0.0):
    """one ribbed sheet between two posts, ribs lying, leaning by `lean` (radians) towards e, upper edge curled over"""
    k = np.array([1, 1, 1.0]) * (1 - .1 * curl); q = [0, .5, 1] if curl else [0, 1]; P, U = [], []
    for t in q:
        r = h0 + (h1 - h0) * t; w = lean + curl * t * t; o = e * math.sin(w) * r; z = math.cos(w) * r; P.append(((*(a + o), za + z), (*(b + o), zb + z))); U.append(r)
    L = float(np.hypot(*(b - a)))
    for (A, B), (D, C), r0, r1 in zip(P, P[1:], U, U[1:]):
        x, y = (rgba(np.clip(c * k * np.array(f), 0, 1), ao) for f, ao in (((.8, .74, .68) if h0 < .2 and r0 == U[0] else (1, 1, 1), .75 if h0 < .2 else 1), ((1, 1, 1), 1))); v = [(r0, 0), (r0, L), (r1, L), (r1, 0)]
        g.quad("mid_sheet", A, B, C, D, np.array([x, x, y, y]), v); d = [(*(np.array(p[:2]) - e * .02), p[2]) for p in (A, B, C, D)]; s = np.array([x, x, y, y]) * np.array([.86, .86, .86, 1]); g.quad("mid_sheet", d[1], d[0], d[3], d[2], s, [v[1], v[0], v[3], v[2]])


def hoarding(g, P, rng, h, col, loose=.07, fallen=None):
    """old site fence: two rows of ribbed sheets one above the other on steel posts every 3 m, some leaning, bent at both ends, a few missing"""
    n = max(1, round(P.L / 3.0)); l = P.L / n; c = tint(col, "mid_sheet"); lean = 0.0; m = h * .52
    for i in range(n):
        (a, za), (b, zb) = P.at(l * i), P.at(l * (i + 1)); e = P.nor(l * (i + .5)); za, zb = float(gm.top_z(*a)), float(gm.top_z(*b)); lean = lean * .6 + rng.normal(0, loose); end = i in (0, n - 1) and n > 3; w = lean + (rng.choice([-1, 1]) * rng.uniform(.25, .6) if end else 0)
        for j, (h0, h1) in enumerate(((.04, m), (m - .06, h))):
            if rng.random() < (.05 if j else .015) and not end: continue
            f = rng.uniform(.82, 1.05) if rng.random() > .1 else rng.uniform(.55, .75); sheet(g, a, b, za + rng.uniform(-.03, .03), zb + rng.uniform(-.03, .03), e, h0, h1 + rng.uniform(-.05, .05), w, c * f * np.array([1, .985, .96]), rng.uniform(.3, .9) if (end or rng.random() < .06) and j else 0.0)
        o = -e * .05; g.bar((*(a + o), za - .4), (*(a + o + e * math.sin(w * .5) * h), za + h * math.cos(w * .5) + .08), .06, .06, "mid_paint", rgba(lin("#77736c"), .85))
    q, z = P.at(P.L); g.box((*q, z - .4), (.06, .06, h + .45), "mid_paint", rgba(lin("#77736c"), .85), 0, "xXyY")
    if fallen:
        p = np.array(en2b(*fallen))
        for k in range(5):
            r = rng.uniform(0, 2 * math.pi); u = np.array([math.cos(r), math.sin(r)]); v = np.array([-u[1], u[0]]); m0 = p + rng.uniform(-2.2, 2.2, 2); f = c * rng.uniform(.7, 1.0); Q = [m0 + u * x * 1.45 + v * y * .5 for x, y in ((-1, -1), (1, -1), (1, 1), (-1, 1))]; g.quad("mid_sheet", *[(*x, float(gm.top_z(*x)) + .05 + .06 * k + rng.uniform(0, .1)) for x in Q], rgba(np.clip(f, 0, 1)), [(0, 0), (0, 2.9), (1, 2.9), (1, 0)])


def mesh(g, P, rng, h):
    n = max(1, round(P.L / 2.5)); l = P.L / n; c = rgba(lin("#74695c")); w = rgba(lin("#8a8378"))
    for i in range(n + 1): q, z = P.at(l * i); g.box((*q, z - .3), (.06, .06, h + .35), "mid_paint", c, 0, "xXyY")
    S = np.array([l * i for i in range(n + 1)]); k = len(S); C = np.tile(w, (k, 1))
    for z in (.06, h * .33, h * .66, h - .03): band(g, "mid_paint", P, S, np.full(k, z - .012), np.full(k, z + .012), 0.0, C, C, 0.0)


def screens(g, P, rng, h, base, kinds=("reed", "slats", "reed", "sheet", "gap")):
    """timber slats, reed mats and odd panels on posts above a base"""
    n = max(1, round(P.L / 1.9)); l = P.L / n
    for i in range(n):
        k = kinds[int(rng.integers(len(kinds)))]; q, z = P.at(l * i); g.box((*q, z - .3), (.08, .08, h + .35), "mid_wood", rgba(tint("#6d5a45", "mid_wood")), math.degrees(math.atan2(*P.dir(l * i)[::-1])), "xXyYZ")
        if k == "gap": continue
        S = np.array([l * i, l * (i + 1)]); hh = h + rng.uniform(-.18, .1); C = {"reed": "#a48f68", "slats": "#7b6248", "sheet": "#c9c9c2"}[k]; m = "mid_sheet" if k == "sheet" else "mid_wood"; c = tint(C, m) * rng.uniform(.8, 1.1)
        if k == "slats":
            for j in range(max(2, int((hh - base) / .19))): z0 = base + .05 + j * .19; q = np.tile(rgba(c * rng.uniform(.88, 1.05)), (2, 1)); band(g, m, P, S, np.full(2, z0), np.full(2, z0 + .14), 0.0, q, q, .02)
        else: a, b = np.tile(rgba(c * .8, .7), (2, 1)), np.tile(rgba(c), (2, 1)); band(g, m, P, S, np.full(2, base + .02), np.full(2, hh), 0.0, a, b, .03)


def gallery(g, P, rng, h):
    """roofless concrete gallery: closed wall with slots on the south-west side, posts opposite, beams on top"""
    c, d = tint("#aaa598", "mid_concrete"), tint("#8b8779", "mid_concrete"); a, b = P.p[0], P.p[-1]; n = P.nor(P.L / 2); sw = 1 if n @ np.array([-.47, -.88]) > 0 else -1; o = sw * 1.5; S = P.stations(4.5); k = len(S); f = (.8 + .25 * rng.random(k))[:, None]; lo, hi = np.c_[np.clip(d * f, 0, 1), np.full(k, .6)], np.c_[np.clip(c * f, 0, 1), np.full(k, 1.)]
    slot = lambda t: 0 <= (t % 9) < 3.3
    for i in range(k - 1):
        T, C0, C1 = S[i:i + 2], lo[i:i + 2], hi[i:i + 2]; e = np.ones(2); cut = slot((T[0] + T[1]) / 2)
        for z0, z1, x, y in ([(-.5, 3.4, C0, C1), (4.0, h, C1, C1)] if cut else [(-.5, h, C0, C1)]): band(g, "mid_concrete", P, T, e * z0, e * z1, o + .12, x, y, .24)
        top(g, "mid_concrete", P, T, e * h, o + .12, .24, [rgba(c)])
    for t in np.arange(1, P.L, 6.0):
        q, z = P.at(t); e = P.nor(t); r = math.degrees(math.atan2(*P.dir(t)[::-1])); p = q - e * o; g.box((*p, z - .5), (.3, .3, h + .5), "mid_concrete", rgba(c * .9), r, "xXyYZ"); g.bar((*p, z + h - .2), (*(q + e * o), z + h - .2), .3, .4, "mid_concrete", rgba(c * rng.uniform(.8, 1.05)))
    for x in (-1.45, -.3, .8): Q = [P.at(t) for t in P.stations(12)]; N = [P.nor(t) for t in P.stations(12)]; [g.bar((*(u[0] - v * x * sw), u[1] + h + .1), (*(u2[0] - v2 * x * sw), u2[1] + h + .1), .25, .3, "mid_concrete", rgba(c * .95)) for u, v, u2, v2 in zip(Q, N, Q[1:], N[1:])]


def build_fences(O):
    F = {f["id"]: f for f in O["fences"] + O["walls"]}
    for i in FENCES + WALLS:
        if i not in F: continue
        f = F[i]; P = Path(f); g = Geo(); items = []; rng = np.random.default_rng(zlib.crc32(i.encode())); k, m, h = f["kind"], f["mat"], f["h"]
        if k.startswith("railing"): rail(P, STEEL.get(m, "mid_railing"), items)
        elif k == "corrugated" and i.startswith("f_old"): hoarding(g, P, rng, h, "#c9c8c2" if i != "f_old_h" else "#deded9", .16 if "leaning" in f.get("note", "") else .05, FALLEN.get(i))
        elif k == "corrugated": sheets(g, P, rng, h, SHEET.get(m, "#b9bcba"))
        elif k == "mesh": mesh(g, P, rng, h)
        elif k == "wood_and_mesh": stone(g, P, rng, .45, .25, "#bfae90") if "stone base" in f.get("note", "") else None; screens(g, P, rng, h, .5 if "stone base" in f.get("note", "") else .05, ("reed", "slats", "slats", "sheet") if "stone" not in f.get("note", "") else ("slats",))
        elif k == "stone_and_reed": stone(g, P, rng, .8, .25, "#cbb896", cope="#cfcabd"); screens(g, P, rng, h, .88)
        elif k == "stone_wall": stone(g, P, rng, h, .3 if "breeze" in f.get("note", "") else .5, "#d4c5a4" if m == "stone_cream" else "#b9a888", cope="#d5cfc0" if "breeze" in f.get("note", "") else None)
        elif k == "retaining": stone(g, P, rng, h, .5, "#c6b491", cope="#c9c5ba", foot=.9)
        elif k in ("parapet", "concrete_wall"): stone(g, P, rng, h, .3 if k == "parapet" else .2, "#bdb9ae" if k == "parapet" else "#a9a498", mat="mid_concrete", foot=1.2 if k == "parapet" else .4, step=2.5)
        elif k == "gallery_shell": gallery(g, P, rng, h)
        else: print("fence kind not known", i, k)
        yield f"site/{i}/fence", {"rt": "self"} if g.count() else {}, g, items
