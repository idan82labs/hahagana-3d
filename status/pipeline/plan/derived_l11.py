"""derived_l11 - roof garden (L11) -> data/plan/L11.json, data/layouts/L11.json

    python3 pipeline/plan/derived_l11.py              writes both files
    python3 pipeline/plan/derived_check.py L11        geometry, circulation and furniture checks
    python3 pipeline/plan/derived_draw.py L11 OUT.png clean drawing

The brochure has no plan of this level.  Three sources fix it:
  floors 6-10 (data/plan/common.json, L06.json, exact CAD)  outline, slab, cores, stairs and lifts, carried straight up
  photogrammetry.json -> roof                               head houses, pergolas, screens, doors, trees and furniture measured in the renders
  pipeline/building/roof_design.json                        the roof garden built on these measurements by building/roof.py
The third file is read with the generator's own code (formulas, furniture groups, louvres, string lights), so that plan and model cannot drift
apart: run this file again when roof_design.json changes.  Corrections that are not in that file yet stand in tidy().  The closed rooms inside
the head houses are design; they carry "assumed".
All heights are metres above the finished deck (44.90 above the plaza)."""
import random

from derived_common import *

sys.path[:0] = [str(pt.ROOT / "pipeline/building"), str(pt.ROOT / "pipeline/lib")]
import roof_data  # noqa: E402
from roof_fit import Fit  # noqa: E402
from roof_parts import G, Face  # noqa: E402
from roof_shell import Shell  # noqa: E402

F = LEVELS["facade"]
DECK = next(q["ffl"] for q in LEVELS["levels"] if q["id"] == "L11")
Z = lambda z: round(z - DECK, 3)                                              # height above the plaza -> above the deck
NE_TOP, N_TOP, GLASS_TOP, CAP_TOP, RAIL = Z(F["ne_parapet_top"]), Z(F["n_parapet_top"]), Z(F["tower_glass_top"]), Z(LEVELS["tower_top"]), LEVELS["roof_balustrade_h"]
WALL_H, ROOF_H, SCREEN_H, LOUVRE_H = 3.48, 3.77, 3.79, 2.40                   # head houses: top of the wall, top of the roof edge; white screen; louvred screens
FACE = 1.2                                                                    # white inner face of the tower screen: x on the NW side, y on the SW side

# ------------------------------------------------------------------------------------------------------------------------- walls
# core walls that rise through the roof unchanged; the light cupboard walls of the floors below end under the slab
KEEP = ("A-shelter-W A-shelter-N A-shelter-E A-shelter-SW A-shelter-S A-shelter-doorW A-shelter-NE A-lift-W A-lift-E A-lift-shaftW A-lift-shaftW-N A-lift-shaftW-mid A-lift-shaftW-mid2 A-lift-E-mid A-lift-E-S A-lift-shaftE "
        "A-core-N A-lobby-S A-lobby-N A-stairs-W A-stairs-E A-stairs-S A-util-W A-util-E A-corr-N A-corr-NE A-swc-W A-cupN-E A-wca-E A-wcf-S A-wcf-W A-wcf-W2 A-wcf-W3 A-wcf-N "
        "B-N B-W B-lift-front B-lift-lobby-E B-shelter-W B-shelter-S B-stairs-W B-stairs-E").split()
