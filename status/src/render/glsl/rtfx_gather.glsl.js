// Final gather of rtfx.js: every pixel collects the light that really arrives, in every frame (diffuse rays, each with a shadow ray to a lamp). The average moves along with the surfaces and grows to hundreds of rays
// per pixel while the view rests; the blur over neighbours is as wide as its noise asks for. The uber shader takes the result in place of its own guess, bent by the relief of the material. The last pass marches towards the sun for contact shadows.
import { HEAD, MARCH, LAST } from './rtfx_trace.glsl.js';
import { SKY_LIGHT } from '../sky.js';

const GEO = /* glsl */`
uniform sampler2D uGeo; // geoPass(): xy normal of the plain surface, z place, w distance
int placeOf(vec4 g) { return int(g.z + .5) & 3; }
bool movesAt(vec3 X) { vec4 q = uViewProj * vec4(X, 1.); return texelFetch(uGeo, clamp(ivec2((q.xy / q.w * .5 + .5) * uResolution), ivec2(0), ivec2(uResolution) - 1), 0).z > 3.5; }
`;

/** what the gather has to know of a pixel. xy normal of the plain surface (octahedral, world), z place: 0 nothing to gather (sky, leaves, floors without a hierarchy), 1 outside, 2 inside of the floor the camera is on, + 4 for things
 *  that move; w distance from the camera (m) */
export const geoPass = () => /* glsl */`${HEAD}
layout(location=0) out vec4 o;
void main() {
  ivec2 p = ivec2(gl_FragCoord.xy); vec4 g = texelFetch(uSceneGloss, p, 0); o = vec4(0.); if (g.w <= 0. && g.z < .5) return; float place = g.w > 0. ? (glRead(g).inside ? 2. : 1.) : mod(floor(g.z + .5), 4.);
  vec2 n = g.w > 0. ? glOct(normalize(octDecode(texelFetch(uSceneNormal, p, 0).rg) * mat3(viewMatrix))) : g.xy; o = vec4(n, place + (glMoves(g) ? 4. : 0.), distance(surfaceAt(p), uCamPos)); // mirroring surfaces keep the normal of their finish in the other target
}`;

/** Drawn once per ray and place, added up. Out 0: rgb irradiance (kilolux) that one ray and one lamp stand for, a = 1 / (1 + way of the ray). Out 1: where it comes from: luminance times the tangent of its direction, along glBasis(n).
 *  The ray tracing library with its lightmaps uses 12 samplers, here 4 more: depth, geo, noise, last picture */
