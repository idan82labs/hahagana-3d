# Ray tracing engine

Physically based path tracer for the STATUS model, written from scratch: reference renders, light baking and the browser's ray tracing use the same code.
Units are photometric (radiance in kilonits, illuminance in kilolux). Inside the engine the world is three.js space (+y up); command lines and scene files take
building frame B. The only dependencies are helpers (glam, bytemuck, serde_json, rayon, image, wasm-bindgen).

| Crate | Content |
|---|---|
| `rt-core` | the engine; no files, no threads without the feature `parallel`, runs in WebAssembly |
| `rt-bake` | command line: `render`, `info`, `bench`; reads scene files, GLBs, textures, HDR skies. `bake`, `finish`, `pack`, `check`, `view`: baked light of the storeys; `rooms`: what is painted on the light models of the closed storeys that phones show (`pipeline/rooms/rooms.py`); `probes`: pictures of the rooms for mirror images on phones |
| `lm-codec` | compact files for light maps, about 1/25 of the raw size; the decoder is also `assets/bake/lm_codec.wasm`, for phones `lm_strips.wasm` (feature `strips`: the pixels in strips, half the memory) |
| `rt-wasm` | browser bindings, see there and `src/rt/` |
| `status-core` | `assets/core/status_core.wasm` for the page (`src/core/native.js`, tests in `src/core/test`): culling, noise tables, maps of furniture and ceiling lamps. Tried and left out: merging of geometry (same bytes, no gain: all models 3542 -> 3412 ms, furniture 427 -> 857 ms) and the coarse models of the building (compared on the façade of a storey only: same bytes, 754 -> 82 ms; but the JavaScript works in slices of 7 ms after everything else, nobody waits for it, and phones make none) |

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
- A `Visitor` can ask how the light of the sky came to it (`sorts`, `lit`, `pane`): `lit` tells how much of it a matt surface has scattered on the way, the rest is a mirror image. The photo mode uses
  this to light a room with the real sky while the sky seen in the picture is held back. Without `sorts` nothing changes (measured cost of the additions: 1.5 %).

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

## Baked light
`pipeline/bake/bake_all.sh [L04 L05 …]` makes everything in `assets/bake`. It skips what has not changed and continues interrupted runs; its head lists the settings.
Models change while light is being computed, so every storey is baked from a frozen copy of the project (`STATUS_DIR` tells `rt-bake` where that is, `NEXT` adds newer
models that must not be shown without their light), and `pipeline/bake/install.py` puts models, maps and manifest into the app in one step.

1. `pipeline/bake/unwrap.py`: second texture coordinates in the GLBs and an atlas that says which surface every texel lies on. The coordinates stand at the end of a file
   and are cut off there before the next run; `pipeline/bake/tidy.py` puts them back to the end if a script has added data to a finished model.
   Two models belong to several storeys: `bld_facade_typ.glb` (2 to 6) and `bld_exterior.glb` (ground floor and roof). `pipeline/bake/keep.py` gives equal pieces of the façade
   the places they have in the app, whatever their order in the file, and takes over the part of the other storey, so that one storey can be baked and installed alone. If the façade was only trimmed since its light was computed (`adopt.py` then
   gives its triangles the places they had), the layout is made around these places, and the maps of the other storeys stay valid.
2. `rt-bake bake`: the light on every texel, separately for each source, so that the app can mix any time of day: four directions of low sky, high sky, seven positions
   of the sun (bounced light only, the app draws direct sun itself), lamps of offices, common areas and shops, colour of the daylight. The lamps are baked as if they
   were white with one kilonit: their rows in `data/materials.json` can change without a new bake, `finish` and `pack` multiply them in.
   A coarse map with all bounces comes first; then every texel looks around once and takes the light of what it sees from the coarse map, or from a grid of cells for
   things without a place in the atlas. Light straight from a lamp uses the exact formula for its shape, rays only tell how much of it is hidden, so it has no spots.
   Which lamps matter is found out for every piece of 1.3 m of every chart on its own (neighbours in the atlas may lie in different rooms). Lamp faces that lie on their own
   housing are left out: seen through the half millimetre in between, they would light the inside.
   Every surface with an `emit` row of the channels office, common, retail and facade is a lamp, in the building, the fit-out and the furniture. The lamps in the ceilings of the
   balconies shine as downlights of 75 degrees. Trees and furniture of the plaza stand in front of the ground floor and the first floor. `emit.beam` (full angle at half intensity, degrees) makes it a spot, without it a surface shines evenly.
   The two stairwells go through all storeys: lamps, doors and partitions of the storey above and below are part of the scene, and it is closed where it ends (left open, sky and sun would fall in from
   above, although the core has no window). `--rooms A-stairs,B-stairs` computes only the texels of these rooms, with `--volume FILE` also the points of that finished volume inside them.
   The irradiance volume (1 m grid, three heights, on the ground floor up to 5.4 m) lights furniture and small parts.
