#!/usr/bin/env python3
"""Tests of the stage `read` on small drawings with a known floor (make.py):

    python3 status/pipeline/read/test/test_read.py [names]      about 20 s, half of it the scan"""
import json
import math
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent), str(HERE)]

import numpy as np                                        # noqa: E402
import shapely                                            # noqa: E402

import cli                                                # noqa: E402
import curves                                             # noqa: E402
import heights                                            # noqa: E402
import make                                               # noqa: E402
import same                                               # noqa: E402
import titles                                             # noqa: E402
import words                                              # noqa: E402
from drawing import Drawing, luma                         # noqa: E402

PT = 72 / .0254                                           # points of a metre of paper


def read(root, **opt):
    """-> {sheet: (entry, drawing)}"""
    opt = {"jobs": 1, **opt}
    return {s["sheet"]: (s, Drawing.load(root / s["draw"]) if s["draw"] else None) for s in cli.run(root, opt)}


def project(tmp, name):
    r = Path(tmp) / name
    (r / "input").mkdir(parents=True)
    return r


def frame(D, turn=0.0):
    """function: point of the sheet -> metres of the invented floor, from its three round columns"""
    C = [(f["circle"][0], f["circle"][1]) for f in D.fills if f.get("circle") and .2 < f["circle"][2] / D.per_m < .3]
    C += [(a[0], a[1]) for a in D.arcs if a[4] - a[3] > 350 and .2 < a[2] / D.per_m < .3]
    k, t = 1 / D.per_m, math.radians(turn)
    best = None
    for p in C:                                           # one of them stands at the first place: then the others must fit
        o = np.array(make.COLS[0]) - k * np.array(p)
        e = sum(min(math.dist(o + k * np.array(q), c) for q in C) for c in make.COLS)
        if best is None or e < best[0]:
            best = e, o
    assert best and best[0] < .3, f"columns not found: {best}, {len(C)} circles"
    return lambda p: np.asarray(p, float) * k + best[1]


def check_floor(D, n_dims=8, wall=.02, door=.02):
    """doors, walls, texts, dimensions of the invented floor are where they belong"""
    F = frame(D)
    for h, w, a0, a1 in make.DOORS:
        got = [(math.dist(F(a[:2]), h), abs(a[2] / D.per_m - w), abs(a[4] - a[3] - 90)) for a in D.arcs if a[4] - a[3] < 180]
        got = min(got, key=sum)
        assert got[0] < door and got[1] < door and got[2] < 250 * door + 1, f"swing at {h}: {got}"
    A = shapely.union_all([shapely.transform(shapely.Polygon(f["rings"][0], f["rings"][1:]).buffer(0), F) for f in D.fills
                           if D.styles[f["style"]]["fill"] and not f.get("circle") and luma(D.styles[f["style"]]["fill"]) < .8])
    T = shapely.union_all([shapely.Polygon(r[0], r[1:]) for r in make.walls()])
    A = A.intersection(shapely.box(-1, -1, make.W + 1, make.H + 1)).difference(shapely.union_all([shapely.Point(c).buffer(.3) for c in make.COLS]))
    iou = A.intersection(T).area / A.union(T).area
    assert iou > 1 - wall, f"walls: {iou:.3f}"
    have = [t["s"] for t in D.texts]
    for s, q, p in make.LABELS:
        t = min((t for t in D.texts if t["s"] == s), key=lambda t: math.dist(F(t["at"]), p), default=None)
        assert t and math.dist(F(t["at"]), (p[0], p[1] + .25)) < .12, f"'{s}' is missing or elsewhere: {have}"
        assert q in have, f"'{q}' is missing: {have}"
    assert len(D.dims) >= n_dims, f"only {len(D.dims)} printed dimensions fit"


