#!/usr/bin/env python3
"""bld_facade_<name>.glb: the outer skin of one kind of storey, z = 0 at its finished floor, by rules from the plan's outline, façade runs and building.json → style.

The outline is walked once around. What the plan calls curtain or recessed becomes a glazed wall on its mullion lines, everything else a solid wall with cladding, deep windows and doors; corners are made for
whatever meets there, at any angle; balconies, soffits below overhangs and the closing band above a recess follow from the rooms and from the outline of the storey above.
    python3 status/pipeline/shell/facade.py [name …]        SHOWCASE_ROOT = the building"""
from types import SimpleNamespace as O
from skin import *

TURN = 1e-3
PARTS = ("glass", "frames", "walls", "trim", "slab", "floor", "led", "lights", "proxy")


def facades():
    """name → storeys with that façade, bottom up. Without names in levels.json: one per role, and one more for every office floor whose outline, runs or balconies differ or that stands back from the one below"""
    out, seen = {}, {}
    for l in levels():
        n = l.get("facade")
        if not n:
            if l["role"] != "office": n = {"ground": "ground", "roof": "roof"}.get(l["role"], l["role"])
            else:
                P = load_level(l["plan"]); key = json.dumps([P["outline"], [[f["kind"], f["a"], f["b"], f["windows"], f["stations"]] for f in P["facade"]], [r["poly"] for r in P["rooms"] if r["kind"].startswith("balcony")], l["id"] if (B := below(l)) and terraces(P, B) else ""]); n = seen.setdefault(key, "typ" + (str(len(seen) + 1) if seen else ""))
        out.setdefault(n, []).append(l)
    return out


def section(f, D, look):
    """section of the glazing system: glass where the plan draws it, caps in front of it, frame behind it down to the room side"""
    g = (f.get("profile") or {}).get("glass") or [.06, .10]; g0 = min(g[0], D - .11)
    if g0 < .045 and not look.fins: return Sys(name="flush", cap=(0.0, .014), wf=.05, neck=.034, glass=.020, frame=(.034, D), wi=.050, tr=(0.0, .014), flush=True)
    gl = max(g0, .05) + .012; c1 = gl - .036; c0 = -.18 if look.fins else 0.0; return Sys(name="outer", cap=(c0, c1), wf=.054, neck=.034, glass=gl, frame=(gl + .014, D), wi=.060, tr=(min(.012, c1 - .014), c1), flush=False)


