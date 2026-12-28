# A new building: architectural plans in, showcase out

This file says how the STATUS viewer is turned into a showcase of any other building, and is the contract between the parts that do it.
`CONTRACT.md` stays valid for everything it describes (frames, plan format, GLB rules, light model). Where both speak about the same thing, this file wins for new buildings.

```
python3 status/pipeline/showcase.py new mybuilding --plans plans.pdf        # a folder buildings/mybuilding with a first building.json
python3 status/pipeline/showcase.py run mybuilding                          # reads the plans, builds, lights, packs, checks
python3 status/pipeline/showcase.py serve mybuilding                        # look at it
python3 status/pipeline/showcase.py release mybuilding --out DIR            # static folder, ready for any web server
```

## 1. What goes in, what comes out

| In | |
|---|---|
| `input/*` | the architect's files: PDF or DXF as the drawing program wrote them, best one storey per page. Floor plans are enough; sections, elevations and a site plan are used when they are there. Scans, photos and PDFs that hold only a picture are read too, but hardly ever well enough: the run then stops at `check` with a question |
| `building.json` | what no plan says: names, place and direction, heights if no section gives them, façade style, colours, texts. `new` writes it with sensible values and marks each of them as assumed |
| `corrections.json` | what a person (or Claude, looking at the check pictures) puts right. Never edit generated files: they are written anew with every run |

Out: `report/index.html` (every floor under its plan, what was read, how sure, what is open), the same `data/` and `assets/` the viewer uses for STATUS, and a release folder.

Principles: **no hand-typed coordinate anywhere**; a wrong reading is put right by a line in `corrections.json`, never in code. **No silent guess**: whatever is assumed stands in the report as a question with the value taken and how sure it is. The same input gives the same output, byte for byte where the tools allow it.

## 2. Folders

```
status/                       engine, viewer, library, and the first building (STATUS itself)
buildings/<id>/               one building
  building.json corrections.json input/          its source: the only things written by people
  data/ assets/                                  generated; same structure and names as status/data, status/assets
  src index.html style.css …                     links to status/ (made by `showcase.py link`, not committed)
  work/                                          drawings, masks, raw models, logs, caches (not committed)
  report/                                        check pictures and questions (not committed)
```

**Every script finds its building through one place**: `pipeline/lib/root.py` (Python), `tools/root.mjs` (Node), `SHOWCASE_ROOT` for Rust and shell.
- `HOME` = `status/` (code, library). `ROOT` = the building's folder: environment variable `SHOWCASE_ROOT`, otherwise `HOME`. `WORK` = `SHOWCASE_WORK`, otherwise `ROOT/work` (for STATUS: the scratch folder used so far).
- Because `buildings/<id>/` has the structure of `status/`, a script that used `ROOT / "data/…"` keeps working when `ROOT` comes from there. With no variable set nothing changes for STATUS: its files must stay the same byte for byte.
- `tools/library.json` lists what belongs to the library (`data/materials.json`, `assets/furniture/**` …). `link` makes links for exactly these files. A building's folder never shows files of STATUS that are not on that list; a missing file is missing.

## 3. Formats

