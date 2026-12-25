// Million rays per second of the kernels on this graphics card, for a real picture: the view that the page shows. bench(ctx) records what a ray needs (record.js), gives it to a device of its own and lets every variant of the walk
// trace the same rays; the hits are compared with those of the processor, so a variant that is fast and wrong is found out. Shown over the page, returned as numbers. Here so that it can run on other machines: ctx.rt.bench()
import { FRAME, PLACES } from './wgsl/frame.wgsl.js'; import { createFrame } from './light.js'; import { collectKernel, traceKernel, shadeKernel } from './wgsl/passes.wgsl.js';

const FORMAT = { f16: ['rgba16float', 8], u8: ['rgba8unorm', 4], r32: ['r32float', 4], f32: ['rgba32float', 16] };
/** textures of a pack on the card: { name: GPUTexture } */
export function texturesOf(device, pack) {
  const out = {}; for (const [k, t] of Object.entries(pack.head.tex)) {
    if (!t) continue; const depth = k === 'shadow', [format, size] = depth ? ['depth32float', 4] : t.curve ? ['rgba8unorm-srgb', 4] : FORMAT[t.as], [w, h, d] = t.size, tex = out[k] = device.createTexture({ label: k, size: [w, h, t.kind === 'cube' ? 6 : d], mipLevelCount: t.mips.length, dimension: t.kind === '3d' ? '3d' : '2d', format, usage: GPUTextureUsage.TEXTURE_BINDING | GPUTextureUsage.COPY_DST | (depth ? GPUTextureUsage.RENDER_ATTACHMENT : 0) });
    if (depth) { depthFrom(device, tex, pack, t); continue; }
    t.mips.forEach(([o, l, W, H, D], i) => device.queue.writeTexture({ texture: tex, mipLevel: i }, pack.bytes([o, l]), { bytesPerRow: W * size, rowsPerImage: H }, [W, H, t.kind === 'cube' ? 6 : D]));
  } return out;
}
/** depth textures cannot be written to: drawn, one layer after the other */
function depthFrom(device, tex, pack, t) {
  const [[o, l, W, H, D]] = t.mips, src = device.createTexture({ size: [W, H, D], format: 'r32float', usage: GPUTextureUsage.TEXTURE_BINDING | GPUTextureUsage.COPY_DST }); device.queue.writeTexture({ texture: src }, pack.bytes([o, l]), { bytesPerRow: W * 4, rowsPerImage: H }, [W, H, D]);
  const module = device.createShaderModule({ code: `@group(0) @binding(0) var t: texture_2d<f32>; @vertex fn v(@builtin(vertex_index) i: u32) -> @builtin(position) vec4f { return vec4f(select(-1.0, 3.0, i == 1u), select(-1.0, 3.0, i == 2u), 0.0, 1.0); } @fragment fn f(@builtin(position) p: vec4f) -> @builtin(frag_depth) f32 { return textureLoad(t, vec2i(p.xy), 0).r; }` });
  const pipe = device.createRenderPipeline({ layout: 'auto', vertex: { module }, fragment: { module, targets: [] }, depthStencil: { format: 'depth32float', depthWriteEnabled: true, depthCompare: 'always' } }), e = device.createCommandEncoder();
  for (let z = 0; z < D; z++) { const p = e.beginRenderPass({ colorAttachments: [], depthStencilAttachment: { view: tex.createView({ dimension: '2d', baseArrayLayer: z, arrayLayerCount: 1 }), depthLoadOp: 'clear', depthStoreOp: 'store', depthClearValue: 0 } }); p.setPipeline(pipe); p.setBindGroup(0, device.createBindGroup({ layout: pipe.getBindGroupLayout(0), entries: [{ binding: 0, resource: src.createView({ dimension: '2d', baseArrayLayer: z, arrayLayerCount: 1 }) }] })); p.draw(3); p.end(); }
  device.queue.submit([e.finish()]);
}

