// Shader parts of the far view. Everything lies in three.js world space with the earth curvature already in the heights.
import { COMMON, VERTEX, G_DECL } from '../render/glsl/common.glsl.js';
import { FAR_SHADOW } from './far_shadow.js';

/** used while render/sky.js is missing: grey haze, flat sky */
export const SKY_FALLBACK = /* glsl */`
#ifndef SKY_GLSL
#define SKY_GLSL
vec3 skyRadiance(vec3 d) { return mix(vec3(2.2, 2.6, 3.0), vec3(.9, 1.7, 3.6), saturate(d.y * 1.6)); }
vec3 envRadiance(vec3 d, float r) { return skyRadiance(d); }
vec3 skyIrradiance(vec3 n) { return vec3(5.5, 7., 9.) * (.6 + .4 * n.y); }
vec3 aerialTransmittance(float d, float dy) { return exp(-d * vec3(.055, .085, .135)); }
vec3 applyAerial(vec3 c, vec3 p) { float d = distance(p, uCamPos) * .001; vec3 t = aerialTransmittance(d, 0.); return c * t + vec3(1.9, 2.4, 2.9) * (1. - t); }
#endif
`;

/** projection shared by all far shaders: beyond 18 km points slide along the view ray so that nothing reaches the far plane; uPano > 0 draws the cylindrical panorama for the mirrors instead */
export const FAR_VERTEX = /* glsl */`${VERTEX}
uniform vec4 uPano; // x 0 = normal view, else panorama: half widths of a tile per radian; y centre angle of the tile; z, w scale and offset of tan(elevation)
uniform vec3 uFarEye;
vec4 farPosition(vec3 p) {
  if (uPano.x > 0.) {
    vec3 d = p - uFarEye; float r = length(d.xz), a = atan(d.z, d.x) - uPano.y; a -= 6.28318530718 * floor(a / 6.28318530718 + .5);
    return vec4(a * uPano.x, (d.y / r) * uPano.z + uPano.w, abs(a) > 2.2 ? 2. : r / 50000. * 2. - 1., 1.); // what lies behind goes beyond the far plane on its own side: triangles across the seam behind the eye vanish and nothing is stretched over the picture
  }
  vec3 d = p - uCamPos; float l = length(d); if (l > 18000.) p = uCamPos + d * ((18000. + (l - 18000.) * .3) / l);
  return clipPosition(p);
}
`;

/** towns whose light stands over the horizon: far.js, uFarTown */ export const TOWNS = 4;
export const FAR_LIGHT = /* glsl */`${FAR_SHADOW}
uniform vec4 uFarAt; // plan metres: middle of the table of sunrise and sunset, middle of the map of street lamps
uniform sampler2D uSunVis; uniform vec4 uFarT; // x hour of the day, y 1 = the light source is the sun, z share of lit homes, w street lamps
uniform vec3 uFarSun; // sunlight in the open country (kilolux), not cut by the skyline of the building
float ridgeSun(vec3 p) { // the sun rises and sets behind the hills at a different minute for every place
  if (uFarT.y < .5) return 1.;
  vec2 q = (vec2(p.x, -p.z) - uFarAt.xy) / 24000. + .5; vec2 t = texture(uSunVis, q).rg * 24.;
  return smoothstep(t.x - .012, t.x + .035, uFarT.x) * (1. - smoothstep(t.y - .035, t.y + .012, uFarT.x));
}
uniform sampler2D uLampMap; uniform float uHaze;
vec3 streetLight(vec3 p) { // kilolux from the street lamps at the foot of p; beyond the map only the glow of the town
  vec2 q = (vec2(p.x, -p.z) - uFarAt.zw) / 4096.; float in_ = 1. - smoothstep(.47, .5, max(abs(q.x), abs(q.y))); vec2 e = texture(uLampMap, q + .5).rg; e *= e * .080 * in_; return uFarT.w * (vec3(1., .54, .19) * e.x * 1.35 + vec3(1., .82, .60) * e.y + vec3(.00045, .00036, .00024));
}
/** light of the towns in the haze, brightest towards each of them; d = unit direction */
uniform vec3 uGlow; uniform vec4 uFarTown[${TOWNS}]; // direction (x, z), how bright, how narrow
vec3 townGlow(vec3 d) {
  vec2 a = d.xz / max(length(d.xz), 1e-4); float e = max(d.y, 0.), s = .40; for (int i = 0; i < ${TOWNS}; i++) s += uFarTown[i].z * exp(uFarTown[i].w * (dot(a, uFarTown[i].xy) - 1.));
  return uGlow * s * (.72 * exp(-e / .045) + .28 * exp(-e / .16) * vec3(.80, .92, 1.15));
}
/** haze of a warm day over the bay: the air of the sky module, taken 'uHaze' times as thick in the distance; by day the hills 1 to 10 km away stand behind a bluer veil than the grey air at the horizon (measured on the drone panoramas) */
vec3 farAerial(vec3 c, vec3 p) {
  vec3 v = p - uCamPos; float d = length(v), k = min(mix(1., uHaze, smoothstep(150., 2500., d)), max(1., 39000. / d));
  vec3 veil = applyAerial(vec3(0.), uCamPos + v * k) * mix(vec3(1.), vec3(.80, 1.005, 1.19), smoothstep(.02, .30, uSunDir.y) * uFarT.y * smoothstep(200., 1500., d) * exp(-d / 16000.));
  c = c * aerialTransmittance(d * k * .001, v.y * k * .001) + veil; return uGlow.x > 0. ? c + townGlow(v / d) * (1. - exp(-d * .000045)) : c; // the lit air reaches far behind the ridge: only a small part of it lies in front of the hills
}
vec3 farLit(vec3 albedo, vec3 n, float sun, float ao, vec3 lamp) { return albedo * INV_PI * (uFarSun * (max(dot(n, uSunDir), 0.) * sun) + skyIrradiance(n) * ao + lamp); }
`;

