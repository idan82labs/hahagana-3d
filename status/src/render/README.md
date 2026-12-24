# Renderer interfaces (who provides what)

World space = three.js world (Y up, metres). Radiance = kilonits, illuminance = kilolux. Shared uniforms: `globals.js` (`G`).

| file | owner | exports |
|---|---|---|
| `pipeline.js` | Pipeline | `create(ctx) → { targets, resize(w,h), render(dt,ctx), collect(), invalidateShadows(sphere?), addPass(stage, fn), history, lens, source, stats, setView(name) }` + the pass objects `shadows gtao taa bloom exposure local grade`, see *Pipeline controls* |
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

## GLSL prelude (Pipeline, `glsl/common.glsl.js`)
- `import { COMMON, VERTEX, G_DECL } from './glsl/common.glsl.js'`. `COMMON` (= `G_DECL` + helpers, include-guarded) declares **every** uniform of `G`; put it first in the fragment shader and never declare a `G` uniform yourself. In vertex shaders use `${G_DECL}` or `${COMMON}` the same way. Types that matter: `uFrame`, `uShadowCount`, `uOfficeCount` are `int`; `uAerialTex` is `sampler3D`; `uAlbedoArr/uNormalArr/uArhArr` are `sampler2DArray`; `uShadowTex` is `sampler2DArrayShadow` (use `sunShadow()` only).
- Use `glslVersion: THREE.GLSL3` + `ShaderMaterial` (three adds precision lines, `position/normal/uv`, `modelMatrix/viewMatrix/projectionMatrix`).
- `VERTEX`: `clipPosition(worldPos)`; use it for `gl_Position` in main, prepass and shadow shaders (it is `invariant`; the main pass tests depth with EQUAL). Shadow shaders get the light camera through the same matrices.
- `COMMON` functions: `PI TAU INV_PI`, `saturate sq pow5 max3 min3 luma srgbToLinear linearToSrgb`, `hash11 hash12 hash22 hash13 hash33`, `float blueNoise(gl_FragCoord.xy, channel 0..7)`, `vec2 blueNoise2(gl_FragCoord.xy)`, `vogelDisc(i,n,phi)`, `octEncode octDecode basisFromNormal`, `linearDepth(d)`, `worldFromDepth(uv,d)`, `isSkyDepth(d)`, `dither8`.
- Added to `G`: `uSceneTex` (opaque copy, linear HDR with blurred mips; **a = distance along the view axis in metres**, sky 6e4), `uSceneMips`, `uSceneDepth` (raw, → `linearDepth()`), `uSceneNormal`, `uBlueNoise`, `uClipFar`, `uZ`, `uPixelAngle` (metres per internal pixel at 1 m). Screen uv = `gl_FragCoord.xy / uResolution` for all of them and for `uAOTex`. `uSceneDepth` is attached to `hdr`: it can be sampled only while drawing into another target (own passes in the hooks). Materials and glass that need the distance of the background read `textureLod(uSceneTex, uv, lod).a`.
- `uViewProj/uInvViewProj` = the jittered matrices used for rasterising this frame; `uPrevViewProj` = previous frame, unjittered; `uJitter` in pixels.
- **Depth is reversed** inside the pipeline when `EXT_clip_control` exists (32F, near = 1, far = 0); outside `pipeline.render()` the GL state is the normal one, so your own LUT / cube passes are unaffected. Use three.js depth funcs as usual (`LessEqualDepth` …, three swaps them), never compare raw depths yourself. Sky / anything at infinity: `gl_Position = vec4(xy, uClipFar, 1.)`, `depthWrite:false`, `depthFunc: LessEqualDepth`.
- Prepass target (`depthMaterial`, `layout(location=0) out vec4 o`): `o = vec4(octEncode(viewNormal), roughness, flags)`. flags (a): `0` static, `1` moving or swaying (foliage, vehicles) → shorter TAA history; values between are blended.
- `sunShadow(wpos, n)`: pass the *geometric* normal; fragment shaders only. `import { SHADOWS } from './shadows.js'`, include after `COMMON`.

