"""Stairs with railings, lift cars and shaft fittings of one storey (called by interior.py)."""
import math
import numpy as np
from shapely import affinity
from shapely.geometry import LineString, Point, Polygon, box
from shapely.ops import unary_union
from interior_plan import *
from interior_parts import CEIL, FIN, SLAB, TOP, Z0

WAIST, LANDING, RAIL_H = .15, .20, .92          # concrete thickness of a flight and of the half landing; handrail above the nosings


class Stair:
    """flights as lines (s along, 0 at the first riser): z of nosings, floors and railings"""
    def __init__(s, d, h):
        s.d, s.h, s.F = d, h, []; n = sum(f["risers"] for f in d["flights"]); s.n, s.rh, z = n, h / n, 0.0
        for f in d["flights"]:
            T = np.array(f["treads"], float); up = unit(f["up"]); k = f["risers"]
            if len(T) != k: raise ValueError(f"stair {d['id']}: {len(T)} riser lines for {k} risers")
            a = T[0]; side = left(up); w = sorted(float((p - a[0]) @ side) for p in a)
            o = a[0] + side * w[0]; S = [float((t.mean(0) - o) @ up) for t in T]
            s.F.append(dict(o=o, up=up, side=side, w=w[1] - w[0], S=S, k=k, z0=z, z1=z + k * s.rh)); z += k * s.rh
        s.mid = s.F[0]["z1"] if len(s.F) > 1 else h

    def walk(s, p):
        """height of the nosing line at plan point p (floor, landing or flight next to it)"""
        best = None
        for f in s.F:
            x, y = float((np.asarray(p) - f["o"]) @ f["up"]), float((np.asarray(p) - f["o"]) @ f["side"]); off = max(0.0, -y, y - f["w"])
            if best is None or off < best[0] - 1e-9: best = (off, x, f)
        _, x, f = best; S = f["S"]; g = (S[-1] - S[0]) / max(1, len(S) - 1)
        if x <= S[0]: return f["z0"] + (s.rh if x > S[0] - .02 else max(0.0, s.rh * (1 + (x - S[0]) / g)))
        return min(f["z1"], f["z0"] + s.rh * (1 + (x - S[0]) / g))


def bar3(part, a, b, w, h, mat):
    """rectangular bar between two 3-D points: w across (horizontal), h in the vertical plane"""
    a, b = np.asarray(a, float), np.asarray(b, float); d = b - a; l = float(np.linalg.norm(d))
    if l < 1e-4: return
    d /= l; s = np.array([d[1], -d[0], 0.0]); s = s / np.linalg.norm(s) if np.linalg.norm(s) > 1e-6 else np.array([1.0, 0, 0]); u = np.cross(s, d); R = [s * x + u * y for x, y in ((-w / 2, -h / 2), (-w / 2, h / 2), (w / 2, h / 2), (w / 2, -h / 2))]
    for i in range(4): p, q = R[i], R[(i + 1) % 4]; part.quad(mat, a + p, a + q, b + q, b + p, [(0, 0), (np.linalg.norm(q - p), 0), (np.linalg.norm(q - p), l), (0, l)])
    part.quad(mat, *[a + r for r in R[::-1]]); part.quad(mat, *[b + r for r in R])


def tube(part, path, r, mat, seg=10, caps=True):
    """round bar along a polyline, joints mitred, ends closed"""
    P = [np.asarray(q, float) for q in path]; P = [P[0]] + [b for a, b in zip(P[:-1], P[1:]) if np.linalg.norm(b - a) > 1e-4]
    if len(P) < 2: return
    D = [(b - a) / np.linalg.norm(b - a) for a, b in zip(P[:-1], P[1:])]; ref = np.array([0, 0, 1.0]) if abs(D[0][2]) < .9 else np.array([1.0, 0, 0]); s = np.cross(D[0], ref); s /= np.linalg.norm(s); V, N, U, I = [], [], [], []; L = 0.0; ang = [2 * math.pi * k / seg for k in range(seg + 1)]
    for i, p in enumerate(P):
        a, b = D[max(0, i - 1)], D[min(len(D) - 1, i)]; t = a + b; t = t / np.linalg.norm(t) if np.linalg.norm(t) > 1e-6 else b; k = 1 / max(.5, float(t @ b)); L += float(np.linalg.norm(p - P[i - 1])) if i else 0.0
        s = s - t * float(s @ t); s /= np.linalg.norm(s); u = np.cross(t, s); q = a - b; q = q / np.linalg.norm(q) if np.linalg.norm(q) > 1e-6 else None
        for g in ang:
            o = s * math.cos(g) + u * math.sin(g); w = o if q is None else o + q * float(o @ q) * (k - 1); V.append(p + w * r); N.append(o); U.append((g * r, L))
    w = seg + 1
    for i in range(len(P) - 1):
        for k in range(seg): a, b = i * w + k, i * w + k + 1; I += [[a, b, b + w], [a, b + w, a + w]]
    part.tris(mat, V, U, I, N)
    for i, d in ((0, -D[0]), (len(P) - 1, D[-1])) if caps else ():
        R = V[i * w:i * w + seg]; R = R if i else R[::-1]; e = R[0] - P[i]; e = e / np.linalg.norm(e); f = np.cross(d, e); part.tris(mat, R, [(float((q - P[i]) @ e), float((q - P[i]) @ f)) for q in R], [[0, k, k + 1] for k in range(1, seg - 1)], np.tile(d, (seg, 1)))


