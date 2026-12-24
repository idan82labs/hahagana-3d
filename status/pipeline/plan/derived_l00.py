"""derived_l00 - ground floor (L00) -> data/plan/L00.json, data/layouts/L00.json

    python3 pipeline/plan/derived_l00.py              writes both files
    python3 pipeline/plan/derived_check.py L00        geometry, circulation and furniture checks
    python3 pipeline/plan/derived_draw.py L00 OUT.png clean drawing

The brochure has no plan of this floor.  Three sources fix it:
  floor 1 (data/plan/L01.json, exact CAD)  cores, stairs, lifts, shafts, toilets, shelters and columns, carried straight down
  photogrammetry.json                      glass lines, mullions, shop doors, revolving door and sign positions, measured in the renders
  the renders themselves                   what stands behind the glass: party walls, picture wall, counters, reception desk, lounge, lift hall
Everything else (back rooms, corridor, furniture that no picture shows) is design; it carries "assumed" and is listed with a confidence in
data/gaps/plans_L00_L11.json.  Tables first, builder below."""
from derived_common import *

F = LEVELS["facade"]
PG = json.loads((DATA / "photogrammetry.json").read_text())
PF = PG["facade"]
MODULE = PF["mullion_module"]["value"]                                       # 1.360
S_CORNER, E_CORNER = (71.207, 0.), (60.0, 27.63)                             # glass line of the podium: measured E corner, S corner of the shared outline
X_WING, Y_NE = 32.58, 27.63                                                  # concave corner of the podium glass
OUTLINE = [(0, 0), S_CORNER, E_CORNER, (X_WING, Y_NE), (X_WING, 39.288), (-.245, 27.165), (-.107, 26.79), (0, 26.83)]
INNER = [(.225, .225), (70.873, .225), (59.848, 27.405), (32.355, 27.405), (32.355, 38.778), (.225, 26.913)]
N_A, N_B, N_T = np.array((34.557, 40.019)), np.array((-.245, 27.165)), .4    # outer line of the slanted N wall and its thickness
N_CUT = 2.9                                                                  # length of its free end outside the podium glass (screen)


def x_se(y):
    """inner glass line of the SE front"""
    (x0, y0), (x1, y1) = INNER[1], INNER[2]
    return x0 + (x1 - x0) * (y - y0) / (y1 - y0)


# ------------------------------------------------------------------------------------------------------------------------- walls
# id, kind, a, b, thickness, extras.  Numbers that repeat a face of floor 1 are exact: 9.706 / 10.492 = S side of core A, 15.559 / 17.639 = corridor faces
WALLS = [
    # core A closed towards hall, shops and corridor
    ("L00-psg-W", "core", (8.2, 15.312), (8.2, 17.512), .20), ("L00-psg-E", "core", (23.75, 15.679), (23.75, 17.572), .15),
    ("L00-wcp-S", "core", (15.32, 10.617), (17.28, 10.617), .25),
    # lift block to the parking levels: its N face is the stone wall of the lift hall picture (measured y 29.03-29.14)
    ("L00-lift-W", "core", (18.126, 26.255), (18.126, 29.0), .25), ("L00-lift-N", "core", (18.001, 28.875), (23.9, 28.875), .25),
    ("L00-lift-E", "core", (23.775, 26.255), (23.775, 29.0), .25), ("L00-lift-mid", "core", (20.95, 26.255), (20.95, 28.75), .20),
    # glazed meeting room beside the reception (picture: front from x 1.98 to 6.34, frame head 2.92, daylight through the glass of its back wall); the way to the coffee shop runs between it and the wood wall of the core
    ("L00-meet-N", "partition_glass", (2.00, 15.18), (6.34, 15.18), .06, dict(h=2.92)), ("L00-meet-W", "partition_glass", (2.03, 10.662), (2.03, 15.15), .06, dict(h=2.92)), ("L00-meet-E", "partition_glass", (6.31, 10.662), (6.31, 15.15), .06, dict(h=2.92)),
    # party walls of the shops along Bar-Yehuda street, W to E
    ("L00-coffee-N1", "demising", (.225, 10.562), (2.35, 10.562), .20), ("L00-coffee-NG", "partition_glass", (2.35, 10.562), (5.95, 10.562), .06, dict(h=2.92)), ("L00-coffee-N2", "demising", (5.95, 10.562), (8.1, 10.562), .20), ("L00-party-12", "demising", (15.1, .225), (15.1, 9.706), .20),
    ("L00-party-23a", "partition_glass", (23.75, .225), (23.75, .836), .06, dict(h=4.2)), ("L00-party-23b", "partition_glass", (23.75, 2.136), (23.75, 9.706), .06, dict(h=4.2)),
    ("L00-party-34", "demising", (40.549, .225), (40.549, 12.081), .25), ("L00-party-45", "demising", (57.349, .225), (57.349, 15.181), .25),
    # back rooms of the shops
    ("L00-coffee-kS", "partition", (9.2, 8.4), (15.0, 8.4), .10), ("L00-coffee-kW", "partition", (9.25, 8.45), (9.25, 10.492), .10),
    ("L00-gallery-N", "demising", (23.85, 11.981), (40.549, 11.981), .20), ("L00-store-E", "partition", (32.25, 12.081), (32.25, 15.409), .10),
    ("L00-bar-kS", "partition", (51.929, 9.405), (55.6, 9.405), .246), ("L00-bar-kE", "partition", (55.55, 9.528), (55.55, 15.081), .10),
    ("L00-bar-kN", "partition", (51.929, 12.25), (55.5, 12.25), .10), ("L00-wc-mid", "partition", (53.75, 12.3), (53.75, 15.081), .10),
    ("L00-bakery-kS", "partition", (57.474, 10.7), (62.475, 10.7), .15), ("L00-bakery-kE", "partition", (62.4, 10.775), (62.4, 15.081), .15),
    # corridor behind the shops, on the lines of the corridor of floor 1, prolonged to the SE front
    ("L00-corr-S", "demising", (23.7, 15.484), (40.903, 15.484), .15), ("L00-corr-SE", "demising", (51.929, 15.181), (64.85, 15.181), .20),
    ("L00-corr-N", "demising", (23.9, 17.784), (40.391, 17.784), .151), ("L00-corr-NE", "demising", (48.601, 17.714), (63.81, 17.714), .15),
    # short corridor from the lift hall, building management, parcels, cleaner
    ("L00-ns-E", "partition", (25.65, 17.859), (25.65, 26.664), .15), ("L00-mgmt-S", "partition", (25.725, 21.85), (32.155, 21.85), .10), ("L00-mail-E", "partition", (29.05, 17.859), (29.05, 21.8), .10),
    ("L00-hall-S1", "partition_glass", (23.9, 26.694), (26.475, 26.694), .06, dict(h=3.0)), ("L00-hall-S2", "partition_glass", (28.175, 26.694), (32.155, 26.694), .06, dict(h=3.0)),
    # cafe and gallery at the rear
    ("L00-mate-W", "demising", (32.255, 17.859), (32.255, 27.63), .20), ("L00-mate-kN", "partition", (32.355, 21.45), (38.3, 21.45), .10), ("L00-mate-kE", "partition", (38.25, 17.859), (38.25, 21.4), .10),
    ("L00-party-67", "demising", (48.897, 18.921), (48.897, 27.405), .20),
    # toilets of the bar, entered from the corridor
    ("L00-wcm-cub-front", "wc", (52.8, 13.8), (53.7, 13.8), .02, dict(h=2.05, cubicle=True)), ("L00-wcm-cub-1", "wc", (52.8, 12.3), (52.8, 13.81), .02, dict(h=2.05, cubicle=True)),
    ("L00-wcf-cub-front", "wc", (53.8, 13.8), (55.5, 13.8), .02, dict(h=2.05, cubicle=True)), ("L00-wcf-cub-1", "wc", (54.65, 12.3), (54.65, 13.81), .02, dict(h=2.05, cubicle=True)),
]

