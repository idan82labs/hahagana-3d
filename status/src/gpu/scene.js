// The packed scene (src/rt/photo_scene.js, photo_images.js) on the graphics card. The hierarchy and all tables come from the crate rt-gpu; this file reads the pack piece by piece, uploads and keeps the uniform block.
import { layoutOf, block } from './params.js'; import { scene as sceneCode } from './wgsl/scene.wgsl.js'; import { ARRAYS, arrange, createArrays, mipMaker, levels } from './pictures.js';
export const LAYOUT = layoutOf(sceneCode({ arrays: ARRAYS }), 'Params');
const PARTS = ['at_lobes', 'at_rows', 'at_glass', 'at_insts', 'at_entries', 'at_panes', 'at_mirrors', 'at_dim', 'at_lnodes', 'at_lights', 'at_lslots', 'at_env'], F = a => (a instanceof Float32Array ? a : new Float32Array(a)), STEP = 8 * 1048576;
/** means that the surface model needs: luminance of a colour picture, roughness of the other kind */
const toLinear = Float32Array.from({ length: 256 }, (_, i) => { const x = i / 255; return x <= .04045 ? x / 12.92 : ((x + .055) / 1.055) ** 2.4; });
export function meanOf(px, color) { let s = 0, n = 0; const step = Math.max(1, Math.floor(px.length / 4 / 65536)) * 4; for (let i = 0; i < px.length; i += step, n++) s += color ? .2126 * toLinear[px[i]] + .7152 * toLinear[px[i + 1]] + .0722 * toLinear[px[i + 2]] : px[i + 1] / 255; return s / n; }

