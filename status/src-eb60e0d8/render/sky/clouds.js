// Cloud driver: bakes the noise, lays out the clouds, keeps the hemisphere map up to date. After a change of light a quarter-resolution map fills in at once,
// then 64 tiles are refined (4 per frame); at rest one tile per frame follows the drift and averages the ray-march jitter.
// Phones (pair): while the hour moves the small map is shown itself, not first copied into the large one, and it is drawn in strips, one per picture, into a second one that takes its place when it is complete.
import * as THREE from 'three';
import { ATMO, march, phaseM, rhoAir } from './model.js';
import { SITE, dirWorld, sun } from './solar.js';
import { NOISE3_FS, MAP_A_FS, FLOW_FS, SMEAR_FS } from './noise.glsl.js';
import { CLOUDS_GLSL, HEMI_GLSL } from './clouds.glsl.js';
import { LAYER_ALT } from './atmosphere.glsl.js';
import { pass, draw, target2D, target3D } from './gpu.js';

const D = Math.PI / 180;
// Composition. Bearings: 65-140 = behind the hero views (and opposite the sunset: pink), 240-320 = sunset, 170-230 and 350-45 = what the long facades mirror.
// cumulus banks: [bearing deg, distance km, half length across the view km, half depth km, coverage 0..1, height 0..1]; nothing above the building
const BANKS = [
  [83, 14, 4.6, 2.2, .60, .30], [103, 23, 9, 3.4, .66, .46], [95, 43, 15, 4.5, .78, .95], [123, 12.5, 3, 1.8, .52, .26], [66, 19, 5, 2.4, .60, .42], [138, 29, 8, 3, .62, .5], [56, 34, 9, 3.4, .66, .7],
  [257, 14, 3.6, 2, .56, .28], [278, 29, 11, 3, .64, .34], [298, 18, 5.5, 2.2, .58, .34], [316, 11.5, 2.4, 1.6, .5, .26], [290, 47, 16, 4, .70, .5], [240, 25, 7, 3, .62, .5], [326, 27, 8, 3, .62, .46],
  [195, 10.5, 3.2, 2, .58, .36], [212, 16, 5, 2.5, .62, .46], [181, 21, 6, 2.8, .62, .5], [228, 12.5, 2.8, 1.8, .52, .3], [204, 33, 12, 4, .70, .72],
  [11, 11.5, 3.4, 2.1, .58, .36], [27, 17, 5, 2.5, .62, .46], [350, 21, 6.5, 2.8, .62, .5], [41, 27, 8, 3.2, .64, .6], [336, 14, 3, 1.8, .52, .3], [17, 37, 12, 4, .70, .72], [153, 16, 4.4, 2.2, .58, .4], [168, 29, 9, 3.2, .62, .5],
];
// high layers: [bearing, half width, elevation from, to, weight]
const ALTO = [[92, 30, 6, 14, .72], [128, 26, 13, 30, .8], [66, 24, 16, 34, .7], [200, 30, 8, 26, .95], [228, 20, 22, 44, .7], [266, 24, 7, 16, .9], [303, 24, 4, 11, 1], [18, 30, 9, 26, .95], [350, 20, 24, 46, .65]];
const CIRRUS = [[286, 60, 5, 42, 1], [100, 60, 6, 40, 1.25], [200, 44, 16, 62, .9], [24, 40, 12, 58, .95], [330, 30, 8, 30, .7]];
/** smooth periodic value noise, 3 octaves, about 0..1 */
function field(n, cells, seed, oct = 3) { const h = (x, y, m, s) => { let a = Math.imul(((x % m) + m) % m + s * 1013, 374761393) ^ Math.imul(((y % m) + m) % m + 77, 668265263); a = Math.imul(a ^ (a >>> 13), 1274126177); return ((a ^ (a >>> 16)) >>> 0) / 4294967296; }, out = new Float32Array(n * n); let w = 0;
  for (let o = 0, a = 1; o < oct; o++, a *= .5) { const m = cells << o, k = m / n; w += a; for (let j = 0; j < n; j++) { const y = j * k, y0 = Math.floor(y); let v = y - y0; v = v * v * (3 - 2 * v); for (let i = 0; i < n; i++) { const x = i * k, x0 = Math.floor(x); let u = x - x0; u = u * u * (3 - 2 * u); out[j * n + i] += a * ((h(x0, y0, m, seed + o) * (1 - u) + h(x0 + 1, y0, m, seed + o) * u) * (1 - v) + (h(x0, y0 + 1, m, seed + o) * (1 - u) + h(x0 + 1, y0 + 1, m, seed + o) * u) * v); } } }
  for (let i = 0; i < out.length; i++) out[i] = clamp((out[i] / w - .5) * 1.5 + .5); return out; }