# columns that floor 1 omits or widens are ordinary columns here; the slot piers of the first floor stand on the same axes
PIER_COLUMNS = [("L00-col-24", (15.151, .836, 15.551, 2.136)), ("L00-col-25", (23.55, .836, 23.95, 2.136))]

# ------------------------------------------------------------------------------------------------------------------------- doors
# id, wall, position along it, width, opens to, extras (see derived_common.door)
DOORS = [
    ("L00-d-hall", "L00-psg-W", 16.49, 1.60, "W", dict(kind="double", hinge="both", h=2.10, note="picture: opening y 15.64-17.34, head 2.08")),
    ("L00-d-passage", "L00-psg-E", 16.625, 1.60, "E", dict(kind="double", hinge="both")),
    ("L00-d-wcp", "L00-wcp-S", 16.30, 1.00, "N", dict(hinge="hi")),
    ("L00-d-meeting", "L00-meet-N", 5.45, .95, "S", dict(kind="glass", hinge="hi")), ("L00-d-hall-coffee", "L00-coffee-N2", 7.20, .95, "S", dict(kind="glass", hinge="hi")),
    ("L00-d-party12", "L00-party-12", 5.78, .95, "E", dict(kind="glass", hinge="hi", note="picture: opening about 1 m wide at y 5.25-6.3")),
    ("L00-d-party23a", "L00-party-23b", 4.025, .95, "E", dict(kind="glass", hinge="lo")), ("L00-d-party23b", "L00-party-23b", 4.975, .95, "E", dict(kind="glass", hinge="hi")),
    ("L00-d-coffee-k", "L00-coffee-kS", 14.45, .90, "N", dict(hinge="hi")),
    ("L00-d-store", "L00-gallery-N", 24.90, 1.00, "N", dict(hinge="lo")),
    ("L00-d-corr-S1", "L00-corr-S", 30.90, 1.10, "S", dict(hinge="hi")), ("L00-d-corr-S2", "L00-corr-S", 38.65, 1.10, "S", dict(hinge="hi")),
    ("L00-d-bar-k", "L00-bar-kS", 53.40, 1.10, "N", dict(hinge="lo")),
    ("L00-d-bar", "L00-corr-SE", 56.40, 1.10, "N", dict(hinge="hi")),
    ("L00-d-wcm", "L00-corr-SE", 52.90, .90, "S", dict(kind="wc", hinge="hi", leaf="door")), ("L00-d-wcf", "L00-corr-SE", 54.30, .90, "S", dict(kind="wc", hinge="lo", leaf="door")),
    ("L00-d-bakery-k", "L00-bakery-kE", 11.70, .95, "W", dict(hinge="lo")), ("L00-d-bakery-c", "L00-corr-SE", 60.00, 1.10, "S", dict(hinge="lo")),
    ("L00-d-ns-S", "L00-corr-N", 24.75, 1.10, "N", dict(hinge="hi")), ("L00-d-ns-N", "L00-hall-S1", 24.75, .95, "S", dict(kind="glass", hinge="hi")),
    ("L00-d-mgmt-N", "L00-hall-S2", 31.30, .95, "S", dict(kind="glass", hinge="hi")), ("L00-d-mgmt-W", "L00-ns-E", 22.75, 1.00, "E", dict(hinge="lo")),
    ("L00-d-mail", "L00-ns-E", 20.90, 1.00, "E", dict(hinge="hi")), ("L00-d-cleaning", "L00-corr-N", 30.60, .95, "N", dict(hinge="lo")),
    ("L00-d-mate-c", "L00-corr-N", 34.60, 1.10, "N", dict(hinge="lo")), ("L00-d-mate-k", "L00-mate-kE", 20.40, .95, "W", dict(hinge="hi")),
    ("L00-d-show", "L00-corr-NE", 50.501, 1.60, "N", dict(kind="double", hinge="both", note="as the double door of floor 1")),
    ("L00-wcm-d-cub-1", "L00-wcm-cub-front", 53.25, .768, "S", dict(kind="wc", h=2.0, hinge="hi", leaf="cubicle")),
    ("L00-wcf-d-cub-1", "L00-wcf-cub-front", 54.225, .72, "S", dict(kind="wc", h=2.0, hinge="lo", leaf="cubicle")), ("L00-wcf-d-cub-2", "L00-wcf-cub-front", 55.075, .72, "S", dict(kind="wc", h=2.0, hinge="hi", leaf="cubicle")),
]
LIFTS = [("P1", (18.251, 26.255, 20.85, 28.75), (18.50, 26.45, 20.60, 28.60), [(20.3, 29.0), (18.8, 29.0)]), ("P2", (21.05, 26.255, 23.65, 28.75), (21.30, 26.45, 23.40, 28.60), [(23.1, 29.0), (21.6, 29.0)])]

