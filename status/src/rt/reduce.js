// Coarser copies of meshes for the reflection scene. part = { position, normal, index, ids, uv, color } as in worker.js; plain arrays, runs anywhere.
const seq = n => Uint32Array.from({ length: n }, (_, i) => i), indexOf = p => p.index || seq(p.position.length / 3), scramble = i => { i = Math.imul(i ^ i >>> 15, 0x2c1b3c6d); i = Math.imul(i ^ i >>> 12, 0x297a2d39); return (i ^ i >>> 15) >>> 0; };
export const triangles = p => (p.index ? p.index.length : p.position.length / 3) / 3;

/** [{ t: triangle numbers, area, box }] of everything that hangs together by shared corners */
export function pieces(p) {
  const I = indexOf(p), P = p.position, up = seq(P.length / 3), root = i => { while (up[i] !== i) i = up[i] = up[up[i]]; return i; }; for (let i = 0; i < I.length; i += 3) { const a = root(I[i]); up[root(I[i + 1])] = a; up[root(I[i + 2])] = a; }
  const map = new Map(); for (let i = 0; i < I.length; i += 3) {
    const r = root(I[i]); let q = map.get(r); if (!q) map.set(r, q = { t: [], area: 0, lo: [1e9, 1e9, 1e9], hi: [-1e9, -1e9, -1e9] }); q.t.push(i / 3); const [a, b, c] = [I[i] * 3, I[i + 1] * 3, I[i + 2] * 3], e = [0, 1, 2].map(k => P[b + k] - P[a + k]), f = [0, 1, 2].map(k => P[c + k] - P[a + k]);
    q.area += Math.hypot(e[1] * f[2] - e[2] * f[1], e[2] * f[0] - e[0] * f[2], e[0] * f[1] - e[1] * f[0]) / 2; for (const o of [a, b, c]) for (let k = 0; k < 3; k++) { q.lo[k] = Math.min(q.lo[k], P[o + k]); q.hi[k] = Math.max(q.hi[k], P[o + k]); }
  }
  return [...map.values()];
}
/** new part from the given pieces, each enlarged about its centre, but no corner further than `within` allows */
function pick(p, list, scale = 1, within = null) {
  const I = indexOf(p), n = list.reduce((s, q) => s + q.t.length, 0), at = new Map(), src = [], pos = [], idx = new Uint32Array(n * 3); let k = 0;
  for (const q of list) for (const t of q.t) for (let c = 0; c < 3; c++) { const v = I[t * 3 + c]; let j = at.get(v); if (j === undefined) { at.set(v, j = src.length); src.push(v); const at3 = k => [0, 1, 2].map(a => { const m = (q.lo[a] + q.hi[a]) / 2; return m + (p.position[v * 3 + a] - m) * k; }); let k = scale, x = at3(k); if (within) while (k > 1 && !within(x)) x = at3(k = Math.max(1, k - .1)); pos.push(...x); } idx[k++] = j; }
  return gather(p, src, new Float32Array(pos), idx);
}
export function gather(p, src, position, index) { const take = (A, s) => { if (!A) return undefined; const B = new A.constructor(src.length * s); src.forEach((v, i) => { for (let c = 0; c < s; c++) B[i * s + c] = A[v * s + c]; }); return B; }; return { ...p, position, normal: take(p.normal, 4), index, ids: take(p.ids, 2), uv: take(p.uv, 2), color: take(p.color, 4) }; }

