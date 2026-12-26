// How many pixels are drawn per frame, where the automatic quality (climb.js) does not decide: with ?ladder=0. Otherwise only the count of frames at rest is kept here (follow). Pure arithmetic without WebGL, test: test/resolution.mjs
// - The canvas always has the real pixels of the screen, up to the pixel budget of the quality (TIERS.px). The browser never has to enlarge a small picture.
// - The view rests: every pixel is drawn, and the resolve (render/taa.js) collects samples until the picture is finished. The frame rate may drop to REST here, nothing moves.
// - The view moves: as many pixels as fit into the frame time, never fewer than TIERS.css per CSS pixel; the resolve brings them back to the size of the screen.
// - Only frames in which the graphics card is the brake count. Loading, compiling and hidden tabs say nothing about the resolution.
// - A card that is too slow looks like a slow screen. So 60 pictures a second are taken as possible until steps down have not helped (vain).
// - Upwards on trial: a screen with 60 pictures a second never reports less than 16.7 ms, so "there is room" can only be found out by trying. A step that was too much stays closed for a while.

/** longest frame while the view rests (ms) */ export const REST = 60;
/** frames without movement until the full resolution comes back */ export const CALM = 8;
const N = 36, clamp = (x, a, b) => Math.min(b, Math.max(a, x)), grid = s => Math.round(s * 20) / 20; // the pipeline allocates in steps of .05

/** size of the canvas in pixels for a window of w x h CSS pixels */
export function canvasSize(w, h, ratio, tier) {
  const k = Math.min(ratio || 1, Math.sqrt(tier.px * 1e6 / Math.max(1, w * h))); return [Math.max(8, Math.round(w * k)), Math.max(8, Math.round(h * k)), k];
}

export function createResolution() {
  const s = { key: '', /** share of the canvas width that is drawn while the view moves, while it rests */ move: 1, rest: 1, scale: 1, low: .5, /** never more than this while moving */ top: 1, wait: 60, roof: 9, open: 0, penalty: 480, before: 0, from: 0, vain: 0, quiet: 0, calm: 0, good: 0, mean: 0, refresh: 1000 / 60 }, ms = [], all = [];
  const forget = n => { ms.length = 0; s.wait = n; s.good = 0; };
  /** mean without the slowest tenth: single long frames come from loading and from the garbage collector */
  const mean = a => { const b = [...a].sort((x, y) => x - y), n = Math.max(1, Math.floor(b.length * .9)); let t = 0; for (let i = 0; i < n; i++) t += b[i]; return t / n; };
  return {
    state: s,
    /** The automatic quality decides (climb.js): the shares of its rung, moving and at rest */
    follow({ moving, move, rest }) { s.calm = moving ? 0 : s.calm + 1; s.move = move; s.rest = rest; return s.scale = s.calm >= CALM ? rest : move; },
    /** once per frame. dt: ms since the last frame, js: ms that our own code took, moving: the camera moves, ratio: canvas pixels per CSS pixel, pixels: of the canvas in millions,
     *  goal: length of a frame that is aimed at, spare: the ray density can still give time back (it goes first), gpu: measured ms of the graphics card, 0 = unknown, loading: files are arriving */
    step({ dt, js = 0, moving, tier, name, ratio = 1, pixels = 1, goal = 1000 / 60, spare = false, gpu = 0, loading = false }) {
      const key = name + ratio.toFixed(2) + goal.toFixed(0) + Math.round(pixels * 4);
      if (s.key !== key) { s.low = grid(clamp(tier.css / ratio, .35, 1)); s.top = tier.single ? grid(Math.min(1, Math.sqrt(tier.start / pixels))) : 1; Object.assign(s, { key, move: Math.max(s.low, grid(Math.min(1, Math.sqrt(tier.start / pixels)))), rest: 1, roof: 9, open: 0, penalty: 480, before: 0, vain: 0, quiet: 0 }); forget(60); }
      if (dt > 0 && dt < 250) { all.push(dt); if (all.length > 120) all.shift(); if (all.length === 120 && !(s.tick = (s.tick || 0) + 1 & 63)) s.refresh = clamp([...all].sort((x, y) => x - y)[6], 4, 1000 / 60); }
      const was = s.calm < CALM && !tier.single; s.calm = moving ? 0 : s.calm + 1; const resting = s.calm >= CALM && !tier.single; if (was === resting && !tier.single) forget(resting ? 20 : 14); // the two states have their own cost. single (phones): one size for both, there is no memory for two
      if (s.open > 0 && --s.open === 0) s.roof = 9; if (s.quiet > 0) s.quiet--;
      if (s.wait > 0) s.wait--; else if (dt < 250 && !loading && js < Math.max(12, dt * .7)) { ms.push(dt); if (ms.length > N) ms.shift(); }
      const aim = Math.max(goal, s.refresh); if (ms.length === N) s.mean = mean(ms);
      if (resting) { // full resolution, less only where a frame would take so long that the page itself becomes sluggish
        if (ms.length >= 8 && !s.wait) { const m = mean(ms); if (m > REST * 1.25 && s.rest > s.move) { s.rest = Math.max(s.move, grid(s.rest * Math.sqrt(REST / m))); forget(12); } }
        return s.scale = Math.max(s.rest, s.move);
      }
      if (ms.length === N) {
        const m = s.mean, roomy = gpu > 0 && gpu < aim * .8;
        if (s.before > 0) { const helped = m < s.before * .96 || m < aim * 1.12; s.before = 0; s.vain = helped ? 0 : s.vain + 1; if (helped) s.from = 0; if (s.vain >= 3 || s.vain && s.move <= s.low) { s.move = Math.max(s.move, s.from); s.vain = 0; s.from = 0; s.quiet = 3600; s.roof = 9; forget(30); return s.scale = s.move; } } // fewer pixels do not help, or not enough: the brake is elsewhere, the screen is slow or the floor is reached
        if (m > aim * 1.18 && !roomy && !spare && !s.quiet && s.move > s.low) {
          const to = Math.max(s.low, Math.min(grid(s.move * clamp(Math.sqrt(aim / m), .78, .95)), s.move - .05)); s.from ||= s.move; s.before = m; s.roof = s.move; s.open = s.penalty; s.penalty = Math.min(s.penalty * 2, 7200); s.move = grid(to); forget(16);
        } else if (m < aim * 1.08 && s.move < s.top) {
          const next = Math.min(s.top, grid(s.move + .05)), cost = gpu > 0 ? gpu * (next / s.move) ** 2 : 0; if (++s.good > (cost ? 10 : 40) && next < s.roof - .01 && !(cost > aim * .88)) { s.move = next; forget(16); }
        } else s.good = 0;
      }
      return s.scale = s.move;
    },
  };
}