# ------------------------------------------------------------------------------------------------ parts
def test_words():
    for s, w in {"2.80": (2.8, None, 2), "280": (280, None, 0), "1,250": (1250, None, 0), "3.5 m": (3.5, "m", 1), "12'-6\"": (12.5, "ft", 0), "12' - 6 1/2\"": (12.5 + 1 / 24, "ft", 1),
                 "8\"": (8 / 12, "ft", 0), "A-12": None, "1:100": None}.items():
        g = words.length(s)
        assert g == w or g and w and abs(g[0] - w[0]) < 1e-9 and g[1:] == w[1:], (s, g)
    for s, w in {"+3.60": 3.6, "±0.00": 0, "FFL +10.70": 10.7, "-2.80": -2.8, "מפלס +4.80": 4.8, "3.60": None, "1:100": None, "= +61.80": None, "±0.00 = +61.80": 0}.items():
        assert words.level_mark(s) == w, (s, words.level_mark(s))
    for s in ("תכנית קומה 2", 'קנ"מ 1:100', "מפלס +3.60", "חדר ישיבות (12)"):
        assert words.logical(make.visual(s)) == s, (s, words.logical(make.visual(s)))
    for v, w in {"FLOOR 2 / 2 המוק": "קומה 2 / FLOOR 2", "2 המוק / FLOOR 2": "FLOOR 2 / קומה 2", "2 BHK הריד": "דירה 2 BHK"}.items():
        assert words.logical(v) == w, (v, words.logical(v))


def test_titles():
    f = lambda s: (titles.floors(s) or {}).get("floors")
    for s, w in {"קומה 2": [2], "קומת קרקע": [0], "תכנית קומה טיפוסית 3-6": [3, 4, 5, 6], "קומות ב'-ג'": [2, 3], "קומה א'": [1], "קומה י\"א": [11], "קומות א', ב' ו-ג'": [1, 2, 3],
                 "קומה שניה": [2], "מרתף 2": [-2], "Level 02": [2], "Second floor plan": [2], "Typical floor 3-6": [3, 4, 5, 6], "2nd to 5th floor": [2, 3, 4, 5], "Ground floor": [0],
                 "קומת מרתף": [-1], "קומת מרתף עליון": [-1], "קומת מרתף תחתון": [-2], "מרתף -2": [-2], "מרתף 1": [-1], "חניון תחתון": [-2], "תכנית חניון": [-1], "קומת חניה 2": [-2], "Lower basement plan": [-2],
                 "5 קומות + גג": None, "MEETING ROOM": None, "SECOND FLOOR PLAN 1:100": [2], "תכנית קומה ב' 1:100": [2], "תנועה וחניה": None}.items():
        assert f(s) == w, (s, f(s))
    assert titles.floors("תכנית גג")["role"] == titles.floors("ROOF PLAN")["role"] == "roof"
    for s, w in {"חתך א-א": "section", "SECTION A-A": "section", "חזית דרומית": "elevation", "תכנית העמדה": "site", "SITE PLAN": "site", "תכנית תקרה": "ignore", "רשימת דלתות": "ignore", "רשימות דלתות, חלונות": "ignore",
                 "חישוב שטחים קומה 1": "ignore", "תרשים שטחים": "ignore", "טבלת שטחים": "ignore", "תכנית קומה א' - מצב קיים": "ignore", "קומה 1 מצב קיים ומוצע": "plan", "תכנית הריסות": "ignore",
                 "תכנית בטיחות אש קומת קרקע": "ignore", "תכנית ניקוז": "ignore", "תכנית תנועה וחניה": "ignore", "תכנית מדידה": "ignore", "תכנית קונסטרוקציה": "ignore", "תכנית חשמל": "ignore",
                 "EXISTING FIRST FLOOR PLAN": "ignore", "FIRE SAFETY PLAN": "ignore", "SURVEY PLAN": "ignore", "PARKING STRUCTURE PLAN": "plan", "תכנית חניון": "plan", "Floor plan": "plan"}.items():
        assert titles.kind(s) == w, (s, titles.kind(s))


