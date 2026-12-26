// Automatic quality: one ladder of rungs, from "runs on an old laptop" to "everything there is". Pure arithmetic without a page, test: test/ladder.mjs; core/climb.js puts it to work.
// - A rung is a quality (TIERS), a share of the pixels, a density of the rays and extras, and what a picture costs there. Neighbours differ by about half at most, so no step is a shock.
// - On the way down the rays give way first, then shadows, models and plants (the quality), the pixels last: less than 80 % of the width is drawn only on the lowest rungs, where nothing else is left.
// - A visit begins where the last one has settled, the first one where the name of the graphics card suggests. 57 pictures a second and more: up, as far as the known costs allow, again and again until it is the top. 40 to 57: one
//   or two rungs up. 24 to 40: this is the place. Less than 24: down until it holds.
// - A screen with 60 pictures a second never tells how much faster the card could be. So without a clock of the card one jump goes to at most three times the cost, and after a second the question is asked again. With a clock (Chrome, Edge, WebGPU) its
//   time counts, not the pictures: a card that is done after 18 ms and then waits for the screen shows 30 a second and still has room.
// - A rung that was too much stays closed for minutes, longer every time. Down is always possible, also after an hour (a phone that gets warm).
// - One long frame says nothing (files, garbage, another window), nor does the time in which the page was hidden. While files arrive nothing goes up, and down only what has been slow for seconds without our own code being the reason.
// - Views differ: from outside, inside, and from above into an open storey. Every place keeps its own closed rungs and the one that has held there.
import { LADDER } from '../render/rtfx_density.js';

/** What a picture costs, in megapixels of surfaces at quality medium. still: models, lists, shadows; drawn: per drawn megapixel; screen: per megapixel of the canvas (resolve, glare, tones). Measured for medium without rays on Apple
 *  graphics in Safari (December 2026: 31 ms, 40 to 47 and 8); low, high and ultra are estimates from what their shaders do. ray: one ray per pixel, an estimate that no card has confirmed yet; filter: the filters of the mirror images and
 *  of the gathered light, mirror and gather: share of the picture that sends such rays (rtfx_density.js) */
export const COST = { still: { low: .4, medium: .75, high: .85, ultra: 1 }, drawn: { low: .6, medium: 1, high: 1.15, ultra: 1.2 }, screen: .2, ray: 2.5, filter: .35, mirror: .4, gather: .9 };
/** the same for the short renderer of the phones, in megapixels of its own surfaces. Measured like the others (about 4 ms, 8 and 6). live: its rays with WebGPU (src/wg/rays) at level 2, measured on a virtual M1: 4 to 7 ms beside a picture of
 *  24 to 33; levels: what the others cost against that one */
export const SHORT = { still: { low: .4, medium: .6, high: .9, ultra: .95 }, drawn: 1, screen: .7, live: .39, levels: [.4, .6, 1, 1.6, 2.4] };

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
// Phones: id, quality, share of the width of the screen that the canvas has, share of the canvas that is drawn, level of the live rays (only with WebGPU, -1 = none), extras. The glare, the light meter and the tones cost as much as the
// scene, so at the bottom the canvas itself gets smaller
const FINE = { lod: 1, foliage: 1 }, FINEST = { ...FINE, shadow: 2048, px: 3.3 };
const PHONE = [['low1', 'low', .6, 1, -1], ['low2', 'low', .75, 1, -1], ['medium1', 'medium', 1, .85, 1], ['medium2', 'medium', 1, 1, 1], ['high1', 'medium', 1, 1, 2, FINE], ['ultra1', 'medium', 1, 1, 3, FINEST], ['ultra2', 'medium', 1, 1, 4, FINEST]];
const PHONE_HAND = { medium: [['medium-2', 'medium', .6, 1, -1], ['medium-1', 'medium', .75, 1, -1]] }; PHONE_HAND.high = PHONE_HAND.ultra = PHONE_HAND.medium;
/** Phones that draw with WebGL: one canvas, one set of lists, models and shadows, only the share of the pixels that is drawn changes. Made while nobody knew why Safari lost the 3D view with the rungs above; it was the copy of the canvas that lay
 *  over the change (cover() in climb.js), and without that all of them held there, too (GitHub's Mac, 26 December 2026). `full` (?ladder=all) brings
 *  the others back for tests */
