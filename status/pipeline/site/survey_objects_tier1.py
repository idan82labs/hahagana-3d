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
    name="Fire and rescue station", storeys=1, ground=2.3, h=5.4, z_top=8.5, roof="flat", roof_mat="roof_membrane",
    outline=[(-6.8, -29.7), (-19.4, -40.6), (-16.9, -44.0), (-17.4, -44.8), (-12.6, -49.8), (-11.1, -47.9), (-9.4, -49.6), (.1, -59.8), (8.2, -52.9), (-1.0, -42.6), (2.6, -38.9), (-3.4, -31.9), (-4.1, -32.7)],
    parts=[
        dict(id="office", poly=[(-6.8, -29.7), (-19.4, -40.6), (-16.9, -44.0), (-17.4, -44.8), (-12.6, -49.8), (-11.1, -47.9), (-9.4, -49.6), (-1.0, -42.6), (2.6, -38.9), (-3.4, -31.9), (-4.1, -32.7)],
             z0=1.7, z1=7.6, wall="stone_cream", roof=dict(kind="flat", mat="roof_membrane", z=6.7)),
        dict(id="garage", poly=[(-1.0, -42.6), (-9.4, -49.6), (.1, -59.8), (8.2, -52.9)], z0=2.9, z1=8.5, wall="stucco_cream", roof=dict(kind="flat", mat="roof_membrane", z=8.0)),
        dict(id="patio_roof", poly=[(-14.1, -41.9), (-7.6, -36.6), (-2.7, -42.3), (-9.4, -47.9)], z0=1.7, z1=6.5, wall="stucco_cream", roof=dict(kind="shed", mat="corrugated_white", z_low=5.9, z_high=6.3, low_edge="SE"), note="sunken centre of the office part, white corrugated sheets behind 1 m parapets"),
    ],
    facade=dict(wall="stone_cream", frame="alu_dark", rhythm="office: horizontal dark window strip 1.1 high round the N corner, single 1.2 x 1.2 windows with grilles on the NW side every 3 m; garage: three gates between grey piers under a red header",
                colours={"wall": "#ddd3c0", "gate": "#b3261e", "pier": "#8f8f8c", "header": "#a92a22", "parapet": "#efece4"}),
    features=[
        *[dict(kind="gate", a=(-1.0, -42.6), b=(8.2, -52.9), s=s, z=[2.9, 7.1], mat="door_red", note="red sectional gate 3.6 x 4.2, second panel from the top is a white-framed glazed strip") for s in ([.75, 4.35], [5.1, 8.7], [9.45, 13.05])],
        dict(kind="band", a=(-1.0, -42.6), b=(8.2, -52.9), s=[0, 13.8], z=[7.1, 7.7], mat="metal_red", note="red header above the gates, white parapet above it"),
        dict(kind="sign", a=(-19.4, -40.6), b=(-6.8, -29.7), s=[5.0, 12.5], z=[6.0, 6.8], text="תחנת כיבוי והצלה", colour="#7c1f1a", note="dark-red metal letters near the top of the NW wall"),
        dict(kind="window_strip", a=(-19.4, -40.6), b=(-6.8, -29.7), s=[12.6, 16.6], z=[3.4, 4.5], mat="window_dark"),
        dict(kind="window_strip", a=(-6.8, -29.7), b=(-4.1, -32.7), s=[0, 3.6], z=[3.4, 4.5], mat="window_dark"),
        dict(kind="window_rows", a=(-19.4, -40.6), b=(-6.8, -29.7), s=[1.2, 11.4], z=[3.4, 4.6], rows=1, pitch=3.0, size=[1.2, 1.2], mat="window_dark"),
        dict(kind="door", a=(-3.4, -31.9), b=(2.6, -38.9), s=[3.2, 4.4], z=[1.8, 4.0], mat="door_red"),
        dict(kind="window_rows", a=(-3.4, -31.9), b=(2.6, -38.9), s=[.6, 9.0], z=[3.2, 4.4], rows=1, pitch=2.1, size=[1.3, 1.2], mat="window_dark"),
    ],
    roof_details=[
        *[dict(kind="solar", poly=p, z=z, tilt=10, face="SW", mat="solar_panel") for p, z in [
            ([(-18.2, -40.4), (-7.7, -30.7), (-5.4, -32.3), (-16.0, -41.6)], 7.0), ([(-6.9, -35.8), (-4.4, -33.8), (-3.0, -35.4), (-5.2, -37.4)], 7.0), ([(-3.3, -39.9), (.25, -35.7), (2.1, -38.5), (-1.9, -41.9)], 7.0),
            ([(-16.6, -42.9), (-15.2, -41.8), (-10.5, -46.8), (-12.4, -48.3)], 7.0), ([(-8.3, -49.3), (-1.3, -43.3), (6.3, -52.1), (-.4, -58.2)], 8.3)]],
        dict(kind="ac_unit", p=(-8.9, -44.6), size=[1.0, .5, .9], bearing=45, mat="metal_white"), dict(kind="ac_unit", p=(-10.4, -43.2), size=[1.0, .5, .9], bearing=45, mat="metal_white"),
    ],
    free=[
        dict(kind="shade_canopy", poly=[(13.6, -44.6), (20.4, -39.6), (22.2, -42.0), (15.4, -46.9)], h=3.2, mat="shade_net_green", note="dark-green shade net on four steel posts"),
        dict(kind="shed", poly=[(21.6, -43.6), (24.6, -43.6), (24.6, -46.4), (21.6, -46.4)], h=2.6, mat="corrugated_white"),
        dict(kind="ladder_mast", p=(19.4, -49.2), h=9.0, mat="metal_red", note="red training ladder / antenna mast"),
        dict(kind="trailer", p=(16.5, -35.5), size=[4.0, 2.0, 1.9], bearing=62, mat="metal_red"),
        dict(kind="flag_pole", p=(2.6, -29.8), h=7.0), dict(kind="flag_pole", p=(4.0, -29.4), h=7.0),
    ],
    description="""Fire and rescue station on the south side of the junction, 72 m from our W corner, on a yard 2-3 m above the road.
Two volumes: a low cream office part (stone cladding in 0.3 m courses, top z 7.6) with a chamfered N corner and a dark window strip, and a taller garage (top z 8.5) with three red sectional gates facing NE to the yard, grey concrete piers and a red header. Both flat roofs are nearly covered with solar panels (rows of dark blue modules, 10 degrees).
Yard in front (NE and E): asphalt, red trailers, a green shade canopy on posts, a white shed, a red ladder mast, two flags. Towards the junction a cream wall with piers every 2.5 m and white/grey railing panels, 6 cypress-like conifers and jacaranda trees; sliding white gate from (3.7,-26.7) to (12.7,-24.5).""",
    refs=["fire_police_aerial.jpg", "fire_police_photo.jpg", "fire_police_ortho.jpg"])

