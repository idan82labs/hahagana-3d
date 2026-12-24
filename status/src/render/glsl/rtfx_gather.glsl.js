// Final gather of rtfx.js: while the view rests, every pixel collects the light that really arrives (one diffuse ray, one shadow ray to a lamp per cell and frame). The result is kept as a ratio to the light the
// uber shader would have used (lightmap, volume or analytic), so it can fade in and out and move along with the camera. The last pass also marches towards the sun for contact shadows.
import { HEAD, MARCH } from './rtfx_trace.glsl.js';
import { SKY_LIGHT } from '../sky.js';

const PIXEL = /* glsl */`
/** what the prepass knows about any pixel: 0 = nothing to gather (sky, leaves, far view, floors without a hierarchy, things that move), 1 = outside, 2 = inside of the floor the camera is on */
int placeOf(ivec2 p, out vec3 n) { vec4 g = texelFetch(uSceneGloss, p, 0); n = glDir(g.xy); if (glMoves(g)) return 0; return g.w > 0. ? (glRead(g).inside ? 2 : 1) : int(g.z + .5); }
`;

/** out: rgb irradiance (kilolux) that one ray and one lamp stand for, a = 1 / (1 + way of the ray), 0 = nothing gathered. The ray tracing library with its lightmaps uses 12 samplers, here 4 more: depth, gloss, noise, last picture */
export const gatherPass = RT => /* glsl */`
#define RT_LIGHTMAP
${HEAD}${RT}${SKY_LIGHT}${MARCH}${PIXEL}
uniform sampler2D uLast; uniform vec4 uGather;   // x 1 = there is a last picture, y brightest irradiance of one sample (kilolux), z steps of the march, w its length (m)
uniform int uPlace;                              // 1 outside: only light of sky and sun, the lamps there come from the lamp map (drawn with uLampA, uLampB = 0); 2 inside: everything
uniform vec3 uTintShop, uTintFacade;
layout(location=0) out vec4 o;
/** the sky as a source of light (not as it is graded for the eye): the only place that looks it up */
vec3 skyLight(vec3 d) { return skyAsLight(d, skyRadianceHD(d)); }
void main() {
  ivec2 p = cellPixel(ivec2(gl_FragCoord.xy)); o = vec4(0.); vec3 n, a, b, E, L; int place = placeOf(p, n); if (place != uPlace) discard;
  vec3 P = surfaceAt(p); float D = distance(P, uCamPos), t; vec2 u = fract(blueNoise2(vec2(p) + 17.) + .5); glBasis(n, a, b);
  float r = sqrt(u.x), f = TAU * u.y; vec3 d = normalize(a * (r * cos(f)) + b * (r * sin(f)) + n * sqrt(max(1. - u.x, 1e-4))), S = P + n * (.002 + .4 * uPixelAngle * D), q = rtStart(P, n);
  t = uGather.x > .5 ? marchDepth(S, d, uGather.w, int(uGather.z), blueNoise(vec2(p), 6)) : -1.; if (t > 0. && movesAt(P + d * t)) t = -1.; // cars that pass by must not leave a trace in the average; the ambient occlusion of the frame has them
  if (t > 0.) { vec4 c = uPrevViewProj * vec4(P + d * t, 1.); L = textureLod(uLast, clamp(c.xy / c.w * .5 + .5, vec2(.001), vec2(.999)), 0.).rgb; } // things too small for the hierarchy, and everything that touches the surface
  else { RtHit h; rtNoLamps = place == 2; bool hit = rtTrace(q, d, 400., h); bool lid = hit && place == 2 && (h.office & 32768) != 0 && h.n.y < -.5 && uRtLevel[int(uRtRoom.w)].y > .5 && q.y + d.y * h.t > uRtLevel[int(uRtRoom.w)].x + 2.2; L = hit && !lid ? rtShade(h, q, d) : skyLight(d); if (rtPane < h.t) L *= q.y < 6.9 ? uTintShop : uTintFacade; t = hit ? h.t : 1e3; }
  E = L * PI;
  if (place == 2) { // luminaires of the floor: one of the eight that matter here, chosen by its light, with a shadow ray to a random point of it; the rest without shadows
    float W = 0., x = blueNoise(vec2(p), 7); int pick = -1; vec3 c = vec3(0.);
    for (int k = 0; k < 8; k++) { int i = rtLampNear(P, k); if (i < 0) break; vec3 l; float s; vec3 e = rtLampLight(i, P, n, l, s); float y = luma(e); if (y <= 0.) continue; W += y; float g = y / W; if (x < g) { x /= g; pick = i; c = e / y; } else x = (x - g) / max(1. - g, 1e-5); }
    if (pick >= 0) { vec3 at, I; float rad; rtLampAt(pick, at, I, rad); vec2 v = blueNoise2(vec2(p) + 31.) - .5; at.xz += v * rad * 1.77; vec3 l = at - q; float s = length(l); l /= s; // from where the ray starts: measured from P it would end in the ceiling above the lamp
      if (dot(l, n) > 0. && !rtOccludedRoom(q, l, s) && marchDepth(S, l, min(uGather.w, s * .5), int(uGather.z), blueNoise(vec2(p), 6)) < 0.) E += c * W; }
    E += rtLampRest(P, n);
  }
  if (!(E.x + E.y + E.z >= 0.)) E = vec3(0.); o = vec4(E * min(1., uGather.y / max(luma(E), 1e-9)), 1. / (1. + t));
}`;

