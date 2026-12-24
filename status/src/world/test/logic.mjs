// Checks of the floor logic without a browser. usage: node status/src/world/test/logic.mjs [file.glb …]   (GLBs: split and bundle them, compare areas)
import { register } from 'node:module'; import assert from 'node:assert/strict'; import fs from 'node:fs';
const V = new URL('../../../../vendor/three/', import.meta.url).href;
register('data:text/javascript,' + encodeURIComponent(`export async function resolve(s, c, n) { if (s === 'three') return { url: ${JSON.stringify(V)} + 'build/three.module.js', shortCircuit: true }; if (s.startsWith('three/addons/')) return { url: ${JSON.stringify(V)} + 'examples/jsm/' + s.slice(13), shortCircuit: true }; return n(s, c); }`));
const L = await import('../lib/levels.js'), { createQueue } = await import('../lib/queue.js'), P = await import('../lib/parts.js'), THREE = await import('three');
const alive = setInterval(() => {}, 1000); let n = 0; const test = async (name, f) => { const t = performance.now(); try { const r = await f(); n++; console.log('ok  ', name, r === undefined ? '' : r, `${(performance.now() - t).toFixed(1)} ms`); } catch (e) { process.exitCode = 1; console.log('FAIL', name, e.message); } };

await test('explode offsets: 0 and full, monotonic, floors never closer than their storey', () => {
  const N = 12; assert.deepEqual([...L.offsets(N, 0)], Array(N).fill(0)); L.offsets(N, 1).forEach((v, i) => assert.ok(Math.abs(v - 5 * i) < 1e-9)); let prev = L.offsets(N, 0);
  for (let e = .01; e <= 1; e += .01) { const o = L.offsets(N, e); for (let i = 1; i < N; i++) { assert.ok(o[i] - o[i - 1] >= -1e-12); assert.ok(o[i] >= prev[i] - 1e-12); } prev = o; }
});
await test('cutaway and explode state', () => {
  const ids = Array.from({ length: 12 }, (_, i) => `L${String(i).padStart(2, '0')}`), s = q => L.floorState(ids, q, []);
  assert.ok(s({}).every(f => f.visible && !f.open)); const c = s({ cutaway: 'L05' }); assert.deepEqual(c.map(f => +f.visible), [1, 1, 1, 1, 1, 1, 0, 0, 0, 0, 0, 0]); assert.deepEqual(c.map(f => +f.open), [0, 0, 0, 0, 0, 1, 0, 0, 0, 0, 0, 0]);
  assert.ok(s({ explode: .8 }).slice(0, 11).every(f => f.open)); assert.ok(!s({ explode: .8 })[11].open); assert.ok(s({ cutaway: 'nonsense' }).every(f => f.visible));
});
await test('stand-ins', () => { assert.deepEqual(L.standIns('L04'), ['L04', 'L03', 'L05', 'L02', 'L06']); assert.deepEqual(L.standIns('L00'), ['L00']); });
await test('office shift', () => { const o = []; let k = 1; for (const l of ['L02', 'L06', 'L07', 'L08']) for (let i = 1; i <= 5; i++) o.push({ index: k++, id: `${l}-${i}`, level: l, no: String(i) }); assert.equal(L.officeShift(o, 'L06', 'L08'), 10); assert.equal(L.officeShift(o, 'L06', 'L06'), 0); assert.equal(L.officeShift([], 'L06', 'L08'), 0); });
await test('distance to the outline', () => { const sq = [[0, 0], [10, 0], [10, 10], [0, 10]], seg = sq.map((a, i) => [a, sq[(i + 1) % 4]]); assert.equal(L.toSegments(seg, 5, 3), 3); assert.equal(L.toSegments(seg, -3, -4), 5); assert.ok(L.inPoly(sq, 5, 5) && !L.inPoly(sq, 11, 5)); });
await test('queue: order, generators, errors, tracking', async () => {
  const seen = [], tracked = [], q = createQueue({ rush: 5, hurry: () => true, track: (k, f) => tracked.push(f()), report: () => {} });
  const a = q.add(() => seen.push('b'), { prio: 2 }), b = q.add(function* () { seen.push('a1'); yield; seen.push('a2'); return 7; }, { prio: 1 }), c = q.add(() => { throw new Error('x'); }, { prio: 3 }).catch(() => 'caught'); assert.equal(await b, 7); await a; assert.equal(await c, 'caught'); await q.idle(); await Promise.all(tracked); assert.deepEqual(seen, ['a1', 'a2', 'b']); assert.ok(!q.busy);
});
const area = m => { const g = m.geometry, p = g.attributes.position, I = g.index.array, v = [0, 1, 2].map(() => new THREE.Vector3()); let s = 0; for (let i = 0; i < I.length; i += 3) { for (let k = 0; k < 3; k++) v[k].fromBufferAttribute(p, I[i + k]); s += v[1].sub(v[0]).cross(v[2].sub(v[0])).length() / 2; } return s; };
const { mergeParts } = await import('../../render/mat_geometry.js');
const merged = prims => mergeParts(prims.map((p, i) => ({ geometry: p.geometry, matrix: p.matrixWorld, material: i + 3, office: i })), { color: true });
const part = (g, from, to) => { const q = new THREE.BufferGeometry(); q.setAttribute('position', g.attributes.position); q.setIndex(new THREE.BufferAttribute(g.index.array.slice(from, to), 1)); return q; }, span = g => { const p = g.attributes.position, I = g.index.array; let a = Infinity, b = -Infinity; for (const i of I) { a = Math.min(a, p.getY(i)); b = Math.max(b, p.getY(i)); } return [a, b]; };
await test('section: triangles are sorted and cut, ids and uvs survive', () => {
  const box = (w, h, d, y) => { const m = new THREE.Mesh(new THREE.BoxGeometry(w, h, d), null); m.position.y = y; m.updateMatrixWorld(); return m; }, prims = [box(1, .1, 1, 9), box(2, 4, 1, 2), box(1, 1, 1, .5), box(1, 1, 1, 7), box(1, 1, 1, 1)], g = merged(prims), A = area({ geometry: g });
  const c = P.cutGeometry(g, 2.5, { caps: 36, top: 36 * 4 }); assert.equal(c.caps, 36); assert.ok(Math.abs(area({ geometry: g }) - A) < 1e-4); const low = span(part(g, 36, c.open)), high = span(part(g, c.open)); assert.ok(low[1] <= 2.5015 && low[0] === 0, String(low)); assert.ok(high[0] === .5 && high[1] === 7.5, String(high)); // the last box is 'top' whatever its height
  const uv = g.attributes.uv, p = g.attributes.position, nn = g.attributes.normal, id = g.attributes.aMat; let seen = 0; for (let i = 0; i < p.count; i++) if (id.getX(i) === 4 && nn.getX(i) > .9 && Math.abs(p.getY(i) - 2.5) < 1e-6) { seen++; assert.ok(Math.abs(uv.getY(i) - .625) < 1e-6); assert.equal(g.attributes.aOffice.getX(i), 1); } assert.ok(seen >= 2);
  const s = P.shareGeometry(g); s.setDrawRange(0, 3); assert.notEqual(s.drawRange, g.drawRange); assert.equal(s.attributes.uv, g.attributes.uv);
});
await test('caps: ring with a hole looks up and has the right area', () => { const m = P.capMesh([{ outer: [[0, 0], [10, 0], [10, 10], [0, 10]], holes: [[[1, 1], [9, 1], [9, 9], [1, 9]]] }], 3, 'x'); assert.ok(Math.abs(area(m) - 36) < 1e-4); const g = m.geometry, I = g.index.array, p = i => new THREE.Vector3().fromBufferAttribute(g.attributes.position, i); for (let i = 0; i < I.length; i += 3) assert.ok(p(I[i + 1]).sub(p(I[i])).cross(p(I[i + 2]).sub(p(I[i]))).y > 0); });
if (process.argv.length > 2) {
  const { GLTFLoader } = await import('three/addons/loaders/GLTFLoader.js'); globalThis.self ??= globalThis;
  for (const f of process.argv.slice(2)) await test(`${f.split('/').pop()}`, async () => {
    const b = fs.readFileSync(f), scene = (await new GLTFLoader().parseAsync(b.buffer.slice(b.byteOffset, b.byteOffset + b.byteLength), '')).scene, nodes = P.nodesOf(scene), res = [];
    for (const q of nodes) { const abs = P.isAbsolute([q], 44.9), root = P.bundle(q.name, q.prims, { shift: abs ? -44.9 : 0 }); root.updateMatrixWorld(true); const t0 = performance.now(), g = merged(q.prims), t1 = performance.now(), A = area({ geometry: g }), n = g.index.count / 3, c = P.cutGeometry(g, 3.12), t2 = performance.now(); assert.ok(Math.abs(area({ geometry: g }) - A) < A * 1e-3 + .02, `${q.name}: area`); res.push(`${q.name}${q.rt ? '(rt)' : ''}${abs ? ' abs' : ''} ${n} -> ${c.open / 3}+${(g.index.count - c.open) / 3} merge ${(t1 - t0).toFixed(0)} cut ${(t2 - t1).toFixed(0)} ms`); }
    return '\n      ' + res.join('\n      ') + '\n     ';
  });
}
clearInterval(alive); console.log(n, 'checks passed');