### 3.1 `building.json` (`showcase-building/1`)
```jsonc
{ "schema": "showcase-building/1", "id": "hadas5",
  "name": {"en": "Hadas 5", "he": "הדס 5"}, "tagline": {"en": "…", "he": "…"}, "address": {"en": "…", "he": "…"},
  "links": {"website": null, "phone": null, "maps": null}, "brand": {"color": "#c8a06a", "logo": null},
  "place": {"lat": 32.80, "lon": 34.99, "tz": "Asia/Jerusalem", "date": "04-21", "bearing": 152.3},   // compass direction of the plan's +x axis; "north" read from a plan wins unless "fixed": true
  "sheets": [{"file": "input/plans.pdf", "page": 3, "kind": "plan|section|elevation|site|ignore", "level": "L02", "applies_to": ["L02", "L03"], "scale": 100, "turn": 0}],  // filled by `read` when empty; one drawing of a page that shows several: "page": 1, "part": "b" (`plans.pdf#1b`); without "part" the line counts for all drawings of the page
  "levels": [{"id": "L00", "role": "ground", "h": 4.80}, {"id": "L01", "role": "office", "h": 3.60}, …, {"id": "L05", "role": "roof"}],   // or only "storeys": {"ground": 4.8, "office": 3.6, "count": 5}
  "slab": 0.35, "ceiling": 2.80,
  "style": {"facade": {"main": "curtain|punched|bands", "cladding": "<material id>", "frame": "<material id>", "module": null, "spandrel": true, "fins": false, "window": {"sill": 0.9, "head": 2.7}},
            "interior": "white|warm", "roof": {"plant": true, "terrace": false, "pv": true}, "ground": "glazed|solid"},
  "site": {"kind": "plot|osm|none", "street": ["S"], "parking": ["E"], "trees": 14,                          // sides of the PLAN: S = bottom (-y), E = right (+x), N = top (+y), W = left (-x), whatever the compass says
           "streets": {"S": {"en": "…", "he": "…"}}, "corner": "SE", "entrance": [x, y]},                    // optional: names of streets (the main one is taken from "address"); corner of the house that the opening view shows; main door, if the wrong one was taken
                                                                                                             // "street": null = the side with the main door; "parking": null = beside the house, where its façade shows less, [] = none. The stage `site` asks about both
                                                                                                             // kind "osm": streets, houses, heights, trees around place.lat/lon (= middle of the building) from OpenStreetMap; no network or no place: "plot" and a question
  "assumed": ["levels.L01.h", "place.lat", …] }        // paths of values nobody has confirmed: they become questions in the report
```

### 3.2 `drawing/1`: what a reader gives to the recogniser (`work/draw/<sheet>.json.gz`, picture beside it)
One file per sheet, whatever the source was. Coordinates in the sheet's own units, **y up**.
```jsonc
{ "schema": "drawing/1", "sheet": "plans.pdf#3", "source": "vector|raster|mixed", "size": [w, h], "origin": [x, y],
  "per_m": 28.3465, "scale": {"ratio": 100, "from": "user|dims|bar|text|units|levels|areas|floors|doors", "confidence": 0.97, "candidates": [{"from": "text", "per_m": …, "votes": 12}]},
  "styles": [{"layer": "A-WALL", "width": 0.35, "color": "#000000", "fill": "#808080", "dash": null}],
  "lines": [[x0, y0, x1, y1, style]], "arcs": [[cx, cy, r, a0, a1, style]],            // degrees CCW; curves of a PDF are fitted to arcs where they are arcs
  "fills": [{"rings": [[[x, y], …], …], "style": 3}],                                   // poché, hatch areas, solid columns
  "texts": [{"s": "משרד 4", "at": [x, y], "h": 2.5, "rot": 0, "box": [x0, y0, x1, y1], "conf": 1.0}],   // logical order (Hebrew readable), words of one line joined
  "blocks": [{"name": "DOOR90", "at": [x, y], "rot": 0, "sx": 1, "sy": 1}],              // DXF inserts, for hints
  "dims": [{"s": "680", "m": 6.80, "a": [x, y], "b": [x, y], "text": 12}],                // printed dimensions with the two points they measure (sheet units), only those that fit the scale; text = number in "texts"
  "image": "work/draw/<sheet>.png", "to_image": [a, b, c, d, e, f] }                     // sheet -> pixel: px = a·x + c·y + e, py = b·x + d·y + f; picture at 1 px = 1 cm of the building if the scale is known, at most 9000 px wide
