"""Tier-1 buildings (within 120 m), written for the modeller.  Input of survey_objects.py.

Coordinates: local EN metres (converted to B by survey_objects.py).  z: metres above our plaza (B z).
parts      volumes: poly, z0 (ground or roof they stand on), z1 (top of parapet or eaves), roof {kind, mat, z / z_low, z_high, low_edge}
features   things on a wall: a, b = end points of the wall, s = [from, to] metres from a, z = [bottom, top]
           (survey_objects.py turns every wall so that s runs left -> right as seen from the outside)
roof_details, free: things on the roof / standing next to the building
How measured: roof outlines on the 2026 ortho (8 px/m); heights and wall details from the 360-degree drone panoramas (solved poses, 0.1-0.2 deg)
and, for Target 5, from three oblique drone photos (solved with the ortho as control, 0.1-0.25 m between photos).
"""

E_, N_, S_, W_ = (-24.5, 27.95), (-30.7, 33.35), (-33.0, 17.75), (-38.5, 22.8)          # Target 5, south-east tower
P1, P2, P3, P4, P5 = (-46.9, 47.4), (-42.5, 52.3), (-76.4, 81.7), (-83.4, 87.8), (-92.0, 78.7)
Q1, Q2, Q3 = (-69.7, 60.4), (-74.0, 53.2), (-68.2, 48.0)
R1, R2, R3, R4 = (-94.0, 62.5), (-98.3, 58.0), (-43.5, 10.6), (-36.3, 18.6)

T1 = {}

T1["target5"] = dict(
    name="Target 5 office building", storeys=4, ground=-0.6, h=18.7, z_top=20.3, roof="flat", roof_mat="roof_membrane",
    outline=[E_, N_, P1, P2, P3, P4, P5, (-97.4, 72.6), (-94.0, 69.0), (-96.9, 65.8), R1, R2, R3, R4, S_],
    parts=[
        dict(id="se_tower", poly=[E_, N_, W_, S_], z0=-0.6, z1=20.3, wall="metal_panel_graphite", inside="stucco_white",
             roof=dict(kind="flat", mat="roof_membrane", z=17.6),
             note="parapet screen 2.7 m above the roof on the NE, SE and first 6 m of the SW side, open towards the NW; inner face white"),
        dict(id="main", poly=[N_, P1, P2, P3, (-90.9, 77.7), Q1, Q2, Q3, W_], z0=-0.6, z1=18.1, wall="glass_facade", wall_sw="stucco_white",
             roof=dict(kind="flat", mat="roof_membrane", z=17.6), note="office slab, four storeys of dark curtain wall towards Bar-Yehuda; white rendered rear (SW) wall"),
        dict(id="nw_tower", poly=[P3, P4, P5, (-85.1, 72.8)], z0=-1.1, z1=20.3, wall="metal_panel_graphite", inside="stucco_white",
             roof=dict(kind="flat", mat="roof_membrane", z=17.6), note="like the SE tower; screen on the NE and NW side only"),
        dict(id="rear_wing", poly=[(-92.1, 78.7), (-71.3, 61.1), (-76.8, 54.7), (-97.4, 72.6)], z0=-1.2, z1=12.2, wall="stone_white", base="metal_panel_graphite",
             roof=dict(kind="shed", mat="corrugated_white", z_low=11.8, z_high=12.3, low_edge="SW"), note="lower wing at the back, three storeys, white ribbed metal roof behind a 0.3 m edge"),
        dict(id="rear_terrace_1", poly=[(-94.0, 69.0), (-82.5, 59.4), (-85.6, 56.3), (-96.9, 65.8)], z0=-1.2, z1=9.0, wall="stucco_white", roof=dict(kind="flat", mat="roof_bitumen_grey", z=8.6)),
        dict(id="rear_terrace_2", poly=[(-82.5, 59.2), (-76.2, 53.6), (-78.1, 51.7), (-74.3, 48.4), (-75.0, 46.4), (-85.6, 56.3)], z0=-1.2, z1=9.0, wall="stucco_white", roof=dict(kind="flat", mat="roof_bitumen_grey", z=8.6)),
        dict(id="deck", poly=[Q3, (-71.2, 44.3), (-73.7, 45.9), (-75.0, 46.4), (-85.6, 56.3), R1, R2, R3, R4], z0=-0.6, z1=9.9, wall="stucco_white",
             roof=dict(kind="deck", mat="concrete_light", z=8.8),
             note="parking deck on two levels; white-topped parapet 1.1 m, deck floor z 8.8 from the SE end to (-72,38), from there the car ramp falls to z 3 at the NW end; the empty lot SW of it lies at z 3.2, so its SW wall shows only 6.7 m"),
        dict(id="deck_stair", poly=[(-72.4, 52.7), (-67.8, 48.4), (-71.2, 44.3), (-73.7, 46.1), (-74.5, 50.3)], z0=8.8, z1=12.4, wall="stucco_white", roof=dict(kind="flat", mat="corrugated_white", z=12.3)),
    ],
    facade=dict(wall="metal_panel_graphite", glass="glass_dark_blue", frame="alu_silver", base="alu_silver",
                rhythm="curtain wall: mullions every 1.52 m, transoms at z 17.7 16.3 14.8 13.3 11.75 10.2 8.7; light-grey perforated metal band z 6.8-7.95; shopfront below with transom z 3.05",
                colours={"metal_panel_graphite": "#4a4c50", "glass": "#10151f", "mullion": "#b9bcc0", "band": "#c6c8c8"}),
    features=[
        dict(kind="sign", a=E_, b=S_, s=[3.7, 9.8], z=[18.85, 20.0], text="בר יהודה", colour="#ffffff", note="white letters 0.95 high with a dark-blue square logo and a thin dark-blue underline"),
        dict(kind="sign", a=E_, b=S_, s=[3.6, 9.8], z=[16.7, 17.85], text="TARGET 5", colour="#ffffff", note="condensed bold white letters, the G is an orange ring"),
        dict(kind="sign", a=E_, b=S_, s=[4.5, 9.1], z=[14.65, 15.65], text="Priority", colour="#8ea2c8", note="lower-case script, grey-blue"),
        *[dict(kind="window", a=E_, b=S_, s=[9.6, 10.6], z=z, frame="alu_silver", mat="window_dark", note="stair window") for z in ([13.6, 14.65], [9.7, 10.7], [6.7, 7.7], [3.5, 4.4], [.65, 1.55])],
        dict(kind="corner_window", a=E_, b=S_, s=[0, 3.2], z=[8.65, 15.5], frame="alu_silver", mat="glass_green", note="wraps round the E corner; 2 x 4 panes 1.55 x 1.55, the row at z 11.75-12.6 and the outer column of the bottom row are light-grey perforated panels"),
        dict(kind="louvre", a=E_, b=S_, s=[1.6, 3.4], z=[6.4, 7.4], mat="alu_silver"),
        dict(kind="portico", a=E_, b=S_, s=[.7, 3.2], z=[-.6, 4.3], note="opening through the corner; one 0.9 m square graphite column at the E corner"),
        dict(kind="sign", a=E_, b=N_, s=[.7, 7.5], z=[18.0, 19.6], text="TARGET 5", colour="#ffffff", note="free-standing on top of the panel edge, orange ring as G"),
        dict(kind="corner_window", a=E_, b=N_, s=[0, 5.4], z=[8.65, 15.5], frame="alu_silver", mat="glass_green"),
        dict(kind="portico", a=E_, b=N_, s=[0, 5.4], z=[-.6, 4.3], note="entrance B behind it: glazed door with a red round B; free-standing black letter B 2.4 m high on the paving"),
        dict(kind="curtain_wall", a=N_, b=P1, s=[0, 21.4], z=[-.6, 17.9], pitch=1.52, mat="glass_dark_blue"),
        dict(kind="curtain_wall", a=P1, b=P2, s=[0, 6.6], z=[-.6, 17.9], pitch=1.52, mat="glass_dark_blue", note="return facing SE, without the perforated band"),
        dict(kind="curtain_wall", a=P2, b=P3, s=[0, 44.9], z=[-.8, 17.9], pitch=1.52, mat="glass_dark_blue", note="7 shop units, each with a 3 m glazed double door under a grey perforated panel; red hose cabinets 0.65 x 1.4 between units"),
        dict(kind="glazed_slot", a=P3, b=P4, s=[3.3, 6.0], z=[-1.1, 15.55], mat="glass_dark_blue", note="entrance A: door with a red round A, dark-blue free-standing letter A 2.2 m on the paving, curved stair with three steps"),
        dict(kind="sign", a=P3, b=P4, s=[1.2, 7.6], z=[19.0, 19.8], text="בר יהודה", colour="#ffffff"),
        dict(kind="window", a=P4, b=P5, s=[10.3, 11.8], z=[13.3, 14.55], mat="window_dark"),
        dict(kind="window", a=P4, b=P5, s=[10.3, 11.8], z=[9.0, 10.2], mat="window_dark"),
        dict(kind="window_rows", a=(-97.4, 72.6), b=(-76.8, 54.7), s=[1.5, 25.8], z=[1.6, 10.4], rows=3, pitch=2.9, size=[.9, .9], mat="window_dark", note="rear wing: three rows of small square dark windows"),
        dict(kind="window", a=S_, b=R3, s=[3.9, 10.8], z=[7.2, 8.0], mat="window_dark", note="long slot, SE end of the deck"),
        dict(kind="door", a=S_, b=R3, s=[10.2, 11.6], z=[0, 2.1], mat="door_white"),
    ],
    roof_details=[
        dict(kind="penthouse", poly=[(-34.1, 32.3), (-30.1, 29.9), (-35.1, 25.1), (-38.0, 27.9)], z=[17.6, 20.0], mat="stucco_white", note="white box with a low ribbed mono-pitch roof and a grey door"),
        dict(kind="penthouse", poly=[(-29.1, 27.9), (-26.0, 25.9), (-31.0, 20.4), (-33.6, 22.9)], z=[17.6, 20.0], mat="stucco_white"),
        dict(kind="penthouse", poly=[(-36.8, 25.1), (-33.9, 22.9), (-35.8, 20.2), (-38.4, 22.6)], z=[17.6, 19.6], mat="stucco_white"),
        dict(kind="penthouse", poly=[(-83.2, 87.4), (-80.2, 85.0), (-84.1, 81.0), (-87.4, 83.2)], z=[17.6, 20.0], mat="stucco_white"),
        dict(kind="penthouse", poly=[(-79.3, 84.0), (-76.6, 81.8), (-80.5, 77.6), (-83.7, 80.1)], z=[17.6, 20.0], mat="stucco_white"),
        dict(kind="penthouse", poly=[(-85.1, 79.4), (-82.9, 77.5), (-85.3, 74.8), (-87.3, 77.0)], z=[17.6, 19.4], mat="stucco_white"),
        dict(kind="generator", poly=[(-77.9, 72.2), (-74.2, 69.3), (-75.4, 68.1), (-78.8, 71.2)], z=[17.7, 19.7], mat="metal_white"),
        dict(kind="ac_unit", p=(-82.4, 73.0), size=[2.2, 1.1, 1.5], bearing=132, mat="metal_blue"),
        *[dict(kind="ac_unit", p=p, size=[1.25, .75, 1.7], bearing=132, mat="metal_white", note="VRF outdoor unit") for p in
          [(-78.8, 77.0), (-77.8, 76.2), (-76.8, 75.4), (-75.7, 77.2), (-73.2, 71.4), (-72.2, 70.6), (-71.2, 69.8), (-70.2, 69.0), (-43.6, 39.8), (-42.6, 38.9), (-41.6, 38.0), (-38.4, 30.5), (-39.2, 29.4)]],
        dict(kind="cable_tray", path=[(-44.8, 37.7), (-41.9, 37.4), (-46.6, 31.5), (-38.6, 24.6)], w=.3, mat="steel_galv"),
        dict(kind="cable_tray", path=[(-77.5, 80.2), (-69.0, 73.4), (-70.8, 71.4)], w=.3, mat="steel_galv"),
        dict(kind="guard_rail", path=[W_, Q3], h=1.0, mat="metal_white", note="white tube balustrade on the SW parapet"),
        dict(kind="parking_bays", path=[(-59.3, 25.6), (-43.8, 12.2)], n=8, bay=[2.5, 5.0], note="white lines on the deck, bays run NE from the SW parapet; four more at (-66,42)"),
    ],
    free=[
        dict(kind="steel_letters", p=(-27.4, 34.6), text="B", h=2.4, bearing=42, mat="metal_black"),
        dict(kind="steel_letters", p=(-76.6, 86.4), text="A", h=2.2, bearing=42, mat="metal_blue"),
        dict(kind="shed", poly=[(-101.9, 64.6), (-98.9, 66.7), (-96.9, 64.0), (-100.0, 62.0)], h=3.0, mat="stucco_white", note="small white service box at the NW corner"),
    ],
    description="""Modern four-storey office building (2023) parallel to Bar-Yehuda, 75 m from our W corner, the closest large neighbour and the one seen from the lobby and all NW offices.
Reading from the junction: a closed graphite-panel corner tower (13.3 x 8 m, top z 20.3) on a corner portico with one square column, signs in three lines on the SE side; then a dark blue-black curtain wall 18.1 high with one 5 m step forward after 21 m; at the far end a second graphite tower with a narrow glazed slot (entrance A).
Panels are 1.5 x 0.75 m composite sheets with 10 mm dark horizontal joints. The ground floor is a double-height shopfront; above it a light-grey perforated band separates it from three office storeys.
Back (SW): white rendered walls, a lower white wing with small square windows and a two-level parking deck with an open ramp.
Forecourt between building and road: light/dark grey mosaic concrete pavers, cream stone planters with young trees, dark steel railings, disabled bays with blue signs, blue-and-red water valves beside the planter (all in `street`).""",
    refs=["target5_se_corner.jpg", "target5_front.jpg", "target5_aerial.jpg", "target5_top.jpg", "target5_ortho.jpg"])

