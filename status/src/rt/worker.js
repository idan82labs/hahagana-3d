// Builds hierarchies with the Rust engine (RtBuilder in engine/crates/rt-wasm/src/bind.rs), normally as a module worker. Where workers are not allowed,
// builder.js imports this file and calls OPS itself.
//   part = { position, index, ids (interleaved material row + office word), uv, color, material (row if there are no ids) }, arrays as in render/mat_geometry.js
import init, { RtBuilder } from '../../assets/rt/rt_wasm.js';
import { reduce, prune, triangles } from './reduce.js';
import { FOLIAGE, PAINT, PAINT_ROW } from './flags.js';

const F = new Float32Array(), I = new Uint32Array(), S = new Uint16Array(), B = new Uint8Array(), things = new Map(), coarse = new Map(), DETAIL = [400, 150, 60, 20]; // things: key -> parts, coarse: key -> [{ parts, n: triangles } …] from fine to coarse
let flags = B, swap = null; // swap: { rows, data } = replacement row of every material for every palette (uPaletteTex)
const u32 = a => (a instanceof Uint32Array ? a : new Uint32Array(a)), leaf = p => !!(flags[p.ids ? p.ids[0] : p.material || 0] & FOLIAGE);

function add(b, p, e, offices) {
  const n = p.position.length / 3, index = e.index ? u32(e.index) : p.index ? u32(p.index) : Uint32Array.from({ length: n }, (_, i) => i), paint = e.paint ?? -1; let mat = S, office = S, one = p.material || 0; if (!index.length) return;
  const row = (r, o) => { const pal = offices ? offices[o & 32767] ?? 255 : 255; if (swap && pal * swap.rows + r < swap.data.length) { const q = swap.data[pal * swap.rows + r]; if (q >= 0) r = q; } return paint >= 0 && flags[r] & PAINT ? PAINT_ROW + (paint & 7) : r; };
  if (p.ids) { mat = new Uint16Array(n); office = new Uint16Array(n); for (let i = 0; i < n; i++) { let o = p.ids[2 * i + 1]; if (e.word !== undefined) o = e.word; else if (o & 32767 && e.officeAdd) o += e.officeAdd; mat[i] = row(p.ids[2 * i], o); office[i] = o; } }
  else { one = row(one, e.word || 0); if (e.word !== undefined) office = new Uint16Array(n).fill(e.word); }
  const M = e.matrices, own = e.seeds && p.color && leaf(p) ? new Uint8Array(p.color.length) : null; // every plant gets its own shade, as the instanced ones have
  for (let k = 0, c = M ? M.length / 16 : 1; k < c; k++) {
    if (own) { const j = e.seeds[k] - .5, t = [1 + j * .28, 1 + j * .16, 1 + j * .1]; for (let i = 0; i < own.length; i++) own[i] = i % 4 < 3 ? Math.min(255, p.color[i] * t[i % 4]) : p.color[i]; }
    b.add(p.position, index, mat, p.uv || F, own || p.color || B, office, M ? M.subarray(k * 16, k * 16 + 16) : F, one);
  }
}

const count = list => list.reduce((s, p) => s + triangles(p), 0);
function versions(key) {
  let v = coarse.get(key); if (v) return v; const parts = things.get(key) || [], full = count(parts); v = [{ parts, n: full }]; for (const d of DETAIL) if (d < full * .75) { const q = reduce(parts, d, leaf), n = count(q); if (n < v[v.length - 1].n) v.push({ parts: q, n }); }
  coarse.set(key, v); return v;
}
/** copies of things, `budget` triangles in total: every copy gets the version that its weight deserves. data: 12 numbers per copy = thing, x, y, z, yaw (rad), scale x y z, weight, seed, paint, office word | -1 */
function spread({ keys, data, budget }) {
  const n = data.length / 12, V = keys.map(versions), pick = (i, k) => { const v = V[data[i * 12]], w = data[i * 12 + 8] * k * 1.4; let j = 0; while (j < v.length - 1 && v[j].n > w) j++; return j; }, total = k => { let t = 0; for (let i = 0; i < n; i++) t += V[data[i * 12]][pick(i, k)].n; return t; };
  let lo = 0, hi = 1e9; if (total(hi) <= budget) lo = hi; else for (let r = 0; r < 28; r++) { const k = lo ? Math.sqrt(lo * hi) : hi / 100; if (total(k) > budget) hi = k; else lo = k; if (lo && hi < lo * 1.04) break; if (!lo && hi < 1e-6) break; }
  const groups = new Map(); for (let i = 0; i < n; i++) {
    const [t, x, y, z, a, sx, sy, sz, , seed, paint, word] = data.subarray(i * 12, i * 12 + 12), j = pick(i, lo), key = `${t} ${j} ${paint} ${word}`; let g = groups.get(key); if (!g) groups.set(key, g = { parts: V[t][j].parts, paint, word: word < 0 ? undefined : word, m: [], seeds: [] });
    const c = Math.cos(a), s = Math.sin(a); g.m.push(c * sx, 0, -s * sx, 0, 0, sy, 0, 0, s * sz, 0, c * sz, 0, x, y, z, 1); g.seeds.push(seed);
  }
  return [...groups.values()].map(({ m, ...g }) => ({ ...g, matrices: new Float32Array(m) }));
}

