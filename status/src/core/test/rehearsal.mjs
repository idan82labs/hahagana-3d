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
const young = (left, o = {}) => ({ short: true, list: [], stats: { get left() { return Math.max(0, left--); } }, set part(v) { this.list.push(v); }, ...o }), f = run({ pair: young(3) }); ok('a visit that has only quick pictures yet rehearses only those, and then waits for the full programs of the opening view', !f.kinds.includes('full') && f.kinds.length === 8 + 4 + 2);
{ let k = 4; const pair = Object.defineProperty(young(1e9), 'making', { get() { return this.ends && k-- > 0; } }), g = run({ pair, best: 400 }), h = run({ pair: young(1e9), best: 400 }); ok('… and until those that are under way have come to their end', g.kinds.length === h.kinds.length + 4 && !pair.ends && k < 0); }
{ const pair = young(1e9), g = run({ pair, best: 400 }); ok('… but not for ever', pair.early === true && g.kinds.length > 14 && g.kinds.length < 32 && g.kinds.at(-1) === ''); const never = young(5, { stays: true }); run({ pair: never }); ok('… and not at all where full pictures are never wanted', never.early === undefined); }
{ const slow = young(1e9), g = run({ pair: slow }), quick = young(100), h = run({ pair: quick, best: 3000 }, 10); ok(`… and only for a second where they would not be ready in time (${g.kinds.length} pictures), to the end where they will be (${h.kinds.length})`, g.kinds.length < 40 && h.kinds.length > 100); }
const c = run({ from: { x: 35, y: 300, z: -13.01 } }); ok('from right above it keeps its distance', c.at.filter(Boolean).every(e => Math.hypot(e[0][0] - 35, e[0][2] + 13) > 49));
console.log(bad ? `${bad} bad` : 'all right'); process.exitCode = bad ? 1 : 0;