```
Details: `file name` = the sheet's name with every sign other than letters, digits, `.` and `_` turned into `-` (`plans.pdf#3a` → `plans.pdf-3a.json.gz`; `sheets.json` has the path in `draw`). `origin` = lower left corner of the drawing on the whole sheet (a page with several plans gives `#3a`, `#3b`, each with coordinates of its own from 0). `texts`: `at` = middle of the text, `h` = height of the capitals, `box` = upright box around it, `conf` 1 = stored as text, less = read from a picture or from letters drawn as shapes. `fills` stand in painting order (later ones lie on top; what comes from a picture under a vector drawing comes first); rings: the first is the outer one (CCW), the others are holes; `"circle": [cx, cy, r]` when it is a full circle; `"hatch": true` when it was drawn as a hatch, with `"strokes": [[angle, gap]]` and, from a DXF, `"pattern"`. Lines, arcs and dark fills are what is seen: cut to clip paths, without what later opaque fills cover. Pieces of one circle are one arc, a whole circle has angles 0 and 360. Pen widths are in sheet units (DXF: millimetres of paper); a strip thinner than .45 pt is a line; walls may be fills, hatches, lines with a wide pen, or two thin lines.
Read from a picture (`source` raster, or mixed = a page with both): layer `"picture"`, everything straightened; dark areas are fills, thin lines lines, coloured floors pale fills, door swings arcs with some degrees missing at their ends. `meta`: `file`, `page`, `skew` (degrees taken out), `pixel` (sheet units), `ocr` (false = no texts could be read), `outlines`, `note`.

`work/sheets.json` (`sheets/1`): `{"sheets": [{"sheet", "file", "page", "part", "kind": plan|section|elevation|site|ignore, "title", "level", "applies_to", "floors", "role", "typical", "scale", "per_m", "scale_sure", "turn", "turned", "north": {"deg": direction of north on the sheet, CCW from +x, "sure", "why", "at"}, "source", "sure", "why": […], "ask": […], "draw", "image", "marks", "counts", "copy_of": {level: better sheet}}], "levels": […], "ask": [{"sheet", "what", "assumed", "sure"}]}`. `floors` count from 0 = ground floor (sheets in feet that begin with "first floor" are counted so, and asked); `printed` = as the titles say. `enlarged` = a drawing without a storey that shows part of another plan in a larger scale: left out, asked once. `looks` = what the content of a drawing looks like, whatever its title says: one that looks like a plan and is not used is asked about. `merged` = the titles of two plans that stand on one drawing and could not be taken apart (stops the run). `border` = {"frame", "title block"}: boxes of the frame of the paper and of the title block, if there are any; what belongs to them has the layers `sheet border` and `title block`, section marks have `symbol`. `turned` = degrees the reader put the sheet upright by, already done; `turn` = quarter turns in degrees that a person asks for in `building.json`, still to be done by the recogniser. The command ends with 3 and prints `? …` lines when something must be answered first: no plan at all, or a scale below .45. Plans that name no floor are taken in the order of the pages from the ground floor up (`guessed`, asked, not blocking).

`work/heights.json` (`heights/1`): `{"levels": [{"id", "z", "h", "sure", "from": [{"sheet", "s", "at", "why"}]}], "top": highest mark, "marks": [every level mark: {"sheet", "z", "s", "at"}], "ask": […]}`; `z` = floor level above ±0.00, `h` = to the next one, `from` = the texts it was read from. Empty `levels` when no sheet has level marks.

`work/openings.json`, written by the stage `plan`: `{"D-3": {"w", "h", "sill"}}` in metres, the sizes that the door and window lists of the set give for a mark (tables with the headings mark, width, height, sill or size, Hebrew or English; a mark with two different sizes is left out). A mark beside an opening counts like a size written there; a mark without an opening of its size becomes a question.

