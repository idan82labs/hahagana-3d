// Passes over a pool of paths (wgsl/path.wgsl.js) and the sums they leave behind. One round = every path goes one surface further.
import { common } from './wgsl/common.wgsl.js'; import { scene } from './wgsl/scene.wgsl.js'; import { trace } from './wgsl/trace.wgsl.js'; import { glass } from './wgsl/glass.wgsl.js'; import { bsdf } from './wgsl/bsdf.wgsl.js'; import { light } from './wgsl/light.wgsl.js'; import { surface } from './wgsl/surface.wgsl.js'; import { app } from './wgsl/app.wgsl.js'; import { state, kernels, begin, plan, extend, shadows, mirrors, PATH, FILM } from './wgsl/path.wgsl.js'; import { cache, settle, CELL } from './wgsl/cache.wgsl.js';
import { ARRAYS } from './pictures.js'; import { sceneLayout } from './scene.js';
export const CTL = 16; // words in front of the locks
const geometry = surface.slice(0, surface.indexOf('/// one point of a texture set'));
/** source text of every pass; stack: entries of the traversal stack */
export function sources({ stack = 32 } = {}) { const S = scene({ arrays: ARRAYS }), t = o => trace({ stack, ...o }); return { begin: [common, S, state, begin], settle: [common, S, state, cache, settle], shade: [common, S, state, cache, glass, bsdf, light, surface, app, kernels], extend: [common, S, state, glass, t({ shadow: false }), extend], shadows: [common, S, state, glass, t({ closest: false }), shadows], mirrors: [common, S, state, glass, t({ shadow: false }), geometry, mirrors] }; }
/** compiled once per device: { layouts, pipes } */
export async function compile(device, o) {
  const C = GPUShaderStage.COMPUTE, layouts = [sceneLayout(device), device.createBindGroupLayout({ label: 'state', entries: [0, 1, 2, 3].map(binding => ({ binding, visibility: C, buffer: { type: 'storage' } })) })], layout = device.createPipelineLayout({ bindGroupLayouts: layouts }), pipes = {};
  const small = device.createBindGroupLayout({ label: 'plan', entries: ['read-only-storage', 'storage'].map((type, binding) => ({ binding, visibility: C, buffer: { type } })) }); layouts.push(small);
  pipes.plan = await device.createComputePipelineAsync({ label: 'plan', layout: device.createPipelineLayout({ bindGroupLayouts: [small] }), compute: { module: device.createShaderModule({ label: 'plan', code: plan }), entryPoint: 'plan' } });
  await Promise.all(Object.entries(sources(o)).map(async ([name, parts]) => { const module = device.createShaderModule({ label: name, code: parts.join('\n') }); pipes[name] = await device.createComputePipelineAsync({ label: name, layout, compute: { module, entryPoint: name } }); })); return { layouts, pipes };
}
/** counters, locks and the memory of light: outlives the views. cells: number of patches (0 = none), locks: both powers of two */
export function createMemory({ device, mem, cells = 0, locks = 1 << 20 }) {
  const U = GPUBufferUsage, buffer = mem.buffer((CTL + locks + cells * CELL) * 4, U.STORAGE | U.COPY_DST | U.COPY_SRC, 'control'), M = { buffer, cells, locks, /** rounds since the light was last forgotten */ age: 0,
    clear(enc) { if (cells) enc.clearBuffer(buffer, (CTL + locks) * 4); M.age = 0; }, dispose() { mem.drop(buffer); } }; return M;
}
export function createTracer({ device, mem, kernels: { layouts, pipes }, scene, width, height, slots = 65536, extra = slots >> 1, timestamps = false, memory = null }) {
  const U = GPUBufferUsage, pixels = width * height, P = scene.params; slots = Math.ceil(slots / 64) * 64; extra = Math.ceil(extra / 64) * 64;
  const own = { path: mem.buffer(slots * PATH * 16, U.STORAGE | U.COPY_DST | U.COPY_SRC, 'paths'), queue: mem.buffer((slots + 2 * extra) * 48 + (slots + extra) * 32, U.STORAGE | U.COPY_DST | U.COPY_SRC, 'light samples'), groups: mem.buffer(32, U.STORAGE | U.INDIRECT, 'number of light samples'), film: mem.buffer(pixels * FILM * 16, U.STORAGE | U.COPY_DST | U.COPY_SRC, 'film') }, M = memory || createMemory({ device, mem, locks: 2 ** Math.ceil(Math.log2(pixels)) }), all = { ...own, ctl: M.buffer };
  const group = device.createBindGroup({ label: 'state', layout: layouts[1], entries: [own.path, M.buffer, own.queue, own.film].map((buffer, binding) => ({ binding, resource: { buffer } })) });
  const counts = device.createBindGroup({ label: 'plan', layout: layouts[2], entries: [M.buffer, own.groups].map((buffer, binding) => ({ binding, resource: { buffer } })) });
  /** one pass of the round: name, number of groups or place of the arguments in `groups` */
  const go = (c, k, g) => { c.setBindGroup(0, k === 'plan' ? counts : scene.group); c.setBindGroup(1, group); c.setPipeline(pipes[k]); if (g < 0) c.dispatchWorkgroupsIndirect(own.groups, ~g); else c.dispatchWorkgroups(g); };
  P.set({ width, height, slots, extra, tiles: Math.ceil(width / 8), bounces: 8, roulette: 1, splits: 3, full_nee: 1, flags: 1 | 2, log2_spp: 10, seed: 1, spp: 1024, limit: 0, tries: 1, gain: 1, locks: M.locks, at_cells: M.locks, cell_mask: Math.max(M.cells - 1, 0), learn: 0, keep: 1024, least: 4, chain: 5, after: 1 });
  const stamps = timestamps ? device.createQuerySet({ type: 'timestamp', count: 2 }) : null, clock = stamps && mem.buffer(16, U.QUERY_RESOLVE | U.COPY_SRC, 'clock'), ring = [];
  const T = { width, height, slots, extra, buffers: all, memory: M,
    /** three.js camera: matrixWorld, projectionMatrix (a shifted lens is part of it) */
    view(world, proj, { aperture = 0, focus = 10 } = {}) { const c = i => [world[i * 4], world[i * 4 + 1], world[i * 4 + 2]], n = v => { const l = Math.hypot(...v); return v.map(x => x / l); }, ty = 1 / proj[5], tx = ty * width / height; P.set({ cam_pos: c(3), cam_x: n(c(0)).map(v => v * tx), cam_y: n(c(1)).map(v => v * ty), cam_z: n(c(2)).map(v => -v), shift: [proj[8], proj[9]], aperture, focus: Math.max(focus, .01), cone: 2 * ty / height }); return T; },
    options(o) { P.set(o); return T; },
    /** forgets everything: next round starts sample 0 */
    reset() { scene.flush(); const e = device.createCommandEncoder(); e.clearBuffer(own.path, 4 * slots * 16, slots * 16); e.clearBuffer(M.buffer, 4, CTL * 4 - 4); e.clearBuffer(own.film); device.queue.submit([e.finish()]); return T; },
    /** all samples below spp are finished: more of them start there (paths without work have counted on meanwhile) */
    resume(spp) { device.queue.writeBuffer(M.buffer, 4, new Uint32Array([0, spp])); return T; },
    /** the light has changed, or the view is in another place: everything learned is forgotten. unit: brightness that counts as 1 / 65536 of the brightest sample */
    forget({ mid, size = .08, unit }) { const e = device.createCommandEncoder(); M.clear(e); device.queue.submit([e.finish()]); P.set({ cell_mid: mid, cell_size: size, unit }); return T; },
    steps() { const groups = Math.ceil(slots / 64); return [['begin', 1], ['shade', groups], ['plan', 1], ...(P.get('sun_on') && P.get('mirrors') && (P.get('flags') & 2) ? [['mirrors', ~0]] : []), ['shadows', ~16], ['extend', groups]]; },
    /** n rounds on the card, answered when they are done: { ms, wall: milliseconds, next, base, extra, done: counters of the pool } */
    async slice(n) {
      const b = ring.pop() || mem.buffer(48, U.MAP_READ | U.COPY_DST, 'counters'), e = device.createCommandEncoder(); T.encode(e, n, null, stamps ? { timestampWrites: { querySet: stamps, beginningOfPassWriteIndex: 0, endOfPassWriteIndex: 1 } } : undefined); if (stamps) { e.resolveQuerySet(stamps, 0, 2, clock, 0); e.copyBufferToBuffer(clock, 0, b, 32, 16); } e.copyBufferToBuffer(M.buffer, 0, b, 0, 32);
      const t0 = performance.now(); device.queue.submit([e.finish()]); await b.mapAsync(GPUMapMode.READ); const wall = performance.now() - t0, a = b.getMappedRange(), u = new Uint32Array(a, 0, 8), q = stamps ? new BigUint64Array(a, 32, 2) : null, r = { ms: q && q[1] > q[0] ? Number(q[1] - q[0]) / 1e6 : wall, wall, next: u[1], base: u[2], extra: u[3], done: u[4], learned: u[5], lost: u[6] }; b.unmap(); ring.push(b); return r;
    },
    /** n rounds; marks: set of time stamps, two for every pass */
    encode(enc, n = 1, marks = null, pass = undefined) {
      const steps = T.steps();
      if (!marks) { const c = enc.beginComputePass(pass); for (let i = 0; i < n; i++, M.age++) { if (M.cells && !(M.age & 3)) go(c, 'settle', M.cells / 64); for (const [k, g] of steps) go(c, k, g); } c.end(); return; }
      for (let i = 0; i < n; i++) for (const [j, [k, g]] of steps.entries()) { const c = enc.beginComputePass({ timestampWrites: { querySet: marks, beginningOfPassWriteIndex: 2 * (i * steps.length + j), endOfPassWriteIndex: 2 * (i * steps.length + j) + 1 } }); go(c, k, g); c.end(); }
    },
    /** single passes by name, for measurements */
    only(enc, names, o) { const g = Object.fromEntries(T.steps()), c = enc.beginComputePass(o); for (const k of names) go(c, k, g[k]); c.end(); },
    async read(what, offset = 0, size = undefined) { const src = all[what], n = size ?? src.size - offset, b = device.createBuffer({ size: n, usage: U.MAP_READ | U.COPY_DST }), e = device.createCommandEncoder(); e.copyBufferToBuffer(src, offset, b, 0, n); device.queue.submit([e.finish()]); await b.mapAsync(GPUMapMode.READ); const a = b.getMappedRange().slice(0); b.destroy(); return a; },
    /** n rounds with a time stamp around every pass -> { pass: milliseconds per round } */
    async profile(n = 8) {
      const steps = T.steps(), count = 2 * n * steps.length, set = device.createQuerySet({ type: 'timestamp', count }), b = device.createBuffer({ size: count * 8, usage: U.QUERY_RESOLVE | U.COPY_SRC }), r = device.createBuffer({ size: count * 8, usage: U.MAP_READ | U.COPY_DST }), e = device.createCommandEncoder(); T.encode(e, n, set); e.resolveQuerySet(set, 0, count, b, 0); e.copyBufferToBuffer(b, 0, r, 0, count * 8); device.queue.submit([e.finish()]);
      await r.mapAsync(GPUMapMode.READ); const t = new BigUint64Array(r.getMappedRange().slice(0)), o = {}; for (let i = 0; i < n; i++) steps.forEach(([k], j) => { const q = 2 * (i * steps.length + j); o[k] = (o[k] || 0) + Number(t[q + 1] - t[q]) / 1e6 / n; }); set.destroy(); b.destroy(); r.destroy(); return o;
    },
    async progress() { const u = new Uint32Array(await T.read('ctl', 0, CTL * 4)); return { rounds: u[0], next: u[1], base: u[2], extra: u[3], done: u[4], learned: u[5], lost: u[6], samples: u[7], walls: u[8] }; },
    dispose() { if (!memory) M.dispose(); Object.values(own).concat(clock || [], ring).forEach(b => mem.drop(b)); stamps?.destroy(); } };
  return T;
}
