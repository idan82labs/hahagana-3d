#!/usr/bin/env python3
"""bld_exterior.glb, absolute heights: retail podium with sign band, letters and lobby portal (chunk L00), roof perimeter with tower screen, parapets
and edge band (chunk L11), STATUS sign (chunk L10). Also writes data/instances/bld_exterior.json (revolving door).
usage: python3 status/pipeline/building/facade_ext.py [out.glb]"""
from facade_typ import *
from facade_l01 import EDGE, Z1, tiles, near
from shapely.affinity import scale as scale_, translate
from shapely.geometry import box
from shapely.ops import nearest_points

ZT = FFL["L11"]; ZD = FAC["door_transom"]; SB0, SB1 = FAC["sign_band"]; ZG = -.60                                       # ZG: walls continue below the plaza
G0 = {k: v.replace("facade_typ", "L00") for k, v in N.items()}; G0["signs"] = "L00/signs"; G11 = {k: v.replace("facade_typ", "L11") for k, v in N.items()}
PX0, PX11 = "L00/proxy", "L11/proxy"; LETTERS = json.loads((Path(__file__).parent / "facade_letters.json").read_text()); LOGO = read("data/brand/logo.json"); SIGN = json.loads((Path(__file__).parent / "facade_sign.json").read_text())
LED_AT = .61                                                             # height of the LED line within a band, measured on the L02 band
SIGN_T = .070                                                            # extra stroke weight of the STATUS letters, fitted to the black area in imgs_-003
SIGN_RIM = .025                                                          # how far the luminous plate stands out beyond the letters (brochure pages 3 and 25)
DOOR_H = 2.70                                                            # glass door leaves with overlight up to the shop transom (brochure p9, p10)
ZC = Z1 + EDGE[0] + .006                                                 # soffit below the terrace edge


def graft(K, S, dz=0.0, ren=lambda n: n):
    """copy the parts of kit S into K, lifted by dz"""
    for n, q in S.parts.items():
        t = K.part(ren(n), **q.extras)
        for m, b in q.b.items():
            d = t.b[m]
            for key in b:
                if key == "k": continue
                for a in b[key]: d[key].append(a + np.array([0, 0, dz]) if key == "p" else a + d["k"] if key == "i" else a)
            d["k"] += b["k"]


# ------------------------------------------------------------------ podium data
def podium():
    """-> dict of runs; from L00.json, else derived from the measured glazing line (photogrammetry) on the corners of the shared plan"""
    C = runs(COM)
    if L00.get("facade"):
        R = runs(L00); return R, C, True
    problem("data/plan/L00.json is missing: podium glazing derived from photogrammetry.json and common.json")
    g = PF["ground_floor_glass_line"]; p = PF["mullion_module"]["value"]; S = tuple(C["SW_main"].b); E = tuple(g["E_corner"]); yn = g["NE"]["y"]; xw = max(q[0] for q in L01["slab"]["outer"] if q[1] > yn + 1)
    E = (E[0], yn); W0 = tuple(C["SW_tower"].a); NS = C["N_screen"]; NN = C["N"]; w = (xw - NS.a[0]) / NS.t[0]; yw = float((NS.a + NS.t * w)[1]) - .4 / abs(NS.t[0])
    prof = COM["facade"][0]["profile"]; mk = lambda i, side, a, b, st, **k: Run({"id": i, "side": side, "kind": "curtain", "a": list(a), "b": list(b), "stations": st, "profile": prof, **k})
    L = lambda a, b: math.dist(a, b); s0 = C["SW_tower"].st[0]; sL, seL, neL, wiL = L(W0, S), L(S, E), L(E, (xw, yn)), yw - yn
    sw = [s0 + p * k for k in range(99) if s0 + p * k < sL - .70] + [sL - (C["SW_main"].L - C["SW_main"].st[-1])]
    se = [C["SE"].st[0]] + [q for q in (1.53 + p * k for k in range(99)) if q < seL - .5] + [seL - .1]
    ne = [.1] + [q for q in (E[0] - 58.44 + p * k for k in range(99)) if .5 < q < neL - .5] + [neL - .1]; wi = [.1] + [q for q in (.1 + p * k for k in range(1, 99)) if q < wiL - .35]
    D = PHO["doors"]
    out = {"SW": mk("SW", "SW", W0, S, sw, spans=[(a, b) for a, b in D["SW_double_doors"]["x"]]), "SE": mk("SE", "SE", S, E, se), "NE": mk("NE", "NE", E, (xw, yn), ne, spans=[(E[0] - b, E[0] - a) for a, b in D["NE_doors"]["x"]]),
           "NE_wing": mk("NE_wing", "SE", (xw, yn), (xw, yw), wi), "NW": mk("NW", "NW", C["NW"].a, C["NW"].b, list(C["NW"].st), spans=[(C["NW"].s_of((0, b)), C["NW"].s_of((0, a))) for a, b in D["NW_double_doors"]["y"]])}
    return out, C, False


def shop_doors(R):
    """glass doors of a podium run as one leaf per bay"""
    spans = list(R.f.get("spans") or [])
    for d in R.f.get("doors") or []:
        if d.get("kind") in ("revolving",): continue
        if "s0" in d: spans.append((d["s0"], d["s1"]))
        elif "c" in d: s = R.s_of(d["c"]); spans.append((s - d["w"] / 2, s + d["w"] / 2))
    out = []; S = sorted(R.st)
    for a, b in spans:
        bays = [(x, y) for x, y in zip(S[:-1], S[1:]) if min(b, y) - max(a, x) > .5 * min(y - x, b - a)]
        if not bays: problem(f"L00 {R.id}: door at s {a:.2f}-{b:.2f} does not fit a bay"); continue
        m = (bays[0][0] + bays[-1][1]) / 2
        for x, y in bays: out.append({"s": (x + y) / 2, "w": y - x, "h": DOOR_H, "hinge": x if (x + y) / 2 < m or len(bays) == 1 else y, "pull": 1.30, "row": 0, "glass": "glass_retail", "kind": 2, "mat": "alu_white"})
    return out


# ------------------------------------------------------------------ signs
def shapes(src): return [Polygon(s["outer"], s.get("holes") or []).buffer(0) for s in src]


