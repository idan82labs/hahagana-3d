"""Where a camera can stand and what it sees: free places on a storey, free sight to the house from outside, the sun. Used by shots.py and tours.py; nothing here writes files.

Everything comes from data/plan, data/layouts (if the stage `fitout` has run), data/instances and work/site/layout.json (if the stage `site` has run). Frame B, metres, degrees CCW from +x.
"""
import datetime, sys
from pathlib import Path
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "plot"))
from base import *                                                                                          # noqa: E402,F401,F403
from eye import MOST, TALL, WIDE, before, corners, frame, seen                                                            # noqa: E402,F401

EYE = 1.62
GLASS, TREE = re.compile("glass"), re.compile("plants/|tree|lamp|lantern")


def _parts(f):
    """connected parts of the free cells"""
    from scipy.ndimage import label
    return label(f, structure=np.ones((3, 3)))


# ------------------------------------------------------------------------------------------------ the sun
class Sky:
    """hours of the day the viewer shows (its date), as local time"""
    def __init__(s, B, bearing):
        p = B.get("place") or {}; s.lat, s.lon, s.bearing = float(p.get("lat", 32.08)), float(p.get("lon", 34.78)), bearing; m, d = (int(v) for v in str(p.get("date", "04-21")).split("-")[-2:]); s.day = datetime.date(2026, m, d)
        try: s.off = datetime.datetime(2026, m, d, 12, tzinfo=ZoneInfo(p.get("tz", "Asia/Jerusalem"))).utcoffset().total_seconds() / 3600
        except Exception: s.off = round(s.lon / 15)
        t = np.arange(12, 24, .02); h = np.array([s.at(v)[1] for v in t]); low = np.flatnonzero(h < -.83); s.set = float(t[low[0]]) if len(low) else 20.0; s.dusk = round(s.set + .22, 2)

    def at(s, t):
        """hour -> (plan angle towards the sun, elevation)"""
        n = s.day.timetuple().tm_yday; g = 2 * math.pi / 365 * (n - 1 + (t - s.off - 12) / 24); e = 229.18 * (.000075 + .001868 * math.cos(g) - .032077 * math.sin(g) - .014615 * math.cos(2 * g) - .040849 * math.sin(2 * g))
        d = .006918 - .399912 * math.cos(g) + .070257 * math.sin(g) - .006758 * math.cos(2 * g) + .000907 * math.sin(2 * g) - .002697 * math.cos(3 * g) + .00148 * math.sin(3 * g); w = math.radians(((t - s.off) * 60 + e + 4 * s.lon) / 4 - 180); f = math.radians(s.lat)
        h = math.asin(math.sin(f) * math.sin(d) + math.cos(f) * math.cos(d) * math.cos(w)); a = math.degrees(math.atan2(math.sin(w), math.cos(w) * math.sin(f) - math.tan(d) * math.cos(f))) + 180; return (s.bearing - a) % 360, math.degrees(h)

    def hour_for(s, look, side=55, low=16):
        """hour at which the sun stands `side` degrees beside the direction one looks to (behind the glass, not in the lens) and not too low"""
        T = np.arange(8, 18.6, .25); c = [(abs(abs((s.at(t)[0] - look + 180) % 360 - 180) - side) + 3 * max(0, low - s.at(t)[1]), abs(t - 11), t) for t in T]; return float(min(c)[2])


