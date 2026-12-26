// Noise filters of rtfx.js: average over time along the mirror image (not along the surface), then a blur in the shape of the reflection lobe that shrinks as the average grows.
import { HEAD } from './rtfx_trace.glsl.js';

/** a normal in one whole number below 1024, about 3 degrees: enough to tell surfaces apart */
const COARSE = /* glsl */`
float glCoarse(vec3 n) { vec2 e = floor((glOct(n) * .5 + .5) * 31. + .5); return e.x + 32. * e.y; }
vec3 glCoarseDir(float v) { float y = floor(v / 32.); return glDir(vec2(v - 32. * y, y) / 15.5 - 1.); }
`;

/** a plain mirror has no noise, so there is nothing to average: the picture of this very frame is as sharp as it gets, and the resolve of the pipeline smooths its edges like those of everything else */
const PURE = /* glsl */`bool isPure(Gloss g, float r) { return r < SMOOTH && !g.brushed && (g.share > .95 || g.share < .05); }`;

/**
 * In: this frame's rays (uRad, one per cell, packed by tracePass) and last frame's average. Out 0: rgb average, a number of rays in it. Out 1: x 1 / way of the ray (0 = sky), below zero where things that drive have a visible share in the light, y distance of the surface, z its normal, w light of the luminaires that gets through (steady() in rtfx_trace.glsl.js), on brushed metal instead the mean square of what a ray brings (white = 1).
 * Moving view: the mirror image is a picture that hangs `way` metres behind the surface, so its old place is found by projecting that point; the neighbourhood of this frame's rays limits what the old picture may add.
 * Resting view: a true average per pixel.
 */