KEEP_SOLIDS = ("A-jamb-stair-W", "A-jamb-stair-E")
# id, kind, a, b, thickness, extras
WALLS = [
    # A, N half: lifts and stairs.  Front on the corridor face of the core (y 17.612), closed where the corridor was open
    ("L11-A-front", "core", (8.1, 17.687), (15.201, 17.687), .15), ("L11-A-W", "core", (8.2, 17.612), (8.2, 18.708), .20), ("L11-A-mouth", "core", (15.101, 18.708), (15.101, 19.8), .20),
    ("L11-A-exit", "core", (21.547, 17.737), (22.65, 17.737), .25),
    # A, S half: on the walls of the accessible and the women's toilets, its W end stands between the two toilets of the floors below
    ("L11-wc-S", "core", (12.2, 10.617), (17.45, 10.617), .25), ("L11-wc-W", "core", (12.3, 10.492), (12.3, 15.35), .20), ("L11-wc-N", "core", (12.2, 15.25), (23.9, 15.25), .20), ("L11-wc-E", "core", (23.725, 10.492), (23.725, 15.35), .35),
    ("L11-wca-N", "wc", (12.4, 12.96), (15.051, 12.96), .10), ("L11-wcm-E", "wc", (14.951, 12.978), (14.951, 15.15), .20), ("L11-wcf-NW", "wc", (17.45, 14.168), (18.05, 14.168), .20),
    # B: bar pavilion round lift E5, shelter and stairs of core B
    ("L11-B-W", "ext_solid", (32.325, 9.282), (32.325, 15.559), .25), ("L11-B-SE", "ext_solid", (58.825, 9.282), (58.825, 15.559), .25), ("L11-B-front-W", "ext_solid", (32.2, 9.405), (40.653, 9.405), .246), ("L11-B-front-E", "ext_solid", (51.929, 9.405), (58.95, 9.405), .246),
    ("L11-B-rear-W", "ext_solid", (32.2, 15.434), (40.653, 15.434), .25), ("L11-B-rear-E", "ext_solid", (51.929, 15.434), (58.95, 15.434), .25),
    ("L11-B-store-N", "core", (43.503, 12.634), (50.529, 12.634), .248), ("L11-B-E", "core", (51.804, 12.51), (51.804, 15.559), .25),
    ("L11-B-lobby-W", "partition", (48.9, 9.528), (48.9, 12.51), .20), ("L11-B-lobby-E", "partition", (52.3, 9.528), (52.3, 12.51), .20), ("L11-B-lobby-NE", "partition", (51.679, 12.634), (52.4, 12.634), .248),
    ("L11-vit-W", "partition", (55.65, 9.528), (55.65, 10.8), .10), ("L11-vit-E", "partition", (57.15, 9.528), (57.15, 10.8), .10), ("L11-vit-N", "partition", (55.6, 10.75), (57.2, 10.75), .10),
    # white screen in front of the technical zone, louvred screens at its two ends
    ("L11-screen", "ext_solid", (23.9, 18.1), (46.9, 18.1), .20, dict(h=SCREEN_H)), ("L11-screen-E", "ext_solid", (46.8, 18.1), (46.8, 15.559), .20, dict(h=SCREEN_H)),
    ("L11-louvre-SE", "partition", (58.95, 15.559), (58.95, 27.136), .11, dict(h=LOUVRE_H, louvred=True, note="fixed dark blades on posts")), ("L11-louvre-NW", "partition", (8.1, 26.255), (8.1, 29.821), .11, dict(h=LOUVRE_H, louvred=True, note="fixed dark blades on posts")),
]
SHUT = dict(**{"pass": False})                                                # stays shut for visitors; the navigation reads `pass`
# id, wall, position, width, side it opens to, extras.  modelled:false = in the plan only, building/roof.py has no opening there yet
DOORS = [
    ("L11-d-stair-exit", "L11-A-exit", 22.099, 1.103, "S", dict(src_note="closes the opening of the stair lobby of the floors below")),
    ("L11-d-entrance", "B-shelter-S", 50.17, 1.80, "S", dict(kind="glass", hinge="both", h=2.30, glazed=True, src_note="o7 x 49.6-50.7, p5 glazed double door x 49.2-51.1")),
    ("L11-d-pier", "L11-A-front", 9.55, .90, "S", dict(h=2.10, leaf="cupboard", src_note="o7 x 9.1-10.0", **SHUT)),
    ("L11-d-cup", "L11-A-front", 11.85, 1.40, "S", dict(kind="double", hinge="both", h=2.10, leaf="cupboard", src_note="o7 grey panel x 11.0-12.75; behind the boards of p5", modelled=False, **SHUT)),
    ("L11-d-vitrine", "L11-B-front-E", 56.38, .50, "S", dict(kind="glass", h=2.25, glazed=True, leaf="cupboard", src_note="p5 narrow glazed leaf", **SHUT)),
    ("L11-d-tech", "L11-screen", 45.90, 1.10, "N", dict(src_note="service gate, hidden in the pictures", **SHUT)),
    ("L11-d-gate-SE", "L11-louvre-SE", 17.659, 1.00, "W", dict(h=2.10, hinge="hi", **SHUT)), ("L11-d-gate-NW", "L11-louvre-NW", 28.155, 1.00, "E", dict(h=2.10, **SHUT)),
    ("L11-d-wc", "L11-wc-S", 16.435, 1.37, "S", dict(kind="double", hinge="both", h=2.12, src_note="o7 beige double door x 15.75-17.12; p5 shows boards here", modelled=False, **SHUT)),
    ("L11-d-wca", "A-wca-E", 11.80, .95, "E", dict(kind="wc", hinge="lo", modelled=False, **SHUT)), ("L11-d-wcm", "L11-wcm-E", 14.05, .90, "W", dict(kind="wc", hinge="hi", modelled=False, **SHUT)),
    ("L11-d-wc-store", "A-wcf-W", 14.70, .80, "W", dict(hinge="hi", modelled=False, **SHUT)),
    ("L11-d-kitchen", "L11-B-rear-W", 38.60, 1.00, "S", dict(hinge="hi", modelled=False, **SHUT)), ("L11-d-bar", "L11-B-front-W", 39.70, .90, "N", dict(leads_to="inside of the bar", modelled=False, src_note="the bar is closed on three sides, its staff comes through the wall", **SHUT)),
    ("L11-d-store-E", "L11-B-rear-E", 55.60, 1.00, "S", dict(modelled=False, **SHUT)),
]
KEEP_DOORS = {"A-d-lobby-S": {}, "A-d-stairs": {}, "B-d-stairs2": {}, "B-d-liftlobby": {}, "A-d-lobby-N": SHUT, "A-d-shelter-W": SHUT, "B-d-stairs": SHUT, "A-d-wcf": dict(modelled=False, **SHUT),
              "B-d-shelterlobby": dict(modelled=False, **SHUT), "B-d-shelter-N": dict(wall="L11-B-store-N", modelled=False, **SHUT), "d-E1": {}, "d-E2": {}, "d-E3": {}, "d-E4": {}, "d-E5": {}}