T1["police"] = dict(
    name="Municipal control centre and police", storeys=2, ground=3.1, h=8.7, z_top=12.4, roof="flat", roof_mat="roof_membrane",
    outline=[(18.7, -53.3), (.4, -67.7), (10.1, -79.6), (28.2, -65.5), (25.7, -62.2), (27.0, -61.2), (21.4, -54.0), (20.1, -55.0)],
    parts=[
        dict(id="main", poly=[(18.7, -53.3), (.4, -67.7), (10.1, -79.6), (28.2, -65.5), (25.7, -62.2), (20.1, -55.0)], z0=3.1, z1=11.8, wall="stone_cream", roof=dict(kind="flat", mat="roof_membrane", z=10.9)),
        dict(id="ne_panel", poly=[(20.1, -55.0), (25.7, -62.2), (27.0, -61.2), (21.4, -54.0)], z0=5.6, z1=12.4, wall="stone_cream", roof=dict(kind="flat", mat="stone_cream", z=12.4), note="blank stone panel projecting 1.6 m over the entrance"),
        dict(id="skylight", poly=[(11.4, -65.0), (15.0, -61.8), (20.0, -66.5), (15.7, -69.3)], z0=10.9, z1=12.3, wall="stucco_white", roof=dict(kind="flat", mat="roof_membrane", z=12.3)),
    ],
    facade=dict(wall="stone_cream", frame="alu_dark", rhythm="coursed cream Jerusalem stone 0.3 x 0.6; NW side two rows of 0.9 x 0.9 windows every 2.6 m, a string course at z 7.4 and one tall slot window; NE side blank panel with lettering, two bays of grilled windows left of it",
                colours={"wall": "#e2d8c3", "lettering": "#2b2b2b", "screen": "#9ea1a2"}),
    features=[
        dict(kind="sign", a=(21.4, -54.0), b=(27.0, -61.2), s=[1.0, 8.0], z=[9.4, 11.2], text="המוקד העירוני נשר / משטרת ישראל", colour="#2b2b2b", note="two lines of dark metal letters, round municipal and police emblems left of them"),
        dict(kind="screen", a=(21.4, -54.0), b=(27.0, -61.2), s=[1.4, 7.9], z=[5.7, 9.2], mat="metal_perforated_grey", note="grey perforated screen 6.5 x 3.7 m below the lettering"),
        dict(kind="door", a=(21.4, -54.0), b=(27.0, -61.2), s=[3.4, 5.6], z=[3.1, 5.4], mat="glass_door"),
        dict(kind="window_rows", a=(25.7, -62.2), b=(28.2, -65.5), s=[.3, 3.8], z=[4.2, 9.8], rows=2, pitch=1.9, size=[1.3, 1.7], mat="window_dark", note="dark grilles"),
        dict(kind="window_rows", a=(.4, -67.7), b=(18.7, -53.3), s=[1.5, 19.0], z=[4.6, 9.9], rows=2, pitch=2.6, size=[.9, .9], mat="window_dark"),
        dict(kind="window", a=(.4, -67.7), b=(18.7, -53.3), s=[19.8, 20.5], z=[4.2, 10.2], mat="window_dark", note="tall slot of the stair"),
        dict(kind="window_rows", a=(10.1, -79.6), b=(.4, -67.7), s=[1.5, 13.8], z=[4.6, 9.9], rows=2, pitch=2.8, size=[1.0, 1.1], mat="window_dark"),
        dict(kind="window_rows", a=(28.2, -65.5), b=(10.1, -79.6), s=[1.5, 21.4], z=[4.6, 9.9], rows=2, pitch=2.8, size=[1.0, 1.1], mat="window_dark"),
    ],
    roof_details=[
        *[dict(kind="solar", poly=p, z=11.2, tilt=10, face="SW", mat="solar_panel") for p in [
            [(14.7, -58.5), (18, -55.9), (26.4, -65.9), (23.2, -68.6)], [(5.95, -67.2), (8.9, -64.7), (16.7, -73.8), (13.9, -76.5)], [(15.8, -69.7), (18.7, -67.1), (21.5, -70), (18, -72.5)],
            [(3.9, -71.3), (5.3, -70.4), (11.4, -77.9), (10.3, -78.8)], [(8.9, -62.2), (11.4, -60.2), (12.8, -61.8), (10.4, -63.8)], [(9.4, -74.7), (10.4, -74), (11.9, -75.9), (10.8, -76.8)]]],
        *[dict(kind="ac_unit", p=p, size=[1.0, .45, .9], bearing=128, mat="metal_white") for p in [(20.9, -57.4), (21.7, -58.4), (22.5, -59.4), (23.3, -60.4), (24.1, -61.4), (12.6, -62.6), (3.0, -68.6), (4.0, -67.8), (16.4, -74.0), (17.4, -73.2), (18.4, -72.4), (19.4, -71.6), (20.4, -70.8), (24.6, -66.6), (22.0, -61.8)]],
        dict(kind="antenna", p=(19.6, -56.2), h=4.0),
    ],
    free=[dict(kind="water_tank", p=(4.4, -94.5), size=[3.0, 2.2, 2.4], bearing=52, mat="metal_white"), dict(kind="container", p=(7.8, -96.3), size=[3.2, 1.9, 2.2], bearing=52, mat="metal_white"),
          dict(kind="flag_pole", p=(29.8, -62.3), h=6.5), dict(kind="flag_pole", p=(30.6, -63.3), h=6.5)],
    description="""Two-storey public building of cream coursed stone, 60 m SW of our facade behind the bus shelter and a row of trees. Compact block 21 x 15 m, parapet z 11.8; the entrance side (NE, towards the road) has a blank stone panel 1.6 m in front of the wall with two lines of dark lettering and a grey perforated screen below it.
Flat light roof with six dark solar fields, a white skylight box in the middle and about 15 small AC units along the NE and SE edge. Dark steel picket fence 1.8 m on a low stone wall round the yard, two flags at the entrance.""",
    refs=["fire_police_aerial.jpg", "fire_police_photo.jpg", "fire_police_ortho.jpg", "police_front.jpg"])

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
          dict(kind="flag_pole", p=(33.0, -80.2), h=7.0), dict(kind="flag_pole", p=(34.0, -79.4), h=7.0)],
    description="""Single-storey ambulance station 67 m SW of our facade, next to the police building. The red mono-pitch roof over four open bays (always one or two yellow-white ambulances inside) faces NW and is held between two cream stone fin walls whose top edges sweep up to the back. Behind it the main block with a flat ribbed beige metal roof. Two flags, red clay-paver apron.""",
    refs=["ambulance_aerial.jpg", "ambulance_rulers.jpg", "ambulance_side.jpg"])

