// Live rays of the WebGPU frame (../README.md): mirror images of everything that the main pass has marked in `mirror`, traced in the hierarchies of src/rt, lit by the light that the renderer has stored anyway.
//   createRays(ctx)      for the page: { image, trace({ mirror, w, h }), level, levels, stats, dispose() }
//   createPasses(device) the passes alone; whoever calls hands over all buffers, textures and numbers (tests: test/frames.js)
import { PLACES, TEXTURES } from './wgsl/frame.wgsl.js'; import { createFrame } from './light.js'; import { argsStart, blurKernel, collectKernel, ROW, settleKernel, shadeKernel, softKernel, traceKernel } from './wgsl/passes.wgsl.js';

/** scale: big pixels per small one and side; share of the small pixels that get a ray in a frame: 0 all, 1 half, 2 a quarter; cost against level 2. Level 3 has as many rays as level 2 and four times as many small pixels to put them into: sharper wherever the eye has time to look. Memory in bytes per big pixel: 8 up to level 2, 29 above */
export const LEVELS = [{ scale: 2, share: 2, cost: .4 }, { scale: 2, share: 1, cost: .6 }, { scale: 2, share: 0, cost: 1 }, { scale: 1, share: 2, cost: 1.6 }, { scale: 1, share: 1, cost: 2.4 }];
/** what the governor takes away when a frame gets too dear: one more halving of the rays, how far they go (m), cells per ray */
const SHED = [[0, 900, 160], [0, 400, 96], [1, 400, 96], [1, 200, 72], [2, 200, 72], [2, 90, 56]];
const START = 80;
/** The walk of the page (options in wgsl/trace.wgsl.js): in Chrome on an M1 its parts took a quarter less time than one step per turn with everything at hand. Not the stack of the group, which Chrome likes: WebKit has it cleared by one ray while the others wait */
export const WALK = { loop: 'all', bare: true, stack: 24 };

/** entries of a layout from the declarations of a kernel */
export function layoutOf(device, k, label) {
  const entries = k.kinds.map((text, binding) => {
    const e = { binding, visibility: GPUShaderStage.COMPUTE }, name = k.bindings[binding];
    if (text.startsWith('<uniform>')) e.buffer = { type: 'uniform' }; else if (text.startsWith('<storage, read>')) e.buffer = { type: 'read-only-storage' }; else if (text.startsWith('<storage')) e.buffer = { type: 'storage' };
    else if (text.includes('sampler_comparison')) e.sampler = { type: 'comparison' }; else if (text.includes('sampler')) e.sampler = { type: name === 'near' ? 'non-filtering' : 'filtering' }; else if (text.includes('storage_2d')) e.storageTexture = { access: 'write-only', format: /storage_2d<(\w+)/.exec(text)[1], viewDimension: '2d' };
    else e.texture = { viewDimension: dimension(text), sampleType: text.includes('depth') ? 'depth' : text.includes('<u32>') ? 'uint' : new RegExp(`texture(Sample\\w*|Gather)\\((\\d, *)?${name},`).test(k.code) ? 'float' : 'unfilterable-float' }; return e; });
  return device.createBindGroupLayout({ label, entries });
}
export const dimension = text => (text.includes('cube') ? 'cube' : text.includes('3d') ? '3d' : text.includes('array') ? '2d-array' : '2d');
/** stands in for a texture that the renderer does not have (yet): black */
export function nothing(device, kind) { const d = dimension(kind), depth = kind.includes('depth'); return device.createTexture({ label: 'rays nothing', size: [1, 1, d === 'cube' ? 6 : 1], dimension: d === '3d' ? '3d' : '2d', format: depth ? 'depth32float' : 'rgba8unorm', usage: GPUTextureUsage.TEXTURE_BINDING | (depth ? GPUTextureUsage.RENDER_ATTACHMENT : 0) }); }
const linear = { minFilter: 'linear', magFilter: 'linear', mipmapFilter: 'linear' };
/** samplers by the names that the kernels have for them; cmp: only with `reversed` (are the shadow maps?) */
export const samplers = (device, reversed) => ({ lin: device.createSampler(linear), near: device.createSampler({}), rep: device.createSampler({ ...linear, addressModeU: 'repeat', addressModeV: 'repeat' }), wide: device.createSampler({ ...linear, maxAnisotropy: 8 }), ...(reversed === undefined ? {} : { cmp: device.createSampler({ minFilter: 'linear', magFilter: 'linear', compare: reversed ? 'greater-equal' : 'less-equal' }) }) });

