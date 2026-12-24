// Display transform: contrast-adaptive sharpening -> glare -> local exposure -> vignette -> white balance -> AgX (Rec.2020 working space) -> look -> sRGB -> dither.
// Two looks are blended by sun elevation: day (neutral-warm, crisp) and blue hour (saturated blues, warm lights kept warm, deep but open shadows).
import * as THREE from 'three';
import { G } from './globals.js';
import { COMMON } from './glsl/common.glsl.js';
import { SCATTER } from './bloom.js';
import { createWhite } from './white.js';

export const TONEMAP = /* glsl */`
const mat3 TO2020 = mat3(.6274, .0691, .0164, .3293, .9195, .0880, .0433, .0113, .8956), TO709 = mat3(1.6605, -.1246, -.0182, -.5876, 1.1329, -.1006, -.0728, -.0083, 1.1187);
const mat3 AGX_IN = mat3(.856627153315983, .137318972929847, .11189821299995, .0951212405381588, .761241990602591, .0767994186031903, .0482516061458583, .101439036467562, .811302368396859);
const mat3 AGX_OUT = mat3(1.1271005818144368, -.1413297634984383, -.14132976349843826, -.11060664309660323, 1.157823702216272, -.11060664309660294, -.016493938717834573, -.016493938717834257, 1.2519364065950405);
vec3 agxSigmoid(vec3 x) { vec3 x2 = x * x, x4 = x2 * x2; return 15.5 * x4 * x2 - 40.14 * x4 * x + 31.96 * x4 - 6.868 * x2 * x + .4298 * x2 + .1191 * x - .00232; }
// c = exposed scene-linear Rec.709; look = (contrast, saturation, shadow lift, highlight gain); tint = shadow colour offset
vec3 displayTransform(vec3 c, vec4 look, vec3 tint) {
  c = AGX_IN * (TO2020 * max(c, vec3(0.))); c = saturate((log2(max(c, vec3(1e-10))) + 12.47393) / 16.5); c = max(agxSigmoid(c), vec3(0.));
  float l = dot(c, vec3(.2627, .678, .0593)); c = max(l + (c - l) * look.y, vec3(0.));                  // saturation around luma, before contrast so hues hold
  c = c * look.w; vec3 p = pow(c / .46, vec3(look.x)) * .46; c = mix(p, p / (1. + max(p - .82, 0.) * .55), step(.82, p)); // contrast about middle grey with a soft shoulder
  c += tint * (1. - smoothstep(0., .55, l)) + look.z * (1. - smoothstep(0., .4, l));
  c = AGX_OUT * saturate(c); c = TO709 * pow(max(c, vec3(0.)), vec3(2.2)); return saturate(c);
}`;

const FRAG = /* glsl */`${COMMON} ${SCATTER} ${TONEMAP}
uniform sampler2D uSrc, uBloom, uLocal; uniform float uBloomOn; uniform vec2 uLocalRange; uniform vec4 uLook, uFx; uniform mat3 uWhite; uniform vec3 uTint; uniform vec2 uPx; in vec2 vUv; layout(location=0) out vec4 o; // uFx: x sharpen, y vignette, z aspect
vec3 S(vec2 d) { vec3 c = textureLod(uSrc, vUv + d * uPx, 0.).rgb * uExposure; return c / (1. + max3(c)); }
void main() {
  vec3 raw = textureLod(uSrc, vUv, 0.).rgb, e = raw * uExposure; e /= 1. + max3(e);
  // contrast-adaptive sharpening in compressed space: full strength on soft detail, none where it would ring
  vec3 b = S(vec2(0., -1.)), d = S(vec2(-1., 0.)), f = S(vec2(1., 0.)), h = S(vec2(0., 1.)); float lb = luma(b), ld = luma(d), le = luma(e), lf = luma(f), lh = luma(h), mn = min(le, min(min(lb, ld), min(lf, lh))), mx = max(le, max(max(lb, ld), max(lf, lh)));
  float amp = sqrt(saturate(min(mn, 1. - mx) / max(mx, 1e-4))), w = -amp * uFx.x * .2, ls = (le + w * (lb + ld + lf + lh)) / (1. + 4. * w); ls = clamp(ls, mn, mx); vec3 c = e * (ls / max(le, 1e-5)); c = min(c, vec3(.9995)); c /= max(1. - max3(c), 5e-4); c /= max(uExposure, 1e-9);
  if (uBloomOn > .5) c = c * (1. - scatterOf(raw)) + textureLod(uBloom, vUv, 0.).rgb;
  if (uLocalRange.x + uLocalRange.y > 0.) { float t = luma(raw) * uExposure; vec2 ab = textureLod(uLocal, vUv, 0.).rg; c *= exp2(clamp(ab.x * t / (t + .18) + ab.y, -uLocalRange.y, uLocalRange.x)); }
  vec2 q = (vUv - .5) * vec2(uFx.z, 1.) / length(vec2(uFx.z, 1.)) * 2.; float v = 1. - uFx.y * pow(dot(q, q), 1.4);
  c = displayTransform(uWhite * (c * uExposure * v), uLook, uTint); o = vec4(dither8(linearToSrgb(c), gl_FragCoord.xy), 1.);
}`;

