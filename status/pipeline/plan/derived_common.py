"""derived_common - tools shared by derived_l00.py (ground floor) and derived_l11.py (roof), the two levels without a brochure plan.

Builders for doors, wall-hung pieces and seat groups, the catalogue, footprints, and the writer of the layout files.  Conventions are those of
CONTRACT 3.1 / 3.3: metres in frame B, rot = degrees CCW from +x, the front of an object faces +y at rot 0."""
import json
import math
import sys
from pathlib import Path

import numpy as np
from shapely.geometry import LineString, Point, Polygon, box
from shapely.ops import unary_union

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import plantools as pt  # noqa: E402

DATA = pt.DATA
LEVELS = json.loads((DATA / "levels.json").read_text())
CAT = json.loads((DATA / "furniture.json").read_text())
ROT = {"N": 0., "W": 90., "S": 180., "E": 270.}                          # rot of an object whose front looks N (+y), W, S, E
VEC = {"N": (0., 1.), "W": (-1., 0.), "S": (0., -1.), "E": (1., 0.)}


def unit(v):
    v = np.asarray(v, float)
    return v / np.hypot(*v)


def turn(p, rot):
    """local offset (x, y) of an object -> offset in plan"""
    a = math.radians(rot)
    return np.array([p[0] * math.cos(a) - p[1] * math.sin(a), p[0] * math.sin(a) + p[1] * math.cos(a)])


def look(p, q):
    """rot of an object at p whose front looks at q"""
    d = np.asarray(q, float) - np.asarray(p, float)
    return round(math.degrees(math.atan2(-d[0], d[1])) % 360, 1)


def size(it):
    """width and depth of an item as placed"""
    w, d = (CAT[it["id"]]["size"] + [0, 0])[:2]
    if it.get("wd"):
        w, d = it["wd"]
    return w * it.get("s", 1.), d * it.get("s", 1.)


POT = dict(lobby_olive=.374, lobby_planter_round=.255, plant_ficus=.19, plant_palm=.21, parasol_white=.309, parasol_coral=.455)      # radius of what stands on the floor below a wide crown (measured in the models)


def footprint(it, pot=False):
    """polygon of an item in plan; models that are not centred on their origin use the measured bounding box.  pot = only what stands on the floor"""
    c = CAT[it["id"]]
    s = it.get("s", 1.)
    if pot and it["id"] in POT:
        return Point(it["p"]).buffer(POT[it["id"]] * s, 16)
    b = c.get("bbox")
    if b:
        x0, y0, x1, y1 = b[0][0] * s, b[0][1] * s, b[1][0] * s, b[1][1] * s
    else:
        w, d = c["size"][:2]
        x0, y0, x1, y1 = -w * s / 2, -d * s / 2, w * s / 2, d * s / 2
    if it.get("wd"):                                                    # stretched models grow symmetrically
        w, d = it["wd"]
        kx, ky = w / (x1 - x0), d / (y1 - y0)
        x0, x1, y0, y1 = x0 * kx, x1 * kx, y0 * ky, y1 * ky
    q = np.array([(x0, y0), (x1, y0), (x1, y1), (x0, y1)])
    if round_item(it["id"]):
        r = min(x1 - x0, y1 - y0) / 2
        o = turn(((x0 + x1) / 2, (y0 + y1) / 2), it.get("rot", 0)) + it["p"]
        return Point(o).buffer(r, 16)
    return Polygon([turn(p, it.get("rot", 0)) + it["p"] for p in q])


ROUND = ("table_round", "side_table_round", "lobby_table_l", "lobby_table_s", "lobby_side", "lobby_planter_round", "lobby_olive", "plant_ficus", "plant_monstera",
         "plant_palm", "plant_snake", "plant_pothos", "pouf", "bar_stool", "floor_lamp", "rug_round", "roof_table_low", "parasol", "bollard", "lamp_", "waste_bin", "coat_stand")


def round_item(id):
    return id.startswith(ROUND) and not id.startswith(("lamp_track", "lamp_linear", "lamp_panel"))


# ------------------------------------------------------------------------------------------------------------------------- doors
INSET = .035                                                            # hinge and strike side of the frame


def door(P, id, wall, at, w, side, kind="single", hinge="lo", h=None, **more):
    """door entry.  at = position along the wall: x for walls that run along x, y otherwise, or a point; side = N/S/E/W to which it opens;
    hinge = "lo" | "hi" end along the wall or "both" (two leaves)"""
    W = next(q for q in P["walls"] if q["id"] == wall)
    a, b = np.array(W["a"], float), np.array(W["b"], float)
    u = unit(b - a)
    if u[np.argmax(np.abs(u))] < 0:
        u = -u
    k = int(abs(u[1]) > abs(u[0]))
    c = a + u * ((at - a[k]) / u[k]) if np.isscalar(at) else a + u * ((np.array(at, float) - a) @ u)
    n = np.array([-u[1], u[0]])
    n = n * (1 if n @ VEC[side] > 0 else -1)
    h = h or {"single": 2.12, "double": 2.3, "glass": 2.35, "wc": 2.12, "elevator": 2.3, "shelter": 2.05}[kind]
    d = {"id": id, "kind": kind, "wall": wall, "c": c, "w": w, "h": h}
    f = n * W["t"] / 2
    if kind == "elevator":
        d.update(hinge=None, open_to=None)
    elif hinge == "both":
        r = w / 2 - INSET
        p, q = c - u * r + f, c + u * r + f
        d.update(hinge=p, open_to=p + n * r, hinge2=q, open_to2=q + n * r)
    else:
        p = c + u * (w / 2 - INSET) * (1 if hinge == "hi" else -1) + f
        d.update(hinge=p, open_to=p + n * (w - 2 * INSET))
    return {**d, **more}