export async function gpu(want = []) { const a = await navigator.gpu.requestAdapter({ powerPreference: 'high-performance' }), f = want.filter(k => a.features.has(k)), device = await a.requestDevice({ requiredFeatures: f, requiredLimits: { maxStorageBufferBindingSize: a.limits.maxStorageBufferBindingSize, maxBufferSize: a.limits.maxBufferSize } }); device.addEventListener('uncapturederror', e => console.log('WEBGPU', e.error.message.slice(0, 1500))); return device; }
export function buffer(device, data, usage, label) { const b = device.createBuffer({ label, size: Math.max(16, data.byteLength + 3 & ~3), usage: usage | GPUBufferUsage.COPY_DST }); device.queue.writeBuffer(b, 0, data.buffer, data.byteOffset, data.byteLength); return b; }
export async function read(device, buf, size = buf.size) { const r = device.createBuffer({ size, usage: GPUBufferUsage.MAP_READ | GPUBufferUsage.COPY_DST }), e = device.createCommandEncoder(); e.copyBufferToBuffer(buf, 0, r, 0, size); device.queue.submit([e.finish()]); await r.mapAsync(GPUMapMode.READ); const d = r.getMappedRange().slice(0); r.destroy(); return d; }
export async function pipeline(device, code, constants, label) { const module = device.createShaderModule({ code, label }), info = await module.getCompilationInfo(); for (const m of info.messages) if (m.type === 'error') throw new Error(`${label}: ${m.lineNum}:${m.linePos} ${m.message}\n${code.split('\n').slice(Math.max(0, m.lineNum - 2), m.lineNum + 1).join('\n')}`); return device.createComputePipelineAsync({ layout: 'auto', label, compute: { module, constants } }); }
const vector = v => (Array.isArray(v) && typeof v[0] === 'number' && v.length < 5 ? { getComponent: k => v[k], isVector2: v.length === 2, isVector3: v.length === 3, isVector4: v.length === 4, x: v[0], y: v[1], z: v[2], w: v[3] } : v);
/** the uniforms of a pack in the shape the renderer has them */
export const uniformsOf = pack => name => { for (const g of ['G', 'rt', 'mat']) if (name in pack.head.num[g]) { const v = pack.head.num[g][name]; return Array.isArray(v) && Array.isArray(v[0]) && v[0].length < 5 ? v.map(vector) : name === 'uShadowMat' ? v.map(e => ({ elements: e })) : vector(v); } return undefined; };
/** frame block, buffers, textures of a recorded picture; list: rays of the picture as { index, data: Float32Array of 8 per ray } */
export function scene(device, P, { cap = 4096 } = {}) {
  const S = GPUBufferUsage.STORAGE, f = createFrame(), { num, w, h } = P.head, ro = P.f32('ro'), rd = P.f32('rd'), index = []; f.fill(uniformsOf(P)); for (let i = 0; i < w * h; i++) if (rd[i * 4 + 3] > 0) index.push(i);
  const data = new Float32Array(index.length * 8); index.forEach((i, k) => { data.set(ro.subarray(i * 4, i * 4 + 4), k * 8); data.set(rd.subarray(i * 4, i * 4 + 4), k * 8 + 4); }); f.set('walk', num.rt.uRtPar[2], num.rt.uRtPar[3], cap, 0); f.set('size', 2 * w, 2 * h, w, h);
  const reversed = num.G.uClipFar < .5, samplers = { lin: device.createSampler({ minFilter: 'linear', magFilter: 'linear', mipmapFilter: 'linear' }), rep: device.createSampler({ minFilter: 'linear', magFilter: 'linear', mipmapFilter: 'linear', addressModeU: 'repeat', addressModeV: 'repeat' }), wide: device.createSampler({ minFilter: 'linear', magFilter: 'linear', mipmapFilter: 'linear', maxAnisotropy: 8 }), cmp: device.createSampler({ minFilter: 'linear', magFilter: 'linear', compare: reversed ? 'greater-equal' : 'less-equal' }) };
  const textures = texturesOf(device, P); textures.lampMap = textures.out; textures.skyline ??= device.createTexture({ label: 'no far view', size: [1, 1], format: 'rgba8unorm', usage: GPUTextureUsage.TEXTURE_BINDING }); return { frame: f, index, data, rays: buffer(device, data, S, 'rays'), uniform: buffer(device, new Uint8Array(f.data), GPUBufferUsage.UNIFORM, 'frame'), cells: buffer(device, P.bytes('cells'), S, 'cells'), attr: buffer(device, P.bytes('attr'), S, 'attr'), textures, samplers };
}
const layered = new Set(['lut', 'shadow', 'ground', 'lm', 'albedo']), solid = new Set(['aerial', 'vol']), viewOf = (name, t) => t.createView({ dimension: name === 'env' ? 'cube' : solid.has(name) ? '3d' : layered.has(name) ? '2d-array' : '2d' });
/** pipeline and bind group of a kernel; have: name -> buffer, texture or sampler */
export async function ready(device, k, have, label) {
  const pipe = await pipeline(device, k.code, undefined, label), used = new Set([...k.code.matchAll(/@binding\((\d+)\) var(?:<[^>]*>)? (\w+)/g)].filter(m => k.code.split(new RegExp(`\\b${m[2]}\\b`)).length > 2).map(m => +m[1])); // `auto` layouts only know what the code uses
  const res = n => { const r = have[n]; if (!r) throw new Error(`${label}: nothing for ${n}`); return r instanceof GPUBuffer ? { buffer: r } : r instanceof GPUTexture ? viewOf(n, r) : r; };
  return { pipe, group: device.createBindGroup({ layout: pipe.getBindGroupLayout(0), entries: k.bindings.map((n, binding) => ({ n, binding })).filter(e => used.has(e.binding)).map(({ n, binding }) => ({ binding, resource: res(n) })) }) };
}
export function run(device, list, before) { const e = device.createCommandEncoder(); before?.(e); for (const [k, x, y = 1] of list) { const p = e.beginComputePass(); p.setPipeline(k.pipe); p.setBindGroup(0, k.group); if (x instanceof GPUBuffer) p.dispatchWorkgroupsIndirect(x, 0); else p.dispatchWorkgroups(x, y); p.end(); } device.queue.submit([e.finish()]); }
const WALKS = [['one step per turn', {}], ['groups of 32', { wg: 32 }], ['node and triangles', { loop: 'both' }], ['node and triangles, 32', { loop: 'both', wg: 32 }], ['only the nearest sorted', { sort: false }], ['stack 24', { stack: 24 }], ['stack of the group, 32', { shared: 1, wg: 32 }], ['counter', { loop: 'persist' }], ['counter, 32', { loop: 'persist', wg: 32 }], ['counter, node and triangles', { loop: 'persist', turn: 'both' }], ['counter, nearest sorted', { loop: 'persist', sort: false }], ['as it was', { loop: 'while' }]];

