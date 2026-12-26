// Passes over a pool of paths (wgsl/path.wgsl.js) and the sums they leave behind. One round = every path goes one surface further.
import { common } from './wgsl/common.wgsl.js'; import { scene } from './wgsl/scene.wgsl.js'; import { trace } from './wgsl/trace.wgsl.js'; import { glass } from './wgsl/glass.wgsl.js'; import { bsdf } from './wgsl/bsdf.wgsl.js'; import { light } from './wgsl/light.wgsl.js'; import { surface } from './wgsl/surface.wgsl.js'; import { app } from './wgsl/app.wgsl.js'; import { state, kernels, begin, plan, extend, shadows, mirrors, PATH, FILM, SAMPLE, BANDS, LISTS, INDIRECT, COUNTERS } from './wgsl/path.wgsl.js'; import { cache, settle, CELL } from './wgsl/cache.wgsl.js';
import { ARRAYS } from './pictures.js'; import { sceneLayout, pictureLayout } from './scene.js';
export const CTL = 16 + BANDS; // words in front of the memory of light
const geometry = surface.slice(0, surface.indexOf('/// one point of a texture set'));
const PATHS = ['events', 'seen', 'unseen', 'aim', 'onward']; // entry points of the module `paths`
/** source text of every module; stack: entries of the traversal stack, shared: number of pictures of the renderer that are read instead of our own, fine: textures on all surfaces (path.wgsl.js) */
export function sources({ stack = 32, shared = 0, fine = false } = {}) { const S = scene({ arrays: ARRAYS, shared }), t = o => trace({ stack, ...o }); return { begin: [common, S, state, begin], settle: [common, S, state, cache, settle], paths: [common, scene({ arrays: ARRAYS, shared, pictures: true }), state, cache, glass, bsdf, light, surface, app, kernels({ fine })], extend: [common, S, state, glass, t({ shadow: false }), extend], shadows: [common, S, state, glass, t({ closest: false }), shadows], mirrors: [common, S, state, glass, t({ shadow: false }), geometry, mirrors] }; }
/** compiled once per device: { layouts, pipes }. pause(name, ms): awaited after every kernel, then they are made one after the other (some browsers compile on the thread that draws) */
export async function compile(device, { pause = null, ...o } = {}) {
  const C = GPUShaderStage.COMPUTE, layouts = [sceneLayout(device), device.createBindGroupLayout({ label: 'state', entries: [0, 1, 2, 3].map(binding => ({ binding, visibility: C, buffer: { type: 'storage' } })) }), pictureLayout(device, o.shared), device.createBindGroupLayout({ label: 'plan', entries: ['storage', 'storage'].map((type, binding) => ({ binding, visibility: C, buffer: { type } })) })], pipes = {};
  const of = (...i) => device.createPipelineLayout({ bindGroupLayouts: i.map(k => layouts[k]) }), plain = of(0, 1), painted = of(0, 1, 2), small = of(3), src = sources(o), modules = {}, module = k => (modules[k] ||= device.createShaderModule({ label: k, code: k === 'plan' ? plan : src[k].join('\n') }));
  const jobs = ['plan', 'begin', 'settle', 'extend', 'shadows', 'mirrors', ...PATHS].map(k => async () => { const t = performance.now(); pipes[k] = await device.createComputePipelineAsync({ label: k, layout: k === 'plan' ? small : k === 'seen' || (o.fine && k === 'unseen') ? painted : plain, compute: { module: module(PATHS.includes(k) ? 'paths' : k), entryPoint: k } }); await pause?.(k, performance.now() - t); });
  if (pause) for (const j of jobs) await j(); else await Promise.all(jobs.map(j => j())); return { layouts, pipes };
}
const round = n => Math.ceil(n / 64) * 64, room = slots => round(slots * 1.5); // further shadow rays: outside, where sun, sky and lamps are all there, fewer make visible grain
/** counters, the memory of light and the lists of light samples: outlives the views. cells: number of patches (a power of two, 0 = none), slots: paths in flight at most */
export function createMemory({ device, mem, cells = 0, slots = 65536, extra = room(slots) }) {
  const U = GPUBufferUsage, list = CTL + cells * CELL, buffer = mem.buffer((list + 2 * (round(slots) + extra) + LISTS * round(slots)) * 4, U.STORAGE | U.COPY_DST | U.COPY_SRC, 'control and memory of light'), M = { buffer, cells, list: list - CTL, slots, /** rounds since the light was last forgotten */ age: 0,
    clear(enc) { if (cells) enc.clearBuffer(buffer, CTL * 4, cells * CELL * 4); M.age = 0; }, dispose() { mem.drop(buffer); } }; return M;
}
/** rows: height of the film's window, a multiple of 64 */
export function createTracer({ device, mem, kernels: { layouts, pipes }, scene, width, height, slots = 65536, extra = room(slots), rows = 256, memory = null }) {
  const U = GPUBufferUsage, P = scene.params, turn = Math.ceil(height / 64) * 64; slots = round(slots);
  const own = { path: mem.buffer(slots * PATH * 16, U.STORAGE | U.COPY_DST | U.COPY_SRC, 'paths'), queue: mem.buffer((slots + 2 * extra) * SAMPLE * 16, U.STORAGE | U.COPY_DST | U.COPY_SRC, 'light samples'), groups: mem.buffer(Object.keys(INDIRECT).length * 16, U.STORAGE | U.INDIRECT, 'lengths of the lists'), film: mem.buffer(width * rows * FILM * 16, U.STORAGE | U.COPY_DST | U.COPY_SRC, 'film') }, M = memory || createMemory({ device, mem, slots }), all = { ...own, ctl: M.buffer };
  const group = device.createBindGroup({ label: 'state', layout: layouts[1], entries: [own.path, M.buffer, own.queue, own.film].map((buffer, binding) => ({ binding, resource: { buffer } })) });
  const counts = device.createBindGroup({ label: 'plan', layout: layouts[3], entries: [M.buffer, own.groups].map((buffer, binding) => ({ binding, resource: { buffer } })) });
  /** one pass of the round; the pictures are bound once for a whole pass encoder (Safari looks at every layer and level each time) */
  const go = (c, k, g) => { c.setBindGroup(0, k === 'plan' ? counts : scene.group); if (k !== 'plan') c.setBindGroup(1, group); c.setPipeline(pipes[k]); if (g < 0) c.dispatchWorkgroupsIndirect(own.groups, INDIRECT[k]); else c.dispatchWorkgroups(g); };
  P.set({ width, height, slots, extra, rows, turn, until: 0, sweeps: [1, 0, 1, 0], tiles: Math.ceil(width / 8), bounces: 8, roulette: 1, splits: 2, full_nee: 1, flags: 1 | 2, log2_spp: 10, seed: 1, limit: 0, tries: 1, gain: 1, at_cells: 0, at_list: M.list, cell_mask: Math.max(M.cells - 1, 0), learn: 0, keep: 1024, least: 4, chain: 5, after: 1 });
  const T = { width, height, slots, extra, rows, turn, bands: BANDS, buffers: all, memory: M,
    /** three.js camera: matrixWorld, projectionMatrix (a shifted lens is part of it) */
    view(world, proj, { aperture = 0, focus = 10 } = {}) { const c = i => [world[i * 4], world[i * 4 + 1], world[i * 4 + 2]], n = v => { const l = Math.hypot(...v); return v.map(x => x / l); }, ty = 1 / proj[5], tx = 1 / proj[0]; P.set({ cam_pos: c(3), cam_x: n(c(0)).map(v => v * tx), cam_y: n(c(1)).map(v => v * ty), cam_z: n(c(2)).map(v => -v), shift: [proj[8], proj[9]], aperture, focus: Math.max(focus, .01), cone: 2 * ty / height }); return T; },
    options(o) { P.set(o); return T; },
    /** forgets all paths and counters: the next round begins at the top */
    reset() { scene.flush(); const e = device.createCommandEncoder(); e.clearBuffer(own.path); e.clearBuffer(M.buffer, 0, CTL * 4); device.queue.submit([e.finish()]); return T; },
    /** the light has changed, or the view is in another place: everything learned is forgotten. unit: brightness that counts as 1 / 65536 of the brightest sample */
    forget({ mid, size = .08, unit }) { const e = device.createCommandEncoder(); M.clear(e); device.queue.submit([e.finish()]); P.set({ cell_mid: mid, cell_size: size, unit }); return T; },
    /** one round: [pass, number of groups (-1: as the lists say)] */
    steps() { return [['begin', 1], ['extend', Math.ceil(slots / 64)], ['plan', 1], ['events', -1], ['plan', 1], ['seen', -1], ['unseen', -1], ['plan', 1], ['aim', -1], ['onward', -1], ['plan', 1], ...(P.get('sun_on') && P.get('mirrors') && (P.get('flags') & 2) ? [['mirrors', -1]] : []), ['shadows', -1]]; },
    /** n rounds; marks: set of time stamps, two for every pass */
    encode(enc, n = 1, marks = null, pass = undefined) {
      const steps = T.steps();
      if (!marks) { const c = enc.beginComputePass({ label: 'paths', ...pass }); c.setBindGroup(2, scene.pictures); for (let i = 0; i < n; i++, M.age++) { if (M.cells && !(M.age & 3)) go(c, 'settle', M.cells / 64); for (const [k, g] of steps) go(c, k, g); } c.end(); return; }
      for (let i = 0; i < n; i++) for (const [j, [k, g]] of steps.entries()) { const c = enc.beginComputePass({ timestampWrites: { querySet: marks, beginningOfPassWriteIndex: 2 * (i * steps.length + j), endOfPassWriteIndex: 2 * (i * steps.length + j) + 1 } }); c.setBindGroup(2, scene.pictures); go(c, k, g); c.end(); }
    },
    /** memory of light: what has been learned becomes known */ settle(c) { go(c, 'settle', M.cells / 64); }, /** where the lists are in the buffer of counters, in bytes */ listBytes: { at: (CTL + M.list) * 4, size: (2 * (slots + extra) + LISTS * slots) * 4 },
    /** every kernel once with nothing to do, one submission for each: some browsers make the code for the graphics chip at the first use. Afterwards: reset() */
    *warm() { T.options({ until: 0, sweeps: [1, 0, 1, 0] }).reset(); for (const k of ['begin', 'settle', 'extend', 'plan', 'events', 'seen', 'unseen', 'aim', 'onward', 'shadows', 'mirrors']) { const e = device.createCommandEncoder({ label: 'first use' }), c = e.beginComputePass({ label: 'first use' }); c.setBindGroup(2, scene.pictures); go(c, k, 1); c.end(); device.queue.submit([e.finish()]); yield k; } },
    /** single passes by name, for measurements */
    only(enc, names, o) { const g = Object.fromEntries(T.steps()), c = enc.beginComputePass(o); c.setBindGroup(2, scene.pictures); for (const k of names) if (k in g) go(c, k, g[k]); c.end(); },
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
