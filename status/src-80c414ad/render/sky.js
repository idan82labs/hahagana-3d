// Sky, sun, moon and everything that is lit by them. Physically based, one model for GPU, JS and the Rust engine (sky/model.js).
//
// GLSL   import { SKY } from './sky.js'  – include AFTER COMMON (it only needs `G`):
//   vec3 skyRadiance(vec3 dir)               sky + clouds + far ground in kilonits, without the sun disc (uEnv, mip 0)
//   vec3 envRadiance(vec3 dir, float rough)  the same, GGX prefiltered for a perceptual roughness (mips as envLod() in BRDF)
//   vec3 skyIrradiance(vec3 n)               irradiance of sky + far ground in kilolux, without sun (uSkySH)
//   vec3 applyAerial(vec3 color, vec3 wpos)  haze between uCamPos and wpos: 1 volume lookup + 1 exp; versus ray marching: mean error < 1 %, 95 % of pixels < 2 %, up to 12 % within 1 deg of the sun
//        import { SKY_HD } – for mirrors / façade glass (2 more samplers: uSkyLut sampler2DArray, uSkyPano sampler2D):
//   vec3 skyRadianceHD(vec3 dir)             full resolution sky and clouds; where the far view covers the sky in uEnv it returns uEnv
// JS     create(ctx) -> {
//   group, dome, update(dt), presets,        [{id, hours, he, en}]
//   sunAt(hours) -> {elevation, azimuth, dir:[x,y,z] world, E:[r,g,b] kilolux}, crossings(el) -> [morning, evening, noon] in hours
//   state                                    {time, elevation, azimuth, lux, night, ...} of the current frame (also ctx.sun). moving (phones only): the hour or the weather has changed within the last .2 s, whatever can wait should
//   busy                                     phones: a face of the cube with the whole far view in it is drawn in this picture, no other time for heavy things
//   onEnv(fn) -> off                         fn({renderer, camera, face, target, center}) draws extra geometry (far view) into the reflection cube
//   invalidateEnv()                          rebuild the cube (e.g. after the far view finished loading)
//   setHorizon(fn(bearingDeg) -> deg)        optional skyline: the sun loses its direct light behind it
//   readLatLong(w, h, {sun, light}) -> Float32Array RGBA, equirectangular like three.js (row 0 = nadir), for the path tracer; light: the sky as a light source instead of the visible one (SKY_LOOK)
// }
// Written to G: uSunDir uSunE uSkySH uSkyLow uSkyZen uSunKeys uEnv uEnvMips uAerialTex uAerialRange uLampA uLampB uWet; added: uSkySun uSkyLut uSkyPano uSkyPar uNightZen uNightHor uGroundGlow
import * as THREE from 'three';
import { G, LAYER } from './globals.js';
import { sun, moon, planets, star, lst, dirWorld, crossings, place, SITE } from './sky/solar.js'; import { houseOf } from '../core/house.js';
import { ATMO, toRGB, sunIlluminance, skyIrradianceGround, opticalDepth, toTop } from './sky/model.js';
import { ATMO_GLSL, FILTER_GLSL, VEIL_GLSL, AERIAL } from './sky/atmosphere.glsl.js';
import { createAtmosphere } from './sky/atmosphere.js';
import { createClouds } from './sky/clouds.js';
import { createEnv, FULLSKY_GLSL, SHARE_GLSL } from './sky/env.js';
import { STARS, starColor } from './sky/stars.js';
import { glow } from '../world/lib/lamps.js';
import { pass, draw, guard, target2D, float as f, vec, meshes } from './sky/gpu.js';
import { held } from './exposure.js'; import { shown } from './direct.js'; import { direct } from '../core/quality.js';

const V3 = () => new THREE.Vector3(), D = Math.PI / 180, lum = c => .2126 * c[0] + .7152 * c[1] + .0722 * c[2], clamp = (x, a = 0, b = 1) => Math.min(b, Math.max(a, x)), smooth = (a, b, x) => { const t = clamp((x - a) / (b - a)); return t * t * (3 - 2 * t); };
G.uSkySun ??= { value: new THREE.Vector3(0, 1, 0) };   // true direction of the sun, also below the horizon
G.uSkyLut ??= { value: null }; G.uSkyPano ??= { value: null }; G.uSkyPar ??= { value: new THREE.Vector4(1, 0, 0, 0) }; G.uNightZen ??= { value: V3() }; G.uNightHor ??= { value: V3() }; G.uGroundGlow ??= { value: V3() };
/** Phones: while the hour moves the cube and the haze are a few pictures old (create, "in pieces"). They are shown as much brighter or darker as the sky has become since: x (1 + this), 0 at rest and for a program that is not told */
if (direct) { G.uSkyStep ??= { value: V3() }; G.uHazeStep ??= { value: V3() }; }

