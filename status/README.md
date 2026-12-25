# STATUS Business House, Nesher: interactive 3D model

The whole building with its 93 offices, furniture options, plaza and surroundings, in real time in the browser. Three.js with own shaders, and an own ray tracing engine in Rust that runs both in the page (WebAssembly + GLSL) and as a native renderer.

**State: work in progress.** What is still missing is listed at the end.

## Run it

```
python3 -m http.server 8080        # in the root of the repository
http://localhost:8080/status/      # WebGL2, no build step
```

`node tools/release.mjs --out dist --check` makes the packed version for hosting (see the head of the file).

## Rendering: state against the specification

Checked against the code on 25 December. "Partly" names the approximation.

| | Works | Partly | Missing |
|---|---|---|---|
| Architecture | ray hierarchy built in Rust and walked in own shaders; several bounces of light, computed per floor by the Rust path tracer (sun, sky and lamps apart); samples collected over time and denoised; linear HDR, AgX | drawn picture plus live rays (mirror images, gathered light); progressive path tracing as photo mode, in Rust on the processor, started by hand; a path tracer for WebGPU in WGSL compute shaders ([src/gpu](src/gpu/index.js)) that refines the picture whenever the camera rests: offered in the quality menu ("Path tracing at rest"), off at first, on computers with a graphics card and for now only inside the building; its light agrees with the Rust path tracer within 1 % (test rooms, one office); its speed on a real graphics card is not measured | the moving picture is WebGL2 with GLSL, not WebGPU; drawing driven by the graphics card |
| Geometry | everything generated from the plan data in metres; bevels, joints, gaskets, screws, hinges as geometry | rounded furniture has a fixed tessellation; relief only by steep parallax (slats, wide joints) and normal maps; three or four fixed levels of detail with a soft change | adaptive tessellation, true micro displacement, clusters with continuous detail |
| Materials | GGX with compensation for multiple scattering, Fresnel, clear coat, cloth sheen, brushed metal; coated solar glass with its own transmission and absorption; textures without visible repeat; dust, wear, smudges, uneven roughness | texture sets have 1024 pixels: soft when seen from less than about 40 cm; two layers at most | |
| Light | sky computed for date and hour as HDR light source; lamps with real lumens, colour and beam; contact shadows; haze and volumetric clouds | shape of long and flat lamps simplified in the live rays; refraction only in flat panes | light shafts in rooms |
| Camera | exposure in real units, real focal lengths, temporal anti-aliasing, glare, vignette, local contrast | depth of field only in photo mode | |
| Performance | resolution and number of rays follow the graphics card; every pixel of the screen is drawn when the view rests; timers per pass; a performance test in the quality menu; files arrive in order of importance; own version for phones: smaller models and textures, one storey in memory at a time; if the phone closes the page all the same, the next start is lighter, and the one after that leaves out the distance | memory limits are enforced on phones only, and tried on a simulated iPhone, not on a real one | measured frame rates: so far no real graphics card has been available |
| Checking | pictures from the running application, compared with the brochure by eye and by numbers and with path traced references; close-ups of 60 components from 20 to 50 cm, every fault measured and listed | the list of faults from the close-ups is still being worked off | comparison of the whole material library with photographs |

## What is in here

| Folder | Content |
|---|---|
| `src/core`, `src/main.js` | start, state, quality levels, loading |
| `src/render` | frame pipeline, material system, instancing, sky, glass ([README](src/render/README.md)) |
| `src/rt`, `engine` | ray tracing in the page, the Rust engine ([README](engine/README.md)) |
| `src/world` | building, interiors, surroundings, far view |
| `src/ui`, `src/nav` | interface (Hebrew, English), camera, walking, tours |
| `data` | plans, levels, layouts, lights, materials, survey, gaps, credits |
| `pipeline` | the scripts that produce every model and texture |
| `qa`, `tools` | checks against the plans and pictures; packing, screenshots |

`CONTRACT.md` is the technical reference: coordinate frame, units, file formats, interfaces.

## How exact is it

- Floors 1 to 5 and the typical floor 6-10 are digitised from the brochure plans, then built from these numbers. The walls of the finished models stand within 3 mm of them (cut at 1.2 m on every floor).
- Every printed dimension was compared with the model. 19 of the 250 are measured to another edge than the one modelled; they agree once that is taken into account.

| Floor | Printed dimensions | Largest difference | Second person checked it |
|---|---|---|---|
| 1 | none (taken directly from the vector drawing) | | yes |
| 2 | 63 | 2.9 cm | yes |
| 3 | 61 | 2.5 cm | yes |
| 4 (latest division, 11 offices) | 55 | 0.8 cm | yes |
| 5 | 71 | 0.9 cm | yes |
| 6-10 | none (measured in the drawing) | 3.1 cm; office areas within 1.1 % of the printed ones | yes |

- The check of floor 3 was the most thorough: 298 distances between walls, measured again in the drawing, differ from the model by 0.6 cm on average and 2.6 cm at most. It found one fault, a 5 cm step in the wall of the men's toilet that the drawing does not have; it is corrected in the data of floors 3, 4 and 5.
- The floors were also checked against each other (`python3 pipeline/plan/stack_check.py`): lift shafts, stairs and shafts stand exactly above each other from the ground floor to the roof, and every column stands on the one below. The columns become thinner on the way up, as printed (1.30 m to 0.90 m, 1.70 m to 1.30 m). Two places differ between the pages of the brochure and are built as drawn: two columns near the short facade move by 0.20 m between floors 4 and 5, and the plan of floor 4 leaves out one wall beside the second staircase.
- Heights were never published. They are measured in the architect's pictures after solving the cameras: 3.80 m per office floor (about 90 % sure), 6.90 m for the ground floor (about 85 % sure).
- The position on the map comes from the concrete cores on the 2026 aerial photo, good to about 0.12 m.
- Roads, kerbs, markings, fences, trees and neighbours were surveyed on the 2026 aerial photo and on aerial panoramas from 2023. Cars, buses and the 60 people are own models and placed freely.

## What the published material does not contain

| Missing | What the model shows instead |
|---|---|
| Plan of the ground floor, lobby and shops | built from the pictures on brochure pages 11 to 14 and the lines of the floors above |
| Plan of the roof | built from the pictures on pages 4 and 5 |
| Car park: levels, entrance, ramp | a two-lane ramp at the rear corner, where the 2026 aerial photo shows a lane into the pit (own proposal); the parking levels are not modelled |
| Sections, ceiling heights, material specification | assumed: 2.95 m clear height in the offices, finishes after the pictures |
| Dimensions on floors 1 and 6 to 10 | scaled from the drawings, checked against the printed areas |
| Furniture and office numbers on floor 1 | own proposal |

Contradictions in the material, and what the model follows: the pictures show 9 office floors, plans and text 10 (plans). The text names 7 lifts, the typical floor has 5 (plans). The north arrow of the brochure is wrong (map). The pictures draw the plot about 3 m longer than it is (survey). They also disagree on the roof over the topmost street balcony, which is in no plan: four show its front 15 to 30 cm behind the façade line, two about a metre further back (the four).

Every single assumption, with its confidence, is in `data/gaps.json` and in the application under "About the model".

## Sources and licences

Brochure, project website, aerial photo and panoramas were used to look at and to measure; none of their pictures is in this repository. Models and most textures are own work. Third-party parts: OpenStreetMap (ODbL), Copernicus elevation and Sentinel-2 data, CC0 textures, open fonts (SIL OFL), three.js (MIT). The full list is in `data/credits.json`.

All plans, pictures and dimensions are for illustration only.