def around(L):
    """walls beside the stairs; those of a new building may stand at an outer wall, which the facade builds"""
    return L.mass if OWN else unary_union([L.mass, L.ext])


def stairs(B):
    L = B.L
    for d in L.P.get("stairs", []):
        try: st = Stair(d, L.h)
        except ValueError as e: L.problems.append(str(e)); continue
        B.on(0)
        for i, f in enumerate(st.F): flight(B, st, f, i)
        landing(B, st, d); rails(B, st, d)


def flight(B, st, f, i):
    """solid flight as an extruded profile, cut where the cutaway ends (steps above belong to the ceiling part)"""
    L, o, up, side, w, S, rh, z0, z1 = B.L, f["o"], f["up"], f["side"], f["w"], f["S"], st.rh, f["z0"], f["z1"]; n = len(S); g = (S[-1] - S[0]) / (n - 1); sl = rh / g; e = .006
    drop = WAIST * math.sqrt(1 + sl * sl); last = i == len(st.F) - 1; under = lambda x: z0 + (x - S[0]) * sl - drop; P = lambda x, y, z: (*(o + up * x + side * y), z)
    top = [(S[0], z0)]
    for k in range(n):
        x, zb = S[k] - (.005 if last and k == n - 1 else 0.0), z0 + (k + 1) * rh                   # the last riser stands clear of the slab edge above
        if k: top.append((x, zb - rh))
        top += [(x, zb - e), (x + e, zb)]
    if last: top[-1] = (S[-1] + .001, z1); end = [(S[-1] + .001, under(S[-1] + .001))]
    else: xe = S[0] + (z1 - LANDING - z0 + drop) / sl; end = [(S[-1] + e, z1 - LANDING), (xe, z1 - LANDING)] if xe > S[-1] + e else [(S[-1] + e, under(S[-1] + e))]
    G = Polygon(top + end + [(S[0], z0 - drop)]).buffer(0); on = lambda q: abs(q[1] - under(q[0])) < 1e-5
    hidden = lambda a, b: (abs(a[0] - b[0]) < 1e-6 and (abs(a[0] - S[0]) < 1e-6 and max(a[1], b[1]) < z0 + 1e-6 or a[0] > S[-1])) or (not last and abs(a[1] - b[1]) < 1e-6 and abs(a[1] - z1 + LANDING) < 1e-6)
    wall = [around(L).distance(Point(o + up * (S[0] + S[-1]) / 2 + side * y)) for y in (0.0, w)]
    for part, lo, hi in ((B.core, -9, TOP), (B.ceil, TOP, 99)):
        for q in polys(G.intersection(box(-9, lo, 99, hi))):
            r = rings(q)[0]; v = 0.0
            for a, b in zip(r, r[1:] + r[:1]):
                l = math.dist(a, b)
                if l < 1e-6 or hidden(a, b): continue
                mat = "concrete_light" if abs(a[1] - TOP) < 1e-6 and abs(b[1] - TOP) < 1e-6 else "plaster_white" if on(a) and on(b) else "terrazzo"
                part.quad(mat, P(a[0], w, a[1]), P(b[0], w, b[1]), P(b[0], 0, b[1]), P(a[0], 0, a[1]), [(w, v), (w, v + l), (0, v + l), (0, v)]); v += l
            for y, d in ((0.0, up), (w, -up)):
                if wall[y > 0] > .006: B.plane(part, "plaster_white", o + side * y, d, q if d is up else affinity.scale(q, -1, 1, origin=(0, 0)))
    for k in range(n - 1):                                                       # anti-slip strips
        zb = z0 + (k + 1) * rh; x = S[k]; m, q = .05, .0012; (B.core if zb <= TOP else B.ceil).quad("rubber_black", P(x + .035, w - m, zb + q), P(x + .035, m, zb + q), P(x + .075, m, zb + q), P(x + .075, w - m, zb + q))
    band = Polygon([(S[0] - .02, z0), (S[0] - .02, z0 + .09), (S[0] + (.09 - rh - .055) / sl if .09 > rh + .055 else S[0] - .02, z0 + .09), (S[0], z0 + rh + .055), (S[-1], z1 + .055), (S[-1], z1 - rh - .01), (S[0], z0 - .01)]).buffer(0)
    for y, d, k in ((0.0, -up, 1), (w, up, -1)):                                 # sloped skirting on the wall side
        c = wall[y > 0]
        if c > .05: continue
        t = .011 - c
        for part, lo, hi in ((B.core, -9, TOP), (B.ceil, TOP, 99)):
            q = band.intersection(box(-9, lo, 99, hi))
            if q.is_empty: continue
            B.plane(part, "terrazzo", o + side * (y + k * t), d, q if d is up else affinity.scale(q, -1, 1, origin=(0, 0)))
            for r in polys(q):
                R = rings(r)[0]
                for a, b in zip(R, R[1:] + R[:1]):
                    if b[0] < a[0] - .05 and a[1] > z0 + .02: A, C = (y - k * c, y + k * t); Q = [P(a[0], C, a[1]), P(b[0], C, b[1]), P(b[0], A, b[1]), P(a[0], A, a[1])]; part.quad("terrazzo", *(Q if k > 0 else Q[::-1]))


