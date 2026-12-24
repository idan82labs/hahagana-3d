// Far view: everything between the hero ground (about 150 m) and the horizon – terrain, city, trees, water, lamps – plus its picture in the mirrors of the façade.
// Data: assets/far/far.bin.gz (pipeline/site/far_build.py) and KTX2 ground pictures. Frame: B metres, converted to three.js axes here.
// create(ctx) -> { group, update, resize, dispose, ready, horizon(bearing), pano() }
import * as THREE from 'three';
import { G, LAYER } from '../render/globals.js';
import { PANO } from './far_pano.glsl.js';
import { cityGeometry } from './far_city.js';
import { vehicles, createTraffic } from './far_vehicles.js';
import { createFarShadow } from './far_shadow.js';
import * as S from './far_glsl.js';

const TYPE = { f4: Float32Array, u4: Uint32Array, u2: Uint16Array, i2: Int16Array, u1: Uint8Array, i1: Int8Array }, DIR = 'assets/far/';
const clamp = (x, a = 0, b = 1) => Math.min(b, Math.max(a, x)), smooth = (a, b, x) => { const t = clamp((x - a) / (b - a)); return t * t * (3 - 2 * t); };

async function load(assets) {
  const raw = await assets.bin(DIR + 'far.bin.gz'), h = new Uint8Array(raw, 0, 2), b = h[0] === 0x1f && h[1] === 0x8b ? await new Response(new Blob([raw]).stream().pipeThrough(new DecompressionStream('gzip'))).arrayBuffer() : raw; // some servers unpack it themselves
  const n = new DataView(b).getUint32(0, true), H = JSON.parse(new TextDecoder().decode(new Uint8Array(b, 4, n))), D = { meta: H.meta }; for (const [k, v] of Object.entries(H)) if (k !== 'meta') { const T = TYPE[v[0]]; D[k] = new T(b, 4 + n + v[1], v[2]); } return D;
}

const GLOW = [.75, 4.0e-4];                                   // town glow at the horizon: share of the sky's mean luminance, own part (kilonits)
/** share of homes with light on, by the hour and the daylight */
const homes = (t, dark) => dark * (t < 5 ? .06 : t < 7 ? .22 : t < 12 ? .3 : t < 21 ? .5 : t < 23 ? .5 - .15 * (t - 21) : .2 - .1 * (t - 23));

