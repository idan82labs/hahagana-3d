#!/usr/bin/env python3
"""Plants and seats on the balconies of floors 2 to 10, a different set on every floor. The plans show the balconies empty; the brochure picture from
the air has a light grey pot with a loose shrub at both ends of each street balcony, the seats between them are our own addition.
interior.py appends items(level) to data/instances/bld_Lxx.json; run alone, this file renews only these entries there.
Rules, checked on every run: nothing in front of a balcony door or in the way of its leaf, 0.9 m free to walk from door to door, no overlaps."""
import itertools, json, random, sys
from pathlib import Path
from shapely import affinity
from shapely.geometry import Polygon, box

ROOT = Path(__file__).resolve().parents[2]; Z = -.015                                           # paving lies 15 mm below the floor inside
CAT = json.loads((ROOT / "data/furniture.json").read_text())
STREET = Polygon([(15.6, .13), (23.5, .13), (23.5, 2.18), (15.6, 2.18)]); WING = Polygon([(30.47, 27.6), (32.5, 27.6), (32.5, 38.75), (30.47, 38.0)])   # inside railing and walls
FREE = [box(15.7, .85, 16.95, 2.2), box(16.12, .1, 16.95, 2.2), box(19.6, .1, 21.05, 2.2), box(30.4, 28.4, 31.75, 30.0)]        # in front of the doors, with the leaf that opens outwards
WAY = box(16.9, 1.28, 19.7, 2.2)                                                                # from door to door, along the building
seat = lambda x, y, r: ("roof_rope_chair", x, y, r); T = "side_table_round"
A = {  # railing side of the street balcony between the two doors
    "talk": [seat(17.56, .72, 262), (T, 18.31, .6, 0), seat(19.06, .72, 98)], "cafe": [("cafe_table_sq", 18.3, .72, 0), ("cafe_chair", 17.68, .72, 270), ("cafe_chair", 18.92, .72, 90)],
    "": []}
pot = lambda x, y, r, s=.27: ("balcony_pot", x, y, r, s)                                          # with a small olive (s above .21: .9 to 1 m high) or a fig (below) in it, see items()
B = {  # both ends: left in the corner beside the leaf of the door, right at the end wall
    "pots": [pot(15.86, .42, 20, .23), pot(23.08, .56, 140, .2)], "pots+": [pot(15.86, .42, 200, .24), pot(23.08, .54, 60, .28), pot(23.12, 1.7, 250, .17)], "trough": [pot(15.86, .42, 110, .225), pot(23.08, .56, 300, .29), ("plant_trough", 21.86, .47, 0)]}
C = {  # balcony of the wing, along the glass or the railing
    "talk": [seat(30.98, 32.9, 278), (T, 30.9, 33.7, 0), seat(30.98, 34.5, 262), ("plant_trough", 32.18, 36.6, 90)], "sofa": [("roof_sofa", 30.95, 34.2, 270), (T, 30.85, 35.6, 0), pot(31.02, 37.0, 45, .19)],
    "cafe": [("cafe_table_wood", 32.05, 33.6, 90), ("cafe_chair", 32.05, 32.58, 0), ("cafe_chair", 32.05, 34.62, 180), pot(31.2, 36.9, 210, .29)], "green": [("plant_trough", 32.18, 32.4, 90), ("plant_trough", 32.18, 36.3, 270), pot(31.02, 37.2, 10, .28)]}
SETS = {"L02": ("talk", "trough", "talk"), "L03": ("", "pots", "green"), "L04": ("cafe", "pots", "sofa"), "L05": ("", "pots+", "cafe"), "L06": ("talk", "pots", "green"),
        "L07": ("", "pots", "talk"), "L08": ("cafe", "pots+", "green"), "L09": ("talk", "pots", "sofa"), "L10": ("", "pots+", "cafe")}


def items(level):
    if level not in SETS: return []
    a, b, c = SETS[level]; rnd = random.Random(level); out = []
    for id, x, y, r, *s in A[a] + B[b] + C[c]:
        live = id.startswith("plant") or bool(s); loose = "chair" in id; it = {"id": id, "p": [round(x + rnd.uniform(-.03, .03), 3), round(y + rnd.uniform(-.02, .02), 3)], "z": Z, "rot": round((r + rnd.uniform(-1, 1) * (12 if live and id != "plant_trough" else 7 if loose else 1)) % 360, 1), "office": 0, "part": "furniture", "ref": "balcony"}
        if s:                                                                                   # the shrub stands in the soil of the pot, leaning a little out of its middle
            out.append({**it, "rot": round((r + 31) % 90 / 9 - 5, 1)}); k = round(s[0] * rnd.uniform(.95, 1.05), 3); it = {**it, "id": "balcony_shrub" if s[0] > .21 else "balcony_shrub2", "z": round(Z + .8 - (.8 if s[0] > .21 else 1.45) * k, 3), "s": k}  # the trunk is in the pot, the crown begins at its rim
        elif live and id != "plant_trough": it["s"] = round(rnd.uniform(.9, 1.04), 3)
        out.append(it)
    return out


def shape(i):
    w, d = CAT[i["id"]]["size"][:2]; s = i.get("s", 1); return affinity.translate(affinity.rotate(box(-w * s / 2, -d * s / 2, w * s / 2, d * s / 2), i["rot"], (0, 0)), *i["p"])


def check(level):
    bad = []; L = [(i, shape(i)) for i in items(level)]
    for i, p in L:
        leafy = (i["id"].startswith("plant") or i["id"].startswith("balcony_shrub")) and i["id"] != "plant_trough"; q = p.buffer(-.27 if "shrub" in i["id"] else -.12) if leafy else p; home = STREET if i["p"][0] < 25 else WING                    # leaves may bend at a wall, pots may not
        if q.difference(home).area > .001: bad.append(f"{level} {i['id']} {i['p']} stands out of the balcony by {q.difference(home).area:.3f} m2")
        if WAY.intersection(p.buffer(-.25) if leafy else p).area > .002: bad.append(f"{level} {i['id']} {i['p']} narrows the way between the doors")
        bad += [f"{level} {i['id']} {i['p']} in front of a door" for f in FREE if f.intersection(q).area > .002]
    bad += [f"{level} {a['id']} and {b['id']} overlap by {p.intersection(q).area:.3f} m2" for (a, p), (b, q) in itertools.combinations(L, 2) if a["p"] != b["p"] and p.buffer(-.05 if a["id"].startswith("plant") else 0).intersection(q.buffer(-.05 if b["id"].startswith("plant") else 0)).area > .004]
    return bad


def main():
    bad = [b for l in SETS for b in check(l)]; print("\n".join(bad) or "all sets fit")
    if bad: return 1
    for l in SETS:
        f = ROOT / f"data/instances/bld_{l}.json"; d = json.loads(f.read_text()); keep = [i for i in d["items"] if i.get("ref") != "balcony"]; new = items(l); head = {k: v for k, v in d.items() if k != "items"}
        rows = ",\n".join(json.dumps(i, separators=(",", ":"), ensure_ascii=False) for i in keep + new); t = f.with_suffix(".tmp"); t.write_text(json.dumps(head, ensure_ascii=False)[:-1] + f', "items": [\n{rows}\n]}}\n'); t.replace(f); print(l, len(keep), "+", len(new))
    return 0


if __name__ == "__main__": sys.exit(main())