export const temporalPass = () => /* glsl */`${HEAD}${COARSE}${PURE}
uniform highp usampler2D uRad; uniform sampler2D uH0, uH1; uniform mat4 uPrevJ, uPrevJInv; uniform vec3 uPrevCam;
uniform vec4 uAcc;                   // x 1 = the view rests, y longest average, z 1 = there is a history, w exposure for comparing colours
vec4 rayOf(uvec4 u) { return vec4(unpackHalf2x16(u.x), unpackHalf2x16(u.y)); }
layout(location=0) out vec4 o0; layout(location=1) out vec4 o1;
vec3 squash(vec3 c) { return c / (1. + uAcc.w * luma(c)); }
vec3 spread(vec3 c) { return c / max(1. - uAcc.w * luma(c), .02); }
bool went = false; // things that drive have a share in the average
/** last frame's average at uv if it belongs to the same plane, sum of the bilinear weights that count */
float oldAt(vec2 uv, vec3 P, vec3 N, float D, out vec4 h0, out vec4 h1) {
  went = false; h0 = h1 = vec4(0.); if (min(uv.x, uv.y) < 0. || max(uv.x, uv.y) > 1.) return 0.; vec4 e = uPrevJInv * vec4(uv * 2. - 1., uClipFar < .5 ? .5 : -.5, 1.); vec3 d = normalize(e.xyz / e.w - uPrevCam); ivec2 hi = textureSize(uH0, 0) - 1; vec2 q = uv * vec2(hi + 1) - .5, f = fract(q); ivec2 b = ivec2(floor(q)); float s = 0.; // the last frame may have had more or fewer pixels
  for (int i = 0; i < 4; i++) { ivec2 k = ivec2(i & 1, i >> 1), t = clamp(b + k, ivec2(0), hi); vec4 y = texelFetch(uH1, t, 0); float w = (k.x == 1 ? f.x : 1. - f.x) * (k.y == 1 ? f.y : 1. - f.y); if (y.y <= 0. || w < .004) continue;
    if (abs(dot(uPrevCam + d * y.y - P, N)) > .006 * D + .015 || dot(glCoarseDir(y.z), N) < .9) continue; vec4 x = texelFetch(uH0, t, 0); if (x.a <= 0.) continue; if (y.x < 0.) { y.x = -y.x; went = true; } h0 += x * w; h1 += y * w; s += w; }
  if (s > 0.) { h0 /= s; h1 /= s; } return s;
}
/** 1 = the pixel with the texel a belongs to the same kind of surface as the one with b */
float same(vec4 a, vec4 b) { vec2 d = abs(glUnfine(a.xy) - glUnfine(b.xy)); return d.x + d.y < .2 && abs(a.w - b.w) < 200. ? 1. : 0.; }
void main() {
  ivec2 p = ivec2(gl_FragCoord.xy); vec4 gt = texelFetch(uSceneGloss, p, 0); o0 = o1 = vec4(0.); if (gt.w < 1.) return;
  Gloss g = glRead(gt); float r = glRough(g), al = g.brushed ? r * r : lobeOf(r); vec3 P = surfaceAt(p), d = P - uCamPos; float D = length(d); d /= D; bool rest = uAcc.x > .5, pure = isPure(g, r);
  // what is known already
  ivec2 c = p >> uGrid.xy, hi = textureSize(uRad, 0) - 1; bool mine = cellPixel(c) == p; vec4 mid = rayOf(texelFetch(uRad, c, 0)), h0 = vec4(0.), h1 = vec4(0.); float N = 0.; bool goes = mid.a < 0.; mid.a = abs(mid.a);
  if (uAcc.z > .5) {
    if (rest) { h0 = texelFetch(uH0, p, 0); h1 = texelFetch(uH1, p, 0); N = h1.y > 0. && abs(h1.y - D) < .02 * D + .01 && dot(glCoarseDir(h1.z), g.n) > .9 ? h0.a : 0.;
      if (N <= 0.) for (int i = 0; i < 4; i++) { ivec2 q = clamp(p + ivec2(i == 0 ? 1 : i == 1 ? -1 : 0, i == 2 ? 1 : i == 3 ? -1 : 0), ivec2(0), ivec2(uResolution) - 1); vec4 y = texelFetch(uH1, q, 0); if (y.y > 0. && abs(y.y - D) < .02 * D + .01 && dot(glCoarseDir(y.z), g.n) > .9) { h0 = texelFetch(uH0, q, 0); h1 = y; N = min(h0.a, 6.); break; } } went = h1.x < 0.; h1.x = abs(h1.x); } // silhouettes: the jitter shows now this surface, now another
    else { float way = mid.a > 0. ? mid.a : 6e4, far = (1. - al) * (sqrt(1. - al) + al) * way; vec4 q = uPrevJ * vec4(uCamPos + d * (D + far), 1.); float s = q.w > 0. ? oldAt(q.xy / q.w * .5 + .5, P, g.n, D, h0, h1) : 0.;
      if (s < .4) { bool was = went; q = uPrevJ * vec4(P, 1.); vec4 a, b; float s2 = q.w > 0. ? oldAt(q.xy / q.w * .5 + .5, P, g.n, D, a, b) : 0.; if (s2 > s) { s = s2; h0 = a; h1 = b; h0.a = min(h0.a, 3.); } else went = was; }
      N = s > .15 ? h0.a * min(1., s * 1.5) : 0.; if (textureSize(uH0, 0).x < int(uResolution.x)) N = min(N, mix(1., 64., smoothstep(.04, .25, r))); } // from a smaller picture: too soft for what is sharp
  }
  if (!mine && (goes || went) && same(texelFetch(uSceneGloss, cellPixel(c), 0), gt) > .5) mine = true; // where something drives the ray of the neighbour is better than an old one
  if (pure && (mine ? mid.a > 0. : rest && N >= 1.)) { o0 = mine ? vec4(mid.rgb, 1.) : h0; o1 = mine ? vec4(1. / mid.a, D, glCoarse(g.n), goes && !g.inside ? 1. : 0.) : h1; if (mine ? goes : went) o1.x = -max(o1.x, 1.6e-5); return; }
  // rays around this pixel: they count as far as the lobe is wider than the distance to them, bright strays less until the average is long
  float it = N > 0. ? h1.x : mid.a > 0. ? 1. / mid.a : .1, way = 1. / max(it, 1.6e-5), wide = clamp(.45 * al * way / (way + D) / uPixelAngle, .33, 2.2), k2 = .5 / (wide * wide), firm = rest ? 1. : smoothstep(.1, .25, r), stray = uAcc.w * (rest ? .3 : .6 * g.f) * max(1. - .35 * N * firm, rest ? 0. : .1 * (1. - firm)) * smoothstep(.04, .1, r); // lamps are 100 times brighter than white and a floor mirrors a twentieth: whoever weakens them loses the highlight. firm: a plain average that nothing limits, for wide lobes also while the view moves
  // a ray counts for the pixels within its own lobe: what it meets close by only here, what it meets far away also around. Two averages over the same rays, one narrow, one wide: their sum is the light of all
  float full = .45 * al / uPixelAngle, gap = max(2.2 - wide, 1e-3), wf = 0., wd = 0.; vec4 far = vec4(0.); bool split = wide < 1.6 && full > 1.2 && r > .06;
  vec4 cur = vec4(0.); vec3 m1 = vec3(0.), m2 = vec3(0.); float n = 0., ws = 0., wn = 0., v = 0., lo = 1e9, up = 0., y1 = 0., y2 = 0., wt = 0.; vec3 star = vec3(0.); vec3 cars = vec3(0.); bool plain = !g.inside && !g.brushed, lamps = uPlane.x > .5 && g.inside && !g.brushed && max(g.base, g.share < 1. ? g.coat : 0.) > .1;
  for (int y = -1; y <= 1; y++) for (int x = -1; x <= 1; x++) {
    ivec2 q = c + ivec2(x, y); if (q != clamp(q, ivec2(0), hi)) continue; uvec4 code = texelFetch(uRad, q, 0); vec4 s = rayOf(code); bool car = s.a < 0.; s.a = abs(s.a); if (s.a <= 0.) continue; ivec2 t = cellPixel(q); vec2 e = vec2(t - p); if ((x != 0 || y != 0 || !mine) && same(texelFetch(uSceneGloss, t, 0), gt) < .5) continue;
    vec3 k = squash(s.rgb); m1 += k; m2 += k * k; n += 1.; float w = exp(-dot(e, e) * k2), l = luma(s.rgb), f = 1. / (1. + stray * l); float o = split ? saturate((full * s.a / (s.a + D) - wide) / gap) : 0., u = exp(-dot(e, e) * .1) * f; if (l > y1) { y2 = y1; y1 = l; star = s.rgb; wt = w * f * (1. - o); wd = u * o; } else y2 = max(y2, l); cur += vec4(s.rgb, 1. / s.a) * (w * f * (1. - o)); far += vec4(s.rgb, 1. / s.a) * (u * o); if (car) cars += vec3(l * vec2(w * f * (1. - o), u * o), w); ws += w * f; wf += u; wn += w; if (lamps) { float e = unpackHalf2x16(code.z).x; v += e * w; lo = min(lo, e); up = max(up, e); } else if (g.brushed) { float e = min(l * uAcc.w, 200.); v += e * e * w; } }
  if (split && ws > 0.) { float R = clamp(full * (g.brushed ? .3 : max(dot(g.n, -d), .2)) * 1.5, 2., 12.), phi = TAU * blueNoise(vec2(p), 2); // eight more places for the far part
    for (int i = 0; i < 8; i++) { ivec2 q = ivec2(vec2(p) + .5 + vogelDisc(i, 8, phi) * R) >> uGrid.xy; if (q != clamp(q, ivec2(0), hi) || q == c) continue; vec4 s = rayOf(texelFetch(uRad, q, 0)); bool car = s.a < 0.; s.a = abs(s.a); if (s.a <= 0. || same(texelFetch(uSceneGloss, cellPixel(q), 0), gt) < .5) continue;
      float l = luma(s.rgb), o = saturate((full * s.a / (s.a + D) - wide) / gap), u = .7 / (1. + stray * l); if (o > 0.) { if (l > y1) { y2 = y1; y1 = l; star = s.rgb; wt = 0.; wd = u * o; } else y2 = max(y2, l); } far += vec4(s.rgb, 1. / s.a) * (u * o); if (car) cars.y += l * u * o; wf += u; } }
  if (ws > 0.) { cur /= ws; v /= wn; wt /= ws; cars.x /= ws; if (wf > 0.) { cur += far / wf; wt += wd / wf; cars.x += cars.y / wf; } }
  // Things that drive: their share of the light, or of the rays if that is more (a dark car hides what is behind it), in this frame and in the average (outside; elsewhere the average only says that there is one). What of them is left in the average has to be gone after some seven pictures, however
  // bright it was: a headlight is a hundred times as bright as what surrounds it, and what is left of it stands on the wet road as a row of white dots
  float now = min(max(cars.x / max(luma(cur.rgb), 1e-9), cars.z / max(wn, 1e-9)), 1.), was = N > 0. ? (plain ? h1.w : went && now < .03 ? .25 : 0.) : 0., share = max(now, was), left = share * max(luma(h0.rgb), luma(cur.rgb)) * uAcc.w; goes = share > .03; bool calm = rest && !goes; if (goes) firm = min(firm, smoothstep(.1, .25, r));
  if (n > 2.5 && r > .05) { float top = (max(y2, N > 0. ? luma(h0.rgb) : 0.) + .02 / uAcc.w) * (mix(6., 1.6, smoothstep(.05, .12, r)) + min((rest ? 4. : 2. * firm + .3) * N, mix(400., 12., smoothstep(.2, .35, r)))); if (y1 > top) cur.rgb -= star * (wt * (1. - top / y1)); } // one ray of the nine has met something bright that no other knows: a dot. It may add what the average hides. With a fixed limit the soft image of a window in a floor comes out at half its strength; on a wide lobe one ray in thousands meets a traffic light or a tail lamp, and there it is a red dot instead of a tint nobody misses
  vec3 H = h0.rgb; float T = lamps || g.brushed ? h1.w : 0.; if (lamps && !rest && n > 1.5) T = clamp(T, lo, up);
  if (N > 0. && n > 1.5 && (!calm || r < .1)) { // what the rays around this pixel do not know must be old
    m1 /= n; vec3 sd = sqrt(max(m2 / n - m1 * m1, 0.)), s = squash(H), k = sd * (calm ? 3. : mix(1.2, 2.2, smoothstep(.05, .3, r))) + .01 + .03 * m1, q = clamp(s, m1 - k, m1 + k); float cut = length(s - q) / (length(k) + 1e-4); H = mix(spread(q), H, calm ? 0. : firm); N *= 1. - .75 * min(cut, 1.) * (calm ? 1. : 1. - firm); // (nine rays know little about a wide lobe)
  }
  float inc = min(wn, 1.), top = calm ? uAcc.y : min(uAcc.y, mix(1.5, 24., smoothstep(.03, .28, r))); if (g.moves) top = min(top, 3.); if (goes) top = min(top, mix(1.2, clamp(7. / log(max(20. * left, 1.05)), 1.2, 32.), smoothstep(.06, .25, r))); // rays that are far away for this lobe are a small part of a sample
  if (ws > 0. && (N > 0. || wn > 0.)) { inc = N > 0. ? inc : max(inc, .02); bool first = N <= 0.; N = min(N, top - 1.) + inc * (first || !calm ? 1. : mix(.55, 1., min(N / 24., 1.))); float a = min(inc / N, 1.), A = (1. - a) * luma(H), B = a * luma(cur.rgb); H = first ? cur.rgb : mix(spread(mix(squash(H), squash(cur.rgb), a)), mix(H, cur.rgb, a), firm); it = mix(first ? cur.a : h1.x, cur.a, a); T = plain ? max(mix(was, now, a), (A * was + B * now) / max(A + B, 1e-9)) : mix(first ? v : T, v, a); goes = max(now, plain ? T : 0.) > .03; } // the first frames, whose bright rays are limited, count less and less
  o0 = vec4(H, N); o1 = vec4(goes ? -max(it, 1.6e-5) : it, D, glCoarse(g.n), T);
}`;

