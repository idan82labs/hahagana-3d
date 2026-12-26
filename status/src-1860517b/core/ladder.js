// Automatic quality: one ladder of rungs, from "runs on an old laptop" to "everything there is". Pure arithmetic without a page, test: test/ladder.mjs; core/climb.js puts it to work.
// - A rung is a quality (TIERS), a share of the pixels, a density of the rays and extras, and what a picture costs there. Neighbours differ by about half at most, so no step is a shock.
// - On the way down the rays give way first, then shadows, models and plants (the quality), the pixels last: less than 80 % of the width is drawn only on the lowest rungs, where nothing else is left.
// - A visit begins where the last one has settled, the first one where the name of the graphics card suggests. 57 pictures a second and more: up, as far as the known costs allow, again and again until it is the top. 40 to 57: one
//   or two rungs up. 24 to 40: this is the place. Less than 24: down until it holds.
// - A screen with 60 pictures a second never tells how much faster the card could be. So without a clock of the card one jump goes to at most three times the cost, and after a second the question is asked again. With a clock (Chrome, Edge, WebGPU) its
//   time counts, not the pictures: a card that is done after 18 ms and then waits for the screen shows 30 a second and still has room.
// - Down is always possible, also after an hour (a phone that gets warm).
// - One long frame says nothing (files, garbage, another window), nor does the time in which the page was hidden. While files arrive nothing goes up, and down only what has been slow for seconds without our own code being the reason.
// - A change costs more than what comes after it: another rung or another place means other models, shadow maps and targets, and for up to one and a half seconds the pictures take 60 to 120 ms (seen in Safari on an M1). So the pictures count
//   only from the moment when nothing new comes in any more and they are all fast or all slow, after three seconds at the latest. Until then only an emergency goes down.
// - The same later on, while a storey is being furnished: a picture that brings in something new, and the one after it, say nothing about the rung; a lower one would not make them faster. For eight seconds at most, then all of them count again.
// - A rung that failed is closed. For how long depends on what it would need by calculation from the rung below: if it should have held, it was perhaps something else, and it gets its next chance after 8 s, then 30 s, then two minutes. Only
//   if the calculation agrees that it is too much, it stays closed for three minutes, longer every time.
// - Safari shows 30 pictures a second as soon as four of them had to wait, and goes back to 60 only when the card is done within 17 ms (WebKit's frame pacer, 27.2). So with a clock (WebGPU) the time of the card decides about going up, whatever the
//   rate says, and about going down both.
// - Phones, and computers with the fast version: the lowest rungs draw so few pixels that it is seen (`soft`). They are the last resort: the first one above them is taken as soon as it should make 25 pictures a second, however fast the soft one is.
// - Views differ: from outside, inside, and from above into an open storey. Every place keeps its own closed rungs and the one that has held there.
import { LADDER } from '../render/rtfx_density.js';

/** What a picture costs, in megapixels of surfaces at quality medium. still: models, lists, shadows; drawn: per drawn megapixel; screen: per megapixel of the canvas (resolve, glare, tones). Measured for medium without rays on Apple
 *  graphics in Safari (December 2026: 31 ms, 40 to 47 and 8); low, high and ultra are estimates from what their shaders do. ray: one ray per pixel, an estimate that no card has confirmed yet; filter: the filters of the mirror images and
 *  of the gathered light, mirror and gather: share of the picture that sends such rays (rtfx_density.js) */
export const COST = { still: { low: .4, medium: .75, high: .85, ultra: 1 }, drawn: { low: .6, medium: 1, high: 1.15, ultra: 1.2 }, screen: .2, ray: 2.5, filter: .35, mirror: .4, gather: .9 };
/** the same for the short renderer of the phones with WebGL, in megapixels of its own surfaces. Measured like the others (about 4 ms, 8 and 6) */
export const SHORT = { still: { low: .4, medium: .6, high: .9, ultra: .95 }, drawn: 1, screen: .7 };
/** the short renderer with WebGPU, measured in Safari on GitHub's M1 (26 December 2026, medium, three views): 12 ms, 6.7 for every megapixel that is drawn and 3.2 for every one of the canvas; that makes 19.6 for a window of 1024 x 622, and the mean
 *  of 17 other views there was 19.7. So 1 is 6.7 ms on an M1, and fewer pixels help less than with WebGL. rays: src/wg/rays at level 2, for every drawn megapixel; levels: what the others cost against that one. low, high and ultra: from few numbers */
