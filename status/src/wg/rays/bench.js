// Million rays per second of the kernels on this graphics card, for a real picture: the view that the page shows. Every variant of the walk traces the same rays; the hits are compared with those of the processor, so a variant that is fast and
// wrong is found out. The computer version records what a ray needs (record.js) and gives it to a device of its own; phones measure with what the page has on the card anyway. Shown over the page, returned as numbers. Here so that it can run
// on other machines: ctx.rt.bench()
import { TEXTURES } from './wgsl/frame.wgsl.js'; import { createFrame } from './light.js'; import { kernel, PLACE, traceKernel, shadeKernel } from './wgsl/passes.wgsl.js'; import { LEAVES, GROUND_WAY, walk } from './wgsl/trace.wgsl.js'; import { LIGHT, SURFACE } from './wgsl/shade.wgsl.js'; import { createPasses, dimension, layoutOf, look, nothing, samplers } from './index.js';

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
  const textures = texturesOf(device, P); textures.lampMap = textures.out; return { index, data, rays: buffer(device, data, S, 'rays'), uniform: buffer(device, new Uint8Array(f.data), GPUBufferUsage.UNIFORM, 'frame'), cells: buffer(device, P.bytes('cells'), S, 'cells'), attr: buffer(device, P.bytes('attr'), S, 'attr'), textures, samplers: samplers(device, num.G.uClipFar < .5) };
}
/** pipeline and bind group of a kernel; have: name -> buffer, texture or sampler */
export async function ready(device, k, have, label) {
  const layout = layoutOf(device, k, label), pipe = await pipeline(device, k.code, undefined, label, layout);
  const res = (n, kind) => { const r = have[n] || (kind.includes('texture_') && !kind.includes('storage') && nothing(device, kind)); if (!r) throw new Error(`${label}: nothing for ${n}`); return r instanceof GPUBuffer ? { buffer: r } : r instanceof GPUTexture ? r.createView({ dimension: dimension(kind) }) : r; };
  return { pipe, group: device.createBindGroup({ layout, entries: k.bindings.map((n, binding) => ({ binding, resource: res(n, k.kinds[binding]) })) }) };
}
export function run(device, list, before) { const e = device.createCommandEncoder(); before?.(e); for (const [k, x, y = 1] of list) { const p = e.beginComputePass(); p.setPipeline(k.pipe); p.setBindGroup(0, k.group); if (x instanceof GPUBuffer) p.dispatchWorkgroupsIndirect(x, 0); else p.dispatchWorkgroups(x, y); p.end(); } device.queue.submit([e.finish()]); }
export const SEEN = ['uniform', 'cells', 'attr', 'height', 'lin', 'rep', 'wide', 'cmp', ...TEXTURES.map(t => t[0])];
/** the main pass, played by primary rays through the same hierarchy: colour and `mirror`, with the weights that the shaders of phones have */
export const primary = (how = {}) => kernel([...SEEN, 'mirrorOut', 'image'], /* wgsl */`${LEAVES}${PLACE}${GROUND_WAY}${LIGHT}${SURFACE}${walk({ ...how, weights: true })}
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
  if (f.pane < f.t) { c *= paneTint(shopAt(F.cam.y)); } textureStore(mirror, p, m); textureStore(image, p, vec4f(min(c, vec3f(60000.0)), 1.0));
}`);
export const mul = (a, b) => { const o = new Array(16).fill(0); for (let c = 0; c < 4; c++) for (let r = 0; r < 4; r++) for (let k = 0; k < 4; k++) o[c * 4 + r] += a[k * 4 + r] * b[c * 4 + k]; return o; };
/** matrix world -> camera from a pose without scale */
export const inverse = m => [m[0], m[4], m[8], 0, m[1], m[5], m[9], 0, m[2], m[6], m[10], 0, -(m[0] * m[12] + m[1] * m[13] + m[2] * m[14]), -(m[4] * m[12] + m[5] * m[13] + m[6] * m[14]), -(m[8] * m[12] + m[9] * m[13] + m[10] * m[14]), 1];
/** Milliseconds of one call of `one`: the best of three rounds of at least `least` ms, by the clock of the wall (Safari has none for the card). js: what the page itself needed for it */
async function clock(device, one, { least = 250, until = Infinity, after } = {}) {
  let n = 1, best = Infinity, js = 0; const go = async n => { const t = performance.now(); for (let j = 0; j < n; j++) one(j); js = (performance.now() - t) / n; await device.queue.onSubmittedWorkDone(); return performance.now() - t; };
  await go(1); for (let r = 0; r < 3; r++) { let ms = await go(n); while (ms < least && n < 4096) { n = Math.ceil(n * Math.min(16, 1.3 * least / Math.max(ms, .5))); ms = await go(n); } best = Math.min(best, ms / n); if (performance.now() > until) break; } return { ms: +best.toFixed(3), js: +js.toFixed(3) };
}
/** options of a walk for this scene: with nodes of two cells (`wide` in src/rt) there is only one kind of them */
const fit = (S, how = {}) => (S.wide ? { ...how, half: 'cells' } : how);
/** `primary` at w x h, seen from `v` (look() in index.js): the texture that the main pass would have written into `mirror` */
async function front(device, { w, h, v, get, have, roots, how }) {
  const T = GPUTextureUsage, texture = format => device.createTexture({ size: [w, h], format, usage: T.TEXTURE_BINDING | T.STORAGE_BINDING | T.COPY_SRC }), mirror = texture('rg32uint'), color = texture('rgba16float'), f = createFrame(); f.fill(get); f.set('size', w, h, w, h); f.set('walk', ...roots, 4096, 1); for (const k of ['eye', 'eyeX', 'eyeY']) f.set(k, ...v[k]); f.set('far', 900);
  const block = buffer(device, new Uint8Array(f.data), GPUBufferUsage.UNIFORM); run(device, [[await ready(device, primary(how), { ...have, uniform: block, mirrorOut: mirror, mirror, image: color }, 'primary'), Math.ceil(w / 8), Math.ceil(h / 8)]]); const seen = painted(device, w, h, mirror); await device.queue.onSubmittedWorkDone(); for (const x of [color, block, mirror]) x.destroy(); return seen;
}
/** a picture as the main pass leaves it: drawn, so that the card may keep it packed. from: what it shows, otherwise nothing */
function painted(device, w, h, from) {
  const t = device.createTexture({ size: [w, h], format: 'rg32uint', usage: GPUTextureUsage.TEXTURE_BINDING | GPUTextureUsage.RENDER_ATTACHMENT | GPUTextureUsage.COPY_SRC }), e = device.createCommandEncoder(), p = e.beginRenderPass({ colorAttachments: [{ view: t.createView(), loadOp: 'clear', storeOp: 'store', clearValue: [0, 0, 0, 0] }] });
  if (from) { const module = device.createShaderModule({ code: '@group(0) @binding(0) var it: texture_2d<u32>;\n@vertex fn v(@builtin(vertex_index) i: u32) -> @builtin(position) vec4f { return vec4f(f32(i & 1u) * 4.0 - 1.0, f32(i >> 1u) * 4.0 - 1.0, 0.0, 1.0); }\n@fragment fn f(@builtin(position) at: vec4f) -> @location(0) vec4u { return textureLoad(it, vec2u(at.xy), 0); }' }), pipe = device.createRenderPipeline({ layout: 'auto', vertex: { module, entryPoint: 'v' }, fragment: { module, entryPoint: 'f', targets: [{ format: 'rg32uint' }] } }); p.setPipeline(pipe); p.setBindGroup(0, device.createBindGroup({ layout: pipe.getBindGroupLayout(0), entries: [{ binding: 0, resource: from.createView() }] })); p.draw(3); }
  p.end(); device.queue.submit([e.finish()]); return t;
}
/** how many tiles mirror, and how many of them something rough */
export async function tilesOf(device, passes) { const W = new Uint32Array(await read(device, passes.own.tiles)); let tiles = 0, rough = 0; for (let i = 0; i < passes.size.tiles; i++) { tiles += W[i] & 1; rough += W[i] >> 1 & 1; } return { tiles, rough }; }
/** What a frame of the passes (index.js) costs for a picture of w x h big pixels: all of them, only the first ones, while the camera moves, for a picture that mirrors nothing, with other settings; and single calls, in microseconds */
export async function frameCost(device, P, S, { w = 1206, h = 2142, level = 2, least = 250, until = Infinity, variants = VARIANTS } = {}) {
  if (w > h !== P.head.w > P.head.h) [w, h] = [h, w]; const U = GPUBufferUsage, empty = painted(device, w, h), num = P.head.num, uniform = P.get || uniformsOf(P), roots = [num.rt.uRtPar[2], num.rt.uRtPar[3]], angle = num.G.uPixelAngle * P.head.h / h, get = k => (k === 'uPixelAngle' ? angle : uniform(k));
  const have = { ...S.samplers, ...S.textures, cells: S.cells, nodes: S.nodes, attr: S.attr, reversed: num.G.uClipFar < .5 }, base = P.head.cam.world, camera = i => { const m = [...base]; for (let k = 0; k < 3; k++) m[12 + k] += base[k] * i; return { view: mul(P.head.cam.proj, inverse(m)), shift: [0, 0], at: m.slice(12, 15) }; }, here = camera(0), mirror = await front(device, { w, h, v: look(here), get, have, roots, how: fit(S) });
  const out = { size: `${w} x ${h}` }, o = { least, until }; let first = null;
  for (const [name, how, what = 'rmepl'] of variants) try { const asked = c => what.includes(c);
    if (performance.now() > until) break; if (how.how?.half && !S.nodes) continue; const faults = [], passes = createPasses(device, { ...how, how: fit(S, how.how), every: 1, report: (k, e) => faults.push(String(e?.message || e).slice(0, 300)) }); await passes.opened; const r = out[name] = {}; if (!passes.ready) { r.fault = faults.join(' '); continue; }
    const go = more => { const e = device.createCommandEncoder(); passes.trace(e, { w, h, level, camera: here, roots, have: { ...have, mirror }, get, ...more }); device.queue.submit([e.finish()]); };
    for (let i = 0; i < 16; i++) { go(); await passes.answered(); if (!i) r.rays = passes.stats.rays; } r['rays at rest'] = passes.stats.rays; if (!how.lists && !how.indirect) Object.assign(r, await tilesOf(device, passes)); // the average is full
    const I = new Uint16Array(await copied(device, passes.image)); if (first) { let d = 0, s = 0; for (let i = 0; i < I.length; i++) if (i % 4 < 3) { const a = halfOf(first[i]), b = halfOf(I[i]); d += Math.abs(a - b); s += a; } r.off = +(d / s).toFixed(5); } first ??= I;
    if (asked('r')) Object.assign(r, await clock(device, () => go(), o)); const moving = i => ({ camera: camera(i % 2 * .01) }); if (asked('m')) r.moves = (await clock(device, i => go(moving(i)), o)).ms; if (asked('e')) r.empty = (await clock(device, () => go({ have: { ...have, mirror: empty } }), o)).ms; if (asked('c')) r['moves, up to collect'] = (await clock(device, j => go({ ...moving(j), upto: 1 }), o)).ms;
    if (asked('p')) for (const [i, k] of ['collect', 'trace', 'shade', 'soft', 'coarse', 'blur'].entries()) r['moves, up to ' + k] = (await clock(device, j => go({ ...moving(j), upto: i + 1 }), o)).ms;
    for (const l of asked('l') ? [0, 3, 4] : asked('s') ? [0, 4] : []) { r[`level ${l} at rest`] = (await clock(device, () => go({ level: l }), o)).ms; r[`level ${l} moves`] = (await clock(device, i => go({ ...moving(i), level: l }), o)).ms; }
    if (r !== out[variants[0][0]]) { passes.dispose(); continue; } // single calls of a kernel that has nothing to do: no rays in args
    const M = 100, { pipe, group } = passes.part('shade', { ...have, mirror }), zero = device.createBuffer({ size: 16, usage: U.INDIRECT | U.COPY_DST | U.COPY_SRC }), to = device.createBuffer({ size: 16, usage: U.COPY_DST }); device.queue.writeBuffer(zero, 0, new Uint32Array([0, 1, 1, 0]));
    const calls = async (job, apart) => { const { ms, js } = await clock(device, () => { const e = device.createCommandEncoder(); let p = null; for (let i = 0; i < M; i++) { if (!p) { p = e.beginComputePass(); p.setPipeline(pipe); p.setBindGroup(0, group); } job(p, e); if (apart) { p.end(); p = null; if (apart > 1) e.copyBufferToBuffer(zero, 0, to, 0, 16); } } p?.end(); device.queue.submit([e.finish()]); }, o); return `${(ms / M * 1000).toFixed(1)} (page ${(js / M * 1000).toFixed(1)})`; };
    device.queue.writeBuffer(passes.own.args, 0, new Uint32Array(20)); out.calls = { 'one group of 64': await calls(p => p.dispatchWorkgroups(1)), 'indirect, none': await calls(p => p.dispatchWorkgroupsIndirect(zero, 0)), 'things bound again': await calls(p => { p.setBindGroup(0, group); p.dispatchWorkgroups(1); }), 'pass of its own': await calls(p => p.dispatchWorkgroups(1), 1), 'pass and copy': await calls(p => p.dispatchWorkgroups(1), 2) }; passes.dispose();
  } catch (e) { out[name] = { ...out[name], fault: String(e?.message || e).slice(0, 300) }; }
  for (const t of [mirror, empty]) t.destroy(); return out;
}
const halfOf = h => { const s = h & 0x8000 ? -1 : 1, e = h >> 10 & 31, m = h & 1023; return s * (e ? 2 ** (e - 15) * (1 + m / 1024) : m * 2 ** -24); };
/** the numbers of a texture with 8 bytes per pixel, rows filled up to 256 bytes */
async function copied(device, t) { const row = Math.ceil(t.width * 8 / 256) * 256, b = device.createBuffer({ size: row * t.height, usage: GPUBufferUsage.COPY_SRC | GPUBufferUsage.COPY_DST }), e = device.createCommandEncoder(); e.copyTextureToBuffer({ texture: t }, { buffer: b, bytesPerRow: row }, [t.width, t.height]); device.queue.submit([e.finish()]); const d = await read(device, b); b.destroy(); return d; }
/** ways to write the walk (wgsl/trace.wgsl.js). same: all rays of a group are its first one, so nobody waits for anybody and everything lies in the cache: what the steps alone cost */
const B = { bare: true }, L = { ...B, stack: 24 }, Q = { ...L, shared: 1, wg: 32 }, H = { half: 'nodes' }, all = { loop: 'all' }, flat = { loop: 'flat' }, both = { loop: 'both' }, WALKS = [['one step per turn', {}], ['all, stack of the group', { ...Q, ...all }], ['half floats, all, stack of the group', { ...Q, ...all, ...H }], ['flat, stack of the group', { ...Q, ...flat }], ['both, stack of the group', { ...Q, ...both }], ['half floats, flat, stack of the group', { ...Q, ...flat, ...H }], ['all', { ...L, ...all }], ['half floats, all', { ...L, ...all, ...H }],
  ['one ray per group', { ...L, ...all, same: 1 }], ['half floats, one ray per group', { ...L, ...all, ...H, same: 1 }], ['flat', { ...L, ...flat }], ['both', { ...L, ...both }], ['less to keep', B], ['if, stack of the group', Q], ['all, stack of the group, 16 high', { ...Q, ...all, stack: 16 }], ['all, stack of the group, 64', { ...Q, ...all, wg: 64 }], ['half floats, both', { ...L, ...both, ...H }]];