const PLAIN = { auto: [['low1', 'medium', 1, .55, -1], ['low2', 'medium', 1, .7, -1], ['medium1', 'medium', 1, .85, -1], ['medium2', 'medium', 1, 1, -1]], low: [['low-1', 'low', .75, .6, -1], ['low1', 'low', .75, .8, -1], ['low2', 'low', .75, 1, -1]] };
PLAIN.medium = PLAIN.high = PLAIN.ultra = PLAIN.auto.map(([id, ...r]) => [id === 'low1' ? 'medium-2' : id === 'low2' ? 'medium-1' : id, ...r]);
export const GROUPS = ['low', 'medium', 'high', 'ultra'], rank = g => GROUPS.indexOf(g), groupOf = id => id.match(/^[a-z]+/)[0];

/** cost of the rays per drawn megapixel. half: the light is gathered on a grid of half the size */
export const rayCost = (step, half, gather = true, c = COST) => (step < 0 ? 0 : c.ray * (c.filter + LADDER[step][0] * c.mirror + (gather ? (c.filter + 2 * LADDER[step][1] * c.gather) * (half ? .25 : 1) : 0)));

/** The rungs for this window, from cheap to dear: { id, group, tier: key of TIERS, move, rest: share of the canvas width that is drawn, rays: [moving, resting] steps, gather, half, paths: path tracing at rest, set: what differs from TIERS,
 *  extra: what only WebGPU has: { rays: level of the live rays, -1 = none }, cost: [moving, resting] }.
 *  o: tiers (TIERS), screen: megapixels of the window in real pixels, ratio: of those per CSS pixel, rays: auto | dense | off (off also where there is no ray hierarchy), hand: the quality that was picked, null = automatic, lean and lite: phone
 *  and its short renderer, extras: false = nothing above what a phone is known to hold (after a visit that broke off), live: it draws with WebGPU and has rays, full: see PLAIN */
