"""Places of the goods in the building-materials yard, measured in rectified panorama views and the survey (state of the panoramas).

Local EN metres (origin of data/frames.json), bearing = compass direction of the long side (local +x of the asset), so nothing here depends on
frame B: the export converts.  (asset, e, n, bearing[, number stacked[, extra height]])"""

W, GR, BL, PK, GY = "yard_sacks_white", "yard_sacks_green", "yard_sacks_blue", "yard_sacks_pink", "yard_sacks_grey"
PR, PP, TE, WH, NV, G_, MA, GN, BE = (f"yard_boards_{k}" for k in ("print", "pinkprint", "teal", "white", "navy", "grey", "mauve", "green", "beige"))
P1, PL, PF = "yard_profiles", "yard_profiles_long", "yard_profiles_flat"

PLACES = [
    # in front of the shop: row of bag pallets, boards, packs under the eaves
    (GR, 123.85, -29.95, 47), (W, 122.95, -30.90, 47), (BL, 122.25, -31.65, 47), (WH, 122.75, -33.75, 137, 2), (BE, 122.75, -33.75, 137, 1, 2), (NV, 125.0, -32.75, 47, 1),
    (NV, 131.35, -33.75, 134, 2), (TE, 131.35, -33.75, 134, 1, 2), (PK, 137.95, -38.75, 137), (W, 118.35, -22.65, 42),
    # open shed beside the shop
    (PK, 134.7, -20.4, 40), (W, 134.0, -21.6, 40), ("yard_pallet", 132.8, -20.9, 28), ("yard_pallet_old", 132.8, -20.9, 33, 1, .144),
    # flat packs of profiles along the fence
    (PF, 116.35, -24.95, 43, 2), (PF, 114.35, -27.95, 43, 2),
    # tower of printed packs in front of the office, hollow blocks at the inner fence
    (WH, 105.4, -62.7, 146, 1), (NV, 105.4, -62.7, 146, 1, 1), (WH, 105.4, -62.7, 145, 3, 2),
    ("yard_blocks", 98.35, -66.55, 131, 1), ("yard_blocks", 99.45, -67.65, 131, 1), ("yard_blocks_low", 100.55, -68.55, 131, 1), ("yard_blocks", 97.45, -68.05, 131, 2), ("yard_blocks", 98.55, -69.10, 131, 2), ("yard_blocks_low", 99.75, -70.15, 131, 1), ("yard_blocks", 96.55, -69.55, 131, 2), ("yard_blocks", 97.75, -70.65, 131, 2), ("yard_blocks", 98.95, -71.60, 131, 1),
    ("yard_blocks", 96.25, -67.05, 128, 1),
    # gravel lot: big bags, pallets, packs
    ("yard_bigbag_white", 90.9, -84.2, 40), ("yard_bigbag_green", 92.2, -83.2, 30), ("yard_bigbag_green", 93.3, -83.0, 34), ("yard_bigbag_yellow", 94.7, -83.6, 38), ("yard_bigbag_white", 91.6, -85.6, 45), ("yard_bigbag_green", 92.8, -84.7, 42), ("yard_bigbag_yellow", 94.0, -84.7, 36), ("yard_bigbag_white", 95.4, -85.0, 33),
    ("yard_bigbag_white", 92.4, -87.0, 38), ("yard_bigbag_yellow", 93.6, -86.2, 41), ("yard_bigbag_yellow", 94.8, -86.1, 35), ("yard_bigbag_blue", 96.1, -86.5, 44), ("yard_bigbag_blue", 93.1, -88.2, 39), ("yard_bigbag_blue", 94.4, -87.6, 36), ("yard_bigbag_blue", 95.7, -87.7, 42), ("yard_bigbag_white", 94.6, -88.9, 47),
    ("yard_pallet_old", 86.7, -71.6, 20, 7), ("yard_pallet_old", 88.0, -70.9, 52, 4), ("yard_pallet_old", 87.1, -73.2, 35, 9), ("yard_pallet", 88.7, -72.6, 14, 8), ("yard_pallet_old", 87.2, -75.0, 62, 9), ("yard_pallet", 88.8, -74.6, 38, 7), ("yard_pallet_old", 90.3, -73.8, 41, 3), ("yard_pallet_old", 90.2, -75.3, 28, 5), ("yard_pallet", 92.0, -77.3, 58, 6), ("yard_pallet_old", 90.2, -81.2, 56, 8), ("yard_pallet_old", 91.6, -80.0, 33, 6), ("yard_pallet", 96.6, -89.6, 40, 5),
    (PL, 101.4, -76.2, 312), (PL, 104.6, -81.3, 312), (PF, 104.4, -80.6, 312, 2), (PF, 107.2, -83.6, 312, 2), (G_, 102.9, -88.4, 40, 2), (G_, 106.6, -87.0, 40, 3),
    # behind the office
    (BE, 113.2, -80.7, 122, 2), ("yard_blocks_low", 115.4, -82.6, 125),
]

