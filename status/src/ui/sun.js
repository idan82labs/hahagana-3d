// Apparent sun for the time control, for the place and the date of the building (house.place). The sky module answers when it is there, so that the arc, the labels and the light in the
// picture agree; without it a short formula does (within 0.4 degrees). Astronomical times: a ridge at the horizon hides the sun a little earlier.
const D = Math.PI / 180, sin = a => Math.sin(a * D), cos = a => Math.cos(a * D);
/** latitude, longitude, hours to UTC, declination of the sun, equation of time in minutes, solar noon */ let sky = null, LAT = 0, LON = 0, ZONE = 0, DEC = 0, EOT = 0, NOON = 12;
export let /** first and last hour of the slider */ T0 = 5.5, T1 = 22; export const SUN = { rise: 6, set: 18, top: 90 }, PRESETS = [['morning', 7.75], ['noon', 12], ['golden', 17.1], ['blue', 18.3], ['night', 21]];
/** the day at a place: { lat, lon, offset, date: [month, day] } */
function dayAt({ lat, lon, offset, date: [m, d] }) {
  const n = Math.round((Date.UTC(2026, m - 1, d) - Date.UTC(2026, 0, 0)) / 864e5), b = 360 / 365 * (n - 81), round = (v, k) => Math.round(v * k) / k; [LAT, LON, ZONE] = [lat, lon, offset];
  DEC = -Math.asin(.39779 * cos(.98565 * (n + 10) + 1.914 * sin(.98565 * (n - 2)))) / D; EOT = 9.87 * sin(2 * b) - 7.53 * cos(b) - 1.5 * sin(b);
  const noon = 12 + ZONE - (EOT + 4 * LON) / 60, half = Math.acos(Math.min(1, Math.max(-1, (sin(-.833) - sin(LAT) * sin(DEC)) / (cos(LAT) * cos(DEC))))) / D / 15; Object.assign(SUN, { rise: Math.max(0, noon - half), set: Math.min(23.9, noon + half), top: 90 - Math.abs(LAT - DEC) }); NOON = round(noon, 20);
  const night = Math.min(23.5, Math.max(21, SUN.set + 1.6)); [[0, round(SUN.rise + 1.7, 4)], [1, NOON], [2, round(SUN.set - .9, 100)], [3, round(SUN.set + .267, 100)], [4, night]].forEach(([i, h]) => { PRESETS[i][1] = h; }); T0 = Math.max(0, Math.min(5.5, round(SUN.rise - .5, 4))); T1 = Math.min(23.9, Math.max(22, night + .4));
}
/** takes sunrise, sunset, path and preset hours from ctx.sky; its hours are those of one day in spring: where the sun keeps other ones, those reckoned here stay */
export function useSky(s, house) {
  dayAt(house.place); if (typeof s?.sunAt === 'function' && Number.isFinite(s.sunAt(12)?.elevation)) sky = s; const [rise, set, noon] = s?.crossings?.(-.833) || []; if (rise > 0 && set > rise && set < 24) Object.assign(SUN, { rise, set }); if (sky && Number.isFinite(noon)) SUN.top = sky.sunAt(noon).elevation;
  for (const p of PRESETS) { const h = Array.isArray(s?.presets) && s.presets.find(q => q.id === p[0])?.hours; if (h >= T0 && h <= T1 && Math.abs(h - p[1]) < .5) p[1] = h; }
}
export function sunAt(hours) {
  if (sky) { const q = sky.sunAt(hours); return { el: q.elevation, az: q.azimuth }; }
  const ha = ((hours * 60 + EOT + 4 * LON - 60 * ZONE) / 4 - 180) * D, el = Math.asin(Math.sin(LAT * D) * Math.sin(DEC * D) + Math.cos(LAT * D) * Math.cos(DEC * D) * Math.cos(ha));
  return { el: el / D, az: (Math.atan2(Math.sin(ha), Math.cos(ha) * Math.sin(LAT * D) - Math.tan(DEC * D) * Math.cos(LAT * D)) / D + 180) % 360 };
}
const GOLD = PRESETS.find(p => p[0] === 'golden');
/** name of the part of the day; the golden hour begins with its preset at the latest, so that the button always leads to its own name */
export function phase(hours) { const { el } = sunAt(hours), am = hours < NOON - .05; if (el < -8) return 'night'; if (el < -.8) return am ? 'dawn' : 'blue'; if (!am && (el < 10 || hours > GOLD[1] - .01)) return 'golden'; return hours < NOON - 1.65 ? 'morning' : hours < NOON + 1.85 ? 'noon' : 'afternoon'; }
/** colour of the daylight, for the arc */
export function lightAt(hours) {
  const { el } = sunAt(hours), am = hours < NOON - .05, S = am ? [[-20, '#4a5f86'], [-8, '#6a78a8'], [-2, '#c48f8f'], [3, '#e8b878'], [14, '#efe0c0'], [70, '#f4f1ea']] : [[-20, '#4a5f86'], [-8, '#5f78b4'], [-3, '#8f86b8'], [1, '#e39a6a'], [8, '#e9b96c'], [18, '#efe0c0'], [70, '#f4f1ea']];
  let i = 0; while (i < S.length - 2 && el > S[i + 1][0]) i++; const k = Math.min(1, Math.max(0, (el - S[i][0]) / (S[i + 1][0] - S[i][0]))), a = parseInt(S[i][1].slice(1), 16), b = parseInt(S[i + 1][1].slice(1), 16), m = n => Math.round(((a >> n) & 255) * (1 - k) + ((b >> n) & 255) * k); return `rgb(${m(16)} ${m(8)} ${m(0)})`;
}
