#!/usr/bin/env python3
"""Finishes of the ground floor -> data/materials.d/building_l00.json, then tools/merge-materials.mjs.
`target` is the mean colour a surface should have; `color` = target / mean of the set (linear), because most sets hold grey modulation only."""
import json, math, re, subprocess
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
SETS = json.loads((ROOT / "pipeline/textures/int/sets.json").read_text())
OWN = {"bld_brick_tile": dict(mean=(.811, .733, .596), rough=.279, tile=1.2), "bld_zellige": dict(mean=(.693,) * 3, rough=.229, tile=1.2), "bld_herringbone": dict(mean=(.557, .334, .150), rough=.468, tile=1.6971),
       "bld_woodwool": dict(mean=(.742,) * 3, rough=.9, tile=1.2)}
lin = lambda h: [(c / 12.92 if c <= .04045 else ((c + .055) / 1.055) ** 2.4) for c in (int(h[i:i + 2], 16) / 255 for i in (1, 3, 5))]
srgb = lambda c: "#" + "".join(f"{round(255 * (12.92 * x if x <= .0031308 else 1.055 * x ** (1 / 2.4) - .055)):02x}" for x in (min(1.0, max(0.0, v)) for v in c))
M = {}
MEAN = {}                                                    # linear mean of every texture set, from the materials that state their average
for q in sorted((ROOT / "data/materials.d").glob("textures_*.json")):
    for m in json.loads(q.read_text()).values():
        if isinstance(m, dict) and m.get("set") and m.get("avg"): MEAN.setdefault(m["set"], [a / max(1e-4, c) for a, c in zip(m["avg"], lin(m["color"]))])


def add(id, target=None, set=None, rough=None, *, tint=None, tile=None, metal=0, spec=.5, coat=0, cr=.1, sheen=0, nrm=1.0, flags=(), emit=None, **x):
    """target None = the set as authored (its own mean colour)"""
    s = {**SETS.get(set, {}), **OWN.get(set, {})} if set else {}; mean = s.get("mean") or MEAN.get(set); color = target or "#ffffff"
    if set and mean:
        t = lin(target) if target else (s.get("target") or None); color = srgb([a / b for a, b in zip(t, mean)]) if t else "#ffffff"
    color = tint or color; avg = [round(a * b, 4) for a, b in zip(lin(color), mean or (1, 1, 1))]                      # avg: what the light bounced off this surface looks like
    if set and not mean: print(f"{id}: mean colour of the set {set} is unknown")
    M[id] = dict(set=set, tile=tile or s.get("tile", 1.0), color=color, rough=round(rough or s.get("rough", .6), 3), roughTex=1.0 if set else 0, metal=metal, normal=nrm if set else 0, spec=spec, coat=coat, coatRough=cr, sheen=sheen, emit=emit, flags=list(flags), slot=None, avg=avg, **x)