# ------------------------------------------------------------------------------------------------------------------------- rooms
# the deck is one floor; these lines divide it: end of the tower screen, both mouths of the lane between the two halves of head house A
CUTS = [((15.621, 2.6), (15.621, 10.6)), ((12.2, 15.25), (12.2, 17.7)), ((23.9, 15.25), (23.9, 17.7))]
KEEP_ROOMS = {"C-lift-lobby": "Lift lobby", "C-stair-lobby": "Stair lobby", "A-stairs": "Stairs A", "B-stairs": "Stairs B", "B-lobby-lift": "Service lift lobby", "B-lobby-shelter": "Vestibule", "S1": None, "S1b": None, "S2": None, "S3": None, "S5": None}
# id, kind, name_he, seed, extras
ROOMS = [
    ("roof", "terrace", "גן הגג", (45.0, 5.9), dict(name_en="Roof garden")), ("roof_tower", "terrace", "מרפסת המגדל", (3.0, 14.0), dict(name_en="Tower terrace")), ("roof_lane", "terrace", "מעבר מקורה", (13.5, 16.3), dict(name_en="Covered lane to lifts and stairs")),
    ("L11-B-lobby", "lobby", "מבואה", (50.5, 11.0), dict(name_en="Lobby of the pavilion")),
    ("roof_tech", "utility", "אזור טכני", (30.0, 24.0), dict(name_en="Technical area", open_air=True)),
    ("roof_kitchen", "utility", "מטבח הבר", (36.0, 12.5), dict(name_en="Bar kitchen", assumed=True)), ("roof_bar_store", "utility", "מחסן הבר", (46.5, 11.0), dict(name_en="Bar store", assumed=True)),
    ("roof_store", "utility", "מחסן גינה וציוד", (56.0, 13.0), dict(name_en="Garden store", assumed=True)), ("roof_vitrine", "utility", "ויטרינה", (56.4, 10.1), dict(name_en="Glazed cabinet", assumed=True)),
    ("roof_plant", "utility", "חדר טכני", (10.0, 23.0), dict(name_en="Plant room", assumed=True)), ("L11-cup-A", "utility", "ארון מערכות", (12.0, 18.1), dict(name_en="Service cupboard", assumed=True)),
    ("roof_wc_hall", "corridor", "מבואת שירותים", (16.2, 12.0), dict(name_en="Toilet lobby", assumed=True)), ("roof_wca", "wc_acc", "ש. נכים", (13.5, 11.8), dict(name_en="Accessible toilet", assumed=True)), ("roof_wcm", "wc_m", "ש. גברים", (13.5, 14.0), dict(name_en="Toilet M", assumed=True)),
    ("roof_wcf", "wc_f", "ש. נשים", (21.0, 12.5), dict(name_en="Toilets F", assumed=True)), ("roof_wc_store", "utility", "מחסן ניקיון", (20.5, 14.7), dict(name_en="Cleaner's store", assumed=True)),
    ("L11-S6", "shaft", "פיר", (19.5, 18.8), dict(note="head of the service cupboards of the floors below, closed")), ("L11-S7", "shaft", "פיר", (23.2, 18.8), dict(note="head of the pipe duct behind the stair lobby, closed")),
]


def tidy(d):
    """corrections that are not in roof_design.json yet; reported to its owner, without effect once they are in the file"""
    t = d["tech"]
    if t["pv"]["y"][0] < 19.4:                                                # the rows covered the walkway at y 18.8-19.4
        t["pv"]["y"] = [19.6, 26.6]
    for q in t["ducts"]:
        for v in q["path"]:
            if v[0] == 45.4 and v[1] < 19.8:                                  # came down on the same walkway, behind the service gate
                v[1] = 19.85
            if v[0] == 38.3 and v[1] == 26.4:                                 # touched the second cable tray
                v[1] = 26.25
            if v[0] == 25.2:                                                  # hung 5 cm over the edge of the walkway
                v[0] = 25.3
        if q["path"][-1][2] > .5:                                             # ended in mid-air, the others go down into the roof
            q["path"].append([*q["path"][-1][:2], .05])
    for q in t["fans"]:
        if abs(q[1] - 27.6) < .05:                                            # reached into the walkway at y 27.7-28.3
            q[1] = 27.3
        if q[:2] == [36.4, 26.3]:                                             # the first cable tray ran through it
            q[0] = 35.85
    se = next(k["p"] for k in d["trees"] if k["id"] == "t_se1")
    for q in d["festoon"]["strings"]:
        p, near = q["path"], lambda v, x, y: math.dist(v[:2], (x, y)) < .1
        if near(p[0], 58.3, 8.0) and near(p[-1], 66.43, 8.1):                 # its globes lay on the parasol at (63.3, 6.8)
            q["sag"] = min(q["sag"], .4)
        elif near(p[0], 58.3, 8.0) and near(p[-1], 67.9, 3.1):                # pierced the parasol at (64.6, 4.7): now above both, from the corner of the pavilion roof to the first tree of the SE belt
            q.update(path=[[60.4, 7.1, 3.35], [*se, 3.0]], sag=.25)
        elif len(p) == 3 and near(p[1], 61.6, 3.6):                           # its middle hung on nothing: now the low string of the brochure picture along the front row, from pole to pole
            q.update(path=[[*p[0][:2], 2.85], [*p[2][:2], 2.9]], sag=.55)
    return d


class Pen:
    """takes the place of the mesh: accepts every drawing call, keeps the straight members"""
    rnd = random.Random(0)

    def __init__(s):
        s.beams = []

    def part(s, *a, **k):
        return s

    def beam(s, p, a, b, w, h, mat, **k):
        s.beams.append((tuple(map(float, a)), tuple(map(float, b)), w, h, mat))

    def __getattr__(s, name):
        return lambda *a, **k: None


