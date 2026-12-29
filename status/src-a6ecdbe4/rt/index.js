// The scene for ray traced reflections: gathers coarse geometry, has hierarchies built in a worker, keeps them in the texture that trace.glsl.js walks through.
//   ctx.rt = { uniforms, ready, stats, pick(ray), occluded(ray), sweep(ray, radius), addProxy(what, opts), removeProxy(what), setTransform(what, …), update, refresh() }
// What gets in, without anybody doing anything:
//   · nodes with extras { rt: 'proxy' | 'self' } of every file that goes through materials.prepare (event 'chunk'). On a floor (L00 … L11) they follow it: explode, cutaway. The coarse
//     inside of a floor (…/inner/proxy) makes way for the real one while the camera is there
//   · instances of the instancer outside of the rooms (trees, parked cars, lamps …), from their coarsest LOD, coarser still with the distance from the building
//   · the floor the camera is on (or looks into): shell, partitions, furniture and lamps, so that windows mirror the room at night
//   · the ground from above (ground.js) from nodes `ground/…`
// Moving things call addProxy once and setTransform per frame. Interfaces and examples: src/render/README.md "Ray tracing".
import * as THREE from 'three';
import { G, LAYER } from '../render/globals.js';
import { mergeParts, floats } from '../render/mat_geometry.js';
import { inPoly } from '../render/mat_light.js';
import { rtUniforms as U } from './trace.glsl.js';
import { createScene } from './scene.js';
import { createBuilder } from './builder.js';
import { createGround } from './ground.js';
import { createRelief } from './relief.js';
import { createLeaves, INK } from './leaves.js';
import { createVolume } from './volume.js';
import { writeMaterials, writeOffices, tintsOf, shareLight, paintWords, aliases, closets, WINDOWS } from './tables.js';
import { rowFlags, SQUARES, PAINT_ROW, PAINTS } from './flags.js';
import { lean } from '../core/quality.js';
import { houseOf } from '../core/house.js';

const NONE = 0xffffffff;
const CELLS = { low: 56, medium: 72, high: 112, ultra: 176 };  // how far a ray may go; 99 % of the facade reflections need fewer than 50
// `phone`: with WebGPU phones have the hierarchies too (src/wg/rays), in about 20 MB: cells 10 to 13, ground 11 (../wg/README.md)
const WIDE = 1; // phones: 1 = nodes of two cells with half floats, which their cards read faster (cells.rs in the engine), and better trees. For checks: the parameter `wide`
const TRIANGLES = { phone: 45e3, low: 50e3, medium: 90e3, high: 150e3, ultra: 220e3 }, ROOM = { phone: 26e3, low: 30e3, medium: 45e3, high: 70e3, ultra: 90e3 }; // static world, furniture of one floor
const NEAR = { phone: [4, 8e3], low: [0, 0], medium: [6, 24e3], high: [7, 45e3], ultra: [9, 70e3] }; // around the camera things come from the middle level of their model and not from the coarsest: how far (m), triangles for that
const GREEN = { phone: [5, 6e3], low: [0, 0], medium: [5, 8e3], high: [12, 32e3], ultra: [16, 60e3] }; // plants outside, on the balconies first, then from the walls outwards, are made from the middle level: their coarsest one is a few cards with a picture that rays do not see. How far (m), triangles for that
const ROWS = { phone: 160, low: 128, medium: 208, high: 320, ultra: 448 }; // of 1024 cells (64 kB): room for the old and the new version of what is being replaced; grows if need be
const GROUND = /^(ground\/|site\/(ground|roads|sidewalks|median|yards|soil|curbs|markings|details|floor|steps|beds|lawn|paving)\b)/; // seen from above instead of traced, see ground.js
const SHELL = /^[^/]+\/(?!.*(exterior|facade|proxy|fitout))/, WALLS = /\/fitout/, STUDS = .05; // loose pieces of a floor shell below 5 cm are left out
const COARSE = { error: .02, tiny: .2 }; // phones: shells and site as they are within 2 cm (134,000 -> 34,000 triangles on the ground floor), without loose pieces below 20 cm

