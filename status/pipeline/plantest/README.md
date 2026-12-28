# Test building, test drawings, accuracy numbers
Two invented office buildings whose exact plans are known, "Hadas 5" and "Ofek 3", drawn the way architects' offices draw; and a comparison that says how much of a plan was recognised rightly. The recogniser never sees the exact plan.

| file | what it does |
|---|---|
| `hadas.py`, `hadas_fit.py`, `chains.py` | the building: grid, modules, room lists, inner partitions and furniture, dimension chains. `python3 hadas.py` writes `buildings/hadas5/truth/data/` (`plan/`, `layouts/`, `levels.json`, `frames.json`). The only place where coordinates of a building may stand in code. `--install` also copies the exact plan to `buildings/hadas5/data/`, for people who need plans before the recogniser gives any: **it overwrites recognised plans** |
| `ofek.py`, `draw_ofek.py` | the second building, Ofek 3 (L-shaped, a wing at 75 degrees, three storeys and a roof), and its drawings by the same hand: `python3 ofek.py` writes `buildings/ofek3/truth/data/`, `python3 draw_ofek.py [pdf] [dxf]` writes `buildings/ofek3/input/` (7 sheets A1; DXF) |
| `cellar.py` | Ofek 3 with a car park below it: one basement storey, larger than the house, with a ramp, numbered bays, stores and plant rooms; section and front show it too. `python3 cellar.py [--out DIR]` writes `truth/data/` and `input/cellar_plans.pdf` (8 sheets A1) to `buildings/cellar`; `exam.py buildings/cellar` measures it. The drawing alone: `buildings/ofek3/input/alternatives/ofek3_car_park.pdf` |
| `audit.py DIR [--offices]` | general checks of plan files: rooms fill the floor, doors in walls, areas, printed dimensions, storeys on top of each other; `--offices` writes `offices.json` |
| `cad.py`, `symbols.py`, `draw.py` | the drawings: `python3 draw.py [pdf] [dxf] [scan]` writes `buildings/hadas5/input/` (8 sheets A1 as vector PDF; all floors in one DXF with layers, blocks, dimensions; floor 1 as an old scan, turned by 0.6 degrees, no text) |
| `draw_b.py` | the same building drawn by "another office" (`input/alternatives/hadas5_other_office.pdf`): hollow walls, coloured zones, 1:200, turned on the sheet, no sizes at doors and windows |
| `draw_c.py` | the same building by a third hand (`hadas5_permit_sheet.pdf`): all floors, section and front in a row on one sheet of 2.9 m, solid coloured walls, arcs as chains of short lines, tags in circles, furniture everywhere; and the same floors with a page for each (`hadas5_permit_pages.pdf`) |
| `draw_d.py` | both buildings by a fourth hand (`hadas5_plot.pdf`, `ofek3_plot.pdf`): plotted in black only, every letter exploded into strokes, walls as hatch without edges, two plans and the section on a page, turned by 7 degrees |
| `draw_e.py` | Ofek 3 by a fifth hand (`ofek3_permit_sheet.pdf`): the permit sheet an owner sends first ("garmoshka"), 3.4 m long: storeys, roof, section, two fronts, site plan, form with tables; concrete with dots, sliding windows, posts as empty boxes |
| `draw_f.py` | Ofek 3 by a sixth hand (`ofek3_tender.pdf`): the tender set of an office that works with a building model: three sheets with two drawings on each and one with lists, sizes of doors and windows only there, walls with their layers, a stamp with number, name, area and finishes in every room, another library of furniture |
| `look.py PLAN.json OUT.png` | picture of a plan file |
| `compare.py TRUTH RESULT [L01 …] --out DIR` | puts the result onto the exact plan (turn, mirror, shift are found and reported, scale is reported, never corrected), then counts per floor: walls, doors, windows, fronts, rooms, columns, stairs, lifts, outline, and how many faults no question of the report points to. Table, `compare.json`, a picture per floor (red missing, blue extra). The head of the file says how each number is counted. For STATUS: `compare.py status/data/plan RESULT` |
| `exam.py [NAME …] [FOLDER …]` | **the examination**: reads and recognises every test drawing (`main office permit pages plot dxf scan` of Hadas 5, `ofek3 ofek3_dxf ofek3_plot ofek3_permit ofek3_tender`, the scans `library offices`) from nothing but its file and prints one line each. `--accept` keeps the numbers in `exam.json`, `--min` fails if something got worse. Run it after every change of `read/` or `recognise/` (a sheet is read again only when the file or the reader has changed). FOLDER = another building with an exact plan (`building.json`, `input/` with one file, `truth/data/`) |
| `real/`, `real_check.py` | what can be counted on six real sheets by others, two of them also as the whole file; all are fetched by hand (addresses in `real/expect.json`, `real/LICENSES.md`), none is in the repository |
| `test_compare.py` | plants known errors into a plan and asks for them, about 20 s |