T1["fire_station"] = dict(
    name="Fire and rescue station", storeys=1, ground=3.3, h=5.65, z_top=8.95, roof="flat", roof_mat="roof_membrane",
    outline=[(-7.0, -29.7), (-19.4, -40.6), (-16.9, -44.0), (-17.4, -44.8), (-12.6, -49.7), (-11.2, -47.7), (-9.7, -49.5), (0, -59.9), (8.0, -53.0), (-1.6, -42.4), (2.2, -38.9), (-3.5, -32.0), (-4.4, -33.0)],
    parts=[
        dict(id="office", poly=[(-7.0, -29.7), (-19.4, -40.6), (-16.9, -44.0), (-17.4, -44.8), (-12.6, -49.7), (-11.2, -47.7), (-9.7, -49.5), (-1.6, -42.4), (2.2, -38.9), (-3.5, -32.0), (-4.4, -33.0)],
             z0=2.4, z1=7.85, wall="stone_cream", roof=dict(kind="flat", mat="roof_membrane", z=7.4), note="white plaster on the NW wall, cream stone cladding on the NE and SE walls; NE and NW roof edges are nearly flush (0.15 m), white parapet 0.5 m on the SW side"),
        dict(id="garage", poly=[(-1.6, -42.4), (-9.7, -49.5), (0, -59.9), (8.0, -53.0)], z0=3.3, z1=8.95, wall="stucco_white", roof=dict(kind="flat", mat="roof_membrane", z=8.5), note="0.45 m parapet on the SE and SW sides, NE and NW edge flush"),
        dict(id="patio_roof", poly=[(-12.2, -42.1), (-8.1, -38.5), (-4.7, -42.6), (-8.8, -46.3)], z0=2.4, z1=7.1, wall="stucco_cream", roof=dict(kind="shed", mat="corrugated_white", z_low=6.9, z_high=7.2, low_edge="SE"), note="ribbed white sheets over the sunken patio, 0.3 m below the office roof and inside the patio walls"),
    ],
    facade=dict(wall="stone_cream", frame="alu_dark", rhythm="office NW wall: white plaster, dark glass band 3.4 m high from the N corner to half length and round the corner, two small high windows after it; NE wall stone with two sliding windows; garage: three red sectional gates between light-grey piers under a plain white band",
                colours={"wall": "#ddd3c0", "gate": "#b3261e", "pier": "#c3c3bf", "parapet": "#efece4", "letters": "#8e1f1a"}),
    features=[
        *[dict(kind="gate", a=(-1.6, -42.4), b=(8.0, -53.0), s=s, z=[3.45, 7.6], mat="door_red", note="red sectional gate of three fields: closed red panel z 6.5 to 7.6, glazed strip z 4.95 to 6.1 (two rows of panes in white frames), closed red panel below; one gate usually stands open, only its top field shows") for s in ([.6, 4.55], [5.2, 9.0], [9.75, 13.65])],
        *[dict(kind="alarm_lamp", a=(-1.6, -42.4), b=(8.0, -53.0), s=[s, s + .25], z=[6.6, 6.9], mat="taillight", note="red lamp on the pier, white flood light 0.4 m above it") for s in (4.75, 9.25, 13.85)],
        dict(kind="sign", a=(-19.4, -40.6), b=(-7.0, -29.7), s=[2.9, 12.3], z=[7.2, 7.8], text="שרותי כבאות אזור חיפה  תחנת נשרים", colour="#8e1f1a", note="dark-red metal letters 0.55 high along the top edge of the wall, red round emblem 0.6 m between the two halves (s 8.8)"),
        dict(kind="window_strip", a=(-19.4, -40.6), b=(-7.0, -29.7), s=[8.6, 16.5], z=[3.35, 6.75], mat="window_dark", note="dark glass in a black grid 1.1 x 1.1 m, white plinth 0.35 m"),
        dict(kind="window_strip", a=(-7.0, -29.7), b=(-4.4, -33.0), s=[0, 4.1], z=[3.35, 6.75], mat="window_dark", note="the same band round the N corner"),
        dict(kind="window", a=(-19.4, -40.6), b=(-7.0, -29.7), s=[5.0, 5.5], z=[5.9, 6.4], mat="window_dark"), dict(kind="window", a=(-19.4, -40.6), b=(-7.0, -29.7), s=[7.2, 7.7], z=[5.9, 6.4], mat="window_dark"),
        dict(kind="window", a=(-3.5, -32.0), b=(2.2, -38.9), s=[4.4, 5.9], z=[4.95, 5.95], mat="window_dark", frame="alu_silver", note="sliding window"), dict(kind="window", a=(-3.5, -32.0), b=(2.2, -38.9), s=[1.4, 2.7], z=[4.95, 5.95], mat="window_dark", frame="alu_silver"),
        dict(kind="door", a=(2.2, -38.9), b=(-1.6, -42.4), s=[2.0, 3.0], z=[3.45, 5.5], mat="door_white", note="light-blue steel door"), dict(kind="cat_ladder", a=(2.2, -38.9), b=(-1.6, -42.4), s=[.5, 1.0], z=[3.5, 8.6], mat="steel_galv"),
    ],
    roof_details=[
        *[dict(kind="solar", poly=p, z=z, tilt=10, face="SW", mat="solar_panel") for p, z in [
            ([(-18.2, -40.4), (-7.7, -30.7), (-5.4, -32.3), (-16.0, -41.6)], 7.6), ([(-6.9, -35.8), (-4.4, -33.8), (-3.0, -35.4), (-5.2, -37.4)], 7.6), ([(-3.3, -39.9), (.25, -35.7), (2.0, -38.5), (-1.9, -41.9)], 7.6),
            ([(-16.6, -42.9), (-15.2, -41.8), (-10.5, -46.8), (-12.4, -48.3)], 7.6), ([(-8.3, -49.3), (-1.6, -43.3), (6.3, -52.1), (-.4, -58.2)], 8.7)]],
        dict(kind="parapet", path=[(-2.2, -42.7), (-7.9, -36.5), (-14.1, -42.3), (-8.8, -48.4)], z=7.4, h=.65, w=.2, mat="stucco_white", note="patio wall, stands 0.65 m above the office roof; the fourth side is the garage wall. Between it and the white sheets a 0.6 m gap down to z 5"),
        dict(kind="ac_unit", p=(-12.9, -41.2), size=[1.0, .5, .9], bearing=45, mat="metal_white", note="hangs on the inside of the patio wall"), dict(kind="ac_unit", p=(-8.6, -44.6), size=[1.0, .5, .9], bearing=45, mat="metal_white"),
        dict(kind="solar_boiler", p=(-3.4, -37.9), bearing=200), dict(kind="roof_hood", p=(-.8, -50.6), size=[1.7, 1.7, 1.1], z=8.5, bearing=138, mat="metal_white", note="sheet-metal ventilator: square curb 0.5 m high, two tilted flaps above it"),
        dict(kind="antenna", p=(-2.4, -42.8), z=8.1, h=5.0),
    ],
    free=[
        dict(kind="shade_canopy", poly=[(19.2, -37.9), (14.9, -40.55), (17.3, -44.9), (21.4, -42.3)], z=3.0, h=2.5, mat="shade_net_green", note="dark-green shade net 5 x 5 m, sagging, on four red and rusty steel posts; white parking marks below"),
        dict(kind="shed", poly=[(22.45, -42.1), (19.75, -44.05), (22.1, -47.1), (24.4, -45.4)], z=3.0, h=2.5, mat="corrugated_white", note="white ribbed sheet roof on posts against the yard wall"),
        dict(kind="ladder_mast", p=(18.45, -47.8), z=3.5, h=11.9, mat="metal_red", note="red steel mast for drying hoses, 0.25 m thick, 1.5 m cross arm with pulleys on top, white aluminium ladder next to it"),
        *[dict(kind="lamp_post_red", p=p, z=z, h=6.0, mat="metal_red", note="red round post 0.14 m with a small white flat lamp head") for p, z in (((12.7, -54.4), 3.5), ((20.75, -39.9), 2.7), ((2.9, -36.8), 3.0), ((14.2, -26.7), 1.75))],
          dict(kind="ibc_tanks", p=(14.6, -52.0), z=2.75, size=[3.3, 1.2, 1.15], bearing=322, mat="plastic_white", note="three white 1 m3 liquid tanks in wire cages in a row in front of the police fence, a white sheet over two of them, small wooden table and chairs 3 m further west"), dict(kind="bin", p=(19.2, -46.8), z=3.1, size=[1.2, 1.0, 1.1], bearing=139, mat="metal_white"),
          dict(kind="big_bag", p=(6.6, -33.4), z=2.6, size=[1.6, 1.0, 1.0], bearing=60, mat="plastic_white", note="two white bulk bags beside the red and white kerb"),
        *[dict(kind="trailer", p=p, z=2.65, size=[1.4, 2.4, 1.45], bearing=241, mat="metal_red", note="small single-axle trailer with a red tarpaulin box, drawbar towards WSW" + t) for p, t in (((17.05, -37.7), ""), ((15.9, -35.8), ", white lettering on its side"))],
        dict(kind="booth", poly=[(3.2, -28.2), (2.5, -26.5), (-.6, -27.5), (.1, -29.1)], h=2.4, mat="metal_white", note="small guard booth beside the sliding gate, flat white sheet roof, half hidden by jacaranda crowns"),
        dict(kind="flag_pole", p=(-9.9, -50.3), z=2.9, h=7.2, note="white flag"), dict(kind="flag_pole", p=(-13.4, -50.5), z=2.9, h=6.0, note="red fire-service flag"), dict(kind="flag_pole", p=(-5.6, -55.4), z=2.9, h=7.2, note="national flag"),
    ],
    description="""Fire and rescue station on the south side of the junction, 72 m from our W corner. The yard climbs from z 1.7 at the sliding gate to 3.4 in front of the gates.
Two volumes: a low office part (top z 7.85, white and cream) with a dark glass band wrapped round the N corner, red lettering along the top edge and a sunken patio with white ribbed sheets in the middle; and a taller white garage (top z 8.95) with three red sectional gates facing NE between light-grey piers, plain white band 1.3 m above them. Both flat roofs are nearly covered with solar panels since 2025 (rows of dark blue modules, 10 degrees).
Yard in front (NE and E): worn asphalt with white bay marks, red trailers, a dark-green shade canopy, a red 12 m hose-drying mast, red and white kerbs, two royal palms at the office. Towards the junction cream piers 2 m high every 5.5 m with light-grey picket panels on a low wall (3 m along the drive), grey-green shrubs in front, jacaranda and cypress-like conifers behind; light-grey sliding gate 6.6 m.""",
    refs=["fire_station_ortho.jpg", "fire_station_gates.jpg", "fire_station_aerial.jpg", "fire_station_nw.jpg", "fire_station_drive.jpg", "fire_station_wire.jpg"])

