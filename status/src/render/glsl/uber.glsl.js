// Assembly of the uber shader family (one vertex text, three fragment texts). Variants are chosen by #defines in materials.js.
//   INSTANCED MULTI_DRAW WIND FOLIAGE INTERIOR LIGHTMAP VOLUME QUALITY 0..3
import { COMMON, VERTEX } from './common.glsl.js';
import { BRDF } from './brdf.glsl.js';
import { UBER_VERTEX } from './uber_vertex.glsl.js';
import { UBER_SURFACE } from './uber_surface.glsl.js';
import { UBER_LIGHT } from './uber_light.glsl.js';
import { GLASS_CAUSTICS } from './glass_caustics.glsl.js';

export const uberVertex = `${COMMON}${VERTEX}${UBER_VERTEX}`;

const LOD_CLIP = /* glsl */`
void lodClip(float f) { if (f >= 1.) return; float n = blueNoise(gl_FragCoord.xy, 5); if (f >= 0. ? n >= f : n < 1. + f) discard; } // f < 0: complementary mask of the neighbouring LOD
`;

export const uberMain = ({ SKY, SHADOWS }) => /* glsl */`${COMMON}${SKY}${SHADOWS}${BRDF}
layout(location=0) out vec4 outColor;
${UBER_SURFACE}${GLASS_CAUSTICS}${UBER_LIGHT}
uniform vec4 uMark;                // rgb colour of highlighted offices, a pulse 0..1
void main() {
  vec3 V = uCamPos - vW; float dist = length(V); V /= max(dist, 1e-4); Surf s = surface(V, dist);
#ifdef DEBUG_VIEW
  vec3 dbg = DEBUG_VIEW == 1 ? s.alb : DEBUG_VIEW == 2 ? s.N * .5 + .5 : DEBUG_VIEW == 3 ? vec3(s.rough) : DEBUG_VIEW == 4 ? vec3(s.ao) : vec3(s.height); outColor = vec4(dbg / max(uExposure, 1e-9) , 1.); return;
#endif
  vec3 c = shade(s, V, dist);
  if ((vIds.y & 5) != 0) { // selected / highlighted office: warm tint, stronger on the floor and near the walls' feet
    float k = (vIds.y & 4) != 0 ? .7 : .4, f = clamp(s.Ng.y, 0., 1.) * .6 + .4 * exp(-max(vLoc.y, 0.) * 3.) + .12; c = mix(c, c * (uMark.rgb * 1.6 + .2) + uMark.rgb * (.16 / max(uExposure, 1e-9)), k * f * (.55 + .45 * uMark.a)); }
  outColor = vec4(min(applyAerial(c, vW), vec3(6e4)), 1.);
}`;

/** view normal (octahedral), roughness, motion flag; alpha test + LOD dither happen here, the main pass runs with depthFunc EQUAL */
export const uberDepth = /* glsl */`${COMMON}
layout(location=0) out vec4 outColor;
flat in int vMat; flat in vec4 vInst; in vec3 vN; in vec2 vUv;
#ifdef FOLIAGE
uniform sampler2D uAtlasAlb;
#endif
${LOD_CLIP}
void main() {
#ifdef INSTANCED
  lodClip(vInst.w);
#endif
#ifdef FOLIAGE
  float cut = texelFetch(uMatTex, ivec2(5, vMat), 0).a, a = texture(uAtlasAlb, vUv).a; if (cut > 0. && (a - cut) / max(fwidth(a), 1e-4) + .5 < blueNoise(gl_FragCoord.xy, 2)) discard; // sharpened + dithered edge: keeps coverage at a distance
#endif
#ifdef CUTOUT
  float cut = texelFetch(uMatTex, ivec2(5, vMat), 0).a; vec2 lt = texelFetch(uMatTex, ivec2(3, vMat), 0).xy;
  if (cut > 0. && lt.x > -.5) { // mesh fabric: crisp holes close by, coverage as dither once the holes are smaller than two pixels
    vec2 uv = vUv * lt.y, dx = dFdx(uv), dy = dFdy(uv); float a = textureGrad(uAlbedoArr, vec3(uv, lt.x), dx, dy).a, lod = .5 * log2(max(dot(dx, dx), dot(dy, dy)) * sq(float(textureSize(uAlbedoArr, 0).x)));
    if (mix((a - cut) / max(fwidth(a), 1e-4) + .5, a, clamp(lod - 2., 0., 1.)) < blueNoise(gl_FragCoord.xy, 2)) discard; }
#endif
  vec3 n = normalize(vN); if (!gl_FrontFacing) n = -n; outColor = vec4(octEncode(normalize(mat3(viewMatrix) * n)), texelFetch(uMatTex, ivec2(0, vMat), 0).a,
#ifdef WIND
    1.);
#else
    0.);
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