### 3.3 The plan: `data/plan/<level>.json`, schema `status-plan/1` (CONTRACT 3.1), plus
- every element may carry `"sure": 0..1`; `"from": "plans.pdf#3"`; ids are stable from run to run (made from kind and position, not from the order of discovery),
- frame: +x along the longest straight façade (or `place.axis` in `building.json`), origin at the lower left corner of the bounding box of all floors' outlines, all floors in one frame,
- the ground floor and the roof are plans like all others. If no drawing shows the roof, the stage `plan` adds it all the same, as the last storey, with a plan by rule (`pipeline/shell/rooftop.py`: parapet, houses above the stairs and lifts, plant, solar panels; `"source": {"kind": "rule"}`), and a question says so,
- `rooms[].area_rule` "net" (inside the walls) | "gross" (to the middle of the walls and the outer face): which way of measuring fits the printed area; `area_gross` is the second value,
- `stairs[].landing`: outline of the half landing, from the last step of the first flight to the wall behind it, over the whole width; without it the flights end in the air. `rails`: lines in plan of the handrails and of the balustrade, `well`: the opening between the flights; nobody draws these two, so they follow a rule. Of a stair with only its first steps drawn, up to
  the cut line (usual on the lowest storey), the reader makes the whole one by the height of the storey, with `sure` below .8,
- `elevators[].overrun`: the shaft goes on above, there is no landing on this storey; `structures`: plant drawn on a roof,
- partitions drawn inside an office stand in `data/layouts/<plan>.json` as the layout `plan` of that office, not in the plan. The recogniser writes only this key and leaves the others, and the rooms that are no offices, as the fit-out made them.

### 3.4 `corrections.json`
```jsonc
{ "schema": "showcase-corrections/1", "items": [
  {"level": "L02", "op": "wall", "a": [x, y], "b": [x, y], "t": 0.1, "kind": "partition"},      // add
  {"level": "L02", "op": "remove", "what": "wall|door|room|solid|window|stairs|elevator", "at": [x, y]},   // the nearest one within .5 m
  {"level": "L02", "op": "set", "what": "room", "at": [x, y], "value": {"kind": "office", "no": "4", "name_he": "משרד 4"}},
  {"level": "L02", "op": "door", "at": [x, y], "w": 0.9, "kind": "single", "hinge": "left|right", "swing": "in|out"},
  {"level": "*", "op": "scale", "sheet": "plans.pdf#3", "per_m": 28.35},
  {"level": "L03", "op": "shift", "by": [dx, dy], "turn": 0},
  {"level": "L01", "op": "windows"},                      // what stands in the outer wall of this storey and leads into the air is a window
  {"level": "L00", "op": "accept"} ], "why": "free text per item is welcome: \"note\"" }
```
The file may also be a bare list of such lines or a single line; a line that is not understood, and a line of `"sheets"` that fits no drawing, becomes a question. A storey may be written `0`, `"00"`, `"l0"`, `"ground"`, `"1"` or `"-1"` (= B01) in both files, in `building.json` also `"קומה 2"`, and `"scale"` as `"1:100"`.

### 3.5 `data/levels.json`
Ids: `L00` ground floor, `L01` … upwards, the roof is the last one; `B01` (just below the ground floor), `B02` … basements; `M00` a mezzanine above the ground floor. As today, plus for every level `"role": "ground|office|roof|basement"` and `"facade": "<name>"` (file `assets/geo/bld_facade_<name>.glb`; levels that look the same share one: `recognise/units.py fronts()` puts storeys with the same outline, height, windows, glass, doors and balconies together, the largest group is `typ`, every other one is called after its lowest storey). A storey that stands back from the one below always has a façade of its own, because the terrace on the open part of the roof below (paving, glass balustrade along the old edge, `shell/facade.py terraces()`) belongs to it; if the plan does not show that terrace, it is assumed and asked. The viewer decides by `role`, never by the position in the list or by an id. At most 12 levels until table sizes are data (see section 6).
Optional for the interface: `"about_he|en"` (line under the name of a storey), `"note_he|en"` (small print), `"shots": ["lobby"]` (views shown with the storey; else those with this `level`), `"fit": {"name_*", "about_*"}` (what the drawn fit-out of this storey is called), `"bar": [[x0, x1, z?], …]` for the file or a level (silhouette in the strip of storeys along x; else from the outline of the plan).
Optional: per level `"ceiling"` (free height where it is not that of the file), for the file `facade.parapet_top` (where the walls end that one sees from the street; else roof + 2.6 m). Basements stand before the ground floor, their `ffl` is negative.

