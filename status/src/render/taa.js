// Temporal anti-aliasing and up-sampling to display resolution.
// - Halton(2,3) sub-pixel jitter; every input sample is splatted with a Gaussian of 0.45 output pixels, weights are accumulated exactly, so a
//   still camera converges to a true super-sampled image (up to 128 samples, no clipping of valid history).
// - Moving camera: closest-depth motion, cubic history without ringing, variance clipping in YCoCg. The clip box is widened by the *temporal* deviation of
//   each pixel: a mullion thinner than a pixel is hit only in some frames, its history must not be thrown away in the others. Where the background slides
//   behind the edge, the box is widened only towards the side of the edge (a bright bar may flicker up, not down): the bar stays, a lamp that passes behind it
//   leaves no trail. That side is measured where bar and background are both in sight and kept as the sign of the deviation.
// - Disocclusion: the history keeps the distance of the nearest surface within a pixel. When it is nearer than what the raster shows now, the previous
//   position of THAT surface on this pixel's ray is looked up. Found there: it still covers the pixel and the raster merely missed it (mullion, railing),
//   the history follows it and remembers it, for eight frames at most. Not found: it has moved off the pixel, its colour is dropped (no ghosts).
// - Something new in front (a file has arrived, another level of detail, a floor closes): when the whole neighbourhood is nearer than anything this pixel has
//   seen, the history belongs to what is behind it and is dropped, also while the camera rests.
// - Compressed blending (c / (1 + k max(c))) keeps LED edges smooth; the linear energy of emitters is accumulated separately for the bloom.
// - The light changes (another hour, lamps switched, the sky's share arriving some frames later): at edges the old light lies inside the clip box and would
//   stay for seconds as bright or dark outlines, so for these frames the history counts very little (uMemory; pipeline.js watches sun, sky and lamps).
// - Seen from a room, the view through the windows is held back by a gain in the scene (exposure.js). While the eye adapts, the history follows the gain (uStep).
// - Responsive: prepass flags (foliage, vehicles) and hdr.a < 1 (moving reflections) shorten the history.
// - Mirrors: hdr.a > 1 says that the pixel shows a mirror image, a - 1 metres away along the view ray (eye -> pane + pane -> object). The image of a flat
//   mirror is a static point at that distance, so its motion is exact; what covers what is still decided by the opaque depth.
import * as THREE from 'three';
import { COMMON } from './glsl/common.glsl.js';
import { SCATTER } from './bloom.js';