export const LIVE = { still: { low: 1.6, medium: 1.8, high: 2.2, ultra: 3 }, drawn: 1, screen: .48, rays: .25, levels: [.55, .6, 1, 1.3, 1.7] };
/** the short renderer on computers, measured in Chrome on GitHub's M1 (26 December 2026, medium, four views): 9 ms, 10 for every megapixel that is drawn and 1.6 for every one of the canvas, so 1 is 10 ms there. low, high and ultra are estimates */
export const OFFICE = { still: { low: .6, medium: .9, high: 1.3, ultra: 1.7 }, drawn: 1, screen: .16 };

// id, share of the width that is drawn while the view moves and while it rests, step of the rays (rtfx_density.js) in both, -1 = none; 'mirror': only mirror images, no gathered light
const DESK = [
  ['low1', .5, .65, -1, -1], ['low2', .65, .8, -1, -1], ['low3', .85, 1, -1, -1],
  ['medium1', .8, .9, -1, -1], ['medium2', 1, 1, -1, -1], ['medium3', .85, .9, 1, 1, 'mirror'], ['medium4', .85, 1, 3, 3], ['medium5', 1, 1, 5, 5],
  ['high1', .85, 1, 4, 4], ['high2', .95, 1, 5, 6], ['high3', 1, 1, 7, 7],
  ['ultra1', 1, 1, 8, 8], ['ultra2', 1, 1, 10, 10], ['ultra3', 1, 1, 11, 11]];
/** below the first rung of a quality that was picked by hand: the quality stays, so rays and pixels have to give way */
const HAND = {
  medium: [['medium-2', .5, .65, -1, -1], ['medium-1', .65, .8, -1, -1]], high: [['high-2', .5, .65, 1, 1], ['high-1', .65, .8, 3, 3]],
  ultra: [['ultra-4', .5, .65, 1, 1], ['ultra-3', .65, .8, 3, 3], ['ultra-2', .8, .9, 5, 5], ['ultra-1', .9, 1, 7, 7]] };
/** what differs from TIERS on the ladder. Largest canvas: the real pixels of the screen on every quality (a smaller canvas is enlarged by the browser, and that is blur); one size of the shadow maps for medium and high, so that nothing
 *  is allocated between them */
const SET = { low: { px: 6 }, medium: { px: 6, shadow: 2048 }, high: { px: 9 }, ultra: { px: 15 } };
/** megapixels that two sizes of the picture may have together (gfx.sizes in pipeline.js and rtfx.js): beyond that the view rests with the pixels it moves with, or every stop would allocate */
const PAIR = { low: 2.6, medium: 5, high: 10, ultra: 20 };
// Phones: id, quality, share of the width of the largest canvas (px in TIERS) that the canvas has, share of the canvas that is drawn, level of the live rays (only with WebGPU, -1 = none). Always one set of lists, models and shadow maps: they have to fit
// into 2 GB, so the ladder takes nothing that needs more memory than the rung it begins with.
// A new size of the canvas means new images everywhere, and Safari on iPhones gives the old ones back late or never. Until release 37 three rungs had one of their own, up and down, and phones closed the page. So now only the last resort has a
// smaller one, and there is no way back up from it in the same visit (climb.js)
const PLAIN = { auto: [['low1', 'medium', .6, .8, -1], ['low2', 'medium', 1, .6, -1], ['medium1', 'medium', 1, .8, -1], ['medium2', 'medium', 1, 1, -1]], low: [['low-2', 'low', .6, .8, -1], ['low-1', 'low', 1, .6, -1], ['low1', 'low', 1, .8, -1], ['low2', 'low', 1, 1, -1]] };
/** `low` picked by hand on a phone: as fast as it goes. One rung alone, or every millisecond that is gained would be spent on pixels again until 28 pictures a second are left; and with the models, lists and shadow maps that are there already, so
 *  that the change itself needs no memory. */
