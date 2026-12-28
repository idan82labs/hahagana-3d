// Sunlight that the coated facades throw onto the street, the pavement and the neighbours: one bright patch per pane, pinched to a star where the unit is dished,
// shifted by its tilt, softened by the size of the sun, cut by the fins. `vec3 facadeGlints(vec3 wpos, vec3 n)` = extra illuminance (klx) on a surface outside; needs COMMON.
// The uniforms live in G (written by glass.js from data/plan/common.json); 0 lines = off.
import * as THREE from 'three';
import { G } from '../globals.js';
import { GLASS_OPTICS, GLASS_PANE, SUN_TAP, TYPES } from './glass_optics.glsl.js';
import { float as f, vec } from '../sky/gpu.js'; import { HOUSE } from './house.glsl.js';

G.uGlint ??= { value: Array.from({ length: 6 }, () => new THREE.Vector4()) };   // glass line in plan: a.xz, b.xz (world), outside on the right of a -> b
G.uGlintY ??= { value: Array.from({ length: 6 }, () => new THREE.Vector3()) };  // lowest floor, upper end (m), first mullion from a (m)
G.uGlintN ??= { value: 0 };
G.uPaneRim = G.uSkyRim ??= { value: new THREE.Vector3(1, 1, 1) }; G.uPaneGrad = G.uSkyGrad ??= { value: new THREE.Vector3() }; G.uPaneBand = G.uSkyBand ??= { value: new THREE.Vector3() }; // for PANE_SKY: the filter of sky.js under names that do not clash with FILTER_GLSL in the same program
G.uGlassFin ??= { value: new THREE.Vector4(.141, .146, .161, .091) };           // for GLASS_FAR, set by glass.js from the material of the flanks
const T = TYPES.facade, luma = c => .2126 * c[0] + .7152 * c[1] + .0722 * c[2], BAND = luma(TYPES.spandrel.r0) / luma(T.r0); // spandrel panes mirror less than windows

