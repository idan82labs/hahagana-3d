#!/usr/bin/env python3
"""Hadas 5 with storeys that differ in outline and windows; everything else comes from hadas.py and draw.py as it is.

    python3 status/pipeline/plantest/stepped.py DIR [--below]      -> DIR/truth/data/…, DIR/input/stepped_plans.pdf, DIR/building.json, DIR/corrections.json
    --below   the roof plan also shows the terrace of the storey below it, in thin lines, as many real ones do

Floor 4 and the roof end at x = CX: the slanted end of the house is cut off there, an outer wall with three windows and a glazed door closes it, and what
is left open of the storey below is a terrace with a parapet on the old outer line.  Floors 2 and 3 have six windows in the west, of three widths, where floor 1 has eight equal ones.
"""
import inspect, json, sys
from pathlib import Path
import numpy as np
from shapely.geometry import Polygon

HERE = Path(__file__).resolve().parent; sys.path.insert(0, str(HERE))
import audit, chains as C, draw as D, hadas_fit as fit                                  # noqa: E402

B = D.B; BELOW = "--below" in sys.argv
CX, YN, PAR = 35.40, B.RE[1], .20                                                       # outer line of the new end wall (the front ends on its 26th module), north line, thickness of the parapet
BACK = [B.SW, (CX, 0), (CX, YN), B.RE, B.NW2, B.NW]                                     # outline of floor 4 and of the roof
DECK = [(CX, PAR), (B.XE(PAR, PAR), PAR), (B.XE(YN - PAR, PAR), YN - PAR), (CX, YN - PAR)]      # the terrace inside its parapet
END = [(2.70, 1.40), (5.40, 1.40), (12.60, 1.40)]; DOOR = 8.40                          # openings of the end wall, y of their middles
WEST = [(4.15, 2.80), (8.10, 1.40), (10.95, 1.40), (13.55, 2.40), (16.45, 1.40), (20.60, 2.80)]      # windows of floors 2 and 3 in the west: y of the middle, width
B.PLANT = (9.90, 18.30, 9.60, 14.60)                                                    # the plant stood on the part that is gone


# ------------------------------------------------------------------ the storeys
def again(mod, name, *pairs):
    """a function of another file with some words changed"""
    t = inspect.getsource(getattr(mod, name))
    for a, b in pairs:
        if t.count(a) != 1: raise SystemExit(f"{name}: {t.count(a)} times instead of once: {a}")
        t = t.replace(a, b)
    exec(compile(t, f"stepped.{name}", "exec"), mod.__dict__); return getattr(mod, name)


def floor2():
    s = O_floor2(); i = next(k for k, f in enumerate(s.facade) if f["id"] == "W"); s.run("W", "punched", "W", B.NW, B.SW, windows=[(B.NW[1] - y, w) for y, w in WEST], wall="X-W"); s.facade[i] = s.facade.pop(); return s


def floor4():
    own, B.close = B.close, cut
    try: return O_floor4()
    finally: B.close = own


def cut(s):
    """takes the end of the house off before rooms and areas are made, closes it, puts the terrace there"""
    old = {f["id"]: f for f in s.facade}; s.facade = []; gone = B.NE[0] - CX; h = PAR / 2; e = "ext_solid"
    s.walls = [w for w in s.walls if w["id"] != "X-N" and not w["id"].startswith("X-rail-2")]; s.solids = [q for q in s.solids if q["id"][-1] != "6"]; s.seeds = [q for q in s.seeds if q[0] != "balcony-2"]
    s.wall("X-E", e, (CX - .15, 0), (CX - .15, YN), .30); s.wall("X-N", e, (CX, YN - .15), (16.80, YN - .15), .30)
    s.run("S", "curtain", "S", (.30, 0), (CX - .30, 0), [.03] + [B.M * k - .30 for k in range(1, 26)] + [CX - .63])
    s.run("E", "punched", "E", (CX, 0), (CX, YN), windows=END, doors=[dict(id="X-d-terrace", at=DOOR, w=1.80, kind="double", office="L04-01")], wall="X-E")
    s.run("N", "punched", "N", (CX, YN), B.RE, windows=[((w["s0"] + w["s1"]) / 2 - gone, w["s1"] - w["s0"], w["sill"], w["head"], w["sash"]) for w in old["N"]["windows"] if w["s0"] > gone + .30], wall="X-N"); s.facade += [old[k] for k in ("E_wing", "N_wing", "W")]
    rim = B.ring_in(B.OUTLINE, [h] * 6); s.wall("X-parapet-S", "parapet", (CX, h), (rim[1][0] + h, h), PAR, h=1.10); s.wall("X-parapet-E", "parapet", *B.ends(rim[1], rim[2], h), PAR, h=1.10); s.wall("X-parapet-N", "parapet", (rim[2][0], YN - h), (CX, YN - h), PAR, h=1.10)
    s.finish(BACK, B.ring_in(BACK, [B.CURT] + [B.SOLID] * 5), [B.SW, B.SE, B.NE, *B.SLAB_TYP[7:]])
    g = Polygon(DECK); s.rooms.append(dict(id="terrace", kind="terrace", name_he="מרפסת גג", name_en="Roof terrace", area_printed=round(g.area, 1), poly=B.ring(g), area_poly=round(g.area, 2), office="L04-01", label=[39.3, 5.6], area_gross=round(g.area, 1), area_rule="net", area_check=False)); return s


