// GPU side of model.js: same constants, same formulas, same step distribution (differences < 2 %, see the header of sky.js).
import { dirWorld } from './solar.js';
import { ATMO as A, MH, MM, MU0, K } from './model.js';
import { float as f, vec as v } from './gpu.js';
const HT = Math.sqrt(A.Rt ** 2 - A.Rg ** 2), F0 = MU0 * (1 + K) / (1 + K * Math.abs(MU0)), cols = [0, 1, 2, 3].map(i => v(A.toRGB.map(r => r[i]))).join(', ');
export const NU = 96, NV = 192;                 // sky-view table: u = sin(azimuth difference / 2), v = sign(y) sqrt(|y|)
export const LAYER_ALT = [1.5, 6.8, 10.5];       // km: cumulus, altocumulus, cirrus – in-scatter up to these altitudes is kept in layers 2..4
export const AERIAL = { nx: 32, ny: 32, nz: 32, range: 40000 };

/** constants + medium + tables; needs uniforms uTransLut, uMsLut */
export const ATMO_GLSL = /* glsl */`
const float RG = ${f(A.Rg)}, RT = ${f(A.Rt)}, HT = ${f(HT)}, H0 = ${f(A.hView)};
const vec4 B_R = ${v(A.rayleigh)}, B_ME = ${v(A.mieExt)}, B_MS = ${v(A.mieSca)}, B_O = ${v(A.ozoneAbs)}, ALBEDO = ${v(A.albedo)};
const mat4x3 TO_RGB = mat4x3(${cols});          // spectral bands (unit solar irradiance) -> linear sRGB kilonits
uniform highp sampler2D uTransLut, uMsLut;
float rhoAir(float h) { return exp(-h * (${f(A.air[0])} + h * (${f(A.air[1])} + h * (${f(A.air[2])} + h * ${f(A.air[3])})))); }
float rhoMie(float h) { float s = (h - ${f(A.mie.strat[1])}) * ${f(1 / A.mie.strat[2])}; return exp(-h * ${f(1 / A.mie.H)}) + ${f(A.mie.free[0])} * exp(-h * ${f(1 / A.mie.free[1])}) + ${f(A.mie.strat[0])} * exp(-s * s); }
float rhoOzone(float h) { float d = h - ${f(A.ozone.h)}; d *= d < 0. ? ${f(1 / A.ozone.w[0])} : ${f(1 / A.ozone.w[1])}; return exp(-d * d); }
float phaseR(float nu) { return .0596831 * (1. + nu * nu); }
float hg(float g, float nu) { float d = 1. + g * g - 2. * g * nu; return .0795775 * (1. - g * g) / (d * sqrt(d)); }
float phaseM(float nu) { return ${A.phase.map(([w, g]) => `${f(w)} * hg(${f(g)}, nu)`).join(' + ')}; }
float toTop(float r, float mu) { return max(0., -r * mu + sqrt(max(0., r * r * (mu * mu - 1.) + RT * RT))); }
float sunVisible(float r, float mu) { float s = min(1., RG / r), c = -sqrt(max(0., 1. - s * s)), e = ${f(A.sunR)} * s, t = clamp((mu - c + e) / (2. * e), 0., 1.); return t * t * (3. - 2. * t); }
vec4 opticalDepth(float r, float mu) {
  float h = max(0., r - RG), rho = sqrt(h * (2. * RG + h)), d = toTop(r, mu), dmin = RT - r, x = clamp((d - dmin) / (rho + HT - dmin), 0., 1.), y = min(1., rho / HT);
  return textureLod(uTransLut, (vec2(x, y) * vec2(255., 63.) + .5) / vec2(256., 64.), 0.);
}
vec4 transmittance(float r, float mu) { return exp(-opticalDepth(r, mu)); }
/** sunlight arriving at radius r, incl. the planet's shadow */
vec4 sunAt(float r, float mus) { float v = sunVisible(r, mus); return v > 0. ? v * transmittance(r, mus) : vec4(0.); }
float msU(float mu) { return clamp((mu * ${f(1 + K)} / (1. + ${f(K)} * abs(mu)) - ${f(F0)}) * ${f(1 / (1 - F0))}, 0., 1.); }
vec4 meanRadiance(float h, float mu) { return exp2(textureLod(uMsLut, (vec2(msU(mu) * ${f(MM - 1)}, min(1., sqrt(max(h, 0.) * .01)) * ${f(MH - 1)}) + .5) / vec2(${f(MM)}, ${f(MH + 1)}), 0.)); }
vec4 groundIrradiance(float mu) { return exp2(textureLod(uMsLut, vec2((msU(mu) * ${f(MM - 1)} + .5) / ${f(MM)}, ${f((MH + .5) / (MH + 1))}), 0.)); }
/** ray from altitude H0; y = d.y, sy = sun.y, nu = dot(d, sun), D = length (km); ray: all but single aerosol scattering, mie: that, without phase function */
void march(float y, float sy, float nu, float D, bool ground, const int N, out vec4 ray, out vec4 mie, out vec4 T) {
  float r = RG + H0, c0 = H0 * (2. * RG + H0), pr = phaseR(nu), t0 = 0.; ray = mie = vec4(0.); T = vec4(1.);
  for (int i = 0; i < N; i++) {
    float e = float(i + 1) / float(N), t1 = D * e * e, dt = t1 - t0, t = t0 + dt * .5; t0 = t1;
    float q = c0 + t * t + 2. * r * y * t, h = max(0., q / (RG + sqrt(RG * RG + q))), ri = RG + h, ms = (r * sy + t * nu) / ri;
    vec4 S = sunAt(ri, ms), J = meanRadiance(h, ms); float m = rhoMie(h); vec4 sr = B_R * rhoAir(h), sm = B_MS * m, ex = sr + B_ME * m + B_O * rhoOzone(h);
    vec4 tr = exp(-ex * dt), w = T * mix(vec4(dt), (1. - tr) / max(ex, 1e-9), step(1e-7, ex)); ray += w * (sr * pr * S + (sr + sm) * J); mie += w * sm * S; T *= tr;
  }
  if (ground) { float ms = (r * sy + D * nu) / RG; ray += T * ALBEDO * .318309886 * (sunAt(RG, ms) * max(0., ms) + groundIrradiance(ms)); }
}
float groundHit(float y) { float r = RG + H0, q = r * r * y * y - H0 * (2. * RG + H0); return y < 0. && q >= 0. ? -r * y - sqrt(q) : -1.; }
float altHit(float y, float alt) { float r = RG + H0; return -r * y + sqrt(r * r * y * y + (alt - H0) * (2. * RG + alt + H0)); }
`;

