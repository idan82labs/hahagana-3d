"""L04_more - floor 4: everything that is not a plain measurement: corrections of shared elements, room and zone limits, pieces that had to move, notes, gaps"""

SLANT_FRONT = "L04-11-w07"                       # glass front of the three offices along the N facade
FREE_ENDS = {("L04-09-w15", "b"), ("L04-11-w01", "b"), ("L04-11-w02", "a"), ("L04-11-w06", "b"), ("L04-11-w08", "b"), ("L04-04-w13", "b"), ("L04-04-w14", "a")}   # (wall id, end) set by hand: blunt corners, ends at a core pier
R6, R8 = .68, .79                                # distance chair centre - table centre at round tables with 6 / 8 seats

# ---- shared doors that page 20 (and 18, 19, 21) draws differently from common.json
DOOR_FIX = {"B-d-shelter-S": dict(hinge=[49.715, 9.279], open_to=[49.714, 8.300], note="hinge on the left as drawn on pages 18-21; common.json has it on the right")}
WALL_FIX = {"C-corr-N": dict(b=[40.741, 17.783], note="page 20 closes the gap in front of the column B-col-W (x 40.391-40.741) with the same wall; common.json ends it at x 40.391, as pages 19 and 21 do")}
DOOR_NOTES = {"L04-d-7b": dict(note="page 20 draws the opening from x 40.03 to 41.13, half a metre into the core wall B-W (face at x 40.65); moved 0.5 m west so that it ends at the core wall")}

ROOMS = [
    dict(id="L04-corridor", kind="corridor", name_he="מסדרון", seed=(35, 16.6), area_printed=73, cuts=[((23.75, 15.45), (23.75, 17.70)), ((51.925, 15.45), (51.925, 17.75))],
         label=[42.18, 16.32], area_with=[f"B-cup-{i}" for i in range(1, 8)]),
    dict(id="C-lobby-E", kind="lobby", name_he="מבואה מזרחית", seed=(52.8, 12), area_printed=25, cuts=[((51.925, 15.45), (51.925, 17.75))], label=[52.84, 10.61]),
]

FIXTURES = [dict(id="fire_cabinet", p=[23.990, 14.909], rot=270, wd=[.9, .28], uid="L04-08.fire_cabinet.1", room="L04-08",
                 note="page 20 draws an empty box 0.30 x 0.90 m with a cross; pages 19 and 21 draw the hose reel cabinet at the same place")]

# ---- printed dimensions whose ends are not wall axes or glass lines: (printed cm, first end point as in the vector layer): what they measure
DIM_NOTES = {
    (1129, 65.477, 10.183): "measured along the SE facade on the outer glass surface: from the north face of wall 3|4 to the south corner, where the glass meets the inner line of the SW facade (11.28 m here)",
    (957, 58.796, 26.627): "measured along the SE facade on the outer glass surface: from the inner face of the NE wall (y 27.136) to the north face of wall 2|3 (9.57 m here)",
    (205, 30.423, 36.634): "from the facade line of the wing to the outer face of the balcony railing (x 32.475), not to a wall axis",
    (942, 56.963, 18.117): "picked on the south face of wall 2|3 (y 18.117) instead of its axis; the axis itself is fixed by the dimension 759",
    (1370, 57.346, 2.798): "ends at x 71.049 in the south corner of the building (centre of the last post of the SW facade), not on the glazing at the height of the dimension",
    (182, .994, 13.861): "free width of the kitchenette of office 9: from the middle of the row of seats (x .994) to the west face of the glass wall (x 2.815)",
    (823, -0.0, 18.768): "ends on the axis of the shelter wall A-shelter-W (x 8.224), which is drawn thicker than the cupboard wall in front of it",
}
NOTES = [
    "Corridor: north wall axis y 17.783 on both sides of the lobbies; the raster draws both corridor walls 2 cm lower, the printed dimensions decide",
    "Wall 1|2 meets a window of the NE facade, not a pier: it runs through the reveal and ends at the frame (y 27.261)",
    "Corridor and east lobby are one space with the cupboards B-cup-*; the room polygons are closed at x 23.75 and x 51.925",
    "The assigned balcony at the end of the wing is reached from office 11 only",
    "Dashed double lines on pages 18-21 = beams or bulkheads overhead: x 8.10-8.40, y 15.30-17.50 (corridor at the west end of core A), x 15.15-17.35, y 10.495-10.745 (west lobby, between the two parts of core A) and x 21.55-22.65, y 17.61-17.86 (passage to stairs A); no height printed, not in the lists above",
    "Thin walls (drawn 5 cm) of the layouts are read as glass partitions, thick ones (10 cm) as solid partitions",
]