export const NOISE = /* glsl */`
float vnoise(vec2 p) { vec2 i = floor(p), f = p - i; f *= f * (3. - 2. * f); return mix(mix(hash12(i), hash12(i + vec2(1., 0.)), f.x), mix(hash12(i + vec2(0., 1.)), hash12(i + 1.), f.x), f.y); }
`;

// Nothing out here needs ambient occlusion: the far view has no prepass and is drawn once, after everything near (only the moving vehicles write their flag for the TAA).
// ---------------------------------------------------------------- ground
export const terrainVS = /* glsl */`${G_DECL}${FAR_VERTEX}
out vec3 vW, vN;
void main() { vW = position; vN = normal; gl_Position = farPosition(position); }`;

export const terrainFS = sky => /* glsl */`${COMMON}${sky}${FAR_LIGHT}${NOISE}
layout(location=0) out vec4 o; in vec3 vW, vN;
uniform sampler2D uG0, uG1, uG2, uG3; uniform vec2 uGC; uniform vec4 uGH, uGS; uniform float uLod;
float canopy(vec2 a, float c, float seed, vec3 L) { // brightness of crowns that stand one behind the other: a = direction and height angle, c = width of a cell (radians), L = light from (side, above, eye); the mean is 1
  vec2 g = a / vec2(c, c * .60); float low = 1e9, r = .30;
  for (int j = 0; j < 9; j++) { float x = floor(g.x) + float(j % 3 - 1), up = fract(x * .7548777); vec2 i = vec2(x, floor(g.y + up) + float(j / 3 - 1)); vec3 h = hash33(vec3(i, seed)); vec2 m = i + .5 + (h.xy - .5) * vec2(.9, .8) - vec2(0., up), q = (g - m) / ((.50 + .30 * h.z) * vec2(1., 1.3)); float l = dot(q, q); if (l < 1. && m.y < low) { low = m.y; r = (.42 + .95 * max(0., dot(vec3(q, sqrt(1. - l)), L))) * (.72 + .5 * fract(h.z * 7.3)); } }
  return r / (.41 + max(.08, .30 * L.y + .54 * L.z));
}
vec4 lay(sampler2D t, vec2 q, float h, vec2 dx, vec2 dy, float s) { h *= 2.; vec4 c = textureGrad(t, q / h + .5, dx / h, dy / h); c.rgb /= s; return c; }
void main() {
  vec2 b = vec2(vW.x, -vW.z), q = b - uGC, dx = dFdx(b) * uLod, dy = dFdy(b) * uLod; float m = max(abs(q.x), abs(q.y)), d = distance(vW, uCamPos), px = max(length(dx), length(dy)), py = sqrt(abs(dx.x * dy.y - dx.y * dy.x));
  float w0 = 1. - smoothstep(uGH.x * .90, uGH.x * .985, m), w1 = 1. - smoothstep(uGH.y * .90, uGH.y * .985, m), w2 = 1. - smoothstep(uGH.z * .9, uGH.z * .985, m); vec4 c = vec4(0.);
  if (w2 < 1.) c = lay(uG3, q, uGH.w, dx, dy, uGS.w);
  if (w2 > 0. && w1 < 1.) c = mix(c, lay(uG2, q, uGH.z, dx, dy, uGS.z), w2);
  if (w1 > 0. && w0 < 1.) c = mix(c, lay(uG1, q, uGH.y, dx, dy, uGS.y), w1);
  if (w0 > 0.) c = mix(c, lay(uG0, q, uGH.x, dx, dy, uGS.x), w0);
  vec3 n = normalize(vN), V = normalize(uCamPos - vW); float wood = m < uGH.y ? min(1., c.a * 2.4) * step(c.a, .62) : 0., water = smoothstep(.62, .86, c.a), sun = ridgeSun(vW), ao = 1.; vec3 col; if (sun > .01 && m < 1800.) sun *= farShadow(vW, n);
  if (m > uGH.y * .9) wood = max(wood, smoothstep(-.012, .020, c.g - c.r) * (1. - smoothstep(.10, .17, c.g)) * (1. - water) * smoothstep(.99945, .9984, n.y) * smoothstep(uGH.y * .9, uGH.y, m)); // satellite: green and not flat = woods and scrub, thinner where it is paler
  c.rgb = mix(c.rgb, mix(vec3(.044, .062, .030), vec3(luma(c.rgb)) * vec3(.88, 1.06, .52), .45), wood * smoothstep(900., 2200., d) * .75); // young grass between the trees is paler than what one sees of it from the side: crowns hide it
  // --- grain where a pixel shows more than the picture holds
  float k = 1. - smoothstep(.10, .5, py); if (k > 0.) c.rgb *= 1. + k * (.24 * (vnoise(b * 3.7) - .5) + .30 * (vnoise(b * 11.) - .5));
  // --- woods: stands of different trees, then crowns as a cell pattern with a round normal per tree that fades to its average before it gets finer than a pixel
  if (wood > .02) {
    float p1 = vnoise(b * .021 + 7.), p2 = vnoise(b * .0067 + 3.), s = 6.2, f = 1. - smoothstep(.30, 1.0, py / s * 1.7); c.rgb *= mix(vec3(1.), mix(vec3(.86, .96, 1.02), vec3(1.16, 1.06, .88), p1) * (.80 + .40 * p2) * mix(.52, .92, smoothstep(-.5, .9, dot(V, uSunDir))), wood); // towards the sun one looks at the shaded side of the crowns, the satellite saw the bright one
    vec2 g = b / s, i0 = floor(g); float best = 9.; vec2 dv = vec2(0.); float id = 0.;
    if (f > 0.) for (int j = 0; j < 9; j++) { vec2 i = i0 + vec2(j % 3 - 1, j / 3 - 1); vec3 r = hash33(vec3(i, 3.)); if (fract(r.z * 7.31) > wood * 1.15) continue; vec2 e = i + .5 + (r.xy - .5) * .8 - g; float l = dot(e, e) / (.50 + .75 * r.z); if (l < best) { best = l; dv = e; id = r.z; } }
    vec3 cn = normalize(vec3(-dv.x * 1.5, 1., dv.y * 1.5)); float crown = smoothstep(.60, .30, best); vec3 open_ = mix(c.rgb * 1.5 + vec3(.014, .008, 0.), c.rgb * .66, smoothstep(.55, .95, wood)), tree_ = c.rgb * mix(.62, 1., wood) * (.84 + .36 * id); c.rgb = mix(c.rgb, mix(open_, tree_, crown), f * smoothstep(.02, .25, wood));
    if (f < 1.) { // farther away one looks at the slopes from the side: rows of crowns as they are seen from the building, fixed in the direction and height angle from there, never finer than three pixels
      vec2 e = vW.xz - vec2(uFarAt.x, -uFarAt.y); float D = length(e), lv = log2(max(6.5 / D, 3.2 * uPixelAngle) * 1024.), l0 = floor(lv), t = smoothstep(.2, .8, lv - l0), w = wood * (1. - f) * smoothstep(12000., 7000., d);
      vec2 a = vec2(atan(e.y, e.x), (vW.y - 30.) / D); vec3 ez = vec3(-e.x, 0., -e.y) / D, L = normalize(uSunDir * step(0., uSunDir.y) * sun * 1.2 + vec3(0., 1., 0.)); L = vec3(dot(L, vec3(ez.z, 0., -ez.x)), L.y, dot(L, ez));
      float c0 = exp2(l0) / 1024., k = t < 1. ? canopy(a, c0, l0, L) : 1.; if (t > 0.) k = mix(k, canopy(a, c0 * 2., l0 + 1., L), t); c.rgb *= mix(vec3(1.), vec3(.90, .99, 1.12) * k, w); }
    n = normalize(mix(n, normalize(n + (cn - vec3(0., 1., 0.)) * .7), wood * f * crown)); ao = mix(1., mix(.84, mix(.62, 1., crown), f), wood);
  }
  vec3 lamp = uFarT.w > .001 ? streetLight(vW) : vec3(0.);
  col = farLit(c.rgb, n, sun, ao, lamp);
  if (water > .01) { // lakes, river, sea
    float a = 1. / (1. + py * 1.4); vec2 w = vec2(vnoise(b * .9 + uTime * .35) - .5, vnoise(b * .9 + 19. - uTime * .3) - .5) * .05 + vec2(vnoise(b * 2.3 - uTime * .6) - .5, vnoise(b * 2.3 + 7. + uTime * .5) - .5) * .03; vec3 wn = normalize(vec3(w.x * a, 1., w.y * a)), R = reflect(-V, wn); R.y = abs(R.y) + .01; R = normalize(R);
    float F = .02 + .98 * pow5(1. - saturate(dot(wn, V))), al = mix(.06, .16, smoothstep(300., 4000., d)), h = saturate(dot(wn, normalize(V + uSunDir))), D = al * al / (PI * sq(h * h * (al * al - 1.) + 1.)); vec3 body = mix(vec3(.010, .022, .026), vec3(.012, .030, .040), step(uGH.y, m));
    vec3 wc = body * INV_PI * (uFarSun * max(uSunDir.y, 0.) * sun + skyIrradiance(vec3(0., 1., 0.))) * 1.6 + skyRadiance(R) * min(F, .75) + uFarSun * sun * min(D * F * .25 / max(.08, dot(wn, V)), 2.); col = mix(col, wc, water);
  }
  o = vec4(farAerial(col, vW), 1.);
}`;


