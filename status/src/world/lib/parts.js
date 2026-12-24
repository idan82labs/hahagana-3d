// From a loaded GLB to few draw calls: nodes `<chunk>/<part>` are gathered into bundles (one named node = one opaque + one glass mesh after materials.prepare),
// heights that a file gives as absolute are made relative to the floor, and the triangles are sorted at the height of the cutaway, so that one draw range shows
// the closed floor and another one the open floor.
import * as THREE from 'three';

const NAME = /^([^/]+)\/(.+)$/, _b = new THREE.Box3();
/** [{ name, chunk, part, rt, prims, box }] of a GLB scene; prims keep their world transform in `matrixWorld` */
export function nodesOf(scene) {
  scene.updateMatrixWorld(true); const map = new Map();
  scene.traverse(o => {
    if (!o.isMesh) return; let q = o, m = null; while (q && !(m = NAME.exec(q.userData?.name || ''))) q = q.parent;
    const name = m ? m[0] : o.name || 'node'; let n = map.get(name); if (!n) map.set(name, n = { name, chunk: m ? m[1] : '', part: m ? m[2] : name, rt: q?.userData?.rt, prims: [], box: new THREE.Box3() });
    n.prims.push(o); const g = o.geometry; if (!g.boundingBox) g.computeBoundingBox(); n.box.union(_b.copy(g.boundingBox).applyMatrix4(o.matrixWorld));
  });
  return [...map.values()];
}
/** true when the heights of a floor's nodes are absolute (ground, roof, façade parts) and not relative to its finished floor */
export const isAbsolute = (nodes, ffl) => ffl > 3 && Math.max(...nodes.map(n => n.box.max.y)) > ffl;

/** one root with one named node that holds all `prims`: input of materials.prepare */
export function bundle(name, prims, { shift = 0, rt } = {}) {
  const root = new THREE.Group(), node = new THREE.Group(); node.name = name; node.userData = rt ? { name, rt } : { name }; node.position.y = shift; root.add(node);
  for (const p of prims) { p.matrix.copy(p.matrixWorld); p.matrix.decompose(p.position, p.quaternion, p.scale); p.removeFromParent(); delete p.userData.name; node.add(p); }
  return root;
}
export const indexCount = p => (p.geometry.index ? p.geometry.index.count : p.geometry.attributes.position.count);

/**
 * Sorts the triangles of a merged geometry (render/mat_geometry.js, before its first upload): [caps][below h][above h], triangles across the plane are cut in two.
 * caps = number of indices at the start that stay there, top = first index of parts that belong to the upper side whatever their height.
 * Returns { caps, open } : closed floor = draw from `caps` to the end, open floor = the first `open` indices.
 */
