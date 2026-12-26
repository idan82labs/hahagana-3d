# STATUS Business House, Nesher: interactive 3D model

The whole building with its 93 offices, furniture options, plaza and surroundings, in real time in the browser. Three.js with own shaders, and an own ray tracing engine in Rust that runs both in the page (WebAssembly + GLSL) and as a native renderer.

**State: 25 December 2026.** Complete for a viewer on computers and phones. What is simplified, missing or not proven stands under [Known gaps](#known-gaps).

## Run it

```
python3 -m http.server 8080        # in the root of the repository
http://localhost:8080/status/      # WebGL2, no build step
```

`node tools/release.mjs --out dist --check` makes the packed version for hosting (see the head of the file). `node tools/poster.mjs` draws the pictures behind the loading line again, which is needed when the house or its surroundings look different in the opening view.

## Rendering: state against the specification

Checked against the code on 25 December. "Partly" names the approximation.

| | Works | Partly | Missing |
|---|---|---|---|
| Architecture | ray hierarchy built in Rust and walked in own shaders; several bounces of light, computed per floor by the Rust path tracer (sun, sky and lamps apart); samples collected over time and denoised; linear HDR, AgX | drawn picture plus live rays (mirror images, gathered light); progressive path tracing as photo mode, in Rust on the processor, started by hand; a path tracer for WebGPU in WGSL compute shaders ([src/gpu](src/gpu/index.js)) that refines the picture whenever the camera rests: comes with the best quality or from the quality menu ("Path tracing at rest"), on computers with a graphics card and for now only inside the building; its light differs from the Rust path tracer by −6.6 to +2.9 % in the views measured (office in the morning −1.8 %, entrance +2.9 %, lobby −6.6 %, not explained; empty test room within 1.9 %); in the three views measured inside it changes the average brightness of the live picture by at most .6 % and single areas by up to 4.7 %; its speed on a real graphics card is not measured | the moving picture is WebGL2 with GLSL, not WebGPU; drawing driven by the graphics card |
| Geometry | everything generated from the plan data in metres; bevels, joints, gaskets, screws, hinges as geometry | rounded furniture has a fixed tessellation; relief only by steep parallax (slats, wide joints) and normal maps; three or four fixed levels of detail with a soft change | adaptive tessellation, true micro displacement, clusters with continuous detail |
| Materials | GGX with compensation for multiple scattering, Fresnel, clear coat, cloth sheen, brushed metal; coated solar glass with its own transmission and absorption; textures without visible repeat; dust, wear, smudges, uneven roughness | texture sets have 1024 pixels: soft when seen from less than about 40 cm; two layers at most | |
| Light | sky computed for date and hour as HDR light source; lamps with real lumens, colour and beam; contact shadows; haze and volumetric clouds | shape of long and flat lamps simplified in the live rays; refraction only in flat panes | light shafts in rooms |
| Camera | exposure in real units, real focal lengths, temporal anti-aliasing, glare, vignette, local contrast | depth of field only in photo mode | |
| Performance | the quality finds its own place, on computers and phones: it climbs as far as the graphics card allows, up to every pixel, the densest rays and path tracing at rest, and gives way when fewer than 24 pictures a second hold, rays first and pixels last (14 steps on a computer; [ladder.js](src/core/ladder.js)); what has held is remembered for the next visit; timers per pass; a performance test in the quality menu; files arrive in order of importance; own level for phones with full textures and shaders, every pixel of the screen at rest, one storey in memory at a time ([Phones](#phones)); computers with a weak graphics card get the same renderer by themselves ([Weak computers](#weak-computers)); if the phone closes the page all the same, the next start is lighter, and the one after that leaves out the distance | memory limits are enforced on phones only, and tried on a simulated iPhone, not on a real one | measured frame rates: so far no real graphics card has been available |
| Checking | pictures from the running application, compared with the brochure by eye and by numbers and with path traced references; close-ups of 60 components from 20 to 50 cm, every fault measured and listed | the close-ups gave 186 faults: 144 repaired and checked, 25 repaired but not looked at again, 6 open (one that a visitor can see: on phones by day the top of the dark plinth with the letters STATUS in the lobby is 25 to 30 % too bright), 11 seen once and not confirmed; the moving camera was not examined | comparison of the whole material library with photographs |

## Phones

One level for all phones, made for the iPhone 15 and later. A browser gives no number for the memory a page may use, so the level is built against the published limits and counted byte by byte.

| Limit | Value | Source |
|---|---|---|
| Safari, a page on an iPhone | about 1.5 GB recommended; pages were closed at 1.5 GB (iPhone SE 3, iOS 17) and 2 GB (iPhone 17 Pro, iOS 26) | [WebKit 277848](https://bugs.webkit.org/show_bug.cgi?id=277848), [WebKit 264370](https://bugs.webkit.org/show_bug.cgi?id=264370), [Apple forum](https://developer.apple.com/forums/thread/823061) |
| what counts | graphics memory as well: it is assigned to the tab | [WebKit 256703](https://bugs.webkit.org/show_bug.cgi?id=256703) |
| largest texture | 4096 everywhere, 8192 on 98 % | [Web3D Survey](https://web3dsurvey.com/webgl2) |
| layers of a texture array | 512 everywhere | same |
| textures in one shader | 16 | same |
| compressed textures | ASTC on 99.9 % of iPhones and 99.6 % of Android phones, BC7 on 86 % of computers | [Web3D Survey](https://web3dsurvey.com/webgl2/extensions/WEBGL_compressed_texture_astc) |

| | iPhone level | after a crash | after a second one | computer |
|---|---|---|---|---|
| Textures of surfaces | 1024 px, 8-fold filter | 512 px | 256 px | 1024 px, 8-fold filter |
| Pixels when the picture rests | every pixel of the screen (up to 2.6 million) | up to 1.3 million | up to 0.8 million | every pixel |
| Shaders | complete | short | short | complete |
| Shadows | 4 cascades of 1536 px | 2 of 1024 | 2 of 1024 | 4 of up to 2048 |
| Models | finest for furniture, people and cars; middle for plants and street things | middle | middle | finest |
| People | yes | no | no | yes |
| Distance (city, Carmel) | yes | yes | no | yes |
| Live rays | no | no | no | yes |
| Memory of the whole page, counted on a simulated iPhone | 1,060 MB at rest, of it 840 MB graphics; 1,360 MB at the highest moment | 550 MB, highest 910 MB | 430 MB, highest 650 MB | |
| Download of a first visit | 184 MB, the first picture after about 25 MB | 101 MB | 89 MB | about 230 MB |

Between floors nothing piles up: rooms, furniture and light maps belong to the visited floor and leave with it. If Safari closes the page all the same, the next start is lighter by itself; "Medium" or more in the quality menu brings everything back.

## Weak computers

Graphics inside a processor cannot draw the full version: on an Apple M1 it made 2 to 6 pictures a second. Such computers, and for now every Mac, start with the fast version, which is that of the phones with the canvas of a computer: only the visited floor is furnished, and only Macs that draw with WebGPU have rays, those of the phones. It is decided before anything is loaded ([version.js](src/core/version.js)): by the name of the graphics card, and where the browser hides it by a measurement, a few hundredths of a second on a strong card, at most a fifth of a second. The weakest that start with the full version are the RTX 3050 of a laptop, the Radeon RX 6500M and the Arc A370M. If one of them turns out to be too slow after all (fewer than 20 pictures a second on the lowest step, for five seconds), the page starts again once as the fast version, with the same view, and keeps to it for 30 days; the same if the 3D view is lost before the first picture or within a minute after it. It never goes back by itself; the quality menu offers the other version.

For tests: `?lean=0` full version, `?lean=1` as on a phone, `?lean=2` as on a weak computer, `?card=NAME` pretends a graphics card. A browser that draws without a graphics card (test machines) gets the fast version unless the address says `lean=0`.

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
- Light: the map of each storey is .93 to 1.04 of the path traced light (10:30: 1.00 to 1.04, 17:00: .93 to 1.00, lamps .97 to .98).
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
| Separate plans for floors 6 to 10 | one plan is printed for all five; they get the same division and furniture, but floors 7 to 10 have other colours, and part of their open shelves are closed cabinets |

Contradictions in the material, and what the model follows: the pictures show 9 office floors, plans and text 10 (plans). The text names 7 lifts, the typical floor has 5 (plans). The north arrow of the brochure is wrong (map). The pictures draw the plot about 3 m longer than it is (survey). They also disagree on the roof over the topmost street balcony, which is in no plan: four show its front 15 to 30 cm behind the façade line, two about a metre further back (the four).

Every single assumption, with its confidence, is in `data/gaps.json` and in the application under "About the model".

## Known gaps

What is simplified or could not be checked, most visible first.

| Where | What | How much |
|---|---|---|
| Speed | the machine used for this work has no graphics card, so frame rates on a real one are not measured | the performance test is in the quality menu; one run on a real computer answers it |
| Phone | tried on a simulated iPhone only, neither memory nor speed on a real one; no live rays, so mirrors and polished metal show the room as a box with windows and lamps, without furniture and people; only the visited storey is in memory, so the well of the stairs shows no stairs above and below | 1,060 MB for the whole page at rest, 1,360 MB at the highest moment |
| Offices with another layout | the light on walls and ceiling is computed for the furniture that is drawn in the plan; a room that is switched to another layout keeps it. On computers live rays replace it when the view rests, on phones it stays | brightness against a traced picture of the new room: executive .87 to .92, clinic .85 to .87, open plan .67 to .75, studio .64 to .80, empty shell .47 to .53 |
| Outside by day | walls in the shade and balcony floors under open sky are darker than the path traced reference | walls 10 to 20 %, balcony floors 15 to 50 % |
| Photo mode | light of the sky at blue hour weaker than in the live picture | about a third of it at 19:27 |
| Glass by day | the brochure shows bright clouds in the façade; computed glass under a clear sky is darker, and only part of the difference is made up | about half way to the brochure's brightness |
| Mirror images | rays meet coarser copies of the models; stairwells have baked light only; plants and stairs outside are 1.4 to 2.3 times too bright in mirrors | median difference from the path tracer with live rays / without: lobby 10:30 22 / 46 %, 17:00 17 / 49 %, 20:30 21 / 23 %, lift 31 / 42 % |
| Evening | rooms at blue hour are drawn up to 2.5 times brighter than their lamps are, like the brochure does; the sky has a graduated filter; the hill in the haze has almost no contrast; roller blinds seen from inside are about 1.5 times too bright | |
| Cars | headlamps light the road only, not walls or people; bus type and livery are assumed | |
| Very near | textures get soft from less than about 40 cm; cars, the 60 people and plants are models for a distance of a metre and more | |
| Movement | no motion blur | |
| Windows | all 48 large shaders compile with Microsoft's compiler, up to 23 s of processor time each on this machine: the first start takes longer there, the next ones use the browser's store | not run on a real Windows computer |
| Light maps | grid of 3 to 6 cm in rooms, 10 to 25 cm outside: fine shadow lines of small things come from the live rays, not from the map | |
| Surroundings | two plants (prickly pear, banana) stand in as related kinds; leaves are flat and of one green from less than a metre; people read as computer figures from about three metres; the city buses of the 2023 panorama are left out; parking levels are not modelled | |

## Sources and licences

Brochure, project website, aerial photo and panoramas were used to look at and to measure; none of their pictures is in this repository. Models and most textures are own work. Third-party parts: OpenStreetMap (ODbL), Copernicus elevation and Sentinel-2 data, CC0 textures, open fonts (SIL OFL), three.js (MIT). The full list is in `data/credits.json`.

All plans, pictures and dimensions are for illustration only.
