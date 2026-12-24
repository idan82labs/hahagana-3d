// Noise filters of rtfx.js: average over time along the mirror image (not along the surface), then a blur in the shape of the reflection lobe that shrinks as the average grows.
import { HEAD } from './rtfx_trace.glsl.js';

/**
 * In: this frame's rays (uRad, one per cell) and last frame's average. Out 0: rgb average, a number of rays in it. Out 1: x 1 / way of the ray (0 = sky), y distance of the surface, zw its normal.
 * Moving view: the mirror image is a picture that hangs `way` metres behind the surface, so its old place is found by projecting that point; the neighbourhood of this frame's rays limits what the old picture may add.
 * Resting view: a true average per pixel.
 */
export const temporalPass = () => /* glsl */`${HEAD}
uniform sampler2D uRad, uH0, uH1; uniform mat4 uPrevJ, uPrevJInv; uniform vec3 uPrevCam;
uniform vec4 uAcc;                   // x 1 = the view rests, y longest average then, z 1 = there is a history, w exposure for comparing colours
layout(location=0) out vec4 o0; layout(location=1) out vec4 o1;
vec3 squash(vec3 c) { return c / (1. + uAcc.w * luma(c)); }
vec3 spread(vec3 c) { return c / max(1. - uAcc.w * luma(c), .02); }
/** last frame's average at uv if it belongs to the same plane, sum of the bilinear weights that count */
float oldAt(vec2 uv, vec3 P, vec3 N, float D, out vec4 h0, out vec4 h1) {
  h0 = h1 = vec4(0.); if (min(uv.x, uv.y) < 0. || max(uv.x, uv.y) > 1.) return 0.; vec4 e = uPrevJInv * vec4(uv * 2. - 1., uClipFar < .5 ? .5 : -.5, 1.); vec3 d = normalize(e.xyz / e.w - uPrevCam); vec2 q = uv * uResolution - .5, f = fract(q); ivec2 b = ivec2(floor(q)), hi = ivec2(uResolution) - 1; float s = 0.;
  for (int i = 0; i < 4; i++) { ivec2 k = ivec2(i & 1, i >> 1), t = clamp(b + k, ivec2(0), hi); vec4 y = texelFetch(uH1, t, 0); float w = (k.x == 1 ? f.x : 1. - f.x) * (k.y == 1 ? f.y : 1. - f.y); if (y.y <= 0. || w < .004) continue;
    if (abs(dot(uPrevCam + d * y.y - P, N)) > .006 * D + .015 || dot(glDir(y.zw), N) < .9) continue; vec4 x = texelFetch(uH0, t, 0); if (x.a <= 0.) continue; h0 += x * w; h1 += y * w; s += w; }
  if (s > 0.) { h0 /= s; h1 /= s; } return s;
}
void main() {
  ivec2 p = ivec2(gl_FragCoord.xy); vec4 gt = texelFetch(uSceneGloss, p, 0); o0 = o1 = vec4(0.); if (gt.w < 1.) return;
  Gloss g = glRead(gt); float r = glRough(g), al = r * r; vec3 P = surfaceAt(p), d = P - uCamPos; float D = length(d); d /= D;
  ivec2 c = p >> uGrid.xy, hi = textureSize(uRad, 0) - 1; bool mine = cellPixel(c) == p; vec4 own = vec4(0.), near = vec4(0.); vec3 m1 = vec3(0.), m2 = vec3(0.); float n = 0., wn = 0.;
  for (int y = -1; y <= 1; y++) for (int x = -1; x <= 1; x++) {
    ivec2 q = c + ivec2(x, y); if (q != clamp(q, ivec2(0), hi)) continue; vec4 s = texelFetch(uRad, q, 0); if (s.a <= 0.) continue; vec3 k = squash(s.rgb); m1 += k; m2 += k * k; n += 1.;
    vec2 e = vec2(cellPixel(q) - p); float w = exp(-dot(e, e) * .9); near += vec4(s.rgb, 1. / s.a) * w; wn += w; if (mine && x == 0 && y == 0) own = s; }
  near /= max(wn, 1e-6);
  vec4 h0 = vec4(0.), h1 = vec4(0.); float N = 0.; bool rest = uAcc.x > .5;
  if (uAcc.z > .5) {
    if (rest) { h0 = texelFetch(uH0, p, 0); h1 = texelFetch(uH1, p, 0); N = h1.y > 0. && abs(h1.y - D) < .05 * D && dot(glDir(h1.zw), g.n) > .8 ? h0.a : 0.; }
    else { float far = (1. - al) * (sqrt(1. - al) + al) / max(n > 0. ? near.a : 0., 1.6e-5); vec4 q = uPrevJ * vec4(uCamPos + d * (D + far), 1.); float s = q.w > 0. ? oldAt(q.xy / q.w * .5 + .5, P, g.n, D, h0, h1) : 0.;
      if (s < .4) { q = uPrevJ * vec4(P, 1.); vec4 a, b; float s2 = q.w > 0. ? oldAt(q.xy / q.w * .5 + .5, P, g.n, D, a, b) : 0.; if (s2 > s) { s = s2; h0 = a; h1 = b; h0.a = min(h0.a, 3.); } }
      N = s > .15 ? h0.a * min(1., s * 1.5) : 0.; }
  }
  vec3 H = h0.rgb; float it = h1.x;
  if (N > 0. && n > 1.5 && (!rest || r < .1)) { // what the rays around this pixel do not know must be old
    m1 /= n; vec3 sd = sqrt(max(m2 / n - m1 * m1, 0.)), s = squash(H), k = sd * (rest ? 3. : mix(1.2, 2.2, smoothstep(.05, .3, r))) + .01 + .03 * m1, q = clamp(s, m1 - k, m1 + k); float cut = length(s - q) / (length(k) + 1e-4); H = spread(q); N *= 1. - .75 * min(cut, 1.);
  }
  float top = rest ? uAcc.y : mix(1.5, 24., smoothstep(.03, .28, r));
  if (own.a > 0.) { N = min(N, top - 1.) + 1.; float a = 1. / N; H = mix(H, own.rgb, a); it = mix(it, 1. / own.a, a); }
  else if (N <= 0.) { H = near.rgb; it = near.a; N = n > 0. ? .3 : 0.; }
  o0 = vec4(H, N); o1 = vec4(it, D, glOct(g.n));
}`;

