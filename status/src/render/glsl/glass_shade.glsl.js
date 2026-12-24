// The glass shaders: G-buffer of the main pane, ray pass, shading of the main pane, panes in front of and behind it. Pass order: ../glass.js
import { COMMON } from './common.glsl.js';
import { GLASS_OPTICS, GLASS_PANE, SUN_TAP, TYPES } from './glass_optics.glsl.js';
import { vec } from '../sky/gpu.js';

/** uber vertex stage + what a pane needs. uGlassTab: 6 texels per material row, see row() in glass.js */
export const glassVertex = uber => `#define main uber_main
${uber}
#undef main
${GLASS_PANE}
in vec4 aPane;                                          // _PANE: width, height (m), random, kind
uniform highp sampler2D uGlassTab, uBlindTex, uPlanTex;           // table of the types · blinds per office · office index on a plan grid of 0.5 m, floors stacked
flat out vec4 vPane, vGa, vGb, vGc, vGd, vGe, vPa, vPb, vBl;
void main() {
  uber_main(); vPane = aPane.x > 0. && aPane.y > 0. ? aPane : vec4(0.);
  vGa = texelFetch(uGlassTab, ivec2(0, vMat), 0); vGb = texelFetch(uGlassTab, ivec2(1, vMat), 0); vGc = texelFetch(uGlassTab, ivec2(2, vMat), 0); vGd = texelFetch(uGlassTab, ivec2(3, vMat), 0); vGe = texelFetch(uGlassTab, ivec2(5, vMat), 0);
  vec4 g = texelFetch(uGlassTab, ivec2(4, vMat), 0); vec3 b; paneShape(vPane.z, vPane.xy, g.xyz, vPa, b); vPb = vec4(b, g.w); vBl = vec4(0.);
  if (vGd.x < 2.5) vInside = 0.;                       // the outline runs in front of the glass line: facade panes count as outside, the side decides
  if (vGd.x < 1.5) vGa.rgb *= 1. + .05 * paneRnd(vPane.z, 17.3) + vec3(-.015, 0., .015) * paneRnd(vPane.z, 71.9);   // no two panes of coated glass come from the same batch
  bool front = vGc.w > .5; vGc.w = 0.;                  // from here on: lamps of the room behind the pane, 0..1
  if (vGd.x < .5 && vPane.y > 1.2) { // roller blinds and curtains: 3 of 23 windows with something in front are closed, the rest a little way down; windows of a room differ slightly
    vec3 n = normalize(vN), u = paneU(n), c = vW - u * ((uv.x - .5) * vPane.x) - cross(n, u) * ((uv.y - .5) * vPane.y); ivec2 g = ivec2(floor((vec2(c.x, -c.z) - vec2(n.x, -n.z) * 1.2) * 2.)) + 4; int id = vIds.x, lv = vIds.z >= 0 ? vIds.z : int(c.y / 3.8);
    if (id == 0 && vIds.z >= 0 && g.x >= 0 && g.x < 160 && g.y >= 0 && g.y < 88) id = int(texelFetch(uPlanTex, ivec2(g.x, g.y + 88 * vIds.z), 0).r * 255. + .5);   // the room 1.2 m behind the pane
    vGc.w = id > 0 ? uLampA.x * texelFetch(uOfficeTex, ivec2(min(id, uOfficeCount - 1), 0), 0).g : uLampA.y;
    vec4 o = texelFetch(uBlindTex, ivec2(min(id, 255), 0), 0); float room = id > 0 ? float(id) : floor(dot(c, u) / 5.42 + 60.) + 131. * float(lv), h = hash12(vec2(room, vPane.z + 1.5)), k = fract(h * 97.3);
    bool shut = h < .26 * o.r && ((lv + int(vPane.z * 64.)) & 1) == 0;                                                // the floors share their panes: never two closed ones above each other
    if (h < o.r) vBl = vec4(shut ? 1. : clamp(o.g * mix(.25, 1.75, mix(k, hash12(vec2(room, 9.1)), .6)), .05, 1.), shut ? 0. : o.b * 255., o.a, fract(h * 531.7));
  }
#ifdef GBUFFER
  { float z = gl_Position.z, w = gl_Position.w;                                                                          // coated and shop glass wins the pixel over balustrades and partitions
    gl_Position.z = uClipFar < .5 ? (front ? .5 * (z + w) : .5 * z) : .5 * (front ? z - w : z + w); }
#endif
}`;