// ---------------------------------------------------------------- houses
export const cityVS = /* glsl */`${G_DECL}${FAR_VERTEX}
in vec4 aN, aC, aS; in vec2 aUV; out vec3 vW, vN; out vec2 vUV; flat out vec4 vC, vS; flat out float vTop;
void main() { vW = position; vN = aN.xyz; vUV = aUV; vC = aC; vS = aS * 255.; vTop = aN.w * 127.; gl_Position = farPosition(position); }`;

export const cityFS = sky => /* glsl */`${COMMON}${sky}${FAR_LIGHT}${NOISE}
layout(location=0) out vec4 o; in vec3 vW, vN; in vec2 vUV; flat in vec4 vC, vS; flat in float vTop;
uniform highp sampler2DArray uFac; uniform float uWin; // facades: r brightness / 1.6, g glass, b relief, a share of the wall colour; strength of the lit windows
void main() { // vS: style, building, wall, kind (0 wall, 1 plain surface, 2 roof, 3 solar panel)
  vec3 n = normalize(vN), V = normalize(uCamPos - vW); vec3 wall = srgbToLinear(vC.rgb) * vec3(.92, 1.01, 1.14); // the colours were read off photos with a cooler white
  float sun = ridgeSun(vW); if (sun > .01 && dot(n, uSunDir) > 0.) sun *= farShadow(vW, n); float ao = 1., glass = 0., lit = 0.; vec3 alb = wall, em = vec3(0.); vec2 dx = dFdx(vUV), dy = dFdy(vUV); float fp = max(length(dx), length(dy));
  if (vS.w < .5) {
    vec2 id = floor(vUV), cell = id + vec2(floor(vS.z * 3.), floor(vS.y)); vec3 uv = vec3((vUV + vec2(mod(vS.z, 8.), mod(vS.y, 8.))) / 8., vS.x); vec4 t = textureGrad(uFac, uv, dx / 8., dy / 8.);
    float in_ = smoothstep(-.02, .02, vUV.y) * (1. - smoothstep(vTop - .02, vTop + .02, vUV.y)); t = mix(vec4(.625, 0., .5, 1.), t, in_);
    float g0 = vUV.y < 1. && vUV.y > 0. ? 1. : 0.; // ground floor: pillars and dark entrances under the older blocks
    if (g0 > .5 && (vS.x < .5 || vS.x > 7.5 && vS.x < 9.5)) { float p = smoothstep(.10, .16, abs(fract(vUV.x) - .5) * 2. < .84 ? .3 : 0.) * smoothstep(.92, .86, vUV.y); t = mix(t, vec4(.16, .12, .15, .6), p * .8); }
    vec3 Ts = normalize(vec3(-n.z, 0., n.x)); float su = dot(uSunDir, Ts), sv = uSunDir.y, sn = dot(uSunDir, n), rel = (t.b - .5) * 3., sh = 1.;
    if (sn > .01 && fp < .6) { vec2 st = vec2(su / 3.3, sv / 3.) / max(sn, .12); for (int i = 1; i <= 3; i++) { float h = float(i) * .34; float q = (textureGrad(uFac, uv + vec3(st * h / 8., 0.), dx / 8., dy / 8.).b - .5) * 3.; sh = min(sh, 1. - smoothstep(.02, .25, q - rel - h)); } } // balconies and sills shade what lies behind them
    sun *= mix(1., sh, 1. - smoothstep(.25, .6, fp));
    alb = mix(vec3(.60, .60, .585), wall, t.a) * t.r * 1.6 * (.9 + .2 * hash12(vS.yz)); glass = t.g; ao = mix(.62, 1., smoothstep(0., 2.2, vUV.y)) * (1. + min(0., rel) * .22);
    // homes: every window has its own evening; where windows are smaller than a pixel neighbours share one draw
    float lv = max(0., log2(max(fp * 1.4, 1.))), l0 = floor(lv), f = lv - l0; vec3 r0 = hash33(vec3(floor(cell / exp2(l0)), vS.y + l0 * 7.)), r1 = hash33(vec3(floor(cell / exp2(l0 + 1.)), vS.y + l0 * 7. + 7.)); float n0 = exp2(2. * l0), p = uFarT.z * (vS.x > 3.5 && vS.x < 7.5 ? .35 : 1.);
    float a0 = l0 < .5 ? step(r0.x, p) : max(0., p + (r0.x - .5) * 3.46 * sqrt(p * (1. - p) / n0)), a1 = max(0., p + (r1.x - .5) * 3.46 * sqrt(p * (1. - p) / (n0 * 4.))); lit = mix(a0, a1, f); vec3 warm = mix(vec3(1., .56, .20), vec3(1., .82, .58), r0.y * r0.y); em = warm * lit * uWin * mix(.022, .13, r0.z * r0.z) * glass * smoothstep(.35, .55, 1. - .5 * t.r);
  } else if (vS.w > 1.5 && vS.w < 2.5) { // roofs; flat ones carry metres along and across the house: halls, offices and schools with fields of solar panels
    alb *= .82 + .3 * vnoise(vW.xz * .35 + vS.y) + .1 * (vnoise(vW.xz * 2.1) - .5); float r = hash12(vec2(vS.y, vS.x + 3.));
    if (vUV.x > 0. && (vS.x > 4.5 && vS.x < 5.5 && r < .55 || (vS.x > 3.5 && vS.x < 4.5 || vS.x > 5.5 && vS.x < 6.5) && r < .35)) { vec2 B = vec2(16., 10.5), k = floor(vUV / B), q = vUV - k * B; if (hash12(k + vS.y * 3.) < .74) { float w = fract(q.y / 2.1), p = mix(smoothstep(.04, .10, w) * (1. - smoothstep(.76, .82, w)), .70, smoothstep(.35, 1., fp)) * step(.9, q.x) * step(q.x, 15.1) * step(.3, q.y) * step(q.y, 10.2); alb = mix(alb, vec3(.018, .025, .048), p); glass = p * .8; } }
  }
  vec3 lamp = uFarT.w > .001 ? (streetLight(vW + n * 4.) * 1.1 + uFarT.w * vec3(.0012, .0009, .0005)) * exp(-max(0., vUV.y) * .45) * (vS.w < .5 ? 1. : .1) : vec3(0.);
  vec3 col = farLit(alb * (1. - glass * .45), n, sun, ao, lamp); // curtains, blinds and light walls behind the panes
  if (vS.w > 2.5) { glass = 1.; col = farLit(vec3(.02, .03, .06), n, sun, 1., vec3(0.)); }
  if (glass > .01) { vec3 R = reflect(-V, n); float F = .05 + .85 * pow5(1. - saturate(dot(n, V))); vec3 e = R.y > 0. ? skyRadiance(normalize(vec3(R.x, max(R.y, .02), R.z))) : vec3(0.); if (R.y <= .02) e = skyIrradiance(vec3(0., 1., 0.)) * .045; col += e * F * glass + uFarSun * sun * min(12., pow(saturate(dot(R, uSunDir)), 900.) * 60.) * F * glass; }
  o = vec4(farAerial(col + em, vW), 1.);
}`;


