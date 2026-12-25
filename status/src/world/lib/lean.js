// Phones (ctx.quality.lean, core/quality.js): the system closes a page at roughly one gigabyte, everything counted. So nothing stays that nobody needs any more.
import * as THREE from 'three';
import { free } from '../../core/unpack.js';

const gone = function () { const a = this.array; this.array = null; if (a && a.byteLength === a.buffer.byteLength) free(a.buffer); /* now, not at some later clean-up */ }, nap = ms => new Promise(r => setTimeout(r, ms));
/** after the upload the arrays are on the graphics card and nowhere else. index = true: that one stays (doors are cut out of it). Normals of 4 instead of 8 bytes: exact along the axes of the building, a quarter of a degree elsewhere */
export function slim(g, { index = false } = {}) {
  const N = g.attributes.normal; if (N?.array instanceof Int16Array && !N.isInterleavedBufferAttribute) { const A = N.array, B = new Int8Array(A.length); for (let i = 0; i < A.length; i++) B[i] = Math.round(A[i] / 258.007874); g.setAttribute('normal', new THREE.BufferAttribute(B, N.itemSize, true)); }
  for (const a of Object.values(g.attributes)) (a.isInterleavedBufferAttribute ? a.data : a).onUpload(gone); if (!index) g.index?.onUpload(gone); return g;
}
/** takes everything below `o` out of the picture and its buffers off the graphics card. Materials stay: other storeys use them. Whoever still knows a mesh holds an empty one */
const EMPTY = new THREE.BufferGeometry(); export function discard(o) { o.traverse(m => { if (m.isMesh) { m.geometry.dispose(); m.geometry = EMPTY; m.visible = false; } }); o.removeFromParent(); }
/** a file that will be read again on another visit. Whoever takes a scene uses it up (its meshes move to materials.prepare), while the cache of core/assets.js would hand out the same one until it forgets it: at once with assets.forget, else after some seconds, then this waits. load(path) -> scene or null */
const taken = new WeakSet(); export async function fresh(load, path, assets) { for (let i = 0; i < 40; i++) { const s = await load(path); if (!s || !taken.has(s)) { if (s) { taken.add(s); assets?.forget?.(path); } return s; } await nap(400); } return null; }
/** not needed after all: the next one may have it */
export const giveBack = s => { taken.delete(s); };
