// Far view: everything between the hero ground (about 150 m) and the horizon – terrain, city, trees, water, lamps – plus its picture in the mirrors of the façade.
// Data: assets/far/far.bin.gz (pipeline/site/far_build.py) and KTX2 ground pictures. Frame: B metres, converted to three.js axes here. A building has this only when `far` stands in data/site/manifest.json:
//   { centre: [x, y] middle of everything, map: [x, y] middle of the ground heights and of the map of street lamps, eye: [x, y, z] from where the mirrors see it, glow: [[x, y, how bright, how narrow]] directions of the towns over the horizon }
// create(ctx) -> { group, update, resize, dispose, ready, horizon(bearing), pano() }
import * as THREE from 'three';
import { G, LAYER } from '../render/globals.js';
import { PANO } from './far_pano.glsl.js';
import { cityGeometry } from './far_city.js';
import { vehicles, parked, spread, createTraffic } from './far_vehicles.js';
import { wedges } from './far_cull.js';
import { createFarShadow } from './far_shadow.js';
import { carry, carryPicture } from '../render/card.js';
import { free } from '../core/unpack.js';
import * as S from './far_glsl.js';
import { houseOf } from '../core/house.js'; import { held } from '../render/exposure.js'; import { shown } from '../render/direct.js'; import { direct, lightest, tight } from '../core/quality.js';

const TYPE = { f4: Float32Array, u4: Uint32Array, u2: Uint16Array, i2: Int16Array, u1: Uint8Array, i1: Int8Array }, DIR = 'assets/far/';
const clamp = (x, a = 0, b = 1) => Math.min(b, Math.max(a, x)), smooth = (a, b, x) => { const t = clamp((x - a) / (b - a)); return t * t * (3 - 2 * t); };

const KEPT = /^(hgt|horizon|mk_lane)/; // needed as long as the page is open: copies on phones, so that the rest of the file can go
async function load(assets, lean) {
  const raw = await assets.bin(DIR + 'far.bin.gz'), h = new Uint8Array(raw, 0, 2), b = h[0] === 0x1f && h[1] === 0x8b ? await new Response(new Blob([raw]).stream().pipeThrough(new DecompressionStream('gzip'))).arrayBuffer() : raw; // some servers unpack it themselves
  const n = new DataView(b).getUint32(0, true), H = JSON.parse(new TextDecoder().decode(new Uint8Array(b, 4, n))), D = { meta: H.meta }; for (const [k, v] of Object.entries(H)) if (k !== 'meta') { const T = TYPE[v[0]]; D[k] = new T(b, 4 + n + v[1], v[2]); if (lean && KEPT.test(k)) D[k] = D[k].slice(); } return D;
}

const GLOW = [.75, 4.0e-4];                                   // town glow at the horizon: share of the sky's mean luminance, own part (kilonits)
/** share of homes with light on, by the hour and the daylight */
const homes = (t, dark) => dark * (t < 5 ? .06 : t < 7 ? .22 : t < 12 ? .3 : t < 21 ? .42 : t < 23 ? .42 - .12 * (t - 21) : .18 - .09 * (t - 23));

