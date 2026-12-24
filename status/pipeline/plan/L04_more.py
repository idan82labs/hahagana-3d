"""L04_more - floor 4: everything that is not a plain measurement: corrections of shared elements, room and zone limits, pieces that had to move, notes, gaps"""

SLANT_FRONT = "L04-11-w07"                       # glass front of the three offices along the N facade
FREE_ENDS = {("L04-09-w15", "b"), ("L04-11-w01", "b"), ("L04-11-w02", "a"), ("L04-11-w06", "b"), ("L04-11-w08", "b"), ("L04-04-w13", "b"), ("L04-04-w14", "a")}   # (wall id, end) set by hand: blunt corners, ends at a core pier
R6, R8 = .68, .79                                # distance chair centre - table centre at round tables with 6 / 8 seats

# ---- shared doors that page 20 (and 18, 19, 21) draws differently from common.json
DOOR_FIX = {"B-d-shelter-S": dict(hinge=[49.715, 9.279], open_to=[49.714, 8.300], note="hinge on the left as drawn on pages 18-21; common.json has it on the right")}
DOOR_NOTES = {"L04-d-7b": dict(note="page 20 draws the symbol 0.4 m into the core wall B-W; opening kept where its western jamb is drawn")}

ROOMS = [
    dict(id="L04-corridor", kind="corridor", name_he="מסדרון", seed=(35, 16.6), area_printed=73, cuts=[((23.75, 15.45), (23.75, 17.70)), ((51.925, 15.45), (51.925, 17.75))],
         label=[42.18, 16.32], area_with=[f"B-cup-{i}" for i in range(1, 8)]),
    dict(id="C-lobby-E", kind="lobby", name_he="מבואה מזרחית", seed=(52.8, 12), area_printed=25, cuts=[((51.925, 15.45), (51.925, 17.75))], label=[52.84, 10.61]),
]

FIXTURES = [dict(id="fire_cabinet", p=[23.990, 14.909], rot=270, wd=[.9, .28], uid="L04-08.fire_cabinet.1", room="L04-08",
                 note="page 20 draws an empty box 0.30 x 0.90 m with a cross; pages 19 and 21 draw the hose reel cabinet at the same place")]

# ---- printed dimensions whose ends are not wall axes or glass lines: (printed cm, first end point as in the vector layer): what they measure
DIM_NOTES = {
    (1129, 65.477, 10.183): "measured along the SE facade: from the facade post at wall 3|4 to the south corner, where the glazing meets the inner line of the SW facade",
    (957, 58.796, 26.627): "measured along the SE facade: from the corner between the inner face of the NE wall (y 27.136) and the glazing to the facade end of wall 2|3",
    (205, 30.423, 36.634): "from the facade line of the wing to the outer face of the balcony railing (x 32.475), not to a wall axis",
    (942, 56.963, 18.117): "picked on the south face of wall 2|3 (y 18.117) instead of its axis; the axis itself is fixed by the dimension 759",
    (1370, 57.346, 2.798): "ends at x 71.049 in the south corner of the building (centre of the last post of the SW facade), not on the glazing at the height of the dimension",
    (182, .994, 13.861): "free width of the kitchenette of office 9: from the front of the seats to the west face of the glass wall (x 2.815)",
}
NOTES = [
    "Corridor: north wall axis y 17.783 on both sides of the lobbies; the raster draws both corridor walls 2 cm lower, the printed dimensions decide",
    "Wall 1|2 meets a window of the NE facade, not a pier: it runs through the reveal and ends at the frame (y 27.261)",
    "Corridor and east lobby are one space with the cupboards B-cup-*; the room polygons are closed at x 23.75 and x 51.925",
    "The assigned balcony at the end of the wing is reached from office 11 only",
    "Thin walls (drawn 5 cm) of the layouts are read as glass partitions, thick ones (10 cm) as solid partitions",
]

# ---- chairs that cannot stand where they are drawn:  office: {(x, y as in L04_data): (x, y[, rot])}
MOVE = {7: {(32.213, 1.450): (32.650, 1.450)}, 9: {(4.897, 8.435): (4.897, 8.455)}}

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

GAPS = []