class Dry(Shell, Fit):
    """the roof generator without meshes: same design file, same code, keeps only what stands where"""

    def __init__(s):
        roof_data.PLAN = roof_data.LAYOUT = Path("/none")                     # the plan made here must not feed back into itself
        s.D = roof_data.Data()
        s.D.glow = lambda *a: (0, None, 0, (0, 0))
        s.d, s.g, s.items, s.obst, s.tables, s.mats, s.missing, s.trunks, s.stem_at = tidy(s.D.D), Pen(), [], [], [], {}, set(), {}, []

    def add(s, id, p, z=0., rot=0., sc=1., wd=None, part="furniture", ref=None):
        if id in CAT:
            it = item(id, *(round(float(v), 4) for v in p[:2]), round(float(rot) % 360, 2))
            s.items.append({**it, **({"z": round(float(z), 3)} if z else {}), **({"s": round(float(sc), 4)} if abs(sc - 1) > 1e-6 else {}), **({"wd": [round(float(q), 4) for q in wd]} if wd else {})})

    def fixture(s, id, p, z, rot=0., dirn=None):
        s.add(id, p, z, rot)

    def round_table(s, c):
        s.tables.append(tuple(c))

    def lamp(s, *a, **k):
        pass

    fill = mix = plant = lamp


def nd(e, **k):
    """copy of an entry of floors 6-10 without its origin tag"""
    return {**{a: json.loads(json.dumps(b)) for a, b in e.items() if a not in ("src", "label", "area_with", "area_gross")}, **k}


def ring(g):
    return [tuple(c) for c in g.exterior.coords[:-1]]


def rects(c, w, d, rot=0.):
    return ring(Polygon([turn(q, rot) + c for q in ((-w / 2, -d / 2), (w / 2, -d / 2), (w / 2, d / 2), (-w / 2, d / 2))]))


def nets(P, extra, cuts):
    """all pieces of the floor between the walls, low ones included"""
    g = Polygon(P["inner"]).difference(unary_union([pt.wall_poly(w).buffer(1e-4, join_style=2) for w in P["walls"]] + [pt.solid_poly(s).buffer(1e-4, join_style=2) for s in P["solids"]] + [q.buffer(1e-4, join_style=2) for q in extra]))
    for p, q in cuts:
        g = g.difference(LineString([p, q]).buffer(5e-4, cap_style=2))
    return pt._polys(g)