## How good it is
**The middle column is what to expect from a plan that nobody has seen**; the right one is what the same drawing gives after reader and recogniser were repaired with it (never with its exact plan). Found/true, + = too many. "Silent" = faults that no question of the report points to: a person finds them only by looking. "Stops and asks" = no building is made; the report says what is not understood.

| drawing | first sight: **nobody had tuned for it** (time of the code) | after tuning (08:44) |
|---|---|---|
| Ofek 3 as the tender set of an office that works with a building model: two plans on a sheet, sizes of doors and windows only in lists (sixth hand) | (06:11) **stops and asks**; walls **0.797**, doors 77/81 +3, windows 66/97 +11, rooms 48/70 +8, columns 75/84 +198, stairs 6/8, lifts 6/8; 320 faults, **52 silent** | walls **0.971**, doors 81/81, windows 97/97 +1, rooms 70/70, columns 84/84, stairs 8/8, lifts 8/8; 1 faults, **0 silent** |
| Ofek 3 as a permit sheet: all storeys, roof, section, two fronts, site plan on one sheet of 3.4 m (fifth hand) | (04:57) walls **0.859**, doors 80/81 +95, windows 12/97 +1, rooms 63/70 +16, columns 74/84 +40, stairs 3/8 +1, lifts 4/8; 302 faults, **96 silent** | walls **0.942**, doors 81/81, windows 96/97, rooms 70/70 +1, columns 84/84, stairs 8/8, lifts 8/8; 3 faults, **0 silent** |
| Hadas 5 as a plot in black, letters as strokes, two plans and the section on a page (fourth hand) | (03:39) **stops and asks**: the scale; told the scale: stops, "no walls were found" | walls **0.978**, doors 102/106, windows 87/88, rooms 85/101 +8, columns 64/64, stairs 8/10, lifts 8/10; 42 faults, **13 silent** |
| the same, one plan a page, scale told | (03:39) **stops and asks**; walls **0.541**, doors 89/106 +1, windows 18/88 +12, rooms 18/101 +20, columns 57/64, stairs 5/10, lifts 7/10; 343 faults, **55 silent** | not needed any more: the page is taken apart without help, see the row above |
| Ofek 3 as the same kind of plot, three drawings on a page (fourth hand) | (03:20) **stops and asks**: the scale; told the scale: stops, nothing right (walls 0.003); one plan a page and the scale told: stops, walls 0.335 | walls **0.969**, doors 78/81, windows 96/97 +2, rooms 68/70 +6, columns 75/84, stairs 8/8, lifts 8/8; 26 faults, **10 silent** |
| Ofek 3, PDF, first hand | (03:20) **stops and asks**; walls **0.839**, doors 61/81 +19, windows 59/97 +4, rooms 31/70 +1, columns 84/84, stairs 2/8, lifts 4/8; 201 faults, **8 silent** | walls **0.976**, doors 81/81, windows 97/97, rooms 70/70, columns 84/84, stairs 8/8, lifts 8/8; 0 faults, **0 silent** |
| Ofek 3, DXF | (03:20) walls **0.946**, doors 80/81, windows 42/97, rooms 69/70 +4, columns 84/84, stairs 7/8, lifts 8/8; 66 faults, **53 silent** | walls **0.978**, doors 81/81, windows 97/97, rooms 70/70, columns 84/84, stairs 8/8, lifts 8/8; 0 faults, **0 silent** |
| Hadas 5 as a permit sheet, five plans in a row (third hand) | (02:53) **stops and asks**: 1 of 5 plans read | walls **0.990**, doors 106/106, windows 88/88, rooms 100/101, columns 64/64, stairs 10/10, lifts 10/10; 3 faults, **1 silent** |
| the same, one plan a page | (02:53) walls **0.989**, doors 105/106 +1, windows 88/88 +5, rooms 93/101 +14, columns 22/64, stairs 2/10, lifts 0/10; 91 faults, **70 silent** | walls **0.990**, doors 106/106, windows 88/88, rooms 100/101, columns 64/64, stairs 10/10, lifts 10/10; 3 faults, **1 silent** |
| Hadas 5 by another office, hollow walls (second hand) | (02:02) walls **0.669**, doors 32/106 +15, windows 22/88, rooms 59/101, columns 30/64 +15; silent faults were not counted yet | walls **0.978**, doors 106/106, windows 88/88, rooms 101/101, columns 64/64, stairs 10/10, lifts 10/10; 2 faults, **2 silent** |
| Hadas 5, PDF and DXF, first hand | the recogniser was made with these two | PDF: walls **0.990**, doors 106/106, windows 88/88, rooms 101/101, columns 64/64, stairs 10/10, lifts 10/10; 0 faults, **0 silent**. DXF: walls **0.995**, doors 106/106, windows 88/88, rooms 101/101, columns 64/64, stairs 10/10, lifts 10/10; 0 faults, **0 silent** |

