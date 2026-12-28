// Ray tracing in a fragment shader through the hierarchy that the Rust engine builds (engine/crates/rt-wasm). Usage: src/render/README.md "Ray tracing".
//   bool rtTrace(vec3 ro, vec3 rd, float tmax, out RtHit h)   nearest hit; rd has length 1
//   bool rtOccluded(vec3 ro, vec3 rd, float tmax)             is anything but glass and lamps in the way?
//   bool rtOccludedRoom(vec3 ro, vec3 rd, float tmax)         the same, asking only the floor the camera is on (walls, partitions, furniture): cheap shadow rays for lamps
//   vec3 rtShade(RtHit h, vec3 ro, vec3 rd)                   radiance (kilonits) that arrives from the hit, haze on the way included
//   vec3 rtReflect(vec3 ro, vec3 rd, out float dist)          both together, sky / environment on a miss (dist = RT_FAR)
//   vec3 rtStart(vec3 p, vec3 n)                              where a ray leaves the drawn surface p; global rtNear: hits closer than that do not count
//   int rtLightNear(vec3 q, int k)                            the 16 lights that matter most around q (k = 0 .. 15), -1 = no more; int rtLightFar(r, out pdf): one of all the others, by power
//   void rtLight(int i, out RtLight l)                        its place, shape, axis, radiance now. rtLightGuess(l, q, n): illuminance without shadow; rtLightPoint(l, xi): where to aim the shadow ray
//   int rtLampNear(vec3 q, int k)                             the first 8 of them (k = 0 .. 7) as numbers for rtLampLight(i, q, n, out l, out d); -1 = none
//   vec3 rtLampRest(vec3 q, vec3 n)                           what all lamps but these 8 give together. Also rtLampCount(), rtLampAt(); global rtNoLamps: see rtShade
// #define before the chunk: RT_NO_VOLUME = never the baked light volume, RT_NO_CEILING = never the lamp map of the ceilings, which only counts where nothing is baked (one sampler less each), RT_CAP = other limit for the length of a walk
//   RT_TEXTURES = colour textures at the hits (samples uAlbedoArr), RT_LIGHTMAP = baked lightmaps of the floor the camera is on (samples uRtLm): for sharp reflections in floors and tables
// Everything a ray visits is one cell = 2 texels of uRtTex; the bit layout is described in cells.rs, the traversal is the same as in trace.rs.
import * as THREE from 'three';
import { BALCONY } from '../render/glsl/balcony.glsl.js';
import { G } from '../render/globals.js';
import { SKY, SKY_HD } from '../render/sky.js';
import { BRDF } from '../render/glsl/brdf.glsl.js';
import { GLASS_FAR, TYPES } from '../render/glsl/glass_optics.glsl.js';

const one = (data, format, type, internal) => { const t = new THREE.DataTexture(data, 1, 1, format, type); if (internal) t.internalFormat = internal; t.needsUpdate = true; return t; };
const layer = () => { const t = new THREE.DataArrayTexture(new Uint8Array(4), 1, 1, 1); t.needsUpdate = true; return t; };

export const rtUniforms = {
  uRtTex: { value: one(new Uint32Array(4), THREE.RGBAIntegerFormat, THREE.UnsignedIntType, 'RGBA32UI') },
  uRtGround: { value: layer() },                          // ground from above, lit (ground.js): layer 0 the whole square, layer 1 the finer one around the building
  uRtHeight: { value: one(new Uint16Array(1), THREE.RedFormat, THREE.HalfFloatType) },  // its height (m)
  uRtPar: { value: new THREE.Vector4(0, 0, 0, 0) },       // x cells a ray may read (0 = no scene: always the environment), y first row of the second half, z w where to start: static hierarchy, top level
  uRtGrid: { value: new THREE.Vector4(0, 0, 0, 1) },      // grid of the static hierarchy: origin, units per metre
  uRtGroundXf: { value: new THREE.Vector4(1, 1, 0, 0) }, uRtGroundNear: { value: new THREE.Vector4(0, 0, 9, 9) }, // uv = p.xz * xy + zw of the two; the heights go with the first
  uRtGroundPar: { value: new THREE.Vector4(0, 0, 1, 0) }, // x lowest, y highest point (m), z texel (m), w 1 = present
  uRtRoom: { value: new THREE.Vector4(0, 0, 0, -1) },     // inside of the floor the camera is on: x where to start, y first cell of the lamp table, z number of lamps, w level
  uRtLevel: { value: Array.from({ length: 12 }, () => new THREE.Vector4(0, 0, -1, 0)) }, // per level: x height of the floor (m), y 1 = ceiling taken off, z place in uRtVol | -1, w 1 = ceiling map present
  uRtGlassT: { value: new THREE.Vector3(.42, .47, .48) }, // what the glazing lets through
  uRtFix: { value: new THREE.Vector2(1 / 512, 8) }, // plan positions of the windows in the table: number * x - y (tables.js)
  uRtSquares: { value: new THREE.Vector4(36, 20, 720, 6) }, // squares of 2 m that know their lights, from the origin of the plan: along x, along y, all of them · storey whose baked light the others borrow (flags.js)
  uRtVol: { value: (() => { const t = new THREE.Data3DTexture(new Uint16Array(4), 1, 1, 1); t.type = THREE.HalfFloatType; t.needsUpdate = true; return t; })() }, uRtVolXf: { value: new THREE.Vector4(1, 1, 0, 0) }, uRtVolH: { value: new THREE.Vector4(0, 0, 0, 0) }, uRtVolZ: { value: Array.from({ length: 12 }, () => new THREE.Vector2()) }, // baked light (volume.js)
  uRtLm: { value: layer() }, uRtLmPar: { value: new THREE.Vector4(0, 0, -1, 0) }, uRtLmScale: { value: Array.from({ length: 8 }, () => new THREE.Vector4(1, 1, 1, 1)) }, uRtLmTint: { value: Array.from({ length: 4 }, () => new THREE.Vector3(1, 1, 1)) }, // lightmaps of one floor: x 1 = there, y first layer, z level
  // lamp maps of the material system (mat_light.js); index.js keeps the values up to date
  uOutTex: { value: one(new Uint8Array([0, 0, 0, 255]), THREE.RGBAFormat, THREE.UnsignedByteType) }, uOutXf: { value: new THREE.Vector4(0, 0, .5, .5) }, uOutCol: { value: [new THREE.Vector3(), new THREE.Vector3(), new THREE.Vector3()] },
  uCeil: { value: layer() }, uCeilXf: { value: new THREE.Vector4(0, 0, .5, .5) }, uCeilTexel: { value: 1 },
};
for (const k of ['uSkySun', 'uSkyLut', 'uSkyPano', 'uSkyPar', 'uNightZen', 'uNightHor', 'uGroundGlow']) rtUniforms[k] = G[k]; // for SKY_HD

