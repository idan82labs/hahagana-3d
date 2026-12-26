// BRDF: GGX (isotropic + anisotropic), height-correlated Smith, Schlick, multi-scatter energy compensation, clear coat, cloth sheen,
// rough diffuse, split-sum environment, specular occlusion and geometric specular anti-aliasing.
//   import { BRDF } from './glsl/brdf.glsl.js'   include AFTER COMMON (uses uEnv, uEnvMips).
// `rough` = perceptual roughness everywhere, alpha = rough². All terms are checked by render/test/furnace (white furnace, reference integration).
export const BRDF = /* glsl */`
#ifndef BRDF_GLSL
#define BRDF_GLSL
#define BRDF_PI 3.14159265359
#define MIN_ROUGH .045
float brdfPow5(float x) { float y = x * x; return y * y * x; }
float brdfF90(vec3 F0) { return clamp(50. * max(F0.r, max(F0.g, F0.b)), 0., 1.); }
vec3 fresnelSchlick(vec3 F0, float VoH) { return F0 + (brdfF90(F0) - F0) * brdfPow5(clamp(1. - VoH, 0., 1.)); }
float dGGX(float NoH, float a) { float a2 = a * a, d = (NoH * a2 - NoH) * NoH + 1.; return a2 / (BRDF_PI * d * d); }
// visibility = G / (4 NoL NoV)
float vSmith(float NoV, float NoL, float a) { float a2 = a * a; return .5 / max(NoL * sqrt(NoV * NoV * (1. - a2) + a2) + NoV * sqrt(NoL * NoL * (1. - a2) + a2), 1e-5); }
float dGGXaniso(float NoH, float ToH, float BoH, float at, float ab) { float a2 = at * ab; vec3 v = vec3(ab * ToH, at * BoH, a2 * NoH); float w = a2 / dot(v, v); return a2 * w * w / BRDF_PI; }
float vSmithAniso(float ToV, float BoV, float ToL, float BoL, float NoV, float NoL, float at, float ab) { return .5 / max(NoL * length(vec3(at * ToV, ab * BoV, NoV)) + NoV * length(vec3(at * ToL, ab * BoL, NoL)), 1e-5); }

// Split-sum terms of height-correlated GGX: specular albedo = F0 * x + F90 * y. Rational fit to a numeric table (test/reference: rms .004).
vec2 envBRDF(float NoV, float rough) {
  float x = NoV, a = rough * rough, x2 = x * x, a2 = a * a, r3 = a * rough;
  float n = .945802 - 2.08773 * x - 90.3627 * a - 862.474 * x * a + 434.113 * x2 + 510.708 * r3 - 825.795 * x2 * a + 2406.25 * x * r3 - 295.084 * a2 - 1407.26 * x * a2 + 338.887 * x2 * a2;
  float d = 1. - 3.16406 * x - 92.6581 * a - 748.26 * x * a + 434.384 * x2 + 517.537 * r3 - 886.682 * x2 * a + 2154.95 * x * r3 - 295.398 * a2 - 873.289 * x * a2 + 485.231 * x2 * a2;
  float m = .931705 - 2.17168 * x + 4.78968 * a - 10.8761 * x * a + 1.24158 * x2 - 2.20575 * a2 + 6.2837 * x2 * a + 4.7335 * x * a2 - 2.68501 * x2 * a2;
  float e = 1. + .254455 * x + 19.0502 * a - 68.733 * x * a + 15.386 * x2 + 72.2423 * a2 + 83.4224 * x2 * a + 407.699 * x * a2 - 489.953 * x2 * a2;
  float E = clamp(n / d, .02, 1.), B = clamp(m / e, 0., 1.); return vec2(max(E - B, 0.), B);
}
/** energy lost by single scattering, handed back tinted by F0 (Turquin 2019) */
vec3 msCompensation(vec3 F0, vec2 ab) { return 1. + F0 * (1. / max(ab.x + ab.y, .05) - 1.); }
/** directional albedo of the specular lobe incl. compensation; the diffuse part gets 1 - this */
vec3 specAlbedo(vec3 F0, vec2 ab) { return (F0 * ab.x + brdfF90(F0) * ab.y) * msCompensation(F0, ab); }

// ---- environment
float envLod(float rough) { return uEnvMips * rough * (1.7 - .7 * rough); }
/** centre of the GGX lobe around the mirror direction R, one degree off the integral on average (the usual formula, fed with rough instead of its square, was 4) */
vec3 dominantDir(vec3 N, vec3 R, float rough) { float g = 1. - max(dot(N, R), 0.), r2 = rough * rough, h = 1. - r2 * rough; return normalize(mix(N, R, h * sqrt(h) * (1. - 3. * r2 * (1. - rough) * g * g))); }
vec3 envSpecular(vec3 N, vec3 V, float rough, vec3 F0) {
  float NoV = clamp(abs(dot(N, V)), 1e-3, 1.); vec2 ab = envBRDF(NoV, rough);
  return textureLod(uEnv, dominantDir(N, reflect(-V, N), rough), envLod(rough)).rgb * specAlbedo(F0, ab);
}
/** Lagarde: how much of the reflection lobe an ambient occlusion value removes */
float specOcclusion(float NoV, float ao, float rough) { return clamp(pow(NoV + ao, exp2(-16. * rough - 1.)) - 1. + ao, 0., 1.); }
/** reflections must not come from below the geometric surface */
float horizonOcclusion(vec3 R, vec3 Ng) { float h = clamp(1. + dot(R, Ng), 0., 1.); return h * h; }
/** coloured inter-reflection inside occluded areas (Jimenez 2016) */
vec3 multiBounceAO(float ao, vec3 albedo) { vec3 a = 2.0404 * albedo - .3324, b = -4.7951 * albedo + .6417, c = 2.7552 * albedo + .6903; return max(vec3(ao), ((ao * a + b) * ao + c) * ao); }
/** Tokuyoshi & Kaplanyan 2021: widen the lobe by the screen-space variance of the shading normal */
float specularAA(vec3 N, float rough) { vec3 dx = dFdx(N), dy = dFdy(N); float k = min(.5 * (dot(dx, dx) + dot(dy, dy)), .18), a = rough * rough; return sqrt(sqrt(clamp(a * a + k, 0., 1.))); }

// ---- cloth
float dCharlie(float NoH, float a) { float ia = 1. / max(a, .05), s = sqrt(max(1. - NoH * NoH, 1e-4)); return (2. + ia) * pow(s, ia) / (2. * BRDF_PI); }
float vNeubelt(float NoV, float NoL) { return 1. / max(4. * (NoL + NoV - NoL * NoV), 1e-3); }
/** directional albedo of D_Charlie(rough²) · V_Neubelt · cos (own fit to a numerical integration, rms .007, rough .3 … 1): lights the sheen from the environment and darkens the base */
float sheenAlbedo(float NoV, float rough) { float r = clamp(rough, .3, 1.), x = NoV; return min(exp(1.2228 + r * (1.5013 * r - 3.0897) + (r * (10.4351 - 6.8372 * r) - 3.8988) * x + (.9235 * r - 1.8685) * sqrt(x) + (2.3948 * r - 2.7634) * x * x), 1.); }
/** Fujii's qualitative Oren-Nayar / pi, energy balanced: flatter, chalkier diffuse for plaster, concrete, carpet */
float diffuseRough(float NoV, float NoL, float LoV, float s) { float k = LoV - NoL * NoV, t = k > 0. ? max(NoL, NoV) : 1., A = 1. / (1. + .287793 * s); return A * (1. + s * k / max(t, 1e-3)) / BRDF_PI + (1. - A * (1. + .072488 * s)) / BRDF_PI; }
#endif
`;
