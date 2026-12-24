// Governor of the ray density against made-up graphics cards: node src/render/test/rtfx/density.mjs [v]
import { createGovernor, LADDER, TIER, GOAL, CALM } from '../../rtfx_density.js';
const verbose = process.argv[2] === 'v'; let bad = 0; const rnd = (s => () => (s = Math.imul(s ^ (s >>> 15), 0x2c1b3c6d) + 0x9e3779b9 | 0, (s >>> 0) / 4294967296))(7);
/** base: ms of everything else, ray: ms per ray and pixel, hz of the screen, cpu ms, clock: has a timer query. Frames wait for the screen (two of them may queue up) */
function run({ name = 'high', dense = false, rest = false, base = 5, ray = 1.5, hz = 60, cpu = 4, clock: has = true, cover = { mirror: .4, gather: .9 }, frames = 5400, change }) {
  const clock = { gpu: 0, frame: 0 }, g = createGovernor(cover, clock, rest), aim = (rest ? CALM : GOAL)[dense ? 'dense' : 'auto'], beat = 1000 / hz; let late = 0, steps = 0, last = -1, sum = 0, n = 0, debt = 0; const seen = new Set();
  for (let i = 0; i < frames; i++) {
    if (change && i === frames >> 1) Object.assign(cover, change); const mine = ray * g.work(g.state.step), gpu = (base + mine) * (.97 + .06 * rnd()), need = Math.max(gpu, cpu * (.9 + .3 * rnd())); debt = Math.max(0, debt + need - beat); let dt = beat; while (debt > beat * .5) { dt += beat; debt -= beat; }
    if (has && i % 8 === 7) clock.frame = clock.frame ? clock.frame + (gpu - clock.frame) * .25 : gpu; else if (has) clock.gpu = clock.gpu ? clock.gpu + (mine - clock.gpu) * .25 : mine;
    const s = g.step(dt / 1000, name, dense); if (s !== last) { if (i > frames / 3) steps++; last = s; } if (i > frames / 3) { seen.add(s); sum += dt; n++; if (dt > aim * 1.3) late++; } }
  return { step: last, rays: LADDER[last].join('+'), changes: steps, fps: +(1000 / (sum / n)).toFixed(1), late: +(late / n * 100).toFixed(1), seen: [...seen].join(' ') };
}
const check = (what, o, ok) => { const r = run(o), good = ok(r); if (!good) bad++; if (!good || verbose) console.log(good ? 'ok  ' : 'BAD ', what, JSON.stringify(r)); };
check('strong card, high', { base: 3, ray: .5 }, r => r.step === TIER.high.top && r.fps > 59);
check('strong card, ultra', { name: 'ultra', base: 3, ray: .4 }, r => r.step === TIER.ultra.top && r.fps > 59);
check('middle card, high', { base: 7, ray: 2 }, r => r.step >= 5 && r.step < 9 && r.fps > 58 && r.changes < 8);
check('middle card without a clock', { base: 7, ray: 2, clock: false }, r => r.step >= 5 && r.fps > 57 && r.changes < 14);
check('weak card, medium', { name: 'medium', base: 11, ray: 4 }, r => r.fps > 57 && r.step < 4);
check('weak card, medium, no clock', { name: 'medium', base: 11, ray: 4, clock: false }, r => r.fps > 58 && r.step < 6);
check('far too weak: rays are not the reason', { name: 'high', base: 40, ray: .4 }, r => r.step >= 0 && r.changes < 14);
check('processor is the reason', { base: 4, ray: 1, cpu: 25 }, r => r.step >= 5);
check('processor is the reason, no clock', { base: 4, ray: 1, cpu: 25, clock: false }, r => r.step >= 4);
check('screen with 50 Hz', { base: 4, ray: 1, hz: 50 }, r => r.step >= 7 && r.fps > 49);
check('screen with 144 Hz', { base: 4, ray: 1, hz: 144 }, r => r.step >= 8 && r.fps > 57);
check('dense, middle card', { dense: true, base: 7, ray: 3 }, r => r.step >= 8 && r.fps > 29);
check('dense, weak card', { dense: true, name: 'medium', base: 12, ray: 6 }, r => r.fps > 28 && r.step >= 3);
check('floor that mirrors comes into view', { base: 7, ray: 3, cover: { mirror: 0, gather: .9 }, change: { mirror: .9 } }, r => r.fps > 56);
check('rests, strong card: up to the end', { rest: true, base: 6, ray: 1 }, r => r.step === LADDER.length - 1 && r.fps > 29);
check('rests, middle card', { rest: true, base: 12, ray: 3 }, r => r.step >= 6 && r.fps > 26 && r.changes < 10);
check('rests, weak card, small pixels', { rest: true, name: 'medium', base: 22, ray: 9 }, r => r.fps > 24 && r.changes < 10);
check('rests, weak card, no clock', { rest: true, name: 'medium', base: 18, ray: 9, clock: false }, r => r.fps > 24);
{ // walks and stops by turns: each state keeps its own density, and what was measured in the other one does not disturb it
  const clock = { gpu: 0, frame: 0 }, cover = { mirror: .4, gather: .9 }, two = [createGovernor(cover, clock), createGovernor(cover, clock, true)], got = [[], []]; let now = -1;
  for (let i = 0; i < 9000; i++) { const k = Math.floor(i / 300) & 1, g = two[k]; if (k !== now) { now = k; g.resume(); } const mine = (k ? 3.4 : 1.4) * g.work(g.state.step), gpu = (k ? 9 : 6) + mine; clock.gpu = mine; clock.frame = gpu; g.step(Math.max(1, Math.ceil(gpu / 16.7 - .02)) * 16.7 / 1000, 'high', false); if (i > 4500 && i % 300 > 250) got[k].push(g.state.step); }
  const same = got.every(a => Math.max(...a) - Math.min(...a) <= 1); if (!same || verbose) console.log(same ? 'ok  ' : 'BAD ', 'walks and stops by turns', got.map(a => [...new Set(a)].join(' ')).join(' | ')); if (!same) bad++; }
console.log(bad ? `${bad} FAILED` : 'density: ok'); process.exit(bad ? 1 : 0);
