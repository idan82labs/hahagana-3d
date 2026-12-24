"""Back-of-house rooms of the ground floor: toilets, shelters, cupboards, shafts, lifts, stairs and all doors.

They are built with the generators of the office floors (interior_*.py) so that the cores look the same on every storey; only what is special about the
ground floor lives here: stairs that climb 6.90 m in four flights, lift doors that sit in stone, shelters with a lowered concrete ceiling."""
import copy, json
import interior_core, interior_fit, interior_parts
import interior_plan as ip
from l00_ctx import *

KINDS = ("wc_m", "wc_f", "wc_acc", "mamad", "stairs", "shaft", "lift", "utility")
MAX_RISE = .19
CLAD = {"north": .03, "lift": .03, "hall": .0}                # stone in front of the wall of a lift door


def core(C, plan=None, layout=None, out=None):
    if out: interior_fit.OUT = Path(out); A.OUT.append(Path(out)); (Path(out) / "assets/geo").mkdir(parents=True, exist_ok=True)
    g = C.g; load = ip.pt.load_level; P = json.loads(json.dumps(g.P)); ip.pt.load_level = lambda lv, *a, **k: copy.deepcopy(P) if lv == "L00" else load(lv, *a, **k)
    gl = {w["id"] for w in g.glass}; P["doors"] = [d for d in P["doors"] if d.get("wall") not in gl and d["kind"] != "glazing"]; P["walls"] += [dict(w) for w in g.framed.values()]          # doors in glazed partitions and windows: l00_finish
    W = {w["id"]: w for w in P["walls"]}
    for d in P["doors"]:                                                                                                    # some lift doors are drawn on the face of the wall
        if d["kind"] == "elevator" and d.get("wall") in W: w = W[d["wall"]]; a = np.array(w["a"], float); u = unit(np.array(w["b"], float) - a); d["c"] = (a + u * float((np.array(d["c"], float) - a) @ u)).tolist()
    own = {c["id"] for c in g.columns if c["facade"]}; P["solids"] = [q for q in P["solids"] if q["id"] not in own]          # column of the facade team
    try: L = ip.Level("L00")
    finally: ip.pt.load_level = load
    for p in L.problems:
        if "is missing: only the shell" not in p and "looks at no room" not in p and "has no index" not in p: C.say("core: " + p)
    from l00_finish import ROOMS; known = KINDS + ROOMS + ("retail", "lobby", "corridor"); odd = [r for r in L.rooms if r.kind not in known]
    for r in odd: C.say(f"{r.id}: kind {r.kind} is not known on the ground floor, built as a plain back room"); r.kind = "utility"
    B = interior_parts.Build(L); B.k = C.k; B.mats = MAT; B.floor, B.slab, B.walls, B.ceil, B.lights, B.core = C.floor, C.slab, C.walls, C.ceil, C.lights, C.core; B.common = []
    every = list(L.rooms); L.rooms = [r for r in every if r.kind in KINDS]; L.faces = [f for f in L.faces if f.room is not None and f.room.kind in KINDS]; B.shelter = Polygon()
    B.wall_faces(); B.skirting(); B.floors()
    for r in L.rooms:
        q = r.poly.difference(L.mass)
        if r.kind == "mamad": down(C.ceil, "plaster_white", r.poly.buffer(.002), CUT - .004)
        elif r.kind in ip.WET or (r.kind == "utility" and r.poly.area > 3): B.board(q.buffer(-.012, join_style=2), "ceiling_gypsum"); down(C.ceil, "ceiling_gypsum", r.poly.buffer(.002), CUT - .004, color=(.6, .6, .6, 1))
        elif r.kind == "utility": down(C.ceil, "concrete_light", r.poly.buffer(.002), CUT - .004)
    had = "lamp_common" in C.lights.b; interior_core.lifts(B)
    if "lamp_lift" in MAT and "lamp_common" in C.lights.b and not had: C.lights.b["lamp_lift"] = C.lights.b.pop("lamp_common")          # luminous ceilings of the cars: the light team's value for large panels
    interior_core.shafts(B); stairs(C, B, L)
    F = interior_fit.Fit(B); F.layout = g.layout; F.doors(); top, L.top = L.top, CUT; F.sanitary(); shelter_lamps(F, L); st = L.P.get("stairs", []); L.P = dict(L.P, stairs=[]); F.lights(); L.P["stairs"] = st; L.top = top; F.furniture()          # CUT: the lamps of the shelters hang below their lowered ceiling
    lift_doors(C, F, L); hall_doors(C, F)
    for i in F.items: C.items.append(i)
    for l in F.lamps + B.lamps: C.lamps.append({"color": interior_fit.colour(l["kind"]), **l, "c": [round(float(q), 3) for q in l["c"]], "size": [round(float(q), 3) for q in l["size"]], "rot": round(float(l["rot"]) % 360, 2), "klm": round(float(l["klm"]), 3)})
    for n in L.notes: g.notes.append("core: " + n) if n not in g.notes else None
    signs(C); safety(C); return L


