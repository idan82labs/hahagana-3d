# STATUS Business House – build contract

Everything in `status/` is one product: an interactive, photoreal, real-time Three.js model of the STATUS
Business House (Bar-Yehuda Rd / HaShalom junction, Nesher), with custom GLSL shaders and a custom Rust ray tracer.
This file is the single source of truth between teams. If reality forces a change, edit the section you own and say so in your report.

## 0. Ground rules
- **Accuracy first**: spacings on every floor must match the plans (walls ±3 cm, printed dimensions ±3 cm, façade modules ±2 cm).
- **No silent gaps**: when data is missing, make the best-supported choice, keep going, and record it in `status/data/gaps/<team>.json`
  (`[{ "item","what_is_missing","what_we_assumed","confidence":0-1 }]`).
- **Look at your work**: every visual deliverable is rendered and *viewed* (Read the PNG) from several angles, compared with the references, fixed, re-rendered. "It ran" is not "it looks right".
- **Ownership**: write only inside paths your team owns (section 2). Need something elsewhere → say it in your report. Never touch files outside `status/` (the repo root is another project). Files shared by several teams are split into per-team fragments (`materials.d/`, `furniture.d/`, `gaps/`, `credits/`).
- **Git**: do not commit, push, branch or stash. The lead commits.
- **References are not assets**: brochure pages, GovMap ortho-photos and 360° panoramas live in the scratchpad and are for looking/measuring only. Never copy them (or crops/derived textures) into the repo. Ship only: our own work, CC0 (Poly Haven, ambientCG), OSM (ODbL), Copernicus DEM / Sentinel-2. Log every third-party item in `status/data/credits/<team>.json` (`[{name,author,license,url,used_for}]`).
- **Privacy**: no user names/e-mails in requests, files or headers. Generic User-Agent only.
- **Machine**: 4 cores, 15 GB RAM, no GPU, shared by ~10 agents. Wrap anything that is CPU-heavy for >10 s (bpy renders, bakes, cargo release builds, texture encodes, Chromium screenshots) in `status/tools/heavy <cmd…>` (served in order of arrival in two lanes of 2 jobs each: *look* = `node …`, pictures and browser tests; *batch* = everything else, lower priority). Keep any single check/measurement script ≤ ~60 s; split long work into independent parts. Kill only processes you started. Temp files go to `$SCRATCH/<your-team>/`, not the repo.
- **After every change in `src/`** run `/tmp/claude-0/s/725425805060/scratchpad/lead/lint/run.sh /home/user/hahagana-3d/status` (2 s: undefined names, double declarations). Ten people edit at once; one missing import stops the page for all.
- **Pictures of the whole app come from the picture desk**: one page load serves the requests of all teams, see `/tmp/claude-0/s/725425805060/scratchpad/desk/README.txt`. Own app pages only for functional tests and shader benches.
- `SCRATCH=/tmp/claude-0/s/725425805060/scratchpad`
- No model names, no AI attributions in files.

- **Vehicles and street objects (24 Dec, 12:15): made by two separate teams that have already started** (`assets/vehicles`, `data/vehicles.json`; `assets/street`, `data/street.json`). If your task text says "TEAM vehicles" or "TEAM street" and you start after that time through the assets workflow, somebody else has your job: check that those files exist, change nothing, and return at once with status "ok" and one sentence.

## 1. Frames, units, levels

