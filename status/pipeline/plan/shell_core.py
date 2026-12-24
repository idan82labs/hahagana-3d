"""Both cores of the building (main core "A" x 6.7-24.9, small core "B" x 40.4-51.9) as measured numbers.

Source: page 17 (floor 1) is vector CAD, its wall polygons were read exactly (+-2 mm).  The same core was then compared with
the raster plans of floors 2-6: the concrete is the same within 1-2 cm; UP_* below holds what differs up there.
Every wall is given by its rectangle x0,y0,x1,y1 in B metres; the long side is the direction of the wall.  Walls run through
their door openings, doors cut them.
"""
import math


def W(id, kind, x0, y0, x1, y1, o=None, **k):
    """wall from its rectangle; o = 'H' | 'V' forces the direction of short pieces"""
    h = (x1 - x0 >= y1 - y0) if o is None else o == "H"
    if h:
        y = (y0 + y1) / 2
        return dict(id=id, kind=kind, a=[x0, y], b=[x1, y], t=round(y1 - y0, 4), office=None, **k)
    x = (x0 + x1) / 2
    return dict(id=id, kind=kind, a=[x, y0], b=[x, y1], t=round(x1 - x0, 4), office=None, **k)


def B(id, kind, x0, y0, x1, y1, **k):
    return dict(id=id, kind=kind, poly=[[x0, y0], [x1, y0], [x1, y1], [x0, y1]], **k)


H_OFF, H_CUP, H_DBL, H_SHEL, H_WC, H_LIFT = 2.12, 2.10, 2.30, 2.05, 2.05, 2.30     # clear heights, from the furniture catalogue


def D(id, kind, wall, c, w, hinge=None, open_to=None, hinge2=None, open_to2=None, h=None, **k):
    d = dict(id=id, kind=kind, wall=wall, c=list(c), w=w, h=h or {"single": H_OFF, "double": H_DBL, "shelter": H_SHEL, "wc": H_WC,
             "elevator": H_LIFT, "glass": 2.35, "sliding": 2.35}[kind], hinge=hinge and list(hinge), open_to=open_to and list(open_to))
    if hinge2:
        d.update(hinge2=list(hinge2), open_to2=list(open_to2))
    for a, b in (("hinge", "open_to"), ("hinge2", "open_to2")):   # some door blocks of the plan pivot beside the drawn leaf: straighten to 90 degrees
        if d.get(a):
            p, q = d[a], d[b]
            i, r = int(abs(q[0] - p[0]) > abs(q[1] - p[1])), math.dist(p, q)   # i = axis along the wall
            if .02 < abs(q[i] - p[i]) / r < .12:
                if not hinge2:                                                 # leaf in the middle of the opening
                    p[i] = round(d["c"][i] + math.copysign((r if r < w else w) / 2, p[i] - d["c"][i]), 3)
                q[i], q[1 - i] = p[i], round(p[1 - i] + math.copysign(r, q[1 - i] - p[1 - i]), 3)
    d.update(k)
    return d


def cup(id, wall, x0, x1, y, s, **k):
    """pair of cupboard leaves between x0 and x1 in a horizontal wall whose face is at y, opening to side s (+1 up, -1 down)"""
    r, yc = (x1 - x0) / 2, k.pop("yc")
    return D(id, "double", wall, ((x0 + x1) / 2, yc), round(x1 - x0, 3), (x0, y), (x0, y + s * r), (x1, y), (x1, y + s * r), h=H_CUP, leaf="cupboard", **k)


