"""Street furniture, fences, walls, traffic and far landmarks around the building.  Input of survey_objects.py.

Coordinates: local EN metres.  bearing = compass bearing of the FRONT (lens side of a signal, readable side of a sign, open side of a shelter);
None = towards the nearest traffic lane (lamps).  arm = (length, bearing) of a mast arm, h = height above the ground at the pole.
Street names: the cross road at our junction is Derech Moshe in OpenStreetMap; this project calls it HaShalom (the name of its continuation north-west and
of the residential street south-east of the second junction).
How measured: positions on the 2026 ortho (8 px/m, poles by foot and shadow), masts and signals of the two junctions by casting the pixels of the
solved drone panorama "current" (camera 42.6 m above the junction) on the ground: +-0.3 m, heights +-0.3 m.
"""

# ---------------------------------------------------------------- lamps: bronze-grey tapered steel poles, curved arms, flat LED heads, h 10.5
LAMPS_DOUBLE = [  # stand in medians, two arms across the road
    (32.9, .1), (45.6, -23.5), (59.1, -49.6), (29.5, -12.2), (71.3, -74.4), (84.0, -98.5), (11.6, 29.1), (1.8, 6.2), (-.2, 49.2), (-18.0, 71.6), (-35.6, 93.6), (-54.8, 114.2), (9.0, 43.8),
    (-83.5, 136.8), (-71.8, 133.0), (-104.1, 168.2), (-123.7, 186.3), (-144.7, 207.4), (80.3, 48.0), (126.7, 11.0), (141.9, -16.6), (55.6, 41.7), (102.0, 33.7), (-21.7, -10.2), (-47.4, -29.8),
    (-81.7, -48.5), (-101.2, -64.3), (-47.9, -54.8), (215.0, -143.5), (205.1, -155.0), (243.6, -142.8), (189.5, -178.9), (169.6, -254.0), (81.2, -192.6, 8.3), (99.1, -211.8, 8.3), (117.7, -234.0, 8.5),
    (-161.2, 231.3), (-186.2, 254.0), (-207.3, 273.5), (-230.2, 295.4), (-253.2, 315.3), (135.3, -224.1), (178.9, -267.8), (190.5, -281.8), (205.2, -280.5), (215.5, -310.9), (228.0, -313.3), (243.4, -339.3), (-127.9, -83.7), (-154.2, -100.6), (-180.5, -119.0), (-233.8, -156.2)]
LAMPS_SINGLE = [  # stand at the back of the sidewalk, arm over the road
    (55.5, -2.1), (68.1, -26.1), (78.2, -52.6), (95.3, -98.5), (111.2, -133.5), (124.7, -156.9), (137.8, -178.9), (26.2, -33.2), (43.6, -59.6), (55.5, -79.8), (70.9, -109.2), (91.5, -144.0),
    (105.0, -167.5), (118.9, -190.3), (-13.4, 27.7), (-24.8, 51.0), (-41.3, 72.6), (-55.9, 92.0), (-72.9, 113.3), (23.0, 50.5), (47.9, 13.8), (156.0, -5.1), (150.5, 13.0), (-35.5, -44.0), (-2.6, -171.2), (-94.9, -203.0), (-2.9, -111.2, 9.8), (19.4, -129.3, 10.0), (40.0, -151.9, 8.0), (-19.3, -90.3, 9.7), (54.4, -133.9), (-168.4, 224.3), (-191.1, 245.9), (-215.4, 266.9), (-236.2, 286.6), (-139.0, 227.0), (-175.5, -171.2), (-192.4, -146.9),
    (-88.7, 131.0), (-110.3, 150.1), (-131.2, 171.1), (-152.7, 193.1), (-169.6, 210.1), (-192.3, 233.1), (-206.9, 248.2), (-225.9, 267.3), (136.3, -251.5), (143.5, -241.8), (160.0, -265.4), (128.8, -293.1), (239.8, -120.2, 8.0), (86.8, -170.7, 8.3), (102.5, -190.2, 8.3),
    (269.9, -228.4, 7.2), (284.2, -218.9, 7.2), (-70.0, -118.2, 7.5), (-69.9, -278.9, 6.7)]    # (e, n[, h if not 10.5])
LAMPS_DISC = [(-11.3, -25.5, 8.7), (-51.1, -10.8, 10.4), (14.2, -16.3, 7.7)]             # grey pole with a short arm and a flat round (the last one: rectangular) lamp head (e, n, h)
LAMPS_POST = [(-8.2, -82.3, 4.0), (7.1, -98.5, 3.9), (-17.3, -112.6, 3.9), (16.0, -148.8, 3.5), (-105.0, 19.0, 10.9), (-131.9, 17.0, 11.3), (-147.3, 25.4, 11.0), (-117.2, 46.2, 9.1), (-72.2, -4.2, 12.1), (-167.6, 49.6, 9.0), (128.5, -217.2, 4.5), (116.8, -200.8, 4.5),
              (172.1, -276.7, 4.5), (177.2, -284.0, 4.5), (186.2, -293.7, 4.5), (198.4, -310.3, 4.5), (211.6, -327.1, 4.5), (223.3, -289.2, 4.8), (233.2, -301.2, 4.8), (242.7, -311.7, 4.8), (251.9, -323.5, 4.8), (261.3, -334.9, 4.8), (-62.0, -268.9, 5.5), (-53.2, -286.9, 5.0)]            # single straight posts (e, n, h)