# ------------------------------------------------------------------------------------------------------------------------- structures
def structures(R, P, floor):
    """everything on the roof that has no slot in the schema.  z0, z1 above the deck; positions of the pictures"""
    d, q = R.d, []
    add = lambda id, kind, z0=None, z1=None, **k: q.append({"id": id, "kind": kind, **k, **({} if z0 is None else {"z0": round(z0, 3)}), **({} if z1 is None else {"z1": round(z1, 3)})})
    seg = lambda b, face, s0, s1, off=0.: [Face(face, R.blocks[b].outer).p(s, off, 0)[:2] for s in (s0, s1)]
    # head houses, their roofs and cladding
    for b in d["blocks"]["list"]:
        add(f"head-house-{b['id']}", "head_house", 0, WALL_H, poly=b["outer"], finish=b["mat"])
        add(f"roof-{b['id']}", "roof_sheet", WALL_H, ROOF_H, poly=b["rim"], note="ribbed light sheet inside a bright rim; no solar panels in any picture")
    for n, c in enumerate(d["cladding"]["items"]):
        t = d["cladding"].get(c["type"], {})
        add(f"cladding-{n + 1}", "cladding", *(t.get("z") or (0, 3.47)), type=c["type"], of=f"head-house-{c['block']}", line=seg(c["block"], c["face"], c["from"], c["to"]), finish=t.get("mat") or c.get("mat"), **({"pitch": t["pitch"], "w": t["w"], "d": t["d"]} if c["type"] == "battens" else {}))
    for n, c in enumerate(d["cladding"]["slots"]):
        add(f"light-slot-{n + 1}", "light_slot", *c["z"], of=f"head-house-{c['block']}", c=seg(c["block"], c["face"], c["s"], c["s"])[0], w=c["w"])
    l = d["cladding"]["lamp"]
    for n, c in enumerate([c for c in d["cladding"]["slots"] if c.get("lamp")] + d["cladding"]["lamps"]):
        add(f"wall-lamp-{n + 1}", "wall_lamp", l["z"] - l["h"] / 2, l["z"] + l["h"] / 2, of=f"head-house-{c['block']}", c=seg(c["block"], c["face"], c["s"], c["s"], l["off"] + .036)[0], r=l["d"] / 2, note="black cylinder, light up and down")
    z = d["cladding"]["grazer"]
    for n, c in enumerate(z["runs"]):
        add(f"wall-washer-{n + 1}", "light_line", z["z"], z["z"] + .045, line=seg(c["block"], c["face"], c["from"], c["to"], z["off"]), w=z["w"])
    # pergolas: frame, louvre bars (every 0.711 m) with three blades between them
    c = d["canopies"]
    top, bm, rb, bl = c["beam"]["top"], c["beam"], c["rib"], c["blades"]
    R.build_canopies()
    ribs = [b for b in R.g.beams if b[4] == rb["mat"] and abs(b[2] - rb["w"]) < 1e-6 and abs(b[3] - rb["h"]) < 1e-6]
    for k in c["list"]:
        o = R.can[k["id"]][0]
        mine = [[*a[:2], *b[:2]] for a, b, *_ in ribs if o.buffer(.01).contains(LineString([a[:2], b[:2]]))]
        add(f"canopy-{k['id']}", "pergola", top - bm["h"], top, poly=ring(o), beam=[bm["w"], bm["h"]], louvres={"section": [rb["w"], rb["h"]], "z0": round(top - rb["below_top"] - rb["h"], 3), "z1": round(top - rb["below_top"], 3), "pitch": R.D.ph["canopies"]["louvres"]["pitch"], "lines": mine},
            blades={"per_gap": bl["n"], "w": bl["w"], "t": bl["t"], "tilt": bl["tilt"], "z": round(top - bl["z_below_top"], 3)}, light="warm line on the inner side of the frame", note="carried by the head houses, open to the sky at the corners")
    for n, k in enumerate(c["posts"]):
        add(f"canopy-post-{n + 1}", "post", 0, top - bm["h"], poly=rects(k["p"], k["size"], k["size"]), of="canopy-B")
    # screens
    s = d["screens"]
    add("white-screen", "screen_wall", 0, SCREEN_H, poly=ring(R.screen), finish="stucco_white", walls=["L11-screen", "L11-screen-E"])
    for k in s["louvred"]:
        add(f"louvred-screen-{k['id']}", "louvred_screen", 0, LOUVRE_H, line=[k["a"], k["b"]], walls=[f"L11-louvre-{k['id']}"], note="blades 0.11 m wide, tilted 38 degrees")
    # tower screen: the curtain wall of the tower ends 2.86 m above the deck below a white cap, plain white wall inside
    x1, yn = d["tower_screen"]["end_x"], lambda x: 26.829 + .36932 * x
    body = [(.217, .217), (x1, .217), (x1, FACE), (FACE, FACE), (FACE, yn(FACE)), (.217, yn(.217))]
    cap = [(-.28, -.28), (x1 + .14, -.28), (x1 + .14, 1.35), (1.35, 1.35), (1.35, yn(1.35)), (-.28, yn(-.28))]
    t = d["tower_screen"]
    add("tower-screen", "tower_screen", 0, GLASS_TOP, poly=body, note="glass of the facade outside, white wall inside; closes the terrace against the W corner")
    add("tower-cap", "tower_cap", GLASS_TOP, CAP_TOP, poly=cap, holes=[], finish="white", note="outline of the white cap over the screen; it overhangs both faces")
    add("tower-ribs", "steel_ribs", .17, t["top"], lines=[[(FACE, FACE), (x1, FACE)], [(FACE, yn(FACE)), (FACE, FACE)]], pitch=t["rib_pitch"], rails=t["rail_z"], note="white tapered fins with two rails on the inner face")
    # parapets of the rear: slanted N wall (white, 3.25 m), NE wall and the wing balcony below
    add("n-parapet-end", "parapet", 0, N_TOP, poly=ring(pt.wall_poly(next(w for w in R.D.core["walls"] if w["id"] == "C-N-screen"))), finish="white", note="free end of the slanted wall")
    add("wing-parapet", "parapet", 0, NE_TOP, poly=[(32.279, 27.536), (32.579, 27.536), (32.579, 38.861), (32.279, 38.750)])
    add("wing-roof", "gravel", -.045, 0, poly=[(30.45, 27.536), (32.279, 27.536), (32.279, 38.750), (30.45, 38.075)], note="roof over the balconies of the wing")
    # balustrade
    b = d["balustrade"]
    path = [w["a"] for w in P["walls"] if w["id"].startswith("L11-rail")] + [P["walls"][[w["id"] for w in P["walls"]].index("L11-rail-5")]["b"]]
    J = sorted(v for x in R.D.series(b["joints"]) for v in (x, x + 2.577 / b["posts_per_joint"]))
    add("balustrade", "balustrade", b["kerb"], b["top"], path=path, joints_x=[round(x, 3) for x in J if 24.74 < x < path[-2][0] - .5], glass="clear, frameless", rail=b["rail"], post=b["post"], note="measured joints every 2.577 m, brochure p5 has a slim post in the middle of each pane")
    add("kerb", "kerb", 0, b["kerb"], poly=ring(floor["kerb"]), note="white strip outside the glass where the balustrade steps back over the balcony slot")
    # floor
    for z in d["deck"]["zones"]:
        g = floor["deck"].intersection(box(z["x"][0], -5, z["x"][1], 60))
        for n, p in enumerate(sorted(pt._polys(g), key=lambda p: -p.area)):
            if p.area > .05:
                add(f"deck-{z['id']}" + (f"-{n + 1}" if n else ""), "deck", -.045, 0, poly=ring(p), holes=[[tuple(v) for v in h.coords[:-1]] for h in p.interiors], slab=z["size"], bond=z["bond"], joint=d["deck"]["texture"]["joint"], origin=z["origin"], finish=d["deck"]["mat"])
    for n, k in enumerate(d["deck"]["drain"]["paths"]):
        add(f"drain-{n + 1}", "drain", path=k, w=d["deck"]["drain"]["w"])
    # planters, pots, benches
    for k in d["built_in"]["planters"]:
        g = R.planter_shapes()[k["id"]]
        add(f"planter-{k['id']}", "planter", 0, k["h"], **({"c": k["c"], "r": k["r"]} if k["kind"] == "round" else {"poly": ring(g)}), finish=k["mat"], plants=k["plants"], light_line=bool(k.get("led", True)))
        if k.get("seat"):
            add(f"bench-{k['id']}", "bench", .41, .45, poly=seat(k), finish="wood_ipe", note="curved bench around the planter")
    for k in d["built_in"]["pots"]:
        add(f"pot-{k['id'][2:]}", "planter", 0, k["h"], c=k["c"], r=k["r"], finish=k["mat"])
    for k in d["built_in"]["benches"]:
        add(f"bench-{k['id']}", "bench", 0, k["h"], poly=rects(k["c"], *k["size"], k["rot"]), finish="wood_ipe")
    # trees: c, r = crown; trunk = where it stands
    soil = {k["id"]: (Polygon(ring(R.planter_shapes()[k["id"]])).centroid.coords[0], k["h"] - .05) for k in d["built_in"]["planters"]}
    soil.update({k["id"]: (k["c"], k["h"] - .05) for k in d["built_in"]["pots"]})
    for k in d["trees"]:
        p = k.get("p") or soil[k["in"]][0]
        o, z = d["own_trees"][k["species"]], soil[k["in"]][1]
        s = min((k["top"] - z) / o["h"], 1.2 * k["crown_d"] / o["d"]) if "low" not in k else 1
        add(f"tree-{k['id'].replace('t_', '')}", "blossom" if k["species"] == "blossom" else "tree", k.get("low") or z + o["low"] * s, k["top"], c=k.get("crown") or p, r=k["crown_d"] / 2, trunk=p, stands_in=("planter-" if k["in"] in R.planter_shapes() else "pot-") + k["in"].replace("p_", "", 1), species=k["species"],
            **({"note": "pink blossom tree, five stems, grows through the front edge of canopy B"} if k["species"] == "blossom" else {}))
    # string lights: a globe at every point of the path after its first one
    f = d["festoon"]
    for n, k in enumerate(f["poles"]):
        add(f"pole-{n + 1}", "pole", 0, k["h"], c=k["p"], r=.1, tube_r=.034, note="r = foot plate")
    for n, k in enumerate(f["strings"]):
        pts = [np.asarray(k["path"][0], float)]
        for a, b in zip(k["path"][:-1], k["path"][1:]):
            pts += list(G.catenary(a, b, k["sag"], f["spacing"]))[1:]
        add(f"festoon-{n + 1}", "festoon", min(p[2] for p in pts), max(p[2] for p in pts), path=[[round(float(v), 3) for v in p] for p in pts], anchors=k["path"], sag=k["sag"], globes=len(pts) - len(k["path"]) + 1, globe_r=f["bulb_r"], length=round(float(sum(np.linalg.norm(a - b) for a, b in zip(pts, pts[1:]))), 1))
    # technical zone behind the white screen: no picture shows it
    t, u = d["tech"], []
    add("tech-floor", "gravel", -.045, -.045, poly=ring(floor["tech"]), note="roof membrane, 45 mm below the deck")
    for n, k in enumerate(t["condensers"]):
        u += [(f"heat-pump-{n + 1}-{i + 1}", "tech", 0, 1.72, dict(poly=rects((k["p"][0] + i * k["pitch"], k["p"][1]), 1.24, .8))) for i in range(k["n"])]
    u += [(f"air-handling-{n + 1}", "tech", 0, k["size"][2], dict(poly=rects(k["p"], *k["size"][:2]))) for n, k in enumerate(t["ahu"])] + [(f"water-heater-{n + 1}", "tech", 0, k["size"][2], dict(poly=rects(k["p"], *k["size"][:2]))) for n, k in enumerate(t["heaters"])]
    u += [(f"tank-{n + 1}", "tech", 0, k["h"] + .1, dict(c=k["p"], r=k["r"])) for n, k in enumerate(t["tanks"])] + [(f"roof-fan-{n + 1}", "tech", 0, .69, dict(c=k[:2], r=k[2])) for n, k in enumerate(t["fans"])] + [(f"vent-{n + 1}", "tech", 0, k[2], dict(c=k[:2], r=.1)) for n, k in enumerate(t["vents"])]
    u += [(f"duct-{n + 1}", "duct", min(p[2] for p in k["path"]) - k["size"][1] / 2, max(p[2] for p in k["path"]) + k["size"][1] / 2, dict(path=k["path"], size=k["size"])) for n, k in enumerate(t["ducts"])] + [(f"cable-tray-{n + 1}", "tray", k["z"], k["z"] + .06, dict(path=k["path"], w=k["w"])) for n, k in enumerate(t["trays"])]
    v = t["pv"]
    m, a = v["module"], math.radians(v["tilt"])
    n = int((v["y"][1] - v["y"][0] + .02) / (m[1] + .02))
    u += [(f"pv-{i + 1}", "pv", v["low"], v["low"] + m[0] * math.sin(a), dict(poly=ring(box(x - m[0] * math.cos(a) / 2, v["y"][0], x + m[0] * math.cos(a) / 2, v["y"][0] + n * (m[1] + .02) - .02)), modules=n, tilt=v["tilt"], faces="SE")) for i, x in enumerate(v["x"])]
    u += [(f"walkway-{n + 1}", "walkway", 0, .03, dict(path=k, w=.6)) for n, k in enumerate(t["walkway"])] + [("roof-ladder", "ladder", 0, ROOF_H + 1.02, dict(line=[[t["ladder"]["p"][0] - .24, t["ladder"]["p"][1] + .22], [t["ladder"]["p"][0] + .24, t["ladder"]["p"][1] + .22]]))]
    for i, k, z0, z1, e in u:
        add(i, k, z0, z1, assumed=True, **e)
    return q


