#!/usr/bin/env python3
"""L02_build - writes data/plan/L02.json, data/layouts/L02.json and data/gaps/plans_L02.json from the numbers measured in L02_data.py and the
shared shell in common.json.  Run it again when common.json or the furniture catalogue changes.

    python3 pipeline/plan/L02_build.py [--audit] [--check] [--log] [--raw]        --raw: chairs exactly as drawn, input for L02_check.py --settle

What it does with the measured numbers
  walls      closes the joints (far face at corners, axis at T-joints, faces of columns and facade, mitre at the 20 degree bends)
  boxes      an edge drawn within 3.5 cm of a wall, column or facade face goes exactly onto it; desks within 3 cm of 1.60 x 0.80 get that size, moved at
             the free edge; cabinet strips are cut at partitions and columns that cross them and divided into units near the catalogue width
  storage    tall pieces are scaled as a whole ("s") to the drawn depth, 0.69 ... 1.26; deeper ones stand with the front on the drawn line.  Low ones of
             0.45-0.50 are cabinet_low, all others desk_return, the only low model that stretches in depth
  fixed      kitchen counters (0.65) stand with the back at the wall, reception desks (0.90) with the middle on the drawn middle (moved only out of walls)
  ends       a strip loses at its end what the real footprint of a neighbour takes
  monitors   one per black laptop symbol, on the desk that carries the symbol, in front of the chair of that desk, clear of columns
  chairs     at the drawn place; D.NUDGE holds the few centimetres (for seven chairs also a scale) that keep the real models clear of drawers, cable
             trays, table frames and each other
  zones      closed rooms from the partitions, parts of the open space from L02_data
Keys beyond the contract: "drawn" = box on the page where the placement differs by more than 1 cm, "around" = column that stands in the piece (as drawn),
"run" = units of one strip, "sink" = drawn centre of the sink, "s" = scale of the model, "dia" = drawn diameter of a round table, "note".
Other layouts (open, exec, ...) that already stand in data/layouts/L02.json are kept."""
import json, math, sys
from pathlib import Path

import numpy as np
from shapely.geometry import LineString, Point, Polygon, box
from shapely.geometry.polygon import orient
from shapely.ops import split, unary_union

sys.path.insert(0, str(Path(__file__).resolve().parent))
import L02_data as D
import plantools as pt

LEVEL, PAGE = "L02", 18
OID = lambda no: f"{LEVEL}-{int(no):02d}"
DIR = {"E": (1., 0.), "W": (-1., 0.), "N": (0., 1.), "S": (0., -1.)}
ROT = {"N": 0, "W": 90, "S": 180, "E": 270}                         # a front that looks to N, W, S, E
GAP = .003                                                          # air between furniture and wall faces (no coplanar surfaces)
CAT = json.loads((pt.DATA / "furniture_catalog.json").read_text())    # lead's seed + measured values of the furniture teams (bbox, stretch, variants)
for f in sorted((pt.DATA / "furniture.d").glob("*.json")):
    for k, v in json.loads(f.read_text()).items():
        if isinstance(v, dict):
            CAT.setdefault(k, {}).update(v)
KIND = {"exec": "desk_exec", "own": "desk_bench", "bench": "desk_bench", "reception": "reception_desk", "kitchen": "kitchen_counter", "meeting": "table_meeting",
        "return": "desk_return", "panel": "acoustic_panel", "low": "", "cab": "", "tall": "", "shelf": ""}         # the last four: see storage()
STORE = ("return", "low", "cab", "tall", "shelf", "panel")
DESK = ("exec", "own", "bench")
UNIT = {"cabinet_low": (1.2, 1.7), "cabinet_tall": (1.0, 1.45), "shelf_wall": (1.6, 1.95), "desk_return": (1.1, 1.4), "acoustic_panel": (1.2, 1.45)}      # normal and largest width of one unit
TOP = {"desk_exec": .75, "desk_bench": .74}
RING = .675                                                         # chairs of the round tables: drawn at 0.655, where the real models touch each other
BENDS = [("L02-w-15-16", "L02-w-15-16b"), ("L02-w-16-17", "L02-w-16-17b"), ("L02-w-17-18", "L02-w-17-18b")]
BENDS_IN = {"16": [("a", "a2")], "7": [("b2", "b3")]}
LOG = []
RAW = "--raw" in sys.argv
r3 = lambda p: [round(float(c), 3) for c in p]


# ------------------------------------------------------------------------------------------------------------------------ walls
def unit(w):
    a, b = np.array(w["a"], float), np.array(w["b"], float)
    return (b - a) / np.linalg.norm(b - a)


def mitre(w1, w2, p):
    """end b of w1 and end a of w2 meet in p under a small angle: both run on until their outer corners coincide"""
    k = math.tan(math.acos(float(np.clip(unit(w1) @ unit(w2), -1, 1))) / 2)
    u, v = unit(w1), unit(w2)
    w1["b"], w2["a"] = r3(np.array(p) + u * k * w2["t"] / 2), r3(np.array(p) - v * k * w1["t"] / 2)


