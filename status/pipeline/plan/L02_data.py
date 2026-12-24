"""L02_data - floor 2 as measured on brochure page 18 (300 dpi raster line work + vector dimensions).  Read by L02_build.py.

Metres in the building frame B.  Every number was placed by eye on enlarged tiles and refined on the line itself (walls: plantools.snap_line, furniture:
least squares on the ink of the drawn edges, chairs and other symbols: template match).  Repeatability: walls and boxes about 1 cm, symbols 1 cm / 1 deg.
The axes of the demising walls come from the end points of the printed dimensions (exact) wherever one ends there.

DEMISING   id  ax ay bx by  office office     axis; walls run through their doors
ENTRANCES  office wall centre hinge leaf      centre along the wall; hinge = end of the opening (compass letter), leaf = side the door opens to

OFFICES    one text per office
 w id G|T|B V x y0 y1 | H y x0 x1 | S ax ay bx by    partition: G = 5 cm (drawn as a thin wall), T = 10 cm, B = 15 cm; V vertical, H horizontal, S slanted
 d wall from to hinge leaf                           door gap along that wall (x or y)
 exec own bench return low cab tall shelf panel reception meeting  x0 y0 x1 y1 F     drawn box; F = side its front looks to: desk = view of the user,
                                                     cabinet = doors, return = drawers, reception = visitors.  cab = low, always the two-door model;
                                                     tall, shelf: a number behind F sets the scale of the model by hand; panel = thin strip on a wall;
                                                     own = desk of a private office, gets the plain model (exec: desk_exec, not used, see NOTES); bench = other
                                                     desks; reception ... s = compact model
 <same>@ cx cy w d rot                               turned box: centre, width, depth, catalogue rotation
 kitchen x0 y0 x1 y1 F sx sy | kitchen@ cx cy w d rot sx sy               counter and the centre of its sink unit
 r x y dia [tx ty]                                   round table with 6 chairs: centre of the ring of chairs, drawn diameter, centre of the top if it differs
 o x y dia                                           small round table
 t v m a  x y rot [px py]                            task, visitor, meeting chair, armchair (centre of the drawn symbol; px py: where the page has it, if moved by hand)
 l x y                                               black laptop symbol
 z kind x y | z kind x0 y0 x1 y1                     zone: the closed room around a point | a part of the open space (clipped to its room)
 # comment"""

DEMISING = """
L02-w-18-1    30.924 17.783  30.924 27.136   18 1
L02-w-1-2     36.36  17.783  36.36  27.136   1 2
L02-w-2-3     44.424 18.739  44.424 27.136   2 3
L02-w-3-4     50.989 17.79   50.989 27.136   3 4
L02-w-corr-NE 48.86  17.79   53.727 17.79    3 4
L02-w-E53     53.727 4.696   53.727 18.413   5 6 7
L02-w-4-5     53.727 18.413  63.48  18.413   4 5
L02-w-5-6     53.727 13.086  65.645 13.086   5 6
L02-w-6-7     53.727 8.084   67.678 8.084    6 7
L02-w-7-8     53.727 4.696   57.349 4.696    7 8
L02-w-7-8b    57.349 .225    57.349 4.696    7 8
L02-w-8-N     47.781 6.247   53.727 6.247    8
L02-w-8-9     47.781 2.24    47.781 6.247    8 9
L02-w-8-9b    47.781 2.24    48.824 2.24     8 9
L02-w-8-9c    48.824 .225    48.824 2.24     8 9
L02-w-E50     50.853 6.247   50.853 9.282    9
L02-w-9-10    40.824 .225    40.824 9.282    9 10
L02-w-10-11   28.201 .225    28.201 15.432   10 11
L02-w-12-13   6.95   .225    6.95   2.835    12 13
L02-w-12-13b  6.95   2.835   8.174  2.835    12 13
L02-w-12-13c  8.174  2.835   8.174  9.706    12 13
L02-w-13-14   .225   8.032   6.70   8.032    13 14
L02-w-13-N    6.70   8.87    8.10   8.87     13
L02-w-14-E    6.70   8.032   6.70   12.77    14
L02-w-14-Eb   6.345  12.77   6.70   12.77    14
L02-w-14-Ec   6.345  12.77   6.345  15.17    14
L02-w-14-Ed   6.345  15.17   6.75   15.17    14
L02-w-14-15   .225   18.071  2.458  18.071   14 15
L02-w-14-15b  2.458  17.668  2.458  18.071   14 15
L02-w-14-15c  2.458  17.668  6.75   17.668   14 15
L02-w-15-16   8.174  26.255  8.174  27.985   15 16
L02-w-15-16b  8.174  27.985  7.573  29.627   15 16
L02-w-16-17   17.122 28.003  17.122 31.35    16 17
L02-w-16-17b  17.122 31.35   16.533 32.936   16 17
L02-w-17-18   23.774 26.255  23.774 32.51    17 18
L02-w-17-18b  23.774 32.51   22.766 35.239   17 18
"""

# offices 15, 16 and 17 have their doors in shared walls: common.json holds those three complete
ENTRANCES = """
13 L02-w-13-N     7.459  E N
14 L02-w-14-Ec    14.431 S E
18 C-corr-N       25.899 E S
1  C-corr-N       34.751 W S
2  C-corr-N       39.045 W S
3  L02-w-corr-NE  49.869 E S
4  L02-w-corr-NE  52.978 E S
5  L02-w-E53      14.111 S W
6  L02-w-E53      8.857  S W
7  L02-w-E53      6.967  S W
8  L02-w-8-N      51.683 W N
9  L02-w-E50      8.531  N E
10 C-corr-S       30.894 E N
11 C-lobS-E2      8.735  S W
12 C-lobS-W2      8.735  S E
"""
SHARED_ENTRANCES = {"C-d-lobW-N": "15", "C-d-lobN-W": "16", "C-d-lobN-E": "17"}

AREAS = {"1": 53, "2": 75, "3": 60, "4": 101, "5": 59, "6": 66, "7": 111, "8": 52, "9": 77, "10": 195, "11": 121, "12": 77, "13": 63, "14": 65, "15": 91, "16": 47, "17": 55, "18": 136}
SEEDS = {"1": (32, 20), "2": (39, 19.5), "3": (48, 23), "4": (52, 20), "5": (55, 15), "6": (55, 11), "7": (58, 6), "8": (53, 5.5), "9": (49, 7.5), "10": (30, 11.2), "11": (19, 9), "12": (11.5, 8),
         "13": (5.5, 4.3), "14": (5, 14), "15": (3.5, 20), "16": (14, 30), "17": (20, 29.8), "18": (29, 25)}

# id, kind, name, printed area, seed, virtual closures (open boundary to the next room), further keys
ROOMS = [("L02-corridor", "corridor", "מסדרון", 74, (30, 16.6), [((23.75, 15.2), (23.75, 17.9)), ((51.929, 15.2), (51.929, 17.75))], {"area_with": [f"B-cup-{i}" for i in range(1, 8)]}),
         ("L02-lobby-E", "lobby", "מבואה מזרחית", 25, (52.8, 12), [((51.929, 15.2), (51.929, 17.75))], {}),
         ("L02-lobby-SW", "lobby", "מבואה", 10, (7.4, 12), [], {})]

# two printed dimensions that end on the face of a demising wall instead of its axis: (printed cm, start point) -> why
EXPLAINED = {(1024, (7.477, 17.742)): "the CAD user picked the north face of the wall 14/15 here, not its axis (7.5 cm); the wall itself is fixed by three other dimensions",
             (173, (51.927, 16.082)): "the CAD user picked the west face of the wall of offices 5-7 here, not its axis (7.5 cm); the wall itself is fixed by the dimensions 680, 516 and 338"}

