// Assembly of the uber shader family (one vertex text, three fragment texts). Variants are chosen by #defines in materials.js.
//   INSTANCED MULTI_DRAW WIND FOLIAGE INTERIOR LIGHTMAP VOLUME QUALITY 0..3
import { COMMON, VERTEX } from './common.glsl.js';
import { BRDF } from './brdf.glsl.js';
import { HAS, UBER_VERTEX, UBER_VERTEX_DESK } from './uber_vertex.glsl.js';
import { UBER_SURFACE } from './uber_surface.glsl.js';
import { ARRIVED, MAP_NOISE, UBER_WEAR } from './uber_wear.glsl.js';
import { GLASS_LINE, UBER_LIGHT, UBER_OUTLINE } from './uber_light.glsl.js';
import { GLASS_CAUSTICS } from './glass_caustics.glsl.js';
import { RTFX_LAYERS } from './rtfx_layers.glsl.js';

export const uberVertex = `${COMMON}${VERTEX}${UBER_VERTEX}`, /** computers: main pass, prepass and shadows */ uberVertexDesk = `${COMMON}${VERTEX}${UBER_VERTEX_DESK}`;

/** f < 0: complementary mask of the neighbouring LOD; e: tolerance of the main pass, so that it never drops a pixel the prepass has let through */
const LOD_CLIP = /* glsl */`
void lodClip(float f, float e) { if (f >= 1.) return; float n = blueNoise(gl_FragCoord.xy, 5); if (f >= 0. ? n >= f + e : n < 1. + f - e) discard; }
`;

export const uberMain = ({ SKY, SHADOWS }) => /* glsl */`${COMMON}${MAP_NOISE}${SKY}${SHADOWS}${BRDF}
layout(location=0) out vec4 outColor;
${ARRIVED}${UBER_WEAR}${UBER_SURFACE}${GLASS_CAUSTICS}${RTFX_LAYERS}${UBER_LIGHT}
uniform vec4 uMark;                // rgb colour of highlighted offices, a pulse 0..1
#ifdef INSTANCED
${LOD_CLIP}
#endif
void main() {
#ifdef INSTANCED
  lodClip(vInst.w, .01);
  #ifdef FOLIAGE
  if (uObj.z > .5) { // no prepass: the holes between the leaves are cut here
    float cut = texelFetch(uMatTex, ivec2(5, vMat), 0).a, a = texture(uAtlasAlb, vUv).a; if (cut > 0. && (a - cut) / max(fwidth(a), 1e-4) + .5 < blueNoise(gl_FragCoord.xy, 2)) discard; }
  #endif
#endif
  vec3 V = uCamPos - vW; float dist = length(V); V /= max(dist, 1e-4); Surf s = surface(V, dist, min(texture(uAOTex, gl_FragCoord.xy / uResolution).r, 1.));
#ifdef DEBUG_VIEW
  vec3 dbg = DEBUG_VIEW == 1 ? s.alb : DEBUG_VIEW == 2 ? s.N * .5 + .5 : DEBUG_VIEW == 3 ? vec3(s.rough) : DEBUG_VIEW == 4 ? vec3(s.ao) : vec3(s.height); outColor = vec4(dbg / max(uExposure, 1e-9) , 1.); return;
#endif
  vec3 c = shade(s, V, dist);
#ifdef EXACT
  if (isnan(c.r + c.g + c.b)) c = vec3(0.); // Apple: a program with this word in it is computed exactly (quality.js, exactMath)
#endif
  if ((vIds.y & 5) != 0) { // selected / highlighted office: warm tint, stronger on the floor and near the walls' feet
    float k = (vIds.y & 4) != 0 ? .7 : .4, f = clamp(s.Ng.y, 0., 1.) * .6 + .4 * exp(-max(vLoc.y, 0.) * 3.) + .12; c = mix(c, c * (uMark.rgb * 1.6 + .2) + uMark.rgb * (.16 / max(uExposure, 1e-9)), k * f * (.55 + .45 * uMark.a)); }
  outColor = vec4(min(applyAerial(c, vW), vec3(6e4)), rtfxWay > 0. ? 1. + dist + rtfxWay : 1. - rtfxGoes); // a > 1: the pixel shows a mirror image this far away; below 1: one of something that drives (taa.js)
}`;

