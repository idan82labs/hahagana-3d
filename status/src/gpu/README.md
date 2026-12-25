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
| Moment | view at rest for 1.5 s, all files loaded, page visible, no photo, no performance test |
| Shown | when a picture differs from the one before it, made of half as many paths, by less than 1.2 % of white (root of the mean square of 48 patches): then it is as quiet as the drawn one. Change within 0.9 s |
| Back to WebGL2 | in the next frame, as soon as camera, hour, lamps, models or a setting change |
| Over for this visit | any error, a picture further than 25 % from the drawn one, no answer for two minutes |
| Over for a week | graphics card lost; one pass takes more than 30 ms even with the smallest number of paths at once; a clean picture would take more than 25 s; four batches of more than 0.4 s. Switching it off and on again tries once more |

`ctx.gpu.state` and `ctx.gpu.reason` tell the statistics panel what is going on, `ctx.gpu.progress.spp` how many paths per pixel the picture has.

## State, 25 December

Shown on a software graphics device (Chromium, SwiftShader or Dawn), small pictures:

- Order of events and all faults: `logic.mjs`. In the real app (office, 160 x 100): change without a black frame, edges in the same place, back in one frame, 155 MB for 415,000 triangles. That run was made before the rule of the table above; the rule itself has only been through `logic.mjs`.
- Light against the Rust path tracer on the same scene, red / green / blue: white furnace -0.1 %; office at 9:30 with 8 paths per pixel +0.8 / +0.2 / -0.6 %, the same after the denoiser; closed test room +1.8 / +2.1 / +2.7 % (too bright, cause in the memory of light, not found yet).
- Street at dusk (picture of 24 December): sky and street equal, the building only within the chance of few paths.

Not shown yet:

- that the traced picture has the same brightness as today's WebGL2 picture (aim: tiles of 1/16 within 3 %),
- speed and memory on a real graphics card, and with that the times in the table above; 1.2 % of white as the limit for a clean picture at full size,
- other browsers than Chromium, the hosted page, all modules of the app together.

## Known limits

- Cars, people and plants stand still in the traced picture. Cars stand where they were when the scene was packed, so near ones can jump at the change. Traffic and water in the distance stand still too.
- Not in the traced picture: lit signals, brake lights, headlamp beams on the road, the glow behind the sign, dirt in corners from screen-space occlusion.
- Exposure is held when tracing starts. If it was still settling, the traced picture keeps that value.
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