export async function create(ctx) {
  const { assets, renderer, params } = ctx, q = ctx.quality || { far: 1 }, group = new THREE.Group(); group.name = 'far'; group.matrixAutoUpdate = false;
  const SKY = await import('../render/sky.js').then(m => m.SKY, () => S.SKY_FALLBACK), D = await load(assets), M = D.meta, disposables = [];
  const tex = (n, srgb) => assets.tex(`${DIR}${n}.ktx2`, { srgb, repeat: false, aniso: q.far < 1 ? 4 : 12 }), blank = new THREE.DataTexture(new Uint8Array([0, 255, 0, 255]), 1, 1); blank.needsUpdate = true;
  const T = await Promise.all([tex('gnd0', true), tex('gnd1', true), tex('gnd2', true), tex('gnd3', true), tex('cards_rgb', true), tex('cards_nrm', false)]);
  const fs = M.facades, fac = new THREE.DataArrayTexture(D.fac, fs[2], fs[1], fs[0]); fac.format = THREE.RGBAFormat; fac.wrapS = fac.wrapT = THREE.RepeatWrapping; fac.minFilter = THREE.LinearMipmapLinearFilter; fac.magFilter = THREE.LinearFilter; fac.generateMipmaps = true; fac.anisotropy = 8; fac.needsUpdate = true; disposables.push(fac);
  let vis = blank; if (D.sunvis) { const n = Math.round(Math.sqrt(D.sunvis.length / 2)); vis = new THREE.DataTexture(D.sunvis, n, n, THREE.RGFormat, THREE.HalfFloatType); vis.minFilter = vis.magFilter = THREE.LinearFilter; vis.needsUpdate = true; }

  const lampTex = new THREE.DataTexture(D.lampmap || new Uint8Array(2), D.lampmap ? 1024 : 1, D.lampmap ? 1024 : 1, THREE.RGFormat); lampTex.minFilter = THREE.LinearMipmapLinearFilter; lampTex.magFilter = THREE.LinearFilter; lampTex.generateMipmaps = true; lampTex.needsUpdate = true; disposables.push(lampTex);
  const shade = createFarShadow(renderer, { size: q.far < 1 ? 2048 : 3072, cards: { value: T[4] } });
  const U = { ...G, ...shade.uniforms, uLampMap: { value: lampTex }, uHaze: { value: 1.7 }, uGlow: { value: new THREE.Vector3() }, uPano: { value: new THREE.Vector4() }, uFarEye: { value: new THREE.Vector3(35, 24, -13) }, uSunVis: { value: vis }, uFarT: { value: new THREE.Vector4(12, 1, 0, 0) }, uFarSun: { value: new THREE.Vector3() }, uG0: { value: T[0] }, uG1: { value: T[1] }, uG2: { value: T[2] }, uG3: { value: T[3] },
    uGC: { value: new THREE.Vector2(...M.ground[0]) }, uGH: { value: new THREE.Vector4(...M.ground[1]) }, uGS: { value: new THREE.Vector4(...M.scale) }, uFac: { value: fac }, uCardA: { value: T[4] }, uCardN: { value: T[5] }, uCut: { value: 0 }, uLod: { value: 1 }, uSize: { value: 3 }, uMove: { value: 0 } };
  const PU = { ...U, uPano: { value: new THREE.Vector4(1, 0, 2 / (PANO.t1 - PANO.t0), 0) }, uCut: { value: .4 }, uLod: { value: 1 }, uSize: { value: 2 } }; PU.uPano.value.w = -1 - PANO.t0 * PU.uPano.value.z; // second set: panorama and cube
  const CU = { ...PU, uPano: { value: new THREE.Vector4() } };
  const mats = [], mat = (name, vs, fsrc, dfs, o = {}) => { const mk = (n, f, u, e) => { const m = new THREE.ShaderMaterial({ name: n, glslVersion: THREE.GLSL3, vertexShader: vs, fragmentShader: f, uniforms: u, toneMapped: false, ...o, ...e }); mats.push(m); return m; }; return { main: mk(name, fsrc, U), depth: dfs && mk(name + '-z', dfs, U), pano: mk(name, fsrc, PU), cube: mk(name, fsrc, CU) }; };
  const K = { ter: mat('far:ground', S.terrainVS, S.terrainFS(SKY), S.terrainDepthFS), city: mat('far:city', S.cityVS, S.cityFS(SKY), S.cityDepthFS), tree: mat('far:tree', S.treeVS, S.treeFS(SKY), S.treeDepthFS, { side: THREE.DoubleSide }), car: mat('far:car', S.carVS, S.carFS(SKY), S.carDepthFS), wire: mat('far:wire', S.wireVS(SKY), S.wireFS, null, { transparent: true, depthWrite: false, side: THREE.DoubleSide, blending: THREE.CustomBlending, blendSrc: THREE.SrcAlphaFactor, blendDst: THREE.OneMinusSrcAlphaFactor, blendSrcAlpha: THREE.ZeroFactor, blendDstAlpha: THREE.OneFactor }),
    glow: mat('far:glow', S.glowVS, S.glowFS(SKY), null, { transparent: true, side: THREE.DoubleSide, blending: THREE.CustomBlending, blendSrc: THREE.OneFactor, blendDst: THREE.OneFactor, blendSrcAlpha: THREE.ZeroFactor, blendDstAlpha: THREE.OneFactor, depthWrite: false }),
    lamp: mat('far:lamp', S.lampVS(SKY), S.lampFS, null, { transparent: true, blending: THREE.CustomBlending, blendSrc: THREE.OneFactor, blendDst: THREE.OneFactor, blendSrcAlpha: THREE.ZeroFactor, blendDstAlpha: THREE.OneFactor, depthWrite: false }) };
  const parts = []; // { mesh, kind }
  function add(kind, geo, Cls = THREE.Mesh, bounds) {
    const m = new Cls(geo, K[kind].main); m.name = 'far:' + kind; m.matrixAutoUpdate = false; m.layers.set(LAYER.OPAQUE); m.userData = { depthMaterial: K[kind].depth || null, shadowMaterial: null, far: true }; if (bounds) m.userData.bounds = bounds; m.frustumCulled = true; group.add(m); parts.push({ mesh: m, kind }); return m;
  }

  // --- terrain: six sectors that share their vertices
  { const n = D.ter_p.length / 3, p = new Float32Array(n * 3), w = new Int8Array(n * 4); for (let i = 0; i < n; i++) { p[i * 3] = D.ter_p[i * 3]; p[i * 3 + 1] = D.ter_p[i * 3 + 2]; p[i * 3 + 2] = -D.ter_p[i * 3 + 1]; w[i * 4] = D.ter_n[i * 4]; w[i * 4 + 1] = D.ter_n[i * 4 + 2]; w[i * 4 + 2] = -D.ter_n[i * 4 + 1]; }
    const P = new THREE.BufferAttribute(p, 3), W = new THREE.BufferAttribute(w, 4, true); for (let s = 0; s < 6; s++) { const I = D.ter_i.subarray(D.ter_s[s] * 3, D.ter_s[s + 1] * 3), g = new THREE.BufferGeometry(), box = new THREE.Box3(), v = new THREE.Vector3(); if (!I.length) continue; g.setAttribute('position', P); g.setAttribute('normal', W); g.setIndex(new THREE.BufferAttribute(I, 1)); for (const k of I) box.expandByPoint(v.fromArray(p, k * 3)); g.boundingSphere = box.getBoundingSphere(new THREE.Sphere()); add('ter', g, THREE.Mesh, g.boundingSphere); } }
  // --- houses
  for (const g of cityGeometry(D, { sectors: 6, detail: q.far < 1 ? 700 : 1500 })) add('city', g, THREE.Mesh, g.boundingSphere);
  // --- trees: six sectors of cards, near ones first
  { const n = D.tree.length / 4, L = Array.from({ length: 6 }, () => []); for (let i = 0; i < n; i++) { const x = D.tree[i * 4] - 35, y = D.tree[i * 4 + 1] - 14; L[Math.floor(((Math.atan2(y, x) + 2 * Math.PI) % (2 * Math.PI)) / (Math.PI / 3)) % 6].push(i); }
    const quad = new Float32Array([-1, 0, 0, 1, 0, 0, 1, 1, 0, -1, 1, 0]);
    for (const l of L) { if (!l.length) continue; const m = q.far < 1 ? Math.ceil(l.length * .6) : l.length, a = new Float32Array(m * 4), b = new Uint8Array(m * 4), box = new THREE.Box3(), v = new THREE.Vector3(); for (let k = 0; k < m; k++) { const i = l[k]; a.set(D.tree.subarray(i * 4, i * 4 + 4), k * 4); b.set(D.tree_a.subarray(i * 4, i * 4 + 4), k * 4); box.expandByPoint(v.set(a[k * 4], a[k * 4 + 2], -a[k * 4 + 1])); }
      const g = new THREE.InstancedBufferGeometry(); g.setAttribute('position', new THREE.BufferAttribute(quad, 3)); g.setIndex([0, 1, 2, 0, 2, 3]); g.setAttribute('aT', new THREE.InstancedBufferAttribute(a, 4)); g.setAttribute('aA', new THREE.InstancedBufferAttribute(b, 4, true)); g.instanceCount = m; const s = box.getBoundingSphere(new THREE.Sphere()); s.radius += 25; g.boundingSphere = s; add('tree', g, THREE.Mesh, s); } }
  // --- landmarks (same shader as the houses, plain surfaces)
  if (D.mk_p) { const n = D.mk_p.length / 3, p = new Float32Array(n * 3), w = new Int8Array(n * 4), st = new Uint8Array(n * 4); for (let i = 0; i < n; i++) { p[i * 3] = D.mk_p[i * 3]; p[i * 3 + 1] = D.mk_p[i * 3 + 2]; p[i * 3 + 2] = -D.mk_p[i * 3 + 1]; w[i * 4] = D.mk_n[i * 4]; w[i * 4 + 1] = D.mk_n[i * 4 + 2]; w[i * 4 + 2] = -D.mk_n[i * 4 + 1]; st[i * 4 + 3] = 1; }
    const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.BufferAttribute(p, 3)); g.setAttribute('aN', new THREE.BufferAttribute(w, 4, true)); g.setAttribute('aC', new THREE.BufferAttribute(D.mk_c, 4, true)); g.setAttribute('aS', new THREE.BufferAttribute(st, 4, true)); g.setAttribute('aUV', new THREE.BufferAttribute(new Float32Array(n * 2), 2)); g.setIndex(new THREE.BufferAttribute(D.mk_i, 1)); g.computeBoundingSphere(); add('city', g, THREE.Mesh, g.boundingSphere).name = 'far:marks'; }
  // --- cables, masts, posts
  if (D.mk_w) { const n = D.mk_w.length / 7, b = new THREE.InstancedInterleavedBuffer(D.mk_w, 7), g = new THREE.InstancedBufferGeometry(); g.setAttribute('position', new THREE.BufferAttribute(new Float32Array([0, -1, 0, 1, -1, 0, 1, 1, 0, 0, 1, 0]), 3)); g.setIndex([0, 1, 2, 0, 2, 3]); g.setAttribute('aA', new THREE.InterleavedBufferAttribute(b, 3, 0)); g.setAttribute('aB', new THREE.InterleavedBufferAttribute(b, 3, 3)); g.setAttribute('aW', new THREE.InterleavedBufferAttribute(b, 1, 6)); g.setAttribute('aC', new THREE.InstancedBufferAttribute(D.mk_wc, 4, true)); g.instanceCount = n; g.boundingSphere = new THREE.Sphere(new THREE.Vector3(), 2e4); const m = add('wire', g); m.frustumCulled = false; m.renderOrder = 3; }
  // --- vehicles: parked ones in two halves of the view, moving ones as a function of time
  let traffic = null, moving = null;
  if (D.mk_car) { const n = D.mk_car.length / 4, L = [[], []]; for (let i = 0; i < n; i++) L[D.mk_car[i * 4 + 1] < 14 ? 0 : 1].push(i); for (const l of L) { const m = Math.ceil(l.length * (q.far < 1 ? .5 : 1)); if (!m) continue; const a = new Float32Array(m * 4), b = new Uint8Array(m * 4), box = new THREE.Box3(), v = new THREE.Vector3(); for (let k = 0; k < m; k++) { a.set(D.mk_car.subarray(l[k] * 4, l[k] * 4 + 4), k * 4); b.set(D.mk_car_a.subarray(l[k] * 4, l[k] * 4 + 4), k * 4); box.expandByPoint(v.set(a[k * 4], a[k * 4 + 2], -a[k * 4 + 1])); } const g = vehicles(a, b), s = box.getBoundingSphere(new THREE.Sphere()); s.radius += 8; g.boundingSphere = s; add('car', g, THREE.Mesh, s).name = 'far:parked'; } }
  if (D.mk_lane) { traffic = createTraffic(D.mk_lane, D.mk_lane_s, D.mk_lane_i, q.far < 1 ? .6 : 1); const g = vehicles(traffic.place, traffic.look, THREE.DynamicDrawUsage); g.boundingSphere = new THREE.Sphere(new THREE.Vector3(35, 20, -14), 4000); moving = add('car', g, THREE.Mesh, g.boundingSphere); moving.name = 'far:traffic'; moving.frustumCulled = false; moving.userData.dynamic = true; const z = new THREE.ShaderMaterial({ name: 'far:car-z', glslVersion: THREE.GLSL3, vertexShader: S.carVS, fragmentShader: S.carDepthFS, uniforms: { ...U, uMove: { value: 1 } }, toneMapped: false }); mats.push(z); moving.userData.depthMaterial = z; }
  // --- light of the towns over the horizon
  { const A = 48, E = [-.04, 0, .03, .07, .14, .26, .52], p = [], ix = []; for (const e of E) for (let i = 0; i <= A; i++) { const a = i / A * 2 * Math.PI, c = Math.sqrt(1 - e * e); p.push(Math.cos(a) * c, e, Math.sin(a) * c); } for (let j = 0; j < E.length - 1; j++) for (let i = 0; i < A; i++) { const a = j * (A + 1) + i, b = a + A + 1; ix.push(a, a + 1, b + 1, a, b + 1, b); }
    const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.BufferAttribute(new Float32Array(p), 3)); g.setIndex(ix); g.boundingSphere = new THREE.Sphere(new THREE.Vector3(), 6e4); const m = add('glow', g); m.frustumCulled = false; m.renderOrder = 1; }
  // --- lamps: streets, plants, warning lights, and the lights of the moving vehicles at the end of the list
  { const n0 = D.lamp.length / 4, n1 = D.mk_l ? D.mk_l.length / 4 : 0, n2 = traffic ? traffic.n : 0, n = n0 + n1 + n2, a = new Float32Array(n * 4), c = new Uint8Array(n * 4), h = new Float32Array(n * 3); a.set(D.lamp); if (n1) { a.set(D.mk_l, n0 * 4); c.set(D.mk_lc, n0 * 4); } for (let i = 0; i < n0; i++) c.set((i * 7919) % 100 < 45 ? [255, 236, 205, 1] : [255, 190, 118, 1], i * 4); for (let i = n0 + n1; i < n; i++) { c[i * 4 + 3] = 3; a[i * 4 + 3] = 1; }
    const g = new THREE.BufferGeometry(), A = new THREE.BufferAttribute(a, 4), H = new THREE.BufferAttribute(h, 3); A.setUsage(THREE.DynamicDrawUsage); H.setUsage(THREE.DynamicDrawUsage); g.setAttribute('position', new THREE.BufferAttribute(new Float32Array(n * 3), 3)); g.setAttribute('aL', A); g.setAttribute('aC', new THREE.BufferAttribute(c, 4, true)); g.setAttribute('aH', H); g.boundingSphere = new THREE.Sphere(new THREE.Vector3(), 2e4); const m = add('lamp', g, THREE.Points); m.frustumCulled = false; m.renderOrder = 5;
    if (traffic) traffic.lights = () => { const o = n0 + n1; for (let j = 0; j < n2; j++) { a[(o + j) * 4] = traffic.place[j * 4]; a[(o + j) * 4 + 1] = traffic.place[j * 4 + 1]; a[(o + j) * 4 + 2] = traffic.place[j * 4 + 2] + .7; h.set(traffic.head.subarray(j * 3, j * 3 + 3), (o + j) * 3); } A.clearUpdateRanges(); A.addUpdateRange(o * 4, n2 * 4); A.needsUpdate = true; H.clearUpdateRanges(); H.addUpdateRange(o * 3, n2 * 3); H.needsUpdate = true; }; }
  for (const p of parts) for (const a of Object.values(p.mesh.geometry.attributes)) disposables.push(p.mesh.geometry);

  // --- what throws shadows on the open country
  for (const p of parts) if (p.kind === 'city') shade.add('solid', p.mesh.geometry); else if (p.kind === 'tree') shade.add('tree', p.mesh.geometry);
  if (D.shade_p) for (const g of cityGeometry({ city_p: D.shade_p, city_s: D.shade_s, city_r: D.shade_r, city_c: new Uint8Array((D.shade_s.length - 1) * 6) }, { sectors: 1, detail: 0 })) { shade.add('solid', g); disposables.push(g); }

  // --- ground heights for the navigation (z in the building frame; the hero ground knows its own)
  const N = 257, cell = (k, u, v) => { const i = Math.min(N - 2, Math.floor(u)), j = Math.min(N - 2, Math.floor(v)), a = u - i, b = v - j, o = k * N * N + j * N + i, H = D.hgt; return ((H[o] * (1 - a) + H[o + 1] * a) * (1 - b) + (H[o + N] * (1 - a) + H[o + N + 1] * a) * b) / 10; };
  const height = (x, y) => { if (!D.hgt) return null; for (const [k, h] of [[0, 512], [1, 6144]]) { const u = (x - 40 + h) / (2 * h) * (N - 1), v = (y - 17.5 + h) / (2 * h) * (N - 1); if (u >= 0 && v >= 0 && u <= N - 1 && v <= N - 1) return cell(k, u, v); } return null; };

  // ---------------------------------------------------------------- skyline
  const HZ = D.horizon, horizon = b => { const x = ((b % 360 + 360) % 360) / 360 * HZ.length, i = Math.floor(x), f = x - i; return HZ[i % HZ.length] * (1 - f) + HZ[(i + 1) % HZ.length] * f; }; ctx.sky?.setHorizon?.(horizon);

  // ---------------------------------------------------------------- pictures for mirrors: the cube of the sky module and a sharp band around the horizon
  const inner = new THREE.Scene(); inner.matrixWorldAutoUpdate = false; const twins = parts.filter(p => p.kind !== 'wire' && p.kind !== 'car').map(p => { const m = new p.mesh.constructor(p.mesh.geometry, K[p.kind].cube); m.matrixAutoUpdate = false; m.frustumCulled = p.kind !== 'lamp' && p.kind !== 'glow'; m.renderOrder = p.kind === 'lamp' ? 9 : p.kind === 'glow' ? 8 : 0; inner.add(m); return { mesh: m, kind: p.kind }; });
  let panoRT = null, panoDirty = true, panoAge = 0, sig = ''; const flat = new THREE.OrthographicCamera(-1, 1, 1, -1, -1, 1), size = q.far < 1 ? [2048, 256] : [4096, 512];
  const lit = parts.filter(p => p.kind === 'lamp' || p.kind === 'glow').map(p => p.mesh), only = kinds => { for (const t of twins) t.mesh.visible = kinds.includes(t.kind) && (U.uFarT.value.w > .01 || t.kind !== 'lamp' && t.kind !== 'glow'); }, use = k => { for (const t of twins) t.mesh.material = K[t.kind][k]; };
  const offEnv = ctx.sky?.onEnv?.(({ renderer: r, camera }) => { if (params?.get?.('cube') === '0') return; light(); use('cube'); only(['ter', 'city', 'tree', 'glow', 'lamp']); CU.uLod.value = 1; r.render(inner, camera); });
  function drawPano() {
    panoRT ??= new THREE.WebGLRenderTarget(size[0], size[1], { type: THREE.HalfFloatType, format: THREE.RGBAFormat, minFilter: THREE.LinearFilter, magFilter: THREE.LinearFilter, depthBuffer: true, stencilBuffer: false, generateMipmaps: false }); panoRT.texture.wrapS = THREE.RepeatWrapping;
    const rt = renderer.getRenderTarget(), ac = renderer.autoClear, cc = renderer.getClearColor(new THREE.Color()), ca = renderer.getClearAlpha(), cp = G.uCamPos.value.clone(), pa = G.uPixelAngle.value; renderer.autoClear = false; G.uCamPos.value.copy(U.uFarEye.value); G.uPixelAngle.value = 2 * Math.PI / size[0]; use('pano'); only(['ter', 'city', 'tree', 'glow', 'lamp']); for (const t of twins) t.mesh.frustumCulled = false;
    for (let k = 0; k < 2; k++) { panoRT.viewport.set(k * size[0] / 2, 0, size[0] / 2, size[1]); panoRT.scissor.copy(panoRT.viewport); panoRT.scissorTest = true; renderer.setRenderTarget(panoRT); renderer.setClearColor(0, 0); renderer.clear(); PU.uPano.value.y = -Math.PI / 2 + k * Math.PI; renderer.render(inner, flat); }
    for (const t of twins) t.mesh.frustumCulled = t.kind !== 'lamp' && t.kind !== 'glow'; G.uCamPos.value.copy(cp); G.uPixelAngle.value = pa; renderer.autoClear = ac; renderer.setClearColor(cc, ca); renderer.setRenderTarget(rt); G.uFarPano.value = panoRT.texture; panoDirty = false; panoAge = 0;
  }

  // ---------------------------------------------------------------- per frame
  const last = new THREE.Vector4();
  function light() {
    const st = ctx.sky?.state, t = isFinite(st?.time) ? st.time : ctx.store?.get?.('time') ?? 12, L = G.uLampB.value.x, sun = !st || !(st.elevation <= -1); let E = G.uSunE.value;
    if (sun && ctx.sky?.sunAt) { const e = ctx.sky.sunAt(t).E; U.uFarSun.value.set(e[0], e[1], e[2]).multiplyScalar(st.sunVisible ?? 1); } else U.uFarSun.value.copy(E);
    U.uFarT.value.set(t, sun ? 1 : 0, homes(t, smooth(.02, .6, L)), L); for (const m of lit) m.visible = L > .01;
    { const c = G.uSkySH.value, e = k => Math.max(0, c[0].getComponent(k) + c[1].getComponent(k) - c[6].getComponent(k) - c[8].getComponent(k)), Y = .2126 * e(0) + .7152 * e(1) + .0722 * e(2); U.uGlow.value.set(1, .60, .33).multiplyScalar(L * (GLOW[0] * Y / Math.PI + GLOW[1])); } // follows the sky, so that it stays a hint in the blue hour and carries the horizon at night if (params?.get?.('farshadow') !== '0') shade.update(ctx.deterministic ? 1e-4 : q.far < 1 ? .015 : .004);
  }
  function update(dt = 0) {
    light(); U.uSize.value = Math.max(2.6, 2.6 * G.uResolution.value.y / 1080); const s = [U.uFarT.value.x.toFixed(3), U.uFarT.value.w.toFixed(2), U.uFarSun.value.x.toFixed(2), ctx.store?.get?.('weather')].join(); panoAge += dt; if (s !== sig) { sig = s; panoDirty = true; }
    if (panoDirty && ctx.sky && (ctx.deterministic || panoAge > .2) && params?.get?.('pano') !== '0') drawPano();
    if (traffic) { traffic.update(G.uTime.value); moving.geometry.attributes.aP.needsUpdate = true; if (U.uFarT.value.w > .01) traffic.lights(); }
  }
  light(); ctx.sky?.invalidateEnv?.();
  return { group, update, resize() {}, horizon, height, shadowScene: shade.scene, uniforms: U, materials: K, pano: () => panoRT, data: D, stats: () => Object.fromEntries(parts.map((p, i) => [p.kind + i, (p.mesh.geometry.index?.count || 0) / 3 * (p.mesh.geometry.instanceCount && isFinite(p.mesh.geometry.instanceCount) ? p.mesh.geometry.instanceCount : 1)])),
    dispose() { offEnv?.(); shade.dispose(); panoRT?.dispose(); mats.forEach(m => m.dispose()); disposables.forEach(d => d.dispose()); group.removeFromParent(); } };
}
