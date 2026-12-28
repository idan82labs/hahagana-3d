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


def test_what_the_file_says(tmp):
    """corrections.json as a list, as one line, as {"items": …}"""
    line = {"level": "L01", "op": "accept"}
    for v in ([line], line, {"items": [line]}, {"items": line}):
        f = Path(tmp) / "corrections.json"
        f.write_text(json.dumps(v))
        assert len(correct.load(f)[0]) == 1, v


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