# ------------------------------------------------------------------------------------------------------------ main core A
WALLS_A = [
    # communal shelter (mamak) 31 m2
    W("A-shelter-W", "mamad", 8.100, 20.037, 8.350, 26.255), W("A-shelter-N", "mamad", 8.100, 26.005, 15.241, 26.255),
    W("A-shelter-E", "mamad", 12.001, 20.558, 12.251, 26.255), W("A-shelter-SW", "mamad", 8.100, 20.037, 9.320, 20.288),
    W("A-shelter-S", "mamad", 8.100, 18.458, 15.241, 18.708),
    W("A-shelter-doorW", "mamad", 9.198, 18.458, 9.443, 20.050, "V"), W("A-shelter-doorE", "mamad", 13.703, 18.458, 13.949, 20.808, "V"),
    W("A-shelter-NE", "mamad", 12.001, 20.558, 15.241, 20.808),
    # lifts
    W("A-lift-W", "core", 15.001, 19.998, 15.241, 26.603), W("A-lift-E", "core", 17.761, 17.572, 18.001, 26.603),
    W("A-lift-shaftW", "shaft", 12.701, 20.558, 12.901, 23.308), W("A-lift-shaftW-N", "shaft", 12.001, 23.108, 12.901, 23.308),
    W("A-lift-shaftW-mid", "shaft", 12.001, 21.917, 12.901, 22.017),
    W("A-lift-E-mid", "core", 17.761, 23.308, 20.901, 23.508), W("A-lift-E-S", "core", 17.761, 20.608, 20.901, 20.808),
    W("A-lift-shaftE", "shaft", 20.001, 20.608, 20.201, 23.508), W("A-core-N", "core", 17.761, 26.007, 23.900, 26.255),
    W("A-lobby-S", "core", 13.703, 19.998, 18.052, 20.183), W("A-lobby-N", "core", 15.001, 26.363, 18.001, 26.603),
    # stairs A, service rooms between lifts and corridor
    W("A-stairs-W", "core", 20.651, 19.678, 20.901, 26.255), W("A-stairs-E", "core", 23.650, 17.572, 23.900, 26.255),
    W("A-stairs-S", "core", 20.651, 19.678, 23.900, 19.928), W("A-util-W", "core", 17.761, 17.572, 18.052, 20.808),
    W("A-corr-N", "core", 17.761, 17.572, 21.547, 17.862), W("A-util-E", "core", 21.200, 17.572, 21.450, 19.928),
    W("A-util-S", "partition", 17.761, 18.608, 21.450, 18.708), W("A-util-a", "partition", 18.251, 17.572, 18.351, 18.708),
    W("A-util-b", "partition", 19.438, 17.572, 19.588, 18.708), W("A-util-N", "partition", 18.001, 20.005, 20.901, 20.108),
    W("A-util-c", "partition", 19.056, 20.005, 19.206, 20.808), W("A-util-el", "partition", 20.901, 18.608, 21.000, 19.928),
    W("A-swc-W", "wc", 22.750, 17.572, 22.850, 19.928), W("A-swc-S", "partition", 22.750, 18.462, 23.900, 18.562),
    W("A-corr-NE", "core", 22.650, 17.572, 23.900, 17.862),
    # cupboards along the north side of the corridor, x 8.1-15.2
    W("A-cupN-front", "partition", 8.000, 17.572, 15.241, 17.712), W("A-cupN-W", "core", 8.100, 17.512, 8.300, 18.708),
    W("A-cupN-a", "partition", 11.300, 17.572, 11.400, 18.708), W("A-cupN-b", "partition", 12.200, 17.572, 12.300, 18.708),
    W("A-cupN-c", "partition", 13.736, 17.572, 13.836, 18.708), W("A-cupN-E", "core", 15.001, 17.572, 15.241, 18.708),
    # cupboards along the south side
    W("A-cupS-front", "partition", 8.000, 15.112, 15.091, 15.252), W("A-cupS-a", "partition", 9.350, 14.198, 9.450, 15.252),
    W("A-cupS-b", "partition", 11.545, 14.198, 11.651, 15.252), W("A-cupS-c", "partition", 12.250, 14.198, 12.350, 15.252),
    W("A-cupS-d", "partition", 12.950, 14.308, 13.050, 15.252), W("A-cupS-E", "core", 14.851, 14.308, 15.091, 15.252),
    # men's and accessible WC
    W("A-wcm-W", "core", 8.100, 9.706, 8.400, 15.312), W("A-wcm-N", "core", 8.100, 14.198, 13.000, 14.508),
    W("A-wcm-N2", "core", 12.884, 14.308, 15.091, 14.508), W("A-wcm-S", "core", 8.100, 10.492, 15.320, 10.742),
    W("A-wcm-E", "wc", 12.884, 12.884, 13.000, 14.508), W("A-wca-W", "wc", 12.080, 10.492, 12.180, 13.028),
    W("A-wca-N", "wc", 12.080, 12.884, 15.091, 12.978), W("A-wcm-step", "wc", 12.080, 12.884, 13.000, 13.028),
    W("A-wca-E", "core", 14.831, 10.492, 15.051, 12.978), W("A-niche-S", "partition", 14.831, 11.406, 15.291, 11.446),
    W("A-niche-E", "partition", 15.251, 10.492, 15.291, 11.446), W("A-wca-E2", "core", 15.051, 11.406, 15.091, 12.978),
    # women's WC and the shafts around it
    W("A-wcf-S", "core", 17.280, 10.492, 23.850, 10.752), W("A-wcf-W", "core", 17.310, 10.452, 17.450, 15.252),
    W("A-wcf-W2", "wc", 18.050, 10.492, 18.170, 12.665), W("A-wcf-W3", "wc", 17.310, 12.542, 18.170, 12.665),
    W("A-wcf-W4", "wc", 17.310, 13.642, 18.270, 13.762), W("A-wcf-NW", "core", 18.050, 13.642, 18.250, 15.252),
    W("A-wcf-N", "core", 18.050, 13.942, 23.850, 14.262), W("A-wcf-E", "core", 23.550, 9.706, 23.850, 15.679),
    W("A-shaftS-front", "partition", 17.310, 15.112, 23.850, 15.252), W("A-shaftS-a", "partition", 17.310, 14.662, 18.250, 14.762),
    W("A-shaftS-b", "partition", 19.350, 13.942, 19.550, 15.252), W("A-shaftS-c", "partition", 22.900, 13.942, 23.000, 15.252),
]
SOLIDS_A = [  # concrete pieces that are not straight walls
    B("A-stub-SW", "core", 14.851, 9.706, 15.291, 10.742), B("A-stub-SE", "core", 23.494, 9.706, 23.894, 10.706),
    B("A-jamb-stair-W", "core", 21.200, 19.678, 21.547, 19.928), B("A-jamb-stair-E", "core", 22.650, 19.678, 22.850, 19.928),
]
DOORS_A = [
    D("A-d-shelter-W", "shelter", "A-shelter-doorW", (9.3205, 19.308), .910, (9.203, 18.815), (8.215, 18.818)),
    D("A-d-shelter-E", "shelter", "A-shelter-doorE", (13.826, 19.308), .910, (13.951, 18.818), (14.931, 18.818)),
    D("A-d-lobby-S", "double", "A-lobby-S", (16.501, 20.0905), 1.800, (15.627, 20.165), (15.651, 21.038), (17.371, 20.167), (17.350, 21.038)),
    D("A-d-lobby-N", "double", "A-lobby-N", (16.501, 26.483), 1.800, (15.630, 26.374), (15.651, 25.503), (17.374, 26.376), (17.350, 25.503)),
    D("A-d-util", "single", "A-util-W", (17.9065, 19.358), 1.100, (17.801, 18.850), (16.786, 18.850)),
    D("A-d-stairs", "single", "A-stairs-S", (22.0985, 19.803), 1.103, (21.540, 19.928), (21.630, 20.940)),
    D("A-d-swc", "double", "A-swc-W", (22.800, 19.178), .800, (22.750, 18.778), (22.351, 18.778), (22.750, 19.578), (22.351, 19.578), h=H_WC),
    cup("A-d-util-a", "A-util-S", 18.438, 19.438, 18.708, 1, yc=18.658), cup("A-d-util-b", "A-util-S", 19.641, 20.841, 18.708, 1, yc=18.658),
    cup("A-d-util-c", "A-util-N", 18.056, 19.056, 20.008, -1, yc=20.0565), cup("A-d-util-d", "A-util-N", 19.411, 20.611, 20.008, -1, yc=20.0565),
    D("A-d-util-el", "double", "A-util-el", (20.950, 19.218), .400, (20.901, 19.018), (20.701, 19.018), (20.901, 19.418), (20.701, 19.418), h=H_CUP, leaf="cupboard"),
    cup("A-d-cupNE", "A-corr-NE", 22.850, 23.650, 17.612, -1, yc=17.717),
    cup("A-d-cupN-a", "A-cupN-front", 12.380, 13.580, 17.612, -1, yc=17.642), cup("A-d-cupN-b", "A-cupN-front", 13.851, 14.851, 17.612, -1, yc=17.642),
    cup("A-d-cupS-a", "A-cupS-front", 9.550, 10.545, 15.212, 1, yc=15.182), cup("A-d-cupS-b", "A-cupS-front", 10.545, 11.540, 15.212, 1, yc=15.182),
    cup("A-d-cupS-c", "A-cupS-front", 12.350, 12.950, 15.212, 1, yc=15.182), cup("A-d-cupS-d", "A-cupS-front", 13.051, 13.951, 15.212, 1, yc=15.182),
    cup("A-d-cupS-e", "A-cupS-front", 13.951, 14.850, 15.212, 1, yc=15.182), cup("A-d-shaftS", "A-shaftS-front", 17.450, 18.050, 15.212, 1, yc=15.182),
    D("A-d-wcm", "wc", "A-wcm-E", (12.942, 13.638), .900, (12.843, 14.043), (12.015, 14.038), h=H_OFF, leaf="door"),
    D("A-d-wca", "wc", "A-wca-N", (13.930, 12.931), 1.000, (13.475, 13.035), (13.480, 13.963), h=H_OFF, leaf="door"),
    D("A-d-wcf", "wc", "A-wcf-W", (17.380, 13.132), .900, (17.508, 13.537), (18.336, 13.532), h=H_OFF, leaf="door"),
]
# The corridor opens to the stair lobby between A-corr-N and A-corr-NE (x 21.547-22.650) without any door leaf.