- **Position of the building (24 Dec, 12:26): `origin_local_EN` = [56.58, 17.59]**, measured on the 2026 ortho photo (cores and columns under construction, sigma 0.12 m). Before that it was [53.75, 18.0]; everything of the site moved by (-1.679, -2.315) m in building coordinates, plan data did not change. `data/site/{ground,levels,objects}.json` are rebuilt; a site model that is older than 12:26 stands 2.9 m off.
- Metres everywhere. **Building frame B**: `x` along the Bar-Yehuda façade towards SE (bearing 152.3°), `y` = "plan up" towards NE (bearing 62.3°), `z` up. Origin = outer glass corner W (SW façade × NW façade) at plaza finished level ±0.00.
- **Three.js / glTF world**: `X = x, Y = z, Z = -y`. Blender: use (x,y,z) of B directly; the glTF exporter's +Y-up conversion produces exactly this.
- Angles in plan: degrees CCW from +x. `rot` of an object = CCW rotation about z; at `rot=0` the object's **front faces +y** (three.js −Z).
  Front = the way a seated person looks (chairs, sofas, WC), the way doors/drawers face (cabinets, kitchenettes, basins), the way the *user looks* for desks (user sits at −y side of the desk), driving direction for vehicles.
- North in plan ≈ (−0.885, +0.465) (computed: bearing 0°). The brochure's north arrow is wrong – ignore it.
- Geo: `status/data/frames.json` + `status/pipeline/lib/frames.py` (B ↔ local EN ↔ ITM ↔ lat/lon, page pixels ↔ B).
- **Levels** (`status/data/levels.json`, always read the file, never copy numbers): L00 0.00 (ground, retail + lobby, 6.90 high) · L01 6.90 · then 3.80 per storey: L02 10.70 · L03 14.50 · L04 18.30 · L05 22.10 · L06 25.90 · L07 29.70 · L08 33.50 · L09 37.30 · L10 41.10 · L11 roof 44.90 · white tower cap 48.29. Slab 0.35, finished ceiling 2.95 above FFL. Plaza ±0.00 is 7 risers of 0.117 (0.82) above the sidewalk at the W corner.
  **Revised 2026-12-24; these values replace the older 8.10 / 4.00 / 48.10 / 51.20 (and transom 4.62, sign band 5.68–8.10) wherever a task brief still quotes them.** Source: architect's original renders on status-nesher.co.il, cameras solved from 63 curtain-wall mullions (0.2–0.7 px rms) and 12 rear windows at their plan positions: storey 3.77–3.83 m in both, ground floor 1.80–1.82 storeys; cross-checks: terrace balustrade 1.12 m, people 1.78 m. Confidence 90 % storey, 85 % ground floor (that this is the designer's model; no section drawing is published).
- **Facade heights** (`levels.json → facade`, refined 2026-12-24 from five solved pictures, ±0.04; details, signs, slot frame, roof parts in `data/photogrammetry.json`): shop-door transom 3.91 · sign band 4.81–5.88 · glazing strip above it to the floor line 6.90 · one strong transom per storey exactly at each FFL · spandrel/shadow box from the ceiling line (FFL+2.95) up to the next FFL (the slim transom at its lower edge is visible only in the newer brochure renders) · NE windows FFL−0.04…+2.93 (pitch 2.10) · N windows FFL−0.03…+2.91 (1.00 wide, pitch 2.00) with a fixed lower pane (~1.0 high), ground-floor N windows 0…5.98 (tall slots) · dark reveals ≥ 0.25 deep · SW/SE white roof band 44.40–45.03, glass balustrade above · NE wall parapet 46.19 · N wall 48.15, white cap of the tower 48.29 (one continuous high white wall on the N side, see slide-2).
- L06–L10 share one plan (`L06`).

### Known geometry (approx.; the digitized JSON wins)
Floors 2–10 outline: (0,0)→(71.0,0) SW curtain wall; →(≈60.5,27.3) slanted SE curtain wall; →(≈32.5,27.3) NE façade (light solid cladding, vertical punched windows); up the wing to the apex (≈32.55,39.1); slanted N façade back to (0,27.07) (solid piers + windows); (0,27.07)→(0,0) NW full curtain wall. Balcony slot in the SW façade x≈15.5–23.9, 2.2 deep, white LED-lit frame. Curtain-wall module 1.360 (measured, rms 9 mm). Assigned balcony 2.15×10.96 on the wing's SE side. L01: glazing recessed (~2.3 SW, ~3+ NE/SE) behind a continuous terrace; upper floors overhang. Lobby entrance on the NW side. Tower (x<15.5) and main block (x>23.9) read as two volumes; tower rises above roof as a screen.