/** look, not physics: a graduated filter in front of the visible and mirrored sky (values: SKY_LOOK in sky.js). It is baked into the tables, so nothing that reads them pays for it */
export const FILTER_GLSL = /* glsl */`uniform vec3 uSkyRim, uSkyGrad, uSkyBand; vec3 skyFilter(float y) { y = max(y, 0.); return uSkyRim * exp(-uSkyGrad * y) + uSkyBand * exp(-y * 20.); }`;

/** The veil of the blue hour (clear weather, veilAt in sky.js): the pictures of the architect have a wide bright afterglow in the south-west, in every pane that looks there. A smooth lavender glow and
 *  salmon streaks of cirrus at 12 km which the sun still reaches from below the horizon, up to 45 degrees high, strongest at bearing 212, nothing left at 150 and 300.
 *  In units of uSkyPar.x, times uSkyPar.y. It lies in front of the graduated filter and gives as much light as it shows (unfiltered). Needs uSkyPar */
export const VEIL_GLSL = /* glsl */`
#ifndef VEIL_OF_DUSK
#define VEIL_OF_DUSK
/** x smooth glow, y streaks, z from the lower to the upper colour */
vec3 veilShape(vec3 d) { const vec2 A = vec2(${dirWorld(212, 0).filter((_, i) => i !== 1).map(f).join(', ')}); float l = max(length(d.xz), 1e-4), s = d.x * A.y - d.z * A.x;
  float r = (1. - dot(d.xz, A) / l) * (s > 0. ? 2. : 1.) + d.y * d.y * 1.235, q = max(1. - r, 0.); return vec3(vec2(q * q, 1. - smoothstep(0., 1., r)) * smoothstep(0., .26, d.y), smoothstep(.12, .6, d.y)); }
/** k = veilShape(d), streaks = their pattern (mean 1, clouds.glsl.js) */
vec3 veilColor(vec3 k, float streaks) { return mix(vec3(1.944, 1.256, .972), vec3(1.539, 1.134, 1.337), k.z) * k.x + mix(vec3(1.62, .729, .351), vec3(1.35, .675, .513), k.z) * (k.y * streaks); }
/** radiance c as light: without the graduated filter F, but with the veil as it is. a = share of the light that has no filter (alpha of uEnv): 1 far view, the veil its part, 0 sky.
 *  Of the part without filter one knows its share and its colour, from that follows its strength: a = v / (v + (c - v) / F), in luminance; the lower limit is for a hill that is black in 16 bits (a = 1, c = 0) */
vec3 unfiltered(vec3 d, vec3 c, vec3 F, float a) {
  if (uSkyPar.y <= 0. || a <= 0. || d.y <= 0.) return c / mix(F, vec3(1.), a);
  const vec3 Y = vec3(.2126, .7152, .0722); vec3 g = c / max(dot(c, Y), 1e-9), k = veilShape(d), v = veilColor(k, 1.); v = k.y > 1e-3 ? mix(v / dot(v, Y), g, smoothstep(.85, 1., a)) : g;
  v *= a * dot(c / F, Y) / max(1. - a + a * dot(v / F, Y), 1e-9); return max(c - v, vec3(0.)) / F + v;
}
#endif
`;

