// Governor of the ray density against made-up graphics cards: node src/render/test/rtfx/density.mjs [v]
import { createGovernor, LADDER, TIER, GOAL } from '../../rtfx_density.js';
const verbose = process.argv[2] === 'v'; let bad = 0; const rnd = (s => () => (s = Math.imul(s ^ (s >>> 15), 0x2c1b3c6d) + 0x9e3779b9 | 0, (s >>> 0) / 4294967296))(7);
/** base: ms of everything else, ray: ms per ray and pixel, hz of the screen, cpu ms, clock: has a timer query. Frames wait for the screen (two of them may queue up) */
function run({ name = 'high', dense = false, base = 5, ray = 1.5, hz = 60, cpu = 4, clock: has = true, cover = { mirror: .4, gather: .9 }, frames = 5400, change }) {
  const clock = { gpu: 0, frame: 0 }, g = createGovernor(cover, clock), beat = 1000 / hz; let late = 0, steps = 0, last = -1, sum = 0, n = 0, debt = 0; const seen = new Set();
  for (let i = 0; i < frames; i++) {
    if (change && i === frames >> 1) Object.assign(cover, change); const mine = ray * g.work(g.state.step), gpu = (base + mine) * (.97 + .06 * rnd()), need = Math.max(gpu, cpu * (.9 + .3 * rnd())); debt = Math.max(0, debt + need - beat); let dt = beat; while (debt > beat * .5) { dt += beat; debt -= beat; }
    if (has && i % 8 === 7) clock.frame = clock.frame ? clock.frame + (gpu - clock.frame) * .25 : gpu; else if (has) clock.gpu = clock.gpu ? clock.gpu + (mine - clock.gpu) * .25 : mine;
    const s = g.step(dt / 1000, name, dense); if (s !== last) { if (i > frames / 3) steps++; last = s; } if (i > frames / 3) { seen.add(s); sum += dt; n++; if (dt > (dense ? GOAL.dense : GOAL.auto) * 1.3) late++; } }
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
console.log(bad ? `${bad} FAILED` : 'density: ok'); process.exit(bad ? 1 : 0);
