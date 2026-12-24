// Ray tracing in a fragment shader through the hierarchy that the Rust engine builds (engine/crates/rt-wasm). Usage: src/render/README.md "Ray tracing".
//   bool rtTrace(vec3 ro, vec3 rd, float tmax, out RtHit h)   nearest hit; rd has length 1
//   bool rtOccluded(vec3 ro, vec3 rd, float tmax)             is anything but glass in the way?
//   vec3 rtShade(RtHit h, vec3 ro, vec3 rd)                   radiance (kilonits) that arrives from the hit, haze on the way included
//   vec3 rtReflect(vec3 ro, vec3 rd, out float dist)          both together, sky / environment on a miss (dist = RT_FAR)
// Everything a ray visits is one cell = 2 texels of uRtTex; the bit layout is described in cells.rs, the traversal is the same as in trace.rs.
import * as THREE from 'three';
import { G } from '../render/globals.js';
import { SKY, SKY_HD } from '../render/sky.js';
import { BRDF } from '../render/glsl/brdf.glsl.js';
import { GLASS_FAR, TYPES } from '../render/glsl/glass_optics.glsl.js';

const one = (data, format, type, internal) => { const t = new THREE.DataTexture(data, 1, 1, format, type); if (internal) t.internalFormat = internal; t.needsUpdate = true; return t; };
const layer = () => { const t = new THREE.DataArrayTexture(new Uint8Array(4), 1, 1, 1); t.needsUpdate = true; return t; };

export const rtUniforms = {
  uRtTex: { value: one(new Uint32Array(4), THREE.RGBAIntegerFormat, THREE.UnsignedIntType, 'RGBA32UI') },
  uRtGround: { value: one(new Uint16Array(4), THREE.RGBAFormat, THREE.HalfFloatType) }, // ground from above, lit (ground.js)
  uRtHeight: { value: one(new Uint16Array(1), THREE.RedFormat, THREE.HalfFloatType) },  // its height (m)
  uRtPar: { value: new THREE.Vector4(0, 0, 0, 0) },       // x cells a ray may read (0 = no scene: always the environment), y first row of the second half, z w where to start: static hierarchy, top level
  uRtGrid: { value: new THREE.Vector4(0, 0, 0, 1) },      // grid of the static hierarchy: origin, units per metre
  uRtGroundXf: { value: new THREE.Vector4(1, 1, 0, 0) },  // uv = p.xz * xy + zw
  uRtGroundPar: { value: new THREE.Vector4(0, 0, 1, 0) }, // x lowest, y highest point (m), z texel (m), w 1 = present
  // lamp maps of the material system (mat_light.js); index.js keeps the values up to date
  uOutTex: { value: one(new Uint8Array([0, 0, 0, 255]), THREE.RGBAFormat, THREE.UnsignedByteType) }, uOutXf: { value: new THREE.Vector4(0, 0, .5, .5) }, uOutCol: { value: [new THREE.Vector3(), new THREE.Vector3(), new THREE.Vector3()] },
  uCeil: { value: layer() }, uCeilXf: { value: new THREE.Vector4(0, 0, .5, .5) }, uCeilTexel: { value: 1 }, uCeilOn: { value: new Float32Array(12) },
};
for (const k of ['uSkySun', 'uSkyLut', 'uSkyPano', 'uSkyPar', 'uNightZen', 'uNightHor', 'uGroundGlow']) rtUniforms[k] = G[k]; // for SKY_HD