# ------------------------------------------------------------------------------------------------------------ small core B
WALLS_B = [
    W("B-N", "core", 40.653, 15.309, 51.929, 15.559), W("B-W", "core", 40.653, 9.282, 40.903, 15.559), W("B-W2", "core", 40.903, 12.557, 40.943, 15.309),
    W("B-lift-front", "core", 40.653, 12.557, 43.848, 12.758), W("B-lift-lobby-E", "core", 43.353, 12.557, 43.603, 15.559),
    W("B-shelter-W", "mamad", 43.503, 9.282, 43.753, 12.758), W("B-shelter-N", "mamad", 43.503, 12.510, 51.104, 12.758),
    W("B-shelter-S", "mamad", 40.653, 9.282, 51.929, 9.528), W("B-shelter-E", "mamad", 50.854, 9.282, 51.104, 12.758),
    W("B-stairs-W", "core", 44.954, 12.510, 45.204, 15.559), W("B-shaft-N", "core", 50.279, 13.259, 51.929, 13.509),
    W("B-shaft-W", "core", 50.279, 12.510, 50.529, 13.509), W("B-E", "core", 51.679, 9.282, 51.929, 15.559),
    # service cupboards north of the corridor
    W("B-cup-N", "partition", 40.391, 18.639, 49.201, 18.839), W("B-cup-front", "partition", 40.741, 17.639, 49.701, 17.739),
    W("B-cup-a", "partition", 41.991, 17.639, 42.091, 18.839), W("B-cup-b", "partition", 42.591, 17.639, 42.691, 18.839),
    W("B-cup-c", "partition", 43.243, 17.639, 43.343, 18.839), W("B-cup-d", "partition", 43.891, 17.639, 43.991, 18.839),
    W("B-cup-e", "partition", 44.691, 17.639, 44.791, 18.839), W("B-cup-f", "partition", 45.391, 17.639, 45.491, 18.839),
    W("B-cup-g", "partition", 46.191, 17.639, 46.291, 18.839),
]
SOLIDS_B = [
    dict(id="B-col-W", kind="core", note="column 0.60 x 1.10 built into the cupboard wall", poly=[[40.391, 17.821], [40.741, 17.821], [40.741, 17.639], [40.991, 17.639], [40.991, 18.921], [40.391, 18.921]]),
    dict(id="B-col-E", kind="core", note="column 0.60 x 1.10 built into the cupboard wall", poly=[[48.601, 17.639], [48.851, 17.639], [48.851, 17.821], [49.201, 17.821], [49.201, 18.921], [48.601, 18.921]]),
]
DOORS_B = [
    D("B-d-liftlobby", "single", "B-N", (41.682, 15.434), 1.092, (41.118, 15.309), (41.208, 14.297)),
    D("B-d-shelterlobby", "single", "B-N", (44.108, 15.434), 1.092, (44.664, 15.309), (44.574, 14.297)),
    D("B-d-stairs", "single", "B-N", (51.102, 15.434), 1.155, (51.664, 15.309), (51.574, 14.297)),
    D("B-d-shelter-N", "shelter", "B-shelter-N", (44.303, 12.634), .910, (43.814, 12.759), (43.814, 13.739)),
    D("B-d-shelter-S", "shelter", "B-shelter-S", (50.204, 9.405), .910, (50.693, 9.279), (50.694, 8.300)),
]


# ------------------------------------------------------------------------------------------------- the same cores on floors 2-10
# Floor 1 has 40 mm of cladding on the lobby side of the concrete; upstairs it is missing and the cupboards are divided differently.
UP_WALLS = {                                 # id: new rectangle, None = does not exist upstairs
    "A-lift-W": (15.001, 20.038, 15.201, 26.603), "A-lift-E": (17.801, 17.612, 18.001, 26.603), "A-lift-E-mid": (17.801, 23.308, 20.901, 23.508),
    "A-lift-E-S": (17.801, 20.608, 20.901, 20.808), "A-core-N": (17.801, 26.007, 23.900, 26.255), "A-lobby-S": (13.703, 20.038, 18.051, 20.138),
    "A-lobby-N": (15.001, 26.403, 18.001, 26.603), "A-stairs-E": (23.650, 17.612, 23.900, 26.255), "A-util-W": (17.801, 17.612, 18.051, 20.808),
    "A-corr-N": (17.801, 17.612, 21.547, 17.862), "A-util-E": (21.200, 17.612, 21.450, 19.928), "A-util-S": (17.801, 18.612, 21.450, 18.712), "A-util-a": None,
    "A-util-b": (19.451, 17.612, 19.601, 18.712), "A-util-N": (18.001, 20.012, 20.901, 20.112), "A-util-c": (19.061, 20.012, 19.211, 20.808), "A-util-el": None,
    "A-swc-W": (22.750, 17.612, 22.850, 19.928), "A-corr-NE": (22.650, 17.612, 23.900, 17.862),
    "A-shelter-SW": (8.100, 20.037, 9.443, 20.288), "A-shelter-N": (8.100, 26.005, 15.201, 26.255), "A-shelter-S": (8.100, 18.458, 15.201, 18.708), "A-shelter-NE": (12.001, 20.558, 15.201, 20.808),
    "A-cupN-front": (8.100, 17.612, 15.201, 17.712), "A-cupN-a": (11.300, 17.612, 11.400, 18.708), "A-cupN-b": (12.200, 17.612, 12.300, 18.708),
    "A-cupN-c": (13.736, 17.612, 13.836, 18.708), "A-cupN-E": (15.001, 17.612, 15.201, 18.708),
    "A-cupS-front": (8.000, 15.112, 15.051, 15.212), "A-cupS-a": (9.350, 14.198, 9.450, 15.212), "A-cupS-b": (11.545, 14.198, 11.651, 15.212),
    "A-cupS-c": (12.250, 14.198, 12.350, 15.212), "A-cupS-d": (12.950, 14.308, 13.050, 15.212), "A-cupS-E": (14.851, 14.308, 15.051, 15.212),
    "A-wcm-N2": (12.884, 14.308, 15.051, 14.508), "A-wcm-S": (8.100, 10.492, 15.151, 10.742), "A-wca-N": (12.080, 12.884, 15.051, 12.978),
    "A-wca-E": (14.851, 10.492, 15.051, 12.978), "A-niche-S": None, "A-niche-E": None, "A-wca-E2": None,
    "A-wcf-S": (17.350, 10.492, 23.850, 10.752), "A-wcf-W": (17.350, 10.492, 17.450, 15.212), "A-wcf-W3": (17.350, 12.542, 18.170, 12.665),
    "A-wcf-W4": (17.350, 13.642, 18.270, 13.762), "A-wcf-NW": (18.050, 13.642, 18.250, 15.212), "A-wcf-E": (23.550, 9.706, 23.850, 15.212),
    "A-shaftS-front": (17.350, 15.112, 23.850, 15.212), "A-shaftS-a": (17.350, 14.662, 18.250, 14.762), "A-shaftS-b": (19.350, 13.942, 19.550, 15.212),
    "A-shaftS-c": (22.900, 13.942, 23.000, 15.212),
    "B-W2": None, "B-cup-front": (40.741, 17.639, 48.851, 17.739), "B-cup-a": (41.991, 17.639, 42.091, 18.839), "B-cup-b": (42.791, 17.639, 42.891, 18.839),
    "B-cup-c": (44.091, 17.639, 44.191, 18.839), "B-cup-d": (44.791, 17.639, 44.891, 18.839), "B-cup-e": (45.591, 17.639, 45.691, 18.839),
    "B-cup-f": (46.191, 17.639, 46.291, 18.839), "B-cup-g": None,
}
UP_WALLS_NEW = [W("A-util-d", "partition", 18.361, 20.012, 18.461, 20.808), W("A-cupN-W2", "core", 8.100, 17.512, 8.420, 17.712)]


