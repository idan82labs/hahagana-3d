# The frame in WebGPU (`ctx.wg`), first of all for phones

Why the whole frame and not only the rays: a picture made with WebGL reaches WebGPU through the processor in the browsers that are out there, so the two cannot share a frame.

| Part | Files | Owner |
|---|---|---|
| Layer: what the renderer asks of WebGL2, answered by WebGPU. three.js and our own calls stay as they are | `layer.js`, `index.js` | lead |
| Shaders: our GLSL translated to WGSL when the page is built | `tools/wgsl/`, `assets/wg/` | lead |
| Live rays in every frame (mirror images first) | `rays/` | rays |
| Path tracing at rest with the budget of a phone | `../gpu/` | path tracer |

## `ctx.wg` (null when the page draws with WebGL)

```js
ctx.wg = {
  device, queue,                    // one GPUDevice for everything: renderer, rays, path tracer share textures and memory
  has: { f16, subgroups, stamps, rg11, astc, floatFilter }, limits,
  texture(t),                       // GPUTexture of a THREE.Texture | null while it is not on the card. The first row is v = 0, as in WebGL
  buffer(b),                        // GPUBuffer of a WebGLBuffer of the layer
  encoder(),                        // the command encoder of this frame; ends the render pass that is open
  compute(label, run),              // run(GPUComputePassEncoder) in the encoder of this frame, in the order of the calls
  submit(),                         // sends what has been recorded (the pipeline does that at the end of every frame)
  frame,                            // number of the frame
}
```

Rules
- **Never wait.** Nothing in WebGPU can be read back at once: `mapAsync`, and use the answer some frames later.
- Pipelines are made with `create…PipelineAsync`; as long as one is not ready its pass is left out. No `create…Pipeline` in a frame.
- One submission per frame. No own `queue.submit` while a frame is being recorded.
- Uploads with `queue.writeBuffer/writeTexture`, at most about 4 MB per frame.
- Sizes for phones: storage buffers at most 128 MB each (the default limit), whole module within its budget. Count what you hold (`stats.bytes`).
- WGSL has to pass Tint (Chromium), naga (`$NAGA file.wgsl`) and WebKit's compiler. WebKit cannot be run here: write plain WGSL, no pointers as function parameters to storage or workgroup memory, no `unrestricted_pointer_parameters`, no experimental features. `enable f16; enable subgroups;` only behind `has`, always with a version without.
- Rows of render targets run upwards as in WebGL: texel (x, y) belongs to `ndc = (2 (x + .5) / w - 1, 2 (y + .5) / h - 1)`. Depth is reversed (1 near, 0 infinitely far, 32 bit float).

## The frame of a phone

1. shadow maps when the sun or what stands in it has changed
2. main pass at full size: `hdr` (rgba16float) and, when rays are on, `mirror` (rgba16float: direction of the mirrored ray as an octahedron x y, roughness + 2 · kind, weight = how much of what the ray brings is added), `depth` (depth32float). What the surface shader would have taken from the picture of the sky for a mirror is left out where the weight is above 0
3. `ctx.wg.rays.trace({ mirror, depth, w, h })` in compute → `rays.image` at half size (rgba16float, rgb = radiance in kilonits, a = length of the ray)
4. resolve: adds `weight · image`, sampled with depth and direction, then averages over time
5. glare, light meter, tones, grade → canvas. At rest: the path tracer
