"""Materials of the street furniture -> data/materials.d/street.json. Run: python3 street_materials.py && node ../../tools/merge-materials.mjs
avg (linear mean albedo, used by the ray tracer) = mean of the texture set (taken from materials of the texture teams that use the same set) x tint."""
import json
from pathlib import Path

R = Path(__file__).resolve().parents[2]
lin = lambda h: [(x / 12.92 if x <= .04045 else ((x + .055) / 1.055) ** 2.4) for x in (int(h[i:i + 2], 16) / 255 for i in (1, 3, 5))]


def m(color, rough, set=None, tile=1.0, metal=0, normal=1.0, spec=.5, coat=0, emit=None, flags=(), **k):
    return dict(set=set, tile=tile, color=color, rough=rough, roughTex=1.0, metal=metal, normal=normal, spec=spec, coat=coat, coatRough=.05, sheen=0, emit=dict(zip(("color", "knits", "channel"), emit)) if emit else None, flags=list(flags), slot=None, **k)


# channel "signal": traffic signals burn day and night and are no lamps that light the road (the renderer treats an unknown channel as "common", 75-100 %)
S = {
    "street_bronze": m("#40392f", .52, "metal_coated", .6, .15, .6),            # powder coated lamp poles
    "street_grey": m("#8f9496", .46, "metal_coated", .6, .1, .6),               # lamp heads, painted housings
    "street_dark": m("#2a2c2f", .46, "metal_coated", .6, .15, .6),              # anthracite frames, posts
    "street_galv": m("#ccd0d1", .5, "metal_galv", .8, .6, .8),                  # galvanised tubes and angles, a little weathered
    "street_paint": m("#ffffff", .45, "metal_coated", .6, 0, .6),               # painted steel, colour in COLOR_0
    "street_paint_old": m("#ffffff", .66, "metal_coated", .6, 0, 1.0, macro=.5, macroRough=.5),  # chalky, dusty paint, colour in COLOR_0
    "street_plastic": m("#ffffff", .42, "microtex", .22, 0, .8),                # polyester housings, colour in COLOR_0
    "street_black": m("#1d1e20", .55, "microtex", .22, 0, 1.0),                 # signal heads and visors, black polycarbonate
    "street_sign_white": m("#f1f2ee", .36, "microtex", .3, 0, .3),              # reflective sheeting
    "street_sign_blue": m("#0d4a9b", .36, "microtex", .3, 0, .3),
    "street_sign_red": m("#b8141c", .36, "microtex", .3, 0, .3),
    "street_sign_yellow": m("#f3b70c", .36, "microtex", .3, 0, .3),
    "street_sign_green": m("#0a6a43", .36, "microtex", .3, 0, .3),
    "street_sign_black": m("#131416", .42, "microtex", .3, 0, .3),
    "street_wood": m("#a3968a", .86, "wood_fence", 2.0, 0, 1.0, spec=.35),      # weathered pole
    "street_ceramic": m("#4a2a1a", .2, None, 1.0, 0, 1.0, coat=.4),             # brown glazed insulators
    "street_cable": m("#17181a", .6),
    "street_led": m("#fff4e2", .3, emit=("#ffd7a2", 58, "street")),             # LED module of a road lamp: about 3.2 kcd per head
    "street_led_soft": m("#fff4e2", .35, emit=("#ffd7a2", 9, "street")),        # light strip in shelters, garden lamp heads
    "signal_red": m("#ff4a35", .3, emit=("#ff2413", 9, "signal")),
    "signal_amber": m("#ffbf45", .3, emit=("#ff9d14", 9, "signal")),
    "signal_green": m("#5ff0b4", .3, emit=("#17e08a", 8, "signal")),
    "signal_white": m("#ffffff", .3, emit=("#fff2dc", 7, "signal")),            # bus lane signal (white bars)
    "signal_red_off": m("#2a0a09", .22, coat=.6),
    "signal_amber_off": m("#2c1f09", .22, coat=.6),
    "signal_green_off": m("#08231a", .22, coat=.6),
    "street_poster": m("#ffffff", .3, emit=("#fff3e2", .35, "sign")),           # backlit panel, picture in COLOR_0
    **{f"street_poster_{k}": m(c, .3, emit=(c, .55, "sign")) for k, c in (("sky", "#3b86b4"), ("hill", "#1f5b46"), ("dark", "#16323a"), ("sun", "#f0b83c"), ("white", "#f3efe4"))},   # flat colours of a backlit poster
    "street_reflector": m("#ff7a1c", .12, coat=1.0),
    "street_rock": m("#e2dacb", .92, "stone_beige", 1.6, 0, 1.6, flags=("stochastic", "triplanar"), macro=.5),
    "street_canvas": m("#ffffff", .88, "canvas", .32, 0, 1.0, spec=.35),         # shade cloth, flags, colour in COLOR_0
    "street_stone": m("#ffffff", .88, "concrete_light", 1.2, 0, 1.6, macro=.6, macroRough=.4),   # limewashed or rough stone and concrete, colour in COLOR_0
    "street_iron": m("#6f6a64", .62, "metal_coated", .6, .35, 1.4),             # cast iron covers and gratings
}

if __name__ == "__main__":
    base = json.loads((R / "data/materials.json").read_text()); mean = {}
    for k, v in base.items():
        if v.get("set") and v.get("avg") and k not in S:
            c = lin(v["color"]); q = [a / max(b, 1e-4) for a, b in zip(v["avg"], c)]
            if min(c) > .02 and max(q) < 1.05: mean.setdefault(v["set"], q)
    for k, v in S.items(): v["avg"] = [round(a * b, 4) for a, b in zip(lin(v["color"]), mean.get(v["set"], (1, 1, 1)))]
    print({s: [round(x, 3) for x in mean[s]] for s in sorted({v["set"] for v in S.values() if v["set"]}) if s in mean}, "no mean:", {v["set"] for v in S.values() if v["set"] and v["set"] not in mean})
    f = R / "data/materials.d/street.json"; f.write_text("{\n" + ",\n".join(f"{json.dumps(k)}: {json.dumps(v)}" for k, v in [("_doc", "Street furniture (pipeline/street/street_materials.py). signal_* = burning lenses, signal_*_off = dark ones; street_paint, street_plastic and street_poster take their colour from COLOR_0."), *S.items()]) + "\n}\n"); print(f, len(S))
