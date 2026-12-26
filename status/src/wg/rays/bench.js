// Million rays per second of the kernels on this graphics card, for a real picture: the view that the page shows. bench(ctx) records what a ray needs (record.js), gives it to a device of its own and lets every variant of the walk
// trace the same rays; the hits are compared with those of the processor, so a variant that is fast and wrong is found out. Shown over the page, returned as numbers. Here so that it can run on other machines: ctx.rt.bench()
import { TEXTURES } from './wgsl/frame.wgsl.js'; import { createFrame } from './light.js'; import { kernel, PLACE, traceKernel, shadeKernel } from './wgsl/passes.wgsl.js'; import { LEAVES, GROUND_WAY, walk } from './wgsl/trace.wgsl.js'; import { LIGHT, SURFACE } from './wgsl/shade.wgsl.js'; import { createPasses, layoutOf, look } from './index.js';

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
export async function pipeline(device, code, constants, label, layout) { const module = device.createShaderModule({ code, label }), info = await module.getCompilationInfo(); for (const m of info.messages) if (m.type === 'error') throw new Error(`${label}: ${m.lineNum}:${m.linePos} ${m.message}\n${code.split('\n').slice(Math.max(0, m.lineNum - 2), m.lineNum + 1).join('\n')}`); return device.createComputePipelineAsync({ layout: layout ? device.createPipelineLayout({ bindGroupLayouts: [layout] }) : 'auto', label, compute: { module, constants } }); }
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
  const layout = layoutOf(device, k, label), pipe = await pipeline(device, k.code, undefined, label, layout);
  const res = n => { const r = have[n]; if (!r) throw new Error(`${label}: nothing for ${n}`); return r instanceof GPUBuffer ? { buffer: r } : r instanceof GPUTexture ? viewOf(n, r) : r; };
  return { pipe, group: device.createBindGroup({ layout, entries: k.bindings.map((n, binding) => ({ binding, resource: res(n) })) }) };
}
export function run(device, list, before) { const e = device.createCommandEncoder(); before?.(e); for (const [k, x, y = 1] of list) { const p = e.beginComputePass(); p.setPipeline(k.pipe); p.setBindGroup(0, k.group); if (x instanceof GPUBuffer) p.dispatchWorkgroupsIndirect(x, 0); else p.dispatchWorkgroups(x, y); p.end(); } device.queue.submit([e.finish()]); }
export const SEEN = ['uniform', 'cells', 'attr', 'height', 'lin', 'rep', 'wide', 'cmp', ...TEXTURES.map(t => t[0])];
/** the main pass, played by primary rays through the same hierarchy: colour and `mirror`, with the weights that the shaders of phones have */
export const primary = () => kernel([...SEEN, 'mirrorOut', 'image'], /* wgsl */`${LEAVES}${PLACE}${GROUND_WAY}${LIGHT}${SURFACE}${walk({})}
fn pack_(d: vec3f, w: f32, z: f32, rough: f32, kind: u32) -> vec4u { var o = d.xy / (abs(d.x) + abs(d.y) + abs(d.z)); if (d.z < 0.0) { o = (1.0 - abs(o.yx)) * select(vec2f(-1.0), vec2f(1.0), o >= vec2f(0.0)); } let q = vec2u(round((o * 0.5 + 0.5) * 8191.0)); let r = select(u32(clamp(6.0 * log2(max(rough, 1e-3) / 0.03) + 1.5, 1.0, 31.0)), 0u, rough < 0.028);
  return vec4u(q.x | (q.y << 13u) | (u32(round(sqrt(w) * 63.0)) << 26u), (bitcast<u32>(z) & 0xffffff00u) | (r << 3u) | kind, 0u, 0u); }
@compute @workgroup_size(8, 8) fn main(@builtin(global_invocation_id) id: vec3u) {
  let p = id.xy; if (any(p >= F.size.xy)) { return; } let u = eye(placeOf(p)); let l = length(u); let rd = u / l; let g = groundWay(F.cam, rd, 900.0); var f = walk(F.cam, rd, select(900.0, g, g >= 0.0), 0.0); if (f.prim == NONE && g >= 0.0) { f.prim = GROUND; } var m = vec4u(0u); var c: vec3f;
  if (f.prim == NONE) { c = miss(rd, false); } else {
    let h = surface(f, F.cam, rd); c = shade(h, F.cam, rd);
    if (h.mat >= 0) { let A = cells[2 * h.mat]; let a = unpack2x16float(A.y); let metal = unpack2x16float(A.z).x; let nv = clamp(-dot(h.n, rd), 0.02, 1.0); let p5_ = pow(1.0 - nv, 5.0); let coat = f32(A.w >> 24u) / 255.0; let alb = dot(vec3f(unpack2x16float(A.x), a.x), vec3f(0.2126, 0.7152, 0.0722)); var k = 0.0; var r = a.y; var kind = select(1u, 4u, metal > 0.5);
      if ((A.w & 32u) != 0u) { k = 0.25 + 0.75 * p5_; r = 0.0; kind = 2u; } else if (coat > 0.02) { k = coat * (0.04 + 0.96 * p5_); r = min(r, 0.1); } else { k = (metal * alb + (1.0 - metal) * 0.08 * f32((A.w >> 16u) & 255u) / 255.0) * (1.0 - p5_) + p5_ * (1.0 - r); }
      k *= 1.0 - smoothstep(0.32, 0.42, r); if (k >= 0.02) { m = pack_(normalize(reflect(rd, h.n)), k, f.t / l, r, kind); } }
  }
  if (f.pane < f.t) { c *= paneTint(F.cam.y); } textureStore(mirror, p, m); textureStore(image, p, vec4f(min(c, vec3f(60000.0)), 1.0));
}`);
export const mul = (a, b) => { const o = new Array(16).fill(0); for (let c = 0; c < 4; c++) for (let r = 0; r < 4; r++) for (let k = 0; k < 4; k++) o[c * 4 + r] += a[k * 4 + r] * b[c * 4 + k]; return o; };
/** matrix world -> camera from a pose without scale */
export const inverse = m => [m[0], m[4], m[8], 0, m[1], m[5], m[9], 0, m[2], m[6], m[10], 0, -(m[0] * m[12] + m[1] * m[13] + m[2] * m[14]), -(m[4] * m[12] + m[5] * m[13] + m[6] * m[14]), -(m[8] * m[12] + m[9] * m[13] + m[10] * m[14]), 1];
/** Milliseconds of one call of `one`: the best of three rounds of at least `least` ms, by the clock of the wall (Safari has none for the card). js: what the page itself needed for it */
async function clock(device, one, { least = 250, until = Infinity, after } = {}) {
  let n = 1, best = Infinity, js = 0; const go = async n => { const t = performance.now(); for (let j = 0; j < n; j++) one(j); js = (performance.now() - t) / n; await device.queue.onSubmittedWorkDone(); return performance.now() - t; };
  await go(1); for (let r = 0; r < 3; r++) { let ms = await go(n); while (ms < least && n < 4096) { n = Math.ceil(n * Math.min(16, 1.3 * least / Math.max(ms, .5))); ms = await go(n); } best = Math.min(best, ms / n); if (performance.now() > until) break; } return { ms: +best.toFixed(3), js: +js.toFixed(3) };
}
/** What a frame of the passes (index.js) costs for a picture of w x h big pixels: all of them, only the first ones, while the camera moves, for a picture that mirrors nothing, with other settings; and single calls, in microseconds */
export async function frameCost(device, P, S, { w = 1206, h = 2142, level = 2, least = 250, until = Infinity, variants = VARIANTS } = {}) {
  const T = GPUTextureUsage, U = GPUBufferUsage, texture = (format, more = 0) => device.createTexture({ size: [w, h], format, usage: T.TEXTURE_BINDING | more }), mirror = texture('rg32uint', T.STORAGE_BINDING), color = texture('rgba16float', T.STORAGE_BINDING), nothing = texture('rg32uint'), num = P.head.num, uniform = uniformsOf(P), roots = [num.rt.uRtPar[2], num.rt.uRtPar[3]], angle = num.G.uPixelAngle * P.head.h / h, get = k => (k === 'uPixelAngle' ? angle : uniform(k));
  const have = { ...S.samplers, ...S.textures, cells: S.cells, attr: S.attr, reversed: num.G.uClipFar < .5 }, base = P.head.cam.world, camera = i => { const m = [...base]; for (let k = 0; k < 3; k++) m[12 + k] += base[k] * i; return { view: mul(P.head.cam.proj, inverse(m)), shift: [0, 0], at: m.slice(12, 15) }; }, here = camera(0), v = look(here), f = createFrame(), block = device.createBuffer({ size: f.data.byteLength, usage: U.UNIFORM | U.COPY_DST });
  f.fill(get); f.set('size', w, h, w, h); f.set('walk', ...roots, 4096, 1); for (const k of ['eye', 'eyeX', 'eyeY']) f.set(k, ...v[k]); f.set('far', 900); device.queue.writeBuffer(block, 0, f.data); run(device, [[await ready(device, primary(), { ...have, uniform: block, mirrorOut: mirror, mirror, image: color }, 'primary'), Math.ceil(w / 8), Math.ceil(h / 8)]]); await device.queue.onSubmittedWorkDone();
  const out = { size: `${w} x ${h}` }, o = { least, until }; let first = null;
  for (const [name, how, only] of variants) {
    if (performance.now() > until) break; const faults = [], passes = createPasses(device, { ...how, every: 1, report: (k, e) => faults.push(String(e?.message || e).slice(0, 300)) }); await passes.opened; const r = out[name] = {}; if (!passes.ready) { r.fault = faults.join(' '); continue; }
    const go = more => { const e = device.createCommandEncoder(); passes.trace(e, { w, h, level, camera: here, roots, have: { ...have, mirror }, get, ...more }); device.queue.submit([e.finish()]); };
    for (let i = 0; i < 16; i++) { go(); await passes.answered(); if (!i) r.rays = passes.stats.rays; } r['rays at rest'] = passes.stats.rays; r.tiles = passes.stats.tiles; r.rough = passes.stats.rough; // the average is full
    const I = new Uint16Array(await copied(device, passes.image)); if (first) { let d = 0, s = 0; for (let i = 0; i < I.length; i++) if (i % 4 < 3) { const a = halfOf(first[i]), b = halfOf(I[i]); d += Math.abs(a - b); s += a; } r.off = +(d / s).toFixed(5); } first ??= I;
    Object.assign(r, await clock(device, () => go(), o)); if (only) { passes.dispose(); continue; } const moving = i => ({ camera: camera(i % 2 * .01) }); r.moves = (await clock(device, i => go(moving(i)), o)).ms; r.empty = (await clock(device, () => go({ have: { ...have, mirror: nothing } }), o)).ms;
    for (const [i, k] of ['collect', 'trace', 'shade', 'soft', 'coarse', 'blur'].entries()) r['moves, up to ' + k] = (await clock(device, j => go({ ...moving(j), upto: i + 1 }), o)).ms;
    for (const l of [0, 3, 4]) { r[`level ${l} at rest`] = (await clock(device, () => go({ level: l }), o)).ms; r[`level ${l} moves`] = (await clock(device, i => go({ ...moving(i), level: l }), o)).ms; }
    // single calls of a kernel that has nothing to do: no rays in args
    const M = 100, { pipe, group } = passes.part('shade', { ...have, mirror }), zero = device.createBuffer({ size: 16, usage: U.INDIRECT | U.COPY_DST | U.COPY_SRC }), to = device.createBuffer({ size: 16, usage: U.COPY_DST }); device.queue.writeBuffer(zero, 0, new Uint32Array([0, 1, 1, 0]));
    const calls = async (job, apart) => { const { ms, js } = await clock(device, () => { const e = device.createCommandEncoder(); let p = null; for (let i = 0; i < M; i++) { if (!p) { p = e.beginComputePass(); p.setPipeline(pipe); p.setBindGroup(0, group); } job(p, e); if (apart) { p.end(); p = null; if (apart > 1) e.copyBufferToBuffer(zero, 0, to, 0, 16); } } p?.end(); device.queue.submit([e.finish()]); }, o); return `${(ms / M * 1000).toFixed(1)} (page ${(js / M * 1000).toFixed(1)})`; };
    device.queue.writeBuffer(passes.own.args, 0, new Uint32Array(20)); out.calls = { 'one group of 64': await calls(p => p.dispatchWorkgroups(1)), 'indirect, none': await calls(p => p.dispatchWorkgroupsIndirect(zero, 0)), 'things bound again': await calls(p => { p.setBindGroup(0, group); p.dispatchWorkgroups(1); }), 'pass of its own': await calls(p => p.dispatchWorkgroups(1), 1), 'pass and copy': await calls(p => p.dispatchWorkgroups(1), 2) }; passes.dispose();
  }
  for (const t of [mirror, color, nothing]) t.destroy(); return out;
}
const VARIANTS = [['as in the page', {}], ['32 bits everywhere', { small: false }, 1]];
const halfOf = h => { const s = h & 0x8000 ? -1 : 1, e = h >> 10 & 31, m = h & 1023; return s * (e ? 2 ** (e - 15) * (1 + m / 1024) : m * 2 ** -24); };
/** the numbers of a texture with 8 bytes per pixel, rows filled up to 256 bytes */
async function copied(device, t) { const row = Math.ceil(t.width * 8 / 256) * 256, b = device.createBuffer({ size: row * t.height, usage: GPUBufferUsage.COPY_SRC | GPUBufferUsage.COPY_DST }), e = device.createCommandEncoder(); e.copyTextureToBuffer({ texture: t }, { buffer: b, bytesPerRow: row }, [t.width, t.height]); device.queue.submit([e.finish()]); const d = await read(device, b); b.destroy(); return d; }
const WALKS = [['one step per turn', {}], ['two steps', { turns: 2 }], ['four steps', { turns: 4 }], ['no loop in the loop', { loop: 'flat' }], ['less to keep', { bare: true }], ['fixed world first', { fixed: true }], ['less to keep, fixed first', { bare: true, fixed: true }], ['groups of 32', { wg: 32, bare: true }], ['only the nearest sorted', { sort: false, bare: true }], ['node and triangles', { loop: 'both', bare: true }], ['counter', { loop: 'persist', bare: true }], ['counter, 32', { loop: 'persist', wg: 32, bare: true }], ['counter, fixed first', { loop: 'persist', bare: true, fixed: true }], ['stack of the group, 32', { shared: 1, wg: 32, bare: true }], ['stack 24', { stack: 24, bare: true }]];

