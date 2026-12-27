// Geometry side of the material system: merge all primitives of a GLB node into one compact BufferGeometry (one draw call).
// Attributes: position f32x3 · normal i16x4n · uv f32x2 (metres) · aMat+aOffice u16x2 (interleaved) · color u8x4n (tint.rgb, ao.a) · uv1 u16x2n (lightmap) · aPane f32x4 · aWind u8x2n (bend, phase)
import * as THREE from 'three';
import { direct, lean } from '../core/quality.js';
import { free } from '../core/unpack.js';

const _m = new THREE.Matrix4(), _n = new THREE.Matrix3();

/** ids: material, office for every corner. Phones read both as one value (render/glsl/uber_vertex.glsl.js); `aOffice` is there for those who look for it by name */
export function named(g, ids) { const ib = new THREE.InterleavedBuffer(ids, 2); g.setAttribute('aMat', new THREE.InterleavedBufferAttribute(ib, direct ? 2 : 1, 0, direct)); g.setAttribute('aOffice', new THREE.InterleavedBufferAttribute(ib, 1, 1, false)); return g; }
/** plain Float32 view of an attribute (handles quantised, normalised and interleaved sources) */
export function floats(a, size = a.itemSize) {
  const n = a.count, s = a.itemSize;
  if (!a.isInterleavedBufferAttribute && a.array instanceof Float32Array && s === size) return a.array;
  const out = new Float32Array(n * size), get = [a.getX, a.getY, a.getZ, a.getW];
  for (let c = 0; c < Math.min(s, size); c++) { const g = get[c]; for (let i = 0; i < n; i++) out[i * size + c] = g.call(a, i); }
  return out;
}

/**
 * parts: [{ geometry, matrix?: Matrix4, material: index, office?: number }]
 * opts: { uv1, pane, wind, color: 'auto'|true|false, office: bool }
 */
