#!/usr/bin/env python3
"""Plants known errors into a copy of an exact plan and asks compare.py for them.   python3 status/pipeline/plantest/test_compare.py   (about 20 s)"""
import copy, json, math, sys, tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent; sys.path.insert(0, str(HERE))
from compare import Floor, compare, load, rect                                                   # noqa: E402

TRUTH = HERE.parents[2] / "buildings/hadas5/truth"; PT = {"a", "b", "c", "p", "hinge", "open_to", "hinge2", "open_to2", "label"}; RING = {"poly", "outline", "inner", "outer", "shaft", "car", "door", "landing", "well", "path"}


# walls of a floor as it was recognised (mm: ax ay bx by t) and the turn of its alignment: a plain union of shapely 2.2 loses the outer wall 152 20701 152 23747
WALLS = "3 11700 8177 11700 153, 9952 21299 17102 21299 201, 32399 8625 32399 15600 150, 27799 8626 27799 15599 201, 13501 8615 13501 15500 201, 9951 15400 16798 15400 200, 26998 8700 33824 8700 150, 37799 9264 37799 15600 149, 1 6750 10725 6750 151, 24900 8599 24900 15600 200, 2 24149 16798 24149 301, 8101 6674 8101 24300 152, 16650 10898 16650 15501 101, 10051 8625 10051 21748 150, 19101 11550 23301 11550 303, 10125 8700 14300 8700 150, 17100 15450 30151 15450 301, 10800 182 10800 6825 150, 18952 11905 18952 15601 300, 9977 12000 13603 12000 101, 23499 8700 27698 8700 201, 23199 8797 23199 11894 203, 23150 11398 23150 15601 301, 18900 8799 18900 11401 201, 13599 8700 18999 8700 201, 21052 9199 21052 11701 201, 13401 10950 19001 10950 102, 22999 14299 25000 14299 101, 152 -2 152 20701 302, 16950 15301 16950 24298 302, 23040 131 23040 1811 81, 17460 129 17460 1809 83, 35550 15450 44544 15450 301, 10050 21399 10050 24300 201, 17752 15190 19102 15190 160, 17700 10048 19001 10048 101, 152 20701 152 23747 302, 17751 8599 17751 11000 101, 15552 8599 15552 11003 101, 30151 15450 35551 15450 301, 18798 9299 23301 9299 201, 23000 13350 25000 13350 101, -1 15469 152 15469 58, 19426 9300 20524 9302 203, 21577 9300 22674 9303 204, 40796 9339 43304 9339 150"
TURN = (0.9999999994851995, 3.208739896717117e-05, -3.208739896717117e-05, 0.9999999994851995, -0.00019291143318866943, -5.995144715065237e-05)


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
        def turn(v, x, y): c, s = math.cos(math.radians(v)), math.sin(math.radians(v)); return lambda p: [p[0] * c - p[1] * s + x, p[0] * s + p[1] * c + y]
        P = {"L01": copy.deepcopy(A["L01"])}; P["L01"]["walls"] += [dict(moved(w, turn(75, 52, 6)), id=w["id"] + "-B") for w in A["L01"]["walls"] if max(w["a"][0], w["b"][0]) < 22]; write(tmp / "wings", P); write(tmp / "lying", moved(P, turn(-75, 3, 9))); q = compare(tmp / "wings", tmp / "lying", quiet=True)
        ok(abs(q["align"]["turn"] - 75) < .02 and not q["align"]["mirror"] and q["total"]["iou"] > .97, f"two wings at 75 degrees, the result lies along the other one: found back (turn {q['align']['turn']}, IoU {q['total']['iou']})")
        W = [[int(v) / 1000 for v in w.split()] for w in WALLS.split(", ")]; F = Floor(dict(walls=[dict(id=str(i), kind="core", a=w[:2], b=w[2:4], t=w[4]) for i, w in enumerate(W)]), TURN); lost = [w["id"] for w in F.real if rect(w["a"], w["b"], w["t"]).difference(F.mass.buffer(.001)).area > .001]
        ok(len(F.real) == 46 and not lost, f"no wall disappears when the walls of a floor are joined: {lost}")
        r = R(moved(copy.deepcopy(A), lambda p: [40 - p[0], p[1]]), "mirror"); ok(r["align"]["mirror"], "a mirrored plan is reported")
        r = R(moved(copy.deepcopy(A), lambda p: [p[0] * 1.02, p[1] * 1.02]), "scale"); ok(abs(1 / r["align"]["scale"] - 1.02) < .001, f"2 % too large: {1 / r['align']['scale']:.4f}")
        P = copy.deepcopy(A); p = P["L01"]; w = next(w for w in p["walls"] if w["id"] == "L01-w-2-3"); p["walls"].remove(w); p["walls"].append(dict(id="ghost", kind="partition", a=[3, 14], b=[3, 18], t=.1)); next(w for w in p["walls"] if w["id"] == "C-wing-W")["t"] = .25; p["doors"] = [d for d in p["doors"] if d["id"] != "L01-d-02"]
        next(d for d in p["doors"] if d["id"] == "L01-d-03")["c"][0] += .2; c = next(s for s in p["solids"] if s["id"] == "col-A4"); c["c"][0] += .1; e = next(s for s in p["solids"] if s["id"] == "col-A5"); p["solids"].remove(e); p["facade"][2]["windows"].pop(); p["facade"][0]["stations"].pop(5)
        a, b = (next(r for r in p["rooms"] if r["id"] == f"L01-0{k}") for k in (2, 3)); p["rooms"].remove(b); a["poly"] = [a["poly"][0], b["poly"][1], b["poly"][2], a["poly"][3]]; p["elevators"].pop(); P["L02"] = moved(P["L02"], lambda q: [q[0] + .06, q[1]]); P["L02"]["stairs"][1]["flights"].reverse()
        g = next(r for r in p["facade"] if r["kind"] == "punched" and len(r["windows"]) > 5); g["depth"] = .17; g["windows"][0]["sill"] = None; s = p["stairs"][0]; s["direction_up"] = [-v for v in s["direction_up"]]; s["flights"][0]["risers"] += 1; p["stairs"][1].pop("landing"); o = next(r for r in p["rooms"] if r["id"] == "L01-06"); x, y = (min(q[i] for q in o["poly"]) + .3 for i in (0, 1)); p["rooms"].append(dict(id="box", kind="office", poly=[[x, y], [x + 3, y], [x + 3, y + 3], [x, y + 3]]))
        next(d for d in p["doors"] if d["id"] == "L01-d-04")["h"] = 2.5; x = [i for i in p["fixtures"] if i["id"] == "wc_pan"]; p["fixtures"].remove(x[0]); x[1]["rot"] += 90; p["fixtures"] += [dict(id="urinal", p=[20.0, 7.5], rot=0), dict(id="fridge", p=[4.0, 4.0], rot=0)]; r = R(P, "errors"); q = r["floors"]["L01"]
        ok(abs(q["walls"]["missing_m"] - 6.5) < .4, f"a wall of 6.5 m missing: {q['walls']['missing_m']}"); ok(abs(q["walls"]["extra_m"] - 4) < .2, f"a wall of 4 m too many: {q['walls']['extra_m']}"); ok(.4 < q["walls"]["t_err_cm"] < 1.6, f"one wall 10 cm too thick: mean {q['walls']['t_err_cm']} cm")
        ok(q["doors"]["missed_ids"] == ["L01-d-02"] and 15 < q["doors"]["pos_max_cm"] < 25, f"one door missing, one 20 cm off (3 cm less, the other floor pulls the common position): {q['doors']['missed_ids']}, {q['doors']['pos_max_cm']}"); ok(q["columns"]["found"] == q["columns"]["true"] - 1 and q["columns"]["pos_cm"] > .5, "one column missing, one moved"); ok(q["windows"]["missed"] == 1 and q["facade"]["mullions_found"] == q["facade"]["mullions"] - 1, "one window and one mullion missing")
        ok("L01-02" in q["rooms"]["missed"] + q["rooms"]["extra"] or "L01-03" in q["rooms"]["missed"], "two offices joined: a room is missed"); ok(q["lifts"]["true"] - q["lifts"]["found"] == 1, "one lift missing"); o = r["floors"]["L02"]["off"][0] - q["off"][0]; ok(abs(abs(o) - .06) < .012, f"one floor 6 cm off the others: {o * 100:.1f} cm")
        ok(abs(q["facade"]["depth_max_cm"] - 13) < .1 and q["windows"]["pos_cm"] < 3.5 and q["windows"]["heights_ok"] == q["windows"]["found"] - 1, f"a front 13 cm too thin does not move its windows: {q['facade']['depth_max_cm']} cm, windows {q['windows']['pos_cm']} cm; one sill missing")
        ok(q["stairs"]["risers"] == [1, 2] and q["stairs"]["direction"] == [1, 2] and q["doors"]["heights"][1] - q["doors"]["heights"][0] == 1, "one stair with a riser too many and the wrong way up, one door too high"); ok(q["stairs"]["landing"] == [1, 2], "one half landing missing"); ok(q["stairs"]["first_step"] == [2, 2] and r["floors"]["L02"]["stairs"]["first_step"] == [1, 2], "one stair that begins with the other flight"); ok(q["rooms"]["inside_office"] == 1, "a room inside an office is counted as such")
        i = q["fittings"]; ok((i["true"] - i["found"], i["extra"], i["turn"][1] - i["turn"][0]) == (1, 1, 1), "one pan missing, one turned, a urinal in the corridor; a fridge in an office does not count")
        P = {"L00": load(TRUTH)["L00"]}; Q = copy.deepcopy(P); r = next(r for r in Q["L00"]["facade"] if r["kind"] == "curtain" and r.get("doors")); d = r["doors"][0]; r["stations"] = sorted([s for s in r["stations"] if not d["s0"] < s < d["s1"]] + [d["s0"], d["s1"]]); write(tmp / "g", P); write(tmp / "h", Q); q = compare(tmp / "g", tmp / "h", quiet=True)["floors"]["L00"]["facade"]; ok(q["mullions"] == q["mullions_found"] and not q["mullions_extra"], "posts at the sides of a shop door instead of the module: not an error")
        P = {"L01": copy.deepcopy(A["L01"])}; p = P["L01"]; d = next(d for d in p["doors"] if d["id"] == "L01-d-02"); p["doors"].remove(d); p["elevators"].pop(); write(tmp / "ask", P); (tmp / "ask/report").mkdir(); (tmp / "ask/report/questions.json").write_text(json.dumps([dict(level="L01", what="is there a door?", at=d["c"])]))
        P = {"L01": copy.deepcopy(A["L01"])}; x, y = [r for r in P["L01"]["rooms"] if r["kind"] == "office"][:2]; x["name_he"], x["no"] = x["name_he"].rsplit(" ", 1); y["name_he"], y["no"] = y["name_he"].rsplit(" ", 1)[0], None; write(tmp / "names", P); q = compare(tmp / "a", tmp / "names", ["L01"], quiet=True)["floors"]["L01"]["rooms"]; ok(q["names_he"][1] - q["names_he"][0] == 1 and len(q["wrong_name"]) == 1, f"a number in a field of its own belongs to the name, a number that is gone does not: {q['wrong_name']}")
        q = compare(tmp / "a", tmp / "ask", ["L01"], quiet=True)["total"]; ok(q["questions"] == 1 and q["faults"] == dict(doors=[1, 0], lifts=[1, 1]), f"a door missing and asked about, a lift missing and nobody asks [faults, silent]: {q['faults']}")
    print("all right" if not bad else f"{len(bad)} wrong"); return bool(bad)


if __name__ == "__main__": sys.exit(main())