3. `rt-bake finish`: noise filter (two halves of the samples filter each other, at two or three resolutions so that wide soft blotches go as well; on the coarser ones a plane is fitted through the texels that
   resemble each other, because light that fades steadily has no equal neighbours); single bright samples that
   neither the other half nor a neighbour confirms are taken out before and their light is spread over the next one or two metres, so that they leave no spots, and what is left of them cannot stop the filter around it; seams (lines where two charts of one surface meet with nothing in between; `joints` = shell and partition flush in one plane), filling of
   hidden texels (the two rings next to visible ones keep the light of their own side: smoothed across a thin wall or a stair flight, the bright room would show as a seam of light in the dark one),
   compact file. The file is progressive: 512 px first, every further part doubles the size. `--scale NOTE` keeps the upper limits of earlier maps, so that nothing else changes when only a few rooms are new.
   Floors 7 to 10 are shown with the map of floor 6, but the roof house above them has larger lamps on its stairs: on the 35 cm of wall inside its slab their light is led over to that of the floor below, taken from
   the maps in the app (otherwise it would jump by 1.8 times). After a new map of L06 the finish step of L11 therefore has to run again.
4. `rt-bake pack`: volume (with the colour of the daylight for every point; with `--packed` 1.8 instead of 4.6 MB, brightness exact, directions at most 2 of 255 apart) and `manifest.json` for the reader (format: head of `src/render/mat_bake.js`; files are unpacked by `src/render/bake_codec.js`). Maps whose
   layout id differs from that in the GLB are left out, and the app checks the id again.

Variant A (2048 px) is the storey with partitions, doors and furniture of the layout its offices open with (`layout` in the manifest if that is not the plan), B (1024 px) the bare shell for all other layouts. Ground floor and roof have only one map, with their fixed furniture. No map B is installed: offices shown in another layout take walls, floor and ceiling from map A (floor 1: made with the layout `open`).
What this costs, measured on the office L04-07 (map alone, without live rays; light of the map divided by traced light at 10:30 / 17:00 / 21:00, in brackets the typical place at 10:30):

| Layout shown | Map A, plan (in the app) | Trial: map made with the layout `open` |
|---|---|---|
| exec | 0.89 / 0.92 / 0.87 (0.86) | 1.25 / 1.21 / 1.00 (2.3) |
| clinic | 0.87 / 0.85 / 0.87 (2.7) | 1.19 / 1.00 / 1.06 (7.3) |
| open | 0.67 / 0.75 / 0.70 (0.39) | 1.00 / 0.99 / 0.96 (1.2) |
| studio | 0.64 / 0.72 / 0.80 (0.33) | 1.00 / 1.03 / 0.97 (0.91) |
| shell, empty | 0.47 / 0.53 / 0.52 (0.11) | 0.63 / 0.64 / 0.63 (0.27) |

A map of the bare storey is worse than either (open 1.71 / 1.58 / 1.31, exec 2.06 / 1.84 / 1.50): without the walls between the offices daylight comes in from all sides. A map B per storey would cost
1 MB of download and about 90 MB of graphics memory, therefore there is none. To repeat the comparison: `check` with `STATUS_DIR` = a copy of `status/` whose `data/offices.json` opens the office with the other layout.

Furniture shades floors and walls in the maps, its own light comes from the volume, which is computed without it (`furnished` in the manifest tells the app not to draw the
shade a second time). Seen from a storey, only the storeys next to it are modelled; everything else is the façade, the site and a plain ground.

Guards: before every long run `rt-bake test` computes a coarse map with few samples (two minutes) and compares it with the light the app shows now, by kind of surface: a
fault shows as several times too much or too little light or contrast. Rooms whose lamps were changed on purpose can be named (`EXCEPT=E1,E2`): they are listed, but do not count
in the total. `bake` stops at the first value that is not a number. `install.py` repeats the comparison with the finished maps and puts nothing into the app that differs too much;
as long as a file `hold` lies in the work folder it also waits until somebody has looked at the rooms (finished files in `ready`, then `install.py … --now`; `install.py L03,L04,L05 … --now` brings several storeys into the app at the same moment). A model that has
changed in the app since the copy was made is never overwritten: it gets the same coordinates, or, if its surfaces no longer fit the maps, nothing is installed; the same if it changes while the comparison runs. In the exterior, which belongs to two storeys, only the surfaces of the storey being installed are compared. Lists of things and
lamps are only replaced together with a shell that was handed over with them (`NEXT`).

Quality control: `rt-bake view --sheet` shows every room lit by the finished files alone, `view --truth 64` compares one picture with traced light, `check` compares random
texels of every room with light that is traced without any shortcut. `bake --band 45` computes 32 rows of a map into a file of their own, to look at the effect of a change on the
raw samples, `filter --region x,y,size --channels 5,12` runs the noise filter on a part of a map with other settings. `around` traces the light on six sides of single points in the air, to test what the app makes of the volume.

