// Rust (engine/crates/status-core) on a thread of its own, for work that no frame waits for. Started by native.js; where no worker can run, that file imports this one and calls OPS itself.
// No imports: in a sandboxed frame the worker is made from the text of this file.
let fn = null, maps = 0; const MAP = 768 * 512 * 4, dirty = new Set(), floors = [];
const view = (T, at, n) => new T(fn.memory.buffer, at, n);
/** f(addresses of copies of the arrays in the memory of the module) */
const lend = (arrays, f) => { const at = arrays.map(a => { if (!a.length) return 0; const p = fn.room(a.byteLength); view(a.constructor, p, a.length).set(a); return p; }), r = f(...at); arrays.forEach((a, i) => at[i] && fn.drop_room(at[i], a.byteLength)); return r; };
/** n bytes that f writes to an address */
const made = (n, f) => { const p = fn.room(n); f(p); const out = view(Uint8Array, p, n).slice(); fn.drop_room(p, n); return out; };

export const OPS = {
  async init({ module }) { fn = (await WebAssembly.instantiate(module)).exports; maps = fn.maps_new(); },
  /** tables of render/mat_textures.js, RGBA8: macroNoise(w, h), gritNoise(w, h), waveNoise(w, h), macroNoise(n, n) */
  noise: ({ w, h, n }) => [made(w * h * 4, p => fn.macro_noise(p, w, h, n)), made(w * h * 4, p => fn.grit_noise(p, w, h, 3)), made(w * h * 4, p => fn.wave_noise(p, w, h)), made(n * n * 4, p => fn.macro_noise(p, n, n, n))],

  // ---- render/mat_maps.js: heights and shade of what stands on the floors, painted from top views of the models. The layers stay here until they are fetched
  /** model i; views: [[positions, index] …], y up; hx, hz: half width and depth of its plan, top: height; what: 1 heights | 2 shade (`margin`, `density`) */
  model({ i, views, hx, hz, top, margin, density, what }) { for (const [p, q] of views) lend([p, q], (a, b) => fn.maps_mesh(maps, a, p.length, b, q.length, q.BYTES_PER_ELEMENT)); fn.maps_model(maps, i, hx, hz, top, margin, density, what); },
  /** 64 x 64 noise in the free channel of layer 5 */
  tile({ px }) { lend([px], p => fn.maps_tile(maps, p)); dirty.add(5); },
  /** things: 9 numbers each (`Thing` in maps.rs), walls: 4 each. true: something stands there */
  paint({ level, things, walls }) { const r = lend([things, walls], (a, b) => fn.maps_paint(maps, level, a, things.length / 9, b, walls.length / 4)); dirty.add(r & 255).add(r >> 8 & 255); return !!(r >> 16); },
  /** render/mat_light.js: lamps of a level (todo: { points, index | null, rgb } = luminous faces, { lamps } = 6 numbers each) added to its map -> px: all mips, H: mean height, sums: light in the rooms `polys` */
  ceiling({ level, todo, polys }) {
    const f = floors[level] ??= fn.ceil_new(), e = fn.room(32); for (const { points, index, rgb, lamps } of todo) if (lamps) lend([Float64Array.from(lamps)], a => fn.ceil_lamps(f, a, lamps.length / 6)); else lend([points, Uint32Array.from(index || [])], (a, b) => fn.ceil_faces(f, a, points.length / 3, b, index ? index.length : 0, ...rgb));
    const at = fn.ceil_pack(f, e); let n = 1, w = 512, h = 320; while (w > 1 || h > 1) { n += w * h; w = Math.max(1, w >> 1); h = Math.max(1, h >> 1); }
    const out = { H: view(Float64Array, e, 1)[0], px: view(Uint32Array, at, n).slice(), sums: polys.map(p => lend([p], a => { fn.ceil_room(f, a, p.length / 2, e); return [...view(Float64Array, e, 3)]; })) }; fn.drop_room(e, 32); return out;
  },

  // ---- world/lib/coarse.js. arrays: [[values, numbers per vertex] …], place: which of them are the positions, rows: [which has the rows of the materials, first one], runs: [[first, last] …] of the index
  coarse({ index, arrays, place, rows, bright, runs, t, limit }) {
    return lend([Uint32Array.from(index), bright, ...arrays.map(a => a[0])], (I, B, ...at) => runs.map(([a, b]) => {
      const nv = arrays[place][0].length / 3, e = fn.room(20), c = fn.coarse_new(at[place], nv, I + a * 4, b - a, rows ? at[rows[0]] + rows[1] * 2 : 0, rows ? arrays[rows[0]][1] : 0, B, bright.length, t, limit, e), [n, , P, ni, J] = view(Uint32Array, e, 5);
      const out = arrays.map(([A, s], i) => { const w = s * A.BYTES_PER_ELEMENT; return i === place ? view(Float32Array, P, n * 3).slice() : new A.constructor(made(n * w, p => fn.coarse_pick(c, at[i], w, p)).buffer); }), r = { index: view(Uint32Array, J, ni).slice(), arrays: out, n }; fn.coarse_free(c); fn.drop_room(e, 20); return r;
    }));
  },

  /** what has changed since the last call: [[layer, RGBA8] …] */
  layers() { const out = [...dirty].map(l => { const at = fn.maps_layer(maps, l); return [l, view(Uint8Array, at, MAP).slice()]; }); dirty.clear(); return out; },
};

const buffers = o => (o?.buffer ? [o.buffer] : o && typeof o === 'object' ? Object.values(o).flatMap(buffers) : []);
if (typeof window === 'undefined' && typeof self !== 'undefined') self.onmessage = async ({ data: m }) => { const t = performance.now(); try { const out = await OPS[m.op]?.(m); self.postMessage({ id: m.id, out, ms: performance.now() - t }, buffers(out)); } catch (e) { self.postMessage({ id: m.id, error: String(e?.stack || e) }); } };