def shelter_lamps(F, L, n=2):
    """two battens in every shelter: where the plan draws them, otherwise spread along the room, across its long side as on the office floors"""
    for r in L.rooms:
        if r.kind != "mamad" or r.id in F.batten_rooms: continue
        x0, y0, x1, y1 = max(interior_fit.rect_cover(r.poly), key=lambda q: (q[2] - q[0]) * (q[3] - q[1])); w, h = x1 - x0, y1 - y0; F.batten_rooms.add(r.id)
        for t in ((i + .5) / n for i in range(n)): F.lamp("lamp_linear_120", (x0 + w * t, (y0 + y1) / 2) if w > h else ((x0 + x1) / 2, y0 + h * t), 90 if w > h else 0, L.top - .006, 0, ref=r.id)


def lift_doors(C, F, L):
    """lift doors move out to the face of the stone and take the asset for the thicker wall"""
    for i in F.items:
        if not i["id"].startswith("elevator_door"): continue
        o = next((o for o in C.g.doors if o.id == i.get("ref")), None)
        if o is None: continue
        side = o.left if o.left and o.left.kind != "lift" else o.right; t = CLAD.get(side.style if side else None, 0); n = o.n * (1 if side is o.left else -1)
        if not t: continue
        q = F.pick("elevator_door", o.w, o.h, o.t + t, "l")
        if q: i["id"] = A.repaint(q[1], {"steel_brushed": "bld_portal"}, "hall"); hi = A.CAT[q[1]]["wall_fit"]; T = (hi[0] + hi[1]) / 2; c = o.c + n * (o.t / 2 + t - T / 2); i["p"] = [round(float(v), 4) for v in c]


def hall_doors(C, F):
    """white steel doors that open into the reception or lift hall are painted in the tone of the concrete"""
    for i in F.items:
        o = next((o for o in C.g.doors if o.id == i.get("ref")), None)
        if o is not None and i["id"].startswith("door_") and any(r is not None and r.style in ("hall", "north", "lift") for r in (o.left, o.right)) and "door_white" in A.load(i["id"]): i["id"] = A.repaint(i["id"], {"door_white": "bld_door_hall"}, "hall")


def stairs(C, B, L):
    """a storey of 6.90 m: the two flights of the plan twice, with a landing at half height, or the flights as drawn if there are enough of them"""
    for d in L.P.get("stairs", []):
        F = d["flights"]; n = sum(f["risers"] for f in F)
        if H / n <= MAX_RISE and len(F) > 2: turns = [F[k:k + 2] for k in range(0, len(F), 2)]
        elif H / n <= MAX_RISE: turns = [F]
        else: turns = [F] * max(2, round(H / n / .16)); C.g.notes.append(f"stairs {d['id']}: {n} risers in the plan, {n * len(turns)} built ({H / n / len(turns) * 1000:.0f} mm each, {len(turns)} turns)")
        total = sum(f["risers"] for t in turns for f in t); z = 0.0; r = next((r for r in L.rooms if r.id == d["id"]), None); room = (r.poly if r else Polygon(d["poly"])).buffer(.001)
        used = [Polygon([*(tuple(p) for p in f["treads"][0]), *(tuple(p) for p in f["treads"][-1][::-1])]).convex_hull for f in F] + ([Polygon(d["landing"])] if d.get("landing") else []) + ([Polygon(d["well"])] if d.get("well") else [])
        mid = room.difference(unary_union(used).buffer(.002, join_style=2)).buffer(-.12, join_style=2).buffer(.12, join_style=2); mid = max(polys(mid), key=lambda p: p.area, default=Polygon())
        for k, t in enumerate(turns):
            h = H * sum(f["risers"] for f in t) / total; q = copy.copy(L); q.h = h; q.P = dict(stairs=[dict(d, flights=t, risers=sum(f["risers"] for f in t))]); b = copy.copy(B); b.L = q; b.core, b.ceil = (Loc(C.core if k == 0 else C.ceil, z=z), Loc(C.ceil, z=z)); interior_core.stairs(b)
            if d.get("landing"): c = Polygon(d["landing"]); x0, y0, x1, y1 = c.bounds; C.lamp("lamp_linear_120", c.centroid.coords[0], 0 if x1 - x0 > y1 - y0 else 90, z + h * t[0]["risers"] / sum(f["risers"] for f in t) - .205, ref=d["id"])
            z += h; last = k == len(turns) - 1
            if not last and not mid.is_empty:
                B.flat(C.ceil, "terrazzo", mid, z); B.flat(C.ceil, "plaster_white", mid, z - SLAB, up=False); B.edges(C.ceil, "plaster_white", mid, z - SLAB, z)        # as thick as a slab: the flights end against it
            if not mid.is_empty: C.lamp("lamp_linear_120", mid.representative_point().coords[0], 0, TOP if last else z - SLAB - .002, ref=d["id"])