// ---------------------------------------------------------------- trees: one card that always faces the eye
export const treeVS = /* glsl */`${G_DECL}${FAR_VERTEX}
in vec4 aT, aA; out vec3 vW; out vec2 vUV; flat out vec4 vA; flat out vec3 vR, vF; out float vH;
void main() { // aT: foot x y z (building frame), height; aA: crown radius / 12, species, tone, random (four pictures per species, mirrored at random)
  vec3 p = vec3(aT.x, aT.z, -aT.y), eye = uPano.x > 0. ? uFarEye : uCamPos; vec3 f = eye - p; f.y = 0.; f = normalize(f); vec3 r = vec3(f.z, 0., -f.x); float R = aA.x * 12. * 1.06, s = floor(aA.y * 255. + .5), v = aA.w > .5 ? 1. : 0., fl = fract(aA.w * 7.3) > .5 ? 1. : -1.;
  vec2 c = position.xy; vW = p + r * (c.x * R) + vec3(0., (c.y - (s < 5. ? s > 3.5 ? .02 : .11 : s > 6.5 ? .08 : s < 5.5 ? .07 : 0.)) * aT.w, 0.); // most crowns begin low above the ground
  vUV = vec2((s * 2. + v + .5 + c.x * fl * .49) / 16., (fract(aA.w * 3.17) > .5 ? .5 : 0.) + .003 + c.y * .494); vA = aA; vR = r * fl; vF = f; vH = c.y; gl_Position = farPosition(vW);
}`;
/** cover: the picture has several samples per pixel, and the edge of a leaf takes as many of them as it covers; the quick one has a single sample (uCutAt, quick.js) and no smoothing of the edges here (alpha .9) */
export const treeFS = (sky, cover = false) => /* glsl */`${COMMON}${sky}${FAR_LIGHT}
layout(location=0) out vec4 o; in vec3 vW; in vec2 vUV; flat in vec4 vA; flat in vec3 vR, vF; in float vH; uniform sampler2D uCardA, uCardN; uniform float uCut;${cover ? ' uniform float uCutAt;' : ''}
void main() {
  vec4 a = texture(uCardA, vUV); ${cover ? 'float part = uCut > 0. ? step(uCut, a.a) : clamp((a.a - .22) * 2., 0., 1.); if (part < uCutAt) discard;' : 'if (a.a < (uCut > 0. ? uCut : .22 + .5 * blueNoise(gl_FragCoord.xy, 5))) discard;'}
  vec4 t = texture(uCardN, vUV); vec3 q = normalize(t.xyz * 2. - 1.); float R = vA.x * 12.; vec3 n = normalize(vR * q.x + vec3(0., q.y, 0.) + vF * q.z); vec3 alb = a.rgb / 2.5 * mix(vec3(.58, .60, .55), vec3(1.16, 1.07, .98), vA.z) * mix(vec3(1.14, 1., .84), vec3(.92, 1., 1.02), fract(vA.w * 13.7)); alb = mix(vec3(luma(alb)) * vec3(1.02, 1.02, .86), alb, .78) * vec3(.92, 1., 1.06);
  if (vA.z < .004 && vA.x < .29) alb = luma(alb) * mix(vec3(2.50, 1.97, 1.45), vec3(2.40, 1.72, 1.26), fract(vA.w * 29.3)); else if (vA.y * 255. < 1.5 && fract(vA.w * 41.3) > .93) alb *= vec3(2.1, 1.65, .80); /* dry tamarisks and brown bushes; some trees in yellow-green young leaves */ float ao = t.a, sun = ridgeSun(vW), nl = dot(n, uSunDir); if (sun > .01) sun *= farShadow(vW + uSunDir * R * 1.25 + vF * R * .4, vec3(0.));
  vec3 E = uFarSun * sun * (.62 * max(nl, 0.) + (.30 * saturate(nl * .5 + .5) + .22 * max(-nl, 0.)) * mix(.5, 1., ao)) + skyIrradiance(normalize(n + vec3(0., .35, 0.))) * mix(.35, 1., ao); if (uFarT.w > .001) E += streetLight(vW + vF * R) * 1.6 * (1. - .75 * vH);
  o = vec4(farAerial(alb * INV_PI * E, vW), ${cover ? 'uCutAt > .1 ? .9 : part' : '1.'});
}`;

