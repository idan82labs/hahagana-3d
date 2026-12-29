// The glass shaders: G-buffer of the main pane, ray pass, shading of the main pane, panes in front of and behind it. Pass order: ../glass.js
import { COMMON } from './common.glsl.js';
import { GLASS_OPTICS, GLASS_PANE, PANE_SKY, SUN_TAP, TYPES } from './glass_optics.glsl.js';
import { vec } from '../sky/gpu.js';
import { BEYOND } from '../exposure.js';
import { MIRRORED } from './mirror.glsl.js';
import { direct } from '../../core/quality.js'; import { GRID, HOUSE } from './house.glsl.js';

/** uber vertex stage + what a pane needs. uGlassTab: 6 texels per material row, see row() in glass.js */
export const glassVertex = uber => `#define main uber_main
${uber}
#undef main
${GLASS_PANE}${HOUSE}${GRID}
in vec4 aPane;                                          // _PANE: width, height (m), random, kind
uniform highp sampler2D uGlassTab, uBlindTex, uPlanTex;           // table of the types · blinds per office · office index on a plan grid of 0.5 m, floors stacked
flat out vec4 vPane, vGa, vGb, vGc, vGd, vGe, vPa, vPb, vBl; out vec3 vRoom, vFrost;
int officeAt(vec2 p, int lv) { ivec2 g = ivec2(floor(p * uHouseGrid.z)) + ivec2(uHouseGrid.xy); return lv >= 0 && g.x >= 0 && g.x < 160 && g.y >= 0 && g.y < 88 ? int(texelFetch(uPlanTex, ivec2(g.x, g.y + 88 * lv), 0).r * 255. + .5) : 0; }
#ifdef VOLUME
/** baked light of the room 40 cm from the pane, on the side s points to; lit(m): what it throws on a surface with the normal m (klx) */
void roomAt(vec3 s) {
  vec3 q = vW + s * .4; int lv = vIds.z >= 0 ? vIds.z : clamp(int((vW.y - (uv.y - .5) * vPane.y - uHouseRise.x + .1) / uHouseRise.y + 1.) + max(uHouseAt.x, 0), 0, uHouseAt.z), id = min(officeAt(vec2(q.x, -q.z), lv), uOfficeCount - 1); q.y -= uLevelY[lv];
  sampleVolume(q, lv, id > 0 ? (lv == uHouseAt.x ? uLampB.y : uLampA.x * od(10, id).a) * od(12, id).rgb : vec3(lv == uHouseAt.x ? max(uLampA.y, uLampB.y) : uLampA.y), 1.);
}
vec3 lit(vec3 m) { vec4 k = vec4(1., m); return max(vec3(dot(vVolR, k), dot(vVolG, k), dot(vVolB, k)), 0.); }
#endif
void main() {
  uber_main(); vPane = aPane.x > 0. && aPane.y > 0. ? aPane : vec4(0.);
  vGa = texelFetch(uGlassTab, ivec2(0, vMat), 0); vGb = texelFetch(uGlassTab, ivec2(1, vMat), 0); vGc = texelFetch(uGlassTab, ivec2(2, vMat), 0); vGd = texelFetch(uGlassTab, ivec2(3, vMat), 0); vGe = texelFetch(uGlassTab, ivec2(5, vMat), 0);
  vec4 g = texelFetch(uGlassTab, ivec2(4, vMat), 0); vec3 b; paneShape(vPane.z, vPane.xy, g.xyz, vPa, b); vPb = vec4(b, g.w); vBl = vec4(0.);
  vRoom = vFrost = vec3(-1.);
#ifdef VOLUME
  if (vInside > .5 || vGd.x < 2.5 && dot(vN, uCamPos - vW) < 0.) { // the eye stands in a room: what a pane mirrors of it where no ray tells = its surfaces in the baked light
    vec3 n = normalize(vN); if (dot(n, uCamPos - vW) < 0.) n = -n; roomAt(n);
    if (vVolR.x > -1.) { vRoom = lit(-reflect(normalize(vW - uCamPos), n)) * (.35 * INV_PI);
      if (vGd.w > .5 || vPb.w > 0.) { vFrost = lit(n) * (.2 * INV_PI); roomAt(-n); vFrost += lit(-n) * (.36 * INV_PI); }    // frost throws back a fifth of the light on this side and scatters a good third of that on the other one, whatever stands behind it
      else if (vGd.x < .5) vFrost = lit(n); } }        // facade panes: light on the blind or curtain in front of them (klx)
#endif
  if (vGd.x < 2.5) vInside = 0.;                       // the outline runs in front of the glass line: facade panes count as outside, the side decides
  if (vGd.x < 1.5) vGa.rgb *= 1. + .05 * paneRnd(vPane.z, 17.3) + vec3(-.015, 0., .015) * paneRnd(vPane.z, 71.9);   // no two panes of coated glass come from the same batch
  bool front = vGc.w > .5; vGc.w = 0.;                  // from here on: lamps of the room behind the pane, 0..1
  if (vGd.x < .5 && vPane.y > 1.2) { // roller blinds and curtains: 3 of 23 windows with something in front are closed, the rest a little way down; windows of a room differ slightly
    vec3 n = normalize(vN), u = paneU(n), c = vW - u * ((uv.x - .5) * vPane.x) - cross(n, u) * ((uv.y - .5) * vPane.y); int id = vIds.x, lv = vIds.z >= 0 ? vIds.z : int(c.y / uHouseRise.y); if (id == 0) id = officeAt(vec2(c.x, -c.z) - vec2(n.x, -n.z) * 1.2, vIds.z);   // the room 1.2 m behind the pane
    vGc.w = id > 0 ? uLampA.x * texelFetch(uOfficeTex, ivec2(min(id, uOfficeCount - 1), 0), 0).g : uLampA.y;
    vec4 o = texelFetch(uBlindTex, ivec2(min(id, 255), 0), 0); float room = id > 0 ? float(id) : floor(dot(c, u) / 5.42 + 60.) + 131. * float(lv), h = hash12(vec2(room, vPane.z + 1.5)), k = fract(h * 97.3);
    bool shut = h < .26 * o.r && ((lv + int(vPane.z * 64.)) & 1) == 0;                                                // the floors share their panes: never two closed ones above each other
    if (h < o.r && !(uHouseAt.w > 0 && c.y > uLevelY[max(uHouseAt.w, 0)])) vBl = vec4(shut ? 1. : clamp(o.g * mix(.25, 1.75, mix(k, hash12(vec2(room, 9.1)), .6)), .05, 1.), shut ? 0. : o.b * 255., o.a, fract(h * 531.7));   // glass that rises above the roof has no room behind it
  }
#ifdef GBUFFER
  { float z = gl_Position.z, w = gl_Position.w;                                                                          // coated and shop glass wins the pixel over balustrades and partitions
    gl_Position.z = uClipFar < .5 ? (front ? .5 * (z + w) : .5 * z) : .5 * (front ? z - w : z + w); }
#endif
}`;

