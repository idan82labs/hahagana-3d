#!/usr/bin/env python3
"""Interior material table -> data/materials.d/textures_int.json, data/palettes.json, data/credits/textures_int.json.
Neutral sets carry only modulation, the target colour comes from `color` = target / mean (linear). avg = mean * color.
usage: materials.py [--check] [--all | id ...]   (needs sets.json written by make.py)
The rows in data/ are often tuned by hand. So a plain run only adds rows that are missing there and names those that differ from the table below; a row that exists is written again only when it is named, or all of them with --all.
--check writes nothing and ends with 1 when something differs."""
import json, sys
from pathlib import Path
import numpy as np
sys.path.insert(0, str(Path(__file__).resolve().parent)); from texkit import HERE, ROOT, hexlin, linhex
S = json.loads((HERE / "sets.json").read_text())

# Renderer hints per set (src/render/materials.js): macro = broad colour drift + luminance of a 5.8 x larger copy, macroRough = broad gloss drift, detail = the normal map again at 6.3 x for close-ups
# (only where the pattern has no direction and no joints), grain = never rotate it, stochastic = hex tiling (only without joints), parallax = metres between arh.b 0 and 1.
HINT = {
    "concrete_polished": dict(macro=.24, macroRough=.28, detail=True, stochastic=True), "stone_beige": dict(macro=.15, macroRough=.20, detail=True, stochastic=True, grain=True), "terrazzo": dict(macro=.10, macroRough=.15, stochastic=True),
    "vinyl_light": dict(macro=.08, macroRough=.15, stochastic=True), "travertine": dict(macro=.05, macroRough=.12, detail=True), "stone_beige_slabs": dict(macro=.04, macroRough=.15), "marble_white": dict(macro=.04, macroRough=.08), "porcelain_corridor": dict(macro=.04, macroRough=.15),
    "tile_wc_wall": dict(macro=.02, macroRough=.05), "tile_wc_floor": dict(macro=.04, macroRough=.10), "wood_oak_floor": dict(macro=.05, macroRough=.08, grain=True), "wood_walnut_floor": dict(macro=.05, macroRough=.08, grain=True),
    **{k: dict(macro=.05, macroRough=.03, grain=True) for k in ("wood_oak", "wood_walnut", "wood_ash", "door_wood", "wood_slats")}, "wood_slats_panel": dict(macro=0, macroRough=0, grain=True, parallax=.018),
    "carpet_loop": dict(macro=.08, macroRough=0), "rug_beige": dict(macro=.05, macroRough=0), "paint_roller": dict(macro=.07, macroRough=.03, detail=True), "ceiling_acoustic": dict(macro=.03, macroRough=0), "ceiling_woodwool": dict(macro=.05, macroRough=0, parallax=.009),
    "ceiling_slab": dict(macro=.20, macroRough=.15), "felt": dict(macro=.06, macroRough=0, detail=True), "cork": dict(macro=.06, macroRough=0), "metal_brushed": dict(macro=0, macroRough=.06, grain=True),
}
T = {}
def add(id, set, target=None, rough=None, *, tile=None, rt=1.0, nrm=1.0, metal=0, spec=.5, coat=0, cr=.05, sheen=0, flags=(), slot=None, emit=None, **x): T[id] = dict(set=set, target=target, rough=rough, tile=tile, rt=rt, nrm=nrm, metal=metal, spec=spec, coat=coat, cr=cr, sheen=sheen, flags=list(flags), slot=slot, emit=emit, x=x)

