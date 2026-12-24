"""Material tints of the civic plots -> data/materials.d/site_near_civic.json (base texture sets come from the library)"""
import json
from build_near_civic_lib import ROOT


def m(set_, tile, color, rough, metal=0, spec=.5, coat=0, coatRough=.05, emit=None, flags=(), sheen=0, normal=1, **k):
    return {"set": set_, "tile": tile, "color": color, "rough": rough, "roughTex": 1.0, "metal": metal, "normal": normal, "spec": spec, "coat": coat, "coatRough": coatRough, "sheen": sheen, "emit": emit, "flags": list(flags), "slot": None, **k}


street = lambda c, k: {"color": c, "knits": k, "channel": "street"}
M = {
    "civ_stone": m("stone_beige", 1.6, "#ebe0ca", .74, flags=["stochastic"], macro=.12, macroRough=.15, detail=True, grain=True),
    "civ_stone_white": m("stone_beige", 1.6, "#f2eee3", .72, flags=["stochastic"], macro=.08, macroRough=.15, detail=True, grain=True),
    "civ_coping": m("grc_smooth", 2.0, "#f0ece2", .7),
    "civ_plaster_grey": m("stucco", 2.0, "#c9c7c1", .9),
    "civ_plaster_wall": m("stucco", 2.0, "#cfc3b0", .92),
    "civ_plaster_white": m("stucco", 2.0, "#f3f1ec", .9),
    "civ_membrane_grey": m("roof_membrane", 4.0, "#b9bfc6", .8),
    "civ_membrane_white": m("roof_membrane", 4.0, "#f1efea", .78),
    "civ_sheet_red": m("corrugated", 1.0, "#cf4636", .5, metal=.1),
    "civ_sheet_beige": m("corrugated", 1.0, "#cfc6b4", .55, metal=.1),
    "civ_band": m("corrugated", .5, "#b7b6b6", .42, metal=.35),
    "civ_sign_blue": m("metal_coated", .6, "#8ea2c8", .45),
    "civ_membrane_light": m("roof_membrane", 4.0, "#dcdbd6", .8),
    "civ_red_sheet": m("metal_coated", .6, "#d95f4d", .55, metal=.05),
    "civ_sheet_plain": m("metal_coated", .6, "#b9b4a8", .55, metal=.05),
    "civ_white": m("microtex", .26, "#eeeeea", .42),
    "civ_red": m("microtex", .26, "#b3261e", .4),
    "civ_red_tarp": m("canvas", .32, "#c02c33", .8, spec=.45, sheen=.15),
    "civ_gate_red": m("metal_coated", .6, "#ad2a22", .4),
    "civ_blue_door": m("metal_coated", .6, "#8fb0cc", .45),
    "civ_blue": m("microtex", .26, "#2f6fa8", .42),
    "civ_navy": m("microtex", .26, "#1d3358", .36),
    "civ_letters": m("metal_coated", .6, "#2f3a5c", .45),
    "civ_letters_red": m("metal_coated", .6, "#8e1f1a", .45),
    "civ_letters_white": m("metal_coated", .6, "#f4f4f2", .45),
    "civ_orange": m("metal_coated", .6, "#d9762a", .45),
    "civ_flag_white": m("canvas", .32, "#f4f4f2", .85, sheen=.2, flags=["two_sided"]),
    "civ_flag_blue": m("canvas", .32, "#1f4fa8", .85, sheen=.2, flags=["two_sided"]),
    "civ_flag_orange": m("canvas", .32, "#d8562a", .85, sheen=.2, flags=["two_sided"]),
    "civ_net": m("canvas", .32, "#3d5a4c", .95, spec=.3, sheen=.3, flags=["two_sided"]),
    "civ_tarp_green": m("canvas", .32, "#1f5a44", .7, spec=.5, sheen=.1),
    "civ_graphite": m("metal_coated", 1.1, "#747376", .46, metal=.2, normal=.5, flags=["stochastic"], macro=.07, macroRough=.12),
    "civ_graphite_joint": m(None, 1.0, "#525356", .8),
    "civ_perf": m("metal_coated", .6, "#bfc2c3", .45, metal=.35),
    "civ_mullion": m("metal_coated", .6, "#a9adb1", .38, metal=.45),
    "civ_glass_a": m(None, 1.0, "#141d28", .03, spec=1, coat=1, coatRough=.03),
    "civ_glass_b": m(None, 1.0, "#222c33", .03, spec=1, coat=1, coatRough=.03),
    "civ_glass_navy": m(None, 1.0, "#0e1722", .03, spec=1, coat=1, coatRough=.03),
    "civ_glass_navy_b": m(None, 1.0, "#17212e", .03, spec=1, coat=1, coatRough=.03),
    "civ_glass_green": m(None, 1.0, "#11261f", .03, spec=1, coat=1, coatRough=.03),
    "civ_lit_warm": m(None, 1.0, "#2b2a28", .1, spec=1, coat=1, emit=street("#ffc98a", .30)),
    "civ_lit_white": m(None, 1.0, "#262b2f", .1, spec=1, coat=1, emit=street("#ffeccf", .24)),
    "civ_lit_dim": m(None, 1.0, "#23262a", .1, spec=1, coat=1, emit=street("#ffd8a6", .07)),
    "civ_blind": m("microtex", .26, "#cfcdc6", .6),
    "civ_coil": m("microtex", .26, "#7f8785", .7),
    "civ_picket": m("metal_coated", .6, "#aeb3b3", .45, metal=.35, flags=["two_sided"]),
    "civ_rail_dark": m("metal_coated", .6, "#2b2e33", .45, metal=.2, flags=["two_sided"]),
    "civ_floor_green": m("concrete_light", 3.0, "#4e6d5c", .5),
    "civ_floor_red": m("concrete_light", 3.0, "#b8463a", .55),
    "civ_door_grey": m("metal_coated", .6, "#5b6672", .45),
    "civ_basalt": m("granite_flamed", 1.2, "#74777d", .85, detail=True, grain=True),
    "civ_bin": m("microtex", .26, "#d8b23a", .5),
    "civ_boulder": m("stone_beige", 1.6, "#dcd2c0", .92, normal=1.6, flags=["stochastic"], macro=.35, macroRough=.2, detail=True, grain=True),
}


def build(): (ROOT / "data/materials.d/site_near_civic.json").write_text(json.dumps(M, indent=1)); print(len(M), "materials")


if __name__ == "__main__": build()