def relief(p, R, geo, d0, d1, face, side, back=None, chamfer=0.0):
    """polygons in (s, z) extruded from depth d1 out to d0 (d0 < d1)"""
    for g in polys_of(geo):
        rings = [orient(list(g.exterior.coords)[:-1])] + [orient(list(h.coords)[:-1])[::-1] for h in g.interiors]
        v, t = triangulate(rings[0], [r for r in rings[1:]]); nn = (*R.n, 0)
        p.tris(face, [R.P(a, d0, b) for a, b in v], v, t, np.tile(nn, (len(v), 1)))
        if back: p.tris(back, [R.P(a, d1, b) for a, b in v], v, t[:, ::-1], np.tile((*-R.n, 0), (len(v), 1)))
        for r in rings:
            u = 0.0; q = np.array(r); n = len(q); e = np.roll(q, -1, 0) - q; le = np.linalg.norm(e, axis=1); nr = np.stack([e[:, 1], -e[:, 0]], 1) / np.maximum(le, 1e-9)[:, None]
            for i in range(n):
                j = (i + 1) % n
                if le[i] < 1e-6: continue
                a = nr[i] + nr[i - 1] if nr[i] @ nr[i - 1] > .82 else nr[i]; b = nr[i] + nr[j] if nr[i] @ nr[j] > .82 else nr[i]; a, b = a / np.linalg.norm(a), b / np.linalg.norm(b)
                w = lambda m: (float(R.t[0] * m[0]), float(R.t[1] * m[0]), float(m[1])); A, B = q[i], q[j]
                p.tris(side, [R.P(A[0], d0, A[1]), R.P(A[0], d1, A[1]), R.P(B[0], d1, B[1]), R.P(B[0], d0, B[1])], [(u, 0), (u, d1 - d0), (u + le[i], d1 - d0), (u + le[i], 0)], [[0, 1, 2], [0, 2, 3]], [w(a), w(a), w(b), w(b)]); u += le[i]


def shop_sign(K, R, text, s0, s1, z, d, node, xh=.43):
    """white channel letters, back-lit: fitted between s0 and s1, standing 24 mm off the band at depth d"""
    L = LETTERS.get(text)
    if not L: problem(f"no letters for '{text}'"); return
    k = min(xh, (s1 - s0) / L["width"]); w = L["width"] * k; x = (s0 + s1 - w) / 2; g = [translate(scale_(q, k, k, origin=(0, 0)), x, z) for q in shapes(L["shapes"])]
    p = K.part(node); body = unary_union(g); relief(p, R, body, d - .100, d - .030, "fac_letter", "alu_white", "fac_halo")
    relief(p, R, body.buffer(.010, join_style=2, mitre_limit=2).simplify(.0001), d - .030, d - .018, "fac_halo", "fac_halo")


def heavy_mark(width, t, gap):
    """letters of the STATUS mark, thickened by t on every side (built letters need more than the hairlines of the printed logo; the renders show
    the same weight), with a gap kept between letters that stand on each other. width = outer width"""
    G = [scale_(q, width - 2 * t, width - 2 * t, origin=(0, 0)) for q in shapes(LOGO["mark"])]; F = [g.buffer(t, join_style=2, mitre_limit=1.6) for g in G]; m = 2 * t
    for i in range(len(F)):
        for j in range(i + 1, len(F)):
            o = F[i].intersection(F[j])
            if o.is_empty: continue
            p, q = nearest_points(G[i], G[j]); z = (p.y + q.y) / 2; x0, _, x1, _ = o.bounds; up, lo = (i, j) if G[i].centroid.y > G[j].centroid.y else (j, i)
            F[up] = F[up].difference(box(x0 - m, z - 2.5 * t, x1 + m, z + gap / 2)); F[lo] = F[lo].difference(box(x0 - m, z - gap / 2, x1 + m, z + 2.5 * t))
    return F


def built_mark(X, Z):
    """letters of the STATUS mark as they stand on the building in all pictures: official letter shapes with heavier strokes, size and place of every
    letter from facade_sign.json; X, Z = extent of the sign"""
    out = []
    for q in SIGN["letters"]:
        m = LOGO["mark"][q["mark"]]; P = np.array(Polygon(m["outer"]).simplify(.0012).exterior.coords)[:-1]; P = np.array([p for i, p in enumerate(P) if math.dist(p, P[i - 1]) > .003]); H = [np.array(h) for h in m["holes"] if Polygon(h).area > 1e-3]
        (u0, v0), (u1, v1) = P.min(0), P.max(0); tx, tz = q["add"]; x0, x1 = (X[0] + (X[1] - X[0]) * q["box"][i] for i in (0, 2)); z0, z1 = (Z[0] + (Z[1] - Z[0]) * q["box"][i] for i in (1, 3)); a, b = (x1 - x0 - 2 * tx) / (u1 - u0), (z1 - z0 - 2 * tz) / (v1 - v0)
        if "arm" in q: r = P[:, 0] > (u0 + u1) / 2; up = r & (P[:, 1] > (v0 + v1) / 2); P[up, 1] += P[~r, 1].max() - P[r, 1].max() + q["arm"] / b
        f = lambda r: [((u - u0) * a + x0 + tx, ((v - v0) * b + z0 + tz) * tx / tz) for u, v in r]      # different widths: offset in a stretched frame
        out.append(scale_(Polygon(f(P), [f(h) for h in H]).buffer(tx, join_style=2, mitre_limit=1.6), 1, tz / tx, origin=(0, 0)))
    return out