const IN = /* glsl */`${COMMON}${HOUSE}${GLASS_OPTICS}${GLASS_PANE}
in vec3 vW, vN; in vec2 vUv; in float vInside; flat in vec4 vPane, vGa, vGb, vGc, vGd, vGe, vPa, vPb, vBl;
uniform sampler2D uMacroTex;                            // tileable noise: r broad, g fine
uniform vec4 uGlassPar;                                 // x rays per pixel (0, .5, 1; 2 = one, and the view has rested for half a second), y amount of dirt, z texture layer of the smudges or -1, w debug view
struct Pane { vec3 rd; float dist, lz; vec3 ng, u, v; float side, c, fp; vec2 p; vec4 sl; vec3 n, drop; bool room; };   // side 1: seen from outside; p metres from the lower left corner; room: the eye stands in a room
vec2 waterFilm(vec2 p, float fp) { // rain: the film hangs in soft vertical folds, the mirror image sways instead of breaking up. Slopes of four waves, 23 to 4 cm, whose crests wander; each fades out long before it gets as fine as the pixels
  const vec4 k = vec4(27., 49., 88., 146.), m = vec4(3.1, 5.3, 7.9, 11.3); vec4 h = fract(vPane.z * vec4(7.3, 19.1, 37.7, 71.9)) * 6.2832, a = p.y * m + h.yzwx + uTime * vec4(.35, .6, .9, 1.3);
  vec4 w = .003 * (1. - smoothstep(.04, .15, k * fp * .16)) * cos(k * p.x + h + 1.9 * sin(a) + .9 * sin(p.y * m.wxyz * .37 + h.wxyz)) * (.65 + .35 * sin(p.y * m.zwxy * .61 + p.x * k * .23 + h.zwxy)); return vec2(dot(w, vec4(1.)), dot(w, 1.9 * cos(a) * m / k));
}
vec3 drops(vec2 p, float fp) { // close by: sitting drops and rivulets that wander down in sections, wider at their head. xy slope of the dome, z cover
  vec2 g = p / .021, c = floor(g), r = hash22(c + vPane.z * 97.), d = (g - c - .25 - r * .5) * .021; float R = .002 + .0048 * fract(r.x * 37.3), e = max(fp, .0005);
  vec3 o = vec3(d * (-1.1 / R), step(fract(r.y * 71.7), uWet * .5) * smoothstep(R, R - e, length(d * vec2(1., .82))) * (1. - smoothstep(.0008, .0024, fp)));
  float k = floor(p.x / .11), h = hash11(k + vPane.z * 131.), s = fract(p.y * .37 + uTime * (.03 + .09 * fract(h * 13.1)) + h * 9.), w = (.0022 + .002 * fract(h * 7.3)) * (1. + .9 * exp(-s * 40.)) * smoothstep(0., .012, s) * (1. - .6 * s), x = p.x - (k + .3 + .4 * h) * .11 - .012 * sin(p.y * (4. + 6. * h) + h * 40.) - .003 * sin(p.y * 31. + h * 17.);
  float v = step(fract(h * 71.7), uWet * .7) * smoothstep(w, w - e, abs(x)) * (1. - smoothstep(.75, .95, s)) * (1. - smoothstep(.002, .005, fp)); if (v > 0.) o = vec3(mix(o.xy, vec2(x * -.8 / max(w, 1e-4), 0.), v), max(o.z, v)); return o;
}
Pane pane() {
  Pane s; s.rd = vW - uCamPos; s.dist = length(s.rd); s.rd /= s.dist; s.lz = 1. / gl_FragCoord.w; s.ng = normalize(vN); s.side = dot(s.ng, s.rd) > 0. ? -1. : 1.; s.room = vInside > .5 || s.side < 0. && (vGd.x < 2.5 || vGd.x > 4.5 && vGd.x < 5.5); s.u = paneU(s.ng); s.v = cross(s.ng, s.u);
  s.p = vPane.x > 0. ? vUv * vPane.xy : vUv; float cg = max(-dot(s.rd, s.ng) * s.side, 1e-3); s.fp = s.dist * uPixelAngle / max(cg, .08); s.sl = paneSlopes(s.p, vPane.xy, vPa, vPb.xyz, s.fp);
  s.drop = vec3(0.); if (uWet > .01 && vInside < .5) { if (s.fp < .005 && vPane.x > 0.) s.drop = drops(s.p, s.fp); if (s.side > 0.) s.sl.xy = mix(s.sl.xy + waterFilm(s.p, s.fp) * uWet, s.drop.xy, s.drop.z); }   // the water is outside: from a room the mirror image stays smooth
  s.n = normalize(s.ng - s.u * s.sl.x - s.v * s.sl.y) * s.side; float k = dot(s.n, s.rd); if (k > -.002) s.n = normalize(s.n - s.rd * (k + .002)); s.c = clamp(-dot(s.n, s.rd), 1e-3, 1.); return s;
}
/** cover from a to b with soft edges of the size of a pixel */
float span(float x, float a, float b, float w) { return clamp((x - a) / w + .5, 0., 1.) * clamp((b - x) / w + .5, 0., 1.); }
/** frosted share of the pane at p. Markings on partitions: 1 two rows of dots, 2 three thin lines, 3 frosted field between knee and eye height; vPb.w = frost of the whole type */
float marking(vec2 p, float fp) {
  float m = vPb.w, w = max(fp, .001); if (vGd.w < .5 || abs(vGd.x - 4.) > .5 || vPane.x <= 0.) return m;
  if (vGd.w > 2.5) return max(m, smoothstep(.35, .62, p.y) * (1. - smoothstep(1.72, 2., p.y)));
  if (vGd.w > 1.5) return max(m, max(span(p.y, 1., 1.012, w), max(span(p.y, 1.04, 1.052, w), span(p.y, 1.5, 1.512, w))));
  float x = (fract(p.x / .08) - .5) * .08, d = min(length(vec2(x, p.y - 1.02)), length(vec2(x, p.y - 1.52)));
  return max(m, mix(1. - smoothstep(.015 - w, .015 + w, d), .29 * min(.03 / w, 1.) * (span(p.y, 1.005, 1.035, w) + span(p.y, 1.505, 1.535, w)), smoothstep(.015, .04, w)));   // far away only the mean of a row is left
}
in vec3 vRoom, vFrost;
/** what a pane in a room mirrors where no ray tells: the walls and floors of that room in their baked light. The blurred picture around the pixel in its place smeared every lamp in sight into a milky glow; it is left for places without baked light, held to twice the mean of the picture */
vec3 roomMirror(vec2 scr) { return vRoom.x >= 0. ? vRoom : min(textureLod(uSceneTex, scr, min(5., uSceneMips)).rgb, 2. * textureLod(uSceneTex, scr, uSceneMips).rgb); }
/** light of a frosted spot: the farther away the things behind it (gap, m), the wider they are blurred; the rest comes from everywhere in the rooms on both sides (vFrost), so a spot in front of a dark carpet is milky, not dark */
vec3 frosted(vec2 scr, float lz, float gap) { return textureLod(uSceneTex, scr, clamp(log2(gap * .16 / max(lz * uPixelAngle, 1e-5)), 1., uSceneMips)).rgb * (vFrost.x >= 0. ? .38 : .55) + (vFrost.x >= 0. ? vFrost : textureLod(uSceneTex, scr, uSceneMips).rgb * .38); }
`;
const PACK = /* glsl */`
uint packNormal(vec3 n) { uvec2 e = uvec2(octEncode(n) * 65535. + .5); return e.x | (e.y << 16u); }
vec3 unpackNormal(uint k) { return octDecode(vec2(k & 65535u, k >> 16u) / 65535.); }
`;