def roof():
    own, B.OUTLINE = B.OUTLINE, BACK
    try: return O_roof()
    finally: B.OUTLINE = own


def inside(H):
    """floor 4: the meeting room behind the slanted front is gone, a row of desks and a table stand at the new end"""
    a, = O_inside(H); a.walls = [w for w in a.walls if w["a"][0] < 33]; ids = {w["id"] for w in a.walls}; a.doors = [d for d in a.doors if d["wall"] in ids]; a.zones = [z for z in a.zones if z["poly"][0][0] < 33]
    a.items = [i for i in a.items if i["p"][0] < 33 or i["id"] == "phone_booth"]; a.bench(33.7, 2.7, 2, 90, both=False); a.round(33.4, 12.0); return [a]


def chain(M, s, lay=()):
    """the dimensions follow the shorter storey; those of the old outer line stay where the terrace reaches it"""
    if s.level == "L05":
        own, B.SE, B.NE = (B.SE, B.NE), (CX, 0), (CX, YN)
        try: return O_chains(M, s, lay)
        finally: B.SE, B.NE = own
    R = O_chains(M, s, lay)
    if s.level != "L04": return R
    f = next(f for f in s.facade if f["id"] == "E"); R[0]["pts"] = [p for p in R[0]["pts"] if p[0] < CX - .31] + [(CX - .30, 0), (CX, 0), B.SE]; R[6]["pts"] = sorted(R[6]["pts"] + [(CX, YN)]); R[11]["pts"] = [R[11]["pts"][0], R[11]["pts"][-1]]
    inner = C.through(M, s, list(lay), (27.85, 10.7), (CX + .1, 10.7)); return R + [dict(pts=[(27.85 + v, 10.7) for v in inner], at=(27.85, 10.7), ang=0, ext=1.2), dict(pts=[(CX, y) for y in sorted([0, YN] + [q[k] for q in f["windows"] + f["doors"] for k in ("s0", "s1")])], at=(CX + 1.3, 0), ang=90, ext=1.2)]


O_floor2, O_floor4, O_inside, O_chains = B.floor2, B.floor4, fit.floor4, C.chains
O_roof = again(B, "roof", ("27.90, 44.56, D", f"27.90, {CX}, D"), ("(35.6, 12.0)", "(14.1, 12.55)"))
B.FLOORS.update(L02=floor2, L04=floor4, L05=roof); fit.floor4 = inside; C.chains = D.chains = chain
B.LEVELS = [(*l[:4], {"L01": "L01", "L04": "L04"}.get(l[0], l[4]), *l[5:]) for l in B.LEVELS]      # storeys that look the same share a name


# ------------------------------------------------------------------ the drawing
def plan(s, bl, old=False, below=11):
    own, B.OUTLINE = B.OUTLINE, BACK if s.level == "L04" else B.OUTLINE                   # for the stone facing
    try: d = O_plan(s, bl, old, below)
    finally: B.OUTLINE = own
    if s.level == "L05" and BELOW:
        t = floor4(); d.outline("A-ROOF-FINE", D.unary_union([B.rect(w["a"], w["b"], w["t"]) for w in t.walls if w["id"].startswith("X-parapet")])); d.hatch("A-FLOR-PATT", Polygon(DECK), .15, 0, "LINE"); D.level(d, (38.6, 6.1), D.FFL["L04"])
        d.text("A-ANNO", (39.3, 7.4), "מרפסת גג קומה 4", 2.0).text("A-ANNO", (39.3, 6.95), "TERRACE OF FLOOR 4", 1.6)
    return d