export function cutGeometry(g, h, { caps = 0, top = Infinity } = {}) {
  const P = g.attributes.position.array, I = g.index.array, N = I.length, nv = P.length / 3, eps = 1.5e-3, side = new Uint8Array(N / 3), ups = h + eps, dns = h - eps; let low = 0, high = 0, cross = 0;
  for (let i = caps, t = caps / 3; i < N; i += 3, t++) {
    if (i >= top) { side[t] = 1; high++; continue; } const a = P[I[i] * 3 + 1], b = P[I[i + 1] * 3 + 1], c = P[I[i + 2] * 3 + 1];
    if (a <= ups && b <= ups && c <= ups) low++; else if (a >= dns && b >= dns && c >= dns) { side[t] = 1; high++; } else { side[t] = 2; cross++; }
  }
  const add = [], lowX = [], highX = []; // new vertices [a, b, t], extra triangles of both sides
  if (cross) {
    const corner = [0, 0, 0], edge = (a, b) => { if (P[a * 3 + 1] > P[b * 3 + 1]) [a, b] = [b, a]; add.push(a, b, (h - P[a * 3 + 1]) / (P[b * 3 + 1] - P[a * 3 + 1])); return nv + add.length / 3 - 1; };
    for (let i = caps, t = caps / 3; i < N; i += 3, t++) if (side[t] === 2) {
      corner[0] = I[i]; corner[1] = I[i + 1]; corner[2] = I[i + 2]; const lo = [], hi = [];
      for (let k = 0; k < 3; k++) { const a = corner[k], b = corner[(k + 1) % 3], da = P[a * 3 + 1] - h, db = P[b * 3 + 1] - h, sa = da > eps ? 1 : da < -eps ? -1 : 0, sb = db > eps ? 1 : db < -eps ? -1 : 0; if (sa <= 0) lo.push(a); if (sa >= 0) hi.push(a); if (sa * sb < 0) { const m = edge(a, b); lo.push(m); hi.push(m); } }
      for (let k = 2; k < lo.length; k++) lowX.push(lo[0], lo[k - 1], lo[k]); for (let k = 2; k < hi.length; k++) highX.push(hi[0], hi[k - 1], hi[k]);
    }
    extend(g, add);
  }
  const open = caps + low * 3 + lowX.length, total = open + high * 3 + highX.length, J = nv + add.length / 3 > 65535 ? new Uint32Array(total) : new Uint16Array(total); let l = caps, u = open; J.set(I.subarray(0, caps));
  for (let i = caps, t = caps / 3; i < N; i += 3, t++) if (side[t] === 0) { J[l++] = I[i]; J[l++] = I[i + 1]; J[l++] = I[i + 2]; } else if (side[t] === 1) { J[u++] = I[i]; J[u++] = I[i + 1]; J[u++] = I[i + 2]; }
  J.set(lowX, l); J.set(highX, u); g.setIndex(new THREE.BufferAttribute(J, 1)); return { caps, open };
}
/** appends interpolated vertices add = [a, b, t …] to every attribute; ids (material, office) are taken from a */
function extend(g, add) {
  const m = add.length / 3, done = new Set();
  const grow = (A, s, mix) => { const n = A.length / s, B = new A.constructor(A.length + m * s); B.set(A); const f = A.BYTES_PER_ELEMENT === 4 && A instanceof Float32Array; for (let i = 0; i < m; i++) { const a = add[i * 3] * s, b = add[i * 3 + 1] * s, t = add[i * 3 + 2], o = (n + i) * s; for (let c = 0; c < s; c++) { const v = mix ? A[a + c] + (A[b + c] - A[a + c]) * t : A[a + c]; B[o + c] = f ? v : Math.round(v); } } return B; };
  for (const [name, a] of Object.entries({ ...g.attributes })) {
    if (a.isInterleavedBufferAttribute) { const d = a.data; if (!done.has(d)) { done.add(d); d.array = grow(d.array, d.stride, false); d.count = d.array.length / d.stride; } a.data = d; continue; }
    const q = new THREE.BufferAttribute(grow(a.array, a.itemSize, name !== 'aPane'), a.itemSize, a.normalized); if (a.onUploadCallback) q.onUploadCallback = a.onUploadCallback; g.setAttribute(name, q);
  }
}
/** undersides of the slabs only show in the exploded view: they get the light of the open air instead of that of the room below them (which has its own ceiling) */
export function openUndersides(g) { const P = g.attributes.position.array, N = g.attributes.normal.array, ids = g.attributes.aOffice.data.array; let n = 0; for (let i = 0, c = P.length / 3; i < c; i++) if (N[i * 4 + 1] < -16000 && P[i * 3 + 1] < -.05 && ids[i * 2 + 1] & 32768) { ids[i * 2 + 1] &= 32767; n++; } return n; }
/** same buffers, own draw range */
export function shareGeometry(g) { const q = new THREE.BufferGeometry(); Object.assign(q.attributes, g.attributes); q.index = g.index; q.boundingBox = g.boundingBox; q.boundingSphere = g.boundingSphere; q.userData = g.userData; return q; }

/** windows of a façade that several floors share get the number of the office behind them: find(x, y) -> index or 0. Only the id buffer is copied, everything else stays shared */
export function tagOffices(g, find) {
  const P = g.attributes.position.array, N = g.attributes.normal.array, I = g.index.array, ids = g.attributes.aOffice.data.array.slice(), k = .6 / 32767; let n = 0;
  for (let i = 0; i < I.length; i += 3) { const a = I[i], b = I[i + 1], c = I[i + 2], x = (P[a * 3] + P[b * 3] + P[c * 3]) / 3 - N[a * 4] * k, z = (P[a * 3 + 2] + P[b * 3 + 2] + P[c * 3 + 2]) / 3 - N[a * 4 + 2] * k, o = find(x, -z); if (!o) continue; n++; for (const v of [a, b, c]) ids[v * 2 + 1] = (ids[v * 2 + 1] & 32768) | o; }
  if (n) { const buf = new THREE.InterleavedBuffer(ids, 2); g.setAttribute('aMat', new THREE.InterleavedBufferAttribute(buf, 1, 0)); g.setAttribute('aOffice', new THREE.InterleavedBufferAttribute(buf, 1, 1)); } return n;
}

/** flat polygons at the height y, seen from above: the section through a wall. rings: [{ outer: [[x, y] …], holes: [[…] …] }] in plan coordinates */
export function capMesh(rings, y, material) {
  const pos = [], nor = [], uv = [], idx = []; for (const r of rings) {
    const V = p => p.map(q => new THREE.Vector2(q[0], q[1])), o = V(r.outer), H = (r.holes || []).map(V); if (THREE.ShapeUtils.isClockWise(o)) o.reverse(); for (const q of H) if (!THREE.ShapeUtils.isClockWise(q)) q.reverse();
    const at = pos.length / 3, all = [o, ...H].flat(); for (const v of all) { pos.push(v.x, y, -v.y); nor.push(0, 1, 0); uv.push(v.x, v.y); } for (const [a, b, c] of THREE.ShapeUtils.triangulateShape(o, H)) idx.push(at + a, at + b, at + c);
  }
  const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3)); g.setAttribute('normal', new THREE.Float32BufferAttribute(nor, 3)); g.setAttribute('uv', new THREE.Float32BufferAttribute(uv, 2)); g.setIndex(idx);
  const m = new THREE.Mesh(g, new THREE.MeshBasicMaterial({ name: material })); m.updateMatrixWorld(true); return m;
}
