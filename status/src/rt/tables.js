// First row of uRtTex: what a hit needs from the material and light tables of the page, packed so that shading a hit costs one more texel pair.
//   cell m         material m: average colour, roughness, metal, translucency, flags (materials.js; 256 paint of the instance, 512 * kind of glass, bits 16-23 specular, 24-31 clear coat) | emission, lamp channel
//   504 .. 511     car colours, one per variant
//   512 + row      office or level: daylight and lamp light that every surface of the room gets (texels 10, 11 of uOffData), lamp dimmer, ceiling height
import * as THREE from 'three';
import { G } from '../render/globals.js';
import { PAINT_ROW, PAINTS, FLAT_PAINT, glassKind } from './flags.js';

const h = v => THREE.DataUtils.toHalfFloat(Math.min(6e4, Math.max(-6e4, v || 0))), two = (a, b) => (h(a) | h(b) << 16) >>> 0, f = new Float32Array(1), bits = new Uint32Array(f.buffer), OW = 128;
const put = (T, c, w) => T.set(w, c * 8), byte = v => Math.round(Math.min(1, Math.max(0, v || 0)) * 255);

export function writeMaterials(T, M) {
  const { texture, ids, defs } = M.table, D = texture.image.data, W = texture.image.width * 4;
  for (let m = 0; m < Math.min(ids.length, PAINT_ROW); m++) {
    const o = m * W, glass = M.isGlass(ids[m]), fl = (D[o + 17] | (glass ? 32 | glassKind(ids[m]) * 512 : 0) | (D[o + 18] === 7 ? 256 : 0) | byte(D[o + 16]) << 16 | byte(D[o + 5]) << 24) >>> 0;
    put(T, m, [two(D[o + 20], D[o + 21]), two(D[o + 22], D[o + 3]), two(D[o + 4], D[o + 19]), fl, two(D[o + 8], D[o + 9]), two(D[o + 10], D[o + 11]), 0, 0]);
  }
  PAINTS.forEach(([r, g, b], k) => put(T, PAINT_ROW + k, [two(r, g), two(b, .32), two(FLAT_PAINT.includes(k) ? 0 : .55, 0), 0xff800000, 0, two(0, -1), 0, 0]));
}
/** words 0, 1 of an instance: its paint */
export function paintWords(variant) { const k = variant & 7, [r, g, b] = PAINTS[k]; return [two(r, g), two(b, FLAT_PAINT.includes(k) ? 0 : .55)]; }

export function writeOffices(T, M) {
  const D = M.uniforms.uOffData.value.image.data, S = G.uOfficeTex.value.image.data, n = Math.min(512, D.length / OW), offices = G.uOfficeCount.value;
  for (let r = 0; r < n; r++) {
    const o = r * OW + 40; f[0] = D[o + 7]; const lamp = bits[0];
    put(T, 512 + r, [two(D[o], D[o + 1]), two(D[o + 2], r < offices ? S[r * 4 + 1] / 255 : 1), two(D[o + 4], D[o + 5]), two(D[o + 6], D[r * OW + 1]), lamp, 0, 0, 0]);
  }
}
/** the lamp maps of the material system may be replaced at any time: hand the current ones on */
export function shareLight(U, M) { const V = M.uniforms; for (const k of ['uOutTex', 'uOutXf', 'uOutCol', 'uCeil', 'uCeilXf', 'uCeilTexel', 'uCeilOn']) if (V[k]?.value) U[k].value = V[k].value; }
