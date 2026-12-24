#!/usr/bin/env python3
"""bld_facade_typ.glb: envelope of one typical storey (L02…L10), z = 0 at the finished floor.
Everything repeats every storey: curtain walls, corner units, punched rear walls, balconies, slot frames, LED lines.
usage: python3 status/pipeline/building/facade_typ.py [out.glb]"""
from facade_parts import *

N = {"glass": "facade_typ/glass", "frames": "facade_typ/frames", "walls": "facade_typ/walls", "trim": "facade_typ/trim", "slab": "facade_typ/slab", "floor": "facade_typ/floor", "led": "facade_typ/led", "lights": "facade_typ/lights"}
PX = "facade_typ/proxy"; DARK = "alu_dark"                              # recessed glazing has dark frames (brochure p9, p10)
ROWS = [(0.0, SPAN, "vision", "stack", "seal"), (SPAN, HS, "spandrel", "seal", "stack")]


def solid_polys(plan, *ids):
    return [q["poly"] for q in plan["solids"] if q["id"] in ids and q.get("poly")]


def flank(K, R, z0, z1, node, first=0.0):
    """panelled side wall of the slot: metal cassettes with shadow joints, two per storey height"""
    p = K.part(node); n = max(1, round((R.L - first) / 1.15)); ss = [first + (R.L - first) * i / n for i in range(n + 1)]; m = max(1, round((z1 - z0) / 1.9)); zs = [z0 + (z1 - z0) * i / m for i in range(m + 1)]
    panels(p, R, ss, zs, 0.0, "fac_panel", back=.016, tint=.03, key="flank")


def slot_frame(K, plan, z0, z1, nodes, w_id, e_ids, main_frame=True, led=True, joint=True, y_end=None, flanks=True, y_glass=None):
    """white box edges of the balcony slot: metal frame round the W pier, cladding of the E pier (= left leg of the main-block frame)"""
    T = K.part(nodes["trim"]); g = .004 if joint else 0; W = item(plan, "solids", w_id); lead = .30; sk = .0165; yg = y_glass or runs(COM)["SW_slot"].a[1] + .002
    def body(r, ins):
        vbar(T, WORLD, r, z0 + g, z1 - g, "fac_panel")
        if joint: vbar(T, WORLD, ins, z0 - g, z0 + g, "fac_joint", False, False)
    if W:
        x0, x1, y0 = min(q[0] for q in W["poly"]), max(q[0] for q in W["poly"]), min(q[1] for q in W["poly"]); y1 = y_end or max(q[1] for q in W["poly"]); f = lambda e, h: [(x0 + e, y0 + e), (x1 - e, y0 + e), (x1 - e, y0 + lead), (x1 - sk - h, y0 + lead), (x1 - sk - h, y1), (x0 + e, y1)]
        body(soften(orient(f(0, 0)), .006, only=[0, 1]), orient(f(.012, .004)))
        if flanks: flank(K, Run(((x1, y0 + lead), (x1, min(y1, yg)))), z0, z1, nodes["trim"])
        if led: led_v(K, Run(((x0, y0), (x1, y0))), (x1 - x0) / 2 - .03, z0, z1, 0.0, nodes["led"], w=.11, top=False, bot=False)
    E = [q for q in (item(plan, "solids", i) for i in e_ids) if q]; pier = next((q for q in E if q["kind"] == "pier" and "frame" not in q["id"]), None)
    if pier:
        xs, ys = [q[0] for q in pier["poly"]], [q[1] for q in pier["poly"]]; clad = next((q for q in E if "frame" in q["id"]), None); xe, ye = max(xs), max(ys)
        x0 = min(q[0] for q in clad["poly"]) if clad else min(xs) - .05; x1 = xe + .014; yf = -PF["main_block_frame"]["projection"] if main_frame else min(ys) - .05
        f = lambda e, h: [(x0 + e, yf + e), (x1 - e, yf + e), (x1 - e, OUTER.glass - .004), (xe, OUTER.glass - .004), (xe, min(ys)), (min(xs), min(ys)), (min(xs), yg), (x0 + sk + h, yg), (x0 + sk + h, yf + lead), (x0 + e, yf + lead)]
        if x0 + sk + .004 > min(xs) - .004: f = lambda e, h: [(x0 + e, yf + e), (x1 - e, yf + e), (x1 - e, OUTER.glass - .004), (xe, OUTER.glass - .004), (xe, yf + lead + .02), (x0 + sk + h + .002, yf + lead + .02), (x0 + sk + h + .002, yf + lead), (x0 + e, yf + lead)]
        body(soften(orient(f(0, 0)), .006, only=[0, 1]), orient(f(.012, .004)))
        if flanks: flank(K, Run(((x0, yg), (x0, yf + lead))), z0, z1, nodes["trim"])
        if led and main_frame: xl = sum(PF["main_block_frame"]["left_x"]) / 2; led_v(K, Run(((x0, yf), (x1, yf))), xl - x0, z0, z1, 0.0, nodes["led"], w=.11, top=False, bot=False)
    return W, pier


