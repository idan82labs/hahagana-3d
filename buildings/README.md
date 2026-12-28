# Buildings

Every folder here is one building: the architect's plans go in, an interactive 3D showcase like the one of STATUS comes out. It has the storeys, façades and roof of the plans, furnished offices whose fit-out can be changed, the plot and its street, light for every hour of the day, named views and guided tours, on computers and phones.

## What you need
- **Floor plans** of every storey that looks different, as the drawing program wrote them: PDF (lines, not a picture) or DXF, best one storey per page. DWG: save it as DXF or PDF first. A section or elevation gives the heights, a site plan or a north arrow the direction; without them you type them in.
- **Not usable yet**: scans, photos, hand drawings and PDFs that hold only a picture. The program tries, sees that it cannot rely on what it finds, and stops with a question instead of building something wrong.
- **Sizes**: office buildings of up to 12 storeys (basement and roof included), 255 offices, 31 on one storey, about 160 m.
- A computer with Linux or macOS (Windows: inside WSL), 8 GB of memory or more, 5 GB of free disk space. `python3 status/pipeline/showcase.py doctor` says what is missing and how to install it, `bash status/pipeline/setup.sh` installs most of it.

## Step by step
```
python3 status/pipeline/showcase.py new hadas5 --plans plans.pdf --name "Hadas 5" --name-he "הדס 5"
python3 status/pipeline/showcase.py run hadas5 --to check         # reads the plans; then open buildings/hadas5/report/index.html
python3 status/pipeline/showcase.py run hadas5                    # builds everything, with quickly computed light, and visits it like a customer: report/visit/index.html
python3 status/pipeline/showcase.py serve hadas5                  # look at it yourself: http://127.0.0.1:8080/hadas5/
python3 status/pipeline/showcase.py run hadas5 --quality full     # fine light, for the finished version; an hour or two
python3 status/pipeline/showcase.py release hadas5 --out DIR      # a folder that any web server can show
```
A command that is started again only does what has changed since. An AI coding assistant can do all of this with you: give it the plans, it finds the instructions in `.claude/skills/new-building/`.

## The three files that people write
| | |
|---|---|
| `input/` | the plans as they came |
| `building.json` | what no plan says: names, address, place on the map and direction, façade style and materials, colours. `new` writes a first one; the entries listed under `"assumed"` are guesses: put in the right values and take them off the list |
| `corrections.json` | what the program has misread. The report shows every storey over its sheet, with coordinates; one line removes a wall that was none, adds a door, or names a room (all of them: `status/PIPELINE.md`, section 3.4) |

Everything else (`data`, `assets`, `work`, `report`, the links `src`, `index.html`, `style.css`) is made by the program: never edit it, it is written anew and not kept in the repository.

## When something is wrong
- *The report asks something*: `report/questions.json` lists what had to be assumed, most important first, and which line settles it.
- *A step stops*: the message says what to do next; the whole text stands in `work/log/`. `showcase.py status hadas5` shows what is up to date and what would run.
- *A wall, a door, a room is wrong*: a line in `corrections.json`, then `run hadas5 --to check` again.
- *No space left*: `showcase.py clean hadas5` removes caches, `clean hadas5 --all` everything but the three files above.
- *Too little memory*: `--jobs 1`.

`hadas5` and `ofek3` are invented buildings, drawn like real plans to test the pipeline: eight sheets of a long house with a basement, and seven of a house with a wing that stands at 15 degrees. Their `truth` holds the exact plans; the pipeline never reads it.
