// Glare. A small fraction of every pixel's light is scattered (more for sources above display white: LED lines, lamps, the sun, glints) through a
// pyramid whose level weights follow the ~1/r^2.4 fall-off of a clean camera lens. The composite removes exactly the light that was scattered, so
// black levels stay black: nothing glows unless it is really brighter than its surroundings. The scattered energy is measured before the temporal
// resolve compresses highlights (history.textures[1].g), so an LED line thinner than a pixel glows with its true power.
import * as THREE from 'three';
import { COMMON } from './glsl/common.glsl.js';

/** fraction of a pixel's radiance that ends up in the glare; shared with grade.js. uScatter: x base, y extra for emitters, z/w exposure range of the ramp */
export const SCATTER = /* glsl */`uniform vec4 uScatter; float scatterOf(vec3 c) { float m = max3(c) * uExposure; return uScatter.x + uScatter.y * smoothstep(uScatter.z, uScatter.w, m); }
/** luminance of that light; far above display white it grows with the power .35 only: a bare lamp glows, it does not flood the picture */
uniform float uGlareCap; float glareOf(vec3 c) { float l = luma(c), k = l * uExposure / uGlareCap; return scatterOf(c) * (k > 1. ? l * pow(k, -.65) : l); }`;

export function createBloom(gfx) {
  let T, D = [], U = []; const scatter = gfx.bloomScatter = { value: new THREE.Vector4(.012, .11, 1.2, 9) }, cap = gfx.glareCap = { value: 14 }, V2 = () => ({ value: new THREE.Vector2() });
  // 13-tap (Jimenez) half-size filter; the first pass weights each 2x2 group by 1/(1+luma) so single hot pixels cannot flicker
  const TAPS = /* glsl */`uniform sampler2D uSrc; uniform vec2 uPx; in vec2 vUv; layout(location=0) out vec4 o;
    vec3 src(float x, float y) { vec3 c = textureLod(uSrc, vUv + vec2(x, y) * uPx, 0.).rgb; return PICK(c); }`;
  const BODY = /* glsl */`void main() { vec3 a = src(-2., 2.), b = src(0., 2.), c = src(2., 2.), d = src(-2., 0.), e = src(0., 0.), f = src(2., 0.), h = src(-2., -2.), i = src(0., -2.), j = src(2., -2.), k = src(-1., 1.), l = src(1., 1.), m = src(-1., -1.), n = src(1., -1.); vec4 s = grp(k, l, m, n, .5) + grp(a, b, d, e, .125) + grp(b, c, e, f, .125) + grp(d, e, h, i, .125) + grp(e, f, i, j, .125); o = vec4(max(s.rgb / s.w, vec3(0.)), 1.); }`;
  const first = gfx.material('bloom-pick', `${COMMON} ${SCATTER} uniform sampler2D uAux; uniform int uHasAux;\n#define PICK\n${TAPS.replace('return PICK(c);', 'float l = luma(c), g = uHasAux == 1 ? textureLod(uAux, vUv + vec2(x, y) * uPx, 0.).g : glareOf(c); return l < 1e6 ? c * min(g / max(l, 1e-7), 1.5) : vec3(0.);')} vec4 grp(vec3 a, vec3 b, vec3 c, vec3 d, float w) { vec3 s = (a + b + c + d) * .25; float k = w / (1. + .5 * luma(s) * uExposure); return vec4(s * k, k); } ${BODY}`, { uSrc: { value: null }, uAux: { value: null }, uHasAux: { value: 1 }, uPx: V2(), uScatter: scatter, uGlareCap: cap });
  const down = gfx.material('bloom-down', `${COMMON}\n#define PICK\n${TAPS} vec4 grp(vec3 a, vec3 b, vec3 c, vec3 d, float w) { return vec4((a + b + c + d) * .25 * w, w); } ${BODY}`, { uSrc: { value: null }, uPx: V2() });
  // 3x3 tent up-sampling, adds the (weighted) finer level
  const up = gfx.material('bloom-up', `${COMMON} uniform sampler2D uSrc, uAdd; uniform vec2 uPx, uW; in vec2 vUv; layout(location=0) out vec4 o;
    void main() { vec3 s = vec3(0.); for (int y = -1; y <= 1; y++) for (int x = -1; x <= 1; x++) s += textureLod(uSrc, vUv + vec2(x, y) * uPx, 0.).rgb * float((2 - abs(x)) * (2 - abs(y))); o = vec4(textureLod(uAdd, vUv, 0.).rgb * uW.x + s / 16. * uW.y, 1.); }`, { uSrc: { value: null }, uAdd: { value: null }, uPx: V2(), uW: V2() });
  const self = {
    scatter: scatter.value, cap, /** share of an emitter's light that is scattered, and energy ratio of successive octaves (< 1 = tighter glow), each [in the open, in a room]: in a room lamps are near and large, there the glow stays close to their rim */ extra: [.11, .06], falloff: [.74, .66], levels: () => D,
    resize(w, h, targets) {
      T = targets; for (const t of [...D, ...U]) t.dispose(); D = []; U = []; const n = Math.max(3, Math.min(8, Math.round(Math.log2(h / 8.4))));
      for (let i = 1; i <= n; i++) { const a = Math.max(2, Math.ceil(w / (1 << i))), b = Math.max(2, Math.ceil(h / (1 << i))); D.push(gfx.target(a, b, { name: 'bloomD' + i })); if (i < n) U.push(gfx.target(a, b, { name: 'bloomU' + i })); } T.bloom = null;
    },
    lost() { for (const t of [...D, ...U]) t.dispose(); D = []; U = []; },
    render(src, on) {
      T.bloom = null; if (!on) return; let s = src; const n = D.length, room = gfx.ctx.pipeline?.grade?.white?.inside ?? 0, by = v => v[0] + (v[1] - v[0]) * room, fall = by(self.falloff); scatter.value.y = by(self.extra);
      for (let i = 0; i < n; i++) { const m = i ? down : first, u = m.uniforms; u.uSrc.value = s.texture; if (!i) { const aux = src.textures?.[1]; u.uAux.value = aux || s.texture; u.uHasAux.value = aux ? 1 : 0; } u.uPx.value.set(1 / s.width, 1 / s.height); m.uniformsNeedUpdate = true; gfx.draw(m, D[i]); s = D[i]; }
      let total = 0; for (let i = 0; i < n; i++) total += Math.pow(fall, i);
      for (let i = n - 2; i >= 0; i--) { const u = up.uniforms; u.uSrc.value = s.texture; u.uAdd.value = D[i].texture; u.uPx.value.set(1 / s.width, 1 / s.height); u.uW.value.set(Math.pow(fall, i) / total, i === n - 2 ? Math.pow(fall, n - 1) / total : 1); up.uniformsNeedUpdate = true; gfx.draw(up, U[i]); s = U[i]; }
      T.bloom = s;
    },
  };
  return self;
}