**Rooms seen from outside.** Phones show closed storeys as light models: about 1,600 rectangles each (walls, tables, cupboards, crossed cards for chairs, plants and monitors), painted by `rt-bake rooms`. Every texel looks straight through
the furnished storey, 16 rays each, and takes the light of the first surface it meets: from the finished light map where there is one, for furniture gathered on the spot (48 directions and all lamps, smoothed over places that lie in the same plane), once for the sky with its sun, once for
the lamps. A storey has 2.3 to 3 million texels and takes 45 to 100 s on three cores. It needs the models before compression: `STATUS_DIR` = a copy of the project with the GLBs as the pipelines write them. The steps stand at the head of
[pipeline/rooms/rooms.py](../pipeline/rooms/rooms.py), the viewer's side is [src/world/rooms.js](../src/world/rooms.js).

**Rooms in mirrors.** `rt-bake probes` takes pictures of every room from one or a few places in it, all around, with the distance of what is seen: 256 px for the ground floor's halls, less for small rooms, in seven sizes, each softened the way a surface of that
roughness mirrors. Colour holds daylight and lamps together, a fourth channel the share of the daylight, so that both can follow the hour. The viewer's side is [src/render/probes.js](../src/render/probes.js) with its shader. Also from the models before compression:

```
for l in L00:B L01:A L02:A L03:A L04:A L05:A L06:A; do rt-bake probes --level ${l%:*} --variant ${l#*:} --bake assets/bake --o OUT --threads 2; done     # OUT/*.lm, *.json, probes.json -> assets/bake/probes
```

State of the maps in the app. Samples per texel and surface; "light" = finished map divided by light traced without shortcuts, 24 random texels per room with 1024 samples each: median over all
rooms with at least 20 lux, in brackets where 80 % of them lie (`check`, 25 December, L05 29 December). Daylight without direct sun, lamps at full power.

| Storey | Texels x samples | Paths | Computed (UTC) | Installed | MB | 10:30 | 17:00 | 21:00, lamps |
|---|---|---|---|---|---|---|---|---|
| L00 ground floor | 2.45 M x 32 | 78 M | 25 Dec 02:00 | 25 Dec 04:45 | 2.28 | 1.00 (0.95-1.07) | 0.93 (0.86-1.06) | 0.98 (0.91-1.08) |
| L01, layout `open` | 1.93 M x 32 | 62 M | 24 Dec 23:48 | 25 Dec 04:31 | 1.83 | 1.03 (1.00-1.08) | 1.00 (0.84-1.08) | 0.98 (0.93-1.02) |
| L02 | 2.25 M x 64 | 144 M | 25 Dec 03:28 | 25 Dec 03:59 | 2.81 | 1.02 (0.90-1.08) | 0.95 (0.89-1.03) | 0.97 (0.90-1.03) |
| L03 | 2.29 M x 32 | 73 M | 24 Dec 23:32 | 25 Dec 04:12 | 2.71 | 1.03 (0.95-1.10) | 0.97 (0.91-1.07) | 0.97 (0.90-1.02) |
| L04 | 2.26 M x 32 | 72 M | 25 Dec 00:38 | 25 Dec 04:05 | 2.77 | 1.02 (0.94-1.14) | 0.94 (0.88-1.06) | 0.98 (0.91-1.03) |
| L05, division of the drawing of 29 December | 2.29 M x 32 | 73 M | 29 Dec 12:07 | 29 Dec 12:08 | 2.76 | 1.00 (0.86-1.10) | 0.94 (0.81-0.99) | 0.99 (0.92-1.07) |
| L06, also shown on L07 to L10 | 2.35 M x 64 | 150 M | 25 Dec 02:56 | 25 Dec 04:03 | 2.85 | 1.02 (1.00-1.25) | 0.96 (0.77-1.09) | 0.98 (0.93-1.03) |
| L11 roof | 2.16 M x 64 | 139 M | 25 Dec 04:07 | 25 Dec 04:29 | 2.66 | 1.02 (1.00-1.05) | 0.99 (0.91-1.04) | 0.98 (0.96-1.02) |

The two stairwells of every storey were computed again on 25 December (64 samples, with the storey above and below) and installed at 07:32. Before, each was open at the top: at 10:30 the walls
got 570 lux of daylight on average (L04) although the core has no window, with a hard edge at every storey. Light of the lamps on the walls just below a joint divided by that just above it (median of about 110 places): 0.95 (L00/L01) to 1.07 (L10/L11); L04 against traced light 0.98.

The maps (all but that of L05) were computed before the fuzz of fabrics became darker in the ray tracer (25 December, 08:06; now the square root of the colour): a new bake would give 0 to 0.5 % less light in the median of the rooms, in single rooms up to 6 % less (coarse comparison on L01, L04, L06 with two texels per room).

What the numbers leave out: closed lift cars, shafts and cupboards, and the outside. On floors 2 to 10 the brightest texels are cut off (`top` in `finish.rs`: at most six times the value that 90 % of the
texels stay below), because the maps have 8 bits and every texel of a dark corner would become coarser with a higher limit (rounding error in the darkest quarter of the rooms 3 % now, 5 % without a limit). In the rooms
this costs less than 1 % of the light; outer walls in the shade are 10 to 20 % too dark by day, balcony floors under the open sky 15 to 50 %.

## Tests
`cargo test -p rt-core -p rt-bake -p lm-codec` runs everything natively; `cargo test -p rt-core --no-default-features --target wasm32-wasip1` runs the engine's tests in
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
