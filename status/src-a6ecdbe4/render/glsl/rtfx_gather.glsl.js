// Final gather of rtfx.js: every pixel collects the light that really arrives, in every frame (diffuse rays, each with a shadow ray to a lamp). The average moves along with the surfaces and grows to hundreds of rays
// per pixel while the view rests; the blur over neighbours is as wide as its noise asks for. The uber shader takes the result in place of its own guess, bent by the relief of the material. The last pass marches towards the sun for contact shadows.
import { HEAD, MARCH, LAST } from './rtfx_trace.glsl.js';
import { SKY_LIGHT } from '../sky.js';

const GEO = /* glsl */`
uniform sampler2D uGeo; // geoPass(): xy normal of the plain surface, z place, w distance
uniform ivec2 uHalf;    // x 1 = the gather has a texel for every second pixel in x and y (screens with small pixels), 0 = for every pixel; y the same for the last frame
int placeOf(vec4 g) { return int(g.z + .5) & 3; }
/** the pixel that a texel of the gather stands for; the texel for a point of the world; where the surface of a texel is */
ivec2 pixelOf(ivec2 q) { return q << uHalf.x; }
ivec2 texelAt(vec3 X) { vec4 q = uViewProj * vec4(X, 1.); return clamp(ivec2((q.xy / q.w * .5 + .5) * uResolution) >> uHalf.x, ivec2(0), textureSize(uGeo, 0) - 1); }
vec3 pointOf(ivec2 q, float dist) { return uCamPos + normalize(worldFromDepth((vec2(pixelOf(q)) + .5) / uResolution, .5) - uCamPos) * dist; }
bool movesAt(vec3 X) { return texelFetch(uGeo, texelAt(X), 0).z > 3.5; }
`;
/** Outside nearly all light is the sky, and by dusk that is blue above and orange at the horizon: a few rays would paint every white wall in both colours. How much light the whole sky gives is known exactly, though (uSkySH), so the rays
 *  only have to find out how much of it is hidden: gatherTime() */
const FREE = /* glsl */`
/** light of the sky above the horizon on a surface that nothing covers (kilolux); the ground of uSkySH is even */
vec3 skyFree(vec3 n) { // skyIrradiance(n) of sky.js less its lower half
  vec3 all = uSkySH[0] + uSkySH[1] * n.y + uSkySH[2] * n.z + uSkySH[3] * n.x + uSkySH[4] * (n.x * n.y) + uSkySH[5] * (n.y * n.z) + uSkySH[6] * (3. * n.z * n.z - 1.) + uSkySH[7] * (n.x * n.z) + uSkySH[8] * (n.x * n.x - n.y * n.y), down = uSkySH[0] - uSkySH[1] - uSkySH[6] - uSkySH[8];
  return max(all - max(down, 0.) * (.5 - .5 * n.y), vec3(1e-7));
}
`;
/** what the gather has to know of a pixel. xy normal of the plain surface (octahedral, world), z place: 0 nothing to gather (sky, leaves, floors without a hierarchy), 1 outside, 2 inside of the floor the camera is on, + 4 for things
 *  that move; w distance from the camera (m) */
const GEO_OF = /* glsl */`
vec4 geoOf(ivec2 p) {
  vec4 g = texelFetch(uSceneGloss, p, 0); if (g.w <= 0. && g.z < .5) return vec4(0.); float place = g.w > 0. ? (glRead(g).inside ? 2. : 1.) : mod(floor(g.z + .5), 4.);
  vec3 X = surfaceAt(p); if (place > 1.5 && stairs(X)) return vec4(0.);
  vec2 n = g.w > 0. ? glOct(normalize(octDecode(texelFetch(uSceneNormal, p, 0).rg) * mat3(viewMatrix))) : glUnfine(g.xy); return vec4(n, place + (glMoves(g) ? 4. : 0.), distance(X, uCamPos)); // mirroring surfaces keep the normal of their finish in the other target
}
`;
/** the average at a pixel g: its own texel, or the four around it as far as they lie on the same surface. Returns their weight, 0 = nothing alike */
const AVERAGE = /* glsl */`
uniform sampler2D uS0, uS1;
float averageAt(ivec2 p, vec4 g, vec3 P, vec3 n, out vec4 c, out vec4 e) {
  c = e = vec4(0.); if (uHalf.x == 0) { c = texelFetch(uS0, p, 0); e = texelFetch(uS1, p, 0); return c.a > 0. ? 1. : 0.; } ivec2 b = p >> 1, hi = textureSize(uGeo, 0) - 1; vec2 f = .5 * vec2(p & 1); float s = 0.;
  for (int i = 0; i < 4; i++) {
    ivec2 k = ivec2(i & 1, i >> 1), q = min(b + k, hi); float w = (k.x == 1 ? f.x : 1. - f.x) * (k.y == 1 ? f.y : 1. - f.y); if (w <= 0.) continue; vec4 y = texelFetch(uGeo, q, 0); if (y.z != g.z) continue; vec4 x = texelFetch(uS0, q, 0); if (x.a <= 0.) continue;
    w *= exp(-(1. - dot(glDir(y.xy), n)) * 24. - abs(dot(pointOf(q, y.w) - P, n)) / (.0015 * g.w + .002)); c += x * w; e += texelFetch(uS1, q, 0) * w; s += w; }
  if (s < .01) { c = e = vec4(0.); return 0.; } c /= s; e /= s; return s;
}
`;

