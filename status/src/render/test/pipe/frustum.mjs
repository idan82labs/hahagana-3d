// Do the sun cascades fit the picture that is really drawn? Puts the rig through every camera of data/shots.json (most have a shifted or tilted lens)
// and some free views, in four window shapes, and compares with brute force. No browser: node status/src/render/test/pipe/frustum.mjs [--list]
import fs from 'node:fs'; import path from 'node:path'; import { registerHooks } from 'node:module'; import { fileURLToPath, pathToFileURL } from 'node:url';
const here = path.dirname(fileURLToPath(import.meta.url)), status = path.join(here, '../../../..'), three = pathToFileURL(process.env.THREE_JS || path.join(status, '../vendor/three/build/three.module.js')).href;
registerHooks({ resolve: (id, cx, next) => (id === 'three' ? { url: three, shortCircuit: true } : next(id, cx)) }); // the page's import map
const THREE = await import('three'), { readFrustum, planSlices, fitSlice, fitEnds } = await import('../../shadows.js'), { createRig, fromShot } = await import('../../../nav/rig.js'), V = (...a) => new THREE.Vector3(...a);
const hero = new THREE.Box3(V(-1, -4, -40), V(72, 52, 1)), file = JSON.parse(fs.readFileSync(path.join(status, 'data/shots.json'))), list = file.shots || file, shots = (Array.isArray(list) ? list.map(s => [s.id, s]) : Object.entries(list)).filter(([, s]) => s?.eye && s.look);
const free = [['free: roof up close', { eye: [30, -14, 20], look: [30, 0, 44], fov: 70 }], ['free: from above', { eye: [-60, -90, 90], look: [30, 0, 10], fov: 35 }], ['free: past a corner', { eye: [-14, -22, 3], look: [6, 4, 8], fov: 75 }], ['free: low street', { eye: [60, 75, -.3], look: [40, 30, 9], fov: 60 }], ['free: drone, corner', { eye: [95, -30, 60], look: [50, 10, 40], fov: 40 }], ['free: inside', { eye: [20, 6, 9.6], look: [40, 2, 9.2], fov: 65 }]];

/** smallest enclosing sphere of a few points: walk towards the farthest point in ever shorter steps */
function enclosing(P) { const c = V(); for (const p of P) c.addScaledVector(p, 1 / P.length); let r = 0; for (let i = 1; i < 6000; i++) { let q = P[0]; for (const p of P) if (p.distanceToSquared(c) > q.distanceToSquared(c)) q = p; r = q.distanceTo(c); c.lerp(q, 1 / (i + 1)); } return r; }
const el = { clientWidth: 1, clientHeight: 1 }, camera = new THREE.PerspectiveCamera(50, 1, .1, 30000), rig = createRig({ camera, canvas: el, deterministic: true }), c = V(), ray = new THREE.Ray(), hit = V(); let bad = 0, n = 0, worst = 1, shifted = 0;
for (const [W, H] of [[1920, 1080], [2560, 1080], [1080, 1350], [390, 844]]) for (const [name, s] of [...shots, ...free]) {
  const { view: v, lens } = fromShot(s); el.clientWidth = W; el.clientHeight = H; camera.aspect = W / H; rig.lens = { a: lens || { d: 0, a: 0, w: 0, roll: 0 }, b: lens || { d: 0, a: 0, w: 0, roll: 0 }, s: 1 }; rig.apply(v, { firstPerson: false, ground: Math.max(1, v.z), near: .1 }, 0);
  const view = planSlices(readFrustum({ eye: V(), dir: V(), right: V(), up: V(), axis: V(), near: 0 }, camera.projectionMatrix, camera.matrixWorld), hero, 4, 135), inv = camera.projectionMatrixInverse, err = [], sh = camera.userData.lensShift; if (Math.hypot(sh.x, sh.y) > .02) shifted++;
  const at = (x, y, d) => { const p = V(x, y, .5).applyMatrix4(inv); return p.multiplyScalar(-d / p.z).applyMatrix4(camera.matrixWorld); }; // point of the picture (NDC) at depth d, straight from the inverse matrix
  for (let i = 0; i < 3; i++) { // every corner of the slice in the sphere, and the sphere hardly larger than necessary (box sizes go in steps of 19 % anyway)
    const a = i ? view.ends[i - 1] : view.first, b = view.ends[i], r = fitSlice(view, a, b, c), P = [a, b].flatMap(d => [[-1, -1], [1, -1], [-1, 1], [1, 1]].map(q => at(...q, d))), far = Math.max(...P.map(p => p.distanceTo(c))), k = r / enclosing(P); worst = Math.max(worst, k);
    if (far > r * (1 + 1e-6)) err.push(`slice ${i}: a corner lies ${(far - r).toFixed(2)} m outside`); if (k > 1.1) err.push(`slice ${i}: ${k.toFixed(3)} x the smallest sphere`);
  }
  let near = 1e9; for (let y = -1; y <= 1; y += .04) for (let x = -1; x <= 1; x += .04) { ray.origin.copy(view.eye); ray.direction.copy(at(x, y, 1)).sub(view.eye); if (ray.direction.y < -1e-3) near = Math.min(near, Math.max(view.eye.y, .8) / -ray.direction.y); if (ray.intersectBox(hero, hit)) near = Math.min(near, hit.sub(view.eye).dot(view.dir)); }
  if (!hero.containsPoint(view.eye) && near < 200 && view.near > Math.max(1, near)) err.push(`first slice starts at ${view.near.toFixed(1)} m, but something is visible at ${near.toFixed(1)} m`);
  n++; if (err.length) bad++; if (err.length || process.argv.includes('--list')) console.log(`${err.length ? 'FAIL' : 'ok  '} ${W}x${H} ${name.padEnd(20)} shift ${sh.x.toFixed(2)} ${sh.y.toFixed(2)}  slices ${[view.first, ...view.ends].map(v => v.toFixed(1)).join(' ')} m`, err.join('; '));
}
{ // the ends found for a picture against all other ways to set them, with random pictures
  const Z = b => 2 ** ((b + .5) / 8) / 32, E = Array.from({ length: 35 }, (_, j) => 2 ** (3.5 + j / 4) / 32), R = 130; let rnd = 7; const U = () => (rnd = (Math.imul(rnd, 1103515245) + 12345) >>> 0) / 4294967296;
  for (let k = 0; k < 12; k++) {
    const h = new Uint16Array(168), m = 1 + k % 3; for (let i = 0; i < 4; i++) { const a = 24 + U() * 80, w = 2 + U() * 20, s = 20 + U() * 200; for (let b = Math.floor(a); b < Math.min(168, a + w); b++) h[b] += s; }
    const cost = L => { let s = 0; for (let b = 0; b < 168; b++) { const z = Z(b); if (!h[b] || z >= R * 1.6) continue; const e = L.find(e => z < e) ?? R; s += h[b] * (e / z) ** 2; } return s; }, out = []; fitEnds(h, m, R, null, out); let best = Infinity; const go = (L, i) => { if (L.length === m) { best = Math.min(best, cost(L)); return; } for (let j = i; j < 35; j++) go([...L, E[j]], j + 4); }; go([], 0);
    n++; const c = cost(out); if (!(c <= best * 1.0001) || out.length !== m) { bad++; console.log(`FAIL ends ${out.map(v => v.toFixed(2))}: ${(c / best).toFixed(3)} x the best`); }
  }
}
console.log(`${n - bad} of ${n} views fit (${shifted} with a shifted lens), largest sphere ${worst.toFixed(3)} x the smallest possible one`); process.exit(bad ? 1 : 0);