def status_sign(K, R, node):
    """STATUS mark: black letter bodies on a slightly larger luminous back plate, on stand-offs in front of the fins"""
    m = PHO["signs"]["status_big_SW"]; zc = sum(m["z"]) / 2; th = m["thickness"]; F = sorted(R.st); off = .105; p = K.part(node)
    if SIGN["layout"] == "logo":
        sa, sb = max(q for q in F if q <= R.s_of((m["x"][0], 0))), min(q for q in F if q >= R.s_of((m["x"][1], 0)))      # spans exactly from fin to fin
        L = heavy_mark(sb - sa, SIGN_T, .040); x0, z0, x1, z1 = unary_union(L).bounds; L = [translate(q, (sa + sb) / 2 - (x0 + x1) / 2, zc - (z0 + z1) / 2) for q in L]
    else: L = built_mark([R.s_of((x, 0)) for x in m["x"]], m["z"])
    g = unary_union([q.simplify(.002) for q in L])
    relief(p, R, g, -off - th, -off - .020, "sign_black", "sign_black", "sign_black")
    halo = g.buffer(SIGN_RIM, join_style=1, quad_segs=3).simplify(.003); relief(p, R, halo, -off - .020, -off + .004, "fac_halo", "fac_halo", "fac_halo")
    n = 0                                                                # clamps on the fins that pass behind a stroke, so that nothing shows beside the letters
    for q in polys_of(g):
        a0, b0, a1, b1 = q.bounds; core = q.buffer(-.080); m0 = n
        for v in F:
            if not a0 < v < a1: continue
            for seg in lines_of(core.intersection(LineString([(v, b0), (v, b1)]))):
                lo, hi = seg.bounds[1], seg.bounds[3]
                for z in ([(lo + hi) / 2] if hi - lo < .7 else [lo + .10, hi - .10]):
                    hbar(p, R, v - .040, v + .040, [(-.012, z - .055), (.030, z - .055), (.030, z + .055), (-.012, z + .055)], "alu_dark")
                    p.tube([R.P(v, -.010, z), R.P(v, -off + .006, z)], .022, "alu_silver", seg=10, caps=False); n += 1
        if n - m0 < 2: problem(f"letter at x {a0:.2f}…{a1:.2f} has only {n - m0} stand-offs")
    px = K.part(node.split("/")[0] + "/proxy", rt="proxy")
    for q in polys_of(g.simplify(.03)):
        v, t = triangulate(list(q.exterior.coords)[:-1], [list(h.coords)[:-1] for h in q.interiors])
        for d, k, m_, o in ((-off - th, 1, "sign_black", True), (-off, -1, "fac_halo", False)): px.tris(m_, [R.P(a, d, b) for a, b in v], v, t if o else t[:, ::-1], np.tile((*(R.n * k), 0), (len(v), 1)))
    print(f"  STATUS sign: x {g.bounds[0]:.2f}…{g.bounds[2]:.2f}  z {g.bounds[1]:.2f}…{g.bounds[3]:.2f}, {len(polys_of(g))} letters, {g.area:.1f} m2, {n} stand-offs"); return g


def lines_of(g): return [q for q in (g.geoms if hasattr(g, "geoms") else [g]) if q.geom_type == "LineString" and q.length > 0]


