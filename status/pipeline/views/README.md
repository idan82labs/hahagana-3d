# Stage `views`: opening view, named views, tours, texts

    SHOWCASE_ROOT=buildings/ID python3 status/pipeline/views/run.py [--only shots|tours|facts] [--list]        about 10 s

Runs after `fitout` and `site`, but copes without them: no furniture = bare rooms, no surroundings = nothing in the way. No camera is typed in: every place is searched for and judged by what it sees.

| File | Writes | How |
|---|---|---|
| `shots.py` | `data/shots.json` | `opening` comes from the stage `site` (which keeps the way free). Front and rear: places at 14 angles, 24 distances, 7 heights; wanted are free sight, a natural lens, a low eye and a house that fills the picture. Whole house, ground in front and space above the roof line as in `../plot/eye.py`. Rooms: every place where a person fits, 72 directions: length of the look, windows at the side, nothing right in front |
| `tours.py` | `data/tours.json` | arrival on foot, the building from the air, an office floor, one day. Camera paths outside are tried until none touches a tree or a house; walks go through real doors. A step the building has no place for is left out |
| `facts.py` | `data/building.json`, `views` in `data/offices.json` where an office has none | sizes, entrance, directions of the façades, facts (areas, offices, café, shops, terrace), page "About": what comes from the plans, what was computed, what is assumed (`assumed` in building.json), rows of lamps below balconies (`../shell/decks.py`) |
| `sight.py` | nothing | sun, free floor and sight lines of a storey, trees and houses in the way, the viewer's projection |
| `words.py` | nothing | numbers, directions, street names in Hebrew and English |

The rules for the texts: only what the plans or the computation say, in both languages; no praise. Texts of your own go into `building.json` (`tagline`, `short`, `title`, `drive`, `links`); then run the stage again.

Formats: PIPELINE.md 3.6 and 3.9. Test: `python3 status/pipeline/views/test_views.py` (whole house in the picture on a wide screen and on a phone, no camera in a wall, walks connected, every text twice, the same files again).
