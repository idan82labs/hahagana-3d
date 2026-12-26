// Clouds: three layers rendered into a hemisphere map (hemi-octahedral, see HEMI_GLSL) that the dome, the glass and the environment cube read.
//   cumulus      ray-marched volume 1-3 km, placed by a coverage map (the composition is ours, not random)
//   altocumulus  ray-marched thin slab around 6.8 km (high enough to stay lit after sunset), height field from the cell / streak maps
//   cirrus       two thin fibrous sheets around 10.5 km: the last clouds to glow, pink above the hero views at the default time
//   veil         soft streaks at 12 km in the blue hour of a clear evening, south to west (VEIL_GLSL): the bright sky that the front on the street mirrors
// Light: sun through the atmosphere at the cloud's own position (so high clouds keep glowing after sunset), multiple-scattering octaves,
// sky + ground ambient as first-order SH per layer (sunset glow on the side faces), aerial perspective from the sky-view tables, city light at night.
import { float as f } from './gpu.js';
import { ATMO_GLSL, SKYVIEW_GLSL, FILTER_GLSL, VEIL_GLSL, LAYER_ALT } from './atmosphere.glsl.js';

export const HEMI_GLSL = /* glsl */`
vec2 hemiOct(vec3 d) { vec2 p = d.xz / (abs(d.x) + abs(d.z) + max(d.y, 0.)); return vec2(p.x + p.y, p.x - p.y) * .5 + .5; }
vec3 hemiOctInv(vec2 uv) { vec2 e = uv * 2. - 1., p = vec2(e.x + e.y, e.x - e.y) * .5; return normalize(vec3(p.x, max(0., 1. - abs(p.x) - abs(p.y)), p.y)); }
`;
/** the veil with its streaks: broad bands and soft fibres along the wind, which run together towards the sunset; at its edge it dissolves into single fibres. Needs VEIL_GLSL and the four uniforms */
export const VEIL_STREAKS_GLSL = /* glsl */`
float veilStreaks(vec3 d, float e) { // mean 1; e = strength of the veil here
  const float r = 6360., h = 1.525e+05; float t = -r * d.y + sqrt(r * r * d.y * d.y + h), lod = max(0., log2(t * uPixel / sqrt(max(d.y, .03)) * 9.309)); // 12 km high
  vec2 p = d.xz * t + uWindI, q = vec2(dot(p, uAxis), dot(p, vec2(-uAxis.y, uAxis.x))) * .009091; float a = textureLod(uWx, q * .41 + vec2(.57, .21), max(lod - 1.3, 0.)).a - .49, w = a * .2;
  float z = (textureLod(uWx, q + vec2(.13, w + .13), max(lod, 1.3)).b - .492) * 4.012 + a * 4.94 + (textureLod(uWx, q * vec2(2.1, 2.7) + vec2(.31, 2. * w + .71), max(lod + 1.3, 1.3)).b - .492) * 1.404
    + (textureLod(uWx, q * vec2(.7, 1.4) + vec2(.11, .43), max(lod, 1.)).a - .49) * 1.976, k = mix(2.2, 1.2, e) * mix(.4, 1., smoothstep(.03, .24, d.y));
  return max(0., 1. + k * z) / (.5 + .3989 * k + .1995 / k); // the divisor keeps the mean when the gaps are cut off at 0
}
/** in units of uSkyPar.x */
vec3 veil(vec3 d) { if (uSkyPar.y <= 0. || d.y <= 0.) return vec3(0.); vec3 k = veilShape(d); return k.y > 0. ? veilColor(k, veilStreaks(d, k.y)) * uSkyPar.y : vec3(0.); }
`;
export const CLOUDS_GLSL = /* glsl */`${ATMO_GLSL}${SKYVIEW_GLSL}${FILTER_GLSL}${VEIL_GLSL}
uniform highp sampler3D uN3; uniform sampler2D uWx, uCumMap, uMask;
uniform vec4 uCum;      // base km, max top km, extinction 1/km, amount 0..1
uniform vec4 uAlt;      // altitude km, half thickness km, extinction 1/km, cover 0..1
uniform vec4 uAltB;     // streak share 0..1, softness, patchiness, map scale 1/km
uniform vec4 uCir;      // altitude km, optical depth, cover, map scale 1/km
uniform vec2 uWindC, uWindA, uWindI, uAxis; // drift (km), cos/sin of the streak direction
uniform vec4 uAmb[9];   // per layer (3x): mean radiance, gradient along +y, gradient along the sun azimuth (spectral bands)
uniform vec4 uTrack;    // celestial pole (world), sine of the sun's declination: the sun moves along dot(d, pole) = w
uniform vec3 uGap;      // how far the high clouds open along the low sun track: x east, y west; z = busy sky 0..1
uniform vec2 uEast;     // horizontal unit vector towards east
uniform float uPixel, uJit; uniform int uSteps; // angular size of a map texel (rad), jitter offset, step limit (a uniform keeps compilers from unrolling)
const float RC = RG + H0;
float altAt(float t, float y) { float q = H0 * (2. * RG + H0) + t * t + 2. * RC * y * t; return q / (RG + sqrt(RG * RG + q)); }
/** transmittance of the clear air between the camera and altitude alt along the ray */
vec4 airTo(float y, float t, float alt) { float r = RG + alt; return exp(min(vec4(0.), opticalDepth(r, (RC * y + t) / r) - opticalDepth(RC, y))); }
vec4 sunCloud(float t, float alt, float nu) { float r = RG + alt; return sunAt(r, (RC * uSkySun.y + t * nu) / r); }
float ign(vec2 p) { return fract(52.9829189 * fract(dot(p, vec2(.06711056, .00583715)))); }

// ---- per-ray state
vec3 PH;                // droplet phase function and its two broader multiple-scattering octaves for this ray
vec4 C; float T, G;     // light added so far (spectral), transmittance so far, weight of city-lit undersides
/** strong forward peak (silver lining), broad base; k shrinks the anisotropy for the octaves */
float phaseDrop(float nu, float k) { return mix(phaseHG(-.22 * k, nu), mix(phaseHG(.80 * k, nu), phaseHG(.965 * k, nu), .18), .74); }
/** sun light scattered at a point behind optical depth tau; bulk 0..1 = how thick the cloud is around the point */
float scatterSun(float tau, float bulk) { return dot(PH, exp(-tau * vec3(1., .42, .17))) + bulk * .11 * exp(-.10 * tau); }
/** put a layer (light L, transmittance Tl, at distance t and altitude h) behind the haze and behind what is already there */
void compose(vec4 L, float Tl, float t, float h, vec2 uv, float layer, float y, float city) {
  vec4 Ta = airTo(y, t, h), S = textureLod(uSkyLut, vec3(uv, layer + 2.), 0.) * uSkyPar.x; // light scattered in front of the layer
  if (layer < .5) { float t1 = altHit(y, ${f(LAYER_ALT[0])}); S *= (1. - Ta) / max(1. - airTo(y, t1, ${f(LAYER_ALT[0])}), 1e-4); }
  C += T * (S * (1. - Tl) + Ta * L); G += T * (1. - Tl) * city; T *= Tl;
}

// ---------------------------------------------------------------- cumulus
/** x coverage, y relative height; z = safe distance (km) to the next cloud where the coverage is 0 */
vec3 cumMap(vec3 p) { vec4 m = textureLod(uCumMap, (p.xz + uWindC) * ${f(1 / 128)} + .5, 0.); float c = mix(m.r, m.b, uGap.z), g = mix(m.g, m.a, uGap.z), z = uGap.z <= 0. ? m.g : uGap.z >= 1. ? m.a : min(m.g, m.a); return vec3(c * uCum.w, g, z * 16.); }
vec2 cumRange(vec3 cm) { float b = uCum.x + .16 * (1. - cm.x); return vec2(b, b + .14 + cm.y * (uCum.y - uCum.x - .3)); } // small ones float a little higher
/** billows against the coverage, flat below, rounded above, leaning with the wind, crowns eroded into cauliflower and bases into wisps; Lf = log2 of the footprint in volume texels per km */
float cumulusAt(vec3 p, float h, vec3 cm, float Lf, bool fine) {
  vec2 R = cumRange(cm); float hn = (h - R.x) / (R.y - R.x); if (cm.x < .02 || hn <= 0. || hn >= 1.) return 0.; float lean = (h - uCum.x) * .35;
  vec2 m = textureLod(uN3, vec3(p.x + uWindC.x * 1.15 - lean, h * 1.6, p.z + uWindC.y * 1.15) * .19, max(0., Lf - 2.4)).rg; float n = (m.r - .49) * 2.8 + (m.g - .48) * 1.15, g = smoothstep(0., .14, hn) * (1. - smoothstep(.2, 1.06, hn));
  float s = clamp((n * g - 1. + cm.x) / cm.x, 0., 1.); if (s <= 0.) return 0.; if (!fine) return s * (.25 + .75 * s);
  vec3 q = vec3(p.x + uWindC.x * 1.3 - lean, h, p.z + uWindC.y * 1.3); float bil = clamp((textureLod(uN3, q * .93, max(0., Lf - .3)).g - .28) * 1.45 + (textureLod(uN3, q.zxy * 2.9 + .3, max(0., Lf + 1.3)).g - .48) * .75, 0., 1.), e = mix(1. - bil, bil, clamp(hn * 4. + .1, 0., 1.));
  s = clamp((s - (1. - e) * .74 * (1. - s * .8)) / .62, 0., 1.); return s * s * (3. - 2. * s) * mix(.4, 1., smoothstep(.12, .5, cm.x));
}
void cumulus(vec3 d, float nu, vec2 uv, float jit) {
  float t = altHit(d.y, uCum.x), t1 = min(altHit(d.y, uCum.y), 72.), Tc = 1., tm = 0., wm = 0.; if (t >= t1) return; t += jit * .06; vec4 L = vec4(0.), E = vec4(-1.);
  for (int i = 0; i < uSteps; i++) {
    if (t > t1 || Tc < .012) break; vec3 p = d * t, cm = cumMap(p); if (cm.x < .02) { t += max(.22, cm.z - .35); continue; }
    float h = altAt(t, d.y), foot = t * uPixel, Lf = log2(foot * 96.), dt = clamp(foot * 2.6, .02, .11); vec2 R = cumRange(cm);
    if (h < R.x) { t += max(dt, (R.x - h) / max(d.y, .02) * .8); continue; } if (h > R.y) { t += .16; continue; }
    float rho = cumulusAt(p, h, cm, Lf, true);
    if (rho > .002) {
      if (E.x < 0.) E = sunCloud(t, h, nu); float od = 0., s0 = 0., hl = (h - R.x) / (R.y - R.x);
      for (int k = 0; k < 6; k++) { float s1 = s0 * 1.75 + .05, s = (s0 + s1) * .5, hq = h + uSkySun.y * s; if (hq > uCum.y || hq < uCum.x) break; vec3 q = p + uSkySun * s; od += cumulusAt(q, hq, k < 2 ? cm : cumMap(q), Lf + .8, k < 2) * (s1 - s0); s0 = s1; }
      float tau = od * uCum.z, open = exp(-tau * .10); vec4 S = E * scatterSun(tau, smoothstep(.05, .6, rho) * .85 + .15), A = uAmb[0] + uAmb[1] * (hl * 1.7 - .85) + uAmb[2] * (open * 1.3 - .45); S += max(A, uAmb[0] * .15) * (.5 + .5 * hl) * (.6 + .4 * open);
      float a = exp(-rho * uCum.z * dt), w = Tc * (1. - a); L += w * S; tm += w * t; wm += w; Tc *= a;
    }
    t += rho > 0. || Tc < .9 ? dt : dt * 1.7;
  }
  if (wm > 1e-4) { tm /= wm; compose(L, Tc, tm, altAt(tm, d.y), uv, 0., d.y, 1.5); }
}

// ---------------------------------------------------------------- high layers
/** how much of a high layer remains: opened along the low track of the sun, so that mornings and evenings get direct light */
float openAt(vec3 d, float deep) { float s = (dot(d, uTrack.xyz) - uTrack.w) * 10.; return 1. - deep * mix(uGap.y, uGap.x, smoothstep(-.2, .2, dot(d.xz, uEast))) * exp(-s * s) * (1. - smoothstep(.40, .62, d.y)); }
vec4 skyMask(vec2 p) { return textureLod(uMask, p * ${f(1 / 320)} + .5, 0.); } // composed patches: r, b altocumulus fair / busy; g, a cirrus; fixed in the sky, the cloud texture drifts through them
vec2 altMap(vec2 p) { return vec2(uAxis.x * p.x + uAxis.y * p.y, -uAxis.y * p.x + uAxis.x * p.y) * uAltB.w; }
/** local half thickness 0..1 of the slab; cv = coverage, streak share, offset: the slowly varying part, taken once per ray */
float altField(vec2 q, vec3 cv, float lod) { vec2 m = textureLod(uWx, q, lod).rg; return smoothstep(0., uAltB.y, mix(m.r, m.g, cv.y) + cv.z - 1. + cv.x); }
void altocumulus(vec3 d, float nu, vec2 uv, float jit) {
  float hf = uAlt.y, t0 = altHit(d.y, uAlt.x - hf * .55), t1 = altHit(d.y, uAlt.x + hf), tc = (t0 + t1) * .5; if (t0 > 170.) return; vec4 mm = skyMask(d.xz * tc); float mk = mix(mm.r, mm.b, uGap.z) * openAt(d, .95); if (mk < .01) return;
  vec2 q0 = altMap(d.xz * tc + uWindA); float foot = t0 * uPixel / sqrt(max(d.y, .02)), lod = max(0., log2(foot * uAltB.w * 1024.)), big = textureLod(uWx, q0 * .31 + .43, max(0., lod - 1.7)).a, mid = textureLod(uWx, q0.yx * .77 + .11, max(0., lod - .4)).a - .5;
  vec3 cv = vec3(clamp(uAlt.w * mk + (big - .48) * uAltB.z * (.25 + .75 * mk), 0., 1.3), clamp(uAltB.x + mid * .9, 0., 1.), mid * .35); if (cv.x + cv.z < .12) return; // the maps never exceed ~0.86
  float steep = smoothstep(.2, .45, d.y), n = mix(18., 9., steep), dt = (t1 - t0) / n, Tc = 1.; jit = .5 + (jit - .5) * .9 * (1. - steep); vec4 L = vec4(0.), E = sunCloud(tc, uAlt.x, nu); float mus = ((RG + H0) * uSkySun.y + t0 * nu) / (RG + uAlt.x); vec2 sd = uSkySun.xz / max(length(uSkySun.xz), 1e-4);
  for (float i = 0.; i < n; i++) {
    float t = t0 + (i + jit) * dt, z = (altAt(t, d.y) - uAlt.x) / hf; vec2 q = altMap(d.xz * t + uWindA); float H = altField(q, cv, lod); if (H <= 0.) continue;
    float e = textureLod(uWx, q * 3.7 + .2, lod + 1.9).r + textureLod(uWx, q * 11. + .6, lod + 3.5).r * .6; H = clamp((H - (1.25 - e) * .85 * (1. - H * .7)) * 1.25, 0., 1.); if (H <= 0.) continue; // ragged edges
    float rho = clamp((z > 0. ? H - z : H * .55 + z) * 4., 0., 1.) * (.3 + .7 * H), od = 0., s0 = 0.; if (rho <= 0.) continue;
    for (int k = 0; k < 4; k++) { float s1 = s0 * 2.2 + .11, s = (s0 + s1) * .5, zq = z + mus * s / hf; if (zq > 1. || zq < -.55) break; float Hq = altField(altMap(d.xz * t + uWindA + sd * s), cv, lod + .7 + float(k) * .5) * .85; od += clamp((zq > 0. ? Hq - zq : Hq * .55 + zq) * 4., 0., 1.) * (s1 - s0); s0 = s1; }
    float tau = od * uAlt.z, open = exp(-tau * .12); vec4 S = E * scatterSun(tau, smoothstep(.1, .8, H) * .8), A = uAmb[3] + uAmb[4] * (z * .9 - .1) + uAmb[5] * (open * 1.4 - .4); S += max(A, uAmb[3] * .15) * (.72 + .28 * open);
    float a = exp(-rho * uAlt.z * dt); L += Tc * (1. - a) * S; Tc *= a; if (Tc < .01) break;
  }
  if (Tc < .9995) compose(L, Tc, tc, uAlt.x, uv, 1., d.y, 1.35);
}
void cirrus(vec3 d, float nu, vec2 uv) {
  float t = altHit(d.y, uCir.x), r = RG + uCir.x, muv = (RC * d.y + t) / r, foot = t * uPixel / sqrt(max(muv, .03)), lod = max(0., log2(foot * uCir.w * 1024.)), tau = 0.; if (t > 230.) return; vec4 mm = skyMask(d.xz * t); float cv = uCir.z * mix(mm.g, mm.a, uGap.z) * openAt(d, .8); if (cv < .02) return;
  for (int k = 0; k < 2; k++) { vec2 p = d.xz * (t * (1. + float(k) * .06)) + uWindI, q = vec2(uAxis.x * p.x + uAxis.y * p.y, -uAxis.y * p.x + uAxis.x * p.y) * uCir.w * (k == 0 ? 1. : 1.63) + float(k) * .37;
    vec4 m = textureLod(uWx, q, lod); float big = textureLod(uWx, q * .37 + .2, max(0., lod - 1.4)).a, fine = textureLod(uWx, q * 3.1 + .6, lod + 1.6).b, c = smoothstep(1. - cv, 1.55 - cv, big + .25 * (m.b - .5)); tau += c * pow(m.b, 1.6) * (.55 + .9 * fine * fine) * (k == 0 ? .65 : .45); }
  tau *= uCir.y; if (tau < 1e-3) return; float a = exp(-tau / max(muv, .08)), ph = .62 * phaseHG(.82, nu) + .30 * phaseHG(.35, nu) + .08 * phaseHG(-.3, nu);
  compose((1. - a) * (sunCloud(t, uCir.x, nu) * (ph + .03 * tau) + max(uAmb[6] + uAmb[8] * .35, uAmb[6] * .2)), a, t, uCir.x, uv, 2., d.y, 1.15);
}
${VEIL_STREAKS_GLSL}/** rgb = light added by clouds (already behind haze), relative to uSkyPar.x; a = what remains of the sky behind them */
vec4 clouds(vec3 d, float jit) {
  if (d.y < .0045) return vec4(0., 0., 0., 1.); C = vec4(0.); T = 1.; G = 0.; float nu = dot(d, uSkySun); vec2 uv = skyUv(d); PH = vec3(phaseDrop(nu, 1.), .55 * phaseDrop(nu, .55), .32 * phaseDrop(nu, .2));
  if (uCum.w > 0. && d.y < .85) cumulus(d, nu, uv, jit);
  if (uAlt.w > 0. && T > .01) altocumulus(d, nu, uv, jit);
  if (uCir.z > 0. && T > .01) cirrus(d, nu, uv);
  return mix(vec4(0., 0., 0., 1.), vec4((max(TO_RGB * C, vec3(0.)) * skyFilter(d.y) + mix(uNightHor, uNightZen, sqrt(d.y)) * G) / uSkyPar.x + veil(d) * T, T), smoothstep(.0045, .012, d.y)); // G: undersides lit by the city at night
}
`;
