// Vertex side of the uber shader family. Main, prepass and shadow variants share this text, so positions match bit for bit.
// Defines: INSTANCED (+ MULTI_DRAW), WIND, LIGHTMAP, VOLUME (+ INTERIOR, FOLIAGE, QUALITY on the fragment side)
// Computers: what a thing does without of these stands in the bits of uObj.w instead of a define, so that far fewer programs are made (materials.js, uber(); on Windows the large ones take seconds each). Phones keep their own text by the letter: their WebGPU programs are found by it
import { HOUSE } from './house.glsl.js'; import { UBER_ROOMS } from './uber_light.glsl.js'; import { direct } from '../../core/quality.js';
/** light of the probes of a storey at a place: SH-L1 of r, g, b, r.x -9: there is none. day: share of the daylight, 0 = only the lamps.
 *  uVol: daylight of r, g, b, lamps rgb; uVolDir: where the light of the lamps comes from (c1 / c0); phones have the five parts one above the other in one texture (uVolAll, mat_bake.js): their shaders read it per pixel too, and those have 16 places for textures */
export const PROBES = /* glsl */`uniform vec4 uVolXf, uVolH; uniform float uVolLevel[12], uVolOn; uniform vec2 uVolZ[12]; /* per storey: height of the lowest probes, 1 / their step */
#ifdef ONE_VOLUME
uniform highp sampler3D uVolAll;
#define VOL(k) textureLod(uVolAll, vec3(c.xy, (c.z + float(k)) * .2), 0.)
#define VOL_WAY VOL(4).rgb
#define VOL_SIZE textureSize(uVolAll, 0).xy
#else
uniform highp sampler3D uVol[4], uVolDir;
#define VOL(k) textureLod(uVol[k], c, 0.)
#define VOL_WAY (textureLod(uVolDir, c, 0.).rgb * 3.2 - 1.6)
#define VOL_SIZE textureSize(uVol[0], 0).xy
#endif
void probesAt(vec3 loc, int level, vec3 dim, float day, out vec4 r, out vec4 g, out vec4 b) {
  float l = level >= 0 ? uVolLevel[level] : -1.; r = vec4(-9., 0., 0., 0.); g = b = vec4(0.); if (uVolOn < .5 || l < 0.) return;
  vec3 c = vec3((vec2(loc.x, -loc.z) - uVolXf.xy) * uVolXf.zw + .5 / vec2(VOL_SIZE), (l * uVolH.z + clamp((loc.y - uVolZ[level].x) * uVolZ[level].y, 0., uVolH.z - 1.) + .5) / uVolH.w), a = VOL(3).rgb * dim; vec4 d = vec4(1., VOL_WAY);
  r = VOL(0) * day + a.r * d; g = VOL(1) * day + a.g * d; b = VOL(2) * day + a.b * d;
}
`;
/** bits of uObj.w */
export const HAS = { map: 1, probes: 2, holes: 4, sways: 8 };
const text = desk => /* glsl */`
${direct ? 'in vec2 aMat; /* row of the material and what aOffice is below, both / 65535: Metal reads whole numbers of 16 bits as floats only in this form, for every other one the browser keeps a copy of its own */' : 'in float aMat;'} in vec4 color;
#ifndef INSTANCED
${direct ? '' : 'in float aOffice;'}              // offices.json index, + 32768 = inside the enclosed floor, + 49152 = in the line of the glass, every pixel decides by itself
#endif
#ifdef LIGHTMAP
in vec2 uv1; out vec2 vUv1;
#endif
#ifdef WIND
in vec4 aWind; uniform vec4 uWind; out float vSway; // aWind: bend weight, phase · uWind: xy direction (world xz), z strength, w gust frequency · vSway: how far this vertex swings (m)
#endif
uniform vec4 uObj;             // x added to office indices > 0, y level 0..11 (-1 = exterior / absolute), z -, w ${desk ? '1 has light maps + 2 asks the probes + 4 has holes + 8 sways' : '-'}
uniform float uLevelY[12];     // world y of every finished floor, incl. the explode offset
uniform float uLevelLod[12];   // > 1: things on this floor are seen from outside through reflecting glass, coarser LODs will do (instancer.js)
flat out int vMat;             // material row after palette substitution
flat out ivec4 vIds;           // office index, state flags (1 highlight, 2 hidden, 4 selected), level (-1 none), variant (+ 512: moves, then its row in uInstTex + 1 from bit 10 on)
flat out vec4 vInst;           // x lamp dimmer, y random 0..1, z layout variant, w LOD fade (1 = opaque)
out vec3 vW; out vec3 vN; out vec2 vUv; out vec4 vCol; out vec3 vLoc; out float vInside;

#ifdef INSTANCED
uniform highp sampler2D uInstTex;    // 3 texels per instance: [x, y above floor, z, rot] [scale, dx, dz, seed] [office, level (+ .25: stands in the line of the glass, half inside), variant + 256 inside + 512 moves + 1024 tilt + 2048 x distance in 5 cm where it dissolves (8 bits) + 524288 x place where a hand takes hold (5 bits, 0 = none, steps of 4 cm across the width, 16 = middle) (dx, dz = nose up, right side up in rad), lod scale]
uniform highp usampler2D uListTex;   // visible instance ids, one run per draw
uniform highp sampler2D uDrawTex;    // 2 texels per draw: [list offset, lod near, lod far, flags] [half x, half z, rigid border, -]
uniform int uDrawBase;
#ifdef MULTI_DRAW
#define DRAW_ID (uDrawBase + gl_DrawID)
#else
#define DRAW_ID uDrawBase
#endif
#ifdef QUALITY
#if QUALITY >= 1
#define GRIP
out vec2 vGrip;                      // m from the place where a hand takes hold (doors, switches), across the width and up; 9 = none
#endif
#endif
ivec2 texel2(int i, int w) { return ivec2(i % w, i / w); }
/** 9-slice stretch: parts within the rigid border (legs, bevels) move, the middle scales */
float stretch1(float x, float h, float d, float b) { float a = abs(x), i = max(h - b, .3 * h); return sign(x) * (a > i ? a + d : a * (i + d) / i); }
#endif

#ifdef VOLUME
uniform float uFurnOn[13]; /* 1: furniture stands on this storey */ out vec4 vVolR, vVolG, vVolB;
${HOUSE}${UBER_ROOMS}${PROBES}void sampleVolume(vec3 loc, int level, vec3 dim, float day) { probesAt(loc, level, dim, day, vVolR, vVolG, vVolB); }
#endif

void main() {
#ifdef WIND
  vSway = 0.;
#endif
  vec3 p = position, n = normal, wp; int mat = int(${direct ? 'aMat.x * 65535.' : 'aMat'} + .5), office = 0, level = int(uObj.y + (uObj.y < 0. ? -.5 : .5)), variant = 0; float seed = 0., fade = 1.;
#ifdef INSTANCED
  ivec2 dw = textureSize(uDrawTex, 0); vec4 d0 = texelFetch(uDrawTex, texel2(DRAW_ID * 2, dw.x), 0), d1 = texelFetch(uDrawTex, texel2(DRAW_ID * 2 + 1, dw.x), 0);
  int id = int(texelFetch(uListTex, texel2(int(d0.x + .5) + gl_InstanceID, textureSize(uListTex, 0).x), 0).r) * 3, iw = textureSize(uInstTex, 0).x;
  vec4 i0 = texelFetch(uInstTex, texel2(id, iw), 0), i1 = texelFetch(uInstTex, texel2(id + 1, iw), 0), i2 = texelFetch(uInstTex, texel2(id + 2, iw), 0);
  int bits = int(i2.z + .5); float cs = cos(i0.w), sn = sin(i0.w); mat3 rot = mat3(cs, 0., -sn, 0., 1., 0., sn, 0., cs);
  if ((bits & 1024) != 0) { vec2 c = cos(i1.yz), s = sin(i1.yz); rot = rot * mat3(1., 0., 0., 0., c.x, s.x, 0., -s.x, c.x) * mat3(c.y, s.y, 0., -s.y, c.y, 0., 0., 0., 1.); } // on a slope: nose up and right side up take the place of the stretch
  else { if (i1.y != 0.) p.x = stretch1(p.x, d1.x, i1.y, d1.z); if (i1.z != 0.) p.z = stretch1(p.z, d1.y, i1.z, d1.z); }
  p *= i1.x;
  #ifdef GRIP
  { int hold = bits >> 19; vGrip = hold > 0 ? vec2(position.x - float(hold - 16) * .04, position.y - 1.04) : vec2(9.); }
  #endif
  office = int(i2.x + .5); level = int(i2.y + (i2.y < 0. ? -.5 : .5)); variant = bits & 767; if ((bits & 512) != 0) variant |= min(id / 3 + 1, 254) << 10; /* its row: the resolve follows it (taa.js) */ seed = i1.w; vInside = (bits & 256) != 0 ? 1. : fract(i2.y) > .1 ? .4 : 0.; // 512 = moves
  ${desk ? `wp = rot * p;
  #ifdef WIND
  if ((int(uObj.w) & ${HAS.sways}) != 0)` : '#ifdef WIND'}
  { float ph = seed * 6.283 + aWind.y * 6.283, t = uTime * uWind.w, b = aWind.x * aWind.x * uWind.z * (vInside > .5 ? .04 : 1.); vec2 o = uWind.xy * (sin(t + ph + dot(i0.xz, vec2(.21, .17))) * .5 + .35 + .25 * sin(t * 2.7 + ph * 1.7)) + vec2(sin(t * 3.9 + ph * 3.), cos(t * 4.7 + ph * 2.)) * .22; vec3 q = rot * p; q.xz += o * b; q.y -= dot(o, o) * b * .25; wp = q; vSway = length(o) * b; }
${desk ? '' : `  #else
  wp = rot * p;
