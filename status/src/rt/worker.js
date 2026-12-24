// Builds hierarchies with the Rust engine (RtBuilder in engine/crates/rt-wasm/src/bind.rs), normally as a module worker. Where workers are not allowed,
// builder.js imports this file and calls OPS itself.
//   part = { position, index, ids (interleaved material row + office word), uv, color, material (row if there are no ids) }, arrays as in render/mat_geometry.js
import init, { RtBuilder } from '../../assets/rt/rt_wasm.js';
import { reduce, prune, triangles } from './reduce.js';
import { FOLIAGE, GLASS, SKIP, LAMP, PAINT, PAINT_ROW, SQUARES } from './flags.js';

const F = new Float32Array(), I = new Uint32Array(), S = new Uint16Array(), B = new Uint8Array(), things = new Map(), coarse = new Map(), DETAIL = [400, 150, 60, 20]; // things: key -> parts, coarse: key -> [{ parts, n: triangles } …] from fine to coarse
let flags = B, bare = B, swap = null, alias = S; // swap: { rows, data } = replacement row of every material for every palette (uPaletteTex); alias: rows for materials from PAINT_ROW on
const u32 = a => (a instanceof Uint32Array ? a : new Uint32Array(a)), leaf = p => !!(flags[p.ids ? p.ids[0] : p.material || 0] & FOLIAGE);

function add(b, p, e, offices) {
  const n = p.position.length / 3, index = e.index ? u32(e.index) : p.index ? u32(p.index) : Uint32Array.from({ length: n }, (_, i) => i), paint = e.paint ?? -1; let mat = S, office = S, one = p.material || 0; if (!index.length) return;
  const row = (r, o) => { const pal = offices ? offices[o & 32767] ?? 255 : 255; if (swap && pal * swap.rows + r < swap.data.length) { const q = swap.data[pal * swap.rows + r]; if (q >= 0) r = q; } return paint >= 0 && flags[r] & PAINT ? PAINT_ROW + (paint & 7) : r < PAINT_ROW ? r : alias[r - PAINT_ROW] ?? 0; };
  if (p.ids) { mat = new Uint16Array(n); office = new Uint16Array(n); for (let i = 0; i < n; i++) { let o = p.ids[2 * i + 1]; if (e.word !== undefined) o = e.word; else if (o & 32767 && e.officeAdd) o += e.officeAdd; mat[i] = row(p.ids[2 * i], o) | (p.lm ? 32768 : 0); office[i] = o; } }
  else { one = row(one, e.word || 0); if (e.word !== undefined) office = new Uint16Array(n).fill(e.word); }
  if (!p.listed || e.lamp) p = listed(p, () => !!e.lamp); const M = e.matrices, own = e.seeds && p.color && leaf(p) ? new Uint8Array(p.color.length) : null; // every plant gets its own shade, as the instanced ones have
  for (let k = 0, c = M ? M.length / 16 : 1; k < c; k++) {
    if (own) { const j = e.seeds[k] - .5, t = [1 + j * .28, 1 + j * .16, 1 + j * .1]; for (let i = 0; i < own.length; i++) own[i] = i % 4 < 3 ? Math.min(255, p.color[i] * t[i % 4]) : p.color[i]; }
    b.add(p.position, index, mat, p.uv || F, own || p.color || B, office, M ? M.subarray(k * 16, k * 16 + 16) : F, one);
  }
}

