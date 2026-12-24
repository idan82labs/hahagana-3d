// extra scenes that need the instancer: stress (6000 furniture + 4000 plants) and furniture line-up
import * as THREE from 'three';
import { Builder, root as group } from './scenes.js';
/** registers a synthetic plant GLB in the asset cache */
export function fakePlant(ctx, path, h = 3, cards = 60) {
  const root = new THREE.Group(), mk = (name, n, seg) => { const g = new THREE.Group(); g.name = g.userData.name = name; const t = new THREE.CylinderGeometry(.05 * h / 3, .08 * h / 3, h * .6, seg); t.translate(0, h * .3, 0); g.add(new THREE.Mesh(t, new THREE.MeshBasicMaterial({ name: 'bark_grey' })));
    const pos = [], nor = [], uv = [], wind = [], idx = []; let s = 7; const r = () => ((s = (s * 16807) % 2147483647) / 2147483647); for (let i = 0; i < n; i++) { const a = r() * 6.28, b = Math.acos(2 * r() - 1), q = h * .33 * Math.cbrt(r()), c = new THREE.Vector3(Math.sin(b) * Math.cos(a), Math.cos(b), Math.sin(b) * Math.sin(a)).multiplyScalar(q).add(new THREE.Vector3(0, h * .68, 0)), u = new THREE.Vector3(r() - .5, r() - .5, r() - .5).normalize(), v = new THREE.Vector3(r() - .5, r() - .5, r() - .5).cross(u).normalize(), w = h * .05 * (60 / n) ** .3, k = pos.length / 3, nn = c.clone().sub(new THREE.Vector3(0, h * .6, 0)).normalize(); for (const [x, y] of [[-1, -1], [1, -1], [1, 1], [-1, 1]]) { const p = c.clone().addScaledVector(u, x * w).addScaledVector(v, y * w); pos.push(p.x, p.y, p.z); nor.push(nn.x, nn.y, nn.z); uv.push(x * .5 + .5, y * .5 + .5); wind.push(.7, r()); } idx.push(k, k + 1, k + 2, k, k + 2, k + 3); }
    const b = new THREE.BufferGeometry(); b.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3)); b.setAttribute('normal', new THREE.Float32BufferAttribute(nor, 3)); b.setAttribute('uv', new THREE.Float32BufferAttribute(uv, 2)); b.setAttribute('_wind', new THREE.Float32BufferAttribute(wind, 2)); b.setIndex(idx); g.add(new THREE.Mesh(b, new THREE.MeshBasicMaterial({ name: 'leaf_olive' }))); root.add(g); };
  mk('LOD0', cards * 6, 12); mk('LOD1', cards * 2, 7); mk('LOD2', cards / 2, 4); ctx.assets.track(path, async () => ({ scene: root }));
}
export async function stress(ctx, nf = 6000, np = 4000) {
  const ids = ['chair_task', 'desk_bench', 'chair_visitor', 'chair_meeting', 'table_round_120', 'lobby_armchair', 'coffee_table_organic', 'pedestal'], hs = []; let s = 11; const r = () => ((s = (s * 16807) % 2147483647) / 2147483647);
  for (let l = 1; l <= 10; l++) { const items = []; for (let i = 0; i < nf / 10; i++) { const x = 1.5 + (i % 30) * 2.2, y = 1.6 + Math.floor(i / 30) * 1.22; items.push({ id: ids[(i + (i / 30 | 0)) % ids.length], p: [x, y], rot: Math.floor(r() * 4) * 90, z: 0, v: 0, ...(i % 5 === 1 ? { wd: [1.8, .8] } : {}) }); } hs.push(ctx.instancer.add({ items, office: 1 + (l % 3), level: 'L' + String(l).padStart(2, '0') })); }
  for (let k = 0; k < 4; k++) { fakePlant(ctx, `assets/plants/test_${k}.glb`, [2, 3.5, 5, 8][k], 50 + k * 20); const items = []; for (let i = 0; i < np / 4; i++) { const a = r() * 6.28, q = 12 + 110 * r(); items.push([35 + Math.cos(a) * (q + 34), 14 + Math.sin(a) * (q + 20), 0, r() * 360, .7 + r() * .6, 0]); } hs.push(ctx.instancer.add({ asset: `assets/plants/test_${k}.glb`, items })); }
  await Promise.all(hs.map(h => h.ready)); return hs;
}
export async function lineup(ctx, ids, opts = {}) { const { x0 = -6, y0 = -20, pitch = 2 } = opts; return ctx.instancer.add({ items: ids.map((id, i) => ({ id, p: [x0 + (i % 6) * pitch, y0 + Math.floor(i / 6) * 2.4], rot: 180 - 25, z: 0 })), office: 0 }).ready; }
/** stand-in car (extruded profile, bevelled) until assets/vehicles exists: tests car paint, coat and the shade under cars */
export function fakeCar(ctx, path = 'assets/vehicles/test_car.glb') {
  const root = new THREE.Group(), g = new THREE.Group(); g.name = g.userData.name = 'LOD0'; const add = (geo, name) => { if (!geo.index) geo.setIndex([...Array(geo.attributes.position.count).keys()]); g.add(new THREE.Mesh(geo, new THREE.MeshBasicMaterial({ name }))); };
  const ex = (pts, w, b, name) => { const s = new THREE.Shape(); s.moveTo(...pts[0]); s.splineThru(pts.slice(1).map(p => new THREE.Vector2(...p))); s.closePath(); const e = new THREE.ExtrudeGeometry(s, { depth: w - 2 * b, bevelEnabled: true, bevelSize: b, bevelThickness: b, bevelSegments: 4, curveSegments: 24 }); e.translate(0, 0, -(w - 2 * b) / 2); add(e, name); };
  ex([[-2.15, .32], [-2.2, .62], [-1.95, .86], [-.9, .95], [.6, .98], [1.9, .95], [2.15, .78], [2.12, .34]], 1.8, .07, 'car_paint'); ex([[-1.0, .94], [-.35, 1.36], [.5, 1.42], [1.3, 1.3], [1.85, .96]], 1.5, .1, 'glass_dark' in ctx.matDefs ? 'plastic_black' : 'plastic_black');
  for (const x of [-1.35, 1.35]) for (const z of [-.8, .8]) { const t = new THREE.CylinderGeometry(.33, .33, .22, 28); t.rotateX(Math.PI / 2); t.translate(x, .33, z); add(t, 'rubber_black'); const r = new THREE.CylinderGeometry(.2, .2, .235, 20); r.rotateX(Math.PI / 2); r.translate(x, .33, z); add(r, 'chrome'); }
  root.add(g); ctx.assets.track(path, async () => ({ scene: root })); return path;
}

