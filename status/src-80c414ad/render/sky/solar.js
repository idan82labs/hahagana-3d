// Sun, moon, bright planets and sidereal time for the site (place(): that of the house on show). Plain JS (browser + node), no three.js.
// Sun: NOAA solar calculator (Meeus based, +-0.01 deg). Moon / planets: low-precision orbital elements (+-0.05..0.2 deg), topocentric.
// Horizontal coordinates: azimuth = compass bearing (deg, clockwise from north), elevation in deg.
export const SITE = { lat: 32.7682, lon: 35.0507, tz: 3, date: [2026, 4, 21], bearingX: 152.3 }; // local time = UTC+3 (IDT)
/** the place and the day for which the table of the day was measured (day-table.js), and what a page without data shows */ export const ORIGIN = Object.freeze({ ...SITE });
/** place, day and bearing of a house (core/house.js); before anything of the sky is made */
export const place = ({ place: p, bearing }) => Object.assign(SITE, { lat: p.lat, lon: p.lon, tz: p.offset, date: [p.year, ...p.date], bearingX: bearing });
const D = Math.PI / 180, sin = x => Math.sin(x * D), cos = x => Math.cos(x * D), tan = x => Math.tan(x * D), mod = (a, n) => ((a % n) + n) % n;

/** Julian day of a local clock time (hours, may exceed 24) on the fixed date */
export function julian(hours, s = SITE) {
  let [y, m, d] = s.date; if (m <= 2) { y--; m += 12; } const A = Math.floor(y / 100), B = 2 - A + Math.floor(A / 4);
  return Math.floor(365.25 * (y + 4716)) + Math.floor(30.6001 * (m + 1)) + d + B - 1524.5 + (hours - s.tz) / 24;
}
/** atmospheric refraction (deg) to add to a geometric elevation */
export function refraction(el) {
  if (el > 85) return 0; const t = tan(el);
  if (el > 5) return (58.1 / t - .07 / t ** 3 + .000086 / t ** 5) / 3600;
  if (el > -.575) return (1735 + el * (-518.2 + el * (103.4 + el * (-12.79 + el * .711)))) / 3600;
  return -20.772 / t / 3600;
}
/** equatorial (deg) -> horizontal; ha = local hour angle */
function horizontal(ha, dec, lat) {
  const el = Math.asin(sin(lat) * sin(dec) + cos(lat) * cos(dec) * cos(ha)) / D;
  const az = mod(Math.atan2(sin(ha), cos(ha) * sin(lat) - tan(dec) * cos(lat)) / D + 180, 360);
  return { el, az };
}
/** Greenwich mean sidereal time in degrees */
export const gmst = jd => { const T = (jd - 2451545) / 36525; return mod(280.46061837 + 360.98564736629 * (jd - 2451545) + T * T * (.000387933 - T / 38710000), 360); };
export const lst = (hours, s = SITE) => mod(gmst(julian(hours, s)) + s.lon, 360);