O_plan, O_cloud, D.CX = D.plan, D.cloud, CX; D.plan = plan; D.cloud = lambda d, poly: O_cloud(d, [(37.2, 9.6), (42.2, 9.6), (42.2, 14.2), (37.2, 14.2)])
again(D, "roof_things", ("(36.4, 15.0)", "(14.1, 15.0)"), ("(40.2, 5.0), ", ""), ("((36.6, 7.6), (33.6, 5.3)), ((36.6, 7.6), (39.6, 5.3))", "((30.6, 8.6), (32.8, 5.3)), ((34.4, 8.6), (33.2, 5.3))"))
again(D, "site", ("(B.PLANT[0], B.PLANT[2], B.PLANT[1], B.PLANT[3])): R(\"A-PART\", *q)", "(B.PLANT[0], B.PLANT[2], B.PLANT[1], B.PLANT[3])): R(\"A-PART\", *q)\n    d.line(\"A-PART\", *g((CX, 0), (CX, 15.6))); d.text(\"A-ANNO\", m((39.4, 9.4)), \"מרפסת גג\", 2.2, m.rot)"), ("m((35, 4))", "m((28.4, 4))"), ("m((12.0, 12.0))", "m((11.0, 6.4))"), ("m((12.0, 9.6))", "m((11.0, 4.0))"))
again(D, "elevation", ("(0, top), (W, top), (W, -.15)); d.line(\"A-ELEV\", (W, top), (X, top), (X, -.15)); d.line(\"A-ELEV-FINE\", (0, top - .12), (X, top - .12));",
                       "(0, top), (CX, top), (CX, low), (W, low), (W, -.15)); d.line(\"A-ELEV\", (W, low), (X, low), (X, -.15)); d.line(\"A-ELEV-FINE\", (0, top - .12), (CX, top - .12)).line(\"A-ELEV-FINE\", (CX, low - .12), (X, low - .12)); d.rect(\"A-ELEV\", CX - .30, Z[4], CX, top);"),
      ("top = ROOF + 1.10\n", "top, low = ROOF + 1.10, Z[4] + 1.10\n"), ("t = Z[i + 1];", "t = Z[i + 1]; W, X = (CX - .30, CX - .30) if i == 4 else (B.SE[0], B.NE[0]);"), ("for x in xs:", "for x in xs if i < 4 else [x for x in xs if x < CX - .31] + [CX - .33]:"), ("for k in range(1, 12):", "for k in range(1, 12 if i < 4 else 1):"),
      ("d.rect(\"A-ELEV-HEVY\", x0,", "W, X = B.SE[0], B.NE[0]; d.rect(\"A-ELEV-HEVY\", x0,"), ("for a, b in ((18.80, 27.90), (9.95, 17.10)): d.line(\"A-ELEV\", (a, top), (a, ROOF + B.HROOF), (b, ROOF + B.HROOF), (b, top));", "for a, b, c in ((18.80, 27.90, top), (9.95, 17.10, ROOF + 2.0)): d.line(\"A-ELEV\", (a, c), (a, ROOF + B.HROOF), (b, ROOF + B.HROOF), (b, c));"), ("מודול 135\", 12.5, 20.95", "מודול 135\", 31.6, 20.95"))


# ------------------------------------------------------------------ the files
def main():
    a = [x for x in sys.argv[1:] if not x.startswith("--")]
    if len(a) != 1: raise SystemExit(__doc__)
    out = Path(a[0]).resolve(); src = B.REPO / "buildings/hadas5"; q = D.pdf(out / "input/stepped_plans.pdf"); print(q, q.stat().st_size // 1024, "KB")
    J = json.loads((src / "building.json").read_text()); J.pop("alternatives", None); J.update(id=out.name, name=dict(en="Hadas 5, stepped", he="הדס 5, מדורג"), sheets=[dict(file="input/stepped_plans.pdf")]); (out / "building.json").write_text(json.dumps(J, ensure_ascii=False, indent=1) + "\n")
    (out / "corrections.json").write_text((src / "corrections.json").read_text()); sys.argv = [sys.argv[0], "--out", str(out / "truth")]; B.main(); audit.offices(out / "truth")


if __name__ == "__main__": main()