class Storey:
    def __init__(s, P, h, ceil, name, look, above=None, ground=False, K=None, under=None):
        s.P, s.h, s.ceil, s.look, s.name, s.ground, s.head, s.spare = P, h, ceil, look, name, ground, False, (); s.walls = P.get("walls") or []; s.K = K or Kit(); s.N = {k: f"facade_{name}/{k}" for k in PARTS}
        s.out = ccw(P["outline"]); s.poly = Polygon(s.out).buffer(0); s.inner = Polygon(ccw(P["inner"])).buffer(0); s.ring = LineString([*s.inner.exterior.coords]); s.E = [O(R=Run((a, b), f"e{i}"), i=i, parts=[]) for i, (a, b) in enumerate(zip(s.out, s.out[1:] + s.out[:1])) if math.dist(a, b) > .02]
        s.bal = [r for r in P["rooms"] if r["kind"].startswith("balcony") and not (under and lying(r, under))]; deep = [r for r in s.bal if under and not Polygon(r["poly"]).buffer(-2).is_empty]
        if deep: s.bal = [r for r in s.bal if r not in deep]; problem(f"{name}: {', '.join(r.get('id', '?') for r in deep)}: more than 4 m deep and nothing below it: a terrace of the storey below on a sheet that stands for both, not built here")
        s.above = above; s.over = []; s.lies = terraces(P, under) if under else []
        if above: s.over = [q for q in polys_of(Polygon(above["outline"]).buffer(0).difference(s.poly.buffer(.02, join_style=2)).buffer(-.05, join_style=2).buffer(.05, join_style=2), .25)]
        s.walk(); s.corners()

    # ---------------------------------------------------------------- reading the outline
    def depth(s, R, at):
        """distance from the outer line to the room side at `at` metres along a wall; None = no room behind it (end of another wall)"""
        g = LineString([R.xy(at, .02), R.xy(at, .9)]).intersection(s.ring); q = [Point(v) for k in (g.geoms if hasattr(g, "geoms") else [g]) for v in getattr(k, "coords", [])] if not g.is_empty else []
        d = sorted(R.d_of((v.x, v.y)) for v in q); return d[0] if d and d[0] > .05 else None

    def walk(s):
        for f in s.P["facade"]:
            r = Run(f); e = next((e for e in s.E if r.t @ e.R.t > .9995 and abs(e.R.d_of(r.a)) < .08 and abs(e.R.d_of(r.b)) < .08 and min(e.R.L, e.R.s_of(r.b)) - max(0, e.R.s_of(r.a)) > .05), None)
            if not e: problem(f"{s.name}: façade run {r.id} does not lie on the outline: left out"); continue
            a, b = max(0.0, e.R.s_of(r.a)), min(e.R.L, e.R.s_of(r.b)); e.parts.append(O(a=a, b=b, glass=f["kind"] in ("curtain", "recessed"), f=f, off=e.R.s_of(r.a)))
        for e in s.E:                                                    # gaps are solid wall; neighbours of one kind become one piece
            e.parts.sort(key=lambda q: q.a); full, at = [], 0.0
            for q in e.parts:
                if q.b - q.a < .05: continue
                q.a = max(q.a, at)
                if q.a - at > .004: full.append(O(a=at, b=q.a, glass=False, f=None, off=0))
                else: q.a = at
                full.append(q); at = q.b
            if e.R.L - at > .004: full.append(O(a=at, b=e.R.L, glass=False, f=None, off=0))
            elif full: full[-1].b = e.R.L
            e.parts = full
        n = len(s.E)
        for i, e in enumerate(s.E):                                      # a solid wall goes through to its outer corner, the glazing beside it stops at its flank
            for end, o in ((0, s.E[i - 1]), (1, s.E[(i + 1) % n])):
                q, w = (e.parts[0], o.parts[-1]) if end == 0 else (e.parts[-1], o.parts[0]); A, B = (o.R, e.R) if end == 0 else (e.R, o.R); turn = A.t[0] * B.t[1] - A.t[1] * B.t[0]
                if not q.glass or w.glass or turn < .2: continue
                t = s.depth(o.R, (max(w.a, o.R.L - 1.2) + o.R.L) / 2 if end == 0 else min(w.b, 1.2) / 2) or .3; t = t / turn
                if q.b - q.a > t + .4:
                    if end == 0: e.parts.insert(0, O(a=0.0, b=q.a + t, glass=False, f=None, off=0)); q.a += t
                    else: e.parts.append(O(a=q.b - t, b=q.b, glass=False, f=None, off=0)); q.b -= t
        for e in s.E:
            out = []
            for q in e.parts:
                if not q.glass: q.win, q.door = s.holes(e, q)
                if out and not q.glass and not out[-1].glass: out[-1].b = q.b; out[-1].win += q.win; out[-1].door += q.door
                else: out.append(q)
            e.parts = out
            for q in out:
                q.e, q.end = e, [None, None]; m = (q.a + q.b) / 2
                if q.glass: s.glazing(e, q, s.depth(e.R, m) or q.f["depth"])
                else: q.t = s.depth(e.R, m) or (q.f or {}).get("depth") or .30

    def holes(s, e, q):
        f = q.f; W, D = [], []
        for w in (f or {}).get("windows", []):
            a, b = w["s0"] + q.off, w["s1"] + q.off
            if b - a < .2 or w["head"] - w["sill"] < .2: problem(f"{s.name}: window {w} left out"); continue
            W.append({**w, "s0": max(a, q.a + .06), "s1": min(b, q.b - .06), "head": min(w["head"], s.h - .12), "glass": (f.get("profile") or {}).get("glass")})
        for d in (f or {}).get("doors", []): c = e.R.s_of(d["c"]); D.append({**d, "s0": c - d["w"] / 2, "s1": c + d["w"] / 2, "h": min(d["h"], s.h - .3)})
        return W, D

    def glazing(s, e, q, D):
        """run of a glazed piece with its mullion lines, own section and doors"""
        f = q.f; st = [v + q.off - q.a for v in f["stations"]]; L = q.b - q.a; st = [v for v in st if .012 < v < L - .012]
        if len(st) < 2: st = module_lines(L, s.look.module)
        if st[0] > .75: st.insert(0, .03)
        if st[-1] < L - .75: st.append(L - .03)
        q.R = Run({"id": f.get("id", "run"), "a": list(e.R.xy(q.a)), "b": list(e.R.xy(q.b)), "stations": st, "profile": f.get("profile")}); q.sys = section(f, D, s.look); q.D = D; q.doors = []
        for d in f["doors"]:
            c = q.R.s_of(d["c"]); lv = swing(q.R, d); slide = d["kind"] in ("sliding", "revolving"); a, b = (c - d["w"] / 2 + .04, c + d["w"] / 2 - .04) if slide else (lv[0]["x0"] - .003, lv[-1]["x1"] + .003); q.doors.append({"s": c, "w": d["w"], "h": d["h"], "id": d.get("id"), "leaf": (a, b), "swing": lv, "slide": slide, "kind": d["kind"]})

    def corners(s):
        """what meets at the corners of the outline: end = (kind, piece beyond the corner)"""
        n = len(s.E); s.meets = []
        for i, e in enumerate(s.E):
            o = s.E[(i + 1) % n]; A, B = e.parts[-1], o.parts[0]; turn = e.R.t[0] * o.R.t[1] - e.R.t[1] * o.R.t[0]
            if abs(turn) < TURN and e.R.t @ o.R.t > 0: continue
            k = "mitre" if turn > 0 else "in"
            if A.glass == B.glass: A.end[1], B.end[0] = (k, B), (k, A); s.meets.append((k, A, B))

    # ---------------------------------------------------------------- building it
    def build(s):
        K, N = s.K, s.N; s.marks = s.heights()
        for e in s.E:
            for q in e.parts: safely(f"{s.name}: {'glazing' if q.glass else 'wall'} e{e.i} at {q.a:.1f} m", s.glass if q.glass else s.solid, e, q, other=lambda e=e, q=q: s.blank(e, q))
        for k, A, B in s.meets:
            if A.glass: safely(f"{s.name}: glazed corner", s.glass_corner, k, A, B)
        for f in (s.rooms, s.lids, s.base): safely(f"{s.name}: {f.__name__}", f)
        for i, r in enumerate(s.bal):
            rails = [w for w in s.P["walls"] if w["kind"] == "parapet" and Polygon(r["poly"]).buffer(.12).contains(LineString([w["a"], w["b"]]))]
            safely(f"{s.name}: balcony {r.get('id')}", lambda k: balcony(K, r["poly"], s.out, N, s.look, rails, k, spare=s.spare), f"balcony{i + 1}")
        for i, g in enumerate(s.lies): safely(f"{s.name}: terrace {i + 1}", lambda g, k: balcony(K, list(g.exterior.coords)[:-1], s.out, N, s.look, (), k, thick=.10, roof=True), g, f"terrace{i + 1}")
        for g in s.over: safely(f"{s.name}: soffit", s.overhang, g)
        safely(f"{s.name}: coarse model for the light", s.proxy); return K

    def blank(s, e, q):
        """plain wall with cladding where nothing else could be built"""
        q.win, q.door, q.holes, q.t = [], [], [], getattr(q, "t", None) or getattr(q, "D", None) or .3; ends = tuple(("mitre", v[1].e.R) if v and v[0] == "mitre" and not q.glass else None for v in q.end); q.glass = False
        cladding(s.K.part(s.N["walls"]), e.R, q.a, q.b, s.marks, [], s.look, ends, key=s.name)

    def jambs_of(s, q):
        """edges of the openings of a solid piece: the upright joints of the cladding run through them (ribbon windows count as one)"""
        out, g = [], None
        for w in sorted(q.win, key=lambda w: w["s0"]):
            if s.look.main == "bands" and g and abs(g["sill"] - w["sill"]) + abs(g["head"] - w["head"]) < .02 and w["s0"] - g["s1"] < 3.2: out[-1] = w["s1"]
            else: out += [w["s0"], w["s1"]]
            g = w
        return out + [v for d in q.door for v in (d["s0"], d["s1"])]

    def heights(s):
        """sill and head of the windows that make most of the picture: the joints of the cladding run through them, all around the building"""
        c = {}
        for e in s.E:
            for q in e.parts:
                for w in ([] if q.glass else q.win): k = (round(w["sill"], 2), round(w["head"], 2)); c[k] = c.get(k, 0) + (w["s1"] - w["s0"]) * (w["head"] - w["sill"])
        k = max(c, key=lambda k: (c[k], k)) if c else (s.look.sill, s.look.head); return courses(0.0, s.h, [v for v in k if .1 < v < s.h - .1], s.look.row)

    def covered(s, R):
        """is there a storey over the pavement in front of this wall? Then the wall ends at the soffit"""
        m = R.xy(R.L / 2, -.3); return any(g.buffer(.05).contains(Point(*m)) for g in s.over)

    def glass(s, e, q):
        K, N, look, R, S = s.K, s.N, s.look, q.R, q.sys; h, c = s.h, s.ceil; ends = tuple("corner" if v else "wall" for v in q.end); hid = s.covered(R)
        kw = dict(nodes=N, frame_mat=look.fm, in_mat=look.infm, neck_mat=look.neck, door_fn=glazed_door); nf = [R.st[0]] * bool(q.end[0]) + [R.st[-1]] * bool(q.end[1])
        room = inside(R, q.end[0] and q.end[0][1].R, q.end[1] and q.end[1][1].R, q.D, q.end[0] and q.end[0][1].D, q.end[1] and q.end[1][1].D); top = (c + .001, h - .009)
        span = "spandrel" if look.spandrel else "screen"; upper = [] if hid else [(c, h, span, "seal", "stack")]
        if not s.ground:
            zt = max([d["h"] for d in q.doors] or [0]); rows = [(0.0, c, "vision", "stack", "seal" if upper else "head"), *upper]
            if q.doors: R.st = s.jambs(R.st, q.doors)
            curtain(K, R, S, rows, ends, q.doors, (), top, no_fin=nf, room=room, **kw); return
        zt = round(max([d["h"] for d in q.doors + s.all_doors()] or [2.4]) + .075, 3); low = Run({**R.f, "stations": s.jambs(R.st, q.doors)}); q.low, q.zt = low, zt
        curtain(K, low, S, [(0.0, zt, "retail", "foot", "none")], ends, q.doors, (), None, no_fin=[low.st[0]] * bool(q.end[0]) + [low.st[-1]] * bool(q.end[1]), room=room, **kw)
        rows = [(zt, c, "retail", "cap", "seal" if upper else "head"), *upper]; curtain(K, R, S, rows, ends, (), (), top, no_fin=nf, room=room, **kw)

    def all_doors(s): return [d for e in s.E for q in e.parts if q.glass for d in q.doors]

    def jambs(s, st, doors):
        """mullion lines with a bay for every door: lines inside a door give way to its two jambs"""
        out = list(st)
        for d in doors: a, b = d["leaf"][0] - .045, d["leaf"][1] + .045; out = [v for v in out if not a - .28 < v < b + .28 or v in (st[0], st[-1])]; out = [v for v in out if not a - .04 < v < b + .04] + [a, b]
        return sorted(out)

    def glass_corner(s, k, A, B):
        K, N, look, h = s.K, s.N, s.look, s.h; bot = not s.ground; hid = s.covered(A.R) and s.covered(B.R); top = s.ceil if hid else h
        if k == "mitre": corner(K, A.R, B.R, A.sys, B.sys, A.R.st[-1], B.R.st[0], 0.0, top, N, mat=look.fm, in_mat=look.infm, stack=(bot, not hid), inner=(0.0, s.ceil + .004)); return
        w = .057; a, b = A.R, B.R; r = [a.xy(a.L - w, 0), meet(a, 0, b, 0), b.xy(w, 0), b.xy(w, B.D), meet(a, A.D, b, B.D), a.xy(a.L - w, A.D)]
        vbar(K.part(N["frames"]), WORLD, [tuple(map(float, v)) for v in r], JOINT if bot else 0.0, top - JOINT, look.fm)

    def solid(s, e, q):
        K, N, look, R = s.K, s.N, s.look, e.R; h = s.h; p = K.part(N["walls"]); holes = []; groups = []
        ends = tuple((v[0], v[1].e.R) if v else None for v in q.end)
        for w in sorted(q.win, key=lambda w: w["s0"]):                   # ribbon windows: neighbours of one height are joined by dark panels
            g = groups[-1] if groups else None
            if look.main == "bands" and g and abs(g[-1]["sill"] - w["sill"]) + abs(g[-1]["head"] - w["head"]) < .02 and w["s0"] - g[-1]["s1"] < 3.2: g.append(w)
            else: groups.append([w])
        for g in groups:
            a, b, lo, hi = g[0]["s0"], g[-1]["s1"], g[0]["sill"], g[0]["head"]; holes.append((a, b, lo, hi)); one = len(g) == 1
            if not one: surround(K.part(N["frames"]), R, a, b, lo, hi, .15, look.fm)
            for i, w in enumerate(g):
                t = s.depth(R, (w["s0"] + w["s1"]) / 2) or q.t; window(K, R, w, N, (e.i, round(w["s0"], 2)), look, t, own=one)
                if i: band(K, R, g[i - 1]["s1"], w["s0"], lo, hi, N, look, t, (e.i, i))
        for d in q.door:
            holes.append((d["s0"], d["s1"], -1.0, d["h"])); t = s.depth(R, (d["s0"] + d["s1"]) / 2) or q.t; onto = any(g.buffer(.3).contains(Point(*R.xy((d["s0"] + d["s1"]) / 2, -.4))) for g in [*[Polygon(r["poly"]) for r in s.bal], *s.lies])
            if d["kind"] in ("sliding", "glass") or onto: slider(K, R, d["s0"], d["s1"], d["h"], N, (e.i, d.get("id")), look, t)
            else: steel_door(K, R, d["s0"], d["s1"], d["h"], d, N, look, t, vents=s.plant(R.xy((d["s0"] + d["s1"]) / 2, t + .4)))
        q.holes = holes; cladding(p, R, q.a, q.b, s.marks, holes, look, ends, key=s.name)
        for v, x, plus in ((q.end[0], q.a, False), (q.end[1], q.b, True)):
            if not v and not (x < .001 or x > R.L - .001): cross(p, R, x, look.e, .10, 0, h, look.clad, plus, ao(.8))

    def plant(s, p):
        """room behind a door that needs air: plant, waste, bicycles"""
        r = next((r for r in s.P["rooms"] if Polygon(r["poly"]).buffer(.05).contains(Point(*p))), None); return bool(r) and r["kind"] == "utility"

    def inside(s):
        """room side of the solid walls: [(line of the rooms, from, to, openings)]. One such line can lie behind several pieces of the outline that step back and forth by a few centimetres:
        every stretch belongs to the piece nearest to it. At corners that point into the building, and where the drawing rounds off a corner, the line has short stretches with no piece in
        front of them: wall as well, if there is wall on both sides"""
        W = []
        for a, b in (lambda r: zip(r, r[1:] + r[:1]))(ring_of(s.inner)):
            E = Run((a, b)); near = []
            for e in s.E:
                x0, x1 = max(0.0, E.s_of(e.R.a)), min(E.L, E.s_of(e.R.b)); d = e.R.d_of(E.xy((x0 + x1) / 2))
                if E.t @ e.R.t > .9995 and x1 - x0 > .01 and -.01 < d < .9: near += [(d, E.s_of(e.R.xy(q.a)), E.s_of(e.R.xy(q.b)), q) for q in e.parts]
            cuts = sorted({0.0, E.L, *(v for n in near for v in n[1:3] if .002 < v < E.L - .002)}); row = []
            for x0, x1 in zip(cuts[:-1], cuts[1:]):
                q = min((n for n in near if n[1] < (x0 + x1) / 2 < n[2]), key=lambda n: n[0], default=(0, 0, 0, None))[3]
                if row and row[-1][3] is q: row[-1][2] = x1
                else: row.append([E, x0, x1, q])
            W += row
        n = len(W); solid = lambda w: w[3] is not None and not w[3].glass; out = []; far = lambda i, step: next((W[(i + step * k) % n] for k in range(1, n) if W[(i + step * k) % n][3] is not None), None)
        for i, (E, x0, x1, q) in enumerate(W):
            if solid(W[i]): R = q.e.R; out.append((E, x0, x1, [(E.s_of(R.xy(h[0])), E.s_of(R.xy(h[1])), *h[2:]) for h in q.holes]))
            elif q is None and x1 - x0 < 1.2 and all(w and solid(w) for w in (far(i, -1), far(i, 1))): out.append((E, x0, x1, []))
        return out

    def rooms(s):
        """plaster on the room side of solid walls, up to the next slab. In a head house up to its own: what is above lies in the open, and one strip of the light map for both would let the daylight in under the ceiling"""
        for E, x0, x1, holes in s.inside(): face(s.K.part(s.N["walls"]), E, x0, x1, 0.0, s.h - (.30 if s.head else 0), 0.0, "plaster_white", holes, cuts=s.met(E))

    def met(s, E):
        """where inner walls end at this line of the rooms: both faces of each of them. The plaster is cut there: a piece of it that runs on behind a partition belongs to two rooms, and phones
        would draw the light of a dark one across the wall of its lit neighbour"""
        out = []
        for w in s.walls:
            a, b = np.array(w["a"], float), np.array(w["b"], float); L = float(np.hypot(*(b - a)))
            if L < 1e-6: continue
            u = (b - a) / L; k = E.d_of(a + u) - E.d_of(a)
            if abs(k) < .3 or not any(-.45 < E.d_of(q) < .35 for q in (a, b)): continue                # along the line, or it ends elsewhere
            c = E.s_of(a - u * (E.d_of(a) / k)); out += [c - w["t"] / 2 / abs(k), c + w["t"] / 2 / abs(k)]
        return out

    def solids(s):
        """plan area of the solid walls: ring between outline and rooms without the glazed pieces"""
        cut = [Polygon([q.R.xy(0, -.2), q.R.xy(q.R.L, -.2), q.R.xy(q.R.L, q.D + .03), q.R.xy(0, q.D + .03)]) for e in s.E for q in e.parts if q.glass]
        cut += [Polygon([v for v in (q.R.xy(q.R.L - .06, -.2), meet(q.R, -.2, o.R, -.2), o.R.xy(.06, -.2), o.R.xy(.06, o.D + .03), meet(q.R, q.D + .03, o.R, o.D + .03), q.R.xy(q.R.L - .06, q.D + .03))]).buffer(0) for k, q, o in s.meets if q.glass]
        return s.poly.buffer(-SURE - .001, join_style=2).difference(s.inner).difference(unary_union(cut) if cut else Polygon())

    def lids(s):
        """solid walls are closed at the top and at the bottom: no light passes from storey to storey"""
        p = s.K.part(s.N["walls"]); g = s.solids(); door = [Polygon([e.R.xy(d["s0"], -.1), e.R.xy(d["s1"], -.1), e.R.xy(d["s1"], 1), e.R.xy(d["s0"], 1)]) for e in s.E for q in e.parts if not q.glass for d in q.door]
        for q in polys_of(g, 2e-3): flat_poly(p, "concrete_light", q, s.h - .006, True)            # below the floor covering that the next storey lays into its door openings
        for q in polys_of(g.difference(unary_union(door)) if door else g, 2e-3): flat_poly(p, "concrete_light", q, .001, False)

    def base(s):
        """kerb below the shop windows, all along the glazed pieces and around their corners, interrupted at the doors"""
        if not s.ground: return
        F = s.K.part(s.N["frames"]); m = s.look.fm; todo = [q for e in s.E for q in e.parts if q.glass]
        def ring(S): return [(S.cap[1] + .001, -.03), (S.cap[1] + .001, .115), (-.026, .115), (-.030, .111), (-.030, -.03)]
        chains = []
        for q in todo:
            c = next((c for c in chains if c[-1].end[1] and c[-1].end[1][1] is q), None)
            if c: c.append(q)
            else: chains.append([q])
        if len(chains) > 1 and chains[-1][-1].end[1] and chains[-1][-1].end[1][1] is chains[0][0]: chains[0] = chains.pop() + chains[0]
        for c in chains:
            piece = [c[0].R.xy(.002)]
            for i, q in enumerate(c):
                for d in sorted(q.doors, key=lambda d: d["s"]): piece.append(q.R.xy(d["leaf"][0] - .045 - .029)); sweep(F, [tuple(map(float, v)) for v in piece], ring(q.sys), m); piece = [q.R.xy(d["leaf"][1] + .045 + .029)]
                piece.append(meet(q.R, 0, c[i + 1].R, 0) if i < len(c) - 1 else q.R.xy(q.R.L - .002))
            sweep(F, [tuple(map(float, v)) for v in piece], ring(c[-1].sys), m)
            for q in c: flat(F, q.R, 0.0, q.R.L, q.sys.cap[1], q.sys.glass, .109, "fac_gasket", True, ao(.6))

    def hung(s, g):
        """below what stands out of the storey above: free edges there, the longest of them, [(piece of the soffit, its lamps: rows along that edge, None where one would hang outside)]"""
        up = ccw(s.above["outline"]); b = [Run((a, c)) for a, c in zip(up, up[1:] + up[:1])]; r = ring_of(g); free = []
        for a, c in zip(r, r[1:] + r[:1]):
            e = Run((a, c))
            if e.L > .1 and any(abs(o.d_of(e.xy(e.L / 2))) < .03 and e.t @ o.t > .999 for o in b): free.append(e)
        front = max(free, key=lambda e: e.L) if free else None; G = g.buffer(.02, join_style=2).intersection(Polygon(up)).difference(s.poly.buffer(-.02, join_style=2)); q = (free and unary_union([Polygon([e.xy(-.1, -.5), e.xy(e.L + .1, -.5), e.xy(e.L + .1, .20), e.xy(-.1, .20)]) for e in free])) or Polygon()
        out = []
        for h in polys_of(G.difference(q), .05):
            w = h.buffer(-.45); rows = []
            if not w.is_empty and front:
                k = [front.s_of(v) for v in w.exterior.coords]; d = [front.d_of(v) for v in w.exterior.coords]; n = max(1, round((max(k) - min(k)) / 1.5)); m = max(1, round((max(d) - min(d)) / 1.6)); rows = [[tuple(map(float, front.xy(min(k) + (max(k) - min(k)) * (i + .5) / n, min(d) + (max(d) - min(d)) * (j + .5) / m))) for i in range(n)] for j in range(m)]
            out.append((h, [[v if h.buffer(-.2).contains(Point(*v)) else None for v in w] for w in rows]))
        return free, front, out

    def overhang(s, g):
        """where the storey above stands out: soffit with lamps at the height of the ceiling inside, closing band in front of it"""
        K, N, look = s.K, s.N, s.look; z = s.ceil; T = K.part(N["trim"]); free, front, body = s.hung(g)
        for h, rows in body: soffit(K, h, z, N, "fac_soffit", tuple(front.t) if front else (1.0, 0.0), 1.35, without([v for w in rows for v in w if v], s.spare))
        for e in free:                                                   # band: panels in the colour of the frames, drip edge below, on the line of the mullions
            n = max(1, round(e.L / 1.35)); cuts = [e.L * i / n for i in range(n + 1)]
            for a, c in zip(cuts[:-1], cuts[1:]): hbar(T, e, a + .003, c - .003, [(0.0, z - .004), (0.0, s.h - .006), (.004, s.h - .002), (.030, s.h - .002), (.030, z + .030), (.205, z + .030), (.205, z - .008), (.004, z - .008)], look.fm)
            hbar(T, e, .001, e.L - .001, [(.032, z + .032), (.032, s.h - .003), (.19, s.h - .003), (.19, z + .032)], "fac_joint", True, True)

    # ---------------------------------------------------------------- coarse stand-in for the ray tracer
    def proxy(s):
        K, N, look, h = s.K, s.N, s.look, s.h; p = K.part(N["proxy"], rt="proxy")
        for e in s.E:
            for q in e.parts:
                if q.glass:
                    R, S = q.R, q.sys; hid = s.covered(R); top = s.ceil if hid else h; P = [q for q, _ in posts(R, ("corner" if q.end[0] else "wall", "corner" if q.end[1] else "wall"))[0]]; g = "glass_retail" if s.ground else "glass_facade"
                    for a, b in zip(P[:-1], P[1:]):
                        pane(p, R, a, b, 0, s.ceil, S.glass, g, 2 if s.ground else 0, ("px",))
                        if not hid: pane(p, R, a, b, s.ceil, h, S.glass, "glass_spandrel" if look.spandrel else "glass_facade", 1, ("px", 1)); rect(p, R, a, b, s.ceil, h, S.frame[1] - .01, "spandrel_navy" if look.spandrel else "fac_screen_back")
                    for v in P: a, b = max(0, v - .027), min(R.L, v + .027); rect(p, R, a, b, 0, top, S.cap[0], look.fm); cross(p, R, a, S.cap[0], S.glass, 0, top, look.neck, False); cross(p, R, b, S.cap[0], S.glass, 0, top, look.neck, True)
                    rect(p, R, 0, R.L, s.ceil, h, q.D, "panel_white", False); continue
                face(p, e.R, q.a, q.b, 0, h, 0.0, look.clad, q.holes, True)
                for w in q.win: pane(p, e.R, w["s0"], w["s1"], w["sill"], w["head"], .18, "glass_facade", 0, ("px",)); loop(p, e.R, w["s0"], w["s1"], w["sill"], w["head"], [(0, 0), (0, .18)], look.fm)
                for d in q.door: rect(p, e.R, d["s0"], d["s1"], 0, d["h"], .12, look.steel); loop(p, e.R, d["s0"], d["s1"], 0, d["h"], [(0, 0), (0, .12)], look.fm, sides="rtl")
        for E, x0, x1, holes in s.inside(): face(p, E, x0, x1, 0, h, 0.0, "plaster_white", holes)
        for r in s.bal: p.prism(r["poly"], -.22, -.02, look.trim, "deck_porcelain", "fac_panel")
        for g in s.lies: p.prism(list(g.exterior.coords)[:-1], -.12, -.02, look.trim, "deck_porcelain", "fac_panel")
        for g in s.over: flat_poly(p, "fac_soffit", g, s.ceil, False)