# ---- chairs that cannot stand where they are drawn:  office: {(x, y as in L04_data): (x, y[, rot])}
#       4: door swing; 6, 7, 9, 11: drawer units of the reception desks; 7 (32.213, ...): column; 9 (4.897, ...): free-standing wall
MOVE = {4: {(61.260, 2.540): (61.280, 2.530)}, 6: {(46.629, 7.807): (46.390, 7.822)}, 7: {(32.213, 1.450): (32.650, 1.450), (36.655, 13.187): (36.595, 13.187)},
        9: {(4.897, 8.435): (4.897, 8.455), (5.667, 15.965): (5.697, 16.010)}, 11: {(22.907, 28.049): (22.907, 27.974)}}

# ---- zones: (kind, seed point[, closing lines])
_c9 = [((2.80, 13.02), (4.13, 13.02)), ((2.80, 8.018), (4.38, 8.018)), ((7.21, 8.018), (8.42, 8.018))]
_c10 = [((2.80, 19.40), (5.80, 19.40)), ((5.80, 19.40), (5.80, 17.60))]
_c11 = [((11.38, 29.70), (15.02, 29.70)), ((15.02, 29.70), (15.02, 28.40)), ((15.02, 29.70), (16.41, 30.115)), ((26.66, 29.95), (26.69, 26.80))]
_c2 = [((51.90, 22.58), (53.21, 22.58))]
_c3 = [((57.00, 18.20), (57.00, 14.80)), ((57.00, 14.80), (58.33, 14.80))]
_c4 = [((57.179, 7.55), (57.179, 6.25)), ((57.179, 6.35), (58.90, 6.35)), ((58.90, 6.35), (58.90, 3.10))]
_c5 = [((50.983, 5.70), (50.983, 4.20))]
_c6 = [((47.20, 3.86), (47.20, 6.32)), ((47.20, 6.32), (48.92, 6.32))]
_c7 = [((32.103, 11.82), (32.103, 10.60)), ((36.14, 10.614), (37.45, 10.614))]
_c8 = [((23.84, 7.20), (23.84, 5.60))]
ZONES = {
    9: [("private", (1.5, 15.3)), ("kitchen", (1.9, 12.0)), ("private", (2.4, 8.0)), ("private", (2.4, 5.0)), ("reception", (4.5, 14.3), _c9), ("meeting", (4.6, 12.7)),
        ("lounge", (3.4, 9.0), _c9), ("open", (3.6, 4.0), _c9), ("private", (9.0, 5.5)), ("private", (13.4, 5.2)), ("open", (3.0, 1.8)), ("open", (13.2, 1.5))],
    10: [("open", (3.0, 25.6)), ("private", (2.4, 22.2)), ("private", (2.4, 21.0)), ("meeting", (4.6, 22.6)), ("reception", (4.6, 21.0), _c10), ("lounge", (3.2, 19.0), _c10)],
    11: [("private", (10.6, 28.4)), ("kitchen", (13.0, 29.4), _c11), ("lounge", (13.0, 30.4), _c11), ("private", (18.2, 31.6)), ("private", (21.8, 33.0)), ("private", (25.3, 34.3)),
         ("private", (29.4, 34.4)), ("private", (27.5, 30.4)), ("reception", (18.5, 29.6), _c11), ("lounge", (29.6, 29.2), _c11), ("meeting", (26.3, 25.9)), ("open", (28.6, 18.6))],
    1: [("private", (31.5, 23.6)), ("private", (34.6, 24.4)), ("private", (38.4, 24.4)), ("private", (41.9, 24.4)), ("private", (45.5, 24.4)), ("private", (48.0, 24.4)), ("private", (50.5, 24.4)),
        ("reception", (32.6, 19.0), [((36.07, 22.40), (36.07, 23.90))]), ("open", (45.0, 23.2), [((36.07, 22.40), (36.07, 23.90))]), ("meeting", (36.6, 18.9)), ("kitchen", (41.2, 19.2)),
        ("open", (45.6, 19.0)), ("open", (49.9, 19.0))],
    2: [("private", (53.8, 24.4)), ("private", (56.4, 24.4)), ("private", (58.7, 24.4)), ("open", (56.5, 23.2), _c2), ("reception", (52.6, 19.6), _c2), ("open", (57.3, 19.0)), ("open", (61.2, 20.6))],
    3: [("reception", (55.0, 14.4), _c3), ("kitchen", (57.4, 16.0), _c3), ("private", (60.3, 15.4)), ("meeting", (54.2, 13.2)), ("private", (58.2, 13.1)), ("open", (63.4, 14.0))],
    4: [("reception", (54.6, 7.2), _c4), ("meeting", (57.6, 7.9)), ("private", (62.7, 7.8)), ("private", (65.4, 7.9)), ("open", (64.9, 3.6), _c4), ("kitchen", (58.4, 4.4), _c4),
        ("private", (59.6, .8)), ("private", (60.5, .8)), ("private", (63.4, 2.3)), ("open", (67.4, 4.0))],
    5: [("open", (50.6, 2.6)), ("kitchen", (50.4, 5.0), _c5), ("reception", (52.8, 4.6), _c5), ("private", (53.9, .8)), ("private", (55.0, .8))],
    6: [("meeting", (43.8, 9.0)), ("open", (42.7, 3.0)), ("reception", (46.5, 6.0), _c6), ("kitchen", (47.8, 5.0), _c6), ("private", (47.0, .8))],
    7: [("kitchen", (31.7, 11.2), _c7), ("storage", (33.9, 13.4)), ("reception", (38.6, 13.6), _c7), ("open", (36.8, 6.0), _c7), ("open", (30.0, 7.9)), ("open", (30.0, 6.9)), ("open", (34.2, 6.5)),
        ("meeting", (32.2, 10.3)), ("private", (38.2, 10.2)), ("private", (38.2, 4.6)), ("private", (30.6, 2.4)), ("private", (34.0, 2.4)), ("private", (35.0, 2.4)), ("private", (38.3, 2.4))],
    8: [("reception", (19.4, 9.4), _c8), ("storage", (22.9, 8.6)), ("open", (25.4, 7.2), _c8), ("kitchen", (25.4, 12.4)), ("private", (19.3, 3.0)), ("private", (21.5, 3.0)), ("open", (26.0, 1.0))],
}