# narrow boxes with crossed diagonals; pages 19 and 21 draw the fire hose symbol in the same box
FIRE = [("5", 53.802, 53.82, 54.12, 17.46, 18.35), ("11", 23.85, 23.86, 24.17, 14.46, 15.37)]

# shared elements that page 18 draws differently from common.json
SHELL_FIX = {"B-d-shelter-S": {"hinge": [49.715, 9.279], "open_to": [49.715, 8.300]},       # hinge on the west jamb
             "C-corr-N": {"b": [40.741, 17.783]}}                                           # runs on in front of column B-col-W
SYMBOLS = [{"uid": f"{room}.inner_panel.1", "name": "inner_panel", "room": room, "poly": [[x0, 14.927], [x1, 14.927], [x1, 14.978], [x0, 14.978]],
            "note": "panel 5 cm thick inside the cupboard, 0.27 m behind its doors, in front of the risers; not in common.json"} for room, x0, x1 in (("A-cupS-1", 8.4, 9.35), ("A-cupS-2", 9.45, 11.545))]

# chairs whose real model would touch a pedestal, a cable tray, a table frame or another chair: {office: {place: (dx, dy[, scale])}}, found by L02_check.py --settle.
# Scale .93: arms and seat pass under the tray at 0.625, so that both visitors of 9 and 10 stand as drawn (11 cm off otherwise)
NUDGE = {
    "1": {(33.100, 25.755): (0.003, 0.009)},
    "2": {(38.432, 20.319): (0.002, 0.005), (42.495, 22.640): (-0.052, 0.019), (42.030, 20.157): (-0.023, 0.009)},
    "3": {(49.633, 24.020): (-0.005, -0.014), (46.550, 22.622): (-0.003, -0.007), (48.070, 20.056): (-0.061, -0.035)},
    "4": {(53.528, 24.820): (-0.009, -0.023), (56.223, 24.822): (-0.009, -0.023)},
    "7": {(59.888, 5.693): (0.060, 0.164), (61.630, 1.165): (-0.011, 0.064), (64.612, 1.165): (-0.011, 0.064)},
    "8": {(53.135, 2.538): (0.012, 0.033)},
    "9": {(42.928, 1.543): (0, 0, .93), (42.925, 0.942): (0, 0, .93), (46.393, 1.543): (0, 0, .93), (46.390, 0.942): (0, 0, .93)},
    "10": {(39.672, 1.543): (0, 0, .93), (39.668, 0.940): (0, 0, .93), (32.655, 1.455): (-0.025, 0, .93), (39.325, 4.952): (-0.011, -0.031), (33.115, 9.645): (0.000, 0.100),
           (34.900, 9.647): (0.016, 0.094), (33.100, 8.555): (-0.015, -0.084), (34.885, 8.555): (0.067, -0.080), (32.665, 14.396): (0.042, 0.000)},
    "11": {(20.842, 9.742): (0.000, -0.050), (18.670, 4.708): (0.009, 0.023)},
    "12": {(13.905, 3.995): (-0.011, -0.031), (13.582, 7.356): (0.165, -0.138)},
    "13": {(1.537, 3.798): (0.008, 0.021)},
    "15": {(1.550, 20.440): (0.011, 0.019), (5.455, 24.165): (0.017, 0.098), (6.630, 24.168): (0.053, 0.091), (5.437, 23.075): (-0.016, -0.094),
           (6.615, 23.075): (-0.018, -0.103)},
    "17": {(18.998, 28.953): (-0.074, 0.013), (23.280, 28.145): (0.019, 0.052)},
    "18": {(29.195, 18.847): (0.010, -0.054), (25.558, 23.047): (0.017, 0.098), (26.750, 23.050): (0.053, 0.091), (25.540, 21.957): (0.000, -0.090),
           (26.735, 21.958): (-0.032, -0.089), (26.238, 25.265): (0.003, 0.009), (25.070, 35.600): (-0.015, -0.003)},
}

