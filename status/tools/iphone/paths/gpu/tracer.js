// Passes over a pool of paths (wgsl/path.wgsl.js) and the sums they leave behind. One round = every path goes one surface further.
import { common } from './wgsl/common.wgsl.js'; import { scene } from './wgsl/scene.wgsl.js'; import { trace } from './wgsl/trace.wgsl.js'; import { glass } from './wgsl/glass.wgsl.js'; import { bsdf } from './wgsl/bsdf.wgsl.js'; import { light } from './wgsl/light.wgsl.js'; import { surface } from './wgsl/surface.wgsl.js'; import { app } from './wgsl/app.wgsl.js'; import { state, kernels, begin, plan, extend, shadows, mirrors, PATH, FILM, SAMPLE, BANDS, COUNTERS } from './wgsl/path.wgsl.js'; import { cache, settle, CELL } from './wgsl/cache.wgsl.js';
import { ARRAYS } from './pictures.js'; import { sceneLayout } from './scene.js';
export const CTL = 16 + BANDS; // words in front of the memory of light
const geometry = surface.slice(0, surface.indexOf('/// one point of a texture set'));
/** source text of every pass; stack: entries of the traversal stack */
export function sources({ stack = 32 } = {}) { const S = scene({ arrays: ARRAYS }), t = o => trace({ stack, ...o }); return { begin: [common, S, state, begin], settle: [common, S, state, cache, settle], shade: [common, S, state, cache, glass, bsdf, light, surface, app, kernels], extend: [common, S, state, glass, t({ shadow: false }), extend], shadows: [common, S, state, glass, t({ closest: false }), shadows], mirrors: [common, S, state, glass, t({ shadow: false }), geometry, mirrors] }; }
/** compiled once per device: { layouts, pipes } */
export async function compile(device, o) {
  const C = GPUShaderStage.COMPUTE, layouts = [sceneLayout(device), device.createBindGroupLayout({ label: 'state', entries: [0, 1, 2, 3].map(binding => ({ binding, visibility: C, buffer: { type: 'storage' } })) })], layout = device.createPipelineLayout({ bindGroupLayouts: layouts }), pipes = {};
  const small = device.createBindGroupLayout({ label: 'plan', entries: ['storage', 'storage'].map((type, binding) => ({ binding, visibility: C, buffer: { type } })) }); layouts.push(small);
  pipes.plan = await device.createComputePipelineAsync({ label: 'plan', layout: device.createPipelineLayout({ bindGroupLayouts: [small] }), compute: { module: device.createShaderModule({ label: 'plan', code: plan }), entryPoint: 'plan' } });
  await Promise.all(Object.entries(sources(o)).map(async ([name, parts]) => { const module = device.createShaderModule({ label: name, code: parts.join('\n') }); pipes[name] = await device.createComputePipelineAsync({ label: name, layout, compute: { module, entryPoint: name } }); })); return { layouts, pipes };
}
const round = n => Math.ceil(n / 64) * 64, room = slots => round(slots * 1.5); // further shadow rays: outside, where sun, sky and lamps are all there, fewer make visible grain
/** counters, the memory of light and the lists of light samples: outlives the views. cells: number of patches (a power of two, 0 = none), slots: paths in flight at most */
export function createMemory({ device, mem, cells = 0, slots = 65536, extra = room(slots) }) {
  const U = GPUBufferUsage, list = CTL + cells * CELL, buffer = mem.buffer((list + 2 * (round(slots) + extra)) * 4, U.STORAGE | U.COPY_DST | U.COPY_SRC, 'control and memory of light'), M = { buffer, cells, list: list - CTL, slots, /** rounds since the light was last forgotten */ age: 0,
    clear(enc) { if (cells) enc.clearBuffer(buffer, CTL * 4, cells * CELL * 4); M.age = 0; }, dispose() { mem.drop(buffer); } }; return M;
}
/** rows: height of the film's window, a multiple of 64 */
export function createTracer({ device, mem, kernels: { layouts, pipes }, scene, width, height, slots = 65536, extra = room(slots), rows = 256, memory = null }) {
  const U = GPUBufferUsage, P = scene.params, turn = Math.ceil(height / 64) * 64; slots = round(slots);
  const own = { path: mem.buffer(slots * PATH * 16, U.STORAGE | U.COPY_DST | U.COPY_SRC, 'paths'), queue: mem.buffer((slots + 2 * extra) * SAMPLE * 16, U.STORAGE | U.COPY_DST | U.COPY_SRC, 'light samples'), groups: mem.buffer(32, U.STORAGE | U.INDIRECT, 'number of light samples'), film: mem.buffer(width * rows * FILM * 16, U.STORAGE | U.COPY_DST | U.COPY_SRC, 'film') }, M = memory || createMemory({ device, mem, slots }), all = { ...own, ctl: M.buffer };
  const group = device.createBindGroup({ label: 'state', layout: layouts[1], entries: [own.path, M.buffer, own.queue, own.film].map((buffer, binding) => ({ binding, resource: { buffer } })) });
  const counts = device.createBindGroup({ label: 'plan', layout: layouts[2], entries: [M.buffer, own.groups].map((buffer, binding) => ({ binding, resource: { buffer } })) });
  /** one pass of the round: name, number of groups or place of the arguments in `groups` */
  const go = (c, k, g) => { c.setBindGroup(0, k === 'plan' ? counts : scene.group); c.setBindGroup(1, group); c.setPipeline(pipes[k]); if (g < 0) c.dispatchWorkgroupsIndirect(own.groups, ~g); else c.dispatchWorkgroups(g); };
  P.set({ width, height, slots, extra, rows, turn, until: 0, sweeps: [1, 0, 1, 0], tiles: Math.ceil(width / 8), bounces: 8, roulette: 1, splits: 2, full_nee: 1, flags: 1 | 2, log2_spp: 10, seed: 1, limit: 0, tries: 1, gain: 1, at_cells: 0, at_list: M.list, cell_mask: Math.max(M.cells - 1, 0), learn: 0, keep: 1024, least: 4, chain: 5, after: 1 });
  const T = { width, height, slots, extra, rows, turn, bands: BANDS, buffers: all, memory: M,
    /** three.js camera: matrixWorld, projectionMatrix (a shifted lens is part of it) */
    view(world, proj, { aperture = 0, focus = 10 } = {}) { const c = i => [world[i * 4], world[i * 4 + 1], world[i * 4 + 2]], n = v => { const l = Math.hypot(...v); return v.map(x => x / l); }, ty = 1 / proj[5], tx = 1 / proj[0]; P.set({ cam_pos: c(3), cam_x: n(c(0)).map(v => v * tx), cam_y: n(c(1)).map(v => v * ty), cam_z: n(c(2)).map(v => -v), shift: [proj[8], proj[9]], aperture, focus: Math.max(focus, .01), cone: 2 * ty / height }); return T; },
    options(o) { P.set(o); return T; },
    /** forgets all paths and counters: the next round begins at the top */
    reset() { scene.flush(); const e = device.createCommandEncoder(); e.clearBuffer(own.path); e.clearBuffer(M.buffer, 0, CTL * 4); device.queue.submit([e.finish()]); return T; },
    /** the light has changed, or the view is in another place: everything learned is forgotten. unit: brightness that counts as 1 / 65536 of the brightest sample */
    forget({ mid, size = .08, unit }) { const e = device.createCommandEncoder(); M.clear(e); device.queue.submit([e.finish()]); P.set({ cell_mid: mid, cell_size: size, unit }); return T; },
    steps() { const groups = Math.ceil(slots / 64); return [['begin', 1], ['shade', groups], ['plan', 1], ...(P.get('sun_on') && P.get('mirrors') && (P.get('flags') & 2) ? [['mirrors', ~0]] : []), ['shadows', ~16], ['extend', groups]]; },
    /** n rounds; marks: set of time stamps, two for every pass */
    encode(enc, n = 1, marks = null, pass = undefined) {
      const steps = T.steps();
      if (!marks) { const c = enc.beginComputePass({ label: 'paths', ...pass }); for (let i = 0; i < n; i++, M.age++) { if (M.cells && !(M.age & 3)) go(c, 'settle', M.cells / 64); for (const [k, g] of steps) go(c, k, g); } c.end(); return; }
      for (let i = 0; i < n; i++) for (const [j, [k, g]] of steps.entries()) { const c = enc.beginComputePass({ timestampWrites: { querySet: marks, beginningOfPassWriteIndex: 2 * (i * steps.length + j), endOfPassWriteIndex: 2 * (i * steps.length + j) + 1 } }); go(c, k, g); c.end(); }
    },
    /** single passes by name, for measurements */
    only(enc, names, o) { const g = Object.fromEntries(T.steps()), c = enc.beginComputePass(o); for (const k of names) if (k in g) go(c, k, g[k]); c.end(); },
    async read(what, offset = 0, size = undefined) { const src = all[what], n = size ?? src.size - offset, b = device.createBuffer({ size: n, usage: U.MAP_READ | U.COPY_DST }), e = device.createCommandEncoder(); e.copyBufferToBuffer(src, offset, b, 0, n); device.queue.submit([e.finish()]); await b.mapAsync(GPUMapMode.READ); const a = b.getMappedRange().slice(0); b.destroy(); return a; },
    /** counters by name, and those of the bands */
    counters(u) { return { ...Object.fromEntries(COUNTERS.map((k, i) => [k, u[i]])), bands: u.subarray(16, 16 + BANDS) }; }, counterBytes: CTL * 4,
    async progress() { return T.counters(new Uint32Array(await T.read('ctl', 0, CTL * 4))); },
    /** n rounds with a time stamp around every pass -> { pass: milliseconds per round } */
    async profile(n = 8) {
      const steps = T.steps(), count = 2 * n * steps.length, set = device.createQuerySet({ type: 'timestamp', count }), b = device.createBuffer({ size: count * 8, usage: U.QUERY_RESOLVE | U.COPY_SRC }), r = device.createBuffer({ size: count * 8, usage: U.MAP_READ | U.COPY_DST }), e = device.createCommandEncoder(); T.encode(e, n, set); e.resolveQuerySet(set, 0, count, b, 0); e.copyBufferToBuffer(b, 0, r, 0, count * 8); device.queue.submit([e.finish()]);
      await r.mapAsync(GPUMapMode.READ); const t = new BigUint64Array(r.getMappedRange().slice(0)), o = {}; for (let i = 0; i < n; i++) steps.forEach(([k], j) => { const q = 2 * (i * steps.length + j); o[k] = (o[k] || 0) + Number(t[q + 1] - t[q]) / 1e6 / n; }); set.destroy(); b.destroy(); r.destroy(); return o;
    },
    dispose() { if (!memory) M.dispose(); Object.values(own).forEach(b => mem.drop(b)); } };
  return T;
}
