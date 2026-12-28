#!/usr/bin/env python3
"""bld_exterior.glb: what belongs to no single storey, absolute heights: plinth, parapet with its cap, canopy of the main entrance, the building's name.

The node names begin with the level a piece belongs to (ground floor, roof), so the viewer shows and hides it with that level.
    python3 status/pipeline/shell/exterior.py"""
from facade import *
from facade import face
from rooftop import height, houses, roof, tops
from shapely.affinity import scale as scaled, translate as moved
import letters

BASE = -.60                                                              # the plinth goes on below the pavement, whatever the ground does; over a basement it ends in the slab
nodes = lambda id: {k: f"{id}/{k}" for k in PARTS}


# ------------------------------------------------------------------ plinth
def plinth(K, S, N, base):
    p = K.part(N["walls"]); back = lambda a, b: a[0] == b[0] == .30 or a[1] == b[1] == base
    sweep(p, Trail(S.out, True), [(.016, base), (.30, base), (.30, -.012), (.021, -.012), (.016, -.017)], "fac_slate", skip=[back], cuts=2.4)


# ------------------------------------------------------------------ parapet
class Edge:
    """the parapet along one side of the outline: pieces (s0, s1, h, t)"""
    def __init__(s, e, W, none, room):
        R, iv = e.R, []
        for w in W:
            a, b = np.array(w["a"], float), np.array(w["b"], float); u = (b - a) / max(1e-9, math.dist(a, b))
            if abs(u @ R.t) < .998 or max(abs(R.d_of(a)), abs(R.d_of(b))) > w["t"] / 2 + .12: continue
            x0, x1 = sorted((R.s_of(a), R.s_of(b))); x0, x1 = (0.0 if x0 < .36 else x0), (R.L if x1 > R.L - .36 else x1); x1 - x0 > .05 and iv.append([x0, x1, float(w.get("h") or 1.1), w["t"]])
        if none: iv = [[0.0, R.L, 1.1, .2]]
        for a, b in room:                                                # head house on the line of the façade: its wall takes over
            iv = [q for x0, x1, h, t in iv for q in ([x0, min(x1, a), h, t], [max(x0, b), x1, h, t]) if q[1] - q[0] > .05]
        s.e, s.R = e, R; iv.sort(); s.iv = []
        for q in iv:
            if s.iv and q[0] - s.iv[-1][1] < .02 and abs(q[2] - s.iv[-1][2]) < .01: s.iv[-1][1] = max(s.iv[-1][1], q[1])
            else: s.iv.append(q)

    def reaches(s, end): return next((q for q in s.iv if (q[0] < .001 if end == 0 else q[1] > s.R.L - .001)), None)


