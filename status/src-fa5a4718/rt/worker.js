// Builds hierarchies with the Rust engine (RtBuilder in engine/crates/rt-wasm/src/bind.rs), normally as a module worker. Where workers are not allowed,
// builder.js imports this file and calls OPS itself.
//   part = { position, normal, index, ids (interleaved material row + office word), uv, color, material (row if there are no ids) }, arrays as in render/mat_geometry.js
import init, { RtBuilder, RtLights, slim } from '../../assets/rt-a1c738ce/rt_wasm.js';
import { reduce, prune, pieces, triangles, gather } from './reduce.js';
import { FOLIAGE, UNIT_UV, PAINT, BLADES, PAINT_ROW, SQUARES, LEAF } from './flags.js';

const F = new Float32Array(), I = new Uint32Array(), S = new Uint16Array(), B = new Uint8Array(), things = new Map(), coarse = new Map(), DETAIL = [400, 150, 60, 20]; // things: key -> parts, coarse: key -> [{ parts, n: triangles } …] from fine to coarse
let flags = B, bare = B, glows = B, swap = null, alias = S, closet = S, wide = false; // closet: first of the eight rows with the colours of a cloth, 0 = it has one; swap: { rows, data } = replacement row of every material for every palette (uPaletteTex); alias: rows for materials from PAINT_ROW on
const u32 = a => (a instanceof Uint32Array ? a : new Uint32Array(a)), leaf = p => !!(flags[p.ids ? p.ids[0] : p.material || 0] & FOLIAGE), lamp = p => !!glows[p.ids ? p.ids[0] : p.material || 0];

let inks = null, dyed = new WeakMap(); // inks: { size, of: number of the atlas + 1 and avg: what the table says over the colour of the material, per row, pictures: per atlas RGBA8 as leaves.js reads them back }
const inked = r => !!(flags[r] & (FOLIAGE | UNIT_UV)); // leaves, skin and hair: the rows that are LEAF times as bright in the table
/** Colours of leaves. The table has one mean colour per material, and a material is all plants of an atlas: in a mirror a bed of lavender would be as olive as the hedge behind it. So every corner of a card gets the mean of the piece of the atlas around it, over what the table says; a corner of a face or a hand the colour at this place */
function dye(p) {
  let q = dyed.get(p); if (q !== undefined) return q || p; const I = p.ids, n = p.position.length / 3, row = i => (I ? I[2 * i] : p.material || 0); let any = false; for (let i = 0; i < n && !any; i++) any = inked(row(i)); if (!any) { dyed.set(p, null); return p; }
  const C = p.color ? p.color.slice() : new Uint8Array(n * 4).fill(255), K = new Float32Array(n * 3).fill(1 / LEAF), idx = p.index, S = inks?.size, had = new Map();
  if (S && p.uv) for (const { t } of pieces(p)) {
    const v = t.flatMap(k => (idx ? [idx[k * 3], idx[k * 3 + 1], idx[k * 3 + 2]] : [k * 3, k * 3 + 1, k * 3 + 2])), r = row(v[0]), P = inks.pictures[inks.of[r] - 1]; if (!P || !inked(r)) continue; const skin = !(flags[r] & FOLIAGE);
    let a = 1e9, b = -1e9, c = 1e9, d = -1e9; for (const i of v) { const x = p.uv[2 * i], y = p.uv[2 * i + 1]; a = Math.min(a, x); b = Math.max(b, x); c = Math.min(c, y); d = Math.max(d, y); } const at = f => Math.min(S - 1, Math.max(0, Math.floor(f * S))), z = (r < PAINT_ROW ? r : alias[r - PAINT_ROW] ?? 0) * 3;
    const mean = (x0, x1, y0, y1) => {
      const X = at(x0), Y = at(y0), w = at(x1 - 1e-4), h = at(y1 - 1e-4), key = ((inks.of[r] * S + Y) * S + X) * S * S + h * S + w; let m = had.get(key); if (m !== undefined) return m; m = [0, 0, 0, 0]; // most cards of a plant show one of a few pieces
      for (let y = Y; y <= h; y++) for (let x = X; x <= w; x++) { const o = (y * S + x) * 4, share = P[o + 3]; for (let k = 0; k < 3; k++) m[k] += share * (P[o + k] / 255) ** 2; m[3] += share; } had.set(key, m = m[3] < 128 ? null : m); return m;
    }, all = mean(a, b, c, d); if (!all) continue; const mx = (a + b) / 2, my = (c + d) / 2;
    for (const i of new Set(v)) { const x = p.uv[2 * i], y = p.uv[2 * i + 1], m = (skin ? mean(x - 1 / S, x + 1 / S, y - 1 / S, y + 1 / S) : mean(Math.min(x, mx), Math.max(x, mx), Math.min(y, my), Math.max(y, my))) || all; for (let k = 0; k < 3; k++) K[i * 3 + k] = m[k] / m[3] / Math.max(inks.avg[z + k], .002) / LEAF; } // a corner: the quarter around it, so the flowers stay on top
  }
  const keep = new Uint8Array(n); for (let i = 0; i < n; i++) if (inked(row(i))) { keep[i] = 1; for (let k = 0; k < 3; k++) C[i * 4 + k] = Math.min(255, Math.round(C[i * 4 + k] * K[i * 3 + k])); } q = { ...p, color: C, keep }; dyed.set(p, q); return q; // keep: corners whose tint soft() may not give away for a normal
}