export function rungs({ tiers, screen = 2, ratio = 1, rays = 'auto', hand = null, lean = false, lite = lean, extras = true, live = false, full = false }) {
  const all = []; hand = hand === 'auto' ? null : hand;
  if (lean) {
    const has = PHONE.filter(r => tiers[r[1]] && (extras || rank(groupOf(r[0])) < 2) && (live || r[0] !== 'ultra2')), top = has.at(-1), own = hand && has.filter(r => groupOf(r[0]) === hand), plain = !live && !full, l = plain ? PLAIN[tiers.medium ? hand || 'auto' : 'low'] : !hand ? has : own.length ? [...(PHONE_HAND[hand] || []).map(r => [...r.slice(0, 5), own[0][5]]), ...own] : has.filter(r => groupOf(r[0]) === groupOf(top[0]));
    for (const [id, tier, wide, share, level, more] of l) {
      const group = groupOf(id), px = Math.min(Math.max(more?.px || 0, tier === 'low' && tiers.medium ? tiers.medium.px : tiers[tier].px), screen * wide * wide), C = Math.min(px, screen), c = lite ? SHORT : { still: COST.still, drawn: COST.drawn[tier], screen: COST.screen }, seen = live && rays !== 'off' ? level : -1, cost = c.still[plain ? tier : group] + C * share * share * (c.drawn + (seen < 0 ? 0 : SHORT.live * SHORT.levels[seen])) + C * c.screen;
      all.push({ id, group, tier, move: share, rest: share, rays: [-1, -1], gather: false, half: false, paths: false, set: { ...more, px }, extra: { rays: seen }, cost: [cost, cost] }); }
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
const SLOW = 1000 / 23.5, ROOMY = 1000 / ROOM, QUICK = 1000 / FAST, UP = 37 /* ms that a rung may take by calculation before it is tried */, LEAP = 48 /* … when the screen hides how fast the card is */, WAITS = 31 /* … when every picture waits for the next refresh: 34 would be shown like 50 */, DOWN = 38.5 /* … on the way down */;
const MOST = 5000 /* longest frame that the clock counts: the machine may have slept */, LONG = 250 /* one frame like this says nothing, three in a row do */, KEEP = 2500, AGE = 5000, PROOF = 5000 /* ms that a rung has to hold until it counts as settled */, SHUT = 18e4 /* ms that a failed rung stays closed at first */, SHUT_MOST = 18e5, always = () => true;

/** list: rungs(). at: where to begin, settled: { place: id } from the last visit */
export function createLadder(list, { at = 0, settled = {}, place = '' } = {}) {
  const s = { /** the rung in use, the one that is aimed at (another quality has to wait until the view rests) */ at, want: at, /** ms that were counted */ clock: 0, place, state: -1, /** mean length of a picture, ms; 0 = not known yet */ ms: 0, gpu: 0, js: 0, /** since when this rung holds, 0 = not yet */ since: 0, skip: 3, pause: 500, long: 0, next: 0, /** the last step went up: from where, when */ trial: null, quiet: 0, hush: SHUT, tried: null, /** our own code only seemed to be the brake */ card: false, /** only the rung that is wanted, none on the way to it */ whole: false, home: -1, changes: 0, /** place -> { roof, until, wait } */ shut: {}, /** place -> id of the rung that has held */ settled: { ...settled }, /** no steps, only measure */ fixed: false };
  const win = [0, 1, 2].map(() => ({ dt: [], t: [], sum: 0 })); // moving, resting, while files arrive
  const empty = w => { w.dt.length = w.t.length = 0; w.sum = 0; }, clear = ms => { win.forEach(empty); s.pause = Math.max(s.pause, ms); s.skip = Math.max(s.skip, 3); s.long = 0; s.js = s.gpu = 0; };
  const put = (w, dt, keep) => { while (w.t.length && s.clock - w.t[0] > AGE + keep) { w.sum -= w.dt.shift(); w.t.shift(); } w.dt.push(dt); w.t.push(s.clock); w.sum += dt; while (w.dt.length > 8 && w.sum - w.dt[0] > keep) { w.sum -= w.dt.shift(); w.t.shift(); } };
  /** without the slowest tenth: single long frames come from files and from the garbage collector */
  const mean = (l, from = 0) => { const b = l.slice(from).sort((x, y) => x - y), n = Math.max(1, Math.ceil(b.length * .9 - 1e-6)); let t = 0; for (let i = 0; i < n; i++) t += b[i]; return t / n; };
  const roof = p => { const c = s.shut[p]; return c && s.clock < c.until ? c.roof : Infinity; };
  function shut(i) { const c = s.shut[s.place] ||= { roof: Infinity, until: 0, wait: SHUT }; if (s.clock < c.until && i >= c.roof) return; c.roof = s.clock < c.until ? Math.min(c.roof, i) : i; c.until = s.clock + c.wait; c.wait = Math.min(c.wait * 2, SHUT_MOST); }
  function go(to) { s.trial = to > s.at ? { from: s.at, t: s.clock } : null; s.at = to; s.since = 0; s.changes++; clear(250); s.pause = 250; s.skip = 3; return to; }
  /** as near to the wanted rung as is possible now */
  function reach(can) { if (s.whole) return can(s.want) ? s.want : s.at; const d = Math.sign(s.want - s.at); for (let i = s.want; i !== s.at; i -= d) if (can(i)) return i; return s.at; }
  /** m: ms per picture. other: the graphics card is not what the pictures wait for */
  function fall(m, r, other) {
    if (s.at === 0) return; s.home = -1; s.since = 0; const c = list[s.at].cost[r];
    if (other && !s.card) { // Without a clock of the card this is a guess: calls to a card that is behind make our own code wait, too. So a much lighter rung is tried first; if that helps, it was the card after all. Else fewer models, plants and
      // shadows may help, that is the next quality; and if that was no use either, the better picture comes back
      if (s.clock < s.quiet || s.tried?.at === s.at) return; const y = s.tried, helped = y && m < y.m * (1 - .4 * (1 - c / y.c)); s.whole = true; const lower = () => { const q = list[s.at].tier; let to = s.at; while (to > 0 && list[to].tier === q) to--; return list[to].tier === q ? -1 : to; };
      if (helped && !(s.gpu > 0)) { s.card = true; s.tried = null; } else {
        let to = -1; if (!y && !(s.gpu > 0)) { to = s.at - 1; while (to > 0 && list[to].cost[r] > c * .6) to--; } else if (!y || !y.last) to = lower();
        if (to < 0) { s.quiet = s.clock + s.hush; s.hush = Math.min(s.hush * 2, SHUT_MOST); s.want = y ? y.from : s.at; s.tried = null; return; }
        s.tried = { from: y ? y.from : s.at, at: s.at, m: y ? y.m : m, c: y ? y.c : c, last: !!y || s.gpu > 0 }; s.want = to; return; } }
    s.whole = false; s.tried = null; let to = s.at - 1; while (to > 0 && m * list[to].cost[r] / c > DOWN) to--; if (s.trial) to = Math.max(to, Math.min(s.trial.from, s.at - 1)); shut(s.at); s.want = to;
  }
  /** load: ms that the card needs, as far as it is known. The resting view costs more than the moving one, so it decides */
  function climb(m, load, r) {
    const fast = load <= QUICK, c = list[s.at].cost[r], most = s.gpu > 0 && m > 20 && m > load * 1.3 ? WAITS : fast && !(s.gpu > 0) ? LEAP : UP, end = Math.min(list.length, roof(s.place), fast ? Infinity : s.at + 3); let to = s.at; for (let i = s.at + 1; i < end && load * list[i].cost[1] / c <= most; i++) to = i; s.want = Math.max(to, s.home); s.whole = false;
  }
  return {
    state: s, get list() { return list; }, get rung() { return list[s.at]; },
    /** pictures a second, 0 = not known yet */ get fps() { return s.ms > 0 ? 1000 / s.ms : 0; },
    /** What was measured says nothing any more: another size, the page was hidden */ clear,
    /** other rungs (another window, rays switched off, picked by hand). start: where to begin, otherwise on the same rung, or on one that costs as much */
    use(l, start = -1) { const old = list[s.at]; list = l; const to = start >= 0 ? start : find(l, old.id, old.cost[1]), c = s.at; s.at = s.want = to; s.home = -1; s.trial = s.tried = null; s.since = 0; if (start >= 0 || l[to].id !== old.id) { s.shut = {}; if (to !== c) s.changes++; } clear(400); return to; },
    /** Once per frame → the rung to use. dt: ms since the last frame, js: ms of our own code in it, gpu: ms of the graphics card (0 = unknown), moving: the view moves, loading: files arrive or shaders are made, done: the view rests and its picture
     *  is finished, so the card idles, place: kind of view, can(i): is that rung possible at this moment */
    step({ dt, js = 0, gpu = 0, moving = false, loading = false, done = false, place: p = s.place, can = always }) {
      if (!(dt > 0)) return s.at; s.clock += Math.min(dt, MOST);
      if (p !== s.place) { s.place = p; clear(300); if (!s.fixed) { const back = s.settled[p] ? list.findIndex(r => r.id === s.settled[p]) : -1; s.home = Math.min(back >= 0 ? back : s.at, roof(p) - 1); s.want = s.home; s.whole = false; } }
      if (s.fixed) s.want = s.at; else if (s.want !== s.at) { const to = reach(can); if (to !== s.at) return go(to); }
      const r = moving ? 0 : 1; if (r !== s.state) { s.state = r; if (dt < LONG) s.skip = Math.max(s.skip, 4); } if (s.pause > 0 || s.skip > 0) { s.pause -= dt; s.skip--; return s.at; }
      if (dt > LONG) { if (++s.long < 4) return s.at; } else s.long = 0; if (done && r) return s.at;
      const w = win[loading ? 2 : r]; put(w, dt, loading ? 4500 : KEEP); s.js += (js - s.js) * (s.js ? .1 : 1); s.gpu = gpu > 0 ? s.gpu + (gpu - s.gpu) * (s.gpu ? .2 : 1) : 0;
      const n = w.dt.length; if (s.clock < s.next && n > 12 && !s.long) return s.at; s.next = s.clock + 80;
      const m = mean(w.dt), l5 = n >= 5 ? Math.min(...w.dt.slice(-5)) : 0, new_ = s.trial && s.clock - s.trial.t < 3000; if (n >= 8) s.ms = m;
      const slow = loading ? w.sum > 3500 && n >= 8 && m > SLOW && s.js < m * .5 : (w.sum > 700 && n >= 8 && m > SLOW) || l5 > 80 || s.long > 3 || (new_ && n >= 4 && mean(w.dt, -4) > 55);
      if (s.fixed) return s.at; if (slow) { fall(m, r, s.gpu > 0 ? s.gpu < DOWN * .8 && (s.gpu < s.js * .8 || (s.gpu + s.js) * 1.6 < m /* a screen that lets every picture wait makes 50 ms out of 34 */) : s.js > m * .6); return s.at; } if (loading) return s.at;
      if (n >= 8 && w.sum > 700) { s.since ||= s.clock; if (s.clock - s.since > PROOF) { s.settled[p] = list[s.at].id; s.trial = s.tried = null; } }
      if (w.sum < 1000 || n < 24) return s.at; const load = s.gpu > 0 ? Math.min(m, Math.max(s.gpu * 1.1, m * .2)) : m; if (load <= ROOMY) climb(m, load, r); else s.want = Math.max(s.at, s.home); return s.at;
    },
  };
}
