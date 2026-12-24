// White balance: which light counts as white.
// Outside the picture is balanced for daylight, so that the lit windows stay golden in the evening. Inside a room the eye adapts to what lights the room: most of
// the way towards the mix of its lamps and of the daylight that comes in, both weighted with their illuminance where the camera stands. The adaptation works on
// the linear picture in the cone space of CAT16 (one 3x3 matrix, uWhite in grade.js) and keeps the luminance of a white wall.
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
/** column-major matrix that turns light of the colour `rgb` into white, `share` of the way (0 = nothing, 1 = completely) */
export function adaptation(rgb, share, out = new Float32Array(9)) {
  const Y = LUMA[0] * rgb[0] + LUMA[1] * rgb[1] + LUMA[2] * rgb[2], g = [0, 1, 2].map(r => { const w = (CONE[r] * rgb[0] + CONE[r + 3] * rgb[1] + CONE[r + 6] * rgb[2]) / Y; return Y > 0 && w > .02 ? share / w + 1 - share : 1; });
  for (let c = 0; c < 3; c++) for (let r = 0; r < 3; r++) out[r + c * 3] = BACK[r] * g[0] * CONE[c * 3] + BACK[r + 3] * g[1] * CONE[1 + c * 3] + BACK[r + 6] * g[2] * CONE[2 + c * 3]; return out;
}
/** solid angle of a rectangle at the distance d, seen from the origin: s0..s1 sideways, v0..v1 upwards */
const corner = (s, v, d) => Math.atan(s * v / (d * Math.sqrt(d * d + s * s + v * v))), solidAngle = (s0, s1, v0, v1, d) => corner(s1, v1, d) - corner(s0, v1, d) - corner(s1, v0, d) + corner(s0, v0, d);
/** irradiance of a wall that looks towards the horizontal direction (x, z), sky and ground, without the sun */
function wall(x, z, k) { const S = G.uSkySH.value; return Math.max(0, S[0][k] + S[2][k] * z + S[3][k] * x + S[6][k] * (3 * z * z - 1) + S[7][k] * x * z + S[8][k] * x * x); }

export function createWhite(ctx) {
  const now = new Float32Array(9), goal = new Float32Array(9), plain = new Float32Array(9), day = [0, 0, 0], lamp = [0, 0, 0], mix = [0, 0, 0], axis = ['x', 'y', 'z']; let started = false;
  /** row of the room the camera stands in, -1 outside */
  function rowAt(U, light, p) {
    const levels = ctx.levels.levels, x = p.x, y = -p.z; for (let l = 0; l < Math.min(11, levels.length); l++) {
      const y0 = U.uLevelY.value[l]; if (p.y < y0 - .1 || p.y > y0 + levels[l].h - .1 || !light.inside(l, x, y)) continue; self.level = l;
      const o = (ctx.offices || []).find(o => o.level === levels[l].id && o.index > 0 && o.poly?.length > 2 && inPoly(o.poly, x, y)); const a = U.uOffData.value.image.data, c = U.uOfficeCount.value + l; return o && a[o.index * OW * 4 + 1] >= 1 ? o.index : c; // a row without a height is not filled yet
    } return -1;
  }
  /** fills `day` and `lamp`: illuminance (kilolux, mean over all directions) at the camera */
  function measure(U, light, row, p) {
    const a = U.uOffData.value.image.data, o = row * OW * 4, l = self.level, h = p.y - U.uLevelY.value[l], office = row < U.uOfficeCount.value, T = U.uGlassT.value, open = U.uLevelOpen.value[l], A = G.uLampA.value, B = G.uLampB.value;
    const dim = l === 0 ? (office ? B.y : Math.max(A.y, B.y)) : office ? A.x * U.uOfficeTex.value.image.data[row * 4 + 1] / 255 : A.y, top = Math.max(a[o + 44], a[o + 45], a[o + 46], 1e-9);
    for (let c = 0; c < 3; c++) { day[c] = a[o + 40 + c] + open * .5 * (G.uSkyZen.value[axis[c]] + G.uSunE.value[axis[c]]); lamp[c] = dim * (a[o + 44 + c] + .35 * a[o + 47] * a[o + 44 + c] / top) * (office && l > 0 ? a[o + 48 + c] || 1 : 1); } // .35: ceiling light, horizontal -> all directions
    for (let i = 0; i < a[o]; i++) {
      const w = o + 4 + i * 4, q = o + 20 + i * 4, dx = a[w + 2] - a[w], dy = a[w + 3] - a[w + 1], L = Math.hypot(dx, dy); if (L < .05) continue; const ux = dx / L, uy = dy / L, px = p.x - a[w], py = -p.z - a[w + 1], d = px * -uy + py * ux; if (d < .05) continue; // glass lies to the right of a -> b
      const s = px * ux + py * uy, k = Math.max(0, solidAngle(-s, L - s, a[q] - h, a[q + 1] - h, d)) * a[q + 2] * a[o + 3] / (4 * Math.PI); for (let c = 0; c < 3; c++) day[c] += k * T[axis[c]] * wall(uy, ux, axis[c]);
    }
  }
  const self = {
    /** how far the eye adapts to the light of a room */ share: .84, /** seconds for about two thirds of the way */ time: .35,
    /** 0 outside … 1 inside a room (moves smoothly) */ inside: 0, level: -1, row: -1, day, lamp, /** column-major, linear Rec.709 */ matrix: now,
    /** outside: gain r g b of the look for the open air */
    update(outside, p, dt, snap) {
      const M = ctx.materials, U = M?.uniforms; self.row = U?.uOffData?.value && U.uOfficeTex?.value && M.light?.inside ? rowAt(U, M.light, p) : -1; plain.fill(0); plain[0] = outside[0]; plain[4] = outside[1]; plain[8] = outside[2];
      if (self.row >= 0) { measure(U, M.light, self.row, p); for (let c = 0; c < 3; c++) mix[c] = day[c] + lamp[c]; const E = LUMA[0] * mix[0] + LUMA[1] * mix[1] + LUMA[2] * mix[2]; adaptation(mix, self.share * E / (E + 2e-5), goal); } else goal.set(plain); // in the dark nothing adapts
      const k = snap || !started ? 1 : 1 - Math.exp(-dt / self.time); started = true; for (let i = 0; i < 9; i++) now[i] += (goal[i] - now[i]) * k; self.inside += ((self.row >= 0 ? 1 : 0) - self.inside) * k; return now;
    },
  };
  return self;
}