T1["police"] = dict(
    name="Municipal control centre and police", storeys=2, ground=3.1, h=8.7, z_top=12.9, roof="flat", roof_mat="roof_membrane",
    outline=[(18.7, -53.3), (.4, -67.7), (10.1, -79.6), (28.2, -65.5), (25.7, -62.2), (27.0, -61.2), (21.4, -54.0), (20.1, -55.0)],
    parts=[
        dict(id="main", poly=[(18.7, -53.3), (.4, -67.7), (10.1, -79.6), (28.2, -65.5), (25.7, -62.2), (20.1, -55.0)], z0=3.1, z1=11.8, wall="stone_cream", roof=dict(kind="flat", mat="roof_membrane", z=10.9)),
        dict(id="ne_panel", poly=[(20.1, -55.0), (25.7, -62.2), (27.0, -61.2), (21.4, -54.0)], z0=3.4, z1=12.9, wall="stone_cream", roof=dict(kind="flat", mat="stone_cream", z=12.9), note="blank stone slab 9.1 m wide, 1.6 m in front of the NE wall and 1.1 m higher than the roof, reaches the ground; dark recess behind its N end"),
        dict(id="skylight", poly=[(11.4, -65.0), (15.0, -61.8), (20.0, -66.5), (15.7, -69.3)], z0=10.9, z1=12.3, wall="stucco_white", roof=dict(kind="flat", mat="roof_membrane", z=12.3)),
    ],
    facade=dict(wall="stone_cream", frame="alu_dark", rhythm="coursed cream Jerusalem stone 0.3 x 0.6; NW side two rows of four grilled windows 1.0 x 1.5 m, a stone string course at z 9.7 that turns down as a frame at the N end, one tall slot window; NE side blank slab with lettering, two bays of grilled windows left of it",
                colours={"wall": "#e2d8c3", "lettering": "#2b2b2b", "screen": "#9ea1a2"}),
    features=[
        dict(kind="sign", a=(21.4, -54.0), b=(27.0, -61.2), s=[1.5, 6.95], z=[11.35, 12.75], text="מוקד ופיקוח עירוני נשר / משטרת נשר - מחוז חוף", colour="#3a3f57", note="two lines of dark blue-grey metal letters 0.55 m high; round snowflake-like emblem 0.9 m left of them (s 7.6 to 8.5, z 12.1)"),
        dict(kind="screen", a=(21.4, -54.0), b=(27.0, -61.2), s=[.75, 6.5], z=[6.2, 9.85], mat="metal_perforated_grey", note="grey metal screen with square holes 0.1 to 0.45 m, larger towards the top, dark behind"),
        dict(kind="ac_unit", a=(21.4, -54.0), b=(27.0, -61.2), s=[1.2, 2.0], z=[3.6, 4.5], mat="metal_white"),
        *[dict(kind="window", a=(25.7, -62.2), b=(28.2, -65.5), s=s, z=z, mat="window_dark", note="dark grille") for z in ([8.25, 9.7], [4.95, 6.35]) for s in ([0, 1.0], [2.0, 3.15])],
        *[dict(kind="window", a=(.4, -67.7), b=(18.7, -53.3), s=[c - .5, c + .5], z=z, mat="window_dark", note="dark grille") for z in ([7.7, 9.2], [4.4, 6.05]) for c in (4.1, 14.1, 17.15, 20.1)],
        dict(kind="window", a=(.4, -67.7), b=(18.7, -53.3), s=[7.75, 8.9], z=[4.75, 9.15], mat="window_dark", note="tall slot of the stair, grille"),
        dict(kind="ac_unit", a=(.4, -67.7), b=(18.7, -53.3), s=[4.9, 5.8], z=[5.0, 5.8], mat="metal_white"), dict(kind="louvre", a=(.4, -67.7), b=(18.7, -53.3), s=[6.1, 6.6], z=[4.6, 5.3], mat="alu_dark"),
        dict(kind="band", a=(.4, -67.7), b=(18.7, -53.3), s=[.5, 20.9], z=[9.6, 9.8], mat="stone_cream", note="stone string course projecting 0.1 m, runs down to the ground at s 20.9 as a frame round the windows"),
        dict(kind="window_rows", a=(10.1, -79.6), b=(.4, -67.7), s=[1.5, 13.8], z=[4.6, 9.2], rows=2, pitch=2.8, size=[1.0, 1.5], mat="window_dark", note="not visible in any picture: rhythm of the NW side assumed; the main entrance is on this side"),
        dict(kind="window_rows", a=(28.2, -65.5), b=(10.1, -79.6), s=[1.5, 21.4], z=[4.6, 9.2], rows=2, pitch=2.8, size=[1.0, 1.5], mat="window_dark", note="not visible in any picture: assumed"),
    ],
    roof_details=[
        *[dict(kind="solar", poly=p, z=11.2, tilt=10, face="SW", mat="solar_panel") for p in [
            [(14.7, -58.5), (18, -55.9), (26.4, -65.9), (23.2, -68.6)], [(5.95, -67.2), (8.9, -64.7), (16.7, -73.8), (13.9, -76.5)], [(15.8, -69.7), (18.7, -67.1), (21.5, -70), (18, -72.5)],
            [(3.9, -71.3), (5.3, -70.4), (11.4, -77.9), (10.3, -78.8)], [(8.9, -62.2), (11.4, -60.2), (12.8, -61.8), (10.4, -63.8)], [(9.4, -74.7), (10.4, -74), (11.9, -75.9), (10.8, -76.8)]]],
        *[dict(kind="ac_unit", p=p, size=[1.0, .45, .9], bearing=128, mat="metal_white") for p in [(20.9, -57.4), (21.7, -58.4), (22.5, -59.4), (23.3, -60.4), (24.1, -61.4), (12.6, -62.6), (3.0, -68.6), (4.0, -67.8), (16.4, -74.0), (17.4, -73.2), (18.4, -72.4), (19.4, -71.6), (20.4, -70.8), (24.6, -66.6), (22.0, -61.8)]],
        dict(kind="antenna", p=(19.6, -56.2), h=4.0),
    ],
    free=[dict(kind="shed", poly=[(25.3, -55.0), (27.4, -53.7), (28.7, -56.8), (26.3, -57.9)], z=3.0, h=2.2, mat="corrugated_grey", ridge=[(26.2, -54.4), (27.6, -57.3)], note="grey garden shed with a low pitched roof and a white ridge strip, between the building and the fence"),
          dict(kind="canopy", poly=[(24.4, -54.0), (26.9, -52.3), (27.4, -53.7), (25.3, -55.0)], z=3.0, h=2.0, mat="corrugated_grey", note="lean-to on the north-west side of the shed"),
          dict(kind="pergola", poly=[(28.8, -64.4), (31.1, -62.4), (33.2, -65.7), (31.2, -67.4)], z=3.65, h=2.5, mat="metal_white", note="open white pergola: four posts, frame 0.2 m wide, two cross beams each way (3 x 3 open fields), benches below, on brick paving"),
          dict(kind="shed", poly=[(27.7, -68.7), (30.1, -67.4), (31.2, -69.2), (28.8, -70.4)], z=3.85, h=2.6, mat="alu_silver", ridge=[(28.9, -68.1), (30.0, -69.8)], note="grey sheet-metal cabinet with a low pitched roof on a 0.5 m concrete base"),
          dict(kind="box", p=(24.0, -70.1), z=3.8, size=[1.5, 1.3, 1.0], bearing=52, mat="metal_white", note="white box at the foot of the wall"),
          dict(kind="water_tank", p=(4.4, -94.5), size=[3.0, 2.2, 2.4], bearing=52, mat="metal_white"), dict(kind="container", p=(7.8, -96.3), size=[3.2, 1.9, 2.2], bearing=52, mat="metal_white"),
          dict(kind="flag_pole", p=(27.5, -65.4), z=11.0, h=3.2, note="on the roof edge, national flag"), dict(kind="flag_pole", p=(25.9, -63.2), z=11.0, h=3.0, note="on the roof edge, orange flag")],
    description="""Two-storey public building of cream coursed stone, 60 m SW of our facade behind the bus shelter and a row of trees. Compact block 23 x 15 m, parapet z 11.8; the NE side towards the road has a blank stone slab 1.6 m in front of the wall with two lines of dark lettering and a grey perforated screen below them.
Flat light roof with six dark solar fields, a white skylight box in the middle and about 15 small AC units along the NE and SE edge. Grey steel picket fence 1.9 m between stone piers round the yard, ten slim cypresses in a white-pebble bed along its NW side, flags on the roof edge and at the street gate.""",
    refs=["police_front.jpg", "police_side.jpg", "police_ortho.jpg", "police_wire.jpg", "stations_from_10.jpg"])

