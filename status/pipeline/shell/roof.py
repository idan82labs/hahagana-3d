#!/usr/bin/env python3
"""bld_<roof plan>.glb, absolute heights: roof surfaces, upstands, terrace, head houses from inside and above, plant, solar panels, by rules from the roof plan (rooftop.py; drawn by rule if the drawings have none).

Also writes data/instances/bld_<roof>.json and data/lights/<roof>.json, heights above the roof level. The walls of the head houses stand in bld_facade_<name>.glb, the parapet in bld_exterior.glb.
    python3 status/pipeline/shell/roof.py [--quiet]"""
import os, random, time
from types import SimpleNamespace as O
import rooftop as rt
L_ = rt.tops()[1]
if not rt.OWN: os.environ["SHOWCASE_LEVEL"] = L_["id"]              # ceiling height of the scripts for interiors: one storey per process
from facade import *  # noqa: E402
from facade_lib import PROBLEMS  # noqa: E402
from roof_fit import Fit  # noqa: E402
from roof_parts import G, mitre  # noqa: E402
from rooftop import compass, height, houses, mit, open_air, poly, polys, ring, roof, solid, tops  # noqa: E402

GRAVEL, PAVE, DECK = -.050, -.020, 0.0                                   # top of the surfaces below the roof level (thresholds of the doors lie at 0)
UP = .20                                                                 # height of the upstand
unit = lambda v: np.asarray(v, float) / max(1e-12, float(np.linalg.norm(v)))


def frame(q):
    """local frame of a rectangle in plan: centre, unit vector of the long side, length, width"""
    r = ring(Polygon(q).minimum_rotated_rectangle); e = [np.subtract(b, a) for a, b in zip(r, r[1:] + r[:1])]; i = 0 if np.linalg.norm(e[0]) >= np.linalg.norm(e[1]) else 1; return np.mean(r, 0), unit(e[i]), float(np.linalg.norm(e[i])), float(np.linalg.norm(e[1 - i]))


def join(K, src, at=(0, 0, 0), turn=0.0, name=lambda n: n):
    """puts the parts of a kit into another one, turned about z and moved"""
    c, s = math.cos(turn), math.sin(turn); M = np.array([[c, -s, 0], [s, c, 0], [0, 0, 1]]); at = np.asarray(at, float)
    for n, p in src.parts.items():
        q = K.part(name(n), **p.extras)
        for m, b in p.b.items():
            t = q.b[m]
            for P, N, U, C, W, V, I in zip(b["p"], b["n"], b["uv"], b["c"], b["o"], b["pane"], b["i"]): pass
            k = 0
            for P in b["p"]: t["p"].append(P @ M.T + at); k += len(P)
            for key in ("uv", "c", "o", "pane"): t[key] += b[key]
            for N in b["n"]: t["n"].append(N @ M.T)
            for I in b["i"]: t["i"].append(I + t["k"])
            t["k"] += k


def pavers(p, g, size, a, z, rnd_, mat="deck_porcelain", org=(0, 0), bond=0.0, tex=(1.2, .6)):
    """slabs of real size over a shape: every one shows one of the eight slabs of the texture, in its own shade"""
    W, H = size; c, s = math.cos(a), math.sin(a); R = lambda x, y: (org[0] + x * c - y * s, org[1] + x * s + y * c); inv = lambda q: ((q[0] - org[0]) * c + (q[1] - org[1]) * s, -(q[0] - org[0]) * s + (q[1] - org[1]) * c); n = 0
    from shapely.affinity import affine_transform
    from shapely.prepared import prep
    L = affine_transform(g, [c, s, -s, c, -org[0] * c - org[1] * s, org[0] * s - org[1] * c]); x0, y0, x1, y1 = L.bounds; F = prep(L)
    def joined(v, j, o):
        """with the corners of the rows beside it on its long sides: where a corner meets the middle of an edge, light shines through in single points"""
        out = []
        for a, b in zip(v, v[1:] + v[:1]):
            out.append(a)
            if abs(a[1] - b[1]) < 1e-9 and min(abs(a[1] - j * H), abs(a[1] - (j + 1) * H)) < 1e-9: lo, hi = sorted((a[0], b[0])); out += sorted([(x, a[1]) for m in range(math.floor((lo - o) / W), math.ceil((hi - o) / W) + 1) for x in [m * W + o] if lo + 1e-4 < x < hi - 1e-4], reverse=a[0] > b[0])
        return out
    for j in range(math.floor(y0 / H), math.ceil(y1 / H)):
        o = (j % 2) * bond * W
        for i in range(math.floor((x0 - o) / W), math.ceil((x1 - o) / W)):
            q = box(i * W + o, j * H, (i + 1) * W + o, (j + 1) * H)
            if not F.intersects(q): continue
            r = rnd_.randrange(4); u0, v0 = tex[0] * rnd_.randrange(2) + (rnd_.randrange(2) * tex[0] / 2 if W <= tex[0] / 2 + .01 else 0), tex[1] * r; t = 1 - .16 * rnd_.random() ** 1.3; w = rnd_.uniform(-.015, .015); col = (min(1, t * (1 + w)), t, min(1, t * (1 - w)), 1.0)
            for k in ([q] if F.contains(q) else polys(L.intersection(q), 1e-4)):
                v, tri = triangulate(joined(ring(k), j, (j + 1) % 2 * bond * W), [ring(Polygon(h))[::-1] for h in k.interiors]); p.tris(mat, [(*R(x, y), z) for x, y in v], [(u0 + x - i * W - o, v0 + y - j * H) for x, y in v], tri, np.tile((0, 0, 1.0), (len(v), 1)), col); n += 1
    return n


