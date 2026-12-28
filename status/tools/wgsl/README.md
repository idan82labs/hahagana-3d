# Shaders for WebGPU: translating and checking

- `translate.mjs`: one GLSL program of the page -> WGSL. `pack.mjs`: brings `assets/wg/programs.json` up to date from visits of the page. How to call them stands in their first lines.
- `alt.mjs`: other versions of the phone's shaders for a comparison in the running page (`../iphone/parts.js`).
- `webkit.sh`: does Safari take the shaders? Compiles every WGSL text with **WebKit's own compiler** (C++ of the versions that iPhones have) on Linux, without an iPhone.

## The pack (`assets/wg/programs.json`)

The page never translates by itself: what is not in the pack is not drawn with WebGPU (`wg.stats.missing`). So **after every change of a text of the short renderer** (`src/render/glsl/{lite,mirror,glass_shade}.glsl.js`, `taa_lite.js`, `exposure.js`, `bloom.js`, `grade.js`, sky, far view, cars) the pack has to be made anew, in the same commit:

1. Open the page with `?wg=2&wgrec=1&lean=1`, walk through the views that need the changed texts and save `__STATUS.wg.layer.visit()` as JSON (`../iphone/tour.js` does it for 17 views). Without a Mac: `node tools/wgsl/visit.mjs OUT [--views dusk,day]` does all of it with WebGPU in software and translates new texts on the spot, so that their pipelines are recorded in the same visit; it also asks for `sky:photo`, which no view needs. On GitHub's machines, several views at once: change `run.txt` and push (`.github/workflows/status-wgsl.yml`), then fetch the artifacts.
2. `node tools/wgsl/pack.mjs visit.json` (needs `glslangValidator`, `naga` and, for texts with `mediump`, `spirv-opt`). The path tracer's programs (`sky:pt:*`) stay from the old pack.
3. `tools/wgsl/webkit.sh 27.2`, then `26.5`, then `26.0`: **one after the other**, two versions at the same time write into each other's results.

What to know about the texts
- `mediump` in GLSL becomes real 16-bit arithmetic (`enable f16;`); a browser without `shader-f16` gets the same text with 32 bits (`widened()` in `layer.js`, `?f16=0`; `?f16=test` rounds 32 bits like 16). Not for places in metres, depths, sums over many pictures.
- Numbers between the corner stage and the pixel stage, uniform blocks and textures are counted **from the pixel stage**, so that programs with the same pixel text keep the same WGSL there. The pack stores each text once (`texts`), Safari builds chip code once per pixel text, colour formats, blending and corner layout.
- What the *pixel* stage may see (visibility bit 2 in the layouts) is part of Safari's text, also where nothing reads it: number and kind have to be the same in all programs that should share.
- Loops with a fixed number of turns are better written out, `switch` and tables inside loops avoided: WebKit adds a counter in memory to each of them (`MetalFunctionWriter.cpp`).
- `prepass-generic`, `shadow-generic` and `glass:fallback` are left out on purpose, the short renderer never draws with them.

## webkit.sh

```sh
apt-get install -y git cmake ninja-build clang ruby perl python3 gperf libicu-dev   # once; node 22 as for the other tools
tools/wgsl/webkit.sh               # iOS 26.5: full table. Exit status 1 = something fails
tools/wgsl/webkit.sh 26.0 --short  # another version, only the sums and the faults
tools/wgsl/webkit.sh all           # 27.2 27.0 26.5 26.2 26.0 one after the other; also: 27.1 26.4 26.1 (26.3 was never published), main, or any tag of WebKit
tools/wgsl/webkit.sh --msl         # keeps the Metal text of every shader, for a Mac (below)
```

The first run of a version fetches about 120 MB (200 MB from 27.0 on) from github.com/WebKit/WebKit and builds for some minutes (`JOBS=2`); later ones take five seconds. Sources, builds and results stay in `$WEBKIT_DIR` (default `/tmp/webkit-wgsl`), never in this repository. `main` is kept as it was fetched: delete its folder for a newer one.

What is compiled
- `assets/wg/programs.json`: every recorded pipeline with exactly the texts and layouts that the page uses (`vertexText()` is taken out of `src/wg/layer.js`, the shared textures come from `src/wg/shared.js`); besides that every program for textures and for the canvas, with both ranges of depth. A text with 16-bit numbers is also compiled the way a card without them gets it (`:32 bits`).
- The kernels of `src/wg/rays` and `src/gpu`, the small modules inside `layer.js`, `rays/bench.js`, `pictures.js`. New `…Kernel` functions in `rays/wgsl/passes.wgsl.js` are found by themselves; other new places go into `check.mjs` inside the script.

What is checked: parser, types, layouts, sizes (8192 bytes of variables per function), Metal text; then the rules of `createRenderPipeline` between the stages, for vertex buffers and targets, with the limits that `src/wg/index.js` asks for. A stop of the compiler is reported as `crash`: in Safari the graphics process would die.

What is not: Apple's compiler behind it (Metal text -> graphics card) and whatever happens while drawing. The Metal text can be tried on any Mac with Xcode, also a virtual one:
`for f in msl/*.metal; do xcrun -sdk iphoneos metal -std=metal3.2 -fmetal-math-mode=relaxed -D__wgslMetalAppleGPUFamily=9 -c "$f" -o /dev/null || echo "$f"; done`

Good to know: WebKit has no check of derivatives in branches (`derivative_uniformity`), knows of all extensions only `f16` (`subgroups` from 27.2 on), and up to 26 limits the numbers between the stages (`maxInterStageShaderComponents`: 64 unless asked for).

## Textures that all programs share

Safari goes through all textures of a bind group whenever the group is set, from 27.2 on through every level and layer of them (`RenderPassEncoder.mm`, `setBindGroup`). So the textures that are the same for all draws of the main pass stand in `@group(2)`, set once per pass. The pack knows nothing of it: `translate.mjs` puts every texture into `@group(1)`, and `src/wg/shared.js` moves the shared ones just before the text goes to the compiler. A new texture of the main pass that is the same for all draws: put its name into the lists there (textures in one row share a sampler, so they need the same filters and edges; the layer reports when they do not fit).
