// Geometry side of the material system: merge all primitives of a GLB node into one compact BufferGeometry (one draw call).
// Attributes: position f32x3 · normal i16x4n · uv f32x2 (metres) · aMat+aOffice u16x2 (interleaved) · color u8x4n (tint.rgb, ao.a) · uv1 u16x2n (lightmap) · aPane f32x4 · aWind u8x2n (bend, phase)
import * as THREE from 'three';

const _m = new THREE.Matrix4(), _n = new THREE.Matrix3();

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
export function mergeParts(parts, opts = {}) {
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
  for (const p of parts) {
    const g = p.geometry, a = g.attributes, n = p.nv, P = floats(a.position, 3); let N = a.normal ? floats(a.normal, 3) : null, flip = false;
    if (!N) { const t = g.clone(); t.computeVertexNormals(); N = floats(t.attributes.normal, 3); }
    if (p.matrix && !isIdentity(p.matrix)) {
      _m.copy(p.matrix); _n.getNormalMatrix(_m); flip = _m.determinant() < 0; const e = _m.elements, q = _n.elements;
      for (let i = 0, k = 0, o = v0 * 3; i < n; i++, k += 3, o += 3) { const x = P[k], y = P[k + 1], z = P[k + 2]; pos[o] = e[0] * x + e[4] * y + e[8] * z + e[12]; pos[o + 1] = e[1] * x + e[5] * y + e[9] * z + e[13]; pos[o + 2] = e[2] * x + e[6] * y + e[10] * z + e[14]; }
      for (let i = 0, k = 0, o = v0 * 4; i < n; i++, k += 3, o += 4) { const x = N[k], y = N[k + 1], z = N[k + 2]; let a0 = q[0] * x + q[3] * y + q[6] * z, a1 = q[1] * x + q[4] * y + q[7] * z, a2 = q[2] * x + q[5] * y + q[8] * z; const l = 32767 / (Math.hypot(a0, a1, a2) || 1); nor[o] = a0 * l; nor[o + 1] = a1 * l; nor[o + 2] = a2 * l; }
    } else {
      pos.set(P.length === n * 3 ? P : P.subarray(0, n * 3), v0 * 3);
      for (let i = 0, k = 0, o = v0 * 4; i < n; i++, k += 3, o += 4) { const l = 32767 / (Math.hypot(N[k], N[k + 1], N[k + 2]) || 1); nor[o] = N[k] * l; nor[o + 1] = N[k + 1] * l; nor[o + 2] = N[k + 2] * l; }
    }
    if (a.uv) uv.set(floats(a.uv, 2).subarray(0, n * 2), v0 * 2);
    const off = a._office ? floats(a._office, 1) : null, fo = p.office || 0;
    for (let i = 0, o = v0 * 2; i < n; i++, o += 2) { ids[o] = p.material; ids[o + 1] = off ? Math.round(off[i]) : fo; }
    if (col && a.color) { const C = floats(a.color, a.color.itemSize), s = a.color.itemSize; for (let i = 0, o = v0 * 4; i < n; i++, o += 4) { const k = i * s; col[o] = C[k] * 255 + .5; col[o + 1] = C[k + 1] * 255 + .5; col[o + 2] = C[k + 2] * 255 + .5; col[o + 3] = s > 3 ? C[k + 3] * 255 + .5 : 255; } }
    if (uv1) { if (a.uv1) { const U = floats(a.uv1, 2); for (let i = 0, o = v0 * 2; i < n * 2; i++, o++) uv1[o] = Math.min(1, Math.max(0, U[i])) * 65535 + .5; } else for (let i = v0 * 2; i < (v0 + n) * 2; i++) uv1[i] = 65535; }
    if (pane && a._pane) pane.set(floats(a._pane, 4).subarray(0, n * 4), v0 * 4);
    if (wind && a._wind) { const W = floats(a._wind, 2); for (let i = 0, o = v0 * 4; i < n; i++, o += 4) { wind[o] = Math.min(1, Math.max(0, W[i * 2])) * 255; wind[o + 1] = (W[i * 2 + 1] - Math.floor(W[i * 2 + 1])) * 255; } }
    const I = g.index?.array;
    if (I) { if (flip) for (let i = 0; i < p.ni; i += 3) { idx[i0 + i] = I[i] + v0; idx[i0 + i + 1] = I[i + 2] + v0; idx[i0 + i + 2] = I[i + 1] + v0; } else for (let i = 0; i < p.ni; i++) idx[i0 + i] = I[i] + v0; }
    else for (let i = 0; i < p.ni; i++) idx[i0 + i] = v0 + i;
    v0 += n; i0 += p.ni;
  }
  const out = new THREE.BufferGeometry(), A = (n, arr, s, norm = false) => out.setAttribute(n, new THREE.BufferAttribute(arr, s, norm));
  A('position', pos, 3); A('normal', nor, 4, true); A('uv', uv, 2);
  const ib = new THREE.InterleavedBuffer(ids, 2); out.setAttribute('aMat', new THREE.InterleavedBufferAttribute(ib, 1, 0, false)); out.setAttribute('aOffice', new THREE.InterleavedBufferAttribute(ib, 1, 1, false));
  if (col) A('color', col, 4, true); if (uv1) A('uv1', uv1, 2, true); if (pane) A('aPane', pane, 4); if (wind) A('aWind', wind, 4, true);
  out.setIndex(new THREE.BufferAttribute(idx, 1)); box.setFromArray(pos); out.boundingBox = box; out.boundingSphere = box.getBoundingSphere(new THREE.Sphere());
  return out;
}

/** drop CPU copies after upload; position + index stay for picking / ray tracing */
export function freeAfterUpload(g, keep = ['position']) {
  const drop = function () { this.array = null; };
  for (const [k, a] of Object.entries(g.attributes)) { if (keep.includes(k)) continue; if (a.isInterleavedBufferAttribute) a.data.onUpload(drop); else a.onUpload(drop); }
  return g;
}
export const isIdentity = m => { const e = m.elements; for (let i = 0; i < 16; i++) if (Math.abs(e[i] - (i % 5 === 0 ? 1 : 0)) > 1e-9) return false; return true; };