T1["yard_shop"] = dict(
    name="Building-materials yard, shop", storeys=1, ground=-1.1, h=4.2, z_top=3.4, roof="shed", roof_mat="corrugated_white",
    outline=[(126.3, -27.85), (135.9, -18.45), (147.6, -30.6), (139.2, -39.0)],
    parts=[
        dict(id="shop", poly=[(126.3, -27.85), (131.9, -22.2), (141.9, -32.5), (137.3, -37.25)], z0=-1.0, z1=2.6, wall="stucco_lightblue", roof=dict(kind="shed", mat="corrugated_white", z_low=2.6, z_high=3.4, low_edge="SW")),
        dict(id="open_shed", poly=[(131.9, -22.2), (135.9, -18.45), (147.6, -30.6), (143.8, -34.4)], z0=-1.1, z1=2.3, wall=None, roof=dict(kind="shed", mat="corrugated_grey", z_low=2.3, z_high=2.8, low_edge="NE"), note="open on the NE side, steel posts every 4 m"),
        dict(id="annex", poly=[(137.3, -37.25), (141.9, -32.5), (143.8, -34.4), (139.2, -39.0)], z0=-1.3, z1=1.2, wall="stucco_lightblue", roof=dict(kind="shed", mat="corrugated_grey", z_low=.8, z_high=1.6, low_edge="SE")),
    ],
    facade=dict(wall="stucco_lightblue", rhythm="open shop front on the SW side under a white fascia 0.6 high with an orange sign; one barred brown window and an AC unit on the NW wall", colours={"wall": "#c4d0d4", "roof": "#e9ebea", "sign": "#e2731d"}),
    features=[
        dict(kind="opening", a=(126.3, -27.85), b=(137.3, -37.25), s=[1.0, 10.5], z=[-1.0, 1.7], note="shop front: three roller shutters, usually open, goods on racks behind"),
        dict(kind="sign", a=(126.3, -27.85), b=(137.3, -37.25), s=[2.0, 9.0], z=[1.9, 2.55], text="", colour="#e2731d", note="orange fascia sign, lettering not legible"),
        dict(kind="window", a=(126.3, -27.85), b=(131.9, -22.2), s=[2.6, 3.8], z=[.2, 1.3], mat="window_dark", note="brown frame with bars"),
        dict(kind="ac_unit", a=(126.3, -27.85), b=(131.9, -22.2), s=[4.6, 5.5], z=[1.4, 2.0], mat="metal_white"),
    ],
    roof_details=[], description="""Low shop and store of the yard directly behind our plot (SE side), 20 m from the building: long light-blue rendered shed 14 x 8 m with a white ribbed mono-pitch roof, a lower open steel shed along its NE side and a small lean-to at the SE end. Everything is used and dusty: rust streaks on the sheets, pallets against the walls.""",
    refs=["yard_from_10.jpg", "yard_rulers.jpg", "yard_ortho.jpg"])