OFFICES = {}
OFFICES["13"] = """
w a G V 3.003 .225 7.957
d a 4.055 4.815 N W
d a 5.275 6.015 S W
w b T H 5.11 .225 2.10
w b2 G H 5.11 2.10 3.003
w c G H 3.695 3.003 6.16
d c 3.31 4.07 W S
w e T V 6.104 2.79 3.75
w f T H 2.862 6.05 6.95
# private room S
own .226 2.865 1.809 3.637 N
t 1.245 2.783 0
v .940 3.800 190
v 1.537 3.798 170
l .56 3.28
return .226 1.880 .597 2.866 E
low .226 1.474 1.809 1.880 N            # drawn across the round column
# private room N
own .226 6.015 1.817 6.824 S
t 1.274 6.887 180
v .943 5.895 350
v 1.542 5.895 10
l .61 6.39
return .226 6.823 .572 7.599 E
low .226 7.599 2.975 7.945 S
# team room
bench 4.453 2.907 6.056 3.672 N
t 5.359 2.745 0
l 5.68 3.33
bench 3.970 .222 4.777 1.824 E
bench 4.777 .222 5.553 1.824 W
t 4.007 1.161 270
t 5.529 1.160 90
l 4.40 .60
l 5.15 .57
tall 6.404 .222 6.877 2.819 W
# entrance
reception 6.107 4.450 8.100 5.140 N
t 7.148 4.471 0
tall 6.161 2.904 8.109 3.552 N
tall 3.027 6.116 3.437 7.957 E
r 4.820 6.949 1.28 4.839 6.981
z private 2.3 1.0
z private 2.3 6.5
z open 3.5 2.5
z open 5.2 4.3
z meeting 3.02 5.75 6.05 8.0
z reception 6.05 2.85 8.12 5.85
"""
OFFICES["14"] = """
w a G V 2.848 8.107 17.6
d a 9.61 10.39 N W
d a 10.83 11.61 S W
d a 14.81 15.59 S W
w b T H 10.557 1.773 2.848
w c T V 1.823 9.872 10.607
w e T H 9.520 .225 .572
w f T H 14.640 .225 2.25
w f2 G H 14.640 2.25 2.848
# kitchen
kitchen .224 8.107 2.823 8.671 N 1.25 8.38
# private room with the closet behind column 16
tall .224 9.873 1.777 10.607 N
a .705 11.062 285.6
o 1.452 11.028 .58
own .224 12.455 1.817 13.247 S
t 1.263 13.309 180
v .937 12.313 350
v 1.537 12.310 10
l .60 12.82
return .224 13.247 .616 14.244 E
low .224 14.244 1.817 14.595 S
# private room N
own .224 15.707 1.817 16.480 S
t 1.273 16.560 180
v .943 15.558 350
v 1.542 15.558 10
l .61 16.06
return .224 16.480 .635 17.476 E
low .224 17.475 1.836 17.864 S
# open space
tall 2.867 8.107 6.633 8.671 N
reception 4.009 9.873 6.636 10.585 N s
t 5.155 9.829 0
r 3.896 12.864 1.28 3.913 12.896
bench 2.866 16.841 4.471 17.602 N
bench 4.471 16.841 6.061 17.602 N
t 3.958 16.704 0
t 5.247 16.704 0
l 3.22 17.23
l 5.70 17.25
z kitchen 2.2 9.2
z private 2.3 11.4
z private 2.3 16.8
z open 5.8 12.2
z reception 2.85 8.0 6.75 11.0
z meeting 2.85 11.75 5.05 14.0
"""
OFFICES["15"] = """
w a G V 2.849 17.74 24.94
d a 20.41 21.18 N W
d a 21.70 22.48 S W
w b T H 21.448 .225 2.849
w c G H 24.94 .225 4.90
d c 3.065 3.845 W N
w c2 T H 24.94 4.90 8.10
w e G V 4.103 21.99 24.94
d e 22.22 22.99 S E
w f G H 21.988 4.078 5.76
w f2 T H 21.988 5.76 8.10
# waiting area at the entrance
a 3.445 18.235 270
a 5.300 18.255 90
o 4.355 18.260 .68
# private rooms
own .223 19.509 1.817 20.303 N
t 1.263 19.446 0
v .950 20.442 190
v 1.550 20.440 170
l .57 19.93
return .223 18.532 .616 19.509 E
low .223 18.146 1.817 18.532 N          # column 15 stands 12 cm into its back
own .223 22.763 1.817 23.571 S
t 1.263 23.632 180
v .930 22.638 350
v 1.532 22.633 10
l .60 23.14
return .223 23.571 .616 24.566 E
low .223 24.566 1.817 24.919 S
# meeting room
meeting 4.923 23.085 7.058 24.160 N
m 5.455 24.165 180
m 6.045 24.165 180
m 6.630 24.168 180
m 5.437 23.075 0
m 6.028 23.075 0
m 6.615 23.075 0
m 4.877 23.630 270
m 7.045 23.613 90
low 7.743 22.023 8.095 24.896 W
# reception
tall 5.839 21.560 8.095 21.951 S
reception 5.858 20.036 8.095 20.728 S
t 6.805 20.731 180
# open room along the N facade
bench 4.905 24.990 6.506 25.724 S
bench 6.506 24.990 8.095 25.724 S
t 5.759 25.907 180
t 7.360 25.907 180
l 6.16 25.31
l 7.75 25.30
bench .223 24.970 1.023 26.559 W
t 1.000 25.633 90
l .59 26.18
bench@ 2.414 27.304 1.600 .783 20.27   # its W front corner is hidden by column 01
bench@ 3.917 27.859 1.600 .783 20.27
bench@ 5.413 28.412 1.595 .783 20.27
bench@ 6.899 28.966 1.584 .787 20.27
t 2.729 26.852 20.27
t 4.171 27.345 20.27
t 5.669 27.896 20.27
t 7.161 28.454 20.27
l 2.80 27.48
l 4.30 28.04
l 5.80 28.59
l 7.29 29.14
z private 2.3 18.8
z private 2.3 22.2
z meeting 4.6 22.5
z open 3.0 25.6
z open 3.5 20.0
z lounge 2.85 17.6 6.0 19.0
z reception 5.6 19.6 8.12 22.0
"""
OFFICES["16"] = """
w a G V 11.191 26.255 30.10
d a 28.48 29.24 N W
w a2 B S 11.191 30.194 10.934 30.890
# private room
own@ 8.863 28.627 1.615 .785 200.27
t 8.936 29.158 200.27
v 8.970 28.100 10.27
v 9.535 28.305 30.27
l 8.48 28.46
low 8.235 26.254 11.167 26.740 N
low@ 9.336 30.066 3.465 .397 200.27     # strip under the N windows
# open space
r 12.510 27.355 1.376
bench@ 12.335 30.579 1.599 .789 290.27
bench@ 13.084 30.829 1.558 .789 110.27
t 12.048 30.247 290.27
t 13.501 30.836 110.27
l 12.19 31.01
l 12.90 31.24
bench@ 14.911 31.531 1.600 .789 290.27
bench@ 15.660 31.780 1.562 .788 110.27
t 14.665 31.237 290.27
t 16.077 31.785 110.27
l 14.77 31.96
l 15.48 32.19
kitchen 15.0 28.555 17.047 29.177 N 16.11 28.875
z private 10.6 27.8
z open 14.0 29.6
z meeting 11.2 26.2 14.1 28.6
z kitchen 14.6 28.0 17.1 29.85
"""
OFFICES["17"] = """
w a G V 21.245 26.255 29.096
d a 28.15 28.91 N E
w b G H 29.071 21.22 23.699
# open space
bench@ 18.204 32.708 1.604 .800 290.27
bench@ 18.957 32.978 1.600 .802 110.27
bench@ 18.987 31.720 1.601 .788 20.27
t 17.782 32.721 290.27
t 19.275 33.259 110.27
t 19.281 31.423 20.27
l 18.37 32.32
l 19.11 32.55
l 18.56 31.58
bench@ 20.929 33.693 1.608 .801 290.27
bench@ 21.683 33.961 1.601 .801 110.27
bench@ 21.713 32.701 1.602 .791 20.27
t 20.510 33.696 290.27
t 22.002 34.233 110.27
t 21.915 32.389 20.27
l 21.09 33.30
l 21.83 33.53
l 21.29 32.56
r 21.746 30.373 1.376
kitchen 23.200 29.096 23.707 31.500 W 23.45 30.22      # its N end follows the slanted wall
reception 17.193 28.061 19.724 28.762 S
t 18.998 28.953 180
# private room
own 22.175 27.228 23.707 28.021 N
t 22.840 27.027 0
v 22.605 28.145 190
v 23.280 28.145 170
l 23.36 27.64
z private 21.8 28.7
z open 19.5 30.3
z reception 17.1 26.2 21.25 29.6
z meeting 20.6 29.0 22.85 31.45
z kitchen 22.85 29.0 23.75 31.6
"""
OFFICES["18"] = """
w a T H 20.899 23.90 28.21
w b G V 28.159 20.849 26.494
d b 21.13 21.91 S W
d b 24.32 25.10 S W
w b2 G V 28.159 26.894 29.355
d b2 28.32 29.09 N W
w c T H 24.086 23.90 28.159
w e T H 26.696 23.85 26.475
w f T H 29.305 23.85 28.184
w g G V 26.920 29.305 32.249
d g 29.52 30.28 S W
w h T H 32.249 23.85 27.658
w i G V 27.633 32.694 33.957
d i 32.89 33.66 S W
w j G S 25.901 36.39 26.807 33.94
w k T H 33.957 26.78 27.65
w k2 G H 33.957 27.65 30.20
d k2 28.10 28.86 W N
# storage strips along the W wall
low 23.903 17.859 24.273 20.851 E
low 23.903 20.948 24.273 24.043 E
low 23.903 24.138 24.273 26.665 E
low 23.844 26.746 24.273 29.262 E
low 23.844 29.355 24.273 32.197 E
tall 30.204 17.859 30.860 27.146 W
# waiting area
a 24.797 20.295 183
a 25.680 20.295 177.5
reception 28.376 17.859 29.068 19.588 W
t 29.195 18.847 90
# meeting room
meeting 25.029 21.968 27.176 23.044 N
m 25.558 23.047 180
m 26.155 23.050 180
m 26.750 23.050 180
m 25.540 21.957 0
m 26.138 21.958 0
m 26.735 21.958 0
m 24.982 22.512 270
m 27.160 22.498 90
# private rooms
own 25.289 25.054 26.064 26.665 E
t 25.312 25.522 270
v 26.238 25.265 80
v 26.240 25.870 100
l 25.69 26.30
own 25.289 26.746 26.063 28.345 E
t 25.312 27.871 270
v 26.240 28.108 100
v 26.238 27.505 80
l 25.71 27.12
own 25.168 30.609 25.944 32.197 E
t 25.193 31.076 270
v 26.120 31.430 100
v 26.120 30.825 80
l 25.57 31.86
# lounge at the E windows
a 27.393 31.698 266.9
a 27.372 30.655 273.1
a 29.725 33.483 180
a 29.745 31.885 0
a 29.725 31.117 180
o 29.767 32.688 .68
o 29.785 30.293 .68
# kitchen room: counter along the slanted wall, cabinet along the S wall, bar at the window with three seats
kitchen@ 23.643 33.879 3.160 .552 290.27 23.55 34.08
low 24.46 32.292 26.471 32.681 N
bench@ 25.016 35.848 2.013 .400 20.27
m 24.528 35.400 20.27
m 25.07 35.60 20.27
m 25.58 35.80 20.27
# team room N
bench@ 26.568 35.785 1.599 .800 110.27
return@ 27.038 34.520 1.099 .799 110.27
t 26.977 36.141 110.27
l 26.72 35.35
bench 29.419 35.973 30.204 37.573 E
bench 29.419 33.980 30.205 35.973 E
t 29.197 36.713 270
t 29.197 35.230 270
l 29.83 36.35
l 29.82 35.62
z open 29.4 25.0
z lounge 23.85 17.8 26.475 20.95
z reception 28.1 17.8 30.25 20.3
z lounge 26.94 29.4 30.25 34.0
z meeting 24.7 21.4
z private 27.3 25.0
z private 27.3 28.0
z private 26.3 30.0
z kitchen 25.2 34.0
z open 28.5 35.0
"""
OFFICES["1"] = """
w a G H 24.731 30.999 34.43
d a 33.50 34.26 E N
w b T V 34.405 25.30 27.136
w b2 G V 34.405 24.706 25.30
w c G V 33.444 21.131 24.731
d c 21.27 22.05 S W
w e G H 21.156 30.999 33.469
w f G H 22.320 34.65 36.285              # free-standing screen, open to the W
# private room N
low 30.999 24.756 31.368 27.146 E
own 32.145 25.541 32.937 27.146 E
t 32.177 26.020 270
v 33.103 26.358 100
v 33.100 25.755 80
l 32.55 26.79
# private room S
own 30.983 22.515 32.607 23.288 S
t 32.038 23.388 180
v 31.710 22.378 350
v 32.310 22.375 10
l 31.38 22.88
return 30.983 23.288 31.404 24.287 E
low 30.983 24.286 32.607 24.706 S
# open space
tall 30.983 17.856 31.535 21.131 E
reception 32.708 17.856 33.401 19.752 E
t 32.704 18.846 270
r 35.015 20.926 1.28
bench 35.536 22.348 36.292 23.937 E
bench 35.536 23.937 36.292 25.541 E
bench 35.536 25.541 36.292 27.146 E     # column 18 stands in its back
t 35.578 23.398 270
t 35.578 24.984 270
t 35.578 26.598 270
l 35.96 22.72
l 35.96 24.31
l 35.96 25.92
z private 33.8 25.6
z private 33.1 22.4
z open 34.9 24.0
z reception 30.9 17.8 33.7 21.2
z meeting 33.7 19.5 36.3 22.3
"""
OFFICES["2"] = """
w a T V 40.537 24.02 25.936
w b G H 24.020 36.435 44.349
d b 39.65 40.41 E N
d b 40.70 41.46 W N
w c G V 39.479 21.268 24.02
d c 23.10 23.86 N W
w e G V 41.527 21.268 24.02
d e 23.10 23.88 N E
w f G H 21.293 36.435 39.504
w f2 G H 21.293 40.537 44.349
d f2 40.65 41.42 W S
w g G V 40.562 18.92 21.318
# strip of cabinets along the W wall
low 36.427 18.271 36.792 26.497 E
# private room NW
own 37.732 24.035 38.539 25.645 E
t 37.591 25.125 270
v 38.647 25.350 100
v 38.643 24.750 80
l 38.17 24.42
a 39.137 26.765 184
a 39.997 26.765 177
# private room W
own 37.732 21.318 38.538 22.942 E
t 37.591 22.413 270
v 38.647 22.640 100
v 38.645 22.038 80
l 38.17 21.70
# reception
low 36.792 20.970 39.500 21.268 S
reception 36.792 19.772 39.500 20.321 S
t 38.432 20.319 180
# private room E
own 42.607 21.318 43.381 22.901 W
t 43.541 22.393 90
v 42.495 22.640 260
v 42.490 22.038 280
l 42.98 21.66
# private room SE
own 42.161 18.839 42.956 20.420 W
t 43.033 19.872 90
v 42.030 20.157 260
v 42.027 19.555 280
l 42.55 19.18
low 43.963 18.839 44.358 21.268 W
# team room N
bench 40.895 26.356 42.485 27.146 N
bench 42.485 26.356 44.093 27.146 N
return 44.093 26.356 44.349 27.146 S
t 41.990 26.316 0
t 43.595 26.316 0
l 41.24 26.76
l 42.84 26.76
bench 41.837 24.035 44.358 24.831 S
t 42.808 24.870 180
l 42.22 24.41
z private 39.3 25.6
z private 39.0 23.4
z private 41.8 23.3
z private 41.2 20.4
z open 43.2 25.6
z open 40.5 23.0
z reception 36.4 18.2 40.54 21.3
"""
OFFICES["3"] = """
w a G H 24.020 44.499 48.388
d a 47.46 48.23 E N
w b T V 48.388 22.776 26.04
d b 22.97 23.76 S E
w b3 T H 25.99 48.338 48.697             # return to column 13
w c G H 22.801 48.338 50.914
w e G V 47.357 21.25 24.02
d e 23.10 23.87 N W
w f T H 21.300 44.499 46.85
w f2 G H 21.300 46.85 47.382
w g T V 46.789 18.839 21.30
d g 19.68 20.45 N W
# team room N
bench 44.491 26.356 46.672 27.146 N
bench 46.672 26.356 48.688 27.146 N
t 45.872 26.315 0
t 47.638 26.315 0
l 46.30 26.77
l 47.03 26.76
bench 44.491 24.035 46.914 24.831 S
t 45.872 24.870 180
l 46.56 24.42
# private room NE
return 49.094 26.374 50.924 27.146 S     # deep surface under the window
own 49.373 24.162 50.924 24.952 S
t 49.922 25.033 180
v 49.633 24.020 350
v 50.233 24.017 10
l 50.61 24.54
# private room W
low 44.491 21.353 44.887 23.995 E
own 45.656 21.351 46.431 22.901 E
t 45.495 22.393 270
v 46.550 22.622 100
v 46.547 22.020 80
l 46.07 21.69
# archive
shelf 44.491 18.839 44.887 21.261 E
tall 44.887 20.665 46.740 21.262 S
shelf 44.887 18.839 46.750 19.243 N
# reception and waiting area
tall 46.832 18.839 48.198 19.243 N
reception 48.197 18.918 48.891 20.767 E
t 48.070 20.056 270
a 49.477 22.295 190
a 50.430 22.297 170.6
z open 47.5 25.3
z private 48.8 24.4
z private 47.0 23.5
z storage 45.8 20.0
z open 48.0 22.0
z reception 46.8 18.8 49.2 21.25
z lounge 48.9 21.25 50.95 22.85
"""
OFFICES["4"] = """
w a G H 23.814 51.064 61.40
d a 52.14 52.90 W N
d a 55.10 55.86 W N
d a 59.64 60.40 E N
w b T V 54.914 23.814 27.136
w c T V 57.594 23.814 27.136
w e T H 22.590 52.366 54.727
w e2 G H 22.608 54.727 61.89
d e2 56.35 57.14 E S
d e2 60.44 61.21 E S
w f T V 54.727 18.488 22.65
w g T V 58.626 18.488 22.608
# private rooms N
a 51.500 26.612 189.4
a 51.517 25.293 350.6
own 53.256 24.954 54.866 25.746 S
t 53.815 25.825 180
v 53.528 24.820 350
v 54.127 24.817 10
l 54.51 25.34
return 54.457 25.746 54.866 26.745 W
low 53.256 26.743 54.866 27.146 S
own 55.962 24.954 57.547 25.747 S
t 56.527 25.826 180
v 56.223 24.822 350
v 56.817 24.817 10
l 57.20 25.34
low 55.962 26.745 57.139 27.146 S
own 57.644 24.954 59.254 25.747 S
t 58.685 25.826 180
v 58.360 24.820 350
v 58.960 24.820 10
l 58.02 25.32
return 57.644 25.746 58.053 26.745 E
low 57.644 26.743 59.254 27.146 S
# entrance
a 51.690 18.335 350.6
a 54.127 18.913 8.7
low 52.366 21.925 54.681 22.538 S
return 54.215 21.011 54.681 21.926 W
reception 52.366 20.321 54.681 21.011 S
t 53.259 21.152 180                      # half hidden by the desk
# open room S
bench 54.779 19.392 55.528 20.991 W
bench 54.779 20.991 55.528 22.579 W
return 54.777 18.488 55.528 19.392 E
bench 57.811 19.385 58.583 20.971 E
bench 57.811 20.971 58.583 22.579 E
return 57.811 18.488 58.576 19.385 W
return 55.528 18.489 57.811 19.080 N    # column 08 stands 20 cm into its back
t 55.736 21.713 90
t 55.736 20.128 90
t 57.645 21.713 270
t 57.640 20.128 270
l 55.12 21.33
l 55.12 19.75
l 58.23 21.36
l 58.23 19.77
# open room SE
bench 58.680 19.385 59.438 20.970 W
bench 58.680 20.970 59.438 22.579 W
return 58.676 18.488 59.438 19.385 E
t 59.638 21.713 90
t 59.638 20.127 90
l 59.03 21.32
l 59.03 19.74
bench@ 62.060 20.865 1.591 .795 292.12
bench@ 62.664 19.388 1.600 .799 292.12
t 61.492 20.884 292.12
t 62.072 19.444 292.12
l 62.24 20.48
l 62.84 19.00
z private 52.5 24.8
z private 55.4 24.5
z private 60.5 24.6
z open 56.6 21.5
z open 60.4 21.5
z open 56.0 23.2
z reception 52.2 19.75 54.75 22.65
z lounge 50.9 17.8 54.75 19.75
"""
OFFICES["5"] = """
w a T V 58.535 14.718 18.338
w b G H 14.743 58.485 61.202
d b 60.22 60.99 E N
w c G V 61.202 13.161 14.718
d c 13.67 14.43 S E
w c2 T V 61.202 14.718 17.336
# entrance, kitchen, round table
kitchen 53.803 17.699 57.050 18.338 S 55.555 18.025
low 53.801 14.854 54.253 17.699 E
low 57.648 17.902 63.500 18.364 S
cab 58.053 14.713 58.486 17.902 W
low 53.801 13.141 63.073 13.552 N
r 56.587 16.133 1.376
# private room
own 58.580 16.132 60.207 16.906 S
t 59.638 16.988 180
v 59.308 15.985 350
v 59.910 15.985 10
l 58.98 16.49
return 58.580 16.906 59.005 17.902 E
# open room SE
bench 61.242 14.713 62.037 16.155 W
t 62.140 15.697 90
l 61.62 15.06
return 61.245 16.155 62.037 17.720 E    # same depth and height as the desk, no chair; column 11 stands in its corner
bench@ 63.515 17.308 1.600 .797 292.12 under   # the far corner disappears under the strip along the wall
bench@ 64.118 15.826 1.600 .797 292.12
bench@ 64.720 14.341 1.605 .797 292.12
t 62.999 17.220 292.12
t 63.583 15.798 292.12
t 64.187 14.310 292.12
l 63.69 16.93
l 64.30 15.45
l 64.90 13.96
z private 60.7 15.2
z open 62.3 14.0
z open 56.0 14.3
z kitchen 53.75 16.9 57.05 18.4
z meeting 55.2 14.75 58.05 16.9
"""
OFFICES["6"] = """
w a T V 57.492 8.159 11.525
w b G H 11.499 57.442 63.02
d b 57.77 58.53 W S
d b 60.29 61.05 W S
w c T V 60.127 8.159 11.499
w e T V 63.020 8.159 13.011
d e 11.74 12.50 N E
# entrance and kitchen
kitchen 53.801 12.450 57.119 13.020 S 55.55 12.75
low 57.119 12.638 65.100 13.020 S
a 54.240 11.545 189.4
a 54.255 10.095 350.6
o 54.323 10.840 .58
reception 55.630 8.142 56.325 10.058 W
t 56.467 9.041 90
tall 57.156 8.144 57.446 10.221 W
# private room
own 58.479 9.509 60.089 10.301 N
t 59.038 9.444 0
v 58.763 10.443 190
v 59.365 10.440 170
l 59.70 9.94
low 57.541 8.142 60.089 8.514 N
# meeting room
r 61.551 9.898 1.376                     # table edge not visible on this pale floor, size as in office 5
low 60.165 8.144 62.976 8.534 N
# open room SE
bench 63.058 8.142 63.829 9.753 W
bench 63.070 9.753 63.829 11.358 W
t 63.843 10.554 90
t 63.843 8.950 90
l 63.43 10.10
l 63.42 8.51
bench@ 65.655 11.998 1.603 .801 292.12
t 65.158 11.890 292.12
l 65.83 11.62
bench@ 66.868 9.085 1.600 .774 292.12
t 66.404 8.882 292.12
l 67.06 8.71
z private 58.0 11.0
z meeting 60.6 11.0
z open 64.6 10.0
z open 55.5 11.2
z kitchen 53.75 11.95 57.2 13.05
z lounge 53.75 9.4 55.3 11.95
z reception 55.3 8.1 57.5 10.3
"""
OFFICES["7"] = """
w a G V 61.772 4.367 5.09
w a2 T V 61.783 5.09 8.009
w b G H 4.392 61.747 65.85
d b 62.05 62.82 W N
w b2 T H 4.367 65.85 66.602
w b3 T S 66.602 4.367 69.05 5.353
w c T V 65.904 .225 4.367
d c 3.415 4.175 N E
w e G H 3.236 57.424 65.904
d e 58.49 59.26 E S
d e 61.64 62.41 E S
d e 64.86 65.62 E S
w f T V 59.552 .225 3.236
w g T V 62.660 .225 3.236
# entrance: waiting area, strips, reception
low 53.801 7.638 61.736 8.010 S
a 54.550 5.763 260.6
a 56.615 5.782 99.4
o 55.587 5.768 .68
low 53.801 4.769 57.424 5.202 N
reception 59.191 5.059 59.801 7.639 W s
t 59.888 6.785 90
t 59.888 5.693 90
tall 61.166 5.095 61.736 7.639 W
# open room NE
return 61.833 7.212 62.896 8.009 S
bench 62.896 7.212 64.496 8.009 N
bench 64.496 7.212 66.102 8.010 N
bench 66.102 7.212 67.695 8.010 N
t 63.714 7.189 0
t 65.317 7.189 0
t 66.722 7.189 0
l 63.25 7.62
l 64.85 7.62
l 66.45 7.62
bench 63.302 4.417 64.921 5.197 S
bench 64.921 4.417 66.509 5.197 S
t 64.203 5.244 180
t 65.928 5.244 180
l 63.69 4.78
l 66.16 4.79
return 66.515 4.640 67.115 5.197 N      # stands for the wedge-shaped piece between this row and the turned desk
bench@ 67.922 5.348 1.600 .784 202.12   # ends at the facade
t 67.540 5.700 202.12
l 68.35 5.51
# open room SE
bench 65.946 .225 66.751 1.723 W
bench 65.942 1.825 66.751 3.312 W
t 66.956 2.281 90
t 66.956 .987 90
l 66.32 2.94
l 66.34 .58
bench@ 68.774 4.361 1.558 .802 292.12
bench@ 69.367 2.898 1.599 .802 292.12
bench@ 69.970 1.418 1.598 .802 292.12
t 68.195 4.404 292.12
t 68.795 2.923 292.12
t 69.400 1.439 292.12
l 68.94 4.00
l 69.54 2.52
l 70.15 1.03
# kitchen room
kitchen 57.548 .233 58.115 3.211 E 57.825 1.32
# private rooms S
own 60.715 .622 61.489 2.215 E
t 60.573 1.850 270
v 61.633 1.845 100
v 61.630 1.165 80
l 61.13 1.00
low 59.593 .225 62.614 .622 N
own 63.701 .622 64.476 2.215 E
t 63.560 1.850 270
v 64.618 1.845 100
v 64.612 1.165 80
l 64.11 1.00
low 62.704 .225 65.860 .622 N
z kitchen 58.8 1.5
z private 60.2 2.8
z private 63.2 2.8
z open 67.8 2.0
z open 64.5 6.2
z open 58.5 3.9
z lounge 53.75 4.7 57.42 7.0
z reception 58.9 4.5 61.8 7.7
"""
OFFICES["8"] = """
w a G H 4.222 47.856 51.761
w b T V 51.761 .225 4.26
d b 3.315 4.075 N W
w c G H 3.236 51.761 57.274
d c 53.54 54.30 E S
d c 54.68 55.44 W S
w e T V 54.468 .225 2.55
w e2 G V 54.468 2.55 3.236
# entrance and kitchen
kitchen 47.856 4.247 48.439 6.172 E 48.145 5.26
tall 53.154 4.612 53.669 6.172 W
return 56.546 3.261 57.285 4.630 W       # deep surface in the corner
# room for two
bench 47.847 2.602 48.642 4.197 W
t 48.625 3.618 90
l 48.27 2.98
return 47.847 2.313 48.891 2.602 N       # ledge behind the desk
bench 49.151 .220 50.739 1.006 S
t 50.166 1.093 180
l 49.53 .58
return 50.739 .221 51.716 1.006 N
# private rooms
own 51.810 1.620 53.401 2.398 N
t 52.842 1.536 0
v 52.535 2.543 190
v 53.135 2.538 170
l 52.16 2.02
return 51.810 .622 52.201 1.621 E
low 51.810 .220 53.401 .622 N
own 55.537 1.620 57.121 2.398 N
t 56.093 1.536 0
v 55.825 2.540 190
v 56.420 2.538 170
l 56.75 2.04
return 56.732 .622 57.121 1.621 W
low 55.537 .220 57.119 .622 N
z private 50.4 2.9
z private 53.9 1.2
z private 55.0 1.2
z open 52.0 5.2
z kitchen 47.8 4.2 49.4 6.2
"""
OFFICES["9"] = """
w a T V 43.063 4.384 9.282
w b T H 4.434 42.26 43.10
w b2 G H 4.425 43.10 46.353
w c T V 45.725 6.90 9.282
d c 7.74 8.50 S W
w e T H 6.900 43.063 46.353
w f T V 46.353 4.40 6.95
d f 4.60 5.40 S W
w g G H 3.093 40.899 47.706
d g 43.26 44.03 E S
d g 46.68 47.47 E S
w h T V 44.230 .225 3.093
# open row W
bench 42.218 4.484 43.019 6.076 E
bench 42.218 6.076 43.019 7.661 E
bench 42.218 7.661 43.019 9.281 E
t 42.141 8.412 270
t 42.140 6.807 270
t 42.140 5.222 270
l 42.64 8.05
l 42.64 6.45
l 42.64 4.86
# archive
shelf 43.110 8.880 45.681 9.281 S .935
shelf 43.110 6.950 43.464 8.880 E .935
shelf 43.464 6.950 45.681 7.336 N .935
# meeting room
low 43.110 4.450 43.464 6.850 E
r 44.499 5.661 1.376
# reception and waiting area
reception 46.996 7.559 47.568 9.281 E
t 46.836 8.412 270
tall 45.772 8.880 46.997 9.281 S
a 49.460 6.848 350.6
a 50.390 6.870 10
# private rooms S
low 40.899 .220 41.246 3.068 E
own 42.124 .223 42.930 1.825 E
t 42.076 1.455 270
v 42.928 1.543 100
v 42.925 .942 80
l 42.55 .60
low 44.280 .225 44.639 3.068 E
own 45.600 .223 46.387 1.825 E
t 45.533 1.456 270
v 46.393 1.543 100
v 46.390 .942 80
l 46.02 .61
o 48.113 1.520 .58
a 48.213 .777 81.9
z private 42.0 2.6
z private 46.0 2.6
z storage 44.6 8.0
z meeting 45.7 4.8
z open 41.5 5.0
z reception 45.72 7.2 48.0 9.3
z lounge 48.6 6.2 50.9 7.7
"""
OFFICES["10"] = """
w a G H 2.899 28.276 40.749
d a 30.10 30.85 E S
d a 33.54 34.30 E S
d a 36.54 37.29 E S
d a 39.72 40.48 E S
w b1 T V 31.100 .225 2.62
w b1g G V 31.100 2.62 2.899
w b2 T V 34.480 .225 2.62
w b2g G V 34.480 2.62 2.899
w b3 T V 37.540 .225 2.62
w b3g G V 37.540 2.62 2.899
w c G H 4.039 28.276 36.198
d c 29.67 30.45 W N
w c2 G H 4.039 37.395 40.749
w e G V 36.173 4.039 10.61
d e 6.08 6.82 N W
w f G V 37.420 4.039 10.61
d f 4.28 5.08 S E
w g T V 31.903 4.039 10.61
w h1 T H 7.349 28.276 36.173
w h2 T H 7.308 37.420 40.749
w i1 G H 10.610 28.276 36.198
d i1 29.71 30.47 W S
d i1 35.17 35.93 E S
w i2 G H 10.610 37.395 40.653
d i2 37.67 38.43 W S
w j T V 34.250 11.78 15.357
w k T H 11.837 34.20 35.826
d k 34.84 35.60 W N
w l T V 36.655 12.181 15.357
# private rooms S
own 29.012 .221 29.806 1.824 E
t 28.885 1.448 270
v 29.938 1.543 100
v 29.933 .942 80
l 29.44 .61
low 31.150 .221 31.554 2.622 E
own 32.486 .223 33.281 1.824 E
t 32.655 1.455 270 32.35 1.455          # drawn half inside column 20
v 33.392 1.538 100
v 33.390 .937 80
l 32.91 .60
own 35.758 .221 36.551 1.824 W
t 36.663 1.452 90
v 35.567 1.555 260
v 35.565 .955 280
l 36.14 .58
low 37.590 .221 37.993 2.622 E
own 38.869 .223 39.657 1.820 E
t 38.741 1.456 270
v 39.672 1.543 100
v 39.668 .940 80
l 39.30 .60
# two rooms with four desks each
bench 28.275 4.064 28.947 5.669 W
bench 28.275 5.669 28.947 7.299 W
bench 28.275 7.399 28.947 8.981 W
bench 28.275 8.981 28.947 10.589 W
bench 31.082 4.064 31.872 5.669 E
bench 31.082 5.669 31.872 7.299 E
bench 31.082 7.399 31.872 8.981 E
bench 31.082 8.981 31.872 10.589 E
t 29.108 4.937 90
t 29.107 6.521 90
t 29.107 8.126 90
t 29.108 9.723 90
t 30.922 4.938 270
t 30.922 6.521 270
t 30.922 8.126 270
t 30.922 9.723 270
l 28.53 5.30
l 28.53 6.89
l 28.55 7.74
l 28.55 9.34
l 31.49 5.33
l 31.49 6.92
l 31.50 7.77
l 31.50 9.37
# room with three desks
bench 31.953 4.064 32.743 5.669 W
bench 31.953 5.669 32.743 7.233 W
t 32.895 4.937 90
t 32.895 6.520 90
l 32.32 5.30
l 32.32 6.88
bench 35.369 4.064 36.147 5.669 E
t 35.209 4.937 270
l 35.78 5.33
panel 31.955 7.236 36.147 7.299 S        # thin strip along the N wall of this room
# private rooms E
own 39.055 5.098 40.655 5.872 S
t 39.610 5.948 180
v 39.325 4.952 350
v 39.915 4.950 10
l 40.30 5.47
return 40.249 5.872 40.655 6.867 W
low 39.055 6.867 40.655 7.255 S
own 39.055 8.756 40.653 9.528 N
t 39.610 8.657 0
v 39.340 9.668 190
v 39.932 9.668 170
l 40.27 9.16
return 40.249 7.757 40.655 8.756 W
low 39.055 7.352 40.655 7.759 N
# meeting room
meeting 32.549 8.565 35.331 9.651 N
m 33.115 9.645 180
m 33.712 9.647 180
m 34.307 9.647 180
m 34.900 9.647 180
m 33.100 8.555 0
m 33.693 8.555 0
m 34.290 8.555 0
m 34.885 8.555 0
m 32.595 9.110 270
m 35.312 9.090 90
return 31.953 7.399 36.148 7.653 N       # pale strip along the S wall
# entrance: waiting area, reception, archive, kitchen
low 28.275 10.635 28.763 15.377 E
a 29.188 14.623 261.2
a 29.178 12.947 279.4
o 29.165 13.767 .68
reception 31.554 11.886 32.469 15.367 W
t 32.665 14.396 90
t 32.665 13.176 90
tall 33.760 11.785 34.197 15.367 W
shelf 34.293 11.884 34.620 15.367 E
tall 35.821 12.181 36.610 15.367 W
r 37.839 13.943 1.28
kitchen 40.064 10.635 40.653 15.357 W 40.35 13.83
z private 28.6 2.3
z private 34.0 2.3
z private 37.2 2.3
z private 38.4 2.3
z open 30.0 6.0
z open 30.0 9.0
z open 34.2 6.0
z meeting 35.8 8.0
z private 38.4 6.3
z private 38.4 8.2
z storage 35.2 14.0
z open 30.0 11.3
z lounge 28.2 12.1 30.2 15.4
z reception 31.2 11.4 34.25 15.4
z meeting 36.7 12.5 39.3 15.4
z kitchen 39.3 10.6 40.7 15.4
"""
OFFICES["11"] = """
w a1 G H 5.640 17.35 19.665
d a1 18.67 19.46 E S
w a2 G H 5.643 20.975 28.126
d a2 21.20 21.97 W S
d a2 25.47 26.24 E S
w b T V 19.640 2.425 5.03
w b2 G V 19.640 5.03 5.64
w c T V 21.000 2.425 5.03
w c2 G V 21.000 5.03 5.643
w e T V 23.900 2.35 5.02
w e2 G V 23.900 5.02 5.643
w f G H 11.777 23.85 26.475
d f 24.69 25.46 W N
w g T V 22.205 7.155 10.492
w h T H 7.205 22.155 23.845
d h 22.605 23.375 E N
w i T V 23.795 7.155 9.706
# entrance
a 18.450 7.642 268
a 18.450 6.760 273
o 17.872 6.105 .68
reception 20.003 8.474 20.714 10.483 W
t 20.842 9.742 90
tall 21.712 7.152 22.161 10.483 W
# private rooms S
own 17.345 3.779 18.948 4.570 N
t 18.379 3.698 0
v 18.068 4.710 190
v 18.670 4.708 170
l 17.69 4.19
return 17.345 2.785 17.747 3.780 E
low 17.345 2.425 18.948 2.785 N
own 22.276 3.779 23.852 4.570 N
t 22.826 3.698 0
v 22.553 4.713 190
v 23.137 4.708 170
l 23.47 4.20
return 23.459 2.785 23.852 3.780 W
low 22.258 2.425 23.852 2.785 N
# open room SE
bench 23.948 .233 24.725 1.825 W
bench 23.944 1.825 24.724 3.434 W
bench 23.943 3.434 24.725 5.019 W
bench 27.359 .223 28.139 1.825 E
bench 27.359 1.825 28.139 3.434 E
bench 27.359 3.434 28.139 5.019 E
t 24.866 4.653 90
t 24.866 3.058 90
t 24.866 1.455 90
t 27.218 4.653 270
t 27.218 3.058 270
t 27.218 1.455 270
l 24.32 3.78
l 24.33 2.18
l 24.33 .58
l 27.78 3.81
l 27.78 2.21
l 27.78 .61
# open space E
bench 26.527 5.668 28.139 6.441 S
bench 26.527 7.966 28.139 8.773 N
bench 26.527 8.773 28.139 9.569 S
bench 26.527 11.008 28.139 11.786 N
t 26.985 6.583 180
t 26.985 7.836 0
t 26.985 9.695 180
t 26.985 10.866 0
l 27.78 6.05
l 27.75 8.40
l 27.78 9.15
l 27.75 11.43
tall 23.843 7.152 24.456 11.752 E       # column foot A-stub-SE stands 4 cm into its back
# kitchen with round table
kitchen 23.847 11.802 24.456 15.377 E 24.155 13.34
r 26.281 14.063 1.28
z private 19.2 5.2
z private 21.6 4.0
z open 26.0 3.0
z storage 23.0 9.0
z kitchen 25.2 12.3
z open 25.4 9.0
z reception 19.5 7.6 22.2 10.5
z lounge 17.2 5.66 19.3 8.2
"""
OFFICES["12"] = """
w a G H 2.781 8.249 15.225
d a 11.16 11.93 W S
w b G V 10.952 2.781 10.492
d b 2.97 3.75 S W
d b 6.71 7.48 S W
w c T H 6.357 8.249 10.25
w c2 G H 6.357 10.25 10.952
w e G V 12.140 2.781 6.322
d e 2.97 3.75 S E
w f T H 6.272 12.115 15.225
# open row S
tall 7.015 .220 7.549 2.761 E
bench 8.660 .220 9.446 1.825 E
bench 9.446 .220 10.229 1.825 W
t 8.544 1.220 270
t 10.345 1.220 90
l 9.08 .60
l 9.82 .58
bench 12.219 .220 13.002 1.825 E
bench 13.002 .220 13.789 1.825 W
t 12.103 1.220 270
t 13.905 1.220 90
l 12.64 .61
l 13.39 .57
low 14.602 .220 15.148 2.602 W
# private rooms
own 8.235 4.124 9.842 4.917 S
t 9.283 4.998 180
v 8.960 3.995 350
v 9.562 3.993 10
l 8.62 4.50
return 8.235 4.917 8.660 5.910 E
low 8.235 5.910 9.842 6.302 S
own 13.642 4.126 15.235 4.917 S
t 14.201 4.998 180
v 13.905 3.995 350
v 14.507 3.993 10
l 14.89 4.51
return 14.824 4.917 15.235 5.910 W
low 13.642 5.910 15.245 6.220 S
# meeting room
r 9.600 8.252 1.28 9.621 8.284
# entrance
a 12.655 9.930 270
a 14.258 9.948 90
o 13.457 9.905 .68
reception 12.993 7.396 14.717 8.107 N
t 13.582 7.356 0
tall 12.180 6.315 15.245 6.746 N
z open 11.4 1.5
z private 10.6 5.5
z meeting 9.0 9.8
z private 12.8 5.6
z open 11.5 6.0
z reception 12.1 6.3 15.25 8.75
z lounge 12.0 8.75 14.75 10.55
"""

