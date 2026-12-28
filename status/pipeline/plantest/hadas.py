#!/usr/bin/env python3
"""Hadas 5, the test building: its definition and its exact plans.

    python3 status/pipeline/plantest/hadas.py [--out buildings/hadas5/truth] [--install]

An invented office building of five storeys and a roof, made to be unlike STATUS: L-shaped, 44.6 x 24.3 m, one slanted end, solid walls with
punched windows on three sides and a curtain wall on the other two, one core and a second stair at the end of the wing.  This file is the only
place where its measures are written down; the exact plans (truth/data) and the drawings (draw.py) are both made from it.

Frame: metres, x along the south front, y up the sheet, origin = south-west corner.  Structure grid GX / GY, facade module M.
Everything a storey consists of is put in with the small functions of class Storey; room polygons and areas are computed from the walls.
"""
import argparse, json, math, sys
from pathlib import Path
import numpy as np
from shapely.geometry import LineString, Point, Polygon, box
from shapely.geometry.polygon import orient
from shapely.ops import unary_union

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
OUT = REPO / "buildings/hadas5/truth"

# ------------------------------------------------------------------ the building in numbers
M = 1.35                                                    # module of the curtain wall
GX = dict(zip("123456", (.30, 8.10, 16.20, 24.30, 32.40, 40.50)))
GY = dict(zip("ABCD", (1.50, 9.60, 15.20, 24.00)))
SOLID, CURT = .30, .20                                      # depth of the two kinds of outer wall
H0, H1, SLAB, CEIL, HROOF = 4.80, 3.60, .35, 2.80, 2.90      # storey heights, slab, clear height, overrun above the roof
BEARING = 104.5                                             # compass direction of +x: the north arrow leans 14.5 degrees to the left
SW, SE, NE, RE, NW2, NW = (0, 0), (41.85, 0), (44.60, 15.60), (17.10, 15.60), (17.10, 24.30), (0, 24.30)      # RE = re-entrant corner
U = np.array([NE[0] - SE[0], NE[1]]) / math.dist(SE, NE)     # direction of the slanted east front
IN = np.array([-U[1], U[0]])                                 # inwards
XE = lambda y, d=0.: SE[0] + y * U[0] / U[1] - d / U[1]     # x of a line parallel to the east front, d behind it
ENTRY = (17.55, 22.95, 1.80)                                 # recess of the main entrance: x from, to, depth
LEVELS = [("L00", H0, "ground", "L00", "ground", "קומת קרקע", "Ground floor"), ("L01", H1, "office", "L01", "typ", "קומה 1", "Floor 1"), ("L02", H1, "office", "L02", "typ", "קומה 2", "Floor 2"),
          ("L03", H1, "office", "L02", "typ", "קומה 3", "Floor 3"), ("L04", H1, "office", "L04", "typ", "קומה 4", "Floor 4"), ("L05", HROOF, "roof", "L05", "roof", "גג", "Roof")]
R3 = lambda v: round(float(v), 3)
P3 = lambda p: [R3(p[0]), R3(p[1])]


def rect(a, b, t):
    a, b = np.array(a, float), np.array(b, float); u = (b - a) / np.linalg.norm(b - a); v = np.array((-u[1], u[0])) * t / 2
    return Polygon([a - v, b - v, b + v, a + v])


ends = lambda a, b, e: (np.array(a) - (np.array(b) - a) / math.dist(a, b) * e, np.array(b) + (np.array(b) - a) / math.dist(a, b) * e)      # a wall that is e longer at both ends
polys = lambda g: [] if g.is_empty else [q for q in getattr(g, "geoms", [g]) if q.geom_type == "Polygon"]


def ring(g, tol=.002):
    """polygon -> list of points, counter-clockwise, without points on straight lines, beginning at the lower left"""
    c = [tuple(p) for p in orient(Polygon(g.exterior if hasattr(g, "exterior") else g).simplify(tol), 1.).exterior.coords[:-1]]; n = len(c); out = []
    for i in range(n):
        (ax, ay), (bx, by), (cx, cy) = c[i - 1], c[i], c[(i + 1) % n]
        if abs((bx - ax) * (cy - by) - (by - ay) * (cx - bx)) > 1e-3 * math.hypot(cx - ax, cy - ay): out.append([R3(bx), R3(by)])
    k = min(range(len(out)), key=lambda i: (round(out[i][0] + out[i][1], 2), out[i][0]))
    return out[k:] + out[:k]