T1["yard_canopy"] = dict(
    name="Building-materials yard, open canopy", storeys=1, ground=-.1, h=3.6, z_top=3.5, roof="flat", roof_mat="corrugated_white",
    outline=[(130.25, -40.05), (133.2, -43.2), (115.2, -56.2), (112.75, -53.1)],
    parts=[dict(id="canopy", poly=[(130.25, -40.05), (133.2, -43.2), (115.2, -56.2), (112.75, -53.1)], z0=-.1, z1=3.5, wall=None, roof=dict(kind="shed", mat="corrugated_white", z_low=3.2, z_high=3.5, low_edge="NW"), note="open on all sides, seven frames of orange-painted square tube, posts 0.12 m every 3.6 m")],
    facade=dict(wall=None, rhythm="open", colours={"steel": "#d9691e", "roof": "#dfe2e1"}), features=[], roof_details=[],
    free=[dict(kind="tarpaulin", poly=[(131.6, -39.0), (134.4, -42.2), (131.8, -44.2), (129.0, -40.9)], h=3.2, mat="tarp_orange", note="folded dark-orange tarpaulin hanging at the NE end"),
          *[dict(kind="board_stack", p=p, size=[2.4, 1.2, h], bearing=54, mat=m) for p, h, m in [((127.6, -43.2), 1.6, "board_blue"), ((124.9, -45.2), 1.4, "board_teal"), ((122.2, -47.1), 1.7, "board_pink"), ((119.5, -49.1), 1.2, "board_grey"), ((116.8, -51.0), 1.5, "board_grey")]]],
    description="""Narrow open canopy, 22 x 4 m, on thin orange steel frames, protecting stacks of gypsum boards wrapped in blue, teal, pink and grey film. It runs parallel to our SE facade, 25 m away.""",
    refs=["yard_from_10.jpg", "yard_rulers.jpg", "yard_ortho.jpg"])

