// GPU instancing of furniture, plants, vehicles, street furniture. All assets of one shading class live in ONE growing vertex/index buffer and are
// drawn with a single instanced multi-draw call (WEBGL_multi_draw); without the extension every (asset, LOD) is one instanced draw.
// CPU side: typed arrays, frustum + size culling, LOD choice with dithered cross-fade, office/level visibility. No allocation per frame. Rust does it (cull.js, engine/crates/status-core/
// src/instances.rs); the JavaScript here is the same thing for browsers without WebAssembly, test: src/core/test/instances.mjs. Whoever changes one changes both.
//
//   create(ctx) -> { group, add, remove, setVisible, setLevelVisible, update, stats }
//   add({ asset, items, office = 0, level = null, cast = true, inside, visible = true }) -> handle { ready: Promise, setVisible(b, { light = false }), remove() }; light: true keeps the lamps of hidden items in the light maps
//     asset  'assets/plants/olive_a.glb' or a catalogue id ('chair_task'); null = every item brings its own `id` (layout items)
//     items  [x, y, z, rotDeg, scale = 1, variant = 0] (B frame, z above the floor of `level`, absolute without level) or { id, p:[x,y], rot, z, wd:[w,d], v, s }
//            variant & 7 = car paint, variant & 8 = lights off (lamp channel `vehicle` dark for this instance: parked cars); { …, tilt: [nose up, right side up] } in degrees for things on a slope (not together with wd)
//     dynamic: true -> handle.set(i, x, y, z, rotDeg, noseUpDeg = 0, rightUpDeg = 0, variant?) moves item i, cheap enough for every frame. Moving things cast no sun shadow and are missing in the mirror and shade maps of the ground
//     office offices.json index: palette, lamp dimmer, highlight, hidden (materials.setOffice)
//   release()  phones only (ctx.quality.lean): models that no handle uses any more leave the graphics card, the next add() loads them again. There the buffers are chunks that are written once (inst_store.js), and big
//     models, vehicles, plants and everything in the street start with LOD1 (it stands in `lods` twice, so that the numbers of the levels stay as they are). `guest: true` in add(): these models come and go with a storey
import * as THREE from 'three';
import { G, LAYER } from './globals.js';
import { mergeParts, floats } from './mat_geometry.js';
import { canopyFrom, columns, shadeStamp, topStamp } from './mat_maps.js';
import { houseOf } from '../core/house.js';
import { kernel } from '../core/native.js';
import { coarse, direct, lightest, lite, tight } from '../core/quality.js';
import { free } from '../core/unpack.js';
import { helper } from '../core/native.js';
import { createCull } from './cull.js';
import { createStore } from './inst_store.js'; import { fill as buffer } from './card.js'; import { CALM, flow, idle as resting, rested, stillness } from '../core/brake.js';
import { fewer } from './thin.js';

const LOD_F = [.13, .034, .012, .0045], BAND = lite ? 0 /* phones: one level of detail per thing, chosen here, no cross-fade */ : .08, LW = 1024, ONCE = lite ? 1e9 : 40 /* m, solid things beyond it skip the prepass */, BEHIND_GLASS = { ultra: 1 / .45, high: 1 / .45, medium: 1 / .25, low: 1 / .2 }, OPEN = { ultra: 1, high: 1 / .55, medium: 1 / .55, low: 1 / .5 } /* exploded view: thousands of small things in the open */;   // projected radius / half screen height below which the next LOD (or nothing) is used
/** farthest use of LOD0, LOD1, LOD2 in metres at a field of view of 45 degrees, however big the model is, times REACH_Q. Vehicles have a fourth model (56 triangles) in assets/vehicles/far.glb */
const REACH = { plant: [38, direct && tight ? 60 : 90, direct ? lightest ? 90 : tight ? 130 : 180 : 1e9] /* phones: the trees painted on cards from there on */, vehicle: [22, 70, 150], thing: [1e9, 1e9, 1e9] }, REACH_Q = { ultra: 1.6, high: 1.25, medium: 1, low: .62 };
const SPARSE = [38, tight ? 60 : 90, 140]; /* phones: grasses with a fourth model of fewer and larger cards (build) */
const ATTR = { position: ['FLOAT', 3, 4, false, 12], normal: ['SHORT', 4, 2, true, 8], uv: ['FLOAT', 2, 4, false, 8], aMat: ['UNSIGNED_SHORT', 2, 2, direct, 4], color: ['UNSIGNED_BYTE', 4, 1, true, 4], aWind: ['UNSIGNED_BYTE', 4, 1, true, 4] };
const SLIM = { ...ATTR, normal: ['BYTE', 4, 1, true, 4], uv: ['HALF_FLOAT', 2, 2, false, 4] }; // phones: 28 instead of 36 bytes
const slim = { normal: a => { const b = new Int8Array(a.length); for (let i = 0; i < b.length; i++) b[i] = Math.round(a[i] / 258.007874); return b; }, uv: a => { const b = new Uint16Array(a.length); for (let i = 0; i < b.length; i++) b[i] = THREE.DataUtils.toHalfFloat(a[i]); return b; } };

