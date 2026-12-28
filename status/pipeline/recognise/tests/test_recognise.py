"""test_recognise - an invented house, drawn by synth.py, through the stages `plan` and `check`: python3 status/pipeline/recognise/tests/test_recognise.py [NAME …]
No PDF or DXF is needed. About 5 s of CPU per drawing."""
import gzip
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent)]
import correct
import measure
import synth
import words

RUN = [sys.executable, str(HERE.parent / "run.py")]


def house():
    """24 x 12 m: four offices along a corridor, a WC, windows on the long sides, the entrance at the end of the corridor"""
    W, D, F, R = [], [], [], []
    wall = lambda i, a, b, t, kind: W.append(dict(id=i, a=a, b=b, t=t, kind=kind, office=None))
    wall("S", [0, .15], [24, .15], .3, "ext_solid")
    wall("N", [24, 11.85], [0, 11.85], .3, "ext_solid")
    wall("W", [.15, 11.7], [.15, .3], .3, "ext_solid")
    wall("E", [23.85, .3], [23.85, 11.7], .3, "ext_solid")
    wall("c1", [.3, 5.05], [23.7, 5.05], .1, "demising")
    wall("c2", [.3, 6.95], [23.7, 6.95], .1, "demising")
    wall("p1", [12, .3], [12, 5.0], .1, "demising")
    wall("p2", [9, 7.0], [9, 11.7], .1, "demising")
    wall("p3", [12, 7.0], [12, 11.7], .1, "wc")

    def door(i, w, x, y, side, width=.9):
        D.append(dict(id=i, kind="single", wall=w, c=[x, y], w=width, h=2.1, hinge=[x - width / 2, y + side * .05], open_to=[x - width / 2, y + side * (.05 + width)]))
    door("d1", "c1", 3, 5.05, -1)
    door("d2", "c1", 15, 5.05, -1)
    door("d3", "c2", 3, 6.95, 1)
    door("d4", "c2", 10.5, 6.95, 1)
    door("d5", "c2", 15, 6.95, 1)
    D.append(dict(id="main", kind="single", wall="E", c=[23.85, 6.0], w=1.0, h=2.1, hinge=[23.7, 5.5], open_to=[22.7, 5.5]))
    for i, a, b in (("S", [0, 0], [24, 0]), ("N", [24, 12], [0, 12])):
        F.append(dict(id=i, a=a, b=b, depth=.3, kind="punched", stations=[], doors=[], windows=[dict(s0=s, s1=s + 1.6) for s in (1.5, 5, 13.5, 17, 20.5)]))

    def room(i, kind, he, x0, y0, x1, y1, area=True):
        A = (x1 - x0) * (y1 - y0)
        R.append(dict(id=i, kind=kind, name_he=he, name_en=he, poly=[[x0, y0], [x1, y0], [x1, y1], [x0, y1]], area_poly=round(A, 2), area_printed=round(A) if area else None, label=[(x0 + x1) / 2, (y0 + y1) / 2]))
    room("o1", "office", "משרד 1", .3, .3, 11.95, 5)
    room("o2", "office", "משרד 2", 12.05, .3, 23.7, 5)
    room("o3", "office", "משרד 3", .3, 7, 8.95, 11.7)
    room("o4", "office", "משרד 4", 12.05, 7, 23.7, 11.7)
    room("wc", "wc", "שירותים", 9.05, 7, 11.95, 11.7, False)
    room("co", "corridor", "מסדרון", .3, 5.1, 23.7, 6.9, False)
    return dict(schema="status-plan/1", level="L00", outline=[[0, 0], [24, 0], [24, 12], [0, 12]], walls=W, doors=D, facade=F, rooms=R, solids=[dict(id="C1", poly=[[18, 2], [18.4, 2], [18.4, 2.4], [18, 2.4]])], stairs=[], elevators=[], fixtures=[])