def upper(walls):
    """floor-1 core walls -> floors 2-10"""
    out = []
    for w in walls:
        r = UP_WALLS.get(w["id"], w)
        if r is None:
            continue
        if r is not w:
            keep = {k: v for k, v in w.items() if k not in ("id", "kind", "a", "b", "t", "office")}
            r = W(w["id"], w["kind"], *r, "H" if abs(w["a"][1] - w["b"][1]) < 1e-9 else "V", **keep)
        out.append(dict(r))
    return out


def _side(id, wall, xc, face, y0, y1, s, **k):
    """pair of leaves in a vertical wall, face at x = face, opening to side s (+1 = +x)"""
    r = (y1 - y0) / 2
    return D(id, "double", wall, (xc, (y0 + y1) / 2), round(y1 - y0, 3), (face, y0), (face + s * r, y0), (face, y1), (face + s * r, y1), **k)


_UP_DOORS = [
    D("A-d-util", "single", "A-util-W", (17.926, 19.358), 1.100, (17.801, 18.850), (16.786, 18.850)),
    _side("A-d-swc", "A-swc-W", 22.800, 22.750, 18.800, 19.560, -1, h=H_WC), _side("A-d-util-7", "A-swc-W", 22.800, 22.750, 17.900, 18.460, -1, h=H_CUP, leaf="cupboard"),
    cup("A-d-util-a", "A-util-S", 18.151, 19.351, 18.712, 1, yc=18.662), cup("A-d-util-b", "A-util-S", 19.751, 20.951, 18.712, 1, yc=18.662),
    cup("A-d-util-c", "A-util-N", 18.461, 19.061, 20.012, -1, yc=20.062), cup("A-d-util-d", "A-util-N", 19.416, 20.616, 20.012, -1, yc=20.062),
    cup("A-d-util-8", "A-lobby-S", 13.980, 14.850, 20.038, -1, yc=20.088),
] + [cup(f"A-d-cupN-{i}", "A-cupN-front", a, b, 17.612, -1, yc=17.662) for i, (a, b) in enumerate(((8.42, 9.30), (9.30, 10.30), (10.30, 11.30), (11.40, 12.20), (12.38, 13.58), (13.85, 14.85)), 1)] + \
    [cup(f"A-d-cupS-{i}", "A-cupS-front", a, b, 15.212, 1, yc=15.162) for i, (a, b) in enumerate(((8.40, 9.30), (9.55, 10.55), (10.55, 11.54), (11.65, 12.25), (12.35, 12.95), (13.05, 13.95), (13.95, 14.85)), 1)] + \
    [cup(f"B-d-cup-{i}", "B-cup-front", a, b, 17.639, -1, yc=17.689) for i, (a, b) in enumerate(
    ((40.991, 41.991), (42.091, 42.791), (42.991, 43.991), (44.191, 44.791), (44.941, 45.541), (45.691, 46.191), (46.391, 47.391), (47.391, 48.391)), 1)]
UP_DOORS = [dict(d) for d in DOORS_A if not any(d["id"].startswith(p) for p in ("A-d-util", "A-d-cup", "A-d-swc", "A-d-shaftS"))] + _UP_DOORS + DOORS_B
UP_SOLIDS = [s for s in SOLIDS_A if s["id"] != "A-stub-SW"] + SOLIDS_B


# ------------------------------------------------------------------------------------------------- the core as page 22 draws it
# Floors 6-10 show an earlier state of the core: other lobby doors, cupboards of the small core closed, plainer toilets.  Raster, +-2 cm.
L6_WALLS = {
    "A-lift-W": (15.001, 19.800, 15.201, 26.885), "A-lift-E": (17.801, 17.612, 18.001, 26.885), "A-lobby-N": (15.001, 26.685, 18.001, 26.885),
    "A-lobby-S": (15.001, 19.910, 18.051, 20.010), "A-wcm-E": (13.025, 12.912, 13.128, 14.508), "A-wcm-step": None, "A-wca-N": (12.080, 12.912, 15.051, 13.009),
    "A-wcm-N": (8.100, 14.308, 13.128, 14.508), "A-wcf-N": (18.050, 14.068, 23.850, 14.268), "A-wca-duct": (12.180, 10.742, 12.320, 12.912),
    "B-lift-lobby-E": (43.503, 12.557, 43.753, 15.559), "B-stairs-W": (44.850, 12.510, 45.050, 15.559), "B-shelter-N": (43.503, 12.510, 51.929, 12.758),
    "B-shaft-N": None, "B-shaft-W": None, "B-stairs-E": (50.279, 12.758, 50.529, 15.309),
    "A-shelter-W": (8.100, 19.880, 8.350, 26.255), "A-shelter-SW": (8.100, 19.880, 9.445, 20.120), "A-shelter-doorW": (9.198, 18.458, 9.445, 20.120),
    "A-cupS-a": (9.350, 14.308, 9.450, 15.212), "A-cupS-b": (11.545, 14.308, 11.651, 15.212), "A-cupS-c": (12.250, 14.308, 12.350, 15.212),
    "A-shaftS-b": (19.350, 14.068, 19.550, 15.212), "A-shaftS-c": (22.900, 14.068, 23.000, 15.212),
}
L6_WALLS_NEW = [
    W("A-util-8-front", "partition", 13.703, 19.800, 15.201, 19.900), W("A-lift-shaftW-mid2", "shaft", 12.001, 21.412, 12.901, 21.505),
    W("A-pass-N", "partition", 14.851, 15.112, 17.450, 15.212), W("A-pass-S", "partition", 14.851, 10.492, 17.450, 10.742),
    W("A-corr-W", "core", 23.620, 15.112, 23.850, 17.862),
]


def core6(walls):
    """walls of floors 2-5 -> floors 6-10"""
    out = []
    for w in walls:
        r = L6_WALLS.get(w["id"], w)
        if r is None:
            continue
        if r is not w:
            keep = {k: v for k, v in w.items() if k not in ("id", "kind", "a", "b", "t", "office", "note")}
            r = W(w["id"], w["kind"], *r, "V" if w["id"] == "A-wca-duct" else "H" if abs(w["a"][1] - w["b"][1]) < 1e-9 else "V", **keep)
        out.append(dict(r))
    return out + [dict(w) for w in L6_WALLS_NEW]


