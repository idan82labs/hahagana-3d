// The building: envelope, floor shells with their fittings, and what a floor can do (focus, cutaway, explode, doors, lifts). Files: CONTRACT sections 3 and 4.
// What a storey is (ground floor, office storey, basement, roof) and which façade it has says data/levels.json (core/house.js); a façade that is a file of its own is assets/geo/bld_facade_<name>.glb and may be worn by many storeys.
// A missing or half-finished file is reported once and skipped; storeys with the usual façade borrow the shell of the nearest one of them until their own exists.
//   ctx.building = { group, ready, complete, levelGroup(id), levelOffset(id), floorState(id), isNear(id), isClose(id), focus(id), officeAt(point), bounds, outline(id), proxies(id?), doors, watch(fn), queue, stats }
//   event 'world' { level, what: 'geometry' | 'state' | 'place' }: a floor got meshes, was opened / hidden, has moved
// Every floor is one THREE.Group at its finished floor level; its geometry is level-local. Closed and open floor are two draw ranges of the same mesh (lib/parts.js).
// What cannot be seen is not drawn: seals, rails and lift gear (`…~fine`) only from nearby, fittings deep behind the glass only on floors around the camera, the roof terrace as far as the line of sight over its parapet reaches,
// the façade of the upper floors only in the bays that face the camera, and from inside a closed floor nothing of the others (look()). From some distance on façade, ground floor and roof show a coarse model of
// themselves (lib/coarse.js): half the triangles, the difference is smaller than half a pixel. Shadows, photo mode and ray tracer always see the whole building: mesh.geometry outside of a view pass.
// Phones (ctx.quality.lean): memory comes first. No coarse models, no proxies, no arrays that stay behind on the CPU, and the storeys between ground floor and roof only have shell, façade and lamps. What makes up their rooms is there for
// one of them, the one that somebody visits (`guest`): skirting and rails, doors, sanitary ware, signs, and in interiors.js partitions and furniture. When another one is visited, it goes first, buffers and all.
import * as THREE from 'three';
import { createQueue } from './lib/queue.js';
import { nodesOf, bundle, cutGeometry, shareGeometry, tagOffices, closeJoints, openUndersides, indexCount, capMesh, isFine, sortByRise, riseCount, sortByBay, drawOnce, cutLong, cutWells, placesBelow, apart, halves } from './lib/parts.js';
import { offsets, floorState, peel, standIns, officeShift, inPoly, toSegments, deepLimit, reachOf, longest, sightSlope, depthIn, baysOf, baysFrom, runOf } from './lib/levels.js';
import { createDoors, leavesOf, findLeaves, liftsOf, findCarDoors, CUBICLE } from './lib/doors.js';
import { coarse, sourceOf } from './lib/coarse.js'; import { afar, mark, nearby, region, HOUSE } from './lib/afar.js'; import { findBars, packBars, without } from './lib/rails.js'; import { createRails } from '../render/rails.js';
import { slim, slimIndex, spare, useCard, discard, fresh, giveBack } from './lib/lean.js';
import { direct } from '../core/quality.js'; import { houseOf } from '../core/house.js';

const GEO = 'assets/geo/', CEILING = new Set(['ceiling', 'lights']), SHADOWLESS = new Set(['lights', 'ceiling', 'signs', 'fittings']), WIDE = .7; // no sun gets to what sits at a ceiling; only wide lamps (m, the narrower side) that hang into the lobby stand in its way
const THROUGH = { low: 3, medium: 9 }; // metres that one can look through the building at its glass corners (else 16)
const PACK = 45e3, PACK_LEAN = 21e3 /* few enough corners for an index of 2 bytes */, PARAPET = 1.05, INDOORS = 140 /* m: from farther away nobody sees through the glass doors of a stair house on the roof into its rooms */; // triangles prepared in one go; metres of parapet around the roof terrace
const PRIO = { envelope: 0, shell: 1, lamps: 2, near: 3, rest: 5, deep: 6, coarse: 7 };
const awayOf = tier => (direct ? HOUSE.away : (COARSE[tier] || COARSE.high)[0]), COARSE = { low: [20, .025], medium: [26, .02], high: [36, .016], ultra: [60, .015] }, ZOOM = Math.tan(25 * Math.PI / 180); // metres (at a field of view of 50 degrees) from which the coarse model is used, size of what collapses in it
const NOTHING = new THREE.MeshBasicMaterial({ visible: false }), ROOMS = /\/(inner|fitout)/ /* what the light model of a closed storey stands in for (rooms.js, phones) */;

