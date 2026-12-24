// Synthetic scenes in the GLB conventions of CONTRACT.md section 4 (node "chunk/part", material name = material id, uv in metres, B-frame input).
import * as THREE from 'three';
const mats = new Map(), mat = id => { if (!mats.has(id)) mats.set(id, new THREE.MeshBasicMaterial({ name: id })); return mats.get(id); };

/** collects quads per material; all coordinates in the B frame (x, y, z up) */
export class Builder {
  constructor(name) { this.name = name; this.p = new Map(); }
  part(id) { if (!this.p.has(id)) this.p.set(id, { pos: [], nor: [], uv: [], uv1: [], col: [], idx: [], off: [], pane: [] }); return this.p.get(id); }
  /** a, b, c, d counter-clockwise seen from outside; uv: [[u,v]x4] metres */
  quad(id, a, b, c, d, uv, { ao = [1, 1, 1, 1], office = 0, pane = null, tint = [1, 1, 1] } = {}) {
    const q = this.part(id), n0 = q.pos.length / 3, w = v => [v[0], v[2], -v[1]], [A, B, C, D] = [a, b, c, d].map(w), n = new THREE.Vector3().crossVectors(new THREE.Vector3(...B).sub(new THREE.Vector3(...A)), new THREE.Vector3(...D).sub(new THREE.Vector3(...A))).normalize();
    [A, B, C, D].forEach((v, i) => { q.pos.push(...v); q.nor.push(n.x, n.y, n.z); q.uv.push(...uv[i]); q.col.push(...tint, ao[i]); q.off.push(office); if (pane) q.pane.push(...pane); if (Builder.lightmap) q.uv1.push([.1, .9, .9, .1][i], [.1, .1, .9, .9][i]); }); q.idx.push(n0, n0 + 1, n0 + 2, n0, n0 + 2, n0 + 3);
  }
  /** horizontal rectangle, normal up (+1) or down (-1), subdivided every `cell` metres */
  flat(id, x0, y0, x1, y1, z, up = 1, o = {}) {
    const nx = Math.max(1, Math.round((x1 - x0) / (o.cell || 1e9))), ny = Math.max(1, Math.round((y1 - y0) / (o.cell || 1e9)));
    for (let j = 0; j < ny; j++) for (let i = 0; i < nx; i++) { const a = x0 + (x1 - x0) * i / nx, b = x0 + (x1 - x0) * (i + 1) / nx, c = y0 + (y1 - y0) * j / ny, d = y0 + (y1 - y0) * (j + 1) / ny, u = [[a, c], [b, c], [b, d], [a, d]]; up > 0 ? this.quad(id, [a, c, z], [b, c, z], [b, d, z], [a, d, z], u, o) : this.quad(id, [a, d, z], [b, d, z], [b, c, z], [a, c, z], [u[3], u[2], u[1], u[0]], o); }
  }
  /** vertical rectangle from a to b (plan), z0..z1; visible side = right of a->b */
  wall(id, a, b, z0, z1, o = {}) { const L = Math.hypot(b[0] - a[0], b[1] - a[1]), s = o.u0 || 0; this.quad(id, [...a, z0], [...b, z0], [...b, z1], [...a, z1], [[s, z0], [s + L, z0], [s + L, z1], [s, z1]], o); }
  box(id, x0, y0, z0, x1, y1, z1, o = {}) {
    this.wall(id, [x0, y0], [x1, y0], z0, z1, o); this.wall(id, [x1, y0], [x1, y1], z0, z1, o); this.wall(id, [x1, y1], [x0, y1], z0, z1, o); this.wall(id, [x0, y1], [x0, y0], z0, z1, o); this.flat(id, x0, y0, x1, y1, z1, 1, o); this.flat(id, x0, y0, x1, y1, z0, -1, o); }
  sphere(id, c, r, seg = 96, o = {}) { const g = new THREE.SphereGeometry(r, seg, seg / 2); this.geometry(id, g, c, o); }
  geometry(id, g, c = [0, 0, 0], o = {}) { const q = this.part(id), n0 = q.pos.length / 3, P = g.attributes.position, N = g.attributes.normal, T = g.attributes.uv, k = o.uv || [1, 1]; for (let i = 0; i < P.count; i++) { q.pos.push(P.getX(i) + c[0], P.getY(i) + c[2], P.getZ(i) - c[1]); q.nor.push(N.getX(i), N.getY(i), N.getZ(i)); q.uv.push(T.getX(i) * k[0], T.getY(i) * k[1]); q.col.push(...(o.tint || [1, 1, 1]), 1); q.off.push(o.office || 0); } for (let i = 0; i < g.index.count; i++) q.idx.push(g.index.getX(i) + n0); }
  /** GLB-like node: Group (userData.name) with one Mesh per material */
  node(extra = {}) {
    const g = new THREE.Group(); g.name = this.name.replace('/', ''); g.userData = { name: this.name, ...extra };
    for (const [id, q] of this.p) { const b = new THREE.BufferGeometry(); b.setAttribute('position', new THREE.Float32BufferAttribute(q.pos, 3)); b.setAttribute('normal', new THREE.Float32BufferAttribute(q.nor, 3)); b.setAttribute('uv', new THREE.Float32BufferAttribute(q.uv, 2)); b.setAttribute('color', new THREE.Float32BufferAttribute(q.col, 4)); b.setAttribute('_office', new THREE.Float32BufferAttribute(q.off, 1)); if (q.uv1.length === q.pos.length / 3 * 2) b.setAttribute('uv1', new THREE.Float32BufferAttribute(q.uv1, 2)); if (q.pane.length) b.setAttribute('_pane', new THREE.Float32BufferAttribute(q.pane, 4)); b.setIndex(q.idx); g.add(new THREE.Mesh(b, mat(id))); }
    return g;
  }
}
/** synthetic baked light: every surface and probe sees the same share of sky, sun bounce and lamps (test of the LIGHTMAP / VOLUME variants, not a look) */
export function fakeBake(assets, level = 'L05') {
  Builder.lightmap = true; const N = 16, k = [[.22, .22, .22, .22], [.12, .01, .01, .01], [.01, .01, .01, .01], [.42, .39, .33, 1]], scale = [1, 1, 1, 1], nx = 48, ny = 30, vol = new Uint8Array(nx * ny * 2 * 15 * 4), ch = [.2, .2, .2, .2, .1, ...Array(7).fill(.01), .4, .37, .31];
  for (let i = 0; i < vol.length / 4; i++) { const c = i % 15; vol[i * 4] = 255 * Math.sqrt(ch[c]); vol[i * 4 + 1] = vol[i * 4 + 2] = 127; vol[i * 4 + 3] = c > 11 ? 180 : 140; }
  k.forEach((v, m) => assets.track(`assets/bake/fake${m}.bin`, async () => { const b = new Uint8Array(N * N * 4); for (let i = 0; i < b.length; i++) b[i] = 255 * Math.sqrt(v[i % 4]); return b.buffer; })); assets.track('assets/bake/fakev.bin', async () => vol.buffer);
  assets.track('assets/bake/manifest.json', async () => ({ schema: 'status-bake/1', lightmaps: { [level]: { scale: { A: scale }, low: { size: N, A: [0, 1, 2, 3].map(m => `fake${m}.bin`) }, high: { size: N, A: [0, 1, 2, 3].map(m => `fake${m}.bin`) } } }, volume: { file: 'fakev.bin', levels: [level], origin: [0, -2], step: 1.5, size: [nx, ny], heights: [.6, 1.8], scale: Array(15).fill(1) } }));
}
export const root = (...nodes) => { const g = new THREE.Group(); g.add(...nodes); return g; };