def stage(root, D, corrections=None):
    """the drawing D of one storey through both stages -> (plan, questions, exit code of `check`, bytes of the plan)"""
    root = Path(root)
    (root / "work/draw").mkdir(parents=True, exist_ok=True)
    with gzip.open(root / "work/draw/s.json.gz", "wt") as f:
        json.dump(D, f, default=float)
    s = dict(sheet="s.pdf#1", file="input/s.pdf", page=1, part=None, kind="plan", title="", level="L00", applies_to=["L00"], floors=[0], role="ground", scale=100, per_m=D["per_m"], scale_sure=.9, turn=0, north=None, source="vector", sure=.9, why=[], ask=[], draw="work/draw/s.json.gz", image=None, marks=[], counts={})
    (root / "work/sheets.json").write_text(json.dumps(dict(schema="sheets/1", sheets=[s])))
    (root / "building.json").write_text(json.dumps(dict(schema="showcase-building/1", id="house", name=dict(en="House", he="בית"), storeys=dict(ground=3.5), place=dict(bearing=0))))
    if corrections is not None:
        (root / "corrections.json").write_text(json.dumps(dict(schema="showcase-corrections/1", items=corrections)))
    env = {**os.environ, "SHOWCASE_ROOT": str(root)}
    r = subprocess.run(RUN, env=env, capture_output=True, text=True)
    if r.returncode == 3:                                         # nothing to go on with
        return None, json.loads((root / "report/questions.json").read_text()), 3, b""
    assert r.returncode == 0, r.stdout[-1500:] + r.stderr[-1500:]
    c = subprocess.run([*RUN, "--check"], env=env, capture_output=True, text=True)
    assert c.returncode in (0, 3), c.stdout[-1500:] + c.stderr[-1500:]
    raw = (root / "data/plan/L00.json").read_bytes()
    return json.loads(raw), json.loads((root / "report/questions.json").read_text()), c.returncode, raw


def test_words():
    assert words.area("A 125 SF") == 11.6 and words.area("0 SF") == 0 and words.number("P 0 SF") is None and words.number("משרד 4") == "4"
    T = [dict(s=s, at=[0, -.3 * i], h=.2, rot=0, box=[-1, -.3 * i - .1, 1, -.3 * i + .1]) for i, s in enumerate(["EXAM 3", "A 125 SF", "P 60 SF"])]
    B = words.blocks(T)
    assert len(B) == 1 and B[0]["name"] == "EXAM 3" and B[0]["area"] == 11.6 and B[0]["no"] == "3", B


def test_name_apart(tmp):
    """the area stands two lines below the name: still one room with both"""
    D = synth.draw(house())
    for t in D["texts"]:
        if t["s"].endswith('מ"ר'):
            t["at"][1] -= .35 * D["per_m"]
            t["box"][1] -= .35 * D["per_m"]
            t["box"][3] -= .35 * D["per_m"]
    P, _, _, _ = stage(tmp, D)
    R = [r for r in P["rooms"] if r["kind"] == "office"]
    assert sorted(r["name_he"] for r in R) == ["משרד 1", "משרד 2", "משרד 3", "משרד 4"] and all(r["area_printed"] for r in R), [(r["name_he"], r["area_printed"]) for r in R]


def test_corrections_file(tmp):
    f = Path(tmp) / "corrections.json"
    f.write_text(json.dumps(dict(items=[dict(op="wall", level="L00", a=[0, 0], b=[1, 0]), dict(op="nonsense"), dict(op="remove", level="L00", what="roof", at=[0, 0]), dict(op="door", level="L00")])))
    items, bad = correct.load(f)
    assert len(items) == 1 and len(bad) == 3, (items, bad)


def test_area_below_name():
    """an area centred well under a name belongs to it, not to the name in the next room"""
    t = lambda s, x, y, h: dict(s=s, at=[x, y], h=h, rot=0, box=[x - .1 * len(s), y - h / 2, x + .1 * len(s), y + h / 2])
    B = words.blocks([t("BAY HALL", 0, 1, .3), t("4139 SF", 0, 0, .23), t("STORE", 6, 1, .3), t("90 SF", 6, 0, .23), t("90 SF", 12, 0, .23)])
    G = {b["name"]: b["area"] for b in B}
    assert abs(G["BAY HALL"] - 384.5) < .1 and abs(G["STORE"] - 8.4) < .1 and "" in G, G


def test_arc_runs_on():
    """two leaves meet in the middle although the arc of one runs on into the wall"""
    import openings
    a = openings.Leaf(np.array([0., 0.]), .9, np.array([.9, 0.]), np.array([0., .9]), .1, 90, 0)
    q = np.radians(-10)
    b = openings.Leaf(np.array([1.8, 0.]), .9, np.array([1.8 - .9 * np.cos(q), .9 * np.sin(q)]), np.array([1.8, .9]), .3, 100, 1)
    a.twin = b.twin = True
    D = openings.doubles([a, b])
    assert len(D) == 1 and D[0][1] is not None and np.hypot(*(b.p - [.9, 0])) < 1e-6, D