def close_facade(walls, ring):
    """a wall that meets a slanted facade runs on until its flat end has closed the wedge (everything outside `inner` is clipped later)"""
    for w in walls:
        for e, s in (("a", -1), ("b", 1)):
            p = np.array(w[e], float)
            for i in range(len(ring)):
                q, r = np.array(ring[i], float), np.array(ring[(i + 1) % len(ring)], float)
                d = (r - q) / np.linalg.norm(r - q)
                if min(abs(d)) < .05 or LineString([q, r]).distance(Point(p)) > .03:
                    continue
                c = abs(float(unit(w) @ d))
                f = c / max(1e-6, math.sqrt(1 - c * c))              # tangent of the deviation from square
                if .02 < f < 1.5:
                    w[e] = r3(p + s * unit(w) * w["t"] / 2 * f)


# ------------------------------------------------------------------------------------------------------------------------ plan
def build_plan():
    P = pt.load_level(LEVEL, own={})
    shared = {k: [pt.key_of(k, e) for e in P.get(k, [])] for k in pt.LISTS}
    for e in P["doors"] + P["walls"]:
        e.update(D.SHELL_FIX.get(e["id"], {}))
    W = []
    for line in D.DEMISING.strip().splitlines():
        i, *c, = line.split()[:5]
        of = [OID(o) for o in line.split()[5:]]
        c = list(map(float, c))
        W.append({"id": i, "kind": "demising", "a": c[:2], "b": c[2:], "t": .15, "office": of[0], **({"offices": of} if len(of) > 1 else {})})
    corner = {w["id"]: list(w["b"]) for w in W}
    W = pt.tidy_walls(W, P)
    by = {w["id"]: w for w in W}
    for a, b in BENDS:
        mitre(by[a], by[b], corner[a])
    close_facade(W, P["inner"])
    P["walls"] += W
    # entrance doors: clear width 1.10, leaf 1.03, drawn open at 90 degrees
    walls = {w["id"]: w for w in P["walls"]}
    for d in P["doors"]:
        if d["id"] in D.SHARED_ENTRANCES:
            d["office"] = OID(D.SHARED_ENTRANCES[d["id"]])
    for line in D.ENTRANCES.strip().splitlines():
        no, w, c, h, to = line.split()
        w = walls[w]
        c = np.array((float(c), w["a"][1]) if h in "EW" else (w["a"][0], float(c)))
        n = np.array(DIR[to])
        q = c + np.array(DIR[h]) * .515 + n * w["t"] / 2
        P["doors"].append({"id": f"{OID(no)}-entry", "kind": "single", "wall": w["id"], "c": r3(c), "w": 1.1, "h": 2.12, "hinge": r3(q), "open_to": r3(q + n * 1.03), "office": OID(no)})
    # rooms
    for no, area in D.AREAS.items():
        P["rooms"].append(pt.room_entry(P, OID(no), "office", f"משרד {no}", D.SEEDS[no], area, no=no))
    for i, kind, name, area, seed, cuts, more in D.ROOMS:
        P["rooms"].append(pt.room_entry(P, i, kind, name, seed, area, cuts=cuts, **more))
    L = pt.labels(LEVEL)
    for r in P["rooms"]:
        r.pop("area_printed_by_level", None)
        l = next((q["p"] for q in L if q["no"] and q["no"] == r.get("no")), None) or \
            next((q["p"] for q in L if not q["no"] and q["area"] == r.get("area_printed") and Polygon(r["poly"]).buffer(.3).contains(Point(q["p"]))), None)
        if l:
            r["label"] = l
        if r["id"] == "C-balcony-asg":
            r["office"] = OID(18)
    P["rooms"].sort(key=lambda r: (r["kind"] != "office", r["id"] if r["kind"] == "office" else ""))
    G = pt.gross_areas(P)
    for r in P["rooms"]:
        if r["kind"] not in pt.OUTSIDE:
            r["area_gross"] = G[r["id"]]
    # crossed boxes = fire hose cabinets above the kitchen counters
    for no, face, x0, x1, y0, y1 in D.FIRE:
        P["fixtures"].append({"id": "fire_cabinet", "p": r3((face + .127, (y0 + y1) / 2)), "rot": 270, "z": .25, "wd": [.9, .28], "room": OID(no), "uid": f"{OID(no)}.fire_cabinet.1",
                              "note": f"crossed box {x1 - x0:.2f} x {y1 - y0:.2f} at the wall, drawn over the kitchen counter: hung above the counter top (z)"})
    P["symbols"] += D.SYMBOLS
    # printed dimensions
    drawn = {(d["printed_cm"], tuple(d["a"])): d for d in pt.check_dims(P, LEVEL)}
    P["dims"] = []
    for q in pt.dims(LEVEL):
        if not q["printed_cm"]:
            continue
        d = drawn[q["printed_cm"], tuple(q["a"])]
        why = next((t for (cm, p), t in D.EXPLAINED.items() if cm == q["printed_cm"] and math.dist(p, q["a"]) < .1), None)
        P["dims"].append({"printed_cm": q["printed_cm"], "a": q["a"], "b": q["b"], "measured": q["measured"], "drawn_cm": d["measured"], "refs": d["refs"], **({"explained": why} if why else {})})
    for k in pt.LISTS:
        for e in P.get(k, []):
            e.pop("src", None)
    mine = {k: {pt.key_of(k, e) for e in P.get(k, [])} for k in pt.LISTS}
    drop = [i for k in pt.LISTS for i in shared[k] if i and i not in mine[k]]
    head = {"schema": "status-plan/1", "level": LEVEL, "applies_to": [LEVEL],
            "source": {"page": PAGE, "kind": "raster 300 dpi + vector dimensions; shell from common.json with its differences for L02", "built_by": "pipeline/plan/L02_build.py"}}
    keep = ("corners", "outline", "inner", "slab", "walls", "solids", "doors", "facade", "stairs", "elevators", "rooms", "fixtures", "symbols", "dims", "notes_level")
    old = P.get("notes", {})
    notes = {**(old if isinstance(old, dict) else {"shell": old}), **D.NOTES}
    P["notes_level"] = P.get("notes_level", []) + D.NOTES_LEVEL
    return {**head, **{k: P[k] for k in keep if k in P}, **({"remove": drop} if drop else {}), "notes": notes}