const IN = /* glsl */`${COMMON}${GLASS_OPTICS}${GLASS_PANE}
in vec3 vW, vN; in vec2 vUv; in float vInside; flat in vec4 vPane, vGa, vGb, vGc, vGd, vGe, vPa, vPb, vBl;
uniform sampler2D uMacroTex;                            // tileable noise: r broad, g fine
uniform vec4 uGlassPar;                                 // x rays per pixel (0, .5, 1), y amount of dirt, z texture layer of the smudges or -1, w debug view
struct Pane { vec3 rd; float dist, lz; vec3 ng, u, v; float side, c, fp; vec2 p; vec4 sl; vec3 n, drop; bool room; };   // side 1: seen from outside; p metres from the lower left corner; room: the eye stands in a room
vec2 waterFilm(vec2 p, float fp) { // rain running down: vertical folds of the water film, in rivulets
  float l = log2(max(fp * 400., 1.)); vec2 q = vec2(p.x * 1.6 + vPane.z * 7., p.y * .11 + uTime * .035); float a = textureLod(uMacroTex, q, l).g, b = textureLod(uMacroTex, q + vec2(.006, 0.), l).g; return vec2(b - a, 0.) * .5 * smoothstep(.4, .75, textureLod(uMacroTex, vec2(p.x * .7 + vPane.z * 11., p.y * .06 + uTime * .01), max(l - 1., 0.)).r);
}
vec3 drops(vec2 p, float fp) { // rain drops close by: xy slope of the dome, z cover
  vec2 g = p / .021, c = floor(g), r = hash22(c + vPane.z * 97.), d = (g - c - .25 - r * .5) * .021; float R = .002 + .0048 * fract(r.x * 37.3); return vec3(d * (-1.1 / R), step(fract(r.y * 71.7), uWet * .5) * smoothstep(R, R - max(fp, .0005), length(d * vec2(1., .82))) * (1. - smoothstep(.0008, .0024, fp)));
}
Pane pane() {
  Pane s; s.rd = vW - uCamPos; s.dist = length(s.rd); s.rd /= s.dist; s.lz = 1. / gl_FragCoord.w; s.ng = normalize(vN); s.side = dot(s.ng, s.rd) > 0. ? -1. : 1.; s.room = vInside > .5 || s.side < 0. && (vGd.x < 2.5 || vGd.x > 4.5 && vGd.x < 5.5); s.u = paneU(s.ng); s.v = cross(s.ng, s.u);
  s.p = vPane.x > 0. ? vUv * vPane.xy : vUv; float cg = max(-dot(s.rd, s.ng) * s.side, 1e-3); s.fp = s.dist * uPixelAngle / max(cg, .08); s.sl = paneSlopes(s.p, vPane.xy, vPa, vPb.xyz, s.fp);
  s.drop = vec3(0.); if (uWet > .01 && vInside < .5) { s.sl.xy += waterFilm(s.p, s.fp) * uWet; if (s.fp < .0024 && vPane.x > 0.) { s.drop = drops(s.p, s.fp); s.sl.xy = mix(s.sl.xy, s.drop.xy, s.drop.z); } }
  s.n = normalize(s.ng - s.u * s.sl.x - s.v * s.sl.y) * s.side; float k = dot(s.n, s.rd); if (k > -.002) s.n = normalize(s.n - s.rd * (k + .002)); s.c = clamp(-dot(s.n, s.rd), 1e-3, 1.); return s;
}
`;
const PACK = /* glsl */`
uint packNormal(vec3 n) { uvec2 e = uvec2(octEncode(n) * 65535. + .5); return e.x | (e.y << 16u); }
vec3 unpackNormal(uint k) { return octDecode(vec2(k & 65535u, k >> 16u) / 65535.); }
`;