def test_sizes_and_risers():
    """a sill belongs to the size beside it, a line of risers names no room"""
    t = lambda s, x, y: dict(s=s, at=[x, y], h=.2, rot=0, box=[x - .1 * len(s), y - .1, x + .1 * len(s), y + .1])
    N = words.sort_texts([t("180/120", 0, 0), t("ס=1.00", 0, -.3), t("90/210", 9, 0), t("20 רומים 17/28", 20, 0), t("18 risers @ 170/280", 30, 0), t("לובי", 40, 0)])
    assert [(q["w"], q["h"], q["sill"]) for q in N["sizes"]] == [(1.8, 1.2, 1.0), (.9, 2.1, None)], N["sizes"]
    assert [(n, round(a, 3), round(b, 3)) for _, n, a, b in N["steps"]] == [(20, .17, .28), (18, .17, .28)] and [q["s"] for q in N["names"]] == ["לובי"], N


def box_(x0, y0, x1, y1):
    return [[x0, y0], [x1, y0], [x1, y1], [x0, y1]]


def storey_of(x1=20, doors=(), rooms=()):
    """as much of a plan file as the stop rules look at: x1 x 10 m, a lift, a stair, doors in the south wall"""
    c = [[0, 0], [x1, 0], [x1, 10], [0, 10]]
    F = [dict(id=f"F{i}", a=a, b=b, depth=.3, kind="punched", stations=[], windows=[], doors=[dict(id=f"D{x}", c=[x, 0], w=.9) for x in doors] if not i else []) for i, (a, b) in enumerate(zip(c, c[1:] + c[:1]))]
    W = [dict(id="s", a=[0, .15], b=[x1, .15], t=.3, kind="ext_solid")]
    return dict(outline=c, rooms=list(rooms), stairs=[dict(id="T", poly=box_(2, 4, 4, 9))], elevators=[dict(id="E", car=box_(5, 4, 7, 6))], facade=F, walls=W, doors=[], slab=dict(outer=c), source=dict(sheet="x"))


def stops(P, short={}, accepted=()):
    import ask
    A = ask.Asked()
    told = ask.cannot_stand(A, P, dict(accepted=list(accepted), floors={lv: dict(facts=dict(short=v)) for lv, v in short.items()}), {})
    return [q for q in A.list() if q.get("stop")], A.list(), told


def test_doors_into_the_air():
    """three doors into the air stop the run, one is a question, a balcony behind it none; at the entrance they are doors"""
    P = {lv: storey_of(doors=(9, 12, 15)) for lv in ("L00", "L01", "L02")}
    P["L02"]["rooms"] = [dict(id="b", kind="balcony_shared", poly=box_(8, -2, 16, 0))]
    S, Q, _ = stops(P)
    assert len(S) == 1 and [p["level"] for p in S[0]["places"]] == ["L01"] * 3 and '"op": "windows"' in S[0]["answer"], Q
    assert not stops(P, accepted=["L01"])[1]
    P["L01"] = storey_of(doors=(9,))
    S, Q, _ = stops(P)
    assert not S and len(Q) == 1, Q


def test_a_storey_without_the_lift():
    P = {lv: storey_of() for lv in ("L-1", "L00", "L01", "L02")}
    assert not stops(P)[1]
    P["L01"]["elevators"], P["L01"]["stairs"] = [], []
    S, Q, told = stops(P)
    assert len(S) == 2 and all(q["level"] == "L01" for q in S) and told == {("elevators", "L01"), ("stairs", "L01")}, Q
    P = {lv: storey_of() for lv in ("L-1", "L00", "L01", "L02")}
    P["L-1"]["elevators"] = P["L02"]["elevators"] = []            # it need not go down to the cellar or up to the top
    assert not stops(P)[1]


