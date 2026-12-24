// What the floors do, without any rendering: explode offsets, what is visible in the cutaway, which shell a floor uses. Tested by ../test/logic.mjs.
export const GAP = 5; // metres between two floors when fully exploded (navigation uses the same value)
const ease = t => t * t * (3 - 2 * t), sat = t => Math.min(1, Math.max(0, t));

/** lift of every floor in metres for explode = 0..1. The gaps open from the top, never close below zero, so floors cannot run into each other. */
export function offsets(n, explode, { gap = GAP, stagger = .6, out = new Float64Array(n) } = {}) {
  const e = sat(explode); let y = 0; out[0] = 0;
  for (let i = 1; i < n; i++) { y += gap * ease(sat(e * (1 + stagger) - stagger * (n - 1 - i) / Math.max(1, n - 2))); out[i] = y; }
  return out;
}
/** per floor: visible, open = seen from above without its ceiling. `cutaway` = id of the last visible floor or null */
export function floorState(ids, { cutaway = null, explode = 0, limit } = {}, out = []) {
  const c = cutaway ? ids.indexOf(cutaway) : -1, apart = explode > .5, last = ids.length - 1, shown = limit ?? (c < 0 ? last : c);
  ids.forEach((id, i) => { const s = out[i] ??= {}; s.visible = i <= shown; s.open = i < last && ((i === c && shown <= c) || apart); });
  return out;
}
/** next value of `limit` on its way to `goal`: storeys go one after the other from the top (and come back from below), about .4 s for the whole building */
export const peel = (limit, goal, dt) => { const d = goal - limit, s = dt * (9 + 3.5 * Math.abs(d)); return Math.abs(d) <= s ? goal : limit + Math.sign(d) * s; };
/** plans to try for a floor, best first: its own, then the nearest one (lower floors first) of the same family: 2..6 stand in for each other, never for ground, first floor or roof */
export function standIns(plan, plans = ['L02', 'L03', 'L04', 'L05', 'L06']) {
  if (!plans.includes(plan)) return [plan]; const i = plans.indexOf(plan); return [...plans].sort((a, b) => Math.abs(plans.indexOf(a) - i) - Math.abs(plans.indexOf(b) - i) || plans.indexOf(a) - plans.indexOf(b));
}
/** what has to be added to the office indices of plan `from` to get those of floor `to` (floors 6-10 share one shell) */
export function officeShift(offices, from, to) {
  if (from === to || !offices?.length) return 0; const at = l => offices.filter(o => o.level === l), a = at(from), b = at(to); if (!a.length || !b.length) return 0;
  const no = o => String(o.no ?? o.id.split('-').pop()).replace(/^0+(?=.)/, ''); for (const o of a) { const q = b.find(p => no(p) === no(o)); if (q) return q.index - o.index; } return Math.min(...b.map(o => o.index)) - Math.min(...a.map(o => o.index));
}
export const inPoly = (p, x, y) => { let c = false; for (let i = 0, j = p.length - 1; i < p.length; j = i++) { const a = p[i], b = p[j]; if ((a[1] > y) !== (b[1] > y) && x < (b[0] - a[0]) * (y - a[1]) / (b[1] - a[1]) + a[0]) c = !c; } return c; };
/** distance of a point to the nearest of the segments [[ax,ay],[bx,by]] */
export function toSegments(segs, x, y) { let m = Infinity; for (const [a, b] of segs) { const dx = b[0] - a[0], dy = b[1] - a[1], l = dx * dx + dy * dy || 1e-9, t = sat(((x - a[0]) * dx + (y - a[1]) * dy) / l); m = Math.min(m, Math.hypot(x - a[0] - t * dx, y - a[1] - t * dy)); } return m; }
/** metres behind the glass that cannot be seen from the street (furniture deeper inside is only drawn on floors nearby) */
export const deepLimit = tier => ({ low: 6, medium: 7.5 })[tier] || 9;
