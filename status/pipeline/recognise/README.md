# Stages `plan` and `check`: from drawings to plans of the storeys

    export SHOWCASE_ROOT=buildings/<id>                               # without it the scripts refuse: the plans of STATUS are hand-made
    python3 status/pipeline/recognise/run.py [--only L01 L02]         stage plan: 35 to 70 s for the five drawn storeys of the test building (4 busy cores)
    python3 status/pipeline/recognise/run.py --check                  stage check: report/ and questions.json
    python3 status/pipeline/recognise/tests/test_recognise.py [NAME]  an invented house through both stages, under a minute

Reads `work/sheets.json`, `work/heights.json`, `work/draw/*.json.gz` (PIPELINE 3.2), `building.json`, `corrections.json`. Writes `data/plan/`, `data/layouts/` (only the layout `plan`), `data/{levels,offices,frames}.json`, `work/recognise.json`, `report/`.
Exit code 0, or 3: a question marked `STOP` has to be answered first. Both stages end that way when a drawing was not understood (`ask.senseless`, `ask.one_user`, `report.lost`), when a storey has no walls or two plans on one sheet could not be parted (a roof without walls is only asked, the others go on) and when what was found cannot stand (`ask.cannot_stand`: doors into the air, a lift or a stair that leaves a storey out, a storey that ends where its own drawing goes on); `{"level": "L00", "op": "accept"}` in `corrections.json` says "it is right all the same".

| file | does |
|---|---|
| `sheet.py`, `look.py` | the drawing in metres, a guess what each style is (wall, door, glass, furniture, dimension …); pictures |
| `mass.py` | wall material: filled areas (`of_fills`); if there are too few, areas between two lines (`of_lines`); columns, thin partitions |
| `strips.py`, `walls.py` | material -> straight walls with a centre line and a thickness |
| `openings.py`, `glass.py` | doors from swings, gaps and symbols; windows and glass fronts from thin parallel lines |
| `floor.py` | one storey step by step: material, doors, glazing, outline, outer wall, cubicles, rooms, fronts |
| `fixtures.py`, `shafts.py`, `roof.py` | sanitary ware, stairs and lifts, the roof |
| `words.py`, `lists.py` | names, numbers, areas, sizes in the texts, Hebrew and English; sizes from the lists of doors and windows by the mark beside the opening |
| `floors.py` | lays the storeys over each other, finds the frame of the building |
| `plan.py`, `units.py` | writes the plan format; storeys and offices |
| `correct.py` | the lines of `corrections.json`; what changes the drawing is recognised again |
| `ask.py`, `report.py` | the questions (few, answerable), the page with the overlays |

**Order of trust.** `corrections.json`, then what is drawn, then what is written, then rules. What rests on a rule has a low `sure` and stands among the questions or in the table "read with doubt".

**Window or door.** Two sashes in a frame are drawn alike for both: the size beside them decides (a sill, or lower than 1.85 m: window), then what lies behind (balcony: door), then the storey (upstairs: window).

**The way in.** The leaves of a sliding door are drawn beside the line of the glass, so a front falls into two pieces at its main entrance, and the ends of the leaves look like posts. Two pieces in one line with leaves of one width between their last posts are one front with a door (`floor.one_front`, `floor.ways_in`), also where the front stands between two ends of wall. If none is found, stage `site` asks which door is the main one.

**A house with two directions.** Every page is straightened along the direction in which most of its lines run; with a wing that is not square that can be one wing on this page and the other on that one. So storeys are also laid over each other at the angles between their wall directions (`floors.turns`), and a page that lies askew is read again along the direction of the others (`floors.askew`). A storey of which hardly any wall face stands on one of the others stops the run.

**Roofs in plain lines.** Where walls are two lines with nothing between them, a parapet looks like a wall. What runs along the edge and has the open roof behind it is a parapet (`roof.low`), a thin ring without a door is a screen around plant.

**Stairs.** Two parallel flights with a free end are a stair that turns: from the last step to the wall behind it lies the half landing (`plan.stair`). On the lowest storey most offices draw a stair only up to the cut line; such a flight is made whole by the height of the storey (steps of 17 cm unless their number is written) and gets its second flight beside it. Handrails and the balustrade in the well are drawn by nobody: a rule sets them (`plan.railing`).

**Car park.** A ramp (its word between two long parallel edges, 2.2 to 8 m apart) is not built: its edges, arrow and break line become no walls, the floor goes on flat, a question names it. In a basement an area without a name is parking, never an office.

**Known limits.** Walls drawn as two lines without a fill: 97 to 99 % of the wall area on the test sheets, 95 to 100 % of the doors. Printed areas in drawn letters are read by OCR: those that lost their point are left out and asked. A picture (scan, photo) always stops: a person compares it with the sheet first. A scale half a per cent wrong moves walls by their own thickness at the far end: one printed dimension per sheet matters. A roof needs the storey below it. Rooms inside an office get no name unless one is printed.
