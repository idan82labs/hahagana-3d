"""Markings on the glass and accents: which walls get wood, felt, colour or a writing board. Everything is chosen from the rooms (zones) and the furniture of the layout, nothing by place.

  meeting    one accent wall, if possible the one opposite the glazed front: felt panels, veneer, slats or colour; a glass writing board on another wall; timber portal around the glass door;
             the board keeps clear of screens and pictures
  reception  the wall behind the desk (partition or shell wall): slats or veneer
  private    now and then one coloured wall; layout `exec`: veneer where no furniture stands against the wall
  glazing    privacy band on treatment rooms and some meeting rooms, dots on others, layout `studio` with a grid of slim bars
Surfaces use the slot materials of the palettes (wood_oak, acoustic_felt, paint_accent), so they follow the finishes the visitor picks. Nothing hangs from the ceiling: the plan of the lamps
belongs to the shell, a baffle would hit them.
"""
import json, math
import numpy as np
from partitions_plan import CEIL, DEEP, ROOT, box, cross, left, polys, rect, unary_union, unit, LineString, Point, Polygon
from partitions_parts import GLASS, rnd

PORTAL = {"plan": ("meeting",), "studio": ("meeting",), "exec": ("meeting", "private")}
FOOT, HEAD = .088, CEIL - .012                         # panels stand clear of skirting and ceiling
AWAY = .14                                             # distance of panels from the facade: blind and end profile
PROUD, SLAT = .0255, .0315                             # what hangs on a wall shows in front of felt and veneer (24 mm) or slats (30 mm) if its visible front stands out further than this
SHOWN = {"whiteboard": .26, "wall_art_a": .65, "wall_art_b": .65, "wall_art_c": .53, "tv_wall": .94, "gallery_painting": .90, "gallery_painting_b": .90, "gallery_painting_c": .90}      # where that front lies, as part
#                                                        of the depth of the box, measured on the models: a tray or a frame may stand out much further than the board or the picture
FELT, VENEER, COLOUR, DARK, BOARD = "acoustic_felt", "wood_oak", "paint_accent", "felt_graphite", "whiteboard"


# ---------------------------------------------------------------------------------------------------------------- choices made before the walls are built
def portals(F):
    """glass doors that get a timber portal"""
    want = PORTAL.get(F.key, ()); ix = F.S.L.ix.get(F.office, 0)
    if F.key == "plan" and ix % 3 == 1: return []
    return [d.id for d in F.doors if d.wall.kind == "glass" and any(z.get("kind") in want for z in F.zones_at(d.wall.p(d.x)))]


def style(F, ix):
    """pane field -> (glass, joint): joint | mullion | grid"""
    joint = {"studio": "grid", "exec": "joint", "clinic": "joint", "open": "joint"}.get(F.key, "mullion" if ix % 3 == 2 else "joint"); dots = ix % 2 == 0
    def f(pane):
        if pane.get("facade"): return GLASS, "joint"
        kinds = {z.get("kind") for z in F.zones_at((pane["p"] + pane["q"]) / 2)}; mark = None
        if pane["z0"] == 0 and joint != "grid": mark = "band" if "clinic" in kinds or ("meeting" in kinds and ix % 4 < 2) else "dots" if "meeting" in kinds or (dots and kinds & {"private", "storage"}) else None
        return GLASS + (f"_{mark}" if mark else ""), joint
    return f


# ---------------------------------------------------------------------------------------------------------------- faces of a room
class Side:
    """stretch x0 .. x1 of one wall face inside one room; n points into the room; edge = face of a partition, None = shell wall"""
    __slots__ = ("p", "d", "n", "L", "x0", "x1", "edge", "cut", "hit", "art", "b0", "b1")

    def at(s, x, y=0.0): return s.p + s.d * x + s.n * y
    def loc(s, q): v = np.asarray(q, float)[:2] - s.p; return float(v @ s.d), float(v @ s.n)
    W = property(lambda s: s.x1 - s.x0)

    def free(s, lo, hi, z0=0.0, z1=9.0, deep=.03, panel=False):
        """nothing in the way between lo and hi: no door, no furniture closer than `deep` (fittings of the shell are left out by `clear`); panel: screens and pictures may hang on it"""
        return all(b <= lo or a >= hi for a, b in s.cut) and all(b <= lo or a >= hi or t <= z0 or u >= z1 or y >= deep or fix or (panel and u > .3 and far > PROUD) for a, b, u, t, y, fix, far in s.hit)