# ---- floors
add("concrete_polished", "concrete_polished", "#aeaaa0", coat=.25, cr=.12)
add("terrazzo", "terrazzo", coat=.30, cr=.10)
add("porcelain_corridor", "porcelain_corridor", None, .30)
add("porcelain_lobby", "porcelain_corridor", "#b3a28e", .29, coat=.15, cr=.10)                          # warm large tiles of the lift lobby (p12)
add("tile_wc_floor", "tile_wc_floor")
add("vinyl_light", "vinyl_light", None, .36)                                                            # PU sealed
add("wood_oak_floor", "wood_oak_floor", "#be9d78", coat=.25, cr=.28)
add("wood_walnut_floor", "wood_walnut_floor", "#6d5847", coat=.25, cr=.28)
C = lambda id, c, **k: add(id, "carpet_loop", c, .95, spec=.35, sheen=.15, **k)
C("floor_office", "#878786", slot="floor"); C("carpet_grey", "#717273"); C("carpet_blue", "#4a5a6a"); C("carpet_sand", "#b5a895"); C("carpet_olive", "#6b6d55"); C("carpet_graphite", "#464647")
# ---- walls and ceilings
P = lambda id, c, r=.85, **k: add(id, "paint_roller", c, r, **{"spec": .4, **k})
P("plaster_white", "#eeece7"); P("paint_warm", "#e2dbd0"); P("paint_accent", "#3b5267", .8, slot="accent"); P("ceiling_gypsum", "#efeeea", .9, nrm=.5); P("skirting", "#d9d7d1", .45, nrm=.35, spec=.5)
P("paint_petrol", "#3b5267", .8); P("paint_graphite", "#444447", .8); P("paint_clay", "#cbb39c", .82); P("paint_olive", "#6c705b", .82)
add("ceiling_acoustic", "ceiling_acoustic", spec=.35)
add("ceiling_woodwool", "bld_woodwool", "#d0c4b8", spec=.3, units=[2, 2])                                    # the set of the lobby walls (pipeline/building/l00_textures.py); the curly one of sets_surface.py is no longer built
add("ceiling_slab", "ceiling_slab", spec=.4)
add("stone_beige", "stone_beige"); add("stone_beige_slabs", "stone_beige_slabs")
add("tile_wc_wall", "tile_wc_wall", None, .16)                                                          # glazed
F = lambda id, c, **k: add(id, "felt", c, .97, spec=.3, sheen=.2, **k)
F("acoustic_felt", "#5f6b66", slot="accent"); F("felt_petrol", "#46586a"); F("felt_graphite", "#4a4a4c"); F("felt_clay", "#bba38d"); F("felt_olive", "#73775e")
add("cork", "cork", spec=.35)
# ---- stone for desks and tables
add("travertine", "travertine"); add("marble_white", "marble_white", rough=.04, nrm=.2)   # one step of the 8-bit relief turns a mirror image by .9 degrees: polished stone shows it as a cut
# ---- wood: satin lacquer, 20 to 30 gloss units
add("wood_oak", "wood_oak", "#c8a882", .42, slot="wood"); add("wood_walnut", "wood_walnut", "#765f4c", .38); add("wood_ash", "wood_ash", None, .45); add("wood_smoked", "wood_oak", "#4c4036", .40); add("wood_slats", "wood_slats", "#8b7059"); add("wood_slats_panel", "wood_slats_panel", "#7a6350"); add("wood_slats_panel_oak", "wood_slats_panel", "#a78660"); add("door_wood", "door_wood", "#b38e68", .40, slot="wood")
# ---- laminate, lacquer, plastic
L = lambda id, c, r=.42, **k: add(id, "microtex", c, r, **{"nrm": .7, **k})
L("laminate_white", "#efeeea", .36, slot="laminate"); L("laminate_dark", "#373839", .40); L("laminate_cashmere", "#d9cebf", .38); L("laminate_olive", "#80836b", .40); L("door_white", "#e9e8e3", .40, nrm=.5)
L("plastic_black", "#292a2c", .5, tile=.22, nrm=1.3); L("plastic_grey", "#8c8f92", .5, tile=.22, nrm=1.3); L("plastic_white", "#e8e8e5", .45, tile=.22, nrm=1.2); L("rubber_black", "#2a2a2b", .85, tile=.3, nrm=1.5, spec=.4)
L("metal_white", "#e6e6e3", .42, tile=.26, nrm=1.4, slot="metal"); L("metal_black", "#2a2b2d", .44, tile=.26, nrm=1.4); L("metal_sand", "#c9bda9", .44, tile=.26, nrm=1.4); L("door_steel", "#8f979c", .42, tile=.32, nrm=1.2)
# ---- metal
B = lambda id, c, r=.30, **k: add(id, "metal_brushed", c, r, metal=1, **{"aniso": .7, **k})
B("steel_brushed", "#c3c3c1"); B("elevator_steel", "#c0b6a8", .28); B("handrail_steel", "#bfc0c0", .24, tile=.4, nrm=.7); B("gold_brushed", "#dfb679", .36, nrm=.8); B("bronze_dark", "#524a3f", .36, nrm=.8)
G_ = lambda id, c, r, **k: add(id, "smudge", c, r, **k)
G_("chrome", "#d9dbdd", .02, metal=1, rt=.3); G_("ceramic_white", "#efeeea", .03, rt=.3); G_("whiteboard", "#eff0f0", .12, rt=.8); G_("screen_off", "#0c0d0f", .02, spec=.2, rt=.3)
# ---- textile
A = lambda id, c, s="fabric_melange", r=.93, sh=.4, **k: add(id, s, c, r, sheen=sh, spec=.35, **k)
A("fabric_a", "#5b6670", slot="fabric_a"); A("fabric_b", "#b98b5e", "fabric_hopsack", slot="fabric_b")
A("fabric_slate", "#5b6670"); A("fabric_camel", "#b98b5e", "fabric_hopsack"); A("fabric_charcoal", "#414143"); A("fabric_mustard", "#b9852f", "fabric_hopsack"); A("fabric_linen", "#c4b7a2"); A("fabric_terracotta", "#9c6448", "fabric_hopsack"); A("fabric_moss", "#62664e"); A("fabric_oat", "#d2c7b4", "fabric_hopsack")
add("boucle_cream", "boucle_cream", nrm=.75, sheen=.5, spec=.3); add("velvet_taupe", "boucle_cream", "#857365", .95, nrm=.75, sheen=.6, spec=.3); add("rug_beige", "rug_beige", "#beb4a7", nrm=.8, sheen=.3, spec=.3)
add("leather_black", "leather", "#2f2c2a", .42); add("leather_tan", "leather", "#98704f", .45); add("leather_cognac", "leather", "#7a4b32", .44)
add("mesh_black", "mesh_knit", "#2a2c2f", .8, sheen=.15, spec=.35, flags=["two_sided"], alphaTest=.18); add("rope_beige", "rope_beige", sheen=.15, spec=.35)
# ---- small things
add("paper", "paint_roller", "#eeebe2", .9, tile=.3, nrm=.3, spec=.35); add("books", "books", spec=.4)