def landing(B, st, d):
    if len(st.F) < 2 or not d.get("landing"): return
    L = B.L; z = st.mid; p = Polygon(d["landing"]); e = [rect(f["o"], f["up"], *sorted((f["S"][0] if i else f["S"][-1], float(((np.array(p.centroid.coords[0])) - f["o"]) @ f["up"]))), 0, f["w"]) for i, f in enumerate(st.F)]; p = clean(unary_union([p, *e]), .002)      # up to the first and last riser
    fl = [rect(f["o"], f["up"], f["S"][0] - .3 if i else f["S"][-1] - .3, f["S"][0] if i else f["S"][-1] + .006, 0, f["w"]) for i, f in enumerate(st.F)]
    B.flat(B.core, "terrazzo", p.difference(fl[0]), z); B.flat(B.core, "plaster_white", p, z - LANDING, up=False)
    near = unary_union([rect(f["o"], f["up"], (f["S"][0] if i else f["S"][-1]) - .02, (f["S"][0] if i else f["S"][-1]) + .02, -.001, f["w"] + .001) for i, f in enumerate(st.F)])
    f = st.F[1]; sl = st.rh / ((f["S"][-1] - f["S"][0]) / (len(f["S"]) - 1)); lo = z - WAIST * math.sqrt(1 + sl * sl); a, b = f["o"] + f["up"] * f["S"][0], f["o"] + f["up"] * f["S"][0] + f["side"] * f["w"]
    if lo > z - LANDING:                                                         # step between the undersides of landing and second flight, faces the flight
        if float(np.array([(b - a)[1], -(b - a)[0]]) @ f["up"]) < 0: a, b = b, a
        B.core.quad("plaster_white", (*a, z - LANDING), (*b, z - LANDING), (*b, lo), (*a, lo))
    for r in rings(p):                                                           # free edge at the well only: flights and walls close the others
        for a, b in zip(r, r[1:] + r[:1]):
            g = LineString([a, b]).difference(near)
            for q in getattr(g, "geoms", [g]):
                if q.is_empty or q.length < .01: continue
                m = np.array(q.interpolate(.5, normalized=True).coords[0]); u = unit(np.array(b) - np.array(a))
                if L.mass.distance(Point(m)) < .006: continue
                a1, b1 = (np.array(c) for c in (q.coords[0], q.coords[-1])); B.core.quad("terrazzo", (*a1, z - LANDING), (*b1, z - LANDING), (*b1, z), (*a1, z))
    for f in L.faces:                                                            # skirting of the half landing
        if f.room is None or f.room.kind != "stairs": continue
        g = LineString([f.p + f.n * .004, f.q + f.n * .004]).intersection(mitre(p, .02))
        if g.is_empty or g.length < .1: continue
        a, b = (np.array(c) for c in (g.coords[0], g.coords[-1])); t = .012; n = f.n; h = .09
        a, b = a - n * .004, b - n * .004
        if (b - a) @ f.d < 0: a, b = b, a
        Q = lambda c, o, q: (*(c + n * o), z + q)
        B.core.quad("terrazzo", Q(a, t, 0), Q(b, t, 0), Q(b, t, h), Q(a, t, h)); B.core.quad("terrazzo", Q(a, t, h), Q(b, t, h), Q(b, 0, h), Q(a, 0, h))


