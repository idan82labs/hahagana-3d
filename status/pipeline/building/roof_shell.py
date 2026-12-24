"""Roof garden, part 1: head houses, bar pavilion, slab, deck, upstands, balustrades, pergolas, screens."""
import math
import numpy as np
from shapely.geometry import LineString, Point, Polygon, box
from shapely.geometry.polygon import orient
from shapely.ops import unary_union
from roof_data import Box, note, polys, problem, rect, ring
from roof_parts import Face, mitre, right, unit

cross2 = lambda u, v: float(u[0] * v[1] - u[1] * v[0])
rot_of = lambda n: math.degrees(math.atan2(-n[0], n[1])) % 360          # rot of an object whose front looks along n
FIN = .045          # slab top below the walking surface


def strip(path, w): return LineString([q[:2] for q in path]).buffer(w / 2, cap_style=2, join_style=2, mitre_limit=5)


class Block:
    def __init__(b, R, q):
        D = R.D; b.q, b.id, b.mat = q, q["id"], q["mat"]; b.outer = Polygon(q["outer"]).buffer(0); b.rim = Polygon(q["rim"]).buffer(0); b.open = unary_union([Polygon(o["poly"]) for o in q["open"]]).intersection(b.outer) if q["open"] else Polygon()
        b.rooms = [Box({**{"dado": None, "floor": None, "deck": False, "lamps": []}, **{k: v for k, v in r.items() if k != "poly"}, "poly": None}) for r in q["rooms"]]
        for r, o in zip(b.rooms, q["rooms"]): r.poly = Polygon(o["poly"]).buffer(0)
        b.doors = [b.door(R, d) for d in q["doors"]]; b.doors = [d for d in b.doors if d]
        b.foot = b.outer.difference(b.open).difference(unary_union([r.poly for r in b.rooms if r.deck]) if any(r.deck for r in b.rooms) else Polygon())

    def door(b, R, d):
        D = R.D
        if "plan" in d:
            if d["plan"] not in D.doors: problem(f"block {b.id}: door {d['plan']} is not in the plan"); return None
            o = D.door(d["plan"]); w = D.walls[o.wall]; u = unit(np.subtract(w["b"][:2], w["a"][:2])); n = np.array([-u[1], u[0]]); c = np.array(o.c, float); kind = o.kind; h, wd, t = o.h, o.w, o.t
            if kind == "elevator":
                e = min(D.core["elevators"], key=lambda e: math.dist(np.mean(e["door"], 0), c)); m = np.mean(e["shaft"], 0); n = n if (c - m) @ n > 0 else -n
            elif getattr(o, "open_to", None): n = n if np.subtract(o.open_to, c) @ n > 0 else -n
            hand = "l"
            if getattr(o, "hinge", None): x = np.array([n[1], -n[0]]); hand = "r" if np.subtract(o.hinge, c) @ x > 0 else "l"
        else: c, n, wd, h, t, hand = np.array(d["c"], float), np.array(d["n"], float), d["w"], d["h"], d["t"], d.get("hand", "l")
        u = np.array([n[1], -n[0]]); e = .004 if d.get("blind") else .02; R4 = [c + u * a + n * z for a, z in ((-wd / 2, -t / 2 - (0 if d.get("blind") else e)), (wd / 2, -t / 2 - (0 if d.get("blind") else e)), (wd / 2, t / 2 + e), (-wd / 2, t / 2 + e))]
        return _door(d.get("plan") or d["id"], c, n, u, float(wd), float(h), float(t), d.get("asset"), d.get("glazed", False), hand, d.get("blind", False), Polygon(R4).buffer(0))


class _door:
    def __init__(s, id, c, n, u, w, h, t, asset, glazed, hand, blind, cut): s.id, s.c, s.n, s.u, s.w, s.h, s.t, s.asset, s.glazed, s.hand, s.blind, s.cut = id, c, n, u, w, h, t, asset, glazed, hand, blind, cut