T1["ambulance_station"] = dict(
    name="Magen David Adom ambulance station", storeys=1, ground=3.6, h=4.4, z_top=9.6, roof="flat", roof_mat="corrugated_beige",
    outline=[(19.8, -93.1), (32.2, -83.6), (38.3, -90.8), (49.4, -105.8), (37.8, -115.2), (24.8, -99.9)],
    parts=[
        dict(id="garage", poly=[(19.8, -93.1), (32.2, -83.6), (38.3, -90.8), (25.6, -99.5)], z0=3.6, z1=7.55, wall="stone_cream", roof=dict(kind="shed", mat="corrugated_red", z_low=7.55, z_high=8.6, low_edge="NW"), note="open ambulance bays under a red corrugated lean-to roof"),
        dict(id="main", poly=[(38.3, -90.8), (49.4, -105.8), (37.8, -115.2), (24.8, -99.9)], z0=3.6, z1=8.0, wall="stone_cream", roof=dict(kind="flat", mat="corrugated_beige", z=7.6), note="ribbed beige sheet roof, ribs run SW-NE"),
        dict(id="fin_sw", poly=[(19.2, -92.9), (19.8, -93.3), (25.6, -99.9), (25.0, -100.4)], z0=3.6, z1=9.6, wall="stone_cream", roof=dict(kind="curved", mat="stone_cream", z_low=7.6, z_high=9.6, low_edge="NW"), note="0.5 m thick stone fin, top edge curves from z 7.6 in front to 9.6 behind"),
        dict(id="fin_ne", poly=[(32.2, -83.6), (32.7, -83.2), (38.8, -90.4), (38.3, -90.8)], z0=3.6, z1=9.6, wall="stone_cream", roof=dict(kind="curved", mat="stone_cream", z_low=7.6, z_high=9.6, low_edge="NW")),
        dict(id="sail_sw", poly=[(23.9, -99.3), (31.9, -108.8), (31.5, -109.1), (23.5, -99.6)], z0=3.6, z1=9.2, wall="stone_cream", roof=dict(kind="curved", mat="stone_cream", z_low=6.0, z_high=9.2, low_edge="SE"), note="free sail wall 1 m outside the SW wall, AC units in the gap"),
    ],
    facade=dict(wall="stone_cream", frame="alu_dark", rhythm="four open bays 3.4 m clear between 0.5 m stone piers in the garage; NE wall with 1.2 x 1.2 dark windows every 2.8 m",
                colours={"wall": "#d9cdb6", "garage_roof": "#d8432f", "main_roof": "#cfc3ad", "ambulance": "#f1d21c"}),
    features=[
        *[dict(kind="open_bay", a=(19.8, -93.1), b=(32.2, -83.6), s=[.3 + 3.85 * i, 3.7 + 3.85 * i], z=[3.6, 7.0], note="open bay, red-painted floor") for i in range(4)],
        dict(kind="sign", a=(38.3, -90.8), b=(49.4, -105.8), s=[1.5, 7.5], z=[6.5, 7.6], text="תחנת נשר / NESHER STATION", colour="#c41f24", note="red-star MDA emblem left of the lettering"),
        dict(kind="window_rows", a=(38.3, -90.8), b=(49.4, -105.8), s=[1.5, 17.6], z=[4.6, 5.8], rows=1, pitch=2.8, size=[1.2, 1.2], mat="window_dark"),
        dict(kind="door", a=(38.3, -90.8), b=(49.4, -105.8), s=[8.4, 10.0], z=[3.6, 5.9], mat="glass_door"),
        dict(kind="window_rows", a=(49.4, -105.8), b=(37.8, -115.2), s=[1.5, 13.4], z=[4.6, 5.8], rows=1, pitch=3.0, size=[1.2, 1.2], mat="window_dark"),
    ],
    roof_details=[dict(kind="ac_unit", p=p, size=[1.0, .45, .9], bearing=140, mat="metal_white", note="stands on the ground between sail wall and building, z 3.6") for p in [(24.9, -101.2), (26.3, -102.9), (27.7, -104.5), (29.1, -106.2)]],
    free=[dict(kind="wall", path=[(33.7, -82.0), (39.1, -87.9)], h=3.2, t=.3, mat="stone_cream", note="separate stone wall with the station name"),
          dict(kind="flag_pole", p=(36.9, -90.0), z=8.0, h=4.0, note="on the roof beside the NE fin, national flag"), dict(kind="flag_pole", p=(35.3, -87.8), z=8.0, h=3.6, note="on the roof beside the NE fin, white and red flag of the service")],
    description="""Single-storey ambulance station 67 m SW of our facade, next to the police building. The red mono-pitch roof over four open bays (always one or two yellow-white ambulances inside) faces NW and is held between two cream stone fin walls whose top edges sweep up to the back. Behind it the main block with a flat ribbed beige metal roof. Two flags, red clay-paver apron.""",
    refs=["ambulance_front.jpg", "ambulance_side.jpg", "ambulance_ortho.jpg", "ambulance_wire.jpg", "stations_from_10.jpg"])

