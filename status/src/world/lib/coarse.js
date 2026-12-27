// Coarse model of a merged mesh for the distance: edges shorter than `t` metres (chamfers, seams, small round parts) collapse. The faces that stay keep their planes, their normals and
// texture coordinates and meet in a sharp corner again: a chamfered box (44 triangles) becomes a plain one (12). Slats, strips of light and other pieces that would lose much of their surface stay as they are.
// Runs in slices, long after the first picture.
import * as THREE from 'three';
import { freeAfterUpload } from '../../render/mat_geometry.js';

/** what coarse() reads. To be taken before the first upload: afterwards the attributes have lost their arrays. bright: Set of material rows that shine, their surface has to stay the same */
export const sourceOf = (g, from = 0, bright = null) => ({ index: g.index.array, from, bright, data: Object.entries(g.attributes).map(([name, a]) => (a.isInterleavedBufferAttribute ? { name, size: a.itemSize, norm: a.normalized, array: a.data.array, stride: a.data.stride, at: a.offset, one: a.data } : { name, size: a.itemSize, norm: a.normalized, array: a.array, stride: a.itemSize, at: 0 })) });

/** generator -> geometry with buffers of its own. from = first index that counts, limit × t = largest thing that shrinks to a point. thin (phones, afar.js): pieces that would vanish and whose faces are narrower than this do vanish, unless they shine */
export function* coarse({ index: I, from, data, bright }, t, limit = 1.6, thin = 0) {
  const P = data.find(d => d.name === 'position').array, nv = P.length / 3, n = I.length - from, size = 1 << Math.ceil(Math.log2(nv * 1.6)), mask = size - 1, K = 5000;
  // 1. vertices at the same place are one corner (.2 mm)
  const table = new Int32Array(size).fill(-1), corner = new Int32Array(nv).fill(-1), Q = new Int32Array(nv * 3), first = new Int32Array(nv), T = new Int32Array(n); let nc = 0; for (let i = 0; i < Q.length; i++) Q[i] = Math.round(P[i] * K); yield;
  for (let i = 0; i < n; i++) {
    const v = I[from + i]; let c = corner[v]; if (c < 0) { const x = Q[v * 3], y = Q[v * 3 + 1], z = Q[v * 3 + 2]; let h = (Math.imul(x, 73856093) ^ Math.imul(y, 19349663) ^ Math.imul(z, 83492791)); h = (h ^ h >>> 15) & mask;
      for (;; h = (h + 1) & mask) { c = table[h]; if (c < 0) { c = table[h] = nc; first[nc++] = v; break; } const w = first[c] * 3; if (Q[w] === x && Q[w + 1] === y && Q[w + 2] === z) break; } corner[v] = c; }
    T[i] = c; if (i % 60000 === 59999) yield;
  }
  yield;
  // 2. short edges, shortest first; a group of corners never grows beyond the limit, so tubes and curves stay what they are
  const B = 24, count = new Int32Array(B + 1), t2 = t * t, slot = (a, b) => { const u = first[a] * 3, w = first[b] * 3, d = (P[u] - P[w]) ** 2 + (P[u + 1] - P[w + 1]) ** 2 + (P[u + 2] - P[w + 2]) ** 2; return a !== b && d <= t2 ? Math.min(B - 1, Math.floor(Math.sqrt(d) / t * B)) : -1; };
  const S = new Int8Array(n); for (let i = 0; i < n; i++) { const k = i % 3, s = S[i] = slot(T[i], T[k === 2 ? i - 2 : i + 1]); if (s >= 0) count[s + 1]++; } yield; for (let i = 0; i < B; i++) count[i + 1] += count[i];
  const E = new Int32Array(count[B]); for (let i = 0; i < n; i++) if (S[i] >= 0) E[count[S[i]]++] = i; yield;
  const up = new Int32Array(nc), box = new Float32Array(nc * 6), root = i => { while (up[i] !== i) i = up[i] = up[up[i]]; return i; }, L = (t * limit) ** 2; for (let i = 0; i < nc; i++) { up[i] = i; const v = first[i] * 3; for (let c = 0; c < 3; c++) box[i * 6 + c] = box[i * 6 + 3 + c] = P[v + c]; }
  for (let e = 0; e < E.length; e++) {
    const i = E[e], x = root(T[i]), y = root(T[i % 3 === 2 ? i - 2 : i + 1]); if (x === y) continue; const X = x * 6, Y = y * 6; let d = 0; for (let c = 0; c < 3; c++) d += (Math.max(box[X + 3 + c], box[Y + 3 + c]) - Math.min(box[X + c], box[Y + c])) ** 2; if (d > L) continue;
    up[y] = x; for (let c = 0; c < 3; c++) { box[X + c] = Math.min(box[X + c], box[Y + c]); box[X + 3 + c] = Math.max(box[X + 3 + c], box[Y + 3 + c]); } if (e % 30000 === 29999) yield;
  }
  yield;
  // 3. where the groups meet: least squares over the planes of all faces that stay (weight = area), held to the middle of the group where these leave it open
  const group = new Int32Array(nc).fill(-1); let ng = 0; for (let i = 0; i < nc; i++) { const r = root(i); if (r !== i && group[r] < 0) group[r] = ng++; } const M = new Float64Array(ng * 14); for (let i = 0; i < nc; i++) { const g = group[root(i)]; if (g < 0) continue; const v = first[i] * 3, o = g * 14; M[o + 10] += P[v]; M[o + 11] += P[v + 1]; M[o + 12] += P[v + 2]; M[o + 13]++; }
  for (let i = 0; i < n; i += 3) {
    if (i % 60000 === 0) yield; const a = root(T[i]), b = root(T[i + 1]), c = root(T[i + 2]); if (a === b || b === c || c === a || group[a] < 0 && group[b] < 0 && group[c] < 0) continue;
    const u = I[from + i] * 3, v = I[from + i + 1] * 3, w = I[from + i + 2] * 3, ax = P[v] - P[u], ay = P[v + 1] - P[u + 1], az = P[v + 2] - P[u + 2], bx = P[w] - P[u], by = P[w + 1] - P[u + 1], bz = P[w + 2] - P[u + 2]; let x = ay * bz - az * by, y = az * bx - ax * bz, z = ax * by - ay * bx; const A = Math.hypot(x, y, z); if (A < 1e-10) continue; x /= A; y /= A; z /= A; const d = x * P[u] + y * P[u + 1] + z * P[u + 2];
    for (let k = 0; k < 3; k++) { const g = group[k ? k > 1 ? c : b : a]; if (g < 0) continue; const o = g * 14; M[o] += A * x * x; M[o + 1] += A * x * y; M[o + 2] += A * x * z; M[o + 3] += A * y * y; M[o + 4] += A * y * z; M[o + 5] += A * z * z; M[o + 6] += A * x * d; M[o + 7] += A * y * d; M[o + 8] += A * z * d; M[o + 9] += A; }
  }
  for (let g = 0; g < ng; g++) {
    const o = g * 14, k = 1 / M[o + 13], x = M[o + 10] * k, y = M[o + 11] * k, z = M[o + 12] * k, e = M[o + 9] * 2e-3 + 1e-12, a = M[o] + e, b = M[o + 1], c = M[o + 2], d = M[o + 3] + e, f = M[o + 4], h = M[o + 5] + e, X = M[o + 6] + e * x, Y = M[o + 7] + e * y, Z = M[o + 8] + e * z, D = a * (d * h - f * f) - b * (b * h - f * c) + c * (b * f - d * c); let p = x, q = y, r = z;
    if (D > 0) { const u = (X * (d * h - f * f) - b * (Y * h - f * Z) + c * (Y * f - d * Z)) / D, v = (a * (Y * h - f * Z) - X * (b * h - f * c) + c * (b * Z - Y * c)) / D, w = (a * (d * Z - Y * f) - b * (b * Z - Y * c) + X * (b * f - d * c)) / D; if ((u - x) ** 2 + (v - y) ** 2 + (w - z) ** 2 < L) { p = u; q = v; r = w; } } M[o] = p; M[o + 1] = q; M[o + 2] = r;
  }
  yield;
  // 4. a connected piece that would lose a quarter of its surface (lights: 3 %) keeps all its corners, unless it is tiny
  const piece = Int32Array.from({ length: nc }, (_, i) => i), of = i => { while (piece[i] !== i) i = piece[i] = piece[piece[i]]; return i; }; for (let i = 0; i < n; i += 3) { const a = of(T[i]), b = of(T[i + 1]); if (a !== b) piece[b] = a; const c = of(T[i + 2]), d = of(a); if (c !== d) piece[c] = d; } yield;
  const area = new Float32Array(nc * 2), high = thin ? new Float32Array(nc) : null /* height of its faces times their area */, longest = (a, b, c) => { let m = 1e-12; for (const [p, q] of [[a, b], [b, c], [c, a]]) { const d = (P[p] - P[q]) ** 2 + (P[p + 1] - P[q + 1]) ** 2 + (P[p + 2] - P[q + 2]) ** 2; if (d > m) m = d; } return Math.sqrt(m); }, ext = box.fill(0), at = c => { const r = root(c), g = group[r]; if (g >= 0) { at.a = M; return g * 14; } at.a = P; return first[r] * 3; }, size2 = (A, a, B, b, C, c) => { const ax = B[b] - A[a], ay = B[b + 1] - A[a + 1], az = B[b + 2] - A[a + 2], bx = C[c] - A[a], by = C[c + 1] - A[a + 1], bz = C[c + 2] - A[a + 2]; return Math.hypot(ay * bz - az * by, az * bx - ax * bz, ax * by - ay * bx); };
  for (let i = 0; i < nc; i++) { const q = of(i), v = first[i] * 3, w = first[q] * 3; for (let c = 0; c < 3; c++) { const d = P[v + c] - P[w + c]; if (d < ext[q * 6 + c]) ext[q * 6 + c] = d; if (d > ext[q * 6 + 3 + c]) ext[q * 6 + 3 + c] = d; } } yield;
  for (let i = 0; i < n; i += 3) {
    const q = of(T[i]) * 2, A = size2(P, I[from + i] * 3, P, I[from + i + 1] * 3, P, I[from + i + 2] * 3); area[q] += A; if (high) high[q >> 1] += A * A / longest(I[from + i] * 3, I[from + i + 1] * 3, I[from + i + 2] * 3); const a = root(T[i]), b = root(T[i + 1]), c = root(T[i + 2]); if (a === b || b === c || c === a) continue;
    const x = at(a), X = at.a, y = at(b), Y = at.a, z = at(c); area[q + 1] += size2(X, x, Y, y, at.a, z); if (i % 60000 === 0) yield;
  }
  const mat = bright?.size ? data.find(d => d.name === 'aMat') : null; for (let i = 0; i < nc; i++) { const q = of(i), o = q * 6, lit = !!mat && bright.has(mat.array[first[q] * mat.stride + mat.at]); if (area[q * 2 + 1] < (lit ? .97 : .75) * area[q * 2] && (ext[o + 3] - ext[o]) ** 2 + (ext[o + 4] - ext[o + 1]) ** 2 + (ext[o + 5] - ext[o + 2]) ** 2 > L * 4 && !(high && !lit && high[q] < thin * area[q * 2])) { up[i] = i; group[i] = -1; } } yield;
  // 5. buffers of its own with the vertices that are left
  const keep = new Int32Array(n / 3); let nt = 0; for (let i = 0; i < n; i += 3) { const a = root(T[i]), b = root(T[i + 1]), c = root(T[i + 2]); if (a !== b && b !== c && c !== a) keep[nt++] = i; } yield;
  const next = new Int32Array(nv).fill(-1), J = new Uint32Array(nt * 3), from_ = new Int32Array(nt * 3); let m = 0; for (let i = 0; i < nt; i++) for (let k = 0; k < 3; k++) { const v = I[from + keep[i] + k]; if (next[v] < 0) { next[v] = m; from_[m++] = v; } J[i * 3 + k] = next[v]; } yield;
  const g = new THREE.BufferGeometry(), blocks = new Map(), pick = (A, s) => { const O = new A.constructor(m * s); for (let i = 0; i < m; i++) for (let c = 0, a = from_[i] * s, o = i * s; c < s; c++) O[o + c] = A[a + c]; return O; };
  for (const d of data) { if (d.one) { if (!blocks.has(d.one)) blocks.set(d.one, new THREE.InterleavedBuffer(pick(d.array, d.stride), d.stride)); g.setAttribute(d.name, new THREE.InterleavedBufferAttribute(blocks.get(d.one), d.size, d.at, d.norm)); } else g.setAttribute(d.name, new THREE.BufferAttribute(pick(d.array, d.stride), d.size, d.norm)); }
  const O = g.attributes.position.array; for (let i = 0; i < m; i++) { const q = group[root(corner[from_[i]])]; if (q >= 0) { O[i * 3] = M[q * 14]; O[i * 3 + 1] = M[q * 14 + 1]; O[i * 3 + 2] = M[q * 14 + 2]; } }
  g.setIndex(new THREE.BufferAttribute(m > 65535 ? J : new Uint16Array(J), 1)); g.computeBoundingBox(); g.boundingSphere = g.boundingBox.getBoundingSphere(new THREE.Sphere()); freeAfterUpload(g); return g;
}