T1["yard_hall"] = dict(
    name="Building-materials yard, vaulted hall", storeys=1, ground=-.2, h=4.4, z_top=6.7, roof="vault", roof_mat="corrugated_white",
    outline=[(130.4, -44.8), (140.0, -54.1), (125.6, -68.4), (115.9, -58.9)],
    parts=[dict(id="hall", poly=[(130.4, -44.8), (140.0, -54.1), (125.6, -68.4), (115.9, -58.9)], z0=-.2, z1=4.2, wall="corrugated_white", roof=dict(kind="vault", mat="metal_white_painted", z_eave=4.2, z_crown=6.7, axis=[(135.2, -49.5), (120.8, -63.6)]), note="barrel vault, brushed white bitumen paint with visible patches; gable ends closed with vertical corrugated sheets")],
    facade=dict(wall="corrugated_white", rhythm="gable NE: sliding door 4 x 3.6 m in the middle under the blue-grey canopy; long sides closed", colours={"wall": "#dadddc", "roof": "#ecebe6"}),
    features=[dict(kind="gate", a=(130.4, -44.8), b=(140.0, -54.1), s=[4.4, 8.6], z=[-.2, 3.4], mat="door_steel")], roof_details=[],
    free=[dict(kind="canopy", poly=[(133.7, -46.2), (135.5, -44.0), (139.8, -48.1), (138.7, -50.8)], h=3.4, mat="corrugated_blue", note="blue-grey canopy on posts in front of the NE gable")],
    description="""The dominant building of the yard: a 20 x 13.5 m hall with a white-painted barrel-vault roof (eaves z 4.2, crown z 6.7), axis NE-SW, very visible from the SE offices and the roof.""",
    refs=["yard_from_10.jpg", "yard_rulers.jpg", "yard_ortho.jpg"])

