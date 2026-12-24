// The building: envelope, floor shells with their fittings, and what a floor can do (focus, cutaway, explode, highlight, doors, lifts).
// Files: CONTRACT sections 3 and 4. A missing or half-finished file is reported once and skipped.
//   ctx.building = { group, ready, levelGroup(id), focus(id), officeAt(point), bounds, levelOffset(id), floorState(id), proxies(id), stats }
import * as THREE from 'three';
import { createQueue } from './lib/queue.js';
import { nodesOf, bundle, isAbsolute, cutGeometry, shareGeometry, indexCount } from './lib/parts.js';
import { offsets, floorState, standIns, officeShift, inPoly, toSegments } from './lib/levels.js';

const GEO = 'assets/geo/', CEILING = new Set(['ceiling', 'lights']), SHADOWLESS = new Set(['lights', 'ceiling', 'signs', 'fittings']);
const PRIO = { envelope: 0, shell: 1, lamps: 2, near: 3, rest: 5, deep: 6 };

export async function create(ctx) {
  const { assets, store, materials, instancer, pipeline, levels, events } = ctx, defs = levels.levels, ids = defs.map(l => l.id), at = Object.fromEntries(ids.map((id, i) => [id, i]));
  const group = new THREE.Group(); group.name = 'building'; let frames = 0;
  const queue = createQueue({ track: assets.track, hurry: () => ctx.deterministic || !frames, report: ctx.report }), work = (name, prio, run) => queue.add(run, { name, prio });
  const CUT = i => (i ? (levels.ceiling || 2.95) + .17 : 3.23); // section height of the cutaway: walls of the shells end here with a cap
  const floors = defs.map((d, i) => { const g = new THREE.Group(); g.name = d.id; g.position.y = d.ffl; group.add(g); return { id: d.id, i, def: d, plan: d.plan, group: g, offset: 0, cuts: [], sets: [], proxies: [], plan2d: null, state: { visible: true, open: false } }; });
  const missing = new Set(), miss = p => { missing.add(p); };
  const glb = async p => { try { return (await assets.glb(p)).scene; } catch (e) { if (e.status === 404) miss(p); else ctx.report(p, e); return null; } };

  // ================================================================ geometry
  /** the meshes of `prepared` become part of a floor; every floor has its own draw ranges on shared buffers */
  function put(f, prepared) {
    for (const m of [...prepared.meshes, ...prepared.glass]) { const c = m.geometry.userData.cut; if (!c) continue; m.geometry = shareGeometry(m.geometry); f.cuts.push(m); range(m, f.state.open); }
    f.group.add(prepared.object); f.proxies.push(...prepared.proxies); pipeline?.collect?.();
  }
  const range = (m, open) => { const c = m.geometry.userData.cut; if (open) m.geometry.setDrawRange(0, c.open); else m.geometry.setDrawRange(c.caps, Infinity); };
  /** gathers the nodes of one chunk into as few meshes as possible. Nodes that lie completely above 2 m (ceilings, lamps, sign band) and everything above the section height vanish when the floor is open */
  function* assemble(nodes, name, level, { caps = [] } = {}) {
    const d = defs[level], shift = isAbsolute(nodes, d.ffl) ? -d.ffl : 0, out = [], h = CUT(level), solid = nodes.filter(n => !n.rt), up = n => level < 11 && n.box.min.y + shift > 2, low = solid.filter(n => !up(n)), top = solid.filter(up), two = p => !!materials.table.defs[p.material?.name]?.flags?.includes('two_sided');
    for (const n of nodes) if (n.rt === 'proxy') { out.push(materials.prepare(bundle(`${name}/proxy`, n.prims, { shift, rt: 'proxy' }), { level: d.id })); yield; }
    const lit = solid.some(n => CEILING.has(n.part)) ? '+ceiling' : '', all = [...low.flatMap(n => n.prims), null, ...top.flatMap(n => n.prims)];
    for (const side of [false, true]) { // two-sided materials apart: only they pay for it
      const at = all.indexOf(null), A = all.slice(0, at).filter(p => two(p) === side), B = all.slice(at + 1).filter(p => two(p) === side); if (!A.length && !B.length) continue;
      const kind = p => (materials.isGlass(p.material?.name) ? 'glass' : materials.isLeaf(materials.table.defs[p.material?.name]) ? 'leaf' : 'solid'), C = side ? [] : caps, count = (list, k) => list.reduce((s, p) => s + (kind(p) === k ? indexCount(p) : 0), 0), n = Object.fromEntries(['glass', 'leaf', 'solid'].map(k => [k, { caps: count(C, k), top: count(C, k) + count(A, k) }]));
      const r = materials.prepare(bundle(`${name}${lit}${side ? '2' : ''}`, [...C, ...A, ...B], { shift }), { level: d.id });
      if (level < 11) for (const m of [...r.meshes, ...r.glass]) { yield; const k = m.name.endsWith('#glass') ? 'glass' : m.name.endsWith('#leaf') ? 'leaf' : 'solid'; m.geometry.userData.cut = cutGeometry(m.geometry, h, n[k]); }
      out.push(r); yield;
    }
    return out;
  }
  /** the same thing on another floor */
  const copy = (r, o) => r.place(o);
  const byChunk = scene => { const m = new Map(); for (const n of nodesOf(scene)) { if (!m.has(n.chunk)) m.set(n.chunk, []); m.get(n.chunk).push(n); } return m; };

  async function exterior() {
    const s = await glb(`${GEO}bld_exterior.glb`); if (!s) return;
    for (const [chunk, nodes] of byChunk(s)) { const i = at[chunk] ?? 0; for (const r of await work(`exterior ${chunk}`, PRIO.envelope, () => assemble(nodes, `${chunk}/exterior`, i))) put(floors[i], r); }
  }
  async function facade() {
    const [typ, first] = await Promise.all([glb(`${GEO}bld_facade_typ.glb`), glb(`${GEO}bld_facade_L01.glb`)]);
    const own = first ? await work('facade L01', PRIO.envelope, () => assemble(nodesOf(first), 'L01/facade', 1)) : null; if (own) for (const r of own) put(floors[1], r);
    if (!typ) return; const list = floors.filter(f => f.i >= (own ? 2 : 1) && f.i <= 10), set = await work('facade', PRIO.envelope, () => assemble(nodesOf(typ), 'typ/facade', list[0].i));
    for (const f of list) for (const r of set) if (f !== list[0]) put(f, copy(r, { level: f.id })); for (const r of set) put(list[0], r);
  }
  // ---------- floor shells: one GLB per plan; a floor without its own file borrows the nearest one
  const shells = new Map();
  function shell(plan, level) { // Promise<{ set, level (index of the first user), plan } | null>
    if (!shells.has(plan)) shells.set(plan, (async () => { const s = await glb(`${GEO}bld_${plan}.glb`); return s && { plan, level, set: await work(`shell ${plan}`, PRIO.shell, () => assemble(nodesOf(s), `${plan}/inner`, level)), used: false }; })());
    return shells.get(plan);
  }
  async function shellOf(f) {
    for (const p of standIns(f.plan)) { const s = await shell(p, f.i); if (!s) continue; f.shell = p;
      const office = officeShift(ctx.offices, defs[s.level].id, f.id), first = !s.used && s.level === f.i; if (first) s.used = true; for (const r of s.set) put(f, first ? r : copy(r, { level: f.id, office })); return; }
  }

  // ================================================================ fittings (instances)
  const segs = f => { const o = f.plan2d?.outline; return o ? o.map((a, i) => [a, o[(i + 1) % o.length]]) : null; };
  async function fittings(f) {
    let j = null, from = f.id; const plan = await assets.jsonOpt(`data/plan/${f.plan}.json`); f.plan2d ??= plan?.outline ? plan : (await assets.jsonOpt('data/plan/common.json'));
    for (const id of [f.id, ...standIns(f.plan).filter(p => p !== f.id)]) { j = await assets.jsonOpt(`data/instances/bld_${id}.json`); if (j) { from = id; break; } } if (!j?.items?.length) { miss(`data/instances/bld_${f.id}.json`); return; }
    const edge = f.i > 0 && f.i < 11 ? segs(f) : null, sets = new Map(), absolute = f.def.ffl > 3 && Math.min(...j.items.map(i => i.z || 0)) > f.def.ffl * .7;
    for (const it of j.items) {
      const part = it.part || 'furniture', z = (it.z || 0) - (absolute ? f.def.ffl : 0), high = CEILING.has(part) || (part === 'signs' && z > 2), deep = !!edge && part !== 'lights' && toSegments(edge, it.p[0], it.p[1]) > 9, office = from === f.id ? it.office || 0 : 0, cast = !SHADOWLESS.has(part), key = [part === 'lights' ? 'lamps' : deep ? 'deep' : f.i && f.i < 11 ? 'rest' : 'near', office, +high, +cast].join();
      if (!sets.has(key)) sets.set(key, { office, high, deep, cast, prio: PRIO[key.split(',')[0]], items: [] }); sets.get(key).items.push(absolute ? { ...it, z } : it);
    }
    for (const s of sets.values()) work(`fittings ${f.id}`, s.prio + f.i * .01, () => { const h = instancer.add({ asset: null, items: s.items, office: s.office, level: f.id, cast: s.cast, visible: shows(f, s) }); f.sets.push({ ...s, items: undefined, handle: h }); return h; });
  }
  const shows = (f, s) => !(s.high && f.state.open) && (!s.deep || f.state.open || f.near);

  // ================================================================ floor logic
  const off = new Float64Array(ids.length), states = []; let explode = store.get('explode') || 0, target = explode;
  function applyOffsets() { offsets(ids.length, explode, { out: off }); floors.forEach(f => { f.offset = off[f.i]; f.group.position.y = f.def.ffl + off[f.i]; materials.setLevelY(f.id, f.group.position.y); }); group.updateMatrixWorld(true); }
  function applyState() {
    floorState(ids, { cutaway: store.get('cutaway'), explode }, states);
    floors.forEach((f, i) => { const s = states[i]; if (f.state.visible !== s.visible) { f.group.visible = s.visible; instancer.setLevelVisible(f.id, s.visible); } if (f.state.open !== s.open) { f.state = { ...s }; for (const m of f.cuts) range(m, s.open); pipeline?.invalidateShadows?.(); } f.state = { ...s }; refreshSets(f); });
  }
  function refreshSets(f) { for (const s of f.sets) s.handle.setVisible(shows(f, s)); }
  store.on('cutaway', applyState); store.on('explode', v => { target = v || 0; });

  applyOffsets(); applyState();
  // ================================================================ loading: envelope first, then shells and lamps of all floors, details last
  const envelope = Promise.all([exterior(), facade()]);
  const inner = envelope.then(() => Promise.all(floors.map(async f => { await shellOf(f); await fittings(f); }))).then(() => { if (missing.size) ctx.report('building: files not there yet', [...missing].join(' ')); });
  assets.track('world:building', () => inner.catch(e => ctx.report('building', e)));
  await envelope;

  function update(dt) {
    frames++;
    if (explode !== target) { explode = ctx.deterministic || Math.abs(target - explode) < .0005 ? target : explode + (target - explode) * (1 - Math.exp(-dt * 9)); applyOffsets(); applyState(); }
  }
  const box = new THREE.Box3();
  return {
    group, ready: envelope, complete: inner, queue, floors, levelGroup: id => floors[at[id]]?.group || null, levelOffset: id => floors[at[id]]?.offset || 0, floorState: id => floors[at[id]]?.state || null, proxies: id => (id ? floors[at[id]]?.proxies || [] : floors.flatMap(f => f.proxies)), update,
    get bounds() { return box.set(new THREE.Vector3(-.5, -.9, -40.1), new THREE.Vector3(71.6, floors[11].group.position.y + 9, .5)); }, get missing() { return [...missing]; },
  };
}
