// Apparent sun for the time control: 21 April in Nesher, UTC+3 (declination and equation of time are constant over the day).
const D = Math.PI / 180, LAT = 32.7682, LON = 35.0507, DEC = 11.86, EOT = 1.2;
export const SUNRISE = 6 + 11 / 60, SUNSET = 19 + 13 / 60, T0 = 5.5, T1 = 22;
export function sunAt(hours) {
  const ha = ((hours * 60 + EOT + 4 * LON - 180) / 4 - 180) * D, el = Math.asin(Math.sin(LAT * D) * Math.sin(DEC * D) + Math.cos(LAT * D) * Math.cos(DEC * D) * Math.cos(ha));
  return { el: el / D, az: (Math.atan2(Math.sin(ha), Math.cos(ha) * Math.sin(LAT * D) - Math.tan(DEC * D) * Math.cos(LAT * D)) / D + 180) % 360 };
}
export function phase(hours) { const { el } = sunAt(hours), am = hours < 12.6; if (el < -8) return 'night'; if (el < -.8) return am ? 'dawn' : 'blue'; if (!am && el < 10) return 'golden'; return hours < 11 ? 'morning' : hours < 14.5 ? 'noon' : 'afternoon'; }
export const PRESETS = [['morning', 8], ['noon', 12.65], ['golden', 18.6], ['blue', 19.4], ['night', 21]];
/** colour of the daylight, for the arc */
export function lightAt(hours) {
  const { el } = sunAt(hours), am = hours < 12.6, S = am ? [[-20, '#4a5f86'], [-8, '#6a78a8'], [-2, '#c48f8f'], [3, '#e8b878'], [14, '#efe0c0'], [70, '#f4f1ea']] : [[-20, '#4a5f86'], [-8, '#5f78b4'], [-3, '#8f86b8'], [1, '#e39a6a'], [8, '#e9b96c'], [18, '#efe0c0'], [70, '#f4f1ea']];
  let i = 0; while (i < S.length - 2 && el > S[i + 1][0]) i++; const k = Math.min(1, Math.max(0, (el - S[i][0]) / (S[i + 1][0] - S[i][0]))), a = parseInt(S[i][1].slice(1), 16), b = parseInt(S[i + 1][1].slice(1), 16), m = n => Math.round(((a >> n) & 255) * (1 - k) + ((b >> n) & 255) * k); return `rgb(${m(16)} ${m(8)} ${m(0)})`;
}
