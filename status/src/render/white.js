// White balance: which light counts as white.
// Outside the camera is set the way photographers of buildings do it: by day to the light of sun and sky together, after sunset to a lower colour temperature, so that
// white profiles stay neutral under the red sky, the sky turns a clear blue and the lit windows keep their gold.
// Inside a room the eye adapts to what lights the room: most of the way towards the mix of its lamps and of the daylight that comes in, both weighted with their
// illuminance where the camera stands. The adaptation works on the linear picture in the cone space of CAT16 (one 3x3 matrix, uWhite in grade.js) and keeps the
// luminance of a white wall.
// The room data is the CPU side of the material lighting; its layout is described at the top of mat_light.js.
import * as THREE from 'three';
import { G } from './globals.js';
import { inPoly } from './mat_light.js';

const LUMA = [.2126, .7152, .0722], OW = 32; // texels per row of uOffData
/** linear Rec.709 -> CAT16 cones, every row scaled so that D65 white gives 1 1 1; and back */
const [CONE, BACK] = (() => {
  const X = new THREE.Matrix3().set(.4123908, .3575843, .1804808, .2126390, .7151687, .0721923, .0193308, .1191948, .9505322), C = new THREE.Matrix3().set(.401288, .650173, -.051461, -.250268, 1.204414, .045854, -.002079, .048952, .953127), m = C.multiply(X), e = m.elements;
  for (let r = 0; r < 3; r++) { const s = e[r] + e[r + 3] + e[r + 6]; for (let c = 0; c < 3; c++) e[r + c * 3] /= s; } return [m.elements.slice(), m.clone().invert().elements.slice()];
})();
/** column-major matrix that turns light of the colour `rgb` into white, `share` of the way (0 = nothing, 1 = completely); `blue` = the same for the cone that tells blue from yellow */
export function adaptation(rgb, share, out = new Float32Array(9), blue = share) {
  const Y = LUMA[0] * rgb[0] + LUMA[1] * rgb[1] + LUMA[2] * rgb[2], g = [0, 1, 2].map(r => { const w = (CONE[r] * rgb[0] + CONE[r + 3] * rgb[1] + CONE[r + 6] * rgb[2]) / Y, s = r === 2 ? blue : share; return Y > 0 && w > .02 ? s / w + 1 - s : 1; });
  for (let c = 0; c < 3; c++) for (let r = 0; r < 3; r++) out[r + c * 3] = BACK[r] * g[0] * CONE[c * 3] + BACK[r + 3] * g[1] * CONE[1 + c * 3] + BACK[r + 6] * g[2] * CONE[2 + c * 3]; return out;
}
/** linear Rec.709 colour of daylight of the temperature `T` (4000 to 7000 K), luminance 1; 6500 K is white */
export function daylight(T) { const x = -4.6070e9 / T ** 3 + 2.9678e6 / T ** 2 + 99.11 / T + .244063, y = -3 * x * x + 2.87 * x - .275, X = x / y, Z = (1 - x - y) / y; return [3.2409699 * X - 1.5373832 - .4986108 * Z, -.9692436 * X + 1.8759675 + .0415551 * Z, .0556301 * X - .2039770 + 1.0569715 * Z]; }
const smooth = (a, b, x) => { const t = Math.min(1, Math.max(0, (x - a) / (b - a))); return t * t * (3 - 2 * t); };
/** solid angle of a rectangle at the distance d, seen from the origin: s0..s1 sideways, v0..v1 upwards */
const corner = (s, v, d) => Math.atan(s * v / (d * Math.sqrt(d * d + s * s + v * v))), solidAngle = (s0, s1, v0, v1, d) => corner(s1, v1, d) - corner(s0, v1, d) - corner(s1, v0, d) + corner(s0, v0, d);
/** irradiance of a wall that looks towards the horizontal direction (x, z), sky and ground, without the sun */
function wall(x, z, k) { const S = G.uSkySH.value; return Math.max(0, S[0][k] + S[2][k] * z + S[3][k] * x + S[6][k] * (3 * z * z - 1) + S[7][k] * x * z + S[8][k] * x * x); }

