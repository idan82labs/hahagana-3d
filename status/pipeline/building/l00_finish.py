"""Glazed partitions, meeting rooms behind glass and the last step: wall-hung pieces are pushed onto the finished wall surface."""
from l00_ctx import *

ROOMS = ("meeting", "office", "room", "management", "security", "storage_glass")
Z_MEET, Z_BOX = 2.75, 2.90                                   # ceiling of a glazed room; height of the glass of a room that is open to the ceiling of the hall
HUNG = ("lobby_screen", "lobby_directory", "menu_board", "gallery_painting", "tv_wall", "wall_art", "whiteboard", "acoustic_panel", "elevator_call", "sign_", "exit_sign", "fire_cabinet", "extinguisher", "kitchen_wall_units")


# ---------------------------------------------------------------------------- rooms closed off by partitions of the layout
def strip_of(w, grow=0.0):
    a, b = np.array(w["a"], float), np.array(w["b"], float); d = (b - a) / math.dist(a, b); return box_at(a, d, -grow, math.dist(a, b) + grow, -w["t"] / 2 - grow, w["t"] / 2 + grow)


def enclosures(C):
    """a part of the lobby that partitions separate from the rest becomes a room of its own (glazed meeting room, back office)"""
    g = C.g
    for r in [r for r in g.rooms if r.kind in ("lobby", "corridor")]:
        W = [strip_of(w, .02) for w in [*g.glass, *g.wall_list] if w.get("layout") or w["kind"] == "partition_glass"]; W = [q for q in W if q.intersects(r.poly)]
        if not W: continue
        P = sorted((p for p in polys(r.poly.difference(unary_union(W))) if p.area > 1.0), key=lambda p: -p.area)
        if len(P) < 2: continue
        inner = [p for p in P[1:] if p.area < 60]
        if inner: main = r.poly.difference(unary_union([p.buffer(.001, join_style=2) for p in inner])); g.split_room(r, [("main", None, max(polys(main), key=lambda p: p.area)), *[("room", "meet", p) for p in inner]])
    for r in g.rooms:
        if r.kind in ROOMS and r.style is None: r.style = "meet"


def glazed(C):
    """frames and panes of all glazed partitions, their doors as assets"""
    from l00_lobby import glass_wall
    g = C.g
    for w in g.glass:
        a, b = np.array(w["a"], float), np.array(w["b"], float); L = math.dist(a, b); u = (b - a) / L; m = (a + b) / 2; n = np.array([-u[1], u[0]]); side = [g.room_at(m + n * k * (w["t"] / 2 + .3), .3) for k in (1, -1)]
        box_ = next((r for r in side if r is not None and getattr(r, "open", None) is not None and r.open in side), None)      # glass box below the ceiling of the hall
        h = float(w.get("h") or 0) or (Z_BOX if box_ else 0) or min(C.ceil_at(m + n * k * (w["t"] / 2 + .3)) for k in (1, -1)); h = min(h, 4.2); D = [o for o in g.doors if o.wall is w]; doors = []
        for o in D:
            x = float((o.c - a) @ u); hd = min(o.h, h - .12); doors.append((x - o.w / 2, x + o.w / 2, hd)); q = pick("door_glass", o.w, hd, w["t"], "l"); inside = next((k for k, r in zip((1, -1), side) if r is not None and r.style == "meet"), 1); f = n * inside
            if q: C.add(q, o.c, math.degrees(math.atan2(f[1], f[0])) - 90, part="doors", ref=o.id)
            else: C.say(f"door {o.id}: no glass door for {o.w:.2f} x {hd:.2f}")
        top = max([C.ceil_at(m + n * k * (w["t"] / 2 + .3)) for k in (1, -1)]); glass_wall(C, a, b, h, sorted(doors), max(w["t"], .05), cap=.09 if box_ else .05)
        if top > h + .1 and not box_: l = Loc(C.ceil, a, math.degrees(math.atan2(u[1], u[0]))); block(l, "bld_wall_concrete", 0, L, -w["t"] / 2, w["t"] / 2, h, top + .04, .006, "x", skip="u")          # bulkhead up to the ceiling of the hall
        g.glazed = getattr(g, "glazed", set()) | {o.id for o in D}


def pick(base, w, h, t, hand):
    """closest door of a family in the catalogue"""
    best = None
    for k, v in A.CAT.items():
        if "opening" not in v or not (k == base or k.startswith(base + "_")) or k.endswith("_r") != (hand == "r"): continue
        ow, oh = v["opening"]; lo, hi = v["wall_fit"]; e = abs(ow - w) * (1 if ow > w - .016 else 4) + abs(oh - h) + max(lo - t, t - hi, 0) * .5
        if best is None or e < best[0]: best = (e, k)
    return best[1] if best else None