/** geoOf() for every texel of the gather */
export const geoPass = () => /* glsl */`${HEAD}${GEO}${GEO_OF}
layout(location=0) out vec4 o;
void main() { o = geoOf(pixelOf(ivec2(gl_FragCoord.xy))); }`;

/** Where the light of a room comes from by day: its windows, and what the sun paints on floor and walls (rtfx_guide.js finds both). Windows are large, so a share of the rays aims at them. The patches in the sun are small and a hundred
 *  times as bright as the rest: noise, if rays have to find them by chance. They are known as points instead, up to 64 ends of sun beams, and every pixel connects to one of them like to a lamp. Close by the points are too few, there the
 *  rays do it: what a ray finds in the sun counts for the share that the connection leaves (balance heuristic), so nothing is missing and nothing counts twice */
const GUIDE = /* glsl */`
#define SHARE_WIN .7
#define NEAR_SPOT .4
uniform vec4 uWinA[8], uWinB[8], uSpot[64], uSpotN[64], uGuide; // windows: ends in the plan (world x z x z), outside on the right; lower and upper edge, weight, m² of the sun's beam. Spots: place, colour (three bytes); normal. x windows, y spots, z how many of them stand for one m² across the sun, w how many a pixel looks at
uniform float uWhite;                // radiance that the exposure turns into white (kilonits)
float gWin = 0., gSum, gGain[8];     // share of the rays for windows, sum of their weights, weight of every one
/** what a window is worth here: seen as an area light in one piece */
float worth(int i, vec3 P, vec3 n) {
  vec4 A = uWinA[i], B = uWinB[i]; vec2 e = A.zw - A.xy; vec3 q = vec3(.5 * (A.x + A.z), .5 * (B.x + B.y), .5 * (A.y + A.w)) - P; float l = length(e), d2 = dot(q, q), out_ = (q.x * -e.y + q.z * e.x) / l, h = .5 * (B.y - B.x), side = .5 * abs(dot(n.xz, e)) + abs(n.y) * h;
  return out_ < .02 ? 0. : (max(dot(q, n), 0.) + .5 * max(side - abs(dot(q, n)), 0.)) * out_ * l * 2. * h / ((d2 + .15 * l * h) * (d2 + .15 * l * h));
}
void guideAt(vec3 P, vec3 n) { gSum = 0.; for (int i = 0; i < 8; i++) { float w = float(i) < uGuide.x ? worth(i, P, n) : 0.; gGain[i] = w; gSum += w; } float sky = gSum * max(luma(uSkyZen), luma(uSkyLow[0])); gWin = SHARE_WIN * sky / (1.12 * sky + .3 * uWhite + 1e-7); } // the rest: what the walls send back
/** where a line through P crosses the plane of window i (way along it, 0 = not from inside to outside or beside the pane); k its cosine there, l the width of the window */
float cross_(int i, vec3 P, vec3 d, out float k, out float l) {
  vec4 A = uWinA[i], B = uWinB[i]; vec2 e = A.zw - A.xy; l = length(e); k = (d.x * -e.y + d.z * e.x) / l; if (k < 1e-4) return 0.; float t = ((A.x - P.x) * -e.y + (A.y - P.z) * e.x) / (l * k); vec3 q = P + d * t; float x = dot(q.xz - A.xy, e) / (l * l);
  return t > 0. && x >= 0. && x <= 1. && q.y >= B.x && q.y <= B.y ? t : 0.;
}
/** how likely per steradian the windows are to send a ray in direction d */
float chance(vec3 P, vec3 d) { float c = 0., k, l; if (gWin > 0.) for (int i = 0; i < 8; i++) { if (gGain[i] <= 0.) continue; float t = cross_(i, P, d, k, l); if (t > 0.) c += gGain[i] * t * t / (k * l * (uWinB[i].y - uWinB[i].x)); } return gWin > 0. ? gWin * c / gSum : 0.; }
/** does the sun reach X through one of the windows whose beams were followed */
bool beamed(vec3 X) { float k, l; for (int i = 0; i < 8; i++) if (float(i) < uGuide.x && uWinB[i].w > 0. && cross_(i, X, uSunDir, k, l) > 0.) return true; return false; }
/** share of a point in the sun that the connection stands for. up, down: cosines at the pixel and at the point, towards each other; c: cosine to the sun there */
float known(float up, float down, float c, float d2) { float a = up * INV_PI * (1. - gWin), b = uGuide.z * c * d2 / max(down, 1e-3); return d2 < NEAR_SPOT * NEAR_SPOT ? 0. : b / (a + b + 1e-9); }
/** a direction; x chooses the way, u the place on it */
vec3 guided(vec3 P, vec3 n, vec3 a, vec3 b, vec2 u, float x) {
  if (x < gWin) { float y = x * gSum / gWin; for (int i = 0; i < 8; i++) { if (gGain[i] <= 0.) continue; y -= gGain[i]; if (y < 0.) { vec4 A = uWinA[i], B = uWinB[i]; vec2 e = mix(A.xy, A.zw, u.x); return normalize(vec3(e.x, mix(B.x, B.y, u.y), e.y) - P); } } }
  float r = sqrt(u.x), f = TAU * u.y; return normalize(a * (r * cos(f)) + b * (r * sin(f)) + n * sqrt(max(1. - u.x, 1e-4)));
}
`;