def storey(P, *a):
    """a storey whose façade runs make no sense gets plain walls all around, and a note"""
    try: return Storey(P, *a)
    except Exception as e: problem(f"{a[2]}: façade runs left out, plain walls instead, {e.__class__.__name__}: {e}"); return Storey({**P, "facade": []}, *a)


def face(p, R, s0, s1, z0, z1, d, mat, holes, out=False, color=None, cuts=()):
    """plain wall face with openings on one common grid, so there are no T-junctions. cuts: further places along it where one piece ends and the next begins"""
    if s1 - s0 < .004: return
    S = {round(v, 5) for v in (s0, s1, *[v for h in holes for v in h[:2]]) if s0 <= v <= s1}
    for v in sorted(cuts):
        if s0 < v < s1 and all(abs(v - q) > .004 for q in S): S.add(round(v, 5))
    S = sorted(S); Z = sorted({round(v, 5) for v in (z0, z1, *[v for h in holes for v in h[2:]]) if z0 <= v <= z1})
    for a, b in zip(S[:-1], S[1:]):
        for lo, hi in zip(Z[:-1], Z[1:]):
            if not any(h[0] < (a + b) / 2 < h[1] and h[2] < (lo + hi) / 2 < h[3] for h in holes): rect(p, R, a, b, lo, hi, d, mat, out, color)


