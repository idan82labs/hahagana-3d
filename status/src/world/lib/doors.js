// Doors that move. A closed door is an ordinary instance; while it is open, a frame and its leaves (cut out of the same GLB) take its place.
//   note(id)                 before the instancer loads the file (it empties the scene once the data is on the GPU)
//   register(level, item, handle, office) -> record, forget(record)
//   skin(level, door, skins)           a door that is part of a façade file: its triangles (findLeaves) leave the wall while it is open
//   cars(level, skins)                 lifts: the car doors are part of the floor shell (findCarDoors). They move together with the landing doors and stand right behind them, so they just vanish while those are open
//   set({ level, id, c, open, kind })      id = plan door id (`ref` of the instance), c = [x, y] centre in plan; around(level, x, y, z) keeps revolving doors turning
import * as THREE from 'three';
import { mergeParts } from '../../render/mat_geometry.js';
import { LAYER } from '../../render/globals.js';
import { shareGeometry } from './parts.js';
import { slim } from './lean.js';

const SWING = 86 * Math.PI / 180, INSIDE = 32768, IN_LINE = 49152 /* in the line of the glass: every pixel decides by itself (uber_vertex.glsl.js) */;
/** toilet cubicles: side wall, front and door in one model */
export const CUBICLE = /(^|\/)wc_partition(_w\d+)?(_front)?(\.glb)?$/;
/** connected pieces of a triangle mesh (joined where positions coincide): [{ index, min, max, r: largest distance from the vertical axis }] in asset coordinates */
export function pieces(geometry, matrix) {
  const P = geometry.attributes.position, n = P.count, I = geometry.index ? geometry.index.array : Uint32Array.from({ length: n }, (_, i) => i), pos = new Float32Array(n * 3), v = new THREE.Vector3(), ids = new Map(), root = new Int32Array(n); let m = 0;
  for (let i = 0; i < n; i++) { v.fromBufferAttribute(P, i).applyMatrix4(matrix).toArray(pos, i * 3); const k = `${Math.round(v.x * 5e3)},${Math.round(v.y * 5e3)},${Math.round(v.z * 5e3)}`; let q = ids.get(k); if (q === undefined) ids.set(k, q = m++); root[i] = q; }
  const up = Int32Array.from({ length: m }, (_, i) => i), find = a => { while (up[a] !== a) a = up[a] = up[up[a]]; return a; }; for (let i = 0; i < I.length; i += 3) { const a = find(root[I[i]]), b = find(root[I[i + 1]]); up[b] = a; up[find(root[I[i + 2]])] = find(a); }
  const out = new Map(); for (let i = 0; i < I.length; i += 3) { const r = find(root[I[i]]); let g = out.get(r); if (!g) out.set(r, g = { index: [], min: [1e9, 1e9, 1e9], max: [-1e9, -1e9, -1e9], r: 0 }); for (let k = 0; k < 3; k++) { const q = I[i + k]; g.index.push(q); g.r = Math.max(g.r, Math.hypot(pos[q * 3], pos[q * 3 + 2])); for (let c = 0; c < 3; c++) { const x = pos[q * 3 + c]; if (x < g.min[c]) g.min[c] = x; if (x > g.max[c]) g.max[c] = x; } } }
  return [...out.values()];
}
/** which piece moves: 'frame' stays, 'a' / 'b' = leaf at -x / +x, 'drop' = blind behind lift doors. door = { w, t, lift, double, spin, panel: the leaf of a toilet cubicle [x0, x1, y of its inner face] } */
export function roleOf(q, material, { w, t, lift, double, spin, panel }) {
  const [x0, z0, d0] = q.min, [x1, z1, d1] = q.max, y0 = -d1, y1 = -d0, mid = (x0 + x1) / 2, spans = x0 < -w / 2 + .04 && x1 > w / 2 - .04, tall = z1 - z0 > 1.5; // asset space: up = y, plan y = -z
  if (panel) return x0 > panel[0] - .002 && x1 < panel[1] + .002 && y0 > panel[2] - .06 && material !== 'rubber_black' ? 'a' : 'frame'; // with its lock, hook and one half of the hinges; the seal is on the stop
  if (spin) return q.r < (tall ? 1.348 : 1.33) && z1 > .012 && z0 < 2.22 && x1 - x0 < 2 && y1 - y0 < 2 ? 'a' : 'frame'; // revolving door: whatever fits inside the drum and does not fill it
  if (lift) return tall && (material === 'elevator_steel' || (material === 'rubber_black' && Math.abs(mid) < .02)) ? (mid < 0 ? 'a' : 'b') : material === 'metal_black' && tall && spans ? 'drop' : 'frame'; // the seal between the panels goes with one of them
  if (x0 > w / 2 || x1 < -w / 2 || (spans && y0 < -t / 2 + .03 && y1 > t / 2 - .03) || (spans && z1 < .03)) return 'frame'; return double ? (mid < 0 ? 'a' : 'b') : 'a';
}

