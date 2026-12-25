// Phones: geometry goes straight to the graphics card. three.js uploads a mesh only when it is drawn for the first time, so while the page is loading the arrays of the whole model would wait in memory next to each other.
// Here a buffer is made once, exactly as large as its content, filled before anybody draws from it, and the arrays are given back at once. All attributes of a mesh share one buffer, one behind the other: a buffer that is
// written again while the graphics card still reads it exists twice for a while (Metal behind WebGL), and many small ones waste a part of a memory page each.
import * as THREE from 'three';
import { free } from '../core/unpack.js';

const TYPE = new Map([[Float32Array, 'FLOAT'], [Uint32Array, 'UNSIGNED_INT'], [Int32Array, 'INT'], [Uint16Array, 'UNSIGNED_SHORT'], [Int16Array, 'SHORT'], [Uint8Array, 'UNSIGNED_BYTE'], [Uint8ClampedArray, 'UNSIGNED_BYTE'], [Int8Array, 'BYTE']]);
/** source (attribute, interleaved block or list of corners) -> what stands for it on the card: several geometries can share it */ const moved = new WeakMap(), source = a => (a.isInterleavedBufferAttribute ? a.data : a);
/** the memory of an array goes back now and not at some later clean-up, unless it is a part of something larger */ export const give = a => { if (a && a.byteLength === a.buffer.byteLength) free(a.buffer); };
/** normals in 4 instead of 8 bytes: exact along the axes of the building, a quarter of a degree elsewhere */ const bytes8 = A => { const B = new Int8Array(A.length); for (let i = 0; i < A.length; i++) B[i] = Math.round(A[i] / 258.007874); return B; };

/** no single transfer is larger */ const MOST = 4e6;
/** a new buffer with the pieces [[array, byte offset] …]. Nobody has drawn from it yet, so every piece is just copied into its place */
export function fill(gl, target, bytes, pieces) {
  const vao = gl.getParameter(gl.VERTEX_ARRAY_BINDING); if (vao) gl.bindVertexArray(null); const b = gl.createBuffer(); gl.bindBuffer(target, b); // a list of corners belongs to the vertex array that is bound
  if (pieces.length === 1 && pieces[0][0].byteLength === bytes && bytes <= MOST) gl.bufferData(target, pieces[0][0], gl.STATIC_DRAW); else { gl.bufferData(target, bytes, gl.STATIC_DRAW); for (const [a, o] of pieces) for (let k = 0, n = MOST / a.BYTES_PER_ELEMENT; k < a.length; k += n) gl.bufferSubData(target, o + k * a.BYTES_PER_ELEMENT, a.length > n ? a.subarray(k, k + n) : a); }
  gl.bindBuffer(target, null); if (vao) gl.bindVertexArray(vao); return b;
}
/** a list of corners. keep: somebody still reads its array, spend() gives it back later */
export function indexToCard(gl, index, keep = false) {
  if (index.isGLBufferAttribute) return index; let q = moved.get(index); if (q) return q; let A = index.array; if (A instanceof Uint32Array) { let top = 0; for (let i = 0; i < A.length; i++) if (A[i] > top) top = A[i]; if (top < 65535) A = Uint16Array.from(A); } // 2 bytes each where that is enough
  q = new THREE.GLBufferAttribute(fill(gl, gl.ELEMENT_ARRAY_BUFFER, A.byteLength, [[A, 0]]), gl[TYPE.get(A.constructor)], 1, A.BYTES_PER_ELEMENT, A.length); moved.set(index, q); if (A !== index.array) give(A); if (!keep) { give(index.array); index.array = null; } return q;
}
/** moves a geometry over, in place. index: false = its list stays as it is (doors are cut out of it). keep: other geometries with the same arrays still read them, spend() gives them back later. Returns the bytes */
export function toCard(gl, g, { index = true, keep = false } = {}) {
  const fresh = new Map(); let bytes = 0; // source -> [array, byte offset]
  for (const [k, a] of Object.entries(g.attributes)) { const s = source(a); if (s.isGLBufferAttribute || moved.has(s) || fresh.has(s)) continue; const A = k === 'normal' && s.array instanceof Int16Array && s === a ? bytes8(s.array) : s.array; fresh.set(s, [A, bytes]); bytes += A.byteLength + 3 & ~3; }
  if (bytes) { const b = fill(gl, gl.ARRAY_BUFFER, bytes, [...fresh.values()]); for (const [s, [A, o]] of fresh) { const q = new THREE.GLBufferAttribute(b, gl[TYPE.get(A.constructor)], s.isInterleavedBuffer ? s.stride : s.itemSize /* = the distance from one vertex to the next */, A.BYTES_PER_ELEMENT, s.count); q.first = o / A.BYTES_PER_ELEMENT; moved.set(s, q); if (A !== s.array) give(A); if (!keep) { give(s.array); s.array = null; } } }
  for (const [k, a] of Object.entries(g.attributes)) { const s = source(a), q = moved.get(s); if (q) g.attributes[k] = { isInterleavedBufferAttribute: true, name: '', data: q, itemSize: a.itemSize, offset: q.first + (a.isInterleavedBufferAttribute ? a.offset : 0), normalized: a.normalized, count: q.count }; } // a plain object: the class of three.js wants to see an array
  if (g.index && index && !g.index.isGLBufferAttribute) { bytes += g.index.array?.byteLength || 0; g.index = indexToCard(gl, g.index, keep); } return bytes;
}
/** the arrays of a geometry that was kept */
export function spend(g, index = true) { for (const a of [...Object.values(g.attributes), index ? g.index : null]) { const s = a && source(a); if (s?.array) { give(s.array); s.array = null; } } }
/** three.js only removes what it has drawn: this removes everything. Whoever shares the buffers loses them too */
export function offCard(gl, g) { for (const a of [...Object.values(g.attributes), g.index]) { const s = a && source(a); if (s?.isGLBufferAttribute) gl.deleteBuffer(s.buffer); } }
