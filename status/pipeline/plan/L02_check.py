#!/usr/bin/env python3
"""L02_check - does the furniture of data/layouts/L02.json fit?  With the real models, stretched and scaled like the renderer does it.

    python3 L02_check.py [office no ...]              wall / column / pair: overlap of more than 6 mm at the same height; swing: something in a door leaf
    python3 L02_check.py --settle [office no ...]     after L02_build.py --raw: smallest step that frees a chair -> NUDGE in L02_data.py
    python3 L02_check.py --desks [office no ...]      after L02_build.py --raw: step that the chairs of a private desk would need with desk_exec / desk_bench

The outlines come from the 25 mm slices of L05_check.py.  Closed outlines are filled (a drawer unit is a hollow box there) and joined to height bands,
divided where a chair slides under a table top.  Accepted as drawn: furniture with "around" (a column stands in it) or "note"."""
import json, math, sys, time
from collections import Counter

import numpy as np
from shapely import affinity
from shapely.geometry import Point, Polygon
from shapely.ops import unary_union
from shapely.strtree import STRtree

import L05_check as M
import plantools as pt

LEVEL, TOL, FREE = "L02", .006, .004
STEPS = [*np.arange(.0025, .05, .0025), *np.arange(.05, .2401, .005)]               # lengths tried by settle
BANDS = (0, .10, .35, .50, .625, .70, .775, 1.05, 3.)
_bands, _mem = {}, {}


def polys(g):
    return [q for q in (g.geoms if hasattr(g, "geoms") else [g]) if q.geom_type == "Polygon"]


def bands(id, wd, s):
    """{band: filled outline} of a model in its own frame, wd = final size, s = scale"""
    k = id, s, tuple(wd or ())
    if k not in _bands:
        S = M.shape(id, [v / s for v in wd] if wd else None)[0]
        out = {}
        for b, (z0, z1) in enumerate(zip(BANDS, BANDS[1:])):
            g = unary_union([g for n, g in S.items() if s * (n + 1) * M.DZ > z0 + .003 and s * n * M.DZ < z1 - .003] or [Polygon()])
            if not g.is_empty:
                g = unary_union([Polygon(q.exterior) for q in polys(g.buffer(.006))]).buffer(-.006).simplify(.001)
                out[b] = affinity.scale(g, s, s, origin=(0, 0))
        _bands[k] = out
    return _bands[k]


def placed(it):
    return {b: M.move(g, it) for b, g in bands(it["id"], it.get("wd"), it.get("s", 1.)).items()}


def scene(no):
    """items of an office and everything solid around it"""
    if not _mem:
        _mem.update({d: json.loads((pt.DATA / f"{d}/{LEVEL}.json").read_text()) for d in ("plan", "layouts")})
    P, i = _mem["plan"], f"{LEVEL}-{int(no):02d}"
    q = _mem["layouts"][i]["plan"]
    near = Polygon(next(r["poly"] for r in P["rooms"] if r["id"] == i)).buffer(.5)
    walls = unary_union([pt.wall_poly(w) for w in P["walls"] if pt.full_height(w)] + [pt.wall_poly(w) for w in q["walls"]] + [Polygon(P["outline"]).buffer(.4).difference(Polygon(P["inner"]))]).intersection(near)
    cols = unary_union([pt.solid_poly(s) for s in P["solids"]]).intersection(near)
    return i, [it for it in q["items"] if it["id"] != "pc_monitor"], walls, cols, q["doors"] + [d for d in P["doors"] if d.get("office") == i]


def hits(A, B):
    """widest overlap of two sets of bands and its band"""
    return max(((M.depth(A[b].intersection(B[b])), b) for b in A.keys() & B.keys()), default=(0, 0))


def check(no):
    i, I, walls, cols, doors = scene(no)
    S, out, n = [placed(k) for k in I], [], Counter(items=len(I))
    U = [unary_union(list(s.values())) for s in S]
    tag = lambda k: f"{I[k]['id']} ({I[k]['p'][0]:.2f}, {I[k]['p'][1]:.2f})"
    for k, s in enumerate(S):
        for name, solid in (("wall", walls), ("column", cols)):
            if "around" not in I[k] and U[k].intersects(solid) and (d := hits(s, dict.fromkeys(s, solid))[0]) > TOL:
                out.append((i, name, tag(k), round(d, 3)))
    T = STRtree(U)
    for a in range(len(I)):
        for b in map(int, T.query(U[a])):
            if b > a and "note" not in I[a] and "note" not in I[b]:
                n["pairs"] += 1
                d, z = hits(S[a], S[b])
                if d > TOL:
                    out.append((i, "pair", f"{tag(a)} / {tag(b)} at z {BANDS[z]}-{BANDS[z + 1]}", round(d, 3)))
    for d in doors:
        for g in M.swing(d):
            n["leaves"] += 1
            for k in map(int, T.query(g)):
                e = M.depth(U[k].intersection(g))
                if e > .02:
                    out.append((i, "swing", f"{d['id']}: {tag(k)}", round(e, 3)))
    return out, n