const FRAG = /* glsl */`${COMMON} ${SCATTER}
uniform sampler2D uCur, uHist, uHist2; uniform vec4 uIn, uOut, uPar, uTune, uHis; // uPar: x 0 moving | 1 still | 2 plain average (lens sampling), y reset, z max samples, w output/input ratio; uTune: x k, y spatial gamma, z temporal gamma, w kernel; uHis: x cubic sharpness, y z parallax (px) that ends the anti-flicker widening, w px that ends the history
uniform float uMemory, uStep; uniform sampler2D uMask; // frames that the history may count for while the light changes, else 1e3; change of the gain that holds back the view through the windows since the last frame, where uMask is 1 (exposure.js)
in vec2 vUv; layout(location=0) out vec4 o; layout(location=1) out vec4 o2; // o: rgb radiance, a accumulated weight; o2: r temporal variance of encoded luma, g linear glare energy, b dynamic flag (fraction) + frames since the raster last saw surface a (integer), a 1/distance of the nearest surface within a pixel
vec3 toY(vec3 c) { return vec3(dot(c, vec3(.25, .5, .25)), dot(c, vec3(.5, 0., -.5)), dot(c, vec3(-.25, .5, -.25))); }
vec3 toC(vec3 y) { float t = y.x - y.z; return vec3(t + y.y, y.x + y.z, t - y.y); }
vec3 safe(vec3 c) { return (c.x + c.y + c.z < 1e6) ? clamp(c, 0., 3e4) : vec3(0.); }
vec3 enc(vec3 c) { return toY(c / (1. + uTune.x * max3(c) * uExposure)); }
vec3 dec(vec3 y) { vec3 c = max(toC(y), vec3(0.)); return c / max(1. - uTune.x * max3(c) * uExposure, 2e-3); }
float hz(vec2 p) { return texelFetch(uHist2, clamp(ivec2(floor(p)), ivec2(0), ivec2(uOut.xy) - 1), 0).a; }
vec3 H(ivec2 p) { return enc(texelFetch(uHist, clamp(p, ivec2(0), ivec2(uOut.xy) - 1), 0).rgb); }
vec3 history(vec2 uv) { // cubic (x = -.5: Catmull-Rom) over 4x4 texels without the corners. Every texel goes into the compressed space first: filtered as radiance, a bright edge would creep outwards a little in every frame and thin bars would swell
  vec2 p = uv * uOut.xy - .5, f = fract(p), g = 1. - f; ivec2 q = ivec2(floor(p)); float A = uHis.x; vec2 w0 = A * f * g * g, w1 = ((A + 2.) * f - (A + 3.)) * f * f + 1., w2 = ((A + 2.) * g - (A + 3.)) * g * g + 1., w3 = A * g * f * f;
  vec3 h0 = H(q), h1 = H(q + ivec2(1, 0)), h2 = H(q + ivec2(0, 1)), h3 = H(q + ivec2(1, 1)), s = (h0 * w1.x + h1 * w2.x) * w1.y + (h2 * w1.x + h3 * w2.x) * w2.y;
  s += (H(q + ivec2(0, -1)) * w1.x + H(q + ivec2(1, -1)) * w2.x) * w0.y + (H(q + ivec2(0, 2)) * w1.x + H(q + ivec2(1, 2)) * w2.x) * w3.y + (H(q + ivec2(-1, 0)) * w1.y + H(q + ivec2(-1, 1)) * w2.y) * w0.x + (H(q + ivec2(2, 0)) * w1.y + H(q + ivec2(2, 1)) * w2.y) * w3.x;
  s /= 1. - (w0.x + w3.x) * (w0.y + w3.y); // the negative lobes may sharpen soft detail but must not dig dark halos beside bright edges
  vec3 lo = min(min(h0, h1), min(h2, h3)), hi = max(max(h0, h1), max(h2, h3)), r = (hi - lo) * .3; return clamp(s, lo - vec3(min(r.x, lo.x * .03 * saturate(1.6 - hi.x / max(lo.x, 1e-5))), 0., 0.), hi + vec3(r.x * saturate(1.6 - hi.x / max(lo.x, 1e-5)), 0., 0.));
}
void main() {
  vec2 s = vUv * uIn.xy + uJitter; ivec2 c0 = ivec2(floor(s)), lim = ivec2(uIn.xy) - 1, bp = c0; // position of this output pixel in the jittered input
  vec3 sum = vec3(0.), m1 = vec3(0.), m2 = vec3(0.), ms = vec3(0.), mn = vec3(1e9), mx = vec3(-1e9); float W = 0., cover = 0., near = 0., back = 1e9, dyn = 0., wm = 0., ws = 1e-5, resp = 1., glare = 0., sq = 0., sl = 0., sql = 0.;
  float iz = texelFetch(uSceneDepth, clamp(c0, ivec2(0), lim), 0).r * uZ.z + uZ.w; // 1 / distance of the centre sample; near: of the closest neighbour, back: of the farthest
  for (int y = -1; y <= 1; y++) for (int x = -1; x <= 1; x++) {
    ivec2 p = clamp(c0 + ivec2(x, y), ivec2(0), lim); vec4 v = texelFetch(uCur, p, 0); vec3 l = safe(v.rgb), c = enc(l); vec2 d = (vec2(p) + .5 - s) * uPar.w; float k = exp(-uTune.w * dot(d, d)); if (uStep != 1. && v.a <= 1.) cover += k * texelFetch(uMask, p, 0).r; sum += c * k; W += k; glare += k * glareOf(l);
    float g = (x == 0 || y == 0) ? (x == 0 && y == 0 ? 1.5 : 1.) : .6; m1 += c * g; m2 += c * c * g; wm += g; mn = min(mn, c); mx = max(mx, c); resp = min(resp, v.a);
    float q = texelFetch(uSceneDepth, p, 0).r * uZ.z + uZ.w; if (q > near) { near = q; bp = p; } back = min(back, q); sq += g * q; sl += g * c.x; sql += g * q * c.x; g *= step(abs(q - iz), .1 * iz); ms += c * g; ws += g; dyn = max(dyn, texelFetch(uSceneNormal, p, 0).a);
  }
  dyn = max(dyn, saturate(4. - 4. * texture(uAOTex, (vec2(clamp(c0, ivec2(0), lim)) + .5) * uIn.zw).g)); // shadow of a moving car: it must not stay on the road
  vec3 cur = sum / max(W, 1e-5); glare /= max(W, 1e-5); m1 /= wm; vec3 sd = sqrt(max(m2 / wm - m1 * m1, 0.)); float still = min(uPar.x, 1.), zd = texelFetch(uSceneDepth, bp, 0).r;
  // motion of the closest surface around this pixel, or of the mirror image it shows
  vec2 uvb = (vec2(bp) + .5) * uIn.zw; vec3 ray = worldFromDepth(uvb, zd) - uCamPos; vec4 pa = uPrevViewProj * vec4(ray, 0.), pb = uPrevViewProj * vec4(uCamPos, 1.), pc = pa + pb; float va = texelFetch(uCur, bp, 0).a, age = 0.; vec4 pm = va > 1. ? pa * ((va - 1.) / length(ray)) + pb : pc; vec2 n0 = pm.xy / pm.w * .5 + .5, mv = n0 - (uvb - uJitter * uIn.zw), h = vUv + mv;
  if (uPar.y > .5 || pc.w <= 0. || pm.w <= 0. || any(lessThan(h, vec2(0.))) || any(greaterThan(h, vec2(1.)))) { o = vec4(dec(mix(cur, ms / ws, .3)), W); o2 = vec4(0., glare, dyn * .95, near); return; }
  vec4 hv, h2; vec3 his; vec2 keep = vec2(1.); float slides = 0.;
  if (still > .5) { hv = texelFetch(uHist, ivec2(gl_FragCoord.xy), 0); h2 = texelFetch(uHist2, ivec2(gl_FragCoord.xy), 0); his = enc(hv.rgb); h2.b = fract(h2.b); if (uPar.x < 1.5 && back > h2.a * 1.03) keep = vec2(0.); }
  else {
    vec4 pf = pa * (near / max(back, 1e-9)) + pb; float slip = pf.w > 0. ? length((pf.xy / pf.w - pc.xy / pc.w) * .5 * uOut.xy) : 9.; // how far the background slides behind the edge in this pixel
    vec2 p = floor(h * uOut.xy - .5) + .5; float zh = 1. / max(max(max(hz(p), hz(p + vec2(1., 0.))), max(hz(p + vec2(0., 1.)), hz(p + 1.))), 1e-6);
    float slope = near / max(back, 1e-9) - 1.; // depth range of the neighbourhood: a floor seen at a grazing angle is no edge
    if (zh > pc.w * (1. + slope) * 1.05) keep = vec2(0.);
    else if (zh < pc.w * (1. - clamp(slope * 1.5, .015, .3))) {
      float t = (zh - pb.w) / pa.w, px = 9.;
      if (t > 0.) { // g: from the background's previous position to that of the nearer surface; hit: how much of this pixel it still touches
        vec2 g = ((pa.xy * t + pb.xy) / zh * .5 + .5) - n0, q = (h + g) * uOut.xy - .5, f = fract(q); q = floor(q) + .5; px = length(g * uOut.xy);
        float hit = dot(step(abs(vec4(hz(q), hz(q + vec2(1., 0.)), hz(q + vec2(0., 1.)), hz(q + 1.)) * zh - 1.), vec4(.03)), vec4((1. - f.x) * (1. - f.y), f.x * (1. - f.y), (1. - f.x) * f.y, f.x * f.y));
        if (any(lessThan(h + g, vec2(0.))) || any(greaterThan(h + g, vec2(1.)))) hit = 0.; // it came in from outside the picture: nothing is known about it
        if (hit > .5) { age = floor(texelFetch(uHist2, clamp(ivec2((h + g) * uOut.xy), ivec2(0), ivec2(uOut.xy) - 1), 0).b) + 1.; if (age < 9.) { h += g; px = 0.; near /= t; } else age = 0.; }
      }
      keep = 1. - smoothstep(uHis.yy, uHis.zw, vec2(px));
    }
    slides = smoothstep(uHis.z, uHis.z * 3., slip); // the background slides behind the edge: only what the edge itself brings may flicker, a light passing behind it must not stick to it
    h2 = textureLod(uHist2, h, 0.); h2.b = fract(texelFetch(uHist2, clamp(ivec2(h * uOut.xy), ivec2(0), ivec2(uOut.xy) - 1), 0).b); hv = textureLod(uHist, h, 0.); his = history(h);
  }
  if (uStep != 1.) { his = enc(dec(his) * mix(1., uStep, cover / max(W, 1e-5))); hv.a = min(hv.a, 16.); } // the eye adapts: the history follows, the rest (blinds, mirror images on the panes) is averaged anew
  if (uMemory < 100.) { keep.x = 0.; hv.a = min(hv.a, uMemory); }
  float n = hv.a * keep.y, live = max(max(dyn, h2.b * .9), 1. - resp), st = sqrt(abs(h2.r)) * keep.x; // temporal deviation of this surface point; its sign says whether the nearer surface is the brighter (+) or the darker one (-)
  float gs = mix(uTune.y, 2.5, still) * mix(1., .8, live), gt = mix(uTune.z, 3., still) * (1. - live); vec3 r = sd * gs + 4e-4, up = vec3(h2.r < 0. ? 1. - slides : 1., .6, .6) * st * gt, dn = vec3(h2.r > 0. ? 1. - slides : 1., .6, .6) * st * gt;
  vec3 lo = max(m1 - r - dn, mn - dn - .02 * still), hi = min(m1 + r + up, mx + up + .02 * still); vec3 cc = .5 * (hi + lo), e = .5 * (hi - lo) + 1e-5, dv = his - cc, u = abs(dv / e); float k = max(max3(u), 1.); vec3 cl = uPar.x > 1.5 ? his : cc + dv / k;
  float lost = saturate(length(his - cl) * 6. / (.25 + cl.x)); n *= 1. - .8 * lost;                            // clipped history counts less
  float speed = length(mv * uOut.xy), nmax = mix(mix(uPar.z, uPar.z * .6, saturate(speed)), 128., still); nmax = uPar.x > 1.5 ? uPar.z : mix(nmax, 5., live); n = min(n, nmax);
  cur = mix(ms / ws, cur, saturate(.6 + n)); float a = W / (n + W); o = vec4(dec(mix(cl, cur, a)), n + W);          // fresh pixels start from a slightly soft estimate of their own surface
  float am = max(1. / (n + 1.), .06), dl = (cur.x - his.x) * keep.x, cov = sql - sq * sl / wm, sg = near > back * 1.004 && abs(cov) > 1e-3 * wm * iz * cur.x ? cov : h2.r; o2 = vec4(mix(abs(h2.r) * keep.x, dl * dl, am) * (sg < 0. ? -1. : 1.), mix(h2.g, glare, max(a, 1. / (n + 1.))), max(dyn * .95, h2.b * .8 - .05) + age, near);
}`;

