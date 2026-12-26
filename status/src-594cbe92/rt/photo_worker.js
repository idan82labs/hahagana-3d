// One path tracer (Tracer in engine/crates/rt-wasm/src/photo.rs), normally in a module worker; several of them share the samples of a picture, photo.js adds them up.
// Where workers are not allowed, photo.js imports this file and calls OPS itself.
import init, { Tracer } from '../../assets/rt-a1c738ce/rt_photo.js';

let T = null, wasm = null;
const F = a => (a instanceof Float32Array ? a : new Float32Array(a));
export const OPS = {
  async init({ module }) { wasm = await init({ module_or_path: module }); },
  /** head, blob: result of pack() in photo_scene.js; the blob is read piece by piece, so that no worker holds a second copy of the scene */
  async scene({ head, blob }) {
    T?.free(); T = new Tracer(head.materials); T.set_rows(head.rows); for (const [r, v] of head.glass) T.set_glass(r, F(v)); if (head.hidden) T.add_texture('hidden', 'albedo', 1, 1, new Uint8Array(4));
    const ids = [], last = head.chunks.length - 1; for (const [c, [a, b]] of head.chunks.entries()) {
      const m = await blob.slice(a, b).arrayBuffer(), f32 = q => new Float32Array(m, q[0] * 4, q[1]), u32 = q => new Uint32Array(m, q[0] * 4, q[1]);
      head.meshes.forEach((q, i) => { if (c === last) T.add_instances(ids[i], f32(q.x)); else if (q.c === c) ids[i] = T.add_mesh(u32(q.v), u32(q.t), new Uint16Array(m, q.m[0] * 4, q.m[1]), f32(q.p)); });
    }
  },
  /** textures: { list: [{ set, map, size, cut, at }], blob } with `at` = first byte of the picture; sky: { w, h, lamp, scale, pane, blob, sunDir, sunE } (see photo_images.js; lamp: rows of the second picture, which surfaces are lit by; pane: how much of that one panes mirror); noise: { n, px } = macroNoise(n, n) of render/mat_textures.js. Everything the picture needs, in one go */
  async load({ head, blob, textures, sky, noise, merge = false }) {
    await OPS.scene({ head, blob }); const bring = async cut => { for (const t of textures?.list || []) if (!!t.cut === cut) T.add_texture(t.set, t.map, t.size, t.size, new Uint8Array(await textures.blob.slice(t.at, t.at + t.size * t.size * 4).arrayBuffer())); };
    await bring(true); T.make(merge); await bring(false); T.textures_done(); // cut-out textures decide about the shape of the triangles, all others may follow
    if (noise) T.set_look(noise.n, noise.px, head.wet || 0); // stains, tiling without repeats, rain
    const px = new Uint32Array(await sky.blob.arrayBuffer()), n = sky.w * sky.h; T.set_sky(sky.w, sky.h, px.subarray(0, n), sky.scale, F(sky.sunDir), F(sky.sunE)); if (sky.lamp) T.set_lamp_sky?.(sky.w, sky.lamp, px.subarray(n), sky.scale, sky.pane || 0); T.set_lamps(F(head.lamps), F(head.dim)); return OPS.stats();
  },
  /** different triangles, triangles with copies, bytes of the hierarchies, lamps, bytes of the textures, bytes of this worker */
  stats: () => [...T.stats(), wasm.memory.buffer.byteLength],
  view({ world, proj, w, h, aperture = 0, focus = 10, split = true, bounces = 8, clamp = 0, roulette = 0 }) { T.set_view(F(world), F(proj), w, h, aperture, focus, split); T.set_quality(bounces, clamp, roulette); },
  /** sums of the samples first .. first + count of a rectangle, 19 numbers per pixel */
  tile({ x0, y0, x1, y1, div, first, count, log2 }) { return T.tile(x0, y0, x1, y1, div, first, count, log2); },
  /** mean of a block of sums, denoised if radius > 0: 8 numbers per pixel of `crop` */
  finish({ x, y, w, h, div, film, crop, radius, passes }) { return T.finish(x, y, w, h, div, film, new Uint32Array(crop), radius, passes); },
  free() { T?.free(); T = null; },
};

if (typeof window === 'undefined' && typeof self !== 'undefined' && typeof self.postMessage === 'function') self.onmessage = async ({ data: m }) => {
  const t = performance.now(); try { const out = await OPS[m.op]?.(m); self.postMessage({ id: m.id, out, ms: performance.now() - t }, out?.buffer ? [out.buffer] : []); } catch (e) { self.postMessage({ id: m.id, error: String(e?.stack || e) }); }
};
