#!/usr/bin/env python3
"""Writes data/plan/L01.json (floor 1, complete) and data/plan/common.json (shared shell of floors 2-10) from measured numbers.

    python3 status/pipeline/plan/build_shell.py [L01] [common]        # default: both

Sources: page 17 is vector CAD, read exactly (2 mm); pages 18-22 are rasters, lines measured with plantools.snap_line / averaged
intensity profiles (about 1 cm) and the vector dimensions (2 mm).  All numbers are metres in B.  Nothing here reads the scratchpad.
"""
import copy, json, math, sys
from pathlib import Path

import numpy as np
from shapely.geometry import Polygon

sys.path.insert(0, str(Path(__file__).resolve().parent))
import plantools as pt
from shell_core import (B, CUB_D, CUB_W, D, DOORS_A, DOORS_B, FIX_WC, FIX_WC6, FIX_WC_UP, I, L6_DOORS, L6_DOORS_DROP, ROOMS_CORE, SOLIDS_A, SOLIDS_B, STAIR_A, STAIR_A_UP, STAIR_B,
                        STAIR_B6, STAIR_B_UP, SYM_BOX, SYM_STAIRS, SYM_WC, SYM_WC6, SYM_WC_UP, UP_DOORS, UP_SOLIDS, UP_STAIRS_E, UP_STAIRS_E_DOOR, UP_WALLS_NEW, W, WALLS_A, WALLS_B, core6, cup, holes,
                        lift_doors, lifts, rect4, shelter, upper)

LV = pt.F.LEVELS["facade"]                   # facade heights relative to the finished floor
CEIL = pt.F.LEVELS["ceiling"]
R3 = lambda p: [round(float(p[0]), 3), round(float(p[1]), 3)]


# ------------------------------------------------------------------------------------------------------------- geometry
def cross_lines(p, u, q, v):
    """intersection of p + s u and q + k v"""
    d = u[0] * v[1] - u[1] * v[0]
    s = ((q[0] - p[0]) * v[1] - (q[1] - p[1]) * v[0]) / d
    return np.array((p[0] + s * u[0], p[1] + s * u[1]))


def unit(a, b):
    d = np.array(b, float) - np.array(a, float)
    return d / np.linalg.norm(d)


def inset(edges):
    """polygon from [(a, b, depth)] edges (CCW, interior on the left), every edge moved inwards by its own depth"""
    L = []
    for a, b, t in edges:
        u = unit(a, b)
        L.append((np.array(a, float) + np.array((-u[1], u[0])) * t, u))
    return [R3(cross_lines(*L[i - 1], *L[i])) for i in range(len(L))]


def along(a, b, pts):
    """stations of B points along the run a -> b"""
    u = unit(a, b)
    return [round(float((np.array(p) - a) @ u), 3) for p in pts]


# slanted north wall: outer line y = NM x + NQ, corner NO, s runs from the west corner, d inwards (0.40 thick)
NM, NQ = .369326, 27.25596
NU = np.array((1, NM)) / math.hypot(1, NM)
NN = np.array((NU[1], -NU[0]))
NO = np.array((-.2453, 27.1654))
nf = lambda s, d=0.: NO + NU * s + NN * d

# curtain wall cross sections, d = distance inwards from the outer line (page 17, exact)
PROFILE_FIN = {"outer": 0, "glass": [.125, .225], "mullion": {"w": .05, "d": [0, .15]}, "inner": .225,
               "note": "vertical fins 50 mm wide stand 0-150 mm in front of the glass; glazing units 125-225 mm behind the outer line"}
PROFILE_FLAT = {"outer": 0, "glass": [0, .10], "mullion": {"w": .05, "d": [.075, .225]}, "inner": .225,
                "note": "glass flush at the outer line, mullions 50 x 150 mm on the room side"}
PROFILE_N = {"outer": 0, "wall": [0, .40], "glass": [.125, .275], "inner": .40,
             "note": "solid wall 0.40; window frame 125-275 mm behind the outer line, 50 mm frame legs, thin guard line at 50 mm"}


def gdoor(id, hinge, tip, open_to, r, **k):
    """glazed facade door; tip = closed position of the leaf's free edge"""
    c = [(hinge[0] + tip[0]) / 2, (hinge[1] + tip[1]) / 2]
    return dict(id=id, kind="glass", wall=None, c=R3(c), w=round(r, 3), h=2.35, hinge=R3(hinge), open_to=R3(open_to), **k)


def fixtures(extra=()):
    return [dict(q) for q in FIX_WC] + list(extra)


# printed lobby / corridor areas contain the service cupboards that open to them
CUPS_A = [f"A-util-{i}" for i in range(1, 9)] + [f"A-cupN-{i}" for i in (1, 2, 3, 4)] + [f"A-cupS-{i}" for i in (1, 2, 3, 4, 5)] + ["A-shaftS-1"]
CUPS_B = [f"B-cup-{i}" for i in range(1, 9)]


def core_rooms(P, names=ROOMS_CORE, skip=()):
    return [pt.room_entry(P, i, k, n, s) for i, k, n, s in names if i not in skip]