const bends = new WeakMap(); /** corners whose normal is not the one of their triangles: 1. The others need none, a flat triangle knows its own exactly */
function bent(p) {
  const N = p.normal, P = p.position, n = P.length / 3; let out = bends.get(N); if (out) return out; bends.set(N, out = new Uint8Array(n)); const I = p.index ? p.index : { length: n };
  for (let t = 0; t + 2 < I.length; t += 3) {
    const v = p.index ? [I[t], I[t + 1], I[t + 2]] : [t, t + 1, t + 2], [a, b, c] = v, ux = P[3 * b] - P[3 * a], uy = P[3 * b + 1] - P[3 * a + 1], uz = P[3 * b + 2] - P[3 * a + 2], wx = P[3 * c] - P[3 * a], wy = P[3 * c + 1] - P[3 * a + 1], wz = P[3 * c + 2] - P[3 * a + 2];
    const x = uy * wz - uz * wy, y = uz * wx - ux * wz, z = ux * wy - uy * wx, l = Math.hypot(x, y, z); if (!(l > 1e-12)) continue; for (const i of v) { const q = N[4 * i], r = N[4 * i + 1], s = N[4 * i + 2]; if (q * x + r * y + s * z < .9994 * l * Math.hypot(q, r, s)) out[i] = 1; }
  } return out;
}
/** Corners with a plain tint hand over the normal of the surface instead, so that few triangles look round in a mirror: bytes 0 and 1 an octahedron, 2 tint and occlusion in one, 3 = 253 or, if its light is in the list, 252: rtCorner() in trace.glsl.js */
function soft(p, m) {
  const N = p.normal, n = p.position.length / 3, on = bent(p), C = p.color ? p.color.slice() : new Uint8Array(n * 4).fill(255), k = m && [0, 4, 8].map(i => 1 / (m[i] ** 2 + m[i + 1] ** 2 + m[i + 2] ** 2));
  for (let o = 0; o < n * 4; o += 4) {
    const lo = Math.min(C[o], C[o + 1], C[o + 2]), hi = Math.max(C[o], C[o + 1], C[o + 2]), a = C[o + 3]; if (hi - lo > 8 || !on[o >> 2] || p.keep?.[o >> 2]) { if (a === 252 || a === 253) C[o + 3] = 251; continue; } let x = N[o], y = N[o + 1], z = N[o + 2];
    if (m) { const u = x * k[0], v = y * k[1], w = z * k[2]; x = m[0] * u + m[4] * v + m[8] * w; y = m[1] * u + m[5] * v + m[9] * w; z = m[2] * u + m[6] * v + m[10] * w; } const s = 127 / (Math.abs(x) + Math.abs(y) + Math.abs(z) || 1); x *= s; z *= s;
    if (y < 0) [x, z] = [(127 - Math.abs(z)) * (x < 0 ? -1 : 1), (127 - Math.abs(x)) * (z < 0 ? -1 : 1)]; C[o] = Math.round(x) + 127; C[o + 1] = Math.round(z) + 127; C[o + 2] = (lo + hi) * a / 510; C[o + 3] = a === 254 ? 252 : 253;
  } return C;
}
function plain(C) { for (let i = 3; i < C.length; i += 4) if (C[i] === 252 || C[i] === 253) C[i] = 251; return C; } // these two values mean a normal, see above
function add(b, p, e, offices) {
  const n = p.position.length / 3, index = e.index ? u32(e.index) : p.index ? u32(p.index) : Uint32Array.from({ length: n }, (_, i) => i), paint = e.paint ?? -1; let mat = S, office = S, one = p.material || 0; if (!index.length) return; p = dye(p);
  const row = (r, o) => { const pal = offices ? offices[o & 32767] ?? 255 : 255; if (swap && pal * swap.rows + r < swap.data.length) { const q = swap.data[pal * swap.rows + r]; if (q >= 0) r = q; } return paint >= 0 && flags[r] & PAINT ? PAINT_ROW + (paint & 7) : paint >= 0 && closet[r] ? closet[r] + (paint & 7) : r < PAINT_ROW ? r : alias[r - PAINT_ROW] ?? 0; };
  if (p.ids) { mat = new Uint16Array(n); office = new Uint16Array(n); for (let i = 0; i < n; i++) { let o = p.ids[2 * i + 1]; if (e.word !== undefined) o = e.word; else if (o & 32767 && e.officeAdd) o += e.officeAdd; mat[i] = row(p.ids[2 * i], o) | (p.lm ? 32768 : 0); office[i] = o; } }
  else { one = row(one, e.word || 0); if (e.word !== undefined) office = new Uint16Array(n).fill(e.word); }
  if (!p.listed || e.lit) p = listed(p, i => e.lit?.has(p.ids ? p.ids[2 * i] : p.material || 0)); const M = e.matrices, own = e.seeds && p.color && leaf(p) ? new Uint8Array(p.color.length) : null, round = p.normal && !leaf(p), tint = round || !p.color ? B : plain(p.color); // every plant gets its own shade, as the instanced ones have
  for (let k = 0, c = M ? M.length / 16 : 1; k < c; k++) {
    if (own) { const j = e.seeds[k] - .5, t = [1 + j * .28, 1 + j * .16, 1 + j * .1]; for (let i = 0; i < own.length; i++) own[i] = i % 4 < 3 ? Math.min(255, p.color[i] * t[i % 4]) : p.color[i]; }
    const m = M ? M.subarray(k * 16, k * 16 + 16) : F; b.add(p.position, index, mat, p.uv || F, own ? plain(own) : round ? soft(p, M && m) : tint, office, m, one);
  }
}

