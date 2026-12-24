"""Terrace equipment: parasols (brochure pages 5 and 9), lit planters (page 4), outdoor bar, bollard light (page 14)."""
from furniture_outdoor_kit import *

DARK, TEAK, LED = "pergola_dark", "wood_ipe", "led_warm"


# ------------------------------------------------------------------------------------------------ parasols
def canopy(R, zc, zt, n, fabric, q, r0=.24, flex=.030, sag=.020, scoop=.055, a0=0.0, tint=1.0, hem=.030):
    """fabric cone over n ribs: ribs bow a little under tension, panels dish between them and the edge is cut as a shallow arc.
    Returns parts and the rib line z(r)."""
    z = lambda r: zc - (zc - zt) * (r / R) - flex * 4 * (r / R) * (r / R - 1); m, k = S(q, 8, 3, 1), S(q, 6, 2, 1); out = []; da = 2 * PI / n; rh = np.linspace(r0, R, m + 1); t = np.linspace(-1, 1, k + 1)
    for i in range(n):
        a = a0 + i * da; A, B = np.array([math.cos(a), math.sin(a)]), np.array([math.cos(a + da), math.sin(a + da)]); G, UV = [], []
        for r in rh:
            f = (1 + t) / 2; e = (r - r0) / (R - r0); P = (A[None] * (1 - f)[:, None] + B[None] * f[:, None]) * r; w = 1 - t * t; P = P * (1 - scoop * w * e ** 2)[:, None]; dz = -sag * w * math.sin(PI * min(1, .15 + .85 * e)) * .9 if q < 2 else 0 * w; G.append(np.c_[P, z(r) + .0032 + dz + (scoop * r * e ** 2 * w * (zc - zt) / R)]); UV.append(np.c_[t * r * math.sin(da / 2), np.full(k + 1, r)])
        G, UV = np.array(G), np.array(UV); p = sheet(G, fabric, uv=UV + np.array([i * .37, 0]), tint=tint); p = p if p.fn()[0][2] > 0 else p.flip(); out.append(p)
        if q < 2 and hem:   # hem folded down, a few millimetres of cloth thickness at the edge
            e = G[-1]; o = nrm(e * [1, 1, 0]); H = np.array([e, e + o * .003 + [0, 0, -.006], e + o * .001 + [0, 0, -hem]]); H = H if q == 0 else H[[0, 2]]; u = UV[-1][:, 0]; h = sheet(H, fabric, uv=np.array([np.c_[u, np.full(k + 1, v)] for v in ((0, .006, hem) if q == 0 else (0, hem))]), tint=.93, ang=50); out.append(h if np.sum(h.fn()[0] * o[0]) > 0 else h.flip())
    if q == 0:   # seam tape over the ribs
        for i in range(n):
            a = a0 + i * da; d = np.array([math.cos(a), math.sin(a), 0]); s = np.array([-d[1], d[0], 0]); L = [d * r + [0, 0, z(r) + .0032] for r in rh]; b = da / 2
            H = np.array([[p + s * x * .0085 + [0, 0, .0022 - .0030 * abs(x)] for x in (-1, 0, 1)] for p in L]); h = sheet(H, fabric, tint=.90, uv=np.array([[(x * .0085, r) for x in (-1, 0, 1)] for r in rh])); out.append(h if h.fn()[0][2] > 0 else h.flip())
    return out, z


def vent_cap(R, z, n, fabric, q, a0=0.0, lift=.020, top=.085, tint=1.0):
    """small upper canopy over the wind vent; its edge is cut in arches between the ribs (page 5)"""
    da = 2 * PI / n; m, k = S(q, 4, 1, 1), S(q, 8, 2, 1); out = []; t = np.linspace(-1, 1, k + 1)
    for i in range(n):
        a = a0 + i * da; A, B = np.array([math.cos(a), math.sin(a)]), np.array([math.cos(a + da), math.sin(a + da)]); G = []
        for r in np.linspace(.016, R, m + 1):
            f = (1 + t) / 2; e = r / R; P = (A[None] * (1 - f)[:, None] + B[None] * f[:, None]) * r; w = 1 - np.abs(t) ** 2.4; P = P * (1 - .085 * w * e ** 3)[:, None]; G.append(np.c_[P, z(r) + lift + top * (1 - e) ** 1.25 + (.030 * w * e ** 3 if q < 2 else 0 * w)])
        G = np.array(G); p = sheet(G, fabric, tint=tint, uv=np.stack([np.c_[t * r * .4, np.full(k + 1, r)] for r in np.linspace(.016, R, m + 1)])); out.append(p if p.fn()[0][2] > 0 else p.flip())
        if q == 0: E = G[-1]; o = nrm(E * [1, 1, 0]); h = sheet(np.array([E, E + o * .0015 + [0, 0, -.012]]), fabric, tint=.92, uv=np.array([np.c_[t * .13, np.zeros(k + 1)], np.c_[t * .13, np.full(k + 1, .012)]])); out.append(h if np.sum(h.fn()[0] * o[0]) > 0 else h.flip())
    return out