# ------------------------------------------------------------------ one storey
class Storey:
    def __init__(s, level, applies=None):
        s.level = level; s.walls = []; s.solids = []; s.doors = []; s.facade = []; s.stairs = []; s.lifts = []; s.rooms = []; s.fixtures = []; s.symbols = []; s.structures = []
        s.holes = []; s.cuts = []; s.W = {}; s.seeds = []; s.dims = []; s.layouts = {}; s.applies = applies or [level]; s.extra = {}; s.n = {}

    # walls and solids
    def wall(s, id, kind, a, b, t, office=None, **more):
        w = dict(id=id, kind=kind, a=P3(a), b=P3(b), t=t, office=office, **more); s.walls.append(w); s.W[id] = w; return w

    def h(s, id, kind, y, x0, x1, t, **m): return s.wall(id, kind, (x0, y), (x1, y), t, **m)
    def v(s, id, kind, x, y0, y1, t, **m): return s.wall(id, kind, (x, y0), (x, y1), t, **m)

    def column(s, id, x, y, w=None, r=None, kind="column", d=None):
        s.solids.append(dict(id=id, kind=kind, c=P3((x, y)), r=r) if r else dict(id=id, kind=kind, poly=[P3(p) for p in ((x - w / 2, y - (d or w) / 2), (x + w / 2, y - (d or w) / 2), (x + w / 2, y + (d or w) / 2), (x - w / 2, y + (d or w) / 2))]))

    # doors: at = distance from the wall's a, or a point; side +1 = opens to the left of a->b; hinge at the jamb nearer to 'a' or 'b'
    def leaves(s, o, u, n, t, side, hinge, both):
        """hinge and open_to of a leaf 80 mm narrower than the opening (frame 40 mm on each side), on the face it opens to"""
        c, w = np.array(o["c"], float), o["w"]; f = n * side * t / 2
        if both:
            l = w / 2 - .04
            for k, e in ((-1, ""), (1, "2")): h = c + u * k * (w / 2 - .04) + f; o["hinge" + e], o["open_to" + e] = P3(h), P3(h + n * side * l)
        else: h = c + u * (-1 if hinge == "a" else 1) * (w / 2 - .04) + f; o["hinge"], o["open_to"] = P3(h), P3(h + n * side * (w - .08))
        return o

    def door(s, id, kind, wall, at, w, side=1, hinge="a", h=None, office=None, **more):
        q = s.W[wall]; a, b = np.array(q["a"], float), np.array(q["b"], float); u = (b - a) / np.linalg.norm(b - a); n = np.array((-u[1], u[0]))
        c = a + u * (at if np.isscalar(at) else float((np.array(at, float) - a) @ u))
        o = dict(id=id, kind=kind, wall=wall, c=P3(c), w=w, h=h or {"wc": 2.10, "shelter": 2.05, "elevator": 2.30, "double": 2.30, "glass": 2.35, "sliding": 2.35}.get(kind, 2.12))
        if kind == "elevator": o.update(hinge=None, open_to=None)
        elif kind == "sliding": o.update(hinge=None, open_to=None)
        else: s.leaves(o, u, n, q["t"], side, hinge, more.pop("two", kind == "double"))
        if office: o["office"] = office
        o.update(more); s.doors.append(o); return o

    # facade
    def run(s, id, kind, side, a, b, stations=(), windows=(), doors=(), wall=None, sill=.9, head=2.7):
        """windows: (middle, width[, sill, head, sash]) and doors: dict(at, w, …) in metres from a"""
        d = CURT if kind != "punched" else SOLID; L = math.dist(a, b); u = (np.array(b, float) - a) / L; n = np.array((-u[1], u[0]))
        W = []
        for q in sorted(windows): m, w = q[:2]; sl, hd, sash = (list(q[2:]) + [None] * 3)[:3]; W.append(dict(s0=R3(m - w / 2), s1=R3(m + w / 2), sill=sill if sl is None else sl, head=head if hd is None else hd, sash=sash or "vent"))
        D = []
        for q in doors:
            q = dict(q); at = q.pop("at"); side_, hinge = q.pop("swing", -1), q.pop("hinge", "a"); o = dict(id=q.pop("id"), kind=q.pop("kind", "glass"), wall=wall, s0=R3(at - q["w"] / 2), s1=R3(at + q["w"] / 2), c=P3(np.array(a) + u * at + n * (d / 2 if kind == "punched" else .10)), w=q.pop("w"), h=q.pop("h", 2.35))
            if o["kind"] in ("sliding", "revolving"): o.update(hinge=None, open_to=None)
            else: s.leaves(o, u, n, SOLID if kind == "punched" else .06, side_, hinge, o["kind"] == "double")
            o.update(q); D.append(o)
        f = dict(id=id, kind=kind, side=side, a=P3(a), b=P3(b), stations=[R3(q) for q in stations], windows=W, doors=D, depth=d)
        if wall: f["wall"] = wall
        if kind == "punched":
            f["profile"] = dict(outer=0, wall=[0, SOLID], glass=[.10, .17], inner=SOLID, note="solid wall 0.30; window frame 100-170 mm behind the outer line")
            e = sorted([(q["s0"], q["s1"]) for q in W] + [(q["s0"], q["s1"]) for q in D]); lim = [0.] + [v for q in e for v in q] + [R3(L)]; f["piers"] = [[p, q] for p, q in zip(lim[::2], lim[1::2]) if q > p]
        else: f["profile"] = dict(outer=0, glass=[.06, .10], mullion=dict(w=.06, d=[0, .18]), inner=CURT, note="mullions 60 x 180 mm flush with the outer line, glazing 60-100 mm behind it")
        s.facade.append(f); return f

    def room(s, id, kind, seed, he, en, **more): s.seeds.append((id, kind, seed, he, en, more))

    def item(s, id, p, rot, room, wd=None, **m):
        k = f"{room}.{id}"; s.n[k] = s.n.get(k, 0) + 1; o = dict(id=id, p=P3(p), rot=rot, room=room, uid=f"{k}.{s.n[k]}")
        if wd: o["wd"] = list(wd)
        s.fixtures.append({**o, **m})

    def symbol(s, name, x0, y0, x1, y1, room, **m):
        k = f"{room}.{name}"; s.n[k] = s.n.get(k, 0) + 1; s.symbols.append(dict(name=name, room=room, poly=[P3(p) for p in ((x0, y0), (x1, y0), (x1, y1), (x0, y1))], uid=f"{k}.{s.n[k]}", **m))

    # finish: rooms, areas, dictionary
    def mass(s, solids=False):
        g = [rect(w["a"], w["b"], w["t"]) for w in s.walls if w["kind"] != "parapet" and (w.get("h") or 9) >= 2.5]
        if solids: g += [s.solid(q) for q in s.solids]
        return unary_union([q.buffer(1e-4, join_style=2) for q in g])

    @staticmethod
    def solid(q): return Point(q["c"]).buffer(q["r"], 48) if "r" in q else Polygon(q["poly"])

    def finish(s, outline, inner, slab):
        s.outline, s.inner, s.slab = [P3(p) for p in outline], [P3(p) for p in inner], [P3(p) for p in slab]
        # walls carry the office they belong to only when they stand inside it; columns are not cut out of the rooms (CONTRACT 3.1)
        free = Polygon(s.inner).difference(s.mass()).difference(unary_union([s.solid(q).buffer(1e-4) for q in s.solids if q["kind"] != "column"] or [Polygon()])).difference(unary_union([Polygon(e["shaft"]) for e in s.lifts] or [Polygon()]))
        for a, b in s.cuts: free = free.difference(LineString([a, b]).buffer(5e-4, cap_style=2))
        for id, kind, seed, he, en, more in s.seeds:
            more = dict(more); own = more.pop("poly", None); q = Polygon(own) if own else next((g for g in polys(free) if g.contains(Point(seed))), None)
            if q is None: raise SystemExit(f"{s.level}: no room around {id} {seed}")
            if q.interiors and any(Polygon(i).area > .01 for i in q.interiors): more["holes"] = [ring(Polygon(i)) for i in q.interiors if Polygon(i).area > .01]
            c = ring(q.buffer(3e-4, join_style=2) if not own else q); g = Polygon(c, more.get("holes")); lab = more.pop("label", None)
            if s.level == "L00" and kind != "shaft": more.setdefault("tag", f"0.{len([q for q in s.rooms if q.get('tag')]) + 1:02d}")      # rooms of the ground floor are numbered on the plan
            r = dict(id=id, kind=kind, name_he=he, name_en=en, area_printed=None, poly=c, area_poly=round(g.area, 2)); r.update(more); r["label"] = P3(lab or seed); s.rooms.append(r)
        s.areas(); return s

    def areas(s, res=.02):
        """area_gross: to the centre lines of the walls and the outer facade line (offices are let by it and carry it on the plan, whole square metres);
        area_net: between the wall faces, columns taken off (all other rooms carry it, one decimal)"""
        import cv2
        from scipy.ndimage import distance_transform_edt
        x0, y0, x1, y1 = Polygon(s.outline).buffer(.3).bounds; W, H = int((x1 - x0) / res) + 1, int((y1 - y0) / res) + 1; lab = np.zeros((H, W), np.int32)
        px = lambda c: np.round(((np.asarray(c, float) - (x0, y0)) / res - .5) * 256).astype(np.int32); m = np.zeros((H, W), np.uint8); cv2.fillPoly(m, [px(s.outline)], 1, shift=8)
        for e in s.lifts: cv2.fillPoly(lab, [px(e["shaft"])], len(s.rooms) + 1, shift=8)
        for i, r in enumerate(s.rooms): cv2.fillPoly(lab, [px(q) for q in [r["poly"]] + r.get("holes", [])], i + 1, shift=8)
        d, ix = distance_transform_edt(lab == 0, return_indices=True); n = np.bincount((np.where(d * res < .45, lab[ix[0], ix[1]], 0) * m).ravel(), minlength=len(s.rooms) + 2); cols = unary_union([s.solid(q) for q in s.solids])
        for i, r in enumerate(s.rooms):
            g = Polygon(r["poly"], r.get("holes")); r["area_gross"] = round(float(n[i + 1]) * res * res, 1); net = round(g.difference(cols).area, 1)
            if r["kind"] in ("balcony_shared", "balcony_assigned", "terrace"): r["area_gross"] = round(g.area, 1)
            if r["kind"] == "office": r["area_printed"], r["area_rule"] = round(r["area_gross"]), "gross"
            elif r.pop("no_area", False) or r["kind"] == "shaft": pass
            else: r["area_printed"], r["area_rule"], r["area_check"] = net, "net", False

    def json(s):
        return {"schema": "status-plan/1", "level": s.level, "applies_to": s.applies, "built_by": "pipeline/plantest/hadas.py", "source": {"page": None, "kind": "definition of the test building"},
                "outline": s.outline, "inner": s.inner, "slab": {"outer": s.slab, "holes": s.holes}, "walls": s.walls, "solids": s.solids, "doors": s.doors, "facade": s.facade, "stairs": s.stairs, "elevators": s.lifts,
                "rooms": s.rooms, "fixtures": s.fixtures, "symbols": s.symbols, **({"structures": s.structures} if s.structures else {}), "dims": s.dims, **s.extra, "notes": NOTES}