# ================================================================================================================= L01
def build_L01():
    sw, ne = 2.200, 24.401                   # recessed glazing lines (outer face)
    SEa, SEb = np.array((67.862, sw)), np.array((58.841, ne))       # recessed SE line, theoretical corners
    ue = unit(SEa, SEb)
    wx = 30.501                              # wing glazing, outer face
    n_end = nf(32.70), nf(32.70, .40)        # east end of the last pier
    yi = NM * wx + NQ - .40 / NU[0]          # inner line of the north wall at x = wx
    outline = [[0, 0], [15.151, 0], [15.151, -.225], [15.551, -.225], [15.551, sw], R3(SEa), R3(SEb), [wx, ne], [wx, round(yi, 3)], R3(n_end[1]), R3(n_end[0]),
               R3(nf(0)), R3(nf(0, .40)), [0, round(NQ - .40 / NU[0], 3)]]
    inner = inset([((0, 0), (15, 0), .225), ((15.375, 0), (15.375, 2), 0), ((15.4, sw), (67, sw), .225), (SEa, SEb, .225), ((58, ne), (31, ne), .225),
                   ((wx, ne), (wx, 38), .225), (nf(32), nf(0), .40), ((0, 27), (0, 0), .225)])
    terrace = [[60.087, 27.655], [71.405, -.225], [23.75, -.225], [23.75, sw], R3(SEa), R3(SEb), [wx, ne], [wx, round(NM * wx + NQ, 3)], [32.556, 39.280], [32.556, 27.655]][::-1]
    P = {
        "schema": "status-plan/1", "level": "L01", "applies_to": ["L01"],
        "source": {"page": 17, "kind": "vector CAD, exact to 2 mm"},
        "outline": outline, "inner": inner,
        "slab": {"outer": [[0, 0], [15.151, 0], [15.151, -.225], [71.405, -.225], [60.087, 27.655], [32.580, 27.655], [32.580, round(NM * 32.58 + NQ, 3)], R3(nf(0)), R3(nf(0, .4)), outline[-1]],
                 "holes": holes()},
        "walls": [], "solids": [], "doors": [], "facade": [], "stairs": [STAIR_A, STAIR_B], "elevators": lifts(), "rooms": [], "fixtures": fixtures(), "symbols": SYM_WC + shelter("L01")[1],
    }
    w = P["walls"]
    w += copy.deepcopy(WALLS_A + WALLS_B + CUB_W)
    w += [
        # corridor to the small core, 0.15 light walls
        W("L01-corr-S", "demising", 23.550, 15.409, 40.903, 15.559), W("L01-corr-S2", "demising", 23.550, 15.409, 24.600, 15.679),
        W("L01-corr-N", "demising", 23.650, 17.708, 40.391, 17.859), W("L01-corr-N2", "demising", 23.650, 17.588, 24.880, 17.862),
        W("L01-corr-E", "demising", 51.779, 15.559, 51.929, 17.789), W("L01-corr-NE", "demising", 48.601, 17.639, 51.929, 17.789),
        # west lobby (4 m2)
        W("L01-lobW-W", "demising", 6.700, 15.112, 6.800, 17.712), W("L01-lobW-S", "demising", 6.700, 15.112, 8.100, 15.212), W("L01-lobW-N", "demising", 6.700, 17.612, 8.100, 17.712),
        # north lobby (5 m2) and its two cupboards, party wall of the two office areas
        W("L01-lobN-W", "demising", 15.001, 26.363, 15.101, 28.553), W("L01-lobN-E", "demising", 17.901, 26.363, 18.001, 28.053),
        W("L01-lobN-cup", "partition", 15.001, 27.953, 18.001, 28.053), W("L01-lobN-N", "demising", 15.001, 28.453, 16.901, 28.553),
        W("L01-lobN-cupdiv", "partition", 15.801, 27.953, 15.901, 28.553), W("L01-party", "demising", 16.801, 27.953, 16.901, 33.070),
        # south lobby (35 m2) to the shared balcony
        W("L01-lobS-W", "demising", 8.350, 8.206, 8.500, 10.742), W("L01-lobS-S", "demising", 8.350, 8.206, 15.375, 8.356), W("L01-lobS-SW", "demising", 15.225, 2.275, 15.375, 8.356),
        W("L01-lobS-SE", "demising", 17.200, 2.375, 17.350, 6.992), W("L01-lobS-step", "demising", 17.200, 6.842, 17.991, 6.992), W("L01-lobS-E", "demising", 17.841, 6.842, 17.991, 10.742),
        # outside
        W("L01-terrace-wall", "ext_solid", 30.501, 26.894, 32.580, 27.137),
    ] + north_walls("L01")
    ce, cn = (71.172, -.145), (59.887, 27.630)
    w += [par("L01-rail-bal", (15.690, -.145), (23.550, -.145)), par("L01-rail-SW", (23.950, -.145), ce), par("L01-rail-SE", ce, cn), par("L01-rail-NE", cn, (32.531, 27.630)),
          par("L01-rail-wing", (32.531, 27.630), (32.531, 38.844))]
    w += [par(f"L01-fin-{i + 1}", (x, -.120), (x, .836), note="screen across the terrace edge") for i, x in enumerate((32.149, 40.549, 48.949, 57.351, 65.751))]
    w += [par("L01-fin-SE", (64.220, 11.164), (66.220, 11.977), note="screen across the terrace")]
    P["solids"] = copy.deepcopy(SOLIDS_A + SOLIDS_B) + [
        B("L01-pier-bal-W", "pier", 15.151, -.225, 15.551, 2.275), B("L01-pier-bal-E", "pier", 23.550, -.228, 23.950, 2.372),
        dict(id="L01-slotframe", kind="pier", clad=True, poly=[[15.080, -.351], [15.691, -.351], [15.691, 2.200], [15.621, 2.200], [15.621, -.281], [15.150, -.281], [15.150, 0], [15.080, 0]],
             note="metal frame of the balcony slot, 70 mm thick, wraps the pier"),
        dict(id="L01-col-round", kind="column", c=[1.222, 1.336], r=.35),
        B("L01-col-01", "column", .572, 26.494, 1.872, 26.894), B("L01-col-02", "column", 26.475, 11.781, 28.175, 12.181), B("L01-col-03", "column", 35.826, 11.781, 37.526, 12.181),
        B("L01-col-04", "column", 26.475, 17.859, 28.175, 18.271), B("L01-col-05", "column", 35.826, 17.859, 37.526, 18.271), B("L01-col-06", "column", 26.475, 32.294, 28.175, 32.694),
        B("L01-col-07", "column", 57.051, 10.237, 57.651, 11.237), B("L01-col-08", "column", 57.048, 17.686, 57.648, 18.686), B("L01-col-09", "column", 65.551, 9.936, 65.951, 11.236),
        B("L01-col-10", "column", 65.551, .836, 65.951, 2.136), B("L01-col-11", "column", 61.148, 17.336, 61.548, 18.636), B("L01-col-12", "column", 40.501, 25.936, 40.901, 27.236),
        B("L01-col-13", "column", 48.697, 25.936, 49.097, 27.236), B("L01-col-14", "column", 57.148, 25.936, 57.548, 27.236), B("L01-duct-07", "column", 57.225, 9.807, 57.475, 9.937),
    ]
    for s in P["solids"]:
        if s["id"] == "B-col-E":
            s["poly"][2][1] = s["poly"][3][1] = 17.789
    seen = {18: "; visible at exactly this place in the rear render", **dict.fromkeys((20, 21, 22, 23), "; seen in the panorama picture, and the terrace screen of page 17 ends at its front face")}
    P["solids"] += [B(f"L01-col-{n}", "column", *COLUMNS[f"C-col-{n}"][0], drawn=False, note="not on page 17, drawn on pages 18-21 (size of floors 2-3)" + seen.get(n, "")) for n in range(15, 24)]
    dn = -1
    P["doors"] = copy.deepcopy(DOORS_A + DOORS_B + CUB_D) + lift_doors() + [
        cup("L01-d-Bcup-1", "B-cup-front", 40.991, 41.991, 17.639, dn, yc=17.689), cup("L01-d-Bcup-6", "B-cup-front", 44.791, 45.391, 17.639, dn, yc=17.689),
        cup("L01-d-Bcup-7", "B-cup-front", 45.491, 46.191, 17.639, dn, yc=17.689), cup("L01-d-Bcup-8a", "B-cup-front", 46.391, 47.391, 17.639, dn, yc=17.689),
        cup("L01-d-Bcup-8b", "B-cup-front", 47.391, 48.391, 17.639, dn, yc=17.689),
        D("L01-d-corr-S1", "single", "L01-corr-S", (30.895, 15.484), 1.10, (30.380, 15.409), (30.380, 14.379)), D("L01-d-corr-S2", "single", "L01-corr-S", (38.651, 15.484), 1.10, (39.165, 15.409), (39.165, 14.379)),
        D("L01-d-corr-N", "single", "L01-corr-N", (34.951, 17.784), 1.10, (35.465, 17.707), (35.465, 16.678)), D("L01-d-corr-E", "single", "L01-corr-E", (51.854, 16.785), 1.092, (51.921, 17.304), (52.941, 17.259)),
        D("L01-d-corr-NE", "double", "L01-corr-NE", (50.501, 17.714), 1.60, (49.727, 17.816), (49.751, 18.489), (51.272, 17.818), (51.251, 18.689)),
        D("L01-d-lobW-S", "single", "L01-lobW-S", (7.450, 15.162), 1.10, (7.965, 15.112), (7.965, 14.082)), D("L01-d-lobW-N", "single", "L01-lobW-N", (7.450, 17.662), 1.10, (7.965, 17.713), (7.965, 18.743)),
        D("L01-d-lobN-W", "single", "L01-lobN-W", (15.051, 27.353), 1.10, (15.000, 26.838), (13.971, 26.838)), D("L01-d-lobN-E", "single", "L01-lobN-E", (17.951, 27.353), 1.10, (18.001, 26.838), (19.031, 26.838)),
        cup("L01-d-lobN-cup", "L01-lobN-cup", 15.951, 16.751, 27.953, dn, yc=28.003),
        D("L01-d-lobS-W", "single", "L01-lobS-W", (8.425, 9.006), 1.10, (8.350, 9.521), (7.320, 9.521)), D("L01-d-lobS-E", "single", "L01-lobS-E", (17.916, 8.742), 1.10, (17.991, 9.257), (19.021, 9.257)),
    ]
    # facade runs, a -> b counter-clockwise, stations = mullion centres
    mx = [.100 + 1.36 * i for i in range(11)] + [15.060]
    smain = [23.975] + [25.475 + 1.36 * i for i in range(31)] + [67.640]
    septs = [(67.191, 3.453), (66.679, 4.713), (66.167, 5.973), (65.655, 7.233), (65.143, 8.493), (64.631, 9.753), (64.119, 11.013), (63.607, 12.273), (63.095, 13.533), (62.583, 14.793),
             (62.071, 16.053), (61.559, 17.313), (61.034, 18.606), (60.767, 19.263), (60.255, 20.523), (59.743, 21.783), (59.231, 23.043)]
    ysw, yne = sw + .024, ne - .126
    n = lambda p, d: R3(np.array(p) + np.array((ue[1], -ue[0])) * d)
    P["facade"] = [
        dict(id="SW_tower", kind="curtain", side="SW", a=[0, 0], b=[15.151, 0], stations=mx, posts=[[15.100, 15.151]], windows=[], doors=[], depth=.225, profile=PROFILE_FIN),
        dict(id="SW_lobby", kind="recessed", side="SW", a=[15.621, sw], b=[17.241, sw], stations=[.0945, 1.595], windows=[], depth=.15, profile=PROFILE_FIN,
             doors=[gdoor("L01-f-lobby", (15.741, ysw), (17.191, ysw), (15.741, .774), 1.45)]),
        dict(id="SW_slot", kind="recessed", side="SW", a=[17.241, sw], b=[23.550, sw], stations=[round(x - 17.241, 3) for x in (18.576, 19.936, 21.296, 22.656, 23.525)], windows=[], doors=[], depth=.225, profile=PROFILE_FIN),
        dict(id="SW_main", kind="recessed", side="SW", a=[23.950, sw], b=R3(SEa), stations=[round(x - 23.950, 3) for x in smain], windows=[], depth=.225, profile=PROFILE_FIN,
             doors=[gdoor("L01-f-SW-1", (24.000, ysw), (25.450, ysw), (24.000, .774), 1.45)] + [gdoor(f"L01-f-SW-{i + 2}", (x, ysw), (x - 1.31, ysw), (x, .914), 1.31) for i, x in enumerate((39.050, 47.210, 55.370, 63.530))]),
        dict(id="SE", kind="recessed", side="SE", a=R3(SEa), b=R3(SEb), stations=along(SEa, SEb, septs), windows=[], depth=.225, profile=PROFILE_FLAT, blocked=[along(SEa, SEb, [(61.62, 17.336)])[0], along(SEa, SEb, [(61.11, 18.636)])[0]],
             doors=[gdoor("L01-f-SE-1", (65.712, 7.229), (66.206, 6.016), (66.925, 7.722), 1.31), gdoor("L01-f-SE-2", (60.293, 20.565), (59.803, 21.780), (61.506, 21.058), 1.31)]),
        dict(id="NE_main", kind="recessed", side="NE", a=R3(SEb), b=[wx, ne], stations=sorted(round(SEb[0] - x, 3) for x in [30.375] + [31.484 + 1.36 * i for i in range(20)] + [58.685]), windows=[], depth=.225, profile=PROFILE_FIN,
             doors=[gdoor(f"L01-f-NE-{i + 1}", (x, yne), (x - 1.31, yne), (x, yne - 1.31), 1.31, note="opens into the office") for i, x in enumerate((53.219, 45.059, 36.899))]),
        dict(id="NE_wing", kind="recessed", side="SE", a=[wx, ne], b=[wx, round(yi, 3)], stations=[round(y - ne, 3) for y in [24.464 + 1.36 * i for i in range(10)] + [38.014]], windows=[], depth=.225, profile=PROFILE_FLAT,
             doors=[gdoor("L01-f-wing", (30.402, 29.878), (30.402, 28.569), (31.711, 29.879), 1.31)]),
        *north_runs("L01")[::-1],
        dict(id="NW", kind="curtain", side="NW", a=[0, outline[-1][1]], b=[0, 0], stations=[round(outline[-1][1] - y, 3) for y in ([outline[-1][1]] + [1.042 + 1.36 * i for i in range(18, -1, -1)] + [.175])], windows=[], doors=[], depth=.225, profile=PROFILE_FIN),
    ]
    add_piers(P["facade"])
    P["fixtures"] += [I("kitchen_counter", 13.800, 10.167, 180, wd=[2.10, .65], v=2, sink=[14.350, 10.129], room="L01-lobby-S")]
    P["symbols"] += [dict(name="balustrade_corner", poly=[[71.134, -.120], [71.209, -.170], [59.904, 27.655], [59.870, 27.605]], note="outer and inner glass line of the SE balustrade")]
    # rooms.  Closures between rooms that are open to each other follow the CAD's own area polygons
    cuts = [((23.750, 15.2), (23.750, 17.9)), ((15.0, 10.617), (17.6, 10.617)), ((8.250, 15.0), (8.250, 17.8)), ((21.40, 17.862), (22.80, 17.862))]
    lob = "מבואה"
    add = lambda *a, **k: P["rooms"].append(pt.room_entry(P, *a, **k))
    add("L01-01", "office", "משרד 1", (45, 8), 1276, cuts, label=[23.92, 30.6], area_with=["L01-02"], note="dark blue area; the printed 1276 m2 is the sum of both blue areas (L01-01 + L01-02)")
    add("L01-02", "office", "משרד 2", (5, 20), None, cuts, label=[4, 12], unlabelled=True, note="light blue area without a label of its own; contained in the printed 1276 m2 of office 1")
    add("L01-lobby", "lobby", lob, (16.3, 16.5), 103, cuts, area_with=["L01-lift-lobby", "A-util"] + CUPS_A)
    add("L01-lift-lobby", "lobby", "לובי מעליות", (16.5, 22), None, cuts)
    add("L01-corridor", "corridor", lob, (33, 16.6), 73, cuts, area_with=CUPS_B)
    add("L01-lobby-S", "lobby", lob, (16.3, 6), 35, cuts)
    add("L01-lobby-N", "lobby", lob, (16.5, 27.2), 5, cuts)
    add("L01-lobby-W", "lobby", lob, (7.4, 16.4), 4, cuts)
    add("L01-stair-lobby", "lobby", lob, (22.1, 18.8), None, cuts)
    P["rooms"] += core_rooms(P)
    add("L01-lobN-cup1", "utility", "ארון שירות", (15.4, 28.25)); add("L01-lobN-cup2", "utility", "ארון שירות", (16.3, 28.25))
    pr = {"A-shelter": 31, "B-shelter": 24, "A-wcm": 23, "A-wcf": 21}
    for r in P["rooms"]:
        r["area_printed"] = pr.get(r["id"], r["area_printed"])
        if r["id"] == "A-wcm":
            r["area_with"] = ["A-wca"]
    bal = [[15.551, -.225], [23.750, -.225], [23.750, sw], [15.551, sw]]
    for i, k, nm, pol, a in (("L01-balcony", "balcony_shared", "מרפסת", bal, 20), ("L01-terrace", "terrace", "מרפסת משוייכת", terrace, 293)):
        P["rooms"].append(dict(id=i, kind=k, name_he=nm, area_printed=a, poly=pt.round_poly(Polygon(pol)), area_poly=round(Polygon(pol).area, 2), area_gross=round(Polygon(pol).area, 2)))
    P["rooms"][-1]["office"] = "L01-01"
    G = pt.gross_areas(P)
    for r in P["rooms"]:
        r.setdefault("area_gross", G[r["id"]])
    P["area_note"] = "printed 1276 m2 = office areas 1 + 2: %.0f + %.0f m2 gross" % (G["L01-01"], G["L01-02"])
    P["dims"] = []
    P["fixtures"], P["symbols"] = uids(copy.deepcopy(P["fixtures"])), uids(copy.deepcopy(P["symbols"]))
    P["notes"] = NOTES_L01
    pt.save_plan(pt.DATA / "plan/L01.json", P)
    return P