def rails(B, st, d):
    """wall handrails on brackets; balustrade with vertical bars along the well"""
    L = B.L; walls = L.mass; well = Polygon(d["well"]) if d.get("well") else None; solid = around(L); beside = solid.buffer(.15)
    for line in d.get("rails", []):
        P = [np.array(q, float) for q in line]; pts = []
        for a, b in zip(P[:-1], P[1:]):
            l = float(math.dist(a, b)); u = unit(b - a); cut = {0.0, l}
            for f in st.F:                                                     # break points at the ends of the flights
                if abs(float(u @ f["up"])) < .9: continue
                for x in (f["S"][0], f["S"][0] - (f["S"][-1] - f["S"][0]) / (len(f["S"]) - 1), f["S"][-1]):
                    t = float((f["o"] + f["up"] * x - a) @ u)
                    if .02 < t < l - .02: cut.add(t)
            for t in sorted(cut): pts.append((*(a + u * t), 0.0))
        out = []
        for i, q in enumerate(pts):
            if out and math.dist(q[:2], out[-1][:2]) < .004: continue
            out.append(q)
        zs = []
        for i, q in enumerate(out):                                            # sample a little inside each piece: landings and flights meet at the same plan point
            zs.append(st.walk(q[:2]))
        Q = [np.array([q[0], q[1], z]) for q, z in zip(out, zs)]; free = walls.distance(Point(P[0])) > .12 and min(walls.distance(Point(p[:2])) for p in Q) > .12
        if not OWN and LineString(P).intersection(beside).length > .6 * LineString(P).length: free = False
        T = [q + [0, 0, RAIL_H] for q in Q]
        for part, lo, hi in ((B.core, -9, TOP + .9), (B.ceil, TOP + .9, 99)):
            for s in clip_path(T, lo, hi): tube(part, round_path(s, .05), .021, "handrail_steel", 10)
        if not free:                                                           # brackets every ~1.1 m
            for a, b in zip(T[:-1], T[1:]):
                l = float(np.linalg.norm(b - a)); k = max(1, round(l / 1.1))
                if l < .35: continue
                for i in range(k):
                    c = a + (b - a) * (i + .5) / k; near = solid.boundary; w = np.array(near.interpolate(near.project(Point(c[:2]))).coords[0]); part = B.core if c[2] < TOP + .9 else B.ceil
                    if math.dist(w, c[:2]) > .25: continue                     # before a window or an opening: no wall to hold it
                    m = c - [0, 0, .06]; tube(part, [(*c[:2], c[2] - .008), (*(c[:2] * .75 + w * .25), m[2]), (*w, m[2])], .007, "handrail_steel", 6, False)
            continue
        for a, b in zip(Q[:-1], Q[1:]):                                        # balustrade: bottom rail, bars, posts
            l = float(math.dist(a[:2], b[:2]))
            if l < .12: continue
            low = lambda c: c + np.array([0, 0, .10]);
            for part, lo, hi in ((B.core, -9, TOP), (B.ceil, TOP, 99)):
                for s in clip_path([low(a), low(b)], lo, hi): bar3(part, s[0], s[-1], .012, .035, "steel_painted_dark")
            k = max(1, math.ceil(l / .115))
            for i in range(1, k):
                c = a + (b - a) * i / k; zb, zt = c[2] + .10, c[2] + RAIL_H - .015; part = B.core if zb < TOP else B.ceil; bar(part, c[:2], zb, zt, .006, unit((b - a)[:2]))
        for c in Q:
            part = B.core if c[2] < TOP else B.ceil; bar(part, c[:2], c[2] - .02, c[2] + RAIL_H - .01, .016, unit((Q[1] - Q[0])[:2]), cap=True)