cloud = lambda a, r=None: dict(macro=a, macroRough=a if r is None else r)  # strength of the large soft stains that the renderer adds; its default for hex-tiled sets (.55) reads as dirt indoors
led = lambda c, k, ch: dict(color=c, knits=k, channel=ch)
# glazed tiles and boards of the shops
add("bld_brick_tile", None, "bld_brick_tile", coat=.15, cr=.12, **cloud(.05))
for n, c in dict(olive="#5d6942", clay="#b9785a", white="#e6dfd0", petrol="#2f5560", honey="#c79a4e").items(): add(f"bld_zellige_{n}", c, "bld_zellige", spec=.55, coat=.3, **cloud(.05))
add("bld_herringbone", None, "bld_herringbone", spec=.45, **cloud(.05))
# concrete, stone joints, veneers
add("bld_beam_concrete", "#857c72", "concrete_light", .58, tile=3.0, nrm=.5, spec=.45, flags=["stochastic"], grain=True, **cloud(.30, .20))
add("bld_wall_concrete", "#aca69e", "concrete_light", .72, tile=3.0, nrm=.9, spec=.42, flags=["stochastic"], grain=True, **cloud(.35, .20)); add("bld_floor_polished", "#afa99f", "concrete_polished", .25, nrm=.6, coat=.3, cr=.1, flags=["stochastic"], **cloud(.22, .12))
add("bld_woodwool", "#d4c6b6", "bld_woodwool" if (ROOT / "assets/tex/bld_woodwool/arh.ktx2").exists() else "ceiling_woodwool", .95, spec=.25, **cloud(.05)); add("bld_joint_dark", "#2a241d", rough=.95, spec=.2, **cloud(0))
add("bld_slat_walnut", "#806551", "wood_walnut", .55, spec=.42, grain=True, **cloud(.05)); add("bld_slat_warm", "#936c4d", "wood_walnut", .52, spec=.42, grain=True, **cloud(.05)); add("bld_slat_oak", "#c59a68", "wood_oak", .52, spec=.42, grain=True, **cloud(.05))
add("bld_plank_oak", "#c8a070", "wood_oak", .5, spec=.42, grain=True, **cloud(.05)); add("bld_plank_smoked", "#4a3626", "wood_oak", .55, spec=.42, grain=True, **cloud(.05))
add("bld_mirror_bronze", "#6d5039", rough=.06, metal=1, cr=.05); add("bld_brass_dark", "#a9824c", "metal_brushed", .30, metal=1, aniso=.5)
add("bld_stone_wall", "#cabfb1", "stone_beige", .55, spec=.5, flags=["stochastic"], grain=True, **cloud(.18, .12)); add("bld_stone_floor", "#b5aa9e", "stone_beige_slabs", .32, nrm=.7, spec=.5, coat=.15, cr=.12, **cloud(.08))
add("bld_door_hall", "#8f8981", "microtex", .5, tile=.4, nrm=.5, spec=.45, detail=False, **cloud(0))
add("bld_stone_dark", "#37312c", "stone_beige", .38, spec=.5, coat=.2, cr=.12, flags=["stochastic"], grain=True, **cloud(.15, .10))
# goods
add("bld_glass_amber", "#7a3f10", rough=.08, spec=.6, coat=.8, cr=.03); add("bld_glass_green", "#1f3a20", rough=.08, spec=.6, coat=.8, cr=.03); add("bld_glass_clear", "#c3cdc8", rough=.06, spec=.6, coat=.8, cr=.03)
add("bld_label", "#ffffff", rough=.7, spec=.4, **cloud(0)); add("bld_bread", "#ffffff", rough=.8, spec=.35, sheen=.1, **cloud(0)); add("bld_wicker", "#b98d55", "rope_beige", .85, spec=.35, **cloud(0))
# light
add("bld_led_shop", "#fff1d8", rough=.5, emit=led("#ffc574", 5.0, "retail")); add("bld_backlit_amber", "#ffe2b4", rough=.6, spec=.4, emit=led("#ffb35c", .42, "retail")); add("bld_backlit_white", "#ffffff", rough=.6, spec=.4, emit=led("#ffe9cc", .5, "retail"))
add("bld_spot_shop", "#fff1d8", rough=.4, emit=led("#ffc67c", 62.0, "retail")); add("bld_spot_lobby", "#fff1d8", rough=.4, emit=led("#ffd6ac", 26.0, "common"))
line = lambda id, lm, w=.06: add(id, "#fff1dc", rough=.5, emit=led("#ffcb9c", round(lm / 1000 / (math.pi * w), 2), "common"))                    # flush light line w m wide that gives lm lumens per metre
line("bld_line_corridor", 500); line("bld_line_room", 1250)
add("bld_uplight", "#fff1d8", rough=.4, emit=led("#ffc27a", 9.0, "common")); add("bld_ceiling_glow", "#fffaf0", rough=.7, spec=.3, emit=led("#ffe3bf", .55, "common"))
# soft goods and paints
add("bld_curtain_linen", "#d9c7a5", "fabric_melange", .94, nrm=.7, spec=.3, sheen=.25, flags=["two_sided"]); add("bld_curtain_rust", "#8a4a30", "fabric_melange", .94, nrm=.7, spec=.3, sheen=.3, flags=["two_sided"])
paint = lambda id, c, r=.85: add(id, c, "paint_roller", r, nrm=.9, spec=.4, **cloud(.07, .10))
paint("bld_ceiling_dark", "#322e2a", .9); paint("bld_paint_cream", "#e6d9c3"); paint("bld_plaster_beige", "#e4dccf", .88); paint("bld_paint_ink", "#262a30", .8); paint("bld_paint_blush", "#d9b3a0", .85); paint("bld_paint_gallery", "#f0eee9", .88)

if __name__ == "__main__":
    f = ROOT / "data/materials.d/building_l00.json"; txt = '{\n"_doc": "Finishes of the ground floor (lobby, lifts, shops), written by pipeline/building/l00_materials.py",\n' + ",\n".join(f"{json.dumps(k)}: {json.dumps(v)}" for k, v in M.items()) + "\n}\n"
    f.write_text(txt); print(len(M), "materials"); r = subprocess.run(["node", str(ROOT / "tools/merge-materials.mjs")], capture_output=True, text=True); print(re.sub(r"\|.*", "", r.stdout).strip(), r.stderr[-300:])