NOTES = {"walls": "a-b is the centre line, flat ends; the union of all rectangles is the poche. Walls run through their doors. h = own height of a wall that does not reach the ceiling.",
         "areas": "area_printed of offices = area_gross (to wall centre lines and the outer facade line, whole m2); of all other rooms the net area between the wall faces without columns, one decimal (area_rule tells which).",
         "doors": "w = opening in the wall, leaf 80 mm narrower; hinge = pivot at the jamb on the face it opens to, open_to = free edge at 90 degrees.",
         "stairs": "flights lead from this storey to the next one; the ground floor needs 28 risers, the others 22. On the roof they are those that arrive from floor 4."}


# ------------------------------------------------------------------ what all storeys share
def ring_in(o, depth):
    """inner line of an outline whose edges have different depths"""
    n = len(o); L = []
    for i in range(n):
        a, b = np.array(o[i], float), np.array(o[(i + 1) % n], float); u = (b - a) / np.linalg.norm(b - a); L.append((a + np.array((-u[1], u[0])) * depth[i], u))
    out = []
    for i in range(n):
        (p, u), (q, v) = L[i - 1], L[i]; d = u[0] * v[1] - u[1] * v[0]; t = ((q - p)[0] * v[1] - (q - p)[1] * v[0]) / d; out.append(P3(p + u * t))
    return out


def grid_columns(s):
    for k in "23456": s.column(f"col-A{k}", GX[k], GY["A"], r=.30)                                    # round, in front of the curtain wall
    for k in "ABC": s.column(f"col-{k}1", GX["1"], GY[k], .50)
    s.column("col-D1", GX["1"], GY["D"], .50); s.column("col-D2", GX["2"], GY["D"], .50)
    for k in "BC": s.column(f"col-{k}2", GX["2"], GY[k], .50)
    for k in "56": s.column(f"col-B{k}", GX[k], GY["B"], .60); s.column(f"col-C{k}", GX[k], GY["C"], .50)


def core(s):
    """lifts, stairs A, toilets, shelter, shafts; second stairs at the end of the wing"""
    lv, g = s.level, s.level == "L00"
    s.h("A-S-W", "core", 8.70, 13.40, 19.00, .20); s.h("A-S-E", "core", 8.70, 23.10, 27.90, .20); s.v("A-W", "core", 13.50, 8.60, 15.50, .20); s.h("A-N", "core", 15.40, 9.95, 16.80, .20)
    s.v("A-wc-E", "core", 18.90, 8.60, 11.40, .20); s.h("A-lift-front", "core", 9.30, 18.80, 23.30, .20); s.v("A-lift-mid", "core", 21.05, 9.20, 11.40, .20); s.v("A-lift-E", "core", 23.20, 8.60, 11.40, .20)
    s.v("A-shelter-W", "mamad", 18.95, 11.40, 15.30, .30); s.h("A-shelter-S", "mamad", 11.55, 18.80, 23.30, .30); s.v("A-shelter-E", "mamad", 23.15, 11.40, 15.30, .30)
    s.v("A-stairs-W", "core", 24.90, 8.60, 15.30, .20); s.v("A-stairs-E", "core", 27.80, 8.60, 15.30, .20)
    s.h("A-riser-S", "shaft", 13.35, 23.30, 24.80, .10); s.h("A-riser-N", "shaft", 14.30, 23.30, 24.80, .10)
    # toilets
    s.h("A-wc-mid", "wc", 10.95, 13.60, 18.80, .10); s.v("A-wca-E", "wc", 15.55, 8.80, 10.90, .10); s.v("A-wcl-E", "wc", 17.75, 8.80, 10.90, .10); s.v("A-wcm-W", "wc", 16.65, 11.00, 15.30, .10); s.h("A-clean-N", "shaft", 10.05, 17.80, 18.80, .10)
    cub = dict(h=2.05, cubicle=True); s.h("A-wcf-cub-front", "wc", 13.75, 13.60, 16.60, .03, **cub); s.h("A-wcm-cub-front", "wc", 13.75, 16.70, 18.80, .03, **cub)
    for i, x in enumerate((14.60, 15.60)): s.v(f"A-wcf-cub-{i + 1}", "wc", x, 13.765, 15.30, .03, **cub)
    s.v("A-wcm-cub-1", "wc", 17.75, 13.765, 15.30, .03, **cub)
    s.door("A-d-wcl", "wc", "A-S-W", (16.65, 8.70), .95, 1, "a", leaf="door"); s.door("A-d-wca", "wc", "A-wca-E", (15.55, 10.20), .90, -1, "b", leaf="door"); s.door("A-d-wcf", "wc", "A-wc-mid", (16.10, 10.95), .80, 1, "a", leaf="door")
    s.door("A-d-wcm", "wc", "A-wc-mid", (17.20, 10.95), .80, 1, "a", leaf="door"); s.door("A-d-clean", "single", "A-wcl-E", (17.75, 9.40), .80, 1, "b", h=2.10, leaf="door")
    for i, x in enumerate((14.10, 15.10, 16.10)): s.door(f"A-wcf-d-cub-{i + 1}", "wc", "A-wcf-cub-front", (x, 13.75), .70, 1, "a", h=2.0, leaf="cubicle")
    for i, x in enumerate((17.22, 18.28)): s.door(f"A-wcm-d-cub-{i + 1}", "wc", "A-wcm-cub-front", (x, 13.75), .70, 1, "a", h=2.0, leaf="cubicle")
    for x in (14.10, 15.10, 16.10): s.item("wc_pan", (x, 14.99), 180, "A-wcf")
    for x in (17.22, 18.28): s.item("wc_pan", (x, 14.99), 180, "A-wcm")
    for y in (11.75, 12.65): s.item("basin_counter", (13.84, y), 270, "A-wcf", (.90, .44)); s.item("mirror_wall", (13.62, y), 270, "A-wcf", (.90, .03), assumed=True)
    s.symbol("vanity_counter", 13.60, 11.30, 14.06, 13.10, "A-wcf")
    for y in (12.15, 13.0): s.item("basin_counter", (16.94, y), 270, "A-wcm", (.80, .44)); s.item("mirror_wall", (16.72, y), 270, "A-wcm", (.80, .03), assumed=True)
    s.symbol("vanity_counter", 16.70, 11.70, 17.16, 13.45, "A-wcm")
    for y in (11.75, 12.60): s.item("urinal", (18.62, y), 90, "A-wcm")
    s.item("wc_pan", (13.96, 10.42), 270, "A-wca", (.37, .70)); s.item("grab_bars", (13.96, 10.42), 270, "A-wca", (.76, .64)); s.item("basin_acc", (13.84, 9.12), 270, "A-wca")
    # lifts
    for i, (x0, x1) in enumerate(((19.00, 20.95), (21.15, 23.10))):
        m = (x0 + x1) / 2; s.lifts.append(dict(id=f"E{i + 1}", shaft=[P3(p) for p in ((x0, 9.40), (x1, 9.40), (x1, 11.40), (x0, 11.40))], car=[P3(p) for p in ((x0 + .20, 9.50), (x1 - .20, 9.50), (x1 - .20, 10.95), (x0 + .20, 10.95))], door=[P3((m - .55, 9.20)), P3((m + .55, 9.20))], wall="A-lift-front"))
        if lv != "L05": s.door(f"d-E{i + 1}", "elevator", "A-lift-front", (m, 9.30), 1.10, lift=f"E{i + 1}")
    # shelter, lobby in front of it, cupboards
    s.door("A-d-shelter", "shelter", "A-shelter-E", (23.15, 12.35), .91, -1, "a"); s.door("A-d-lobby", "single", "A-S-E", (24.05, 8.70), 1.10, 1, "a"); s.door("A-d-stairs", "single", "A-stairs-W", (24.90, 9.60), 1.10, -1, "b")
    s.door("A-d-elec", "double", "A-riser-S", (24.05, 13.35), 1.20, -1, h=2.10, leaf="cupboard")
    s.item("fire_cabinet", (23.44, 10.60), 270, "A-lobby", (.90, .28)); s.item("mamad_filter", (19.40, 12.10), 270, "A-shelter")
    # stairs
    for id in ("A-stairs", "B-stairs"): stairs(s, id, 14 if g else 11, 14 if lv == "L01" else None)
    s.h("B-S", "core", 21.30, 9.95, 16.80, .20); s.v("B-W", "core", 10.05, 21.20, 24.00, .20); s.door("B-d-stairs", "single", "B-W", (10.05, 22.30), 1.10, -1, "a")
    for id, kind, p, he, en, m in (("A-shelter", "mamad", (21, 13.4), 'ממ"מ', "Shelter", {}), ("A-stairs", "stairs", (26.3, 9.4), "מדרגות א", "Stairs A", {}), ("B-stairs", "stairs", (10.9, 21.8), "מדרגות ב", "Stairs B", {}), ("A-lobby", "lobby", (24.0, 11.4), "מבואה מוגנת", "Protected lobby", {}),
                                   ("A-wcl", "corridor", (16.6, 9.9), "מבואת שירותים", "WC lobby", dict(no_area=True)), ("A-wca", "wc_acc", (14.7, 9.8), "שירותי נכים", "Accessible WC", {}), ("A-wcf", "wc_f", (15.3, 12.4), "שירותי נשים", "WC women", {}), ("A-wcm", "wc_m", (17.8, 12.9), "שירותי גברים", "WC men", {}),
                                   ("A-clean", "utility", (18.3, 9.4), "ניקיון", "Cleaner", dict(no_area=True)), ("S1", "shaft", (24.0, 14.8), "פיר", "Riser", {}), ("S2", "shaft", (18.3, 10.5), "פיר", "Riser", {}), ("A-elec", "utility", (24.0, 13.8), "ארון חשמל", "Electrical cupboard", dict(no_area=True))):
        s.room(id, kind, p, he, en, **m)
    if not g: s.holes += [[P3(p) for p in e["shaft"]] for e in s.lifts] + [[P3(p) for p in q] for q in (((23.30, 14.35), (24.80, 14.35), (24.80, 15.30), (23.30, 15.30)), ((17.80, 10.10), (18.80, 10.10), (18.80, 10.90), (17.80, 10.90)))]