NOTES_LEVEL = [
    "door B-d-shelter-S: page 18 (like 19, 20, 21) hangs it on the west jamb, common.json on the east one: corrected here",
    "wall C-corr-N: page 18 (like 20) runs it on in front of column B-col-W up to the cupboards; common.json leaves a niche of 0.35 x 0.11 m there: closed here (drawn end at x 40.69, "
    "wall taken to the column face at 40.741)",
    "dashed double lines across the corridor at core A (x 8.10-8.40, y 15.30-17.50 and x 15.10-17.35, y 10.48-10.74) are beams or lintels above; no height is given, they are not modelled",
    "thin double line across the north end of the assigned balcony, (30.46, 37.76) to (32.44, 38.53): a railing on pages 17-21, replaced by the screen wall of page 22 like in common.json "
    "(data/gaps/plans.json, North wall beside the assigned balcony)",
]
NOTES = {
    "desks": "page 18 has one symbol for all desks. The 40 desks of private offices (keyword own in L02_data.py) are desk_bench too: the drawers of desk_exec, always at the user's right, "
             "and its front panel would push the drawn chairs away by 5-24 cm in every one of them (L02_check.py --desks). For desk_exec change own to exec, build with --raw, settle, build",
    "layout_keys": "keys beyond the contract in data/layouts/L02.json: s = uniform scale of the model (tall storage, seven chairs), drawn = box on the page where the piece stands or measures more than 1 cm differently, "
                   "around = column that stands in the piece as drawn, run = units of one strip, sink = drawn centre of the sink unit, dia = drawn diameter of a round table, note",
}