def parapet(K, S, P, z0, N, look, H):
    """the façade of the top storey goes on above the roof: glazed runs as closed bays on the same mullion lines, solid walls in the same stone; cap with drip edges, mitred at the corners"""
    W = [w for w in P["walls"] if w["kind"] == "parapet" and not w.get("glass") and not w.get("screen")]; E = []; p, T = K.part(N["walls"]), K.part(N["trim"])
    for e in S.E:
        on = []
        for h in H:                                                      # sides of the head houses that stand on this line
            for a, b in zip(h["outline"], h["outline"][1:] + h["outline"][:1]):
                if max(abs(e.R.d_of(a)), abs(e.R.d_of(b))) < .06 and math.dist(a, b) > .5: on.append(tuple(sorted((e.R.s_of(a), e.R.s_of(b)))))
        E.append(Edge(e, W, not W, on))
    n = len(E); hi = max([q[2] for d in E for q in d.iv] or [1.1])
    for i, d in enumerate(E):
        for x0, x1, h, t in d.iv:
            zt = z0 + h - .058                                           # under the cap
            for q in d.e.parts:
                a, b = max(x0, q.a), min(x1, q.b); full = (a <= q.a + .002, b >= q.b - .002)
                if b - a < .05: continue
                if not q.glass:
                    ss = [v for v in columns(q.a, q.b, S.jambs_of(q), look.wide) if a + .15 < v < b - .15]; ends = tuple((v[0], v[1].e.R) if v and f else None for v, f in zip(q.end, full)); on = all(E[(i + k) % n].reaches(1 - j) for j, k in ((0, -1), (1, 1)) if ends[j])
                    cladding(p, d.R, a, b, courses(z0, zt + .03, [], look.row), [], look, ends if on else (None, None), key="parapet", ss=[a, *ss, b]); continue
                a, b = a - q.a, b - q.a; R = Run({"id": q.R.id + "p", "a": list(q.R.xy(a)), "b": list(q.R.xy(b)), "stations": [v - a for v in q.R.st if a - .001 <= v <= b + .001], "profile": q.R.f.get("profile")}); ends = tuple("corner" if v and f else "wall" for v, f in zip(q.end, full))
                curtain(K, R, q.sys, [(z0, zt, "spandrel" if look.spandrel else "screen", "stack", "head")], ends, (), (), None, no_fin=[R.st[0]] * (ends[0] == "corner") + [R.st[-1]] * (ends[1] == "corner"), nodes=N, frame_mat=look.fm, in_mat=look.infm, neck_mat=look.neck, lids=False, room=inside(R, q.end[0] and q.end[0][1].R, q.end[1] and q.end[1][1].R, q.D, q.end[0] and q.end[0][1].D, q.end[1] and q.end[1][1].D) if "corner" in ends else (None, None))
            r0, r1 = E[i - 1].reaches(1) if x0 < .001 else None, E[(i + 1) % n].reaches(0) if x1 > d.R.L - .001 else None       # room side: plain metal sheet from corner to corner
            s0 = d.R.s_of(meet(E[i - 1].R, r0[3], d.R, t)) if r0 else x0; s1 = d.R.s_of(meet(d.R, t, E[(i + 1) % n].R, r1[3])) if r1 else x1; m = max(1, round((s1 - s0) / 2.7))
            for k in range(m): a, b = s0 + (s1 - s0) * k / m, s0 + (s1 - s0) * (k + 1) / m; rect(p, d.R, a + .003 * (k > 0), b - .003 * (k < m - 1), z0 - .15, zt + .03, t, "fac_panel", False, ao(.95 - .03 * rnd("pp", i, k)))
            rect(p, d.R, s0, s1, z0 - .15, zt + .03, t - .012, "fac_joint", False)
    for k, A, B in S.meets:                                              # corner units of the glazed parapets
        i, j = (next(n_ for n_, e in enumerate(S.E) if e is q.e) for q in (A, B)); u, v = E[i].reaches(1), E[j].reaches(0)
        if A.glass and u and v and k == "mitre": zt = z0 + min(u[2], v[2]) - .058; corner(K, A.R, B.R, A.sys, B.sys, A.R.st[-1], B.R.st[0], z0, zt, N, mat=look.fm, in_mat=look.infm, stack=(True, False), inner=(z0, zt))
        elif A.glass and u and v: w = .057; r = [A.R.xy(A.R.L - w, 0), meet(A.R, 0, B.R, 0), B.R.xy(w, 0), B.R.xy(w, B.D), meet(A.R, A.D, B.R, B.D), A.R.xy(A.R.L - w, A.D)]; vbar(K.part(N["frames"]), WORLD, [tuple(map(float, v_)) for v_ in r], z0 + JOINT, z0 + u[2] - .058, look.fm)
    for pts, closed, h, t in chains(E): coping(T, Trail(pts, closed), z0 + h, t, look.fm); q = K.part(N["proxy"], rt="proxy"); sweep(q, Trail(pts, closed), [(0, z0), (t, z0), (t, z0 + h), (0, z0 + h)], look.clad)
    return E, hi


def chains(E):
    """continuous lengths of parapet around the corners → (points, closed, h, t)"""
    n = len(E); out = []; todo = [(i, k) for i, d in enumerate(E) for k in range(len(d.iv))]
    at = lambda i, k: E[i].iv[k]; nxt = lambda i, k: next(((((i + 1) % n), j) for j, q in enumerate(E[(i + 1) % n].iv) if at(i, k)[1] > E[i].R.L - .001 and q[0] < .001 and abs(q[2] - at(i, k)[2]) < .01), None)
    follows = {nxt(*q) for q in todo} - {None}; starts = [q for q in todo if q not in follows]; seen = set()
    for q in starts + todo:
        if q in seen: continue
        c = [q]; seen.add(q)
        while (m := nxt(*c[-1])) and m not in seen: c.append(m); seen.add(m)
        closed = nxt(*c[-1]) == c[0] and len(c) > 2; pts = [tuple(map(float, E[i].R.xy(at(i, k)[0]))) for i, k in c]
        if not closed: i, k = c[-1]; pts.append(tuple(map(float, E[i].R.xy(at(i, k)[1]))))
        out.append((pts, closed, at(*q)[2], at(*q)[3]))
    return out