/** third: what is measured, r at rest, m while the camera moves, e with nothing to do, c the first pass alone, p up to every pass, l other levels, s fewer of them */
const VARIANTS = [['as in the page', {}], ['lists of tiles', { lists: true }, 'rmec'], ['with indirect calls', { indirect: true }, 'rmel'], ['walk: half floats', { how: H }, 'rml'], ['walk: stack of the group', { how: { shared: 1 }, groups: 32 }, 'rml'], ['walk: one step per turn', { how: { loop: 'if', bare: false, stack: 32 } }, 'rm'], ['32 bits everywhere', { small: false }, 'rm']];
/** The nodes once more with half floats (WIDE in wgsl/trace.wgsl.js), 64 bytes in the place of every cell of 32. C: the cells as words */
function halves(C, roots) {
  const out = new Uint32Array(C.length * 2), done = new Uint8Array(C.length / 8), todo = [...roots]; /** nearest half float below (or above) a whole number */ const half = (v, up) => { if (!v) return 0; const e = Math.floor(Math.log2(v)), s = 2 ** (e - 10); return (e + 15 << 10) + (up ? Math.ceil(v / s) : Math.floor(v / s)) - 1024; }, value = h => 2 ** ((h >> 10) - 15) * (1 + (h & 1023) / 1024);
  while (todo.length) {
    const r = todo.pop(), kind = r >>> 20 & 7, c = r & 0xfffff, o = 8 * c, q = 16 * c; if (kind === 6) todo.push(C[o + 6]); if (kind !== 7 || done[c]) continue; done[c] = 1; const kids = [0, 1, 2, 3].map(k => C[o + 6] >>> 8 * k & 255), base = C[o + 7] & 0xfffff, at = [];
    for (let a = 0; a < 3; a++) {
      const lo = C[o + 2 * a], hi = C[o + 2 * a + 1], org = lo >>> 24 | hi >>> 24 << 8, e = C[o + 7] >>> 20 + 4 * a & 15, h = half(org, false), from = h ? value(h) : 0; at.push(h);
      kids.forEach((k, i) => { const l = k ? half(org + ((lo >>> 6 * i & 63) << e) - from, false) : 0x7bff, u = k ? half(org + ((hi >>> 6 * i & 63) << e) - from, true) : 0xfbff; out[q + 4 * a + (i >> 1)] |= l << 16 * (i & 1); out[q + 4 * a + 2 + (i >> 1)] |= u << 16 * (i & 1); });
    }
    const part = i => (kids[i] & 31 | kids[i] >>> 5 << 20) << 5 * (i & 1); out[q + 12] = at[0] | at[1] << 16; out[q + 13] = at[2]; out[q + 14] = part(0) | part(1) | (base & 1023) << 10; out[q + 15] = part(2) | part(3) | base & 0xffc00; for (const k of kids) if (k >>> 5) todo.push((k >>> 5) << 20 | base + (k & 31));
  } return out;
}