class Roof:
    def __init__(s):
        s.P, s.l, s.z0 = roof(); s.id = s.l["id"]; s.look = Look(); s.g = G(s.z0, 5, s.id); s.K = s.g.K; s.N = {k: f"{s.id}/{k}" for k in (*PARTS, "equipment")}; s.items, s.lamps, s.notes = [], [], []; s.rnd = random.Random(5); s.H = houses(s.P, height(s.l)); s.top = load_level(tops()[0]["plan"]); s.mats = LIB
        P = s.P; s.out = Polygon(P["outline"]).buffer(0); W = [w for w in P["walls"] if w["kind"] == "parapet" and not w.get("glass") and not w.get("screen")]; par = unary_union([solid(w) for w in W]) if W else s.out.difference(mit(s.out, -.2)); s.house = unary_union([h["poly"] for h in s.H]) if s.H else Polygon()
        s.free = mit(mit(s.out.difference(unary_union([par, s.house])), -.06), .06).intersection(s.out); s.free = unary_union([q for q in polys(s.free, 1.0)]); R = [r for r in P["rooms"] if open_air(r)]; s.turn = compass_free(s.out)
        s.terr = unary_union([poly(r) for r in R if r["kind"] == "terrace"]).intersection(s.free); s.plant = unary_union([poly(r) for r in R if s.is_plant(r)]).intersection(s.free).difference(s.terr); s.screens = [w for w in P["walls"] if w.get("screen")]; s.rails = [w for w in P["walls"] if w.get("glass") and w["kind"] == "parapet"]
        S = P.get("structures") or []; s.tech = [q for q in S if q["kind"] in ("tech", "tank")]; s.pv = [q for q in S if q["kind"] == "pv"]; s.walk = [q for q in S if q["kind"] == "walkway"]; s.busy = [Polygon(q["poly"]) if q.get("poly") else Point(q["c"]).buffer(q["r"]) if q.get("c") else LineString(q["path"]).buffer(q["w"] / 2) for q in S if q.get("poly") or q.get("c") or q.get("path")]
        s.doors = [(e.xy((d["s0"] + d["s1"]) / 2), e, d) for h in s.H for f in h["facade"] for d in f["doors"] for e in [Run(f)]]

    def is_plant(s, r):
        w = (r.get("name_en") or "") + (r.get("name_he") or ""); g = mit(poly(r), .3); return r["kind"] != "terrace" and not r.get("rest") and "ravel" not in w and "חצץ" not in w and (any(k in w for k in ("lant", "echn", "מערכות", "טכני")) or any(q["kind"] in ("tech", "tank") and g.contains(Point(np.mean(q["poly"], 0) if q.get("poly") else q["c"])) for q in s.P.get("structures") or []))

    # ---------------------------------------------------------------- floor
    def surfaces(s):
        g, F = s.g, s.g.part("floor"); a = s.turn; edge = .50; holes = [Polygon(h) for h in s.P["slab"].get("holes") or []]; under = Polygon(s.top["inner"]).buffer(.002, join_style=2).difference(unary_union(holes) if holes else Polygon()); S = g.part("slab"); SL = float(read("data/levels.json")["slab"])
        g.flat(S, "concrete_light", under, -SL, False)
        for h in holes:                                           # the thickness of the slab around the stairs, plastered as on the storeys; at an outer wall just behind the plaster of the storey below
            st = any(Polygon(d["poly"]).buffer(.1).contains(h.centroid) for d in s.P["stairs"] if d.get("poly")); r = ring(unary_union([h, h.buffer(.002, join_style=2).difference(Polygon(s.top["inner"]))]))
            S.sides("plaster_white" if st else "concrete_light", r[::-1], s.z0 - SL, s.z0 - (0 if st else .012))
        rest = s.free.difference(unary_union([s.terr, s.plant])); cover = ((building().get("style") or {}).get("roof") or {}).get("cover") or "gravel"
        if cover == "gravel":
            pad = unary_union([Polygon([e.xy(q - .75, -1.3), e.xy(q + .75, -1.3), e.xy(q + .75, .05), e.xy(q - .75, .05)]) for _, e, d in s.doors for q in [(d["s0"] + d["s1"]) / 2]] or [Polygon()]).intersection(rest); rim = rest.difference(mit(s.free, -edge)).difference(pad); bed = rest.difference(unary_union([rim, pad]))
            for q in polys(bed, .02): g.flat(F, "gravel", q, GRAVEL, True)
            for q in polys(rim, .02): s.slabs(F, q, PAVE, (.5, .5), a)
            for q in polys(pad, .02): s.slabs(F, q, -.004, (.5, .5), a); s.skirt(F, q, GRAVEL - .01, -.004)
            for q in polys(rim, .02): s.skirt(F, q, GRAVEL - .01, PAVE, s.free)
        elif cover == "paving":
            for q in polys(rest, .02): s.slabs(F, q, PAVE, (.5, .5), a)
        else:
            for q in polys(rest, .02): g.flat(F, "roof_membrane", q, PAVE - .02, True, a)
        for q in polys(s.plant, .02): s.slabs(F, q, PAVE, (.5, .5), a); s.skirt(F, q, GRAVEL - .01, PAVE, s.free)
        for q in polys(s.terr, .02): e = max(zip(ring(q), ring(q)[1:] + ring(q)[:1]), key=lambda e: math.dist(*e)); s.n_slabs = pavers(F, q, (1.2, .6), math.atan2(e[1][1] - e[0][1], e[1][0] - e[0][0]), s.z0 + DECK, s.rnd, org=e[0], bond=.5); s.skirt(F, q, GRAVEL - .01, DECK, s.free)

    def slabs(s, p, q, z, size, a):
        """concrete slabs laid loose, 6 mm apart: the bed shows between them"""
        o = ring(q)[0]; c, n = math.cos(a), math.sin(a); W, H = size; R = lambda x, y: (o[0] + x * c - y * n, o[1] + x * n + y * c); L = [((v[0] - o[0]) * c + (v[1] - o[1]) * n, -(v[0] - o[0]) * n + (v[1] - o[1]) * c) for v in q.exterior.coords]; x0, y0, x1, y1 = min(v[0] for v in L), min(v[1] for v in L), max(v[0] for v in L), max(v[1] for v in L)
        s.g.flat(p, "fac_joint", q, z - .006, True)
        for i in range(math.floor(x0 / W + 1e-6), math.ceil(x1 / W - 1e-6)):
            for j in range(math.floor(y0 / H + 1e-6), math.ceil(y1 / H - 1e-6)):
                k = Polygon([R(i * W + .003, j * H + .003), R((i + 1) * W - .003, j * H + .003), R((i + 1) * W - .003, (j + 1) * H - .003), R(i * W + .003, (j + 1) * H - .003)]).intersection(q)
                for v in polys(k, .002): t = .80 + .16 * s.rnd.random(); s.g.flat(p, "concrete_light", v, z, True, a, (s.rnd.uniform(0, 3), s.rnd.uniform(0, 3)), (t, t * .985, t * .96, 1.0))

    def skirt(s, p, q, lo, hi, within=None):
        """visible edge of a surface that lies higher than its neighbour; not along the upstands"""
        for r in [ring(q)] + [ring(Polygon(h))[::-1] for h in q.interiors]:
            for a, b in zip(r, r[1:] + r[:1]):
                if math.dist(a, b) > .01 and (within is None or within.boundary.distance(Point(np.add(a, b) / 2)) > .02): p.sides("alu_silver", [a, b], s.z0 + lo, s.z0 + hi, closed=False)

    def upstands(s):
        """membrane turned up at every wall, with a cant and a clamping strip; open at the doors"""
        W, T = s.g.part("walls"), s.g.part("trim"); z = s.z0
        for q in polys(s.free, 1.0):
            for r in [ring(q)] + [ring(Polygon(h))[::-1] for h in q.interiors]:
                n = len(r); E = [Run((r[i], r[(i + 1) % n])) for i in range(n)]; cut = []
                for c, _, d in s.doors:
                    for i, e in enumerate(E):
                        if -.05 < e.s_of(c) < e.L + .05 and abs(e.d_of(c)) < .06: cut.append((i, e.s_of(c) - d["w"] / 2 - .05, e.s_of(c) + d["w"] / 2 + .05))
                prof = [(.0, GRAVEL - .02 + z), (.0, UP + z), (.010, UP + z), (.013, UP - .004 + z), (.013, GRAVEL + .075 + z), (.060, GRAVEL + .004 + z), (.060, GRAVEL - .02 + z)]; bar = [(.0, UP - .045 + z), (.017, UP - .045 + z), (.017, UP + .006 + z), (.0, UP + .012 + z)]; back = lambda a, b: a[0] == b[0] == 0.0 or a[1] == b[1] == GRAVEL - .02 + z
                if not cut: chains = [(Trail(r, True), True)]
                else:
                    cut.sort(); chains = []
                    for k, (i, _, x1) in enumerate(cut):
                        j, x0, _ = cut[(k + 1) % len(cut)]; pts = [E[i].xy(x1)]; m = i
                        while m != j or (m == i and x0 < x1 and len(pts) == 1): m = (m + 1) % n; pts.append(np.array(r[m]))
                        pts.append(E[j].xy(x0)); pts = [pts[0]] + [b for a, b in zip(pts[:-1], pts[1:]) if math.dist(a, b) > .01]; chains.append((Trail(pts), False))
                for t, closed in chains: sweep(W, t, prof, "roof_membrane", skip=[back]); sweep(T, t, bar, "alu_silver", skip=[lambda a, b: a[0] == b[0] == 0.0])

    # ---------------------------------------------------------------- head houses
    def tops_(s):
        g, F, W, T, E = s.g, s.g.part("floor"), s.g.part("walls"), s.g.part("trim"), s.g.part("equipment")
        for h in s.H:
            z = h["h"] - .22; Q = polys(mit(h["poly"], -.2), .05)
            for q in Q: g.flat(F, "roof_membrane", q, z, True, s.turn); W.sides("fac_panel", ring(q)[::-1], s.z0 + z - .02, s.z0 + h["h"] - .02)
            for q in polys(mit(h["poly"], -.1), .05): g.flat(g.part("slab"), "concrete_light", q, h["h"] - .35, False)
            if not Q: continue
            q = max(Q, key=lambda q: q.area); fan = [poly(r).centroid for r in h["rooms"] if r["kind"] == "shaft"] or [mit(q, -.6).representative_point() if not mit(q, -.6).is_empty else q.centroid]
            for c in fan[:3]: s.fan(E, (c.x, c.y), z)

    def fan(s, E, c, z, r=.26):
        """mushroom extract fan on its base"""
        g = s.g; g.box(E, (*c, z), (2 * r + .16, 2 * r + .16, .24), "steel_galv", math.degrees(s.turn), .006); g.lathe(E, c, [(r * .8, z + .235), (r * .8, z + .34), (r * 1.15, z + .36), (r * 1.2, z + .44), (r * .9, z + .56), (r * .4, z + .62), (0, z + .63)], "alu_silver", 18)

    def inside(s):
        """walls, floors, doors and lamps inside the head houses, made by the scripts for the storeys; the stairs that arrive here belong to the storey below"""
        import interior, interior_plan as ip
        old = ip.pt.load_level; ip.LV.setdefault(s.id, s.l)
        for k, h in enumerate(s.H):
            inn = Polygon(h["inner"]); mine = lambda q: Polygon(q).intersection(inn).area > .5 * Polygon(q).area      # an opening may reach a few centimetres under a wall
            P = {**s.P, "outline": h["outline"], "inner": h["inner"], "walls": [w for w in h["walls"] if w["kind"] != "parapet"], "rooms": h["rooms"], "doors": [d for d in s.P["doors"] if inn.buffer(-.02).contains(Point(d["c"]))], "facade": [], "stairs": [], "elevators": [e for e in s.P["elevators"] if e.get("shaft") and mine(e["shaft"])], "fixtures": [], "symbols": [], "structures": []}
            P["elevators"] = []; P["rooms"] = [*P["rooms"], *[{"id": e["id"], "kind": "shaft", "poly": e["shaft"]} for e in s.P["elevators"] if e.get("shaft") and mine(e["shaft"])]]
            P["slab"] = {"outer": h["outline"], "holes": [q for q in s.P["slab"].get("holes") or [] if mine(q)]}; ip.pt.load_level = lambda id, P=P: P
            try: L, B, F = interior.build(s.id)
            finally: ip.pt.load_level = old
            hole = unary_union([Polygon(q) for q in P["slab"]["holes"]])
            for r in h["rooms"]:                                  # a batten above the last landing: its stairs belong to the storey below, which lights only its own ceilings
                if r["kind"] != "stairs" or not any(poly(r).distance(Point(d["c"])) < .5 for d in s.P["doors"]): continue
                q = max(polys(mit(poly(r).difference(hole), -.2)) or [poly(r)], key=lambda q: q.area); x0, y0, x1, y1 = q.bounds; c = q.centroid if q.contains(q.centroid) else q.representative_point()
                F.lamp("lamp_linear_120", c.coords[0], 0 if x1 - x0 > y1 - y0 else 90, h["h"] - .35, 0, ref=r["id"])
            for d in F.lamps: s.lamps.append(d)
            for i in F.items: s.items.append(i)
            for p in L.problems:
                if "looks at no room" not in p and "is missing: only the shell" not in p: s.notes.append(p)
            for n in [n for n in B.k.parts if n.endswith("/slab")]: del B.k.parts[n]      # slab and edges of the holes: surfaces() has made them for the whole roof
            join(s.K, B.k, (0, 0, s.z0)); s.guards(h, P)

    def guards(s, h, P):
        """railing at the open sides of a stair hole: not along the walls, not where the last flight arrives"""
        g, T = s.g, s.g.part("stairs"); inn = Polygon(h["inner"]); last = [np.array(d["flights"][-1]["treads"][-1], float) for d in s.P["stairs"] if d.get("flights")]
        for q in P["slab"]["holes"]:
            if not any(Polygon(d["poly"]).buffer(.1).contains(Polygon(q).centroid) for d in s.P["stairs"] if d.get("poly")): continue
            r = ring(Polygon(q))
            for a, b in zip(r, r[1:] + r[:1]):
                e = Run((a, b)); m = e.xy(e.L / 2, -.15)
                if not inn.buffer(-.10).contains(Point(*m)): continue
                iv = [(0.0, e.L)]
                for t in last:
                    if max(abs(e.d_of(t[0])), abs(e.d_of(t[1]))) < .35: x0, x1 = sorted((e.s_of(t[0]), e.s_of(t[1]))); iv = [v for u0, u1 in iv for v in ((u0, min(u1, x0 - .02)), (max(u0, x1 + .02), u1)) if v[1] - v[0] > .15]
                for x0, x1 in iv:
                    n = max(1, round((x1 - x0) / 1.1)); st = [x0 + .04 + (x1 - x0 - .08) * i / n for i in range(n + 1)]
                    for x in st: g.box(T, (*e.xy(x, -.05), 0), (.036, .036, 1.0), s.look.steel, math.degrees(math.atan2(e.t[1], e.t[0])), .003)
                    g.beam(T, (*e.xy(x0, -.05), 1.02), (*e.xy(x1, -.05), 1.02), .05, .04, "handrail_steel", bevel=.006)
                    for z in (.22, .42, .62, .82): g.beam(T, (*e.xy(st[0], -.05), z), (*e.xy(st[-1], -.05), z), .012, .012, s.look.steel)

    # ---------------------------------------------------------------- railings and screens
    def balustrades(s):
        ends = lambda w: (tuple(np.round(w["a"], 2)), tuple(np.round(w["b"], 2))); todo = list(s.rails); c = s.terr.centroid if not s.terr.is_empty else s.free.centroid
        while todo:                                                      # pieces that touch become one line with mitred corners
            w = todo.pop(0); P = [np.array(w["a"], float), np.array(w["b"], float)]; go = True
            while go:
                go = False
                for v in list(todo):
                    a, b = np.array(v["a"], float), np.array(v["b"], float)
                    for x, y in ((a, b), (b, a)):
                        if math.dist(P[-1], x) < .12: P.append(y); todo.remove(v); go = True; break
                        if math.dist(P[0], x) < .12: P.insert(0, y); todo.remove(v); go = True; break
                    if go: break
            e = Run((P[0], P[1]))
            if e.d_of((c.x, c.y)) < 0: P = P[::-1]
            balustrade_path(s.K, [tuple(map(float, q)) for q in P], s.z0 + DECK + .002, float(w.get("h") or 1.1), s.N, pitch=1.5, rail=s.look.fm, key=f"roof{len(todo)}")

    def screen(s):
        """louvred screen around the plant: posts on base plates, inclined blades, one bay that opens"""
        g, fr, T = s.g, s.g.part("frames"), s.g.part("trim"); m = s.look.fm; bays = []
        for w in s.screens:
            a, b = np.array(w["a"], float), np.array(w["b"], float); L = math.dist(a, b); n = max(1, round(L / 1.5)); bays += [(w, a + (b - a) * i / n, a + (b - a) * (i + 1) / n) for i in range(n)]
        if not bays: return
        door = [c for c, _, _ in s.doors] or [np.array(s.free.centroid.coords[0])]; way = [np.array(q["path"][-1]) for q in s.walk] + door; gate = min(range(len(bays)), key=lambda i: min(math.dist((bays[i][1] + bays[i][2]) / 2, d) for d in way) + (9 if math.dist(bays[i][1], bays[i][2]) < 1 else 0)); post = {}; c0 = np.array(s.plant.centroid.coords[0]) if not s.plant.is_empty else door[0]
        for i, (w, a, b) in enumerate(bays):
            h = float(w.get("h") or 2.0); u = unit(b - a); L = math.dist(a, b); an = math.degrees(math.atan2(u[1], u[0])); out = np.array([u[1], -u[0]]); out = out if out @ ((a + b) / 2 - c0) > 0 else -out
            for q in (a, b):
                if not any(math.dist(q, v) < .1 for v in post.values()): post[len(post)] = q; g.box(fr, (*q, PAVE - .03), (.07, .07, h - PAVE + .03), m, an, .004); g.box(T, (*q, PAVE), (.18, .18, .012), "steel_galv", an)
            k = round((h - .16) / .135); tl = math.radians(38); e = .050 if i == gate else .036; A, B = a + u * e, b - u * e
            for j in range(k): z = .12 + (j + .5) * (h - .16) / k; g.beam(fr, (*A, z), (*B, z), .11, .012, m, up=(*(out * math.sin(tl)), math.cos(tl)))
            for z in ((.09, h - .02) if i == gate else (h - .02,)): g.beam(fr, (*A, z), (*B, z), .05, .04, m, bevel=.003)
            if i == gate: g.box(T, (*(b - u * .12 + out * .05), 1.0), (.03, .05, .14), "steel_brushed", an, .004)

    # ---------------------------------------------------------------- plant
    def local(s, make, at, u, z=0.0):
        """geometry made in a frame of its own (x along u) and put in its place"""
        g = G(0.0, s.rnd.randrange(999), s.id); make(O(g=g), g, g.part("equipment")); join(s.K, g.K, (at[0], at[1], s.z0 + z), math.atan2(u[1], u[0]))

    def machines(s):
        g, E = s.g, s.g.part("equipment"); units = []; mid = np.array(s.plant.centroid.coords[0]) if not s.plant.is_empty else None
        for q in s.tech:
            if q["kind"] == "tank": s.tank(E, q["c"], float(q["r"]), float(q.get("z1", 1.9))); continue
            c, u, w, d = frame(q["poly"]); h = float(q.get("z1", 1.8)) - float(q.get("z0", .1)); n = np.array([-u[1], u[0]]); u = -u if mid is not None and (mid - c) @ n > 0 else u            # its front (-y) looks to the middle of the plant area
            if w < 1.8 and d < 1.2 and h > 1.15:
                def one(o, g, E):
                    Fit.condenser(o, E, (0, 0), 180, PAVE + .02)
                    for y in (-.27, .27): g.beam(E, (-.72, y, PAVE + .06), (.72, y, PAVE + .06), .06, .10, "steel_galv", bevel=.003); [g.box(E, (x, y, PAVE), (.16, .12, .012), "rubber_black") for x in (-.6, .6)]
                s.local(one, c, u); units.append((c, u))
            elif w < 1.2 and h < 1.2: s.add("civic_ac", c, .10, math.degrees(math.atan2(u[1], u[0])))
            else: s.local(lambda o, g, E, w=w, d=d, h=h: Fit.ahu(o, E, (0, 0), (w, d, h), PAVE), c, u); s.ducts(q, c, u, w, d, h)
        if len(units) > 1: s.pipes(units)

    def tank(s, E, c, r, h):
        g = s.g; g.cyl(E, c, r + .08, PAVE - .01, .10, "concrete_light", 28, top="concrete_light"); prof = [(r - .03, .1), (r, .14)]
        for i in range(5): z = .14 + (h - .3) * (i + .5) / 5; prof += [(r, z - .05), (r + .02, z - .025), (r + .02, z + .025), (r, z + .05)]
        prof += [(r, h - .16), (r * .86, h - .05), (r * .45, h + .03), (.22, h + .05)]; g.lathe(E, c, prof, "plastic_white", 28); g.cyl(E, c, .24, h + .045, h + .1, "plastic_grey", 16, top="plastic_grey")

    def ducts(s, q, c, u, w, d, h):
        """two ducts from the free end of an air handling unit down through the roof, each on its curb"""
        E = s.g.part("equipment"); n = np.array([-u[1], u[0]]); others = [o for o in s.busy if not o.buffer(-.05).contains(Point(*c)) and o.distance(Point(*c)) > .05]; room = lambda sg: min([s.plant.boundary.distance(Point(*(c + u * sg * (w / 2 + .7)))) if not s.plant.is_empty else 9] + [o.distance(Point(*(c + u * sg * (w / 2 + .7)))) for o in others]); sg = max((1, -1), key=room)
        if room(sg) < .35: return s.notes.append(f"{q.get('id')}: no room for ducts")
        for k in (-1, 1):
            p = c + n * k * d * .24; a, b = p + u * sg * (w / 2 - .02), p + u * sg * (w / 2 + .62); z = .72 if k > 0 else 1.12; Fit.duct(O(g=s.g), E, [(*a, z), (*b, z), (*b, .1)], (.42, .36), PAVE); s.g.box(E, (*b, PAVE - .01), (.62, .62, .14), "roof_membrane", math.degrees(math.atan2(u[1], u[0])), .02)

    def route(s, a, b, block):
        """right-angled way between two points in the direction of the building"""
        c, n = math.cos(s.turn), math.sin(s.turn); T = lambda q: np.array([q[0] * c + q[1] * n, -q[0] * n + q[1] * c]); B = lambda q: np.array([q[0] * c - q[1] * n, q[0] * n + q[1] * c]); p, q = T(a), T(b); W = [[p, (q[0], p[1]), q], [p, (p[0], q[1]), q]]
        for k in (.5, .25, .75, .1, .9): x, y = p[0] + (q[0] - p[0]) * k, p[1] + (q[1] - p[1]) * k; W += [[p, (x, p[1]), (x, q[1]), q], [p, (p[0], y), (q[0], y), q]]
        W = [[B(v) for v in w] for w in W]; ok = [w for w in W if not LineString(w).buffer(.2).intersects(block)]; return next(iter(ok), None)

    def tray(s, path, w=.30, z=.045, lines=3):
        """cable tray with a lip on low feet, pipes and cables in it"""
        g, E = s.g, s.g.part("equipment"); path = [path[0]] + [b for a, b in zip(path[:-1], path[1:]) if math.dist(a, b) > .05]
        if len(path) < 2: return
        z += PAVE if z < .3 else 0; sh = LineString(path).buffer(w / 2, cap_style=2, join_style=2); g.prism(E, sh, z - .003, z, "steel_galv", "steel_galv", "steel_galv"); g.prism(E, sh.difference(mitre(sh, -.004)), z, z + .06, "steel_galv", "steel_galv"); L = LineString(path)
        for k in range(lines): o = (-.08, 0, .07)[k]; q = L.parallel_offset(abs(o), "left" if o < 0 else "right", join_style=2) if o else L; c = list(q.coords); g.tube(E, [(*v[:2], z + .022) for v in c], (.018, .013, .02)[k], ("rubber_black", "steel_galv", "rubber_black")[k], 6)
        for a, b in zip(path[:-1], path[1:]):
            l = math.dist(a, b); u = unit(np.subtract(b, a)); an = math.degrees(math.atan2(u[1], u[0]))
            for t in np.arange(.4, l, 1.6): g.box(E, (*np.add(a, u * t), GRAVEL), (.08, w + .06, z - .003 - GRAVEL), "rubber_black", an)

    def pipes(s, units):
        """tray behind the outdoor units, on to the nearest head house"""
        rows = {}
        for c, u in units: n = np.array([-u[1], u[0]]); k = (round(float(math.atan2(u[1], u[0])), 1), round(float(c @ n), 0)); rows.setdefault(k, []).append((c, u))
        for r in rows.values():
            u = r[0][1]; n = np.array([-u[1], u[0]]); X = sorted(float(c @ u) for c, _ in r); y = float(r[0][0] @ n) + .76; at = lambda x: u * x + n * y; ends = [at(X[0] - .2), at(X[-1] + .2)]; block = unary_union([o.buffer(.05) for o in s.busy if o.distance(Point(*at((X[0] + X[-1]) / 2))) > .2] + [s.terr, s.house]) if s.busy else Polygon()
            if not s.house.is_empty:
                from shapely.ops import nearest_points
                e = min(ends, key=lambda q: s.house.distance(Point(*q))); t = nearest_points(s.house.buffer(.03), Point(*e))[0]; w = s.route(e, (t.x, t.y), block.difference(s.house.buffer(.5)))
                if w: s.tray([ends[0] if e is ends[1] else ends[1], *w]); continue
            s.tray(ends)

    def solar(s):
        """rows of modules on low racks with ballast, tilted towards the side the plan or the compass names"""
        want = compass("S"); done = []
        for q in s.pv:
            c, u, L, d = frame(q["poly"]); n = np.array([-u[1], u[0]]); w = np.array([math.cos(want), math.sin(want)]); f = next((Run(r) for r in s.top["facade"] if r.get("side") == q.get("faces")), None); w = f.n if f is not None else w; u = u if n @ w < 0 else -u; k = max(1, round(L / 1.76)); t = math.radians(float(q.get("tilt") or 12)); lo = .11
            def row(o, g, E):
                m, dx, dz = L / k, d - .03, (d - .03) * math.tan(t); zb = GRAVEL
                for i in range(k):
                    a, b = -L / 2 + i * m + .008, -L / 2 + (i + 1) * m - .008; P = [(a, -dx / 2, lo), (b, -dx / 2, lo), (b, dx / 2, lo + dz), (a, dx / 2, lo + dz)]; nr = np.array([0, -math.sin(t), math.cos(t)]); U, V = s.rnd.randrange(3) * 1.148, s.rnd.randrange(2) * 1.722; g.q(E, "solar_panel", *P, [(U, V + 1.722), (U, V), (U + 1.148, V), (U + 1.148, V + 1.722)]); D = [tuple(np.subtract(p, nr * .035)) for p in P]; g.q(E, "plastic_white", *D[::-1])
                    for j in range(4): h = (j + 1) % 4; g.q(E, "alu_silver", D[j], D[h], P[h], P[j])
                for i in range(k + 1):
                    x = min(max(-L / 2 + i * m, -L / 2 + .12), L / 2 - .12); g.box(E, (x, 0, zb), (.16, dx + .16, .05), "concrete_light", 0, .004); g.beam(E, (x, -dx / 2 + .05, lo - .062), (x, dx / 2 - .02, lo + dz - .062 - .03 * math.tan(t)), .04, .04, "alu_silver"); g.beam(E, (x, dx / 2 - .06, zb + .05), (x, dx / 2 - .06, lo + dz - .075), .04, .04, "alu_silver", up=(1, 0, 0)); g.beam(E, (x, -dx / 2 + .06, zb + .05), (x, -dx / 2 + .06, lo - .05), .04, .04, "alu_silver", up=(1, 0, 0))
                g.q(E, "alu_silver", (L / 2 - .01, dx / 2 + .03, zb + .07), (-L / 2 + .01, dx / 2 + .03, zb + .07), (-L / 2 + .01, dx / 2 - .012, lo + dz - .045), (L / 2 - .01, dx / 2 - .012, lo + dz - .045)); g.q(E, "alu_silver", (-L / 2 + .01, dx / 2 + .028, zb + .07), (L / 2 - .01, dx / 2 + .028, zb + .07), (L / 2 - .01, dx / 2 - .014, lo + dz - .045), (-L / 2 + .01, dx / 2 - .014, lo + dz - .045))
            s.local(row, c, u); done.append((c, u, L, d))
        if len(done) > 1:                                                # tray along the ends of the rows, on to the nearest head house
            from shapely.ops import nearest_points
            u = done[0][1]; same_ = [q for q in done if abs(q[1] @ u) > .99]; n = np.array([-u[1], u[0]]); target = s.house.centroid if not s.house.is_empty else s.free.centroid
            for grp in [same_]:
                side = max((1, -1), key=lambda k: -Point(*(grp[0][0] + u * k * grp[0][2] / 2)).distance(target)); P = sorted([c + u * side * (L / 2 + .3) for c, _, L, _ in grp], key=lambda q: float(q @ n)); line = [P[0], P[-1]]
                if s.house.is_empty or max(abs(float((q - P[0]) @ u)) for q in P) > .05: continue
                e = min(line, key=lambda q: s.house.distance(Point(*q))); t = nearest_points(s.house, Point(*e))[0]; block = unary_union([o.buffer(.05) for o in s.busy if o.geom_type == "Polygon" and o.distance(Point(*e)) > .5] + [s.terr]); w = s.route(e, (t.x, t.y), block); s.tray([line[0] if e is line[1] else line[1], *(w or [e])], .2, .045, 2)

    def small(s):
        """slabs of the maintenance way, drains, vent pipes of the toilets below"""
        g, E, F = s.g, s.g.part("equipment"), s.g.part("floor"); block = unary_union([o.buffer(.25) for o in s.busy] + [s.terr.buffer(.2), s.house.buffer(.3)] + [Point(*c).buffer(1.6) for c, _, _ in s.doors])
        for q in s.walk:
            for a, b in zip(q["path"][:-1], q["path"][1:]):
                L = math.dist(a, b); u = unit(np.subtract(b, a)); n = max(1, round((L + .0) / .62)); an = math.degrees(math.atan2(u[1], u[0]))
                for i in range(n):
                    c = np.add(a, u * L * (i + .5) / n)
                    if s.free.buffer(-.55).contains(Point(*c)) and not s.terr.buffer(.05).contains(Point(*c)) and not s.plant.contains(Point(*c)): g.box(F, (*c, GRAVEL - .01), (L / n - .012, q["w"], .045), "concrete_light", an, .004, "xXyYZ", s.g.tone(.80, .96, .01))
        for r in s.top["rooms"]:
            if r["kind"] in ("wc_m", "wc_f", "wc_acc", "wc", "shower"):
                c = poly(r).representative_point(); c = next((Point(c.x + dx, c.y + dy) for dx in (0, .6, -.6, 1.2, -1.2) for dy in (0, .6, -.6, 1.2, -1.2) if s.free.buffer(-.7).contains(Point(c.x + dx, c.y + dy)) and not block.contains(Point(c.x + dx, c.y + dy))), None)
                if c: c = (c.x, c.y); g.cyl(E, c, .055, GRAVEL, .55, "plastic_grey", 12); g.lathe(E, c, [(.055, .5), (.1, .53), (.1, .57), (0, .61)], "plastic_grey", 12); g.lathe(E, c, [(.17, GRAVEL + .002), (.075, GRAVEL + .06), (.056, GRAVEL + .13)], "roof_membrane", 12); block = block.union(Point(*c).buffer(.5))
        n = 0
        for q in polys(mit(s.free, -.75), 2):                            # drains with gravel guards, every 14 m along the edges
            L = q.exterior.length; k = max(1, round(L / 14))
            for i in range(k):
                c = q.exterior.interpolate(L * (i + .5) / k)
                if block.contains(c) or not s.free.buffer(-.4).contains(c): continue
                c = (c.x, c.y); g.box(E, (*c, GRAVEL - .01), (.34, .34, .06), "steel_galv", math.degrees(s.turn), .004); g.box(E, (*c, GRAVEL + .05), (.24, .24, .006), "metal_black", math.degrees(s.turn)); n += 1

    # ---------------------------------------------------------------- things
    def add(s, id, p, z=0.0, rot=0.0, part="furniture", sc=1.0, wd=None, ref=None):
        it = {"id": id, "p": [round(float(p[0]), 4), round(float(p[1]), 4)], "z": round(float(z), 4), "rot": round(float(rot) % 360, 2)}
        if abs(sc - 1) > 1e-6: it["s"] = round(float(sc), 4)
        if wd: it["wd"] = [round(float(q), 4) for q in wd]
        s.items.append({**it, "v": len(s.items) % 8, "office": 0, "part": part, **({"ref": ref} if ref else {})})

    def lamp(s, c, z, size, mat, rot, kind, dirn=None, area=None):
        e = LIB[mat]["emit"]; r = [int(e["color"][i:i + 2], 16) / 255 for i in (1, 3, 5)]; lin = [v / 12.92 if v <= .04045 else ((v + .055) / 1.055) ** 2.4 for v in r]; lum = .2126 * lin[0] + .7152 * lin[1] + .0722 * lin[2]
        s.lamps.append({"office": 0, "c": [round(float(c[0]), 3), round(float(c[1]), 3), round(float(z), 3)], "size": [round(float(v), 3) for v in size], "rot": round(float(rot) % 360, 2), "klm": round(math.pi * e["knits"] * (area or size[0] * size[1]) * lum, 3), "color": e["color"], "kind": kind, **({"dir": [round(float(v), 4) for v in dirn]} if dirn is not None else {})})

    def wall_lamps(s):
        """flat lamps on the walls of the head houses, shining down: beside every door, and every three metres where a wall stands at the terrace"""
        T, D = s.g.part("trim"), s.g.part("led"); open_ = mit(s.terr, .3)
        for e, doors in [(Run(f), f["doors"]) for h in s.H for f in h["facade"]]:
            at = [x for x in (d["s1"] + .35 if d["s1"] + .6 < e.L else d["s0"] - .35 for d in doors) if .15 < x < e.L - .15]; n = max(1, round(e.L / 3))
            at += [x for x in (e.L * (i + .5) / n for i in range(n)) if e.L > 1.6 and open_.contains(Point(*e.xy(x, -.6))) and all(abs(x - q) > 1.5 for q in at) and not any(d["s0"] - .3 < x < d["s1"] + .3 for d in doors)]
            for x in at:
                q = e.xy(x, -.05); a = math.degrees(math.atan2(e.t[1], e.t[0])); s.g.box(T, (*q, 2.08), (.14, .10, .16), "alu_dark", a, .004); v = [(*e.xy(x + i * .05, -.05 + j * .032), 2.078 + s.z0) for i, j in ((-1, -1), (-1, 1), (1, 1), (1, -1))]; D.quad("spot_warm", *(v if np.cross(np.subtract(v[1], v[0]), np.subtract(v[2], v[0]))[2] < 0 else v[::-1])); s.lamp(q, 2.077, (.10, .064), "spot_warm", a, "wall lamp")

    def bulbs(s, c, rot, r=.045):
        """ring of bulbs on a cable under the eight ribs of a parasol, one at every rib and one between"""
        g = s.g; T, D = g.part("trim"), g.part("led"); P = [(float(c[0] + k * math.cos(a)), float(c[1] + k * math.sin(a)), z) for i in range(16) for a in [math.radians(rot + 22.5 * (i + 1))] for k, z in [((.97, 2.24) if i % 2 else (1.05, 2.27))]]; g.tube(T, P + P[:1], .004, "rubber_black", 4)
        for q in P: g.bulb(T, D, q, r); s.lamp(q, q[2] - .05 - r, (2 * r, 2 * r), "bulb_festoon", 0, "bulb", None, 4 * math.pi * r * r)

    def furnish(s):
        """terrace: planting along the balustrades, a long table under parasols, a group to sit in"""
        for t in polys(s.terr, 9):
            r = ring(t.minimum_rotated_rectangle); e = max(zip(r, r[1:] + r[:1]), key=lambda e: math.dist(*e)); u = unit(np.subtract(e[1], e[0])); n = np.array([-u[1], u[0]]); an = math.degrees(math.atan2(u[1], u[0])); o = np.array(e[0]); L, W = math.dist(*e), t.area / max(1, math.dist(*e)); T = lambda x, y: o + u * x + n * y; clear = unary_union([Point(*c).buffer(1.7) for c, _, _ in s.doors] or [Polygon()]); taken = []
            def put(id, x, y, rot, half, z=0.0, **k):
                f = Polygon([T(x + i * half[0], y + j * half[1]) for i, j in ((-1, -1), (1, -1), (1, 1), (-1, 1))])
                if not mit(t, -.05).contains(f) or f.intersects(clear) or any(f.intersects(q) for q in taken): return False
                taken.append(f); s.add(id, T(x, y), z, an + rot, **k); return True
            far = [w for w in s.rails if abs(unit(np.subtract(w["b"], w["a"])) @ u) > .9]; side = min((.42, W - .42), key=lambda y: min([LineString([w["a"], w["b"]]).distance(Point(*T(L / 2, y))) for w in far] or [0])); k = int((L - .8) // 2.45)          # planters at the outer balustrade
            for i in range(k):
                x = L / 2 + (i - (k - 1) / 2) * 2.45
                if put("planter_long", x, side, 0, (1.0, .30), part="planting"):
                    for j in range(5): s.add(f"assets/plants/{s.rnd.choice(('lavender_b', 'pennisetum_a', 'shrub_round_a', 'rosemary_a', 'silver_shrub_a', 'broadleaf_a'))}.glb", T(x - .76 + j * .38 + s.rnd.uniform(-.04, .04), side + s.rnd.uniform(-.06, .06)), .63, s.rnd.uniform(0, 360), "planting", s.rnd.uniform(.62, .85))
            mid = W / 2 + (.25 if side < W / 2 else -.25)
            if L > 6.5: 
                if put("roof_sofa", 1.35, mid, 270, (.5, 1.0)): put("roof_table_low", 2.45, mid, 0, (.46, .46)); [put("roof_rope_chair", 3.5, mid + k * .55, 90 + 8 * k, (.42, .42)) for k in (-1, 1)]
                x0 = 6.2
            else: x0 = L / 2
            while x0 < L - 1.4:                                          # a table wherever there is room, the ways from the doors stay open
                y = next((y for y in (mid, mid - .3, mid + .3, mid - .6, mid + .6) if put("roof_dining_set", x0, y, 0, (1.35, 1.12))), None)
                if y is not None: s.add("parasol_white", T(x0, y), 0, an + 22); s.bulbs(T(x0, y), an + 22); x0 += 3.2
                x0 += .2
            for x, y in ((.45, side), (L - .45, side)): put("bollard_light", x, y, 0 if side < W / 2 else 180, (.1, .1), part="lights") and s.lamp(T(x, y), .62, (.075, .07), "led_warm", an, "bollard_light", n * (1 if side < W / 2 else -1) @ np.eye(2, 3), .0437)

    def proxy(s):
        """coarse stand-in for the ray tracer"""
        g = s.g; p = s.K.part(s.N["proxy"], rt="proxy"); rest = s.free.difference(unary_union([s.terr, s.plant])); g.flat(p, "gravel", rest, GRAVEL)
        for q, m, z in ((s.terr, "deck_porcelain", DECK), (s.plant, "concrete_light", PAVE)): q.is_empty or g.flat(p, m, q, z)
        for h in s.H: g.flat(p, "roof_membrane", mit(h["poly"], -.2), h["h"] - .22)
        for q in s.tech: b = Polygon(q["poly"]) if q.get("poly") else Point(q["c"]).buffer(q["r"], 3); g.prism(p, b, 0.0, float(q.get("z1", 1.8)), "panel_white", "panel_white")
        for q in s.pv: g.prism(p, Polygon(q["poly"]), .1, .3, "solar_panel", "solar_panel")
        for w in s.screens: g.prism(p, solid(w), .1, float(w.get("h") or 2), s.look.fm, s.look.fm)
        for w in s.rails: a, b = w["a"], w["b"]; pane(p, Run((a, b)), 0, math.dist(a, b), s.z0, s.z0 + 1.1, 0, "glass_balustrade", 3, ("px",))

    def build(s):
        for f in ("surfaces", "upstands", "tops_", "inside", "balustrades", "screen", "machines", "solar", "small", "wall_lamps", "furnish", "proxy"): safely(f"roof: {f}", getattr(s, f))

    def save(s, out=None, quiet=False):
        import interior
        out = Path(out) if out else ROOT; f = out / f"assets/geo/bld_{s.l['plan']}.glb"; note = saved(s.K, f); vis = {n.split("/")[1]: p.tri_count() for n, p in s.K.parts.items()}
        interior.dump(out / f"data/instances/bld_{s.id}.json", {"schema": "status-instances/1", "level": s.id, "frame": "B, z above the finished floor of the level", "inside": False, "asset": None}, "items", s.items); interior.dump(out / f"data/lights/{s.id}.json", None, None, s.lamps)
        print(f"{f.name}: {sum(v for k, v in vis.items() if k != 'proxy')} triangles {vis}, {f.stat().st_size / 1e6:.2f} MB{note}, {len(s.items)} instances, {len(s.lamps)} lamps, {len(s.H)} head houses" + (f", assumed: {'; '.join(s.P['assumed'])}" if s.P.get("assumed") else ""))
        if not quiet: [print("  !", n) for n in dict.fromkeys([*s.notes, *PROBLEMS])]


def compass_free(g):
    """direction of the longest side, folded to a quarter turn"""
    r = ring(g); a, b = max(zip(r, r[1:] + r[:1]), key=lambda e: math.dist(*e)); t = math.atan2(b[1] - a[1], b[0] - a[0]) % (math.pi / 2); return t if t < math.pi / 4 else t - math.pi / 2


def make(out=None, quiet=False): r = Roof(); r.build(); r.save(out, quiet); return r


if __name__ == "__main__": make(quiet="--quiet" in sys.argv)