def pier_faces(K, plan, ids, z0, z1, nodes):
    """room side of the slot piers (the slot side is covered by the metal frame)"""
    p = K.part(nodes["walls"]); room = Polygon(plan["inner"])
    for i in ids:
        q = item(plan, "solids", i)
        if not q: continue
        r = ccw(q["poly"])
        for a, b in zip(r, r[1:] + r[:1]):
            R = Run((a, b)); mid = R.xy(R.L / 2, -.03); probe = [s for s in np.linspace(.02, R.L - .02, 12) if room.contains(Point(*R.xy(s, -.03)))]
            if probe: rect(p, R, 0, R.L, z0, z1, 0.0, "plaster_white")
        del mid


def build(out=None):
    K = Kit(); R = runs(COM); nodes = N
    # ---- curtain walls
    need(R, "SW_tower", "common.facade"); SWT, SWM, SE, NW = R["SW_tower"], R["SW_main"], R["SE"], R["NW"]; panel = (SPAN + .001, HS - .006)
    curtain(K, SWT, OUTER, ROWS, ("corner", "wall"), doors(SWT), blocked(SWT), panel, nodes, no_fin=[SWT.st[0]], room=inside(SWT, NW))
    curtain(K, NW, OUTER, ROWS, ("wall", "corner"), doors(NW), blocked(NW), panel, nodes, no_fin=[NW.st[-1]], room=inside(NW, None, SWT))
    curtain(K, SWM, OUTER, ROWS, ("wall", "corner"), doors(SWM), blocked(SWM), panel, nodes, no_fin=[SWM.st[-1]], room=inside(SWM, None, SE))
    curtain(K, SE, OUTER, ROWS, ("corner", "wall"), doors(SE), blocked(SE), panel, nodes, no_fin=[SE.st[0]], room=inside(SE, SWM))
    corner(K, NW, SWT, OUTER, OUTER, NW.st[-1], SWT.st[0], 0, HS, nodes, inner=(0, SPAN + .004))
    corner(K, SWM, SE, OUTER, OUTER, SWM.st[-1], SE.st[0], 0, HS, nodes, blunt=.018, inner=(0, SPAN + .004))
    slot = R["SW_slot"]; curtain(K, slot, system(slot.f), ROWS, ("wall", "wall"), doors(slot, mat=DARK), blocked(slot), panel, nodes, frame_mat=DARK)
    wing = R["NE_wing"]; curtain(K, wing, system(wing.f), ROWS, ("wall", "wall"), doors(wing, mat=DARK), blocked(wing), panel, nodes, frame_mat=DARK)
    J = item(COM, "solids", "C-jamb-wing", True)
    if J: vbar(K.part(nodes["walls"]), WORLD, orient(J["poly"]), .001, HS - .006, "plaster_white")
    # ---- rear walls
    NE = R["NE"]; ws = openings(NE); t = NE.f.get("depth", .4)
    clad_wall(K, NE, 0, HS, ws, nodes, t); end = NE.s_of(item(COM, "walls", "C-NE")["a"]) if item(COM, "walls", "C-NE") else NE.L; out_e = NE.s_of(SE.b)
    wall_core(K, NE, 0, HS, ws, nodes, t, 0, end, ext=[(0, out_e)], end0="clad_rear", end1="plaster_white")
    rect(K.part(nodes["walls"]), NE, NE.L - .001, end, 0, HS, .012, "clad_rear")
    for i, w in enumerate(ws): window(K, NE, w["s0"], w["s1"], w["sill"], w["head"], nodes, ("NE", i), w.get("sash", "fixed"), PF["ne_windows"]["transom_rel"] if w.get("sash") == "vent" else None, inner=t)
    NA, ws = n_run(COM); sill = min([w["sill"] for w in ws] + [0]); n_wall(K, NA, ws, sill, HS + sill, nodes, wing.b, NW.a, "N", PF["n_windows"]["lower_pane_rel"][1])
    # ---- slot
    sol = solid_polys(COM, "C-pier-bal-W", "C-pier-bal-E", "C-slotframe-W", "C-slotframe-E")
    slot_frame(K, COM, 0, HS, nodes, "C-slotframe-W", ["C-pier-bal-E", "C-slotframe-E"]); pier_faces(K, COM, ["C-pier-bal-W", "C-pier-bal-E"], 0, HS - .006, nodes)
    B = item(COM, "rooms", "C-balcony"); rl = item(COM, "walls", "C-rail-slot"); band = PF["slot_balconies"]["slab_band_rel"][0]
    if B and rl:
        q = ccw(B["poly"]); y0 = min(v[1] for v in q); xs = [v[0] for v in q]; E = Run(((min(xs), y0), (max(xs), y0))); ym = (y0 + slot.a[1]) / 2; n = 4; x0, x1 = clear_span(E, .02, sol); threshold(K, slot, N)
        balcony(K, E, q, sol, (rl["a"], rl["b"]), nodes, z_bot=band, led=-.085, joints=[(x, rl["a"][1]) for x in PF["slot_balconies"]["glass_joints_x"]], h=rl.get("h", 1.1),
                lights=[(E.a[0] + x0 + (x1 - x0) * (i + .5) / n, ym) for i in range(n)], key="slot")
    # ---- wing balcony
    B = item(COM, "rooms", "C-balcony-asg"); rl = item(COM, "walls", "C-rail-wing")
    if B and rl:
        threshold(K, wing, N); q = ccw(B["poly"]); xm = max(v[0] for v in q); ys = sorted(v[1] for v in q if abs(v[0] - xm) < .01); E = Run(((xm, ys[0]), (xm, ys[-1])))
        n = 5; xc = (xm + wing.a[0]) / 2; balcony(K, E, q, [], (rl["a"], rl["b"]), nodes, z_bot=-.50, dark=.15, h=rl.get("h", 1.1), pitch=1.9, lights=[(xc, ys[0] + (ys[-1] - .3 - ys[0]) * (i + .5) / n) for i in range(n)], key="wing")
    proxy(K, R); return K