# ------------------------------------------------------------------ podium
def build_podium(K):
    R, C, given = podium(); nd = G0; tr = K.part(nd["trim"]); NW, NN, NS = R.get("NW") or C["NW"], C["N"], C["N_screen"]; cur = {k: r for k, r in R.items() if r.f.get("kind") != "punched"}
    by = lambda side, i=0: sorted([r for r in cur.values() if r.f.get("side") == side], key=lambda r: -r.L)
    sf = PF["sign_fascia"]; slot = item(L01, "solids", "L01-slotframe"); xs = min(q[0] for q in slot["poly"]) if slot else C["SW_tower"].b[0]
    order = chain_runs([r for r in cur.values()]); bands = {}
    low = [(0.0, ZD, "retail", "base", "cap"), (ZD, SB0, "retail", "cap", "cap"), (SB0, SB1, "blank", "cap", "none")]
    room = (SB0 + .001, Z1 - SLAB - .002); info = {}
    for i, r in enumerate(order):
        side = r.f.get("side"); prev, nxt = order[i - 1], order[(i + 1) % len(order)]; e0, e1 = joint_kind(prev, r), joint_kind(r, nxt); r.e = (e0, e1); r.sys = system(r.f); info[r.id] = r
        if side == "SW" or side == "NW": continue
    for r in order:                                                      # corner stations: a fin close to both sides of a corner
        r.nf = [q for q, e in ((r.st[0], r.e[0]), (r.st[-1], r.e[1])) if e == "corner"] if r.st else []
    for i, r in enumerate(order):
        p, n = order[i - 1], order[(i + 1) % len(order)]; r.room = inside(r, p if r.e[0] != "wall" else None, n if r.e[1] != "wall" else None, r.sys.frame[1], p.sys.frame[1], n.sys.frame[1])
    span = {"SW": lambda r: (r.s_of((sf["SW"]["x"][0], 0)), min(r.L - .12, r.s_of((sf["SW"]["x"][1], 0)))), "NW": lambda r: (r.s_of((0, sf["NW"]["y"][1])), r.s_of((0, sf["NW"]["y"][0])))}
    for r in order: r.band = span[r.f.get("side")](r) if r.f.get("side") in span and r is by(r.f.get("side"))[0] else None
    free = lambda r: (lambda a, b: r.band is None or b < r.band[0] + .15 or a > r.band[1] - .15)
    for r in order:
        side = r.f.get("side"); ends = tuple("corner" if e in ("corner", "inner") else "wall" for e in r.e); dr = shop_doors(r); kw = dict(nodes=nd, no_fin=r.nf, room=r.room, free=free(r)); blk = blocked(r)
        if side == "SW":
            lo_top = r.s_of((xs, 0)); curtain(K, r, r.sys, low, ends, dr, blk, room, key="p", lids=False, **kw)
            if lo_top > .5:
                q = [s for s in r.st if s < lo_top + .02]; m = q[-1]; curtain(K, r, r.sys, [(SB1, Z1, "spandrel", "cap", "stack")], (ends[0], "corner"), (), blk, None, hi=m + .026, key="q", **kw)
                curtain(K, r, r.sys, [(SB1, ZC, "spandrel", "cap", "head")], ("corner", ends[1]), (), blk, None, lo=m - .026, key="r", nodes=nd, no_fin=[m, *r.nf], room=r.room)
            else: curtain(K, r, r.sys, [(SB1, ZC, "spandrel", "cap", "head")], ends, (), blk, None, key="r", **kw)
        elif side == "NW": portal_side(K, r, ends, dr, blk, nd, low, room, sf, free(r))
        else:
            curtain(K, r, r.sys, [*low[:2], (SB0, SB1, "spandrel", "cap", "none")], ends, dr, blk, room, key="p", lids=False, **kw); curtain(K, r, r.sys, [(SB1, ZC, "spandrel", "cap", "head")], ends, (), blk, None, key="r", **kw)
        # plinth below the plaza
        hbar(K.part(nd["walls"]), r, -.02, r.L + .02, [(.012, ZG), (r.sys.frame[1], ZG), (r.sys.frame[1], -.004), (.012, -.012)], "concrete_light", True, True)
    for i, r in enumerate(order):                                        # corner units
        n = order[(i + 1) % len(order)]
        if r.e[1] == "corner":
            street = {r.f.get("side"), n.f.get("side")} == {"NW", "SW"}; s_corner = r.f.get("side") == "SW"; zt = Z1 if street else ZC
            corner(K, r, n, r.sys, n.sys, r.st[-1], n.st[0], 0, zt, nd, blunt=None if not s_corner else .018, stack=(False, street), inner=(0, SB0 + .004))
            hbar_corner(K, r, n, nd)
            if s_corner: S = (r, n)
        elif r.e[1] == "inner": inner_corner(K, r, n, nd, 0, ZC)
    # ---- the terrace edge turns down the S corner: white frame leg with the LED line
    sw = by("SW")[0]; se = by("SE")[0]; so = [tuple(q) for q in L01["slab"]["outer"]]; c = max(so, key=lambda q: q[0] - q[1]); i = so.index(c); A, B = Run((so[i - 1], c)), Run((c, so[(i + 1) % len(so)])); w = .27; cl = .055
    ring = wedge(A, B, A.L - w, w, (-cl, .34), (-cl, .34)); vbar(tr, WORLD, soften(ring, .006), .012, Z1 + EDGE[0] + .003, "fac_panel"); vbar(tr, WORLD, wedge(A, B, A.L - w + .015, w - .015, (-cl + .015, .32), (-cl + .015, .32)), -.03, .014, "fac_joint", False, False)
    x1 = float(meet(A, -cl, B, -cl)[0]); Q = Run((A.xy(A.L - w, -cl), (x1, float(A.xy(0, -cl)[1])))); led_v(K, Q, Q.L / 2, .10, Z1 + EDGE[0] + .15, 0.0, nd["led"], w=.11, top=False, bot=True)
    # ---- sign band and shop letters
    sg = PHO["signs"]; dband = -.100; zb = sg["coffee_SW"]["baseline_z"] - (sum(sf["SW"]["z"]) / 2 - (SB0 + SB1) / 2)
    nw = by("NW")[0]; band(K, sw, *sw.band, nd, dband); band(K, nw, *nw.band, nd, dband)
    for k, t in (("coffee_SW", "coffee"), ("sandwich", "sandwich"), ("art_gallery", "art gallery"), ("barley_bree", "barley-bree"), ("biscuit", "biscuit")):
        if k in sg: shop_sign(K, sw, t, sw.s_of((sg[k]["x"][0], 0)), sw.s_of((sg[k]["x"][1], 0)), zb, dband, nd["signs"])
    if "coffee_NW" in sg: shop_sign(K, nw, "coffee", nw.s_of((0, sg["coffee_NW"]["y"][1])), nw.s_of((0, sg["coffee_NW"]["y"][0])), zb, dband, nd["signs"])
    cm = sg.get("coffee_mate_NE"); ne = by("NE")
    if cm and ne:
        r = ne[0]; s0, s1 = r.s_of((cm["panel_x"][1], 0)), r.s_of((cm["panel_x"][0], 0)); band(K, r, s0, s1, nd, -.060, pitch=9); shop_sign(K, r, "coffee mate", r.s_of((cm["text_x"][1], 0)), r.s_of((cm["text_x"][0], 0)), zb, -.060, nd["signs"])
    # ---- soffit strip between terrace edge and glazing
    out = Polygon(L01["slab"]["outer"]); pod = Polygon([p for r in order for p in (r.xy(0, r.sys.glass), r.xy(r.L, r.sys.glass))]).buffer(0); fl = Polygon([(xs - .02, -9), (200, -9), (200, 200), (-200, 200), (-200, 30), (xs - .02, 30)])
    nwall = Polygon([NS.xy(-.5, -1), NN.xy(NN.L + 1, -1), NN.xy(NN.L + 1, .401), NS.xy(-.5, .401)])
    for g in polys_of(out.buffer(-.045, join_style=2).difference(pod).intersection(fl).difference(nwall)): flat_poly(K.part(nd["slab"]), "fac_soffit", g, ZC, False, ao(.8))
    # ---- N wall with tall slots
    n0, n1 = FAC["n_window_L00"]; NA, ws = n_run(L00 if "N" in R and openings(R["N"]) else COM); ws = [dict(w, sill=n0, head=n1, open=False) for w in ws]
    top = Z1 + storey_joint(openings(NN)); wing = [r for r in order if r.e[1] == "wall" and abs(r.t[1]) > .9 and r.f.get("side") == "SE"]; xi = (wing[0].b if wing else NS.b)
    n_wall(K, NA, ws, ZG, top, nd, xi, nw.a, "N0", ZD, zs=[n1 / 3, n1 * 2 / 3], led=(.05, top))
    # ---- round steel column behind the W corner glass
    c = item(COM, "solids", "C-col-round")
    if c: steel_column(K, c["c"], c["r"], 0.0, Z1 - SLAB, nd["walls"])
    proxy0(K, order, NA, ws, top); K.part(PX0, rt="proxy").prism(ring, 0, Z1 + EDGE[0], "fac_panel"); return order, given


def chain_runs(L):
    """runs in walking order round the building: each one starts where the previous one ends"""
    L = list(L); out = [next((r for r in L if r.f.get("side") == "SW"), L[0])]; L.remove(out[0])
    while L: e = out[-1].b; n = min(L, key=lambda r: math.dist(r.a, e)); L.remove(n); out.append(n)
    return out


def joint_kind(R, Q):
    if math.dist(R.b, Q.a) > .35: return "wall"
    c = R.t[0] * Q.t[1] - R.t[1] * Q.t[0]
    return "line" if abs(c) < .05 else "corner" if c > 0 else "inner"


def inner_corner(K, R, Q, nd, z0, z1):
    """post in a concave corner of two curtain walls"""
    d, e = R.sys.frame[1] - .002, Q.sys.frame[1] - .002; r = [R.xy(R.L - .06, d), R.xy(R.L - .06, -.05), meet(R, -.05, Q, -.05), Q.xy(.06, -.05), Q.xy(.06, e), meet(R, d, Q, e)]
    vbar(K.part(nd["frames"]), WORLD, soften(orient([tuple(map(float, q)) for q in r]), .004), z0, z1, "alu_white")


def hbar_corner(K, R, Q, nd):
    """base profile round the corner post"""
    z0, z1, d = KERB; e = R.sys.cap[1]; r = [R.xy(R.st[-1], d), meet(R, d, Q, d), Q.xy(Q.st[0], d), Q.xy(Q.st[0], e), meet(R, e, Q, e), R.xy(R.st[-1], e)]
    vbar(K.part(nd["frames"]), WORLD, orient([tuple(map(float, q)) for q in r]), z0, z1, "alu_white")


