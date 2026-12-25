#!/usr/bin/env python3
"""Finishes of the ground floor -> data/materials.d/building_l00.json, then tools/merge-materials.mjs.
`target` is the mean colour a surface should have; `color` = target / mean of the set (linear), because most sets hold grey modulation only.
usage: l00_materials.py [--all | id ...]   rows in data/ are often tuned by hand: one that exists is written again only when it is named, or all of them with --all."""
import json, math, re, subprocess, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
SETS = json.loads((ROOT / "pipeline/textures/int/sets.json").read_text())
OWN = {"bld_brick_tile": dict(mean=(.811, .733, .596), rough=.279, tile=1.2), "bld_zellige": dict(mean=(.693,) * 3, rough=.229, tile=1.2), "bld_herringbone": dict(mean=(.557, .334, .150), rough=.468, tile=1.6971),
       "bld_woodwool": dict(mean=(0.7804,) * 3, rough=0.937, tile=2.4), "bld_oak_boards": dict(mean=(.688,) * 3, rough=.562, tile=1.2)}
lin = lambda h: [(c / 12.92 if c <= .04045 else ((c + .055) / 1.055) ** 2.4) for c in (int(h[i:i + 2], 16) / 255 for i in (1, 3, 5))]
srgb = lambda c: "#" + "".join(f"{round(255 * (12.92 * x if x <= .0031308 else 1.055 * x ** (1 / 2.4) - .055)):02x}" for x in (min(1.0, max(0.0, v)) for v in c))
M = {}
MEANS = {k: json.loads((ROOT / "data/materials.json").read_text()).get(k, {}).get("avg") for k in ("wood_oak_floor", "wood_walnut_floor")}; MEANS = {k: srgb(v) if v else None for k, v in MEANS.items()}      # floors of the shared table, here in satin
MEAN = {}                                                    # linear mean of every texture set, from the materials that state their average
for q in sorted((ROOT / "data/materials.d").glob("textures_*.json")):
    for m in json.loads(q.read_text()).values():
        if isinstance(m, dict) and m.get("set") and m.get("avg"): MEAN.setdefault(m["set"], [a / max(1e-4, c) for a, c in zip(m["avg"], lin(m["color"]))])


def add(id, target=None, set=None, rough=None, *, tint=None, tile=None, metal=0, spec=.5, coat=0, cr=.1, sheen=0, nrm=1.0, rt=1.0, flags=(), emit=None, **x):
    """target None = the set as authored (its own mean colour); rt = strength of the roughness map; a new house shows little wear"""
    if set and not emit: x.setdefault("wear", .35)
    s = {**SETS.get(set, {}), **OWN.get(set, {})} if set else {}; mean = s.get("mean") or MEAN.get(set); color = target or "#ffffff"
    if set and mean:
        t = lin(target) if target else (s.get("target") or None); color = srgb([a / b for a, b in zip(t, mean)]) if t else "#ffffff"
    color = tint or color; avg = [round(a * b, 4) for a, b in zip(lin(color), mean or (1, 1, 1))]                      # avg: what the light bounced off this surface looks like
    if set and not mean: print(f"{id}: mean colour of the set {set} is unknown")
    M[id] = dict(set=set, tile=tile or s.get("tile", 1.0), color=color, rough=round(rough or s.get("rough", .6), 3), roughTex=rt if set else 0, metal=metal, normal=nrm if set else 0, spec=spec, coat=coat, coatRough=cr, sheen=sheen, emit=emit, flags=list(flags), slot=None, avg=avg, **x)