# ------------------------------------------------------------------------------------------------------------------------ layouts
def parse(text):
    """lines of L02_data.OFFICES -> [[keyword, value, ...], ...]"""
    num = lambda s: float(s) if s.lstrip("-").replace(".", "", 1).isdigit() else s
    return [[num(q) for q in l.split("#")[0].split()] for l in text.strip().splitlines() if l.split("#")[0].strip()]


class Faces:
    """visible axis-parallel faces of everything solid around an office"""
    def __init__(s, solid):
        s.solid, s.F = solid, []
        for g in pt._polys(solid):
            g = orient(g, 1.)
            for ring in (g.exterior, *g.interiors):
                c = list(ring.coords)
                for (ax, ay), (bx, by) in zip(c, c[1:]):             # the material lies on the left, the normal points to the right
                    if abs(ax - bx) < 2e-3 and abs(ay - by) > .04:
                        s.F.append((0, (ax + bx) / 2, min(ay, by), max(ay, by), 1 if by > ay else -1))
                    elif abs(ay - by) < 2e-3 and abs(ax - bx) > .04:
                        s.F.append((1, (ay + by) / 2, min(ax, bx), max(ax, bx), -1 if bx > ax else 1))

    def near(s, axis, v, lo, hi, normal, tol):
        """coordinate of the face that an edge at v (from lo to hi) stands against, or None"""
        c = {}
        for a, q, p0, p1, n in s.F:
            if a == axis and n == normal and abs(q - v) <= tol:
                o = min(hi, p1) - max(lo, p0)
                if o > 0:
                    k = next((k for k in c if abs(k - q) < 2e-3), q)
                    c[k] = c.get(k, 0) + o
        c = {k: o for k, o in c.items() if o > min(.15, .3 * (hi - lo))}
        return min(c, key=lambda k: abs(k - v) - .02 * c[k] / (hi - lo)) if c else None


def local(p, rot):
    c, s = math.cos(math.radians(rot)), math.sin(math.radians(rot))
    return (lambda x, y: ((x - p[0]) * c + (y - p[1]) * s, -(x - p[0]) * s + (y - p[1]) * c)), (lambda u, v: (p[0] + u * c - v * s, p[1] + u * s + v * c))


def quad(p, rot, w, d):
    f = local(p, rot)[1]
    return Polygon([f(-w / 2, -d / 2), f(w / 2, -d / 2), f(w / 2, d / 2), f(-w / 2, d / 2)])


def extent(id, s=1., wd=None):
    """[x0, y0, x1, y1] of a model around its origin, scaled and stretched as src/render/instancer.js does it"""
    c = CAT[id]
    (x0, y0), (x1, y1) = [q[:2] for q in c.get("bbox") or ((-c["size"][0] / 2, -c["size"][1] / 2), (c["size"][0] / 2, c["size"][1] / 2))]
    e = [s * v for v in (x0, y0, x1, y1)]
    if wd and c.get("stretch"):
        e[0], e[2] = -wd[0] / 2, wd[0] / 2
        if c["stretch"] == "wd":
            e[1], e[3] = -wd[1] / 2, wd[1] / 2
    return e


def foot(it):
    """footprint of the model as the renderer shows it"""
    x0, y0, x1, y1 = extent(it["id"], it.get("s", 1.), it.get("wd"))
    f = local(it["p"], it.get("rot", 0))[1]
    return Polygon([f(x0, y0), f(x1, y0), f(x1, y1), f(x0, y1)])


def storage(k, d, scale=None):
    """model and scale of a strip that is drawn d deep"""
    if k == "panel":
        return KIND[k], 1.
    if k in ("return", "low", "cab"):
        return "cabinet_low" if k == "cab" or k == "low" and abs(d - .474) < .031 else "desk_return", 1.
    id = "shelf_wall" if k == "shelf" or d < .424 else "cabinet_tall"
    e = extent(id)
    q = scale or d / (e[3] - e[1])
    return id, scale or 1. if abs(q - 1) < .055 else round(min(1.26, max(.69, q)), 3)


