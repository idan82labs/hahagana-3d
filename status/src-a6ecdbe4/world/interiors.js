// What stands inside the offices: partitions (fitout_Lxx.glb), furniture and palettes of the chosen layout, and which offices are lit.
//   ctx.interiors = { setLayout(officeId, layout), setPalette(officeId, palette), stats(officeId), layoutOf(officeId), proxies(level), lit(officeId) }
//   event 'layout-changed' { office, level, layout } when the new furniture is standing
// Files (a missing one is reported once, its offices stay bare):
//   data/layouts/<plan>.json      CONTRACT 3.3. Office ids with or without leading zero; storeys that share a plan share its entries. `extras` = more `items` (plants, monitors, rugs …); those that stand in a door are left out (`blocked`). `doors` without a door among `items` are placed as catalogue doors by kind
//                                 (single, wc, glass, double, sliding, shelter), hinge and open_to decide the hand; every door can be opened (lib/doors.js)
//   assets/geo/fitout_<plan>.glb  partitions, level-local, one node per office and layout: `<office id>/<layout>` or `<office id>/<layout>/<part>`, e.g. `L02-04/open/glass`.
//                                 _OFFICE is optional (taken from the node name), tops of the walls closed: they are seen from above when the floor is cut open
//                                 Without this file the partitions are drawn from the wall lists of the layouts (lib/walls.js).
// Partitions of all offices and layouts of a plan share one vertex buffer; every floor has its own index buffer made of the chosen pieces: one draw call per floor, instant changes.
// Frames and skirting (lib/parts.js, isFine) are meshes of their own that are only drawn from nearby.
// Phones (ctx.quality.lean): between ground floor and roof only the storey that is visited is furnished (building.js, `guest`); when it is left, partitions, furniture and lists go with their buffers. Offices on the ground floor stay.
import * as THREE from 'three';
import { layoutsOf, resolve, parseNode, parseId, groupItems, doorItems, doorZones, inTheWay, summary, gather, LAYOUTS } from './lib/fitout.js';
import { lampOf, onLine, glow, setSunset } from './lib/lamps.js';
import { nodesOf, bundle, shareGeometry, indexCount, isFine, drawOnce, cutLong } from './lib/parts.js';
import { toSegments, officeShift, deepLimit, longest } from './lib/levels.js';
import { wallScene } from './lib/walls.js';
import { slim, useCard, discard, fresh, giveBack } from './lib/lean.js';
import { houseOf } from '../core/house.js';

