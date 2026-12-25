"""Envelope parts shared by the storeys: data access, punched walls, balconies, slot frame, light proxies for ray-traced reflections."""
from facade_lib import *
from shapely.geometry import LineString, Polygon, Point
from shapely.ops import unary_union

LEV = read("data/levels.json"); FAC = LEV["facade"]; FFL = {l["id"]: l["ffl"] for l in LEV["levels"]}
HS, SLAB, CEIL = LEV["storey"], LEV["slab"], LEV["ceiling"]; SPAN = FAC["spandrel_rel"][0]
COM = read("data/plan/common.json"); L01 = read("data/plan/L01.json"); L00 = read("data/plan/L00.json", {}); PHO = read("data/photogrammetry.json")
PF = PHO["facade"]


def runs(plan):
    out = {}
    for f in plan.get("facade", []):
        try: out[f["id"]] = Run(f)
        except Exception as e: problem(f"{plan.get('level')}: facade run {f.get('id')}: {e}")
    return out


def need(d, key, where):
    if key not in d: raise SystemExit(f"{where}: '{key}' missing")
    return d[key]


def item(plan, lst, id_, optional=False):
    q = next((o for o in plan.get(lst, []) if o.get("id") == id_), None)
    if q is None and not optional: problem(f"{plan.get('level')}: {lst} '{id_}' missing")
    return q


def blocked(R):
    b = R.f.get("blocked") or []
    return [tuple(q) for q in (b if b and isinstance(b[0], (list, tuple)) else [b] if b else [])]


def doors(R, h=None, **k):
    out = []
    for d in R.f.get("doors") or []:
        s = R.s_of(d["c"])
        if not -.5 < s < R.L + .5 or abs(R.d_of(d["c"])) > .6: problem(f"{R.id}: door {d.get('id')} is not on its run (s={s:.2f}, d={R.d_of(d['c']):.2f})"); continue
        out.append({"s": s, "w": d["w"], "h": h or d.get("h") or 2.35, "hinge": R.s_of(d["hinge"]) if d.get("hinge") else s, "id": d.get("id"), **k})
    return out


def grid(R, breaks, lo, hi, step=None):
    q = sorted({round(v, 4) for v in [lo, hi, *breaks] if lo - 1e-6 <= v <= hi + 1e-6}); return q