export const TRANS_FS = /* glsl */`${ATMO_GLSL} layout(location=0) out vec4 o;
void main() {
  vec2 p = floor(gl_FragCoord.xy) / vec2(255., 63.); float rho = HT * p.y, r = sqrt(rho * rho + RG * RG), dmin = RT - r, d = dmin + (rho + HT - dmin) * p.x, mu = d <= 0. ? 1. : clamp((HT * HT - rho * rho - d * d) / (2. * r * d), -1., 1.);
  float low = mu < 0. && d > 0. ? clamp(-r * mu / d, 0., 1.) : 0., h0 = rho * rho / (r + RG); vec3 s = vec3(0.);
  for (int k = 0; k < 2; k++) { if (k == 0 && low <= 0.) continue; float a = low * d, len = k == 0 ? -a : d - a; // quadratic spacing away from the lowest point
    for (int i = 0; i < 40; i++) { float x = (float(i) + .5) / 40., t = a + len * x * x, w = abs(len) * x * .05, q = rho * rho + t * t + 2. * r * mu * t, h = max(0., q / (RG + sqrt(RG * RG + q))); s += w * vec3(rhoAir(h), rhoMie(h), rhoOzone(h)); } }
  o = min(B_R * s.x + B_ME * s.y + B_O * s.z, vec4(6e4));
}`;

/** uSunY = sin(apparent sun elevation), uLayer 0..4, uScale = pre-exposure of the table */
export const SKYVIEW_FS = /* glsl */`${ATMO_GLSL}${FILTER_GLSL} layout(location=0) out vec4 o; uniform float uSunY, uScale; uniform int uLayer;
void main() {
  vec2 p = floor(gl_FragCoord.xy); float u = p.x / ${f(NU - 1)}, h = ${f(NV / 2)}; bool up = p.y >= h; float s = up ? (p.y - h) / (h - 1.) : (h - 1. - p.y) / (h - 1.), y = up ? s * s : -max(s * s, 1e-7);
  float nu = sqrt(max(0., 1. - y * y)) * sqrt(max(0., 1. - uSunY * uSunY)) * (1. - 2. * u * u) + y * uSunY, g = groundHit(y), D = g >= 0. ? g : toTop(RG + H0, y); vec4 ray, mie, T;
  if (uLayer >= 2) { D = y < 0. ? 0. : altHit(y, uLayer == 2 ? ${f(LAYER_ALT[0])} : uLayer == 3 ? ${f(LAYER_ALT[1])} : ${f(LAYER_ALT[2])}); march(y, uSunY, nu, D, false, 32, ray, mie, T); o = (ray + mie * phaseM(nu)) * uScale; return; }
  march(y, uSunY, nu, D, g >= 0., ${A.steps}, ray, mie, T); o = vec4(TO_RGB * (uLayer == 0 ? ray : mie) * skyFilter(y) * uScale, 1.);
}`;