def threshold(K, R, nodes, z=-.020):
    """drain channel between paving and balcony glazing"""
    S = system(R.f); d = S.glass if S.flush else S.cap[1]; hbar(K.part(nodes["frames"]), R, 0, R.L, [(-.004, z - .06), (d, z - .06), (d, z), (-.004, z)], "steel_galv", False, False, ao(.8))


def n_run(plan):
    """screen in front of the balcony and N wall as one straight run; windows carry `open` for the unglazed bays of the screen"""
    R = runs(plan); C = runs(COM); A, B = R.get("N_screen") or C["N_screen"], R.get("N") or C["N"]
    if abs(A.d_of(B.a)) > .01 or abs(A.d_of(B.b)) > .03: problem(f"{plan.get('level')}: N_screen and N are not in one line")
    Q = Run({"id": "N", "a": list(A.a), "b": list(B.b), "depth": B.f.get("depth", .4)}); o = Q.s_of(B.a)
    return Q, [dict(w, open=True, guard=A.f.get("profile", {}).get("guard", [.165, .215])) for w in openings(A)] + [dict(w, s0=w["s0"] + o, s1=w["s1"] + o) for w in openings(B)]


def n_wall(K, Q, ws, z0, z1, nodes, back, nw, key, transom=None, joints=None, floor=0.0, inner_z=None, zs=(), led=None):
    """slanted wall: cladding, windows, LED line on its NW end face; back = plan points where the inner side changes from open air to rooms"""
    t = Q.f["depth"]; j = joints or [w["s0"] for w in ws]; clad_wall(K, Q, z0, z1, ws, nodes, t, first=j, key=key, pitch=float(np.median(np.diff(j))), zs=zs)
    wall_core(K, Q, z0, z1, ws, nodes, t, 0, Q.L, ext=[(0, Q.s_of(back)), (Q.s_of(nw), Q.L)], end0="clad_rear", end1="clad_rear", inner_z=inner_z)
    for i, w in enumerate(ws):
        if w.get("open"): open_bay(K, Q, w, nodes, i, t)
        else: window(K, Q, w["s0"], w["s1"], w["sill"], w["head"], nodes, (key, i), w.get("sash", "fixed"), transom, floor=floor, inner=t)
    led_v(K, Run((Q.xy(Q.L, 0), Q.xy(Q.L, t))), t * .5, *(led or (z0, z1)), 0.0, nodes["led"], w=.09, top=led is not None, bot=led is not None)