# ------------------------------------------------------------------------------------------------ inside
class Floor:
    """one storey: rooms, what blocks the way (`stop`) and the sight (`wall`), windows"""
    _all = {}
    def __new__(c, H, l):
        k = (l["plan"], l["id"])
        if k not in c._all: q = c._all[k] = object.__new__(c); q.make(H, l)
        return c._all[k]

    def make(s, H, l):
        s.H, s.l, s.z, s._grid, s._part = H, l, float(l["ffl"]), {}, {}; p = s.p = H.plans[l["plan"]]; s.out = shapely.set_precision(poly(p["outline"]), G); s.rooms = [dict(r, g=poly(r["poly"])) for r in p.get("rooms", []) if r.get("poly") and len(r["poly"]) > 2]; s.in_ = poly(p["inner"]) if p.get("inner") and not isinstance(p["inner"][0][0], (list, tuple)) else s.out.buffer(-.25, join_style="mitre")
        lay = read(f"data/layouts/{l['plan']}.json", {}); s.items = []; walls = list(p.get("walls", [])); doors = list(p.get("doors", [])) + [d for f in p.get("facade", []) for d in f.get("doors", [])]
        for k, v in lay.items():
            if not isinstance(v, dict) or k.startswith("_"): continue
            q = v if k == "common" else v.get("plan") or next((x for x in v.values() if isinstance(x, dict)), {}); s.items += q.get("items", []); walls += q.get("walls", []); doors += q.get("doors", [])
        s.doors = [dict(d, n_=s.normal(d, walls)) for d in doors if d.get("c")]; hole = merge([rect(*d["c"], ang(d["n_"]) - 90, d.get("w", .9), .62) for d in s.doors if d.get("kind") != "elevator"]) if s.doors else Polygon()
        body = lambda w: LineString([w["a"], w["b"]]).buffer(max(w.get("t", .1), .05) / 2, cap_style="flat") if math.dist(w["a"], w["b"]) > .02 else Polygon(); full = [w for w in walls if w.get("h") is None or w["h"] > 1.5]; solid = [body(w) for w in full if not GLASS.search(w.get("kind", ""))]
        solid += [Point(q["c"]).buffer(q["r"]) if q.get("r") else poly(q["poly"]) for q in p.get("solids", []) if q.get("r") or q.get("poly")] + [poly(e["shaft"]) for e in p.get("elevators", []) if e.get("shaft")] + [r["g"] for r in s.rooms if r["kind"] == "shaft"]
        s.wall = merge([g for g in solid if not g.is_empty]); clear = merge([body(w) for w in walls]); cat = read("data/furniture.json", {}); s.furn, tall = [], []
        for i in s.items + [f for f in p.get("fixtures", []) if f.get("p")]:
            c = cat.get(i["id"], {}); b = c.get("size") or [.6, .6, .8]; w, d = i.get("wd") or b[:2]
            if b[2] < .12 or float(i.get("z", 0) or 0) > 1.2 or c.get("mount") in ("wall", "ceiling"): continue
            g = rect(*i["p"], i.get("rot", 0), w, d); s.furn.append(g); tall += [g] if b[2] > 1.5 else []
        st = [poly(q["poly"]) for q in p.get("stairs", []) if q.get("poly")]; s.sight = merge([s.wall] + tall); rail = merge([body(w) for w in walls if w.get("h") is not None and w["h"] <= 1.5]); s.stop = merge([cut(merge([clear, s.wall]), hole), *s.furn, *st, rail]); shapely.prepare(s.stop); s.glazing = s.windows(); E = []
        for g in lines(s.sight): q = np.array(g.coords); E.append(np.c_[q[:-1], q[1:]])
        ring = [np.array(r.coords) for r in lines(s.out)]; s.E = np.concatenate(E) if E else np.zeros((0, 4)); s.R = np.concatenate([np.c_[q[:-1], q[1:]] for q in ring])

    def normal(s, d, walls):
        """direction through a door"""
        if d.get("hinge") and d.get("open_to"): a, b = np.array(d["hinge"]), np.array(d["c"]); v = b - a; h, o = np.array(d["hinge"]), np.array(d["open_to"]); v = o - h; return unit((float(v[0]), float(v[1])))
        w = min((w for w in walls if math.dist(w["a"], w["b"]) > .02), key=lambda w: LineString([w["a"], w["b"]]).distance(Point(d["c"])), default=None); L = LineString([w["a"], w["b"]]) if w else None; r = LineString(s.out.exterior.coords)
        if L is None or r.distance(Point(d["c"])) < L.distance(Point(d["c"])): t = r.project(Point(d["c"])); a, b = r.interpolate(max(t - .1, 0)).coords[0], r.interpolate(min(t + .1, r.length)).coords[0]; return unit((b[1] - a[1], a[0] - b[0]))
        return unit((w["b"][1] - w["a"][1], w["a"][0] - w["b"][0]))

    def windows(s):
        """glazed parts of the outline: [(a, b, outward normal)]"""
        out = []
        for f in s.p.get("facade", []):
            a, b = np.array(f["a"], float), np.array(f["b"], float); L = float(np.hypot(*(b - a))) or 1; u = (b - a) / L; n = (float(u[1]), float(-u[0]))
            if f["kind"] == "curtain" or f["kind"] == "recessed": out.append((a, b, n)); continue
            for w in f.get("windows", []) + [d for d in f.get("doors", []) if d.get("kind") in ("sliding", "glass")]:
                s0, s1 = w.get("s0"), w.get("s1")
                if s0 is not None: out.append((a + u * s0, a + u * s1, n))
        return out

    def free(s, g, d=.42):
        """part of a polygon where somebody can stand"""
        g = g.buffer(-d); return areas(g.difference(s.stop.buffer(d))) if not g.is_empty else g

    def rays(s, p, a, far=40.0):
        """distance to the first wall for every angle; and whether it leaves through the outline"""
        d = np.stack([np.cos(np.radians(a)), np.sin(np.radians(a))], -1)
        def hit(E):
            if not len(E): return np.full(len(a), far)
            q, v = E[:, :2] - p, E[:, 2:] - E[:, :2]; k = d[:, None, 0] * v[None, :, 1] - d[:, None, 1] * v[None, :, 0]; k = np.where(np.abs(k) < 1e-12, 1e-12, k); t = (q[None, :, 0] * v[None, :, 1] - q[None, :, 1] * v[None, :, 0]) / k; u = (q[None, :, 0] * d[:, None, 1] - q[None, :, 1] * d[:, None, 0]) / k; return np.where((u >= -1e-6) & (u <= 1 + 1e-6) & (t > .02), t, far).min(1)
        w, o = hit(s.E), hit(s.R); return np.minimum(np.minimum(w, o), far), o < w - .02

    def outside(s):
        """what one must not walk through in front of the house: from the stage `site`"""
        if not hasattr(s, "_out"): O = read("data/site/obstacles.json", {}); L = [poly(o["poly"]) for o in O.get("obstacles", []) if o.get("poly")] + [poly(o["poly"]) for o in O.get("buildings", [])]; M = {m["file"] for m in read("data/site/manifest.json", {}).get("lists", []) if m.get("stands")}; T = [i for n in sorted(M) for i in read(f"data/instances/{n}.json", {}).get("items", []) if s.H.all.distance(Point(i["p"])) < 45]; s._out = merge([g for g in L if g.distance(s.H.all) < 45] + [Point(i["p"]).buffer(.25) if TREE.search(i["id"]) or max(size(i["id"])[:2]) > 5 else rect(*i["p"], i.get("rot", 0), *size(i["id"])[:2]) for i in T])
        return s._out

    def grid(s, out, d=.34, step=.2):
        """cells where a person fits; inside the storey, and outside it if `out` (what stands there) is given"""
        k = (out is not None, d)
        if k not in s._grid:
            b = s.out.buffer(20 if out is not None else .2).bounds; X, Y = np.arange(b[0], b[2], step), np.arange(b[1], b[3], step); gx, gy = np.meshgrid(X, Y); no = s.stop if out is None else merge([s.stop, s.shut(), out]); no = no.buffer(d); f = ~shapely.contains_xy(no, gx, gy)
            if out is None: f &= shapely.contains_xy(s.out.buffer(-.05), gx, gy)
            s._grid[k] = (b[0], b[1], step, f)
        return s._grid[k]

    def shut(s):
        """outer walls as the plan draws them: glass and solid runs of the facade without its doors"""
        L = [LineString([f["a"], f["b"]]).buffer(.12, cap_style="flat") for f in s.p.get("facade", []) if math.dist(f["a"], f["b"]) > .1] or [s.out.exterior.buffer(.1)]; D = [rect(*d["c"], ang(d["n_"]) - 90, d.get("w", .9), 1.4) for d in s.doors if d.get("kind") != "elevator" and s.out.exterior.distance(Point(d["c"])) < .8]; return cut(merge(L), merge(D)) if D else merge(L)

    def near(s, p, out=None, d=.34, reach=4.0):
        """closest free place"""
        x0, y0, h, f = s.grid(out, d); j, i = np.nonzero(f); q = (x0 + i * h - p[0]) ** 2 + (y0 + j * h - p[1]) ** 2
        if not len(q) or q.min() > reach ** 2: return tuple(float(v) for v in p)
        k = int(q.argmin()); return float(x0 + i[k] * h), float(y0 + j[k] * h)

    def way(s, a, b, out=None, d=.34):
        """length of the way on foot from a to b through the doors, None if there is none"""
        from skimage.graph import route_through_array
        x0, y0, h, f = s.grid(out, d); c = []
        for p in (a, b):
            q = s.near(p, out, d, .8); i, j = round((q[0] - x0) / h), round((q[1] - y0) / h)
            if not (0 <= j < f.shape[0] and 0 <= i < f.shape[1]) or not f[j, i]: return None
            c.append((j, i))
        L, n = _parts(f) if (k := (out is not None, d)) not in s._part else s._part[k]; s._part[k] = (L, n)
        if L[c[0]] != L[c[1]]: return None
        return route_through_array(np.where(f, 1.0, 1e6), c[0], c[1], fully_connected=True, geometric=True)[1] * h

    def places(s, g, step=.5, d=.42):
        f = s.free(g, d)
        if f.is_empty: return []
        x0, y0, x1, y1 = f.bounds; P = [(float(x), float(y)) for x in np.arange(x0, x1 + 1e-6, step) for y in np.arange(y0, y1 + 1e-6, step)]; return [p for p, k in zip(P, shapely.intersects_xy(f, *np.array(P).T)) if k] or [f.representative_point().coords[0]]

    def room(s, *kinds, best=lambda r: r["g"].area):
        return max((r for r in s.rooms if r["kind"] in kinds), key=best, default=None)

    def view(s, g, half=42, turn=5, inside=None, near=None, lookout=None, want=None, step=.5, d=.42):
        """best place and direction to show an area: as much of it as possible, nothing right in front, windows at the side.
        near = greatest distance from the facade, lookout = the windows fill the picture, want = (point, weight) that should be seen"""
        A = np.arange(0, 360, turn); U = np.stack([np.cos(np.radians(A)), np.sin(np.radians(A))], -1); n, m = int(half / turn), len(A); I = np.arange(m)[:, None]; wide, mid = (I + np.arange(-n, n + 1)) % m, (I + np.arange(-(n // 2), n // 2 + 1)) % m; best = None; W = [(LineString([a, b]), ang(o)) for a, b, o in s.glazing]; furn = shapely.union_all(s.furn) if s.furn else None; prep = g.buffer(.3); shapely.prepare(prep); step = max(step, math.sqrt(g.area / 150))
        for p in s.places(g, step, d):
            q = Point(p); D = [(l.distance(q), o) for l, o in W]; fd = min((t for t, _ in D), default=99)
            if near is not None and fd > near: continue
            r, o = s.rays(np.array(p), A); lit = o & (r < 30); t = p + U * (np.minimum(r, 9) * .6)[:, None]; v = np.minimum(r, 13) ** 2 * np.where(shapely.contains_xy(prep, *t.T), 1, .35); block = np.zeros(m)
            if furn is not None and furn.distance(q) < 1.5: x = shapely.intersection(shapely.linestrings(np.stack([np.broadcast_to(p, U.shape), p + U * 1.5], 1)), furn); block = np.where(shapely.is_empty(x), 0, np.maximum(0, 1.5 - np.nan_to_num(shapely.distance(x, q), nan=1.5)))
            w = lit[wide].mean(1); c = np.sqrt(v[wide].mean(1)) * 2 - 5 * np.maximum(0, 1.8 - r[mid].min(1)) - 3.2 * block[mid].mean(1) - block[wide].mean(1) + 7 * (np.minimum(w, .75) if lookout else 1 - np.abs(w - .35) * 1.6 if inside is None else 0)
            if lookout: side = np.min([np.abs((A - o + 180) % 360 - 180) for t, o in D if t < 9] or [np.full(m, 60.0)], 0); c = c - 2.2 * np.abs(side - 32) / 30 - .8 * max(0, 1.6 - fd) - .5 * max(0, fd - 5)
            if want: t = (ang((want[0][0] - p[0], want[0][1] - p[1])) - A + 180) % 360 - 180; c = c + want[1] * np.where(np.abs(t) < half * .7, 1, -1)
            i = int(np.argmax(c))
            if best is None or c[i] > best[0] + 1e-9: best = (float(c[i]), p, float(A[i]))
        return best and dict(p=best[1], az=best[2], score=round(best[0], 2))

    def shot(s, v, fov=64, reach=5.0, eye=EYE, pitch=-3.0):
        u = vec(v["az"]); z = s.z + eye; return dict(eye=[round(v["p"][0], 3), round(v["p"][1], 3), round(z, 3)], look=[round(v["p"][0] + u[0] * reach, 3), round(v["p"][1] + u[1] * reach, 3), round(z + math.tan(math.radians(pitch)) * reach, 3)], fov=fov)


# ------------------------------------------------------------------------------------------------ outside
class Around:
    """trees, houses, lamps between a camera and the house"""
    def __init__(s, H):
        s.H = H; f = WORK / "site/layout.json"; s.L = json.loads(f.read_text()) if f.exists() else None; s.houses = [(h["box"], h["h"]) for h in (s.L or {}).get("houses", [])]; T = []
        for n in ("plaza_trees", "site_trees"):
            for i in read(f"data/instances/{n}.json", {}).get("items", []):
                if math.dist(i["p"], ((H.box[0] + H.box[2]) / 2, (H.box[1] + H.box[3]) / 2)) < 190: b = size(i["id"]); k = i.get("s", 1); T.append((*i["p"], i["z"] + b[2] * k * .6, max(b[0], b[1]) / 2 * k * .92, b[2] * k * .42))
        s.trees = np.array(T) if T else np.zeros((0, 5)); s.points = s.skin(); z = H.ground["ffl"]; s.walls = [(poly(o["poly"]).bounds, z + o.get("top", 1.0)) for o in read("data/site/obstacles.json", {}).get("obstacles", []) if o["id"].startswith("wall_")]

    def skin(s):
        """points spread over the facades, with their outward normals"""
        out = []
        for l in s.H.levels:
            if l["role"] in ("roof", "basement"): continue
            g = s.H.slab(l) if l["role"] != "ground" else s.H.foot
            for r in polys(g)[:1]:
                c = np.array(shapely.geometry.polygon.orient(r).exterior.coords)
                for a, b in zip(c, c[1:]):
                    L = float(np.hypot(*(b - a))); n = max(1, round(L / 3.5)); u = (b - a) / L
                    for i in range(n): p = a + (b - a) * (i + .5) / n; out.append((*p, l["ffl"] + l["h"] * .5, u[1], -u[0]))
        return np.array(out)

    def hidden(s, eye):
        """share of the facade points turned towards the eye that something stands in front of"""
        P, d = s.facing(eye, s.points); T = s.trees
        if not len(P): return 1.0
        e = np.asarray(eye, float); bad = s.behind(e, d)
        if len(T):                                                                                           # only the trees between the eye and the house
            f = P[:, :2].mean(0) - e[:2]; L = np.hypot(*f); f /= L; r = T[:, :2] - e[:2]; w = r @ f; T = T[(w > -T[:, 3]) & (w < L + 25) & (np.abs(r[:, 0] * f[1] - r[:, 1] * f[0]) < 30 + T[:, 3])]
        if len(T): k = 1 / T[:, [3, 3, 4]]; o, v = (e - T[:, :3]) * k, d[:, None] * k; a, b, c = (v * v).sum(2), 2 * (v * o).sum(2), (o * o).sum(1) - 1; q = b * b - 4 * a * c; t = (-b - np.sqrt(np.maximum(q, 0))) / (2 * a); bad |= ((q > 0) & (t < 1) & (t > 0) | (c < 0)).any(1)
        return float(bad.mean())

    def cut(s, eye):
        """share of the ground 3 m in front of the house that other houses hide"""
        low = s.points[s.points[:, 2] < s.H.ground["ffl"] + s.H.ground["h"]]; P, d = s.facing(eye, np.c_[low[:, :2] + low[:, 3:5] * 3, np.full(len(low), s.H.ground["ffl"]), low[:, 3:5]]); return float(s.behind(np.asarray(eye, float), d).mean()) if len(P) else 1.0

    def facing(s, eye, P):
        """the points whose side is turned towards the eye, and the ways to them"""
        m = (eye[0] - P[:, 0]) * P[:, 3] + (eye[1] - P[:, 1]) * P[:, 4] > .5; P = P[m]; return P, P[:, :3] - np.asarray(eye, float)

    def foreground(s, eye, look, fov, wide=16 / 9, n=(24, 14)):
        """share of the picture that garden walls and neighbours fill on the near half of the way to the house"""
        e, f = np.asarray(eye, float), np.asarray(look, float) - eye; far = math.hypot(*f[:2]); f /= np.linalg.norm(f); r = np.array([f[1], -f[0], 0]) / math.hypot(f[0], f[1]); u = np.cross(r, f); t = math.tan(math.radians(fov) / 2)
        x, y = np.meshgrid((np.arange(n[0]) + .5) / n[0] * 2 - 1, (np.arange(n[1]) + .5) / n[1] * 2 - 1); d = (f + r * (x[..., None] * t * wide) + u * (y[..., None] * t)).reshape(-1, 3); bad = np.zeros(len(d), bool)
        for (x0, y0, x1, y1), h in s.houses + s.walls:
            if math.hypot(max(x0 - e[0], e[0] - x1, 0), max(y0 - e[1], e[1] - y1, 0)) > far / 2: continue
            with np.errstate(divide="ignore", invalid="ignore"): q = np.stack([((np.array(b) - e) / d) for b in ((x0, y0, -9), (x1, y1, h))]); lo, hi = q.min(0).max(1), q.max(0).min(1)
            bad |= (hi > np.maximum(lo, 0)) & (lo < far / 2)
        return float(bad.mean())

    def behind(s, e, d):
        """which of the ways d from the eye e run through a neighbour's house"""
        bad = np.zeros(len(d), bool)
        for (x0, y0, x1, y1), h in s.houses:
            with np.errstate(divide="ignore", invalid="ignore"): t = np.stack([((np.array(b) - e) / d) for b in ((x0, y0, -1), (x1, y1, h))]); lo, hi = t.min(0).max(1), t.max(0).min(1)
            bad |= (hi > np.maximum(lo, 0)) & (lo < .995)
        return bad

    def inside(s, eye, d=1.2):
        """does the camera stand in a tree or a house"""
        x, y, z = eye; return any(x0 - d < x < x1 + d and y0 - d < y < y1 + d and z < h + d for (x0, y0, x1, y1), h in s.houses) or any(math.hypot(x - t[0], y - t[1]) < t[3] + .6 and z > t[2] - t[4] - .8 or math.hypot(x - t[0], y - t[1]) < .8 for t in s.trees if abs(x - t[0]) < 9 and abs(y - t[1]) < 9 and z < t[2] + t[4] + .8) or s.H.all.distance(Point(x, y)) < d and z < s.H.top + d

    def over(s, eye, d=3.5):
        """above or right beside a neighbour's house: its roof would fill the foreground"""
        x, y = eye[:2]; return any(x0 - d < x < x1 + d and y0 - d < y < y1 + d for (x0, y0, x1, y1), _ in s.houses)


def fit(eye, P, margin=(.82, .94), start=None):
    """look and field of view that hold the points in both windows, for any pitch (the viewer's own projection, eye.seen)"""
    P = np.asarray(P, float); e = np.asarray(eye, float); look = P.mean(0) if start is None else np.array(start, float); fov = 40.0
    for _ in range(40):
        a, b = (seen(e, look, fov, P, k)[0] for k in (WIDE, TALL)); lo, hi = a.min(0), a.max(0); c = (lo + hi) / 2; f = look - e; h = np.hypot(f[0], f[1]); r = np.array([f[1], -f[0], 0]) / h; T = math.tan(math.radians(fov) / 2) * np.linalg.norm(f); look = look + r * c[0] * T * WIDE * .9 + np.array([0, 0, 1]) * c[1] * T * .8; k = max((hi - lo).max() / 2 / margin[0], (b.max(0) - b.min(0)).max() / 2 / margin[1]); fov = float(np.clip(2 * math.degrees(math.atan(math.tan(math.radians(fov) / 2) * k ** .8)), 8, 100))
    return [round(float(v), 3) for v in look], round(fov, 2)


def curve(K, per=24):
    """way of the camera through keys {eye, look, fov}, as the viewer flies it: centripetal Catmull-Rom, knots by eye and look (src/nav/math.js, spline) -> (n, 7)"""
    P = np.array([[*k["eye"], *k["look"], k["fov"]] for k in K], float)
    if len(P) < 3: t = np.linspace(0, 1, per + 1)[:, None]; return P[0] * (1 - t) + P[-1] * t
    Q = np.concatenate([[2 * P[0] - P[1]], P, [2 * P[-1] - P[-2]]]); g = np.maximum(np.sqrt(np.linalg.norm(np.diff(Q[:, :6], axis=0), axis=1)), 1e-4); u = np.arange(per)[:, None] / per; out = []
    for i in range(1, len(P)):
        a, b, c, e = Q[i - 1:i + 3]; t1, t2, t3 = g[i - 1:i + 2]; m1 = t2 * ((b - a) / t1 - (c - a) / (t1 + t2) + (c - b) / t2); m2 = t2 * ((c - b) / t2 - (e - b) / (t2 + t3) + (e - c) / t3); out.append((2 * u ** 3 - 3 * u ** 2 + 1) * b + (u ** 3 - 2 * u ** 2 + u) * m1 + (3 * u ** 2 - 2 * u ** 3) * c + (u ** 3 - u ** 2) * m2)
    return np.concatenate([*out, P[-1:]])