PAL = {
    "oak": dict(name_he="אלון", name_en="Oak", floor="floor_office", accent="paint_petrol", wood="wood_oak", fabric_a="fabric_slate", fabric_b="fabric_camel", metal="metal_white", laminate="laminate_white", felt="felt_petrol"),
    "graphite": dict(name_he="גרפיט", name_en="Graphite", floor="carpet_graphite", accent="paint_graphite", wood="wood_smoked", fabric_a="fabric_charcoal", fabric_b="leather_cognac", metal="metal_black", laminate="laminate_dark", felt="felt_graphite"),
    "sand": dict(name_he="חול", name_en="Sand", floor="carpet_sand", accent="paint_clay", wood="wood_ash", fabric_a="fabric_linen", fabric_b="fabric_terracotta", metal="metal_sand", laminate="laminate_cashmere", felt="felt_clay"),
    "olive": dict(name_he="זית", name_en="Olive", floor="wood_oak_floor", accent="paint_olive", wood="wood_walnut", fabric_a="fabric_moss", fabric_b="fabric_oat", metal="bronze_dark", laminate="laminate_white", felt="felt_olive"),
}
FOLLOW = {k: {"vinyl_medical": f"vinyl_medical_{c}"} for k, c in (("oak", "petrol"), ("graphite", "graphite"), ("sand", "clay"), ("olive", "olive"))}   # materials of other fragments that must not turn into wall paint (slot accent)
SWATCH = {"oak": ("wood", "accent", "fabric_b"), "graphite": ("laminate", "wood", "fabric_b"), "sand": ("wood", "accent", "fabric_b"), "olive": ("wood", "accent", "fabric_b")}

