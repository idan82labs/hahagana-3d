// Optics and shape of the panes, shared by the glass materials, by reflection rays that hit glass (rt/trace.glsl.js) and by the light patches a facade throws (glass_caustics).
// The offline renderer (engine/crates/rt-core/src/glass.rs) uses the same formulas and numbers: change both or neither.
import { float as f, vec } from '../sky/gpu.js'; import { HOUSE } from './house.glsl.js';

/**
 * r0 / b0   reflectance at normal incidence seen from outside / from the room (rgb), rising to 1 at grazing with the Fresnel curve of glass
 * t0        transmittance at normal incidence (rgb)          ghost  share of r0 that comes from the inner sheet (second, displaced image); 0 = single sheet
 * thick     glass in the light path (m)                      tilt   mounting angle, standard deviation (rad); the largest is 2.4 x
 * bow       deflection of a long pane in its middle (m, + = outwards)      wave   slope of the roller waves of tempered glass (rad), 0.31 m apart along the height
 * dirt, smudge 0..1 amounts                                  edge   colour of the cut edge seen through the glass (rgb), null = framed
 */
const COATED = { r0: [.245, .285, .345], b0: [.15, .14, .13], t0: [.415, .43, .405], ghost: .08, thick: .014, tilt: .0021, bow: -.0014, wave: .0007, dirt: 1, smudge: 0 };
export const TYPES = {
  facade: { kind: 0, strong: 1, ...COATED },
  spandrel: { kind: 1, strong: 1, ...COATED, r0: [.19, .235, .32] },   // measured in the pictures of the project: .8-.95 of the light of an unlit window beside it at dusk, and bluer
  retail: { kind: 2, strong: 1, r0: [.145, .147, .149], b0: [.145, .147, .149], t0: [.80, .815, .80], ghost: .46, thick: .02, tilt: .001, bow: -.0009, wave: 0, dirt: .5, smudge: .6 },
  balustrade: { kind: 3, strong: 0, r0: [.08, .08, .08], b0: [.08, .08, .08], t0: [.83, .88, .855], ghost: 0, thick: .0215, tilt: .0014, bow: 0, wave: .0005, dirt: .7, smudge: .25, edge: [.10, .34, .25] },
  partition: { kind: 4, strong: 0, r0: [.08, .08, .08], b0: [.08, .08, .08], t0: [.88, .895, .885], ghost: 0, thick: .012, tilt: .0005, bow: 0, wave: .0003, dirt: 0, smudge: .25, edge: [.16, .38, .30] },
  door: { kind: 5, strong: 0, r0: [.08, .08, .08], b0: [.08, .08, .08], t0: [.88, .895, .885], ghost: 0, thick: .012, tilt: .0007, bow: 0, wave: .0005, dirt: .3, smudge: 1 },
  car: { kind: 6, strong: 0, r0: [.08, .08, .08], b0: [.08, .08, .08], t0: [.27, .31, .32], ghost: 0, thick: .004, tilt: 0, bow: 0, wave: 0, dirt: .3, smudge: 0 },
  mirror: { kind: 7, strong: 1, r0: [.89, .91, .91], b0: [.89, .91, .91], t0: [0, 0, 0], ghost: 0, thick: 0, tilt: .0004, bow: 0, wave: 0, dirt: 0, smudge: .3 },
};
/** material id -> type; every other id with the glass flag behaves like clear glass in the colour of the material */
export const TYPE_OF = { glass_facade: 'facade', glass_spandrel: 'spandrel', glass_retail: 'retail', glass_balustrade: 'balustrade', glass_partition: 'partition', glass_door: 'door', glass_car: 'car', mirror: 'mirror' };

/** no uniforms, no samplers */
export const GLASS_OPTICS = /* glsl */`
#ifndef GLASS_OPTICS_GLSL
#define GLASS_OPTICS_GLSL
/** unpolarised Fresnel curve of glass (n 1.52), rescaled to 0 at normal incidence and 1 at grazing */
float glassCurve(float c) {
  float g = sqrt(1.3104 + c * c), a = (g - c) / (g + c), b = (c * (g + c) - 1.) / (c * (g - c) + 1.); return max((.5 * a * a * (1. + b * b) - .04258) / .95742, 0.);
}
/** whole unit for cos = c: r reflectance on the side with r0, t transmittance (absorption grows with the path 1/cos in the glass); rf = r0 of the outside. r + t <= 1.
 * m: at steep angles the other faces add their share; .6 for single sheets and coated units, 1.4 for clear units (kind 2) stays within .03 of a calculation face by face up to 85 degrees */
void glassRT(float c, int kind, vec3 r0, vec3 rf, vec3 t0, out vec3 r, out vec3 t) {
  float s = glassCurve(c), m = kind == 2 ? 1.4 : .6; s *= (1. + m) / (1. + m * s); r = r0 + (1. - r0) * s; t = (1. - rf) * (1. - s) * pow(t0 / (1. - rf), vec3(inversesqrt(1. - (1. - c * c) * .43283)));
}
#endif
`;

