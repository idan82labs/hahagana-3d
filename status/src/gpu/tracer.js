// Passes over a pool of paths (wgsl/path.wgsl.js) and the sums they leave behind. One round = every path goes one surface further.
import { common } from './wgsl/common.wgsl.js'; import { scene } from './wgsl/scene.wgsl.js'; import { trace } from './wgsl/trace.wgsl.js'; import { glass } from './wgsl/glass.wgsl.js'; import { bsdf } from './wgsl/bsdf.wgsl.js'; import { light } from './wgsl/light.wgsl.js'; import { surface } from './wgsl/surface.wgsl.js'; import { state, kernels, begin, extend, shadows, mirrors } from './wgsl/path.wgsl.js';
import { ARRAYS } from './pictures.js'; import { sceneLayout } from './scene.js';
export const PATH = 17, FILM = 7, CTL = 8; // vec4 per path, vec4 per pixel, words in front of the locks
const geometry = surface.slice(0, surface.indexOf('/// one point of a texture set'));
/** source text of every pass; stack: entries of the traversal stack */
export function sources({ stack = 32 } = {}) { const S = scene({ arrays: ARRAYS }), t = o => trace({ stack, ...o }); return { begin: [common, S, state, begin], shade: [common, S, state, glass, bsdf, light, surface, kernels], extend: [common, S, state, glass, t({ shadow: false }), extend], shadows: [common, S, state, glass, t({ closest: false }), shadows], mirrors: [common, S, state, glass, t({ shadow: false }), geometry, mirrors] }; }
/** compiled once per device: { layouts, pipes } */
export async function compile(device, o) {
  const C = GPUShaderStage.COMPUTE, layouts = [sceneLayout(device), device.createBindGroupLayout({ label: 'state', entries: [0, 1, 2, 3].map(binding => ({ binding, visibility: C, buffer: { type: 'storage' } })) })], layout = device.createPipelineLayout({ bindGroupLayouts: layouts }), pipes = {};
  await Promise.all(Object.entries(sources(o)).map(async ([name, parts]) => { const module = device.createShaderModule({ label: name, code: parts.join('\n') }); pipes[name] = await device.createComputePipelineAsync({ label: name, layout, compute: { module, entryPoint: name } }); })); return { layouts, pipes };
}
export function createTracer({ device, mem, kernels: { layouts, pipes }, scene, width, height, slots = 65536, extra = slots >> 1 }) {
  const U = GPUBufferUsage, pixels = width * height, P = scene.params; slots = Math.ceil(slots / 64) * 64; extra = Math.ceil(extra / 64) * 64;
  const own = { path: mem.buffer(slots * PATH * 16, U.STORAGE | U.COPY_DST, 'paths'), ctl: mem.buffer(CTL * 4 + pixels * 4, U.STORAGE | U.COPY_DST | U.COPY_SRC, 'control'), queue: mem.buffer((slots + 2 * extra) * 48, U.STORAGE | U.COPY_DST, 'light samples'), film: mem.buffer(pixels * FILM * 16, U.STORAGE | U.COPY_DST | U.COPY_SRC, 'film') };
  const group = device.createBindGroup({ label: 'state', layout: layouts[1], entries: [own.path, own.ctl, own.queue, own.film].map((buffer, binding) => ({ binding, resource: { buffer } })) });
  P.set({ width, height, slots, extra, tiles: Math.ceil(width / 8), bounces: 8, roulette: 1, splits: 3, full_nee: 1, flags: 1 | 2, log2_spp: 10, seed: 1, spp: 1024, limit: 0 });
  const T = { width, height, slots, extra, buffers: own,
    /** three.js camera: matrixWorld, projectionMatrix (a shifted lens is part of it) */
    view(world, proj, { aperture = 0, focus = 10 } = {}) { const c = i => [world[i * 4], world[i * 4 + 1], world[i * 4 + 2]], n = v => { const l = Math.hypot(...v); return v.map(x => x / l); }, ty = 1 / proj[5], tx = ty * width / height; P.set({ cam_pos: c(3), cam_x: n(c(0)).map(v => v * tx), cam_y: n(c(1)).map(v => v * ty), cam_z: n(c(2)).map(v => -v), shift: [proj[8], proj[9]], aperture, focus: Math.max(focus, .01), cone: 2 * ty / height }); return T; },
    options(o) { P.set(o); return T; },
    /** forgets everything: next round starts sample 0 */
    reset() { scene.flush(); const e = device.createCommandEncoder(); e.clearBuffer(own.path, 4 * slots * 16, slots * 16); e.clearBuffer(own.ctl); e.clearBuffer(own.film); device.queue.submit([e.finish()]); return T; },
    /** n rounds; marks: optional { set, at(i) } of timestamps around every pass */
    encode(enc, n = 1, marks = null) {
      const groups = Math.ceil(slots / 64), all = Math.ceil((slots + extra) / 64), steps = [['begin', 1], ['shade', groups], ...(P.get('sun_on') && P.get('mirrors') && (P.get('flags') & 2) ? [['mirrors', all]] : []), ['shadows', all], ['extend', groups]];
      if (!marks) { const c = enc.beginComputePass(); c.setBindGroup(0, scene.group); c.setBindGroup(1, group); for (let i = 0; i < n; i++) for (const [k, g] of steps) { c.setPipeline(pipes[k]); c.dispatchWorkgroups(g); } c.end(); return steps; }
      for (let i = 0; i < n; i++) for (const [j, [k, g]] of steps.entries()) { const c = enc.beginComputePass({ timestampWrites: { querySet: marks, beginningOfPassWriteIndex: 2 * (i * steps.length + j), endOfPassWriteIndex: 2 * (i * steps.length + j) + 1 } }); c.setBindGroup(0, scene.group); c.setBindGroup(1, group); c.setPipeline(pipes[k]); c.dispatchWorkgroups(g); c.end(); } return steps;
    },
    async read(what, offset = 0, size = undefined) { const src = own[what], n = size ?? src.size - offset, b = device.createBuffer({ size: n, usage: U.MAP_READ | U.COPY_DST }), e = device.createCommandEncoder(); e.copyBufferToBuffer(src, offset, b, 0, n); device.queue.submit([e.finish()]); await b.mapAsync(GPUMapMode.READ); const a = b.getMappedRange().slice(0); b.destroy(); return a; },
    async progress() { const u = new Uint32Array(await T.read('ctl', 0, CTL * 4)); return { rounds: u[0], next: u[1], base: u[2], extra: u[3], done: u[4] }; },
    dispose() { Object.values(own).forEach(b => mem.drop(b)); } };
  return T;
}