# ---------------------------------------------------------------- traffic signals: grey galvanised poles, black heads with visors, 200 mm lenses
# (e, n, bearing of the lenses, h, arm or None, note)
SIGNALS = [
    # junction Bar-Yehuda / HaShalom
    (30.6, 38.4, 60, 5.0, (3.4, 124), "for traffic from HaShalom north-east, arm over the lanes, second head at 2.5 m on the pole"),
    (22.8, 41.0, 148, 6.3, (1.9, 235), "far-side signal for Bar-Yehuda north-west bound, curved top"),
    (27.9, 40.3, 62, 3.2, None, "slip lane"),
    (34.7, 31.8, 60, 5.1, None, "left side, traffic camera (white box) on top"),
    (37.9, 19.4, 148, 5.2, (3.0, 217), "Bar-Yehuda north-west bound, right side"),
    (30.1, 4.6, 148, 5.1, (4.5, 67), "Bar-Yehuda north-west bound, left turn, second head at 2.6 m"),
    (21.8, .6, 328, 6.1, (3.4, 249), "far-side signal for Bar-Yehuda south-east bound and bus lane"),
    (6.9, -1.6, 235, 4.7, (3.5, 335), "for traffic from HaShalom south-west"),
    (7.5, -3.7, 235, 4.6, (3.8, 151), "right turn from HaShalom south-west"),
    (2.6, 6.6, 235, 5.5, None, "left side, behind the double lamp"),
    (-3.2, 25.0, 328, 5.7, (2.6, 48), "Bar-Yehuda south-east bound, right side, second head at 2.6 m"),
    (-5.2, 24.5, 328, 3.7, None, "slip lane to HaShalom south-west"),
    (9.4, 32.1, 328, 6.8, (3.6, 245), "Bar-Yehuda south-east bound and bus lane, left side, two heads on the pole at 3 m"),
    (13.5, 36.6, 148, 5.7, (1.5, 278), "far-side signal, blue diamond sign with yellow text on the arm"),
    # junction HaShalom road / residential street, 85 m south-west
    (-53.4, -34.8, 235, 5.4, (2.6, 178), "far-side head on the arm; second head at 3 m faces north-east (left turn)"),
    (-61.0, -20.0, 55, 5.0, (4.6, 160), "for traffic from the main junction, no-left-turn disc above the head"),
    (-73.1, -41.6, 55, 5.5, (2.8, 300), "far-side signal; second head at 2.7 m faces south-west"),
    (-66.0, -54.5, 235, 5.6, (4.1, 301), "for traffic from the south-west"),
    (-76.9, -27.1, 315, 5.3, None, "for traffic from HaShalom north-west"), (-80.7, -32.1, 315, 4.8, None, "right turn from HaShalom north-west"),
    (-51.2, -51.9, 138, 3.7, None, "for traffic from the residential street, left side"), (-43.8, -45.5, 138, 3.4, None, "for traffic from the residential street, right side"),
    # junction with Dvora street, 285 m south-west
    (-202.0, -111.5, 330, 5.0, None, ""), (-200.2, -116.1, 60, 5.0, None, ""), (-206.4, -115.1, 330, 3.5, None, ""), (-193.9, -111.7, 60, 5.0, (4.0, 140), ""), (-186.9, -122.4, 60, 5.0, None, ""), (-206.4, -134.5, 235, 5.0, (3.0, 300), ""), (-201.0, -144.8, 235, 5.5, (4.0, 310), ""), (-192.6, -141.2, 150, 5.0, None, ""), (-187.0, -135.7, 150, 3.5, None, ""),
    # junction Bar-Yehuda / HaKishon street (road to the stadium), 200 m south-east
    (150.8, -194.3, 330, 5.0, (4.0, 240), ""), (159.0, -203.0, 40, 5.0, None, ""), (167.7, -209.2, 40, 5.0, None, ""), (171.0, -225.6, 145, 5.0, None, ""), (178.2, -232.8, 145, 5.0, (4.0, 235), ""), (144.5, -211.2, 330, 5.0, None, ""),
    (164.9, -233.0, 145, 5.0, None, ""), (139.2, -222.0, 330, 5.5, (3.8, 60), ""), (129.6, -208.8, 235, 3.5, None, ""), (156.9, -207.0, 145, 6.2, (5.6, 225), ""), (130.9, -242.5, 290, 5.0, None, ""), (147.8, -249.3, 215, 5.0, None, ""), (145.3, -235.3, 215, 4.5, None, ""), (144.4, -242.3, 330, 4.5, None, ""),
    (243.6, -141.9, 125, 3.5, None, ""), (244.6, -144.6, 125, 3.5, None, "")]
PED_SIGNALS = [  # (e, n, bearing, h, note)
    (37.1, 28.1, 150, 3.5, "keep-right disc on top"), (40.3, 22.6, 330, 3.7, ""), (42.0, 16.6, 85, 3.2, ""), (-1.2, 21.9, 58, 2.6, ""), (-3.8, 16.2, 150, 3.1, ""), (11.4, 30.0, 238, 2.9, ""),
    (-80.8, -36.3, 150, 2.9, ""), (-70.2, -21.1, 235, 2.7, ""),
    (165.6, -215.2, 330, 3.2, ""), (171.9, -215.8, 330, 3.2, ""), (129.7, -235.9, 60, 3.2, ""), (138.6, -231.2, 150, 3.2, ""), (141.9, -237.6, 330, 3.2, ""), (152.6, -247.2, 330, 3.2, "")]
PED_BUTTONS = [(27.5, 36.2, 1.3), (34.0, 26.9, 1.4), (41.7, 13.9, 1.1), (9.8, .4, 1.8)]     # thin grey posts with a yellow push-button box

SIGNS = [  # (asset, e, n, bearing, h, text / note)
    ("sign_keep_right", 33.5, 27.1, 240, 1.2, "blue disc 0.6 m, white arrow, low pole in the refuge"), ("sign_keep_right", 11.6, 28.9, 148, 2.0, "on the double lamp"), ("sign_keep_right", 5.3, 8.7, 58, 1.2, "tip of the median"),
    ("sign_keep_right", -73.1, -41.4, 55, 1.4, ""), ("sign_keep_right", -73.8, -30.3, 45, 1.3, ""), ("sign_keep_right", -5.0, 27.5, 330, .8, "tip of the traffic island"),
    ("sign_bus_lane", 27.1, -8.2, 148, 3.0, "blue board, beginning of the bus lane"), ("sign_board_red", 21.3, 3.3, 235, 1.0, "red board 1.4 x 0.35 m with white lettering at the end of the median railing"),
    ("sign_board_yellow", 43.6, -59.6, 330, 3.2, "yellow board 0.9 x 1.1 m on the lamp"), ("sign_board_red", 29.5, -12.2, 330, 3.2, "dark-red advertising board 1.2 x 1.5 m with white lettering on the double lamp"), ("sign_board_red", 59.1, -49.6, 330, 3.0, "red board 0.9 x 1.2 m on the double lamp"), ("sign_board_red", 71.3, -74.4, 330, 3.0, "red board 0.9 x 1.2 m on the double lamp"), ("sign_board_dark", 45.6, -23.5, 330, 3.0, "black-backed board 1.2 x 1.4 m on the lamp"), ("sign_warning", -55.1, -12.2, 55, 3.0, "white board with a black exclamation mark"),
    ("sign_street_name", -2.9, 20.5, 330, 2.5, "דרך משה"), ("sign_street_name", -68.2, -54.8, 30, 2.3, "דרך השלום"), ("sign_street_name", -72.2, -19.2, 70, 2.5, "דרך השלום"), ("sign_plate", -14.4, 15.8, 60, 2.9, "no-stopping plate"), ("sign_plate", 12.5, -109.6, 330, 2.7, "small blue and white parking plate"),
    ("sign_direction", 215.4, -119.0, 133, 5.2, "direction board 1.9 x 1.3 m on two grey posts behind the cemetery wall, faces the roundabout; grey back towards our building"),
    ("sign_parking_disabled", -63.2, 88.6, 315, 2.2, "Target 5 forecourt, at the end of the two disabled bays"), ("sign_parking_disabled", -67.7, 85.1, 315, 2.2, "Target 5 forecourt"),
    ("sign_totem", -76.3, 105.6, 315, 2.2, "dark-blue panel 0.5 x 0.2 m with a red square and a white A, shows the way to entrance A of Target 5"), ("sign_gantry", 186.4, -194.0, 330, 7.5, "lattice sign gantry over the road to the stadium"),
    ("billboard_pole", -91.0, 124.0, 150, 13.0, "event hall sign: black board 5 x 2.5 m, white lettering הינומה, single steel post")]

