"""Places measured by the ground team, local EN metres (frames.b2en / en2b), so that they follow data/frames.json.
Sources (look only): the city's drone panoramas of 2023, the municipal orthophoto of 2026."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib")); sys.path.insert(0, str(Path(__file__).resolve().parent))
import frames
import survey_ground_place as place
import survey_ground_data as survey


def b(P): return [tuple(round(v, 4) for v in frames.en2b(*p[:2])) for p in P]


# centre lines of the dirt tracks: from the survey (frame B of the survey -> today's frame B)
TRACKS = [(place.out([list(p) for p in t[4]]), t[3]) for t in survey.TRACKS]
_b0 = b


def b(P):                                                                   # noqa: F811  tracks are in frame B already: marked by lists
    return [tuple(p) for p in P] if len(P) and isinstance(P[0], list) else _b0(P)


# (type, polygon): new = fresh dark asphalt, old = lighter, seal = bitumen
PATCHES = []
# round covers: (E, N, radius, kind); kind: concrete, iron
COVERS = [(-.5, 4.0, .55, "concrete"), (.0, 5.3, .30, "iron"), (-6.2, 17.4, .55, "concrete"), (-5.1, 15.3, .45, "concrete"), (-3.4, 22.7, .30, "iron"), (-4.4, 18.6, .30, "iron"), (6.4, -3.3, .45, "concrete"), (4.0, -3.9, .30, "iron"), (6.7, -13.4, .30, "iron"), (13.9, -14.6, .30, "iron")]
# sealed cracks: (E, N, heading, length, width)
CRACKS = []