/** one of many sources, drawn in proportion to its light: offer(light, share, number) for each of them, then gPick is the one, and gC * gW stands for the light of all. share: below 1 for sources that are mostly hidden, so they are drawn less often and count more then */
const DRAW = /* glsl */`
#define SPOT 65536
float gW = 0., gX; int gPick = -1; vec3 gC = vec3(0.);
void offer(vec3 e, float share, int id) { float y = luma(e) * share; if (!(y > 0.)) return; gW += y; float g = y / gW; if (gX < g) { gX /= g; gPick = id; gC = e / y; } else gX = (gX - g) / max(1. - g, 1e-5); }
/** luminaires: the 16 of this square of the floor, and one of all others. aim(): where the shadow ray goes */
void lamps(vec3 P, vec3 n, float r) { RtLight l; for (int k = 0; k < 16; k++) { int i = rtLightNear(P, k); if (i < 0) break; rtLight(i, l); offer(rtLightGuess(l, P, n), 1., i); } float pdf; int i = rtLightFar(r, pdf); if (i >= 0) { rtLight(i, l); offer(rtLightGuess(l, P, n) / pdf, .3, i); } }
vec3 aim(int i, vec2 u) { RtLight l; rtLight(i, l); return rtLightPoint(l, u); }
`;

/** Drawn once per ray and place, added up by gatherAdd. Out xy: rgb irradiance (kilolux) that one ray and one lamp stand for, a = 1 / (1 + way of the ray), never 0: a ray that brings nothing counts too.
 *  Out zw, inside: where it comes from: luminance times the tangent of its direction, along glBasis(n). Outside: rgb light of the sky in this direction, hidden or not, a luminance of what has arrived of it.
 *  The ray tracing library with its lightmaps uses 12 samplers, here 4 more: depth, geo, noise, last picture */