def band(K, R, s0, s1, nd, d, pitch=2.72):
    """slate sign band in front of the mullions"""
    p = K.part(nd["trim"]); n = max(1, round((s1 - s0) / pitch)); cut = [s0 + (s1 - s0) * i / n for i in range(n + 1)]; e = .004; b = .036
    for i, (a, c) in enumerate(zip(cut[:-1], cut[1:])):
        x0, x1 = a + (.003 if i else 0), c - (.003 if i < n - 1 else 0); t = 1 - .12 * rnd("band", R.id, i)
        hbar(p, R, x0, x1, [(d, SB0 + e), (d + e, SB0), (b, SB0), (b, SB1), (d + e, SB1), (d, SB1 - e)], "fac_slate", True, True, (t, t, t, 1))
        if i: hbar(p, R, a - .004, a + .004, [(d + .012, SB0 + .012), (b, SB0 + .012), (b, SB1 - .012), (d + .012, SB1 - .012)], "fac_joint", False, False)


def steel_column(K, c, r, z0, z1, node, seg=64):
    """round column clad with rolled steel shells: shadow joints, recessed base"""
    p = K.part(node); cs = lambda k, z, i: (c[0] + k * math.cos(2 * math.pi * i / seg), c[1] + k * math.sin(2 * math.pi * i / seg), z); h = (z1 - z0 - .08) / 3
    def shell(k0, a, k1, b, m, col=(1, 1, 1, 1)):
        for i in range(seg):
            t0, t1 = 2 * math.pi * i / seg, 2 * math.pi * (i + 1) / seg; sl = (k0 - k1) / max(1e-9, math.hypot(k0 - k1, b - a)); ch = math.sqrt(max(0, 1 - sl * sl)); N0 = [(math.cos(t) * ch, math.sin(t) * ch, sl) for t in (t0, t1)]
            p.tris(m, [cs(k0, a, i), cs(k0, a, i + 1), cs(k1, b, i + 1), cs(k1, b, i)], [(t0 * r, a), (t1 * r, a), (t1 * r, b), (t0 * r, b)], [[0, 1, 2], [0, 2, 3]], [N0[0], N0[1], N0[1], N0[0]], col)
    shell(r - .02, z0 - .01, r - .02, z1, "fac_joint")
    for i in range(3):
        a, b = z0 + .08 + i * h + .003, z0 + .08 + (i + 1) * h - .003; shell(r - .02, a, r - .003, a, "steel_clad_column"); shell(r - .003, a, r, a + .003, "steel_clad_column"); shell(r, a + .003, r, b - .003, "steel_clad_column"); shell(r, b - .003, r - .003, b, "steel_clad_column"); shell(r - .003, b, r - .02, b, "steel_clad_column")


def portal_side(K, R, ends, dr, blk, nd, low, room, sf, free=None):
    """NW side: shop front with sign band, lobby front in clear glass, revolving door"""
    D = PHO["doors"]["NW_revolving_door"]; given = next((d for d in R.f.get("doors") or [] if d.get("kind") == "revolving"), None); c = given["c"] if given else D["centre"]; sc = R.s_of(c); py = [R.s_of((0, y)) for y in D["posts_y"]]; hw = (max(py) - min(py)) / 2; a, b = sc - hw, sc + hw
    sp = min(R.st, key=lambda q: abs(q - R.s_of((0, sf["NW"]["y"][1])))); kw = dict(nodes=nd)                               # lobby | shop
    rooms = [r for r in L00.get("rooms", []) if "lobby" in str(r.get("kind")) or "lobby" in str(r.get("id"))]
    if rooms:
        P = unary_union([Polygon(r["poly"]).buffer(.3) for r in rooms]); inside = [q for q in np.linspace(.3, R.L - .3, 80) if P.contains(Point(*R.xy(q, .40)))]
        if inside: sp = min(R.st, key=lambda q: abs(q - max(inside))) if abs(max(inside) - sp) > 1.0 else sp
    base = [(0.0, ZD, "retail", "base", "none")]
    curtain(K, R, R.sys, base, (ends[0], "wall"), dr, blk, None, lo=0, hi=a - .05, key="p", lids=False, **kw); curtain(K, R, R.sys, base, ("wall", ends[1]), dr, blk, None, lo=b + .05, key="p2", lids=False, no_fin=R.nf, **kw)
    up = [(ZD, SB0, "retail", "cap", "cap")]
    curtain(K, R, R.sys, [*up, (SB0, SB1, "retail", "cap", "cap"), (SB1, Z1 - SLAB + .04, "retail", "cap", "none"), (Z1 - SLAB + .04, Z1, "spandrel", "seal", "stack")], (ends[0], "corner"), (), blk, None, hi=sp + .026, key="u", **kw)
    curtain(K, R, R.sys, [*up, (SB0, SB1, "blank", "cap", "cap"), (SB1, Z1, "spandrel", "cap", "stack")], ("corner", ends[1]), (), blk, None, lo=sp - .026, key="v", nodes=nd, no_fin=[sp, *R.nf], free=free)
    F = K.part(nd["frames"]); f1 = R.sys.frame[1]; back = lambda q0, q1: q0[0] == q1[0] == f1 - .008; hbar(F, R, sp, R.room[1] or R.L, [(f1 - .008, room[0]), (f1, room[0]), (f1, room[1]), (f1 - .008, room[1])], "panel_white", skip=[back]); hbar(F, R, 0, sp, [(f1 - .008, Z1 - SLAB + .03), (f1, Z1 - SLAB + .03), (f1, Z1 - .009), (f1 - .008, Z1 - .009)], "panel_white", skip=[back])
    hbar(F, R, a, b, [(-.02, -.06), (f1 + .008, -.06), (f1 + .008, -.003), (-.02, -.003)], "alu_dark", False, False)      # floor plate under the drum, a little lower than the lobby floor that meets it
    # portal: posts, jamb plates, panel above, round canopy over the drum
    z0, z1 = D["canopy_z"]; m = "bronze_dark"; r = D["diameter"] / 2
    for s, x in ((a, -1), (b, 1)):
        q0, q1 = sorted((s - x * .0, s + x * .05)); vbar(F, R, soften(orient([(q0, -.060), (q1, -.060), (q1, f1 + .02), (q0, f1 + .02)]), .004), -.02, ZD - .028, m)
        j = sorted((sc + x * (r - .012), s)); vbar(F, R, [(j[0], .060), (j[1], .060), (j[1], f1 - .02), (j[0], f1 - .02)], -.02, z0, m)
    hbar(F, R, a, b, [(.030, z1 - .06), (f1, z1 - .06), (f1, ZD + .02), (.030, ZD + .02)], m, False, False); n = 3
    for i in range(n): x0, x1 = a + (b - a) * i / n + .004, a + (b - a) * (i + 1) / n - .004; panel(F, R, x0, x1, z1 + .012, ZD - .032, .012, "alu_dark", e=.003, back=.020)
    F.cyl(c, r + .050, z0 - .095, z1 - .012, m, 64, top=None, bottom=m); F.cyl(c, r + .062, z1 - .014, z1 + .008, "alu_dark", 64, top="alu_dark", bottom="alu_dark"); F.cyl(c, r + .058, z0 - .060, z0 - .035, "led_warm", 64)
    (ROOT / "data/instances").mkdir(exist_ok=True); rot = (math.degrees(math.atan2(R.n[1], R.n[0])) + 90) % 360 - 180
    if K.write: (ROOT / "data/instances/bld_exterior.json").write_text(json.dumps({"asset": "assets/furniture/revolving_door.glb", "items": [[round(float(c[0]), 3), round(float(c[1]), 3), 0, round(rot, 2), 1, 0]]}))


