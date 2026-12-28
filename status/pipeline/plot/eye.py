"""Where a camera has to stand so that the whole house is in the picture, on a wide screen and on a phone held upright. Used by `site` (keeps the way free) and by `views` (writes the shots).

The picture of a whole house (views opening, front, rear, aerial_*): all of it from the ground to the roof, FRONT metres of ground before it, SKY of the height of the picture above the roof line, both ends
inside even in the narrowest window. The numbers follow from the corners of the storeys and from the viewer's own projection (src/nav/rig.js): it gives the elevation to the lens as long as it is small, so
that verticals stay vertical, and widens the field of view in windows narrower than 1.45 : 1. One lens has to serve all windows: upright the roof line then has about a third of the height above it.
"""
from base import *                                                                                          # noqa: F401,F403

WIDE, TALL = 16 / 9, 390 / 844                                                                               # the two windows a picture is made for: the lowest and the narrowest for its field of view
SKY, BELOW, SIDE, FRONT = (.18, .23), .03, (.9, .95), 5.0                                                    # free above the roof line (the second with room to spare), below the ground in front, width used (wide, upright), metres of ground
MOST = 56.6                                                                                                  # degrees; beyond it phones no longer get the wider lens (fitFov ends at 94)
widen = lambda a: (1.45 / a) ** .6 if a < 1.45 else (2.1 / a) ** .75 if a > 2.1 else 1.0


def lens(el, h):
    """share of the elevation el (degrees) taken by the lens instead of tilting the camera, h = height of the eye above the ground (shiftAmount)"""
    if el >= 0: return 1 - float(smooth(20, 38, el))
    k = float(smooth(12, 40, h)); return 1 - float(smooth(9 - 6 * k, 24 - 13 * k, -el))


def body(az, b):
    """unit vectors of a camera turned to az and tilted by b (rad): forward, right, up"""
    c, s, C, S = math.cos(az), math.sin(az), math.cos(b), math.sin(b); return np.array([C * c, C * s, S]), np.array([s, -c, 0.0]), np.array([-S * c, -S * s, C])


def frame(eye, P, G=None, room=1.0):
    """the picture of the whole house from a place: P = its corners (n, 3), G = points of the ground in front of it, room > 1 = more of the surroundings -> (look, fov, elevation of the middle of the picture, share of its height that the house takes); None when a part stands beside or behind the eye"""
    e = np.asarray(eye, float); P = np.asarray(P, float) - e; n = len(P); Q = P if G is None else np.concatenate([P, np.asarray(G, float) - e]); a = math.atan2(*(P[:, :2] / np.maximum(np.hypot(*P[:, :2].T), 1e-6)[:, None]).mean(0)[::-1]); el = 0.0
    for _ in range(40):
        b = el * (1 - lens(math.degrees(el), e[2])); f, r, u = body(a, b); w = Q @ f; ok = w > .5
        if not ok[:n].all(): return None
        X, Y = P @ r / w[:n], (Q @ u)[ok] / w[ok]; m, h = (X.max() + X.min()) / 2, (X.max() - X.min()) / 2; y1, y0 = Y[:n].max(), Y.min(); T = max((y1 - y0) / 2 / (1 - SKY[0] - BELOW), h / WIDE / SIDE[0], h / TALL / widen(TALL) / SIDE[1]) * room
        sky = min(SKY[1], max(SKY[0], (1 - (y1 - y0) / 2 / T) / 2)); c = y1 - (1 - 2 * sky) * T; da, de = math.atan(m / math.cos(b)), b + math.atan(c) - el; a -= da; el += de                                # turned until the house stands in the middle
        if abs(da) + abs(de) < 1e-6: break
    b = el * (1 - lens(math.degrees(el), e[2])); f, _, _ = body(a, b); d, _, _ = body(a, el); z = float(d @ f); q = float(np.median(P @ f)) / z; return [round(float(v), 3) for v in e + d * q], round(2 * math.degrees(math.atan(T * z)), 2), math.degrees(el), (y1 - Y[:n].min()) / 2 / T


def seen(eye, look, fov, P, aspect):
    """picture coordinates of points, -1..1 inside, the way the viewer shows a shot; and their distance along the view"""
    e = np.asarray(eye, float); d = np.asarray(look, float) - e; az, el = math.atan2(d[1], d[0]), math.atan2(d[2], math.hypot(d[0], d[1])); f, r, u = body(az, el * (1 - lens(math.degrees(el), e[2]))); n = d / np.linalg.norm(d); z = n @ f
    T = min(math.tan(math.radians(fov) / 2) * widen(aspect), math.tan(math.radians(max(fov, 94)) / 2)) / z; P = np.asarray(P, float) - e; w = P @ f; ok = w > .1; q = np.where(ok, w, 1.0); return np.c_[P @ r / q / (T * aspect), (P @ u / q - n @ u / z) / T], np.where(ok, w, -1.0)