const clamp = (x, a = 0, b = 1) => Math.min(b, Math.max(a, x)), ss = (a, b, x) => { const t = clamp((x - a) / (b - a)); return t * t * (3 - 2 * t); }, tex = (px, n, wrap) => { const t = new THREE.DataTexture(px, n, n, THREE.RGBAFormat); t.wrapS = t.wrapT = wrap; t.minFilter = t.magFilter = THREE.LinearFilter; t.needsUpdate = true; return t; };
/** RGBA8, 128 km wide, periodic: rg fair, ba busy sky. r coverage; g relative height where covered, distance to the next cloud / 16 km where not */
function cumulusMap(n = 512) {
  const px = new Uint8Array(n * n * 4), km = 128 / n, big = field(n, 26, 5), mid = field(n, 58, 9), wide = field(n, 9, 21), cov = [new Float32Array(n * n), new Float32Array(n * n)], hgt = [new Float32Array(n * n), new Float32Array(n * n)];
  const low = dirWorld(281, 0), banks = BANKS.map(([az, dist, a, b, c, h]) => { const d = dirWorld(az, 0); return { x: d[0] * dist, z: d[2] * dist, d, a, b, c, h }; });
  for (let j = 0; j < n; j++) for (let i = 0; i < n; i++) {
    const o = j * n + i, x = (i + .5) * km - 64, z = (j + .5) * km - 64, R = Math.hypot(x, z), lump = big[o] * .62 + mid[o] * .38, edge = ss(63, 55, Math.max(Math.abs(x), Math.abs(z))); let c = 0, h = 0;
    for (const b of banks) { const dx = x - b.x, dz = z - b.z, u = (dx * b.d[0] + dz * b.d[2]) / b.b, v = (-dx * b.d[2] + dz * b.d[0]) / b.a, r = u * u + v * v; if (r >= 1.7) continue; const m = (1 - r / 1.7) ** .8, k = clamp(b.c * m * (.42 + 1.05 * lump) + .38 * (lump - .55)); if (k > c) { c = k; h = b.h * (.45 + .75 * m) * (.55 + .8 * mid[o]); } }
    cov[0][o] = c * edge; hgt[0][o] = clamp(h); const f = clamp(.38 + 1.55 * (wide[o] - .47) + .44 * (lump - .5)) * ss(5, 15, R) * (1 - .55 * Math.exp(((x * low[0] + z * low[2]) / Math.max(R, .1) - 1) / .012)); cov[1][o] = Math.min(.78, f) * edge; hgt[1][o] = clamp((.25 + .75 * wide[o]) * (.45 + .8 * mid[o]));
  }
  for (let s = 0; s < 2; s++) { const c = cov[s], D1 = new Float32Array(n * n).fill(1e3), at = (i, j) => ((j + n) % n) * n + (i + n) % n; for (let i = 0; i < c.length; i++) if (c[i] > .02) D1[i] = 0; // chamfer distance, two rounds for the wrap-around
    for (let r = 0; r < 2; r++) { for (let j = 0; j < n; j++) for (let i = 0; i < n; i++) { const o = j * n + i; D1[o] = Math.min(D1[o], D1[at(i - 1, j)] + 1, D1[at(i, j - 1)] + 1, D1[at(i - 1, j - 1)] + 1.41, D1[at(i + 1, j - 1)] + 1.41); } for (let j = n - 1; j >= 0; j--) for (let i = n - 1; i >= 0; i--) { const o = j * n + i; D1[o] = Math.min(D1[o], D1[at(i + 1, j)] + 1, D1[at(i, j + 1)] + 1, D1[at(i + 1, j + 1)] + 1.41, D1[at(i - 1, j + 1)] + 1.41); } }
    for (let i = 0; i < c.length; i++) { px[i * 4 + s * 2] = c[i] > .02 ? Math.round(255 * c[i]) : 0; px[i * 4 + s * 2 + 1] = Math.round(255 * (c[i] > .02 ? hgt[s][i] * ss(.02, .2, c[i]) : clamp(D1[i] * km * .92 / 16))); } }
  return tex(px, n, THREE.RepeatWrapping);
}
/** RGBA8, 320 km wide: where the high layers may form (r alto fair, g cirrus fair, b alto busy, a cirrus busy) */
function layerMask(n = 256) {
  const px = new Uint8Array(n * n * 4), x0 = dirWorld(0, 0), xe = dirWorld(90, 0), fall = v => 1 - ss(.35, 1, Math.abs(v)), wide = field(n, 7, 33), wx = field(n, 13, 41), wz = field(n, 13, 43);
  const at = (list, x, z, alt) => { const r = Math.max(.1, Math.hypot(x, z)), az = Math.atan2(x * xe[0] + z * xe[2], x * x0[0] + z * x0[2]) / D, el = Math.log(Math.max(.1, Math.atan((alt - r * r / 12742) / r) / D)); let m = 0;
    for (const [b, w, e0, e1, k] of list) { const lc = (Math.log(e0) + Math.log(e1)) / 2, lw = (Math.log(e1) - Math.log(e0)) / 2 * 1.5; m = Math.max(m, k * .8 * fall((((az - b) % 360 + 540) % 360 - 180) / w / 1.3) * fall((el - lc) / lw)); } return m; };
  for (let j = 0; j < n; j++) for (let i = 0; i < n; i++) { const k = j * n + i, x = ((i + .5) / n - .5) * 320 + (wx[k] - .5) * 42, z = ((j + .5) / n - .5) * 320 + (wz[k] - .5) * 42, A = at(ALTO, x, z, 6.8), C = at(CIRRUS, x, z, 10.5);
    px.set([A, C, clamp(.55 + .56 * A + .5 * (wide[k] - .5)), clamp(.72 + .35 * C)].map(v => 255 * v), k * 4); }
  return tex(px, n, THREE.ClampToEdgeWrapping);
}
// weather looks: cum [base, top, extinction, amount], map mix 0 fair .. 1 busy, alt [altitude, half thickness, extinction, cover], altB [streak share, softness, patchiness, 1/km], cir [altitude, tau, cover, 1/km]
export const WEATHER = { // veil: share of the veil of the blue hour, see VEIL_GLSL
  none: { cum: [1.15, 3.1, 26, 0], mix: 0, veil: 0, alt: [6.8, .16, 10, 0], altB: [.72, .46, 0, 1 / 58], cir: [10.5, 0, 0, 1 / 70] }, // for measurements
  clear: { cum: [1.15, 3.1, 30, 1], mix: 0, veil: 1, alt: [6.8, .17, 9, .78], altB: [.72, .46, .9, 1 / 58], cir: [10.5, .48, .92, 1 / 70] },
  clouds: { cum: [1.05, 3.0, 32, 1], mix: 1, veil: 0, alt: [6.8, .22, 12, .66], altB: [.62, .42, 1.0, 1 / 60], cir: [10.5, .46, .76, 1 / 70] },
  wet: { cum: [.95, 3.0, 34, 1], mix: 1, veil: 0, alt: [6.8, .28, 11, 1.02], altB: [.40, .62, .7, 1 / 64], cir: [10.5, .4, .7, 1 / 70] }, // after the rain: a mid-level deck with breaks
};