/** leaves of a façade door of the plan { c, h, hinge, open_to, hinge2?, open_to2? }: [{ at: hinge, u: towards the closing edge, o: the way it opens, l: width, sign: +1 = counter-clockwise }] */
export function leavesOf(d) {
  const one = (h, to) => { const o = [to[0] - h[0], to[1] - h[1]], l = Math.hypot(...o); o[0] /= l; o[1] /= l; const s = (d.c[0] - h[0]) * -o[1] + (d.c[1] - h[1]) * o[0] < 0 ? -1 : 1; return { at: h, l, o, u: [-o[1] * s, o[0] * s], sign: -s }; }; return d.hinge && d.open_to ? [one(d.hinge, d.open_to), ...(d.hinge2 && d.open_to2 ? [one(d.hinge2, d.open_to2)] : [])] : [];
}
/** which triangles of a merged façade mesh are leaves of its doors [{ id, h, leaves }]: Map(id -> per leaf { tris: offsets in the index, front: its face on the opening side }) or null. Level-local, before the first upload */
export function findLeaves(g, doors) {
  const all = doors.flatMap(d => d.leaves.map(l => ({ ...l, id: d.id, h: d.h - .002 }))), P = g.attributes.position.array, I = g.index.array, n = P.length / 3, own = new Uint8Array(n), out = new Float32Array(n), at = new Float32Array(n), lists = all.map(() => ({ tris: [], front: -1 })); let any = false;
  for (let i = 0; i < n; i++) { const z = P[i * 3 + 1]; if (z < .013 || z > 3) continue; const x = P[i * 3], y = -P[i * 3 + 2]; for (let k = 0; k < all.length; k++) { const q = all[k], dx = x - q.at[0], dy = y - q.at[1], u = dx * q.u[0] + dy * q.u[1]; if (u < -.04 || u > q.l + .004 || z > q.h) continue; const e = dx * q.o[0] + dy * q.o[1]; if (e < -.3 || e > .3) continue; own[i] = k + 1; out[i] = e; at[i] = u; break; } }
  for (let i = 0; i < I.length; i += 3) { const a = I[i], b = I[i + 1], c = I[i + 2], k = own[a]; if (!k || own[b] !== k || own[c] !== k) continue; any = true; const q = lists[k - 1]; q.tris.push(i); if (Math.min(at[a], at[b], at[c]) < .03 && Math.max(P[a * 3 + 1], P[b * 3 + 1], P[c * 3 + 1]) - Math.min(P[a * 3 + 1], P[b * 3 + 1], P[c * 3 + 1]) > .5) q.front = Math.max(q.front, out[a], out[b], out[c]); }
  if (!any) return null; const m = new Map(); all.forEach((q, k) => { if (!m.has(q.id)) m.set(q.id, []); m.get(q.id).push(lists[k]); }); return m;
}
/** lifts of a plan [{ id: its landing door, at: middle of the door line, u: along it, n: into the car, w, near: distance of the car }] */
export function liftsOf(plan) {
  return (plan?.elevators || []).flatMap(e => {
    const P = e.car || e.shaft, s = e.door; if (!(P?.length > 2) || s?.length !== 2) return []; const at = [(s[0][0] + s[1][0]) / 2, (s[0][1] + s[1][1]) / 2], w = Math.hypot(s[1][0] - s[0][0], s[1][1] - s[0][1]), u = [(s[1][0] - s[0][0]) / w, (s[1][1] - s[0][1]) / w]; let n = [-u[1], u[0]];
    const deep = p => (p[0] - at[0]) * n[0] + (p[1] - at[1]) * n[1]; if (P.reduce((a, p) => a + deep(p), 0) < 0) n = [u[1], -u[0]]; const d = (plan.doors || []).find(q => q.kind === 'elevator' && Math.hypot(q.c[0] - at[0], q.c[1] - at[1]) < .6); return [{ id: d?.id || e.id, at, u, n, w, near: Math.min(...P.map(deep)) }];
  });
}
/** the panels of the car doors in a merged floor shell (`mat` = their material index): Map(lift door id -> [{ tris }]) or null */
export function findCarDoors(g, lifts, mat) {
  const P = g.attributes.position.array, M = g.attributes.aMat, I = g.index.array, m = new Map(); if (!M) return null; const A = M.isInterleavedBufferAttribute ? M.data.array : M.array, S = M.isInterleavedBufferAttribute ? M.data.stride : 1, O = M.offset || 0;
  const own = i => { const z = P[i * 3 + 1]; if (z < .002 || z > 2.35) return -1; const x = P[i * 3], y = -P[i * 3 + 2]; return lifts.findIndex(l => { const dx = x - l.at[0], dy = y - l.at[1], e = dx * l.n[0] + dy * l.n[1] - l.near; return e > -.01 && e < .07 && Math.abs(dx * l.u[0] + dy * l.u[1]) < l.w / 2 - 4e-4; }); }; // the panels end 1 mm before the jamb
  for (let t = 0; t < I.length; t += 3) { if (A[I[t] * S + O] !== mat) continue; const k = own(I[t]); if (k < 0 || own(I[t + 1]) !== k || own(I[t + 2]) !== k) continue; const id = lifts[k].id; if (!m.has(id)) m.set(id, [{ tris: [] }]); m.get(id)[0].tris.push(t); }
  return m.size ? m : null;
}
/** takes the triangles of a door out of a geometry (own index buffer while a door of this floor is open) or puts them back. holes: Map(geometry -> { whole, cut, open }) */
function hole(holes, g, id, on) {
  const tris = g.userData.doors.get(id).flatMap(q => q.tris); if (!tris.length) return; let u = holes.get(g); if (!u) holes.set(g, u = { whole: g.index, cut: new THREE.BufferAttribute(g.index.array.slice(), 1).setUsage(THREE.DynamicDrawUsage), open: new Set() }); u.open[on ? 'add' : 'delete'](id);
  const A = u.cut.array, W = u.whole.array; for (const t of tris) { A[t + 1] = on ? A[t] : W[t + 1]; A[t + 2] = on ? A[t] : W[t + 2]; } u.cut.needsUpdate = true; g.setIndex(u.open.size ? u.cut : u.whole);
}