class Shell:
    """mixin of roof.Roof"""

    def shapes(s):
        d = s.d; s.blocks = {q["id"]: Block(s, q) for q in d["blocks"]["list"]}; s.faces = {(b.id, f): Face(f, b.outer) for b in s.blocks.values() for f in ("front", "rear", "nw", "se")}
        s.faces[("A_upper", "rear")] = Face("rear", rect(*[s.blocks["A_upper"].outer.bounds[i] for i in range(3)], s.D.wall_rect("A-shelter-N").y1)); s.inner = s.D.inner
        s.tech = Polygon(d["tech"]["zone"]).buffer(0).intersection(s.inner); w = d["screens"]["wall"]; L = [list(q) for q in w["line"]]; L[0][0] = w["start_x"]; L[-1][1] = w["end_y"]
        s.screen = strip(L, w["t"]); s.foot = unary_union([b.foot for b in s.blocks.values()])
        s.tech = s.tech.difference(s.foot).difference(s.screen)
        holes = [Polygon(h) for h in s.D.common["slab"]["holes"]]; need = [Polygon(q["poly"]) for q in s.D.core["stairs"]] + [Polygon(e["shaft"]) for e in s.D.core["elevators"]]
        s.holes = [h for h in holes if any(h.intersection(n).area > .3 * min(h.area, n.area) for n in need)]
        if len(holes) != len(s.holes): note(f"{len(holes) - len(s.holes)} riser openings of the plan are closed by the roof slab (they end below it); {len(s.holes)} openings for stairs and lifts stay open")
        rooms = unary_union([r.poly for b in s.blocks.values() for r in b.rooms])
        for h in s.holes:
            if h.difference(rooms.buffer(.02)).area > .02: problem(f"slab opening at {tuple(round(v, 2) for v in h.centroid.coords[0])} is not covered by a head house")

    # ------------------------------------------------------------------ blocks
    def build_blocks(s):
        d = s.d["blocks"]; g = s.g; W, F, C = g.part("walls"), g.part("floor"), g.part("ceiling"); led, top, sheet = d["ledge"], d["top"], d["top"] - d["sheet_below_top"]
        for b in s.blocks.values():
            rims = [b.rim]; jx = b.q.get("rim_joint_x")
            if jx: x0, y0, x1, y1 = b.rim.bounds; rims = [b.rim.intersection(box(x0, y0, jx - .03, y1)), b.rim.intersection(box(jx + .03, y0, x1, y1))]
            rim = unary_union(rims); zs = sorted({-FIN, 0.0, led, *[r.ceil for r in b.rooms if r.ceil < led - .02], *[q.h for q in b.doors], *[r.dado.h for r in b.rooms if r.dado]}); L = []
            for a, z in zip(zs[:-1], zs[1:]):
                m = b.outer.difference(b.open); cut = [r.poly for r in b.rooms if r.ceil > a + 1e-6] + [q.cut for q in b.doors if q.h > a + 1e-6]
                L.append((a, z, m.difference(unary_union(cut)).buffer(0) if cut else m))
            L += [(led, sheet, rim), (sheet, top, rim.difference(unary_union([mitre(q, -d["rim_w"]) for q in rims])))]

            def side(m, n, a, z, l, b=b):
                q = Point(*(m + n * .03)); zm = (a + z) / 2
                if a >= led - 1e-6: return ("alu_white", None)
                for r in b.rooms:
                    if zm < r.ceil and r.poly.contains(q): return (r.dado.mat if r.dado and z <= r.dado.h + 1e-6 else r.walls, None)
                for o in b.doors:
                    if zm < o.h and o.cut.buffer(.001).contains(q): return ("panel_dark" if b.mat == "panel_dark" else b.mat, None)
                return (b.mat, None)

            def up(shape, z): return [(shape, "roof_sheet")] if abs(z - sheet) < 1e-6 else [(shape, "alu_white")] if abs(z - top) < 1e-6 else [(shape, "panel_dark")] if abs(z - led) < 1e-6 else []

            def down(shape, z, b=b):
                out, rest = [], shape
                for r in b.rooms:
                    if abs(r.ceil - z) < 1e-6: big = r.poly.buffer(.0075, join_style=2); q = rest.intersection(big); out.append((q, "concrete_fair" if r.walls == "concrete_fair" else "ceiling_gypsum", C)); rest = rest.difference(big)          # with the bevels of projecting corners
                return out + ([(rest, "stucco_white" if z > led - 1e-6 else b.mat)] if not rest.is_empty else [])
            g.stack(W, L, side, up, down)
            for r in rims:        # light flashing on the rim, ribs of the trapezoidal sheet
                cap = mitre(r, .012).difference(mitre(r, -d["rim_w"] - .008)); g.prism(W, cap, top + .001, top + .014, "alu_white", "alu_white", "alu_white", .005); q = mitre(r, -d["rim_w"]); s.ribs(W, q, sheet, b.q["ribs"], d["rib_pitch"], d["rib"])
            for r in b.rooms:
                if r.deck or r.walls == "concrete_fair" or not r.floor: continue
                fl = r.poly.union(unary_union([q.cut for q in b.doors if q.cut.intersects(r.poly) and not q.blind])).difference(unary_union(s.holes)).difference(unary_union([o.poly for o in b.rooms if o is not r and o.walls == "concrete_fair"])).intersection(b.outer.union(r.poly)); done = getattr(s, "_floors", Polygon()); g.flat(F, r.floor, fl.difference(done), 0.0); s._floors = done.union(fl)
                sk = r.poly.difference(mitre(r.poly, -.012)).difference(unary_union([q.cut.buffer(.02) for q in b.doors] + [h.buffer(.02) for h in s.holes]))          # none above an open well
                for q in polys(sk): g.prism(g.part("trim"), q, 0, .08, "alu_silver", "alu_silver")
            for q in b.doors:
                th = q.cut.intersection(b.foot).difference(getattr(s, "_floors", Polygon()))          # sill of a door whose room is not modelled
                if th.area > 1e-3: g.flat(F, "steel_brushed", th, 0.0); s._floors = getattr(s, "_floors", Polygon()).union(th)
                s.place_door(b, q)
            for r in b.rooms:
                for id, x, y in r.lamps: s.fixture(id, (x, y), r.ceil)
        g.part("trim")

    def ribs(s, p, shape, z, axis, pitch, size):
        """trapezoidal ribs of the sheet; size: width at the foot, width of the crest, height"""
        w, crest, h = size; x0, y0, x1, y1 = shape.bounds; k = 0 if axis == "y" else 1; a, b = (x0, x1) if k == 0 else (y0, y1); n = max(1, round((b - a) / pitch)); q = (b - a) / n
        for i in range(n):
            t = a + (i + .5) * q; line = LineString([(t, y0 - 1), (t, y1 + 1)] if k == 0 else [(x0 - 1, t), (x1 + 1, t)]).intersection(shape)
            for l in [line] if line.geom_type == "LineString" else list(getattr(line, "geoms", [])):
                if l.length < .2: continue
                A, B = np.array(l.coords[0]), np.array(l.coords[-1]); u = unit(B - A); r = right(u); A, B = A + u * .02, B - u * .02; T = crest / 2; P = lambda c, o, zz: (*(c + r * o), zz)
                for o0, z0, o1, z1 in ((w / 2, z, T, z + h), (T, z + h, -T, z + h), (-T, z + h, -w / 2, z)): L = math.dist(A, B); s.g.q(p, "roof_rib", P(A, o0, z0), P(B, o0, z0), P(B, o1, z1), P(A, o1, z1), [(0, 0), (0, L), (math.hypot(o1 - o0, z1 - z0), L), (math.hypot(o1 - o0, z1 - z0), 0)])
                for c, sg in ((A, -1), (B, 1)): v = [P(c, w / 2, z), P(c, -w / 2, z), P(c, -T, z + h), P(c, T, z + h)]; s.g.q(p, "roof_rib", *(v if sg > 0 else v[::-1]))

    def place_door(s, b, q):
        g = s.g
        if q.glazed:
            fr, gl = g.part("frames"), g.part("glass"); f = .045; c = q.c + q.n * (q.t / 2 - .06); P = lambda a, z: (*(c + q.u * a), z); w2 = q.w / 2
            for a in (-w2 + f / 2, w2 - f / 2): g.box(fr, (*(c + q.u * a), 0), (f, .06, q.h), "bronze_dark", rot_of(q.n), .003)
            for z in (0.0, q.h - f): g.box(fr, (*c, z), (q.w - 2 * f, .06, f), "bronze_dark", rot_of(q.n), .003)
            A, B = c - q.u * (w2 - f), c + q.u * (w2 - f); gl.pane(A if (right(B - A) @ q.n) > 0 else B, B if (right(B - A) @ q.n) > 0 else A, f + g.z0, q.h - f + g.z0, "glass_door", 5, s.g.rnd.random()); return
        if not q.asset: return
        id = s.D.pick(q.asset, q.w, q.h, q.t, q.hand)
        if not id: return
        ow, oh = s.D.opening(id); it = s.add(id, q.c, rot=rot_of(q.n), wd=[q.w + s.D.cat[id]["size"][0] - ow, s.D.cat[id]["size"][1]] if abs(ow - q.w) > .004 else None, part="doors", ref=q.id)
        if abs(oh - q.h) > .035: problem(f"door {q.id}: asset {id} is {oh} high, opening {q.h}")

    def stair_heads(s):
        """guard rails and edge trim on the top landings"""
        g = s.g; p = g.part("stairs")
        for st in s.D.core["stairs"]:
            room = next((r for b in s.blocks.values() for r in b.rooms if r.poly.intersection(Polygon(st["poly"])).area > 1), None); hole = next((h for h in s.holes if h.intersects(Polygon(st["poly"]).buffer(-.2))), None)
            if room is None or hole is None: problem(f"stair {st['id']}: no head house or no slab opening"); continue
            last = st["flights"][-1]["treads"][-1] if st.get("flights") else None; r = ring(orient(hole, 1.0).exterior.coords)
            for a, b in zip(r, r[1:] + r[:1]):
                l = LineString([a, b])
                if l.length < .05: continue
                wall = Point(l.interpolate(.5, True)).distance(room.poly.boundary)
                if wall > .003: g.part("slab").quad("plaster_white", (*b, g.z0 - FIN), (*a, g.z0 - FIN), (*a, g.z0), (*b, g.z0))
                if wall < .15: continue
                u = unit(np.subtract(b, a)); n = right(u); g.box(p, (*(np.add(a, b) / 2 + n * .017), -.012), (l.length, .04, .0148), "steel_brushed", math.degrees(math.atan2(u[1], u[0])))      # nosing
                if last: l = l.difference(LineString(last).buffer(.1))
                for q in [l] if l.geom_type == "LineString" else list(getattr(l, "geoms", [])):
                    if q.is_empty or q.length < .1: continue
                    A, B = np.array(q.coords[0]) + n * .05, np.array(q.coords[-1]) + n * .05; L = math.dist(A, B); g.tube(p, [(*A, 1.08), (*B, 1.08)], .021, "handrail_steel", 10); g.beam(p, (*A, .1), (*B, .1), .012, .035, "steel_painted_dark"); k = max(1, round(L / .11))
                    for i in range(k + 1): c = A + (B - A) * i / k; g.cyl(p, c, .02 if i in (0, k) else .006, 0 if i in (0, k) else .1, 1.075, "steel_painted_dark", 8 if i in (0, k) else 5, top="steel_painted_dark" if i in (0, k) else None)          # dark bars below a steel handrail, like the flights of interior_core.py

    # ------------------------------------------------------------------ slab and deck
    def build_slab(s):
        g = s.g; body = s.inner.difference(unary_union(s.holes)); wells = unary_union([h for h in s.holes if any(h.intersection(Polygon(q["poly"])).area > 1 for q in s.D.core["stairs"])]).boundary
        g.stack(g.part("slab"), [(-s.D.slab, -FIN, body)], lambda m, n, a, z, l: ("plaster_white" if Point(*m[:2]).distance(wells) < .01 else "concrete_light", None), lambda q, z: [(q, "roof_membrane")], lambda q, z: [(q, "concrete_light")])          # the slab edge in the stair wells is plastered like the walls above and below

    def wall_faces(s):
        """inner faces of walls of the exterior model along the slab edge: [(a, b)] with the outside on the right, found by ray casts, else design values"""
        t = s.d["tower_screen"]; x0, y0 = t["wall_x"], t["wall_y"]; E = ring(orient(s.inner, 1.0).exterior.coords); out = []; b = s.inner.bounds; ex = t["end_x"]; seg = s.D.exterior_section(s.D.ffl + .6)

        def face(a, q, nom):      # moves the edge a->q (outside right) to the wall face found at 0.6 m height
            if seg is None: return nom
            d = unit(np.subtract(q, a)); n = right(d); hits = []
            for f in (.2, .4, .6, .8):
                o = np.array(a) + (np.array(q) - a) * f - n * 3.0; h = s.D.first_hit(seg, o, n, 3.6)
                if h is not None: hits.append(h - 3.0)
            return float(np.median(hits)) if len(hits) >= 2 else None
        for i, a in enumerate(E):
            q = E[(i + 1) % len(E)]; d = unit(np.subtract(q, a)); n = right(d); m = np.add(a, q) / 2; L = math.dist(a, q)
            if n[1] < -.99 and m[0] < ex: nom, name = y0 - a[1], "tower screen SW"; q = (ex, q[1])
            elif n[0] < -.99 and abs(a[0] - b[0]) < .01: nom, name = x0 - a[0], "tower screen NW"
            elif n[1] > .5 or (n[0] > .9 and m[1] > 27): nom, name = 0.0, "N wall" if abs(n[0]) > .1 and n[1] > .5 else "NE parapet" if n[1] > .5 else "wing parapet"
            else: continue
            f = face(a, q, -nom); f = -nom if f is None else f
            if abs(f + nom) > .02: note(f"{name}: wall face of bld_exterior.glb lies {f + nom:+.3f} m from the expected line, used as built")
            out.append((np.array(a) + n * f, np.array(q) + n * f, name))
        for i in range(len(out)):        # corner points of neighbouring faces
            a, b, _ = out[i]; c, e, _ = out[(i + 1) % len(out)]
            if math.dist(b, c) < 2.5 and abs(cross2(b - a, e - c)) > 1e-6: u, v = b - a, e - c; t1 = cross2(c - a, v) / cross2(u, v); x = a + u * t1; out[i] = (a, x, out[i][2]); out[(i + 1) % len(out)] = (x, e, out[(i + 1) % len(out)][2])
        return out

    def build_deck(s):
        g, d = s.g, s.d["deck"]; F, T = g.part("floor"), g.part("trim"); up = s.d["upstand"]; dr = d["drain"]; faces = s.walls_in = s.wall_faces(); room = s.inner
        for a, b, _ in faces:            # strip under the exterior wall bodies and the upstand
            u = unit(b - a); n = right(u); room = room.difference(Polygon([a - n * (up["t"] + .002) - u * .0, b - n * (up["t"] + .002) + u * .0, b + n * 3, a + n * 3]))
        s.free = room.difference(s.foot).difference(s.screen).difference(s.tech); s.free = unary_union([q for q in polys(s.free) if q.area > .01 * s.free.area])          # without the corner inside the tower screen
        drains = unary_union([strip(q, dr["w"]) for q in dr["paths"]]).intersection(s.free); region = s.free.difference(drains); s.deck_shape = region; count = 0
        plan = unary_union([mitre(q, -.04) for q in s.planter_shapes().values()]); region = region.difference(plan).difference(getattr(s, "_floors", Polygon()))
        for z in d["zones"]: count += g.deck(F, region, z, d["texture"], d["mat"])
        for path in dr["paths"]:          # slot drain: two steel edges with a dark gap
            full = strip(path, dr["w"]).intersection(s.free); slot = strip(path, dr["slot"]).intersection(full); g.flat(F, "steel_brushed", full.difference(slot), -.003, rot=0 if abs(path[0][0] - path[-1][0]) < abs(path[0][1] - path[-1][1]) else math.pi / 2); g.flat(F, "panel_dark", slot, -.02)
            for q in polys(slot): F.sides("panel_dark", ring(orient(q, 1.0).exterior.coords)[::-1], g.z0 - .02, g.z0 - .003)
        for q in polys(region):          # step down to the membrane of the technical zone
            for r in [ring(orient(q, 1.0).exterior.coords)] + [ring(i.coords) for i in orient(q, 1.0).interiors]:
                for a, b in zip(r, r[1:] + r[:1]):
                    a, b = np.array(a), np.array(b)
                    if math.dist(a, b) > .01 and s.tech.contains(Point(*((a + b) / 2 + right(unit(b - a)) * .02))): g.q(T, "alu_silver", (*a, -FIN), (*b, -FIN), (*b, 0), (*a, 0))
        for a, b, _ in faces:            # white upstand with flashing
            u = unit(b - a); n = right(u); line = LineString([a - n * (up["t"] / 2 + .002), b - n * (up["t"] / 2 + .002)]).difference(unary_union([s.foot, s.screen]).buffer(.02))
            for q in [line] if line.geom_type == "LineString" else list(line.geoms):
                if q.length < .1: continue
                A, B = np.array(q.coords[0]), np.array(q.coords[-1]); body = LineString([A, B]).buffer(up["t"] / 2, cap_style=2); g.prism(T, body, -FIN, up["h"], "stucco_white", "stucco_white", None, .006)
                cap = LineString([A - n * .006, B - n * .006]).buffer(up["t"] / 2 + .006, cap_style=2); g.prism(T, cap, up["h"] + .001, up["h"] + up["flash"], "alu_silver", "alu_silver", "alu_silver", .004)
        s.slabs = count

    # ------------------------------------------------------------------ glass balustrade
    def build_balustrade(s):
        d, g = s.d["balustrade"], s.g; T, Gl = g.part("trim"), g.part("glass"); off = d["se_off"]; o = ring(orient(mitre(s.D.outline, -off), 1.0).exterior.coords); i = max(range(len(o)), key=lambda i: o[i][0] - o[i][1] * .01); c0 = o[i]; c1 = o[(i + 1) % len(o)]
        yn = max(q[1] for q in s.D.common["inner"] if q[0] > 59); f = (yn - .002 - c0[1]) / (c1[1] - c0[1]); c1 = tuple(np.add(c0, np.subtract(c1, c0) * f)); slot = [tuple(q) for q in d["slot"]]; front = [tuple(q) for q in d["front"]]
        ret, kerb = d.get("screen_return"), d["kerb"]          # glass from the set-back run to the end of the tower screen, on the kerb strip of the facade
        if ret:
            c = s.D.exterior_cover(g.z0 + kerb - .03, g.z0 + kerb + .03).intersection(box(slot[0][0] - 1, ret["y"] + .05, slot[0][0] + 1, ret["y"] + .6)); xe = (slot[0][0] + ret["overhang"] if c.is_empty else c.bounds[2]) - ret["inset"]; slot[0] = (xe, slot[0][1])
        path = [*([(slot[0][0], ret["y"] + .002)] if ret else []), slot[0], front[0], front[1], c0, c1]; J = sorted(q for x in s.D.series(d["joints"], "balustrade.joints") for q in [x + (s.pitch(d) / d["posts_per_joint"]) * k for k in range(d["posts_per_joint"])])
        x0, xi, yi, y0 = s.d["tower_screen"]["end_x"], *s.slot_corner(), min(q[1] for q in s.D.common["inner"]); w = d["shoe"]["w"] / 2 + .012          # white kerb that carries the set-back run beside the balcony slot
        k = Polygon([(min(x0, xi), yi + .002), (xi + .002, yi + .002), (xi + .002, y0 + .002), (front[0][0] + w, y0 + .002), (front[0][0] + w, front[0][1] + w), (min(x0, xi), front[0][1] + w)]).buffer(0)
        k = k.difference(box(-1, -1, x0 + .002, 60)).difference(s.D.exterior_cover(g.z0 + kerb - .03, g.z0 + kerb + .03).buffer(.001)); g.prism(T, k, -FIN, kerb, "stucco_white", "stucco_white", None, .008); s.kerb = k
        for a, b in zip(path[:-1], path[1:]):
            a, b = np.array(a, float), np.array(b, float); u = unit(b - a); n = right(u); L = math.dist(a, b); pts = np.linspace(.05, .95, 7)[:, None] * (b - a) + a; h = s.D.exterior_top(pts, g.z0 - .3, g.z0 + .6) - g.z0; h = h[~np.isnan(h)]; on = LineString([a, b]).buffer(.02).intersects(k.buffer(-.03))
            z = kerb if on or len(h) < 4 else float(np.median(h)); z += .001
            if len(h) >= 4 and not on and abs(z - kerb) > .02: note(f"balustrade {tuple(np.round(a, 1))}-{tuple(np.round(b, 1))}: kerb of bld_exterior.glb is {z:.3f} above the deck (photogrammetry {kerb}), shoe placed on it")
            horizontal = abs(u[0]) > .999; m = [q - a[0] for q in J if a[0] + .5 < q < b[0] - .5] if horizontal and L > 20 else list(np.linspace(0, L, max(2, round(L / 1.2885) + 1))[1:-1]); st = [.0, *m, L]; ang = math.degrees(math.atan2(u[1], u[0])); sw, sh = d["shoe"]["w"], d["shoe"]["h"]; pw, pd = d["post"][1], d["post"][0] * 2; rh, rw = d["rail"][1], d["rail"][0]; ztop = d["top"]
            for sgn in (-1, 1): g.box(T, (*((a + b) / 2 + n * sgn * (sw / 4 + .004)), z), (L + (sw if horizontal else 0), sw / 2 - .008, sh), "steel_brushed", ang, .004)          # shoe: two jaws, glass between
            g.box(T, (*((a + b) / 2), z), (L, .018, sh - .012), "rubber_black", ang); g.box(T, (*((a + b) / 2), ztop - rh), (L + rw, rw, rh), "pergola_dark", ang, .004)
            for i, t in enumerate(st):
                if i == len(st) - 1 and not np.allclose(b, path[-1]): continue
                c = a + u * min(max(t, .03 if i == 0 and np.allclose(a, path[0]) else 0), L - (.03 if np.allclose(b, path[-1]) else 0)); g.box(T, (*c, z + sh - .01), (pw, pd, ztop - rh - z - sh + .012), "pergola_dark", ang, .003)
            for t0, t1 in zip(st[:-1], st[1:]):
                A, B = a + u * (t0 + pw / 2 + .008), a + u * (t1 - pw / 2 - .008); Gl.pane(A, B, z + sh - .008 + g.z0, ztop - rh - .004 + g.z0, "glass_balustrade", 3, g.rnd.random())
        s.rail_path = path

    def pitch(s, d): J = s.D.series(d["joints"]); return abs(J[0] - J[1])

    def slot_corner(s):
        r = [q for q in s.D.common["inner"] if 15 < q[0] < 26 and 1 < q[1] < 6]; q = max(r, key=lambda q: q[0]); return q[0], q[1]

    # ------------------------------------------------------------------ pergolas
    def build_canopies(s):
        d = s.d["canopies"]; g = s.g; fr, led = g.part("frames"), g.part("led"); bm, rb, bl = d["beam"], d["rib"], d["blades"]; top = bm["top"]; s.can = {}; rims = unary_union([b.rim for b in s.blocks.values()]); lp = s.D.ph["canopies"]["louvres"]
        for c in d["list"]:
            o = [tuple(q) for q in c["outline"]]; P = Polygon(o)
            if not P.is_valid: problem(f"canopy {c['id']}: outline is not a simple polygon"); P = P.buffer(0)
            P = P.difference(s.screen.buffer(.002, join_style=2)) if c.get("rear_on_screen_to_x") else P; P = max(polys(P), key=lambda q: q.area); inn = mitre(P, -bm["w"]); s.can[c["id"]] = (P, inn); body = P.difference(inn)
            g.prism(fr, body, top - bm["h"], top - .002, bm["mat"], "pergola_dark", "pergola_dark", .008); g.prism(fr, mitre(P, .008).difference(mitre(inn, -.002)), top - .001, top + bm["cap"], "alu_silver", "alu_silver", "alu_silver", .004)
            r = ring(orient(inn, 1.0).exterior.coords); z = top - bm["h"] + .012; w = d["led"]["w"]             # light line in a channel on the inner side of the frame
            for a, b in zip(r, r[1:] + r[:1]):
                a, b = np.array(a), np.array(b); u = unit(b - a); n = -right(u); L = math.dist(a, b)
                if L < .4: continue
                A, B = a + u * .03 + n * .022, b - u * .03 + n * .022; g.box(fr, (*((A + B) / 2 + n * .004), z + .002), (L - .06, w + .02, .032), "pergola_dark", math.degrees(math.atan2(u[1], u[0]))); q = [A - n * w / 2 + n * .004, B - n * w / 2 + n * .004, B + n * w / 2 + n * .004, A + n * w / 2 + n * .004]
                v = [(*x, z) for x in q]; v = v if np.cross(np.subtract(v[1], v[0]), np.subtract(v[2], v[0]))[2] < 0 else v[::-1]; g.q(led, "roof_led", *v); s.lamp((A + B) / 2 + n * .004, z, (L - .06, w), "roof_led", math.degrees(math.atan2(u[1], u[0])), "canopy")
        zc = top - rb["below_top"] - rb["h"] / 2; zb = top - bl["z_below_top"]; s.n_ribs = s.n_blades = 0
        for f in lp["fields"]:
            if f["canopy"] not in s.can: problem(f"louvre field for unknown canopy {f['canopy']}"); continue
            k = 0 if f["runs"] == "y" else 1; along, across = ("y", "x") if k == 0 else ("x", "y"); pos, rng = f[across], f[along]; pairs = list(zip(str(pos).split(" and "), s.ranges(rng))) if isinstance(rng, str) else [(pos, rng)]
            for po, (n0, n1) in pairs:
                po = po if not isinstance(po, str) or "pitch" in po or "k" in po or ".." not in po else f"{po}, pitch {lp['pitch']}"; xs = sorted(s.D.series(po, f["where"])); full = [xs[0]]
                for x in xs[1:]:
                    m = round((x - full[-1]) / lp["pitch"]); full += list(np.linspace(full[-1], x, max(1, m) + 1)[1:])
                inn = s.can[f["canopy"]][1].difference(rims.buffer(.003, join_style=2)); ext = {}
                for x in full:
                    e = s.extent(inn, k, x, n0, n1)
                    if e is None: problem(f"louvre {f['canopy']} {f['where']} at {across}={x:.2f} has no room between frame and roof"); continue
                    ext[x] = e; a, b = ((x, e[0]), (x, e[1])) if k == 0 else ((e[0], x), (e[1], x)); g.beam(fr, (*a, zc), (*b, zc), rb["w"], rb["h"], rb["mat"], bevel=.004); u = unit(np.subtract(b, a)); g.beam(fr, (*(np.add(a, u * .004)), zc + rb["h"] / 2 + .003), (*(np.subtract(b, u * .004)), zc + rb["h"] / 2 + .003), rb["cap_w"], .006, "alu_silver", bevel=.002); s.n_ribs += 1
                for x, y in zip(full[:-1], full[1:]):
                    if x not in ext or y not in ext: continue
                    m = (y - x - rb["w"]) / bl["n"]; e0, e1 = max(ext[x][0], ext[y][0]), min(ext[x][1], ext[y][1]); t = math.radians(bl["tilt"])
                    for i in range(bl["n"]):
                        c = x + rb["w"] / 2 + (i + .5) * m; e = s.extent(inn, k, c, n0, n1) or (e0, e1); e = (max(e[0], min(ext[x][0], ext[y][0])), min(e[1], max(ext[x][1], ext[y][1]))); a, b = ((c, e[0] + .004), (c, e[1] - .004)) if k == 0 else ((e[0] + .004, c), (e[1] - .004, c)); sd = (math.cos(t), 0, math.sin(t)) if k == 0 else (0, math.cos(t), math.sin(t)); nrm = np.cross(sd, (0, 1, 0) if k == 0 else (1, 0, 0))
                        g.beam(fr, (*a, zb), (*b, zb), bl["w"], bl["t"], rb["mat"], up=nrm); s.n_blades += 1
        for q in d["posts"]: g.box(fr, (*q["p"], 0), (q["size"], q["size"], top - bm["h"]), "bronze_dark", 0, .004)

    @staticmethod
    def ranges(t):
        import re
        return [tuple(float(q) for q in re.findall(r"[\d.]+", p)[:2]) for p in t.split(" and ")]

    @staticmethod
    def extent(shape, k, x, n0, n1):
        """longest free stretch at x that holds the middle of the nominal range; ends snap to frame or roof when these are near"""
        l = LineString([(x, -5), (x, 60)] if k == 0 else [(-5, x), (90, x)]).intersection(shape); m = (n0 + n1) / 2; best = None
        for q in [l] if l.geom_type == "LineString" else list(getattr(l, "geoms", [])):
            if q.is_empty: continue
            t = sorted(c[1 - k] for c in q.coords); a, b = t[0], t[-1]
            if a - .3 <= m <= b + .3: best = (a, b)
        if best is None: return None
        a, b = best; return (a if abs(a - n0) < 1.0 else n0, b if -1.0 < b - n1 < 3.5 else n1)

    # ------------------------------------------------------------------ cladding, wall lights
    def build_cladding(s):
        d, g = s.d["cladding"], s.g; W, T, led = g.part("walls"), g.part("trim"), g.part("led"); slots, L = d["slots"], d["lamp"]; F = s.faces
        for i in d["items"]:
            f = F[(i["block"], i["face"])]; b = s.blocks[i["block"]]; cuts = []
            for q in b.doors:
                if abs(np.dot(q.n, f.n)) > .9 and abs(q.c[1 - f.axis] - f.at) < .6: cuts.append((q.c[f.axis] - q.w / 2 - .06, q.c[f.axis] + q.w / 2 + .06, -1, q.h + .06)); s.frame(f, q)
            cuts += [(q["s"] - q["w"] / 2 - .035, q["s"] + q["w"] / 2 + .035, -1, 9) for q in slots if (q["block"], q["face"]) == (i["block"], i["face"])]; a, e = max(i["from"], f.lo), min(i["to"], f.hi)
            if i["type"] == "battens": s.n_battens = getattr(s, "n_battens", 0) + g.battens(W, f, a, e, d["battens"], cuts)
            elif i["type"] == "boards":
                g.boards(W, f, max(a, f.lo + .007), min(e, f.hi - .007), d["boards"], cuts, i.get("posts", []))          # not beyond the bevel of the wall edge
                for q in i.get("posts", []): c = f.p(q, .02, 0); g.box(T, (*c[:2], .02), (.05, .04, d["boards"]["z"][1] - .02), "bronze_dark", f.rot, .003)
            elif i["type"] == "panel":
                t, zt = .012, 3.47; mine = [(max(c0, a), min(c1, e), h) for c0, c1, _, h in cuts if c1 > a + .01 and c0 < e - .01]; spans = [(a, e, 0.0)]          # plaster coat, 12 mm, closed at its edges
                for c0, c1, h in mine: spans = [q for x, y, z in spans for q in ((x, min(y, c0), z), (max(x, c1), y, z)) if q[1] - q[0] > .02]
                for x, y, z in spans + [(c0, c1, h) for c0, c1, h in mine if h < zt - .02]:
                    l, r = f.lr(x, y); u = abs(r - l); q = lambda s_, o, z_: f.p(s_, o, z_); g.q(W, i["mat"], q(l, t, z), q(r, t, z), q(r, t, zt), q(l, t, zt), [(0, z), (u, z), (u, zt), (0, zt)])
                    g.q(W, i["mat"], q(l, 0, z), q(l, t, z), q(l, t, zt), q(l, 0, zt)); g.q(W, i["mat"], q(r, t, z), q(r, 0, z), q(r, 0, zt), q(r, t, zt)); g.q(W, i["mat"], q(l, t, zt), q(r, t, zt), q(r, 0, zt), q(l, 0, zt))
                    if z > 0: g.q(W, i["mat"], q(l, 0, z), q(r, 0, z), q(r, t, z), q(l, t, z))
            else: problem(f"cladding type {i['type']} is unknown")
        for q in slots:
            f = F[(q["block"], q["face"])]; z0, z1 = q["z"]; h = q["w"] / 2; l, r = f.lr(q["s"] - h, q["s"] + h); g.q(led, "slot_glow", f.p(l, .008, z0), f.p(r, .008, z0), f.p(r, .008, z1), f.p(l, .008, z1))
            for e in (-1, 1): c = f.p(q["s"] + e * (h + .014), .024, 0); g.box(T, (*c[:2], .03), (.026, .05, d["battens"]["z"][1] - .03), "bronze_dark", f.rot, .003)
            for z in (.03, z1): c = f.p(q["s"], .014, 0); g.box(T, (*c[:2], z), (2 * h + .002, .026, (z0 - .03) if z < 1 else d["battens"]["z"][1] - z1), "bronze_dark", f.rot)
            s.lamp(f.p(q["s"], .01, 0), (z0 + z1) / 2, (q["w"], z1 - z0), "slot_glow", f.rot, "slot", [*f.n, 0])
        for q in [x for x in slots if x.get("lamp")] + d["lamps"]:
            f = F[(q["block"], q["face"])]; c = f.p(q["s"], L["off"] + .036, 0)[:2]; r = L["d"] / 2; z0, z1 = L["z"] - L["h"] / 2, L["z"] + L["h"] / 2; g.lathe(T, c, [(r - .012, z0 + .02), (r - .004, z0), (r, z0 + .004), (r, z1 - .004), (r - .004, z1), (r - .012, z1 - .02)], "metal_black", 20); w = f.p(q["s"], (L["off"] + .036) / 2, 0)[:2]; g.box(T, (*w, L["z"] - .03), (.06, L["off"] + .036 - r + .004, .06), "metal_black", f.rot, .004)
            for z, up in ((z0 + .018, False), (z1 - .018, True)): g.flat(led, "spot_warm", Point(c).buffer(r - .011, 5), z, up)
            ar = math.pi * (r - .011) ** 2; s.lamp(c, z0 + .015, (2 * r - .022,) * 2, "spot_warm", 0, "wall lamp", None, ar); s.lamp(c, z1 - .015, (2 * r - .022,) * 2, "spot_warm", 0, "wall lamp", [0, 0, 1], ar)
        z = d["grazer"]
        for q in z["runs"]:
            f = F[(q["block"], q["face"])]; m = (q["from"] + q["to"]) / 2; n = q["to"] - q["from"]; c = f.p(m, z["off"], 0)[:2]; g.box(T, (*c, z["z"] + .002), (n, z["w"] + .016, .045), "bronze_dark", f.rot, .003); l, r = f.lr(q["from"] + .01, q["to"] - .01); w = z["w"] / 2
            v = [f.p(l, z["off"] - w, z["z"]), f.p(r, z["off"] - w, z["z"]), f.p(r, z["off"] + w, z["z"]), f.p(l, z["off"] + w, z["z"])]; v = v if np.cross(np.subtract(v[1], v[0]), np.subtract(v[2], v[0]))[2] < 0 else v[::-1]; g.q(led, "roof_led", *v); s.lamp(c, z["z"], (n - .02, z["w"]), "roof_led", f.rot, "grazer")
        b = d["box"]; f = F[(b["block"], b["face"])]; g.box(T, (*f.p(b["s"], .04 + b["d"] / 2, 0)[:2], b["z"][0]), (b["w"], b["d"], b["z"][1] - b["z"][0]), "metal_black", f.rot, .006)

    def frame(s, f, q):
        """dark flat frame around a door opening in the cladding"""
        g = s.g; T = g.part("trim"); w = .05
        for e in (-1, 1): c = f.p(q.c[f.axis] + e * (q.w / 2 + w / 2 + .004), .026, 0); g.box(T, (*c[:2], 0), (w, .052, q.h + w + .004), "bronze_dark", f.rot, .003)
        c = f.p(q.c[f.axis], .026, 0); g.box(T, (*c[:2], q.h + .004), (q.w + .008, .052, w), "bronze_dark", f.rot, .003)

    # ------------------------------------------------------------------ screens
    def build_screens(s):
        d, g = s.d["screens"], s.g; W, T, fr = g.part("walls"), g.part("trim"), g.part("frames"); w = d["wall"]; ga = w["gate"]; y = w["line"][0][1]; cut = rect(ga["at"] - ga["w"] / 2, y - w["t"], ga["at"] + ga["w"] / 2, y + w["t"]); m = w["mat"]
        g.stack(W, [(-FIN, ga["h"], s.screen.difference(cut)), (ga["h"], w["h"], s.screen)], lambda *a: (m, None), lambda q, z: [(q, m)], lambda q, z: [(q, m)]); g.prism(T, mitre(s.screen, .012), w["h"] + .001, w["h"] + .014, "alu_white", "alu_white", "alu_white", .005)
        s.place_door(None, _door("tech gate", np.array([ga["at"], y]), np.array([0, 1.0]), np.array([1.0, 0]), ga["w"], ga["h"], w["t"], ga["asset"], False, "l", False, cut)); g.flat(g.part("floor"), "porcelain_corridor", cut.intersection(s.screen), 0)
        for q in d["louvred"]:
            a, b = np.array(q["a"], float), np.array(q["b"], float); u = unit(b - a); L = math.dist(a, b); ang = math.degrees(math.atan2(u[1], u[0])); h = q["h"]; g0, g1 = q["gate"]; st = [0.03]
            for t0, t1 in ((0.03, g0), (g1, L - .03)): st += list(np.linspace(t0, t1, max(1, round((t1 - t0) / 1.45)) + 1))[0 if t0 == g1 else 1:]
            for t in st: c = a + u * t; g.box(fr, (*c, -FIN), (.06, .06, h + FIN), "pergola_dark", ang, .004); g.box(fr, (*c, -FIN), (.16, .16, .012), "steel_galv", ang)
            n = round((h - .16) / .135); tl = math.radians(38); perp = np.array([-u[1], u[0]])
            for t0, t1 in zip(st[:-1], st[1:]):
                gate = abs(t0 - g0) < 1e-6; e = .045 if gate else .031; A, B = a + u * (t0 + e), a + u * (t1 - e)
                for i in range(n): z = .12 + (i + .5) * (h - .16) / n; g.beam(fr, (*A, z), (*B, z), .11, .012, "pergola_dark", up=(*(perp * -math.sin(tl)), math.cos(tl)))
                for z in ((.09, h - .02) if gate else (h - .02,)): g.beam(fr, (*A, z), (*B, z), .05, .04, "pergola_dark", bevel=.003)
                if gate: c = a + u * (t1 - .11) + perp * .05; g.box(T, (*c, 1.0), (.03, .05, .14), "steel_brushed", ang, .004)

    def build_tower_screen(s):
        d, g = s.d["tower_screen"], s.g; T, led = g.part("trim"), g.part("led"); H = d["top"]; w0, d0, d1 = d["rib"]
        for a, b, name in s.walls_in:
            if name.startswith("wing") or name.startswith("NE"): continue
            line = LineString([a, b]).difference(s.tech.buffer(.3)) if name == "N wall" else LineString([a, b])
            if line.is_empty or line.length < 1: continue
            if name == "N wall": q = line if line.geom_type == "LineString" else max(line.geoms, key=lambda q: q.length); a, b = np.array(q.coords[0]), np.array(q.coords[-1])
            u = unit(b - a); n = -right(u); L = math.dist(a, b); k = max(1, round((L - 1.0) / d["rib_pitch"])); ts = np.linspace(.5, L - .5, k + 1); ang = math.degrees(math.atan2(u[1], u[0])); up = s.d["upstand"]; b0 = up["h"] + .02
            for i, t in enumerate(ts):          # tapered steel fin with foot plate
                c = a + u * t; P = lambda o, x, z: (*(c + n * o + u * x), z); e = .006
                for x, sg in ((e, 1), (-e, -1)): v = [P(.003, x, b0), P(d0, x, b0), P(d1, x, H), P(.003, x, H)]; w = [(.003, b0), (d0, b0), (d1, H), (.003, H)]; ok = np.cross(np.subtract(v[1], v[0]), np.subtract(v[2], v[0])) @ np.array([*u, 0]) * sg > 0; s.g.q(T, "alu_white", *(v if ok else v[::-1]), w if ok else w[::-1])
                for v, o in (([P(.003, -e, b0), P(.003, e, b0), P(.003, e, H), P(.003, -e, H)], (*-n, 0)), ([P(.003, -e, H), P(.003, e, H), P(d1, e, H), P(d1, -e, H)], (0, 0, 1))): s.g.q(T, "alu_white", *(v if np.cross(np.subtract(v[1], v[0]), np.subtract(v[2], v[0])) @ np.array(o) > 0 else v[::-1]))
                g.beam(T, P(d0, 0, b0), P(d1, 0, H), .05, .012, "alu_white", up=(*n, 0), bevel=.002); g.box(T, (*(c + n * (d0 / 2 + .01)), b0 - .012), (.16, d0 + .02, .012), "steel_galv", ang, .002)
                for x in (-.055, .055): g.cyl(T, c + n * (d0 - .02) + u * x, .009, b0, b0 + .016, "steel_galv", 6, top="steel_galv")
            off = lambda z: d0 + (d1 - d0) * (z - b0) / (H - b0)
            for z in d["rail_z"]:
                if z < H - .1: g.tube(T, [(*(a + u * .2 + n * (off(z) - .035)), z), (*(b - u * .2 + n * (off(z) - .035)), z)], .021, "alu_white", 10)
            for i in range(0, k, d["brace_every"]):          # crossed rods
                z0, z1 = d["rail_z"][0], d["rail_z"][1]; o0, o1 = off(z0) - .035, off(z1) - .035
                for p, q in (((ts[i], z0, o0), (ts[i + 1], z1, o1)), ((ts[i], z1, o1), (ts[i + 1], z0, o0))): g.tube(T, [(*(a + u * p[0] + n * p[2]), p[1]), (*(a + u * q[0] + n * (q[2] - .012)), q[1])], .006, "steel_brushed", 6)
            for i in range(0, k, d["washer_every"]):
                m = (ts[i] + ts[i + 1]) / 2; c = a + u * m + n * (up["t"] + .06); g.box(T, (*c, 0), (.9, .07, .035), "metal_black", ang, .004); v = [(*(c + u * x + n * y), .038) for x, y in ((-.43, -.022), (.43, -.022), (.43, .022), (-.43, .022))]; v = v if np.cross(np.subtract(v[1], v[0]), np.subtract(v[2], v[0]))[2] > 0 else v[::-1]; g.q(led, "roof_led", *v); s.lamp(c, .039, (.86, .044), "roof_led", ang, "washer", [0, 0, 1])