// ---------------------------------------------------------------- thin things: cables, lattice masts, posts. At least 1.2 pixels wide, thinner ones become transparent instead
export const wireVS = sky => /* glsl */`${COMMON}${sky}${FAR_VERTEX}${FAR_LIGHT}
in vec3 aA, aB; in float aW; in vec4 aC; out vec4 vE; out float vD;
void main() {
  vec3 p = vec3(aA.x, aA.z, -aA.y), q = vec3(aB.x, aB.z, -aB.y); vec4 a = farPosition(p), b = farPosition(q); if (a.w < 1. || b.w < 1.) { gl_Position = vec4(2., 2., 2., 1.); return; }
  vec2 h = uResolution * .5, d = b.xy / b.w * h - a.xy / a.w * h; float l = length(d); d = l > .01 ? d / l : vec2(1., 0.); vec4 c = position.x < .5 ? a : b; vec3 P = position.x < .5 ? p : q; float px = aW / (distance(P, uCamPos) * uPixelAngle), w = max(px, 1.2);
  c.xy += (vec2(-d.y, d.x) * position.y * w * .5 + d * (position.x * 2. - 1.) * min(.5, w * .3)) / h * c.w; gl_Position = c;
  vec3 col = srgbToLinear(aC.rgb) * INV_PI * (uFarSun * ridgeSun(P) * .42 + skyIrradiance(vec3(0., .2, 0.)) * .9); vE = vec4(farAerial(col, P), min(1., px / w)); }`;
