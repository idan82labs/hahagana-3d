# Renderer interfaces (who provides what)

World space = three.js world (Y up, metres). Radiance = kilonits, illuminance = kilolux. Shared uniforms: `globals.js` (`G`).

| file | owner | exports |
|---|---|---|
| `pipeline.js` | Pipeline | `create(ctx) → { targets, resize(w,h), render(dt,ctx), collect(), addPass(stage, fn), history.reset() }` |
| `shadows.js` `gtao.js` `taa.js` `bloom.js` `exposure.js` `grade.js` | Pipeline | used by pipeline.js; `shadows.js` also exports GLSL `SHADOWS` |
| `materials.js` | Materials | `create(ctx) → { prepare(object3D, opts), uber(variant), setOffice(index, {palette, lamp, flags, layout}), setLampChannels({...}), table }` |
| `instancer.js` | Materials | `create(ctx) → { add({asset, items, office?, palette?, cast?, group?}) → handle, remove(handle), update }` GPU-instanced, frustum + distance culled, LOD0/1/2 |
| `sky.js` | Sky | `create(ctx) → { update, sunAt(hours), … }`, GLSL `SKY` |
| `glass.js` | Glass | `create(ctx)`-style factory used by materials.prepare() for `glass_*` ids |
| `glsl/common.glsl.js` | Pipeline | `COMMON`: constants, saturate, luma, hash/blue-noise, octahedral normals, depth→position, dithering |
| `glsl/brdf.glsl.js` | Materials | `BRDF`: GGX/Smith/Fresnel, split-sum approximation, clear coat, sheen |
| `../rt/trace.glsl.js` | Engine | `RT`: `bool rtTrace(vec3 ro, vec3 rd, float tmax, out RtHit h)`, `bool rtOccluded(...)`, `vec3 rtShade(RtHit h, vec3 ro, vec3 rd)` + `rtUniforms` |

GLSL functions other files may rely on
- `SHADOWS`: `float sunShadow(vec3 wpos, vec3 n)` 0..1 (needs only `G`).
- `SKY`: `vec3 skyRadiance(vec3 dir)` (env cube / sky-view LUT, no sun disc), `vec3 skyIrradiance(vec3 n)` (from `uSkySH`), `vec3 applyAerial(vec3 color, vec3 wpos)` (aerial perspective from the camera).
- `BRDF`: `vec3 envSpecular(vec3 N, vec3 V, float rough, vec3 F0)` (samples `uEnv`).

Mesh protocol (set by `materials.prepare` / `instancer`, consumed by the pipeline)
- `mesh.material` = main pass material (writes `layout(location=0) out vec4` HDR radiance; alpha = 1).
- `mesh.userData.depthMaterial` = prepass material: writes view normal (octahedral, rg) + roughness (b) + flags (a) to the normal target, and depth. Alpha-tested foliage tests here too; the main pass then runs with `depthFunc = Equal` where possible.
- `mesh.userData.shadowMaterial` = depth-only material for the sun cascades; `null` = does not cast.
- `mesh.layers` = `LAYER.OPAQUE | GLASS | OVERLAY | PROXY` (globals.js). PROXY meshes are never drawn, only sent to the ray tracer.
- After adding/removing meshes call `ctx.pipeline.collect()` (cheap, debounced to the next frame). After moving the sun, exploding floors or switching a layout call `ctx.pipeline.invalidateShadows()`.

Pipeline targets: `hdr` RGBA16F, `normal` RGBA8, `depth` DEPTH_COMPONENT32F texture (shared by prepass and main pass), `sceneCopy` RGBA16F with mips (read by glass), `ao` R8, `history` ×2.
Pass order: shadows (only when dirty) → prepass → GTAO → opaque + sky → copy → glass → TAA → exposure/bloom → grade → canvas. `addPass('afterOpaque'|'afterGlass'|'afterTAA'|'overlay', fn)` for extras (e.g. selection outline, photo mode blit).

Geometry attributes after `prepare()`: `position, normal, uv (metres), aMat (material index), color (tint.rgb, ao.a), aOffice, uv1 (lightmap), aPane` – all primitives of a node are merged into one draw call.