const QUICKLY = { medium: [['low0', 'medium', 1, .5, -1]], low: [['low0', 'low', 1, .6, -1]] };
PLAIN.medium = PLAIN.high = PLAIN.ultra = PLAIN.auto.map(([id, ...r]) => [id.startsWith('low') ? `medium-${3 - id[3]}` : id, ...r]);
/** The same where the scene is drawn straight into the canvas (render/direct.js): there is no picture of another size in between, so there are two rungs only. Low by hand means the smaller canvas */
const BARE = { auto: [['low1', 'medium', .7, 1, -1], ['medium1', 'medium', 1, 1, -1]], low: [['low1', 'low', .75, 1, -1], ['low2', 'low', 1, 1, -1]], quick: { medium: [['low0', 'medium', .7, 1, -1]], low: [['low0', 'low', .75, 1, -1]] } };
BARE.medium = BARE.high = BARE.ultra = [['medium-1', ...BARE.auto[0].slice(1)], BARE.auto[1]];
/** With WebGPU the canvas stays as it is: on iPhones Safari does not give back what lay on the graphics card when an image is made anew, and closes the page after three to five times (bugs.webkit.org/show_bug.cgi?id=312563). Up to level 2 the
 *  rays share one set of images; climb.js counts the other changes */
const PHONE = [['low1', 'medium', 1, .55, -1], ['low2', 'medium', 1, .7, -1], ['medium1', 'medium', 1, .85, 0], ['medium2', 'medium', 1, 1, 1], ['high1', 'medium', 1, 1, 2]], PHONE_HAND = { medium: [['medium-2', ...PHONE[0].slice(1)], ['medium-1', ...PHONE[1].slice(1)]] }; PHONE_HAND.high = PHONE_HAND.ultra = PHONE_HAND.medium;
const FINE = { lod: 1, foliage: 1 };
// The fast version on a computer (version.js), often with the graphics inside a processor and a large window: id, quality, largest canvas in megapixels, share of its width that is drawn, extras. First the finer models and shadows give way, then the
// drawn pixels down to three quarters of the width, then plants, models and shadows (low), and only what is weaker still gets a smaller canvas, too. fine: 1.5 pixels and more per CSS pixel; there fewer of them are not seen, so the models stay longer
const BEST = { lod: .7, foliage: 1, shadow: 3072 }, WEAK = {
  plain: [['low1', 'low', 1, .55], ['low2', 'low', 1.7, .6], ['low3', 'low', 2.5, .65], ['low4', 'low', 3.4, .75], ['medium1', 'medium', 4.8, .75], ['medium2', 'medium', 6.5, .85], ['medium3', 'medium', 9, .85], ['medium4', 'medium', 9, 1], ['high1', 'medium', 9, 1, FINE], ['ultra1', 'medium', 9, 1, BEST]],
  fine: [['low1', 'low', 1, .55], ['low2', 'low', 1.7, .6], ['low3', 'low', 2.5, .6], ['medium1', 'medium', 2.5, .6], ['medium2', 'medium', 3.4, .65], ['medium3', 'medium', 4.8, .65], ['medium4', 'medium', 6.5, .75], ['medium5', 'medium', 9, .85], ['medium6', 'medium', 9, 1], ['high1', 'medium', 9, 1, FINE], ['ultra1', 'medium', 9, 1, BEST]] };
/** … level of the live rays there, with WebGPU (Macs) */ const SEEN = { low: -1, medium: 1, high: 2, ultra: 3 };
/** picked by hand: its models and shadows stay, only the pixels give way */
const weakHand = (l, hand) => { const own = l.filter(r => groupOf(r[0]) === hand), mid = l.filter(r => groupOf(r[0]) === 'medium'), all = [...[['medium-3', 'medium', 1.7, .55], ['medium-2', 'medium', 2.5, .6], ['medium-1', 'medium', 3.4, .7]].filter(r => r[2] < mid[0]?.[2]), ...mid]; return hand === 'low' ? own : hand === 'medium' ? all : [...all.slice(0, -1).map((r, i, a) => [`${hand}-${a.length - i}`, ...r.slice(1), own[0][4]]), ...own]; };
export const GROUPS = ['low', 'medium', 'high', 'ultra'], rank = g => GROUPS.indexOf(g), groupOf = id => id.match(/^[a-z]+/)[0];

/** cost of the rays per drawn megapixel. half: the light is gathered on a grid of half the size */
export const rayCost = (step, half, gather = true, c = COST) => (step < 0 ? 0 : c.ray * (c.filter + LADDER[step][0] * c.mirror + (gather ? (c.filter + 2 * LADDER[step][1] * c.gather) * (half ? .25 : 1) : 0)));