export async function create(ctx) {
  const about = (await ctx.assets.jsonOpt('data/site/manifest.json', null))?.far; if (!about) return null; const { extent, crown, toPlan } = houseOf(ctx), [CX, CY] = about.centre || extent.c, [MX, MY] = about.map || [CX, CY], eyeAt = about.eye || [CX, CY, crown / 2];
  const { assets, renderer, params } = ctx, q = ctx.quality?.once || ctx.quality || { far: 1 }, group = new THREE.Group(); group.name = 'far'; group.matrixAutoUpdate = false;
  const SKY = await import('../render/sky.js').then(m => m.SKY, () => S.SKY_FALLBACK), D = await load(assets, q.lean), M = D.meta, disposables = [];
  const tex = (n, srgb) => assets.tex(`${DIR}${n}.ktx2`, { srgb, repeat: false, aniso: q.far < .75 ? 4 : q.far < 1 ? 8 : 12 }), blank = new THREE.DataTexture(new Uint8Array([0, 255, 0, 255]), 1, 1); blank.needsUpdate = true;
  const T = await Promise.all([tex('gnd0', true), tex('gnd1', true), tex('gnd2', true), tex('gnd3', true), tex('cards_rgb', true), tex('cards_nrm', false)]);
  const fs = M.facades, fac = new THREE.DataArrayTexture(D.fac, fs[2], fs[1], fs[0]); fac.format = THREE.RGBAFormat; fac.wrapS = fac.wrapT = THREE.RepeatWrapping; fac.minFilter = THREE.LinearMipmapLinearFilter; fac.magFilter = THREE.LinearFilter; fac.generateMipmaps = true; fac.anisotropy = 8; fac.needsUpdate = true; disposables.push(fac);
  let vis = blank; if (D.sunvis) { const n = Math.round(Math.sqrt(D.sunvis.length / 2)); vis = new THREE.DataTexture(D.sunvis, n, n, THREE.RGFormat, THREE.HalfFloatType); vis.minFilter = vis.magFilter = THREE.LinearFilter; vis.needsUpdate = true; }

  const lampTex = new THREE.DataTexture(D.lampmap || new Uint8Array(2), D.lampmap ? 1024 : 1, D.lampmap ? 1024 : 1, THREE.RGFormat); lampTex.minFilter = THREE.LinearMipmapLinearFilter; lampTex.magFilter = THREE.LinearFilter; lampTex.generateMipmaps = true; lampTex.needsUpdate = true; disposables.push(lampTex);
  const shade = createFarShadow(renderer, { centre: [CX, -CY], size: q.lean ? 1024 : q.far < 1 ? 2048 : 3072, cards: { value: T[4] } });
  const U = { ...G, ...shade.uniforms, uLampMap: { value: lampTex }, uHaze: { value: 1.7 }, uGlow: { value: new THREE.Vector3() }, uWin: { value: 1 }, uPano: { value: new THREE.Vector4() }, uFarEye: { value: new THREE.Vector3(eyeAt[0], eyeAt[2], -eyeAt[1]) }, uFarAt: { value: new THREE.Vector4(CX, CY, MX, MY) }, uFarTown: { value: Array.from({ length: S.TOWNS }, (_, i) => { const [x, y, k, w] = about.glow?.[i] || [1, 0, 0, 1]; return new THREE.Vector4(x, -y, k, w); }) }, uSunVis: { value: vis }, uFarT: { value: new THREE.Vector4(12, 1, 0, 0) }, uFarSun: { value: new THREE.Vector3() }, uG0: { value: T[0] }, uG1: { value: T[1] }, uG2: { value: T[2] }, uG3: { value: T[3] },
    uGC: { value: new THREE.Vector2(...M.ground[0]) }, uGH: { value: new THREE.Vector4(...M.ground[1]) }, uGS: { value: new THREE.Vector4(...M.scale) }, uFac: { value: fac }, uCardA: { value: T[4] }, uCardN: { value: T[5] }, uCut: { value: 0 }, uLod: { value: 1 }, uSize: { value: 1.45 }, uMove: { value: 1 } };
  const PU = { ...U, uPane: { value: new THREE.Vector4(1, 1, 1, 1) } /* no pane before it */, uPano: { value: new THREE.Vector4(1, 0, 2 / (PANO.t1 - PANO.t0), 0) }, uCut: { value: .4 }, uLod: { value: 1 }, uSize: { value: 2.2 }, uResolution: { value: new THREE.Vector2(1, 1) } }; PU.uPano.value.w = -1 - PANO.t0 * PU.uPano.value.z; // second set: panorama and cube
  const CU = { ...PU, uPano: { value: new THREE.Vector4() }, uSkySH: { value: Array.from({ length: 9 }, () => new THREE.Vector3()) } };
  const mats = [], mat = (name, vs, fsrc, dfs, o = {}, po = {}) => { const mk = (n, f, u, e) => { const m = new THREE.ShaderMaterial({ name: n, glslVersion: THREE.GLSL3, vertexShader: vs, fragmentShader: f, uniforms: u, toneMapped: false, ...o, ...e }); mats.push(m); return m; }; return { main: shown(mk(name, held(fsrc), U)), depth: dfs && mk(name + '-z', dfs, U), pano: shown(mk(name, held(fsrc), PU, po), { map: true }), cube: shown(mk(name, held(fsrc), CU), { map: true }) }; }; // the same text for all three, so there is one program for the pixels
  const K = { ter: mat('far:ground', S.terrainVS, S.terrainFS(SKY), null), city: mat('far:city', S.cityVS, S.cityFS(SKY), null), tree: mat('far:tree', S.treeVS, S.treeFS(SKY, direct), null, { side: THREE.DoubleSide, alphaToCoverage: direct }), car: mat('far:car', S.carVS, S.carFS(SKY), null), move: mat('far:move', S.carVS, S.carFS(SKY), S.carDepthFS), wire: mat('far:wire', S.wireVS(SKY), S.wireFS, null, { transparent: true, depthWrite: false, side: THREE.DoubleSide, blending: THREE.CustomBlending, blendSrc: THREE.SrcAlphaFactor, blendDst: THREE.OneMinusSrcAlphaFactor, blendSrcAlpha: THREE.ZeroFactor, blendDstAlpha: THREE.OneFactor }, { blendSrcAlpha: THREE.OneFactor, blendDstAlpha: THREE.OneMinusSrcAlphaFactor }),
    glow: mat('far:glow', S.glowVS, S.glowFS(SKY), null, { transparent: true, side: THREE.DoubleSide, blending: THREE.CustomBlending, blendSrc: THREE.OneFactor, blendDst: THREE.OneFactor, blendSrcAlpha: THREE.ZeroFactor, blendDstAlpha: THREE.OneFactor, depthWrite: false }),
    lamp: mat('far:lamp', S.lampVS(SKY), S.lampFS, null, { transparent: true, blending: THREE.CustomBlending, blendSrc: THREE.OneFactor, blendDst: THREE.OneFactor, blendSrcAlpha: THREE.ZeroFactor, blendDstAlpha: THREE.OneFactor, depthWrite: false }) };
  // No prepass (nothing out here needs ambient occlusion) and drawn after everything near, trees with their holes last. Parts with a ring draw only the directions the camera sees (far_cull.js)
  const parts = [], ORDER = { city: 500, car: 501, move: 501, ter: 502, tree: 503 }, NEAR = 1000, hyp = (x, y) => Math.hypot(x - CX, y - CY); // { mesh, kind, ring }
  function add(kind, geo, { cls = THREE.Mesh, ring = null, name = kind } = {}) {
    const m = new cls(geo, K[kind].main); m.name = 'far:' + name; m.matrixAutoUpdate = false; m.frustumCulled = false; m.layers.set(LAYER.OPAQUE); m.renderOrder = ORDER[kind] ?? 0; m.userData = { depthMaterial: K[kind].depth || null, shadowMaterial: null, far: true, size: () => (kind === 'ter' ? .1 : 0) /* render/gate.js: the ground is missed as a strip along the horizon, the rest is far away */ };
    if (ring) m.onBeforeRender = (r, sc, camera) => ring.see(camera, geo); group.add(m); parts.push({ mesh: m, kind, ring }); return m;
  }
  const sorted = (kind, base, o, name) => { for (const ring of wedges(base, { at: [CX, -CY], ...o })) add(kind, ring.geometry(base), { ring, name }); };

  // --- terrain
  { const n = D.ter_p.length / 3, p = new Float32Array(n * 3), w = new Int8Array(n * 4); for (let i = 0; i < n; i++) { p[i * 3] = D.ter_p[i * 3]; p[i * 3 + 1] = D.ter_p[i * 3 + 2]; p[i * 3 + 2] = -D.ter_p[i * 3 + 1]; w[i * 4] = D.ter_n[i * 4]; w[i * 4 + 1] = D.ter_n[i * 4 + 2]; w[i * 4 + 2] = -D.ter_n[i * 4 + 1]; }
    const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.BufferAttribute(p, 3)); g.setAttribute('normal', new THREE.BufferAttribute(w, 4, true)); g.setIndex(new THREE.BufferAttribute(D.ter_i, 1)); sorted('ter', g, { rings: [NEAR, Infinity] }); }
  // --- houses
  for (const g of cityGeometry(D, { at: [CX, CY], south: toPlan(180), sectors: 1, detail: direct ? lightest ? 0 : tight ? 250 : 500 : q.far < 1 ? 700 : 1500, hide: direct ? 520 : 0 })) sorted('city', g, { rings: [NEAR, Infinity] });
  // --- trees: cards that face the eye
  { const n = D.tree.length / 4, L = []; for (let i = 0; i < n; i++) if (q.far >= 1 || hyp(D.tree[i * 4], D.tree[i * 4 + 1]) < 400 || i * .618034 % 1 < (direct && tight ? lightest ? .2 : .3 : .5)) L.push(i);
    const a = new Float32Array(L.length * 4), b = new Uint8Array(L.length * 4); L.forEach((i, k) => { a.set(D.tree.subarray(i * 4, i * 4 + 4), k * 4); b.set(D.tree_a.subarray(i * 4, i * 4 + 4), k * 4); });
    const c = new THREE.BufferGeometry(); c.setAttribute('position', new THREE.BufferAttribute(new Int8Array([-1, 0, 0, 0, 1, 0, 0, 0, 1, 1, 0, 0, -1, 1, 0, 0]), 4)); c.setIndex([0, 1, 2, 0, 2, 3]); const g = spread(c, { aT: [a, 4], aA: [b, 4, true] }, L.length), t = g.attributes.aT.array;
    sorted('tree', g, { rings: [NEAR, Infinity], pad: 12, up: 28, spot: (i, v) => { v[0] = t[i * 4]; v[1] = t[i * 4 + 2]; v[2] = -t[i * 4 + 1]; } }); }
  // --- landmarks (same shader as the houses, plain surfaces)
  if (D.mk_p) { const n = D.mk_p.length / 3, p = new Float32Array(n * 3), w = new Int8Array(n * 4), st = new Uint8Array(n * 4); for (let i = 0; i < n; i++) { p[i * 3] = D.mk_p[i * 3]; p[i * 3 + 1] = D.mk_p[i * 3 + 2]; p[i * 3 + 2] = -D.mk_p[i * 3 + 1]; w[i * 4] = D.mk_n[i * 4]; w[i * 4 + 1] = D.mk_n[i * 4 + 2]; w[i * 4 + 2] = -D.mk_n[i * 4 + 1]; st[i * 4 + 3] = 1; }
    const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.BufferAttribute(p, 3)); g.setAttribute('aN', new THREE.BufferAttribute(w, 4, true)); g.setAttribute('aC', new THREE.BufferAttribute(D.mk_c, 4, true)); g.setAttribute('aS', new THREE.BufferAttribute(st, 4, true)); g.setAttribute('aUV', new THREE.BufferAttribute(new Float32Array(n * 2), 2)); g.setIndex(new THREE.BufferAttribute(D.mk_i, 1)); sorted('city', g, {}, 'marks'); }
  // --- cables, masts, posts: from point a to point b
  if (D.mk_w) { let n = D.mk_w.length / 7; const a = new Float32Array(n * 3), b = new Float32Array(n * 3), w = new Float32Array(n), least = direct ? lightest ? 2e-4 : tight ? 1e-4 : 4e-5 : 0 /* phones: none that covers less than a twentieth of a pixel (tight: a seventh) */; let k = 0; for (let i = 0; i < n; i++) { const q = i * 7; if (D.mk_w[q + 6] < least * hyp(D.mk_w[q], D.mk_w[q + 1])) continue; a.set(D.mk_w.subarray(q, q + 3), k * 3); b.set(D.mk_w.subarray(q + 3, q + 6), k * 3); w[k] = D.mk_w[q + 6]; if (k < i) D.mk_wc.copyWithin(k * 4, i * 4, i * 4 + 4); k++; } n = k;
    const c = new THREE.BufferGeometry(); c.setAttribute('position', new THREE.BufferAttribute(new Int8Array([0, -1, 0, 0, 1, -1, 0, 0, 1, 1, 0, 0, 0, 1, 0, 0]), 4)); c.setIndex([0, 1, 2, 0, 2, 3]); sorted('wire', spread(c, { aA: [a, 3], aB: [b, 3], aW: [w, 1], aC: [D.mk_wc, 4, true] }, n), { pad: 1, spot: (i, v) => { const e = (i & 3) % 3 ? b : a, k = (i >> 2) * 3; v[0] = e[k]; v[1] = e[k + 2]; v[2] = -e[k + 1]; } }); for (const p of parts) if (p.kind === 'wire') p.mesh.renderOrder = 3; }
  // --- vehicles: parked ones (farther than 600 m they are only painted on the ground), moving ones as a function of time
  let traffic = null, moving = null;
  if (D.mk_car) { const n = D.mk_car.length / 4, L = []; for (let i = 0; i < n; i++) if (hyp(D.mk_car[i * 4], D.mk_car[i * 4 + 1]) < (q.far < 1 ? 450 : 600)) L.push(i); const a = new Float32Array(L.length * 4), b = new Uint8Array(L.length * 4); L.forEach((i, k) => { a.set(D.mk_car.subarray(i * 4, i * 4 + 4), k * 4); b.set(D.mk_car_a.subarray(i * 4, i * 4 + 4), k * 4); });
    if (L.length) { const g = parked(a, b), t = g.attributes.aP.array; sorted('car', g, { pad: 4, up: 4, spot: (i, v) => { v[0] = t[i * 4]; v[1] = t[i * 4 + 2]; v[2] = -t[i * 4 + 1]; } }, 'parked'); } }
  if (D.mk_lane) { traffic = createTraffic(D.mk_lane, D.mk_lane_s, D.mk_lane_i, q.far < 1 ? .6 : 1); moving = add('move', vehicles(direct ? new Float32Array(traffic.n * 4) : traffic.place, direct ? new Uint8Array(traffic.n * 4) : traffic.look, THREE.DynamicDrawUsage), { name: 'traffic' }); moving.userData.dynamic = true; }
  /** phones: only the vehicles that the camera can see */
  function inView() {
    const c = ctx.camera, e = c.matrixWorld.elements, t = Math.tan(c.fov * Math.PI / 360) / (c.zoom || 1) * Math.hypot(1, c.aspect) * 1.15, { place, look, n } = traffic, g = moving.geometry, { aP, aL } = g.attributes; let k = 0;
    for (let i = 0; i < n; i++) { const x = place[i * 4] - e[12], y = place[i * 4 + 2] - e[13], z = -place[i * 4 + 1] - e[14], d = -(x * e[8] + y * e[9] + z * e[10]); if (d < -15 || x * x + y * y + z * z - d * d > (Math.max(d, 0) * t + 15) ** 2) continue; for (let j = 0; j < 4; j++) { aP.array[k * 4 + j] = place[i * 4 + j]; aL.array[k * 4 + j] = look[i * 4 + j]; } k++; }
    g.instanceCount = k; aP.needsUpdate = aL.needsUpdate = true;
  }
  // --- light of the towns over the horizon
  { const A = 48, E = [-.04, 0, .03, .07, .14, .26, .52], p = [], ix = []; for (const e of E) for (let i = 0; i <= A; i++) { const a = i / A * 2 * Math.PI, c = Math.sqrt(1 - e * e); p.push(Math.cos(a) * c, e, Math.sin(a) * c); } for (let j = 0; j < E.length - 1; j++) for (let i = 0; i < A; i++) { const a = j * (A + 1) + i, b = a + A + 1; ix.push(a, a + 1, b + 1, a, b + 1, b); }
    const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.BufferAttribute(new Float32Array(p), 3)); g.setIndex(ix); g.boundingSphere = new THREE.Sphere(new THREE.Vector3(), 6e4); add('glow', g).renderOrder = 1; }
  // --- lamps: streets, plants, warning lights, and the lights of the moving vehicles at the end of the list
  { const n0 = D.lamp.length / 4, n1 = D.mk_l ? D.mk_l.length / 4 : 0, n2 = traffic ? traffic.n : 0, n = n0 + n1 + n2, a = new Float32Array(n * 4), c = new Uint8Array(n * 4), h = new Float32Array(n * 3); a.set(D.lamp); if (n1) { a.set(D.mk_l, n0 * 4); c.set(D.mk_lc, n0 * 4); } for (let i = 0; i < n0; i++) c.set((i * 7919) % 100 < 45 ? [255, 236, 205, 1] : [255, 190, 118, 1], i * 4); for (let i = n0 + n1; i < n; i++) { c[i * 4 + 3] = 3; a[i * 4 + 3] = 1; }
    const some = (p, q) => { const g = new THREE.BufferGeometry(), A = new THREE.BufferAttribute(a.subarray(p * 4, q * 4), 4), H = new THREE.BufferAttribute(h.subarray(p * 3, q * 3), 3); A.setUsage(THREE.DynamicDrawUsage); H.setUsage(THREE.DynamicDrawUsage); g.setAttribute('position', new THREE.BufferAttribute(new Float32Array((q - p) * 3), 3)); g.setAttribute('aL', A); g.setAttribute('aC', new THREE.BufferAttribute(c.subarray(p * 4, q * 4), 4, true)); g.setAttribute('aH', H); g.boundingSphere = new THREE.Sphere(new THREE.Vector3(), 2e4); return g; }, split = direct ? n0 + n1 : 0;
    if (split) { const g = some(0, split); for (const ring of wedges(g, { at: [CX, -CY], points: true, pad: 8, up: 8, spot: (i, v) => { v[0] = a[i * 4]; v[1] = a[i * 4 + 2]; v[2] = -a[i * 4 + 1]; } })) add('lamp', ring.geometry(g), { cls: THREE.Points, ring }).renderOrder = 5; } // phones: those that stand still by directions, like everything out here
    const g = some(split, n), { aL: A, aH: H } = g.attributes; if (n > split) add('lamp', g, { cls: THREE.Points }).renderOrder = 5;
    if (traffic) traffic.lights = () => { const o = n0 + n1; for (let j = 0; j < n2; j++) { a[(o + j) * 4] = traffic.place[j * 4]; a[(o + j) * 4 + 1] = traffic.place[j * 4 + 1]; a[(o + j) * 4 + 2] = traffic.place[j * 4 + 2] + .7; h.set(traffic.head.subarray(j * 3, j * 3 + 3), (o + j) * 3); } A.clearUpdateRanges(); A.addUpdateRange((o - split) * 4, n2 * 4); A.needsUpdate = true; H.clearUpdateRanges(); H.addUpdateRange((o - split) * 3, n2 * 3); H.needsUpdate = true; }; }
  for (const p of parts) disposables.push(p.mesh.geometry);
  let over = !q.lean; async function slim() { // phones: numbers go to the graphics card now and stay only there, in pieces when the model is on show already (35 MB at once held up a picture for .4 s). Every geometry has to be there already: those of the shadows and mirrors share the arrays
    if (!q.lean) return; const once = new Set(['ter', 'city', 'tree', 'car', 'wire']), gl = renderer.getContext(); for (const p of [...parts, ...twins]) if (once.has(p.kind)) await carry(gl, p.mesh.geometry); for (const m of shade.scene.children) await carry(gl, m.geometry);
    for (const t of [fac, vis, lampTex]) if (t !== blank) { t.onUpdate = () => { t.image.data = null; t.onUpdate = null; }; await carryPicture(renderer, t); } let file = null; for (const k of Object.keys(D)) if (k !== 'meta' && !KEPT.test(k)) { file ??= D[k].buffer; delete D[k]; } free(file); /* all of it is on the graphics card or copied: 12 MB */ over = true;
  }

  // --- what throws shadows on the open country
  for (const p of parts) if (p.kind === 'city' || p.kind === 'tree') { const g = p.ring.geometry(p.mesh.geometry); shade.add(p.kind === 'tree' ? 'tree' : 'solid', g); disposables.push(g); }
  if (D.shade_p) for (const g of cityGeometry({ city_p: D.shade_p, city_s: D.shade_s, city_r: D.shade_r, city_c: new Uint8Array((D.shade_s.length - 1) * 6) }, { at: [CX, CY], sectors: 1, detail: 0 })) { shade.add('solid', g); disposables.push(g); }

  // --- ground heights for the navigation (z in the building frame; the hero ground knows its own)
  const N = 257, cell = (k, u, v) => { const i = Math.min(N - 2, Math.floor(u)), j = Math.min(N - 2, Math.floor(v)), a = u - i, b = v - j, o = k * N * N + j * N + i, H = D.hgt; return ((H[o] * (1 - a) + H[o + 1] * a) * (1 - b) + (H[o + N] * (1 - a) + H[o + N + 1] * a) * b) / 10; };
  const height = (x, y) => { if (!D.hgt) return null; for (const [k, h] of [[0, 512], [1, 6144]]) { const u = (x - MX + h) / (2 * h) * (N - 1), v = (y - MY + h) / (2 * h) * (N - 1); if (u >= 0 && v >= 0 && u <= N - 1 && v <= N - 1) return cell(k, u, v); } return null; };

  // ---------------------------------------------------------------- skyline
  const HZ = D.horizon, horizon = b => { const x = ((b % 360 + 360) % 360) / 360 * HZ.length, i = Math.floor(x), f = x - i; return HZ[i % HZ.length] * (1 - f) + HZ[(i + 1) % HZ.length] * f; }; ctx.sky?.setHorizon?.(horizon);

  // ---------------------------------------------------------------- pictures for mirrors: the cube of the sky module and a sharp band around the horizon
  const inner = new THREE.Scene(); inner.matrixWorldAutoUpdate = false; let tile = null; // directions [from, to] of the piece of the band that is being drawn, null = the cube with its real cameras
  const twins = parts.filter(p => p.kind !== 'car' && p.kind !== 'move' && !(direct && p.kind === 'wire') /* they are in the band alone */).map(p => { const g = p.ring ? p.ring.geometry(p.mesh.geometry) : p.mesh.geometry, m = new p.mesh.constructor(g, K[p.kind].cube); m.matrixAutoUpdate = false; m.frustumCulled = false; m.renderOrder = p.kind === 'lamp' ? 9 : p.kind === 'glow' ? 8 : p.kind === 'wire' ? 7 : 0; if (p.ring) { m.onBeforeRender = (r, sc, camera) => tile ? p.ring.turn(tile[0], tile[1], g) : p.ring.see(camera, g); disposables.push(g); } inner.add(m); return { mesh: m, kind: p.kind }; });
  const lit = parts.filter(p => p.kind === 'lamp' || p.kind === 'glow').map(p => p.mesh), only = kinds => { for (const t of twins) t.mesh.visible = kinds.includes(t.kind) && (U.uFarT.value.w > .01 || t.kind !== 'lamp' && t.kind !== 'glow'); }, use = k => { for (const t of twins) t.mesh.material = K[t.kind][k]; };
  const boxed = new THREE.ShaderMaterial({ name: 'far:box', glslVersion: THREE.GLSL3, depthTest: false, depthWrite: false, toneMapped: false, blending: THREE.NoBlending, uniforms: { uTile: { value: null }, uAt: { value: 0 } }, vertexShader: 'void main() { gl_Position = vec4(position.xy, 0., 1.); }',
    fragmentShader: 'precision highp float; uniform highp sampler2D uTile; uniform float uAt; layout(location=0) out vec4 o; void main() { ivec2 p = (ivec2(gl_FragCoord.xy) - ivec2(int(uAt), 0)) * 2; o = .25 * (texelFetch(uTile, p, 0) + texelFetch(uTile, p + ivec2(1, 0), 0) + texelFetch(uTile, p + ivec2(0, 1), 0) + texelFetch(uTile, p + ivec2(1, 1), 0)); }' }), box = new THREE.Mesh(new THREE.PlaneGeometry(2, 2), boxed); box.frustumCulled = false; box.matrixAutoUpdate = false; mats.push(boxed); disposables.push(box.geometry);
  // computers: the programs of all this are made before anything is drawn with them, one of each kind (render/pipeline.js, ahead). Three sets: in the view, in what the cars write ahead of it, and in the mirror pictures and shadows, which are drawn outside of a frame
  const few = L => [...new Map(L.map(m => [m.material, m])).values()], P = ctx.pipeline;
  await Promise.all([P?.ahead?.(few(parts.map(p => p.mesh))), moving && P?.ahead?.([new THREE.Mesh(moving.geometry, K.move.depth)], { two: () => true }), P?.ahead?.([...few([...twins.map(t => t.mesh), ...shade.scene.children]), ...(direct ? [] : [box])], { flat: true })]);
  let there = false, missed = false; const ready = () => { if (!over) return false; if (!there) { there = ctx.pipeline?.gfx?.there(/^far:/) ?? true; if (!there) missed = true; else if (missed) ctx.sky?.invalidateEnv?.(); } return there; }; // the pictures for mirrors wait for the programs of the land: made in the middle of a picture they hold up the page
  const offEnv = ctx.sky?.onEnv?.(({ renderer: r, camera, piece }) => { if (params?.get?.('cube') === '0' || !ready()) return; light(piece); use('cube'); only(['ter', 'city', 'tree', 'glow', 'lamp']); CU.uLod.value = 1; r.render(inner, camera); });
  // The band is drawn in tiles of 1024 texels (phones 512), each with 2 x 2 samples per texel. When sun, weather or lamps change, one tile per frame is renewed, so that nothing stutters
  const flat = new THREE.OrthographicCamera(-1, 1, 1, -1, -1, 1), PW = (q.far < .75 ? 2048 : (q.rtGlass ?? 1) < 1 ? 4096 : 8192), PH = q.far < .75 || direct ? 256 /* as fine as across */ : 512, TW = q.lean ? 512 : 1024, NT = PW / TW; let panoRT = null, tileRT = null, todo = 0, panoDirty = true, panoAge = 0, sig = '', kept = false;
  function drawTile(k) {
    if (!panoRT) {
      const o = { type: THREE.HalfFloatType, format: THREE.RGBAFormat, stencilBuffer: false, generateMipmaps: false }; PU.uResolution.value.set(2 * TW, PH * 2); PU.uPano.value.x = NT / Math.PI;
      panoRT = new THREE.WebGLRenderTarget(PW, PH, { ...o, minFilter: THREE.LinearFilter, magFilter: THREE.LinearFilter, depthBuffer: false }); panoRT.texture.wrapS = THREE.RepeatWrapping; panoRT.scissorTest = true; tileRT = new THREE.WebGLRenderTarget(2 * TW, PH * 2, { ...o, minFilter: THREE.NearestFilter, magFilter: THREE.NearestFilter, depthBuffer: true });
      boxed.uniforms.uTile.value = tileRT.texture; disposables.push(tileRT);
    }
    const rt = renderer.getRenderTarget(), ac = renderer.autoClear, cc = renderer.getClearColor(new THREE.Color()), ca = renderer.getClearAlpha(), cp = G.uCamPos.value.clone(), pa = G.uPixelAngle.value, mid = (k + .5) * 2 * Math.PI / NT - Math.PI;
    renderer.autoClear = false; G.uCamPos.value.copy(U.uFarEye.value); G.uPixelAngle.value = Math.PI / PW; PU.uPano.value.y = mid; use('pano'); only(['ter', 'city', 'tree', 'wire', 'glow', 'lamp']); tile = [mid - Math.PI / NT - .02, mid + Math.PI / NT + .02];
    renderer.setRenderTarget(tileRT); renderer.setClearColor(0, 0); renderer.clear(); renderer.render(inner, flat); panoRT.viewport.set(k * TW, 0, TW, PH); panoRT.scissor.copy(panoRT.viewport); box.material.uniforms.uAt.value = k * TW; renderer.setRenderTarget(panoRT); renderer.render(box, flat);
    tile = null; G.uCamPos.value.copy(cp); G.uPixelAngle.value = pa; renderer.autoClear = ac; renderer.setClearColor(cc, ca); renderer.setRenderTarget(rt);
  }
  function mirrorBand(dt) {
    if (direct) return; /* only what follows rays reads the band (uFarPano). Phones without them have the cube for their panes: nothing is drawn for nobody, and 15 MB stay free */ panoAge += dt; if (!ready() || !ctx.sky || params?.get?.('pano') === '0') return; if (!todo && panoDirty && (ctx.deterministic || panoAge > .2)) { todo = NT; panoDirty = false; panoAge = 0; } if (!todo) { if (kept && q.lean && panoAge > 3) { tileRT.dispose(); kept = false; } /* 12 MB that are only needed while the band is drawn; three.js makes them again by itself */ return; } kept = true;
    for (let n = ctx.deterministic ? todo : 1; n > 0; n--) drawTile(--todo); if (!todo) G.uFarPano.value = panoRT.texture;
  }

  // ---------------------------------------------------------------- per frame
  let seen = 0; // horizontal light of the sky as measured in the cube (kilolux)
  let shadeAge = 9; // s. Phones, while the hour moves: the whole district is drawn for its shadows, half a million corners, so that is done six times a second at most and in no picture that has a face of the sky cube to draw as well
  /** piece: for one face of the cube only, with the light of its own moment (sky.js). The shadows in it are those that are there */
  function light(piece) {
    const st = ctx.sky?.state, t = isFinite(st?.time) ? st.time : ctx.store?.get?.('time') ?? 12, L = G.uLampB.value.x, sun = !st || !(st.elevation <= -1); let E = G.uSunE.value;
    if (sun && ctx.sky?.sunAt) { const e = ctx.sky.sunAt(t).E; U.uFarSun.value.set(e[0], e[1], e[2]).multiplyScalar(st.sunVisible ?? 1); } else U.uFarSun.value.copy(E);
    U.uFarT.value.set(t, sun ? 1 : 0, homes(t, smooth(.02, .6, L)), L); for (const m of lit) m.visible = L > .01;
    // the glow follows the sky, so that it stays a hint in the blue hour and carries the horizon at night
    const sh = G.uSkySH.value, up = k => Math.max(0, sh[0].getComponent(k) + sh[1].getComponent(k) - sh[6].getComponent(k) - sh[8].getComponent(k)), S = isFinite(st?.scale) ? Math.max(0, Math.PI * (st.scale - 4e-6)) : Infinity; seen = .2126 * up(0) + .7152 * up(1) + .0722 * up(2); const Y = Math.min(seen, S);
    U.uGlow.value.set(1, .60, .33).multiplyScalar(L * (GLOW[0] * Y / Math.PI + GLOW[1])); U.uWin.value = .6 + .9 * smooth(-3.3, -.8, Math.log10(Y + 1e-6));
    // Ground and houses in the sky cube take their ambient light straight from the sky model: the measured light (uSkySH) is the integral over this very cube, after a jump from day to night it would keep a part of the daylight
    const el = st?.elevation ?? 40, day = smooth(-2, 8, el), s0 = (S < 1e3 ? S : seen) * (.4 + .65 * smooth(-4, 6, el)), sun_ = G.uSunE.value, h = Math.max(0, G.uSunDir.value.y), c = CU.uSkySH.value;
    [[1.02 - .08 * day, 2.5e-4, .14, 1.6e-3], [.96 + .04 * day, 2.6e-4, .135, 1.15e-3], [1.10 + .02 * day, 4e-4, .10, 6.5e-4]].forEach(([tone, glow, ground, lamps], k) => { const a = s0 * tone + L * glow, b = ground * (a + sun_.getComponent(k) * h) + L * lamps; c[0].setComponent(k, (a + b) / 2); c[1].setComponent(k, (a - b) / 2); });
    if (!piece && params?.get?.('farshadow') !== '0' && !(direct && st?.moving && shade.there && (shadeAge < .16 || ctx.sky.busy)) && shade.update(ctx.deterministic ? 1e-4 : q.far < 1 ? .015 : .004)) shadeAge = 0;
  }
  function update(dt = 0) {
    shadeAge += dt; light(); const s = [U.uFarT.value.x.toFixed(3), U.uFarT.value.w.toFixed(2), U.uFarSun.value.x.toFixed(2), ctx.store?.get?.('weather'), Math.round(6 * Math.log2(seen + 1e-7))].join(); if (s !== sig) { sig = s; panoDirty = true; } mirrorBand(dt);
    if (traffic) { traffic.update(G.uTime.value); if (direct) inView(); else moving.geometry.attributes.aP.needsUpdate = true; if (U.uFarT.value.w > .01) traffic.lights(); }
  }
  await slim(); light(); ctx.sky?.invalidateEnv?.(); // slim() first: light() draws the shadows of the city, and an array that is already on the graphics card would stay here as well
  return { group, update, resize() {}, horizon, height, shadowScene: shade.scene, uniforms: U, materials: K, pano: () => panoRT, data: D, /** triangles per part: [drawn in the last frame, whole circle] */ stats: () => Object.fromEntries(parts.map((p, i) => { const g = p.mesh.geometry, n = g.isInstancedBufferGeometry ? g.instanceCount : 1; return [p.mesh.name.slice(4) + i, [Math.min(g.drawRange.count, g.index?.count || 0) / 3 * n, (p.ring ? p.ring.tris : (g.index?.count || 0) / 3) * n]]; })),
    dispose() { offEnv?.(); shade.dispose(); panoRT?.dispose(); mats.forEach(m => m.dispose()); disposables.forEach(d => d.dispose()); group.removeFromParent(); } };
}
