// Edge smoothing over time for phones: the resolve of taa.js without its second picture. One target of the size of the screen, about 30 look-ups instead of 45, no depth pass and no occlusion pass before it.
// What it keeps: sub-pixel offsets, exact sums while the view rests (up to 64 samples), cubic history in the compressed space, clipping to the neighbourhood, things that drive are followed (uWays), the short memory for leaves, the gain of
// the view through the windows. What it leaves out: the memory of how much a pixel flickers and of how near its surface was. That is there for bars thinner than a drawn pixel, and here every pixel of the screen is drawn.
// Alpha of the picture (glsl/lite.glsl.js): 1 at rest, between 0 and 1 short memory, -n: row n of a thing that moves. Alpha of the history: how many samples it holds.
import * as THREE from 'three';
import { COMMON } from './glsl/common.glsl.js';
import { BEYOND } from './exposure.js';
import { createWays } from './taa.js';

const FRAG = /* glsl */`${COMMON}${BEYOND}
uniform sampler2D uCur, uHist; uniform highp sampler2D uWays; uniform vec4 uIn, uOut, uSpan; uniform float uMemory, uStep; // uSpan: x 0 moving | 1 at rest | 2 plain average (lens), y start anew, z most samples while moving, w output / input size
in vec2 vUv; layout(location=0) out vec4 o;
vec3 toY(vec3 c) { return vec3(dot(c, vec3(.25, .5, .25)), .5 * (c.x - c.z), dot(c, vec3(-.25, .5, -.25))); }
vec3 toC(vec3 y) { float t = y.x - y.z; return vec3(t + y.y, y.x + y.z, t - y.y); }
vec3 press(vec3 c) { return c / (1. + .5 * max3(c) * uExposure); }
vec3 release_(vec3 y) { vec3 c = max(toC(y), vec3(0.)); return c / max(1. - .5 * max3(c) * uExposure, 2e-3); }
vec3 H(ivec2 p) { return press(texelFetch(uHist, clamp(p, ivec2(0), ivec2(uOut.xy) - 1), 0).rgb); }
/** cubic between 12 texels; each is compressed first, or bright edges would creep outwards from frame to frame */
vec3 history(vec2 uv) {
  vec2 p = uv * uOut.xy - .5, f = fract(p), g = 1. - f; ivec2 q = ivec2(floor(p)); const float A = -.6; vec2 w0 = A * f * g * g, w1 = ((A + 2.) * f - (A + 3.)) * f * f + 1., w2 = ((A + 2.) * g - (A + 3.)) * g * g + 1., w3 = A * g * f * f;
  vec3 a = H(q), b = H(q + ivec2(1, 0)), c = H(q + ivec2(0, 1)), d = H(q + ivec2(1, 1)), s = (a * w1.x + b * w2.x) * w1.y + (c * w1.x + d * w2.x) * w2.y;
  s += (H(q + ivec2(0, -1)) * w1.x + H(q + ivec2(1, -1)) * w2.x) * w0.y + (H(q + ivec2(0, 2)) * w1.x + H(q + ivec2(1, 2)) * w2.x) * w3.y + (H(q + ivec2(-1, 0)) * w1.y + H(q + ivec2(-1, 1)) * w2.y) * w0.x + (H(q + ivec2(2, 0)) * w1.y + H(q + ivec2(2, 1)) * w2.y) * w3.x;
  s /= 1. - (w0.x + w3.x) * (w0.y + w3.y); vec3 lo = min(min(a, b), min(c, d)), hi = max(max(a, b), max(c, d)), r = (hi - lo) * .3; return toY(clamp(s, max(lo - r, vec3(0.)), hi + r));
}
void main() {
  vec2 s = vUv * uIn.xy + uJitter; ivec2 c0 = ivec2(floor(s)), lim = ivec2(uIn.xy) - 1, bp = clamp(c0, ivec2(0), lim); vec3 sum = vec3(0.), m1 = vec3(0.), m2 = vec3(0.), mn = vec3(1e9), mx = vec3(-1e9); float W = 0., wm = 0., near = -1., resp = 1., va = 1.;
  for (int y = -1; y <= 1; y++) for (int x = -1; x <= 1; x++) {
    ivec2 p = clamp(c0 + ivec2(x, y), ivec2(0), lim); vec4 v = texelFetch(uCur, p, 0); if (!(v.r + v.g + v.b < 1e6)) v.rgb = vec3(0.); vec3 c = toY(press(v.rgb)); vec2 d = (vec2(p) + .5 - s) * uSpan.w; float k = exp(-2.5 * dot(d, d)), g = x == 0 && y == 0 ? 1.5 : x == 0 || y == 0 ? 1. : .6;
    sum += c * k; W += k; m1 += c * g; m2 += c * c * g; wm += g; mn = min(mn, c); mx = max(mx, c); if (v.a >= 0.) resp = min(resp, v.a); float q = texelFetch(uSceneDepth, p, 0).r * uZ.z + uZ.w; if (q > near) { near = q; bp = p; va = v.a; }
  }
  vec3 cur = sum / max(W, 1e-5); m1 /= wm; vec3 sd = sqrt(max(m2 / wm - m1 * m1, 0.)); int way = va < -.5 ? min(int(.5 - va), 254) : 0; float go = way > 0 ? texelFetch(uWays, ivec2(3, way), 0).x : 0., mode = go > 0. ? 0. : uSpan.x, still = min(mode, 1.);
  vec2 uvb = (vec2(bp) + .5) * uIn.zw; vec3 ray = worldFromDepth(uvb, texelFetch(uSceneDepth, bp, 0).r) - uCamPos; vec4 pb = uPrevViewProj * vec4(uCamPos, 1.), pc = uPrevViewProj * vec4(ray, 0.) + pb;
  if (go > 0.) { vec4 q = vec4(ray, 1.); pc = uPrevViewProj * vec4(dot(texelFetch(uWays, ivec2(0, way), 0), q), dot(texelFetch(uWays, ivec2(1, way), 0), q), dot(texelFetch(uWays, ivec2(2, way), 0), q), 0.) + pb; }
  vec2 mv = pc.xy / pc.w * .5 + .5 - (uvb - uJitter * uIn.zw), h = vUv + mv; if (uSpan.y > .5 || go > 1.5 || pc.w <= 0. || any(lessThan(h, vec2(0.))) || any(greaterThan(h, vec2(1.)))) { o = vec4(release_(mix(cur, m1, .3)), W); return; }
  vec3 his; float n; if (still > .5) { vec4 q = texelFetch(uHist, ivec2(gl_FragCoord.xy), 0); his = toY(press(q.rgb)); n = q.a; } else { his = history(h); n = textureLod(uHist, h, 0.).a; }
  if (uStep != 1. && !here(uCamPos + ray)) { his = toY(press(release_(his) * uStep)); n = min(n, 16.); } // the eye adapts: the view through the windows follows
  if (uMemory < 100.) n = min(n, uMemory); float live = clamp(1. - resp, 0., 1.), speed = length(mv * uOut.xy); vec3 r = sd * (mix(1.15, 2.6, still) * mix(1., .8, live)) + 4e-4, lo = max(m1 - r, mn - .02 * still), hi = min(m1 + r, mx + .02 * still), cc = .5 * (hi + lo), e = .5 * (hi - lo) + 1e-5, dv = his - cc, cl = mode > 1.5 ? his : cc + dv / max(max3(abs(dv / e)), 1.);
  n *= 1. - .8 * saturate(length(his - cl) * 6. / (.25 + cl.x)); float most = mode > 1.5 ? uSpan.z : mix(mix(mix(uSpan.z, uSpan.z * .6, saturate(speed)), 64., still), mix(1., 5., resp), live); n = min(n, most); // clipped history counts less
  cur = mix(m1, cur, saturate(.6 + n)); o = vec4(release_(mix(cl, cur, W / (n + W))), n + W);
}`;

