# Test building, test drawings, accuracy numbers
An invented office building, "Hadas 5", whose exact plan is known, drawn the way architects' offices draw; and a comparison that says how much of a plan was recognised rightly. The recogniser never sees the exact plan.

| file | what it does |
|---|---|
| `hadas.py`, `hadas_fit.py`, `chains.py` | the building: grid, modules, room lists, inner partitions and furniture, dimension chains. `python3 hadas.py` writes `buildings/hadas5/truth/data/` (`plan/`, `layouts/`, `levels.json`, `frames.json`). The only place where coordinates of a building may stand in code. `--install` also copies the exact plan to `buildings/hadas5/data/`, for people who need plans before the recogniser gives any: **it overwrites recognised plans** |
| `audit.py DIR [--offices]` | general checks of plan files: rooms fill the floor, doors in walls, areas, printed dimensions, storeys on top of each other; `--offices` writes `offices.json` |
| `cad.py`, `symbols.py`, `draw.py` | the drawings: `python3 draw.py [pdf] [dxf] [scan]` writes `buildings/hadas5/input/` (8 sheets A1 as vector PDF; all floors in one DXF with layers, blocks, dimensions; floor 1 as an old scan, turned by 0.6 degrees, no text) |
| `draw_b.py` | the same building drawn by "another office" (`input/alternatives/hadas5_other_office.pdf`): hollow walls, coloured zones, 1:200, turned on the sheet, no sizes at doors and windows |
| `draw_c.py` | the same building by a third hand (`hadas5_permit_sheet.pdf`): all floors, section and front in a row on one sheet of 2.9 m, solid coloured walls, arcs as chains of short lines, tags in circles, furniture everywhere; and the same floors with a page for each (`hadas5_permit_pages.pdf`) |
| `look.py PLAN.json OUT.png` | picture of a plan file |
| `compare.py TRUTH RESULT [L01 …] --out DIR` | puts the result onto the exact plan (turn, mirror, shift are found and reported, scale is reported, never corrected), then counts per floor: walls, doors, windows, fronts, rooms, columns, stairs, lifts, outline, and how many faults no question of the report points to. Table, `compare.json`, a picture per floor (red missing, blue extra). The head of the file says how each number is counted. For STATUS: `compare.py status/data/plan RESULT` |
| `exam.py [main office permit pages dxf scan library offices]` | **the examination**: reads and recognises every test drawing from nothing but its file and prints one line each. `--accept` keeps the numbers in `exam.json`, `--min` fails if something got worse. Run it after every change of `read/` or `recognise/` (a sheet is read again only when the file or the reader has changed) |
| `real/`, `real_check.py` | what can be counted on four real sheets by others; the two free ones are fetched by hand (`real/LICENSES.md`), they are not in the repository |
| `test_compare.py` | plants known errors into a plan and asks for them, about 20 s |

Run one building by hand and measure it (from `status/`):

    export SHOWCASE_ROOT=/path/to/a/building/folder      # building.json and input/
    python3 pipeline/read/cli.py && python3 pipeline/recognise/run.py
    python3 pipeline/plantest/compare.py ../buildings/hadas5/truth $SHOWCASE_ROOT --out $SHOWCASE_ROOT/report/compare

Good to know when reading the numbers
- Partitions and doors **inside** offices stand in `truth/data/layouts/`, not in the plan's `walls` (as for STATUS). They are counted in a column of their own, never as missing or extra.
- The drawings are deliberately uneven: one page is stored turned, texts cross lines, labels are in two languages in one block, thin walls are two lines without a fill, block walls are grey or hatched, windows have a post in the middle, plants and round tables look like door swings, `building.json` has wrong assumed heights and bearing on purpose (listed under `assumed`; the drawings say the right ones).
- `hadas5_plans.pdf` is the input; the files in `input/alternatives/` are the same building again, for tests.
- Only the drawing scripts need `reportlab` (tried with 5.0.1, not in `../requirements.txt`) and the fonts Liberation, DejaVu, FreeSans. The drawings are in the repository, so nobody needs them to run the pipeline or the examination.
