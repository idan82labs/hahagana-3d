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
  const w = s({ cutaway: 'L05', limit: 8 }); assert.deepEqual([w[8].visible, w[9].visible, w[5].open], [true, false, false]); let l = 11, t = 0; while (l !== 2 && t < 5) { l = L.peel(l, 2, 1 / 60); t += 1 / 60; } assert.ok(t > .25 && t < .6, `${t} s`); assert.equal(L.peel(2, 11, 9), 11);
});
await test('stand-ins', () => { assert.deepEqual(L.standIns('L04'), ['L04', 'L03', 'L05', 'L02', 'L06']); assert.deepEqual(L.standIns('L00'), ['L00']); });
await test('office shift', () => { const o = []; let k = 1; for (const l of ['L02', 'L06', 'L07', 'L08']) for (let i = 1; i <= 5; i++) o.push({ index: k++, id: `${l}-${i}`, level: l, no: String(i) }); assert.equal(L.officeShift(o, 'L06', 'L08'), 10); assert.equal(L.officeShift(o, 'L06', 'L06'), 0); assert.equal(L.officeShift([], 'L06', 'L08'), 0); });
await test('distance to the outline', () => { const sq = [[0, 0], [10, 0], [10, 10], [0, 10]], seg = sq.map((a, i) => [a, sq[(i + 1) % 4]]); assert.equal(L.toSegments(seg, 5, 3), 3); assert.equal(L.toSegments(seg, -3, -4), 5); assert.ok(L.inPoly(sq, 5, 5) && !L.inPoly(sq, 11, 5)); });
await test('queue: order, generators, errors, tracking', async () => {
  const seen = [], tracked = [], q = createQueue({ rush: 5, hurry: () => true, track: (k, f) => tracked.push(f()), report: () => {} });
  const a = q.add(() => seen.push('b'), { prio: 2 }), b = q.add(function* () { seen.push('a1'); yield; seen.push('a2'); return 7; }, { prio: 1 }), c = q.add(() => { throw new Error('x'); }, { prio: 3 }).catch(() => 'caught'); assert.equal(await b, 7); await a; assert.equal(await c, 'caught'); await q.idle(); await Promise.all(tracked); assert.deepEqual(seen, ['a1', 'a2', 'b']); assert.ok(!q.busy);
});
const LA = await import('../lib/lamps.js'), F = await import('../lib/fitout.js'), D = await import('../lib/doors.js');
await test('lit offices: share follows the clock, seeded, overrides', () => {
  const all = []; for (let level = 2; level <= 10; level++) for (let no = 1; no <= 18; no++) all.push({ level, no }); const share = (time, o = {}) => all.filter(q => LA.lampOf({ ...q, time, ...o }) > .05).length / all.length;
  assert.ok(Math.abs(share(19.35) - .7) < .05, `dusk ${share(19.35)}`); assert.ok(share(11) > .9); assert.ok(share(2) < .1); assert.equal(share(19.35, { lights: 'on' }), 1); assert.equal(share(12, { lights: 'off', held: true }), 0); assert.equal(share(2, { held: true }), 1);
  for (let t = 17; t < 23.4; t += .1) for (const q of all) if (!LA.lampOf({ ...q, time: t })) assert.equal(LA.lampOf({ ...q, time: t + .1 }), 0, 'switched on again in the evening'); // whoever has gone home stays away
  for (let level = 6; level <= 10; level++) { const n = [1, 2, 3, 4, 5].filter(no => LA.lampOf({ level, no, time: 19.35 }) > .05).length; assert.ok(n >= 2 && n <= 5, `${level}: ${n}`); }
});
await test('office ids, node names, layout look-up', () => {
  assert.deepEqual(F.parseId('L02-04'), { level: 'L02', no: '4' }); assert.deepEqual(F.parseNode('L02-04/open/glass'), { level: 'L02', no: '4', layout: 'open', part: 'glass' }); assert.equal(F.parseNode('L06-1/plan').part, ''); assert.equal(F.parseNode('L06/walls'), null);
  const file = { 'L06-1': { plan: 1 }, 'L02-04': { plan: 2 } }; assert.equal(F.layoutsOf(file, { id: 'L08-1', level: 'L08' }, 'L06').plan, 1); assert.equal(F.layoutsOf(file, { id: 'L02-4', level: 'L02' }, 'L02').plan, 2); assert.equal(F.layoutsOf(file, { id: 'L08-9', level: 'L08' }, 'L06'), null);
  assert.equal(F.resolve({ plan: 1, open: 1 }, 'open'), 'open'); assert.equal(F.resolve({ plan: 1 }, 'clinic', 'plan'), 'plan'); assert.equal(F.resolve({ plan: 1 }, 'shell'), 'shell'); assert.equal(F.resolve(null, 'open'), 'shell');
});
await test('furniture groups, doors from a layout', () => {
  const g = F.groupItems([{ id: 'desk_bench', p: [1, 1] }, { id: 'lamp_x', p: [1, 1], z: 2.9 }, { id: 'sprinkler', p: [1, 1] }, { id: 'chair', p: [9, 9] }, null, { id: 'broken' }], { sprinkler: { mount: 'ceiling' } }, x => x > 5); assert.equal(g.length, 3); assert.equal(g.reduce((s, q) => s + q.items.length, 0), 4); assert.ok(g.find(q => q.high).items.length === 2 && g.find(q => q.deep).items[0].id === 'chair');
  const l = { walls: [{ id: 'w', a: [0, 0], b: [4, 0] }], doors: [{ id: 'd1', wall: 'w', c: [2, 0], w: .9, kind: 'single', hinge: [1.6, 0], open_to: [1.6, .9] }, { id: 'd2', wall: 'w', c: [3, 0], w: .9, kind: 'glass', hinge: [2.6, 0], open_to: [2.6, -.9] }] }, d = F.doorItems(l); assert.deepEqual(d.map(q => [q.id, Math.round(q.rot), q.ref]), [['door_office', 0, 'd1'], ['door_glass_r', 180, 'd2']]); assert.equal(F.doorItems({ ...l, items: [{ id: 'door_glass' }] }).length, 0);
  const cat = { door_x: { sizes: [[.95, 2.1, .12, 'door_x'], [.95, 2.1, .1, 'door_x_t10'], [.9, 2.1, .1, 'door_x_w090_t10']] }, door_x_t10_r: {} }; assert.equal(F.doorId('door_x', .95, .1, false, cat), 'door_x_t10'); assert.equal(F.doorId('door_x', .95, .1, true, cat), 'door_x_t10_r'); assert.equal(F.doorId('door_x', .88, .1, true, cat), 'door_x_w090_t10'); assert.equal(F.doorId('door_x', .95, .125, false, cat), 'door_x');
});
await test('index buffer from ranges', () => { const out = new Uint16Array(9); assert.equal(F.gather(Uint16Array.from([0, 1, 2, 3, 4, 5, 6, 7, 8]), [[6, 3], undefined, [0, 3]], out), 6); assert.deepEqual([...out], [6, 7, 8, 0, 1, 2, 0, 0, 0]); });
await test('door pieces', () => {
  const box = (x0, x1, y0, y1, z0, z1) => { const g = new THREE.BoxGeometry(x1 - x0, z1 - z0, y1 - y0); g.translate((x0 + x1) / 2, (z0 + z1) / 2, -(y0 + y1) / 2); return g; }, w = .95, t = .12, D0 = { w, t }, role = (g, m = 'paint', d = D0) => { const q = D.pieces(g, new THREE.Matrix4()); assert.equal(q.length, 1); return D.roleOf(q[0], m, d); };
  assert.equal(role(box(-.475, .475, -.02, .05, 0, 2.1)), 'a'); assert.equal(role(box(-.52, .52, -.07, .07, 2.1, 2.15)), 'frame'); assert.equal(role(box(-.6, -.48, -.07, .07, 0, 2.1)), 'frame'); assert.equal(role(box(.1, .47, 0, .04, 0, 2.1), 'x', { ...D0, double: true }), 'b'); assert.equal(role(box(-.75, .75, -.18, -.17, 0, 2.1), 'metal_black', { w: 1.5, t: .15, lift: true }), 'drop'); assert.equal(role(box(0, .75, -.17, -.14, 0, 2.1), 'elevator_steel', { w: 1.5, t: .15, lift: true }), 'b');
  const R = { w: 2.8, t: .1, spin: true }; assert.equal(role(box(.05, .85, -.95, -.07, .1, 2.15), 'glass', R), 'a'); assert.equal(role(box(-1.4, 1.4, -1.4, 1.4, 2.24, 2.6), 'x', R), 'frame'); assert.equal(role(box(.7, 1.35, -1.15, 1.15, .1, 2.2), 'glass', R), 'frame'); assert.equal(role(box(.98, 1., -.92, .92, .004, .004), 'mat', R), 'frame'); assert.equal(role(box(-1.29, 1.29, -1.29, 1.29, 0, .01), 'rubber', R), 'frame');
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
await test('windows get the office behind them, the shared buffers stay as they are', () => {
  const pane = (x, w) => { const g = new THREE.PlaneGeometry(w, 3), m = new THREE.Mesh(g, null); m.position.set(x, 1.5, 0); m.updateMatrixWorld(); return m; }, g = merged([pane(1, 2), pane(3, 2), pane(5, 2)].map(m => m)), s = P.shareGeometry(g); // panes look to +z = plan -y, rooms lie behind them
  const n = P.tagOffices(s, (x, y) => (y > 0 && y < 5 ? (x < 2 ? 7 : x < 4 ? 8 : 0) : 0)); assert.equal(n, 4); assert.deepEqual([...Array(12)].map((_, i) => s.attributes.aOffice.getX(i)), [7, 7, 7, 7, 8, 8, 8, 8, 2, 2, 2, 2]); assert.deepEqual([...Array(12)].map((_, i) => s.attributes.aMat.getX(i)), [3, 3, 3, 3, 4, 4, 4, 4, 5, 5, 5, 5]); assert.equal(g.attributes.aOffice.getX(0), 0); assert.equal(s.attributes.position, g.attributes.position);
});
await test('caps: ring with a hole looks up and has the right area', () => { const m = P.capMesh([{ outer: [[0, 0], [10, 0], [10, 10], [0, 10]], holes: [[[1, 1], [9, 1], [9, 9], [1, 9]]] }], 3, 'x'); assert.ok(Math.abs(area(m) - 36) < 1e-4); const g = m.geometry, I = g.index.array, p = i => new THREE.Vector3().fromBufferAttribute(g.attributes.position, i); for (let i = 0; i < I.length; i += 3) assert.ok(p(I[i + 1]).sub(p(I[i])).cross(p(I[i + 2]).sub(p(I[i]))).y > 0); });
await test('partitions from wall lists: faces look outwards, doors stay open, panes carry their size', async () => {
  const W = await import('../lib/walls.js'), H = 2.95; assert.deepEqual(W.between(5, [{ s0: 3, s1: 4 }, { s0: 1, s1: 2 }]), [[0, 1], [2, 3], [4, 5]]); assert.deepEqual(W.between(2, [{ s0: 0, s1: 1 }]), [[1, 2]]);
  const file = { 'L02-04': { plan: { walls: [{ id: 'w1', kind: 'partition', a: [1, 1], b: [1, 6], t: .1 }, { id: 'w2', kind: 'partition_glass', a: [1, 6], b: [4, 9], t: .05 }], doors: [{ id: 'd1', wall: 'w1', c: [1, 3], w: 1, h: 2.1 }, { id: 'd2', wall: 'w2', c: [2.5, 7.5], w: .9, h: 2.35 }] } }, common: { items: [] } }, { scene, count } = W.wallScene(file, H); assert.equal(count, 2);
  const names = scene.children.map(m => m.name).sort(); assert.deepEqual(names, ['alu_dark', 'glass_partition', 'plaster_white', 'skirting'].map(m => `L02-04/plan/${m}`)); const areas = {};
  for (const m of scene.children) { const P3 = m.geometry.attributes.position, N3 = m.geometry.attributes.normal, I = m.geometry.index, a = new THREE.Vector3(), b = new THREE.Vector3(), c = new THREE.Vector3(), q = new THREE.Vector3(); let A = 0;
    for (let i = 0; i < I.count; i += 3) { a.fromBufferAttribute(P3, I.getX(i)); b.fromBufferAttribute(P3, I.getX(i + 1)); c.fromBufferAttribute(P3, I.getX(i + 2)); q.copy(b).sub(a).cross(c.clone().sub(a)); A += q.length() / 2; assert.ok(q.normalize().dot(new THREE.Vector3().fromBufferAttribute(N3, I.getX(i))) > .999, m.name); const x = (a.x + b.x + c.x) / 3, y = (a.y + b.y + c.y) / 3, z = -(a.z + b.z + c.z) / 3; assert.ok(!(Math.abs(x - 1) < .2 && z > 2.51 && z < 3.49 && y < 2.09), 'something stands in the doorway'); assert.ok(y < H + 1e-6); } areas[m.name.split('/')[2]] = A; }
  assert.ok(Math.abs(areas.plaster_white - (2 * (4 * H + .85) + 4 * .1 * H + .5 + .1)) < .02, `wall ${areas.plaster_white}`); // both sides, four ends, top, lintel
  const g = scene.children.find(m => m.name.endsWith('glass_partition')).geometry, p = g.attributes._pane; assert.equal(p.itemSize, 4); for (let i = 0; i < p.count; i += 4) { const u = new THREE.Vector3().fromBufferAttribute(g.attributes.position, i), v = new THREE.Vector3().fromBufferAttribute(g.attributes.position, i + 1), w = new THREE.Vector3().fromBufferAttribute(g.attributes.position, i + 3); assert.ok(Math.abs(u.distanceTo(v) - p.getX(i)) < 1e-4 && Math.abs(u.distanceTo(w) - p.getY(i)) < 1e-4 && p.getW(i) === 4 && p.getX(i) <= 1.26); }
  return `${p.count / 4} panes`;
});
if (process.argv.length > 2) {
  const { GLTFLoader } = await import('three/addons/loaders/GLTFLoader.js'); globalThis.self ??= globalThis;
  for (const f of process.argv.slice(2)) await test(`${f.split('/').pop()}`, async () => {
    const b = fs.readFileSync(f), scene = (await new GLTFLoader().parseAsync(b.buffer.slice(b.byteOffset, b.byteOffset + b.byteLength), '')).scene, nodes = P.nodesOf(scene), res = [];
    for (const q of nodes) { const abs = P.isAbsolute([q], 44.9), root = P.bundle(q.name, q.prims, { shift: abs ? -44.9 : 0 }); root.updateMatrixWorld(true); const t0 = performance.now(), g = merged(q.prims), t1 = performance.now(), A = area({ geometry: g }), n = g.index.count / 3, c = P.cutGeometry(g, 3.12), t2 = performance.now(); assert.ok(Math.abs(area({ geometry: g }) - A) < A * 1e-3 + .02, `${q.name}: area`); res.push(`${q.name}${q.rt ? '(rt)' : ''}${abs ? ' abs' : ''} ${n} -> ${c.open / 3}+${(g.index.count - c.open) / 3} merge ${(t1 - t0).toFixed(0)} cut ${(t2 - t1).toFixed(0)} ms`); }
    return '\n      ' + res.join('\n      ') + '\n     ';
  });
}
clearInterval(alive); console.log(n, 'checks passed');