# ------------------------------------------------------------------------------------------------------------------------- rooms
CUTS = [((21.40, 17.862), (22.80, 17.862)),                                  # stair lobby is open to the passage
        ((23.75, .80), (23.75, 2.20)), ((26.40, 26.694), (28.20, 26.694))]   # glass partitions stop at a column
ROOMS = [                                                                    # id, kind, Hebrew name, point inside, extras
    ("lobby", "lobby", "לובי כניסה", (5, 20), dict(name_en="Entrance lobby and lift hall")),
    ("L00-lift-lobby", "lobby", "לובי מעליות", (16.5, 23), dict(name_en="Lift lobby")),
    ("L00-stair-lobby", "lobby", "מבואת מדרגות", (22.1, 18.8), dict(name_en="Stair lobby")),
    ("L00-passage", "corridor", "מבואה", (16.3, 16.5), dict(name_en="Passage")),
    ("L00-corridor", "corridor", "מסדרון", (33, 16.6), dict(name_en="Corridor behind the shops, emergency exit at its SE end")),
    ("L00-corridor-N", "corridor", "מסדרון", (24.7, 22), dict(name_en="Corridor from the lift hall")),
    ("meeting", "meeting", "חדר ישיבות", (4, 13), dict(name_en="Meeting room", open_top=True)),
    ("retail_1", "retail", "בית קפה", (5, 6.5), dict(name_en="Coffee", sign="coffee", front=["SW", "NW"])),
    ("retail_2", "retail", "בר כריכים", (19, 5), dict(name_en="Sandwich bar", sign="sandwich", front=["SW"])),
    ("retail_3", "retail", "גלריה לאמנות", (33, 5), dict(name_en="Art gallery", sign="art gallery", front=["SW"])),
    ("retail_4", "retail", "ברלי-ברי", (46, 5), dict(name_en="Barley-bree, bar and kitchen", sign="barley-bree", front=["SW"])),
    ("retail_5", "retail", "ביסקוויט", (62, 5), dict(name_en="Biscuit, bakery cafe", sign="biscuit", front=["SW", "SE"])),
    ("retail_6", "retail", "קופי מייט", (42, 23), dict(name_en="Coffee mate, cafe at the rear", sign="coffee mate", front=["NE"])),
    ("retail_7", "retail", "חלל תצוגה", (54, 22), dict(name_en="Exhibition gallery", front=["NE", "SE"])),
    ("retail_1_kitchen", "utility", "מטבח", (12, 9.4), dict(name_en="Kitchen of the coffee shop", part_of="retail_1")),
    ("retail_3_store", "utility", "מחסן הגלריה", (28, 13.7), dict(name_en="Store of the art gallery", part_of="retail_3")),
    ("retail_4_kitchen", "utility", "מטבח", (52.5, 11), dict(name_en="Kitchen of the bar", part_of="retail_4")),
    ("retail_4_wcm", "wc_m", "שירותי גברים", (53.3, 14.4), dict(name_en="Toilet, men", part_of="retail_4")),
    ("retail_4_wcf", "wc_f", "שירותי נשים", (54.6, 14.4), dict(name_en="Toilet, women", part_of="retail_4")),
    ("retail_5_kitchen", "utility", "מאפייה", (60, 13), dict(name_en="Bakehouse", part_of="retail_5")),
    ("retail_6_kitchen", "utility", "מטבח", (34, 20.4), dict(name_en="Kitchen of the rear cafe", part_of="retail_6")),
    ("L00-service", "utility", "חדר שירות ומיחזור", (36, 13.7), dict(name_en="Service and recycling room")),
    ("management", "management", "משרד ניהול הבניין", (29, 24), dict(name_en="Building management")),
    ("mail", "utility", "דואר וחבילות", (27.5, 20), dict(name_en="Mail and parcels")),
    ("cleaning", "utility", "חדר ניקיון", (31, 20), dict(name_en="Cleaner's room")),
]

# ------------------------------------------------------------------------------------------------------------------------- furniture
N_ROT = 200.27                                                               # a piece with its back at the slanted N wall


def y_n(x):
    """inner face of the slanted N wall"""
    return 26.829 + .36932 * x


def on_n(id, x, gap=.0, **k):
    """a piece with its back `gap` in front of the slanted wall, x = place of its centre line on the wall face"""
    d = back_of(id) * k.get("s", 1.) + gap
    return item(id, x + d * .34645, y_n(x) - d * .93807, N_ROT, **k)


def pendant(id, x, y, z, s=1.):
    """hanging lamp by the height of its shade; `z` of the item is the top of its rod, the ceiling is higher and the rod grows"""
    return item(id, x, y, 0, z=round(z + s * {"lamp_globe_s": 1.45, "lamp_disc_gold": 2.0}[id], 3), s=s)