## 2. Layout and ownership
| path | owner |
|---|---|
| `CONTRACT.md`, `tools/`, `pipeline/lib/`, `src/core/`, `src/main.js`, `index.html`, `data/{frames,levels,shots}.json` | lead |
| `pipeline/plan/`, `data/plan/`, `data/offices.json` | Plans |
| `engine/` (Rust), `src/rt/`, `pipeline/bake/`, `assets/{bake,rt}/` | Engine |
| `src/render/` | Renderer |
| `pipeline/textures/`, `assets/tex/`, `data/materials.d/*` (each team one fragment file) | Materials (+ each team its fragment) |
| `pipeline/furniture/`, `assets/furniture/`, `data/furniture_catalog.json` | Furniture |
| `pipeline/fitout/`, `data/layouts/`, `assets/geo/fitout_*.glb` | Fit-out |
| `pipeline/building/`, `assets/geo/bld_*.glb` | Building |
| `pipeline/site/`, `assets/geo/site_*.glb`, `assets/{far,plants,vehicles,street}/`, `data/instances/`, `data/site/` | Site |
| `src/ui/`, `src/nav/`, `src/world/`, `assets/ui/`, `style.css` | App |
| `qa/` | QA |

## 3. Data schemas
### 3.1 Plan – `data/plan/common.json`, `data/plan/L00…L06,L11.json`
All coordinates metres in B, 3 decimals. Polygons CCW without repeated end point.
```jsonc
{ "schema":"status-plan/1","level":"L02","applies_to":["L02"],"source":{"page":18,"kind":"raster 300dpi + vector dims"},
  "outline":[[x,y],…],                      // outer face of the enclosed floor (glass outer face / solid outer face)
  "slab":{"outer":[[…]],"holes":[[[…]],…]}, // incl. balconies/terraces; holes = stairs, elevators, shafts
  "walls":[{"id","kind":"core|mamad|demising|partition|partition_glass|wc|ext_solid|parapet|shaft","a":[x,y],"b":[x,y],"t":0.10,"office":"L02-04"|null}], // centre line + thickness
  "solids":[{"id","kind":"pier|column|core","poly":[…]}],          // anything not a straight wall (façade piers, columns; round: {"c":[x,y],"r":0.35})
  "doors":[{"id","kind":"single|double|glass|sliding|elevator|shelter|wc","wall":"id","c":[x,y],"w":0.9,"h":2.1,"hinge":[x,y]|null,"open_to":[x,y]|null}],
  "facade":[{"id":"SW_main","kind":"curtain|punched|recessed","a":[x,y],"b":[x,y],"stations":[0,1.36,…],"windows":[{"s0","s1","sill","head"}],"doors":[…]}],
  "stairs":[{"id","poly","flights":[…],"landing":[…],"well":[…],"rails":[[[x,y],…]],"direction_up":[x,y],"risers":n}],"elevators":[{"id","shaft":[…],"car":[…],"door":[[x,y],[x,y]]}],
  "rooms":[{"id":"L02-04","kind":"office|corridor|lobby|mamad|wc_m|wc_f|wc_acc|stairs|shaft|balcony_shared|balcony_assigned|terrace|utility","name_he":"משרד 4","area_printed":101,"poly":[…],"area_poly":98.7}],
  "fixtures":[{"id":"wc_pan","p":[x,y],"rot":90}],
  "dims":[{"printed_cm":680,"a":[x,y],"b":[x,y],"measured":6.80}] }
```
`layouts/Lxx.json` holds what is *inside* offices (3.3). Interior partitions drawn inside an office belong to layout `plan`, not to `walls`.