/** The rungs for this window, from cheap to dear: { id, group, tier: key of TIERS, move, rest: share of the canvas width that is drawn, rays: [moving, resting] steps, gather, half, paths: path tracing at rest, set: what differs from TIERS,
 *  extra: what only WebGPU has: { rays: level of the live rays, -1 = none }, live: what they cost of it, soft: so few pixels that it is seen, cost: [moving, resting] }.
 *  o: tiers (TIERS), screen: megapixels of the window in real pixels, ratio: of those per CSS pixel, rays: auto | dense | off (off also where there is no ray hierarchy), hand: the quality that was picked, null = automatic, lean and lite: phone
 *  and its short renderer, direct: straight into the canvas, desk: the same on a computer, extras: false = nothing above what a phone is known to hold (after a visit that broke off), live: it draws with WebGPU and has rays */
export function rungs({ tiers, screen = 2, ratio = 1, rays = 'auto', hand = null, lean = false, lite = lean, desk = false, extras = true, live = false, direct = false }) {
  const all = []; hand = hand === 'auto' ? null : hand;
  if (desk) {
    const has = WEAK[ratio < 1.5 ? 'plain' : 'fine'].filter(r => tiers[r[1]] && (extras || rank(groupOf(r[0])) < 2)), c = live ? LIVE : lite ? OFFICE : COST;
    for (const [id, tier, most, share, more] of !hand ? has : weakHand(has, has.some(r => groupOf(r[0]) === hand) ? hand : groupOf(has.at(-1)[0]))) {
      const group = groupOf(id), px = Math.min(most, tiers[tier].px, screen), level = live && rays !== 'off' ? SEEN[group] : -1, cost = c.still[group] + px * share * share * ((c.drawn[tier] ?? c.drawn) + (level < 0 ? 0 : c.rays * c.levels[level])) + px * c.screen;
      all.push({ id, group, tier, move: share, rest: share, rays: [-1, -1], gather: false, half: false, paths: false, set: { ...more, px }, extra: { rays: level }, live: level < 0 ? 0 : px * share * share * c.rays * c.levels[level], soft: hand ? id.includes('-') : group === 'low', cost: [cost, cost] }); }
  } else if (lean) {
    const plain = !live || !tiers.medium, has = PHONE.filter(r => extras || rank(groupOf(r[0])) < 2), own = hand && has.filter(r => groupOf(r[0]) === hand), l = plain && hand === 'low' ? (direct ? BARE.quick : QUICKLY)[tiers.medium ? 'medium' : 'low'] : plain ? (direct ? BARE : PLAIN)[tiers.medium ? hand || 'auto' : 'low'] : !hand ? has : own.length ? [...(PHONE_HAND[hand] || []), ...own] : has.filter(r => groupOf(r[0]) === groupOf(has.at(-1)[0]));
    for (const [id, tier, wide, share, level] of l) {
      const group = groupOf(id), px = Math.min(tiers[tier].px, screen) * wide * wide, c = live ? LIVE : lite ? SHORT : { still: COST.still, drawn: COST.drawn[tier], screen: COST.screen }, seen = live && rays !== 'off' ? level : -1, cost = c.still[tier] + px * share * share * (c.drawn + (seen < 0 ? 0 : c.rays * c.levels[seen])) + px * c.screen;
      all.push({ id, group, tier, move: share, rest: share, rays: [-1, -1], gather: false, half: false, paths: false, set: { px }, extra: { rays: seen }, live: seen < 0 ? 0 : px * share * share * c.rays * c.levels[seen], soft: hand ? id.includes('-') : group === 'low', cost: [cost, cost] }); }
  } else {
    const own = hand && [...(HAND[hand] || []), ...DESK.filter(r => groupOf(r[0]) === hand)], more = s => (s < 0 || rays === 'off' ? -1 : rays !== 'dense' ? s : s < 6 ? s + 2 : s < 9 ? s + 1 : s);
    for (const [id, move, still, a, b, only] of own || DESK) {
      const tier = groupOf(id), set = SET[tier], C = Math.min(screen, set.px), half = tier === 'medium' || ratio * Math.sqrt(C / screen) > 1.4, gather = !only, steps = [more(a), more(b)];
      const rest = (move * move + still * still) * C > PAIR[tier] ? move : still, cost = [move, rest].map((s, i) => COST.still[tier] + s * s * C * (COST.drawn[tier] + rayCost(steps[i], half, gather)) + C * COST.screen);
      all.push({ id, group: tier, tier, move, rest, rays: steps, gather, half, paths: tier === 'ultra', set, extra: {}, cost }); }
  }
  for (let i = all.length - 2; i >= 0; i--) { const a = all[i].cost, b = all[i + 1].cost; if (a[0] > b[0] * 1.001 || a[1] > b[1] * 1.001 || a[0] + a[1] > (b[0] + b[1]) * .97) all.splice(i, 1); } // without rays, or on a large screen, some rungs cost as much as a better one
  return all;
}
/** Rung of the first visit. guess: the quality that the graphics card suggests, most: cost that it is trusted with (power() in quality.js) */
export function first(list, guess, most) { let i = 0; while (i + 1 < list.length && rank(list[i + 1].group) <= rank(guess) && list[i + 1].cost[0] <= most) i++; return i; }
/** place of a rung in another list: the same one, else the dearest of its quality that costs no more, else the dearest of all that costs no more */
export function find(list, id, cost = 0) {
  const i = list.findIndex(r => r.id === id); if (i >= 0) return i; let k = 0, own = -1; for (let j = 0; j < list.length; j++) if (list[j].cost[1] <= cost * 1.01) { k = j; if (id && list[j].group === groupOf(id)) own = j; } return own >= 0 ? own : k; }