# ------------------------------------------------------------------ punched walls
def window(K, R, s0, s1, sill, head, nodes, key, sash="fixed", transom=None, floor=0.0, frame=(.125, .275), inner=.40, rev="alu_dark", lining=True, glass="glass_facade", kind=0, spandrel=None):
    """deep dark aluminium window in a punched wall: metal-lined outer reveal, 50 mm legs, optional transom and operable sash, sill flashing"""
    G, F = K.part(nodes["glass"]), K.part(nodes["frames"]); d0, d1 = frame; gl = d0 + .100; t = .050; m = "alu_dark"
    # outer reveal: lining with a narrow flange lying on the cladding
    loop(F, R, s0, s1, sill, head, [(-.010, .002), (-.010, -.003), (-.002, -.004), (0, -.002), (0, d0 + .002)], rev, ao(.9))
    # frame ring, outside and inside
    loop(F, R, s0, s1, sill, head, [(0, d0), (t - .004, d0), (t, d0 + .004), (t, gl - .004)], m)
    loop(F, R, s0, s1, sill, head, [(t, gl + .004), (t, d1 - .004), (t - .004, d1), (0, d1)], m)
    # inner reveal down to the floor
    lo = max(sill, floor); W = K.part(nodes["walls"])
    for s, plus in ((s0, True), (s1, False)): cross(W, R, s, d1 - .002, inner, lo, head, "plaster_white", plus, ao(.92))
    flat(W, R, s0, s1, d1 - .002, inner, head, "plaster_white", False, ao(.9)); flat(F, R, s0, s1, d1 - .002, inner, lo + .001, "alu_silver", True)
    if sill < floor - .06:                                               # frame passes the slab edge: closed dark zone below the floor
        rect(F, R, s0, s1, sill, floor, gl + .045, "fac_joint", True); rect(F, R, s0, s1, sill, floor, d1 - .001, "fac_joint", False)
        flat(F, R, s0, s1, gl + .045, d1, floor - .003, "fac_joint", True); hbar(F, R, s0 + t, s1 - t, [(gl + .010, floor - .004), (d1 - .001, floor - .004), (d1 - .001, floor + .050), (gl + .010, floor + .050)], m, False, False)
    rows = [(sill + t, head - t)]
    if transom:
        zt = floor + transom; h = .032; rows = [(sill + t, zt - h), (zt + h, head - t)]
        hbar(F, R, s0 + t - .001, s1 - t + .001, [(d0 + .003, zt - h + .003), (d0 + .006, zt - h), (d1 - .006, zt - h), (d1 - .003, zt - h + .003), (d1 - .003, zt + h - .003), (d1 - .006, zt + h), (d0 + .006, zt + h), (d0 + .003, zt + h - .003)], m, False, False)
    for j, (a, b) in enumerate(rows):
        o = 0.0
        if sash == "vent" and j == len(rows) - 1:                         # tilt-and-turn sash
            o = .046
            loop(F, R, s0 + t, s1 - t, a, b, [(-.006, d0 + .022), (-.006, d0 + .010), (-.003, d0 + .007), (o - .004, d0 + .007), (o, d0 + .011), (o, gl - .004)], m)
            loop(F, R, s0 + t, s1 - t, a, b, [(o, gl + .004), (o, d1 + .010), (o - .004, d1 + .014), (-.012, d1 + .014), (-.015, d1 + .011), (-.015, d1 - .001)], m)
            zc = a + min(1.05, (b - a) * .5); x = s1 - t - .02
            hbar(F, R, x - .013, x + .013, [(d1 + .012, zc - .035), (d1 + .024, zc - .035), (d1 + .024, zc + .035), (d1 + .012, zc + .035)], "handrail_steel"); hbar(F, R, x - .105, x + .010, [(d1 + .024, zc - .009), (d1 + .046, zc - .009), (d1 + .046, zc + .009), (d1 + .024, zc + .009)], "handrail_steel")
        x0, x1, y0, y1 = s0 + t + o, s1 - t - o, a + o, b - o
        pane(G, R, x0 - .003, x1 + .003, y0 - .003, y1 + .003, gl, glass, kind, (key, j))
        bead(F, R, x0, x1, y0, y1, gl)
    # sill flashing with drip edge
    hbar(F, R, s0 + .002, s1 - .002, [(d0 + .004, sill + .026), (-.030, sill + .008), (-.034, sill + .004), (-.034, sill - .022), (-.031, sill - .022), (-.031, sill + .002), (-.004, sill + .005), (d0 + .004, sill + .022)], m)


def openings(R):
    """windows of a punched wall: position and width from the plan, sill and head as measured (levels.json, facade)"""
    w = []; z = FAC.get({"NE": "ne_window_rel", "N": "n_window_rel", "N_screen": "n_window_rel"}.get(R.id))
    for q in R.f.get("windows") or []:
        if z: q = dict(q, sill=z[0], head=z[1])
        if not (q["s1"] - q["s0"] > .2 and q["head"] > q["sill"]): problem(f"{R.id}: window {q}"); continue
        w.append(q)
    return w


def storey_joint(ws):
    """height of the storey joint of a punched wall relative to the floor: the lowest sill, so that no window is cut in two"""
    return min([w["sill"] for w in ws] + [0])


def hole(ws):
    return lambda s, z: any(w["s0"] < s < w["s1"] and w["sill"] < z < w["head"] for w in ws)


def skin(p, R, s0, s1, z0, z1, d, mat, ws, out=True, extra_s=(), color=None, extra_z=()):
    """plain wall face with openings; one common grid, so there are no T-junctions"""
    S = grid(R, [v for w in ws for v in (w["s0"], w["s1"])] + list(extra_s), s0, s1); Z = grid(R, [v for w in ws for v in (w["sill"], w["head"])] + list(extra_z), z0, z1); H = hole(ws)
    for a, b in zip(S[:-1], S[1:]):
        for lo, hi in zip(Z[:-1], Z[1:]):
            if not H((a + b) / 2, (lo + hi) / 2): rect(p, R, a, b, lo, hi, d, mat, out, color)


