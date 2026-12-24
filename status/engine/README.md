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
`bsdf` (rough diffuse, GGX, clear coat, sheen, leaves), `glass` (coated thin panes with per-pane tilt, pillowing and tint), `sky` (the renderer's atmosphere, lat-long
pictures, sun discs), `light` (tree over all emissive triangles), `integrator`, `camera`, `film`, `denoise`, `tonemap`.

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

// any ray: scene.closest(&ray) -> Hit, scene.surface(&hit), scene.transmittance(&ray), scene.occluded(&ray)
// a hierarchy for the GPU: Bvh2::build (binary) and wide::Wide::<4>::collapse (4-wide nodes)
```

## Command line
Run cargo inside `status/engine`; anything longer than a few seconds goes through `status/tools/heavy`.
```
cargo build --release -p rt-bake            # target folder: see .cargo/config.toml
rt-bake render --scene scene.json --cam x,y,z --look x,y,z --fov 50 --time 19.3 --spp 128 --w 1280 --h 720 --out x.png
rt-bake render --glb assets/furniture/chair_task.glb --ground concrete_light --time 16 --out chair.png
rt-bake info --scene scene.json             # triangles, memory, lamps, area per material
rt-bake bench [--scene scene.json] [--mt]
./wasm.sh <folder> [--bench]                # browser module
```
`rt-bake` without arguments lists all options; the scene format is described in `rt-bake/src/project.rs`. After a change of the sky model in `src/render/sky/` run
`node status/pipeline/bake/sync_sky.mjs` (`--check` only tells whether it is needed).

## Tests
`cargo test -p rt-core -p rt-bake` runs everything natively; `cargo test -p rt-core --no-default-features --target wasm32-wasip1` runs the engine's tests in
WebAssembly.

@@TESTS@@

## Speed
@@SPEED@@

Known limits: `status/data/gaps/engine.json`.
