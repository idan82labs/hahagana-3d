#!/usr/bin/env python3
"""Plants known errors into a copy of an exact plan and asks compare.py for them.   python3 status/pipeline/plantest/test_compare.py   (about 20 s)"""
import copy, json, math, sys, tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent; sys.path.insert(0, str(HERE))
from compare import compare, load                                                   # noqa: E402

TRUTH = HERE.parents[2] / "buildings/hadas5/truth"; PT = {"a", "b", "c", "p", "hinge", "open_to", "hinge2", "open_to2", "label"}; RING = {"poly", "outline", "inner", "outer", "shaft", "car", "door", "landing", "well", "path"}


def moved(o, f, key=None):
    """every point of a plan put through f"""
    if isinstance(o, dict): return {k: moved(v, f, k) for k, v in o.items()}
    if isinstance(o, list):
        if key in PT and len(o) == 2 and all(isinstance(v, (int, float)) for v in o): return f(o)
        if key in RING and o and isinstance(o[0], list): return [f(p) for p in o]
        if key in ("holes", "treads", "rails"): return [[f(p) for p in r] for r in o]
        return [moved(v, f) for v in o]
    return o


def write(d, P):
    (d / "data/plan").mkdir(parents=True)
    for l, p in P.items(): p = {k: v for k, v in p.items() if k != "_lay"}; (d / f"data/plan/{l}.json").write_text(json.dumps(p))


