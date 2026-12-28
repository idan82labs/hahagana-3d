# Stage `read`: the architect's files become drawings

    python3 status/pipeline/read/cli.py ROOT [--only plans.pdf#3] [--jobs 2] [--no-ocr]
    from cli import run;  run(Path(root), {"jobs": 1})  -> entries of sheets.json

Reads `ROOT/input/*` (PDF, DXF, PNG, JPG, TIF; folders below it are left out unless named with `--only folder/file`), `building.json` ("sheets") and `corrections.json` (op "scale").
Writes `ROOT/work/draw/<sheet>.json.gz` with a picture beside it, `work/sheets.json`, `work/heights.json`; formats: PIPELINE.md 3.2.
Exit 0 = fine, 3 = lines beginning with `?` must be answered first (no plan found, scale unknown). Needs PyMuPDF, numpy, scipy, shapely, scikit-image, opencv; `ezdxf` for DXF; tesseract with Hebrew and English data for pictures (without it everything but the texts of pictures works, and that is said).

| file | does |
|---|---|
| `cli.py` | which files and pages, two at a time, writes the results |
| `pdf.py` | painted paths and glyphs of a page -> lines, arcs, fills, texts as they are seen (clips, forms, layers, what later fills cover) |
| `dxf.py` | entities, blocks, hatches, dimensions of model space; units; several floors side by side |
| `raster.py`, `trace.py` | scans and pictures: upright, straightened, cleaned; dark areas -> fills, thin ink -> lines and arcs; picture tiles inside a PDF page |
| `ocr.py`, `outlines.py` | rows of letters in a picture, read by tesseract; letters that a PDF draws as shapes |
| `curves.py`, `hatch.py`, `shapes.py`, `parts.py` | true arcs, hatches -> areas, polygons, several drawings on one sheet, its frame and title block |
| `words.py`, `titles.py` | Hebrew into reading order, numbers, level marks; floor and kind from a title |
| `scale.py`, `same.py` | the vote for the scale; a plan without dimensions laid over the plans that have them |
| `sheets.py`, `north.py`, `heights.py` | what a sheet is, all sheets together, questions; north; storey heights |
| `view.py` | `view.py X.json.gz OUT.png [x0 y0 x1 y1] [--over]`: look at a drawing, or over its picture |

**Scale.** Printed dimensions on their own dimension lines count most, then a scale bar, `1:100` with the paper size, DXF units, level marks, printed areas, door leaves. All candidates stand in `scale.candidates`. A scale that only one kind of sign speaks for, or that would make doors 3 m wide, is asked. A person's scale wins.
**What a sheet is** comes from its largest titles; labels ("legend", "basement entry", "electrical closet") do not count, and drawn doors win over them.
**Pictures.** Everything read from one has the layer `picture`; words read by OCR have `conf` below 1.

Known limits: DWG only with `dwg2dxf` installed; names printed over walls or over dark furniture are lost in scans, and small numbers (below about 18 pixels) partly; hand lettering is read poorly; door swings end 5-15 degrees early in scans; a page of a PDF that is a photo is left out.

Tests: `python3 status/pipeline/read/test/test_read.py [names]` (an invented floor from `test/make.py`; under a minute).
