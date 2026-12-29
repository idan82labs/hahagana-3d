// Phones: what models look like from afar. Every corner that is drawn costs memory on the graphics card until the picture is complete (28 numbers each), whether it covers a pixel or not. So from some distance on a phone draws
//   the house without everything that is smaller than a pixel there: chamfers, seams, screws, the thin sides of profiles (coarse.js, in steps, so that a piece that must not lose its shape in the last step keeps what the steps before it have left),
//   and the house and its surroundings without what nobody can see from there: undersides, sides that touch each other, whatever stands behind the wall of the yard as long as one is on the street. This was tested beforehand (data/site/seen.json; without that file everything counts as seen).
// All of it is made before the arrays go to the graphics card, because afterwards nobody can read them any more. Computers: building.js, coarsen().
import * as THREE from 'three';
import { coarse, sourceOf } from './coarse.js';
import { nodesOf, shareGeometry } from './parts.js';
import { give } from '../../render/card.js';
import { compact } from '../../render/thin.js';
import { direct, lightest, snug, tight } from '../../core/quality.js';

/** by the level that a phone starts with (core/guard.js, 1 to 3): from how many metres on (at a field of view of 50 degrees) the house is drawn like this, and the size of what vanishes in it */
export const HOUSE = lightest ? { away: 6, bit: .1 } : tight ? { away: 9, bit: .07 } : snug ? { away: 30, bit: .025 } : { away: 34, bit: .02 };
/** the same for the surroundings, and what vanishes in them for good: only after two visits that broke off, in what stands beyond the walls of the neighbours */ const SITE = tight ? 30 : snug ? 65 : 80; export const BEYOND = lightest ? .12 : tight ? .06 : 0, GROUND = lightest ? .06 : tight ? .04 : 0; /* and in the streets and the plaza */
const ZOOM = Math.tan(25 * Math.PI / 180), NEXT = tight ? 4 : 0; /* there the coarse house is used next to it as well */

// ---------- where things can be seen from
/** seen.json: { signs, where, models } */ let table = null; const letters = /([^\d|])(\d*)/g, bits = n => { const [a, b, c, h] = [n % 3, (n / 3 | 0) % 3, (n / 9 | 0) % 3, n / 27 | 0]; return [0, 2, 3][a] | [0, 8, 12][b] | [0, 32, 48][c] | [0, 128, 192][h] | (a + b + c ? 128 : 0); }; // per region of the street: 1, 4, 16 = seen from afar, 2, 8, 32 = seen; from the air: 64 = from afar, 128 = at all
/** a loaded scene -> the same, its corners marked. A triangle has what all its three corners have, so one that shares its corners with others shows too often rather than too seldom. What does not fit the table stays unmarked: always visible */
export async function mark(scene, path, assets) {
  if (!direct || !scene) return scene; table ??= await assets.jsonOpt('data/site/seen.json', null) || {};
  const S = table.models?.[/(\w+)\.glb$/.exec(path)?.[1]]?.split('|'); if (!S) return scene; let k = 0;
  for (const n of nodesOf(scene)) if (n.rt !== 'proxy') for (const p of n.prims) {
    const s = S[k++], g = p.geometry, I = g.index?.array; if (!s || !I) continue; const V = new Uint8Array(g.attributes.position.count), house = !/site_/.test(path); let t = 0;
    for (const [, c, m] of s.matchAll(letters)) { const no = table.signs.indexOf(c), v = house ? [0, 1, 3][no % 3] | (no > 2 ? 4 : 0) /* 1 = seen from above, 2 = from the street, 4 = from places next to it */ : bits(no); for (let e = Math.min(I.length, t + (m ? +m : 1) * 3); t < e; t++) V[I[t]] |= v; }
    if (t === I.length) g.setAttribute('_mat_seen' /* the cuts in parts.js copy what has this word in its name */, new THREE.BufferAttribute(V, 1));
  }
  return scene;
}
/** the triangles of a merged geometry for which ok(what its three corners have) holds, those with first(…) before the others -> [list of corners, how many of them come first] */
function pick(g, ok, first = null, from = 0) {
  const N = g.attributes.normal.array, I = g.index.array, n = I.length, W = new Uint8Array(n / 3); let a = 0, b = 0; for (let i = from, t = from / 3; i < n; i += 3, t++) { const w = N[I[i] * 4 + 3] & N[I[i + 1] * 4 + 3] & N[I[i + 2] * 4 + 3]; if (!ok(w)) continue; if (first && !first(w)) { W[t] = 2; b += 3; } else { W[t] = 1; a += 3; } }
  const J = new I.constructor(a + b); let p = 0, q = a; for (let i = 0, t = 0; i < n; i += 3, t++) if (W[t] === 1) { J[p++] = I[i]; J[p++] = I[i + 1]; J[p++] = I[i + 2]; } else if (W[t]) { J[q++] = I[i]; J[q++] = I[i + 1]; J[q++] = I[i + 2]; } return [J, a];
}
const list = (g, J) => { const q = shareGeometry(g); q.setIndex(new THREE.BufferAttribute(J, 1)); return q; };
const inside = ([x0, y0, x1, y1], x, y) => x > x0 && x < x1 && y > y0 && y < y1;
/** the part of the street where the eye is (three.js axes), as in the table; -1 = not on the street: in a yard, in the air, or there is no table */
export function region(x, y, z) { const w = table?.where; if (!w || y >= w.below || !inside(w.area, x, -z) || w.not?.some(b => inside(b, x, -z))) return -1; const i = w.parts.findIndex(b => inside(b, x, -z)); return i < 0 ? w.parts.length : i; }