T1["yard_store"] = dict(
    name="Building-materials yard, metal store", storeys=1, ground=-.9, h=3.8, z_top=3.3, roof="shed", roof_mat="corrugated_white",
    outline=[(140.65, -46.0), (152.6, -35.2), (159.5, -42.1), (147.5, -53.1), (142.3, -57.9), (138.7, -51.6)],
    parts=[
        dict(id="store", poly=[(140.65, -46.0), (152.6, -35.2), (159.5, -42.1), (147.5, -53.1)], z0=-.9, z1=2.75, wall="corrugated_grey", roof=dict(kind="shed", mat="corrugated_white", z_low=2.75, z_high=3.2, low_edge="NW"), note="one row of sheets is translucent"),
        dict(id="box", poly=[(142.2, -47.5), (138.7, -51.6), (142.3, -57.9), (147.4, -53.2)], z0=-.8, z1=3.3, wall="corrugated_grey", roof=dict(kind="flat", mat="corrugated_white", z=3.3)),
    ],
    facade=dict(wall="corrugated_grey", rhythm="sliding door 3.6 x 3 m in the NW wall, otherwise closed vertical ribs", colours={"wall": "#c3c7c8", "roof": "#e4e6e4"}),
    features=[dict(kind="gate", a=(140.65, -46.0), b=(152.6, -35.2), s=[5.5, 9.1], z=[-.9, 2.1], mat="door_steel")], roof_details=[],
    description="""Metal store with light-grey ribbed walls and a white mono-pitch roof, 16 x 9.5 m, with a lower square box at its SW end.""", refs=["yard_from_10.jpg", "yard_ortho.jpg"])

T1["yard_office"] = dict(
    name="Building-materials yard, office", storeys=2, ground=.1, h=5.4, z_top=5.5, roof="flat", roof_mat="roof_membrane",
    outline=[(114.6, -55.2), (110.6, -56.6), (109.9, -59.2), (111.6, -61.0), (110.3, -63.2), (118.4, -71.3), (121.8, -73.2), (125.6, -70.0), (121.0, -65.2), (117.9, -61.4)],
    parts=[
        dict(id="rounded", poly=[(114.6, -55.2), (110.6, -56.6), (109.9, -59.2), (111.6, -61.0), (117.9, -61.4)], z0=.1, z1=3.0, wall="stucco_beige", roof=dict(kind="flat", mat="roof_membrane", z=2.8), note="rounded NW end, shop window all round"),
        dict(id="strip", poly=[(111.6, -61.0), (110.3, -63.2), (117.9, -69.4), (121.0, -65.2), (117.9, -61.4)], z0=.1, z1=3.0, wall="stucco_beige", roof=dict(kind="flat", mat="roof_membrane", z=2.8)),
        dict(id="upper", poly=[(121.0, -65.2), (117.9, -69.4), (118.4, -71.3), (121.8, -73.2), (125.6, -70.0)], z0=.1, z1=5.5, wall="stucco_beige", roof=dict(kind="flat", mat="roof_membrane", z=5.2)),
    ],
    facade=dict(wall="stucco_beige", rhythm="1.2 x 1.1 sliding windows with white frames every 2.6 m, AC units under them", colours={"wall": "#d6c9ae"}),
    features=[dict(kind="window_rows", a=(110.3, -63.2), b=(117.9, -69.4), s=[1.0, 9.0], z=[1.1, 2.2], rows=1, pitch=2.6, size=[1.2, 1.1], mat="window_dark"),
              dict(kind="shopfront", a=(110.6, -56.6), b=(109.9, -59.2), s=[.2, 2.5], z=[.4, 2.6], mat="glass_retail")],
    roof_details=[dict(kind="ac_unit", p=(114.6, -63.0), size=[1.0, .5, .9], bearing=45, mat="metal_white"), dict(kind="solar_boiler", p=(121.4, -69.4), bearing=180)],
    free=[dict(kind="billboard", a=(117.9, -67.2), b=(125.4, -68.9), bearing=193, z=[5.8, 7.9], mat="sign_white", text="כנען / הרשת המקצועית לבונה ולמשפץ", colour="#111111", note="white board 7.7 x 2.1 m of eight panels on black steel posts and raking struts on the roof, front towards the south (road), grey back with the steel frame towards our building; first word large in a black frame, second line small")],
    description="""Beige office and showroom of the yard towards the road: a single-storey part with a rounded glazed end, continued by a small two-storey block; white billboard frame on its road side. White vans, an orange forklift, pallets and a skip stand between it and our fence.""",
    refs=["yard_from_10.jpg", "yard_ortho.jpg"])