/** what the passes have to know about a camera: { view: matrix world -> picture as the main pass has it (16 numbers), shift: [x, y] of its grid in units of the picture (-1 ... 1), at: place } -> ways through the picture 1 m along the axis of view, rows of the matrix; `still`, `free`: without the shift */
export function look({ view: e, shift = [0, 0], at }) {
  const w = [e[3], e[7], e[11]], x = [e[0], e[4], e[8]], y = [e[1], e[5], e[9]], cross = (a, b) => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]], yw = cross(y, w), d = 1 / (x[0] * yw[0] + x[1] * yw[1] + x[2] * yw[2]), by = v => v.map(q => q * d);
  const eye = by(cross(x, y)), eyeX = by(yw), eyeY = by(cross(w, x)), still = Array.from(e); for (let i = 0; i < 4; i++) { still[4 * i] -= shift[0] * e[4 * i + 3]; still[4 * i + 1] -= shift[1] * e[4 * i + 3]; }
  return { eye, eyeX, eyeY, rowX: [still[0], still[4], still[8]], rowY: [still[1], still[5], still[9]], rowW: w, still, free: eye.map((v, i) => v + eyeX[i] * shift[0] + eyeY[i] * shift[1]), at: [...at] };
}

/** how: other options of the walk than WALK, groups: rays per group. small: half floats for the filters. stamps: the device has timestamp-query. split: every pass is measured alone (tests). every: frames between two answers of the card (times, numbers): a copy between the passes costs more than one of our short kernels, and a look at the answer makes the page of Safari wait for its graphics process, so without a clock there are none. fetched: when to look (src/wg/index.js).
 *  One pass, one group of things per kernel, nothing else between begin and end: Safari checks every group and every indirect call again in each frame. indirect: the numbers of groups come from the card (ROW in passes.wgsl.js tells why not). lists: of the tiles that mirror (TILE there). texts: kernels that stand in for ours (test/mac.js compares versions). when: is asked before every kernel and says by a promise when it may be compiled; they are made one after the other then */