/** true average per pixel. Out 0: rgb irradiance, a number of samples. Out 1: x mean 1 / (1 + way), y distance, zw normal */
export const gatherTime = () => /* glsl */`${HEAD}${PIXEL}
uniform sampler2D uRad, uH0, uH1; uniform vec4 uAcc; // x 1 = go on, y longest average
layout(location=0) out vec4 o0; layout(location=1) out vec4 o1;
void main() {
  ivec2 p = ivec2(gl_FragCoord.xy); o0 = o1 = vec4(0.); vec3 N3; if (placeOf(p, N3) == 0) { if (uAcc.x > .5 && glMoves(texelFetch(uSceneGloss, p, 0))) { o0 = texelFetch(uH0, p, 0); o1 = texelFetch(uH1, p, 0); } return; } float D = distance(surfaceAt(p), uCamPos); vec2 n = glOct(N3); vec4 h0 = uAcc.x > .5 ? texelFetch(uH0, p, 0) : vec4(0.), h1 = uAcc.x > .5 ? texelFetch(uH1, p, 0) : vec4(0.);
  ivec2 c = p >> uGrid.xy; vec4 s = cellPixel(c) == p ? texelFetch(uRad, c, 0) : vec4(0.); float N = h0.a;
  if (s.a > 0.) { N = min(N, uAcc.y - 1.) + 1.; h0.rgb = mix(h0.rgb, s.rgb, 1. / N); h1.x = mix(h1.x, s.a, 1. / N); }
  o0 = vec4(h0.rgb, N); o1 = vec4(h1.x, D, n);
}`;

/** blur over neighbours on the same surface; wide where the light comes from far away, narrow in corners and under things. uPassK: x largest radius (pixels), y taps, z turn of the pattern */
export const gatherBlur = () => /* glsl */`${HEAD}
uniform sampler2D uS0, uS1; uniform vec4 uPassK;
layout(location=0) out vec4 o;
void main() {
  ivec2 p = ivec2(gl_FragCoord.xy), hi = ivec2(uResolution) - 1; vec4 c = texelFetch(uS0, p, 0), g = texelFetch(uS1, p, 0); o = vec4(0.); if (g.y <= 0.) return; vec3 P = surfaceAt(p), n = glDir(g.zw); float w0 = clamp(c.a, .02, 16.), ws = w0; vec3 sum = c.rgb * w0;
  float near = 1. / max(g.x, .02) - 1., R = clamp(near * .22 / (g.y * uPixelAngle), 1.5, uPassK.x) / sqrt(1. + c.a * .04), phi = TAU * blueNoise(vec2(p), 5) + uPassK.z; int k = int(uPassK.y); vec3 a, b; glBasis(n, a, b); float wr = R * g.y * uPixelAngle; // a disc on the surface, seen in perspective
  for (int i = 0; i < 24; i++) {
    if (i >= k) break; vec2 v = vogelDisc(i, k, phi) * wr; vec4 q4 = uViewProj * vec4(P + a * v.x + b * v.y, 1.); if (q4.w < .05) continue; ivec2 q = ivec2((q4.xy / q4.w * .5 + .5) * uResolution); if (q == p || q != clamp(q, ivec2(0), hi)) continue;
    vec4 x = texelFetch(uS0, q, 0), y = texelFetch(uS1, q, 0); if (y.y <= 0. || x.a <= 0.) continue; float w = min(x.a, 16.) * exp(-1.1 * dot(v, v) / (wr * wr)) * exp(-(1. - dot(glDir(y.zw), n)) * 24.) * exp(-abs(dot(surfaceAt(q) - P, n)) / (.003 * g.y + .12 * wr + .002)); sum += x.rgb * w; ws += w; }
  o = vec4(sum / ws, max(c.a, .01));
}`;

