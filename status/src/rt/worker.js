// Builds hierarchies with the Rust engine (RtBuilder in engine/crates/rt-wasm/src/bind.rs), normally as a module worker. Where workers are not allowed,
// builder.js imports this file and calls OPS itself.
//   part = { position, index, ids (interleaved material row + office word), uv, color, material (row if there are no ids), officeAdd }, arrays as in render/mat_geometry.js
import init, { RtBuilder } from '../../assets/rt/rt_wasm.js';

const F = new Float32Array(), I = new Uint32Array(), S = new Uint16Array(), B = new Uint8Array(), parts = new Map();
let flags = B, swap = null; // swap: { rows, data } = replacement row of every material for every palette (uPaletteTex)

export const OPS = {
  async init(m) { await init({ module_or_path: m.module }); },
  /** per material row, see RtBuilder.new; palettes for `offices` of a build */
  tables(m) { if (m.flags) flags = m.flags; if (m.swap) swap = m.swap; },
  keep(m) { for (const [k, p] of m.parts) parts.set(k, p); },
  drop(m) { for (const k of m.keys) parts.delete(k); },
  /** list: [{ key, matrices: 16 numbers per copy (absent = once, as it is), officeAdd }]; grid: world grid for static geometry; offices: palette per office. Returns header + cells. */
  build({ list, grid, split = .3, passes = 1, offices }) {
    const b = new RtBuilder(flags); let n = 0;
    for (const { key, matrices, officeAdd = 0 } of list) {
      const p = parts.get(key); if (!p) continue; const count = p.position.length / 3, index = p.index ? (p.index instanceof Uint32Array ? p.index : new Uint32Array(p.index)) : Uint32Array.from({ length: count }, (_, i) => i); let mat = S, office = S;
      if (p.ids) { mat = new Uint16Array(count); office = new Uint16Array(count); for (let i = 0; i < count; i++) { let r = p.ids[2 * i], o = p.ids[2 * i + 1]; if (o & 32767) o += officeAdd; const pal = offices ? offices[o & 32767] ?? 255 : 255; if (swap && pal * swap.rows + r < swap.data.length) { const q = swap.data[pal * swap.rows + r]; if (q >= 0) r = q; } mat[i] = r; office[i] = o; } }
      for (let k = 0, e = matrices ? matrices.length / 16 : 1; k < e; k++) b.add(p.position, index, mat, p.uv || F, p.color || B, office, matrices ? matrices.subarray(k * 16, k * 16 + 16) : F, p.material || 0); n++;
    }
    const out = n ? b.build(grid || F, split, passes) : I; b.free(); return out;
  },
};

if (typeof window === 'undefined' && typeof self !== 'undefined') self.onmessage = async ({ data: m }) => {
  const t = performance.now(); try { const out = await OPS[m.op]?.(m); self.postMessage({ id: m.id, out, ms: performance.now() - t }, out?.buffer ? [out.buffer] : []); } catch (e) { self.postMessage({ id: m.id, error: String(e?.stack || e) }); }
};
