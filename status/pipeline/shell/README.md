# Stages `shell` and `fitout`: from plans to the building

Input: `data/plan/<storey>.json`, `data/levels.json`, `data/offices.json`, `data/frames.json`, `building.json`. No coordinates of a building stand in the code.

    export SHOWCASE_ROOT=buildings/<id>
    python3 status/pipeline/shell/run.py  [--list | --only STEP | --level L02] [--jobs n]     about 20 s of CPU for five drawn storeys
    python3 status/pipeline/fitout/run.py [--list | --only STEP | --level L02] [--jobs n] [--tries n]     1 to 5 min of CPU per storey
    python3 status/pipeline/shell/test_shell.py [box ell slant low tower]                     invented houses, 15 s of CPU each; `--here` checks a finished building

| step | writes | script |
|---|---|---|
| `facade:<name>` | `bld_facade_<name>.glb`, z = 0 at the finished floor; name `roof` = outer walls of the head houses | `facade.py`, parts in `skin.py`; `decks.py` tells the viewer what the lamps below balconies and overhangs light |
| `exterior` | `bld_exterior.glb`, absolute heights: plinth, parapet, canopy, sign | `exterior.py`, `letters.py` |
| `roof` | `bld_<roof>.glb`, instances, lights | `roof.py`, plan by rule in `rooftop.py` |
| `models` | reception desks and laptop with the building's name instead of the mark of STATUS | `brand.py` |
| `floor:<plan>` | `bld_<plan>.glb`, instances, lights, inner doors | `../building/interior*.py`; ground floor and common rooms: `interior_public.py` |
| fitout `floor:<plan>` | `data/layouts/`, `fitout_<plan>.glb`, the storey again with its furniture | `../fitout/commons.py` (common rooms), `options.py` (four layouts per office), `drawn.py` (furniture for drawn partitions), `partitions.py` |

**What a plan may leave open** (`plans.py`, `filled`): depth of the outer wall (measured to the inner line), mullion lines, heights of windows and doors, windows and entrance as a whole (`openings.py`), what stands in a WC (`wet.py`), the roof (`rooftop.py`). Every value put in stands in `P["filled"]` of the plan or under "assumed" in the printed line.

**Where walls meet.** Slabs, floors, inner walls and ceilings end at the polygon `inner`; everything outside of it belongs to the façade, with the plaster on the room side and the closed panel above the ceiling behind the glazing. That plaster is cut at both faces of every inner wall that ends at it, on all storeys which share the façade: no piece of it is seen from two rooms, each takes the lamps of its own. A façade run goes from a to b with the outside on its right, depth counts inwards from the outer line.

**building.json**: `name`; `place.bearing` if `data/frames.json` has no north; `style.facade` {`main` curtain | punched | bands, `cladding`, `frame` (material ids), `module`, `spandrel`, `fins`, `window` {`sill`, `head`}, `tint`, `canopy`, `sign`}; `style.interior` white | warm; `style.ground` glazed | solid; `style.roof` {`plant`, `terrace`, `pv`, `cover` gravel | paving | membrane}. Drawn things win over `style`.

**A rule that fails never stops a storey.** The piece becomes a plain wall, a plain ceiling or an empty room and a line starting with `!` says which one and why (`safely` in `skin.py` and `interior_public.py`, `attempt` in `plans.py`); the fit-out goes on without the part that failed and lists it in `work/fitout_<plan>.json` (`missing`, `failed`). Exit code 1 is left for a step of `shell` that could not write its file, and in the fit-out for a storey without any model.

Faces of two materials in one plane are moved apart after every model (`lib/planes.py`). Without `SHOWCASE_ROOT` the shared scripts in `building/` and `fitout/` give the files of STATUS, byte for byte.
