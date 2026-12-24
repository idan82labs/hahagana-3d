// Picture of the film, tile by tile: every step is short and needs little memory. A tile comes out as bytes (wgsl/denoise.wgsl.js, compose) in a target of 2 x 2 points per pixel.
import { common } from './wgsl/common.wgsl.js'; import { scene } from './wgsl/scene.wgsl.js'; import { resolve, smooth, compose, REACH } from './wgsl/denoise.wgsl.js'; import { ARRAYS } from './pictures.js'; import { layoutOf, block } from './params.js';
const params = (() => { const s = scene({ arrays: ARRAYS }); return s.slice(s.indexOf('struct Params'), s.indexOf('const REGULARIZE')); })(), TILE = layoutOf(resolve.replace(' }', '\n}'), 'Tile'), STEPS = 5;
export const filmSources = () => ({ resolve: [common, params, resolve], smooth_: [common, params, smooth], compose: [common, params, compose] });
export async function compileFilm(device) {
  const p = {}; await Promise.all(Object.entries(filmSources()).map(async ([name, parts]) => { const module = device.createShaderModule({ label: name, code: parts.join('\n') }); p[name] = name === 'compose' ? await device.createRenderPipelineAsync({ label: name, layout: 'auto', vertex: { module, entryPoint: 'corner' }, fragment: { module, entryPoint: name, targets: [{ format: 'rgba8unorm' }] }, primitive: { topology: 'triangle-list' } }) : await device.createComputePipelineAsync({ label: name, layout: 'auto', compute: { module, entryPoint: name } }); })); return p;
}
/** uniform: buffer of the scene's parameters. size: edge of the tiles without border */
export function createFilm({ device, mem, pipes, tracer, uniform, size = 512 }) {
  const { width, height, buffers } = tracer, U = GPUBufferUsage, TU = GPUTextureUsage, w = Math.min(width, size + 2 * REACH), h = Math.min(height, size + 2 * REACH), own = [], keep = r => (own.push(r), r), tex = (label, format, bytes) => keep(mem.texture({ label, size: [w, h], format, usage: TU.TEXTURE_BINDING | TU.STORAGE_BINDING }, w * h * bytes)).createView();
  const light = [0, 1].map(i => ['d', 's'].map(k => tex(`light ${k}${i}`, 'rgba16float', 8))), guide = tex('guides', 'rgba32uint', 16), stride = Math.ceil(TILE.words * 4 / 256) * 256, at = keep(mem.buffer(stride * (STEPS + 2), U.UNIFORM | U.COPY_DST, 'tile')), B = block(TILE);
  const bind = (p, i, ...r) => device.createBindGroup({ layout: pipes[p].getBindGroupLayout(0), entries: [{ buffer: uniform }, { buffer: at, offset: i * stride, size: TILE.words * 4 }, ...r].map((resource, binding) => ({ binding, resource })) });
  const film = { buffer: buffers.film }, groups = [bind('resolve', 0, film, ...light[0], guide), ...Array.from({ length: STEPS }, (_, i) => bind('smooth_', i + 1, guide, ...light[i & 1], ...light[1 - (i & 1)]))], ends = [0, STEPS].map(n => bind('compose', STEPS + 1, film, ...light[n & 1]));
  const tiles = []; for (let y = 0; y < height; y += size) for (let x = 0; x < width; x += size) tiles.push([x, y, Math.min(size, width - x), Math.min(size, height - y)]);
  return { /** [x, y, width, height] each */ tiles, size,
    /** encodes tile i into `view` (at least 2 x 2 points per pixel). steps: 0 = as measured; strength: tolerated difference in standard deviations; edge: in pixel footprints; least: samples from which on a pixel is left alone */
    encode(enc, i, view, { steps = STEPS, strength = 4, edge = 2, least = 0 } = {}) {
      const [x, y, a, b] = tiles[i], x0 = Math.max(0, x - REACH), y0 = Math.max(0, y - REACH), x1 = Math.min(width, x + a + REACH), y1 = Math.min(height, y + b + REACH), all = [x1 - x0, y1 - y0], n = steps ? STEPS : 0; for (let k = 0; k < STEPS + 2; k++) { B.set({ origin: [x0, y0], size: all, inner: [a, b], border: [x - x0, y - y0], stride: 1 << Math.max(k - 1, 0), strength, edge, least }); device.queue.writeBuffer(at, k * stride, B.data); }
      const c = enc.beginComputePass(), run = (p, g) => { c.setPipeline(pipes[p]); c.setBindGroup(0, g); c.dispatchWorkgroups(Math.ceil(all[0] / 8), Math.ceil(all[1] / 8)); }; run('resolve', groups[0]); for (let k = 0; k < n; k++) run('smooth_', groups[k + 1]); c.end();
      const r = enc.beginRenderPass({ colorAttachments: [{ view, loadOp: 'clear', storeOp: 'store', clearValue: [0, 0, 0, 1] }] }); r.setPipeline(pipes.compose); r.setBindGroup(0, ends[n ? 1 : 0]); r.draw(3); r.end();
    },
    dispose() { own.forEach(r => mem.drop(r)); } };
}
/** bytes of a tile (rows of `stride` bytes) -> light into `to` (3 numbers per pixel of a picture `width` wide), for tests and pages without pictures between threads */
const half = v => { const s = v >> 15 ? -1 : 1, x = v >> 10 & 31, m = v & 1023; return x ? s * 2 ** (x - 25) * (1024 + m) : s * m * 2 ** -24; };
export function decode(u, stride, [x, y, w, h], to, width) { for (let j = 0; j < h; j++) for (let i = 0; i < w; i++) { const p = 2 * j * stride + i * 8, d = ((y + j) * width + x + i) * 3; to[d] = half(u[p] | u[p + 1] << 8); to[d + 1] = half(u[p + 2] | u[p + 4] << 8); to[d + 2] = half(u[p + 5] | u[p + 6] << 8); } }
