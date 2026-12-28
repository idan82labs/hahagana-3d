# Navigation

Orbit, flights, views from offices, walking, tours and picking, for any building of the pipeline. No number of a building stands in the code; `src/core/house.js` says which storey is what, the files below say the rest. Units: metres, frame B (x along the main façade, y up on the plan, z up), angles counter-clockwise from +x.

| File | What it does |
|---|---|
| `index.js` | the module: modes, commands (`enterOffice`, `startTour`, `takeElevator`, `project` …) and events, described in its head |
| `world.js` | the house as bodies: storeys, rooms, doors, stairs, lifts, the ground outside. `site.js`, `around.js`: survey, neighbours; `grid.js`: heights packed as text |
| `rig.js`, `orbit.js`, `walk.js`, `input.js` | the camera, its movement around the house and on foot, mouse, keys and fingers |
| `fly.js` | flights that never go through a wall: around the house, in through a window bay, down corridors |
| `office.js`, `pick.js`, `overlay.js`, `storeys.js` | windows of an office, what lies under the pointer, small signs in the picture, short names of storeys |
| `tours.js`, `player.js` | tracks out of `data/tours.json` (or one plain tour out of the views) and their playing |
| `compact.mjs` | `node src/nav/compact.mjs [building folder]`: `data/site/walk.json` and `obstacles.json` out of a full survey (ground, levels, objects.json) |

**What it reads** (formats: PIPELINE.md): `data/levels.json`, `offices.json`, `plan/*.json`, `layouts/*.json`, `shots.json`, `tours.json`, `building.json` (extent, entrance, façade directions), `site/walk.json`, `site/obstacles.json`, `site/manifest.json` and the lists in it that say `"stands": true`. Everything about the surroundings is optional: without it the ground is flat at 0 and nothing stands there. Basements count as storeys that one can walk in, and as nothing for cameras outside.

**Tests** (node, seconds): `tours`, `rig`, `plan`, `rims`, `drive --node`, `walk --seconds 30` with the data of STATUS; `small` with an invented house (basement, a storey without offices, a storey with one, no roof, no files about the plot). `SHOWCASE_ROOT=<folder> node src/nav/test/tours.mjs` tests the tours and flights of another building. In a browser: `app`, `monkey`, `look` (pictures along the tours).