def hall():
    """reception hall as in the brochure picture (camera p11) and lift hall (camera p12): every piece was laid over its outline in the picture.
    Three things differ on purpose: the desk has room for two people behind it, the clipped tree at the lift lobby stands beside its door, the palms are shorter"""
    return [
        # reception and lounge
        item("lobby_desk", 6.80, 24.10, "W", s=.9), item("chair_task", 7.62, 23.35, 84), item("chair_task", 7.62, 24.85, 97), against("lobby_screen", 8.1, 23.63, "W", z=.33),
        item("rug_rect", 3.42, 24.85, 0, wd=[2.9, 4.1]), item("lobby_sofa", 1.97, 23.75, 277), item("lobby_armchair", 4.35, 26.24, 144),
        item("lobby_table_l", 3.36, 24.86, s=.85), item("lobby_table_s", 3.735, 25.40, s=.85), item("lobby_table_set", 3.36, 24.86, 20, z=.34, s=.85), item("lobby_side_brass", 1.80, 25.36),
        item("lobby_olive", 7.10, 26.60, s=.9), item("lobby_planter_palm", 1.30, 18.62, "N", s=.85), item("lobby_planter_round", .95, 17.15),
        pendant("lamp_globe_s", 5.02, 25.64, 2.54, 1.15), pendant("lamp_disc_gold", 4.55, 23.59, 2.53), pendant("lamp_globe_s", 3.68, 22.78, 2.69, 1.15), pendant("lamp_globe_s", 3.16, 19.24, 2.66, 1.15), pendant("lamp_disc_gold", 2.30, 19.13, 2.53),
        pendant("lamp_globe_s", 2.22, 15.50, 3.94, .83), pendant("lamp_globe_s", 1.40, 13.67, 3.53),
        # lift hall
        against("lobby_directory", 26.255, 10.15, "N", s=1.3), item("lobby_planter_round", 24.42, 29.00), item("lobby_planter_round", 14.95, 27.60), item("lobby_planter_round", 7.07, 28.70),
        on_n("lobby_sofa_leg", 17.65, .15), on_n("lobby_sofa_leg", 22.90, .15), item("lobby_side_stone", 20.08, 33.45),
        item("lobby_armchair", 31.15, 33.25, "W"), item("lobby_armchair", 31.15, 31.35, "W"), item("lobby_side_stone", 31.35, 32.30),
        # rings and bars of the picture (one fixture, px 746-1071), hung from the ceiling at 6.10; the second one hangs above the camera, outside of the picture
        item("chandelier_ring", 19.55, 32.00, 65, z=6.10, s=.96), item("chandelier_ring", 25.30, 34.10, 65, z=6.10, s=.96)]


def meeting_room():
    return meeting("table_meeting", 4.15, 12.90, 0, 4) + [item("plant_ficus", 2.55, 11.15), item("plant_snake", 5.95, 10.98)] + [item("lamp_globe_s", x, 12.90, 0, z=3.35) for x in (3.15, 4.15, 5.15)]


def coffee():
    """corner shop, doors on both streets; counter seen from the corner view, wooden tables behind the glass"""
    q = [against("cafe_backbar", 8.35, 11.9, "S", wd=[3.9, .466]), item("cafe_counter", 12.1, 6.54, "S", wd=[3.9, .803]), item("display_fridge", 13.55, 4.10, "W")]
    q += [item("retail_shelf", x, y, r) for x in (4.0, 5.2) for y, r in ((4.525, "S"), (4.975, "N"))]
    for x, y, r in ((3.35, 2.15, 90), (5.35, 2.15, 90), (8.35, 2.15, 90), (13.75, 1.80, 90), (3.3, 8.55, 0), (6.2, 8.55, 0)):
        q += group("wood", x, y, r)
    q += group("sq", 1.15, 7.75, 90) + group("sq", 7.7, 5.0, 0)
    return q + [item("plant_ficus", 8.78, 9.95), item("plant_monstera", .85, 2.75), item("waste_bin", 9.05, .62), item("plant_snake", 14.7, .65)]


def coffee_kitchen():
    return [against("kitchen_counter", 10.492, 11.30, "S"), against("kitchen_wall_units", 10.492, 11.30, "S"), against("fridge", 10.492, 9.72, "S"), against("fridge", 10.492, 12.88, "S"), against("shelf_wall", 8.45, 11.2, "N", wd=[1.6, .413])]


def sandwich():
    """no street door of its own in the renders: entered from the coffee shop, the gallery and the toilets of core A"""
    q = [against("cafe_backbar", 10.492, 19.60, "S"), item("cafe_counter", 19.60, 8.72, "S"), against("retail_shelf", 10.492, 22.80, "S")]
    q += [item("rug_round", 17.95, 3.30), item("sofa_3", 18.10, 4.75, "S"), item("coffee_table_organic", 17.95, 3.40, 8), item("armchair_lounge", 17.10, 2.05, 340), item("armchair_lounge", 18.75, 2.05, 20)]
    q += group("round", 21.35, 1.90, 45) + group("round", 21.40, 6.50, 45)
    return q + [item("plant_ficus", 16.05, .75), item("plant_monstera", 22.95, .72)]


PICTURES = ("gallery_painting", "gallery_painting_c", "gallery_painting_b")


def hang(face, side, at, first=0):
    """row of pictures of three sizes on a wall; the fifth of a row is a small one"""
    return [against(PICTURES[2 if i == 4 else (i + first) % 3], face, a, side, z=.06) for i, a in enumerate(at)]


def gallery():
    """picture wall, seating and round table as seen in the street view; plinths behind the wall"""
    q = [item("rug_rect", 30.75, 4.15, 0, wd=[4.4, 3.4]), item("sofa_2", 30.40, 2.95, "N"), item("armchair_lounge", 29.55, 5.35, 212), item("armchair_lounge", 32.30, 5.35, 148)]
    q += [item("side_table_round", *p) for p in ((30.55, 4.25), (31.35, 4.05), (32.55, 4.20))] + group("round150", 35.35, 3.55)
    q += [item("gallery_plinth", 29.2, 9.75), item("gallery_plinth", 35.0, 9.75), item("gallery_sculpture", 32.1, 9.7, 20), item("gallery_sculpture", 38.35, 9.6, 200), item("gallery_plinth", 25.35, 7.9), item("gallery_sculpture", 25.0, 10.1, 270)]
    q += [item("reception_desk_s", 38.45, 5.95, "S"), item("chair_task", 38.45, 6.75, 184), item("waiting_bench", 32.05, 8.55, "N"), item("plant_ficus", 24.45, .78), item("plant_ficus", 39.75, .85)]
    return q + hang(7.175, "S", (28.35, 30.25, 32.15, 33.85, 35.35)) + hang(7.425, "N", (28.6, 30.6, 32.6, 34.6)) + hang(11.881, "S", (29.6, 31.7, 33.7, 38.9)) + hang(40.424, "W", (4.0, 8.2, 10.2))


def gallery_store():
    return [against("shelf_wall", 12.081, x, "N") for x in (29.25, 30.95)] + [item("table_meeting_s", 26.9, 13.85, 0), against("cabinet_tall", 32.2, 13.5, "W")]


