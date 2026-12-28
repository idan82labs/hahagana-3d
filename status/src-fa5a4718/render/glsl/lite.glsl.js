// The surface shader of phones. The one of the computer (uber.glsl.js) computes what no phone screen can show and needs a depth pass, an occlusion pass and copies of the picture before it;
// this one runs once per pixel, without any pass before it, and is about a seventh as long. Same models, same material table, same light maps, probes and shadow maps, so the pictures match.
// What is different:
//   - what varies slowly is computed at the corners: the light of the probes, for models also the light outside, the level and colour of the lamps, paint and clothes
//   - no `discard` in anything solid (one program with it, and the graphics chip shades what lies behind too): the levels of detail change hard, the resolve makes the change soft
//   - one shadow filter of four taps, one long look-up for the lamps in glossy tops, two copies instead of three hexagons against repeating ground, no wear, no second magnification
//   - the gain for the view through the windows (uPull) is multiplied here and not by two more passes
//   - direct (render/direct.js): the canvas gets the picture at once and nothing averages it over time, so nothing may depend on chance: sharp edges of leaves and holes become a share of the samples of a pixel (alpha), the sun has one even
//     filter. The other text stays as it is to the letter: the WebGPU programs of the Macs are found by it
//   - quick (only with direct, render/quick.js): the same surface while the view moves. The light is the same to the digit, what stands out only when the eye rests is left out: grain, the soft change between the two copies of a repeating ground,
//     relief that is finer than a few pixels, and all of it where the phone does not keep up. Four taps for the sun, the picture of a room looked up once, windows only from that picture. About half of the look-ups. (Relief came back with release 44: without it stone, wood and carpet turned to plastic at the first touch)
// Alpha of the picture tells the resolve (lite_taa.glsl.js) what a pixel is: 1 at rest, between 0 and 1 sways or flickers: short memory, -n row n of a moving thing.
import { COMMON, VERTEX } from './common.glsl.js';
import { BALCONY } from './balcony.glsl.js';
import { PROBES, UBER_VERTEX } from './uber_vertex.glsl.js';
import { SEAMS } from './uber_surface.glsl.js';
import { ARRIVED, MAP_NOISE, UNIT_UV } from './uber_wear.glsl.js';
import { FIELD_E3, UBER_OUTLINE, UBER_ROOMS } from './uber_light.glsl.js';
import { BEYOND } from '../exposure.js';
import { MIRRORED } from './mirror.glsl.js';
import { ROOM_SEEN, ROOM_QUICK } from './probes.glsl.js';
import { direct } from '../../core/quality.js';

/** light outside from sky, ground and lamps, the short form (that of QUALITY 0 in uber_light.glsl.js); for corners and for pixels */
export const OUTSIDE = /* glsl */`
uniform sampler2D uOutTex; uniform vec4 uOutXf; uniform vec3 uOutCol[3];
vec4 outdoorMap(vec3 p) { return textureLod(uOutTex, p.xz * uOutXf.xy + uOutXf.zw, 0.); }
vec3 lampsAt(vec4 m, float h) { return uOutCol[0] * (m.r * uLampB.x * exp(-h * .12)) + uOutCol[1] * (m.g * uLampB.y * exp(-h * .3)) + uOutCol[2] * (m.b * uLampA.z * exp(-h * .15)); }
/** lit ground seen along R from p */
vec3 groundRadiance(vec3 p, vec3 R, float wide) {
  float down = max(length(vec2(R.y, .5 * wide)), .02), t = clamp(mix(.07, p.y + .02, smoothstep(.2, 1.4, p.y)) / down, 0., 120.); vec4 m = outdoorMap(p + R * t);
  vec3 E = skyIrradiance(vec3(0., 1., 0.)) * m.a + uSunE * max(uSunDir.y, 0.) * mix(.35, .85, m.a) + lampsAt(m, 0.); return E * vec3(.21, .2, .185) * INV_PI * mix(1., .45, uWet);
}
/** x share of the sky, light on a surface at p that faces n */
vec3 outdoorLight(vec3 p, vec3 n, out float sky) {
  vec4 m = outdoorMap(p); float h = max(p.y - 1., 0.); sky = mix(m.a, 1., clamp(h * .02, 0., 1.)); vec3 E = skyIrradiance(n) * mix(1., sky, .5 + .5 * n.y);
  if (n.y < -.2) E = mix(E, groundRadiance(p, normalize(vec3(n.x, min(n.y, -.5), n.z)), .8) * PI, .85 - .85 * smoothstep(-.9, -.2, n.y)); // soffits see the paving below them
  return E + lampsAt(m, h) * max(.45 + .55 * n.y, .25);
}
${BALCONY}`;

