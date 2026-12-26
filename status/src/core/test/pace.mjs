// node src/core/test/pace.mjs: how many pictures are under way when the graphics card is slower than the page (core/pace.js)
import { createPace } from '../pace.js';
let clock = 0, bad = 0; performance.now = () => clock; const ok = (c, t) => { if (!c) bad++; console.log(c ? 'ok  ' : 'FAIL', t); };
/** a card that needs `card(i)` ms for picture i and works on one after the other; the page is called every 1000 / hz ms */
function run({ card, hz = 60, seconds = 20, pace = true, lost = () => false }) {
  const done = [], gl = { TIMEOUT_EXPIRED: 1, SYNC_GPU_COMMANDS_COMPLETE: 2, marks: 0, asked: 0, fenceSync: () => (gl.marks++, { at: done.at(-1) }), deleteSync() { gl.marks--; }, clientWaitSync(s) { gl.asked++; return lost(clock) || s.at > clock ? 1 : 0; } }, p = pace ? createPace(gl) : { free: () => true, sent() {} };
  clock = 1000; let most = 0, last = clock, ema = 16; const drawn = [], end = clock + seconds * 1000; for (; clock < end; clock += 1000 / hz) {
    if (!p.free(ema > 25)) continue; ema += (Math.min(100, clock - last) - ema) * .05; drawn.push(clock - last); last = clock; done.push(Math.max(clock, done.at(-1) || 0) + card(drawn.length, clock)); p.sent(); most = Math.max(most, done.filter(t => t > clock).length); }
  const late = drawn.slice(drawn.length >> 1); return { end: done.filter(t => t > clock).length, fps: 1000 * late.length / late.reduce((a, b) => a + b, 0), most, wait: done.at(-1) - clock, gl, n: drawn.length, longest: Math.max(...drawn) }; }

let r = run({ card: () => 213, pace: false }); ok(r.wait > 200e3, `without it: the card is ${(r.wait / 1000).toFixed(0)} s behind after 20 s`);
r = run({ card: () => 213 }); ok(r.end <= 2 && r.wait < 450 && Math.abs(r.fps - 1000 / 213) < .3, `213 ms a picture: ${r.end} under way, ${r.wait.toFixed(0)} ms behind, ${r.fps.toFixed(1)} pictures a second`); ok(r.most <= 5, `… at first ${r.most}, until it is known to be slow`);
r = run({ card: () => 45 }); ok(r.end <= 3 && r.fps > 21.5 && r.fps < 23, `45 ms: ${r.fps.toFixed(1)} pictures a second, the card has always something to do (${r.end} under way)`); r = run({ card: () => 25 }); ok(r.end <= 5 && r.fps > 39, `25 ms: ${r.fps.toFixed(1)} pictures a second (${r.end} under way)`);
r = run({ card: () => 12 }); ok(r.fps > 59.5, `a fast card is not held up: ${r.fps.toFixed(1)}`); ok(r.gl.asked <= r.n / 2, `… and asked before every second frame (${r.gl.asked} questions in ${r.n} frames)`);
r = run({ card: () => 7, hz: 120 }); ok(r.fps > 119, `120 Hz: ${r.fps.toFixed(1)}`);
r = run({ card: i => (i % 200 === 100 ? 1500 : 10) }); ok(r.most <= 5 && r.fps > 36, `one picture of 1.5 s now and then: ${r.most} under way, ${r.fps.toFixed(1)} pictures a second`);
r = run({ card: () => 10, lost: t => t > 5000 && t < 16500 }); ok(r.longest > 9900 && r.longest < 10100 && r.n > 300, `a mark that never comes back: goes on after ${(r.longest / 1000).toFixed(1)} s`); ok(r.gl.marks <= 3, 'no marks are left behind');
r = run({ card: i => (i === 100 ? 8000 : 10) }); ok(r.most <= 5, `one picture of 8 s: nothing is added while the card is busy (${r.most} under way)`);
console.log(bad ? `${bad} failed` : 'all passed'); process.exitCode = bad ? 1 : 0;
