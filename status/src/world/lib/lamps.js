// Which offices are lit: a seeded pattern that follows a working day. The same office always switches off at the same time, neighbours at different ones.
const DAY = [[0, .05], [5, .05], [6.5, .2], [7.5, .6], [8.5, .93], [16.5, .96], [18, .87], [19.4, .7], [20.5, .47], [22, .2], [23.5, .07], [24, .05]];
const frac = x => x - Math.floor(x), noise = (a, b) => frac(Math.sin(a * 127.1 + b * 311.7) * 43758.5453);
/** share of the offices with their lights on at `t` (local hours) */
export function litShare(t) { t = ((t % 24) + 24) % 24; for (let i = 1; i < DAY.length; i++) { const [a, u] = DAY[i - 1], [b, v] = DAY[i]; if (t <= b) return u + (v - u) * (t - a) / (b - a); } return DAY[0][1]; }
/** 0..1 per office, evenly spread along a floor and from floor to floor (R2 sequence) */
export const rank = (level, no) => frac(.36 + level * .7548776662 + no * .5698402910);
/** lamp dimmer 0..1. held: somebody is looking at this office; lights: 'auto' | 'on' | 'off' */
export function lampOf({ level = 0, no = 0, time = 19.35, lights = 'auto', held = false }) {
  if (lights === 'off') return 0; const n = noise(level + 3, no + 7), full = .84 + .16 * n; if (held || lights === 'on') return held ? 1 : full;
  const r = rank(level, no), s = litShare(time); if (r >= s) return 0; return noise(no, level * 2 + 1) < .08 ? .3 : full; // a few with only some of the lamps
}