/** where opaque triangles of these things cut the plane y = h: x0, z0, x1, z1 … */
function walls(keys, h) {
  const out = []; for (const k of keys) for (const { position: P, index: I, ids, material = 0 } of things.get(k) || []) for (let i = 0, n = I ? I.length : P.length / 3; i < n; i += 3) {
    const t = I ? [I[i] * 3, I[i + 1] * 3, I[i + 2] * 3] : [i * 3, i * 3 + 3, i * 3 + 6], up = t.map(v => P[v + 1] > h); if (up[0] === up[1] && up[1] === up[2] || flags[ids ? ids[t[0] / 3 * 2] : material] & (GLASS | SKIP | LAMP)) continue;
    for (let e = 0; e < 3; e++) { const a = t[e], b = t[(e + 1) % 3]; if (up[e] === up[(e + 1) % 3]) continue; const f = (h - P[a + 1]) / (P[b + 1] - P[a + 1]); out.push(P[a] + (P[b] - P[a]) * f, P[a + 2] + (P[b + 2] - P[a + 2]) * f); }
  } return new Float32Array(out);
}
/** 1 = most directions end at a wall within 1.35 m: the light of a lift car or a cubicle stays in there */
function shutIn(W, x, z) {
  const near = []; for (let i = 0; i < W.length; i += 4) { const ax = W[i] - x, az = W[i + 1] - z, bx = W[i + 2] - x, bz = W[i + 3] - z; if (Math.max(ax, bx) > -1.4 && Math.min(ax, bx) < 1.4 && Math.max(az, bz) > -1.4 && Math.min(az, bz) < 1.4) near.push([ax, az, bx, bz]); }
  let n = 0; for (let k = 0; k < 16; k++) { const c = Math.cos(k * Math.PI / 8 + .1), s = Math.sin(k * Math.PI / 8 + .1); if (near.some(([ax, az, bx, bz]) => { const u = ax * s - az * c, v = bx * s - bz * c; if (u * v > 0 || u === v) return false; const t = u / (u - v), d = (ax + (bx - ax) * t) * c + (az + (bz - az) * t) * s; return d > 0 && d < 1.35; })) n++; }
  return n >= 11 ? 1 : 0;
}

/** glowing vertices of luminaires that are in the lamp list get the occlusion 254 of 255, all other ones never have exactly that: rtNoLamps in trace.glsl.js */
function listed(p, which) {
  const n = p.position.length / 3; let color = null; for (let i = 0; i < n; i++) { if (!(flags[p.ids ? p.ids[2 * i] : p.material || 0] & LAMP)) continue; const on = which(i); if (!on && p.color?.[4 * i + 3] !== 254) continue; color ??= p.color ? p.color.slice() : new Uint8Array(n * 4).fill(255); color[4 * i + 3] = on ? 254 : 255; }
  return { ...p, color: color || p.color, listed: true };
}

const f32 = new Float32Array(1), bits = new Uint32Array(f32.buffer); /** half float; below 6e-5 = 0 */
function toHalf(v) { f32[0] = v; const x = bits[0] + 0x1000, e = (x >>> 23 & 255) - 112; return x >>> 16 & 0x8000 | (e <= 0 ? 0 : e << 10 | x >>> 13 & 0x3ff); }
const two = (a, b) => (toHalf(a) | toHalf(b) << 16) >>> 0;

const count = list => list.reduce((s, p) => s + triangles(p), 0);
function versions(key) {
  let v = coarse.get(key); if (v) return v; const parts = things.get(key) || [], full = count(parts); v = [{ parts, n: full }]; for (const d of DETAIL) if (d < full * .75) { const q = reduce(parts, d, leaf), n = count(q); if (n < v[v.length - 1].n) v.push({ parts: q, n }); }
  coarse.set(key, v); return v;
}
/** copies of things, `budget` triangles in total: every copy gets the version that its weight deserves, or none if even the coarsest is far too much for it. data: 12 numbers per copy = thing, x, y, z, yaw (rad), scale x y z, weight, seed, paint, office word | -1 */
function spread({ keys, data, budget, lamps }) {
  const n = data.length / 12, V = keys.map(versions), pick = (i, k) => { const v = V[data[i * 12]], w = data[i * 12 + 8] * k * 1.4; let j = 0; while (j < v.length - 1 && v[j].n > w) j++; return v[j].n > w * 4 ? -1 : j; }, total = k => { let t = 0; for (let i = 0; i < n; i++) { const j = pick(i, k); if (j >= 0) t += V[data[i * 12]][j].n; } return t; };
  let lo = 0, hi = 1e9; if (total(hi) <= budget) lo = hi; else for (let r = 0; r < 28; r++) { const k = lo ? Math.sqrt(lo * hi) : hi / 100; if (total(k) > budget) hi = k; else lo = k; if (lo && hi < lo * 1.04) break; if (!lo && hi < 1e-6) break; }
  const groups = new Map(); for (let i = 0; i < n; i++) {
    const [t, x, y, z, a, sx, sy, sz, , seed, paint, word] = data.subarray(i * 12, i * 12 + 12), j = pick(i, lo), key = `${t} ${j} ${paint} ${word}`; if (j < 0) continue; let g = groups.get(key); if (!g) groups.set(key, g = { parts: V[t][j].parts, paint, word: word < 0 ? undefined : word, lamp: lamps?.[t], m: [], seeds: [] });
    const c = Math.cos(a), s = Math.sin(a); g.m.push(c * sx, 0, -s * sx, 0, 0, sy, 0, 0, s * sz, 0, c * sz, 0, x, y, z, 1); g.seeds.push(seed);
  }
  return [...groups.values()].map(({ m, ...g }) => ({ ...g, matrices: new Float32Array(m) }));
}