// effective rgb extinction (1/km at sea level) of air and haze for daylight, from the spectral model
const eff = c => ATMO.toRGB.map(r => r.reduce((s, v, i) => s + v * c[i], 0) / r.reduce((s, v) => s + v, 0));
export const SKY = /* glsl */`
#ifndef SKY_GLSL
#define SKY_GLSL
#ifndef U_SKYSUN
#define U_SKYSUN
uniform vec3 uSkySun;
#endif
${direct ? 'uniform vec3 uSkyStep, uHazeStep;\n' : ''}vec3 skyRadiance(vec3 d) { return textureLod(uEnv, d, 0.).rgb${direct ? ' * (1. + uSkyStep)' : ''}; }
vec3 envRadiance(vec3 d, float rough) { return textureLod(uEnv, d, uEnvMips * rough * (1.7 - .7 * rough)).rgb${direct ? ' * (1. + uSkyStep)' : ''}; }
// uSkySH = polynomial irradiance with folded constants: E(n) = c0 + c1 y + c2 z + c3 x + c4 xy + c5 yz + c6 (3zz-1) + c7 xz + c8 (xx-yy)
vec3 skyIrradiance(vec3 n) {
  return max(uSkySH[0] + uSkySH[1] * n.y + uSkySH[2] * n.z + uSkySH[3] * n.x + uSkySH[4] * (n.x * n.y) + uSkySH[5] * (n.y * n.z) + uSkySH[6] * (3. * n.z * n.z - 1.) + uSkySH[7] * (n.x * n.z) + uSkySH[8] * (n.x * n.x - n.y * n.y), vec3(0.));
}
vec3 aerialTransmittance(float d, float dy) { // d, dy in km: path length and climb
  vec2 k = dy * vec2(.1205, ${f(1 / ATMO.mie.H)}), m = mix(1. - .5 * k, (1. - exp(-k)) / k, greaterThan(abs(k), vec2(1e-3)) /* selects: a weight of 0 would let the 0/0 of a pixel at eye height through */) * exp(-max(uCamPos.y, 0.) * vec2(.0001205, ${f(.001 / ATMO.mie.H)})); return exp(-d * (${vec(eff(ATMO.rayleigh))} * m.x + ${vec(eff(ATMO.mieExt))} * m.y));
}
vec3 applyAerial(vec3 color, vec3 wpos) {
  vec3 v = wpos - uCamPos; float d = length(v); if (d < 20.) return color; v /= d;
  float u = sqrt(max(0., .5 - .5 * dot(v.xz, uSkySun.xz) / max(length(v.xz) * length(uSkySun.xz), 1e-5))), w = sqrt(min(1., d / uAerialRange)); const vec3 N = vec3(${AERIAL.nx}., ${AERIAL.ny}., ${AERIAL.nz}.);
  return color * aerialTransmittance(d * .001, v.y * d * .001) + textureLod(uAerialTex, (vec3(u, .5 + .5 * sign(v.y) * sqrt(abs(v.y)), w) * (N - 1.) + .5) / N, 0.).rgb${direct ? ' * (1. + uHazeStep)' : ''};
}
#endif
`;
export const SKY_HD = /* glsl */`
#ifndef SKY_HD_GLSL
#define SKY_HD_GLSL
${FULLSKY_GLSL}
vec3 skyRadianceHD(vec3 d) { vec4 e = textureLod(uEnv, d, 0.); return d.y <= 0. ? e.rgb : mix(fullSky(d), e.rgb, e.a); }
#endif
`;

/** the filter of SKY_LOOK belongs to what the eye sees, directly or in a mirror. A ray that gathers diffuse light and meets the sky takes skyLit(d, e), e = uEnv in this direction; its alpha is the share of the light that has no filter */
export const SKY_LIGHT = /* glsl */`
#ifndef SKY_LIGHT_GLSL
#define SKY_LIGHT_GLSL
${VEIL_GLSL}${FILTER_GLSL} uniform vec4 uSkyBal;
#define SKY_LIT
vec3 skyLit(vec3 d, vec4 e) { vec3 c = unfiltered(d, e.rgb, skyFilter(d.y), e.a); return mix(vec3(dot(c, vec3(.2126, .7152, .0722))), c, uSkyBal.w) * uSkyBal.xyz; }
#endif
`;

export const PRESETS = [
  { id: 'morning', hours: 7.75, he: 'בוקר', en: 'Morning' }, { id: 'noon', hours: 12.65, he: 'צהריים', en: 'Noon' }, { id: 'golden', hours: 18.33, he: 'שעת זהב', en: 'Golden hour' },
  { id: 'sunset', hours: 18.67, he: 'שקיעה', en: 'Sunset' }, { id: 'blue', hours: 19.5, he: 'שעה כחולה', en: 'Blue hour' }, { id: 'night', hours: 21, he: 'לילה', en: 'Night' },
];
/** local hours for which the sunlight was baked; another house has its own (sunKeys of assets/bake/manifest.json) */ export const SUN_KEYS = [6 + 40 / 60, 8, 10, 12 + 40 / 60, 15, 17, 18 + 40 / 60];
/** interpolation weights of the baked sun keys; the first / last key is held until uSunE has faded at the horizon */
export function sunKeyWeights(t, out = new Float32Array(7)) { out.fill(0); const K = SUN_KEYS; if (t <= K[0]) out[0] = 1; else if (t >= K[6]) out[6] = 1; else { let i = 0; while (t > K[i + 1]) i++; const x = (t - K[i]) / (K[i + 1] - K[i]); out[i] = 1 - x; out[i + 1] = x; } return out; }

/** Look of the evening and of the day, not physics; keys = elevation of the sun in degrees. The brochure pictures were compared with this model along the same view directions: their skies have
 *  the physical colours, but fall off towards the zenith like behind a graduated filter: rim * exp(-grad * height) + band * exp(-20 * height).
 *  light = balance of the ambient light, which is taken from the sky without the filter: white walls in the shade stay white, at dusk the lamps carry the picture.
 *  calm = share of its colour that is taken out: under a red evening sky the white profiles of the facade stay a light grey, as in the pictures of the architect */
export const SKY_LOOK = [
  { el: -14, rim: [1.1, 1, .82], grad: [1.2, 1.1, .9], band: [0, 0, 0], light: [.95, .89, .8], calm: .1 },
  { el: -7, rim: [.68, .69, .49], grad: [2.4, 2.45, 2.1], band: [1.4, .6, -.2], light: [.8, .82, .55], calm: .15 },
  { el: -3.35, rim: [.6, .68, .56], grad: [2.4, 2.45, 2.15], band: [2, .85, -.25], light: [.93, .93, .62], calm: 0 },
  { el: -2.09, rim: [1, .8, .56], grad: [3.7, 2.55, 1.1], band: [.82, .09, -.18], light: [.66, .7, .59], calm: .43 },
  { el: -1.43, rim: [1.09, .77, .54], grad: [3.7, 2.35, .95], band: [.45, 0, -.1], light: [.52, .58, .576], calm: .65 },
  { el: 3, rim: [1, .9, .82], grad: [2.7, 1.8, 1], band: [0, 0, 0], light: [1.1, 1, .82], calm: .2 },
  { el: 12, rim: [.82, .82, .82], grad: [2.4, 1.3, .5], band: [0, 0, 0], light: [1.12, 1, .84], calm: 0 },
];
/** strength of the veil of the blue hour (VEIL_GLSL) over the elevation of the sun: comes after sunset when the pink of the other cirrus goes (19:08), full from 19:28 to 19:38, gone at 20:02 */
const veilAt = el => smooth(.8, -4.4, el) * smooth(-10.5, -5, el);
export function skyLook(el, keys = SKY_LOOK) {
  let i = 0; while (i < keys.length - 2 && el > keys[i + 1].el) i++; const a = keys[i], b = keys[i + 1], t = clamp((el - a.el) / (b.el - a.el)), m = k => a[k].map((v, j) => v + (b[k][j] - v) * t); return { rim: m('rim'), grad: m('grad'), band: m('band'), light: m('light'), calm: a.calm + (b.calm - a.calm) * t };
}

