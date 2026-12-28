// node src/core/test/rehearsal.mjs : the pictures behind the loading screen (src/core/rehearsal.js)
import { rehearsal } from '../rehearsal.js';
let bad = 0; const ok = (what, is) => { console.log(`${is ? 'ok ' : 'BAD'} ${what}`); if (!is) bad++; };
const run = (o = {}, tick = 20) => { let t = 0; const pair = { list: [], set part(v) { this.list.push(v); } }, at = [], stand = (e, l) => at.push(e && [e, l]), kinds = [...rehearsal({ from: { x: -32, y: 1, z: 45 }, home: [35, -13], stand, pair, clock: () => (t += tick), ...o })]; return { pair, at, kinds }; };
const a = run(), eyes = a.at.filter(Boolean).map(e => e[0]), far = eyes.map(e => Math.hypot(e[0] - 35, e[2] + 13));
ok('quick and full pictures from four sides, then twice the real view', a.kinds.join() === [...Array(4).fill('quick,quick,full'), '', ''].join());
ok('at the end nothing is held back: no camera, no kind', a.at.at(-1) === null && a.pair.list.at(-1) === '');
ok('as far away as the visitor', far.every(d => Math.abs(d - Math.hypot(67, 58)) < .01));
ok('the first one stands above the visitor', Math.hypot(eyes[0][0] + 32, eyes[0][2] - 45) < .01 && eyes[0][1] > 35);
ok('four different sides', new Set(eyes.map(e => `${e[0].toFixed()},${e[2].toFixed()}`)).size === 4);
const b = run({ most: 100 }, 40); ok('a slow phone stops early and still gets its own view back', b.kinds.length < 9 && b.kinds.at(-1) === '' && b.at.at(-1) === null && b.pair.list.at(-1) === '');
let n = 5; const w = run({ waiting: () => Math.max(0, n--) }); ok('it stays until everything there has come', w.kinds.length === a.kinds.length + 5);
const f = run({ pair: { short: true, list: [], set part(v) { this.list.push(v); } } }); ok('a visit that has only quick pictures yet rehearses only those, and nobody waits for the full programs', !f.kinds.includes('full') && f.kinds.length === 8 + 2);
const c = run({ from: { x: 35, y: 300, z: -13.01 } }); ok('from right above it keeps its distance', c.at.filter(Boolean).every(e => Math.hypot(e[0][0] - 35, e[0][2] + 13) > 49));
console.log(bad ? `${bad} bad` : 'all right'); process.exitCode = bad ? 1 : 0;
