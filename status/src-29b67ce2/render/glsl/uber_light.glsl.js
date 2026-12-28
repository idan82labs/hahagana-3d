// Lighting of the uber shader: sun, sky, baked transfer maps / irradiance volume, analytic interiors, outdoor lamp map, emission.
// Radiance in kilonits, irradiance in kilolux. CONTRACT.md section 6.
import { BALCONY } from './balcony.glsl.js'; import { HOUSE, WELLS } from './house.glsl.js';
import { snug } from '../../core/quality.js'; // phones with little room: the maps are half as large there (mat_maps.js), layer 12 as well
/** the glass line of STATUS, for tests; the pages take that of their house, uHouseBay.w */ export const GLASS_LINE = .157;
/** the table of the rooms, for vertices and pixels */
export const UBER_ROOMS = /* glsl */`
/** per office / per level: windows, room box, bounce light, floor outline (layout in mat_light.js); four lines per row behind the materials */
vec4 od(int k, int row) { return texelFetch(uMatTex, ivec2(k & 7, OFF_ROW + row * 4 + (k >> 3)), 0); }
/** the office behind this place of the facade (plan point; row = uOfficeCount + level), 0 = none or far from the facade. Parts of the facade are the same on many floors and belong to no office, but the lamps of that room light them */
int officeBehind(vec2 p, int row) {
  vec4 h = od(12, row), q; int n = int(h.x + .5), m = int(h.y + .5), at = 13 + (n + 1) / 2; if (m == 0) return 0; q = od(at, row); if (all(greaterThan(vec4(p, q.zw), vec4(q.xy, p)))) return 0; // deep inside
  q = od(13, row); vec2 a = q.xy, first = a; float best = 1., s = 0., here = -1.;
  for (int i = 1; i <= 36; i++) { if (i > n) break; if ((i & 1) == 0 && i < n) q = od(13 + i / 2, row); vec2 b = i == n ? first : (i & 1) == 0 ? q.xy : q.zw, e = b - a, w = p - a; float l = max(length(e), 1e-4), t = clamp(dot(w, e) / (l * l), 0., 1.), d = distance(w, e * t); if (d < best) { best = d; here = s + t * l; } s += l; a = b; }
  if (here < 0.) return 0; float key = floor(here * 100.) * 256. + 255., r = 0.;
  for (int k = 0; k < m; k += 4) { q = od(at + 1 + k / 4, row); vec4 c = q * vec4(lessThanEqual(q, vec4(key))); r = max(r, max(max(c.x, c.y), max(c.z, c.w))); if (q.w > key) break; }
  return int(mod(r, 256.));
}
`;
/** where a plan point lies; the prepass needs it too */
export const UBER_OUTLINE = /* glsl */`${UBER_ROOMS}
/** signed distance (m) of a plan point to the enclosed outline of the level, > 0 inside; only needed by triangles that cross the glass line */
float outlineDistance(vec2 p, int row) {
  int n = int(od(12, row).x + .5); float d = 1e9; bool in_ = false; vec4 q = od(13 + (n - 1) / 2, row); vec2 a = ((n - 1) & 1) == 0 ? q.xy : q.zw;
  for (int i = 0; i < 36; i++) { if (i >= n) break; q = od(13 + i / 2, row); vec2 b = (i & 1) == 0 ? q.xy : q.zw, e = a - b, w = p - b; d = min(d, dot(w - e * clamp(dot(w, e) / dot(e, e), 0., 1.), w - e * clamp(dot(w, e) / dot(e, e), 0., 1.))); bvec3 c = bvec3(p.y >= b.y, p.y < a.y, e.x * w.y > e.y * w.x); if (all(c) || all(not(c))) in_ = !in_; a = b; }
  return in_ ? sqrt(d) : -sqrt(d);
}
`;

export const FIELD_E3 = /* glsl */`/** fieldE() for three colours at once, each with its own direction: never negative, so the side that turns away from the window keeps the light of walls and ceiling.
 *  Against 40 points of a storey traced with many rays, six sides each: mean error 14 % by day, 10 % under the lamps (c0 + c1 n, cut at zero: 33 and 19 %); .55 where Hazel has .5: the dark side comes out 1.1 times too bright instead of 1.25 */
vec3 fieldE3(vec4 r, vec4 g, vec4 b, vec3 n) {
  vec3 c0 = max(vec3(r.x, g.x, b.x), 1e-5), k = max(vec3(length(r.yzw), length(g.yzw), length(b.yzw)), 1e-6), q = min(.55 * k / c0, .95), p = 1. + 2. * q, a = (1. - q) / (1. + q);
  return c0 * (a + (1. - a) * (p + 1.) * pow(max(.5 + .5 * vec3(dot(r.yzw, n), dot(g.yzw, n), dot(b.yzw, n)) / k, 1e-4), p));
}
`;