/** main pane of every pixel: bent normal towards the eye + distance along the view axis (float bits, negative = seen from a room) */
export const glassGbuffer = `${IN}${PACK}
layout(location=0) out highp uvec4 o;
void main() {
  float lz = 1. / gl_FragCoord.w; if (linearDepth(texelFetch(uSceneDepth, ivec2(gl_FragCoord.xy), 0).r) < lz * .9998 - .001) discard;   // hidden by the opaque scene
  Pane s = pane(); o = uvec4(packNormal(s.n), floatBitsToUint(s.room ? -lz : lz), 0u, 0u);
}`;

/** one ray per glass pixel: rgb radiance arriving at the pane, a = distance of what it shows (m, sky 6e4); 0 = no glass, -1 = not traced in this frame */
export const glassTrace = (RT, FAR_PANO = 'vec4 farPano(vec3 d) { return vec4(0.); }') => `${COMMON}${RT}${FAR_PANO}${PACK}
uniform highp usampler2D uGlassG; uniform vec4 uGlassPar; in vec2 vUv; layout(location=0) out vec4 o;
void main() {
  ivec2 px = ivec2(gl_FragCoord.xy); uvec2 g = texelFetch(uGlassG, px, 0).rg; o = vec4(0.); if (g.y == 0u) return;
  if (uGlassPar.x < .75 && ((px.x + px.y + uFrame) & 1) == 1) { o.a = -1.; return; }
  float lz = uintBitsToFloat(g.y), d; bool room = lz < 0.; lz = abs(lz); vec3 n = unpackNormal(g.x), p = worldFromDepth(gl_FragCoord.xy / uResolution, (1. / lz - uZ.w) / uZ.z), rd = normalize(p - uCamPos), r = reflect(rd, n), q = p + n * .02, c; RtHit h;
  if (rtTrace(q, r, 900., h)) { d = h.t; c = rtShade(h, q, r); }
  else if (room && rtPane > 900.) { d = 4.; c = textureLod(uSceneTex, gl_FragCoord.xy / uResolution, uSceneMips).rgb; }                                // interior not in the ray tracing scene: mean of the last picture
  else { d = 6e4; vec4 e = farPano(r); c = skyRadianceHD(r) * (1. - e.a) + e.rgb; float x = length(r - uSunDir), f = max(uPixelAngle * 1.3, 1e-4), a = .00465;   // nothing in the way: the disc of the sun (or moon) itself
    if (x < a + f) { vec3 s = uSunE / (PI * a * a); c += s * min(1., 2e4 / max(luma(s), 1e-6)) * ((1. - smoothstep(a - f, a + f, x)) * (1. - e.a)); } }
  if (rtPane < d) c *= p.y < 6.9 ? ${vec(TYPES.retail.t0)} : ${vec(TYPES.facade.t0)};                                                     // out of the room again through another window
  o = vec4(min(c, vec3(3e4)), max(d, .01));
}`;

const ENV = /* glsl */`
/** mirror image without a ray: sky cube, the district as a ragged skyline 55 m away, plaza and street in front. Right in height for every storey */
vec3 mirrorEnv(vec3 p, vec3 r, float rough, out float dist) {
  vec3 c = envRadiance(r, rough); dist = 6e4; float h = max(length(r.xz), 1e-3), y = p.y + r.y / h * 55.; if (y > 22.) return c;
  vec2 q = p.xz + r.xz / h * 55.; float a = textureLod(uMacroTex, q * .0107, 1.).r, b = textureLod(uMacroTex, q * .083, 1.).g, house = smoothstep(.52, .56, a), top = mix(5. + 7. * b, 8.5 + 5. * step(.63, a), house), w = .35 + 55. * rough;
  vec3 back = skyIrradiance(normalize(vec3(-r.x, .15, -r.z))) + uSunE * max(-dot(uSunDir.xz, r.xz) / h, 0.) * .5; float lamp = uLampB.x * .006;
  vec3 far = back * mix(vec3(.05, .065, .03) * (.5 + b), vec3(.42, .39, .34), house) * INV_PI + lamp * vec3(.9, .7, .45);
  float k = smoothstep(-w, w, top - y); c = mix(c, far, k); if (k > .5) dist = 55. / h;
  if (r.y < 0.) { float t = (p.y + .9) / max(-r.y, 1e-3), e = t * h; vec3 up = skyIrradiance(vec3(0., 1., 0.)) + uSunE * max(uSunDir.y, 0.) * .7 + uLampB.x * .012; if (e < 55.) { c = mix(c, up * mix(vec3(.36, .34, .31), vec3(.12), smoothstep(9., 13., e)) * INV_PI, 1. - smoothstep(40., 55., e)); dist = t; } }
  return c;
}
`;

