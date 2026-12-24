"""Finishes that only the roof garden uses; TABLE = the merged material table (to look up emission of shared ids)."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TABLE = json.loads((ROOT / "data/materials.json").read_text())


def mat(color, set=None, tile=1.0, rough=.6, metal=0.0, normal=1.0, spec=.5, emit=None, flags=(), **k):
    return {"set": set, "tile": tile, "color": color, "rough": rough, "roughTex": 1.0, "metal": metal, "normal": normal, "spec": spec, "coat": 0, "coatRough": .05, "sheen": 0, "emit": emit, "flags": list(flags), "slot": None, **k}


glow = lambda color, knits: {"color": color, "knits": knits, "channel": "facade"}
LEAVES = {                                                       # colour of the leaves, stored in the vertices by roof_trees.py: the surface shader multiplies foliage by its mean AND by its tint
    "leaf_roof_tree": "#728d3e",
    "petal_pink": "#efa3cf",                                                                # p4: bright pink, p5: more violet in the shade
}
MATERIALS = {
    "wood_cedar": mat("#cd9657", "wood_slats", 1.2, .56, grain=True),                        # p5: honey-coloured vertical timber of the pavilion
    "wood_reclaimed": mat("#c9b69a", "wood_ash", 1.2, .7, grain=True),                       # p5: pale, streaky horizontal boards of the lift block
    "bronze_fascia": mat("#68503d", "metal_coated", .6, .42, .5),                            # p5: dark brown bronze edge of the pergolas, golden only where the terrace lights it
    "louvre_brown": mat("#3a312c", "metal_coated", .6, .72, 0.0, spec=.3),                    # p5: matt brown-black ribs and blades between the light caps
    "roof_sheet": mat("#aab0b4", "metal_coated", .6, .42, .15),                              # p5: light ribbed roof fields
    "pot_dark": mat("#4a4b4c", "concrete_fair", 1.2, .75),                                   # p5: graphite pots
    "leaf_roof_tree": mat("#ffffff", rough=.55, spec=.45, flags=("foliage", "two_sided"), translucency=.55),          # leaves of the potted trees: white like the atlas plants, colour see LEAVES
    "petal_pink": mat("#ffffff", rough=.7, spec=.35, flags=("foliage", "two_sided"), translucency=.6),
    "slot_glow": mat("#fff0d8", None, 1.0, .5, emit=glow("#ffc98a", 0.9)),                   # p5: luminous vertical slots in the timber
    "bulb_festoon": mat("#ffe6b8", None, 1.0, .4, emit=glow("#ffbe6b", 1.8)),               # opal globe of 90 mm: 0.14 klm, a 1.5 W filament lamp
    "spot_warm": mat("#fff0d8", None, 1.0, .5, emit=glow("#ffcf8f", 30)),                    # lens of the up/down wall lamps, 0.57 klm each
}


def lin(c): return [v / 12.92 if v <= .04045 else ((v + .055) / 1.055) ** 2.4 for v in (int(c[i:i + 2], 16) / 255 for i in (1, 3, 5))]


SET_MEAN = {}                                                   # linear mean colour of a texture set = declared average / tint of any material that uses it
for m in TABLE.values():
    if isinstance(m, dict) and m.get("set") and m.get("avg"): SET_MEAN.setdefault(m["set"], [a / max(1e-4, t) for a, t in zip(m["avg"], lin(m["color"]))])
for m in MATERIALS.values(): m["avg"] = [round(min(1.0, a * b), 4) for a, b in zip(lin(m["color"]), SET_MEAN.get(m["set"], (1, 1, 1)))]