# ------------------------------------------------------------------ entrance
def main_door(S):
    """the door that leads to the lobby, otherwise the widest one: (outline edge, piece, door)"""
    D = [(e, q, d) for e in S.E for q in e.parts for d in (q.doors if q.glass else q.door)]
    if not D: return None
    def rank(v):
        e, q, d = v; s = d["s"] + q.a if q.glass else (d["s0"] + d["s1"]) / 2; m = Point(*e.R.xy(s, 1.2)); r = next((r for r in S.P["rooms"] if Polygon(r["poly"]).buffer(.05).contains(m)), None); return ({"lobby": 3, "corridor": 2, "office": 1}.get(r and r["kind"], 0) if not (r and r["kind"] == "stairs") else 0, d["w"])
    return max(D, key=rank)


def relief(p, R, geo, d0, d1, face_, side, back=None):
    """polygons in (s, z), standing out from depth d1 to d0 (d0 < d1)"""
    for g in polys_of(geo):
        rings = [ccw(list(g.exterior.coords)[:-1])] + [ccw(list(h.coords)[:-1])[::-1] for h in g.interiors]; v, t = triangulate(rings[0], rings[1:]); nn = (*R.n, 0); p.tris(face_, [R.P(a, d0, b) for a, b in v], v, t, np.tile(nn, (len(v), 1)))
        if back: p.tris(back, [R.P(a, d1, b) for a, b in v], v, t[:, ::-1], np.tile((*-R.n, 0), (len(v), 1)))
        for r in rings:
            u = 0.0; q = np.array(r); n = len(q); e = np.roll(q, -1, 0) - q; le = np.linalg.norm(e, axis=1); nr = np.stack([e[:, 1], -e[:, 0]], 1) / np.maximum(le, 1e-9)[:, None]
            for i in range(n):
                j = (i + 1) % n
                if le[i] < 1e-6: continue
                a = nr[i] + nr[i - 1] if nr[i] @ nr[i - 1] > .82 else nr[i]; b = nr[i] + nr[j] if nr[i] @ nr[j] > .82 else nr[i]; a, b = a / np.linalg.norm(a), b / np.linalg.norm(b); w = lambda m: (float(R.t[0] * m[0]), float(R.t[1] * m[0]), float(m[1])); A, B = q[i], q[j]
                p.tris(side, [R.P(A[0], d0, A[1]), R.P(A[0], d1, A[1]), R.P(B[0], d1, B[1]), R.P(B[0], d0, B[1])], [(u, 0), (u, d1 - d0), (u + le[i], d1 - d0), (u + le[i], 0)], [[0, 1, 2], [0, 2, 3]], [w(a), w(a), w(b), w(b)]); u += le[i]


def sign(K, R, s, z, cap, wide, node, look, d=0.0, light=True):
    """names of the building as single letters in front of a wall, capital height `cap`, centred at s; both languages side by side if there is room. A halo behind them glows in the dark"""
    B = building().get("name") or {}; L = [letters.line(B[k]) for k in ("en", "he") if B.get(k)]; L = [q for q in L if q[0]]
    if not L: return 0
    gap = 1.5; w = sum(q[1] for q in L) + gap * (len(L) - 1)
    if len(L) > 1 and w * cap > wide: L = L[:1]; w = L[0][1]
    k = min(cap, wide / w); x = s - w * k / 2; g = []
    for q in L: g += [moved(scaled(v, k, k, origin=(0, 0)), x, z) for v in q[0]]; x += (q[1] + gap) * k
    p = K.part(node); body = unary_union(g); face_, side = ("fac_letter", look.fm) if light else (look.fm, look.fm); relief(p, R, body, d - .085, d - .035, face_, side, "fac_halo"); relief(p, R, body.buffer(-.010 * min(1, k / .3)).simplify(.0005), d - .035, d - .002, "fac_halo", "fac_halo"); return w * k