export const wireFS = /* glsl */`precision highp float; layout(location=0) out vec4 o; in vec4 vE; void main() { o = vE; }`;

// ---------------------------------------------------------------- vehicles
/** kinds: 0 car, 1 van, 2 lorry, 3 bus, 4 railway coach; two boxes each (body + cabin, load + cab, body + roof unit): x0, x1, half width, z at the foot and at the top, metres */
const VEHICLE = /* glsl */`
const vec4 LO[10] = vec4[10](vec4(-2.22, 2.20, .88, .05), vec4(-1.95, 1.10, .82, .84), vec4(-2.33, 2.31, .94, .05), vec4(-2.20, 1.30, .88, 1.), vec4(-6.3, 3.9, 1.25, .1), vec4(4.2, 6.2, 1.2, .1), vec4(-6., 6., 1.26, .1), vec4(-4., -1., .8, 3.08), vec4(-13., 13., 1.45, .15), vec4(-9., 9., .9, 4.18));
const vec4 HI[10] = vec4[10](vec4(-2.18, 1.95, .87, .84), vec4(-1.30, .28, .62, 1.42), vec4(-2.30, 2.12, .93, 1.), vec4(-1.95, .45, .74, 1.74), vec4(-6.3, 3.9, 1.25, 3.8), vec4(4.2, 5.95, 1.15, 3.2), vec4(-6., 6., 1.22, 3.1), vec4(-4., -1., .75, 3.4), vec4(-13., 13., 1.38, 4.2), vec4(-9., 9., .8, 4.45));`;
export const carVS = /* glsl */`${G_DECL}${FAR_VERTEX}${VEHICLE}
in vec4 aP, aL; in vec2 aK; out vec3 vW, vN, vL; flat out vec4 vA; flat out vec2 vK;
void main() { // aP: foot x y z, heading; aL: kind, paint, random, load; aK: face, box
  if (aP.z < -9e3) { gl_Position = vec4(2., 2., 2., 1.); return; } int i = int(aL.x + .5) * 2 + int(aK.y + .5); vec4 a = LO[i], b = HI[i], q = position.z > .5 ? b : a; vec3 l = vec3(position.x > .5 ? q.y : q.x, position.y * q.z, q.w); float h = b.w - a.w;
  vec3 m = aK.x < .5 ? vec3(h, 0., a.y - b.y) : aK.x < 1.5 ? vec3(-h, 0., b.x - a.x) : aK.x < 3.5 ? vec3(0., position.y * h, a.z - b.z) : vec3(0., 0., 1.); m = normalize(m); vL = l; float c = cos(aP.w), t = sin(aP.w);
  vec3 p = aP.xyz + vec3(l.x * c - l.y * t, l.x * t + l.y * c, l.z), n = vec3(m.x * c - m.y * t, m.x * t + m.y * c, m.z); vW = vec3(p.x, p.z, -p.y); vN = vec3(n.x, n.z, -n.y); vA = aL; vK = aK; gl_Position = farPosition(vW); }`;
