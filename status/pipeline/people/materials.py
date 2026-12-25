"""Writes data/materials.d/people.json: clothes on the existing woven sets with eight colours each (instance variant & 7), skin, hair and small parts from atlas_people. The skins of the atlas reflect .45 to .5 of the light, measured fair skin .36 to .42: the colour of the row takes the difference. Blue cloth apart from the scrubs: blue at most twice red in linear light, like indigo; the display transform adds the rest."""
import json
from kit import ROOT
hexs = lambda s: ["#" + c for c in s.split()]
cloth = lambda set_, tile, normal, cols, rough=.9, sheen=.25, spec=.3: {"set": set_, "tile": tile, "color": "#" + cols.split()[0], "rough": rough, "roughTex": 1, "metal": 0, "normal": normal, "spec": spec, "coat": 0, "coatRough": .05, "sheen": sheen, "emit": None, "flags": [], "slot": None, "macro": 0, "macroRough": 0, "detail": False, "grain": False, "variants": hexs(cols)}
part = lambda rough, tr, at, spec=.5: {"set": None, "atlas": "atlas_people", "tile": 1, "color": "#ffffff", "rough": rough, "roughTex": 1, "metal": 0, "normal": .8, "spec": spec, "coat": 0, "coatRough": .05, "sheen": 0, "emit": None, "flags": ["foliage", "two_sided", "skin"], "alphaTest": at, "translucency": tr, "slot": None}
M = {"_doc": "People. Clothes: solid rows on woven sets, `variants` = colour of an instance (variant & 7); the same number colours top and trousers, so the columns of the lists belong together. people_far = closed hull of the last level (vertex colours).",
     "people_skin": part(.56, .15, 0, .42) | {"color": "#e4e4e4", "avg": [.42, .27, .20]}, "people_hair": part(.62, 0, .45, .45) | {"avg": [.434, .434, .434]}, "people_acc": part(.50, 0, 0, .5) | {"avg": [.35, .34, .33]},  # avg: mean of the atlas, shown until it has arrived
     #                                             0      1      2      3      4      5      6      7
     "people_top_shirt": cloth("canvas", .085, .45, "c4d4e4 f4f2ee e9d5d0 4c566a 8fa3b8 f4f2ee d5dbe0 b9c4ae", .86, .10),
     "people_top_blouse": cloth("canvas", .095, .40, "eadfce d9b5a4 f4f1ea 7b4b45 a9bfce 2c323e 8b9d8f b99a68", .80, .15),
     "people_top_knit": cloth("fabric_melange", .13, .60, "66757e ece8e0 394251 a3a59f 78866a 9b6450 2a2d32 d2bf9f", .93, .35),
     "people_top_scrub": cloth("canvas", .10, .45, "3f7096 4d8f83 3f7096 4d8f83 34507a 7fb0bd 6d6f96 4d8f83", .88, .10),
     "people_layer": cloth("fabric_hopsack", .11, .55, "49515f 8b8983 353c4c c0b196 5c5046 6f7a86 3c3f42 9a8d7a", .93, .30),
     "people_dress": cloth("canvas", .10, .40, "3b4554 744a45 e9e0d0 4d6153 c08c62 2b2d33 a9b7c4 7a4a5c", .82, .15),
     "people_bottom_chino": cloth("fabric_hopsack", .075, .45, "4a5468 cfbd99 6a6d72 a08d70 393d45 e0d3b8 5a6656 857f77", .92, .15),
     "people_bottom_denim": cloth("fabric_hopsack", .065, .60, "4d586b 66758d 353d4b 87a0b9 2b3037 566378 9fb2c6 414b5b", .92, .10),
     "people_apron": cloth("canvas", .11, .55, "3b4038 3b4038 5a4636 3b4038 3b4038 5a4636 3b4038 3b4038", .92, .05),
     "people_leather": {"set": "leather", "tile": .22, "color": "#ffffff", "rough": .50, "roughTex": 1, "metal": 0, "normal": .7, "spec": .5, "coat": 0, "coatRough": .05, "sheen": 0, "emit": None, "flags": [], "slot": None, "macro": 0, "macroRough": 0, "detail": False, "grain": False},
     "people_far": {"set": None, "tile": 1, "color": "#ffffff", "rough": .72, "roughTex": 0, "metal": 0, "normal": 0, "spec": .35, "coat": 0, "coatRough": .05, "sheen": 0, "emit": None, "flags": [], "slot": None, "macro": 0, "macroRough": 0, "detail": False, "grain": False}}
if __name__ == "__main__":
    f = ROOT / "data/materials.d/people.json"; f.write_text("{\n" + ",\n".join(f"  {json.dumps(k)}: {json.dumps(v, separators=(', ', ': '))}" for k, v in M.items()) + "\n}\n"); print(f, len(M) - 1, "rows")