def _g(item, missing, assumed, confidence):
    GAPS.append({"item": item, "what_is_missing": missing, "what_we_assumed": assumed, "confidence": confidence})


GAPS = []
_g("Floor 2, heights of doors, partitions and cabinets", "Page 18 is a plan without a single height",
   "Entrance and solid doors 2.12, glass doors 2.35, partitions up to the ceiling, furniture heights of the catalogue", .6)
_g("Floor 2, material of the partitions", "The page has no legend for wall types",
   "Thin ones (drawn 5 cm) are glass with glass doors, thick ones (10 cm; one of 15 cm in office 16) are plasterboard with solid doors, the same reading as on the other floors", .7)
_g("Floor 2, private desks", "One symbol for all desks; the chairs are drawn tucked under them, just where the executive desk of the catalogue has its drawers and its front panel",
   "desk_bench in all 40 private offices, so that the chairs stand where they are drawn; see notes.desks in data/plan/L02.json", .7)
_g("Floor 2, chairs whose drawn place is taken by the model of the desk or table", "The chairs are drawn half under the tops, the page does not show legs, drawers or trays",
   "Moved to the nearest free place: 1-3 cm for most; more at the receptions of 12 (22 cm), 7 (17 cm), 3, 11, 17 and 18 (5-8 cm), where the drawer units are, for the outer chairs of the long "
   "meeting tables in 10, 15 and 18 (8-11 cm), where the steel frame stands, and for visitor chairs of 2, 7 and 17 (5-7 cm) at the cable tray. Those at the desks by the south facade in 9 and 10 stand as drawn "
   "with scale 0.93. Drawn place in \"drawn\"", .85)