/** main pane of every pixel: bent normal towards the eye + distance along the view axis (float bits, negative = seen from a room; the lowest six tell neighbouring panes apart) */
export const glassGbuffer = `${IN}${PACK}
layout(location=0) out highp uvec4 o;
void main() {
  float lz = 1. / gl_FragCoord.w; if (linearDepth(texelFetch(uSceneDepth, ivec2(gl_FragCoord.xy), 0).r) < lz * .9998 - .001) discard;   // hidden by the opaque scene
  Pane s = pane(); o = uvec4(packNormal(s.n), (floatBitsToUint(s.room ? -lz : lz) & ~63u) | uint(fract(vPane.z) * 64.), 0u, 0u);
  float z = gl_FragCoord.z; bool far0 = uClipFar < .5; gl_FragDepth = far0 == (z < .5) && marking(s.p, s.fp) > .02 ? (far0 ? z + .5 : z - .5) : z;   // a frosted spot owns its pixel like coated glass does, also in front of a window: it has to blur that view
}`;

/** one ray per glass pixel: rgb radiance arriving at the pane, a = distance of what it shows (m, sky 6e4); 0 = no glass, -1 = no ray in this frame, r and g then tell whether both neighbours above and below, left and right show the same pane */
export const glassTrace = (RT, FAR_PANO = 'vec4 farPano(vec3 d) { return vec4(0.); }') => `${COMMON}
#define RT_LIGHTMAP
${RT}${FAR_PANO}${PACK}
uniform highp usampler2D uGlassG; uniform vec4 uGlassPar; uniform float uPull; uniform int uGlassSign; uniform vec2 uGlassJit; in vec2 vUv; layout(location=0) out vec4 o;
bool same(ivec2 q, uint g) { uint h = any(lessThan(q, ivec2(0))) || any(greaterThanEqual(q, ivec2(uResolution))) ? 0u : texelFetch(uGlassG, q, 0).g; return h != 0u && ((h ^ g) & 0x8000003Fu) == 0u; }
/** what the last picture (copy of the scene: rgb, a = distance along the view axis) holds of the place X that a ray has hit, with all its light and detail; a = how far to trust it: the point seen through that texel has to lie in the plane of the hit. Not for panes, where the copy shows what is behind them, nor for crowns, whose stand-ins are coarser than the drawn leaves */
vec4 seen(vec3 X, RtHit h, bool calm) {
  mat4 M = transpose(uPrevViewProj); vec4 q = uPrevViewProj * vec4(X, 1.); if (q.w < .06) return vec4(0.);
  vec2 a = q.xy / q.w, e = 1. - abs(a), s = vec2(textureSize(uSceneTex, 0)); float k = smoothstep(0., .08, min(e.x, e.y)); if (k <= 0.) return vec4(0.);
  vec2 t = clamp(floor((a * .5 + .5) * s + uGlassJit), vec2(0.), s - 1.), b = (t + .5 - uGlassJit) / s * 2. - 1.; vec4 x = texelFetch(uSceneTex, ivec2(t), 0);
  vec3 R = M[0].xyz / dot(M[0].xyz, M[0].xyz), U = M[1].xyz / dot(M[1].xyz, M[1].xyz), v = M[3].xyz + R * a.x + U * a.y, D = (M[3].xyz + R * b.x + U * b.y) * x.a - v * q.w;   // ray to X, 1 m along the view axis; from X to the point seen through the texel
  if (dot(h.n, v) > 0. || abs(x.a - q.w) > .1 * q.w) return vec4(0.);
  k *= 1. - smoothstep(.5, 1., abs(dot(h.n, D)) / ((h.mat < 0 ? .1 : .03) + .002 * q.w)); if (k <= 0.) return vec4(0.);   // x.a is a half float: its steps are up to a thousandth of the way, 12.5 cm beyond 128 m, and have to stay below half the limit, else far façades are hatched
  if (calm) { // in a room, until the average is long enough: a slit thinner than a texel is dark in some frames only, and a mirror that enlarges such a texel shows a dark box. It is at least three quarters as bright as what lies on both sides of it
    ivec2 p = ivec2(t); vec3 A = texelFetch(uSceneTex, p - ivec2(1, 0), 0).rgb, B = texelFetch(uSceneTex, p + ivec2(1, 0), 0).rgb, C = texelFetch(uSceneTex, p - ivec2(0, 1), 0).rgb, E = texelFetch(uSceneTex, p + ivec2(0, 1), 0).rgb; float l = min(luma(A), luma(B)), m = min(luma(C), luma(E)), w = .75 * max(l, m);
    if (luma(x.rgb) < w) { vec3 y = l > m ? A + B : C + E; x.rgb = y * (w / luma(y)); } }
  return h.mat >= 0 && (texelFetch(uRtTex, ivec2((h.mat & 1023) * 2, h.mat >> 10), 0).w & 40u) != 0u ? vec4(0.) : vec4(x.rgb, k);
}
void main() {
  ivec2 px = ivec2(gl_FragCoord.xy); uvec2 g = texelFetch(uGlassG, px, 0).rg; o = vec4(0.); if (g.y == 0u) return;
  if (uGlassPar.x < .75 && ((px.x + px.y + (uFrame >> 1)) & 1) == 1) { // half rate: this pixel is filled from its neighbours (mirrorImage). Without a pair on the same pane, in corners and slivers, it gets its own ray. The pattern changes every second frame: in step with the jitter, which jumps from side to side in every frame, half of the pixels would only ever see their left side
    vec2 k = vec2(same(px + ivec2(0, 1), g.y) && same(px - ivec2(0, 1), g.y), same(px + ivec2(1, 0), g.y) && same(px - ivec2(1, 0), g.y)); if (k.x + k.y > 0.) { o = vec4(k, 0., -1.); return; } }
  float lz = uintBitsToFloat(g.y), d; bool room = lz < 0.; lz = abs(lz); vec3 n = unpackNormal(g.x), p = worldFromDepth(gl_FragCoord.xy / uResolution, (1. / lz - uZ.w) / uZ.z), rd = normalize(p - uCamPos), r = reflect(rd, n), q = p + n * (.004 + 5e-5 * lz), c; RtHit h;
  vec4 e = vec4(0.); bool hit = rtTrace(q, r, 900., h); if (hit && h.mat == uGlassSign && h.t * dot(r, n) < .6) { rtNear = h.t + .02; hit = rtTrace(q, r, 900., h); }   // the lit back of the big sign 25 cm in front of the panes: its mirror image would stand beside every letter. The light it throws on the glass is drawn by sign_glow.js
  if (hit) { d = h.t; e = seen(q + r * d, h, room && uGlassPar.x < 1.5); c = e.a < 1. ? rtShade(h, q, r) : vec3(0.); }
  else if (room && rtPane > 900.) return;                                                                                                              // this interior is not in the hierarchy (yet): 0 = roomMirror()
  else { d = 6e4; vec4 far4 = farPano(r); c = paneSky(r, vec4(skyRadianceHD(r), textureLod(uEnv, r, 0.).a)) * (1. - far4.a) + far4.rgb; float x = length(r - uSunDir), f = max(uPixelAngle * 1.3, 1e-4), a = .00465;   // nothing in the way: the disc of the sun (or moon) itself
    if (x < a + f) { vec3 s = uSunE / (PI * a * a); c += s * min(1., 2e4 / max(luma(s), 1e-6)) * ((1. - smoothstep(a - f, a + f, x)) * (1. - far4.a)); } }
  if (rtPane > .03 && rtPane < d) c *= uPull * (p.y < uHouseRise.x ? ${vec(TYPES.retail.t0)} : ${vec(TYPES.facade.t0)});                                           // out of the room again through another window, whose view is held back like the direct one
  if (hit && h.inst >= 0) { uvec4 I, J; rtRead(uint(h.inst), int(uRtPar.y), I, J); if ((I.z & 65536u) != 0u) d = -2. - d; }                                                            // a car that drives (rt/index.js): the resolve must not keep it
  o = vec4(min(mix(c, room ? e.rgb : e.rgb / uPull, e.a), vec3(3e4)), d < 0. ? d : max(d, .01));                                                 // seen from a room, the copy holds the view outside back already, and the pane it is seen through is in it
}`;