# ============================================================================================================= floors 2-10
# free-standing columns: size on floors 2-3 | on floors 4 and up (they get smaller); x0, y0, x1, y1
# the plans leave gaps of 13 mm between the corridor wall and columns 04, 05 (floor 1: 32 mm at B-col-E): closed, they touch here
COLUMNS = {
    "C-col-01": ((.572, 26.494, 1.872, 26.894), (.572, 26.494, 1.472, 26.894)), "C-col-02": ((26.475, 11.781, 28.175, 12.181), (26.675, 11.781, 27.975, 12.181)),
    "C-col-03": ((35.826, 11.781, 37.526, 12.181), (36.026, 11.781, 37.326, 12.181)), "C-col-04": ((26.475, 17.858, 28.175, 18.271), (26.675, 17.858, 27.975, 18.271)),
    "C-col-05": ((35.826, 17.858, 37.526, 18.271), (36.026, 17.858, 37.326, 18.271)), "C-col-06": ((26.475, 32.294, 28.175, 32.694), (26.675, 32.294, 27.975, 32.694)),
    "C-col-07": ((57.051, 10.237, 57.651, 11.237), (57.148, 10.237, 57.548, 11.537)), "C-col-08": ((57.048, 17.686, 57.648, 18.686), (57.048, 17.836, 57.648, 18.636)),
    "C-col-09": ((65.551, 9.936, 65.951, 11.236), (65.551, 10.336, 65.951, 11.236)), "C-col-10": ((65.551, .836, 65.951, 2.136), (65.551, .836, 65.951, 1.736)),
    "C-col-11": ((61.148, 17.336, 61.548, 18.636), (61.148, 17.736, 61.548, 18.636)), "C-col-12": ((40.501, 25.936, 40.901, 27.236), (40.501, 26.336, 40.901, 27.236)),
    "C-col-13": ((48.697, 25.936, 49.097, 27.236), (48.697, 26.336, 49.097, 27.236)), "C-col-14": ((57.148, 25.936, 57.548, 27.236), (57.148, 26.336, 57.548, 27.236)),
    "C-col-15": ((.572, 17.873, 1.872, 18.271), (.572, 17.873, 1.472, 18.271)), "C-col-16": ((.572, 9.472, 1.872, 9.872), (.572, 9.472, 1.472, 9.872)),
    "C-col-17": ((26.475, 26.494, 28.175, 26.894), (26.675, 26.494, 27.975, 26.894)), "C-col-18": ((36.100, 26.494, 37.400, 26.894), (36.300, 26.494, 37.200, 26.894)),
    "C-col-19": ((6.749, .836, 7.149, 2.136), (6.749, .836, 7.149, 1.736)), "C-col-20": ((31.949, .836, 32.349, 2.136), (31.949, .836, 32.349, 1.736)),
    "C-col-21": ((40.349, .836, 40.749, 2.136), (40.349, .836, 40.749, 1.736)), "C-col-22": ((48.749, .836, 49.149, 2.136), (48.749, .836, 49.149, 1.736)),
    "C-col-23": ((57.149, .836, 57.549, 2.136), (57.149, .836, 57.549, 1.736)),
}
CORE_COLUMNS = {"C-core-k1": ((8.100, 9.706, 8.500, 10.706),) * 2, "C-core-k2": ((14.851, 9.706, 15.251, 11.406), (14.851, 9.706, 15.251, 11.006))}
COL_LEVEL = {"L03": {"C-col-09": (65.551, 10.136, 65.951, 11.036), "C-col-10": (65.551, 1.036, 65.951, 1.936)}}
COL_LEVEL["L04"] = COL_LEVEL["L03"]