T1["yard_shop"] = dict(
    name="Building-materials yard, shop", storeys=1, ground=-1.6, h=4.3, z_top=2.7, roof="shed", roof_mat="corrugated_white",
    outline=[(126.3, -27.8), (131.5, -22.0), (135.05, -18.1), (147.6, -30.6), (143.8, -34.4), (139.4, -39.0), (137.0, -37.35)],
    parts=[
        dict(id="shop", poly=[(126.3, -27.8), (131.5, -22.0), (142.1, -31.6), (137.0, -37.35)], z0=-1.6, z1=1.0, wall="stucco_lightblue", roof=dict(kind="shed", mat="corrugated_white", z_low=1.0, z_high=2.75, low_edge="SW"),
             note="bright-white ribbed sheets, ribs run SW-NE; the SW wall stands 1.5 m behind the eaves (covered strip along the shop front), the NW wall is flush"),
        dict(id="open_shed", poly=[(131.5, -22.0), (135.05, -18.1), (147.6, -30.6), (144.3, -34.0), (142.1, -31.6)], z0=-1.7, z1=2.1, wall=None, roof=dict(kind="shed", mat="corrugated_white", z_low=2.1, z_high=2.65, low_edge="NE"), note="older cream-grey sheets, 0.1 m below the shop ridge; open at the NW end (pallets inside), rear wall NE, grown over by shrubs"),
        dict(id="annex", poly=[(137.0, -37.35), (142.1, -31.6), (144.0, -34.2), (139.4, -39.0)], z0=-1.6, z1=.75, wall="stucco_white", roof=dict(kind="shed", mat="corrugated_white", z_low=.75, z_high=1.5, low_edge="SW"), note="lower strip at the SE end, same wall line as the shop front"),
    ],
    facade=dict(wall="stucco_lightblue", rhythm="NW wall: pale blue-grey render, one brown sliding window, wall lamp, AC unit on the roof edge with a white pipe down the wall, pinkish panel at the W corner. SW front: white wall behind stacked goods, doors, a brown window and a pair of white windows at the SE end",
                colours={"wall": "#c4d0d4", "roof": "#f2f3f2", "old_roof": "#d9d6cc", "sign": "#d9583a"}),
    features=[
        dict(kind="window", a=(126.3, -27.8), b=(131.5, -22.0), s=[3.2, 4.35], z=[-.35, .7], mat="window_dark", note="brown aluminium frame, two sashes"),
        dict(kind="ac_unit", a=(126.3, -27.8), b=(131.5, -22.0), s=[2.4, 3.2], z=[1.55, 2.2], mat="metal_white", note="stands on the roof edge, white pipe duct down to z -0.6"),
        dict(kind="panel", a=(126.3, -27.8), b=(131.5, -22.0), s=[1.75, 2.9], z=[-1.5, -.5], mat="stucco_pink", note="box with pinkish cover at the corner post"),
        dict(kind="opening", a=(126.3, -27.8), b=(137.0, -37.35), s=[4.4, 6.8], z=[-1.6, .5], note="shop door 1, set back 1.5 m under the eaves"), dict(kind="opening", a=(126.3, -27.8), b=(137.0, -37.35), s=[8.2, 10.4], z=[-1.6, .5], note="shop door 2, usually open"),
        dict(kind="window", a=(126.3, -27.8), b=(137.0, -37.35), s=[11.9, 13.9], z=[-.55, .35], mat="window_dark", note="brown frame"),
        dict(kind="window_rows", a=(137.0, -37.35), b=(139.4, -39.0), s=[.1, 2.6], z=[-.9, .3], rows=1, pitch=1.25, size=[.9, 1.1], mat="window_dark", frame="alu_white", note="two white windows side by side in the annex"),
        dict(kind="sign", a=(126.3, -27.8), b=(137.0, -37.35), s=[3.6, 5.8], z=[.72, .95], text="", colour="#d9583a", note="small faded red lettering on the white eaves board, not legible"),
    ],
    roof_details=[dict(kind="flue", p=(144.0, -33.7), z=1.9, h=1.95, mat="steel_galv", note="thin pipe with a white cap at the S corner of the open shed")],
    free=[dict(kind="tarpaulin", poly=[(133.0, -19.3), (134.6, -17.7), (135.2, -18.3), (133.6, -19.9)], z=-1.65, h=2.6, mat="tarp_orange", note="folded orange-red door leaves and curtain at the open NW end"),
          *[dict(kind="drum_stack", p=p, z=-1.6, size=s, bearing=138, mat=m, note=n) for p, s, m, n in [((128.6, -29.8), [1.2, 1.2, 1.1], "metal_red", "red paint buckets on a pallet"), ((129.9, -31.0), [1.2, 2.4, 1.1], "metal_black", "black and white buckets on two pallets")]]],
    description="""Low shop of the yard directly behind our plot (SE side), about 20 m from our SE facade and seen from above by every SE office: the roofs matter most. A bright-white ribbed mono-pitch roof 14.4 x 7.8 m rises from z 1.0 at the shop front to 2.75; behind the ridge an older cream-grey sheet roof falls the other way to z 2.1; at the SE end a lower strip 3 m deep.
The NW gable end that faces our entrance ramp is pale blue-grey render, grey-stained at the foot, with one brown window. Along the front stand pallets with buckets (red, black), wrapped plaster-board stacks and gas bottles; shrubs lean over the NE edge.""",
    refs=["yard_aerial.jpg", "yard_shop_10.jpg", "yard_shop_front.jpg", "yard_shop_ortho.jpg", "yard_wire_10.jpg", "yard_wire_junction.jpg"])