### 3.6 `data/building.json` (`showcase-view/1`)
What the viewer needs to know besides the models; made by the stage `views` from `building.json`, plans and offices. STATUS has one, too, with its present texts. Every text is `{en, he}`; what is missing does not appear.
```jsonc
{ "schema": "showcase-view/1", "id", "name", "short", "title", "description", "lang": "he|en", "tagline", "address", "links": {"website", "phone", "maps"}, "brand": {"color", "light", "logo", "mark", "ratio"},
  "place": {"lat", "lon", "tz", "date": "04-21", "bearing"}, "start": "opening",                              // bearing = that of data/frames.json; start = name of the first view in shots.json
                                                                                                             // place.town (optional) {"share": [.31, .39, .36, .39], "top": 14}: the district as glass without rays mirrors it: share of plots with a house toward +x, south, -x, north; usual height of the houses
  "extent": {"box": [x0, y0, x1, y1], "c": [x, y], "r": 25.4, "top": 22.1, "outline": [[x, y], …]},             // of all storeys; r = half its diagonal; top = highest edge; outline (optional) = rough outline for cameras before a plan is there, else the box
  "entrance": {"level": "L00", "at": [x, y], "n": [nx, ny], "w": 2.4, "label": [x, y]},                       // main door; n points outwards; label = place of the word beside the plan
  "road": {"lines": [{"pts": [[x, y], …], "kind": "kerb"}], "labels": [{"at": [x, y], "rot": 0, "en", "he", "lane": "bus"}]},
  "sides": [{"id": "S", "bearing": 194.5, "en": "South", "he": "דרום"}],                                      // every façade name used in plans and offices.json, with the compass direction it looks to
  "outlook": [{"from": 200, "to": 285, "seen": {…}, "see": {…}}],                                             // what lies between two compass directions (optional)
  "numbers": {"L03-02a": "2.1"}, "bench": "L04-06", "drive_note": {…},                                          // optional: printed office numbers that differ from the id; office of the performance test; line under the driving times
  "facts": [{"n": 2474, "en": "m² of offices", "he": "…"}, {"en": "A café on the ground floor", "he": "…"}], "drive": [{"min": 5, "en", "he"}],
  "about": {"lead", "plans": [], "survey": [], "assumed": [], "legal"} }                                      // {storey} {ground} {roof} {floors} {rise} {set} in these texts are filled in by the viewer
```
**`light`** in the same file: what shines on the building and no plan says. All of it optional: without it an effect is off or comes from the plans. A block `light` in the building's own `building.json` is taken over as it is; without `balconies` in it the rows come from the plans (`shell/decks.py`, the same functions that hang the lamps). STATUS has all of it as an example. Metres of the plan, heights above the floor.
```jsonc
"light": {
  "balconies": [{"at": [x, y], "step": [dx, dy], "n": 4, "z": 2.9, "out": [0, -1], "deck": [[x, y], …4], "levels": ["L01"], "lit": ["L01"]}],   // at most 6 rows of lamps in soffits: first lamp, step to the next, how many, height; direction of the open air; places that the row lights; its storeys, those with light in the evening
  "lines": [{"a": [x, y], "b": [x, y], "z": [6.46, 6.57]}],      // light lines of the façade, absolute heights
  "fronts": ["S"],                                               // façade ids of the ground floor whose shop windows light the paving; else all that are not `punched`
  "stairs": [{"id", "box": [x0, y0, x1, y1], "levels": []}],     // stairwells without daylight, at most 4; else `stairs` of the plans
  "core": [x0, y0, x1, y1],                                      // what lies between the offices; else lobbies and corridors of the plans
  "late": [[[x, y], [x, y]]],                                   // offices with a wall along one of these lines keep their lamps on longer in the evening (the middle of the first picture)
  "module": 1.35, "glass": 0.157,                                // façade: from post to post, how far the glass stands behind the outline; else the longest glazed run of the middle storey (`stations`, `profile.glass`)
  "seams": [[…]], "street": [x, y] }                             // joints of clad walls (as in materials.json, clad_rear); middle of the ground that mirrors show finely, else the middle of the house
```
`data/day.json` (optional, phones): light of the sky through the day for this place, `{"hours", "scale", "row", "data"}` from `src/render/sky/bake-day.mjs`; without it the measured day of STATUS is turned and shifted to the sun of this place.
`assets/bake/` (optional): storeys with rooms that `volume.levels` does not hold (nothing baked yet, or only some storeys) are lit in the page by probes worked out from `data/plan` and `data/lights` (`src/render/mat_guess.js`): readable, without shadows of furniture. A storey without a file in `data/lights` gets one lamp every three metres.