### 3.2 Offices – `data/offices.json`
`[{ "index":1.., "id":"L02-04","level":"L02","no":"4","area":101,"poly":[…],"entry":[x,y],"facades":["SW","NE"…],"views":[{"id":"L02-04-a","eye":[x,y,z_above_ffl],"look_bearing_plan_deg":…,"side":"SW|NE|SE|NW"}], "layout_default":"plan" }]`
Index 0 = common areas. L06–L10 give 25 units (`L06-1`…`L10-5`) that share polygons. The index is stored in the corners of the models and in the lists of things: `pipeline/plan/offices.py` therefore keeps the first index of every storey when the division of one of them changes, and numbers may be left free (L05: 51 to 66 since it has 16 offices, 67 and 68 are free).

### 3.3 Fit-out layouts – `data/layouts/L02.json`
`{ "L02-04": { "plan": {"walls":[…3.1…],"doors":[…],"items":[{"id":"chair_task","p":[x,y],"rot":180,"z":0,"wd":[1.4,0.7]?,"v":0?}], "zones":[{"kind":"open|private|meeting|lounge|kitchen|reception|clinic","poly":[…]}]}, "open":{…}, "exec":{…}, "clinic":{…}, "studio":{…}, "shell":{…} } }`
Layout ids: `plan` (exactly as drawn in the brochure; a storey whose drawing shows empty offices has a proposal there and says so in its `fit` in `levels.json`: L01, L05), `open`, `exec`, `clinic`, `studio`, `shell` (bare). Palettes (orthogonal to layout): `oak`, `graphite`, `sand`, `olive`.
Ceiling lights belong to the shell (same for every layout).

### 3.4 Furniture catalogue – `data/furniture_catalog.json`
`{ id: {name_he,name_en,group,size:[w,d,h],glb,lods:[tris…],slots:[…],stretch:"w"|"wd"|null} }`. GLB = `assets/furniture/<id>.glb`, nodes `LOD0`,`LOD1`,`LOD2`; origin on the floor at footprint centre (wall-mounted / ceiling items as noted in the seed); front per section 1.
`furniture_catalog.json` is the lead's seed and read-only: each furniture team writes measured values (`size`, `lods`, `slots`, `stretch`, notes, extra assets) to `data/furniture.d/<team>.json`; the runtime merges them over the seed (`tools/merge-catalog.mjs`).

### 3.5 Materials – `data/materials.d/<team>.json`, merged by `tools/merge-materials.mjs` into `data/materials.json`
```jsonc
"wood_walnut": { "set":"wood_walnut"|null, "tile":1.2,            // metres per texture repeat
  "color":"#ffffff",        // sRGB; multiplies the texture, or is the base colour when set=null
  "rough":0.55,"roughTex":1.0, // roughness = rough * mix(1, 2*tex.g, roughTex), clamped
  "metal":0,"normal":1.0,"spec":0.5,          // F0 = 0.08*spec for dielectrics
  "coat":0,"coatRough":0.05,"sheen":0,
  "emit":null | {"color":"#ffd9a8","knits":3.0,"channel":"office|common|facade|sign|street|retail|screen|vehicle"},
  "flags":["stochastic","triplanar","two_sided","foliage","wet"],
  "slot":null | "floor|accent|wood|fabric_a|fabric_b|metal|laminate",   // palette-swappable
  "avg":[r,g,b] }           // linear mean albedo after tint, filled by the tool; used by the ray tracer
```
Texture set `assets/tex/<set>/{albedo,normal,arh}.ktx2`: 1024², tileable, `arh` = R ambient occlusion, G roughness, B height; normal = OpenGL (+Y).
Glass ids (special shader): `glass_facade glass_spandrel glass_retail glass_balustrade glass_partition glass_door glass_car mirror`.