export const gatherPass = RT => /* glsl */`
#define RT_LIGHTMAP
${HEAD}${RT}${SKY_LIGHT}${GEO}${MARCH}${LAST}${GUIDE}${DRAW}
uniform vec4 uGather;                // x 1 = there is a last picture, y brightest radiance one ray may bring home (kilonits), z steps of the march, w its length (m)
uniform ivec4 uTurn;                 // x place that is drawn, 1 outside: only light of sky and sun, the lamps there come from the lamp map (drawn with uLampA, uLampB = 0); 2 inside: everything. y number of the ray in this frame, z rays per frame
uniform vec3 uTintShop, uTintFacade;
layout(location=0) out highp uvec4 o; // two halves in every number
/** the sky as a source of light (not as it is graded for the eye), just as uSkySH counts it: the far view that is painted into uEnv (a = 1) and the veil of the blue hour have no filter */
vec3 skyLight(vec3 d) { vec4 e = textureLod(uEnv, d, 0.); if (d.y > 0.) e.rgb = mix(fullSky(d), e.rgb, e.a); return skyLit(d, e); }
void main() {
  ivec2 p = cellPixel(ivec2(gl_FragCoord.xy)); vec4 geo = texelFetch(uGeo, p, 0); if (int(geo.z + .5) != uTurn.x) discard; bool in_ = uTurn.x == 2; float turn = float(uTurn.y) / float(uTurn.z);
  vec3 n = glDir(geo.xy), P = surfaceAt(pixelOf(p)), a, b, E = vec3(0.), L; float D = geo.w, t, sure = 1e-4; glBasis(n, a, b); if (in_ && uGuide.x > .5) guideAt(P, n);
  vec3 d = guided(P, n, a, b, fract(blueNoise2(vec2(p) + 17.) + .5 + turn), fract(blueNoise(vec2(p), 8) + turn)), S = P + n * (.002 + .4 * uPixelAngle * D), q = rtStart(P, n); float up = dot(d, n), seen_ = 0.; vec2 way = vec2(0.); vec3 sky = vec3(0.);
  float most = in_ ? min(uGather.y, 8. * uWhite + 2. * INV_PI * luma(uSunE)) : 4. * uWhite; // brightest a thing may be that a ray meets: a white wall in the sun and a bit. What glows beyond that is a lamp that the ray has met by chance
  if (up > 1e-3) {
    t = uGather.x > .5 ? marchDepth(S, d, uGather.w, int(uGather.z), fract(blueNoise(vec2(p), 6) + turn)) : -1.; if (t > 0. && movesAt(P + d * t)) t = -1.; // cars that pass by must not leave a trace in the average; the ambient occlusion of the frame has them
    if (t > 0.) { L = lastAt(P + d * t); if (!in_) L *= min(1., 1.2 * INV_PI * (luma(uSunE) + luma(skyIrradiance(vec3(0., 1., 0.)))) / max(luma(L), 1e-9)); } // things too small for the hierarchy, and everything that touches the surface. Outside without its lamps, they are in their map
    else {
      RtHit h; rtNoLamps = true; rtNear = freeWay(q, d); bool hit = rtTrace(q, d, 400., h); float e = in_ ? rtExit(q, d, h.t) : RT_FAR; bool away = e < RT_FAR, lid = !away && hit && in_ && (h.office & 32768) != 0 && h.n.y < -.5 && uRtLevel[int(uRtRoom.w)].y > .5 && q.y + d.y * h.t > uRtLevel[int(uRtRoom.w)].x + 2.2;
      if (away) { L = rtBeyond(q + d * e, d); h.t = e; hit = true; } // through a stairwell to another floor
      else if (hit && !lid) { vec3 X = q + d * h.t; L = rtShade(h, q, d); vec3 rest = vec3(1.); if (in_ && uGuide.y > .5 && (h.office & 32768) != 0 && luma(rtSunPart) > 0. && beamed(X)) rest -= min(rtSunPart / max(L, vec3(1e-9)), 1.) * known(up, abs(dot(h.n, d)), dot(h.n, uSunDir), h.t * h.t);
        float k = in_ && uGather.x > .5 && abs(h.ao * 255. - 254.) > .5 ? seen(X, h) : 0.; if (k > 0.) { vec3 e = lastAt(X); if (luma(e) < 4. * luma(L) + .02) L = mix(L, e, k); } L *= rest; } // the last picture knows the light at the hit with all that has bounced there
      else { L = skyLight(d); most = 1e9; if (d.y > 0.) sky = L; } if (rtPane < h.t) L *= q.y < uHouseRise.x ? uTintShop : uTintFacade; t = hit ? h.t : 1e3; seen_ = luma(L); }
    float w = up * INV_PI; w /= w * (1. - gWin) + chance(P, d);
    if (!(L.x + L.y + L.z >= 0.)) L = vec3(0.); E = L * min(1., most / max(luma(L), 1e-9)) * (PI * w); if (!in_ && d.y > 0.) { seen_ *= sky.g > 0. ? PI * w : 0.; sky = (sky.g > 0. ? sky : skyLight(d)) * (PI * w); } way = vec2(dot(d, a), dot(d, b)) * (min(1. / up, 3.) * luma(E)); sure = max(w / (1. + t), 1e-4); }
  if (in_) { // the known sources: the luminaires that matter here, and spots in the sun. One of them, drawn by the light it would give, gets a shadow ray and stands for all
    gX = fract(blueNoise(vec2(p), 7) + turn); lamps(P, n, fract(blueNoise(vec2(p), 10) + turn));
    int m = int(uGuide.y), many = min(m, int(uGuide.w)), first = int(fract(blueNoise(vec2(p), 9) + turn) * float(m)); vec3 beam = uSunE * uRtGlassT * (INV_PI / max(uGuide.z, 1e-9));
    for (int i = 0; i < 24; i++) { if (i >= many) break; int j = (first + i) % m; vec4 X = uSpot[j], N = uSpotN[j]; vec3 v = X.xyz - P; float d2 = dot(v, v), r = inversesqrt(d2), u = dot(v, n) * r, w = -dot(v, N.xyz) * r;
      if (u > 0. && w > 0.) offer(beam * vec3(mod(X.w, 256.), mod(floor(X.w / 256.), 256.), floor(X.w / 65536.)) * (u * w * r * r * known(u, w, N.w, d2) / 255.), 1., SPOT + j); }
    if (gPick >= 0) { vec3 l = (gPick >= SPOT ? uSpot[gPick - SPOT].xyz + uSpotN[gPick - SPOT].xyz * .012 : aim(gPick, fract(blueNoise2(vec2(p) + 31.) + turn))) - q; float s = length(l); l /= s; rtNear = freeWay(q, l); // from where the ray starts: measured from P it would end in the ceiling above the lamp
      if (dot(l, n) > 0. && !rtOccludedRoom(q, l, s) && marchDepth(S, l, min(uGather.w, s * .5), int(uGather.z), fract(blueNoise(vec2(p), 6) + turn)) < 0.) { E += gC * gW; way += vec2(dot(l, a), dot(l, b)) * (luma(gC) * gW / max(dot(l, n), .33)); } }
  }
  if (!(E.x + E.y + E.z >= 0.)) { E = vec3(0.); way = vec2(0.); } vec4 F = in_ ? vec4(way, 0., 0.) : vec4(sky, sky.g > 0. ? min(seen_, luma(sky)) : 0.); o = uvec4(packHalf2x16(E.rg), packHalf2x16(vec2(E.b, sure)), packHalf2x16(F.rg), packHalf2x16(F.ba));
}`;

