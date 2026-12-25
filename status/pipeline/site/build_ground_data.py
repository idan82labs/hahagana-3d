"""Places measured by the ground team, local EN metres (frames.b2en / en2b), so that they follow data/frames.json.
Sources (look only): the city's drone panoramas of 2023, the municipal orthophoto of 2026."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib")); sys.path.insert(0, str(Path(__file__).resolve().parent))
import frames
import survey_ground_place as place
import survey_ground_data as survey


def b(P): return [tuple(round(v, 4) for v in frames.en2b(*p[:2])) for p in P]


# centre lines of the dirt tracks: (points in frame B, gauge); they come from the survey, which moves them into today's frame B
TRACKS = [(place.out([list(p) for p in t[4]]), t[3]) for t in survey.TRACKS]

# walls of data/site/objects.json that hold the ground on one side: the two grounds meet in the middle of the wall (survey_ground_data.py) and keep their heights, the wall itself covers the step.
# side = distance of that border from the measured line (minus: towards the road), bent = the wall follows its line, otherwise it runs straight from end to end, tops = (x from, x to, top of the wall as built by build_near_civic_walls.py): the ground behind stays below it
RETAINING = {"w_fire_ne": dict(side=-.125, tops=[(6.4, 12.7, 1.55), (12.7, 17.0, 2.05), (17.0, 24.5, 2.1), (24.5, 32.2, 2.6), (32.2, 38.8, 3.15)]),
             "f_station_ne": dict(side=-.05, bent=True, tops=[])}

# ------------------------------------------------------------------------------------------------ asphalt
# (type, polygon) cut into the mesh.  old = light worn asphalt beyond the step in the road towards the northeast, new = repair round the gully grates (assumed)
PATCHES = [("old", [(59.9, 44.5), (61.2, 39.05), (66.0, 40.95), (68.3, 35.0), (80, 30), (92, 27), (92, 47), (70, 49)]),
           ("new", [(-11.0, 27.85), (-11.0, 25.12), (-9.85, 25.15), (-9.83, 27.83)]), ("new", [(36.05, -3.81), (37.31, -6.19), (38.32, -5.62), (37.1, -3.28)]),
           ("new", [(71.75, 36.73), (73.99, 38.07), (73.37, 39.04), (71.17, 37.74)])]
# soft fields: (kind, line, full effect up to, no effect beyond).  mid = greyer and lighter than the dark Bar-Yehuda asphalt, old = as above
TONES = [("mid", [(33, 34), (40, 36), (48, 40), (62, 47)], 4.5, 9), ("mid", [(37, 26), (47, 31), (60, 38)], 4.0, 7.5), ("mid", [(46.5, 22), (46.2, 14), (50, 4), (57, -9), (64, -23), (76, -46)], 1.4, 4.0),
         ("old", [(78, 47), (92, 40), (104, 31), (124, 14), (140, -8), (150, 8)], 11, 16), ("old", [(66, 51.5), (80, 52.5), (92, 49)], 2.5, 6.5), ("mid", [(4, 27), (1, 21)], 1.5, 4.0), ("mid", [(24, 32), (24, 22)], 1.6, 5.0), ("mid", [(-5, 34), (-5.5, 28)], 1.2, 3.2)]
# pale zones of the junction that nobody drives over: (line, full effect up to, no effect beyond, strength)
DUSTY = [([(24.7, 25.2), (25.4, 22.6), (25.4, 20.6), (25.2, 18.8), (26.6, 18.1)], .7, 2.3, 1.0), ([(26.4, 18.4), (29.2, 16.9)], .4, 1.9, .62), ([(6.2, 21.1), (8.6, 21.6), (11.3, 22.9)], .8, 2.4, .85), ([(16.6, 11.6), (18.2, 9.4), (19.4, 7.2)], .6, 2.1, .90),
         ([(20.6, 12.4), (22.6, 14.4), (24.2, 17.2)], .5, 1.5, .55), ([(9.2, 3.2), (11.6, 5.2), (14.6, 6.4)], .6, 2.0, .42), ([(-11.8, 12.1), (-9.4, 12.5), (-6.6, 13.4)], .4, 1.5, .62), ([(28.3, 8.6), (29.2, 5.9)], .4, 1.6, .50), ([(1.6, 26.2), (4.6, 24.6), (7.4, 24.2)], .4, 1.6, .42),
         ([(14.2, 33.2), (17.6, 31.2)], .4, 1.6, .38), ([(29.6, 31.8), (27.4, 33.6)], .4, 1.4, .40)]
# bundles of fine light arcs that turning tyres draw through them: (line, number, spread)
ARCS = [([(24.0, 27.6), (25.1, 24.6), (25.4, 21.4), (24.9, 18.6), (23.8, 16.3), (22.2, 14.0), (20.2, 11.6)], 40, .75), ([(27.8, 22.6), (26.2, 19.4), (24.4, 16.2), (21.9, 12.9), (18.6, 9.8)], 18, .6), ([(12.2, 24.8), (9.2, 21.8), (7.6, 18.4), (7.2, 15.2)], 12, .7),
        ([(20.4, 6.2), (17.6, 9.4), (13.8, 12.2), (9.2, 14.0)], 14, .7), ([(2.4, 5.4), (8.4, 9.6), (15.0, 15.4), (21.6, 22.4)], 10, .8)]
# sealed saw cuts of the detector loops: (line, width)
LOOPS = [([(41.88, 42.53), (44.65, 43.82), (45.53, 41.88), (42.65, 40.82), (41.88, 42.53)], .028), ([(43.18, 39.82), (45.88, 40.94), (46.82, 38.94), (43.94, 37.47), (43.18, 39.82)], .026), ([(42.65, 40.65), (43.25, 39.1), (43.82, 37.47)], .030), ([(43.0, 40.06), (43.42, 38.6), (43.94, 37.47)], .022),
         ([(37.24, 40.41), (38.05, 38.9), (38.88, 37.29), (40.06, 35.47)], .032), ([(35.06, 39.12), (35.8, 37.8), (36.82, 36.29)], .026), ([(33.18, 38.35), (34.35, 36.41), (35.82, 33.94)], .030), ([(31.35, 37.47), (33.1, 38.3), (35.06, 39.12), (37.24, 40.41)], .024),
         ([(28.88, 33.41), (31.71, 35.24), (33.59, 36.29), (36.18, 37.94), (37.94, 39.0)], .034), ([(28.95, 33.28), (31.8, 35.08), (33.7, 36.15), (36.3, 37.78), (37.98, 38.85)], .022), ([(29.94, 32.29), (32.65, 33.71), (35.24, 35.12), (38.88, 37.29)], .036),
         ([(29.65, 36.29), (30.65, 34.76), (31.7, 33.0), (32.59, 31.59)], .026), ([(28.18, 35.12), (29.35, 33.24), (31.0, 30.41)], .040), ([(28.3, 34.7), (29.5, 32.9), (31.12, 30.36)], .026), ([(28.18, 35.18), (29.8, 35.95), (31.35, 36.76)], .024),
         ([(31.94, 31.7), (34.06, 32.76), (37.59, 34.35), (41.47, 36.24), (43.94, 37.47)], .034), ([(35.0, 32.88), (37.7, 34.2), (40.3, 35.59), (43.9, 37.3)], .024), ([(35.1, 32.75), (37.75, 34.02), (40.4, 35.4)], .020)]
# cars drive onto our plot here (mouth of the car-park ramp, position assumed by the plaza team, data/gaps/site_plaza.json): line of the plot edge, how far the asphalt outside rises to meet it
MOUTH, MOUTH_FADE = [(127.539, -3.798), (129.740, -6.483), (129.863, -8.225), (129.084, -9.537)], 3.5
# small leftover areas that are paved: (a point inside, kind, id, flush kerb along its outer side)
REPAVED = [((128.889, -4.218), "asphalt_old", "crossing_carpark", [(128.779, -2.503), (129.416, -3.456), (129.698, -6.425)])]
# spills: (E, N, half length, half width, heading, albedo, strength)
SPILLS = [(70.0, 37.6, 2.1, 1.0, 62, (.42, .40, .37), .75), (14.05, -4.25, .33, .22, 100, (.075, .055, .045), .7), (45.6, 43.4, .35, .2, 60, (.05, .049, .048), .6), (36.3, 38.3, .35, .12, 60, (.055, .05, .046), .6)]

# ------------------------------------------------------------------------------------------------ covers and drains
# round covers: (E, N, radius, kind, half width of the square collar or 0, heading of the collar); kind: shaft = concrete head in soil, iron = grey brown, rust = reddish
COVERS = [(-.5, 4.0, .50, "shaft", 0, 0), (.0, 5.3, .28, "shaft", 0, 0), (-6.20, 17.38, .24, "shaft", 0, 0), (-6.17, 19.56, .28, "rust", 0, 0), (-5.06, 15.28, .25, "shaft", 0, 0), (6.35, -3.35, .22, "shaft", 0, 0), (4.0, -3.94, .24, "shaft", 0, 0),
          (-3.64, 23.76, .33, "iron", .43, 20), (-3.64, 22.64, .28, "iron", .42, 20), (-4.44, 18.61, .27, "iron", .47, 45), (6.69, -13.38, .31, "iron", .39, 0), (13.9, -14.6, .33, "iron", .45, 40), (-13.03, 26.62, .31, "rust", .40, 5), (-12.42, 25.0, .28, "ring", 0, 0),
          (31.71, 29.04, .28, "rust", 0, 0), (41.73, 13.38, .28, "rust", 0, 0), (22.55, 41.95, .27, "iron", 0, 0), (41.93, 17.95, .27, "ring", 0, 0), (49.93, 19.75, .29, "ring", 0, 0), (48.85, 14.85, .30, "ring", 0, 0), (23.8, 49.35, .29, "ring", 0, 0), (73.6, 45.65, .31, "iron", 0, 0),
          (60.1, -25.75, .30, "ring", 0, 0), (23.5, -1.8, .26, "shaft", 0, 0), (38.35, -8.4, .24, "shaft", 0, 0), (48.1, -28.5, .28, "shaft", 0, 0), (42.55, -17.7, .27, "iron", 0, 0),
          (30.2, 40.5, .24, "shaft", 0, 0), (37.3, 32.3, .28, "shaft", 0, 0), (43.07, 22.67, .28, "shaft", 0, 0), (42.9, 23.67, .24, "iron", 0, 0), (39.0, 33.3, .26, "rust", 0, 0), (42.8, 33.8, .27, "rust", 0, 0), (40.5, 34.15, .25, "rust", 0, 0), (36.3, 31.9, .25, "iron", 0, 0)]
# gully grates in the gutter: (E, N, length)
DRAINS = [(-10.55, 27.0, .86), (-10.55, 26.0, .86), (36.85, -4.35, .86), (37.3, -5.2, .86), (72.25, 37.55, .86), (73.0, 38.0, .86)]

# ------------------------------------------------------------------------------------------------ paving
# legs of the T-shaped guide strips behind dropped curbs: (curb, start at the curb, end, width)
GUIDES = [("k_plot", (48.45, 16.55), (49.75, 16.75), .70), ("k_nout", (27.15, 47.35), (26.85, 49.95), .70), ("k_s_by", (10.42, -13.0), (10.42, -14.0), .65), ("k_w_by", (-12.0, 23.05), (-13.75, 23.15), .70)]
# thin raised edge between soil and paving in two islands: (line, width, height above the paving)
EDGES = [([(-6.03, 20.33), (-3.14, 15.74)], .10, .13), ([(7.13, -.70), (7.85, -4.09)], .10, .13)]
# watering lines on bare soil: (island, heading, distance, box e0, n0, e1, n1)
HOSES = [("med_NE", 66, .47, (33, 26, 60, 48)), ("isl_N", 78, .40, (26, 34, 38, 45)), ("isl_E", 70, .45, (37, 16, 49, 30)), ("med_HaShalom", 62, .55, (-30, -20, 8, 12))]
