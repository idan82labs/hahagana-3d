# Ray tracing engine

Physically based path tracer for the STATUS model, written from scratch: reference renders, light baking and the browser's ray tracing use the same code.
Units are photometric (radiance in kilonits, illuminance in kilolux). Inside the engine the world is three.js space (+y up); command lines and scene files take
building frame B. The only dependencies are helpers (glam, bytemuck, serde_json, rayon, image, wasm-bindgen).

| Crate | Content |
|---|---|
| `rt-core` | the engine; no files, no threads without the feature `parallel`, runs in WebAssembly |
| `rt-bake` | command line: `render`, `info`, `bench`; reads scene files, GLBs, textures, HDR skies |
| `rt-wasm` | browser bindings, see there and `src/rt/` |

`rt-core` modules: `bvh` (binned SAH build, 8-wide AVX2 / 4-wide WASM nodes, watertight triangle packs, instances), `scene`, `glb`, `material`, `texture`,
`bsdf` (rough diffuse, GGX, clear coat, sheen, leaves), `glass` (coated thin panes that lean, bulge and differ in colour; same formulas and numbers as
`src/render/glsl/glass_optics.glsl.js`, change both or neither), `sky` (the renderer's atmosphere, lat-long pictures, sun discs), `light` (tree over all emissive
triangles), `integrator`, `camera`, `film`, `denoise`, `tonemap`.

## How light is found
- Every surface point samples sun, sky and lamps explicitly and combines them with scattered rays (multiple importance sampling). The first point sends a shadow
  ray for each, later ones only for one candidate, picked by its expected contribution.
- Glass is a thin sheet. Shadow rays pass and are tinted; the first three panes a camera ray meets are followed on both sides, so reflections in the façade and the
  rooms behind it are free of selection noise.
- Sunlight mirrored by large façades onto the ground and the houses opposite is found by explicit connection (`Scene::mirrors`).

## Using it
```rust
// image: see the example at the top of rt-core/src/lib.rs
film.render(&world, &cam, &Options::default(), 0..64, 6, 0);
let rgb = denoise_film(&film, &cam, &Settings::default());

// light baking: E (kilolux) at a point, sorted by origin. One Env may hold several suns, e.g. all sun keys of CONTRACT section 6.
impl Visitor for Texel {
    fn light(&mut self, src: Source, bounces: u32, value: Vec3) {
        match src { Source::Sky(dir) => …, Source::Sun(key) if bounces > 0 => …, Source::Lamp { channel, office } => …, _ => {} }
    }
}
world.irradiance(p, n, err, &mut Sampler::sequence(texel, i, seed), &options, &mut texel);   // mean over i
// `bounces`: how often the light was scattered or mirrored before it reached the point, 0 = straight from its source.
// Options::full_nee large (one shadow ray per kind of source at every bounce): needed when results are split by source, otherwise the parts get noisy.

// any ray: scene.closest(&ray) -> Hit, scene.surface(&hit), scene.transmittance(&ray), scene.occluded(&ray)
// a hierarchy for the GPU: Bvh2::build (binary) and wide::Wide::<4>::collapse (4-wide nodes)
```

## Command line
Run cargo inside `status/engine`; anything longer than a few seconds goes through `status/tools/heavy`.
```
cargo build --release -p rt-bake            # target folder: see .cargo/config.toml
rt-bake render --scene scene.json --cam x,y,z --look x,y,z --fov 50 --time 19.3 --spp 128 --w 1280 --h 720 --out x.png
rt-bake render --glb assets/furniture/chair_task.glb --ground concrete_light --time 16 --out chair.png
rt-bake render --building [--levels L05,L06] --ground concrete_light --shot dusk_corner --out dusk.png      # as assembled by the app; cameras: data/shots.json
rt-bake info --scene scene.json             # triangles, memory, lamps, area per material
rt-bake bench [--scene scene.json] [--mt]
./wasm.sh <folder> [--bench]                # browser module
```
`rt-bake` without arguments lists all options; the scene format is described in `rt-bake/src/project.rs`. GLBs must be the originals in `assets/`, not the
packed ones of a release (meshopt). After a change of the sky model in `src/render/sky/` run
`node status/pipeline/bake/sync_sky.mjs` (`--check` only tells whether it is needed).

## Tests
`cargo test -p rt-core -p rt-bake` runs everything natively; `cargo test -p rt-core --no-default-features --target wasm32-wasip1` runs the engine's tests in
WebAssembly.

| Compared | With | Result |
|---|---|---|
| ray hits, all node widths, instances, cut-out filters | testing every triangle in double precision | the same triangle and distance |
| rays aimed at shared edges and corners of closed meshes | - | none slips through |
| 300 random materials: importance sampling | numerical integration | <= 0.002 difference, no gain of energy |
| objects of lossless diffuse, plastic, metal and glass under a white sky | 1 | invisible (<= 1.2 %) |
| closed room that glows by itself, 0 to 3 bounces and the limit | partial sums and limit of the geometric series | <= 1 % |
| sky, sun, sun mirrored by a façade, rectangular lamps, sky through glass | closed formulas | 0.2 to 1 % (light mirrored by a pane 3 %) |
| Cornell box with copper and steel | Blender Cycles, 48 image regions | image mean 0.1 %, regions 0.3 % rms |
| sun and sky, stone, lacquer, copper, steel | Blender Cycles, 48 image regions | image mean 0.06 %, regions 0.2 % rms |
| glass panes | the GLSL text of the real-time shader, evaluated separately | the same |
| pictures | a second run in other tiles and another order | the same bytes |

The comparison with Cycles needs about a minute; `RT_SEEDS=512` takes out our own noise, `RT_TABLE=1` with `-- --nocapture` lists every region. The reference is made by
`pipeline/bake/cycles_reference.py`.

## Speed
Built-in scene: 1.62 million different triangles, no instances, BVH 89 MB. Million rays per second of CPU time, one thread (Xeon, AVX2, machine shared with other
programs, load 13 to 38):

| Rays | native | WebAssembly (node) |
|---|---|---|
| primary | 8.2 - 9.0 | 5.6 |
| sun shadow | 5.1 - 5.7 | 3.9 |
| closest hit, random directions | 1.8 - 2.4 | 1.2 |
| occlusion, random directions | 2.2 - 3.3 | - |
| full light paths (sun, sky, up to 8 bounces) | 0.45 - 0.50 | - |

Embree 4 on the same machine and kind of rays: primary 7.2, sun shadow 6.7, random 2.9. The complete building (1.3 million triangles, 11.5 million with instances, 286 000 light-emitting
triangles) needs 76 MB of BVH, built in 3 s on a free machine.

Known limits: `status/data/gaps/engine.json`.