def bar():
    """bar counter with stools and tall back wall at the measured place, tables along the glass"""
    q = [item("roof_bar", 49.30, 5.465, "S")] + [item("bar_stool", x, 4.70, "N") for x in (47.9, 48.6, 49.3, 50.0, 50.7)]
    for x, y, r in ((42.0, 2.1, 90), (47.45, 2.1, 90), (50.45, 2.1, 90), (52.65, 2.1, 90), (54.85, 2.1, 90), (41.75, 4.75, 90), (41.75, 7.35, 90), (53.9, 5.35, 0), (55.95, 5.1, 90)):
        q += group("wood", x, y, r)
    return q + [item("plant_ficus", 41.25, .72), item("plant_ficus", 56.65, .75), against("cabinet_low", 9.282, 47.2, "S"), against("cabinet_low", 9.282, 44.2, "S")]


def bar_kitchen():
    return [against("kitchen_counter", 12.2, 53.25, "S"), against("kitchen_wall_units", 12.2, 53.25, "S"), against("fridge", 12.2, 55.12, "S"), against("cabinet_tall", 55.5, 10.25, "W")]


def biscuit():
    """bakery counter in front of the bakehouse, tables along both streets"""
    q = [against("cafe_backbar", 10.625, 59.98, "S"), item("cafe_counter", 59.98, 8.85, "S"), item("display_fridge", 64.30, 8.85, "S")]
    for x, y, r in ((58.75, 2.1, 90), (64.15, 2.1, 90), (67.55, 2.15, 90), (66.75, 5.35, 158), (64.05, 12.95, 158)):
        q += group("wood", x, y, r)
    q += group("sq", 58.25, 5.45, 90) + group("sq", 63.35, 5.65, 0)
    return q + [item("plant_ficus", 69.35, .85), item("plant_monstera", 63.05, 14.45), item("waste_bin", 57.85, .60), item("plant_ficus", 66.30, 9.20)]


def bakery_kitchen():
    return [against("kitchen_counter", 10.775, 60.0, "N"), against("fridge", 10.775, 58.25, "N"), item("table_meeting_s", 60.0, 13.0, 0), against("shelf_wall", 57.474, 13.6, "E"), against("cabinet_tall", 15.081, 61.7, "S")]


def coffee_mate():
    """rear cafe behind the two measured doors, counter in front of the cupboard wall of core B"""
    q = [against("cafe_backbar", 18.839, 44.20, "N"), item("cafe_counter", 44.20, 20.62, "N"), item("display_fridge", 47.75, 20.62, "N")]
    q += [against("retail_shelf", 32.355, y, "E") for y in (22.4, 23.7, 25.0)]
    q += [item("rug_round", 35.85, 23.15), against("sofa_3", 21.5, 35.85, "N", .06), item("coffee_table_organic", 35.85, 23.25, 6), item("armchair_lounge", 35.05, 24.45, 194), item("armchair_lounge", 36.65, 24.45, 166)]
    for x, y, r in ((34.75, 26.2, 0), (39.0, 25.75, 90), (39.85, 23.0, 90), (47.95, 24.4, 90)):
        q += group("wood", x, y, r)
    return q + [item("plant_ficus", 33.0, 26.85), item("plant_ficus", 41.45, 26.75), item("waste_bin", 45.5, 26.95), item("plant_monstera", 48.25, 26.85)]


def mate_kitchen():
    return [against("kitchen_counter", 21.4, 34.6, "S"), against("kitchen_wall_units", 21.4, 34.6, "S"), against("fridge", 21.4, 36.25, "S"), against("fridge", 21.4, 36.95, "S"), against("shelf_wall", 32.355, 19.8, "E"), against("cabinet_tall", 18.271, 36.6, "N")]


def show():
    """rear gallery: the rear render shows pictures behind the glass between the cafe and the E corner"""
    q = [item("gallery_plinth", 51.6, 22.4), item("gallery_sculpture", 54.1, 23.6, 30), item("gallery_plinth", 56.6, 22.2), item("gallery_sculpture", 59.2, 23.9, 210), item("gallery_plinth", 59.9, 20.4), item("waiting_bench", 54.1, 20.9, "S")]
    q += [item("reception_desk_s", 50.75, 25.45, 320), item("chair_task", 50.19, 24.80, 324), item("plant_ficus", 58.45, 26.75)]
    return q + hang(17.789, "N", (52.4, 54.4, 56.2, 58.6, 60.2)) + hang(48.997, "E", (20.2, 22.3, 24.3), 1)


def management_office():
    q = [item("desk_exec", 28.25, 23.30, "N"), item("chair_task", 28.25, 22.62, 4), item("chair_visitor", 27.85, 24.25, 174), item("chair_visitor", 28.70, 24.25, 188), item("desk_exec", 31.05, 23.30, "N"), item("chair_task", 31.05, 22.62, 356), item("chair_visitor", 31.05, 24.25, 180)]
    return q + [against("shelf_wall", 25.725, 25.10, "E", wd=[1.4, .413]), against("printer_mfp", 25.725, 23.90, "E"), against("cabinet_tall", 32.155, 24.95, "W"), item("plant_ficus", 26.10, 26.25)]


def parcels():
    return [against("lockers", 18.271, 27.33, "N"), against("lockers", 29.0, 19.60, "W"), against("shelf_wall", 21.8, 28.05, "S")]