class Piece:
    """a drawn box: middle c, width w, depth d in the frame of its front (x along the width, y to the front); dy = origin of the model in front of c"""
    def __init__(s, k, c, w, d, rot, more=(), run=""):
        s.k, s.c, s.w, s.d, s.rot, s.more, s.run, s.s = k, np.array(c, float), w, d, rot, more, run, 1.
        s.c0, s.w0, s.d0 = s.c.copy(), w, d                         # as drawn
        s.id = KIND[k]
        if k in STORE:
            s.id, s.s = storage(k, d, *more[:1])
        elif k == "reception" and (w < 2.35 or "s" in more):
            s.id = "reception_desk_s"
        elif k == "meeting" and w < 2.3:
            s.id = "table_meeting_s"
        s.dy, s.free = 0., CAT[s.id].get("stretch") == "wd"           # free: the model takes any depth
        if not s.free and k != "reception":
            e = extent(s.id, s.s)
            s.dy = -d / 2 - e[1] if k == "kitchen" or e[3] - e[1] > d else d / 2 - e[3]       # back at the wall, or the front on the drawn front

    def y(s):
        """back and front of the real model, seen from c"""
        e = extent(s.id, s.s, (s.w, s.d))
        return s.dy + e[1], s.dy + e[3]

    def real(s):
        y0, y1 = s.y()
        f = local(s.c, s.rot)[1]
        return Polygon([f(-s.w / 2, y0), f(s.w / 2, y0), f(s.w / 2, y1), f(-s.w / 2, y1)])

    def bounds(s, g):
        f = local(s.c, s.rot)[0]
        q = np.array([f(*c) for h in pt._polys(g) for c in h.exterior.coords])
        return *q.min(0), *q.max(0)

    def cuts(s, g):
        """[(size of the cut, limit, side)] that free the piece from g: 0 left, 1 right end, 2 back, 3 front"""
        x0, y0, x1, y1 = s.bounds(g)
        a, b = s.y()
        out = [(x1 + s.w / 2, .25 if s.k in STORE else .08, 0), (s.w / 2 - x0, .25 if s.k in STORE else .08, 1)] if s.k in STORE + DESK else []
        return out + ([(y1 - a, .08, 2), (b - y0, .08, 3)] if s.free and s.k != "meeting" else [])

    def shorten(s, cut, side):
        f = local((0, 0), s.rot)[1]
        cut += GAP
        if side < 2:
            s.w -= cut
            s.c += np.array(f(cut / 2 * (1 if side == 0 else -1), 0))
        else:
            s.d -= cut
            s.c += np.array(f(0, cut / 2 * (1 if side == 2 else -1)))


def trim(name, cx, cy, w, d, rot, solids):
    """a turned box loses what lies inside walls, at the side where the cut is smallest"""
    g, f = local((cx, cy), rot)
    e = [-w / 2, -d / 2, w / 2, d / 2]
    for _ in range(4):
        for o in solids:
            q = Polygon([g(*c) for c in o.exterior.coords[:-1]]).intersection(box(*e).buffer(GAP, join_style=2))
            for part in pt._polys(q):
                if part.area < 1e-6:
                    continue
                a = part.bounds
                cut = [a[2] + GAP - e[0], a[3] + GAP - e[1], e[2] - a[0] + GAP, e[3] - a[1] + GAP]
                k = int(np.argmin(cut))
                if cut[k] > 1e-6:
                    e[k] += cut[k] if k < 2 else -cut[k]
                    if cut[k] > .012:
                        LOG.append(f"{name}: {('left', 'user side', 'right', 'back')[k]} edge trimmed by {100 * cut[k]:.1f} cm")
    return *f((e[0] + e[2]) / 2, (e[1] + e[3]) / 2), e[2] - e[0], e[3] - e[1]


def nominal(e, fixed, size, tol):
    """edges e of a desk that measures nearly `size`: exactly that size, moved at the edge that touches nothing"""
    L = e[1] - e[0]
    if abs(L - size) > tol or all(fixed):
        return e
    if fixed[0]:
        return [e[0], e[0] + size]
    if fixed[1]:
        return [e[1] - size, e[1]]
    c = (e[0] + e[1]) / 2
    return [c - size / 2, c + size / 2]