/** view normal (octahedral), roughness, motion flag; alpha test + LOD dither happen here, the main pass runs with depthFunc EQUAL (things without a prepass do both in the main pass) */
export const uberDepth = /* glsl */`${COMMON}${MAP_NOISE}${ARRIVED}
layout(location=0) out vec4 outColor; layout(location=1) out vec4 outGloss; // 1: the layer that mirrors (rtfx_layers.glsl.js), dropped when nobody asked for it
#ifdef WIND
in float vSway;
#endif
#if defined(FOLIAGE) || QUALITY < 1
flat in int vMat; flat in vec4 vInst; flat in ivec4 vIds; in vec3 vN; in vec2 vUv;
#ifdef FOLIAGE
uniform sampler2D uAtlasAlb;
#elif defined(CUTOUT)
uniform vec4 uObj;
#endif
#else
${BRDF}${UBER_WEAR}${UBER_SURFACE}${UBER_OUTLINE}${RTFX_LAYERS}
vec4 mirrorLayer() {
  if (uRtfxOn.x <= 0.) return vec4(0.); vec3 Ng = inWall(normalize(gl_FrontFacing ? vN : -vN)); float in_ = vInside; if (in_ > .004 && in_ < .996) { vec3 q = vLoc + Ng * .1; in_ = outlineDistance(vec2(q.x, -q.z), uOfficeCount + max(vIds.z, 0)) > ${GLASS_LINE} ? 1. : 0.; } // as in shade()
  bool inside = in_ > .5, moves = (vIds.w & 512) != 0; if (inside && vIds.z != int(uRtfxOn.w)) return vec4(0.); vec4 m1 = mt(1), m4 = mt(4), plain = glPlain(Ng, inside, moves); if (mt(0).a > .55 && m1.y < .01 && ((int(m4.y + .5) & F_WET) == 0 || uWet <= 0.)) return plain;
  vec3 V = uCamPos - vW; float dist = length(V); V /= max(dist, 1e-4); Surf s = surface(V, dist, 1.); float r = glKeep(s.rough, specularAA(s.N, s.rough)), cr = s.coat > .01 ? glKeep(s.coatRough, specularAA(s.coatN, s.coatRough)) : 1., fc = s.coat * (s.coatF0 + (1. - s.coatF0) * pow5(1. - clamp(dot(s.coatN, V), 0., 1.)));
  vec4 g = glPack(s.N, s.coatN, r, cr, s.own, max3(specAlbedo(vec3(mix(.08 * m4.x, .75, s.metal)), envBRDF(clamp(dot(s.N, V), 1e-3, 1.), r))) * (1. - fc), fc, s.T, s.aniso * step(.5, s.metal), inside, moves); return g.w > 0. ? g : plain;
}
#endif
${LOD_CLIP}
void main() { outGloss = vec4(0.);
#ifdef INSTANCED
  lodClip(vInst.w, 0.);
#endif
#ifdef FOLIAGE
  float cut = texelFetch(uMatTex, ivec2(5, vMat), 0).a, a = texture(uAtlasAlb, vUv).a; if (cut > 0. && (a - cut) / max(fwidth(a), 1e-4) + .5 < blueNoise(gl_FragCoord.xy, 2)) discard; // sharpened + dithered edge: keeps coverage at a distance
#endif
#ifdef CUTOUT
  float cut = texelFetch(uMatTex, ivec2(5, vMat), 0).a; vec2 lt = texelFetch(uMatTex, ivec2(3, vMat), 0).xy;
  if ((int(uObj.w) & ${HAS.holes}) != 0 && cut > 0. && lt.x > -.5) { // mesh cloth: what is darker than the threshold in its colour map is open. Crisp holes close by; where a mesh gets smaller than the pixels, every pixel is open for the share of the holes (phones, without a filter over time: shut, there the map holds the mean of yarn and hole)
    vec2 uv = vUv * lt.y, dx = dFdx(uv), dy = dFdy(uv); arrived(lt.x, dx, dy); float a = min(textureGrad(uAlbedoArr, vec3(uv, lt.x), dx, dy).r / (2. * cut), 1.), c = clamp((a - .5) / max(fwidth(a), 1e-4) + .5, 0., 1.);
    if (mix(QUALITY >= 1 ? .68 : 1., c, meshOpen(dx, dy)) < blueNoise(gl_FragCoord.xy, 2)) discard; }
#endif
  vec3 n = normalize(vN); if (!gl_FrontFacing) n = -n;
#if !defined(FOLIAGE) && QUALITY >= 1
  n = inWall(n);
#endif
  n = vec3(octEncode(normalize(mat3(viewMatrix) * n)), texelFetch(uMatTex, ivec2(0, vMat), 0).a);
#if defined(WIND) && QUALITY < 1
  if (vSway > .003) { float q = sqrt(min(gl_FragCoord.w, 1.)) * 255.; n = vec3(floor(q) / 255., fract(q), 1.); } // nobody reads the normals of leaves here; how near they are instead (root of 1 / distance), because things that are drawn after the prepass may stand in front of them (rowOf in taa.js)
#endif
  outColor = vec4(n,
#ifdef WIND
    vSway > .003 ? 1. :
#endif
    float(vIds.w >> 10) / 255.); // things that move: their row in the table of instances + 1, the temporal filter follows them (taa.js); 1 = moves, nobody knows how
#if !defined(FOLIAGE) && QUALITY >= 1
  outGloss = mirrorLayer();
#endif
}`;

export const uberShadow = /* glsl */`
#ifdef FOLIAGE
${COMMON}
flat in int vMat; in vec2 vUv; uniform sampler2D uAtlasAlb;
void main() { float cut = texelFetch(uMatTex, ivec2(5, vMat), 0).a; if (texture(uAtlasAlb, vUv).a < cut) discard; }
#else
void main() {}
#endif
`;

/** used until glass.js exists: see-through copy of the scene + sky reflection */
export const glassFallback = ({ SKY }) => /* glsl */`${COMMON}${SKY}
layout(location=0) out vec4 outColor;
flat in int vMat; in vec3 vW; in vec3 vN; in vec2 vUv; in vec4 vCol;
void main() {
  vec3 N = normalize(vN), V = normalize(uCamPos - vW); if (dot(N, V) < 0.) N = -N; vec4 a = texelFetch(uMatTex, ivec2(0, vMat), 0); float c = clamp(dot(N, V), 0., 1.), F = min(1., .08 + .92 * pow5(1. - c)), body = 1. - .55 * exp(-1.2 * (1. - c));
  vec3 T = mix(vec3(1.), a.rgb, .55) * .82, bg = textureLod(uSceneTex, gl_FragCoord.xy / uResolution, 0.).rgb; outColor = vec4(applyAerial(bg * T * (1. - F) + envRadiance(reflect(-V, N), .02) * F, vW), 1.);
}`;