const ENV = /* glsl */`${PANE_SKY}
uniform vec4 uHouseTown; uniform float uHouseTop;   // the district around the house (house.glsl.js): share of plots with a house toward +x, +z, -x and -z, usual height of the houses
/** light on what lies flat */ vec3 flatLight() { return skyIrradiance(vec3(0., 1., 0.)) + uSunE * max(uSunDir.y, 0.) * .7 + uLampB.x * .012; }
/** a house with a flat roof, 15 x 15 m on a plot of 19 m, D metres away: rgb its light, a = cover; e = how far the ray f goes to it over ground, sl = how much it rises per metre. Its windows are lit by night, about one in six. Most rays pass above or below the row or over an empty plot: they leave first */
vec4 townHouse(vec3 p, vec2 f, float sl, float D, float w, out float e) {
  float y = p.y + sl * D, H = abs(sl) * 24. + w; e = D; if (y - H > uHouseTop * 1.35 || y + H < -.9) return vec4(0.);
  vec2 g = floor((p.xz + f * D) / 19.), m = hash22(g + 17.), z = g * 19. + 9.5, zz = z * z; if (m.x * (zz.x + zz.y) > dot(zz, vec2(z.x > 0. ? uHouseTown.x : uHouseTown.z, z.y > 0. ? uHouseTown.y : uHouseTown.w))) return vec4(0.);
  vec2 o = g * 19. + 2., st = step(0., f), a = (o + 15. * (1. - st) - p.xz) / f, b = (o + 15. * st - p.xz) / f; e = max(a.x, a.y); float out1 = min(b.x, b.y); H = uHouseTop * (.7 + .65 * m.y); y = p.y + sl * e;
  float k = smoothstep(0., 3. * w, out1 - e) * smoothstep(-w, w, H - min(y, p.y + sl * out1)) * smoothstep(-w, w, y + .9); if (k <= 0.) return vec4(0.);
  bool x = a.x > a.y; vec3 n = x ? vec3(-sign(f.x), 0., 0.) : vec3(0., 0., -sign(f.y)), E = skyIrradiance(normalize(n + vec3(0., .15, 0.))) + uSunE * max(dot(uSunDir, n), 0.) * .7, wall = mix(vec3(.50, .48, .43), vec3(.40, .34, .27), step(.6, fract(m.y * 13.)));
  vec2 s = vec2((x ? p.z + f.y * e : p.x + f.x * e) / 2.9 + 40. * m.x, y / 3.1 + .1), v = fract(s), q = w / vec2(2.9, 3.1); float win = span(v.x, .26, .74, q.x) * span(v.y, .3, .76, q.y), lit = step(hash12(floor(s) + g * 31.), .16);
  vec3 c = E * mix(wall, vec3(.07, .08, .09), win) * INV_PI + uLampB.x * vec3(.9, .7, .45) * mix(.0009, .018 * lit, win); if (y > H - w) c = mix(flatLight() * vec3(.42, .41, .38) * INV_PI, c, smoothstep(-w, w, H - y));
  return vec4(c, k);
}
/** mirror image without a ray: sky cube, three rows of houses, round crowns of trees 55 m away, plaza and street in front. Right in height for every storey. Seen from above, nearly every ray ends on the ground close by: that is the shortest way through here */
vec3 mirrorEnv(vec3 p, vec3 r, float rough, out float dist) {
  float h = max(length(r.xz), 1e-3), sl = r.y / h, d = sl < 0. ? (p.y + .9) / -sl : 1e5 /* over ground to the place where the ray meets the street. Up to 40 m it hides what is behind it */, e = 1e5; vec3 c = vec3(0.); vec4 t = vec4(0.); dist = 6e4;
  if (d > 40.) { c = paneSky(r, textureLod(uEnv, r, uEnvMips * rough * (1.7 - .7 * rough))${direct ? ' * vec4(1. + uSkyStep, 1.)' : ''}); if (p.y + sl * (sl > 0. ? 28. : 250.) > max(uHouseTop * 1.35, 11.)) return c; }
  vec2 f = r.xz / h + 1e-5; float pix = uPixelAngle, far = distance(p, uCamPos), w = pix * (55. + far) + 55. * rough;
  if (d > 40.) {
    t = townHouse(p, f, sl, 230., pix * (230. + far) + 230. * rough, e); c = mix(c, t.rgb, t.a); if (t.a > .5) dist = e / h;
    t = townHouse(p, f, sl, 120., pix * (120. + far) + 120. * rough, e); c = mix(c, t.rgb, t.a); if (t.a > .5) dist = e / h;
    float y = p.y + sl * 55.; if (y < 11.) { // trees: a crown in every square of 6.2 m, with ragged leaves
      vec2 q = p.xz + f * 55., g = q / 6.2, i = floor(g), k = hash22(i + 5.); float R = .28 + .2 * k.x; g -= i + .5 + (k.yx - .5) * (1. - 2. * R); float top = 2. + (3. + 5. * k.y) * max(1. - dot(g, g) / (R * R), 0.);
      if (y < top + .6 + w) {
        float leaf = textureLod(uMacroTex, q * .09 + y * vec2(.071, .055), log2(max(w * 23., 1.))).g; top += 1.1 * (leaf - .5); float a = smoothstep(-w, w, top - y), v = saturate(y / top); vec3 n = normalize(vec3(-f.x, .15 + 1.8 * v * v, -f.y)) /* round: the upper half looks up into the sun */, E = skyIrradiance(n) + uSunE * max(dot(uSunDir, n), 0.) * .7;
        c = mix(c, E * vec3(.05, .065, .03) * ((.4 + 1.2 * leaf) * (.5 + .7 * v)) * INV_PI + uLampB.x * .0002 * vec3(.9, .7, .45), a); if (a > .5) dist = 55. / h; } }
  }
  e = 1e5; t = vec4(0.); if (d > 31.) t = townHouse(p, f, sl, 55., w, e); if (e >= d) c = mix(c, t.rgb, t.a); // it stands behind the place where the ray meets the ground, else in front of it
  if (d < 55.) { c = mix(c, flatLight() * mix(vec3(.36, .34, .31), vec3(.12), smoothstep(9., 13., d)) * INV_PI, 1. - smoothstep(40., 55., d)); dist = d / h; }
  if (e < d) c = mix(c, t.rgb, t.a); if (t.a > .5 && (e < d || d >= 55.)) dist = e / h;
  return c;
}
`;

