// Display transform: contrast-adaptive sharpening -> glare -> local exposure -> vignette -> white balance -> AgX (Rec.2020 working space) -> look -> sRGB -> dither.
// Three looks are blended by sun elevation: day (neutral-warm, crisp), low sun (golden, softer) and blue hour (saturated blues, warm lights kept warm, deep but open shadows).
import * as THREE from 'three';
import { G } from './globals.js';
import { COMMON } from './glsl/common.glsl.js';
import { SCATTER } from './bloom.js';
import { HOLD } from './exposure.js';
import { createWhite } from './white.js';

export const TONEMAP = /* glsl */`
const mat3 TO2020 = mat3(.6274, .0691, .0164, .3293, .9195, .0880, .0433, .0113, .8956), TO709 = mat3(1.6605, -.1246, -.0182, -.5876, 1.1329, -.1006, -.0728, -.0083, 1.1187);
const mat3 AGX_IN = mat3(.856627153315983, .137318972929847, .11189821299995, .0951212405381588, .761241990602591, .0767994186031903, .0482516061458583, .101439036467562, .811302368396859);
const mat3 AGX_OUT = mat3(1.1271005818144368, -.1413297634984383, -.14132976349843826, -.11060664309660323, 1.157823702216272, -.11060664309660294, -.016493938717834573, -.016493938717834257, 1.2519364065950405);
vec3 agxSigmoid(vec3 x) { vec3 x2 = x * x, x4 = x2 * x2; return 15.5 * x4 * x2 - 40.14 * x4 * x + 31.96 * x4 - 6.868 * x2 * x + .4298 * x2 + .1191 * x - .00232; }
// c = exposed scene-linear Rec.709; look = (contrast, saturation, softness of the shoulder, highlight gain); tint = shadow colour offset, w: share of its own colour that bright light keeps on the way to white
vec3 displayTransform(vec3 c, vec4 look, vec4 tint) {
  vec3 s = TO2020 * max(c, vec3(0.)); c = AGX_IN * s; c = saturate((log2(max(c, vec3(1e-10))) + 12.47393) / 16.5); c = max(agxSigmoid(c), vec3(0.));
  float l = dot(c, vec3(.2627, .678, .0593)); c = max(l + (c - l) * look.y, vec3(0.));                  // saturation around luma, before contrast so hues hold
  c = c * look.w; float q = saturate((look.x - 1.3) * 5.), a = mix(look.x, .85, q); vec3 u = log(max(c, vec3(1e-6)) / .46), p = .46 * exp(mix(look.x * u, a * u + (look.x - a) * .5 * (exp(2. * u) - 1.), step(u, vec3(0.)))); // contrast about middle grey: below it the hard look of the high sun bends off, or everything in the shade is one black
  c = mix(p, p / (1. + max(p - .82, 0.) * look.z), step(.82, p));                                      // with a soft shoulder
  c += tint.rgb * (1. - smoothstep(0., .55, l)); c = AGX_OUT * saturate(c); c = pow(max(c, vec3(0.)), vec3(2.2));
  if (tint.w > 0.) { const vec3 Y = vec3(.2627, .678, .0593); float y = min(dot(c, Y), 1.); c = mix(c, min(s * (y / max(dot(s, Y), 1e-9)), vec3(1.)), tint.w * smoothstep(.35, .9, y)); }
  c = TO709 * c; float g = dot(c, vec3(.2126, .7152, .0722)), k = (g - min3(c)) / max(g, 1e-5), x = max(k - .6, 0.) / .4; // colours too pure for the screen, or nearly so, go back along the line to their own grey: with the negative red just cut off, deep blue panes became poster paint
  if (x > 0.) c = g + (c - g) * (.6 + .4 * x / (1. + x)) / k;
  return saturate(c);
}`;

