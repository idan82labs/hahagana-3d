# The frame in WebGPU (`ctx.wg`), first of all for phones

Why the whole frame and not only the rays: a picture made with WebGL reaches WebGPU through the processor in the browsers that are out there, so the two cannot share a frame.

| Part | Files | Owner |
|---|---|---|
| Layer: what the renderer asks of WebGL2, answered by WebGPU. three.js and our own calls stay as they are | `layer.js`, `index.js` | lead |
| Shaders: our GLSL translated to WGSL before the page is published | `tools/wgsl/`, `assets/wg/programs.json` | lead |
| Live rays in every frame (mirror images) | `rays/` | rays |
| Path tracing at rest with the budget of a phone | `../gpu/` | path tracer |

Who gets it (`metal` in `core/version.js`): Macs without asking, in Safari from 26.4 on (older ones flicker on the canvas, [WebKit 301627](https://bugs.webkit.org/show_bug.cgi?id=301627)) and in Chrome; iPhones and iPads with Safari from 26.4 on only since release 33 if the visitor switches the live rays on, because with them the page takes 1.0 to 1.4 GB instead of .7 to .8 and an iPhone closes it at 2 (`live` in the same file). Everybody else, older Safari, Chrome and most apps on the iPhone, Android, Windows, gets the same renderer through WebGL, without live rays.
`?wg=1` WebGPU, with the way back to WebGL · `?wg=2` WebGPU whatever happens (tests) · `?wg=0` WebGL · `?wgrec=1` keeps the texts of the shaders and what was needed, for `tools/wgsl`.

## `ctx.wg` (null when the page draws with WebGL)

```js
ctx.wg = {
  device, queue, adapter,           // one GPUDevice for everything: renderer, rays, path tracer share textures and memory
  has: { f16, subgroups, stamps, rg11, astc, floatFilter }, limits,
  texture(t),                       // GPUTexture of a THREE.Texture | null while it is not on the card. The first row is v = 0, as in WebGL
  textures,                         // goes up whenever a texture has been made anew: bind groups that hold one are out of date
  buffer(b),                        // GPUBuffer of a WebGLBuffer of the layer
  use(...x),                        // marks what the commands of this moment use, so that nobody overwrites it before they are sent
  encoder(), compute(label, run),   // the command encoder of this frame; run(GPUComputePassEncoder), in the order of the calls
  submit(),                         // sends what has been recorded (the end of a frame does that)
  frame, busy, ms,                  // number of the frame, frames under way, time the card needs for one (smoothed)
  base,                             // true: sky and picture passes can be drawn without waiting for the compiler
  gl, layer,                        // gl.adopt(GPUTexture): a WebGLTexture that is that texture; gl.arrived(buffer): has readPixels come in?
}
```

Rules
- **Never wait.** Nothing in WebGPU can be read back at once: `mapAsync`, and use the answer some frames later. `readPixels` only works into a buffer.
- Pipelines are made with `create…PipelineAsync`; as long as one is not ready its pass is left out. No `create…Pipeline` in a frame. Safari makes the code for the chip only at the first use: do that with an empty draw or dispatch off the screen (`touch()` in `layer.js`).
- Nothing that asks Safari's graphics process for an answer while shaders are being made: the page stands still until it comes, once for 5 seconds. These do: `getMappedRange` ([RemoteBufferProxy.cpp](https://github.com/WebKit/WebKit/blob/main/Source/WebKit/WebProcess/GPU/graphics/WebGPU/RemoteBufferProxy.cpp)), a new size of the canvas and the end of every frame that has drawn on it, `copyExternalImageToTexture`, reading the canvas, and any call at all once the 2 MB that both processes share are full. So: `layer.fetched(f)` for every look into mapped memory, no `mappedAtCreation`, the canvas gets its size before the first shader.
- Textures are filled only through the layer (own buffer, then `copyBufferToTexture`). `writeTexture` loses levels in Safari 27.2 when the card is busy and idle by turns: black surfaces.
- No indirect draws or dispatches for small work (Safari checks them again in every frame; 100 µs each in Chrome), loops with a fixed count written out and no `switch` in long shaders (WebKit adds a counter in memory to every loop and every branch of a `switch`: [MetalFunctionWriter.cpp](https://github.com/WebKit/WebKit/blob/main/Source/WebGPU/WGSL/Metal/MetalFunctionWriter.cpp)), no command buffer longer than 3 s.
- One submission per frame, at most two frames under way (`join()`). No own `queue.submit` while a frame is being recorded. In Safari pipelines and submissions are lined up behind your back, see *Three seconds* below: a `create…PipelineAsync` may take its time.
- Uploads with `queue.writeBuffer/writeTexture`, at most about 4 MB per frame.
- Sizes for phones: storage buffers at most 128 MB each (the default limit), whole module within its budget. Count what you hold (`stats.bytes`).
- WGSL has to pass Tint (Chromium), naga and WebKit's compiler (`tools/wgsl/webkit.sh`, see `tools/wgsl/README.md`): plain WGSL, no pointers as function parameters to storage or workgroup memory, no experimental features. `enable f16;` only behind `has.f16`, always with a version without. Safari up to 26.5 does not know `enable subgroups;`.
- Rows of render targets run upwards as in WebGL: texel (x, y) belongs to `ndc = (2 (x + .5) / w - 1, 2 (y + .5) / h - 1)`. Depth is reversed (1 near, 0 infinitely far, 32 bit float).

## The way back
A shader without translation, a pipeline that the browser refuses, no memory, or more than twelve faults: the layer calls `fail`, `core/guard.js` notes it (`dropGpu`) and the page starts again with WebGL, at the same view. The same after a visit with WebGPU that the system broke off or that lost its device on the screen. The note holds for three days or until the next version. Tests: `src/core/test/guard.mjs`.

## The layer
- A program is found by its text: `hash(vertex) + hash(fragment)` is the key in `programs.json`. **Any change of a shader needs a new translation** (`tools/wgsl/README.md`), otherwise phones fall back to WebGL.
- `programs.json` also holds the pipelines that earlier visits needed. `prepare()` makes them in the background as soon as there is a device: first the maps of the sky and the passes of every picture, then what the page has asked for, what is largest in the picture first, then the usual first view. What the first picture does without (glare, local tones, stars, shadows, rays) comes after it, one after each picture. One at a time in Safari, which makes them on one thread anyway, four at a time in Chrome.
- **Long texts are shared.** Compiling is paid by text: on an M1 in a virtual machine about .2 s for each pipeline, 10 ms more for each KB of the pixel shader and 15 ms for each KB of the vertex shader; a second pipeline with the same two texts takes 20 to 80 ms. So all surfaces have one pixel text (`ONE` in `render/glsl/lite.glsl.js`: what a thing is comes with its corners), one more for things with holes and one for leaves. Two texts are only equal for Metal when their bindings are too, so a program of such a group declares every texture of the group. Never two pipelines with the same text at once: both would pay.
- `ready(re)`: are all programs with such names there? Passes that can come later ask before they draw (`gfx.there` in `render/pipeline.js`).
- Uniforms: one block per program, copied into a ring of 4 MB before each draw (group 0, dynamic offset). Textures and samplers: group 1, `2k` and `2k + 1`.
- Several draws in one call (`WEBGL_multi_draw`): `gl_DrawID` travels in the upper half of the instance index, `gl_InstanceID` in the lower half.
- `test.corners = 3` (each draw without its triangles), `test.timers(true)` and `test.timers()` (time of the card per pass) are for measurements: `tools/iphone/perf.js`.

## The frame of a phone
1. shadow maps when the sun or what stands in it has changed
2. main pass at full size: `hdr` (rgba16float), `mirror` (rg32uint), depth (depth32float, cleared, not kept). `hdr.a` is the memory of the resolve (`render/taa_lite.js`)
3. `ctx.wg.rays.trace({ mirror, w, h, first, still })` in compute → `rays.image`, read by the main pass of the **next** frame, so that surfaces are blended with their mirror image where they are shaded and nothing has to be drawn twice
4. resolve over time, glare, light meter, tones, grade → canvas. At rest: the path tracer

### What a pixel asks for (`render/glsl/mirror.glsl.js`)
`mirror` = 0, 0: nothing to trace. Otherwise
- `x` = direction as an octahedron, 13 bits u | 13 bits v << 13 | 6 bits weight << 26 (`weight = (w6 / 63)²`, how much of what the ray brings will be added)
- `y` = distance along the view with the low 8 bits taken away | roughness << 3 | kind. Roughness, 5 bits, logarithmic: 0 = below .028, else `.03 · 2^((r − 1) / 6)`. Kind: 1 solid, 2 pane seen from outside, 3 pane seen from a room, 4 coloured metal

The weight fades out between roughness .32 and .42. The nearest pane overwrites what is behind it.

### What comes back
`rays.image`: GPUTexture rgba16float, rgb = mirrored radiance in kilonits (not weighted), a = distance of the surface it belongs to (0 = nothing), null as long as nothing is valid. `rays.scale`: pixels of the picture per texel, set inside `trace`. The main pass looks up the place of the surface in the last frame (`uPrevViewProj`, `uv · size / scale − .5`), takes the four texels whose distance fits, and falls back to the mirrored sky and room of the maps where none does.
`rays.level` 0 … 4 from the quality ladder (−1: none), `rays.budget` in ms, `rays.shed` what it left out to keep it, `rays.stats { ms, rays, bytes }`, `rays.passes.ready`, `rays.weight` 0 … 1: how much of the image the main pass may take.

## Three seconds, and what happens after them
From 27.1 on Safari ends its graphics process by itself when a command buffer is not complete three seconds after it was handed over; everything in front of it counts (WebKit, `Queue.mm`, `commitMTLCommandBuffer`). In December 2026 three of five visits on GitHub's virtual Macs ended like that. So:
- one pipeline at a time, whoever asks for it (`prepare()`, the rays, the path tracer: `createRenderPipelineAsync` and `createComputePipelineAsync` of the device stand in one line), and none is begun before everything that was handed over is complete: on a virtual Mac nothing is completed while Metal compiles, two long ones in a row took 3.1 s;
- while a **long** one is made nothing is handed over and no picture is begun; one picture comes before the next pipeline. Long = more than a second by this estimate: 200 ms, 15 ms more for each KB of the vertex shader and 10 ms for each KB of the pixel or compute shader (measured on such a Mac at the first visit), times `pace`: what the last new texts really took here against their estimate, but never less than .6, because what comes out of Metal's store is fast and says nothing about the next text;
- **a real phone does not pay for that.** The layer watches what it hands over while a short pipeline is being made. Complete before the pipeline is there, twice (`beside` > 1): the compiler works beside the card, and nothing is held back any more. Complete only after it, twice (every Safari before 27.2, where the compiler works on the thread that draws, and virtual Macs): then no picture is begun during any pipeline, because the whole page would stand still at the end of that picture; it comes right after the pipeline;
- a picture may need a pipeline that no visit before has needed. Things in the main pass stay out until theirs has been made, out of turn (`wg.owed`: how many are missing). Other passes make it at once, in front of everything that is under way; so before the first picture, and for 3 s after such a case, a picture is only begun when nothing else is under way;
- what is under way is counted. Uploads, zeros and maps of the sky leave in portions of 4 MB, one when the last one is complete, and a picture is only begun when no portion is left over;
- no texture reaches a shader or a pass with a level or layer that nobody has written: Safari would fill all of them with zeros at once, 616 buffers and 115 MB for the arrays of the surfaces. The layer does that itself, one portion between two pipelines (`blank()`, `stats.zeros`: bytes in the background, bytes at once);
- copies that go in front of a picture are written down first and become commands when they are handed over (`front()`). From 27.1 on Safari forgets what waiting commands are going to fill as soon as others are handed over before them, and writes its own zeros there. So a texture is announced (`told()`) before a bind group, a pass or a copy uses it: what is only written down for it becomes commands then;
- a picture that was left out says nothing about the quality: `wg.paused` = when the last one was, `core/climb.js` waits half a second after it. `wg.ms` only counts pictures during which no pipeline was being made;
- `wg.stats.slow` keeps the twelve submissions that took longest until they were complete: `[ms, what was in it, when (s), the pipeline that was being made]`. Tests that draw without `join()` wait for `wg.settled()` before a picture, otherwise things may be missing in it;
- the page hears of the end through `device.lost` with the reason `destroyed` and an empty message, exactly as if it had destroyed the device itself. Only `leave()` does that, and says so (`gl.left`). Everything else counts as a lost 3D view: `core/guard.js` starts the page again at the same view, on a Mac with WebGPU the first time and with WebGL the second time, on a phone with WebGL at once, and the wish for live rays is taken back;
- when a page is left Safari keeps its textures and buffers until the garbage collection of the next page comes round to them: a second visit in the same tab had 1.96 GB, an iPhone allows about 2. `leave()` (`index.js`) therefore destroys all of them at `pagehide`; `device.destroy()` alone frees nothing there.

## The live rays (`rays/`)
Hierarchies come from `src/rt` (Rust in a worker, the same as on computers, with the budgets of `phone`), light at the hit from what the renderer keeps anyway: sun shadow maps, sky, probes, light maps, lamps of the ceilings. No chance anywhere, so nothing has to calm down.

| Pass (`wgsl/passes.wgsl.js`) | What it does |
|---|---|
| collect | which small pixels mirror, which of them get a ray in this frame; a word per tile of 8 x 8 for the passes behind |
| trace | the walk alone (`wgsl/trace.wgsl.js`): it wants few registers |
| shade | the light alone (`wgsl/shade.wgsl.js`): many registers, short |
| soft, coarse, blur | rough surfaces (from roughness .028): 16 looks into a pyramid of what the rays have brought, spread as GGX does |
| settle | average over up to 7 frames, read where the mirrored point was seen in the last one, bounded by what the rays around have found now |

| Level | big pixels per small one | of the small pixels get a ray per frame | cost against level 2 | bytes per big pixel |
|---|---|---|---|---|
| 0, 1, 2 | 2 x 2 | a quarter, half, all | .4, .6, 1 | 8 |
| 3, 4 | 1 | a quarter, half | 1.6, 2.4 | 29 |

What is rough or weak gets a quarter at every level. At rest blocks of 2 x 2 tiles sleep as soon as the averages in and around them are complete and nothing moves there: they have work in every fourth frame only, then for all of their smooth pixels at once, after 64 frames for a quarter of them. Whatever begins to move, to mirror or to stop wakes them within one turn (`test/sleep.js`).

What we have learned from measuring on Macs (Safari 27.2 and Chrome, M1), and keep to
- One compute pass, no copy inside it: a pass with a copy behind it costs .3 ms. Answers of the card (`stats.ms`, `stats.rays`) therefore come every 4th frame, and never in Safari, which has no clock for them: a look into mapped memory waits there until the compiler is done.
- Not `dispatchWorkgroupsIndirect`: .1 ms per call in Chrome even with nothing to do. Every group looks for its share itself and returns at once if there is none.
- No `var<workgroup>` arrays in the walk: WebKit lets one ray clear them while the others wait.
- A loop that does all kinds of steps in one turn (`loop: 'all'`) is faster than one step per turn by a quarter. Sorting rays by direction brings nothing: neighbours in the picture are the best order there is.
- Numbers that live across a texture look-up are what costs most: `shade()` therefore fetches first and computes the surface late.

Rooms: a wall that is not in the hierarchy must not show as sky. Rays begin inside only on the storey whose shell is complete (`ctx.rt.inside`), and one that has left the building brings something back only if it went through a pane. Everything else returns a = 0 and the main pass keeps what it had.

Start: the seven kernels are made one after the other once the first picture is shown (`moments()` in `index.js`), then the textures that nothing has used yet come to the card, one per picture, then `weight` rises within ten frames. Pictures with `frames=N` get them at once.

Checks: `await __STATUS.rt.bench()` in the page (walks, light, whole frames, with a picture); on Macs `tools/iphone/run.txt` with `--spy ../../src/wg/rays/test/mac.js --walk walk_none.json`; `test/run.mjs` with recorded views (`record.js`) against the processor and against the shader of the computer version. `?rays=N` holds a level, `?rayparts=1` fills `stats.parts` (ms per pass).