/** what belongs to a pane and is no glass: blinds, curtains, dust */
const ON_PANE = /* glsl */`/** roller screen or curtain behind the glass. d = view ray in the pane frame (z = into the room), E = daylight behind the glass (klx). rgb radiance, a cover. From the room (inside 1) they are drawn up: nobody wants the view blocked */
vec4 blind(vec2 p, vec2 s, vec3 d, float gap, float fp, vec3 E, float inside) {
  float D = mix(.115, .02, inside), w = max(fp, .0015), tone = vBl.z, cover, k = 1.; vec2 q = p + d.xy / d.z * D; if (gap * d.z < D) return vec4(0.);     // window frames in front of it stay visible
  vec3 room = inside > .5 && vFrost.x >= 0. ? vFrost : vGc.w * vec3(.29, .18, .11) + .1 * E, front = mix(E * .8, room, inside), back = mix(room, E * .8, inside);                              // light on the side of the eye and on the other one
  vec3 col = mix(vec3(.80, .78, .74), vec3(.56, .57, .58), step(.5, fract(tone * 7.3))) * (.28 + .62 * tone), thin = mix(.07, .22, tone) * vec3(1., .94, .83);
  if (vBl.y < .5) { // roller screen: weave, guide gap left and right, bottom bar
    float y0 = s.y * (1. - mix(vBl.x, min(vBl.x, .22), inside)); cover = span(q.x, .022, s.x - .022, w) * span(q.y, y0, 99., w); float bar = span(q.y, y0, y0 + .028, w); k = mix(.94 + .06 * sin(q.y * 7. + vBl.w * 6.), .55, bar);
    return vec4((col * k * front + (1. - bar) * thin * back) * INV_PI, cover * mix(.95, 1., bar)); }
  float W = s.x * mix(.35 + .65 * vBl.x, .24, inside), x = vBl.w > .5 ? q.x : s.x - q.x, f = x / .105 + .35 * sin(x * 17. + vBl.w * 9.), fold = cos(6.2832 * f + .4 * sin(q.y * 3.)), a = 1. - smoothstep(.03, .09, w); // curtain: vertical folds
  cover = span(x, -.05, W + .01 * fold, w); k = .82 + .18 * fold * a; return vec4((vec3(.80, .77, .71) * k * front + vec3(.30, .27, .22) * (1.05 - .25 * fold * a) * back) * INV_PI, cover * .97);
}
/** dust and rain marks: diffuse cover 0..1. A thin film, streaks that run down from the upper frame, dust above the lower gasket and along the frame */
float dirt(vec2 p, vec2 s, float fp) {
  float l = log2(max(fp * 700., 1.)), z = vPane.z, a = textureLod(uMacroTex, vec2(p.x * 1.9 + z * 5. + .02 * sin(p.y * 1.7 + z * 30.), p.y * .05 + z * 13.7), l).g, b = textureLod(uMacroTex, vec2(p.x * .31 + z * 3., p.y * .21 + z * 7.), max(l - 3., 0.)).r, film = .4 + 1.2 * b; vec2 e = min(p, s - p), w = vec2(.055, .009) + .5 * fp;
  return .004 * film + .018 * smoothstep(.5, 1., a) * smoothstep(.3, .9, b) * (.3 + .7 * p.y / s.y) + (.0028 / w.x * exp(-p.y / w.x) * (.5 + a) + .0002 / w.y * exp(-min(e.x, e.y) / w.y)) * film;
}
`;