T1["cemetery_house"] = dict(
    name="Old cemetery, prayer house", storeys=1, ground=-1.5, h=3.0, z_top=1.7, roof="flat", roof_mat="concrete_weathered",
    outline=[(143.4, -114.3), (153.0, -103.7), (159.6, -108.6), (150.0, -119.2)],
    parts=[dict(id="house", poly=[(143.4, -114.3), (153.0, -103.7), (159.6, -108.6), (150.0, -119.2)], z0=-1.5, z1=1.7, wall="stucco_weathered", roof=dict(kind="flat", mat="concrete_weathered", z=1.3))],
    facade=dict(wall="stucco_weathered", rhythm="open arcade of four bays towards the NE, closed elsewhere, two small high windows on the SW side", colours={"wall": "#cfc8b8", "roof": "#a9a497"}),
    features=[*[dict(kind="opening", a=(153.0, -103.7), b=(143.4, -114.3), s=[1.0 + 3.4 * i, 3.6 + 3.4 * i], z=[-1.5, .9]) for i in range(4)]], roof_details=[],
    description="""Low weathered concrete building (14 x 8 m) between the cypresses of the old cemetery, flat roof with a 0.4 m parapet, stained walls. Mostly hidden by the trees.""", refs=["cemetery_from_10.jpg"])

T1["container_white"] = dict(
    name="White container on the lot across HaShalom", storeys=1, ground=-3.1, h=2.4, z_top=-.7, roof="flat", roof_mat="corrugated_white",
    outline=[(166.1, -7.3), (170.9, -6.9), (171.1, -9.4), (166.3, -9.8)], parts=[dict(id="box", poly=[(166.1, -7.3), (170.9, -6.9), (171.1, -9.4), (166.3, -9.8)], z0=-3.1, z1=-.7, wall="corrugated_white", roof=dict(kind="flat", mat="corrugated_white", z=-.7))],
    facade=dict(wall="corrugated_white"), features=[], roof_details=[], description="Single white office container 4.8 x 2.5 m in the scrub east of the turning loop.", refs=["yard_ortho.jpg"])

T1["cemetery_box"] = dict(
    name="Old cemetery, mausoleum roof", storeys=1, ground=-.6, h=2.6, z_top=2.0, roof="flat", roof_mat="concrete_light",
    outline=[(141.5, -149.8), (146.3, -150.1), (146.5, -153.9), (141.4, -153.9)], parts=[dict(id="box", poly=[(141.5, -149.8), (146.3, -150.1), (146.5, -153.9), (141.4, -153.9)], z0=-.6, z1=2.0, wall="stone_cream", roof=dict(kind="flat", mat="concrete_light", z=2.0))],
    facade=dict(wall="stone_cream"), features=[dict(kind="opening", a=(141.5, -149.8), b=(141.4, -153.9), s=[1.2, 2.6], z=[-.6, 1.4])], roof_details=[], description="Small stone grave building 4.9 x 4 m with a flat concrete slab, between the graves near the road.", refs=["cemetery_from_10.jpg"])

T1["ruin_ne"] = dict(
    name="Concrete ruin in the scrub", storeys=1, ground=-5.3, h=2.8, z_top=-2.5, roof="flat", roof_mat="concrete_weathered",
    outline=[(209.2, 4.0), (217.9, 12.9), (220.6, 10.0), (211.4, .9)], parts=[dict(id="ruin", poly=[(209.2, 4.0), (217.9, 12.9), (220.6, 10.0), (211.4, .9)], z0=-5.6, z1=-2.5, wall="concrete_weathered", roof=dict(kind="flat", mat="concrete_weathered", z=-2.5), note="half of the roof slab is missing (NE end)")],
    facade=dict(wall="concrete_weathered"), features=[], roof_details=[], description="Roofless-looking old concrete shed 12.5 x 4 m, walls stained and overgrown.", refs=["yard_ortho.jpg"])