`}  #endif
  n = rot * n; wp += vec3(i0.x, i0.y, i0.z); vLoc = wp; if (level >= 0) wp.y += uLevelY[level];
  float away = distance(vec3(i0.x, i0.y + (level >= 0 ? uLevelY[level] : 0.), i0.z), uCamPos), dist = away * i2.w * (vInside > .5 && level >= 0 ? uLevelLod[level] : 1.); // LOD cross-fade: two neighbouring LODs are drawn with complementary dither masks (instancer.js uses the same distance)
#ifndef LITE /* phones: the list holds one level of detail per thing */
  if (d0.y > 0.) fade = min(fade, smoothstep(d0.y * .92, d0.y * 1.08, dist)); if (d0.z > 0.) fade = min(fade, 1. - smoothstep(d0.z * .92, d0.z * 1.08, dist)) ; if (d0.y > 0. && dist < d0.y * 1.08) fade = -fade;
#endif
  if ((bits >> 11 & 255) > 0) { float r = float(bits >> 11 & 255) * .05, k = smoothstep(r * .92, r * 1.08, away); fade = clamp(fade, -k, k); if (k <= 0.) wp = uCamPos; } // people step out of the picture before the camera stands in them
#else
  office = int(${direct ? 'aMat.y * 65535.' : 'aOffice'} + .5); vInside = office >= 49152 ? .4 : office >= 32768 ? 1. : 0.; office &= 16383; if (office > 0) office = max(office + int(floor(uObj.x + .5)), 0);
  wp = (modelMatrix * vec4(p, 1.)).xyz; n = mat3(modelMatrix) * n; vLoc = wp; if (level >= 0) vLoc.y -= uLevelY[level]; // also right for parts that move on their own: doors, lift leaves
#endif
  vec4 st = texelFetch(uOfficeTex, ivec2(min(office, uOfficeCount - 1), 0), 0) * 255.; int flags = int(st.b + .5);
  int pal = int(st.r + .5); // palette of the office: one line of replacement rows per palette, -1 = keep
  if (pal < textureSize(uPaletteTex, 0).y) { int m = int(texelFetch(uPaletteTex, ivec2(mat, pal), 0).r); if (m >= 0) mat = m; }
  vMat = mat; vIds = ivec4(office, flags, level, variant); vInst = vec4(st.g / 255., seed, st.a, fade);
  vW = wp; vN = n; vUv = uv; vCol = color;
#ifdef LIGHTMAP
  vUv1 = uv1;
#endif
#ifdef VOLUME
  bool probes = vInside > .3, roof = !probes && level == uHouseAt.w; // parts with a lightmap do not need them. What stands on the roof terrace takes the light of its lamps from them, sky and sun come from outdoorLight(); balconies: balcony.glsl.js, which knows whose lamps are on
${desk ? `  int has = int(uObj.w); if ((has & ${HAS.probes}) == 0) probes = roof = false;
#ifdef LIGHTMAP
  if ((has & ${HAS.map}) != 0 && uv1.x < .9999) probes = false;
