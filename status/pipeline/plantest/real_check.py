#!/usr/bin/env python3
"""Results of real drawings against what can be counted on the sheet (real/expect.json); there is no exact plan of them.

    python3 status/pipeline/plantest/real_check.py NAME=BUILDING_FOLDER …        names: library offices air_force clinic fire_station school_age
One line per sheet: kind and scale the reader gave, size of the building, numbers of doors, rooms, columns, stairs, lifts (found / counted); areas = rooms
whose size agrees within 4 % with one of the printed areas, every printed area used once."""
import json, sys
from pathlib import Path

E = json.loads((Path(__file__).resolve().parent / "real/expect.json").read_text())


def poly(p): return abs(sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(p, p[1:] + p[:1]))) / 2


def check(name, root):
    e, root = E[name], Path(root); out = dict(sheet=name); f = root / "work/sheets.json"
    if not f.exists(): return dict(out, kind="not read")
    S = json.loads(f.read_text())["sheets"]; s = next((q for q in S if len(S) > 1 and q.get("page") == e.get("page")), S[0]); more = [q["sheet"].split("#")[-1] for q in S if q is not s and q["kind"] == "plan"]; per = s.get("per_m"); out["kind"] = s["kind"] + ("" if s["kind"] == e["kind"] else " WRONG"); out["title"] = str(s.get("title"))[:26]
    out["scale"] = "none" if not per else f"1:{72 / .0254 / per:.1f} ({(72 / .0254 / per / e['scale'] - 1) * 100:+.1f} %)"; n = s.get("north"); out["north"] = "-" if "north" not in e else f"{n['deg']:.0f} of {e['north']}" if n else f"none of {e['north']}"; P = sorted((root / "data/plan").glob("L*.json")) + sorted((root / "data/plan").glob("B*.json"))
    if len(S) > 1: out["other_plans"] = f"{len(more)} ({' '.join(more)})"                 # a whole set of drawings: pages that are no plan of a storey of their own and were taken for one
    if not P: return dict(out, size="no plan")
    P = json.loads(P[0].read_text()); x, y = ([p[i] for p in P["outline"]] for i in (0, 1)); w, h = max(x) - min(x), max(y) - min(y); w, h = (h, w) if (w > h) != (e["size"][0] > e["size"][1]) else (w, h); out["size"] = f"{w:.2f} x {h:.2f} of {e['size'][0]} x {e['size'][1]}"; out["walls"] = str(len(P["walls"]))
    doors = [d for d in P["doors"] if d["kind"] != "elevator" and d.get("leaf") != "cubicle"] + [d for r in P.get("facade", []) for d in r.get("doors", [])]; got = dict(doors=len(doors), double=sum(bool(d.get("hinge2")) or d["kind"] == "double" for d in doors), rooms=len(P["rooms"]), windows=sum(len(r.get("windows", [])) for r in P.get("facade", [])), columns=sum(q.get("kind", "column") == "column" for q in P["solids"]), stairs=len(P["stairs"]), lifts=len(P["elevators"]))
    for k, v in got.items(): out[k] = f"{v}/{e[k]}" if k in e else str(v)
    if "gross_m2" in e: out["gross"] = f"{poly(P['outline']):.0f} of {e['gross_m2']:.0f} m2"
    if "area_sf" in e:
        left = [a * .09290304 for a in e["area_sf"]]; hit = 0
        for r in sorted((r.get("area_poly") or 0 for r in P["rooms"]), reverse=True):
            a = min(left, key=lambda a: abs(a - r), default=None)
            if a and abs(a - r) < .04 * a: left.remove(a); hit += 1
        out["areas"] = f"{hit}/{len(e['area_sf'])}"
    return out


def main():
    R = [check(*a.split("=", 1)) for a in sys.argv[1:]]; K = [k for k in ("sheet", "kind", "title", "scale", "north", "size", "gross", "other_plans", "walls", "doors", "double", "rooms", "areas", "windows", "columns", "stairs", "lifts") if any(k in r for r in R)]; L = [K] + [[r.get(k, "-") for k in K] for r in R]; W = [max(len(str(r[i])) for r in L) for i in range(len(K))]
    for r in L: print("  ".join(str(v).ljust(w) for v, w in zip(r, W)).rstrip())


if __name__ == "__main__": main()