/** Adds the rays of gatherPass to those of this frame, drawn with blending. gatherPass itself has one output: Direct3D translates a program with two of them again in its first draw, and there that takes seconds in which the whole browser stands still */
export const gatherAdd = () => /* glsl */`
uniform highp usampler2D uRad; layout(location=0) out vec4 o0; layout(location=1) out vec4 o1;
void main() { uvec4 u = texelFetch(uRad, ivec2(gl_FragCoord.xy), 0); o0 = vec4(unpackHalf2x16(u.x), unpackHalf2x16(u.y)); o1 = vec4(unpackHalf2x16(u.z), unpackHalf2x16(u.w)); }`;

/** The average of every pixel. Out 0: rgb irradiance, a number of rays in it. Out 1: xy where it comes from (as above), z mean 1 / (1 + way), w mean square of the luminance of a frame's rays, in units of white: tells the blur how noisy the average is.
 *  Resting view: a true average per pixel. Moving view: the place of the same bit of surface in the last frame.
 *  Outside, x of out 1 is something else: how much of the sky the pixel sees. With F = light of the free sky and f = what the ray would have brought if nothing had been in its way, a ray counts as what it has brought - x (f - F). The mean
 *  is the same whatever x is, the noise is not: where nothing hides the sky (x = 1) every single ray gives exactly F, colour and all. Half hidden: a third less noise in brightness, half as much in colour. What is left of the
 *  colour noise goes because the average starts from the colour (not the brightness) of the last result, which the blur has been over. The same inside: lamps are warm and daylight is blue, so a ray more or less into the daylight
 *  at the end of a corridor changes the colour far more than the brightness, and the width of the blur goes by the brightness */
