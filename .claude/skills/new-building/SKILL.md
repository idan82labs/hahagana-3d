---
name: new-building
description: Turns the architect's plans of a building (floor plans, sections, a site plan as PDF or DXF) into an interactive 3D showcase like STATUS - every storey, façades, roof, offices with fit-out, surroundings, baked light, guided tours, for computers and phones. Use it whenever somebody gives floor plans or drawings of a new building, asks for "the same for another building", a 3D model, walk-through or sales page from plans, or wants to correct, continue or publish a building below buildings/. Also for Hebrew requests such as "יש לי תוכניות של בניין", "תעשה הדמיה לבניין אחר", "קיבלתי תוכניות קומה".
---

# A new building from its plans

The pipeline does the work; you check it with your own eyes at every stage and put right what it has misread. The contract is `status/PIPELINE.md` (stages, formats), how people use it stands in `buildings/README.md`. `B` below is the short name of the building: small letters, digits, `-`.

Three rules
- **Plans decide, not you.** A misread wall is put right by a line in `buildings/B/corrections.json`, a wrong name or height in `buildings/B/building.json`. Never edit `data/`, `assets/`, `work/` or `report/` (written anew by every run), never type a coordinate of a building into code.
- **Look at the pictures.** "It ran" says nothing. Open every picture that a stage makes and compare it with the sheet.
- **Nothing is guessed in silence.** What had to be assumed stands in `report/questions.json`. Ask the person only for what neither plans nor rules can say, all in one message, each with the value taken meanwhile; go on working with those values.

## 1. Is the computer ready?
```
python3 status/pipeline/showcase.py doctor          # one line for each thing: there, or missing with the command that puts it right
bash status/pipeline/setup.sh                       # does all of it: Python packages (status/pipeline/requirements.txt), the light baker, the test browser. Can be run again at any time
```
`run` asks doctor by itself and stops with the same list. Python, Node or Rust themselves missing: doctor prints how to get them.

## 2. The folder
```
python3 status/pipeline/showcase.py new B --plans plans.pdf section.dxf --name "Name" --name-he "שם" [--lat 32.8 --lon 35.0 --bearing 152 --storeys 6]
```
`--bearing` = where the right-hand side of the plan looks, 90 if north is up; `--storeys` = the ground floor and what stands above it, without roof and basements; `--add` = more sheets for a building that is there already.

Look at every page yourself first: which sheet is which storey, does one plan stand for several storeys, is there a section (heights), a site plan or a north arrow, a scale, printed dimensions? DWG has to be saved as DXF; a DWF or DWFx (Israeli permit files) has to come again from the architect as DXF or PDF. Does the PDF hold lines or only a picture (after `run B --to read`: `"source"` in `work/sheets.json` is `vector`, `raster` or `mixed`)? Scans, photos and hand drawings are hardly ever read well enough: ask for the PDF or DXF of the drawing program before you spend time on corrections. Then fill `building.json` with what you or the person know (names, address, place, `style`: façade and materials as in elevations or photos) and take those entries out of `"assumed"`. Read `buildings/B/work/log/read.log` before anything else: one line for every drawing, with kind, storey, scale, sureness and title. If a storey is drawn twice (existing and proposed, area calculation), give the drawings that do not count `"kind": "ignore"`. If a sheet is attributed wrongly, name it: `"sheets": [{"file": "input/plans.pdf", "page": 3, "kind": "plan", "level": "L02", "applies_to": ["L02", "L03"], "scale": 100}]`. On a sheet with several drawings name the one you mean, `"page": 1, "part": "b"` (from `plans.pdf#1b`); without `part` the line counts for all of them. Levels are `L00` (ground), `L01` … upwards, the roof is the last one; `B01`, `B02` … basements downwards, `M00` a mezzanine; at most 12 together.

## 3. Read and recognise, until every storey is right
```
python3 status/pipeline/showcase.py run B --to check
```
Open `buildings/B/report/plan-<level>.jpg` of **every** storey (recognised plan drawn over the sheet), `stack.jpg` (storeys over each other) and the sheet itself beside it. Zoom in: cut the picture into parts, a whole floor in one picture hides mistakes. The pictures beside each question in `report/index.html` (`report/q/<id>-1.jpg` …) show its places. For each storey:
- [ ] outline and façades follow the outer walls; glass where the plan has glass, windows where it has windows
- [ ] no wall is missing, none was made from a dimension line, a hatch, furniture or a grid axis; columns are all there
- [ ] every door: place, width, which way it opens; the main entrance; nobody is locked in (each room can be reached)
- [ ] stairs with the right direction, lifts, shafts: at the same place on every storey
- [ ] rooms: kind, number and name as printed; printed areas against computed ones (the report lists both: more than 3 % apart means that a wall or the scale is wrong)
- [ ] scale (a printed dimension measured again), north, storey heights; storeys lie exactly on top of each other

What is wrong becomes a line in `corrections.json` (all operations: PIPELINE.md 3.4; coordinates are plan metres, the report shows them):
```json
{"schema": "showcase-corrections/1", "items": [
  {"level": "L02", "op": "remove", "what": "wall", "at": [12.4, 7.1], "note": "it was a dimension line"},
  {"level": "L02", "op": "door", "at": [18.2, 9.6], "w": 0.9, "hinge": "left", "swing": "in"},
  {"level": "L02", "op": "set", "what": "room", "at": [22, 5], "value": {"kind": "office", "no": "4", "name_he": "משרד 4"}}]}
```
`{"level": "L01", "op": "windows"}`: the openings in the outer wall of that storey that were taken for doors are windows. `{"level": "L00", "op": "accept"}` settles a storey that the run stops at because it does not trust it: only after you have compared it with the sheet. Plans that somebody has already as data (`data/plan` of another tool, in the format of PIPELINE.md 3.3) go in with `run B --plans FOLDER` instead of being recognised.