/** out: rgb what the pixel mirrors, a way to it in metres (0 = nothing traced) */
export const spatialPass = () => /* glsl */`${HEAD}
uniform sampler2D uS0, uS1; uniform vec4 uBlur; // x largest radius in pixels, y taps, z strength
layout(location=0) out vec4 o;
void main() {
  ivec2 p = ivec2(gl_FragCoord.xy); vec4 gt = texelFetch(uSceneGloss, p, 0); o = vec4(0.); if (gt.w < 1.) return; vec4 h0 = texelFetch(uS0, p, 0), h1 = texelFetch(uS1, p, 0);
  Gloss g = glRead(gt); float r = glRough(g), al = r * r, N = h0.a, way = 1. / max(h1.x, 1.6e-5); vec3 P = surfaceAt(p), V = uCamPos - P; float D = length(V); V /= D;
  // the lobe seen from here: full height in the plane of the reflection, narrower across it at low angles (that is why lights on a wet road are stripes)
  float lobe = min(1.3 * al * way / (way + D) / uPixelAngle, uBlur.x) * uBlur.z / sqrt(1. + N * .35), nv = max(dot(g.n, V), .12); vec2 a, b;
  if (g.brushed) { vec3 s, t; glBasis(g.n, s, t); vec2 q = (mat3(viewMatrix) * (s * cos(g.angle) + t * sin(g.angle))).xy; q = normalize(q + 1e-5); a = q * lobe * 1.7; b = vec2(-q.y, q.x) * lobe * .3; }
  else { vec2 q = (mat3(viewMatrix) * g.n).xy; q = length(q) > .03 ? normalize(q) : vec2(0., 1.); a = q * lobe; b = vec2(-q.y, q.x) * lobe * nv; }
  if (N < 1. && r > .04) { a *= max(1., 1.5 / max(length(a), 1e-3)); b *= max(1., 1.5 / max(length(b), 1e-3)); } // no ray of its own yet
  float w0 = clamp(N, .02, 8.); vec3 sum = h0.rgb * w0; float ws = w0; ivec2 hi = ivec2(uResolution) - 1;
  if (length(a) > .6) {
    int n = int(uBlur.y); float phi = TAU * blueNoise(vec2(p), 5), nk = 1. / (al * al * .5 + 2e-4);
    for (int i = 0; i < 16; i++) {
      if (i >= n) break; vec2 v = vogelDisc(i, n, phi); ivec2 q = p + ivec2(round(a * v.x + b * v.y)); if (q == p || q != clamp(q, ivec2(0), hi)) continue; vec4 x = texelFetch(uS0, q, 0); if (x.a <= 0.) continue; vec4 y = texelFetch(uS1, q, 0);
      float w = min(x.a, 8.) * exp(-1.2 * dot(v, v)) * exp(-(1. - min(dot(glDir(y.zw), g.n), 1.)) * nk) * exp(-abs(dot(surfaceAt(q) - P, g.n)) / (.002 * D + .004)) * exp(-1.5 * abs(h1.x - y.x) / (h1.x + y.x + 1e-4) * (1. - r)); sum += x.rgb * w; ws += w; }
  }
  o = ws > 0. && (N > 0. || ws > w0 + .01) ? vec4(sum / ws, way) : vec4(0.);
}`;