export const gatherTime = () => /* glsl */`${HEAD}${GEO}${FREE}
uniform sampler2D uRad, uTop, uH0, uH1, uGeoOld; uniform highp sampler2DArray uWas; uniform mat4 uPrevJ, uPrevJInv; uniform vec3 uPrevCam;
uniform vec4 uAcc;                   // x 1 = there is a history, y longest average, z rays per cell in this frame, w 1 = the view rests and the history has the same size
uniform float uWhite;                // radiance that the exposure turns into white (kilonits)
layout(location=0) out vec4 o0; layout(location=1) out vec4 o1;
void main() {
  ivec2 p = ivec2(gl_FragCoord.xy), hi = textureSize(uGeoOld, 0) - 1; o0 = o1 = vec4(0.); vec4 g = texelFetch(uGeo, p, 0), h0 = vec4(0.), h1 = vec4(0.); int place = placeOf(g); if (place == 0 || g.z > 3.5) return; vec3 n = glDir(g.xy), P = surfaceAt(pixelOf(p)); float N = 0., best = 0.; ivec2 at = ivec2(0);
  if (uAcc.x > .5) {
    if (uAcc.w > .5) { for (int i = 0; i < 5; i++) { ivec2 q = clamp(p + ivec2(i == 1 ? 1 : i == 2 ? -1 : 0, i == 3 ? 1 : i == 4 ? -1 : 0), ivec2(0), hi); vec4 y = texelFetch(uGeoOld, q, 0); if (y.z == g.z && abs(y.w - g.w) < .02 * g.w + .01 && dot(glDir(y.xy), n) > .9) { h0 = texelFetch(uH0, q, 0); h1 = texelFetch(uH1, q, 0); N = i > 0 ? min(h0.a, 8.) : h0.a; at = q << uHalf.x; if (N > 0.) break; } } } // silhouettes: the jitter shows now this surface, now another
    else { vec4 c = uPrevJ * vec4(P, 1.); vec2 uv = c.xy / c.w * .5 + .5; if (c.w > 0. && min(uv.x, uv.y) > 0. && max(uv.x, uv.y) < 1.) {
      vec4 e = uPrevJInv * vec4(uv * 2. - 1., uClipFar < .5 ? .5 : -.5, 1.); vec3 d = normalize(e.xyz / e.w - uPrevCam); vec2 x = uv * vec2(hi + 1) - (uHalf.y == 0 ? .5 : .25), f = fract(x); ivec2 b = ivec2(floor(x)); float s = 0.;
      for (int i = 0; i < 4; i++) { ivec2 k = ivec2(i & 1, i >> 1), q = clamp(b + k, ivec2(0), hi); float w = (k.x == 1 ? f.x : 1. - f.x) * (k.y == 1 ? f.y : 1. - f.y); if (w < .004) continue; vec4 y = texelFetch(uGeoOld, q, 0); if (y.z != g.z || abs(dot(uPrevCam + d * y.w - P, n)) > .006 * g.w + .012 || dot(glDir(y.xy), n) < .85) continue;
        vec4 z = texelFetch(uH0, q, 0); if (z.a <= 0.) continue; h0 += z * w; h1 += texelFetch(uH1, q, 0) * w; s += w; if (w > best) { best = w; at = q << uHalf.y; } }
      if (s > .02) { h0 /= s; h1 /= s; N = h0.a * min(1., s * 2.); } } } }
  N = min(N, uAcc.y); ivec2 c = p >> uGrid.xy; vec4 s = cellPixel(c) == p ? texelFetch(uRad, c, 0) / uAcc.z : vec4(0.);
  if (N > 0. && N < 160.) { vec3 z = texelFetch(uWas, ivec3(at, 1), 0).rgb; float y = luma(z), y0 = luma(h0.rgb); if (y > 0. && y0 > 0.) h0.rgb = mix(h0.rgb, z * (y0 / y), min(2. - N / 80., 1.)); }
  if (s.a > 0.) {
    vec4 x = texelFetch(uTop, c, 0) / uAcc.z; vec2 way = x.xy;
    if (place == 1) {
      vec3 F = skyFree(n); float y = luma(x.rgb), f = 1. / luma(F), w = min(y * y * f * f, 16.), W = N + w, open = h1.x * N + w * (y > 0. ? x.a / y : 0.); // bright directions tell most
      if (N < 8.) for (int i = 0; i < 4; i++) { ivec2 e = c + ivec2(i == 0 ? 1 : i == 1 ? -1 : 0, i == 2 ? 1 : i == 3 ? -1 : 0); if (e != clamp(e, ivec2(0), textureSize(uTop, 0) - 1)) continue; vec4 h = texelFetch(uGeo, min(cellPixel(e), textureSize(uGeo, 0) - 1), 0); if (h.z != g.z || dot(glDir(h.xy), n) < .9 || abs(h.w - g.w) > .1 * g.w) continue;
        vec4 z = texelFetch(uTop, e, 0) / uAcc.z; float b = luma(z.rgb), v = min(b * b * f * f, 16.); open += v * (b > 0. ? z.a / b : 0.); W += v; }
      way = vec2(W > 0. ? open / W : 1., 0.); s.rgb -= way.x * (x.rgb - F); }
    float lim = PI * uWhite * (10. + 2. * N), k = min(1., lim / max(abs(luma(s.rgb)), 1e-9)), a = uAcc.z / (N + uAcc.z); N += uAcc.z; h0.rgb = mix(h0.rgb, s.rgb * k, a); float y = luma(s.rgb) * k / (PI * uWhite); h1 = mix(h1, vec4(way * k, s.a, min(y * y, 6e4)), a); if (place == 1) h1.xy = way; } // a limit that grows with the average: rare bright rays cannot make dots, and little light is lost
  o0 = vec4(h0.rgb, N); o1 = h1;
}`;