def clad_wall(K, R, z0, z1, ws, nodes, t=.40, mat="clad_rear", s_end=None, first=None, pitch=None, key="", zs=()):
    """rainscreen of large panels (NE): joints at the E jamb of every window and at head and sill lines"""
    p = K.part(nodes["walls"]); L = s_end or R.L; j = [w["s0"] for w in ws] or list(first or [])
    if len(j) > 1: pitch = pitch or (j[-1] - j[0]) / (len(j) - 1)
    if j and pitch:
        while j[0] - pitch > .4: j.insert(0, j[0] - pitch)
        while j[-1] + pitch < L - .4: j.append(j[-1] + pitch)
    ZW = sorted({v for w in ws for v in (w["sill"], w["head"]) if z0 < v < z1}); Z = grid(R, [*ZW, *zs], z0, z1); H = hole(ws)
    for lo, hi in zip(Z[:-1], Z[1:]):
        row = [w for w in ws if w["sill"] <= lo + 1e-6 and w["head"] >= hi - 1e-6]; S = sorted({0.0, L, *[q for q in j if 0 < q < L], *[v for w in row for v in (w["s0"], w["s1"])]})
        cells = [(a, b) for a, b in zip(S[:-1], S[1:]) if not any(w["s0"] - 1e-6 <= a and b <= w["s1"] + 1e-6 for w in row)]
        for a, b in cells:
            tn = 1 - .025 * rnd(R.id, key, round(a, 2), round(lo, 2)); g = .003
            panel(p, R, a + (g if a > 0 else 0), b - (g if b < L else 0), lo + g, hi - g, 0.0, mat, e=.003, back=.016, color=(tn, tn, tn, 1))
            loop(p, R, a, b, lo, hi, [(0, .015), (g + .001, .015)], "fac_joint")
    return j


def wall_core(K, R, z0, z1, ws, nodes, t, s0, s1, inner_mat="plaster_white", ext=(), end0=None, end1=None, lids=True, mat="clad_rear", inner_z=None):
    """back side, ends and lids of a solid wall; ext = [(s0, s1)] parts of the back side that are outdoors (get `mat`)"""
    p = K.part(nodes["walls"]); iz = inner_z or (z0, z1); cuts = sorted({s0, s1, *[v for e in ext for v in e]})
    for a, b in zip(cuts[:-1], cuts[1:]):
        o = any(e[0] - 1e-6 <= a and b <= e[1] + 1e-6 for e in ext); skin(p, R, a, b, *(iz if not o else (z0, z1)), t, mat if o else inner_mat, [w for w in ws if w["s1"] > a and w["s0"] < b], False)
    if end0: cross(p, R, s0, .012 if mat == "clad_rear" else 0, t, z0, z1, end0, False)
    if end1: cross(p, R, s1, .012 if mat == "clad_rear" else 0, t, z0, z1, end1, True)
    if lids:
        S = grid(R, [v for w in ws for v in (w["s0"], w["s1"])], s0, s1)
        for a, b in zip(S[:-1], S[1:]):
            m = (a + b) / 2
            if not hole(ws)(m, z1 - .001): flat(p, R, a, b, .013, t, z1 - .001, "concrete_light", True)
            if not hole(ws)(m, z0 + .001): flat(p, R, a, b, .013, t, z0 + .001, "concrete_light", False)


# ------------------------------------------------------------------ slabs in the open
def clear_span(R, d, solids, lo=0.0, hi=None):
    """longest free stretch of the line at depth d between solids"""
    hi = R.L if hi is None else hi; g = LineString([R.xy(lo, d), R.xy(hi, d)])
    if solids: g = g.difference(unary_union([Polygon(q).buffer(1e-4) for q in solids]))
    g = max(g.geoms, key=lambda q: q.length) if hasattr(g, "geoms") else g; s = sorted(R.s_of(q) for q in (g.coords[0], g.coords[-1])); return s


