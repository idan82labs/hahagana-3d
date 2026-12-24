// Ray tracing in the fragment shader. Interface (final), details in render/README.md "Ray tracing":
//   import { RT, rtUniforms } from '../rt/trace.glsl.js'   fragment shader = COMMON + RT + yours; uniforms: { ...G, ...rtUniforms, ... }
//   bool rtTrace(vec3 ro, vec3 rd, float tmax, out RtHit h)     nearest surface
//   bool rtOccluded(vec3 ro, vec3 rd, float tmax)               anything opaque in between
//   vec3 rtShade(RtHit h, vec3 ro, vec3 rd)                     radiance (kilonits) arriving at ro from the hit, air in between included
//   vec3 rtReflect(vec3 ro, vec3 rd, out float dist)            trace + shade; sky / environment on a miss, then dist = RT_FAR
import * as THREE from 'three';
import { G } from '../render/globals.js';
import { SKY, SKY_HD } from '../render/sky.js';
import { SHADOWS } from '../render/shadows.js';

const uintTex = () => { const t = new THREE.DataTexture(new Uint32Array(4), 1, 1, THREE.RGBAIntegerFormat, THREE.UnsignedIntType); t.internalFormat = 'RGBA32UI'; t.needsUpdate = true; return t; };
const halfTex = () => { const t = new THREE.DataTexture(new Uint16Array(4), 1, 1, THREE.RGBAFormat, THREE.HalfFloatType); t.needsUpdate = true; return t; };
/** shared by reference, written by rt/index.js; safe to use before (or without) any scene */
export const rtUniforms = {
  uRtTex: { value: uintTex() },                       // nodes, triangles, instances of both levels
  uRtGround: { value: halfTex() },                    // the ground seen from above: rgb = radiance, a = height
  uRtPar: { value: new THREE.Vector4(0, 0, 0, 0) },   // x node budget per ray (0 = no scene: always the environment)
};
for (const k of ['uSkySun', 'uSkyLut', 'uSkyPano', 'uSkyPar', 'uNightZen', 'uNightHor', 'uGroundGlow']) rtUniforms[k] = G[k]; // SKY_HD

export const RT = /* glsl */`${SKY}${SKY_HD}${SHADOWS}
#ifndef RT_GLSL
#define RT_GLSL
#define RT_FAR 1e5
uniform highp usampler2D uRtTex; uniform highp sampler2D uRtGround; uniform vec4 uRtPar;
struct RtHit { float t; vec3 n; vec3 tint; float ao; vec2 uv; int mat; int office; int prim; int inst; }; // n faces the ray origin; tint.rgb and ao as in the vertex colours
bool rtTrace(vec3 ro, vec3 rd, float tmax, out RtHit h) { h = RtHit(tmax, -rd, vec3(1.), 1., vec2(0.), 0, 0, -1, -1); return false; }
bool rtOccluded(vec3 ro, vec3 rd, float tmax) { return false; }
vec3 rtShade(RtHit h, vec3 ro, vec3 rd) { return skyRadianceHD(rd); }
vec3 rtReflect(vec3 ro, vec3 rd, out float dist) { RtHit h; if (rtTrace(ro, rd, RT_FAR, h)) { dist = h.t; return rtShade(h, ro, rd); } dist = RT_FAR; return skyRadianceHD(rd); }
#endif
`;