/** out: rgb what the pixel mirrors, a way to it in metres (0 = nothing traced), below zero: share of the light that comes from things that drive */
export const spatialPass = () => /* glsl */`${HEAD}${PURE}
uniform highp sampler2DArray uCeil; uniform vec4 uCeilXf; // the lamp map of the ceilings, see mat_light.js
/** the luminaires of the ceiling as a lobe of this roughness mirrors them. The slopes of GGX are a sum of bell curves whose sharpness is distributed exponentially: n of them (3, on medium 2), each with a near and a far half. A half is a long thin
    piece of the ceiling, long in the plane of the reflection and narrow across it (that is why lamps stand as streaks in a polished floor), and the anisotropic filter of the graphics card walks along it: nothing is left to chance but the ends
    of the pieces, which would show as steps. At low angles only the slopes that lean towards the eye are visible: shifted mean, smaller width, weight = visible area. Against a path tracer two thirds of the error and of the grain that eight
    places drawn by chance had */
vec3 lampLobe(vec3 P, vec3 N, vec3 V, float rough, vec2 u, int n) {
  float nv = max(dot(N, V), .03), H = uPlane.y - P.y, tn = sqrt(max(1. - nv * nv, 0.)) / nv, W = 0.; vec3 a = normalize(V - N * nv + vec3(1e-5, 0., 0.)), b = cross(N, a), L = vec3(0.); if (H < .05) return L;
  for (int i = 0; i < n; i++) {
    float s = rough * rough * inversesqrt(max(-2. * log((float(i) + .05 + .9 * u.y) / float(n)), .02)), z = 1. / (tn * s + 1e-6), up = .5 + .5 * sqrt(1. - exp(-.6366 * z * z)), w = up + .3989 * exp(-.5 * z * z) / z, m = s * s * tn * up / w, q = m / s, e = s * (.95 + .8 * u.x) * sqrt(max(1. - q * q, .25)); W += w;
    vec3 R0 = vec3(0.); for (int j = 0; j < 3; j++) {
      vec3 h = normalize(N + a * (m + e * float(j - 1))), R = 2. * dot(V, h) * h - V; float hi = max(R0.y, R.y), k = j > 0 ? clamp((hi - .03) / max(hi - min(R0.y, R.y), 1e-4), 0., 1.) : 0.; // k: what of the piece lies above the horizon
      if (k > 0.) { vec3 M = normalize(R0 + R), c = b * length(M + V); float y = max(M.y, .03); vec2 A = R0.xz * (H / max(R0.y, .03)), D = R.xz * (H / max(R.y, .03)) - A, B = (c.xz - M.xz * (c.y / y)) * (2.7 * s * H / y);
        L += textureGrad(uCeil, vec3((P.xz + A + .5 * D) * uCeilXf.xy + uCeilXf.zw, uPlane.z), D * uCeilXf.xy, B * uCeilXf.xy).rgb * (.5 * w * k); }
      R0 = R; } }
  return L / W;
}
uniform sampler2D uS0, uS1; uniform vec4 uBlur; // x largest radius in pixels, y taps, z strength, w 1 = the view rests: every pixel gets rays of its own, so the blur only bridges the first frames and never touches what is polished
layout(location=0) out vec4 o;
void main() {
  ivec2 p = ivec2(gl_FragCoord.xy); vec4 gt = texelFetch(uSceneGloss, p, 0); o = vec4(0.); if (gt.w < 1.) return; vec4 h0 = texelFetch(uS0, p, 0), h1 = texelFetch(uS1, p, 0); bool goes = h1.x < 0.; h1.x = abs(h1.x);
  Gloss g = glRead(gt); float r = glRough(g), al = g.brushed ? r * r : lobeOf(r), N = h0.a, way = 1. / max(h1.x, 1.6e-5); vec3 P = surfaceAt(p), V = uCamPos - P; float D = length(V); V /= D;
  // the lobe seen from here: full height in the plane of the reflection, narrower across it at low angles (that is why lights on a wet road are stripes)
  float open = 1.3 * al * way / (way + D) / uPixelAngle, few = uBlur.z / sqrt(1. + N * .35), lobe = min(open, uBlur.x) * few, nv = max(dot(g.n, V), .12), across = min(open * nv, uBlur.x * .4) * few; vec2 a, b;
  if (N >= 1. && isPure(g, r)) lobe = across = 0.; else if (uBlur.w > .5) { float k = 9. / sqrt(max(N, 1.)) * mix(smoothstep(.05, .13, r), 1., exp(-.3 * N)); lobe = min(lobe, max(k, .33 * open)); across = min(across, max(k, .33 * open * nv)); } // a third of what the material itself blurs makes its lobe a twentieth wider, which nobody sees, but it takes the grain out of brushed steel
  if (g.brushed) { vec3 s, t; glBasis(g.n, s, t); vec2 q = (mat3(viewMatrix) * (s * cos(g.angle) + t * sin(g.angle))).xy; q = normalize(q + 1e-5); a = q * max(lobe * 1.7, 2. * few);
    float m = max(luma(h0.rgb) * uExposure, 2e-3), grain = sqrt(max(h1.w - m * m, 0.) / (4. * max(N, 1.))) / m; b = vec2(-q.y, q.x) * max(min(grain * 60., 9.), max(lobe * .3, min(lobe * .8, 2.5))); } // along the grain as far as the noise asks for: in an inner corner some rays meet the wall next to it and some pass and meet a window, and what they see changes across the corner, not along it
  else { vec2 q = (mat3(viewMatrix) * g.n).xy; q = length(q) > .03 ? normalize(q) : vec2(0., 1.); a = q * lobe; b = vec2(-q.y, q.x) * min(across, lobe); }
  if (N < 1. && r > .04) { a *= max(1., 1.5 / max(length(a), 1e-3)); b *= max(1., 1.5 / max(length(b), 1e-3)); } // no ray of its own yet
  float w0 = clamp(N, .02, 8.), top = 0., next = 0., k0 = 0., T = h1.w * w0; vec3 sum = h0.rgb * w0; float ws = w0; ivec2 hi = ivec2(uResolution) - 1;
  if (length(a) > .6) {
    int n = int(uBlur.y); float phi = TAU * blueNoise(vec2(p), 5), nk = 1. / (al * al * .5 + 2e-4), like = g.brushed ? 5. : 1.5 * (1. - r), base = g.brushed ? 2. / D : 1e-4; // brushed metal compares how wide the lobe is in the picture, way / (way + D)
    for (int i = 0; i < 16; i++) {
      if (i >= n) break; vec2 v = vogelDisc(i, n, phi); ivec2 q = p + ivec2(round(a * v.x + b * v.y)); if (q == p || q != clamp(q, ivec2(0), hi)) continue; vec4 x = texelFetch(uS0, q, 0); if (x.a <= 0.) continue; vec4 y = texelFetch(uS1, q, 0); y.x = abs(y.x);
      float w = min(x.a, 8.) * exp(-1.2 * dot(v, v)) * exp(-(1. - min(dot(glNormal(texelFetch(uSceneGloss, q, 0)), g.n), 1.)) * nk) * exp(-abs(dot(surfaceAt(q) - P, g.n)) / (.002 * D + .004)); if (w > .05) { float l = luma(x.rgb); next = max(next, min(l, top)); top = max(top, l); k0 += 1.; } w *= exp(-like * abs(h1.x - y.x) / (h1.x + y.x + base)); sum += x.rgb * w; T += y.w * w; ws += w; }
  }
  else if (r > .06 && N >= 1.) for (int i = 0; i < 9; i++) { ivec2 q = p + ivec2(i % 3 - 1, i / 3 - 1); if (i == 4 || q != clamp(q, ivec2(0), hi)) continue; vec4 x = texelFetch(uS0, q, 0); if (x.a <= 0. || dot(glNormal(texelFetch(uSceneGloss, q, 0)), g.n) < .98 || abs(dot(surfaceAt(q) - P, g.n)) > .002 * D + .004) continue; float l = luma(x.rgb); next = max(next, min(l, top)); top = max(top, l); k0 += 1.; } // close to what it mirrors the lobe is too narrow for a blur
  vec3 c = sum / max(ws, 1e-6); if (k0 > 3.5 && r > .06) c *= min(1., 1.3 * next / max(luma(c), 1e-9)); // a dot that only one place around it knows is a stray ray. The average keeps it: once all pixels have met it, it is a picture
  if (T > 0. && g.inside && !g.brushed) { float up = reflect(-V, g.n).y, kb = g.share * steady(g.base, up, P), kc = (1. - g.share) * steady(g.coat, up, P); T /= ws; vec2 u = blueNoise2(vec2(p) + 7.); int n = uBlur.y > 9. ? 3 : 2; if (kb > .01) c += lampLobe(P, g.n, V, g.base, u, n) * (kb * T); if (kc > .01) c += lampLobe(P, g.n, V, g.coat, u, n) * (kc * T); }
  o = ws > 0. && (N > 0. || ws > w0 + .01) ? vec4(c, goes ? (g.inside || g.brushed ? -.5 : -max(h1.w, .03)) : way) : vec4(0.);
}`;