const FRAG = /* glsl */`${COMMON} ${SCATTER} ${TONEMAP} ${HOLD}
uniform sampler2D uSrc, uBloom, uLocal; uniform float uBloomOn; uniform vec2 uLocalRange; uniform vec4 uRoom, uShoulder; uniform vec4 uLook, uFx, uTint; uniform mat3 uWhite; uniform vec2 uPx; in vec2 vUv; layout(location=0) out vec4 o; // uFx: x sharpen, y vignette, z aspect
vec3 S(vec2 d) { vec3 c = textureLod(uSrc, vUv + d * uPx, 0.).rgb * uExposure; return c / (1. + max3(c)); }
void main() {
  vec3 raw = textureLod(uSrc, vUv, 0.).rgb, e = raw * uExposure; e /= 1. + max3(e);
  // contrast-adaptive sharpening in compressed space: full strength on soft detail, none where it would ring
  vec3 b = S(vec2(0., -1.)), d = S(vec2(-1., 0.)), f = S(vec2(1., 0.)), h = S(vec2(0., 1.)); float lb = luma(b), ld = luma(d), le = luma(e), lf = luma(f), lh = luma(h), mn = min(le, min(min(lb, ld), min(lf, lh))), mx = max(le, max(max(lb, ld), max(lf, lh)));
  float amp = sqrt(saturate(min(mn, 1. - mx) / max(mx, 1e-4))), w = -amp * uFx.x * .2, ls = (le + w * (lb + ld + lf + lh)) / (1. + 4. * w); ls = clamp(ls, mn, mx); vec3 c = e * (ls / max(le, 1e-5)); c = min(c, vec3(.9995)); c /= max(1. - max3(c), 5e-4); c /= max(uExposure, 1e-9);
  if (uBloomOn > .5) c = c * (1. - scatterOf(raw)) + textureLod(uBloom, vUv, 0.).rgb;
  bool open = uLocalRange.x + uLocalRange.y > 0.; if (open || uRoom.x > 0.) { // local exposure, see exposure.js
    float t = luma(raw) * uExposure, g = 0.; vec4 ab = open ? textureLod(uLocal, vUv, 0.) : vec4(0.); if (open) g = clamp(ab.x * t / (t + .18) + ab.y, -uLocalRange.y, uLocalRange.x);
    if (uRoom.x > 0.) { float m = uRoom.y < 0. ? saturate(ab.z * t / (t + 1.) + ab.w) : 0., l = log2(max(t, 1e-4)), held = open && uBurn.w > 0. ? clamp(ab.z * hold(l) + ab.w, -uBurn.z, .5) : 0., h = max((l += held) - uShoulder.x, 0.), s = max(uShoulder.z - l, 0.); g = mix(g, mix(held + (uShoulder.y - 1.) * h * h / (h + .5) + uShoulder.w * s * s / (s + .5), uRoom.y, m), uRoom.x); }
    c *= exp2(g);
  }
  vec2 q = (vUv - .5) * vec2(uFx.z, 1.) / length(vec2(uFx.z, 1.)) * 2.; float v = 1. - uFx.y * pow(dot(q, q), 1.4);
  c = displayTransform(uWhite * (c * uExposure * v), uLook, uTint); o = vec4(dither8(linearToSrgb(c), gl_FragCoord.xy), 1.);
}`;