/** the same interface as createTAA() of taa.js */
export function createTAALite(gfx) {
  const ways = createWays(); if (gfx.ways) gfx.ways.value = ways.uniform.value;
  const V4 = () => ({ value: new THREE.Vector4() }), m = gfx.material('taa', FRAG, { uCur: { value: null }, uHist: { value: null }, uIn: V4(), uOut: V4(), uSpan: V4(), uMemory: { value: 1e3 }, uStep: { value: 1 }, uWays: ways.uniform });
  const plain = gfx.material('taa-off', `${COMMON} uniform sampler2D uCur; in vec2 vUv; layout(location=0) out vec4 o; void main() { o = vec4(max(textureLod(uCur, vUv, 0.).rgb, vec3(0.)), 1.); }`, { uCur: { value: null } });
  let T, a = null, b = null, phases = 8; const on = gfx.ctx.params?.get('taa') !== '0', make = (w, h, i) => gfx.target(w, h, { name: 'history' + i });
  const self = {
    enabled: on, maxMoving: 10, jitterIndex: (still, frame) => (still > 1 ? still % 64 : frame % phases),
    resize(iw, ih, ow, oh, targets) {
      T = targets; if (!a || a.width !== ow || a.height !== oh) { a?.dispose(); b?.dispose(); a = make(ow, oh, 0); b = make(ow, oh, 1); }
      m.uniforms.uIn.value.set(iw, ih, 1 / iw, 1 / ih); m.uniforms.uOut.value.set(ow, oh, 1 / ow, 1 / oh); phases = Math.min(32, Math.ceil(8 * (ow / iw) * (oh / ih))); T.history = b; T.output = a;
    },
    follow() { ways.update(gfx.ctx.instancer?.moves, gfx.ctx.G.uCamPos.value, false); },
    lost() { a?.dispose(); b?.dispose(); a = b = null; },
    render(still, first, lens = 0, on = self.enabled, memory = 1e3, mask = null, step = 1) {
      const t = a; a = b; b = t; const mt = on ? m : plain, u = mt.uniforms; u.uCur.value = T.hdr.texture;
      if (on) { u.uHist.value = b.texture; u.uMemory.value = memory; u.uStep.value = Math.abs(step - 1) > 1e-4 ? step : 1; u.uSpan.value.set(lens ? 2 : still > 0 ? 1 : 0, first ? 1 : 0, lens ? Math.max(.5, lens - 1) : self.maxMoving, u.uOut.value.x / u.uIn.value.x); }
      mt.uniformsNeedUpdate = true; gfx.draw(mt, a); T.output = a; T.history = b;
    },
  };
  return self;
}