def meet(C, r, items):
    """glazed meeting room: oak floor, slat wall behind the table, plain ceiling with a light line, lid above it; an open glass box shares walls, floor and beams with the hall"""
    from l00_lobby import hang, oak_boards
    g = C.g; area = g.free([r]); op = getattr(r, "open", None) is not None; C.lay(r, "bld_floor_polished" if op else "wood_oak_floor", 0); F = [f for f in g.faces_of(r) if f.column is None]; back = max((f for f in F if not f.openings), key=lambda f: f.L, default=None)
    high = max((C.ceil_at(np.array(f.P(f.L / 2, -.3))) for f in F), default=CEIL); low = min(Z_MEET, high) if not op else TOP - .62
    for f in g.faces_of(r):
        W = Wall(C, f, low + .05); W.sheet("bld_wall_concrete" if op else "bld_joint_dark" if f is back else "bld_plaster_beige")
        if op and f is not back and f.column is None and f.L > 1.5 and not f.openings: oak_boards(W, 0, f.L)
        elif op and f is back and f.L > 3.2 and not any(i["id"].startswith(HUNG) for i in items): W.skirt("bronze_dark", .07, .008); b = A.box("gallery_painting_c"); k = 1.45; C.add("gallery_painting_c", f.P(f.L / 2, -.001), f.rot + 180, 1.62 - (b[2] + b[5]) / 2 * k, ref=r.id, more=dict(s=k))      # wide landscape on the light wall
        elif f is back and not op and f.L > 1.5: W.slat(0, f.L, mat="bld_slat_oak", seed=9, pitch=.07, w=.052, d=.022)
        else: W.skirt("bronze_dark", .07, .008)
    m = area.minimum_rotated_rectangle; c = list(m.exterior.coords); i = int(np.argmax([math.dist(c[k], c[k + 1]) for k in range(4)])); u = (np.array(c[i + 1]) - c[i]) / math.dist(c[i], c[i + 1]); o = np.array(m.centroid.coords[0]); L, D = math.dist(c[i], c[i + 1]), math.dist(c[(i + 1) % 4], c[(i + 2) % 4]); rot = math.degrees(math.atan2(u[1], u[0]))
    if op:
        n = max(2, round(L / 1.9)); any(i["id"].startswith(("lamp", "chandelier")) for i in items) or [hang(C, "lamp_globe_s", o + u * (j - (n - 1) / 2) * min(1.5, L / n), rot, ref=r.id) for j in range(n)]
    S = Polygon() if op else [box_at(o + np.array([-u[1], u[0]]) * k * D * .22, u, -L / 2 + .5, L / 2 - .5, -.03, .03).intersection(area.buffer(-.3)) for k in (-1, 1)]; S = unary_union(S); op or C.board(area, low, holes=S if not S.is_empty else None, lip=.05)
    if not S.is_empty: C.glow("lamp_common", S, low + .012)
    if not op: down(C.ceil, "bld_ceiling_dark", area, low + .30); down(C.ceil, "bld_ceiling_dark", area.buffer(.02, join_style=2), low + .304, up=True); C.cover(area, low)
    s = A.CAT.get("table_meeting", {}).get("size", (3.2, 1.2, .75))
    if any(not i["id"].startswith(("lamp", "chandelier")) for i in items): return
    big = L > s[0] + 1.6 and D > s[1] + 1.8; id = "table_meeting" if big else "table_round_120"; C.add(id, o, rot, ref=r.id); w, d = A.CAT[id]["size"][:2]; n = 4 if big else 2
    for k in (1, -1):
        for j in range(n): x = (j - (n - 1) / 2) * w / n; p = o + u * x + np.array([-u[1], u[0]]) * k * (d / 2 + .25); C.add("chair_meeting", p, rot + (180 if k > 0 else 0), ref=r.id)


# ---------------------------------------------------------------------------- wall-hung pieces
def snap(C):
    """moves everything that hangs on a wall to the outermost surface behind it, whatever the wall is dressed with"""
    T = [np.concatenate(b["p"])[np.concatenate(b["i"])] for P in (C.walls, C.ceil, C.core) for m, b in P.b.items() if b["p"]]; T = np.concatenate(T); lo, hi = T.min(1), T.max(1); lost = 0
    for i in C.items:
        if not i["id"].startswith(HUNG) or i["id"] == "exit_sign" and i["part"] == "signs" and i["z"] > 2.6: continue
        b = np.array(A.box(i["id"]), float) * i.get("s", 1.0); a = math.radians(i["rot"]); r, f = np.array([math.cos(a), math.sin(a), 0]), np.array([-math.sin(a), math.cos(a), 0]); p = np.array([*i["p"], i["z"]]); S = []; up = np.array([0, 0, 1.0])
        k = i.get("wd", [b[3] - b[0]])[0] / max(1e-6, b[3] - b[0])
        for x in np.linspace(b[0] * k + .02, b[3] * k - .02, 5):
            for z in np.linspace(max(b[2], .012) + .02, b[5] - .02, 6): S.append(p + r * x + up * z + f * .9)
        S = np.array(S); q0, q1 = np.minimum(S.min(0), (S - f * 1.5).min(0)) - .01, np.maximum(S.max(0), (S - f * 1.5).max(0)) + .01; Q = T[((hi >= q0) & (lo <= q1)).all(1)]
        if not len(Q): C.say(f"{i['id']} at {i['p']}: no wall behind it"); continue
        e1, e2 = Q[:, 1] - Q[:, 0], Q[:, 2] - Q[:, 0]; d = -f; h = np.cross(d, e2); det = (h * e1).sum(1); ok = det > 1e-9; Q, e1, e2, h, det = Q[ok], e1[ok], e2[ok], h[ok], det[ok]; best = 9.0                 # faces that look at the piece
        for s in S:
            v = s - Q[:, 0]; u = (v * h).sum(1) / det; q = np.cross(v, e1); w = (q @ d) / det; t = (q * e2).sum(1) / det; t = t[(u > -1e-6) & (w > -1e-6) & (u + w < 1 + 1e-6) & (t > .25)]
            if len(t): best = min(best, float(t.min()))
        if best > 1.5: C.say(f"{i['id']} ({i.get('ref', '')}) at {i['p']}: no wall surface within .6 m behind it"); continue
        m = .9 - best + .0012
        if abs(m) > .0008: i["p"] = [round(float(c), 4) for c in (p + f * m)[:2]]; lost += 1
    C.g.notes.append(f"{lost} wall-hung pieces moved to the finished surface")