**Foliage** (trees, shrubs, flowers, grass cards, indoor plants): alpha-tested cards use an atlas instead of a tiling set: `"atlas":"atlas_trees"`, `"flags":["foliage","two_sided"]`, `"alphaTest":0.5`, `"translucency":0..1`; files `assets/plants/<atlas>_{albedo,normal,arh}.ktx2` (albedo = RGBA with alpha, colours bled under the transparent area; arh.b = translucency mask). `TEXCOORD_0` = atlas uv 0..1 for those primitives. Wind: optional attribute `_WIND` vec2 = (bend weight 0..1, phase 0..1).
**Vehicles**: body paint = material id `car_paint` (slot `paint`); the instance `variant` 0–7 picks white, black, graphite, silver, blue, red, beige, dark green.

### 3.6 Instances – `data/instances/<team>_<name>.json`
`{ "asset":"assets/plants/olive_a.glb", "items":[[x,y,z,rotDeg,scale,variant],…] }` (B frame).

## 4. GLB conventions
- glTF 2.0 binary, world = section 1, real metres. **Architecture per floor is authored relative to its FFL (z=0)** and placed by the runtime; ground, roof, site and full-height façade trims are absolute. The viewer and the light baker go by the kind of the file and the role of the storey, never by the heights in it: the handrails of a floor may end above the next one.
- Node name `<chunk>/<part>`: chunks `L00…L11`, `facade_typ`, `ground`, `site`, … ; parts `floor, slab, walls, ceiling, lights, doors, core, stairs, glass, frames, trim, led, signs`. The app hides/offsets parts by name (cutaway = hide `ceiling`,`lights`, everything above).
- One primitive per material, **material name = material id** (no textures inside architecture GLBs).
- `TEXCOORD_0` in metres (1 uv = 1 m; walls: u along, v = height; floors: u=x, v=y). `TEXCOORD_1` = lightmap UV (written by the bake step). `COLOR_0` (optional, linear): rgb = tint multiplier, a = ambient occlusion.
- `_OFFICE` (optional float per vertex) = `offices.json` index; 0 = common.
- Glass panes: one quad (or thin box) per pane, `TEXCOORD_0` = pane uv 0..1, attribute `_PANE` vec4 = (width m, height m, random 0..1, kind 0 vision/1 spandrel/2 retail/3 balustrade/4 partition/5 door).
- Bevel/chamfer visible edges (3–10 mm) – razor edges read as CG. Consistent outward normals, no z-fighting (≥2 mm offsets), no T-junction cracks, watertight solids where practical.
- Optional node extras `{"rt":"proxy"}` = only for ray-traced reflections; `{"rt":"self"}` = use as is; otherwise not in the reflection scene.
- **Two materials never share a plane** (they flicker, the depth buffer cannot tell which is in front). After a build run `python3 pipeline/lib/planes.py FILE.glb --by .0025` (surroundings) or `--by .0005` (furniture, rooms, light map coordinates stay valid): it finds such faces in the finished file and moves the smaller patch outwards. `--dry -v` only lists them.

