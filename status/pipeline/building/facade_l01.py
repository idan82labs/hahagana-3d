#!/usr/bin/env python3
"""bld_facade_L01.glb: envelope of floor 1, z = 0 at its finished floor (6.90): recessed glazing, terrace with edge, balustrade, columns,
soffit of the overhang and the lower edge of the block above. usage: python3 status/pipeline/building/facade_l01.py [out.glb]"""
import facade_typ as T
from facade_typ import *

Z1 = FFL["L01"]; N1 = {k: v.replace("facade_typ", "L01") for k, v in N.items()}; PX1 = "L01/proxy"
ZS = PF["overhang_L02"]["soffit_z"] - Z1                                 # soffit of the overhang
EDGE = [v - Z1 for v in PF["terrace_edge_L01"]["SW"]["z"]]               # terrace edge profile on the street side


def terrace(plan):
    """open part of the floor: slab minus enclosed floor minus solids standing on it"""
    out = Polygon(plan["slab"]["outer"]); enc = Polygon(plan["outline"]); g = out.difference(enc.buffer(.0005))
    return g


def near(a, b, tol): return math.hypot(a[0] - b[0], a[1] - b[1]) < tol


def terrace_columns(plan, area):
    """columns of L01 on the terrace; axes measured in the renders whose column the plan page leaves out are completed from the floors above"""
    cols = [c for c in plan["solids"] if c["kind"] == "column" and c.get("poly") and area.buffer(.02).contains(Polygon(c["poly"]).centroid)]; m = PF["terrace_columns_L01"]["SW"]
    for c in COM["solids"]:
        if c["kind"] != "column" or not c.get("poly"): continue
        q = Polygon(c["poly"]).centroid
        if not area.contains(q) or any(near((q.x, 0), (Polygon(o["poly"]).centroid.x, 0), 1.0) and near((0, q.y), (0, Polygon(o["poly"]).centroid.y), 2.0) for o in cols): continue
        if not any(abs(q.x - x) < .5 for x in m["x"]): continue
        w = m["size"][0] / 2; y0, y1 = m["y"]; cols.append({"id": c["id"] + "@L01", "kind": "column", "poly": [[q.x - w, y0], [q.x + w, y0], [q.x + w, y1], [q.x - w, y1]]})
    return cols


def column(K, poly, z0, z1, node, mat="fac_soffit_dark"):
    """metal-clad pier: base joint, one panel joint, softened edges"""
    p = K.part(node); r = orient(poly); g = Polygon(r); inn = orient(list(g.buffer(-.012, join_style=2).exterior.coords)[:-1]); zm = z0 + (z1 - z0) * .62
    vbar(p, WORLD, inn, z0, z1, "fac_joint", False, False)
    for a, b in ((z0 + .025, zm - .004), (zm + .004, z1 - .012)): vbar(p, WORLD, soften(r, .006), a, b, mat)