/** corner stage: that of the computer runs first with its outputs as plain variables, so that every corner lies in the same place */
const inner = UBER_VERTEX.replace(/\b(?:flat )?out (int|ivec4|vec2|vec3|vec4|float) (?=v[A-Z])/g, '$1 ').replace(/void main\(\)/, 'void uberMain()');
export const liteVertex = ({ SKY }) => /* glsl */`#define LITE
#define ONE_VOLUME
#if defined(INSTANCED) || defined(FOLIAGE)
#define CORNERS // all light but that of the sun comes from the corners
#endif
${COMMON}${VERTEX}${SKY}vec3 gLamp = vec3(0.);
${inner}
#ifndef VOLUME
${UBER_ROOMS}
#endif
${FIELD_E3}${OUTSIDE}
uint pack4(vec4 v) { uvec4 u = uvec4(clamp(v, 0., 1.) * 255. + .5); return u.x | u.y << 8 | u.z << 16 | u.w << 24; }
// which of the variants this is, for a pixel stage that serves them all (ONE)
#if defined(CORNERS) && defined(INTERIOR)
#define WHICH 0x06000000u
#elif defined(CORNERS)
#define WHICH 0x02000000u
#elif defined(INTERIOR) && defined(VOLUME)
#define WHICH 0x0c000000u
#elif defined(INTERIOR)
#define WHICH 0x04000000u
#elif defined(VOLUME)
#define WHICH 0x08000000u
#else
#define WHICH 0u
#endif
flat out uvec4 lA;   // x metal, coat, its roughness, sheen · y roughness, level of the lamps, random number, translucency · z row of the material (11 bits), storey + 1 (4), marks (3), variant (3), parked (1), layout B (1), moves (1), sways (1), light from the corners (1), interior (1), probes per pixel (1) · w office (9), lamp channel + 1 (4), row of a moving thing (8)
flat out uint lB;    // light of the lamps here (colour x level, 0 .. 4), 11 + 11 + 10 bits
out vec3 lW, lN;     // place and normal in the world
${direct ? 'centroid ' : ''}out vec3 lL;         // irradiance from the probes, for models also from outside; z -1: it is in the light map at xy
out vec3 lD;         // where that light comes from (c1 / c0); leaves: the light on their far side
out vec3 lC;         // colour: row x corner
out vec4 lT;         // uv, occlusion, 1 = in the room
#ifdef LIGHTMAP
uniform vec4 uLm;
#endif
#ifdef CORNERS
float edgeDistance(vec2 p, int row) { // outlineDistance() of the pixels
  int n = int(od(12, row).x + .5); float d = 1e9; bool in_ = false; vec4 q = od(13 + (n - 1) / 2, row); vec2 a = ((n - 1) & 1) == 0 ? q.xy : q.zw;
  for (int i = 0; i < 36; i++) { if (i >= n) break; q = od(13 + i / 2, row); vec2 b = (i & 1) == 0 ? q.xy : q.zw, e = a - b, w = p - b, k = w - e * clamp(dot(w, e) / dot(e, e), 0., 1.); d = min(d, dot(k, k)); bvec3 c = bvec3(p.y >= b.y, p.y < a.y, e.x * w.y > e.y * w.x); if (all(c) || all(not(c))) in_ = !in_; a = b; }
  return in_ ? sqrt(d) : -sqrt(d);
}
#endif
void main() {
  uberMain(); if (abs(vInst.w) < .5) gl_Position = vec4(2., 2., 2., 1.); // of two levels of detail one is drawn
  vec4 m0 = texelFetch(uMatTex, ivec2(0, vMat), 0), m1 = texelFetch(uMatTex, ivec2(1, vMat), 0), m4 = texelFetch(uMatTex, ivec2(4, vMat), 0); int channel = int(floor(texelFetch(uMatTex, ivec2(2, vMat), 0).w + .5)); vec3 tint = m0.rgb * vCol.rgb, n = normalize(vN);
#ifdef FOLIAGE
  if (m4.z > -1.5) { float jit = vInst.y - .5; tint *= vec3(1. + jit * .28, 1. + jit * .16, 1. + jit * .1) * (1. + (fract(vInst.y * 7.13) - .5) * .22); } // no two plants have the same green; skin and hair keep theirs
#elif defined(INSTANCED)
  if (int(m4.z) == 7) { int k = vIds.w & 7; tint = k == 0 ? vec3(.80, .81, .80) : k == 1 ? vec3(.0055, .006, .007) : k == 2 ? vec3(.055, .062, .07) : k == 3 ? vec3(.42, .44, .46) : k == 4 ? vec3(.013, .042, .12) : k == 5 ? vec3(.26, .012, .014) : k == 6 ? vec3(.46, .40, .31) : vec3(.012, .05, .032); m1.x = k == 0 || k == 1 || k == 5 ? 0. : .55; } // car paint
  else { if (m4.z > 7.5) tint = texelFetch(uMatTex, ivec2(vIds.w & 7, int(m4.z) - 8), 0).rgb * vCol.rgb; tint *= 1. + (vInst.y - .5) * .07; } // clothes: one of eight colours
#endif
  float in_ = vInside; lL = vec3(0.); lD = vec3(0., .4, 0.);
#ifdef VOLUME
  if (vVolR.x > -1.) { lL = fieldE3(vVolR, vVolG, vVolB, n);
  #ifdef FOLIAGE
    lD = fieldE3(vVolR, vVolG, vVolB, -n); }
  #else
    const vec3 Y = vec3(.2126, .7152, .0722); lD = vec3(dot(vec3(vVolR.y, vVolG.y, vVolB.y), Y), dot(vec3(vVolR.z, vVolG.z, vVolB.z), Y), dot(vec3(vVolR.w, vVolG.w, vVolB.w), Y)) / max(dot(vec3(vVolR.x, vVolG.x, vVolB.x), Y), 1e-6); }
  #endif
#endif
#ifdef CORNERS
  if (in_ > .3 && in_ < .7) { vec3 q = vLoc + n * .1; in_ = step(uHouseBay.w, edgeDistance(vec2(q.x, -q.z), uOfficeCount + max(vIds.z, 0))); }
  if (in_ < .5) { float sky; vec3 E = outdoorLight(vW, n, sky); lL = vIds.z == uHouseAt.w ? lL + E : E;
    if (uLampA.z > .01 && vIds.z > 0) lL += balconyLight(vLoc, vIds.z, n) * uLampA.z;
  #ifdef FOLIAGE
    lD = max(skyIrradiance(-n), vec3(0.)) * mix(1., sky, .5 - .5 * n.y) + lampsAt(outdoorMap(vW), max(vW.y - 1., 0.)) * max(.45 - .55 * n.y, .25);
  #endif
  }
#elif defined(LIGHTMAP)
  #ifndef INTERIOR
  gLamp = vec3(max(uLampB.x, uLampA.z));
  #endif
  if ((int(uLm.x + .5) & (vInst.z > .5 ? 2 : 1)) != 0 && uv1.x < .9999) lL = vec3(uv1, -1.);
#endif
  int sways = 0;
#ifdef WIND
  sways = vSway > .003 ? 1 : 0;
#endif
  lA = uvec4(pack4(m1), pack4(vec4(m0.a, vInst.x, vInst.y, m4.w)),
    uint(vMat) | uint(vIds.z + 1) << 11 | uint(vIds.y & 7) << 15 | uint(vIds.w & 7) << 18 | uint(vIds.w >> 3 & 1) << 21 | uint(vInst.z > .5) << 22 | uint(vIds.w >> 9 & 1) << 23 | uint(sways) << 24 | WHICH,
    uint(vIds.x) | uint(channel + 1) << 9 | uint(vIds.w >> 10) << 13);
  uvec3 g = uvec3(clamp(gLamp * .25, 0., 1.) * vec3(2047., 2047., 1023.) + .5); lB = g.x | g.y << 11 | g.z << 22;
  lW = vW; lN = vN; lC = tint; lT = vec4(vUv, vCol.a, in_);
}`;