def before(H, d=FRONT):
    """points on the ground d metres in front of the ground floor, all around"""
    q = np.concatenate([np.array(p.exterior.coords)[:-1] for p in polys(shapely.segmentize(H.foot.buffer(d), 3.0))]); return np.c_[q, np.full(len(q), H.ground["ffl"] - .15)]


def corners(H):
    """points that stand for the house: the outline of every storey at its floor and its top"""
    out = []
    for l in H.levels:
        p = H.plans[l["plan"]]
        if not p: continue
        z1 = H.top if l is H.levels[-1] else l["ffl"] + l["h"]
        for g in polys(H.slab(l) if l["role"] != "ground" else H.foot):
            q = np.array(g.convex_hull.exterior.coords)[:-1]; out += [np.c_[q, np.full(len(q), z)] for z in (l["ffl"], z1)]
    return np.concatenate(out)


def opening(H, T):
    """the opening view: from the pavement or the open side across the corner of the two shown sides. Every place on foot is tried; wanted are a natural lens, both façades (the main one wider), nothing parked in front"""
    A, B = np.array(SIDES[T.A], float), np.array(SIDES[T.Bs], float); x0, y0, x1, y1 = H.box; c = np.array([x1 if A[0] + B[0] > 0 else x0, y1 if A[1] + B[1] > 0 else y0]); P, F = corners(H), before(H); high = H.top - H.ground["ffl"]; zone = T.zone.buffer(-12); lane = T.low.buffer(.7); shapely.prepare(lane); best = None
    La, Lb = ((x1 - x0), (y1 - y0)) if A[1] else ((y1 - y0), (x1 - x0)); parked = merge([rect(*b["p"], b["rot"], b["w"], b["l"]).buffer(.3) for b in T.bays]) if T.bays else Polygon(); allowed = zone.difference(lane).difference(T.plot.buffer(1.0)); shapely.prepare(allowed)
    others = [(np.array(g.exterior.coords), g) for g, h in getattr(T, "blockers", []) if h > 2.5]; solid = merge([g.buffer(1.5) for _, g in others]) if others else None; mine = np.array(H.all.exterior.coords) if H.all.geom_type == "Polygon" else np.array(H.all.convex_hull.exterior.coords)
    if solid is not None: allowed = allowed.difference(solid)
    def hidden(p):
        """share of the house's width that other houses of the map stand in front of, seen from p"""
        m = np.array(H.all.centroid.coords[0]) - p; b = math.atan2(m[1], m[0]); turn = lambda q: (np.arctan2(q[:, 1] - p[1], q[:, 0] - p[0]) - b + math.pi) % (2 * math.pi) - math.pi; w = turn(mine); lo, hi = w.min(), w.max(); hull = shapely.convex_hull(shapely.union(Point(p), H.all)); t = np.linspace(lo, hi, 60); bad = np.zeros(60, bool)
        for c, g in others:
            q = areas(g.intersection(hull))
            if q.area < .5: continue
            for r_ in polys(q): v = turn(np.array(r_.exterior.coords)); bad |= (t >= v.min()) & (t <= v.max())
        return float(bad.mean())
    for a in np.arange(14, 77, 3.0):
        u = A * math.cos(math.radians(a)) + B * math.sin(math.radians(a))
        for r in np.arange(max(16, .8 * high), 3.4 * max(high, .45 * (La + Lb)), 1.5):
            p = c + u * r
            if not allowed.contains(Point(p)): continue
            e = (float(p[0]), float(p[1]), T.level(p[0], p[1]) + 1.75); q = frame(e, P, F)
            if not q or q[2] > 19.5 or q[1] > MOST: continue
            sight = LineString([p, c + u * 1.0]); share = La * math.cos(math.radians(a)) / (La * math.cos(math.radians(a)) + Lb * math.sin(math.radians(a))); near = LineString([p, p - u * min(14, r * .4)])
            cost = max(0, q[1] - 48) / 7 + max(0, 34 - q[1]) / 8 + 3.0 * abs(share - .62) + (.9 if sight.intersects(parked) else 0) + (.5 if near.intersects(parked) else 0) + .012 * r + 2 * max(0, .55 - q[3]) + (.35 if T.own["inner"].contains(Point(p)) else 0)
            if best is not None and cost >= best[0]: continue
            if others: cost += 6 * hidden(p)
            if best is None or cost < best[0]: best = (cost, e, q)
    if best is None:                                                                                         # no room on foot: from above the street, as far as needed
        u = (A + B) / math.sqrt(2)
        for r in np.arange(12, 400, 2.0):
            p = c + u * r; e = (float(p[0]), float(p[1]), 2.6); q = frame(e, P, F)
            if q and q[1] < MOST and q[2] < 20: best = (9, e, q); break
        T.notes.append("opening view: no place on a pavement shows the whole house")
    _, e, (look, fov, el, _) = best; return dict(**({"blocked": round(hidden(np.array(e[:2])), 3)} if others else {}), eye=[round(v, 3) for v in e], look=look, fov=fov, el=round(el, 2), sides=[T.A, T.Bs], cost=round(best[0], 3))
