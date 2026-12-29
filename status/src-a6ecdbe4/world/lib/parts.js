// From a loaded GLB to few draw calls: nodes `<chunk>/<part>` are gathered into bundles (one named node = one opaque + one glass mesh after materials.prepare),
// heights that a file gives as absolute are made relative to the floor, and the triangles are sorted at the height of the cutaway, so that one draw range shows
// the closed floor and another one the open floor.
import * as THREE from 'three';
import { named, floats } from '../../render/mat_geometry.js';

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

/** one root with one named node that holds all `prims`: input of materials.prepare */
export function bundle(name, prims, { shift = 0, rt } = {}) {
  const root = new THREE.Group(), node = new THREE.Group(); node.name = name; node.userData = rt ? { name, rt } : { name }; node.position.y = shift; root.add(node);
  for (const p of prims) { p.matrix.copy(p.matrixWorld); p.matrix.decompose(p.position, p.quaternion, p.scale); p.removeFromParent(); delete p.userData.name; node.add(p); }
  return root;
}
/**
 * Neighbours become one bundle: one draw call that is culled as a whole. What has its middle in the same square of `size` metres goes together (the squares start at B -110, -115
 * like the tiles '<part>@ix_iy' of site_ground), up to 40 k triangles in one step; nodes with an rt flag and long ones stay alone.
 */
export function byCell(nodes, size) {
  const cells = new Map(), alone = [];
  for (const n of nodes) {
    const { min: a, max: b } = n.box; if (n.rt || Math.max(b.x - a.x, b.z - a.z) > size * 1.5) { alone.push(n); continue; }
    const part = `${/@\d+_\d+$/.test(n.part) ? 'ground' : 'cell'}@${Math.floor(((a.x + b.x) / 2 + 110) / size)}_${Math.floor((115 - (a.z + b.z) / 2) / size)}`, key = `${n.chunk}/${part}`, count = n.prims.reduce((s, p) => s + indexCount(p), 0); let q = cells.get(key);
    if (q && q.count + count > 12e4) { alone.push(q); q = null; } if (q) { q.prims.push(...n.prims); q.box.union(n.box); q.count += count; } else cells.set(key, { ...n, name: key, part, prims: [...n.prims], box: n.box.clone(), count });
  }
  return [...cells.values(), ...alone];
}
/** drawn once instead of twice where nobody needs the depth prepass (low tier). Meshes with holes (two-sided materials, leaves) need it: their alpha test is there */
export const drawOnce = m => { const v = m.material?.userData?.variant; if (!v?.twoSided && v?.atlas === undefined && m.userData.depthMaterial !== null) m.userData.prepass = false; };
export const indexCount = p => (p.geometry.index ? p.geometry.index.count : p.geometry.attributes.position.count);

/**
 * The light volume of the interiors is read per vertex: edges longer than `max` metres are cut in the middle, again and again, where inside(x, y) says that the middle lies in a room. The edge decides and not the triangle,
 * so neighbours stay closed. Triangles with a baked light map (uv1) stay whole. An edge that runs past a corner of the room has its middle outside and pieces inside: the cuts beside it would never end, so they do after 20. In place, for a geometry of a loaded GLB in metres, before its triangles are counted: materials.prepare must then get `refined: true`
 */