## 5. Runtime
Vanilla ES modules, import map to `../vendor/three` (r187), **no bundler**. WebGL2 on computers, WebGPU on phones and Macs (below). Fully custom materials (ShaderMaterial, GLSL3) – no MeshStandardMaterial in the product.
- `createX(ctx)` returns `{ group?, update?(dt, ctx), resize?, dispose? }`. `ctx = { renderer, scene, camera, store, assets, frames, levels, offices, materials, quality, events, pipeline, sun, rt }`.
- `store` (`src/core/store.js`): observable state – `time` (hours, local), `level`, `office`, `layouts{officeId}`, `palettes{officeId}`, `mode` (orbit|walk|office|tour|photo), `cutaway`, `explode`, `lights`, `weather`, `quality`, `lang`.
- URL params make every frame reproducible: `?shot=<name in data/shots.json>&time=18.9&q=high&ui=0&frames=8`. When stable the page sets `window.__READY=true`. Navigation lifts a preset's eye to at least 1.5 m above the surveyed ground (needed for `sw_facade`, `street_day`); `exact=1` keeps the camera of the file.
- Frame: cached cascaded shadows → depth/normal prepass → GTAO → opaque HDR (RGBA16F) + sky → copy → glass (ray-traced reflections + refraction of the copy) → TAA → bloom + auto exposure → AgX grade, sharpen, dither.
- Phones, Macs and weak computers have a short renderer: one pass over the scene, then live rays, resolve, final colours (`src/render/README.md`, "The short renderer").
- **WebGPU** (`src/wg/README.md`): where the browser has it on top of Metal (Safari from 26.4, Chrome on Macs) `src/wg/layer.js` takes the place of WebGL under three.js. Its shaders are the same GLSL texts, translated beforehand into `assets/wg/programs.json`: **who changes a text of the short renderer makes that pack anew in the same commit** (`tools/wgsl/README.md`). Live rays are compute shaders of their own (`src/wg/rays`). Never wait for the card there: no read-back in a frame, pipelines only through `prepare()`, answers through `wg.fetched()`; Safari ends its graphics process when a piece of work takes longer than three seconds.
- Pictures for saving and sharing come from `src/core/picture.js` (Safari hands out empty ones through `canvas.toBlob` with WebGPU).
- Shared uniforms live in `src/render/globals.js`; every shader (including reflection-hit shading) uses the same sun, sky, fog and lamp values.
- Building interior uses per-office state (`palette, lamp dimmer, flags, layout`) in a data texture indexed by `_OFFICE`.

**Hosting.** The product is a folder of static files and must also run as a private hosted page: sandboxed frame, own files by relative path only, workers and WebAssembly allowed, no request to any other host. There is no query string (all defaults must be good), `localStorage` may throw, script-started downloads, `alert` and `window.open` do nothing, pointer lock and fullscreen only from a click and may be refused. Features that depend on these need a visible fallback (e.g. show the picture and a copy button instead of a dead download button). At most 256 new files per upload: prefer a few packed files over hundreds of tiny ones.

**Loading.** In a release (`tools/release.mjs`) all data are gathered in JSON packs, one file per line, named by content hash; `assets/packs/index.json` tells where each file stands, `<html data-packs>` switches it on, `src/core/unpack.js` (a worker) reads them. Modules notice nothing: they ask `ctx.assets` as during development. Order: 0 data, 1 building, near ground, basic light (these are requested at once when the page starts), 2 doors, computed light, partitions, street, 3 the rest, 4 distant view and fine textures. The storey a visitor goes to overtakes everything that waits (`assets.focus(pattern)`, called in `main.js`). The first picture is drawn when the usual shaders are compiled and the files of 0 and 1 are in (`assets.urgent === 0`), after 45 s at the latest, and the loading screen goes with the first one that has no hole (src/render/README.md, *Shaders on phones*). Behind the loading line stands a picture of the opening view (`assets/poster`, drawn by `tools/poster.mjs`), which `index.html` lays exactly over the picture that comes; an address with a view of its own, and a page that starts again to come back to one, keep the plain screen. `assets.bytes(true)` = [arrived, whole] of that first part; `window.__START` = seconds until modules, files, shaders, picture, and why the loading screen went (`by`, `lacks`). Visit of a release on a slow line: `src/core/test/unpack.mjs DIR` checks every file.