#endif` : `#if defined(LIGHTMAP) && !defined(LITE) /* phones want to know where the light comes from there too (lite.glsl.js) */
  if (uv1.x < .9999) probes = false;
#endif`}
  float day = roof ? 0. : 1.;
#ifdef INSTANCED
  // the probes were baked in empty rooms, and what stands in a room swallows daylight: path traced with and without furniture (4 rooms, 3 hours) table tops get .84 to .89 of it, sides of furniture .74 to .84. The lamps hang above, their light stays the same
  if (probes && level >= 0 && uFurnOn[level] > .5) day = 1. - .18 * smoothstep(-.6, -.1, normalize(n).y);
#endif
  int room = min(office, uOfficeCount - 1); float lamp = vInst.x;
#ifndef INSTANCED
  if (room == 0 && probes && level >= 0 && level != uHouseAt.x && level <= uHouseAt.z && distance(wp, uCamPos) < 40.) { vec3 q = vLoc + normalize(n) * .12; room = officeBehind(vec2(q.x, -q.z), uOfficeCount + level); if (room > 0) lamp = od(10, room).a; } // frames of the facade: the lamps of the room behind them
#endif
  vec3 lamps = roof ? vec3(max(uLampB.x, uLampA.z)) : room > 0 ? (level == uHouseAt.x ? uLampB.y : uLampA.x * lamp) * od(12, room).rgb : vec3(level == uHouseAt.x ? max(uLampA.y, uLampB.y) : uLampA.y);
  sampleVolume(vLoc + normalize(n) * .1, probes || roof ? level : -1, lamps, day); // thin parts, door frames and pictures sit in the walls: ask the room in front of them
#ifdef LITE
  gLamp = lamps;
#endif
#endif
  gl_Position = clipPosition(wp);
  if ((flags & 2) != 0) gl_Position = vec4(2., 2., 2., 1.); // hidden office
}
`;
export const UBER_VERTEX = text(false), /** computers */ UBER_VERTEX_DESK = text(true);