export const LOOKS = {
  day:  { look: [1.5, 1.15, .7, 1.05], gain: [.94, 1.01, 1.06], tint: [0, 0, .002, 0] },    // sun above 14 degrees: deep shade, crisp edges, white walls below white; at high sun the gain is gone and the balance follows the light, see white.js
  low:  { look: [1.3, 1.25, .55, 1.05], gain: [.94, 1.01, 1.06], tint: [0, 0, .002, 0] },   // sun below 5 degrees: stays golden, the shade stays open
  dusk: { look: [1.27, 1.34, .55, 1.05], gain: [1, 1, 1], tint: [-.003, 0, .006, .4] },
  room: { look: [1.25, 1.18, .4, 1.05], tint: [0, 0, 0, .4] },                             // offices and shops, day and night: the balance comes from the light of the room, see white.js; lamps reach white and keep a breath of their colour
  hall: { look: [1.3, 1.28, .35, 1.05], tint: [0, 0, 0, .4] },                              // lobby and halls: the richer colours of the brochure
};
export function createGrade(gfx) {
  const m = gfx.material('grade', FRAG, { uSrc: { value: null }, uBloom: { value: null }, uBloomOn: { value: 0 }, uLocal: { value: null }, uLocalRange: { value: new THREE.Vector2() }, uRoom: { value: new THREE.Vector4() }, uShoulder: { value: new THREE.Vector4() }, uLook: { value: new THREE.Vector4() }, uFx: { value: new THREE.Vector4(.7, .1, 1.78, 0) }, uWhite: { value: new Float32Array(9) }, uTint: { value: new THREE.Vector4() }, uPx: { value: new THREE.Vector2() }, uBurn: { value: new THREE.Vector4() }, uScatter: gfx.bloomScatter });
  let T, elevation = null; gfx.ctx.events?.addEventListener('sun', e => { elevation = e.detail?.elevation ?? null; }); const mix = (a, b, t) => a + (b - a) * t, gain = [1, 1, 1], white = createWhite(gfx.ctx);
  const self = {
    sharpen: .7, vignette: .1, looks: LOOKS, /** white balance outside and inside, see white.js */ white, uniforms: m.uniforms, /** null = follow the sun, 0 = day … 1 = blue hour */ dusk: null, /** share of the look of the high sun in this frame, the rest is low sun or evening */ high: 0,
    resize(w, h, targets) { T = targets; m.uniforms.uPx.value.set(1 / w, 1 / h); m.uniforms.uFx.value.z = w / h; },
    /** white balance and look for the place of the camera and the hour; before exposure.render, which asks whether the camera stands in a room */
    balance(cut = false) {
      const u = m.uniforms, el = elevation ?? Math.asin(Math.min(1, Math.max(-1, G.uSunDir.value.y))) * 57.3 - (G.uSunE.value.x < 1e-3 ? 90 : 0), k = self.dusk ?? 1 - Math.min(1, Math.max(0, (el + 3) / 11)), q = Math.min(1, Math.max(0, (el - 5) / 9)), high = self.high = self.dusk === null ? q * q * (3 - 2 * q) : 1 - self.dusk, b = LOOKS.dusk, a = (key, i) => mix(LOOKS.low[key][i], LOOKS.day[key][i], high);
      for (let i = 0; i < 3; i++) gain[i] = mix(a('gain', i), b.gain[i], k); u.uWhite.value.set(white.update(el, gain, G.uCamPos.value, G.uDt.value, cut || gfx.ctx.deterministic));
      const r = LOOKS.room, h = LOOKS.hall, n = white.inside, c = white.common, L = i => mix(mix(a('look', i), b.look[i], k), mix(r.look[i], h.look[i], c), n), S = i => mix(mix(a('tint', i), b.tint[i], k), mix(r.tint[i], h.tint[i], c), n); u.uLook.value.set(L(0), L(1), L(2), L(3)); u.uTint.value.set(S(0), S(1), S(2), S(3));
    },
    render(src, target, local = null) {
      const u = m.uniforms; u.uFx.value.x = self.sharpen; u.uFx.value.y = self.vignette; u.uSrc.value = src.texture; u.uBloom.value = T.bloom ? T.bloom.texture : src.texture; u.uBloomOn.value = T.bloom ? 1 : 0; if (local?.result) { u.uLocal.value = local.result; u.uLocalRange.value.fromArray(local.range); } else { u.uLocal.value = src.texture; u.uLocalRange.value.set(0, 0); } if (local?.burnt) u.uBurn.value.copy(local.burnt); else u.uBurn.value.set(0, 0, 0, 0); if (local) { u.uRoom.value.copy(local.state); u.uShoulder.value.fromArray(local.room); } else u.uRoom.value.set(0, 0, 0, 0); m.uniformsNeedUpdate = true; gfx.draw(m, target);
    },
  };
  return self;
}
