// Vehicles of the far view: one low mesh (car + lorry / bus / train part), instanced; parked ones are static, moving ones follow lanes as a pure function of time.
import * as THREE from 'three';

/** part 0 = car (length 4.5, width 1.8, height 1.45), part 1 = box body (length 10, width 2.5, height 3.4); aK: 0 paint, 1 glass, 2 black, 3 second paint (load) */
export function vehicleGeometry() {
  const p = [], n = [], k = [], i = [], q = (P, K, part) => { const [a, b, c] = P, u = b.map((v, j) => v - a[j]), v = c.map((w, j) => w - a[j]), N = [u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0]], l = Math.hypot(...N) || 1, s = p.length / 3; for (const w of P) { p.push(...w); n.push(...N.map(x => x / l)); k.push(K, part); } for (let j = 2; j < P.length; j++) i.push(s, s + j - 1, s + j); };
  const hull = (x0, x1, y, z0, z1, X0, X1, Y, K, top, part) => { // frustum: bottom rectangle x0..x1, ±y at z0; top rectangle X0..X1, ±Y at z1
    q([[x1, -y, z0], [x1, y, z0], [X1, Y, z1], [X1, -Y, z1]], K, part); q([[x0, y, z0], [x0, -y, z0], [X0, -Y, z1], [X0, Y, z1]], K, part); q([[x0, -y, z0], [x1, -y, z0], [X1, -Y, z1], [X0, -Y, z1]], K, part); q([[x1, y, z0], [x0, y, z0], [X0, Y, z1], [X1, Y, z1]], K, part); q([[X0, -Y, z1], [X1, -Y, z1], [X1, Y, z1], [X0, Y, z1]], top, part); };
  q([[-2.35, -1.0, .03], [2.35, -1.0, .03], [2.35, 1.0, .03], [-2.35, 1.0, .03]], 2, 0); q([[-1.75, -.86, .02], [1.75, -.86, .02], [1.75, -.86, .4], [-1.75, -.86, .4]], 2, 0); q([[1.75, .86, .02], [-1.75, .86, .02], [-1.75, .86, .4], [1.75, .86, .4]], 2, 0);
  hull(-2.22, 2.2, .88, .3, .84, -2.18, 1.95, .87, 0, 0, 0); hull(-1.95, 1.1, .82, .84, 1.42, -1.3, .28, .62, 1, 0, 0);
  q([[-5.1, -1.3, .04], [5.1, -1.3, .04], [5.1, 1.3, .04], [-5.1, 1.3, .04]], 2, 1); hull(-5, 5, 1.05, .1, .95, -5, 5, 1.05, 2, 2, 1); hull(-5, 3.1, 1.25, .95, 3.4, -5, 3.1, 1.25, 3, 3, 1); hull(3.35, 5, 1.2, .5, 2.9, 3.35, 4.8, 1.15, 0, 0, 1); q([[4.96, -1.1, 1.6], [4.96, 1.1, 1.6], [4.86, 1.05, 2.5], [4.86, -1.05, 2.5]], 1, 1);
  const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.Float32BufferAttribute(p, 3)); g.setAttribute('normal', new THREE.BufferAttribute(new Int8Array(n.map(x => Math.round(x * 127))), 3, true)); g.setAttribute('aK', new THREE.BufferAttribute(new Uint8Array(k), 2)); g.setIndex(i); return g;
}
export function vehicles(place, look, usage = THREE.StaticDrawUsage) { const b = vehicleGeometry(), g = new THREE.InstancedBufferGeometry(); for (const [k, a] of Object.entries(b.attributes)) g.setAttribute(k, a); g.setIndex(b.index); const P = new THREE.InstancedBufferAttribute(place, 4), L = new THREE.InstancedBufferAttribute(look, 4); P.setUsage(usage); g.setAttribute('aP', P); g.setAttribute('aL', L); g.instanceCount = place.length / 4; return g; }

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