export function createPasses(device, { stamps = false, split = false, how = {}, groups = 64, indirect = false, lists = indirect, small = device.features.has('shader-f16'), every = split ? 1 : stamps ? 4 : Infinity, fetched = async f => f(), when = null, texts = null, report = (k, e) => console.error(k, e) } = {}) {
  const f = createFrame(), stats = { ms: 0, rays: 0, bytes: 0, parts: null }, S = GPUBufferUsage.STORAGE, C = GPUBufferUsage.COPY_DST, own = {}, made = {}, views = new WeakMap(), held = new Map(); let ready = false, lost = false, size = null, begin = null, turn = 0, at = 0, last = null, dead = false;
  const kernels = { collect: collectKernel({ wg: groups, lists }), trace: traceKernel({ wg: groups, ...WALK, ...how }), shade: shadeKernel({ wg: groups }), soft: softKernel({ small, lists }), coarse: softKernel({ coarse: true, small, lists }), blur: blurKernel({ small, lists }), settle: settleKernel({ small, lists }), ...texts };
  const trash = []; /** the main pass of this frame may have read the old one, and its commands are not sent yet: it goes with the next call of trace() */ const keep = (name, thing, bytes) => { if (own[name]?.destroy) trash.push(own[name]); own[name] = thing; held.set(name, bytes); let b = 0; for (const v of held.values()) b += v; stats.bytes = b; return thing; }, buffer = (name, bytes, usage) => keep(name, device.createBuffer({ label: 'rays ' + name, size: bytes, usage }), bytes);
  buffer('uniform', PLACES.bytes, GPUBufferUsage.UNIFORM | C); buffer('args', START, S | GPUBufferUsage.INDIRECT | C | GPUBufferUsage.COPY_SRC);
  Object.assign(own, samplers(device)); const compare = {};
  let asked = null; const names = Object.keys(kernels), N = split ? names.length * 2 : 2, set = stamps ? device.createQuerySet({ type: 'timestamp', count: N }) : null; if (set) buffer('times', N * 8, GPUBufferUsage.QUERY_RESOLVE | GPUBufferUsage.COPY_SRC); const answers = Array.from({ length: every < Infinity ? 3 : 0 }, () => ({ buffer: device.createBuffer({ size: N * 8 + START, usage: GPUBufferUsage.MAP_READ | C }), free: true }));
  const make = async n => { const k = kernels[n], layout = layoutOf(device, k, n), module = device.createShaderModule({ label: 'rays ' + n, code: k.code }); made[n] = { layout, groups: [], pipe: await device.createComputePipelineAsync({ label: 'rays ' + n, layout: device.createPipelineLayout({ bindGroupLayouts: [layout] }), compute: { module, entryPoint: 'main' } }) }; }, one = async () => { for (const n of names) { await when(); if (dead) return; await make(n); } await when(); }, opened = (when ? one() : Promise.all(names.map(make))).then(() => { if (dead) return; ready = true; warm(); }, e => { if (dead) return; lost = true; report('rays', e); });
  /** pictures and lists for a picture of w x h */
  function resize(w, h, scale, share) {
    const W = Math.ceil(w / scale), H = Math.ceil(h / scale), n = W * H, tiles = Math.ceil(W / 8) * Math.ceil(H / 8), soft = [Math.ceil(W / 128) * 64, Math.ceil(H / 128) * 64], T = GPUTextureUsage; size = { w, h, scale, share, W, H, tiles, soft }; last = null;
    buffer('px', n * 8, S | GPUBufferUsage.COPY_SRC); buffer('list', tiles * (256 >> share), S); buffer('tiles', tiles * (lists ? 12 : 4), S | GPUBufferUsage.COPY_SRC); begin = argsStart(soft);
    for (const k of [0, 1]) keep('image' + k, device.createTexture({ label: 'rays image', size: [W, H], format: 'rgba16float', usage: T.STORAGE_BINDING | T.TEXTURE_BINDING | T.COPY_SRC }), n * 8); keep('blurred', device.createTexture({ label: 'rays soft', size: soft, mipLevelCount: 7, format: 'rgba16float', usage: T.STORAGE_BINDING | T.TEXTURE_BINDING }), soft[0] * soft[1] * 8 * 4 / 3);
  }
  const view = (t, key, d) => { let v = views.get(t); if (!v) views.set(t, v = {}); return v[key] ??= t.createView(d); };
  /** what stands in the place `name`: buffer, view or sampler */
  function thing(name, kind, have) {
    if (name === 'image') return view(own['image' + at], 'one', {}); if (name === 'last') return view(own['image' + (1 - at)], 'one', {}); if (name === 'soft') return view(own.blurred, 'all', {}); if (name === 'softOne') return view(own.blurred, 'three', { baseMipLevel: 3, mipLevelCount: 1 }); if (/^soft\d/.test(name)) return view(own.blurred, name, { baseMipLevel: +name[4], mipLevelCount: 1 });
    if (name === 'cmp') return compare[have.reversed] ??= samplers(device, !!have.reversed).cmp;
    const r = own[name] || have[name] || spare(kind); return r instanceof GPUTexture ? view(r, dimension(kind), { dimension: dimension(kind) }) : r;
  }
  const spares = {}, spare = kind => (spares[dimension(kind) + kind.includes('depth')] ??= nothing(device, kind));
  /** the group of a kernel; made anew only when one of its things is another one */
  function group(name, have) { const m = made[name], k = kernels[name], now = k.bindings.map((n, i) => thing(n, k.kinds[i], have)), g = m.groups[at]; if (g && now.every((x, i) => x === g.now[i])) return g.group; return (m.groups[at] = { now, group: device.createBindGroup({ label: 'rays ' + name, layout: m.layout, entries: now.map((x, binding) => ({ binding, resource: x instanceof GPUBuffer ? { buffer: x } : x })) }) }).group; }

  /** encoder: the one of the frame. have: { cells, attr: GPUBuffer, mirror and the textures of wgsl/frame.wgsl.js by name: GPUTexture, reversed: the shadow maps are }. get(name): value of a uniform. roots: [static, top level]. false: nothing has been recorded (shaders not there yet) */
  function trace(encoder, { w, h, level = 2, shed = 0, camera, roots, have, get, sign = 0xffff, most = 7, far = 900, quiet = false, upto = 7 }) {
    for (const x of trash) x.destroy(); trash.length = 0; if (!ready || dead || !have.cells) return false; const L = LEVELS[Math.min(LEVELS.length - 1, level)], [less, reach, cap] = SHED[Math.min(SHED.length - 1, shed)]; if (!size || size.w !== w || size.h !== h || size.scale !== L.scale || size.share > L.share) resize(w, h, L.scale, L.scale > 1 ? 0 : L.share); // a smaller picture has room for a ray in every pixel, so that levels 0 to 2 change without new things
    const v = look(camera), p = last, rest = !!p && v.still.every((x, i) => Math.abs(x - p.still[i]) <= 1e-7 * (1 + Math.abs(x))) && v.at.every((x, i) => Math.abs(x - p.at[i]) < 1e-6); at = 1 - at; turn++;
    if (!quiet) f.fill(get); f.set('size', w, h, size.W, size.H); f.set('walk', roots[0], roots[1], cap, L.scale); f.set('turn', turn, Math.min(2, L.share + less), rest ? 1 : 0, p ? 1 : 0); f.set('eye', ...v.eye); f.set('eyeX', ...v.eyeX); f.set('eyeY', ...v.eyeY); f.set('far', Math.min(far, reach)); f.set('tiles', size.tiles); f.set('sign', sign); f.set('most', most); f.set('soft', ...size.soft);
    f.set('jit', ...camera.shift); f.set('rowX', ...v.rowX); f.set('rowY', ...v.rowY); f.set('rowW', ...v.rowW); const q = p || v; f.set('wasEye', ...q.free); f.set('wasX', ...q.eyeX); f.set('wasY', ...q.eyeY); f.set('wasCam', ...q.at); f.set('was', ...q.still); last = v; device.queue.writeBuffer(own.uniform, 0, f.data); device.queue.writeBuffer(own.args, 0, begin);
    const answer = quiet || turn % every ? null : answers.find(a => a.free); let pass = null, i = 0; const open = () => { const t = set && answer && (split || !i) ? { timestampWrites: { querySet: set, beginningOfPassWriteIndex: split ? i * 2 : 0, endOfPassWriteIndex: split ? i * 2 + 1 : 1 } } : {}; return encoder.beginComputePass({ label: 'rays', ...t }); };
    const go = (name, x, y, at) => { if (i >= upto) return; if (split || !pass) pass = open(); pass.setPipeline(made[name].pipe); pass.setBindGroup(0, group(name, have)); if (indirect && at !== undefined) pass.dispatchWorkgroupsIndirect(own.args, at); else pass.dispatchWorkgroups(x, y); i++; if (split) pass.end(); }, rows = n => [Math.min(n, ROW), Math.ceil(n / ROW)], many = rows(Math.ceil(size.tiles * (64 >> f.U[PLACES.turn / 4 + 1]) / groups)), all = lists ? rows(size.tiles) : [Math.ceil(size.W / 8), Math.ceil(size.H / 8)], [sx, sy] = size.soft;
    go('collect', Math.ceil(size.W / 8), Math.ceil(size.H / 8)); go('trace', ...many, 0); go('shade', ...many, 0); go('soft', sx / 8, sy / 8, 48); go('coarse', sx / 64, sy / 64, 64); go('blur', ...all, 32); go('settle', ...all, 16); if (!split) pass.end();
    if (answer) { answer.free = false; if (set) { encoder.resolveQuerySet(set, 0, N, own.times, 0); encoder.copyBufferToBuffer(own.times, 0, answer.buffer, 0, N * 8); } encoder.copyBufferToBuffer(own.args, 0, answer.buffer, N * 8, START); asked = answer; } return true;
  }
  /** Safari may finish a pipeline at its first use only (../README.md): all of them once, off the screen, for a picture that mirrors nothing */
  function warm() {
    if (dead) return; const n = 16, nothing = device.createTexture({ size: [n, n], format: 'rg32uint', usage: GPUTextureUsage.TEXTURE_BINDING }), few = device.createBuffer({ size: 64, usage: S }), e = device.createCommandEncoder({ label: 'rays first use' });
    if (trace(e, { w: n, h: n, camera: { view: [1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 0, -1, 0, 0, 1, 0], shift: [0, 0], at: [0, 0, 0] }, roots: [0, 0], have: { cells: few, nodes: few, attr: few, mirror: nothing }, quiet: true })) device.queue.submit([e.finish()]); last = null; turn = 0; for (const m of Object.values(made)) m.groups.length = 0; trash.push(nothing, few);
  }
  /** after the commands have been sent: fetches times and numbers, they arrive some frames later. Returns a promise for tests */
  function answered() { const a = asked; asked = null; if (!a) return null; return a.buffer.mapAsync(GPUMapMode.READ).then(() => fetched(() => { const d = a.buffer.getMappedRange().slice(0); a.buffer.unmap(); return d; })).then(d => { a.free = true; const t = new BigInt64Array(d, 0, N), n = new Uint32Array(d, N * 8); if (set) { const ms = i => Number(t[i * 2 + 1] - t[i * 2]) / 1e6; if (split) { stats.parts = Object.fromEntries(names.map((k, i) => [k, ms(i)])); stats.ms = names.reduce((s, _, i) => s + ms(i), 0); } else stats.ms = ms(0); } stats.rays = n[3]; stats.number = (stats.number || 0) + 1; }).catch(() => {}); }
  return { trace, answered, stats, opened, own, frame: f, /** pipeline and things of a kernel (bench.js) */ part: (name, have) => ({ pipe: made[name].pipe, group: group(name, have) }), get ready() { return ready; }, get lost() { return lost; }, get image() { return last ? own['image' + at] : null; }, get size() { return size; }, /** the last picture has nothing to do with the next one */ forget() { last = null; }, dispose() { dead = true; for (const x of Object.values(own)) x.destroy?.(); for (const x of Object.values(spares)) x.destroy(); for (const a of answers) a.buffer.destroy(); set?.destroy(); } };
}