export function cutLong(g, max, inside) {
  const A = g.attributes.position, uv1 = g.attributes.uv1, n0 = A.count, m2 = max * max, X = [], from = [], mid = new Map(), cuts = [], keep = [], todo = [], I = g.index ? g.index.array : Uint32Array.from({ length: n0 }, (_, i) => i), baked = v => uv1 && uv1.getX(v) < .9999;
  const at = (v, c) => (v < n0 ? A.getComponent(v, c) : X[(v - n0) * 3 + c]), cut = v => (v < n0 ? 0 : cuts[v - n0]), long = (a, b) => { let l = 0; if (cut(a) > 19 || cut(b) > 19) return 0; for (let c = 0; c < 3; c++) l += (at(a, c) - at(b, c)) ** 2; return l > m2 && inside((at(a, 0) + at(b, 0)) / 2, -(at(a, 2) + at(b, 2)) / 2) ? l : 0; };
  for (let i = 0; i < I.length; i += 3) (baked(I[i]) || baked(I[i + 1]) || baked(I[i + 2]) || !(long(I[i], I[i + 1]) || long(I[i + 1], I[i + 2]) || long(I[i + 2], I[i])) ? keep : todo).push(I[i], I[i + 1], I[i + 2]); if (!todo.length) return 0;
  while (todo.length) {
    const c = todo.pop(), b = todo.pop(), a = todo.pop(), ab = long(a, b), bc = long(b, c), ca = long(c, a), l = Math.max(ab, bc, ca); if (!l) { keep.push(a, b, c); continue; }
    const [p, q, r] = l === ab ? [a, b, c] : l === bc ? [b, c, a] : [c, a, b], key = Math.min(p, q) * 67108864 + Math.max(p, q); let m = mid.get(key); if (m === undefined) { m = n0 + from.length / 2; const x = [0, 1, 2].map(k => Math.fround((at(p, k) + at(q, k)) / 2)); from.push(p, q); X.push(...x); cuts.push(1 + Math.max(cut(p), cut(q))); mid.set(key, m); } todo.push(p, m, r, m, q, r);
  }
  const n = n0 + from.length / 2; for (const [k, a] of Object.entries(g.attributes)) {
    const s = a.itemSize, src = a.isInterleavedBufferAttribute ? a.data : null, step = src ? src.stride : s, first = src ? a.offset : 0, D = src ? src.array : a.array, B = new D.constructor(n * s), id = /office|mat/i.test(k), whole = !(B instanceof Float32Array); for (let i = 0; i < n0; i++) for (let c = 0; c < s; c++) B[i * s + c] = D[i * step + first + c];
    for (let i = n0, o = 0; i < n; i++, o += 2) for (let c = 0; c < s; c++) { const v = id ? B[from[o] * s + c] : (B[from[o] * s + c] + B[from[o + 1] * s + c]) / 2; B[i * s + c] = whole ? Math.round(v) : v; } g.setAttribute(k, new THREE.BufferAttribute(B, s, a.normalized));
  }
  g.setIndex(new THREE.BufferAttribute(n > 65535 ? new Uint32Array(keep) : new Uint16Array(keep), 1)); return from.length / 2;
}

/** what the undersides of a slab take over from the stairs in the wells [x0, x1, y0, y1], for nobody has baked them: [u, v, i] = a place in the light map of this storey, on the underside of the flight that begins there, a fifth of its way up, and the number of its geometry (its finish); null where no flight begins. geometries: those with the flights */
export function placesBelow(geometries, wells) {
  return wells.map(w => {
    for (const [i, g] of geometries.entries()) {
      const P = g.attributes.position, U = g.attributes.uv1, n = g.index ? g.index.count : P.count, low = [0, 0, 0], high = [0, 0, 0]; if (!U) continue;
      for (let t = 0; t < n; t += 3) {
        const v = [0, 1, 2].map(k => (g.index ? g.index.getX(t + k) : t + k)), q = v.map(a => [P.getX(a), P.getY(a), -P.getZ(a)]); if (Math.min(q[0][1], q[1][1], q[2][1]) > -.1 || U.getX(v[0]) > .9999 || !q.every(c => c[0] > w[0] - .03 && c[0] < w[1] + .03 && c[2] > w[2] - .03 && c[2] < w[3] + .03)) continue;
        const [a, b, c] = q, e = [0, 1, 2].map(k => b[k] - a[k]), f = [0, 1, 2].map(k => c[k] - a[k]), up = e[0] * f[2] - e[2] * f[0], all = Math.hypot(e[1] * f[2] - e[2] * f[1], e[1] * f[0] - e[0] * f[1], up); if (up > -.5 * all || up < -.97 * all) continue; // looks down, but not straight
        v.forEach((a, k) => { const s = q[k][1] < .5 ? low : high; s[0] += U.getX(a); s[1] += U.getY(a); s[2]++; });
      }
      if (low[2] && high[2]) return [...[0, 1].map(k => .8 * low[k] / low[2] + .2 * high[k] / high[2]), i];
    }
    return null;
  });
}
/**
 * The underside of a slab is a handful of triangles as long as the building, a stairwell shows a few square metres of it. The triangles that lie flat and look down are cut along the edges of the wells,
 * `pad` metres inside the walls around them. The parts within a well get corners of their own: they keep the light of the stairs while the rest of the underside gets that of the open air (openUndersides).
 * In place, for a geometry of a loaded GLB in metres like cutLong and also before its triangles are counted. Returns the parts where `places` (placesBelow) knows a flight as geometries of their own, [[number of the well, geometry]]: they belong to the stairs and get their finish
 */
