// Vehicles of the far view, 20 triangles each; parked ones are static, moving ones follow lanes as a pure function of time.
import * as THREE from 'three';

/** two boxes of five faces, 20 triangles; the shader gives them the shape of the kind (VEHICLE in far_glsl.js). position: 0/1 along, -1/1 across, 0/1 up; aK: face (0 front, 1 back, 2 right, 3 left, 4 top), box */
export function vehicleGeometry() {
  const F = [[[1, -1, 0], [1, 1, 0], [1, 1, 1], [1, -1, 1]], [[0, 1, 0], [0, -1, 0], [0, -1, 1], [0, 1, 1]], [[0, -1, 0], [1, -1, 0], [1, -1, 1], [0, -1, 1]], [[1, 1, 0], [0, 1, 0], [0, 1, 1], [1, 1, 1]], [[0, -1, 1], [1, -1, 1], [1, 1, 1], [0, 1, 1]]], p = [], k = [], i = [];
  for (let b = 0; b < 2; b++) F.forEach((q, f) => { const s = p.length / 4; for (const c of q) { p.push(...c, 0); k.push(f, b, 0, 0); } i.push(s, s + 1, s + 2, s, s + 2, s + 3); });
  const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.BufferAttribute(new Int8Array(p), 4)); g.setAttribute('aK', new THREE.BufferAttribute(new Uint8Array(k), 4)); g.setIndex(i); return g;
}
/** moving ones: instanced */
export function vehicles(place, look, usage = THREE.StaticDrawUsage) { const b = vehicleGeometry(), g = new THREE.InstancedBufferGeometry(); for (const [k, a] of Object.entries(b.attributes)) g.setAttribute(k, a); g.setIndex(b.index); const P = new THREE.InstancedBufferAttribute(place, 4), L = new THREE.InstancedBufferAttribute(look, 4); P.setUsage(usage); g.setAttribute('aP', P); g.setAttribute('aL', L); g.instanceCount = place.length / 4; return g; }
/** parked ones: one plain mesh, so that it can be sorted by direction */
export function parked(place, look) { return spread(vehicleGeometry(), { aP: [place, 4, false], aL: [look, 4, false] }, place.length / 4); }

/** n copies of a small indexed geometry with one value of every attribute {name: [array, size, normalized]} per copy */
export function spread(b, attrs, n) {
  const g = new THREE.BufferGeometry(), m = b.attributes.position.count, I = b.index.array, J = new Uint32Array(I.length * n);
  for (const [k, a] of Object.entries(b.attributes)) { const v = new a.array.constructor(a.array.length * n); for (let i = 0; i < n; i++) v.set(a.array, i * a.array.length); g.setAttribute(k, new THREE.BufferAttribute(v, a.itemSize, a.normalized)); }
  for (const [k, [src, size, norm]] of Object.entries(attrs)) { const v = new src.constructor(m * n * size); for (let i = 0; i < n; i++) for (let j = 0; j < m; j++) for (let c = 0; c < size; c++) v[(i * m + j) * size + c] = src[i * size + c]; g.setAttribute(k, new THREE.BufferAttribute(v, size, !!norm)); }
  for (let i = 0; i < n; i++) for (let j = 0; j < I.length; j++) J[i * I.length + j] = I[j] + i * m; g.setIndex(new THREE.BufferAttribute(J, 1)); return g;
}

/** lanes -> { n, place, look, slope, head, update(t) }: x y z yaw of every vehicle at time t in seconds */
export function createTraffic(lane, start, info, density = 1) {
  const V = [], r = (s => () => { s = (s * 16807) % 2147483647; return s / 2147483647; })(4711), N = info.length / 4;
  for (let i = 0; i < N; i++) {
    const [L, v, dens, kind] = info.subarray(i * 4, i * 4 + 4); if (kind === 2) { const gap = 27 * 260; for (let k = 0; k < 6; k++) V.push({ i, L: Math.max(L + 200, gap), v: v, s0: 900 - k * 26.2, kind: 4, paint: 0, load: k === 0 ? 7 : 0 }); continue; }
    const n = Math.max(1, Math.round(L / 1000 * dens * density)), step = L / n; for (let k = 0; k < n; k++) { const big = r() < (kind === 1 ? .2 : .06), bus = big && r() < .3; V.push({ i, L, v, s0: (k + .15 + .7 * r()) * step, kind: big ? (bus ? 3 : 2) : r() < .7 ? 0 : 1, paint: Math.floor(r() ** 1.6 * 10), load: Math.floor(r() * 8) }); }
  }
  const n = V.length, place = new Float32Array(n * 4), look = new Uint8Array(n * 4), head = new Float32Array(n * 3); V.forEach((c, j) => look.set([c.kind, c.paint, Math.floor(r() * 256), c.load], j * 4));
  function update(t) {
    for (let j = 0; j < n; j++) {
      const c = V[j], a = start[c.i], b = start[c.i + 1], s = ((c.s0 + c.v * t) % c.L + c.L) % c.L, end = lane[(b - 1) * 4 + 3]; if (s >= end) { place[j * 4 + 2] = -1e4; continue; }
      let lo = a, hi = b - 1; while (hi - lo > 1) { const m = (lo + hi) >> 1; if (lane[m * 4 + 3] <= s) lo = m; else hi = m; } const f = (s - lane[lo * 4 + 3]) / Math.max(1e-3, lane[hi * 4 + 3] - lane[lo * 4 + 3]), u = lo * 4, w = hi * 4, dx = lane[w] - lane[u], dy = lane[w + 1] - lane[u + 1]; place[j * 4] = lane[u] + dx * f; place[j * 4 + 1] = lane[u + 1] + dy * f; place[j * 4 + 2] = lane[u + 2] + (lane[w + 2] - lane[u + 2]) * f; place[j * 4 + 3] = Math.atan2(dy, dx); head[j * 3] = Math.cos(place[j * 4 + 3]); head[j * 3 + 1] = Math.sin(place[j * 4 + 3]);
    }
  }
  update(0); return { n, place, look, head, update };
}
