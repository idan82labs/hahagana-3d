// The building: envelope, floor shells with their fittings, and what a floor can do (focus, cutaway, explode, doors, lifts). Files: CONTRACT sections 3 and 4.
// A missing or half-finished file is reported once and skipped; floors 2-6 borrow the shell of the nearest floor until their own exists.
//   ctx.building = { group, ready, complete, levelGroup(id), levelOffset(id), floorState(id), isNear(id), focus(id), officeAt(point), bounds, outline(id), proxies(id?), doors, watch(fn), queue, stats }
//   event 'world' { level, what: 'geometry' | 'state' | 'place' }: a floor got meshes, was opened / hidden, has moved
// Every floor is one THREE.Group at its finished floor level; its geometry is level-local. Closed and open floor are two draw ranges of the same mesh (lib/parts.js).
import * as THREE from 'three';
import { createQueue } from './lib/queue.js';
import { nodesOf, bundle, isAbsolute, cutGeometry, shareGeometry, tagOffices, openUndersides, indexCount, capMesh } from './lib/parts.js';
import { offsets, floorState, peel, standIns, officeShift, inPoly, toSegments, deepLimit } from './lib/levels.js';
import { createDoors } from './lib/doors.js';

const GEO = 'assets/geo/', CEILING = new Set(['ceiling', 'lights']), SHADOWLESS = new Set(['lights', 'ceiling', 'signs', 'fittings']);
const PACK = 45e3; // triangles prepared in one go
const PRIO = { envelope: 0, shell: 1, lamps: 2, near: 3, rest: 5, deep: 6 };