export function cutWells(g, wells, places = [], pad = .02) {
  const A = g.attributes.position, n0 = A.count, I = g.index ? g.index.array : Uint32Array.from({ length: n0 }, (_, i) => i), X = [], add = [], keep = [], own = wells.map(() => []), eps = 1e-4, at = (v, c) => (v < n0 ? A.getComponent(v, c) : X[(v - n0) * 3 + c]);
  const corner = (a, b, t, c, h) => { for (let k = 0; k < 3; k++) X.push(k === c ? Math.fround(h) : Math.fround(at(a, k) + (at(b, k) - at(a, k)) * t)); add.push(a, b, t); return n0 + add.length / 3 - 1; };
  /* splits a polygon at coordinate c = h into [smaller, larger]; both sides get their own corners on the line. The ends of an edge are taken in a fixed order, so that two triangles meet in the same point */
  const split = (poly, c, h) => {
    const out = [[], []], D = poly.map(v => at(v, c) - h); if (D.every(d => d < eps)) return [poly, null]; if (D.every(d => d > -eps)) return [null, poly];
    poly.forEach((v, i) => {
      const w = poly[(i + 1) % poly.length], d = D[i], e = D[(i + 1) % poly.length]; if (d < eps) out[0].push(v); if (d > -eps) out[1].push(d < eps ? corner(v, v, 0) : v); if (!(d < -eps && e > eps || d > eps && e < -eps)) return;
      const [a, b] = at(v, 0) < at(w, 0) || at(v, 0) === at(w, 0) && at(v, 2) < at(w, 2) ? [v, w] : [w, v], t = (h - at(a, c)) / (at(b, c) - at(a, c)); out[0].push(corner(a, b, t, c, h)); out[1].push(corner(a, b, t, c, h));
    }); return out;
  };
  for (let i = 0; i < I.length; i += 3) {
    const [a, b, c] = [I[i], I[i + 1], I[i + 2]], ax = at(a, 0), az = at(a, 2), y = at(a, 1); let parts = [[a, b, c]]; const fan = (to, p) => { for (let k = 2; k < p.length; k++) to.push(p[0], p[k - 1], p[k]); };
    if (Math.abs(at(b, 1) - y) < .002 && Math.abs(at(c, 1) - y) < .002 && (at(b, 2) - az) * (at(c, 0) - ax) < (at(b, 0) - ax) * (at(c, 2) - az)) wells.forEach((w, k) => { parts = parts.flatMap(p => {
      const rest = [], mark = add.length; let q = p; for (const [c, h, larger] of [[0, w[0] - pad, 1], [0, w[1] + pad, 0], [2, -w[3] - pad, 1], [2, pad - w[2], 0]]) { const s = split(q, c, h); if (s[1 - larger]) rest.push(s[1 - larger]); if (!(q = s[larger])) { add.length = X.length = mark; return [p]; } } // it lies beside the well and stays whole
      if (!places[k]) return [...rest, q]; fan(own[k], q); return rest;
    }); });
    for (const p of parts) fan(keep, p);
  }
  if (!add.length && own.every(q => !q.length)) return []; const n = n0 + add.length / 3;
  for (const [k, a] of Object.entries(g.attributes)) {
    const s = a.itemSize, src = a.isInterleavedBufferAttribute ? a.data : null, step = src ? src.stride : s, first = src ? a.offset : 0, D = src ? src.array : a.array, B = new D.constructor(n * s), id = /office|mat/i.test(k), whole = !(B instanceof Float32Array); for (let i = 0; i < n0; i++) for (let c = 0; c < s; c++) B[i * s + c] = D[i * step + first + c];
    for (let i = n0, o = 0; i < n; i++, o += 3) for (let c = 0; c < s; c++) { const u = B[add[o] * s + c], v = id ? u : u + (B[add[o + 1] * s + c] - u) * add[o + 2]; B[i * s + c] = whole ? Math.round(v) : v; }
    g.setAttribute(k, new THREE.BufferAttribute(B, s, a.normalized));
  }
  g.attributes.position.array.set(X, n0 * 3); g.setIndex(new THREE.BufferAttribute(n > 65535 ? new Uint32Array(keep) : new Uint16Array(keep), 1));
  return own.flatMap((list, k) => {
    if (!list.length) return []; const q = new THREE.BufferGeometry(), at = [...new Set(list)], no = new Map(at.map((v, i) => [v, i])); q.setIndex(list.map(v => no.get(v)));
    for (const [name, { array: B, itemSize: s, normalized }] of Object.entries(g.attributes)) q.setAttribute(name, new THREE.BufferAttribute(new B.constructor(at.flatMap(v => [...B.subarray(v * s, v * s + s)])), s, normalized));
    q.setAttribute('uv1', new THREE.BufferAttribute(new Float32Array(at.flatMap(() => places[k].slice(0, 2))), 2)); return [[k, q]];
  });
}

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
/** appends interpolated vertices add = [a, b, t …] to every attribute. The ids (material, office, the mark "in a room") are those of the nearer corner: a wall that runs through the line of the glass has one corner in the room and one in the open air, and a cut close to the outer one must not take that along into the room.
 *  The 4th number of a normal are bits, where a corner can be seen from (phones, render/mat_geometry.js): from a, which has those of all its triangles */