def columns(level="L02", **k):
    i = 0 if level in ("L02", "L03") else 1
    r = {n: v[i] for n, v in {**COLUMNS, **CORE_COLUMNS}.items()} | COL_LEVEL.get(level, {})
    return [B(n, "core" if "core" in n else "column", *v, **k) for n, v in r.items()] + [dict(id="C-col-round", kind="column", c=[1.222, 1.336], r=.35, **k)]


# the slanted north wall goes on past the wing as a free-standing screen (page 22 and both rear renders)
S_END, S_BLADE = 32.70, 37.10
OPEN_BAYS = ((32.70, 33.70), (34.70, 35.70))


def north_runs(pre, sfx=""):
    """facade runs of the north wall: 15 windows in front of the rooms, then the screen with two open bays"""
    L = S_END
    win = [dict(s0=round(L - (3.70 + 2 * k), 3), s1=round(L - (2.70 + 2 * k), 3), sill=LV["n_window_rel"][0], head=LV["n_window_rel"][1], sash="vent" if k % 3 == 0 else "fixed") for k in range(14, -1, -1)]
    bay = [dict(s0=round(S_BLADE - b, 3), s1=round(S_BLADE - a, 3), sill=LV["n_window_rel"][0], head=LV["n_window_rel"][1], sash="open") for a, b in reversed(OPEN_BAYS)]
    n = dict(id="N", kind="punched", side="N", wall=pre + "-N", a=R3(nf(L)), b=R3(nf(0)), stations=[], windows=win, doors=[], depth=.40, profile=PROFILE_N)
    s = dict(id="N_screen", kind="punched", side="N", wall=pre + "-N-screen", a=R3(nf(S_BLADE)), b=R3(nf(L)), stations=[], windows=bay, doors=[], depth=.40, screen=True,
             profile={"outer": 0, "wall": [0, .40], "guard": [.165, .215], "inner": .40, "note": "no glazing: the two bays are open holes with a glass guard rail 50 mm thick, 165 mm behind the outer line"},
             note="end of the slanted wall in front of the balcony, open air on both sides; continues from the ground to the top (48.15)")
    return n, s


def north_walls(pre):
    q = [W(pre + "-N", "ext_solid", 0, 0, 1, .4), W(pre + "-N-screen", "ext_solid", 0, 0, 1, .4, screen=True)]
    for w, (a, b) in zip(q, ((0, S_END), (S_END, S_BLADE))):
        w.update(a=R3(nf(a, .2)), b=R3(nf(b, .2)), t=.40)
    return q


def add_piers(runs):
    """solid parts of the punched runs: what is left between the openings"""
    for r in runs:
        if r["kind"] == "punched":
            c = [0] + [v for q in r["windows"] for v in (q["s0"], q["s1"])] + [round(math.dist(r["a"], r["b"]), 3)]
            r["piers"] = [[a, b] for a, b in zip(c[::2], c[1::2]) if b - a > .02]


def par(i, a, b, **k):
    return dict(id=i, kind="parapet", a=list(a), b=list(b), t=.05, office=None, h=1.10, **k)


WX = 30.425                                  # wing glazing upstairs, outer face
SE0, SE1 = np.array((71.2075, 0.)), np.array((60.176, 27.136))        # outer line of the slanted SE curtain wall (112.12 deg)
BAL_X = 32.579                               # slab edge of the assigned balcony
n_out = lambda x: NM * x + NQ                # outer and inner line of the north wall as y(x)
n_in = lambda x: NM * x + NQ - .40 / NU[0]

# fire cabinets: room, x, y, rot, floors on which they are drawn
FIRE = [("C-lobby-N", 16.350, 28.310, 180, "L02 L03 L04 L05"), ("A-util-8", 14.450, 20.418, 180, "L02 L03 L04 L05"), ("B-cup-1", 41.550, 18.500, 180, "L02 L03 L05"),
        ("C-lobby-E", 52.075, 14.900, 270, "L03 L04 L05")]


def uids(L):
    """fixtures and symbols have no id of their own: uid = room + name + running number (needed to replace or remove one)"""
    n = {}
    for e in L:
        if "uid" not in e:
            k = f"{e.get('room', 'C')}.{e.get('id') or e['name']}"
            n[k] = n.get(k, 0) + 1
            e["uid"] = f"{k}.{n[k]}"
    return L