STAIR = {"A-stairs": dict(o=(25.00, 13.94), u=(0, -1), w=1.25, well=.20, L=(5.14, 1.36), flip=False), "B-stairs": dict(o=(15.44, 24.00), u=(-1, 0), w=1.20, well=.20, L=(5.29, 1.36), flip=False)}
GOING = .28


def stairs(s, id, n, below=None):
    """two flights of n risers; o = corner of the half landing, u = away from it, the arriving flight starts there"""
    q = STAIR[id]; o, u = np.array(q["o"], float), np.array(q["u"], float); v = np.array((-u[1], u[0])); w, k, run = q["w"], q["well"], (n - 1) * GOING; P = lambda a, b: P3(o + u * a + v * b)
    up = [[P(run - i * GOING, w + k), P(run - i * GOING, 2 * w + k)] for i in range(n)]; dn = [[P(i * GOING, 0), P(i * GOING, w)] for i in range(n)]; W = 2 * w + k; far, half = q["L"]
    e = .075; s.stairs.append(dict(id=id, poly=ring(Polygon([P(-half, 0), P(far, 0), P(far, W), P(-half, W)])), risers=2 * n, direction_up=[int(c) for c in -u],
        flights=[dict(treads=up, up=[int(c) for c in -u], risers=n, going=GOING, width=w), dict(treads=dn, up=[int(c) for c in u], risers=n, going=GOING, width=w)],
        landing=ring(Polygon([P(-half, 0), P(0, 0), P(0, W), P(-half, W)])), well=ring(Polygon([P(0, w), P(run, w), P(run, w + k), P(0, w + k)])),
        rails=[[P(run + .3, W - e), P(-half + e, W - e), P(-half + e, e), P(run + .3, e)], [P(run, w + k - e), P(e, w + k - e), P(e, w + e), P(run, w + e)]]))
    if s.level == "L00": return
    b = below or n; rb = (b - 1) * GOING; s.holes.append(ring(Polygon([P(-half, 0), P(rb, 0), P(rb, w + k / 2), P(run, w + k / 2), P(run, W), P(-half, W)])))


def shell(s):
    """the solid outer walls; returns the way from a coordinate to the place along each punched run"""
    N = lambda x: NE[0] - x; Y = lambda y: y - RE[1]; X = lambda x: RE[0] - x; V = lambda y: NW[1] - y
    s.wall("X-W", "ext_solid", (.15, 24.30), (.15, 0), .30); s.wall("X-N", "ext_solid", (XE(15.30), 15.45), (16.80, 15.45), .30); s.wall("X-WE", "ext_solid", (16.95, 15.30), (16.95, 24.30), .30); s.wall("X-WN", "ext_solid", (17.10, 24.15), (0, 24.15), .30)
    return N, Y, X, V


def east(s): L = math.dist(SE, (XE(15.30), 15.30)); s.run("E", "curtain", "E", SE, (XE(15.30), 15.30), [.03] + [M * k for k in range(1, 12)] + [L - .03])