/** all variants on one recorded picture. least: milliseconds that one measurement takes at least */
export async function measure(P, { least = 250, seconds = 60, only = '', groups = 1024, frame = {} } = {}) {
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
  try { run(device, [[await ready(device, traceKernel({ source: 'list' }), have, 'trace'), Math.ceil(N / 64)]]); for (const wg of [64, 32]) { const ms = await time(await ready(device, shadeKernel({ source: 'list', wg }), have, 'shade'), Math.ceil(N / wg)); out[`light, groups of ${wg}`] = { ms: +ms.toFixed(3), mrays: +(N / ms / 1000).toFixed(1) }; }
    const H = new Uint32Array(await read(device, have.hits)), T = new Float32Array(H.buffer), L = new Float32Array(await read(device, have.result)); out['way lost between walk and light'] = 0; for (let j = 0; j < N; j++) if (H[j * 4 + 1] < 0xfffffffe && Math.abs(L[j * 4 + 3] - T[j * 4]) > .002 * (1 + T[j * 4])) out['way lost between walk and light']++; } catch (e) { out.light = String(e?.message || e).slice(0, 300); }
  try { if (frame) out.frame = await frameCost(device, P, S, { until: performance.now() + seconds * 1000, ...frame }); } catch (e) { out.frame = String(e?.stack || e).slice(0, 600); }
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