class Office:
    def __init__(s, no, P, shell, ring):
        s.no, s.id, s.P = no, OID(no), P
        s.room = next(r for r in P["rooms"] if r["id"] == s.id)
        s.lines = parse(D.OFFICES[no])
        s.items, s.desks, s.seats = [], [], []
        s.partitions(P)
        zone = Polygon(s.room["poly"]).buffer(.6)
        s.single = [g for g in shell if g.intersects(zone)] + [g for g in ring if g.intersects(zone)] + [pt.wall_poly(w).buffer(1e-4, join_style=2) for w in s.walls]
        s.mass = unary_union(s.single).intersection(zone.buffer(1)).buffer(0)
        s.columns = unary_union([pt.solid_poly(q) for q in P["solids"] if q["kind"] == "column"])
        s.faces = Faces(s.mass)
        s.furniture()
        s.monitors()
        s.zones_()

    # -------------------------------------------------------------------------------------------- partitions and their doors
    def partitions(s, P):
        W, dr = [], []
        for l in s.lines:
            if l[0] == "w":
                _, i, st, how, *c = l
                a, b = {"V": lambda: ([c[0], c[1]], [c[0], c[2]]), "H": lambda: ([c[1], c[0]], [c[2], c[0]]), "S": lambda: (c[:2], c[2:4])}[how]()
                W.append({"id": f"{s.id}-{i}", "kind": "partition_glass" if st == "G" else "partition", "a": a, "b": b, "t": {"G": .05, "T": .10, "B": .15}[st], "office": s.id})
            elif l[0] == "d":
                dr.append(l[1:])
        corner = {w["id"]: list(w["b"]) for w in W}
        W = pt.tidy_walls(W, P)
        by = {w["id"]: w for w in W}
        for a, b in BENDS_IN.get(s.no, ()):
            mitre(by[f"{s.id}-{a}"], by[f"{s.id}-{b}"], corner[f"{s.id}-{a}"])
        close_facade(W, P["inner"])
        s.walls, s.doors = W, []
        for i, (w, lo, hi, h, to) in enumerate(dr, 1):
            w = by[f"{s.id}-{w}"]
            v = abs(w["a"][0] - w["b"][0]) < abs(w["a"][1] - w["b"][1])
            c = np.array((w["a"][0], (lo + hi) / 2) if v else ((lo + hi) / 2, w["a"][1]))
            glass, n = w["kind"] == "partition_glass", np.array(DIR[to])
            q = c + np.array(DIR[h]) * .4 + n * w["t"] / 2
            s.doors.append({"id": f"{s.id}-d{i}", "kind": "glass" if glass else "single", "wall": w["id"], "c": r3(c), "w": .8, "h": 2.35 if glass else 2.12, "hinge": r3(q), "open_to": r3(q + n * .8)})

    # -------------------------------------------------------------------------------------------- furniture
    def put(office, id, p, rot=0, wd=None, **k):                     # not "s": that is a key of the item (scale)
        it = {"id": id, "p": r3(p), "rot": round(float(rot) % 360, 2), **({"wd": r3(wd)} if wd else {}), **k}
        office.items.append(it)
        return it

    def furniture(s):
        B = [l for l in s.lines if l[0] in KIND]
        E = []                                                       # edges after snapping: [x0, y0, x1, y1], fixed flags
        for k, x0, y0, x1, y1, *_ in B:
            e, fix = [x0, y0, x1, y1], [False] * 4
            for j, (ax, nrm) in enumerate(((0, 1), (1, 1), (0, -1), (1, -1))):
                lo, hi = (e[1], e[3]) if ax == 0 else (e[0], e[2])
                v = s.faces.near(ax, e[j], lo, hi, nrm, .035)
                if v is not None:
                    if abs(v - e[j]) > .015:
                        LOG.append(f"{s.id} {k} {x0:g},{y0:g}: edge {'WSEN'[j]} put on a face {100 * (v - e[j]):+.1f} cm away")
                    e[j], fix[j] = v + nrm * GAP, True
            E.append((e, fix))
        for (e, fix), l in zip(E, B):                                # neighbours that share an edge hold it, desks get their nominal size
            if l[0] not in DESK:
                continue
            for j in range(4):
                o, a = (j + 2) % 4, j % 2
                fix[j] = fix[j] or any(q is not e and abs(q[o] - e[j]) < .005 and min(q[3 - a], e[3 - a]) - max(q[1 - a], e[1 - a]) > .2 for q, _ in E)
        out = []
        for (e, fix), l in zip(E, B):
            e = list(e)
            if l[0] in DESK:
                along = 0 if l[5] in "NS" else 1
                for a in (0, 1):
                    e[a], e[a + 2] = nominal([e[a], e[a + 2]], (fix[a], fix[a + 2]), 1.6 if a == along else .8, .03 if a == along else .035)
            out.append((e, fix))
        s.pieces = []
        for n, ((e, fix), l) in enumerate(zip(out, B), 1):
            s.box_(l[0], e, l[5], l[6:], n)
        for l in s.lines:
            if l[0].endswith("@"):
                s.turned(l[0][:-1], *l[1:])
        s.receptions()
        s.ends()
        for p in s.pieces:
            s.emit(p)
        for l in s.lines:
            k = l[0]
            if k in ("t", "v", "m", "a"):
                it = s.seat({"t": "chair_task", "v": "chair_visitor", "m": "chair_meeting", "a": "armchair_lounge"}[k], l[1:3], l[3], l[4:6] or None)
                if k == "t":
                    s.seats.append(it)
            elif k == "r":
                x, y, dia, *top = l[1:]
                s.put("table_round_120" if dia < 1.35 else "table_round_150", top or (x, y), 0, dia=dia)
                for a in range(0, 360, 60):
                    c, n = math.cos(math.radians(a)), math.sin(math.radians(a))
                    s.seat("chair_meeting", (x + RING * c, y + RING * n), a + 90, drawn=(x + .655 * c, y + .655 * n))
            elif k == "o":
                s.put("side_table_round", l[1:3], 0, dia=l[3])

    def seat(s, id, p, rot, drawn=None):
        """a chair at its drawn place, moved by the few centimetres its real model needs"""
        q = r3(s.clear(id, p, rot))
        d = (0, 0) if RAW else D.NUDGE.get(s.no, {}).get(tuple(q), (0, 0))
        q, drawn = r3((q[0] + d[0], q[1] + d[1])), drawn or p
        return s.put(id, q, rot, **({"s": d[2]} if len(d) > 2 else {}), **({"drawn": {"p": r3(drawn)}} if math.dist(q, drawn) > .01 else {}))

    def clear(s, id, p, rot):
        """the chair models are 1-3 cm larger than the drawn symbols: move one that touches a wall just clear of it"""
        solid = s.mass.difference(s.columns.buffer(.002)).buffer(GAP)
        hit = lambda q: foot({"id": id, "p": q, "rot": rot}).intersection(solid).area
        if hit(p) < 1e-5:
            return p
        for r in np.arange(.005, .061, .005):
            c = min(((hit(q), q) for q in [(p[0] + r * math.cos(a), p[1] + r * math.sin(a)) for a in np.linspace(0, 2 * math.pi, 17)[:-1]]), key=lambda c: c[0])
            if c[0] < 1e-5:
                LOG.append(f"{s.id} {id} {p}: moved {100 * r:.1f} cm off a wall")
                return c[1]
        LOG.append(f"{s.id} {id} {p}: stands in a wall")
        return p

    def box_(s, k, e, F, more, n):
        """axis-parallel box -> piece(s)"""
        along = 0 if F in "NS" else 1
        parts = [(e[along], e[along + 2])]
        if k in ("low", "cab", "tall", "shelf"):                     # partitions and columns that cross a strip cut it
            for g in pt._polys(s.mass.intersection(box(*e).buffer(-.004))):
                b = g.bounds
                if b[3 - along] - b[1 - along] < .6 * (e[3 - along] - e[1 - along]):
                    continue
                lo, hi = b[along] - GAP, b[along + 2] + GAP
                parts = [q for a, c in parts for q in ((a, min(c, lo)), (max(a, hi), c)) if q[1] - q[0] > .2]
        for j, (a, c) in enumerate(parts):
            p = np.zeros(2)
            p[along], p[1 - along] = (a + c) / 2, (e[1 - along] + e[3 - along]) / 2
            s.pieces.append(Piece(k, p, c - a, e[3 - along] - e[1 - along], ROT[F], more, f"{k}{n}" + ("abcdefg"[j] if len(parts) > 1 else "")))

    def turned(s, k, cx, cy, w, d, rot, *more):
        cx, cy, w, d = trim(f"{s.id} {k}@ {cx:g},{cy:g}", cx, cy, w, d, rot, [g for g in s.single if g.distance(Point(cx, cy)) < max(w, d) and not s.columns.buffer(.01).covers(g)])
        s.pieces.append(Piece(k, (cx, cy), w, d, rot + (180 if k == "return" else 0), more, f"{k}@"))

    def receptions(s):
        """0.90 deep, drawn 0.55-0.71: the middle stays on the drawn middle unless the front or the back would enter a wall or a column"""
        for p in s.pieces:
            if p.k == "reception":
                g = p.real().intersection(unary_union([s.mass, s.columns]))
                if g.area > 1e-5:
                    (a, b), (_, y0, _, y1) = p.y(), p.bounds(g)
                    p.dy += y1 - a + GAP if y1 - a < b - y0 else y0 - b - GAP
                    LOG.append(f"{s.id} {p.id} {r3(p.c)}: moved {100 * p.dy:+.1f} cm to its front, off a wall")

    def ends(s):
        """pieces that take any width (or depth) make room for the real footprints of their neighbours, storage before desks"""
        for _ in range(5):
            again = False
            for i, p in enumerate(s.pieces):
                for q in s.pieces[:i]:
                    g = p.real().intersection(q.real())
                    if g.area < 1e-5:
                        continue
                    c = min(((cut + (0 if o.k in STORE else .02), cut, side, n) for n, o in enumerate((p, q)) for cut, most, side in o.cuts(g) if cut < most), default=None)
                    if c:
                        o = (p, q)[c[3]]
                        o.shorten(c[1], c[2])
                        again = True
                        if c[1] > .012:
                            LOG.append(f"{s.id} {o.k} {r3(o.c0)}: {('left end', 'right end', 'back', 'front')[c[2]]} {100 * c[1]:.1f} cm shorter for {(q, p)[c[3]].id}")
            if not again:
                break

    def emit(s, p):
        """piece -> item(s)"""
        f0, f = local(p.c0, p.rot)[1], local(p.c, p.rot)[1]
        id, n, t = p.id, 1, {}
        if p.k in STORE:
            a, b = UNIT[id]
            n = max(1, math.ceil(p.w / b / p.s - 1e-6), round(p.w / a / p.s))
        y0, y1 = p.y()
        deep = y1 - y0 if p.k in STORE and p.d - (y1 - y0) > .02 else p.d
        if p.k == "kitchen":                                         # sink left (local +x), in the middle or right as seen by the user
            sx, grow = local(p.c, p.rot)[0](*p.more[:2])[0], p.w / 2 - CAT[id]["size"][0] / 2
            v = min(range(3), key=lambda k: abs((.6 + grow, 0, -.6 - grow)[k] - sx) + (.3 * abs(grow) if k == 1 else 0))      # the middle one stretches its sink too
            id, t = ("kitchen_counter", "kitchen_counter_c", "kitchen_counter_r")[v], {"v": v, "sink": r3(p.more[:2])}
            LOG.append(f"{s.id} {id} {p.w:.2f} x {p.d:.2f}: sink of the model {100 * ((.6 + grow, 0, -.6 - grow)[v] - sx):+.0f} cm along the counter from the drawn one, front {100 * (y1 - p.d / 2):+.1f} cm")
        if p.s != 1:
            t["s"] = p.s
        if n > 1:
            t["run"] = p.run
        for i in range(n):
            q, q0 = f((i + .5) * p.w / n - p.w / 2, p.dy), f0((i + .5) * p.w0 / n - p.w0 / 2, 0)
            it = s.put(id, q, p.rot + (180 if id == "desk_return" else 0), (p.w / n, deep), **t)
            if math.dist(q, q0) > .01 or abs(p.w - p.w0) / n > .01 or abs(deep - p.d0) > .01:
                it["drawn"] = {"p": r3(q0), "wd": r3((p.w0 / n, p.d0))}
            col = max(s.P["solids"], key=lambda c: foot(it).intersection(pt.solid_poly(c)).area)
            if foot(it).intersection(pt.solid_poly(col)).area > 2e-4:
                it["around"] = col["id"]
                LOG.append(f"{s.id} {id} {r3(q)}: {col['kind']} {col['id']} stands in it, {1e4 * foot(it).intersection(pt.solid_poly(col)).area:.0f} cm2")
            if "under" in p.more:
                it["note"] = "its far corner runs under the strip along the wall, as drawn"
            if p.k in DESK:
                s.desks.append(it)

    def monitors(s):
        used = []
        for l in s.lines:
            if l[0] != "l":
                continue
            q = Point(l[1:3])
            t = min(s.desks, key=lambda t: quad(t["p"], t["rot"], *t["wd"]).distance(q))
            if quad(t["p"], t["rot"], *t["wd"]).distance(q) > .06 or t in used:
                LOG.append(f"{s.id}: laptop at {l[1:3]} without a desk of its own")
                continue
            used.append(t)
            g, f = local(t["p"], t["rot"])
            w, d = t["wd"]
            C = [g(*c["p"])[0] for c in s.seats if abs((c["rot"] - t["rot"] + 180) % 360 - 180) < 15 and abs(g(*c["p"])[0]) < w / 2 + .1 and -.5 < g(*c["p"])[1] + d / 2 < .3]
            if not C:
                LOG.append(f"{s.id}: desk {t['p']} has a laptop but no chair")
            x = min(C, key=lambda x: abs(x - g(q.x, q.y)[0])) if C else g(q.x, q.y)[0]
            m, y = max(0, w / 2 - .33), min(.045, max(0, d / 2 - .29))
            x = max(-m, min(m, x))
            solid = unary_union([s.mass, s.columns]).buffer(GAP)
            y = next((v for v in np.arange(y, -.11, -.005) if foot({"id": "pc_monitor", "p": f(x, v), "rot": t["rot"]}).intersection(solid).area < 1e-5), y)
            if abs(y - .045) > .011:
                LOG.append(f"{s.id}: monitor on desk {t['p']} stands {100 * y:+.1f} cm behind its middle")
            s.put("pc_monitor", f(x, y), t["rot"], z=TOP[t["id"]])

    # -------------------------------------------------------------------------------------------- zones
    def zones_(s):
        rooms, s.zones, sub = [], [], []
        for l in s.lines:
            if l[0] == "z" and len(l) == 4:
                q = pt.net_poly(s.P, l[2:4], columns=True, extra_walls=s.walls)
                if q is None or any(Polygon(q["poly"]).equals_exact(r[1], .01) for r in rooms):
                    LOG.append(f"{s.id}: zone seed {l[1:]} lies in a wall or in a room that has one")
                    continue
                rooms.append([l[1], Polygon(q["poly"])])
            elif l[0] == "z":
                sub.append((l[1], box(*l[2:6])))
        rest = Polygon(s.room["poly"]).difference(unary_union([r[1].buffer(.03) for r in rooms] + [pt.wall_poly(w).buffer(.03) for w in s.walls] + [s.columns.buffer(.03)]))
        for g in pt._polys(rest.buffer(-.05).buffer(.05)):
            if g.area > .3:
                LOG.append(f"{s.id}: {g.area:.1f} m2 around {r3((g.representative_point().x, g.representative_point().y))} without a zone")
        for kind, b in sub:
            r = max(rooms, key=lambda r: r[1].intersection(b).area)
            for g in pt._polys(r[1].intersection(b)):
                if g.area > .3:
                    s.zones.append({"kind": kind, "area": round(g.area, 1), "poly": pt.round_poly(g)})
            r[1] = r[1].difference(b.buffer(1e-3, join_style=2))
        for kind, g in rooms:
            for q in solid_parts(g):
                if q.area > .3:
                    s.zones.append({"kind": kind, "area": round(q.area, 1), "poly": pt.round_poly(q)})