CAT = {}


def catalogue():
    if not CAT: F = json.loads((ROOT / "data/furniture.json").read_text()); CAT.update(F.get("items", F))
    return CAT


def bodies(items):
    """[(id, footprint, z0, z1)] of placed objects"""
    C, out = catalogue(), []
    for i in items:
        c = C.get(i.get("id"))
        if not c or not c.get("bbox") or not i.get("p"): continue
        (x0, y0, z0), (x1, y1, z1) = c["bbox"]; k = i.get("s") or 1; r = math.radians(i.get("rot") or 0); u = np.array((math.cos(r), math.sin(r)))
        if i.get("wd"): x0, x1 = -i["wd"][0] / 2, i["wd"][0] / 2
        z = float(i.get("z") or 0); out.append((i["id"], rect(np.array(i["p"][:2], float), u, x0 * k, x1 * k, y0 * k, y1 * k), z + z0 * k, z + z1 * k))
    return out


def fittings(level, cache={}):
    """switches, thermostats, signs and cabinets that the shell hangs on its walls"""
    if level not in cache:
        f = ROOT / f"data/instances/bld_{level}.json"; I = json.loads(f.read_text())["items"] if f.exists() else []; cache[level] = [q for q in bodies(I if isinstance(I, list) else []) if q[2] > .25 and q[3] < 2.75]
    return cache[level]