STREET = [  # (asset, e, n, bearing, extras)
    ("bus_shelter", 25.2, -35.7, 62, dict(size=[4.5, 2.0, 2.6], note="white flat roof on a dark steel frame, bench, glass back")), ("bus_shelter", -42.0, -4.7, 145, dict(size=[4.4, 1.9, 2.6], note="white roof, dark frame")),
    ("bus_shelter", 2.4, -117.2, 42, dict(size=[4.3, 1.9, 2.4], note="white flat roof on a dark steel frame, glass back, advertising panel at the south-east end, bench")), ("bin_litter", .2, -114.6, 42, dict(h=1.0, note="square dark-brown bin")),
    ("bench", 21.4, -30.2, 62, {}), ("bench", 22.5, -32.1, 62, {}),
    ("kiosk_wood", -56.3, -58.8, 50, dict(size=[2.4, 2.4, 2.9], note="small timber booth with a red tile roof under the olive trees")),
    ("utility_cabinet", 6.3, 36.5, 230, dict(size=[.9, .5, 1.8], note="signal controller, white")), ("utility_cabinet", -59.9, -17.8, 160, dict(size=[1.1, .5, 2.2], note="white")), ("utility_cabinet", -58.6, -16.8, 160, dict(size=[.7, .5, 2.1], note="white")),
    ("bin_recycling", -18.2, -96.2, 60, dict(size=[1.4, 1.3, 1.4], variant="green")),
    ("planter_hex", -37.1, -43.5, 0, dict(size=[2.2, 2.2, .8], note="hexagonal concrete planter with an olive")),
    ("power_mast_lattice", -2.5, -88.8, 40, dict(h=10.5, note="square steel lattice, 0.6 m base, three insulators")), ("power_mast_transformer", -64.5, -20.2, 40, dict(h=15.7, note="square steel lattice, base 1.1 m, transformer 1.2 m at 6.5 m, two rows of insulators")),
    ("pole_wood", -77.8, -25.9, 0, dict(h=10.7, note="wooden pole with a street lamp, wires to the lattice mast")), ("pole_wood", 126.9, -94.3, 0, dict(h=10.1, note="cemetery: round grey wooden pole, 2 m cross arm (rot = along the arm: 66) with three brown insulators")), ("pole_wood", 96.5, -48.7, 0, dict(h=6.4, note="yard: square concrete-grey pole with a small meter box at 3 m, one thin cable to the hall")),
    ("pole_wood", -12.2, -104.3, 0, dict(h=7.4, note="electricity pole of the residential street, cables to the lattice mast and to the houses")), ("utility_cabinet", -20.5, -90.0, 42, dict(size=[.9, .5, 2.2], note="grey meter cabinet")),
    ("skip_container", 94.0, -63.6, 136, dict(size=[2.4, 6.0, 1.5], variant="blue", note="open dark-blue roll-off skip full of rubble and film")), ("forklift", 136.9, -42.0, 148, dict(size=[1.3, 2.7, 2.2], variant="yellow", note="forks point away from the hall")),
    *[("flag_pole", e, -123.7, 0, dict(h=5.0, note="south corner of the ambulance station")) for e in (36.9, 37.7, 38.5)],
    ("pole_wood", 251.0, 303.0, 0, dict(h=10.0)), ("pole_wood", 343.7, 287.5, 0, dict(h=10.0)), ("pole_wood", 350.0, 210.0, 0, dict(h=10.0)), ("pole_wood", 364.0, 133.6, 0, dict(h=10.0)), ("rail_signal", 210.7, 302.0, 140, dict(h=8.0)),
    ("rail_gantry", 295.0, 206.0, 40, dict(size=[18.4, .6, 7.0], note="from (289,199) to (301,213), beside the track")),
    ("water_valves", 65.6, -108.4, 60, dict(size=[4.0, 1.4, 1.3], note="white water-main valves and pipe bends on a concrete slab")), ("water_valves", -17.5, 36.0, 40, dict(size=[2.2, .8, 1.1], note="blue pipes with red valves beside the first planter of Target 5")),
    ("water_valves", -58.4, 88.2, 45, dict(size=[1.4, .6, 1.0], note="red fire-brigade connection beside the planter of Target 5")), ("barrier_boom", -74.4, 94.7, 42.6, dict(size=[.35, 8.5, 1.1], note="access to the forecourt of Target 5: two dark-grey posts 0.35 x 0.3 x 1.1 m at (-71.6,97.8) and (-77.3,91.6), white boom 0.1 m with red bands and reflectors at 0.95 m")),
    ("sign_plate", 55.4, 27.8, 242, dict(h=2.9, note="lane sign, blue square plate 0.6 x 0.6 m with white border and white lane lines, the left lane merging")), ("post_steel", 70.1, -30.6, 0, dict(h=4.5, note="bare grey steel post behind the sidewalk railing, thin cable from the top")), ("hydrant", -16.2, 36.1, 0, dict(h=1.2, note="green column, red head with two hose outlets")), ("hydrant", 13.1, -15.3, 0, dict(h=1.8, note="red column and head, two hose outlets")), ("hydrant", -36.4, -38.0, 0, dict(h=1.8, note="on the planted tip of the traffic island: thick green column, red head")), ("hydrant", 90.2, 182.2, 137, dict(h=1.0, note="red")),
    ("pergola_fan", -8.4, -110.9, 50, dict(size=[4.4, 3.2, 2.8], note="fan-shaped roof of dark slats on six dark steel posts, bench with a low table below")), ("pergola_fan", -4.0, -114.8, 20, dict(size=[4.4, 3.2, 2.8], note="fan-shaped roof of dark slats on six dark steel posts, bench with a low table below")), ("pergola_fan", 17.3, -135.3, 75, dict(size=[4.2, 2.8, 2.8], note="fan-shaped roof of dark slats on six dark steel posts, bench with a low table below")), ("pergola_fan", 21.0, -139.0, 60, dict(size=[4.2, 2.8, 2.8], note="fan-shaped roof of dark slats on six dark steel posts, bench with a low table below")),
    ("metronit_station", 177.1, -248.0, 232, dict(size=[4.8, 1.9, 3.0], note="station canopies of the bus rapid transit, white flat roof on steel, glass back, 0.3 m platform")), ("metronit_station", 187.2, -261.8, 232, dict(size=[9.3, 1.9, 3.0])),
    ("metronit_station", 186.7, -276.7, 52, dict(size=[9.6, 1.7, 3.0])), ("metronit_station", 197.0, -290.3, 52, dict(size=[8.6, 1.7, 3.0])), ("bus_shelter", 196.1, -249.8, 232, dict(size=[4.0, 2.0, 2.6], note="white flat roof")), ("bus_shelter", 181.0, -289.8, 52, dict(size=[4.4, 1.6, 2.6], note="white flat roof")),
    ("bus_shelter", -242.6, -146.8, 145, dict(size=[4.8, 1.7, 2.6], note="white flat roof")), ("power_mast_transformer", -200.0, 284.4, 40, dict(h=13.0, note="steel lattice mast with transformer on the sidewalk")),
    ("canopy", 116.2, -221.3, 0, dict(size=[2.5, 5.0, 2.8], note="turquoise shade over disabled bays")), ("canopy", 118.6, -223.7, 0, dict(size=[2.5, 5.0, 2.8])),
    *[("umbrella_white", e, n, 0, dict(size=[3.6, 3.6, 2.8])) for e, n in [(-146.7, 145), (-143.3, 143.4), (-148, 139.3), (-145.9, 137.4), (-143.3, 134.8), (-141.3, 132.5), (-135, 133), (-131.9, 134.1), (-136.3, 130.2), (-131.9, 127.8), (-133.7, 125.7), (-129, 131.2), (-129, 128.9), (-135.5, 122.3), (-141, 127.8)]],
    ("pavilion_round", -139.7, 138.5, 0, dict(size=[6.4, 6.4, 3.4], note="bar of the event hall terrace, white round roof with a yellow ring")), ("pavilion_round", -107.1, 101.8, 0, dict(size=[6.2, 6.2, 3.4], note="white round roof with a yellow ring")),
    *[("skip_black", e, n, b, dict(size=[3.0, 1.8, 1.5])) for e, n, b in [(136.3, 38.3, 60), (137, 33.3, 40), (141.8, 29.5, 45), (136.9, 27.4, 40), (146.6, 26.6, 50)]],
    ("barrel_canopy", -188.5, 120.0, 45, dict(size=[9.0, 5.0, 3.6], note="dark-green barrel canopy over the car-park entrance")),
    ("concrete_slab", 283.7, -43.0, 0, dict(size=[3.3, 8.0, .4])), ("concrete_slab", 283.0, -10.0, 0, dict(size=[3.6, 14.0, .4])), ("concrete_slab", 83.0, 102.5, 35, dict(size=[4.6, 3.4, .3])),
    ("rock_pile_white", 114.2, 44.5, 0, dict(size=[6.0, 4.0, 1.0], note="limestone rubble")), ("rock_pile_white", 118.7, 41.2, 0, dict(size=[4.0, 3.0, .8])), ("rock_pile_white", 165.0, -19.0, 0, dict(size=[7.0, 5.0, 1.0])),
    ("manhole_shaft", 156.8, 153.0, 20, dict(size=[1.6, 1.6, 1.9], note="round concrete shaft, light grey to white, cover slab 0.25 m thick and 5 cm wider than the shaft, open hole 0.6 m off the centre")),
    ("manhole_shaft", 156.6, 150.1, 20, dict(size=[1.3, 1.3, 1.1], note="lower shaft beside it; in 2026 under the shrub at (154,148.5)")), ("manhole_shaft", 173.4, 138.5, 27, dict(size=[1.6, 1.6, 1.9], note="same as the first, north half under a shrub")),
    ("manhole_shaft", 163.9, 241.7, 0, dict(size=[1.3, 1.3, 1.0], note="same kind")), *[("sheets_fallen", e, n, b, dict(size=[w, l, h], note=t)) for e, n, b, w, l, h, t in
     [(169.5, 171.8, 37, 1.1, 7.5, .3, "west end of f_old_e"), (125.0, 171.0, 116, .9, 7.2, .3, "toppled hoarding"), (131.0, 167.0, 139, 1.5, 4.3, .4, "toppled hoarding"), (134.6, 164.5, 118, .6, 4.0, .3, "toppled hoarding"),
      (152.1, 157.4, 92, 2.0, 4.6, .15, "sheets lying flat"), (165.2, 151.6, 38, 1.5, 2.6, .6, "crumpled sheets"), (142.4, 181.9, 126, .7, 2.6, .5, "slipped sheet of f_old_d")]],
    ("roundabout_island", 230.5, -133.4, 0, dict(size=[13.0, 13.0, .4], note="dry grass and low shrubs")),
    ("shade_sail", -137.5, -153.3, 60, dict(size=[9.0, 7.5, 3.5], variant="blue")), ("shade_sail", -165.3, -163.3, 60, dict(size=[8.0, 4.5, 2.6], variant="blue", note="tarpaulin over a yard")), ("shade_sail", -15.5, -257.3, 35, dict(size=[4.5, 3.6, 2.6], variant="green", note="tarpaulin over a terrace")), ("shade_sail", -104.5, -281.0, 20, dict(size=[9.0, 11.0, 4.0], variant="green_purple", note="playground")), ("shade_sail", -206.5, -52.5, 20, dict(size=[14.0, 15.0, 4.5], variant="green_purple_grey", note="playground, four sails")), ("shade_sail", -88.3, -199.1, 3, dict(size=[4.2, 8.0, 3.0], variant="green"))]

