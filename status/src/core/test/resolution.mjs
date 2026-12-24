// node src/core/test/resolution.mjs: the resolution control against made-up graphics cards and screens, beside the rule it replaces
import { createResolution, canvasSize, CALM } from '../resolution.js';
import { TIERS } from '../quality.js';
let bad = 0; const ok = (c, t) => { if (!c) bad++; console.log(c ? 'ok  ' : 'FAIL', t); };
let seed = 7; const rnd = () => (seed = (seed * 16807) % 2147483647) / 2147483647;

/** card: ms = fixed + perMp * drawn megapixels. The screen shows a finished picture at its next refresh; loading: 16 s with stalls of our own code */
function run({ hz, fixed, perMp, name, w, h, ratio, seconds, move, load = 16, old = false }) {
  const tier = TIERS[name], [W, H, k] = canvasSize(w, h, ratio, tier), out = old ? Math.min(ratio, { low: 1, medium: 1, high: 1.5, ultra: 2 }[name]) : k, mp = w * h * out * out / 1e6, g = createResolution(), min = { low: .55, medium: .6, high: .65, ultra: .8 }[name];
  let t = 0, scale = 1, ema = 16, n = 0, late = 0, log = [], changes = 0;
  while (t < seconds) {
    const moving = move(t), loading = t < load, js = loading && rnd() < .3 ? 40 + rnd() * 120 : 4 + rnd() * 2, gpu = fixed + perMp * mp * scale * scale, cost = Math.max(js, gpu * (.95 + rnd() * .1)) + late, tick = 1000 / hz, dt = Math.max(tick, Math.ceil(cost / tick - .02) * tick); late = 0; const was = scale;
    if (old) { ema += (Math.min(100, dt) - ema) * .05; if (n % 45 === 44) { if (ema > 21) scale = Math.max(min, scale * .92); else if (ema < 14.5) scale = Math.min(1, scale * 1.04); } }
    else scale = g.step({ dt, js, moving, tier, name, ratio: out, pixels: mp, loading: loading && js > 30 });
    if (Math.abs(scale - was) > .001 && t > load) changes++; t += dt / 1000; n++; log.push([t, dt, scale, moving]);
  }
  const part = (a, b, m) => log.filter(l => l[0] > a && l[0] <= b && l[3] === m), av = (l, i) => l.reduce((s, x) => s + x[i], 0) / Math.max(1, l.length); return { part, av, changes, out, mp, W, H, g };
}
const always = () => true, stop = t => t % 12 < 8; // moves 8 s, rests 4 s
const css = (r, s) => (s * r.out).toFixed(2);

{ // the fault that was seen: a fast card on a 60 Hz screen
  const c = { hz: 60, fixed: 4, perMp: 1.2, name: 'high', w: 1512, h: 860, ratio: 2, seconds: 90, move: always }, a = run({ ...c, old: true }), b = run(c), sa = a.av(a.part(60, 90, true), 2), sb = b.av(b.part(60, 90, true), 2);
  console.log(`fast card, 60 Hz, Retina: before ${css(a, sa)} drawn pixels per CSS pixel of 2 on the screen, now ${css(b, sb)}`); ok(sa < .7, 'the old rule stays low for good'); ok(sb > .98 && b.out > 1.99, 'the new one draws every pixel of the screen, also while moving'); }
{ const c = { hz: 120, fixed: 4, perMp: 1.2, name: 'high', w: 1512, h: 860, ratio: 2, seconds: 90, move: stop }, b = run(c); ok(b.av(b.part(60, 90, false), 2) > .98 && b.av(b.part(60, 90, true), 2) > .98, '120 Hz screen: full resolution'); }
for (const [what, c] of Object.entries({
  'weak card, medium, 60 Hz, Retina': { hz: 60, fixed: 6, perMp: 8, name: 'medium', w: 1440, h: 820, ratio: 2 }, 'weak card, high, 60 Hz': { hz: 60, fixed: 5, perMp: 9, name: 'high', w: 1920, h: 960, ratio: 1 },
  'middle card, high, 60 Hz, 4K at 150 %': { hz: 60, fixed: 4, perMp: 3.2, name: 'high', w: 2560, h: 1330, ratio: 1.5 }, 'phone, low, 60 Hz': { hz: 60, fixed: 5, perMp: 7, name: 'low', w: 390, h: 760, ratio: 3 },
})) {
  const b = run({ ...c, seconds: 240, move: stop }), m = b.part(120, 240, true), r = b.part(120, 240, false).slice(0), sm = b.av(m, 2), rest = r.filter((l, i) => i > 30), sr = b.av(rest, 2), tier = TIERS[c.name];
  console.log(`${what}: canvas ${b.W} x ${b.H}; moving ${css(b, sm)} drawn pixels per CSS pixel at ${(1000 / b.av(m, 1)).toFixed(0)} pictures a second; at rest ${css(b, sr)} at ${(1000 / b.av(rest, 1)).toFixed(0)}; ${b.changes} changes in 224 s`);
  ok(sm * b.out >= tier.css - .06, 'never below the floor'); ok(sr >= sm - .01 && b.av(rest, 1) < 85, 'at rest at least as sharp, page still responsive'); ok(b.changes < 90, 'no flutter');
}
{ // the processor is the brake: fewer pixels would not help
  const g = createResolution(); let s; for (let i = 0; i < 2000; i++) s = g.step({ dt: 40, js: 34, moving: true, tier: TIERS.high, name: 'high', ratio: 1, pixels: 2 }); ok(s > .98, 'slow processor: the picture stays sharp'); }
{ const g = createResolution(); let s; for (let i = 0; i < 6000; i++) s = g.step({ dt: 33.4, js: 5, moving: true, tier: TIERS.high, name: 'high', ratio: 1, pixels: 2 }); ok(s > .98, 'a screen with 30 pictures a second is no reason for fewer pixels'); }
{ // a card that needs 24 ms from the first picture on never shows the 60 Hz of its screen: it gets them with fewer pixels
  const b = run({ hz: 60, fixed: 4, perMp: 10, name: 'medium', w: 1512, h: 860, ratio: 1.25, seconds: 120, move: always }), l = b.part(60, 120, true); console.log(`slow card, 60 Hz: ${(1000 / b.av(l, 1)).toFixed(0)} pictures a second with ${css(b, b.av(l, 2))} pixels per CSS pixel`); ok(1000 / b.av(l, 1) > 52, 'not mistaken for a screen with 30 pictures a second'); }
{ const g = createResolution(); let s; for (let i = 0; i < CALM + 2; i++) s = g.step({ dt: 16.7, moving: i < 1, tier: TIERS.medium, name: 'medium', ratio: 2, pixels: 5 }); ok(s === 1, `full resolution ${CALM} pictures after the view has come to rest`); }
console.log(bad ? `${bad} failed` : 'all passed'); process.exit(bad ? 1 : 0);