def solid_parts(g):
    """polygons without holes: small holes (columns) are filled, others are opened by a cut"""
    out = []
    for q in pt._polys(g.buffer(-.02, join_style=2).buffer(.02, join_style=2)):
        q = Polygon(q.exterior, [h for h in q.interiors if Polygon(h).area > 1.5])
        if q.interiors:
            c = Polygon(q.interiors[0]).centroid
            x0, y0, x1, y1 = q.bounds
            out += [p for h in split(q, LineString([(x0 - 1, c.y), (x1 + 1, c.y)])).geoms for p in solid_parts(h)]
        else:
            out.append(q)
    return out


def build_layouts(P):
    ring = []                                                        # what lies outside the inner facade line, one strip per side
    for a, c in zip(P["inner"], P["inner"][1:] + P["inner"][:1]):
        u = np.subtract(c, a) / math.dist(a, c)
        n = np.array((u[1], -u[0])) * .6
        ring.append(Polygon([a, a + n, c + n, c]))
    shell = [pt.wall_poly(w).buffer(1e-4, join_style=2) for w in P["walls"] if pt.full_height(w)] + [pt.solid_poly(q) for q in P["solids"]]
    O = {OID(no): Office(no, P, shell, ring) for no in D.AREAS}
    f = pt.DATA / f"layouts/{LEVEL}.json"
    old = json.loads(f.read_text()) if f.exists() else {}
    out = {i: {"plan": {"walls": o.walls, "doors": o.doors, "items": o.items, "zones": o.zones}, **{k: v for k, v in old.get(i, {}).items() if k != "plan"}} for i, o in O.items()}
    out["common"] = {"note": "tables and chairs drawn in the two shared shelters; the same objects stand in data/plan/L02.json fixtures (same uid)",
                     "items": [{k: f[k] for k in ("id", "p", "rot", "wd", "uid") if k in f} for f in P["fixtures"] if f.get("room") in ("A-shelter", "B-shelter") and ("table" in f["id"] or "chair" in f["id"])]}
    return out, O