# ------------------------------------------------------------------ roof perimeter
def build_roof(K):
    C = runs(COM); nd = G11; tr, wl, F = K.part(nd["trim"]), K.part(nd["walls"]), K.part(nd["frames"]); SWT, NW, SWM, SE, NE, NN, NS, slot, wing = (C[k] for k in ("SW_tower", "NW", "SW_main", "SE", "NE", "N", "N_screen", "SW_slot", "NE_wing"))
    zg, zt = FAC["tower_glass_top"], LEV["tower_top"]; row = [(ZT, zg, "screen", "stack", "head")]; cap = PF["tower_cap"]; pj, dp = cap["projection"], cap["depth_behind_glass"]; di = dp - .15
    fr = item(COM, "solids", "C-slotframe-W")["poly"]; fx0, fx1, fy = min(q[0] for q in fr), max(q[0] for q in fr), min(q[1] for q in fr)
    # ---- tower screen: glass front, closed white back
    curtain(K, SWT, OUTER, row, ("corner", "wall"), nodes=nd, no_fin=[SWT.st[0]], lids=False, room=inside(SWT, NW)); curtain(K, NW, OUTER, row, ("wall", "corner"), nodes=nd, no_fin=[NW.st[-1]], lids=False, room=inside(NW, None, SWT))
    corner(K, NW, SWT, OUTER, OUTER, NW.st[-1], SWT.st[0], ZT, zg, nd, stack=(True, False), inner=(ZT, ZT + .01))
    m = meet(NW, di, SWT, di); a = meet(NW, di, NN, .4); b = SWT.xy(fx0 - SWT.a[0], di); I0, I1 = Run((a, m)), Run((m, b))
    for q in (I0, I1): rect(wl, q, 0, q.L, ZT - .01, zg + .002, 0.0, "clad_rear", False)
    zcl = zg + (zt - zg) * LED_AT                                         # LED line on the cap
    # end of the screen above the slot frame
    ld, sk = .30, .0165; vbar(tr, WORLD, soften([(fx0, fy), (fx1, fy), (fx1, fy + ld), (fx1 - sk, fy + ld), (fx1 - sk, dp), (fx0, dp)], .006, only=[0, 1]), ZT + .004, zg - .004, "fac_panel"); vbar(tr, WORLD, [(fx0 + .012, fy + .012), (fx1 - .012, fy + .012), (fx1 - .012, fy + ld), (fx1 - sk - .004, fy + ld), (fx1 - sk - .004, dp - .012), (fx0 + .012, dp - .012)], ZT - .004, zg, "fac_joint", False, False)
    flank(K, Run(((fx1, fy + ld), (fx1, dp))), ZT, zg, nd["trim"])
    led_v(K, Run(((fx0, fy), (fx1, fy))), (fx1 - fx0) / 2 - .03, ZT, zcl - .050, 0.0, nd["led"], w=.11, top=False, bot=False)
    # cap: ends at the inner face of the N wall; the LED line turns round the end of the cap onto the end face of the wall and down
    NA = Run({"id": "N_L11", "a": list(NS.a), "b": list(NN.b)}); nq = [meet(NW, d, NA, .4) for d in (-pj, dp)]; s0 = min(NW.s_of(q) for q in nq if NW.d_of(q) < 0) + .002; s0 = max(s0, *(NW.s_of(q) for q in nq))
    T0 = Trail([NW.xy(s0 + .006), NW.b, (fx1 + .0, 0.0)]); ring = [(-pj, zg + .004), (-pj, zt - .006), (-pj + .006, zt), (dp - .006, zt), (dp, zt - .006), (dp, zg + .004), (dp - .004, zg), (-pj + .004, zg)]
    sweep(tr, T0, ring, "fac_panel", True, True, cuts=2.72); vbar(tr, WORLD, orient([tuple(map(float, q)) for q in (NW.xy(s0, -pj), nq[0], nq[1], NW.xy(s0, dp))]), zg, zt, "fac_panel")
    led_path(K, [NA.xy(NA.L, .155), NA.xy(NA.L, .4), nq[0], (-pj, -pj), (fx1, -pj)], 0.0, zcl, nd["led"], c0=True, c1=False)
    # ---- N wall up to the top, both faces
    z0 = ZT + storey_joint(openings(NN)); zn = FAC["n_parapet_top"]
    jn = [w["s0"] for w in n_run(COM)[1]]; clad_wall(K, NA, z0, zn - .012, [], nd, .4, first=jn, pitch=float(np.median(np.diff(jn))), key="par", zs=[(z0 + zn) / 2]); wall_core(K, NA, z0, zn - .012, [], nd, .4, 0, NA.L, ext=[(0, NA.L)], end0="clad_rear", end1="clad_rear"); hbar(tr, NA, -.025, NA.L + .002, [(-.030, zn - .055), (-.030, zn - .004), (-.026, zn), (.426, zn), (.430, zn - .004), (.430, zn - .055), (.418, zn - .055), (.418, zn - .014), (-.018, zn - .014), (-.018, zn - .055)], "alu_white")
    led_v(K, Run((NA.xy(NA.L, 0), NA.xy(NA.L, .4))), .2, z0, zcl - .055, 0.0, nd["led"], w=.09, top=False, bot=False)
    # ---- NE parapet and parapet over the wing balconies
    zp = FAC["ne_parapet_top"]; B = item(COM, "rooms", "C-balcony-asg"); xw = max(q[0] for q in B["poly"]); sW = NE.s_of((xw, 0)); t = .4; jm = [w["s0"] for w in openings(NE)]
    zj = ZT + storey_joint(openings(NE)); clad_wall(K, NE, zj, zp - .010, [], nd, t, first=jm, pitch=(jm[-1] - jm[0]) / (len(jm) - 1), s_end=sW, key="par"); wy = float(NS.a[1] + NS.t[1] * (xw - NS.a[0]) / NS.t[0]) - .4 / abs(NS.t[0]); WP = Run({"id": "wingpar", "a": [xw, float(NE.a[1])], "b": [xw, wy]})
    clad_wall(K, WP, ZT + .02, zp - .010, [], nd, .30, first=[k * WP.L / 5 for k in range(5)], pitch=WP.L / 5, key="wp")
    cross(wl, NE, 0, .012, t, zj - .004, zp - .01, "clad_rear", False); xi = wing.xy(0, .225)[0]; NI = Run((NE.xy(0, t), NE.xy(NE.s_of((xi, 0)), t)))
    rect(wl, NI, 0, NI.L, ZT - .01, zp - .008, 0.0, "clad_rear", False)
    # trough above the balconies: inner wall on the `inner` line, gravel, outer parapet
    yi = float(NI.a[1]); yn = lambda x: float(NS.a[1] + NS.t[1] * (x - NS.a[0]) / NS.t[0]) - .4 / abs(NS.t[0]); W2 = Run(((xi, yi), (xi, yn(xi)))); th = .25
    rect(wl, W2, 0, W2.L, ZT - .01, zp - .008, 0.0, "clad_rear", False); W3 = Run(((xi + th, yi + t), (xi + th, yn(xi + th)))); rect(wl, W3, 0, W3.L, ZT + .0, zp - .008, 0.0, "clad_rear"); W4 = Run(((xw - .30, float(NE.a[1])), (xw - .30, yn(xw - .30)))); rect(wl, W4, 0, W4.L, ZT, zp - .008, 0.0, "clad_rear", False)
    rect(wl, Run(((xw, float(NE.a[1])), (xi, float(NE.a[1])))), 0, xw - xi, ZT, zp - .008, 0.0, "clad_rear"); g = Polygon([(xi + th, float(NE.a[1])), (xw - .30, float(NE.a[1])), (xw - .30, yn(xw - .30)), (xi + th, yn(xi + th))]); flat_poly(K.part(nd["floor"]), "gravel", g, ZT + .06, True)
    # copings
    cop = lambda r, s0, s1, d0, d1: hbar(tr, r, s0, s1, [(d0, zp - .055), (d0, zp - .004), (d0 + .004, zp), (d1 - .004, zp), (d1, zp - .004), (d1, zp - .055), (d1 - .012, zp - .055), (d1 - .012, zp - .012), (d0 + .012, zp - .012), (d0 + .012, zp - .055)], "alu_white")
    cop(NE, -.03, NE.s_of((xi - .03, 0)), -.030, t + .030); cop(WP, t + .032 - .4 + .004 + .02, WP.L - .002, -.030, .330); cop(W3, .034, W3.L - .002, -.030, th + .030)
    # soffit and edge of the roof slab above the topmost wing balcony
    S = Kit(); q = orient(B["poly"]); ys = sorted(v[1] for v in q if abs(v[0] - xw) < .01); E = Run(((xw, ys[0]), (xw, ys[-1]))); n = 5; xc = (xw + wing.a[0]) / 2
    balcony(S, E, q, [], None, nd, z_bot=-.50, dark=.15, lights=[(xc, ys[0] + (ys[-1] - .3 - ys[0]) * (i + .5) / n) for i in range(n)], key="roof", glazing=C["NE_wing"], z_top=-.02); graft(K, S, ZT)
    # ---- roof band of the main block
    rb = PF["roof_band"]; zb0, zb1 = rb["z"]; pr = rb["projection"] + .003; x0 = PF["main_block_frame"]["left_x"][0]; pier = item(COM, "solids", "C-pier-bal-E")["poly"]; px1 = max(q[0] for q in pier); x0 = min(x0, min(q[0] for q in item(COM, "solids", "C-slotframe-E")["poly"])) if item(COM, "solids", "C-slotframe-E") else x0
    ds = -.030; tip = meet(SWM, -pr, SE, ds); up = ZT + .004; inn = .225
    lr = [(0, zb0 + .004), (.004, zb0), (pr - .002, zb0), (pr - .002, up), (pr + inn, up), (pr + inn, zb1), (.004, zb1), (0, zb1 - .004)]
    sweep(tr, butt(Trail([(x0, -pr), tip, SE.xy(.42, ds)]), 0), lr, "fac_panel", True, False, cuts=2.72, seg=[0]); ls = [(0, zb0 + .004), (.004, zb0), (-ds - .002, zb0), (-ds - .002, up), (-ds + inn, up), (-ds + inn, zb1), (.004, zb1), (0, zb1 - .004)]
    P = Trail([(x0, -pr), tip, SE.xy(SE.L, ds)]); zj = ZT - .12
    sweep(tr, P, ls, "fac_panel", False, True, cuts=2.72, seg=[1]); hbar(tr, SE, .5, SE.L, [(ds - .002, zj - .008), (ds - .002, zj + .008), (ds + .004, zj + .008), (ds + .004, zj - .008)], "fac_joint", False, False)
    led_path(K, [(x0, -pr), tip, SE.xy(.42, ds)], 0.0, ZT - .055, nd["led"], c0=True)
    # ---- slot: set-back beam, caps of the piers
    sb = .08; hbar(tr, slot, 0, slot.L, [(-sb, zb0 + .004), (-sb + .004, zb0), (-.002, zb0), (-.002, up), (inn, up), (inn, zb1), (-sb + .004, zb1), (-sb, zb1 - .004)], "fac_panel")
    yb = float(slot.a[1]) + inn; vbar(tr, WORLD, [(x0, inn), (px1 + .0, inn), (px1 + .0, yb), (x0, yb)], ZT - .004, zb1, "fac_panel"); vbar(tr, WORLD, [(fx0, dp + .0), (fx1, dp + .0), (fx1, yb), (fx0, yb)], ZT - .004, zb1, "fac_panel")
    slot_roof(K, slot, nd, sb, zb1 - ZT)
    proxy11(K, C, zg, zt, pj, dp, di, I0, I1, NA, z0, zn, zp, xw, xi, sW, WP, lr, ls, P, x0, pr); return C