# Rows tuned after their line above: measured on the encoded maps, or by eye beside the brochure. What stands here wins over what the table works out; whoever changes the line of such a row takes it out here.
TUNED = {
    "wood_oak_floor": dict(avg=[.515, .3353, .1865]), "wood_walnut_floor": dict(color="#8b715b", avg=[.1523, .0977, .0623]), "ceiling_woodwool": dict(tile=2.4, color="#e8dace", rough=.95, macro=.05, parallax=.009, avg=[.63, .55, .48]),
    "stone_beige_slabs": dict(rough=.523, avg=[.5801, .4597, .3252]), "wood_oak": dict(color="#e0bd92", avg=[.576, .3938, .2222]), "wood_walnut": dict(color="#8a6f5a", avg=[.1808, .1133, .0717]),
    "wood_ash": dict(avg=[.6971, .5762, .4372]), "wood_smoked": dict(color="#57493e", avg=[.0728, .0518, .0371]), "wood_slats": dict(color="#a4856a", avg=[.2588, .1634, .1006]),
    "wood_slats_panel": dict(color="#a8896f", avg=[.1959, .1251, .0797]), "wood_slats_panel_oak": dict(color="#e4b785", avg=[.388, .2383, .117]), "door_wood": dict(avg=[.4513, .271, .1391]),
    "gold_brushed": dict(color="#e6bd7d", avg=[.736, .471, .191]), "bronze_dark": dict(color="#554c42", avg=[.0845, .0672, .0507]), "boucle_cream": dict(color="#fcf6e8", avg=[.8073, .7639, .6678]),
    "velvet_taupe": dict(color="#927e6f", avg=[.2384, .173, .1315]), "rug_beige": dict(color="#d7ccbd", avg=[.5168, .4592, .387]),
}


def build():
    out, warn = {}, []
    for k, t in T.items():
        s = S[t["set"]]; mean = np.array(s["mean"]); h = {"macro": 0, "macroRough": 0, "detail": False, "grain": False, "stochastic": False, **HINT.get(t["set"], {})}
        if t["target"]: q = hexlin(t["target"]) / mean; 
        elif s.get("target"): q = np.array(s["target"]) / mean                                                          # grey maps: the stone / wood colour itself
        else: q = np.ones(3)
        if q.max() > 1.003: warn.append(f"{k}: tint {q.max():.2f} > 1, clipped")
        c = linhex(np.minimum(q, 1)); avg = np.minimum(mean * hexlin(c), 1); e = {"set": t["set"], "tile": t["tile"] or s["tile"], "color": c, "rough": round(t["rough"] or s["rough"], 3), "roughTex": t["rt"], "metal": t["metal"], "normal": t["nrm"], "spec": t["spec"], "coat": t["coat"], "coatRough": t["cr"], "sheen": t["sheen"], "emit": t["emit"], "flags": t["flags"] + (["stochastic"] if h["stochastic"] else []), "slot": t["slot"], **{k: v for k, v in h.items() if k != "stochastic"}, **t["x"], "avg": [round(float(v), 4) for v in avg]}; e.update(TUNED.get(k, {})); out[k] = e
        if avg.max() > .885: warn.append(f"{k}: avg {avg.max():.2f}")
    return out, warn