export const gatherPass = RT => /* glsl */`
#define RT_LIGHTMAP
${HEAD}${RT}${SKY_LIGHT}${GEO}${MARCH}${LAST}
uniform vec4 uGather;                // x 1 = there is a last picture, y brightest radiance one ray may bring home (kilonits), z steps of the march, w its length (m)
uniform ivec4 uTurn;                 // x place that is drawn, 1 outside: only light of sky and sun, the lamps there come from the lamp map (drawn with uLampA, uLampB = 0); 2 inside: everything. y number of the ray in this frame, z rays per frame
uniform vec3 uTintShop, uTintFacade;
layout(location=0) out vec4 o0; layout(location=1) out vec4 o1;
/** the sky as a source of light (not as it is graded for the eye): the only place that looks it up */
vec3 skyLight(vec3 d) { return skyAsLight(d, skyRadianceHD(d)); }
void main() {
  ivec2 p = cellPixel(ivec2(gl_FragCoord.xy)); vec4 geo = texelFetch(uGeo, p, 0); if (int(geo.z + .5) != uTurn.x) discard; bool in_ = uTurn.x == 2; float turn = float(uTurn.y) / float(uTurn.z);
  vec3 n = glDir(geo.xy), P = surfaceAt(p), a, b, E, L; float D = geo.w, t; glBasis(n, a, b); vec2 u = fract(blueNoise2(vec2(p) + 17.) + .5 + turn), side;
  float r = sqrt(u.x), f = TAU * u.y, up = sqrt(max(1. - u.x, 1e-4)); side = r * vec2(cos(f), sin(f)); vec3 d = normalize(a * side.x + b * side.y + n * up), S = P + n * (.002 + .4 * uPixelAngle * D), q = rtStart(P, n);
  t = uGather.x > .5 ? marchDepth(S, d, uGather.w, int(uGather.z), fract(blueNoise(vec2(p), 6) + turn)) : -1.; if (t > 0. && movesAt(P + d * t)) t = -1.; // cars that pass by must not leave a trace in the average; the ambient occlusion of the frame has them
  if (t > 0.) L = lastAt(P + d * t); // things too small for the hierarchy, and everything that touches the surface
  else {
    RtHit h; rtNoLamps = in_; rtNear = freeWay(q, d); bool hit = rtTrace(q, d, 400., h), lid = hit && in_ && (h.office & 32768) != 0 && h.n.y < -.5 && uRtLevel[int(uRtRoom.w)].y > .5 && q.y + d.y * h.t > uRtLevel[int(uRtRoom.w)].x + 2.2; vec3 X = q + d * h.t;
    if (hit && !lid) { L = rtShade(h, q, d); float k = in_ && uGather.x > .5 && abs(h.ao * 255. - 254.) > .5 ? seen(X, h) : 0.; if (k > 0.) { vec3 e = lastAt(X); if (luma(e) < 4. * luma(L) + .02) L = mix(L, e, k); } } // the last picture knows the light at the hit with all that has bounced there
    else L = skyLight(d); if (rtPane < h.t) L *= q.y < 6.9 ? uTintShop : uTintFacade; t = hit ? h.t : 1e3; }
  if (!(L.x + L.y + L.z >= 0.)) L = vec3(0.); E = L * min(1., uGather.y / max(luma(L), 1e-9)) * PI; vec2 way = side * (min(1. / up, 3.) * luma(E));
  if (in_) { // luminaires of the floor: one of the eight that matter here, chosen by its light, with a shadow ray to a random point of it; the rest without shadows
    float W = 0., x = fract(blueNoise(vec2(p), 7) + turn); int pick = -1; vec3 c = vec3(0.);
    for (int k = 0; k < 8; k++) { int i = rtLampNear(P, k); if (i < 0) break; vec3 l; float s; vec3 e = rtLampLight(i, P, n, l, s); float y = luma(e); if (y <= 0.) continue; W += y; float g = y / W; if (x < g) { x /= g; pick = i; c = e / y; } else x = (x - g) / max(1. - g, 1e-5); }
    if (pick >= 0) { vec3 at, I; float rad; rtLampAt(pick, at, I, rad); vec2 v = fract(blueNoise2(vec2(p) + 31.) + turn) - .5; at.xz += v * rad * 1.77; vec3 l = at - q; float s = length(l); l /= s; rtNear = freeWay(q, l); // from where the ray starts: measured from P it would end in the ceiling above the lamp
      if (dot(l, n) > 0. && !rtOccludedRoom(q, l, s) && marchDepth(S, l, min(uGather.w, s * .5), int(uGather.z), fract(blueNoise(vec2(p), 6) + turn)) < 0.) { E += c * W; way += vec2(dot(l, a), dot(l, b)) * (W / max(dot(l, n), .33)); } }
    vec3 e = rtLampRest(P, n); if (e.x + e.y + e.z >= 0.) E += e;
  }
  if (!(E.x + E.y + E.z >= 0.)) { E = vec3(0.); way = vec2(0.); } o0 = vec4(E, 1. / (1. + t)); o1 = vec4(way, 0., 0.);
}`;

/** The average of every pixel. Out 0: rgb irradiance, a number of rays in it. Out 1: xy where it comes from (as above), z mean 1 / (1 + way), w mean square of the luminance of a frame's rays, in units of white: tells the blur how noisy the average is.
 *  Resting view: a true average per pixel. Moving view: the place of the same bit of surface in the last frame */