L6_DOORS_DROP = ("A-d-cupS-1", "B-d-cup-", "C-d-lob")
L6_DOORS = [
    D("A-d-shelter-W", "shelter", "A-shelter-doorW", (9.3215, 19.315), .800, (9.198, 18.900), (8.330, 18.900)),
    D("A-d-shelter-E", "shelter", "A-shelter-doorE", (13.826, 19.270), .800, (13.951, 18.870), (14.821, 18.870)),
    D("A-d-lobby-S", "double", "A-lobby-S", (16.4375, 19.960), 1.345, (15.765, 20.010), (15.765, 20.440), (17.110, 20.010), (17.110, 20.925), note="unequal leaves 0.43 + 0.92"),
    D("A-d-lobby-N", "double", "A-lobby-N", (16.490, 26.785), 1.740, (15.620, 26.685), (15.620, 25.815), (17.360, 26.685), (17.360, 25.815)),
    D("A-d-util", "single", "A-util-W", (17.926, 19.335), .930, (18.051, 19.800), (18.981, 19.800)),
    cup("A-d-util-8", "A-util-8-front", 14.000, 14.840, 19.800, -1, yc=19.850), cup("A-d-cupN-1", "A-cupN-front", 8.300, 9.300, 17.612, -1, yc=17.662),
    D("A-d-wcm", "wc", "A-wcm-E", (13.0765, 13.675), .950, (13.025, 14.150), (12.075, 14.150), h=H_OFF, leaf="door"),
    D("A-d-wca", "wc", "A-wca-N", (13.905, 12.9605), .920, (13.445, 13.009), (13.445, 13.929), h=H_OFF, leaf="door"),
    D("A-d-pass-N", "double", "A-pass-N", (16.190, 15.162), 1.720, (15.330, 15.112), (15.330, 14.252), (17.050, 15.112), (17.050, 14.252)),
    D("A-d-pass-S", "double", "A-pass-S", (16.190, 10.617), 1.720, (15.330, 10.742), (15.330, 11.602), (17.050, 10.742), (17.050, 11.602)),
    _side("A-d-corr-W", "A-corr-W", 23.735, 23.620, 15.550, 17.300, -1),
    D("B-d-liftlobby", "single", "B-N", (41.670, 15.434), 1.200, (41.070, 15.309), (41.070, 14.109)),
    D("B-d-shelterlobby", "single", "B-N", (44.260, 15.434), 1.000, (43.760, 15.309), (43.760, 14.370)),
    D("B-d-stairs", "single", "B-N", (51.085, 15.434), .930, (51.550, 15.309), (51.550, 14.379)),
    D("B-d-stairs2", "single", "B-stairs-E", (50.404, 13.385), .970, (50.529, 12.900), (51.499, 12.900)),
]
# The wall between stairs B and their lobby is drawn on floors 2, 3 and 5 without any opening; a door has to be there.
UP_STAIRS_E = W("B-stairs-E", "core", 50.279, 13.259, 50.529, 15.309, note="drawn without a door on pages 18, 19 and 21")
UP_STAIRS_E_DOOR = D("B-d-stairs2", "single", "B-stairs-E", (50.404, 14.100), .950, (50.529, 13.625), (51.479, 13.625), assumed=True,
                     note="not drawn: placed like the door that page 22 shows in this wall")

# lifts: shaft (inside of the concrete), car, door line in the landing face
LIFTS = [  # use lifts(up) and lift_doors(up)
    dict(id="E1", shaft=[[12.251, 23.308], [15.001, 23.308], [15.001, 26.005], [12.251, 26.005]], car=[[12.501, 23.505], [14.901, 23.505], [14.901, 25.905], [12.501, 25.905]],
         door=[[15.241, 23.955], [15.241, 25.455]], wall="A-lift-W"),
    dict(id="E2", shaft=[[12.901, 20.808], [15.001, 20.808], [15.001, 23.308], [12.901, 23.308]], car=[[13.301, 20.908], [14.901, 20.908], [14.901, 22.908], [13.301, 22.908]],
         door=[[15.241, 21.158], [15.241, 22.658]], wall="A-lift-W"),
    dict(id="E3", shaft=[[18.001, 23.508], [20.651, 23.508], [20.651, 26.007], [18.001, 26.007]], car=[[18.101, 23.508], [20.501, 23.508], [20.501, 25.905], [18.101, 25.905]],
         door=[[17.761, 25.455], [17.761, 23.955]], wall="A-lift-E"),
    dict(id="E4", shaft=[[18.001, 20.808], [20.001, 20.808], [20.001, 23.308], [18.001, 23.308]], car=[[18.101, 20.908], [19.701, 20.908], [19.701, 22.908], [18.101, 22.908]],
         door=[[17.761, 22.658], [17.761, 21.158]], wall="A-lift-E"),
    dict(id="E5", shaft=[[40.903, 9.528], [43.503, 9.528], [43.503, 12.557], [40.903, 12.557]], car=[[41.003, 10.059], [43.403, 10.059], [43.403, 12.459], [41.003, 12.459]],
         door=[[42.953, 12.758], [41.453, 12.758]], wall="B-lift-front"),
]
# service shafts (vertical, open through every floor)
SHAFTS = {
    "S1": [12.251, 20.808, 12.701, 21.917], "S2": [12.251, 22.017, 12.701, 23.108], "S3": [20.201, 20.808, 20.651, 23.308],
    "S4": [51.104, 9.528, 51.679, 13.259], "S5": [17.450, 10.752, 18.050, 12.542],
}


def lifts(up=False):
    """elevators; upstairs the landing face is the bare concrete, 40 mm behind the cladding of floor 1"""
    out = []
    for e in LIFTS:
        e = dict(e, door=[list(p) for p in e["door"]])
        if up and e["wall"] != "B-lift-front":
            for p in e["door"]:
                p[0] = 15.201 if e["wall"] == "A-lift-W" else 17.801
        out.append(e)
    return out


def lift_doors(up=False):
    out, d = [], .02 if up else 0
    for e in LIFTS:
        (x0, y0), (x1, y1) = e["door"]
        w = abs(x1 - x0) + abs(y1 - y0)
        c = {"A-lift-W": (15.121 - d, (y0 + y1) / 2), "A-lift-E": (17.881 + d, (y0 + y1) / 2), "B-lift-front": ((x0 + x1) / 2, 12.6575)}[e["wall"]]
        out.append(D("d-" + e["id"], "elevator", e["wall"], c, round(w, 3), lift=e["id"]))
    return out


# ------------------------------------------------------------------------------------------------- toilets: cubicles, low walls
H_CUB = 2.05                                 # cubicle partitions, h = own height of a wall that does not reach the ceiling
H_DUCT = 1.15                                # boxed-in cisterns behind the pans (drawn 0.14-0.15 deep, height assumed)