def test_cut_short():
    """a storey that ends where its own drawing goes on: a stop with the wall that is missing; empty paper or a terrace explains it"""
    import floors
    P = {"L00": storey_of(), "L01": storey_of(17), "L02": storey_of()}
    wall = np.array([[17, 0, 20, 0], [17, .3, 20, .3], [20, 0, 20, 10], [19.7, 0, 19.7, 10], [17, 10, 20, 10], [17, 9.7, 20, 9.7]], float)
    lines = lambda L: {lv: (lambda: L) for lv in P}
    short = floors.cut_short(P, lines(wall), {})
    assert list(short) == ["L01"] and all(q["drawn"] > .9 and abs(q["area"] - 30) < 1 for q in short["L01"]), short
    q = short["L01"][0]
    assert abs(q["a"][0] - 19.85) < .02 and abs(q["b"][0] - 19.85) < .02 and q["t"] == .3, q
    S, Q, told = stops(P, short)
    assert len(S) == 1 and S[0]["level"] == "L01" and '"op": "wall"' in S[0]["answer"] and ("part", "L01") in told, Q
    assert not stops(P, floors.cut_short(P, lines(np.zeros((0, 4))), {}))[0]
    P["L01"]["rooms"] = [dict(id="t", kind="terrace", poly=box_(17, 0, 20, 10))]
    assert not floors.cut_short(P, lines(wall), {})


def test_lists():
    """sizes that stand in the lists of the set only: the table is read by its headings, the mark beside the opening may be written another way"""
    import lists
    T = lambda s, x, y, h=6: dict(s=s, at=[x, y], h=h, rot=0.0)
    R = [T("DOOR SCHEDULE", 200, 330, 9)] + [T(s, 60 * k, 300) for k, s in enumerate(("Mark", "Qty", "Width", "Height", "Remarks"))]
    for n, row in enumerate((("D1", "3", "900", "2100", "timber"), ("D-2", "1", "1600", "2400", "EI30"), ("D3a", "2", "800", "2100", "WC"))):
        R += [T(s, 60 * k, 280 - 20 * n) for k, s in enumerate(row)]
    R += [T("D9", 0, 60), T("700", 120, 60), T("2100", 180, 60)]             # far below the table: something else
    R += [T(s, 700 + 60 * k, 300) for k, s in enumerate(("סימון", "רוחב", "גובה", "אדן", "ראש"))] + [T(s, 700 + 60 * k, 280 - 20 * n) for n, row in enumerate((("ח-1", "175", "160", "100", "260"), ("ח-2", "60", "60", "-", "220"))) for k, s in enumerate(row)]
    q = lists.table(R)
    assert q == [{"D-1": (900.0, 2100.0, None), "D-2": (1600.0, 2400.0, None), "D-3A": (800.0, 2100.0, None)}, {"ח-1": (175.0, 160.0, 100.0), "ח-2": (60.0, 60.0, None)}], q
    with tempfile.TemporaryDirectory() as t:
        for n, w in (("a", "900"), ("b", "1000")):                         # D1 says 90 cm on one sheet and 1 m on the other: it says nothing
            with gzip.open(Path(t) / f"{n}.gz", "wt") as g:
                json.dump(dict(texts=[dict(q, s=w if q["s"] == "900" else q["s"]) for q in R]), g)
        m = lists.read([Path(t) / "a.gz", Path(t) / "b.gz"])
    assert m["D-2"] == dict(w=1.6, h=2.4, sill=None) and m["ח-1"] == dict(w=1.75, h=1.6, sill=1.0) and "D-1" not in m, m
    notes = words.sort_texts([T("D 02", 5, 5, .2), T("OFFICE", 9, 9, .3)])
    lists.beside(notes, m)
    row = words.sort_texts(R)
    lists.beside(row, m, R)                                                # the list stands on the plan: its own marks are beside no door
    assert not any(q.get("mark") for q in row["sizes"]), row["sizes"]
    assert [(q["mark"], q["w"], q["h"]) for q in notes["sizes"]] == [("D-2", 1.6, 2.4)] and [t["s"] for t in notes["names"]] == ["OFFICE"], notes


def test_heights_above_the_sea():
    """every level is written from the sea: only the differences count, the ground floor stays at zero"""
    import units
    H = dict(levels=[dict(id="L00", z=61.8, h=4.08), dict(id="L01", z=65.88, h=3.42), dict(id="L02", z=69.3, h=3.4)])
    L, _ = units.levels({}, H, {i: [i] for i in ("L00", "L01", "L02")}, [dict(level=i, applies_to=[i], role=r) for i, r in (("L00", "ground"), ("L01", "office"), ("L02", "office"))])
    assert [l["ffl"] for l in L["levels"]] == [0, 4.08, 7.5], L


