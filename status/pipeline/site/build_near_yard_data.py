"""Places of the goods in the building-materials yard, measured in rectified panorama views and the survey (state of the panoramas).

Local EN metres (origin of data/frames.json), bearing = compass direction of the long side (local +x of the asset), so nothing here depends on
frame B: the export converts.  (asset, e, n, bearing[, number stacked[, extra height]])"""

# ---------------------------------------------------------------- fences and boards measured again in the panoramas (local EN)
INNER = [(87.64, -61.89), (91.5, -65.4), (96.45, -70.4), (99.55, -73.25), (101.8, -75.5), (109.85, -81.9), (113.3, -83.4), (116.75, -84.7)]   # foot of the dividing fence, from the road corner to the rear fence
GATE_S = (1.27, 5.24, 7.3, 10.95, 12.4)                       # stations on it: end bay, two red leaves, red frame with braces, sheets on a grid
TALL_POSTS = [(5.3, 4.15), (7.4, 4.35), (9.4, 4.7), (12.6, 4.75)]   # station, height
GATE = [(80.84, -58.96), (86.3, -57.7)]                       # open gate leaves behind the billboard
CORNER_BOARD = dict(a=(82.02, -57.21), b=(87.40, -54.52), z=(3.11, 5.13))   # fitted over four scenes (+- 0.1 m)
INTO_YARD = dict(board=1.3, gate=.85)                         # both moved this far into the yard: today the struts of the board stand on our plot
PRECAST = [(137.9, -16.3), (141.2, -19.3), (145.3, -23.3)]    # concrete panel fence behind the open shed

W, GR, BL, PK, GY, CA = "yard_sacks_white", "yard_sacks_green", "yard_sacks_blue", "yard_sacks_pink", "yard_sacks_grey", "yard_cartons"
FI, FB = "yard_sacks_film", "yard_sacks_filmblue"
PR, PP, TE, WH, NV, G_, MA, GN, BE = (f"yard_boards_{k}" for k in ("print", "pinkprint", "teal", "white", "navy", "grey", "mauve", "green", "beige"))
P1, PL, PF = "yard_profiles", "yard_profiles_long", "yard_profiles_flat"

PLACES = [
    # in front of the shop: row of bag pallets, boards, packs under the eaves
    (GR, 123.85, -29.95, 47), (FI, 122.95, -30.90, 47), (FB, 122.25, -31.65, 47), (WH, 122.93, -34.18, 135, 2), (BE, 122.93, -34.18, 135, 1, 2), (NV, 125.0, -32.75, 47, 1),
    (NV, 131.5, -34.1, 134, 2), (TE, 131.5, -34.1, 134, 1, 2), (PK, 138.2, -39.1, 137),
    ("yard_buckets_red", 126.75, -28.1, 135), ("yard_buckets_black", 128.35, -29.45, 135), ("yard_buckets_small", 128.2, -31.7, 135),
    # open shed beside the shop
    (W, 135.0, -20.4, 49), (GY, 134.45, -21.98, 47), (GR, 133.45, -23.05, 47), ("yard_pallet", 133.4, -21.15, 47), ("yard_pallet_old", 133.4, -21.15, 51, 1, .144),
    # tower of printed packs in front of the office, hollow blocks at the inner fence
    (WH, 105.4, -62.7, 146, 1), (NV, 105.4, -62.7, 146, 1, 1), (WH, 105.4, -62.7, 145, 3, 2),
    ("yard_blocks_open", 98.64, -65.94, 132, 1), ("yard_blocks", 98.10, -66.81, 132, 2), ("yard_blocks", 97.24, -68.84, 132, 2), ("yard_blocks", 98.32, -69.05, 132, 1), ("yard_blocks_low", 98.32, -69.05, 132, 1, 1), ("yard_blocks", 99.40, -69.89, 132, 2), ("yard_blocks_open", 99.08, -67.62, 132, 1), ("yard_blocks_low", 100.40, -68.74, 132, 1),
    ("yard_blocks", 96.50, -66.05, 140, 1),
    # gravel lot: big bags, pallets, packs
    ("yard_bigbag_white", 90.9, -84.2, 40), ("yard_bigbag_green", 92.2, -83.2, 30), ("yard_bigbag_green", 93.3, -83.0, 34), ("yard_bigbag_yellow", 94.7, -83.6, 38), ("yard_bigbag_white", 91.6, -85.6, 45), ("yard_bigbag_green", 92.8, -84.7, 42), ("yard_bigbag_yellow", 94.0, -84.7, 36), ("yard_bigbag_white", 95.4, -85.0, 33),
    ("yard_bigbag_white", 92.4, -87.0, 38), ("yard_bigbag_yellow", 93.6, -86.2, 41), ("yard_bigbag_yellow", 94.8, -86.1, 35), ("yard_bigbag_blue", 96.1, -86.5, 44), ("yard_bigbag_blue", 93.1, -88.2, 39), ("yard_bigbag_blue", 94.4, -87.6, 36), ("yard_bigbag_blue", 95.7, -87.7, 42), ("yard_bigbag_white", 94.6, -88.9, 47),
    ("yard_pallet_old", 96.9, -88.0, 40, 3), ("yard_bigbag_white", 88.75, -76.50, 24), ("yard_bigbag_white", 89.10, -77.45, 30),
    (PF, 106.25, -83.55, 310, 2), (CA, 106.65, -86.82, 61.5, 2), (CA, 102.40, -87.72, 61.5, 2), (CA, 103.45, -88.85, 61.5, 3),
    # behind the office
    (BE, 112.15, -80.5, 119, 1), ("yard_blocks_low", 115.35, -82.0, 125),
]

