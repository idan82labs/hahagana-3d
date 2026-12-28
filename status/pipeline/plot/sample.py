"""A small invented house for the tests of `site` and `views`: only what a plan file must hold (python3 sample.py DIR [box|ell|slant|low|tower])."""
import json, math, sys
from pathlib import Path

SHAPES = {"box": [(0, 0), (34, 0), (34, 19), (0, 19)], "ell": [(0, 0), (42, 0), (42, 16), (18, 16), (18, 32), (0, 32)], "slant": [(0, 0), (30, 0), (38, 9), (38, 24), (0, 24)], "low": [(0, 0), (90, 0), (90, 18), (0, 18)], "tower": [(0, 0), (18, 0), (18, 18), (0, 18)]}
FLOORS = {"low": 2, "tower": 14}


def sample(root, shape="box", street=("S",), parking=("E",), floors=None, bearing=118.0, trees=14, kind="plot"):
    root = Path(root); P = SHAPES[shape]; floors = floors or FLOORS.get(shape, 5); ox, oy = 4.0, 3.0; foot = [(x * .94 + ox + .5, y * .9 + oy + 1.2) for x, y in P]; full = [(x + ox, y + oy) for x, y in P]; r3 = lambda p: [round(v, 3) for v in p]
    def edges(q, kind, doors=()):
        out = []
        for i, (a, b) in enumerate(zip(q, q[1:] + q[:1])): L = math.dist(a, b); out.append(dict(id=f"f{i}", kind=kind, a=r3(a), b=r3(b), stations=[round(k * 1.5, 3) for k in range(int(L / 1.5) + 1)], windows=[], doors=[d for d in doors if d["edge"] == i]))
        return out
    def door(i, t, w, kind): a, b = foot[i], foot[(i + 1) % len(foot)]; return dict(id=f"d{i}{int(t * 10)}", edge=i, kind=kind, w=w, h=2.4, c=r3((a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t)))
    x0, x1 = foot[0][0], foot[1][0]; y0 = foot[0][1]; w = x1 - x0; room = lambda i, k, n, a, b, d=9.0: dict(id=i, kind=k, name_he=n, poly=[r3(p) for p in ((x0 + w * a, y0), (x0 + w * b, y0), (x0 + w * b, y0 + d), (x0 + w * a, y0 + d))])
    ground = dict(schema="status-plan/1", level="L00", outline=[r3(p) for p in foot], slab=dict(outer=[[r3(p) for p in foot]], holes=[]), walls=[], solids=[], doors=[], facade=edges(foot, "curtain", [door(0, .52, 2.6, "sliding"), door(0, .14, 1.8, "double"), door(len(foot) - 2, .4, 1.0, "single")]), stairs=[], elevators=[], rooms=[room("cafe", "retail", "בית קפה", 0, .3), room("lobby", "lobby", "לובי", .3, .75), room("shop", "retail", "חנות", .75, 1)])
    plan = lambda l: dict(schema="status-plan/1", level=l, outline=[r3(p) for p in full], slab=dict(outer=[[r3(p) for p in full]], holes=[]), walls=[], solids=[], doors=[], facade=edges(full, "curtain"), stairs=[], elevators=[], rooms=[])
    lev = [dict(id="L00", ffl=0.0, h=4.8, role="ground", plan="L00", name_he="קומת קרקע", name_en="Ground floor")] + [dict(id=f"L{i:02d}", ffl=round(4.8 + 3.6 * (i - 1), 3), h=3.6, role="office", plan="L01", name_he=f"קומה {i}", name_en=f"Floor {i}") for i in range(1, floors)] + [dict(id=f"L{floors:02d}", ffl=round(4.8 + 3.6 * (floors - 1), 3), h=1.2, role="roof", plan=f"L{floors:02d}", name_he="גג", name_en="Roof")]
    files = {"building.json": dict(schema="showcase-building/1", id=f"sample_{shape}", name=dict(en="Sample", he="דוגמה"), place=dict(lat=32.08, lon=34.79, tz="Asia/Jerusalem", date="04-21", bearing=bearing), site=dict(kind=kind, street=list(street), parking=list(parking), trees=trees), brand=dict(color="#c8a06a", logo=None), assumed=[]),
             "data/levels.json": dict(slab=.35, ceiling=2.8, levels=lev), "data/plan/L00.json": ground, "data/plan/L01.json": plan("L01"), f"data/plan/L{floors:02d}.json": plan(f"L{floors:02d}")}
    for k, v in files.items(): f = root / k; f.parent.mkdir(parents=True, exist_ok=True); f.write_text(json.dumps(v, ensure_ascii=False, indent=1))
    return root