/** panes are never flat: tilt by mounting, bulge of the sealed unit, waves of the tempering furnace. Constants per pane in the vertex shader, slopes per pixel */
export const GLASS_PANE = /* glsl */`
#ifndef GLASS_PANE_GLSL
#define GLASS_PANE_GLSL
float paneRnd(float rnd, float k) { return fract(rnd * k + .137 * k) * 2. - 1.; }   // -1..1, same numbers as Pane::shape in glass.rs
/** rnd = _PANE.z, s = size (m), g = tilt, bow, wave of the type. a: tilt x, tilt y (rad), bow (m), wave slope · b: wave phase, radians per metre, twist (rad) */
void paneShape(float rnd, vec2 s, vec3 g, out vec4 a, out vec3 b) {
  float q = min(s.x, s.y); q *= q; q *= q;
  a = vec4(vec2(paneRnd(rnd, 57.31) + paneRnd(rnd, 31.07), paneRnd(rnd, 91.73) + paneRnd(rnd, 43.91)) * 1.2247 * g.x,
    g.y * (.75 + .6 * paneRnd(rnd, 23.17)) * (paneRnd(rnd, 67.3) > .84 ? -.7 : 1.) * q / (q + .13), g.z * (.65 + .35 * paneRnd(rnd, 11.9)));
  b = vec3(paneRnd(rnd, 37.7) * 3.14159, 6.28319 / (.31 * (1. + .12 * paneRnd(rnd, 83.1))), paneRnd(rnd, 13.7) * .25 * g.x);
}
/** slopes d(height)/dx, d(height)/dy of the outer sheet (xy) and of the inner sheet (zw), height positive outwards; p = point in the pane (m), fp = size of a pixel on the glass (m): what a pixel cannot resolve fades out */
vec4 paneSlopes(vec2 p, vec2 s, vec4 a, vec3 b, float fp) {
  if (s.x <= 0.) return vec4(0.);
  bool tall = s.y >= s.x; vec2 k = tall ? s : s.yx, q = tall ? p : p.yx; float u = clamp(q.x / k.x, 0., 1.), w = 3.14159 / k.x;
  vec2 t = w * clamp(vec2(q.y, k.y - q.y), 0., 9.), e = exp(-t);                                                      // plate held along its edges: quartic across the short side,
  vec2 z = vec2(3.2 / k.x * (1. + u * u * (4. * u - 6.)) * max(1. - (1. + .5 * t.x) * e.x - (1. + .5 * t.y) * e.y, 0.),   // boundary layer towards the two short edges
    3.2 * u * (1. + u * u * (u - 2.)) * w * .5 * ((1. + t.x) * e.x - (1. + t.y) * e.y)) * a.z * (1. - smoothstep(.2, .7, fp)); if (!tall) z = z.yx;
  vec2 c = a.xy + b.z * (p.yx / s.yx * 2. - 1.); float v = a.w * sin(p.y * b.y + b.x) * (1. - smoothstep(.05, .14, fp));
  return vec4(c + z + vec2(0., v), c - .8 * z);
}
/** direction across the pane (u) for an outside normal n; v = cross(n, u) points up */
vec3 paneU(vec3 n) { return normalize(cross(abs(n.y) > .99 ? vec3(0., 0., -1.) : vec3(0., 1., 0.), n)); }
#endif
`;

/** `float sunTap(vec3 p)`: one filtered tap of the sun shadow at a point in the air, 1 outside of the cascades; needs COMMON */
export const SUN_TAP = /* glsl */`
#ifndef SUN_TAP_GLSL
#define SUN_TAP_GLSL
float sunTap(vec3 p) {
  for (int c = 0; c < 4; c++) { if (c >= uShadowCount) return 1.; if (uShadowBox[c].z < .5) continue; vec3 q = (uShadowMat[c] * vec4(p, 1.)).xyz; vec2 a = abs(q.xy - .5); if (max(a.x, a.y) < .49 && q.z > 0. && q.z < 1.) return textureGrad(uShadowTex, vec4(q.xy, float(c), q.z), vec2(0.), vec2(0.)); }
  return 1.;
}
#endif
`;

