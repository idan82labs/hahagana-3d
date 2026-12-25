// Live rays of the WebGPU frame (../README.md): mirror images of everything that the main pass has marked in `mirror`, traced in the hierarchies of src/rt, lit by the light that the renderer has stored anyway.
//   createRays(ctx)      for the page: { image, trace({ mirror, w, h }), level, levels, stats, dispose() }
//   createPasses(device) the passes alone; whoever calls hands over all buffers, textures and numbers (tests: test/frames.js)
import { PLACES, TEXTURES } from './wgsl/frame.wgsl.js'; import { createFrame } from './light.js'; import { argsStart, blurKernel, collectKernel, settleKernel, shadeKernel, softKernel, traceKernel } from './wgsl/passes.wgsl.js';

/** what a level costs against level 2 (measured in rays, blur and average grow with the number of small pixels). scale: big pixels per small one and side; share of the small pixels that get a ray in a frame: 0 all, 1 half, 2 a quarter */
export const LEVELS = [{ scale: 2, share: 2, cost: .4 }, { scale: 2, share: 1, cost: .6 }, { scale: 2, share: 0, cost: 1 }, { scale: 1, share: 1, cost: 2.2 }, { scale: 1, share: 0, cost: 3.6 }];
/** what the governor takes away when a frame gets too dear: one more halving of the rays, how far they go (m), cells per ray */
const SHED = [[0, 900, 160], [0, 400, 96], [1, 400, 96], [1, 200, 72], [2, 200, 72], [2, 90, 56]];
const START = 80;

/** entries of a layout from the declarations of a kernel */
function layoutOf(device, k, label) {
  const entries = k.kinds.map((text, binding) => {
    const e = { binding, visibility: GPUShaderStage.COMPUTE }, name = k.bindings[binding];
    if (text.startsWith('<uniform>')) e.buffer = { type: 'uniform' }; else if (text.startsWith('<storage, read>')) e.buffer = { type: 'read-only-storage' }; else if (text.startsWith('<storage')) e.buffer = { type: 'storage' };
    else if (text.includes('sampler_comparison')) e.sampler = { type: 'comparison' }; else if (text.includes('sampler')) e.sampler = { type: 'filtering' }; else if (text.includes('storage_2d')) e.storageTexture = { access: 'write-only', format: 'rgba16float', viewDimension: '2d' };
    else e.texture = { viewDimension: dimension(text), sampleType: text.includes('depth') ? 'depth' : text.includes('<u32>') ? 'uint' : new RegExp(`texture(Sample\\w*|Gather)\\((\\d, *)?${name},`).test(k.code) ? 'float' : 'unfilterable-float' }; return e; });
  return device.createBindGroupLayout({ label, entries });
}
const dimension = text => (text.includes('cube') ? 'cube' : text.includes('3d') ? '3d' : text.includes('array') ? '2d-array' : '2d');

/** what the passes have to know about a camera: { view: matrix world -> picture as the main pass has it (16 numbers), shift: [x, y] of its grid in units of the picture (-1 ... 1), at: place } -> ways through the picture 1 m along the axis of view, rows of the matrix; `still`, `free`: without the shift */
export function look({ view: e, shift = [0, 0], at }) {
  const w = [e[3], e[7], e[11]], x = [e[0], e[4], e[8]], y = [e[1], e[5], e[9]], cross = (a, b) => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]], yw = cross(y, w), d = 1 / (x[0] * yw[0] + x[1] * yw[1] + x[2] * yw[2]), by = v => v.map(q => q * d);
  const eye = by(cross(x, y)), eyeX = by(yw), eyeY = by(cross(w, x)), still = Array.from(e); for (let i = 0; i < 4; i++) { still[4 * i] -= shift[0] * e[4 * i + 3]; still[4 * i + 1] -= shift[1] * e[4 * i + 3]; }
  return { eye, eyeX, eyeY, rowX: [still[0], still[4], still[8]], rowY: [still[1], still[5], still[9]], rowW: w, still, free: eye.map((v, i) => v + eyeX[i] * shift[0] + eyeY[i] * shift[1]), at: [...at] };
}