export function createDoors(ctx, { parentOf, work }) {
  const { assets, materials, instancer, pipeline } = ctx, sources = new Map(), kits = new Map(), list = new Map(), live = new Set(), holes = new WeakMap(), cars = new Map(); let catalogue = null; assets.jsonOpt('data/furniture.json', {}).then(c => { catalogue = c || {}; });
  const pathOf = id => (/[/.]/.test(id) ? id : catalogue?.[id]?.glb || `assets/furniture/${id}.glb`);
  function note(id) {
    const path = pathOf(id); if (sources.has(path)) return; const s = { path, prims: null, cat: catalogue?.[id] || Object.values(catalogue || {}).find(c => c.glb === path) || null }; sources.set(path, s);
    const read = () => assets.glb(path).then(({ scene, done }) => { scene.updateMatrixWorld(true); const found = []; scene.traverse(o => { let q = o, lod = ''; while (q && !lod) { lod = /^LOD(\d)/.exec(q.userData?.name || q.name || '')?.[1] || ''; q = q.parent; } if (o.isMesh) { const c = new THREE.BufferGeometry(); Object.assign(c.attributes, o.geometry.attributes); c.index = o.geometry.index; found.push({ lod: +lod, geometry: c, material: o.material?.name || 'default', matrix: o.matrixWorld.clone() }); } }); const top = Math.min(...found.map(p => p.lod)); s.prims = found.filter(p => p.lod === top); /* the finest one there is: a release for phones comes without LOD0 of large models */ done?.(true); }), whole = () => s.prims.length > 0 && s.prims.every(p => p.geometry.attributes.position); // at once: the instancer empties the scene right after
    s.load = () => s.ready ??= read().then(async () => { for (let i = 0; i < 40 && !whole(); i++) { assets.forget?.(path); await new Promise(r => setTimeout(r, 500)); await read(); } if (!whole()) s.prims = null; }).catch(() => {}); if (!ctx.quality?.lean) s.load(); // phones: when somebody comes near it, warm(). If the instancer has read the file already, the cache forgets it some seconds later
  }
  /** frame and leaves of one door size: { frame: [{ kind, geometry }], leaves: [{ parts, pivot, sign, slide }] } */
  function kit(s, wd, office) {
    const cat = s.cat || {}, box = cat.bbox, hx = box ? Math.max(Math.abs(box[0][0]), Math.abs(box[1][0])) : .52, border = cat.border ?? .14, dx = cat.stretch && wd ? (wd[0] - hx * 2) / 2 : 0, key = `${s.path}|${dx.toFixed(3)}|${office ? 1 : 0}`; if (kits.has(key)) return kits.get(key);
    const name = s.path.split('/').pop(), size = /_w(\d+)_h(\d+)_t(\d+)/.exec(name), w = cat.opening?.[0] || (size ? size[1] / 1000 : cat.size?.[0] || .95), t = cat.wall || (size ? size[3] / 1000 : .12), lift = /elevator/.test(name), spin = /revolv/.test(name), double = !lift && !spin && (/double/.test(name) || cat.hinge === null), right = cat.hinge === '+x' || (!cat.hinge && /_r\.glb$/.test(name)), all = s.prims.map(p => pieces(p.geometry, p.matrix)), panel = CUBICLE.test(name) ? all.flat().filter(q => q.max[1] - q.min[1] > 1.5 && q.max[0] - q.min[0] > .5).sort((a, b) => b.max[2] - b.min[2] - a.max[2] + a.min[2])[0] : null, D = { w, t, lift, double, spin, panel: panel && [panel.min[0], panel.max[0], -panel.max[2]] };
    const G = { frame: [], a: [], b: [] }, ext = { a: [1e9, -1e9, -1e9], b: [1e9, -1e9, -1e9] }; // x0, x1, front (plan y)
    for (const [i, p] of s.prims.entries()) { const by = { frame: [], a: [], b: [], drop: [] }; for (const q of all[i]) { const r = roleOf(q, p.material, D); by[r].push(...q.index); if (ext[r] && q.max[1] - q.min[1] > 1.2) { ext[r][0] = Math.min(ext[r][0], q.min[0]); ext[r][1] = Math.max(ext[r][1], q.max[0]); ext[r][2] = Math.max(ext[r][2], -q.min[2]); } }
      for (const r of ['frame', 'a', 'b']) if (by[r].length) { const g = new THREE.BufferGeometry(); Object.assign(g.attributes, p.geometry.attributes); g.setIndex(by[r]); G[r].push({ geometry: g, matrix: p.matrix, name: p.material }); } }
    const lim = Math.max(.01, hx - border), stretch = x => (dx ? (Math.abs(x) >= lim ? x + Math.sign(x) * dx : x * (lim + dx) / lim) : x);
    const make = prims => { const kinds = new Map(); for (const p of prims) { const k = materials.isGlass(p.name) ? 'glass' : 'solid'; (kinds.get(k) || kinds.set(k, []).get(k)).push({ geometry: p.geometry, matrix: p.matrix, material: materials.matIndex(p.name), office: (office ? 1 : 0) | (spin ? IN_LINE : INSIDE) }); materials.useMaterial(materials.matIndex(p.name), true); }
      return [...kinds].map(([kind, parts]) => { let geometry = compact(mergeParts(parts, { color: true })); if (kind === 'solid' && materials.refine) geometry = materials.refine(geometry) || geometry; const P = geometry.attributes.position.array; for (let i = 0; i < P.length; i += 3) P[i] = stretch(P[i]); geometry.computeBoundingBox(); geometry.computeBoundingSphere(); if (ctx.quality?.lean) slim(geometry); /* the same arrays as the walls have: no program of their own */ return { kind, geometry }; }); };
    const leaf = r => { if (D.panel) return { parts: make(G[r]), pivot: [stretch(D.panel[0]) - .0015, D.panel[2] - .0075], sign: -1, slide: 0 }; /* into the cubicle, around the pins of its hinges */ const [x0, x1, y] = ext[r], at = r === 'b' || right ? stretch(x1) : stretch(x0); return { parts: make(G[r]), pivot: lift || spin ? [0, 0] : [at, y + .004], sign: r === 'b' || right ? -1 : 1, slide: lift ? (r === 'b' ? 1 : -1) * (w / 2 + dx - .02) : 0 }; };
    const k = { frame: make(G.frame), leaves: ['a', 'b'].filter(r => G[r].length && ext[r][1] > -1e8).map(leaf), lift, spin }; kits.set(key, k); return k;
  }
  function meshes(parts, level, office, into) {
    for (const p of parts) { const glass = p.kind === 'glass', v = { level, office: office ? office - 1 : 0, interior: true, volume: !!materials.bake?.manifest?.volume }, m = new THREE.Mesh(p.geometry, glass ? materials.glassMaterial({ level, office: v.office, pane: false }) : materials.uber(v)); m.name = 'door'; m.layers.set(glass ? LAYER.GLASS : LAYER.OPAQUE); if (glass) m.renderOrder = 10; m.userData = { dynamic: true, depthMaterial: glass ? null : materials.uber({ level, office: v.office, pass: 'depth' }), shadowMaterial: null, level, office }; into.add(m); }
  }
  function build(d) {
    const s = sources.get(pathOf(d.item.id)); if (!s?.prims) return null; const k = kit(s, d.item.wd, d.office); if (!k.leaves.length) return null; d.kit = k; const it = d.item, level = materials.levelIndex(d.level), g = new THREE.Group(); g.name = `door ${it.ref || it.id}`; g.position.set(it.p[0], it.z || 0, -it.p[1]); g.rotation.y = (it.rot || 0) * Math.PI / 180; if (it.s) g.scale.setScalar(it.s);
    meshes(k.frame, level, d.office, g); d.leaves = k.leaves.map(l => { const q = new THREE.Group(); q.position.set(l.pivot[0], 0, -l.pivot[1]); const inner = new THREE.Group(); inner.position.set(-l.pivot[0], 0, l.pivot[1]); q.add(inner); meshes(l.parts, level, d.office, inner); g.add(q); return { q, l }; }); d.dur = k.lift ? 1.5 : .95; d.spin = k.spin; return g;
  }
  /** leaves of a façade door: the same vertex buffers, turned around the hinge */
  function swing(d, door, list) {
    const g = new THREE.Group(); g.name = `door ${door.id}`; d.dur = 1.1; d.leaves = door.leaves.map((l, k) => {
      const mine = list.map(({ m, g }) => ({ m, g, q: g.userData.doors.get(door.id)[k] })).filter(e => e.q.tris.length), e = Math.max(...mine.map(t => t.q.front)) + .004, x = l.at[0] + l.u[0] * .006 + l.o[0] * e, y = l.at[1] + l.u[1] * .006 + l.o[1] * e, q = new THREE.Group(), inner = new THREE.Group(); q.position.set(x, 0, -y); inner.position.set(-x, 0, y); q.add(inner); g.add(q);
      for (const { m, g: whole, q: { tris } } of mine) { const W = (holes.get(whole)?.whole || whole.index).array, J = new W.constructor(tris.length * 3); tris.forEach((t, i) => { J[i * 3] = W[t]; J[i * 3 + 1] = W[t + 1]; J[i * 3 + 2] = W[t + 2]; }); const h = shareGeometry(whole); h.userData = {}; h.setIndex(new THREE.BufferAttribute(J, 1)); h.boundingBox = null; h.boundingSphere = new THREE.Sphere(new THREE.Vector3(l.at[0] + l.u[0] * l.l / 2, door.h / 2, -l.at[1] - l.u[1] * l.l / 2), Math.hypot(l.l, door.h) / 2 + .3);
        const c = new THREE.Mesh(h, m.material); c.name = 'door'; c.layers.mask = m.layers.mask; c.renderOrder = m.renderOrder; c.userData = { dynamic: true, depthMaterial: m.userData.depthMaterial, shadowMaterial: null, level: m.userData.level, office: m.userData.office }; inner.add(c); }
      return { q, l: { pivot: [x, y], sign: l.sign, slide: 0 } }; }); return g;
  }
  function pose(d) { const e = d.t * d.t * (3 - 2 * d.t); for (const { q, l } of d.leaves) { if (d.spin) q.rotation.y = d.angle || 0; else if (l.slide) q.position.x = l.pivot[0] + l.slide * e; else q.rotation.y = l.sign * SWING * e; } }
  /** 4 turns a minute; stops where the wings stand as in the model (every 120 degrees), then the instance takes over again */
  function turn(d, dt) { const third = 2 * Math.PI / 3; d.speed = (d.speed || 0) + ((d.goal ? .42 : .22) - (d.speed || 0)) * (1 - Math.exp(-dt * 1.4)); const a = (d.angle || 0) + d.speed * dt; if (!d.goal && Math.floor(a / third) > Math.floor((d.angle || 0) / third)) { d.angle = d.speed = 0; pose(d); show(d, false); return; } d.angle = a % (2 * Math.PI); pose(d); }
  function show(d, on) { if (on === !!d.shown) return; if (on) { d.group ??= make(d); if (!d.group) { const s = d.make || !ctx.quality?.lean ? null : sources.get(pathOf(d.item.id)); if (s && !s.prims) s.load().then(() => { if (s.prims && d.goal && d.alive && !d.shown) show(d, true); }); return; } parentOf(d.level)?.add(d.group); d.handle.setVisible(false); live.add(d); } else { d.group.removeFromParent(); if (d.alive) d.handle.setVisible(true); live.delete(d); } for (const g of cars.get(`${d.level}|${d.item.ref}`) || []) hole(holes, g, d.item.ref, on); d.shown = on; pipeline?.collect?.(); }
  const make = d => (d.make ? d.make(d) : build(d)), near = (d, c) => Math.hypot(d.item.p[0] - c[0], d.item.p[1] - c[1]);
  function find({ level, id, c }) { const L = [...(list.get(level) || [])], same = id ? L.filter(d => d.item.ref === id) : []; if (same.length === 1 || !c) return same[0] || null; const q = same.length ? same : L.filter(d => near(d, c) < .45); return q.sort((a, b) => near(a, c) - near(b, c))[0] || null; } // the plan id decides, the position only where it is missing or not unique
  return {
    note, live, get count() { let n = 0; for (const l of list.values()) n += l.size; return n; }, find,
    register(level, item, handle, office = 0) { const d = { level, item, handle, office, t: 0, goal: 0, alive: true, shown: false, rest: 0 }; if (!list.has(level)) list.set(level, new Set()); list.get(level).add(d); return d; },
    /** skins: [{ m: mesh, g: its whole geometry, more: other geometries of the same mesh }], userData.doors of each geometry from findLeaves */
    skin(level, door, skins) { const has = g => g.userData.doors?.get(door.id)?.some(q => q.tris.length), list = skins.filter(q => has(q.g)); if (list.length) this.register(level, { id: 'facade', ref: door.id, p: door.c }, { ready: Promise.resolve(), setVisible(v) { for (const q of list) for (const g of [q.g, ...(q.more || [])]) if (has(g)) hole(holes, g, door.id, !v); } }).make = d => swing(d, door, list); },
    cars(level, skins) { for (const { g } of skins) if (g.userData.cars) for (const id of g.userData.doors.keys()) { const k = `${level}|${id}`; if (!cars.has(k)) cars.set(k, []); cars.get(k).push(g); } },
    forget(d) { d.alive = false; list.get(d.level)?.delete(d); if (d.shown) show(d, false); d.group = d.kit = null; },
    /** phones: a storey was left. Files of doors that are gone, and what was cut out of them for a size that no standing door has */
    prune(level) { for (const k of [...cars.keys()]) if (k.startsWith(`${level}|`)) cars.delete(k); const all = [...list.values()].flatMap(l => [...l]), used = new Set(all.filter(d => !d.make).map(d => pathOf(d.item.id))), cut = new Set(all.map(d => d.kit)); for (const p of [...sources.keys()]) if (!used.has(p)) sources.delete(p); for (const [key, k] of [...kits]) if (!cut.has(k)) { kits.delete(key); for (const p of [...k.frame, ...k.leaves.flatMap(l => l.parts)]) p.geometry.dispose(); } },
    /** build the moving parts of the doors around a point before they are needed */
    warm(level, x, y, r = 9) { for (const d of list.get(level) || []) if (!d.warm && Math.hypot(d.item.p[0] - x, d.item.p[1] - y) < r) { const s = sources.get(pathOf(d.item.id)); if (!d.make && !s?.prims) { s?.load(); continue; } d.warm = true; work(`door ${d.item.id}`, 1, () => { d.group ??= make(d); }); } },
    set(e) { const d = find(e); if (!d) return false; d.goal = e.open ? 1 : 0; if (e.open || d.shown) { d.rest = 0; show(d, true); if (ctx.deterministic && d.shown) { d.t = d.goal; pose(d); } } return !!d.shown; },
    /** revolving doors turn while somebody is close (camera at x, y, z above the floor of `level`) */
    around(level, x, y, z) { for (const d of list.get(level) || []) if (/revolv/.test(d.item.id)) { const on = z > -2 && z < 9 && near(d, [x, y]) < (d.goal ? 22 : 17); if (on !== !!d.goal) { d.goal = +on; if (on) show(d, true); } } },
    update(dt) { for (const d of [...live]) { if (d.spin) { turn(d, dt); continue; } if (d.t !== d.goal) { d.t = d.goal > d.t ? Math.min(1, d.t + dt / d.dur) : Math.max(0, d.t - dt / d.dur); pose(d); d.rest = 0; } else if (!d.goal && (d.rest += dt) > 2.5) show(d, false); } },
  };
}
/** drops the vertices that the index does not use */
function compact(g) {
  const I = g.index.array, n = g.attributes.position.count, map = new Int32Array(n).fill(-1); let m = 0; for (const i of I) if (map[i] < 0) map[i] = m++; if (m === n) return g; const J = m > 65535 ? new Uint32Array(I.length) : new Uint16Array(I.length); for (let i = 0; i < I.length; i++) J[i] = map[I[i]];
  const pick = (A, s) => { const B = new A.constructor(m * s); for (let i = 0; i < n; i++) if (map[i] >= 0) for (let c = 0; c < s; c++) B[map[i] * s + c] = A[i * s + c]; return B; }, q = new THREE.BufferGeometry(); let ib = null;
  for (const [k, a] of Object.entries(g.attributes)) { if (a.isInterleavedBufferAttribute) { ib ??= new THREE.InterleavedBuffer(pick(a.data.array, a.data.stride), a.data.stride); q.setAttribute(k, new THREE.InterleavedBufferAttribute(ib, a.itemSize, a.offset, a.normalized)); } else q.setAttribute(k, new THREE.BufferAttribute(pick(a.array, a.itemSize), a.itemSize, a.normalized)); } q.setIndex(new THREE.BufferAttribute(J, 1)); return q;
}