def ribs(R, z, n, q, mat, w, h, run, zr, a0=0.0, frac=.54, wood=True, tip=None):
    """ribs under the cloth, stretchers from the runner (radius run, height zr) to the ribs, small steel brackets"""
    out = []; rr = np.linspace(.040, R - .012, S(q, 7, 3, 2)); sec = rrect(w, h, min(w, h) * .22, 1) if q == 0 else rrect(w, h, 0)
    if q == 2: return out
    for i in range(n):
        a = a0 + 2 * PI * i / n; d = np.array([math.cos(a), math.sin(a), 0]); o = h / 2 + .0008; P = np.array([d * r + [0, 0, z(r) - o] for r in rr]); out.append(tube(P, None, mat, sec=sec, up=(0, 0, 1), caps=S(q, "bevel", None, None), e=.002, grain=wood, uvo=(i * .7, i * .13), tint=1 - .08 * ((i * 5) % 7) / 7))
        r = R * frac; J = d * r + np.array([0, 0, z(r) - h - .010]); K = d * run + np.array([0, 0, zr]); out.append(tube([K, J], None, mat, sec=sec * .86, up=(0, 0, 1), caps="flat", grain=wood, uvo=(i * .31, i * .57), tint=.96))
        if q == 0:
            s = np.array([-d[1], d[0], 0]); sl = math.degrees(math.atan2(z(r + .02) - z(r - .02), .04))
            for m in (1, -1): out.append(rbox((.046, .0022, .034), "steel_galv", seg=0, mid=True).ry(-sl).rz(math.degrees(a)).move(*(d * r + [0, 0, z(r) - h - .003] + s * m * (w / 2 + .0016))))
            out.append(tube([d * r + [0, 0, z(r) - h - .009] + s * m * (w / 2 + .0045) for m in (-1, 1)], .0030, "steel_galv", seg=6, caps="flat"))
            if tip: out.append(tip(d * R + [0, 0, z(R) - o], d, math.degrees(a)))
    return out


def parasol_white(q):
    """wooden market parasol, eight panels, wind vent with arched openings"""
    g = Geo(28); n, R, a0 = 8, 1.482, PI / 8; C, z = canopy(R, 2.560, 2.120, n, "umbrella_white", q, r0=.235, a0=a0, scoop=.020, sag=.016); g.add(C, vent_cap(.365, z, n, "umbrella_white", q, a0))
    sl = lambda p, d, a: rbox((.055, .034, .003), "umbrella_white", seg=0, mid=True, tint=.9).ry(16).rz(a).move(*(p + d * -.022 + [0, 0, -.0125]))
    g.add(ribs(R, z, n, q, TEAK, .017, .025, .052, 1.700, a0, .50, True, sl)); g.add(tube([(0, 0, .055), (0, 0, 1.13), (0, 0, 2.640)] if q == 0 else [(0, 0, .05), (0, 0, 2.645)], .0245, TEAK, seg=S(q, 16, 8, 4), grain=True, caps=S(q, "bevel", "flat", None)))
    g.add(lathe([(0, 2.632), (.030, 2.634), (.034, 2.640), (.030, 2.648), (.017, 2.653), (.022, 2.664), (.0275, 2.678), (.024, 2.692), (.012, 2.701), (0, 2.703)] if q < 1 else [(0, 2.63), (.030, 2.64), (.02, 2.69), (0, 2.70)], TEAK, seg=S(q, 16, 8, 4), wood=True))
    if q < 2:
        hub = lambda z0: lathe([(.0246, z0), (.056, z0), (.061, z0 + .005), (.061, z0 + .040), (.056, z0 + .045), (.0246, z0 + .045)] if q == 0 else [(.0246, z0), (.060, z0), (.060, z0 + .045), (.0246, z0 + .045)], TEAK, seg=S(q, 20, 8, 5), wood=True)
        g.add(hub(1.675), hub(z(.05) - .062)); g.add(lathe([(.0247, 1.045), (.0268, 1.047), (.0268, 1.215), (.0247, 1.217)], "steel_brushed", seg=S(q, 16, 8, 4)))
    if q == 0:
        g.add(tube([(-.044, 0, 1.640), (.044, 0, 1.640)], .0036, "steel_brushed", seg=8)); g.add(lathe([(0, -.004), (.008, -.004), (.008, .004), (0, .004)], "steel_brushed", seg=10).aim((1, 0, 0), (.046, 0, 1.640)))   # locking pin
        cord = [(.034, .012, 1.720), (.037, .014, 2.0), (.034, .012, z(.05) - .066)]; g.add(tube(cord, .0021, "umbrella_white", seg=5, caps=None)); g.add(tube([(-.033, .010, 1.26), (-.036, .016, 1.70), (-.034, .012, z(.05) - .066)], .0021, "umbrella_white", seg=5, caps=None)); g.add(rbox((.010, .060, .010), "steel_brushed", (-.0275, .0, 1.27), r=.002))
        g.add(tube(fillet([(-.0330, .010, 1.262), (-.034, .026, 1.25), (-.033, .020, 1.18), (-.0335, -.020, 1.19), (-.033, -.024, 1.285), (-.033, .024, 1.262)], .012, 3), .0021, "umbrella_white", seg=5, caps=None))
    base(g, q, .0245)
    return g