export const LOOKS = {
  day:  { look: [1.3, 1.25, 0, 1.05], gain: [.94, 1.01, 1.06], tint: [0, 0, .002] },     // low sun stays golden; at high sun the balance follows the light, see adapt
  dusk: { look: [1.27, 1.34, 0, 1.05], gain: [.94, 1.01, 1.1], tint: [-.003, 0, .006] }, // cooler balance: blue sky against golden windows
  room: { look: [1.25, 1.18, 0, 1.05], tint: [0, 0, 0] },                                 // inside, day and night: the balance comes from the light of the room, see white.js
};
export function createGrade(gfx) {
  const m = gfx.material('grade', FRAG, { uSrc: { value: null }, uBloom: { value: null }, uBloomOn: { value: 0 }, uLocal: { value: null }, uLocalRange: { value: new THREE.Vector2() }, uLook: { value: new THREE.Vector4() }, uFx: { value: new THREE.Vector4(.7, .1, 1.78, 0) }, uWhite: { value: new Float32Array(9) }, uTint: { value: new THREE.Vector3() }, uPx: { value: new THREE.Vector2() }, uScatter: gfx.bloomScatter });
  let T, elevation = null; gfx.ctx.events?.addEventListener('sun', e => { elevation = e.detail?.elevation ?? null; }); const mix = (a, b, t) => a + (b - a) * t, wb = [1, 1, 1], gain = [1, 1, 1], white = createWhite(gfx.ctx);
  /** gain that makes a white wall white: light of the sun and of the sky on it, adapted by `share` like the eye does */
  function daylight(el, low) {
    const [share, e0, e1] = self.adapt, x = Math.min(1, Math.max(0, (el - e0) / (e1 - e0))), t = x * x * (3 - 2 * x), s = G.uSunE.value, S = G.uSkySH.value; if (!t || !S) return low;
    const W = ['x', 'y', 'z'].map(c => .8 * s[c] + Math.max(0, S[0][c] + S[1][c] - S[6][c] - S[8][c])), Y = .2126 * W[0] + .7152 * W[1] + .0722 * W[2]; for (let i = 0; i < 3; i++) wb[i] = Y > 1e-4 ? mix(low[i], Math.pow(Math.max(W[i], 1e-4) / Y, -share), t) : low[i]; return wb;
  }
  const self = {
    sharpen: .7, vignette: .1, looks: LOOKS, /** outside: how far the white balance follows sun + sky, and the sun elevations between which it sets in */ adapt: [.75, 6, 22], /** inside a room: white.share = how far the eye adapts to its light */ white, uniforms: m.uniforms, /** null = follow the sun, 0 = day … 1 = blue hour */ dusk: null,
    resize(w, h, targets) { T = targets; m.uniforms.uPx.value.set(1 / w, 1 / h); m.uniforms.uFx.value.z = w / h; },
    render(src, target, local = null, cut = false) {
      const u = m.uniforms, el = elevation ?? Math.asin(Math.min(1, Math.max(-1, G.uSunDir.value.y))) * 57.3 - (G.uSunE.value.x < 1e-3 ? 90 : 0), k = self.dusk ?? 1 - Math.min(1, Math.max(0, (el + 3) / 11)), a = LOOKS.day, b = LOOKS.dusk;
      const g = daylight(el, a.gain); for (let i = 0; i < 3; i++) gain[i] = mix(g[i], b.gain[i], k); u.uWhite.value.set(white.update(gain, G.uCamPos.value, G.uDt.value, cut || gfx.ctx.deterministic));
      const r = LOOKS.room, n = white.inside, L = i => mix(mix(a.look[i], b.look[i], k), r.look[i], n), S = i => mix(mix(a.tint[i], b.tint[i], k), r.tint[i], n); u.uLook.value.set(L(0), L(1), L(2), L(3)); u.uTint.value.set(S(0), S(1), S(2));
      u.uFx.value.x = self.sharpen; u.uFx.value.y = self.vignette; u.uSrc.value = src.texture; u.uBloom.value = T.bloom ? T.bloom.texture : src.texture; u.uBloomOn.value = T.bloom ? 1 : 0; if (local?.result) { u.uLocal.value = local.result; u.uLocalRange.value.fromArray(local.range); } else { u.uLocal.value = src.texture; u.uLocalRange.value.set(0, 0); } m.uniformsNeedUpdate = true; gfx.draw(m, target);
    },
  };
  return self;
}