export function createTAA(gfx) {
  const V4 = () => ({ value: new THREE.Vector4() }), m = gfx.material('taa', FRAG, { uCur: { value: null }, uHist: { value: null }, uHist2: { value: null }, uIn: V4(), uOut: V4(), uPar: V4(), uMemory: { value: 1e3 }, uStep: { value: 1 }, uMask: { value: null }, uTune: { value: new THREE.Vector4(.25, 1.1, 1.2, 2.5) }, uHis: { value: new THREE.Vector4(-.65, .05, .4, 1.) }, uScatter: gfx.bloomScatter, uGlareCap: gfx.glareCap });
  const plain = gfx.material('taa-off', `${COMMON} ${SCATTER} uniform sampler2D uCur; in vec2 vUv; layout(location=0) out vec4 o; layout(location=1) out vec4 o2; void main() { vec3 c = max(textureLod(uCur, vUv, 0.).rgb, vec3(0.)); o = vec4(c, 1.); o2 = vec4(0., glareOf(c), 0., 0.); }`, { uCur: { value: null }, uScatter: gfx.bloomScatter, uGlareCap: gfx.glareCap });
  let T, a = null, b = null, phases = 8; const on = gfx.ctx.params?.get('taa') !== '0';
  const make = (w, h, i) => gfx.target(w, h, { count: 2, name: 'history' + i });
  const self = {
    enabled: on, tune: m.uniforms.uTune.value, history: m.uniforms.uHis.value, /** samples that count while the camera moves (at a pixel per frame and more: .6 of it). Every frame reads the history between its texels, which softens it a little, so an old sample is worth less than the blur it brings */ maxMoving: 10,
    /** index into the Halton sequence: a long one while the camera rests, a short cycle while it moves */
    jitterIndex: (still, frame) => (still > 0 ? still % 64 : frame % phases),
    resize(iw, ih, ow, oh, targets) {
      T = targets; if (!a || a.width !== ow || a.height !== oh) { a?.dispose(); b?.dispose(); a = make(ow, oh, 0); b = make(ow, oh, 1); }
      m.uniforms.uIn.value.set(iw, ih, 1 / iw, 1 / ih); m.uniforms.uOut.value.set(ow, oh, 1 / ow, 1 / oh); phases = Math.min(32, Math.ceil(8 * (ow / iw) * (oh / ih))); T.history = b; T.output = a;
    },
    lost() { a?.dispose(); b?.dispose(); a = b = null; },
    render(still, first, lens = 0, on = self.enabled, memory = 1e3, mask = null, step = 1) {
      const t = a; a = b; b = t; const mt = on ? m : plain, u = mt.uniforms; u.uCur.value = T.hdr.texture;
      if (on) { u.uHist.value = b.textures[0]; u.uHist2.value = b.textures[1]; u.uMemory.value = memory; const glide = mask && Math.abs(step - 1) > 1e-4; u.uStep.value = glide ? step : 1; u.uMask.value = (glide ? mask : T.hdr).texture; u.uPar.value.set(lens ? 2 : still > 0 ? 1 : 0, first ? 1 : 0, lens ? Math.max(.5, lens - 1) : self.maxMoving, u.uOut.value.x / u.uIn.value.x); }
      mt.uniformsNeedUpdate = true; gfx.draw(mt, a); T.output = a; T.history = b;
    },
  };
  const dbg = gfx.ctx.params?.get('taat'); if (dbg) for (const kv of dbg.split(';')) { const [k, v] = kv.split(':'); if (k === 'n') self.maxMoving = +v; else self[k].fromArray(v.split(',').map(Number)); }
  return self;
}