/** Blur over neighbours on the same surface, three times in a row (uPassK: x largest radius in pixels, y taps, z number of the pass, w its share of the radius). As wide as the noise of the average asks for, so it ends by itself while the
 *  view rests; never wider than the light allows: narrow in corners and under things, where it comes from close by. last: straight into layer 1 of the result, a = how far to trust it: the more rays, the more */
export const gatherBlur = last => /* glsl */`${last ? '#define LAST\n' : ''}${HEAD}${GEO}${GEO_OF}${AVERAGE}
uniform vec4 uPassK, uMix, uAcc; uniform float uWhite; // uMix.x how far to trust the gathered light, uAcc.z rays per cell and frame
layout(location=0) out vec4 o0;
#ifndef LAST
layout(location=1) out vec4 o1;
#else
vec4 o1;
#endif
/** variance of one frame at a pixel, in units of white */
float spread(vec4 c, vec4 e) { float m = luma(c.rgb) / (PI * uWhite); return max(e.w - m * m, 0.); }
void main() {
  ivec2 p = ivec2(gl_FragCoord.xy), hi = textureSize(uGeo, 0) - 1, own = p; o0 = o1 = vec4(0.);
#ifdef LAST
  vec4 g = uHalf.x == 0 ? texelFetch(uGeo, p, 0) : geoOf(p); own >>= uHalf.x; // the only pass that knows every pixel
#else
  vec4 g = texelFetch(uGeo, p, 0);
#endif
  if (placeOf(g) == 0 || g.z > 3.5) return; vec3 n = glDir(g.xy); vec4 c, e;
#ifdef LAST
  vec3 P = surfaceAt(p); averageAt(p, g, P, n, c, e);
#else
  vec3 P = surfaceAt(pixelOf(p)); c = texelFetch(uS0, p, 0); e = texelFetch(uS1, p, 0);
#endif
  float D = g.w, px = D * uPixelAngle * float(1 << uHalf.x), w0 = clamp(c.a, .02, 16.), ws = w0, N = max(c.a, .5), m = max(luma(c.rgb) / (PI * uWhite), 1e-4), v = spread(c, e), phi = TAU * blueNoise(vec2(p), 5 + int(uPassK.z)); vec4 sum = c * w0, sd = e * w0; int k = int(uPassK.y);
  if (uPassK.z < .5) { float k1 = 1.; for (int i = 0; i < 4; i++) { ivec2 q = clamp(p + ivec2(vogelDisc(i, 4, phi) * 5.), ivec2(0), hi); vec4 x = texelFetch(uS0, q, 0); if (x.a <= 0.) continue; float y = spread(x, texelFetch(uS1, q, 0)); v += y; k1 += 1.; m = max(m, luma(x.rgb) * .5 / (PI * uWhite)); } v /= k1; } // rare bright rays: most pixels have not met one yet, but a neighbour has
  float noise = sqrt(v * uAcc.z / (N * m * m) + 4. / (N * (1. + .25 * N))), near = c.a > 0. ? 1. / max(e.z, .02) - 1. : 1., R = min(clamp(near * .22 / px, 1.5, uPassK.x), noise * 28.) * uPassK.w; // 28: what is left after averaging that many pixels is 2 %
  if (R > .6) { vec3 a, b; glBasis(n, a, b); float wr = R * px; // a disc on the surface, seen in perspective
    for (int i = 0; i < 16; i++) {
      if (i >= k) break; vec2 v2 = vogelDisc(i, k, phi) * wr; vec4 q4 = uViewProj * vec4(P + a * v2.x + b * v2.y, 1.); if (q4.w < .05) continue; ivec2 q = ivec2((q4.xy / q4.w * .5 + .5) * uResolution) >> uHalf.x; if ((q == own && uHalf.x == 0) || q != clamp(q, ivec2(0), hi)) continue;
      vec4 y = texelFetch(uGeo, q, 0); if (y.z != g.z) continue; vec4 x = texelFetch(uS0, q, 0); if (x.a <= 0.) continue; vec3 Q = pointOf(q, y.w);
      float w = min(x.a, 16.) * exp(-1.1 * dot(v2, v2) / (wr * wr)) * exp(-(1. - dot(glDir(y.xy), n)) * 24.) * exp(-abs(dot(Q - P, n)) / (.003 * D + .12 * wr + .002)); sum += x * w; sd += texelFetch(uS1, q, 0) * w; ws += w; } }
  float rays = c.a + ws - w0; if (ws < 24.) { // surfaces that are a pixel wide: edges, seams, the keys of a keyboard. Too few rays of their own, so whatever is next to them helps, and nothing gets much brighter than that
    vec4 x0 = vec4(0.); vec2 e0 = vec2(0.); float k0 = 0.; for (int i = 0; i < 9; i++) {
      ivec2 d = (ivec2(i % 3, i / 3) - 1) * (1 + int(uPassK.z)), q = clamp(own + d, ivec2(0), hi); vec4 y = texelFetch(uGeo, q, 0); if (y.z != g.z || abs(y.w - g.w) > .05 * g.w + .02) continue; vec4 x = texelFetch(uS0, q, 0); if (x.a <= 0.) continue;
      float w = min(x.a, 16.) * (i == 4 ? .5 : 1.) * (.15 + max(dot(glDir(y.xy), n), 0.)) / (1. + max(luma(x.rgb), 0.) / (PI * uWhite)); x0 += x * w; e0 += texelFetch(uS1, q, 0).zw * w; k0 += w; }
    if (k0 > 0.) { x0 /= k0; e0 /= k0; float mine = luma(sum.rgb) / max(ws, 1e-6), f = clamp(luma(x0.rgb) * (2. + .25 * ws) / max(mine, 1e-9), 0., 1.); sum = vec4(sum.rgb * f, sum.a) + x0 * 8.; sd = vec4(sd.xy * f, sd.zw * vec2(1., f * f)) + vec4(0., 0., e0) * 8.; ws += 8.; } }
  if (sum.a <= 0.) return; o0 = vec4(sum.rgb / ws, max(c.a > 0. ? c.a : min(sum.a / ws, 2.), .01)); o1 = sd / ws;
#ifdef LAST
  o0.rgb = max(o0.rgb, 0.); o0.a = uMix.x * rays / (rays + 10.); // where few rays stand behind it the uber shader mixes in what it knows from the baked light
#endif
}`;