export const UBER_LIGHT = /* glsl */`${HOUSE}
uniform vec4 uGlassT;              // rgb transmittance of the facade glazing (sun and sky entering the rooms), a = share of the facade that is glass
// ---- outdoor lamp map (computed once in mat_light.js): r street lamps, g shop-front spill, b facade LED, a sky visibility next to the building mass
uniform sampler2D uOutTex; uniform vec4 uOutXf; uniform vec3 uOutCol[3];
#ifdef INTERIOR
uniform sampler2DArray uCeil;      // emitted radiance of the ceiling luminaires seen from below, one layer per level, box-filtered mips
uniform vec4 uCeilXf;              // uv = xz * xy + zw, texel size in uCeilTexel
uniform float uCeilTexel;
uniform vec4 uWallXf[12]; // places of the wall maps in layer 5 b of uMapArr, one per storey (storeys with the same plan share one), x 0: none
uniform vec4 uHouseWell[${WELLS}]; // boxes of the stairwells
uniform float uCeilOn[12], uLevelOpen[12]; // open: 1 = ceiling taken off (cutaway, exploded view), daylight enters from above
#endif
#ifdef LIGHTMAP
in vec2 vUv1; uniform highp sampler2DArray uLmTex; uniform vec4 uLm; uniform vec4 uLmScale[8]; uniform vec3 uLmTint[4]; // uLm: x layout variants with a map (1 A, 2 B, 3 both), y first layer of this level in uLmTex, z layers from A to B, w 1: map A holds the shade of the furniture too
bool mapped() { return (int(uLm.x + .5) & (vInst.z > .5 ? 2 : 1)) != 0 && vUv1.x < .9999; }
#endif
#ifdef VOLUME
in vec4 vVolR, vVolG, vVolB;       // SH-L1 irradiance (constant, world x y z) from the baked volume; vVolR.x < -1: no volume here
${FIELD_E3}#endif

/** irradiance on a surface facing n from a field of light with the mean c.x and the direction c.yzw (SH-L1): one beam gives almost its cosine, even light stays even (after Hazel, Geomerics) */
float fieldE(vec4 c, vec3 n) { float k = length(c.yzw), q = min(k / max(2. * c.x, 1e-6), .95), p = 1. + 2. * q, a = (1. - q) / (1. + q); return c.x * (a + (1. - a) * (p + 1.) * pow(max(.5 + .5 * dot(c.yzw, n) / max(k, 1e-6), 1e-4), p)); }
#if defined(LIGHTMAP) && defined(INTERIOR)
uniform vec4 uDirXf, uDirTl, uVolH; uniform float uVolLevel[12]; uniform vec2 uVolZ[12]; // origin.xy and 1 / step of the probes · nx, ny, tiles per row, 1 = there are probes
/** where the light in front of a surface comes from: c1 / c0 of the baked probes for daylight (kind 0) or lamps (1). Layer 11 of uMapArr (and 12, where one is too small), one tile per kind, storey and height */
vec3 probeTile(float t, vec2 c) { vec2 q = vec2(mod(t, uDirTl.z), floor(t / uDirTl.z)); float n = floor(MAP.y / uDirTl.y), k = floor(q.y / n); q.y -= k * n; return textureLod(uMapArr, vec3((q * uDirTl.xy + c) / MAP, 11. + ${snug ? '2. * ' : ''}k), 0.).rgb; }
vec3 probeDir(vec3 p, float l, float kind) {
  vec2 c = clamp((vec2(p.x, -p.z) - uDirXf.xy) * uDirXf.z, vec2(0.), uDirTl.xy - 1.) + .5; float h = clamp((p.y - uVolZ[vIds.z].x) * uVolZ[vIds.z].y, 0., uVolH.z - 1.), h0 = floor(h), t = kind * uVolH.w + l * uVolH.z + h0;
  vec3 a = probeTile(t, c); if (h - h0 > .02) a = mix(a, probeTile(t + 1., c), h - h0); return a * 3.2 - 1.6;
}
/** light on the bumped normal against light on the plain one. The probe also sees what the surface itself throws back into the room: that half comes from behind and is taken out (refl = its albedo) */
float relief(vec3 r, vec3 n, vec3 ng, float refl) { float w = clamp(.5 * refl * (1. + dot(r, ng)), 0., .6); vec4 c = vec4(1. - w, r + w * ng); return clamp(fieldE(c, n) / max(fieldE(c, ng), .02), .2, 2.5); }
/** x daylight, y lamps; -1: no probes here */
vec2 reliefOf(Surf s) {
  float l = uDirTl.w > .5 && vIds.z >= 0 ? uVolLevel[vIds.z] : -1.; if (l < -.5) return vec2(-1.);
  vec3 p = vLoc + s.Ng * .4; float a = min(luma(s.alb), .85); return vec2(relief(probeDir(p, l, 0.), s.N, s.Ng, a), relief(probeDir(p, l, 1.), s.N, s.Ng, a));
}
#endif

/** coverage of a blurred ray footprint of radius r on [0, L] */
float softBox(float x, float L, float r) { return clamp((min(x, L - x)) / r * .5 + .5, 0., 1.); }
vec3 lobeRadiance(vec3 d) { vec4 w = vec4(max(d.x, 0.), max(-d.z, 0.), max(-d.x, 0.), max(d.z, 0.)); w *= w; w /= max(w.x + w.y + w.z + w.w, 1e-4); return uSkyLow[0] * w.x + uSkyLow[1] * w.y + uSkyLow[2] * w.z + uSkyLow[3] * w.w; }

${UBER_OUTLINE}int gRoom; float gDim; // the office whose lamps light this place, and their level: its own, for parts of the facade the one behind them
/** colour of the lamps in this office against their row in the material table, luminance 1 (colour temperature per office, mat_light.js) */
vec3 lampTint() { return gRoom > 0 ? od(12, gRoom).rgb : vec3(1.); }

#ifdef INTERIOR
void lampRoom(vec3 Ng) {
#ifndef INSTANCED
  if (vIds.x == 0 && vIds.z >= 0 && vIds.z != uHouseAt.x && vIds.z <= uHouseAt.z) { vec3 q = vLoc + Ng * .12; int o = officeBehind(vec2(q.x, -q.z), uOfficeCount + vIds.z); if (o > 0) { gRoom = o; gDim = od(10, o).a; } }
#endif
}
/** level of the lamps that light this place */
float lampLevel() { return gRoom > 0 ? (vIds.z == uHouseAt.x ? uLampB.y : uLampA.x * gDim) : max(uLampA.y, vIds.z == uHouseAt.x ? uLampB.y : 0.); }
vec3 edgeF(vec3 a, vec3 b) { float x = dot(a, b), y = abs(x), v = (.8543985 + (.4965155 + .0145206 * y) * y) / (3.417594 + (4.1616724 + y) * y); return cross(a, b) * (x > 0. ? v : .5 * inversesqrt(max(1. - x * x, 1e-7)) - v); }


struct Room { vec3 E; vec3 L; };   // irradiance on the surface, radiance arriving from the reflection direction
float gWide = 0.; bool gFan = false; vec3 gV, gNg, gFrom = vec3(-1.); // set by shade(): irradiance from the side of the mirror direction out of the probes, < 0 unknown (last of the list); share of the lamps that comes from lampSheen() instead of the mirror direction; one of several taps across brushed metal; direction to the eye, face normal
/** how far the light of a ceiling lamp can come from, seen from above: the way (m) from xz along d until an opaque wall stands in it, at most far. An edge that the ray only grazes takes its part, by the width of the
 *  lobe (metres per metre). Only for what lies between the offices: these have their own box */
float clearWay(vec2 xz, vec2 d, int lv, float far, float wide) {
  vec4 f = uWallXf[lv]; if (f.x <= 0. || lv > uHouseAt.z) return far; float e = .35 / (f.x * MAP.x), t = 0., end = far, w = 8. * (1. - textureLod(uMapArr, vec3(xz * f.xy + f.zw, 5.), 0.).b);
  for (int i = 0; i < 18; i++) {
    t += max(w, 1.5 * e); if (t >= end) break; float v = 8. * (1. - textureLod(uMapArr, vec3((xz + d * t) * f.xy + f.zw, 5.), 0.).b); if (v < e && v <= w) return min(end, t);
    if (v < w) { float k = clamp(v / (t * wide), 0., 1.); end = min(end, mix(t, far, k * k * (3. - 2. * k))); } w = v; }
  return end;
}
/** luminaires in a matt upright face. Below the ceiling the mirror direction is useless: the place where it meets the ceiling jumps by metres with every bump of the paint, and the wall gets blotches. So three places on
 *  the ceiling follow from the face alone, 1, 1.9 and 3.7 times as far from the wall as the ceiling is above the point, and the lobe only weighs them. Places, widths and weights are tuned against the exact integral for lamps of all
 *  kinds: a fifth off, no bands along the height. Divided by the split-sum scale that shade() multiplies with */
vec3 lampSheen(vec3 p, vec3 n, float rough, float H, vec4 bb, float level, bool common_) {
  float a = rough * rough, a2 = a * a, nv = max(dot(gV, gNg), .05); vec3 r0 = 2. * nv * gNg - gV; vec2 f = normalize(gNg.xz + 1e-4), g = normalize(normalize(r0.xz + f * 1e-3) + f); vec3 sum = vec3(0.); float way = common_ ? clearWay(p.xz + f * .2, g, int(level), 4. * H, .5) : 1e4;
  for (int i = 0; i < 3; i++) {
    vec4 q = i == 0 ? vec4(.6977, .7164, .974, 1.477) : i == 1 ? vec4(.8887, .4585, 1.938, .569) : vec4(.9651, .2618, 3.686, .344); vec3 l = vec3(g.x * q.x, q.y, g.y * q.x); float r = (q.z * .93 + .47) * H; // cosine and sine of the elevation, distance from the wall, weight
    float nl = dot(l, n) * .75 + .02; if (nl <= 0.) continue; float nh = clamp(dot(normalize(l + gV), n), 0., 1.), d = (nh * a2 - nh) * nh + 1., vis = .5 / (nl * sqrt(nv * nv * (1. - a2) + a2) + nv * sqrt(nl * nl * (1. - a2) + a2));
    vec2 h = p.xz + g * (q.z * H); sum += textureLod(uCeil, vec3(h * uCeilXf.xy + uCeilXf.zw, level), log2(max(r / uCeilTexel, 1.))).rgb * (clamp((way - q.z * H) / r + .5, 0., 1.) * a2 / (PI * d * d) * vis * nl * q.w * softBox(h.x - bb.x, bb.z - bb.x, r) * softBox(-h.y - bb.y, bb.w - bb.y, r)); }
  return sum * max(1.15 * rough - .27, .12) / max(envBRDF(nv, rough).x, .1);
}
/** stairwells (building frame, x and -z, the same on every storey) have no window */
bool inStairs(vec2 q) { for (int i = 0; i < ${WELLS}; i++) { vec4 b = uHouseWell[i]; if (q.x > b.x && q.x < b.z && q.y > b.y && q.y < b.w) return true; } return false; }
/** what stands in a window when one looks out at a flat angle: up to 9 m high and some 55 m away trees and houses instead of the sky L, as in the panes (mirrorEnv in glass_shade.glsl.js), here as their mean. r = mirror direction.
 *  Their share is fitted to the integral over the GGX lobe (.03 off on average): upright faces (up = 0) see them as a band, on a level top the horizon cuts a wide lobe, and what is left of it lies higher. Without it every polished top in the lobby is light blue */
vec3 viewOut(vec3 L, vec3 r, float up, float rough) {
  float S = (9. - vW.y) / 55.; if (S <= 0.) return L; // from the third floor on they stay below the eye
  float h = max(length(r.xz), 1e-3), y = r.y / h + (vW.y + 1.) / 55., a = max(rough * rough, 1e-4), w = .02 + 2.4 * a, k = smoothstep(-w, w, 10. / 55. + a * up - y) * mix(1., min(.25 * S / a, 1.) * smoothstep(-w, 0., y), up) - (1. - up) * smoothstep(-w, w, -y); if (k < .003) return L; // y: slope above their foot
  vec3 E = skyIrradiance(normalize(vec3(-r.x, .15, -r.z))) + uSunE * (max(-dot(uSunDir.xz, r.xz) / h, 0.) * .5); return mix(L, E * vec3(.2, .195, .155) * INV_PI + uLampB.x * vec3(.0054, .0042, .0027), k);
}
/** analytic room: window panes as area lights, ceiling luminaires from the lamp map, average inter-reflection. bakedE < 0: also compute diffuse */
Room roomLight(vec3 p, vec3 n, vec3 R, float rough, bool needE, vec3 knownE) {
  int level = max(vIds.z, 0), row = gRoom > 0 ? gRoom : uOfficeCount + level; vec4 h = od(0, row); if (h.y < 1.) { row = uOfficeCount + level; h = od(0, row); } bool common_ = row >= uOfficeCount, well = common_ && inStairs(vec2(p.x, -p.z)); Room o; vec3 dim = lampTint() * lampLevel();
  vec3 ground = max(skyIrradiance(vec3(0., -1., 0.)), vec3(0.)) * INV_PI, E = vec3(0.), W = vec3(0.); float cov = 0., H = max(h.y - p.y, .12); int nw = int(h.x + .5); float open_ = h.w; vec3 Lenv = nw > 0 ? viewOut(envRadiance(R, rough), gFan ? R : reflect(-gV, n), abs(n.y), rough) : vec3(0.);
  for (int i = 0; i < nw; i++) {
    vec4 w = od(1 + i, row), q = od(5 + i, row); vec3 A = vec3(w.x, q.x, -w.y), B = vec3(w.z, q.x, -w.w), d = B - A; float len = length(d); d /= len; vec3 wn = vec3(-d.z, 0., d.x); float dp = dot(A - p, wn); if (dp < .02) continue; // outward normal = right of a->b
    vec3 T = uGlassT.rgb * q.z * open_;
    if (needE && !well) { vec3 u = vec3(0., q.y - q.x, 0.), a0 = normalize(A - p), b0 = normalize(B - p), b1 = normalize(B + u - p), a1 = normalize(A + u - p); vec3 F = edgeF(a0, b0) + edgeF(b0, b1) + edgeF(b1, a1) + edgeF(a1, a0); if (dot(F, wn) < 0.) F = -F; float l = length(F), ff = max(l * l + dot(F, n), 0.) / (l + 1.);
      E += T * mix(ground, lobeRadiance(wn), clamp(n.y * .8 + .5, 0., 1.)) * ff * PI; }
    float rn = dot(R, wn); if (rn > .01) { float t = dp / rn; vec3 hit = p + R * t - A; float r = .04 + t * rough * rough * mix(3., 1.5, smoothstep(.5, 1., rough)), c = softBox(dot(hit, d), len, r) * softBox(hit.y, q.y - q.x, r) * (1. - min(.165 * abs(dot(R, d)) / rn, .8)); /* the posts, .225 m deep every 1.36 m, close the view at a flat angle */
      if (common_ && c > .002) { float f = max(length(R.xz), 1e-3), k = f * t; c *= smoothstep(.8, 1., clearWay(p.xz + n.xz * .15, R.xz / f, level, k, max(.4 * rough, .04)) / k); } // washrooms and stores between the offices have the same row as the lift lobby, but its windows are behind walls
      W += T * c * Lenv; cov += c * open_; }
  }
  vec4 l0 = od(10, row), l1 = od(11, row); vec3 bounce = (well ? vec3(0.) : l0.rgb) + l1.rgb * dim; bool ceil_ = uCeilOn[level] > .5;
  if (needE) {
    if (ceil_) { vec2 q = p.xz + n.xz * H * .8; float lod = log2(max(H * 1.15 / uCeilTexel, 1.)); vec2 uv = q * uCeilXf.xy + uCeilXf.zw, tx = exp2(lod) / vec2(textureSize(uCeil, 0).xy) * .5; vec4 c = vec4(0.); // four bilinear taps: smooth pools of light, each with its own direction, so that bumps catch the light of the nearer lamps
      for (int i = 0; i < 4; i++) { vec2 o = i == 0 ? vec2(1., .4) : i == 1 ? vec2(-.4, 1.) : i == 2 ? vec2(-1., -.4) : vec2(.4, -1.), m = n.xz * H * .8 + o * tx / uCeilXf.xy; float k = max(dot(n, normalize(vec3(m.x, H, m.y))), 0.) + .1; c += vec4(textureLod(uCeil, vec3(uv + tx * o, level), lod).rgb, 1.) * k; }
      E += PI * c.rgb / c.a * (.5 + .5 * n.y) * dim; }
    else E += l1.rgb * (l1.a / max(max3(l1.rgb), 1e-6)) * dim * (.55 + .45 * n.y);
    E += bounce * (1. - .25 * n.y); o.E = E;
  } else o.E = knownE;
  vec3 near_ = gFrom.x < 0. ? o.E : gFrom, wall = mix(near_, bounce, .5); if (gFrom.x >= 0.) wall = near_ * (luma(wall) / max(luma(near_), 1e-6)); /* the mean of the common areas holds the daylight of the lift lobby, and an office door has the mean of its office on the side of the corridor too: only its brightness counts, the colour is that of the probes */ wall *= .5 * INV_PI; o.L = wall * (1. - min(cov, 1.)) + W; // what a mirror would see: walls, windows …
  float rod = mix(1., smoothstep(1.2, 2.4, h.y - p.y), gThin); // the lamps lie in one plane here: rods of pendants would find their own lamp and all the others close above themselves. Traced they are as dark as the ceiling
  if (ceil_ && gWide > 0.) o.L += lampSheen(p, n, rough, H, od(9, row), float(level), common_) * dim * (gWide * rod);
  float under = smoothstep(.1, .5, h.y - p.y) * rod; // ducts, rods and beams between or above the lamps do not mirror them
  if (ceil_ && gWide < 1. && under > 0.) { // … and luminaires. In what is polished they stand as streaks, because the lobe is long on the ceiling in the plane of incidence and narrow across it: long thin look-ups, the filter of the graphics
    // card walks along them. A core and its skirt, fitted to the exact integral (roughness .12-.4, rooms of 3 and 7 m, a fifth off); one is enough for a mirror and for the taps of brushed metal
    vec4 bb = od(9, row); vec3 sum = vec3(0.); float a = rough * rough, ry = max(R.y, .03), dull = smoothstep(.4, .5, rough), fl = length(R.xz), way = 1e4;
    if (common_ && !gFan && fl > .05) { vec2 d = R.xz / fl, s = d + vec2(lessThan(abs(d), vec2(1e-4))) * 2e-4, e = max((vec2(bb.x, -bb.w) - p.xz) / s, (vec2(bb.z, -bb.y) - p.xz) / s); way = clearWay(p.xz + n.xz * .15, d, level, clamp(min(e.x, e.y), .1, 45.), max(.4 * rough, .04)); }
    if (dull < 1.) {
      vec3 up = normalize(n - R * dot(n, R) + 1e-4), x = cross(R, up); float nv = clamp(dot(gV, n), .05, 1.); int one = gFan || rough < .06 ? 1 : 0;
      for (int i = 0; i < 2 - one; i++) {
        vec4 c = one > 0 ? vec4(2.436, .388, 1.504, .851) : i == 0 ? vec4(1.607, .515, 1.221, .582) : vec4(3.569, .515, 1.397, .582); float k = one > 0 ? 1. : i == 0 ? .422 : .578, w = c.x * a; w /= 1. + c.y * w; vec3 d1 = R + up * w, d2 = R - up * w;
        k *= clamp((max(d1.y, d2.y) - .03) / max(abs(d1.y - d2.y), 1e-3), 0., 1.); // the part of the lobe above the horizon …
        vec2 A = p.xz + d1.xz * (H / max(d1.y, .03)), D = p.xz + d2.xz * (H / max(d2.y, .03)) - A; D += vec2(lessThan(abs(D), vec2(1e-4))) * 2e-4; vec2 t0 = (vec2(bb.x, -bb.w) - A) / D, t1 = (vec2(bb.z, -bb.y) - A) / D, lo = min(t0, t1), hi = max(t0, t1);
        float l1 = length(A - p.xz), l2 = length(A + D - p.xz), cut = l2 > l1 + 1e-3 ? (way - l1) / (l2 - l1) : step(l1, way), b = max(max(lo.x, lo.y), 0.), in_ = min(min(hi.x, hi.y), min(cut, 1.)) - b; if (k * in_ <= 0.) continue; // … and inside the room
        vec2 q = A + D * (b + in_ * .5), v = (x.xz - R.xz * (x.y / ry)) * (c.z * w * pow(nv, c.w) * H / ry), e = max(abs(v) * .5, vec2(.08));
        sum += textureGrad(uCeil, vec3(q * uCeilXf.xy + uCeilXf.zw, level), D * in_ * uCeilXf.xy, v * uCeilXf.xy).rgb * (k * in_ * softBox(q.x - bb.x, bb.z - bb.x, e.x) * softBox(-q.y - bb.y, bb.w - bb.y, e.y)); }
      sum *= 1. - dull; }
    if (dull > 0. && R.y > .02) { // satin and matt: one round look-up
      float t = H / R.y, r = t * a * mix(3., 2., smoothstep(.55, 1., rough)), e = max(r, .08); vec2 q = p.xz + R.xz * t; // e: the room ends as softly as the lobe is wide
      sum += textureLod(uCeil, vec3(q * uCeilXf.xy + uCeilXf.zw, level), log2(max(r / uCeilTexel, 1.))).rgb * (dull * clamp((way - fl * t) / e + .5, 0., 1.) * softBox(q.x - bb.x, bb.z - bb.x, e) * softBox(-q.y - bb.y, bb.w - bb.y, e)); }
    o.L += sum * dim * ((1. - gWide) * under); }
  return o;
}
#endif

#ifdef LIGHTMAP
/** baked transfer maps -> irradiance. T0 low sky lobes, T1 zenith + sun keys 0-2, T2 sun keys 3-6, T3 lamps + mix of the two daylight colours of the storey (mat_bake.js) */
vec3 lmLamp = vec3(0.); // outside: the part of the lamps in bakedLight(); the gather of rtfx.js leaves them to the map
vec3 bakedLight(vec3 n, vec3 ng, vec3 dim, vec2 rel) { // rel: reliefOf()
  int v = vInst.z > .5 ? 4 : 0; float l = uLm.y + (v > 0 ? uLm.z : 0.); vec4 t0 = texture(uLmTex, vec3(vUv1, l)), t1 = texture(uLmTex, vec3(vUv1, l + 1.)), t2 = texture(uLmTex, vec3(vUv1, l + 2.)), t3 = texture(uLmTex, vec3(vUv1, l + 3.));
  t0 *= t0 * uLmScale[v]; t1 *= t1 * uLmScale[v + 1]; t2 *= t2 * uLmScale[v + 2]; t3.rgb *= t3.rgb * uLmScale[v + 3].rgb;
  if (rel.x > -.5) { vec3 D = uSkyLow[0] * t0.x + uSkyLow[1] * t0.y + uSkyLow[2] * t0.z + uSkyLow[3] * t0.w + uSkyZen * t1.x + uSunE * (dot(t1.yzw, vec3(uSunKeys[0], uSunKeys[1], uSunKeys[2])) + dot(t2, vec4(uSunKeys[3], uSunKeys[4], uSunKeys[5], uSunKeys[6]))); return D * mix(uLmTint[v >> 1], uLmTint[(v >> 1) + 1], t3.a) * rel.x + t3.rgb * dim * rel.y; }
  // no probes: re-aim the four sky lobes at the bumped normal: ratio of cosines towards each lobe centre (17 deg elevation)
  const float c = .956, s = .292; vec4 a = vec4(n.x, -n.z, -n.x, n.z) * c + n.y * s, b = vec4(ng.x, -ng.z, -ng.x, ng.z) * c + ng.y * s; vec4 k = clamp((max(a, 0.) + .15) / (max(b, 0.) + .15), .4, 1.8); float up = clamp((n.y * .5 + .6) / (ng.y * .5 + .6), .6, 1.5);
  vec3 E = uSkyLow[0] * (t0.x * k.x) + uSkyLow[1] * (t0.y * k.y) + uSkyLow[2] * (t0.z * k.z) + uSkyLow[3] * (t0.w * k.w) + uSkyZen * (t1.x * up);
  E += uSunE * (dot(t1.yzw, vec3(uSunKeys[0], uSunKeys[1], uSunKeys[2])) + dot(t2, vec4(uSunKeys[3], uSunKeys[4], uSunKeys[5], uSunKeys[6]))); lmLamp = t3.rgb * dim * mix(1., up, .6); return E * mix(uLmTint[v >> 1], uLmTint[(v >> 1) + 1], t3.a) + lmLamp;
}
vec3 bakedLight(vec3 n, vec3 ng, float dim) { return bakedLight(n, ng, vec3(dim), vec2(-1.)); }
#endif

// ---- things that stand on the floor: top-view heights of the furniture per level (lv 0-10) and of cars, shrubs, benches outside (lv -1), layers 2-5 of uMapArr
uniform vec4 uFurnXf, uSiteXf; uniform float uFurnOn[13]; // uv = xz * xy + zw; levels 0-11, 12 outside
float topHeight(vec2 xz, vec4 xf, int lv, float metres) { vec4 t = textureLod(uMapArr, vec3(xz * xf.xy + xf.zw, lv < 0 ? 5. : float(2 + (lv >> 2))), max(log2(metres * xf.x * MAP.x), 0.)); return 2.55 * (lv < 0 ? t.r : dot(t, vec4(equal(ivec4(lv & 3), ivec4(0, 1, 2, 3))))); }
/** share of the light from above that they take from the floor: a map per storey, worked out for every model (mat_maps.js, shadeStamp), smoothed by a B-spline in four taps; foot: size of a pixel in metres */
float floorShade(vec2 xz, int lv, float foot) {
  vec4 xf = lv < 0 ? uSiteXf : uFurnXf; const vec2 S = MAP; vec2 q = (xz * xf.xy + xf.zw) * S - .5, f = fract(q), i = q - f + .5, f2 = f * f, f3 = f2 * f, w0 = (1. - 3. * f + 3. * f2 - f3) / 6., w1 = (4. - 6. * f2 + 3. * f3) / 6., w3 = f3 / 6., g0 = w0 + w1, g1 = 1. - g0, a = (i - 1. + w1 / g0) / S, b = (i + 1. + w3 / g1) / S;
  float l = lv < 0 ? 5. : float(8 + (lv >> 2)), lod = max(log2(foot * xf.x * MAP.x), 0.); int c = lv < 0 ? 1 : lv & 3;
  return (textureLod(uMapArr, vec3(a, l), lod)[c] * g0.x + textureLod(uMapArr, vec3(b.x, a.y, l), lod)[c] * g1.x) * g0.y + (textureLod(uMapArr, vec3(a.x, b.y, l), lod)[c] * g0.x + textureLod(uMapArr, vec3(b, l), lod)[c] * g1.x) * g1.y;
}
/** the same for an upward surface at height z (tops, seats): three rings of the kernel h^2 / (r^2 + h^2)^2 of a uniform ceiling (or sky) */
float standingShade(vec2 xz, float z, int lv) {
  vec4 xf = lv < 0 ? uSiteXf : uFurnXf; vec3 v = vec3(0.);
  for (int i = 0; i < 4; i++) { vec2 d = vec2(i < 2 ? 1. : -1., (i & 1) == 0 ? 1. : -1.); d += vec2(d.y, -d.x) * .35; 
  #if QUALITY >= 1
    v += vec3(topHeight(xz + d * .21, xf, lv, .45), topHeight(xz + d * .52, xf, lv, 1.05), topHeight(xz + d * 1.25, xf, lv, 2.4)); }
  #else
    v += vec3(topHeight(xz + d * .55, xf, lv, 1.3)); }
  #endif
  return dot(clamp((v * .25 - z) / vec3(.35, .7, .8), 0., 1.), vec3(.25, .42, .33));
}
/** does the mirror ray leaving a floor run into them? Inside, what is lower than 1.35 m counts as a thin layer (desk tops, seats), taller things and everything outside as solid.
    Each of the four texels around the ray decides for itself and only the results are blended: blended heights would let the rim of every tall thing pass for a thin layer, a black contour in the mirror */
float standingBlock(vec2 xz, float z, vec3 R, float rough, int lv) {
  if (R.y < .04) return 0.; vec4 xf = lv < 0 ? uSiteXf : uFurnXf; float b = 0.; vec2 jit = blueNoise2(gl_FragCoord.xy) - .5; int l = lv < 0 ? 5 : 2 + (lv >> 2), c = lv < 0 ? 0 : lv & 3;
  #if QUALITY >= 1
  const int N = 4;
  #else
  const int N = 3;
  #endif
  vec4 bb = lv < 0 ? vec4(-1e4, -1e4, 1e4, 1e4) : od(9, vIds.x > 0 && od(0, vIds.x).y >= 1. ? vIds.x : uOfficeCount + lv); // the map knows no walls: only what stands in the same room and, inside, not far from the place is mirrored
  for (int i = 0; i < N; i++) {
    float h = .28 + .78 / float(N - 1) * float(i), t = (h - z) / R.y, near_ = lv < 0 ? 1. : 1. - smoothstep(1.4, 3.2, t); if (t <= 0. || near_ <= 0.) continue; vec2 w = xz + R.xz * t; if (w.x < bb.x || w.x > bb.z || -w.y < bb.y || -w.y > bb.w) continue;
    vec2 q = ((w + jit * (t * rough * rough * 2.4)) * xf.xy + xf.zw) * MAP - .5, f = fract(q); ivec2 o = ivec2(floor(q)); vec4 v;
    for (int k = 0; k < 4; k++) v[k] = 2.55 * texelFetch(uMapArr, ivec3(clamp(o + ivec2(k & 1, k >> 1), ivec2(0), ivec2(MAP) - 1), l), 0)[c];
    vec4 s = smoothstep(vec4(h - .12), vec4(h), v); if (lv >= 0) s *= max(step(1.35, v), 1. - smoothstep(vec4(h + .18), vec4(h + .4), v));
    b = max(b, near_ * dot(s, vec4((1. - f.x) * (1. - f.y), f.x * (1. - f.y), (1. - f.x) * f.y, f.x * f.y))); }
  return b;
}

vec4 outdoorMap(vec3 p) { return textureLod(uOutTex, p.xz * uOutXf.xy + uOutXf.zw, 0.); }
uniform vec4 uFac[12];             // outline edges of the upper floors a.xy b.xy (B frame, counter-clockwise)
uniform vec4 uFacPar;              // x number of edges, y perimeter (m), z height of the map (m), w top of the solid prism
#if QUALITY >= 1
#define GROUND_SHADE
/** share of the sunlight that the building leaves to the ground at o (plan, B frame): its outline prism stands between there and the sun. r = half the width of the edge of its shade (m), far = how much longer the patch is that a lobe sees, one way and the other */
float sunOnGround(vec2 o, float r, vec2 far) {
  vec2 d = vec2(uSunDir.x, -uSunDir.z); float l = length(d), c = 0.; if (uSunDir.y < .01 || l < .01) return 1.; float up = uSunDir.y / l; d /= l; int n = int(uFacPar.x);
  for (int i = 0; i < 12; i++) {
    if (i >= n) break; vec4 e = uFac[i]; vec2 ab = e.zw - e.xy; float len = length(ab); ab /= len; vec2 nn = vec2(ab.y, -ab.x); float dp = dot(o - e.xy, nn), rn = -dot(d, nn); if (rn < 1e-3 || dp < -r) continue;
    float t = max(dp, 0.) / rn, k = dot(far, nn) / rn, along = dot(d, ab); c += softBox(dot(o - e.xy, ab) + along * t, len, r + abs(dot(far, ab) + along * k)) * clamp((uFacPar.w - up * t) / (up * (r + abs(k))) * .5 + .5, 0., 1.) * smoothstep(-r, 0., dp); }
  return 1. - min(c, 1.); // two faces that share a corner add up to one
}
#endif
/** lit ground seen along R from p (albedo of asphalt and paving); wide = metres of ground per metre of the way */
vec3 groundRadiance(vec3 p, vec3 R, float wide) {
  float down = max(length(vec2(R.y, .5 * wide)), .02), t = clamp(mix(.07, p.y + .02, smoothstep(.2, 1.4, p.y)) / down, 0., 120.); /* low things stand on ground of any height (road -.5, yard -1): it is taken right below them. Without a step, or people and vans would show it as a line */ vec3 q = p + R * t; vec4 m = outdoorMap(q); // a wide lobe that points at the horizon has its ground half way down
  #ifdef GROUND_SHADE
  float sun = mix(.7, .95, m.a) * sunOnGround(vec2(q.x, -q.z), .15 + t * wide, vec2(R.x, -R.z) * (t * wide / down)); // trees and parasols take a little everywhere. Seen at a flat angle the lobe of a matt surface reaches far over the edge of the shade: with a round patch, hair and skin showed that edge as a line
  #else
  float sun = mix(.35, .85, m.a);
  #endif
  vec3 E = skyIrradiance(vec3(0., 1., 0.)) * m.a + uSunE * max(uSunDir.y, 0.) * sun + uOutCol[0] * (m.r * uLampB.x) + uOutCol[1] * (m.g * uLampB.y) + uOutCol[2] * (m.b * uLampA.z); return E * vec3(.21, .2, .185) * INV_PI * mix(1., .45, uWet);
}
#if QUALITY >= 1
#define DECK_SHADE
#endif
${BALCONY}
#if QUALITY >= 1
/** light of lamps outside on a surface facing n, per unit of their light on level ground; k = horizontal parts of the direction it comes from (mat_light.js), w = width of the source: .06 a lamp, more for shop fronts, which one also sees from the side. The last part is what the lit paving throws back */
float lampSide(vec3 n, vec2 k, float w) { float q = n.y + dot(n.xz, k); return (q + sqrt(q * q + w)) / (1. + sqrt(1. + w)) + .1 * (1. - n.y); }
#endif
vec3 rtfxLamp = vec3(0.), lampBehind = vec3(0.); // the part of the lamps in outdoorLight(): the gather of rtfx.js leaves them to their map; the same on the far side of a leaf or a cloth
vec3 thrown = vec3(0.); // sunlight thrown back by the coated facades (glass_caustics.glsl.js), set by shade(). The rays of the gather do not find it, so it goes with the lamps
vec3 lampSum(vec4 m, float hgt, vec3 o) { return uOutCol[0] * (m.r * uLampB.x * exp(-hgt * .12) * o.r) + uOutCol[1] * (m.g * uLampB.y * exp(-hgt * .3) * o.g) + uOutCol[2] * (m.b * uLampA.z * exp(-hgt * .15) * o.b); }
#if QUALITY >= 1
/** light of the sky (E = without the building) on a surface facing n where the building hides the share b of the sky above level ground; h = what it hides from surfaces facing x and z (form factors, mat_light.js). The coated facade gives a quarter back; level ground keeps exactly its share of the map */
vec3 openSky(vec3 E, vec3 n, float b, vec2 h) { float q = n.y * b + dot(h, n.xz); q = .5 * (q + sqrt(q * q + .64 * b * b * (1. - n.y * n.y))); return max(E - skyIrradiance(vec3(0., 1., 0.)) * q * .75, E * .1) * ((1. - b) / (1. - .75 * b)); }
#endif
#ifdef FOLIAGE
vec3 skyBehind; // light of the sky on the far side of a leaf, without what the building hides
#endif
/** sky + lamps for everything outside */
vec3 outdoorLight(vec3 p, vec3 n, float ao, out float skyVis) {
#ifdef PURE_ENV
  skyVis = 1.; return skyIrradiance(n) * ao;
#endif
  vec4 m = outdoorMap(p); float hgt = max(p.y - 1., 0.); skyVis = mix(m.a, 1., clamp(hgt * .02, 0., 1.));
  vec3 E = skyIrradiance(n);
  #ifdef GROUND_SHADE
    #ifndef FOLIAGE
  if (n.y < .9 && uSunE.r > .2)
    #endif
  { // the lower half of that light is ground in the sun. In the shade of the building only the sky lights it: half of what an upright face sees of the ground lies nearer than 1.7 times its height above it
    float h = max(p.y, .3); vec2 at = p.xz + n.xz / max(length(n.xz), .3) * (1.7 * h); vec3 sun = uSunE * max(uSunDir.y, 0.) * vec3(.185, .165, .125) * (.5 - .5 * sunOnGround(vec2(at.x, -at.y), .8 * h + .6, vec2(0.))); // albedo of the far ground in sky/model.js
    E = max(E - sun * (1. - n.y), E * .15);
    #ifdef FOLIAGE
    skyBehind = max(skyBehind - sun * (1. + n.y), skyBehind * .15);
    #endif
  }
  #endif
  #if QUALITY >= 1
  if (skyVis < .985) { // the building hides one side of the sky
    vec2 at = (clamp(p.xz * uOutXf.xy + uOutXf.zw, 0., 1.) * ${snug ? '64. + vec2(256.5, .5)' : '128. + vec2(512.5, .5)'}) / MAP, h = (textureLod(uMapArr, vec3(at, 12.), 0.).rg * 1.5 - .75) * (1. - clamp(hgt * .02, 0., 1.)); E = openSky(E, n, 1. - skyVis, h);
    #ifdef FOLIAGE
    skyBehind = openSky(skyBehind, -n, 1. - skyVis, h);
    #endif
  }
  #else
  E *= mix(1., skyVis, .5 + .5 * n.y);
    #ifdef FOLIAGE
  skyBehind *= mix(1., skyVis, .5 - .5 * n.y);
    #endif
  #endif
  if (n.y < -.2) E = mix(E, groundRadiance(p, normalize(vec3(n.x, min(n.y, -.5), n.z)), .8) * PI, .85 - .85 * smoothstep(-.9, -.2, n.y)); // soffits see the paving below them, not the far soil of the sky model
  E *= ao; vec3 o = vec3(max(.45 + .55 * n.y, .25));
  #if QUALITY >= 1
  if (n.y < .995) { // people, cars, chairs and parasols have a side towards the lamps
    vec2 q = clamp(p.xz * uOutXf.xy + uOutXf.zw, ${snug ? '.002, .998' : '.001, .999'}); vec4 k = (textureLod(uMapArr, vec3(q.x * ${snug ? '256.' : '512.'} / MAP.x, q.y, 12.), 0.) * 6. - 3.) * vec4(vec2(7. / max(7. - p.y, 2.5)), vec2(1. + .35 * clamp(p.y, 0., 4.))); // seen from higher up, lamps and windows stand lower
    float w = .02 + .35 * dot(k.zw, k.zw); o = vec3(lampSide(n, k.xy, .06), lampSide(n, k.zw, w), lampSide(n, k.zw * .45, .2 * w));
    lampBehind = lampSum(m, hgt, vec3(lampSide(-n, k.xy, .06), lampSide(-n, k.zw, w), lampSide(-n, k.zw * .45, .2 * w))) * ao; }
  #endif
  rtfxLamp = (lampSum(m, hgt, o) + thrown) * ao;
  if (uLampA.z > .01) { vec3 B = balconyLight(vLoc, vIds.z, n) * (uLampA.z * ao); // what stands on deck and tables shades them
    if (B.r > 0. && n.y > .3 && uFurnOn[clamp(vIds.z, 0, 11)] > .5) B *= 1. - .8 * (vLoc.y < .06 ? floorShade(vLoc.xz, vIds.z, length(uCamPos - vW) * uPixelAngle) : standingShade(vLoc.xz, vLoc.y + .012, vIds.z)); rtfxLamp += B; }
  #ifdef VOLUME
  if (vInside < .3 && vVolR.x > -1.) { rtfxLamp += fieldE3(vVolR, vVolG, vVolB, n) * ao; lampBehind += fieldE3(vVolR, vVolG, vVolB, -n) * ao; } // lamps of the roof terrace, from the probes
  #endif
  return E + rtfxLamp;
}

// ---- what glossy things outside mirror: the building itself (outline prism with a painted emission map) and the lit ground; everything else is uEnv
                                   // layer 1 of uMapArr: u = perimeter, v = height: r lit offices, g shop fronts (both as square roots), b LED lines + signs, a share of solid wall
uniform vec3 uFacLamp[4];          // radiance of these at 1: offices, shops, light lines (signs are a share of a line in the map, the fourth is free); mat_light.js takes it from the lamp rows of the material table
vec3 outdoorReflection(vec3 p, vec3 R, float rough, float skyVis) {
#ifdef PURE_ENV
  return envRadiance(R, rough);  // checks only: no building, no ground
#endif
  vec3 L = envRadiance(R, rough); float spread = rough * rough; if (R.y < .25) L = mix(L, groundRadiance(p, normalize(vec3(R.x, min(R.y, -.03), R.z)), spread), smoothstep(-.02 - spread * .5, .02 + spread * .5, -R.y));
  int n = int(uFacPar.x); vec2 o = vec2(p.x, -p.z), d = vec2(R.x, -R.z); float u0 = 0., best = 1e9; vec3 F = vec3(0.); float cov = 0., w = .012 + spread * .9; /* half width of the lobe, as a slope */ int hit = -9; bool zero = false; // F premultiplied with cov
  for (int i = 0; i < 12; i++) {
    if (i >= n) break; vec4 e = uFac[i]; vec2 ab = e.zw - e.xy; float len = length(ab); ab /= len; vec2 nn = vec2(ab.y, -ab.x); float dp = dot(o - e.xy, nn), rn = -dot(d, nn);
    if (dp > .02 && rn > -w) { float t = dp / max(rn, .5 * w), r = .05 + t * w, s = dot(o + d * t - e.xy, ab), y = p.y + R.y * t, c = softBox(s, len, r) * clamp(min(uFacPar.w - y, y + .5) / r * .5 + .5, 0., 1.) * smoothstep(-w, w, rn); // a ray along the face: half of its lobe still meets the building. Below its foot (street 0, yard -1) stands the ground: a ray that goes down has met the road long before
      if (c > .003) { float lod = log2(max(max(r / uFacPar.y * MAP.x, t * spread * 1.4 / uFacPar.z * MAP.y), 1.)), /* a texel is .26 m wide and .1 m high: sharp by the width, wide lobes by the height */ e2 = min(exp2(lod) * .5 / MAP.y, .25); vec4 f = textureLod(uMapArr, vec3((u0 + clamp(s, 0., len)) / uFacPar.y, clamp(y / uFacPar.z, e2, 1. - e2), 1.), lod); vec3 wn = vec3(nn.x, 0., -nn.y);
        vec3 glow = f.r * f.r * uFacLamp[0] * uLampA.x + f.g * f.g * uFacLamp[1] * uLampB.y + f.b * uFacLamp[2] * mix(uLampA.w, uLampA.z, clamp((y - (uHouseRise.x - .9)) / r * .5 + .5, 0., 1.)); // signs below, light lines above: no hard limit in y, the relief of the paving would draw it
        vec3 body = mix(envRadiance(reflect(R, wn), .12) * .16, (skyIrradiance(wn) + uSunE * max(dot(wn, uSunDir), 0.) * .8) * .6 * INV_PI, f.a), q = (glow + body) * c;
        if (i == hit + 1 || (zero && i == n - 1)) { F += q; cov += c; if (cov > 1.) { F /= cov; cov = 1.; } } // soft edges of two faces that share a corner add up to one
        else if (t < best) { F = q + F * (1. - c); cov = c + cov * (1. - c); } else { F += q * (1. - cov); cov += c * (1. - cov); }
        best = min(best, t); hit = i; zero = zero || i == 0; } }
    u0 += len;
  }
  return L * (1. - cov) + F;
}

/** f(L, V) of the whole layer stack for one light direction (without the cosine). diff = diffuse albedo after the specular split, base = what coat and sheen leave over */
vec3 brdfDirect(Surf s, vec3 V, vec3 L, float NoV, float NoL, vec3 diff, vec3 ms, vec3 shCol, float base) {
  vec3 H = normalize(V + L); float NoH = clamp(dot(s.N, H), 0., 1.), VoH = clamp(dot(V, H), 0., 1.), a = min(s.rough * s.rough + .0023, 1.), D, Vis; // + apparent size of the sun
  if (s.aniso != 0.) { vec3 T = normalize(s.T - s.N * dot(s.T, s.N)), B = cross(s.N, T); float at = max(a * (1. + s.aniso), .002), abt = max(a * (1. - s.aniso), .002); D = dGGXaniso(NoH, dot(T, H), dot(B, H), at, abt); Vis = vSmithAniso(dot(T, V), dot(B, V), dot(T, L), dot(B, L), NoV, NoL, at, abt); }
  else { D = dGGX(NoH, a); Vis = vSmith(NoV, NoL, a); }
  vec3 f = (diff * (s.sigma > 0. ? diffuseRough(NoV, NoL, dot(L, V), s.sigma) : INV_PI) + D * Vis * fresnelSchlick(s.F0, VoH) * ms) * base;
  if (s.sheen > 0.) { float r = max(s.rough, .3); f += s.sheen * shCol * dCharlie(NoH, r * r) * vNeubelt(NoV, NoL); }
  if (s.coat > 0.) { float ac = s.coatRough * s.coatRough + .0023, nl = clamp(dot(s.coatN, L), 0., 1.), nv = clamp(dot(s.coatN, V), 1e-3, 1.); f += s.coat * dGGX(clamp(dot(s.coatN, H), 0., 1.), ac) * vSmith(nv, nl, ac) * (s.coatF0 + (1. - s.coatF0) * brdfPow5(1. - VoH)) * nl / max(NoL, .05); }
  return f;
}

#if QUALITY >= 2
#define FAN 6
#elif QUALITY == 1
#define FAN 4
#else
#define FAN 1
#endif
/** brushed metal mirrors a fan of directions across the grain (T): tap i of FAN at equal steps of the GGX slope distribution, xyz direction, w roughness; k = weight (visible facets, masking) */
vec4 fanTap(int i, Surf s, vec3 V, vec3 T, out float k) {
  float a = s.rough * s.rough, at = a * (1. + s.aniso), ab = a * (1. - s.aniso), u = (float(i) + .5) * 2. / float(FAN) - 1., q = inversesqrt(1. - u * u), c = at * min(q * q * q / float(FAN), .45);
  vec3 H = normalize(s.N + T * (at * u * q)), R = reflect(-V, H); float nl = max(dot(s.N, R), 0.); k = max(dot(V, H), 0.) * nl / (nl + sqrt(at * at + (1. - at * at) * nl * nl) + 1e-4); return vec4(R, sqrt(sqrt(ab * ab + c * c)));
}

#if defined(LIGHTMAP) && defined(INTERIOR) && QUALITY >= 1
/** Light maps hold the shade of the furniture as sharp as their texels, about a hand's breadth. The occlusion from the depth buffer is sharper: divided by its own mean over such a texel it
 *  brings back the contact at legs, plinths, pots and skirtings, and the light of the texel as a whole stays as baked */
float contactDetail(vec3 ng, float ssao, float foot) {
  const float SIZE = .11; if (foot * 1.5 > SIZE) return 1.; vec3 T = abs(ng.y) > .9 ? vec3(1., 0., 0.) : normalize(vec3(ng.z, 0., -ng.x)), B = cross(ng, T), nv = mat3(viewMatrix) * ng;
  vec4 c = uViewProj * vec4(vW, 1.), ct = uViewProj * vec4(T * SIZE, 0.), cb = uViewProj * vec4(B * SIZE, 0.); float a = blueNoise(gl_FragCoord.xy, 7) * 1.5708, sum = ssao, n = 1.; vec2 d = vec2(cos(a), sin(a));
  for (int i = 0; i < 4; i++) { vec4 q = c + ct * d.x + cb * d.y; d = vec2(-d.y, d.x); vec2 uv = q.xy / q.w * .5 + .5; if (q.w <= 0. || uv != clamp(uv, 0., 1.)) continue;
    if (dot(octDecode(texelFetch(uSceneNormal, ivec2(uv * uResolution), 0).rg), nv) < .8) continue; sum += textureLod(uAOTex, uv, 0.).r; n += 1.; } // only points on surfaces that face the same way
  return mix(clamp(ssao * n / max(sum, .02), .35, 1.12), 1., smoothstep(SIZE * .3, SIZE * .66, foot));
}
#endif

float rtfxWay = 0., rtfxGoes = 0.; // for main(): way of a dominant mirror image; how much of the pixel is the mirror image of something that drives
/** occlusion together with the light that a surface throws into its own hollows. In the relief of the material that share is smaller than its colour says: yarn and pores let the light in instead of throwing it back */
vec3 bounceAO(Surf s, float large) { return multiBounceAO(s.micro, min(s.alb, vec3(mix(.6, .42, smoothstep(.3, .5, s.sheen))))) * multiBounceAO(large, s.alb); }
vec3 shade(Surf s, vec3 V, float dist) { gRoom = vIds.x; gDim = vInst.x;
  float NoV = clamp(dot(s.N, V), 1e-3, 1.);
#ifndef PURE_ENV
  s.rough = specularAA(s.N, s.rough);
#endif
  vec3 R0 = reflect(-V, s.N), Lo = vec3(0.);
  int taps = 1; vec3 Ta = vec3(0.); if (s.aniso > .05) { taps = FAN; Ta = normalize(s.T - s.N * dot(s.T, s.N)); }
#if QUALITY >= 1 && !defined(FOLIAGE) && !defined(PURE_ENV)
  if (taps > 1 && uRtfxOn.x > 0. && uObj.z < .5 && glBase(s.own.x, s.own.y) > .95 && texelFetch(uRtfx, ivec3(ivec2(gl_FragCoord.xy), 0), 0).a != 0.) taps = 1; // the ray-traced mirror image takes its place
#endif
  vec3 R = dominantDir(s.N, R0, s.rough), Rc = reflect(-V, s.coatN); vec2 ab = envBRDF(NoV, s.rough); vec3 ms = msCompensation(s.F0, ab), Fr = specAlbedo(s.F0, ab), diff = s.alb * (1. - s.metal) * (1. - max3(Fr));
  float sh = s.sheen > 0. ? s.sheen * sheenAlbedo(NoV, max(s.rough, .3)) : 0.; vec3 shCol = sqrt(s.alb); /* what one fibre of the fuzz throws back: light in a cloth meets many of them before it leaves again, which squares it. White fuzz made dark cloth two to three times too light */ float base = 1. - sh;
  float Fc = s.coat > 0. ? s.coat * (s.coatF0 + (1. - s.coatF0) * brdfPow5(1. - clamp(dot(s.coatN, V), 0., 1.))) : 0.; base *= 1. - Fc;
  float ssao = s.ssao, ao = s.ao * ssao, large = s.ao / max(s.micro, .05); vec3 mao = bounceAO(s, large * ssao), bmao = mao, lao = mao; // lao: for the lamps beside the gathered light; bmao: for baked light; the probes stand a metre apart and know nothing of the thing they light
  float fine = 1.; // contact at feet and plinths, finer than the maps and the gathered light can hold
  #ifdef LIGHTMAP
  if (mapped()) { float o = mix(1., ssao, .6); // the maps already contain the large-scale occlusion
  #if defined(INTERIOR) && QUALITY >= 1
    if (uLm.w > .5 && vInst.z < .5) { fine = contactDetail(s.Ng, ssao, dist * uPixelAngle); o = mix(1., ssao, .35); } // and here that of the furniture too
  #endif
    bmao = bounceAO(s, o) * fine; } // what stands there is seldom of the same colour as the floor: no light of its own colour comes back, or black feet get an orange rim on oak
  #endif
  float so = specOcclusion(NoV, ao, s.rough) * horizonOcclusion(R, s.Ng), soc = specOcclusion(NoV, ssao, .1);

  // ---- ambient
  vec3 E, Lr, Lc;
#ifdef FOLIAGE
  skyBehind = max(skyIrradiance(-s.N), vec3(0.)); vec3 roomBehind = vec3(0.); float roomShare = 0.; // light on the far side of the leaf
#endif
#ifdef INTERIOR
  float inside = vInside; if (inside > .004 && inside < .996) { vec3 q = vLoc + s.Ng * .1; inside = smoothstep(-.004, .004, outlineDistance(vec2(q.x, -q.z), uOfficeCount + max(vIds.z, 0)) - uHouseBay.w); }
  bool open_ = inside < .98;
#elif defined(LIGHTMAP)
  bool open_ = !mapped();
#else
  const bool open_ = true;
#endif
  // Every call of a long function stands once in this text: the compilers put the whole of it in at every place, and the one of Direct3D needs more than twice the time for twice the length
  float sv = 1.; vec3 Eo = vec3(0.);
#if QUALITY >= 1 && !defined(PURE_ENV)
  #if defined(INTERIOR) || !defined(LIGHTMAP)
  if (open_)
  #endif
    thrown = facadeGlints(vW, s.N);
#endif
  if (open_) Eo = outdoorLight(vW, s.N, 1., sv);
#ifdef INTERIOR
  if (inside > .02) {
    vec3 Eb = vec3(0.); bool baked = false; lampRoom(s.Ng);
  #ifdef LIGHTMAP
    if (mapped()) { Eb = bakedLight(s.N, s.Ng, lampLevel() * lampTint(), reliefOf(s)); baked = true; }
  #endif
  #ifdef VOLUME
    if (!baked && vVolR.x > -1.) { baked = true; Eb = fieldE3(vVolR, vVolG, vVolB, s.N); }
  #endif
    float shadeF = 0.; int lv = max(vIds.z, 0); bool onFloor = false;
  #ifndef FOLIAGE
    bool stands = uFurnOn[lv] > .5 && s.Ng.y > .3 && vLoc.y < 1.4;
    if (stands) { // an ordinary bake holds the empty floor and the drawn partitions, not the furniture
      onFloor = vLoc.y < .06; shadeF = (onFloor ? floorShade(vLoc.xz, lv, dist * uPixelAngle) : standingShade(vLoc.xz, vLoc.y + .012, lv)) * smoothstep(.3, .75, s.Ng.y); mao = bounceAO(s, large * mix(ssao, 1., shadeF * .5)); }
  #endif
  #ifdef VOLUME
    if (vVolR.x > -1.) gFrom = fieldE3(vVolR, vVolG, vVolB, R); // metal shows the bright floor from below and the dark ceiling above
  #endif
    gV = V; gNg = s.Ng; gFan = taps > 1; gWide = smoothstep(.4, .6, s.rough) * (1. - smoothstep(.4, .75, s.Ng.y)); Room r; r.E = Eb; Lr = Lc = vec3(0.); float ws = 0.; for (int i = 0; i < taps + (s.coat > 0. ? 1 : 0); i++) { bool top = i == taps; float k = 1.; vec4 q = top ? vec4(Rc, s.coatRough) : taps > 1 ? fanTap(i, s, V, Ta, k) : vec4(R, s.rough); // the last turn is the coat of varnish
      if (top) { gWide = 0.; gFan = false;
  #ifdef VOLUME
        if (vVolR.x > -1.) gFrom = fieldE3(vVolR, vVolG, vVolB, Rc);
  #endif
      }
      r = roomLight(vLoc, top ? s.coatN : s.N, q.xyz, q.w, !baked && i == 0, r.E); if (top) Lc = r.L; else { Lr += r.L * k; ws += k; } }
    float hid = shadeF * (onFloor ? .88 : baked ? .7 : .9);
  #ifdef LIGHTMAP
    if (uLm.w > .5 && vInst.z < .5 && mapped()) hid = 0.; // baked with the furniture of the plan
  #endif
    E = r.E * (baked ? bmao : mao) * (1. - hid); Lr /= max(ws, 1e-4); if (s.coat <= 0.) Lc = Lr;
  #ifdef FOLIAGE
    { vec3 b = r.E; // in a room: the light of the room, not of the sky
    #ifdef VOLUME
      if (vVolR.x > -1.) b = fieldE3(vVolR, vVolG, vVolB, -s.N);
    #endif
      roomBehind = b; roomShare = inside; }
  #endif
  #ifndef FOLIAGE
    if (stands && s.Ng.y > .7 && vLoc.y < .3) { vec3 dark = E * .2 * INV_PI; bool c = s.coat > .02; float k = c ? 1. : 1. - smoothstep(.5, .64, s.own.x); /* the material decides, not the texel: a gloss map that crosses a limit shows its clouds as patches */ if (k > 0.) { float b = k * standingBlock(vLoc.xz, vLoc.y, c ? Rc : R, c ? s.coatRough : s.rough, lv); Lr = mix(Lr, dark, b); Lc = mix(Lc, dark, b); } }
  #endif
    float op = uLevelOpen[lv]; if (op > 0.) { op *= mix(.4, 1., smoothstep(0., 3.1, vLoc.y)); // walls hide a part of the sky; the second term is the light of the sunlit floors and walls
      E += (max(skyIrradiance(s.N), vec3(0.)) + uSunE * max(uSunDir.y, 0.) * .07) * (op * (1. - .6 * shadeF)) * mao;
      Lr = mix(Lr, envRadiance(R, s.rough), op * smoothstep(-.1, .4, R.y)); if (s.coat > 0.) Lc = mix(Lc, envRadiance(Rc, s.coatRough), op * smoothstep(-.1, .4, Rc.y)); }
    if (open_) { E = mix(Eo * mao, E, inside); Lr = mix(envRadiance(R, s.rough) * sv, Lr, inside); Lc = mix(envRadiance(Rc, s.coatRough) * sv, Lc, inside); lampBehind *= 1. - inside; }
  } else
#endif
  {
  #if defined(LIGHTMAP) && !defined(INTERIOR)
    if (!open_) { E = (bakedLight(s.N, s.Ng, max(uLampB.x, uLampA.z)) + thrown) * bmao; rtfxLamp = lmLamp + thrown; lao = bmao; } else // the light maps leave out what the facades throw back
  #endif
    { E = Eo * mao; }
    float plain = s.metal > .3 ? 0. : smoothstep(.68, .8, s.own.x); /* matt things do without the image of the building; the material decides, not the texel */ Lr = Lc = vec3(0.); float ws = 0.;
    for (int i = plain < 1. ? 0 : taps; i < taps + (s.coat > .01 ? 1 : 0); i++) { bool top = i == taps; float k = 1.; vec4 q = top ? vec4(Rc, s.coatRough) : taps > 1 ? fanTap(i, s, V, Ta, k) : vec4(R, s.rough); vec3 l = outdoorReflection(vW, q.xyz, q.w, sv); if (top) Lc = l; else { Lr += l * k; ws += k; } } Lr /= max(ws, 1e-4);
    if (plain > 0.) Lr = mix(Lr, envRadiance(R, s.rough) * mix(.35, 1., sv), plain);
  #if !defined(FOLIAGE) && !defined(INSTANCED) && !defined(PURE_ENV)
    int up = vIds.z == uHouseAt.w ? vIds.z : -1; vec3 q0 = up < 0 ? vec3(vW.x, 0., vW.z) : vLoc; // the roof terrace has its own map
    if (uFurnOn[up < 0 ? 12 : up] > .5 && s.Ng.y > .8 && dist < 160. && abs(q0.y) < .3) { float far_ = 1. - smoothstep(120., 160., dist); float sh_ = 1. - .9 * far_ * floorShade(q0.xz, up, dist * uPixelAngle); E *= sh_; rtfxLamp *= sh_; vec3 dark = E * .12 * INV_PI; bool c = s.coat > .02; float k = c ? 1. : 1. - smoothstep(.54, .72, s.own.x); if (k > 0.) { float b = k * standingBlock(q0.xz, max(q0.y, 0.), c ? Rc : R, c ? s.coatRough : s.rough, up) * far_; Lr = mix(Lr, dark, b); Lc = mix(Lc, dark, b); } }
  #endif
  }
  Lr *= so; Lc *= soc; float sunLit = 1.;
#if QUALITY >= 1 && !defined(FOLIAGE) && !defined(PURE_ENV)
  if (uRtfxOn.y + uRtfxOn.z > 0. && uObj.z < .5) { ivec2 p = ivec2(gl_FragCoord.xy); vec4 x = texelFetch(uRtfx, ivec3(p, 2), 0); sunLit = x.x; // ray-traced light (rtfx.js): contact shadow of the sun; what the plain surface gathers takes the place of the maps, bent by the relief
    if (uRtfxOn.y > 0.) { vec4 g = texelFetch(uRtfx, ivec3(p, 1), 0); if (g.a > 0.) { vec3 a, b; glBasis(s.Ng, a, b); vec3 e = g.rgb * clamp(dot(s.N, s.Ng) + dot(x.yz, vec2(dot(s.N, a), dot(s.N, b))), .1, 2.5) * bounceAO(s, mix(1., ssao, .3)) * fine + rtfxLamp * lao;
      Lr *= mix(1., clamp(luma(e) / max(luma(E), 1e-6), .15, 2.), .7 * g.a); E = mix(E, e, g.a); } } }
  if (uRtfxOn.x > 0. && uObj.z < .5) { vec4 t = texelFetch(uRtfx, ivec3(ivec2(gl_FragCoord.xy), 0), 0); if (t.a != 0.) { // ray-traced mirror image of the glossiest layers (rtfx.js); large things already hide each other in it, only the relief of the material is left to do
    float vb = glBase(s.own.x, s.own.y), vc = s.coat > .01 ? glValid(s.own.y) : 0.; Lr = mix(Lr, t.rgb * specOcclusion(NoV, s.micro, s.rough), vb); Lc = mix(Lc, t.rgb, vc);
    vec3 m = (Fr * Lr * vb * base + Fc * Lc * vc), all = m + diff * E * INV_PI * base; float r = min(vb > 0. ? s.rough : 1., vc > 0. ? s.coatRough : 1.), k = luma(m) / max(luma(all), 1e-9); if (t.a < 0.) rtfxGoes = smoothstep(.03, .15, -k * t.a) * mix(1., .9, smoothstep(.1, .3, r)); else if (r < .22 && k > .55) rtfxWay = t.a; } }
#endif
  Lo += (diff * E * INV_PI + Fr * Lr) * base + sh * (1. - Fc) * shCol * E * INV_PI + Fc * Lc;

  // ---- sun (or moon)
  float NoL = dot(s.N, uSunDir), ngl = dot(s.Ng, uSunDir);
#ifdef FOLIAGE
  float shd = ngl != 0. ? sunShadow(vW + uSunDir * .06, uSunDir) : 0.;
  { float back = clamp(-NoL * .75 + .25, 0., 1.), fwd = pow(clamp(dot(V, -uSunDir), 0., 1.), 6.); bool skin = mt(4).z < -1.5; vec3 tc = skin ? s.alb * vec3(1., .45, .3) : pow(max(s.alb, vec3(.001)), vec3(.72)) * vec3(1.05, 1.1, .55), sunB = uSunE, behind = mix(skyBehind * .7, roomBehind, roomShare);
  #ifdef INTERIOR
    sunB *= mix(vec3(1.), uGlassT.rgb, inside * (1. - uLevelOpen[max(vIds.z, 0)] * smoothstep(.1, .4, uSunDir.y)));
  #endif
    Lo += tc * s.trans * INV_PI * (sunB * shd * (back + fwd * .9) + (behind + lampBehind) * (skin ? .2 * ao : ao)); } // the shadow map lets the sun through ears and fingers only (6 cm); sky and lamps do not know how thick a head is
#else
  bool rear = ngl < 0. && s.trans > 0.; float shd = rear || ngl > 0. && NoL > 0. ? sunShadow(rear ? vW + uSunDir * .06 : vW, rear ? uSunDir : s.Ng) : 0., shR = rear ? shd : 0.; shd = rear ? 0. : shd * sunLit;
  if (s.trans > 0.) { // cloth with the light behind it: parasols, flags, curtains glow
    vec3 through = s.alb * sqrt(max(s.alb, vec3(0.))) * (s.trans * INV_PI), sunB = uSunE * (max(-ngl, 0.) * shR), skyB = max(skyIrradiance(-s.Ng), vec3(0.));
  #ifdef INTERIOR
    if (inside > .5) { vec3 q = vLoc - s.Ng * .5; float win = 1. - smoothstep(-.1, .4, outlineDistance(vec2(q.x, -q.z), uOfficeCount + max(vIds.z, 0))); sunB *= uGlassT.rgb; skyB = mix(E * .6, skyB * uGlassT.rgb, win); } // a window right behind it, or the room
  #endif
    Lo += through * (sunB + skyB * (.4 + .6 * ssao) + lampBehind) * base; }
#endif
  if (NoL > 0. && shd > 0.) {
    vec3 Es = uSunE * NoL * shd;
  #ifdef INTERIOR
    Es *= mix(vec3(1.), uGlassT.rgb, inside * (1. - uLevelOpen[max(vIds.z, 0)] * smoothstep(.1, .4, uSunDir.y)));
  #endif
    Lo += brdfDirect(s, V, uSunDir, NoV, NoL, diff, ms, shCol, base) * Es * clamp(NoL + 2. * s.micro * s.micro - 1., 0., 1.); // micro shadowing by the relief
  }
  Lo *= mix(1., s.cavity, .8);
  // ---- emission
  if (s.channel >= 0) { float k = s.channel < 4 ? uLampA[s.channel] : uLampB[s.channel - 4], own = mt(3).x < -.5 ? mt(6).z : 0., n = own > 0. ? max(own, 1.) : 0.; vec3 tone = vec3(1.); // own: free column of rows without texture: exponent of a lamp with a beam; below 0 a dish that is lit by the ring at its rim, by the length of its section (m)
    if (s.channel == 0) k *= vInst.x > 0. && vInst.x < .2 ? step(max3(s.emit) + 1e3 * n, 8.) : vInst.x; // dimmer below .2: a room lit by its desk lamps only, ceiling lamps (rows above 8 knits or with a beam) stay dark
    if (s.channel == 2 && s.Ng.y < -.5) k *= balconyDisc(vLoc, vIds.z);     // lamps in the soffits: not every tenant has them on
    if (s.channel == 7 && (vIds.w & 8) != 0) k = 0.;                                          // parked: lights off
    if (s.channel < 2 || s.channel == 5) { // rooms and shops: opal glass and diffusers get darker towards the rim, so a globe looks round and a panel is no flat white patch; a lamp with a beam dazzles only inside of it. The flux stays the same
      float m = max(dot(s.Ng, V), .02), opal = .51 + .85 * pow(m, 1.5), warm = 0.;
      if (own < 0.) { float q = min(vUv.y / -own, 1.); q *= q; k *= .147 + .235 * q + 4.41 * q * q * q * q * q; warm = 1. - q; } // away from the ring its light has met the brass several times: darker and more golden
      else if (n > 0. && n < 1.2) { k *= opal; warm = max(.4 - m * m, -.1); }                                                           // globe: in the middle the bulb shines through, at the rim the way through the glass is long and takes the blue
      else k *= n > 0. ? .47 * (n + 1.) * pow(m, n - 1.) + .06 * opal : opal;
      if (warm != 0.) { vec3 c = max(s.emit, vec3(1e-6)); tone = pow(c / max3(c), vec3(warm)); tone *= luma(c) / luma(c * tone); } }
    Lo += s.emit * tone * (s.channel == 0 ? lampTint() : s.channel == 6 ? mix(vec3(1.32, .93, .6), vec3(1.), saturate(uLampB.z * 1.34 - .34)) /* dimmed monitors turn to a warmer white, as real ones do */ : vec3(1.)) * k; }
  return Lo;
}
`;
