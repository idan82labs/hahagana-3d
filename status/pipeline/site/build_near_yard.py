"""Building-materials yard next door, old cemetery houses and their fences -> assets/geo/site_near_yard.glb, goods -> assets/furniture/yard_*.glb,
places of the goods -> data/instances/site_yard.json, catalogue fragment -> data/furniture.d/site_yard.json.

    python3 pipeline/site/build_near_yard.py [--only shop,hall]

Reads only data/site/*.json, data/frames.json and the ground model, so it can be run again whenever those change.
"""
import sys
from build_near_yard_lib import *
import build_near_yard_data as D, build_near_yard_fences as W, build_near_yard_goods as G, build_near_yard_houses as H



def canopy_row(bay, row):
    """middle of a board stack under the canopy: bays from the survey, row 0 at the back, 1.33 m from row to row"""
    S = [f for f in HOUSE["yard_canopy"]["free"] if f["kind"] == "board_stack"][:6]; r = S[bay - 1]["rot"]; a = math.radians(r); return S[bay - 1]["p"][0] - 1.33 * row * math.cos(a), S[bay - 1]["p"][1] - 1.33 * row * math.sin(a), r + 90


def floor_z(x, y, a, b, rot):
    c, s = math.cos(math.radians(rot)), math.sin(math.radians(rot)); return float(np.mean([gz(x + c * u - s * v, y + s * u + c * v) for u in (-a, a) for v in (-b, b)]))


def goods(k):
    """single things into the GLB, assets, their places and the catalogue fragment"""
    G.singles(k, D.SINGLES, D.SINGLES_ALONG, D.PILE, floor_z); G.export(D, canopy_row)


HOUSES = dict(shop=H.shop, canopy=H.canopy, hall=H.hall, office=H.office, store=H.store, container=H.container, cemetery=H.cemetery, ruin=H.ruin, fences=W.fences, goods=goods)


def main():
    only = sys.argv[sys.argv.index("--only") + 1].split(",") if "--only" in sys.argv else None; out = sys.argv[sys.argv.index("--out") + 1] if "--out" in sys.argv else str(ST / "assets/geo/site_near_yard.glb"); k = Kit()
    for n, f in HOUSES.items():
        if only is None or n in only: f(k)
    k.save(out)


if __name__ == "__main__": main()