def module_lines(L, want):
    from plans import module
    return module(L, want)


def below(l):
    """plan of the storey that an office storey stands on"""
    L = levels(); i = L.index(next(q for q in L if q["id"] == l["id"])); return load_level(L[i - 1]["plan"]) if i and l["role"] == "office" and L[i - 1]["role"] != "basement" else None


def lying(r, B):
    """does a drawn balcony or terrace lie on the roof of the storey below (plan B)?"""
    g = Polygon(r["poly"]).buffer(0); return g.intersection(Polygon(B["outline"]).buffer(0)).area > .7 * g.area


def terraces(P, B):
    """what this storey leaves open of the one below, because it stands back: polygons of more than 1 m2, without strips narrower than 30 cm. A terrace drawn there is the same place and has its edge from here, exact; a balcony that hangs in the air covers its own part"""
    own = unary_union([Polygon(P["outline"]).buffer(0), *[Polygon(r["poly"]).buffer(.02, join_style=2) for r in P["rooms"] if r["kind"].startswith("balcony") and not lying(r, B)]])
    g = Polygon(B["outline"]).buffer(0).difference(own); g = g.buffer(-.15, join_style=2).buffer(.15, join_style=2).intersection(g); return [Polygon(q.exterior) for q in polys_of(g.simplify(.005), 1.0)]


