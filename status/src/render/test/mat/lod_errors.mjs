// Writes data/lod.json: how far LOD1 and LOD2 of every model depart from LOD0 (mm, 95 % of the surface). The instancer switches where that is less than a pixel on the screen instead of at a fixed size.
// usage: node status/src/render/test/mat/lod_errors.mjs      again whenever models have changed (about two minutes); models without an entry are switched by their size. Plants are left out: their lower levels are cards.
import fs from 'node:fs'; import path from 'node:path'; import { register } from 'node:module';
const ROOT = path.resolve(path.dirname(new URL(import.meta.url).pathname), '../../../..') + '/', THREE_DIR = path.join(ROOT, '../vendor/three/');
const V = JSON.stringify('file://' + THREE_DIR); register('data:text/javascript,' + encodeURIComponent(`export function resolve(s, c, n) { return s === 'three' ? { url: ${V} + 'build/three.module.js', format: 'module', shortCircuit: true } : s.startsWith('three/addons/') ? { url: ${V} + 'examples/jsm/' + s.slice(13), format: 'module', shortCircuit: true } : n(s, c); } export function load(u, c, n) { return n(u, u.startsWith(${V}) ? { ...c, format: 'module' } : c); }`));

const THREE = await import('three'), { GLTFLoader } = await import('three/addons/loaders/GLTFLoader.js'), { MeshoptDecoder } = await import('three/addons/libs/meshopt_decoder.module.js'); await MeshoptDecoder.ready; globalThis.self ??= globalThis;
const N = 260, L = new GLTFLoader().setMeshoptDecoder(MeshoptDecoder), t0 = Date.now(), out = {}; let sd = 7; const rnd = () => ((sd = Math.imul(sd, 1103515245) + 12345 >>> 0) / 4294967296);
function triangles(roots) { const o = [], v = new THREE.Vector3(); for (const r of roots) r.traverse(m => { if (!m.isMesh) return; const P = m.geometry.attributes.position, I = m.geometry.index, c = I ? I.count : P.count; for (let i = 0; i < c; i++) { v.fromBufferAttribute(P, I ? I.getX(i) : i).applyMatrix4(m.matrixWorld); o.push(v.x, v.y, v.z); } }); return Float64Array.from(o); }
/** n points on the surface, stratified by area */
function sample(T, n) {
  const m = T.length / 9, A = new Float64Array(m), P = new Float64Array(n * 3); let s = 0;
  for (let i = 0; i < m; i++) { const o = i * 9, ax = T[o + 3] - T[o], ay = T[o + 4] - T[o + 1], az = T[o + 5] - T[o + 2], bx = T[o + 6] - T[o], by = T[o + 7] - T[o + 1], bz = T[o + 8] - T[o + 2]; A[i] = s += Math.hypot(ay * bz - az * by, az * bx - ax * bz, ax * by - ay * bx); }
  for (let k = 0; k < n; k++) { const x = (k + rnd()) / n * s; let lo = 0, hi = m - 1; while (lo < hi) { const q = lo + hi >> 1; if (A[q] < x) lo = q + 1; else hi = q; } const o = lo * 9, a = Math.sqrt(rnd()), b = rnd(); for (let c = 0; c < 3; c++) P[k * 3 + c] = T[o + c] * (1 - a) + T[o + 3 + c] * a * (1 - b) + T[o + 6 + c] * a * b; } return P;
}
const edge = (px, py, pz, x, y, z) => { const t = Math.min(1, Math.max(0, (px * x + py * y + pz * z) / Math.max(x * x + y * y + z * z, 1e-18))), a = px - t * x, b = py - t * y, c = pz - t * z; return a * a + b * b + c * c; };
/** sorted distances of points to a triangle soup */
function distances(P, T) {
  const out = new Float64Array(P.length / 3); for (let k = 0; k < out.length; k++) { let best = 1e18; const X = P[k * 3], Y = P[k * 3 + 1], Z = P[k * 3 + 2];
    for (let o = 0; o < T.length; o += 9) { const px = X - T[o], py = Y - T[o + 1], pz = Z - T[o + 2], ax = T[o + 3] - T[o], ay = T[o + 4] - T[o + 1], az = T[o + 5] - T[o + 2], bx = T[o + 6] - T[o], by = T[o + 7] - T[o + 1], bz = T[o + 8] - T[o + 2], d00 = ax * ax + ay * ay + az * az, d01 = ax * bx + ay * by + az * bz, d11 = bx * bx + by * by + bz * bz, d20 = px * ax + py * ay + pz * az, d21 = px * bx + py * by + pz * bz, den = d00 * d11 - d01 * d01, v = (d11 * d20 - d01 * d21) / den, w = (d00 * d21 - d01 * d20) / den;
      const d = den > 1e-18 && v >= 0 && w >= 0 && v + w <= 1 ? (px - v * ax - w * bx) ** 2 + (py - v * ay - w * by) ** 2 + (pz - v * az - w * bz) ** 2 : Math.min(edge(px, py, pz, ax, ay, az), edge(px, py, pz, bx, by, bz), edge(px - ax, py - ay, pz - az, bx - ax, by - ay, bz - az)); if (d < best) best = d; }
    out[k] = Math.sqrt(best); } return out.sort();
}
const files = fs.readdirSync(ROOT + 'assets', { withFileTypes: true }).filter(d => d.isDirectory() && !['plants', 'geo', 'bake', 'tex', 'far', 'rt', 'ui'].includes(d.name)).flatMap(d => fs.readdirSync(`${ROOT}assets/${d.name}`).filter(f => f.endsWith('.glb')).map(f => `${d.name}/${f}`)).sort(); let bad = 0;
for (const f of files) {
  const b = fs.readFileSync(`${ROOT}assets/${f}`), g = await new Promise((ok, no) => L.parse(b.buffer.slice(b.byteOffset, b.byteOffset + b.length), '', ok, no)).catch(() => null), roots = []; if (!g) { bad++; continue; } g.scene.updateMatrixWorld(true);
  (function find(o) { const m = /^LOD(\d)/.exec(o.userData?.name || o.name || ''); if (m) (roots[+m[1]] ??= []).push(o); else o.children.forEach(find); })(g.scene); if (roots.length < 2 || !roots[0]) continue;
  const T = roots.slice(0, 3).map(r => triangles(r || [])), P = sample(T[0], N); out[f.slice(0, -4)] = T.slice(1).map(t => (t.length ? +(distances(P, t)[Math.floor(N * .95)] * 1000).toPrecision(3) : 9999));
}
fs.writeFileSync(ROOT + 'data/lod.json', JSON.stringify(out).replace(/\],/g, '],\n')); console.log(`${Object.keys(out).length} of ${files.length} models, ${bad} not readable, ${((Date.now() - t0) / 1000).toFixed(0)} s -> data/lod.json`);