function extend(g, add) {
  const m = add.length / 3, done = new Set();
  const grow = (A, s, mix, bits = -1) => { const n = A.length / s, B = new A.constructor(A.length + m * s); B.set(A); const f = A.BYTES_PER_ELEMENT === 4 && A instanceof Float32Array; for (let i = 0; i < m; i++) { const a = add[i * 3] * s, b = add[i * 3 + 1] * s, t = add[i * 3 + 2], o = (n + i) * s; for (let c = 0; c < s; c++) { const v = !mix ? A[(t > .5 ? b : a) + c] : c === bits ? A[a + c] : A[a + c] + (A[b + c] - A[a + c]) * t; B[o + c] = f ? v : Math.round(v); } } return B; };
  for (const [name, a] of Object.entries({ ...g.attributes })) {
    if (a.isInterleavedBufferAttribute) { const d = a.data; if (!done.has(d)) { done.add(d); d.array = grow(d.array, d.stride, false); d.count = d.array.length / d.stride; } a.data = d; continue; }
    const q = new THREE.BufferAttribute(grow(a.array, a.itemSize, name !== 'aPane', name === 'normal' ? 3 : -1), a.itemSize, a.normalized); if (a.onUploadCallback) q.onUploadCallback = a.onUploadCallback; g.setAttribute(name, q);
  }
}
/** undersides of the slabs only show in the exploded view: they get the light of the open air instead of that of the room below them (which has its own ceiling). wells: boxes [x0, x1, y0, y1] of the stairs, there one looks at the slab from inside */
export function openUndersides(g, wells = []) {
  const P = g.attributes.position.array, N = g.attributes.normal.array, ids = g.attributes.aOffice.data.array, I = g.index?.array, down = i => N[i * 4 + 1] < -16000 && P[i * 3 + 1] < -.05, keep = new Set(); let n = 0;
  const well = i => wells.findIndex(w => P[i * 3] > w[0] - .03 && P[i * 3] < w[1] + .03 && -P[i * 3 + 2] > w[2] - .03 && -P[i * 3 + 2] < w[3] + .03);
  if (I && wells.length) for (let t = 0; t < I.length; t += 3) { if (!down(I[t]) && !down(I[t + 1]) && !down(I[t + 2])) continue; const w = well(I[t]); /* a flight of stairs reaches below the floor with its lower corners only */ if (w >= 0 && well(I[t + 1]) === w && well(I[t + 2]) === w) for (let k = 0; k < 3; k++) keep.add(I[t + k]); }
  for (let i = 0, c = P.length / 3; i < c; i++) {
    if (down(i) && ids[i * 2 + 1] & 32768 && !keep.has(i)) { ids[i * 2 + 1] &= 32767; n++; }
    if (Math.abs(P[i * 3 + 1] + .35) < .002 && Math.abs(N[i * 4 + 1]) < 8000 && well(i) >= 0) P[i * 3 + 1] = -.354; // the edge of the slab overlaps the wall of the storey below, otherwise the sky shines through the joint as a row of dots
  }
  return n;
}
/** drops the corners that the index does not use, into a geometry of its own */
export function compact(g) {
  const I = g.index.array, n = g.attributes.position.count, map = new Int32Array(n).fill(-1); let m = 0; for (const i of I) if (map[i] < 0) map[i] = m++; if (m === n) return g; const J = m > 65535 ? new Uint32Array(I.length) : new Uint16Array(I.length); for (let i = 0; i < I.length; i++) J[i] = map[I[i]];
  const pick = (A, s) => { const B = new A.constructor(m * s); for (let i = 0; i < n; i++) if (map[i] >= 0) for (let c = 0; c < s; c++) B[map[i] * s + c] = A[i * s + c]; return B; }, q = new THREE.BufferGeometry(); let ib = null;
  for (const [k, a] of Object.entries(g.attributes)) { if (a.isInterleavedBufferAttribute) { ib ??= new THREE.InterleavedBuffer(pick(a.data.array, a.data.stride), a.data.stride); q.setAttribute(k, new THREE.InterleavedBufferAttribute(ib, a.itemSize, a.offset, a.normalized)); } else q.setAttribute(k, new THREE.BufferAttribute(pick(a.array, a.itemSize), a.itemSize, a.normalized)); } q.setIndex(new THREE.BufferAttribute(J, 1)); return q;
}
/** a mesh in two: the triangles whose middle lies in one of the boxes [x0, x1, y0, y1] of the plan, and the rest; null where there is none of it */
export function halves(p, boxes, slack = .1) {
  const g = p.geometry, I = g.index?.array, v = new THREE.Vector3(), J = [[], []]; if (!I) return [null, p]; const F = floats(g.attributes.position, 3), P = new Float32Array(F.length); for (let i = 0; i < F.length; i += 3) v.fromArray(F, i).applyMatrix4(p.matrixWorld).toArray(P, i);
  for (let t = 0; t < I.length; t += 3) { const a = I[t] * 3, b = I[t + 1] * 3, c = I[t + 2] * 3, x = (P[a] + P[b] + P[c]) / 3, y = -(P[a + 2] + P[b + 2] + P[c + 2]) / 3; J[boxes.some(w => x > w[0] - slack && x < w[1] + slack && y > w[2] - slack && y < w[3] + slack) ? 0 : 1].push(I[t], I[t + 1], I[t + 2]); }
  if (!J[0].length || !J[1].length) return J[0].length ? [p, null] : [null, p];
  return J.map(j => { const q = new THREE.BufferGeometry(); Object.assign(q.attributes, g.attributes); q.setIndex(new THREE.BufferAttribute(new I.constructor(j), 1)); const m = new THREE.Mesh(compact(q), p.material); m.matrixWorld.copy(p.matrixWorld); return m; });
}
/**
 * A storey of open air with houses on it (the roof): what belongs to their rooms gets the light of rooms and everything else that of the sky, so the two have to be meshes of their own. prims: the solid meshes of one model;
 * rooms: housed() of mat_light.js; shift: from their heights to those above the floor; high: up to where a room reaches at most, m. A triangle belongs to a room when more of its places have the room 12 cm before them
 * than the open air (one that has neither, in a joint or a reveal: when the room is nearer) and when it is below the ceiling: the lowest face above the heads that covers half of the room. In steps; returns Map(mesh -> [its part in the rooms, the rest], null where there is none of it)
 */