/** all variants on one recorded picture. least: milliseconds that one measurement takes at least. single: walk and light alone, too. page: { adapter, device, S } of `live`, otherwise the recording goes to a device of its own */
export async function measure(P, { least = 250, seconds = 60, only = '', groups = 1024, frame = {}, page = null, single = true } = {}) {
  const until = performance.now() + seconds * 1000, adapter = page?.adapter || await navigator.gpu.requestAdapter({ powerPreference: 'high-performance' }), i = adapter.info || {}, device = page?.device || await gpu(['timestamp-query', 'shader-f16', 'float32-filterable']), S = page?.S || scene(device, P), N = S.index.length, make = (size, more = 0) => device.createBuffer({ size, usage: GPUBufferUsage.STORAGE | GPUBufferUsage.COPY_SRC | GPUBufferUsage.COPY_DST | more });
  const have = { ...S.samplers, ...S.textures, uniform: S.uniform, cells: S.cells, attr: S.attr, rays: S.rays, one: buffer(device, S.data.map((_, i) => S.data[i % 8 + (i >> 9 << 9)]), GPUBufferUsage.STORAGE, 'one ray'), hits: make(N * 16), result: make(N * 16), next: make(16) }, out = { card: [i.vendor, i.architecture, i.description || i.device].filter(Boolean).join(' '), rays: N, of: P.head.w * P.head.h, walks: {} };
  /** milliseconds of one dispatch: the best of three rounds */
  async function time(k, x) { let n = 1, best = Infinity; const go = async n => { const t = performance.now(); for (let j = 0; j < n; j++) run(device, [[k, x]], e => e.clearBuffer(have.next)); await device.queue.onSubmittedWorkDone(); return performance.now() - t; }; await go(1); for (let r = 0; r < 3; r++) { let ms = await go(n); while (ms < least && n < 4096) { n = Math.ceil(n * Math.min(16, 1.3 * least / Math.max(ms, .5))); ms = await go(n); } best = Math.min(best, ms / n); if (performance.now() > until) break; } return best; }
  const cpu = P.head.buf.cpu && P.f32('cpu'), num = P.head.num.rt.uRtPar; let first = null, best = Infinity; if (!S.wide && WALKS.some(([k, w]) => w.half && k.includes(only))) have.nodes = S.nodes = buffer(device, halves(new Uint32Array(S.words ? await S.words() : P.bytes('cells').slice().buffer), [num[2], num[3]]), GPUBufferUsage.STORAGE, 'nodes');
  if (cpu) { const steps = j => cpu[j * 7 + 3] + cpu[j * 7 + 4] + cpu[j * 7 + 5], mean = (n, f) => { let s = 0; for (let j = 0; j < n; j++) s += f(j); return +(s / n).toFixed(2); }; out.steps = { nodes: mean(N, j => cpu[j * 7 + 3]), pairs: mean(N, j => cpu[j * 7 + 4]), instances: mean(N, j => cpu[j * 7 + 5]), 'longest of 32': mean(N >> 5, g => { let m = 0; for (let k = 0; k < 32; k++) m = Math.max(m, steps(g * 32 + k)); return m; }), 'first of 64': mean(N >> 6, g => steps(g * 64)) }; }
  for (const [name, { same = 0, ...how }] of single ? WALKS : []) {
    if ((only && !name.includes(only)) || performance.now() > until || (S.wide && how.half)) continue; try {
      const wg = how.wg || 64, k = await ready(device, traceKernel({ source: 'list', ...fit(S, how) }), same ? { ...have, rays: have.one } : have, name), ms = await time(k, how.loop === 'persist' ? Math.min(groups, Math.ceil(N / wg)) : Math.ceil(N / wg)); let wrong = 0, near = 0;
      const U = new Uint32Array(await read(device, have.hits)), T = new Float32Array(U.buffer); for (let j = 0; j < N; j++) { const t = T[j * 4]; if (cpu) { const i = 7 * (same ? j & ~63 : j), c = cpu[i + 1] < 0 ? 900 : cpu[i]; if (U[j * 4 + 1] === 0xfffffffe ? t > c + .01 : U[j * 4 + 1] === 0xffffffff ? c < 899 : Math.abs(t - c) > .002 * (1 + .01 * c)) { wrong++; if (t < c) near++; } } }
      out.walks[name] = { ms: +ms.toFixed(3), mrays: +(N / ms / 1000).toFixed(1), other: wrong, nearer: near }; if (ms < best && !same) { best = ms; out.best = name; } first ??= name; } catch (e) { out.walks[name] = String(e?.message || e).slice(0, 300); }
  }
  if (single) try { run(device, [[await ready(device, traceKernel({ source: 'list', ...fit(S) }), have, 'trace'), Math.ceil(N / 64)]]); for (const wg of [64, 32]) { const ms = await time(await ready(device, shadeKernel({ source: 'list', wg }), have, 'shade'), Math.ceil(N / wg)); out[`light, groups of ${wg}`] = { ms: +ms.toFixed(3), mrays: +(N / ms / 1000).toFixed(1) }; }
    const H = new Uint32Array(await read(device, have.hits)), T = new Float32Array(H.buffer), L = new Float32Array(await read(device, have.result)); out['way lost between walk and light'] = 0; for (let j = 0; j < N; j++) if (H[j * 4 + 1] < 0xfffffffe && Math.abs(L[j * 4 + 3] - T[j * 4]) > .002 * (1 + T[j * 4])) out['way lost between walk and light']++; } catch (e) { out.light = String(e?.message || e).slice(0, 300); }
  try { if (frame) out.frame = await frameCost(device, P, S, { until: performance.now() + seconds * 1000, ...frame }); } catch (e) { out.frame = String(e?.stack || e).slice(0, 600); }
  const L = new Float32Array(await read(device, have.result)); if (page) for (const b of [have.hits, have.result, have.next, have.one, have.nodes, S.rays, S.uniform, S.cells, S.attr]) b?.destroy(); else device.destroy(); return { ...out, picture: { index: S.index, light: L } };
}
/** shows the mirror image over the page: rows run upwards */
export function show({ head: { w, h } }, { index, light }, text = '') {
  let s = 0, n = 0; for (let k = 0; k < index.length; k++) { const l = .2126 * light[k * 4] + .7152 * light[k * 4 + 1] + .0722 * light[k * 4 + 2]; if (l > 0 && l < 1e3) { s += Math.log(l); n++; } } const gain = .35 / Math.exp(s / Math.max(n, 1)), c = document.createElement('canvas'), x = c.getContext('2d'); c.width = w; c.height = h; const d = x.createImageData(w, h);
  for (let i = 3; i < d.data.length; i += 4) d.data[i] = 255; index.forEach((i, k) => { const o = ((h - 1 - (i / w | 0)) * w + i % w) * 4; for (let j = 0; j < 3; j++) { const v = light[k * 4 + j] * gain; d.data[o + j] = 255 * Math.min(1, 1.25 * v / (1 + v)) ** (1 / 2.2); } }); x.putImageData(d, 0, 0); c.style.cssText = 'position:fixed;inset:0;width:100%;height:100%;object-fit:contain;background:#000;z-index:99999';
  document.querySelector('#rays-bench')?.remove(); c.id = 'rays-bench'; x.fillStyle = '#fff'; x.font = '14px monospace'; text.split('\n').forEach((t, i) => x.fillText(t, 8, 18 + 17 * i)); document.body.append(c); return c;
}
/** The rays of a frame as `rayOf` of wgsl/passes.wgsl.js has them: { index: pixels that mirror, tile after tile, data: 8 numbers per ray }. M: the words of `mirror`, v: look() */
function raysOf(M, w, h, v, angle) {
  const index = [], out = [], F = new Float32Array(1), U = new Uint32Array(F.buffer), unit = a => { const l = Math.hypot(...a); return a.map(x => x / l); };
  for (let Y = 0; Y < h; Y += 8) for (let X = 0; X < w; X += 8) for (let k = 0; k < 64; k++) {
    const x = X + (k & 7), y = Y + (k >> 3), i = y * w + x, a = M[2 * i]; if (x >= w || y >= h || !a) continue; const b = M[2 * i + 1], nx = (x + .5) / w * 2 - 1, ny = (y + .5) / h * 2 - 1, u = v.eye.map((e, c) => e + v.eyeX[c] * nx + v.eyeY[c] * ny), l = Math.hypot(...u); U[0] = b & 0xffffff00;
    const p = (a & 8191) / 8191 * 2 - 1, q = (a >>> 13 & 8191) / 8191 * 2 - 1, z = 1 - Math.abs(p) - Math.abs(q), t = Math.max(-z, 0), d = unit([p + (p >= 0 ? -t : t), q + (q >= 0 ? -t : t), z]), n = unit(d.map((e, c) => e - u[c] / l)), up = .003 + .4 * angle * l * F[0], r = b >>> 3 & 31;
    index.push(i); out.push(...v.at.map((e, c) => e + u[c] * F[0] + n[c] * up), r ? .03 * 2 ** ((r - 1) / 6) : 0, ...d, (a >>> 26) / 63);
  } return { index, data: new Float32Array(out) };
}
/** Phones (WebGPU): the page itself instead of a recording: its device, textures and numbers, a copy of its cells (cars and people drive on), the view as it is shown, in w x h pixels (or h x w, as the window is) */
async function live(ctx, w, h) {
  const { wg } = ctx, { device, adapter } = wg; let o = wg.rays.now(); for (let i = 0; i < 40 && !o; i++) { await new Promise(ok => setTimeout(ok, 50)); o = wg.rays.now(); } /* before its first frame with rays the page brings one texture per call to the card */ const head = { name: 'page', w, h, buf: { cpu: true }, ...(await import('./record.js')).numbers(ctx) }; if (!o) throw new Error('no hierarchies on the card'); if (head.cam.aspect > 1 !== w > h) [head.w, head.h] = [w, h] = [h, w];
  const { have: { mirror: _, cells: C, attr: A, reversed, ...textures }, get, roots } = o, copy = device.createCommandEncoder(), [cells, attr] = [C, A].map(b => { const to = device.createBuffer({ size: b.size, usage: GPUBufferUsage.STORAGE | GPUBufferUsage.COPY_DST | GPUBufferUsage.COPY_SRC }); copy.copyBufferToBuffer(b, 0, to, 0, b.size); return to; }); device.queue.submit([copy.finish()]); const m = head.cam.world, p = head.cam.proj = [...head.cam.proj], S = samplers(device, reversed); p[0] = p[5] * h / w; p[8] = p[9] = 0; const v = look({ view: mul(p, inverse(m)), at: m.slice(12, 15) }), angle = head.num.G.uPixelAngle = 2 / (p[5] * h);
  const { wide } = wg.rays, mirror = await front(device, { w, h, v, get: k => (k === 'uPixelAngle' ? angle : get(k)), have: { ...S, ...textures, cells, attr }, roots, how: fit({ wide }) }), M = new Uint32Array(await copied(device, mirror)), row = Math.ceil(w * 8 / 256) * 64, tight = new Uint32Array(w * h * 2); for (let y = 0; y < h; y++) tight.set(M.subarray(y * row, y * row + w * 2), y * w * 2); mirror.destroy();
  const { index, data } = raysOf(tight, w, h, v, angle), list = new Float32Array(index.length * 7), f = createFrame(); for (let k = 0; k < index.length; k++) { list.set(data.subarray(k * 8, k * 8 + 3), k * 7); list.set(data.subarray(k * 8 + 4, k * 8 + 7), k * 7 + 3); list[k * 7 + 6] = 900; }
  const cpu = ctx.rt.engine.S.trace_many(list, false); f.fill(get); f.set('walk', ...roots, 4096, 0); f.set('size', 2 * w, 2 * h, w, h);
  return { P: { head, get, f32: () => cpu }, page: { adapter, device, S: { wide, index, data, rays: buffer(device, data, GPUBufferUsage.STORAGE, 'rays'), uniform: buffer(device, new Uint8Array(f.data), GPUBufferUsage.UNIFORM, 'frame'), cells, attr, textures, samplers: S, words: () => read(device, cells) } } };
}
/** for the page (ctx) as it stands: takes the view, measures while nothing else is drawn, shows the picture. In the page of the computer version with ?rt=1&q=medium, or in that of phones with WebGPU */
export default async function bench(ctx, { w = 603, h = 1071, ...how } = {}) {
  const t0 = performance.now(), { pipeline: L } = ctx, draw = L.render; let P, page = null; const { update } = ctx.rt; ctx.rt.update = () => {}; if (ctx.wg) { L.hold = true; await ctx.wg.device.queue.onSubmittedWorkDone(); }
  try {
    if (ctx.wg) ({ P, page } = await live(ctx, w, h)); else { const { record, openPack } = await import('./record.js'); P = openPack(await record(ctx, { w, h, reference: false, ...how })); L.render = () => {}; }
    const t1 = performance.now(), { picture, ...r } = await measure(P, { ...how, page }); r.recorded = Math.round(t1 - t0); r.measured = Math.round(performance.now() - t1); show(P, picture, [`${P.head.name}  ${r.card}`, `${r.rays} rays of ${r.of} pixels`, ...Object.entries(r.walks).map(([k, v]) => `${k}: ${v.mrays ?? v} M rays/s, ${v.other} wrong`)].join('\n')); return r;
  } finally { ctx.rt.update = update; if (ctx.wg) L.hold = false; else L.render = draw; }
}