def balconies(s, off_wing, off_main):
    for i, (x0, y0, x1, y1, off, pts) in enumerate(((17.10, 17.90, 18.70, 21.10, off_wing, ((17.10, 17.925), (18.675, 17.925), (18.675, 21.075), (17.10, 21.075))), (35.20, 15.60, 39.90, 17.20, off_main, ((39.875, 15.60), (39.875, 17.175), (35.225, 17.175), (35.225, 15.60))))):
        for k, (a, b) in enumerate(zip(pts, pts[1:])): s.wall(f"X-rail-{i + 1}{'abc'[k]}", "parapet", a, b, .05, h=1.10)
        s.room(f"balcony-{i + 1}", "balcony_assigned", ((x0 + x1) / 2, (y0 + y1) / 2), "מרפסת", "Balcony", office=off, poly=[(x0, y0), (x1, y0), (x1, y1), (x0, y1)])


OUTLINE = [SW, SE, NE, RE, NW2, NW]
INNER = ring_in(OUTLINE, [CURT, CURT, SOLID, SOLID, SOLID, SOLID])
SLAB_TYP = [SW, SE, NE, (39.90, 15.60), (39.90, 17.20), (35.20, 17.20), (35.20, 15.60), RE, (17.10, 17.90), (18.70, 17.90), (18.70, 21.10), (17.10, 21.10), NW2, NW]


def office_floor(level, applies, off_wing, off_main):
    s = Storey(level, applies); core(s); grid_columns(s); N, Y, X, V = shell(s)
    s.run("S", "curtain", "S", (.30, 0), SE, [.03] + [M * k - .30 for k in range(1, 31)] + [41.55 - .03]); east(s)
    s.run("N", "punched", "N", NE, RE, windows=[(N(x), w, *r) for x, w, *r in ((41.85, 1.40), (39.15, 1.40), (33.75, 1.40), (31.05, 1.40), (28.70, 1.00), (26.35, 1.40, 2.10, 3.10, "fixed"), (21.05, 1.10, 1.0, 2.1), (17.95, .60, 1.60, 2.20))], doors=[dict(id="X-d-balcony-2", at=N(36.45), w=1.80, kind="sliding", office=off_main)], wall="X-N")
    s.run("E_wing", "punched", "E", RE, NW2, windows=[(Y(16.85), 1.40), (Y(20.45), .90), (Y(22.70), 1.40, 2.10, 3.10, "fixed")], doors=[dict(id="X-d-balcony-1", at=Y(18.95), w=1.80, kind="sliding", office=off_wing)], wall="X-WE")
    s.run("N_wing", "punched", "N", NW2, NW, windows=[(X(11.0), .80), (X(9.10), .90), (X(5.40), 1.40), (X(2.70), 1.40)], wall="X-WN")
    s.run("W", "punched", "W", NW, SW, windows=[(V(2.70 * k), 1.40) for k in range(1, 9)], wall="X-W")
    # service rooms between wing corridor and core
    s.h("K-S", "partition", 8.70, 9.975, 13.40, .15); s.h("K-mid", "partition", K_MID[level], 10.125, 13.40, .10)
    balconies(s, off_wing, off_main); return s


def close(s): return s.finish(OUTLINE, INNER, SLAB_TYP)


# ------------------------------------------------------------------ the storeys
def floor1():
    """seven offices"""
    s = office_floor("L01", ["L01"], "L01-07", "L01-05")
    d, c = "demising", .15
    s.v("C-wing-W", d, 8.10, 6.675, 24.00, c); s.h("C-S", d, 6.75, .30, 34.575, c); s.v("C-E", d, 34.50, 6.675, 9.415, c); s.h("C-N", d, 8.70, 27.90, 34.575, c); s.h("L01-w-4-5", d, 9.34, 34.425, XE(9.34, CURT), c); s.v("C-wing-E", d, 10.05, 8.625, 21.20, c)
    for x, a, b in ((10.80, 1, 2), (21.60, 2, 3), (32.40, 3, 4)): s.v(f"L01-w-{a}-{b}", d, x, .20, 6.75, c)
    kitchen(s)
    for id, w, at, side, hinge in (("01", "C-S", (9.30, 6.75), -1, "a"), ("02", "C-S", (12.30, 6.75), -1, "a"), ("03", "C-S", (23.10, 6.75), -1, "a"), ("04", "C-E", (34.50, 7.70), -1, "a"), ("05", "C-N", (29.60, 8.70), 1, "a"), ("06", "C-wing-W", (8.10, 10.90), 1, "a"), ("07", "C-wing-E", (10.05, 16.70), -1, "b")):
        s.door(f"L01-d-{id}", "single", w, at, 1.10, side, hinge, office=f"L01-{id}")
    for id, p in (("01", (5.4, 3.4)), ("02", (16.2, 3.6)), ("03", (27.0, 3.6)), ("04", (37.6, 4.2)), ("05", (36.0, 12.4)), ("06", (4.2, 15.2)), ("07", (13.4, 18.6))): s.room(f"L01-{id}", "office", p, f"משרד {int(id)}", f"Office {int(id)}", no=str(int(id)))
    corridor(s, "L01", 34.425); return close(s)


K_MID = dict(L01=12.00, L02=11.20, L04=12.00)


def kitchen(s, wall="C-wing-E"):
    """kitchenette and, behind it, the IT room (floors 1 and 4) or a meeting room for all (floors 2 and 3)"""
    s.door("K-d-kitchen", "single", wall, (10.05, 9.80), .90, -1, "b", h=2.10, leaf="door"); s.room("K-kitchen", "utility", (11.6, 10.0), "מטבחון", "Kitchenette")
    if s.level == "L02": s.door("K-d-meeting", "single", wall, (10.05, 12.00), .90, -1, "a", h=2.10, leaf="door"); s.room("K-meeting", "meeting", (11.8, 13.3), "חדר ישיבות", "Meeting room"); s.item("table_meeting", (11.75, 13.45), 90, "K-meeting", (2.80, 1.10)); [s.item("chair_meeting", (11.75 + k * .86, 13.45 + y), 270 if k > 0 else 90, "K-meeting") for k in (-1, 1) for y in (-.95, -.32, .32, .95)]
    else: s.door("K-d-it", "single", wall, (10.05, 13.40), .90, -1, "a", h=2.10, leaf="door"); s.room("K-it", "utility", (11.8, 13.7), "חדר תקשורת", "IT room")
    s.item("kitchen_counter", (13.075, 9.98), 90, "K-kitchen", (2.40, .65)); s.item("fridge", (12.44, 9.10), 0, "K-kitchen")


def corridor(s, lv, x1):
    """corridor, its part in the wing and the lift lobby are one space, divided on the plan by lines without a wall"""
    s.cuts += [((18.80, 6.825), (18.80, 8.60)), ((23.30, 6.825), (23.30, 8.60))]
    s.room(f"{lv}-corridor-W", "corridor", (14.5, 7.7), "מסדרון", "Corridor", label=(13.2, 7.7)); s.room(f"{lv}-corridor-E", "corridor", (26.0, 7.7), "מסדרון", "Corridor", label=(28.6, 7.7)); s.room(f"{lv}-lobby", "lobby", (21.0, 8.0), "מבואת מעליות", "Lift lobby")