# The viewer traces mirror images up to a roughness of .40 and estimates them from .55 on. Every finish stays on one side of that zone (rough x map x stains), otherwise lamps and windows break into islands on it.
# A lamp in a polished floor is as bright as 1 / roughness^4: 15 % more or less gloss turns its mirror image into a cloud. Floors therefore get an almost even gloss (rt, macroRough and wear low).
cloud = lambda a, r=None: dict(macro=a, macroRough=a if r is None else r)  # strength of the large soft stains that the renderer adds; its default for hex-tiled sets (.55) reads as dirt indoors
led = lambda c, k, ch: dict(color=c, knits=k, channel=ch)
# glazed tiles and boards of the shops
add("bld_brick_tile", None, "bld_brick_tile", coat=.15, cr=.12, **cloud(.05))
for n, c in dict(olive="#5d6942", clay="#b9785a", white="#e6dfd0", petrol="#2f5560", honey="#c79a4e").items(): add(f"bld_zellige_{n}", c, "bld_zellige", spec=.55, coat=.3, **cloud(.05))
add("bld_herringbone", None, "bld_herringbone", .62, rt=.4, spec=.45, **cloud(.05))
# concrete, stone joints, veneers
add("bld_beam_concrete", "#68615a", "concrete_light", .66, rt=.5, tile=3.0, nrm=.5, spec=.45, flags=["stochastic"], grain=True, **cloud(.30, .20))
add("bld_wall_concrete", "#aca69e", "concrete_light", .74, rt=.6, tile=3.0, nrm=.9, spec=.42, flags=["stochastic"], grain=True, **cloud(.35, .20)); add("bld_floor_polished", "#afa99f", "concrete_polished", .20, rt=.10, nrm=.35, flags=["stochastic"], wear=.12, detail=True, grit=.22, **cloud(.16, 0)); add("bld_terrazzo", None, "terrazzo", .25, rt=.12, nrm=.35, flags=["stochastic"], wear=.15, **cloud(.06, 0))      # satin: a sharp clear coat breaks the mirror images of the lamps into islands
add("bld_floor_oak", MEANS["wood_oak_floor"], "wood_oak_floor", .33, rt=.25, nrm=.5, grain=True, wear=.2, **cloud(.05, 0)); add("bld_floor_walnut", MEANS["wood_walnut_floor"], "wood_walnut_floor", .33, rt=.25, nrm=.5, grain=True, wear=.2, **cloud(.05, 0))
add("bld_woodwool", "#d0c4b8", "bld_woodwool" if (ROOT / "assets/tex/bld_woodwool/arh.ktx2").exists() else "ceiling_woodwool", .95, spec=.25, parallax=.010, units=[2, 2], tint="#e8dace", **cloud(.05)); add("bld_joint_dark", "#2a241d", rough=.95, spec=.2, **cloud(0))
add("bld_slat_walnut", "#856b57", "wood_walnut", .62, rt=.4, spec=.42, grain=True, **cloud(.05)); add("bld_slat_warm", "#8f7056", "wood_walnut", .62, rt=.4, spec=.42, grain=True, **cloud(.05)); add("bld_slat_oak", "#b1875a", "wood_oak", .62, rt=.4, spec=.42, grain=True, **cloud(.05))
add("bld_oak_boards", "#aa8156", "bld_oak_boards", .62, rt=.4, spec=.42, grain=True, parallax=.010, units=[16, 1, 2], **cloud(.05)); add("bld_plank_oak", "#ba9160", "wood_oak", .62, rt=.4, spec=.42, grain=True, **cloud(.05)); add("bld_plank_smoked", "#4a3626", "wood_oak", .64, rt=.4, spec=.42, grain=True, **cloud(.05))
add("bld_mirror_bronze", "#6d5039", rough=.02, metal=1, cr=.05); add("bld_brass_dark", "#a38a5f", "metal_brushed", .30, metal=1, aniso=.5)
add("bld_portal", "#beaa97", "metal_brushed", .32, rt=.5, metal=1.0, aniso=.5); add("bld_duct_zinc", "#c6c2ba", "metal_galv", .20, rt=.3, tile=.5, nrm=.5, metal=.9, spec=.6, **cloud(.08, .04))
add("bld_stone_wall", "#d3c5b9", "stone_beige", .63, rt=.4, spec=.5, flags=["stochastic"], grain=True, **cloud(.18, .12)); add("bld_stone_floor", "#c3b7aa", "stone_beige_slabs", .24, rt=.15, nrm=.4, spec=.5, wear=.15, **cloud(.08, 0))
add("bld_door_hall", "#8f8981", "microtex", .5, tile=.4, nrm=.5, spec=.45, detail=False, **cloud(0))
add("bld_stone_dark", "#37312c", "stone_beige", .30, rt=.3, nrm=.6, spec=.5, flags=["stochastic"], grain=True, **cloud(.15, .10))
# goods
add("bld_glass_amber", "#7a3f10", rough=.03, spec=1, cr=.03); add("bld_glass_green", "#1f3a20", rough=.03, spec=1, cr=.03); add("bld_glass_clear", "#c3cdc8", rough=.03, spec=1, cr=.03)
add("bld_label", "#ffffff", rough=.7, spec=.4, **cloud(0)); add("bld_bread", "#ffffff", rough=.8, spec=.35, sheen=.1, **cloud(0)); add("bld_wicker", "#b98d55", "rope_beige", .85, spec=.35, **cloud(0))
# light
add("bld_led_shop", "#fff1d8", rough=.5, emit=led("#ffc574", 5.0, "retail")); add("bld_backlit_amber", "#e0a45c", rough=.6, spec=.4, emit=led("#ff8a2a", .05, "retail")); add("bld_backlit_white", "#ffffff", rough=.6, spec=.4, emit=led("#ffe9cc", .5, "retail"))
add("bld_spot_shop", "#fff1d8", rough=.4, emit=led("#ffc67c", 62.0, "retail")); add("bld_spot_lobby", "#fff1d8", rough=.4, emit=led("#ffd6ac", 26.0, "common"))
line = lambda id, lm, w=.06: add(id, "#fff1dc", rough=.5, emit=led("#ffcb9c", round(lm / 1000 / (math.pi * w), 2), "common"))                    # flush light line w m wide that gives lm lumens per metre
add("bld_led_cove", "#fff1dc", rough=.5, emit=led("#ffcf8f", 2.6, "common")); line("bld_line_corridor", 500); line("bld_line_room", 1250)
add("bld_uplight", "#fff1d8", rough=.4, emit=led("#ffc27a", 9.0, "common")); add("bld_ceiling_glow", "#fffaf0", rough=.7, spec=.3, emit=led("#ffe3bf", .55, "common"))
# soft goods and paints
add("bld_curtain_linen", "#d9c7a5", "fabric_melange", .94, nrm=.7, spec=.3, sheen=.25, flags=["two_sided"]); add("bld_curtain_rust", "#8a4a30", "fabric_melange", .94, nrm=.7, spec=.3, sheen=.3, flags=["two_sided"])
paint = lambda id, c, r=.85: add(id, c, "paint_roller", r, nrm=.45, spec=.4, **cloud(.07, .03))
paint("bld_ceiling_dark", "#322e2a", .9); paint("bld_paint_cream", "#e6d9c3"); paint("bld_plaster_beige", "#e4dccf", .88); paint("bld_paint_ink", "#262a30", .8); paint("bld_paint_blush", "#d9b3a0", .85); paint("bld_paint_gallery", "#f0eee9", .88)

if __name__ == "__main__":
    f = ROOT / "data/materials.d/building_l00.json"; old = json.loads(f.read_text()) if f.exists() else {}; old.pop("_doc", None)
    for k in [k for k in M if k in old and M[k] != old[k]]:
        w = "--all" in sys.argv or k in sys.argv; print(f"{k}:", ", ".join(f"{q} {old[k].get(q)} -> {M[k].get(q)}" for q in dict.fromkeys([*old[k], *M[k]]) if old[k].get(q) != M[k].get(q)), "| written" if w else "| kept as it is in data/"); M[k] = M[k] if w else old[k]
    M = {**M, **{k: v for k, v in old.items() if k not in M}}; txt = '{\n"_doc": "Finishes of the ground floor (lobby, lifts, shops), written by pipeline/building/l00_materials.py",\n' + ",\n".join(f"{json.dumps(k)}: {json.dumps(v)}" for k, v in M.items()) + "\n}\n"
    f.write_text(txt); print(len(M), "materials"); r = subprocess.run(["node", str(ROOT / "tools/merge-materials.mjs")], capture_output=True, text=True); print(re.sub(r"\|.*", "", r.stdout).strip(), r.stderr[-300:])