# along the fence towards our plot, which follows the plot edge of the plan: (asset, station from its NE end, distance into the yard, turn[, number[, extra height]])
ALONG = [(FI, 16.9, .82, 2), (PF, 19.65, .98, 1, 2), (PF, 23.35, .98, -1, 2), (PF, 30.7, .98, 0, 2), (PF, 34.0, .98, 1, 1), ("yard_blocks_low", 51.0, .80, 4), (W, 5.6, .84, -3)]

# racks: fill = [(asset, level 0-3 (0 = on the foot beam), distance from the posts, shift along the rack)]; arms point 90 deg to the left of the bearing
F3 = [(PL, 0, .32, .1), (PL, 0, .86, -.3), (PL, 1, .34, .2), (P1, 1, .88, .5), (PL, 2, .34, -.2), (P1, 2, .86, .2), (PL, 3, .40, 0)]
F2 = [(PL, 0, .34, 0), (P1, 0, .88, .4), (P1, 1, .34, .5), (PL, 1, .86, -.1), (P1, 3, .36, -.3)]
I1 = [(PL, 0, .34, -.05), (PL, 0, .90, .05), (P1, 0, 1.48, .1), (PL, 1, .32, .05), (PL, 1, .88, -.05), (PL, 2, .33, 0), (P1, 2, .87, .3), (PL, 3, .34, -.05), (P1, 3, .90, .1)]
I2 = [(PL, 0, .34, .05), (PL, 0, .90, -.05), (P1, 0, 1.50, .2), (PL, 1, .34, 0), (PL, 1, .88, .05), (PF, 2, .78, 0), (PF, 3, .76, .1)]
I3 = [(PL, 0, .34, 0), (PL, 0, .90, .05), (P1, 0, 1.46, -.3), (PL, 1, .33, .05), (P1, 1, .90, -.2), (P1, 2, .34, .2), (P1, 2, .90, 0), (PF, 3, .74, -.1)]
RACKS_ALONG = [(26.8, F2), (38.5, F2), (46.5, F3), (56.0, [(PL, 0, .34, .2), (PF, 0, 1.10, .3), (PL, 1, .36, -.2), (P1, 2, .36, .3)])]                           # border fence: (station, fill)
RACKS = [
    (113.2, -68.4, 325, F3), (116.5, -73.0, 325, F2), (119.4, -77.2, 325, F2), (110.6, -64.7, 325, [(PL, 0, .34, 0), (PL, 1, .36, .3), (P1, 2, .36, .5)]),       # office wall
]
RACKS_TALL = [(101.05, -73.85, 132, I1), (103.95, -76.50, 132, I2), (106.85, -79.15, 132, I3)]                                                     # inner fence, yard side

# canopy: (bay 1 = NE end ... 6 = SW end, row 0 = rear, 1 = middle, 2 = front, [(asset, number)]); the bays come from the survey
CANOPY = [
    (1, 0, [(PR, 2)]), (2, 0, [(PR, 3), (PP, 2)]), (2, 1, [(PR, 3)]), (2, 2, [(G_, 1)]), (3, 0, [(PR, 5)]), (3, 1, [(PR, 1), (G_, 1), (GN, 1)]), (3, 2, [(G_, 1)]), (4, 0, [(PR, 4), (PP, 1)]), (4, 1, [(TE, 2), (MA, 1)]),
    (5, 0, [(NV, 1), (G_, 2), (GN, 1), (MA, 1)]), (5, 1, [(G_, 2)]), (6, 0, [(NV, 2), (PP, 3)]), (6, 1, [(TE, 2), (GN, 1)]), (6, 2, [(GN, 1), ]),
]