/** what glows and whose light is in the list of lights gets the occlusion 254 of 255, all other things that glow never have exactly that: rtNoLamps in trace.glsl.js */
function listed(p, which) {
  const n = p.position.length / 3; let color = null; for (let i = 0; i < n; i++) { if (!glows[p.ids ? p.ids[2 * i] : p.material || 0]) continue; const on = which(i); if (!on && p.color?.[4 * i + 3] !== 254) continue; color ??= p.color ? p.color.slice() : new Uint8Array(n * 4).fill(255); color[4 * i + 3] = on ? 254 : 255; }
  return { ...p, color: color || p.color, listed: true };
}
// ---------- lights: engine/crates/rt-wasm/src/lights.rs
let lights = null; const numbers = new Map(), lit = new Map(), done = new Set(), number = k => { if (!numbers.has(k)) numbers.set(k, numbers.size); return numbers.get(k); }; // lit: thing -> material rows whose light is in the list; done: shells that have been looked at
function shine(key, p) { // lights of a part; per vertex 1 = its glow is in the list
  const n = p.position.length / 3, ids = p.ids; let mat = S, office = S; if (!(ids ? ids.some((r, i) => !(i & 1) && glows[r]) : glows[p.material || 0])) return S; if (ids) { mat = new Uint16Array(n); office = new Uint16Array(n); for (let i = 0; i < n; i++) { mat[i] = ids[2 * i]; office[i] = ids[2 * i + 1]; } }
  return lights.thing(number(key), p.position, p.index ? u32(p.index) : Uint32Array.from({ length: n }, (_, i) => i), mat, office, p.material || 0);
}