/** When the page has time to compile a kernel. Safari up to 27.1 stops drawing for as long as that takes, so there has to be a picture first (or two minutes have gone by) and everything in it drawn, and another one after every kernel; for up to 3 s altogether they wait for a moment in which nothing moves */
const moments = ctx => {
  const nap = ms => new Promise(ok => setTimeout(ok, ms)), drawn = () => new Promise(ok => requestAnimationFrame(() => setTimeout(ok))); let begun = 0, spare = 3000;
  return async () => { if (!begun) { begun = 1; for (let i = 0; i < 1200 && !globalThis.__READY; i++) await nap(100); for (let i = 0; i < 100 && ctx.pipeline?.waiting > 0; i++) await nap(100); await nap(300); } await drawn(); for (; spare > 0 && !(ctx.pipeline?.stats?.still > 2); spare -= 50) await nap(50); };
};

/** For the page. The renderer calls trace({ mirror, w, h }) right after its main pass and reads `image` in the next frame (null: nothing valid in it). The texture alternates between two.
 *  level: 0 … levels.length - 1, what the ladder of the page asks for, -1 = no rays; levels: rough cost of each against the others. Independent of that the governor takes something away (`shed`) as long as the rays need more than `budget` ms on the graphics card, and gives it back slowly. wide: the nodes of the scene have two cells */
