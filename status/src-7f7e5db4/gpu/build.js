// Processor side of a scene: the pack of src/rt/photo_scene.js and its pictures -> hierarchies, lists of lamps and tables, ready for the graphics card. Everything heavy happens in the crate rt-gpu
// (engine/crates/rt-gpu). Runs in a thread of its own (builder.js); tests call it directly.
import { arrange, ARRAYS } from './pictures.js';
export const BUFFERS = ['nodes', 'triangles', 'records', 'tables'];
const F = a => (a instanceof Float32Array ? a : new Float32Array(a)), toLinear = Float32Array.from({ length: 256 }, (_, i) => { const x = i / 255; return x <= .04045 ? x / 12.92 : ((x + .055) / 1.055) ** 2.4; });
/** luminance of a colour picture, roughness of the other kind: means that the surface model needs */
export function meanOf(px, color) { let s = 0, n = 0; const step = Math.max(1, Math.floor(px.length / 4 / 65536)) * 4; for (let i = 0; i < px.length; i += step, n++) s += color ? .2126 * toLinear[px[i]] + .7152 * toLinear[px[i + 1]] + .0722 * toLinear[px[i + 2]] : px[i + 1] / 255; return s / n; }
/** what surfaces are lit by: the second picture of the sky (rt/photo_images.js skyBands), or the only one */
const lampOf = async s => { const px = s.px || new Uint32Array(await s.blob.arrayBuffer()), l = s.lamp || 0; return [s.w, l || s.h, l ? px.subarray(s.w * s.h) : px, s.scale]; };
export const pixels = async (textures, t) => t.px || new Uint8Array(await textures.blob.slice(t.at, t.at + t.size * t.size * 4).arrayBuffer());

/** lib: the module rt_gpu after init, memory: its WebAssembly.Memory. -> { buffer(i) -> bytes in the module's memory, layout, stats, light({ sky, lamps, dim }) -> { at, data }, free } */
export async function build({ lib, memory }, { head, blob, textures = { list: [] }, sky }) {
  // rt-core sorts its table of materials by name; the rows of the app are addressed by the number in that table
  const T = { start: performance.now() }, b = new lib.Builder(head.materials); b.set_rows(head.rows); if (head.app) { const r = head.rows.split('\n'); if (r.some((n, i) => i && n <= r[i - 1])) throw new Error('rows of the app out of order'); } for (const [r, v] of head.glass) b.set_glass(r, F(v));
  const plan = arrange(textures.list), sets = new Map(); for (const [i, t] of textures.list.entries()) { const s = sets.get(t.set) || { albedo: 0, normal: 0, arh: 0, lum: 1, rough: .5 }, color = t.map === 'albedo'; s[t.map] = plan.handles[i] + (color ? ARRAYS << 12 : 0); if (t.map !== 'normal') s[color ? 'lum' : 'rough'] = meanOf(await pixels(textures, t), color); sets.set(t.set, s); }
  if (head.hidden) b.set_pictures('hidden', 0xffffffff, 0, 0, 1, .5); for (const [name, s] of sets) b.set_pictures(name, s.albedo, s.normal, s.arh, s.lum, s.rough);
  const ids = [], last = head.chunks.length - 1; for (const [c, [from, to]] of head.chunks.entries()) {
    const m = await blob.slice(from, to).arrayBuffer(), f32 = q => (q ? new Float32Array(m, q[0] * 4, q[1]) : new Float32Array(0)), u32 = q => new Uint32Array(m, q[0] * 4, q[1]);
    head.meshes.forEach((q, i) => { if (c === last) b.add_instances(ids[i], f32(q.x)); else if (q.c === c) ids[i] = b.add_mesh(u32(q.v), u32(q.t), new Uint16Array(m, q.m[0] * 4, q.m[1]), f32(q.p), f32(q.l)); });
  }
  T.read = performance.now(); b.make(head.dim.length, !!head.app); T.made = performance.now(); b.set_sky(...await lampOf(sky)); b.set_lamps(F(head.lamps), F(head.dim), F(head.tint || [])); T.lit = performance.now();
  const s = b.stats(), L = Array.from(b.layout()), view = i => { const [ptr, size] = b.buffer(i); return new Uint8Array(memory.buffer, ptr, size); };
  return { layout: L, buffer: view, drop: i => b.drop_buffer(i), stats: { triangles: s[0], copies: s[1], nodes: s[2], depth: s[3], lamps: s[4], mirrors: s[5], bounds: Array.from(s.slice(6)), ms: { read: T.read - T.start, build: T.made - T.read, light: T.lit - T.made } },
    /** other sky, other dimmers: only the last part of the tables changes. sky may be missing */
    async light({ sky: k, lamps, dim, tint = [] }) { if (k) b.set_sky(...await lampOf(k)); b.set_lamps(F(lamps), F(dim), F(tint)); const at = L[7] * 16; return { at, data: view(3).subarray(at) }; }, free() { b.free(); } };
}