const fragment = ({ SKY }, quick) => /* glsl */`#define LITE
${quick ? 'uniform float uEase, uCutAt; // 1: the phone does not keep up; what has holes is drawn from this share of a pixel on, half where a pixel has a single sample (render/quick.js)\n' : ''}#define ONE_VOLUME
#ifdef ONE // WebGPU: one text for everything solid, one for what has holes, one for leaves; the corners tell which variant a pixel belongs to. A shader compiler takes seconds for each text of this length, and a page needs ten of the variants for its first picture
#undef INSTANCED
#undef WIND
#undef INTERIOR
#undef LIGHTMAP
#undef VOLUME
#define INTERIOR 1
#ifdef FOLIAGE
#define CORNERS
#else
#define LIGHTMAP 1
#define VOLUME 1
#endif
#elif defined(INSTANCED) || defined(FOLIAGE)
#define CORNERS
#endif
${COMMON}${MAP_NOISE}${SKY}${ARRIVED}${UNIT_UV}
layout(location=0) out vec4 outColor;
${MIRRORED}
flat in uvec4 lA; flat in uint lB; in vec3 lW, lN, ${direct ? 'lD, lC; centroid in vec3 lL /* at the rim of a surface the middle of a pixel lies beside it, and beside its place in the light map it is dark */' : 'lL, lD, lC'}; in vec4 lT;
#define vW lW
#if defined(ONE) && !defined(FOLIAGE)
bool model, inside, probed; // a model: light from its corners · part of a storey, with rooms and windows · light of the probes per pixel
#else
const bool model =
#ifdef CORNERS
  true;
#else
  false;
#endif
const bool inside =
#ifdef INTERIOR
  true;
#else
  false;
#endif
const bool probed = true; // where the code for it is in the text at all
#endif
int vMat; ivec4 vIds; /** colour of the lamps of this office, unpacked where it is needed: kept, it would hold three registers through the whole shader */
vec3 lampCol() { return vec3(uvec3(lB, lB >> 11, lB >> 22) & uvec3(2047u, 2047u, 1023u)) * (4. / vec3(2047., 2047., 1023.)); }
#define gLamp lampCol()
vec3 vLoc, gV; // as the parts of the other shader know them; gV: the way to the eye
uniform float uMipBias; uniform vec4 uObj, uMark, uGlassT; uniform float uLevelY[12], uFurnOn[13], uLevelOpen[12]; uniform vec4 uFurnXf, uSiteXf;
#define F_STOCH 1
#define F_TRI 2
#define F_TWO 4
#define F_WET 16
#define F_GRAIN 128
#define F_FLAT 256
#define F_PORES 512
#define F_SEAMS 1024
#define ROUGH_LEAST .045
vec4 mt(int k) { return texelFetch(uMatTex, ivec2(k, vMat), 0); }
${direct ? 'float cover = 1.; // share of the pixel that a leaf or a cloth with holes covers\n' : ''}vec4 unpack4(uint u) { return vec4(uvec4(u, u >> 8, u >> 16, u >> 24) & 255u) / 255.; }
#ifdef FOLIAGE
uniform sampler2D uAtlasAlb, uAtlasNrm, uAtlasArh;
#endif
#ifdef INTERIOR
uniform sampler2DArray uCeil; uniform vec4 uCeilXf; uniform float uCeilTexel, uCeilOn[12];
#endif
#ifdef LIGHTMAP
uniform highp sampler2DArray uLmTex; uniform vec4 uLm, uLmScale[8]; uniform vec3 uLmTint[4];
#endif
#if defined(VOLUME) && !defined(CORNERS)
#define PROBED // storeys without a light map take the light of the probes, per pixel: walls and floors have too few corners
${PROBES}${FIELD_E3}
#endif
${UBER_OUTLINE}${SEAMS}${OUTSIDE}${BEYOND}
${direct ? `#if defined(INTERIOR)
uniform highp sampler2DArray uPlanEdge; uniform vec4 uPlanXf; // render/plans.js
/** 0 outside .. 1 behind the glass line of the storey */
float behindLine(vec2 xz, int lv) { return smoothstep(-.004, .004, (textureLod(uPlanEdge, vec3((xz * uPlanXf.xy + uPlanXf.zw) / vec2(textureSize(uPlanEdge, 0).xy), float(lv)), 0.).r - .5) * .5); }
#endif
` : ''}
float rough4(vec3 N, float r) { vec3 a = dFdx(N), b = dFdy(N); float k = min(.5 * (dot(a, a) + dot(b, b)), .18), q = r * r; return sqrt(sqrt(clamp(q * q + k, 0., 1.))); } // specularAA of brdf.glsl.js
/** split sum, fitted for short programs (Karis 2014): F0 * x + y */
vec2 envShort(float nv, float r) { vec4 q = r * vec4(-1., -.0275, -.572, .022) + vec4(1., .0425, 1.04, -.04); float a = min(q.x * q.x, exp2(-9.28 * nv)) * q.x + q.y; return vec2(-1.04, 1.04) * a + q.zw; }
vec3 bounces(float ao, vec3 c) { vec3 a = 2.0404 * c - .3324, b = -4.7951 * c + .6417, d = 2.7552 * c + .6903; return max(vec3(ao), ((ao * a + b) * ao + d) * ao); } // multiBounceAO
float softBox(float x, float L, float r) { return clamp(min(x, L - x) / r * .5 + .5, 0., 1.); }
vec2 slopeOf(vec3 t) { vec2 n = t.xy * 2. - 1.; return n / max(t.z < .25 ? sqrt(max(1. - dot(n, n), 0.)) : t.z * 2. - 1., .12); }

/** share of the sun that arrives: the first cascade that holds the place, two looks for what stands in the way (how far off it is sets the width of the edge), four filtered taps */
float sunLite(vec3 w, vec3 n, float nl) {
  if (uShadowCount == 0 || uShadowPar.y <= 0.) return 1.; if (nl <= .004) return 1. - uShadowPar.y; float side = sqrt(max(0., 1. - nl * nl));
  for (int c = 0; c < 4; c++) {
    if (c >= uShadowCount) return 1.; if (uShadowBox[c].z < .5) continue;
    float texel = uShadowTexel[c], ext = uShadowBox[c].x * 2., range = uShadowBox[c].y; vec3 q = (uShadowMat[c] * vec4(w + n * (texel * (.35 + 1.15 * side)) + uSunDir * (.002 + texel * .25 + range * 1.2e-5), 1.)).xyz; vec2 a = abs(q.xy - .5); float edge = .5 - max(a.x, a.y); if (edge < .012 || q.z <= 0. || q.z >= 1.) continue;
    float s = uClipFar > .5 ? 1. : -1., t = uClipFar > .5 ? q.z : 1. - q.z, lay = float(c), most = clamp(ext * .02, .12, .9), r = texel * 1.6; vec2 slope = clamp((mat3(uShadowMat[c]) * n).xy * ext / max(nl, .08), -8., 8.) * s / range${quick ? `;
    vec2 size = vec2(textureSize(uShadowTex, 0).xy), g = q.xy * size, at = floor(g + .5), f = g + .5 - at; vec2 wx = vec2(3. - 2. * f.x, 1. + 2. * f.x), wy = vec2(3. - 2. * f.y, 1. + 2. * f.y), ox = vec2((2. - f.x) / wx.x - 1., f.x / wx.y + 1.), oy = vec2((2. - f.y) / wy.x - 1., f.y / wy.y + 1.); // the tent over 3 x 3 cells
    float v = 0.; if (uEase > .5) v = texture(uShadowTex, vec4(q.xy, lay, q.z)); else { for (int i = 0; i < 4; i++) { int x = i & 1, y = i >> 1; vec2 u = (at - .5 + vec2(ox[x], oy[y])) / size; v += wx[x] * wy[y] * texture(uShadowTex, vec4(u, lay, q.z + dot((u - q.xy) * ext, slope))); } v /= 16.; }` : direct ? `;
    // a tent over 5 x 5 cells out of nine filtered taps, whose places and weights follow the place within the cell (Castano, 2013): an even edge without steps, and nothing by chance
    vec2 size = vec2(textureSize(uShadowTex, 0).xy), g = q.xy * size, at = floor(g + .5), f = g + .5 - at; vec3 wx = vec3(4. - 3. * f.x, 7., 1. + 3. * f.x), wy = vec3(4. - 3. * f.y, 7., 1. + 3. * f.y), ox = vec3((3. - 2. * f.x) / wx.x - 2., (3. + f.x) / 7., f.x / wx.z + 2.), oy = vec3((3. - 2. * f.y) / wy.x - 2., (3. + f.y) / 7., f.y / wy.z + 2.);
    float v = 0.; for (int i = 0; i < 9; i++) { int x = i % 3, y = i / 3; vec2 u = (at - .5 + vec2(ox[x], oy[y])) / size; v += wx[x] * wy[y] * texture(uShadowTex, vec4(u, lay, q.z + dot((u - q.xy) * ext, slope))); } v /= 144.;` : `, rnd = blueNoise2(gl_FragCoord.xy); float phi = rnd.y * TAU; vec2 d = vec2(cos(phi), sin(phi));
    if (uShadowPar.w > 0.) { vec2 o = d * (most * sqrt(rnd.x)); ivec2 size = textureSize(uShadowAux, 0).xy; float bias = (texel * 4. * (length(slope) * range + .5)) / range + 1.8e-5, far_ = 0.;
      for (int i = 0; i < 2; i++) { vec2 u = q.xy + o / ext; if (all(lessThan(abs(u - .5), vec2(.499)))) { float z = t + dot(o, slope) * s - texelFetch(uShadowAux, ivec3(u * vec2(size), c), 0).r; if (z > bias) far_ = max(far_, z); } o *= -.5; }
      r = clamp(far_ * range * uShadowPar.x, r, most); }
    mat2 m = mat2(d.x, d.y, -d.y, d.x) * r; float v = 0.; const vec2 V[4] = vec2[4](vec2(.3536, 0.), vec2(-.4516, .4136), vec2(.0691, -.7876), vec2(.5691, .7424)); // Vogel disc
    for (int i = 0; i < 4; i++) { vec2 o = m * V[i]; v += texture(uShadowTex, vec4(q.xy + o / ext, lay, q.z + dot(o, slope))); }
    v *= .25;`} if (c == uShadowCount - 1) v = mix(1., v, smoothstep(0., .06, edge)); return mix(1., v, uShadowPar.y);
  }
  return 1.;
}
/** shade of what stands on a floor, from the map of its storey (-1: the ground outside) */
float floorShade(vec2 xz, int lv, float foot) { vec4 xf = lv < 0 ? uSiteXf : uFurnXf; return textureLod(uMapArr, vec3(xz * xf.xy + xf.zw, lv < 0 ? 5. : float(8 + (lv >> 2))), max(log2(foot * xf.x * MAP.x), 0.))[lv < 0 ? 1 : lv & 3]; }

#ifdef LIGHTMAP
/** baked transfer maps: T0 low sky lobes, T1 zenith + sun keys 0-2, T2 sun keys 3-6, T3 lamps + mix of the two daylight colours of the storey (mat_bake.js) */
vec3 baked(vec2 uv, vec3 dim, int b) {
  int v = b * 4; float l = uLm.y + float(b) * uLm.z; vec4 t0 = texture(uLmTex, vec3(uv, l)), t1 = texture(uLmTex, vec3(uv, l + 1.)), t3 = texture(uLmTex, vec3(uv, l + 3.)); t0 *= t0 * uLmScale[v]; t1 *= t1 * uLmScale[v + 1];
  vec3 D = uSkyLow[0] * t0.x + uSkyLow[1] * t0.y + uSkyLow[2] * t0.z + uSkyLow[3] * t0.w + uSkyZen * t1.x;
  if (uSunE.g > 0.) { vec4 t2 = texture(uLmTex, vec3(uv, l + 2.)); t2 *= t2 * uLmScale[v + 2]; D += uSunE * (dot(t1.yzw, vec3(uSunKeys[0], uSunKeys[1], uSunKeys[2])) + dot(t2, vec4(uSunKeys[3], uSunKeys[4], uSunKeys[5], uSunKeys[6]))); }
  return D * mix(uLmTint[b * 2], uLmTint[b * 2 + 1], t3.a) + t3.rgb * t3.rgb * uLmScale[v + 3].rgb * dim;
}
#endif

#ifdef INTERIOR
/** what stands in a window when one looks out at a flat angle (uber_light.glsl.js) */
vec3 viewOut(vec3 L, vec3 r, float up, float rough) {
  float S = (9. - lW.y) / 55.; if (S <= 0.) return L; float h = max(length(r.xz), 1e-3), y = r.y / h + (lW.y + 1.) / 55., a = max(rough * rough, 1e-4), w = .02 + 2.4 * a, k = smoothstep(-w, w, 10. / 55. + a * up - y) * mix(1., min(.25 * S / a, 1.) * smoothstep(-w, 0., y), up) - (1. - up) * smoothstep(-w, w, -y); if (k < .003) return L;
  vec3 E = skyIrradiance(normalize(vec3(-r.x, .15, -r.z))) + uSunE * (max(-dot(uSunDir.xz, r.xz) / h, 0.) * .5); return mix(L, E * vec3(.2, .195, .155) * INV_PI + uLampB.x * vec3(.0054, .0042, .0027), k);
}
${quick ? ROOM_QUICK : direct ? ROOM_SEEN : ''}/** what something glossy in a room mirrors: walls (wall = their light), windows, ceiling lamps */
vec3 roomLite(vec3 n, vec3 R, float rough, vec3 wall) {
  int lv = max(vIds.z, 0), row = vIds.x > 0 ? vIds.x : uOfficeCount + lv; vec4 h = od(0, row); if (h.y < 1.) { row = uOfficeCount + lv; h = od(0, row); } bool common_ = row >= uOfficeCount; float a = rough * rough, cov = 0.; vec3 W = vec3(0.), p = vLoc; int nw = int(h.x + .5);
  ${quick ? 'float open; vec4 room = roomSeen(ivec2(vIds.x, lv), p, n, R, rough, gLamp, open); wall = mix(wall, room.rgb, room.a); if (room.a < .5 || open < 0.) ' : ''}for (int i = 0; i < 4; i++) { if (i >= nw) break; vec4 w = od(1 + i, row), q = od(5 + i, row); vec2 d = vec2(w.z - w.x, w.y - w.w); float len = length(d); d /= len; vec3 A = vec3(w.x, q.x, -w.y) - p; float dp = A.z * d.x - A.x * d.y, rn = R.z * d.x - R.x * d.y; if (dp < .02 || rn < .01) continue; // outward normal = right of a->b
    float t = dp / rn, r = .04 + t * a * mix(3., 1.5, smoothstep(.5, 1., rough)); vec3 hit = R * t - A; float c = softBox(dot(hit.xz, d), len, r) * softBox(hit.y, q.y - q.x, r) * (1. - min(.165 * abs(dot(R.xz, d)) / rn, .8)); if (common_) c *= 1. - smoothstep(9., 16., t); // no wall is known between the offices: only windows close by
    W += uGlassT.rgb * (q.z * c); cov += c; }
${direct && !quick ? '  float open; { vec4 room = roomSeen(ivec2(vIds.x, lv), p, n, R, rough, gLamp, open); wall = mix(wall, room.rgb, room.a); } // walls, columns, doors, furniture, and the windows that the table does not know\n' : quick ? '  open = max(open, 0.);\n' : ''}  vec3 L = wall * (1. - min(cov, 1.));${direct ? ' open *= 1. - min(cov, 1.); W = (W + uGlassT.rgb * open) * pow(uPull, mix(.5, .2, smoothstep(.12, .3, rough))); cov += open; /* a photo that holds the view outside back holds its mirror images back as well: by half the stops in metal and screens, by a fifth on a floor */' : ''} if (cov > .002) L += W * viewOut(envRadiance(R, rough), R, abs(n.y), rough);
  float H = h.y - p.y, under = smoothstep(.1, .5, H); if (uCeilOn[lv] < .5 || under <= 0. || R.y < .015) return L; vec4 bb = od(9, row); vec3 S = vec3(0.); H = max(H, .12);
  if (rough < .5) { // lamps stand as streaks in what is polished, the lobe is long on the ceiling in the plane of incidence and narrow across it: one long thin look-up, the filter of the graphics chip walks along it
    vec3 up = normalize(n - R * dot(n, R) + 1e-4), x = cross(R, up); float w = 2.436 * a; w /= 1. + .388 * w; vec3 d1 = R + up * w, d2 = R - up * w; float k = clamp((max(d1.y, d2.y) - .03) / max(abs(d1.y - d2.y), 1e-3), 0., 1.), ry = max(R.y, .03);
    vec2 A = p.xz + d1.xz * (H / max(d1.y, .03)), D = p.xz + d2.xz * (H / max(d2.y, .03)) - A; D += vec2(lessThan(abs(D), vec2(1e-4))) * 2e-4; vec2 t0 = (vec2(bb.x, -bb.w) - A) / D, t1 = (vec2(bb.z, -bb.y) - A) / D, lo = min(t0, t1), hi = max(t0, t1); float b = max(max(lo.x, lo.y), 0.), in_ = min(min(hi.x, hi.y), 1.) - b;
    if (k * in_ > 0.) { vec2 q = A + D * (b + in_ * .5), v = (x.xz - R.xz * (x.y / ry)) * (1.504 * w * pow(clamp(dot(n, gV), .05, 1.), .851) * H / ry), e = max(abs(v) * .5, vec2(.08)); S = textureGrad(uCeil, vec3(q * uCeilXf.xy + uCeilXf.zw, float(lv)), D * in_ * uCeilXf.xy, v * uCeilXf.xy).rgb * (k * in_ * softBox(q.x - bb.x, bb.z - bb.x, e.x) * softBox(-q.y - bb.y, bb.w - bb.y, e.y)); } }
  else { float t = H / max(R.y, .05), r = t * a * 2.4, e = max(r, .08); vec2 q = p.xz + R.xz * t; S = textureLod(uCeil, vec3(q * uCeilXf.xy + uCeilXf.zw, float(lv)), log2(max(r / uCeilTexel, 1.))).rgb * (softBox(q.x - bb.x, bb.z - bb.x, e) * softBox(-q.y - bb.y, bb.w - bb.y, e)); }
  return L + S * gLamp * under;
}
#endif
/** … and outside: sky and lit ground */
vec3 openLite(vec3 R, float rough, float sky) { vec3 L = envRadiance(R, rough); if (R.y < .25) { float s = rough * rough; L = mix(L, groundRadiance(lW, normalize(vec3(R.x, min(R.y, -.03), R.z)), s), smoothstep(-.02 - s * .5, .02 + s * .5, -R.y)); } return L; }

void main() {
#if defined(ONE) && !defined(FOLIAGE)
  model = (lA.z >> 25 & 1u) != 0u; inside = (lA.z >> 26 & 1u) != 0u; probed = (lA.z >> 27 & 1u) != 0u;
#endif
  vMat = int(lA.z & 2047u); int lv = int(lA.z >> 11 & 15u) - 1; vIds = ivec4(int(lA.w & 511u), int(lA.z >> 15 & 7u), lv, int(lA.z >> 18 & 7u)); vLoc = lW; if (lv >= 0) vLoc.y -= uLevelY[lv]; 
  vec3 V = uCamPos - lW, Ng = normalize(lN); float dist = length(V); V /= max(dist, 1e-4); gV = V; if (!gl_FrontFacing) Ng = -Ng;
  vec4 m1 = unpack4(lA.x), a0 = unpack4(lA.y), m3 = mt(3), m4 = mt(4), m6 = mt(6); int fl = int(m4.y + .5); vec3 alb = lC, N = Ng; float rough = a0.x, metal = m1.x, coat = m1.y, coatRough = max(m1.z, ROUGH_LEAST), coatF0 = .04, ao = lT.z, micro = 1., cavity = 1., height = .5, own = min(rough, coat > .02 ? m1.z : 1.), trans = a0.w;
#ifdef FOLIAGE
  vec4 leaf = texture(uAtlasAlb, lT.xy, uMipBias); { float cut = mt(5).a; ${quick ? `if (cut > 0.) { cover = clamp((leaf.a - cut) / max(fwidth(leaf.a), 1e-4) + .5, 0., 1.); if (cover < uCutAt) discard; if (uCutAt > .1) cover = .9; /* tells the way to the canvas: leaves, no edges to smooth */ } }` : direct ? `if (cut > 0.) { cover = clamp((leaf.a - cut) / max(fwidth(leaf.a), 1e-4) + .5, 0., 1.); if (cover < .05) discard; } }` : `if (cut > 0. && (leaf.a - cut) / max(fwidth(leaf.a), 1e-4) + .5 < blueNoise(gl_FragCoord.xy, 2)) discard; }`} // sharpened and dithered edge: keeps the coverage at a distance
  if (textureSize(uAtlasAlb, 0).x < 8) leaf.rgb = mt(5).rgb; alb *= leaf.rgb; { vec3 q = texture(uAtlasArh, lT.xy, uMipBias).rgb; ao *= q.r; rough *= mix(1., 2. * q.g, m3.w); trans *= q.b; }
  if (${quick ? 'false' : 'dist < 45.'}) { vec3 px = dFdx(lW), py = dFdy(lW), r1 = cross(py, Ng), r2 = cross(Ng, px); vec2 ux = dFdx(lT.xy), uy = dFdy(lT.xy); float s = dot(px, r1) < 0. ? -1. : 1.; vec3 T = (r1 * ux.x + r2 * uy.x) * s, B = (r1 * ux.y + r2 * uy.y) * s; float a = dot(T, T), b = dot(B, B); if (a > 1e-24 && b > 1e-24) { vec2 h = slopeOf(texture(uAtlasNrm, lT.xy, uMipBias).xyz) * m3.z; N = normalize(Ng + T * (h.x * inversesqrt(a)) + B * (h.y * inversesqrt(b))); } }
#else
  vec3 an = abs(Ng), px = dFdx(lW), py = dFdy(lW);
#ifdef MIRROR
  float slips = slip(px, py); // one number instead of the two edges of the pixel, kept until the mirror images
#endif
  bool moves = (lA.z >> 23 & 1u) != 0u; vec2 mp = moves ? lT.xy : an.y > .6 ? vLoc.xz : vec2(an.x > an.z ? vLoc.z : vLoc.x, vLoc.y); vec4 mac = vec4(.5); if (m6.x > 0. || uWet > 0.) mac = texture(uMapArr, vec3(mp * .0431, 0.));
  #ifndef INSTANCED
  if (!model) Ng = N = inWall(Ng);
  #endif
  vec3 coatN = N;
  ${quick ? `if (m3.x > -.5) { // colour, relief and gloss like in the full picture, but one copy of a repeating ground instead of a mixture of two, and no grain
    vec2 ux = dFdx(lT.xy), uy = dFdy(lT.xy), uv = lT.xy * m3.y; float l = m3.x, turn = 1., k_ = m3.y * exp2(uMipBias); vec3 T, B;
    if ((fl & F_TRI) != 0) { vec3 p = vLoc; if (an.y > .57) { uv = p.xz; ux = px.xz; uy = py.xz; T = vec3(1., 0., 0.); B = vec3(0., 0., 1.); } else if (an.x > an.z) { uv = p.zy; ux = px.zy; uy = py.zy; T = vec3(0., 0., 1.); B = vec3(0., 1., 0.); } else { uv = p.xy; ux = px.xy; uy = py.xy; T = vec3(1., 0., 0.); B = vec3(0., 1., 0.); } uv *= m3.y; T -= Ng * dot(T, Ng); B -= Ng * dot(B, Ng); }
    else { vec3 r1 = cross(py, Ng), r2 = cross(Ng, px); float s = dot(px, r1) < 0. ? -1. : 1.; T = (r1 * ux.x + r2 * uy.x) * s; B = (r1 * ux.y + r2 * uy.y) * s; float a = dot(T, T), b = dot(B, B); if (a < 1e-24 || b < 1e-24) { mat3 m = basisFromNormal(Ng); T = m[0]; B = m[1]; } else { T *= inversesqrt(a); B *= inversesqrt(b); } }
    vec2 dx = ux * k_, dy = uy * k_, uv0 = uv, dh = vec2(0.); arrived(l, dx, dy); int code = int(mt(7).y + .5), units = uWear.w > .5 ? code & 32767 : 0; vec4 uh = vec4(.5); vec2 uf = vec2(0.); if (units > 0) { uv = unitUv(uv0, units, uh, uf, turn); dx *= turn; dy *= turn; }
    bool other = (fl & F_STOCH) != 0 && mac.g > .5, keep = (fl & F_GRAIN) != 0, thin = a0.x < .45 && (fl & F_WET) == 0 || m6.w > .05; if (other) { uv = (keep ? uv : vec2(uv.y, -uv.x)) + vec2(.37, .71); if (!keep) { dx = vec2(dx.y, -dx.x); dy = vec2(dy.y, -dy.x); } } // the other copy, where the full picture shows it: the veins and clouds of a stone stay where they are
    bool all_ = uEase < .5; vec3 c = textureGrad(uAlbedoArr, vec3(uv, l), dx, dy).rgb, q; if (all_ || units > 0 || (fl & F_FLAT) != 0) q = textureGrad(uArhArr, vec3(uv, l), dx, dy).rgb; else q = textureLod(uArhArr, vec3(.5, .5, l), 12.).rgb; // a phone that does not keep up: the mean of gloss and shade, no relief
    if (all_ && max(dot(dx, dx), dot(dy, dy)) < .0025) { dh = slopeOf(textureGrad(uNormalArr, vec3(uv, l), dx, dy).xyz); if (other && !keep) dh = vec2(-dh.y, dh.x); } // a tile narrower than 20 pixels has no relief left
    if (thin) { q.g = mix(q.g, textureLod(uArhArr, vec3(.5, .5, l), 12.).g, metal < .5 ? .5 : .7); if (m6.w > .05) dh *= .3; }
  #ifdef CUTOUT
    { float cut = mt(5).a; if (cut > 0.) { float open = meshOpen(dx, dy), a = min(c.r / (2. * cut), 1.), k = clamp((a - .5) / max(fwidth(a), 1e-4) + .5, 0., 1.); cover = mix(.68, k, open); ivec2 at = ivec2(gl_FragCoord.xy) & 1; if (cover < (uCutAt > .1 ? at.x == at.y ? .125 + .25 * float(at.x) : .625 + .25 * float(at.x) : .05)) discard; if (uCutAt > .1) cover = 1.; c *= mix(1.43, 1., open); } }
  #endif
    if ((fl & F_FLAT) != 0) { bool filled = (code & 32767) > 0 && (fl & F_GRAIN) == 0; float d = q.g - .5; q.r = 1. - clamp((d - .04) * 1.7, 0., filled ? .1 : .75); q.b = clamp(.5 - d * (filled ? .2 : 1.), 0., 1.); }
    dh *= m3.z * turn; alb *= c;
    if (units > 0) { int mode = units >> 12; float k = 1. - smoothstep(.2, .7, max(max(abs(dx.x), abs(dy.x)) * float(units & 63), max(abs(dx.y), abs(dy.y)) * float((units >> 6) & 63)) / exp2(uMipBias)); if (mode == 2) k *= .6; alb *= 1. + (uh.w - .5) * .07 * k; rough *= 1. + (uh.z - .5) * .12 * k;
      if (mode == 3) { vec2 r = floor(uv0 * 2.); alb *= 1. + .05 * k * turn * dot(mod(r.x + r.y, 2.) < .5 ? T : B, V); } else if (mode != 2) { vec2 tilt = ((uh.xw - .5) * .006 + uf * .004) * k; dh += tilt; coatN = normalize(Ng + T * tilt.x + B * tilt.y); } } // carpet tiles, laid in two directions; stone tiles sit a little askew
    micro = mix(1., q.r, .9); height = q.b; rough *= mix(1., 2. * q.g, m3.w); cavity *= mix(1., clamp(.62 + q.b * .76, 0., 1.), m6.x); N = normalize(Ng + T * dh.x + B * dh.y);
    if (m6.w > .05 && metal > .5) { vec3 b = normalize(cross(N, T)); N = normalize(mix(N, normalize(cross(cross(V, b), b) * -1.), m6.w * .45)); rough = min(rough * (1. + .25 * m6.w), 1.); }
  }