def build(out=None):
    K = Kit(); R = runs(L01); RC = runs(COM); nodes = N1; sol = [q["poly"] for q in L01["solids"] if q["kind"] == "pier" and q.get("poly")]
    panel_t = (SPAN + .001, HS - .009); panel_r = (ZS + .001, HS - .009); REC = [(0.0, ZS, "vision", "stack", "head")]; dk = dict(frame_mat=DARK)
    # ---- glazing
    SWT, NW, SWM, SE, NEM, W = (need(R, k, "L01.facade") for k in ("SW_tower", "NW", "SW_main", "SE", "NE_main", "NE_wing"))
    curtain(K, SWT, OUTER, ROWS, ("corner", "wall"), doors(SWT), blocked(SWT), panel_t, nodes, no_fin=[SWT.st[0]], room=inside(SWT, NW))
    curtain(K, NW, OUTER, ROWS, ("wall", "corner"), doors(NW), blocked(NW), panel_t, nodes, no_fin=[NW.st[-1]], room=inside(NW, None, SWT))
    corner(K, NW, SWT, OUTER, OUTER, NW.st[-1], SWT.st[0], 0, HS, nodes, inner=(0, SPAN + .004))
    for k in ("SW_lobby", "SW_slot"):
        if k in R: curtain(K, R[k], system(R[k].f), ROWS, ("wall", "wall"), doors(R[k], mat=DARK), blocked(R[k]), panel_t, nodes, **dk)
    s1, s2 = system(SWM.f), system(SE.f)
    # S corner of the recessed glazing: corner unit at the end of SW_main, SE starts without a mullion of its own
    e = end_station(SWM, SE, s1); SWM.st = [q for q in SWM.st if q <= e]; SWM.st += [e] if e - SWM.st[-1] > .30 else []; SE.st = [.045] + [q for q in SE.st if .30 < q < SE.L - .30] + [SE.L - .045]
    curtain(K, SWM, s1, REC, ("wall", "corner"), doors(SWM, mat=DARK), blocked(SWM), panel_r, nodes, no_fin=[SWM.st[-1]], room=inside(SWM, None, SE), **dk)
    curtain(K, SE, s2, REC, ("corner", "corner"), doors(SE), blocked(SE), panel_r, nodes, no_fin=[SE.st[0], SE.st[-1]], room=inside(SE, SWM, NEM))
    corner(K, SWM, SE, s1, s2, SWM.st[-1], SE.st[0], 0, ZS, nodes, stack=(True, False))
    s3, s4 = system(NEM.f), system(W.f); NEM.st = [.045] + [q for q in NEM.st if .30 < q < NEM.L - .30] + [NEM.L - .05]; W.st = [.05] + [q for q in W.st if .30 < q < W.L + .01]
    curtain(K, NEM, s3, REC, ("corner", "corner"), doors(NEM), blocked(NEM), panel_r, nodes, no_fin=[NEM.st[0], NEM.st[-1]], room=inside(NEM, SE))
    corner(K, SE, NEM, s2, s3, SE.st[-1], NEM.st[0], 0, ZS, nodes, stack=(True, False))
    curtain(K, W, s4, ROWS, ("corner", "wall"), doors(W, mat=DARK), blocked(W), panel_t, nodes, no_fin=[W.st[0]], **dk)
    d = .225; post = [NEM.P(NEM.L - .075, d, 0), NEM.P(NEM.L - .075, -.06, 0), NEM.P(NEM.L + d, -.06, 0), NEM.P(NEM.L + d, d, 0)]; vbar(K.part(nodes["frames"]), WORLD, soften(orient([q[:2] for q in post]), .004), .002, HS - .006, "alu_white")
    # ---- base below the glazing: closes the joint between paving and floor slab
    enc = Polygon(L01["outline"]); near_deck = terrace(L01).buffer(.30, join_style=2)
    for g in polys_of(enc.buffer(-.026, join_style=2).difference(enc.buffer(-.222, join_style=2)).intersection(near_deck)):
        if g.area > .01: K.part(nodes["frames"]).prism(ring_of(g), -.12, -JOINT - .0002, "fac_joint", "fac_joint", "fac_joint", [list(h.coords)[:-1] for h in g.interiors])
    # ---- N wall and screen: as on the floors above
    NA, ws = n_run(L01); sill = storey_joint(ws); n_wall(K, NA, ws, sill, HS + sill, nodes, W.b, NW.a, "N", PF["n_windows"]["lower_pane_rel"][1])
    # ---- slot frame: runs down to the lower edge of the terrace; the E pier becomes part of the main-block frame only above the terrace
    zb = PF["main_block_frame"]["bottom_z"][0] - Z1; WF = item(L01, "solids", "L01-slotframe"); pj = PF["main_block_frame"]["projection"]
    slot_frame(K, L01, EDGE[0], HS, nodes, "L01-slotframe", [], led=False, flanks=False, foot=True)
    if WF:
        xs = [q[0] for q in WF["poly"]]; yf = min(q[1] for q in WF["poly"]); FR = Run(((min(xs), yf), (max(xs), yf))); xl = min(xs) + (max(xs) - min(xs)) / 2 - .03
    E = item(L01, "solids", "L01-pier-bal-E"); x0 = x1 = None
    if E:
        xs2, ys2 = [q[0] for q in E["poly"]], [q[1] for q in E["poly"]]; column(K, E["poly"], -.02, zb, nodes["walls"]); x0, x1 = min(xs2) - .05, max(xs2)
    pier_faces(K, L01, ["L01-pier-bal-W", "L01-pier-bal-E"], 0, HS - .006, nodes)
    # ---- terrace: deck, edge, drain
    area = terrace(L01); cols = terrace_columns(L01, area); tw = item(L01, "walls", "L01-terrace-wall"); blk = [ring_of(Polygon(c["poly"]).buffer(-.03, join_style=2)) for c in cols] + sol + ([WF["poly"]] if WF and WF["poly"] not in sol else [])
    NN = R["N"]; sL = NA.s_of(NN.a); scr = Polygon([NA.xy(-.1, -.1), NA.xy(sL + .3, -.1), NA.xy(sL + .3, .402), NA.xy(-.1, .402)]); yg = R["SW_slot"].a[1] + .002
    if WF: flank(K, Run(((max(xs), yf + .30), (max(xs), yg))), .0, HS, nodes["trim"])
    so_ = [tuple(q) for q in L01["slab"]["outer"]]; i0 = min(range(len(so_)), key=lambda i: abs(so_[i][0] - min(xs)) + abs(so_[i][1] - min(q[1] for q in so_)))
    ring = so_[i0:] + so_[:i0]; edge = ring[:next(i for i, q in enumerate(ring) if i > 1 and near(q, NN.b, .6))]    # from the slot frame round to the N wall
    P = Trail(edge); clad = .055; fr = .045; body = [q for q in polys_of(area.difference(unary_union([Polygon(b).buffer(.001) for b in blk] + [scr])))]
    if tw: twp = Polygon(LineString([tw["a"], tw["b"]]).buffer(tw["t"] / 2, cap_style=2)); body = [q for g in body for q in polys_of(g.difference(twp))]
    lim = Polygon([q for q in edge]).buffer(0); inset = LineString(edge).buffer(fr, cap_style=2, join_style=2); drain = unary_union([LineString([q.a, q.b]).buffer(.085, cap_style=2) for q in (SWM, SE, NEM, W, R["SW_slot"], R["SW_lobby"]) if q])
    fl = K.part(nodes["floor"])
    for g in body:
        for h in polys_of(g.difference(inset).difference(drain)): flat_poly(fl, "deck_porcelain", h, -.015, True)
        for h in polys_of(g.difference(inset).intersection(drain)): flat_poly(fl, "steel_galv", h, -.019, True, ao(.75))
    for g in polys_of(area.difference(LineString([*edge, edge[-1]]).buffer(fr + .010, cap_style=2, join_style=2))): flat_poly(K.part(nodes["slab"]), "concrete_fair", g, -SLAB, False, ao(.8))
    tr = K.part(nodes["trim"]); zt = .02; xf = max(xs) if WF else edge[0][0]; e1 = [(xf, edge[0][1]), *edge[1:]]; P = Trail(e1); nseg = len(P.r)
    ring_sw = [(-clad, EDGE[0] + .004), (-clad, zt - .004), (-clad + .004, zt), (fr - .003, zt), (fr, zt - .003), (fr, -.017), (fr + .012, -.017), (fr + .012, EDGE[0]), (-clad + .004, EDGE[0])]
    we = [v - Z1 for v in PF["terrace_edge_L01"]["SE_NE"]["white_profile_z"]]; ring_r = [(-clad, we[0] + .004), (-clad, we[1] - .004), (-clad + .004, we[1]), (-.010, we[1]), (-.010, zt - .004), (-.006, zt), (fr - .003, zt), (fr, zt - .003), (fr, -.017), (fr + .012, -.017), (fr + .012, we[0]), (-clad + .004, we[0])]
    up = lambda a, b: a[0] == b[0] == -.010
    sweep(tr, P, ring_sw, "fac_panel", True, True, cuts=2.72, seg=[0]); sweep(tr, P, ring_r, "fac_panel", True, True, cuts=2.72, seg=list(range(1, nseg)), mats=[(up, "concrete_light")])
    zl = EDGE[0] + .095
    if WF:                                                               # LED: down the frame, round its foot, along the terrace edge
        led_v(K, FR, xl - min(xs), zl - .055, HS, 0.0, nodes["led"], w=.11, top=False, bot=True)
        hf = Run(((xl + .055, yf), (max(xs), yf))); led_h(K, hf, 0, hf.L, 0.0, zl, nodes["led"], w=.11, c0=False, c1=True)
    ye = edge[0][1] - clad; led_path(K, [(xf, ye), P.end(0, True, -clad)], 0.0, zl, nodes["led"], c0=False)
    # underside of the terrace edge strip in front of the podium glass is part of the podium soffit (bld_exterior)
    # ---- balustrades and glass screens
    rl = {w["id"]: w for w in L01["walls"] if w["kind"] == "parapet"}; g2 = lambda i: rl.get(i) or problem(f"L01: rail {i} missing")
    seq = [g2("L01-rail-" + k) for k in ("SW", "SE", "NE", "wing")]
    if all(seq):
        pts = [seq[0]["a"]] + [q["b"] for q in seq]; h = seq[0].get("h", 1.1); jx = PF["balustrade_L01"]
        ne = Run((pts[2], pts[3])); jn = [ne.s_of((x, pts[2][1])) for x in jx["panel_joints_NE_x"]]; pit = jx["panel_pitch"]
        while jn and max(jn) + pit < ne.L - .4: jn.append(max(jn) + pit)
        while jn and min(jn) - pit > .4: jn.append(min(jn) - pit)
        cut = LineString([pts[3], pts[4]]).difference(scr.buffer(.01)); end = max(lines_of(cut), key=lambda q: q.length).coords[-1]; pts[4] = end
        pts[0] = [x1 if x1 else pts[0][0], pts[0][1]]; balustrade_path(K, pts, -.015, h + .015 - .04, nodes, pit, joints=[None, None, jn, None], key="T")
    b = g2("L01-rail-bal")
    if b: Q = Run((b["a"], b["b"])); q0, q1 = clear_span(Q, 0, blk); balustrade_path(K, [Q.xy(q0), Q.xy(q1)], -.015, b.get("h", 1.1) + .015 - .04, nodes, 2.0, joints=[[Q.s_of((x, 0)) - q0 for x in PF["slot_balconies"]["glass_joints_x"]]], key="B")
    for w in L01["walls"]:
        if w["kind"] == "parapet" and "-fin-" in w["id"]:
            Q = Run((w["a"], w["b"])); balustrade_path(K, [Q.xy(.03), Q.xy(Q.L - .002)], -.015, w.get("h", 1.1) + .015 - .06, nodes, 1.1, key=w["id"])
    if any("rail-N" in k and k.endswith("-N") for k in rl): problem("L01: rail L01-rail-N is replaced by the screen wall, which runs from the ground to the top (common.json, slide-2)")
    # ---- columns, terrace wall
    for c in cols: column(K, c["poly"], -.015, ZS, nodes["walls"])
    if tw: column(K, orient(list(twp.exterior.coords)[:-1]), -.015, ZS, nodes["walls"])
    # ---- soffit of the overhang with downlights
    sw = RC["SW_main"]; slope = .25; above = Polygon(COM["outline"]).buffer(0).difference(Polygon([sw.xy(-2, -2), sw.xy(sw.L + 3, -2), sw.xy(sw.L + 3, slope), sw.xy(-2, slope)])); enc = Polygon(L01["outline"]).buffer(0); piers = [Polygon(q) for q in sol]
    rest = unary_union([q.buffer(-.020, join_style=2) for q in (*piers, *[Polygon(c["poly"]) for c in cols], *([twp] if tw else []))] + [scr]); core = [q for q in polys_of(above.difference(unary_union([enc.buffer(.02), rest])).buffer(-.03, join_style=2).buffer(.03, join_style=2)) if q.area > .5]
    ov = polys_of(unary_union([q.buffer(.25, join_style=2) for q in core]).intersection(above).difference(unary_union([enc.buffer(-.10, join_style=2), rest])).buffer(-.004, join_style=2).buffer(.004, join_style=2))      # runs 10 cm over the head of the glazing
    sf = K.part(nodes["slab"]); nej = [w["s0"] for w in openings(RC["NE"])]
    ug = unary_union(ov).buffer(-.25); lamps = []
    for q, off, step in ((SWM, -1.05, 2.72), (SE, -1.35, 2.72), (NEM, -1.45, 2.72)):
        n = int(q.L / step); lamps += [tuple(p) for p in (q.xy(q.L * (i + .5) / n, off) for i in range(n)) if ug.contains(Point(*p))]
    o = light_holes(lamps)
    for g in ov:
        for h in [v for q in tiles(g, 2.72, 1.36) for v in polys_of(q.difference(o))]:
            c = 1 - .06 * rnd("s1", round(h.centroid.x, 1), round(h.centroid.y, 1)); flat_poly(sf, "fac_soffit", h, ZS, False, (c, c, c, .8)); sf.sides("fac_soffit", ring_of(h), ZS, ZS + .012, color=(c, c, c, .5))
        flat_poly(sf, "fac_joint", g, ZS + .012, False)
    for x, y in lamps: downlight(K, x, y, ZS, nodes["lights"])
    # ---- lower edge of the block above
    zt = HS - JOINT - .002; se = RC["SE"]; zb0 = zb; V = se.a; k = pj + .0; tip = meet(sw, -pj, se, -.03); rl_ = .36; ret = se.xy(rl_, -.03); x_l = x0 if x0 else sw.a[0] - .45
    ring = [(0, zb0 + .10), (0, zt - .004), (.004, zt), (pj + .13, zt), (pj + .13, zb0), (.115, zb0), (.0, zb0 + .10)]
    band = Trail([(x_l, sw.a[1] - pj), tip, ret]); sweep(tr, butt(band, 0), ring[:-1], "fac_panel", True, True, cuts=2.72, seg=[0]); sweep(tr, band, [(0, zb0 + .10), (0, zt - .004), (.004, zt), (.030, zt), (.030, zb0 + .05), (.028, zb0 + .05)], "fac_panel", True, True, seg=[1])
    vbar(tr, WORLD, wedge(sw, se, sw.L - .9, rl_ + .10, (-pj + .02, .20), (-.008, .20)), zt - .10, zt - .003, "fac_panel")
    zled = sum(PF_led_band()) / 2 - Z1; led_path(K, band, 0.0, zled, nodes["led"])
    if E:                                                                # corner where the frame leg meets the bottom band
        xl2 = sum(PF["main_block_frame"]["left_x"]) / 2; led_v(K, Run(((x_l, sw.a[1] - pj), (x1, sw.a[1] - pj))), xl2 - x_l, zled, HS, 0.0, nodes["led"], w=.11, top=False, bot=False)
    # sloped soffit from the band back to the recess, closed at both ends
    ya, yb = sw.a[1] - pj + .115, sw.a[1] + slope; SQ = se.moved(-.012); q = [SQ.a + SQ.t * (y - SQ.a[1]) / SQ.t[1] for y in (ya, yb)]; wl_ = math.hypot(yb - ya, zb0 - ZS); sm = "fac_soffit"
    sf.quad(sm, (x_l, yb, ZS), (float(q[1][0]), yb, ZS), (float(q[0][0]), ya, zb0), (x_l, ya, zb0), [(x_l, 0), (float(q[1][0]), 0), (float(q[0][0]), wl_), (x_l, wl_)], color=ao(.85))
    fs = lambda R_, pts, m: face_poly(tr, R_, pts, 0.0, m)
    LE = Run(((x_l, yg), (x_l, ya - .115))); sy = lambda y: LE.s_of((x_l, y)); fs(LE, [(0, ZS), (sy(yb), ZS), (sy(ya), zb0), (sy(ya - .115), zb0 + .10), (sy(ya - .115), HS - .004), (0, HS - .004)], "fac_panel")
    ty = lambda y: (y - SQ.a[1]) / SQ.t[1]; sb_ = ty(yb); fs(SQ, [(ty(ya), zb0), (sb_, ZS), (sb_, zt - .06), (rl_, zt - .06), (rl_, zt), (ty(ya), zt)], "fac_soffit_dark")
    # SE: dark band with a light upper line; NE: cladding strip with bright drip edge
    lo, hi = (v - Z1 for v in PF["overhang_L02"]["SE_dark_band_z"]); lo = max(lo, ZS)
    hbar(tr, se, sb_, se.L, [(-.012, ZS - .005), (-.012, zt - .06), (.05, zt - .06), (.05, ZS - .005)], "fac_soffit_dark", True, True); hbar(tr, se, rl_, se.L, [(-.022, zt - .06), (-.022, zt), (.05, zt), (.05, zt - .06)], "alu_white", True, True)
    NE = RC["NE"]; zd = PF["overhang_L02"]["NE_cladding_bottom_z"] - Z1; t = NE.f.get("depth", .4); he = HS + storey_joint(openings(NE)); clad_wall(K, NE, zd + .12, he, [], nodes, t, first=nej)
    hbar(tr, NE, -.012, NE.L, [(-.015, zd + .004), (-.015, zd + .114), (-.011, zd + .118), (.020, zd + .118), (.020, zd), (-.011, zd)], "alu_white", True, True)
    wl = K.part(nodes["walls"]); cross(wl, NE, 0, .012, t, zd + .12, he, "clad_rear", False); cross(tr, NE, 0, .02, t, zd, zd + .12, "alu_white", False); out_e = NE.s_of(se.b); rect(wl, NE, 0, out_e, zd, he, t, "clad_rear", False); flat(wl, NE, 0, out_e, .02, t, zd, "clad_rear", False)
    # enclosed void between soffit and slab: closed towards the outside
    proxy1(K, R, RC, area, cols, ov, P, band, REC); return K