## Pipeline runtime notes
- `mesh.userData.depthMaterial`: `undefined` → the pipeline uses a generic one; `null` → no prepass (sky, additive glow). With a depth material the pipeline sets `material.depthFunc = EqualDepth, depthWrite = false` itself.
- `mesh.userData.shadowMaterial`: `undefined` → generic caster, `null` → casts nothing. Prefer `side: DoubleSide` for casters. `mesh.userData.shadowOnly = true` → drawn into the sun cascades only. `mesh.userData.dynamic = true` → moves all the time (cars, birds): casts no sun shadow and does not restart the accumulation; write flag 1 in its prepass. `mesh.userData.bounds` (optional `THREE.Sphere`, world) overrides the culling sphere; instanced meshes without it are never culled by the pipeline.
- `material.transparent` in `LAYER.OPAQUE` → drawn after opaque + sky, before the scene copy (decals, glows), sorted by `renderOrder`, then back to front.
- `LAYER.GLASS`: after the copy, back to front. Output is the final radiance (no blending needed: refraction reads `uSceneTex`); `a` = 1 stable … 0 fully responsive in TAA (moving reflections). `LAYER.OVERLAY`: after the grade, on the canvas, display-referred colours, no scene depth.
- `pipeline.addPass(stage, fn)` with `fn({renderer, ctx, targets, camera, dt})`; stages `beforeShadows | cascade | afterOpaque | afterGlass | afterTAA | overlay`. `cascade` is called before each shadow cascade is drawn with `{index, camera, frustum, texel}` – the instancer can fill its caster lists there.

## Pipeline controls
- **Resting view**: when camera, casters and store are unchanged the resolve becomes a true average (up to 128 jittered samples) and the cascades are redrawn with sub-texel offsets (`shadows.refine` = 8 rounds). `history.soften()` = something changed, adapt faster; `history.reset()` = forget everything. Turning by more than ~30° or jumping by more than 30 m in one frame counts as a cut. Every `store.set` softens the history; `time`, `lights`, `weather` also speed up the exposure.
- **Shadows** are cached. `invalidateShadows(sphere?)` marks the cascades that touch the world sphere (all without argument); while the sun or casters keep moving one cascade per frame is refreshed (`shadows.budget`). Moved or hidden meshes are noticed by the pipeline itself; content that changes inside a buffer (instances) is not.
- **Exposure**: `store.ev` = bias in stops, `exposure.settings { lowCut, highCut, brighten, darken, min, max }`, `exposure.key(L)` = target grey for the mean log2 luminance, `exposure.range { near, p90, far, centre, valid }` = visible distances in metres. `?exposure=<EV>` fixes it. In `?frames` mode it is read synchronously, so shots are reproducible.
- **Local exposure**: `local.range = [shadows, highlights]`, how many stops dark regions may be opened and bright ones held back so that a room and the view through its window both keep their detail (`?local=1,1`, 0 = off).
- **Look**: `grade.looks.day | dusk { look: [contrast, saturation, lift, gain], gain: rgb white balance, tint: rgb shadow offset }`, blended by sun elevation or fixed with `grade.dusk = 0 … 1`; `grade.sharpen`, `grade.vignette`. `bloom.scatter` (vec4: base fraction, extra fraction of emitters, exposure range of the ramp), `bloom.falloff` (< 1 = tighter glow).
- **Photo mode**: `pipeline.lens.aperture` = lens radius in metres (0 = pinhole, .006 = 35 mm at f/2.8), `lens.focus` = metres or `null` for autofocus on the centre; active while the view rests, every frame samples another point of the lens. `pipeline.source = { texture, width, height }` shows an external linear HDR picture in kilonits (path tracer) with the same exposure, glare and grade; `null` = the scene.
- **Diagnostics**: `setView(name)` or `?view=normal|ao|depth|shadow|cascades|hdr|glass|history|bloom|rough|flags|raw|copy`; `stats { cpu, list, gpu, draws, tris, cascades, still, scale }` in ms (`gpu` per pass with `?gpu=1` where timer queries exist). Switches: `?shadows=0 ao=0 taa=0 bloom=0 revz=0`, `aperture=r,focus`.
- **`hdr.a`** steers the resolve: 1 = normal, 0 … 1 = short history (moving content), **> 1 = the pixel shows a mirror image `a - 1` metres away along the view ray** (eye → pane + pane → reflected surface, sky 6e4), so reflections are re-projected exactly. Write it only where the reflection dominates.
- **Hook argument** `{ renderer, ctx, targets, camera, dt, gfx, drawGlass(pick) }`: `drawGlass(mesh => material | null)` draws the visible `LAYER.GLASS` meshes, far to near, into the bound target with your material (stages `afterOpaque`, `afterGlass`). Order: opaque → `afterOpaque` → scene copy → glass → `afterGlass` → resolve.
- `targets.output.textures[1]`: r temporal variance, g glare energy, b responsiveness (fraction), a 1 / view distance, all at output resolution.