def test_views_and_parts():
    """perspectives are no plans; a plan drawn larger is a part of another one, no storey"""
    import sheets
    for t, k in (("3D BUILDING PERSPECTIVE", "ignore"), ("הדמיה", "ignore"), ("מבט א'", None), ("FLOOR PLAN", "plan"), ("LIFE SAFETY PLAN", "ignore")):
        assert titles.kind(t) == k, (t, titles.kind(t))
    s = lambda n, t, r, f=(): dict(sheet=f"s#{n}", title=t, scale=r, scale_sure=.8, floors=list(f), said=[])
    P = [s(1, "OVERALL FLOOR PLAN", 128, [0]), s(2, "ENLARGED FLOOR PLAN - AREA A", 64), s(3, "FLOOR PLAN", 128), s(4, "הגדלת גרעין", 50)]
    assert [q["sheet"] for q in sheets.enlarged(P, P[1:])] == ["s#2", "s#4"]
    assert [sheets.level_said(v) for v in (1, "1", "l02", "ground", "קומה 2")] == ["L01", "L01", "L02", "L00", "L02"]


def test_one_label_decides_nothing():
    """a legend, the name of a department, an outside stair are no titles"""
    D = Drawing("x", "vector", (1000, 700))
    T = lambda s, h, x, y: {"s": s, "at": (x, y), "h": h, "rot": 0.0, "box": (x - 40, y - h / 2, x + 40, y + h / 2), "conf": 1}
    D.texts = [T(f"ROOM {i}", 5, 50 * i, 300) for i in range(1, 15)] + [T("E-COMMAND SECTION", 5.5, 500, 400), T("BASEMENT ENTRY", 5, 90, 90), T("LEGEND", 7, 900, 600), T("ארון חשמל", 5, 300, 300)]
    D.texts.append(T("3. NO SCALING FROM THIS PLAN", 5, 900, 500))
    assert not [t for t in titles.titles(D) if t["score"] > .9 and t["s"] != "LEGEND"], titles.titles(D)
    D.texts += [T("SECOND FLOOR", 12, 500, 60), T("PLAN", 12, 500, 44)]
    best = titles.titles(D)[0]
    assert best["floors"]["floors"] == [2] and best["kind"] == "plan", best


def test_arcs():
    rnd = lambda p: tuple(round(v, 1) for v in p)          # a file with one digit behind the point: both halves get other circles
    A = []
    for a0, a1 in ((0, 45), (45, 90)):
        q = np.array([rnd((50 + 12.7 * math.cos(math.radians(t)), 50 + 12.7 * math.sin(math.radians(t)))) for t in (a0, (a0 + a1) / 2, a1)])
        c, r = curves.circle3(q[:1], q[1:2], q[2:3])
        t = [math.degrees(math.atan2(*(v - c[0])[::-1])) for v in (q[0], q[2])]
        A.append((*c[0], r[0], t[0] % 360, t[0] % 360 + (t[1] - t[0]) % 360, 0))
    a, = curves.merge_arcs(A, .02) if len(curves.merge_arcs(A, .02)) == 1 else [None]
    assert a and abs(a[2] - 12.7) < .5 and abs(a[4] - a[3] - 90) < 5, (A, curves.merge_arcs(A, .02))
    b = curves.merge_arcs([(0, 0, 5, 10, 280, 0), (.03, 0, 5.04, 280, 369.5, 0)], .02)
    assert len(b) == 1 and b[0][4] - b[0][3] == 360, b
    s = curves.merge_arcs([(0, 0, 5, 0, 90, 0), (0, 10, 5, 180, 270, 0)], .02)
    assert len(s) == 2, s                                 # an S stays two arcs


def test_heights():
    M = [{"z": z, "s": f"{z:+.2f}", "at": (10, 100 + 28.35 * z)} for z in (0, 4.8, 8.4, 12)] + [{"z": 100.0, "s": "+100.00", "at": (10, 130)}]
    k, c, on = heights.fit(M)
    assert abs(k - 28.35) < .01 and abs(c - 100) < .1 and on == [0, 1, 2, 3], (k, c, on)
    # heights above the sea beside those of the house: the roof does not become a tower
    mark = lambda *Z: [{"z": z, "s": f"{z:+.2f}", "at": (10, 28.35 * z)} for z in Z]
    plan = lambda i, *Z: {"kind": "plan", "role": "roof" if i == "L02" else "office", "applies_to": [i], "sheet": i, "marks": mark(*Z)}
    for more in ([{"kind": "section", "sheet": "s", "marks": mark(0, 4.1, 7.5, 9.1, 61.8, 69.3)}], []):
        q = {v["id"]: v for v in heights.settle([plan("L00", 0), plan("L01", 4.1), plan("L02", 7.5), *more], {}, {})["levels"]}
        assert [q[i]["z"] for i in ("L00", "L01", "L02")] == [0, 4.1, 7.5] and q["L02"]["h"] == (1.6 if more else None), q
    # a note on every sheet says what 0.00 is: that is not the level of the basement
    cellar = plan("B01", -3.2)
    cellar["marks"].append({"z": 0.0, "s": "0.00 = floor of the ground floor", "at": (90, 0), "floors": {"floors": [0], "role": "ground"}})
    H = heights.settle([cellar, plan("L00", 0), plan("L01", 4.1)], {}, {})
    assert {v["id"]: v["z"] for v in H["levels"]} == {"B01": -3.2, "L00": 0, "L01": 4.1} and not any("different" in q["what"] for q in H["ask"]), H