/** ?rtfx=… or rtfx.setView(): 1 mirror image, 2 way of the ray, 3 length of the average, 4 tiles, 5 gather ratio, 6 contact shadow, 7 roughness, 8 normal of the layer */
export const viewPass = () => /* glsl */`${HEAD}
uniform sampler2D uS0, uTiles; uniform int uWhat; in vec2 vUv; layout(location=0) out vec4 o;
vec3 hue(float h) { return saturate(abs(fract(h + vec3(0., 2. / 3., 1. / 3.)) * 6. - 3.) - 1.); }
void main() {
  ivec2 p = ivec2(vUv * uResolution); vec4 a = texelFetch(uRtfx, ivec3(p, 0), 0), b = texelFetch(uRtfx, ivec3(p, 1), 0), gt = texelFetch(uSceneGloss, p, 0); Gloss g = glRead(gt); vec3 c = vec3(0.);
  if (uWhat == 1) { c = a.rgb * uExposure; c = linearToSrgb(c / (1. + c)); } else if (uWhat == 2) c = a.a > 0. ? hue(log2(a.a) * .125) : vec3(0.); else if (uWhat == 3) { float n = texelFetch(uS0, p, 0).a; c = n > 0. ? hue(.66 - .66 * saturate(log2(max(n, 1.)) / 7.)) : vec3(0.); }
  else if (uWhat == 4) c = texelFetch(uTiles, p >> 4, 0).rrr * .5 + (gt.w > 0. ? vec3(.3, .1, 0.) : vec3(0.)); else if (uWhat == 5) c = linearToSrgb(b.rgb * .5); else if (uWhat == 6) c = b.aaa; else if (uWhat == 7) c = gt.w > 0. ? vec3(glRough(g), g.share, g.brushed ? 1. : 0.) : vec3(0.); else if (uWhat == 8) c = gt.w > 0. ? g.n * .5 + .5 : vec3(0.);
  o = vec4(c, 1.);
}`;