Drawings by real offices, of which no exact plan exists; found / counted by eye on the sheet before anything was run (`real/expect.json`, numbers of things, not their places):

| real sheet, by others | first sight (time of the code) | last state (07:28) |
|---|---|---|
| clinic, 1 page, vector PDF (US Department of Veterans Affairs) | (01:25) sheet not taken for a plan; told: 3.7 x 11.3 of 29.6 x 49.5 m, doors 3/70 | **stops and asks**; size 29.59 x 49.53 of 29.59 x 49.53 m, doors 61/70, rooms 52, rooms of a printed size 42/62 |
| fire station, 1 page, vector PDF (US Army Corps of Engineers) | (04:29) size 49.60 x 35.73 of 48.36 x 34.49 m, doors 52/55, rooms 51/49, rooms of a printed size 39/43 | **stops and asks**; size 48.36 x 35.73 of 48.36 x 34.49 m, doors 53/55, rooms 50/49, rooms of a printed size 39/43 |
| the same as a whole file: views, plan, fronts, section, site | (04:29) **stops and asks**; 1 pages too many taken for storeys | **stops and asks**; size 48.36 x 35.73 of 48.36 x 34.49 m, doors 53/55, rooms 50/49, rooms of a printed size 39/43 |
| school-age centre, 1 page, vector PDF (the same) | (04:29) **crash**; no plan (its log named 46 doors before it, 46 are drawn) | size 46.13 x 55.37 of 46.33 x 55.5 m, doors 46/46, rooms 42/36, floor area 1868 of 1894 m2 |
| the same as a whole file, 14 pages | (04:29) **stops and asks**; 7 pages too many taken for storeys | size 46.13 x 55.37 of 46.33 x 55.5 m, doors 46/46, rooms 42/36, floor area 1868 of 1894 m2 |
| office, plan as picture tiles in a PDF (US Air Force) | (01:25) sheet taken for a section; told: 7.3 x 0.8 of 73.6 x 28.2 m, doors 0/39 | **stops and asks**; size 73.78 x 28.18 of 73.61 x 28.19 m, doors 12/39, rooms 8/32 |
| library, old scan (HABS) | (01:25) size 14.0 x 19.1 of 19.5 x 30.6 m, doors 1/13, wrong storey; did not stop | **stops and asks**; size 11.80 x 13.03 of 19.52 x 30.55 m, doors 0/13, rooms 7/12 |
| offices, old scan with hand lettering (HABS) | (01:25) scale 1:864 instead of 1:128 and not asked, size 7.7 x 2.0 of 55.3 x 46.0 m, doors 0/24; did not stop | **stops and asks**; size 55.74 x 24.76 of 55.32 x 46.02 m, doors 1/24, rooms 9 |

