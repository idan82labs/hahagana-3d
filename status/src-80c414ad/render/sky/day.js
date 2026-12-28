// The light of the sky through the day without a question to the graphics card. env.js measures it in the sky cube; phones cannot wait for that while somebody drags the hour, so there it comes from a table of the same measurements (bake-day.mjs), shifted by
// what the last real one had more or less than the table: other clouds overhead, another far view. At rest the light is measured as everywhere (sky.js).
// The table that comes with the code tells of one place on one day. A house elsewhere may bring its own (data/day.json); without it the hour of that day counts at which the sun stood as high, and its light is turned to where the sun stands here.
import * as FIRST from './day-table.js'; import { ORIGIN, SITE, crossings, sun } from './solar.js';
const W = ['clear', 'clouds', 'wet'];
/** HOURS, SCALE, ROW, DAY: see bake-day.mjs → integrals of env.js (raw, 64 numbers) at a local time, the horizontal light (56 to 58) without its colour. Between two hours of the table: brightness along its logarithm, colours and directions straight; by night the first or last row */
function table({ HOURS, SCALE, ROW, DAY }) {
  const b = atob(DAY), T = new Float32Array(b.length / 2), N = HOURS.length; for (let i = 0; i < T.length; i++) T[i] = ((b.charCodeAt(2 * i) | b.charCodeAt(2 * i + 1) << 8) << 16 >> 16) * SCALE[i % ROW ? 1 : 0];
  return (t, weather, out = new Float32Array(64)) => {
    let i = 0, j = N - 1; while (j - i > 1) { const m = i + j >> 1; if (HOURS[m] <= t) i = m; else j = m; }
    const x = Math.min(1, Math.max(0, (t - HOURS[i]) / (HOURS[j] - HOURS[i]))), p = (Math.max(0, W.indexOf(weather)) * N + i) * ROW, q = p + ROW, E = 2 ** (T[p] + (T[q] - T[p]) * x);
    for (let k = 0; k < 14; k++) for (let c = 0; c < 3; c++) { const o = 1 + k * 3 + c; out[k * 4 + c] = E * (T[p + o] + (T[q + o] - T[p + o]) * x); out[k * 4 + 3] = 1; } out[60] = T[p + ROW - 1] + (T[q + ROW - 1] - T[p + ROW - 1]) * x; out[56] = out[57] = out[58] = E; return out;
  };
}
/** the integrals `v` as they are when everything is turned by the angle `a` about the upright axis (counter-clockwise on the plan) */
export function turned(v, a, out = new Float32Array(64)) {
  const C = Math.cos(a), S = Math.sin(a), at = ((-a / (Math.PI / 2)) % 4 + 4) % 4, n = Math.floor(at), x = at - n; out.set(v);
  for (let c = 0; c < 3; c++) { const s = k => v[k * 4 + c], put = (k, w) => { out[k * 4 + c] = w; }, xx = s(8) - s(6), yy = -s(8) - s(6), zz = 2 * s(6), xz = s(7) / 2; // 1-3: a direction, 4-8: a form of two directions (xy, yz, 3zz - 1, xz, xx - yy)
    put(3, C * s(3) + S * s(2)); put(2, C * s(2) - S * s(3)); put(4, C * s(4) + S * s(5)); put(5, C * s(5) - S * s(4)); const X = C * C * xx + 2 * C * S * xz + S * S * zz, Z = S * S * xx - 2 * C * S * xz + C * C * zz; put(6, Z / 2); put(8, (X - yy) / 2); put(7, 2 * (C * S * (zz - xx) + (C * C - S * S) * xz));
    for (let k = 0; k < 4; k++) put(9 + k, s(9 + (n + k) % 4) * (1 - x) + s(9 + (n + k + 1) % 4) * x); } // the lobes low above the horizon: +x, +y, -x, -y of the plan
  return out;
}
/** the table of the one day for a sun that takes another way */
function elsewhere(light) {
  const noon = crossings(0, ORIGIN)[2], here = crossings(0)[2], v = new Float32Array(64);
  return (t, weather, out) => { const s = sun(t), late = ((t - here) % 24 + 36) % 24 > 12; let a = late ? noon : noon - 12, b = a + 12; for (let i = 0; i < 24; i++) { const m = (a + b) / 2; if (sun(m, ORIGIN).geo > s.geo === late) a = m; else b = m; }
    const h = (a + b) / 2; light(h, weather, v); return turned(v, ((SITE.bearingX - s.az) - (ORIGIN.bearingX - sun(h, ORIGIN).az)) * Math.PI / 180, out); };
}
/** for the house on show: { dayLight(t, weather, out), bright }. own: its data/day.json, null without one */
export function dayOf(own) { let f = null; if (own?.hours?.length > 1) try { f = table({ HOURS: own.hours, SCALE: own.scale, ROW: own.row, DAY: own.data }); } catch (e) { console.warn('data/day.json', e?.message || e); } const first = table(FIRST), same = JSON.stringify(SITE) === JSON.stringify(ORIGIN); return { dayLight: f || (same ? first : elsewhere(first)), bright }; }
/** its measure: horizontal light of the sky (luminance, kilolux) */ export const bright = l => .2126 * l[56] + .7152 * l[57] + .0722 * l[58];