## 6. Light
- Photometric: radiance in **kilonits**, illuminance in **kilolux** (noon sun ⟂ ≈ 100, office desk 0.5, LED edge line 5–10, LED panel 3–5). Auto exposure + EV bias. Same numbers in the Rust engine and GLSL.
- Date fixed at 21 April, lat 32.7682, lon 35.0507, UTC+3. `time` drives the sun. Default hero time = blue hour, as in the brochure.
- **Baked transfer model** (makes GI follow the time slider). Four RGBA8 maps per atlas (sqrt-encoded, scale in manifest):
  - T0 = irradiance transfer from the low sky (elevation 0–35°) split by azimuth lobes around B directions +x, +y, −x, −y with weights `max(0,cos)²` (sum to 1);
  - T1 = [zenith sky (35–90°), sun key 0,1,2]; T2 = [sun keys 3,4,5,6]; sun keys = *indirect only* irradiance per unit sun illuminance at local times 6:40, 8:00, 10:00, 12:40, 15:00, 17:00, 18:40;
  - T3 = rgb lamp irradiance (kilolux at 100 %) + a = ambient occlusion.
  - `E = Σ T0_k·L_low,k + T1.r·L_zen + Σ w_j(t)·T_sun,j·E_sun + T3.rgb·dimmer`. An unoccluded up-facing surface under a uniform sky of radiance 1 gives E = π.
  - Variants: shell lit with layout `plan` partitions (A) and without (B). Furniture uses an irradiance volume (SH-L1, 1.5 m grid, 2 heights per level) with the same channels.
- Everything must also look right *before* bakes exist (analytic fallback).

## 7. Rust engine
`engine/crates/{rt-core,rt-bake,rt-wasm,lm-codec,status-core,rt-gpu,rt-gpu-phone}`. Our own code for BVH (binned SAH, two-level with instances), traversal, sampling, BRDFs, path integrator (NEE + MIS), denoiser; no external ray-tracing crates. Uses: (1) native baker/renderer CLI, (2) WASM: builds the GPU BVH for real-time reflections, picking/collision rays, progressive path-traced photo mode in workers (must work without cross-origin isolation), (3) reference renders. The GLSL traversal of the Rust-built BVH lives in `src/rt/`.

## 8. Budgets
Total shipped ≤ 120 MB, first interactive view ≤ 35 MB, no file > 20 MB. In-view triangles ≤ 4 M high / 1.5 M medium. Draw calls ≤ 800. GPU textures ≤ 700 MB high, 300 MB medium. 60 fps target on a mid-range discrete/Apple-silicon GPU at 1080p "high". There are two versions of the page: the full one, and the fast one (`ctx.quality.lean`) for phones, Macs and computers with a weak graphics card. `src/core/version.js` settles it before the first module is loaded, by the name of the card or a measurement; after that it is a constant (`ctx.version`; tests: `?lean=0` full, `1` phone, `2` weak computer, `?card=NAME`). On the visitor's machine `src/core/climb.js` moves along one ladder of rungs (`src/core/ladder.js`: quality + share of the pixels + density of the rays + extras): from 40 fps up, below 24 fps down, up to `ultra`; with WebGPU the time of the card (`ctx.wg.ms`) decides, because Safari holds the rate at 30. As long as models, textures, shaders, first draws or shadow maps come in after a change of rung or place, three seconds at most, slow pictures are not held against the rung; later on the same holds for every picture that brings in something new (a storey is being furnished), for eight seconds at most. Until the live rays are in the picture (`ctx.wg.rays.passes.ready`) their share of the cost is added to what was measured. A module that stops the pictures on purpose sets `ctx.wg.paused = performance.now()`: half a second after that does not count either. Modules read `ctx.quality` in every frame (`name`, and `key`, which also changes between rungs of one quality), listen to `store.on('quality')`, and find the rung in `ctx.ladder.rung` (event `rung`). A visit begins on a low rung and climbs within seconds: what a module makes only once at the start is made for `ctx.quality.once`, the quality that suits the card. Tests: `?ladder=0` off, `?rung=N`, `?fps=N`; with `?frames=N` it is off. In the fast version and in Safari `src/core/pace.js` leaves calls of the frame loop out while the graphics card is behind: `update(dt)` comes once per picture, not once per `requestAnimationFrame`.