export const spend = g => { for (const a of new Set(Object.values(g.attributes).map(a => (a.isInterleavedBufferAttribute ? a.data : a)))) give(a.array); give(g.index.array); };
/** generator -> a coarse geometry with arrays of its own. from: first index that counts; bright: material rows that shine */
export function* rough(g, bit, { from = 0, bright = null } = {}) {
  let src = sourceOf(g, from, bright), last = null; for (const t of bit > .05 ? [.012, bit * .4, bit] : bit > .015 ? [.012, bit] : [bit]) { const q = yield* coarse(src, t, 1.6, t * .28); if (last) spend(last); last = q; src = sourceOf(q, 0, bright); yield; } return last;
}
/** generator -> { all, seen, low }: coarse geometries with the same corners: everything (for shadows), what can be seen from 20 m on, what can be seen from the street. skip(x, y, z, nx, ny, nz, w): faces that nobody sees either (middle, normal and width of a triangle, axes of the building, z above the floor) */
export function* afar(g, bit, { from = 0, bright = null, skip = null } = {}) {
  let last = yield* rough(g, bit, { from, bright });
  if (skip) {
    const P = last.attributes.position.array, I = last.index.array, J = new I.constructor(I.length); let n = 0;
    for (let i = 0; i < I.length; i += 3) {
      const a = I[i] * 3, b = I[i + 1] * 3, c = I[i + 2] * 3, ux = P[b] - P[a], uy = P[b + 1] - P[a + 1], uz = P[b + 2] - P[a + 2], wx = P[c] - P[a], wy = P[c + 1] - P[a + 1], wz = P[c + 2] - P[a + 2], x = uy * wz - uz * wy, y = uz * wx - ux * wz, z = ux * wy - uy * wx, k = 1 / (Math.hypot(x, y, z) || 1), l = Math.max(Math.hypot(ux, uy, uz), Math.hypot(wx, wy, wz), Math.hypot(ux - wx, uy - wy, uz - wz));
      if (!skip((P[a] + P[b] + P[c]) / 3, -(P[a + 2] + P[b + 2] + P[c + 2]) / 3, (P[a + 1] + P[b + 1] + P[c + 1]) / 3, x * k, -z * k, y * k, 1 / (k * l || 1))) { J[n++] = I[i]; J[n++] = I[i + 1]; J[n++] = I[i + 2]; }
    }
    const all = shareGeometry(last); last = shareGeometry(last); last.setIndex(new THREE.BufferAttribute(J.slice(0, n), 1)); yield; return { all, seen: list(last, pick(last, w => w & (3 | NEXT))[0]), low: list(last, pick(last, w => w & (2 | NEXT))[0]) };
  }
  yield; return { all: last, seen: list(last, pick(last, w => w & (3 | NEXT))[0]), low: list(last, pick(last, w => w & (2 | NEXT))[0]) };
}

/** the list of what can be seen of a model of the ground floor from places next to the house, 2 m and more away. from: first index that counts */
export const nearby = (g, from = 0) => list(g, pick(g, w => w & 4, null, from)[0]);

// ---------- surroundings
const lent = new Set(), back = () => { for (const q of lent) q.m.geometry = q.g; lent.clear(); };
/** A mesh of the surroundings whose corners are marked: what nobody can ever see goes for good, and from 20 m on only what can be seen from this region of the street is drawn, from afar without what is too small there. Before slim(); -> the other lists, for slim() too, or null. camera: of the visitor */
export function lend(m, camera) {
  const g = m.geometry; if (!table?.where || !g.index || !g.attributes.normal) return null; let [A, na] = pick(g, w => w & 128, w => w & 85), L = [0, 1, 2].map(r => pick(g, w => w >> 2 * r & 2, w => w >> 2 * r & 1)); if (!A.length) return null; const J = A.length < g.index.array.length ? compact(g, A) : null;
  if (J && g.attributes.position.count < J.length) { const nv = g.attributes.position.count, small = a => { const B = nv > 65535 ? new Uint32Array(a.length) : new Uint16Array(a.length); for (let i = 0; i < a.length; i++) B[i] = J[a[i]]; return B; }; A = small(A); L = L.map(([l, n]) => [small(l), n]); } give(g.index.array); g.setIndex(new THREE.BufferAttribute(A, 1));
  const box = g.boundingBox, far = shareGeometry(g), lists = L.map(([l]) => list(g, l)), q = { m, g }; far.setDrawRange(0, na); let away = false;
  m.onBeforeRender = (_r, _s, _c, _g, material) => {
    if (material === m.userData.shadowMaterial) return; const e = camera.matrixWorld.elements, x = e[12], y = e[13], z = e[14], d = Math.hypot(Math.max(box.min.x - x, 0, x - box.max.x), Math.max(box.min.y - y, 0, y - box.max.y), Math.max(box.min.z - z, 0, z - box.max.z));
    away = d * Math.tan(camera.fov * Math.PI / 360) / (camera.zoom || 1) / ZOOM > SITE * (away ? .94 : 1); if (d < 20) return; const r = region(x, y, z); if (r < 0 && !away) return;
    if (r >= 0) lists[r].setDrawRange(0, away ? L[r][1] : Infinity); m.geometry = r < 0 ? far : lists[r]; if (!lent.size) queueMicrotask(back); lent.add(q);
  };
  m.userData.versions = () => [g, far, ...lists]; /* for the first draws ahead of time: render/quick.js */ return [far, ...lists];
}