def slot_roof(K, slot, nd, sb, top):
    """Roof over the topmost balcony beside the tower: a high white band just behind the light frame and a flat wooden soffit up to the panes. Not in any plan; measured with the solved cameras of two website
    pictures (img02, slide-7): front .15 to .30 behind the glass plane, from .80 below to .12 above the deck; the brochure (p7) shows the same, p3 and img04 draw the front 1 m further back.
    Everything is in the node of the lamps, which has no light map, and has inner sides: so the surfaces around it keep the places they have there."""
    q, _ = slot_balcony()
    if not q: return
    y0, zb = .20, -.80; a, b = min(v[0] for v in q), max(v[0] for v in q); sol = solid_polys(COM, "C-pier-bal-W", "C-pier-bal-E", "C-slotframe-W", "C-slotframe-E"); E = Run(((a, y0), (b, y0))); s0, s1 = clear_span(E, .02, sol); ye = float(slot.a[1]); n = 4
    box_ = [(a, y0), (b, y0), (b, ye), (a, ye)]; W = Kit(); one = {k: nd["lights"] for k in nd}
    balcony(W, E, box_, sol, None, one, z_top=-.02, z_bot=zb, lights=[(a + s0 + (s1 - s0) * (i + .5) / n, LAMP_Y) for i in range(n)], key="slotroof", kerb=top, glazing=slot, deck="gravel")
    for g in poly_diff(box_, sol): flat_poly(W.part(nd["lights"]), "fac_joint", g, -.034, False); flat_poly(W.part(nd["lights"]), "fac_joint", g, zb + .036, True)
    graft(K, W, ZT); p = K.part(PX11, rt="proxy"); x0, x1 = a + s0, a + s1; p.prism([(x0, y0), (x1, y0), (x1, ye), (x0, ye)], ZT + zb + .02, ZT + top, "fac_panel", "gravel", "fac_soffit"); flat(p, slot, 0, slot.L, 0, system(slot.f).glass, ZT + zb + .02, "fac_soffit", False)