/** the pane that owns the pixel. Output = final radiance; a > 1: follow the mirror image, a - 1 metres away (see README, hdr.a) */
export const glassMain = ({ SKY }) => `${IN}${SKY}${SUN_TAP}${ENV}
uniform highp usampler2D uGlassG; uniform highp sampler2D uGlassL; layout(location=0) out vec4 o;
vec4 traced(ivec2 q) { return texelFetch(uGlassL, clamp(q, ivec2(0), ivec2(uResolution) - 1), 0); }
vec4 mirrorImage(ivec2 q) { // half rate: the pixels without a ray take the mean of their traced neighbours
  vec4 t = traced(q); if (t.a >= 0.) return t; vec4 a = traced(q + ivec2(1, 0)), b = traced(q - ivec2(1, 0)), c = traced(q + ivec2(0, 1)), d = traced(q - ivec2(0, 1)), w = step(vec4(.001), vec4(a.a, b.a, c.a, d.a)); return (a * w.x + b * w.y + c * w.z + d * w.w) / max(dot(w, vec4(1.)), 1e-3);
}
/** cover from a to b with soft edges of the size of a pixel */
float span(float x, float a, float b, float w) { return clamp((x - a) / w + .5, 0., 1.) * clamp((b - x) / w + .5, 0., 1.); }

/** roller screen or curtain behind the glass. d = view ray in the pane frame (z = into the room), E = daylight behind the glass (klx). rgb radiance, a cover. From the room (inside 1) they are drawn up: nobody wants the view blocked */
vec4 blind(vec2 p, vec2 s, vec3 d, float gap, float fp, vec3 E, float inside) {
  float D = mix(.115, .02, inside), w = max(fp, .0015), tone = vBl.z, cover, k = 1.; vec2 q = p + d.xy / d.z * D; if (gap * d.z < D) return vec4(0.);     // window frames in front of it stay visible
  vec3 room = vGc.w * vec3(.29, .18, .11) + .1 * E, front = mix(E * .8, room, inside), back = mix(room, E * .8, inside);                              // light on the side of the eye and on the other one
  vec3 col = mix(vec3(.80, .78, .74), vec3(.56, .57, .58), step(.5, fract(tone * 7.3))) * (.28 + .62 * tone), thin = mix(.07, .22, tone) * vec3(1., .94, .83);
  if (vBl.y < .5) { // roller screen: weave, guide gap left and right, bottom bar
    float y0 = s.y * (1. - mix(vBl.x, min(vBl.x, .22), inside)); cover = span(q.x, .022, s.x - .022, w) * span(q.y, y0, 99., w); float bar = span(q.y, y0, y0 + .028, w); k = mix(.94 + .06 * sin(q.y * 7. + vBl.w * 6.), .55, bar);
    return vec4((col * k * front + (1. - bar) * thin * back) * INV_PI, cover * mix(.95, 1., bar)); }
  float W = s.x * mix(.35 + .65 * vBl.x, .24, inside), x = vBl.w > .5 ? q.x : s.x - q.x, f = x / .105 + .35 * sin(x * 17. + vBl.w * 9.), fold = cos(6.2832 * f + .4 * sin(q.y * 3.)), a = 1. - smoothstep(.03, .09, w); // curtain: vertical folds
  cover = span(x, -.05, W + .01 * fold, w); k = .82 + .18 * fold * a; return vec4((vec3(.80, .77, .71) * k * front + vec3(.30, .27, .22) * (1.05 - .25 * fold * a) * back) * INV_PI, cover * .97);
}
/** dust and rain marks: diffuse cover 0..1. A thin film, streaks that run down from the upper frame, dust above the lower gasket and along the frame */
float dirt(vec2 p, vec2 s, float fp) {
  float l = log2(max(fp * 700., 1.)), z = vPane.z, a = textureLod(uMacroTex, vec2(p.x * 2.7 + z * 5., p.y * .037 + z * 13.7), l).g, b = textureLod(uMacroTex, vec2(p.x * .31 + z * 3., p.y * .21 + z * 7.), max(l - 3., 0.)).r, film = .4 + 1.2 * b; vec2 e = min(p, s - p), w = vec2(.055, .009) + .5 * fp;
  return .006 * film + .036 * smoothstep(.45, 1., a) * smoothstep(.25, .85, b) * (.3 + .7 * p.y / s.y) + (.0041 / w.x * exp(-p.y / w.x) * (.5 + a) + .00027 / w.y * exp(-min(e.x, e.y) / w.y)) * film;
}
float manifest(vec2 p, float kind, float fp) { // markings on partitions: 1 two rows of dots, 2 three thin lines, 3 frosted field between knee and eye height
  float w = max(fp, .001); if (kind < 1.5) { vec2 q = vec2(fract(p.x / .08) - .5, 0.) * .08; float a = p.y - 1.02, b = p.y - 1.52; return 1. - smoothstep(.015 - w, .015 + w, min(length(vec2(q.x, a)), length(vec2(q.x, b)))); }
  if (kind < 2.5) return max(span(p.y, 1., 1.012, w), max(span(p.y, 1.04, 1.052, w), span(p.y, 1.5, 1.512, w))); return smoothstep(.35, .62, p.y) * (1. - smoothstep(1.72, 2., p.y));
}

void main() {
  ivec2 px = ivec2(gl_FragCoord.xy); Pane s = pane(); if (abs(abs(uintBitsToFloat(texelFetch(uGlassG, px, 0).g)) - s.lz) > s.lz * 3e-4 + .002) discard;        // not the main pane here: drawn by the layer passes
  vec2 S = vPane.xy, scr = gl_FragCoord.xy / uResolution; int kind = int(vGd.x + .5); bool out_ = s.side > 0. && vInside < .5; vec3 R, T; glassRT(s.c, s.side > 0. ? vGa.rgb : vGb.rgb, vGa.rgb, vGc.rgb, R, T);

  // ---- what the pane mirrors
  float hit; vec3 L; vec3 r = reflect(s.rd, s.n);
  if (uGlassPar.x > 0.) { vec4 m = mirrorImage(px); L = m.rgb; hit = m.a;
#if QUALITY > 1
    if (vGa.w > 0. && S.x > 0.) { // image of the inner sheet, bulged the other way: look up the ray whose mirror direction fits
      vec3 dn = s.u * (s.sl.x - s.sl.z) + s.v * (s.sl.y - s.sl.w); dn *= s.side; vec3 dv = 2. * (dot(s.rd, dn) * s.n - dot(s.rd, s.n) * dn); vec4 q = uViewProj * vec4(uCamPos + s.rd + dv, 1.), g = traced(ivec2((q.xy / q.w * .5 + .5) * uResolution));
      if (g.a > 0.) L = mix(L, g.rgb, vGa.w * T.g / vGc.g); }
#endif
  } else { L = mirrorEnv(vW, r, 0., hit); if (s.room) { L = textureLod(uSceneTex, scr, min(5., uSceneMips)).rgb; hit = 4.; } }

  // ---- what is behind it
  vec4 bg = texelFetch(uSceneTex, px, 0); vec3 d = vec3(dot(s.rd, s.u), dot(s.rd, s.v), 0.); d.z = max(sqrt(max(1. - dot(d.xy, d.xy), 0.)), .02); float st = length(d.xy), toWorld = s.dist / s.lz;
#if QUALITY > 0
  if (s.lz < 10. && vGb.w > 0.) { // a plate shifts the view sideways: things close behind it jump at its edge. Samples in front of the pane are not valid
    vec3 b = uCamPos + s.rd * (bg.a * toWorld) + (s.u * d.x + s.v * d.y) * (vGb.w * (inversesqrt(1. - st * st * .43283) / 1.52 - 1. / d.z)); vec4 q = uViewProj * vec4(b, 1.); q = texelFetch(uSceneTex, clamp(ivec2((q.xy / q.w * .5 + .5) * uResolution), ivec2(0), ivec2(uResolution) - 1), 0); if (q.a > s.lz) bg = q; }
#endif
  if (s.drop.z > 0.) bg = mix(bg, textureLod(uSceneTex, scr - s.drop.xy * vec2(uResolution.y / uResolution.x, 1.) * s.side * .22, 3.), s.drop.z);  // a drop shows the whole view upside down
  float gap = max(bg.a - s.lz, 0.) * toWorld; vec3 fog = s.dist > 20. ? applyAerial(vec3(0.), vW) : vec3(0.), far = max(bg.rgb - fog, vec3(0.)), near = vec3(0.);

  // ---- daylight on the pane, for everything that scatters: dust, blinds, shadow boxes
  vec3 E = skyIrradiance(s.ng) * .92; float ns = dot(s.ng, uSunDir); if (ns > 0. && vInside < .5) E += uSunE * ns * sunTap(vW + s.ng * .03 + uSunDir * .05);
  float cover = 0.; // how much of the view is hidden by something that belongs to the pane
  if (kind == 1 && s.side > 0.) { // spandrel: the light on the panel behind came through the same glass; without geometry behind it a 7 cm deep box is drawn
    if (gap * d.z < .6) far *= vGc.rgb * .95;
    else { vec2 q = s.p + d.xy / d.z * .07, a = min(q, S - q); float e = min(a.x, a.y), k = e < 0. ? .35 : smoothstep(-.02, .16, S.y - q.y) * (.75 + .25 * smoothstep(0., .1, a.x)); near = vec3(.030, .052, .085) * INV_PI * E * vGc.rgb * k; far = vec3(0.); cover = 1.; }
  }
  if (vBl.x > 0. && kind == 0) { vec4 b = blind(s.p, S, d, gap, s.fp, E * vGc.rgb, step(s.side, 0.)); near = mix(near, b.rgb, b.a); far *= 1. - b.a; cover = b.a; }

  // ---- markings, cut edges
  float mark = kind == 4 && vGd.w > .5 && S.x > 0. ? manifest(s.p, vGd.w, s.fp) : 0.; mark = max(mark, vPb.w);
  if (mark > 0.) { vec3 soft = textureLod(uSceneTex, scr, clamp(log2(gap * .16 / max(s.lz * uPixelAngle, 1e-5)), 1., uSceneMips)).rgb, amb = textureLod(uSceneTex, scr, uSceneMips).rgb; far = mix(far, soft * .55 + amb * .38, mark); R *= 1. - mark * .6; }
  if (vGe.w > .5 && S.x > 0. && s.dist < 60.) { // the ray leaves through the cut edge of the glass instead of its back: deep green line
    vec2 q = s.p + d.xy * (vGb.w * inversesqrt(1. - st * st * .43283) / 1.52), a = min(q, S - q); float w = max(s.fp, .0008), e = 1. - smoothstep(-w, w, min(a.x, a.y)); vec3 amb = vInside > .5 ? textureLod(uSceneTex, scr, min(5., uSceneMips)).rgb * 1.4 : E * .5 * INV_PI; near = mix(near, vGe.rgb * amb, e); far *= 1. - e; }

  vec3 mir = R * L, thr = T * near;
  // ---- dust, rain marks, fingerprints
  float du = vGd.y * uGlassPar.y; if (du > 0. && S.x > 0. && s.dist < 90.) { float k = saturate(dirt(s.p, S, s.fp) * du * (1. - .8 * uWet)); mir *= 1. - k; thr = thr * (1. - k) + k * vec3(.52, .49, .44) * E * INV_PI * (s.side > 0. ? vec3(1.) : vGc.rgb); far *= 1. - k; }
#if QUALITY > 0
  if (vGd.z > 0. && uGlassPar.z >= 0. && s.dist < 14.) { vec2 q = S.x > 0. ? s.p : vUv; float k = saturate(textureLod(uArhArr, vec3(q * .83 + vPane.z * 3., uGlassPar.z), log2(max(s.fp * 850., 1.))).g * 3.4 - 1.08) * vGd.z * (S.y > 0. ? .25 + .75 * (1. - smoothstep(1.3, 1.9, s.p.y)) * smoothstep(.5, .9, s.p.y) : 1.);
    if (k > .01) { vec3 halo = textureLod(uSceneTex, scr, min(4., uSceneMips)).rgb; thr += k * .055 * (halo + L); mir *= 1. - .10 * k; far *= 1. - .10 * k; } }
#endif
  vec3 c = mir + thr; if (s.dist > 20.) c = applyAerial(c, vW); vec3 thro = T * far;
  // ---- two pictures slide over each other here, the history can follow only one. Following one drags the other along by v pixels: look up what would arrive here and take the smaller error (a smooth sky may slide over the lamps of a room, not the other way round)
  float cT = .05 * luma(thro), cM = .05 * luma(mir), dM = min(s.dist + hit, 6e4), dT = bg.a * toWorld; if (cover > .5) { cT = .3 * luma(thr); dT = s.dist + .1; }
#if QUALITY > 0
  vec4 pa = uPrevViewProj * vec4(s.rd, 0.), pb = uPrevViewProj * vec4(uCamPos, 1.), pm = pa * dM + pb, pt = pa * dT + pb; vec2 v = (pm.xy / pm.w - pt.xy / pt.w) * .5 * uResolution;
  if (dot(v, v) > .04) {
    if (cover <= .5) cT += luma(T * abs(textureLod(uSceneTex, scr + v / uResolution, 1.).rgb - bg.rgb));
    if (uGlassPar.x > 0.) { ivec2 q = px - ivec2(round(v)); if (uGlassPar.x < .75) q.x += (q.x + q.y + uFrame) & 1; vec4 g = traced(q); if (g.a > 0.) cM += luma(R * abs(g.rgb - L)); } }
#endif
  float a = cM > cT ? 1. + dM : cover > .5 ? 1. + dT : 1.;
  o = vec4(min(c + thro, vec3(6e4)), a);
  if (uGlassPar.w > .5) { int k = int(uGlassPar.w + .5); o.rgb = k == 1 ? mir : k == 2 ? thro + thr : k == 3 ? (s.n * .5 + .5) / max(uExposure, 1e-6) * .5 : k == 4 ? R / max(uExposure, 1e-6) * .5 : vec3(abs(s.sl.xy) * 200., 0.) / max(uExposure, 1e-6) * .5; }
}`;