/** first-order SH of the light around a cloud layer, spectral bands, axes: up and the sun's azimuth */
export function ambient(el, h, out, o) {
  const s = [Math.cos(el * D), Math.sin(el * D), 0], MU = [-.932, -.661, -.239, .239, .661, .932], W = [.0857, .1804, .2339, .2339, .1804, .0857], PH = [[1, 1 / 6], [.5, 1 / 3], [-.5, 1 / 3], [-1, 1 / 6]], a = [0, 0, 0, 0], y = [0, 0, 0, 0], x = [0, 0, 0, 0];
  for (let i = 0; i < 6; i++) for (const [c, w] of PH) { const m = MU[i], q = Math.sqrt(1 - m * m), d = [q * c, m, q * Math.sqrt(1 - c * c)], r = march(d, s, { h, steps: 14 }), p = Math.min(phaseM(r.nu), .5); for (let b = 0; b < 4; b++) { const L = (r.ray[b] + r.mie[b] * p) * W[i] * w; a[b] += L; y[b] += 3 * L * d[1]; x[b] += 3 * L * d[0]; } }
  out[o].fromArray(a); out[o + 1].fromArray(y); out[o + 2].fromArray(x);
}

/** the two noise textures (once, ~10 ms on a GPU) */
export function bakeNoise(renderer, N = 96, M = 1024) {
  const wrap = { wrapS: THREE.RepeatWrapping, wrapT: THREE.RepeatWrapping }, u8 = { ...wrap, type: THREE.UnsignedByteType, minFilter: THREE.LinearMipmapLinearFilter };
  const vol = target3D(N, N, N, { ...u8, wrapR: THREE.RepeatWrapping }), uz = { uZ: { value: 0 } }, m3 = pass('noise3', NOISE3_FS, uz); for (let i = 0; i < N; i++) { uz.uZ.value = (i + .5) / N; if (i === N - 1) vol.texture.generateMipmaps = true; draw(renderer, m3, vol, i); }
  const a = target2D(M, M, wrap), b = target2D(M, M, wrap), flow = target2D(128, 128, wrap), map = target2D(M, M, { ...u8, generateMipmaps: true }), ma = pass('map', MAP_A_FS), mf = pass('flow', FLOW_FS), U = { uSrc: { value: null }, uFlow: { value: flow.texture }, uStep: { value: 0 }, uLast: { value: 0 } }, ms = pass('smear', SMEAR_FS, U);
  draw(renderer, ma, a); draw(renderer, mf, flow); let s = a, d = b; for (let i = 0; i < 6; i++) { U.uSrc.value = s.texture; U.uStep.value = .0022 * 2 ** i; U.uLast.value = i === 5 ? 1 : 0; draw(renderer, ms, i === 5 ? map : d); [s, d] = [d, s]; }
  map.texture.anisotropy = 4; for (const x of [m3, ma, mf, ms, a, b, flow]) x.dispose(); return { vol, map };
}
export function createClouds(renderer, U, { size = 2048, detail = 1, pair = false } = {}) {
  const NZ = bakeNoise(renderer), { vol, map } = NZ;
  const N = 8, S = size / N, PX = Math.sqrt(2 * Math.PI) / size, small = target2D(size / 4, size / 4), next = pair ? target2D(size / 4, size / 4) : null, pano = target2D(size, size), v4 = () => new THREE.Vector4(), late = sun(17.8), low = dirWorld(late.az, late.el), pole = dirWorld(0, SITE.lat), east = dirWorld(90, 0); pano.scissorTest = true;
  Object.assign(U, { uN3: { value: vol.texture }, uWx: { value: map.texture }, uCumMap: { value: cumulusMap() }, uMask: { value: layerMask() }, uCum: { value: v4() }, uAlt: { value: v4() }, uAltB: { value: v4() }, uCir: { value: v4() }, uTrack: { value: new THREE.Vector4(...pole, pole.reduce((a, v, i) => a + v * low[i], 0)) }, uGap: { value: new THREE.Vector3() }, uEast: { value: new THREE.Vector2(east[0], east[2]) }, uSteps: { value: 170 }, uWindC: { value: new THREE.Vector2() }, uWindA: { value: new THREE.Vector2() }, uWindI: { value: new THREE.Vector2() },
    uAxis: { value: new THREE.Vector2() }, uAmb: { value: Array.from({ length: 9 }, v4) }, uPixel: { value: PX }, uGrid: { value: new THREE.Vector2(1, 0) }, uJit: { value: 0 } });
  const wind = dirWorld(98, 0), ax = dirWorld(118, 0); U.uAxis.value.set(ax[0], ax[2]);
  const mt = pass('clouds', `${CLOUDS_GLSL}${HEMI_GLSL} layout(location=0) out vec4 o; uniform vec2 uGrid; void main() { vec2 p = floor(gl_FragCoord.xy) * uGrid.x + uGrid.y; o = clouds(hemiOctInv((p + .5) / ${size}.), fract(ign(p) + uJit)); }`, U, { blending: THREE.CustomBlending, blendEquation: THREE.AddEquation, blendSrc: THREE.ConstantAlphaFactor, blendDst: THREE.OneMinusConstantAlphaFactor });
  const mf = pass('clouds-fill', `layout(location=0) out vec4 o; in vec2 vUv; uniform sampler2D uTile; void main() { o = textureLod(uTile, vUv, 0.); }`, { uTile: { value: small.texture } });
  const ORDER = Array.from({ length: N * N }, (_, i) => { let r = 0; for (let b = 0; b < 6; b++) r |= (i >> b & 1) << (5 - b); return r; }), rect = (x, y, w, h) => { pano.scissor.set(x, y, w, h); };
  if (pair) { rect(0, 0, 1, 1); draw(renderer, mf, pano); } // phones: its program is made now. The first use comes when the model is on show, and there the page would have to wait for everything that is being made at that time (1.1 s on a Mac)
  let n = 0, two = [small, next], shown = pano, cur = { ...WEATHER.clear }, goal = null, left = 0; // the look the sky changes to, and the share of the way that is left
  const api = {
    get texture() { return shown.texture; }, size, passes: [mt, mf], /** refinement finished since the last coarse() */ get sharp() { return n >= N * N; },
    /** blend towards a weather look; returns true while changing. Ends exactly on the look: where uGap.z is 0 or 1 the march through the clouds takes longer steps */
    setWeather(name, f = 1) {
      const w = WEATHER[name] || WEATHER.clear; if (w !== goal) { goal = w; left = 1; } left *= 1 - f; const done = left < .004, mixA = (a, b) => a.map((v, i) => done ? b[i] : v + (b[i] - v) * f);
      cur = { cum: mixA(cur.cum, w.cum), alt: mixA(cur.alt, w.alt), altB: mixA(cur.altB, w.altB), cir: mixA(cur.cir, w.cir), mix: mixA([cur.mix], [w.mix])[0], veil: mixA([cur.veil], [w.veil])[0] };
      U.uCum.value.fromArray(cur.cum); U.uAlt.value.fromArray(cur.alt); U.uAltB.value.fromArray(cur.altB); U.uCir.value.fromArray(cur.cir); U.uGap.value.z = cur.mix; return !done;
    },
    /** share of the veil of the blue hour in this weather, 0..1 */ get veil() { return cur.veil; }, /** how much of the way to the look of this weather is still to go, 1 .. 0 */ get left() { return left < .004 ? 0 : left; },
    /** drift: seconds since start (7 / 12 / 16 m/s towards the east); swings back very slowly so that the composition holds in long sessions */
    drift(sec) { const go = (v, A) => -A * Math.sin(sec * v * .001 / A), a = go(7, 6), b = go(12, 14), c = go(16, 30); U.uWindC.value.set(wind[0] * a, wind[2] * a); U.uWindA.value.set(wind[0] * b, wind[2] * b); U.uWindI.value.set(wind[0] * c, wind[2] * c); },
    /** light for sun elevation el (deg) at a local time: ambient per layer, and which side of the high clouds opens for the low sun */
    light(el, hours = 18) { U.uGap.value.x = 1 - ss(10, 13, hours); U.uGap.value.y = ss(13, 16, hours); ambient(el, LAYER_ALT[0], U.uAmb.value, 0); ambient(el, LAYER_ALT[1], U.uAmb.value, 3); ambient(el, LAYER_ALT[2], U.uAmb.value, 6); },
    /** the whole map at quarter resolution, right after a change of light */
    coarse() { U.uPixel.value = PX * 4; U.uGrid.value.set(4, 1.5); U.uJit.value = 0; mt.blendAlpha = 1; draw(renderer, mt, small); rect(0, 0, size, size); draw(renderer, mf, pano); n = 0; },
    /** the same into the second small map, strip i of m, without a word to those who read the map; show(): it is complete */
    strip(i, m) { const t = two[1], s = size / 4; U.uPixel.value = PX * 4; U.uGrid.value.set(4, 1.5); U.uJit.value = 0; mt.blendAlpha = 1; t.scissorTest = true; t.scissor.set(0, s * i / m, s, s / m); draw(renderer, mt, t); },
    show() { two = [two[1], two[0]]; shown = two[0]; n = 0; },
    /** the small map that is being shown, whole and at once: by dusk and dawn the sky becomes so much brighter or darker within a few pictures that the last clouds would stand in it like lamps. Leaves the strips alone */
    now() { const t = two[0]; U.uPixel.value = PX * 4; U.uGrid.value.set(4, 1.5); U.uJit.value = 0; mt.blendAlpha = 1; t.scissorTest = false; draw(renderer, mt, t); shown = t; n = 0; },
    /** refine `tiles` of the 64 tiles; the first round replaces, later rounds average */
    step(tiles = 1) { if (shown !== pano) { shown = pano; mf.uniforms.uTile.value = two[0].texture; rect(0, 0, size, size); draw(renderer, mf, pano); } U.uPixel.value = PX; U.uGrid.value.set(1, 0); for (; tiles-- > 0; n++) { const o = ORDER[n % (N * N)], round = Math.floor(n / (N * N)); U.uJit.value = round * .618034 % 1; mt.blendAlpha = round === 0 ? 1 : Math.max(.45, 1 / (round + 1)); rect(o % N * S, Math.floor(o / N) * S, S, S); draw(renderer, mt, pano); } },
    /** everything at full resolution in one go */
    all() { U.uPixel.value = PX; U.uGrid.value.set(1, 0); U.uJit.value = 0; mt.blendAlpha = 1; rect(0, 0, size, size); draw(renderer, mt, pano); n = N * N; shown = pano; },
    dispose() { for (const x of [vol, map, small, next, pano, mt, mf, U.uCumMap.value, U.uMask.value]) x?.dispose(); },
  };
  return api;
}