if __name__ == "__main__":
    M, w = build(); print("\n".join(w) or "no warnings"); ask = [a for a in sys.argv[1:] if a[:2] != "--"]; every = "--all" in sys.argv; check = "--check" in sys.argv
    f = ROOT / "data/materials.d/textures_int.json"; old = json.loads(f.read_text()) if f.exists() else {}; old.pop("_doc", None)
    if [a for a in ask if a not in M]: sys.exit("no such row: " + " ".join(a for a in ask if a not in M))
    new = [k for k in M if k not in old]; stale = [k for k in M if k in old and M[k] != old[k]]; gone = [k for k in old if k not in M]
    for k in stale: print(f"{k}:", ", ".join(f"{q} {old[k].get(q)} -> {M[k].get(q)}" for q in dict.fromkeys([*old[k], *M[k]]) if old[k].get(q) != M[k].get(q)), "| written" if not check and (every or k in ask) else "| kept as it is in data/")
    if new or gone: print("new:", " ".join(new) or "-", "| only in data/, kept:", " ".join(gone) or "-")
    if check: sys.exit(1 if new or stale else 0)
    M = {**{k: old[k] if k in stale and not (every or k in ask) else v for k, v in M.items()}, **{k: old[k] for k in gone}}
    def save(p, text):  # nothing new: the file stays as it is
        if p.exists() and json.loads(p.read_text()) == json.loads(text): return
        t = p.with_suffix(".tmp"); t.write_text(text); t.replace(p); print("written:", p.relative_to(ROOT))
    doc = ("Interior materials (generated by pipeline/textures/int/materials.py). Wood grain, brushing, slats, yarn ribs and book spines run along v; travertine beds along u. Joints sit on multiples of: ceiling_acoustic 0.6, "
           "ceiling_woodwool 1.2 x 1.2, carpets 0.5, porcelain_corridor 1.2, tile_wc_floor 0.6, tile_wc_wall 0.1 x 0.3, stone_beige_slabs 2.4 x 1.2 m. wood_slats / stone_beige are plain (for modelled slats and slabs); wood_slats_panel / stone_beige_slabs "
           "carry the slats / joints in the maps (flat walls). Stone, tile and wood sets are stored in grey (field target in sets.json): always give them a `color`; a different `color` makes a new stain. "
           "arh.b is a real height only in sets with height = true in sets.json, elsewhere it follows the gloss. Extra keys read by src/render/materials.js: macro, macroRough, detail, grain, parallax (metres between arh.b 0 and 1), aniso (0..1, highlight stretched along u, across the brushing).")
    save(f, "{\n" + json.dumps("_doc") + ": " + json.dumps(doc) + ",\n" + ",\n".join(f"{json.dumps(k)}: {json.dumps(v)}" for k, v in M.items()) + "\n}\n")
    ALL = {i for q in (ROOT / "data/materials.d").glob("*.json") for i in json.loads(q.read_text())}; pal = {}
    for k, p in PAL.items(): q = {a: b for a, b in p.items() if a != "felt"}; pal[k] = {**q, "by_id": {"acoustic_felt": p["felt"], **{i: v for i, v in FOLLOW[k].items() if v in ALL}}, "swatches": [linhex(M[p[s]]["avg"]) for s in SWATCH[k]]}; assert all(v in M for a, v in p.items() if not a.startswith("name"))
    save(ROOT / "data/palettes.json", json.dumps(pal, ensure_ascii=False, indent=1) + "\n"); print(len(M), "materials,", len(pal), "palettes")
    cr = [{"name": "Interior texture sets (" + ", ".join(sorted({t["set"] for t in T.values()})) + ")", "author": "made for this viewer", "license": "own work", "url": "pipeline/textures/int/", "used_for": "all interior materials; generated height fields, fibres, grain and stones, no scans or photographs"},
          {"name": "Basis Universal", "author": "Binomial LLC", "license": "Apache-2.0", "url": "https://github.com/BinomialLLC/basis_universal", "used_for": "encoder of the KTX2 texture files (build tool, not shipped)"}]
    (ROOT / "data/credits").mkdir(exist_ok=True); save(ROOT / "data/credits/textures_int.json", json.dumps(cr, ensure_ascii=False, indent=1) + "\n")
