// White balance: which light counts as white.
// Outside the camera is set the way photographers of buildings do it: by day to the light of sun and sky together, after sunset to a lower colour temperature, so that
// white profiles stay neutral under the red sky, the sky turns a clear blue and the lit windows keep their gold.
// Inside a room the eye adapts to what lights the room: most of the way towards the mix of its lamps and of the daylight that comes in, both weighted with their
// illuminance where the camera stands. The adaptation works on the linear picture in the cone space of CAT16 (one 3x3 matrix, uWhite in grade.js) and keeps the
// luminance of a white wall.
// The room data is the CPU side of the material lighting; its layout is described at the top of mat_light.js.
import * as THREE from 'three';
import { G } from './globals.js';
import { inPoly } from './mat_light.js'; import { direct } from '../core/quality.js'; import { houseOf } from '../core/house.js';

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
/** area of an outline, positive = counter-clockwise */
const area = p => p.reduce((s, a, i) => { const b = p[(i + 1) % p.length]; return s + a[0] * b[1] - b[0] * a[1]; }, 0) / 2;
/** solid angle of a rectangle at the distance d, seen from the origin: s0..s1 sideways, v0..v1 upwards */
const corner = (s, v, d) => Math.atan(s * v / (d * Math.sqrt(d * d + s * s + v * v))), solidAngle = (s0, s1, v0, v1, d) => corner(s1, v1, d) - corner(s0, v1, d) - corner(s1, v0, d) + corner(s0, v0, d);
/** irradiance of a wall that looks towards the horizontal direction (x, z), sky and ground, without the sun */
function wall(x, z, k) { const S = G.uSkySH.value; return Math.max(0, S[0][k] + S[2][k] * z + S[3][k] * x + S[6][k] * (3 * z * z - 1) + S[7][k] * x * z + S[8][k] * x * x); }