/** is a point inside of the crown? How far it reaches from its axis in 16 directions at 12 heights: a crown is a cloud with cuts, not a box, and its outline is all that a mirror shows of a tree far away */
function crown(p) {
  const P = p.position, A = 16, H = 12, lo = [1e9, 1e9, 1e9], hi = [-1e9, -1e9, -1e9]; for (let i = 0; i < P.length; i++) { lo[i % 3] = Math.min(lo[i % 3], P[i]); hi[i % 3] = Math.max(hi[i % 3], P[i]); }
  const cx = (lo[0] + hi[0]) / 2, cz = (lo[2] + hi[2]) / 2, tall = Math.max(hi[1] - lo[1], 1e-6), far = new Float32Array(A * H), cell = (x, y, z) => [(Math.atan2(z - cz, x - cx) / (2 * Math.PI) + 1) * A, Math.min(H - .001, Math.max(0, (y - lo[1]) / tall * H))];
  for (let i = 0; i < P.length; i += 3) { const [a, h] = cell(P[i], P[i + 1], P[i + 2]), k = (h | 0) * A + (a | 0) % A; far[k] = Math.max(far[k], Math.hypot(P[i] - cx, P[i + 2] - cz)); }
  return ([x, y, z]) => { if (y < lo[1] || y > hi[1]) return false; const [a, h] = cell(x, y, z), r = Math.hypot(x - cx, z - cz), u = a - .5, i = Math.floor(u), f = u - i, row = (h | 0) * A; return r <= far[row + (i + A) % A] * (1 - f) + far[row + (i + 1) % A] * f; };
}
/** foliage: some of the leaf cards, made larger so that the crown stays as dense, but not wider */
export function thin(p, target) {
  if (triangles(p) <= target) return p; const all = pieces(p).map((q, i) => [scramble(i + 1), q]).sort((a, b) => a[0] - b[0]).map(q => q[1]), sum = all.reduce((s, q) => s + q.area, 0), keep = []; let n = 0, area = 0;
  for (const q of all) { if (n && n + q.t.length > target) continue; keep.push(q); n += q.t.length; area += q.area; } 
  return pick(p, keep, Math.min(2.5, Math.sqrt(sum / Math.max(area, 1e-9))), crown(p));
}
/** leaves out loose pieces smaller than `size` metres (screws, hinges, joints) */
export function prune(p, size) { const all = pieces(p), keep = all.filter(q => Math.hypot(q.hi[0] - q.lo[0], q.hi[1] - q.lo[1], q.hi[2] - q.lo[2]) >= size); return keep.length === all.length ? p : pick(p, keep); }

/** solids: corners that fall into the same cell become one; the cell size is searched */
export function cluster(p, target) {
  if (triangles(p) <= target) return p; const P = p.position, I = indexOf(p), nv = P.length / 3, lo = [1e9, 1e9, 1e9], hi = [-1e9, -1e9, -1e9]; for (let i = 0; i < P.length; i++) { lo[i % 3] = Math.min(lo[i % 3], P[i]); hi[i % 3] = Math.max(hi[i % 3], P[i]); }
  const size = Math.max(hi[0] - lo[0], hi[1] - lo[1], hi[2] - lo[2]), cell = new Float64Array(nv), run = s => { for (let v = 0; v < nv; v++) { const q = k => Math.round((P[v * 3 + k] - lo[k]) / s); cell[v] = (q(0) * 4096 + q(1)) * 4096 + q(2); } let n = 0; for (let i = 0; i < I.length; i += 3) if (whole(i)) n++; return n; }, whole = i => cell[I[i]] !== cell[I[i + 1]] && cell[I[i + 1]] !== cell[I[i + 2]] && cell[I[i]] !== cell[I[i + 2]];
  let a = size / 2048, b = size, best = b; for (let k = 0; k < 9; k++) { const m = Math.sqrt(a * b); if (run(m) > target) a = m; else best = b = m; } if (!run(best)) { run(best = a); }
  const mean = new Map(); for (let v = 0; v < nv; v++) { let q = mean.get(cell[v]); if (!q) mean.set(cell[v], q = [0, 0, 0, 0]); for (let k = 0; k < 3; k++) q[k] += P[v * 3 + k]; q[3]++; }
  const at = new Map(), src = [], pos = [], idx = []; for (let i = 0; i < I.length; i += 3) if (whole(i)) for (let c = 0; c < 3; c++) { const v = I[i + c], key = `${cell[v]}|${p.ids ? p.ids[v * 2] : 0}`; let j = at.get(key); if (j === undefined) { at.set(key, j = src.length); src.push(v); const q = mean.get(cell[v]); pos.push(q[0] / q[3], q[1] / q[3], q[2] / q[3]); } idx.push(j); }
  return gather({ ...p, normal: undefined }, src, new Float32Array(pos), new Uint32Array(idx));
}

/** all parts of a thing with about `target` triangles together; leaf(part) tells which are foliage, glows(part) which are lamps: a lens stays a lens, it is what one sees of the thing in a mirror */
export function reduce(parts, target, leaf, glows = () => false) {
  const n = parts.map(triangles), sum = n.reduce((a, b) => a + b, 0); if (sum <= target) return parts; const solid = parts.reduce((s, p, i) => s + (leaf(p) ? 0 : n[i]), 0), wood = Math.min(solid, Math.max(8, Math.round(target * (solid === sum ? 1 : .2)))); // a tree is mostly crown
  return parts.map((p, i) => (leaf(p) ? thin(p, Math.max(4, Math.round((target - wood) * n[i] / (sum - solid)))) : cluster(p, Math.max(glows(p) ? 24 : 8, Math.round(wood * n[i] / solid)))));
}