const f32 = new Float32Array(1), bits = new Uint32Array(f32.buffer); /** half float; below 6e-5 = 0 */
function toHalf(v) { f32[0] = v; const x = bits[0] + 0x1000, e = (x >>> 23 & 255) - 112; return x >>> 16 & 0x8000 | (e <= 0 ? 0 : e << 10 | x >>> 13 & 0x3ff); }

/** a coarser part for phones (engine/crates/rt-wasm/src/slim.rs): nothing moves further than `error` metres, loose pieces smaller than `tiny` go. Corners lose their normals, a surface made coarser is flat */
function slimmed(p, error, tiny = 0) {
  if (leaf(p)) return p; const n = p.position.length / 3, out = slim(p.position, p.index ? u32(p.index) : Uint32Array.from({ length: n }, (_, i) => i), p.lm ? p.uv : F, error, tiny), v = out[0]; return { ...gather(p, out.subarray(2, 2 + v), new Float32Array(out.slice(2 + v, 2 + 4 * v).buffer), out.slice(2 + 4 * v)), normal: undefined };
}
const cuts = new Map(); /** the triangles `index` of a thing, coarser. The same list again (the camera has only gone on): from the last time */
function cut(key, p, index, error) { let h = index.length; for (let i = 0; i < index.length; i++) h = Math.imul(h ^ index[i], 16777619); let q = cuts.get(key); if (q?.h !== h) cuts.set(key, q = { h, part: slimmed({ ...p, index }, error) }); return q.part; }

const count = list => list.reduce((s, p) => s + triangles(p), 0);
function versions(key) {
  let v = coarse.get(key); if (v) return v; const parts = things.get(key) || [], full = count(parts); v = [{ parts, n: full }]; for (const d of DETAIL) if (d < full * .75) { const q = reduce(parts, d, leaf, lamp), n = count(q); if (n < v[v.length - 1].n) v.push({ parts: q, n }); }
  coarse.set(key, v); return v;
}
/** copies of things, `budget` triangles in total: every copy gets the version that its weight deserves, or none if even the coarsest is far too much for it and it is not one of the lamps of a room. Spots and downlights of a room stay as
 *  they are, on top of the budget: a housing with fewer corners would cover its own lens. data: 12 numbers per copy = thing, x, y, z, yaw (rad), scale x y z, weight, seed, paint, office word | -1 */