export function sceneLayout(device) {
  const C = GPUShaderStage.COMPUTE, ro = { type: 'read-only-storage' }; return device.createBindGroupLayout({ label: 'scene', entries: [{ binding: 0, visibility: C, buffer: { type: 'uniform' } }, ...[1, 2, 3, 4].map(binding => ({ binding, visibility: C, buffer: ro })), { binding: 5, visibility: C, texture: {} }, { binding: 6, visibility: C, sampler: {} }, { binding: 7, visibility: C, sampler: {} }, { binding: 8, visibility: C, texture: {} }, ...Array.from({ length: ARRAYS * 2 }, (_, i) => ({ binding: 9 + i, visibility: C, texture: { viewDimension: '2d-array' } }))] });
}
/** lib: the rt_gpu module after init, memory: its WebAssembly.Memory. breathe(): awaited between pieces, so that uploads do not block the picture */
export async function createScene({ device, mem, layout, lib, memory, breathe = async () => {} }, { head, blob, textures = { list: [] }, sky, noise }) {
  const T = { t0: performance.now() }, b = new lib.Builder(head.materials), U = GPUBufferUsage, own = [], keep = r => (own.push(r), r); b.set_rows(head.rows); for (const [r, v] of head.glass) b.set_glass(r, F(v));
  const list = textures.list, plan = arrange(list), pics = createArrays(device, { texture: (d, n) => keep(mem.texture(d, n)) }, plan), sets = new Map();
  for (const [i, t] of list.entries()) { const px = t.px || new Uint8Array(await textures.blob.slice(t.at, t.at + t.size * t.size * 4).arrayBuffer()); pics.put(i, px, t.map === 'albedo'); const s = sets.get(t.set) || { albedo: 0, normal: 0, arh: 0, lum: 1, rough: .5 }; s[t.map] = plan.handles[i]; if (t.map === 'albedo') s.lum = meanOf(px, true); if (t.map === 'arh') s.rough = meanOf(px, false); sets.set(t.set, s); await breathe(); }
  if (head.hidden) b.set_pictures('hidden', 0xffffffff, 0, 0, 1, .5);
  for (const [name, s] of sets) b.set_pictures(name, s.albedo, s.normal, s.arh, s.lum, s.rough); T.pictures = performance.now();
  const ids = [], last = head.chunks.length - 1; for (const [c, [from, to]] of head.chunks.entries()) {
    const m = await blob.slice(from, to).arrayBuffer(), f32 = q => (q ? new Float32Array(m, q[0] * 4, q[1]) : new Float32Array(0)), u32 = q => new Uint32Array(m, q[0] * 4, q[1]);
    head.meshes.forEach((q, i) => { if (c === last) b.add_instances(ids[i], f32(q.x)); else if (q.c === c) ids[i] = b.add_mesh(u32(q.v), u32(q.t), new Uint16Array(m, q.m[0] * 4, q.m[1]), f32(q.p), f32(q.l)); }); await breathe();
  }
  T.read = performance.now(); b.make(head.dim.length); T.made = performance.now(); b.set_sky(sky.w, sky.h, sky.px || new Uint32Array(await sky.blob.arrayBuffer()), sky.scale); b.set_lamps(F(head.lamps), F(head.dim)); T.lit = performance.now();
  const buffers = []; for (let i = 0; i < 4; i++) { // straight from the module's memory, in steps
    const [ptr, size] = b.buffer(i), g = keep(mem.buffer(size, U.STORAGE | U.COPY_DST, ['nodes', 'triangles', 'records', 'tables'][i])); for (let o = 0; o < size; o += STEP) { device.queue.writeBuffer(g, o, memory.buffer, ptr + o, Math.min(STEP, size - o)); await breathe(); }
    b.drop_buffer(i); buffers.push(g);
  }
  const TU = GPUTextureUsage, skyMap = keep(mem.texture({ label: 'sky', size: [sky.w, sky.h], format: 'rgb9e5ufloat', usage: TU.TEXTURE_BINDING | TU.COPY_DST }, sky.w * sky.h * 4)), putSky = px => device.queue.writeTexture({ texture: skyMap }, px, { bytesPerRow: sky.w * 4 }, [sky.w, sky.h]); putSky(sky.px || new Uint32Array(await sky.blob.arrayBuffer()));
  const n = noise?.n || 1, stains = keep(mem.texture({ label: 'stains', size: [n, n, 1], format: 'rgba8unorm', mipLevelCount: levels(n), usage: TU.TEXTURE_BINDING | TU.COPY_DST | TU.RENDER_ATTACHMENT }, n * n * 5.4)); device.queue.writeTexture({ texture: stains }, noise?.px || new Uint8Array([128, 128, 128, 255]), { bytesPerRow: n * 4 }, [n, n]); if (n > 1) { const e = device.createCommandEncoder(); mipMaker(device)(e, stains, 0, false); device.queue.submit([e.finish()]); }
  const L = b.layout(), P = block(LAYOUT), stats = b.stats(), uniform = keep(mem.buffer(LAYOUT.words * 4, U.UNIFORM | U.COPY_DST, 'parameters'));
  P.set(Object.fromEntries(PARTS.map((k, i) => [k, L[i]]))).set({ root: L[24], offices: head.dim.length, lamps: head.lamps, lights: stats[4], mirrors: stats[5], tex_size: pics.sizes, wet: head.wet || 0, sky_scale: sky.scale, sky_on: 1 });
  const sun = (dir, e, radius = .004654) => { const on = Math.max(...e) > 0, l = Math.hypot(...dir) || 1, omc = 2 * Math.sin(radius / 2) ** 2, k = 1 / (Math.PI * Math.sin(radius) ** 2); P.set({ sun_dir: Array.from(dir, v => v / l), sun_omc: omc, sun_radiance: Array.from(e, v => v * k), sun_on: on ? 1 : 0 }); }; sun(sky.sunDir, sky.sunE);
  const group = device.createBindGroup({ label: 'scene', layout, entries: [{ binding: 0, resource: { buffer: uniform } }, ...buffers.map((buffer, i) => ({ binding: 1 + i, resource: { buffer } })), { binding: 5, resource: skyMap.createView() }, { binding: 6, resource: device.createSampler({ magFilter: 'linear', minFilter: 'linear', addressModeU: 'repeat', addressModeV: 'clamp-to-edge' }) }, { binding: 7, resource: device.createSampler({ magFilter: 'linear', minFilter: 'linear', mipmapFilter: 'linear', addressModeU: 'repeat', addressModeV: 'repeat' }) }, { binding: 8, resource: stains.createView() }, ...pics.data.map((v, i) => ({ binding: 9 + i, resource: v })), ...pics.color.map((v, i) => ({ binding: 9 + ARRAYS + i, resource: v }))] });
  T.done = performance.now(); return { group, params: P, sun, depth: L[25], stats: { triangles: stats[0], copies: stats[1], nodes: stats[2], depth: stats[3], lamps: stats[4], mirrors: stats[5], ms: { pictures: T.pictures - T.t0, read: T.read - T.pictures, build: T.made - T.read, light: T.lit - T.made, upload: T.done - T.lit } }, bounds: Array.from(stats.slice(6)),
    /** writes the parameters; call after every change */
    flush() { device.queue.writeBuffer(uniform, 0, P.data); },
    /** dimmers: only the tables of the lamps change */
    lamps(channels, dim) { b.set_lamps(F(channels), F(dim)); const [ptr, size] = b.buffer(3), a = L[7] * 16; device.queue.writeBuffer(buffers[3], a, memory.buffer, ptr + a, size - a); P.set({ lamps: channels }); },
    dispose() { b.free(); own.forEach(r => mem.drop(r)); } };
}
