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

/** Phones: the same glare in 8 small passes instead of 15, none of them larger than a quarter of the screen each way.
 *  The light is taken from the picture before the resolve: every pixel of the first level holds the mean of 4 x 4, so an LED line thinner than a pixel keeps its power. Such a line meets more pixels in one frame than in the next; the first level
 *  is averaged over a few frames and carried along with the camera, which takes the flicker out. All levels are enlarged and added up in one pass (cubic B-spline, four look-ups per level) */
export function createBloomLite(gfx) {
  const N = 7, scatter = gfx.bloomScatter = { value: new THREE.Vector4(.012, .11, 1.2, 9) }, cap = gfx.glareCap = { value: 14 }, tex = () => ({ value: null }), V2 = () => ({ value: new THREE.Vector2() }); let T, D = [], old = null, out = null, n = 0, share = 1 /* of the glare: it comes in slowly when its programs were not there for the first picture */;
  const pick = gfx.material('glare-pick', `${COMMON} ${SCATTER} uniform sampler2D uSrc, uOld; uniform vec2 uPx; uniform float uNew; in vec2 vUv; layout(location=0) out vec4 o; // alpha: 1 / distance of the nearest thing here, negative: a thing that drives
    void main() { vec3 s = vec3(0.); float goes = 0., near = 1e-5; vec2 size = vec2(textureSize(uOld, 0)), at = vUv; // a light goes with the nearest thing beside it: a lit edge in front of the sky moves with the house
      for (int i = 0; i < 12; i++) { int k = i > 3 ? i + 1 : i; vec2 p = i < 8 ? vUv + vec2(k % 3 - 1, k / 3 - 1) / size : vUv + (vec2(i & 1, (i >> 1) & 1) * 2. - 1.) * uPx; float q = textureLod(uSceneDepth, p, 0.).r * uZ.z + uZ.w; if (q > near) { near = q; at = p; }
        if (i > 7) { vec4 v = textureLod(uSrc, p, 0.); float l = luma(v.rgb); if (l < 1e6) s += v.rgb * min(glareOf(v.rgb) / max(l, 1e-7), 1.5); goes = max(goes, step(v.a, -.01)); } } s *= .25;
      if (uNew < 1.) { vec3 ray = worldFromDepth(at, textureLod(uSceneDepth, at, 0.).r) - uCamPos; vec4 p = uPrevViewProj * vec4(ray, 0.) + uPrevViewProj * vec4(uCamPos, 1.); vec2 h = p.xy / p.w * .5 + .5 + vUv - at;
        if (p.w > 0. && all(greaterThan(h, vec2(0.))) && all(lessThan(h, vec2(1.)))) { float was = texelFetch(uOld, ivec2(h * size), 0).a, gone = step(1.2 / p.w + 2e-4, abs(was)); /* something nearer stood here and has moved on: its light must not stay behind, neither in the sky nor, after a car, on the road */ s = mix(textureLod(uOld, h, 0.).rgb, s, max(uNew, max(gone, max(goes, step(was, 0.))))); } }
      o = vec4(max(s, vec3(0.)), goes > .5 ? -near : near); }`, { uSrc: tex(), uOld: tex(), uPx: V2(), uNew: { value: 1 }, uScatter: scatter, uGlareCap: cap });
  const down = gfx.material('glare-down', `${COMMON} uniform sampler2D uSrc; uniform vec2 uPx; in vec2 vUv; layout(location=0) out vec4 o; vec3 at(float x, float y) { return textureLod(uSrc, vUv + vec2(x, y) * uPx, 0.).rgb; }
    void main() { vec3 a = at(-2., 2.), b = at(0., 2.), c = at(2., 2.), d = at(-2., 0.), e = at(0., 0.), f = at(2., 0.), h = at(-2., -2.), i = at(0., -2.), j = at(2., -2.); o = vec4((at(-1., 1.) + at(1., 1.) + at(-1., -1.) + at(1., -1.)) * .125 + e * .125 + (b + d + f + i) * .0625 + (a + c + h + j) * .03125, 1.); }`, { uSrc: tex(), uPx: V2() });
  const NAMES = Array.from({ length: N }, (_, i) => 'uL' + i), sum = gfx.material('glare-sum', `${COMMON} uniform sampler2D ${NAMES.join(', ')}; uniform float uW[${N}]; in vec2 vUv; layout(location=0) out vec4 o;
    vec3 cubic(sampler2D t) { vec2 s = vec2(textureSize(t, 0)), p = vUv * s - .5, i = floor(p), f = p - i, g = 1. - f, w0 = g * g * g / 6., w1 = 2. / 3. - f * f * (2. - f) * .5, w3 = f * f * f / 6., w2 = 1. - w0 - w1 - w3, a = w0 + w1, b = w2 + w3, x = (i - .5 + w1 / a) / s, y = (i + 1.5 + w3 / b) / s;
      return (textureLod(t, x, 0.).rgb * a.x + textureLod(t, vec2(y.x, x.y), 0.).rgb * b.x) * a.y + (textureLod(t, vec2(x.x, y.y), 0.).rgb * a.x + textureLod(t, y, 0.).rgb * b.x) * b.y; }
    void main() { vec3 s = textureLod(uL0, vUv, 0.).rgb * uW[0]; ${NAMES.slice(1).map((u, i) => `if (uW[${i + 1}] > 0.) s += cubic(${u}) * uW[${i + 1}];`).join(' ')} o = vec4(s, 1.); }`, { ...Object.fromEntries(NAMES.map(u => [u, tex()])), uW: { value: new Float32Array(N) } });
  const free = () => { for (const t of D) t.dispose(); old?.dispose(); out?.dispose(); D = []; old = out = null; }, self = {
    scatter: scatter.value, cap, /** see createBloom */ extra: [.11, .06], falloff: [.74, .66], levels: () => D, /** share of a new frame while the view moves */ quick: .25,
    resize(w, h, targets) {
      T = targets; T.bloom = null; const a = Math.max(2, Math.ceil(w / 4)), b = Math.max(2, Math.ceil(h / 4)), k = Math.max(3, Math.min(N, Math.round(Math.log2(h / 8.4)) - 1)); if (D.length === k && D[0].width === a && D[0].height === b) return;
      free(); n = 0; for (let i = 0; i < k; i++) D.push(gfx.target(Math.max(2, Math.ceil(w / (4 << i))), Math.max(2, Math.ceil(h / (4 << i))), { name: 'glare' + i })); old = gfx.target(a, b, { name: 'glareOld' }); out = gfx.target(a, b, { name: 'glareSum' });
    },
    lost: free,
    /** raw: the picture before the resolve, with its depth in uSceneDepth; still: frames at rest, -1 = start anew. Without it a finished picture is taken as it is */
    render(src, on, raw = null, still = -1) {
      T.bloom = null; if (!on) { n = 0; return; } if (!gfx.there(/^glare-/)) { n = share = 0; return; } share = gfx.ctx.deterministic ? 1 : Math.min(1, share + .05); const s = raw || src, k = D.length, room = gfx.ctx.pipeline?.grade?.white?.inside ?? 0, by = v => v[0] + (v[1] - v[0]) * room, fall = by(self.falloff); scatter.value.y = by(self.extra); n = raw && still >= 0 ? n + 1 : 1;
      { const t = D[0]; D[0] = old; old = t; const u = pick.uniforms; u.uSrc.value = s.texture; u.uOld.value = old.texture; u.uPx.value.set(1 / s.width, 1 / s.height); u.uNew.value = n < 2 ? 1 : Math.max(1 / n, still > 0 ? 1 / Math.min(still + 1 / self.quick, 32) : self.quick); pick.uniformsNeedUpdate = true; gfx.draw(pick, D[0]); }
      for (let i = 1; i < k; i++) { const u = down.uniforms; u.uSrc.value = D[i - 1].texture; u.uPx.value.set(1 / D[i - 1].width, 1 / D[i - 1].height); down.uniformsNeedUpdate = true; gfx.draw(down, D[i]); }
      let total = 0; for (let i = 0; i <= k; i++) total += Math.pow(fall, i); const u = sum.uniforms; for (let i = 0; i < N; i++) { u.uW.value[i] = i >= k ? 0 : (i ? Math.pow(fall, i + 1) : 1 + fall) / total * share; u[NAMES[i]].value = D[Math.min(i, k - 1)].texture; } sum.uniformsNeedUpdate = true; gfx.draw(sum, out); T.bloom = out; // the first level stands for the half and the quarter of createBloom
    },
  };
  return self;
}