/** all variants on one recorded picture. least: milliseconds that one measurement takes at least */
export async function measure(P, { least = 250, seconds = 60, only = '', groups = 1024 } = {}) {
  const until = performance.now() + seconds * 1000, adapter = await navigator.gpu.requestAdapter({ powerPreference: 'high-performance' }), i = adapter.info || {}, device = await gpu(['timestamp-query', 'shader-f16', 'float32-filterable']), S = scene(device, P), N = S.index.length, make = (size, more = 0) => device.createBuffer({ size, usage: GPUBufferUsage.STORAGE | GPUBufferUsage.COPY_SRC | GPUBufferUsage.COPY_DST | more });
  const have = { ...S.samplers, ...S.textures, uniform: S.uniform, cells: S.cells, attr: S.attr, rays: S.rays, hits: make(N * 16), result: make(N * 16), next: make(16) }, out = { card: [i.vendor, i.architecture, i.description || i.device].filter(Boolean).join(' '), rays: N, of: P.head.w * P.head.h, walks: {} };
  /** milliseconds of one dispatch: the best of three rounds */
  async function time(k, x) { let n = 1, best = Infinity; const go = async n => { const t = performance.now(); for (let j = 0; j < n; j++) run(device, [[k, x]], e => e.clearBuffer(have.next)); await device.queue.onSubmittedWorkDone(); return performance.now() - t; }; await go(1); for (let r = 0; r < 3; r++) { let ms = await go(n); while (ms < least && n < 4096) { n = Math.ceil(n * Math.min(16, 1.3 * least / Math.max(ms, .5))); ms = await go(n); } best = Math.min(best, ms / n); if (performance.now() > until) break; } return best; }
  const cpu = P.head.buf.cpu && P.f32('cpu'); let first = null, best = Infinity;
  for (const [name, how] of WALKS) {
    if ((only && !name.includes(only)) || performance.now() > until) continue; try {
      const wg = how.wg || 64, k = await ready(device, traceKernel({ source: 'list', ...how }), have, name), ms = await time(k, how.loop === 'persist' ? Math.min(groups, Math.ceil(N / wg)) : Math.ceil(N / wg)); let wrong = 0, near = 0;
      const U = new Uint32Array(await read(device, have.hits)), T = new Float32Array(U.buffer); for (let j = 0; j < N; j++) { const t = T[j * 4]; if (cpu) { const c = cpu[j * 7 + 1] < 0 ? 900 : cpu[j * 7]; if (U[j * 4 + 1] === 0xfffffffe ? t > c + .01 : U[j * 4 + 1] === 0xffffffff ? c < 899 : Math.abs(t - c) > .002 * (1 + .01 * c)) { wrong++; if (t < c) near++; } } }
      out.walks[name] = { ms: +ms.toFixed(3), mrays: +(N / ms / 1000).toFixed(1), other: wrong, nearer: near }; if (ms < best) { best = ms; out.best = name; } first ??= name; } catch (e) { out.walks[name] = String(e?.message || e).slice(0, 300); }
  }
  try { run(device, [[await ready(device, traceKernel({ source: 'list' }), have, 'trace'), Math.ceil(N / 64)]]); for (const wg of [64, 32]) { const ms = await time(await ready(device, shadeKernel({ source: 'list', wg }), have, 'shade'), Math.ceil(N / wg)); out[`light, groups of ${wg}`] = { ms: +ms.toFixed(3), mrays: +(N / ms / 1000).toFixed(1) }; } } catch (e) { out.light = String(e?.message || e).slice(0, 300); }
  const L = new Float32Array(await read(device, have.result)); device.destroy(); return { ...out, picture: { index: S.index, light: L } };
}
/** shows the mirror image over the page: rows run upwards */
export function show({ head: { w, h } }, { index, light }, text = '') {
  let s = 0, n = 0; for (let k = 0; k < index.length; k++) { const l = .2126 * light[k * 4] + .7152 * light[k * 4 + 1] + .0722 * light[k * 4 + 2]; if (l > 0 && l < 1e3) { s += Math.log(l); n++; } } const gain = .35 / Math.exp(s / Math.max(n, 1)), c = document.createElement('canvas'), x = c.getContext('2d'); c.width = w; c.height = h; const d = x.createImageData(w, h);
  for (let i = 3; i < d.data.length; i += 4) d.data[i] = 255; index.forEach((i, k) => { const o = ((h - 1 - (i / w | 0)) * w + i % w) * 4; for (let j = 0; j < 3; j++) { const v = light[k * 4 + j] * gain; d.data[o + j] = 255 * Math.min(1, 1.25 * v / (1 + v)) ** (1 / 2.2); } }); x.putImageData(d, 0, 0); c.style.cssText = 'position:fixed;inset:0;width:100%;height:100%;object-fit:contain;background:#000;z-index:99999';
  document.querySelector('#rays-bench')?.remove(); c.id = 'rays-bench'; x.fillStyle = '#fff'; x.font = '14px monospace'; text.split('\n').forEach((t, i) => x.fillText(t, 8, 18 + 17 * i)); document.body.append(c); return c;
}
/** for the page (ctx) as it stands: records the view, measures while nothing else is drawn, shows the picture. In the page of the computer version with ?rt=1&q=medium */
export default async function bench(ctx, { w = 603, h = 1071, ...how } = {}) {
  const { record, openPack } = await import('./record.js'), t0 = performance.now(), P = openPack(await record(ctx, { w, h, reference: false, ...how })), t1 = performance.now(), draw = ctx.pipeline.render; ctx.pipeline.render = () => {};
  try { const { picture, ...r } = await measure(P, how); r.recorded = Math.round(t1 - t0); r.measured = Math.round(performance.now() - t1); show(P, picture, [`${P.head.name}  ${r.card}`, `${r.rays} rays of ${r.of} pixels`, ...Object.entries(r.walks).map(([k, v]) => `${k}: ${v.mrays ?? v} M rays/s, ${v.other} wrong`)].join('\n')); return r; } finally { ctx.pipeline.render = draw; }
}