export function createRays(ctx, { wide = false } = {}) {
  const { wg, G, renderer } = ctx, R = ctx.rt.uniforms, M = ctx.materials.uniforms, passes = createPasses(wg.device, { when: ctx.deterministic ? null : moments(ctx), how: wide ? { half: 'cells' } : {}, stamps: wg.has.stamps, fetched: wg.fetched, split: ctx.params?.get('rayparts') === '1' /* stats.parts: ms of every pass */, report: (k, e) => ctx.report?.(k, e) }), LIST = [...TEXTURES.map(t => [t[0], t[2]]), ['height', 'uRtHeight']], have = {}, used = [], asked = new WeakMap();
  const own = { ready: { value: -1 }, rim: { value: [] }, rimAt: { value: [0, 1, 2].map(() => new Uint32Array(4)) } }, get = k => (k === 'uRtfxOn' ? null : (own[k] ?? G[k] ?? R[k] ?? M[k])?.value), given = +(ctx.params?.get('rays') ?? NaN); let sign = null, level = given >= -1 ? given : 2, shed = 0, seen = 0, high = 0, low = 0, mean = 0, /** frames in a row that had rays, and that had none */ shown = 0, gap = 9;
  /** textures of the renderer as WebGPU knows them; one that no shader of the page has drawn with yet is brought to the card here. True: that has just happened, before the first frame one at a time */
  function textures() {
    let late = false; used.length = 0; const raw = t => t.sourceTexture || renderer.properties.get(t).__webglTexture;
    for (const [name, uniform] of LIST) { const t = get(uniform); have[name] = null; if (!t?.isTexture) continue; let q = raw(t), g = wg.layer.gpuOf(q); if (!g && !t.sourceTexture && !t.isRenderTargetTexture && t.image && asked.get(t) !== t.version) { if (late && !shown) continue; late = true; asked.set(t, t.version); renderer.initTexture(t); q = raw(t); g = wg.layer.gpuOf(q); } if (g) { have[name] = g; used.push(q); } } return late;
  }
  let drawn = null; /** corners of the outlines of all storeys, new when the plans have come */ function rims() {
    const O = ctx.materials.light?.outlines; if (!O || drawn && O.every((o, i) => o === drawn[i])) return; drawn = [...O]; const all = [], from = new Map(); for (const [l, o] of O.entries()) { if (l > 10) break; const key = JSON.stringify(o); if (!from.has(key)) { if (all.length + o.length > 80) continue; from.set(key, all.length); all.push(...o); } own.rimAt.value[l >> 2][l & 3] = from.get(key) | o.length << 16; }
    own.rim.value = Array.from({ length: Math.ceil(all.length / 2) }, (_, i) => [...all[2 * i], ...(all[2 * i + 1] || [0, 0])]);
  }
  /** one step less after some measurements above the budget, one more only when there has been room for it for a while. Safari has no clock for the card (ms stays 0): there the ladder of the page alone decides, by `level` */
  function govern() {
    const s = passes.stats; if (!s.ms || s.number === seen) return; seen = s.number; mean += (s.ms - mean) * .3; if (mean > rays.budget * 1.1) { low = 0; if (++high > 3 && shed < SHED.length - 1) { shed++; high = 0; mean *= .75; } } else { high = 0; if (mean < rays.budget * .6) { if (++low > 24 && shed > 0) { shed--; low = 0; } } else low = 0; }
  }
  /** sun, sky and lamps as one number: when it changes the average has to be short, or the mirror images lag behind */ const glow = () => { let s = 0; for (const k of ['uSunE', 'uSkyLow', 'uLampA', 'uLampB']) { const v = get(k); for (const q of Array.isArray(v) ? v : [v]) if (q) s += q.x * 3 + q.y * 5 + q.z * 7 + (q.w || 0) * 11; } return s; }; let shone = 0;
  const at = { view: null, shift: [0, 0], at: [0, 0, 0] }, rays = {
    wide, budget: 4, levels: LEVELS.map(l => l.cost), stats: passes.stats, passes, get level() { return level; }, set level(v) { level = Math.max(-1, Math.min(LEVELS.length - 1, Math.round(v))); if (level < 0) passes.forget(); }, get shed() { return shed; }, get image() { return passes.image; }, /** how much of `image` is to be taken: rays that come in after a while without any do so within ten frames */ get weight() { return Math.min(1, shown / 10); }, /** big pixels per pixel of the image and side: the place of a point in it is uv * vec2(w, h) / scale - .5 */ get scale() { return passes.size?.scale || 2; },
    /** what the renderer has for a frame of the passes, null: not there yet (bench.js asks, too). The camera has the matrix of the main pass */
    now() { const cards = ctx.rt.engine?.scene.cards, par = R.uRtPar.value; if (!cards?.cells || !(par.x > 0) || (textures() && !shown)) return null; rims(); own.ready.value = ctx.rt.inside ?? -1; have.cells = cards.cells; have.attr = cards.attr; have.reversed = G.uClipFar.value < .5; return { have, get, roots: [par.z, par.w], sign: (sign ??= ctx.materials.matIndex('fac_halo')) }; },
    trace({ mirror, w, h, first = false }) {
      passes.answered(); govern(); if (first) passes.forget(); const o = level < 0 || !mirror || !passes.ready ? null : rays.now(); if (!o) { passes.forget(); gap++; return false; }
      have.mirror = mirror; const j = G.uJitter.value, c = G.uCamPos.value; at.view = G.uViewProj.value.elements; at.shift[0] = 2 * j.x / w; at.shift[1] = 2 * j.y / h; at.at[0] = c.x; at.at[1] = c.y; at.at[2] = c.z;
      const g = glow(), steady = Math.abs(g - shone) <= 2e-3 * Math.abs(shone); shone = g;
      const ok = passes.trace(wg.encoder(), { w, h, level, shed, most: steady ? 7 : 2, camera: at, ...o }); if (ok) { wg.use(...used); if (gap > 3) shown = 0; gap = 0; shown++; } return ok;
    }, dispose() { passes.dispose(); },
  };
  return rays;
}