const vec = a => `vec3(${a.map(v => v.toFixed(4)).join(', ')})`;
export const RT = /* glsl */`${SKY}${SKY_HD}${GLASS_FAR}${BRDF}
#ifndef RT_GLSL
#define RT_GLSL
#define RT_FAR 1e5
#define RT_NONE 0xffffffffu
#define RT_STACK 28
#define RT_CROWN .6 // ambient light that reaches a leaf between the others
uniform highp usampler2D uRtTex; uniform highp sampler2D uRtGround, uRtHeight;
uniform vec4 uRtPar, uRtGrid, uRtGroundXf, uRtGroundPar;
#ifndef INTERIOR
uniform highp sampler2DArray uCeil; uniform vec4 uCeilXf; uniform float uCeilTexel, uCeilOn[12];
#endif
#ifndef U_OUT
uniform sampler2D uOutTex; uniform vec4 uOutXf; uniform vec3 uOutCol[3];
#endif
#ifdef RT_COUNT
ivec4 rtCount = ivec4(0); // nodes, pairs, instances, longest stack
#endif
float rtPane = RT_FAR; // where the last ray left the building through a pane, seen from inside

/** mat = row of the material table, -1 = ground; office = aOffice word (bit 15 = inside the building); inst = cell of the instance record or -1; seed = 0..1, stable per quad */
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
/** leaves: holes in the coarse crowns, fixed to the plant. g = place in the grid, k = units per metre */
bool rtHole(vec3 g, float k) { uint big = pcg3(uvec3(g / (k * .42))).x >> 24u, leaf = pcg3(uvec3(g / (k * .1)) + 77u).x >> 24u; return leaf < 50u + (big >> 1u); }

/** nearest hit before best (any: the first one found, glass ignored): pair cell * 2 + triangle, instance cell, weights of corners 2 and 3 */
bool rtWalk(vec3 ro, vec3 rd, bool any, inout float best, out uint prim, out uint inst, out vec2 wt) {
  uint stack[RT_STACK], at = 0u, now = RT_NONE; int sp = 0, level = -1, cap = int(uRtPar.x);
  prim = RT_NONE; inst = RT_NONE; wt = vec2(0.);
  if (uRtPar.z > 0.) stack[sp++] = uint(uRtPar.z);
  if (uRtPar.w > 0.) stack[sp++] = uint(uRtPar.w);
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
      vec3 p = vec3(E.y, ca, E.x), q = vec3(E.zw, -ca); vec2 det = vec2(p.x + p.y + p.z, q.x + q.y + q.z), sg = vec2(1.); uint fl = B.z >> 28u; // flags of cells.rs: 2 two-sided, 4 leaves, 8 glass
      if ((fl & 2u) != 0u) sg = vec2(det.x < 0. ? -1. : 1., det.y < 0. ? -1. : 1.);
      vec2 low = vec2(min3(p * sg.x), min3(q * sg.y)), t = vec2(dot(p, W.xyz), dot(q, W.xzw)) / det; det *= sg;
      bvec2 hit = bvec2(det.x > 0. && low.x >= -1e-6 * det.x && t.x > 0. && t.x < best, det.y > 0. && low.y >= -1e-6 * det.y && t.y > 0. && t.y < best);
      if ((fl & 8u) != 0u) { // panes are seen from outside only; from inside the ray goes on and rtReflect() tints it
        if (any) hit = bvec2(false); else { if (det.x < 0. && t.x > 0. && max3(p) <= 0.) rtPane = min(rtPane, t.x); if (det.y < 0. && t.y > 0. && max3(q) <= 0.) rtPane = min(rtPane, t.y); } }
      if (hit.x || hit.y) {
        bool two = hit.y && !(hit.x && t.x <= t.y); float s = two ? t.y : t.x;
        if (!((fl & 4u) != 0u && rtHole(r.o + d * s, 1. / length(r.w)))) {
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
/** the ground as a height field: shortens t and returns true if the ray meets it first */
bool rtGroundHit(vec3 ro, vec3 rd, inout float t) {
  if (uRtGroundPar.w < .5) return false;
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

bool rtTrace(vec3 ro, vec3 rd, float tmax, out RtHit h) {
  h = RtHit(tmax, vec3(0., 1., 0.), vec3(1.), 1., vec2(0.), -1, 0, -1, -1, 0.); rtPane = RT_FAR; if (uRtPar.x < 1.) return false;
  float t = tmax; bool ground = rtGroundHit(ro, rd, t); uint prim, inst; vec2 wt;
  if (rtWalk(ro, rd, false, t, prim, inst, wt)) {
    uint c = prim >> 1u; uvec4 A, B, C, D; rtRead(c, 0, A, B); rtRead(c, int(uRtPar.y), C, D); bool two = (prim & 1u) != 0u; uint meta = rtNibbles(B);
    mat3x4 P = mat3x4(vec4(A & 0xfffffu), vec4(B & 0xfffffu), vec4(A >> 20u | (B >> 8u & 0xff000u))); vec3 a = vec4(1., 0., 0., 0.) * P, e = (two ? vec4(0., 0., 1., 0.) : vec4(0., 1., 0., 0.)) * P - a, f = (two ? vec4(0., 0., 0., 1.) : vec4(0., 0., 1., 0.)) * P - a, n = cross(e, f);
    if (inst != RT_NONE) { uvec4 I, J; rtRead(inst, 0, I, J); vec2 r = uintBitsToFloat(I.xy); n = vec3(r.x * n.x - r.y * n.z, n.y * length(r), r.y * n.x + r.x * n.z); }
    n = normalize(n); uvec3 k = two ? uvec3(C.x, C.z, C.w) : C.xyz, w = two ? uvec3(D.x, D.z, D.w) : D.xyz; vec3 q = vec3(1. - wt.x - wt.y, wt);
    vec4 tint = (vec4(uvec4(k.x) >> uvec4(0u, 8u, 16u, 24u) & 255u) * q.x + vec4(uvec4(k.y) >> uvec4(0u, 8u, 16u, 24u) & 255u) * q.y + vec4(uvec4(k.z) >> uvec4(0u, 8u, 16u, 24u) & 255u) * q.z) / 255.;
    vec2 uv = vec2(uvec2(w.x, w.x >> 14u) & 16383u) * q.x + vec2(uvec2(w.y, w.y >> 14u) & 16383u) * q.y + vec2(uvec2(w.z, w.z >> 14u) & 16383u) * q.z;
    h = RtHit(t, dot(n, rd) > 0. ? -n : n, tint.rgb, tint.a, (meta & 4096u) != 0u ? uv / 8192. - .5 : uv / 64. - 128., int(meta & 511u), int(rtNibbles(D)), int(prim), inst == RT_NONE ? -1 : int(inst), float(pcg3(uvec3(a + .5 * (two ? e : f))).x >> 8u) / 16777216.);
    return true;
  }
  if (ground) h.t = t; return ground;
}
bool rtOccluded(vec3 ro, vec3 rd, float tmax) { if (uRtPar.x < 1.) return false; float t = tmax; uint prim, inst; vec2 wt; return rtGroundHit(ro, rd, t) || rtWalk(ro, rd, true, t, prim, inst, wt); }

/** share of the sun that arrives: one filtered tap in the finest cascade that covers the point */
float rtSun(vec3 p, vec3 n) {
  float nl = dot(n, uSunDir); if (nl <= 0.) return 0.; if (uShadowPar.y <= 0.) return 1.;
  for (int c = 0; c < 4; c++) {
    if (c >= uShadowCount) break; if (uShadowBox[c].z < .5) continue;
    vec3 q = (uShadowMat[c] * vec4(p + (n * 1.6 + uSunDir * .6) * uShadowTexel[c], 1.)).xyz; vec2 a = abs(q.xy - .5);
    if (max(a.x, a.y) < .49 && q.z > 0. && q.z < 1.) return mix(1., textureGrad(uShadowTex, vec4(q.xy, float(c), q.z), vec2(0.), vec2(0.)), uShadowPar.y);
  }
  return 1.;
}
// The next functions follow uber_light.glsl.js term by term, so that a surface looks the same in the glass as beside it. m = rtLamps(p): lamp map, a = sky visibility
vec4 rtLamps(vec3 p) { return textureLod(uOutTex, p.xz * uOutXf.xy + uOutXf.zw, 0.); }
/** radiance of the lit paving around p */
vec3 rtPaving(vec4 m) { return (skyIrradiance(vec3(0., 1., 0.)) * m.a + uSunE * (max(uSunDir.y, 0.) * mix(.35, .85, m.a)) + uOutCol[0] * (m.r * uLampB.x) + uOutCol[1] * (m.g * uLampB.y) + uOutCol[2] * (m.b * uLampA.z)) * vec3(.21, .2, .185) * INV_PI * mix(1., .45, uWet); }
float rtSkyVis(vec3 p, vec4 m) { return mix(m.a, 1., clamp(max(p.y - 1., 0.) * .02, 0., 1.)); }
/** irradiance from sky and lamps outside */
vec3 rtOutside(vec3 p, vec3 n, vec4 m) {
  float h = max(p.y - 1., 0.); vec3 E = skyIrradiance(n) * mix(1., rtSkyVis(p, m), .5 + .5 * n.y); if (n.y < -.2) E = mix(E, rtPaving(m) * PI, .85 - .85 * smoothstep(-.9, -.2, n.y));
  return E + (uOutCol[0] * (m.r * uLampB.x * exp(-h * .12)) + uOutCol[1] * (m.g * uLampB.y * exp(-h * .3)) + uOutCol[2] * (m.b * uLampA.z * exp(-h * .15))) * max(.45 + .55 * n.y, .25);
}
/** what a surface outside mirrors: sky, or lit paving below the horizon */
vec3 rtMirror(vec3 R, float rough, vec4 m) { vec3 L = envRadiance(R, rough); float w = rough * rough * .5; return R.y < .25 ? mix(L, rtPaving(m), smoothstep(-.02 - w, .02 + w, -R.y)) : L; }
/** light in a room: luminaires of the ceiling map and the mean of everything bounced (table in the first row of uRtTex); dim = lamp dimmer of the office */
vec3 rtInside(vec3 p, vec3 n, int office, int level, out float dim) {
  uvec4 A, B; rtRead(512u + uint(office > 0 ? office : uOfficeCount + level), 0, A, B); vec4 a = vec4(unpackHalf2x16(A.x), unpackHalf2x16(A.y)), b = vec4(unpackHalf2x16(A.z), unpackHalf2x16(A.w));
  dim = office > 0 ? (level == 0 ? uLampB.y : uLampA.x * a.w) : level == 0 ? max(uLampA.y, uLampB.y) : uLampA.y; float H = max(b.w - p.y, .12); vec3 E = (a.rgb + b.rgb * dim) * (1. - .25 * n.y);
  if (uCeilOn[level] > .5) return E + PI * textureLod(uCeil, vec3((p.xz + n.xz * H * .8) * uCeilXf.xy + uCeilXf.zw, level), log2(max(H * 1.15 / uCeilTexel, 1.))).rgb * (.5 + .5 * n.y) * dim;
  return E + uintBitsToFloat(B.x) * vec3(1., .93, .82) * dim * (.55 + .45 * n.y);
}

vec3 rtShade(RtHit h, vec3 ro, vec3 rd) {
  vec3 p = ro + rd * h.t, V = -rd, n = h.n, L; float nv = clamp(dot(n, V), .02, 1.), nl = dot(n, uSunDir), lv = dot(V, uSunDir);
  if (h.mat < 0) { // lit once from above (ground.js), as if it were paper; the pixel covers an ellipse that is stretched along the ray
    float w = uPixelAngle * (length(ro - uCamPos) + h.t); vec2 d = rd.xz / max(length(rd.xz), 1e-4); L = textureGrad(uRtGround, p.xz * uRtGroundXf.xy + uRtGroundXf.zw, vec2(-d.y, d.x) * w * uRtGroundXf.xy, d * (w / max(-rd.y, .02)) * uRtGroundXf.xy).rgb;
    // from this side: rough ground is darker against the sun and shines at low angles
    float rough = mix(.86, .35, uWet), sun = luma(uSunE) * max(nl, 0.) * rtSun(p, n); vec3 F = specAlbedo(vec3(.04), envBRDF(nv, rough));
    L = L * (1. - F) * mix(1., PI * diffuseRough(nv, max(nl, 0.), lv, .7), sun / (sun + luma(skyIrradiance(n)) + 1e-6)) + F * .8 * envRadiance(dominantDir(n, reflect(rd, n), rough), rough);
  } else {
    uvec4 A, B; rtRead(uint(h.mat), 0, A, B); vec2 a = unpackHalf2x16(A.y), b = unpackHalf2x16(A.z), e = unpackHalf2x16(B.y); vec3 alb = vec3(unpackHalf2x16(A.x), a.x) * h.tint; float rough = max(a.y, MIN_ROUGH), metal = b.x, trans = b.y; uint fl = A.w;
    int level = 0; float dim = 1., jit = .5; bool in_ = (h.office & 32768) != 0, leaf = (fl & 8u) != 0u;
    if (h.inst >= 0) { // words of the instance: paint, level, random number
      uvec4 I, J; rtRead(uint(h.inst), int(uRtPar.y), I, J); level = int(I.z & 15u); jit = float(I.z >> 8u & 255u) / 255.; if ((fl & 256u) != 0u) { alb = vec3(unpackHalf2x16(I.x), unpackHalf2x16(I.y).x) * h.tint; metal = unpackHalf2x16(I.y).y; } }
    if (leaf) alb *= vec3(1.) + (jit - .5) * vec3(.28, .16, .1);
    if ((fl & 32u) != 0u) L = glassFar(p, n, rd, int(fl >> 9u & 3u), h.seed);
    else {
      vec4 m = rtLamps(p); float ao = h.ao * (leaf ? RT_CROWN : 1.), coat = float(fl >> 24u) / 255.; vec3 R0 = reflect(rd, n), R = dominantDir(n, R0, rough), F0 = mix(vec3(float(fl >> 16u & 255u) * (.08 / 255.)), alb, metal), F = specAlbedo(F0, envBRDF(nv, rough)), E, Lr, diff = alb * (1. - metal) * (1. - max3(F));
      if (in_) { E = rtInside(p, n, h.office & 32767, level, dim); Lr = E * (.5 * INV_PI); } else { E = rtOutside(p, n, m); Lr = rough < .7 || metal > .3 ? rtMirror(R, rough, m) : envRadiance(R, rough) * mix(.35, 1., rtSkyVis(p, m)); }
      E *= multiBounceAO(ao, alb); L = diff * E * INV_PI + F * Lr * specOcclusion(nv, ao, rough) * horizonOcclusion(R, n);
      if (!in_) {
        float s = leaf ? rtSun(p + uSunDir * .06, uSunDir) : rtSun(p, n);
        if (leaf) L += pow(max(alb, vec3(.001)), vec3(.72)) * vec3(1.05, 1.1, .55) * (trans * INV_PI) * (uSunE * (s * (clamp(-nl * .75 + .25, 0., 1.) + .9 * pow(max(-lv, 0.), 6.))) + skyIrradiance(-n) * (ao * .7));
        if (nl > 0. && s > 0.) { vec3 H = normalize(V + uSunDir); float r = max(rough * rough, .09); L += uSunE * (nl * s) * (diff * diffuseRough(nv, nl, lv, metal > .5 ? 0. : smoothstep(.55, .95, rough) * .8) + dGGX(max(dot(n, H), 0.), r) * vSmith(nv, nl, r) * fresnelSchlick(F0, max(dot(V, H), 0.))); } }
      if (coat > .01) { float f = coat * (.04 + .96 * pow5(1. - nv)); L = L * (1. - f) + f * (in_ ? Lr : rtMirror(R0, .06, m)); }
    }
    if (e.y >= 0.) { int c = int(e.y + .5); L += vec3(unpackHalf2x16(B.x), e.x) * (c < 4 ? uLampA[c] : uLampB[c - 4]) * (c == 0 ? (in_ ? dim / max(uLampA.x, 1e-3) : 1.) : 1.); }
  }
  return applyAerial(L, uCamPos + rd * h.t);
}
vec3 rtReflect(vec3 ro, vec3 rd, out float dist) {
  RtHit h; vec3 L; if (rtTrace(ro, rd, 900., h)) { dist = h.t; L = rtShade(h, ro, rd); } else { dist = RT_FAR; L = skyRadianceHD(rd); }
  return rtPane < dist ? L * (ro.y < 6.9 ? ${vec(TYPES.retail.t0)} : ${vec(TYPES.facade.t0)}) : L;
}
#endif
`;
