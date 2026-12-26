// COMMON: declarations of every shared uniform in `G` (globals.js) + the helper functions all shaders use.
// Paste `${COMMON}` first in a fragment (or vertex) shader and never re-declare a `G` uniform by hand; unused ones cost nothing.
import * as THREE from 'three';
import { G } from '../globals.js';

// --- uniforms the pipeline adds to G (values are filled in by pipeline.js)
G.uBlueNoise ??= { value: null };                     // 64x64 R8 void-and-cluster tile
G.uZ ??= { value: new THREE.Vector4(1, 0, 0, 1) };    // depth buffer d -> ndc.z = d*x + y ; 1/viewDistance = d*z + w
G.uClipFar ??= { value: 1 };                          // ndc z of the far plane: 0 with reversed-z, 1 without
G.uPixelAngle ??= { value: .001 };                    // size in metres of one internal pixel at 1 m distance
G.uSceneTex ??= { value: null };                      // opaque scene copy, linear HDR with blurred mips, a = view-axis distance in metres (glass pass only)
G.uSceneMips ??= { value: 6 };                        // last useful mip of uSceneTex
G.uSceneDepth ??= { value: null };                    // raw depth of the opaque scene (use linearDepth()); not while drawing into the hdr target, it is attached there
G.uSceneNormal ??= { value: null };                   // prepass target: rg = octahedral view normal, b = roughness, a = flags
G.uSceneGloss ??= { value: null };                    // second prepass target: the layer that mirrors (glsl/rtfx_layers.glsl.js), null when nothing traces reflections
G.uRtfx ??= { value: null };                          // ray-traced light of this frame (rtfx.js): layer 0 mirror image, a = metres to what is mirrored (0 = none); layer 1 irradiance on the plain surface (kilolux / pi of the maps), a = trust; layer 2 r contact shadow of the sun, gb slope of the irradiance along glBasis(normal)
G.uRtfxOn ??= { value: new THREE.Vector4(0, 0, 0, -1) }; // x mirror images, y gather, z contact shadows: 0 = off; w level whose interior is traced (-1 none)
G.uShadowAux ??= { value: null };                     // low-res blocker depths of every cascade (shadows.js)
G.uShadowPar ??= { value: new THREE.Vector4(.00465, 1, 0, 0) }; // x tan(sun radius), y strength, z taps, w 0 = plain filter, else contact hardening with this many texels as smallest radius at grazing sun
G.uShadowBox ??= { value: Array.from({ length: 4 }, () => new THREE.Vector4(1, 1, 1, 1)) }; // x half extent (m), y depth range (m), z valid 0|1, w -

export const G_DECL = /* glsl */`
#ifndef G_DECL_GLSL
#define G_DECL_GLSL
uniform float uTime, uDt, uExposure; uniform int uFrame;
uniform vec2 uResolution, uJitter;
uniform vec3 uCamPos; uniform mat4 uViewProj, uInvViewProj, uPrevViewProj;
uniform vec4 uZ; uniform float uClipFar, uPixelAngle;
uniform vec3 uSunDir, uSunE, uSkySH[9], uSkyLow[4], uSkyZen; uniform float uSunKeys[7];
uniform samplerCube uEnv; uniform float uEnvMips;
uniform highp sampler3D uAerialTex; uniform float uAerialRange;
uniform highp sampler2DArrayShadow uShadowTex; uniform highp sampler2DArray uShadowAux;
uniform mat4 uShadowMat[4]; uniform vec4 uShadowTexel, uShadowBox[4], uShadowPar; uniform int uShadowCount;
uniform sampler2D uAOTex, uBlueNoise, uSceneTex, uSceneNormal; uniform highp sampler2D uSceneDepth; uniform float uSceneMips;
uniform highp sampler2D uSceneGloss; uniform highp sampler2DArray uRtfx; uniform vec4 uRtfxOn;
uniform vec4 uLampA, uLampB;
uniform highp sampler2D uOfficeTex; uniform int uOfficeCount;
uniform highp sampler2D uMatTex, uPaletteTex; uniform highp sampler2DArray uAlbedoArr, uNormalArr, uArhArr;
uniform float uWet;
#endif
`;