def floor2():
    """four offices; floor 3 is the same"""
    s = office_floor("L02", ["L02", "L03"], "L02-04", "L02-03"); d, c = "demising", .15
    s.v("C-wing-W", d, 8.10, 6.675, 24.00, c); s.h("C-S", d, 6.75, 8.025, 32.475, c); s.v("C-E", d, 32.40, .20, 8.775, c); s.h("C-N", d, 8.70, 27.90, 32.475, c); s.v("C-wing-E", d, 10.05, 8.625, 21.20, c); s.v("L02-w-1-2", d, 16.20, .20, 6.75, c)
    kitchen(s)
    for id, w, at, side, hinge in (("01", "C-S", (10.60, 6.75), -1, "a"), ("02", "C-S", (18.00, 6.75), -1, "a"), ("03", "C-E", (32.40, 7.70), -1, "a"), ("04", "C-wing-E", (10.05, 16.70), -1, "b")): s.door(f"L02-d-{id}", "single", w, at, 1.10, side, hinge, office=f"L02-{id}")
    for id, p in (("01", (4.6, 4.2)), ("02", (24.3, 3.6)), ("03", (38.0, 7.6)), ("04", (13.4, 18.6))): s.room(f"L02-{id}", "office", p, f"משרד {int(id)}", f"Office {int(id)}", no=str(int(id)))
    corridor(s, "L02", 32.325); return close(s)


def floor4():
    """one tenant: only the lift lobby is common, closed by a glass wall"""
    s = office_floor("L04", ["L04"], "L04-01", "L04-01"); s.v("C-wing-E", "demising", 10.05, 8.625, 15.30, .15); kitchen(s)
    s.h("C-glass", "partition_glass", 6.75, 18.85, 24.95, .10); s.v("C-lobby-W", "demising", 18.90, 6.80, 8.60, .10); s.v("C-lobby-E", "demising", 24.90, 6.80, 8.60, .10)
    s.door("L04-d-01", "double", "C-glass", (21.05, 6.75), 1.80, -1, office="L04-01")
    s.room("L04-01", "office", (30.5, 6.4), "משרד 1", "Office 1", no="1"); s.room("L04-lobby", "lobby", (21.0, 8.0), "מבואת מעליות", "Lift lobby"); return close(s)


def ground():
    s = Storey("L00"); core(s); grid_columns(s); N, Y, X, V = shell(s); x0, x1, dp = ENTRY
    st = lambda a, b: [.03] + [M * k - a for k in range(1, 32) if a + .2 < M * k < b - .2] + [b - a - .03]
    s.run("S_west", "curtain", "S", (.30, 0), (x0, 0), st(.30, x0), doors=[dict(id="X-d-cafe", at=8.775 - .30, w=1.80, kind="double", swing=-1, h=2.40, room="cafe")])
    s.run("S_recess_W", "recessed", "E", (x0, 0), (x0, dp), [.03, dp - .03]); s.run("S_recess", "recessed", "S", (x0, dp), (x1, dp), [.03, M, 2 * M, 3 * M, x1 - x0 - .03], doors=[dict(id="X-d-main", at=2 * M, w=2.40, kind="sliding", h=2.50, room="lobby", note="main entrance, automatic sliding door")])
    s.run("S_recess_E", "recessed", "W", (x1, dp), (x1, 0), [.03, dp - .03])
    s.run("S_east", "curtain", "S", (x1, 0), SE, st(x1, SE[0]), doors=[dict(id="X-d-shop-1", at=29.025 - x1, w=1.80, kind="double", h=2.40, room="shop-1"), dict(id="X-d-shop-2", at=37.125 - x1, w=1.80, kind="double", h=2.40, room="shop-2")])
    east(s)
    hi = lambda x, w: (N(x), w, 3.0, 4.0, "fixed")
    s.run("N", "punched", "N", NE, RE, windows=[hi(39.15, 1.40), hi(33.75, 1.40), hi(28.70, 1.0), (N(26.35), 1.40, 2.60, 3.80, "fixed"), (N(21.05), 1.10, 1.0, 2.1), (N(17.95), .60, 1.60, 2.20)],
          doors=[dict(id="X-d-bikes", at=N(42.2), w=1.80, kind="double", h=2.40, room="bikes"), dict(id="X-d-pumps", at=N(36.45), w=1.80, kind="double", h=2.40, room="pumps"), dict(id="X-d-electric", at=N(31.05), w=1.80, kind="double", h=2.40, room="electric")], wall="X-N")
    s.run("E_wing", "punched", "E", RE, NW2, windows=[(Y(16.85), 1.40), (Y(19.55), 1.40), (Y(22.70), 1.40, 2.60, 3.80, "fixed")], wall="X-WE", head=3.2)
    s.run("N_wing", "punched", "N", NW2, NW, windows=[(X(9.10), .90), (X(5.40), 1.40, 3.0, 4.0), (X(2.70), 1.40, 3.0, 4.0)], doors=[dict(id="X-d-exit-B", at=X(10.90), w=1.10, kind="single", h=2.12, note="fire exit of stairs B")], wall="X-WN")
    s.run("W", "punched", "W", NW, SW, windows=[(V(2.70 * k), 1.40, *(() if k < 5 else (3.0, 4.0))) for k in (1, 2, 3, 4, 5, 6, 7)], doors=[dict(id="X-d-waste", at=V(21.60), w=1.80, kind="double", h=2.40, room="waste")], wall="X-W", head=3.2)
    d, c = "demising", .15; p = "partition"
    s.v("C-wing-W", d, 8.10, 6.675, 24.00, c); s.h("C-S", d, 6.75, .30, 10.875, c); s.v("G-cafe-E", d, 10.80, .20, 6.825, c); s.v("G-hall-E", d, 25.65, .20, 8.60, c); s.h("C-N", d, 8.70, 27.90, 33.825, c); s.v("G-shops", d, 33.75, .20, 9.415, c); s.h("G-shop-N", d, 9.34, 33.675, XE(9.34, CURT), c); s.v("C-wing-E", d, 10.05, 8.625, 21.20, c); s.h("K-S", p, 8.70, 9.975, 13.40, .15); s.h("K-mid", p, 12.00, 10.125, 13.40, .10)
    s.v("G-elec-E", d, 32.40, 8.775, 15.30, c); s.v("G-bikes-W", d, 37.80, 9.415, 15.30, c); s.h("G-kitchen-N", d, 11.70, .30, 8.025, c); s.h("G-waste-S", d, 17.55, .30, 8.025, c); s.v("G-corr", "partition_glass", 10.80, 6.825, 8.625, .10)
    s.door("G-d-cafe", "double", "G-cafe-E", (10.80, 4.70), 1.60, 1, office=None); s.door("G-d-kitchen", "single", "C-S", (4.20, 6.75), 1.00, 1, "a", h=2.10); s.door("G-d-kitchen-2", "single", "C-wing-W", (8.10, 10.60), 1.00, 1, "a", h=2.10)
    s.door("G-d-store", "single", "C-wing-W", (8.10, 13.30), 1.00, 1, "a", h=2.10); s.door("G-d-waste", "single", "C-wing-W", (8.10, 18.60), 1.00, 1, "a", h=2.10); s.door("G-d-manage", "single", "C-wing-E", (10.05, 16.70), 1.00, -1, "b", h=2.10); s.door("G-d-corr", "glass", "G-corr", (10.80, 7.70), .95, 1, "a")
    s.door("K-d-kitchen", "single", "C-wing-E", (10.05, 10.20), .90, -1, "b", h=2.10, leaf="door"); s.door("K-d-it", "single", "C-wing-E", (10.05, 13.40), .90, -1, "a", h=2.10, leaf="door")
    for id, kind, q, he, en, m in (("cafe", "retail", (5.2, 3.2), "בית קפה", "Café", dict(use="cafe", front=["S", "W"])), ("cafe-kitchen", "utility", (4.2, 9.6), "מטבח", "Kitchen", dict(part_of="cafe")), ("store", "utility", (4.2, 14.5), "מחסן", "Storage", {}), ("waste", "utility", (4.6, 20.4), "חדר אשפה", "Waste room", {}),
                                   ("corridor", "corridor", (9.1, 16.0), "מסדרון", "Corridor", {}), ("lobby", "lobby", (14.4, 4.4), "לובי כניסה", "Entrance lobby", {}), ("shop-1", "retail", (29.6, 5.0), "חנות 1", "Shop 1", dict(use="shop", front=["S"], no="1")), ("shop-2", "retail", (38.2, 5.0), "חנות 2", "Shop 2", dict(use="shop", front=["S", "E"], no="2")),
                                   ("electric", "utility", (30.1, 12.0), "חדר חשמל", "Electrical room", {}), ("pumps", "utility", (35.1, 12.2), "חדר משאבות", "Pump room", {}), ("bikes", "utility", (40.6, 12.3), "חדר אופניים", "Bicycle room", dict(use="bicycles")), ("management", "management", (13.4, 18.6), "משרד ניהול", "Building management", {}),
                                   ("K-kitchen", "utility", (11.9, 10.4), "מלתחה", "Changing room", {}), ("K-it", "utility", (11.8, 13.7), "חדר תקשורת", "IT room", {})): s.room(id, kind, q, he, en, **m)
    o = [SW, (x0, 0), (x0, dp), (x1, dp), (x1, 0), SE, NE, RE, NW2, NW]; return s.finish(o, ring_in(o, [CURT] * 6 + [SOLID] * 4), OUTLINE)