def open_bay(K, R, w, nodes, i, t):
    """unglazed opening of the screen wall: clad reveals, sill, glass guard"""
    p, F = K.part(nodes["walls"]), K.part(nodes["frames"]); s0, s1, lo, hi = w["s0"], w["s1"], w["sill"], w["head"]
    loop(p, R, s0, s1, lo, hi, [(0, .012), (0, t)], "clad_rear", ao(.9), sides="rtl"); hbar(F, R, s0, s1, [(-.02, lo + .001), (t + .02, lo + .001), (t + .02, lo + .018), (t * .5, lo + .024), (-.02, lo + .018)], "alu_white", False, False)
    d = sum(w["guard"]) / 2; zt = 1.05; pane(K.part(nodes["glass"]), R, s0 + .012, s1 - .012, lo + .05, zt - .02, d, "glass_balustrade", 3, ("guard", i))
    hbar(F, R, s0, s1, [(d - .022, lo + .02), (d + .022, lo + .02), (d + .022, lo + .06), (d - .022, lo + .06)], "alu_silver", False, False); hbar(F, R, s0, s1, [(d - .020, zt - .035), (d + .020, zt - .035), (d + .020, zt), (d - .020, zt)], "alu_dark", False, False)
    for a, b in ((s0, s0 + .014), (s1 - .014, s1)): vbar(F, R, [(a, d - .016), (b, d - .016), (b, d + .016), (a, d + .016)], lo + .06, zt - .035, "alu_dark", False, False)


def proxy(K, R):
    p = K.part(PX, rt="proxy")
    for k in ("SW_tower", "SW_main", "SE", "NW", "SW_slot", "NE_wing"):
        q = R[k]; S = system(q.f); proxy_curtain(K, PX, q, S, [(0, SPAN, "glass_facade"), (SPAN, HS, "glass_spandrel")])
        rect(p, q, 0, q.L, SPAN, HS, .225, "panel_white", False)
    for k, m, z0 in (("NE", "clad_rear", 0.0), ("N", "clad_rear", None), ("N_screen", "clad_rear", None)):
        q = R[k]; ws = openings(q); z0 = min([w["sill"] for w in ws] + [0]) if z0 is None else z0; z1 = z0 + HS; skin(p, q, 0, q.L, z0, z1, 0.0, m, ws); skin(p, q, 0, q.L, z0, z1, .4, m if k == "N_screen" else "plaster_white", ws, False)
        for w in ws:
            if k != "N_screen": pane(p, q, w["s0"], w["s1"], w["sill"], w["head"], .2, "glass_facade", 0, ("px",))
            loop(p, q, w["s0"], w["s1"], w["sill"], w["head"], [(0, 0), (0, .2 if k != "N_screen" else .4)], "alu_dark" if k != "N_screen" else m)
    cross(p, R["NE"], 0, 0, .4, 0, HS, "clad_rear", False); cross(p, R["N"], R["N"].L, 0, .4, 0, HS, "clad_rear", True); cross(p, R["N_screen"], 0, 0, .4, 0, HS, "clad_rear", False)
    for i, m in (("C-slotframe-W", "fac_panel"), ("C-pier-bal-E", "fac_panel")):
        q = item(COM, "solids", i)
        if q: proxy_box(K, PX, q["poly"], 0, HS, m)
    for rid, rail, zb, m in (("C-balcony", "C-rail-slot", PF["slot_balconies"]["slab_band_rel"][0], "fac_panel"), ("C-balcony-asg", "C-rail-wing", -.5, "fac_soffit_dark")):
        b, w = item(COM, "rooms", rid), item(COM, "walls", rail)
        if b: p.prism(b["poly"], zb, -.015, m, "deck_porcelain", "fac_soffit")
        if w: q = Run((w["a"], w["b"])); pane(p, q, 0, q.L, .05, 1.08, 0, "glass_balustrade", 3, ("px",)); rect(p, q, 0, q.L, 1.06, 1.10, -.02, "alu_dark"); rect(p, q, 0, q.L, 1.06, 1.10, .02, "alu_dark", False)
        if b and rid == "C-balcony": y0 = min(v[1] for v in b["poly"]); q = Run(((min(v[0] for v in b["poly"]), y0), (max(v[0] for v in b["poly"]), y0))); rect(p, q, 0, q.L, -.14, -.03, -.012, "led_white")
    for i, xl in (("C-slotframe-W", None), ("C-pier-bal-E", PF["main_block_frame"]["left_x"])):
        q = item(COM, "solids", i)
        if q: yf = min(v[1] for v in q["poly"]) if xl is None else -PF["main_block_frame"]["projection"]; xc = sum(xl) / 2 if xl else sum((min(v[0] for v in q["poly"]), max(v[0] for v in q["poly"]))) / 2 - .03; rect(p, Run(((xc - .055, yf), (xc + .055, yf))), 0, .11, 0, HS, -.012, "led_white")


def main():
    out = Path(sys.argv[1]) if len(sys.argv) > 1 and not sys.argv[1].startswith("-") else ROOT / "assets/geo/bld_facade_typ.glb"
    K = build(); vis = {n: p.tri_count() for n, p in K.parts.items()}; print(json.dumps(vis)); K.save(str(out)); print("visible tris", sum(v for n, v in vis.items() if "proxy" not in n), "proxy", vis.get(PX, 0))
    return K


if __name__ == "__main__":
    main()