export function* apart(prims, rooms, shift, high) {
  const v = new THREE.Vector3(), size = rooms.list.map(p => Math.abs(p.reduce((s, a, i) => { const b = p[(i + 1) % p.length]; return s + a[0] * b[1] - b[0] * a[1]; }, 0)) / 2), over = rooms.list.map(() => new Map()), all = [], out = new Map(), WALL = 126, near = (x0, x1, y0, y1) => rooms.box.some(b => x1 > b[0] - .4 && x0 < b[1] + .4 && y1 > b[2] - .4 && y0 < b[3] + .4); let k = 0;
  const room = (x, y) => { const r = rooms.at(x, y); return r >= 0 ? r + 1 : rooms(x, y) ? WALL : 0; }, places = n => { const q = []; for (let i = 0; i < n; i++) for (let j = 0; j < n - i; j++) for (const d of j < n - i - 1 ? [1, 2] : [1]) q.push([(i + d / 3) / n, (j + d / 3) / n, 1 - (i + j + d / 3 * 2) / n]); return q; }, SPOTS = [places(1), places(3), places(7)]; /* the middles of 1, 9 and 49 equal parts of a triangle */
  /** the room that is nearer to (x, y) than the open air, 0: none within 30 cm */ const beside = (x, y) => { for (let d = .06; d < .31; d += .06) { let n = 0, r = 0; for (let w = 0; w < 8; w++) { const u = x + Math.cos(w * Math.PI / 4) * d, v = y + Math.sin(w * Math.PI / 4) * d, q = rooms.at(u, v); if (q >= 0) { n++; r = q + 1; } else if (rooms.open(u, v)) n--; } if (n) return n > 0 ? r : 0; } return 0; };
  for (const p of prims) {
    const g = p.geometry; if (!g.boundingBox) g.computeBoundingBox(); _b.copy(g.boundingBox).applyMatrix4(p.matrixWorld); if (!near(_b.min.x, _b.max.x, -_b.max.z, -_b.min.z)) { out.set(p, [null, p]); continue; }
    const F = floats(g.attributes.position, 3), n = F.length / 3, P = new Float32Array(F.length), I = g.index ? g.index.array : Uint32Array.from({ length: n }, (_, i) => i), of = new Uint8Array(I.length / 3) /* number of its room + 1 */, H = new Float32Array(I.length / 3); for (let i = 0; i < F.length; i += 3) v.fromArray(F, i).applyMatrix4(p.matrixWorld).toArray(P, i); yield;
    for (let t = 0; t < of.length; t++) {
      if (!(++k & 4095)) yield; const a = I[t * 3] * 3, b = I[t * 3 + 1] * 3, c = I[t * 3 + 2] * 3, x = (P[a] + P[b] + P[c]) / 3, y = (P[a + 1] + P[b + 1] + P[c + 1]) / 3 + shift, z = (P[a + 2] + P[b + 2] + P[c + 2]) / 3; if (!near(Math.min(P[a], P[b], P[c]), Math.max(P[a], P[b], P[c]), -Math.max(P[a + 2], P[b + 2], P[c + 2]), -Math.min(P[a + 2], P[b + 2], P[c + 2]))) continue;
      const ux = P[b] - P[a], uy = P[b + 1] - P[a + 1], uz = P[b + 2] - P[a + 2], wx = P[c] - P[a], wy = P[c + 1] - P[a + 1], wz = P[c + 2] - P[a + 2], l = Math.hypot(uy * wz - uz * wy, uz * wx - ux * wz, ux * wy - uy * wx) || 1, nx = (uy * wz - uz * wy) / l, ny = (uz * wx - ux * wz) / l, nz = (ux * wy - uy * wx) / l;
      let r = 0, m = 0; for (const [i, j, q] of SPOTS[l > 1 ? 2 : l > .02 ? 1 : 0]) { const X = P[a] * i + P[b] * j + P[c] * q + nx * .12, Y = -(P[a + 2] * i + P[b + 2] * j + P[c + 2] * q + nz * .12), at = room(X, Y); if (at) { m++; if (!r || r === WALL) r = at; } else if (rooms.open(X, Y)) m--; }
      if (!r && !m && (r = beside((Math.min(P[a], P[b], P[c]) + Math.max(P[a], P[b], P[c])) / 2, -(Math.min(P[a + 2], P[b + 2], P[c + 2]) + Math.max(P[a + 2], P[b + 2], P[c + 2])) / 2))) m = 1; /* from the middle of its box: both halves of a rectangle have the same */ if (!r || m < 1) continue;
      of[t] = r; H[t] = Math.abs(ny) > .5 ? y + ny * .12 : Math.min(P[a + 1], P[b + 1], P[c + 1]) + shift + .02 /* a wall that begins below the ceiling and ends above it */; if (ny < -.9 && y > 1.8 && y < high + 1 && r < WALL) { const h = Math.round(y * 20); over[r - 1].set(h, (over[r - 1].get(h) || 0) + l / 2); }
    }
    all.push([p, I, of, H]); yield;
  }
  const top = [0, ...rooms.list.map((_, r) => { const c = [...over[r]].filter(([, a]) => a > size[r] / 2).map(([h]) => h / 20 + .08); return c.length ? Math.min(...c) : high; })]; top[WALL] = high;
  for (const [p, I, of, H] of all) {
    const J = [[], []]; for (let t = 0; t < of.length; t++) J[of[t] && H[t] < top[of[t]] ? 0 : 1].push(I[t * 3], I[t * 3 + 1], I[t * 3 + 2]); yield; if (!J[0].length || !J[1].length) { out.set(p, J[0].length ? [p, null] : [null, p]); continue; }
    const two = []; for (const j of J) { const g = new THREE.BufferGeometry(); Object.assign(g.attributes, p.geometry.attributes); g.setIndex(new THREE.BufferAttribute(new I.constructor(j), 1)); const m = new THREE.Mesh(j.length > I.length * .95 ? g : compact(g), p.material); m.matrixWorld.copy(p.matrixWorld); two.push(m); yield; } out.set(p, two);
  }
  return out;
}
/** same buffers, own draw range */
export function shareGeometry(g) { const q = new THREE.BufferGeometry(); Object.assign(q.attributes, g.attributes); q.index = g.index; q.boundingBox = g.boundingBox; q.boundingSphere = g.boundingSphere; q.userData = g.userData; return q; }

