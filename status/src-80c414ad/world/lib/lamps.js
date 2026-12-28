// Which offices are lit: a seeded pattern that follows a working day. The same office always switches off at the same time, neighbours at different ones.
const DAY = [[0, .05], [5, .05], [6.5, .2], [7.5, .6], [8.5, .93], [16.5, .96], [18, .8], [19.1, .65], [19.7, .61], [20.5, .47], [22, .2], [23.5, .07], [24, .05]];
/** how bright a lit office is: one tenant has all lamps on, the next one only a row of them. Clear steps, a stop and a half from the first to the last, are what makes the facade look inhabited in the evening */
const STEPS = [1, .9, .74, .6, .46, .36];
/** in a few rooms somebody works on by the light of a desk lamp and a screen: below .2 the ceiling lamps stay dark and only small lamps burn (emission in uber_light.glsl.js) */
const DESK = .15, DESKS = .09;
const frac = x => x - Math.floor(x), noise = (a, b) => frac(Math.sin(a * 127.1 + b * 311.7) * 43758.5453);
/** share of the offices with their lights on at `t` (local hours) */
export function litShare(t) { t = ((t % 24) + 24) % 24; for (let i = 1; i < DAY.length; i++) { const [a, u] = DAY[i - 1], [b, v] = DAY[i]; if (t <= b) return u + (v - u) * (t - a) / (b - a); } return DAY[0][1]; }
/** 0..1 per office, evenly spread along a floor and from floor to floor (R2 sequence) */
export const rank = (level, no) => frac(.36 + level * .7548776662 + no * .5698402910);
/** At blue hour the lamps of rooms that nobody has opened burn up to two and a half times as bright: from the street one sees the ceilings, which get only what the floor throws back, and pictures of buildings at this hour are
 *  blended from several exposures. The channel `office` rises by this factor (lampChannels in sky.js); a room somebody looks at takes it back, so inside nothing changes. The hours belong to a sunset at about 19:12 and move with
 *  that of the place and the day (setSunset) */
let later = 0; export const setSunset = h => { later = Math.abs(h - 19.2) > .25 ? h - 19.2 : 0; };
export const glow = t => { t = (((t - later) % 24) + 24) % 24; const s = (a, b) => { const x = Math.min(1, Math.max(0, (t - a) / (b - a))); return x * x * (3 - 2 * x); }; return 1 + 1.5 * s(18.8, 19.4) * (1 - s(19.6, 20.6)); };
/** does this office have a wall along one of these lines [[x, y], [x, y]] (building.json, light.late)? These rooms are the middle of the first picture: their lamps burn longer */
export const onLine = (poly, lines) => !!lines?.length && !!poly?.some((a, i) => { const b = poly[(i + 1) % poly.length]; return lines.some(([p, q]) => {
  const l = Math.hypot(q[0] - p[0], q[1] - p[1]) || 1, u = (q[0] - p[0]) / l, v = (q[1] - p[1]) / l, at = c => [(c[0] - p[0]) * u + (c[1] - p[1]) * v, (c[1] - p[1]) * u - (c[0] - p[0]) * v], [s, d] = at(a), [t, e] = at(b); return Math.abs(d - e) < .02 && Math.abs(d) < .35 && Math.min(Math.max(s, t), l) - Math.max(Math.min(s, t), 0) > 1; }); });
/** lamp dimmer 0..1. held: somebody is looking at this office; late: see onLine; lights: 'auto' | 'on' | 'off' */
export function lampOf({ level = 0, no = 0, time = 19.35, lights = 'auto', held = false, late = false }) {
  if (lights === 'off') return 0; const n = noise(level + 3, no + 7); if (held) return 1 / glow(time); if (lights === 'on') return .84 + .16 * n;
  const r = rank(level, no) * (late ? .45 : 1), s = litShare(time); if (r >= s) return 0; if (late) return Math.max(STEPS[2], STEPS[Math.floor(n * STEPS.length)]);
  return s < .9 && noise(no, level * 2 + 1) < DESKS ? DESK : STEPS[Math.floor(n * STEPS.length)];
}
