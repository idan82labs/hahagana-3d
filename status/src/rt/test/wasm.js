// The test world as hierarchies in the engine, without a renderer: used by stats.mjs (node) and by the checks in the browser
import { rowFlags } from '../flags.js';
export const GRID = [38, 60, -14, 327.68];
/** rows of data/materials.json in file order, as the material system numbers them (unless `index` says otherwise) */
export function materialRows(defs, index) { const ids = Object.keys(defs).filter(k => !k.startsWith('_')), rows = new Map(ids.map((k, i) => [k, index ? index(k) : i])), flags = new Uint8Array(1024); for (const k of ids) if (rows.get(k) < 512) flags[rows.get(k)] = rowFlags(k, defs[k]); return { rows, flags, of: id => rows.get(id) ?? 0 }; }
const F = new Float32Array(), U = new Uint32Array(), H = new Uint16Array(), B = new Uint8Array();
export function buildBlob({ RtBuilder }, mats, parts, { grid = F, split = .3, passes = 1, matrices } = {}) {
  const b = new RtBuilder(mats.flags), src = []; for (const p of parts) src.push([b.add(p.position, p.index, H, p.uv || F, p.color || B, H, p.matrix || F, mats.of(p.material)), p]); const t = performance.now(), blob = b.build(grid.length ? new Float32Array(grid) : F, split, passes), ms = performance.now() - t; b.free();
  return { blob, ms, src, cells: blob[0], stack: blob[2], tris: blob[3], input: src.reduce((s, [, p]) => s + p.index.length / 3, 0) };
}
export function place(S, blob) { const n = blob[0]; let id; while ((id = S.place(blob.subarray(0, 16))) < 0) S.grow(S.rows() + 64); S.fill(id, 0, blob.subarray(16, 16 + 8 * n), blob.subarray(16 + 8 * n, 16 + 16 * n), blob.subarray(16 + 16 * n)); return id; }
/** everything of block.js -> { S: RtScene, info } */
export function cityScene(W, world, mats, o = {}) {
  const S = new W.RtScene(...GRID, 128), info = {}, add = (k, parts, opt) => { const b = buildBlob(W, mats, parts, { ...o, ...opt }); info[k] = b; return place(S, b.blob); }; S.reserve_table();
  S.set_fixed(add('fixed', world.fixed, { grid: GRID }));
  const ids = new Map(); for (const [k, parts, y] of world.floors) { if (!ids.has(k)) ids.set(k, add(k, parts)); S.add_item(ids.get(k), 0, y, 0, 0, 1, U); }
  if (world.cars.length) { const c = add('car', world.car); for (const [x, y, z, r] of world.cars) S.add_item(c, x, z, -y, r, 1, U); }
  if (world.interior.length && o.interior !== false) S.add_item(add('interior', world.interior), 0, world.interiorY - (o.interiorBase ?? 0), 0, 0, 1, U);
  const t = performance.now(); let n = 0; while (!S.commit()) S.grow(S.rows() + 64); for (; n < 20; n++) S.commit(); info.top = (performance.now() - t) / (n + 1); return { S, info };
}
/** what rays cost */
export function rayStats(S, rays, any = false) { const r = S.trace_many(rays, any), n = rays.length / 7, c = [new Float32Array(n), new Float32Array(n), new Float32Array(n), new Float32Array(n), new Float32Array(n)]; let hits = 0; for (let i = 0; i < n; i++) { const o = i * 7; if (r[o + 1] >= 0) hits++; c[0][i] = r[o + 3]; c[1][i] = r[o + 4]; c[2][i] = r[o + 5]; c[3][i] = r[o + 3] + r[o + 4] + r[o + 5]; c[4][i] = r[o + 6]; }
  const q = a => { const m = a.reduce((s, v) => s + v, 0) / n; a.sort(); return { mean: +m.toFixed(1), p50: a[n >> 1], p90: a[n * .9 | 0], p99: a[n * .99 | 0], max: a[n - 1] }; }; return { hits: +(hits / n).toFixed(3), nodes: q(c[0]), pairs: q(c[1]), instances: q(c[2]), cells: q(c[3]), stack: q(c[4]) }; }