/** row of samples on a plaza: a 1.2 m upright panel + a sphere for every id */
export function swatches(ids, { pitch = 1.5, x0 = -8, y0 = -22, cols = 12 } = {}) {
  const b = new Builder('site/samples'), g = new Builder('site/ground'); g.flat('concrete_light', -60, -60, 90, -1, 0, 1, { cell: 10 });
  ids.forEach((id, i) => { const x = x0 + (i % cols) * pitch, y = y0 + Math.floor(i / cols) * 2.2; b.box(id, x, y + .55, .02, x + 1.2, y + .6, 1.22); b.sphere(id, [x + .6, y, .3], .28, 96, { uv: [1.76, .88] }); b.flat(id, x, y - .75, x + 1.2, y - .3, .012, 1); });
  return ids.length ? root(b.node(), g.node()) : root(g.node());
}

/** large surfaces for judging repeats and close-ups: every id gets a 6 x 9 m floor, a 6 x 3 m wall behind it and a 1 m cube + sphere. Column i starts at x = 7 i, floor y -20 .. -11 */
export function boards(ids) {
  const b = new Builder('site/samples'), g = new Builder('site/ground'); g.flat('concrete_light', -60, -60, 90, -1, -.02, 1, { cell: 10 });
  ids.forEach((id, i) => { const x = 7 * i; b.flat(id, x, -20, x + 6, -11, 0, 1, { cell: 3 }); b.wall(id, [x, -11], [x + 6, -11], 0, 3); b.box(id, x + 4.2, -14.2, 0, x + 5.2, -13.2, 1); b.sphere(id, [x + 1.4, -13.6, .55], .55, 128, { uv: [3.456, 1.728] }); });
  return root(b.node(), g.node());
}

/** sample wall for close-ups: 0.58 m panels with a 22 cm ball in front, all materials in one picture. Panels face -y */
export function tiles(name, ids, { x = 0, y = 0, z = .3, cols = 4, cell = .62, office = 0 } = {}) {
  const b = new Builder(name), rows = Math.ceil(ids.length / cols); ids.forEach((id, i) => { const a = x + (i % cols) * cell, c = z + (rows - 1 - Math.floor(i / cols)) * cell, w = cell - .04; b.box(id, a, y, c, a + w, y + .03, c + w, { office }); b.sphere(id, [a + w - .13, y - .11, c + .12], .11, 96, { uv: [.69, .345], office }); }); return root(b.node());
}

