// The packed scene on the graphics card: buffers of build.js, pictures of the materials, sky, uniform block.
import { layoutOf, block } from './params.js'; import { scene as sceneCode } from './wgsl/scene.wgsl.js'; import { ARRAYS, arrange, createArrays, mipMaker, levels } from './pictures.js'; import { BUFFERS, pixels, cutList } from './build.js'; import { maskPlan, drawMasks } from './masks.js';
const known = new Map(), paramsOf = shared => known.get(shared) || known.set(shared, layoutOf(sceneCode({ arrays: ARRAYS, shared }), 'Params')).get(shared); export const LAYOUT = paramsOf(0);
const PARTS = ['at_lobes', 'at_rows', 'at_glass', 'at_insts', 'at_entries', 'at_panes', 'at_mirrors', 'at_dim', 'at_lnodes', 'at_lights', 'at_lslots', 'at_env'], STEP = 4 * 1048576, SHARE = [11, 25, 32.5]; // SHARE: bytes per triangle that are set aside for nodes, triangles and records

/** what every kernel needs of the scene */
export function sceneLayout(device) {
  const C = GPUShaderStage.COMPUTE, ro = { type: 'read-only-storage' }; return device.createBindGroupLayout({ label: 'scene', entries: [{ binding: 0, visibility: C, buffer: { type: 'uniform' } }, ...[1, 2, 3, 4].map(binding => ({ binding, visibility: C, buffer: ro })), { binding: 5, visibility: C, texture: {} }, { binding: 6, visibility: C, sampler: {} }] });
}
/** pictures of the materials, for the one kernel that reads them. shared: number of pictures of the renderer (borrow.js) that stand in the place of our own arrays */
export function pictureLayout(device, shared = 0) { const C = GPUShaderStage.COMPUTE, texture = { viewDimension: '2d-array' }; return device.createBindGroupLayout({ label: 'pictures', entries: [{ binding: 0, visibility: C, sampler: {} }, { binding: 1, visibility: C, texture }, ...Array.from({ length: shared || ARRAYS * 2 }, (_, i) => ({ binding: 2 + i, visibility: C, texture }))] }); }
/** Place for a scene: first `pictures()`, `put` for every piece of the geometry (build.js: emit), then `light` with the tables. breathe(): awaited between pieces, so that uploads block nothing. triangles: how many are expected */
export function createScene({ device, mem, layouts, breathe = async () => {} }, { head, textures = { list: [] }, sky, noise, triangles = head.stats?.unique || 1e4 }) {
  const U = GPUBufferUsage, TU = GPUTextureUsage, own = [], keep = r => (own.push(r), r), lose = r => { own.splice(own.indexOf(r), 1); mem.drop(r); }, list = textures.list, plan = arrange(list); let owed = 0, group = null, pictures = null; const rest = async n => { owed += n; if (owed >= STEP) { owed = 0; await breathe(); } }; // one breath is a whole frame of the page: not after every small picture
  const pics = createArrays(device, { texture: (d, n) => keep(mem.texture(d, n)) }, plan), P = block(LAYOUT), uniform = keep(mem.buffer(LAYOUT.words * 4, U.UNIFORM | U.COPY_DST, 'parameters')), usage = U.STORAGE | U.COPY_DST | U.COPY_SRC;
  const buffers = SHARE.map((k, i) => keep(mem.buffer(Math.ceil(triangles * k / 256) * 256 + 65536, usage, BUFFERS[i]))), size = [0, 0, 0, 0]; buffers.push(null);
  /** a buffer of another size with the same contents */
  const resize = (i, bytes) => { const a = buffers[i], b = buffers[i] = keep(mem.buffer(Math.ceil(bytes / 256) * 256, usage, BUFFERS[i])); if (a) { if (i < 3 && size[i]) { const e = device.createCommandEncoder(); e.copyBufferToBuffer(a, 0, b, 0, Math.min(size[i], a.size)); device.queue.submit([e.finish()]); } lose(a); } group = null; };
  const write = async (i, at, a) => { for (let o = 0; o < a.byteLength; o += STEP) { const n = Math.min(STEP, a.byteLength - o); device.queue.writeBuffer(buffers[i], at + o, a, o, n); await rest(n); } };
  const S = { w: sky.w, h: sky.h + (sky.lamp || 0) }, skyMap = keep(mem.texture({ label: 'sky', size: [S.w, S.h], format: 'rgb9e5ufloat', usage: TU.TEXTURE_BINDING | TU.COPY_DST }, S.w * S.h * 4)), paint = async s => { P.set({ sky_rows: [s.h, s.lamp || 0], sky_scale: s.scale, pane: s.pane || 0 }); device.queue.writeTexture({ texture: skyMap }, s.px || new Uint32Array(await s.blob.arrayBuffer()), { bytesPerRow: s.w * 4 }, [s.w, s.h + (s.lamp || 0)]); }; // as the eye sees it, below it as a lamp
  const maps = noise?.maps || [noise?.px || new Uint8Array([128, 128, 128, 255])], nw = noise?.w || noise?.n || 1, nh = noise?.h || nw, stains = keep(mem.texture({ label: 'stains', size: [nw, nh, maps.length], format: 'rgba8unorm', mipLevelCount: levels(nw), usage: TU.TEXTURE_BINDING | TU.COPY_DST | TU.RENDER_ATTACHMENT }, nw * nh * maps.length * 5.4)); // [large stains, grain, waves]
  const smudge = list.findIndex(t => t.set === 'smudge' && t.map === 'arh'), samplers = [device.createSampler({ magFilter: 'linear', minFilter: 'linear', addressModeU: 'repeat', addressModeV: 'clamp-to-edge' }), device.createSampler({ magFilter: 'linear', minFilter: 'linear', mipmapFilter: 'linear', addressModeU: 'repeat', addressModeV: 'repeat' })];
  P.set({ offices: head.dim.length, tex_size: pics.sizes, wet: head.wet || 0, sky_on: 1, pull: 1 }); if (head.app) P.set({ wear: head.wear, level_y: head.levels, seam: head.seam || [], smudge: smudge < 0 ? 0 : plan.handles[smudge] });
  const sun = (dir, e, radius = .004654) => { const on = Math.max(...e) > 0, l = Math.hypot(...dir) || 1, omc = 2 * Math.sin(radius / 2) ** 2, k = 1 / (Math.PI * Math.sin(radius) ** 2); P.set({ sun_dir: Array.from(dir, v => v / l), sun_omc: omc, sun_radiance: Array.from(e, v => v * k), sun_on: on ? 1 : 0 }); };
  const all = r => r.map((resource, binding) => ({ binding, resource })), bind = () => device.createBindGroup({ label: 'scene', layout: layouts[0], entries: all([{ buffer: uniform }, ...buffers.map(buffer => ({ buffer })), skyMap.createView(), samplers[0]]) }), show = () => device.createBindGroup({ label: 'pictures', layout: layouts[2], entries: all([samplers[1], stains.createView({ dimension: '2d-array' }), ...pics.data, ...pics.color]) });
  const cuts = cutList(textures, head.materials), masks = maskPlan(cuts);
  const self = { uniform, params: P, sun, depth: 0, stats: {}, get group() { return group ||= bind(); }, get pictures() { return pictures ||= show(); }, /** bytes in use of the four buffers */ size,
    async load() { for (const [i, t] of list.entries()) { pics.put(i, await pixels(textures, t), t.map === 'albedo'); await rest(t.size * t.size * 5.4); } const e = device.createCommandEncoder(), mips = nw > 1 && mipMaker(device); maps.forEach((px, i) => { device.queue.writeTexture({ texture: stains, origin: [0, 0, i] }, px, { bytesPerRow: nw * 4 }, [nw, nh]); if (mips) mips(e, stains, i, false); }); device.queue.submit([e.finish()]); },
    async put(i, at, bytes) { const end = at + bytes.byteLength; if (end > buffers[i].size) resize(i, end * 1.15); size[i] = Math.max(size[i], end); await write(i, at, bytes); },
    /** all pieces are there: what has been set aside for nothing is given back, buffer after buffer; the masks of the cut-out pictures find their place behind the nodes */
    async trim() {
      const first = Math.ceil(size[0] / 16); if (masks.blocks) { size[0] = (first + masks.blocks) * 16; if (size[0] > buffers[0].size) resize(0, size[0]); } P.set({ at_masks: first });
      for (const i of [0, 1, 2]) if (buffers[i].size > size[i] * 1.06 + 65536) { resize(i, size[i]); await breathe(); }
      if (masks.blocks) drawMasks(device, buffers[0], first, cuts.map(c => { const h = plan.handles[c.index] - 1; return { view: pics.data[h >> 12], size: c.size, layer: h & 4095, place: masks.at.get(c.set), least: c.least }; }));
    },
    /** tables: of build.js; other sky, sun or dimmers come the same way */
    async light({ sky: k, data, layout: L, lamps, mirrors }) {
      const more = head.app ? head.app.byteLength : 0, bytes = data.byteLength + more; if (!buffers[3] || bytes > buffers[3].size) resize(3, bytes * (buffers[3] ? 1.1 : 1) + 4096); const at = buffers[3].size - more & ~15; size[3] = bytes; // the rows of the app stand at the end
      if (more) device.queue.writeBuffer(buffers[3], at, head.app); await write(3, 0, data); P.set(Object.fromEntries(PARTS.map((n, i) => [n, L[i]]))).set({ root: L[24], lamps: head.lamps, lights: lamps, at_app: more ? at / 16 : 0 }); self.depth = L[25]; if (mirrors !== undefined) P.set({ mirrors }); if (k) { await paint(k); sun(k.sunDir, k.sunE); }
    },
    /** writes the parameters; call after every change */ flush() { device.queue.writeBuffer(uniform, 0, P.data); },
    dispose() { own.slice().forEach(lose); } };
  return self;
}
/** everything in one go, builder and graphics card in the same thread (tests) */
export async function loadScene(card, module, pack, build) { const s = createScene(card, pack); await s.load(); const b = await build(module, pack, s.put); await s.trim(); await s.light({ ...b.tables(), mirrors: b.stats.mirrors, sky: pack.sky }); s.stats = b.stats; return { scene: s, built: b }; }