/** how: options of the walk (wgsl/trace.wgsl.js) and groups: rays per group. stamps: the device has timestamp-query. split: every pass is measured alone (tests) */
export function createPasses(device, { stamps = false, split = false, how = {}, groups = 64, report = (k, e) => console.error(k, e) } = {}) {
  const f = createFrame(), stats = { ms: 0, rays: 0, tiles: 0, rough: 0, bytes: 0, parts: null }, S = GPUBufferUsage.STORAGE, C = GPUBufferUsage.COPY_DST, own = {}, made = {}, views = new WeakMap(), held = new Map(); let ready = false, lost = false, size = null, turn = 0, at = 0, last = null, dead = false;
  const kernels = { collect: collectKernel({ wg: groups }), trace: traceKernel({ wg: groups, ...how }), shade: shadeKernel({ wg: groups }), soft: softKernel(), coarse: softKernel({ coarse: true }), blur: blurKernel(), settle: settleKernel() };
  const trash = []; /** the main pass of this frame may have read the old one, and its commands are not sent yet: it goes with the next call of trace() */ const keep = (name, thing, bytes) => { if (own[name]?.destroy) trash.push(own[name]); own[name] = thing; held.set(name, bytes); let b = 0; for (const v of held.values()) b += v; stats.bytes = b; return thing; }, buffer = (name, bytes, usage) => keep(name, device.createBuffer({ label: 'rays ' + name, size: bytes, usage }), bytes);
  buffer('uniform', PLACES.bytes, GPUBufferUsage.UNIFORM | C); buffer('args', START, S | GPUBufferUsage.INDIRECT | C | GPUBufferUsage.COPY_SRC); buffer('start', START, GPUBufferUsage.COPY_SRC | C);
  const linear = { minFilter: 'linear', magFilter: 'linear', mipmapFilter: 'linear' }; own.lin = device.createSampler(linear); own.rep = device.createSampler({ ...linear, addressModeU: 'repeat', addressModeV: 'repeat' }); own.wide = device.createSampler({ ...linear, maxAnisotropy: 8 }); const compare = {};
  let asked = null; const names = Object.keys(kernels), N = split ? names.length * 2 : 2, set = stamps ? device.createQuerySet({ type: 'timestamp', count: N }) : null; if (set) buffer('times', N * 8, GPUBufferUsage.QUERY_RESOLVE | GPUBufferUsage.COPY_SRC); const answers = Array.from({ length: 3 }, () => ({ buffer: device.createBuffer({ size: N * 8 + START, usage: GPUBufferUsage.MAP_READ | C }), free: true }));
  const opened = Promise.all(names.map(async n => { const k = kernels[n], layout = layoutOf(device, k, n), module = device.createShaderModule({ label: 'rays ' + n, code: k.code }); made[n] = { layout, groups: [], pipe: await device.createComputePipelineAsync({ label: 'rays ' + n, layout: device.createPipelineLayout({ bindGroupLayouts: [layout] }), compute: { module, entryPoint: 'main' } }) }; })).then(() => { ready = true; }, async e => { lost = true; report('rays', e); });
  /** pictures and lists for a picture of w x h */
  function resize(w, h, scale) {
    const W = Math.ceil(w / scale), H = Math.ceil(h / scale), n = W * H, tiles = Math.ceil(W / 8) * Math.ceil(H / 8), soft = [Math.ceil(W / 128) * 64, Math.ceil(H / 128) * 64], T = GPUTextureUsage; size = { w, h, scale, W, H, tiles, soft }; last = null;
    buffer('px', n * 8, S | GPUBufferUsage.COPY_SRC); buffer('list', n * 4, S); buffer('tiles', tiles * 8, S); device.queue.writeBuffer(own.start, 0, argsStart(soft));
    for (const k of [0, 1]) keep('image' + k, device.createTexture({ label: 'rays image', size: [W, H], format: 'rgba16float', usage: T.STORAGE_BINDING | T.TEXTURE_BINDING | T.COPY_SRC }), n * 8); keep('blurred', device.createTexture({ label: 'rays soft', size: soft, mipLevelCount: 7, format: 'rgba16float', usage: T.STORAGE_BINDING | T.TEXTURE_BINDING }), soft[0] * soft[1] * 8 * 4 / 3);
  }
  const view = (t, key, d) => { let v = views.get(t); if (!v) views.set(t, v = {}); return v[key] ??= t.createView(d); };
  /** what stands in the place `name`: buffer, view or sampler */
  function thing(name, kind, have) {
    if (name === 'image') return view(own['image' + at], 'one', {}); if (name === 'last') return view(own['image' + (1 - at)], 'one', {}); if (name === 'soft') return view(own.blurred, 'all', {}); if (name === 'softOne') return view(own.blurred, 'three', { baseMipLevel: 3, mipLevelCount: 1 }); if (/^soft\d/.test(name)) return view(own.blurred, name, { baseMipLevel: +name[4], mipLevelCount: 1 });
    if (name === 'cmp') { const c = have.reversed ? 'greater-equal' : 'less-equal'; return compare[c] ??= device.createSampler({ minFilter: 'linear', magFilter: 'linear', compare: c }); }
    const r = own[name] || have[name] || spare(kind); return r instanceof GPUTexture ? view(r, dimension(kind), { dimension: dimension(kind) }) : r;
  }
  const spares = {}; /** stands in for a texture that the renderer does not have (yet): black */ function spare(kind) { const d = dimension(kind), depth = kind.includes('depth'); return spares[d + depth] ??= device.createTexture({ label: 'rays nothing', size: [1, 1, d === 'cube' ? 6 : 1], dimension: d === '3d' ? '3d' : '2d', format: depth ? 'depth32float' : 'rgba8unorm', usage: GPUTextureUsage.TEXTURE_BINDING | (depth ? GPUTextureUsage.RENDER_ATTACHMENT : 0) }); }
  /** the group of a kernel; made anew only when one of its things is another one */
  function group(name, have) { const m = made[name], k = kernels[name], now = k.bindings.map((n, i) => thing(n, k.kinds[i], have)), g = m.groups[at]; if (g && now.every((x, i) => x === g.now[i])) return g.group; return (m.groups[at] = { now, group: device.createBindGroup({ label: 'rays ' + name, layout: m.layout, entries: now.map((x, binding) => ({ binding, resource: x instanceof GPUBuffer ? { buffer: x } : x })) }) }).group; }

  /** encoder: the one of the frame. have: { cells, attr: GPUBuffer, mirror and the textures of wgsl/frame.wgsl.js by name: GPUTexture, reversed: the shadow maps are }. get(name): value of a uniform. roots: [static, top level]. false: nothing has been recorded (shaders not there yet) */
  function trace(encoder, { w, h, level = 2, shed = 0, camera, roots, have, get, sign = 0xffff, most = 7, far = 900 }) {
    for (const x of trash) x.destroy(); trash.length = 0; if (!ready || dead || !have.cells) return false; const L = LEVELS[Math.min(LEVELS.length - 1, level)], [less, reach, cap] = SHED[Math.min(SHED.length - 1, shed)]; if (!size || size.w !== w || size.h !== h || size.scale !== L.scale) resize(w, h, L.scale);
    const v = look(camera), p = last, rest = !!p && v.still.every((x, i) => Math.abs(x - p.still[i]) <= 1e-7 * (1 + Math.abs(x))) && v.at.every((x, i) => Math.abs(x - p.at[i]) < 1e-6); at = 1 - at; turn++;
    f.fill(get); f.set('size', w, h, size.W, size.H); f.set('walk', roots[0], roots[1], cap, L.scale); f.set('turn', turn, Math.min(2, L.share + less), rest ? 1 : 0, p ? 1 : 0); f.set('eye', ...v.eye); f.set('eyeX', ...v.eyeX); f.set('eyeY', ...v.eyeY); f.set('far', Math.min(far, reach)); f.set('tiles', size.tiles); f.set('sign', sign); f.set('most', most); f.set('soft', ...size.soft);
    f.set('jit', ...camera.shift); f.set('rowX', ...v.rowX); f.set('rowY', ...v.rowY); f.set('rowW', ...v.rowW); const q = p || v; f.set('wasEye', ...q.free); f.set('wasX', ...q.eyeX); f.set('wasY', ...q.eyeY); f.set('wasCam', ...q.at); f.set('was', ...q.still); last = v; device.queue.writeBuffer(own.uniform, 0, f.data);
    encoder.copyBufferToBuffer(own.start, 0, own.args, 0, START); const answer = answers.find(a => a.free); let pass = null, i = 0; const open = () => { const t = set && answer && (split || !i) ? { timestampWrites: { querySet: set, beginningOfPassWriteIndex: split ? i * 2 : 0, endOfPassWriteIndex: split ? i * 2 + 1 : 1 } } : {}; return encoder.beginComputePass({ label: 'rays', ...t }); };
    const go = (name, x, y) => { if (split || !pass) pass = open(); pass.setPipeline(made[name].pipe); pass.setBindGroup(0, group(name, have)); if (y) pass.dispatchWorkgroups(x, y); else pass.dispatchWorkgroupsIndirect(own.args, x); i++; if (split) pass.end(); };
    go('collect', Math.ceil(size.W / 8), Math.ceil(size.H / 8)); go('trace', 0); go('shade', 0); go('soft', 48); go('coarse', 64); go('blur', 32); go('settle', 16); if (!split) pass.end();
    if (answer) { answer.free = false; if (set) { encoder.resolveQuerySet(set, 0, N, own.times, 0); encoder.copyBufferToBuffer(own.times, 0, answer.buffer, 0, N * 8); } encoder.copyBufferToBuffer(own.args, 0, answer.buffer, N * 8, START); asked = answer; } return true;
  }
  /** after the commands have been sent: fetches times and numbers, they arrive some frames later. Returns a promise for tests */
  function answered() { const a = asked; asked = null; if (!a) return null; return a.buffer.mapAsync(GPUMapMode.READ).then(() => { const d = a.buffer.getMappedRange(), t = new BigInt64Array(d, 0, N), n = new Uint32Array(d, N * 8); if (set) { const ms = i => Number(t[i * 2 + 1] - t[i * 2]) / 1e6; if (split) { stats.parts = Object.fromEntries(names.map((k, i) => [k, ms(i)])); stats.ms = names.reduce((s, _, i) => s + ms(i), 0); } else stats.ms = ms(0); } stats.rays = n[3]; stats.tiles = n[4]; stats.rough = n[8]; stats.number = (stats.number || 0) + 1; a.buffer.unmap(); a.free = true; }).catch(() => {}); }
  return { trace, answered, stats, opened, own, frame: f, get ready() { return ready; }, get lost() { return lost; }, get image() { return last ? own['image' + at] : null; }, get size() { return size; }, /** the last picture has nothing to do with the next one */ forget() { last = null; }, dispose() { dead = true; for (const x of Object.values(own)) x.destroy?.(); for (const x of Object.values(spares)) x.destroy(); for (const a of answers) a.buffer.destroy(); set?.destroy(); } };
}

