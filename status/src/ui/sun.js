// Apparent sun for the time control: 21 April in Nesher, UTC+3. The sky module answers when it is there, so that the arc, the labels and the light in the
// picture agree; without it a short formula does (within 0.4 degrees). Astronomical times: the ridge of the Carmel hides the sun a little earlier.
const D = Math.PI / 180, LAT = 32.7682, LON = 35.0507, DEC = 11.86, EOT = 1.2;
let sky = null;
export const T0 = 5.5, T1 = 22, SUN = { rise: 6 + 3 / 60, set: 19 + 14 / 60, top: 69.2 };
export const PRESETS = [['morning', 7.75], ['noon', 12.65], ['golden', 18.33], ['blue', 19.5], ['night', 21]];
/** takes sunrise, sunset, path and preset hours from ctx.sky */
export function useSky(s) {
  if (typeof s?.sunAt === 'function' && Number.isFinite(s.sunAt(12)?.elevation)) sky = s; const [rise, set, noon] = s?.crossings?.(-.833) || []; if (rise > 4 && set > rise && set < 21) Object.assign(SUN, { rise, set }); if (sky && Number.isFinite(noon)) SUN.top = sky.sunAt(noon).elevation;
  for (const p of PRESETS) { const h = Array.isArray(s?.presets) && s.presets.find(q => q.id === p[0])?.hours; if (h >= T0 && h <= T1) p[1] = h; }
}
export function sunAt(hours) {
  if (sky) { const q = sky.sunAt(hours); return { el: q.elevation, az: q.azimuth }; }
  const ha = ((hours * 60 + EOT + 4 * LON - 180) / 4 - 180) * D, el = Math.asin(Math.sin(LAT * D) * Math.sin(DEC * D) + Math.cos(LAT * D) * Math.cos(DEC * D) * Math.cos(ha));
  return { el: el / D, az: (Math.atan2(Math.sin(ha), Math.cos(ha) * Math.sin(LAT * D) - Math.tan(DEC * D) * Math.cos(LAT * D)) / D + 180) % 360 };
}
const GOLD = PRESETS.find(p => p[0] === 'golden');
/** name of the part of the day; the golden hour begins with its preset at the latest, so that the button always leads to its own name */
export function phase(hours) { const { el } = sunAt(hours), am = hours < 12.6; if (el < -8) return 'night'; if (el < -.8) return am ? 'dawn' : 'blue'; if (!am && (el < 10 || hours > GOLD[1] - .01)) return 'golden'; return hours < 11 ? 'morning' : hours < 14.5 ? 'noon' : 'afternoon'; }
/** colour of the daylight, for the arc */
export function lightAt(hours) {
  const { el } = sunAt(hours), am = hours < 12.6, S = am ? [[-20, '#4a5f86'], [-8, '#6a78a8'], [-2, '#c48f8f'], [3, '#e8b878'], [14, '#efe0c0'], [70, '#f4f1ea']] : [[-20, '#4a5f86'], [-8, '#5f78b4'], [-3, '#8f86b8'], [1, '#e39a6a'], [8, '#e9b96c'], [18, '#efe0c0'], [70, '#f4f1ea']];
  let i = 0; while (i < S.length - 2 && el > S[i + 1][0]) i++; const k = Math.min(1, Math.max(0, (el - S[i][0]) / (S[i + 1][0] - S[i][0]))), a = parseInt(S[i][1].slice(1), 16), b = parseInt(S[i + 1][1].slice(1), 16), m = n => Math.round(((a >> n) & 255) * (1 - k) + ((b >> n) & 255) * k); return `rgb(${m(16)} ${m(8)} ${m(0)})`;
}