ROOMS_UP = [r for r in ROOMS_CORE if not r[0].startswith(("A-niche", "A-util", "B-cup"))] + [
    ("A-util", "utility", "חדר שירות", (19.2, 19.35)), ("A-util-1", "utility", "ארון שירות", (18.2, 20.4)), ("A-util-2", "utility", "ארון שירות", (18.75, 20.4)),
    ("A-util-3", "utility", "ארון שירות", (20.0, 20.4)), ("A-util-4", "utility", "ארון שירות", (18.7, 18.2)), ("A-util-5", "utility", "ארון שירות", (20.4, 18.2)),
    ("A-util-7", "utility", "ארון שירות", (23.25, 18.2)), ("A-util-8", "utility", "ארון כיבוי", (14.5, 20.4)),
] + [(f"B-cup-{i}", "utility", "ארון שירות", (x, 18.2)) for i, x in enumerate((41.5, 42.45, 43.5, 44.5, 45.25, 45.95, 47.5), 1)]
CUTS_UP = [((23.750, 15.2), (23.750, 17.9)), ((15.0, 10.617), (17.6, 10.617)), ((8.250, 15.0), (8.250, 17.8)), ((21.40, 17.862), (22.80, 17.862))]
LOBBIES = [("C-lobby", "lobby", "מבואה", (16.3, 16.5)), ("C-lift-lobby", "lobby", "לובי מעליות", (16.5, 22)), ("C-stair-lobby", "lobby", "מבואה", (22.1, 18.8)),
           ("C-lobby-N", "lobby", "מבואה", (16.5, 27.4)), ("C-lobby-W", "lobby", "מבואה", (7.5, 16.4)), ("C-lobby-S", "lobby", "מבואה", (16.3, 5.0)), ("C-lobby-SW", "lobby", "מבואה", (12.0, 9.3)), ("C-lobN-cup", "utility", "ארון שירות", (15.4, 28.25))]
CUPS_UP = ["C-lift-lobby", "A-util"] + [f"A-util-{i}" for i in (1, 2, 3, 4, 5, 7)] + [f"A-cupN-{i}" for i in (1, 2, 3, 4)] + [f"A-cupS-{i}" for i in (1, 2, 3, 4, 5)]
PRINTED = {  # printed square metres on pages 18-22 and the rooms that one label covers together with its own (same fill colour on the page)
    "A-shelter": (dict(L02=32, L03=31, L04=32, L05=31, L06=34), []), "B-shelter": (dict(L02=24, L03=24, L04=24, L05=24, L06=25), []),
    "A-wcm": (dict(L02=22, L03=23, L04=23, L05=22, L06=23), ["A-wca"]), "A-wcf": (dict(L02=21, L03=21, L04=21, L05=21, L06=21), []),
    "A-stairs": (dict(L02=22, L03=22, L04=22, L05=22, L06=None), ["C-stair-lobby"]), "B-stairs": (dict(L02=18, L03=18, L04=18, L05=18, L06=None), ["B-vestibule"]),
    "B-lobby-lift": (dict(L02=12, L03=12, L04=12, L05=12, L06=32), ["B-lobby-shelter"]), "C-lobby": (dict(L02=98, L03=104, L04=112, L05=103, L06=109), CUPS_UP),
    "C-lobby-S": (dict(L02=21, L03=20, L04=35, L05=20, L06=16), []), "C-lobby-SW": (dict(L03=15, L05=15), []),
    "C-lobby-N": (dict(L02=6, L03=5, L04=None, L05=5, L06=None), ["C-lobN-cup"]), "C-lobby-W": (dict(L02=4, L03=4, L04=None, L05=4, L06=None), []),
}
WITH = {  # where the label covers something else than on the other floors
    ("C-lobby", "L02"): [c for c in CUPS_UP if c not in ("A-cupN-1", "A-cupN-2", "A-cupN-3")], ("C-lobby", "L04"): CUPS_UP + ["C-lobby-N", "C-lobby-W", "C-lobN-cup"],
    ("C-lobby", "L06"): ["C-lift-lobby", "C-stair-lobby", "C-passage", "A-stairs", "A-util", "A-util-7", "A-swc"], ("B-stairs", "L04"): [],
    ("B-lobby-lift", "L06"): ["B-lobby-shelter", "B-stairs", "B-vestibule"],
}


def rooms_up(P, level):
    """rooms of the shared part of an upper floor, computed from the walls of that floor"""
    R, l6 = [], level == "L06"
    for i, k, n, s in ROOMS_UP + LOBBIES + [("C-passage", "lobby", "מבואה", (16.2, 13.0)), ("S1b", "shaft", "פיר", (12.45, 21.7)), ("B-vestibule", "lobby", "מבואה", (51.1, 14.6))]:
        if (i in ("C-passage", "S1b") and not l6) or (i == "C-lobby-SW" and level not in ("L03", "L05")) or (i == "B-vestibule" and level == "L04") or (i == "C-lobN-cup" and l6):
            continue
        n = "פיר" if i == "A-shaftS-1" else n   # a cupboard on floor 1, closed on all sides above
        R.append(pt.room_entry(P, i, k, n, s, None, CUTS_UP + ([((14.771, 8.2), (14.771, 10.6))] if level == "L03" else [])))
        if i in PRINTED:
            by, w = PRINTED[i]
            w = WITH.get((i, level), w)
            R[-1].update(area_printed=by.get(level), area_printed_by_level=by)
            if w:
                R[-1]["area_with"] = w
            if (i, level) == ("A-shelter", "L06"):
                R[-1].update(area_check=False, note="page 22 prints 34 m2, the same room is labelled 31-32 m2 on the other floors")
    return R


# south lobby, the way to the shared balcony: walls floor by floor.  W/E = beside the balcony door, W2/E2 = beside the core, W3/E3 = steps
# between them, S/SW = the arm to the western offices (floors 3-5), W4 = the wall that closes this arm on floor 5
_E = lambda x, y: [("E", 17.200, 2.275, 17.350, y + .150), ("E3", 17.200, y, x + .150, y + .150), ("E2", x, y, x + .150, 10.492)]
_ARM = [("W", 15.225, 2.275, 15.375, 8.355), ("S", 8.350, 8.205, 15.375, 8.355), ("SW", 8.350, 8.205, 8.500, 10.492)]
LOB_S = {
    "L02": [("W", 15.225, 2.275, 15.375, 6.902), ("W3", 14.708, 6.752, 15.375, 6.902), ("W2", 14.708, 6.752, 14.858, 10.492)] + _E(17.847, 6.837),
    "L03": _ARM + _E(17.761, 6.837),
    "L04": _ARM + _E(17.847, 6.942),
    "L05": _ARM + [("W4", 14.701, 8.205, 14.851, 10.492)] + _E(17.847, 6.942),
    "L06": [("W", 15.400, 2.275, 15.550, 8.991), ("W3", 14.901, 8.841, 15.550, 8.991), ("W2", 14.901, 8.841, 15.051, 10.492), ("E", 17.200, 2.275, 17.350, 10.492)],
}
SLOT = (15.551, 23.550, .075, 2.200)         # shared balcony between the two volumes: x0, x1, slab edge, glazing line


