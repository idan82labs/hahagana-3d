#!/usr/bin/env python3
"""Exterior material table -> data/materials.d/textures_ext.json + data/credits/textures_ext.json, then merge.
usage: python3 status/pipeline/textures/ext/materials.py [--draft]        (--draft: include sets that exist only as PNG, write $SCRATCH/textures_ext/out/materials.json for matview --png)
M: id = (set, tile in m, wanted mean colour or None = the set's own colour, rough or None = from the texture, extra fields). `color` becomes wanted / texture mean."""
import json, subprocess, sys
from pathlib import Path
import numpy as np
sys.path.insert(0, str(Path(__file__).resolve().parent))
from texkit import OUT, hexlin, lin2srgb
from encode import ROOT
F = lambda *a: dict(flags=list(a)); ST = F("stochastic"); SW = F("stochastic", "wet"); WET = F("wet"); TS = F("two_sided")
M = {
    "paver_plaza": ("paver_plaza", 2.4, None, None, WET), "paver_grey": ("paver_grey", 1.6, None, None, WET), "paver_brick": ("paver_brick", 1.6, "#88726a", None, WET),
    "curb_stone": ("curb_concrete", 1.7, None, None, {}), "curb_red": ("curb_red", 1.7, None, None, {}), "curb_white": ("curb_white", 1.7, None, None, {}), "curb_black": ("curb_white", 1.7, "#2c2c2d", None, {}),
    "granite_steps": ("granite_flamed", .8, None, None, {}), "deck_porcelain": ("deck_porcelain", 2.4, "#beb2a6", None, {}),
    # metal and roofs
    "alu_white": ("metal_coated", .6, "#e6e8e9", .38, {}), "panel_white": ("metal_coated", .6, "#eceeee", .35, {}), "alu_dark": ("metal_coated", .6, "#2b2e33", .42, dict(metal=.3)), "steel_painted_dark": ("metal_coated", .6, "#23262a", .48, {}), "steel_painted_green": ("metal_coated", .6, "#1f3a2e", .48, {}), "spandrel_navy": ("metal_coated", .6, "#1c2a3d", .42, {}),
    "pergola_dark": ("metal_coated", .6, "#33302d", .48, dict(metal=.3)), "door_red": ("metal_coated", .6, "#84392f", .42, {}), "sign_black": ("metal_coated", .6, "#17181a", .45, {}),
    "steel_clad_column": ("metal_brushed", .6, "#c6c8c9", .27, dict(metal=1, aniso=.7)), "alu_silver": ("metal_brushed", .6, "#c4c8cb", .34, dict(metal=.85, normal=.5, aniso=.4)), "steel_galv": ("metal_galv", 1.0, "#a3a7a8", .45, dict(metal=.9)),
    "corrugated_white": ("corrugated", 1.0, "#d3d3ce", None, dict(metal=.1)), "corrugated_blue": ("corrugated", 1.0, "#40668c", None, dict(metal=.1)), "corrugated_grey": ("corrugated", 1.0, "#9a9d9d", None, dict(metal=.3)),
    "solar_panel": ("solar_panel", 3.444, None, None, dict(metal=0, coat=1, coatRough=.04)),
    "roof_tile_red": ("roof_tile_red", 1.68, "#9c654f", None, {}), "roof_membrane": ("roof_membrane", 4.0, None, None, {}), "roof_bitumen": ("roof_bitumen", 4.0, None, None, {}),
    # roads and ground
    "asphalt": ("asphalt", 2.0, "#5f5e5c", None, SW), "asphalt_old": ("asphalt_old", 2.0, "#716e67", None, SW), "asphalt_red": ("asphalt_red", 2.0, None, None, SW),
    "paint_white": ("road_paint", 2.0, None, None, {}), "paint_yellow": ("road_paint", 2.0, "#c49a45", None, {}), "paint_blue": ("road_paint", 2.0, "#3f6a99", None, {}),
    "soil": ("soil", 1.3, "#5f4f41", None, ST), "soil_dry": ("soil_dry", 4.0, None, None, ST), "gravel": ("gravel", 2.0, "#aaa49a", None, ST), "grass_lawn": ("grass_lawn", 2.0, "#526138", None, ST), "grass_dry": ("grass_dry", 2.0, "#a19175", None, ST), "scrub": ("scrub", 4.0, None, None, ST), "mulch": ("mulch", 2.0, "#5b493a", None, ST),
    # facade and walls
    "concrete_light": ("concrete_light", 3.0, None, None, {}), "concrete_board": ("concrete_board", 2.4, None, None, {}), "concrete_fair": ("concrete_fair", 2.4, None, None, {}), "clad_rear": ("clad_rear", 3.0, "#e6e5e3", None, {"seams": [[34.557, 40.019, -0.245, 27.165, 1.4, 2.0, -0.03, 2.91, 1.61, 1.993], [60.593, 27.536, 30.425, 27.536, 1.543, 2.1, -0.04, 2.93, 1.28, 1.993]]}), "panel_dark": ("panel_dark", 3.6, None, None, {"roughTex": .5}),
    "stucco_white": ("stucco", 2.0, "#dfdbd1", None, {}), "stucco_cream": ("stucco", 2.0, "#d2c7ae", None, {}), "stucco_grey": ("stucco", 2.0, "#b0ada6", None, {}),
    "planter_concrete": ("grc_smooth", 1.6, "#cbc6bc", None, {}), "planter_white": ("grc_smooth", 1.6, None, .55, {}),
    "hoarding": ("hoarding", 2.0, None, None, {}), "wood_fence": ("wood_fence", 2.0, "#867460", None, {}), "wood_ipe": ("wood_ipe", 1.2, "#6c4c3a", None, {}),
    "umbrella_white": ("canvas", .32, "#e6e1d5", None, TS), "umbrella_coral": ("canvas", .32, "#cb7865", None, TS), "umbrella_stripe": ("canvas_stripe", .32, None, None, TS),
}
# share of the second, 5.8 x larger copy the renderer lays over a set to hide repeats: fine for clouds and stains, but joints, ribs, boards and streaks would show as ghosts
MACRO = dict(paver_plaza=.10, paver_grey=.12, paver_brick=.12, curb_concrete=.15, curb_red=.12, curb_white=.12, deck_porcelain=.06, metal_coated=.05, metal_brushed=0, metal_galv=.06, corrugated=.04, solar_panel=0, roof_tile_red=.08, roof_membrane=.14, roof_bitumen=.14, road_paint=.12,
             concrete_light=.30, concrete_board=.06, concrete_fair=.10, clad_rear=.06, panel_dark=.04, stucco=.30, grc_smooth=.12, hoarding=.04, wood_fence=.08, wood_ipe=.08, canvas=.03, canvas_stripe=0)