def signs(C):
    """pictograms beside the toilet doors, exit signs above the doors to the stairs"""
    g = C.g; ID = {"wc_m": "sign_wc_m", "wc_f": "sign_wc_f", "wc_acc": "sign_wc_acc"}
    for o in g.doors:
        for r, q in ((o.left, o.right), (o.right, o.left)):
            if r is None or q is None or r.kind not in ("lobby", "corridor"): continue
            f = next((f for f in g.faces if f.room is r and any(p[4] is o for p in f.openings)), None)
            if f is None: continue
            x = f.x_of(o.c)
            if q.kind in ID:
                for s in (1, -1):
                    c = x + s * (o.w / 2 + .20)
                    if .1 < c < f.L - .1 and not any(a - .12 < c < b + .12 for a, b, *_ in f.openings): C.add(ID[q.kind], f.P(c, -.001), f.rot + 180, part="signs", ref=o.id); break
            elif q.kind == "stairs": p = f.P(x, -.55); C.add("exit_sign", p, f.rot, C.ceil_at(p), part="signs", ref=o.id) if C.ceil_at(p) < 3.6 else C.add("exit_sign", f.P(x, -.035), f.rot + 180, o.h + .42, part="signs", ref=o.id)


def safety(C):
    """hose cabinets near the stairs, exit signs in front of outer doors of the corridors, light switches beside the doors of the closed rooms"""
    g = C.g; run = [f for f in g.faces if f.room is not None and f.room.style == "corridor" and f.column is None and f.L > 1.2]; have = []
    for o in g.doors:
        if not any(r is not None and r.kind == "stairs" for r in (o.left, o.right)): continue
        best = None
        for f in run:
            for a, b in free_iv(Wall(C, f, 2.4), .15, f.L - .15, .16):
                if b - a < 1.05: continue
                x = min(max(f.x_of(o.c), a + .52), b - .52); p = np.array(f.P(x)); d = math.dist(p, o.c); front = box_at(p, f.t, -.5, .5, -1.5, -.02)                                   # the cabinet and 1.25 m of passage
                if d < 14 and (best is None or d < best[0]) and f.room.poly.covers(front) and all(math.dist(p, q) > 1.6 for q in have): best = (d, f, x)
        if best: _, f, x = best; have.append(f.P(x)); C.add("fire_cabinet", f.P(x, -.127), f.rot + 180, part="fittings", ref="safety:" + o.id)
        else: C.say(f"no free wall for a hose cabinet near {o.id}")
    for d in g.facade_doors:
        if d.get("n") is None: continue
        p = np.array(d["p"], float) + np.array(d["n"], float) * .9; r = g.room_at(p)
        if r is not None and r.style == "corridor": C.add("exit_sign", p, math.degrees(math.atan2(d["n"][1], d["n"][0])) - 90, C.ceil_at(p), part="signs", ref=d["id"])
    for o in g.doors:
        if o.kind not in ("single", "wc", "double") or o.d.get("leaf") == "cupboard" or o.wall["kind"] == "partition_glass": continue
        for r in (o.left, o.right):
            if r is None or r.kind in ("lobby", "corridor", "shaft", "lift", "stairs", "retail") or r.poly.area < 2.2: continue
            f = next((f for f in g.faces if f.room is r and any(q[4] is o for q in f.openings)), None)
            if f is None: continue
            x = f.x_of(o.c); h = f.x_of(o.d["hinge"]) if o.d.get("hinge") else x - 1; k = 1 if h < x else -1                    # lock side first
            for c in (x + k * (o.w / 2 + .19), x - k * (o.w / 2 + .19)):
                if .08 < c < f.L - .08 and not any(a - .1 < c < b + .1 for a, b, *_ in f.openings): C.add("wall_switch", f.P(c, -.001), f.rot + 180, part="fittings", ref=o.id); break