export const COMMON = G_DECL + /* glsl */`
#ifndef COMMON_GLSL
#define COMMON_GLSL
#define PI 3.14159265359
#define TAU 6.28318530718
#define INV_PI 0.31830988618
float saturate(float x) { return clamp(x, 0., 1.); }
vec2 saturate(vec2 x) { return clamp(x, 0., 1.); }
vec3 saturate(vec3 x) { return clamp(x, 0., 1.); }
vec4 saturate(vec4 x) { return clamp(x, 0., 1.); }
float sq(float x) { return x * x; }
float pow5(float x) { float x2 = x * x; return x2 * x2 * x; }
float max3(vec3 v) { return max(v.x, max(v.y, v.z)); }
float min3(vec3 v) { return min(v.x, min(v.y, v.z)); }
float luma(vec3 c) { return dot(c, vec3(.2126, .7152, .0722)); }
vec3 srgbToLinear(vec3 c) { return mix(c / 12.92, pow((c + .055) / 1.055, vec3(2.4)), step(vec3(.04045), c)); }
vec3 linearToSrgb(vec3 c) { return mix(c * 12.92, 1.055 * pow(max(c, vec3(0.)), vec3(1. / 2.4)) - .055, step(vec3(.0031308), c)); }

// ---------------------------------------------------------------- hashing / noise
uvec2 pcg2(uvec2 v) { v = v * 1664525u + 1013904223u; v.x += v.y * 1664525u; v.y += v.x * 1664525u; v ^= v >> 16u; v.x += v.y * 1664525u; v.y += v.x * 1664525u; return v ^ (v >> 16u); }
uvec3 pcg3(uvec3 v) { v = v * 1664525u + 1013904223u; v.x += v.y * v.z; v.y += v.z * v.x; v.z += v.x * v.y; v ^= v >> 16u; v.x += v.y * v.z; v.y += v.z * v.x; v.z += v.x * v.y; return v; }
float hash11(float p) { return float(pcg2(uvec2(floatBitsToUint(p), 7u)).x) * 2.3283064365e-10; }
float hash12(vec2 p) { return float(pcg2(floatBitsToUint(p)).x) * 2.3283064365e-10; }
vec2 hash22(vec2 p) { return vec2(pcg2(floatBitsToUint(p))) * 2.3283064365e-10; }
float hash13(vec3 p) { return float(pcg3(floatBitsToUint(p)).x) * 2.3283064365e-10; }
vec3 hash33(vec3 p) { return vec3(pcg3(floatBitsToUint(p))) * 2.3283064365e-10; }
// blue noise in [0,1): well distributed over neighbouring pixels AND over consecutive frames (golden ratio), i.e. made for TAA. ch = independent channel 0..7
float blueNoise(vec2 fragCoord, int ch) { ivec2 p = (ivec2(fragCoord) + ivec2(ch * 23, ch * 41)) & 63; return fract(texelFetch(uBlueNoise, p, 0).r + float(uFrame & 1023) * .61803398875 + float(ch) * .3819); }
vec2 blueNoise2(vec2 fragCoord) { ivec2 p = ivec2(fragCoord); return fract(vec2(texelFetch(uBlueNoise, p & 63, 0).r, texelFetch(uBlueNoise, (p + ivec2(23, 41)) & 63, 0).r) + float(uFrame & 1023) * vec2(.75487766625, .56984029099)); }
// point i of n on a Vogel (sunflower) disc of radius 1; phi = per-pixel rotation in radians
vec2 vogelDisc(int i, int n, float phi) { float r = sqrt((float(i) + .5) / float(n)), a = float(i) * 2.39996322973 + phi; return r * vec2(cos(a), sin(a)); }

// ---------------------------------------------------------------- normals
vec2 octEncode(vec3 n) { n /= abs(n.x) + abs(n.y) + abs(n.z); vec2 e = n.z >= 0. ? n.xy : (1. - abs(n.yx)) * vec2(n.x >= 0. ? 1. : -1., n.y >= 0. ? 1. : -1.); return e * .5 + .5; } // unit vector -> [0,1]^2
vec3 octDecode(vec2 e) { e = e * 2. - 1.; vec3 n = vec3(e, 1. - abs(e.x) - abs(e.y)); float t = max(-n.z, 0.); n.xy += vec2(n.x >= 0. ? -t : t, n.y >= 0. ? -t : t); return normalize(n); }
mat3 basisFromNormal(vec3 n) { float s = n.z >= 0. ? 1. : -1., a = -1. / (s + n.z), b = n.x * n.y * a; return mat3(vec3(1. + s * n.x * n.x * a, s * b, -s * n.x), vec3(b, s + n.y * n.y * a, -n.y), n); }

// ---------------------------------------------------------------- depth
float linearDepth(float d) { return 1. / (d * uZ.z + uZ.w); }                    // depth-buffer value -> distance along the view axis in metres
float ndcDepth(float d) { return d * uZ.x + uZ.y; }
vec3 worldFromDepth(vec2 uv, float d) { vec4 p = uInvViewProj * vec4(uv * 2. - 1., ndcDepth(d), 1.); return p.xyz / p.w; } // uv = gl_FragCoord.xy / uResolution
bool isSkyDepth(float d) { return uClipFar < .5 ? d <= 0. : d >= 1.; }

// ---------------------------------------------------------------- output
vec3 dither8(vec3 c, vec2 fragCoord) { float a = texelFetch(uBlueNoise, ivec2(fragCoord) & 63, 0).r, b = texelFetch(uBlueNoise, (ivec2(fragCoord) + ivec2(29, 37)) & 63, 0).r; return c + (a + b - 1.) / 255.; } // triangular +-1 LSB
#endif
`;

/** Common vertex-shader part. Prepass, main and shadow shaders must compute gl_Position with exactly this function so depths match bit for bit. */
export const VERTEX = /* glsl */`
#ifndef VERTEX_GLSL
#define VERTEX_GLSL
invariant gl_Position;
vec4 clipPosition(vec3 worldPos) { return projectionMatrix * (viewMatrix * vec4(worldPos, 1.)); }
#endif
`;