The last state in full (code of 28 December 2026, 08:44 UTC, commit 4cc1fe2; every drawing from nothing but its file):

| drawing | walls (IoU) | missing / extra m | doors | windows | rooms | columns | stairs | lifts | posts of the front | floor area m2 | offices | questions | faults, silent |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Hadas 5, PDF | 0.990 | 0 / 0 of 836.9 | 106/106 | 88/88 | 101/101 | 64/64 | 10/10 | 10/10 | 178/179 | 4106 of 4106 | 16/16 | 3 | 0, 0 |
| Hadas 5, DXF | 0.995 | 0 / 0 of 837.2 | 106/106 | 88/88 | 101/101 | 64/64 | 10/10 | 10/10 | 179/179 | 4106 of 4106 | 16/16 | 3 | 0, 0 |
| Hadas 5, another office (PDF) | 0.978 | 0.7 / 5.4 of 837.9 | 106/106 | 88/88 | 101/101 | 64/64 | 10/10 | 10/10 | 175/179 | 4105 of 4106 | 16/16 | 3 | 2, 2 |
| Hadas 5, third hand: permit sheet | 0.990 | 4.3 / 0 of 836.8 | 106/106 | 88/88 | 100/101 | 64/64 | 10/10 | 10/10 | 175/179 | 4105 of 4106 | 16/16 | 4 | 3, 1 |
| … and one plan a page | 0.990 | 4.3 / 0 of 837.4 | 106/106 | 88/88 | 100/101 | 64/64 | 10/10 | 10/10 | 175/179 | 4106 of 4106 | 16/16 | 5 | 3, 1 |
| Hadas 5, old scan of floor 1 | 0.648, **stops and asks** | 30.4 / 74.7 of 213.9 | 23/26 +1 | 0/23 +27 | 17/26 +11 | 8/16 | 2/2 | 0/2 | 0/45 | 798 of 823 | 5/16 +2 | 12 | 145, 71 |
| Ofek 3, sixth hand: tender set | 0.971 | 0.1 / 0 of 759 | 81/81 | 97/97 +1 | 70/70 | 84/84 | 8/8 | 8/8 | 71/73 | 3278 of 3279 | 18/18 +1 | 2 | 1, 0 |
| Ofek 3, fifth hand: permit sheet of 3.4 m | 0.942 | 0.1 / 1.6 of 758.2 | 81/81 | 96/97 | 70/70 +1 | 84/84 | 8/8 | 8/8 | 73/73 +6 | 3277 of 3279 | 18/18 +1 | 4 | 3, 0 |
| Ofek 3, PDF | 0.976 | 0.1 / 0.1 of 759.5 | 81/81 | 97/97 | 70/70 | 84/84 | 8/8 | 8/8 | 73/73 | 3280 of 3279 | 18/18 +1 | 0 | 0, 0 |
| Ofek 3, DXF | 0.978 | 0 / 0.1 of 759.3 | 81/81 | 97/97 | 70/70 | 84/84 | 8/8 | 8/8 | 73/73 | 3279 of 3279 | 18/18 +1 | 2 | 0, 0 |
| Hadas 5, fourth hand, as it is | 0.978 | 14.8 / 0 of 835.7 | 102/106 | 87/88 | 85/101 +8 | 64/64 | 8/10 | 8/10 | 173/179 +7 | 4116 of 4106 | 13/16 +4 | 8 | 42, 13 |
| Ofek 3, fourth hand, as it is | 0.969 | 2.3 / 5.3 of 757.8 | 78/81 | 96/97 +2 | 68/70 +6 | 75/84 | 8/8 | 8/8 | 67/73 +5 | 3283 of 3279 | 16/18 +12 | 7 | 26, 10 |