# ------------------------------------------------------------------------------------------------------------------------ own checks
def check(P, O):
    """what the audit does not look at, with the footprints of the real models: furniture against walls and other furniture, chairs at their tables, door
    leaves, distance from the drawn place.  Returns the number of items, the remarks and the distances [(m, office, item)]"""
    bad, far, n = [], [], 0
    name = lambda it: f"{it['id']} {it['p']}"
    wide = lambda g: 0 if g.is_empty else next((w for w in (.10, .05, .03, .02, .01, .006) if not g.buffer(-w / 2).is_empty), 0)      # width of an overlap
    for i, o in O.items():
        solid = o.mass.difference(o.columns.buffer(.002))
        F = [(it, foot(it)) for it in o.items if it["id"] != "pc_monitor"]
        n += len(F)
        for it in o.items:
            if "drawn" in it:
                far.append((math.dist(it["p"], it["drawn"]["p"]), i, name(it)))
            for mass, t in ((solid, "wall"), (o.columns, "column")):
                w = wide(foot(it).intersection(mass))
                if w and "around" not in it:
                    bad.append(f"{i} {name(it)}: {100 * w:.1f} cm or more inside a {t}")
        fix = [q for q in F if not q[0]["id"].startswith(("chair", "armchair"))]
        for a in range(len(fix)):
            for b in range(a):
                w = wide(fix[a][1].intersection(fix[b][1]))
                if w and "note" not in fix[a][0] and "note" not in fix[b][0]:
                    bad.append(f"{i} {name(fix[a][0])} / {name(fix[b][0])}: overlap {100 * w:.1f} cm or more")
        tables = [g for it, g in F if it["id"].startswith(("desk_", "table_", "reception"))]
        d = [box_door(o, q) for q in o.doors] + [box_door(o, q) for q in P["doors"] if q.get("office") == i]
        for it, g in F:
            if it["id"] in ("chair_task", "chair_visitor", "chair_meeting"):
                a = math.radians(it["rot"] + 90)
                if min(t.distance(Point(it["p"][0] + .45 * math.cos(a), it["p"][1] + .45 * math.sin(a))) for t in tables) > .02:
                    bad.append(f"{i} {name(it)} does not look at a table")
            for z in d:
                if wide(g.intersection(z)) > .01:
                    bad.append(f"{i} {name(it)}: {100 * wide(g.intersection(z)):.0f} cm in the way of a door leaf")
    return n, bad, sorted(far, reverse=True)