/** the pane that owns the pixel. Output = final radiance; a > 1: follow the mirror image, a - 1 metres away (see README, hdr.a) */
export const glassMain = ({ SKY }) => `${IN}${SKY}${SUN_TAP}${ENV}${BEYOND}
uniform highp usampler2D uGlassG; uniform highp sampler2D uGlassL; layout(location=0) out vec4 o;
vec4 traced(ivec2 q) { return texelFetch(uGlassL, clamp(q, ivec2(0), ivec2(uResolution) - 1), 0); }
vec4 mirrorImage(ivec2 q) { // half rate: a pixel without a ray takes the mean of its neighbours above and below or left and right on the same pane (opposite ones: their mirrored directions average to its own), more of the pair that agrees better, so edges in the mirror image stay sharp. Half the error of a mean of all four
  vec4 t = traced(q); if (t.a != -1.) return t; vec4 a = traced(q + ivec2(0, 1)), b = traced(q - ivec2(0, 1)), c = traced(q + ivec2(1, 0)), d = traced(q - ivec2(1, 0));
  vec2 w = t.xy / (vec2(luma(abs(a.rgb - b.rgb)), luma(abs(c.rgb - d.rgb))) + .01 * luma(a.rgb * t.x + c.rgb * t.y) + 1e-5); w /= w.x + w.y; return vec4((a.rgb + b.rgb) * .5 * w.x + (c.rgb + d.rgb) * .5 * w.y, w.x > w.y ? min(a.a, b.a) : min(c.a, d.a));
}
${ON_PANE}
void main() {
  ivec2 px = ivec2(gl_FragCoord.xy); Pane s = pane(); vec2 dx = dFdx(s.p), dy = dFdy(s.p); if (abs(abs(uintBitsToFloat(texelFetch(uGlassG, px, 0).g)) - s.lz) > s.lz * 3e-4 + .002) discard;        // not the main pane here: drawn by the layer passes
  vec2 S = vPane.xy, scr = gl_FragCoord.xy / uResolution; int kind = int(vGd.x + .5); bool out_ = s.side > 0. && vInside < .5; vec3 R, T; glassRT(s.c, kind, s.side > 0. ? vGa.rgb : vGb.rgb, vGa.rgb, vGc.rgb, R, T);
  vec3 Tb = s.side < 0. && kind < 3 ? T / max(luma(T), 1e-4) : T;                                                                      // from a room the copy of the scene is dimmed already (glassLayer), only the hue is missing

  // ---- what the pane mirrors
  float hit; bool goes = false; vec3 L; vec3 r = reflect(s.rd, s.n);
  if (uGlassPar.x > 0.) { vec4 m = mirrorImage(px); L = m.rgb; goes = m.a < 0.; hit = goes ? -2. - m.a : m.a; if (m.a == 0. && s.room) { L = roomMirror(scr); hit = 4.; }
#if QUALITY > 1
    if (vGa.w > 0. && S.x > 0.) { // image of the inner sheet, bulged the other way: look up the ray whose mirror direction fits
      vec3 dn = s.u * (s.sl.x - s.sl.z) + s.v * (s.sl.y - s.sl.w); dn *= s.side; vec3 dv = 2. * (dot(s.rd, dn) * s.n - dot(s.rd, s.n) * dn); vec4 q = uViewProj * vec4(uCamPos + s.rd + dv, 1.), g = traced(ivec2((q.xy / q.w * .5 + .5) * uResolution));
      if (g.a != -1. && g.a != 0.) L = mix(L, g.rgb, vGa.w * T.g / vGc.g); }
#endif
  } else { L = mirrorEnv(vW, r, 0., hit); if (s.room) { L = roomMirror(scr); hit = 4.; } }

  // ---- what is behind it
  vec4 bg = texelFetch(uSceneTex, px, 0); vec3 d = vec3(dot(s.rd, s.u), dot(s.rd, s.v), 0.); d.z = max(sqrt(max(1. - dot(d.xy, d.xy), 0.)), .02); float st = length(d.xy), toWorld = s.dist / s.lz;
#if QUALITY > 0
  if (s.lz < 10. && vGb.w > 0.) { // a plate shifts the view sideways: things close behind it jump at its edge. Samples in front of the pane are not valid
    vec3 b = uCamPos + s.rd * (bg.a * toWorld) + (s.u * d.x + s.v * d.y) * (vGb.w * (inversesqrt(1. - st * st * .43283) / 1.52 - 1. / d.z)); vec4 q = uViewProj * vec4(b, 1.); q = texelFetch(uSceneTex, clamp(ivec2((q.xy / q.w * .5 + .5) * uResolution), ivec2(0), ivec2(uResolution) - 1), 0); if (q.a > s.lz) bg = q; }
#endif
  if (s.drop.z > 0.) bg = mix(bg, textureLod(uSceneTex, scr - s.drop.xy * vec2(uResolution.y / uResolution.x, 1.) * s.side * .22, 3.), s.drop.z);  // a drop shows the whole view upside down
  float gap = max(bg.a - s.lz, 0.) * toWorld; float pull = uPull < 1. && !here(vW) ? uPull : 1.;   // seen from a room, the copy of the scene holds the view outside darkened already (exposure.js): what panes out there add must follow
  vec3 fog = s.dist > 20. ? applyAerial(vec3(0.), vW) * pull : vec3(0.), far = max(bg.rgb - fog, vec3(0.)), near = vec3(0.);

  // ---- daylight on the pane, for everything that scatters: dust, blinds, shadow boxes
  vec3 E = skyIrradiance(s.ng) * .92; float ns = dot(s.ng, uSunDir); if (ns > 0. && vInside < .5) E += uSunE * ns * sunTap(vW + s.ng * .03 + uSunDir * .05);
  float cover = 0.; // how much of the view is hidden by something that belongs to the pane
  if (kind == 1 && s.side > 0.) { // spandrel: the light on the panel behind came through the same glass; without geometry behind it a 7 cm deep box is drawn
    if (gap * d.z < .6) far *= vGc.rgb * .95;
    else { vec2 q = s.p + d.xy / d.z * .07, a = min(q, S - q); float e = min(a.x, a.y), k = e < 0. ? .35 : smoothstep(-.02, .16, S.y - q.y) * (.75 + .25 * smoothstep(0., .1, a.x)); near = vec3(.030, .052, .085) * INV_PI * E * vGc.rgb * k; far = vec3(0.); cover = 1.; }
  }
  if (vBl.x > 0. && kind == 0) { vec4 b = blind(s.p, S, d, gap, s.fp, E * vGc.rgb, step(s.side, 0.)); near = mix(near, b.rgb, b.a); far *= 1. - b.a; cover = b.a; }

  // ---- markings, cut edges
  float mark = marking(s.p, s.fp); if (mark > 0.) { far = mix(far, frosted(scr, s.lz, gap), mark); R *= 1. - mark * .6; }
  if (vGe.w > .5 && S.x > 0. && s.dist < 60.) { // the ray leaves through the cut edge of the glass instead of its back: deep green line
    vec2 q = s.p + d.xy * (vGb.w * inversesqrt(1. - st * st * .43283) / 1.52), a = min(q, S - q); float w = max(s.fp, .0008), e = 1. - smoothstep(-w, w, min(a.x, a.y)); vec3 amb = vInside > .5 ? roomMirror(scr) * 1.4 : E * .5 * INV_PI; near = mix(near, vGe.rgb * amb, e); far *= 1. - e; }

  float hung = kind == 0 && s.side < 0. ? cover : 0.;                                                                                          // from the room a blind hangs in front of the glass: it hides the dust and the mirror image (whose light would have to cross the fabric twice), and its own light comes straight to the eye
  vec3 mir = R * L * max(1. - 1.06 * hung, 0.), thr = near * mix(T, vec3(1.), hung > 0. ? 1. : 0.);
  // ---- dust, rain marks, fingerprints
  float du = vGd.y * uGlassPar.y; if (du > 0. && S.x > 0. && s.dist < 90.) { float k = saturate(dirt(s.p, S, s.fp) * du * (1. - .8 * uWet)) * (1. - hung); mir *= 1. - k; thr = thr * (1. - k) + k * vec3(.52, .49, .44) * E * INV_PI * (s.side > 0. ? vec3(1.) : vGc.rgb); far *= 1. - k; }
#if QUALITY > 0
  if (vGd.z > 0. && uGlassPar.z >= 0. && s.dist < 14.) { vec2 q = S.x > 0. ? s.p : vUv; float k = saturate(textureLod(uArhArr, vec3(q * .83 + vPane.z * 3., uGlassPar.z), log2(max(s.fp * 850., 1.))).g * 3.4 - 1.08) * vGd.z * (S.y > 0. ? .25 + .75 * (1. - smoothstep(1.3, 1.9, s.p.y)) * smoothstep(.5, .9, s.p.y) : 1.);
    if (k > .01) { vec3 halo = textureLod(uSceneTex, scr, min(4., uSceneMips)).rgb; thr += k * .055 * (halo + L); mir *= 1. - .10 * k; far *= 1. - .10 * k; } }
#endif
  vec3 c = mir + thr; if (s.dist > 20.) c = applyAerial(c, vW); c *= pull; mir *= pull; thr *= pull; vec3 thro = Tb * far;
  // ---- two pictures slide over each other here, the history can follow only one. Following one drags the other along by v pixels: look up what would arrive here and take the smaller error (a smooth sky may slide over the lamps of a room, not the other way round)
  float cT = .05 * luma(thro), cM = .05 * luma(mir), dM = min(s.dist + hit, 6e4), dT = bg.a * toWorld; bool own = max(cover, mark) > .5; if (own) { cT = .3 * luma(cover > .5 ? thr : thro); dT = s.dist + (s.side < 0. ? -.05 : .1); }
  vec4 pa = uPrevViewProj * vec4(s.rd, 0.), pb = uPrevViewProj * vec4(uCamPos, 1.), pm = pa * dM + pb, pt = pa * dT + pb, ps = pa * s.dist + pb; vec2 v = (pm.xy / pm.w - pt.xy / pt.w) * .5 * uResolution;
#if QUALITY > 0
  if (dot(v, v) > .04) {
    if (!own) cT += luma(Tb * abs(textureLod(uSceneTex, scr + v / uResolution, 1.).rgb - bg.rgb));
    if (uGlassPar.x > 0.) { ivec2 q = px - ivec2(round(v)); if (uGlassPar.x < .75) q.x += (q.x + q.y + (uFrame >> 1)) & 1; vec4 g = traced(q); if (g.a != -1. && g.a != 0.) cM += pull * luma(R * abs(g.rgb - L)); } }
#endif
  float a = cM > cT ? 1. + dM : own ? 1. + dT : 1.;
  if (!own && S.x > 0.) { // where the chosen picture was one frame ago a bar may have stood. The raster misses a bar thinner than a pixel in some frames, and then its colour would be dragged across the pane: beside bars the history follows the pane itself
    vec2 w = ((cM > cT ? pm.xy / pm.w : pt.xy / pt.w) - ps.xy / ps.w) * .5 * uResolution, q = s.p + dx * w.x + dy * w.y; if (dot(w, w) > .01 && any(lessThan(abs(fract(q / S + .5) - .5) * S, 1.5 * (abs(dx) + abs(dy)) + .04))) a = 1. + s.dist; }
  if (goes) a = 0.;                                                                                                                             // a car drives through the mirror image: short history, or it would drag a trail behind it and its lamps would never reach their brightness
  o = vec4(min(c + thro, vec3(6e4)), a);
  if (uGlassPar.w > .5) { int k = int(uGlassPar.w + .5); o.rgb = k == 1 ? mir : k == 2 ? thro + thr : k == 3 ? (s.n * .5 + .5) / max(uExposure, 1e-6) * .5 : k == 4 ? R / max(uExposure, 1e-6) * .5 : vec3(abs(s.sl.xy) * 200., 0.) / max(uExposure, 1e-6) * .5; }
}`;

