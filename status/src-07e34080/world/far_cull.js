// Only what the camera can see: every part of the far view is sorted by rings of distance and by sectors of 7.5 degrees around the building. One ring is one mesh; its index
// holds the circle twice, so that any range of directions is one piece of it (drawRange) and one draw call. Bounding spheres are of no use here: they always contain the camera.
import * as THREE from 'three';

const N = 48, TAU = 2 * Math.PI; // sectors
const _m = new THREE.Matrix4(), planes = new Float64Array(20), shown = new Uint8Array(N);

function frustum(camera) { // left, right, bottom, top and the plane of the eye, pointing inwards
  const e = _m.multiplyMatrices(camera.projectionMatrix, camera.matrixWorldInverse).elements;
  for (let j = 0; j < 4; j++) { const w = e[j * 4 + 3], x = e[j * 4], y = e[j * 4 + 1]; planes[j] = w + x; planes[4 + j] = w - x; planes[8 + j] = w + y; planes[12 + j] = w - y; planes[16 + j] = w; }
}

class Ring {
  constructor(index, off, hull, az, k = 3 /* corners per thing: 3 for triangles, 1 for points */, at = [0, 0]) { this.at = at; this.index = index; this.off = off; this.hull = hull; this.az = az; this.tris = off[N]; this.k = k; }
  /** geometry with the attributes of `base` and this part of its triangles; every user has its own one, because every camera sees another range */
  geometry(base) { const g = new THREE.BufferGeometry(); for (const [k, a] of Object.entries(base.attributes)) g.setAttribute(k, a); g.setIndex(this.index); g.boundingSphere = new THREE.Sphere(new THREE.Vector3(this.at[0], 0, this.at[1]), 6e4); g.setDrawRange(0, this.tris * this.k); return g; }
  #range(g) { // the longest gap in the circle stays out
    let a = -1, any = 0; for (let s = 0; s < N; s++) if (shown[s]) any++; else if (shown[(s + N - 1) % N]) a = s; if (a < 0) { g.setDrawRange(0, any ? this.tris * this.k : 0); return; }
    let run = 0, best = 0, end = a; for (let j = 0; j < N; j++) { const s = (a + j) % N; if (shown[s]) run = 0; else if (++run > best) { best = run; end = s; } }
    const from = (end + 1) % N, n = N - best; g.setDrawRange(this.off[from] * this.k, (this.off[from + n] - this.off[from]) * this.k);
  }
  /** what this camera sees (matrices up to date) */
  see(camera, g) {
    frustum(camera); const H = this.hull, off = this.off;
    for (let s = 0; s < N; s++) { let ok = off[s + 1] > off[s] ? 1 : 0; for (let p = 0; ok && p < 20; p += 4) { let out = true; for (let q = s * 24, e = q + 24; q < e; q += 3) if (planes[p] * H[q] + planes[p + 1] * H[q + 1] + planes[p + 2] * H[q + 2] + planes[p + 3] >= 0) { out = false; break; } if (out) ok = 0; } shown[s] = ok; }
    this.#range(g);
  }
  /** everything between two directions, angles atan2(z, x) around the building */
  turn(a0, a1, g) { for (let s = 0; s < N; s++) { const lo = this.az[s * 2], w = this.az[s * 2 + 1] - lo, d = ((lo - a0) % TAU + TAU) % TAU; shown[s] = this.off[s + 1] > this.off[s] && (d <= a1 - a0 || d + w >= TAU) ? 1 : 0; } this.#range(g); }
}

/** sorts the triangles of an indexed geometry -> [Ring], one per outer radius in `rings` (metres). spot(i, out): where vertex i stands, x y z in three.js axes; at: the building, x and z; pad, up: how far things reach beyond their spot */
export function wedges(geo, { at = [0, 0], rings = [Infinity], spot = null, pad = 0, up = 0, points = false } = {}) {
  const [CX, CZ] = at, K = points ? 1 : 3, I = points ? Uint32Array.from({ length: geo.attributes.position.count }, (_, i) => i) : geo.index.array, T = I.length / K, P = geo.attributes.position.array, n = geo.attributes.position.count, A = new Float32Array(n), R = new Float32Array(n), Y = new Float32Array(n), v = [0, 0, 0], M = rings.length;
  for (let i = 0; i < n; i++) { if (spot) spot(i, v); else { v[0] = P[i * 3]; v[1] = P[i * 3 + 1]; v[2] = P[i * 3 + 2]; } const x = v[0] - CX, z = v[2] - CZ; A[i] = Math.atan2(z, x); R[i] = Math.sqrt(x * x + z * z); Y[i] = v[1]; }
  const cell = new Uint16Array(T), count = new Uint32Array(M * N), B = new Float32Array(M * N * 6); for (let q = 0; q < B.length; q += 6) { B[q] = B[q + 2] = B[q + 4] = Infinity; B[q + 1] = B[q + 5] = -Infinity; } // per cell: angles from the middle of the sector, radii, heights
  for (let t = 0; t < T; t++) { // a triangle belongs to the cell of its first corner; the limits of the cell are those of all its triangles
    const a = I[t * K]; let k = 0; while (k < M - 1 && R[a] >= rings[k]) k++; const s = Math.floor((A[a] / TAU + 1) * N) % N, c = k * N + s, b = c * 6, mid = (s + .5) / N * TAU; cell[t] = c; count[c]++;
    for (let j = 0; j < K; j++) { const i = I[t * K + j], r = R[i], y = Y[i], e = pad ? pad / Math.max(r, 1) : 0; let d = A[i] - mid; if (d < -Math.PI) d += TAU; if (d > Math.PI) d -= TAU; if (d - e < B[b]) B[b] = d - e; if (d + e > B[b + 1]) B[b + 1] = d + e; if (r - pad < B[b + 2]) B[b + 2] = r - pad; if (r + pad > B[b + 3]) B[b + 3] = r + pad; if (y < B[b + 4]) B[b + 4] = y; if (y + up > B[b + 5]) B[b + 5] = y + up; }
  }
  const parts = []; for (let k = 0; k < M; k++) {
    const off = new Uint32Array(2 * N + 1), hull = new Float32Array(N * 24), az = new Float32Array(N * 2); for (let s = 0; s < 2 * N; s++) off[s + 1] = off[s] + count[k * N + s % N];
    for (let s = 0; s < N; s++) {
      const b = (k * N + s) * 6, mid = (s + .5) / N * TAU, a0 = B[b], a1 = B[b + 1]; if (!count[k * N + s]) continue; az[s * 2] = mid + a0; az[s * 2 + 1] = mid + a1; const far = B[b + 3] / Math.max(.2, Math.cos(Math.min(1.3, (a1 - a0) / 2))); let q = s * 24; // the arc bulges over its chord
      for (const r of [Math.max(0, B[b + 2]), far]) for (const a of [mid + a0, mid + a1]) for (const y of [B[b + 4], B[b + 5]]) { hull[q++] = CX + r * Math.cos(a); hull[q++] = y; hull[q++] = CZ + r * Math.sin(a); }
    }
    parts.push({ off, hull, az, at: off.slice(0, N), J: new Uint32Array(off[N] * 2 * K) });
  }
  for (let t = 0; t < T; t++) { const c = cell[t], p = parts[Math.floor(c / N)], J = p.J, o = p.at[c % N]++ * K; for (let j = 0; j < K; j++) J[o + j] = I[t * K + j]; }
  return parts.filter(p => p.off[N]).map(({ off, hull, az, J }) => { J.copyWithin(off[N] * K, 0, off[N] * K); return new Ring(new THREE.BufferAttribute(J, 1), off, hull, az, K, at); });
}
