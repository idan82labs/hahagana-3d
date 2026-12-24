"""Finishes that only the roof garden uses; TABLE = the merged material table (to look up emission of shared ids)."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TABLE = json.loads((ROOT / "data/materials.json").read_text())


def mat(color, set=None, tile=1.0, rough=.6, metal=0.0, normal=1.0, spec=.5, emit=None, flags=(), **k):
    return {"set": set, "tile": tile, "color": color, "rough": rough, "roughTex": 1.0, "metal": metal, "normal": normal, "spec": spec, "coat": 0, "coatRough": .05, "sheen": 0, "emit": emit, "flags": list(flags), "slot": None, **k}


glow = lambda color, knits: {"color": color, "knits": knits, "channel": "facade"}
MATERIALS = {
    "wood_cedar": mat("#e2a165", "wood_slats", 1.2, .56, grain=True),                        # p5: honey-coloured vertical timber of the pavilion
    "wood_reclaimed": mat("#c9b69a", "wood_ash", 1.2, .7, grain=True),                       # p5: pale, streaky horizontal boards of the lift block
    "bronze_fascia": mat("#7a5230", "metal_coated", .6, .4, .6),                             # p5: warm bronze edge of the pergolas
    "roof_sheet": mat("#c3c8cc", "metal_coated", .6, .42, .15),                              # p5: light ribbed roof fields
    "pot_dark": mat("#4a4b4c", "concrete_fair", 1.2, .75),                                   # p5: graphite pots
    "leaf_roof_tree": mat("#728d3e", rough=.55, spec=.45, flags=("foliage", "two_sided"), translucency=.55),          # leaves of the potted trees
    "petal_pink": mat("#efa3cf", rough=.7, spec=.35, flags=("foliage", "two_sided"), translucency=.6),                  # p4: bright pink, p5: more violet in the shade
    "slot_glow": mat("#fff0d8", None, 1.0, .5, emit=glow("#ffc98a", 2.2)),                   # p5: luminous vertical slots in the timber
    "spot_warm": mat("#fff0d8", None, 1.0, .5, emit=glow("#ffcf8f", 30)),                    # lens of the up/down wall lamps, 0.5 klm each
}