/** windows of a façade that several floors share get the number of the office behind them: find(x, y) -> index or 0. Only the id buffer is copied, everything else stays shared */
export function tagOffices(g, find) {
  const P = g.attributes.position.array, N = g.attributes.normal.array, I = g.index.array, ids = g.attributes.aOffice.data.array.slice(), k = .6 / (N instanceof Int8Array ? 127 : 32767); let n = 0;
  for (let i = 0; i < I.length; i += 3) { const a = I[i], b = I[i + 1], c = I[i + 2], x = (P[a * 3] + P[b * 3] + P[c * 3]) / 3 - N[a * 4] * k, z = (P[a * 3 + 2] + P[b * 3 + 2] + P[c * 3 + 2]) / 3 - N[a * 4 + 2] * k, o = find(x, -z); if (!o) continue; n++; for (const v of [a, b, c]) ids[v * 2 + 1] = (ids[v * 2 + 1] & 32768) | o; }
  if (n) named(g, ids); return n;
}

// what is too thin or too small to be seen from the street: seals, joints, skirting, handrails and lift gear in the cores, goods on the shelves
/** Phones: panes in one plane with a joint between them no wider than `most` m are made to meet in its middle, and at the seams to the storeys below and above. From nearby nobody sees that, for the seal lies in the joint and a bar in front of it. But the model for the
 *  distance has no seals, and single pixels, others in every picture, would look through the gap into the dark room */