def _cubicles():
    w, d = [], []
    # men: 4 cubicles, women: 6; front frame at y 12.37-12.38, side panels 20 mm
    for pre, xs, x0, x1, hinges in (
            ("A-wcm", (9.310, 10.230, 11.150), 8.400, 12.080, (8.512, 9.422, 10.347, 11.277)),
            ("A-wcf", (19.050, 19.950, 20.850, 21.750, 22.650), 18.170, 23.550, (18.240, 19.140, 20.040, 20.940, 21.840, 22.740))):
        w.append(W(pre + "-cub-front", "wc", x0, 12.362, x1, 12.382, h=H_CUB, cubicle=True))
        w += [W(f"{pre}-cub-{i + 1}", "wc", x - .01, 10.892, x + .01, 12.382, "V", h=H_CUB, cubicle=True) for i, x in enumerate(xs)]
        d += [D(f"{pre}-d-cub-{i + 1}", "wc", pre + "-cub-front", (h + .384, 12.372), .768, (h, 12.372), (h, 11.604), leaf="cubicle", h=2.0) for i, h in enumerate(hinges)]
    w += [W("A-wcm-duct", "wc", 8.400, 10.742, 12.080, 10.892, h=H_DUCT), W("A-wca-duct", "wc", 12.180, 10.742, 13.648, 10.892, h=H_DUCT),
          W("A-wcf-duct", "wc", 18.170, 10.752, 23.550, 10.892, h=H_DUCT), W("A-swc-duct", "wc", 22.850, 18.562, 23.650, 18.712, h=H_DUCT)]
    return w, d


CUB_W, CUB_D = _cubicles()


def I(id, x, y, rot, **k):
    return dict(id=id, p=[x, y], rot=rot, **k)


# drawn sanitary fixtures; `room` tells where they belong, `assumed` marks what the plan does not show
FIX_WC = [I("wc_pan", x, 11.167, 0, room="A-wcm") for x in (8.850, 9.770, 10.690, 11.610)] + \
         [I("wc_pan", x, 11.167, 0, room="A-wcf") for x in (18.600, 19.500, 20.400, 21.295, 22.200, 23.100)] + \
         [I("basin_counter", x, 13.978, 180, wd=[.804, .44], room="A-wcm") for x in (9.186, 9.990, 10.794)] + \
         [I("basin_counter", x, 13.722, 180, wd=[.791, .44], room="A-wcf") for x in (19.854, 20.644, 21.439, 22.234, 23.017)] + \
         [I("mirror_wall", x, 14.183, 180, wd=[.804, .03], room="A-wcm", assumed=True) for x in (9.186, 9.990, 10.794)] + \
         [I("mirror_wall", x, 13.927, 180, wd=[.791, .03], room="A-wcf", assumed=True) for x in (19.854, 20.644, 21.439, 22.234, 23.017)] + \
         [I("hand_dryer", 11.651, 14.123, 180, wd=[.40, .15], room="A-wcm"), I("hand_dryer", 18.717, 13.867, 180, wd=[.40, .15], room="A-wcf"),
          I("wc_pan", 13.211, 11.247, 0, wd=[.37, .70], room="A-wca"), I("grab_bars", 13.221, 11.256, 0, wd=[.76, .64], room="A-wca"),
          I("basin_acc", 14.606, 12.340, 90, room="A-wca"), I("wc_pan", 23.250, 18.987, 0, room="A-swc")]
# floors 2-5: longer counters, no hand dryers drawn (kept, assumed)
FIX_WC_UP = [dict(f, assumed=True, p=[11.860, 14.123] if f["room"] == "A-wcm" else f["p"]) if f["id"] == "hand_dryer" else f for f in FIX_WC]
SYM_BOX = [dict(name="riser_box", room="A-cupS-1", poly=[[x, 14.508], [x + .32, 14.508], [x + .32, 14.728], [x, 14.728]], note="black box symbol, not identified") for x in (8.405, 9.022)]
# floors 6-10: plain counters without basins (basins assumed as on the floors below), accessible toilet on the west wall
FIX_WC6 = [f for f in FIX_WC if f["id"] in ("wc_pan",) and f["room"] != "A-wca"] + \
          [I("basin_counter", x, 14.088, 180, wd=[.804, .44], room="A-wcm", assumed=True) for x in (9.186, 9.990, 10.794)] + \
          [I("basin_counter", x, 13.848, 180, wd=[.791, .44], room="A-wcf", assumed=True) for x in (19.854, 20.644, 21.439, 22.234, 23.017)] + \
          [I("mirror_wall", x, 14.293, 180, wd=[.804, .03], room="A-wcm", assumed=True) for x in (9.186, 9.990, 10.794)] + \
          [I("mirror_wall", x, 14.053, 180, wd=[.791, .03], room="A-wcf", assumed=True) for x in (19.854, 20.644, 21.439, 22.234, 23.017)] + \
          [I("hand_dryer", 11.750, 14.233, 180, wd=[.40, .15], room="A-wcm", assumed=True), I("hand_dryer", 18.717, 13.993, 180, wd=[.40, .15], room="A-wcf", assumed=True),
           I("wc_pan", 12.665, 11.200, 270, wd=[.37, .67], room="A-wca"), I("grab_bars", 12.665, 11.200, 270, wd=[.76, .64], room="A-wca"), I("basin_acc", 13.500, 10.940, 0, room="A-wca")]
SYM_WC6 = [
    dict(name="vanity_counter", room="A-wcm", poly=[[8.400, 13.820], [11.500, 13.820], [11.500, 14.308], [8.400, 14.308]]),
    dict(name="vanity_counter", room="A-wcf", poly=[[18.250, 13.670], [23.550, 13.670], [23.550, 14.068], [18.250, 14.068]]),
    dict(name="grab_bar", room="A-wca", poly=[[12.330, 11.530], [13.010, 11.530], [13.010, 11.570], [12.330, 11.570]]),
    dict(name="grab_bar", room="A-wca", poly=[[12.600, 10.770], [13.220, 10.770], [13.220, 10.840], [12.600, 10.840]]),
]
# drawn objects without a catalogue id (outline in B)
SYM_WC = [
    dict(name="vanity_counter", room="A-wcm", poly=[[8.420, 13.738], [11.320, 13.738], [11.320, 14.178], [8.420, 14.178]]),
    dict(name="vanity_counter", room="A-wcf", poly=[[19.231, 13.492], [23.530, 13.492], [23.530, 13.932], [19.231, 13.932]]),
    dict(name="shower_tray", room="A-wca", poly=[[13.648, 10.762], [14.831, 10.762], [14.831, 11.942], [13.648, 11.942]]),
    dict(name="shower_seat", room="A-wca", poly=[[14.420, 11.010], [14.775, 11.010], [14.775, 11.425], [14.420, 11.425]]),
    dict(name="grab_bar", room="A-wca", poly=[[14.110, 11.594], [14.808, 11.594], [14.808, 11.631], [14.110, 11.631]]),
    dict(name="grab_bar", room="A-wca", poly=[[13.920, 10.807], [14.536, 10.807], [14.536, 10.837], [13.920, 10.837]]),
    dict(name="grab_bar", room="A-wca", poly=[[12.245, 11.996], [12.275, 11.996], [12.275, 12.612], [12.245, 12.612]]),
    dict(name="folding_changing_table", room="A-wca", poly=[[12.200, 11.669], [12.900, 11.669], [12.900, 12.873], [12.200, 12.873]]),
]
SYM_WC_UP = [
    dict(name="vanity_counter", room="A-wcm", poly=[[8.400, 13.715], [11.650, 13.715], [11.650, 14.198], [8.400, 14.198]]),
    dict(name="vanity_counter", room="A-wcf", poly=[[19.338, 13.465], [23.550, 13.465], [23.550, 13.942], [19.338, 13.942]]),
] + SYM_WC[2:]


