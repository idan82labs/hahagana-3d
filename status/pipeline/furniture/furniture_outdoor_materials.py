"""Material ids of the outdoor and clinic furniture -> data/materials.d/furniture_outdoor.json, then merge: python3 furniture_outdoor_materials.py
Wanted mean colour / mean of the texture = tint. The first texture set that a texture team has declared (data/materials.d/textures_*.json) is used, so run this again when a better set arrives."""
import json, subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CANVAS, MELANGE, LEATHER, OAK = ("canvas", .32, .84), ("fabric_melange", .24, .5496), ("leather", .30, .70), ("wood_oak", 1.2, 0.770)      # set, tile in metres, linear mean albedo
M = {
    "fabric_outdoor": ("#d2c7b5", (CANVAS, MELANGE), dict(rough=.94, sheen=.35)),
    "fabric_outdoor_dark": ("#8b7d6c", (CANVAS, MELANGE), dict(rough=.94, sheen=.35)),
    # cafe table: golden brown as on p14. An id of its own because wood_oak changes with the palette
    "wood_oak_oiled": ("#bb8863", (OAK,), dict(rough=.52, spec=.5, macro=.05, macroRough=.03, detail=False, grain=True)),
    # clinic upholstery: fine-grained wipeable vinyl. One id per palette, because a paint material on an upholstered chair looks wrong
    "vinyl_medical": ("#4d6f78", (LEATHER,), dict(rough=.42, normal=.45, slot="accent")),
    "vinyl_medical_petrol": ("#34546b", (LEATHER,), dict(rough=.42, normal=.45)),
    "vinyl_medical_graphite": ("#4a4e54", (LEATHER,), dict(rough=.42, normal=.45)),
    "vinyl_medical_clay": ("#a87a62", (LEATHER,), dict(rough=.42, normal=.45)),
    "vinyl_medical_olive": ("#6f7657", (LEATHER,), dict(rough=.42, normal=.45)),
}
DOC = ("Ids added by the furniture_outdoor team: roof garden cushions, cafe table, clinic upholstery. vinyl_medical sits in slot accent; the paint of a palette is a fallback only, "
       "palettes.json by_id maps it: oak vinyl_medical_petrol, graphite vinyl_medical_graphite, sand vinyl_medical_clay, olive vinyl_medical_olive.")


def lin(h): c = [int(h[i:i + 2], 16) / 255 for i in (1, 3, 5)]; return [v / 12.92 if v <= .04045 else ((v + .055) / 1.055) ** 2.4 for v in c]


def hexs(c): return "#" + "".join(f"{round(255 * (12.92 * v if v <= .0031308 else 1.055 * v ** (1 / 2.4) - .055)):02x}" for v in (min(1, max(0, x)) for x in c))


def main():
    out = {"_doc": DOC}; have = {v.get("set") for f in (ROOT / "data/materials.d").glob("textures_*.json") for v in json.loads(f.read_text()).values() if isinstance(v, dict)}
    for k, (want, sets, extra) in M.items():
        s = next((s for s in sets if s[0] in have), None); w = lin(want); tint = [v / s[2] for v in w] if s else w; tint = [v / max(1, *tint) for v in tint]
        avg = [round(v * (s[2] if s else 1), 4) for v in tint]
        out[k] = {"set": s and s[0], "tile": s[1] if s else .5, "color": hexs(tint), "rough": .9, "roughTex": 1.0, "metal": 0, "normal": 1.0, "spec": .4, "coat": 0, "coatRough": .05, "sheen": 0, "emit": None, "flags": [], "slot": None, "avg": avg, **extra}
        print(f"{k:24s} {out[k]['set']}  {out[k]['color']}  mean {avg}")
    p = ROOT / "data/materials.d/furniture_outdoor.json"; p.write_text("{\n" + ",\n".join(f"{json.dumps(k)}: {json.dumps(v)}" for k, v in out.items()) + "\n}\n")
    print(subprocess.run(["node", str(ROOT / "tools/merge-materials.mjs")], capture_output=True, text=True).stdout.strip()[:400])


if __name__ == "__main__": main()