export function closeJoints(g, seams = [], most = .06) {
  const P = g.attributes.position.array, N = g.attributes.normal.array, I = g.index.array, f = 1 / (N instanceof Int8Array ? 127 : 32767), step = g.attributes.normal.itemSize, up = Int32Array.from({ length: P.length / 3 }, (_, i) => i), root = i => { while (up[i] !== i) i = up[i] = up[up[i]]; return i; }, panes = new Map(), planes = new Map(), OPEN = 5e-4 /* m: they do not meet yet */, OVER = 2e-4 /* m: a hair more, for two edges with other corners never fit exactly */;
  for (let i = 0; i < I.length; i += 3) { const r = root(I[i]); up[root(I[i + 1])] = r; up[root(I[i + 2])] = r; }
  for (const v of new Set(I)) {
    const r = root(v), nx = N[v * step] * f, nz = N[v * step + 2] * f; if (Math.hypot(nx, nz) < .99) continue; let p = panes.get(r); if (!p) { panes.set(r, p = { nx, nz, a: [Infinity, Infinity], b: [-Infinity, -Infinity], v: [] }); const k = [nx * 50, nz * 50, (P[v * 3] * nx + P[v * 3 + 2] * nz) * 200].map(Math.round).join(); if (!planes.has(k)) planes.set(k, []); planes.get(k).push(p); }
    const q = [P[v * 3] * p.nz - P[v * 3 + 2] * p.nx, P[v * 3 + 1]]; p.v.push([v, q]); for (let k = 0; k < 2; k++) { p.a[k] = Math.min(p.a[k], q[k]); p.b[k] = Math.max(p.b[k], q[k]); } // along the wall, and up
  }
  let n = 0; for (const p of panes.values()) { p.A = [...p.a]; p.B = [...p.b]; for (const h of seams) { if (Math.abs(p.a[1] - h) < most) p.A[1] = h - OVER; if (Math.abs(p.b[1] - h) < most) p.B[1] = h + OVER; } }
  for (const l of planes.values()) for (const p of l) for (const q of l) for (let k = 0; k < 2; k++) { // q comes after p, along the wall or upwards
    const gap = q.a[k] - p.b[k], o = 1 - k; if (gap > OPEN && gap < most && Math.min(p.b[o], q.b[o]) - Math.max(p.a[o], q.a[o]) > .5 * Math.min(p.b[o] - p.a[o], q.b[o] - q.a[o])) { p.B[k] = p.b[k] + gap / 2 + OVER; q.A[k] = q.a[k] - gap / 2 - OVER; n++; } }
  for (const p of panes.values()) for (const [v, q] of p.v) { const [s, y] = [0, 1].map(k => (q[k] - p.a[k] < .002 ? p.A[k] - q[k] : p.b[k] - q[k] < .002 ? p.B[k] - q[k] : 0)); P[v * 3] += s * p.nz; P[v * 3 + 2] -= s * p.nx; P[v * 3 + 1] += y; }
  return n;
}