# ------------------------------------------------------------------------------------------------ whole files
def test_pdf():
    with tempfile.TemporaryDirectory() as t:
        r = project(t, "a")
        make.pdf(r / "input/one.pdf")
        make.pdf(r / "input/rotated.pdf", rotate=90, title="Level {:02d}", unit="ft", ratio_text="SCALE 1:100")
        q = read(r)
        for n in ("one.pdf#1", "rotated.pdf#1"):
            s, D = q[n]
            assert s["kind"] == "plan" and s["applies_to"] == ["L01"] and s["scale"] == 100 and s["scale_sure"] > .9, s
            assert abs(D.per_m - PT / 100) < .03, D.per_m
            assert s["north"] and abs(s["north"]["deg"] - 120) < 1, s["north"]
            check_floor(D)
        one = {f.name: f.read_bytes() for f in sorted((r / "work").rglob("*.*"))}
        read(r)
        two = {f.name: f.read_bytes() for f in sorted((r / "work").rglob("*.*"))}
        assert one == two, "the same input gives other files: " + ", ".join(k for k in one if one[k] != two.get(k))


def test_two_on_one():
    with tempfile.TemporaryDirectory() as t:
        r = project(t, "a")
        make.pdf(r / "input/two on one.pdf", plans=2, size=(2384, 1684), hatch=True, unit="m", order="letters")
        q = read(r)
        assert sorted(q) == ["two on one.pdf#1a", "two on one.pdf#1b"], sorted(q)
        for i, n in enumerate(sorted(q)):
            s, D = q[n]
            assert s["applies_to"] == [f"L0{i + 1}"] and s["scale"] == 100, s
            assert any(f.get("hatch") for f in D.fills) and len(D.lines) < 250, (len(D.fills), len(D.lines))
            check_floor(D, wall=.06)


def test_flat_arcs_and_lost_plans():
    """the back of a chair is a piece of a very large circle: it must not join two plans; titles of two plans on one drawing are noticed"""
    import parts
    D = Drawing("x", "vector", (1000, 700))
    D.arcs = [(500, 350, 300.0, 0.0, 4.0, 0)]
    m = parts.occupied(D, np.zeros((0, 4)), 5.0)
    y, x = np.nonzero(m)
    assert m.any() and x.min() * 5 > 780 and y.max() * 5 < 390, (x.min(), y.max())
    T = lambda s, h, x, y: {"s": s, "at": (x, y), "h": h, "rot": 0.0, "box": (x - 40, y - h / 2, x + 40, y + h / 2), "conf": 1}
    D.texts = [T(f"ROOM {i}", 5, 50 * i, 300) for i in range(1, 15)] + [T("SECOND FLOOR PLAN 1:100", 12, 200, 60)]
    assert not parts.merged(D)
    D.texts.append(T("ROOF PLAN", 12, 800, 60))
    assert sorted(parts.merged(D)) == ["ROOF PLAN", "SECOND FLOOR PLAN 1:100"], parts.merged(D)