def bar(part, c, z0, z1, r, u, mat="steel_painted_dark", cap=False):
    """square bar, long faces only (cap: also the top)"""
    n = left(u); R = [c - u * r - n * r, c + u * r - n * r, c + u * r + n * r, c - u * r + n * r]
    for i in range(4):
        a, b = R[i], R[(i + 1) % 4]; part.quad(mat, (*a, z0), (*b, z0), (*b, z1), (*a, z1))
    if cap: part.quad(mat, *[(*q, z1) for q in R])


def clip_path(T, lo, hi):
    """pieces of a 3-D polyline with lo <= z <= hi"""
    out, cur = [], []
    for a, b in zip(T[:-1], T[1:]):
        a, b = np.asarray(a, float), np.asarray(b, float); t0, t1 = 0.0, 1.0; dz = b[2] - a[2]
        if abs(dz) < 1e-9:
            if not lo <= a[2] <= hi: t0, t1 = 1, 0
        else:
            q = sorted(((lo - a[2]) / dz, (hi - a[2]) / dz)); t0, t1 = max(0.0, q[0]), min(1.0, q[1])
        if t1 - t0 < 1e-6:
            if len(cur) > 1: out.append(cur)
            cur = []; continue
        p, q = a + (b - a) * t0, a + (b - a) * t1
        if not cur or np.linalg.norm(cur[-1] - p) > 1e-6:
            if len(cur) > 1: out.append(cur)
            cur = [p]
        cur.append(q)
        if t1 < 1: out.append(cur); cur = []
    if len(cur) > 1: out.append(cur)
    return out


def round_path(P, r, k=3):
    """polyline with rounded corners"""
    P = [np.asarray(p, float) for p in P]; out = [P[0]]
    for a, b, c in zip(P[:-2], P[1:-1], P[2:]):
        u, v = a - b, c - b; lu, lv = np.linalg.norm(u), np.linalg.norm(v)
        if lu < 1e-6 or lv < 1e-6: continue
        cs = float(u @ v / lu / lv)
        if cs < -.9995: continue
        d = min(r, lu * .45, lv * .45)
        if d < .034: out.append(b); continue                                     # too tight for a bend: mitred corner
        p, q = b + u / lu * d, b + v / lv * d
        for i in range(k + 1): t = i / k; out.append(p * (1 - t) ** 2 + b * 2 * t * (1 - t) + q * t * t)
    out.append(P[-1]); return out