# ---------------------------------------------------------------- fences and walls: (id, kind, h, material, path, note)
FENCES = [
    # old site hoardings in the scrub north-east of the loop road (d and e: the fallen sheets are also in the street list as sheets_fallen)
    ("f_old_a", "corrugated", 2.0, "corrugated_white", [(19.5, 112.6), (24.5, 117.2), (29.1, 121.1), (33.7, 125.4), (39.8, 131.6), (44.6, 136.3), (52.5, 143.6), (57.0, 148.3), (61.5, 153.0)], "old site hoarding on the north lot: light-grey sheets with horizontal ribs between grey steel posts 0.2 m wide every 2.8 m, posts 0.3 m higher than the sheets, some sheets dented, scrub on both sides"),
    ("f_old_g", "corrugated", 1.5, "corrugated_white", [(61.5, 153.0), (69.0, 160.9), (71.2, 163.3), (73.3, 165.9), (76.2, 168.8), (80.0, 172.2), (82.6, 175.2), (86.4, 179.6), (88.2, 181.5), (91.5, 184.7)], "same hoarding, sheets leaning or slipped down between the posts, loose rails and sheets in the grass 1 to 2 m to the north-west"),
    ("f_old_j", "corrugated", 2.0, "corrugated_white", [(91.5, 184.7), (96.4, 190.2), (98.6, 189.6)], "upright end of the same hoarding under the eucalyptus trees, last sheet white"),
    ("f_old_b", "corrugated", 2.0, "corrugated_white", [(6.5, 101.5), (11.5, 105.5)], "short piece of the same hoarding"),
    ("f_old_c", "corrugated", 2.0, "corrugated_white", [(117.0, 199.9), (126.2, 207.3), (133.4, 214.0), (141.5, 223.0), (147.2, 229.2), (153.4, 235.7), (159.5, 242.2), (164.9, 248.0), (170.7, 254.5), (178.0, 255.0)], "same kind of hoarding"),
    ("f_old_d", "corrugated", 1.6, "corrugated_white", [(128.3, 192.0), (135.8, 186.9), (143.0, 181.6), (150.5, 176.0), (158.2, 170.8)], "same kind of hoarding, leaning"),
    ("f_old_e", "corrugated", 1.6, "corrugated_white", [(171.9, 175.0), (180.6, 179.3), (189.2, 183.5)], "same kind of hoarding, white sheets, posts 0.4 m higher; the sheets of the west end lie on the ground"),
    ("f_old_f", "corrugated", 1.8, "corrugated_white", [(192.0, 188.3), (198.8, 183.4), (207.0, 177.5), (211.5, 174.2), (223.1, 165.8), (226.8, 162.6), (221.7, 152.6)], "same kind of hoarding, partly under trees"),
    ("f_old_h", "corrugated", 1.7, "corrugated_white", [(198.5, 143.4), (193.5, 138.0), (194.6, 133.5), (197.3, 128.0), (200.4, 122.5), (205.2, 115.2), (214.7, 109.2), (225.1, 102.1), (236.5, 94.3), (245.8, 87.8), (248.8, 85.7), (264.5, 78.0)], "pure white sheets, seen from the offices as a bright band in the scrub, long parts behind shrubs, thin posts 0.5 m higher"),
    ("f_old_i", "corrugated", 1.8, "corrugated_white", [(200.4, 123.8), (203.5, 127.6)], "short side piece"),
    ("f_hashalom_loop", "corrugated", 2.0, "corrugated_white", [(-17.5, 111.6), (-14.0, 107.6), (-8.0, 99.5), (-3.5, 93.6), (0.5, 89.0), (7.5, 80.3), (12.6, 72.6), (17.4, 66.2), (23.6, 58.2), (29.8, 50.9), (31.4, 49.9), (38, 49.8), (46, 51.5), (56, 56), (64, 57.8), (72, 58.2), (80, 57.3), (86, 55.5), (91, 53.5), (96, 49.5), (101, 45.5), (108, 38.5), (115, 31), (122, 24),
        (127, 18.5), (131, 16.3), (136, 15.3), (145.7, 16.1), (150, 15), (154, 12), (157, 9), (158.5, 5), (159.2, 0), (158.7, -5.4), (160.6, -11), (156, -15.4), (152.7, -17), (149.6, -21)],
     "white corrugated sheet fence behind the outer sidewalk of the loop road, posts every 2.5 m on the inner side, a few blue sheets, graffiti spots; behind it scrub and the eucalyptus grove"),
    ("f_yard_nw", "corrugated", 2.2, "corrugated_white", [(129.2, -9.7), (117.3, -23.4), (102.9, -40.7), (97.3, -46.8), (91.9, -51.8), (88.8, -54.4), (84.6, -55.9), (80.1, -57.9)], "yard fence on our south-east border: white and pale-blue ribbed sheets 1 m wide in blocks, slightly uneven tops, steel posts on the yard side. At the road corner the real fence steps up to 3 m back round the third billboard; here it follows our border"),
    ("f_yard_se", "corrugated", 3.0, "corrugated_blue", [(141.8, -58.1), (134.4, -65.6), (130.2, -69.5), (127.1, -72.9), (124.1, -76.3), (121.6, -78.7), (117.0, -83.3), (106.0, -89.2), (100.0, -92.5), (95.8, -95.0)], "blue-grey sheets on a dark steel frame, frame visible from the yard side"),
    ("f_yard_gate", "gate_swing", 2.2, "metal_black", [(83.0, -57.6), (86.3, -60.5)], "open gate leaf at the road corner of the yard: black steel frame with bars and mesh"),
    ("f_yard_inner", "corrugated", 2.4, "corrugated_grey", [(88.9, -61.9), (92.3, -65.2), (96.6, -69.4), (102.0, -74.4), (108.0, -78.9), (115.5, -83.6)], "fence between the asphalt yard and the higher gravel lot: first 1.2 m black frame with grey sheets, then 5 m dark-red ribbed sheets (old gate), then grey-white sheets, half hidden behind racks with profiles on both sides"),
    ("f_sidewalk_ne", "railing_picket", 1.1, "steel_painted_dark", [(80.7, -58.2), (83.2, -63.6), (85.2, -68.6), (87.3, -75.0), (89.3, -81.0), (92.0, -87.5), (93.9, -92.0), (95.2, -96.0), (96.7, -100.0), (98.0, -104.0), (99.1, -108.0), (100.0, -111.3)], "dark steel guard railing on the coping of the stone wall at the back of the Bar-Yehuda sidewalk, from our south corner to the bridge parapet; our plot itself has none (open to the plaza)"),
    ("f_bridge_ne", "railing_picket", 1.0, "steel_painted_green", [(100.9, -116.9), (105.9, -126.3), (115.0, -141.8), (126.4, -161.3), (137.6, -177.8), (149.9, -194.6)], "dark-green railing on top of the concrete parapet (base = parapet top, see walls)"),
    ("f_bridge_sw", "railing_picket", 1.0, "steel_painted_green", [(80.6, -124.9), (95.6, -152.0), (106.8, -171.6), (119.2, -190.4), (137.9, -226.9)], "dark-green railing on top of the concrete parapet"),
    ("f_median_se_ne", "railing_picket", 1.1, "steel_painted_dark", [(29.0, 5.4), (32.7, -1.1), (39.4, -13.9), (47.0, -28.8), (57.2, -48.5), (62.2, -57.9), (69.3, -70.1), (80.7, -91.7), (90.5, -110.9)], "railing in the planted median between the bus lanes and the north-west bound carriageway"),
    ("f_median_se_sw", "railing_picket", 1.1, "steel_painted_dark", [(21.4, 2.9), (27.5, -8.0), (35.4, -22.7), (43.1, -37.5), (47.9, -46.9)], "railing at the bus-lane side of the planted median south-west of the bus lanes"),
    ("f_median_nw", "railing_picket", 1.1, "steel_painted_dark", [(7.0, 35.3), (2.5, 41.9), (-1.9, 48.7), (-6.5, 55.2), (-12.4, 63.3), (-18.4, 71.3), (-24.7, 79.1), (-30.9, 86.9), (-37.5, 94.5), (-44.0, 102.1), (-50.6, 109.6), (-57.4, 117.0), (-62.9, 122.8), (-69.2, 129.2), (-86.0, 146.4), (-106.8, 168.0), (-118.4, 180.1), (-127.6, 189.6), (-145.9, 208.0)], "railing on the south-west edge of the planted median between the two bus lanes, north-west of the junction"),
    ("f_t5_kerb", "railing_scallop", 1.0, "steel_painted_dark", [(-12.3, 33.0), (-16.7, 40.6), (-22.6, 48.6), (-27.8, 55.7), (-35.3, 65.7), (-42.9, 75.6), (-50.3, 85.7), (-57.8, 95.7), (-65.3, 105.8), (-69.3, 110.5), (-73.2, 113.8)], "new guard railing along the kerb in front of Target 5: dark steel, panels 2 m with scalloped arcs"),
    ("f_t5_ramp", "railing_pipe", 1.0, "steel_painted_dark", [(-55.5, 88.3), (-53.9, 86.1), (-52.3, 83.2), (-50.9, 80.3), (-49.6, 77.4), (-49.0, 75.4), (-48.0, 73.9), (-46.6, 72.3), (-45.8, 71.2)], "tube handrail of the ramp between the sidewalk and the forecourt of Target 5"),
    ("f_t5_planter", "railing_picket", 1.0, "steel_painted_dark", [(-75.5, 105.1), (-72.1, 100.8), (-70.4, 101.7), (-66.8, 98.8), (-68.4, 97.0), (-61.7, 90.8), (-59.0, 88.7), (-57.6, 86.7), (-58.1, 83.6), (-53.2, 79.1), (-50.5, 77.0)], "vertical bars, stands on the wall of the long planter, on the side of the forecourt"),
    ("f_t5_lot", "railing_picket", 1.2, "steel_painted_dark", [(-44, 3.2), (-26, 10.5)], "railing of the new paved lot south-west of Target 5"), ("f_t5_lot_end", "railing_picket", 1.2, "steel_painted_dark", [(-43.3, 10.6), (-35.9, 3.3)], ""),
    ("f_police_nw", "railing_picket", 1.9, "steel_galv", [(24.0, -47.8), (17.9, -52.5), (10.9, -57.8), (4.7, -63.2), (-1.5, -68.9), (-9.3, -75.2)], "grey steel picket panels between cream stone piers (0.6 x 0.4 m) every 6 m, on a low light wall; ten slim cypresses in a white-pebble bed in front of the western half; red and white kerb of the fire yard along it"),
    ("f_police_sw", "railing_picket", 1.9, "steel_galv", [(-2.2, -84.3), (-.6, -86.6), (1.0, -88.6), (3.4, -91.2)], "same fence towards the residential street, flags on the piers, pedestrian gate"),
    ("f_police_gate", "gate_sliding", 1.9, "steel_galv", [(-9.3, -75.2), (-6.6, -78.9), (-4.0, -82.0)], "sliding gate in front of the parking court, shown closed; 2.5 m gap for pedestrians south of it"), ("f_fire_bar", "gate_bar", 1.0, "metal_white", [(-9.6, -75.0), (-13.7, -72.2)], "long white sliding barrier across the entrance of the fire yard"),
    ("f_station_ne", "mesh_on_wall", 2.2, "fence_mesh", [(44.3, -85.4), (40.7, -78.3), (37.1, -71.4), (33.0, -62.6), (27.1, -50.7), (25.6, -47.2), (23.5, -43.5)], "back of the station yards towards the Bar-Yehuda slope: dark mesh on a 0.5 m concrete wall, half hidden by shrubs"),
    ("f_corner_rail", "railing_picket", 1.0, "steel_painted_dark", [(20.7, -28.1), (15.5, -20.8)], "dark railing at the back of the sidewalk, next to the bus shelter"),
    ("f_hashalom_rail", "railing_pipe", 1.0, "steel_galv", [(-59.8, -15.3), (-55.0, -12.2), (-50.9, -9.2), (-48.4, -6.8), (-47.1, -5.0)], "two horizontal pipes on posts behind the sidewalk, ends at the bus shelter"),
    ("f_hst_ne", "railing_picket", 1.1, "metal_brown", [(-106.1, 5.4), (-112.9, 12.3), (-121.5, 21.3), (-126.0, 30.3), (-136.1, 42.1)], "brown picket railing at the back of the north-east sidewalk of HaShalom street, partly overgrown"),
    ("f_cemetery_nw", "corrugated", 1.9, "corrugated_blue", [(167.5, -32.0), (173.0, -26.9)], "pale-blue sheets on wooden posts between the cemetery and the scrub, two sheets missing before the next part, bushes grow through it"),
    ("f_cemetery_nw_b", "corrugated", 1.9, "corrugated_blue", [(175.0, -25.0), (180.4, -19.2), (187.5, -12.3), (193.7, -6.2), (199.6, -.4), (210.0, 11.0)], "same fence, uneven tops, some sheets bent"),
    ("f_s_yard", "corrugated", 2.0, "corrugated_grey", [(-3.4, -129.0), (-9.2, -123.3)], "light-grey sheets in front of the first garden behind the bus shelter"), ("f_s_garden", "wood_and_mesh", 1.8, "wood_fence", [(13.5, -140.6), (7.2, -134.2)], "dark horizontal timber slats on a 0.5 m stone base"),
    ("f_dirt_road", "mesh", 1.8, "fence_mesh", [(188, 260), (213, 240), (226, 230), (240, 222), (252, 215), (270, 200), (285, 189), (310, 171)], "rusty mesh fence along the dirt road"),
    ("f_lot_e", "corrugated", 2.2, "corrugated_blue", [(276, 73), (300, 98), (340, 140)], "blue sheets, north-west side of the levelled lot"),
    ("f_road_ne", "mesh", 1.6, "fence_mesh", [(-110, 196), (-66, 153), (-43, 129.5), (-27, 113.5)], "behind the sidewalk north-west of the junction, overgrown"),
    ("f_nw_a", "corrugated", 2.0, "corrugated_grey", [(-107.1, 193.4), (-88.5, 202), (-67.3, 212.2)], ""), ("f_nw_b", "corrugated", 2.2, "corrugated_white", [(-160, 246), (-144, 268)], ""),
    ("f_nw_c", "corrugated", 2.0, "corrugated_grey", [(-139, 227), (-124, 236), (-95, 235)], ""), ("f_nw_d", "corrugated", 2.0, "corrugated_grey", [(-139, 227), (-107, 194)], ""), ("f_nw_e", "corrugated", 2.0, "corrugated_white", [(-73, 225), (-51, 222)], ""),
    ("f_houses_street_w", "stone_and_reed", 1.8, "stone_beige", [(-91.5, -41.5), (-90.8, -35.0), (-90.2, -33.0), (-91.5, -28.5), (-95.0, -23.5), (-99.0, -20.5), (-103.5, -15.5), (-106.5, -10.8), (-110.5, -7.5), (-116.0, -1.5), (-121.6, 3.0), (-127.0, 7.2), (-130.5, 10.5), (-135.2, 15.0), (-137.0, 17.0), (-142.8, 22.0)], "garden walls of the terraced houses along HaShalom: 0.8 m stone with reed or timber screens above"),
    ("f_houses_s1", "stone_wall", 1.1, "stone_cream", [(-55.8, -58.7), (-53.1, -62.3), (-48.1, -67.1), (-40.6, -73.4), (-38.0, -75.2)], "garden wall of the first houses across the residential street: cream breeze blocks on a stone base, olives and jasmine behind"),
    ("f_houses_s1b", "wood_and_mesh", 1.7, "wood_fence", [(-38.0, -75.2), (-34.0, -78.1), (-30.1, -80.8)], "weathered timber and reed fence, ends at the driveway"), ("f_houses_s1d", "wood_and_mesh", 1.6, "wood_fence", [(-27.6, -82.8), (-24.8, -86.4), (-20.5, -90.5)], "same south-east of the driveway, hidden by an overgrown hedge"),
    ("f_houses_s1c", "stone_and_reed", 1.5, "stone_beige", [(-27.5, -96.5), (-34.5, -100.0)], "plot border, overgrown"),
]
WALLS = [
    ("w_fire_nw", "wall_with_railing", 1.9, "stone_cream", [(-3.8, -22.4), (-9.0, -25.3), (-14.6, -27.9), (-18.0, -29.9), (-22.5, -33.0), (-23.5, -37.0), (-21.1, -40.1)], "fire station towards HaShalom: cream piers 0.6 x 0.6 x 2.0 m every 5.5 m, 0.8 m wall and light-grey picket panels between them, ivy and grey-green shrubs in front"),
    ("w_fire_drive", "wall_with_railing", 1.9, "stone_cream", [(-3.8, -22.4), (-0.7, -24.1), (2.0, -25.7), (4.7, -28.3), (6.4, -28.2)], "same along the drive, piers every 3 m, ends at the gate pier"),
    ("w_fire_gate", "gate_sliding", 1.7, "metal_white", [(6.4, -28.2), (12.6, -25.8)], "light-grey sliding gate, 6.6 m"),
    ("w_fire_ne", "plastered_wall", 1.7, "stone_cream", [(23.5, -43.5), (21.4, -39.6), (18.5, -33.4), (15.6, -27.7), (13.1, -23.0), (11.2, -18.9), (9.1, -14.7)], "plastered wall with a white coping between the fire yard and the green strip along Bar-Yehuda; blue and white kerb and a red fire hose cabinet on the yard side; ends at the junction sidewalk"),
    ("f_fire_side", "railing_picket", 1.8, "steel_painted_dark", [(-21.1, -40.1), (-19.3, -41.4)], "garden gate between the wall and the building"),
    ("w_police_se", "plastered_wall", 2.2, "stone_cream", [(29.5, -69.0), (16.3, -79.2), (4.6, -89.0)], "wall between the police yard and the ambulance station"), ("w_drive", "planter_wall", 1.0, "stone_beige", [(5.0, -89.6), (15.0, -99.4)], "double wall 0.6 m wide with planting between the ambulance drive and the two service huts"),
    ("w_bridge_ne", "parapet", .95, "concrete_light", [(126.4, -161.3), (137.6, -177.8), (149.9, -194.6)], "continues `bridge.parapets.parapet_n` of ground.json towards the next junction"),
    ("w_bridge_sw", "parapet", .95, "concrete_light", [(106.8, -171.6), (119.2, -190.4), (137.9, -226.9)], "continues `bridge.parapets.parapet_s` of ground.json"),
    ("w_yard_stone", "retaining", 2.3, "stone_beige", [(80.7, -58.2), (83.2, -63.6), (85.2, -68.6), (87.3, -75.0), (89.3, -81.0), (92.0, -87.5), (93.9, -92.0), (95.2, -96.0), (96.7, -100.0), (98.0, -104.0), (99.1, -108.0), (100.0, -111.3)], "squared rubble wall, cream and rust-brown stones 0.2 to 0.5 m, light concrete coping 0.25 x 0.1 m that carries the railing f_sidewalk_ne. Top = back edge of the Bar-Yehuda sidewalk + 0.1 m; the gravel lot of the yard behind it lies 1.3 to 1.6 m lower, the rest of h is below ground. Behind the yard (from -95 south-east) lower and overgrown. Visible from our SE offices"),
    ("w_t5_planter", "planter_wall", .6, "stone_cream", [(-75.5, 105.1), (-74.3, 106.9), (-72.6, 107.6), (-70.2, 106.8), (-67.3, 103.0), (-63.7, 97.4), (-59.2, 90.8), (-54.8, 84.1), (-50.1, 76.5), (-53.2, 79.1), (-58.1, 83.6), (-57.6, 86.7), (-59.0, 88.7), (-61.7, 90.8), (-68.4, 97.0), (-66.8, 98.8), (-70.4, 101.7), (-72.1, 100.8), (-75.5, 105.1)], "closed outline of the long planter between sidewalk and forecourt of Target 5: 0.3 m wall of cream split-face blocks with a smooth coping, dark mulch with low plants inside"),
    ("w_gallery", "gallery_shell", 5.0, "concrete_weathered", [(-166.5, 284.2), (-130.0, 281.9), (-100.0, 280.0), (-70.0, 278.0), (-40.0, 276.4), (0.0, 274.3), (20.0, 273.0), (38.0, 271.5)], "shell of an old works gallery along the railway, 205 m long and 3 m wide (path = centre line)"),
    ("w_boulders", "boulders", .7, "stone_beige", [(41.8, -62.5), (46.0, -69.8), (49.5, -77.0), (52.6, -83.0), (55.3, -88.0), (58.3, -93.2), (61.2, -98.5), (66.3, -107.0)], "row of white limestone boulders 0.4 to 0.9 m at the top of the slope behind the south-west sidewalk"),
    ("w_cemetery_se", "retaining", 1.5, "stone_beige", [(226.8, -109.9), (212.0, -128.1), (200.3, -142.9), (190.0, -157.4), (184.8, -164.5), (177.9, -171.2), (170.2, -180.0), (162.6, -188.6), (158.5, -192.5), (152.9, -194.2), (149.9, -194.6)], "rubble stone wall between the cemetery and the sidewalk of the road to the stadium, from the roundabout to the bridge parapet; about 1.5 m high on the cemetery side, 0.5 to 0.8 m above the sidewalk"),
    ("w_gate_track", "concrete_wall", .8, "concrete_light", [(228.3, -115.8), (234.3, -115.0)], "white concrete barrier that closes the old track at the roundabout"),
    ("w_cem_track_nw", "stone_row", .3, "stone_beige", [(201.0, -64.4), (194.1, -72.5), (188.1, -79.3), (184.5, -83.8), (178.8, -90.2), (175.2, -95.5), (170.7, -100.3), (166.7, -103.9), (160.3, -110.4)], "fist to head-sized field stones along the cypress avenue of the cemetery"),
    ("w_cem_track_se", "stone_row", .3, "stone_beige", [(198.2, -75.3), (192.5, -81.0), (188.1, -86.2), (183.6, -92.2), (179.6, -96.3), (175.6, -101.5), (171.5, -106.0), (163.5, -113.6), (157.8, -120.0), (152.2, -125.7), (145.3, -133.4), (139.7, -139.8), (134.0, -145.9)], "other side of the avenue"),
    ("w_cem_row_w", "stone_row", .4, "stone_beige", [(202.6, -8.0), (202.4, -20.0), (202.3, -32.0), (202.6, -46.0), (202.9, -61.0)], "remains of a field wall"), ("w_cem_row_e", "stone_row", .4, "stone_beige", [(207.3, -9.0), (207.2, -25.0), (207.0, -40.0), (207.3, -53.0)], "remains of a field wall"),
    ("w_cem_row_s", "stone_row", .4, "stone_beige", [(207.3, -54.0), (210.3, -51.5), (214.0, -48.0), (218.0, -43.8)], ""), ("w_cem_row_t", "stone_row", .4, "stone_beige", [(213.8, -58.5), (217.5, -55.0), (222.0, -49.0), (227.0, -43.5), (231.0, -38.8)], ""), 
    
    
    
    ("w_roundabout", "retaining", 1.4, "stone_beige", [(190, -195), (221, -157), (226, -153), (240, -151), (262, -164)], "retaining wall south of the road to the stadium"),
]