# racks: (e, n, bearing of the posts' line, arms point 90 deg to the left of it, [(asset, level 0-3 (0 = on the foot beam), distance from the posts, shift along the rack)])
F3 = [(PL, 0, .32, .1), (PL, 0, .86, -.3), (PL, 1, .34, .2), (P1, 1, .88, .5), (PL, 2, .34, -.2), (P1, 2, .86, .2), (PL, 3, .40, 0)]
F2 = [(PL, 0, .34, 0), (P1, 0, .88, .4), (P1, 1, .34, .5), (PL, 1, .86, -.1), (P1, 3, .36, -.3)]
F4 = [(PL, 0, .32, -.2), (PL, 0, .86, .3), (PL, 1, .32, .3), (PL, 1, .88, -.1), (PL, 2, .33, 0), (PL, 2, .87, .4), (PL, 3, .34, -.3), (PL, 3, .86, .1)]
RACKS = [
    (111.35, -31.55, 222, F2), (99.15, -45.95, 222, F3), (93.35, -52.6, 222, F2),                                                          # fence towards our plot, arms to the yard
    (113.2, -68.4, 325, F3), (116.5, -73.0, 325, F2), (119.4, -77.2, 325, F2), (110.6, -64.7, 325, [(PL, 0, .34, 0), (PL, 1, .36, .3), (P1, 2, .36, .5)]),       # office wall
    (101.65, -72.65, 132, F4), (105.0, -75.65, 132, F4), (108.4, -78.7, 132, F3),                                                          # inner fence, yard side
]

# canopy: (bay 1 = NE end ... 6 = SW end, row 0 = rear, 1 = middle, 2 = front, [(asset, number)]); the bays come from the survey
CANOPY = [
    (1, 0, [(PR, 2)]), (2, 0, [(PR, 3), (PP, 2)]), (2, 1, [(PR, 3)]), (2, 2, [(G_, 1)]), (3, 0, [(PR, 5)]), (3, 1, [(PR, 1), (G_, 1), (GN, 1)]), (3, 2, [(G_, 1)]), (4, 0, [(PR, 4), (PP, 1)]), (4, 1, [(TE, 2), (MA, 1)]),
    (5, 0, [(NV, 1), (G_, 2), (GN, 1), (MA, 1)]), (5, 1, [(G_, 2)]), (6, 0, [(NV, 2), (PP, 3)]), (6, 1, [(TE, 2), (GN, 1)]), (6, 2, [(GN, 1), ]),
]

# single things, built into the site GLB: name -> (e, n, bearing)
SINGLES = dict(forklift_yellow=(120.2, -28.4, 318), forklift_orange=(128.6, -38.85, 56), skip=(92.35, -64.0, 133), ladder_frame=(95.55, -62.1, 127), buckets_red=(126.75, -28.1, 135), buckets_black=(128.35, -29.45, 135), buckets_small=(127.9, -31.25, 140),
               mat_shop=(129.25, -30.7, 135), mat_office=(108.6, -60.3, 60), ropes=(122.55, -28.75, 20), white_bags=(124.6, -29.15, 47), blue_bags=(121.15, -32.4, 47), pink_boards=(125.0, -32.75, 47), dotted_box=(125.75, -33.35, 47), white_bundle=(136.0, -38.15, 140), rolls=(136.3, -39.55, 40), tarp_blue=(134.75, -36.35, 130),
               tarp_red=(96.25, -67.05, 128), film_heap=(89.4, -78.0, 60), film_white=(117.9, -78.1, 60), tarp_office=(119.2, -80.6, 50), charger=(107.3, -63.7, 146), crate=(112.0, -80.9, 122), timber=(111.0, -87.4, 60), leaning=(98.8, -91.2, 60), red_poles=(130.4, -42.0, 152), blue_boards=(110.4, -79.6, 122), trestle_bundle=(142.2, -45.9, 30), panel_white=(85.2, -55.9, 40), offcuts=(101.4, -78.3, 132))