def soffit(K, polys, z, nodes, mat="fac_soffit", R=None, step=2.0, gap=.008, up=.012, lights=(), on=None):
    """panelled soffit below a slab: joints across the run direction every `step` metres. on = polygon behind it into which every panel goes on, in the node of the lamps, which has no light map, and with an
    upper side: so the surfaces around it keep the places they have there (bake/adopt.py --extend gives the pieces the light of their panel)"""
    p = K.part(nodes["slab"]); o = light_holes(lights)
    for g in polys:
        for h in [v for q in split_strips(g, R, step, gap) for v in (polys_of(q.difference(o)) if o else [q])]:
            col = 1 - .05 * rnd("soffit", round(h.centroid.x, 1), round(h.centroid.y, 1)); flat_poly(p, mat, h, z, False, (col, col, col, .82), math.atan2(R.t[1], R.t[0]) if R else 0)
            q = ring_of(h); p.sides(mat, q, z, z + up, color=(col, col, col, .5))
            if on is not None:
                s = [R.s_of(v) for v in q]
                for w in polys_of(on.intersection(Polygon([R.xy(min(s), -9), R.xy(max(s), -9), R.xy(max(s), 9), R.xy(min(s), 9)]))): flat_poly(K.part(nodes["lights"]), mat, w, z, False, (col, col, col, .82), math.atan2(R.t[1], R.t[0]))
        flat_poly(p, "fac_joint", g, z + up, False)
    if on is not None:
        for side in (False, True): flat_poly(K.part(nodes["lights"]), "fac_joint", on, z + up, side)


def ring_of(g): return ccw(list(g.exterior.coords)[:-1])


def split_strips(g, R, step, gap):
    if R is None: return [g]
    s = [R.s_of(q) for q in g.exterior.coords]; lo, hi = min(s), max(s); n = max(1, round((hi - lo) / step)); out = []
    for i in range(n):
        a, b = lo + (hi - lo) * i / n + (gap / 2 if i else -1), lo + (hi - lo) * (i + 1) / n - (gap / 2 if i < n - 1 else -1)
        q = g.intersection(Polygon([R.xy(a, -90), R.xy(b, -90), R.xy(b, 90), R.xy(a, 90)]))
        out += [v for v in (q.geoms if hasattr(q, "geoms") else [q]) if v.area > .002 and v.geom_type == "Polygon"]
    return out


def balcony(K, R, poly, solids, rail, nodes, z_top=-.015, z_bot=-.45, face="fac_panel", led=None, dark=None, lights=(), joints=None, pitch=2.0, h=1.10, panel_step=2.0, key="", ends=(False, False), kerb=.02, glazing=None, deck="deck_porcelain"):
    """balcony slab with paving, white edge profile (optional LED line), panelled soffit, downlights and balustrade.
    R = front edge (outside on the right), rail = (a, b) centre line of the balustrade, glazing = run of the curtain wall behind: the soffit goes on between its mullions up to the panes"""
    F, T, S = K.part(nodes["floor"]), K.part(nodes["trim"]), K.part(nodes["slab"]); s0, s1 = clear_span(R, .02, solids); fr = .045
    body = [g for g in poly_diff(poly, solids)]
    strip = Polygon([R.xy(-1, -1), R.xy(R.L + 1, -1), R.xy(R.L + 1, fr), R.xy(-1, fr)])
    for g in [q for g in body for q in polys_of(g.difference(strip))]: flat_poly(F, deck, g, z_top, True, uv_rot=math.atan2(R.t[1], R.t[0]), uv_org=R.xy(s0, fr))
    # edge profile: capping kerb, fascia, drip lip
    if dark is None: zf = z_bot
    else: zf = -dark
    ring = [(0, zf + .004), (0, kerb - .005), (.005, kerb), (fr - .003, kerb), (fr, kerb - .003), (fr, z_top - .002), (fr + .012, z_top - .002), (fr + .012, zf), (.004, zf)]
    n = max(1, round((s1 - s0) / panel_step)); cut = [s0 + (s1 - s0) * i / n for i in range(n + 1)]
    for i, (a, b) in enumerate(zip(cut[:-1], cut[1:])):
        g0, g1 = (.002 if i else 0), (.002 if i < n - 1 else 0); hbar(T, R, a + g0, b - g1, ring, face, True, True)
        if i: hbar(T, R, a - .003, a + .003, [(.010, zf + .01), (.010, kerb - .008), (fr, kerb - .008), (fr, zf + .01)], "fac_joint", False, False)
    if dark is not None:                                                 # deep bronze beam, set back below the white edge
        ds, bw = .080, .220; hbar(T, R, s0, s1, [(ds, z_bot + .004), (ds, zf + .002), (ds + bw, zf + .002), (ds + bw, z_bot + .004), (ds + bw - .004, z_bot), (ds + .004, z_bot)], "fac_beam", True, True); flat(T, R, s0, s1, fr, ds, zf + .001, face, False)
    if led: led_h(K, R, s0, s1, 0.0, led, nodes["led"], c0=False, c1=False)
    inset = fr if dark is None else ds + bw; zs = z_bot + .02 if dark is None else -SLAB - .012; under = Polygon([R.xy(-1, -1), R.xy(R.L + 1, -1), R.xy(R.L + 1, inset), R.xy(-1, inset)])
    sof = [q for g in body for q in polys_of(g.difference(under))]; q = glazing
    on = q and Polygon([q.xy(0, 0), q.xy(q.L, 0), q.xy(q.L, system(q.f).glass - .001), q.xy(0, system(q.f).glass - .001)]); soffit(K, sof, zs, nodes, R=R, step=panel_step, lights=lights, on=on or None)
    if dark is None: hbar(T, R, s0, s1, [(fr, z_bot), (fr, z_bot + .034), (fr - .004, z_bot + .034), (fr - .004, z_bot)], face, False, False)
    for x, y in lights: downlight(K, x, y, zs, nodes["lights"])
    if rail is not None:
        a, b = rail; Q = Run((a, b), "rail"); q0, q1 = clear_span(Q, 0, solids)
        js = [Q.s_of(j) - q0 for j in joints] if joints else None; balustrade(K, Q.xy(q0), Q.xy(q1), z_top, h - z_top, nodes, js, pitch, key=key)
    return s0, s1