export async function create(ctx) {
  const { renderer, assets, materials } = ctx, gl = renderer.getContext(), M = materials, house = houseOf(ctx), { ground: GROUND, last: LAST } = house.at, /** glass ends so high above a floor */ PANE = house.ceiling + .05, group = new THREE.Group(); group.name = 'instances'; group.matrixAutoUpdate = false;
  const md = ctx.params?.get('md') === '0' ? null : renderer.extensions.get('WEBGL_multi_draw');
  if (md && !md.__instanced) { // three.js only issues non-instanced multi-draws: reroute ours to the instanced entry point
    const base = md.multiDrawElementsWEBGL; md.__instanced = true;
    md.multiDrawElementsWEBGL = (mode, counts, co, type, starts, so, n) => { const inst = counts.__instances; if (!inst) return base.call(md, mode, counts, co, type, starts, so, n); md.multiDrawElementsInstancedWEBGL(mode, counts, 0, type, starts, 0, inst, 0, n); let t = 0; for (let i = 0; i < n; i++) t += counts[i] * (inst[i] - 1); renderer.info.render.triangles += t / 3; };
  }
  const native = await kernel(ctx), catalogue = Object.assign({}, ...(await Promise.all(['data/vehicles.json', 'data/furniture.json'].map(f => assets.jsonOpt(f, {})))).map(q => q || {}));

  // ================================================================ GPU tables
  const raw = (internal, fmt, type) => { // integer / float table uploaded row-wise with raw GL (three.js re-uploads whole textures)
    const ext = new THREE.ExternalTexture(null), t = { ext, tex: null, w: 0, h: 0, least: 0 /* rows that it has room for from the start */, set(arr, w, rows, from = 0, to = rows /* rows that changed */, used = w /* phones: texels of the last row that anybody reads */) { if (t.tex && rows <= t.h && w === t.w && to <= from) return; const S = renderer.state; S.activeTexture(gl.TEXTURE0); if (!t.tex || rows > t.h || w !== t.w) { if (t.tex) gl.deleteTexture(t.tex); t.tex = gl.createTexture(); t.w = w; t.h = Math.max(4, t.least, Math.ceil(rows * 1.5)); used = w; S.bindTexture(gl.TEXTURE_2D, t.tex); gl.texStorage2D(gl.TEXTURE_2D, 1, internal, t.w, t.h); for (const k of [gl.TEXTURE_MIN_FILTER, gl.TEXTURE_MAG_FILTER]) gl.texParameteri(gl.TEXTURE_2D, k, gl.NEAREST); for (const k of [gl.TEXTURE_WRAP_S, gl.TEXTURE_WRAP_T]) gl.texParameteri(gl.TEXTURE_2D, k, gl.CLAMP_TO_EDGE); ext.sourceTexture = t.tex; from = 0; to = rows; } else S.bindTexture(gl.TEXTURE_2D, t.tex);
      renderer.state.pixelStorei(gl.UNPACK_FLIP_Y_WEBGL, false); renderer.state.pixelStorei(gl.UNPACK_PREMULTIPLY_ALPHA_WEBGL, false); renderer.state.pixelStorei(gl.UNPACK_ALIGNMENT, 4); const c = fmt === gl.RED_INTEGER ? 1 : 4, n = w * c, wide = direct && to - from === 1 && to === rows ? used : w; if (rows) gl.texSubImage2D(gl.TEXTURE_2D, 0, 0, from, wide, to - from, fmt, type, lean ? arr.subarray(from * n, (to - 1) * n + wide * c) /* core/brake.js counts what is sent */ : arr, lean ? 0 : from * n); if (direct) flow.spend(((to - from - 1) * w + wide) * c * 4); } }; return t; };
  const instTex = raw(gl.RGBA32F, gl.RGBA, gl.FLOAT);
  /** phones: the table of all materials and rooms (uMatTex, materials.js) has 250 kB of floats, and while a storey arrives some rows of it change in every other picture. three.js would send all of it each time. Here, after materials.js and before anything
   *  is drawn, only the rows go over that are not what was sent last; three.js finds its texture up to date then. Whatever is changed later in the same picture goes its old way */
  const sheet = (() => {
    let seen = null, now = null, mine = -1, tex = null; const GAP = 24; return () => {
      const t = G.uMatTex.value, D = t?.image?.data; if (!D || flow.left === Infinity) return; const props = renderer.properties, p = props.get(t); if (p.__version === t.version && mine === t.version) return;
      if (!seen || p.__version !== mine || p.__webglTexture !== tex || seen.length !== D.length) { if (p.__version !== t.version) { renderer.initTexture(t); flow.spend(D.byteLength); } now = new Uint32Array(D.buffer, D.byteOffset, D.length); seen = Uint32Array.from(now); mine = t.version; tex = p.__webglTexture; return; }
      const w = t.image.width * 4, S = renderer.state, send = (a, b) => { const from = a * w, d = D.subarray(from, b * w); gl.texSubImage2D(gl.TEXTURE_2D, 0, 0, a, w / 4, b - a, gl.RGBA, gl.FLOAT, d); seen.set(now.subarray(from, b * w), from); flow.spend(d.byteLength); }; let a = -1, b = 0;
      S.activeTexture(gl.TEXTURE0); S.bindTexture(gl.TEXTURE_2D, tex); S.pixelStorei(gl.UNPACK_FLIP_Y_WEBGL, false); S.pixelStorei(gl.UNPACK_PREMULTIPLY_ALPHA_WEBGL, false); S.pixelStorei(gl.UNPACK_ALIGNMENT, 4);
      for (let i = 0; i < now.length; i++) if (now[i] !== seen[i]) { const r = i / w | 0; if (a >= 0 && r > b + GAP) { send(a, b); a = -1; } if (a < 0) a = r; b = r + 1; i = b * w - 1; } if (a >= 0) send(a, b);
      p.__version = mine = t.version; const q = props.get(t.source); if (q.__version !== undefined) q.__version = t.source.version; };
  })();
  /** one set of draw lists: the view, or a shadow cascade */
  const makeLists = () => ({ list: raw(gl.R32UI, gl.RED_INTEGER, gl.UNSIGNED_INT), draw: raw(gl.RGBA32F, gl.RGBA, gl.FLOAT), ids: new Uint32Array(LW * 4), table: new Float32Array(LW * 4 * 2), draws: 0 });
  const VIEW = makeLists(), CAST = makeLists();

  // ================================================================ pages: one growing buffer per shading class
  const pages = new Map(), lean = !!ctx.quality?.lean, layout = lean ? SLIM : ATTR; let chunks = 0;
  function page(kind, two, nv = 0, ni = 0) {
    const cls = kind + (two ? '|2' : ''); let key = cls; if (lean) key += '#' + ++chunks; else if (pages.has(key)) return pages.get(key);
    const leaf = kind.startsWith('leaf:') ? kind.slice(5) : undefined, wind = kind === 'plant' || leaf !== undefined, glass = kind === 'glass', names = Object.keys(layout).filter(n => n !== 'aWind' || wind), p = { key, cls, kind, names, nv: 0, ni: 0, capV: 0, capI: 0, size: 4 /* bytes per index */, live: null, buf: {}, view: null, cast: null, far: null, viewSets: [], castSets: [] }, plain = !glass && !wind && !two /* mesh fabric gets its holes in the prepass */ && kind !== 'vehicle' /* the resolve follows cars by what they write there */;
    if (lean) { p.capV = nv; p.capI = ni; if (nv < 65536) p.size = 2; /* 65535 itself would end a strip */
      p.place = (b, e, at) => { for (const n of names) { const [T, s, es, norm, stride] = layout[n], data = new THREE.GLBufferAttribute(b, gl[T], stride / es, es, nv); p.geometry.setAttribute(n, { isInterleavedBufferAttribute: true, name: '', data, itemSize: s, offset: at[n] / es, normalized: norm, count: nv }); } p.geometry.setIndex(new THREE.GLBufferAttribute(e, p.size > 2 ? gl.UNSIGNED_INT : gl.UNSIGNED_SHORT, 1, p.size, ni)); }; }
    const mat = (pass, L, far) => { const uniforms = { uInstTex: { value: instTex.ext }, uListTex: { value: L.list.ext }, uDrawTex: { value: L.draw.ext }, uDrawBase: { value: 0 } }, v = { pass, instanced: true, multiDraw: !!md, wind, atlas: leaf, interior: pass === 'main', volume: pass === 'main' && !!M.bake.manifest?.volume, twoSided: two, far: !!far, key: `inst:${cls}:${L === VIEW ? (far ? 'f' : 'v') : 's'}`, uniforms }; return glass ? M.glassMaterial(v) : M.uber(v); };
    const geometry = new THREE.BufferGeometry(); geometry.boundingSphere = new THREE.Sphere(new THREE.Vector3(), 1e6); p.geometry = geometry;
    const mesh = (material, shadow, name, far = false) => { // the pipeline draws it like any other mesh
      const o = { material, name, shadow, sets: far ? [4] : shadow || !lite && !glass && !two ? [0] : [0, 4], starts: new Int32Array(64), counts: new Int32Array(64), inst: new Int32Array(64), n: 0, base: 0, pool: [], mesh: null }; o.counts.__instances = o.inst;
      const setup = m => { m.frustumCulled = false; m.name = name; m.matrixAutoUpdate = false; m.layers.set(glass ? LAYER.GLASS : LAYER.OPAQUE); m.userData = { instanced: true, depthMaterial: shadow || glass || far || lite ? null : p.depth, shadowMaterial: shadow ? material : null, ...(plain && !shadow ? { prepass: false } : {}), /* when nobody reads its normals it is drawn once */ ...(shadow ? { shadowOnly: true } : { size: reach => largest(p, reach) }) }; if (glass) m.renderOrder = 10; group.add(m); return m; };
      if (md) { const m = o.mesh = setup(new THREE.Mesh(geometry, material)); m.isBatchedMesh = true; m._colorsTexture = null; m._matricesTexture = m._indirectTexture = null; m._multiDrawStarts = o.starts; m._multiDrawCounts = o.counts; m._multiDrawCount = 0; m.visible = shadow; m.onBeforeRender = (r, s, c, g, used) => { used.uniforms.uDrawBase.value = o.base; used.uniformsNeedUpdate = true; }; } // re-upload: the tables were rewritten since the last draw with this material
      o.setup = setup; return o; };
    if (!glass && !lite) p.depth = mat('depth', VIEW); p.view = mesh(mat('main', VIEW), false, 'inst:' + key); if (!glass) p.cast = mesh(mat('shadow', CAST), true, 'inst:' + key + ':shadow');
    if (!glass && !two && !lite) p.far = mesh(mat('main', VIEW, true), false, 'inst:' + key + ':far', true); // coarse models and distant things skip the prepass: nobody misses them in the ambient occlusion, their triangles are drawn once instead of twice
    p.viewSets = p.far ? [p.view, p.far] : [p.view]; p.castSets = p.cast ? [p.cast] : []; pages.set(key, p); ctx.pipeline?.collect?.(); return p;
  }
  function reserve(p, dv, di) {
    const grow = (old, bytes, used, target) => { const b = gl.createBuffer(); gl.bindBuffer(gl.COPY_WRITE_BUFFER, b); gl.bufferData(gl.COPY_WRITE_BUFFER, bytes, gl.STATIC_DRAW); if (old && used) { gl.bindBuffer(gl.COPY_READ_BUFFER, old); gl.copyBufferSubData(gl.COPY_READ_BUFFER, gl.COPY_WRITE_BUFFER, 0, 0, used); gl.bindBuffer(gl.COPY_READ_BUFFER, null); } gl.bindBuffer(gl.COPY_WRITE_BUFFER, null); return b; };
    if (p.nv + dv > p.capV) { p.capV = Math.max(32768, Math.ceil((p.nv + dv) * 1.5)); for (const n of p.names) { const [t, s, es, norm, stride] = ATTR[n], old = p.buf[n], b = p.buf[n] = grow(old, p.capV * stride, p.nv * stride); if (old) gl.deleteBuffer(old); p.geometry.setAttribute(n, new THREE.GLBufferAttribute(b, gl[t], s, es, p.capV, norm)); } }
    if (p.ni + di > p.capI) { p.capI = Math.max(98304, Math.ceil((p.ni + di) * 1.5)); const old = p.buf.index; // an ELEMENT_ARRAY buffer may only be bound to element or copy targets: create it there first
      const b = gl.createBuffer(); gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, b); gl.bufferData(gl.ELEMENT_ARRAY_BUFFER, p.capI * 4, gl.STATIC_DRAW); if (old) { gl.bindBuffer(gl.COPY_READ_BUFFER, old); gl.copyBufferSubData(gl.COPY_READ_BUFFER, gl.ELEMENT_ARRAY_BUFFER, 0, 0, p.ni * 4); gl.bindBuffer(gl.COPY_READ_BUFFER, null); gl.deleteBuffer(old); } gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, null); p.buf.index = b; p.geometry.setIndex(new THREE.GLBufferAttribute(b, gl.UNSIGNED_INT, 1, 4, p.capI)); }
  }
  function append(p, g) { // copy one merged geometry into the page; returns the index range
    const nv = g.attributes.position.count, ni = g.index.count, vao = gl.getParameter(gl.VERTEX_ARRAY_BINDING); gl.bindVertexArray(null); reserve(p, nv, ni); // an index buffer must not be touched while a VAO is bound
    const v0 = p.nv, i0 = p.ni; for (const n of p.names) { const a = g.attributes[n], arr = n === 'aMat' ? a.data.array : a?.array; if (!arr) continue; gl.bindBuffer(gl.ARRAY_BUFFER, p.buf[n]); gl.bufferSubData(gl.ARRAY_BUFFER, v0 * ATTR[n][4], arr); } gl.bindBuffer(gl.ARRAY_BUFFER, null);
    const src = g.index.array, idx = new Uint32Array(ni); for (let i = 0; i < ni; i++) idx[i] = src[i] + v0; gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, p.buf.index); gl.bufferSubData(gl.ELEMENT_ARRAY_BUFFER, i0 * 4, idx); gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, null);
    p.nv += nv; p.ni += ni; gl.bindVertexArray(vao); return { page: p, start: i0 * 4, count: ni }; // (renderer.resetState() would also lose the depth clear value of the reversed-z pipeline)
  }
  /** phones: the chunks (inst_store.js) */
  const store = lean ? createStore({ gl, layout, convert: slim, page, gone(p) { pages.delete(p.key); for (const o of [...p.viewSets, ...p.castSets]) for (const m of [o.mesh, ...o.pool]) if (m) { group.remove(m); if (m.geometry !== p.geometry) m.geometry.dispose(); } p.geometry.dispose(); ctx.pipeline?.collect?.(); } }) : null;
  /** Phones: one triangle without a size for every kind of batch that the first views show. Trees, plants and lamps arrive when they arrive, often in the middle of the first movement, and the first draw with a new program and a new form of vertices stops Safari for
   *  0.1 to 0.4 s: Metal makes its code for the chip then. These are there from the beginning, so that happens behind the loading screen. They stay: a program goes with the last thing that uses it, and would have to be made again when the next plant comes */
  if (direct && md) {
    instTex.set(new Float32Array(LW * 4), LW, 1); VIEW.list.set(VIEW.ids, LW, 1); VIEW.draw.set(VIEW.table, LW, 1); // a table that does not exist yet would be a mistake for the browser, and nothing be drawn
    for (const [kind, two] of [['solid'], ['solid', true], ['plant'], ['leaf:' /* without a picture of leaves */], ['glass']]) {
      const p = page(kind, !!two, 3, 3), at = {}, o = p.view, m = o.mesh; let bytes = 0; pages.delete(p.key); chunks--; for (const n of p.names) { at[n] = bytes; bytes += 3 * layout[n][4]; } p.place(buffer(gl, gl.ARRAY_BUFFER, bytes, []), buffer(gl, gl.ELEMENT_ARRAY_BUFFER, 3 * p.size, []), at);
      if (p.cast) group.remove(p.cast.mesh); o.counts[0] = 3; o.inst[0] = m._multiDrawCount = 1; m.name = `ahead:${kind}${two ? '|2' : ''}`; m.userData.size = () => 0; m.visible = true;
    }
  }
  const FRAME = 4e6; let drawn = 0 /* when the last picture began */, moves_ = false /* phones: the view moves, or did a moment ago */, clock = 0; /** while no pictures are drawn yet, a timer sends what has been gathered */
  const later = () => { if (!clock) clock = setTimeout(() => { clock = 0; if (performance.now() - drawn > 200) { turns.shift()?.(); store.pump(FRAME, idle(), drawn ? 900 : 1e9); } if (store.waiting || turns.length) later(); }, 40); };
  function release() {
    if (!lean) return 0; let n = 0; for (const a of assetList) if (a.state === 'ready' && a.users <= 0) { for (const r of new Set(a.lods.flatMap(l => l.ranges))) store.drop(r); a.lods = []; a.tris = []; a.finest = null; a.state = 'away'; n++; } if (n) { built++; structure = true; } return n;
  }

  // ================================================================ assets
  const registry = new Map(), assetList = [], lodErr = await assets.jsonOpt('data/lod.json', {}) || {};
  function asset(id, guest = false) {
    const path = /[/.]/.test(id) ? id : catalogue[id]?.glb || `assets/furniture/${id}.glb`; if (registry.has(path)) { const a = registry.get(path); if (a.state === 'away') { a.life = guest ? 'visit' : 'stay'; load(a); } return a; }
    const cat = catalogue[id] || Object.values(catalogue).find(c => c?.glb === path) || {}, a = { index: assetList.length, path, cat, lods: [], hx: .5, hy: .5, hz: .5, cy: .5, r: 1, border: .12, stretch: cat.stretch || null, emit: null, low: null, rows: new Set() /* its materials */, plant: /plants\/|_tree_/.test(path) || cat.group === 'plant', kind: 'thing', err: lodErr[path.replace(/^assets\/|\.glb$/g, '')] || null /* mm, data/lod.json */, state: 'loading', users: 0, tris: [], ...(lean ? { life: guest ? 'visit' : 'stay' } : {}) }; assetList.push(a); registry.set(path, a); if (a.plant) a.kind = 'plant'; else if (/vehicles\//.test(path)) a.kind = 'vehicle'; return load(a);
  }
  function load(a) {
    const { path, cat } = a; a.state = 'loading'; const far = cat.far ? farModels(cat.far.glb) : null;
    a.ready = (lean ? arrive(a, far) : Promise.all([assets.glb(path), far]).then(([f, more]) => { build(a, f.scene, more?.get(cat.far.node)); a.state = 'ready'; structure = true; built++; })).catch(e => { a.state = 'missing'; if (!/404/.test(e?.message || '')) ctx.report?.('instancer ' + path, e); else missing.add(path); }); return a;
  }
  /** phones: a file comes when its turn has come (core/gate.js) and only while somebody still wants it. Its arrays are given back as soon as the model is put together, its place in the line when the chunk with it is on the graphics card */
  let inside = 0 /* models whose turn has come and that are not put together yet */, spent = 0 /* ms, in this frame */, turn = Promise.resolve(); const turns = []; let posted = false; if (lean) helper(ctx).then(h => { posted = !h || h.mode !== 'main'; }, () => {}); // posted: the helper for the shade on the floor has copies of its own
  /** nothing else will come before what is here has gone: nobody is on the way, or there is no room for those who are */ const idle = () => inside <= (assets.gate?.blocked || 0);
  /** models are put together between two pictures, no more of them than fit into a few milliseconds */ const slot = () => (turn = turn.then(() => { if (performance.now() - drawn > 200 || spent < (direct && moves_ ? 3 : Math.min(20, Math.max(8, flow.pace * .4)) /* at rest a slow phone draws 20 pictures a second: with 8 ms in each of them the furniture came three times as late */)) return null; later(); return new Promise(ok => turns.push(ok)); }));
  async function arrive(a, far) {
    let parts, f = null, mine = 0; const turn = () => { if (a.users <= 0) return false; if (!mine) { mine = 1; inside++; } return true; }; try {
      const more = await far; a.split ??= await assets.split?.(a.path) ?? null; while (!f) try { f = await assets.glb(a.path, { whole: false, near: () => nearness(a), wanted: turn }); } catch (e) { if (!e.skipped) throw e; if (a.users <= 0) { a.state = 'away'; return; } }
      await slot(); const t0 = performance.now(); build(a, f.scene, more?.get(a.cat.far.node)); parts = [...new Set(a.lods.flatMap(l => l.ranges))]; f.spent?.(parts.reduce((s, r) => s + r.nv * 30 + r.ni * 4, 0)); spent += performance.now() - t0;
    } finally { inside -= mine; }
    later(); await Promise.all(parts.map(r => r.done)); f.done?.(); a.state = 'ready'; structure = true; built++; if (a.users <= 0) release(); // not wanted any more
  }
  // Phones: the finest level of a model (more than SIMPLE triangles) is there only while somebody is near enough to see it, all of them together FINE bytes. Until it is here LOD1 stands in its place
  const SIMPLE = 1200, FINE = 1.4e7; let looks = 0, listed = 0 /* `built` of the lists that are drawn */;
  function sharpen(now, x, y, z, here, dim) {
    if (now - looks < 400 || !LIM.length || (direct && !ctx.deterministic && !resting(ctx)) /* phones: they come and go only while the view rests */) return; looks = now; const lvY = M.uniforms.uLevelY.value; for (const a of assetList) a.close = Infinity;
    for (let i = 0; i < N; i++) { const a = assetList[AS[i]]; if (!a.finest) continue; const l = LV[i], inside = FL[i] & 2; if (l >= 0 && !levelMask[l] || here >= 0 && l !== here && inside) continue; const dx = X[i] - x, dy = Y[i] + (l >= 0 ? lvY[l] : 0) - y, dz = Z[i] - z, d = Math.sqrt(dx * dx + dy * dy + dz * dz) * (l >= 0 && inside ? dim[l] : 1) / S[i] / a.ends; if (d < a.close) a.close = d; } // 1 = the finest one ends here, in a view at rest
    let sum = 0; const list = assetList.filter(a => a.finest && a.state === 'ready'), order = a => a.close * (a.finest.state === 'none' ? 1 : .8); for (const a of list.sort((p, q) => order(p) - order(q))) { const F = a.finest, on = a.close < (F.state === 'none' ? 1.25 : 1.7) && (sum += F.bytes) <= FINE; if (on && F.state === 'none' && F.want) finest(a, F); F.want = on; if (!on && F.state === 'here') blunt(a, F); } // wanted twice in a row: not in passing
  }
  function blunt(a, F) { const old = a.lods[0]; F.state = 'none'; stats.fine--; a.lods[0] = a.lods[1]; a.tris[0] = a.tris[1]; for (const r of old.ranges) store.drop(r); built++; }
  async function finest(a, F) {
    F.state = 'loading'; let f, r, mine = 0; const off = () => !F.want || a.finest !== F, turn = () => { if (off()) return false; if (!mine) { mine = 1; inside++; } return true; }; try {
      f = await assets.glb(F.path, { whole: false, near: () => Math.min(1, a.close / 3), wanted: turn }); if (direct && !ctx.deterministic) await rested(ctx, () => !off(), false); await slot(); if (off()) { f.done?.(true); F.state = 'none'; return; }
      const t0 = performance.now(); r = build(a, f.scene, null, true); f.spent?.(F.bytes = r.lod.ranges.reduce((s, q) => s + q.nv * 30 + q.ni * 2, 0)); spent += performance.now() - t0;
    } catch (e) { F.state = e.skipped ? 'none' : 'missing'; if (!e.skipped) ctx.report?.('instancer ' + F.path, e); return; } finally { inside -= mine; }
    later(); await Promise.all(r.lod.ranges.map(q => q.done)); f.done?.(); if (off()) { for (const q of r.lod.ranges) store.drop(q); F.state = 'none'; return; } F.state = 'here'; stats.fine = (stats.fine || 0) + 1; a.lods[0] = r.lod; a.tris[0] = r.tris; built++;
  }
  /** 0 … 1: how soon a model is wanted, by its nearest place. What is behind the camera or not on show counts as further away */
  let looked = -1e9; function nearness(a) {
    const now = performance.now(); if (now - looked > 400) {
      looked = now; const c = ctx.camera.matrixWorld.elements, lvY = M.uniforms.uLevelY.value; for (const q of assetList) q.away = 1e4;
      for (const h of handles) { const y0 = h.level >= 0 ? lvY[h.level] : 0; for (const [q, list] of h.parts) if (q.state === 'loading') for (const it of list) { const x = it[0] - c[12], y = it[2] + y0 - c[13], z = -it[1] - c[14]; let d = Math.sqrt(x * x + y * y + z * z); if (x * c[8] + y * c[9] + z * c[10] > 0) d = d * 1.5 + 10; if (!h.visible) d = d * 2 + 40; if (d < q.away) q.away = d; } }
    }
    return a.away === undefined ? 1 : a.away / (a.away + 40);
  }
  const farFiles = new Map(), farModels = path => { if (!farFiles.has(path)) farFiles.set(path, assets.glb(path).then(f => { f.scene.updateMatrixWorld(true); f.done?.(true); return new Map(f.scene.children.map(o => [o.userData?.name || o.name, o])); }, () => null)); return farFiles.get(path); }; // one file with the farthest model of every vehicle
  const todo = [] /* models whose shade on the floor is still to be worked out */, path_ = a => a.path.split('/').pop(), missing = new Set(), _m = new THREE.Matrix4(), _c = new THREE.Color(), _p = [new THREE.Vector3(), new THREE.Vector3(), new THREE.Vector3()];
  function build(a, scene, farthest, only = false /* the finest level alone, for a model that stands already */) {
    scene.updateMatrixWorld(true); const lodRoots = [], find = o => { const m = /^LOD(\d)/.exec(o.userData?.name || o.name || ''); if (m) { lodRoots[+m[1]] ??= []; lodRoots[+m[1]].push(o); } else for (const c of o.children) find(c); }; find(scene); if (!lodRoots.length) lodRoots[0] = [scene]; const before = [a.lods, a.tris, a.emit]; a.lods = []; a.tris = [];
    const count = roots => { let n = 0; for (const r of roots || []) r.traverse(o => { if (o.isMesh && o.userData?.rt !== 'proxy') n += (o.geometry.index || o.geometry.attributes.position).count / 3; }); return n; }, big = roots => count(roots) > 4000, rough = coarse(a.path) && lodRoots[1] && (!lodRoots[0] /* a release keeps it in a file of its own that is not loaded then */ || a.kind !== 'thing' || !/^assets\/furniture\//.test(a.path) || big(lodRoots[0])) ? 1 : 0; // the finest level that is kept
    const later = lean && !only && !rough && lodRoots[1] && (lodRoots[0] ? count(lodRoots[0]) > SIMPLE : a.split), top = later ? 1 : rough; if (!only) a.finest = later ? { path: lodRoots[0] ? a.path : a.split, state: 'none', want: false, bytes: count(lodRoots[0]) * 36 || 6e5 } : null; // phones: the finest one comes when somebody is near
    const box = new THREE.Box3(), views = [], viewLod = Math.min(1, lodRoots.length - 1); a.emit = a.glow = null;
    const level = (roots, l) => { if (!roots) return; const classes = new Map(); let tris = 0;
      for (const r of roots) { const inv = _m.copy(r.matrixWorld).invert().clone(); r.traverse(o => { if (!o.isMesh || o.userData?.rt === 'proxy') return; const mn = o.material?.name || 'default', mi = M.matIndex(mn, o.material), d = M.table.defs[mn], leaf = M.isLeaf(d), kind = M.isGlass(mn) ? 'glass' : leaf ? `leaf:${d.atlas || ''}` : a.plant || o.geometry.attributes._wind ? 'plant' : a.kind === 'vehicle' ? 'vehicle' : 'solid', two = !!d?.flags?.includes('two_sided') && !leaf, k = kind + (two ? '|2' : ''); M.useMaterial(mi, true); a.rows.add(mi);
        const root = roots.length > 1 || r !== o ? new THREE.Matrix4().multiplyMatrices(r.matrixWorld.clone().multiply(inv), o.matrixWorld) : o.matrixWorld.clone(); if (!classes.has(k)) classes.set(k, { kind, two, parts: [] }); classes.get(k).parts.push({ geometry: o.geometry, matrix: root, material: mi });
        if (l === top && !lean && DOOR.test(path_(a)) && METAL.test(mn)) grip(a, o.geometry, root);
        if (l === top && !lean && d?.emit) (a.glow ??= []).push({ position: o.geometry.attributes.position, index: o.geometry.index, matrix: root, material: mi }); // for the list of lights (src/rt)
        if (l === top && !only && !(later && lodRoots[0]) && LAMP(d)) emitter(a, o.geometry, root, d.emit); }); }
      const lod = { ranges: [] }, low = []; for (const c of classes.values()) { const g = mergeParts(c.parts, { color: true, wind: c.kind === 'plant' || c.kind.startsWith('leaf') }); if (l === 3 && a.sparse && c.kind.startsWith('leaf')) fewer(g, lightest ? .25 : .4, box.max.y < 1.2); if (l < 3) box.union(g.boundingBox); tris += g.index.count / 3; if (l === viewLod && c.kind !== 'glass') views.push([g.attributes.position.array, g.index.array]); g.userData.kind = c.kind; if (l === top && !lean && c.kind.startsWith('leaf') && g.attributes.color) { const C = g.attributes.color.array; let n = 0, s = 0; for (let i = 3; i < C.length; i += 28) { s += C[i]; n++; } a.deep = s / Math.max(n, 1) / 255; } /* mean light between its leaves, for mirror images */ if (g.index.count) low.push(g); if (lean && !only && l < 3 && g.index.count) ctx.rt?.model?.(a, l, g); lod.ranges.push(lean ? store.add(c.kind, c.two, g, only ? 'fine' : a.life, posted || !views.some(v => v[0] === g.attributes.position.array)) : append(page(c.kind, c.two, g.attributes.position.count, g.index.count), g)); } if (low.length && l < 3) a.low = lean ? [] : low; if (l === 1) a.mid = low; if (lod.ranges.length) { lod.level = l; for (let k = l === 1 ? top : 0; k >= 0; k--) { a.lods.push(lod); a.tris.push(tris); } } };
    if (only) { level(lodRoots[0], 0); const r = { lod: a.lods[0], tris: a.tris[0] }; [a.lods, a.tris, a.emit] = before; empty(scene); return r; }
    if (later) for (const r of lodRoots[0] || []) { const inv = r.matrixWorld.clone().invert(); r.traverse(o => { if (!o.isMesh || o.userData?.rt === 'proxy') return; const root = lodRoots[0].length > 1 || r !== o ? r.matrixWorld.clone().multiply(inv).multiply(o.matrixWorld) : o.matrixWorld.clone(), d = M.table.defs[o.material?.name || 'default']; if (!o.geometry.boundingBox) o.geometry.computeBoundingBox(); box.union(_box.copy(o.geometry.boundingBox).applyMatrix4(root)); if (LAMP(d)) emitter(a, o.geometry, root, d.emit); }); } // its size and its lamps count from the start
    lodRoots.slice(0, 3).forEach((r, l) => { if (l >= top) level(r, l); }); if (farthest && a.lods.length === 3) level([farthest], 3); if (direct && a.plant && a.lods.length === 3 && count(lodRoots[2]) > 100) { a.sparse = true; level(lodRoots[2], 3); }
    a.hx = Math.max(Math.abs(box.min.x), Math.abs(box.max.x)); a.hz = Math.max(Math.abs(box.min.z), Math.abs(box.max.z)); a.hold = holdOf(a); a.cy = (box.min.y + box.max.y) / 2; a.hy = (box.max.y - box.min.y) / 2; a.r = Math.hypot(a.hx, a.hy, a.hz); if (lean || a.tris[1] > 5000 || a.emit?.channel === 'street' || !(/^assets\/(furniture|geo|people)\//.test(a.path) || (a.tris[1] < 1400 && /^assets\/plants\//.test(a.path)))) a.mid = null; /* for mirror images: src/rt */ for (const g of a.mid || []) if (!a.low.includes(g)) for (const n of Object.keys(g.attributes)) if (!/^(position|normal|uv|color|aMat)$/.test(n)) g.deleteAttribute(n); a.border = a.cat.border ?? Math.min(.14, .3 * Math.min(a.hx, a.hz)); a.top = box.max.y; const tall = views.length > 0 && a.top > .16 && a.top < 3.2, dark = views.length > 0 && box.min.y < .6 && a.top > .06 && a.top < 16 && !/door/.test(path_(a));
    if (a.seen) { /* again: its top view is known */ } else if (M.maps.far) { a.stamp = tall; a.shade = dark; if (tall || dark) { const [margin, density] = reachOf(a); M.maps.far.model({ i: a.index, views, hx: a.hx, hz: a.hz, top: a.top, margin, density, what: +tall | dark << 1 }); } }
    else { a.stamp = tall ? topStamp(views, a.hx, a.hz, 32, canopyFrom(views, a.top, a.hx, a.hz)) : null; if (dark) { a.grid = columns(views, a.hx, a.hz); todo.push(a); } }
    empty(scene); a.seen = true; // stamp: what the floor below sees of it (trees: only their real shadow)
  }
  const _box = new THREE.Box3(), LAMP = d => !!d?.emit && ['office', 'common', 'retail', 'facade', 'street'].includes(d.emit.channel), empty = scene => { scene.traverse(o => { if (o.isMesh) { o.geometry.dispose(); o.geometry.attributes = {}; o.geometry.index = null; } }); scene.clear(); };
  /** where a hand takes hold of a door: its metal between .9 and 1.12 m, counted in steps of 4 cm across the width, the densest 20 cm. 0 = nowhere, else the step + 16; switches and call plates in the middle */
  const DOOR = /^(bld_int_)?door_(entry|office|glass|steel|shelter)/, METAL = /steel_brushed|chrome|plastic_black|metal_black|alu_silver/;
  function grip(a, g, matrix) { const P = floats(g.attributes.position, 3), H = a.grip ??= new Float32Array(41), p = _p[0]; for (let i = 0; i < P.length; i += 3) { p.fromArray(P, i).applyMatrix4(matrix); if (p.y > .9 && p.y < 1.12 && Math.abs(p.x) < .8) H[Math.round(p.x / .04) + 20]++; } }
  function holdOf(a) {
    const H = a.grip; a.grip = null; if (!lean && /^(wall_switch|thermostat|elevator_call)/.test(path_(a))) return 16; if (!H) return 0; let all = 0, best = 0, at = 0, c = 0; const sum = (k, f) => { let s = 0; for (let i = k - 2; i <= k + 2; i++) s += f ? H[i] * i : H[i]; return s; };
    for (let k = 0; k < 41; k++) { all += H[k]; if (k > 1 && k < 39 && sum(k) > best) { best = sum(k); at = k; } } if (!best || best < all * .5) return 0; c = sum(at, true) / best; return Math.min(31, Math.max(1, Math.round(c) - 4));
  }
  /** light of the lamp surfaces of an asset in knits m2, feeds the lamp maps of floors and streets. rgb = flux below the horizon / pi (a facet sends the share (1 - n.y) / 2 of its light there); down, side = intensity straight down and towards the horizon */
  function emitter(a, g, matrix, e) {
    const P = floats(g.attributes.position, 3), I = g.index?.array, n = I ? I.length : P.length / 3; let A = 0, x = 0, y = 0, z = 0, flux = 0, down = 0, side = 0, fx = 0, fz = 0; for (let i = 0; i < n; i += 3) { for (let k = 0; k < 3; k++) _p[k].fromArray(P, (I ? I[i + k] : i + k) * 3).applyMatrix4(matrix); const v = _p[1].clone().sub(_p[0]).cross(_p[2].clone().sub(_p[0])).multiplyScalar(.5), s = v.length(); A += s; x += s * (_p[0].x + _p[1].x + _p[2].x) / 3; y += s * (_p[0].y + _p[1].y + _p[2].y) / 3; z += s * (_p[0].z + _p[1].z + _p[2].z) / 3; flux += (s - v.y) * .5; down += Math.max(0, -v.y); side += Math.hypot(v.x, v.z) / Math.PI; fx += v.x; fz += v.z; }
    _c.set(e.color || '#fff'); a.emit ??= { rgb: [0, 0, 0], down: 0, side: 0, fx: 0, fz: 0 /* where its lenses look to */, x: 0, y: 0, z: 0, w: 0 /* their middle times w */, channel: e.channel }; const L = e.knits || 0, m = Math.max(_c.r, _c.g, _c.b) * L; a.emit.rgb[0] += _c.r * L * flux; a.emit.rgb[1] += _c.g * L * flux; a.emit.rgb[2] += _c.b * L * flux; a.emit.down += m * down; a.emit.side += m * side; a.emit.fx += m * fx; a.emit.fz += m * fz; a.emit.x += x; a.emit.y += y; a.emit.z += z; a.emit.w += A;
  }

  // ================================================================ instances
  const handles = new Set(); let version = 0, built = 0, structure = false, N = 0, ND = 0 /* the first ones move */, moving = false, cap = 0, X, Y, Z, R, S, LV, AS, FL, LODM, LODV, EG, RH, TOP, BOT, DATA, forceView = true; const FLG = { CAST: 1, INSIDE: 2, PLANT: 4, MOVES: 8 }, DEG = Math.PI / 180;
  const cull = native && createCull(native, q => { ({ X, Y, Z, R, S, EG, RH, TOP, BOT, DATA, AS, LV, FL, LODV, LODM } = q.arrays); LIM = q.limits; }); // its memory may move whenever it is called
  const levelMask = new Uint8Array(13).fill(1), /** phones: storeys whose rooms a light model stands in for (world/rooms.js) */ shut = new Uint8Array(13), seedOf = (x, y, i) => { let h = Math.imul((x * 1000) | 0, 73856093) ^ Math.imul((y * 1000) | 0, 19349663) ^ Math.imul(i + 1, 83492791); h ^= h >>> 13; h = Math.imul(h, 1540483477); h ^= h >>> 15; return (h >>> 0) / 4294967296; };
  function add({ asset: id = null, items = [], office = 0, level = null, cast = true, inside, visible = true, group: tag = null, dynamic = false, walls = null, near = 0 /* m from its foot point: dissolves while the camera is nearer */, guest = false }) {
    const h = { id, office, level: M.levelIndex(level), cast: cast && !dynamic, inside, visible, tag, dynamic, walls, near: Math.min(Math.round(near * 20), 255) << 11, rows: [], at: [], parts: new Map(), /** phones: model → its rows, see below */ put: new Map(), lamps: false, light: false, alive: true, count: items.length, setVisible(v, o) { const light = !v && !!o?.light; if (h.visible !== v || h.light !== light) { h.visible = v; h.light = light; structure = true; } }, remove() { remove(h); },
      set(i, x, y, z, rot, nose = 0, right = 0, variant) { const it = h.rows[i], n = h.at[i]; if (!dynamic || !it) return; it[0] = x; it[1] = y; it[2] = z; it[3] = rot; if (variant !== undefined) it[5] = variant; it[10] = nose; it[11] = right; if (structure && !direct || n === undefined) return; // the next rebuild takes it from there
        const o = n * 12; DATA[o] = X[n] = x; DATA[o + 1] = Y[n] = z; DATA[o + 2] = Z[n] = -y; DATA[o + 3] = rot * DEG; DATA[o + 5] = nose * DEG; DATA[o + 6] = right * DEG; DATA[o + 10] = (it[5] & 255) + (DATA[o + 10] & -1792) + 1536; moving = true; } };
    items.forEach((it, i) => { const arr = Array.isArray(it), key = arr ? id : it.id || id; if (!key) return; const a = asset(key, guest); if (!h.parts.has(a)) { h.parts.set(a, []); a.users++; } const q = arr ? [it[0], it[1], it[2] || 0, it[3] || 0, it[4] || 1, it[5] || 0, null, i, undefined, undefined, 0, 0] : [it.p[0], it.p[1], it.z || 0, it.rot || 0, it.s || 1, it.v || 0, it.wd || null, i, undefined, undefined, it.tilt?.[0] || 0, it.tilt?.[1] || 0]; h.parts.get(a).push(q); if (dynamic) h.rows[i] = q; });
    handles.add(h); structure = true; if (dynamic) anew = true; h.ready = Promise.all([...h.parts.keys()].map(a => a.ready)).then(() => h); return h;
  }
  function remove(h) { if (!handles.delete(h)) return; lampsOf(h, -1); h.alive = false; for (const a of h.parts.keys()) a.users--; structure = true; if (h.dynamic) anew = true; for (const q of h.put.values()) { q.gone = true; change(q); } }
  /** nothing that stands inside this storey is drawn, its lamps keep their light; what stands on its balconies stays */ const setRooms = (l, v) => { const i = M.levelIndex(l); if (i >= 0 && shut[i] !== +!v) { shut[i] = +!v; forceView = true; } };
  const setVisible = (h, v, o) => h.setVisible(v, o), setLevelVisible = (l, v) => { const i = M.levelIndex(l); if (i >= 0 && levelMask[i] !== +v) { levelMask[i] = +v; forceView = true; version++; ctx.pipeline?.invalidateShadows?.(null, true); } };
  function lampsOf(h, sign) {
    if ((sign > 0) === h.lamps) return; h.lamps = sign > 0; for (const [a, list] of h.parts) { if (!a.emit) continue; for (const [x, y, z, rot, s, v] of list) { if (v & 8) continue; /* lights off */ const e = a.emit, c = Math.cos(rot * Math.PI / 180) * s * s, n = Math.sin(rot * Math.PI / 180) * s * s, w = Math.max(e.w, 1e-6), hgt = e.y / w * s + z; if (h.level >= 0 && e.channel !== 'street') M.light.addLamp(h.level, x, y, hgt, e.rgb.map(v => v * s * s * sign)); else if (h.level < 0) M.light.addStreetLamps([{ x: x + (e.x * c + e.z * n) / (w * s) /* the head hangs beside the pole */, y: hgt, z: -y + (e.z * c - e.x * n) / (w * s), ground: z, cd: e.down * s * s, side: e.side * s * s, fx: e.fx * c + e.fz * n, fz: e.fz * c - e.fx * n }], sign); } }
  }
  /** shortest way (m) from a thing to the glass line of its floor */
  const toGlass = (lv, x, y) => { const p = M.light.outlines[lv]; let d = 1e9; for (let i = 0, j = p.length - 1; i < p.length; j = i++) { const ax = p[j][0] - x, ay = p[j][1] - y, ux = p[i][0] - p[j][0], uy = p[i][1] - p[j][1], t = Math.min(1, Math.max(0, -(ax * ux + ay * uy) / Math.max(ux * ux + uy * uy, 1e-9))); d = Math.min(d, Math.hypot(ax + ux * t, ay + uy * t)); } return Math.max(d - G.uHouseBay.value.w, 0); };
  const moves = { /** 12 numbers per row, as in uInstTex */ rows: new Float32Array(0), /** half width, half length, underside, top of each of them */ box: new Float32Array(0), count: 0, /** goes up when the rows are numbered anew */ turn: 0 }, posed = () => { const n = ND * 12; if (moves.rows.length < n) { moves.rows = new Float32Array(n * 2); moves.box = new Float32Array(n); } if (n) moves.rows.set(DATA.subarray(0, n)); moves.count = ND; };
  /** the columns of the table where Rust does not hold them */ const columns_ = () => { X = new Float32Array(cap); Y = new Float32Array(cap); Z = new Float32Array(cap); R = new Float32Array(cap); S = new Float32Array(cap); LV = new Int8Array(cap); AS = new Uint16Array(cap); FL = new Uint8Array(cap); LODM = new Uint8Array(cap); LODV = new Uint8Array(cap); EG = new Float32Array(cap); RH = new Float32Array(cap); TOP = new Float32Array(cap); BOT = new Float32Array(cap); DATA = new Float32Array(Math.ceil(cap * 3 / LW) * LW * 4); };
  function rebuild() { // structure changed: rewrite the instance table (a few ms for 10 000 instances, only when layouts change)
    structure = false; version++; let n = 0; for (const h of handles) for (const [a, l] of h.parts) if (a.state === 'ready') n += l.length;
    if (n > cap) { cap = Math.ceil(n * 1.4) + 256; if (!cull) columns_(); } cull?.reserve(cap, assetList.length);
    n = 0; let still = false; for (const h of [...handles].sort((a, b) => b.dynamic - a.dynamic)) { let all = true; if (!h.dynamic && !still) { still = true; ND = n; } h.at.length = 0; for (const [a, list] of h.parts) {
      if (a.state !== 'ready') { all &&= a.state === 'missing'; continue; } if (!h.visible) continue;
      for (const it of list) row(n++, h, a, it); }
      if (all && h.alive) lampsOf(h, h.visible || h.light ? 1 : -1); }
    N = n; if (!still) ND = n; moving = false; if (cull) { plan(); cull.settle(N, ND); } if (n) instTex.set(DATA, LW, Math.ceil(n * 3 / LW)); moves.turn++; posed(); for (let i = 0; i < ND; i++) { const a = assetList[AS[i]], s = DATA[i * 12 + 4]; moves.box.set([a.hx * s, a.hz * s, (a.cy - a.hy) * s, (a.cy + a.hy) * s], i * 4); } forceView = true; ctx.pipeline?.invalidateShadows?.(); restamp();
  }
  /** the thing `it` of handle h with model a goes into row n */
  function row(n, h, a, it) {
    const [x, y, z, rot, s, variant, wd, k, , , nose, right] = it, tilt = h.dynamic || nose !== 0 || right !== 0, lv = h.level, inside = h.inside ?? (it[8] ??= lv >= 0 && M.light.inside(lv, x, y)), o = n * 12, seed = h.dynamic ? seedOf(0, 0, k) : seedOf(x, y, k); let sc = s, dx = 0, dz = 0;
    if (wd && !tilt) { const w = wd[0] / s, d = wd[1] / s, W = a.hx * 2, D = a.hz * 2; if (a.stretch) { dx = (w - W) / 2; if (a.stretch === 'wd') dz = (d - D) / 2; if (Math.abs(dx) < .004) dx = 0; if (Math.abs(dz) < .004) dz = 0; } else if (Math.abs(w / W - 1) > .06) sc *= Math.sqrt(Math.max(.4, (w / W) * (d / D))); }
    DATA[o] = x; DATA[o + 1] = z; DATA[o + 2] = -y; DATA[o + 3] = rot * DEG; DATA[o + 4] = sc; DATA[o + 5] = tilt ? nose * DEG : dx; DATA[o + 6] = tilt ? right * DEG : dz; DATA[o + 7] = seed; DATA[o + 8] = h.office; DATA[o + 9] = lv + (h.inside === false && lv === 0 && toGlass(0, x, y) < .2 ? .25 : 0) /* in the line of the glass, the revolving door: every pixel decides by itself */; DATA[o + 10] = (variant & 255) + (inside ? 256 : 0) + (h.dynamic ? 512 : 0) + (tilt ? 1024 : 0) + h.near + (a.hold || 0) * 524288; if (h.dynamic) h.at[k] = n; DATA[o + 11] = 1 / sc;
    X[n] = x; Y[n] = z; Z[n] = -y; S[n] = sc; R[n] = (a.r + Math.max(dx, 0) + Math.max(dz, 0)) * sc; LV[n] = lv; AS[n] = a.index; FL[n] = (h.cast ? FLG.CAST : 0) | (inside ? FLG.INSIDE : 0) | (a.plant ? FLG.PLANT : 0) | (h.dynamic ? FLG.MOVES : 0);
    EG[n] = inside && lv !== GROUND && house.closed(lv) ? (it[9] ??= toGlass(lv, x, y)) : 0; RH[n] = Math.hypot(a.hx + Math.max(dx, 0), a.hz + Math.max(dz, 0)) * sc; TOP[n] = (a.cy + a.hy) * sc; BOT[n] = (a.cy - a.hy) * sc;
  }

  // ---------------------------------------------------------------- phones: the table in pieces
  // On computers every change writes the whole table anew. On a phone that is 700 kB and 10 to 30 ms in one picture, and a storey that opens brings dozens of changes while the view moves. So here every model of a handle (a part) keeps its rows for as
  // long as the handle lives. New parts are written beside the others, as many per picture as fit into PACE ms, and only their lines of the texture go over to the graphics card. Nobody sees them before all that was asked for is written (or HOLD ms have
  // gone by): then they appear, and what has gone disappears, in one and the same picture. A row that nobody is to see has the level NONE, which is never on show.
  const NONE = 12, PACE = 3, MOST = 4096 /* rows per picture */, HOLD = 150, ROOM = 20480 /* rows from the start on */, parts = new Set() /* those that are not as they should be */, spans = [] /* free rows, [first, end], in order */, lines = [] /* of the texture: written and not sent, [first, end] */, still = stillness();
  let top = 0 /* rows that are given away */, since = 0 /* the oldest change that is not on show */, anew = true /* all is to be written again: other things drive, or there is no room left */, known = 0 /* models that Rust has room for */; if (direct) levelMask[NONE] = 0;
  const change = q => { if (!parts.size) since = performance.now(); parts.add(q); };
  /** n rows one behind the other: the smallest gap that is large enough, or new ones at the end; -1: no room */
  function allot(n) {
    let best = null; for (const s of spans) { const w = s[1] - s[0]; if (w >= n && (!best || w < best[1] - best[0])) best = s; } let at = top; if (best) { at = best[0]; if ((best[0] += n) === best[1]) spans.splice(spans.indexOf(best), 1); } else if (top + n > cap) return -1; else top += n;
    LV.fill(NONE, at, at + n); return at;
  }
  /** rows that are free again: neighbours become one gap, one at the end is none */
  function vacate(a, b) {
    let i = 0; while (i < spans.length && spans[i][0] < a) i++; spans.splice(i, 0, [a, b]); if (spans[i + 1]?.[0] === b) { spans[i][1] = spans[i + 1][1]; spans.splice(i + 1, 1); } if (i && spans[i - 1][1] === a) { spans[i - 1][1] = spans[i][1]; spans.splice(i, 1); }
    if (spans.at(-1)[1] === top) top = spans.pop()[0];
  }
  /** what is not as it should be? */
  function survey() {
    structure = false; for (const h of handles) { let all = true;
      for (const [a, list] of h.parts) { if (a.state !== 'ready') { all &&= a.state === 'missing'; continue; } let q = h.put.get(a); if (!q) { if (!h.visible) continue; h.put.set(a, q = { h, a, list, n: list.length, at: -1, done: 0, on: false, gone: false }); } if (q.on !== h.visible) change(q); }
      if (all) lampsOf(h, h.visible || h.light ? 1 : -1); }
  }
  /** writes what is still missing, as far as the time goes → is everything there? */
  function write(t0) {
    const hurry = flow.left === Infinity; let rows = MOST, k = 0, all = true;
    for (const q of parts) {
      if (q.gone || !q.h.visible || q.done === q.n) continue; if (!all) return false; if (q.at < 0 && (q.at = allot(q.n)) < 0) { anew = true; return false; } const from = q.done;
      while (q.done < q.n && all) { const n = q.at + q.done; row(n, q.h, q.a, q.list[q.done++]); LV[n] = NONE; if (!hurry && !(++k & 63) && (k >= rows || performance.now() - t0 > PACE)) all = false; }
      if (q.done > from) { const a = Math.floor((q.at + from) * 3 / LW), b = Math.ceil((q.at + q.done) * 3 / LW), l = lines.at(-1); if (l && a <= l[1] && b >= l[0]) { l[0] = Math.min(l[0], a); l[1] = Math.max(l[1], b); } else lines.push([a, b]); }
      if (!all && q.done < q.n) return false; }
    return all;
  }
  const flush = () => { const rows = Math.ceil(top * 3 / LW); for (const [a, b] of lines) instTex.set(DATA, LW, rows, a, b); lines.length = 0; };
  /** what is written appears, what is not wanted any more goes */
  function commit(now) {
    let shade = false, drive = false; for (const q of parts) {
      const { h } = q, want = !q.gone && h.visible; if (q.on !== want && (!want || q.done === q.n)) { LV.fill(want ? h.level : NONE, q.at, q.at + q.n); q.on = want; shade ||= h.cast; drive ||= h.dynamic; stale[h.level < 0 ? SITE : h.level] = 1; }
      if (q.gone && q.at >= 0 && !h.dynamic) vacate(q.at, q.at + q.n); if (q.gone || q.on === want) parts.delete(q); }
    since = now; N = top; version++; forceView = true; if (M.maps.far) stampAt = now + 300; else restamp(); if (shade) ctx.pipeline?.invalidateShadows?.(); if (drive) renumber(); cull?.settle(N, ND);
  }
  /** the things that drive have other rows than before */
  const renumber = () => { moves.turn++; posed(); for (let i = 0; i < ND; i++) { const a = assetList[AS[i]], s = DATA[i * 12 + 4]; moves.box.set([a.hx * s, a.hz * s, (a.cy - a.hy) * s, (a.cy + a.hy) * s], i * 4); } };
  /** everything again, at once. The things that drive get the first rows, also those whose models are not there yet */
  function renew(now) {
    anew = false; let n = 0; ND = 0; for (const h of handles) for (const l of h.parts.values()) { n += l.length; if (h.dynamic) ND += l.length; } if (n * 1.1 > cap) { cap = Math.max(ROOM, Math.ceil(n * 1.5)); if (!cull) columns_(); }
    known = assetList.length; cull?.reserve(cap, known); instTex.least = Math.ceil(cap * 3 / LW); LV.fill(NONE); parts.clear(); spans.length = lines.length = 0; top = ND; let at = 0; for (const h of handles) { h.put.clear(); h.at.length = 0; if (h.dynamic) for (const [a, list] of h.parts) { h.put.set(a, { h, a, list, n: list.length, at, done: 0, on: false, gone: false }); at += list.length; } }
    survey(); while (!write(Infinity)) if (anew) return; lines.length = 0; if (top) instTex.set(DATA, LW, Math.ceil(top * 3 / LW)); moving = false; commit(now); renumber(); restamp();
  }
  /** once per picture */
  function pieces(now) {
    if (structure) survey(); if (parts.size && !anew) { const all = write(now); flush(); if (all || now - since > HOLD && !anew) commit(now); } if (anew) renew(now);
    if (listed !== built) { plan(); forceView = true; } if (now > stampAt && !(moves_ && now < stampAt + 3000)) paintHeights();
  }


  // ================================================================ top-view heights and shade for the floors below (mat_maps.js), one level per frame once the layout has settled
  const SITE = M.maps.SITE, stale = new Uint8Array(SITE + 1); let stampAt = Infinity, foliageOf = ctx.quality.foliage ?? 1;
  let job = null; /* the level that is being painted */ const sent = new Uint8Array(SITE + 1);
  function restamp() { job = null; stampAt = performance.now() + 300; for (let i = 0; i < N; i++) stale[LV[i] < 0 ? SITE : LV[i]] = 1; for (let l = 0; l <= SITE; l++) if (sent[l] || M.uniforms.uFurnOn.value[l]) stale[l] = 1; }
  /** small plants that the lower tiers leave out (picture, shadow and height map alike) */
  const thinned = i => (FL[i] & FLG.PLANT) !== 0 && R[i] < 1.2 && DATA[i * 12 + 7] > (ctx.quality.foliage ?? 1);
  /** walls of a storey: those of the plan and of the layouts on show (add({ walls })) */
  const wallsOf = lv => { const out = [], put = w => { if (w?.a && w.b) out.push([w.a[0], w.a[1], w.b[0], w.b[1]]); }; if (lv < 0) return out; (M.light.plans?.[lv]?.walls || []).forEach(put); for (const l of new Set([...handles].filter(h => h.level === lv && h.visible && h.walls).map(h => h.walls))) l.forEach(put); return out; };
  const nearWalls = (W, x, y, r) => { const q = []; for (const [ax, ay, bx, by] of W) { const ux = bx - ax, uy = by - ay, t = Math.min(1, Math.max(0, ((x - ax) * ux + (y - ay) * uy) / Math.max(ux * ux + uy * uy, 1e-9))); if (Math.hypot(ax + ux * t - x, ay + uy * t - y) < r) q.push(ax, ay, bx, by); } return q; };
  /** how far the shade of a model reaches beyond its plan (m), and how dense it is */
  const reachOf = a => { const tree = a.plant && a.top > 2.5; return [Math.min(tree ? 4 : 1.8, Math.max(.3, 1.5 * a.top)), a.plant ? (tree || a.top < .6 ? .6 : .85) : 1]; };
  /** Rust, on another thread: only the lists are made here, one level per frame */
  function sendHeights(far) {
    do {
      const l = stale.indexOf(1); if (l < 0) { stampAt = Infinity; far.done(); return; } stale[l] = 0; const lv = l === SITE ? -1 : l, T = [];
      for (let i = ND; i < N; i++) { if (LV[i] !== lv || FL[i] & FLG.MOVES || thinned(i)) continue; const a = assetList[AS[i]], o = i * 12, sc = DATA[o + 4], base = lv < 0 ? 0 : DATA[o + 1], st = DATA[o + 10] & 1024 ? 0 : 1, what = (a.stamp && base < 1.5 ? 1 : 0) | (a.shade && base <= .3 ? 2 : 0); if (what) T.push(a.index, DATA[o], -DATA[o + 2], DATA[o + 3], sc, (a.hx + DATA[o + 5] * st) * sc, (a.hz + DATA[o + 6] * st) * sc, base, what); }
      sent[l] = +(T.length > 0); far.paint(l, new Float64Array(T), new Float64Array(wallsOf(lv).flat()));
    } while (ctx.deterministic);
  }
  function paintHeights() { // at most about 2.5 ms per frame; pictures with a fixed number of frames get everything at once
    if (M.maps.far) return sendHeights(M.maps.far);
    const t0 = performance.now(), late = () => !ctx.deterministic && performance.now() - t0 > 2.5; while (todo.length) { const a = todo.pop(); a.shade = shadeStamp(a.grid, a.hx, a.hz, ...reachOf(a)); a.grid = null; if (late()) return; }
    for (;;) { if (!job) { const l = stale.indexOf(1); if (l < 0) { stampAt = Infinity; return; } stale[l] = 0; job = paintLevel(l); } if (job.next().done) job = null; if (late()) return; }
  }
  function* paintLevel(l) {
    const lv = l === SITE ? -1 : l, W = wallsOf(lv);
    M.maps.furniture(l, put => { for (let i = 0; i < N; i++) { if (LV[i] !== lv || FL[i] & FLG.MOVES || thinned(i)) continue; const a = assetList[AS[i]], o = i * 12, sc = DATA[o + 4], base = lv < 0 ? 0 : DATA[o + 1], st = DATA[o + 10] & 1024 ? 0 : 1; if (a.stamp && base < 1.5) put(DATA[o], -DATA[o + 2], DATA[o + 3], (a.hx + DATA[o + 5] * st) * sc, (a.hz + DATA[o + 6] * st) * sc, a.stamp, 32, sc, base); } });
    yield; const map = M.maps.shade(l); let count = 0; for (let i = 0; i < N; i++) { if (LV[i] !== lv || FL[i] & FLG.MOVES || thinned(i)) continue; const a = assetList[AS[i]], o = i * 12, S = a.shade; if (!S || (lv >= 0 && DATA[o + 1] > .3)) continue; const sc = DATA[o + 4], st = DATA[o + 10] & 1024 ? 0 : 1, hw = (a.hx + DATA[o + 5] * st) * sc, hd = (a.hz + DATA[o + 6] * st) * sc, x = DATA[o], y = -DATA[o + 2]; map.put(x, y, DATA[o + 3], sc, hw, hd, S, W.length ? nearWalls(W, x, y, Math.hypot(hw, hd) + S.M * sc) : W); if (!(++count & 7)) yield; } map.end();
  }

  // ================================================================ culling + LOD -> draw lists
  let bucket = new Int32Array(0), offset = new Int32Array(0); const P = new Float32Array(24), stats = { instances: 0, visible: 0, draws: 0, calls: 0, cpu: 0, tris: 0, updates: 0, castCpu: 0 };
  /** masks: LODs to draw per item, bits 0-3 with prepass, 4-7 without; near, far: distances of the cross-fade for the shader */
  function fill(L, shadow, near, far) {
    if (cull) { // the lists are there; only rows that changed go to the graphics card
      const { ids, table, used, out: [total, d, tris, once, a, b, c, e] } = cull.lists[+shadow]; cull.sets[+shadow].forEach(({ set: o }, k) => { o.n = used[2 * k]; o.base = used[2 * k + 1]; show(o.page, o); });
      if (total) L.list.set(ids, LW, Math.ceil(total / LW), a, b, (total - 1) % LW + 1); if (d) L.draw.set(table, LW, Math.ceil(d * 2 / LW), c, e, (d * 2 - 1) % LW + 1); L.draws = d; L.total = total; L.tris = tris; L.once = once; return d;
    }
    const masks = shadow ? LODM : LODV;
    const nb = assetList.length * 8; if (bucket.length < nb) { bucket = new Int32Array(nb); offset = new Int32Array(nb); } bucket.fill(0, 0, nb); let total = 0;
    for (let i = 0; i < N; i++) for (let m = masks[i], b = AS[i] * 8; m; m >>= 1, b++) if (m & 1) bucket[b]++;
    for (let b = 0; b < nb; b++) { offset[b] = total; total += bucket[b]; } if (L.ids.length < total) L.ids = new Uint32Array(Math.ceil(total * 1.5 / LW) * LW);
    for (let i = 0; i < N; i++) for (let m = masks[i], b = AS[i] * 8; m; m >>= 1, b++) if (m & 1) L.ids[offset[b]++] = i;
    let d = 0, tris = 0, once = 0; for (const p of pages.values()) for (const o of shadow ? p.castSets : p.viewSets) { o.n = 0; o.base = d;
      for (const a of assetList) { if (a.state !== 'ready') continue; for (const set of o.sets) for (let l = 0; l < a.lods.length; l++) { const b = a.index * 8 + set + l, n = bucket[b]; if (!n) continue; for (const r of a.lods[l].ranges) { if (r.page !== p) continue;
        if (o.n >= o.starts.length) { const g = (A, T) => { const q = new T(A.length * 2); q.set(A); return q; }; o.starts = g(o.starts, Int32Array); o.counts = g(o.counts, Int32Array); o.inst = g(o.inst, Int32Array); o.counts.__instances = o.inst; if (o.mesh) { o.mesh._multiDrawStarts = o.starts; o.mesh._multiDrawCounts = o.counts; } }
        o.starts[o.n] = r.start; o.counts[o.n] = r.count; o.inst[o.n] = n; o.n++; tris += r.count / 3 * n; if (o === p.far) once += r.count / 3 * n; if ((d + 1) * 8 > L.table.length) { const q = new Float32Array(L.table.length * 2); q.set(L.table); L.table = q; }
        const t = d * 8, T = L.table; T[t] = offset[b] - n; T[t + 1] = near ? near(a, l) : 0; T[t + 2] = far ? far(a, l) : 0; T[t + 3] = l; T[t + 4] = a.hx; T[t + 5] = a.hz; T[t + 6] = a.border; T[t + 7] = 0; d++; } } }
      show(p, o); }
    if (total) L.list.set(L.ids, LW, Math.ceil(total / LW)); if (d) L.draw.set(L.table, LW, Math.ceil(d * 2 / LW)); L.draws = d; L.total = total; L.tris = tris; L.once = once; return d;
  }
  const show = (p, o) => { if (!o.mesh) return pool(p, o); o.mesh._multiDrawCount = o.n; const v = o.n > 0; if (!o.shadow && o.mesh.visible !== v) o.mesh.visible = v; };
  /** for Rust: everything that fill() can draw, in its order */
  let planned = ''; function plan() {
    if (!cull) return;
    const sign = `${assetList.length} ${pages.size} ${built}`; if (sign === planned) return; planned = sign; const ready = assetList.filter(a => a.state === 'ready');
    if (known !== assetList.length && direct) { known = assetList.length; cull.reserve(cap, known); }
    const of = new Map(); for (const a of ready) { a.lods.forEach((q, l) => { for (const r of q.ranges) { let m = of.get(r.page); if (!m) of.set(r.page, m = []); let k = m.at(-1); if (k?.[0] !== a) m.push(k = [a]); k.push(l, r); } }); } // page → [[model, level, range, level, range …] …]
    for (const shadow of [false, true]) { const sets = [], far = [], list = []; for (const p of pages.values()) for (const o of shadow ? p.castSets : p.viewSets) { o.page = p; for (const k of of.get(p) || []) for (const set of o.sets) for (let i = 1; i < k.length; i += 2) list.push(sets.length, k[0].index * 8 + set + k[i], k[i + 1].start, k[i + 1].count, k[i]); sets.push(o); far.push(+(o === p.far)); } cull.plan(shadow, sets, far, list); }
    cull.models(ready.map(a => [a.index, a.lods.length, a.hx, a.hz, a.border]));
  }
  /** fallback without WEBGL_multi_draw: one instanced draw per range */
  function pool(p, o) {
    while (o.pool.length < o.n) { const g = new THREE.InstancedBufferGeometry(); g.boundingSphere = p.geometry.boundingSphere; const m = o.setup(new THREE.Mesh(g, o.material)); m.onBeforeRender = (r, s, c, g_, used) => { used.uniforms.uDrawBase.value = m.userData.draw; used.uniformsNeedUpdate = true; }; o.pool.push(m); ctx.pipeline?.collect?.(); }
    // casters stay visible: toggling would invalidate the cached shadows
    o.pool.forEach((m, i) => { if (o.shadow) { m.visible = true; m.geometry.instanceCount = 0; } else m.visible = i < o.n; if (i >= o.n) return; const g = m.geometry; for (const n of p.names) if (g.attributes[n] !== p.geometry.attributes[n]) g.setAttribute(n, p.geometry.attributes[n]); if (g.index !== p.geometry.index) g.setIndex(p.geometry.index); g.setDrawRange(o.starts[i] / p.size, o.counts[i]); g.instanceCount = o.inst[i]; m.userData.draw = o.base + i; });
  }
  const THRIFT = [1, 1, .72, .5] /* phones, while the view moves fast (quick.js): coarser models from so much of the usual distance on, the less the phone has to spare */, MOVES = 1.8 /* … and they begin with the detail that release 43 had at rest (SNUG in core/quality.js) */, LINES = 1224 /* a picture at rest with more lines than these gets finer models farther away, at most twice as far: the distances count with 1080 lines, a phone has 2142, and round lamps had corners there */, cam = { e: new Float32Array(16), p: new Float32Array(4), q: '', open: 0, lift: 0, here: -1, thrift: 0 }, _vp = new THREE.Matrix4();
  let lodK = 1, tanH = 1, LIM = new Float32Array(0) /* per asset: end of LOD0, 1, 2 and of everything (m at scale 1) */; const dist = l => 1 / (LOD_F[l] * tanH * lodK), nearOf = (a, l) => (l > 0 ? LIM[a.index * 4 + l - 1] : 0), farOf = (a, l) => LIM[a.index * 4 + (l === a.lods.length - 1 ? 3 : l)];
  /** cells of .4 m (more for a very large house) that lie inside the outline of a floor with all four corners: its slab */
  /** LOD l ends where the next one departs from the model by less than .8 pixel (1080 lines), within .5 .. 2.5 times the distance that its size alone gives (test/mat/lod_errors.mjs measures it) */
  const endOf = (a, l) => { const d = a.r * dist(l), e = rules.lods && a.kind === 'thing' ? a.err?.[l] : undefined; return e === undefined ? d : Math.min(Math.max(e * .675 / (tanH * lodK), d * .5), d * 2.5); };
  const rules = { slabs: true, lods: true }, slabs = [], given = [] /* those that Rust has */, { x: SX0, y: SY0, cell: SC, w: SX, h: SY } = house.fit({ x: -3, y: -4, cell: .4, w: 192, h: 128 }), SK = 1 / SC; cull?.place(SX0, SY0, SK, GROUND, LAST, PANE); M.light.ready?.then?.(() => { slabs.length = 0; forceView = true; });
  function slabOf(l) {
    let a = slabs[l]; if (!a) { a = slabs[l] = new Uint8Array(SX * SY); const O = M.light.outlines[l], c = new Uint8Array((SX + 1) * (SY + 1)), X = [];
      for (let j = 0; j <= SY; j++) { const y = j * SC + SY0 + 1e-4; X.length = 0; for (let k = 0, m = O.length - 1; k < O.length; m = k++) { const [ax, ay] = O[m], [bx, by] = O[k]; if (ay > y !== by > y) X.push(ax + (bx - ax) * (y - ay) / (by - ay)); } X.sort((p, q) => p - q); for (let k = 0; k + 1 < X.length; k += 2) for (let i = Math.max(0, Math.ceil((X[k] - SX0) * SK)); i <= Math.min(SX, Math.floor((X[k + 1] - SX0) * SK)); i++) c[j * (SX + 1) + i] = 1; }
      for (let j = 0, o = 0; j < SY; j++) for (let i = 0; i < SX; i++, o++) { const q = o + j; a[o] = c[q] & c[q + 1] & c[q + SX + 1] & c[q + SX + 2]; } } return a;
  }
  function slab(l, x, z) {
    const a = slabOf(l), i = Math.floor((x - SX0) * SK), j = Math.floor((-z - SY0) * SK); return i >= 0 && j >= 0 && i < SX && j < SY && a[j * SX + i] === 1;
  }
  function cullView(end = N) { // end < N: the camera stands still, only the moving things have to be looked at again
    const c = ctx.camera, q = ctx.quality, e = c.matrixWorld.elements, lvY = M.uniforms.uLevelY.value; tanH = Math.tan(c.fov * Math.PI / 360) / (c.zoom || 1); lodK = cam.thrift > 0 ? Math.max(q.lod || 1, MOVES) : q.lod || 1; const keen = cam.thrift < 0 ? Math.min(2, Math.max(1, gl.drawingBufferHeight / LINES)) : 1;
    _vp.multiplyMatrices(c.projectionMatrix, _im.copy(c.matrixWorld).invert()); const v = _vp.elements; for (let k = 0; k < 4; k++) { const s = k & 1 ? -1 : 1, j = k >> 1, a = v[3] + s * v[j], b = v[7] + s * v[4 + j], cc = v[11] + s * v[8 + j], d = v[15] + s * v[12 + j], n = 1 / Math.hypot(a, b, cc); P[k * 4] = a * n; P[k * 4 + 1] = b * n; P[k * 4 + 2] = cc * n; P[k * 4 + 3] = d * n; }
    const ex = e[12], ey = e[13], ez = e[14], fx = -e[8], fy = -e[9], fz = -e[10], end3 = dist(3) * (1 + BAND), foliage = q.foliage ?? 1, reach = .4142 / tanH * (REACH_Q[q.name] || 1); let vis = 0;
    if (!cull && LIM.length < assetList.length * 4) LIM = new Float32Array(assetList.length * 8); for (const a of assetList) { const o = a.index * 4, R = a.sparse ? SPARSE : REACH[a.kind]; LIM[o + 3] = a.r * dist(3); for (let l = 2; l >= 0; l--) LIM[o + l] = Math.min(endOf(a, l), rules.lods ? R[l] * reach : 1e9, LIM[o + l + 1] * .85); const th = cam.thrift < 3 && a.kind === 'plant' ? 0 : cam.thrift /* a tree that turns into a card at every flick is seen, and saves little: they are 9 % of the triangles */; a.ends = LIM[o]; if (th) for (let l = 0; l < 3; l++) LIM[o + l] *= THRIFT[th] ?? (l || !a.finest ? keen : 1 /* the finest ones have enough triangles for close up */); if (cam.thrift > 0 && a.finest) LIM[o] = 0; /* the finest one is for the eye that rests: in motion it is a tenth of all corners, and a picture with fewer pixels does not show it */ }
    // inside the building only the floor we stand on can be seen (plus everything outside)
    let here = -1; if (autoLevel) for (let l = 0; l <= LAST; l++) if (ey > lvY[l] && ey < lvY[l] + house.levels[l].air && M.light.inside(l, ex, -ez)) here = l; cam.here = here;
    // upper floors seen from outside: coarser models behind the reflecting glass, nothing that the edge of the floor slab or of the slab above hides
    const far_ = M.uniforms.uLevelLod.value, dim = BEHIND_GLASS[ctx.quality.name] || 1 / .45; for (let l = 0; l < 12; l++) far_[l] = shut[l] ? 1e6 /* too far away for everything */ : !rules.lods ? 1 : here < 0 && l !== GROUND && l <= LAST && !(cam.open >> l & 1) ? dim : here < 0 && l <= LAST && cam.open & (cam.open - 1) ? OPEN[ctx.quality.name] || 1 : 1;
    if (cull) {
      if (rules.slabs) for (let l = 0; l <= LAST; l++) if (cam.open >> l & 1) for (let k = l; k <= Math.min(l + 1, LAST); k++) if (given[k] !== slabOf(k)) cull.slab(k, given[k] = slabs[k]);
      const q = cull.args; for (let k = 0; k < 16; k++) q[k] = P[k]; q[16] = ex; q[17] = ey; q[18] = ez; q[19] = fx; q[20] = fy; q[21] = fz; q[22] = end3; q[23] = foliage; q[24] = spin; q[25] = here; q[26] = cam.open; q[27] = +rules.slabs; q[28] = BAND; q[29] = ONCE; for (let l = 0; l < 13; l++) { q[33 + l] = lvY[l] ?? 0; q[46 + l] = levelMask[l]; q[59 + l] = far_[l] ?? 1; } vis = cull.view(end < N);
    } else for (let i = 0; i < end; i++) {
      LODV[i] = 0; const l = LV[i]; if (l >= 0 && !levelMask[l]) continue; if (here >= 0 && l !== here && (FL[i] & 2)) continue; if (foliage < 1 && thinned(i)) continue;
      const x = X[i] - ex, y0 = Y[i] + (l >= 0 ? lvY[l] : 0), y = y0 - ey, z = Z[i] - ez, r = R[i], k = l >= 0 && FL[i] & 2 ? far_[l] : 1, glass = k > 1 && l !== GROUND && !(cam.open >> l & 1), d = Math.sqrt(x * x + y * y + z * z), rel = d * k / r, up = (TOP[i] + BOT[i]) * .5 /* the sphere sits at the middle of the height, distances count from the foot as in the shader */; if (rel > end3) continue; if (x * fx + (y + up) * fy + z * fz < -r * 1.5) continue;
      const m = r * 1.25 + d * (.03 + spin); let ok = true; for (let q = 0; q < 16; q += 4) if (P[q] * X[i] + P[q + 1] * (y0 + up) + P[q + 2] * Z[i] + P[q + 3] < -m) { ok = false; break; } if (!ok) continue;
      if (glass) { const f = lvY[l], e = Math.max(EG[i] - RH[i], 0) / (Math.sqrt(x * x + z * z) + RH[i]), t = y0 + TOP[i], b = y0 + BOT[i]; if (ey < f ? t - (t - ey) * e < f + .05 : b + (ey - b) * e > f + PANE) continue; } // where its sight line meets the facade at the earliest
      else if (rules.slabs && l >= 0 && l <= LAST && cam.open >> l & 1) { // open floor (exploded view, cutaway): hidden by its own slab from below, by the slab of the next floor from above. The sight line to the nearest and most exposed point decides
        const f = lvY[l], g = l < LAST && levelMask[l + 1] ? lvY[l + 1] : 1e9, below = ey < f; if (below || ey > g) {
          const dh = Math.sqrt(x * x + z * z) + 1e-6, q = Math.min(RH[i] / dh, 1), h = below ? f : g, sl = below ? l : l + 1, t = (1 - q) * (h - ey) / (y0 + (below ? TOP[i] : BOT[i]) - ey), u = (below ? 1 : 1 + q) * (h - ey) / (y0 + (below ? BOT[i] : TOP[i]) - ey); // nearest and farthest crossing
          if (slab(sl, ex + (x - z * q) * t, ez + (z + x * q) * t) && slab(sl, ex + (x + z * q) * t, ez + (z - x * q) * t) && slab(sl, ex + (x - z * q) * u, ez + (z + x * q) * u) && slab(sl, ex + (x + z * q) * u, ez + (z - x * q) * u)) continue; } }
      const nl = assetList[AS[i]].lods.length, a = AS[i] * 4, ds = d * k / S[i]; let mask = nl === 1 || ds < LIM[a] * (1 + BAND) ? 1 : 0; // same distance as in the shader
      for (let j = 1; j < nl; j++) if (ds > LIM[a + j - 1] * (1 - BAND) && (j === nl - 1 || ds < LIM[a + j] * (1 + BAND))) mask |= 1 << j;
      if (!(FL[i] & FLG.MOVES)) mask = d > ONCE && !(FL[i] & FLG.PLANT) ? mask << 4 : mask & 3 | (mask & 12) << 4; /* leaves keep the prepass up to LOD2: without it every layer of the crown would be shaded; moving things need its flag */ LODV[i] = mask; vis++;
    }
    fill(VIEW, false, nearOf, farOf); stats.instances = N; if (end === N) stats.visible = vis; stats.draws = VIEW.draws; stats.tris = Math.round(VIEW.tris); stats.once = Math.round(VIEW.once); stats.updates++;
  }
  const _im = new THREE.Matrix4(); let autoLevel = true, spin = 0; // spin: wider frustum while the camera turns (navigation may move it after this module's update)
  /** caster list of one cascade: 4 side planes + size in shadow texels */
  function cullCascade({ frustum, texel, index }) {
    const t0 = performance.now(), lvY = M.uniforms.uLevelY.value;
    if (cull) { const q = cull.args; frustum.forEach((p, k) => { if (k > 3) return; q[k * 4] = p.x; q[k * 4 + 1] = p.y; q[k * 4 + 2] = p.z; q[k * 4 + 3] = p.w; }); q[23] = ctx.quality.foliage ?? 1; q[30] = texel * 2.5; q[31] = texel * 7; q[32] = texel; for (let l = 0; l < 13; l++) { q[33 + l] = lvY[l] ?? 0; q[46 + l] = levelMask[l]; } cull.cascade(); }
    else for (let i = 0; i < N; i++) {
      LODM[i] = 0; if (!(FL[i] & 1) || thinned(i)) continue; const l = LV[i], r = R[i], inside = FL[i] & 2; if (l >= 0 && !levelMask[l]) continue; if (r < texel * (inside ? 7 : 2.5)) continue; const y = Y[i] + (l >= 0 ? lvY[l] : 0) + (TOP[i] + BOT[i]) * .5; let ok = true;
      for (let k = 0; k < 4; k++) { const p = frustum[k]; if (p.x * X[i] + p.y * y + p.z * Z[i] + p.w < -r * 1.25) { ok = false; break; } } if (!ok) continue; const nl = assetList[AS[i]].lods.length, big = r / texel; LODM[i] = 1 << Math.min(nl - 1, big > 220 ? 0 : big > 60 ? 1 : 2);
    }
    fill(CAST, true, null, null); stats.castCpu = performance.now() - t0;
  }
  ctx.pipeline?.addPass?.('cascade', a => { if (N) cullCascade(a); });
  function update() {
    if (lean) { drawn = performance.now(); spent = 0; if (direct) { moves_ = (ctx.motion?.rest ?? still(ctx.camera)) < CALM && flow.left !== Infinity; sheet(); } turns.shift()?.(); if (store.waiting) store.pump(moves_ ? 1 : FRAME, idle()); }
    if (direct) pieces(drawn); else if (structure) rebuild(); else { if (lean && listed !== built) { plan(); forceView = true; } if (performance.now() > stampAt) paintHeights(); } listed = built; if (!N) { for (const p of pages.values()) for (const S of [p.viewSets, p.castSets]) for (const o of S) if (o.mesh) o.mesh._multiDrawCount = 0; return; }
    const c = ctx.camera; c.updateMatrixWorld(); const e = c.matrixWorld.elements, p = c.projectionMatrix.elements, o = cam.p; if (lean) sharpen(drawn, e[12], e[13], e[14], cam.here, M.uniforms.uLevelLod.value); let open = 0, lift = 0; for (let l = 0; l < 12; l++) { if (M.uniforms.uLevelOpen.value[l] > .01) open |= 1 << l; lift += M.uniforms.uLevelY.value[l] * (l + 1); } const thrift = ctx.motion?.thrift || 0; let moved = forceView || cam.thrift !== thrift || cam.q !== (ctx.quality.key ?? ctx.quality.name) || cam.open !== open || Math.abs(cam.lift - lift) > .02 || Math.abs(p[0] - o[0]) + Math.abs(p[5] - o[1]) + Math.abs(p[8] - o[2]) + Math.abs(p[9] - o[3]) > 1e-4; /* zoom, aspect, lens shift */ { let s = 0; for (let k = 0; k < 11; k++) s += Math.abs(e[k] - cam.e[k]); if (!moved && s < 1e-6 && spin > .02) moved = true; /* at rest again: once more without the margin */ spin = Math.min(.35, s * .6); moved ||= s > .02 || Math.hypot(e[12] - cam.e[12], e[13] - cam.e[13], e[14] - cam.e[14]) > .12; }
    if (cam.q !== (ctx.quality.key ?? ctx.quality.name) && cam.q) { ctx.pipeline?.invalidateShadows?.(); if (foliageOf !== (ctx.quality.foliage ?? 1)) restamp(); } foliageOf = ctx.quality.foliage ?? 1; // another tier leaves out other plants
    if (direct && !twice) { if (!moved) return; due = true; } /* what moves by itself: settle() */ else if (moving) { instTex.set(DATA, LW, Math.ceil(ND * 3 / LW)); posed(); } if (!moved && !moving) return; const t0 = performance.now(), all = moved; if (!due) moving = false; cam.e.set(e); o[0] = p[0]; o[1] = p[5]; o[2] = p[8]; o[3] = p[9]; cam.q = ctx.quality.key ?? ctx.quality.name; cam.open = open; cam.lift = lift; cam.thrift = thrift; forceView = false; if (due) return; cullView(all ? N : ND); if (all) ctx.pipeline?.history?.soften?.(); /* another list or level under a still camera: the frames gathered at rest do not count any more */ stats.cpu = performance.now() - t0;
  }
  /** the pipeline calls it right before it draws: what other modules have moved after this module's update (the cars) belongs into the same picture as their lamps and shadows */
  function settle() { if (structure && !direct || !N) return; if (!moving && !due) return; const t0 = performance.now(), all = due; due = false; if (moving) { moving = false; instTex.set(DATA, LW, Math.ceil(ND * 3 / LW)); posed(); } cullView(all ? N : ND); if (direct) stats.cpu = performance.now() - t0; }
  /** phones: the view has moved, all things have to be looked at again before the next draw. First the view moves and then the cars: until release 43 the models were chosen, and the lists sent, after each of the two */ let due = false; const twice = ctx.params?.get('twice') === '1'; // for comparisons
  /** radius / distance of the largest thing in view that the meshes of a page draw, no further away than `reach` metres. gate.js asks while their shaders are on the way */
  let sized = -1e9; function largest(p, reach) {
    const now = performance.now(); if (now - sized > 250 || p.large === undefined /* a new page */) { sized = now; const c = ctx.camera.matrixWorld.elements, lvY = M.uniforms.uLevelY.value, best = new Float32Array(assetList.length * 4); for (const q of pages.values()) q.large = 0;
      for (let i = 0; i < N; i++) { if (!LODV[i]) continue; const l = LV[i], x = X[i] - c[12], y = Y[i] + (l >= 0 ? lvY[l] : 0) + (TOP[i] + BOT[i]) * .5 - c[13], z = Z[i] - c[14], d = Math.sqrt(x * x + y * y + z * z); if (d - R[i] < reach) for (let m = LODV[i] | LODV[i] >> 4, k = AS[i] * 4, j = 0; j < 4; j++) if (m >> j & 1) best[k + j] = Math.max(best[k + j], R[i] / Math.max(d, .5)); }
      for (const a of assetList) a.lods.forEach((q, j) => { for (const { page } of q.ranges) if (page) page.large = Math.max(page.large, best[a.index * 4 + j]); }); }
    return p.large;
  }
  /** put(material row, distance in m, in view) for the nearest use of every material: which textures are needed first (materials.js) */
  function nearest(put) {
    const c = ctx.camera?.matrixWorld.elements, lvY = M.uniforms.uLevelY.value, n = assetList.length, D = new Float32Array(n * 2).fill(1e9); if (!c) return;
    for (let i = 0; i < N; i++) { const l = LV[i]; if (l >= 0 && !levelMask[l]) continue; const x = X[i] - c[12], y = Y[i] + (l >= 0 ? lvY[l] : 0) + (TOP[i] + BOT[i]) * .5 - c[13], z = Z[i] - c[14], d = Math.max(Math.sqrt(x * x + y * y + z * z) - R[i], 0), k = AS[i] * 2 + (LODV[i] ? 0 : 1); if (d < D[k]) D[k] = d; }
    for (const a of assetList) for (let k = 0; k < 2; k++) if (D[a.index * 2 + k] < 1e9) for (const r of a.rows) put(r, D[a.index * 2 + k], k === 0);
  }
  return { group, add, nearFade: true, remove, release, setVisible, setLevelVisible, setRooms, update, settle, nearest, handles, /** the things that move, as they are drawn in this frame (the first rows of the table) */ moves, assets: registry, missing, levelMask, /** goes up whenever instances or level visibility change */ get version() { return version; }, get stats() { let v = 0, b = 0; for (const p of pages.values()) { v += p.nv; b += p.capI * p.size; for (const n of p.names) b += p.capV * layout[n][4]; } return { ...stats, multiDraw: !!md, pages: pages.size, vertices: v, bufferBytes: b, missing: missing.size }; }, set autoLevel(v) { autoLevel = v; forceView = true; }, invalidate() { forceView = true; }, pages, rules, rust: !!cull /* for tests */ };
}
