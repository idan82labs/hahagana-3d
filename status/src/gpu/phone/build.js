// Processor side of a scene: meshes, materials, lamps and the sky -> hierarchies, lists of lamps and tables, ready for the graphics card. Everything heavy happens in the crate rt-gpu (engine/crates/rt-gpu), mesh by mesh: what is
// finished is handed over at once, so that the memory of this side stays small. Runs in a thread of its own (builder.js); tests call it directly.
//   createBuild(…) -> { rows(more materials), await mesh(one mesh with its copies), sets(where the pictures are), await end(), tables(), await light(…), free() }        build(…): a whole stored scene at once, for tests
import { arrange, ARRAYS } from './pictures.js'; import { maskPlan, cutsOf } from './masks.js';
export const BUFFERS = ['nodes', 'triangles', 'records', 'tables'];
const STEP = 4 * 1048576, F = a => (a instanceof Float32Array ? a : new Float32Array(a)), toLinear = Float32Array.from({ length: 256 }, (_, i) => { const x = i / 255; return x <= .04045 ? x / 12.92 : ((x + .055) / 1.055) ** 2.4; });
/** luminance of a colour picture, roughness of the other kind: means that the surface model needs */
export function meanOf(px, color) { let s = 0, n = 0; const step = Math.max(1, Math.floor(px.length / 4 / 65536)) * 4; for (let i = 0; i < px.length; i += step, n++) s += color ? .2126 * toLinear[px[i]] + .7152 * toLinear[px[i + 1]] + .0722 * toLinear[px[i + 2]] : px[i + 1] / 255; return s / n; }
/** what surfaces are lit by: the second picture of the sky (rt/photo_images.js skyBands), or the only one */
const lampOf = async s => { if (s.only) return [s.w, s.lamp, s.only, s.scale]; /* these rows alone */ const px = s.px || new Uint32Array(await s.blob.arrayBuffer()), l = s.lamp || 0; return [s.w, l || s.h, l ? px.subarray(s.w * s.h) : px, s.scale]; };
export const pixels = async (textures, t) => t.px || new Uint8Array(await textures.blob.slice(t.at, t.at + t.size * t.size * 4).arrayBuffer());
/** cut-out pictures among them in the order of their masks */
export const cutList = (textures, materials) => { const cuts = cutsOf(materials); return textures.list.filter(t => t.map === 'albedo' && cuts.has(t.set)).map(t => ({ set: t.set, size: t.size, least: cuts.get(t.set), index: textures.list.indexOf(t) })); };
/** pictures that are ours alone (pictures.js) -> list for sets(): { set, albedo, normal, arh (places), lum, rough (means), mask (masks.js) } */
export async function setsOf(textures, materials) {
  const plan = arrange(textures.list), masks = maskPlan(cutList(textures, materials)).codes, sets = new Map(); for (const [i, t] of textures.list.entries()) { let s = sets.get(t.set); if (!s) sets.set(t.set, s = { set: t.set, albedo: 0, normal: 0, arh: 0, lum: 1, rough: .5, mask: masks.get(t.set) || 0 }); const color = t.map === 'albedo'; s[t.map] = plan.handles[i] + (color ? ARRAYS << 12 : 0); if (t.map !== 'normal') s[color ? 'lum' : 'rough'] = meanOf(await pixels(textures, t), color); } return [...sets.values()];
}

/** lib: the module rt_gpu after init, memory: its WebAssembly.Memory; eye, limits: { lamps: so many are sampled, edge: longer sides of lamps are divided, in metres }, offices: how many dimmers, app: with the rows of the real-time renderer.
 *  emit(i, at, bytes) takes a piece of buffer i (0 nodes, 1 triangles, 2 records) that begins at byte `at`; the bytes lie in the module's memory and are gone afterwards, it may be awaited */
export function createBuild({ lib, memory }, { eye = [0, 0, 0], limits = {}, offices, app = false }, emit) {
  const T = { start: performance.now(), add: 0, emit: 0 }, b = new lib.Builder(); b.set_limits(limits.lamps || 0xffffffff, F(eye), limits.edge || 1.5); let top = 0;
  const view = i => { const [ptr, size, at] = b.buffer(i); return [at, new Uint8Array(memory.buffer, ptr, size)]; }, flush = async () => { const t = performance.now(); for (const i of [0, 1, 2]) { const [at, bytes] = view(i); if (bytes.length) await emit(i, at, bytes); } b.take(); T.emit += performance.now() - t; };
  const self = { /** materials: text, names: one per line, glass: [[row, numbers]] */ rows({ materials, names, glass = [] }) { b.add_rows(materials, names); for (const [r, v] of glass) b.set_glass(r, F(v)); }, sets(list) { for (const s of list) b.set_pictures(s.set, s.albedo, s.normal, s.arh, s.lum, s.rough, s.mask || 0); },
    /** arrays as in Builder::add_mesh */ async mesh({ verts, tris, mats, panes, copies }) { const t = performance.now(); b.add_mesh(verts, tris, mats, F(panes || []), F(copies)); T.add += performance.now() - t; if (b.pending() > STEP) await flush(); },
    /** all meshes and pictures are there */ async end() { const t = performance.now(); b.make(offices, app); T.upper = performance.now() - t; await flush(); return self.stats; },
    /** sky, dimmers of the lamp channels and of the offices, colours of the lamps; the sky may be missing if it has not changed -> tables() */
    async light({ sky, lamps, dim, tint }) { const t = performance.now(); if (sky) b.set_sky(...await lampOf(sky)); b.set_lamps(F(lamps), F(dim), F(tint || [])); T.lamps = performance.now() - t; return self.tables(); }, tables: () => ({ data: view(3)[1], layout: Array.from(b.layout()), lamps: b.stats()[4] }),
    get stats() { const s = b.stats(); return { triangles: s[0], copies: s[1], nodes: s[2], depth: s[3], lamps: s[4], mirrors: s[5], words: s[6], pieces: s[7], bounds: Array.from(s.slice(8)), ms: { add: T.add, emit: T.emit, upper: T.upper, lamps: T.lamps, all: performance.now() - T.start } }; }, free() { b.free(); } };
  return self;
}
/** a scene in the form of rt/photo_scene.js (pack): head and a blob with the meshes */
export async function build(module, { head, blob, textures = { list: [] }, sky, eye, limits }, emit) {
  const b = createBuild(module, { eye, limits, offices: head.dim.length, app: !!head.app }, emit); b.rows({ materials: head.materials, names: head.rows, glass: head.glass }); b.sets(await setsOf(textures, head.materials));
  const chunk = async c => blob.slice(...head.chunks[c]).arrayBuffer(), f32 = (m, q) => (q ? new Float32Array(m, q[0] * 4, q[1]) : []), u32 = (m, q) => new Uint32Array(m, q[0] * 4, q[1]), last = head.chunks.length - 1, copies = await chunk(last); // where everything stands is written behind the meshes
  for (let c = 0; c < last || c === 0; c++) { const m = await chunk(c); for (const q of head.meshes) if (q.c === c) await b.mesh({ verts: u32(m, q.v), tris: u32(m, q.t), mats: new Uint16Array(m, q.m[0] * 4, q.m[1]), panes: f32(m, q.p), copies: f32(copies, q.x) }); }
  await b.end(); await b.light({ sky, lamps: head.lamps, dim: head.dim, tint: head.tint }); return b;
}