export const gatherTime = () => /* glsl */`${HEAD}${GEO}
uniform sampler2D uRad, uTop, uH0, uH1, uGeoOld; uniform mat4 uPrevJ, uPrevJInv; uniform vec3 uPrevCam;
uniform vec4 uAcc;                   // x 1 = there is a history, y longest average, z rays per cell in this frame, w 1 = the view rests
uniform float uWhite;                // radiance that the exposure turns into white (kilonits)
layout(location=0) out vec4 o0; layout(location=1) out vec4 o1;
void main() {
  ivec2 p = ivec2(gl_FragCoord.xy), hi = ivec2(uResolution) - 1; o0 = o1 = vec4(0.); vec4 g = texelFetch(uGeo, p, 0), h0 = vec4(0.), h1 = vec4(0.); int place = placeOf(g); if (place == 0 || g.z > 3.5) return; vec3 n = glDir(g.xy), P = surfaceAt(p); float N = 0.;
  if (uAcc.x > .5) {
    if (uAcc.w > .5) { for (int i = 0; i < 5; i++) { ivec2 q = clamp(p + ivec2(i == 1 ? 1 : i == 2 ? -1 : 0, i == 3 ? 1 : i == 4 ? -1 : 0), ivec2(0), hi); vec4 y = texelFetch(uGeoOld, q, 0); if (y.z == g.z && abs(y.w - g.w) < .02 * g.w + .01 && dot(glDir(y.xy), n) > .9) { h0 = texelFetch(uH0, q, 0); h1 = texelFetch(uH1, q, 0); N = i > 0 ? min(h0.a, 8.) : h0.a; if (N > 0.) break; } } } // silhouettes: the jitter shows now this surface, now another
    else { vec4 c = uPrevJ * vec4(P, 1.); vec2 uv = c.xy / c.w * .5 + .5; if (c.w > 0. && min(uv.x, uv.y) > 0. && max(uv.x, uv.y) < 1.) {
      vec4 e = uPrevJInv * vec4(uv * 2. - 1., uClipFar < .5 ? .5 : -.5, 1.); vec3 d = normalize(e.xyz / e.w - uPrevCam); vec2 x = uv * uResolution - .5, f = fract(x); ivec2 b = ivec2(floor(x)); float s = 0.;
      for (int i = 0; i < 4; i++) { ivec2 k = ivec2(i & 1, i >> 1), q = clamp(b + k, ivec2(0), hi); float w = (k.x == 1 ? f.x : 1. - f.x) * (k.y == 1 ? f.y : 1. - f.y); if (w < .004) continue; vec4 y = texelFetch(uGeoOld, q, 0); if (y.z != g.z || abs(dot(uPrevCam + d * y.w - P, n)) > .006 * g.w + .012 || dot(glDir(y.xy), n) < .85) continue;
        vec4 z = texelFetch(uH0, q, 0); if (z.a <= 0.) continue; h0 += z * w; h1 += texelFetch(uH1, q, 0) * w; s += w; }
      if (s > .02) { h0 /= s; h1 /= s; N = h0.a * min(1., s * 2.); } } } }
  N = min(N, uAcc.y); ivec2 c = p >> uGrid.xy; vec4 s = cellPixel(c) == p ? texelFetch(uRad, c, 0) / uAcc.z : vec4(0.);
  if (s.a > 0.) { vec2 way = texelFetch(uTop, c, 0).rg / uAcc.z; float lim = PI * uWhite * (10. + 2. * N), k = min(1., lim / max(luma(s.rgb), 1e-9)), a = uAcc.z / (N + uAcc.z); N += uAcc.z; h0.rgb = mix(h0.rgb, s.rgb * k, a); float y = luma(s.rgb) * k / (PI * uWhite); h1 = mix(h1, vec4(way * k, s.a, min(y * y, 6e4)), a); } // a limit that grows with the average: rare bright rays cannot make dots, and little light is lost
  o0 = vec4(h0.rgb, N); o1 = h1;
}`;

/** Blur over neighbours on the same surface, three times in a row (uPassK: x largest radius in pixels, y taps, z number of the pass, w its share of the radius). As wide as the noise of the average asks for, so it ends by itself while the
 *  view rests; never wider than the light allows: narrow in corners and under things, where it comes from close by. last: straight into layer 1 of the result, a = how far to trust it */
