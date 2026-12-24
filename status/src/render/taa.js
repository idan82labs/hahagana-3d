// Temporal anti-aliasing and up-sampling to display resolution.
// - Halton(2,3) sub-pixel jitter; every input sample is splatted with a Gaussian of 0.47 output pixels, weights are accumulated exactly, so a
//   still camera converges to a true super-sampled image (up to 128 samples, no clipping of valid history).
// - Moving camera: closest-depth motion, 5-tap Catmull-Rom history, variance clipping in YCoCg. The clip box is widened by the *temporal* standard
//   deviation of each pixel: a mullion thinner than a pixel is hit only in some frames, its history must not be thrown away in the others.
// - Compressed blending (c / (1 + k max(c))) keeps LED edges smooth, k < 1 keeps enough energy in thin emitters for bloom.
// - Responsive: prepass flags (foliage, vehicles) and hdr.a < 1 (moving reflections) shorten the history.
import * as THREE from 'three';
import { G } from './globals.js';
import { COMMON } from './glsl/common.glsl.js';

const FRAG = /* glsl */`${COMMON}
uniform sampler2D uCur, uHist, uHist2; uniform vec4 uIn, uOut, uPar, uTune; // uPar: x still, y reset, z max samples, w output/input ratio; uTune: x k, y spatial gamma, z temporal gamma, w -
in vec2 vUv; layout(location=0) out vec4 o; layout(location=1) out vec4 o2; // o: rgb radiance, a accumulated weight; o2: r mean, g mean square of encoded luma, b dynamic flag
vec3 toY(vec3 c) { return vec3(dot(c, vec3(.25, .5, .25)), dot(c, vec3(.5, 0., -.5)), dot(c, vec3(-.25, .5, -.25))); }
vec3 toC(vec3 y) { float t = y.x - y.z; return vec3(t + y.y, y.x + y.z, t - y.y); }
vec3 enc(vec3 c) { c = (c.x + c.y + c.z < 1e6) ? clamp(c, 0., 3e4) : vec3(0.); return toY(c / (1. + uTune.x * max3(c) * uExposure)); }
vec3 dec(vec3 y) { vec3 c = max(toC(y), vec3(0.)); return c / max(1. - uTune.x * max3(c) * uExposure, 2e-3); }
vec3 history(vec2 uv) { // Catmull-Rom, 5 bilinear taps
  vec2 p = uv * uOut.xy, c = floor(p - .5) + .5, f = p - c, w0 = f * (-.5 + f * (1. - .5 * f)), w1 = 1. + f * f * (-2.5 + 1.5 * f), w2 = f * (.5 + f * (2. - 1.5 * f)), w3 = f * f * (-.5 + .5 * f), w12 = w1 + w2, t0 = (c - 1.) * uOut.zw, t3 = (c + 2.) * uOut.zw, t12 = (c + w2 / w12) * uOut.zw;
  float a = w12.x * w0.y, b = w0.x * w12.y, d = w12.x * w12.y, e = w3.x * w12.y, g = w12.x * w3.y;
  return (enc(textureLod(uHist, vec2(t12.x, t0.y), 0.).rgb) * a + enc(textureLod(uHist, vec2(t0.x, t12.y), 0.).rgb) * b + enc(textureLod(uHist, t12, 0.).rgb) * d + enc(textureLod(uHist, vec2(t3.x, t12.y), 0.).rgb) * e + enc(textureLod(uHist, vec2(t12.x, t3.y), 0.).rgb) * g) / (a + b + d + e + g);
}
void main() {
  vec2 s = vUv * uIn.xy + uJitter; ivec2 c0 = ivec2(floor(s)), lim = ivec2(uIn.xy) - 1, bp = c0; // position of this output pixel in the jittered input
  vec3 sum = vec3(0.), m1 = vec3(0.), m2 = vec3(0.), mn = vec3(1e9), mx = vec3(-1e9); float W = 0., best = -1., dyn = 0., wm = 0., resp = 1.;
  for (int y = -1; y <= 1; y++) for (int x = -1; x <= 1; x++) {
    ivec2 p = clamp(c0 + ivec2(x, y), ivec2(0), lim); vec4 v = texelFetch(uCur, p, 0); vec3 c = enc(v.rgb); vec2 d = (vec2(p) + .5 - s) * uPar.w; float k = exp(-2.29 * dot(d, d)); sum += c * k; W += k;
    float g = (x == 0 || y == 0) ? (x == 0 && y == 0 ? 1.5 : 1.) : .6; m1 += c * g; m2 += c * c * g; wm += g; mn = min(mn, c); mx = max(mx, c); resp = min(resp, v.a);
    float z = texelFetch(uSceneDepth, p, 0).r, q = uClipFar < .5 ? z : 1. - z; if (q > best) { best = q; bp = p; } dyn = max(dyn, texelFetch(uSceneNormal, p, 0).a);
  }
  vec3 cur = sum / max(W, 1e-5); m1 /= wm; vec3 sd = sqrt(max(m2 / wm - m1 * m1, 0.));
  vec2 uvb = (vec2(bp) + .5) * uIn.zw; vec4 pc = uPrevViewProj * vec4(worldFromDepth(uvb, texelFetch(uSceneDepth, bp, 0).r), 1.); vec2 mv = pc.xy / pc.w * .5 + .5 - (uvb - uJitter * uIn.zw), h = vUv + mv;
  float still = uPar.x; if (uPar.y > .5 || pc.w <= 0. || any(lessThan(h, vec2(0.))) || any(greaterThan(h, vec2(1.)))) { o = vec4(dec(cur), W); o2 = vec4(m1.x, m2.x / wm, dyn, 1.); return; }
  vec4 hv, h2; vec3 his; if (still > .5) { hv = texelFetch(uHist, ivec2(gl_FragCoord.xy), 0); h2 = texelFetch(uHist2, ivec2(gl_FragCoord.xy), 0); his = enc(hv.rgb); } else { hv = textureLod(uHist, h, 0.); h2 = textureLod(uHist2, h, 0.); his = history(h); }
  float n = hv.a, live = max(max(dyn, h2.b * .9), 1. - resp), st = sqrt(max(h2.g - h2.r * h2.r, 0.)); // temporal deviation of this surface point
  float gs = mix(uTune.y, 2.5, still) * mix(1., .8, live), gt = mix(uTune.z, 3., still) * (1. - live); vec3 r = sd * gs + vec3(1., .6, .6) * st * gt + 4e-4;
  vec3 lo = max(m1 - r, mn - vec3(1., .6, .6) * st * gt - .02 * still), hi = min(m1 + r, mx + vec3(1., .6, .6) * st * gt + .02 * still); vec3 cc = .5 * (hi + lo), e = .5 * (hi - lo) + 1e-5, dv = his - cc, u = abs(dv / e); float k = max(max3(u), 1.); vec3 cl = cc + dv / k;
  float lost = saturate(length(his - cl) * 6.); n *= 1. - .8 * lost;                                        // clipped history counts less
  float speed = length(mv * uOut.xy), nmax = mix(mix(uPar.z, uPar.z * .45, saturate(speed / 24.)), 128., still); nmax = mix(nmax, 5., live); n = min(n, nmax);
  float a = W / (n + W); o = vec4(dec(mix(cl, cur, a)), n + W);
  float am = max(1. / (n + 1.), .06); o2 = vec4(mix(h2.r, cur.x, am), mix(h2.g, cur.x * cur.x, am), max(dyn, h2.b * .8 - .05), 1.);
}`;

