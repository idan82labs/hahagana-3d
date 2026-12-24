// Smooth normals at the hits of the ray tracer: soft() in worker.js packs them into the tint of a corner, rtCorner() in trace.glsl.js unpacks them. Do they survive that, turned and stretched as well, and do flat faces keep their own? No browser: node src/rt/test/round.mjs
import fs from 'node:fs'; import { fileURLToPath } from 'node:url';
const t = fs.readFileSync(process.argv[2] || fileURLToPath(new URL('../worker.js', import.meta.url)), 'utf8'), { soft, bent } = new Function(t.slice(t.indexOf('const bends = '), t.indexOf('\nfunction plain(C)')) + '; return { soft, bent };')();
let bad = 0; const check = (ok, ...what) => { if (!ok) { bad++; console.log('BAD ', ...what); } }, P = [], N = [], I = [], add = (p, n) => { P.push(...p); N.push(...n.map(v => Math.round(v * 32767)), 0); return P.length / 3 - 1; };
/** as rtCorner() does it */ const dec = (x, y) => { x = x / 127 - 1; y = y / 127 - 1; const k = Math.max(Math.abs(x) + Math.abs(y) - 1, 0), n = [x - (x < 0 ? -k : k), 1 - Math.abs(x) - Math.abs(y), y - (y < 0 ? -k : k)], l = Math.hypot(...n); return n.map(v => v / l); };
// a ball of 24 x 12 pieces and a drum of 16: its side is round, its lid flat
const ball = [], lid = [], side = [], turn = b => [Math.cos(b * Math.PI / 8), Math.sin(b * Math.PI / 8)];
for (let a = 0; a <= 12; a++) for (let b = 0; b < 24; b++) { const u = a / 12 * Math.PI, v = b / 12 * Math.PI, n = [Math.sin(u) * Math.cos(v), Math.cos(u), Math.sin(u) * Math.sin(v)]; ball.push(add(n, n)); }
for (let a = 0; a < 12; a++) for (let b = 0; b < 24; b++) { const q = (x, y) => ball[x * 24 + y % 24]; I.push(q(a, b), q(a, b + 1), q(a + 1, b), q(a, b + 1), q(a + 1, b + 1), q(a + 1, b)); }
for (let b = 0; b < 16; b++) { const [c, s] = turn(b); lid.push(add([c, 2, s], [0, 1, 0])); side.push(add([c, 2, s], [c, 0, s]), add([c, 1, s], [c, 0, s])); }
for (let b = 1; b < 15; b++) I.push(lid[0], lid[b + 1], lid[b]); for (let b = 0; b < 16; b++) { const q = (x, y) => side[(x % 16) * 2 + y]; I.push(q(b, 0), q(b + 1, 0), q(b, 1), q(b + 1, 0), q(b + 1, 1), q(b, 1)); }
const p = { position: new Float32Array(P), normal: new Int16Array(N), index: new Uint32Array(I) }, on = bent(p); check(ball.every(i => on[i]) && side.every(i => on[i]), 'a round corner is taken for flat'); check(lid.every(i => !on[i]), 'a corner of the lid is taken for round');
const c = Math.cos(.7), s = Math.sin(.7), k = [1.3, .8, 1]; let worst = 0, sum = 0, n = 0;
for (const M of [null, [c * k[0], 0, -s * k[0], 0, 0, k[1], 0, 0, s * k[2], 0, c * k[2], 0, 1, 2, 3, 1]]) {
  const C = soft(p, M); for (let i = 0; i < on.length; i++) {
    if (!on[i]) { check(C[4 * i + 3] === 255, 'a flat corner lost its tint', i); continue; } check(C[4 * i + 3] === 253, 'mark of a round corner', C[4 * i + 3]);
    let v = [0, 1, 2].map(q => N[4 * i + q] / 32767); if (M) { v = v.map((x, q) => x / k[q]); v = [c * v[0] + s * v[2], v[1], c * v[2] - s * v[0]]; const l = Math.hypot(...v); v = v.map(x => x / l); }
    const d = dec(C[4 * i], C[4 * i + 1]), a = Math.acos(Math.min(1, d[0] * v[0] + d[1] * v[1] + d[2] * v[2])) * 180 / Math.PI; worst = Math.max(worst, a); sum += a; n++; } }
check(worst < 1, 'a normal is off by', worst.toFixed(2), 'degrees');
for (const v of [[1, 0, 0], [-1, 0, 0], [0, 1, 0], [0, -1, 0], [0, 0, 1], [0, 0, -1]]) { const C = soft({ position: new Float32Array([0, 0, 0, 1, 0, 0, 0, 1, 1]), normal: new Int16Array([...v, 0, ...v, 0, ...v, 0].map(x => x * 32767)) }, null), d = C[3] === 255 ? v : dec(C[0], C[1]); check(d.every((x, i) => Math.abs(x - v[i]) < 1e-6), 'along an axis it is exact', v, d); }
console.log(bad ? `${bad} FAILED` : `round: ok (worst ${worst.toFixed(2)}, mean ${(sum / n).toFixed(2)} degrees)`); process.exit(bad ? 1 : 0);
