// The light of the sky through the day without a question to the graphics card. env.js measures it in the sky cube; phones cannot wait for that while somebody drags the hour, so there it comes from a table of the same measurements (bake-day.mjs), shifted by
// what the last real one had more or less than the table: other clouds overhead, another far view. At rest the light is measured as everywhere (sky.js).
import { HOURS, SCALE, ROW, DAY } from './day-table.js';
const b = atob(DAY), T = new Float32Array(b.length / 2), W = ['clear', 'clouds', 'wet'], N = HOURS.length; for (let i = 0; i < T.length; i++) T[i] = ((b.charCodeAt(2 * i) | b.charCodeAt(2 * i + 1) << 8) << 16 >> 16) * SCALE[i % ROW ? 1 : 0];

/** integrals of env.js (raw, 64 numbers) at a local time, the horizontal light (56 to 58) without its colour. Between two hours of the table: brightness along its logarithm, colours and directions straight; by night the first or last row */
export function dayLight(t, weather, out = new Float32Array(64)) {
  let i = 0, j = N - 1; while (j - i > 1) { const m = i + j >> 1; if (HOURS[m] <= t) i = m; else j = m; }
  const x = Math.min(1, Math.max(0, (t - HOURS[i]) / (HOURS[j] - HOURS[i]))), p = (Math.max(0, W.indexOf(weather)) * N + i) * ROW, q = p + ROW, E = 2 ** (T[p] + (T[q] - T[p]) * x);
  for (let k = 0; k < 14; k++) for (let c = 0; c < 3; c++) { const o = 1 + k * 3 + c; out[k * 4 + c] = E * (T[p + o] + (T[q + o] - T[p + o]) * x); out[k * 4 + 3] = 1; } out[60] = T[p + ROW - 1] + (T[q + ROW - 1] - T[p + ROW - 1]) * x; out[56] = out[57] = out[58] = E; return out;
}
/** its measure: horizontal light of the sky (luminance, kilolux) */ export const bright = l => .2126 * l[56] + .7152 * l[57] + .0722 * l[58];