def _g(item, missing, assumed, confidence): return dict(item=item, what_is_missing=missing, what_we_assumed=assumed, confidence=confidence)


GAPS = [
    # ---- floor
    _g("Floor 4, heights of doors, partitions, cabinets", "Page 20 is a plan without a single height", "Entrance and solid doors 2.12, glass doors of the glass partitions 2.35, partitions to the ceiling, desks and cabinets as in the furniture catalogue", .6),
    _g("Floor 4, thin partitions (drawn 5 cm) and thick ones (10 cm)", "The page has no legend for wall types", "Thin = glass partition 5 cm with glass doors, thick = plasterboard 10 cm with solid doors, the same reading as on floors 3 and 6. The demising and corridor walls are drawn and entered 15 cm thick", .7),
    _g("Office 7, entrance next to core B (L04-d-7b)", "The symbol is drawn half a metre into the core wall B-W: opening x 40.03-41.13, face of the core at x 40.65. Pages 19 and 21 have a door at x 38.6-39.65", "Opening 1.10 m wide moved 0.5 m west, to x 39.50-40.60, so that it ends at the core wall; hinge on the east side, leaf opens to the corridor as drawn", .7),
    _g("Shelter of core B, south door (B-d-shelter-S)", "common.json has its hinge on the right, pages 18-21 draw it on the left", "Hinge at x 49.715 as drawn; the shared file should follow", .85),
    _g("Corridor wall of office 1 at column B-col-W", "common.json leaves a niche of 0.35 x 0.11 m between the wall and the cupboards of core B; page 20 fills it with wall", "Wall C-corr-N prolonged to x 40.741 on this floor", .9),
    _g("Beams above the corridor at core A", "Pages 18-21 draw dashed double lines (x 8.10-8.40, y 15.30-17.50; x 15.15-17.35, y 10.495-10.745; x 21.55-22.65, y 17.61-17.86) without a height", "Not modelled, described in notes_level of L04.json; they look like the lintels of the core walls (0.30 and 0.25 m thick), so a bulkhead of about 0.6 m below the slab is likely", .6),
    _g("Wall between offices 1 and 2 at the NE facade", "Its axis (x 51.847, fixed by the printed 21.42) meets the middle of a window, not a pier", "The wall runs through the reveal and ends at the window frame", .9),
    _g("Balcony at the end of the wing", "The page prints its area with the building's areas, not with an office", "It belongs to office 11: its only door is in the glass front of that office", .9),
    _g("Fire hose cabinet in office 8 (x 23.99, y 14.91)", "Page 20 draws only a crossed box 0.30 x 0.90 m, without the reel of pages 19 and 21", "Same cabinet as on pages 19 and 21", .75),
    _g("Fire hose cabinet in the cupboard B-cup-1", "Drawn on pages 18, 19 and 21, missing on page 20", "Left out as drawn (common.json removes it for this floor); it probably exists on every floor", .5),
    # ---- furniture
    _g("Desks and cabinets drawn through columns (C-col-01, 02, 03, 07, 08, 10, 11, 15, 16, 17, 19, 22)", "The furniture layer ignores the columns", "Pieces end 2 mm in front of the column and keep all other drawn edges; what is left of a strip less than 12 cm deep in front of a column (offices 9 and 11) is left out", .9),
    _g("Office 7, private room at the SW facade, desk chair at (32.21, 1.45)", "It is drawn inside column C-col-20", "Chair moved 0.44 m along its desk to x 32.65", .8),
    _g("Depth of kitchen counters", "Drawn 0.49-0.63 m deep, the catalogue has one depth of 0.65 m", "Back on the wall, front up to 16 cm further out than drawn (office 5), otherwise 6-13 cm. The exact centre of the drawn bowl is in \"sink\", v is the nearest variant", .8),
    _g("Depth of reception desks", "Drawn 0.54-0.72 m deep, the catalogue desk is 0.90 m with its counter", "The staff edge stays as drawn, the front stands 18-36 cm further out; length as drawn", .7),
    _g("Chairs behind the reception desks of offices 6, 7, 9 and 11", "They are drawn half under the desk, where the catalogue desk has a drawer unit", "Pulled back until they are free: 22 cm in office 6, 5-8 cm in the others", .8),
    _g("Reception desk of office 1", "Two chairs behind one desk 2.73 m long; the long catalogue desk has drawers where the chairs are drawn", "Small reception desk stretched to 2.73 m, both chairs fit between its drawer units", .75),
    _g("Cabinets and shelves", "Only outlines are drawn, no doors, heights or shelves", "Backed pieces 0.35-0.65 m deep: tall cabinet or wall shelf (2.1 m) scaled with \"s\" to the drawn depth, or low cabinet (0.74 m) where they stand under a window, behind desks or in front of glass", .6),
    _g("Office 7, storage room, shelves 0.73 and 0.65 m deep", "Deeper than any catalogue cabinet", "Tall cabinets with the largest scale (0.60 m deep), front 12 and 6 cm behind the drawn line", .6),
    _g("Pieces without chair and laptop beside or behind desks", "The plan does not say whether they are returns, credenzas or low cabinets", "desk_return (0.45 m class) with the drawers towards the user, low cabinets along walls", .75),
    _g("Narrow counters with half-hidden chairs in the kitchenettes of offices 5 and 9", "0.59 m deep strip next to the sink with chairs in front; no bar stool symbol", "Tables 0.74 m high with cafe chairs; they could be bars 1.05 m high", .5),
    _g("Round tables with 8 chairs (offices 7, 8, 9)", "Drawn 1.34 m in diameter with 8 chairs", "table_round_150 with 8 cafe chairs at 0.79 m from the centre: meeting chairs of the catalogue would touch each other and the leg", .75),
    _g("Round tables with 6 chairs", "Chairs drawn 0.66 m from the centre", "0.68 m, so that the catalogue chairs do not touch the table leg", .85),
    _g("Desk separators that the raster does not show (office 2 at y 19.378, office 8 at x 27.36)", "The lines are lost in the page", "Taken from the mirrored desks beside them", .8),
    _g("Zones", "The plan prints no use of the rooms inside an office", "Kind read from the furniture; limits between open areas (reception, lounge, kitchen, open desks) are straight lines set by us", .6),
]