const THIN = /^(\w+_gasket|\w+_joint(_\w+)?|skirting)$/, GEAR = /^(handrail_steel|steel_\w+|metal_\w+|plastic_\w+|rubber_\w+|elevator_steel|alu_\w+|gold_brushed)$/, GOODS = /^(bld_(label|bread|wicker|glass_\w+)|ceramic_\w+)$/;
const FINE = { // kind of the file -> part of the node -> materials
  facade: { frames: /^(handrail_steel|steel_galv|alu_silver)$/ },
  shell: { core: GEAR, ceiling: GEAR, floor: GEAR, walls: /^(bld_slat_\w+|bronze_dark|metal_\w+)$/ },
  shop: { core: GEAR, ceiling: GEAR, floor: GEAR, lights: /^(metal|alu)_\w+$/, walls: GOODS },
  fitout: { '*': /^(alu_\w+|metal_\w+|bronze_dark|rubber_\w+)$/ },
};
export const isFine = (kind, part, material) => !!FINE[kind] && ((THIN.test(material) && !(kind === 'facade' && part === 'walls') /* the dark plane behind the joints of a clad wall: without it one looks through them into the lit rooms */) || !!(FINE[kind][part] || FINE[kind]['*'])?.test(material));

const RISE = { from: 1.5, step: .055, n: 28 };
/**
 * Roof terrace behind a parapet: sorts the triangles by the slope of the steepest line of sight that still reaches them over the edge (`top` = height of the parapet,
 * away(x, y) = distance to the outline). From the street a sixth of them is left. What is lower than the parapet shows as soon as the camera is higher, however flat it looks: over the far side of the roof. What reaches the outline or lies outside of it is always there.
 * Returns the number of indices up to each step for riseCount().
 */
export function sortByRise(g, away, top) {
  const P = g.attributes.position.array, I = g.index.array, n = I.length / 3, nv = P.length / 3, e = new Float32Array(nv), key = new Uint8Array(n), ends = new Uint32Array(RISE.n), J = new I.constructor(I.length);
  for (let i = 0; i < nv; i++) e[i] = away(P[i * 3], -P[i * 3 + 2]);
  for (let t = 0; t < n; t++) { const a = I[t * 3], b = I[t * 3 + 1], c = I[t * 3 + 2], k = Math.max(P[a * 3 + 1], P[b * 3 + 1], P[c * 3 + 1]) - top, d = Math.min(e[a], e[b], e[c]); ends[key[t] = d < .01 ? 0 : Math.max(0, Math.floor((RISE.from - (k > 0 ? k / Math.max(.05, d) : 0)) / RISE.step))] += 3; }
  const at = new Uint32Array(RISE.n); for (let i = 1; i < RISE.n; i++) { at[i] = at[i - 1] + ends[i - 1]; } for (let i = 1; i < RISE.n; i++) ends[i] += ends[i - 1];
  for (let t = 0; t < n; t++) { const o = at[key[t]]; J[o] = I[t * 3]; J[o + 1] = I[t * 3 + 1]; J[o + 2] = I[t * 3 + 2]; at[key[t]] += 3; } g.index.array = J; g.index.needsUpdate = true; return ends;
}
/** indices to draw for the lowest slope of the lines of sight over the edge (sightSlope() in levels.js) */
export const riseCount = (ends, slope) => ends[Math.min(RISE.n, Math.max(1, Math.ceil((RISE.from - slope) / RISE.step))) - 1];

/**
 * A façade sorted by its bays (levels.js, baysOf), so that one draw range shows any run of neighbouring bays: { index, ends }: bay b = ends[b] .. ends[b + 1]. The list is there
 * twice, one after the other, so that a run may go around the corner where the outline begins. Only what the closed floor shows (from index `from` on)
 */
export function sortByBay(g, bayAt, n, from = 0) {
  const P = g.attributes.position.array, I = g.index.array, m = (I.length - from) / 3, bay = new Uint16Array(m), ends = new Uint32Array(n * 2 + 1), J = new I.constructor(m * 6), c = 1 / 3, seen = new Map();
  for (let t = 0; t < m; t++) { const a = I[from + t * 3] * 3, b = I[from + t * 3 + 1] * 3, d = I[from + t * 3 + 2] * 3, x = (P[a] + P[b] + P[d]) * c, y = -(P[a + 2] + P[b + 2] + P[d + 2]) * c, k = Math.round(x * 20) * 1e5 + Math.round(y * 20); let q = seen.get(k); if (q === undefined) seen.set(k, q = bayAt(x, y)); bay[t] = q; ends[q + 1] += 3; ends[q + 1 + n] += 3; }
  for (let i = 0; i < n * 2; i++) ends[i + 1] += ends[i]; const at = ends.slice(0, n), half = m * 3;
  for (let t = 0; t < m; t++) { const o = at[bay[t]]; at[bay[t]] += 3; for (let k = 0; k < 3; k++) J[o + k] = J[o + k + half] = I[from + t * 3 + k]; } return { index: new THREE.BufferAttribute(J, 1), ends };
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