T1["yard_canopy"] = dict(
    name="Building-materials yard, open canopy", storeys=1, ground=-1.3, h=5.2, z_top=3.95, roof="shed", roof_mat="corrugated_white",
    outline=[(130.2, -39.95), (133.0, -43.15), (115.1, -56.65), (112.7, -53.6)],
    parts=[dict(id="canopy", poly=[(130.2, -39.95), (133.0, -43.15), (115.1, -56.65), (112.7, -53.6)], z0=-1.3, z1=3.62, wall=None, roof=dict(kind="shed", mat="corrugated_white", z_low=3.62, z_high=3.95, low_edge="NW"),
                note="white trapezoidal sheets with a white eaves gutter 0.2 m; leans on the hall wall at the back, dark steel posts 0.12 m every 5.5 m along the front, back wall in light sheets, SW end closed with white sheets")],
    facade=dict(wall=None, rhythm="open to the NW", colours={"steel": "#4a4a48", "roof": "#eceeed", "curtain": "#a8431f"}), features=[], roof_details=[],
    free=[*[dict(kind="tarpaulin", poly=p, z=-1.4, h=4.9, mat="tarp_orange", note="orange-red curtain gathered at the end of the canopy, 0.4 m thick at the top, 1.2 m wide at the foot") for p in ([(129.0, -40.9), (129.9, -40.2), (130.3, -40.8), (129.4, -41.5)], [(112.3, -53.9), (113.2, -53.1), (113.7, -53.8), (112.8, -54.6)])],
          *[dict(kind="board_stack", p=p, z=-1.35, size=[2.5, 1.25, h], bearing=52, mat=m, note="boards 2.5 x 1.25 m on wooden bearers, bundles of 0.35 m") for p, h, m in [
              ((127.9, -42.9), 1.7, "board_blue"), ((125.3, -44.9), 3.4, "board_blue"), ((122.6, -46.9), 3.6, "board_blue"), ((119.9, -48.9), 3.4, "board_blue"), ((117.2, -50.9), 2.6, "board_grey"), ((114.8, -52.9), 3.2, "board_grey"),
              ((124.5, -43.9), 1.2, "board_grey"), ((121.7, -45.9), 1.5, "board_teal"), ((118.9, -47.9), 1.9, "board_pink"), ((116.3, -50.0), 1.2, "board_grey"), ((113.9, -51.6), 1.9, "board_teal"), ((112.6, -51.0), .8, "board_teal")]]],
    description="""Long narrow canopy, 22 x 4 m, white ribbed roof z 3.6 to 3.95, open towards our SE facade 25 m away. Below it two rows of plaster-board and insulation stacks in blue, teal, pink and grey wrapping: the rear row nearly reaches the roof, the front row is lower and sticks out 0.5 m. A gathered orange-red curtain hangs at each end. Everything below is in deep shade before noon.""",
    refs=["yard_aerial.jpg", "yard_canopy_front.jpg", "yard_ortho.jpg", "yard_wire_10.jpg", "yard_wire_junction.jpg"])

T1["yard_hall"] = dict(
    name="Building-materials yard, vaulted hall", storeys=1, ground=-1.2, h=5.4, z_top=7.15, roof="vault", roof_mat="metal_white_painted",
    outline=[(130.4, -45.15), (133.4, -46.4), (136.8, -48.8), (139.2, -51.9), (139.65, -54.6), (125.45, -68.7), (114.6, -56.75)],
    parts=[dict(id="hall", poly=[(130.4, -45.15), (133.4, -46.4), (136.8, -48.8), (139.2, -51.9), (139.65, -54.6), (125.45, -68.7), (114.6, -56.75)], z0=-1.2, z1=4.2, wall="corrugated_white",
                roof=dict(kind="vault", mat="metal_white_painted", z_eave=4.2, z_crown=7.1, axis=[(135.7, -49.2), (120.0, -62.75)]),
                note="barrel vault, circular arc of radius 8.8 m at the NE end: z above the NE gable, metres from the N corner: 0 4.2, 1.4 5.0, 2.5 6.0, 4 6.65, 5.9 7.1, 7.2 7.15; eaves z 4.5 at the W corner. The NE roof edge bows out 1 m in front of the gable at the crown. Sprayed white foam and paint: smooth, lumpy, no ribs visible, grey dirt streaks along the lower third")],
    facade=dict(wall="corrugated_white", rhythm="closed; the SW end touches the office block, the NW side is hidden by the canopy", colours={"wall": "#dadddc", "roof": "#f0efea", "dirt": "#b9b8b2"}),
    features=[dict(kind="gate", a=(130.4, -45.15), b=(139.65, -54.6), s=[4.0, 8.4], z=[-1.2, 2.6], mat="door_steel", note="opening below the blue-grey canopy, in shade")],
    roof_details=[*[dict(kind="roof_vent", p=p, h=.4, mat="steel_galv", note="gooseneck vent 0.12 m thick") for p in [(131.4, -52.65), (129.0, -53.75), (130.0, -54.9), (127.7, -56.0), (125.0, -57.0), (126.3, -58.5), (123.65, -59.6), (122.4, -62.45), (120.7, -60.6)]],
                  dict(kind="banner", poly=[(116.6, -57.3), (118.6, -55.9), (120.5, -58.4), (118.6, -60.1)], mat="sign_white", text="כנען", note="advertising sheet lying on the lower SW end of the vault; blue print in the panoramas, faded to grey-brown in 2026")],
    free=[dict(kind="canopy", poly=[(135.7, -44.0), (139.9, -48.2), (138.3, -50.9), (133.5, -46.6)], z=-1.2, h=4.0, mat="corrugated_blue", note="pale blue-grey ribbed sheets on a red-brown steel frame in front of the NE gable, falls 0.3 m to the NE")],
    description="""The dominant roof of the yard: a 20 m long vaulted hall, 13.2 m wide at the NE and 16 m at the SW end, painted white (eaves z 4.2, crown 7.1), axis NE-SW, 30 m from our SE facade and very visible from the SE offices and the roof garden. No ribs: a smooth, slightly lumpy sprayed skin with streaks, nine small bent vent pipes in two rows, an advertising sheet at the SW end.""",
    refs=["yard_aerial.jpg", "yard_store_10.jpg", "yard_office_10.jpg", "yard_ortho.jpg", "yard_wire_10.jpg", "yard_wire_junction.jpg"])