/** out: rgb ratio for the irradiance of the uber shader, a = contact shadow of the sun; second output: the same ratio with the distance of the pixel, for the next frame */
export const composePass = () => /* glsl */`${HEAD}${MARCH}${PIXEL}
uniform sampler2D uS0, uBase, uBaseSky, uOldRatio; uniform mat4 uPrevJ; uniform vec3 uPrevCam;
uniform vec4 uMix;                   // x weight of this frame's gather (0 = none), y share of the old ratio that is lost per frame, z 1 = there is an old ratio, w 1 = the view rests
uniform vec4 uContact;               // x 1 = contact shadows, y steps, z shortest, w longest march (m)
layout(location=0) out vec4 o;
float contact(vec3 P, vec3 n, float D, ivec2 p) {
  float nl = dot(n, uSunDir); if (nl <= 0. || max3(uSunE) <= 0.) return 1.; float texel = 0.;
  for (int c = 3; c >= 0; c--) { if (c >= uShadowCount || uShadowBox[c].z < .5) continue; vec3 q = (uShadowMat[c] * vec4(P, 1.)).xyz; vec2 a = abs(q.xy - .5); if (max(a.x, a.y) < .49) texel = uShadowTexel[c]; }
  float len = clamp(texel * 3.5, uContact.z, uContact.w), px = D * uPixelAngle; if (len < px * 3.) return 1.; float t = marchDepth(P + n * (.001 + .5 * px), uSunDir, len, int(uContact.y), blueNoise(vec2(p), 1)); return t < 0. ? 1. : smoothstep(.55, 1., t / len);
}
void main() {
  ivec2 p = ivec2(gl_FragCoord.xy); o = vec4(1.); vec3 n; int place = placeOf(p, n); if (place == 0) return; vec3 P = surfaceAt(p); float D = distance(P, uCamPos); vec3 r = vec3(1.);
  if (uMix.z > .5) { vec4 h = vec4(0.); if (uMix.w > .5) h = texelFetch(uOldRatio, p, 0); else { vec4 q = uPrevJ * vec4(P, 1.); vec2 uv = q.xy / q.w * .5 + .5; if (q.w > 0. && min(uv.x, uv.y) > 0. && max(uv.x, uv.y) < 1.) { float want = distance(P, uPrevCam), s = 0.; vec2 x = uv * uResolution - .5, f = fract(x); ivec2 b = ivec2(floor(x)), hi = ivec2(uResolution) - 1;
      for (int i = 0; i < 4; i++) { ivec2 k = ivec2(i & 1, i >> 1); vec4 y = texelFetch(uOldRatio, clamp(b + k, ivec2(0), hi), 0); float w = (k.x == 1 ? f.x : 1. - f.x) * (k.y == 1 ? f.y : 1. - f.y) * step(abs(y.a - want), .02 * want + .01); h += y * w; s += w; } h = s > .05 ? h / s : vec4(0.); } }
    if (h.a > 0.) r = mix(h.rgb, vec3(1.), uMix.y); }
  if (uMix.x > 0.) { vec4 e = texelFetch(uS0, p, 0), b = texelFetch(uBase, p, 0); if (e.a > 0. && b.a > 0.) { vec3 m = b.rgb / b.a, t = e.rgb; float k = luma(m); if (place == 1) { vec4 q = texelFetch(uBaseSky, p, 0); t += max(m - q.rgb / max(q.a, 1.), 0.); } r = mix(r, clamp((t + .02 * k) / (m + .02 * k + 1e-7), vec3(.02), vec3(6.)), uMix.x); } }
  o = vec4(r, uContact.x > .5 ? contact(P, n, D, p) : 1.);
}`;
/** keeps the ratio for the next frame, with the distance that tells whether it still belongs to the same surface */
export const keepPass = () => /* glsl */`${HEAD}${PIXEL} layout(location=0) out vec4 o; void main() { ivec2 p = ivec2(gl_FragCoord.xy); vec3 n; o = placeOf(p, n) == 0 ? vec4(0.) : vec4(texelFetch(uRtfx, ivec3(p, 1), 0).rgb, distance(surfaceAt(p), uCamPos)); }`;
/** sum of the irradiance that the maps give, a = number of frames in it */
export const basePass = () => /* glsl */`${COMMON_ONLY} uniform sampler2D uS0; layout(location=0) out vec4 o; void main() { vec4 e = texelFetch(uS0, ivec2(gl_FragCoord.xy), 0); o = e.a > 0. ? vec4(e.rgb, 1.) : vec4(0.); }`;
const COMMON_ONLY = 'precision highp float;';