/**
 * The sky as a pane mirrors it: `vec3 paneSky(d, e)`, e = radiance in direction d, a = share of it that has no filter (alpha of uEnv); needs SKY.
 * The graduated filter of the look (SKY_LOOK in sky.js) belongs in front of the upper part of a picture, not in front of the mirror images below it. By day the panes therefore show the sky without it,
 * 1.7 to 1.9 times as bright and greyer, as on page 10 of the brochure. Its evening pictures (pages 3, 5, 9) have dark, calm panes: the filter comes back while the sun sinks from 20 to 3 degrees.
 * uPaneRim, uPaneGrad, uPaneBand = the values of the filter (glass_caustics.glsl.js); a program that does not bind the sky gets the picture as it is
 */
export const PANE_SKY = /* glsl */`
#ifndef PANE_SKY_GLSL
#define PANE_SKY_GLSL
uniform vec3 uPaneRim, uPaneGrad, uPaneBand;
vec3 paneSky(vec3 d, vec4 e) { float y = max(d.y, 0.); return e.rgb / mix(vec3(1.), mix(uPaneRim * exp(-uPaneGrad * y) + uPaneBand * exp(-20. * y), vec3(1.), e.a), smoothstep(${f(Math.sin(3 * Math.PI / 180))}, ${f(Math.sin(20 * Math.PI / 180))}, uSkySun.y)); }
#endif
`;

/** facade pane seen from far away, e.g. by a reflection ray: `vec3 glassFar(p, n, rd, kind, seed, inner)`; needs COMMON + SKY. n faces the ray, seed = any stable number per pane, inner = light that comes from the room (rtBehind() in rt/trace.glsl.js), a 0 = unknown: a mean room */
export const GLASS_FAR = /* glsl */`
${HOUSE}${GLASS_OPTICS}${PANE_SKY}
#ifndef GLASS_FAR_GLSL
#define GLASS_FAR_GLSL
uniform vec4 uGlassFin;   // flanks of the bars: rgb what they scatter, a what their lacquer mirrors
vec3 glassFar(vec3 p, vec3 n, vec3 rd, int kind, float seed, vec4 inner) {
  bool clear = kind >= 2; vec3 r0 = clear ? ${vec(TYPES.retail.r0)} : kind == 1 ? ${vec(TYPES.spandrel.r0)} : ${vec(COATED.r0)}, t0 = clear ? ${vec(TYPES.retail.t0)} : ${vec(COATED.t0)}, r, t; glassRT(clamp(-dot(rd, n), .02, 1.), kind, r0, r0, t0, r, t);
  vec3 m = reflect(rd, n), q = vec3(m.x, abs(m.y) + .01, m.z), sky = paneSky(q, textureLod(uEnv, q, 0.)); if (m.y < 0.) sky = mix(sky, skyIrradiance(vec3(0., 1., 0.)) * .065, smoothstep(0., .08, -m.y));
  vec2 a = rd.xz - n.xz * dot(rd.xz, n.xz); float l = length(a), fin = min(.115 * l / max(-dot(rd, n), .05), .5);   // seen along the facade a pane mirrors the flanks of the bars beside it (15 cm deep, 1.31 m of glass between them), not the sky
  if (fin > .005) { vec3 s = vec3(-a.x, 0., -a.y) / l; sky = mix(sky, uGlassFin.a * sky + uGlassFin.rgb * INV_PI * (.68 * skyIrradiance(s) + uSunE * max(dot(s, uSunDir), 0.) * step(0., dot(n, uSunDir))), fin / (1. - fin)); }   // .68: half of the sky a flank sees is hidden by the facade, whose glass gives 43 % of it back
  vec3 day = (skyIrradiance(n) + uSunE * (.7 * max(dot(n, uSunDir), 0.))) * t0; if (kind == 1) return r * sky + t * day * ${f(.047 / Math.PI)};
  float f = p.y * uHouseRise.z + uHouseRise.w, up = fract(f), h = fract(seed * 91.7 + floor(f) * .379), k = fract(h * 7.31), drop = k > .97 ? 1. : k > .77 ? (k - .74) * 1.5 : 0.;   // storeys; blinds as in glass_shade
  float some = .4 + 1.2 * fract(dot(floor(vec3(p.xz * .147, f)), vec3(.618, .382, .754))), lamp = (kind == 2 ? uLampB.y : uLampA.x) * some;   // one tenant has more light than the next
  vec3 room = inner.a > 0. ? inner.rgb * some + (clear ? vec3(0.) : day * .06) : day * .035 + lamp * mix(.009, .031, up * up) * vec3(1.27, .80, .49); room = mix(room, day * .16 + lamp * .011 * vec3(1.25, .79, .48), step(.77 * (1. - drop), up) * step(.001, drop));   // brighter towards the ceiling
  return r * sky + t * room;
}
#endif
`;