/** box with rounded edges, uv in metres (grain of wood along the length on top, upright on the sides); w along x, h up, d deep */
export function rounded(w, d, h, r, cell = .2) {
  const pos = [], nor = [], uv = [], idx = [], half = [w / 2, h / 2, d / 2], v = new THREE.Vector3(), line = H => { const a = [], n = Math.max(1, Math.round(2 * (H - r) / cell)); for (let k = 4; k >= 1; k--) a.push(-(H - r) - r * Math.tan(k * Math.PI / 16)); for (let k = 0; k <= n; k++) a.push((H - r) * (2 * k / n - 1)); for (let k = 1; k <= 4; k++) a.push(H - r + r * Math.tan(k * Math.PI / 16)); return a; };
  for (const [ax, u, t, s] of [[0, 2, 1, 1], [0, 2, 1, -1], [1, 2, 0, 1], [1, 2, 0, -1], [2, 0, 1, 1], [2, 0, 1, -1]]) { const U = line(half[u]), T = line(half[t]), n0 = pos.length / 3;
    for (const b of T) for (const a of U) { const p = [0, 0, 0]; p[ax] = half[ax] * s; p[u] = a; p[t] = b; const q = p.map((c, i) => Math.max(r - half[i], Math.min(half[i] - r, c))); v.set(p[0] - q[0], p[1] - q[1], p[2] - q[2]).normalize(); pos.push(q[0] + v.x * r, q[1] + v.y * r, q[2] + v.z * r); nor.push(v.x, v.y, v.z); uv.push(a, b); }
    const e = [0, 0, 0], f = [0, 0, 0]; e[u] = 1; f[t] = 1; const flip = new THREE.Vector3(...e).cross(new THREE.Vector3(...f)).getComponent(ax) * s < 0; for (let j = 0; j < T.length - 1; j++) for (let i = 0; i < U.length - 1; i++) { const a = n0 + j * U.length + i, b = a + 1, c = b + U.length, q = a + U.length; flip ? idx.push(a, c, b, a, q, c) : idx.push(a, b, c, a, c, q); } }
  const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3)); g.setAttribute('normal', new THREE.Float32BufferAttribute(nor, 3)); g.setAttribute('uv', new THREE.Float32BufferAttribute(uv, 2)); g.setIndex(idx); return g;
}
/** where the samples stand in office L04-06, building axes, z above the floor */
export const SPOT = { office: 45, floor: [41.6, 2.2, 44.8, 5.4], wall: [48.3, 3, 5.4], desk: [46.3, 3.2] };
/** one material the way it is used: patch of floor, wall panel, desk with ball and tubes, seat with back rest */
export function sample(id, kind, level = 'L04') {
  const b = new Builder(`${level}/samples`), o = { office: SPOT.office }, [x, y] = SPOT.desk;
  if (kind === 'floor') { const [x0, y0, x1, y1] = SPOT.floor; b.flat(id, x0, y0, x1, y1, .004, 1, { ...o, cell: .4 }); }
  if (kind === 'wall') { const [wx, y0, y1] = SPOT.wall, c = .4, ny = Math.round((y1 - y0) / c), nz = 7, h = 2.7 / nz; for (let j = 0; j < nz; j++) for (let i = 0; i < ny; i++) { const p = y1 - i * c, q = p - c, z0 = j * h, z1 = z0 + h, u0 = i * c, u1 = u0 + c; b.quad(id, [wx, p, z0], [wx, q, z0], [wx, q, z1], [wx, p, z1], [[u0, z0], [u1, z0], [u1, z1], [u0, z1]], o); } }
  if (kind === 'desk') { b.geometry(id, rounded(1, .6, .04, .004), [x, y, .74], o); b.geometry(id, rounded(.86, .48, .66, .006), [x, y, .39], o); b.sphere(id, [x - .3, y - .08, .84], .08, 96, { ...o, uv: [.5, .25] });
    const t = new THREE.CylinderGeometry(.016, .016, .42, 40, 6); t.rotateZ(Math.PI / 2); b.geometry(id, t, [x + .12, y - .12, .9], { ...o, uv: [.1, .42] }); for (const dx of [-.16, .16]) { const p = new THREE.CylinderGeometry(.012, .012, .14, 32); b.geometry(id, p, [x + .12 + dx, y - .12, .83], { ...o, uv: [.075, .14] }); } const vase = new THREE.LatheGeometry([[.0, 0], [.036, 0], [.04, .004], [.052, .04], [.05, .1], [.03, .15], [.034, .17], [.031, .17], [.026, .15]].map(p => new THREE.Vector2(...p)), 64); vase.computeVertexNormals(); b.geometry(id, vase, [x + .36, y + .1, .76], { ...o, uv: [.3, .25] }); }
  if (kind === 'cloth') { b.geometry(id, rounded(.62, .6, .26, .05, .1), [x, y, .29], o); b.geometry(id, rounded(.6, .56, .13, .055, .08), [x, y + .02, .485], o); b.geometry(id, rounded(.62, .15, .5, .06, .1), [x, y - .3, .62], o); b.geometry('metal_black', rounded(.5, .5, .15, .01), [x, y, .085], o); }
  return group(b.node());
}
/** up to sixteen materials side by side in that office, four in a row, for pictures that show every pixel as on a full-HD screen (fov 16.5 at 300 lines): floor tiles, wall panels, plates with a ball and a tube (desk), cushions (cloth) */
export const TRAY = { floor: { at: [42.6, 2.4], w: .3, d: .45, z: 0 }, wall: { at: [48.3, 4.9], w: .3, d: .3, z: .7 }, desk: { at: [42.8, 2.6], w: .3, d: .3, z: .76 } };
export function tray(list, level = 'L04') {
  const b = new Builder(`${level}/tray`), o = { office: SPOT.office }, wall = list[0][1] === 'wall', flat = list[0][1] === 'floor', T = TRAY[wall ? 'wall' : flat ? 'floor' : 'desk'], g = .003; if (!wall && !flat) b.geometry('laminate_white', rounded(1.3, 1.3, .04, .004), [T.at[0] + .6, T.at[1] + .6, T.z - .052], o);
  list.forEach(([id, kind], i) => { const c = i % 4, r = i >> 2, x = T.at[0] + (c + .5) * T.w, y = T.at[1] + (r + .5) * T.d;
    if (flat) b.flat(id, x - T.w / 2 + g, y - T.d / 2 + g, x + T.w / 2 - g, y + T.d / 2 - g, .006, 1, { ...o, cell: .15 });
    else if (wall) { const p = T.at[1] - c * T.w - g, q = p - T.w + 2 * g, z0 = T.z + (3 - r) * T.d + g, z1 = z0 + T.d - 2 * g, X = T.at[0]; b.quad(id, [X, p, z0], [X, q, z0], [X, q, z1], [X, p, z1], [[c * T.w, z0], [(c + 1) * T.w - 2 * g, z0], [(c + 1) * T.w - 2 * g, z1], [c * T.w, z1]], o); }
    else if (kind === 'cloth') b.geometry(id, rounded(.288, .288, .12, .045, .06), [x, y, T.z + .03], o);
    else { b.geometry(id, rounded(.288, .288, .03, .004, .1), [x, y, T.z - .015], o); const u = c & 1 ? -1 : 1, v = r & 1 ? -1 : 1; b.sphere(id, [x + u * .1, y + v * .1, T.z + .022], .022, 64, { ...o, uv: [.138, .07] }); const t = new THREE.CylinderGeometry(.012, .012, .16, 40, 2); t.rotateZ(Math.PI / 2); b.geometry(id, t, [x - u * .02, y - v * .06, T.z + .012], { ...o, uv: [.075, .16] }); } }); // the balls stand where four plates meet
  return group(b.node());
}
/** office L04-06 as an empty rented room with the light of the building; list: [[material, kind] …], ctx.show(material) picks one; trays: ctx.show(name) picks a tray */
export async function room(ctx, list, { level = 'L04', furniture = true, trays = {} } = {}) {
  const { assets, materials, instancer, scene } = ctx, r = await assets.glb(`assets/geo/bld_${level}.glb`), p = materials.prepare(r.scene, { level, lightmap: r.asset?.extras?.lightmap?.id }), j = await assets.jsonOpt(`data/instances/bld_${level}.json`); p.object.position.y = ctx.ffl[level]; scene.add(p.object); p.object.updateMatrixWorld(true);
  if (j?.items?.length) await instancer.add({ asset: j.asset || null, items: j.items, level }).ready; if (furniture) await instancer.add({ items: [{ id: 'armchair_lounge', p: [42.5, 3.1], rot: 200, z: 0 }, { id: 'side_table_round', p: [43.7, 2.9], rot: 0, z: 0 }], office: SPOT.office, level }).ready;
  const S = new Map(); for (const [id, kind] of list) { const q = materials.prepare(sample(id, kind, level), { level }); q.object.position.y = ctx.ffl[level]; q.object.visible = false; q.object.updateMatrixWorld(true); scene.add(q.object); S.set(id + ':' + kind, q.object); }
  for (const [name, l] of Object.entries(trays)) { const q = materials.prepare(tray(l, level), { level }); q.object.position.y = ctx.ffl[level]; q.object.visible = false; q.object.updateMatrixWorld(true); scene.add(q.object); S.set(name, q.object); }
  ctx.show = (id, kind) => { for (const [k, o] of S) o.visible = k === (kind ? id + ':' + kind : id); }; return S;
}