# single things, built into the site GLB: name -> (e, n, bearing)
SINGLES = dict(forklift_yellow=(118.85, -27.75, 318), forklift_orange=(128.6, -38.85, 56), skip=(92.6, -62.6, 125.5), ladder_frame=(95.6, -61.9, 131),                mat_shop=(129.25, -30.7, 135), mat_office=(108.6, -60.3, 60), ropes=(122.55, -28.75, 20), white_bags=(124.6, -29.15, 47), blue_bags=(121.15, -32.4, 47), pink_boards=(125.0, -32.75, 47), dotted_box=(125.75, -33.35, 47), white_bundle=(136.3, -38.5, 133), rolls=(136.5, -40.1, 42), tarp_blue=(134.9, -36.7, 130),
               tarp_red=(96.50, -66.05, 140), film_heap=(90.15, -75.50, 60), wall_things=(90.65, -72.45, 62), dark_timber=(90.75, -79.55, 163), film_white=(117.9, -78.1, 60), tarp_office=(119.2, -80.6, 50), charger=(107.3, -63.7, 146), crate=(112.55, -80.85, 119), timber=(110.8, -87.6, 94), leaning=(95.3, -91.5, 128), blue_frames=(99.4, -89.4, 135), red_stack=(98.95, -92.95, 118), debris=(101.35, -77.85, 316), red_poles=(130.4, -42.0, 152), blue_boards=(109.75, -79.0, 120), trestle_bundle=(142.2, -45.9, 30), rubble_bags=(132.5, -21.9, 60), film_shed=(134.95, -19.35, 40), offcuts=(101.4, -78.3, 132))

# single things along the fence towards our plot: name -> (station, distance, turn)
SINGLES_ALONG = dict(gate_leaf=(1.75, .30, 0), trestles=(3.05, .55, 4), tyre=(4.15, .42, 0), beam_old=(4.85, .30, 3), tarp_brown=(7.55, .88, 0), film_a=(9.05, .66, 8), tarp_orange=(10.45, .84, 0), film_b=(11.95, .62, -6), film_c=(13.5, .66, 5), film_dark=(15.6, .70, 0), pack_white=(61.6, .62, 0))

# heap of pallets at the stone wall: (e, n, height over the ground, bearing, tilt about the long side, tilt about the short side, tone, detail)
PILE = [(89.05, -72.85, .15 * i, 30 + 5 * (i % 3), 2.0 * (i % 2), -2.0 * (i % 3), "#8d7a62", 1) for i in range(5)] + [(89.05, -72.80, .78, 33, -7, 5, "#c2a67d", 0)] \
    + [(88.60, -71.15, .15 * i, 42 - 6 * i, 3.0, 2.0 * i, "#6f6353", 1) for i in range(3)] + [(88.55, -71.10, .56, 41, -17, 6, "#cdb07f", 0)] \
    + [(87.85, -73.65, .15 * i, 26 + 4 * (i % 2), 0, 2.0 * (i % 2), "#85735c", 1) for i in range(6)] + [(87.90, -73.60, .93, 24, -5, 3, "#b39772", 0)] + [(87.35, -72.70, .15 * i, 22 + 7 * (i % 2), 1.5 * (i % 2), 0, "#7b6a55", 1) for i in range(5)] + [(87.40, -72.75, .78, 27, -8, -4, "#ab8f6b", 0)] \
    + [(88.05, -69.65, .10, 58, -11, 5, "#a58d6c", 0), (86.90, -70.50, .62, 18, -24, 8, "#5c6066", 0), (86.75, -69.75, .02, 30, -4, 6, "#5f5343", 1), (86.70, -69.70, .18, 36, -9, 8, "#6b5d4a", 1), (86.80, -69.60, .36, 25, -12, 4, "#7a6953", 0), (87.30, -71.30, .05, 70, 6, -8, "#6a5c4b", 1), (87.30, -71.25, .24, 64, 12, -6, "#7d6c56", 1)] \
    + [(90.20, -73.75, .04, 48, -6, 3, "#b89c74", 1), (90.15, -73.70, .22, 40, -13, 2, "#c4a87e", 0), (92.25, -75.35, .0, 62, 0, 2, "#9b8264", 1), (92.20, -75.35, .15, 55, 3, -3, "#a58b69", 1), (92.30, -75.30, .32, 66, -7, 5, "#b0946e", 0)]
