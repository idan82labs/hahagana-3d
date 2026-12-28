// First row of both halves of uRtTex: what a hit needs from the material and light tables of the page, packed so that shading a hit costs one more texel pair.
//   cell m         material m: average colour, roughness, metal, translucency, flags (the first 8 of materials.js; 256 paint of the instance, 512 * kind of glass, bits 16-23 specular, 24-31 clear coat)
//                  | emission, lamp channel, light that the relief leaves over, exponent of the beam (0 = none), colour texture (tiles per metre, layer + 1;
//                  0 = average colour, also while the full files of a set are on their way: its layer number has a fraction then, the fine levels are still empty)
//   from PAINT_ROW on: car colours, one per variant; below it, eight rows for each: the colours of clothes (closets())
// second half:
//   cell row       office or level: daylight and lamp light that every surface of the room gets (texels 10, 11 of uOffData), lamp dimmer, ceiling height | its windows: first cell, number; layout variant; colour of its lamps (10 bits each, 1023 = 2)
//   behind them    windows, two per cell: plan position of both ends (uRtFix), sill and head, share of glass
import * as THREE from 'three';
import { G } from '../render/globals.js';
import { PAINT_ROW, PAINTS, FLAT_PAINT, LEAF, glassKind, isPane } from './flags.js';

const h = v => THREE.DataUtils.toHalfFloat(Math.min(6e4, Math.max(-6e4, v || 0))), two = (a, b) => (h(a) | h(b) << 16) >>> 0, f = new Float32Array(1), bits = new Uint32Array(f.buffer), OW = 128, ROW = 1024;
const put = (T, c, w) => T.set(w, c * 8), byte = v => Math.round(Math.min(1, Math.max(0, v || 0)) * 255);

/** Clothes: every colour of a material with `variants` has a row of its own. Returns the first of the eight per material row, 0 = none (or no room left) */
export function closets({ ids, defs }) { let at = PAINT_ROW; return Uint16Array.from(ids, id => (defs[id]?.variants && at - 8 >= ids.length ? at -= 8 : 0)); }
/** micro: mean occlusion of the relief per texture layer (relief.js) */
export function writeMaterials(T, M, micro) {
  const { texture, ids, defs } = M.table, D = texture.image.data, W = texture.image.width * 4;
  for (let m = 0; m < Math.min(ids.length, PAINT_ROW); m++) {
    const o = m * W, k = D[o + 17] & 8 || defs[ids[m]]?.atlas ? LEAF : 1, glass = isPane(ids[m], defs[ids[m]]), skin = D[o + 18] === -2, fl = (D[o + 17] & (skin ? 247 : 255) | (D[o + 17] & 8 && !skin ? 4096 : 0) /* a plant */ | (glass ? 32 | glassKind(ids[m]) * 512 : 0) | (D[o + 18] === 7 ? 256 : 0) | byte(D[o + 16]) << 16 | byte(D[o + 5]) << 24) >>> 0;
    put(T, m, [two(D[o + 20] * k, D[o + 21] * k), two(D[o + 22] * k, D[o + 3]), two(D[o + 4], D[o + 19]), fl, two(D[o + 8], D[o + 9]), two(D[o + 10], D[o + 11]), two(.1 + .9 * (micro.get(D[o + 12]) ?? 1), D[o + 11] >= 0 && D[o + 12] < -.5 ? D[o + 26] : 0), (h(D[o + 13]) | (D[o + 12] % 1 ? 0 : D[o + 12] + 1) << 16) >>> 0]);
  }
  closets(M.table).forEach((at, m) => { if (!at) return; const o = m * W, C = (D[o + 18] - 8) * W, q = T.slice(m * 8, m * 8 + 8); for (let k = 0; k < 8; k++) { const [r, g, b] = [0, 1, 2].map(c => D[o + 20 + c] * D[C + k * 4 + c] / Math.max(D[C + c], 1e-4)); q[0] = two(r, g); q[1] = two(b, D[o + 3]); put(T, at + k, q); } }); // the mean colour of the cloth is that of its first colour
  PAINTS.forEach(([r, g, b], k) => put(T, PAINT_ROW + k, [two(r, g), two(b, .32), two(FLAT_PAINT.includes(k) ? 0 : .55, 0), 0xff800000, 0, two(0, -1), two(1, 0), 0]));
}
/** the table has room for PAINT_ROW materials: every later one borrows the row that looks most like it (colour, emission, roughness, metal; same flags) */
export function aliases(M, flags) {
  const { ids, texture } = M.table, D = texture.image.data, W = texture.image.width * 4, K = [[20, 3], [21, 3], [22, 3], [8, 4], [9, 4], [10, 4], [11, 9], [3, 1], [4, 2]], out = new Uint16Array(Math.max(0, ids.length - PAINT_ROW));
  for (let i = 0; i < out.length; i++) { let best = Infinity; const a = i + PAINT_ROW; for (let b = 0; b < PAINT_ROW; b++) { if (flags[a] !== flags[b]) continue; let d = 0; for (const [k, w] of K) d += w * Math.abs(Math.sqrt(Math.abs(D[a * W + k])) - Math.sqrt(Math.abs(D[b * W + k]))); if (d < best) { best = d; out[i] = b; } } } return out;
}
/** words 0, 1 of an instance: its paint */
export function paintWords(variant) { const k = variant & 7, [r, g, b] = PAINTS[k]; return [two(r, g), two(b, FLAT_PAINT.includes(k) ? 0 : .55)]; }