def shell(level):
    """everything the plan of one upper floor (L02..L06) shares with the others, as that page draws it"""
    l6 = level == "L06"
    x0, x1, ys, yg = SLOT
    piers_out = [[0, 0], [15.151, 0], [15.151, -.225], [x0, -.225], [x0, yg], [x1, yg], [x1, -.225], [23.950, -.225], [23.950, 0], R3(SE0), R3(SE1)]
    tail = [R3(nf(0)), R3(nf(0, .40)), [0, round(n_in(0), 3)]]
    P = {
        "outline": piers_out + [[60.593, 27.136], [60.593, 27.536], [WX, 27.536], [WX, round(n_in(WX), 3)], R3(nf(S_END, .40)), R3(nf(S_END))] + tail,
        "inner": inset([((0, 0), (15, 0), .225), ((15.351, 0), (15.351, 2), 0), ((15.4, yg), (23.6, yg), .225), ((23.750, 2), (23.750, 0), 0), ((24, 0), (71, 0), .225),
                        (SE0, SE1, .225), ((60, 27.536), (31, 27.536), .40), ((WX, 27.5), (WX, 38), .225), (nf(32), nf(0), .40), ((0, 27), (0, 0), .225)]),
        "slab": {"outer": piers_out[:4] + [[x0, ys], [x1, ys]] + piers_out[6:] + [[60.593, 27.136], [60.593, 27.536], [BAL_X, 27.536], [BAL_X, round(n_out(BAL_X), 3)]] + tail,
                 "holes": holes(l6)},
    }
    # ---- walls
    w = upper(copy.deepcopy(WALLS_A + WALLS_B)) + copy.deepcopy(UP_WALLS_NEW + CUB_W + [UP_STAIRS_E])
    if l6:
        w = core6(w)
        w += [W("C-lobW-W", "demising", 6.584, 15.076, 6.716, 17.610), W("C-lobW-N", "demising", 6.584, 17.478, 8.100, 17.610), W("C-lobW-S", "demising", 6.584, 15.076, 8.100, 15.206),
              W("C-lobN-W", "demising", 15.010, 26.685, 15.140, 28.450), W("C-lobN-E", "demising", 17.861, 26.685, 17.991, 28.450), W("C-lobN-N", "demising", 15.010, 28.320, 17.991, 28.450)]
    else:
        if level == "L04":
            w = [q for q in w if q["id"] != "B-stairs-E"]
        w += [W("C-lobW-W", "demising", 6.700, 15.112, 6.800, 17.712), W("C-lobW-N", "demising", 6.700, 17.612, 8.100, 17.712), W("C-lobW-S", "demising", 6.700, 15.112, 8.100, 15.212),
              W("C-lobN-W", "demising", 15.001, 26.403, 15.101, 28.553), W("C-lobN-E", "demising", 17.901, 26.403, 18.001, 28.053), W("C-lobN-N", "demising", 15.001, 28.453, 16.901, 28.553),
              W("C-lobN-N2", "demising", 16.801, 27.953, 18.001, 28.053), W("C-lobN-N3", "demising", 16.801, 27.953, 16.901, 28.553),
              W("C-lobN-cup", "partition", 15.001, 27.953, 15.901, 28.053), W("C-lobN-cup2", "partition", 15.801, 27.953, 15.901, 28.553)]
    ds = -.052 if level == "L02" else 0      # the south corridor wall of floor 2 stands 5 cm further south
    w += [W("C-corr-N", "demising", 23.850, 17.708, 40.391, 17.858), W("C-corr-S", "demising", 23.699, 15.409 + ds, 40.653, 15.559 + ds), W("C-corr-S2", "demising", 23.699, 15.112, 23.849, 15.559 + ds),
          W("C-NE", "ext_solid", 30.200, 27.136, 60.593, 27.536)] + north_walls("C")
    w += [W("C-lobS-" + n, "demising", *q) for n, *q in LOB_S[level]]
    yb = round(n_in(32.450), 3)
    w += [par("C-rail-slot", (x0, .195), (x1, .195)), par("C-rail-wing", (32.450, 27.536), (32.450, yb))]
    P["walls"] = w
    # ---- solids
    P["solids"] = copy.deepcopy(UP_SOLIDS) + columns(level) + [B("C-pier-bal-W", "pier", 15.151, -.225, x0, 2.275 if l6 else 2.375), B("C-pier-bal-E", "pier", x1, -.225, 23.950, 2.275 if l6 else 2.375)]
    frame = dict(clad=True, **({"drawn": False} if l6 else {}))
    P["solids"] += [dict(id="C-slotframe-W", kind="pier", poly=[[15.080, -.351], [15.691, -.351], [15.691, 2.275], [15.621, 2.275], [15.621, -.281], [15.150, -.281], [15.150, 0], [15.080, 0]],
                         note="metal frame of the balcony slot, 70 mm thick, wraps the pier with a 70 mm gap" + ("; page 22 omits it, the renders show it over the full height" if l6 else ""), **frame),
                    B("C-slotframe-E", "pier", 23.500, -.225, 23.550, 2.275, note="cladding 50 mm on the balcony side of the pier" + ("; not on page 22" if l6 else ""), **frame)]
    # ---- doors
    d = copy.deepcopy(UP_DOORS + CUB_D) + lift_doors(True)
    if l6:
        new = {q["id"] for q in L6_DOORS}
        d = [q for q in d if not q["id"].startswith(L6_DOORS_DROP) and q["id"] not in new] + copy.deepcopy(L6_DOORS)
        d += [D("C-d-lobW-W", "double", "C-lobW-W", (6.650, 16.340), 1.780, (6.716, 15.450), (7.606, 15.450), (6.716, 17.230), (7.606, 17.230)),
              D("C-d-lobN-N", "double", "C-lobN-N", (16.435, 28.385), 1.750, (15.560, 28.320), (15.560, 27.445), (17.310, 28.320), (17.310, 27.445))]
    else:
        d += [D("C-d-lobN-W", "single", "C-lobN-W", (15.051, 27.353), 1.100, (15.101, 27.868), (16.131, 27.868)), D("C-d-lobN-E", "single", "C-lobN-E", (17.951, 27.353), 1.100, (17.901, 27.868), (16.871, 27.868)),
              D("C-d-lobW-N", "single", "C-lobW-N", (7.450, 17.662), 1.100, (6.935, 17.612), (6.935, 16.582)), D("C-d-lobW-S", "single", "C-lobW-S", (7.450, 15.162), 1.100, (6.935, 15.212), (6.935, 16.242))]
        d += [copy.deepcopy(UP_STAIRS_E_DOOR)] if level != "L04" else []
    if level in ("L05", "L06"):              # the cupboard beside the small toilet moves up 35 mm for the doors in the corridor wall below it
        for q in d:
            if q["id"] == "A-d-util-7":
                for k in ("c", "hinge", "open_to", "hinge2", "open_to2"):
                    q[k][1] = round(q[k][1] + .035, 3)
        d.append(cup("A-d-cupNE", "A-corr-NE", 22.850, 23.650, 17.612, -1, yc=17.737))
    if level == "L05":
        d.append(D("C-d-lobS-W4", "single", "C-lobS-W4", (14.776, 8.915), 1.100, (14.851, 8.400), (15.881, 8.400), note="drawn with the hatched leaf, see notes.doors"))
        d.append(cup("A-d-util-e", "A-util-N", 18.051, 18.351, 20.012, -1, yc=20.062))
    P["doors"] = d
    # ---- facade, runs a -> b counter-clockwise, stations = mullion centres
    ne = [32.85, 33.85] + [v for k in range(11) for v in (34.85 + 2.1 * k, 35.95 + 2.1 * k)]
    new = [dict(s0=round(60.593 - b, 3), s1=round(60.593 - a, 3), sill=LV["ne_window_rel"][0], head=LV["ne_window_rel"][1], sash="vent" if k % 3 == 0 else "fixed")
           for k, (a, b) in enumerate(zip(ne[::2], ne[1::2]))][::-1]
    yw = round(n_in(0), 3)
    k = dict(note="page 22, which omits the slot frame, draws the leaf 1.285 wide from x 15.565; kept like floors 2-5 so that the facade stays the same") if l6 else {}
    slot_doors = [gdoor("C-f-slot-1", (15.741, 2.326), (16.891, 2.326), (15.741, 3.476), 1.150, **k)] + ([] if l6 else [gdoor("C-f-slot-2", (20.971, 2.224), (19.661, 2.224), (20.971, .914), 1.31)])
    P["facade"] = [
        dict(id="SW_tower", kind="curtain", side="SW", a=[0, 0], b=[15.151, 0], stations=[round(.100 + 1.36 * i, 3) for i in range(11)] + [15.060], posts=[[15.100, 15.151]], windows=[], doors=[], depth=.225, profile=PROFILE_FIN),
        dict(id="SW_slot", kind="recessed", side="SW", a=[x0, yg], b=[x1, yg], stations=[round(x - x0, 3) for x in [15.7155] + [16.916 + 1.36 * i for i in range(5)] + [23.525]], windows=[], doors=slot_doors, depth=.225, profile=PROFILE_FIN),
        dict(id="SW_main", kind="curtain", side="SW", a=[23.950, 0], b=R3(SE0), stations=[round(x - 23.950, 3) for x in [23.925] + [25.229 + 1.36 * i for i in range(34)] + [71.045]], windows=[], doors=[], depth=.225, profile=PROFILE_FIN),
        dict(id="SE", kind="curtain", side="SE", a=R3(SE0), b=R3(SE1), stations=[round(.3245 + 1.36 * i, 3) for i in range(22)] + [29.322], windows=[], doors=[], depth=.225, profile=PROFILE_FIN),
        dict(id="NE", kind="punched", side="NE", wall="C-NE", a=[60.593, 27.536], b=[WX, 27.536], stations=[], windows=new, doors=[], depth=.40, profile=PROFILE_N),
        dict(id="NE_wing", kind="curtain", side="SE", a=[WX, 27.536], b=[WX, round(n_in(WX), 3)], stations=[.034] + [round(28.524 + 1.36 * k - 27.536, 3) for k in range(7)] + [round(37.990 - 27.536, 3)], windows=[],
             doors=[gdoor("C-f-wing", (30.326, 29.859), (30.326, 28.549), (31.636, 29.859), 1.31)], depth=.225, profile=PROFILE_FLAT),
        *north_runs("C")[::-1],
        dict(id="NW", kind="curtain", side="NW", a=[0, yw], b=[0, 0], stations=[0] + [round(yw - 1.042 - 1.36 * i, 3) for i in range(18, -1, -1)] + [round(yw - .175, 3)], windows=[], doors=[], depth=.225, profile=PROFILE_FIN),
    ]
    add_piers(P["facade"])
    # ---- the rest
    P["stairs"], P["elevators"] = copy.deepcopy([STAIR_A_UP, STAIR_B6 if l6 else STAIR_B_UP]), lifts(True)
    sf, ss = shelter(level)
    P["fixtures"] = uids(copy.deepcopy(FIX_WC6 if l6 else FIX_WC_UP) + sf + [I("fire_cabinet", x, y, a, wd=[.90, .28], room=r) for r, x, y, a, lv in FIRE if level in lv])
    P["symbols"] = uids(copy.deepcopy((SYM_WC6 if l6 else SYM_WC_UP) + ss + (SYM_STAIRS[:3] if l6 else SYM_STAIRS) + (SYM_BOX if level in ("L02", "L03", "L05") else [])))
    P["rooms"] = rooms_up(P, level)
    asg = [[WX, 27.536], [BAL_X, 27.536], [BAL_X, round(n_in(BAL_X), 3)], [WX, round(n_in(WX), 3)]]
    out = Polygon([(WX, 27.536), (BAL_X, 27.536), (BAL_X, n_out(BAL_X)), (WX, n_out(WX))]).area
    P["rooms"] += [
        dict(id="C-balcony", kind="balcony_shared", name_he="מרפסת", area_printed=19 if l6 else 18, area_printed_by_level=dict(L02=18, L03=18, L04=18, L05=18, L06=19), poly=rect4(x0, ys, x1, yg),
             area_poly=round((x1 - x0) * (yg - ys), 2), area_gross=round((23.750 - x0) * yg, 2)),
        dict(id="C-balcony-asg", kind="balcony_assigned", name_he="מרפסת משוייכת", area_printed=25 if l6 else 24, area_printed_by_level=dict(L02=24, L03=24, L04=24, L05=24, L06=25), poly=pt.round_poly(Polygon(asg)),
             area_poly=round(Polygon(asg).area, 2), area_gross=round(out, 2)),
    ]
    return P