export const carFS = sky => /* glsl */`${COMMON}${sky}${FAR_LIGHT}
layout(location=0) out vec4 o; in vec3 vW, vN, vL; flat in vec4 vA; flat in vec2 vK;
vec3 paint(float i) { return i < 3. ? vec3(.72, .72, .70) : i < 4. ? vec3(.36, .37, .38) : i < 5. ? vec3(.14, .145, .15) : i < 6. ? vec3(.02, .02, .022) : i < 7. ? vec3(.03, .06, .16) : i < 8. ? vec3(.30, .025, .02) : i < 9. ? vec3(.10, .16, .22) : vec3(.42, .36, .27); }
vec3 load(float i) { return i < 2. ? vec3(.70, .70, .68) : i < 3. ? vec3(.40, .05, .035) : i < 4. ? vec3(.05, .13, .30) : i < 5. ? vec3(.55, .36, .05) : i < 6. ? vec3(.30, .31, .32) : i < 7. ? vec3(.06, .22, .12) : vec3(.58, .52, .42); }
void main() {
  vec3 n = normalize(vN), V = normalize(uCamPos - vW); float k = vA.x, z = vL.z, f = vK.x, top = step(3.5, f), side = step(1.5, f) - top, second = step(.5, vK.y), sun = ridgeSun(vW), glass = 0.; if (sun > .01) sun *= farShadow(vW + vec3(0., .8, 0.), n); vec3 a = paint(vA.y);
  if (k < 1.5) { glass = second * (1. - top); if (side > .5) a = mix(a, vec3(.015), smoothstep(.40, .33, length(vec2(abs(vL.x + .05) - 1.36, z - .33)))); a = mix(a, vec3(.015), smoothstep(.27, .20, z)); }  // windows all round, wheels, the dark gap over the road
  else if (k < 2.5) { if (second < .5) a = z < .95 ? vec3(.018) : load(vA.w); else { glass = step(f, .5) * step(1.7, z) * step(z, 2.75); if (z < .5) a = vec3(.018); } }
  else if (k < 3.5) { a = second > .5 ? vec3(.45) : vA.w < 3.5 ? vec3(.62, .64, .62) : vec3(.05, .25, .16); glass = (1. - top) * (1. - second) * step(1.45, z) * step(z, 2.6); if (z < .45) a = vec3(.018); }
  else { a = z < .85 ? vec3(.02) : z < 1.7 ? vec3(.03, .06, .18) : vec3(.66, .67, .68); if (vA.w > 6.5 && vL.x > 7.8) a = vec3(.45, .05, .04); glass = side * (1. - second) * step(2.2, z) * step(z, 3.1) * step(.18, abs(fract(vL.x * .327) - .5) * 2.); }
  if (glass > .5) a = vec3(.014);
  vec3 R = reflect(-V, n); float F = (glass > .5 ? .06 : .04) + .9 * pow5(1. - saturate(dot(n, V))), c = luma(a) < .0185 && glass < .5 ? 0. : 1.; vec3 e = R.y > 0. ? envRadiance(R, glass > .5 ? .02 : .12) : skyIrradiance(vec3(0., 1., 0.)) * .05; vec3 H = normalize(V + uSunDir); float al = glass > .5 ? .035 : .075, nh = saturate(dot(n, H)), D = al * al / (PI * sq(nh * nh * (al * al - 1.) + 1.));
  vec3 col = farLit(a, n, sun, mix(.45, 1., smoothstep(0., 1.1, z)), uFarT.w > .001 ? streetLight(vW) : vec3(0.)) + c * F * (e + uFarSun * sun * min(D * .25, 6.) * step(0., dot(n, uSunDir))); if (glass > .5 && k > 2.5) col += vec3(.10, .085, .06) * uFarT.w * .5;
  o = vec4(farAerial(col, vW), 1.);
}`;
export const carDepthFS = /* glsl */`${COMMON} in vec3 vN; uniform float uMove; layout(location=0) out vec4 o; layout(location=1) out vec4 gloss; void main() { o = vec4(octEncode(normalize(mat3(viewMatrix) * vN)), .35, uMove); gloss = vec4(0.); }`;