def roof():
    """stair and lift overruns, plant behind a screen, a small terrace; the rest is gravel"""
    s = Storey("L05"); h = dict(h=HROOF); D = .20; o = OUTLINE; rim = ring_in(o, [D / 2] * 6)
    for i, (a, b) in enumerate(((0, 1), (1, 2), (3, 4), (5, 0))): s.wall(f"R-parapet-{i + 1}", "parapet", *ends(rim[a], rim[b], D / 2), D, h=1.10) if i != 2 else s.v("R-parapet-3", "parapet", 17.00, 15.40, 21.20, D, h=1.10)
    s.h("R-parapet-N1", "parapet", 15.50, 27.90, 44.56, D, h=1.10); s.h("R-parapet-N2", "parapet", 15.50, 17.00, 18.80, D, h=1.10); s.h("R-parapet-NW", "parapet", 24.20, .20, 9.95, D, h=1.10)
    # head house over lifts, shelter and stairs A
    s.h("R-lift-S", "ext_solid", 9.30, 18.80, 23.30, .20, **h); s.h("R-A-S", "ext_solid", 8.70, 23.10, 27.90, .20, **h); s.v("R-A-W", "ext_solid", 18.90, 9.20, 15.60, .20, **h); s.v("R-A-E", "ext_solid", 27.80, 8.60, 15.60, .20, **h); s.h("R-A-N", "ext_solid", 15.45, 18.80, 27.90, .30, **h)
    s.v("A-lift-E", "core", 23.20, 8.80, 15.30, .20); s.v("A-lift-mid", "core", 21.05, 9.40, 11.40, .20); s.h("R-lift-N", "core", 11.50, 19.00, 23.10, .20); s.v("A-stairs-W", "core", 24.90, 8.80, 15.30, .20); s.h("A-riser-S", "shaft", 13.35, 23.30, 24.80, .10)
    # head house over stairs B
    s.h("B-S", "ext_solid", 21.30, 9.95, 17.10, .20, **h); s.v("B-W", "ext_solid", 10.05, 21.20, 24.30, .20, **h); s.h("R-B-N", "ext_solid", 24.15, 9.95, 17.10, .30, **h); s.v("R-B-E", "ext_solid", 16.95, 21.20, 24.30, .30, **h)
    s.door("A-d-stairs", "single", "A-stairs-W", (24.90, 9.60), 1.10, 1, "a"); s.door("R-d-terrace", "single", "R-A-S", (24.05, 8.70), 1.10, -1, "a"); s.door("R-d-machine", "single", "A-lift-E", (23.20, 12.40), .90, 1, "a", h=2.10); s.door("B-d-stairs", "single", "B-W", (10.05, 22.30), 1.10, 1, "a")
    for i, (x0, x1) in enumerate(((19.00, 20.95), (21.15, 23.10))):
        m = (x0 + x1) / 2; s.lifts.append(dict(id=f"E{i + 1}", shaft=[P3(p) for p in ((x0, 9.40), (x1, 9.40), (x1, 11.40), (x0, 11.40))], car=[P3(p) for p in ((x0 + .20, 9.50), (x1 - .20, 9.50), (x1 - .20, 10.95), (x0 + .20, 10.95))], door=[P3((m - .55, 9.20)), P3((m + .55, 9.20))], wall="R-lift-S", overrun=True, note="shaft head: no landing on the roof"))
    for id in ("A-stairs", "B-stairs"): stairs(s, id, 11); s.stairs[-1]["note"] = "arrives from floor 4; nothing leads further up"
    s.holes += [[P3(p) for p in e["shaft"]] for e in s.lifts]
    # terrace with its railing, plant area with its screen (both lower than a room: they do not bound rooms by themselves, their floors are given)
    x0, x1, y0 = TERRACE
    for k, (a, b) in enumerate((((x0, 8.60), (x0, y0)), ((x0, y0), (x1, y0)), ((x1, y0), (x1, 8.60)))): s.wall(f"R-rail-{'abc'[k]}", "parapet", a, b, .05, h=1.10, glass=True)
    px0, px1, py0, py1 = PLANT
    s.h("R-screen-S", "parapet", py0, px0 - .05, px1 + .05, .10, h=2.00, screen=True); s.h("R-screen-N", "parapet", py1, px0 - .05, px1 + .05, .10, h=2.00, screen=True); s.v("R-screen-W", "parapet", px0, py0, py1, .10, h=2.00, screen=True); s.v("R-screen-E", "parapet", px1, py0, py1, .10, h=2.00, screen=True)
    ins = Polygon(ring_in(o, [D] * 6)); houses = unary_union([box(18.80, 9.20, 23.20, 15.60), box(23.10, 8.60, 27.90, 15.60), box(9.95, 21.20, 17.10, 24.30)]); deck = box(x0 - .025, y0 - .025, x1 + .025, 8.60).difference(houses); plant = box(px0 - .05, py0 - .05, px1 + .05, py1 + .05)
    gravel = ins.difference(unary_union([houses, deck, plant])); g = max(polys(gravel), key=lambda q: q.area)
    s.room("roof-terrace", "terrace", (21.4, 6.2), "מרפסת גג", "Roof terrace", poly=deck.exterior.coords[:-1]); s.room("roof-plant", "utility", (35.6, 12.0), "אזור מערכות", "Plant area", poly=[(px0 + .05, py0 + .05), (px1 - .05, py0 + .05), (px1 - .05, py1 - .05), (px0 + .05, py1 - .05)], open_air=True)
    s.room("roof-gravel", "utility", (8.0, 12.6), "גג חצץ", "Gravel roof", poly=g.exterior.coords[:-1], holes=[ring(Polygon(i)) for i in g.interiors], open_air=True, no_area=True, note="not for walking on")
    for id, kind, p, he, en, m in (("A-stairs", "stairs", (26.3, 9.4), "מדרגות א", "Stairs A", {}), ("B-stairs", "stairs", (10.9, 21.8), "מדרגות ב", "Stairs B", {}), ("A-lobby", "lobby", (24.0, 11.4), "מבואה", "Lobby", {}), ("machine", "utility", (21.0, 13.4), "חדר מכונות", "Machine room", {}), ("S1", "shaft", (24.0, 14.4), "פיר", "Riser", {})): s.room(id, kind, p, he, en, **m)
    for i, x in enumerate((px0 + 1.55, px0 + 3.35, px0 + 5.15, px0 + 6.95)): s.structures.append(dict(id=f"vrf-{i + 1}", kind="tech", poly=[P3(p) for p in ((x - .65, py1 - 1.45), (x + .65, py1 - 1.45), (x + .65, py1 - .65), (x - .65, py1 - .65))], z0=.10, z1=1.80))
    s.structures.append(dict(id="ahu", kind="tech", poly=[P3(p) for p in ((px0 + 1.0, py0 + .8), (px0 + 5.2, py0 + .8), (px0 + 5.2, py0 + 2.4), (px0 + 1.0, py0 + 2.4))], z0=.10, z1=1.90)); s.structures.append(dict(id="tank", kind="tank", c=P3((px1 - 1.4, py0 + 1.7)), r=.85, z0=.10, z1=1.95))
    for i in range(5): s.structures.append(dict(id=f"pv-{i + 1}", kind="pv", poly=[P3(p) for p in ((1.6, 10.0 + 2.3 * i), (7.4, 10.0 + 2.3 * i), (7.4, 11.1 + 2.3 * i), (1.6, 11.1 + 2.3 * i))], modules=5, tilt=14, faces="S", z0=.20, z1=.48))
    s.structures.append(dict(id="walkway", kind="walkway", path=[P3(p) for p in ((9.6, 22.3), (9.0, 22.3), (9.0, 8.3), (18.6, 8.3))], w=.60, z0=0, z1=.03)); s.extra["z_datum"] = 19.20
    return s.finish(o, ring_in(o, [D] * 6), o)