def seat(k):
    """ring-shaped bench around the round planter"""
    a0, a1 = (math.radians(v) for v in k["seat"])
    arc = lambda r, a, b: [(k["c"][0] + r * math.cos(t), k["c"][1] + r * math.sin(t)) for t in np.linspace(a, b, 25)]
    return arc(k["r"] + .46, a0, a1) + arc(k["r"] + .02, a1, a0)


# ------------------------------------------------------------------------------------------------------------------------- furniture
USE = [("bar", ("roof_bar",)), ("lounge", ("roof_sofa",)), ("dining", ("roof_dining_set", "cafe_table_sq", "cafe_table_round")), ("lounge", ("roof_table_low",))]


def groups(R):
    """hulls of the seat groups with their use: pieces that stand less than 0.9 m apart belong together"""
    S = [(i["id"], footprint(i, True)) for i in R.items if i["id"].startswith(("roof_", "cafe_", "bar_"))] + [("cafe_table_round", Point(c).buffer(.45, 6)) for c in R.tables]
    out = []
    for g in pt._polys(unary_union([p.buffer(.40, 4) for _, p in S])):
        m = [(i, p) for i, p in S if g.contains(p.centroid)]
        ids = [i for i, _ in m]
        use = next((u for u, k in USE if set(k) & set(ids)), None)
        if use:
            h = unary_union([p for _, p in m]).convex_hull.buffer(.15, join_style=2, mitre_limit=1.5)
            seats = sum({"roof_sofa": 2, "roof_dining_set": 6}.get(i, 1 if "chair" in i or "stool" in i else 0) for i in ids)
            out.append({"kind": use, "seats": seats, "poly": [(round(x, 2), round(y, 2)) for x, y in ring(h.simplify(.08))]})
    return sorted(out, key=lambda z: (z["kind"], z["poly"][0]))