_g("Floor 2, kitchen counters", "Drawn 0.51-0.64 m deep, the catalogue has one depth of 0.65 m",
   "Back on the wall; the front stands 1-10 cm further out than drawn, in office 17 15 cm. Variant with the sink nearest to the drawn one; the exact centre of the drawn sink is in \"sink\"", .8)
_g("Floor 2, reception desks", "Drawn 0.55-0.71 m deep (0.92 m in office 10), the catalogue desk is 0.90 m deep; the open ends of the one in office 2 are not closed on the page",
   "Middle of the desk on the middle of the drawn box, 10-18 cm over on both sides; the one in office 17 stands 10 cm further from the core wall. Lengths as drawn", .7)
_g("Floor 2, strips along walls and beside desks", "Only outlines are drawn: no doors, heights or shelves",
   "Beside desks and under windows desk_return in the drawn depth or cabinet_low (0.74-0.75 m high); along solid walls, in archives and behind receptions cabinet_tall and shelf_wall, scaled as a whole to "
   "the drawn depth (key s, 0.70-1.26), so 1.47-2.65 m high. Strips deeper than 0.60 m (offices 10, 11, 13, 14, 18) keep the front on the drawn line and leave a gap behind", .55)
_g("Floor 2, columns inside furniture", "The furniture layer ignores the columns: cabinets, desks and the round column in office 13 overlap",
   "Drawn position kept, the column stands in the piece; every such piece names it in \"around\"", .8)