/** pictures a second: at least this many are held, from here on there is room, from here on there is much */
export const HOLD = 24, ROOM = 40, FAST = 57;
const ROOMY = 1000 / ROOM, QUICK = 1000 / FAST;
const CHANGE = 3000 /* ms after a change until the pictures count in any case */, CALM = 6 /* … earlier when nothing new has come in for so many of them, and the last three were fast enough */, DOUBT = 1600 /* … or slow, and so much time has passed */, LAG = 700 /* ms of pictures that a verdict needs */, EXCUSED = 8000 /* ms of pictures in a row that may be left out because something new came in with them */;
const SOON = [8e3, 3e4, 12e4] /* ms that a failed rung stays closed when by calculation it should have held: the first time, the second, the third; then longer every time, but not for the first rung that is not soft */, LASTS = 6e4 /* ms after which its failures are forgotten */;
const MOST = 5000 /* longest frame that the clock counts: the machine may have slept */, LONG = 250 /* one frame like this says nothing, three in a row do */, KEEP = 2500, AGE = 5000, POOR = 50 /* ms per picture that nobody should have to put up with */, HOPELESS = 90 /* … while files arrive and everything is slower */, PROOF = 5000 /* ms that a rung has to hold until it counts as settled */, SHUT = 18e4 /* ms that a failed rung stays closed at first when it was too much by calculation, too */, SHUT_MOST = 18e5, always = () => true;