class Dress:
    def __init__(s, M):
        s.M, s.F, s.S = M, M.F, M.S; s.items = bodies(s.F.lay.get("items") or []); s.done = []
        s.fit = fittings(s.S.level)
        s.art = [q for q in bodies(s.F.lay.get("extras") or []) if q[3] > .95]                                      # screens, pictures and tall plants that are added to the drawn furniture
        s.rooms = [z for z in s.F.lay.get("zones") or [] if z.get("poly")]

    def sides(s, z):
        """faces of partitions and shell walls that look into zone z"""
        Z = Polygon(z["poly"]).buffer(0); M, out = s.M, []; near = [q for q in s.items if Z.distance(q[1]) < .1]
        F = [(e.p, e.d, e.n, e.L, e, [h[:2] for h in e.holes]) for e in M.edges if not e.shut and e.L > .6] + [(f.p, f.d, f.n, f.L, None, [h[:2] for h in f.notch]) for f in s.S.L.faces if f.room is not None and not f.skip and f.L > .6 and f.room.office == M.index]
        for p, d, n, L, e, cut in F:
            ln = LineString([p + n * .03, p + n * .03 + d * L])
            if not ln.intersects(Z): continue
            g = ln.intersection(Z)
            for q in getattr(g, "geoms", [g]):
                if q.geom_type != "LineString" or q.length < .6: continue
                w = Side(); w.p, w.d, w.n, w.L, w.edge = p, d, n, L, e; x = [w.loc(c)[0] for c in q.coords]; w.x0, w.x1 = max(0.0, min(x)), min(L, max(x)); w.b0, w.b1 = (e.c0, e.c1) if e is not None else (0, 0); w.cut = [(a - .10, b + .10) for a, b in cut]; w.hit = []
                for k, (id, g2, z0, z1) in enumerate(near + (s.fit if e is None else [])):
                    c = [w.loc(v) for v in g2.exterior.coords]; y = min(v[1] for v in c); a, b = min(v[0] for v in c), max(v[0] for v in c)
                    far = max(v[1] for v in c)
                    if y < .4 and far > -.02 and b > w.x0 and a < w.x1: w.hit.append((a - .01, b + .01, z0, z1, y, e is None and k >= len(near), y + (far - y) * SHOWN.get(id, 1)))
                w.art = []
                for id, g2, z0, z1 in s.art:
                    c = [w.loc(v) for v in g2.exterior.coords]; y, far = min(v[1] for v in c), max(v[1] for v in c); a, b = min(v[0] for v in c), max(v[0] for v in c); shown = y + (far - y) * SHOWN.get(id, 1)
                    if y < .4 and far > -.02:
                        w.art.append((a, b, z0, y))
                        if id in SHOWN and shown <= SLAT and b > w.x0 and a < w.x1: w.hit.append((a - .01, b + .01, z0, z1, y, False, shown))      # felt or veneer would cover it
                out.append(w)
        return out

    def clear(s, w, x0, x1, whole=False):
        """x0 .. x1 for panels: clear of the corner bead and, at the facade, of blind and end profile"""
        x0, x1 = max(x0, w.b0 and w.b0 + .007), min(x1, w.L - (w.b1 and w.b1 + .007))
        for x, k in ((x0, 1), (x1, -1)):
            for f in s.S.facades:
                if not f.curtain: continue
                a, y = f.loc(w.at(x, .02))
                if -.1 < a < f.L + .1 and y < AWAY:
                    m = abs(float(w.d @ f.n)); x += k * (AWAY - y) / max(m, .3)
            if k > 0: x0 = x
            else: x1 = x
        if whole: return x0, x1
        x, best = x0, (x0, x0)                                                                                      # longest stretch between the fittings of a shell wall
        for a, b in sorted((h[0] - .05, h[1] + .05) for h in w.hit if h[5] and h[4] < .034) + [(x1, x1)]:
            if min(a, x1) - x > best[1] - best[0]: best = (x, min(a, x1))
            x = max(x, b)
        return best

    # ------------------------------------------------------------------ bodies
    def board(s, mat, w, x0, x1, y0, y1, z0, z1, ch=.002, shift=(0.0, 0.0)):
        """box on a wall face, front edges bevelled, grain upright"""
        T = s.M.M; A = lambda x, y, z: (*w.at(x, y), z); U = lambda *q: [(x + shift[0], z + shift[1]) for x, z in q]; c = ch
        T.quad(mat, A(x0 + c, y1, z0 + c), A(x1 - c, y1, z0 + c), A(x1 - c, y1, z1 - c), A(x0 + c, y1, z1 - c), U((x0 + c, z0 + c), (x1 - c, z0 + c), (x1 - c, z1 - c), (x0 + c, z1 - c)))
        T.quad(mat, A(x1, y1 - c, z0), A(x1, y0, z0), A(x1, y0, z1), A(x1, y1 - c, z1), U((x1, z0), (x1 + y1 - y0, z0), (x1 + y1 - y0, z1), (x1, z1))); T.quad(mat, A(x0, y0, z0), A(x0, y1 - c, z0), A(x0, y1 - c, z1), A(x0, y0, z1), U((x0 - y1 + y0, z0), (x0, z0), (x0, z1), (x0 - y1 + y0, z1)))
        T.quad(mat, A(x0, y1 - c, z1), A(x1, y1 - c, z1), A(x1, y0, z1), A(x0, y0, z1), U((x0, z1), (x1, z1), (x1, z1 + y1 - y0), (x0, z1 + y1 - y0))); T.quad(mat, A(x0, y0, z0), A(x1, y0, z0), A(x1, y1 - c, z0), A(x0, y1 - c, z0), U((x0, z0 - y1 + y0), (x1, z0 - y1 + y0), (x1, z0), (x0, z0)))
        T.quad(mat, A(x1, y0, z0), A(x0, y0, z0), A(x0, y0, z1), A(x1, y0, z1), U((x1, z0), (x0, z0), (x0, z1), (x1, z1)))
        if c:
            e, i = [(x0, z0), (x1, z0), (x1, z1), (x0, z1)], [(x0 + c, z0 + c), (x1 - c, z0 + c), (x1 - c, z1 - c), (x0 + c, z1 - c)]
            for k in range(4): m = (k + 1) % 4; T.quad(mat, A(e[k][0], y1 - c, e[k][1]), A(e[m][0], y1 - c, e[m][1]), A(i[m][0], y1, i[m][1]), A(i[k][0], y1, i[k][1]), U(e[k], e[m], i[m], i[k]))

    def felt(s, w, x0, x1):
        n = max(1, round((x1 - x0) / .60)); b = (x1 - x0) / n
        for i in range(n): s.board(FELT, w, x0 + i * b + (.002 if i else 0), x0 + (i + 1) * b - (.002 if i < n - 1 else 0), -.002, .024, FOOT, HEAD, .003, (i * .37, 0))

    def veneer(s, w, x0, x1):
        n = max(1, round((x1 - x0) / 1.15)); b = (x1 - x0) / n; k = rnd(float(w.p[0]), float(w.p[1]), x0) * 3
        for i in range(n): s.board(VENEER, w, x0 + i * b + (.0025 if i else 0), x0 + (i + 1) * b - (.0025 if i < n - 1 else 0), -.002, .024, FOOT, HEAD, .0015, (k + i * .1, k))

    def slats(s, w, x0, x1):
        n = max(2, round((x1 - x0 - .04) / .075)); b = (x1 - x0 - .04) / n; s.board(DARK, w, x0 + .004, x1 - .004, -.002, .007, FOOT, HEAD, 0)
        for i in range(n + 1): r = rnd(float(w.p[0]), float(w.p[1]), i); s.board(VENEER, w, x0 + i * b, x0 + i * b + .04, .006, .030, FOOT, HEAD, 0, (r * 7, r * 3))

    def colour(s, w, x0, x1):
        """flush on a partition; a thin skin on a shell wall"""
        e = w.edge
        if e is None: s.board(COLOUR, w, x0, x1, -.002, .003, .0805, CEIL + .006, 0); return
        e.paint.append((0.0 if x0 < .08 else x0 - .01, e.L if e.L - x1 < .08 else x1 + .01, COLOUR))

    def writing(s, w, x, b=2.0, h=1.15, z=.92):
        """glass writing board on concealed fixings with a pen tray"""
        s.board("alu_dark", w, x - b / 2 + .09, x + b / 2 - .09, -.002, .017, z + .09, z + h - .09, 0); s.board(BOARD, w, x - b / 2, x + b / 2, .016, .024, z, z + h, .001); s.board("alu_white", w, x + b / 2 - .62, x + b / 2 - .22, .0235, .075, z + .012, z + .022, .002)

    # ------------------------------------------------------------------ rooms
    def put(s, kind, w, room):
        x0, x1 = (w.x0, w.x1) if kind == "colour" else s.clear(w, w.x0 + .004, w.x1 - .004)
        if x1 - x0 > .9: getattr(s, kind)(w, x0, x1); s.done.append((room, kind, w, x0, x1))

    def choose(s, W, Z, need=1.5):
        """best face for an accent: long, without door and tall furniture, opposite the glazing"""
        best = None
        for w in W:
            if w.W < need or not w.free(w.x0, w.x1, deep=-1): continue
            m = w.at((w.x0 + w.x1) / 2); opp = any(q["z0"] == 0 and q.get("wall") and abs(cross(unit(q["q"] - q["p"]), w.d)) < .3 and ((q["p"] + q["q"]) / 2 - m) @ w.n > 1 and Z.distance(Point((q["p"] + q["q"]) / 2)) < .1 for q in s.F.panes)
            v = min(w.W, 5) + 2 * opp - (0 if w.free(w.x0, w.x1, .5, 9, .4, True) else 2.5) + (.3 if w.edge is not None else 0)
            if best is None or v > best[0]: best = (v, w)
        return best and best[1]

    def meeting(s, k, z):
        Z = Polygon(z["poly"]).buffer(0); W = s.sides(z); a = s.choose(W, Z); r = rnd(s.F.office, "meeting", k)
        if a:
            flat = a.free(a.x0, a.x1, panel=True); kind = "colour" if not flat or r > .82 else "felt" if r < .40 else "veneer" if r < .66 else "slats"
            if kind == "slats" and any(z0 > .3 and y < .03 for z0, y in [q[2:4] for q in a.art] + [(q[2], q[4]) for q in a.hit if not q[5]]): kind = "veneer"      # a picture would drown between slats
            if kind != "colour" or a.edge is not None or flat: s.put(kind, a, "meeting")
        if any(q[0].startswith("whiteboard") and Z.distance(q[1]) < .1 for q in s.items + s.art): return             # the furniture brings its own board
        for w in sorted((w for w in W if w is not a), key=lambda w: -w.W):
            x0, x1 = s.clear(w, w.x0, w.x1); m = (x0 + x1) / 2
            for b in ((2.0, 1.5) if x1 - x0 > 2.7 else (1.5,)):
                r = (x1 - x0 - b) / 2 - .25; at = [m + j * q for q in np.arange(0, max(r, 0) + .001, .1) for j in ((1, -1) if q else (1,))] if r > 0 else []          # in the middle, or beside what hangs there
                x = next((x for x in at if w.free(x - b / 2 - .1, x + b / 2 + .1, .85, 2.2, .35) and all(q < x - b / 2 - .15 or p > x + b / 2 + .15 for p, q, *_ in w.art)), None)
                if x is not None: s.writing(w, x, b); s.done.append(("meeting", "writing", w, x - b / 2, x + b / 2)); return

    def reception(s, k, z):
        Z = Polygon(z["poly"]).buffer(.3); D = [i for i in s.F.lay.get("items") or [] if str(i.get("id", "")).startswith("reception_desk") and Z.contains(Point(i["p"][:2]))]
        if not D: return
        c = np.array(D[0]["p"][:2], float); T = [np.array(i["p"][:2], float) for i in s.F.lay["items"] if str(i.get("id", "")).startswith("chair_task") and math.dist(i["p"][:2], c) < 1.6]
        if not T: return
        r = math.radians(D[0].get("rot") or 0); y = np.array((-math.sin(r), math.cos(r))); v = min(T, key=lambda q: math.dist(q, c)) - c; y = y if v @ y > 0 else -y; best = None      # y = from the desk towards the staff
        W = [w for q in s.rooms if Polygon(q["poly"]).distance(Point(c)) < 3 for w in s.sides(q)]
        for w in W:
            f = float(y @ w.n)
            if f > -.8: continue
            t = -float((c - w.p) @ w.n) / f; x = float((c + y * t - w.p) @ w.d)
            if .4 < t < 3.4 and w.x0 - .1 < x < w.x1 + .1 and (best is None or t < best[0]): best = (t, w, x)
        if best is None or any(LineString([c, c + y * best[0]]).crosses(q.rect()) for q in s.F.walls if q.kind == "glass"): return
        t, w, x = best; x0, x1 = s.clear(w, w.x0 + .004, w.x1 - .004, True); lo = max([x0] + [b for a, b in w.cut if a + b < 2 * x]); hi = min([x1] + [a for a, b in w.cut if a + b >= 2 * x])
        thin = [h for h in w.hit if h[2] > .3 and PROUD < h[6] <= SLAT and h[0] < hi and h[1] > lo]
        for a, b, z0, z1, y0, _, far in w.hit:                                                                         # tall furniture or fittings at the wall end the panelling
            if y0 > .034 or z1 < FOOT or (a, b, z0, z1, y0, _, far) in thin: continue
            if (a + b) / 2 < x: lo = max(lo, b + .03)
            else: hi = min(hi, a - .03)
        if hi - lo > 5.2: m = min(max(x, lo + 2.6), hi - 2.6); lo, hi = m - 2.6, m + 2.6
        if hi - lo < 1.2 or not lo - .4 < x < hi + .4: return
        kind = "slats" if rnd(s.F.office, "desk") < .62 and not thin else "veneer"; getattr(s, kind)(w, lo, hi); s.done.append(("reception", kind, w, lo, hi))

    def private(s, k, z):
        ex = s.F.key == "exec"
        if not ex and rnd(s.F.office, "private", k) > .24: return
        Z = Polygon(z["poly"]).buffer(0); w = s.choose([w for w in s.sides(z) if w.edge is not None or ex], Z)
        if not w: return
        if w.free(w.x0, w.x1, panel=True): s.put("veneer" if ex else "colour", w, "private")
        elif w.edge is not None and (not ex or rnd(s.F.office, "private", k) < .3): s.put("colour", w, "private")               # furniture stands against the wall: paint or nothing

    def run(s):
        if s.F.key == "shell": return s
        for k, z in enumerate(s.rooms):
            f = {"meeting": s.meeting, "reception": s.reception, "private": s.private}.get(z.get("kind"))
            if f: f(k, z)
        return s


def dress(M):
    M.style = style(M.F, M.index); M.dress = Dress(M).run(); return M.dress