export const OPS = {
  async init(m) { await init({ module_or_path: m.module }); },
  /** per material row, see RtBuilder.new; palettes for `offices` of a build */
  tables(m) { if (m.flags) flags = m.flags; if (m.swap) swap = m.swap; },
  /** things: [[key, parts]]; tiny: loose pieces below this size (m) are left out. Returns triangles per thing */
  keep(m) { return m.things.map(([k, parts]) => { const list = m.tiny ? parts.map(p => prune(p, m.tiny)) : parts; things.set(k, list); coarse.delete(k); return count(list); }); },
  drop(m) { for (const k of m.keys) { things.delete(k); coarse.delete(k); } },
  /** height picture with holes ([height, covered, -, -] per texel) -> heights (n * n floats), then the same as half floats, then lowest and highest; holes get the mean of what surrounds them, coarse to fine */
  fill({ px, n }) {
    const L = [{ n, h: new Float32Array(n * n), w: new Float32Array(n * n) }]; for (let i = 0; i < n * n; i++) if (px[i * 4 + 1] > .5) { L[0].h[i] = px[i * 4]; L[0].w[i] = 1; }
    for (let k = 0; L[k].n > 1; k++) { const a = L[k], m = a.n >> 1, b = { n: m, h: new Float32Array(m * m), w: new Float32Array(m * m) }; for (let j = 0; j < m; j++) for (let i = 0; i < m; i++) { let s = 0, w = 0; for (const o of [0, 1, a.n, a.n + 1]) { const q = j * 2 * a.n + i * 2 + o; s += a.h[q] * a.w[q]; w += a.w[q]; } b.h[j * m + i] = w ? s / w : 0; b.w[j * m + i] = Math.min(1, w); } L.push(b); }
    for (let k = L.length - 2; k >= 0; k--) { const a = L[k], b = L[k + 1]; for (let j = 0; j < a.n; j++) for (let i = 0; i < a.n; i++) { const q = j * a.n + i; if (a.w[q]) continue; const u = Math.min(b.n - 1, Math.max(0, (i - .5) / 2)), v = Math.min(b.n - 1, Math.max(0, (j - .5) / 2)), x = u | 0, y = v | 0, x1 = Math.min(b.n - 1, x + 1), y1 = Math.min(b.n - 1, y + 1), f = u - x, g = v - y; a.h[q] = (b.h[y * b.n + x] * (1 - f) + b.h[y * b.n + x1] * f) * (1 - g) + (b.h[y1 * b.n + x] * (1 - f) + b.h[y1 * b.n + x1] * f) * g; } }
    const h = L[0].h, out = new Float32Array(n * n * 1.5 + 2), half = new Uint16Array(out.buffer, n * n * 4, n * n), f = new Float32Array(1), u = new Uint32Array(f.buffer); let lo = 1e9, hi = -1e9; out.set(h);
    for (let i = 0; i < n * n; i++) { const v = f[0] = h[i]; if (v < lo) lo = v; if (v > hi) hi = v; const x = u[0] + 0x1000, e = (x >>> 23 & 255) - 112; half[i] = x >>> 16 & 0x8000 | (e <= 0 ? 0 : e << 10 | x >>> 13 & 0x3ff); }
    out[n * n * 1.5] = lo; out[n * n * 1.5 + 1] = hi; return out;
  },
  /** list: [{ key | parts, matrices: 16 numbers per copy (absent = once, as it is), officeAdd | word: office word for all vertices, index: other triangles }]; copies: see spread();
   *  grid: world grid for static geometry; offices: palette per office. Returns header + cells. */
  build({ list, copies, grid, split = .3, passes = 1, offices }) {
    const b = new RtBuilder(flags); let n = 0; for (const e of copies ? [...list, ...spread(copies)] : list) for (const p of e.parts || things.get(e.key) || []) { add(b, p, e, offices); n++; }
    const out = n ? b.build(grid || F, split, passes) : I; b.free(); return out;
  },
};

if (typeof window === 'undefined' && typeof self !== 'undefined') self.onmessage = async ({ data: m }) => {
  const t = performance.now(); try { const out = await OPS[m.op]?.(m); self.postMessage({ id: m.id, out, ms: performance.now() - t }, out?.buffer ? [out.buffer] : []); } catch (e) { self.postMessage({ id: m.id, error: String(e?.stack || e) }); }
};