def test_numbers_of_offices():
    """an office without a printed number goes on in the style of its storey"""
    import units
    of = lambda L, *no: [dict(id=f"{L}-{i + 1:02d}", level=L, no=n.strip("?") or str(i + 1)) for i, n in enumerate(no)]
    ask = lambda O, no: {o["id"] for o, n in zip(O, no) if n != "?"}
    for no, want in ((("001", "002", "003", "?", "?"), ["001", "002", "003", "004", "005"]), (("102", "?", "101"), ["102", "103", "101"]), (("9", "10", "?"), ["9", "10", "11"]), (("1.03", "?"), ["1.03", "1.04"]),
                     (("A1", "B2", "?"), ["A1", "B2", "3"]), (("?", "?"), ["1", "2"])):
        O = of("L00", *no) + of("L01", "?")
        assert [o["no"] for o in units.numbered(O, ask(O, no + ("?",)))] == want + ["1"], (no, [o["no"] for o in O])


def test_glass_doors():
    """a door between two short panes is a glass partition; two lines along a wall are not; a long pane that was measured is no line of the dimension"""
    from types import SimpleNamespace as NS

    import floor
    import sheet
    from shapely.geometry import box
    pane = lambda x0, x1, y=0: [[x0, y - .008, x1, y - .008], [x0, y + .008, x1, y + .008]]
    E = np.array([*pane(1, 1.6), *pane(2.4, 5), [0, 3, 6, 3]], float)
    F = NS(sh=NS(arcs=np.array([[1.6, 0, .8, 0, 90.0]])))
    M = box(.7, -2, 1, 2).union(box(5, -2, 5.3, 2))
    T = floor.Floor.glass_doors(F, E, M)
    assert sorted((round(t["u0"], 2), round(t["u1"], 2)) for t in T) == [(1, 1.6), (2.4, 5)], T
    assert not floor.Floor.glass_doors(F, E, M.union(box(1, .02, 1.6, .2)).union(box(2.4, .02, 5, .2)))
    S = NS(per_m=28.35, lines=np.array([*pane(0, 4), [2, -1, 2, .02], [6, -1, 6, 0]], float), dims=[dict(a=[2, 0], b=[2, -1.0]), dict(a=[2, -1], b=[6, -1])])
    n = np.hypot(S.lines[:, 2] - S.lines[:, 0], S.lines[:, 3] - S.lines[:, 1])
    assert sheet.Sheet.dim_parts(S, n).tolist() == [False, False, True, True]


def test_columns_and_signs():
    """round columns repeat or have a cross inside; a cross that sticks out of the circle is the sign of a level, seats have a thinner pen"""
    import mass
    from types import SimpleNamespace as NS
    X = lambda x, y, r: [[x - r, y, x + r, y], [x, y - r, x, y + r]]
    sh = lambda arcs, lines, pens=(1.0,): NS(lines=np.array(lines, float).reshape(-1, 4), ls=np.zeros(len(lines), int), arcs=np.array([[*a, 0, 360] for a in arcs], float), as_=[min(k, len(pens) - 1) for k in range(len(arcs))], role=[None] * len(pens),
                                             styles=[dict(width=w) for w in pens], dash=[False] * len(pens), dimline=np.zeros(len(lines), bool), texts=[])
    assert len(mass.pillars(sh([(5, 5, .2)], X(5, 5, .2)), [])) == 1
    assert not mass.pillars(sh([(5, 5, .2)], X(5, 5, .3)), [])
    row = [(x, y, .25) for x in (0, 6, 12) for y in (0, 6)]
    assert len(mass.pillars(sh(row, [[0, 0, 1, 0]]), [], pen=.6)) == 6 and not mass.pillars(sh(row, [[0, 0, 1, 0]], (.3,)), [], pen=.6)


def test_panes():
    """three close lines are one thin partition; between the ends of two walls they are a window"""
    import mass
    from shapely.geometry import MultiPolygon, box
    R = [dict(p=box(0, y, 1.5, y + .034), w=.034, run=1.5, pen=1, main=False) for y in (0, .034)]
    assert len(mass.panes(R, MultiPolygon())) == 1
    assert len(mass.panes(R, MultiPolygon([box(-3, -.1, -.05, .2), box(1.55, -.1, 4, .2)]))) == 2