## Material system (Materials: `materials.js`, `instancer.js`, `mat_*.js`, `glsl/uber*.js`, `glsl/brdf.glsl.js`)
One shader family (`uberVertex` + main / prepass / shadow fragment), variants by `#define`: `INSTANCED MULTI_DRAW WIND FOLIAGE INTERIOR LIGHTMAP VOLUME QUALITY 0..3`. Everything a surface needs comes from the material table; meshes only carry a row number per vertex.

**`ctx.materials`**
- `prepare(object3D, { cast = true, level, office = 0, keep = false }) → { object, meshes, glass, proxies, byName, place({ level, office }) }` – GLB scene (CONTRACT section 4) → at most one opaque, one foliage and one glass mesh per node, node transforms baked in, CPU arrays freed after upload (positions + index stay for picking). `level` defaults to the chunk name (`L05/walls`); chunks of a level are level-local, so the caller sets `result.object.position.y` to the finished floor height; when a floor moves (exploded view) also call `setLevelY(level, y)`: furniture instances take their floor height from there. `place()` builds another floor from the same buffers (L06 → L07 … L10), `office` is added to every `_OFFICE > 0`.
- `setOffice(index, { palette, lamp, flags, layout })` – palette name, index or 255 (as authored); lamp 0..1; flags 1 highlight, 2 hidden, 4 selected; layout 0 plan, 1 other (picks the lightmap variant).
- `setLampChannels({ office, common, facade, sign, street, retail, screen, vehicle })` 0..1 each; `addStreetLamps([{ x, y, z, ground, cd }])` world position + kilocandela.
- `define(id, def)` new or changed material at runtime, `matIndex(id)`, `uber(variant)`, `uniforms` (shared by the family), `stats`.
- event `chunk` (`ctx.events`, detail `{ res, opts }`) at the end of every `prepare()` and `place()`, synchronous: the CPU arrays of a new GLB are still complete then.
- `ready` – promise: the usual shader variants are compiled (in the background where the driver can). Wait for it behind the loading screen, otherwise the first GLB freezes the page while its shaders are built.

**Material table** (`uMatTex`, RGBA32F, 8 texels per row): 0 colour.rgb, rough · 1 metal, coat, coatRough, sheen · 2 emission knits.rgb, lamp channel or -1 · 3 array layer or -1, 1 / tile, normal strength, roughTex · 4 spec, flags, slot or -1, translucency · 5 average colour.rgb, alphaTest · 6 macro albedo, macro roughness, relief depth (m), anisotropy · 7 puddle share, -, -, -. Flag bits: stochastic 1, triplanar 2, two_sided 4, foliage 8, wet 16, glass 32, detail 64, grain 128.
Optional fields of a material beyond CONTRACT 3.5 (defaults are derived from id, set and flags): `macro`, `macroRough` 0..1 large soft stains; `relief` (or `parallax`) metres between arh.b 0 and 1, from 4 mm on drawn with parallax; `alphaTest` on a two-sided tiling set = cut-out mask in the albedo alpha (mesh fabric); `aniso` 0..1 (rough across u, smooth along v: brushing, slats and grain run along +v in every set); `grain` true = hex tiling must not rotate; `detail` second, 6.3× finer layer within 3.5 m; `spec` 0.5 = 4 % reflectance; `puddle` 0..1 share of the rain that stays on a `wet` surface (asphalt 1, everything else .3; asphalt, pavers, kerbs, decks, roofs and soil are `wet` without the flag).

**Palettes** (`data/palettes.json`): `{ "<palette>": { "<slot>": material, "by_id": { "<material id>": material }, … } }`, material = id or `{ "base": id, "color": "#…", … }`. Offices ≥ 1 start with the first palette, office 0 stays as authored. The swap happens in the vertex shader (`uPaletteTex`, one line per palette, indexed by table row).

**Light**: outside = sky SH × baked sky visibility + a lamp map (street, shop fronts, LED lines) + mirror proxy of the building; inside = sun through the shadow map × glass transmittance + lightmap or volume when baked, else analytic: every window pane of the room as an area light, the ceiling luminaires as a blurred radiance map per floor, room bounce. Lamps found in `lights` / `ceiling` nodes and in instanced assets are added to those maps by themselves. Floors darken under desks, chairs and cars and do not mirror lamps through them: the instancer paints a top-view height map per level and one for the street (`mat_maps.js`).

**Texture units**: the main pass uses 14 fragment samplers, 15 with a lightmap; 16 is the limit of WebGL2. New lookup maps belong into a free channel or layer of `uMapArr` (RGBA8, 768 × 512, repeating, mips). **Memory** per texture set: 4.2 MB high, 2.1 MB medium (only the colour keeps 1024 px), 1.05 MB low.

