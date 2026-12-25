// Sharp panorama of the far view (terrain, city, trees, lights) for mirrors: 360 deg around the building centre, elevation -11 .. +13 deg.
// GLSL: vec4 farPano(vec3 dir)   unit world direction -> rgb = radiance in kilonits, haze included, PREMULTIPLIED with a; a = coverage (0 = sky or outside the band)
//       use:  c = c * (1. - f.a) + f.rgb
// far.js renders the texture (when sun, weather or lamps have changed) and swaps G.uFarPano.value; until then a transparent texel stands in.
import * as THREE from 'three';
import { G } from '../render/globals.js';

export const PANO = { t0: Math.tan(-11 * Math.PI / 180), t1: Math.tan(13 * Math.PI / 180) }; // v is linear in tan(elevation)
const blank = new THREE.DataTexture(new Uint8Array(4), 1, 1); blank.needsUpdate = true;
G.uFarPano ??= { value: blank };

export const FAR_PANO = /* glsl */`
#ifndef FAR_PANO_GLSL
#define FAR_PANO_GLSL
uniform highp sampler2D uFarPano;
vec4 farPano(vec3 d) {
  float v = (d.y / max(length(d.xz), 1e-5) - (${PANO.t0.toFixed(6)})) * ${(1 / (PANO.t1 - PANO.t0)).toFixed(6)};
  return v <= 0. || v >= 1. ? vec4(0.) : textureLod(uFarPano, vec2(atan(d.z, d.x) * .1591549431 + .5, v), 0.);
}
#endif
`;