def layouts():
    """room id -> furniture and partitions"""
    shelter = {r: [{"id": f["id"], "p": f["p"], "rot": f["rot"], **({"wd": f["wd"]} if f.get("wd") else {})} for f in json.loads((DATA / "plan/common.json").read_text())["fixtures"] if f["room"] == r] for r in ("A-shelter", "B-shelter")}
    L = {
        "lobby": layout_entry(hall(), zones=[{"kind": "reception", "poly": [[4.2, 21.9], [8.1, 21.9], [8.1, 26.25], [4.2, 26.25]]}, {"kind": "lounge", "poly": [[1.4, 22.45], [5.0, 22.45], [5.0, 26.90], [1.4, 26.90]]},
                                                  {"kind": "lounge", "poly": [[17.0, 31.6], [25.6, 34.8], [24.9, 35.9], [16.4, 32.8]]}]),
        "meeting": layout_entry(meeting_room(), zones=[{"kind": "meeting", "poly": [[2.06, 10.662], [6.28, 10.662], [6.28, 15.15], [2.06, 15.15]]}]),
        "retail_1": layout_entry(coffee()), "retail_1_kitchen": layout_entry(coffee_kitchen()),
        "retail_2": layout_entry(sandwich()),
        "retail_3": layout_entry(gallery(), walls=[{"id": "p1", "kind": "partition", "a": [27.3, 7.3], "b": [36.3, 7.3], "t": .25, "h": 4.0, "note": "free-standing picture wall of the street view"}]),
        "retail_3_store": layout_entry(gallery_store()),
        "retail_4": layout_entry(bar(), walls=[{"id": "p1", "kind": "partition", "a": [46.9, 7.35], "b": [51.05, 7.35], "t": .15, "h": 3.4, "note": "back wall of the bar"}]),
        "retail_4_kitchen": layout_entry(bar_kitchen()),
        "retail_5": layout_entry(biscuit()), "retail_5_kitchen": layout_entry(bakery_kitchen()),
        "retail_6": layout_entry(coffee_mate()), "retail_6_kitchen": layout_entry(mate_kitchen()),
        "retail_7": layout_entry(show()),
        "management": layout_entry(management_office()),
        "mail": layout_entry(parcels()),
        "cleaning": layout_entry([against("kitchen_counter_s", 32.155, 19.6, "W"), against("cabinet_tall", 21.8, 30.0, "S"), against("shelf_wall", 21.8, 31.3, "S", wd=[1.4, .413])]),
        "L00-service": layout_entry([against("shelf_wall", 40.653, 13.6, "W"), against("cabinet_tall", 32.3, 13.4, "E")]),
    }
    return {**L, **{r: layout_entry(i) for r, i in shelter.items()}}


# ------------------------------------------------------------------------------------------------------------------------- builder
def nd(e, **k):
    """copy of an entry of floor 1 without its origin tag"""
    return {**{a: json.loads(json.dumps(b)) for a, b in e.items() if a not in ("src", "area_with", "area_gross", "label")}, **k}


def core_parts(P1):
    """what comes down from floor 1: every A- and B- wall, solid, door, room, fixture and symbol, the lift doors and all columns"""
    core = lambda e: e["id"].startswith(("A-", "B-", "S"))
    W = [nd(w) for w in P1["walls"] if w["id"].startswith(("A-", "B-"))]
    for w in W:
        if w["id"] in ("A-cupN-front", "A-cupS-front"):
            w["a"][0] = 8.1                                                  # on floor 1 they run 0.1 m past the core into the corridor door
    S = [nd(s) for s in P1["solids"] if s["id"].startswith(("A-", "B-"))]
    C = [nd(s, id=s["id"].replace("L01", "L00")) for s in P1["solids"] if s["kind"] == "column" and "round" not in s["id"]]
    C += [{"id": i, "kind": "column", "poly": box(*b).exterior.coords[:-1], "note": "stands under the pier of the balcony slot"} for i, b in PIER_COLUMNS]
    C += [nd(s, id="C-col-round") for s in P1["solids"] if "round" in s["id"]]
    for c in C:
        c.pop("drawn", None)
        if "p. 17" in c.get("note", "") or "page 17" in c.get("note", ""):
            c["note"] = "drawn on pages 18-21, omitted on page 17"
    D = [nd(d, id=d["id"].replace("L01-d-Bcup", "L00-d-Bcup")) for d in P1["doors"] if d["id"].startswith(("A-", "B-", "d-E", "L01-d-Bcup"))]
    R = [nd(r, area_printed=None) for r in P1["rooms"] if core(r)]
    X = [nd(f) for f in P1["fixtures"] if f["room"].startswith(("A-", "B-"))]
    Y = [nd(f) for f in P1["symbols"] if (f.get("room") or "").startswith(("A-", "B-"))]
    return W, S + C, D, R, X, Y


