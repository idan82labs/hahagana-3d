"""What the ground-floor builders share: parts of the GLB, instances, lamps, a register of ceiling heights and the dressing of wall faces.

Wall finishes above CUT (section of the cutaway view, same height as on the office floors) go to the part `ceiling`, everything below to `walls`."""
import json, math
import l00_assets as A
from l00_kit import *
from l00_plan import *

CEIL = LEVELS["ceiling"]
CUT = round(CEIL + .17, 3)
FIN = .012                                                   # floor finish on top of the concrete
CB = .005                                                    # bevel of painted outer corners
LAP = .048                                                   # width of door architraves
MAT = A.MAT


class Ctx:
    def __init__(s, g):
        s.g, s.k = g, Kit()
        for n, q in dict(floor="floor", slab="slab", walls="walls", ceil="ceiling", lights="lights", core="core", led="led", glass="glass", frames="frames").items(): setattr(s, n, s.k.part(f"L00/{q}"))
        s.bevels = {}; s.items, s.lamps, s.over, s.busy, s.skip = [], [], [], [], []          # skip: items of the layout that a built-in piece replaces

    def corner(s, p):
        """height intervals of an outer corner that already have their bevel"""
        k = next((k for k in s.bevels if abs(k[0] - p[0]) < .002 and abs(k[1] - p[1]) < .002), (p[0], p[1])); return s.bevels.setdefault(k, [])

    # ------------------------------------------------------------ instances and lamps
    def say(s, t): s.g.problems.append(t) if t not in s.g.problems else None

    def add(s, id, p, rot=0.0, z=0.0, wd=None, part="furniture", ref=None, more=None):
        if id not in A.CAT and not A.file(id).exists(): s.say(f"asset {id} ({ref or ''}) is not in the catalogue, left out"); return None
        it = {"id": id, "p": [round(float(p[0]), 4), round(float(p[1]), 4)], "z": round(float(z), 4), "rot": round(float(rot), 2) % 360, "office": 0, "part": part}
        if wd: it["wd"] = [round(float(q), 4) for q in wd]
        if ref: it["ref"] = ref
        it.update({a: b for a, b in (more or {}).items() if b is not None}); s.items.append(it); return it

    def ceil_at(s, p, default=CEIL):
        q = Point(p); z = [z for g, z in s.over if g.covers(q)]; return min(z) if z else default

    def lamp(s, id, p, rot=0.0, z=None, wd=None, ref=None, more=None):
        """ceiling lamp hung at z (default: the ceiling above p) and its entry in the lights file"""
        z = s.ceil_at(p) if z is None else z; it = s.add(id, p, rot, z, wd, "lights", ref, more); l = A.light(id) if it else None
        if l: s._lit(id, p, rot, z, l, (wd[0] / A.CAT[id]["size"][0]) if wd and id in A.CAT else 1.0, (more or {}).get("s", 1.0))
        return it

    def _lit(s, kind, p, rot, z, l, k=1.0, u=1.0):
        a = math.radians(rot); c, q = math.cos(a), math.sin(a); x, y, h = (e * u for e in l["c"]); x *= k; l = dict(l, size=[e * u for e in l["size"]], klm=l["klm"] * u * u)
        s.lamps.append(dict(office=0, c=[round(float(p[0] + x * c - y * q), 3), round(float(p[1] + x * q + y * c), 3), round(float(z + h), 3)], size=[round(float(l["size"][0] * k), 3), round(float(l["size"][1]), 3)], rot=round(float(rot) % 360, 2), klm=round(float(l["klm"] * k), 3), color=l["color"], kind=kind))

    def lit_furniture(s):
        """light of counters, shelves and other furniture with built-in LEDs"""
        for i in s.items:
            if i["part"] == "lights" or "wd" in i and i["id"] not in A.CAT: continue
            l = A.light(i["id"])
            if l and l["channel"] in ("common", "retail"): s._lit(i["id"], i["p"], i["rot"], i["z"], l, (i["wd"][0] / A.CAT[i["id"]]["size"][0]) if i.get("wd") and i["id"] in A.CAT else 1.0, i.get("s", 1.0))

    def glow(s, mat, poly, z, kind="line", part=None):
        """modelled light surface that looks down"""
        e = MAT[mat]["emit"]
        for p in polys(poly):
            if p.area < 1e-5: continue
            [down(part or s.lights, mat, q, z) for q in cells(p)]; r = p.minimum_rotated_rectangle; c = list(r.exterior.coords); a, b = math.dist(c[0], c[1]), math.dist(c[1], c[2]); u = np.subtract(c[1], c[0]) if a >= b else np.subtract(c[2], c[1])
            s.lamps.append(dict(office=0, c=[round(r.centroid.x, 3), round(r.centroid.y, 3), round(z, 3)], size=[round(max(a, b), 3), round(min(a, b), 3)], rot=round(math.degrees(math.atan2(u[1], u[0])) % 180, 2), klm=round(math.pi * e["knits"] * p.area, 3), color=e["color"], kind=kind))

    def spot(s, p, z, r=.055, mat="bld_spot_shop", rim="metal_black", seg=12, can=0):
        """recessed downlight: rim ring 4 mm proud; can = visible height of the housing above z. The ceilings have no holes, so the lens of a spot without a housing sits inside the rim just below the ceiling"""
        l = Loc(s.lights, p, 0, z); lathe(l, rim, (0, 0, 0), [(r, .02), (r, -.002), (r + .004, -.004), (r + .014, -.004), (r + .016, 0)] + ([(r + .016, can)] if can else []), seg)
        a = np.linspace(0, 2 * math.pi, seg + 1)[:-1]; e = MAT[mat]["emit"]; ring_ = [(p[0] + r * math.cos(t), p[1] + r * math.sin(t)) for t in a]; s.lights.flat(mat, ring_, (), z + (.018 if can else -.0015), False)
        s.lamps.append(dict(office=0, c=[round(float(p[0]), 3), round(float(p[1]), 3), round(z, 3)], size=[2 * r, 2 * r], rot=0, klm=round(math.pi * e["knits"] * math.pi * r * r, 3), color=e["color"], kind="spot"))

    # ------------------------------------------------------------ floors
    def halves(s, room):
        """halves of the door openings that belong to a room"""
        out = []
        for o in s.g.doors:
            for r, k in ((o.left, 1), (o.right, -1)):
                if r is room: a, b = sorted((0, k * (o.t / 2 + .004))); out.append(box_at(o.c, o.u, -o.w / 2, o.w / 2, a, b))
        return out

    def area(s, room): return unary_union([s.g.free([room])] + s.halves(room)).buffer(.0008, join_style=2).buffer(-.0008, join_style=2)

    def lay(s, room, mat, rot=0.0, org=None, poly=None, color=None, part=None):
        g = poly if poly is not None else s.area(room); org = org if org is not None else tuple(room.poly.centroid.coords[0])
        for p in polys(g):
            if p.area > 2e-4: (part or s.floor).flat(mat, ring(p.exterior.coords), [ring(h.coords) for h in p.interiors], 0.0, True, math.radians(rot), org, color)

    def strip(s, a, b, mat="bronze_dark", w=.03, h=.0025, part=None):
        """thin metal strip where two floors meet"""
        a, b = np.array(a, float), np.array(b, float); L = float(np.hypot(*(b - a)))
        if L < .02: return
        l = Loc(part or s.floor, a, math.degrees(math.atan2(*(b - a)[::-1]))); block(l, mat, 0, L, -w / 2, w / 2, 0.0002, h, .0015, "x", skip="dlr")

    # ------------------------------------------------------------ ceilings
    def cover(s, poly, z): s.over.append((poly.buffer(.01), z))

    def board(s, poly, z, mat="ceiling_gypsum", gap=.0, rot=0.0, org=(0, 0), holes=None, lip=.05, color=None):
        """suspended board; gap = shadow joint along its edge; lip = visible height of the edge"""
        g = poly.buffer(-gap, join_style=2) if gap else poly; g = g.buffer(-.004, join_style=2).buffer(.004, join_style=2); g = g.difference(holes) if holes is not None else g; down(s.ceil, mat, g, z, rot, org, color)
        if lip:
            for p in polys(g):
                p = orient(p, 1.0); s.ceil.sides(mat, ring(p.exterior.coords), z, z + lip)
                for h in p.interiors: s.ceil.sides(mat, ring(h.coords), z, z + lip)
        s.cover(poly, z); return g

    def header(s, low, high, zl, mat, w=.22, top=TOP, ch=.006, bottom=None):
        """bulkhead inside the zone with the lower ceiling along its open border with a higher one; returns its plan"""
        e = low.buffer(.02, join_style=2).intersection(high.buffer(.02, join_style=2)); g = e.buffer(w, join_style=2, cap_style=3).intersection(low).buffer(-.001, join_style=2).buffer(.001, join_style=2) if not e.is_empty else Polygon()
        g = unary_union([p for p in polys(g) if p.area > .05]) if not g.is_empty else g
        if g.is_empty: return g
        g = g.buffer(.009, join_style=2).difference(high.poly if hasattr(high, "poly") else high); g = unary_union([p for p in polys(g) if p.area > .05]); low = g
        for p in polys(g): drop(s.ceil, mat, p.minimum_rotated_rectangle.intersection(low.buffer(.002)) if p.minimum_rotated_rectangle.area < p.area * 1.02 else p, zl, top, ch, bottom)
        s.cover(g, zl); return g


