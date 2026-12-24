// Clouds: three layers rendered into a hemisphere map (hemi-octahedral, see HEMI_GLSL) that the dome, the glass and the environment cube read.
//   cumulus      ray-marched volume 1.0-2.6 km, placed by a coverage map (composition is ours, not random)
//   altocumulus  ray-marched thin slab around 6.8 km (high enough to stay lit after sunset), height field from the cell / streak maps
//   cirrus       two thin fibrous sheets around 10.5 km: the last clouds to glow, pink above the hero views at the default time
// Light: sun through the atmosphere at the cloud's own position (so high clouds keep glowing after sunset), multiple scattering octaves,
// sky + ground ambient as first-order SH per layer (sunset glow on the side faces), aerial perspective from the sky-view tables.
import { float as f } from './gpu.js';
import { ATMO_GLSL, SKYVIEW_GLSL, LAYER_ALT } from './atmosphere.glsl.js';

export const HEMI_GLSL = /* glsl */`
vec2 hemiOct(vec3 d) { vec2 p = d.xz / (abs(d.x) + abs(d.z) + max(d.y, 0.)); return vec2(p.x + p.y, p.x - p.y) * .5 + .5; }
vec3 hemiOctInv(vec2 uv) { vec2 e = uv * 2. - 1., p = vec2(e.x + e.y, e.x - e.y) * .5; return normalize(vec3(p.x, max(0., 1. - abs(p.x) - abs(p.y)), p.y)); }
`;
export const CLOUDS_GLSL = /* glsl */`${ATMO_GLSL}${SKYVIEW_GLSL}
uniform highp sampler3D uN3; uniform sampler2D uWx, uCumMap, uMask;
uniform vec4 uCum;      // base km, max top km, extinction 1/km, amount 0..1
uniform vec4 uAlt;      // altitude km, half thickness km, extinction 1/km, cover 0..1
uniform vec4 uAltB;     // streak share 0..1, softness, patchiness, map scale 1/km
uniform vec4 uCir;      // altitude km, optical depth, cover, map scale 1/km
uniform vec2 uWindC, uWindA, uWindI; uniform vec2 uAxis; // drift offsets (km), cos/sin of the streak direction
uniform vec4 uAmb[9];   // per layer (3x): mean radiance, gradient along +y, gradient along the sun azimuth (spectral bands)
uniform float uPixel;   // angular size of a map texel (rad)
uniform float uJit, uMapMix;
const float RC = RG + H0;
float altAt(float t, float y) { float q = H0 * (2. * RG + H0) + t * t + 2. * RC * y * t; return q / (RG + sqrt(RG * RG + q)); }
/** transmittance of the clear air between the camera and altitude alt along the ray */
vec4 airTo(float y, float t, float alt) { float r = RG + alt; return exp(min(vec4(0.), opticalDepth(r, (RC * y + t) / r) - opticalDepth(RC, y))); }
/** light scattered into the ray before altitude alt: interpolates the three tabulated layers with the air mass */
vec4 airLight(vec2 uv, int layer, vec4 T, float y) { vec4 S = textureLod(uSkyLut, vec3(uv, float(layer + 2)), 0.) * uSkyPar.x; if (layer > 0) return S; float t1 = altHit(y, ${f(LAYER_ALT[0])}); vec4 T1 = airTo(y, t1, ${f(LAYER_ALT[0])}); return S * (1. - T) / max(1. - T1, 1e-4); }
vec4 sunCloud(vec3 d, float t, float alt, float nu) { float r = RG + alt; return sunAt(r, (RC * uSkySun.y + t * nu) / r); }
float ign(vec2 p) { return fract(52.9829189 * fract(dot(p, vec2(.06711056, .00583715)))); }

// droplet phase: strong forward peak (silver lining), broad base; k shrinks the anisotropy for the multiple-scattering octaves
float phaseDrop(float nu, float k) { return mix(phaseHG(-.22 * k, nu), mix(phaseHG(.80 * k, nu), phaseHG(.965 * k, nu), .18), .74); }
/** sun light scattered at a point behind optical depth tau; bulk 0..1 = how thick the cloud is around the point */
float scatterSun(float nu, float tau, float bulk) {
  float s = phaseDrop(nu, 1.) * exp(-tau) + .55 * phaseDrop(nu, .55) * exp(-.42 * tau) + .32 * phaseDrop(nu, .2) * exp(-.17 * tau);
  return s + bulk * .11 * exp(-.10 * tau);
}

// ---------------------------------------------------------------- cumulus
/** x coverage, y relative height; z = safe distance (km) to the next cloud where the coverage is 0 */
vec3 cumMap(vec3 p) { vec4 m = textureLod(uCumMap, (p.xz + uWindC) * ${f(1 / 128)} + .5, 0.); float c = mix(m.r, m.b, uMapMix), g = mix(m.g, m.a, uMapMix), z = uMapMix <= 0. ? m.g : uMapMix >= 1. ? m.a : min(m.g, m.a); return vec3(c * uCum.w, g, z * 16.); }
vec2 cumRange(vec3 cm) { float b = uCum.x + .16 * (1. - cm.x); return vec2(b, b + .14 + cm.y * (uCum.y - uCum.x - .3)); } // small ones float a little higher
/** billowy body: normalised Perlin-Worley against the coverage, flat below, rounded above, leaning with the wind; Lf = log2 of the footprint in volume texels per km */
float cumShape(vec3 p, float h, vec3 cm, float Lf) {
  if (cm.x < .02) return 0.; vec2 R = cumRange(cm); float hn = (h - R.x) / (R.y - R.x); if (hn <= 0. || hn >= 1.) return 0.; float lean = (h - uCum.x) * .35;
  vec2 m = textureLod(uN3, vec3(p.x + uWindC.x * 1.15 - lean, h * 1.25, p.z + uWindC.y * 1.15) * .19, max(0., Lf - 2.4)).rg; float n = (m.r - .49) * 2.8 + (m.g - .48) * 1.15, g = smoothstep(0., .14, hn) * (1. - smoothstep(.2, 1.06, hn));
  return clamp((n * g - 1. + cm.x) / cm.x, 0., 1.);
}
/** erosion: billows on the crowns, torn wisps along the base; keeps thin veils at the edges */
float cumDetail(vec3 p, float h, float s, float hn, float Lf) {
  vec3 q = vec3(p.x + uWindC.x * 1.3 - (h - uCum.x) * .35, h, p.z + uWindC.y * 1.3); vec4 m = textureLod(uN3, q * .93, max(0., Lf - .3)), m2 = textureLod(uN3, q.zxy * 2.9 + .3, max(0., Lf + 1.3)); float bil = clamp((m.g - .28) * 1.45 + (m2.g - .48) * .75, 0., 1.), e = mix(1. - bil, bil, clamp(hn * 4. + .1, 0., 1.));
  float r = clamp((s - (1. - e) * .74 * (1. - s * .8)) / .62, 0., 1.); return r * r * (3. - 2. * r);
}
void cumulus(vec3 d, float nu, vec2 uv, float jit, inout vec4 C, inout float T, inout float G) {
  float t = altHit(d.y, uCum.x), t1 = min(altHit(d.y, uCum.y), 72.); if (t >= t1) return; t += jit * .06;
  float Tc = 1., tm = 0., wm = 0., back = 0.; vec4 L = vec4(0.), E = vec4(0.); bool have = false;
  for (int i = 0; i < 220; i++) {
    if (t > t1 || Tc < .012) break; vec3 p = d * t; vec3 cm = cumMap(p); if (cm.x < .02) { t += max(.22, cm.z - .35); continue; }
    float h = altAt(t, d.y), foot = t * uPixel, Lf = log2(foot * 96.), fine = clamp(foot * 2.6, .02, .11), rho = cumShape(p, h, cm, Lf); vec2 R = cumRange(cm);
    if (h < R.x) { t += max(fine, (R.x - h) / max(d.y, .02) * .8); continue; } if (h > R.y && d.y > 0.) { t += .16; continue; }
    if (rho > 0.) { float hl = clamp((h - R.x) / (R.y - R.x), 0., 1.); rho = cumDetail(p, h, rho, hl, Lf) * mix(.4, 1., smoothstep(.12, .5, cm.x));
      if (rho > .002) {
        if (!have) { E = sunCloud(d, t, h, nu); have = true; } float od = 0., s0 = 0.;
        for (int k = 0; k < 6; k++) { float s1 = s0 * 1.75 + .05, s = (s0 + s1) * .5; vec3 q = p + uSkySun * s; float hq = h + uSkySun.y * s; if (hq > uCum.y || hq < uCum.x) break; vec3 cq = cumMap(q); float w = cumShape(q, hq, cq, Lf + 1.); if (k < 2 && w > 0.) w = cumDetail(q, hq, w, .7, Lf + .6); else w *= .25 + .75 * w; od += w * (s1 - s0); s0 = s1; }
        float tau = od * uCum.z, bulk = smoothstep(.05, .6, rho) * .85 + .15, open = exp(-tau * .10);
        vec4 S = E * scatterSun(nu, tau, bulk), A = uAmb[0] + uAmb[1] * (hl * 1.7 - .85) + uAmb[2] * (open * 1.3 - .45); S += max(A, uAmb[0] * .15) * (.5 + .5 * hl) * (.6 + .4 * open);
        float a = exp(-rho * uCum.z * fine), w = Tc * (1. - a); L += w * S; tm += w * t; wm += w; Tc *= a;
      } }
    t += rho > 0. || Tc < .9 ? fine : fine * 1.7;
  }
  if (wm > 1e-4) { tm /= wm; float h = altAt(tm, d.y); vec4 Ta = airTo(d.y, tm, h), S = airLight(uv, 0, Ta, d.y); C += T * (S * (1. - Tc) + Ta * L); G += T * (1. - Tc) * 1.5; T *= Tc; }
}

// ---------------------------------------------------------------- altocumulus / stratocumulus slab
vec4 skyMask(vec2 p) { vec2 w = textureLod(uWx, p * .0061 + .17, 3.).ag - .48; return textureLod(uMask, (p + w * 46.) * ${f(1 / 320)} + .5, 0.); } // r, b altocumulus fair / busy; g, a cirrus; warped so that no patch has a drawn edge
float altField(vec2 p, float mk, float lod) { // local half thickness 0..1
  vec2 q = vec2(uAxis.x * p.x + uAxis.y * p.y, -uAxis.y * p.x + uAxis.x * p.y) * uAltB.w; vec4 m = textureLod(uWx, q, lod); float big = textureLod(uWx, q * .31 + .43, max(0., lod - 1.7)).a, mid = textureLod(uWx, q.yx * .77 + .11, max(0., lod - .4)).a;
  float s = mix(m.r, m.g, clamp(uAltB.x + (mid - .5) * .9, 0., 1.)) + (mid - .5) * .35, cov = clamp(uAlt.w * mk + (big - .48) * uAltB.z * (.25 + .75 * mk), 0., 1.3); return smoothstep(0., uAltB.y, s - 1. + cov);
}
void altocumulus(vec3 d, float nu, vec2 uv, float jit, inout vec4 C, inout float T, inout float G) {
  float half_ = uAlt.y, t0 = altHit(d.y, uAlt.x - half_ * .55), t1 = altHit(d.y, uAlt.x + half_); if (t0 > 160.) return;
  vec4 mm = skyMask(d.xz * (t0 + t1) * .5 + uWindA); float mk = mix(mm.r, mm.b, uMapMix), foot = t0 * uPixel / sqrt(max(d.y, .02)), lod = max(0., log2(foot * uAltB.w * 1024.)); if (mk < .01) return;
  if (d.y > .25 && altField(d.xz * (t0 + t1) * .5 + uWindA, mk, lod + 2.) <= 0. && altField(d.xz * t0 + uWindA, mk, lod + 2.) <= 0. && altField(d.xz * t1 + uWindA, mk, lod + 2.) <= 0.) return;
  float n = d.y > .5 ? 8. : d.y > .2 ? 12. : 18., dt = (t1 - t0) / n, Tc = 1.; vec4 L = vec4(0.), E = sunCloud(d, (t0 + t1) * .5, uAlt.x, nu); float r = RG + uAlt.x, mus = (RC * uSkySun.y + t0 * nu) / r; vec2 sd = uSkySun.xz / max(length(uSkySun.xz), 1e-4);
  for (float i = 0.; i < n; i++) {
    float t = t0 + (i + .5 + (jit - .5) * .9) * dt, z = (altAt(t, d.y) - uAlt.x) / half_; vec2 p = d.xz * t + uWindA; float H = altField(p, mk, lod); if (H <= 0.) continue;
    float rho = clamp((z > 0. ? H - z : H * .55 + z) * 5., 0., 1.) * (.35 + .65 * H); if (rho <= 0.) continue;
    float od = 0., s0 = 0.; for (int k = 0; k < 5; k++) { float s1 = s0 * 2. + .10, s = (s0 + s1) * .5, zq = z + mus * s / half_; if (zq > 1. || zq < -.55) break; float Hq = altField(p + sd * s, mk, lod + .7 + float(k) * .4); od += clamp((zq > 0. ? Hq - zq : Hq * .55 + zq) * 4., 0., 1.) * (s1 - s0); s0 = s1; }
    float tau = od * uAlt.z, open = exp(-tau * .12), bulk = smoothstep(.1, .8, H); vec4 S = E * scatterSun(nu, tau, bulk * .8), A = uAmb[3] + uAmb[4] * (z * .9 - .1) + uAmb[5] * (open * 1.4 - .4); S += max(A, uAmb[3] * .15) * (.72 + .28 * open);
    float a = exp(-rho * uAlt.z * dt); L += Tc * (1. - a) * S; Tc *= a; if (Tc < .01) break;
  }
  if (Tc < .9995) { float tm = (t0 + t1) * .5; vec4 Ta = airTo(d.y, tm, uAlt.x), S = airLight(uv, 1, Ta, d.y); C += T * (S * (1. - Tc) + Ta * L); G += T * (1. - Tc) * 1.35; T *= Tc; }
}

// ---------------------------------------------------------------- cirrus
void cirrus(vec3 d, float nu, vec2 uv, inout vec4 C, inout float T, inout float G) {
  float t = altHit(d.y, uCir.x); if (t > 230.) return; float r = RG + uCir.x, muv = (RC * d.y + t) / r, foot = t * uPixel / sqrt(max(muv, .03)), lod = max(0., log2(foot * uCir.w * 1024.)), tau = 0.; vec4 mm = skyMask(d.xz * t + uWindI); float cv = uCir.z * mix(mm.g, mm.a, uMapMix); if (cv < .02) return;
  for (int k = 0; k < 2; k++) { vec2 p = d.xz * (t * (1. + float(k) * .06)) + uWindI; vec2 q = vec2(uAxis.x * p.x + uAxis.y * p.y, -uAxis.y * p.x + uAxis.x * p.y) * uCir.w * (k == 0 ? 1. : 1.63) + float(k) * .37;
    vec4 m = textureLod(uWx, q, lod); float big = textureLod(uWx, q * .37 + .2, max(0., lod - 1.4)).a, fine = textureLod(uWx, q * 3.1 + .6, lod + 1.6).b; float c = smoothstep(1. - cv, 1.55 - cv, big + .25 * (m.b - .5)); tau += c * pow(m.b, 1.6) * (.55 + .9 * fine * fine) * (k == 0 ? .65 : .45); }
  tau *= uCir.y; if (tau < 1e-3) return; float a = exp(-tau / max(muv, .08)); vec4 E = sunCloud(d, t, uCir.x, nu); float ph = .62 * phaseHG(.82, nu) + .30 * phaseHG(.35, nu) + .08 * phaseHG(-.3, nu);
  vec4 S = E * (ph + .03 * tau) + max(uAmb[6] + uAmb[8] * .35, uAmb[6] * .2), Ta = airTo(d.y, t, uCir.x), Sa = airLight(uv, 2, Ta, d.y); C += T * (1. - a) * (Sa + Ta * S); G += T * (1. - a) * 1.15; T *= a;
}
/** rgb = light added by clouds (already behind haze), relative to uSkyPar.x; a = what remains of the sky behind them */
vec4 clouds(vec3 d, float jit) {
  if (d.y < .0045) return vec4(0., 0., 0., 1.); vec4 C = vec4(0.); float T = 1., G = 0., nu = dot(d, uSkySun); vec2 uv = skyUv(d);
  if (uCum.w > 0. && d.y < .85) cumulus(d, nu, uv, jit, C, T, G);
  if (uAlt.w > 0. && T > .01) altocumulus(d, nu, uv, jit, C, T, G);
  if (uCir.z > 0. && T > .01) cirrus(d, nu, uv, C, T, G);
  vec4 o = vec4((max(TO_RGB * C, vec3(0.)) + mix(uNightHor, uNightZen, sqrt(d.y)) * G) / uSkyPar.x, T); // G: undersides lit by the city at night
  return mix(vec4(0., 0., 0., 1.), o, smoothstep(.0045, .012, d.y));
}
`;