TERRACE = (18.90, 29.70, 3.00)          # x from, to, y from (up to the head house)
PLANT = (30.90, 41.90, 9.60, 14.60)     # screen lines: x from, to, y from, to


# ------------------------------------------------------------------ the files around the plans
def write(path, o):
    path.parent.mkdir(parents=True, exist_ok=True); rows = []
    for k, v in o.items():
        t = json.dumps(v, ensure_ascii=False, separators=(", ", ": "))
        if isinstance(v, list) and v and isinstance(v[0], dict): t = "[\n  " + ",\n  ".join(json.dumps(e, ensure_ascii=False, separators=(", ", ": ")) for e in v) + "\n ]"
        rows.append(f" {json.dumps(k)}: {t}")
    path.write_text("{\n" + ",\n".join(rows) + "\n}\n")


def levels():
    L = []; z = 0.
    for id, h, role, plan, fac, he, en in LEVELS: L.append(dict(id=id, ffl=R3(z), h=h, role=role, plan=plan, facade=fac, name_he=he, name_en=en)); z += h
    top = L[-1]["ffl"]
    return dict(_doc="Heights in metres above the finished ground floor. Written by pipeline/plantest/hadas.py.", slab=SLAB, ceiling=CEIL, storey=H1, sidewalk=-.15, roof_balustrade_h=1.10,
                facade=dict(floor_transom_rel=0., spandrel_rel=[CEIL, H1], window_rel=[.90, 2.70], window_rel_L00=[.90, 3.20], door_transom=2.50, parapet_top=R3(top + 1.10), overrun_top=R3(top + HROOF)), levels=L)


PLACE = dict(lat=32.80, lon=34.99)


def frames():
    from pyproj import Transformer
    E, N = Transformer.from_crs(4326, 2039, always_xy=True).transform(PLACE["lon"], PLACE["lat"])
    return dict(units="m", building_frame=dict(origin="outer south-west corner, finished ground floor", x_bearing_deg=BEARING, y_bearing_deg=BEARING - 90), origin_local_EN=[0, 0], local_EN_origin=dict(**PLACE, itm_E0=R3(E), itm_N0=R3(N), itm_epsg=2039),
                plan_pixels=dict(raster="none", base_page=None, origin_px=[0, 0], m_per_px=.01), three_world="X=x, Y=z, Z=-y")


FLOORS = dict(L00=ground, L01=floor1, L02=floor2, L04=floor4, L05=roof)


def build_shell(level="L01"):
    """facade runs of a storey, for the section and the elevation"""
    s = FLOORS[level](); return dict(facade=s.facade, wing=next(f for f in s.facade if f["id"] == "E_wing"))


def build():
    """all storeys with their furniture"""
    import hadas_fit as fit
    F = {k: f() for k, f in FLOORS.items()}; me = sys.modules[__name__]
    for k, f in (("L00", fit.ground), ("L01", fit.floor1), ("L02", fit.floor2), ("L04", fit.floor4)): F[k].layouts = {a.id: {"plan": a.json()} for a in f(me)}
    import chains
    for s in F.values(): s.dims = chains.dims(me, s, [w for v in s.layouts.values() for w in v["plan"]["walls"]])      # the dimensions printed on the drawings
    return F


def main():
    a = argparse.ArgumentParser(); a.add_argument("--out", default=str(OUT)); a.add_argument("--quiet", action="store_true"); a.add_argument("--install", action="store_true", help="copy the truth into the building's data/, as if the plans had been read"); a = a.parse_args(); out = Path(a.out)
    if a.install:
        import shutil
        for f in sorted((out / "data").rglob("*.json")): g = out.parent / f.relative_to(out); g.parent.mkdir(parents=True, exist_ok=True); g.is_symlink() and g.unlink(); shutil.copy(f, g)
        print("copied to", out.parent / "data"); return
    F = build()
    for k, s in F.items():
        write(out / f"data/plan/{k}.json", s.json())
        if s.layouts: g = out / f"data/layouts/{k}.json"; g.parent.mkdir(parents=True, exist_ok=True); g.write_text("{\n" + ",\n".join(f" {json.dumps(i)}: {json.dumps(v, ensure_ascii=False)}" for i, v in s.layouts.items()) + "\n}\n")
        if not a.quiet: print(k, len(s.walls), "walls", len(s.rooms), "rooms", len(s.doors) + sum(len(f["doors"]) for f in s.facade), "doors", sum(len(f["windows"]) for f in s.facade), "windows |", ", ".join(f"{r['name_en']} {r['area_printed']}" for r in s.rooms if r["kind"] in ("office", "retail", "lobby", "terrace")))
    write(out / "data/levels.json", levels()); write(out / "data/frames.json", frames()); (out / "data/plan/registration.json").write_text("{}\n")


if __name__ == "__main__": main()