/** panes in front of (uGlassLayer 1) and behind (-1) the main one: no ray; blended with src + dst * a. Seen from a room the window itself dims what is behind it here already: frosted partitions, smudges and bottles blur the copy of the scene and need the right share of daylight in it */
export const glassLayer = ({ SKY }) => `${IN}${SKY}${ENV}${BEYOND}
uniform highp usampler2D uGlassG; uniform float uGlassLayer; layout(location=0) out vec4 o;
void main() {
  float z = abs(uintBitsToFloat(texelFetch(uGlassG, ivec2(gl_FragCoord.xy), 0).g)), lz = 1. / gl_FragCoord.w; bool own = abs(z - lz) <= lz * 3e-4 + .002; if (z == 0. || (uGlassLayer < 0. ? lz < z && !own : lz > z || own)) discard;
  Pane s = pane(); vec3 R, T; glassRT(s.c, int(vGd.x + .5), s.side > 0. ? vGa.rgb : vGb.rgb, vGa.rgb, vGc.rgb, R, T); float hit; vec2 scr = gl_FragCoord.xy / uResolution; if (own) { if (s.side > 0. || vGd.x > 2.5) discard; o = vec4(0., 0., 0., luma(T)); return; }
  vec3 L = s.room ? roomMirror(scr) : mirrorEnv(vW, reflect(s.rd, s.n), 0., hit), c = R * L; float t = luma(T);
  if (vGe.w > .5 && vPane.x > 0. && s.dist < 60.) { vec2 d = vec2(dot(s.rd, s.u), dot(s.rd, s.v)), q = s.p + d * (vGb.w * inversesqrt(1. - dot(d, d) * .43283) / 1.52), a = min(q, vPane.xy - q); float w = max(s.fp, .0008), e = 1. - smoothstep(-w, w, min(a.x, a.y));
    c = mix(c, c + vGe.rgb * (vInside > .5 ? roomMirror(scr) * 1.4 : skyIrradiance(s.ng) * .5 * INV_PI) * T, e); t *= 1. - e; }
  float pull = uPull < 1. && !here(vW) ? uPull : 1.; c *= pull;
  if (uGlassLayer < 0.) { float k = marking(s.p, s.fp); if (k > .02) { c = c * (1. - .6 * k) + T * frosted(scr, lz, 2.) * k; t *= 1. - k; } }
  if (s.dist > 20.) c = applyAerial(c, vW) - (1. - pull * (1. - t)) * applyAerial(vec3(0.), vW);
  o = vec4(max(c, vec3(0.)), t);
}`;