/** layer 2: x contact shadow of the sun, yz where the gathered light comes from (as a slope: E(n') = E(n) (n n' + yz tangents)), w the normal it was gathered for: 0 plain surface */
export const composePass = () => /* glsl */`${HEAD}${GEO}${GEO_OF}${AVERAGE}${MARCH}${FREE}
uniform vec4 uMix; // x 1 = there is gathered light
uniform vec4 uContact;               // x 1 = contact shadows, y steps, z shortest, w longest march (m)
layout(location=0) out vec4 o;
float contact(vec3 P, vec3 n, float D, ivec2 p) {
  float nl = dot(n, uSunDir); if (nl <= 0. || max3(uSunE) <= 0.) return 1.; float texel = 0.;
  for (int c = 3; c >= 0; c--) { if (c >= uShadowCount || uShadowBox[c].z < .5) continue; vec3 q = (uShadowMat[c] * vec4(P, 1.)).xyz; vec2 a = abs(q.xy - .5); if (max(a.x, a.y) < .49) texel = uShadowTexel[c]; }
  float len = clamp(texel * 3.5, uContact.z, uContact.w), px = D * uPixelAngle; if (len < px * 3.) return 1.; float t = marchDepth(P + n * (.001 + .5 * px), uSunDir, len, int(uContact.y), blueNoise(vec2(p), 1)); return t < 0. ? 1. : smoothstep(.55, 1., t / len);
}
void main() {
  ivec2 p = ivec2(gl_FragCoord.xy); o = vec4(1., 0., 0., 0.); vec4 g = uHalf.x == 0 ? texelFetch(uGeo, p, 0) : geoOf(p), c, e; if (placeOf(g) == 0) return; vec3 n = glDir(g.xy), P = surfaceAt(p);
  if (uMix.x > 0. && averageAt(p, g, P, n, c, e) > 0.) { vec3 a, b; if (placeOf(g) == 1) { glBasis(n, a, b); e.xy = e.x * vec2(luma(skyFree(normalize(n + a * .3)) - skyFree(normalize(n - a * .3))), luma(skyFree(normalize(n + b * .3)) - skyFree(normalize(n - b * .3)))) / .575; } // outside from the sky itself, as far as it is seen
    o.yz = clamp(e.xy / max(luma(c.rgb), 1e-7), vec2(-2.5), vec2(2.5)); } if (uContact.x > .5) o.x = contact(P, n, g.w, p);
}`;
