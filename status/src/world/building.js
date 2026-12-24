// The building: envelope, floor shells with their fittings, and what a floor can do (focus, cutaway, explode, doors, lifts). Files: CONTRACT sections 3 and 4.
// A missing or half-finished file is reported once and skipped; floors 2-6 borrow the shell of the nearest floor until their own exists.
//   ctx.building = { group, ready, complete, levelGroup(id), levelOffset(id), floorState(id), isNear(id), isClose(id), focus(id), officeAt(point), bounds, outline(id), proxies(id?), doors, watch(fn), queue, stats }
//   event 'world' { level, what: 'geometry' | 'state' | 'place' }: a floor got meshes, was opened / hidden, has moved
// Every floor is one THREE.Group at its finished floor level; its geometry is level-local. Closed and open floor are two draw ranges of the same mesh (lib/parts.js).
// What cannot be seen is not drawn: seals, rails and lift gear (`…~fine`) only from nearby, fittings deep behind the glass only on floors around the camera, the roof terrace as far as the line of sight over its parapet reaches,
// the façade of the upper floors only in the bays that face the camera, and from inside a closed floor nothing of the others (look()). Shadows always come from the whole building.
import * as THREE from 'three';
import { createQueue } from './lib/queue.js';
import { nodesOf, bundle, isAbsolute, cutGeometry, shareGeometry, tagOffices, openUndersides, indexCount, capMesh, isFine, sortByRise, riseCount, sortByBay, drawOnce } from './lib/parts.js';
import { offsets, floorState, peel, standIns, officeShift, inPoly, toSegments, deepLimit, reachOf, sightSlope, depthIn, baysOf, baysFrom, runOf } from './lib/levels.js';
import { createDoors, leavesOf, findLeaves, liftsOf, findCarDoors } from './lib/doors.js';

const GEO = 'assets/geo/', CEILING = new Set(['ceiling', 'lights']), SHADOWLESS = new Set(['lights', 'ceiling', 'signs', 'fittings']);
const THROUGH = { low: 3, medium: 9 }; // metres that one can look through the building at its glass corners (else 16)
const PACK = 45e3, PARAPET = 1.05; // triangles prepared in one go; metres of parapet around the roof terrace
const PRIO = { envelope: 0, shell: 1, lamps: 2, near: 3, rest: 5, deep: 6 };