T1["yard_store"] = dict(
    name="Building-materials yard, metal store", storeys=1, ground=-1.2, h=4.1, z_top=3.95, roof="shed", roof_mat="corrugated_white",
    outline=[(140.65, -46.0), (151.9, -35.3), (159.8, -42.3), (145.4, -51.2), (145.0, -53.0), (142.2, -57.8), (138.1, -51.3), (142.1, -47.0)],
    parts=[
        dict(id="store", poly=[(140.65, -46.0), (151.9, -35.3), (156.6, -39.4), (144.1, -49.5), (142.1, -47.0)], z0=-1.2, z1=2.85, wall="corrugated_grey", roof=dict(kind="shed", mat="corrugated_white", z_low=2.8, z_high=3.55, low_edge="NW"), note="NW wall stands 1.2 m behind the eaves; ribs run NW-SE"),
        dict(id="store_back", poly=[(156.6, -39.4), (159.8, -42.3), (145.4, -51.2), (144.1, -49.5)], z0=-1.6, z1=2.9, wall="corrugated_grey", roof=dict(kind="shed", mat="corrugated_white", z_low=2.8, z_high=3.55, low_edge="SE"), note="falls the other way; ragged sheet ends, half covered by tree crowns"),
        dict(id="box", poly=[(142.1, -47.0), (145.0, -52.0), (142.2, -57.8), (138.1, -51.3)], z0=-1.3, z1=3.9, wall="corrugated_white", roof=dict(kind="shed", mat="corrugated_white", z_low=2.9, z_high=3.95, low_edge="SE"), note="taller lean-to between the store and the hall"),
        dict(id="north_lean_to", poly=[(151.5, -33.3), (153.0, -35.1), (150.8, -36.7), (148.6, -34.6)], z0=-1.8, z1=1.4, wall="stucco_white", roof=dict(kind="shed", mat="corrugated_white", z_low=1.4, z_high=1.8, low_edge="NW"), note="small white shed at the N end, wall 1.6 m wide visible, the rest in shrubs"),
    ],
    facade=dict(wall="corrugated_grey", rhythm="NW wall: pale-grey vertical ribs, dark open door 2.45 m wide, yellow poster and notices right of it, dark rail of a sliding door along the top, shelf rack with timber left of the door; SE wall not visible", colours={"wall": "#c3cbd0", "roof": "#f0f1ef", "poster": "#e3c11f"}),
    features=[dict(kind="gate", a=(140.65, -46.0), b=(151.9, -35.3), s=[5.6, 8.1], z=[-1.2, 1.55], mat="door_steel", note="stands open: dark interior"),
              dict(kind="poster", a=(140.65, -46.0), b=(151.9, -35.3), s=[4.1, 4.9], z=[-.2, .9], mat="sign_yellow"), dict(kind="rail", a=(140.65, -46.0), b=(151.9, -35.3), s=[2.6, 10.9], z=[1.75, 1.95], mat="metal_black", note="track of the sliding door"),
              dict(kind="shelf_rack", a=(140.65, -46.0), b=(151.9, -35.3), s=[9.2, 12.8], z=[-1.2, 1.5], mat="wood_reclaimed", note="stands in front of the wall: three shelves with laths, reeds, rolls")],
    roof_details=[dict(kind="skylight", poly=[(148.0, -46.4), (147.3, -47.1), (145.8, -45.6), (146.55, -44.95)], z=3.33, mat="glass_green", note="translucent sheets, look dark")],
    free=[dict(kind="pallet_goods", p=(144.4, -43.6), z=-1.2, size=[1.2, 4.6, .8], bearing=44, mat="plastic_white", note="long bundles in white film on trestles"), dict(kind="pallet_goods", p=(147.4, -39.0), z=-1.2, size=[1.6, 1.4, 1.5], bearing=44, mat="paint_blue", note="blue and white sacks")],
    description="""Metal store at the end of the yard, 45 m from our SE corner: white ribbed roof (eaves z 2.8, ridge 3.55) 15.5 m long, 6 m deep at the SW and 10 m at the NE end, partly under tree crowns; a taller white lean-to joins it to the vaulted hall. The pale-grey ribbed front with the dark open door closes the view through the yard lane.""",
    refs=["yard_aerial.jpg", "yard_store_10.jpg", "yard_store_front.jpg", "yard_store_ortho.jpg", "yard_wire_10.jpg", "yard_wire_junction.jpg"])

T1["yard_office"] = dict(
    name="Building-materials yard, office", storeys=2, ground=-1.15, h=6.7, z_top=5.5, roof="flat", roof_mat="roof_membrane",
    outline=[(113.0, -54.1), (111.3, -54.9), (110.3, -55.9), (110.0, -57.0), (110.1, -58.4), (110.8, -59.7), (111.9, -60.8), (110.1, -63.5), (116.8, -69.25), (117.6, -69.2), (118.0, -69.7), (121.6, -73.1), (125.3, -68.8), (116.6, -59.2), (114.9, -57.4)],
    parts=[
        dict(id="rounded", poly=[(113.0, -54.1), (111.3, -54.9), (110.3, -55.9), (110.0, -57.0), (110.1, -58.4), (110.8, -59.7), (111.9, -60.8), (113.6, -61.4), (115.2, -59.3), (114.6, -57.2)], z0=-1.2, z1=2.05, wall="stucco_beige", roof=dict(kind="flat", mat="roof_membrane", z=2.0),
             note="closed curved wall, grey and patched render, roof flush with the wall; a flat white panel 1.6 x 0.9 m lies on it at (111.1,-58.2)"),
        dict(id="strip", poly=[(111.9, -60.8), (110.1, -63.5), (116.8, -69.25), (117.8, -68.2), (113.4, -62.6), (113.6, -61.4)], z0=-1.1, z1=2.4, wall="stucco_beige", roof=dict(kind="flat", mat="roof_membrane", z=2.35),
             note="0.35 m higher than the rounded part. Its W end is a rounded white roof slab over a recessed entrance porch 2.2 m deep with one round pillar 0.3 m at (111.0,-63.6)"),
        dict(id="upper", poly=[(116.6, -59.2), (115.5, -59.3), (113.15, -62.55), (118.5, -68.4), (122.2, -71.9), (125.3, -68.8)], z0=2.2, z1=5.45, wall="stucco_beige", roof=dict(kind="flat", mat="roof_membrane", z=5.4), note="flat roof with a thin projecting edge, two-storey block; lower storey is hidden behind the strip"),
        dict(id="lean_to", poly=[(118.0, -69.7), (119.3, -68.8), (122.6, -72.0), (121.6, -73.1)], z0=-1.0, z1=4.4, wall="stucco_beige", roof=dict(kind="shed", mat="corrugated_white", z_low=4.2, z_high=5.0, low_edge="SW"), note="small upper room at the SE end, dark door facing NW"),
    ],
    facade=dict(wall="stucco_beige", rhythm="irregular: single small white windows, stains, steel brackets; no shop window", colours={"wall": "#d9d2c3", "stained": "#a9a69d", "white": "#efeee9"}),
    features=[
        dict(kind="window", a=(113.0, -54.1), b=(111.3, -54.9), s=[.35, 1.35], z=[.1, 1.0], mat="window_dark", frame="alu_white", note="small window with two open white shutters 0.45 m wide"),
        dict(kind="lamp", a=(111.3, -54.9), b=(110.3, -55.9), s=[.3, .5], z=[1.2, 1.45], mat="metal_black"),
        dict(kind="sign", a=(110.0, -57.0), b=(110.1, -58.4), s=[.5, 1.0], z=[.9, 1.15], text="", colour="#c0392b", note="small faded red text"),
        dict(kind="porch", a=(111.9, -60.8), b=(110.1, -63.5), s=[.6, 3.2], z=[-1.1, 1.75], mat="stucco_white", note="recessed entrance, white inside, high louvre window left of the opening and two small dark windows above the door"),
        dict(kind="window", a=(115.5, -59.3), b=(113.15, -62.55), s=[1.5, 2.5], z=[3.1, 4.15], mat="window_dark", frame="alu_white", note="two sashes, drip moulding 1.7 m long above; the wall is grey stained render"),
        dict(kind="window_rows", a=(113.15, -62.55), b=(118.5, -68.4), s=[2.3, 5.4], z=[3.4, 4.4], rows=1, pitch=1.9, size=[.6, 1.0], mat="window_dark", note="two narrow windows, rust runs below them; three thin steel brackets carry nothing"),
        dict(kind="door", a=(118.0, -69.7), b=(119.3, -68.8), s=[.3, 1.2], z=[2.5, 4.4], mat="door_steel", note="open, dark"),
    ],
    roof_details=[dict(kind="ac_unit", p=(112.55, -59.05), z=2.0, size=[.85, .35, .65], bearing=320, mat="metal_white")],
    free=[
        dict(kind="billboard", a=(116.3, -59.4), b=(118.3, -67.0), bearing=255, z=[6.1, 8.15], mat="sign_white", text="כנען / הרשת המקצועית לבונה ולמשפץ", colour="#111111", note="stands on the roof of the upper block on four black posts with raking struts to the NE. White board: right half the first word, heavy black letters 1 m high in a black frame; left half a pale second word; one line 0.35 m high below. Faces the junction and our building"),
        dict(kind="billboard", a=(118.3, -67.0), b=(125.5, -68.9), bearing=195, z=[6.25, 8.1], mat="sign_white", text="כנען", colour="#111111", back="metal_white", note="second board, forms a V with the first; front towards traffic from the SE, not seen by us. Its back faces our building: eight light-grey sheets in two rows on a black frame, the last two rusty brown, black posts every 1.9 m and raking struts"),
        dict(kind="billboard", a=(83.05, -57.15), b=(88.25, -54.7), bearing=155, z=[4.05, 6.05], mat="sign_white", back="metal_blue", colour="#111111", posts=3, z_foot=.3, note="road corner of the yard, 5.8 x 2 m on three black posts down to the ground. Front towards the traffic from the SE (content not seen by any camera), back towards our building: blue-grey sheets in a black frame, 5 x 3 fields"),
        *[dict(kind="profile_rack", p=p, z=-1.0, size=[1.3, 6.0, 1.7], bearing=136, mat="steel_galv", note="cantilever rack with bundles of galvanised profiles 3 to 6 m long, in front of the SW wall") for p in [(112.6, -66.6), (116.6, -70.6)]],
    ],
    description="""Beige office of the yard, 35 m from our S corner. A single-storey part with a rounded, closed NW end (roof z 2.05) next to the canopy, a slightly higher strip along the road side with a white entrance porch, and behind it a two-storey block (roof z 5.45) with one small window towards us. On the block stand two large white billboards in a V on black steel posts, the most eye-catching object of the yard: we read the first one and see the grey back of the second. Render patched, grey streaks, rust. A third billboard stands at the road corner beside the sidewalk.""",
    refs=["yard_aerial.jpg", "yard_office_10.jpg", "yard_office_front.jpg", "yard_corner_10.jpg", "yard_office_ortho.jpg", "yard_wire_10.jpg", "yard_wire_junction.jpg"])