# ---------------------------------------------------------------- goods of the building-materials yard: (e, n, length, width, h, bearing of the long side, variant)
GOODS = [
    # white big bags and blocks on pallets along the fence next to our plot
    (117.0, -25.9, 3.2, 1.3, 1.5, 38, "white"), (115.5, -28.8, 3.4, 1.6, 1.6, 40, "white"), (113.4, -30.9, 4.0, 1.2, 1.5, 42, "white"), (111.0, -33.6, 3.6, 2.2, 1.8, 45, "white"), (108.9, -36.3, 3.2, 2.4, 1.8, 48, "white"),
    (106.9, -38.8, 3.0, 1.1, 1.4, 45, "white"), (104.0, -41.8, 4.6, 1.2, 1.5, 42, "white"), (99.6, -46.8, 4.6, 1.6, 1.6, 42, "white"), (97.6, -50.3, 1.2, 1.2, 1.1, 40, "white"), (94.6, -51.4, 3.0, 1.2, 1.4, 38, "white"),
    (91.9, -53.6, 3.8, 1.3, 1.5, 42, "white"),
    (119.8, -22.2, 1.0, 1.0, .9, 40, "white"), (121.0, -21.1, 1.0, 1.0, .9, 40, "white"), (122.5, -19.5, 1.0, 1.0, .9, 40, "white"), (123.9, -17.9, 1.0, 1.0, .9, 40, "white"), (125.3, -16.0, 1.0, 1.0, .9, 40, "white"), (126.5, -14.2, 1.0, 1.0, .9, 40, "white"),
    # middle of the yard
    (124.0, -31.0, 3.4, 1.2, 1.2, 45, "boards_beige"), (121.1, -34.6, 2.8, 1.2, 1.3, 45, "white"), (122.8, -35.8, 4.0, .9, 1.1, 42, "white"), (118.6, -37.1, 3.2, 1.1, 1.2, 45, "boards_beige"), (130.8, -34.4, 2.0, 1.4, 1.2, 135, "boards_beige"),
    (131.9, -36.6, 2.0, 2.0, 1.4, 135, "sacks_pink"), (133.6, -37.4, 1.4, 1.2, 1.2, 135, "sacks_pink"), (136.0, -39.0, 3.0, 1.2, 1.2, 135, "boards_beige"),
    (111.0, -54.5, 2.6, 1.3, 1.3, 45, "boards_beige"), (107.4, -57.0, 3.0, 2.4, 1.5, 45, "boards_beige"), (104.5, -57.4, 1.3, 1.3, 1.2, 130, "sacks_yellow"), (105.6, -58.9, 1.3, 1.3, 1.2, 130, "sacks_grey"), (106.3, -60.0, 1.3, 1.3, 1.2, 130, "sacks_grey"),
    (107.2, -61.2, 1.3, 1.3, 1.2, 130, "sacks_grey"), (104.2, -60.0, 1.3, 1.3, 1.1, 130, "sacks_yellow"), (105.2, -61.0, 1.3, 1.3, 1.1, 130, "sacks_yellow"), (106.0, -62.0, 1.3, 1.3, 1.1, 130, "sacks_yellow"), (107.5, -64.0, 3.0, 1.6, 1.4, 130, "white"), (108.5, -62.6, 2.4, 1.6, 1.3, 130, "boards_beige"),
    # racks with steel profiles between the yard and the gravel lot
    (92.5, -66.7, 4.5, 1.2, 1.2, 135, "profiles_grey"), (96.0, -69.9, 3.5, 1.3, 1.2, 135, "profiles_grey"), (98.6, -72.2, 3.2, 1.3, 1.2, 135, "profiles_grey"), (101.0, -71.6, 4.0, 1.0, 1.2, 135, "white"), (102.0, -70.4, 3.5, 1.4, 1.2, 135, "profiles_grey"),
    (105.3, -74.0, 5.0, 1.0, 1.1, 133, "white"), (103.5, -79.0, 3.5, 1.5, 1.4, 130, "profiles_grey"), (110.6, -79.8, 2.6, 1.5, 1.6, 120, "boards_blue"), (113.2, -81.2, 2.6, 1.5, 1.6, 120, "boards_blue"), (117.8, -79.3, 5.0, 1.2, 2.2, 40, "white"), (116.8, -82.2, 3.0, 1.0, 1.4, 45, "white"),
    (115.7, -78.2, 1.2, 1.2, 1.1, 40, "sacks_pink"), (118.6, -79.8, 2.5, 1.0, 1.1, 45, "boards_beige"),
    (143.6, -38.3, 1.8, 1.3, 1.1, 45, "white"), (134.3, -43.0, 1.3, 1.3, 1.2, 20, "white"), (138.4, -40.1, 1.2, 1.0, 1.1, 20, "white"), (138.8, -46.3, 1.3, .9, .9, 50, "white"), (98.9, -62.5, 1.3, 1.2, .9, 45, "white"), (97.5, -65.5, 3.2, 1.5, 1.0, 45, "white"),
    (98.8, -67.7, 3.4, 3.2, .9, 45, "boards_beige"), (104.4, -70.7, 8.6, .5, .7, 139, "white"),
    # gravel lot next to the Bar-Yehuda sidewalk
    (92.7, -76.8, 1.5, 1.5, 1.0, 40, "boards_beige"), (91.6, -79.7, 1.3, 1.3, 1.0, 0, "boards_beige"), (93.3, -79.9, 1.3, 1.3, 1.0, 0, "boards_beige"), (93.7, -78.5, 1.4, 1.2, 1.0, 0, "boards_beige"), (95.6, -78.7, 2.4, 1.2, 1.0, 150, "boards_beige"), (94.4, -83.6, 3.0, 1.2, 1.0, 155, "boards_beige"),
    (95.3, -92.5, 1.6, 1.4, 1.2, 40, "sacks_pink"), (97.2, -92.1, 1.5, 1.4, 1.2, 40, "sacks_pink")]