/** panes in front of (uGlassLayer 1) and behind (-1) the main one: no ray; blended with src + dst * a */
export const glassLayer = ({ SKY }) => `${IN}${SKY}${ENV}
uniform highp usampler2D uGlassG; uniform float uGlassLayer; layout(location=0) out vec4 o;
void main() {
  float z = abs(uintBitsToFloat(texelFetch(uGlassG, ivec2(gl_FragCoord.xy), 0).g)), lz = 1. / gl_FragCoord.w; if (z == 0. || (uGlassLayer < 0. ? lz < z * 1.0003 + .002 : lz > z * .9997 - .002)) discard;
  Pane s = pane(); vec3 R, T; glassRT(s.c, s.side > 0. ? vGa.rgb : vGb.rgb, vGa.rgb, vGc.rgb, R, T); float hit; vec2 scr = gl_FragCoord.xy / uResolution;
  vec3 L = s.room ? textureLod(uSceneTex, scr, min(5., uSceneMips)).rgb : mirrorEnv(vW, reflect(s.rd, s.n), 0., hit), c = R * L; float t = luma(T);
  if (vGe.w > .5 && vPane.x > 0. && s.dist < 60.) { vec2 d = vec2(dot(s.rd, s.u), dot(s.rd, s.v)), q = s.p + d * (vGb.w * inversesqrt(1. - dot(d, d) * .43283) / 1.52), a = min(q, vPane.xy - q); float w = max(s.fp, .0008), e = 1. - smoothstep(-w, w, min(a.x, a.y));
    c = mix(c, c + vGe.rgb * (vInside > .5 ? textureLod(uSceneTex, scr, min(5., uSceneMips)).rgb * 1.4 : skyIrradiance(s.ng) * .5 * INV_PI) * T, e); t *= 1. - e; }
  if (s.dist > 20.) c = applyAerial(c, vW) - t * applyAerial(vec3(0.), vW);
  o = vec4(max(c, vec3(0.)), t);
}`;