How to read it
- First sight, the 17 files of the two middle columns sent as they are: **9 ended with a question or a message and without a building, 7 gave a building (the two old scans: a useless one), 1 crashed.** None of the seven was free of faults that no question pointed to.
- The last two strangers show what changed in between. The permit sheet (04:57) was taken apart into its eight drawings and named without any help, but its sliding windows became 95 doors, half of the glass front became solid wall, and the pipeline **did not stop**. Then came rules for what cannot stand: doors into the air, a stair or a lift that skips a storey, a storey that ends where its own drawing goes on. The tender set (06:11) **stopped with two questions, and both were true**: on two storeys an outer wall was not found. What it did not say: the roof plan beside the second floor was lost, and 41 of the wrong columns (chairs, bits of outer wall) stand in no question. Such a loss of a whole plan is asked about now. A person still has to look at the picture of every storey in `report/index.html`, whether it stopped or not.
- **What these numbers did not show** until 28 December, 10:00 UTC: no stair had a half landing, in no building read from a drawing. The comparison counted a stair as right when its flights were; now a missing or wrong landing is a fault of the stair (the numbers above are measured so). It was found in the pictures, as were missing and black inner walls behind stepped fronts. So the numbers of this table do not replace a look at `report/light/*_day.jpg`; the look around from every room (`light:seen`) now finds holes and black walls by itself.
- One round of repairs with the drawing itself took the permit sheet from 302 faults to 3 and the tender set from 320 to 1. That is the number for the next set of the **same** office, not for a new one.
- **The same sets drawn a little differently** (switches of `draw_d.py`, `draw_e.py`, `draw_f.py` that take one difficulty away) say how far a repair for one drawing carries to its neighbours. Before anything was repaired with them (07:28): seven of eight went through, with 1, 3, 5, 23, 25, 28 and **469** faults, one stopped. The four of the tender set were not quite blind even then: they were at hand during its repair, and one rule came from them (a roof without walls is asked about and no longer ends the run). Since then they have served for repairs too (storeys that lie askew, roofs in plain lines, the main entrance), so the table shows them **after** tuning: seven go through, with 1 to 29 faults; the eighth stops, rightly: two of its plans touch, and it asks for a page for each plan.

| variant | does it stop? | walls (IoU) | missing / extra m | doors | windows | rooms | columns | stairs | lifts | glass and doors inside offices | questions | faults, silent |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| tender set, one plan a page | goes through and asks | 0.971 | 0 / 0 of 759 | 81/81 | 97/97 +1 | 70/70 | 84/84 | 8/8 | 8/8 | 69.3/69.3 m, 15/15 | 2 | 1, 0 |
| tender set, sizes at doors and windows, not in lists | goes through and asks | 0.971 | 0 / 0 of 759 | 81/81 | 94/97 +1 | 70/70 | 84/84 | 8/8 | 8/8 | 69.3/69.3 m, 15/15 | 2 | 4, 3 |
| tender set, walls as two lines, no layers, no patterns | goes through and asks | 0.969 | 16.8 / 0 of 759.3 | 81/81 | 96/97 +1 | 66/70 | 84/84 | 8/8 | 6/8 | 7.8/69.3 m, 4/15 | 4 | 28, 0 |
| tender set: all three together | goes through and asks | 0.969 | 17 / 0 of 759.4 | 81/81 | 95/97 +1 | 66/70 | 84/84 | 8/8 | 6/8 | 7.8/69.3 m, 4/15 | 3 | 29, 13 |
| permit sheet, no plot drawn around the ground floor | goes through and asks | 0.941 | 0.1 / 1.6 of 757.8 | 81/81 | 96/97 | 70/70 +1 | 84/84 | 8/8 | 8/8 | 57.9/69.4 m, 15/15 | 4 | 3, 0 |
| permit sheet cut into one plan a page | goes through and asks | 0.944 | 0 / 1.6 of 758.2 | 81/81 | 94/97 | 70/70 +3 | 84/84 | 8/8 | 8/8 | 58.3/69.4 m, 15/15 | 4 | 7, 0 |
| black plot of Ofek 3, one plan a page | goes through and asks | 0.969 | 2.5 / 5.3 of 757.4 | 78/81 | 97/97 +3 | 68/70 +7 | 75/84 | 8/8 | 8/8 | 54.5/69.1 m, 14/15 | 9 | 27, 10 |
| permit sheet, building not turned on the sheet | **stops** | 0.574 | 241 / 233.7 of 750.2 | 55/81 +25 | 62/97 | 45/70 +21 | 56/84 +30 | 6/8 | 6/8 | 18/69.1 m, 5/15 | 6 | 153, 33 |