/** one office floor with a curtain wall on SW, partition walls, ceiling grid lights: enough to judge interiors without any GLB */
export function officeFloor(level = 'L05', { office = 1 } = {}) {
  const f = new Builder(level + '/floor'), w = new Builder(level + '/walls'), c = new Builder(level + '/ceiling'), l = new Builder(level + '/lights'), gl = new Builder(level + '/glass'), fr = new Builder(level + '/frames'), sl = new Builder(level + '/slab'), H = 2.95;
  const rooms = [[24.2, .15, 32, 8.5, office], [32.1, .15, 44, 8.5, office + 1], [44.1, .15, 60, 8.5, office + 2]];
  for (const [x0, y0, x1, y1, o] of rooms) {
    f.flat('floor_office', x0, y0, x1, y1, 0, 1, { office: o, cell: 2 }); c.flat('ceiling_acoustic', x0, y0, x1, y1, H, -1, { office: o }); w.wall('plaster_white', [x1, y1], [x0, y1], 0, H, { office: o }); w.wall('paint_accent', [x0, y1], [x0, y0], 0, H, { office: o }); w.wall('plaster_white', [x1, y0], [x1, y1], 0, H, { office: o });
    for (let y = y0 + 1.4; y < y1 - 1; y += 2.4) for (let x = x0 + 1.5; x < x1 - 1; x += 2.6) { l.flat('lamp_office', x - .6, y - .15, x + .6, y + .15, H - .012, -1, { office: o }); }
    w.box('wood_slats_panel', x0 + 2.2, y1 - .06, 0, x0 + 5, y1 - .01, H - .02, { office: o }); w.box('wood_oak', x0 + 3, y0 + 3.2, .72, x0 + 4.6, y0 + 4, .75, { office: o }); w.box('metal_black', x0 + 3.05, y0 + 3.25, 0, x0 + 3.1, y0 + 3.95, .72, { office: o }); w.box('metal_black', x0 + 4.5, y0 + 3.25, 0, x0 + 4.55, y0 + 3.95, .72, { office: o });
  }
  f.flat('porcelain_corridor', 24.2, 8.65, 60, 11, 0, 1, { cell: 2 }); c.flat('ceiling_gypsum', 24.2, 8.65, 60, 11, H - .3, -1); w.wall('plaster_white', [60, 11], [24.2, 11], 0, H); for (let x = 25; x < 59; x += 2.4) l.flat('lamp_common', x, 9.78, x + 1.2, 9.86, H - .31, -1);
  for (let x = 24; x < 60; x += 1.355) { const a = [x, 0], b = [x + 1.3, 0]; gl.wall('glass_facade', a, b, .03, H, { pane: [1.3, H, .5, 0] }); fr.box('alu_dark', x - .025, -.06, -.1, x + .025, .12, 3.7); }
  sl.box('concrete_light', 24, 0, -.35, 60, 11.2, -.02); sl.box('concrete_light', 24, 0, 3.45, 60, 11.2, 3.78);
  return root(f.node(), w.node(), c.node(), l.node(), gl.node(), fr.node(), sl.node());
}
/** street in front of a glazed ground floor: wet asphalt, kerb, pavers, shopfront */
export function street() {
  const g = new Builder('site/ground'), b = new Builder('ground/walls'), l = new Builder('ground/lights'), gl = new Builder('ground/glass'), t = new Builder('ground/trim');
  g.flat('asphalt', -60, -40, 100, -13.5, -1.05, 1, { cell: 8 }); g.box('curb_stone', -60, -13.5, -1.2, 100, -13.25, -.9); g.flat('paver_grey', -60, -13.25, 100, -6, -.9, 1, { cell: 8 }); g.box('granite_steps', -60, -6, -.9, 100, -5.6, -.45); g.box('granite_steps', -60, -5.6, -.9, 100, -5.2, 0); g.flat('paver_plaza', -60, -5.2, 100, 0, 0, 1, { cell: 8 }); g.flat('grass_lawn', -60, -60, 100, -40, -1.1, 1, { cell: 8 });
  for (let x = 0; x < 68; x += 6) { l.flat('lamp_retail', x + 1, 1.5, x + 5, 1.8, 3.9, -1); b.wall('plaster_white', [x + 6, 8], [x, 8], 0, 4); gl.wall('glass_retail', [x + .1, 0], [x + 5.9, 0], .05, 3.9, { pane: [5.8, 3.9, .3, 2] }); b.box('steel_clad_column', x - .25, .4, 0, x + .25, .9, 5); }
  b.flat('porcelain_corridor', 0, 0, 68, 8, .01, 1, { cell: 4 }); b.flat('ceiling_gypsum', 0, .2, 68, 8, 4, -1); b.box('alu_dark', -.1, -.2, 4.7, 68.1, .1, 5.8); t.box('led_warm', -.1, -.24, 5.82, 68.1, -.2, 5.86); b.box('clad_rear', 0, 0, 6, 68, 20, 44); b.box('spandrel_navy', 0, -.05, 6.1, 68, .02, 44);
  for (let x = 4; x < 60; x += 14) t.box('sign_white', x, -.26, 5, x + 3, -.21, 5.5);
  return root(g.node(), b.node(), l.node(), gl.node(), t.node());
}
