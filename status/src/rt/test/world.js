// The test world of block.js as a site for the real renderer: the same triangles are drawn and traced, so whatever differs in the pictures is shading
import * as THREE from 'three';
import { city, heights } from './block.js';

const node = (name, parts, extras = {}) => { const n = new THREE.Group(); n.name = name; n.userData = { name, ...extras }; for (const p of parts) { const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.BufferAttribute(p.position, 3)); g.setIndex(new THREE.BufferAttribute(p.index, 1)); if (p.uv) g.setAttribute('uv', new THREE.BufferAttribute(p.uv, 2)); if (p.color) g.setAttribute('color', new THREE.BufferAttribute(p.color, 4, true)); g.computeVertexNormals(); const m = new THREE.Mesh(g, new THREE.MeshBasicMaterial({ name: p.material })); n.add(m); } return n; };
const root = (...nodes) => { const g = new THREE.Group(); g.add(...nodes); return g; };

/** terrain from data/site/levels.json in one-metre cells; streets, pavements and lawns by simple rules, white lines and a crossing in front of the tower */
function ground(levels) {
  const z = heights(levels), bags = {}, put = (mat, a, b, c, d) => { const l = bags[mat] ??= { p: [], i: [], uv: [] }, k = l.p.length / 3; for (const q of [a, b, c, d]) { l.p.push(q[0], q[2], -q[1]); l.uv.push(q[0], q[1]); } l.i.push(k, k + 1, k + 2, k, k + 2, k + 3); };
  const kind = (x, y) => (x > -7 && x < 78 && y > -9 && y < 46 ? 'paver_grey' : (y > -32 && y < -13) || (x > -34 && x < -14) || (y > 58 && y < 70) ? 'asphalt' : (Math.floor(x / 37) + Math.floor(y / 31)) % 3 ? 'lawn' : 'concrete_light'), S = 3;
  for (let y = -190; y < 210; y += S) for (let x = -160; x < 230; x += S) { const q = (u, v) => [u, v, z(u, v)]; put(kind(x + S / 2, y + S / 2), q(x, y), q(x + S, y), q(x + S, y + S), q(x, y + S)); }
  const line = (x0, y0, x1, y1) => { const q = (u, v) => [u, v, z(u, v) + .03]; put('road_paint_white', q(x0, y0), q(x1, y0), q(x1, y1), q(x0, y1)); };
  for (let x = -150; x < 220; x += 9) if (x < -36 || x > -12) for (let k = 0; k < 4; k += 2) line(x + k, -22.6, x + k + 1.9, -22.45); for (let y = -31; y < -14; y += 1.2) line(2, y, 6, y + .55);
  return Object.entries(bags).map(([material, l]) => ({ material, position: new Float32Array(l.p), index: new Uint32Array(l.i), uv: new Float32Array(l.uv) }));
}

/** real: trees come from the instancer (the ones made for the roof garden, scaled) instead of a few cards; site: the ground of the shipped site files instead of the simple one */
export async function addWorld(ctx, { radius = 230, trees = 1, real = true, site = false } = {}) {
  const { assets, materials, scene } = ctx, [objects, levels] = await Promise.all(['objects', 'levels'].map(n => assets.json(`data/site/${n}.json`))), z = heights(levels), w = city({ objects: real ? { ...objects, trees: [] } : objects, levels, radius, trees }), add = r => { scene.add(r.object); r.object.updateMatrixWorld(true); return r; };
  const names = new Map(Object.keys(ctx.matDefs).map(k => [k, 1])), have = l => l.map(p => ({ ...p, material: names.has(p.material) ? p.material : p.material === 'lawn' ? ['grass_lawn', 'soil', 'gravel_grey'].find(k => names.has(k)) || 'paint_accent' : p.material === 'asphalt' ? [...names.keys()].find(k => /asphalt/.test(k)) : p.material === 'paver_grey' ? [...names.keys()].find(k => /paver/.test(k)) : [...names.keys()].find(k => /road_paint/.test(k)) || 'stucco_white' }));
  const groups = new Map(); for (const p of w.fixed) { const k = p.name.split('/')[0]; if (!groups.has(k)) groups.set(k, []); groups.get(k).push(p); }
  for (const [k, l] of groups) add(materials.prepare(root(node(`site/${k}`, l, { rt: 'self' })))); 
  const files = site ? (await Promise.all(['site_ground', 'site_plaza'].map(f => assets.glb(`assets/geo/${f}.glb`).catch(() => null)))).filter(Boolean) : []; for (const f of files) add(materials.prepare(f.scene)); if (!files.length) add(materials.prepare(root(node('ground/all', have(ground(levels))))));
  if (real) { const kinds = ['std_a', 'std_b', 'bushy', 'pear'], sets = kinds.map(() => []); objects.trees.forEach((t, i) => { const [x, y] = t.p; if (Math.hypot(x - 35, y - 13) < radius) sets[i % 4].push([x, y, t.z ?? z(x, y), i * 77 % 360, Math.max(.4, t.h / 3.6), i % 8]); }); await Promise.all(kinds.map((k, i) => ctx.instancer.add({ asset: `assets/geo/bld_roof_tree_${k}.glb`, items: sets[i] }).ready)); }
  const lamps = objects.street.filter(s => /^lamp/.test(s.asset)).map(s => ({ x: s.p[0], y: (s.z ?? 0) + (s.h || 8), z: -s.p[1], ground: s.z ?? 0, cd: 3.2 })); materials.addStreetLamps(lamps);
  const cars = w.cars.map(([x, y, z, r]) => { const c = root(node('site/car', w.car.map(p => ({ ...p, position: p.position.slice(), index: p.index.slice(), uv: p.uv.slice(), color: p.color.slice() })), {})); const res = add(materials.prepare(c)); res.object.position.set(x, z, -y); res.object.rotation.y = r * Math.PI / 180; res.object.updateMatrixWorld(true); return { res, at: [x, z, -y, r] }; });
  const one = cars.length ? w.car : null; for (const { at } of cars) ctx.rt?.addProxy?.({ parts: one, key: 'test car' }, { at }); return { ...w, cars };
}