/** lamp channels 0..1 from the daylight (horizontal lux) and the hour; mode auto | on | off (off = the building, the street stays automatic) */
export function lampChannels(lux, t, mode = 'auto') {
  const L = Math.log2(Math.max(lux, 1e-3)), dusk = (from, to) => smooth(Math.log2(from), Math.log2(to), L), work = smooth(6.3, 7.5, t) * (1 - .35 * smooth(20.2, 22, t));
  const a = { office: work * (.34 + .66 * dusk(9000, 1100)) * glow(t), common: .75 + .25 * dusk(6000, 1000), facade: dusk(2200, 450), sign: dusk(5200, 900), street: dusk(900, 170), retail: smooth(6.2, 7, t) * (.55 + .45 * dusk(9000, 1300)) * (1 - .25 * smooth(21.3, 22, t)), screen: (1 - .75 * dusk(9000, 1100)) * (mode === 'on' ? 1 : work), vehicle: dusk(3200, 700) }; // monitors follow the light of the room: about as bright as a white wall, by day (273 cd/m2 for a white page) and in the evening
  if (mode === 'on') for (const k in a) if (k !== 'screen') a[k] = 1; if (mode === 'off') for (const k of ['office', 'common', 'facade', 'sign', 'retail', 'screen']) a[k] = 0; return a;
}

const DOME_FS = /* glsl */`${ATMO_GLSL}${FULLSKY_GLSL} layout(location=0) out vec4 o; in vec3 vDir;
uniform vec4 uDisc, uMoon; uniform vec3 uMoonSun, uMoonL; uniform float uPixelAngle; // uDisc: x radius, y vertical squash by refraction, z 1 = visible, w cap (kilonits)
float mh(vec2 p) { return fract(sin(dot(p, vec2(12.9898, 78.233))) * 43758.5453); } float mn(vec2 p) { vec2 i = floor(p), q = p - i; q *= q * (3. - 2. * q); return mix(mix(mh(i), mh(i + vec2(1., 0.)), q.x), mix(mh(i + vec2(0., 1.)), mh(i + 1.), q.x), q.y); }
void main() {
  vec3 d = normalize(vDir), c = clearSky(d), bg = vec3(0.); float cs = dot(d, uSkySun), px = max(uPixelAngle, 1e-5);
  if (uDisc.z > .5 && cs > .9998 && d.y > -.0008) { // sun: limb darkening per band, reddened and dimmed by its own path through the air
    vec3 e = d - uSkySun * cs, up = normalize(vec3(0., 1., 0.) - uSkySun * uSkySun.y), rt = cross(up, uSkySun); float r = length(vec2(dot(e, rt), dot(e, up) / uDisc.y)) / uDisc.x, m = sqrt(max(0., 1. - r * r)), a = 1. - smoothstep(1. - px / uDisc.x, 1. + px / uDisc.x, r);
    if (a > 0.) { const vec4 k = vec4(.50, .56, .62, .74); vec4 L = transmittance(RG + H0, max(d.y, .0002)) * (1. - k * (1. - m)) / (1. - k / 3.); vec3 s = max(TO_RGB * L, vec3(0.)) / (3.14159265 * uDisc.x * uDisc.x); bg += s * min(1., uDisc.w / max(dot(s, vec3(.2126, .7152, .0722)), 1e-6)) * a * smoothstep(-.0008, .0004, d.y); }
  }
  float cm = dot(d, uMoon.xyz); if (cm > .9999) { vec3 e = (d - uMoon.xyz * cm) / uMoon.w; float r = length(e), a = 1. - smoothstep(1. - px / uMoon.w, 1. + px / uMoon.w, r);
    if (a > 0.) { vec3 n = e - uMoon.xyz * sqrt(max(0., 1. - r * r)); vec2 q = vec2(dot(e, normalize(cross(vec3(0., 1., 0.), uMoon.xyz))), e.y) * 1.6; float maria = mix(.62, 1., smoothstep(.35, .62, mn(q * 1.7 + 3.) * .65 + mn(q * 4.1) * .35)); bg += uMoonL * maria * a * (pow(max(0., dot(n, uMoonSun)), .7) + .0012); } }
  if (d.y > 0.) { vec4 k = cloudAt(d); c = (c + bg) * k.a + k.rgb * uSkyPar.x; } else c += bg + uGroundGlow * smoothstep(0., .08, -d.y);
  o = vec4(c, 1.);
}`;

/** where the distance is left out (phones at the lightest level, core/guard.js): dark land that fades into the haze after a few kilometres. The sky alone has only the glowing haze there, by dusk an orange plain up to the house */
const withLand = fs => fs.replace('uniform vec4 uDisc', 'uniform vec3 uLand, uCamPos; uniform vec4 uDisc').replace('else c += bg +', 'else c = mix(c, uLand, exp(-max(uCamPos.y + 3., 2.) / max(-d.y, 1e-4) / 5000.)) + bg +');