export async function create(ctx) {
  const { assets, store, materials, instancer, pipeline, levels, events } = ctx, defs = levels.levels, ids = defs.map(l => l.id), at = Object.fromEntries(ids.map((id, i) => [id, i])), top = ids.length - 1, DEEP = deepLimit(ctx.quality?.name);
  const group = new THREE.Group(); group.name = 'building'; let frames = 0;
  const queue = createQueue({ track: assets.track, hurry: () => ctx.deterministic || !frames, report: ctx.report }), work = (name, prio, run) => queue.add(run, { name, prio });
  const CUT = i => (i ? (levels.ceiling || 2.95) + .17 : 3.23); // section height of the cutaway: the walls of the shells end here with a cap
  const floors = defs.map((d, i) => { const g = new THREE.Group(); g.name = d.id; g.position.y = d.ffl; group.add(g); return { id: d.id, i, def: d, plan: d.plan, group: g, offset: 0, cuts: [], sets: [], proxies: [], poly: null, near: i === 0 || i === top, sky: 0, state: { visible: true, open: false } }; });
  const missing = new Set(), miss = p => { missing.add(p); }, watchers = new Set(), tell = (f, what) => { ctx.emit('world', { level: f.id, what }); }, officesSeen = new Map();
  const glb = async p => { try { return (await assets.glb(p)).scene; } catch (e) { if (e.status === 404) miss(p); else ctx.report(p, e); return null; } };
  /** outline and room side of the façade of a floor */
  const plans = new Map(), planOf = p => { if (!plans.has(p)) plans.set(p, assets.jsonOpt(`data/plan/${p}.json`).then(async j => (j?.outline ? j : (at[p] > 1 && at[p] < top && await assets.jsonOpt('data/plan/common.json')) || null))); return plans.get(p); };
  const section = async (p, i) => { const j = await planOf(p); return j?.outline?.length > 2 && j.inner?.length > 2 ? [capMesh([{ outer: j.outline, holes: [j.inner] }], CUT(i), 'concrete_light')] : []; };

  // ================================================================ geometry
  const edgeOf = f => (f.edge ??= f.poly.map((a, i) => [a, f.poly[(i + 1) % f.poly.length]]));
  const range = (m, open) => { const c = m.geometry.userData.cut; if (open) m.geometry.setDrawRange(0, c.open); else m.geometry.setDrawRange(c.caps, Infinity); };
  /** the meshes of `prepared` become part of a floor; every floor has its own draw ranges on shared buffers */
  function put(f, prepared, windows = false) {
    for (const m of [...prepared.meshes, ...prepared.glass]) { if (!m.geometry.userData.cut) continue; m.geometry = shareGeometry(m.geometry); f.cuts.push(m); range(m, f.state.open); }
    if (windows) { const R = (ctx.offices || []).filter(o => o.level === f.id && o.index > 0 && o.poly); if (R.length) for (const m of prepared.glass) if (m.geometry.attributes.aOffice) tagOffices(m.geometry, (x, y) => R.find(o => inPoly(o.poly, x, y))?.index); }
    f.group.add(prepared.object); f.proxies.push(...prepared.proxies); pipeline?.collect?.(); tell(f, 'geometry');
  }
  /** gathers the nodes of one chunk into as few meshes as possible. Nodes that lie completely above 2 m (ceilings, lamps, sign band) and everything above the section height vanish when the floor is open */
  function* assemble(nodes, name, level, caps = []) {
    const d = defs[level], shift = isAbsolute(nodes, d.ffl) ? -d.ffl : 0, out = [], solid = nodes.filter(n => !n.rt), high = n => level < top && n.box.min.y + shift > 2, flags = p => materials.table.defs[p.material?.name]?.flags, two = p => !!flags(p)?.includes('two_sided');
    for (const n of nodes) if (n.rt === 'proxy') { out.push(materials.prepare(bundle(`${name}/proxy`, n.prims, { shift, rt: 'proxy' }), { level: d.id })); yield; }
    const low = solid.filter(n => !high(n)).flatMap(n => n.prims), up = solid.filter(high).flatMap(n => n.prims), lit = solid.some(n => CEILING.has(n.part)) ? '+ceiling' : ''; // materials.prepare looks for lamps in nodes with that word
    const kind = p => (materials.isGlass(p.material?.name) ? 'glass' : flags(p)?.includes('foliage') ? 'leaf' : 'solid'), of = m => (m.name.endsWith('#glass') ? 'glass' : m.name.endsWith('#leaf') ? 'leaf' : 'solid'), count = (list, k) => list.reduce((s, p) => s + (kind(p) === k ? indexCount(p) : 0), 0);
    for (const side of [false, true]) { // two-sided materials apart: only they pay for it
      const A = low.filter(p => two(p) === side), B = up.filter(p => two(p) === side), C = side || level >= top ? [] : caps; if (!A.length && !B.length) continue;
      const packs = [[]]; let size = 0; for (const p of [...A, ...B]) { const c = indexCount(p) / 3; if (size && size + c > PACK) { packs.push([]); size = 0; } packs[packs.length - 1].push(p); size += c; }
      for (const [k, pack] of packs.entries()) { // large files in several steps
        const a = pack.filter(p => A.includes(p)), b = pack.filter(p => B.includes(p)), c = k ? [] : C, n = Object.fromEntries(['glass', 'leaf', 'solid'].map(q => [q, { caps: count(c, q), top: count(c, q) + count(a, q) }])), r = materials.prepare(bundle(`${name}${lit}${side ? '2' : ''}${k ? `~${k}` : ''}`, [...c, ...a, ...b], { shift }), { level: d.id });
        if (level) for (const m of r.meshes) openUndersides(m.geometry);
        if (level < top) for (const m of [...r.meshes, ...r.glass]) { yield; m.geometry.userData.cut = cutGeometry(m.geometry, CUT(level), n[of(m)]); }
        out.push(r); yield;
      }
    }
    return out;
  }
  const byChunk = scene => { const m = new Map(); for (const n of nodesOf(scene)) { if (!m.has(n.chunk)) m.set(n.chunk, []); m.get(n.chunk).push(n); } return m; };

  async function exterior() {
    const [s, caps] = await Promise.all([glb(`${GEO}bld_exterior.glb`), section('L00', 0)]); if (!s) return;
    for (const [chunk, nodes] of byChunk(s)) { const i = at[chunk] ?? 0; for (const r of await work(`exterior ${chunk}`, PRIO.envelope, () => assemble(nodes, `${chunk}/exterior`, i, i ? [] : caps))) put(floors[i], r); }
  }
  async function facade() {
    const [typ, first, capsT, caps1] = await Promise.all([glb(`${GEO}bld_facade_typ.glb`), glb(`${GEO}bld_facade_L01.glb`), section('L02', 2), section('L01', 1)]);
    if (first) for (const r of await work('facade L01', PRIO.envelope, () => assemble(nodesOf(first), 'L01/facade', 1, caps1))) put(floors[1], r, true);
    if (!typ) return; const list = floors.filter(f => f.i >= (first ? 2 : 1) && f.i < top), set = await work('facade', PRIO.envelope, () => assemble(nodesOf(typ), 'typ/facade', list[0].i, capsT));
    for (const f of list.slice(1)) for (const r of set) put(f, r.place({ level: f.id }), true); for (const r of set) put(list[0], r, true);
  }
  // ---------- floor shells: one GLB per plan
  const shells = new Map();
  function shell(plan, level) { // Promise<{ set, level (index of its first user) } | null>
    if (!shells.has(plan)) shells.set(plan, (async () => { const s = await glb(`${GEO}bld_${plan}.glb`); return s && { level, used: false, set: await work(`shell ${plan}`, PRIO.shell, () => assemble(nodesOf(s), `${plan}/inner`, level)) }; })());
    return shells.get(plan);
  }
  async function shellOf(f) {
    for (const p of standIns(f.plan)) {
      const s = await shell(p, f.i); if (!s) continue; f.shell = p; const own = !s.used && s.level === f.i, office = officeShift(ctx.offices, defs[s.level].id, f.id); if (own) s.used = true;
      for (const r of s.set) put(f, own ? r : r.place({ level: f.id, office })); return;
    }
  }

  // ================================================================ fittings: lamps, doors, sanitary ware, signs … (instances)
  const doors = createDoors(ctx, { parentOf: id => floors[at[id]]?.group, work });
  const shows = (f, s) => !(s.high && f.state.open) && (!s.deep || f.state.open || f.near), hide = (s, v) => s.handle.setVisible(v, { light: true }), refresh = f => { for (const s of f.sets) hide(s, shows(f, s) && !s.door?.shown); };
  async function fittings(f) {
    let j = null, from = f.id; for (const id of new Set([f.id, ...standIns(f.plan)])) { j = await assets.jsonOpt(`data/instances/bld_${id}.json`); if (j) { from = id; break; } } if (!j?.items?.length || from !== f.id) miss(`data/instances/bld_${f.id}.json`); if (!j?.items?.length) return;
    const edge = f.i > 0 && f.i < top && f.poly ? edgeOf(f) : null, sets = new Map(), absolute = f.def.ffl > 3 && Math.min(...j.items.map(i => i.z || 0)) > f.def.ffl * .7,
      rooms = j.items.some(i => i.office) && from === f.id ? [] : (ctx.offices || []).filter(o => o.level === f.id && o.poly); // a file without office numbers: look them up
    for (const q of j.items) {
      const it = absolute ? { ...q, z: (q.z || 0) - f.def.ffl } : q, part = it.part || 'furniture', office = rooms.length ? rooms.find(o => inPoly(o.poly, it.p[0], it.p[1]))?.index || 0 : it.office || 0; if (office) officesSeen.set(office, f.id);
      if (part === 'doors') { doors.note(it.id); work(`door ${f.id}`, PRIO.rest + f.i * .01, () => { const s = { high: false, deep: false, handle: instancer.add({ asset: null, items: [it], office, level: f.id }) }; f.sets.push(s); s.door = doors.register(f.id, it, s.handle, office); }); continue; }
      const high = CEILING.has(part) || (part === 'signs' && it.z > 2), deep = !!edge && part !== 'lights' && toSegments(edge, it.p[0], it.p[1]) > DEEP, cast = !SHADOWLESS.has(part), cls = part === 'lights' ? 'lamps' : deep ? 'deep' : edge ? 'rest' : 'near', key = [cls, office, +high, +cast].join();
      if (!sets.has(key)) sets.set(key, { office, high, deep, cast, prio: PRIO[cls], items: [] }); sets.get(key).items.push(it);
    }
    for (const { items, office, cast, prio, high, deep } of sets.values()) work(`fittings ${f.id}`, prio + f.i * .01, () => { const s = { high, deep }; s.handle = instancer.add({ asset: null, items, office, level: f.id, cast, visible: high || shows(f, s) }); f.sets.push(s); if (!shows(f, s)) hide(s, false); }); // lamps are added visible even on an open floor: their light counts
  }
  async function outside() { const j = await assets.jsonOpt('data/instances/bld_exterior.json'); if (j) for (const q of j.items) work('exterior instances', PRIO.near, () => { // one by one: the revolving door turns
    const it = Array.isArray(q) ? { id: j.asset, p: [q[0], q[1]], z: q[2] || 0, rot: q[3] || 0, s: q[4] || 1, v: q[5] || 0 } : { ...q, id: q.id || j.asset }, turns = /door/.test(it.id); if (turns) doors.note(it.id); const s = { high: false, deep: false, handle: instancer.add({ asset: null, items: [it], level: 'L00', inside: false }) }; floors[0].sets.push(s); if (turns) s.door = doors.register('L00', it, s.handle, 0); }); }

  // ================================================================ floor logic
  const off = new Float64Array(ids.length), states = []; let explode = store.get('explode') || 0, target = explode, pinned = null; const goal = () => at[store.get('cutaway')] ?? top; let limit = goal();
  function applyOffsets() { offsets(ids.length, explode, { out: off }); for (const f of floors) { if (f.offset === off[f.i] && frames) continue; f.offset = off[f.i]; f.group.position.y = f.def.ffl + f.offset; materials.setLevelY(f.id, f.group.position.y); tell(f, 'place'); } group.updateMatrixWorld(true); instancer.invalidate?.(); }
  function applyState() {
    floorState(ids, { cutaway: store.get('cutaway'), explode, limit: Math.ceil(limit - 1e-6) }, states); let ranges = false;
    floors.forEach((f, i) => {
      const s = { ...states[i] }, o = f.state; if (s.visible === o.visible && s.open === o.open) return; f.state = s; if (s.visible !== o.visible) { f.group.visible = s.visible; instancer.setLevelVisible(f.id, s.visible); }
      if (s.open !== o.open) { for (const m of f.cuts) range(m, s.open); ranges = true; refresh(f); } for (const w of watchers) w(f); tell(f, 'state');
    });
    if (ranges) pipeline?.invalidateShadows?.();
  }
  /** full detail for the floors around the camera: what lies deep inside the others cannot be seen */
  function applyNear() {
    const p = ctx.camera.position, x = p.x, y = -p.z; for (const f of floors) {
      if (!f.i || f.i === top) continue; const z = p.y - f.group.position.y, slack = f.near ? 6 : 0; let near = f.id === pinned; if (!near && z > -9 - slack && z < 12 + slack && f.poly) near = inPoly(f.poly, x, y) || toSegments(edgeOf(f), x, y) < 14 + slack;
      if (near !== f.near) { f.near = near; refresh(f); for (const w of watchers) w(f); }
    }
  }
  function focus(id) { pinned = floors[at[id]] ? id : null; applyNear(); return pinned ? Promise.all(floors[at[id]].sets.map(s => s.handle.ready)) : Promise.resolve([]); }
  store.on('cutaway', () => { if (ctx.deterministic) limit = goal(); applyState(); }); store.on('explode', v => { target = v || 0; }); store.on('level', focus);
  events.addEventListener('door', e => { const d = e.detail; if (d?.level) doors.set(d); });

  applyOffsets(); applyState(); pinned = store.get('level') || store.get('cutaway');
  // ================================================================ loading: envelope, then shells and lamps of all floors, details last
  const envelope = Promise.all([exterior(), facade()]), outlines = Promise.all(floors.map(async f => { f.poly = (await planOf(f.plan))?.outline || null; }));
  const shellsReady = Promise.all([envelope, outlines]).then(() => { outside(); return Promise.all(floors.map(async f => { await shellOf(f); await fittings(f); })); });
  const complete = shellsReady.then(() => { if (missing.size) ctx.report('building: files not there yet', [...missing].join(' ')); });
  assets.track('world:building', () => complete.catch(e => ctx.report('building', e)));
  await envelope;

  function update(dt) {
    if (explode !== target) { explode = ctx.deterministic || Math.abs(target - explode) < .0004 ? target : explode + (target - explode) * (1 - Math.exp(-dt * 9)); applyOffsets(); applyState(); }
    if (limit !== goal()) { limit = peel(limit, goal(), dt); applyState(); }
    for (const f of floors) { const k = +f.state.open; if (f.sky !== k) { f.sky = ctx.deterministic || Math.abs(k - f.sky) < .01 ? k : f.sky + (k - f.sky) * (1 - Math.exp(-dt * 8)); materials.setLevelOpen?.(f.id, f.sky); } } // daylight from above enters an open floor
    doors.update(dt); if (ctx.deterministic || frames % 12 === 0) { applyNear(); const p = ctx.camera.position, f = floors.find(q => p.y > q.group.position.y - .2 && p.y < q.group.position.y + q.def.h - .2); if (f?.poly && inPoly(f.poly, p.x, -p.z)) doors.warm(f.id, p.x, -p.z); if (!ctx.deterministic) doors.around('L00', p.x, -p.z, p.y); }
    frames++;
  }
  const box = new THREE.Box3(), level = id => floors[at[id]] || null;
  return {
    group, ready: envelope, shellsReady, complete, queue, floors, doors, officesSeen, update, focus, levelGroup: id => level(id)?.group || null, levelOffset: id => level(id)?.offset || 0, floorState: id => level(id)?.state || null, isNear: id => !!level(id)?.near, outline: id => level(id)?.poly || null,
    /** meshes for the reflection scene (layer PROXY, CPU arrays complete); without id those of all floors */ proxies: id => (id ? level(id)?.proxies || [] : floors.flatMap(f => f.proxies)),
    /** fn(floor) whenever a floor is opened, hidden or comes near */ watch(fn) { watchers.add(fn); return () => watchers.delete(fn); },
    /** THREE.Vector3 (world) or [x, y, z] (building frame) -> { level, office (record or null) } | null */
    officeAt(p) { const [x, y, z] = p.isVector3 ? [p.x, -p.z, p.y] : p, f = floors.find(q => q.state.visible && z > q.group.position.y - .1 && z < q.group.position.y + q.def.h - .1); if (!f || (f.poly && !inPoly(f.poly, x, y))) return null; return { level: f.id, office: (ctx.offices || []).find(o => o.level === f.id && o.poly && inPoly(o.poly, x, y)) || null }; },
    get bounds() { return box.set(new THREE.Vector3(-.5, -.9, -40.1), new THREE.Vector3(71.6, floors[top].group.position.y + 9, .5)); }, get missing() { return [...missing]; },
    get stats() { let calls = 0, tris = 0; for (const f of floors) f.group.traverse(o => { if (!o.isMesh || !o.visible || o.layers.mask === 8) return; calls++; const g = o.geometry, r = g.drawRange; tris += Math.min(g.index?.count ?? 0, r.start + r.count) - r.start; }); return { calls, tris: Math.round(tris / 3), doors: doors.count, handles: floors.reduce((s, f) => s + f.sets.length, 0), shells: floors.map(f => f.shell || '-').join(' '), queue: queue.stats, missing: missing.size }; },
  };
}
