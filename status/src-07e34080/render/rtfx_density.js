// Density of the live rays (rtfx.js): as many as the graphics card has time for. Pure arithmetic without WebGL, test: test/rtfx/density.mjs

/** rays per pixel and frame [mirror images, gather], each step about one and a half times the work of the one before. Every ray of the gather brings a shadow ray to a lamp along */
export const LADDER = [[.0625, .0625], [.125, .125], [.25, .125], [.25, .25], [.5, .25], [.5, .5], [1, .5], [1, 1], [1, 2], [2, 2], [3, 3], [4, 4]];
/** where a quality begins on the ladder, how far it may climb, where it begins when the view comes to rest (then it may climb to the end), where pictures with a fixed number of frames stand; steps of the contact shadows */
export const TIER = { medium: { start: 3, top: 7, rest: 5, fixed: 4, contact: 8 }, high: { start: 5, top: 9, rest: 7, fixed: 7, contact: 10 }, ultra: { start: 7, top: 11, rest: 8, fixed: 9, contact: 12 } };
/** length of a frame that `rays` = auto and dense aim at (ms) */
export const GOAL = { auto: 1000 / 60, dense: 1000 / 30 };
/** the same while the view rests: nothing moves, so the time goes into rays */ export const CALM = { auto: 1000 / 30, dense: 45 };
/** what the filters cost beside the rays, in rays per pixel */ const FILTERS = .7;

/** Which pixel of a cell of 2, 4 or 8 gets its ray in picture a.still % 64 of a resting view. Every block of 2, 4 or 8 pictures holds each of them once. The picture is shifted within a pixel by a sequence that counts the same pictures (Halton, taa.js): in a plain
 *  order the even pixels would always see its right half and the odd ones its left half, and every upright edge in a mirror would have teeth for ever. Searched so that at any time all pixels of a cell have covered an edge of any direction alike: test/rtfx/order.mjs */
const ORDER = [null, '1001100110011010010101100101101010100101011010011010010101100110', '0213302131021230012303121320031221303102213012030123123010233201', '0742365121753064231506471435270643617520526370144731065253204716'];
/** bits: log2 of the pixels in a cell, n: number of the picture, still: pictures since the view came to rest, 0 = it moves -> [pixel, number of its ray]. While the view moves the pixels come in another order in every round, none waits more than a few pictures longer than its turn */
export function order(bits, n, still) {
  const t = ORDER[bits] && still > 0 ? still : 0, round = t ? (n - t >> bits) + 1 + (t >> bits) : n >> bits;
  return [(t ? +ORDER[bits][t & 63] + (t >> 6) /* the next 64 change places */ : n - (bits === 1 ? round * .41421356 % 1 * 2 | 0 : bits === 3 ? round * 3 : round)) & (1 << bits) - 1, round];
}

/** cover: { mirror, gather } share of the picture that sends rays. clock: { gpu, frame } ms of the graphics card for the rays with their filters and for the whole picture, 0 = unknown.
 *  Down at once when pictures come too late; up when the clock shows room for the next step (without a clock: after two calm seconds, on trial). A step that was too much stays closed for a while, longer each time.
 *  Where fewer rays do not help, the time goes elsewhere (processor, a slow screen): back to where it was, and quiet for a minute */
export function createGovernor(cover, clock, rest = false) {
  const AIM = rest ? CALM : GOAL, s = { key: '', step: 0, goal: AIM.auto, /** mean length of a frame, the same over some seconds */ ms: AIM.auto, long: AIM.auto, wait: 0, calm: 0, /** closed step, frames until it opens, the next such time */ roof: 99, back: 0, penalty: 900, /** last step down: from where, ms before, how often without success */ from: 0, before: 0, vain: 0, quiet: 0 };
  const work = i => FILTERS + LADDER[i][0] * cover.mirror + 2 * LADDER[i][1] * cover.gather;
  function go(to) { s.step = to; s.wait = 25; s.calm = 0; s.long = Math.min(s.long, s.goal); clock.gpu = clock.frame = 0; return to; }
  return {
    state: s, work, /** can the density still give time back */ get spare() { return s.step > 0 && !s.quiet; },
    /** its state (moving, resting) begins again: what was measured before it says nothing */ resume() { s.wait = 20; s.calm = 0; s.before = 0; s.ms = s.long = s.goal; clock.gpu = clock.frame = 0; },
    /** the automatic quality decides (core/climb.js): this step. dt s, for the numbers in the panel */ hold(to, dt = 0) { if (dt > 0 && dt < .25) s.ms += (dt * 1000 - s.ms) * .12; if (s.step !== to) go(to); s.key = ''; return to; },
    /** once per frame. dt s, name tier, dense, free = the picture is sharp enough (otherwise its pixels come first) */
    step(dt, name, dense, free = true) {
      const t = TIER[name], top = rest ? LADDER.length - 1 : t.top, key = name + dense, goal = dense ? AIM.dense : AIM.auto, now = s.step; if (s.key !== key) Object.assign(s, { key, goal, step: Math.min(top, (rest ? t.rest : t.start) + (dense ? 2 : 0)), wait: 40, roof: 99, back: 0, penalty: 900, ms: goal, long: goal, calm: 0, from: 0, before: 0, vain: 0, quiet: 0 });
      if (dt > .25 || !(dt > 0)) return s.step; const ms = Math.min(dt, .1) * 1000; s.ms += (ms - s.ms) * .12; s.long += (ms - s.long) * .015; if (s.back > 0 && --s.back === 0) s.roof = 99; if (s.quiet > 0) s.quiet--; if (s.wait > 0) { s.wait--; return s.step; }
      if (s.before > 0) { // the last step down: did it help?
        const helped = s.ms < s.before * .95 || s.ms < goal * 1.1; s.before = 0; s.vain = helped ? 0 : s.vain + 1; if (helped) s.from = 0; if (s.vain >= 3) { s.vain = 0; s.quiet = 3600; s.roof = 99; return go(s.from); } }
      const roomy = clock.frame > 0 && clock.frame < goal * .78, late = s.ms > goal * 1.17 || (!clock.frame && s.long > goal * 1.04); // roomy: the graphics card is not what the pictures wait for
      if (late && !roomy && !s.quiet && now > 0) { // as far down as the time that is missing asks for
        let to = now - 1; const part = clock.gpu > 0 ? 1 - (s.ms - goal) / clock.gpu : 0; if (clock.gpu > 0) while (to > 0 && work(to) > work(now) * part) to--; s.from ||= now; s.before = s.ms; s.roof = now; s.back = s.penalty; s.penalty = Math.min(s.penalty * 2, 14400); return go(to); }
      s.calm = roomy || (!late && s.ms < goal * 1.06) ? s.calm + 1 : 0; if (!free || s.calm < 20 || now >= Math.min(top, s.roof - 1)) return now;
      const next = clock.gpu > 0 && clock.frame > 0 ? clock.frame + clock.gpu * (work(now + 1) / work(now) - 1) : 0; return (next ? next < goal * .84 : s.calm > 120) ? go(now + 1) : now;
    },
  };
}