BASE = dict(set=None, tile=1.0, color="#ffffff", rough=.8, roughTex=1.0, metal=0, normal=1.0, spec=.5, coat=0, coatRough=.05, sheen=0, emit=None, flags=[], slot=None)
DOC = ("Exterior materials. Maps are stored bottom-up: with metric UVs (v = up / length) pictures stand upright, normal +Y = +v; use a positive normalScale. roughness = rough * mix(1, 2 * arh.g, roughTex). "
       "relief = metres between arh.b 0 and 1 (parallax, wet joints). avg = linear mean albedo incl. tint. Brushing, ribs, boards and wood grain run along v. The albedo of most sets is neutral (mean hue moved into `color` for cleaner compression): when a set is reused, copy its `color` too, or set your own (wanted mean / mean of the set); concrete_board and granite_flamed keep the brightness of the real stone. macro = weight of the renderer's second, larger copy: keep it low for sets with joints, ribs, boards or streaks. parallax 0 on ground sets with the flag stochastic: hex tiling is worth more there. Generated by pipeline/textures/ext/materials.py.")


INT = ROOT / "pipeline/textures/int/sets.json"                         # sets shared with the interior team


def stats_of(n):
    p = OUT / n / "stats.json"; return json.loads(p.read_text()) if p.exists() else (json.loads(INT.read_text()) if INT.exists() else {}).get(n)


def entry(i, spec, stats):
    s, tile, want, rough, x = spec; e = dict(BASE); e.update(set=s, tile=tile); mean = np.array(stats["mean"]) if s else None
    if s and want: t = hexlin(want) / mean; (t > 1.01).any() and print(f"! {i}: texture darker than wanted colour, tint {t.round(2)}"); e["color"] = "#" + "".join(f"{int(round(v * 255)):02x}" for v in lin2srgb(np.clip(t, 0, 1)))
    elif want: e["color"] = want
    elif s: e["color"] = "#" + "".join(f"{int(round(v * 255)):02x}" for v in lin2srgb(np.array(stats.get("tint", [1, 1, 1]))))
    if s: e["rough"] = stats["rough"]; e["relief"] = stats["relief"]
    if rough is not None: e["rough"] = rough
    if s in MACRO: e["macro"] = MACRO[s]
    if "stochastic" in x.get("flags", []): e["parallax"] = 0                # hex tiling instead of parallax: the renderer can only do one of them
    e.update(x); a = hexlin(e["color"]) * (mean if s else 1); e["avg"] = [round(float(v), 4) for v in a]; return e


def _save(p, t): q = p.with_suffix(".tmp"); q.write_text(t); q.rename(p)


def publish(draft=False):
    out = {"_doc": DOC}; cr = {}; miss = []
    for i, spec in M.items():
        st = stats_of(spec[0]) if spec[0] else None; ok = spec[0] is None or (st and (draft or (ROOT / "assets/tex" / spec[0] / "arh.ktx2").exists()))
        if not ok: miss.append(i); continue
        out[i] = entry(i, spec, st); q = OUT / (spec[0] or "") / "sources.json"
        for c in (json.loads(q.read_text()) if spec[0] and q.exists() else []): cr.setdefault(c["url"], dict(c, used_for=[]))["used_for"].append(spec[0])
    if draft: _save(OUT / "materials.json", json.dumps(out)); return f"{len(out) - 1} materials (draft)"
    body = ",\n".join(f"{json.dumps(k)}: {json.dumps(v, ensure_ascii=False)}" for k, v in out.items()); _save(ROOT / "data/materials.d/textures_ext.json", "{\n" + body + "\n}\n")
    for c in cr.values(): c["used_for"] = "albedo/relief source of texture set " + ", ".join(sorted(set(c["used_for"])))
    _save(ROOT / "data/credits/textures_ext.json", json.dumps(sorted(cr.values(), key=lambda c: c["url"]), indent=1, ensure_ascii=False) + "\n")
    m = subprocess.run(["node", str(ROOT / "tools/merge-materials.mjs")], capture_output=True, text=True).stdout.split("|")[0].strip(); return f"{len(out) - 1} materials" + (f", not built: {' '.join(miss)}" if miss else "") + f"; merged: {m}"


if __name__ == "__main__": print(publish("--draft" in sys.argv))
