# The frame in WebGPU (`ctx.wg`), first of all for phones

Why the whole frame and not only the rays: a picture made with WebGL reaches WebGPU through the processor in the browsers that are out there, so the two cannot share a frame.

| Part | Files | Owner |
|---|---|---|
| Layer: what the renderer asks of WebGL2, answered by WebGPU. three.js and our own calls stay as they are | `layer.js`, `index.js` | lead |
| Shaders: our GLSL translated to WGSL before the page is published | `tools/wgsl/`, `assets/wg/programs.json` | lead |
| Live rays in every frame (mirror images) | `rays/` | rays |
| Path tracing at rest with the budget of a phone | `../gpu/` | path tracer |

Who gets it: iPhones from iOS 26, Safari from macOS 26, Chrome and Edge. Safari on older systems has no `navigator.gpu`; those visitors get the same renderer through WebGL, without live rays.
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
- One submission per frame, at most two frames under way (`join()`). No own `queue.submit` while a frame is being recorded.
- Uploads with `queue.writeBuffer/writeTexture`, at most about 4 MB per frame.
- Sizes for phones: storage buffers at most 128 MB each (the default limit), whole module within its budget. Count what you hold (`stats.bytes`).
- WGSL has to pass Tint (Chromium), naga and WebKit's compiler (`tools/wgsl/webkit.sh`, see `tools/wgsl/README.md`): plain WGSL, no pointers as function parameters to storage or workgroup memory, no experimental features. `enable f16;` only behind `has.f16`, always with a version without. Safari up to 26.5 does not know `enable subgroups;`.
- Rows of render targets run upwards as in WebGL: texel (x, y) belongs to `ndc = (2 (x + .5) / w - 1, 2 (y + .5) / h - 1)`. Depth is reversed (1 near, 0 infinitely far, 32 bit float).

## The way back
A shader without translation, a pipeline that the browser refuses, no memory, or more than twelve faults: the layer calls `fail`, `core/guard.js` notes it (`dropGpu`) and the page starts again with WebGL, at the same view. The same after a visit with WebGPU that the system broke off or that lost its device on the screen. The note holds for three days or until the next version. Tests: `src/core/test/guard.mjs`.

## The layer
- A program is found by its text: `hash(vertex) + hash(fragment)` is the key in `programs.json`. **Any change of a shader needs a new translation** (`tools/wgsl/README.md`), otherwise phones fall back to WebGL.
- `programs.json` also holds the pipelines that earlier visits needed. `prepare()` makes them in the background as soon as there is a device, the short ones first, and uses each once.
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
`rays.level` 0 … 4 from the quality ladder (−1: none), `rays.budget` in ms, `rays.shed` what it left out to keep it, `rays.stats { ms, rays, tiles, bytes }`.