export const OPS = {
  async init(m) { await init({ module_or_path: m.module }); },
  /** per material row, see RtBuilder.new; palettes for `offices` of a build */
  tables(m) { if (m.flags) { flags = m.flags; bare = flags.map(f => f & ~PAINT); } if (m.swap) swap = m.swap; if (m.alias) alias = m.alias; },
  /** things: [[key, parts]]; tiny: loose pieces below this size (m) are left out. Returns triangles per thing */
  keep(m) { return m.things.map(([k, parts]) => { const list = m.tiny ? parts.map(p => prune(p, m.tiny)) : parts; things.set(k, list); coarse.delete(k); return count(list); }); },
  drop(m) { for (const k of m.keys) { things.delete(k); coarse.delete(k); } },
  /** luminaires that are part of a floor shell: connected glowing triangles that look down; long lines become several. rows: materials that count. Returns 8 numbers per lamp: middle x, y, z,
   *  area seen from below, radius (m), row, office word, 1 = shut in (lift car, cubicle); their triangles count as listed from now on */
  lamps({ keys, rows }) {
    const W = walls(keys, 1.2), out = [], want = new Set(rows); for (const k of keys) things.set(k, things.get(k)?.map(p => {
      if (!p.ids || !p.index) return p; const P = p.position, I = p.index, root = new Map(), at = new Map(), find = a => { while (root.get(a) !== a) a = root.get(a); return a; }, id = v => { const s = `${Math.round(P[v * 3] * 500)},${Math.round(P[v * 3 + 1] * 500)},${Math.round(P[v * 3 + 2] * 500)}`; let a = at.get(s); if (a === undefined) { at.set(s, a = v); root.set(v, v); } return a; }, T = [];
      for (let i = 0; i < I.length; i += 3) { if (!want.has(p.ids[2 * I[i]])) continue; const [a, b, c] = [I[i], I[i + 1], I[i + 2]], ux = P[b * 3] - P[a * 3], uz = P[b * 3 + 2] - P[a * 3 + 2], vx = P[c * 3] - P[a * 3], vz = P[c * 3 + 2] - P[a * 3 + 2], down = (ux * vz - uz * vx) / 2; T.push([i, down]); const q = [a, b, c].map(id); root.set(find(q[1]), find(q[0])); root.set(find(q[2]), find(q[0])); }
      if (!T.length) return p; const L = new Map(), on = new Set(); T.sort((a, b) => b[1] - a[1]); // those that look down come first
      for (const [i, A] of T) { const r = find(id(I[i])); if (A < 1e-6) { if (L.has(r)) for (let k = 0; k < 3; k++) on.add(I[i + k]); continue; } let l = L.get(r); if (!l) L.set(r, l = { A: 0, m: [0, 0, 0], s: [0, 0, 0], v: I[i], lo: [1e9, 1e9], hi: [-1e9, -1e9] }); l.A += A; for (let k = 0; k < 3; k++) { const v = I[i + k], [x, y, z] = P.subarray(v * 3, v * 3 + 3); on.add(v); l.m[0] += x * A / 3; l.m[1] += y * A / 3; l.m[2] += z * A / 3; l.s[0] += x * z * A / 3; l.lo[0] = Math.min(l.lo[0], x); l.lo[1] = Math.min(l.lo[1], z); l.hi[0] = Math.max(l.hi[0], x); l.hi[1] = Math.max(l.hi[1], z); } }
      for (const l of L.values()) { const [x, y, z] = l.m.map(v => v / l.A), dx = l.hi[0] - l.lo[0], dz = (l.hi[1] - l.lo[1]) * (l.s[0] / l.A < x * z ? -1 : 1), len = Math.hypot(dx, dz), n = len > 1.6 ? Math.min(16, Math.ceil(len / 1.2)) : 1; for (let i = 0; i < n; i++) { const t = (i + .5) / n - .5; out.push(x + dx * t, y, z + dz * t, l.A / n, Math.sqrt(l.A / n / Math.PI), p.ids[2 * l.v], p.ids[2 * l.v + 1], shutIn(W, x + dx * t, z + dz * t)); } }
      return listed(p, i => on.has(i));
    }) || []); return new Float32Array(out);
  },
  /** the lamps of a floor as a block of cells for the texture (header and layout of a hierarchy, scene.js `load`). First half: squares of 2 m with their 8 strongest lamps (number + 1, 16 bits each), then what all
   *  others give together: per channel, colour, height; second half: the lamps. list: 10 numbers per lamp = x, y above the floor, z, radius, kilocandela r g b straight down, channel, office, 1 = shut in; here: office per square */
  lampTable({ list, here }) {
    const [nx, ny] = SQUARES, m = list.length / 10, n = Math.max(nx * ny, m), out = new Uint32Array(16 + n * 18), f = new Float32Array(out.buffer), A = 16 + n * 8, L = new Float32Array(m), E = new Float32Array(m), top = new Int32Array(8); out[0] = n; f[7] = 1; if (!m) return new Uint32Array(0);
    for (let k = 0; k < m; k++) { const [x, y, z, r, R, G, B, c] = list.subarray(k * 10, k * 10 + 8), o = A + k * 8; f[o] = x; f[o + 1] = y; f[o + 2] = z; f[o + 3] = r; out[o + 4] = two(R, G); out[o + 5] = two(B, c); L[k] = R * .2126 + G * .7152 + B * .0722; }
    for (let s = 0; s < nx * ny; s++) {
      const x = (s % nx) * 2 + 1, z = -((s / nx | 0) * 2 + 1), o = 16 + s * 8, rest = [0, 0, 0]; let t = 0, r = 0, g = 0, b = 0, up = 0, sum = 0;
      for (let k = 0; k < m; k++) { // rooms next door are behind walls: some of it comes through glass and open doors
        const q = k * 10, y = list[q + 1], d = (list[q] - x) ** 2 + (list[q + 2] - z) ** 2 + y * y, e = E[k] = L[k] * y * y / (d * (d + list[q + 3] ** 2)) * (list[q + 9] && d - y * y > 4 ? .02 : list[q + 8] === here[s] ? 1 : .15); if (!(e > 0)) continue;
        if (t < 8) { let i = t++; for (; i && E[top[i - 1]] < e; i--) top[i] = top[i - 1]; top[i] = k; } else if (e > E[top[7]]) { let i = 7; for (; i && E[top[i - 1]] < e; i--) top[i] = top[i - 1]; top[i] = k; }
      }
      for (let i = 0; i < t; i++) out[o + (i >> 1)] |= top[i] + 1 << (i & 1) * 16;
      for (let k = 0; k < m; k++) { const q = k * 10, e = E[k] * .3; if (!(e > 0) || (t === 8 && top.includes(k))) continue; /* measured in the lobby and on an office floor: 30 % of the light from lamps that far away gets past walls and furniture */ if (t < 8) break; const w = e / L[k], c = list[q + 7]; rest[c === 5 ? 2 : c === 1 ? 1 : 0] += e; r += list[q + 4] * w; g += list[q + 5] * w; b += list[q + 6] * w; up += list[q + 1] * e; sum += e; }
      sum ||= 1; out[o + 4] = two(rest[0], rest[1]); out[o + 5] = two(rest[2], 0); out[o + 6] = two(r / sum, g / sum); out[o + 7] = two(b / sum, up / sum);
    }
    return out;
  },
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
   *  grid: world grid for static geometry; offices: palette per office. Returns header + cells. */
  build({ list, copies, grid, split = .3, passes = 1, offices }) {
    const b = new RtBuilder(bare); let n = 0; for (const e of copies ? [...list, ...spread(copies)] : list) for (const p of e.parts || things.get(e.key) || []) { add(b, p, e, offices); n++; }
    const out = n ? b.build(grid || F, split, passes) : I; b.free(); return out;
  },
};

if (typeof window === 'undefined' && typeof self !== 'undefined') self.onmessage = async ({ data: m }) => {
  const t = performance.now(); try { const out = await OPS[m.op]?.(m); self.postMessage({ id: m.id, out, ms: performance.now() - t }, out?.buffer ? [out.buffer] : []); } catch (e) { self.postMessage({ id: m.id, error: String(e?.stack || e) }); }
};