/** ?rtfx=… or rtfx.setView(): 1 mirror image, 2 way of the ray, 3 length of the average, 4 tiles, 5 gathered light (white = a white surface at white), 6 contact shadow, 7 roughness, 8 normal of the layer, 9 gathered light before the blur, 10 where it comes from, 11 one frame of it */
export const viewPass = () => /* glsl */`${HEAD}
uniform sampler2D uS0, uTiles; uniform int uWhat; in vec2 vUv; layout(location=0) out vec4 o;
vec3 hue(float h) { return saturate(abs(fract(h + vec3(0., 2. / 3., 1. / 3.)) * 6. - 3.) - 1.); }
void main() {
  ivec2 p = ivec2(vUv * uResolution); vec4 a = texelFetch(uRtfx, ivec3(p, 0), 0), b = texelFetch(uRtfx, ivec3(p, 1), 0), x = texelFetch(uRtfx, ivec3(p, 2), 0), gt = texelFetch(uSceneGloss, p, 0); Gloss g = glRead(gt); vec3 c = vec3(0.);
  if (uWhat == 1) { c = a.rgb * uExposure; c = linearToSrgb(c / (1. + c)); } else if (uWhat == 2) c = a.a > 0. ? hue(log2(a.a) * .125) : vec3(-a.a); else if (uWhat == 3) { float n = texelFetch(uS0, p, 0).a; c = n > 0. ? hue(.66 - .66 * saturate(log2(max(n, 1.)) / 7.)) : vec3(0.); }
  else if (uWhat == 4) c = texelFetch(uTiles, p >> 4, 0).rrr * .5 + (gt.w > 0. ? vec3(.3, .1, 0.) : vec3(0.)); else if (uWhat == 5) { c = b.rgb * uExposure * .32; c = b.a > 0. ? linearToSrgb(c / (1. + c)) : vec3(.3, 0., .3); } else if (uWhat == 6) c = x.xxx; else if (uWhat == 10) c = vec3(x.yz * .25 + .5, .5); else if (uWhat == 7) c = gt.w > 0. ? vec3(glRough(g), g.share, g.brushed ? 1. : 0.) : vec3(0.); else if (uWhat == 8) c = g.n * .5 + .5; else if (uWhat > 8) { vec4 e = uWhat == 11 ? texelFetch(uS0, p * textureSize(uS0, 0) / ivec2(uResolution), 0) : texelFetch(uS0, p, 0); c = e.rgb * uExposure * .32; c = e.a > 0. ? linearToSrgb(c / (1. + c)) : vec3(.3, 0., .3); }
  o = vec4(c, 1.);
}`;