export const GLASS_CAUSTICS = /* glsl */`
#ifndef GLASS_CAUSTICS_GLSL
#define GLASS_CAUSTICS_GLSL
${GLASS_OPTICS}${GLASS_PANE}${SUN_TAP}${HOUSE}uniform vec4 uHousePane; // the two panes of a storey between their gaskets: middle and height of the window, the same of the one before the slab
uniform vec4 uGlint[6]; uniform vec3 uGlintY[6]; uniform int uGlintN;
/** light of one pane at q (from its centre, m) in the plane of the mirror image; s size, H = 2 x distance, sg = direction of the sun along the pane / towards it, b size of the sun there, fin = width shaded by the fins */
float paneBeam(vec2 q, vec2 s, float seed, float H, vec2 sg, vec2 b, float fin) {
  vec4 a; vec3 w; paneShape(seed, s, vec3(${f(T.tilt)}, ${f(T.bow)}, 0.), a, w); q += H * (a.xy + sg * dot(sg, a.xy)); vec2 h = .5 * s, k = vec2(H) * (1. + sg * sg) * a.z;
  bool tall = s.y > s.x; if (!tall) { q = q.yx; h = h.yx; k = k.yx; b = b.yx; }                                          // x = short side of the pane from here on
  float W = 2. * h.x, g = 3.2 * k.x / (W * h.x), e = 3.14159 / W * max(h.y - abs(q.y), 0.); g *= 1. - (1. + .5 * e) * exp(-e);  // the edge holds the sheet flat towards its short ends
  float x = q.x / h.x, u = x / max(1. + 1.4 * g, .3); u = clamp(x / max(1. + g * (3. - min(u * u, 1.)) * .5, .3), -1., 1.);
  float wide = max(abs(1. + g), g < -.667 ? sqrt(1. + .6667 / g) * -(g + .6667) : 0.);                                  // beyond the focus the light folds over
  float gain = mix(1. / max(1. + 1.5 * g * (1. - u * u), .1 + .9 * b.x / W), 1. / max(wide, 1e-3), 1. - smoothstep(-.85, -.45, g));
  vec2 c = vec2(h.x * wide, h.y + 1.571 / W * k.y * (1. - u * u)); if (tall) c.x *= max(1. - fin / h.x, 0.); else c.y -= fin; if (min(c.x, c.y) <= 0.) return 0.;
  vec2 v = min(clamp((c - abs(q)) / b + .5, 0., 1.), 2. * c / b); return gain * v.x * v.y;                               // softened by the size of the sun, no light lost
}
vec3 facadeGlints(vec3 p, vec3 n) {
  vec3 E = vec3(0.); if (uGlintN == 0 || uSunDir.y < .01 || uSunE.g < .05) return E;
  for (int i = 0; i < 6; i++) { if (i >= uGlintN) break;
    vec4 l = uGlint[i]; vec2 e = l.zw - l.xy; float L = length(e); e /= L; vec3 m = vec3(-e.y, 0., e.x); float cs = dot(m, uSunDir), h = dot(p.xz - l.xy, m.xz); if (cs < .04 || h < .1) continue;
    vec3 w = uSunDir - 2. * cs * m; float nl = dot(n, w), t = h / cs, y = p.y + w.y * t, x = dot(p.xz + w.xz * t - l.xy, e); vec3 r = uGlintY[i]; if (nl <= 0. || t > 240. || x < 0. || x > L || y < r.x || y > r.y) continue;
    vec2 sg = vec2(dot(uSunDir.xz, e), uSunDir.y) / cs, b = t * .0093 * sqrt(1. + sg * sg) + .01; float fin = .15 * abs(sg.x), I, plain = max(1. - (.03 + 2. * fin) / uHouseBay.x, 0.); if (plain <= 0.) continue;
    plain *= ${f(.78 + .22 * BAND)}; float far = smoothstep(.7, 1.6, b.x); I = plain;
    if (far < 1.) { // the pane met by the straight mirror ray and its nearest neighbours to the side and above or below
      vec2 u = vec2(uHouseBay.x, uHouseRise.y), g = vec2((x - r.z) / u.x, (y - r.x) / u.y), c = floor(g), d = (g - c) * u; bool sp = d.y > uHouseBay.z; vec2 A = sp ? uHousePane.zw : uHousePane.xy, B; float up = step(A.x, d.y) * 2. - 1.; B = sp ? uHousePane.xy : uHousePane.zw; if (sp ? up > 0. : up < 0.) B.x += up * u.y;
      float w2 = .5 * u.x, s = step(w2, d.x) * 2. - 1.; float id = c.x * 7. + c.y * 57. + float(i) * 311., k = sp ? .5 : 0., jd = id + (B.x > u.y ? 57. : B.x < 0. ? -57. : 0.) + .5 - k; vec2 beams = vec2(0.); // one call in a loop and not four: Direct3D's compiler needs its time for every place where a function stands
      for (int j = 0; j < 4; j++) { bool side = (j & 1) == 1, other = j > 1; vec2 P = other ? B : A; float beam = paneBeam(vec2(side ? d.x - w2 - s * u.x : d.x - w2, d.y - P.x), vec2(uHouseBay.y, P.y), hash11(other ? (side ? jd + s * 7. : jd) : side ? id + s * 7. + k : id + k), 2. * h, sg, b, fin); if (other) beams.y += beam; else beams.x += beam; }
      I = (sp ? ${f(BAND)} : 1.) * beams.x; I += (sp ? 1. : ${f(BAND)}) * beams.y;
      I = mix(I, plain, far); }
    vec3 R, tr; glassRT(cs, 0, ${vec(T.r0)}, ${vec(T.r0)}, ${vec(T.t0)}, R, tr); E += uSunE * R * (nl * I * smoothstep(0., .4, min(min(x, L - x), min(y - r.x, r.y - y))) * sunTap(vec3(l.x + e.x * x, y, l.y + e.y * x) + m * .5));
  }
  return E;
}
#endif
`;
