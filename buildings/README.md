# Buildings

Every folder here is one building: the architect's plans go in, an interactive 3D showcase like the one of STATUS comes out. It has the storeys, openings and roof of the plans (stone, metal and glass of the fronts you say in `building.json`; elevations are used for heights only), furnished offices whose fit-out can be changed, the plot and its street, light for every hour of the day, named views and guided tours, on computers and phones.

## What you need
- **Floor plans** of every storey that looks different, as the drawing program wrote them: DXF, or PDF with lines (not a picture). One storey per page, or a long permit sheet with all storeys, sections and fronts (גרמושקה), which is taken apart by itself. DWG: save it as DXF first. A section or elevation gives the heights, a site plan or a north arrow the direction; without them you type them in.
- **From an Israeli permit file**: the main drawing in רישוי זמין is a DWF or DWFx file, which cannot be read, and old permits from the town's archive are scans. Ask the architect for the DXF, or for a PDF exported from the drawing program. Needed: all storeys, the roof (without it the building gets a flat one by rule and the report says so), one section, the site plan. Leave out: the form with names, ID numbers and signatures, survey, area calculation, existing state, demolition, traffic, drainage, structure and installations.
- **Not usable**: DWF, DWFx, Revit, ArchiCAD and SketchUp files, scans, photos, hand drawings and PDFs that hold only a picture. The program tries the pictures, sees that it cannot rely on what it finds, and stops with a question instead of building something wrong.
- **What to expect**: every office draws differently, and a style that the program has never seen stops with a question more often than it passes: of 17 such test files 9 stopped, 7 gave a building, each with faults that no question named, and 1 ended with an error. Two examples: a tender set came out with 8 of 10 metres of wall, 77 of 81 doors and 66 of 97 windows right and stopped with a true hint (on two storeys an outer wall had not been found); a long permit sheet went through with 95 doors too many. After one round of repairs with the drawing itself 1 and 3 faults were left of 320 and 302: that is what to expect from the next plans of the same office. So compare every storey in the report with its sheet, also when nothing was asked. A few faults go into `corrections.json`; if there are many, send the DXF of the same plans, or have the program repaired with this drawing (an AI coding assistant can do that). No permit set of an Israeli office has been tried yet. All numbers: `status/pipeline/plantest/README.md`.
- **Which buildings**: offices, with shops or a café on the ground floor, of up to 12 storeys (basements and roof included), 255 offices, 31 on one storey, about 160 m. Flats are not known (סלון, חדר שינה mean nothing to it; many small rooms stop the run). Basements are recognised by their title (קומת מרתף, חניון); one storey below the house and its yard has been tried (`plantest/cellar.py`), several have not. A car park gets concrete walls, columns, lamps, stores and plant rooms, but no ramp (the run says so in a question), no painted bays and no cars.
- A computer with Linux or macOS (Windows: inside WSL), 8 GB of memory or more, 5 GB of free disk space. `python3 status/pipeline/showcase.py doctor` says what is missing and how to install it, `bash status/pipeline/setup.sh` installs most of it.

## Step by step
```
python3 status/pipeline/showcase.py new mybuilding --plans plans.pdf --name "My building" --name-he "הבניין שלי"
python3 status/pipeline/showcase.py run mybuilding --to check         # reads the plans; what each drawing was taken for stands in work/log/read.log; then open buildings/mybuilding/report/index.html
python3 status/pipeline/showcase.py run mybuilding                    # builds everything, with quickly computed light, and visits it like a customer: report/visit/index.html
python3 status/pipeline/showcase.py serve mybuilding                  # look at it yourself: http://127.0.0.1:8080/mybuilding/
python3 status/pipeline/showcase.py run mybuilding --quality full     # fine light and the rooms behind closed windows on phones, for the finished version
python3 status/pipeline/showcase.py release mybuilding --out DIR      # a folder that any web server can show
```
`mybuilding` is a short name of your choice (small letters, digits, `-`), another one for every building. Measured on four cores without a graphics card, buildings of three and five storeys: the first version can be looked at after 6 to 10 minutes, the finished one after 15; the test visit of the first takes 25 to 60 minutes more, the picture behind the loading line and the test visit of the finished one 1.5 to 2.5 hours (`--to pack` leaves the visit out). A command that is started again only does what has changed since. An AI coding assistant can do all of this with you: give it the plans, it finds the instructions in `.claude/skills/new-building/`.

## The three files that people write
| | |
|---|---|
| `input/` | the plans as they came |
| `building.json` | what no plan says: names, address, place on the map and direction, façade style and materials, colours; also which storey and scale a sheet has, if the program took it wrongly (`"sheets"`). `new` writes a first one; the entries listed under `"assumed"` are guesses: put in the right values and take them off the list |
| `corrections.json` | what the program has misread. The report shows every storey over its sheet, with coordinates; one line removes a wall that was none, adds a door, or names a room (all of them: `status/PIPELINE.md`, section 3.4) |

Everything else (`data`, `assets`, `work`, `report`, the links `src`, `index.html`, `style.css`) is made by the program: never edit it, it is written anew and not kept in the repository.

## When something is wrong
- *The report asks something*: the questions stand at the top of `report/index.html`, most important first, with pictures, the value taken meanwhile and the line that settles each (for programs: `report/questions.json`).
- *A step stops*: the message says what to do next; the whole text stands in `work/log/`. `showcase.py status mybuilding` shows what is up to date and what would run.
- *A wall, a door, a room is wrong*: a line in `corrections.json`, then `run mybuilding --to check` again, and `run mybuilding` when the report is right: only what depends on the correction is made anew.
- *No space left*: `showcase.py clean mybuilding` removes caches, `clean mybuilding --all` everything but the three files above.
- *Too little memory*: `--jobs 1`.

`hadas5` and `ofek3` are invented buildings, drawn like real plans to test the pipeline: eight sheets of a long house with five storeys and a roof, and seven of a house whose wing stands at 75 degrees to the rest, three storeys and a roof. Their `truth` holds the exact plans; the pipeline reads it only with `--plans truth`.