def test_hatch():
    """walls that are only strokes: two distances with one pen, no edges, the last corner of a wall belongs to it; pieces of curves and the two lines of a board are none"""
    import hatch
    L, walls = [], [((0, 0, 200, 12), 2.83), ((0, 60, 200, 66), 2.265), ((0, 100, 90, 112), 2.83)]
    for (x0, y0, x1, y1), gap in walls:
        W, d = shapely.box(x0, y0, x1, y1), gap * math.sqrt(2)
        for k in range(1, int((x1 - x0 + y1 - y0) / d) + 1):
            g = shapely.LineString([(x0 + k * d, y0), (x0 + k * d - 300, y0 + 300)]).intersection(W)
            if g.length > .5:
                L.append([v for c in g.coords for v in c])
    n = len(L)
    L += [[0, 30 * k, 200, 30 * k] for k in range(5, 9)] + [[300, 0, 300, 40], [302.8, 0, 302.8, 40]]
    keep, out = hatch.find(np.array(L), np.zeros(len(L), int), [.24], 3000.0)
    assert not keep[:n].any() and keep[n:].all(), keep.sum()
    U = shapely.union_all([o[0] for o in out])
    want = shapely.union_all([shapely.box(*w) for w, _ in walls])
    assert U.symmetric_difference(want).area < .012 * want.area, (U.area, want.area)


def test_sheet_cut():
    """two plans above each other, a section beside them and a title block that names both storeys in one line; one title could not be read"""
    import parts
    D = Drawing("a.pdf#1", size=(3300, 2300))
    pen, z = D.style(width=.5, color="#000000"), 0
    line = lambda *q: D.lines.append((*q, pen))
    text = lambda s, x, y, h: D.texts.append({"s": s, "at": (x, y), "h": h, "rot": 0.0, "box": (x - 3 * h, y - h / 2, x + 3 * h, y + h / 2)})

    def room(x, y, w, h, n):
        for k in range(n + 1):
            line(x + w * k / n, y, x + w * k / n, y + h)
            line(x, y + h * k / n, x + w, y + h * k / n)
    room(100, 1250, 1500, 900, 12), room(100, 150, 1500, 900, 12), room(1900, 1250, 900, 700, 9)
    for y in (1250, 150):
        D.arcs += [(300 + 200 * k, y + 300, 25.0, 0.0, 90.0, pen) for k in range(5)]
        for k in range(8):
            text(f"{100 + k}", 200 + 150 * k, y + 60, 5)
    for x0, y0, x1, y1 in ((30, 30, 3270, 2270), (2700, 30, 3270, 450)):      # border and title block
        line(x0, y0, x1, y0), line(x1, y0, x1, y1), line(x1, y1, x0, y1), line(x0, y1, x0, y0)
    line(2700, 200, 3270, 200)
    text("GROUND FLOOR PLAN + FIRST FLOOR PLAN", 2985, 300, 12), text("ARCHITECTS", 2985, 400, 9), text("1:100", 2985, 100, 12)
    text("GROUND FLOOR PLAN", 800, 115, 13), text("PLA", 800, 1210, 13), text("SECTION A-A", 2300, 1210, 13)
    q = parts.split(D)
    named = [[(t["kind"], t["floors"] and t["floors"]["floors"]) for t in titles.titles(p)[:1]] for p in q]
    assert len(q) == 3 and named == [[], [("section", None)], [("plan", [0])]], named
    assert all(len(p.arcs) == 5 for p in (q[0], q[2])) and not any("ARCH" in t["s"] for p in q for t in p.texts)


def test_dxf():
    with tempfile.TemporaryDirectory() as t:
        r = project(t, "a")
        make.dxf(r / "input/cm.dxf", insunits=4)          # the header says millimetres, the drawing is in centimetres
        make.dxf(r / "input/mm.dxf", k=1000.0, insunits=4, plans=2, unit="mm", hatch=True, sec=True, titles=["Ground floor plan", "תכנית קומה טיפוסית 2-3"])
        (r / "input/old.dwg").write_bytes(b"AC1032")
        q = read(r)
        s, D = q["cm.dxf"]
        assert abs(D.per_m - 100) < .1 and s["applies_to"] == ["L01"] and D.blocks and {b["name"] for b in D.blocks} >= {"DESK", "DOOR90"}, (D.per_m, s)
        check_floor(D, wall=.03)
        assert [q[f"mm.dxf#{c}"][0]["applies_to"] for c in "ab"] == [["L00"], ["L02", "L03"]] and q["mm.dxf#c"][0]["kind"] == "section", {k: v[0]["title"] for k, v in q.items()}
        assert all(abs(q[f"mm.dxf#{c}"][1].per_m - 1000) < 1 for c in "abc")
        h = {v["id"]: v["z"] for v in json.loads((r / "work/heights.json").read_text())["levels"]}
        assert h == {"L00": 0, "L01": 4.8, "L02": 8.4, "L03": 12.0} or {k: h.get(k) for k in ("L00", "L01", "L02")} == {"L00": 0, "L01": 4.8, "L02": 8.4}, h
        ask = json.loads((r / "work/sheets.json").read_text())["ask"]
        assert any("DWG" in a["what"] and "DXF" in a["what"] for a in ask), ask