KEY = lambda k, e: e.get("uid") if k in ("fixtures", "symbols") else e.get("id")


def diff_ops(base, P):
    """what has to be done to `base` to get P: [{"op","list","id","value"}], op "set" replaces a whole key"""
    ops = [dict(op="set", key=k, value=P[k]) for k in ("outline", "inner", "slab") if pt._r3(P[k]) != pt._r3(base[k])]
    for k in pt.LISTS:
        A, Bs = {KEY(k, e): pt._r3(e) for e in base.get(k, [])}, {KEY(k, e): pt._r3(e) for e in P.get(k, [])}
        ops += [dict(op="remove", list=k, id=i) for i in A if i not in Bs]
        for i, e in Bs.items():
            by = "area_printed_by_level" in e
            strip = lambda q: {a: b for a, b in q.items() if a not in ("id", "uid") and not (by and a in ("area_printed", "area_gross"))}
            if i not in A or strip(A[i]) != strip(e):
                ops.append(dict(op="replace" if i in A else "add", list=k, id=i, value={a: b for a, b in e.items() if a != ("uid" if k in ("fixtures", "symbols") else "id")}))
    return ops


# ------------------------------------------------------------------------------------------------- texts for common.json
SCOPE = ("Shared by floors 2-10: outline, slab, complete facade, all columns, both cores with cupboards, toilets, shelters, lifts, stairs, the north, west, lift, stair and main lobby, "
         "the south lobby with its walls C-lobS-*, the corridor walls C-corr-N / C-corr-S and both balconies. "
         "The level files add: the office doors (also those in the common walls), demising walls, offices, corridor room, east lobby, printed dimensions.")
MERGE = ("plantools.load_level('L03') (or: plantools.py merge L03 out.json) returns common + differences[level] + Lxx.json. An op {op, list, id, value} removes, replaces or adds the entry with that id, op 'set' replaces the top-level key; "
         "fixtures and symbols are addressed by uid. In Lxx.json an entry with a common id replaces the common one, 'remove':[ids] drops it. L07-L10 use L06.")
