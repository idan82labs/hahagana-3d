// GPU instancing of furniture, plants, vehicles, street furniture. All assets of one shading class live in ONE growing vertex/index buffer and are
// drawn with a single instanced multi-draw call (WEBGL_multi_draw); without the extension every (asset, LOD) is one instanced draw.
// CPU side: typed arrays, frustum + size culling, LOD choice with dithered cross-fade, office/level visibility. No allocation per frame.
//
//   create(ctx) -> { group, add, remove, setVisible, setLevelVisible, update, stats }
//   add({ asset, items, office = 0, level = null, cast = true, inside, visible = true }) -> handle { ready: Promise, setVisible(b, { light = false }), remove() }; light: true keeps the lamps of hidden items in the light maps
//     asset  'assets/plants/olive_a.glb' or a catalogue id ('chair_task'); null = every item brings its own `id` (layout items)
//     items  [x, y, z, rotDeg, scale = 1, variant = 0] (B frame, z above the floor of `level`, absolute without level) or { id, p:[x,y], rot, z, wd:[w,d], v, s }
//     office offices.json index: palette, lamp dimmer, highlight, hidden (materials.setOffice)
import * as THREE from 'three';
import { G, LAYER } from './globals.js';
import { mergeParts, floats } from './mat_geometry.js';
import { topStamp } from './mat_maps.js';

const LOD_F = [.13, .034, .0045], BAND = .08, LW = 1024, BEHIND_GLASS = { ultra: 1 / .45, high: 1 / .45, medium: 1 / .3, low: 1 / .2 };   // projected radius / half screen height below which the next LOD (or nothing) is used
const ATTR = { position: ['FLOAT', 3, 4, false, 12], normal: ['SHORT', 4, 2, true, 8], uv: ['FLOAT', 2, 4, false, 8], aMat: ['UNSIGNED_SHORT', 2, 2, false, 4], color: ['UNSIGNED_BYTE', 4, 1, true, 4], aWind: ['UNSIGNED_BYTE', 4, 1, true, 4] };