def test_scan():
    with tempfile.TemporaryDirectory() as t:
        r = project(t, "a")
        make.scan(r / "input/scan.png", dpi=170)
        s, D = read(r)["scan.png"]
        assert D.source == "raster" and s["kind"] == "plan" and abs(D.meta["skew"]) > 1.2, s
        if D.meta["ocr"]:
            assert abs(D.per_m / (170 / .0254 / 100) - 1) < .004, D.per_m
            assert s["applies_to"] == ["L01"], s
            check_floor(D, n_dims=7, wall=.15, door=.06)
        else:
            assert any("no OCR" in a for a in s["ask"]), s["ask"]


def test_same():
    """a plan without dimensions takes the scale of the floor below, whose walls lie under its own"""
    ring = lambda k, d: [[[(k * x + d, k * y + d) for x, y in q] for q in r] for r in make.walls()]

    def plan(k, sure):
        D = Drawing("p", "vector", (make.W * k + 40, make.H * k + 40))
        st = D.style("", 0, None, (0, 0, 0))
        D.fills = [{"rings": r, "style": st} for r in ring(k, 20)]
        D.per_m, D.scale = k * (1 if sure else 1.04), {"confidence": .99 if sure else .4, "from": "dims", "agree": ["dims"], "candidates": []}
        return D
    with tempfile.TemporaryDirectory() as t:
        found = []
        for i, (k, sure) in enumerate(((28.35, True), (20.0, False))):
            D = plan(k, sure)
            D.save(f"{t}/{i}.json.gz")
            found.append({"sheet": str(i), "kind": "plan", "per_m": D.per_m, "scale": None, "scale_sure": D.scale["confidence"], "draw": f"{i}.json.gz", "ask": ["scale not sure"], "why": [], "source": "vector",
                          "file": "x.pdf", "page": i + 1, "applies_to": [], "floors": [i], "counts": {}})
        same.settle(found, lambda n: Path(t) / n)
        assert abs(found[1]["per_m"] / 20 - 1) < .006 and found[1]["scale_sure"] > .6, found[1]


def test_blocking():
    """what cannot be used is said and the exit code is 3"""
    with tempfile.TemporaryDirectory() as t:
        r = project(t, "a")
        (r / "input/plan.dwg").write_bytes(b"AC1032")
        p = subprocess.run([sys.executable, str(HERE.parent / "cli.py"), str(r)], capture_output=True, text=True)
        assert p.returncode == 3 and "? " in p.stdout and "DXF" in p.stdout, (p.returncode, p.stdout, p.stderr)


if __name__ == "__main__":
    import contextlib
    import io
    import time
    import traceback
    import warnings
    warnings.simplefilter("ignore")
    fails, t0 = 0, time.time()
    for name, f in list(globals().items()):
        if name.startswith("test_") and (len(sys.argv) < 2 or name[5:] in sys.argv[1:]):
            t, out = time.time(), io.StringIO()
            try:
                with contextlib.redirect_stdout(out):
                    f()
                print(f"ok    {name[5:]:<26} {time.time() - t:.1f} s", flush=True)
            except Exception:
                fails += 1
                print(f"FAIL  {name[5:]}\n{out.getvalue()}{traceback.format_exc()}", flush=True)
    print(f"{fails} failed" if fails else "all fine", f"{time.time() - t0:.0f} s")
    raise SystemExit(1 if fails else 0)