def proxy0(K, order, NA, ws, top):
    p = K.part(PX0, rt="proxy")
    for r in order:
        side = r.f.get("side"); zt = Z1 if side == "NW" else ZC; proxy_curtain(K, PX0, r, r.sys, [(0.0, ZD, "glass_retail"), (ZD, SB0, "glass_retail"), (SB0, zt, "glass_spandrel" if side != "NW" else "glass_facade")])
        if side == "SW": rect(p, r, 1.4, r.L - .3, SB0, SB1, -.1, "fac_slate"); flat(p, r, 1.4, r.L - .3, -.1, .1, SB0, "fac_slate", False); flat(p, r, 1.4, r.L - .3, -.1, .1, SB1, "fac_slate", True)
    skin(p, NA, 0, NA.L, ZG, top, 0, "clad_rear", ws); skin(p, NA, 0, NA.L, 0, top, .4, "plaster_white", ws, False)
    for w in ws: pane(p, NA, w["s0"], w["s1"], w["sill"], w["head"], .2, "glass_facade", 0, ("px",)); loop(p, NA, w["s0"], w["s1"], w["sill"], w["head"], [(0, 0), (0, .2)], "alu_dark")


def proxy11(K, C, zg, zt, pj, dp, di, I0, I1, NA, z0, zn, zp, xw, xi, sW, WP, lr, ls, P, x0, pr):
    p = K.part(PX11, rt="proxy"); B = item(COM, "rooms", "C-balcony-asg")
    if B:                                                                    # roof over the topmost balcony of the wing with the beam behind its edge, as in facade_typ
        zb = ZT - SLAB - .012; xm = max(v[0] for v in B["poly"]); ys = [v[1] for v in B["poly"] if abs(v[0] - xm) < .01]; p.prism(B["poly"], zb, ZT - .02, "fac_soffit_dark", "gravel", "fac_soffit"); flat(p, C["NE_wing"], 0, C["NE_wing"].L, 0, system(C["NE_wing"].f).glass, zb, "fac_soffit", False)
        p.prism([(xm - .3, min(ys)), (xm - .08, min(ys)), (xm - .08, max(ys)), (xm - .3, max(ys))], ZT - .5, zb, "fac_beam", None, "fac_beam")
    for r in (C["SW_tower"], C["NW"]): proxy_curtain(K, PX11, r, OUTER, [(ZT, zg, "glass_facade")]); rect(p, r, 0, r.L, ZT, zg, .217, "fac_screen_back")
    for q in (I0, I1): rect(p, q, 0, q.L, ZT, zg, 0, "clad_rear", False)
    sweep(p, Trail([C["NW"].a, C["NW"].b, (max(q[0] for q in item(COM, "solids", "C-slotframe-W")["poly"]), 0.0)]), [(-pj, zg), (-pj, zt), (dp, zt), (dp, zg)], "fac_panel")
    for d, o in ((0, True), (.4, False)): rect(p, NA, 0, NA.L, z0, zn, d, "clad_rear", o)
    flat(p, NA, 0, NA.L, 0, .4, zn, "alu_white"); NE = C["NE"]; rect(p, NE, 0, sW, ZT, zp, 0, "clad_rear"); rect(p, NE, 0, NE.s_of((xi, 0)), ZT, zp, .4, "clad_rear", False); flat(p, NE, 0, sW, 0, .4, zp, "alu_white"); rect(p, WP, 0, WP.L, ZT - .15, zp, 0, "clad_rear"); flat(p, WP, 0, WP.L, 0, xw - xi, zp, "clad_rear")
    sweep(p, P, [(0, lr[0][1]), (pr - .002, lr[0][1]), (pr + .2, lr[-1][1]), (0, lr[-1][1])], "fac_panel", seg=[0]); sweep(p, P, [(0, ls[0][1]), (.03, ls[0][1]), (.2, ls[-1][1]), (0, ls[-1][1])], "fac_panel", seg=[1])


def main():
    out = Path(sys.argv[1]) if len(sys.argv) > 1 and not sys.argv[1].startswith("-") else ROOT / "assets/geo/bld_exterior.glb"
    K = Kit(); K.write = len(sys.argv) < 2 or "--write" in sys.argv; build_podium(K); C = build_roof(K); status_sign(K, C["SW_tower"], "L10/signs")
    vis = {n: p.tri_count() for n, p in K.parts.items()}; print(json.dumps(vis)); K.save(str(out)); print("visible tris", sum(v for n, v in vis.items() if "proxy" not in n), "proxy", sum(v for n, v in vis.items() if "proxy" in n)); return K


if __name__ == "__main__":
    main()