def face_poly(p, R, pts, d, mat):
    """flat upright polygon in (s, z), visible from outside"""
    v, t = triangulate(orient(pts)); p.tris(mat, [R.P(a, d, b) for a, b in v], v, t, np.tile((*R.n, 0), (len(v), 1)))


def PF_led_band():
    for s in PF["led_lines"]["path"]:
        if "L02 bottom band" in s:
            import re
            q = [float(v) for v in re.findall(r"\d+\.\d+", s)]
            if len(q) >= 2: return q[:2]
    a, b = PF["main_block_frame"]["bottom_z"]; return [(a + b) / 2, (a + b) / 2 + .16]


def tiles(g, w, h):
    """panel grid of a soffit, clipped to its outline, 8 mm joints"""
    x0, y0, x1, y1 = g.bounds; out = []
    for i in range(int((x1 - x0) / w) + 1):
        for j in range(int((y1 - y0) / h) + 1):
            q = Polygon([(x0 + i * w + .004, y0 + j * h + .004), (x0 + (i + 1) * w - .004, y0 + j * h + .004), (x0 + (i + 1) * w - .004, y0 + (j + 1) * h - .004), (x0 + i * w + .004, y0 + (j + 1) * h - .004)]).intersection(g)
            out += [v for v in polys_of(q) if v.area > .003]
    return out