def test_windows_by_a_line(tmp):
    """`windows`: what stands in the outer wall and leads into the air is a window"""
    T = house()
    T["facade"][0]["windows"] = []
    T["facade"][0]["doors"] = [dict(id="f", kind="single", wall="S", c=[6, .15], w=.9, h=2.1, hinge=[5.55, 0], open_to=[5.55, -.9])]
    n = lambda P: (sum(len(f["doors"]) for f in P["facade"][:]), sum(len(f["windows"]) for f in P["facade"]))
    D = synth.draw(T)
    a, b = n(stage(tmp, D)[0])
    c, d = n(stage(tmp, D, [dict(op="windows", level="L00")])[0])
    assert c < a and d > b, (a, b, c, d)


def test_storeys_as_written():
    assert [correct.storey(v) for v in (0, "0", "00", "l0", "L0", "ground", "קומת קרקע", "1", "L1", "-1", -2, "B1", "L05", "*")] == ["L00"] * 7 + ["L01", "L01", "B01", "B02", "B01", "L05", "*"]


def test_drawn_twice(tmp):
    """two drawings of one size for one storey are asked about; the small one of a detail is not"""
    import run
    s = {}
    for n, w in (("a", 20), ("b", 21), ("c", 5)):
        s[n] = dict(sheet=f"p.pdf#1{n}", file="input/p.pdf", page=1, part=n, title=n, kind="plan", level="L01", draw=f"{n}.gz", per_m=1, sure=.9 if n == "a" else .5)
        with gzip.open(Path(tmp) / f"{n}.gz", "wt") as f:
            json.dump(dict(lines=[[0, 0, w, 0, 0], [w, 0, w, w, 0], [w, w, 0, w, 0], [0, w, 0, 0, 0]]), f)
    run.ROOT = Path(tmp)
    Q = run.twice(list(s.values()), run.choose(list(s.values()), {}))
    assert len(Q) == 1 and "taken: p.pdf#1a" in Q[0]["what"] and Q[0]["answer"].startswith('building.json: "sheets": [{"file": "input/p.pdf", "page": 1, "part": "b", "kind": "ignore"}]'), Q


def test_what_the_file_says(tmp):
    """corrections.json as a list, as one line, as {"items": …}"""
    line = {"level": "L01", "op": "accept"}
    for v in ([line], line, {"items": [line]}, {"items": line}):
        f = Path(tmp) / "corrections.json"
        f.write_text(json.dumps(v))
        assert len(correct.load(f)[0]) == 1, v
    f.write_text(json.dumps([{"level": 0, "op": "accept"}, {"level": "ground", "op": "accept"}]))
    assert [q["level"] for q in correct.load(f)[0]] == ["L00", "L00"]


def drawn(tmp, how, layers):
    T = house()
    P, Q, code, _ = stage(tmp, synth.draw(T, how, layers))
    # the truth stands at 0, 0 as every recognised building does
    r = measure.compare(P, T)
    assert r["wall_right"] > .97 and r["wall_false"] < .02, r
    assert r["doors"] == 1 and r["doors_false"] == 0, r
    assert sum(x["kind"] == "office" for x in P["rooms"]) == 4 and any(x["kind"].startswith("wc") for x in P["rooms"]), [(x["id"], x["kind"]) for x in P["rooms"]]
    assert sum(len(f["windows"]) for f in P["facade"]) == 10, [(f["id"], len(f["windows"])) for f in P["facade"]]
    assert code == 0, Q[:2]


def test_filled(tmp):
    drawn(tmp, "fill", True)


def test_no_layers(tmp):
    drawn(tmp, "fill", False)


def test_two_lines(tmp):
    drawn(tmp, "lines", True)