T1["cemetery_house"] = dict(
    name="Old cemetery, flat-roofed prayer house", storeys=1, ground=-2.3, h=3.1, z_top=.85, roof="flat", roof_mat="concrete_weathered",
    outline=[(143.7, -114.3), (154.0, -103.2), (157.5, -107.9), (148.0, -118.5)],
    parts=[dict(id="house", poly=[(143.7, -114.3), (154.0, -103.2), (157.5, -107.9), (148.0, -118.5)], z0=-2.4, z1=.8, wall="stone_beige", roof=dict(kind="flat", mat="concrete_weathered", z=.65), note="built into the slope: the NW wall stands 3 m free, on the SE side the roof lies only about 1 m above the ground and is edged by a row of field stones; a second, 0.5 m lower slab strip 1 m wide runs along the NW and SW edge")],
    facade=dict(wall="stone_beige", rhythm="old rubble masonry with traces of render, two dark door openings towards the NW, hidden by a row of olive trees", colours={"wall": "#b9b0a0", "roof": "#b3aca3", "edge": "#d8d4cb"}),
    features=[*[dict(kind="opening", a=(143.7, -114.3), b=(154.0, -103.2), s=s, z=[-2.3, -.2]) for s in ([6.6, 7.9], [10.6, 11.8])]],
    roof_details=[dict(kind="kerb", path=[(144.9, -114.3), (154.1, -105.0), (157.0, -108.2), (148.2, -117.2), (144.9, -114.3)], z=.65, h=.15, w=.15, mat="stucco_white", note="white-washed upstand round the slab"),
                  dict(kind="kerb", path=[(147.6, -111.7), (149.6, -113.8)], z=.65, h=.12, w=.12, mat="stucco_white"), dict(kind="kerb", path=[(152.2, -106.9), (155.4, -110.2)], z=.65, h=.08, w=.1, mat="concrete_light")],
    description="""Low old stone building with a flat concrete roof in the middle of the cemetery, 15 x 6 m, long side parallel to the cypress avenue. From our building only the pale roof slab with its white edge is visible between olive trees and cypresses; no parapet, stained grey-beige.""", refs=["cemetery_house_10.jpg", "cemetery_house_ortho.jpg", "cemetery_house_wire.jpg"])

T1["container_white"] = dict(
    name="White container on the lot across HaShalom", storeys=1, ground=-3.1, h=2.4, z_top=-.7, roof="flat", roof_mat="corrugated_white",
    outline=[(166.1, -7.3), (170.9, -6.9), (171.1, -9.4), (166.3, -9.8)], parts=[dict(id="box", poly=[(166.1, -7.3), (170.9, -6.9), (171.1, -9.4), (166.3, -9.8)], z0=-3.1, z1=-.7, wall="corrugated_white", roof=dict(kind="flat", mat="corrugated_white", z=-.7))],
    facade=dict(wall="corrugated_white"), features=[], roof_details=[], description="""Single white container, 4.8 x 2.5 m and 2.4 m high, standing alone on bare ground between the scrub and the light gravel track east of the turning loop, long side almost east-west. Smooth white flat roof with a narrow raised rim, clean. The sides are not visible in any picture: assume white trapezoidal sheet with corner posts, one door and one small window with a grille on the long side facing the track (south), standing on concrete blocks 0.15 m high.""", refs=["container_white_ortho.jpg"])

T1["cemetery_box"] = dict(
    name="Old cemetery, mausoleum roof", storeys=1, ground=-.6, h=2.6, z_top=2.0, roof="flat", roof_mat="concrete_light",
    outline=[(141.5, -149.8), (146.3, -150.1), (146.5, -153.9), (141.4, -153.9)], parts=[dict(id="box", poly=[(141.5, -149.8), (146.3, -150.1), (146.5, -153.9), (141.4, -153.9)], z0=-.6, z1=2.0, wall="stone_cream", roof=dict(kind="flat", mat="concrete_light", z=2.0))],
    facade=dict(wall="stone_cream"), features=[dict(kind="opening", a=(141.5, -149.8), b=(141.4, -153.9), s=[1.2, 2.6], z=[-.6, 1.4])], roof_details=[], description="""Small grave building (mausoleum) in the southern part of the old cemetery near the road, 4.9 x 4.0 m and 2.6 m high. Flat pale concrete slab without parapet, projecting about 0.25 m, evenly light grey with a slightly darker SE quarter. The walls are hidden behind the cypress group in the panoramas: assume cream limestone ashlar and one open entrance 1.4 m wide on the west side. White marble grave slabs stand close to its north and east sides, a round green bush 1 m south of it.""", refs=["cemetery_from_10.jpg"])

T1["ruin_ne"] = dict(
    name="Concrete ruin in the scrub", storeys=1, ground=-5.3, h=2.8, z_top=-2.5, roof="flat", roof_mat="concrete_weathered",
    outline=[(208.75, 5.2), (217.35, 13.1), (220.75, 9.5), (212.15, 1.6)], parts=[dict(id="ruin", poly=[(208.75, 5.2), (217.35, 13.1), (220.75, 9.5), (212.15, 1.6)], z0=-5.6, z1=-2.5, wall="concrete_weathered", roof=dict(kind="flat", mat="concrete_weathered", z=-2.5), note="roof slab over the whole length except the small court on the SE side")],
    facade=dict(wall="concrete_weathered"), features=[], roof_details=[dict(kind="open_court", poly=[(213.85, 6.3), (216.2, 8.25), (217.65, 6.6), (215.2, 4.55)], z=-5.3, note="no roof here: open to the ground, walls 0.25 m thick on all sides standing to roof height, pale trodden floor"),
        dict(kind="kerb", path=[(208.75, 5.2), (217.35, 13.1), (220.75, 9.5), (212.15, 1.6), (208.75, 5.2)], z=-2.5, h=.12, w=.25, mat="concrete_light", note="pale worn upstand round the roof")],
    description="""Old abandoned concrete shed, 11.7 x 4.9 m, about 2.8 m high, long side parallel to the sheet hoarding that runs 1.5 m behind its NW wall. Flat concrete roof slab with a pale worn upstand 0.25 m wide all round, covered with grey dust, gravel and small rubble, more of it at the SW end. In the SE side, 4.4 m from the S corner, a roofless court of about 3 x 2.1 m with walls at full height and a pale trodden floor. Bare raw concrete walls with dark streaks; the E corner stands under the crown of a big tree, scrub grows along the NW wall. Doors and windows are not visible in any picture: assume one door hole into the court and two small square window holes in the SW and NW walls.""", refs=["ruin_ne_ortho.jpg"])