def base(g, q, rp):
    """heavy round base: powder-coated steel plate on glides, sleeve with two wing screws"""
    g.add(lathe([(0, .006), (.300, .006), (.306, .009), (.309, .014), (.309, .022), (.306, .027), (.300, .030), (.075, .0345), (0, .0350)] if q == 0 else [(0, .006), (.305, .006), (.309, .024), (.300, .030), (0, .035)] if q == 1 else [(.309, 0), (.309, .03), (0, .035)], DARK, seg=S(q, 48, 20, 8)))
    g.add(lathe([(.062, .034), (.060, .042), (.046, .050), (.0345, .064), (.0330, .080), (.0330, .386), (.0322, .390), (rp + .0004, .390)] if q == 0 else [(.05, .034), (.033, .07), (.033, .39), (rp, .39)] if q == 1 else [(.033, .03), (.033, .39), (rp, .39)], DARK, seg=S(q, 24, 8, 4)))
    if q == 0:
        g.add([lathe([(0, 0), (.020, 0), (.022, .002), (.022, .0065), (0, .0065)], "plastic_black", seg=10).move(.255 * math.cos(a), .255 * math.sin(a), 0) for a in np.arange(5) * 2 * PI / 5])
        for zz in (.17, .32):
            g.add(tube([(0, .030, zz), (0, .058, zz)], .0045, "steel_brushed", seg=8)); g.add(prism(np.array([(-.018, .0045), (-.021, -.0045), (-.008, -.0045), (0, -.0075), (.008, -.0045), (.021, -.0045), (.018, .0045), (.006, .0065), (-.006, .0065)]), -.003, .003, "steel_brushed", r=.0012).rx(90).move(0, .062, zz)); g.add(lathe([(.0095, 0), (.0095, .006), (.0055, .0075)], DARK, seg=10).aim((0, 1, 0), (0, .031, zz)))


def parasol_coral(q):
    """aluminium cafe parasol with crank, eight coral panels, short valance with pale piping; cross base with four pavers"""
    g = Geo(24); n, R, a0 = 8, 1.272, PI / 8; FAB, POLE = "umbrella_coral", "alu_white"; C, z = canopy(R, 2.480, 2.150, n, FAB, q, r0=S(q, .017, .013, .006), scoop=.030, a0=a0, hem=0, flex=.022, sag=.012); g.add(C); da = 2 * PI / n
    k = S(q, 6, 2, 1); t = np.linspace(-1, 1, k + 1); vh = .135   # valance: hangs almost straight, breathes between the ribs
    for i in range(n):
        a = a0 + i * da; A, B = np.array([math.cos(a), math.sin(a)]), np.array([math.cos(a + da), math.sin(a + da)]); f = (1 + t) / 2; w = 1 - t * t; P = (A[None] * (1 - f)[:, None] + B[None] * f[:, None]) * R * (1 - .030 * w)[:, None]; zz = z(R) + .0032 + .030 * R * w * .26; o = nrm(np.r_[(A + B) / 2, 0]); G = []
        for v in S(q, (0, .30, .65, 1), (0, 1), (0, 1)): b = v * w * (.011 * np.sin(t * PI * 1.5 + i) + .008) if q == 0 else 0 * t; G.append(np.c_[P, zz * (1 - v) + (z(R) - vh + .012 * w * 0) * v] + o * b[:, None])
        G = np.array(G); u = t * R * math.sin(da / 2) + i * 1.1; h = sheet(G, FAB, uv=np.stack([np.c_[u, np.full(k + 1, vh * v)] for v in S(q, (0, .30, .65, 1), (0, 1), (0, 1))]), tint=.96); g.add(h if np.sum(h.fn()[0] * o) > 0 else h.flip())
        if q == 0: g.add(tube(G[-1], .0036, "umbrella_white", seg=5, caps=None)); g.add(tube(np.r_[[G[0][0]], G[0][1:]] + [0, 0, .001], .0022, "umbrella_white", seg=4, caps=None))
    tip = lambda p, d, a: lathe([(0, -.030), (.0095, -.030), (.0095, .006), (.0060, .012), (0, .013)], "plastic_white", seg=8).aim(d, p + d * .006)
    g.add(ribs(R, z, n, q, POLE, .012, .020, .044, 1.780, a0, .52, False, tip)); rp = .0210
    if q < 2:
        g.add(tube([(0, 0, .055), (0, 0, 1.30)], .0225, POLE, seg=S(q, 18, 8, 4), caps=S(q, "bevel", "flat", None))); g.add(tube([(0, 0, 1.29), (0, 0, 2.515)], .0190, POLE, seg=S(q, 18, 8, 4), caps=S(q, "bevel", "flat", None)))
        g.add(lathe([(.0190, 1.292), (.0262, 1.292), (.0270, 1.296), (.0270, 1.340), (.0235, 1.352), (.0190, 1.354)] if q == 0 else [(.019, 1.29), (.027, 1.29), (.027, 1.35), (.019, 1.35)], "plastic_white", seg=S(q, 18, 8, 4)))
        hub = lambda z0, h: lathe([(.0192, z0), (.040, z0), (.049, z0 + .006), (.049, z0 + h - .006), (.043, z0 + h), (.0192, z0 + h)] if q == 0 else [(.0192, z0), (.047, z0), (.047, z0 + h), (.0192, z0 + h)], "plastic_white", seg=S(q, 20, 8, 5)); g.add(hub(1.752, .050), hub(z(.05) - .058, .050))
    else: g.add(tube([(0, 0, .05), (0, 0, 2.5)], rp, POLE, seg=4, caps=None))
    g.add(lathe([(0, z(0) + .000), (.034, z(0) + .000), (.036, z(0) + .008), (.030, z(0) + .018), (.014, z(0) + .026), (.0125, z(0) + .040), (.0165, z(0) + .052), (.0120, z(0) + .064), (0, z(0) + .068)] if q == 0 else [(.035, z(0)), (.03, z(0) + .02), (0, z(0) + .068)], "plastic_white", seg=S(q, 16, 8, 4)))
    if q == 0:   # crank box, handle, tilt joint
        g.add(rbox((.050, .052, .098), "plastic_white", (0, .012, 1.045), r=.009, seg=4)); g.add(tube(fillet([(0, .034, 1.095), (0, .066, 1.095), (0, .074, 1.010), (0, .108, 1.000)], .012, 4), .0050, "steel_brushed", seg=8)); g.add(lathe([(0, 0), (.0075, 0), (.0095, .004), (.0095, .042), (.0070, .048), (0, .049)], "plastic_white", seg=12).aim((0, 1, -.28), (0, .098, 1.003)))
        g.add(lathe([(0, -.020), (.0145, -.020), (.0160, -.017), (.0160, .017), (.0145, .020), (0, .020)], "plastic_white", seg=14).aim((1, 0, 0), (0, 0, 2.005)))
    # base: steel cross and four concrete pavers
    s = .405
    if q == 2: g.add(rbox((.90, .04, .034), "steel_galv", (0, 0, 0), seg=0), rbox((.04, .90, .034), "steel_galv", (0, 0, .001), seg=0)); g.parts[-1].P[:, 2] = np.where(g.parts[-1].P[:, 2] < .01, 0, g.parts[-1].P[:, 2]); g.add(rbox((.05, .05, .30), "steel_galv", (0, 0, .01), seg=0))
    for a in (0, 90):
        if q < 2: g.add(tube([(-.455, 0, .021), (.455, 0, .021)], None, "steel_galv", sec=rrect(.040, .030, .003, 1), up=(0, 0, 1), caps="flat").rz(a))
    if q < 2: g.add(lathe([(.0245, .034), (.0300, .034), (.0300, .310), (.0290, .313), (.0228, .313)], "steel_galv", seg=S(q, 18, 8, 4))); g.add(prism(rrect(.11, .11, .012, S(q, 3, 1, 1)), .0355, .0410, "steel_galv", r=.0012, seg=1))
    for i in range(4):
        a = 45 + 90 * i; c = math.radians(a); d = .3065 * math.sqrt(2) * .803; g.add(rbox((s, s, .050), "concrete_light", (0, 0, 0), r=.005, seg=S(q, 2, 1, 0), uvo=(i * .47, i * .29), tint=1 - .03 * i).move(d * math.cos(c), d * math.sin(c), .010 if q < 2 else 0))
        if q == 0: b = math.radians(90 * i); g.add(lathe([(0, 0), (.016, 0), (.018, .002), (.018, .0065), (0, .0065)], "plastic_black", seg=10).move(.435 * math.cos(b), .435 * math.sin(b), 0))
    if q == 0:
        g.add(tube([(0, .028, .235), (0, .055, .235)], .0045, "steel_brushed", seg=8)); g.add(lathe([(0, 0), (.016, 0), (.019, .003), (.019, .013), (.016, .016), (0, .016)], "plastic_black", seg=12).aim((0, 1, 0), (0, .052, .235)))
    return g