export async function create(ctx) {
  const { assets, store, materials, instancer, pipeline, levels, events } = ctx, house = houseOf(ctx), defs = house.levels, ids = defs.map(l => l.id), at = Object.fromEntries(ids.map((id, i) => [id, i])), { ground: BASE, roof: ROOF } = house.at /* positions, -1 = there is none */, tier = ctx.quality?.name, made = (ctx.quality?.once || ctx.quality)?.name /* what stays for the whole visit: core/climb.js */, lean = !!ctx.quality?.lean, DEEP = deepLimit(made), LONG = longest(made), BIT = (COARSE[made] || COARSE.high)[1]; let REACH = reachOf(tier), AWAY = awayOf(tier);
  const group = new THREE.Group(); group.name = 'building'; let frames = 0, stamp = 0, bays = null, outline = null; // stamp: goes up when look() has to run although the camera rests
  const rowsOf = test => new Set(Object.entries(materials.table.defs).filter(([, d]) => d?.emit && test(d.emit)).map(([id]) => materials.matIndex(id))), BRIGHT = rowsOf(() => true), /** light strips of the façade */ STRIPS = rowsOf(e => e.channel === 'facade');
  const queue = createQueue({ ...(direct ? { budget: 4 } : {}) /* phones: a slice and a picture have to fit into a sixtieth of a second together */, track: assets.track, hurry: () => ctx.deterministic || !frames || (direct && !globalThis.__READY) /* phones: the loading screen is still up */, moving: () => direct && !!ctx.motion?.fast, report: ctx.report }), work = (name, prio, run, at) => queue.add(run, { name, prio, at });
  const CUT = i => Math.min((defs[i]?.clear || 2.95) + .17, 3.23); // section height of the cutaway, above the ceiling: the walls of the shells end here with a cap
  const floors = defs.map((d, i) => { const g = new THREE.Group(); g.name = d.id; g.position.y = d.ffl; group.add(g); return { id: d.id, i, def: d, plan: d.plan, group: g, offset: 0, cuts: [], skin: [], runs: [], lends: [], fine: [], roof: [], /** the rooms of the stair houses on the roof */ houses: [], /** doors that lead from them into the open air, see wayOf() */ ways: [], sets: [], proxies: [], whole: true, hidden: false, count: 0, poly: null, ring: null, /** a storey between ground floor and roof, or below the ground */ mid: i !== BASE && i !== ROOF, near: i === BASE || i === ROOF, close: true, far: 0, slope: -Infinity, sky: 0, state: { visible: true, open: false } }; });
  const missing = new Set(), miss = p => { missing.add(p); }, watchers = new Set(), tell = (f, what) => { ctx.emit('world', { level: f.id, what }); }, officesSeen = new Map();
  const read = async p => { try { const g = await assets.glb(p); g.scene.userData.lightmap = g.asset?.extras?.lightmap?.id; if (g.done) g.scene.userData.done = g.done; return g.scene; } catch (e) { if (e.status === 404) miss(p); else ctx.report(p, e); return null; } }, used = s => s?.userData.done?.() /* phones: everything is read, the next file may come */; if (lean) useCard(ctx);
  const glb = lean ? async p => mark(await fresh(read, p, assets), p, assets) : read;
  /** outline and room side of the façade of a floor */
  const plans = new Map(), planOf = p => { if (!plans.has(p)) plans.set(p, assets.jsonOpt(`data/plan/${p}.json`).then(j => (j?.outline ? j : null))); return plans.get(p); };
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
    if (windows) { const R = (ctx.offices || []).filter(o => o.level === f.id && o.index > 0 && o.poly); if (R.length) for (const m of prepared.glass) if (m.geometry.attributes.aOffice) tagOffices(m.geometry, (x, y) => R.find(o => inPoly(o.poly, x, y))?.index); if (lean) for (const m of prepared.glass) slim(m.geometry, { index: !!m.geometry.userData.doors, keep: true }); /* spare() gives the arrays back after the last floor */ }
    for (const m of all) { const g = m.geometry, u = g.userData, q = { m, g, more: [] }; if (u.bays || u.coarse) { const { v } = lends(f, m); if (v) q.more.push(v); } if (u.doors) f.skin.push(q); }
    for (const m of prepared.meshes) { drawOnce(m); if (prepared.front) m.renderOrder = -1; } // the façade first: what it hides behind it costs nothing then
    if (prepared.fine) for (const mesh of all) { mesh.userData.shadowMaterial = null; const { cut, index } = { cut: mesh.geometry.userData.cut, index: mesh.geometry.index }; mesh.userData.fine = prepared.fine[0] === 's' && cut?.open < index?.count ? { start: cut.open, count: Infinity } /* the grid of the ceiling: it would flicker */ : true /* not drawn while the view moves fast: render/quick.js */; const q = { mesh, kind: prepared.fine }; f.fine.push(q); mesh.visible = showsFine(f, q); }
    if (prepared.rooms) { f.houses.push(...prepared.meshes); for (const m of prepared.meshes) m.visible = f.far < INDOORS; }
    if (prepared.ends) { const q = { mesh: prepared.meshes[0], ends: prepared.ends }; f.roof.push(q); q.mesh.geometry.setDrawRange(0, riseCount(q.ends, f.slope)); }
    f.group.add(prepared.object); f.proxies.push(...prepared.proxies); pipeline?.collect?.(); tell(f, 'geometry');
  }
  /** The view passes may draw something else than the mesh's own geometry g: v = its triangles in the order of the façade bays (a run of them is drawn), w = the coarse model (likewise in bays, or sorted like the roof), o = that of the open floor */
  let zoomed = 1; /* tangent of half the field of view against 50 degrees, applyNear() */ const lent = new Set(), lenders = new WeakMap(), rules = { coarse: true }, giveBack = () => { for (const q of lent) q.m.geometry = q.g; lent.clear(); };
  const drawn = q => { const far = q.far && rules.coarse && q.g.index === q.index; return (q.v ? q.f.whole : q.f.state.open) ? (far && q.f.state.open && q.o) || q.g : (far && ((q.f.offset && (q.a || q.all) /* lifted: it can be seen from below as well */) || (eye.low && q.l) || q.w)) || (q.near && eye.beside && q.g.index === q.index && q.near) || q.v || q.g; }; // an open door is cut out of g and v only
  function lends(f, m) {
    const g = m.geometry, { bays: b, coarse: c } = g.userData, q = { f, m, g, index: g.index, v: null, ends: null, w: null, wEnds: null, o: null, far: direct && f.far * zoomed > AWAY, all: null /* phones: the coarse model with everything, for the shadows */, l: null /* and what of it can be seen from the street */, lEnds: null, near: null /* phones, ground floor: what of the fine one can be seen from outside */, a: null /* lifted: all but the bars */, bars: null /* the thin bars of the house, drawn as lines (render/rails.js) */ }; f.lends.push(q); lenders.set(m, q);
    if (b) { q.v = shareGeometry(g); q.v.userData = { doors: b.doors }; q.v.setIndex(b.index); q.ends = b.ends; f.runs.push(q); } if (c) coarsen(c, q);
    m.onBeforeRender = (_r, _s, _c, _g, material) => { const k = material === m.userData.shadowMaterial ? (q.far && q.all) || g : drawn(q); m.geometry = k; if (k === g) return; if (!lent.size) queueMicrotask(giveBack); lent.add(q); }; m.userData.versions = () => [q.g, q.v, q.w, q.l, q.a, q.o, q.near]; return q;
  }
  const rails = direct ? createRails(ctx) : null, /** the bars belong to the coarse model: seen when that is */ line = () => { for (const f of floors) for (const q of f.lends) if (q.bars) { const g = drawn(q), unseen = q.m.userData.unseen || !(g === q.w || g === q.l || (q.a && g === q.a)); for (const m of q.bars) { m.userData.unseen = unseen; rails.placed(m, !f.offset && !floors[f.i + 1]?.offset && floors[f.i + 1]?.state.visible !== false); } } };
  /** makes the coarse model when everything else is there. three.js uploads buffers of the meshes in the scene only: `carrier` is never drawn, a frame later its buffers can be lent */
  const arriving = new Set();
  function coarsen(c, q) {
    c.users.push(q); if (c.made) { give(c, q); return; } if (c.users.length > 1) return;
    const carry = () => { const m = new THREE.Mesh(new THREE.BufferGeometry(), NOTHING); m.name = 'coarse'; m.userData = { unseen: true, far: true, depthMaterial: null, shadowMaterial: null }; group.add(m); return m; }, carrier = carry(), second = c.open ? carry() : null; if (c.g) { carrier.geometry = c.g; c.frame = frames; arriving.add(c); return; } // phones: it is there already (distant)
    work(`coarse ${q.m.name}`, PRIO.coarse, function* () {
      const g = yield* coarse(c.src, BIT); if (second) { yield; second.geometry = c.o = yield* coarse({ ...c.src, index: c.src.index.subarray(0, c.open), from: 0 }, BIT); } c.src = null; yield; if (c.bays) { const s = sortByBay(g, c.bays.at, c.bays.n); g.setIndex(s.index); c.ends = s.ends; } else if (c.ring) c.ends = sortByRise(g, depthIn(c.ring), PARAPET); carrier.geometry = g; c.frame = frames; c.g = g; arriving.add(c);
    });
  }
  function give(c, q) { q.w = shareGeometry(c.g); if (c.low) { q.all = c.all; q.a = c.rest; q.l = shareGeometry(c.low); q.lEnds = c.lowEnds; q.near = c.near; if (c.bars) { q.bars = c.bars.map(b => rails.mesh(b, q.f.i, q.f.id)); q.f.group.add(...q.bars); pipeline?.collect?.(); } } q.wEnds = c.ends; q.o = c.o; if (c.ring) q.w.setDrawRange(0, riseCount(c.ends, q.f.slope)); stamp++; ctx.pipeline?.pair?.touch(); }
  const copyOf = (r, o) => Object.assign(r.place(o), { fine: r.fine, front: r.front }), showsFine = (f, q, k = 1) => (q.kind === 'shell' ? f.near : f.far * k < REACH[q.kind]) || (f.state.open && f.far * k < REACH.open);
  /** gathers the nodes of one chunk into as few meshes as possible. Nodes that lie completely above 2 m (ceilings, lamps, sign band) and everything above the section height vanish when the floor is open. kind: what counts as fine detail (lib/parts.js) */
  function* assemble(nodes, name, level, kind, { caps = [], swing = [], bays = null, lifts = [], lightmap, outline = null, pick = '' /* 'main' | 'fine': only these */, panes = false /* the windows get office numbers in put() */, site = kind === 'roof' /* its heights count from the ground: the roof and what belongs to no storey; all others count from their own floor (CONTRACT section 4). Never guessed from the heights: the handrails of a floor end above the next one */ } = {}) { // lightmap: { level id: id of the atlas } from the file, a baked map only fits the atlas it was made for
    const d = defs[level], shift = site ? -d.ffl : 0, out = [], solid = nodes.filter(n => !n.rt), high = n => level !== ROOF && n.box.min.y + shift > 2, flags = p => materials.table.defs[p.material?.name]?.flags, two = p => !!flags(p)?.includes('two_sided'), small = new Set(), depth = level !== ROOF && outline && materials.bake?.manifest?.volume ? depthIn(outline) : null, behind = depth && ((x, y) => depth(x, y) > .05);
    const unlit = new Set(nodes.filter(n => (kind === 'shell' ? /^(slab|ceiling|lights)/ : kind === 'shop' ? /^slab/ : /^$/).test(n.part)).flatMap(n => n.prims)); // nobody sees the slabs and the upper side of the hung ceilings, their lower side has a light map
    const primsOf = part => nodes.filter(n => n.part === part && !n.rt).flatMap(n => n.prims), wells = (kind === 'shell' && floors[level].wells) || [], slabs = new Set(wells.length ? primsOf('slab') : []), flights = slabs.size ? primsOf('core') : [], below = placesBelow(flights.map(p => p.geometry), slabs.size ? wells : []);
    const rooms_ = level === ROOF ? materials.light.tests[ROOF] : null, own = new Set() /* what belongs to the rooms on the roof */; if (rooms_?.list.length) {
      if (kind === 'roof') for (const p of primsOf('slab')) { cutWells(p.geometry, floors[level].wells || []); yield; } const parts = yield* apart(solid.flatMap(n => n.prims).filter(p => !materials.isGlass(p.material?.name) && !flags(p)?.includes('foliage')), rooms_, shift, d.h - .25);
      for (const n of solid) n.prims = n.prims.flatMap(p => { const [a, b] = parts.get(p) || [null, p]; if (a) own.add(a); return [a, b].filter(Boolean); });
    }
    for (const n of nodes) if (n.rt === 'proxy') { if (lean && !ctx.wg) continue; out.push(materials.prepare(bundle(`${name}/proxy`, n.prims, { shift, rt: 'proxy' }), { level: d.id, lightmap })); yield; } else for (const p of n.prims) if (isFine(kind, n.part, p.material?.name)) small.add(p);
    if (lean && kind === 'shell' && wells.length) for (const n of solid) { if (!n.prims.some(p => small.has(p))) continue; const q = []; for (const p of n.prims) { if (!small.has(p)) { q.push(p); continue; } const [a, b] = halves(p, wells); if (a && pick !== 'fine') { small.delete(a); q.push(a); } if (b) { small.add(b); q.push(b); } } n.prims = q; yield; } // handrails and balusters of the stairs belong to the storey itself: from a stairwell one sees those of all the others too
    const low = solid.filter(n => !high(n)).flatMap(n => n.prims), up = solid.filter(high).flatMap(n => n.prims), lit = solid.some(n => CEILING.has(n.part)) ? '+ceiling' : ''; // materials.prepare looks for lamps in nodes with that word
    const sort = p => (materials.isGlass(p.material?.name) ? 'glass' : flags(p)?.includes('foliage') ? 'leaf' : 'solid'), of = m => (m.name.endsWith('#glass') ? 'glass' : m.name.endsWith('#leaf') ? 'leaf' : 'solid'), count = (list, k) => list.reduce((s, p) => s + (sort(p) === k ? indexCount(p) : 0), 0);
    for (const room of own.size ? [false, true] : [false]) for (const fine of pick ? [pick === 'fine'] : [false, true]) for (const side of [false, true]) { // two-sided materials apart: only they pay for it
      const mine = p => two(p) === side && small.has(p) === fine && own.has(p) === room, A = low.filter(mine), B = up.filter(mine), C = side || fine || level === ROOF ? [] : caps; if (!A.length && !B.length) continue;
      const packs = [[]]; let size = 0; for (const p of [...A, ...B]) { const c = indexCount(p) / 3; if (size && size + c > (lean ? PACK_LEAN : PACK)) { packs.push([]); size = 0; } packs[packs.length - 1].push(p); size += c; }
      for (const [k, pack] of packs.entries()) { // large files in several steps
        const a = pack.filter(p => A.includes(p)), b = pack.filter(p => B.includes(p)), c = k ? [] : C;
        for (const p of a.filter(p => slabs.has(p))) { for (const [i, g] of cutWells(p.geometry, wells, below)) { const q = new THREE.Mesh(g, flights[below[i][2]].material); q.matrixWorld.copy(p.matrixWorld); unlit.add(q); a.push(q); } yield; } // the landings that one sees from below have the finish of the flights
        if (behind) for (const p of [...a, ...b]) if (sort(p) === 'solid' && !unlit.has(p) && cutLong(p.geometry, LONG, behind)) yield; // both before the counts below
        const n = Object.fromEntries(['glass', 'leaf', 'solid'].map(q => [q, { caps: count(c, q), top: count(c, q) + count(a, q) }])), whole = bundle(`${name}${room ? '~rooms' : ''}${fine ? '~fine' : lit}${side ? '2' : ''}${k ? `~${k}` : ''}`, [...c, ...a, ...b], { shift }), o = { level: d.id, lightmap, refined: true, ...(room ? { interior: true, cast: false /* the outer faces of its walls do */ } : {}) }, r = materials.preparing ? yield* materials.preparing(whole, o) : materials.prepare(whole, o);
        if (fine) r.fine = kind; r.rooms = room; r.front = !fine && !room && (kind === 'facade' || kind === 'roof'); if (level > 0 /* there is a storey below */) for (const m of r.meshes) openUndersides(m.geometry, floors[level].wells);
        if (direct) for (const m of r.glass) closeJoints(m.geometry, kind === 'facade' ? [0, d.h] : []);
        if (level !== ROOF) for (const m of [...r.meshes, ...r.glass]) {
          yield; const g = m.geometry, u = g.userData; u.cut = cutGeometry(g, CUT(level), n[of(m)]); if (swing.length) { yield; u.doors = findLeaves(g, swing); } else if (lifts.length && of(m) === 'solid') { yield; u.doors = findCarDoors(g, lifts, materials.matIndex('elevator_steel')); u.cars = !!u.doors; }
          if (bays) { yield; const s = sortByBay(g, bays.at, bays.n, u.cut.caps); u.bays = { ...s, doors: swing.length ? findLeaves({ attributes: g.attributes, index: s.index }, swing) : null }; }
        }
        else if (kind === 'roof' && !room && r.meshes.length === 1 && floors[level].ring) { yield; r.ends = sortByRise(r.meshes[0].geometry, depthIn(floors[level].ring), PARAPET); }
        if (lean) for (const m of [...r.meshes, ...r.glass]) { const { doors, bays: b } = m.geometry.userData; if (direct && !fine && !side && !room && kind !== 'shell' && of(m) === 'solid' && m.geometry.index.count > 4500) yield* distant(m.geometry, { kind, level, bays, outline, ring: r.ends ? floors[level].ring : null }); if (!panes || !r.glass.includes(m)) slim(m.geometry, { index: !!doors }); if (m.geometry.userData.near) slim(m.geometry.userData.near); if (b && !b.doors) b.index = slimIndex(b.index); yield; }
        else if (!fine && !side && !room && kind !== 'shell') for (const m of r.meshes) { const g = m.geometry, from = g.userData.cut?.caps || 0; if (of(m) === 'solid' && g.index.count - from > 4500) g.userData.coarse = { src: sourceOf(g, from, BRIGHT), open: g.userData.cut?.open || 0, bays, ring: r.ends ? floors[level].ring : null, users: [], made: false, o: null }; }
        out.push(r); yield;
      }
    }
    return out;
  }
  /** what a line has to know about a material, by its row */ const tones = [], tone = row => { if (!tones.length) for (const [id, d] of Object.entries(materials.table.defs)) tones[materials.matIndex(id)] = { c: d.avg || new THREE.Color(d.color).toArray(), rough: d.rough ?? .5, metal: d.metal ?? 0, spec: d.spec ?? .5, glow: d.emit ? new THREE.Color(d.emit.color).multiplyScalar(d.emit.knits).toArray() : null }; return tones[row] || tones[0]; };
  /** phones: the model for the distance, before the arrays go to the graphics card (lib/afar.js). From afar nobody sees the inner side of the frames of the upper floors, nor what looks up above the ceilings and down below the floor of the ground floor */
  function* distant(g, { kind, level, bays, outline, ring }) {
    const D = kind === 'facade' && floors[level].mid && outline ? depthIn(outline) : null, inner = (x, y, z, a, b, c, w) => w < .25 /* walls beside a balcony can be seen through the panes next to them */ && c < .7 && c > -.7 && D(x + a * .05, y + b * .05) - D(x, y) > .02, shop = (x, y, z, a, b, c) => (c > .7 && z > 2.6) || (c < -.7 && z < .3);
    const { all, seen, low } = yield* afar(g, HOUSE.bit, { from: g.userData.cut?.caps || 0, bright: BRIGHT, skip: D ? inner : kind === 'shop' ? shop : null }), c = { g: seen, all, low, users: [], made: false, o: null, ring, ends: null, lowEnds: null, near: level === BASE ? nearby(g, g.userData.cut?.caps || 0) : null, bars: null, rest: null }; yield;
    { // thin bars go out of what is drawn and come back as lines (lib/rails.js); they still throw their shadows
      const O = seen.attributes.aOffice.data.array, step = seen.attributes.aOffice.data.stride, at0 = seen.attributes.aOffice.offset, ring_ = outline?.length > 2 ? outline : null, E = ring_?.map((a, i) => [a, ring_[(i + 1) % ring_.length]]), d = defs[level];
      const { bars, takes } = yield* findBars(all, { keep: r => BRIGHT.has(r) && !STRIPS.has(r), lamp: r => STRIPS.has(r), outside: v => O[v * step + at0] >> 14 !== 2, seams: kind === 'facade' ? [0, d.h] : [], depth: ring_ && ((x, y) => (inPoly(ring_, x, y) ? 1 : -1) * toSegments(E, x, y)) }); yield;
      if (bars.length) { for (const q of [seen, low]) q.setIndex(without(q, takes)); c.rest = shareGeometry(all); c.rest.setIndex(without(all, takes)); c.bars = [...new Set(bars.map(b => b.lamp))].sort((a, b) => a - b).map(row => Object.assign(packBars(bars.filter(b => b.lamp === row), tone), { glow: row < 0 ? null : tone(row).glow })); yield; }
    }
    if (bays) for (const [q, k] of [[seen, 'ends'], [low, 'lowEnds']]) { const s = sortByBay(q, bays.at, bays.n); q.setIndex(s.index); c[k] = s.ends; } else if (ring) c.ends = sortByRise(seen, depthIn(ring), PARAPET); for (const q of [all, seen, low, c.rest]) if (q) slim(q); g.userData.coarse = c; g.userData.near = c.near;
  }
  const hinge = (f, list) => { for (const d of list) doors.skin(f.id, d, f.skin); };
  const byChunk = scene => { const m = new Map(); for (const n of nodesOf(scene)) { if (!m.has(n.chunk)) m.set(n.chunk, []); m.get(n.chunk).push(n); } return m; };

  /** what belongs to no kind of storey: base, canopy, sign, parapet, and the whole front of a ground floor that has no façade of its own */
  async function exterior() {
    const own = BASE >= 0 && !defs[BASE].facade, plan = own ? defs[BASE].plan : null, [s, caps, swing, ground] = await Promise.all([glb(`${GEO}bld_exterior.glb`), own ? section(plan, BASE) : [], own ? portals(plan) : [], own ? planOf(plan) : null]); if (!s) return;
    for (const [chunk, nodes] of byChunk(s)) { const i = at[chunk] ?? Math.max(BASE, 0); for (const r of await work(`exterior ${chunk}`, PRIO.envelope, () => assemble(nodes, `${chunk}/exterior`, i, 'facade', { site: true, ...(i === BASE && own ? { caps, swing, outline: ground?.outline } : {}), lightmap: s.userData.lightmap }))) put(floors[i], r, false, i === BASE); }
    used(s); if (own) hinge(floors[BASE], swing);
  }
  /** the façades by name: [{ name, list: the storeys that wear it, lowest first }], the one of the usual storey last. That one is drawn in bays, and storeys whose own façade is missing borrow it */
  const usual = defs[house.at.low]?.facade, wear = new Map(); for (const f of floors) { const n = f.def.facade; if (n) { if (!wear.has(n)) wear.set(n, []); wear.get(n).push(f); } }
  async function facades() {
    const file = n => glb(`${GEO}bld_facade_${n}.glb`), names = [...wear.keys()].sort((a, b) => (a === usual) - (b === usual)), early = lean ? null /* one after the other */ : new Map(names.map(n => [n, file(n)])), typical = usual && await planOf(defs[house.at.low].plan); if (typical) { outline = typical.outline; bays = baysOf(outline); }
    for (const n of names) {
      const list = wear.get(n), typ = n === usual, i = list[0].i, [s, caps, swing, plan] = await Promise.all([early ? early.get(n) : file(n), section(defs[i].plan, i), portals(defs[i].plan), planOf(defs[i].plan)]); if (!s) { if (!typ && usual) wear.set(usual, [...wear.get(usual), ...list.filter(f => f.mid)].sort((a, b) => a.i - b.i)); continue; }
      const set = await work(typ ? 'facade' : `facade ${n}`, PRIO.envelope, () => assemble(nodesOf(s), `${n}/facade`, i, 'facade', { caps, swing, bays: typ ? bays : null, lightmap: s.userData.lightmap, outline: plan?.outline, panes: true })), panes = set.flatMap(r => r.glass.map(m => m.geometry)); used(s);
      for (const f of list.slice(1)) for (const r of set) put(f, copyOf(r, { level: f.id }), true, !typ && f.i !== ROOF); for (const r of set) put(list[0], r, true, !typ && i !== ROOF); if (lean) panes.forEach(spare); for (const f of list) hinge(f, swing);
    }
  }
  // ---------- floor shells: one GLB per plan
  const shells = new Map(); /** phones: light models of the closed storeys (rooms.js) */ let rooms = null;
  function shell(plan, level) { // Promise<{ set, level (index of its first user) } | null>
    if (!shells.has(plan)) shells.set(plan, (async () => { const [s, p] = await Promise.all([glb(`${GEO}bld_${plan}.glb`), planOf(plan), outlines]), out = s && { level, used: false, set: await work(`shell ${plan}`, PRIO.shell, () => assemble(nodesOf(s), `${plan}/inner`, level, level === BASE ? 'shop' : level === ROOF ? 'roof' : 'shell', { lifts: liftsOf(p), lightmap: s.userData.lightmap, outline: p?.outline, pick: lean && floors[level].mid ? 'main' : '' }), plan) }; used(s); return out; })());
    return shells.get(plan);
  }
  const alike = [...new Set((wear.get(usual) || []).map(f => f.plan))], friends = plan => standIns(plan, alike); // plans of the storeys that can stand in for each other
  async function shellOf(f) {
    for (const p of friends(f.plan)) {
      const s = await shell(p, f.i); if (!s) continue; f.shell = p; const own = !s.used && s.level === f.i, office = officeShift(ctx.offices, defs[s.level].id, f.id); if (own) s.used = true;
      for (const r of s.set) put(f, own ? r : copyOf(r, { level: f.id, office })); doors.cars(f.id, f.skin); if (f.mid) rooms?.add(f, p, office); return;
    }
  }

  // ================================================================ fittings: lamps, doors, sanitary ware, signs … (instances)
  const doors = createDoors(ctx, { parentOf: id => floors[at[id]]?.group, work });
  const shows = (f, s) => !(s.high && f.state.open) && (!s.deep || f.state.open || f.near) && !(s.rise <= f.slope) && (!s.way || s.way.within === s.within), hide = (s, v) => s.handle.setVisible(v, { light: true }), refresh = f => { for (const s of f.sets) hide(s, shows(f, s) && !s.door?.shown); };
  /** steepest line of sight over the parapet that still reaches a thing on the roof (H high, R around its middle), in steps: see sightSlope(). What is lower than the parapet shows as soon as the camera is higher */
  const riseOf = (f, it, [H, R]) => { const [x, y] = it.p, s = it.s || 1, h = (it.z || 0) + H * s - PARAPET; if (!inPoly(f.ring, x, y)) return Infinity; const k = h / Math.max(.3, toSegments(edgeOf(f), x, y) - R * s); return h > 0 ? [.1, .25, .5, 1, 2].find(q => k < q) ?? Infinity : 0; };
  /** [height, half width] of models: from the catalogue, from the file or, when the instancer has emptied that already, from there */
  async function sizesOf(ids) {
    const cat = await assets.jsonOpt('data/furniture.json', {}) || {}; return new Map(await Promise.all([...new Set(ids)].map(async id => {
      const q = cat[id]?.size; if (q) return [id, [q[2], Math.hypot(q[0], q[1]) / 2]]; const path = /[/.]/.test(id) ? id : `assets/furniture/${id}.glb`, c = lean && assets.box && await assets.box(path).catch(() => null); if (c) return [id, [c.max[1], Math.hypot(Math.max(c.max[0], -c.min[0]), Math.max(c.max[2], -c.min[2]))]]; const g = await assets.glb(path).catch(() => null), a = instancer.assets?.get?.(path); if (a?.top) return [id, [a.top, Math.hypot(a.hx, a.hz)]];
      const b = g?.scene && new THREE.Box3().setFromObject(g.scene); return [id, b && !b.isEmpty() ? [b.max.y, Math.hypot(Math.max(b.max.x, -b.min.x), Math.max(b.max.z, -b.min.z))] : [6, 1]]; })));
  }
  /** a door on the roof between a room and the open air stands there twice: lit like the room for whoever looks at its inner face, like the terrace for everybody else. -> { its place, n: into the room, within: the eye is on that side }, null for other doors */
  const wayOf = it => { const t = materials.light.tests[ROOF], a = (it.rot || 0) * Math.PI / 180, n = [-Math.sin(a), Math.cos(a)], at = d => [it.p[0] + n[0] * d, it.p[1] + n[1] * d], d = t?.at ? [.35, -.35].find(d => t.at(...at(d)) >= 0 && t.open(...at(-d))) : 0; return d ? { x: it.p[0], y: it.p[1], n: n.map(v => v * Math.sign(d)), within: false } : null; };
  const late = []; let wide = null;
  async function fittings(f, g = null) { // g: a visit (phones)
    wide ??= new Set(Object.entries(await assets.jsonOpt('data/furniture.json', {}) || {}).filter(([, q]) => q.mount === 'ceiling' && Math.min(q.size?.[0], q.size?.[1]) > WIDE).map(q => q[0]));
    let j = null, from = f.id; for (const id of new Set([f.id, ...friends(f.plan)])) { j = await assets.jsonOpt(`data/instances/bld_${id}.json`); if (j) { from = id; break; } } if (!j?.items || from !== f.id) miss(`data/instances/bld_${f.id}.json`) /* an empty list is one: a roof without a terrace */; if (!j?.items?.length || g && !g.alive) return;
    if (f.i !== ROOF || !f.ring) place(f, j.items, from === f.id, null, g); else late.push(work('roof', PRIO.near, () => {}).then(() => sizesOf(j.items.map(i => i.id))).then(sizes => place(f, j.items, true, sizes)));
  }
  function place(f, items, own, sizes = null, g = null) {
    const edge = f.mid && f.poly ? edgeOf(f) : null, sets = new Map(), absolute = f.i === ROOF && f.def.ffl > 3 && Math.min(...items.map(i => i.z || 0)) > f.def.ffl * .7,
      rooms = items.some(i => i.office) && own ? [] : (ctx.offices || []).filter(o => o.level === f.id && o.poly); // a file without office numbers: look them up
    for (const q of items) {
      const it = absolute ? { ...q, z: (q.z || 0) - f.def.ffl } : q, part = it.part || 'furniture'; if (lean && f.mid && (part === 'lights') === !!g) continue; const office = rooms.length ? rooms.find(o => inPoly(o.poly, it.p[0], it.p[1]))?.index || 0 : it.office || 0; if (office) officesSeen.set(office, f.id);
      const high = CEILING.has(part) || (part === 'signs' && it.z > 2), deep = !!edge && part !== 'lights' && toSegments(edge, it.p[0], it.p[1]) > DEEP, cast = !SHADOWLESS.has(part) || (part === 'lights' && wide.has(it.id)), cls = part === 'lights' ? 'lamps' : deep ? 'deep' : edge ? 'rest' : 'near';
      if (part === 'doors' || CUBICLE.test(it.id)) { // one by one: they can be opened
        doors.note(it.id); work(`door ${f.id}`, (part === 'doors' ? PRIO.rest : PRIO[cls]) + f.i * .01, () => { if (g && !g.alive) return; const way = f.i === ROOF && part === 'doors' ? wayOf(it) : null, all = (way ? [false, true] : [undefined]).map(within => { const s = { high: false, deep: deep && part !== 'doors', guest: !!g, way, within }; s.handle = instancer.add({ asset: null, items: [it], office, level: f.id, cast, inside: within, visible: shows(f, s), guest: !!g }); f.sets.push(s); return s; }); if (way) f.ways.push(way); const door = doors.register(f.id, it, { setVisible: v => { for (const s of all) hide(s, v && shows(f, s)); } }, office); for (const s of all) s.door = door; }, f.id); continue;
      }
      const rise = sizes ? riseOf(f, it, sizes.get(it.id)) : undefined, key = [cls, office, +high, +cast, rise].join();
      if (!sets.has(key)) sets.set(key, { office, high, deep, cast, rise, prio: PRIO[cls], items: [] }); sets.get(key).items.push(it);
    }
    for (const { items, office, cast, prio, high, deep, rise } of sets.values()) work(`fittings ${f.id}`, prio + f.i * .01, () => { if (g && !g.alive) return; const s = { high, deep, rise, guest: !!g }; s.handle = instancer.add({ asset: null, items, office, level: f.id, cast, visible: high || shows(f, s), guest: !!g }); f.sets.push(s); if (!shows(f, s)) hide(s, false); }, f.id); // lamps are added visible even on an open floor: their light counts
  }
  async function outside() { const j = await assets.jsonOpt('data/instances/bld_exterior.json'), f = floors[Math.max(BASE, 0)], id = f?.id; if (j && f) for (const q of j.items) work('exterior instances', PRIO.near, () => { // one by one: the revolving door turns
    const it = Array.isArray(q) ? { id: j.asset, p: [q[0], q[1]], z: q[2] || 0, rot: q[3] || 0, s: q[4] || 1, v: q[5] || 0 } : { ...q, id: q.id || j.asset }, turns = /door/.test(it.id); if (turns) doors.note(it.id); const s = { high: false, deep: false, handle: instancer.add({ asset: null, items: [it], level: id, inside: false }) }; f.sets.push(s); if (turns) s.door = doors.register(id, it, s.handle, 0); }); }

  // ================================================================ phones: one storey at a time
  const guests = new Set(); let guest = null /* { id, alive, begun, parts } */, hold = 0;
  /** the storey between ground floor and roof (or below the ground) that somebody visits: the one the camera stands in, else the one that is cut open, else the chosen one */
  const wanted = () => [ctx.nav?.place?.level, store.get('cutaway'), store.get('level')].find(l => floors[at[l]]?.mid) || null;
  function enter(id) {
    const f = floors[at[id]], g = guest = { id, alive: true, parts: [] }; ctx.emit?.('storey', { level: id, open: true }); return assets.track(`world:storey#${++visits}`, async () => {
      await f.ready; if (!g.alive) return; g.begun = true; const jobs = [fittings(f, g), ...[...guests].map(v => v.enter(id))];
      const s = await glb(`${GEO}bld_${f.shell}.glb`); if (s && !g.alive) { giveBack(s); used(s); return; }
      if (s) { // skirting, rails, seals
        const base = at[f.shell] ?? f.i, p = await planOf(defs[base].plan), set = await work(`details ${id}`, PRIO.rest, () => (!g.alive ? giveBack(s) || [] : assemble(nodesOf(s), `${defs[base].id}/inner`, base, 'shell', { lifts: liftsOf(p), lightmap: s.userData.lightmap, outline: p?.outline, pick: 'fine' })), id); used(s);
        for (const r of set) { const q = base === f.i ? r : copyOf(r, { level: id, office: officeShift(ctx.offices, defs[base].id, id) }); if (!g.alive) { discard(q.object); continue; } g.parts.push(q); put(f, q); } doors.cars(id, f.skin);
      }
      await Promise.all(jobs); if (g.alive) { g.done = true; stamp++; }
    }, false).catch(e => ctx.report?.(`storey ${id}`, e));
  }
  function leave() {
    const g = guest; if (!g) return; const f = floors[at[g.id]]; ctx.emit?.('storey', { level: g.id, open: false }); guest = null; g.alive = false; for (const v of guests) v.leave(g.id);
    for (const s of f.sets) if (s.guest) { if (s.door) doors.forget(s.door); s.handle.remove(); } f.sets = f.sets.filter(s => !s.guest);
    const mine = new Set(g.parts.flatMap(r => [...r.meshes, ...r.glass])), cut = new Set([...mine].map(m => m.geometry)); f.cuts = f.cuts.filter(c => !cut.has(c)); f.fine = f.fine.filter(q => !mine.has(q.mesh)); f.skin = f.skin.filter(q => !mine.has(q.m)); for (const r of g.parts) discard(r.object);
    doors.prune(g.id); idle = 4; stamp++; pipeline?.collect?.(); pipeline?.invalidateShadows?.(); tell(f, 'geometry');
  }
  let visits = 0, idle = 0; /** s until the models of the storey that was left go: by then the next one has taken what it needs too */ function visit(dt) { if (idle > 0 && (idle -= ctx.deterministic ? 4 : dt) <= 0) instancer.release?.(); const id = wanted(); if (!id || id === guest?.id) { hold = 0; return; } hold += dt; if (hold < .3 && !ctx.deterministic) return; hold = 0; leave(); enter(id); } // whoever leafs through the storeys does not load them all

  // ================================================================ floor logic
  const off = new Float64Array(ids.length), states = [], _m = new THREE.Matrix4(); let explode = store.get('explode') || 0, target = explode, pinned = null; const goal = () => at[store.get('cutaway')] ?? ids.length - 1; let limit = goal();
  function applyOffsets() { offsets(ids.length, explode, { from: Math.max(BASE, 0), out: off }); for (const f of floors) { if (f.offset === off[f.i] && frames) continue; f.offset = off[f.i]; f.group.position.y = f.def.ffl + f.offset; materials.setLevelY(f.id, f.group.position.y); tell(f, 'place'); stamp++; } group.updateMatrixWorld(true); instancer.invalidate?.(); }
  function applyState() {
    floorState(ids, { cutaway: store.get('cutaway'), explode, limit: Math.ceil(limit - 1e-6), roof: ROOF }, states); let ranges = false;
    floors.forEach((f, i) => {
      const s = { ...states[i] }, o = f.state; if (s.visible === o.visible && s.open === o.open) return; f.state = s; if (s.visible !== o.visible) { f.group.visible = s.visible; instancer.setLevelVisible(f.id, s.visible); }
      stamp++; if (s.open !== o.open) { for (const g of f.cuts) range(g, s.open); ranges = true; refresh(f); } for (const w of watchers) w(f); tell(f, 'state');
    });
    if (ranges) { applyNear(); pipeline?.invalidateShadows?.(null, true); }
  }
  /** full detail for the floors around the camera: what lies deep inside the others cannot be seen. Thin parts vanish with the distance, the roof terrace behind its parapet with the line of sight */
  function applyNear() {
    const c = ctx.camera, p = c.position, x = p.x, y = -p.z, zoom = zoomed = Math.tan(c.fov * Math.PI / 360) / (c.zoom || 1) / ZOOM; for (const f of floors) {
      if (!f.ring) continue; const z = p.y - f.group.position.y, side = inPoly(f.ring, x, y) ? 0 : toSegments(edgeOf(f), x, y); f.far = Math.hypot(side, Math.max(0, -z, z - f.def.h)); let news = false;
      if (f.mid) { const slack = f.near ? 4 : 0, near = f.id === pinned || (z > -9 - slack && z < 12 + slack && side < REACH.deep + slack); if (near !== f.near) { f.near = near; news = true; } }
      for (const w of f.ways) { const v = f.far < INDOORS / 3 && (x - w.x) * w.n[0] + (y - w.y) * w.n[1] > 0; if (v !== w.within) { w.within = v; for (const s of f.sets) if (s.way === w) hide(s, shows(f, s) && !s.door?.shown); } }
      if (f.i === ROOF) { const k = Math.floor(sightSlope(f.ring, x, y, z, PARAPET) * 20) / 20; if (k !== f.slope) { const more = k < f.slope; f.slope = k; refresh(f); let grown = false; for (const q of f.roof) { const n = riseCount(q.ends, k), r = q.mesh.geometry.drawRange; grown ||= n > r.count * 1.2; r.count = n; } for (const q of f.lends) if (q.w && q.wEnds) q.w.drawRange.count = riseCount(q.wEnds, k); if (more && grown) pipeline?.invalidateShadows?.(); } }
      for (const m of f.houses) m.visible = f.far < INDOORS || f.state.open;
      for (const q of f.fine) { const v = showsFine(f, q, q.mesh.visible ? .9 : 1); if (q.mesh.visible !== v) q.mesh.visible = v; } const close = showsFine(f, { kind: 'facade' }, f.close ? .9 : 1); if (close !== f.close) { f.close = close; news = true; } if (news) { refresh(f); for (const w of watchers) w(f); } // comes back a little later than it went
      for (const q of f.lends) { const far = f.far * zoom > AWAY * (q.far ? .92 : 1); if (far !== q.far) { q.far = far; stamp++; } }
    }
  }
  /** once per frame with the final camera (scene.updateMatrixWorld right before the pipeline culls): which bays of the façade it can see, and which floors nobody sees from inside another one. From the wing one looks at the other façade: then the floors behind it count */
  const [X0, Y0, X1, Y1] = house.extent.box, eye = { e: new Float64Array(20), stamp: -1, P: new Float64Array(16), see: null, on: null, run: [0, 0], deep: 0, doors: 0 };
  function look() {
    const c = ctx.camera; c.updateMatrixWorld(); const E = c.matrixWorld.elements, Q = c.projectionMatrix.elements; let same = eye.stamp === stamp && eye.doors === doors.live.size; for (let i = 0; i < 20; i++) { const v = i < 16 ? E[i] : Q[[0, 5, 8, 9][i - 16]]; if (eye.e[i] !== v) { eye.e[i] = v; same = false; } } if (same) return; eye.stamp = stamp; eye.doors = doors.live.size; eye.low = direct && region(E[12], E[13], E[14]) >= 0; eye.beside = eye.low && Math.hypot(Math.max(X0 - E[12], 0, E[12] - X1), Math.max(E[14] + Y0, 0, -Y1 - E[14])) > 2;
    const x = E[12], z = E[13], y = -E[14], in_ = f => f.state.visible && !f.state.open && f.ring && z > f.group.position.y - .1 && z < f.group.position.y + f.def.h - .1 && inPoly(f.ring, x, y) && toSegments(edgeOf(f), x, y) > .3, here = floors.find(in_) || null, wellAt = (p, r) => here?.wells?.find(w => p[0] > w[0] - r && p[0] < w[1] + r && p[1] > w[2] - r && p[1] < w[3] + r), inside = wellAt([x, y], .15) /* the stairwell that the eye is in: there one looks up and down past all storeys, and their outer wall beside it is in view */; let well = inside, across = !bays;
    if (!inside && here?.wells?.length) for (const d of doors.live) if (d.level === here.id && Math.hypot(d.item.p[0] - x, d.item.p[1] - y) < 3.2 && (well = wellAt(d.item.p, .4))) break; // in front of its open door: the flights next to this storey
    const most = inside ? floors.length : 1, deep = !well ? 0 : ctx.deterministic ? most : Math.min(most, eye.deep + 1); if (deep !== eye.deep) { eye.deep = deep; if (well) stamp++; } // light models have no stairs: whoever stands in a stairwell gets the real storeys above and below, one more each way per picture, for each is uploaded when it is first drawn
    if (rooms) for (const f of floors) { if (!f.mid) continue; const v = rooms.stands(f.shell) && f.state.visible && !f.state.open && f !== here && !(well && Math.abs(f.i - here.i) <= deep) && !(guest?.id === f.id && guest.done && f.far < (f.painted ? 10 : 14) /* m: the storey that was visited last keeps its rooms, but from afar they would only cost */); if (v !== !!f.painted) { f.painted = v; rooms.show(f.id, v); instancer.setRooms(f.id, !v); f.count = -1; } }
    if (bays) {
      const V = _m.copy(c.matrixWorld).invert().premultiply(c.projectionMatrix).elements, P = eye.P; for (let k = 0; k < 4; k++) { const s = k & 1 ? -1 : 1, j = k >> 1, a = V[3] + s * V[j], b = V[7] + s * V[4 + j], d = V[11] + s * V[8 + j], l = 1 / Math.hypot(a, b, d); P[k * 4] = a * l; P[k * 4 + 1] = b * l; P[k * 4 + 2] = d * l; P[k * 4 + 3] = (V[15] + s * V[12 + j]) * l; }
      const S = eye.see = baysFrom(bays, outline, x, y, here ? 0 : THROUGH[ctx.quality?.name] ?? 16, eye.see || undefined), on = eye.on ??= new Uint8Array(bays.n);
      for (const f of floors) {
        if (!f.runs.length) continue; f.whole = f.state.open; f.shown = f.state.visible; if (f.whole || !f.state.visible) { for (const q of f.runs) q.m.userData.unseen = false; continue; } const y0 = f.group.position.y, mid = y0 + 1.9, high = f.def.clear + .05;
        for (let b = 0; b < bays.n; b++) {
          let v = f === here || S.see[b] === 1 || !!well && Math.hypot(Math.max(well[0] - bays.x[b], 0, bays.x[b] - well[1]), Math.max(well[2] - bays.y[b], 0, bays.y[b] - well[3])) < bays.r[b] + .7; if (!v && S.see[b] === 2) { const k = S.k[b], a = z + (y0 - z) * k, d = z + (y0 + high - z) * k; v = d > y0 && a < y0 + high + .1; } // the line of sight has to enter below the ceiling of the same floor
          if (v) { const r = bays.r[b] + 2.6, X = bays.x[b], Z = -bays.y[b]; for (let k = 0; k < 16; k += 4) if (P[k] * X + P[k + 1] * mid + P[k + 2] * Z + P[k + 3] < -r) { v = false; break; } } on[b] = +v;
        }
        let [first, n] = runOf(on, eye.run); f.shown = n > 0; if (n && f !== here) across = true; if (n && n < bays.n) { first = (first + bays.n - 1) % bays.n; n = Math.min(bays.n, n + 2); } // one more at both ends: narrow end faces of the walls
        for (const q of f.runs) { const a = q.ends[first], e = q.ends[first + n]; q.v.setDrawRange(a, e - a); if (q.w) q.w.setDrawRange(q.wEnds[first], q.wEnds[first + n] - q.wEnds[first]); if (q.l) q.l.setDrawRange(q.lEnds[first], q.lEnds[first + n] - q.lEnds[first]); q.m.userData.unseen = e === a; }
      }
    }
    const reach = inside ? floors.length : 1;
    for (const f of floors) { const h = !!here && Math.abs(f.i - here.i) > reach && !(f.runs.length ? f.shown : across); if (h === f.hidden && f.count === f.group.children.length) continue; f.hidden = h; f.count = f.group.children.length; const own = new Set(f.runs.map(q => q.m)); f.group.traverse(o => { if (!o.isMesh || own.has(o)) return; const u = o.userData; u.unseen = u.picture ? h || !f.painted : h && !u.outer || !!f.painted && ROOMS.test(o.name); }); }
    rooms?.look(c); if (rails) line();
  }
  group.updateMatrixWorld = Object.assign(force => { look(); THREE.Object3D.prototype.updateMatrixWorld.call(group, force); }, { first: look /* core/placed.js */ });
  function focus(id) { pinned = floors[at[id]] ? id : null; applyNear(); return pinned ? Promise.all(floors[at[id]].sets.map(s => s.handle.ready)) : Promise.resolve([]); }
  store.on('cutaway', () => { if (ctx.deterministic) limit = goal(); applyState(); }); store.on('explode', v => { target = v || 0; }); store.on('level', focus); store.on('quality', () => { REACH = reachOf(ctx.quality?.name); AWAY = awayOf(ctx.quality?.name); stamp++; applyNear(); });
  events.addEventListener('door', e => { const d = e.detail; if (d?.level) doors.set(d); });

  applyOffsets(); applyState(); pinned = store.get('level') || store.get('cutaway'); for (const f of floors) f.ready = new Promise(ok => { f.arrived = ok; }); /* its shell is standing */
  // ================================================================ loading: envelope, then shells and lamps of all floors, details last
  const envelope = Promise.all([exterior(), facades()]), outlines = Promise.all(floors.map(async f => { const j = await planOf(f.plan); f.poly = j?.outline || null; f.wells = (j?.stairs || []).filter(s => s.poly?.length > 2).map(s => { const X = s.poly.map(q => q[0]), Y = s.poly.map(q => q[1]); return [Math.min(...X), Math.max(...X), Math.min(...Y), Math.max(...Y)]; }); f.ring = f.poly || (await planOf(defs[house.at.typical]?.plan))?.outline || null; }));
  const pictures = direct && ctx.params?.get('rooms') !== '0' ? import('./rooms.js').then(m => m.create(ctx)).then(r => { rooms = r; }, e => ctx.report?.('rooms seen from outside', e)) : null;
  /** phones: the light models stand before the shells that they are shown instead of. They used to come with them, a second into the first movement, and the first draw of them stopped Safari for a fifth of one */
  const pictured = Promise.all([envelope, outlines, pictures]).then(() => rooms?.ready).then(() => { if (rooms) for (const f of floors) if (f.mid && rooms.stands(f.plan)) { f.shell = f.plan; rooms.add(f, f.plan, officeShift(ctx.offices, defs[floors.findIndex(q => q.plan === f.plan)].id, f.id)); stamp++; } }).catch(e => ctx.report?.('light models', e)) /* main.js waits for it: the page has to open without them as well */;
  const shellsReady = Promise.all([envelope, outlines, pictures]).then(() => { outside(); return Promise.all(floors.map(async f => { if (f.mid) await rooms?.ready; /* so its shell is not drawn first */ try { await shellOf(f); } finally { f.arrived(); } await fittings(f); })); });
  const complete = shellsReady.then(() => Promise.all(late)).then(() => { if (missing.size) ctx.report('building: files not there yet', [...missing].join(' ')); });
  assets.track('world:building', () => complete.catch(e => ctx.report('building', e)));
  const front = () => { const o = (ctx.offices || []).find(o => o.id === store.get('office')), id = o?.level || store.get('cutaway') || store.get('level'); queue.focus([o?.id, id, defs[at[id]]?.plan]); }; for (const k of ['office', 'level', 'cutaway']) store.on(k, front); front(); // the work for the place somebody looks at comes first
  if (lean) { const id = wanted(); if (id) enter(id); }
  await envelope;

  function update(dt) {
    if (lean) { visit(dt); rooms?.light(); }
    giveBack(); for (const c of arriving) if (frames > c.frame) { arriving.delete(c); c.made = true; for (const q of c.users) give(c, q); }
    if (explode !== target) { explode = ctx.deterministic || Math.abs(target - explode) < .0004 ? target : explode + (target - explode) * (1 - Math.exp(-dt * 9)); applyOffsets(); applyState(); }
    if (limit !== goal()) { limit = peel(limit, goal(), dt); applyState(); }
    for (const f of floors) { const k = +f.state.open; if (f.sky !== k) { f.sky = ctx.deterministic || Math.abs(k - f.sky) < .01 ? k : f.sky + (k - f.sky) * (1 - Math.exp(-dt * 8)); materials.setLevelOpen?.(f.id, f.sky); } } // daylight from above enters an open floor
    doors.update(dt); if (ctx.deterministic || frames % 12 === 0) { applyNear(); const p = ctx.camera.position, f = floors.find(q => p.y > q.group.position.y - .2 && p.y < q.group.position.y + q.def.h - .2); if (f?.poly && inPoly(f.poly, p.x, -p.z)) doors.warm(f.id, p.x, -p.z); if (!ctx.deterministic && BASE >= 0) doors.around(ids[BASE], p.x, -p.z, p.y); }
    frames++;
  }
  const box = new THREE.Box3(), level = id => floors[at[id]] || null;
  return {
    group, ready: envelope, /** phones: the closed storeys have their light models */ pictured, shellsReady, complete, queue, floors, doors, officesSeen, update, focus, levelGroup: id => level(id)?.group || null, levelOffset: id => level(id)?.offset || 0, floorState: id => level(id)?.state || null, isNear: id => !!level(id)?.near, isClose: id => !!level(id)?.close, outline: id => level(id)?.poly || null,
    /** meshes for the reflection scene (layer PROXY, CPU arrays complete); without id those of all floors */ proxies: id => (id ? level(id)?.proxies || [] : floors.flatMap(f => f.proxies)),
    /** the geometry that the view passes draw instead of mesh.geometry at the moment (coarse model, bays of the façade) */ drawn: m => (lenders.has(m) ? drawn(lenders.get(m)) : m.geometry),
    /** for tests */ rules,
    /** phones: { enter(id), leave(id) } for the one storey that is furnished */ host(v) { guests.add(v); if (guest?.begun) v.enter(guest.id); }, get guest() { return guest?.id || null; }, /** phones: is this storey furnished only while somebody visits it? The ground floor stays as it is */ passing: id => lean && !!level(id)?.mid, /** light models of the closed storeys, null = none */ get rooms() { return rooms; },
    /** fn(floor) whenever a floor is opened, hidden or comes near */ watch(fn) { watchers.add(fn); return () => watchers.delete(fn); },
    /** THREE.Vector3 (world) or [x, y, z] (building frame) -> { level, office (record or null) } | null */
    officeAt(p) { const [x, y, z] = p.isVector3 ? [p.x, -p.z, p.y] : p, f = floors.find(q => q.state.visible && z > q.group.position.y - .1 && z < q.group.position.y + q.def.h - .1); if (!f || (f.poly && !inPoly(f.poly, x, y))) return null; return { level: f.id, office: (ctx.offices || []).find(o => o.level === f.id && o.poly && inPoly(o.poly, x, y)) || null }; },
    get bounds() { return box.set(new THREE.Vector3(X0 - .25, Math.min(0, floors[0].def.ffl) - .9, -Y1 - .8), new THREE.Vector3(X1 + .2, floors.at(-1).group.position.y + 9, .3 - Y0)); }, get missing() { return [...missing]; },
    /** what one view pass draws, before the frustum */ get stats() { giveBack(); let calls = 0, tris = 0; for (const f of floors) f.group.traverseVisible(o => { if (!o.isMesh || o.layers.mask === 8 || o.userData.unseen) return; calls++; const q = lenders.get(o), g = q ? drawn(q) : o.geometry, r = g.drawRange; tris += Math.min(g.index?.count ?? 0, r.start + r.count) - r.start; }); return { calls, tris: Math.round(tris / 3), doors: doors.count, handles: floors.reduce((s, f) => s + f.sets.length, 0), shells: floors.map(f => f.shell || '-').join(' '), queue: queue.stats, missing: missing.size }; },
  };
}