export async function create(ctx) {
  const { renderer, assets, materials } = ctx, gl = renderer.getContext(), M = materials, group = new THREE.Group(); group.name = 'instances'; group.matrixAutoUpdate = false;
  const md = ctx.params?.get('md') === '0' ? null : renderer.extensions.get('WEBGL_multi_draw');
  if (md && !md.__instanced) { // three.js only issues non-instanced multi-draws: reroute ours to the instanced entry point
    const base = md.multiDrawElementsWEBGL; md.__instanced = true;
    md.multiDrawElementsWEBGL = (mode, counts, co, type, starts, so, n) => { const inst = counts.__instances; if (!inst) return base.call(md, mode, counts, co, type, starts, so, n); md.multiDrawElementsInstancedWEBGL(mode, counts, 0, type, starts, 0, inst, 0, n); let t = 0; for (let i = 0; i < n; i++) t += counts[i] * (inst[i] - 1); renderer.info.render.triangles += t / 3; };
  }
  const catalogue = await assets.jsonOpt('data/furniture.json', {}) || {};

  // ================================================================ GPU tables
  const raw = (internal, fmt, type) => { // integer / float table uploaded row-wise with raw GL (three.js re-uploads whole textures)
    const ext = new THREE.ExternalTexture(null), t = { ext, tex: null, w: 0, h: 0, set(arr, w, rows) { const S = renderer.state; S.activeTexture(gl.TEXTURE0); if (!t.tex || rows > t.h || w !== t.w) { if (t.tex) gl.deleteTexture(t.tex); t.tex = gl.createTexture(); t.w = w; t.h = Math.max(4, Math.ceil(rows * 1.5)); S.bindTexture(gl.TEXTURE_2D, t.tex); gl.texStorage2D(gl.TEXTURE_2D, 1, internal, t.w, t.h); for (const k of [gl.TEXTURE_MIN_FILTER, gl.TEXTURE_MAG_FILTER]) gl.texParameteri(gl.TEXTURE_2D, k, gl.NEAREST); for (const k of [gl.TEXTURE_WRAP_S, gl.TEXTURE_WRAP_T]) gl.texParameteri(gl.TEXTURE_2D, k, gl.CLAMP_TO_EDGE); ext.sourceTexture = t.tex; } else S.bindTexture(gl.TEXTURE_2D, t.tex);
      renderer.state.pixelStorei(gl.UNPACK_FLIP_Y_WEBGL, false); renderer.state.pixelStorei(gl.UNPACK_PREMULTIPLY_ALPHA_WEBGL, false); renderer.state.pixelStorei(gl.UNPACK_ALIGNMENT, 4); if (rows) gl.texSubImage2D(gl.TEXTURE_2D, 0, 0, 0, w, rows, fmt, type, arr); } }; return t; };
  const instTex = raw(gl.RGBA32F, gl.RGBA, gl.FLOAT);
  /** one set of draw lists: the view, or a shadow cascade */
  const makeLists = () => ({ list: raw(gl.R32UI, gl.RED_INTEGER, gl.UNSIGNED_INT), draw: raw(gl.RGBA32F, gl.RGBA, gl.FLOAT), ids: new Uint32Array(LW * 4), table: new Float32Array(LW * 4 * 2), draws: 0 });
  const VIEW = makeLists(), CAST = makeLists();

  // ================================================================ pages: one growing buffer per shading class
  const pages = new Map();
  function page(kind, two) {
    const key = kind + (two ? '|2' : ''); if (pages.has(key)) return pages.get(key);
    const leaf = kind.startsWith('leaf:') ? kind.slice(5) : undefined, wind = kind === 'plant' || leaf !== undefined, glass = kind === 'glass', names = Object.keys(ATTR).filter(n => n !== 'aWind' || wind), p = { key, kind, names, nv: 0, ni: 0, capV: 0, capI: 0, buf: {}, view: null, cast: null };
    const mat = (pass, L) => { const uniforms = { uInstTex: { value: instTex.ext }, uListTex: { value: L.list.ext }, uDrawTex: { value: L.draw.ext }, uDrawBase: { value: 0 } }, v = { pass, instanced: true, multiDraw: !!md, wind, atlas: leaf, interior: pass === 'main', volume: pass === 'main' && !leaf && !!M.bake.manifest?.volume, twoSided: two, key: `inst:${key}:${L === VIEW ? 'v' : 's'}`, uniforms }; return glass ? M.glassMaterial(v) : M.uber(v); };
    const geometry = new THREE.BufferGeometry(); geometry.boundingSphere = new THREE.Sphere(new THREE.Vector3(), 1e6); p.geometry = geometry;
    const mesh = (material, shadow, name) => { // the pipeline draws it like any other mesh
      const o = { material, name, shadow, starts: new Int32Array(64), counts: new Int32Array(64), inst: new Int32Array(64), n: 0, base: 0, pool: [], mesh: null }; o.counts.__instances = o.inst;
      const setup = m => { m.frustumCulled = false; m.name = name; m.matrixAutoUpdate = false; m.layers.set(glass ? LAYER.GLASS : LAYER.OPAQUE); m.userData = { instanced: true, depthMaterial: shadow || glass ? null : p.depth, shadowMaterial: shadow ? material : null, ...(shadow ? { shadowOnly: true } : {}) }; if (glass) m.renderOrder = 10; group.add(m); return m; };
      if (md) { const m = o.mesh = setup(new THREE.Mesh(geometry, material)); m.isBatchedMesh = true; m._colorsTexture = null; m._matricesTexture = m._indirectTexture = null; m._multiDrawStarts = o.starts; m._multiDrawCounts = o.counts; m._multiDrawCount = 0; m.visible = shadow; m.onBeforeRender = (r, s, c, g, used) => { used.uniforms.uDrawBase.value = o.base; used.uniformsNeedUpdate = true; }; } // re-upload: the tables were rewritten since the last draw with this material
      o.setup = setup; return o; };
    if (!glass) p.depth = mat('depth', VIEW); p.view = mesh(mat('main', VIEW), false, 'inst:' + key); if (!glass) p.cast = mesh(mat('shadow', CAST), true, 'inst:' + key + ':shadow'); pages.set(key, p); ctx.pipeline?.collect?.(); return p;
  }
  function reserve(p, dv, di) {
    const grow = (old, bytes, used, target) => { const b = gl.createBuffer(); gl.bindBuffer(gl.COPY_WRITE_BUFFER, b); gl.bufferData(gl.COPY_WRITE_BUFFER, bytes, gl.STATIC_DRAW); if (old && used) { gl.bindBuffer(gl.COPY_READ_BUFFER, old); gl.copyBufferSubData(gl.COPY_READ_BUFFER, gl.COPY_WRITE_BUFFER, 0, 0, used); gl.bindBuffer(gl.COPY_READ_BUFFER, null); } gl.bindBuffer(gl.COPY_WRITE_BUFFER, null); return b; };
    if (p.nv + dv > p.capV) { p.capV = Math.max(32768, Math.ceil((p.nv + dv) * 1.5)); for (const n of p.names) { const [t, s, es, norm, stride] = ATTR[n], old = p.buf[n], b = p.buf[n] = grow(old, p.capV * stride, p.nv * stride); if (old) gl.deleteBuffer(old); p.geometry.setAttribute(n, new THREE.GLBufferAttribute(b, gl[t], s, es, p.capV, norm)); } }
    if (p.ni + di > p.capI) { p.capI = Math.max(98304, Math.ceil((p.ni + di) * 1.5)); const old = p.buf.index; // an ELEMENT_ARRAY buffer may only be bound to element or copy targets: create it there first
      const b = gl.createBuffer(); gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, b); gl.bufferData(gl.ELEMENT_ARRAY_BUFFER, p.capI * 4, gl.STATIC_DRAW); if (old) { gl.bindBuffer(gl.COPY_READ_BUFFER, old); gl.copyBufferSubData(gl.COPY_READ_BUFFER, gl.ELEMENT_ARRAY_BUFFER, 0, 0, p.ni * 4); gl.bindBuffer(gl.COPY_READ_BUFFER, null); gl.deleteBuffer(old); } gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, null); p.buf.index = b; p.geometry.setIndex(new THREE.GLBufferAttribute(b, gl.UNSIGNED_INT, 1, 4, p.capI)); }
  }
  function append(p, g) { // copy one merged geometry into the page; returns the index range
    const nv = g.attributes.position.count, ni = g.index.count, vao = gl.getParameter(gl.VERTEX_ARRAY_BINDING); gl.bindVertexArray(null); reserve(p, nv, ni); // an index buffer must not be touched while a VAO is bound
    for (const n of p.names) { const a = g.attributes[n], arr = n === 'aMat' ? a.data.array : a?.array, stride = ATTR[n][4]; if (!arr) continue; gl.bindBuffer(gl.ARRAY_BUFFER, p.buf[n]); gl.bufferSubData(gl.ARRAY_BUFFER, p.nv * stride, arr); } gl.bindBuffer(gl.ARRAY_BUFFER, null);
    const src = g.index.array, idx = new Uint32Array(ni); for (let i = 0; i < ni; i++) idx[i] = src[i] + p.nv; gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, p.buf.index); gl.bufferSubData(gl.ELEMENT_ARRAY_BUFFER, p.ni * 4, idx); gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, null);
    const r = { page: p, start: p.ni * 4, count: ni }; p.nv += nv; p.ni += ni; gl.bindVertexArray(vao); return r; // (renderer.resetState() would also lose the depth clear value of the reversed-z pipeline)
  }

  // ================================================================ assets
  const registry = new Map(), assetList = [];
  function asset(id) {
    const path = /[/.]/.test(id) ? id : catalogue[id]?.glb || `assets/furniture/${id}.glb`; if (registry.has(path)) return registry.get(path);
    const cat = catalogue[id] || Object.values(catalogue).find(c => c.glb === path) || {}, a = { index: assetList.length, path, cat, lods: [], hx: .5, hy: .5, hz: .5, cy: .5, r: 1, border: .12, stretch: cat.stretch || null, emit: null, low: null, plant: /plants\//.test(path) || cat.group === 'plant', state: 'loading', users: 0, tris: [] }; assetList.push(a); registry.set(path, a);
    a.ready = assets.glb(path).then(f => { build(a, f.scene); a.state = 'ready'; structure = true; }).catch(e => { a.state = 'missing'; if (!/404/.test(e?.message || '')) ctx.report?.('instancer ' + path, e); else missing.add(path); }); return a;
  }
  const missing = new Set(), _m = new THREE.Matrix4(), _c = new THREE.Color(), _p = [new THREE.Vector3(), new THREE.Vector3(), new THREE.Vector3()];
  function build(a, scene) {
    scene.updateMatrixWorld(true); const lodRoots = [], find = o => { const m = /^LOD(\d)/.exec(o.userData?.name || o.name || ''); if (m) { lodRoots[+m[1]] ??= []; lodRoots[+m[1]].push(o); } else for (const c of o.children) find(c); }; find(scene); if (!lodRoots.length) lodRoots[0] = [scene];
    const box = new THREE.Box3(), views = [], viewLod = Math.min(1, lodRoots.length - 1); a.emit = null;
    lodRoots.forEach((roots, l) => { if (!roots) return; const classes = new Map(); let tris = 0;
      for (const r of roots) { const inv = _m.copy(r.matrixWorld).invert().clone(); r.traverse(o => { if (!o.isMesh || o.userData?.rt === 'proxy') return; const mn = o.material?.name || 'default', mi = M.matIndex(mn, o.material), d = M.table.defs[mn], leaf = M.isLeaf(d), kind = M.isGlass(mn) ? 'glass' : leaf ? `leaf:${d.atlas || ''}` : a.plant || o.geometry.attributes._wind ? 'plant' : 'solid', two = !!d?.flags?.includes('two_sided') && !leaf, k = kind + (two ? '|2' : ''); M.useMaterial(mi, true);
        const root = roots.length > 1 || r !== o ? new THREE.Matrix4().multiplyMatrices(r.matrixWorld.clone().multiply(inv), o.matrixWorld) : o.matrixWorld.clone(); if (!classes.has(k)) classes.set(k, { kind, two, parts: [] }); classes.get(k).parts.push({ geometry: o.geometry, matrix: root, material: mi });
        if (l === 0 && d?.emit && ['office', 'common', 'retail', 'facade', 'street'].includes(d.emit.channel)) emitter(a, o.geometry, root, d.emit); }); }
      const lod = { ranges: [] }, low = []; for (const c of classes.values()) { const g = mergeParts(c.parts, { color: true, wind: c.kind === 'plant' || c.kind.startsWith('leaf') }); box.union(g.boundingBox); tris += g.index.count / 3; if (l === viewLod && c.kind !== 'glass') views.push([g.attributes.position.array, g.index.array]); g.userData.kind = c.kind; if (g.index.count) low.push(g); lod.ranges.push(append(page(c.kind, c.two), g)); } if (low.length) a.low = low; if (lod.ranges.length) { lod.level = l; a.lods.push(lod); a.tris.push(tris); } });
    a.hx = Math.max(Math.abs(box.min.x), Math.abs(box.max.x)); a.hz = Math.max(Math.abs(box.min.z), Math.abs(box.max.z)); a.cy = (box.min.y + box.max.y) / 2; a.hy = (box.max.y - box.min.y) / 2; a.r = Math.hypot(a.hx, a.hy, a.hz); a.border = a.cat.border ?? Math.min(.14, .3 * Math.min(a.hx, a.hz)); a.stamp = views.length && box.max.y > .16 && box.max.y < 3.2 ? topStamp(views, a.hx, a.hz) : null;
    scene.traverse(o => { if (o.isMesh) { o.geometry.dispose(); o.geometry.attributes = {}; o.geometry.index = null; } }); scene.clear(); // stamp: what the floor below sees of it (trees: only their real shadow)
  }
  /** total lamp flux of an asset (pendants, floor lamps): feeds the ceiling / street lamp maps */
  function emitter(a, g, matrix, e) {
    const P = floats(g.attributes.position, 3), I = g.index?.array, n = I ? I.length : P.length / 3; let A = 0, y = 0; for (let i = 0; i < n; i += 3) { for (let k = 0; k < 3; k++) _p[k].fromArray(P, (I ? I[i + k] : i + k) * 3).applyMatrix4(matrix); const s = _p[1].clone().sub(_p[0]).cross(_p[2].clone().sub(_p[0])).length() * .5; A += s; y += s * (_p[0].y + _p[1].y + _p[2].y) / 3; }
    _c.set(e.color || '#fff'); a.emit ??= { rgb: [0, 0, 0], y: 0, w: 0, channel: e.channel }; const q = A * (e.knits || 0) * .45; a.emit.rgb[0] += _c.r * q; a.emit.rgb[1] += _c.g * q; a.emit.rgb[2] += _c.b * q; a.emit.y += y; a.emit.w += A; // 45 % of a lamp's surface light goes down
  }

  // ================================================================ instances
  const handles = new Set(); let version = 0, structure = false, N = 0, cap = 0, X, Y, Z, R, S, LV, AS, FL, LODM, EG, RH, TOP, BOT, HD = [], DATA, forceView = true; const FLG = { CAST: 1, INSIDE: 2, PLANT: 4 };
  const levelMask = new Uint8Array(13).fill(1), seedOf = (x, y, i) => { let h = Math.imul((x * 1000) | 0, 73856093) ^ Math.imul((y * 1000) | 0, 19349663) ^ Math.imul(i + 1, 83492791); h ^= h >>> 13; h = Math.imul(h, 1540483477); h ^= h >>> 15; return (h >>> 0) / 4294967296; };
  function add({ asset: id = null, items = [], office = 0, level = null, cast = true, inside, visible = true, group: tag = null }) {
    const h = { id, office, level: M.levelIndex(level), cast, inside, visible, tag, parts: new Map(), lamps: false, light: false, alive: true, count: items.length, setVisible(v, o) { const light = !v && !!o?.light; if (h.visible !== v || h.light !== light) { h.visible = v; h.light = light; structure = true; } }, remove() { remove(h); } };
    items.forEach((it, i) => { const arr = Array.isArray(it), key = arr ? id : it.id || id; if (!key) return; const a = asset(key); if (!h.parts.has(a)) { h.parts.set(a, []); a.users++; } h.parts.get(a).push(arr ? [it[0], it[1], it[2] || 0, it[3] || 0, it[4] || 1, it[5] || 0, null, i] : [it.p[0], it.p[1], it.z || 0, it.rot || 0, it.s || 1, it.v || 0, it.wd || null, i]); });
    handles.add(h); structure = true; h.ready = Promise.all([...h.parts.keys()].map(a => a.ready)).then(() => h); return h;
  }
  function remove(h) { if (!handles.delete(h)) return; lampsOf(h, -1); h.alive = false; for (const a of h.parts.keys()) a.users--; structure = true; }
  const setVisible = (h, v, o) => h.setVisible(v, o), setLevelVisible = (l, v) => { const i = M.levelIndex(l); if (i >= 0 && levelMask[i] !== +v) { levelMask[i] = +v; forceView = true; version++; ctx.pipeline?.invalidateShadows?.(); } };
  function lampsOf(h, sign) {
    if ((sign > 0) === h.lamps) return; h.lamps = sign > 0; for (const [a, list] of h.parts) { if (!a.emit) continue; for (const [x, y, z, , s] of list) { const e = a.emit, hgt = e.y / Math.max(e.w, 1e-6) * s + z; if (h.level >= 0 && e.channel !== 'street') M.light.addLamp(h.level, x, y, hgt, e.rgb.map(v => v * s * s * sign)); else if (h.level < 0) M.light.addStreetLamps([{ x, y: hgt, z: -y, ground: z, cd: Math.max(...e.rgb) * s * s }], sign); } }
  }
  /** shortest way (m) from a thing to the glass line of its floor */
  const toGlass = (lv, x, y) => { const p = M.light.outlines[lv]; let d = 1e9; for (let i = 0, j = p.length - 1; i < p.length; j = i++) { const ax = p[j][0] - x, ay = p[j][1] - y, ux = p[i][0] - p[j][0], uy = p[i][1] - p[j][1], t = Math.min(1, Math.max(0, -(ax * ux + ay * uy) / Math.max(ux * ux + uy * uy, 1e-9))); d = Math.min(d, Math.hypot(ax + ux * t, ay + uy * t)); } return Math.max(d - .2, 0); };
  function rebuild() { // structure changed: rewrite the instance table (a few ms for 10 000 instances, only when layouts change)
    structure = false; version++; let n = 0; for (const h of handles) for (const [a, l] of h.parts) if (a.state === 'ready') n += l.length;
    if (n > cap) { cap = Math.ceil(n * 1.4) + 256; X = new Float32Array(cap); Y = new Float32Array(cap); Z = new Float32Array(cap); R = new Float32Array(cap); S = new Float32Array(cap); LV = new Int8Array(cap); AS = new Uint16Array(cap); FL = new Uint8Array(cap); LODM = new Uint8Array(cap); EG = new Float32Array(cap); RH = new Float32Array(cap); TOP = new Float32Array(cap); BOT = new Float32Array(cap); DATA = new Float32Array(Math.ceil(cap * 3 / LW) * LW * 4); }
    n = 0; for (const h of handles) { let all = true; for (const [a, list] of h.parts) {
      if (a.state !== 'ready') { all &&= a.state === 'missing'; continue; } if (!h.visible) continue;
      for (const it of list) {
        const [x, y, z, rot, s, variant, wd, k] = it, lv = h.level, inside = h.inside ?? (it[8] ??= lv >= 0 && M.light.inside(lv, x, y)), o = n * 12, seed = seedOf(x, y, k); let sc = s, dx = 0, dz = 0;
        if (wd) { const w = wd[0] / s, d = wd[1] / s, W = a.hx * 2, D = a.hz * 2; if (a.stretch) { dx = (w - W) / 2; if (a.stretch === 'wd') dz = (d - D) / 2; if (Math.abs(dx) < .004) dx = 0; if (Math.abs(dz) < .004) dz = 0; } else if (Math.abs(w / W - 1) > .06) sc *= Math.sqrt(Math.max(.4, (w / W) * (d / D))); }
        DATA[o] = x; DATA[o + 1] = z; DATA[o + 2] = -y; DATA[o + 3] = rot * Math.PI / 180; DATA[o + 4] = sc; DATA[o + 5] = dx; DATA[o + 6] = dz; DATA[o + 7] = seed; DATA[o + 8] = h.office; DATA[o + 9] = lv; DATA[o + 10] = (variant & 255) + (inside ? 256 : 0); DATA[o + 11] = 1 / sc;
        X[n] = x; Y[n] = z; Z[n] = -y; S[n] = sc; R[n] = (a.r + Math.max(dx, 0) + Math.max(dz, 0)) * sc; LV[n] = lv; AS[n] = a.index; FL[n] = (h.cast ? FLG.CAST : 0) | (inside ? FLG.INSIDE : 0) | (a.plant ? FLG.PLANT : 0);
        EG[n] = inside && lv > 0 && lv < 11 ? (it[9] ??= toGlass(lv, x, y)) : 0; RH[n] = Math.hypot(a.hx + Math.max(dx, 0), a.hz + Math.max(dz, 0)) * sc; TOP[n] = (a.cy + a.hy) * sc; BOT[n] = (a.cy - a.hy) * sc; n++; } }
      if (all && h.alive) lampsOf(h, h.visible || h.light ? 1 : -1); }
    N = n; if (n) instTex.set(DATA, LW, Math.ceil(n * 3 / LW)); forceView = true; ctx.pipeline?.invalidateShadows?.(); stampAt = performance.now() + 300; for (let i = 0; i < n; i++) stale[LV[i] < 0 ? SITE : LV[i]] = 1; for (let l = 0; l < 12; l++) if (M.uniforms.uFurnOn.value[l]) stale[l] = 1;
  }

  // ================================================================ top-view heights for the floors below (mat_maps.js), one level per frame once the layout has settled
  const SITE = M.maps.SITE, stale = new Uint8Array(12); let stampAt = Infinity;
  function paintHeights() {
    const l = stale.indexOf(1); if (l < 0) { stampAt = Infinity; return; } stale[l] = 0; const lv = l === SITE ? -1 : l;
    M.maps.furniture(l, put => { for (let i = 0; i < N; i++) { if (LV[i] !== lv) continue; const a = assetList[AS[i]], o = i * 12, sc = DATA[o + 4], base = lv < 0 ? 0 : DATA[o + 1]; if (a.stamp && base < 1.5) put(DATA[o], -DATA[o + 2], DATA[o + 3], (a.hx + DATA[o + 5]) * sc, (a.hz + DATA[o + 6]) * sc, a.stamp, 32, sc, base); } });
  }

  // ================================================================ culling + LOD -> draw lists
  let bucket = new Int32Array(0), offset = new Int32Array(0); const P = new Float32Array(24), stats = { instances: 0, visible: 0, draws: 0, calls: 0, cpu: 0, tris: 0, updates: 0, castCpu: 0 };
  /** test(i) -> bit mask of LODs to draw; fills L from the masks. fades = per LOD distance thresholds written for the shader */
  function fill(L, shadow, near, far) {
    const nb = assetList.length * 3; if (bucket.length < nb) { bucket = new Int32Array(nb); offset = new Int32Array(nb); } bucket.fill(0, 0, nb); let total = 0;
    for (let i = 0; i < N; i++) { const m = LODM[i]; if (!m) continue; const b = AS[i] * 3; if (m & 1) bucket[b]++; if (m & 2) bucket[b + 1]++; if (m & 4) bucket[b + 2]++; }
    for (let b = 0; b < nb; b++) { offset[b] = total; total += bucket[b]; } if (L.ids.length < total) L.ids = new Uint32Array(Math.ceil(total * 1.5 / LW) * LW);
    for (let i = 0; i < N; i++) { const m = LODM[i]; if (!m) continue; const b = AS[i] * 3; if (m & 1) L.ids[offset[b]++] = i; if (m & 2) L.ids[offset[b + 1]++] = i; if (m & 4) L.ids[offset[b + 2]++] = i; }
    let d = 0, tris = 0; for (const p of pages.values()) { const o = shadow ? p.cast : p.view; if (o) { o.n = 0; } }
    for (const p of pages.values()) { const o = shadow ? p.cast : p.view; if (!o) continue; o.base = d;
      for (const a of assetList) { if (a.state !== 'ready') continue; for (let l = 0; l < a.lods.length; l++) { const b = a.index * 3 + l, n = bucket[b]; if (!n) continue; for (const r of a.lods[l].ranges) { if (r.page !== p) continue;
        if (o.n >= o.starts.length) { const g = (A, T) => { const q = new T(A.length * 2); q.set(A); return q; }; o.starts = g(o.starts, Int32Array); o.counts = g(o.counts, Int32Array); o.inst = g(o.inst, Int32Array); o.counts.__instances = o.inst; if (o.mesh) { o.mesh._multiDrawStarts = o.starts; o.mesh._multiDrawCounts = o.counts; } }
        o.starts[o.n] = r.start; o.counts[o.n] = r.count; o.inst[o.n] = n; o.n++; tris += r.count / 3 * n; if ((d + 1) * 8 > L.table.length) { const q = new Float32Array(L.table.length * 2); q.set(L.table); L.table = q; }
        const t = d * 8, T = L.table; T[t] = offset[b] - n; T[t + 1] = near ? near(a, l) : 0; T[t + 2] = far ? far(a, l) : 0; T[t + 3] = l; T[t + 4] = a.hx; T[t + 5] = a.hz; T[t + 6] = a.border; T[t + 7] = 0; d++; } } }
      if (o.mesh) { o.mesh._multiDrawCount = o.n; const v = o.n > 0; if (!shadow && o.mesh.visible !== v) o.mesh.visible = v; } else pool(p, o); }
    if (total) L.list.set(L.ids, LW, Math.ceil(total / LW)); if (d) L.draw.set(L.table, LW, Math.ceil(d * 2 / LW)); L.draws = d; L.total = total; L.tris = tris; return d;
  }
  /** fallback without WEBGL_multi_draw: one instanced draw per range */
  function pool(p, o) {
    while (o.pool.length < o.n) { const g = new THREE.InstancedBufferGeometry(); g.boundingSphere = p.geometry.boundingSphere; const m = o.setup(new THREE.Mesh(g, o.material)); m.onBeforeRender = (r, s, c, g_, used) => { used.uniforms.uDrawBase.value = m.userData.draw; used.uniformsNeedUpdate = true; }; o.pool.push(m); ctx.pipeline?.collect?.(); }
    // casters stay visible: toggling would invalidate the cached shadows
    o.pool.forEach((m, i) => { if (o.shadow) { m.visible = true; m.geometry.instanceCount = 0; } else m.visible = i < o.n; if (i >= o.n) return; const g = m.geometry; for (const n of p.names) if (g.attributes[n] !== p.geometry.attributes[n]) g.setAttribute(n, p.geometry.attributes[n]); if (g.index !== p.geometry.index) g.setIndex(p.geometry.index); g.setDrawRange(o.starts[i] / 4, o.counts[i]); g.instanceCount = o.inst[i]; m.userData.draw = o.base + i; });
  }
  const cam = { e: new Float32Array(16), p: new Float32Array(4), q: '', open: 0 }, _vp = new THREE.Matrix4();
  let lodK = 1, tanH = 1; const dist = (l) => 1 / (LOD_F[l] * tanH * lodK), nearOf = (a, l) => (l > 0 ? a.r * dist(l - 1) : 0), farOf = (a, l) => a.r * dist(l === a.lods.length - 1 ? 2 : l);
  function cullView() {
    const c = ctx.camera, q = ctx.quality, e = c.matrixWorld.elements, lvY = M.uniforms.uLevelY.value; tanH = Math.tan(c.fov * Math.PI / 360) / (c.zoom || 1); lodK = q.lod || 1;
    _vp.multiplyMatrices(c.projectionMatrix, _im.copy(c.matrixWorld).invert()); const v = _vp.elements; for (let k = 0; k < 4; k++) { const s = k & 1 ? -1 : 1, j = k >> 1, a = v[3] + s * v[j], b = v[7] + s * v[4 + j], cc = v[11] + s * v[8 + j], d = v[15] + s * v[12 + j], n = 1 / Math.hypot(a, b, cc); P[k * 4] = a * n; P[k * 4 + 1] = b * n; P[k * 4 + 2] = cc * n; P[k * 4 + 3] = d * n; }
    const ex = e[12], ey = e[13], ez = e[14], fx = -e[8], fy = -e[9], fz = -e[10], d0 = dist(0), d1 = dist(1), d2 = dist(2), foliage = q.foliage ?? 1; let vis = 0;
    // inside the building only the floor we stand on can be seen (plus everything outside)
    let here = -1; if (autoLevel) for (let l = 0; l < 11; l++) if (ey > lvY[l] && ey < lvY[l] + (l ? 3.4 : 6.4) && M.light.inside(l, ex, -ez)) here = l;
    // upper floors seen from outside: coarser models behind the reflecting glass, nothing that the edge of the floor slab or of the slab above hides
    const far_ = M.uniforms.uLevelLod.value, dim = BEHIND_GLASS[ctx.quality.name] || 1 / .45; for (let l = 0; l < 12; l++) far_[l] = here < 0 && l > 0 && l < 11 && !(cam.open >> l & 1) ? dim : 1;
    for (let i = 0; i < N; i++) {
      LODM[i] = 0; const l = LV[i]; if (l >= 0 && !levelMask[l]) continue; if (here >= 0 && l !== here && (FL[i] & 2)) continue; if (foliage < 1 && (FL[i] & 4) && R[i] < 1.2 && DATA[i * 12 + 7] > foliage) continue;
      const x = X[i] - ex, y0 = Y[i] + (l >= 0 ? lvY[l] : 0), y = y0 - ey, z = Z[i] - ez, r = R[i], glass = l > 0 && FL[i] & 2 && far_[l] > 1, d = Math.sqrt(x * x + y * y + z * z), rel = (glass ? d * dim : d) / r; if (rel > d2 * (1 + BAND)) continue; if (x * fx + y * fy + z * fz < -r * 1.5) continue;
      const m = r * 1.25 + d * (.03 + spin); let ok = true; for (let k = 0; k < 16; k += 4) if (P[k] * X[i] + P[k + 1] * y0 + P[k + 2] * Z[i] + P[k + 3] < -m) { ok = false; break; } if (!ok) continue;
      if (glass) { const f = lvY[l], e = Math.max(EG[i] - RH[i], 0) / (Math.sqrt(x * x + z * z) + RH[i]), t = y0 + TOP[i], b = y0 + BOT[i]; if (ey < f ? t - (t - ey) * e < f + .05 : b + (ey - b) * e > f + 3) continue; } // where its sight line meets the facade at the earliest
      const nl = assetList[AS[i]].lods.length, ds = (glass ? d * dim : d) / (S[i] * assetList[AS[i]].r); let mask = 0; // same normalised distance as the shader
      if (nl === 1) mask = 1; else { if (ds < d0 * (1 + BAND)) mask |= 1; if (ds > d0 * (1 - BAND) && (nl === 2 || ds < d1 * (1 + BAND))) mask |= 2; if (nl > 2 && ds > d1 * (1 - BAND)) mask |= 4; } LODM[i] = mask; vis++;
    }
    fill(VIEW, false, nearOf, farOf); stats.instances = N; stats.visible = vis; stats.draws = VIEW.draws; stats.tris = Math.round(VIEW.tris); stats.updates++;
  }
  const _im = new THREE.Matrix4(); let autoLevel = true, spin = 0; // spin: wider frustum while the camera turns (navigation may move it after this module's update)
  /** caster list of one cascade: 4 side planes + size in shadow texels */
  function cullCascade({ frustum, texel, index }) {
    const t0 = performance.now(), lvY = M.uniforms.uLevelY.value; for (let i = 0; i < N; i++) {
      LODM[i] = 0; if (!(FL[i] & 1)) continue; const l = LV[i], r = R[i], inside = FL[i] & 2; if (l >= 0 && !levelMask[l]) continue; if (r < texel * (inside ? 7 : 2.5)) continue; const y = Y[i] + (l >= 0 ? lvY[l] : 0); let ok = true;
      for (let k = 0; k < 4; k++) { const p = frustum[k]; if (p.x * X[i] + p.y * y + p.z * Z[i] + p.w < -r * 1.25) { ok = false; break; } } if (!ok) continue; const nl = assetList[AS[i]].lods.length, big = r / texel; LODM[i] = 1 << Math.min(nl - 1, big > 220 ? 0 : big > 60 ? 1 : 2);
    }
    fill(CAST, true, null, null); stats.castCpu = performance.now() - t0;
  }
  ctx.pipeline?.addPass?.('cascade', a => { if (N) cullCascade(a); });
  function update() {
    if (structure) rebuild(); else if (performance.now() > stampAt) paintHeights(); if (!N) { for (const p of pages.values()) for (const o of [p.view, p.cast]) if (o?.mesh) { o.mesh._multiDrawCount = 0; } return; }
    const c = ctx.camera; c.updateMatrixWorld(); const e = c.matrixWorld.elements, p = c.projectionMatrix.elements, o = cam.p; let open = 0; for (let l = 0; l < 12; l++) if (M.uniforms.uLevelOpen.value[l] > .01) open |= 1 << l; let moved = forceView || cam.q !== ctx.quality.name || cam.open !== open || Math.abs(p[0] - o[0]) + Math.abs(p[5] - o[1]) + Math.abs(p[8] - o[2]) + Math.abs(p[9] - o[3]) > 1e-4; /* zoom, aspect, lens shift */ { let s = 0; for (let k = 0; k < 11; k++) s += Math.abs(e[k] - cam.e[k]); if (!moved && s < 1e-6 && spin > .02) moved = true; /* at rest again: once more without the margin */ spin = Math.min(.35, s * .6); moved ||= s > .02 || Math.hypot(e[12] - cam.e[12], e[13] - cam.e[13], e[14] - cam.e[14]) > .12; }
    if (!moved) return; const t0 = performance.now(); cam.e.set(e); o[0] = p[0]; o[1] = p[5]; o[2] = p[8]; o[3] = p[9]; cam.q = ctx.quality.name; cam.open = open; forceView = false; cullView(); stats.cpu = performance.now() - t0;
  }
  return { group, add, remove, setVisible, setLevelVisible, update, handles, assets: registry, missing, levelMask, /** goes up whenever instances or level visibility change */ get version() { return version; }, get stats() { let v = 0, b = 0; for (const p of pages.values()) { v += p.nv; b += p.capI * 4; for (const n of p.names) b += p.capV * ATTR[n][4]; } return { ...stats, multiDraw: !!md, pages: pages.size, vertices: v, bufferBytes: b, missing: missing.size }; }, set autoLevel(v) { autoLevel = v; forceView = true; }, invalidate() { forceView = true; }, pages };
}