def lifts(B):
    """one car per shaft standing at this storey, guide rails, ropes"""
    L = B.L; B.on(0)
    for e in L.P.get("elevators", []):
        car, door = np.array(e["car"], float), np.array(e["door"], float); c = car.mean(0); o = next((q for q in L.open if q.d.get("lift") == e["id"]), None)
        if o is None: L.problems.append(f"lift {e['id']}: no landing door on this floor"); continue
        out = o.n if (o.c - c) @ o.n > 0 else -o.n; u = np.array([out[1], -out[0]])                    # out = towards the landing, u = to the right seen from inside the car looking out ... x axis of the door
        q = np.array([[(p - c) @ u, (p - c) @ out] for p in car]); x0, x1, y0, y1 = q[:, 0].min(), q[:, 0].max(), q[:, 1].min(), q[:, 1].max()
        P = lambda x, y, z: (*(c + u * x + out * y), z); dx = float((o.c - c) @ u); hw = min(o.w / 2, x1 - .09, abs(x1 - dx), abs(dx - x0)) if False else min(o.w / 2, x1 - dx - .05, dx - x0 - .05); H, t = 2.34, .045
        def box_(p, mat, a, b): s = [b[i] - a[i] for i in range(3)]; m = P((a[0] + b[0]) / 2, (a[1] + b[1]) / 2, a[2]); p.box(m, s, mat, rot=math.degrees(math.atan2(u[1], u[0])))
        W = B.core
        # car shell: platform, walls (outside galvanised, inside brushed panels with a mirror at the back), front with sliding panels
        box_(W, "steel_galv", (x0, y0, -.12), (x1, y1, -.004)); W.quad("stone_beige", P(x0 + t, y0 + t, 0), P(x1 - t, y0 + t, 0), P(x1 - t, y1 - t, 0), P(x0 + t, y1 - t, 0), [(0, 0), (x1 - x0, 0), (x1 - x0, y1 - y0), (0, y1 - y0)], color=(.55, .52, .5, 1))
        for a, b in (((x0, y0), (x1, y0)), ((x1, y0), (x1, y1)), ((x0, y1), (x0, y0))):
            a, b = np.array(a), np.array(b); d = unit(b - a); n = left(d); l = float(math.dist(a, b)); G = lambda s, off, z: P(*(a + d * s + n * off), z)
            W.quad("steel_galv", G(0, 0, -.12), G(l, 0, -.12), G(l, 0, H + .02), G(0, 0, H + .02))
            m = max(2, round(l / .8)); back = abs(n[1]) > .9
            for i in range(m):
                s0, s1 = t + (l - 2 * t) * i / m + .002, t + (l - 2 * t) * (i + 1) / m - .002
                for z0, z1, mat in ((.10, 1.02, "wood_walnut"), (1.06, H - .05, "mirror" if back else "elevator_steel")):
                    W.quad(mat, G(s1, t, z0), G(s0, t, z0), G(s0, t, z1), G(s1, t, z1), [(-s1, z0), (-s0, z0), (-s0, z1), (-s1, z1)])
            q = t - .004; W.quad("steel_dark_mirror", G(l - q, q, 0), G(q, q, 0), G(q, q, H), G(l - q, q, H))
            W.quad("steel_galv", G(0, 0, H + .02), G(l, 0, H + .02), G(l - t, t, H + .02), G(t, t, H + .02)); W.quad("steel_dark_mirror", G(l - t, t, H), G(t, t, H), G(t, t, H + .02), G(l - t, t, H + .02))
            tube(W, [G(.18, t + .045, .92), G(l - .18, t + .045, .92)], .017, "handrail_steel", 8)
        for a, b in ((x0, dx - hw), (dx + hw, x1)):
            if b - a > .01: box_(W, "elevator_steel", (a, y1 - t, 0), (b, y1, H))
        box_(W, "elevator_steel", (dx - hw, y1 - t, 2.12 if o.h < 2.2 else 2.30), (dx + hw, y1, H))
        for k in (-1, 1): a, b = sorted((dx, dx + k * hw)); box_(W, "elevator_steel", (a + .001, y1 - .030, .004), (b - .001, y1 - .004, 2.31))
        box_(W, "steel_brushed", (dx + hw + .012 if x1 - dx - hw > dx - hw - x0 else dx - hw - .15, y1 - t - .008, .85), (dx + hw + .15 if x1 - dx - hw > dx - hw - x0 else dx - hw - .012, y1 - t, 1.95)) if max(x1 - dx - hw, dx - hw - x0) > .2 else None
        # roof and light belong to the ceiling part: the cutaway looks into the car
        C = B.ceil; C.quad("elevator_steel", P(x0 + q, y1 - t, H), P(x1 - q, y1 - t, H), P(x1 - q, y0 + q, H), P(x0 + q, y0 + q, H)); box_(C, "steel_galv", (x0, y0, H + .02), (x1, y1, H + .10))
        a, b, g, h = x0 + .32, x1 - .32, y0 + .32, y1 - .38; z = H - .012
        B.lights.quad("lamp_lift", P(a, h, z), P(b, h, z), P(b, g, z), P(a, g, z)); box_(C, "alu_white", (a - .03, g - .03, H - .010), (b + .03, h + .03, H - .001))
        m = P((a + b) / 2, (g + h) / 2, z); B.lamps.append(dict(office=0, c=list(m), size=[b - a, h - g], rot=math.degrees(math.atan2(u[1], u[0])), klm=1.8, kind="lift"))
        # guide rails on both sides and the ropes above the car
        S = Polygon(e["shaft"]); sx = [(np.array(p) - c) @ u for p in e["shaft"]]; lo, hi = min(sx), max(sx)
        for x, k in ((x0, -1), (x1, 1)):
            w = (x - lo) if k < 0 else (hi - x)
            if w < .05: continue
            m = x + k * min(w * .5, .06); box_(W, "steel_brushed", (m - .008, -.045, -SLAB), (m + .008, .045, TOP)); box_(C, "steel_brushed", (m - .008, -.045, TOP), (m + .008, .045, L.top))
        for x in (-.06, -.02, .02, .06): tube(C, [P(x, 0, H + .1), P(x, 0, L.top)], .006, "steel_brushed", 5, False)