`report/light/<level>_day.jpg`, `_night.jpg`: every room as the baked light shows it, with its id, for people who check it.

`light:seen`, before any light is computed: a thousand looks in all directions from places 1.5 m apart in every room (`rt-bake seen`). Wall, floor or ceiling that is missing, so that one sees the back of the next one or looks outside where no window is, or that
lies buried in another wall and would be black, becomes a question `seen-…` from 1 % of the looks of a room and 0.3 m2 on; from 2 % of all looks of a storey on the stage stops. `light:look` does the same once more with the
finished maps: what got less than 2 % of the light usual in its room becomes a question `light-…`, and so does a room that as a whole has less than 2 % of the light usual on its storey, by day or in the evening (cupboards less than 70 cm deep excepted). The test visits do not see this: they stand in few places.

### 3.7 `report/questions.json`
`[{"id", "level", "what", "at": [x, y]|null, "assumed": …, "sure": 0..1, "answer": "which line in building.json or corrections.json settles it"}]`, most important first.
`"places": [{"level", "at", "what"}]` if one question stands for several places. `"stop": true`: the drawing was not understood (or it is a picture, or many small rooms would become offices for rent), or what was found cannot stand: more than two doors of an upper storey that lead into the air, a lift or a stair that leaves a storey out, a storey more than 5 % smaller than its neighbour although its own drawing goes on there (the answer is the line of the missing wall), a storey without any walls. A roof without walls does not stop the run: it is asked about, the other storeys go on. Nothing is built before it is settled: the stage ends with exit code 3. `accept` in `corrections.json` lets that storey pass as it is.
The recogniser writes this file. Later stages write their own assumptions in the same form to `work/<stage>/ask.json`, ids beginning with `<stage>-`; the driver adds those to the list after every run.

### 3.8 The surroundings: `assets/geo/site_*.glb`, `data/instances/`, `data/site/`
Made by the stage `site`; everything optional (no files: flat ground at 0, nothing to walk around). Names of models and lists stand in the manifest, nowhere else.
```jsonc
data/site/manifest.json { "schema": "showcase-site/1",
  "models": [{"file": "site_ground", "order": 0, "ground": true, "cells": true, "shadow": false, "lo": false}],   // assets/geo/<file>.glb. ground: the loading screen waits for it; cells: cut into 60 m squares; shadow: casts sun shadows; lo: there is a coarse <file>_lo.glb
  "lists": [{"file": "plaza_trees", "order": 2.3, "stands": true}],                                          // data/instances/<file>.json; stands: people walk around these things
  "traffic": true, "far": false }                                                                             // data/site/traffic.json exists (or {"centre": [x, y]}: parked cars nearest to this place get a soft shade first, else the middle of the building); far: distant view (assets/far, data/site/far*.json): {"centre", "map": [x, y], "eye": [x, y, z], "glow": [[dx, dy, strength, sharpness], …4 towns]}
                                                                                                            // without a manifest: only site_ground.glb
data/site/seen.json (optional, phones) "showcase-seen/1": which triangles nobody on the street can see: {"where": {below, area, not, parts}, "signs", "models": {"site_ground_lo": "…"}}; without it everything is drawn
data/site/walk.json { "schema": "showcase-walk/1", "limits": [x0, y0, x1, y1],                                // how far one can walk
  "surfaces": [{"id", "kind", "ref", "dz", "poly", "holes"}], "stairs": […], "walls": […], "fields": {"name": GRID}, "grid": GRID }   // GRID = {"x0", "y0", "step", "nx", "ny", "z": rows}; heights where no surface is
data/site/obstacles.json { "schema": "showcase-obstacles/1", "centre": [x, y], "reach": 130,
  "obstacles": [{"id", "poly" | "c"+"r", "top": 0.9}], "buildings": [{"id", "ground_dz", "poly", "h"}], "trees": {…}, "vehicles_parked": {…}, "street": […] }      // without what stands in lists with "stands": without "street" their sizes come from data/street.json, plants.d/trees.json and furniture.json
data/site/traffic.json "status-traffic/1": paths [{"id", "kind": "car|bus", "share", "ds": 3, "len", "stops": [], "yields": [], "pts": [[x, y, z, crossfall°, limit m/s]]}], vehicles [{"id", "paint", "len", "wid", "wb", "mid", "temper", "path", "s", "v"}], signals, cycles
work/site/layout.json: what the stage `views` reads: place of the opening view, streets ("axis" + "c" for invented ones, "line" + "name" for those of a map), doors, neighbours. work/site/ask.json: assumptions in the format of 3.7
```

