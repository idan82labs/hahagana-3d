# Path tracer on the graphics card (`ctx.gpu`)

When the camera has been at rest for a moment, the graphics card traces the picture path by path (WebGPU, own WGSL shaders) and it fades in over the WebGL2 picture. Then it refines, up to 1024 paths per pixel. Any movement, another hour, other lamps or models: WebGL2 again in the next frame. The module is loaded on every computer, but it starts its threads and touches the graphics card only once it is switched on.

## Who does what

| File | Task |
|---|---|
| `index.js` | order of events: rest, scene, picture, refinement, movement, faults |
| `../rt/photo_scene.js`, `../rt/photo_images.js` | the scene of the page as triangles, materials, lamps, textures and sky, in slices of a few milliseconds (shared with photo mode) |
| `builder.js`, `build.js`, crate `engine/crates/rt-gpu` | ray hierarchy with eight children per node, light tree, tables; Rust in a thread of its own |
| `worker.js`, `scene.js`, `tracer.js`, `wgsl/` | graphics card in a thread of its own: upload in pieces, rounds of paths (begin, shade, mirrors, shadows, extend, settle), memory of light |
| `film.js`, `wgsl/denoise.wgsl.js`, `output.js` | sums of light and reflectance, denoiser for the light only (never for textures or direct sunlight), balance of what smoothing would lose, picture in tiles |
| `stage.js` | tiles into the HDR picture that `pipeline.source` shows, with the far view of WebGL2 behind it; exposure, white balance, glare and AgX stay those of the pipeline |
| `bench.js` | `ctx.gpu.benchmark()`: million rays per second (first hits, scattered, shadow), milliseconds per pass, time to the first pictures |

## When it takes over

| | |
|---|---|
| Switch | `store.set({ paths: 'auto' })` or `'off'`. Without this key it is off; `?gpu=1` switches it on for tests |
| Device | computer (no phone, no tablet), WebGPU on a real graphics card, storage buffers of at least 256 MB |
| Quality | high or ultra |
| Place | inside a storey. Outside it stays with WebGL2 for now (`only inside for now`; `?gpu=1` traces there too): see Known limits |
| Moment | view at rest for 1.5 s, all files loaded, page visible, no photo, no performance test. The first time also: house, rooms, people, trees and the far view are there, because whatever is missing outside is missing as light in every room (after one minute without them it begins all the same). The exposure has arrived (nobody waits longer than 8 s for it) |
| Shown | when a picture differs from the one before it, made of half as many paths, by less than 1.2 % of white (root of the mean square of 48 patches): then it is as quiet as the drawn one. Change within 0.9 s |
| Back to WebGL2 | in the next frame, as soon as camera, hour, lamps, models or a setting change |
| Not shown | a picture further than 25 % from the drawn one (the eye inside a wall or under the ground): that view stays with WebGL2 until something moves |
| Over for this visit | any error, the third such picture in a row, no answer for two minutes |
| Over for a week | graphics card lost; one pass takes more than 30 ms even with the smallest number of paths at once; a clean picture would take more than 25 s; four batches of more than 0.4 s. Switching it off and on again tries once more |

`ctx.gpu.state` and `ctx.gpu.reason` tell the statistics panel what is going on, `ctx.gpu.progress.spp` how many paths per pixel the picture has.

## The same light as the drawn picture

- Surfaces are those of the page: the table of materials, the stains, the shuffled tiles, wear, rain and lamps of `render/glsl/uber_surface.glsl.js`, `uber_wear.glsl.js` and `uber_light.glsl.js`, line by line in `wgsl/app.wgsl.js`, `bsdf.wgsl.js` and `path.wgsl.js`. **Whoever changes the look there has to change it here as well**; otherwise the picture changes when the view comes to rest.
- There are two skies. The eye sees the sky through a graduated filter (`render/sky.js`), directly and in mirrors; surfaces are lit without it (`skyLit`). `rt/photo_images.js` packs both, the second one below the first, `sky_at()` chooses. A rough reflection counts as light, a sharp one as a picture.
- Panes of a façade mirror the sky as the drawn ones do: without the graduated filter while the sun is high (share: smoothstep of its height from 3 to 20 degrees).
- From a room the view through the windows is held back (`render/exposure.js`, uPull). The tracer does that itself, where it knows what is outside, and tells the pipeline (`pipeline.sourceHeld`).
- The camera meters the traced picture as it meters the drawn one: it is exposed so that both are equally bright, at most 0.35 stops apart and never with a fixed exposure (`meter`). How bright the parts of the picture are against each other stays as traced; `stats.change.stops` says how much it was.

## State, 25 December

Change when the view comes to rest, in the real page with everything a visitor has (live rays and people too), software device, pictures of 160 x 100 with 4 paths per pixel. Mean: brightness of the whole picture on the screen; tiles: mean over 16 x 16 tiles, share of white; metering: how much the traced picture is exposed differently.

| View | Mean | Tiles | Worst tile | Metering | Light against the Rust path tracer |
|---|---|---|---|---|---|
| Lobby, 17:00 | +0.6 % | 4.7 % | 16 % | none | -6.6 %, not explained |
| Office L07-1, 9:30 | -0.5 % | 3.4 % | 15 % | +0.10 stops | -1.8 % |
| Office L07-1, 19:12 | -0.2 % | 4.7 % | 14 % | +0.03 stops | not comparable: the Rust engine does not know the lamp colour of each office (red -1.7 %, all together -14 %) |
| Entrance from the street, 15:30 (`?gpu=1`), older state | +1.9 % | 3.5 % | 20 % | none | +2.9 % |

The three views inside were measured with the live rays in their last state; they stay below the limits set for `paths: 'auto'` (mean 4 %, tiles 8 %). Not measured with the last state: the entrance (its row is some hours older), night, rain and all other rooms. The last column is from the older state too; why the lobby gets 6.6 % less light than in the Rust path tracer is not explained. The switch is off by default.

Whoever measures again has to wait after a change of the hour: the averages of the live rays need about 60 pictures after `pipeline.history.reset()`, otherwise the drawn picture still holds the light of the hour before.

Not shown yet:

- speed and memory on a real graphics card, and with that the times in the table above; 1.2 % of white as the limit for a clean picture at full size,
- other browsers than Chromium, the hosted page.

## Known limits

- Seen from a room, cars, people and plants outside stand still in the traced picture, and cars stand where they were when the scene was packed: near ones can jump at the change. Lit signals, brake lights, headlamp beams and the glow behind the sign are missing there.
- Outside (`?gpu=1` only) the street goes on: the drawn picture runs underneath, and what moves in it is taken from it. Checked at the entrance by day and at the junction at dusk; views from the air not yet.
- Not repeated from the drawn picture: edges rounded by the prepass, dirt in corners from screen-space occlusion, marks of hands next to door handles.
- 4K is traced at about 0.78 of its width and height (limit of 700 MB). While moving nothing is path traced.

## Switches for tests (query string)

`gpuspp` paths per pixel, `gpufirst` paths of the first picture, `gpuclean` % of white (see Shown), `gputri` triangles, `gputex` bytes of textures, `gpulook=0` surfaces of the Rust engine instead of those of the page.

## Tests

| Command | What it shows |
|---|---|
| `node src/gpu/test/logic.mjs` | who gets it and when, order of events, all faults; without graphics, ten seconds |
| `node src/gpu/test/takeover.mjs` | the real module with WebGL2 and WebGPU on a small scene |
| `node src/gpu/test/compare.mjs furnace room` | light against the Rust path tracer on the same scene |
| `node src/gpu/test/threads.mjs --bench` | both threads, interruption, other light, speed |