/** colour of the lamps of office r against their material (texel 12 of uOffData; mat_light.js) */
export const tintsOf = M => { const D = M.uniforms.uOffData.value.image.data; return r => (r < G.uOfficeCount.value && D[r * OW + 49] > 0 ? D.subarray(r * OW + 48, r * OW + 51) : [1, 1, 1]); };
/** parts of a metre in which their positions are kept: 16 bits hold what lies between -8 m and 120 m; a longer building gets coarser ones */ export const WINDOWS = ([, , x, y]) => (Math.max(x, y) > 118 ? 256 : 512);
/** place: uRtFix */ export function writeOffices(T, M, place) {
  const per = 1 / place.x, off = place.y, D = M.uniforms.uOffData.value.image.data, S = G.uOfficeTex.value.image.data, n = Math.min(ROW, D.length / OW), offices = G.uOfficeCount.value, fix = (v, k, off = 0) => Math.min(65535, Math.max(0, Math.round((v + off) * k))), tint = tintsOf(M), ten = v => Math.min(1023, Math.round(v * 511.5)); let at = n;
  for (let r = 0; r < n; r++) {
    const q = r * OW, o = q + 40, w = Math.min(4, D[q]), cells = w + 1 >> 1, fit = at + cells <= ROW; f[0] = D[o + 7]; const lamp = bits[0], [cr, cg, cb] = tint(r);
    put(T, ROW + r, [two(D[o], D[o + 1]), two(D[o + 2], r < offices ? S[r * 4 + 1] / 255 : 1), two(D[o + 4], D[o + 5]), two(D[o + 6], D[q + 1]), lamp, fit ? at << 8 | w : 0, r < offices && S[r * 4 + 3] ? 1 : 0, ten(cr) | ten(cg) << 10 | ten(cb) << 20]); if (!fit) continue;
    for (let i = 0; i < w; i++) { const a = q + 4 + i * 4, b = q + 20 + i * 4; T.set([fix(D[a], per, off) | fix(D[a + 1], per, off) << 16, fix(D[a + 2], per, off) | fix(D[a + 3], per, off) << 16, fix(D[b], 4096) | fix(D[b + 1], 4096) << 16, h(D[b + 2] * D[q + 3])], (ROW + at) * 8 + i * 4); } at += cells;
  }
}
let noMap = null; /** the lamp maps of the material system may be replaced at any time: hand the current ones on. place(level) -> uRtLevel.z; baked: lightmaps (holder in mat_bake.js) of floor `level` */
export function shareLight(U, M, place, baked, level) {
  const V = M.uniforms, t = V.uGlassT.value; for (const k of ['uOutTex', 'uOutXf', 'uOutCol', 'uCeil', 'uCeilXf', 'uCeilTexel']) if (V[k]?.value) U[k].value = V[k].value;
  U.uRtGlassT.value.set(t.x, t.y, t.z); U.uRtLevel.value.forEach((l, i) => l.set(V.uLevelY.value[i], V.uLevelOpen.value[i], place(i), V.uCeilOn.value[i]));
  const on = baked?.lm.x > .5 && baked.tex.value; U.uRtLmPar.value.set(on ? 1 : 0, on ? baked.lm.y : 0, level, on && !baked.lm.z ? -1 : 0); /* w -1: both layouts of the offices share one map (phones) */ noMap ??= U.uRtLm.value; U.uRtLm.value = on ? baked.tex.value : noMap; if (on) { baked.scale.value.forEach((s, i) => U.uRtLmScale.value[i].copy(s)); baked.tint?.value.forEach((t, i) => U.uRtLmTint.value[i].copy(t)); } // never the deleted map of a floor that was left
}