def glass_end(g, f, most=.45):
    """(partition, s0, s1) if this face is the end of a wall that stands against a glazed partition, s along the partition"""
    if f.L > most or getattr(f, "column", None): return None
    for w in g.glass:
        a, b = np.array(w["a"], float), np.array(w["b"], float); L = math.dist(a, b); u = (b - a) / L; n = np.array([-u[1], u[0]]); m = np.array(f.P(f.L / 2)); x, y = float((m - a) @ u), float((m - a) @ n)
        if abs(float(f.n @ u)) < .1 and f.L / 2 < x < L - f.L / 2 and abs(y) < w["t"] / 2 + .05 and float(f.n @ n) * y < 0: return w, x - f.L / 2, x + f.L / 2
    return None


class Wall:
    """a wall face while it is being dressed. All zones are given in (x, z) of the face; y0 = distance of a finish in front of the raw wall"""
    def __init__(s, C, f, top):
        s.C, s.f, s.L, s.top = C, f, f.L, min(top, getattr(f, "h", None) or top); s.lo, s.hi = on(C.walls, f), on(C.ceil, f); s.u0 = float(f.a @ f.t); s.doors = [q[4] for q in f.openings]; s.at_glass = glass_end(C.g, f) is not None

    def split(s, z0=-FIN, z1=None):
        z1 = s.top if z1 is None else z1
        if z0 < CUT - 1e-6: yield s.lo, z0, min(z1, CUT)
        if z1 > CUT + 1e-6: yield s.hi, max(z0, CUT), z1

    def holes(s, lap=0.0, down=.2): return [(a - q, b + q, c - down if c <= 0 else c - q, d + q) for a, b, c, d, o in s.f.openings for q in [0.0 if getattr(o, "kind", "") == "glazing" else min(lap, .018) if getattr(o, "kind", "") == "glass" else lap]]          # glass doors have a slim frame, windows a lining

    def region(s, x0, x1, z0, z1, lap=0.0, extra=()):
        g = sbox(x0, z0, x1, z1); h = [sbox(*(q[i] for i in (0, 2, 1, 3))) for q in list(s.holes(lap)) + list(extra)]; return g.difference(unary_union(h)) if h else g

    def sheet(s, mat, x0=None, x1=None, z0=-FIN, z1=None, y=0.0, lap=0.0, extra=(), uvo=None, color=None, turn=False):
        """flat finish; without x0/x1 the whole face with bevelled outer corners"""
        c0, c1 = (CB if y == 0 and s.f.ends[k] > 0 and s.L > .012 and (x is None or abs(x - q) < 1e-6) else 0 for k, x, q in ((0, x0, 0), (1, x1, s.L))); x0 = c0 if x0 is None or c0 else x0; x1 = s.L - c1 if x1 is None or c1 else x1; uvo = (s.u0, 0) if uvo is None else uvo; g = s.region(x0, x1, z0, s.top if z1 is None else z1, lap, extra)
        for l, a, b in s.split(z0, z1):
            for q in polys2(g.intersection(sbox(x0 - 1, a, x1 + 1, b))): flat(l, mat, q, y, uvo, color, turn)
            for c, x, d in ((c0, x0, -1), (c1, x1, 1)):
                if not c: continue
                have = s.C.corner(s.f.P(x + d * CB)); q = CB * 1.42 * d; k = slice(None, None, d)      # the neighbour may have made a part of it already
                for za, zb in [i for i in intervals(a, b, have) if i[1] - i[0] > 1e-4]: l.tris(mat, [(x, 0, za), (x + d * CB, CB, za), (x + d * CB, CB, zb), (x, 0, zb)][k], [(x + uvo[0], za), (x + q + uvo[0], za), (x + q + uvo[0], zb), (x + uvo[0], zb)][k], [[0, 1, 2], [0, 2, 3]], np.tile((.7071 * d, -.7071, 0), (4, 1)), color)
                have.append((a, b))

    def slat(s, x0, x1, z0=0.0, z1=None, seed=1, lap=LAP, extra=(), ends=True, edge="bronze_dark", **k):
        if s.at_glass: return
        d = k.get("d", .03) + .004
        for l, a, b in s.split(z0, z1): slats(l, x0, x1, a, b, holes=[h for h in list(s.holes(lap)) + list(extra) if h[2] < b and h[3] > a], seed=seed, v0=a * 0, **k)
        if ends: s.ends(x0, x1, d, edge, z0, z1)

    def ends(s, x0, x1, d, mat, z0=0.0, z1=None):
        """strips that close the open ends of a finish d deep"""
        for l, a, b in s.split(z0, z1):
            for x, open_ in ((x0, x0 > .02 or s.f.ends[0] > 0), (x1, x1 < s.L - .02 or s.f.ends[1] > 0)):
                if open_: q = (x - .012, x) if x == x0 else (x, x + .012); block(l, mat, *q, -d - .003, 0, a, b, .0015, "z")

    def stone(s, x0, x1, z0=0.0, z1=None, courses=((1.95,), (2.52,), (1.42, 2.52), (2.2,)), up=((4.35,), (5.0,), (3.9, 5.35), (4.7,)), seed=1, lap=LAP, extra=(), mat="bld_stone_wall", t=.03, zone=2.9, corner=True, keep=(), **k):
        """large slabs; bed joints change from zone to zone, one course line runs through at CUT"""
        if s.at_glass: return
        r = random.Random(seed); H = list(s.holes(lap)) + list(extra); keep = sorted({q for h in H for q in h[:2] if x0 + .1 < q < x1 - .1} | {q for q in keep if x0 + .05 < q < x1 - .05}); e1 = x1 + (t if corner and s.f.ends[1] > 0 and x1 > s.L - .01 else 0); xs = [x0]
        while e1 - xs[-1] > zone * 1.45:
            n = xs[-1] + zone * r.uniform(.7, 1.15); c = min(keep, key=lambda q: abs(q - n), default=None); xs.append(c if c is not None and abs(c - n) < 1.0 and c > xs[-1] + .5 else n)
        xs.append(e1)
        for i, (a, b) in enumerate(zip(xs[:-1], xs[1:])):
            for l, za, zb in s.split(z0, z1): cs = courses if za < CUT - 1e-6 else up; cladding(l, a, b, za, zb, cs[(i + seed) % len(cs)], mat, seed * 31 + i * 7 + (za > 1) * 3, [h for h in H if h[0] < b and h[1] > a and h[2] < zb and h[3] > za], t=t, keep=keep, sides=True, **k)
        if e1 > x1:                                                                                                          # outer corner: the slit between the bevels of the two end slabs is closed
            for l, za, zb in s.split(z0, z1): l.quad("bld_joint_dark", (e1, 0, za), (e1 - .012, 0, za), (e1 - .012, 0, zb), (e1, 0, zb), [(0, za), (.012, za), (.012, zb), (0, zb)])

    def panel(s, x0, x1, mat, z0=0.0, z1=None, w=1.2, rows=(), lap=LAP, extra=(), seed=1, nx=None, **k):
        if s.at_glass: return
        for l, a, b in s.split(z0, z1): panels(l, x0, x1, a, b, mat, nx, w, [q for q in rows if a + .1 < q < b - .1], holes=[h for h in list(s.holes(lap)) + list(extra) if h[2] < b and h[3] > a and h[0] < x1 and h[1] > x0], seed=seed + (a > 1), **k)
        for x, e in ((x0, x0 < .001 and s.f.ends[0] > 0), (x1 - CB - .001, x1 > s.L - .001 and s.f.ends[1] > 0)):               # outer corner: closed towards the bevel of the other face
            if e: [block(l, mat, x + .0005, x + CB + .0005, -.006, 0, a, b, 0) for l, a, b in s.split(z0, z1)]

    def skirt(s, mat="skirting", h=.08, t=.012, x0=None, x1=None, y=0.0, lap=LAP - .002, skip=()):
        a = (0.0 - (t if s.f.ends[0] > 0 else 0)) if x0 is None else x0; b = (s.L + (t if s.f.ends[1] > 0 else 0)) if x1 is None else x1
        for p, q in intervals(a, b, [(c[0], c[1]) for c in s.holes(lap) if c[2] <= .01] + list(skip)): skirting(s.lo, p, q, mat, h, t, y)

    def reveal(s, o, mat, h=None, y0=None):
        """jambs and head of an opening through the whole wall (called once per opening)"""
        x = s.f.x_of(o.c); a, b, h, y1 = x - o.w / 2, x + o.w / 2, h or o.h, o.t; y0 = 0 if y0 is None else y0
        for l, p, q in s.split(-FIN, h):
            l.quad(mat, (a, y0, p), (a, y1, p), (a, y1, q), (a, y0, q)); l.quad(mat, (b, y1, p), (b, y0, p), (b, y0, q), (b, y1, q))
        l.quad(mat, (a, y0, h), (a, y1, h), (b, y1, h), (b, y0, h))


def flat(l, mat, poly, y=0.0, uvo=(0, 0), color=None, turn=False):
    """plane piece of a polygon in (x, z) that looks at the room"""
    if poly.area < 1e-6: return
    p = orient(poly, 1.0); v, t = triangulate(ring(p.exterior.coords), [ring(h.coords) for h in p.interiors])
    if len(t): uv = v + np.asarray(uvo, float); l.tris(mat, np.c_[v[:, 0], np.full(len(v), y), v[:, 1]], uv[:, ::-1] if turn else uv, t, np.tile((0, -1.0, 0), (len(v), 1)), color)


def free_iv(W, x0, x1, lap=.10, z=2.0):
    """stretches of a face without openings that reach down below z"""
    return intervals(x0, x1, [(a, b) for a, b, c, d in W.holes(lap) if c < z])