#if 0
  ` : ''}if (m3.x > -.5) {
    vec2 ux = dFdx(lT.xy), uy = dFdy(lT.xy), uv = lT.xy * m3.y; float l = m3.x, turn = 1., k_ = m3.y * exp2(uMipBias); vec3 T, B; vec2 dh = vec2(0.);
    if ((fl & F_TRI) != 0) { vec3 p = vLoc, gx = px, gy = py; if (an.y > .57) { uv = p.xz; ux = gx.xz; uy = gy.xz; T = vec3(1., 0., 0.); B = vec3(0., 0., 1.); } else if (an.x > an.z) { uv = p.zy; ux = gx.zy; uy = gy.zy; T = vec3(0., 0., 1.); B = vec3(0., 1., 0.); } else { uv = p.xy; ux = gx.xy; uy = gy.xy; T = vec3(1., 0., 0.); B = vec3(0., 1., 0.); } uv *= m3.y; T -= Ng * dot(T, Ng); B -= Ng * dot(B, Ng); } // in metres, along the axis the face looks at most
    else { vec3 r1 = cross(py, Ng), r2 = cross(Ng, px); float s = dot(px, r1) < 0. ? -1. : 1.; T = (r1 * ux.x + r2 * uy.x) * s; B = (r1 * ux.y + r2 * uy.y) * s; float a = dot(T, T), b = dot(B, B); if (a < 1e-24 || b < 1e-24) { mat3 m = basisFromNormal(Ng); T = m[0]; B = m[1]; } else { T *= inversesqrt(a); B *= inversesqrt(b); } }
    vec2 dx = ux * k_, dy = uy * k_, uv0 = uv; arrived(l, dx, dy); vec4 m7 = mt(7); int code = int(m7.y + .5), units = uWear.w > .5 ? code & 32767 : 0; vec4 uh = vec4(.5); vec2 uf = vec2(0.); if (units > 0) { uv = unitUv(uv0, units, uh, uf, turn); dx *= turn; dy *= turn; }
${direct ? '' : `    float shift = m6.z / max(dist * uPixelAngle, 1e-6); if (shift > 1.5) { // slats and wide joints: two steps down into the relief
      float f = smoothstep(1.5, 4., shift); vec2 s = -vec2(dot(V, T), dot(V, B)) * (turn / max(dot(V, Ng), .3) * m6.z * m3.y * f); float z = 1. - textureGrad(uArhArr, vec3(uv, l), dx, dy).b; for (int i = 0; i < 2; i++) z = mix(z, 1. - textureGrad(uArhArr, vec3(uv + s * z, l), dx, dy).b, .6); uv += s * z; cavity = 1. - z * .75 * f; }`}
    vec3 c = textureGrad(uAlbedoArr, vec3(uv, l), dx, dy).rgb, q = textureGrad(uArhArr, vec3(uv, l), dx, dy).rgb; bool fine = max(dot(dx, dx), dot(dy, dy)) < .0025; if (fine) dh = slopeOf(textureGrad(uNormalArr, vec3(uv, l), dx, dy).xyz); // a tile narrower than 20 pixels has no relief left
  #ifdef CUTOUT
    { float cut = mt(5).a; if (cut > 0.) { float open = meshOpen(dx, dy), a = min(c.r / (2. * cut), 1.), k = clamp((a - .5) / max(fwidth(a), 1e-4) + .5, 0., 1.); ${direct ? `cover = mix(.68, k, open); if (cover < .05) discard;` : `if (mix(.68, k, open) < blueNoise(gl_FragCoord.xy, 2)) discard;`} c *= mix(1.43, 1., open); } } // mesh cloth (uber.glsl.js)
  #endif
    if ((fl & F_STOCH) != 0) { float k = smoothstep(.36, .64, mac.g + (q.b - .5) * .25); if (k > .01) { bool keep = (fl & F_GRAIN) != 0; vec2 u2 = (keep ? uv : vec2(uv.y, -uv.x)) + vec2(.37, .71), x2 = keep ? dx : vec2(dx.y, -dx.x), y2 = keep ? dy : vec2(dy.y, -dy.x); // the same picture turned and shifted, in patches of metres: the eye finds no repeat
      c = mix(c, textureGrad(uAlbedoArr, vec3(u2, l), x2, y2).rgb, k); q = mix(q, textureGrad(uArhArr, vec3(u2, l), x2, y2).rgb, k); if (fine) { vec2 h = slopeOf(textureGrad(uNormalArr, vec3(u2, l), x2, y2).xyz); dh = mix(dh, keep ? h : vec2(-h.y, h.x), k); } } }
    if (a0.x < .45 && (fl & F_WET) == 0 || m6.w > .05) { float mean = textureLod(uArhArr, vec3(.5, .5, l), 12.).g; q.g = mix(q.g, mean, metal < .5 ? .5 : .7); if (m6.w > .05) dh *= .3; } // polished evenly; scratches of brushed metal are finer than the pixels
    if ((fl & F_FLAT) != 0) { bool filled = (code & 32767) > 0 && (fl & F_GRAIN) == 0; float d = q.g - .5; q.r = 1. - clamp((d - .04) * 1.7, 0., filled ? .1 : .75); q.b = clamp(.5 - d * (filled ? .2 : 1.), 0., 1.); }
    if (code > 32767 && dist < 3.5) { // grain, pores, tufts of cloth: below the size of a texel
      bool wood = (fl & F_PORES) != 0; vec2 S = wood ? vec2(7.8, .67) : vec2(2.0833, 3.125) * (m1.w > 0. ? 2.6 : 1.); float k = float(code >> 15) / 255. * (1. - smoothstep(2., 3.5, dist)), b = exp2(uMipBias); vec4 g = textureGrad(uMapArr, vec3(lT.xy * S, 6.), ux * S * b, uy * S * b) * 2. - 1.; if (wood) { g.r = g.r < 0. ? g.r * 1.2 : g.r * .4; g.b *= .06; } float deep = smoothstep(.25, .7, a0.x); c *= 1. + g.r * k; dh += g.gb * (k * (wood ? .16 : .45) * deep * turn / max(m3.z, .1)); q.g += g.a * k * .3 * deep; }
    dh *= m3.z * turn; alb *= c;
    if (units > 0) { int mode = units >> 12; float k = 1. - smoothstep(.2, .7, max(max(abs(dx.x), abs(dy.x)) * float(units & 63), max(abs(dx.y), abs(dy.y)) * float((units >> 6) & 63)) / exp2(uMipBias)); if (mode == 2) k *= .6; alb *= 1. + (uh.w - .5) * .07 * k; rough *= 1. + (uh.z - .5) * .12 * k; // every tile has its own tone and gloss and sits a little askew
      if (mode == 3) { vec2 r = floor(uv0 * 2.); alb *= 1. + .05 * k * turn * dot(mod(r.x + r.y, 2.) < .5 ? T : B, V); } else if (mode != 2) { vec2 tilt = ((uh.xw - .5) * .006 + uf * .004) * k; dh += tilt; coatN = normalize(Ng + T * tilt.x + B * tilt.y); } }
    micro = mix(1., q.r, .9); height = q.b; rough *= mix(1., 2. * q.g, m3.w); cavity *= mix(1., clamp(.62 + q.b * .76, 0., 1.), m6.x); N = normalize(Ng + T * dh.x + B * dh.y);
    if (m6.w > .05 && metal > .5) { vec3 b = normalize(cross(N, T)); N = normalize(mix(N, normalize(cross(cross(V, b), b) * -1.), m6.w * .45)); rough = min(rough * (1. + .25 * m6.w), 1.); } // brushed metal draws a lamp out across its scratches
  }
${quick ? '#endif\n' : ''}  #ifndef INSTANCED
  if (!model && (fl & F_SEAMS) != 0) alb *= seams(Ng, px, py);
  #endif
  alb *= 1. + ((mac.r * .65 + mac.g * .35) * 2. - 1.) * .16 * m6.x;
  if ((fl & F_WET) != 0 && uWet > 0.) { // rain: a film everywhere, puddles in the low spots of flat ground
    float hold = mt(7).x, flat_ = smoothstep(.75, .97, Ng.y), low = .5 - height, field = texture(uMapArr, vec3(mp * vec2(.047, .061) + .11, 0.)).b * .8 + mac.g * .2, lvl = mix(1.15, .68, uWet) + (1. - hold) * .2, pud = smoothstep(lvl - .08, lvl + .07, field + low * .4) * flat_, damp = uWet * mix(.55, 1., flat_) * mix(.8, 1., mac.g) * mix(.6, 1., hold), por = clamp((rough - .35) * 1.7, 0., 1.);
    alb *= mix(vec3(1.), mix(vec3(.8), vec3(.3, .31, .32), por), damp); coat = max(coat, mix(damp * .7, 1., pud)); coatF0 = .022; coatRough = mix(mix(.3, .42, clamp(height + mac.r * .3, 0., 1.)), .045, smoothstep(0., .85, pud)); coatN = normalize(mix(N, Ng, mix(.45, 1., pud))); N = normalize(mix(N, Ng, pud * .8)); rough = mix(rough, rough * .75, damp); micro = mix(micro, 1., pud * .7); cavity = mix(cavity, 1., pud); own = coatRough; }
#endif
  float nv = dot(N, V); if (nv < .02) { N = normalize(N + V * (.02 - nv)); nv = .02; } rough = clamp(rough4(N, clamp(rough, ROUGH_LEAST, 1.)), ROUGH_LEAST, 1.);

  // ---- light from everywhere
  vec3 E = lL; float in_ = lT.w, sky = 1., foot = dist * uPixelAngle; bool mapped = false;
#ifndef FOLIAGE
  vec3 way = lD;
#endif
#if defined(LIGHTMAP) && !defined(CORNERS)
  if (!model && lL.z < -.5) { mapped = true; E = baked(lL.xy, gLamp, int(lA.z >> 22 & 1u)); }
#endif
#if defined(INTERIOR) && !defined(CORNERS)
  if (!model) { if (!inside) in_ = 0.; else if (in_ > .004 && in_ < .996) { vec3 q = vLoc + Ng * .1; in_ = ${direct ? 'behindLine(q.xz, max(lv, 0))' : `smoothstep(-.004, .004, outlineDistance(vec2(q.x, -q.z), uOfficeCount + max(lv, 0)) - uHouseBay.w)`}; } }
#elif !defined(CORNERS)
  in_ = 0.;
#endif
#ifdef PROBED
  if (probed && !mapped && lv >= 0 && (in_ > .3 || lv == uHouseAt.w)) { vec4 r, g, b; probesAt(vLoc + Ng * .1, lv, gLamp, in_ > .3 ? 1. : 0., r, g, b); if (r.x > -1.) { const vec3 Y = vec3(.2126, .7152, .0722); E = fieldE3(r, g, b, Ng); way = vec3(dot(vec3(r.y, g.y, b.y), Y), dot(vec3(r.z, g.z, b.z), Y), dot(vec3(r.w, g.w, b.w), Y)) / max(dot(vec3(r.x, g.x, b.x), Y), 1e-6); } }
#endif
#ifndef FOLIAGE
  float half_ = min(.5 * luma(alb), .42); vec3 dir = way + half_ * Ng; float rel = clamp(max(1. - half_ + dot(dir, N), .25) / max(1. - half_ + dot(dir, Ng), .25), .4, 2.2); // light on the relief against light on the plain face; what the face throws back into the room comes from behind and does not count
#else
  float rel = 1. + .35 * (N.y - Ng.y);
#endif
#ifndef CORNERS
  #ifdef INTERIOR
  if (!model && (inside ? in_ < .98 : !mapped)) { vec3 o = outdoorLight(lW, N, sky) / max(rel, .3); if (uLampA.z > .01 && lv > 0) o += balconyLight(vLoc, lv, Ng) * uLampA.z; if (lv == uHouseAt.w) o += E; E = mix(o, E, in_); mapped = mapped && in_ > .5; }
  #else
  if (!mapped) { vec3 o = outdoorLight(lW, N, sky) / max(rel, .3); if (uLampA.z > .01 && lv > 0) o += balconyLight(vLoc, lv, Ng) * uLampA.z; E = lv == uHouseAt.w ? o + E : o; }
  #endif
#endif
  vec3 plain = E; E *= rel; float shade = 0.;
#ifndef CORNERS
  if (!model && Ng.y > .3) { int f = in_ > .5 ? max(lv, 0) : lv == uHouseAt.w ? lv : -1; float y = f < 0 ? lW.y : vLoc.y; // the shade of furniture, cars and plants on the floor below them, where no light map holds it
    #ifdef LIGHTMAP
    bool had = mapped && uLm.w > .5 && (lA.z >> 22 & 1u) == 0u && in_ > .5;
    #else
    const bool had = false;
    #endif
    if (!had && uFurnOn[f < 0 ? 12 : f] > .5 && (in_ > .5 ? y < .06 : abs(y) < .3 && dist < 160.)) shade = floorShade(vec2(lW.x, lW.z), f, foot) * (in_ > .5 ? .88 : .9 * (1. - smoothstep(120., 160., dist))) * smoothstep(.3, .75, Ng.y); E *= 1. - shade; }
#endif
  float around = mapped ? 1. : ao; vec3 mao = bounces(micro, min(alb, vec3(.5))) * bounces(around, alb); E *= mao;
  float open = in_ > .5 ? uLevelOpen[max(lv, 0)] : 0.; if (open > 0.) E += (max(skyIrradiance(N), vec3(0.)) + uSunE * max(uSunDir.y, 0.) * .07) * (open * mix(.4, 1., smoothstep(0., 3.1, vLoc.y)) * (1. - .6 * shade)) * mao; // ceiling taken off

  // ---- mirror images
  vec3 R = reflect(-V, N); R = normalize(mix(N, R, 1. - rough * rough * rough));
  vec3 Lr, Lc = vec3(0.);
#ifndef FOLIAGE
  vec3 Rc = reflect(-V, coatN); 
  #ifdef INTERIOR
  if (in_ > .5) { vec3 wall = plain * ((1. - half_ + max(dot(way, R), -.6)) / max(1. - half_ + dot(way, Ng), .3) * .4 * INV_PI); // from the probes: metal shows the bright floor from below and the dark ceiling above
    bool gloss = own < .62 || metal > .5; Lr = wall; if (coat > .02 || gloss) { bool top = coat > .02; vec3 l = roomLite(top ? coatN : N, top ? Rc : R, top ? coatRough : rough, wall); if (top) Lc = l; else Lr = l; } // one call in the text: the compiler writes out each of them
    if (open > 0.) { float k = open * smoothstep(-.1, .4, R.y); Lr = mix(Lr, envRadiance(R, rough), k); Lc = mix(Lc, envRadiance(Rc, coatRough), k); }
    if (shade > 0.) { vec3 dark = E * .2 * INV_PI; Lr = mix(Lr, dark, shade * .7); Lc = mix(Lc, dark, shade * .7); } }
  else
  #endif
  { Lr = own > .75 && metal < .3 ? envRadiance(R, rough) * mix(.35, 1., sky) : openLite(R, rough, sky); if (coat > .02) Lc = openLite(Rc, coatRough, sky); if (shade > 0.) { vec3 dark = E * .12 * INV_PI; Lr = mix(Lr, dark, shade * .7); Lc = mix(Lc, dark, shade * .7); } }
#else
  Lr = in_ > .5 ? E * .5 * INV_PI : envRadiance(R, rough) * .7;
#endif
  vec3 F0 = mix(vec3(.08 * m4.x), alb, metal); vec2 ab = envShort(nv, rough); vec3 Fr = (F0 * ab.x + min(50. * max3(F0), 1.) * ab.y) * (1. + F0 * (1. / max(ab.x + ab.y, .05) - 1.)), diff = alb * (1. - metal) * (1. - max3(Fr));
  float so = clamp(pow(nv + ao * micro, exp2(-16. * rough - 1.)) - 1. + ao * micro, 0., 1.) * sq(clamp(1. + dot(R, Ng), 0., 1.)), sheen = m1.w > 0. ? m1.w * mix(.1, .75, sq(1. - nv)) : 0., base = 1. - sheen, Fc = 0.; vec3 fuzz = sqrt(alb);
#ifndef FOLIAGE
  if (coat > .02) { Fc = coat * (coatF0 + (1. - coatF0) * pow5(1. - clamp(dot(coatN, V), 0., 1.))); base *= 1. - Fc; }
#endif
  float soC = so;
#ifdef MIRROR
  oMirror = uvec2(0u);
  #ifndef FOLIAGE
  { bool top = coat > .02 && coatRough < rough - .1 && Fc > .015; float r_ = top ? coatRough : rough, k = 1. - smoothstep(.32, .42, r_), free_ = micro * sq(clamp(1. + dot(R, Ng), 0., 1.)), w = (top ? Fc : luma(Fr) * base) * free_ * k; // one ray per pixel: for the coat where there is one, else for what lies below it
    if (w > .02) { vec3 m = top ? Rc : reflect(-V, N); float low = dot(m, Ng); if (low < .02) m = normalize(m + Ng * (.02 - low)); vec4 q = rayed(lW, slips); q.a *= k; if (top) { Lc = mix(Lc, q.rgb, q.a); soC = mix(so, free_, q.a); } else { Lr = mix(Lr, q.rgb, q.a); so = mix(so, free_, q.a); } // a ray sees what stands in its way, the guess from the shade in the corners is for the light without rays
      oMirror = rayFor(m, w, r_, metal > .5 ? 4u : 1u); } }
  #endif
#endif
  vec3 Lo = (diff * E * INV_PI + Fr * Lr * so) * base + sheen * (1. - Fc) * fuzz * E * INV_PI + Fc * Lc * soC;

  // ---- sun
  if (uSunE.g > 0.) { float nl = dot(N, uSunDir), ng = dot(Ng, uSunDir); vec3 S = uSunE;
  #ifdef INTERIOR
    if (in_ > .5) S *= mix(vec3(1.), uGlassT.rgb, 1. - uLevelOpen[max(lv, 0)] * smoothstep(.1, .4, uSunDir.y));
  #endif
  #ifdef FOLIAGE
    float s = ng != 0. ? sunLite(lW + uSunDir * .06, uSunDir, 1.) : 0., back = clamp(-nl * .75 + .25, 0., 1.), fwd = pow(clamp(dot(V, -uSunDir), 0., 1.), 6.); bool skin = m4.z < -1.5; vec3 tc = (skin ? alb * vec3(1., .45, .3) : pow(max(alb, vec3(.001)), vec3(.72)) * vec3(1.05, 1.1, .55)) * (trans * INV_PI); Lo += tc * S * (s * (back + fwd * .9));
  #else
    bool front = ng > 0. && nl > 0., back = trans > 0. && ng < 0.; float s = 0.; if (front || back) s = sunLite(front ? lW : lW + uSunDir * .06, front ? Ng : uSunDir, front ? ng : 1.); if (back) { Lo += alb * fuzz * S * (trans * INV_PI * base * -ng * s); s = 0.; } // cloth with the sun behind it glows
  #endif
    if (s > 0. && nl > 0.) { vec3 H = normalize(V + uSunDir); float nh = clamp(dot(N, H), 0., 1.), vh = clamp(dot(V, H), 0., 1.), a = min(rough * rough + .0023, 1.), a2 = a * a, d = (nh * a2 - nh) * nh + 1., vis = .5 / max(mix(2. * nl * nv, nl + nv, a), 1e-4); vec3 F = F0 + (min(50. * max3(F0), 1.) - F0) * pow5(1. - vh);
      vec3 f = (diff * INV_PI + min(a2 / (PI * d * d), 4e3) * vis * F) * base; if (sheen > 0.) f += sheen * fuzz * .32;
      if (coat > .02) { float c = coatRough * coatRough + .0023, c2 = c * c; 
  #ifndef FOLIAGE
        nh = clamp(dot(coatN, H), 0., 1.);
  #endif
        d = (nh * c2 - nh) * nh + 1.; f += min(c2 / (PI * d * d), 4e3) * vis * coat * (coatF0 + (1. - coatF0) * pow5(1. - vh)); }
      Lo += f * S * (nl * s * clamp(nl + 2. * micro * micro - 1., 0., 1.)); } }
#ifdef FOLIAGE
  { bool skin = m4.z < -1.5; Lo += (skin ? alb * vec3(1., .45, .3) : pow(max(alb, vec3(.001)), vec3(.72)) * vec3(1.05, 1.1, .55)) * lD * (trans * INV_PI * ao * (skin ? .2 : .75)); } // light on the far side
#else
  if (trans > 0.) Lo += alb * fuzz * (trans * INV_PI * base) * (in_ > .5 ? E * .6 : max(skyIrradiance(-Ng), vec3(0.)) * .8);
#endif
  Lo *= mix(1., cavity, .8);

  // ---- things that glow
  int ch = int(lA.w >> 9 & 15u) - 1;
  if (ch >= 0) { vec3 emit = mt(2).rgb, tone = vec3(1.); float k = ch < 4 ? uLampA[ch] : uLampB[ch - 4], ring = m3.x < -.5 ? m6.z : 0., n = ring > 0. ? max(ring, 1.) : 0.;
    if (ch == 0) k *= a0.y > 0. && a0.y < .2 ? step(max3(emit) + 1e3 * n, 8.) : a0.y; // dimmed far down: only the desk lamps are on
    if (ch == 2 && Ng.y < -.5) k *= balconyDisc(vLoc, lv); if (ch == 7 && (lA.z >> 21 & 1u) != 0u) k = 0.; // not every tenant has the balcony lamps on; parked cars have their lamps off
    if (ch < 2 || ch == 5) { float m = max(dot(Ng, V), .02), opal = .51 + .85 * pow(m, 1.5), warm = 0.; // opal glass and diffusers get darker towards the rim
      if (ring < 0.) { float q = min(lT.y / -ring, 1.); q *= q; k *= .147 + .235 * q + 4.41 * q * q * q * q * q; warm = 1. - q; } else if (n > 0. && n < 1.2) { k *= opal; warm = max(.4 - m * m, -.1); } else k *= n > 0. ? .47 * (n + 1.) * pow(m, n - 1.) + .06 * opal : opal;
      if (warm != 0.) { vec3 c = max(emit, vec3(1e-6)); tone = pow(c / max3(c), vec3(warm)); tone *= luma(c) / luma(c * tone); } }
    Lo += emit * tone * (ch == 0 ? gLamp / max(luma(gLamp), 1e-4) : ch == 6 ? mix(vec3(1.32, .93, .6), vec3(1.), saturate(uLampB.z * 1.34 - .34)) : vec3(1.)) * k; }

  if ((vIds.y & 5) != 0) { float k = (vIds.y & 4) != 0 ? .7 : .4, f = clamp(Ng.y, 0., 1.) * .6 + .4 * exp(-max(vLoc.y, 0.) * 3.) + .12; Lo = mix(Lo, Lo * (uMark.rgb * 1.6 + .2) + uMark.rgb * (.16 / max(uExposure, 1e-9)), k * f * (.55 + .45 * uMark.a)); } // selected or highlighted office
  if (dist > 20.) Lo = applyAerial(Lo, lW); if (uPane.w > .5 ? in_ > .5 && lv > 0 && open <= 0. : !here(lW)) Lo *= uPane.rgb; // what lies behind a pane: its tint (the blend can only darken), and seen from a room the gain that holds the view back
#ifdef DEBUG_VIEW
  Lo = (DEBUG_VIEW == 1 ? alb : DEBUG_VIEW == 2 ? N * .5 + .5 : DEBUG_VIEW == 3 ? vec3(rough) : DEBUG_VIEW == 4 ? vec3(around) : DEBUG_VIEW == 5 ? E * INV_PI * uExposure : DEBUG_VIEW == 6 ? Lr * uExposure : DEBUG_VIEW == 7 ? vec3(metal, coat, in_) : plain * INV_PI * uExposure) / max(uExposure, 1e-9);
#endif
  int goes = int(lA.w >> 13 & 255u); outColor = vec4(min(max(Lo, vec3(0.)), vec3(6e4)), ${direct ? `cover);` : `goes > 0 ? -float(goes) : (lA.z >> 24 & 1u) != 0u ? .4 : 1.);`}
}`;
/** quick: the short text for the moving view */
export const liteFragment = (chunks, quick = false) => fragment(chunks, direct && quick);