/** aerial perspective: rgb = light scattered into the view path from the camera height to distance d, 1 slice of the 3D table. Filter as in the sky, but its band is the glow far behind the hills: it grows with the path (12 km), so near hills stay blue-grey after sunset */
export const AERIAL_FS = /* glsl */`${ATMO_GLSL}${FILTER_GLSL} layout(location=0) out vec4 o; uniform float uSunY, uSlice; uniform vec3 uNightHor;
void main() {
  vec2 p = floor(gl_FragCoord.xy) / vec2(${f(AERIAL.nx - 1)}, ${f(AERIAL.ny - 1)}); float s = p.y * 2. - 1., y = s * abs(s), w = uSlice / ${f(AERIAL.nz - 1)}, D = max(1e-4, ${f(AERIAL.range / 1000)} * w * w);
  float nu = sqrt(max(0., 1. - y * y)) * sqrt(max(0., 1. - uSunY * uSunY)) * (1. - 2. * p.x * p.x) + y * uSunY; vec4 ray, mie, T; march(y, uSunY, nu, D, false, 20, ray, mie, T); o = vec4(max(TO_RGB * (ray + mie * phaseM(nu)), vec3(0.)) * max(uSkyRim * exp(-uSkyGrad * max(y, 0.)) + uSkyBand * (exp(-20. * max(y, 0.)) * (1. - exp(-D / 12.))), vec3(0.)) + uNightHor * .7 * (1. - T.y), 1.); // + haze lit by the city at night
}`;

/** lookups used by the dome, the clouds and the environment cube; needs uSkyLut, uSkySun (true sun direction, xyz), uSkyPar (x 1/scale), night colours */
export const SKYVIEW_GLSL = /* glsl */`
#ifndef U_SKYSUN
#define U_SKYSUN
uniform vec3 uSkySun;
#endif
uniform highp sampler2DArray uSkyLut; uniform vec3 uNightZen, uNightHor; uniform vec4 uSkyPar;
vec2 skyUv(vec3 d) { vec2 a = d.xz / max(length(d.xz), 1e-5), b = uSkySun.xz / max(length(uSkySun.xz), 1e-5); float u = sqrt(max(0., .5 - .5 * dot(a, b))), s = sqrt(abs(d.y)) * ${f(NV / 2 - 1)};
  return vec2((u * ${f(NU - 1)} + .5) / ${f(NU)}, (${f(NV / 2)} + (d.y >= 0. ? .5 + s : -.5 - s)) / ${f(NV)}); }
float phaseHG(float g, float nu) { float d = 1. + g * g - 2. * g * nu; return .0795775 * (1. - g * g) / (d * sqrt(d)); }
float phaseAerosol(float nu) { return ${A.phase.map(([w, g]) => `${f(w)} * phaseHG(${f(g)}, nu)`).join(' + ')}; }
/** clear sky (and hazy ground below the horizon) in kilonits, no sun disc, no clouds */
vec3 clearSky(vec3 d) {
  vec2 uv = skyUv(d); vec3 c = textureLod(uSkyLut, vec3(uv, 0.), 0.).rgb + textureLod(uSkyLut, vec3(uv, 1.), 0.).rgb * phaseAerosol(dot(d, uSkySun));
  return max(c, vec3(0.)) * uSkyPar.x + mix(uNightHor, uNightZen, sqrt(abs(d.y))) * (d.y < 0. ? .35 : 1.);
}
`;