export function createWhite(ctx) {
  const now = new Float32Array(9), goal = new Float32Array(9), plain = new Float32Array(9), sunny = [0, 0, 0], lamp = [0, 0, 0], mix = [0, 0, 0], axis = ['x', 'y', 'z']; let started = false, place = 0;
  /** what counts as white in the open, for a sun at the elevation `el`: by day the light on a wall that faces the sun, else the setting of the camera */
  function open(el, gain) {
    const D = self.day, t = smooth(D.from, D.full, el), s = G.uSunE.value, S = G.uSkySH.value, C = self.camera; let W, share = D.share * t;
    if (t > 0) W = axis.map(c => .8 * s[c] + Math.max(0, S[0][c] + S[1][c] - S[6][c] - S[8][c])); else { const k = Math.min(1, Math.max(0, (C.from - el) / (C.from - C.full))); W = daylight(1e6 / (1e6 / C.day + (1e6 / C.dusk - 1e6 / C.day) * k)); share = 1; }
    adaptation(W, share, plain); for (let i = 0; i < 9; i++) { const k = gain[i % 3]; plain[i] *= k + (1 - k) * t; }
  }
  /** the floor the camera stands on as half planes (x, z, distance): the convex hull of its outline, 0.6 m wider. What lies beyond is the view outside */
  const hull = Array.from({ length: 8 }, () => new THREE.Vector3(0, 0, 1e9)); let hullOf = null;
  function buildHull(P) {
    const turn = (a, b, c) => (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0]), p = [...P].sort((a, b) => a[0] - b[0] || a[1] - b[1]), chain = q => { const h = []; for (const a of q) { while (h.length > 1 && turn(h[h.length - 2], h[h.length - 1], a) <= 0) h.pop(); h.push(a); } h.pop(); return h; };
    const H = [...chain(p), ...chain(p.reverse())], E = H.map((a, i) => { const b = H[(i + 1) % H.length], L = Math.hypot(b[0] - a[0], b[1] - a[1]); return { L, a, x: (b[1] - a[1]) / L, y: (a[0] - b[0]) / L }; }).sort((a, b) => b.L - a.L); hullOf = P;
    hull.forEach((v, i) => { const e = E[i]; if (e) v.set(e.x, -e.y, e.x * e.a[0] + e.y * e.a[1] + .6); else v.set(0, 0, 1e9); });
  }
  /** row of the room the camera stands in, -1 outside */
  function rowAt(U, light, p) {
    const levels = ctx.levels.levels, x = p.x, y = -p.z; for (let l = 0; l < Math.min(11, levels.length); l++) {
      const y0 = U.uLevelY.value[l]; if (p.y < y0 - .1 || p.y > y0 + levels[l].h - .1 || !light.inside(l, x, y)) continue; self.level = l;
      const o = (ctx.offices || []).find(o => o.level === levels[l].id && o.index > 0 && o.poly?.length > 2 && inPoly(o.poly, x, y)); const a = U.uOffData.value.image.data, c = G.uOfficeCount.value + l; return o && a[o.index * OW * 4 + 1] >= 1 ? o.index : c; // a row without a height is not filled yet
    } return -1;
  }
  /** fills `sunny` and `lamp`: illuminance (kilolux, mean over all directions) at the camera */
  function measure(U, light, row, p) {
    const a = U.uOffData.value.image.data, o = row * OW * 4, l = self.level, h = p.y - U.uLevelY.value[l], office = row < G.uOfficeCount.value, T = U.uGlassT.value, open = U.uLevelOpen.value[l], A = G.uLampA.value, B = G.uLampB.value;
    const dim = l === 0 ? (office ? B.y : Math.max(A.y, B.y)) : office ? A.x * G.uOfficeTex.value.image.data[row * 4 + 1] / 255 : A.y, top = Math.max(a[o + 44], a[o + 45], a[o + 46], 1e-9);
    for (let c = 0; c < 3; c++) { sunny[c] = a[o + 40 + c] + open * .5 * (G.uSkyZen.value[axis[c]] + G.uSunE.value[axis[c]]); lamp[c] = dim * (a[o + 44 + c] + .35 * a[o + 47] * a[o + 44 + c] / top) * (office && l > 0 ? a[o + 48 + c] || 1 : 1); } // .35: ceiling light, horizontal -> all directions
    for (let i = 0; i < a[o]; i++) {
      const w = o + 4 + i * 4, q = o + 20 + i * 4, dx = a[w + 2] - a[w], dy = a[w + 3] - a[w + 1], L = Math.hypot(dx, dy); if (L < .05) continue; const ux = dx / L, uy = dy / L, px = p.x - a[w], py = -p.z - a[w + 1], d = px * -uy + py * ux; if (d < .05) continue; // glass lies to the right of a -> b
      const s = px * ux + py * uy, k = Math.max(0, solidAngle(-s, L - s, a[q] - h, a[q + 1] - h, d)) * a[q + 2] * a[o + 3] / (4 * Math.PI); for (let c = 0; c < 3; c++) sunny[c] += k * T[axis[c]] * wall(uy, ux, axis[c]);
    }
  }
  const self = {
    /** outside by day: how far the balance follows sun + sky, and the elevations of the sun between which that sets in */ day: { share: .75, from: 6, full: 22 },
    /** outside after sunset: colour temperature by day and in the blue hour, and the elevations of the sun between which it slides (sunset to 25 minutes later) */ camera: { day: 6500, dusk: 4900, from: 0, full: -6 },
    /** how far the balance follows the light of a room: [offices and shops, lobby and halls]. Where people work, between red and green nearly all the way, between blue and yellow less, so white walls stay a little warm in the evening but never turn salmon; lobby and halls keep more of the gold of their lamps and of the low sun, as in the pictures of the brochure */ share: [.88, .7], blue: [.72, .5], /** seconds for about two thirds of the way */ time: .35,
    /** 0 outside … 1 inside a room (moves smoothly) */ inside: 0, /** 0 office … 1 lobby or hall (moves smoothly) */ common: 0, level: -1, row: -1, /** daylight and lamp light at the camera, kilolux */ light: { day: sunny, lamp }, /** column-major, linear Rec.709 */ matrix: now, hull,
    /** does the point (world) belong to the view outside, seen from the floor the camera stands on */ beyond(x, z) { for (const v of hull) if (v.x * x + v.y * z > v.z) return true; return false; },
    /** el: elevation of the sun; gain: r g b trim of the look in the open; p: where the camera stands; snap: no gliding */
    update(el, gain, p, dt, snap) {
      const M = ctx.materials, U = M?.uniforms; self.row = U?.uOffData?.value && G.uOfficeTex.value && M.light?.inside ? rowAt(U, M.light, p) : -1; open(el, gain);
      if (self.row >= 0) { const O = M.light.outlines?.[self.level]; if (O && O !== hullOf) buildHull(O); measure(U, M.light, self.row, p); for (let c = 0; c < 3; c++) mix[c] = sunny[c] + lamp[c]; const E = LUMA[0] * mix[0] + LUMA[1] * mix[1] + LUMA[2] * mix[2], k = E / (E + 2e-5), c = self.row >= G.uOfficeCount.value ? 1 : 0, part = a => (a[0] + (a[1] - a[0]) * c) * k; place = c; adaptation(mix, part(self.share), goal, part(self.blue)); } else goal.set(plain); // in the dark nothing adapts
      const k = snap || !started ? 1 : 1 - Math.exp(-dt / self.time); started = true; for (let i = 0; i < 9; i++) now[i] += (goal[i] - now[i]) * k; self.common += (place - self.common) * (self.inside < .01 ? 1 : k); self.inside += ((self.row >= 0 ? 1 : 0) - self.inside) * k; return now;
    },
  };
  return self;
}