Run the same command again and look again, until nothing is wrong. Only what has changed is done anew. The same mistake in many places is a fault of the program, not of the building: repair it in `status/pipeline/read` or `recognise`, add a test there, and see that `status/pipeline/plantest` gets no worse.
Exit code 2 or "WAITS FOR AN ANSWER": the last lines say which question. Read `report/questions.json`, settle what the plans show, ask the person about the rest.
**The drawings of an office that the program has never seen stop here more often than they pass, and the stop is worth believing.** A tender set had 8 of 10 metres of wall and 77 of 81 doors right and stopped because two storeys ended too early: an outer wall had not been found. A permit sheet went through and had 95 doors too many, so look also when nothing was asked. Look at the place on the sheet, then count what is wrong. A few faults: `corrections.json`. Many of one sort: repair the program with this drawing as the test; one round took those two sets from 320 faults to 1 and from 302 to 3. Two plans that touch on one sheet cannot be taken apart: ask for one plan a page, or cut the page yourself. A storey of the sheets that is not in `read.log` (nobody asks about it): ask for the DXF. `accept` is no way round a stop: what is missing then is missing in the model. All numbers: `status/pipeline/plantest/README.md`.

## 4. Build it
```
python3 status/pipeline/showcase.py run B --to views              # storeys, façades, roof, fit-out, surroundings, views and tours: some minutes
python3 status/pipeline/showcase.py run B                         # and light (draft), packing, the test visit
python3 status/pipeline/showcase.py run B --quality full          # fine light, room pictures for phones, the picture behind the loading line. On four cores without a graphics card: finished after 15 minutes, that picture 20 to 55 more, the test visit another hour or more (`--to pack` leaves it out). Only when everything else is right. Judge phones by this version: a draft shows them empty rooms behind closed windows and up to three times the geometry
python3 status/pipeline/showcase.py status B                      # what has run, what would run now and why
python3 status/pipeline/showcase.py serve B                       # look at it: http://127.0.0.1:8080/B/   (--lan: also from a phone in the same network)
```
One picture of any place: `node status/tools/shot.mjs --root buildings/B --shot opening --q high --out DIR/x.png` (`--shot` = a name in `data/shots.json`, or `--cam x,y,z --look x,y,z --fov 50 --time 12`). A single picture does not show what flickers on a phone as soon as the view moves: `node status/tools/flicker.mjs --root buildings/B --shot aerial_day --out DIR/x` counts it and draws a map of it (STATUS: 5 % of the façade's pixels jump by more than 48 levels, leaves and signs mostly). Look, before you go on:

| After | Look at | Typical faults |
|---|---|---|
| shell | `opening`, `rear`, `aerial_day`, every storey opened (`--params "level=L02&cutaway=L02"`) | gaps between façade and slab, a storey turned or shifted, doors in the air, a stair that leads into a wall, no entrance, the windows of another storey, a floor that stands back without its terrace |
| fitout | each kind of office from inside, by day and in the evening | furniture in walls or in front of doors, empty rooms, a kitchen without wall |
| site | `front`, `aerial_day`, the way from the street to the door | trees in the building, cars on pavements, a step at the threshold |
| views | every entry of `data/shots.json`, every step of the tour | camera in a wall or too close, names or facts that are not true, bad Hebrew |
| light | `report/light/<level>_day.jpg` and `_night.jpg`: every room of every storey, light only (metal and mirrors are black there); the questions `seen-…` and `light-…`, which name walls that are missing or black; then an office at noon and in the evening in the viewer | black or blotched walls, light seams along floors, sunlight on the wrong side, rooms without lamps |
| test | **every** picture of `report/visit/index.html`, computer and phone | whatever is listed there in red, and what no program sees |

Not a fault: dotted lines exactly one pixel wide where two parts meet. The pictures come from a software renderer that rounds corners to 1/16 of a pixel; graphics chips take 1/256. Take the spot again with `--fov 10`: a real gap gets wider, these stay one pixel wide. And look at stairs on foot (`enterWalk`, not `shot.mjs`): only then are the storeys above and below there as a visitor sees them.

A stage fails: the message says what to do, the whole text stands in `work/log/<step>.log`. Useful: `--only light`, `--from shell`, `--force`, `--jobs 1` (little memory), `clean B` (disk space).

## 5. Hand it over
```
python3 status/pipeline/showcase.py release B --out DIR           # static folder for any web server; opened once in a browser: report/release.png
```
Show the person the pictures, say what was assumed and what is not right yet. Into the repository go `building.json`, `corrections.json` and `input/` only if the person and the architect agree and nothing private is on the sheets: permit sets show names, ID numbers and signatures (`.gitignore` does not hold them back); everything else can be made again (`buildings/.gitignore`). Publishing the page is the person's decision: ask. Any web server that sends files will do, GitHub Pages too. If you can publish artifacts, the folder goes there as it is, in several calls (at most 256 files and 64 MiB each, 512 files and 256 MiB in all; put `<meta name="claude:search" content="…">` with two plain sentences behind `<title>`), and only the person sees it until they share it.