def main():
    A = load(TRUTH); A = {l: A[l] for l in ("L01", "L02")}; bad = []; ok = lambda c, t: (print("  ok  " if c else "  BAD ", t), c or bad.append(t))
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp); write(tmp / "a", A); R = lambda P, n: (write(tmp / n, P), compare(tmp / "a", tmp / n, quiet=True))[1]
        t = math.radians(91.7); f = lambda p: [p[0] * math.cos(t) - p[1] * math.sin(t) + 31.4, p[0] * math.sin(t) + p[1] * math.cos(t) - 7.7]
        r = R(moved(copy.deepcopy(A), f), "turned"); q = r["floors"]["L01"]; ok(abs(r["align"]["turn"] + 91.7) < .02 and not r["align"]["mirror"] and q["walls"]["iou"] > .97 and q["doors"]["missed"] == 0 and q["doors"]["turn"][0] == q["doors"]["turn"][1] and q["rooms"]["found"] == q["rooms"]["true"], f"turned by 91.7 degrees and moved: found back (turn {r['align']['turn']}, IoU {q['walls']['iou']})")
        r = R(moved(copy.deepcopy(A), lambda p: [40 - p[0], p[1]]), "mirror"); ok(r["align"]["mirror"], "a mirrored plan is reported")
        r = R(moved(copy.deepcopy(A), lambda p: [p[0] * 1.02, p[1] * 1.02]), "scale"); ok(abs(1 / r["align"]["scale"] - 1.02) < .001, f"2 % too large: {1 / r['align']['scale']:.4f}")
        P = copy.deepcopy(A); p = P["L01"]; w = next(w for w in p["walls"] if w["id"] == "L01-w-2-3"); p["walls"].remove(w); p["walls"].append(dict(id="ghost", kind="partition", a=[3, 14], b=[3, 18], t=.1)); next(w for w in p["walls"] if w["id"] == "C-wing-W")["t"] = .25; p["doors"] = [d for d in p["doors"] if d["id"] != "L01-d-02"]
        next(d for d in p["doors"] if d["id"] == "L01-d-03")["c"][0] += .2; c = next(s for s in p["solids"] if s["id"] == "col-A4"); c["c"][0] += .1; e = next(s for s in p["solids"] if s["id"] == "col-A5"); p["solids"].remove(e); p["facade"][2]["windows"].pop(); p["facade"][0]["stations"].pop(5)
        a, b = (next(r for r in p["rooms"] if r["id"] == f"L01-0{k}") for k in (2, 3)); p["rooms"].remove(b); a["poly"] = [a["poly"][0], b["poly"][1], b["poly"][2], a["poly"][3]]; p["elevators"].pop(); P["L02"] = moved(P["L02"], lambda q: [q[0] + .06, q[1]])
        g = next(r for r in p["facade"] if r["kind"] == "punched" and len(r["windows"]) > 5); g["depth"] = .17; g["windows"][0]["sill"] = None; s = p["stairs"][0]; s["direction_up"] = [-v for v in s["direction_up"]]; s["flights"][0]["risers"] += 1; o = next(r for r in p["rooms"] if r["id"] == "L01-06"); x, y = (min(q[i] for q in o["poly"]) + .3 for i in (0, 1)); p["rooms"].append(dict(id="box", kind="office", poly=[[x, y], [x + 3, y], [x + 3, y + 3], [x, y + 3]]))
        next(d for d in p["doors"] if d["id"] == "L01-d-04")["h"] = 2.5; x = [i for i in p["fixtures"] if i["id"] == "wc_pan"]; p["fixtures"].remove(x[0]); x[1]["rot"] += 90; p["fixtures"] += [dict(id="urinal", p=[20.0, 7.5], rot=0), dict(id="fridge", p=[4.0, 4.0], rot=0)]; r = R(P, "errors"); q = r["floors"]["L01"]
        ok(abs(q["walls"]["missing_m"] - 6.5) < .4, f"a wall of 6.5 m missing: {q['walls']['missing_m']}"); ok(abs(q["walls"]["extra_m"] - 4) < .2, f"a wall of 4 m too many: {q['walls']['extra_m']}"); ok(.4 < q["walls"]["t_err_cm"] < 1.6, f"one wall 10 cm too thick: mean {q['walls']['t_err_cm']} cm")
        ok(q["doors"]["missed_ids"] == ["L01-d-02"] and 15 < q["doors"]["pos_max_cm"] < 25, f"one door missing, one 20 cm off (3 cm less, the other floor pulls the common position): {q['doors']['missed_ids']}, {q['doors']['pos_max_cm']}"); ok(q["columns"]["found"] == q["columns"]["true"] - 1 and q["columns"]["pos_cm"] > .5, "one column missing, one moved"); ok(q["windows"]["missed"] == 1 and q["facade"]["mullions_found"] == q["facade"]["mullions"] - 1, "one window and one mullion missing")
        ok("L01-02" in q["rooms"]["missed"] + q["rooms"]["extra"] or "L01-03" in q["rooms"]["missed"], "two offices joined: a room is missed"); ok(q["lifts"]["true"] - q["lifts"]["found"] == 1, "one lift missing"); o = r["floors"]["L02"]["off"][0] - q["off"][0]; ok(abs(abs(o) - .06) < .012, f"one floor 6 cm off the others: {o * 100:.1f} cm")
        ok(abs(q["facade"]["depth_max_cm"] - 13) < .1 and q["windows"]["pos_cm"] < 3.5 and q["windows"]["heights_ok"] == q["windows"]["found"] - 1, f"a front 13 cm too thin does not move its windows: {q['facade']['depth_max_cm']} cm, windows {q['windows']['pos_cm']} cm; one sill missing")
        ok(q["stairs"]["risers"] == [1, 2] and q["stairs"]["direction"] == [1, 2] and q["doors"]["heights"][1] - q["doors"]["heights"][0] == 1, "one stair with a riser too many and the wrong way up, one door too high"); ok(q["rooms"]["inside_office"] == 1, "a room inside an office is counted as such")
        i = q["fittings"]; ok((i["true"] - i["found"], i["extra"], i["turn"][1] - i["turn"][0]) == (1, 1, 1), "one pan missing, one turned, a urinal in the corridor; a fridge in an office does not count")
        P = {"L00": load(TRUTH)["L00"]}; Q = copy.deepcopy(P); r = next(r for r in Q["L00"]["facade"] if r["kind"] == "curtain" and r.get("doors")); d = r["doors"][0]; r["stations"] = sorted([s for s in r["stations"] if not d["s0"] < s < d["s1"]] + [d["s0"], d["s1"]]); write(tmp / "g", P); write(tmp / "h", Q); q = compare(tmp / "g", tmp / "h", quiet=True)["floors"]["L00"]["facade"]; ok(q["mullions"] == q["mullions_found"] and not q["mullions_extra"], "posts at the sides of a shop door instead of the module: not an error")
        P = {"L01": copy.deepcopy(A["L01"])}; p = P["L01"]; d = next(d for d in p["doors"] if d["id"] == "L01-d-02"); p["doors"].remove(d); p["elevators"].pop(); write(tmp / "ask", P); (tmp / "ask/report").mkdir(); (tmp / "ask/report/questions.json").write_text(json.dumps([dict(level="L01", what="is there a door?", at=d["c"])]))
        q = compare(tmp / "a", tmp / "ask", ["L01"], quiet=True)["total"]; ok(q["questions"] == 1 and q["faults"] == dict(doors=[1, 0], lifts=[1, 1]), f"a door missing and asked about, a lift missing and nobody asks [faults, silent]: {q['faults']}")
    print("all right" if not bad else f"{len(bad)} wrong"); return bool(bad)


if __name__ == "__main__": sys.exit(main())