def _wc_box(room, x, y, pan, w=.900, d=.892):
    return dict(name="emergency_toilet", room=room, poly=[[x, y], [round(x + w, 3), y], [round(x + w, 3), round(y + d, 3)], [x, round(y + d, 3)]], pan=pan, rot=180)


_WC_SH = {"A2": [_wc_box("A-shelter", 11.091, 25.090, [11.541, 25.502], d=.900), _wc_box("A-shelter", 11.091, 24.190, [11.541, 24.602], d=.900)],
          "A1": [_wc_box("A-shelter", 11.101, 24.710, [11.575, 25.130], d=.900)],
          "B2": [_wc_box("B-shelter", 49.054, 11.614, [49.504, 12.025]), _wc_box("B-shelter", 49.954, 11.614, [50.404, 12.025]),
                 dict(name="grab_bar", room="B-shelter", poly=[[49.140, 12.415], [49.770, 12.415], [49.770, 12.445], [49.140, 12.445]])],
          "B1": [_wc_box("B-shelter", 49.954, 11.614, [50.404, 12.025])]}
_BATTEN = [dict(name="ceiling_batten", room="A-shelter", poly=[[10.101, y], [11.301, y], [11.301, y + .05], [10.101, y + .05]]) for y in (20.992, 23.492)]


def _sleeve(y):
    return dict(name="vent_sleeve", room="A-shelter", poly=[[13.560, y - .175], [14.010, y - .175], [14.010, y + .175], [13.560, y + .175]],
                note="air pipe 0.20 with two flanges 0.35 through the wall at the shelter door, height not drawn")


def _meeting(room, cx, cy, rot):
    """meeting table 2.80 x 1.10 with 10 chairs; chair centres as found on the pages"""
    a = [(-.946, -.546, 0), (-.351, -.546, 0), (.247, -.546, 0), (.839, -.546, 0), (-.928, .546, 180), (-.333, .546, 180), (.262, .546, 180), (.860, .546, 180), (-1.360, .005, 270), (1.360, -.010, 90)]
    t = lambda x, y: {0: (cx + x, cy + y), 90: (cx - y, cy + x), 180: (cx - x, cy - y), 270: (cx + y, cy - x)}[rot]
    return [I("table_meeting", cx, cy, rot, wd=[2.80, 1.10], room=room)] + [I("chair_meeting", *(round(v, 3) for v in t(x, y)), (r + rot) % 360, room=room) for x, y, r in a]


def shelter(level):
    """(fixtures, symbols) of the two shelters, page by page"""
    sym = {"L01": _WC_SH["A2"] + _BATTEN + _WC_SH["B2"], "L02": _WC_SH["A2"] + _WC_SH["B1"], "L03": _WC_SH["A2"] + _WC_SH["B2"], "L04": _WC_SH["A2"] + _WC_SH["B2"],
           "L05": _WC_SH["A1"] + _WC_SH["B2"], "L06": []}[level] + {"L01": [], "L06": [_sleeve(19.070), _sleeve(19.470)]}.get(level, [_sleeve(19.080)])
    fix = {"L02": _meeting("A-shelter", 10.302, 22.750, 270) + _meeting("B-shelter", 47.402, 10.948, 180)}
    fix["L03"] = fix["L05"] = _meeting("A-shelter", 9.998, 23.070, 90) + _meeting("B-shelter", 46.660, 10.886, 0)
    return fix.get(level, []), sym


# ------------------------------------------------------------------------------------------------------------------ stairs
def flight(axis, a0, a1, edges, up):
    """one straight flight: nosing lines in walking order (upwards); axis 'y' = it runs along y between x = a0..a1"""
    t = [[[a0, e], [a1, e]] if axis == "y" else [[e, a0], [e, a1]] for e in edges]
    return dict(treads=t, up=up, risers=len(edges), going=.28, width=round(a1 - a0, 3))


def seq(a, d, n):
    return [round(a + d * i, 3) for i in range(n)]


# Stairs A: going 0.28, up along +y in the west flight, half landing, back along -y in the east flight, which arrives at the
# floor at y 21.427.  Floor 1 draws 12 + 12 = 24 risers (158 mm), floors 2-6 draw 11 + 12 = 23 (165 mm).
# The nosing is the line towards the lower side, the riser face lies 20 mm behind it.
STAIR_A = dict(
    id="A-stairs", poly=[[20.901, 19.928], [23.650, 19.928], [23.650, 26.007], [20.901, 26.007]], risers=24, direction_up=[0, 1],
    flights=[flight("y", 20.901, 22.101, seq(21.707, .28, 11) + [24.768], [0, 1]), flight("y", 22.450, 23.650, seq(24.507, -.28, 12), [0, -1])],
    landing=[[20.901, 24.768], [23.650, 24.768], [23.650, 26.007], [20.901, 26.007]], well=[[22.101, 21.707], [22.450, 21.707], [22.450, 24.768], [22.101, 24.768]],
    rails=[[[20.976, 21.407], [20.976, 25.931], [23.575, 25.931], [23.575, 21.108]], [[22.180, 21.707], [22.180, 24.688], [22.371, 24.688], [22.371, 21.427]]])
# Stairs B: 2 x 11 risers, going 0.28: up along -x in the south flight, half landing at the west wall, back along +x.
STAIR_B = dict(
    id="B-stairs", poly=[[45.204, 12.758], [50.279, 12.758], [50.279, 13.509], [51.679, 13.509], [51.679, 15.309], [45.204, 15.309]], risers=22, direction_up=[-1, 0],
    flights=[flight("x", 12.758, 13.960, seq(49.079, -.28, 11), [-1, 0]), flight("x", 14.109, 15.309, seq(46.291, .28, 11), [1, 0])],
    landing=[[45.204, 12.758], [46.279, 12.758], [46.291, 15.309], [45.204, 15.309]], well=[[46.279, 13.960], [49.079, 13.960], [49.091, 14.109], [46.291, 14.109]],
    rails=[[[49.079, 14.010], [46.350, 14.010], [46.350, 14.060], [49.091, 14.060]]])