def test_corrected(tmp):
    D = synth.draw(house())
    C = [dict(op="wall", level="L00", a=[16, .3], b=[16, 5.0], t=.1, kind="demising"), dict(op="door", level="L00", at=[20, 5.05], w=.9, kind="single", hinge="left", swing="in"),
         dict(op="remove", level="L00", what="door", at=[10.5, 6.95]), dict(op="remove", level="L00", what="solid", at=[18.2, 2.2]), dict(op="set", level="L00", what="room", at=[4, 9], value=dict(kind="utility", name_he="מחסן"))]
    P, Q, code, a = stage(tmp, D, C)
    assert sum(r["kind"] == "office" for r in P["rooms"]) == 4 and any(r["name_he"] == "מחסן" for r in P["rooms"]), [(r["id"], r["name_he"]) for r in P["rooms"]]
    assert not P["solids"], P["solids"]
    assert any(abs(d["c"][0] - 20) < .1 for d in P["doors"]) and not any(abs(d["c"][0] - 10.5) < .1 for d in P["doors"])
    assert stage(tmp, D, C)[3] == a                               # a second run changes nothing


def test_wrong_scale(tmp):
    D = synth.draw(house())
    D["per_m"] *= 2
    _, Q, code, _ = stage(tmp, D)
    assert code == 3 and "scale" in Q[0]["what"], (code, Q[:1])


def test_a_storey_without_walls(tmp):
    """nothing but an edge on the sheet of the roof: it becomes a question and the other storeys go on; an upper storey stops the run"""
    root, D = Path(tmp), synth.draw(house())
    stage(tmp, D)
    p, (x, y) = D["per_m"], D.get("origin", [0, 0])
    with gzip.open(root / "work/draw/r.json.gz", "wt") as f:
        json.dump({**D, "lines": [[v * p for v in q] + [0] for q in ([6, 6, 30, 6], [30, 6, 30, 18], [30, 18, 6, 18], [6, 18, 6, 6])], "arcs": [], "fills": [], "texts": [], "dims": [], "blocks": []}, f, default=float)
    S = json.loads((root / "work/sheets.json").read_text())
    for role, code in (("roof", 0), ("office", 3)):
        S["sheets"][1:] = [{**S["sheets"][0], "sheet": "s.pdf#2", "page": 2, "level": "L01", "applies_to": ["L01"], "floors": [1], "role": role, "draw": "work/draw/r.json.gz"}]
        (root / "work/sheets.json").write_text(json.dumps(S))
        r = [subprocess.run([*RUN, *more], env={**os.environ, "SHOWCASE_ROOT": tmp}, capture_output=True, text=True) for more in ([], ["--check"])]
        Q = [q for q in json.loads((root / "report/questions.json").read_text()) if "no plan could be made" in q["what"]]
        assert len(Q) == 1 and bool(Q[0].get("stop")) == bool(code) and r[1].returncode == code and (root / "data/plan/L00.json").exists(), (role, Q, r[1].returncode, r[0].stdout[-600:])


def test_not_a_plan(tmp):
    """a frame, a title block and short strokes: no building may come out of it"""
    import random
    R, p = random.Random(1), 28.3465
    L = [[p * v for v in q] + [0] for q in ([1, 1, 40, 1], [40, 1, 40, 28], [40, 28, 1, 28], [1, 28, 1, 1], [30, 1, 30, 8], [30, 8, 40, 8], [30, 4, 40, 4])]
    for _ in range(400):
        x, y, d = R.uniform(2, 29), R.uniform(2, 27), R.uniform(.1, .6)
        L.append([x * p, y * p, (x + d * R.choice((0, 1))) * p, (y + d * R.choice((0, 1))) * p, 0])
    D = dict(schema="drawing/1", sheet="s.pdf#1", source="vector", size=[41 * p, 29 * p], origin=[0, 0], per_m=p, scale=dict(ratio=100), styles=[dict(layer="", width=.2, color="#000000", fill=None, dash=None)], lines=L, arcs=[], fills=[], texts=[], blocks=[], dims=[], image=None, to_image=None)
    _, Q, code, _ = stage(tmp, D)
    assert code == 3 and Q[0].get("stop"), (code, Q[:1])


if __name__ == "__main__":
    bad = 0
    for n, f in [(k[5:], v) for k, v in dict(globals()).items() if k.startswith("test_")]:
        if len(sys.argv) > 1 and n not in sys.argv[1:]:
            continue
        with tempfile.TemporaryDirectory() as t:
            try:
                f(*([t] if f.__code__.co_argcount else []))
                print("ok  ", n)
            except Exception as e:
                bad += 1
                print("FAIL", n, type(e).__name__, str(e)[:900])
    sys.exit(bool(bad))
