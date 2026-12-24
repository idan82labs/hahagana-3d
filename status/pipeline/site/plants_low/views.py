"""Boxes reserved in the atlas for the distance views (LOD2): <plant>_s0/_s1 = side views, <plant>_t = top view.  px = (w, h)"""
VIEWS = {}
HEAD = .8      # the pictures are stored brighter by 1 / HEAD and tinted with HEAD, so that gain.json can also brighten a plant
def _v(name, w, h, top=None, n=2):
    for i in range(n): VIEWS[f"{name}_s{i}"] = (w, h)
    if top: VIEWS[f"{name}_t"] = (top, top) if isinstance(top, int) else top
for q in ("lavender_a", "salvia_a", "shrub_yellow_a", "shrub_pink_a", "shrub_orange_a", "shrub_white_a", "rosemary_a", "scrub_a", "broadleaf_a", "silver_shrub_a", "shrub_gold_a"): _v(q, 176, 148, 152)
for q in ("shrub_round_a", "bougainvillea_a"): _v(q, 192, 180, 168)
_v("agapanthus_a", 160, 176, 120); _v("pennisetum_a", 176, 176, 152); _v("pennisetum_b", 176, 176, 152); _v("fescue_blue_a", 144, 104, 120); _v("grass_dry_a", 144, 148, 104); _v("grass_dry_b", 144, 148, 104); _v("reeds_a", 176, 288, 104); _v("phormium_a", 176, 160, 128); 
for q, w, h in (("plant_ficus", 120, 256), ("plant_monstera", 176, 208), ("plant_snake", 104, 224), ("plant_palm", 192, 320), ("plant_pothos", 160, 144), ("plant_trough", 224, 192)): _v(q, w, h, None, 2)
_v("plant_palm", 192, 320, 176)