/** list: rungs(). at: where to begin, settled: { place: id } from the last visit */
export function createLadder(list, { at = 0, settled = {}, place = '', /** pictures a second that are held at least */ hold = HOLD } = {}) {
  const [SLOW, UP /* ms that a rung may take by calculation before it is tried */, LEAP /* … when the screen hides how fast the card is */, WAITS /* … when every picture waits for the next refresh: 34 would be shown like 50 */, DOWN /* … on the way down */, LAST /* … before the first rung that is not soft is tried from one that is */, SURE /* ms by calculation up to which a rung should have held */, SURER /* … the first one that is not soft */] = [1000 / 23.5, 37, 48, 31, 38.5, 40, 30, 36].map(x => x * HOLD / hold);
  const s = { /** the rung in use, the one that is aimed at (another quality has to wait until the view rests) */ at, want: at, /** ms that were counted */ clock: 0, place, state: -1, /** mean length of a picture, ms; 0 = not known yet */ ms: 0, gpu: 0, js: 0, /** since when this rung holds, 0 = not yet */ since: 0, skip: 3, pause: 500, long: 0, next: 0, /** ms for which not even the lowest rung would have been enough, by measure or by calculation: this version of the page is too heavy for the machine (climb.js) */ poor: 0, seen: 0, /** the last step went up: from where, when */ trial: null, quiet: 0, hush: SHUT, tried: null, /** our own code only seemed to be the brake */ card: false, /** only the rung that is wanted, none on the way to it */ whole: false, home: -1, changes: 0, /** since when the last change has been going on, whether its pictures are over, frames without anything new, the slow pictures at its end were meant */ from: 0, over: false, calm: 0, sure: false, /** frames since something new came in, ms that were left out because of that, too many of them */ news: 9, left: 0, spent: false, /** place -> the rung that failed there: { i, id, t: when, n: how often } */ shut: {}, /** place -> { id of a rung: how often it has failed } */ fails: {}, /** place -> id of the rung that has held */ settled: { ...settled }, /** no steps, only measure */ fixed: false, bare: false };
  const win = [0, 1, 2].map(() => ({ dt: [], t: [], sum: 0 })) /* moving, resting, while files arrive */, fresh = { dt: [], t: [], sum: 0 } /* since the last change */, last = { dt: [], t: [], sum: 0 } /* all of the last second and a half */; let full = 0 /* the first rung that is not soft */; const survey = () => { full = Math.max(0, list.findIndex(r => !r.soft)); }; survey();
  const empty = w => { w.dt.length = w.t.length = 0; w.sum = 0; }, /** something changes: what the next pictures take is the change, not the rung */ turn = () => { s.from = s.clock; s.over = false; s.calm = 0; empty(fresh); empty(last); }, clear = ms => { win.forEach(empty); turn(); s.poor = 0; s.pause = Math.max(s.pause, ms); s.skip = Math.max(s.skip, 3); s.long = 0; s.js = s.gpu = 0; };
  const put = (w, dt, keep) => { while (w.t.length && s.clock - w.t[0] > AGE + keep) { w.sum -= w.dt.shift(); w.t.shift(); } w.dt.push(dt); w.t.push(s.clock); w.sum += dt; while (w.dt.length > 8 && w.sum - w.dt[0] > keep) { w.sum -= w.dt.shift(); w.t.shift(); } };
  /** without the slowest tenth: single long frames come from files and from the garbage collector */
  const mean = (l, from = 0) => { const b = l.slice(from).sort((x, y) => x - y), n = Math.max(1, Math.ceil(b.length * .9 - 1e-6)); let t = 0; for (let i = 0; i < n; i++) t += b[i]; return t / n; };
  /** the lowest rung that is closed at a place. need(i): ms that a rung takes by calculation, where that is known. What lies above one that has failed is only open again when that one has held */
  const roof = (p, need) => { const c = s.shut[p]; if (!c) return Infinity; const sharp = c.i === full && full > 0, wait = !need || need(c.i) > (sharp ? SURER : SURE) ? SHUT * 2 ** (c.n - 1) : SOON[c.n - 1] ?? SOON.at(-1) * (sharp ? 1 : 2 ** (c.n - SOON.length)); return s.clock - c.t < Math.min(wait, SHUT_MOST) ? c.i : c.i + 1; };
  function shut(i) { const c = s.shut[s.place], f = s.fails[s.place] ||= {}, { id } = list[i]; if (c && c.i < i) return; f[id] = (f[id] || 0) + 1; s.shut[s.place] = { i, id, t: s.clock, n: f[id] }; }
  function go(to) { s.trial = to > s.at && s.clock >= s.quiet /* otherwise it only comes back from a try with fewer models */ ? { from: s.at, t: s.clock } : null; s.at = to; s.since = 0; s.changes++; const { poor } = s; clear(250); Object.assign(s, { poor /* by calculation it already spoke for the other rung */, pause: 250, skip: 3 }); return to; }
  /** as near to the wanted rung as is possible now */
  function reach(can) { if (s.whole) return can(s.want) ? s.want : s.at; const d = Math.sign(s.want - s.at); for (let i = s.want; i !== s.at; i -= d) if (can(i)) return i; return s.at; }
  /** m: ms per picture. other: the graphics card is not what the pictures wait for */
  function fall(m, r, other) {
    if (s.at === 0) return; s.home = -1; s.since = 0; const c = list[s.at].cost[r];
    if (other && !s.card && !s.trial /* a rung that has only just been tried: it was that one */) { // Without a clock of the card this is a guess: calls to a card that is behind make our own code wait, too. So a much lighter rung is tried first; if that helps, it was the card after all. Else fewer models, plants and
      // shadows may help, that is the next quality; and if that was no use either, the better picture comes back
      if (s.clock < s.quiet || s.tried?.at === s.at) return; const y = s.tried, helped = y && m < y.m * (1 - .4 * (1 - c / y.c)); s.whole = true; const lower = () => { const q = list[s.at].tier; let to = s.at; while (to > 0 && list[to].tier === q) to--; return list[to].tier === q ? -1 : to; };
      if (helped && !(s.gpu > 0)) { s.card = true; s.tried = null; } else {
        let to = -1; if (!y && !(s.gpu > 0)) { to = s.at - 1; while (to > 0 && list[to].cost[r] > c * .6) to--; } else if (!y || !y.last) to = lower();
        if (to < 0) { s.quiet = s.clock + s.hush; s.hush = Math.min(s.hush * 2, SHUT_MOST); s.want = y ? y.from : s.at; s.tried = null; return; }
        s.tried = { from: y ? y.from : s.at, at: s.at, m: y ? y.m : m, c: y ? y.c : c, last: !!y || s.gpu > 0 }; s.want = to; return; } }
    // With a clock the card's own time counts: where every picture waits for the next refresh, 34 ms are shown like 50
    const load = s.gpu > 0 && !other ? Math.min(m, Math.max(s.gpu * 1.1, m - 17)) : m, waits = m > load * 1.3; s.whole = false; s.tried = null; let to = s.at - 1; while (to > 0 && load * list[to].cost[r] / c > (waits ? WAITS + 2 : to === full ? 1000 / 23.5 /* the first sharp one always gets a try: Safari may show 35 ms as 50 */ : DOWN)) to--; if (s.trial) to = Math.max(to, Math.min(s.trial.from, s.at - 1)); shut(s.at); s.want = to;
  }
  /** load: ms that the card needs, as far as it is known. The resting view costs more than the moving one, so it decides */
  function climb(m, load, r) {
    const fast = load <= QUICK, c = list[s.at].cost[r], need = i => load * list[i].cost[1] / c, waits = s.gpu > 0 && m > 20 && m > load * 1.3, most = waits ? WAITS : fast && !(s.gpu > 0) ? LEAP : UP, lid = roof(s.place, need), end = Math.min(list.length, lid, s.shut[s.place] ? s.at + 2 /* something has failed here: one by one */ : fast ? Infinity : s.at + 3); let to = s.at;
    if (load <= ROOMY) for (let i = s.at + 1; i < end && need(i) <= most; i++) to = i; if (s.at < full && full < lid && need(full) <= LAST) to = Math.max(to, full); s.want = Math.max(to, s.home); s.whole = false;
  }
  return {
    state: s, get list() { return list; }, get rung() { return list[s.at]; },
    /** pictures a second, 0 = not known yet */ get fps() { return s.ms > 0 ? 1000 / s.ms : 0; },
    /** What was measured says nothing any more: another size, the page was hidden */ clear,
    /** other rungs (another window, rays switched off, picked by hand). start: where to begin, otherwise on the same rung, or on one that costs as much */
    use(l, start = -1) { const old = list[s.at]; list = l; survey(); for (const [p, c] of Object.entries(s.shut)) { c.i = l.findIndex(r => r.id === c.id); if (c.i < 0) delete s.shut[p]; } const to = start >= 0 ? start : find(l, old.id, old.cost[1]), c = s.at; s.at = s.want = to; s.home = -1; s.trial = s.tried = null; s.since = 0; if (start >= 0 || l[to].id !== old.id) { s.shut = {}; if (to !== c) s.changes++; } clear(400); return to; },
    /** Once per frame → the rung to use. dt: ms since the last frame, js: ms of our own code in it, gpu: ms of the graphics card (0 = unknown), moving: the view moves, loading: files arrive or shaders are made, done: the view rests and its picture
     *  is finished, so the card idles, busy: 2 = something new has come in since the last frame (models, textures, shaders, first draws), 1 = shadow maps still have to be drawn, bare: the live rays of this rung are not in the picture yet (their shaders come after the first picture), place: kind of view, can(i): is that rung
     *  possible at this moment */
    step({ dt, js = 0, gpu = 0, moving = false, loading = false, done = false, busy = 0, bare = false, place: p = s.place, can = always }) {
      if (!(dt > 0)) return s.at; s.clock += Math.min(dt, MOST);
      if (p !== s.place) { s.place = p; clear(300); if (!s.fixed) { const back = s.settled[p] ? list.findIndex(r => r.id === s.settled[p]) : -1; s.home = Math.min(back >= 0 ? back : s.at, roof(p) - 1); s.want = s.home; s.whole = false; } }
      if (s.fixed) s.want = s.at; else if (s.want !== s.at) { const to = reach(can); if (to !== s.at) return go(to); }
      if (s.bare !== bare) { if (s.bare) clear(400); s.bare = bare; } // now they are in: what was measured before says nothing any more
      s.calm = busy || loading ? 0 : s.calm + 1; s.news = busy > 1 ? 0 : s.news + 1; if (loading && !s.over) s.from = s.clock;
      const odd = !loading && !s.spent && (s.news < 2 || (busy > 0 && s.news < CALM) /* its shadow maps */); if (odd) s.spent = (s.left += dt) > EXCUSED; else if (s.left > 0 && (s.left -= dt) <= 0) { s.left = 0; s.spent = false; }
      const r = moving ? 0 : 1; if (r !== s.state) { s.state = r; if (dt < LONG) s.skip = Math.max(s.skip, 4); } if (s.pause > 0 || s.skip > 0) { s.pause -= dt; s.skip--; return s.at; }
      if (dt > LONG) { if (++s.long < 4) return s.at; } else s.long = 0; if (done && r) return s.at;
      const w = win[loading ? 2 : r]; s.js += (js - s.js) * (s.js ? .1 : 1); s.gpu = gpu > 0 ? s.gpu + (gpu - s.gpu) * (s.gpu ? .2 : 1) : 0;
      if (!loading && (odd || !s.over)) { // these pictures do not count (yet)
        const a = last.dt, t = s.clock - s.from; put(last, dt, DOUBT); if (!s.over && !odd) put(fresh, dt, DOUBT); if (a.length >= 8) s.ms = mean(a); const l = fresh.dt, three = l.slice(-3), quick = three.every(x => x <= SLOW), whole = l.length >= 3;
        if (s.over || !(t > CHANGE ? (whole && fresh.sum > LAG / 2) || s.spent : whole && s.calm >= CALM && (quick || (t > DOUBT && three.every(x => x > SLOW))))) {
          const x = mean(a); if (!s.fixed && !(s.gpu > 0 && s.gpu < x * .5) /* otherwise the card has little to do with it */ && (s.long > 3 || (a.length >= 5 && Math.min(...a.slice(-5)) > 150) || (last.sum > 1500 && x > 83))) fall(x, r, false); return s.at; }
        s.over = true; s.sure = !quick; win.forEach(empty); const q = whole ? l : a; let k = q.length - 3; if (!quick || !whole) for (let ms = q.slice(-3).reduce((a, b) => a + b, 0); k > (t < CHANGE ? q.length - s.calm : 0) && ms < LAG; k--) ms += q[k - 1]; for (const x of q.slice(Math.max(0, k))) put(w, x, KEEP);
      } else put(w, dt, loading ? 4500 : KEEP);
      const n = w.dt.length; if (s.clock < s.next && n > 12 && !s.long) return s.at; s.next = s.clock + 80;
      const m = mean(w.dt), l5 = n >= 5 ? Math.min(...w.dt.slice(-5)) : 0; if (n >= 8) s.ms = m;
      const least = m * list[0].cost[r] / list[s.at].cost[r]; s.poor = !s.fixed && n >= 5 && (loading ? least > HOPELESS && s.js < m * .5 && !(s.gpu > 0 && s.gpu < m * .5) : least > POOR) ? s.poor + Math.min(1000, s.clock - s.seen) : 0; s.seen = s.clock;
      const early = !s.sure && s.clock - s.from < CHANGE /* a change may come in two waves */, late = s.gpu > SLOW && m > 28 && !loading /* the pictures still come, but the card is behind */, slow = loading ? w.sum > 3500 && n >= 8 && m > SLOW && s.js < m * .5 : (w.sum > (early ? 2 : 1) * LAG && n >= 8 && (m > SLOW || late)) || l5 > (early ? 150 : 80) || s.long > 3;
      if (s.fixed) return s.at; if (slow) { fall(late ? Math.max(m, s.gpu) : m, r, s.gpu > 0 ? s.gpu < DOWN * .8 && (s.gpu < s.js * .8 || (s.gpu + s.js) * 1.6 < m /* a screen that lets every picture wait makes 50 ms out of 34 */) : s.js > m * .6); return s.at; } if (loading) return s.at;
      if (n >= 8 && w.sum > 700) { s.since ||= s.clock; if (s.clock - s.since > PROOF) { s.settled[p] = list[s.at].id; s.trial = s.tried = null; if (s.at >= s.shut[p]?.i) delete s.shut[p]; if (s.clock - s.since > LASTS && s.fails[p]) delete s.fails[p][list[s.at].id]; } }
      if (w.sum < 1000 || n < 24) return s.at; const q = list[s.at], load = (s.gpu > 0 ? Math.min(m, Math.max(s.gpu * 1.1, m * .2)) : m) * (bare && q.live ? q.cost[r] / (q.cost[r] - q.live) /* what was measured lacks them, what comes will have them */ : 1); if ((load <= ROOMY || s.at < full) && !(s.gpu > 0 && s.js > UP) /* then our own code decides */) climb(m, load, r); else s.want = Math.max(s.at, s.home); return s.at;
    },
  };
}