/** For the page. The renderer calls trace({ mirror, w, h }) right after its main pass and reads `image` in the next frame (null: nothing valid in it). The texture alternates between two.
 *  level: 0 … levels.length - 1, what the ladder of the page asks for, -1 = no rays; levels: rough cost of each against the others. Independent of that the governor takes something away (`shed`) as long as the rays need more than `budget` ms on the graphics card, and gives it back slowly */
export function createRays(ctx) {
  const { wg, G, renderer } = ctx, R = ctx.rt.uniforms, M = ctx.materials.uniforms, passes = createPasses(wg.device, { stamps: wg.has.stamps, split: ctx.params?.get('rayparts') === '1' /* stats.parts: ms of every pass */, report: (k, e) => ctx.report?.(k, e) }), LIST = [...TEXTURES.map(t => [t[0], t[2]]), ['height', 'uRtHeight']], have = {}, used = [], asked = new WeakMap();
  const get = k => (k === 'uRtfxOn' ? null : (G[k] ?? R[k] ?? M[k])?.value), given = +(ctx.params?.get('rays') ?? NaN); let sign = null, level = given >= -1 ? given : 2, shed = 0, seen = 0, high = 0, low = 0, mean = 0;
  /** textures of the renderer as WebGPU knows them; one that no shader of the page has drawn with yet is brought to the card here */
  function textures() {
    used.length = 0; const raw = t => t.sourceTexture || renderer.properties.get(t).__webglTexture;
    for (const [name, uniform] of LIST) { const t = get(uniform); have[name] = null; if (!t?.isTexture) continue; let q = raw(t), g = wg.layer.gpuOf(q); if (!g && !t.sourceTexture && !t.isRenderTargetTexture && t.image && asked.get(t) !== t.version) { asked.set(t, t.version); renderer.initTexture(t); q = raw(t); g = wg.layer.gpuOf(q); } if (g) { have[name] = g; used.push(q); } }
  }
  /** one step less after some frames above the budget, one more only when there has been room for it for a while */
  function govern() {
    const s = passes.stats; if (!s.ms || s.number === seen) return; seen = s.number; mean += (s.ms - mean) * .2; if (mean > rays.budget * 1.1) { low = 0; if (++high > 8 && shed < SHED.length - 1) { shed++; high = 0; mean *= .75; } } else { high = 0; if (mean < rays.budget * .6) { if (++low > 90 && shed > 0) { shed--; low = 0; } } else low = 0; }
  }
  const at = { view: null, shift: [0, 0], at: [0, 0, 0] }, rays = {
    budget: 4, levels: LEVELS.map(l => l.cost), stats: passes.stats, passes, get level() { return level; }, set level(v) { level = Math.max(-1, Math.min(LEVELS.length - 1, Math.round(v))); if (level < 0) passes.forget(); }, get shed() { return shed; }, get image() { return passes.image; }, /** big pixels per pixel of the image and side: the place of a point in it is uv * vec2(w, h) / scale - .5 */ get scale() { return passes.size?.scale || 2; },
    trace({ mirror, w, h, first = false }) {
      passes.answered(); govern(); const cards = ctx.rt.engine?.scene.cards, par = R.uRtPar.value; if (first) passes.forget(); if (level < 0 || !mirror || !cards?.cells || !(par.x > 0) || !passes.ready) { passes.forget(); return false; }
      textures(); have.mirror = mirror; have.cells = cards.cells; have.attr = cards.attr; have.reversed = G.uClipFar.value < .5; const j = G.uJitter.value, c = G.uCamPos.value; at.view = G.uViewProj.value.elements; at.shift[0] = 2 * j.x / w; at.shift[1] = 2 * j.y / h; at.at[0] = c.x; at.at[1] = c.y; at.at[2] = c.z;
      const ok = passes.trace(wg.encoder(), { w, h, level, shed, camera: at, roots: [par.z, par.w], have, get, sign: (sign ??= ctx.materials.matIndex('fac_halo')) }); if (ok) wg.use(...used); return ok;
    }, dispose() { passes.dispose(); },
  };
  return rays;
}