def polys_of(g): return [q for q in (g.geoms if hasattr(g, "geoms") else [g]) if q.geom_type == "Polygon" and q.area > 1e-4]


# ------------------------------------------------------------------ light version for the ray tracer
def proxy_curtain(K, node, R, sys_, rows, posts_=None, lo=0.0, hi=None, skip=(), dark=False):
    """rows = [(z0, z1, glass id)]; dark: recessed glazing with dark frames. Colours as in facade_lib.finish: pale front, dark flanks"""
    front, flank = ("alu_dark", "alu_dark") if dark else ("alu_fin", "alu_fin_side")
    p = K.part(node, rt="proxy"); hi = R.L if hi is None else hi; P = [q for q, _ in (posts_ or posts(R)[0])]
    for a, b in zip(P[:-1], P[1:]):
        if any(q0 < (a + b) / 2 < q1 for q0, q1 in skip): continue
        for j, (z0, z1, m) in enumerate(rows): pane(p, R, a, b, z0, z1, sys_.glass, m, 1 if "spandrel" in m else 0, ("px", j))
    z0, z1 = rows[0][0], rows[-1][1]; w = sys_.wf / 2; c0, c1 = sys_.cap; g = sys_.glass; neck = g - c1 > .01; back = c1 if neck else g; n = sys_.neck / 2
    for s in P:
        a, b = max(lo, s - w), min(hi, s + w)
        if b - a < .01: continue
        rect(p, R, a, b, z0, z1, c0, front); cross(p, R, a, c0, back, z0, z1, flank, False); cross(p, R, b, c0, back, z0, z1, flank, True)
        if neck:                                                         # back of the cap and gasket: next to a bar the glass mirrors these, not the street
            na, nb = max(a, s - n), min(b, s + n); rect(p, R, a, na, z0, z1, c1, "fac_gasket", False); rect(p, R, nb, b, z0, z1, c1, "fac_gasket", False)
            cross(p, R, na, c1, g, z0, z1, "fac_gasket", False); cross(p, R, nb, c1, g, z0, z1, "fac_gasket", True)
    t0, t1 = sys_.tr; A, B = P[0], P[-1]
    for lo_, hi_, m in [(z0, z0 + .03, 1), (z1 - .03, z1, -1)] + [(q[1] - .028, q[1] + .028, 0) for q in rows[:-1] if q[2] == "glass_retail"]:   # half bars at the storey joints, whole ones over the shop windows (upstairs vision and spandrel glass meet flush)
        rect(p, R, A, B, lo_, hi_, t0, front)
        for z, up in ((hi_, True), (lo_, False)):
            if m == (-1 if up else 1): continue
            flat(p, R, A, B, t0, t1 if neck else g, z, flank, up)
            if neck: flat(p, R, A, B, t1, g, z - (.011 if up else -.011), "fac_gasket", up)
        if neck: rect(p, R, A, B, lo_, hi_, t1, "fac_gasket", False)


def proxy_box(K, node, poly, z0, z1, mat, top=None, bottom=None):
    K.part(node, rt="proxy").prism(poly, z0, z1, mat, top or mat, bottom or mat)