### 3.9 Views and tours: `data/shots.json`, `data/tours.json`
Made by the stage `views`. z is absolute, `fov` vertical for 16:9, plan angles CCW from +x.
```jsonc
shots.json { "opening": {"eye": [x, y, z], "look": [x, y, z], "fov": 45, "time": 19.46, "group": "street|air|inside", "level": "L02", "office": "L02-4", "out": false, "title_he", "title_en"} }    // order = order in the menu; keys starting with _ are no views
tours.json { "schema": "showcase-tours/1", "tours": [{"id", "icon": "door|building|office|sun", "name_he", "name_en", "about_he", "about_en", "levels": ["L00"],                                  // storeys to load first
  "steps": [{"id", "title_he", "title_en", "he", "en", "dur": 13, "time": [18.9, 19.1], "cut": true, "link": false, "pace": 3.2, "door": "elevator", "under": "L02",
             "set": {"cutaway", "level", "office", "explode"}, "endSet": {…}, "office": "L02-4", "layouts": [[0, "plan", "oak"], [0.5, "open", "graphite"]], "track": TRACK | [TRACK, …]}]}] }
TRACK  {"kind": "keys", "keys": [{"eye", "look", "fov"}]} | {"kind": "arc", "c": [x, y], "r": [r0, r1], "a": [a0, a1], "z": [z0, z1], "look": [[x, y, z], [x, y, z]], "fov": [f0, f1]}
     | {"kind": "walk", "level", "pts": [PLACE, …], "fov", "ahead": 4, "eye": 1.65, "az": [deg|null|"last", deg|null], "poi": [{"s": 1, "w": 0.4, "at": [x, y, z], "hold": true}]}
     | {"kind": "pan", "eye": PLACE | [x, y, z], "az": [a0, a1], "sweep": 25, "turn": 22, "el": [e0, e1], "fov": [f0, f1]} | {"kind": "drop", "office", "from": {"eye", "look", "fov"}}
PLACE  [x, y] | {"office": "L02-4", "at": "room"} | {"office": "L02-4", "at": "window", "side": "S"}
```
Pictures of the whole house (`opening front rear aerial_*`) hold all of it from the ground to the roof with 5 m of ground in front, 18 to 23 % of the height above the roof line at 16:9 (up to 25 % at 4:3, about a third upright, where the width decides) and both ends of the house in a window of 390 × 844; computed from the corners of the storeys (`pipeline/plot/eye.py`, `frame`), checked for low and wide and for tall and narrow houses. Names of views that the stage writes, if the building has the place: `opening front rear entrance cafe | aerial_dusk aerial_day roof top | lobby lifts corridor office_<level>_out office_<level>_in`. Points of a walk are at least .34 m from walls and furniture and joined by real doors.