def box_door(o, d):
    """area swept by the leaf and its passage"""
    h, t = np.array(d["hinge"]), np.array(d["open_to"])
    r = float(np.linalg.norm(t - h))
    c = np.array(d["c"], float) - h
    v = (t - h) / r
    c = c - v * (c @ v)
    c = c / np.linalg.norm(c)
    return Polygon([h] + [h + r * (c * math.cos(a) + v * math.sin(a)) for a in np.linspace(0, math.pi / 2, 9)])


def main():
    P = build_plan()
    pt.save_plan(pt.DATA / f"plan/{LEVEL}.json", P)
    L, O = build_layouts(P)
    pt.save_plan(pt.DATA / f"layouts/{LEVEL}.json", L)
    (pt.DATA / f"gaps/plans_{LEVEL}.json").write_text(json.dumps(D.GAPS, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    if "--log" in sys.argv:
        print("\n".join("  " + t for t in LOG))
    q = [v["plan"] for v in L.values() if "plan" in v]
    lap = sum(l[0] == "l" for o in O.values() for l in o.lines)
    print(f"{LEVEL}: {len(P['walls'])} walls, {len(P['solids'])} solids, {len(P['doors'])} doors, {len(P['rooms'])} rooms, {len(P['dims'])} dims, {len(P['fixtures'])} fixtures; "
          f"layouts: {sum(len(v['walls']) for v in q)} partitions, {sum(len(v['doors']) for v in q)} doors, {sum(len(v['items']) for v in q)} items, "
          f"{sum(i['id'] == 'pc_monitor' for v in q for i in v['items'])} monitors for {lap} laptop symbols, {sum(len(v['zones']) for v in q)} zones, common {len(L['common']['items'])} items")
    if "--check" in sys.argv:
        n, bad, far = check(P, O)
        k = [q for q, *_ in far]
        print(f"own check: {n} items and {lap} monitors, {len(bad)} remarks; {len(k)} items stand more than 1 cm from their drawn place, {sum(q > .05 for q in k)} more than 5 cm, "
              f"mean of all {100 * sum(k) / n:.2f} cm, largest {100 * max(k, default=0):.1f} cm")
        print("\n".join("  " + t for t in bad))
        if "--log" in sys.argv:
            print("\n".join(f"    {100 * q:.1f} cm from the drawn place: {i} {t}" for q, i, t in far if q > .045))
    if "--audit" in sys.argv:
        pt.audit(LEVEL)


if __name__ == "__main__":
    main()