// ---------------------------------------------------------------- lamps: points of light with their real luminous intensity; the halo of the bright ones comes from the glare of the picture
export const lampVS = sky => /* glsl */`${COMMON}${sky}${FAR_VERTEX}
in vec4 aL, aC; in vec3 aH; out vec3 vE; uniform vec4 uFarT; uniform float uSize, uHaze;
void main() { // aL: x y z (building frame), strength; aC: colour, kind 1 lamp, 2 warning light, 3 vehicle: aH = where it heads; uSize: width of a point at half its strength in pixels. What a point has above 20 times white only makes its disc wider: it is taken off. Drawn a little nearer on the same line of sight, so that masts and car bodies do not hide their own light
  vec3 p = vec3(aL.x, aL.z, -aL.y), v = p - uCamPos; float d = length(v), kind = floor(aC.w * 255. + .5), s = aL.w * .25; gl_Position = farPosition(p - v / d * min(d * .1, kind > 2.5 ? 7. : 1.5)); vec3 c = srgbToLinear(aC.rgb);
  if (kind > 2.5) { float f = dot(normalize(-v.xz), vec2(aH.x, -aH.y)); c = f > 0. ? vec3(1., .93, .80) : vec3(1., .035, .02); s *= f > 0. ? .30 + 2.6 * pow(f, 6.) : .20 * (.5 + .5 * abs(f)); }
  else if (kind < 1.5) s *= mix(.5, hash12(aL.xy) < .13 ? 8. : .8, smoothstep(1200., 5000., d)); // kilocandela towards the horizon: modern street lamps are cut off above 80 degrees and send 100 to 300 cd; far away one point stands for several lamps, and one in eight is an old lamp or a floodlight that looks towards the eye
  vE = c * s * uFarT.w / (d * d * sq(uPixelAngle * uSize) * 1.133) * aerialTransmittance(d * .001 * mix(1., uHaze, smoothstep(150., 2500., d)), v.y * .001); vE /= 1. + max3(vE) * uExposure / 20.; gl_PointSize = uSize * 4.; if (uFarT.w < .01 || d < 120. || aL.z < -9e3) gl_Position = vec4(2., 2., 2., 1.); }`;
export const lampFS = /* glsl */`precision highp float; layout(location=0) out vec4 o; in vec3 vE; void main() { vec2 p = (gl_PointCoord - .5) * 4.; o = vec4(vE * exp(-dot(p, p) * 2.773), 0.); }`;

// ---------------------------------------------------------------- glow of the towns over the horizon: a low band behind everything, added to the sky
export const glowVS = /* glsl */`${G_DECL}${FAR_VERTEX}
out vec3 vD; void main() { vD = position; gl_Position = farPosition((uPano.x > 0. ? uFarEye : uCamPos) + position * 54000.); }`;
export const glowFS = sky => /* glsl */`${COMMON}${sky}${FAR_LIGHT}
layout(location=0) out vec4 o; in vec3 vD; void main() { vec3 d = normalize(vD); o = vec4(townGlow(d) * (1. - smoothstep(.40, .52, d.y)), 0.); }`;