export async function create(ctx) {
  const { assets, store, materials, instancer, pipeline, events } = ctx, B = ctx.building, house = houseOf(ctx), defs = house.levels, evening = house.facts.light?.late, at = Object.fromEntries(defs.map((l, i) => [l.id, i])), pal0 = materials.palettes?.[0] ?? null, made = (ctx.quality?.once || ctx.quality)?.name /* what stays for the whole visit: core/climb.js */, DEEP = deepLimit(made), lean = !!ctx.quality?.lean, passing = id => lean && (B?.passing?.(id) ?? true);
  const catalogue = await assets.jsonOpt('data/furniture.json', {}) || {}, queue = B?.queue, work = (name, prio, run, at) => (queue ? queue.add(run, { name, prio, at }) : Promise.resolve().then(run));
  const set = ctx.sky?.crossings?.(-.833)?.[1]; if (set > 0) setSunset(set); if (lean) useCard(ctx); const offices = (ctx.offices || []).filter(o => o.index > 0), rooms = new Map(), byLevel = new Map(), files = new Map(), missing = new Set();
  for (const o of offices) { const p = parseId(o.id), r = { o, id: o.id, index: o.index, level: o.level, i: at[o.level], plan: defs[at[o.level]]?.plan || o.level, no: p?.no ?? String(o.no), late: onLine(o.poly, evening), file: null, layout: null, want: null, palette: undefined, sets: [], turn: 0, lamp: null, flags: 0 }; rooms.set(o.id, r); if (!byLevel.has(o.level)) byLevel.set(o.level, []); byLevel.get(o.level).push(r); }
  const roomOf = id => rooms.get(id) || rooms.get(id?.replace(/-(\d)$/, '-0$1')) || rooms.get(id?.replace(/-0(\d)$/, '-$1')) || null;

  // ================================================================ files of a plan: layouts and partitions
  function planFiles(plan) {
    if (!files.has(plan)) { const mine = {}, off = () => lean && files.get(plan)?.mine !== mine; /* phones: the storey was left meanwhile, the file belongs to the next visit */ files.set(plan, Object.assign((async () => {
      const lay = await assets.jsonOpt(`data/layouts/${plan}.json`), f = { lay, fit: null }; if (!lay) { missing.add(`data/layouts/${plan}.json`); return f; }
      try { const load = async p => { const g = await assets.glb(p); g.scene.userData.lightmap = g.asset?.extras?.lightmap?.id; if (g.done) g.scene.userData.done = g.done; return g.scene; }, path = `assets/geo/fitout_${plan}.glb`, s = await (lean ? fresh(load, path, assets) : load(path)); f.fit = await work(`fit-out ${plan}`, 2.5, () => (off() ? giveBack(s) || null : partitions(s, plan, s.userData.lightmap, lay)), plan); s.userData.done?.(); } catch (e) { if (e.status === 404) missing.add(`assets/geo/fitout_${plan}.glb`); else ctx.report(`fit-out ${plan}`, e); f.fit = await work(`partitions ${plan}`, 2.5, () => { const w = wallScene(lay, ctx.levels.ceiling); return w.count ? partitions(w.scene, plan) : null; }, plan); } return f;
    })(), { mine })); } return files.get(plan);
  }
  /** GLB -> { prepared, kinds: Map(kind -> { index, ranges: Map('no|layout' -> [start, count]), largest }) } */
  function* partitions(scene, plan, lightmap, lay) {
    const read = q => nodesOf(q).map(n => ({ ...n, key: parseNode(n.name) })).filter(n => n.key && n.rt !== 'proxy'), known = read(scene); if (!known.length) { ctx.report(`fitout_${plan}.glb`, 'no node name of the form <office>/<layout>'); return null; } 
    if (lay) { // layouts that are newer than the file: their walls are drawn from the lists until it is built again
      const have = new Set(known.map(n => `${n.key.no}|${n.key.layout}`)), w = wallScene(lay, ctx.levels.ceiling, (o, l) => { const id = parseId(o); return !id || have.has(`${id.no}|${l}`); }); if (w.count) { known.push(...read(w.scene)); ctx.report(`fitout_${plan}.glb`, `${w.names.length} layouts are not in the file, simple walls instead: ${w.names.slice(0, 6).join(' ')}${w.names.length > 6 ? ' …' : ''}`); }
    } yield;
    known.sort((a, b) => a.key.no.localeCompare(b.key.no, 'en', { numeric: true }) || LAYOUTS.indexOf(a.key.layout) - LAYOUTS.indexOf(b.key.layout)); const defsM = materials.table.defs, kindOf = (p, part) => { const n = p.material?.name; return materials.isGlass(n) ? 'glass' : materials.isLeaf(defsM[n]) ? 'leaf' : isFine('fitout', part, n) ? 'fine' : 'solid'; };
    if (materials.bake?.manifest?.volume) for (const n of known) { for (const p of n.prims) if (kindOf(p, n.part) !== 'glass') cutLong(p.geometry, longest(made), () => true); yield; } // before anything is counted
    const kinds = new Map(), untagged = []; const lists = [[], []]; for (const n of known) for (const p of n.prims) { const k = kindOf(p, n.part); lists[+(k === 'fine')].push(p); const q = kinds.get(k) || kinds.set(k, { ranges: new Map(), end: 0, verts: 0 }).get(k), id = `${n.key.no}|${n.key.layout}`, c = indexCount(p), r = q.ranges.get(id), nv = p.geometry.attributes.position.count; if (r) r[1] += c; else q.ranges.set(id, [q.end, c]); if (!p.geometry.attributes._office) untagged.push({ k, from: q.verts, n: nv, no: n.key.no }); q.end += c; q.verts += nv; }
    const prepared = []; for (const [f, prims] of lists.entries()) if (prims.length) { const b = bundle(`${plan}/fitout${f ? '~fine' : ''}`, prims), o = { level: plan, lightmap, refined: true }, r = materials.preparing ? yield* materials.preparing(b, o) : materials.prepare(b, o); yield; prepared.push(r); // frames and skirting apart: only drawn from nearby
      for (const m of [...r.meshes, ...r.glass]) { const k = kindOfMesh(m), q = kinds.get(k); if (!q) continue; q.index = m.geometry.index.array; // vertices without office number get it from the node name
        for (const u of untagged) if (u.k === k) { const o = byLevel.get(plan)?.find(r => r.no === u.no)?.index || 0, ids = m.geometry.attributes.aOffice.data.array; for (let i = u.from; i < u.from + u.n; i++) ids[i * 2 + 1] = (ids[i * 2 + 1] & 32768) | o; } if (lean) { yield; slim(m.geometry, { index: true }); yield; } } }
    return { prepared, kinds, used: false };
  }

  // ================================================================ floors
  const floors = new Map(); // level id -> { id, rooms, fit, meshes: [{ mesh, kind }], dirty, edge }
  async function openFloor(id) {
    const list = byLevel.get(id); if (!list?.length || floors.has(id)) return; const F = { id, rooms: list, meshes: [], objects: [], fit: null, dirty: false, edge: null, zones: [] }, gone = () => floors.get(id) !== F; floors.set(id, F); const plan = list[0].plan, f = await planFiles(plan), outline = B?.outline?.(id), drawn = await assets.jsonOpt(`data/plan/${plan}.json`); if (gone()) return; F.zones = doorZones([...(drawn?.doors || []), ...(drawn?.facade || []).flatMap(q => q.doors || [])]); F.edge = outline?.map((a, i) => [a, outline[(i + 1) % outline.length]]) || null;
    for (const r of list) r.file = layoutsOf(f.lay, r.o, plan);
    for (const r of list) r.bare = !r.file; lampSig = ''; // no layout: the lamps of the empty floor stay on
    if (f.fit) await work(`partitions ${id}`, 2.6, () => {
      if (gone()) return;
      const own = !f.fit.used && id === plan, office = officeShift(offices, plan, id); f.fit.used = true; F.fit = f.fit;
      for (const r of f.fit.prepared) { const p = own ? r : r.place({ level: id, office }); for (const m of [...p.meshes, ...p.glass]) { const kind = kindOfMesh(m), q = f.fit.kinds.get(kind); if (!q) continue; if (kind === 'fine') m.userData.shadowMaterial = null; drawOnce(m); const g = shareGeometry(m.geometry); g.setIndex(new THREE.BufferAttribute(new q.index.constructor(roomSize(q, list)), 1).setUsage(THREE.DynamicDrawUsage)); g.setDrawRange(0, 0); m.geometry = g; F.meshes.push({ mesh: m, kind }); } B?.levelGroup(id)?.add(p.object); F.objects.push(p.object); }
      pipeline?.collect?.(); F.dirty = true; }, [id, plan]);
    await Promise.all(list.map(r => work(`office ${r.id}`, 3 + r.i * .01, () => (gone() ? null : apply(r, true)), [r.id, id])));
  }
  /** phones: the storey that was left */
  function closeFloor(id) {
    const F = floors.get(id); if (!F) return; floors.delete(id); files.delete(F.rooms[0].plan); assets.forget?.(`data/layouts/${F.rooms[0].plan}.json`); lampSig = ''; for (const r of F.rooms) { r.turn++; drop(r.sets); r.sets = []; r.file = r.layout = r.want = null; r.bare = false; }
    for (const o of F.objects) discard(o); F.meshes.length = F.objects.length = 0; F.fit = null;
  }
  const kindOfMesh = m => (m.name.includes('~fine') ? 'fine' : m.name.endsWith('#glass') ? 'glass' : m.name.endsWith('#leaf') ? 'leaf' : 'solid'), seen = (F, kind) => kind !== 'fine' || !B?.isClose || B.isClose(F.id);
  const roomSize = (q, list) => list.reduce((s, r) => s + Math.max(0, ...LAYOUTS.map(l => q.ranges.get(`${r.no}|${l}`)?.[1] || 0)), 0);
  function rebuildPartitions(F) {
    F.dirty = false; for (const { mesh, kind } of F.meshes) { const q = F.fit.kinds.get(kind), g = mesh.geometry, n = gather(q.index, F.rooms.map(r => q.ranges.get(`${r.no}|${r.layout}`)), g.index.array); g.index.needsUpdate = true; g.setDrawRange(0, n); mesh.visible = n > 0 && seen(F, kind); } pipeline?.invalidateShadows?.();
  }

  // ================================================================ one office
  const state = r => B?.floorState?.(r.level) || { visible: true, open: false }, shows = (r, s) => !(s.high && state(r).open) && (!s.deep || state(r).open || !!B?.isNear?.(r.level));
  /** small things beside the furniture of the drawing; whatever would stand in a door is left out */
  const free = new WeakMap(), blocked = new Set(), extrasOf = (r, l, layout) => {
    if (!l.extras?.length) return []; if (!free.has(l)) { const zones = [...(floors.get(r.level)?.zones || []), ...doorZones(l.doors)]; free.set(l, l.extras.filter(it => { const bad = inTheWay(it, zones, catalogue[it?.id]); if (bad) blocked.add(`${r.plan}-${r.no}/${layout} ${it.id} ${it.p.map(v => v.toFixed(2))}`); return !bad; })); } return free.get(l);
  };
  /** Several storeys may share one plan. So that they do not repeat each other behind the glass, some rows of open shelves are rows of closed cabinets there: same place, same height, back to the same wall */
  const back = id => catalogue[id]?.bbox?.[0][1] ?? 0, varied = (r, items) => (r.plan === r.level ? items : items.map(it => {
    if (it.id !== 'shelf_wall' || !catalogue.cabinet_tall) return it; const a = (it.rot || 0) * Math.PI / 180, nx = -Math.sin(a), ny = Math.cos(a), row = Math.round((it.p[0] * nx + it.p[1] * ny) * 4), h = Math.sin(row * 12.9898 + (it.rot || 0) * .37 + r.i * 78.233) * 43758.5453;
    const d = back('shelf_wall') - back('cabinet_tall'); return h - Math.floor(h) < .5 ? { ...it, id: 'cabinet_tall', p: [it.p[0] + nx * d, it.p[1] + ny * d] } : it;
  }));
  const makeSets = (r, layout, visible) => { // doors one by one: they can be opened (lib/doors.js)
    const l = r.file?.[layout]; if (!l) return []; const edge = floors.get(r.level)?.edge, all = [...varied(r, l.items || []), ...extrasOf(r, l, layout), ...doorItems(l, catalogue)], isDoor = it => /(^|\/|_)door_/.test(it?.id || ''), add = (items, s) => ({ high: s.high, deep: s.deep, handle: instancer.add({ asset: null, items, office: r.index, level: r.level, walls: l.walls /* the shade below furniture ends at partitions */, cast: s.cast, visible: visible && shows(r, s), guest: passing(r.level) }) });
    const doors = all.filter(isDoor).map(it => { B?.doors?.note(it.id); return { ...add([it], { high: false, deep: false, cast: true }), item: it }; }); return [...groupItems(all.filter(it => !isDoor(it)), catalogue, edge ? (x, y) => toSegments(edge, x, y) > DEEP : undefined).map(s => add(s.items, s)), ...doors];
  };
  const settle = (r, sets) => { for (const s of sets) if (s.item) s.door = B?.doors?.register(r.level, s.item, s.handle, r.index); }, drop = sets => { for (const s of sets) { if (s.door) B.doors.forget(s.door); s.handle.remove(); } }, show = (r, s) => s.handle.setVisible(shows(r, s) && !s.door?.shown, { light: true });
  const choice = r => resolve(r.file, store.get('layouts')?.[r.id], r.o.layout_default || 'plan');
  function applyPalette(r) { const p = store.get('palettes')?.[r.id] || r.o.palette_default || pal0; if (p !== null && p !== r.palette) { r.palette = p; materials.setOffice(r.index, { palette: p }); } }
  /** bring an office to the state in the store. The old furniture stays until everything of the new layout is loaded (at most 1.5 s) */
  async function apply(r, first = false) {
    applyPalette(r); if (!r.file) return; const layout = choice(r); if (layout === r.want) return; r.want = layout; const turn = ++r.turn, sets = makeSets(r, layout, first);
    if (!first) { await Promise.race([Promise.all(sets.map(s => s.handle.ready)), new Promise(f => setTimeout(f, 1500))]); if (turn !== r.turn) { drop(sets); return; } drop(r.sets); for (const s of sets) show(r, s); }
    settle(r, sets); r.sets = sets; r.layout = layout; materials.setOffice(r.index, { layout: layout === (materials.bakedLayout?.(r.level) || 'plan') ? 0 : 1 }); /* light map A holds the partitions and the furniture of one layout */ const F = floors.get(r.level); if (F) F.dirty = true; if (!first) ctx.emit('layout-changed', { office: r.id, level: r.level, layout });
  }
  const changed = (a, b) => [...new Set([...Object.keys(a || {}), ...Object.keys(b || {})])].filter(k => a?.[k] !== b?.[k]).map(roomOf).filter(Boolean);
  store.on('layouts', (v, old) => { for (const r of changed(v, old)) work(`layout ${r.id}`, -1, () => { apply(r).catch(e => ctx.report('interiors', e)); }); });
  store.on('palettes', (v, old) => { for (const r of changed(v, old)) applyPalette(r); });
  /** other layouts of the office somebody looks at: fetch their furniture before it is asked for */
  let warm = 0; const warmed = new Set(); store.on('office', id => { clearTimeout(warm); const r = roomOf(id); if (!r || ctx.deterministic || lean) return; warm = setTimeout(() => { if (!r.file || warmed.has(`${r.plan}-${r.no}`)) return; warmed.add(`${r.plan}-${r.no}`); for (const l of LAYOUTS) if (l !== r.layout && r.file[l]) work(`fetch ${r.id} ${l}`, 8, () => { const sets = makeSets(r, l, false); Promise.all(sets.map(s => s.handle.ready)).then(() => drop(sets)); }); }, 400); }, true);

  // ================================================================ lamps, highlight
  const loose = new Map(); // offices known only from their lamps (no data/offices.json yet)
  let hover = null, lampSig = '', lampMode = ''; const looking = () => { const l = store.get('cutaway') || store.get('level'); return l; };
  function lampTargets() {
    const time = store.get('time'), lights = store.get('lights'), level = looking(), office = store.get('office'), inside = ctx.nav?.place, sig = [Math.round(time * 20), Math.round(glow(time) * 300), lights, level, office, inside?.office, B?.officesSeen?.size, rooms.size].join(); if (sig === lampSig) return; lampSig = sig;
    const same = lights === lampMode; lampMode = lights;
    for (const r of rooms.values()) {
      const held = r.bare || r.level === level || r.id === office || r.id === inside?.office, target = lampOf({ level: r.i, no: +r.no || r.index, time, lights, late: r.late, held });
      if (same && held && r.held && r.lamp && r.target && target !== r.target) materials.setOffice(r.index, { lamp: r.lamp *= target / r.target }); // the channel glows up with the time (lib/lamps.js): a room somebody looks at follows at once, eased it would flash
      r.held = held; r.target = target;
    }
    if (!rooms.size) for (const [k, l] of B?.officesSeen || []) { const r = loose.get(k) || loose.set(k, { index: k, i: at[l], lamp: null }).get(k); r.target = lampOf({ level: at[l], no: k, time, lights, held: l === level }); }
  }
  function stepLamps(dt) { for (const m of [rooms, loose]) for (const r of m.values()) if (r.target !== undefined && r.lamp !== r.target) { r.lamp = r.lamp === null || ctx.deterministic || Math.abs(r.target - r.lamp) < .02 ? r.target : r.lamp + (r.target - r.lamp) * (1 - Math.exp(-dt * 7)); materials.setOffice(r.index, { lamp: r.lamp }); } }
  function applyFlags() { const sel = store.get('office'), calm = !['orbit', undefined].includes(store.get('mode')); for (const r of rooms.values()) { const f = calm ? 0 : (r.id === sel ? 4 : 0) | (r.id === hover ? 1 : 0); if (f !== r.flags) { r.flags = f; materials.setOffice(r.index, { flags: f }); } } }
  events.addEventListener('hover', e => { const d = e.detail || {}, id = d.office && (d.source === 'ui' || B?.floorState?.(d.level)?.open) ? roomOf(d.office)?.id : null; if (id !== hover) { hover = id || null; applyFlags(); } });
  store.on('office', applyFlags); store.on('mode', applyFlags); applyFlags();
  B?.watch?.(f => { const F = floors.get(f.id); if (!F) return; for (const r of F.rooms) for (const s of r.sets) show(r, s); for (const { mesh, kind } of F.meshes) if (kind === 'fine') mesh.visible = mesh.geometry.drawRange.count > 0 && seen(F, kind); });

  // ================================================================ loading: after the shells; near floors of the overview first
  const complete = Promise.resolve(B?.shellsReady).then(() => Promise.all([...byLevel.keys()].filter(id => !passing(id)).map(openFloor))).then(() => { if (missing.size) ctx.report('interiors: files not there yet', [...missing].join(' ')); });
  if (byLevel.size) assets.track('world:interiors', () => complete.catch(e => ctx.report('interiors', e)));

  if (lean) B?.host?.({ enter: id => openFloor(id).catch(e => ctx.report('interiors', e)), leave: closeFloor });

  function update(dt) { lampTargets(); stepLamps(dt); for (const F of floors.values()) if (F.dirty && F.fit) rebuildPartitions(F); }
  const setIn = (key, id, v) => { const r = roomOf(id); if (!r) return false; const cur = { ...store.get(key) }; if (v === null || v === undefined) delete cur[r.id]; else cur[r.id] = v; store.set({ [key]: cur }); return true; };
  return {
    update, complete, rooms, floors, setLayout: (id, l) => setIn('layouts', id, l), setPalette: (id, p) => setIn('palettes', id, p), layoutOf: id => roomOf(id)?.layout || null, lit: id => (roomOf(id)?.lamp || 0) > .05,
    stats(id) { const r = roomOf(id); return r && { office: r.id, layout: r.layout, palette: r.palette, layouts: LAYOUTS.filter(l => l === 'shell' || r.file?.[l]), area: r.o.area, ...summary(r.file?.[r.layout], catalogue) }; },
    /** partitions of a floor as they stand now (their draw range is current) */ proxies: id => floors.get(id)?.meshes.filter(m => m.kind !== 'fine').map(m => m.mesh) || [], get missing() { return [...missing]; }, /** extras left out because they stand in a door */ get blocked() { return [...blocked]; },
  };
}