def facade():
    """glass fronts of the podium with the measured doors, and the slanted N wall with its tall windows"""
    C = json.loads((DATA / "plan/common.json").read_text())
    com = {f["id"]: f for f in C["facade"]}
    prof = com["SW_tower"]["profile"]
    lev = {"door_head": 2.70, "transom": F["door_transom"], "sign_band": F["sign_band"]}
    L = lambda a, b: math.dist(a, b)
    D = PG["doors"]

    def run(id, side, a, b, st, doors=(), **k):
        a, b = np.array(a, float), np.array(b, float)
        u = unit(b - a)
        out = np.array([u[1], -u[0]])
        ds = []
        for i, kind, s0, s1, more in doors:
            if kind != "revolving":                                          # measured to +-0.08: the leaves stand between mullions
                s0, s1 = (min(st, key=lambda q: abs(q - s)) for s in (s0, s1))
            w = s1 - s0
            d = {"id": i, "kind": kind, "s0": s0, "s1": s1, "c": a + u * (s0 + s1) / 2, "w": w, "h": 2.70, "head": F["door_transom"]}
            g = a - out * .125                                               # plane of the leaves
            if kind == "double":
                d.update(hinge=g + u * (s0 + INSET_G), open_to=g + u * (s0 + INSET_G) + out * (w / 2 - INSET_G), hinge2=g + u * (s1 - INSET_G), open_to2=g + u * (s1 - INSET_G) + out * (w / 2 - INSET_G))
            elif kind == "single":
                d.update(hinge=g + u * (s0 + INSET_G), open_to=g + u * (s0 + INSET_G) + out * (w - 2 * INSET_G))
            ds.append({**d, **more})
        return {"id": id, "kind": "curtain", "side": side, "a": a, "b": b, "stations": st, "windows": [], "doors": ds, "depth": .225, "profile": prof, "levels": lev, **k}
    grid = lambda s0, lo, hi: [q for q in (s0 + MODULE * k for k in range(99)) if lo < q < hi]
    W0 = (0., 0.)
    sw, se, ne = L(W0, S_CORNER), L(S_CORNER, E_CORNER), L(E_CORNER, (X_WING, Y_NE))
    m = com["SW_main"]
    st_sw = grid(.1, 0, sw - .70) + [sw - (L(m["a"], m["b"]) - m["stations"][-1])]
    st_se = [com["SE"]["stations"][0]] + grid(1.53, 0, se - .5) + [se - .1]
    st_ne = [.1] + grid(E_CORNER[0] - 58.44, .5, ne - .5) + [ne - .1]
    u = unit(N_B - N_A)
    at = lambda s, d=0.: N_A + u * s + np.array([-u[1], u[0]]) * d            # point on the N wall, d behind its outer line
    y_out = float(N_A[1] + u[1] / u[0] * (X_WING - N_A[0]))
    wing = ((X_WING, Y_NE), (X_WING, y_out - N_T / abs(u[0])))
    st_wi = [.1] + grid(.1 + MODULE, 0, L(*wing) - .35)
    shops = ["coffee", "gallery", "bar", "bakery"]
    sw_doors = [(f"L00-f-{n}", "double", a, b, {}) for n, (a, b) in zip(shops, D["SW_double_doors"]["x"])]
    ne_doors = sorted([(f"L00-f-mate-{i + 1}", "double" if b - a > 2 else "single", E_CORNER[0] - b, E_CORNER[0] - a, {}) for i, (a, b) in enumerate(D["NE_doors"]["x"])], key=lambda d: d[2])
    y0 = com["NW"]["a"][1]
    r = D["NW_revolving_door"]
    nw_doors = [(f"L00-f-{n}", "double", y0 - b, y0 - a, {}) for n, (a, b) in zip(("coffee-NW", "lobby-side"), sorted(D["NW_double_doors"]["y"]))]
    nw_doors.append(("L00-f-main", "revolving", y0 - r["centre"][1] - r["diameter"] / 2, y0 - r["centre"][1] + r["diameter"] / 2, dict(c=r["centre"], r=r["diameter"] / 2, canopy_z=r["canopy_z"], posts_y=r["posts_y"], note="main entrance")))
    nw_doors.sort(key=lambda d: d[2])
    exit_ = [q for q in st_se if 16 < q < 18]
    se_doors = [("L00-f-exit", "single", exit_[0], exit_[1], dict(assumed=True, note="emergency exit at the end of the corridor, not visible in the renders"))]
    x0 = N_CUT - L(N_A, com["N"]["a"])                                        # s of the new run = s of the shared run - x0
    win = [dict(w, s0=w["s0"] - x0, s1=w["s1"] - x0) for w in com["N"]["windows"]]
    scr = [dict(w) for w in com["N_screen"]["windows"]]
    split = [w for w in scr if w["s0"] > N_CUT]
    win = [dict(w, s0=w["s0"] - N_CUT, s1=w["s1"] - N_CUT) for w in split] + win
    lv = lambda q, sash: [{**{k: v for k, v in w.items() if k in ("s0", "s1")}, "sill": F["n_window_L00"][0], "head": F["n_window_L00"][1], "sash": sash} for w in q]
    return [
        run("SW", "SW", W0, S_CORNER, st_sw, sw_doors), run("SE", "SE", S_CORNER, E_CORNER, st_se, se_doors), run("NE", "NE", E_CORNER, (X_WING, Y_NE), st_ne, ne_doors), run("NE_wing", "SE", *wing, st_wi),
        {"id": "N_screen", "kind": "punched", "side": "N", "wall": "L00-N-screen", "a": N_A, "b": at(N_CUT), "stations": [], "windows": lv([w for w in scr if w["s0"] < N_CUT], "open"), "doors": [], "depth": N_T, "screen": True,
         "profile": com["N_screen"]["profile"], "note": "free end of the slanted wall in front of the wing glass, open air on both sides"},
        {"id": "N", "kind": "punched", "side": "N", "wall": "L00-N", "a": at(N_CUT), "b": N_B, "stations": [], "windows": lv(win, "fixed"), "doors": [], "depth": N_T, "profile": com["N"]["profile"], "note": "slots 1.00 x 5.98 every 2.00 m from the floor"},
        run("NW", "NW", com["NW"]["a"], W0, com["NW"]["stations"], nw_doors)], at


INSET_G = .03


def structures(P):
    """parts of the ground floor that have no slot in the schema: signs, portal, claddings, free-standing pieces"""
    S, B, q = PG["signs"], F["sign_band"], []
    fa, r = PF["sign_fascia"], PG["doors"]["NW_revolving_door"]
    q += [{"id": "sign-band-SW", "kind": "sign_band", "line": [[fa["SW"]["x"][0], 0], [fa["SW"]["x"][1], 0]], "z0": B[0], "z1": B[1]}, {"id": "sign-band-NW", "kind": "sign_band", "line": [[0, fa["NW"]["y"][1]], [0, fa["NW"]["y"][0]]], "z0": B[0], "z1": B[1]}]
    text = dict(coffee_SW=("coffee", "retail_1"), sandwich=("sandwich", "retail_2"), art_gallery=("art gallery", "retail_3"), barley_bree=("barley-bree", "retail_4"), biscuit=("biscuit", "retail_5"), coffee_NW=("coffee", "retail_1"), coffee_mate_NE=("coffee mate", "retail_6"))
    for k, (t, room) in text.items():
        s = S.get(k)
        if s:
            x = s.get("x") or s.get("text_x")
            line = [[0, s["y"][1]], [0, s["y"][0]]] if k.endswith("NW") else [[x[1], Y_NE], [x[0], Y_NE]] if k.endswith("NE") else [[x[0], 0], [x[1], 0]]
            q.append({"id": f"sign-{k}", "kind": "sign", "text": t, "room": room, "line": line, "baseline_z": s.get("baseline_z")})
    c, d = r["centre"], r["diameter"] / 2
    q += [{"id": "revolving-door", "kind": "revolving_door", "c": c, "r": d, "z0": 0, "z1": r["canopy_z"][0]}, {"id": "entrance-canopy", "kind": "canopy", "c": c, "r": d + .05, "z0": r["canopy_z"][0], "z1": r["canopy_z"][1]},
          {"id": "entrance-portal", "kind": "portal", "poly": box(-.06, r["posts_y"][0], .225, r["posts_y"][1]).exterior.coords[:-1], "z0": 0, "z1": F["door_transom"]}]
    q += [{"id": "status-block", "kind": "status_block", "poly": box(.59, 23.35, 1.01, 26.45).exterior.coords[:-1], "z0": 0, "z1": .98, "front": "E", "note": "dark stone block with the STATUS mark in front of the glass at the end of the lift hall, reaches to the column (picture of the lift hall)"},
          {"id": "leaf-cloud", "kind": "leaf_cloud", "poly": box(.35, 23.05, 1.45, 26.75).exterior.coords[:-1], "z0": 2.0, "z1": 2.7, "note": "brass leaves on wires above the block"},
          {"id": "slats-column", "kind": "column_cladding", "of": "L00-col-15", "z0": 0, "z1": 5.47, "note": "walnut slats behind the palms (picture of the reception)"},
          {"id": "slats-desk", "kind": "wall_cladding", "line": [[8.1, 20.04], [8.1, 26.25]], "z0": 0, "z1": 4.9, "note": "walnut slats behind the reception desk"},
          {"id": "stone-lifts", "kind": "wall_cladding", "line": [[23.9, 29.0], [18.001, 29.0]], "z0": 0, "z1": 6.1, "note": "stone with portals round the lift doors"},
          {"id": "gallery-wall", "kind": "free_wall", "poly": box(27.3, 7.175, 36.3, 7.425).exterior.coords[:-1], "z0": 0, "z1": 4.0, "room": "retail_3"},
          {"id": "bar-wall", "kind": "free_wall", "poly": box(46.9, 7.275, 51.05, 7.425).exterior.coords[:-1], "z0": 0, "z1": 3.4, "room": "retail_4"}]
    return q