export async function create(ctx) {
  const house = houseOf(ctx), { ground, last, typical, common } = house.at, { box: plan, c: middle } = house.extent, GRID = [middle[0] + 3, 60, -middle[1] - 1, 327.68]; /* cube around the building (centre, half size): 100 units per metre */ SQUARES[0] = Math.max(1, Math.ceil(plan[2] / 2)); SQUARES[1] = Math.max(1, Math.ceil(plan[3] / 2)); U.uRtSquares.value.set(...SQUARES, SQUARES[0] * SQUARES[1], common); U.uRtFix.value.set(1 / WINDOWS(plan), 8);
  const { renderer, assets, events, store, params } = ctx, levels = house.levels, M = ctx.materials, det = !!ctx.deterministic;
  const phone = lean && !!ctx.wg, wide = phone && +(params?.get('wide') ?? WIDE) > 0, tier = () => (phone ? 'phone' : ctx.quality.name), once = () => (phone ? 'phone' : (ctx.quality.once || ctx.quality).name); // the budgets above. once: for what is built at the start and then stays, by the card and not by the quality of the first seconds
  const wanted = () => +(params?.get('rt') ?? (phone ? 1 : ctx.quality.rtGlass) ?? 0) > 0, soonest = ms => performance.now() + (det ? 0 : ms), levelIndex = l => M.levelIndex(l);
  let eng = null, starting = null, jobs = 0, dirty = false, live = false, done; const ready = new Promise(ok => { done = ok; });
  const stats = { on: false, worker: '', triangles: { static: 0, room: 0, placed: 0 }, ms: { static: 0, room: 0 }, room: -1, /** how often the content of the room has changed (not only what is near the camera) */ rooms: 0, /** how often the lamps of the floor have changed in the list that rays read, by more than a tenth: whoever averages rays begins anew then */ relit: 0, dropped: 0 };
  /** work that a reproducible screenshot has to wait for */
  const job = (name, run) => assets.track(`rt:${name}:${++jobs}`, () => Promise.resolve().then(run).then(() => {}).catch(e => ctx.report?.('rt ' + name, e)));
  /** builds that wait: `ms` after the latest change, so that files that arrive one after the other are taken together, but at most `most` after the first */
  const todo = { world: { due: Infinity, from: 0 }, room: { due: Infinity, from: 0 } }, ask = (w, ms, most) => { const now = performance.now(); if (w.due === Infinity) w.from = now; w.due = det ? now : Math.min(w.from + most, now + ms); };
  /** long loops on the main thread: `if (due()) await pause()` now and then keeps every piece of them short */
  let since = 0; const due = () => !det && performance.now() - since > 2, pause = () => new Promise(ok => { setTimeout(() => { since = performance.now(); ok(); }); });
  const load = (blob, clear) => { const p = eng.scene.load(blob, clear); if (det) eng.scene.step(1e9); return p; };

  // ================================================================ engine
  function start() {
    return starting ??= job('engine', async () => {
      const module = await WebAssembly.compile(await assets.bin('assets/rt-a1c738ce/rt_wasm_bg.wasm')), scene = await createScene(renderer, module, { grid: GRID, rows: ROWS[once()] || ROWS.high, wg: ctx.wg, small: phone, wide }), builder = await createBuilder(module, { wide });
      eng = { scene, S: scene.S, call: builder.call, ground: null, volume: createVolume(M), relief: createRelief(ctx, job, () => { seenV.mat = -1; eng.ground?.refresh(); }), leaves: createLeaves(ctx, job, async list => { for (const ink of list) await eng.call('tables', { ink }, [ink.px.buffer]); inks += list.length; ask(todo.world, 600, 5000); if (room) ask(todo.room, 600, 5000); }) }; stats.on = true; stats.worker = builder.mode; await tables();
      eng.ground = createGround(ctx, { middle: [GRID[0], GRID[2]], call: builder.call, job, heights: (x0, z0, step, n, y) => eng.S.set_ground(x0, z0, step, n, n, y) }); for (const m of grounds) eng.ground.add(m); if (phone) pour(); ask(todo.world, 300, 5000);
    }).then(() => { if (!eng) done(); });
  }
  /** material flags and palette rows for the worker; sent again when materials were added */
  let sentRows = 0, inks = 0 /* atlases whose colours the worker knows */; async function tables() {
    const { ids, defs } = M.table; if (ids.length === sentRows) return; sentRows = ids.length; const flags = Uint8Array.from(ids, id => rowFlags(id, defs[id]));
    const p = G.uPaletteTex.value?.image, swap = p?.data ? { rows: p.width, data: Int16Array.from({ length: p.width * p.height }, (_, i) => p.data[i * 4]) } : null; const D = M.table.texture.image.data, W = M.table.texture.image.width * 4, glow = Float32Array.from(ids.flatMap((id, i) => { const o = i * W + 8, b = defs[id]?.emit?.beam; return D[o + 3] >= 0 && D[o] + D[o + 1] + D[o + 2] > 0 ? [i, D[o], D[o + 1], D[o + 2], D[o + 3], b ? Math.log(.5) / Math.log(Math.cos(b * Math.PI / 360)) : 1] : []; })); // beam: full angle at half intensity -> exponent of the cosine
    await eng.call('tables', { flags, swap, alias: aliases(M, flags), closet: closets(M.table), glow, inks: { size: INK, of: Uint8Array.from(ids, id => (defs[id]?.atlas ? eng.leaves.number(defs[id].atlas) + 1 : 0)), avg: Float32Array.from({ length: ids.length * 3 }, (_, i) => { const o = (i / 3 | 0) * W + i % 3; return D[o + 20] / Math.max(D[o], .002); }) } });
  }
  const keys = new WeakMap(); let keyNo = 0; /** the same for a geometry and all that share its vertices (the building replaces attributes when it cuts a floor) */
  const keyOf = g => { const p = g.attributes.position, k = keys.get(g) || keys.get(p) || `g${++keyNo}`; keys.set(g, k); keys.set(p, k); return k; };
  /** arrays of a geometry made by mergeParts; anything else is converted first */
  function partOf(g, material) {
    if (!g.attributes.aMat) g = mergeParts([{ geometry: g, material: M.matIndex(material?.name || 'default', material) }], { color: true });
    const a = g.attributes; return { position: a.position.array, normal: a.normal?.array, index: g.index?.array, ids: a.aMat.data.array, uv: a.uv?.array, color: a.color?.array };
  }
  // Phones: the arrays of whatever is drawn go to the graphics card at once and are nowhere else then (world/lib/lean.js), so copies are made in the moment when something arrives. The worker gets them handed over, thins them out and is the only one that keeps something.
  /** a part of its own */ const mine = p => (phone ? Object.fromEntries(Object.entries(p).map(([k, v]) => [k, ArrayBuffer.isView(v) ? v.slice() : v])) : p);
  /** things for the worker, see OPS.keep. Phones: nobody may read these arrays afterwards */
  const keep = (things, more) => eng.call('keep', { things, ...more }, phone ? [...new Set(things.flatMap(([, list]) => list.flatMap(p => Object.values(p).filter(v => ArrayBuffer.isView(v)).map(v => v.buffer))))] : []);
  /** models of the instancer: { low: geometries of the coarsest level, mid: those of the middle one or null }. Computers: the instancer keeps them (`a.low`, `a.mid`) */
  const models = new WeakMap(), BARE = { low: [], mid: null }, sizes = list => list.reduce((n, g) => n + g.index.count / 3, 0), worth = (a, n) => n <= 5000 && a.emit?.channel !== 'street' && (/^assets\/(furniture|geo|people)\//.test(a.path) || (n < 1400 && /^assets\/plants\//.test(a.path))); // as in instancer.js
  const modelOf = a => { if (!phone) return a; const q = models.get(a) || BARE; if (q.at === 1 && !q.mid && worth(a, sizes(q.low))) q.mid = q.low; return q; };
  /** phones: the instancer calls this for every geometry of a level, from fine to coarse, before the arrays go to the graphics card. Only the first time counts, a model that comes back is known */
  function model(a, l, g) {
    if (!phone || !wanted()) return; let q = models.get(a); if (!q) models.set(a, q = { of: a.lods, at: -1, low: [], mid: null }); if (q.of !== a.lods) return; if (q.at !== l) { q.mid = l === 2 && q.at === 1 && worth(a, sizes(q.low)) ? q.low : null; q.low = []; q.at = l; }
    const A = g.attributes, at = k => A[k] && new THREE.BufferAttribute(A[k].array.slice(), A[k].itemSize, A[k].normalized); q.low.push({ attributes: { position: at('position'), normal: at('normal'), uv: at('uv'), color: at('color'), aMat: { data: { array: A.aMat.data.array.slice() } } }, index: { array: g.index.array.slice(), count: g.index.count }, userData: { kind: g.userData.kind } });
  }
  /** the coarsest models of small plants are cards that are in the light all over, but between the leaves of the finest it is dark: they get the mean occlusion of that one, or a bed of lavender is twice as bright in a mirror */
  function shaded(a, g) { const p = partOf(g), C = p.color; if (!(a.deep > 0) || !C || !/^leaf/.test(g.userData.kind)) return p; let s = 0; for (let i = 3; i < C.length; i += 4) s += C[i]; const k = (a.deep + .1) * 255 * (C.length / 4) / Math.max(s, 1); return k > .97 ? p : { ...p, color: C.map((v, i) => (i % 4 === 3 ? v * k : v)) }; }
  /** proxies come without the "inside the building" bit of the drawn meshes (markInside in materials.js). Returns the share of vertices inside */
  const marked = new WeakMap(); function markInside(g, level) {
    if (!house.closed(level)) return 0; if (marked.has(g)) return marked.get(g); const P = g.attributes.position.array, N = g.attributes.normal?.array, I = g.attributes.aMat?.data.array, c = P.length / 3, k = .12 / 32767; let n = 0;
    if (N && I) for (let i = 0; i < c; i++) if (M.light.inside(level, P[i * 3] + N[i * 4] * k, -(P[i * 3 + 2] + N[i * 4 + 2] * k))) { I[i * 2 + 1] |= 32768; n++; } marked.set(g, n / c); return n / c;
  }

  // ================================================================ placed things: one hierarchy per shape, one instance per copy
  const shapes = new Map(), placed = new Set(), byObject = new Map(), MOVES = new Float32Array(6 * 512);
  function shape(key, parts) { // parts: () => [part …] or the name of a thing that the worker has
    let s = shapes.get(key); if (!s) { shapes.set(key, s = { key, users: 0, id: null, tris: 0, load: null }); s.load = async () => { const list = await parts(); if (!list?.length || !s.users) return; const { out } = await eng.call('build', { list: [typeof list === 'string' ? { key: list } : { parts: list }] }); const id = await load(out); s.load = null; if (!s.users) { if (id !== null) eng.S.drop_blas(id); return; } s.id = id; s.tris = out[3] || 0; stats.triangles.placed += s.tris; }; }
    s.users++; return s;
  }
  const release = s => { if (--s.users > 0) return; shapes.delete(s.key); if (s.id !== null) { eng.S.drop_blas(s.id); s.id = null; stats.triangles.placed -= s.tris; } };
  /** t: { shape, at: [x, y, z, yaw°, scale], on, words, follow: Object3D | null, free: need not be in the scene } */
  function put(t) { t.item = -1; t.sent = [NaN, 0, 0, 0, 0]; t.shown = false; placed.add(t); return t; }
  function take(t) { if (!placed.delete(t)) return; if (t.item >= 0) { eng.S.drop_item(t.item); dirty = true; } release(t.shape); }
  const seen = (o, free) => { let p = o.layers.mask === 1 << LAYER.PROXY ? o.parent : o; for (; p; p = p.parent) { if (!p.visible) return false; if (p === ctx.scene) return true; } return !!free; };
  /** bit 16 of the third word: drives right now (mirror images may not average it over time) */
  function goes(t, on) { t.goes = on; t.words[2] = on ? t.words[2] | 65536 : t.words[2] & ~65536; eng.S.set_words(t.item, t.words); dirty = true; }
  function follow() {
    let n = 0; const S = eng.S; for (const t of placed) {
      const s = t.shape; if (s.id === null) { if (s.load && !s.busy) { s.busy = true; job('shape', s.load); } continue; }
      const on = t.on && (!t.follow || seen(t.follow, t.free)) && !(t.inner && room?.thing.on && room.thing.item >= 0 && t.level === room.level); if (t.follow && on) { const e = t.follow.matrixWorld.elements; t.at[0] = e[12]; t.at[1] = e[13]; t.at[2] = e[14]; t.at[3] = Math.atan2(-e[2], e[0]) * 180 / Math.PI; t.at[4] = Math.hypot(e[0], e[1], e[2]); }
      if (t.item < 0) { if (!on) continue; t.item = S.add_item(s.id, ...t.at, t.words); t.at.forEach((v, i) => { t.sent[i] = v; }); t.shown = dirty = true; continue; }
      if (on !== t.shown) { S.show_item(t.item, on); t.shown = on; dirty = true; } if (!on) continue;
      const a = t.at, b = t.sent; if (Math.abs(a[0] - b[0]) + Math.abs(a[1] - b[1]) + Math.abs(a[2] - b[2]) < 1e-4 && Math.abs(a[3] - b[3]) < 1e-3 && a[4] === b[4]) { if (t.goes && ++t.goes > 8) goes(t, 0); continue; } if (!t.goes) goes(t, 1); t.goes = 1;
      MOVES[n * 6] = t.item; for (let i = 0; i < 5; i++) MOVES[n * 6 + 1 + i] = b[i] = a[i]; dirty = true; if (++n === 512) { S.move_items(MOVES); n = 0; }
    }
    if (n) S.move_items(MOVES.subarray(0, n * 6));
  }

  // ================================================================ files: event 'chunk' of materials.prepare
  const fixed = new Map(), shells = new Map(), grounds = new Set(); let staticId = null, outside = 0; // fixed: mesh -> { key, part }
  /** the stand-in of the ground floor ends 47 cm below the next storey (under the edge of the terrace), the drawn façade beside the terrace does not: through that gap one saw the lit slab all along the street */
  const stretch = m => { if (house.id !== 'status') return; const P = m.geometry.attributes.position.array, top = levels[1]?.ffl; if (/^L00/.test(m.name) && Math.abs(top - 6.9) < .01) for (let i = 1; i < P.length; i += 3) if (P[i] > 6.39 && P[i] < 6.43 && Math.abs(P[i] - 6.42) > .002) P[i] += .474; };
  /** the stand-in of the façade lacks the portal over the entrance: its triangles from the drawn frames, whose corners know already which side of the glass they are on */
  function portal(m) {
    if (house.id !== 'status') return; const A = m.geometry.attributes, I = m.geometry.index?.array, P = A.position.array, ids = A.aMat?.data.array, rows = ['bronze_dark', 'alu_dark'].map(n => M.matIndex(n)), at = new Map(), index = []; if (!I || !ids || byObject.has(m)) return;
    const here = i => P[i * 3] > -1.6 && P[i * 3] < 1.7 && P[i * 3 + 2] < -19.2 && P[i * 3 + 2] > -22.5; for (let t = 0; t < I.length; t += 3) if (rows.includes(ids[I[t] * 2]) && here(I[t]) && here(I[t + 1]) && here(I[t + 2])) for (let k = 0; k < 3; k++) { const i = I[t + k]; if (!at.has(i)) at.set(i, at.size); index.push(at.get(i)); }
    if (!index.length) return; const pick = (a, n) => { if (!a) return undefined; const o = new a.constructor(at.size * n); for (const [i, k] of at) for (let c = 0; c < n; c++) o[k * n + c] = a[i * n + c]; return o; }, part = { position: pick(P, 3), normal: pick(A.normal?.array, 4), index: Uint32Array.from(index), ids: pick(ids, 2), uv: pick(A.uv?.array, 2), color: pick(A.color?.array, 4) };
    byObject.set(m, put({ shape: shape(`${keyOf(m.geometry)}#portal`, () => [part]), at: [0, 0, 0, 0, 1], on: true, words: new Uint32Array([0, 0, 128 << 8, 0, 0, 0, 0, 0]), follow: m, free: false, inner: false, level: 0 }));
  }
  events?.addEventListener('chunk', ({ detail: { res, opts } }) => {
    const drawn = [...res.meshes, ...res.glass]; for (const m of res.meshes) if (/^L00\/exterior/.test(m.name)) portal(m); for (const m of res.proxies) stretch(m); for (const m of res.proxies) register(m, false); for (const m of drawn) if (m.userData.rt === 'self' && !GROUND.test(m.name)) register(m, false);
    for (const m of drawn) {
      const { level = -1, rt } = m.userData; if (rt === 'ground' || GROUND.test(m.name)) { if (!m.name.endsWith('#glass')) { grounds.add(m); eng?.ground?.add(m); } continue; } if (level < 0 || !(SHELL.test(m.name) || WALLS.test(m.name))) continue;
      if (!house.closed(level)) continue; if (!shells.has(level)) shells.set(level, []); const key = keyOf(m.geometry); shells.get(level).push({ key, walls: WALLS.test(m.name), officeAdd: opts.office || 0, mesh: m }); if (!parts.has(key) && !sent.has(key)) { const q = m.geometry.attributes.uv1?.array, lm = !!q && !!M.bake.holder(levels[level].id); parts.set(key, mine({ ...partOf(m.geometry), uv: lm ? Float32Array.from(q, v => v / 65535) : undefined, lm })); } ask(todo.room, 400, 1500);
    }
    if (phone && eng) pour();
  });
  const parts = new Map(), sent = new Set(); // vertex data of floor shells: kept here until somebody goes to that floor (phones: until the worker runs), then in the worker
  /** the shells that are still here go to the worker. level: only those of that floor */
  async function pour(level = -1) {
    const things = [], tidy = []; for (const [l, list] of shells) if (level < 0 || l === level) for (const s of list) if (parts.has(s.key)) { (s.walls ? things : tidy).push([s.key, [parts.get(s.key)]]); parts.delete(s.key); sent.add(s.key); }
    await Promise.all([tidy.length && keep(tidy, phone ? COARSE : { tiny: STUDS }), things.length && keep(things)]);
  }
  /** phones: the storey was left, its fittings are gone (building.js, interiors.js) */
  const tidyUp = level => { const list = shells.get(level) || [], old = list.filter(s => !s.mesh.geometry.attributes.position); if (!old.length) return; const left = list.filter(s => !old.includes(s)), keys = old.map(s => s.key).filter(k => !left.some(s => s.key === k)); shells.set(level, left); for (const k of keys) { sent.delete(k); parts.delete(k); } if (keys.length) eng.call('drop', { keys }); };
  /** stand-ins are never drawn: nobody else needs their arrays */ const ours = m => (m.layers.mask === 1 << LAYER.PROXY ? partOf(m.geometry, m.material) : mine(partOf(m.geometry, m.material)));
  /** a mesh of a file: static world, or an instance that follows its floor */
  function register(m, free) {
    if (byObject.has(m) || fixed.has(m)) return byObject.get(m) || null; const level = m.userData.level ?? -1, key = keyOf(m.geometry);
    if (level >= 0) { const inner = markInside(m.geometry, level) > .5, part = shapes.has(key) ? null : ours(m), t = put({ shape: shape(key, () => [part]), at: [0, 0, 0, 0, 1], on: true, words: new Uint32Array([0, 0, level | 128 << 8, m.userData.office || 0, 0, 0, 0, 0]), follow: m, free, inner, level }); byObject.set(m, t); return t; }
    const b = m.geometry.boundingBox || (m.geometry.computeBoundingBox(), m.geometry.boundingBox); m.updateWorldMatrix(true, false); _b.copy(b).applyMatrix4(m.matrixWorld); if (Math.max(Math.abs(_b.min.x - GRID[0]), Math.abs(_b.max.x - GRID[0]), Math.abs(_b.min.z - GRID[2]), Math.abs(_b.max.z - GRID[2])) > GRID[3]) { stats.dropped++; return null; } // far away: the environment shows it
    fixed.set(m, { key, part: ours(m), free }); ask(todo.world, phone ? 2500 : Math.max(600, stats.ms.static), phone ? 12000 : 5000); return null;
  }
  const _b = new THREE.Box3(), _m = new THREE.Matrix4();

  // ================================================================ instances of the instancer
  const seedOf = (x, y, i) => { let h = Math.imul((x * 1000) | 0, 73856093) ^ Math.imul((y * 1000) | 0, 19349663) ^ Math.imul(i + 1, 83492791); h ^= h >>> 13; h = Math.imul(h, 1540483477); h ^= h >>> 15; return (h >>> 0) / 4294967296; }; // as in instancer.js: the same shade as the drawn copy
  /** wanted size: the instancer moves the borders only, here the whole thing is stretched */
  const scaled = (a, s, wd) => { if (!wd) return [s, s, s]; const kx = wd[0] / (a.hx * 2), kz = wd[1] / (a.hz * 2); if (a.stretch) return [kx, s, a.stretch === 'wd' ? kz : s]; const k = Math.abs(kx / s - 1) > .06 ? s * Math.sqrt(Math.max(.4, kx / s * kz / s)) : s; return [k, k, k]; };
  /** Round lamps are bright and hang where everybody looks, eight corners would show in every pane: in the room they are made from their middle level (`a.mid` of the instancer). The same for round tables, pots and the revolving door, if there are only a few */
  const wheels = new WeakMap(), isWheel = a => { if (!modelOf(a).mid || isRound(a) || a.hx < .2 || Math.abs(a.hx - a.hz) > .05 * a.hx) return false; if (wheels.has(a)) return wheels.get(a); const R = Math.max(a.hx, a.hz) * .93, sides = new Set(); for (const { attributes: { position: p } } of modelOf(a).mid) for (let i = 0; i < p.count; i++) { const x = p.getX(i), z = p.getZ(i); if (Math.hypot(x, z) > R) sides.add(Math.floor(Math.atan2(z, x) * 12 / Math.PI)); } wheels.set(a, sides.size > 18); return sides.size > 18; };
  /** plants of the rooms: at their coarsest they are boxes with a picture of leaves on them, and rays do not see the picture */
  const plants = new WeakMap(), isPlant = a => { if (!modelOf(a).mid) return false; if (!plants.has(a)) { const row = M.matIndex('fol_indoor'); plants.set(a, modelOf(a).mid.some(({ attributes: { aMat: { data: { array: I } } } }) => { for (let i = 0; i < I.length; i += 2) if (I[i] === row) return true; return false; })); } return plants.get(a); };
  const greens = new WeakMap(), isGreen = a => { if (!modelOf(a).mid) return false; if (!greens.has(a)) greens.set(a, modelOf(a).mid.some(({ attributes: { aMat: { data: { array: I } } } }) => /^fol_/.test(M.table.ids[I[0]]))); return greens.get(a); };
  /** items with `green` = distance from the walls get about 150 triangles each: the worker shares by weight. Returns what they need */
  const keepGreen = (items, budget) => { const [reach, most] = GREEN[once()] || GREEN.high, sum = items.reduce((s, i) => s + i.weight, 0); let left = most; for (const i of items.filter(i => i.green < reach).sort((a, b) => a.green - b.green)) { const n = Math.min(150, i.a.tris[1]); if (n > left) break; left -= n; i.mid = true; i.weight = 130 * sum / budget; } return most - left; };
  const rounds = new WeakMap(), isRound = a => { if (!modelOf(a).mid || !isLamp(a) || a.hx < .12 || Math.abs(a.hx - a.hz) > .02 * a.hx) return false; if (rounds.has(a)) return rounds.get(a); const sides = new Set(); for (const { attributes: { normal: { array: N, itemSize: s } } } of modelOf(a).low) for (let i = 0; i < N.length; i += s) if (Math.hypot(N[i], N[i + 2]) > 16384) sides.add(Math.round(Math.atan2(N[i + 2], N[i]) * 3)); rounds.set(a, sides.size > 5); return sides.size > 5; };
  /** where there are only a few round things they stay as they are: made coarser they would be as angular as before. Returns the triangles they need */
  const keepRound = (items, round) => { let extra = 0; for (const [a, n] of round) if (n > 12 && !isLamp(a)) round.delete(a); for (const i of items) if (round.has(i.a)) { const few = round.get(i.a) < 13; i.mid = true; i.weight *= few ? 30 : 4; extra += few ? i.a.tris[1] : 200; } return Math.min(extra, 16e3); };
  /** what stands near the camera, the nearest first; things of another room count as 3 m further away. Returns the triangles it needs */
  const keepNear = (items, level) => { const [reach, most] = NEAR[tier()] || NEAR.high, { x, z } = eye, here = squares(level)[(Math.max(0, -z / 2) | 0) * SQUARES[0] + (Math.max(0, x / 2) | 0)] ?? 0; let left = most; for (const [, i] of items.filter(i => modelOf(i.a).mid).map(i => [Math.hypot(i.it[0] - x, i.it[1] + z) - i.a.r * i.it[4] + ((i.word & 32767) === here ? 0 : 3), i]).filter(q => q[0] < reach).sort((a, b) => a[0] - b[0])) { const n = i.a.tris[1]; if (n > left) continue; left -= n; i.mid = true; i.weight = 1e6; } return most - left; };
  /** people stay as they are at their coarsest (about 250 triangles): with 60 they lose head and legs, and everybody knows what a mirror image of a person looks like. Outside whoever stands less than `reach` metres from the walls, where shop windows and doors mirror them, comes from the middle level. Call it last, the other rules share by weight. Returns the triangles they need */
  const keepPeople = (items, reach = 0) => { let n = 0; for (const i of items) if (!i.mid && i.a.path.startsWith('assets/people/')) { i.mid = !!modelOf(i.a).mid && away(i.it[0], i.it[1]) < reach && n < 36e3; i.weight = 1e6; n += i.a.tris[i.mid ? 1 : 2]; } return n; };
  /** what stands in the line of the façade, the revolving door: a part in the world, every corner of which knows whether it is in the room or outside. halves: key -> triangles, of those the worker has */
  const halves = new Map(), astride = (a, [x, y, , , s]) => { let n = 0; for (let k = 0; k < 8; k++) n += M.light.inside(ground, x + a.hx * s * .8 * Math.cos(k * .785), y + a.hx * s * .8 * Math.sin(k * .785)) ? 1 : 0; return n > 1 && n < 7; };
  function half(a, [x, y, z, rot, s]) {
    const c = Math.cos(rot * Math.PI / 180), q = Math.sin(rot * Math.PI / 180), k = .12 / 32767; return modelOf(a).mid.map(g => {
      const p = partOf(g), F = p.position, B = p.normal, P = new Float32Array(F.length), N = new B.constructor(B.length), ids = p.ids.slice(); for (let i = 0; i < F.length / 3; i++) { const u = F[3 * i], w = F[3 * i + 2], e = B[4 * i], f = B[4 * i + 2]; P[3 * i] = x + s * (c * u + q * w); P[3 * i + 1] = z + s * F[3 * i + 1]; P[3 * i + 2] = -y + s * (c * w - q * u); N[4 * i] = c * e + q * f; N[4 * i + 1] = B[4 * i + 1]; N[4 * i + 2] = c * f - q * e; if (M.light.inside(ground, P[3 * i] + N[4 * i] * k, -(P[3 * i + 2] + N[4 * i + 2] * k))) ids[2 * i + 1] |= 32768; }
      return { ...p, position: P, normal: N, ids }; });
  }
  const assetsSent = new Set(), partsOf = (a, mid) => { const q = modelOf(a), list = (mid ? q.mid : q.low).map(g => shaded(a, g)); if (!phone) return list; for (const f of [isRound, isWheel, isPlant, isGreen]) f(a); /* they want to see the arrays */ return isWheel(a) && a.hx > 1 ? list.map(mine) /* half() */ : list; };
  /** copies for `build` in the worker, which chooses their level of detail. items: [{ a: asset, it: item, up: height of its floor, weight, word, mid: from its middle level }]; fine: whatever glows as it is */
  async function copies(items, budget, fine = false) {
    const index = new Map(), names = [], data = new Float32Array(items.length * 12); let fresh = [], o = 0; const send = async () => { const things = fresh; fresh = []; if (things.length) await keep(things); };
    for (const { a, it: [x, y, z, rot, s, variant, wd, no], up, weight, word, mid } of items) {
      const key = mid ? `${a.path}#1` : a.path; if (!index.has(key)) { index.set(key, index.size); names.push(key); if (!assetsSent.has(key)) { assetsSent.add(key); fresh.push([key, partsOf(a, mid)]); if (fresh.length > (phone ? 0 : 23)) await send(); } }
      if (!(o % 768) && due()) await pause();
      const [sx, sy, sz] = scaled(a, s, wd);
      data[o] = index.get(key); data[o + 1] = x; data[o + 2] = z + up; data[o + 3] = -y; data[o + 4] = rot * Math.PI / 180; data[o + 5] = sx; data[o + 6] = sy; data[o + 7] = sz; data[o + 8] = weight; data[o + 9] = seedOf(x, y, no); data[o + 10] = variant & 7; data[o + 11] = word; o += 12;
    }
    await send(); return { keys: names, data, budget, fine };
  }
  const box = M.light.outlines?.[typical] || [plan.slice(0, 2), plan.slice(2)].map(p => p.map(Math.round)), [x0, x1, y0, y1] = [0, 1].flatMap(k => [Math.min(...box.map(p => p[k])), Math.max(...box.map(p => p[k]))]), away = (x, y) => Math.hypot(Math.max(x0 - x, 0, x - x1), Math.max(y0 - y, 0, y - y1));
  const sizeOf = (a, it) => a.r * it[4] / (away(it[0], it[1]) + 15); // seen from the building
  const isLamp = a => !!a.emit && a.emit.channel !== 'street', inside = (h, it) => h.level >= 0 && (h.inside ?? M.light.inside(h.level, it[0], it[1])), levelY = l => (l >= 0 ? M.uniforms.uLevelY.value[l] : 0);
  function* instances(level) { for (const h of ctx.instancer?.handles || []) { if (!h.visible || h.dynamic || (level >= 0 ? h.level !== level : h.level >= 0 && !ctx.instancer.levelMask[h.level])) continue; for (const [a, items] of h.parts) if (a.state === 'ready' && modelOf(a).low?.length) for (const it of items) if (inside(h, it) === level >= 0) yield { h, a, it }; } }

  // ================================================================ static world
  let building = false, lifted = false; async function buildStatic() {
    building = true; todo.world.due = Infinity; try {
      await tables(); const list = [], items = [], round = new Map(); let own = 0, n = 0, s = 7, late = false;
      for (const [m, f] of fixed) { if (!f.free && !seen(m, false)) { let top = m; while (top.parent) top = top.parent; if (top !== ctx.scene) late = true; continue; } if (f.part) { own += f.tris = (await keep([[f.key, [f.part]]], phone ? { error: COARSE.error } : undefined)).out[0]; f.part = null; } else own += f.tris; m.updateWorldMatrix(true, false); list.push({ key: f.key, matrices: new Float32Array(m.matrixWorld.elements) }); }
      todo.world.due = Infinity; if (late) ask(todo.world, 400, 5000); // meshes that came during that loop are in it
      since = performance.now(); for (const { h, a, it } of instances(-1)) { if (!(++n & 63) && due()) await pause(); const size = sizeOf(a, it); if (size < .004) continue; s = mark(s, a, it); if (a.hx > 1 && (h.level < 0 || h.level === ground) && away(it[0], it[1]) < 1 && isWheel(a) && astride(a, it)) { const key = `${a.path}@${it[0]},${it[1]}`; if (!halves.has(key)) halves.set(key, (await keep([[key, half(a, it)]])).out[0]); own += halves.get(key); list.push({ key }); continue; } items.push({ a, it, up: levelY(h.level), weight: size * size, word: -1, green: isGreen(a) ? (h.level < 0 ? away(it[0], it[1]) : -1) - a.r * it[4] : 1e9 }); if (away(it[0], it[1]) < 2 && isWheel(a)) round.set(a, (round.get(a) || 0) + 1); }
      outside = s; lifted = items.some(q => q.up); const most = Math.max(20e3, (TRIANGLES[once()] || TRIANGLES.high) - own), extra = keepGreen(items, most) + keepRound(items, round) + keepPeople(items, { high: 6, ultra: 10 }[once()] || 0), { out, ms } = await eng.call('build', { list, copies: await copies(items, most + extra), grid: new Float32Array(GRID), passes: wide ? 3 : 1 }), id = await load(out, phone ? () => { if (staticId === null) return; eng.S.set_fixed(NONE); eng.S.drop_blas(staticId); staticId = null; dirty = true; } /* no room for both: the old one goes first */ : null), old = staticId; staticId = id; eng.S.set_fixed(id ?? NONE); if (old !== null) eng.S.drop_blas(old); dirty = true;
      stats.triangles.static = out[3] || 0; stats.ms.static = Math.round(ms); stats.copies = items.length;
    } finally { building = false; seenV.inst = -1; } // what came in the meantime is found by the next scan
  }

  // ================================================================ the room around the camera
  let room = null, focus = -1, focusAt = 0, next = -1, roomBusy = false, restedAt = 0; const eye = new THREE.Vector3(), spot = new THREE.Vector3(); // eye: where the camera was when it was chosen what is near
  /** the camera has gone so far that other things are near now; while it moves nobody sees the difference as well */
  function strayed(now) { const p = ctx.camera.position; if (spot.distanceToSquared(p) > 1e-6) { spot.copy(p); restedAt = now; } if (!(NEAR[tier()]?.[0] > 0) || eye.distanceTo(p) < (det || now - restedAt > 400 ? 1.5 : 4.5)) return false; eye.copy(p); return true; }
  /** the floor whose inside can be reflected: where the camera is, else the one that is open for a look from above */
  function focusLevel() {
    const p = ctx.camera.position; for (let l = 0; l <= last; l++) { const y = levelY(l); if (p.y > y && p.y < y + levels[l].air && M.light.inside(l, p.x, -p.z)) return l; }
    const open = store?.get('cutaway'); return open ? levelIndex(open) : -1;
  }
  // ---------- lights of that floor: whatever glows in it, as the engine finds it in the meshes (lights.rs); for shaders rtLight…, rtLamp… in trace.glsl.js
  const plans = new Map(); /** office number per square of the table, 0 = common areas, 255 = outside of the building */
  const squares = level => { let q = plans.get(level); if (!q) { const rooms = (ctx.offices || []).filter(o => o.level === levels[level].id && o.poly?.length > 2), [nx, ny] = SQUARES, spots = [[1, 1], [.1, .1], [1.9, .1], [1.9, 1.9], [.1, 1.9]]; plans.set(level, q = Uint8Array.from({ length: nx * ny }, (_, i) => { const x = (i % nx) * 2, y = (i / nx | 0) * 2; return spots.some(([a, b]) => M.light.inside(level, x + a, y + b)) ? rooms.find(o => inPoly(o.poly, x + 1, y + 1))?.index || 0 : 255; })); } return q; };
  /** what glows of an asset, placed as in the asset (finest level: `a.glow` of the instancer) */
  const glowing = a => a.glow.map(({ position, index, matrix: { elements: k }, material }) => { const P = floats(position, 3), q = new Float32Array(P.length); for (let i = 0; i < P.length; i += 3) for (let c = 0; c < 3; c++) q[i + c] = k[c] * P[i] + k[4 + c] * P[i + 1] + k[8 + c] * P[i + 2] + k[12 + c]; return { position: q, index: index && Uint32Array.from(index.array), material }; });
  const glowSent = new Set(); let lampId = null, lampNo = 0, lampsDue = false; async function lightsOf(level, shell) {
    const keys = [], at = new Map(), copies = [], fresh = []; for (const h of ctx.instancer?.handles || []) if (h.level === level && (h.visible || h.light)) for (const [a, items] of h.parts) {
      if (a.state !== 'ready' || !a.glow) continue; if (!at.has(a)) { at.set(a, keys.push(a.path) - 1); if (!glowSent.has(a.path)) { glowSent.add(a.path); fresh.push([a.path, glowing(a)]); a.glow.length = 0; } }
      for (const [x, y, z, rot, s, variant, wd] of items) if (!(variant & 8)) copies.push(at.get(a), x, z, -y, rot * Math.PI / 180, ...scaled(a, s, wd), h.office); // & 8: switched off
    }
    for (const { key, officeAdd } of shell) copies.push(keys.push(key) - 1, 0, 0, 0, 0, 1, 1, 1, -1 - officeAdd);
    if (fresh.length) await eng.call('lights', { things: fresh }); await eng.call('lamps', { keys: shell.map(q => q.key) }); return { keys, copies: Float32Array.from(copies), here: squares(level), nx: SQUARES[0] };
  }
  let lampsAs = ''; /** dimmers and colours of the lamps on that floor as they are now */
  const lampsNow = () => { const D = G.uOfficeTex.value.image.data, tint = tintsOf(M); return (ctx.offices || []).filter(q => q.level === levels[room?.level]?.id).map(q => [D[q.index * 4 + 1], ...Array.from(tint(q.index), v => v.toFixed(2))]).join(); };
  let lit = null; const relit = dim => { let c = lit ? 0 : 1; if (lit) for (const { index: r, level } of ctx.offices || []) if (level === levels[room?.level]?.id) for (let k = 0; k < 3; k++) { const a = dim[r * 4 + k] * dim[r * 4 + 3], b = lit[r * 4 + k] * lit[r * 4 + 3]; c = Math.max(c, Math.abs(a - b) / Math.max(a, .1)); } if (c > .1) { lit = dim; stats.relit++; } };
  async function writeLamps() {
    lampsDue = false; lampsAs = lampsNow(); const no = ++lampNo, D = G.uOfficeTex.value.image.data, tint = tintsOf(M), dim = new Float32Array(G.uOfficeCount.value * 4); for (let r = 0; r < dim.length / 4; r++) { dim.set(tint(r), r * 4); dim[r * 4 + 3] = D[r * 4 + 1] / 255; }
    const as = dim.slice(), { out } = await eng.call('lampTable', { dim }), id = await load(out); if (no !== lampNo) { if (id !== null) eng.S.drop_blas(id); return; }
    const old = lampId; lampId = id; U.uRtRoom.value.y = id === null ? 0 : eng.S.first(id); stats.lamps = id === null ? 0 : out[14]; if (old !== null) eng.S.drop_blas(old); relit(as);
  }
  const palettesOf = level => { const o = G.uOfficeTex.value.image.data; return (ctx.offices || []).filter(q => q.level === levels[level]?.id).map(q => o[q.index * 4]).join(); };
  /** phones: is everything that closes the rooms of a storey here, its shell and the partitions of all offices? Mirror images begin in rooms only then (src/wg/rays) */
  const standing = new Set(); let asked = false; function whole(level) {
    if (!asked && ctx.building?.floors) { asked = true; for (const f of ctx.building.floors) f.ready?.then(() => standing.add(f.i)); } if (!standing.has(level)) return false; const id = levels[level].id; if (level === ground || !house.closed(level) || !(ctx.offices || []).some(o => o.level === id && o.index > 0)) return true;
    const F = ctx.interiors?.floors?.get(id); return !!F && !F.dirty && F.rooms.every(r => r.layout || r.bare);
  }
  const signature = level => { let n = 0, s = 0; if (phone) for (const m of ctx.interiors?.proxies?.(levels[level].id) || []) s = Math.imul(s, 31) + m.geometry.drawRange.count | 0; for (const { h, a, it } of instances(level)) { n++; s = (Math.imul(s, 31) + it[0] * 100 + it[1] * 7919 + it[3] * 13 + a.index * 101 + h.office) | 0; } return [level, n, s, inks, palettesOf(level), layouts, shells.get(level)?.length || 0].join('|'); };
  let layouts = 0; events?.addEventListener('layout-changed', () => { layouts++; ask(todo.room, 120, 600); });
  /** phones: no room for two */ const forget = () => { if (room) { take(room.thing); room = null; } };
  async function buildRoom(level) {
    roomBusy = true; todo.room.due = Infinity; try {
      const base = signature(level), sig = `${base}|${eye.toArray().map(v => v.toFixed(1))}|${ctx.quality.name}`, same = room?.base === base, closed = phone && whole(level); if (room?.sig === sig) { room.whole = closed; return; } await tables(); const id = levels[level].id, list = [], items = [], walls = ctx.interiors?.proxies?.(id) || [], round = new Map();
      if (phone) { tidyUp(level); if (room && room.level !== level) forget(); } await pour(level); for (const s of shells.get(level) || []) if (!s.walls && sent.has(s.key)) list.push({ key: s.key, officeAdd: s.officeAdd }); const lights = same || phone ? undefined : await lightsOf(level, list.slice()); // same: the camera has only gone on, their table stays
      for (const m of walls) { const g = m.geometry, n = Math.min(g.drawRange.count, g.index?.array?.length || 0); if (n && sent.has(keyOf(g))) list.push({ key: keyOf(g), index: g.index.array.slice(0, n), officeAdd: m.userData.office || 0 }); }
      for (const { h, a, it } of instances(level)) { const r = a.r * it[4]; if (r < .12 && !(phone ? a.emit : a.glow)) continue; items.push({ a, it, up: 0, weight: Math.max(r * r, .02), word: 32768 | h.office, mid: isPlant(a) }); if (isRound(a) || isWheel(a)) round.set(a, (round.get(a) || 0) + 1); }
      if (!list.length && !items.length) return; const extra = keepRound(items, round) + keepNear(items, level) + keepPeople(items), { out, ms } = await eng.call('build', { list, copies: await copies(items, (ROOM[tier()] || ROOM.high) + extra, true), passes: wide ? 1 : 0, lights, error: phone ? COARSE.error : 0, offices: Uint8Array.from({ length: G.uOfficeCount.value }, (_, i) => G.uOfficeTex.value.image.data[i * 4]) });
      const blas = await load(out, phone ? forget : null); if (blas === null) return; const old = room; room = { level, sig, base, whole: closed, thing: put({ shape: { id: blas, key: `room${++jobs}`, users: 1, tris: 0 }, at: [0, levelY(level), 0, 0, 1], on: true, words: new Uint32Array([0, 0, level | 128 << 8, 0, 0, 0, 0, 0]), follow: null }) }; if (old) take(old.thing); if (!same && !phone) await writeLamps(); ctx.pipeline?.history?.soften(same ? 1e3 : 2); // both rooms change in the same top level; the averages forget the old one
      stats.triangles.room = out[3]; stats.triangles.near = extra; stats.ms.room = Math.round(ms); stats.room = level; if (!same) stats.rooms++;
    } finally { roomBusy = false; }
  }

  // ================================================================ interface for moving things
  /**
   * what: Mesh / Object3D (its triangles, following its matrixWorld and visibility unless opts.at is given), asset path or catalogue id (coarsest LOD of the instancer's asset),
   *       { boxes: [[x, y, z, w, h, d, material, yaw° = 0] …] } (metres, y up, relative to the thing), { parts: [{ position, index, uv, color, material: id }], key }.
   * opts: { at: [x, y, z, yaw° = 0, scale = 1] (three.js world), paint: variant 0-7, level: 0-11 | id, fixed: true = part of the static world, visible }
   * Returns a handle { set(x, y, z, yaw, scale), show(on), paint(variant), remove() }, or null for meshes that become part of the static world.
   */
  function addProxy(what, opts = {}) {
    if (byObject.has(what)) return byObject.get(what).handle || null; const o3 = what?.isObject3D ? what : null; if (o3?.isMesh && !opts.at && (opts.fixed || (o3.geometry.attributes.aMat && (o3.userData.level ?? -1) < 0 && !opts.moving))) { register(o3, true); return null; }
    let key, make; if (typeof what === 'string') { key = `a:${what}`; make = async () => { const a = ctx.instancer?.assets.get(what) || await assetOf(what); if (!phone) return a?.low?.map(g => partOf(g)); if (!a || !modelOf(a).low.length) return null; if (!assetsSent.has(a.path)) { assetsSent.add(a.path); await keep([[a.path, partsOf(a, false)]]); } return a.path; }; }
    else if (what?.boxes) { key = `b:${JSON.stringify(what.boxes)}`; make = () => boxes(what.boxes); }
    else if (what?.parts) { key = `p:${what.key ?? ++keyNo}`; make = () => what.parts.map(p => (typeof p.material === 'string' ? { ...p, material: M.matIndex(p.material) } : p)); }
    else if (o3) { const one = o3.isMesh && !o3.children.length; key = one ? keyOf(o3.geometry) : `o:${++keyNo}`; const list = one ? [partOf(o3.geometry, o3.material)] : gather(o3); make = () => list; } else throw new Error('rt.addProxy: mesh, asset path, { boxes } or { parts }');
    const level = opts.level === undefined ? o3?.userData.level ?? -1 : levelIndex(opts.level), words = new Uint32Array([0, 0, Math.max(0, level) | (Math.random() * 255 | 0) << 8, 0, 0, 0, 0, 0]); words.set(paintWords(opts.paint || 0)); const [x = 0, y = 0, z = 0, yaw = 0, scale = 1] = opts.at || [];
    const t = put({ shape: shape(key, make), at: [x, y, z, yaw, scale], on: opts.visible !== false, words, follow: o3 && !opts.at ? o3 : null, free: true });
    t.handle = { set(x, y, z, yaw = 0, scale = 1) { const a = t.at; a[0] = x; a[1] = y; a[2] = z; a[3] = yaw; a[4] = scale; t.follow = null; }, show(on) { t.on = !!on; }, paint(v) { t.words.set(paintWords(v)); if (t.item >= 0) { eng.S.set_words(t.item, t.words); dirty = true; } }, remove() { take(t); byObject.delete(what); } }; if (o3) byObject.set(what, t); return t.handle;
  }
  async function assetOf(id) { const h = ctx.instancer?.add({ asset: id, items: [[0, 0, 0]], visible: false, cast: false }); if (!h) return null; await h.ready; const a = [...h.parts.keys()][0]; const low = a?.low; h.remove(); return low ? a : null; }
  function gather(o) { o.updateWorldMatrix(true, true); const inv = _m.copy(o.matrixWorld).invert().clone(), list = []; o.traverse(m => { if (m.isMesh && m.geometry) list.push(m); }); const proxies = list.filter(m => m.userData.rt === 'proxy'); return (proxies.length ? proxies : list).map(m => { const p = partOf(m.geometry, m.material), k = new THREE.Matrix4().multiplyMatrices(inv, m.matrixWorld).elements, P = p.position, q = new Float32Array(P.length); for (let i = 0; i < P.length; i += 3) for (let c = 0; c < 3; c++) q[i + c] = k[c] * P[i] + k[4 + c] * P[i + 1] + k[8 + c] * P[i + 2] + k[12 + c]; return { ...p, normal: undefined, position: q }; }); }
  function boxes(list) { return list.map(([x, y, z, w, h, d, material, yaw = 0]) => { const g = new THREE.BoxGeometry(w, h, d).toNonIndexed(); g.rotateY(yaw * Math.PI / 180).translate(x, y, z); return partOf(g, { name: material }); }); }
  const handleOf = what => (what?.set ? what : byObject.get(what)?.handle);
  /** setTransform(what, Matrix4) or (what, x, y, z, yaw°, scale): only turned about the vertical */
  function setTransform(what, x, y, z, yaw, scale) { const h = handleOf(what); if (!h) return; if (!x?.elements) return h.set(x, y, z, yaw, scale); const e = x.elements; h.set(e[12], e[13], e[14], Math.atan2(-e[2], e[0]) * 180 / Math.PI, Math.hypot(e[0], e[1], e[2])); }
  function removeProxy(what) { if (fixed.delete(what)) { ask(todo.world, 200, 2000); return; } const t = byObject.get(what); if (t) { byObject.delete(what); take(t); } else what?.remove?.(); }

  // ================================================================ questions on the processor: same data, same answers as the picture
  const at = (ray, f, ...more) => { const o = ray.origin, d = ray.direction; return f.call(eng.S, o.x, o.y, o.z, d.x, d.y, d.z, ...more); };
  /** mean colour (linear) of a row of the material table; where the thing brings its paint along, that one */
  const wearer = row => (row < M.table.ids.length || row >= PAINT_ROW ? -1 : closets(M.table).findIndex(at => at && row >= at && row < at + 8)); // whose cloth
  const colourOf = (row, thing) => { if (row >= PAINT_ROW) return PAINTS[row - PAINT_ROW]; const cloth = wearer(row); if (cloth >= 0) { const c = M.table.defs[M.table.ids[cloth]].variants, q = new THREE.Color(c[(row & 7) % c.length]); return [q.r, q.g, q.b]; } const { data: D, width: w } = M.table.texture.image, o = row * w * 4, h = THREE.DataUtils.fromHalfFloat; return D[o + 18] === 7 && thing ? [h(thing.words[0] & 65535), h(thing.words[0] >>> 16), h(thing.words[1] & 65535)] : [D[o + 20], D[o + 21], D[o + 22]]; };
  /** nearest surface along a THREE.Ray (unit direction): { distance, point, normal, kind: 'static' | 'ground' | 'thing', thing, office, inside, material, row: of the material table, albedo: [r, g, b] | null } or null */
  function pick(ray, far = 900) {
    if (!eng || !live) return null; const r = at(ray, eng.S.pick, far); if (!r.length) return null; let thing = null; if (r[4] >= 0) for (const t of placed) if (t.item === r[4]) { thing = t; break; }
    return { distance: r[0], point: ray.origin.clone().addScaledVector(ray.direction, r[0]), normal: new THREE.Vector3(r[1], r[2], r[3]), kind: r[4] >= 0 ? 'thing' : r[4] < -1 ? 'ground' : 'static', thing: thing?.follow || thing?.handle || null, office: r[6] & 32767, inside: !!(r[6] & 32768), material: M.table.ids[r[7]] ?? M.table.ids[wearer(r[7])] ?? null, row: r[7], albedo: r[4] < -1 ? null : colourOf(r[7], thing), triangle: r[5] };
  }
  const occluded = (ray, far = 900) => !!eng && live && at(ray, eng.S.occluded, far);
  /** how far a ball can go: { distance, normal | null } */
  function sweep(ray, radius, far = 10) { if (!eng || !live) return { distance: far, normal: null }; const r = at(ray, eng.S.sweep, far, radius); return { distance: r[0], normal: r[1] || r[2] || r[3] ? new THREE.Vector3(r[1], r[2], r[3]) : null }; }

  // ================================================================ frame
  const seenV = { mat: -1, off: -1, state: -1, inst: -1, at: 0, pal: '', lift: 0 };
  function refreshTables() {
    let write = false; const m = M.table.texture.version, o = M.uniforms.uOffData.value?.version ?? 0, s = G.uOfficeTex.value.version;
    if (m !== seenV.mat) { seenV.mat = m; writeMaterials(eng.scene.table, M, eng.relief.micro); write = true; } if (o !== seenV.off || s !== seenV.state) { if (room && lampsNow() !== lampsAs) lampsDue = true; if (s !== seenV.state && focus >= 0) { const p = palettesOf(focus); if (p !== seenV.pal) { seenV.pal = p; ask(todo.room, 120, 600); } } seenV.off = o; seenV.state = s; if (M.uniforms.uOffData.value) writeOffices(eng.scene.table, M, U.uRtFix.value); write = true; }
    if (write) eng.scene.writeTable(); eng.volume.update(); eng.relief.update(); shareLight(U, M, eng.volume.place, room && M.bake.holder(levels[room.level].id), room?.level ?? -1);
  }
  /** did something change outside of the rooms? Thousands of plants, so in pieces */
  const mark = (s, a, it) => (Math.imul(s, 31) + it[0] * 100 + it[1] * 7919 + it[4] * 57 + a.index * 101) | 0;
  let scanning = false; async function scan() {
    scanning = true; let s = 7, n = 0; since = performance.now(); for (const { a, it } of instances(-1)) { if (!(++n & 63) && due()) await pause(); if (sizeOf(a, it) >= .004) s = mark(s, a, it); } scanning = false; if (s !== outside && !building) ask(todo.world, 600, 5000);
  }
  function watch() {
    const now = performance.now() + (det ? 1e6 : 0), v = ctx.instancer?.version ?? 0; if (v !== seenV.inst && now >= seenV.at) { seenV.inst = v; seenV.at = soonest(250); if (!scanning) job('scan', scan); if (focus >= 0) ask(todo.room, 300, 1500); }
    const lift = levelY(levels.length - 1); if (lift !== seenV.lift) { if (seenV.lift && lifted) ask(todo.world, 400, 1e9); seenV.lift = lift; } // moved while the floors move apart: things on the terrace are rebuilt when they have come to rest
    const f = focusLevel(); if (f !== next) { next = f; focusAt = soonest(150); } if (f !== focus && now >= focusAt) { focus = f; if (f >= 0) { eye.copy(ctx.camera.position); ask(todo.room, 0, 0); } } else if (f >= 0 && f === focus && room?.level === f && strayed(now)) ask(todo.room, 0, 0);
    if (room) { room.thing.on = focus === room.level; room.thing.at[1] = levelY(room.level); if (lampsDue && !roomBusy && !phone) job('lamps', writeLamps); } const here = room?.thing.on; U.uRtRoom.value.w = here ? room.level : -1; U.uRtRoom.value.z = here ? stats.lamps || 0 : 0;
    if (phone && room?.thing.on && !room.whole && !roomBusy && todo.room.due === Infinity && whole(focus)) ask(todo.room, 0, 0); if (now >= todo.world.due && !building) job('static world', buildStatic); if (now >= todo.room.due && !roomBusy) { if (focus < 0) todo.room.due = Infinity; else if (det || room?.level !== focus) job('room', () => buildRoom(focus)); else buildRoom(focus).catch(e => ctx.report?.('rt room', e)); } /* the same floor again: nothing that a loading bar should show */ eng.ground?.update();
  }
  function update() {
    if (!wanted()) { U.uRtPar.value.x = 0; return; } if (!eng) { start(); return; }
    refreshTables(); watch(); follow(); eng.scene.step(det ? 1e9 : phone ? .6 : 1.5); if (dirty) { eng.scene.commit(room?.thing.shown ? room.thing.item : -1); dirty = false; if (!live) { live = true; done(); } }
    U.uRtPar.value.x = live || U.uRtGroundPar.value.w ? CELLS[tier()] ?? CELLS.high : 0;
  }
  renderer.domElement.addEventListener?.('webglcontextrestored', () => { if (!eng) return; eng.scene.restore(); eng.ground.restore(); dirty = true; });
  if (wanted()) start(); else done(); if (ctx.wg && wanted()) import('../wg/rays/index.js').then(m => { ctx.wg.rays = m.createRays(ctx, { wide }); }).catch(e => ctx.report?.('rays', e));
  return {
    uniforms: U, ready, update, /** phones: for instancer.js */ model, pick, occluded, sweep, addProxy, removeProxy, setTransform, /** million rays per second in WebGPU on this card, for the view that is shown (src/wg/rays/bench.js) */ bench: o => import('../wg/rays/bench.js').then(m => m.default(ctx, o)), /** rebuild the static world, e.g. after many removals */ refresh() { ask(todo.world, 0, 0); },
    get stats() { return { ...stats, ...(eng ? { items: [...placed].filter(t => t.shown).length, rows: eng.scene.rows, free: eng.S.free_cells(), stack: eng.S.stack(), textureBytes: eng.scene.bytes, uploaded: eng.scene.stats.uploaded, step: +eng.scene.stats.step.toFixed(2), ground: eng.ground?.stats } : {}) }; }, get engine() { return eng; }, /** phones: the storey whose rooms stand in the hierarchy complete, -1: none */ get inside() { return room?.whole && room.thing.on && room.thing.shown && U.uRtRoom.value.x > 0 ? room.level : -1; },
  };
}