export async function create(ctx) {
  const { assets, store, materials, instancer, pipeline, levels, events } = ctx, defs = levels.levels, ids = defs.map(l => l.id), at = Object.fromEntries(ids.map((id, i) => [id, i])), top = ids.length - 1, tier = ctx.quality?.name, DEEP = deepLimit(tier); let REACH = reachOf(tier);
  const group = new THREE.Group(); group.name = 'building'; let frames = 0, stamp = 0, bays = null, outline = null; // stamp: goes up when look() has to run although the camera rests
  const queue = createQueue({ track: assets.track, hurry: () => ctx.deterministic || !frames, report: ctx.report }), work = (name, prio, run) => queue.add(run, { name, prio });
  const CUT = i => (i ? (levels.ceiling || 2.95) + .17 : 3.23); // section height of the cutaway: the walls of the shells end here with a cap
  const floors = defs.map((d, i) => { const g = new THREE.Group(); g.name = d.id; g.position.y = d.ffl; group.add(g); return { id: d.id, i, def: d, plan: d.plan, group: g, offset: 0, cuts: [], skin: [], runs: [], fine: [], roof: [], sets: [], proxies: [], whole: true, hidden: false, count: 0, poly: null, ring: null, near: i === 0 || i === top, close: true, far: 0, slope: -Infinity, sky: 0, state: { visible: true, open: false } }; });
  const missing = new Set(), miss = p => { missing.add(p); }, watchers = new Set(), tell = (f, what) => { ctx.emit('world', { level: f.id, what }); }, officesSeen = new Map();
  const glb = async p => { try { const g = await assets.glb(p); g.scene.userData.lightmap = g.asset?.extras?.lightmap?.id; return g.scene; } catch (e) { if (e.status === 404) miss(p); else ctx.report(p, e); return null; } };
  /** outline and room side of the façade of a floor */
  const plans = new Map(), planOf = p => { if (!plans.has(p)) plans.set(p, assets.jsonOpt(`data/plan/${p}.json`).then(async j => (j?.outline ? j : (at[p] > 1 && at[p] < top && await assets.jsonOpt('data/plan/common.json')) || null))); return plans.get(p); };
  const section = async (p, i) => { const j = await planOf(p); return j?.outline?.length > 2 && j.inner?.length > 2 ? [capMesh([{ outer: j.outline, holes: [j.inner] }], CUT(i), 'concrete_light')] : []; };

  /** doors in the façade that swing, from the plan */
  const portals = async p => ((await planOf(p))?.facade || []).flatMap(f => f.doors || []).map(d => ({ id: d.id, c: d.c, h: d.h || 2.35, leaves: leavesOf(d) })).filter(d => d.leaves.length);

  // ================================================================ geometry
  const edgeOf = f => (f.edge ??= f.ring.map((a, i) => [a, f.ring[(i + 1) % f.ring.length]]));
  const range = (g, open) => { const c = g.userData.cut; if (open) g.setDrawRange(0, c.open); else g.setDrawRange(c.caps, Infinity); };
  /** the meshes of `prepared` become part of a floor; every floor has its own draw ranges on shared buffers */
  function put(f, prepared, windows = false, outer = false) {
    const all = [...prepared.meshes, ...prepared.glass]; stamp++;
    for (const m of all) { if (outer) m.userData.outer = true; if (!m.geometry.userData.cut) continue; m.geometry = shareGeometry(m.geometry); f.cuts.push(m.geometry); range(m.geometry, f.state.open); }
    if (windows) { const R = (ctx.offices || []).filter(o => o.level === f.id && o.index > 0 && o.poly); if (R.length) for (const m of prepared.glass) if (m.geometry.attributes.aOffice) tagOffices(m.geometry, (x, y) => R.find(o => inPoly(o.poly, x, y))?.index); }
    for (const m of all) { const g = m.geometry, q = { m, g, more: [] }; if (g.userData.bays) q.more.push(inBays(f, m)); if (g.userData.doors) f.skin.push(q); }
    if (prepared.front) for (const m of prepared.meshes) { drawOnce(m); m.renderOrder = -1; } // the façade first: what it hides behind it costs nothing then
    if (prepared.fine) for (const mesh of all) { mesh.userData.shadowMaterial = null; drawOnce(mesh); const q = { mesh, kind: prepared.fine }; f.fine.push(q); mesh.visible = showsFine(f, q); }
    if (prepared.ends) { const q = { mesh: prepared.meshes[0], ends: prepared.ends }; f.roof.push(q); q.mesh.geometry.setDrawRange(0, riseCount(q.ends, f.slope)); }
    f.group.add(prepared.object); f.proxies.push(...prepared.proxies); pipeline?.collect?.(); tell(f, 'geometry');
  }
  /** a second geometry with the triangles in the order of the façade bays. The view passes draw a run of it, everything else (shadows, photo mode, ray tracer) sees the whole one */
  const lent = new Set(), giveBack = () => { for (const q of lent) q.m.geometry = q.g; lent.clear(); };
  function inBays(f, m) {
    const g = m.geometry, b = g.userData.bays, v = shareGeometry(g), q = { m, g, v, ends: b.ends, n: 0 }; v.userData = { doors: b.doors }; v.setIndex(b.index); f.runs.push(q);
    m.onBeforeRender = (_r, _s, _c, _g, material) => { if (f.whole || material === m.userData.shadowMaterial) { m.geometry = g; return; } m.geometry = v; if (!lent.size) queueMicrotask(giveBack); lent.add(q); }; return v;
  }
  const copyOf = (r, o) => Object.assign(r.place(o), { fine: r.fine, front: r.front }), showsFine = (f, q, k = 1) => (q.kind === 'shell' ? f.near : f.far * k < REACH[q.kind]) || (f.state.open && f.far * k < REACH.open);
  /** gathers the nodes of one chunk into as few meshes as possible. Nodes that lie completely above 2 m (ceilings, lamps, sign band) and everything above the section height vanish when the floor is open. kind: what counts as fine detail (lib/parts.js) */
  function* assemble(nodes, name, level, kind, { caps = [], swing = [], bays = null, lifts = [], lightmap } = {}) { // lightmap: { level id: id of the atlas } from the file, a baked map only fits the atlas it was made for
    const d = defs[level], shift = isAbsolute(nodes, d.ffl) ? -d.ffl : 0, out = [], solid = nodes.filter(n => !n.rt), high = n => level < top && n.box.min.y + shift > 2, flags = p => materials.table.defs[p.material?.name]?.flags, two = p => !!flags(p)?.includes('two_sided'), small = new Set();
    for (const n of nodes) if (n.rt === 'proxy') { out.push(materials.prepare(bundle(`${name}/proxy`, n.prims, { shift, rt: 'proxy' }), { level: d.id, lightmap })); yield; } else for (const p of n.prims) if (isFine(kind, n.part, p.material?.name)) small.add(p);
    const low = solid.filter(n => !high(n)).flatMap(n => n.prims), up = solid.filter(high).flatMap(n => n.prims), lit = solid.some(n => CEILING.has(n.part)) ? '+ceiling' : ''; // materials.prepare looks for lamps in nodes with that word
    const sort = p => (materials.isGlass(p.material?.name) ? 'glass' : flags(p)?.includes('foliage') ? 'leaf' : 'solid'), of = m => (m.name.endsWith('#glass') ? 'glass' : m.name.endsWith('#leaf') ? 'leaf' : 'solid'), count = (list, k) => list.reduce((s, p) => s + (sort(p) === k ? indexCount(p) : 0), 0);
    for (const fine of [false, true]) for (const side of [false, true]) { // two-sided materials apart: only they pay for it
      const mine = p => two(p) === side && small.has(p) === fine, A = low.filter(mine), B = up.filter(mine), C = side || fine || level >= top ? [] : caps; if (!A.length && !B.length) continue;
      const packs = [[]]; let size = 0; for (const p of [...A, ...B]) { const c = indexCount(p) / 3; if (size && size + c > PACK) { packs.push([]); size = 0; } packs[packs.length - 1].push(p); size += c; }
      for (const [k, pack] of packs.entries()) { // large files in several steps
        const a = pack.filter(p => A.includes(p)), b = pack.filter(p => B.includes(p)), c = k ? [] : C;
        if (materials.refine && level < top) { const g = [...c, ...a, ...b].filter(p => sort(p) === 'solid'); if (g.some(p => p.geometry.attributes.uv1)) for (const p of g) { materials.refine(p.geometry); yield; } } // files with a lightmap: materials.prepare would cut the long edges of the rest, and the counts below have to be those after that
        const n = Object.fromEntries(['glass', 'leaf', 'solid'].map(q => [q, { caps: count(c, q), top: count(c, q) + count(a, q) }])), r = materials.prepare(bundle(`${name}${fine ? '~fine' : lit}${side ? '2' : ''}${k ? `~${k}` : ''}`, [...c, ...a, ...b], { shift }), { level: d.id, lightmap });
        if (fine) r.fine = kind; r.front = !fine && (kind === 'facade' || kind === 'roof'); if (level) for (const m of r.meshes) openUndersides(m.geometry);
        if (level < top) for (const m of [...r.meshes, ...r.glass]) {
          yield; const g = m.geometry, u = g.userData; u.cut = cutGeometry(g, CUT(level), n[of(m)]); if (swing.length) { yield; u.doors = findLeaves(g, swing); } else if (lifts.length && of(m) === 'solid') { yield; u.doors = findCarDoors(g, lifts, materials.matIndex('elevator_steel')); u.cars = !!u.doors; }
          if (bays) { yield; const s = sortByBay(g, bays.at, bays.n, u.cut.caps); u.bays = { ...s, doors: swing.length ? findLeaves({ attributes: g.attributes, index: s.index }, swing) : null }; }
        }
        else if (kind === 'roof' && r.meshes.length === 1 && floors[level].ring) { yield; r.ends = sortByRise(r.meshes[0].geometry, depthIn(floors[level].ring), PARAPET); }
        out.push(r); yield;
      }
    }
    return out;
  }
  const hinge = (f, list) => { for (const d of list) doors.skin(f.id, d, f.skin); };
  const byChunk = scene => { const m = new Map(); for (const n of nodesOf(scene)) { if (!m.has(n.chunk)) m.set(n.chunk, []); m.get(n.chunk).push(n); } return m; };

  async function exterior() {
    const [s, caps, swing] = await Promise.all([glb(`${GEO}bld_exterior.glb`), section('L00', 0), portals('L00')]); if (!s) return;
    for (const [chunk, nodes] of byChunk(s)) { const i = at[chunk] ?? 0; for (const r of await work(`exterior ${chunk}`, PRIO.envelope, () => assemble(nodes, `${chunk}/exterior`, i, 'facade', { ...(i ? {} : { caps, swing }), lightmap: s.userData.lightmap }))) put(floors[i], r, false, !i); }
    hinge(floors[0], swing);
  }
  async function facade() {
    const [typ, first, capsT, caps1, swingT, swing1, plan] = await Promise.all([glb(`${GEO}bld_facade_typ.glb`), glb(`${GEO}bld_facade_L01.glb`), section('L02', 2), section('L01', 1), portals('L02'), portals('L01'), planOf('L02')]); if (plan) { outline = plan.outline; bays = baysOf(outline); }
    if (first) { for (const r of await work('facade L01', PRIO.envelope, () => assemble(nodesOf(first), 'L01/facade', 1, 'facade', { caps: caps1, swing: swing1, lightmap: first.userData.lightmap }))) put(floors[1], r, true, true); hinge(floors[1], swing1); }
    if (!typ) return; const list = floors.filter(f => f.i >= (first ? 2 : 1) && f.i < top), set = await work('facade', PRIO.envelope, () => assemble(nodesOf(typ), 'typ/facade', list[0].i, 'facade', { caps: capsT, swing: swingT, bays, lightmap: typ.userData.lightmap }));
    for (const f of list.slice(1)) for (const r of set) put(f, copyOf(r, { level: f.id }), true); for (const r of set) put(list[0], r, true); for (const f of list) hinge(f, swingT);
  }
  // ---------- floor shells: one GLB per plan
  const shells = new Map();
  function shell(plan, level) { // Promise<{ set, level (index of its first user) } | null>
    if (!shells.has(plan)) shells.set(plan, (async () => { const [s, p] = await Promise.all([glb(`${GEO}bld_${plan}.glb`), planOf(plan), outlines]); return s && { level, used: false, set: await work(`shell ${plan}`, PRIO.shell, () => assemble(nodesOf(s), `${plan}/inner`, level, !level ? 'shop' : level === top ? 'roof' : 'shell', { lifts: liftsOf(p), lightmap: s.userData.lightmap })) }; })());
    return shells.get(plan);
  }
  async function shellOf(f) {
    for (const p of standIns(f.plan)) {
      const s = await shell(p, f.i); if (!s) continue; f.shell = p; const own = !s.used && s.level === f.i, office = officeShift(ctx.offices, defs[s.level].id, f.id); if (own) s.used = true;
      for (const r of s.set) put(f, own ? r : copyOf(r, { level: f.id, office })); doors.cars(f.id, f.skin); return;
    }
  }

  // ================================================================ fittings: lamps, doors, sanitary ware, signs … (instances)
  const doors = createDoors(ctx, { parentOf: id => floors[at[id]]?.group, work });
  const shows = (f, s) => !(s.high && f.state.open) && (!s.deep || f.state.open || f.near) && !(s.rise <= f.slope), hide = (s, v) => s.handle.setVisible(v, { light: true }), refresh = f => { for (const s of f.sets) hide(s, shows(f, s) && !s.door?.shown); };
  /** steepest line of sight over the parapet that still reaches a thing on the roof, in steps: see sightSlope() */
  const riseOf = (f, it, sizes) => { const [x, y] = it.p, h = (it.z || 0) + (sizes[it.id]?.size?.[2] || 6) * (it.s || 1) - PARAPET, e = inPoly(f.ring, x, y) ? Math.max(.3, toSegments(edgeOf(f), x, y) - (h > 0 ? 1 : 0)) : .05; return [-.5, -.1, .1, .25, .5, 1].find(k => h / e < k) ?? Infinity; };
  async function fittings(f) {
    let j = null, from = f.id; for (const id of new Set([f.id, ...standIns(f.plan)])) { j = await assets.jsonOpt(`data/instances/bld_${id}.json`); if (j) { from = id; break; } } if (!j?.items?.length || from !== f.id) miss(`data/instances/bld_${f.id}.json`); if (!j?.items?.length) return;
    const edge = f.i > 0 && f.i < top && f.poly ? edgeOf(f) : null, sets = new Map(), absolute = f.def.ffl > 3 && Math.min(...j.items.map(i => i.z || 0)) > f.def.ffl * .7, sizes = f.i === top && f.ring ? await assets.jsonOpt('data/furniture.json', {}) || {} : null,
      rooms = j.items.some(i => i.office) && from === f.id ? [] : (ctx.offices || []).filter(o => o.level === f.id && o.poly); // a file without office numbers: look them up
    for (const q of j.items) {
      const it = absolute ? { ...q, z: (q.z || 0) - f.def.ffl } : q, part = it.part || 'furniture', office = rooms.length ? rooms.find(o => inPoly(o.poly, it.p[0], it.p[1]))?.index || 0 : it.office || 0; if (office) officesSeen.set(office, f.id);
      if (part === 'doors') { doors.note(it.id); work(`door ${f.id}`, PRIO.rest + f.i * .01, () => { const s = { high: false, deep: false, handle: instancer.add({ asset: null, items: [it], office, level: f.id }) }; f.sets.push(s); s.door = doors.register(f.id, it, s.handle, office); }); continue; }
      const high = CEILING.has(part) || (part === 'signs' && it.z > 2), deep = !!edge && part !== 'lights' && toSegments(edge, it.p[0], it.p[1]) > DEEP, cast = !SHADOWLESS.has(part), cls = part === 'lights' ? 'lamps' : deep ? 'deep' : edge ? 'rest' : 'near', rise = sizes ? riseOf(f, it, sizes) : undefined, key = [cls, office, +high, +cast, rise].join();
      if (!sets.has(key)) sets.set(key, { office, high, deep, cast, rise, prio: PRIO[cls], items: [] }); sets.get(key).items.push(it);
    }
    for (const { items, office, cast, prio, high, deep, rise } of sets.values()) work(`fittings ${f.id}`, prio + f.i * .01, () => { const s = { high, deep, rise }; s.handle = instancer.add({ asset: null, items, office, level: f.id, cast, visible: high || shows(f, s) }); f.sets.push(s); if (!shows(f, s)) hide(s, false); }); // lamps are added visible even on an open floor: their light counts
  }
  async function outside() { const j = await assets.jsonOpt('data/instances/bld_exterior.json'); if (j) for (const q of j.items) work('exterior instances', PRIO.near, () => { // one by one: the revolving door turns
    const it = Array.isArray(q) ? { id: j.asset, p: [q[0], q[1]], z: q[2] || 0, rot: q[3] || 0, s: q[4] || 1, v: q[5] || 0 } : { ...q, id: q.id || j.asset }, turns = /door/.test(it.id); if (turns) doors.note(it.id); const s = { high: false, deep: false, handle: instancer.add({ asset: null, items: [it], level: 'L00', inside: false }) }; floors[0].sets.push(s); if (turns) s.door = doors.register('L00', it, s.handle, 0); }); }

  // ================================================================ floor logic
  const off = new Float64Array(ids.length), states = [], _m = new THREE.Matrix4(); let explode = store.get('explode') || 0, target = explode, pinned = null; const goal = () => at[store.get('cutaway')] ?? top; let limit = goal();
  function applyOffsets() { offsets(ids.length, explode, { out: off }); for (const f of floors) { if (f.offset === off[f.i] && frames) continue; f.offset = off[f.i]; f.group.position.y = f.def.ffl + f.offset; materials.setLevelY(f.id, f.group.position.y); tell(f, 'place'); stamp++; } group.updateMatrixWorld(true); instancer.invalidate?.(); }
  function applyState() {
    floorState(ids, { cutaway: store.get('cutaway'), explode, limit: Math.ceil(limit - 1e-6) }, states); let ranges = false;
    floors.forEach((f, i) => {
      const s = { ...states[i] }, o = f.state; if (s.visible === o.visible && s.open === o.open) return; f.state = s; if (s.visible !== o.visible) { f.group.visible = s.visible; instancer.setLevelVisible(f.id, s.visible); }
      stamp++; if (s.open !== o.open) { for (const g of f.cuts) range(g, s.open); ranges = true; refresh(f); } for (const w of watchers) w(f); tell(f, 'state');
    });
    if (ranges) { applyNear(); pipeline?.invalidateShadows?.(); }
  }
  /** full detail for the floors around the camera: what lies deep inside the others cannot be seen. Thin parts vanish with the distance, the roof terrace behind its parapet with the line of sight */
  function applyNear() {
    const p = ctx.camera.position, x = p.x, y = -p.z; for (const f of floors) {
      if (!f.ring) continue; const z = p.y - f.group.position.y, side = inPoly(f.ring, x, y) ? 0 : toSegments(edgeOf(f), x, y); f.far = Math.hypot(side, Math.max(0, -z, z - f.def.h)); let news = false;
      if (f.i && f.i < top) { const slack = f.near ? 4 : 0, near = f.id === pinned || (z > -9 - slack && z < 12 + slack && side < REACH.deep + slack); if (near !== f.near) { f.near = near; news = true; } }
      if (f.i === top) { const k = Math.round(sightSlope(f.ring, x, y, z, PARAPET) * 20) / 20; if (k !== f.slope) { const more = k < f.slope; f.slope = k; refresh(f); let grown = false; for (const q of f.roof) { const n = riseCount(q.ends, k), r = q.mesh.geometry.drawRange; grown ||= n > r.count * 1.2; r.count = n; } if (more && grown) pipeline?.invalidateShadows?.(); } }
      for (const q of f.fine) { const v = showsFine(f, q, q.mesh.visible ? .9 : 1); if (q.mesh.visible !== v) q.mesh.visible = v; } const close = showsFine(f, { kind: 'facade' }, f.close ? .9 : 1); if (close !== f.close) { f.close = close; news = true; } if (news) { refresh(f); for (const w of watchers) w(f); } // comes back a little later than it went
    }
  }
  /** once per frame with the final camera (scene.updateMatrixWorld right before the pipeline culls): which bays of the façade it can see, and which floors nobody sees from inside another one. From the wing one looks at the other façade: then the floors behind it count */
  const eye = { e: new Float64Array(20), stamp: -1, P: new Float64Array(16), see: null, on: null, run: [0, 0] };
  function look() {
    const c = ctx.camera; c.updateMatrixWorld(); const E = c.matrixWorld.elements, Q = c.projectionMatrix.elements; let same = eye.stamp === stamp; for (let i = 0; i < 20; i++) { const v = i < 16 ? E[i] : Q[[0, 5, 8, 9][i - 16]]; if (eye.e[i] !== v) { eye.e[i] = v; same = false; } } if (same) return; eye.stamp = stamp;
    const x = E[12], z = E[13], y = -E[14], in_ = f => f.state.visible && !f.state.open && f.ring && z > f.group.position.y - .1 && z < f.group.position.y + f.def.h - .1 && inPoly(f.ring, x, y) && toSegments(edgeOf(f), x, y) > .3, here = floors.find(in_) || null; let across = !bays;
    if (bays) {
      const V = _m.copy(c.matrixWorld).invert().premultiply(c.projectionMatrix).elements, P = eye.P; for (let k = 0; k < 4; k++) { const s = k & 1 ? -1 : 1, j = k >> 1, a = V[3] + s * V[j], b = V[7] + s * V[4 + j], d = V[11] + s * V[8 + j], l = 1 / Math.hypot(a, b, d); P[k * 4] = a * l; P[k * 4 + 1] = b * l; P[k * 4 + 2] = d * l; P[k * 4 + 3] = (V[15] + s * V[12 + j]) * l; }
      const S = eye.see = baysFrom(bays, outline, x, y, here ? 0 : THROUGH[ctx.quality?.name] ?? 16, eye.see || undefined), on = eye.on ??= new Uint8Array(bays.n);
      for (const f of floors) {
        if (!f.runs.length) continue; f.whole = f.state.open; f.shown = f.state.visible; if (f.whole || !f.state.visible) { for (const q of f.runs) q.m.userData.unseen = false; continue; } const y0 = f.group.position.y, mid = y0 + 1.9;
        for (let b = 0; b < bays.n; b++) {
          let v = f === here || S.see[b] === 1; if (!v && S.see[b] === 2) { const k = S.k[b], a = z + (y0 - z) * k, d = z + (y0 + 3 - z) * k; v = d > y0 && a < y0 + 3.1; } // the line of sight has to enter below the ceiling of the same floor
          if (v) { const r = bays.r[b] + 2.6, X = bays.x[b], Z = -bays.y[b]; for (let k = 0; k < 16; k += 4) if (P[k] * X + P[k + 1] * mid + P[k + 2] * Z + P[k + 3] < -r) { v = false; break; } } on[b] = +v;
        }
        let [first, n] = runOf(on, eye.run); f.shown = n > 0; if (n && f !== here) across = true; if (n && n < bays.n) { first = (first + bays.n - 1) % bays.n; n = Math.min(bays.n, n + 2); } // one more at both ends: narrow end faces of the walls
        for (const q of f.runs) { const a = q.ends[first], e = q.ends[first + n]; q.v.setDrawRange(a, e - a); q.n = e - a; q.m.userData.unseen = e === a; }
      }
    }
    for (const f of floors) { const h = !!here && Math.abs(f.i - here.i) > 1 && !(f.runs.length ? f.shown : across); if (h === f.hidden && f.count === f.group.children.length) continue; f.hidden = h; f.count = f.group.children.length; const own = new Set(f.runs.map(q => q.m)); f.group.traverse(o => { if (o.isMesh && !own.has(o)) o.userData.unseen = h && !o.userData.outer; }); }
  }
  group.updateMatrixWorld = force => { look(); THREE.Object3D.prototype.updateMatrixWorld.call(group, force); };
  function focus(id) { pinned = floors[at[id]] ? id : null; applyNear(); return pinned ? Promise.all(floors[at[id]].sets.map(s => s.handle.ready)) : Promise.resolve([]); }
  store.on('cutaway', () => { if (ctx.deterministic) limit = goal(); applyState(); }); store.on('explode', v => { target = v || 0; }); store.on('level', focus); store.on('quality', () => { REACH = reachOf(ctx.quality?.name); stamp++; applyNear(); });
  events.addEventListener('door', e => { const d = e.detail; if (d?.level) doors.set(d); });

  applyOffsets(); applyState(); pinned = store.get('level') || store.get('cutaway');
  // ================================================================ loading: envelope, then shells and lamps of all floors, details last
  const envelope = Promise.all([exterior(), facade()]), outlines = Promise.all(floors.map(async f => { f.poly = (await planOf(f.plan))?.outline || null; f.ring = f.poly || (await assets.jsonOpt('data/plan/common.json'))?.outline || null; }));
  const shellsReady = Promise.all([envelope, outlines]).then(() => { outside(); return Promise.all(floors.map(async f => { await shellOf(f); await fittings(f); })); });
  const complete = shellsReady.then(() => { if (missing.size) ctx.report('building: files not there yet', [...missing].join(' ')); });
  assets.track('world:building', () => complete.catch(e => ctx.report('building', e)));
  await envelope;

  function update(dt) {
    giveBack();
    if (explode !== target) { explode = ctx.deterministic || Math.abs(target - explode) < .0004 ? target : explode + (target - explode) * (1 - Math.exp(-dt * 9)); applyOffsets(); applyState(); }
    if (limit !== goal()) { limit = peel(limit, goal(), dt); applyState(); }
    for (const f of floors) { const k = +f.state.open; if (f.sky !== k) { f.sky = ctx.deterministic || Math.abs(k - f.sky) < .01 ? k : f.sky + (k - f.sky) * (1 - Math.exp(-dt * 8)); materials.setLevelOpen?.(f.id, f.sky); } } // daylight from above enters an open floor
    doors.update(dt); if (ctx.deterministic || frames % 12 === 0) { applyNear(); const p = ctx.camera.position, f = floors.find(q => p.y > q.group.position.y - .2 && p.y < q.group.position.y + q.def.h - .2); if (f?.poly && inPoly(f.poly, p.x, -p.z)) doors.warm(f.id, p.x, -p.z); if (!ctx.deterministic) doors.around('L00', p.x, -p.z, p.y); }
    frames++;
  }
  const box = new THREE.Box3(), level = id => floors[at[id]] || null;
  return {
    group, ready: envelope, shellsReady, complete, queue, floors, doors, officesSeen, update, focus, levelGroup: id => level(id)?.group || null, levelOffset: id => level(id)?.offset || 0, floorState: id => level(id)?.state || null, isNear: id => !!level(id)?.near, isClose: id => !!level(id)?.close, outline: id => level(id)?.poly || null,
    /** meshes for the reflection scene (layer PROXY, CPU arrays complete); without id those of all floors */ proxies: id => (id ? level(id)?.proxies || [] : floors.flatMap(f => f.proxies)),
    /** fn(floor) whenever a floor is opened, hidden or comes near */ watch(fn) { watchers.add(fn); return () => watchers.delete(fn); },
    /** THREE.Vector3 (world) or [x, y, z] (building frame) -> { level, office (record or null) } | null */
    officeAt(p) { const [x, y, z] = p.isVector3 ? [p.x, -p.z, p.y] : p, f = floors.find(q => q.state.visible && z > q.group.position.y - .1 && z < q.group.position.y + q.def.h - .1); if (!f || (f.poly && !inPoly(f.poly, x, y))) return null; return { level: f.id, office: (ctx.offices || []).find(o => o.level === f.id && o.poly && inPoly(o.poly, x, y)) || null }; },
    get bounds() { return box.set(new THREE.Vector3(-.5, -.9, -40.1), new THREE.Vector3(71.6, floors[top].group.position.y + 9, .5)); }, get missing() { return [...missing]; },
    /** what one view pass draws, before the frustum */ get stats() { giveBack(); let calls = 0, tris = 0; for (const f of floors) { const runs = new Map(f.whole ? [] : f.runs.map(q => [q.m, q.n])); f.group.traverseVisible(o => { if (!o.isMesh || o.layers.mask === 8 || o.userData.unseen) return; calls++; const g = o.geometry, r = g.drawRange; tris += runs.get(o) ?? Math.min(g.index?.count ?? 0, r.start + r.count) - r.start; }); } return { calls, tris: Math.round(tris / 3), doors: doors.count, handles: floors.reduce((s, f) => s + f.sets.length, 0), shells: floors.map(f => f.shell || '-').join(' '), queue: queue.stats, missing: missing.size }; },
  };
}