def shafts(B):
    """risers in the service shafts (visible in the cutaway) and in the open cupboards nothing"""
    L = B.L; B.on(0); mats = ("steel_galv", "metal_white", "steel_galv", "metal_black", "plastic_grey")
    for r in L.rooms:
        if r.kind != "shaft": continue
        g = mitre(r.poly.difference(L.mass), -.07)
        for p in polys(g):
            x0, y0, x1, y1 = p.bounds; w, h = x1 - x0, y1 - y0; lx = w > h; l, b = max(w, h), min(w, h)
            if b < .10: continue
            d = min(.42, b * .85, l * .45); A = lambda s, q: (x0 + s, y0 + q) if lx else (x0 + q, y0 + s); s = 0.0
            if l > .7:                                                          # rectangular duct first
                a = min(.8, l * .42); c = A(a / 2, b / 2)
                if p.contains(Point(c)): duct(B, c, (a, d) if lx else (d, a), L)
                s = a + .10
            i = 0
            while s < l - .06:
                rr = (.055, .038, .055, .03)[i % 4]; c = A(s + rr, b * (.3 if i % 2 else .68))
                if s + 2 * rr > l: break
                if mitre(p, .03).contains(Point(c)): pipe(B, c, rr, mats[i % 5], L)
                s += 2 * rr + .055; i += 1


def pipe(B, c, r, mat, L):
    B.core.cyl(c, r, -SLAB, TOP, mat, seg=10, top="metal_black"); B.ceil.cyl(c, r, TOP, L.top, mat, seg=10)


def duct(B, c, size, L):
    B.core.box((*c, -SLAB), (*size, SLAB + TOP), "steel_galv", faces="xXyY"); B.core.box((*c, TOP - .02), (*size, .019), "metal_black", faces="Z"); B.ceil.box((*c, TOP), (*size, L.top - TOP), "steel_galv", faces="xXyY")


def fittings(B):
    """small things the plan draws as symbols: tactile strips, air grilles, the sleeve of the shelter ventilation, riser boxes and panels"""
    L = B.L; B.on(0); W = B.core
    for y in L.P.get("symbols", []):
        nm, g = y["name"], Polygon(y["poly"]); r = L.by_id.get(y.get("room")); c = np.array(g.centroid.coords[0]); x0, y0, x1, y1 = g.bounds
        if nm == "tactile_strip":                                                # stainless studs, 25 mm wide, 5 mm high
            nx, ny = max(1, round((x1 - x0) / .06)), max(1, round((y1 - y0) / .06)); px, py = (x1 - x0) / nx, (y1 - y0) / ny; free = mitre(g.difference(L.mass), -.02)
            for i in range(nx):
                for j in range(ny):
                    p = (x0 + (i + .5) * px, y0 + (j + .5) * py)
                    if free.covers(Point(p)): W.cyl(p, .0140, 0, .0045, "handrail_steel", seg=6, top="handrail_steel", r1=.0095)
        elif nm in ("air_grille", "vent_sleeve"):
            faces = [f for f in L.faces if f.room is not None and (f.room is r or nm == "vent_sleeve") and Point(c).distance(LineString([f.p, f.q])) < .45 and 0 < float((c - f.p) @ f.d) < f.L]
            faces.sort(key=lambda f: Point(c).distance(LineString([f.p, f.q])))
            if not faces: L.problems.append(f"{y.get('uid', nm)}: no wall face next to it"); continue
            if nm == "air_grille":
                f = faces[0]; s = float((c - f.p) @ f.d); w = abs(float(np.ptp(np.array(y["poly"]) @ f.d))); h, z = .40, 2.30; P = lambda a, o, q: (*(f.p + f.d * (s + a) + f.n * o), q); fr = .028
                B.plane(W, "metal_black", f.p, f.d, box(s - w / 2 + fr, z + fr, s + w / 2 - fr, z + h - fr), off=.002)
                for a0, a1, q0, q1 in ((-w / 2, w / 2, z, z + fr), (-w / 2, w / 2, z + h - fr, z + h), (-w / 2, -w / 2 + fr, z + fr, z + h - fr), (w / 2 - fr, w / 2, z + fr, z + h - fr)): slab(W, "alu_white", P, a0, a1, q0, q1, 0, .014)
                n = round((h - 2 * fr) / .034)
                for i in range(n): q = z + fr + (h - 2 * fr) * (i + .5) / n; W.quad("alu_white", P(-w / 2 + fr, .012, q - .011), P(w / 2 - fr, .012, q - .011), P(w / 2 - fr, .003, q + .011), P(-w / 2 + fr, .003, q + .011))
            else:
                seen = []
                for f in faces[:4]:                                              # a flange on both sides of the wall
                    if any(f.n @ q > .9 for q in seen): continue
                    seen.append(f.n); s = float((c - f.p) @ f.d); over = [o.h for o in L.open if o.poly.distance(Point(c)) < .3 and abs(float((c - o.c) @ o.u)) < o.w / 2 + .19]; z = max(over) + .30 if over else 1.95; m = f.p + f.d * s; ax = np.array([*f.n, 0.0])
                    for r0, r1, o0, o1, mat in ((.175, .175, 0, .012, "metal_white"), (.115, .115, .012, .060, "metal_white"), (.135, .120, .060, .085, "steel_galv")): ring_solid(W, np.array([*m, z]), ax, r0, r1, o0, o1, mat)
                    for k in range(8): a = math.pi / 4 * k; p = np.array([*(m + f.d * .148 * math.cos(a)), z + .148 * math.sin(a)]); ring_solid(W, p, ax, .010, .008, .012, .020, "steel_galv", 6)
        elif nm == "riser_box": W.box((*c, 0), (x1 - x0, y1 - y0, 1.1), "metal_white", bevel=.004)
        elif nm == "inner_panel":                                                # sheet panels in front of the risers of a cupboard, floor to ceiling, one field per 0.9 m
            R = np.array(orient(g.minimum_rotated_rectangle).exterior.coords)[:3]; a, b = R[1] - R[0], R[2] - R[1]; a, b = (a, b) if a @ a > b @ b else (b, a); l, w, u = math.hypot(*a) - .004, math.hypot(*b), unit(a); n = max(1, round(l / .9))
            for i in range(n): m = c + u * l * ((i + .5) / n - .5); W.box((*m, 0), (l / n - .003, w, CEIL - .004), "metal_white", rot=math.degrees(math.atan2(u[1], u[0])), bevel=.002)


