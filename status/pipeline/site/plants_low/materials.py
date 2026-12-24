"""Writes status/data/materials.d/plants_low.json (foliage materials on atlas_low).  avg = mean albedo measured on the built plants (passed in by build.py)."""
import json
from common import ROOT

def foliage(rough, trans, avg, normal=.9, spec=.5, sheen=0): return dict(set=None, atlas="atlas_low", tile=1, color="#ffffff", rough=rough, roughTex=1.0, metal=0, normal=normal, spec=spec, coat=0, coatRough=.05, sheen=sheen, emit=None, flags=["foliage", "two_sided"], alphaTest=.5, translucency=trans, slot=None, avg=avg)

MATS = {
    "fol_green": foliage(.62, .55, [.060, .085, .030]),
    "fol_grass": foliage(.62, .65, [.105, .125, .050]),
    "fol_purple": foliage(.75, .60, [.105, .085, .150]),
    "fol_yellow": foliage(.68, .60, [.230, .200, .040]),
    "fol_orange": foliage(.66, .60, [.200, .130, .030]),
    "fol_pink": foliage(.68, .65, [.250, .080, .120]),
    "fol_straw": foliage(.80, .55, [.260, .190, .090]),
    "fol_silver": foliage(.85, .35, [.260, .280, .230]),
    "fol_indoor": foliage(.50, .45, [.070, .100, .035], normal=1.0),
}


def write(avg=None):
    for k, v in (avg or {}).items():
        if k in MATS: MATS[k]["avg"] = [round(float(x), 4) for x in v]
    f = ROOT / "data/materials.d/plants_low.json"; doc = {"_doc": "Low planting and indoor plants. Atlas pictures are stored bottom-up like the tiling sets: v points up in the picture, normal +Y = +v. Vertex normals are bent outwards: do not flip them for back faces."}
    f.write_text(json.dumps({**doc, **MATS}, indent=1)); return f


if __name__ == "__main__": print(write())