def as_map(root):
    """an invented answer of the map server for the sample's place, with the faults real ones have: a street through the corner of the plot, a house where the new one will stand, missing and absurd values, broken elements"""
    root = Path(root); B = json.loads((root / "building.json").read_text()); lat, lon, b = B["place"]["lat"], B["place"]["lon"], math.radians(B["place"]["bearing"]); f = math.radians(lat); kx, ky = 111412.84 * math.cos(f) - 93.5 * math.cos(3 * f), 111132.95 - 559.85 * math.cos(2 * f)
    def at(p): u, v = p[0] - 21, p[1] - 12.5; e, n = u * math.sin(b) - v * math.cos(b), u * math.cos(b) + v * math.sin(b); return dict(lat=round(lat + n / ky, 7), lon=round(lon + e / kx, 7))
    E = []; way = lambda pts, close=False, **t: E.append(dict(type="way", id=100 + len(E), tags={k.replace("__", ":"): v for k, v in t.items()}, geometry=[at(p) for p in (list(pts) + [pts[0]] if close else pts)])); node = lambda p, **t: E.append(dict(type="node", id=100 + len(E), tags=t, **at(p)))
    main_ = [(-340, -62), (-160, -38), (-60, -20), (0, -11), (60, -7), (150, -16), (340, -60)]; way(main_[:4], highway="tertiary", name="רחוב הדוגמה", name__en="Sample <b>Street"); way(main_[3:], highway="tertiary", name="רחוב הדוגמה", name__en="Sample <b>Street", width="1000000")
    side = [(60, -7), (66, 60), (74, 160), (90, 340)]; way(side, highway="residential", width="7.5 m"); way([(-60, -20), (-72, 80), (-60, 330)], highway="residential", lanes="2"); way([(66, 60), (0, 66), (-70, 72)], highway="residential", oneway="yes"); way([(0, 66), (2, 46), (24, 44)], highway="service", service="parking_aisle"); way([(150, -16), (158, -150), (170, -340)], highway="secondary", lanes="4", width="abc"); way([(-60, -20), (-40, -150), (-30, -340)], highway="unclassified"); way([(10, -12), (14, -70), (30, -120)], highway="footway")
    box_ = lambda x, y, w, d, a=0: [(x + c * math.cos(a) - e * math.sin(a), y + c * math.sin(a) + e * math.cos(a)) for c, e in ((0, 0), (w, 0), (w, d), (0, d))]
    for i, (x, y, w, d, a, t) in enumerate(((2, 4, 30, 14, .05, dict(building="yes")), (-44, 6, 22, 16, .1, dict(building="apartments", building__levels="4")), (-50, 34, 24, 18, .1, dict(building="residential", height="15.5")), (84, 0, 18, 30, .05, dict(building="yes")), (86, 44, 20, 20, .05, dict(building="retail")), (-40, 90, 40, 14, 0, dict(building="school")), (20, 84, 14, 12, .2, dict(building="house")), (40, 90, 14, 12, .2, dict(building="detached", height="-3")), (0, -60, 34, 16, .15, dict(building="apartments")), (50, -56, 26, 18, -.1, dict(building="yes", building__levels="99999")), (90, -70, 30, 18, -.2, dict(building="office", building__levels="11")), (-40, -70, 24, 18, .2, dict(building="yes")), (0, 170, 40, 20, 0, dict(building="yes")), (120, 170, 40, 20, 0, dict(building="yes", building__levels="6")), (-200, 60, 30, 20, .3, dict(building="yes")), (180, 40, 30, 20, .3, dict(building="yes")), (120, 100, 6, 5, 0, dict(building="shed")))): way(box_(x, y, w, d, a), True, **t)
    way(box_(98, 8, 40, 60, .05), True, leisure="park"); way(box_(4, 40, 26, 16, .02), True, amenity="parking"); way(box_(-160, -140, 100, 90), True, landuse="forest"); node((41, -8.2), highway="crossing"); node((-30, -15.4), highway="crossing")
    for p, t in (((104, 20), dict(genus="Pinus", height="9")), ((112, 40), dict(species="Olea europaea")), ((120, 30), {}), ((70, 30), dict(leaf_type="needleleaved")), ((300, 0), {})): node(p, natural="tree", **t)
    E.append(dict(type="relation", id=900, tags=dict(building="yes", building__levels="3"), members=[dict(type="way", role="outer", geometry=[at(p) for p in ((-120, 10), (-90, 10), (-90, 40))]), dict(type="way", role="outer", geometry=[at(p) for p in ((-90, 40), (-120, 40), (-120, 10))]), dict(type="way", role="inner", geometry=[at(p) for p in ((-112, 18), (-98, 18), (-98, 32), (-112, 32), (-112, 18))])]))
    E += [dict(type="way", id=901, tags=dict(building="yes")), dict(type="way", id=902, tags=dict(highway="residential"), geometry=[None, None]), dict(type="node", id=903, tags=dict(natural="tree")), dict(type="way", id=904, tags=dict(building="yes"), geometry=[at(p) for p in ((130, 60), (150, 80), (150, 60), (130, 80), (130, 60))])]
    f = root / f"work/site/osm/{lat:.4f}_{lon:.4f}.json"; f.parent.mkdir(parents=True, exist_ok=True); f.write_text(json.dumps({"from": "sample.py", "elements": E}, ensure_ascii=False)); return root


if __name__ == "__main__": print(sample(sys.argv[1], *(sys.argv[2:3] or ["box"])))