# ------------------------------------------------------------------------------------------------ planters
def soil(g, w, d, z, q, seed=0):
    """uneven mulch surface"""
    nx, ny = S(q, max(6, int(w / .075)), max(3, int(w / .25)), 1), S(q, max(6, int(d / .075)), 3, 1); X, Y = np.meshgrid(np.linspace(-w / 2, w / 2, nx + 1), np.linspace(-d / 2, d / 2, ny + 1), indexing="ij"); P = np.stack([X, Y, 0 * X], -1); e = np.minimum(1, np.minimum(w / 2 - np.abs(X), d / 2 - np.abs(Y)) / .06)
    Z = z + (wobble(P, .011, 22, seed) + wobble(P, .006, 60, seed + 3)) * (.35 + .65 * e) + .014 * e if q < 2 else z + 0 * X; P[..., 2] = Z; p = loft(P, "mulch", closed=False, ang=70); g.add(p if p.fn()[0][2] > 0 else p.flip())


def planter(q, w, d, h, wall, mat, seed, legs=4):
    """thin-walled box on a recessed plinth; a warm LED profile runs around the shadow gap (page 4)"""
    g = Geo(seed); z0, zs, r = .052, h - .058, S(q, .010, .008, 0); n = S(q, 3, 1, 1); O, I = rrect(w, d, r, n), rrect(w - 2 * wall, d - 2 * wall, r * .6, n)
    if q == 2:
        g.add(rbox((w, d, h - z0), mat, (0, 0, z0), seg=0)); g.parts[-1].F = g.parts[-1].F[g.parts[-1].fn()[:, 2] < 1e-9]; g.parts[-1].UV = g.parts[-1].UV[: len(g.parts[-1].F)]; g.parts[-1].UV = boxuv(g.parts[-1].P, g.parts[-1].F)
        for (x, y, sx, sy) in ((0, d / 2 - wall / 2, w, wall), (0, -d / 2 + wall / 2, w, wall), (w / 2 - wall / 2, 0, wall, d - 2 * wall), (-w / 2 + wall / 2, 0, wall, d - 2 * wall)): P = np.array([(x - sx / 2, y - sy / 2, h), (x + sx / 2, y - sy / 2, h), (x + sx / 2, y + sy / 2, h), (x - sx / 2, y + sy / 2, h)]); F = np.array([[0, 1, 2, 3]]); g.add(Part(P, F, boxuv(P, F), mat))
        soil(g, w - 2 * wall + .004, d - 2 * wall + .004, h - .002, q)
    else:
        b = .0045; lev = [(0, z0 + b, O), (0, h - b, O), (b * .3, h - b * .3, O), (b, h, O), (-b, h, I), (-b * .3, h - b * .3, I), (0, h - b, I), (0, zs - .02, I)] if q == 0 else [(0, z0, O), (0, h - b, O), (b, h, O), (-b, h, I), (0, h - b, I), (0, zs - .02, I)]
        from furniture_outdoor_kit import _offset
        rings = [(np.c_[_offset(R, e) if e else R, np.full(len(R), z)]) for e, z, R in lev]
        rings = [np.c_[_offset(O, .030), np.full(len(O), z0 + .001)]] + ([np.c_[_offset(O, b), np.full(len(O), z0)]] if q == 0 else []) + rings
        p = loft(rings, mat, ang=50, wmode="area"); L = np.r_[0, np.cumsum(np.linalg.norm(np.roll(O, -1, 0) - O, axis=1))]; p.UV = boxuv(p.P, p.F); g.add(p); soil(g, w - 2 * wall + .002, d - 2 * wall + .002, zs, q, seed)
    ins = .017; g.add(prism(_ins(w, d, ins + .006), 0 if q == 2 else .005, z0 + .006, "panel_dark", r=0, seg=0, top=False, bottom=q < 2))
    for (x, y, sx, sy) in ((0, 1, w, 0), (0, -1, w, 0), (1, 0, 0, d), (-1, 0, 0, d)):   # LED profile in the gap, facing outwards
        L = (sx or sy) - 2 * ins; c = np.array([x * (w / 2 - ins), y * (d / 2 - ins)]); g.add(rbox((L if sx else .010, .010 if sx else L, .0240), LED, (c[0] - x * .004, c[1] - y * .004, .0230 if q < 2 else .012), seg=0))
    if q < 2: g.add([rbox((.09, .09, .006), "plastic_black", (sx * (w / 2 - .12), sy * (d / 2 - .12), 0), seg=0) for sx in (1, -1) for sy in (1, -1)])
    return g