_g("Office 10, private room at column C-col-20, desk chair", "Drawn at (32.35, 1.455), half inside the column; 13 cm are free between column and desk",
   "Pushed under its desk, 0.28 m from the drawn place, with scale 0.93 so that the arms pass below the cable tray", .8)
_g("Office 10, two faint strips along the wall between the team room and the meeting room (y 7.24-7.30 and y 7.40-7.65)", "Single thin lines without any symbol",
   "South side: acoustic panel on the wall; north side: low sideboard 0.25 m deep", .4)
_g("Office 7, wedge-shaped piece between the desk row and the turned desk (x 66.5-67.1, y 4.64-5.20)", "The catalogue has rectangular pieces only",
   "Rectangular return 0.60 x 0.56 m", .8)
_g("Office 18, tapered ends of two strips (x 26.8-27.7, y 34.0-34.3 at the slanted glass wall; x 29.4-30.2, y 37.6-37.9 at the slanted facade)", "The catalogue has rectangular pieces only",
   "Both strips end square, the wedges (up to 0.28 m and 0.40 m) are left out", .8)
_g("Office 5, first of the three turned desks", "Its far corner is drawn under the strip along the wall", "Kept as drawn, the two pieces overlap in that corner", .8)
_g("Round tables with six chairs", "Tops drawn 1.28 m (10, 11, 12, 13, 14) and 1.376 m (5, 9; in 6 the edge is not visible), chairs 0.655 m from the centre",
   "table_round_120 and table_round_150, the drawn diameter is in \"dia\"; chairs 0.675 m from the centre so that the models do not touch", .7)
_g("Office 18, narrow top 2.01 x 0.40 m with three chairs at the window of the kitchen room", "Neither height nor kind of the seats is given",
   "Table height 0.74 m with meeting chairs; it could be a bar with stools", .5)
_g("Shelters A and B, tables with ten chairs (key common in data/layouts/L02.json)", "The page does not show the legs of the tables",
   "Places of the shared shell kept; the seats of the eight outer chairs overlap the steel frame of table_meeting by 4.6 cm. Floors 3 and 5 have the same tables", .7)
_g("Fire hose cabinets in offices 5 and 11", "Crossed boxes at the wall, drawn over the kitchen counter", "Cabinet of the shared shell, hung above the counter top (0.95-1.85 m above the floor)", .5)
_g("Lobby door of stairs B (B-d-stairs2)", "Page 18 draws the wall between the stairs and their lobby without a door", "The assumed door of common.json is kept: the stairs need an exit", .5)
_g("Floor 2, use of the areas inside an office", "The page prints no room names", "Kinds of the zones read from the furniture; limits between open areas are straight lines set by us", .6)