export function create(ctx) {
  const house = houseOf(ctx), keys = ctx.materials?.bake?.manifest?.sunKeys; place(house); if (keys?.length === SUN_KEYS.length) SUN_KEYS.splice(0, keys.length, ...keys); { const d = dirWorld(SITE.lat < 0 ? 328 : 212, 0); G.uSkyPar.value.z = d[0]; G.uSkyPar.value.w = d[2]; } // the veil of dusk: VEIL_GLSL
  const { renderer, store } = ctx, gl = renderer.getContext(), q = k => ctx.params?.get?.(k); gl.getExtension('EXT_color_buffer_float'); gl.getExtension('EXT_color_buffer_half_float'); gl.getExtension('OES_texture_float_linear');
  const dbg = gl.getExtension('WEBGL_debug_renderer_info'), soft = /swiftshader|llvmpipe|software/i.test(`${dbg ? gl.getParameter(dbg.UNMASKED_RENDERER_WEBGL) : ''}`), tier = (ctx.quality?.once || ctx.quality)?.name || 'high' /* what stays for the whole visit: core/climb.js */;
  const size = +(q('skyres') || (soft ? 1024 : { low: 1024, medium: 1024, high: 2048, ultra: 2048 }[tier] || 2048)), envSize = +(q('envres') || (soft || tier === 'low' || tier === 'medium' ? 256 : 512)), instant = !!ctx.deterministic, phone = direct && !instant /* another hour comes in pieces */, plain = q('skylook') === '0'; // ?skylook=0: the physical sky, for measurements

  let atmo, clouds, env, U; const DU = {}, own = { uPane: G.uPane, uLand: { value: V3() }, uCamPos: G.uCamPos, uDisc: { value: new THREE.Vector4(ATMO.sunR, 1, 1, 2e4) }, uMoon: { value: new THREE.Vector4(0, 1, 0, .0045) }, uMoonSun: { value: V3() }, uMoonL: { value: V3() }, uClipFar: G.uClipFar ??= { value: 1 }, uPixelAngle: G.uPixelAngle ??= { value: .001 }, uEq: { value: new THREE.Matrix3() } }, FU = { uSkyRim: G.uSkyRim ??= { value: new THREE.Vector3(1, 1, 1) }, uSkyGrad: G.uSkyGrad ??= { value: V3() }, uSkyBand: G.uSkyBand ??= { value: V3() } }, balance = (G.uSkyBal ??= { value: new THREE.Vector4(1, 1, 1, 1) }).value, hooks = [];
  function build() { // everything that lives on the GPU (again after a lost context)
    U = { uSkySun: G.uSkySun, uSkyLut: G.uSkyLut, uSkyPano: G.uSkyPano, uSkyPar: G.uSkyPar, uNightZen: G.uNightZen, uNightHor: G.uNightHor, uGroundGlow: G.uGroundGlow };
    guard(renderer, () => { atmo = createAtmosphere(renderer, { uNightHor: G.uNightHor, ...FU }, phone); Object.assign(U, atmo.uniforms); clouds = createClouds(renderer, U, { size, pair: phone }); env = createEnv(renderer, U, { size: envSize, hooks, center: new THREE.Vector3(house.extent.c[0], Math.min(24, Math.round(house.roofAt / 2 + 1.5)), -house.extent.c[1]) }); });
    G.uSkyLut.value = atmo.viewTexture; G.uSkyPano.value = clouds.texture; G.uAerialTex.value = atmo.aerialTexture; G.uAerialRange.value = AERIAL.range; G.uEnv.value = env.texture; G.uEnvMips.value = env.lodMax; Object.assign(DU, U, own);
  }
  build();

  // ---------------------------------------------------------------- dome, stars
  const dome = new THREE.Mesh(new THREE.BoxGeometry(2, 2, 2), shown(new THREE.ShaderMaterial({ name: 'sky', glslVersion: THREE.GLSL3, side: THREE.BackSide, depthWrite: false, depthFunc: THREE.LessEqualDepth, toneMapped: false, uniforms: DU, fragmentShader: held(ctx.bare && !ctx.wg ? withLand(DOME_FS) : DOME_FS),
    vertexShader: 'uniform float uClipFar; out vec3 vDir; void main() { vDir = position; vec4 p = projectionMatrix * vec4(mat3(viewMatrix) * position, 1.); gl_Position = vec4(p.xy, uClipFar * p.w, p.w); }' })));
  dome.name = 'sky'; dome.frustumCulled = false; dome.renderOrder = 1e6; dome.layers.set(LAYER.OPAQUE); dome.userData = { sky: true, depthMaterial: null, shadowMaterial: null };
  const nS = STARS.length + 2, sp = new Float32Array(nS * 3), sc = new Float32Array(nS * 3); STARS.forEach(([ra, de, v, bv], i) => { const a = ra * 15 * D, e = de * D, E = 10 ** (-.4 * (v + 14.18)) * 1e-3; sp.set([Math.cos(e) * Math.cos(a), Math.cos(e) * Math.sin(a), Math.sin(e)], i * 3); sc.set(starColor(bv).map(x => x * E), i * 3); });
  const sg = new THREE.BufferGeometry(); sg.setAttribute('position', new THREE.BufferAttribute(sp, 3)); sg.setAttribute('aE', new THREE.BufferAttribute(sc, 3));
  const stars = new THREE.Points(sg, shown(new THREE.ShaderMaterial({ name: 'sky:stars', glslVersion: THREE.GLSL3, transparent: true, blending: THREE.AdditiveBlending, depthWrite: false, depthFunc: THREE.LessEqualDepth, toneMapped: false, uniforms: DU,
    vertexShader: `${FULLSKY_GLSL} uniform mat3 uEq; uniform float uClipFar, uPixelAngle; in vec3 aE; out vec3 vE; void main() { vec3 d = gl_VertexID < ${STARS.length} ? uEq * position : position; vec4 p = projectionMatrix * vec4(mat3(viewMatrix) * d, 1.); gl_Position = vec4(p.xy, uClipFar * p.w, p.w); gl_PointSize = 3.6; float y = max(d.y, .01);
      vE = d.y < .005 ? vec3(0.) : aE * exp(-vec3(.17, .25, .42) / y) * cloudAt(d).a / (uPixelAngle * uPixelAngle * 2.6); }`, fragmentShader: held('layout(location=0) out vec4 o; in vec3 vE; void main() { vec2 p = (gl_PointCoord - .5) * 3.6; o = vec4(vE * exp(-dot(p, p) * 1.2), 1.); }') })));
  stars.name = 'sky:stars'; stars.frustumCulled = false; stars.renderOrder = 1e6 + 1; stars.layers.set(LAYER.OPAQUE); stars.userData = { sky: true, depthMaterial: null, shadowMaterial: null };
  const group = new THREE.Group(); group.name = 'sky'; group.add(dome, stars); ctx.pipeline?.ahead?.(meshes([...atmo.passes, ...clouds.passes, ...env.passes]), { flat: true }); ctx.pipeline?.ahead?.([dome, stars]);

  // ---------------------------------------------------------------- light of the current moment (CPU, exact, no latency)
  const state = { time: NaN, elevation: 0, azimuth: 0, lux: 0, night: 0, sunVisible: 1, scale: 1, /** the light of the sky has been read back at least once; before that G holds the values of globals.js, a bright day. Phones: while the hour moves it is so for one picture in .35 s, then the probes of the rooms may take it over (mat_bake.js, step: 13 ms of work and 3 MB for the card) */ known: false, moving: false }, target = new Float32Array(64); let horizon = null, cloudT = 1, lastDir = V3(), moonUp = false, sunRaw = [0, 0, 0], ready = false;
  const suns = new Map(), sunE = el => { let E = suns.get(el); if (!E) { if (suns.size > 7) suns.clear(); suns.set(el, E = el < -.35 ? [0, 0, 0] : sunIlluminance(el)); } return E; }; // the far view asks again for the same hour, several times per picture
  function relight(t) {
    const s = sun(t), m = moon(t), el = s.el, mu = Math.sin(el * D), dir = dirWorld(s.az, el), E = sunE(el), sk = toRGB(skyIrradianceGround(mu)), blocked = horizon ? smooth(-.3, .3, el - horizon(s.az)) : 1; sunRaw = E.map(v => v * blocked);
    const lux = (lum(sk) + lum(sunRaw) * Math.max(0, mu)) * 1000, dark = 1 - smooth(-3, 1, Math.log10(Math.max(lux, 1e-4))); Object.assign(state, { time: t, elevation: el, azimuth: s.az, lux, night: dark, moon: { elevation: m.el, azimuth: m.az, phase: m.phase } });
    const look = plain ? { rim: [1, 1, 1], grad: [0, 0, 0], band: [0, 0, 0], light: [1, 1, 1], calm: 0 } : skyLook(el); FU.uSkyRim.value.fromArray(look.rim); FU.uSkyGrad.value.fromArray(look.grad); FU.uSkyBand.value.fromArray(look.band); balance.set(...look.light, 1 - look.calm);
    own.uLand.value.fromArray([.075, .08, .055].map((a, i) => a / Math.PI * (sk[i] + sunRaw[i] * Math.max(0, mu)))); G.uSkySun.value.set(...dir); const ref = lum(sk) / Math.PI + 4e-6; state.scale = ref; G.uSkyPar.value.x = ref; G.uSkyPar.value.y = plain ? 0 : veilAt(el) * clouds.veil;
    // direct light: the sun, then the moon (a crescent of 24 % on this date: ~0.01 lux) once the sun has no light left
    moonUp = el < -5 && m.el > 2; const w = moonUp ? dirWorld(m.az, m.el) : dirWorld(s.az, Math.max(el, -.3)); G.uSunDir.value.set(...w);
    own.uDisc.value.set(ATMO.sunR, 1 - .17 * Math.exp(-Math.max(el, 0) / 1.6), el > -.4 ? 1 : 0, 2e4); const T = opticalDepth(ATMO.Rg + ATMO.hView, Math.sin(Math.max(m.el, .5) * D), toTop(ATMO.Rg + ATMO.hView, Math.sin(Math.max(m.el, .5) * D)), 24).map(x => Math.exp(-x)), mt = toRGB(T).map(v => v / 131);
    own.uMoon.value.set(...dirWorld(m.az, m.el), .2725 / m.r); own.uMoonSun.value.set(...dirWorld(s.az, s.geo)); own.uMoonL.value.set(2.9 * mt[0], 2.75 * mt[1], 2.5 * mt[2]).multiplyScalar(m.el > -.3 ? 1 : 0);
    state.moonE = moonUp ? mt.map(v => v * 2.7e-4 * 10 ** (-.4 * (.026 * (180 - m.elong) + 4e-9 * (180 - m.elong) ** 4))) : [0, 0, 0];
    // lamps, then the light they leave in the haze and on the streets around
    const L = state.lamps = lampChannels(lux, t, store.get('lights')); G.uLampA.value.set(L.office, L.common, L.facade, L.sign); G.uLampB.value.set(L.street, L.retail, L.screen, L.vehicle);
    G.uNightZen.value.set(3.4e-5, 5.0e-5, 1.2e-4).multiplyScalar(.1 + .9 * L.street); G.uNightHor.value.set(1.7e-4, 1.4e-4, 1.5e-4).multiplyScalar(.1 + .9 * L.street); // skyglow of the bay area: 0.05 cd/m2 overhead, 0.15 at the horizon
    G.uGroundGlow.value.set(5.2e-4, 3.7e-4, 2.1e-4).multiplyScalar(L.street);
    sunKeyWeights(t, G.uSunKeys.value); const th = lst(t), e1 = star(0, 0, th), e2 = star(6, 0, th), e3 = star(0, 90, th), c = [e1, e2, e3].map(h => dirWorld(h.az, h.el)); own.uEq.value.set(c[0][0], c[1][0], c[2][0], c[0][1], c[1][1], c[2][1], c[0][2], c[1][2], c[2][2]);
    stars.visible = el < 2; if (stars.visible) planets(t).forEach((p, i) => { const k = (STARS.length + i) * 3, E1 = 10 ** (-.4 * (p.mag + 14.18)) * 1e-3; sg.attributes.position.array.set(dirWorld(p.az, p.el), k); sg.attributes.aE.array.set([E1, E1, E1 * .92], k); }); for (const a of [sg.attributes.position, sg.attributes.aE]) { if (direct) { a.clearUpdateRanges(); a.addUpdateRange(STARS.length * 3, 6); } a.needsUpdate = stars.visible; } // only the planets move against the stars, and nobody sees them by day
    if (!phone) clouds.light(el, t); beam(); if (lastDir.angleTo(G.uSunDir.value) > 3e-4) { lastDir.copy(G.uSunDir.value); ctx.pipeline?.invalidateShadows?.(); } else ctx.pipeline?.history?.soften?.(); ctx.emit?.('sun', state);
  }
  function beam() { const k = cloudT; state.sunVisible = k; if (moonUp) G.uSunE.value.set(...state.moonE); else G.uSunE.value.set(sunRaw[0] * k, sunRaw[1] * k, sunRaw[2] * k); state.E = G.uSunE.value.toArray(); }
  function applyIntegrals(f) { // f = blend factor towards the latest integrals of the cube
    const t = target, mixv = (v, o) => { const g = .2126 * t[o] + .7152 * t[o + 1] + .0722 * t[o + 2], w = balance.w; v.x += ((g + (t[o] - g) * w) * balance.x - v.x) * f; v.y += ((g + (t[o + 1] - g) * w) * balance.y - v.y) * f; v.z += ((g + (t[o + 2] - g) * w) * balance.z - v.z) * f; }; for (let i = 0; i < 9; i++) mixv(G.uSkySH.value[i], i * 4); for (let i = 0; i < 4; i++) mixv(G.uSkyLow.value[i], (9 + i) * 4); mixv(G.uSkyZen.value, 52); cloudT += (.04 + .96 * clamp(t[60]) ** .38 - cloudT) * f; beam(); // most of what a thin cloud takes from the beam continues within a few degrees of the sun: still sunlight for a building
  }

  // ---------------------------------------------------------------- scheduling
  let dirty = true, envDirty = true, job = null, aer = 0, weather = store.get('weather') || 'clear', changing = false, wetting = false, wetGoal = weather === 'wet' ? 1 : 0, envAge = 0, clock = 0, jump = false; /* another hour was chosen, not the next step of a slider: its light arrives in one piece, without gliding */ clouds.setWeather(weather, 1); clouds.drift(0); G.uWet.value = wetGoal;
  store.on('weather', w => { from = looks(); weather = w || 'clear'; wetGoal = weather === 'wet' ? 1 : 0; changing = wetting = true; }); store.on('lights', () => { dirty = true; });
  const take = b => { if (b.every(Number.isFinite)) target.set(b); }; // one bad texel in the cube would otherwise darken everything until the page is loaded again: a NaN never leaves the blend
  function* envJob() { env.faces(); yield; env.prefilter(0, 2); yield; env.prefilter(2, env.levels); yield; const p = env.integrals(false); let done = false; p.then(b => { take(b); done = true; }).catch(() => { done = true; }); while (!done) yield; env.swap(); G.uEnv.value = env.texture; }
  function full() { // everything at once: first frame and reproducible screenshots
    if (phone) clouds.light(state.elevation, state.time); atmo.update(state.elevation, 1 / state.scale); clouds.all(); G.uSkyLut.value = atmo.viewTexture; G.uSkyPano.value = clouds.texture; env.faces(); env.prefilter(); if (ctx.wg) env.integrals(false).then(b => { take(b); applyIntegrals(1); applyIntegrals(1); state.known = true; }); /* WebGPU never waits */ else { take(env.integrals(true)); state.known = true; } env.swap(); G.uEnv.value = env.texture; applyIntegrals(1); applyIntegrals(1); aer = AERIAL.nz; envDirty = false; job = null; ready = true;
    if (phone) { work = null; old = broken = false; env.drop(); G.uAerialTex.value = atmo.aerialTexture; measured(target); gauge(); light.sky.copy(light.now); light.haze.copy(light.now); steps(); lit = state.scale; ahead = false; }
  }

  // ---------------------------------------------------------------- phones: in pieces
  // Whoever dragged the hour had all of this drawn anew in every second picture, much of it in one: six faces with the whole far view (1.5 million corners), 1.7 million texels, up to 88 passes, and a fence for the numbers that held the page up for 40 to
  // 60 ms. Now every picture gets
  //   at once    sun, look, lamps, the clear sky of the dome (two small tables) and the light of the sky on everything, this from the table of the day (sky/day.js);
  //   one piece  of a round that makes the rest for one moment: the clouds in four strips and the haze with them, the faces of the cube one after the other, its blurred levels. The light of that moment is kept and put in place for every piece (hold), so
  //              they fit together. What the shaders read changes only when all of a kind is there; until then it is made as bright as the sky has become (uSkyStep, uHazeStep).
  // While the hour goes on moving a new round follows each that is done. When it rests, what is out of date is dropped and the last round runs twice as fast; then the clouds become sharp, the cube is made once more with them, and its integrals are
  // measured, without waiting for them: at rest everything is what it always was.
  const light = { now: V3(), sky: V3(), haze: V3() } /* how bright the sky is near the horizon: now, and in the cube and the haze that are being shown */, other = new Float32Array(64), copy = v => (typeof v === 'number' ? v : Array.isArray(v) ? v.map(copy) : v.clone ? v.clone() : v.slice());
  let day = null, known = null /* what was measured last */, from = { [weather]: 1 } /* the looks that the sky comes from, with their shares: another weather can be chosen while the last one is still on its way */, asked = false, work = null, old = false /* the round has another light than the picture */, still = 9 /* seconds since the last change */, broken = false /* a round was dropped, and none has come to its end since */, spare = false /* the round is only upkeep: clouds that have drifted on. It stands still while the view moves fast, every picture is short then */, told = 0, lit = 1 /* state.scale of the clouds that are shown: they are stored against it */, ahead = false /* … and they are younger than the round */, holds = [], kept = [], moment = null;
  const looks = () => { const left = clouds.left, w = {}; for (const k in from) w[k] = from[k] * left; w[weather] = (w[weather] || 0) + 1 - left; return w; };
  const measured = b => { if (b.every(Number.isFinite)) { if (b !== target) target.set(b); known = { t: state.time, weather, scale: state.scale, light: Float32Array.from(b), over: null }; } };
  /** the light of the sky at an hour as it is going to be measured, as well as one can tell without the graphics card: into target */
  function expect(t) {
    const m = known, plus = i => i < 3 || i > 35; /* what cannot be negative */ if (!day) { if (m) for (let i = 0; i < 60; i++) target[i] = m.light[i] * state.scale / m.scale; return; }
    const w = looks(); target.fill(0); for (const n in w) if (w[n] > 0) { day.dayLight(t, n, other); for (let i = 0; i < 64; i++) target[i] += other[i] * w[n]; }
    const k = m ? (w[m.weather] || 0) / (1 + ((t - m.t) / 1.5) ** 2) : 0; if (!(k > 0)) return; // the last measurement had something more or less than the table: that holds for the hours around it
    if (!m.over) { day.dayLight(m.t, m.weather, other); const E = day.bright(other); m.over = m.light.map((v, i) => (i > 59 ? v - other[i] : plus(i) ? clamp(v / Math.max(other[i], 1e-9), .5, 2) - 1 : (v - other[i]) / E)); }
    const E = day.bright(target) * k; for (let i = 0; i < 60; i++) target[i] = plus(i) ? target[i] * (1 + m.over[i] * k) : target[i] + m.over[i] * E; target[60] = clamp(target[60] + m.over[60] * k * Math.exp(-Math.abs(t - m.t) * 3));
  }
  function gauge() { const F = [FU.uSkyRim.value, FU.uSkyGrad.value, FU.uSkyBand.value]; ['x', 'y', 'z'].forEach((a, c) => { let L = 0; for (let i = 36; i < 52; i += 4) L += target[i + c]; light.now[a] = Math.max(L / 4, 1e-9) * Math.max(F[0][a] * Math.exp(-F[1][a] * .2) + F[2][a] * .018, .05); }); }
  /** down to a thousandth: from sunset to night in one pull is three powers of ten, and a cube that stays too bright glows in every pane. Up by eight at most, the haze by a hundred: in a cube of the night are lamps as well, and all panes would shine with them */
  function steps() { for (const a of ['x', 'y', 'z']) { G.uSkyStep.value[a] = clamp(light.now[a] / light.sky[a], .001, 8) - 1; G.uHazeStep.value[a] = clamp(light.now[a] / light.haze[a], .001, 100) - 1; } }
  /** light of the moment the round belongs to in place of that of the picture, and back again */
  function hold() { for (let i = 0; i < holds.length; i++) { const u = holds[i], v = u.value; u.value = kept[i]; kept[i] = v; } const s = api.state; api.state = moment; moment = s; }
  function begin(all) { // all: another light; else only the cube, because the clouds have become sharp or drifted on, or the far view has arrived
    spare = !all; if (all) clouds.light(state.elevation, state.time); holds = [G.uSkyLut, G.uSkyStep, G.uHazeStep, G.uSunDir, G.uSunE, G.uSkySH, G.uSkyLow, G.uSkyZen, G.uSunKeys, G.uSkySun, G.uSkyPar, G.uSkyBal, G.uNightZen, G.uNightHor, G.uGroundGlow, G.uLampA, G.uLampB, G.uWet, FU.uSkyRim, FU.uSkyGrad, FU.uSkyBand, ...['uCum', 'uAlt', 'uAltB', 'uCir', 'uGap', 'uAmb', 'uWindC', 'uWindA', 'uWindI'].map(k => U[k])];
    kept = holds.map((u, i) => (i ? copy(u.value) : all ? atmo.backView : u.value)); moment = { ...state }; old = envDirty = false; if (all) ahead = false; work = pieces(all, state.elevation, 1 / state.scale, light.now.clone());
  }
  function* pieces(all, el, k, now) { // what is handed over is done when the light of the picture is back in place
    if (all) {
      atmo.update(el, k, { from: 0, to: 0, back: true }); yield; const n = AERIAL.nz / 4; for (let i = 0; i < 4; i++) { if (i) yield; clouds.strip(i, 4); atmo.update(el, k, { layers: [], from: i * n, to: i * n + n, back: true }); }
      yield () => { if (!ahead) { clouds.show(); lit = 1 / k; } G.uSkyPano.value = clouds.texture; atmo.showHaze(); G.uAerialTex.value = atmo.aerialTexture; light.haze.copy(now); steps(); kept[2].set(0, 0, 0); if (!old) { atmo.showView(); G.uSkyLut.value = atmo.viewTexture; } };
    }
    for (let f = 0; f < 6; f++) { api.busy = env.hooks.length > 0; env.face(f); yield; }
    env.mips(); env.prefilter(1, 2, 0, 3); yield; env.prefilter(1, 2, 3, 6); yield; env.prefilter(2, 4); yield; env.prefilter(4); return () => { env.swap(); G.uEnv.value = env.texture; light.sky.copy(now); steps(); broken = false; if (!old) env.ask(); };
  }
  function piece() { let r; hold(); try { r = work.next(); } finally { hold(); } if (r.done) work = null; r.value?.(); }
  function inPieces(dt, relit) {
    if (!asked && globalThis.__READY) { asked = true; const own = house.id === 'status' ? null /* its day is the one that comes with the code */ : ctx.assets?.jsonOpt?.('data/day.json') ?? null; Promise.all([import('./sky/day.js'), own]).then(([m, f]) => { day = m.dayOf(f); }).catch(e => ctx.report?.('sky, light of the day', e)); } /* not before the first picture; until it is there, the last measurement is made brighter or darker */ const b = relit || (ctx.motion?.fast && !state.moving) /* it may have to wait for the graphics card, and it is no hurry */ ? null : env.fetch(); if (b) measured(b); api.busy = false; envAge += dt; const drop = () => { if (work && !broken) { work = null; broken = true; } }; // never two in a row: under a slider that creeps, a step every .15 s, the cube would never be renewed
    if (relit) {
      if (still > .2) drop(); /* the upkeep at rest */ still = 0; old = true; envAge = 0; env.drop(); expect(state.time); applyIntegrals(1); gauge(); steps();
      if (work && kept[0] === G.uSkyLut.value) atmo.showView(); /* the round keeps its table */ atmo.update(state.elevation, 1 / state.scale, { layers: [0, 1], from: 0, to: 0 }); G.uSkyLut.value = atmo.viewTexture;
      if (!(Math.abs(Math.log(state.scale / lit)) < .4)) { clouds.light(state.elevation, state.time); clouds.now(); G.uSkyPano.value = clouds.texture; lit = state.scale; ahead = true; }
    } else { still += dt; applyIntegrals(1 - Math.exp(-dt * 14)); }
    state.moving = still < .2; told += dt; state.known = !state.moving || told > .35; if (state.known) told = 0; if (old && still > .1) drop();
    const calm = !ctx.motion?.fast; if (!work) { if (old) begin(true); else if (!state.moving && calm) { if (envDirty || envAge > 4) { envAge = 0; begin(false); } else if (clouds.sharp) clouds.step(1); else { clouds.step(4); if (clouds.sharp) envDirty = true; } G.uSkyPano.value = clouds.texture; } }
    for (let n = state.moving ? 1 : 2; n > 0 && work && (calm || !spare); n--) piece();
  }
  function update(dt = 0) {
    if (ctx.wg && !ready && !ctx.wg.base) return; const t = store.get('time'); let relit = false; clock += dt;
    if (changing) { changing = clouds.setWeather(weather, instant ? 1 : 1 - Math.exp(-dt * 2.2)); dirty = true; }
    if (wetting) { const gap = (wetGoal - G.uWet.value) * Math.exp(-dt * 1.2); wetting = !instant && Math.abs(gap) > .004; G.uWet.value = wetting ? wetGoal - gap : wetGoal; ctx.pipeline?.history?.soften?.(); } // takes longer than the sky (4.6 s) and needs no new sky; dry is exactly 0, the shaders leave out all work for rain then
    if (t !== state.time || dirty) { if (!(Math.abs(t - state.time) < .2)) { jump = true; job = null; } relight(t); dirty = false; relit = true; }
    if (!ready || instant) { if (relit || envDirty) guard(renderer, full); return; }
    let whole = false; clouds.drift(clock); if (phone) { jump = false; guard(renderer, () => inPieces(dt, relit)); return; } guard(renderer, () => {
      if (relit) { atmo.update(state.elevation, 1 / state.scale, { from: 0, to: 0 }); clouds.coarse(); envDirty = true; aer = 0; envAge = 0; } else if (clouds.sharp) clouds.step(1); else { clouds.step(4); if (clouds.sharp) envDirty = true; }
      if (aer < AERIAL.nz) { atmo.update(state.elevation, 1 / state.scale, { layers: [], from: aer, to: Math.min(AERIAL.nz, aer + 16) }); aer += 16; }
      envAge += dt; if (!job && (envDirty || envAge > 4)) { job = envJob(); envDirty = false; envAge = 0; } if (job?.next().done) { job = null; if (jump) { jump = false; whole = true; } }
    });
    applyIntegrals(whole ? 1 : 1 - Math.exp(-dt * 14));
  }

  // ---------------------------------------------------------------- equirectangular export (path tracer)
  function readLatLong(w = 1024, h = 512, { sun: withSun = false, light = false } = {}) {
    const rt = target2D(w, h, { type: THREE.FloatType, minFilter: THREE.NearestFilter, magFilter: THREE.NearestFilter }), m = pass('latlong', `${FULLSKY_GLSL}${SKY_LIGHT}${SHARE_GLSL} layout(location=0) out vec4 o; in vec2 vUv; uniform vec3 uE; void main() { float a = (vUv.x - .5) * 6.283185307, e = (vUv.y - .5) * 3.141592654; vec3 d = vec3(cos(e) * cos(a), sin(e), cos(e) * sin(a)), c = fullSky(d);${light ? ' c = skyLit(d, vec4(c, veilShare(d, c)));' : ''} if (dot(d, uSkySun) > cos(.00465)) c += uE; o = vec4(c, 1.); }`, { ...U, uSkyBal: G.uSkyBal, uE: { value: V3() } }), px = new Float32Array(w * h * 4);
    if (withSun) m.uniforms.uE.value.copy(G.uSunE.value).divideScalar(Math.PI * ATMO.sunR ** 2); guard(renderer, () => { draw(renderer, m, rt); renderer.readRenderTargetPixels(rt, 0, 0, w, h, px); }); rt.dispose(); m.dispose(); return px;
  }
  const api = {
    group, dome, presets: PRESETS, state, busy: false, crossings: (el, ...a) => crossings(el, ...a), sunAt: t => { const s = sun(t); return { elevation: s.el, azimuth: s.az, dir: dirWorld(s.az, s.el), E: sunE(s.el) }; }, update, readLatLong,
    onEnv(fn) { const eye = V3(), h = a => { const p = G.uCamPos.value, px = G.uPixelAngle.value; eye.copy(p); p.copy(a.center); G.uPixelAngle.value = 2 / a.target.width; try { fn(a); } finally { p.copy(eye); G.uPixelAngle.value = px; } }; hooks.push(h); envDirty = true; return () => { const i = hooks.indexOf(h); if (i >= 0) hooks.splice(i, 1); envDirty = true; }; }, invalidateEnv() { envDirty = true; }, /** the light of the current hour completely and at once (clouds, reflections, ambient light); else it takes some frames. For still pictures right after a change of hour or weather */ settle() { if (store.get('time') !== state.time || dirty) { relight(store.get('time')); dirty = false; } jump = false; guard(renderer, full); }, setHorizon(fn) { horizon = fn; dirty = true; },
    get _() { return { atmo, clouds, env, U }; }, dispose() { atmo.dispose(); clouds.dispose(); env.dispose(); dome.material.dispose(); dome.geometry.dispose(); stars.material.dispose(); sg.dispose(); },
  };
  renderer.domElement.addEventListener('webglcontextrestored', () => { build(); /* the old objects died with the old context */ clouds.setWeather(weather, 1); clouds.drift(clock); job = null; dirty = true; ready = false; });
  ctx.sun = state; return api;
}
