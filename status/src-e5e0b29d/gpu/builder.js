// Thread for the heavy work on the processor: hierarchies, lists of lamps, tables of the sky (build.js, engine/crates/rt-gpu). Keeps the last scene, so that another hour or other dimmers cost little.
import init, * as lib from '../../assets/rt-a1c738ce/rt_gpu.js'; import { build } from './build.js'; import { serve } from './threads.js';
let wasm = null, last = null; const own = a => a.slice().buffer;
serve({
  async init({ module }) { wasm = await init({ module_or_path: module }); },
  async build(pack) { last?.free(); last = null; const b = last = await build({ lib, memory: wasm.memory }, pack), buffers = [0, 1, 2, 3].map(i => { const a = own(b.buffer(i)); b.drop(i); return a; }); return { layout: b.layout, stats: { ...b.stats, memory: wasm.memory.buffer.byteLength }, buffers, transfer: [...buffers] }; },
  /** other light on the same scene -> the part of the tables that changes */
  async light({ sky, lamps, dim, tint }) { const { at, data } = await last.light({ sky, lamps, dim, tint }), d = own(data); return { at, data: d, lamps: last.stats.lamps, transfer: [d] }; },
});