export function createWhite(ctx) {
  const house = houseOf(ctx), { ground, last, typical, roof } = house.at, now = new Float32Array(9), goal = new Float32Array(9), plain = new Float32Array(9), sunny = [0, 0, 0], lamp = [0, 0, 0], mix = [0, 0, 0], axis = ['x', 'y', 'z']; let started = false, place = 0; const was = new Float64Array(11);
  /** share (0 … 1) of the ground and the facades in view, up to 40 m away, that lie in the shade of the building: 15 rays against the level ground and the outline of the tower */
  function shaded(P, cam) {
    const m = cam.matrixWorld.elements, Q = cam.projectionMatrix.elements, s = G.uSunDir.value, n = P.length; let hits = 0, dark = 0;
    /** way along a ray (B frame, u = up) to the wall of the tower that it meets first from outside; the wall */
    const meet = (x, y, z, dx, dy, dz) => { let t = 1e9, w = null; for (let i = 0; i < n; i++) { const a = P[i], b = P[(i + 1) % n], ex = b[0] - a[0], ey = b[1] - a[1], D = dx * ey - dy * ex; if (D >= 0) continue; /* from behind or alongside */ const k = ((a[0] - x) * ey - (a[1] - y) * ex) / D, v = ((a[0] - x) * dy - (a[1] - y) * dx) / D, h = z + dz * k; if (k > .02 && k < t && v >= 0 && v <= 1 && h > -1 && h < house.roofAt) { t = k; w = [ey, -ex]; } } return w && [t, w]; };
    for (let j = 0; j < 3; j++) for (let i = 0; i < 5; i++) {
      const X = (i * .4 - .8 + Q[8]) / Q[0], Y = (j * .4 - .8 + Q[9]) / Q[5]; let x = X * m[0] + Y * m[4] - m[8], u = X * m[1] + Y * m[5] - m[9], z = X * m[2] + Y * m[6] - m[10]; const l = Math.hypot(x, u, z); x /= l; u /= l; z /= l;
      const px = m[12], py = -m[14], h = m[13], g = u < 0 ? h / -u : 1e9, f = meet(px, py, h, x, -z, u), t = Math.min(g, f ? f[0] : 1e9); if (!(t > 0 && t < 40)) continue; hits++;
      const wall = f && f[0] < g; if (wall && f[1][0] * s.x - f[1][1] * s.z <= 0) { dark++; continue; } if (meet(px + x * t, py - z * t, h + u * t, s.x, -s.z, s.y)) dark++;
    }
    return hits ? dark / hits * Math.min(1, hits / 5) : 0;
  }
  /** what counts as white in the open, for a sun at the elevation `el`: by day the light on a wall that faces the sun, in a view that lies in the shade part of the way to the light of the sky, else the setting of the camera */
  function open(el, gain) {
    const D = self.day, t = smooth(D.from, D.full, el), s = G.uSunE.value, S = G.uSkySH.value, C = self.camera; let W, share = D.share * t;
    if (t > 0) { const one = v => { const Y = Math.max(1e-9, LUMA[0] * v[0] + LUMA[1] * v[1] + LUMA[2] * v[2]); return v.map(c => Math.max(c / Y, 1e-3)); }, sky = axis.map(c => Math.max(0, S[0][c] + S[1][c] - S[6][c] - S[8][c])), q = D.shade * self.shade * t, B = one(sky); W = one(axis.map((c, i) => .8 * s[c] + sky[i])).map((v, i) => v ** (1 - q) * B[i] ** q); } else { const k = Math.min(1, Math.max(0, (C.from - el) / (C.from - C.full))); W = daylight(1e6 / (1e6 / C.day + (1e6 / C.dusk - 1e6 / C.day) * k)); share = 1; }
    adaptation(W, share, plain); for (let i = 0; i < 9; i++) { const k = gain[i % 3]; plain[i] *= k + (1 - k) * t; }
  }
  /** the floor the camera stands on as half planes (x, z, distance): the convex hull of its outline, a little wider. What lies beyond is the view outside. notch: two pockets of the outline that are open air
   *  (balcony between two offices, inner corner of the wing), each the overlap of three half planes, w = distance of the eye from the plane. What the eye sees through a pocket is outside too, a railing as well as the facade across */
  const hull = Array.from({ length: 8 }, () => new THREE.Vector3(0, 0, 1e9)), notch = Array.from({ length: 6 }, () => new THREE.Vector4(0, 0, 1, -1)); let hullOf = null;
  function pocket(k, x, z) {
    let t0 = 0, t1 = 1; for (let i = k; i < k + 3; i++) { const v = notch[i], a = v.w, b = v.x * x + v.y * z - v.z; if (a <= 0 && b <= 0) return false; if (a < 0) t0 = Math.max(t0, a / (a - b)); else if (b < 0) t1 = Math.min(t1, a / (a - b)); } return t0 < t1;
  }
  function buildHull(P, wide) {
    const turn = (a, b, c) => (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0]), p = [...P].sort((a, b) => a[0] - b[0] || a[1] - b[1]), chain = q => { const h = []; for (const a of q) { while (h.length > 1 && turn(h[h.length - 2], h[h.length - 1], a) <= 0) h.pop(); h.push(a); } h.pop(); return h; };
    const H = [...chain(p), ...chain(p.reverse())], E = H.map((a, i) => { const b = H[(i + 1) % H.length], L = Math.hypot(b[0] - a[0], b[1] - a[1]); return { L, a, b, x: (b[1] - a[1]) / L, y: (a[0] - b[0]) / L }; }).sort((a, b) => b.L - a.L); hullOf = P;
    hull.forEach((v, i) => { const e = E[i]; if (e) v.set(e.x, -e.y, e.x * e.a[0] + e.y * e.a[1] + wide); else v.set(0, 0, 1e9); });
    const edge = (a, b) => { const L = Math.hypot(b[0] - a[0], b[1] - a[1]) || 1e-9; return { L, a, b, x: (b[1] - a[1]) / L, y: (a[0] - b[0]) / L }; }, over = (e, q) => e.x * (q[0] - e.a[0]) + e.y * (q[1] - e.a[1]);
    const O = area(P) > 0 ? P : [...P].reverse(), pockets = []; // counter-clockwise like the hull: open air lies to the right of every edge
    for (const e of E) {
      const c = [e.a]; for (let i = O.indexOf(e.a), n = 0; c[c.length - 1] !== e.b && n < O.length; n++) c.push(O[++i % O.length]); if (Math.max(...c.map(q => -over(e, q))) < .8) continue;
      const S = c.slice(1).map((b, i) => edge(c[i], b)).filter(s => s.L > 1.5).sort((a, b) => b.L - a.L); if (!S.length) continue; const m = S[0], q = [(m.a[0] + m.b[0]) / 2 + m.x * .1, (m.a[1] + m.b[1]) / 2 + m.y * .1]; pockets.push({ A: Math.abs(area(c)), S: S.filter(s => over(s, q) > 0).slice(0, 3) });
    }
    pockets.sort((a, b) => b.A - a.A); notch.forEach((v, i) => { const p = pockets[i / 3 | 0], e = p?.S[i % 3]; if (e) v.set(e.x, -e.y, e.x * e.a[0] + e.y * e.a[1] + .03, 0); else v.set(0, 0, p ? -1 : 1, p ? 1 : -1); }); // .03: the fins of the facade belong to the room
  }
  /** row of the room the camera stands in, -1 outside */
  function rowAt(U, light, p) {
    const levels = ctx.levels.levels, x = p.x, y = -p.z; for (let l = 0; l <= last; l++) {
      const y0 = U.uLevelY.value[l]; if (p.y < y0 - .1 || p.y > y0 + levels[l].h - .1 || !light.inside(l, x, y)) continue; self.level = l;
      const o = (ctx.offices || []).find(o => o.level === levels[l].id && o.index > 0 && o.poly?.length > 2 && inPoly(o.poly, x, y)); const a = U.uOffData.value.image.data, c = G.uOfficeCount.value + l; return o && a[o.index * OW * 4 + 1] >= 1 ? o.index : c; // a row without a height is not filled yet
    }
    const y0 = roof >= 0 ? U.uLevelY.value[roof] : 1e9; if (last >= 0 && p.y > y0 - .1 && p.y < y0 + levels[roof].h && light.inside(roof, x, y)) { self.level = roof; return G.uOfficeCount.value + last; } /* stair houses have the lamps of the corridors below them */ return -1;
  }
  /** the ground floor is one space for the light of its rooms; what is a shop or a cafe there says the plan */
  let shopsOf = null, shops = [];
  function inShop(plan, x, y) { if (plan !== shopsOf) { shopsOf = plan; shops = (plan?.rooms || []).filter(r => r.kind === 'retail' && r.poly?.length > 2).map(r => r.poly); } return shops.some(q => inPoly(q, x, y)); }
  /** corridors, stairs and store rooms have lamps only (the daylight of a floor is counted for all of its common areas together, most of it never gets there) and are shown like an office */
  let closedIn = null, closedAt = [1e9, 1e9], closed = false; const CLOSED = /^(corridor|stairs|shaft|utility|mamad|wc)/;
  function isClosed(plan, x, y) { if (plan !== closedIn || Math.hypot(x - closedAt[0], y - closedAt[1]) > .02) { closedIn = plan; closedAt = [x, y]; closed = CLOSED.test(plan?.rooms?.find(r => r.poly?.length > 2 && inPoly(r.poly, x, y))?.kind || ''); } return closed; }
  /** fills `sunny` and `lamp`: illuminance (kilolux, mean over all directions) at the camera */
  function measure(U, light, row, p) {
    const a = U.uOffData.value.image.data, o = row * OW * 4, l = self.level, h = p.y - U.uLevelY.value[l], office = row < G.uOfficeCount.value, T = U.uGlassT.value, open = U.uLevelOpen.value[l], A = G.uLampA.value, B = G.uLampB.value;
    const dim = l === ground ? (office ? B.y : Math.max(A.y, B.y)) : office ? A.x * G.uOfficeTex.value.image.data[row * 4 + 1] / 255 : A.y, top = Math.max(a[o + 44], a[o + 45], a[o + 46], 1e-9); self.dim = dim;
    for (let c = 0; c < 3; c++) { sunny[c] = a[o + 40 + c] + open * .5 * (G.uSkyZen.value[axis[c]] + G.uSunE.value[axis[c]]); lamp[c] = dim * (a[o + 44 + c] + .35 * a[o + 47] * a[o + 44 + c] / top) * (office && l !== ground ? a[o + 48 + c] || 1 : 1); } // .35: ceiling light, horizontal -> all directions
    for (let i = 0; i < a[o]; i++) {
      const w = o + 4 + i * 4, q = o + 20 + i * 4, dx = a[w + 2] - a[w], dy = a[w + 3] - a[w + 1], L = Math.hypot(dx, dy); if (L < .05) continue; const ux = dx / L, uy = dy / L, px = p.x - a[w], py = -p.z - a[w + 1], d = px * -uy + py * ux; if (d < .05) continue; // glass lies to the right of a -> b
      const s = px * ux + py * uy, k = Math.max(0, solidAngle(-s, L - s, a[q] - h, a[q + 1] - h, d)) * a[q + 2] * a[o + 3] / (4 * Math.PI); for (let c = 0; c < 3; c++) sunny[c] += k * T[axis[c]] * wall(uy, ux, axis[c]);
    }
  }
  /** share of the picture through which the windows of the room show the world outside, by 8 x 12 rays; furniture is not looked at */
  function panes(U, row, p, cam) {
    const a = U.uOffData.value.image.data, o = row * OW * 4, h = p.y - U.uLevelY.value[self.level], m = cam.matrixWorld.elements, Q = cam.projectionMatrix.elements, W = []; let hits = 0;
    for (let i = 0; i < a[o]; i++) { const w = o + 4 + i * 4, q = o + 20 + i * 4, dx = a[w + 2] - a[w], dy = a[w + 3] - a[w + 1], L = Math.hypot(dx, dy), ux = dx / L, uy = dy / L, px = p.x - a[w], py = -p.z - a[w + 1], d = px * -uy + py * ux; if (L > .05 && d > 0) W.push([ux, uy, d, px * ux + py * uy, L, a[q] - h, a[q + 1] - h]); }
    if (W.length) for (let j = 0; j < 12; j++) for (let i = 0; i < 8; i++) {
      const X = ((i + .5) / 4 - 1 + Q[8]) / Q[0], Y = ((j + .5) / 6 - 1 + Q[9]) / Q[5], x = X * m[0] + Y * m[4] - m[8], u = X * m[1] + Y * m[5] - m[9], y = -(X * m[2] + Y * m[6] - m[10]);
      for (const [ux, uy, d, s, L, v0, v1] of W) { const to = x * uy - y * ux; if (!(to > 0)) continue; const t = d / to, at = s + t * (x * ux + y * uy), v = t * u; if (at >= 0 && at <= L && v >= v0 && v <= v1) { hits++; break; } }
    }
    return hits / 96;
  }
  const self = {
    /** outside by day: how far the balance follows sun + sky, how far that white moves on towards the light of the sky alone when all that is in view lies in the shade of the building (paving and white cladding would be light blue), and the elevations of the sun between which this sets in */ day: { share: .75, shade: .5, from: 6, full: 22 }, /** share of the view in the shade; follows softly while the camera or the sun moves and is held while they rest */ shade: 0,
    /** outside after sunset: colour temperature by day and in the blue hour, and the elevations of the sun between which it slides (sunset to 25 minutes later) */ camera: { day: 6500, dusk: 4900, from: 0, full: -6 },
    /** how far the balance follows the light of a room: [offices, lobby and halls, shops and cafe]. Where people work, between red and green nearly all the way, between blue and yellow less, so white walls stay a little warm in the evening but never turn salmon; lobby and halls keep more of the gold of their lamps and of the low sun, as in the pictures of the brochure; shops have warm lamps and much wood, which makes their light yet warmer: there the eye goes further, or cream bricks turn orange */ share: [.88, .7, .9], blue: [.72, .5, .8], /** seconds for about two thirds of the way */ time: .35,
    /** 0 outside … 1 inside a room (moves smoothly) */ inside: 0, /** 0 office … 1 lobby or hall (moves smoothly) */ common: 0, level: -1, row: -1, /** daylight and lamp light at the camera, kilolux */ light: { day: sunny, lamp }, /** 0 .. 1: how far the lamps of its room are turned up */ dim: 0, /** phones that do not measure their picture (exposure.js, plain): share of it that is the view through the windows of the room */ panes: 0, /** column-major, linear Rec.709 */ matrix: now, hull, notch,
    /** does the point (world) belong to the view outside, seen from the floor the camera stands on */ beyond(x, z) { for (const v of hull) if (v.x * x + v.y * z > v.z) return true; return pocket(0, x, z) || pocket(3, x, z); },
    /** el: elevation of the sun; gain: r g b trim of the look in the open; p: where the camera stands; snap: no gliding */
    update(el, gain, p, dt, snap) {
      const M = ctx.materials, U = M?.uniforms; self.row = U?.uOffData?.value && G.uOfficeTex.value && M.light?.inside ? rowAt(U, M.light, p) : -1; const O5 = M?.light?.outlines?.[typical], m = ctx.camera?.matrixWorld.elements, d = G.uSunDir.value;
      if (O5?.length && m) { const key = [m[0], m[1], m[2], m[8], m[9], m[10], m[12], m[13], m[14], d.x, d.y], moved = key.some((v, i) => Math.abs(v - was[i]) > (i > 5 && i < 9 ? 2e-3 : 2e-5)); if (moved || snap || !started) { was.set(key); const to = self.row >= 0 || el <= self.day.from ? 0 : shaded(area(O5) > 0 ? O5 : [...O5].reverse(), ctx.camera); self.shade += (to - self.shade) * (snap || !started ? 1 : 1 - Math.exp(-dt / .8)); } }
      open(el, gain);
      if (self.row >= 0) { const O = M.light.outlines?.[self.level]; if (O && O !== hullOf) buildHull(O, self.level !== ground ? .3 : .05); for (const v of notch) if (v.x || v.y) v.w = v.x * p.x + v.y * p.z - v.z; const shut = self.row >= G.uOfficeCount.value && (self.level === roof || isClosed(M.light.plans?.[self.level], p.x, -p.z)); measure(U, M.light, self.row, p); if (direct && ctx.camera) self.panes = self.level === roof ? 0 : panes(U, self.row, p, ctx.camera); for (let c = 0; c < 3; c++) mix[c] = (sunny[c] *= shut ? .08 : 1) + lamp[c]; const E = LUMA[0] * mix[0] + LUMA[1] * mix[1] + LUMA[2] * mix[2], k = E / (E + 2e-5), c = self.row < G.uOfficeCount.value || shut ? 0 : self.level === ground && inShop(M.light.plans?.[ground], p.x, -p.z) ? 2 : 1, part = a => a[c] * k; place = c === 1 ? 1 : 0; adaptation(mix, part(self.share), goal, part(self.blue)); } else goal.set(plain); // in the dark nothing adapts
      const k = snap || !started ? 1 : 1 - Math.exp(-dt / self.time); started = true; for (let i = 0; i < 9; i++) now[i] += (goal[i] - now[i]) * k; self.common += (place - self.common) * (self.inside < .01 ? 1 : k); self.inside += ((self.row >= 0 ? 1 : 0) - self.inside) * k; return now;
    },
  };
  return self;
}