def slab(part, mat, P, a0, a1, z0, z1, o0, o1):
    """flat bar on a wall: front and four sides"""
    part.quad(mat, P(a0, o1, z0), P(a1, o1, z0), P(a1, o1, z1), P(a0, o1, z1)); part.quad(mat, P(a0, o0, z0), P(a1, o0, z0), P(a1, o1, z0), P(a0, o1, z0)); part.quad(mat, P(a0, o1, z1), P(a1, o1, z1), P(a1, o0, z1), P(a0, o0, z1))
    part.quad(mat, P(a0, o0, z0), P(a0, o1, z0), P(a0, o1, z1), P(a0, o0, z1)); part.quad(mat, P(a1, o1, z0), P(a1, o0, z0), P(a1, o0, z1), P(a1, o1, z1))


def ring_solid(part, c, ax, r0, r1, o0, o1, mat, seg=24):
    """disc or cone on a wall along the horizontal axis ax, closed at the outer end"""
    u = np.array([-ax[1], ax[0], 0.0]); v = np.array([0, 0, 1.0]); V, N, I = [], [], []
    for j in range(seg + 1): a = 2 * math.pi * j / seg; q = u * math.cos(a) + v * math.sin(a); V += [c + ax * o0 + q * r0, c + ax * o1 + q * r1]; N += [q, q]
    for j in range(seg): I += [[2 * j, 2 * j + 2, 2 * j + 3], [2 * j, 2 * j + 3, 2 * j + 1]]
    A = np.array(V); f = I[0]
    if np.cross(A[f[1]] - A[f[0]], A[f[2]] - A[f[0]]) @ np.array(N[0]) < 0: I = [q[::-1] for q in I]
    part.tris(mat, V, [(j // 2 * .03, j % 2 * .05) for j in range(len(V))], I, N); R = [c + ax * o1 + (u * math.cos(2 * math.pi * j / seg) + v * math.sin(2 * math.pi * j / seg)) * r1 for j in range(seg)]; T = [[0, j, j + 1] for j in range(1, seg - 1)]
    if np.cross(R[1] - R[0], R[2] - R[0]) @ ax < 0: T = [t[::-1] for t in T]
    part.tris(mat, R, [(float(p @ u), p[2]) for p in R], T, np.tile(ax, (seg, 1)))