const vec = a => `vec3(${a.map(v => v.toFixed(4)).join(', ')})`;
export const RT = /* glsl */`${SKY}${SKY_HD}${GLASS_FAR}${BRDF}
#ifndef RT_GLSL
#define RT_GLSL
#define RT_FAR 1e5
#define RT_NONE 0xffffffffu
#define RT_STACK 28
uniform highp usampler2D uRtTex; uniform highp sampler2DArray uRtGround; uniform highp sampler2D uRtHeight;
uniform vec4 uRtPar, uRtGrid, uRtGroundXf, uRtGroundNear, uRtGroundPar, uRtRoom, uRtLevel[12]; uniform vec3 uRtGlassT; uniform ivec4 uRtSquares; uniform vec2 uRtFix;
#ifndef RT_CAP
#define RT_CAP uRtPar.x
#endif
#ifndef RT_NO_VOLUME
uniform highp sampler3D uRtVol; uniform vec4 uRtVolXf, uRtVolH; uniform vec2 uRtVolZ[12];
#endif
#ifdef RT_LIGHTMAP
uniform highp sampler2DArray uRtLm; uniform vec4 uRtLmPar, uRtLmScale[8]; uniform vec3 uRtLmTint[4];
#endif
#ifndef INTERIOR
uniform highp sampler2DArray uCeil; uniform vec4 uCeilXf; uniform float uCeilTexel;
#endif
#ifndef U_OUT
uniform sampler2D uOutTex; uniform vec4 uOutXf; uniform vec3 uOutCol[3];
#endif
#ifdef RT_COUNT
ivec4 rtCount = ivec4(0); // nodes, pairs, instances, longest stack
#endif
float rtPane = RT_FAR; // where the last ray left the building through a pane, seen from inside
float rtNear = 0.;     // hits closer than that (m) do not count: for rays that start on leaves, cloth or coarse copies of what is drawn
float rtSpread = 0.;   // how much wider than a pixel the ray is (m per metre of its length): textures and the ground are read blurred, for rough surfaces that send several rays
bool rtNoLamps = false; // rtShade() leaves out what everything in the list of lights sends out itself: for shaders that add it with rtLightGuess or rtLampLight. What is too faint for the list stays
bool rtBack = false;   // the last hit of rtTrace() shows its back side
vec3 rtLift = vec3(0.); // from the last hit up to the round surface that its flat triangle stands for (m): there the sun is asked for, the flat one lies in the shade of what is drawn
vec3 rtSunPart = vec3(0.); // part of what rtShade() gave last: sunlight that falls on the hit directly and leaves it matt, without the highlight (0 for leaves and ground; before the haze on the way)
vec3 rtGlossF = vec3(0.), rtGlossL = vec3(0.); float rtGlossR = 1.; // the same for what a smooth hit mirrors (roughness below .3, or varnished): share of the mirror image, the light that rtShade() has assumed in it, roughness. Whoever follows the ray further adds rtGlossF * (found - rtGlossL)

/** mat = row of the material table, -1 = ground; office = aOffice word (bit 15 = inside the building); inst = cell of the instance record or -1; seed = 0..1, stable per quad, or -1: uv is the place in the lightmap of the floor */
struct RtHit { float t; vec3 n; vec3 tint; float ao; vec2 uv; int mat; int office; int prim; int inst; float seed; };
/** ray in the grid of one hierarchy: inv for the boxes; u, v across and w along (in t) the ray for the triangles */
struct RtLocal { vec3 o, inv, u, v, w; };

void rtRead(uint c, int row, out uvec4 a, out uvec4 b) { ivec2 p = ivec2(int(c & 1023u) * 2, int(c >> 10u & 1023u) + row); a = texelFetch(uRtTex, p, 0); b = texelFetch(uRtTex, p + ivec2(1, 0), 0); }
uint rtNibbles(uvec4 v) { v >>= 28u; return v.x | v.y << 4u | v.z << 8u | v.w << 12u; } // 16 bits that are spread over the top of 4 words
RtLocal rtLocal(vec3 o, vec3 d) {
  float l = length(d); vec3 n = d / l; float s = n.z < 0. ? -1. : 1., a = -1. / (s + n.z), b = n.x * n.y * a; vec3 e = mix(vec3(1e-7 * l), vec3(-1e-7 * l), vec3(lessThan(d, vec3(0.))));
  return RtLocal(o, 1. / mix(d, e, vec3(lessThan(abs(d), abs(e)))), vec3(1. + s * n.x * n.x * a, s * b, -s * n.x), vec3(b, s + n.y * n.y * a, -n.y), n / l);
}
// distance in 9 bits, rounded down: 16 octaves from 1/64 m to 1 km. In the top bits of a stack entry it makes sorting and culling plain integer work
uint rtCoarse(float t) { return min((floatBitsToUint(max(t, .015625)) - 0x3c800000u) >> 18u, 511u); }
uvec4 rtCoarse(vec4 t) { return min((floatBitsToUint(max(t, .015625)) - 0x3c800000u) >> 18u, 511u); }
/** leaves: a lattice that is bent, so that it has no straight edge, in cells as large as a leaf (m), far away larger ones, or every pixel would meet another one in every picture. s = way of the ray (m) */
vec3 rtLeafAt(vec3 q) { return q + .021 + .021 * sin(q.yzx * vec3(61., 53., 67.) + q.zxy * 37.); }
float rtLeafSize(float s) { return s < 20. ? .035 : s < 60. ? .07 : .14; }
/** holes in the coarse crowns, fixed to the plant. g = place in the grid, k = units per metre */
bool rtHole(vec3 g, float k, float s) { vec3 q = rtLeafAt(g / k); uint big = pcg3(uvec3(q / .42)).x >> 24u, leaf = pcg3(uvec3(q / rtLeafSize(s)) + 77u).x >> 24u; return leaf < 50u + (big >> 1u); }

/** nearest hit before best (any: the first one found, glass and lamps ignored) in the hierarchies that start at roots: pair cell * 2 + triangle, instance cell, weights of corners 2 and 3 */
bool rtWalk(vec3 ro, vec3 rd, vec2 roots, bool any, inout float best, out uint prim, out uint inst, out vec2 wt) {
  uint stack[RT_STACK], at = 0u, now = RT_NONE; int sp = 0, level = -1, cap = int(RT_CAP);
  prim = RT_NONE; inst = RT_NONE; wt = vec2(0.);
  if (roots.x > 0.) stack[sp++] = uint(roots.x);
  if (roots.y > 0.) stack[sp++] = uint(roots.y);
  vec3 o = (ro - uRtGrid.xyz) * uRtGrid.w, d = rd * uRtGrid.w; RtLocal r; bool pop = true, moved = true;
  for (int i = 0; i < cap; i++) {
    if (pop) { // next entry that is not behind the hit; below level the entries belong to the world again
      at = 0u;
      for (int k = 0; k <= RT_STACK; k++) {
        if (sp == level) { level = -1; now = RT_NONE; o = (ro - uRtGrid.xyz) * uRtGrid.w; d = rd * uRtGrid.w; moved = true; }
        if (sp == 0) break;
        uint e = stack[--sp]; if (e >> 23u <= rtCoarse(best)) { at = e; break; }
      }
      if (at == 0u) break;
    }
    if (moved) { r = rtLocal(o, d); moved = false; }
    uvec4 A, B; rtRead(at, 0, A, B); uint kind = at >> 20u & 7u; pop = true;
    if (kind == 7u) { // node: 4 boxes at once
      bvec3 back = lessThan(r.inv, vec3(0.)); const uvec4 S = uvec4(0u, 6u, 12u, 18u);
      vec3 org = vec3(uvec3(A.x, A.z, B.x) >> 24u | (uvec3(A.y, A.w, B.y) >> 24u) << 8u), k = vec3(uvec3(1u) << (uvec3(B.w >> 20u, B.w >> 24u, B.w >> 28u) & 15u)) * r.inv, b = (org - r.o) * r.inv;
      uvec3 n = uvec3(back.x ? A.y : A.x, back.y ? A.w : A.z, back.z ? B.y : B.x), f = uvec3(back.x ? A.x : A.y, back.y ? A.z : A.w, back.z ? B.x : B.y);
      vec4 tn = max(max(vec4(uvec4(n.x) >> S & 63u) * k.x + b.x, vec4(uvec4(n.y) >> S & 63u) * k.y + b.y), max(vec4(uvec4(n.z) >> S & 63u) * k.z + b.z, 0.));
      vec4 tf = min(min(vec4(uvec4(f.x) >> S & 63u) * k.x + b.x, vec4(uvec4(f.y) >> S & 63u) * k.y + b.y), min(vec4(uvec4(f.z) >> S & 63u) * k.z + b.z, best));
      uvec4 m = uvec4(B.z) >> uvec4(0u, 8u, 16u, 24u) & 255u;
      uvec4 e = rtCoarse(tn) << 23u | (m >> 5u) << 20u | (uvec4(B.w & 0xfffffu) + (m & 31u)) | uvec4(greaterThan(tn, tf)) * RT_NONE;
      e = uvec4(min(e.xz, e.yw), max(e.xz, e.yw)); e = uvec4(min(e.xz, e.yw), max(e.xz, e.yw)); e.yz = uvec2(min(e.y, e.z), max(e.y, e.z)); // sorted, misses last
      if (e.w != RT_NONE && sp < RT_STACK) stack[sp++] = e.w;
      if (e.z != RT_NONE && sp < RT_STACK) stack[sp++] = e.z;
      if (e.y != RT_NONE && sp < RT_STACK) stack[sp++] = e.y;
      if (e.x != RT_NONE) { at = e.x; pop = false; }
      #ifdef RT_COUNT
      rtCount.x++; rtCount.w = max(rtCount.w, sp);
      #endif
    } else if (kind == 6u) { // instance: go on in its own grid
      vec4 a = uintBitsToFloat(A); vec2 y = uintBitsToFloat(B.xy);
      o = vec3(a.x * ro.x + a.y * ro.z + a.z, y.x * ro.y + y.y, a.x * ro.z - a.y * ro.x + a.w); d = vec3(a.x * rd.x + a.y * rd.z, y.x * rd.y, a.x * rd.z - a.y * rd.x);
      now = at & 0xfffffu; level = sp; at = B.z; moved = true; pop = false;
      #ifdef RT_COUNT
      rtCount.z++;
      #endif
    } else { // two triangles a b c, a c e: signed areas seen along the ray
      vec4 X = vec4(A & 0xfffffu) * .0625 - r.o.x, Y = vec4(B & 0xfffffu) * .0625 - r.o.y, Z = vec4(A >> 20u | (B >> 8u & 0xff000u)) * .0625 - r.o.z;
      vec4 U = X * r.u.x + Y * r.u.y + Z * r.u.z, V = X * r.v.x + Y * r.v.y + Z * r.v.z, W = X * r.w.x + Y * r.w.y + Z * r.w.z;
      vec4 E = V * U.yzwx - U * V.yzwx; float ca = V.z * U.x - U.z * V.x; // ab bc ce ea
      vec3 p = vec3(E.y, ca, E.x), q = vec3(E.zw, -ca); vec2 det = vec2(p.x + p.y + p.z, q.x + q.y + q.z), sg = vec2(1.); uint fl = B.z >> 28u; // flags of cells.rs: 2 two-sided, 4 leaves, 8 glass; B.w 4 lamp
      if ((fl & 2u) != 0u) sg = vec2(det.x < 0. ? -1. : 1., det.y < 0. ? -1. : 1.);
      vec2 low = vec2(min3(p * sg.x), min3(q * sg.y)), t = vec2(dot(p, W.xyz), dot(q, W.xzw)) / det; det *= sg;
      bvec2 hit = bvec2(det.x > 0. && low.x >= -1e-6 * det.x && t.x > rtNear && t.x < best, det.y > 0. && low.y >= -1e-6 * det.y && t.y > rtNear && t.y < best);
      if (any && (B.w >> 30u & 1u) != 0u) hit = bvec2(false);
      if ((fl & 8u) != 0u) { // panes are seen from outside only; from inside the ray goes on and rtReflect() tints it
        if (any) hit = bvec2(false); else { if (det.x < 0. && t.x > 0. && max3(p) <= 0.) rtPane = min(rtPane, t.x); if (det.y < 0. && t.y > 0. && max3(q) <= 0.) rtPane = min(rtPane, t.y); } }
      if (hit.x || hit.y) {
        bool two = hit.y && !(hit.x && t.x <= t.y); float s = two ? t.y : t.x;
        if (!((fl & 4u) != 0u && rtHole(r.o + d * s, 1. / length(r.w), s))) {
          best = s; prim = (at & 0xfffffu) * 2u + (two ? 1u : 0u); inst = now; wt = two ? q.yz * sg.y / det.y : p.yz * sg.x / det.x;
          if (any) return true;
        }
      }
      if (kind > 1u) { at -= 0xfffffu; pop = false; } // the leaf goes on: one pair less, next cell
      #ifdef RT_COUNT
      rtCount.y++;
      #endif
    }
  }
  return prim != RT_NONE;
}

float rtGroundHeight(vec3 p) { return textureLod(uRtHeight, p.xz * uRtGroundXf.xy + uRtGroundXf.zw, 0.).r; }
/** radiance (kilonits) of the ground at q = p.xz, averaged over the footprint a, b of the pixel (m) */
vec3 rtGroundLit(vec2 q, vec2 a, vec2 b) {
  vec4 k = uRtGroundNear; vec2 u = q * k.xy + k.zw, e = abs(u - .5); float far = smoothstep(.45, .49, max(e.x, e.y)); vec3 L = vec3(0.);
  if (far < 1.) L = textureGrad(uRtGround, vec3(u, 1.), a * k.xy, b * k.xy).rgb; k = uRtGroundXf;
  return far > 0. ? mix(L, textureGrad(uRtGround, vec3(q * k.xy + k.zw, 0.), a * k.xy, b * k.xy).rgb, far) : L;
}
/** the ground as a height field: shortens t and returns true if the ray meets it first */
bool rtGroundHit(vec3 ro, vec3 rd, inout float t) {
  if (uRtGroundPar.w < .5) { // the picture is still being made: a plain at the level of the street, as far as the picture will reach. Without it a ray that goes down finds the horizon of the sky, at dusk an orange sea
    float s = (-.9 - ro.y) / min(rd.y, -1e-4); vec2 q = abs((ro.xz + rd.xz * s) * uRtGroundXf.xy + uRtGroundXf.zw - .5); if (rd.y > -1e-4 || ro.y < -.9 || s > t || max(q.x, q.y) > .5) return false; t = s; return true; }
  float lo = uRtGroundPar.x - .1, hi = uRtGroundPar.y + .1; vec2 y = (vec2(hi, lo) - ro.y) / (abs(rd.y) < 1e-5 ? -1e-5 : rd.y); float a = max(min(y.x, y.y), 0.), b = min(max(y.x, y.y), t);
  vec2 inv = 1. / (rd.xz + vec2(equal(rd.xz, vec2(0.))) * 1e-9), l = ((0. - uRtGroundXf.zw) / uRtGroundXf.xy - ro.xz) * inv, h = ((1. - uRtGroundXf.zw) / uRtGroundXf.xy - ro.xz) * inv, n = min(l, h), f = max(l, h);
  a = max(a, max(n.x, n.y)); b = min(b, min(f.x, f.y)); if (a >= b) return false;
  // even steps between the highest and the lowest point, then the crossing by two secant steps
  float dt = (b - a) / 7., s = a, over = ro.y + rd.y * s - rtGroundHeight(ro + rd * s), last = over; if (over < 0.) { if (a > 0.) { t = a; return true; } return false; }
  for (int i = 0; i < 7; i++) {
    s += dt; last = over; over = ro.y + rd.y * s - rtGroundHeight(ro + rd * s);
    if (over < 0.) { float s0 = s - dt, s1 = s; for (int k = 0; k < 2; k++) { s = mix(s0, s1, last / max(last - over, 1e-6)); float h = ro.y + rd.y * s - rtGroundHeight(ro + rd * s); if (h < 0.) { s1 = s; over = h; } else { s0 = s; last = h; } }
      t = mix(s0, s1, last / max(last - over, 1e-6)); return true; }
  }
  return false;
}

/** a corner of a triangle: tint and occlusion, or, if the last byte is 253 (252: its light is in the list), the normal of the round surface it lies on. See soft() in worker.js */
vec4 rtCorner(uint k, vec3 g, out vec3 n) {
  uvec4 b = uvec4(k) >> uvec4(0u, 8u, 16u, 24u) & 255u; n = g; if (b.w >> 1u != 126u) return vec4(b) / 255.; vec2 e = vec2(b.xy) / 127. - 1.; float t = max(abs(e.x) + abs(e.y) - 1., 0.);
  n = normalize(vec3(e.x - (e.x < 0. ? -t : t), 1. - abs(e.x) - abs(e.y), e.y - (e.y < 0. ? -t : t))); return vec4(1., 1., 1., b.w == 252u ? 254. / 255. : float(b.z) / 255.);
}
bool rtTrace(vec3 ro, vec3 rd, float tmax, out RtHit h) {
  h = RtHit(tmax, vec3(0., 1., 0.), vec3(1.), 1., vec2(0.), -1, 0, -1, -1, 0.); rtPane = RT_FAR; rtBack = false; rtLift = vec3(0.); if (uRtPar.x < 1.) return false;
  float t = tmax; bool ground = rtGroundHit(ro, rd, t); uint prim, inst; vec2 wt;
  if (rtWalk(ro, rd, uRtPar.zw, false, t, prim, inst, wt)) {
    uint c = prim >> 1u; uvec4 A, B, C, D; rtRead(c, 0, A, B); rtRead(c, int(uRtPar.y), C, D); bool two = (prim & 1u) != 0u; uint meta = rtNibbles(B);
    mat3x4 P = mat3x4(vec4(A & 0xfffffu), vec4(B & 0xfffffu), vec4(A >> 20u | (B >> 8u & 0xff000u))); vec3 a = vec4(1., 0., 0., 0.) * P, e = (two ? vec4(0., 0., 1., 0.) : vec4(0., 1., 0., 0.)) * P - a, f = (two ? vec4(0., 0., 0., 1.) : vec4(0., 0., 1., 0.)) * P - a, n = normalize(cross(e, f)), g, n0, n1, n2; uvec3 k = two ? uvec3(C.x, C.z, C.w) : C.xyz, w = two ? uvec3(D.x, D.z, D.w) : D.xyz; vec3 q = vec3(1. - wt.x - wt.y, wt);
    vec4 tint = rtCorner(k.x, n, n0) * q.x + rtCorner(k.y, n, n1) * q.y + rtCorner(k.z, n, n2) * q.z; g = n; n = n0 * q.x + n1 * q.y + n2 * q.z; vec3 v = e * q.y + f * q.z; rtLift = (n0 * (q.x * min(dot(v, n0), 0.)) + n1 * (q.y * min(dot(v - e, n1), 0.)) + n2 * (q.z * min(dot(v - f, n2), 0.))) * -.0625;
    if (inst != RT_NONE) { uvec4 I, J; rtRead(inst, 0, I, J); vec2 r = uintBitsToFloat(I.xy); mat3 m = mat3(r.x, 0., r.y, 0., length(r), 0., -r.y, 0., r.x); g = normalize(m * g); n = m * n; rtLift = m * rtLift / dot(r, r); } else rtLift /= uRtGrid.w; rtBack = dot(g, rd) > 0.; n = normalize(dot(n, rd) > 0. != rtBack && dot(n, g) < 0. ? -n : n); if (rtBack) { n = -n; g = -g; }
    vec3 r = reflect(rd, n); float s = dot(r, g); if (s < .02) n = normalize(r + g * (.02 - s) - rd); // at the rim of a round thing of few triangles: never away from the ray, and what it mirrors never inside of it
    vec2 uv = vec2(uvec2(w.x, w.x >> 14u) & 16383u) * q.x + vec2(uvec2(w.y, w.y >> 14u) & 16383u) * q.y + vec2(uvec2(w.z, w.z >> 14u) & 16383u) * q.z;
    h = RtHit(t, n, tint.rgb, tint.a, (meta & 4096u) != 0u ? uv / 8192. - .5 : uv / 64. - 128., int(meta & 511u | meta >> 15u << 9u), int(rtNibbles(D)), int(prim), inst == RT_NONE ? -1 : int(inst), (meta & 8192u) != 0u ? -1. : float(pcg3(uvec3(a + .5 * (two ? e : f))).x >> 8u) / 16777216.);
    return true;
  }
  if (ground) h.t = t; return ground;
}
bool rtOccluded(vec3 ro, vec3 rd, float tmax) { if (uRtPar.x < 1.) return false; float t = tmax; uint prim, inst; vec2 wt; return rtGroundHit(ro, rd, t) || rtWalk(ro, rd, uRtPar.zw, true, t, prim, inst, wt); }
bool rtOccludedRoom(vec3 ro, vec3 rd, float tmax) { if (uRtPar.x < 1. || uRtRoom.x < 1.) return false; float t = tmax; uint prim, inst; vec2 wt; return rtWalk(ro, rd, vec2(0., uRtRoom.x), true, t, prim, inst, wt); }
/** the depth buffer knows a surface to a fraction of a pixel, the hierarchy to less than a millimetre */
vec3 rtStart(vec3 p, vec3 n) { return p + n * (.003 + .4 * uPixelAngle * distance(p, uCamPos)); }

/** share of the sun that arrives: one filtered tap in the finest cascade that covers the point; bias in texels along n and towards the sun */
float rtSun(vec3 p, vec3 n, vec2 bias) {
  float nl = dot(n, uSunDir); if (nl <= 0.) return 0.; if (uShadowPar.y <= 0.) return 1.;
  for (int c = 0; c < 4; c++) {
    if (c >= uShadowCount) break; if (uShadowBox[c].z < .5) continue;
    vec3 q = (uShadowMat[c] * vec4(p + (n * bias.x + uSunDir * bias.y) * uShadowTexel[c], 1.)).xyz; vec2 a = abs(q.xy - .5);
    if (max(a.x, a.y) < .49 && q.z > 0. && q.z < 1.) return mix(1., textureGrad(uShadowTex, vec4(q.xy, float(c), q.z), vec2(0.), vec2(0.)), uShadowPar.y);
  }
  return 1.;
}
// The next functions follow uber_light.glsl.js term by term, so that a surface looks the same in the glass as beside it. m = rtLamps(p): lamp map, a = sky visibility
vec4 rtLamps(vec3 p) { return textureLod(uOutTex, p.xz * uOutXf.xy + uOutXf.zw, 0.); }
float rtYard = -1.; // share of the paving around the hit that lies in the sun; below zero: guessed from the open sky
/** radiance of the lit paving around p */
vec3 rtPaving(vec4 m) { return (skyIrradiance(vec3(0., 1., 0.)) * m.a + uSunE * (max(uSunDir.y, 0.) * (rtYard < 0. ? mix(.35, .85, m.a) : rtYard)) + uOutCol[0] * (m.r * uLampB.x) + uOutCol[1] * (m.g * uLampB.y) + uOutCol[2] * (m.b * uLampA.z)) * vec3(.21, .2, .185) * INV_PI * mix(1., .45, uWet); }
float rtSkyVis(vec3 p, vec4 m) { return mix(m.a, 1., clamp(max(p.y - 1., 0.) * .02, 0., 1.)); }
${BALCONY}
/** lampSide() of uber_light.glsl.js */
float rtSide(vec3 n, vec2 k, float w) { float q = n.y + dot(n.xz, k); return (q + sqrt(q * q + w)) / (1. + sqrt(1. + w)) + .1 * (1. - n.y); }
/** irradiance from sky and lamps outside */
vec3 rtOutside(vec3 p, vec3 n, vec4 m) {
  float h = max(p.y - 1., 0.), low = .5 - .5 * n.y, v = rtSkyVis(p, m), b = 1. - v; vec3 E = max(skyIrradiance(n) - max(skyIrradiance(vec3(0., -1., 0.)), 0.) * low, 0.), o = vec3(max(.45 + .55 * n.y, .25)); // the ground of the sky is an even grey: here it is the street with its lamps (rtPaving)
  if (n.y > .99) E *= v; else { // on which side the building, the shop fronts and the lamps are: from the slope of their map (uber_light.glsl.js has pictures of these directions)
    vec4 X = rtLamps(p + vec3(2.5, 0., 0.)) - m, Z = rtLamps(p + vec3(0., 0., 2.5)) - m; vec2 a = -vec2(X.a, Z.a), s = vec2(X.r, Z.r); a /= max(length(a), 1e-3); s *= 1.5 / max(length(s), .08 * m.r + 1e-5);
    float q = n.y * b + dot(a, n.xz) * sqrt(b * (1. - b)) * (1. - clamp(h * .02, 0., 1.)); q = .5 * (q + sqrt(q * q + .64 * b * b * (1. - n.y * n.y))); E = max(E - skyIrradiance(vec3(0., 1., 0.)) * q * .75, E * .1) * (v / (1. - .75 * b));
    a *= 2. * smoothstep(.01, .05, b); o = vec3(rtSide(n, s, .06), rtSide(n, a, 1.4), rtSide(n, a * .45, .28)); }
  E += rtPaving(m) * (PI * low);
  if (uLampA.z > .01 && p.y > uRtLevel[uHouseAt.y].x - .1) { int l = uHouseAt.y; for (int i = 1; i < 12; i++) if (i <= uHouseAt.z && p.y > uRtLevel[i].x - .1) l = i; E += balconyLight(vec3(p.x, p.y - uRtLevel[l].x, p.z), l, n) * uLampA.z; }
  return E + uOutCol[0] * (m.r * uLampB.x * exp(-h * .12) * o.r) + uOutCol[1] * (m.g * uLampB.y * exp(-h * .3) * o.g) + uOutCol[2] * (m.b * uLampA.z * exp(-h * .15) * o.b);
}
/** what a surface outside mirrors: sky, or lit paving below the horizon */
vec3 rtMirror(vec3 R, float rough, vec4 m) { vec3 L = envRadiance(R, rough); float w = rough * rough * .5; return R.y < .25 ? mix(L, rtPaving(m), smoothstep(-.02 - w, .02 + w, -R.y)) : L; }
/** one edge of a polygon of light seen from a surface: the sum over its edges is the vector form factor */
vec3 rtEdge(vec3 a, vec3 b) { float x = dot(a, b), y = abs(x), v = (.8543985 + (.4965155 + .0145206 * y) * y) / (3.417594 + (4.1616724 + y) * y); return cross(a, b) * (x > 0. ? v : .5 * inversesqrt(max(1. - x * x, 1e-7)) - v); }
vec2 rtFix(uint v) { return vec2(v & 65535u, v >> 16u); }
#ifdef RT_LIGHTMAP
/** as bakedLight() in uber_light.glsl.js */
vec3 rtLightmap(vec2 uv, int v, vec3 dim) {
  float l = uRtLmPar.y + float(v); vec4 a = textureLod(uRtLm, vec3(uv, l), 0.), b = textureLod(uRtLm, vec3(uv, l + 1.), 0.), c = textureLod(uRtLm, vec3(uv, l + 2.), 0.), d = textureLod(uRtLm, vec3(uv, l + 3.), 0.); vec3 tint = mix(uRtLmTint[v >> 1], uRtLmTint[(v >> 1) + 1], d.a); a *= a * uRtLmScale[v]; b *= b * uRtLmScale[v + 1]; c *= c * uRtLmScale[v + 2]; d *= d * uRtLmScale[v + 3];
  return tint * (uSkyLow[0] * a.x + uSkyLow[1] * a.y + uSkyLow[2] * a.z + uSkyLow[3] * a.w + uSkyZen * b.x + uSunE * (dot(b.yzw, vec3(uSunKeys[0], uSunKeys[1], uSunKeys[2])) + dot(c, vec4(uSunKeys[3], uSunKeys[4], uSunKeys[5], uSunKeys[6])))) + d.rgb * dim;
}
#endif
/** how bright a group of lamps is now; dimmed screens turn to a warmer white */
vec3 rtLampNow(int c) { return c < 4 ? vec3(uLampA[c]) : uLampB[c - 4] * (c == 6 ? mix(vec3(1.32, .93, .6), vec3(1.), saturate(uLampB.z * 1.34 - .34)) : vec3(1.)); }
vec3 rtDimOf(uvec4 A, uvec4 B, int office, int level) { return vec3(uvec3(B.w, B.w >> 10u, B.w >> 20u) & 1023u) * ((office > 0 ? (level == uHouseAt.x ? uLampB.y : uLampA.x * unpackHalf2x16(A.y).y) : level == uHouseAt.x ? max(uLampA.y, uLampB.y) : uLampA.y) / 511.5); } // A, B: row of the office or floor in the table
float rtDay = 1.; // share of the daylight of the probes that a thing in a furnished room gets: they were baked without furniture, see INSTANCED in uber_vertex.glsl.js
#ifndef RT_NO_VOLUME
/** baked light volume of a floor (uRtLevel[level].z >= 0) at q, metres above the floor, for a surface that looks along n */
vec3 rtVolume(vec3 q, vec3 n, int level, vec3 dim) {
  vec3 c = vec3(q.xz * uRtVolXf.xy + uRtVolXf.zw, uRtLevel[level].z + clamp((q.y - uRtVolZ[level].x) * uRtVolZ[level].y, 0., uRtVolH.z)); vec4 m = vec4(1., n), a = textureLod(uRtVol, c + vec3(0., 0., .75), 0.);
  return max(vec3(dot(m, textureLod(uRtVol, c, 0.)), dot(m, textureLod(uRtVol, c + vec3(0., 0., .25), 0.)), dot(m, textureLod(uRtVol, c + vec3(0., 0., .5), 0.))) * rtDay + a.rgb * (dim * max(1. + a.a / max(luma(a.rgb), 1e-7) * n.y, .15)), 0.); // a.a: volume.js; .15: the ceiling above a lamp is not black
}
#endif
/** what one sees through a facade pane at p, n towards the eye: floor, ceiling or back wall of a room 6 m deep in the light that this floor has now. a 0: its light is not known. Floors without a volume borrow one (uRtSquares.w) */
vec4 rtBehind(vec3 p, vec3 n, vec3 rd) {
  #ifndef RT_NO_VOLUME
  int l = 0; for (int i = 1; i < 12; i++) if (i <= uHouseAt.z && p.y > uRtLevel[i].x - .1) l = i; int v = uRtLevel[l].z >= 0. ? l : uRtSquares.w; bool shop = l == uHouseAt.x; if (uRtLevel[v].z < 0.) return vec4(0.);
  float y = p.y - uRtLevel[l].x, H = shop ? uHouseRise.x - 1.4 : uHouseBay.z + .01; if (y > H) return vec4(0., 0., 0., 1.); // the void above a ceiling
  float s = min(6. / max(-dot(rd, n), .05), 9.), t = (rd.y > 0. ? H - y : y) / max(abs(rd.y), 1e-4), a = .5; vec3 m = n; if (t < s) { s = max(t, .3); m = vec3(0., rd.y > 0. ? -1. : 1., 0.); a = rd.y > 0. ? .75 : .3; }
  vec3 q = p + rd * s; q.y = clamp(q.y - uRtLevel[l].x, .05, H); return vec4(rtVolume(q + m * uRtVolH.w, m, v, vec3(shop ? max(uLampA.y, uLampB.y) : uLampA.x)) * (a * (shop ? .55 : .42) * INV_PI), 1.); // .55, .42: furnished, not all of them lit, measured against the drawn rooms
  #else
  return vec4(0.);
  #endif
}
/** light in a room at p, metres above its floor. lm: place in the lightmap, .x = 1: none. baked: from the lightmap or the light volume (mat_bake.js). Otherwise as roomLight() in uber_light.glsl.js: windows as area lights, luminaires of the ceiling
 *  map and the mean of everything bounced (tables in the first row of uRtTex). dim = lamps of the office: dimmer times colour */
vec3 rtInside(vec3 p, vec3 n, int office, int level, vec2 lm, out vec3 dim, out bool baked) {
  vec4 l = uRtLevel[level]; uvec4 A, B, X, Y; rtRead(uint(office > 0 ? office : uOfficeCount + level), int(uRtPar.y), A, B); dim = rtDimOf(A, B, office, level); baked = false;
#ifdef RT_LIGHTMAP
  if (lm.x < .9999 && uRtLmPar.x > .5 && level == int(uRtLmPar.z)) { baked = true; return rtLightmap(lm, B.z > 0u ? 4 : 0, dim); }
#endif
#ifndef RT_NO_VOLUME
  if (l.z >= 0.) { baked = true; return rtVolume(p + n * uRtVolH.w, n, level, dim); } // sampled a little in front of the surface, where the probes of the same room are
#endif
  if (office > 0 && A.w >> 16u == 0u) rtRead(uint(uOfficeCount + level), int(uRtPar.y), A, B); // office without a plan: the glazing of the whole floor
  vec4 a = vec4(unpackHalf2x16(A.x), unpackHalf2x16(A.y)), b = vec4(unpackHalf2x16(A.z), unpackHalf2x16(A.w)); vec3 E = (a.rgb + b.rgb * dim) * (1. - .25 * n.y), ground = max(skyIrradiance(vec3(0., -1., 0.)), 0.) * INV_PI; float H = max(b.w - p.y, .12);
  #ifndef RT_NO_CEILING
  if (l.w > .5) E += PI * textureLod(uCeil, vec3((p.xz + n.xz * H * .8) * uCeilXf.xy + uCeilXf.zw, level), log2(max(H * 1.15 / uCeilTexel, 1.))).rgb * (.5 + .5 * n.y) * dim; else
  #endif
  E += b.rgb * (uintBitsToFloat(B.x) / max(max3(b.rgb), 1e-6)) * dim * (.55 + .45 * n.y);
  for (uint i = 0u; i < 4u; i++) {
    if (i >= (B.y & 255u)) break; uvec4 W; if ((i & 1u) == 0u) { rtRead((B.y >> 8u) + (i >> 1u), int(uRtPar.y), X, Y); W = X; } else W = Y;
    vec2 u = rtFix(W.x) * uRtFix.x - uRtFix.y, v = rtFix(W.y) * uRtFix.x - uRtFix.y, s = rtFix(W.z) / 4096.; vec3 P = vec3(u.x, s.x, -u.y) - p, Q = vec3(v.x, s.x, -v.y) - p, d = normalize(Q - P), wn = vec3(-d.z, 0., d.x), up = vec3(0., s.y - s.x, 0.); if (dot(P, wn) < .02) continue; // wn: outwards
    vec3 a0 = normalize(P), b0 = normalize(Q), b1 = normalize(Q + up), a1 = normalize(P + up), F = rtEdge(a0, b0) + rtEdge(b0, b1) + rtEdge(b1, a1) + rtEdge(a1, a0); if (dot(F, wn) < 0.) F = -F; float f = length(F);
    vec4 w = vec4(max(wn.x, 0.), max(-wn.z, 0.), max(-wn.x, 0.), max(wn.z, 0.)); w *= w; w /= max(w.x + w.y + w.z + w.w, 1e-4); vec3 sky = uSkyLow[0] * w.x + uSkyLow[1] * w.y + uSkyLow[2] * w.z + uSkyLow[3] * w.w;
    E += uRtGlassT * mix(ground, sky, clamp(n.y * .8 + .5, 0., 1.)) * (unpackHalf2x16(W.w).x * PI * max(f * f + dot(F, n), 0.) / (f + 1.));
  }
  return E;
}

/** lamps of an office (0: of the common areas) of a level: dimmer times colour, the dim of rtInside() alone */
vec3 rtDim(int office, int level) { uvec4 A, B; rtRead(uint(office > 0 ? office : uOfficeCount + level), int(uRtPar.y), A, B); return rtDimOf(A, B, office, level); }

// ---- lights of the floor the camera is on, term by term as in engine/crates/rt-wasm/src/lights.rs: squares of 2 m that know which lights matter there, then the lights
int rtLampCount() { return int(uRtRoom.z); }
/** shape: 0 rectangle, 1 disc, 2 sphere (radius h.x), 3 tube (half length h.x, radius h.y). p middle (world), n where it shines, u direction of h.x, L radiance as it is now (knits), beam exponent (1 = even), side: glowing strips along it, lid: way to the front of its housing as the rays know it */
struct RtLight { vec3 p, n, u, L; vec2 h; float beam, side, lid; int shape; };
void rtLight(int i, out RtLight l) {
  uvec4 A, B; rtRead(uint(uRtRoom.y) + uint(uRtSquares.z) + uint(i), 0, A, B); vec2 q = vec2(A.w & 65535u, A.w >> 16u) / 32767.5 - 1., g = unpackHalf2x16(B.y), c = unpackHalf2x16(B.z); float z = 1. - abs(q.x) - abs(q.y), t = max(-z, 0.);
  vec3 n = normalize(vec3(q.x + (q.x < 0. ? t : -t), q.y + (q.y < 0. ? t : -t), z)); float s = n.z < 0. ? -1. : 1., a = -1. / (s + n.z), b = n.x * n.y * a, w = float(B.x & 4095u) * (2. * PI / 4096.); int k = int(B.w >> 18u & 7u);
  l.p = uintBitsToFloat(A.xyz) + vec3(0., uRtLevel[int(uRtRoom.w)].x, 0.); l.n = n; l.u = vec3(1. + s * n.x * n.x * a, s * b, -s * n.x) * cos(w) + vec3(b, s + n.y * n.y * a, -n.y) * sin(w);
  l.h = vec2(unpackHalf2x16(B.x).y, g.x); l.beam = g.y; l.side = float(B.x >> 12u & 15u) / 30.; l.shape = int(B.w >> 16u & 3u); l.lid = float(B.w >> 21u & 63u) * .001; l.L = vec3(c, unpackHalf2x16(B.w).x) * rtLampNow(k);
}
float rtLightArea(RtLight l) { return l.h.x * l.h.y * (l.shape == 1 || l.shape == 2 ? PI : 4.); }
float rtWrap(float c, float f) { float s = sqrt(min(f, 1.)); return c < s ? pow(max(s + c, 0.), 2.) / max(4. * s, 1e-6) : c; } // cosine for a light that covers the share f of the hemisphere: soft where the horizon cuts it
/** illuminance (kilolux) at q with normal n if nothing is in between: exact for an even rectangle, other shapes count as the rectangle that looks the same from there */
vec3 rtLightGuess(RtLight l, vec3 q, vec3 n) {
  vec3 c = l.p - q; float d2 = max(dot(c, c), 1e-8), e, f; vec3 w = c * inversesqrt(d2); float front = l.shape > 1 ? 1. : -dot(w, l.n), up = dot(w, n); if (front <= 0.) return vec3(0.);
  if (l.shape == 2) { f = min(l.h.x * l.h.x / d2, 1.); return l.L * (PI * f * rtWrap(up, f)); }
  vec3 v = cross(l.n, l.u); float A = rtLightArea(l); if (l.shape == 3) { v = cross(l.u, w); f = length(v); v = f > 1e-6 ? v / f : l.n; A *= d2 > 25. * dot(l.h, l.h) ? f : 1.; } // a tube turns its side to everybody
  if (d2 > 25. * dot(l.h, l.h)) e = A * front * max(up, 0.) / d2;
  else { vec3 a = l.u * l.h.x, b = v * l.h.y; if (l.shape == 1) { a *= .886227; b *= .886227; } vec3 q0 = normalize(c - a - b), q1 = normalize(c + a - b), q2 = normalize(c + a + b), q3 = normalize(c - a + b), s = rtEdge(q0, q1) + rtEdge(q1, q2) + rtEdge(q2, q3) + rtEdge(q3, q0);
    f = max(length(s), 1e-9); e = PI * f * rtWrap(dot(dot(s, w) < 0. ? -s : s, n) / f, f); }
  if (l.side > 0.) e += A * l.side * abs(dot(w, v)) * max(up, 0.) * inversesqrt(d2 * (d2 + l.h.x * l.h.x));
  return l.L * (e * (l.beam > 1. ? .5 * (l.beam + 1.) * pow(front, l.beam - 1.) : 1.));
}
/** a place on the light for the shadow ray (rtOccludedRoom), 15 mm outside of its housing; xi = two random numbers */
vec3 rtLightPoint(RtLight l, vec2 xi) {
  vec3 b = cross(l.n, l.u), o = l.p + l.n * (l.lid + .015); float a = xi.y * 2. * PI, x = 2. * xi.x - 1.; if (l.shape == 0) return o + l.u * (l.h.x * x) + b * (l.h.y * (2. * xi.y - 1.));
  if (l.shape == 1) return o + (l.u * (l.h.x * cos(a)) + b * (l.h.y * sin(a))) * sqrt(xi.x); if (l.shape == 3) return l.p + l.u * (l.h.x * x) + (l.n * cos(a) + b * sin(a)) * l.h.y;
  return l.p + (l.n * x + (l.u * cos(a) + b * sin(a)) * sqrt(max(1. - x * x, 0.))) * l.h.x;
}

uint rtSqAt = RT_NONE; uvec4 rtSqA, rtSqB, rtSqC; bool rtSqMore = false; // the square that was read last: 8 lights, the sum of all others, 8 more lights
void rtSquare(vec3 q) { ivec2 s = clamp(ivec2(floor(vec2(q.x, -q.z) * .5)), ivec2(0), uRtSquares.xy - 1); uint c = uint(uRtRoom.y) + uint(s.y * uRtSquares.x + s.x); if (c != rtSqAt) { rtRead(c, 0, rtSqA, rtSqB); rtSqAt = c; rtSqMore = false; } }
void rtSquareMore() { if (!rtSqMore) { rtSqC = texelFetch(uRtTex, ivec2(int(rtSqAt & 1023u) * 2, int(rtSqAt >> 10u & 1023u) + int(uRtPar.y)), 0); rtSqMore = true; } }
/** the 16 lights that give most to the surroundings of q, strongest first, walls and furniture considered: k = 0 .. 15, -1 = no more */
int rtLightNear(vec3 q, int k) { if (uRtRoom.z < 1. || k > 15) return -1; rtSquare(q); uint w; if (k < 8) w = rtSqA[k >> 1]; else { rtSquareMore(); w = rtSqC[(k - 8) >> 1]; } return int(w >> uint((k & 1) << 4) & 65535u) - 1; }
/** one of all lights of the floor, drawn by its power with the random number r; pdf = its probability. -1 if it is one of the 16 of the square that was asked for last: they are not to be counted twice */
int rtLightFar(float r, out float pdf) {
  int n = rtLampCount(); pdf = 1.; if (n < 1) return -1; float x = r * float(n); int i = min(int(x), n - 1); uint c = uint(uRtRoom.y) + uint(uRtSquares.z) + uint(i); uvec4 A = texelFetch(uRtTex, ivec2(int(c & 1023u) * 2, int(c >> 10u & 1023u) + int(uRtPar.y)), 0);
  bool own = (x - float(i)) * 65535. < float(A.x & 65535u); pdf = uintBitsToFloat(own ? A.y : A.z); if (!own) i = int(A.x >> 16u); if (rtSqAt == RT_NONE) return i; rtSquareMore();
  uvec4 w = uvec4(i + 1); return any(equal(rtSqA & 65535u, w)) || any(equal(rtSqA >> 16u, w)) || any(equal(rtSqC & 65535u, w)) || any(equal(rtSqC >> 16u, w)) ? -1 : i;
}

// ---- the same lights as points: 8 per square and the sum of all others
/** p: middle of the light (world), I: intensity on its axis (kilocandela, as bright as it is now), r: radius of a disc of the same size (m) */
void rtLampAt(int i, out vec3 p, out vec3 I, out float r) { RtLight l; rtLight(i, l); float A = rtLightArea(l); p = l.p + (l.shape == 2 ? vec3(0.) : l.n * (l.lid + .015)); I = l.L * (A * (l.beam > 1. ? .5 * (l.beam + 1.) : 1.)); r = sqrt(A / PI); }
/** illuminance (kilolux) that lamp i gives to a surface at q with normal n if nothing is in between, its shape and beam included; l, d = direction and distance for the shadow ray */
vec3 rtLampLight(int i, vec3 q, vec3 n, out vec3 l, out float d) { RtLight k; rtLight(i, k); l = k.p + (k.shape == 2 ? vec3(0.) : k.n * (k.lid + .015)) - q; d = length(l); l /= max(d, 1e-4); return rtLightGuess(k, q, n); }
int rtLampNear(vec3 q, int k) { return k < 8 ? rtLightNear(q, k) : -1; }
/** illuminance (kilolux) of all lamps but the 8; q is on the floor or in the room above it */
vec3 rtLampRest(vec3 q, vec3 n) {
  if (uRtRoom.z < 1.) return vec3(0.); rtSquare(q); vec2 a = unpackHalf2x16(rtSqB.x), b = unpackHalf2x16(rtSqB.y), c = unpackHalf2x16(rtSqB.z), d = unpackHalf2x16(rtSqB.w);
  float k = clamp(1. - (q.y - uRtLevel[int(uRtRoom.w)].x) / max(d.y, .1), 0., 1.); // the higher up, the lower the angle under which they arrive
  return vec3(c, d.x) * ((a.x * uLampA.x + a.y * uLampA.y + b.x * uLampB.y) * (max(n.y, 0.) * k * k + .7 * k * sqrt(max(1. - n.y * n.y, 0.))));
}

vec3 rtShade(RtHit h, vec3 ro, vec3 rd) {
  rtSunPart = rtGlossF = vec3(0.);
  vec3 p = ro + rd * h.t, V = -rd, n = h.n, L; float nv = clamp(dot(n, V), .02, 1.), nl = dot(n, uSunDir), lv = dot(V, uSunDir);
  if (h.mat < 0) { // lit once from above (ground.js), as if it were paper; the pixel covers an ellipse that is stretched along the ray
    float w = uPixelAngle * (length(ro - uCamPos) + h.t) + rtSpread * h.t; vec2 d = rd.xz / max(length(rd.xz), 1e-4); L = rtGroundLit(p.xz, vec2(-d.y, d.x) * w, d * (w / max(-rd.y, .02)));
    // from this side: rough ground is darker against the sun and shines at low angles, the more so when it is wet
    float rough = mix(.86, .35, uWet), r = rough * rough, up = max(nl, 0.), sun = up * rtSun(p, n, vec2(1.6, .6)); vec3 F0 = vec3(.04), F = specAlbedo(F0, envBRDF(nv, rough)), H = normalize(V + uSunDir);
    if (uRtGroundPar.w < .5) L = vec3(.12, .12, .125) * INV_PI * (uSunE * sun + rtOutside(p, n, rtLamps(p)));
    L = L * (1. - F) * mix(1., PI * diffuseRough(nv, up, lv, .7), sun / (sun + luma(skyIrradiance(n)) / max(luma(uSunE), 1e-6) + 1e-6)) + F * .8 * envRadiance(dominantDir(n, reflect(rd, n), rough), rough)
      + uSunE * (sun * dGGX(max(dot(n, H), 0.), r) * vSmith(nv, up, r)) * fresnelSchlick(F0, max(dot(V, H), 0.));
  } else {
    uvec4 A, B; rtRead(uint(h.mat), 0, A, B); vec2 a = unpackHalf2x16(A.y), b = unpackHalf2x16(A.z), e = unpackHalf2x16(B.y); vec3 alb = vec3(unpackHalf2x16(A.x), a.x) * h.tint; float rough = max(a.y, MIN_ROUGH), metal = b.x, trans = b.y; uint fl = A.w;
    int level = 0, office = h.office & 32767; vec3 dim = vec3(1.); float jit = .5, micro = unpackHalf2x16(B.z).x, open = 0.; bool in_ = (h.office & 32768) != 0, leaf = (fl & 8u) != 0u, baked = false; // micro: light that the relief of the material leaves over
    if (rtBack && in_ && h.t < .25 && (fl & 44u) == 0u) return vec3(0.); // the inner side of a solid (no cloth, leaf or pane): the ray has slipped through the gap behind a lining, no light gets there
    if (h.inst >= 0) { // words of the instance: paint, level, random number, shift of the office numbers
      uvec4 I, J; rtRead(uint(h.inst), int(uRtPar.y), I, J); level = int(I.z & 15u); jit = float(I.z >> 8u & 255u) / 255.; if (office > 0) office += int(I.w); if ((fl & 256u) != 0u) { alb = vec3(unpackHalf2x16(I.x), unpackHalf2x16(I.y).x) * h.tint; metal = unpackHalf2x16(I.y).y; } }
    vec3 q = vec3(p.x, p.y - uRtLevel[level].x, p.z); if (in_) { open = uRtLevel[level].y; if (open > .5 && n.y < -.5 && q.y > 2.2) return skyRadianceHD(rd); } // the ceiling is not there while one looks into the floor from above
    if (leaf) alb *= vec3(1.) + (jit - .5) * vec3(.28, .16, .1);
    if ((fl & 4096u) != 0u) { // a plant: one leaf is light, the next one dark, and each is turned its own way. Where they are smaller than a pixel only their mean counts
      float size = rtLeafSize(h.t), f = 1. - smoothstep(.5, 1.5, (uPixelAngle * (length(ro - uCamPos) + h.t) + rtSpread * h.t) / size); vec3 u = vec3(pcg3(uvec3(ivec3(floor(rtLeafAt(p) / size)) + 65536)) >> 24u) / 255.;
      alb *= mix(1., (.2 + 1.3 * sqrt(u.x)) * .9375, f); n = normalize(n + (vec3(u.yz, fract(u.x * 7.3)) - .5) * (1.2 * f)); nv = clamp(dot(n, V), .02, 1.); nl = dot(n, uSunDir); }
    #ifdef RT_TEXTURES
    if (B.w >> 16u != 0u && (fl & 264u) == 0u) { // around the mean colour, in metres: by uv, large surfaces without one by position as they are drawn
      vec3 k = vec3(unpackHalf2x16(B.w).x, B.w >> 16u, 0.) - vec3(0., 1., 0.), a = abs(n); vec2 u = h.seed < 0. || h.uv == vec2(0.) ? (a.y > .6 ? q.xz : a.x > a.z ? q.zy : q.xy) : h.uv; float w = (uPixelAngle * (length(ro - uCamPos) + h.t) + rtSpread * h.t) * k.x * float(textureSize(uAlbedoArr, 0).x) * inversesqrt(nv);
      alb *= min(textureLod(uAlbedoArr, vec3(u * k.x, k.y), log2(max(w, 1.))).rgb / max(textureLod(uAlbedoArr, vec3(.5, .5, k.y), 12.).rgb, .002), 4.); }
    #endif
    if ((fl & 32u) != 0u) { rtDay = 1.; int k = int(fl >> 9u & 3u); L = glassFar(p, n, rd, k, h.seed, k == 1 ? vec4(0.) : rtBehind(p, n, rd)); }
    else {
      vec4 m = rtLamps(p); rtYard = -1.; if (!in_ && uSunDir.y > 0. && n.y < .97 && p.y < 6. && max3(uSunE) > 0.) { // does the paving in front of it lie in the sun? Beside its own shadow, two metres away
        vec2 d = n.xz + vec2(-n.z, n.x) * .7; d *= 2. / max(length(d), .1); rtYard = mix(.85 * rtSun(vec3(p.x + d.x, min(p.y, 1.), p.z + d.y), vec3(0., 1., 0.), vec2(1.6, .6)), mix(.35, .85, m.a), smoothstep(2., 6., p.y)); }
      float ao = h.ao * micro, coat = float(fl >> 24u) / 255.; vec3 R0 = reflect(rd, n), R = dominantDir(n, R0, rough), F0 = mix(vec3(float(fl >> 16u & 255u) * (.08 / 255.)), alb, metal), F = specAlbedo(F0, envBRDF(nv, rough)), E, Lr, diff = alb * (1. - metal) * (1. - max3(F));
      if (in_) { // baked light contains the occlusion by large things already
        rtDay = h.seed < 0. || level != int(uRtfxOn.w) ? 1. : 1. - .18 * smoothstep(-.6, -.1, n.y); E = rtInside(q, n, office, level, h.seed < 0. ? h.uv : vec2(1.), dim, baked); Lr = E * (.5 * INV_PI); if (open > 0.) { float o = open * mix(.4, 1., smoothstep(0., 3.1, q.y)); E += (max(skyIrradiance(n), 0.) + uSunE * (max(uSunDir.y, 0.) * .07)) * o; Lr = mix(Lr, envRadiance(R, rough), o * smoothstep(-.1, .4, R.y)); } } else { E = rtOutside(p, n, m); Lr = rough < .7 || metal > .3 ? rtMirror(R, rough, m) : envRadiance(R, rough) * mix(.35, 1., rtSkyVis(p, m)); }
      E *= multiBounceAO(baked ? micro : ao, alb); vec3 Lg = Lr * (specOcclusion(nv, ao, rough) * horizonOcclusion(R, n)); L = diff * E * INV_PI + F * Lg; if (rough < .3) { rtGlossF = F; rtGlossL = Lg; rtGlossR = rough; }
      if (max3(uSunE) > 0.) {
        float s = leaf ? rtSun(p + uSunDir * .06, uSunDir, vec2(0., .6)) : rtSun(p + rtLift, n, vec2(1.6, .6)); vec3 sun = uSunE * s; if (in_) sun *= mix(uRtGlassT, vec3(1.), open * smoothstep(.1, .4, uSunDir.y));
        if (leaf) L += pow(max(alb, vec3(.001)), vec3(.72)) * vec3(1.05, 1.1, .55) * (trans * INV_PI) * (sun * (clamp(-nl * .75 + .25, 0., 1.) + .9 * pow(max(-lv, 0.), 6.)) + (in_ ? vec3(0.) : skyIrradiance(-n) * (ao * .7)));
        if (nl > 0. && s > 0.) { vec3 H = normalize(V + uSunDir); float r = max(rough * rough, .09); sun *= nl * clamp(nl + 2. * micro * micro - 1., 0., 1.); vec3 matt = sun * diff * diffuseRough(nv, nl, lv, metal > .5 ? 0. : smoothstep(.55, .95, rough) * .8); L += matt + sun * (dGGX(max(dot(n, H), 0.), r) * vSmith(nv, nl, r)) * fresnelSchlick(F0, max(dot(V, H), 0.)); if (!leaf) rtSunPart = matt; } }
      if (coat > .01) { float f = coat * (.04 + .96 * pow5(1. - nv)); vec3 Lc = in_ ? Lr : rtMirror(R0, .06, m), G = rtGlossF * (1. - f); L = L * (1. - f) + f * Lc; rtSunPart *= 1. - f; rtGlossL = (G * rtGlossL + f * Lc) / max(G + f, vec3(1e-5)); rtGlossF = G + f; rtGlossR = .06; }
    }
    if (e.y >= 0. && !(rtNoLamps && abs(h.ao * 255. - 254.) < .5)) { // as in uber_light.glsl.js
      int c = int(e.y + .5); vec3 g = vec3(unpackHalf2x16(B.x), e.x), k = rtLampNow(c); float beam = unpackHalf2x16(B.z).y; if (beam > 0.) beam = max(beam, 1.); // wider than even: a ball, not a ring of light
      if (c == 0 && in_) { uvec4 X, Y; rtRead(uint(office > 0 ? office : uOfficeCount + level), int(uRtPar.y), X, Y); float d = unpackHalf2x16(X.y).y; k *= vec3(uvec3(Y.w, Y.w >> 10u, Y.w >> 20u) & 1023u) * ((d > 0. && d < .2 ? step(max3(g) + 1e3 * beam, 8.) : d) / 511.5); }
      if (c < 2 || c == 5) { float o = .51 + .85 * nv * sqrt(nv); k *= beam > 0. ? .47 * (beam + 1.) * pow(nv, beam - 1.) + .06 * o : o; } // opal glass gets darker towards the rim, a lamp with a beam dazzles only inside of it
      L += g * k; }
  }
  return applyAerial(L, uCamPos + rd * h.t);
}
/** how far a picture of the hit taken along v may stand for what a ray along d sees there (0-1): varnished wood shines where one looks along it and is brown from the front. The unevenness of its gloss is measured against all it sends back, in even light. Nor may the picture show it much more squeezed than the ray does, which is way metres long, counted from the eye. Panes and lamps are left out, a picture knows them best */
float rtAlike(RtHit h, vec3 v, vec3 d, float way) {
  if (h.mat < 0) return 1.; uvec4 A, B; rtRead(uint(h.mat), 0, A, B); if ((A.w & 32u) != 0u || unpackHalf2x16(B.y).y >= 0.) return 1.;
  vec2 a = unpackHalf2x16(A.y); float r = max(a.y, MIN_ROUGH), m = unpackHalf2x16(A.z).x, alb = luma(vec3(unpackHalf2x16(A.x), a.x) * h.tint), f = mix(float(A.w >> 16u & 255u) * (.08 / 255.), alb, m), c = clamp(-dot(h.n, normalize(v)), 0., 1.), k = min(abs(dot(h.n, d)), 1.); vec2 x = envBRDF(c, r), y = envBRDF(k, r);
  return (1. - smoothstep(.05, .2, .5 * (abs(f * (x.x - y.x) + x.y - y.y) + float(A.w >> 24u) / 255. * abs(pow5(1. - c) - pow5(1. - k))) / (alb * (1. - m) + .5 * (f * y.x + y.y) + .05))) * (1. - smoothstep(1.3, 2., length(v) * k / max(c * way, 1e-4)));
}
#ifndef RT_NO_VOLUME
/** The other floors have no stairs in the hierarchy: a ray that starts inside of the floor the camera is on and leaves its height through a stairwell would go on to the sky. How far it is to there, RT_FAR = the ray does not get there. After rtTrace(), t = its way; upwards not where the ceiling is taken off */
float rtExit(vec3 ro, vec3 rd, float t) {
  int l = int(uRtRoom.w); if (l < 0 || l > uHouseAt.z || uRtLevel[l].z < 0. || (rd.y > 0. && uRtLevel[l].y > .5)) return RT_FAR;
  float e = max(((rd.y > 0. ? (l < 11 ? uRtLevel[l + 1].x : 1e5) : uRtLevel[l].x - .05) - ro.y) / (abs(rd.y) < 1e-5 ? 1e-5 : rd.y), 0.); return e < min(t, rtPane) ? e : RT_FAR; }
/** what comes from there (radiance): the mean of all that a surface in the opening would get which looks along the ray */
vec3 rtBeyond(vec3 p, vec3 rd) { int l = int(uRtRoom.w); rtDay = 1.; return rtVolume(vec3(p.x, p.y - uRtLevel[l].x, p.z), rd, l, rtDim(0, l)) * INV_PI; }
#endif
vec3 rtReflect(vec3 ro, vec3 rd, out float dist) {
  RtHit h; vec3 L; if (rtTrace(ro, rd, 900., h)) { dist = h.t; L = rtShade(h, ro, rd); } else { dist = RT_FAR; L = skyRadianceHD(rd); }
  return rtPane < dist ? L * (ro.y < uHouseRise.x ? ${vec(TYPES.retail.t0)} : ${vec(TYPES.facade.t0)}) : L;
}
#endif
`;
