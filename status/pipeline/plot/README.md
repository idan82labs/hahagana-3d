# Stage `site`: the surroundings of a building of which only the plans are known

    SHOWCASE_ROOT=buildings/ID python3 status/pipeline/plot/run.py [--only ground|houses|things] [--list]        30 to 45 s of computing, no graphics card

Needs `building.json`, `data/plan/`, `data/levels.json`, `data/frames.json`. Reads from them only: the outline of the ground floor and of the storeys above, the doors to the outside, heights, north. Everything else follows from rules (metres, at the top of `town.py`) and from random numbers that depend on the building's id: the same building always gets the same surroundings.

| building.json | Meaning |
|---|---|
| `site.kind` | `plot` (default): a plot in an invented small town. `osm`: streets, houses, parks, crossings and trees of the real place from OpenStreetMap; `place.lat/lon` = middle of the building |
| `site.street`, `site.parking` | sides of the PLAN: S = bottom, E = right, N = top, W = left. A lot needs 21 m beside the house |
| `site.trees` | trees on the own plot |
| `site.entrance: [x, y]` | main door, if the wrong one was taken |
| `site.corner: "SE"` | corner that the opening view shows |
| `site.streets: {"S": {"en", "he"}}` | names of streets |

| File | What it does |
|---|---|
| `base.py` | the house as seen from outside (`House`), polygons, sizes of library models, writing files |
| `town.py` | the plan of the place: plot, front with beds, parking lot, gardens, park, net of streets, neighbours, bays, crossings, pits. Shapes only |
| `osm.py` | the same from the map; own plot by the same rules, as far as the map leaves room |
| `eye.py` | the picture of a whole house (`frame`): from 5 m of ground in front to 18–23 % of the height above the roof line, both ends inside on a wide screen and on a phone; and the place of the opening view: two façades, nothing in front. The way from there to the house (`T.air`) stays free of trees, lamps and neighbours |
| `ground.py` | `assets/geo/site_ground.glb`: all shapes cut into one net of lines (no holes, nothing twice in one plane), heights, kerbs, colours |
| `houses.py` | `assets/geo/site_mid.glb`: neighbours with the kit `../site/build_mid_house.py`, plain blocks further out |
| `things.py` | `data/instances/{plaza_*,site_*,people}.json`: trees, beds, lamps, benches, cars, people; every thing asks for a free place first |
| `ways.py` | `data/site/{walk,obstacles,traffic,manifest}.json`, `work/site/{layout,ask}.json` |
| `sample.py`, `test_plot.py` | five invented houses (also low and wide, tall and narrow) and an invented map with faults; checks by numbers: cars in bays, trees out of walls, lamps on pavements, nothing before a door, everything on the ground, the same files twice |

Formats: PIPELINE.md 3.8. Without `SHOWCASE_ROOT` the stage refuses to run: STATUS has its own surroundings (`../site`, `../street`).

Change something: rules at the top of `town.py`, beds and trees in `THEMES`, `STREET_TREES`, `YARD_TREES` (`things.py`), colours in `CLASS` (`ground.py`, absolute albedos). Then `test_plot.py`, then look at it.