def above(l):
    """plan of the storey that stands on this one"""
    from rooftop import roof
    L = levels(); i = L.index(next(q for q in L if q["id"] == l["id"])); return None if i + 1 == len(L) else roof()[0] if L[i + 1]["role"] == "roof" else load_level(L[i + 1]["plan"])


def heads(name, look):
    """outer walls of the head houses on the roof, with their caps"""
    from rooftop import height, houses, roof
    P, l, _ = roof(); K = Kit(); s = None
    for h in houses(P, height(l)):
        if len(h["inner"]) < 3:                                          # a wall that stands alone: the drawing was not read to the end there
            m = Polygon(h["outline"]).centroid; problem(f"{name}: the wall on the roof at [{m.x:.1f}, {m.y:.1f}] closes no room: a plain block"); K.part(f"facade_{name}/walls").prism(h["outline"], -.02, h["h"], look.clad, look.clad); continue
        s = storey(h, h["h"], h["h"] - .35, name, look, None, False, K); s.head = True; s.build(); coping(K.part(s.N["trim"]), Trail(s.out, True), h["h"], .20, look.fm)
    return s, K


def planned(name, L, look):
    """what is to be built on the storeys L, which share one façade"""
    l = L[0]; P = load_level(l["plan"]); under = l["role"] == "basement"; h = float(l["h"]) - (float(read("data/levels.json")["slab"]) - .05 if under else 0); B = below(l)          # the walls of a basement end in the slab above it: it may go on below a yard, and the ground there lies lower than the ground floor
    if B and len(L) > 1 and terraces(P, B): problem(f"{name}: {l['id']} stands back from the storey below and shares its façade with others: give it a name of its own in levels.json, no terrace was built"); B = None
    return storey(P, h, ceiling(l["id"]), name, look, None if under else above(L[-1]), l["role"] == "ground", None, B)