## 9. Checking your work
- `node status/tools/preview.mjs --glb a.glb,b.glb --cam x,y,z --look x,y,z [--fov 45] [--time day|dusk] [--w 1280 --h 720] [--clay] [--wire] --out /path.png` – quick neutral render of GLBs with `materials.json` colours/textures (B-frame coordinates).
- `node status/tools/shot.mjs --shot <name> [--time 18.9] [--q high] --out /path.png` – the real app.
- `status/data/shots.json` – named cameras that match the brochure images. Optional keys: `pp:[x,y]` principal point as fraction of the frame from top-left (level street cameras with vertical shift; default centre), `size:[w,h]` of the matched reference, `note`.
- `status/data/photogrammetry.json` – positions measured from the original renders (signs, slot frames, roof objects, plaza, solved cameras), with uncertainty. `render_z` = height in the 9-storey render, `z` = height in our 10-storey building (+3.80 for everything on the roof and the STATUS sign). Tools: `status/pipeline/lib/camsolve.py`, `status/qa/overlay.py`. Owner: Photogrammetry.

## 10. References (`$SCRATCH`)
- **Floor 4 (client decision, 2026-12-24): only the latest division, the 11 offices of brochure p20.** The older 18-office version from the website is not offered as an option and not mentioned in the UI.
- **Which source wins.** Plans: brochure pages 17–22 (Dec 2026) over the website's plan PDFs (Mar 2025; floors 2, 3, 5 identical, floor 4 was re-divided from 18 to 11 offices). Proportions and geometry: the *original* renders in `web/` and the tour scene `e` (the brochure's pictures of the same views are retouched: floor lines are unevenly spaced). Look, materials, lobby design, mood: the brochure (newer).
- `web/` original renders from the project website (1066×730): `slide-1` SW facade, `slide-2` **complete rear in daylight (NE + N + SE facades, terrace, rear shops, plaza edge, lawn, turning circle)**, `slide-3`/`img04.jpg` junction corner in daylight, `slide-4` cafe corner with steps and planters, `slide-7` roof, `slide-8` aerial in the real site with the designed plaza, `slide-5/-6` older lobby version (do not follow). `web/solve_front.py`, `web/solve_rear2.py` = camera solves.
- `tour/e_front_low.jpg`, `tour/e_bldg_crop.jpg`: designed plaza from the air: revolving door on the NW face, slab sign STATUS at the junction steps, tall STATUS totem at x≈15.5 on the SW face, cafe terrace W/NW, two white-parasol and four coral-parasol groups towards SE, planting strip with one gap along Bar-Yehuda.
- `pdf/pages/p-17…22.png` plans at 300 dpi (4167×2500); `pdf/src.pdf` (page 17 is full vector CAD; parsed paths in B metres: `plans/p17.pkl`); page registration: `data/plan/registration.json` (**`pdf/p17.pkl` and `pdf/reg.json` are superseded, up to 0.14 m off**); `view/pg-NN.jpg` all 25 pages at 150 dpi.
- Full-res renders: `pdf/imgs_-003` (aerial roof, p5), `-007` (SW façade dusk, p9), `-008` (rear, p10), `-009` (lobby, p11), `-010` (elevator lobby, p12), `-011` (entrance corner, p13), `-012` (street café, p14), last image (aerial dusk, p24); pages 3 and 4 for dusk corner and rooftop.
- `gis/ortho_site.jpg` (2026 ortho; centre local E,N = 80,0; half 130 m; 8 px/m), `gis/ortho_bldg.jpg` (centre 86,−10; half 46 m; 20 px/m), `gis/ortho.py cx cy half z px_per_m out.jpg` for more, `gis/osm_*.xml` + `gis/osmload.py`.
- `tour/` 360° drone panoramas (`dl.py <scene> <level> [faces]`; scene `e` = architect's model composited into the real site, `current` = as is, `2…10` = real view from each floor's height); sheets `sheet_*.jpg`; `gcp_d.jpg` = straight-down junction (road markings).