# ---------------------------------------------------------------- photovoltaic fields on the houses: (house id, outline, note)
def _rect(e, n, a, b, bearing):
    """rectangle a (along the bearing) x b around e, n"""
    import math
    s, c = math.sin(math.radians(bearing)), math.cos(math.radians(bearing)); return [(e + s * i * a / 2 + c * j * b / 2, n + c * i * a / 2 - s * j * b / 2) for i, j in ((1, 1), (1, -1), (-1, -1), (-1, 1))]


PV_FIELDS = [("w10", [(-168.3, -146.2), (-161.6, -146.2), (-161.6, -155.0), (-168.3, -155.0)], "dark-grey modules"), *[("sw1", _rect(e, n, a, b, br), "modules parallel to the tiles") for e, n, a, b, br in
             [(-200.6, -228.3, 2.3, 1.9, 65), (-197.7, -226.5, 2.1, 1.8, 65), (-195.8, -230.8, 5.8, 3.3, 65), (-191.8, -231.5, 2.9, 2.5, 65), (-198.2, -235.4, 3.3, 2.1, 155), (-192.1, -236.0, 2.9, 2.5, 65), (-194.3, -239.3, 4.6, 3.7, 155), (-190.2, -239.0, 2.9, 2.5, 155), (-190.6, -242.1, 1.5, 1.5, 155)]],
             ("r04", [(-79.6, -95.0), (-74.6, -98.8), (-82.5, -107.1), (-87.1, -103.8)], "4 columns x 7 rows of dark modules")]