## 4. Stages

`showcase.py run <id> [--from STAGE] [--to STAGE] [--only STAGE] [--quality draft|full]`. A stage runs only when its input, its code or its options changed (hashes in `work/stages.json`); each one can be run alone; log and time in `work/log/`.

| Stage | Does | Writes |
|---|---|---|
| `read` | PDF, DXF, picture → `drawing/1`; finds which sheet is which floor, scale, north, heights from sections | `work/draw/`, `sheets` in `work/sheets.json` |
| `plan` | walls, openings, columns, stairs, lifts, shafts, rooms, façades; floors laid over each other; corrections | `data/plan/`, `data/offices.json`, `data/levels.json`, `data/frames.json` |
| `check` | plan drawn over the sheet, printed dimensions and areas against the drawn ones, floors against each other | `report/` |
| `shell` | storeys, façades, ground floor, roof | `assets/geo/bld_*.glb`, `data/instances/bld_*`, `data/lights/` |
| `fitout` | layouts by rules, partitions, furniture | `data/layouts/`, `assets/geo/fitout_*.glb` |
| `site` | plot, street, planting, cars, people | `assets/geo/site_*.glb`, `data/instances/`, `data/site/` |
| `views` | opening view, named views, tour, texts | `data/shots.json`, `data/tours.json`, `data/building.json` |
| `light` | light maps, light volumes, room pictures (Rust) | `assets/bake/`, `assets/rooms/` |
| `pack` | compressed models; `full` also the light of the sky through the day for phones and the picture behind the loading line (without it the loading screen is plain dark: a failure there does not stop the run) | `assets/`, `data/day.json`, `assets/poster/` |
| `test` | opens it like a visitor: computer and phone, every floor, an office, a tour; says what went wrong (errors, missing files, black or empty pictures, a storey that does not stand on its own floor), the pictures still have to be looked at | `report/visit/` |
| `release` | static folder | `--out` |

`--quality draft` gives a first look in minutes (few light samples, no room pictures). `fitout` writes the storeys of `shell` again with their furniture, and `views` adds to `data/offices.json`; the driver knows both. How it decides what to run, and how to add a part: `pipeline/README.md`.
A fresh computer: `showcase.py doctor` says what is missing, `pipeline/setup.sh` installs it (`pipeline/requirements.txt`).

## 5. Who writes what
| Part | Paths |
|---|---|
| Readers | `pipeline/read/` |
| Recogniser, checks, report | `pipeline/recognise/` |
| Test drawings, truth, accuracy numbers | `pipeline/plantest/`, `buildings/hadas5/{input,truth}` |
| Shell: façade, ground floor, roof, interior scripts made general | `pipeline/shell/`, `pipeline/building/interior*.py`, `pipeline/fitout/` |
| Site and views | `pipeline/plot/`, `pipeline/views/` |
| Driver, folders, light, packing, release | `pipeline/showcase.py`, `pipeline/lib/root.py`, `pipeline/bake/`, `pipeline/rooms/`, `tools/`, `engine/` |
| Viewer: rendering | `src/{render,rt,gpu,wg,core,main.js}`, `engine/crates/status-core` |
| Viewer: navigation, interface, world | `src/{nav,ui,world}`, `index.html`, `style.css`, `data/{building,levels,shots,tours}.json` of STATUS |

## 6. Limits
What the viewer's tables hold (`LIMITS` in `src/core/house.js`): **12 storeys** with basements and roof, 255 offices, 31 of them per storey, 160 x 160 m from end to end. More than 12 storeys: the page says so instead of drawing them. Whatever else is too much is left out and named in `window.__PROBLEMS`. Outlines with more than 36 corners are drawn with the 36 that matter most.
The tables keep their number of cells, so a house larger than about 77 x 41 m gets larger ones (`house.fit()`): which office a place belongs to is known on .5 m up to there, on 1 m at 150 x 80 m, on 1.9 m at 160 x 160 m. Close to the wall between two offices colours and lamps of the neighbour can show for that much.