/** Phones: every pane, once, blended onto the picture from far to near (rgb: what it adds, a: share of the picture behind it that comes through). No buffer of panes, no copy of the scene and no rays: rooms are mirrored from their baked
 *  light, the world outside from the sky, the skyline and the sun. What needs the picture behind the pane is left out: the shift of a thick plate, the blur behind frosted spots (they are milky instead), the hue of the tint */
export const glassLite = ({ SKY }) => `${IN}${SKY}${SUN_TAP}${ENV}${BEYOND}${direct ? 'uniform vec2 uPaneOf; uniform float uLevelY[12];\n' : ''}${ON_PANE}
layout(location=0) out vec4 o;
${MIRRORED}void main() {
  Pane s = pane(); int kind = int(vGd.x + .5); vec3 R, T, L, r = reflect(s.rd, s.n), near = vec3(0.); glassRT(s.c, kind, s.side > 0. ? vGa.rgb : vGb.rgb, vGa.rgb, vGc.rgb, R, T); float hit = 0., cover = 0., t = luma(T); vec2 S = vPane.xy;
  vec3 E = skyIrradiance(s.ng) * .92; float ns = dot(s.ng, uSunDir); if (ns > 0. && vInside < .5 && uSunE.g > 0.) E += uSunE * ns * sunTap(vW + s.ng * .03 + uSunDir * .05);
  vec4 ray = vec4(0.);
#ifdef MIRROR
  ray = rayed(vW, slip(dFdx(vW), dFdy(vW)));
#endif
  if (ray.a > .99) L = vec3(0.); else if (s.room && vRoom.x >= 0.) L = vRoom; else if (s.room) L = E * .1 * INV_PI; else { L = mirrorEnv(vW, r, 0., hit); float x = length(r - uSunDir), f = max(uPixelAngle * 1.3, 1e-4), a = .00465; if (hit > 5e4 && x < a + f) { vec3 q = uSunE / (PI * a * a); L += q * (min(1., 2e4 / max(luma(q), 1e-6)) * (1. - smoothstep(a - f, a + f, x))); } }   // the disc of the sun itself; the rays bring their own
  L = mix(L, ray.rgb, ray.a);
  vec3 d = vec3(dot(s.rd, s.u), dot(s.rd, s.v), 0.); d.z = max(sqrt(max(1. - dot(d.xy, d.xy), 0.)), .02);
  if (kind == 1 && s.side > 0.) { vec2 q = s.p + d.xy / d.z * .07, a = min(q, S - q); float e = min(a.x, a.y), k = e < 0. ? .35 : smoothstep(-.02, .16, S.y - q.y) * (.75 + .25 * smoothstep(0., .1, a.x)); near = vec3(.030, .052, .085) * INV_PI * E * vGc.rgb * k; cover = 1.; }   // panes in front of the slabs: a box 7 cm deep
  if (vBl.x > 0. && kind == 0) { vec4 b = blind(s.p, S, d, 9., s.fp, E * vGc.rgb, step(s.side, 0.)); near = b.rgb * b.a; cover = b.a; }
  float mark = marking(s.p, s.fp), hung = kind == 0 && s.side < 0. ? cover : 0., gloss = (1. - mark * .6) * max(1. - 1.06 * hung, 0.); t *= 1. - cover; vec3 c = R * L * gloss + near * mix(T, vec3(1.), step(1e-3, hung));
  if (mark > 0.) { c += T * (vFrost.x >= 0. ? vFrost * 1.45 : E * .12) * mark; t *= 1. - mark; }
  if (vGe.w > .5 && S.x > 0. && s.dist < 60.) { float st = length(d.xy); vec2 q = s.p + d.xy * (vGb.w * inversesqrt(1. - st * st * .43283) / 1.52), a = min(q, S - q); float w = max(s.fp, .0008), e = 1. - smoothstep(-w, w, min(a.x, a.y)); c = mix(c, vGe.rgb * (vInside > .5 && vRoom.x >= 0. ? vRoom * 1.4 : E * .5 * INV_PI), e); t *= 1. - e; }   // cut edge: a deep green line
  float du = vGd.y * uGlassPar.y; if (du > 0. && S.x > 0. && s.dist < 60.) { float k = saturate(dirt(s.p, S, s.fp) * du * (1. - .8 * uWet)) * (1. - hung); gloss *= 1. - k; c = c * (1. - k) + k * vec3(.52, .49, .44) * E * INV_PI * (s.side > 0. ? vec3(1.) : vGc.rgb); t *= 1. - k; }
  float pull = uPull < 1. && !here(vW) ? uPull : 1.; c *= pull; if (s.dist > 20.) c = applyAerial(c, vW) - (1. - pull * (1. - t)) * applyAerial(vec3(0.), vW);${direct ? ' if (uPane.w > .5) t *= kind != 0 || (uHouseAt.w > 0 && vW.y > uLevelY[max(uHouseAt.w, 0)]) ? 1. : s.side > 0. ? uPaneOf.x : t; else if (s.side < 0. && kind == int(uPaneOf.y + .5)) t *= uPaneOf.x; /* the room behind has lost that light already; the world seen through two windows of a corner, or through the parapet of the roof, has not */' : ''} o = vec4(min(max(c, vec3(0.)), vec3(3e4)), clamp(t, 0., 1.));
#ifdef MIRROR
  oMirror = rayFor(r, luma(R) * gloss, 0., s.side > 0. ? 2u : 3u);
#endif
}`;
