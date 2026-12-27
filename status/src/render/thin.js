// Phones: smaller models out of merged ones (mat_geometry.js), before their arrays go to the graphics card.
import * as THREE from 'three';
import { give } from './card.js';

/** only the corners that a list uses: the others go, and their arrays. -> new number of every corner, -1 = gone. When less than 3 % would go nothing happens: the numbers are worthless then, the count of the corners has not changed */
export function compact(g, J) {
  const nv = g.attributes.position.count, no = new Int32Array(nv).fill(-1), from = new Int32Array(nv); let m = 0; for (let i = 0; i < J.length; i++) { const v = J[i]; if (no[v] < 0) { no[v] = m; from[m++] = v; } } if (m > nv * .97) return no;
  const done = new Map(), cut = (A, s) => { const B = new A.constructor(m * s); for (let i = 0; i < m; i++) for (let c = 0, a = from[i] * s, o = i * s; c < s; c++) B[o + c] = A[a + c]; give(A); return B; };
  for (const [k, a] of Object.entries(g.attributes)) { if (a.isInterleavedBufferAttribute) { if (!done.has(a.data)) done.set(a.data, new THREE.InterleavedBuffer(cut(a.data.array, a.data.stride), a.data.stride)); g.setAttribute(k, new THREE.InterleavedBufferAttribute(done.get(a.data), a.itemSize, a.offset, a.normalized)); } else g.setAttribute(k, new THREE.BufferAttribute(cut(a.array, a.itemSize), a.itemSize, a.normalized)); }
  return no;
}
/** a plant from far away: only this share of the cards that its crown is made of, larger ones, so that it stays as dense. low: grass, its blades become wider and not higher. In place */
export function fewer(g, share, low = false) {
  const P = g.attributes.position.array, I = g.index.array, nv = P.length / 3, up = Int32Array.from({ length: nv }, (_, i) => i), of = i => { while (up[i] !== i) i = up[i] = up[up[i]]; return i; }; for (let i = 0; i < I.length; i += 3) { const a = of(I[i]); up[of(I[i + 1])] = a; up[of(I[i + 2])] = a; }
  const card = new Map(); for (let i = 0; i < I.length; i++) { const v = I[i], r = of(v); let c = card.get(r); if (!c) card.set(r, c = { n: 0, x: 0, y: 0, z: 0, stays: (card.size * .618034 + .2) % 1 < share, seen: new Set() }); if (!c.seen.has(v)) { c.seen.add(v); c.n++; c.x += P[v * 3]; c.y += P[v * 3 + 1]; c.z += P[v * 3 + 2]; } }
  const J = new I.constructor(I.length), wide = low ? .85 / share : .92 / Math.sqrt(share); let n = 0; for (let i = 0; i < I.length; i += 3) if (card.get(of(I[i])).stays) { J[n++] = I[i]; J[n++] = I[i + 1]; J[n++] = I[i + 2]; } if (!n) return g;
  for (const c of card.values()) if (c.stays) { const x = c.x / c.n, y = c.y / c.n, z = c.z / c.n; for (const v of c.seen) { P[v * 3] = x + (P[v * 3] - x) * wide; if (!low) P[v * 3 + 1] = y + (P[v * 3 + 1] - y) * wide; P[v * 3 + 2] = z + (P[v * 3 + 2] - z) * wide; } }
  const K = J.slice(0, n), no = compact(g, K); if (g.attributes.position.count < nv) for (let i = 0; i < n; i++) K[i] = no[K[i]]; give(I); g.setIndex(new THREE.BufferAttribute(K, 1)); return g;
}