**`ctx.instancer`**
- `add({ asset, items, office = 0, level = null, cast = true, visible = true, group }) → handle { ready, setVisible(b), remove() }`; `asset` = GLB path or catalogue id, or `null` when every item has its own `id`; items `[x, y, z, rot°, scale, variant]` or `{ id, p: [x, y], rot, z, wd: [w, d], s, v }` in the building frame, z above the floor of `level`.
- `setLevelVisible(level, b)`, `remove(handle)`, `invalidate()`, `stats`. For the ray tracer: `assets` (path → asset, `asset.low` = lowest LOD as merged CPU geometries), `handles`, `levelMask`, and `version`, which goes up whenever instances or shown levels change. All assets of one shading class share one buffer and one multi-draw call per pass; LOD0/1/2 are chosen by projected size and cross-faded by dithering; `wd` stretches the middle of an asset, a border (`border` in the catalogue, default ≤ 0.14 m) stays rigid.

**Glass hand-off**: `glass.js` exports `create(ctx, { U, chunks: { SKY, SHADOWS }, matIndex, uberVertex }) → { material(v) }`, v = `{ level, office, pane, instanced, multiDraw, key, uniforms }`. Use `uberVertex` with the defines `INSTANCED` / `MULTI_DRAW` when set, spread `v.uniforms` into the uniforms *by reference* and set `extensions = { multiDraw: true }` for `multiDraw`. Write the mean transmittance of the façade glazing to `U.uGlassT.value` (rgb): the daylight of the rooms uses it.

**Baked light** (`mat_bake.js`): `assets/bake/manifest.json`, schema `status-bake/1`, is described at the top of that file; `lightmaps` keys are level ids or, for exteriors, chunk names (`ground`, `site`, `roof`). Lightmap values are `(texel / 255)² × scale`; the volume holds 15 transfer channels per probe. Without the file the analytic light is used.

Checks: `test/mat/check.html?test=furnace|sweep|transfer`, scenes: `test/mat/index.html?scene=swatches|lookdev|office|street|lineup|stress|glb` (`node src/render/test/mat/batch.mjs jobs.json`).

## Ray tracing (Rust engine on the GPU: `../rt/trace.glsl.js`, `../rt/index.js`)
**In a shader**: `import { RT, rtUniforms } from '../rt/trace.glsl.js'`, fragment shader = `${COMMON}${RT}` + your code, `uniforms: { ...G, ...rtUniforms, … }` (by reference). `RT` brings `SKY`, `SKY_HD` and `SHADOWS` along; all are include-guarded, so pasting them again does no harm. It works from the first frame: no scene yet = miss = environment.

| function | |
|---|---|
| `vec3 rtReflect(vec3 ro, vec3 rd, out float dist)` | what a mirror at `ro` sees in direction `rd`: trace + shade, on a miss sky, clouds and far view (`skyRadianceHD`). Kilonits. `dist` = metres to the reflected surface, `RT_FAR` (1e5) for the sky – use it to reproject the virtual image |
| `bool rtTrace(vec3 ro, vec3 rd, float tmax, out RtHit h)` | nearest surface; `h.t`, `h.n` (unit normal, faces the ray), `h.tint`, `h.ao`, `h.uv`, `h.mat` (row of the material table), `h.office` |
| `vec3 rtShade(RtHit h, vec3 ro, vec3 rd)` | radiance arriving at `ro` from the hit, haze between hit and `ro` included; the haze between camera and glass is yours (`applyAerial(color, vWorld)`) |
| `bool rtOccluded(vec3 ro, vec3 rd, float tmax)` | anything opaque in between (glass does not count) |

- World space, `rd` normalised. Start 1–2 cm in front of the surface on the side the ray leaves to: `ro = p + n * .02`. Solid proxies are seen from outside only, a start point slightly inside a hull is harmless.
- Samplers: 2 of its own (`uRtTex` RGBA32UI, `uRtGround`) + `uMatTex uEnv uAerialTex uShadowTex uSkyLut uSkyPano` = 8 of the 16 units WebGL2 guarantees. `uShadowAux uBlueNoise` are only used when you call `sunShadow()` yourself.
- One call = one traversal (~60 texel fetches). Call it once per pixel and only where the reflectance matters, e.g. `if (F > .015)`. No derivatives inside, so it may sit in any branch.
- Hits are shaded with average colours, sun + cascades, sky, lamps and emission; glass and metal seen in the reflection show the environment, no further rays.