export function sun(hours, s = SITE) {
  const T = (julian(hours, s) - 2451545) / 36525, L0 = mod(280.46646 + T * (36000.76983 + T * .0003032), 360), M = 357.52911 + T * (35999.05029 - .0001537 * T);
  const e = .016708634 - T * (.000042037 + .0000001267 * T), C = sin(M) * (1.914602 - T * (.004817 + .000014 * T)) + sin(2 * M) * (.019993 - .000101 * T) + sin(3 * M) * .000289;
  const om = 125.04 - 1934.136 * T, lam = L0 + C - .00569 - .00478 * sin(om), R = 1.000001018 * (1 - e * e) / (1 + e * cos(M + C));
  const eps = 23 + (26 + (21.448 - T * (46.815 + T * (.00059 - T * .001813))) / 60) / 60 + .00256 * cos(om), dec = Math.asin(sin(eps) * sin(lam)) / D;
  const y = tan(eps / 2) ** 2, eot = 4 / D * (y * sin(2 * L0) - 2 * e * sin(M) + 4 * e * y * sin(M) * cos(2 * L0) - .5 * y * y * sin(4 * L0) - 1.25 * e * e * sin(2 * M));
  const ha = mod(hours * 60 + eot + 4 * s.lon - 60 * s.tz, 1440) / 4 - 180, h = horizontal(ha, dec, s.lat);
  return { az: h.az, geo: h.el, el: h.el + refraction(h.el), dec, ha, R, eot, lam, ra: mod(Math.atan2(cos(eps) * sin(lam), cos(lam)) / D, 360), eps };
}
/** local time (hours) at which the apparent upper limb touches the horizon: [sunrise, sunset]; `el` = other geometric elevations (e.g. -6 civil) */
export function crossings(el = -.833, s = SITE) {
  const find = (a, b) => { const f = t => sun(t, s).geo - el; let fa = f(a); for (let i = 0; i < 48; i++) { const m = (a + b) / 2, fm = f(m); if ((fm > 0) === (fa > 0)) { a = m; fa = fm; } else b = m; } return (a + b) / 2; };
  const noon = 12 - s.lon / 15 + s.tz - sun(12, s).eot / 60; return [find(noon - 11.9, noon), find(noon, noon + 11.9), noon];
}
/** moon: topocentric direction, illuminated fraction, bearing of the bright limb */
export function moon(hours, s = SITE) {
  const d = julian(hours, s) - 2451543.5, N = mod(125.1228 - .0529538083 * d, 360), i = 5.1454, w = mod(318.0634 + .1643573223 * d, 360), a = 60.2666, e = .0549, M = mod(115.3654 + 13.0649929509 * d, 360);
  const Ms = mod(356.047 + .9856002585 * d, 360), ws = 282.9404 + 4.70935e-5 * d, Ls = mod(ws + Ms, 360), L = mod(N + w + M, 360), Dm = L - Ls, F = L - N;
  let E = M + e / D * sin(M) * (1 + e * cos(M)); for (let k = 0; k < 4; k++) E -= (E - e / D * sin(E) - M) / (1 - e * cos(E));
  const xv = a * (cos(E) - e), yv = a * Math.sqrt(1 - e * e) * sin(E), v = Math.atan2(yv, xv) / D; let r = Math.hypot(xv, yv);
  const xh = r * (cos(N) * cos(v + w) - sin(N) * sin(v + w) * cos(i)), yh = r * (sin(N) * cos(v + w) + cos(N) * sin(v + w) * cos(i)), zh = r * sin(v + w) * sin(i);
  let lon = Math.atan2(yh, xh) / D, lat = Math.atan2(zh, Math.hypot(xh, yh)) / D;
  lon += -1.274 * sin(M - 2 * Dm) + .658 * sin(2 * Dm) - .186 * sin(Ms) - .059 * sin(2 * M - 2 * Dm) - .057 * sin(M - 2 * Dm + Ms) + .053 * sin(M + 2 * Dm) + .046 * sin(2 * Dm - Ms) + .041 * sin(M - Ms) - .035 * sin(Dm) - .031 * sin(M + Ms) - .015 * sin(2 * F - 2 * Dm) + .011 * sin(M - 4 * Dm);
  lat += -.173 * sin(F - 2 * Dm) - .055 * sin(M - F - 2 * Dm) - .046 * sin(M + F - 2 * Dm) + .033 * sin(F + 2 * Dm) + .017 * sin(2 * M + F);
  r += -.58 * cos(M - 2 * Dm) - .46 * cos(2 * Dm); const S = sun(hours, s), h = ecl2hor(lon, lat, S.eps, lst(hours, s), s.lat);
  const par = Math.asin(1 / r) / D, el = h.el - par * cos(h.el), elong = Math.acos(cos(lon - S.lam) * cos(lat)) / D, phase = (1 - cos(elong)) / 2;
  return { az: h.az, geo: el, el: el + refraction(el), elong, phase, r };
}
function ecl2hor(lon, lat, eps, lstDeg, phi) {
  const x = cos(lon) * cos(lat), y0 = sin(lon) * cos(lat), z0 = sin(lat), y = y0 * cos(eps) - z0 * sin(eps), z = y0 * sin(eps) + z0 * cos(eps);
  return horizontal(lstDeg - Math.atan2(y, x) / D, Math.asin(z) / D, phi);
}
// Keplerian elements J2000 + rates per century (JPL approximate positions, 1800-2050): a, e, I, L, long. perihelion, long. node
const EL = { earth: [1.00000261, .01671123, -.00001531, 100.46457166, 102.93768193, 0, .00000562, -.00004392, -.01294668, 35999.37244981, .32327364, 0], venus: [.72333566, .00677672, 3.39467605, 181.9790995, 131.60246718, 76.67984255, .0000039, -.00004107, -.0007889, 58517.81538729, .00268329, -.27769418], jupiter: [5.202887, .04838624, 1.30439695, 34.39644051, 14.72847983, 100.47390909, -.00011607, -.00013253, -.00183714, 3034.74612775, .21252668, .20469106] };
function helio(p, T) {
  const q = EL[p], [a, e, I, L, wb, O] = [0, 1, 2, 3, 4, 5].map(i => q[i] + q[i + 6] * T), M = mod(L - wb + 180, 360) - 180, w = wb - O; let E = M + e / D * sin(M); for (let k = 0; k < 6; k++) E += (M - (E - e / D * sin(E))) / (1 - e * cos(E));
  const x = a * (cos(E) - e), y = a * Math.sqrt(1 - e * e) * sin(E);
  return [(cos(w) * cos(O) - sin(w) * sin(O) * cos(I)) * x + (-sin(w) * cos(O) - cos(w) * sin(O) * cos(I)) * y, (cos(w) * sin(O) + sin(w) * cos(O) * cos(I)) * x + (-sin(w) * sin(O) + cos(w) * cos(O) * cos(I)) * y, sin(w) * sin(I) * x + cos(w) * sin(I) * y];
}
/** bright planets of the evening: [{name, az, el, mag}] */
export function planets(hours, s = SITE) {
  const T = (julian(hours, s) - 2451545) / 36525, e = helio('earth', T), S = sun(hours, s), th = lst(hours, s);
  return [['venus', -3.9], ['jupiter', -2.0]].map(([name, mag]) => { const p = helio(name, T), x = p[0] - e[0], y = p[1] - e[1], z = p[2] - e[2], h = ecl2hor(Math.atan2(y, x) / D + 1.397 * T, Math.atan2(z, Math.hypot(x, y)) / D, S.eps, th, s.lat); return { name, mag, az: h.az, el: h.el + refraction(h.el) }; });
}
/** J2000 star (ra in hours, dec in deg) -> horizontal */
export function star(raH, dec, lstDeg, lat = SITE.lat) { return horizontal(lstDeg - raH * 15, dec, lat); }
/** compass bearing + elevation -> three.js world unit vector [x, y, z] (building x axis has bearing SITE.bearingX) */
export function dirWorld(az, el, s = SITE) { const a = (s.bearingX - az) * D, c = cos(el); return [Math.cos(a) * c, sin(el), -Math.sin(a) * c]; }