# ------------------------------------------------------------------------------------------------------------------------- builder
def build():
    P6 = pt.load_level("L06")
    C = json.loads((DATA / "plan/common.json").read_text())
    R = Dry()
    R.shapes()
    by = {k: {e["id"]: e for e in P6[k]} for k in ("walls", "solids", "doors", "rooms")}
    W = [nd(by["walls"][i], office=None, h=WALL_H) for i in KEEP] + [{"id": i, "kind": k, "a": a, "b": b, "t": t, "office": None, "h": WALL_H, "assumed": True, **(e[0] if e else {})} for i, k, a, b, t, *e in WALLS]
    ph = {"L11-A-front", "L11-wc-S", "L11-wc-E", "L11-wc-N", "L11-B-W", "L11-B-SE", "L11-B-front-W", "L11-B-front-E", "L11-screen", "L11-screen-E", "L11-A-exit"}
    for w in W:                                                               # seen in the renders: not an assumption
        if w["id"] in ph:
            w.pop("assumed", None)
    b = R.d["balustrade"]
    c0, c1 = R.D.common["inner"][5], R.D.common["inner"][6]                   # SE glass line of the slab; the rail stands `se_off` inside the outer line
    o = np.array(R.D.common["outline"], float)
    k = int(np.argmax(o[:, 0]))
    u = unit(o[k + 1] - o[k])
    n = np.array([-u[1], u[0]])
    se = lambda y: (float((o[k] + n * b["se_off"])[0] + (y - (o[k] + n * b["se_off"])[1]) * u[0] / u[1]), y)
    y0 = b["front"][1][1]
    rail = [(15.621, b["screen_return"]["y"] + .002), (15.621, b["slot"][0][1]), tuple(b["front"][0]), (b["front"][0][0], y0), se(y0), se(c1[1] - .002)]
    W += [{"id": f"L11-rail-{i + 1}", "kind": "parapet", "a": p, "b": q, "t": .012, "office": None, "h": RAIL, "glass": True} for i, (p, q) in enumerate(zip(rail, rail[1:]))]
    W += [nd(by["walls"]["C-N"], h=N_TOP, note="slanted rear wall, white inside"), nd(by["walls"]["C-NE"], kind="parapet", h=NE_TOP), {"id": "L11-wing", "kind": "parapet", "a": (30.325, 27.536), "b": (30.325, 38.10), "t": .25, "office": None, "h": NE_TOP}]
    ccw = lambda p: [tuple(q) for q in p] if Polygon(p).exterior.is_ccw else [tuple(q) for q in p][::-1]
    S = [nd(by["solids"][i]) for i in KEEP_SOLIDS]
    holes = [h for h in C["slab"]["holes"] if any(Polygon(h).intersection(Polygon(q)).area > .3 * min(Polygon(h).area, Polygon(q).area) for q in [s["poly"] for s in P6["stairs"]] + [e["shaft"] for e in P6["elevators"]])]
    P = {"schema": P6["schema"], "level": "L11", "applies_to": ["L11"], "built_by": "pipeline/plan/derived_l11.py", "source": {"page": None, "kind": "derived: floors 6-10 (outline, cores, stairs, lifts), photogrammetry of the renders and roof_design.json (head houses, pergolas, planters, furniture), design (closed rooms, technical area)"},
         "z_datum": DECK, "outline": C["outline"], "inner": C["inner"], "corners": C["corners"], "slab": {"outer": C["slab"]["outer"], "holes": holes, "note": "openings of stairs and lifts; the five risers of the floors below end under the slab"},
         "walls": W, "solids": S, "doors": [], "facade": [nd(next(f for f in C["facade"] if f["id"] == i), top=GLASS_TOP) for i in ("SW_tower", "NW")], "stairs": [nd(s, note="arrive from floor 10; nothing leads further up") for s in P6["stairs"]], "elevators": [nd(e) for e in P6["elevators"]],
         "rooms": [], "fixtures": [], "symbols": [], "structures": [], "dims": []}
    P["doors"] = [nd(by["doors"][i], **e) for i, e in KEEP_DOORS.items()]
    for i, w, at, wd, side, e in DOORS:
        e = dict(e)
        note = e.pop("src_note", None)
        q = door(P, i, w, at, wd, side, **e)
        P["doors"].append({**q, **({"note": note} if note else {"assumed": True})})
    # floor areas.  The hollow of the tower screen counts as a shaft: nothing can stand there
    hollow = [("L11-tower-SW", [(.225, .225), (15.351, .225), (15.351, FACE), (FACE, FACE)]), ("L11-tower-NW", [(.225, .225), (FACE, FACE), (FACE, 27.273), (.225, 26.913)])]
    N = nets(P, [Polygon(p) for _, p in hollow], CUTS)
    pick = lambda s: next(g for g in N if g.contains(Point(s))).buffer(3e-4, join_style=2)
    entry = lambda i, k, nm, g, **e: {"id": i, "kind": k, "name_he": nm, "area_printed": None, "poly": pt.round_poly(g), "area_poly": round(Polygon(pt.round_poly(g)).area, 2), **e}
    for i, k, nm, s, e in ROOMS:
        P["rooms"].append(entry(i, k, nm, pick(s), **e))
    for i, en in KEEP_ROOMS.items():
        r = by["rooms"][i]
        g = pick(Polygon(r["poly"]).representative_point().coords[0])
        if g.symmetric_difference(Polygon(r["poly"])).area > .02:
            raise ValueError(f"room {i} is not the one of floors 6-10")
        P["rooms"].append(nd(r, area_printed=None, **({"name_en": en} if en else {})))
    P["rooms"] += [{"id": i, "kind": "shaft", "name_he": "חלל מסך המגדל", "area_printed": None, "poly": p, "area_poly": round(Polygon(p).area, 2), "note": "hollow between the curtain wall and the white inner wall of the tower screen"} for i, p in hollow]
    terrace = unary_union([Polygon(r["poly"]).buffer(.002, join_style=2) for r in P["rooms"] if r["kind"] == "terrace"])
    floor = {"deck": terrace, "tech": pick((30, 24)), "kerb": pick((20, 2.6))}
    # planters and pots: the navigation takes `solids` of the kind planter as things one can look over
    R.free = terrace
    R.build_planters()
    R.build_furniture()
    for q in R.d["built_in"]["planters"]:
        g = R.planter_shapes()[q["id"]]
        P["solids"].append({"id": f"L11-planter-{q['id']}", "kind": "planter", "h": q["h"], **({"c": q["c"], "r": q["r"]} if q["kind"] == "round" else {"poly": ccw(ring(g))})})
    P["solids"] += [{"id": f"L11-pot-{q['id'][2:]}", "kind": "planter", "h": q["h"], "c": q["c"], "r": q["r"]} for q in R.d["built_in"]["pots"]] + [{"id": f"L11-pole-{i + 1}", "kind": "pole", "h": q["h"], "c": q["p"], "r": .034} for i, q in enumerate(R.d["festoon"]["poles"])]
    P["solids"] += [{"id": f"L11-canopy-post-{i + 1}", "kind": "pole", "h": 3.5, "poly": ccw(rects(q["p"], q["size"], q["size"]))} for i, q in enumerate(R.d["canopies"]["posts"])]
    Y = [("bench", rects(q["c"], *q["size"], q["rot"]), q["h"]) for q in R.d["built_in"]["benches"]] + [("bench_round", seat(q), .45) for q in R.d["built_in"]["planters"] if q.get("seat")]
    w = R.d["bar_wings"]
    Y += [("bar_counter_wing", ring(box(x - w["w"] / 2, w["y"][0], x + w["w"] / 2, w["y"][1])), w["h"]) for x in w["x"]] + [("round_table_counter", ring(Point(c).buffer(.45, 6)), .736) for c in R.tables]
    room = lambda p: next((r["id"] for r in P["rooms"] if Polygon(r["poly"]).buffer(.05).contains(Polygon(p).representative_point())), None)
    P["symbols"] = [{"uid": f"roof.{nm}.{sum(1 for m in Y[:i + 1] if m[0] == nm)}", "name": nm, "room": room(p), "poly": ccw(p), "h": h} for i, (nm, p, h) in enumerate(Y)]
    P["structures"] = structures(R, P, floor)
    for s in P["structures"]:
        if s.get("poly"):
            s["poly"] = ccw(s["poly"])
        if s.get("holes") == []:
            s.pop("holes")
    P["notes"] = {
        "origin": "The brochure has no plan of this level. Outline, slab, cores, stairs and lifts are those of floors 6-10; head houses, pergolas, screens, planters, trees and furniture are measured in the renders (photogrammetry.json, roof_design.json); entries with assumed:true are design.",
        "heights": "z0, z1, h and z are metres above the finished deck; z_datum = height of the deck above the plaza",
        "deck": "rooms roof, roof_tower and roof_lane are one floor without steps; the lines between them are drawn, not built",
        "doors": "pass:false = stays shut for visitors; modelled:false = no opening in the 3-D model yet (closed rooms inside the head houses)",
        "furniture": "layouts/L11.json, keys roof, roof_tower and roof_lane; built-in benches, bar wings and round tables are in `symbols`, planters and pots in `solids` (kind planter), all of them with their finish in `structures`",
        "nav": "Obstacles: layouts/L11.json key _common holds all furniture, `solids` of the kind planter can be looked over"}
    parts = {r["id"]: Polygon(r["poly"]) for r in P["rooms"] if r["kind"] == "terrace"}
    at = lambda p: min(parts, key=lambda i: parts[i].distance(Point(p)))      # part of the deck on which something stands
    items, zones = sorted(R.items, key=lambda i: (i["id"], i["p"])), groups(R)
    L = {k: layout_entry([i for i in items if at(i["p"]) == k], zones=[z for z in zones if at(Polygon(z["poly"]).centroid.coords[0]) == k]) for k in parts}
    L["_common"] = merged(L)
    for q in roof_data.PROBLEMS:
        print("  roof_design:", q)
    return P, L


if __name__ == "__main__":
    P, L = build()
    save("L11", P, L)
    if "--check" in sys.argv:
        import derived_check
        sys.exit(derived_check.main(["L11"]))