def canopy(K, R, s, w, z, N, look, deep=1.6, t=.16):
    """thin metal roof above the main door where nothing else covers it: box with drip edge, boarded underside with lamps, line of light in the front edge, two rods to the wall"""
    T = K.part(N["trim"]); a, b = s - w / 2, s + w / 2; pts = [R.xy(a, .01), R.xy(a, -deep), R.xy(b, -deep), R.xy(b, .01)]; path = Trail(pts); e = .006
    sweep(T, path, [(0, z + .004), (0, z + t - e), (e, z + t), (.06, z + t), (.06, z + t - .03), (.045, z + t - .03), (.045, z + .03), (.045, z), (.004, z)], look.fm, False, False); g = Polygon([R.xy(a + .045, .0), R.xy(a + .045, -deep + .045), R.xy(b - .045, -deep + .045), R.xy(b - .045, .0)])
    n = max(2, round(w / 1.3)); L = [tuple(map(float, R.xy(a + w * (i + .5) / n, -deep * .55))) for i in range(n)]; soffit(K, g, z + .012, N, "fac_soffit", tuple(R.t), 1.2, L); flat_poly(T, "roof_sheet", g, z + t - .032, True)
    led_h(K, R.moved(-deep), a + .02, b - .02, 0.0, z + t * .5, N["led"], w=.035, proud=.004)
    return z + t


def entrance(K, S, N, look):
    v = main_door(S)
    if not v: return
    e, q, d = v; s = d["s"] + q.a if q.glass else (d["s0"] + d["s1"]) / 2; c = e.R.xy(s, -.5); over = next((g for g in S.over if g.buffer(.05).contains(Point(*c))), None); z = S.ceil
    if over is not None:                                                 # the storey above covers the door: name on the closing band
        up = ccw(S.above["outline"]); r = ring_of(over); front = [f for f in (Run((a, b)) for a, b in zip(r, r[1:] + r[:1])) if f.t @ e.R.t > .95 and f.d_of(c) > 0]
        f = max(front, key=lambda f: f.L) if front else None
        if f and look.sign: h = S.h - z; sign(K, f, f.s_of(c) if not front else f.L / 2, z + h * .29, h * .42, f.L - .5, N["signs"], look, d=0.0, light=look.dark)
        return
    w = min(max(d["w"] + 2.4, 4.2), e.R.L - .4); s = min(max(s, w / 2 + .2), e.R.L - w / 2 - .2); zc = min(d["h"] + .42, S.ceil - .05)
    if look.canopy: top = canopy(K, e.R, s, w, zc, N, look)
    if look.sign: sign(K, e.R, s, S.ceil + (S.h - S.ceil) * .26, (S.h - S.ceil) * .46, w * 1.6, N["signs"], look, d=q.sys.cap[0] if q.glass else 0.0, light=q.glass or look.kind == "metal")


def make(out=None):
    look = Look(); K = Kit(); L = levels(); g = next(l for l in L if l["role"] == "ground") if any(l["role"] == "ground" for l in L) else L[0]; top, _ = tops(); P, l, z0 = roof()
    S0 = storey(load_level(g["plan"]), float(g["h"]), ceiling(g["id"]), "ground", look, above(g), True, K); St = storey(load_level(top["plan"]), float(top["h"]), ceiling(top["id"]), "top", look, None, top is g, K); N0, N1 = {**nodes(g["id"]), "signs": g["id"] + "/signs"}, nodes(l["id"])
    safely("plinth", plinth, K, S0, N0, .05 - read("data/levels.json")["slab"] if any(l["role"] == "basement" for l in L) else BASE); safely("parapet", parapet, K, St, P, z0, N1, look, houses(P, height(l))); safely("entrance", entrance, K, S0, N0, look)
    f = Path(out) if out else ROOT / "assets/geo/bld_exterior.glb"; note = saved(K, f); vis = {n: p.tri_count() for n, p in K.parts.items()}
    print(f"{f.name}: {sum(v for k, v in vis.items() if 'proxy' not in k)} triangles {vis}, {f.stat().st_size / 1e6:.2f} MB{note}" + (f", assumed: {'; '.join(P['assumed'])}" if P.get("assumed") else ""))


if __name__ == "__main__": make()
