// Vertex side of the uber shader family. Main, prepass and shadow variants share this text, so positions match bit for bit.
// Defines: INSTANCED (+ MULTI_DRAW), WIND, LIGHTMAP, VOLUME (+ INTERIOR, FOLIAGE, QUALITY on the fragment side)
export const UBER_VERTEX = /* glsl */`
in float aMat; in vec4 color;
#ifndef INSTANCED
in float aOffice;              // offices.json index, + 32768 = inside the enclosed floor
#endif
#ifdef LIGHTMAP
in vec2 uv1; out vec2 vUv1;
#endif
#ifdef WIND
in vec4 aWind; uniform vec4 uWind;            // aWind: bend weight, phase · uWind: xy direction (world xz), z strength, w gust frequency
#endif
uniform vec4 uObj;             // x added to office indices > 0, y level 0..11 (-1 = exterior / absolute), z -, w -
uniform float uLevelY[12];     // world y of every finished floor, incl. the explode offset
uniform float uLevelLod[12];   // > 1: things on this floor are seen from outside through reflecting glass, coarser LODs will do (instancer.js)
flat out int vMat;             // material row after palette substitution
flat out ivec4 vIds;           // office index, state flags (1 highlight, 2 hidden, 4 selected), level (-1 none), variant
flat out vec4 vInst;           // x lamp dimmer, y random 0..1, z layout variant, w LOD fade (1 = opaque)
out vec3 vW; out vec3 vN; out vec2 vUv; out vec4 vCol; out vec3 vLoc; out float vInside;

#ifdef INSTANCED
uniform highp sampler2D uInstTex;    // 3 texels per instance: [x, y above floor, z, rot] [scale, dx, dz, seed] [office, level, variant, lod scale]
uniform highp usampler2D uListTex;   // visible instance ids, one run per draw
uniform highp sampler2D uDrawTex;    // 2 texels per draw: [list offset, lod near, lod far, flags] [half x, half z, rigid border, -]
uniform int uDrawBase;
#ifdef MULTI_DRAW
#define DRAW_ID (uDrawBase + gl_DrawID)
#else
#define DRAW_ID uDrawBase
#endif
ivec2 texel2(int i, int w) { return ivec2(i % w, i / w); }
/** 9-slice stretch: parts within the rigid border (legs, bevels) move, the middle scales */
float stretch1(float x, float h, float d, float b) { float a = abs(x), i = max(h - b, .3 * h); return sign(x) * (a > i ? a + d : a * (i + d) / i); }
#endif

#ifdef VOLUME
uniform highp sampler3D uVol[4]; uniform vec4 uVolXf, uVolH; uniform float uVolLevel[12], uVolOn; out vec4 vVolR, vVolG, vVolB; // uVol: daylight SH-L1 of r, g, b + lamps (rgb, vertical ratio)
uniform highp sampler2D uOffData;      // texel 12 of an office row: colour of its lamps (mat_light.js)
void sampleVolume(vec3 loc, int level, vec3 dim) {
  float l = level >= 0 ? uVolLevel[level] : -1.; vVolR = vec4(-9., 0., 0., 0.); vVolG = vVolB = vec4(0.); if (uVolOn < .5 || l < 0.) return;
  vec3 c = vec3((vec2(loc.x, -loc.z) - uVolXf.xy) * uVolXf.zw + .5 / vec2(textureSize(uVol[0], 0).xy), (l * uVolH.z + clamp((loc.y - uVolH.x) * uVolH.y, 0., uVolH.z - 1.) + .5) / uVolH.w); vec4 a = textureLod(uVol[3], c, 0.) * vec4(dim, 1.);
  vVolR = textureLod(uVol[0], c, 0.) + a.r * vec4(1., 0., a.a, 0.); vVolG = textureLod(uVol[1], c, 0.) + a.g * vec4(1., 0., a.a, 0.); vVolB = textureLod(uVol[2], c, 0.) + a.b * vec4(1., 0., a.a, 0.);
}
#endif

void main() {
  vec3 p = position, n = normal, wp; int mat = int(aMat + .5), office = 0, level = int(uObj.y + (uObj.y < 0. ? -.5 : .5)), variant = 0; float seed = 0., fade = 1.;
#ifdef INSTANCED
  ivec2 dw = textureSize(uDrawTex, 0); vec4 d0 = texelFetch(uDrawTex, texel2(DRAW_ID * 2, dw.x), 0), d1 = texelFetch(uDrawTex, texel2(DRAW_ID * 2 + 1, dw.x), 0);
  int id = int(texelFetch(uListTex, texel2(int(d0.x + .5) + gl_InstanceID, textureSize(uListTex, 0).x), 0).r) * 3, iw = textureSize(uInstTex, 0).x;
  vec4 i0 = texelFetch(uInstTex, texel2(id, iw), 0), i1 = texelFetch(uInstTex, texel2(id + 1, iw), 0), i2 = texelFetch(uInstTex, texel2(id + 2, iw), 0);
  if (i1.y != 0.) p.x = stretch1(p.x, d1.x, i1.y, d1.z); if (i1.z != 0.) p.z = stretch1(p.z, d1.y, i1.z, d1.z);
  p *= i1.x; float cs = cos(i0.w), sn = sin(i0.w); mat3 rot = mat3(cs, 0., -sn, 0., 1., 0., sn, 0., cs);
  office = int(i2.x + .5); level = int(i2.y + (i2.y < 0. ? -.5 : .5)); variant = int(i2.z + .5); seed = i1.w; vInside = variant >= 256 ? 1. : 0.; variant &= 255;
  #ifdef WIND
  { float ph = seed * 6.283 + aWind.y * 6.283, t = uTime * uWind.w, b = aWind.x * aWind.x * uWind.z; vec2 o = uWind.xy * (sin(t + ph + dot(i0.xz, vec2(.21, .17))) * .5 + .35 + .25 * sin(t * 2.7 + ph * 1.7)) + vec2(sin(t * 3.9 + ph * 3.), cos(t * 4.7 + ph * 2.)) * .22; vec3 q = rot * p; q.xz += o * b; q.y -= dot(o, o) * b * .25; wp = q; }
  #else
  wp = rot * p;
  #endif
  n = rot * n; wp += vec3(i0.x, i0.y, i0.z); vLoc = wp; if (level >= 0) wp.y += uLevelY[level];
  float dist = distance(vec3(i0.x, i0.y + (level >= 0 ? uLevelY[level] : 0.), i0.z), uCamPos) * i2.w * (vInside > .5 && level >= 0 ? uLevelLod[level] : 1.); // LOD cross-fade: two neighbouring LODs are drawn with complementary dither masks (instancer.js uses the same distance)
  if (d0.y > 0.) fade = min(fade, smoothstep(d0.y * .92, d0.y * 1.08, dist)); if (d0.z > 0.) fade = min(fade, 1. - smoothstep(d0.z * .92, d0.z * 1.08, dist)) ; if (d0.y > 0. && dist < d0.y * 1.08) fade = -fade;
#else
  office = int(aOffice + .5); vInside = office >= 32768 ? 1. : 0.; office &= 32767; if (office > 0) office = max(office + int(floor(uObj.x + .5)), 0);
  wp = (modelMatrix * vec4(p, 1.)).xyz; n = mat3(modelMatrix) * n; vLoc = level >= 0 ? p : wp;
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
  sampleVolume(vLoc, vInside > .5 ? level : -1, office > 0 ? (level == 0 ? uLampB.y : uLampA.x * vInst.x) * texelFetch(uOffData, ivec2(12, min(office, uOfficeCount - 1)), 0).rgb : vec3(level == 0 ? max(uLampA.y, uLampB.y) : uLampA.y));
#endif
  gl_Position = clipPosition(wp);
  if ((flags & 2) != 0) gl_Position = vec4(2., 2., 2., 1.); // hidden office
}
`;