def _ins(w, d, e): return rrect(w - 2 * e, d - 2 * e, 0)
def planter_square(q): return planter(q, .90, .90, .80, .034, "planter_concrete", 90)
def planter_long(q): return planter(q, 2.00, .60, .70, .034, "planter_concrete", 200)


# ------------------------------------------------------------------------------------------------ bollard
def bollard_light(q):
    """black aluminium blade with a rolled-over head; the light panel in its face fades towards the ground (page 14). Shines to +y."""
    g = Geo(70); w, H, t = .092, .700, .024; R = .066; yb = -.034; n = S(q, 9, 4, 2); a = np.radians(np.linspace(180, 62, n + 1)); cy, cz = yb + R, H - R; outer = [(yb, .010)] + [(cy + R * math.cos(x), cz + R * math.sin(x)) for x in a]
    ri = R - t; inner = [(cy + ri * math.cos(x), cz + ri * math.sin(x)) for x in a[::-1]] + [(yb + t, .010)]; tipo, tipi = np.array(outer[-1]), np.array(inner[0]); poly = np.array(outer + inner)[::-1]
    M = np.array([[0, 0, 1.0], [1, 0, 0], [0, 1, 0]]); g.add(prism(poly, -w / 2, w / 2, "metal_black", r=S(q, .0022, .002, 0), seg=S(q, 2, 1, 0), ang=40).xf(M))
    zt, zb = cz - .004, .062; m = S(q, 9, 5, 2); y = yb + t; zz = np.linspace(zt, zb, m + 1); hw = w / 2 - .0085   # opal panel, 1.6 mm proud, tint fades downwards
    G = np.array([[(-hw, y + .0018, z), (hw, y + .0018, z)] for z in zz]); p = loft(G, LED, closed=False, ang=20, wmode="area"); p = p if p.fn()[0][1] > 0 else p.flip(); f = (zz - zb) / (zt - zb); C = np.stack([.10 + .90 * f ** 1.5, .055 + .945 * f ** 1.9, .03 + .97 * f ** 2.5], 1); p.C = np.repeat(C, 2, 0); p.ao = False; g.add(p)
    if q < 2:
        fr = .0030
        for s in (1, -1): g.add(rbox((.0060, .0034, zt - zb + .008), "metal_black", (s * (hw + .0030), y + .0012, zb - .004), r=.001, seg=S(q, 1, 0, 0)))
        g.add(rbox((2 * hw + .0118, .0034, .0065), "metal_black", (0, y + .0008, zb - .0065), r=.001, seg=S(q, 1, 0, 0)))
        e = nrm(tipi - tipo); L0 = tipi + (tipo - tipi) * .18; d = np.array([math.sin(math.radians(62)), -math.cos(math.radians(62))])   # lens under the hook
        c = (tipo + tipi) / 2; g.add(rbox((2 * hw, .012, .0026), LED, seg=0, mid=True).rx(-62).move(0, c[0] + d[0] * .0008, c[1] + d[1] * .0008))
    g.add(prism(rrect(.118, .118, .010 if q < 2 else 0, S(q, 4, 2, 1)), 0, .010, "metal_black", r=S(q, .002, .0015, 0), seg=S(q, 2, 1, 0)))
    if q == 0: g.add([lathe([(0, 0), (.0072, 0), (.0072, .0045), (.0045, .0062), (0, .0062)], "steel_galv", seg=6, ang=30).move(x, yy, .0098) for x in (-.047, .047) for yy in (-.047, .047)])
    return g