def around(r, n=36):
    return [(r * math.cos(a), r * math.sin(a)) for a in np.linspace(0, 2 * math.pi, n, endpoint=False)]


def free(A, d, N):
    """the bands A, moved by d, overlap the bands N nowhere by more than FREE"""
    for b in A.keys() & N.keys():
        q = affinity.translate(A[b], *d).intersection(N[b])
        if q.area > FREE * FREE and not q.buffer(-FREE / 2).is_empty:
            return False
    return True


def settle(no):
    """{(x, y): (dx, dy)}: smallest step that frees a chair from everything around it"""
    i, I, walls, cols, _ = scene(no)
    solid, S, start = walls.union(cols), [placed(k) for k in I], [tuple(k["p"]) for k in I]
    size = [math.hypot(*(it.get("wd") or (.8, .8))) / 2 for it in I]
    seat = [k for k, it in enumerate(I) if it["id"].startswith(("chair", "armchair"))]
    home, at, bad = {k: S[k] for k in seat}, {k: (0., 0.) for k in seat}, set()
    for turn in range(5):
        again = False
        for k in seat:
            disc = Point(start[k]).buffer(.75)
            N = {b: unary_union([S[j][b] for j in range(len(I)) if j != k and b in S[j] and math.dist(start[j], start[k]) < .75 + size[j]] + [solid]).intersection(disc) for b in home[k]}
            bad.discard(k)
            d = at[k] if free(home[k], at[k], N) else next((d for r in (0, *STEPS) for d in (around(r) if r else [(0., 0.)]) if free(home[k], d, N)), None)
            if d is None:
                bad.add(k)
            elif d != at[k]:
                again, at[k] = True, d
                S[k] = {b: affinity.translate(g, *d) for b, g in home[k].items()}
        if not again:
            break
    for k in seat:
        if k in bad or math.hypot(*at[k]) > .05:
            print(f"# {i} {I[k]['id']} {start[k]}: " + ("no free place" if k in bad else f"{100 * math.hypot(*at[k]):.1f} cm"), flush=True)
    return {start[k]: (round(at[k][0], 3) + 0., round(at[k][1], 3) + 0.) for k in seat if at[k] != (0., 0.)}


def desks(no):
    """largest step (m) that a chair at a desk with visitors would need because of that desk alone, for both models"""
    i, I, *_ = scene(no)
    for d in I:
        a = math.radians(d["rot"])
        at = lambda c: ((c["p"][0] - d["p"][0]) * math.cos(a) + (c["p"][1] - d["p"][1]) * math.sin(a), -(c["p"][0] - d["p"][0]) * math.sin(a) + (c["p"][1] - d["p"][1]) * math.cos(a))
        C = [c for c in I if c["id"] in ("chair_task", "chair_visitor") and abs(at(c)[0]) < d["wd"][0] / 2 + .1 and abs(at(c)[1]) < .85] if d["id"] in ("desk_exec", "desk_bench") else []
        if any(c["id"] == "chair_visitor" for c in C):
            need = {m: max(next((r for r in (0, *STEPS) if any(free(placed(c), q, placed({**d, "id": m})) for q in (around(r) if r else [(0, 0)]))), .99) for c in C) for m in ("desk_exec", "desk_bench")}
            print(f"{i} {d['id']} {d['p']}: " + ", ".join(f"{m} {100 * r:.1f} cm" for m, r in need.items()), flush=True)


if __name__ == "__main__":
    R, N, t = [], Counter(), time.time()
    for no in [a for a in sys.argv[1:] if a.isdigit()] or [str(k) for k in range(1, 19)]:
        if "--desks" in sys.argv:
            desks(no)
            continue
        if "--settle" in sys.argv:
            print(f'    "{no}": {{' + ", ".join(f"({a[0]:.3f}, {a[1]:.3f}): ({b[0]:.3f}, {b[1]:.3f})" for a, b in settle(no).items()) + "},", flush=True)
            continue
        r, n = check(no)
        for q in r:
            print(*q, flush=True)
        R, N = R + r, N + n
    if not {"--settle", "--desks"} & set(sys.argv):
        print(dict(N), "findings:", dict(Counter(q[1] for q in R)))
    print(f"# {time.time() - t:.0f} s", file=sys.stderr)