# The same stairs on pages 18-21: west flight one riser shorter, handrails drawn in both, tactile strip in front of the way down.
STAIR_A_UP = dict(
    STAIR_A, risers=23, flights=[flight("y", 20.901, 22.101, seq(21.707, .28, 11), [0, 1]), STAIR_A["flights"][1]],
    landing=[[20.901, 24.507], [23.650, 24.507], [23.650, 26.007], [20.901, 26.007]], well=[[22.101, 21.707], [22.450, 21.707], [22.450, 24.507], [22.101, 24.507]],
    rails=[STAIR_A["rails"][0], [[22.180, 21.707], [22.180, 24.427], [22.371, 24.427], [22.371, 21.427]]])
STAIR_B_UP = dict(STAIR_B, rails=[[[49.380, 12.833], [45.279, 12.833], [45.279, 15.234], [49.380, 15.234]], STAIR_B["rails"][0]])
STAIR_B6 = dict(STAIR_B_UP, poly=[[45.050, 12.758], [50.279, 12.758], [50.279, 15.309], [45.050, 15.309]], landing=[[45.050, 12.758], [46.279, 12.758], [46.291, 15.309], [45.050, 15.309]])
SYM_STAIRS = [
    dict(name="tactile_strip", room="A-stairs", poly=[[22.450, 20.830], [23.650, 20.830], [23.650, 21.427], [22.450, 21.427]], note="warning surface 0.60 deep at the head of the flight that goes down"),
    dict(name="tactile_strip", room="B-stairs", poly=[[49.091, 14.109], [49.691, 14.109], [49.691, 15.309], [49.091, 15.309]], note="warning surface 0.60 deep at the head of the flight that goes down"),
    dict(name="air_grille", room="A-stairs", poly=[[20.780, 20.808], [20.901, 20.808], [20.901, 21.308], [20.780, 21.308]], note="grille 0.50 wide between shaft S3 and the stairs (pressurisation), height not drawn"),
    dict(name="air_grille", room="B-stairs", poly=[[50.279, 12.758], [50.339, 12.758], [50.339, 13.259], [50.279, 13.259]], note="grille 0.50 wide between shaft S4 and the stairs (pressurisation), height not drawn"),
]
HOLE_A = [[20.901, 21.707], [22.275, 21.707], [22.275, 21.427], [23.650, 21.427], [23.650, 26.007], [20.901, 26.007]]
HOLE_B = [[45.204, 12.758], [49.079, 12.758], [49.079, 14.035], [49.091, 14.035], [49.091, 15.309], [45.204, 15.309]]


def rect4(x0, y0, x1, y1):
    return [[x0, y0], [x1, y0], [x1, y1], [x0, y1]]


def holes(l6=False):
    """slab openings: stairs, lifts, shafts.  Page 22 ends shaft S4 at y 12.51, its stairs B start at x 45.05"""
    return [HOLE_A, [[45.050 if l6 and x == 45.204 else x, y] for x, y in HOLE_B]] + [e["shaft"] for e in LIFTS] + [rect4(*v[:3], 12.510 if l6 and k == "S4" else v[3]) for k, v in SHAFTS.items()]


# rooms of the cores: id, kind, Hebrew name, seed point; polygons are computed from the walls
MAMAK = 'ממ"ק קומתי משותף'
ROOMS_CORE = [
    ("A-shelter", "mamad", MAMAK, (10.2, 23.0)), ("B-shelter", "mamad", MAMAK, (47.0, 11.0)),
    ("A-wcm", "wc_m", "ש. גברים", (10.0, 13.2)), ("A-wca", "wc_acc", "ש. נכים", (13.3, 12.3)), ("A-wcf", "wc_f", "ש. נשים", (20.0, 13.0)),
    ("A-swc", "wc_acc", "שירותים", (23.25, 19.4)), ("A-stairs", "stairs", "מדרגות", (22.2, 20.6)), ("B-stairs", "stairs", "מדרגות", (49.7, 14.0)),
    ("B-lobby-lift", "lobby", "מבואה", (42.0, 14.0)), ("B-lobby-shelter", "lobby", "מבואה", (44.3, 14.0)),
    ("S1", "shaft", "פיר", (12.45, 21.4)), ("S2", "shaft", "פיר", (12.45, 22.5)), ("S3", "shaft", "פיר", (20.4, 22.0)),
    ("S4", "shaft", "פיר", (51.4, 11.0)), ("S5", "shaft", "פיר", (17.75, 11.5)),
    ("A-niche", "utility", "ארון כיבוי", (15.15, 11.0)), ("A-util-1", "utility", "ארון שירות", (18.5, 20.4)), ("A-util-2", "utility", "ארון שירות", (20.0, 20.4)),
    ("A-util-3", "utility", "ארון שירות", (18.15, 18.2)), ("A-util-4", "utility", "ארון שירות", (18.9, 18.2)), ("A-util-5", "utility", "ארון שירות", (20.4, 18.2)),
    ("A-util-6", "utility", "ארון חשמל", (21.1, 19.2)), ("A-util-7", "utility", "ארון שירות", (23.25, 18.2)), ("A-util-8", "utility", "פיר", (14.5, 20.4)),
    ("A-util", "utility", "חדר שירות", (19.2, 19.35)),
    ("A-cupN-1", "utility", "ארון שירות", (9.8, 18.1)), ("A-cupN-2", "utility", "ארון שירות", (11.8, 18.1)), ("A-cupN-3", "utility", "ארון שירות", (13.0, 18.1)),
    ("A-cupN-4", "utility", "ארון שירות", (14.4, 18.1)),
    ("A-cupS-1", "utility", "ארון שירות", (8.9, 14.8)), ("A-cupS-2", "utility", "ארון שירות", (10.5, 14.8)), ("A-cupS-3", "utility", "ארון שירות", (11.95, 14.8)),
    ("A-cupS-4", "utility", "ארון שירות", (12.65, 14.8)), ("A-cupS-5", "utility", "ארון שירות", (14.0, 14.8)),
    ("A-shaftS-1", "utility", "ארון שירות", (17.75, 14.95)), ("A-shaftS-2", "utility", "פיר", (17.75, 14.2)), ("A-shaftS-3", "utility", "פיר", (18.8, 14.7)),
    ("A-shaftS-4", "utility", "פיר", (21.0, 14.7)), ("A-shaftS-5", "utility", "פיר", (23.3, 14.7)),
    ("B-cup-1", "utility", "ארון שירות", (41.5, 18.2)), ("B-cup-2", "utility", "ארון שירות", (42.35, 18.2)), ("B-cup-3", "utility", "ארון שירות", (42.95, 18.2)),
    ("B-cup-4", "utility", "ארון שירות", (43.6, 18.2)), ("B-cup-5", "utility", "ארון שירות", (44.3, 18.2)), ("B-cup-6", "utility", "ארון שירות", (45.1, 18.2)),
    ("B-cup-7", "utility", "ארון שירות", (45.85, 18.2)), ("B-cup-8", "utility", "ארון שירות", (47.5, 18.2)),
]
