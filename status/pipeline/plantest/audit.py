#!/usr/bin/env python3
"""The audits of the STATUS plans, for any building: plantools.audit (areas, polygons, overlaps, filling, doors, joints, facade, ids, layouts) and the
stack check (lifts, stairs, shafts, columns, core walls above each other), without the parts that are only for STATUS.

    python3 status/pipeline/plantest/audit.py buildings/hadas5/truth [L01] [--offices] [--quiet]        DIR has data/plan, data/levels.json …
    --offices   writes data/offices.json with pipeline/plan/offices.py first
Exit code 1 when something is wrong.  Printed areas: rooms with area_rule "net" are compared with their net area, everything else as in plantools.
"""
import json, math, sys
from pathlib import Path
from shapely.geometry import LineString, Point, Polygon
from shapely.ops import unary_union

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent / "plan"), str(HERE.parent / "lib")]
import plantools as pt  # noqa: E402

shape = lambda s: Polygon(s["poly"]) if "poly" in s else Point(*s["c"]).buffer(s["r"], 32)


def load(D): return json.loads((D / "data/levels.json").read_text())["levels"], {f.stem: json.loads(f.read_text()) for f in sorted((D / "data/plan").glob("[BL][0-9]*.json"))}


def audit(D, level, P, verbose=True):
    """plantools.audit with the drawing replaced by the plan's own dimensions and labels"""
    pt.DATA = HERE.parents[1] / "data"; pt._mem["cat"] = pt._catalog(); pt.DATA = D / "data"; pt.page_of = lambda p: p          # the catalogue of the furniture is shared
    pt.dims = lambda l: []                                                          # its rule (dimensions run to the axes of the walls) belongs to the brochure
    pt.labels = lambda l: [dict(no=r.get("no"), area=r["area_printed"], p=r.get("label") or r["poly"][0]) for r in P["rooms"] if r.get("area_printed") and r.get("area_check") is not False]
    P = {**P, "rooms": [{**q, "area_check": False} if q.get("area_rule") == "net" else q for q in P["rooms"]]}      # plantools measures to the wall axes; net areas are checked below
    f = D / f"data/layouts/{level}.json"; r = pt.audit(level, P, json.loads(f.read_text()) if f.exists() else {}, verbose=verbose); bad = []
    for q in P["rooms"]:                                                             # rooms labelled with their net area
        if q.get("area_printed") is None or q.get("area_rule") != "net": continue
        g = Polygon(q["poly"], q.get("holes")).difference(unary_union([shape(s) for s in P["solids"]])).area
        if abs(g - q["area_printed"]) > max(.11, .01 * q["area_printed"]): bad.append(f"{q['id']}: printed {q['area_printed']} net, drawn {g:.2f}")
    for q in P.get("dims", []):
        if abs(math.dist(q["a"], q["b"]) * 100 - q["printed_cm"]) > .3: bad.append(f"dimension {q['printed_cm']} printed, {math.dist(q['a'], q['b']) * 100:.1f} between {q['a']} and {q['b']}")
    for t in bad: print("    look:", t)
    return r["fail"] + len(bad)


def stack(levels, P):
    """stack_check.py without its list of known oddities"""
    CORE = ("core", "mamad", "shaft"); bad = 0; seq = [l["plan"] for l in levels]; roof = {l["plan"] for l in levels if l.get("role") == "roof"}
    col = lambda p: [(s["id"], shape(s)) for s in p["solids"] if s["kind"] == "column"]; big = lambda h: unary_union([Polygon(x) for x in h] or [Polygon()])
    mass = lambda p: unary_union([LineString([w["a"], w["b"]]).buffer(w["t"] / 2, cap_style=2) for w in p["walls"] if w["kind"] in CORE] + [shape(s) for s in p["solids"] if s["kind"] in ("column", "core", "pier")])
    for lo, l in zip(seq, seq[1:]):
        if lo == l: continue
        a, b = P[lo], P[l]; sh = {e["id"]: Polygon(e["shaft"]) for e in a["elevators"]}; lifts = max((Polygon(e["shaft"]).exterior.hausdorff_distance(sh[e["id"]].exterior) for e in b["elevators"] if e["id"] in sh), default=0)
        fl = lambda p: {s["id"]: [q for f in s["flights"] for t in f["treads"] for q in t] for s in p["stairs"]}; A, B = fl(a), fl(b)
        st = max((max(math.dist(p, q) for p, q in zip(A[k], B[k])) for k in B if k in A and len(A[k]) == len(B[k])), default=0); wells = max((Polygon(s["poly"]).exterior.hausdorff_distance(Polygon(t["poly"]).exterior) for s in b["stairs"] for t in a["stairs"] if s["id"] == t["id"]), default=0)
        holes = 0 if lo == seq[0] else big(b["slab"].get("holes", [])).difference(big(a["slab"].get("holes", [])).buffer(.02)).area; ca = col(a)
        on = min((max((q.intersection(r).area / q.area for _, r in ca), default=0) for _, q in col(b)), default=1)
        new = [] if l in roof else [g for g in pt._polys(mass(b).difference(mass(a).buffer(.03))) if g.area > .05]
        wrong = lifts > .01 or st > .01 or wells > .01 or holes > .5 or on < .7 or bool(new); bad += wrong
        print(f"  {lo} > {l}: lift shafts {lifts * 1000:.0f} mm, stairs {st * 1000:.0f} mm, stairwells {wells * 1000:.0f} mm, slab openings {holes:.2f} m2, columns on columns {on * 100:.0f} %, core in the air: {', '.join(f'({g.centroid.x:.1f}, {g.centroid.y:.1f}) {g.area:.2f} m2' for g in new) or '-'}{'   <-- look' if wrong else ''}")
    return bad


def offices(D):
    """data/offices.json by the script that made the one of STATUS; it passes over the entrance floor, on which Ofek 3 has offices, too"""
    f = HERE.parent / "plan/offices.py"; t = f.read_text(); a = "if L in ('L00', 'L11') or"; assert a in t; of = dict(__name__="offices", __file__=str(f)); exec(compile(t.replace(a, "if"), str(f), "exec"), of)
    of["ROOT"] = D; pt.DATA = of["pt"].DATA = D / "data"; argv, sys.argv = sys.argv, sys.argv[:1]
    try: of["main"]()
    finally: sys.argv = argv


def main():
    a = [x for x in sys.argv[1:] if not x.startswith("--")]; D = Path(a[0]).resolve(); levels, P = load(D); bad = 0
    if "--offices" in sys.argv: offices(D)
    for l, p in P.items():
        if len(a) < 2 or l in a[1:]: bad += audit(D, l, p, "--quiet" not in sys.argv)
    print("STACK"); bad += stack(levels, P); print("all right" if not bad else f"{bad} things to look at"); return bool(bad)


if __name__ == "__main__": sys.exit(main())