export function createTAA(gfx) {
  const V4 = () => ({ value: new THREE.Vector4() }), m = gfx.material('taa', FRAG, { uCur: { value: null }, uHist: { value: null }, uHist2: { value: null }, uIn: V4(), uOut: V4(), uPar: V4(), uTune: { value: new THREE.Vector4(.25, 1.1, .8, 0) } });
  const plain = gfx.material('taa-off', `${COMMON} uniform sampler2D uCur; in vec2 vUv; layout(location=0) out vec4 o; layout(location=1) out vec4 o2; void main() { o = vec4(max(textureLod(uCur, vUv, 0.).rgb, vec3(0.)), 1.); o2 = vec4(0.); }`, { uCur: { value: null } });
  let T, a = null, b = null, phases = 8; const on = gfx.ctx.params?.get('taa') !== '0';
  const make = (w, h, i) => { const t = gfx.target(w, h, { count: 2, name: 'history' + i }); t.textures[1].type = gfx.HDR; return t; };
  const self = {
    enabled: on, tune: m.uniforms.uTune.value, maxMoving: 18, maxStill: 64,
    /** index into the Halton sequence: a long one while the camera rests, a short cycle while it moves */
    jitterIndex: (still, frame) => (still > 0 ? still % 64 : frame % phases),
    resize(iw, ih, ow, oh, targets) {
      T = targets; if (!a || a.width !== ow || a.height !== oh) { a?.dispose(); b?.dispose(); a = make(ow, oh, 0); b = make(ow, oh, 1); }
      m.uniforms.uIn.value.set(iw, ih, 1 / iw, 1 / ih); m.uniforms.uOut.value.set(ow, oh, 1 / ow, 1 / oh); phases = Math.min(32, Math.ceil(8 * (ow / iw) * (oh / ih))); T.history = b; T.output = a;
    },
    render(still, first) {
      const t = a; a = b; b = t; const mt = self.enabled ? m : plain, u = mt.uniforms; u.uCur.value = T.hdr.texture;
      if (self.enabled) { u.uHist.value = b.textures[0]; u.uHist2.value = b.textures[1]; u.uPar.value.set(still > 0 ? 1 : 0, first ? 1 : 0, self.maxMoving, u.uOut.value.x / u.uIn.value.x); }
      mt.uniformsNeedUpdate = true; gfx.draw(mt, a); T.output = a; T.history = b;
    },
  };
  return self;
}