export const mergeParts = (parts, opts) => { const it = merging(parts, opts); let r; do r = it.next(); while (!r.done); return r.value; };
/** the same in steps, a part each: a storey is large, and between two of them there is time for a picture */
export function* merging(parts, opts = {}) {
  let nv = 0, ni = 0, anyColor = false, anyUv1 = false, anyPane = false, anyWind = false;
  for (const p of parts) {
    const g = p.geometry, a = g.attributes; p.nv = a.position.count; p.ni = g.index ? g.index.count : p.nv; nv += p.nv; ni += p.ni;
    anyColor ||= !!a.color; anyUv1 ||= !!a.uv1; anyPane ||= !!a._pane; anyWind ||= !!a._wind;
  }
  const pos = new Float32Array(nv * 3), nor = new Int16Array(nv * 4), uv = new Float32Array(nv * 2), ids = new Uint16Array(nv * 2);
  const col = anyColor || opts.color === true ? new Uint8Array(nv * 4).fill(255) : null, uv1 = anyUv1 ? new Uint16Array(nv * 2) : null;
  const pane = anyPane && opts.pane !== false ? new Float32Array(nv * 4) : null, wind = anyWind || opts.wind ? new Uint8Array(nv * 4) : null;
  const idx = nv > 65535 ? new Uint32Array(ni) : new Uint16Array(ni);
  const box = new THREE.Box3(); let v0 = 0, i0 = 0;
  const temp = [], num = (a, size) => { const r = floats(a, size); if (lean && r !== a.array) temp.push(r.buffer); return r; }; // phones: the lists made only for the merge go back at once, not at some later clean-up
  for (const p of parts) {
    const g = p.geometry, a = g.attributes, n = p.nv, P = num(a.position, 3); let N = a.normal ? num(a.normal, 3) : null, flip = false;
    if (!N) { const t = g.clone(); t.computeVertexNormals(); N = num(t.attributes.normal, 3); }
    if (p.matrix && !isIdentity(p.matrix)) {
      _m.copy(p.matrix); _n.getNormalMatrix(_m); flip = _m.determinant() < 0; const e = _m.elements, q = _n.elements;
      for (let i = 0, k = 0, o = v0 * 3; i < n; i++, k += 3, o += 3) { const x = P[k], y = P[k + 1], z = P[k + 2]; pos[o] = e[0] * x + e[4] * y + e[8] * z + e[12]; pos[o + 1] = e[1] * x + e[5] * y + e[9] * z + e[13]; pos[o + 2] = e[2] * x + e[6] * y + e[10] * z + e[14]; }
      for (let i = 0, k = 0, o = v0 * 4; i < n; i++, k += 3, o += 4) { const x = N[k], y = N[k + 1], z = N[k + 2]; let a0 = q[0] * x + q[3] * y + q[6] * z, a1 = q[1] * x + q[4] * y + q[7] * z, a2 = q[2] * x + q[5] * y + q[8] * z; const l = 32767 / (Math.hypot(a0, a1, a2) || 1); nor[o] = a0 * l; nor[o + 1] = a1 * l; nor[o + 2] = a2 * l; }
    } else {
      pos.set(P.length === n * 3 ? P : P.subarray(0, n * 3), v0 * 3);
      for (let i = 0, k = 0, o = v0 * 4; i < n; i++, k += 3, o += 4) { const l = 32767 / (Math.hypot(N[k], N[k + 1], N[k + 2]) || 1); nor[o] = N[k] * l; nor[o + 1] = N[k + 1] * l; nor[o + 2] = N[k + 2] * l; }
    }
    if (direct) { const S = a._mat_seen?.array; for (let i = 0, o = v0 * 4 + 3; i < n; i++, o += 4) nor[o] = S ? S[i] : 255; } // where a corner can be seen from (world/lib/afar.js), on its way to the lists of corners; on the graphics card nothing of it is left
    if (a.uv) uv.set(num(a.uv, 2).subarray(0, n * 2), v0 * 2);
    const off = a._office ? num(a._office, 1) : null, fo = p.office || 0;
    for (let i = 0, o = v0 * 2; i < n; i++, o += 2) { ids[o] = p.material; ids[o + 1] = off ? Math.round(off[i]) : fo; }
    if (col && a.color) { const C = num(a.color, a.color.itemSize), s = a.color.itemSize; for (let i = 0, o = v0 * 4; i < n; i++, o += 4) { const k = i * s; col[o] = C[k] * 255 + .5; col[o + 1] = C[k + 1] * 255 + .5; col[o + 2] = C[k + 2] * 255 + .5; col[o + 3] = s > 3 ? C[k + 3] * 255 + .5 : 255; } }
    if (uv1) { if (a.uv1) { const U = num(a.uv1, 2); for (let i = 0, o = v0 * 2; i < n * 2; i++, o++) uv1[o] = Math.min(1, Math.max(0, U[i])) * 65535 + .5; } else for (let i = v0 * 2; i < (v0 + n) * 2; i++) uv1[i] = 65535; }
    if (pane && a._pane) pane.set(num(a._pane, 4).subarray(0, n * 4), v0 * 4);
    if (wind && a._wind) { const W = num(a._wind, 2); for (let i = 0, o = v0 * 4; i < n; i++, o += 4) { wind[o] = Math.min(1, Math.max(0, W[i * 2])) * 255; wind[o + 1] = (W[i * 2 + 1] - Math.floor(W[i * 2 + 1])) * 255; } }
    const I = g.index?.array;
    if (I) { if (flip) for (let i = 0; i < p.ni; i += 3) { idx[i0 + i] = I[i] + v0; idx[i0 + i + 1] = I[i + 2] + v0; idx[i0 + i + 2] = I[i + 1] + v0; } else for (let i = 0; i < p.ni; i++) idx[i0 + i] = I[i] + v0; }
    else for (let i = 0; i < p.ni; i++) idx[i0 + i] = v0 + i;
    v0 += n; i0 += p.ni; while (temp.length) free(temp.pop()); yield;
  }
  const out = new THREE.BufferGeometry(), A = (n, arr, s, norm = false) => out.setAttribute(n, new THREE.BufferAttribute(arr, s, norm));
  A('position', pos, 3); A('normal', nor, 4, true); A('uv', uv, 2);
  named(out, ids);
  if (col) A('color', col, 4, true); if (uv1) A('uv1', uv1, 2, true); if (pane) A('aPane', pane, 4); if (wind) A('aWind', wind, 4, true);
  out.setIndex(new THREE.BufferAttribute(idx, 1)); box.setFromArray(pos); out.boundingBox = box; out.boundingSphere = box.getBoundingSphere(new THREE.Sphere());
  return out;
}

/**
 * Light from the irradiance volume is sampled per vertex: bisect the edges longer than `max` metres of all triangles without a lightmap (uv1 missing or 1,1).
 * Every such edge is cut at its middle whatever triangle it belongs to, so neighbours stay closed. Works in place on any indexed geometry, loaded or merged; new triangles stand at the end of its own index.
 * Returns the number of new vertices, 0 = untouched: a second call changes nothing.
 */