# ------------------------------------------------------------------------------------------------ outdoor bar
def roof_bar(q):
    """two-level bar, guests at +y: stone counter 1.10 over a slatted teak front, stainless work top 0.90 with sink, tap, fridge and shelves behind"""
    g = Geo(36); W, H = 3.60, 1.10; TOP, SS, CARC = "terrazzo", "steel_brushed", "panel_dark"; yf = .205; hs = .0215; x0 = W / 2 - .045
    g.add(prism(rrect(W, .440, .012 if q < 2 else 0, S(q, 3, 1, 1), (0, .180)), H - .040, H, TOP, r=S(q, .0040, .004, 0), seg=S(q, 2, 1, 0)))
    if q == 2:
        g.add(rbox((W - .09, .24, H - .04), TEAK, (0, .085 + .02, 0), seg=0, grain="z", tint=.58)); g.add(rbox((W - .06, .43, .90), CARC, (0, -.185, 0), seg=0)); g.add(rbox((W - .04, .45, .03), SS, (0, -.175, .87), seg=0)); g.add(rbox((W - .4, .04, .04), SS, (0, .33, .185), seg=0)); g.add([rbox((.03, .13, .02), SS, (x, .265, .17), seg=0) for x in (-1.2, 1.2)]); g.add(rbox((.30, .055, .055), "chrome", (-.95, .12, H + .217), seg=0), rbox((.065, .065, .22), "chrome", (-.95, .12, H), seg=0), rbox((.23, .03, .10), "plastic_black", (-.95, .075, H + .272), seg=0), rbox((.02, .16, .29), "chrome", (.62, -.13, .90), seg=0))
        for a, b, c, d, m, tn in ((-1.752, -1.133, .103, .865, SS, 1), (-1.093, -.557, .137, .831, "paper", (.26, .19, .14)), (-.505, .180, .115, .850, "panel_dark", .45)): g.add(quad((a, -.4025, c), (b, -.4025, c), (b, -.4025, d), (a, -.4025, d), m, (0, -1, 0), tint=tn))
        for x, w in ((.62, .20), (-.10, .17)): g.add(quad((x - w, -.355, .902), (x + w, -.355, .902), (x + w, -.055, .902), (x - w, -.055, .902), SS, (0, 0, 1), tint=.42))
        return g
    g.add(rbox((2 * x0, .012, .940), CARC, (0, yf - .008, .090), seg=0)); g.add(rbox((2 * x0 - .02, .050, .094), CARC, (0, yf - .070, 0), seg=0))
    # vertical boards: chamfered front edges only
    sec = np.array([(-.0190, 0), (.0190, 0), (.0190, hs - .0030), (.0160, hs), (-.0160, hs), (-.0190, hs - .0030)]) if q == 0 else np.array([(-.019, 0), (.019, 0), (.019, hs), (-.019, hs)])
    def slat(x, y, a, h0=.090, h1=1.030): p = tube([(0, 0, h0), (0, 0, h1)], None, TEAK, sec=sec * [-1, 1], up=(0, 1, 0), caps="flat" if q == 0 else None, ang=30, grain=True, uvo=g.off(4), tint=g.vary(.16, .03)).solid(); p.Q = None; return p.rz(a).move(x, y, 0)
    n = S(q, 78, 78, 0); xs = (np.arange(n) - (n - 1) / 2) * (2 * x0 - .038) / (n - 1); g.add([slat(x, yf, 0) for x in xs]); ns = 5
    for s in (1, -1):
        ys = np.linspace(yf - .0190, .015, ns); g.add([slat(s * (x0 - .003), y, -90 * s) for y in ys]); g.add(rbox((.016, .235, .940), CARC, (s * (x0 - .012), .090, .090), seg=0))
        g.add(rbox((.028, .392, .870), "steel_painted_dark", (s * (W / 2 - .034), -.204, 0), r=.003, seg=1))
    g.add(rbox((2 * x0, .018, .012), "alu_dark", (0, yf + .055, H - .052), r=.002, seg=0)); g.add(rbox((2 * x0 - .02, .011, .0035), LED, (0, yf + .055, H - .0555), seg=0))      # light under the overhang
    # foot rail
    zr, yr = .205, yf + .125; g.add(tube([(-x0 + .06, yr, zr), (x0 - .06, yr, zr)], .0190, SS, seg=S(q, 16, 8, 4), caps="round" if q == 0 else "flat", ne=3))
    for x in np.linspace(-x0 + .22, x0 - .22, 5): g.add(tube(fillet([(x, yr, zr), (x, yr - .012, zr - .028), (x, yf + hs - .004, zr - .028)], .012, 3), .0085, SS, seg=S(q, 10, 5, 3), caps=None)); g.add(lathe([(.024, 0), (.024, .003), (.020, .006), (.0085, .0065)], SS, seg=S(q, 16, 8, 4)).aim((0, 1, 0), (x, yf + hs - .001, zr - .028)))
    # work side
    zt = .900; yb = -.400; wx = 2 * (W / 2 - .020); sx, sw, sd = .62, .40, .30; syc = -.205; top = np.array([(-wx / 2, yb), (wx / 2, yb), (wx / 2, -.020), (-wx / 2, -.020)]); hole = rrect(sw, sd, .045, S(q, 5, 2, 1), (sx, syc)); hole2 = rrect(.34, .30, .045, S(q, 4, 2, 1), (-.10, syc))
    g.add(prism(top, zt - .030, zt, SS, r=.0025, seg=1, holes=[hole, hole2])); g.add(rbox((wx, .012, H - .040 - zt), SS, (0, -.026, zt - .001), seg=0))      # upstand to the bar top
    def bowl(R, depth):
        def shell(e, up):
            L = [(e, -.0295), (e, -depth + .03), (.012 + e, -depth + .008), (.035 + e, -depth)] if q == 0 else [(e, -.0295), (e, -depth + .012), (.030 + e, -depth)]
            rr = [np.c_[_o(R, d) if d else R, np.full(len(R), zt + z - (0 if up else .0014))] for d, z in L]; p = loft(rr, SS, caps=False, ang=60); c = Part(rr[-1], *_fan(len(R), rr[-1]), SS); m = np.array([R[:, 0].mean(), R[:, 1].mean(), zt - (0 if up else .5 * depth)])
            return [x if ((x.fn()[0] @ (m - x.P[x.F[0][0]])) > 0) == up else x.flip() for x in (p, c)]
        return shell(-.0030, True), shell(-.0044, False)   # undermount: 3 mm wider than the cut-out
    from furniture_outdoor_kit import _offset as _of
    def _o(R, e): return _of(np.asarray(R), e)
    def _fan(n, P): F = np.array([[0, i, i + 1, -1] for i in range(1, n - 1)]); return F, boxuv(P, F)
    g.add(bowl(hole, .17), bowl(hole2, .15)); 
    if q == 0: g.add(lathe([(0, 0), (.022, 0), (.026, .0015), (.020, .003), (0, .002)], "chrome", seg=16).move(sx, syc, zt - .170)); g.add(rbox((.340, .235, .015), "plastic_white", (.245, syc - .010, zt), r=.004, seg=2)); g.add(tube([(.150, syc - .02, zt + .0162), (.268, syc - .028, zt + .0162)], None, SS, sec=np.array([(-.012, -.0006), (.010, -.0010), (.010, .0010), (-.012, .0006)]), up=(0, 0, 1), caps="flat")); g.add(rbox((.108, .021, .015), "plastic_black", (.322, syc - .0315, zt + .0150), r=.005, seg=2))
    # tap
    tx, ty = sx, -.050; g.add(tube(fillet([(tx, ty, zt - .002), (tx, ty, zt + .285), (tx, ty - .155, zt + .285), (tx, ty - .155, zt + .205)], (0, .060, .060, 0), S(q, 6, 2, 1)), .0105, "chrome", seg=S(q, 12, 6, 3), up=(1, 0, 0))); g.add(lathe([(.026, 0), (.026, .004), (.018, .010), (.016, .050), (.0105, .052)] if q == 0 else [(.026, 0), (.016, .05)], "chrome", seg=S(q, 16, 8, 4)).move(tx, ty, zt - .001))
    if q == 0: g.add(tube([(tx + .014, ty, zt + .030), (tx + .036, ty, zt + .034), (tx + .046, ty - .010, zt + .085)], .0045, "chrome", seg=8))
    # beer tower on the counter
    bx = -.95; by = .120; g.add(lathe([(0, H - .001), (.050, H - .001), (.050, H + .004), (.038, H + .010), (.034, H + .018), (.034, H + .285), (.031, H + .294), (0, H + .296)] if q == 0 else [(.05, H), (.034, H + .02), (.034, H + .295), (0, H + .296)], "chrome", seg=S(q, 24, 10, 5)).move(bx, by, 0))
    g.add(tube([(bx - .150, by, H + .245), (bx + .150, by, H + .245)], .0290, "chrome", seg=S(q, 18, 8, 4), caps="bevel" if q == 0 else "flat", e=.006))
    for d in (-.10, 0, .10):
        g.add(tube([(bx + d, by - .020, H + .245), (bx + d, by - .058, H + .240), (bx + d, by - .068, H + .195)] if q else fillet([(bx + d, by - .020, H + .245), (bx + d, by - .062, H + .243), (bx + d, by - .070, H + .188)], .014, 3), .0075, "chrome", seg=S(q, 8, 5, 3), caps="flat")); g.add(tube([(bx + d, by - .046, H + .245), (bx + d, by - .050, H + .300), (bx + d, by - .046, H + .372)], [.0065, .0125, .0145], "plastic_white", seg=S(q, 10, 5, 3), tint=((.03, .03, .03), (.62, .10, .045), (.03, .03, .03))[int(round((d + .1) * 10))]))
    # cabinets under the work top
    g.add(rbox((wx - .03, .330, .050), CARC, (0, -.215, .0), seg=0)); g.add(rbox((wx - .05, .372, .016), "steel_painted_dark", (0, -.212, .084), seg=0)); g.add(rbox((wx - .05, .010, .790), CARC, (0, -.034, .090), seg=0)); cols = (-1.755, -1.13, -.52, .19, 1.05, 1.755)
    for x in cols: g.add(rbox((.018, .360, .7705), "steel_painted_dark", (x + (.013 if x < -1.7 else -.013 if x > 1.7 else 0), -.214, .098), r=.001, seg=0))
    fy = -.397
    def door(xa, xb, z0, z1, mat, handle=True): 
        g.add(rbox((xb - xa - .006, .018, z1 - z0 - .006), mat, ((xa + xb) / 2, fy + .009, z0 + .003), r=.002, seg=1))
        if handle and q == 0: L = min(.30, (xb - xa) * .5); g.add(tube(fillet([((xa + xb) / 2 - L / 2, fy + .002, z1 - .045), ((xa + xb) / 2 - L / 2, fy - .026, z1 - .045), ((xa + xb) / 2 + L / 2, fy - .026, z1 - .045), ((xa + xb) / 2 + L / 2, fy + .002, z1 - .045)], .007, 2), .0045, SS, seg=8, caps=None))
    door(cols[0], cols[1], .100, .868, SS); door(cols[3], (cols[3] + cols[4]) / 2, .100, .868, "laminate_dark"); door((cols[3] + cols[4]) / 2, cols[4], .100, .868, "laminate_dark"); [door(cols[4], cols[5], a, b, "laminate_dark") for a, b in ((.100, .355), (.355, .612), (.612, .868))]
    a, b = cols[1], cols[2]; fw = .034   # glass-door fridge
    for x in (a + .003 + fw / 2, b - .003 - fw / 2): g.add(rbox((fw, .030, .762), "steel_painted_dark", (x, fy + .015, .103), r=.002, seg=1))
    for z in (.103, .831): g.add(rbox((b - a - .006 - 2 * fw, .030, fw), "steel_painted_dark", ((a + b) / 2, fy + .015, z), r=.002, seg=1))
    g.add(pane((b - fw, fy + .010, .137), (a + fw, fy + .010, .137), (a + fw, fy + .010, .831), (b - fw, fy + .010, .831), "glass_door", 5))
    if q == 0: g.add(tube(fillet([(b - .020, fy + .004, .60), (b - .020, fy - .028, .60), (b - .020, fy - .028, .80), (b - .020, fy + .004, .80)], .007, 2), .0048, SS, seg=8, caps=None))
    for z in (.335, .585): g.add(rbox((b - a - .017, .300, .006), "steel_galv", ((a + b) / 2, -.205, z), seg=0)); g.add(rbox((cols[3] - cols[2] - .017, .350, .018), "steel_painted_dark", ((cols[2] + cols[3]) / 2, -.212, z), seg=0))
    rn = g.rng
    if q < 2:   # bottles in the fridge, glasses on the open shelf
        def bottle(x, y, z, r, h, m): return lathe([(0, z), (r, z), (r, z + h * .58), (r * .42, z + h * .76), (r * .38, z + h * .97), (0, z + h)] if q == 0 else [(r, z), (r, z + h * .60), (r * .36, z + h * .90)], m, seg=S(q, 7, 4, 3), ang=45).move(x, y, 0)
        for z in (.100, .341, .591):
            for i in range(6): x = a + .085 + i * .088; g.add(bottle(x + rn.uniform(-.004, .004), -.300 + rn.uniform(-.01, .01), z, .031, .205, "plastic_white").dye(((.17, .075, .025), (.055, .15, .065), (.62, .17, .04))[int(rn.integers(0, 3))]))
        for z, h, r in ((.353, .115, .034), (.603, .125, .030)) if q == 0 else ():
            for i in range(6): g.add(lathe([(r * .78, z), (r, z + h), (r * .90, z + h), (r * .70, z + .008), (0, z + .008)], "glass_partition", seg=8).move(cols[2] + .085 + i * .102, -.300, 0))
        g.add(rbox((.46, .30, .20), "wood_oak", ((cols[2] + cols[3]) / 2, -.215, .100), r=.004, seg=S(q, 1, 0, 0), grain="x"))
    return g


META = {
    "parasol_white": {"note": "p5: eight panels, wooden pole and ribs, vent cap, steel base; lowest edge 2.09"},
    "parasol_coral": {"note": "p9: coral cloth with valance, white aluminium pole with crank, cross base with four pavers; lowest edge 2.02"},
    "planter_square": {"stretch": None, "note": "p4: warm LED line in the shadow gap; mulch surface at z = 0.75 inside 0.83 x 0.83, put plants there"},
    "planter_long": {"stretch": "w", "note": "p4: warm LED line in the shadow gap; mulch surface at z = 0.65 inside 1.93 x 0.53, put plants there"},
    "roof_bar": {"stretch": "w", "note": "guests at +y (stools), staff at -y; work top 0.90 with sink, ice well, glass fridge; LED strip under the counter"},
    "bollard_light": {"note": "p14: light faces +y, panel tint fades towards the ground"},
}

if __name__ == "__main__":
    ids = sys.argv[1:] or list(META)
    for i in ids: save_asset(i, globals()[i], META[i])