def make(name, out=None):
    F = facades(); L = F[name]; look = Look()
    if L[0]["role"] == "roof": s, K = heads(name, look)
    else:
        s = planned(name, L, look); s.walls = [w for plan in sorted({l["plan"] for l in L}) for w in load_level(plan).get("walls") or []]
        if s.bal or s.over: from decks import spare; s.spare = spare(name) if L[0]["role"] == "office" else ()
        K = s.build()
    f = Path(out) if out else ROOT / f"assets/geo/bld_facade_{name}.glb"; f.parent.mkdir(parents=True, exist_ok=True)
    if not any(p.tri_count() for p in K.parts.values()):                 # a roof without head houses: a file without a mesh stops the packer
        from rooftop import roof
        flat_poly(K.part(f"facade_{name}/walls"), "fac_joint", Polygon(roof()[0]["outline"]).representative_point().buffer(.005, cap_style=3), -.2, True)
    note = saved(K, f); vis = {n.split("/")[1]: p.tri_count() for n, p in K.parts.items()}; print(f"{f.name}: {sum(v for k, v in vis.items() if k != 'proxy')} triangles {vis}, storeys {' '.join(q['id'] for q in L)}, {f.stat().st_size / 1e6:.2f} MB" + (f", not in the library: {look.asked}" if look.asked else "") + note); return s


if __name__ == "__main__":
    names = [a for a in sys.argv[1:] if not a.startswith("-")] or list(facades())
    for n in names: make(n)