def lines_of(g): return [q for q in (g.geoms if hasattr(g, "geoms") else [g]) if q.length > 0]


def proxy1(K, R, RC, area, cols, ov, P, band, REC):
    p = K.part(PX1, rt="proxy")
    for k in ("SW_tower", "NW", "SW_lobby", "SW_slot", "NE_wing"):
        if k in R: proxy_curtain(K, PX1, R[k], system(R[k].f), [(0, SPAN, "glass_facade"), (SPAN, HS, "glass_spandrel")], dark=k in ("SW_lobby", "SW_slot", "NE_wing")); rect(p, R[k], 0, R[k].L, SPAN, HS, .225, "panel_white", False)
    for k in ("SW_main", "SE", "NE_main"): proxy_curtain(K, PX1, R[k], system(R[k].f), [(0, ZS, "glass_facade")], dark=k == "SW_main")
    for q, a in ((R["N"], "plaster_white"), (R.get("N_screen") or RC["N_screen"], "clad_rear")):
        ws = openings(q); z0 = storey_joint(ws); skin(p, q, 0, q.L, z0, z0 + HS, 0, "clad_rear", ws); skin(p, q, 0, q.L, z0, z0 + HS, .4, a, ws, False)
        for w in ws:
            if a != "clad_rear": pane(p, q, w["s0"], w["s1"], w["sill"], w["head"], .2, "glass_facade", 0, ("px",))
            loop(p, q, w["s0"], w["s1"], w["sill"], w["head"], [(0, 0), (0, .2 if a != "clad_rear" else .4)], "alu_dark" if a != "clad_rear" else a)
    for g in polys_of(area.simplify(.01)): p.prism(list(g.exterior.coords)[:-1], EDGE[0], -.015, "fac_panel", "deck_porcelain", "fac_soffit", [list(h.coords)[:-1] for h in g.interiors])
    for g in ov: flat_poly(p, "fac_soffit", Polygon(g.exterior), ZS, False)
    for c in cols: p.prism(c["poly"], -.015, ZS, "fac_soffit_dark")
    sweep(p, band, [(0, .1 + PF["main_block_frame"]["bottom_z"][0] - Z1), (0, HS - .04), (.4, HS - .04), (.4, .1 + PF["main_block_frame"]["bottom_z"][0] - Z1)], "fac_panel"); NE = RC["NE"]; rect(p, NE, 0, NE.L, ZS, HS, 0, "clad_rear"); rect(p, RC["SE"], 0, RC["SE"].L, ZS, HS, 0, "fac_soffit_dark")
    for w in L01["walls"]:
        if w["kind"] == "parapet" and "rail" in w["id"]: q = Run((w["a"], w["b"])); pane(p, q, 0, q.L, 0, 1.0, 0, "glass_balustrade", 3, ("px",)); rect(p, q, 0, q.L, 1.0, 1.05, -.02, "alu_dark"); rect(p, q, 0, q.L, 1.0, 1.05, .02, "alu_dark", False)


def main():
    out = Path(sys.argv[1]) if len(sys.argv) > 1 and not sys.argv[1].startswith("-") else ROOT / "assets/geo/bld_facade_L01.glb"
    K = build(); vis = {n: p.tri_count() for n, p in K.parts.items()}; print(json.dumps(vis)); K.save(str(out)); print("visible tris", sum(v for n, v in vis.items() if "proxy" not in n), "proxy", vis.get(PX1, 0))


if __name__ == "__main__":
    main()