- The permit sheet cut into one plan a page gave **469 faults** at 07:28, 121 of them silent, and did not stop: every page took the direction with the most lines for its own main one, 0 degrees on the ground floor and 15 on the others (the wings stand at 75), so the ground floor lay 15 degrees askew under the others. Now such a storey is read again along the direction of the others, and a storey that lies on nothing ends the run with a question.
- The main entrance, a sliding door in the glass front, was lost on six of these 19 files at 07:28, without a question; now it is found, once and in the right place, on every one that gives a ground floor (18 of 18). If it is not found, the stage `site` asks which of the doors is the main one.
- What helps after a stop: the DXF of the same plans (Ofek 3 at first sight: PDF .839 and stopped, DXF .946), or a repair of the program with that drawing. One plan a page helps too, most of all where two plans touch on a sheet.
- A style that was repaired stays repaired: every drawing of the right column was read again from nothing, with one and the same code.
- The measure has a ceiling: an exact plan compared with itself gives walls .998 (Hadas 5) and .990 (Ofek 3, whose wings stand at 75 degrees). Kinds and names of rooms and sanitary ware are measured, but are no "faults": the dental clinic on the entrance floor of Ofek 3 is offered as an office for rent on every drawing, and no question is asked.
- All six invented hands are one author's idea of how offices draw; the sheets by real offices are the better witness, and they are few. No Israeli office's drawing has been tried (those found in public may not be used without the planner's permission); one real permit set would be the best next test.
- Ask a customer for DXF, or PDF straight from the drawing program, 1:100 or 1:50; one long sheet is fine. Scans, photos and PDFs made of picture tiles end with a question.

## By hand
Run one building and measure it (from `status/`):

    export SHOWCASE_ROOT=/path/to/a/building/folder      # building.json and input/
    python3 pipeline/read/cli.py && python3 pipeline/recognise/run.py
    python3 pipeline/plantest/compare.py ../buildings/hadas5/truth $SHOWCASE_ROOT --out $SHOWCASE_ROOT/report/compare

Good to know when reading the numbers
- Partitions and doors **inside** offices stand in `truth/data/layouts/`, not in the plan's `walls` (as for STATUS). They are counted in a column of their own, never as missing or extra.
- The drawings are deliberately uneven: one page is stored turned, texts cross lines, labels are in two languages in one block, thin walls are two lines without a fill, block walls are grey or hatched, windows have a post in the middle, plants and round tables look like door swings, `building.json` has wrong assumed heights and bearing on purpose (listed under `assumed`; the drawings say the right ones).
- `hadas5_plans.pdf` and `ofek3_plans.pdf` are the inputs; the files in `input/alternatives/` are the same buildings again, for tests. The reader takes only files that lie directly in `input/`.
- Only the drawing scripts need `reportlab` (tried with 5.0.1, not in `../requirements.txt`) and the fonts Liberation, DejaVu, FreeSans, FreeSerif. The drawings are in the repository, so nobody needs them to run the pipeline or the examination.