def lift_door(line, wall, lift, w=1.5, h=2.3):
    """door entry of a lift from its `door` line"""
    p = (np.array(line[0], float) + line[1]) / 2
    return {"id": f"d-{lift}", "kind": "elevator", "wall": wall, "c": p, "w": w, "h": h, "hinge": None, "open_to": None, "lift": lift}


# ------------------------------------------------------------------------------------------------------------------------- items
def item(id, x, y, rot=0., **k):
    if id not in CAT:
        raise KeyError(f"{id} is not in data/furniture.json")
    return {"id": id, "p": [float(x), float(y)], "rot": float(ROT.get(rot, rot)) % 360, **k}


def back_of(id):
    """distance from the origin to the back plane of a piece (its -y side)"""
    c = CAT[id]
    return -c["bbox"][0][1] if c.get("bbox") else c["size"][1] / 2


def against(id, face, at, side, gap=.0, **k):
    """a piece with its back at a straight wall face.  side = direction the front looks to; face = x or y of the wall face, at = the other coordinate"""
    d = back_of(id) * k.get("s", 1.) + gap
    v = VEC[side]
    p = (at, face + v[1] * d) if v[1] else (face + v[0] * d, at)
    return item(id, *p, side, **k)


SEATS = {"wood": ("cafe_table_wood", "cafe_chair", [(-.36, .58, 180), (.36, .58, 180), (-.36, -.58, 0), (.36, -.58, 0)]),
         "sq": ("cafe_table_sq", "cafe_chair", [(.60, 0, 90), (-.60, 0, 270)]),
         "sq4": ("cafe_table_sq", "cafe_chair", [(.60, 0, 90), (-.60, 0, 270), (0, .60, 180), (0, -.60, 0)]),
         "round": ("table_round_120", "chair_visitor", [(.80, 0, 90), (-.80, 0, 270), (0, .80, 180), (0, -.80, 0)]),
         "round150": ("table_round_150", "chair_visitor", [(.95 * math.cos(math.radians(a)), .95 * math.sin(math.radians(a)), a + 90) for a in (18, 90, 162, 234, 306)]),
         "high": ("table_high", "bar_stool", [(x, y, r) for x in (-.78, 0, .78) for y, r in ((.62, 180), (-.62, 0))])}


def group(kind, x, y, rot=0., drop=(), jitter=None):
    """a table with its seats; drop = numbers of seats to leave out"""
    t, c, S = SEATS[kind]
    out = [item(t, x, y, rot)]
    for i, (a, b, r) in enumerate(S):
        if i not in drop:
            p = turn((a, b), rot) + (x, y)
            out.append(item(c, *p, rot + r + (jitter.uniform(-7, 7) if jitter else 0)))
    return out


def meeting(id, x, y, rot, n, ends=(0, 0), chair="chair_meeting", d=None):
    """long table with n chairs per long side and chairs at its ends (local -x, +x)"""
    w, q = CAT[id]["size"][:2]
    out = [item(id, x, y, rot)]
    d = d or q / 2 + .20
    P = [((i + .5) / n * w - w / 2, s * d, 180 if s > 0 else 0) for i in range(n) for s in (1, -1)]
    P += [(-(w / 2 + .22), 0, 270)] * ends[0] + [(w / 2 + .22, 0, 90)] * ends[1]
    return out + [item(chair, *(turn((a, b), rot) + (x, y)), rot + r) for a, b, r in P]


def shift(items, dx, dy):
    return [{**i, "p": [i["p"][0] + dx, i["p"][1] + dy]} for i in items]


# ------------------------------------------------------------------------------------------------------------------------- files
def layout_entry(items, walls=(), doors=(), zones=()):
    return {"plan": {"walls": list(walls), "doors": list(doors), "items": list(items), "zones": list(zones)}}


def merged(L):
    """everything of all rooms in one list: the navigation reads the obstacles of ground floor and roof from the key `_common`"""
    q = [v["plan"] for k, v in L.items() if not k.startswith("_") and v.get("plan")]
    return {k: [e for p in q for e in p.get(k, [])] for k in ("walls", "doors", "items")}


def save(level, P, L, gaps=None):
    pt.save_plan(DATA / f"plan/{level}.json", P)
    pt.save_plan(DATA / f"layouts/{level}.json", L)
    print(f"{level}: {len(P['walls'])} walls, {len(P['doors'])} doors, {len(P['rooms'])} rooms, {sum(len(v['plan']['items']) for k, v in L.items() if 'plan' in v)} items")


__all__ = ["np", "math", "json", "sys", "Path", "pt", "DATA", "LEVELS", "CAT", "ROT", "VEC", "LineString", "Point", "Polygon", "box", "unary_union", "unit", "turn", "look", "size", "footprint",
           "round_item", "door", "lift_door", "item", "against", "back_of", "group", "meeting", "shift", "layout_entry", "merged", "save"]