def build():
    P1 = pt.load_level("L01")
    W, S, D, R, X, Y = core_parts(P1)
    fac, at = facade()
    n0, n1, n2 = at(N_CUT, .2), at(0, .2), P1["walls"][[w["id"] for w in P1["walls"]].index("L01-N")]["a"]
    W += [{"id": "L00-N", "kind": "ext_solid", "a": n2, "b": n0, "t": N_T, "office": None}, {"id": "L00-N-screen", "kind": "ext_solid", "a": n0, "b": n1, "t": N_T, "office": None, "screen": True}]
    W += [{"id": i, "kind": k, "a": a, "b": b, "t": t, "office": None, "assumed": True, **(e[0] if e else {})} for i, k, a, b, t, *e in WALLS]
    lifts = [nd(e) for e in P1["elevators"]] + [{"id": i, "shaft": box(*s).exterior.coords[:-1], "car": box(*c).exterior.coords[:-1], "door": l, "wall": "L00-lift-N", "assumed": True, "note": "parking lift, serves the levels below only"} for i, s, c, l in LIFTS]
    P = {"schema": P1["schema"], "level": "L00", "applies_to": ["L00"], "built_by": "pipeline/plan/derived_l00.py", "source": {"page": None, "kind": "derived: floor 1 (cores, columns), photogrammetry of the renders (fronts, doors, signs), design (the rest)"},
         "outline": OUTLINE, "inner": INNER, "slab": {}, "walls": W, "solids": S, "doors": D, "facade": fac, "stairs": [], "elevators": lifts, "rooms": R, "fixtures": X, "symbols": Y, "structures": [], "dims": []}
    ccw = lambda p: list(p) if Polygon(p).exterior.is_ccw else list(p)[::-1]
    for e in lifts:
        e["shaft"], e["car"] = ccw(e["shaft"]), ccw(e["car"])
    for s in P["solids"]:
        if s.get("poly"):
            s["poly"] = ccw(s["poly"])
    P["doors"] += [{**door(P, i, w, at_, wd, side, **k), "assumed": True} for i, w, at_, wd, side, k in DOORS] + [{**lift_door(l, "L00-lift-N", i), "assumed": True} for i, s, c, l in LIFTS]
    P["slab"] = {"outer": OUTLINE, "holes": [e["shaft"] for e in lifts] + [r["poly"] for r in R if r["kind"] == "shaft"], "note": "ground slab; the stairs start on it"}
    P["stairs"] = [nd(s, turns=2, note="flights of floor 1; the storey of 6.90 m needs them twice, with a landing at half height") for s in P1["stairs"]]
    P["rooms"] = R + [pt.room_entry(P, i, k, n, s, None, CUTS, **{**m, "assumed": True}) for i, k, n, s, m in ROOMS]
    wall_y, m_x, f_x = 15.081, 51.929, 55.5
    fx = [("wc_pan", 53.25, 12.58, "N", "retail_4_wcm"), ("urinal", 52.36, 12.475, "N", "retail_4_wcm"), ("wc_pan", 54.225, 12.58, "N", "retail_4_wcf"), ("wc_pan", 55.075, 12.58, "N", "retail_4_wcf")]
    fx = [item(i, x, y, r, room=o) for i, x, y, r, o in fx]
    fx += [against("basin_counter", m_x, 13.75, "E", room="retail_4_wcm"), against("mirror_wall", m_x, 13.75, "E", wd=[.8, .03], room="retail_4_wcm"), against("hand_dryer", 53.7, 14.35, "W", room="retail_4_wcm"),
           against("basin_counter", f_x, 14.35, "W", room="retail_4_wcf"), against("mirror_wall", f_x, 14.35, "W", wd=[.8, .03], room="retail_4_wcf"), against("hand_dryer", wall_y, 55.0, "S", room="retail_4_wcf")]
    P["fixtures"] += [{**f, "assumed": True, "uid": f"{f['room']}.{f['id']}.{sum(g['room'] == f['room'] and g['id'] == f['id'] for g in fx[:n + 1])}"} for n, f in enumerate(fx)]
    P["structures"] = structures(P)
    P["notes"] = {
        "origin": "The brochure has no plan of this floor. Cores, stairs, lifts, shafts, toilets, shelters and columns are those of floor 1; fronts, doors and signs are measured in the renders; entries with assumed:true are design.",
        "heights": "door leaf 2.70, transom 3.91, sign band 4.81-5.88, underside of the slab 6.55; N windows 0-5.98 (data/levels.json)",
        "lifts": "P1 and P2 go from here down to the parking levels. The picture of the lift hall shows a stone wall with two portals at y 29 that no lift of the tower explains, and the developer counts seven lifts, five of which are in the plans.",
        "shops": "Order of the signs from the W corner: coffee, sandwich, art gallery, barley-bree, biscuit; coffee mate at the rear. The sandwich shop has no street door in the renders, it is entered from its neighbours.",
        "nav": "Obstacles: layouts/L00.json key _common holds walls, doors and items of all rooms in one list."}
    L = layouts()
    L["_common"] = merged(L)
    return P, L


if __name__ == "__main__":
    P, L = build()
    save("L00", P, L)
    if "--check" in sys.argv:
        import derived_check
        sys.exit(derived_check.main(["L00"]))