CORNERS = [
    dict(id="W", p=[0, 0], note="SW and NW curtain wall: no post in the corner itself. The fin lines end at (0.075..0.125, 0) on SW and at y 0.150..0.200 on NW; the two glass bands (125-225 mm inside) meet at (0.225, 0.225)"),
    dict(id="slot_W", p=[15.151, -.225], note="pier 0.40 x 2.60 stands 225 mm in front of the glass line; on floors 2-5 a 70 mm metal frame wraps it at (15.080..15.691, -0.351), page 22 draws the bare pier"),
    dict(id="slot_E", p=[23.950, -.225], note="pier 0.40 x 2.60; the first fin of SW_main (x 23.925) is let into its east face, therefore station -0.025"),
    dict(id="S", p=[71.2075, 0], note="open notch: the SW fin line stops at (71.07, 0), the SE fin line at (71.10, 0.25); the glass bands meet at (70.90, 0.225)"),
    dict(id="E", p=[60.593, 27.136], note="the 0.40 m NE wall runs 0.417 m past the SE glass; the SE curtain wall (line x = 71.2075 - 0.40653 y) ends against the inner face of that wall at (60.176, 27.136); its last mullion (station 29.322) is half let into the wall"),
    dict(id="inner_N", p=[30.425, 27.536], note="NE wall meets the wing: wall end at x 30.200; the wing glazing (flush, outer face x 30.425) starts on its outer face with the first mullion at y 27.545-27.595"),
    dict(id="N", p=[32.570, 39.284], note="north wall 0.40 m thick: rooms end at s = 32.70, the wall goes on as free-standing screen to s = 37.10 with open bays 32.70-33.70 and 34.70-35.70"),
    dict(id="NW", p=[-.2453, 27.1654], note="the slanted north wall starts 0.245 m in front of the NW glass line and hides its end; first mullion of NW 26.832, last panel 0.31 m wide"),
]
NOTES_L01 = {
    "conventions": "as in common.json (notes); this file is complete, nothing has to be merged",
    "areas": "The only office label, 1276 m2, fits the sum of both blue areas (1264 m2 gross, -1.0 %), not the dark one alone (924 m2). L01-01 = dark blue, L01-02 = light blue at the NW end.",
    "glazing": "Recessed on the terrace sides: outer lines y 2.200 (SW), y 24.401 (NE), x 30.501 (wing) and the line (67.862,2.200)-(58.841,24.401) (SE); slab edge y -0.225, 27.655 and (71.405,-0.225)-(60.087,27.655). "
               "The NW end x < 15.151 and the north wall stand on the outer line like the floors above. blocked = part of a run where a column closes the glazing.",
    "columns": "Page 17 omits nine columns that pages 18-21 draw above and below its terrace edge: they are in solids with drawn:false. The rear render shows one of them exactly at its place.",
    "terrace": "L01-rail-* glass balustrade 1.10, L01-fin-* six screens 50 mm thick across the terrace edge (height not drawn, 1.10 taken).",
}
NOTES = {
    "area_rule": "Printed areas are measured to the CENTRE LINES of demising, corridor and core walls and to the OUTER facade line; columns, piers and inner partitions are not deducted, no share of common areas is added. "
                 "Checked on all 18 offices of page 18 with exact axis polygons: mean +0.05 m2, rms 0.30, largest 0.79 (office 9); sum 1504.9 against 1504 printed. Net areas between the wall faces are 3-5 % smaller. "
                 "The printed dimensions use the same lines (wall axis to outer glass line). plantools.gross_areas() applies the rule.",
    "walls": "a-b is the centre line, flat ends, extended so that the union of all rectangles is the plan's poche. Walls run through their doors. h = own height of a wall that does not reach the ceiling (cubicles 2.05, cistern boxing 1.15, railings 1.10).",
    "doors": "w = gap in the wall, hinge = pivot at the jamb, open_to = free edge of the leaf at 90 degrees. The office entrance doors of pages 18-21 are drawn with a hatched leaf 1.20 m long, turned by about 168 degrees, "
             "in a gap of 1.11 m between two jamb caps of 75 mm: record them like the same doors on floor 1, w 1.10, leaf 1.03, open_to at 90 degrees on the side they open to (the corridor).",
    "facade": "Runs a->b follow the outline counter-clockwise (inside on the left), stations = mullion centres in metres from a; the first or last one can lie up to 30 mm outside the run (end mullion let into the pier or wall beside it). "
              "posts = extra frame post beside a pier, same section as a mullion. profile gives the cross section, distances inwards from the outer line. windows[].sash: vent = with opening leaf, fixed, open = hole without glass. piers = solid parts of punched runs. "
              "sill and head are copied from levels.json when build_shell.py runs; levels.json wins.",
    "modules": "curtain wall 1.360 on all sides; N windows 1.00 every 2.00; NE windows 1.10 every 2.10, the westernmost 1.00. The renders draw the main block grid 0.53 m further SE: the plan wins.",
    "columns": "Free-standing columns get smaller from floor 4 on (values here: floors 5-10; L02-L04 see differences). Page 22 has its column layer switched off (gaps in the corridor and cupboard walls are exactly where columns stand), so floors 6-10 keep them.",
    "lifts": "All five lifts run through every floor, although page 22 draws no cross in two shafts.",
    "accuracy": "rms of this file against the rasters: walls 8-11 mm (pages 18-21), 6 mm (page 22); mullions 4-12 mm; window jambs 17 mm including the pen width; column faces 10 mm. Page 20 has some tiles shifted by up to 3.5 cm (wall B-N, east pier of the slot).",
}
LEVEL_NOTES = {
    "L02": ["C-corr-S stands at y 15.357-15.507 on this floor (15.409-15.559 on the others)",
            "south lobby: complete (C-lobS-*), only the office doors in its walls are missing",
            "corridor east end: wall x 53.660-53.806 (axis 53.73); wall x 50.780-50.930; north wall east of the cupboards y 17.720-17.860",
            "wall between stairs B and their lobby is drawn without a door: B-d-stairs2 is assumed"],
    "L03": ["south lobby: complete (C-lobS-*), only the office doors in its walls are missing",
            "corridor east end: wall x 53.660-53.806; wall x 50.850-51.000; north wall east of the cupboards y 17.720-17.860",
            "wall between stairs B and their lobby is drawn without a door: B-d-stairs2 is assumed"],
    "L04": ["south lobby: complete (C-lobS-*), only the office doors in its walls are missing",
            "corridor east end: wall x 53.660-53.806; wall x 50.780-50.930; north wall east of the cupboards y 17.690-17.830",
            "no wall between stairs B and their lobby on this page; the label 112 m2 of the main lobby contains the north and west lobby"],
    "L05": ["south lobby: complete (C-lobS-*), only the office doors in its walls are missing",
            "corridor east end: wall x 53.660-53.806; wall x 50.850-51.000; glazed screen x 51.720-51.870 with door y 16.25-17.30; north wall east of the cupboards y 17.640-17.805",
            "wall between stairs B and their lobby is drawn without a door: B-d-stairs2 is assumed"],
    "L06": ["page 22 shows an earlier state of the core; everything it draws differently is in the ops above, positions +-2-3 cm",
            "page 22 draws no columns: they are kept with the sizes of floor 5, partitions and desks of page 22 have to go around them",
            "page 22 draws the 34 mullions of the main block (SW_main) 50 mm further SE, because it omits the slot frame; the grid of floors 2-5 is kept for all storeys: put partitions that end on a mullion on the station given here",
            "south lobby: complete (C-lobS-*), no office door opens to it",
            "corridor east end: double door in y 17.650-17.795, opening x 49.62-51.37, opening +y; double door in the wall x 51.72-51.93, opening y 15.72-17.45, opening +x",
            "labels: 109 m2 = whole main core (lobbies, lifts lobby, cupboards, stairs A), 32 m2 = small core (lift lobby, shelter lobby, stairs B and their lobby)"],
}


BASE = "L05"                                 # the variant that needs the fewest differences
UPPER = ["L02", "L03", "L04", "L05", "L06"]


def build_common():
    S = {lv: shell(lv) for lv in UPPER}
    for P in S.values():
        G = pt.gross_areas(P)
        for r in P["rooms"]:
            r.setdefault("area_gross", G[r["id"]])
    P = {
        "schema": "status-plan/1", "level": "common", "applies_to": [f"L{i:02d}" for i in range(2, 11)],
        "source": {"page": [17, 18, 19, 20, 21, 22], "kind": "core and facade profiles from the vector page 17 (2 mm), compared with the 300-dpi rasters of pages 18-22 (1 cm; page 22 2-3 cm)"},
        "scope": SCOPE, "how_to_merge": MERGE, "notes": NOTES, "corners": CORNERS, **S[BASE], "dims": [], "differences": {},
    }
    for lv in UPPER:
        P["differences"][lv] = diff_ops(S[BASE], S[lv]) + [dict(note=t) for t in LEVEL_NOTES.get(lv, [])]
    pt.save_plan(pt.DATA / "plan/common.json", P)
    for lv in UPPER:                         # the merge has to give back exactly what was meant
        Q = pt.load_level(lv, own={})
        for k in ("walls", "solids", "doors", "facade", "stairs", "elevators", "rooms", "fixtures", "symbols"):
            strip = lambda L: sorted(json.dumps({a: b for a, b in pt._r3(e).items() if a not in ("src",)}, sort_keys=True) for e in L)
            assert strip(Q[k]) == strip(S[lv][k]), (lv, k, [a for a in zip(strip(Q[k]), strip(S[lv][k])) if a[0] != a[1]][:2])
        assert all(pt._r3(Q[k]) == pt._r3(S[lv][k]) for k in ("outline", "inner", "slab"))
    return P


if __name__ == "__main__":
    what = sys.argv[1:] or ["L01", "common"]
    if "L01" in what:
        build_L01()
        pt.audit("L01")
    if "common" in what:
        build_common()
        for lv in UPPER:
            pt.audit(lv)