function spread({ keys, data, budget, fine }) {
  const n = data.length / 12, V = keys.map(versions), own = t => keys[t].replace(/#1$/, ''), whole = keys.map((_, t) => fine && [...lit.get(own(t)) || []].some(r => glows[r] > 1)), pick = (i, k) => { if (whole[data[i * 12]]) return 0; const v = V[data[i * 12]], w = data[i * 12 + 8] * k * 1.4; let j = 0; while (j < v.length - 1 && v[j].n > w) j++; return v[j].n > w * 4 && !(fine && lit.get(own(data[i * 12]))?.size) ? -1 : j; }, total = k => { let t = 0; for (let i = 0; i < n; i++) { const j = pick(i, k); if (j >= 0) t += V[data[i * 12]][j].n; } return t; };
  for (let i = 0; i < n; i++) if (whole[data[i * 12]]) budget += V[data[i * 12]][0].n;
  let lo = 0, hi = 1e9; if (total(hi) <= budget) lo = hi; else for (let r = 0; r < 28; r++) { const k = lo ? Math.sqrt(lo * hi) : hi / 100; if (total(k) > budget) hi = k; else lo = k; if (lo && hi < lo * 1.04) break; if (!lo && hi < 1e-6) break; }
  const groups = new Map(); for (let i = 0; i < n; i++) {
    const [t, x, y, z, a, sx, sy, sz, , seed, paint, word] = data.subarray(i * 12, i * 12 + 12), j = pick(i, lo), key = `${t} ${j} ${paint} ${word}`; if (j < 0) continue; let g = groups.get(key); if (!g) groups.set(key, g = { parts: V[t][j].parts, paint, word: word < 0 ? undefined : word, lit: fine ? lit.get(own(t)) : undefined, m: [], seeds: [] });
    const c = Math.cos(a), s = Math.sin(a); g.m.push(c * sx, 0, -s * sx, 0, 0, sy, 0, 0, s * sz, 0, c * sz, 0, x, y, z, 1); g.seeds.push(seed);
  }
  return [...groups.values()].map(({ m, ...g }) => ({ ...g, matrices: new Float32Array(m) }));
}

export const OPS = {
  async init(m) { wide = !!m.wide; await init({ module_or_path: m.module }); },
  /** per material row, see RtBuilder.new; palettes for `offices` of a build */
  tables(m) { if (m.glow) { if (lights) lights.materials(m.glow); else lights = new RtLights(m.glow); glows = new Uint8Array(flags.length || 1024); } if (m.flags) { flags = m.flags; bare = flags.map(f => f & ~(PAINT | BLADES | (f & BLADES ? FOLIAGE : 0))); } if (m.glow) { glows = new Uint8Array(flags.length); for (let i = 0; i < m.glow.length; i += 6) glows[m.glow[i]] = m.glow[i + 5] > 1 ? 2 : 1; } if (m.swap) swap = m.swap; if (m.alias) alias = m.alias; if (m.closet) closet = m.closet; if (m.inks) { inks = { pictures: [], ...inks, ...m.inks }; dyed = new WeakMap(); } if (m.ink) { inks.pictures[m.ink.at] = m.ink.px; dyed = new WeakMap(); } },
  /** things: [[key, parts]]; tiny: loose pieces below this size (m) are left out; error: see slimmed(). Returns triangles per thing */
  keep(m) { return m.things.map(([k, parts]) => { const list = m.error ? parts.map(p => slimmed(p, m.error, m.tiny)) : m.tiny ? parts.map(p => prune(p, m.tiny)) : parts; things.set(k, list); coarse.delete(k); done.delete(k); return count(list); }); },
  drop(m) { for (const k of m.keys) { things.delete(k); coarse.delete(k); done.delete(k); cuts.delete(k); } },
  /** things: [[key, parts]] = everything that glows of a luminaire, a screen …, as fine as there is */
  lights({ things: list }) { for (const [k, P] of list) { const rows = new Set(); lights.forget(number(k)); for (const p of P) if (shine(k, p).some(m => m)) rows.add(p.material); lit.set(k, rows); } },
  /** the same for the shell of a floor */
  lamps({ keys }) { for (const k of keys) { if (done.has(k)) continue; done.add(k); lights.forget(number(k)); things.set(k, things.get(k)?.map(p => { const mark = shine(k, p); return mark.length ? listed(p, i => mark[i]) : p; }) || []); } },
  /** cells for the texture with the lights that `build` has put into a floor; dim: r g b and dimmer per office. Word 14 = number of lights */
  lampTable({ dim }) { return lights.table(dim, 0); },
  /** a method of RtLights, for the tests */
  ask({ method, args = [] }) { return lights[method](...args); },
  /** height picture with holes ([height, covered, -, -] per texel) -> heights (n * n floats), then the same as half floats, then lowest and highest; holes get the mean of what surrounds them, coarse to fine */
  fill({ px, n }) {
    const L = [{ n, h: new Float32Array(n * n), w: new Float32Array(n * n) }]; for (let i = 0; i < n * n; i++) if (px[i * 4 + 1] > .5) { L[0].h[i] = px[i * 4]; L[0].w[i] = 1; }
    for (let k = 0; L[k].n > 1; k++) { const a = L[k], m = a.n >> 1, b = { n: m, h: new Float32Array(m * m), w: new Float32Array(m * m) }; for (let j = 0; j < m; j++) for (let i = 0; i < m; i++) { let s = 0, w = 0; for (const o of [0, 1, a.n, a.n + 1]) { const q = j * 2 * a.n + i * 2 + o; s += a.h[q] * a.w[q]; w += a.w[q]; } b.h[j * m + i] = w ? s / w : 0; b.w[j * m + i] = Math.min(1, w); } L.push(b); }
    for (let k = L.length - 2; k >= 0; k--) { const a = L[k], b = L[k + 1]; for (let j = 0; j < a.n; j++) for (let i = 0; i < a.n; i++) { const q = j * a.n + i; if (a.w[q]) continue; const u = Math.min(b.n - 1, Math.max(0, (i - .5) / 2)), v = Math.min(b.n - 1, Math.max(0, (j - .5) / 2)), x = u | 0, y = v | 0, x1 = Math.min(b.n - 1, x + 1), y1 = Math.min(b.n - 1, y + 1), f = u - x, g = v - y; a.h[q] = (b.h[y * b.n + x] * (1 - f) + b.h[y * b.n + x1] * f) * (1 - g) + (b.h[y1 * b.n + x] * (1 - f) + b.h[y1 * b.n + x1] * f) * g; } }
    const h = L[0].h, out = new Float32Array(n * n * 1.5 + 2), half = new Uint16Array(out.buffer, n * n * 4, n * n); let lo = 1e9, hi = -1e9; out.set(h);
    for (let i = 0; i < n * n; i++) { const v = h[i]; if (v < lo) lo = v; if (v > hi) hi = v; half[i] = toHalf(v); }
    out[n * n * 1.5] = lo; out[n * n * 1.5 + 1] = hi; return out;
  },
  /** list: [{ key | parts, matrices: 16 numbers per copy (absent = once, as it is), officeAdd | word: office word for all vertices, index: other triangles }]; copies: see spread();
   *  grid: world grid for static geometry; offices: palette per office; error: parts of things (`index`) are made coarser, see slimmed(); lights: { keys, copies: 9 numbers each (see RtLights.place), here: office per square, nx: squares in a row } of a floor. Returns header + cells. */
  build({ list, copies, grid, split = .3, passes = 1, offices, error = 0, lights: L }) {
    const b = new RtBuilder(bare); let n = 0; for (const e of copies ? [...list, ...spread(copies)] : list) for (const p of e.parts || things.get(e.key) || []) { if (error && e.index) add(b, cut(e.key, p, e.index, error), { ...e, index: undefined }, offices); else add(b, p, e, offices); n++; }
    const out = n ? b.build(grid || F, split, passes, wide) : I; b.free(); if (L) { for (let i = 0; i < L.copies.length; i += 9) L.copies[i] = number(L.keys[L.copies[i]]); lights.place(L.copies, L.here, L.nx || SQUARES[0], out, wide); } return out;
  },
};

if (typeof window === 'undefined' && typeof self !== 'undefined') self.onmessage = async ({ data: m }) => {
  const t = performance.now(); try { const out = await OPS[m.op]?.(m); self.postMessage({ id: m.id, out, ms: performance.now() - t }, out?.buffer ? [out.buffer] : []); } catch (e) { self.postMessage({ id: m.id, error: String(e?.stack || e) }); }
};