export function splitLong(g, max = 2.2) {
  const P = floats(g.attributes.position, 3), uv1 = g.attributes.uv1, m2 = max * max, todo = [], keep = [], I = g.index?.array ?? Uint32Array.from({ length: P.length / 3 }, (_, i) => i), baked = v => uv1 && uv1.getX(v) < .9999;
  const len = (a, b) => (P[a * 3] - P[b * 3]) ** 2 + (P[a * 3 + 1] - P[b * 3 + 1]) ** 2 + (P[a * 3 + 2] - P[b * 3 + 2]) ** 2;
  for (let i = 0; i < I.length; i += 3) { const a = I[i], b = I[i + 1], c = I[i + 2]; ((len(a, b) <= m2 && len(b, c) <= m2 && len(c, a) <= m2) || baked(a) || baked(b) || baked(c) ? keep : todo).push(a, b, c); } if (!todo.length) return 0;
  const n0 = P.length / 3, from = [], X = [], mid = new Map(), at = v => (v < n0 ? [P[v * 3], P[v * 3 + 1], P[v * 3 + 2]] : X[v - n0]), d = (a, b) => (a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2 + (a[2] - b[2]) ** 2, half = (a, b) => Math.fround((a + b) / 2);
  while (todo.length) { const c = todo.pop(), b = todo.pop(), a = todo.pop(), A = at(a), B = at(b), C = at(c), ab = d(A, B), bc = d(B, C), ca = d(C, A), l = Math.max(ab, bc, ca); if (l <= m2) { keep.push(a, b, c); continue; }
    const [p, q, r] = l === ab ? [a, b, c] : l === bc ? [b, c, a] : [c, a, b], key = Math.min(p, q) * 67108864 + Math.max(p, q); let m = mid.get(key); if (m === undefined) { const U = at(p), V = at(q); m = n0 + from.length; from.push([p, q]); X.push([half(U[0], V[0]), half(U[1], V[1]), half(U[2], V[2])]); mid.set(key, m); } todo.push(p, m, r, m, q, r); }
  const n = n0 + from.length, grow = (old, s, copy) => { const a = new old.constructor(n * s); a.set(old.subarray(0, n0 * s)); from.forEach(([p, q], k) => { const o = (n0 + k) * s; for (let c = 0; c < s; c++) a[o + c] = copy ? a[p * s + c] : (a[p * s + c] + a[q * s + c]) / 2; }); return a; }, done = new Map();
  for (const [k, a] of Object.entries(g.attributes)) {
    if (k === 'position') { const Q = grow(P, 3); X.forEach((v, i) => Q.set(v, (n0 + i) * 3)); g.setAttribute(k, new THREE.BufferAttribute(Q, 3)); continue; }
    if (a.isInterleavedBufferAttribute && /^a(Mat|Office)$/.test(k)) { if (!done.has(a.data)) { a.data.array = grow(a.data.array, a.data.stride, true); a.data.count = n; done.set(a.data, 1); } continue; } // the id pair of a merged geometry stays interleaved
    const s = a.itemSize, src = a.isInterleavedBufferAttribute ? (() => { const f = new a.data.array.constructor(n0 * s), b = a.data; for (let i = 0; i < n0; i++) for (let c = 0; c < s; c++) f[i * s + c] = b.array[i * b.stride + a.offset + c]; return f; })() : a.array; g.setAttribute(k, new THREE.BufferAttribute(grow(src, s, /office|mat/i.test(k)), s, a.normalized));
  }
  g.setIndex(new THREE.BufferAttribute(n > 65535 ? new Uint32Array(keep) : new Uint16Array(keep), 1)); return from.length;
}

/** drop CPU copies after upload; position + index stay for picking / ray tracing */
export function freeAfterUpload(g, keep = ['position']) {
  const drop = function () { this.array = null; };
  for (const [k, a] of Object.entries(g.attributes)) { if (keep.includes(k)) continue; if (a.isInterleavedBufferAttribute) a.data.onUpload(drop); else a.onUpload(drop); }
  return g;
}
export const isIdentity = m => { const e = m.elements; for (let i = 0; i < 16; i++) if (Math.abs(e[i] - (i % 5 === 0 ? 1 : 0)) > 1e-9) return false; return true; };