export const gatherBlur = last => /* glsl */`${last ? '#define LAST\n' : ''}${HEAD}${GEO}
uniform sampler2D uS0, uS1; uniform vec4 uPassK, uMix, uAcc; uniform float uWhite; // uMix.x how far to trust the gathered light, uAcc.z rays per cell and frame
layout(location=0) out vec4 o0;
#ifndef LAST
layout(location=1) out vec4 o1;
#else
vec4 o1;
#endif
/** variance of one frame at a pixel, in units of white */
float spread(vec4 c, vec4 e) { float m = luma(c.rgb) / (PI * uWhite); return max(e.w - m * m, 0.); }
void main() {
  ivec2 p = ivec2(gl_FragCoord.xy), hi = ivec2(uResolution) - 1; vec4 g = texelFetch(uGeo, p, 0); o0 = o1 = vec4(0.); if (placeOf(g) == 0 || g.z > 3.5) return; vec4 c = texelFetch(uS0, p, 0), e = texelFetch(uS1, p, 0); vec3 n = glDir(g.xy), P = surfaceAt(p);
  float D = g.w, w0 = clamp(c.a, .02, 16.), ws = w0, N = max(c.a, .5), m = max(luma(c.rgb) / (PI * uWhite), 1e-4), v = spread(c, e), phi = TAU * blueNoise(vec2(p), 5 + int(uPassK.z)); vec4 sum = c * w0, sd = e * w0; int k = int(uPassK.y);
  if (uPassK.z < .5) { float k1 = 1.; for (int i = 0; i < 4; i++) { ivec2 q = clamp(p + ivec2(vogelDisc(i, 4, phi) * 5.), ivec2(0), hi); vec4 x = texelFetch(uS0, q, 0); if (x.a <= 0.) continue; float y = spread(x, texelFetch(uS1, q, 0)); v += y; k1 += 1.; m = max(m, luma(x.rgb) * .5 / (PI * uWhite)); } v /= k1; } // rare bright rays: most pixels have not met one yet, but a neighbour has
  float noise = sqrt(v * uAcc.z / (N * m * m) + 4. / (N * (1. + .25 * N))), near = c.a > 0. ? 1. / max(e.z, .02) - 1. : 1., R = min(clamp(near * .22 / (D * uPixelAngle), 1.5, uPassK.x), noise * 28.) * uPassK.w; // 28: what is left after averaging that many pixels is 2 %
  if (R > .6) { vec3 a, b; glBasis(n, a, b); float wr = R * D * uPixelAngle; // a disc on the surface, seen in perspective
    for (int i = 0; i < 16; i++) {
      if (i >= k) break; vec2 v2 = vogelDisc(i, k, phi) * wr; vec4 q4 = uViewProj * vec4(P + a * v2.x + b * v2.y, 1.); if (q4.w < .05) continue; ivec2 q = ivec2((q4.xy / q4.w * .5 + .5) * uResolution); if (q == p || q != clamp(q, ivec2(0), hi)) continue;
      vec4 y = texelFetch(uGeo, q, 0); if (y.z != g.z) continue; vec4 x = texelFetch(uS0, q, 0); if (x.a <= 0.) continue; vec3 Q = uCamPos + normalize(worldFromDepth((vec2(q) + .5) / uResolution, .5) - uCamPos) * y.w;
      float w = min(x.a, 16.) * exp(-1.1 * dot(v2, v2) / (wr * wr)) * exp(-(1. - dot(glDir(y.xy), n)) * 24.) * exp(-abs(dot(Q - P, n)) / (.003 * D + .12 * wr + .002)); sum += x * w; sd += texelFetch(uS1, q, 0) * w; ws += w; } }
  if (sum.a <= 0.) { ws = 0.; for (int i = 0; i < 25; i++) { // nothing alike around, as on the keys of a keyboard: whatever is next to it
    ivec2 d = ivec2(i % 5, i / 5) - 2, q = clamp(p + d, ivec2(0), hi); vec4 y = texelFetch(uGeo, q, 0); if (y.z != g.z || abs(y.w - g.w) > .05 * g.w) continue; vec4 x = texelFetch(uS0, q, 0); if (x.a <= 0.) continue; float w = exp(-.5 * float(d.x * d.x + d.y * d.y)) * (.1 + max(dot(glDir(y.xy), n), 0.)); sum += x * w; ws += w; } }
  if (sum.a <= 0.) return; o0 = vec4(sum.rgb / ws, max(c.a > 0. ? c.a : min(sum.a / ws, 2.), .01)); o1 = sd / ws;
#ifdef LAST
  o0.a = uMix.x;
#endif
}`;

/** layer 2: x contact shadow of the sun, yz where the gathered light comes from (as a slope: E(n') = E(n) (n n' + yz tangents)), w the normal it was gathered for: 0 plain surface */
export const composePass = () => /* glsl */`${HEAD}${GEO}${MARCH}
uniform sampler2D uS0, uS1; uniform vec4 uMix; // x 1 = there is gathered light
uniform vec4 uContact;               // x 1 = contact shadows, y steps, z shortest, w longest march (m)
layout(location=0) out vec4 o;
float contact(vec3 P, vec3 n, float D, ivec2 p) {
  float nl = dot(n, uSunDir); if (nl <= 0. || max3(uSunE) <= 0.) return 1.; float texel = 0.;
  for (int c = 3; c >= 0; c--) { if (c >= uShadowCount || uShadowBox[c].z < .5) continue; vec3 q = (uShadowMat[c] * vec4(P, 1.)).xyz; vec2 a = abs(q.xy - .5); if (max(a.x, a.y) < .49) texel = uShadowTexel[c]; }
  float len = clamp(texel * 3.5, uContact.z, uContact.w), px = D * uPixelAngle; if (len < px * 3.) return 1.; float t = marchDepth(P + n * (.001 + .5 * px), uSunDir, len, int(uContact.y), blueNoise(vec2(p), 1)); return t < 0. ? 1. : smoothstep(.55, 1., t / len);
}
void main() {
  ivec2 p = ivec2(gl_FragCoord.xy); o = vec4(1., 0., 0., 0.); vec4 g = texelFetch(uGeo, p, 0); if (placeOf(g) == 0) return; vec3 n = glDir(g.xy);
  if (uMix.x > 0.) { vec4 c = texelFetch(uS0, p, 0); if (c.a > 0.) o.yz = clamp(texelFetch(uS1, p, 0).xy / max(luma(c.rgb), 1e-7), vec2(-2.5), vec2(2.5)); } if (uContact.x > .5) o.x = contact(surfaceAt(p), n, g.w, p);
}`;