# ---------------------------------------------------------------- ground levels in the neighbours' yards, measured by matching two panoramas taken from different places (E, N, z, surface, quality 0-1)
SPOT_HEIGHTS = [
    (33.7, 125.4, -3.95, "grass, foot of the hoarding f_old_a", .7), (91.5, 184.7, -4.95, "scrub, foot of a hoarding post", .7), (94.3, 187.9, -4.85, "scrub, foot of a hoarding post", .6), (156.8, 153.0, -6.0, "scrub, foot of a concrete shaft", .5), (173.4, 138.5, -5.8, "scrub, foot of a concrete shaft", .5), (180.6, 179.3, -5.2, "scrub, from the top of the hoarding, taken as 2 m high", .3),
    (122, -28, -1.6, "yard asphalt", .8), (118, -33, -1.8, "yard asphalt", .7), (122, -38, -1.6, "yard asphalt", .8), (117, -42, -1.3, "yard asphalt", .7), (106.0, -61.6, -1.09, "yard asphalt", .8), (112.2, -55.0, -1.28, "yard asphalt at the office", .8),
    (111.0, -63.6, -1.02, "yard asphalt at the office", .8), (104, -54, -.8, "yard asphalt", .7), (94, -57, -.6, "yard asphalt", .6), (96.5, -48.8, -.18, "foot of the yard pole", .7), (127.3, -26.5, -1.65, "yard shop, wall foot", .8), (131.3, -22.0, -1.62, "yard shop, wall foot", .8),
    (134.3, -18.5, -1.66, "yard shop, wall foot", .8), (136.8, -40.1, -1.54, "yard asphalt at the hall", .8), (138, -43, -1.5, "yard asphalt at the hall", .8), (141.45, -46.9, -.93, "yard store, wall foot", .7), (90, -68, .2, "gravel lot", .6), (94, -72, .2, "gravel lot", .6), (100, -80, -.3, "gravel lot", .6), (96, -84, -.2, "gravel lot", .6),
    (1.5, -45.9, 3.44, "fire yard, garage gates", .8), (9, -49, 3.1, "fire yard", .7), (10, -44, 3.2, "fire yard", .6), (6, -46, 2.8, "fire yard", .6), (10, -29, 1.7, "fire yard, drive at the gate", .8), (14.2, -26.5, 1.77, "fire yard, lamp foot at the gate", .8), (2.8, -36.8, 3.2, "fire yard, lamp foot at the office", .8), (20.7, -39.9, 2.68, "fire yard, lamp foot at the wall", .7), (20.2, -37.85, 2.57, "fire yard, wall foot", .8),
    (139.9, -129.8, -1.6, "cemetery, foot of a cypress, two cameras", .7), (137.75, -131.75, -1.5, "cemetery, foot of a cypress, two cameras", .7), (128.8, -141.4, -1.2, "cemetery, foot of a cypress, two cameras", .5), (174.25, -142.75, -3.3, "cemetery, foot of a fan palm, two cameras", .5)]

# fences and walls on the edge of a terrace: they take the higher ground within `reach` metres; `top` = top of the wall above that ground, `lift` = foot of the railing above it
EDGE = {"f_sidewalk_ne": dict(reach=1.6, lift=.1), "f_t5_planter": dict(reach=.2, lift=.6), "f_station_ne": dict(reach=.8), "w_fire_ne": dict(reach=.9), "w_yard_stone": dict(reach=1.6, top=.1)}
