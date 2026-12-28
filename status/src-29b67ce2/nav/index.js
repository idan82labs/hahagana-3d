// Navigation: orbit, flights, office views, walking, tours, picking. All positions are in the building frame B (metres, z up; CONTRACT 1).
//
// ctx.nav – for the interface
//   flyTo({eye, look, fov?, dur?})   glide there around the building; fov = vertical degrees of this window. Resolves true on arrival, false if interrupted
//   goShot(name)                     data/shots.json camera, exact lens included      frameLevel(id)  the usual view of an open floor
//                                    an eye below the real ground is lifted to 1.5 m above it, also in the first view and with ?frames=; ?exact=1 keeps the camera of the file
//   enterOffice(id, view = 0) exitOffice() nextView(±1) otherSide()                   enterWalk(level?) exitWalk() walkTo(x, y) takeElevator(level)
//   tours [{id, name_he, name_en, about_he, about_en, steps: [{title_*, caption_*, dur}]}]  startTour(id, step = 0) stopTour() pauseTour() nextStep() prevStep() tour (state or null)
//   getPose() / setPose(pose)        {eye, look, fov, mode, level, office}: use this for links and for "back"; the camera object alone does not tell where
//                                    the picture is centred, because near the horizontal the lens is shifted and the camera itself stays level
//   compass (bearing of the picture centre, deg) fov (vertical deg) mode  moving  pick(clientX, clientY) → {level, office, point}|null  project([x,y,z]) → {x, y, depth, on}
//   shift {enabled, strength 0..1, amount, x, y}   setInsets({left,right,top,bottom})   autoRotate (bool)   pointerLock(on)   reducedMotion (bool|null = system)
// Events (ctx.events): hover, select {level, office, point}|nulls · open {office, level, handled} double click, set handled to take over
//   door {level, id, c: [x, y] centre in plan, office (fit-out it belongs to, else null), open, kind} · elevator {level, id, near, levels, handled} set handled to show your own floor list, then call takeElevator; with `ride` = target storey
//   when a ride starts · place {level, office, room}
//   tour {state: step|play|pause|stop|end, id, index, count, title_*, caption_*, dur} · flight {state: start|end|stop, mode, level, office, dur}
// Plans: `loadPlan(load, level, src)` in plan.js merges common.json, its differences and Lxx.json exactly like plantools.load_level() (test/plan.mjs).
// For the renderer: camera.userData.lensShift and rig.js. For the world: building.levelOffset(levelId) → metres (explode), 'door' events, far.height(x, y).
import { clamp, D2R, dirOf, EL, innerPoint, pip, R2D, smooth, Spr, spring, viewOf, wrap } from './math.js';
import { EYE, World } from './world.js';
import { direct, lean } from '../core/quality.js'; import { flow } from '../core/brake.js';
import { Flight, Planner } from './fly.js';
import { AUTO, createRig, fromShot } from './rig.js';
import { createInput } from './input.js';
import { createPicker } from './pick.js';
import { createOrbit } from './orbit.js';
import { createWalk } from './walk.js';
import { createOffice, opposite, spots, refine } from './office.js';
import { createOverlay } from './overlay.js';
import { createPlayer } from './player.js';
import { entrance, lobbyView, roomView, toursOf } from './tours.js';

const RAW = Object.freeze({ d: 0, a: 0, w: 1, roll: 0 }), GAP = 5; // an exact pinhole without lens shift; storey spacing of the exploded view when the building module does not tell
const CARRY = { x: 30, y: 30, z: 30, az: 1.2, el: 1.2 };
const near3 = (a, b, d) => Math.hypot(a.x - b.x, a.y - b.y, a.z - b.z) < d;

export async function create(ctx) {
  const { store, params, shots = {}, canvas, house } = ctx, roof = house.roof?.id, top = roof || house.levels[house.at.last]?.id /* the storey that the exploded view lifts highest */, det = !!ctx.deterministic, emit = (t, d) => ctx.emit?.(t, d), P = k => params?.get(k) ?? null, exact = P('exact') === '1';
  const world = new World({ levels: ctx.levels, offices: ctx.offices || [], house, load: p => ctx.assets.jsonOpt(p, null), layoutOf: id => store.get('layouts')?.[id], turn: direct && !det ? () => flow.turn() : null });
  const [tourFile] = await Promise.all([ctx.assets.jsonOpt('data/tours.json'), world.site()]), start = shots[house.start] || Object.values(shots).find(s => s?.eye) || null; // (before anything listens: from here on nothing waits until the first view)
  const rig = createRig(ctx), overlay = createOverlay(ctx), planner = new Planner(world), view = { x: 0, y: 0, z: 2, az: 1, el: 0, fov: 50, focus: null }, last = { ...view }, vel = { x: 0, y: 0, z: 0, az: 0, el: 0 };
  let ctl = null, mode = 'orbit', own = 0, seq = 0, want = null, trip = null, saved = null, recentre = 0, hold = 0, placed = '', hovered = '', nearZ = .3, spinning = P('rotate') === '1', calm = null, stickId = null, dead = false, riding = false; const lensS = Spr(1);
  const index = Object.fromEntries(world.defs.map((d, i) => [d.id, i])), exploded = () => store.get('explode') || 0, offset = id => ctx.building?.levelOffset?.(id) ?? exploded() * index[id] * GAP, cut = () => { const c = store.get('cutaway'); return c && world.byId[c] ? c : null; };
  const env = { exact, top: () => { const c = cut(); return c ? world.byId[c].ffl + world.ceil + .2 + offset(c) : world.top + offset(top); }, margin: () => (cut() ? 1.4 : 2.4), terrain: (x, y) => ctx.far?.height?.(x, y) ?? null, cast: r => picker.cast(r), emit, lift: (e, L) => onLift(e, L) };
  const picker = createPicker(world, { offset, cutaway: cut, explode: exploded }), orbit = createOrbit({ world, rig, env }), walk = createWalk({ world, rig, env }), office = createOffice({ rig });
  const inside = (v = view) => (exploded() > .02 || (cut() && v.z > env.top() - .15) ? null : world.inside(v.x, v.y, v.z)), still = () => calm ?? matchMedia('(prefers-reduced-motion: reduce)').matches, H = () => canvas.clientHeight || innerHeight;
  const setMode = (m, patch = {}) => { mode = m; own++; try { store.set({ mode: m, ...patch }); } finally { own--; } };
  orbit.focus = () => { const c = cut(), l = c || store.get('level'), o = store.get('office') && world.office(store.get('office')), d = world.byId[l]; if (o?.poly && c) { const q = [0, 1].map(k => o.poly.reduce((s, p) => s + p[k], 0) / o.poly.length); return [...q, d.ffl + offset(l) + 1]; } if (d) return [world.home[0], world.home[1], d.ffl + offset(l) + (c ? .5 : 1.8)]; return [world.home[0], world.home[1], world.midZ + offset(top) / 2]; };

  // --- lens ---------------------------------------------------------------------------------------------------------------------------------
  const setLens = l => { rig.lens = { a: l, b: l, s: 1 }; lensS.x = lensS.g = 1; lensS.v = 0; };
  /** the visitor moves on from a matched picture: its fixed lens fades into the automatic rule */
  const release = () => { if (rig.lens.b.w > 0) { rig.lens = { a: rig.lensNow, b: AUTO, s: 0 }; lensS.x = 0; lensS.g = 1; lensS.v = 0; } };

  // --- travelling ---------------------------------------------------------------------------------------------------------------------------
  /** o: {lens, dur, cut, arrive(), mid() in the dark of a cut, tick(p), tour} → Promise<arrived> */
  function travel(to, o = {}) { drop(); recentre = 0; if (ctl === walk) walk.leave(); if (det) { Object.assign(view, to); setLens(o.lens || AUTO); o.mid?.(); o.arrive?.(); return Promise.resolve(true); } return new Promise(done => { want = { to, o, done, id: ++seq, levels: null }; }); }
  function drop() { const w = want, t = trip; want = trip = null; seq++; overlay.ring(null); if (t) ctx.motion?.ride(false); if (t) emit('flight', { state: 'stop', mode }); w?.done(false); t?.done(false); }
  function depart() { // planned in the next frame, so that only the last of several requests costs anything
    const w = want, need = [inside(), world.inside(w.to.x, w.to.y, w.to.z)].filter(d => d && !world.lv[d.id]); if (need.length) { w.levels ||= Promise.all(need.map(d => world.level(d.id))); if (!w.failed) { w.levels.catch(() => { w.failed = true; }); return; } } want = null; const { to, o } = w;
    if (near3(view, to, .02) && Math.abs(wrap(to.az - view.az)) < 2e-3 && Math.abs(to.el - view.el) < 2e-3 && Math.abs(to.fov - view.fov) < .1) { Object.assign(view, to); setLens(o.lens || AUTO); o.mid?.(); o.arrive?.(); w.done(true); return; }
    const from = { ...view, focus: ctl === orbit && !player.on ? orbit.target : null }, plan = o.cut || still() || exploded() > .02 && inside(to) || walled() ? null : planner.plan(from, { ...to }, { open: cut(), dur: o.dur || 0, top: cut() || exploded() ? env.top() : null });
    if (!plan) { jump(w); return; } const c = {}; for (const [k, m] of Object.entries(CARRY)) c[k] = !plan.inA && !plan.indoor ? clamp(vel[k], -m, m) : 0; // leaving while still moving: the old motion dies away instead of stopping dead
    rig.lens = { a: rig.lensNow, b: o.lens || AUTO, s: 0 }; lensS.x = lensS.g = 0; const flight = new Flight(plan); trip = { flight, to, o, done: w.done, carry: tame(c, flight), t: 0 }; ctx.motion?.ride(true); emit('flight', { state: 'start', mode, level: store.get('level'), office: store.get('office'), dur: plan.dur });
  }
  /** the camera hangs in a storey that closed around it (it was above an open floor, or between exploded ones): no way out but a crossfade */
  function walled() { const d = inside(), L = d && world.lv[d.id], z = d ? view.z - d.ffl : 0, e = .05, at = ['wall', 'solid']; return !!L && d.role !== 'roof' && (z < 1 || z > world.ceil || L.blocked(view.x - e, view.y, view.x + e, view.y, at, true) || L.blocked(view.x, view.y - e, view.x, view.y + e, at, true)); }
  /** the rest of the old motion at time t of a new flight, of which the part `left` is still to come */
  const push = (c, t, left, v) => { const k = t * Math.exp(-t / .38) * left; for (const q in c) v[q] += c[q] * k; v.el = clamp(v.el, -EL, EL); return v; };
  /** … as far as there is room for it: never under the street nor into the building */
  function tame(c, f) {
    const room = v => Math.min(world.sdHull(v.x, v.y, v.z, env.top()), v.z - world.ground(v.x, v.y)), q = {}; if (!Object.values(c).some(Boolean)) return c;
    for (let n = 0; n < 7; n++) { let free = true; for (let t = .08; t < Math.min(3, f.dur) && free; t += .08) { const m = room(f.ahead(t, q)); free = room(push(c, t, 1 - t / f.dur, { ...q })) > Math.min(m, 1.6) - .05; } if (free) return c; for (const k in c) c[k] *= .6; } for (const k in c) c[k] = 0; return c;
  }
  /** behind a short dark veil: when there is no sensible way, or the visitor prefers less motion */
  async function jump(w) { const { to, o } = w, my = ++seq; riding = true; await overlay.veil(true, 240); if (my !== seq || dead) { riding = false; overlay.veil(false, 200); w.done(false); return; } Object.assign(view, to); setLens(o.lens || AUTO); for (const k in vel) vel[k] = 0; ctx.pipeline?.history?.reset?.(); o.mid?.(); o.arrive?.(); riding = false; await settled(1500); overlay.veil(false, 420); w.done(true); }
  const settled = async max => { const t = performance.now(); await new Promise(r => setTimeout(r, 90)); while (ctx.assets?.pending > 0 && performance.now() - t < max) await new Promise(r => setTimeout(r, 60)); };
  function fly(dt) {
    const t = trip, f = t.flight, end = f.step(dt, view); t.t += dt; const p = f.t / f.dur; push(t.carry, t.t, 1 - p, view); view.focus = null; lensS.x = lensS.g = smooth(.08, .94, p); t.o.tick?.(p); passDoors(); if (p > .8) ctx.motion?.ride(false); // from here on it only slows down
    if (end) { trip = null; ctx.motion?.ride(false); Object.assign(view, t.to); setLens(t.o.lens || AUTO); t.o.arrive?.(); emit('flight', { state: 'end', mode, level: store.get('level'), office: store.get('office') }); t.done(true); }
  }
  /** doors on the way of a flight or a tour, seen from outside too */
  function passDoors() { const d = inside(), L = d ? world.lv[d.id] : view.z < 5 && world.sd2(view.x, view.y) < 6 ? world.street : null; if (!L) { walk.doorsOff(); return; } const q = {}, way = [0, .2, .4, .6, .85, 1.1, 1.4, 1.7].map(t => { if (trip) trip.flight.ahead(t, q); else player.ahead(t, q); return [q.x, q.y]; }); walk.doors(L, view.x, view.y, 0, 0, 0, way); }
  /** lift doors: L = storey, e = its elevator */
  const liftDoor = (L, e, open) => { if (!e) return; const d = L.doors.find(q => q.kind === 'elevator' && Math.hypot(q.c[0] - e.c[0], q.c[1] - e.c[1]) < .6); const c = (d || e).c; emit('door', { level: L.id, id: d?.id || e.id, c: [c[0], c[1]], office: null, elevator: e.id, open, kind: 'elevator' }); };
  /** a drag, the wheel or a movement key takes over; inside the building and on the way into a room the flight only hurries, it never stops in a wall or window */
  function interrupt() { if (player.on) { if (trip && inside()) { trip.flight.rate = 2.6; return false; } drop(); player.stop(); return true; } const entering = mode === 'office' || mode === 'walk'; /* on the way into a room: whoever has just asked for it wants to get there */ if (want) { if (entering) return false; drop(); handover(); return true; } if (!trip) return true; if (inside() || entering || Math.abs(world.sdHull(view.x, view.y, view.z, env.top())) < 1) { trip.flight.rate = 2.6; return false; } drop(); handover(); return true; }
  /** continue from wherever the camera is now, in the mode that fits the place; a tour that is stopped on the plaza leaves a pedestrian there */
  function handover(patch = {}, tour = false) {
    const d = inside(), street = tour && !d && view.z - world.ground(view.x, view.y) < 2.4 && world.sd2(view.x, view.y) < 24 && world.street, L = d ? world.lv[d.id] : null; drop(); if (street) { ctl = walk; walk.adopt(view, street); setMode('walk', { level: street.id, office: null, ...patch }); return; } if (!L) { walk.doorsOff(); ctl = orbit; orbit.adopt(view); setMode('orbit', { ...(mode === 'orbit' ? {} : { office: null, level: null }), ...patch }); return; }
    const o = L.officeAt(view.x, view.y); if (o && Math.abs(view.z - d.ffl - 1.62) < .35) { ctl = office; const l = spots(world, o.id); office.adopt(view, null, l, -1); setMode('office', { level: d.id, office: o.id, ...patch }); } else { ctl = walk; walk.adopt(view, L); setMode('walk', { level: d.id, office: null, ...patch }); }
  }
  /** a named camera, in still pictures the same as in the application: never inside a real slope (world.footing). ?exact=1 keeps the camera of the file, for overlays on the architect's pictures */
  const preset = s => { const q = fromShot(exact ? s : world.footing(s)); return { view: q.view, lens: q.lens || (exact ? RAW : AUTO) }; };
  /** a view inside was made for one fit-out: where the chosen one has a wall, the place beside it that sees farthest */
  function beside(v) {
    const d = world.inside(v.x, v.y, v.z), L = d && !exact && world.lv[d.id], e = .1, wall = ['wall', 'solid']; if (!L || !(L.blocked(v.x - e, v.y, v.x + e, v.y, wall, true) || L.blocked(v.x, v.y - e, v.x, v.y + e, wall, true))) return v;
    const p = refine(L, L.nearestFree(v.x, v.y, 2.5) || L.nearestFree(v.x, v.y, 2.5, true) || [v.x, v.y], v.az); return { ...v, x: p[0], y: p[1] };
  }
  /** go to a view, the mode follows from the place */
  function go(to, lens, o = {}) {
    const d = exploded() > .02 || (cut() && to.z > env.top() - .15) ? null : world.inside(to.x, to.y, to.z); if (d) { if (mode === 'orbit' && ctl === orbit) remember(); } else if (!to.focus) { const n = dirOf(to), h = picker.cast({ o: [to.x, to.y, to.z], d: n }), t = h && h.t < 600 ? h.t + (h.kind === 'facade' ? 8 : 0) : Math.max(30, Math.hypot(to.x - world.home[0], to.y - world.home[1])); to.focus = [to.x + n[0] * t, to.y + n[1] * t, to.z + n[2] * t]; } // what the picture shows
    const off = d && world.officesOn(d.id).find(q => q.poly && inPoly(q.poly, to)); if (player.on) player.stop(); setMode(!d ? 'orbit' : off ? 'office' : 'walk', d ? { level: d.id, office: off?.id || null } : {});
    return travel(to, { ...o, lens, arrive: () => { const L = d && world.lv[d.id]; if (!L) { walk.doorsOff(); ctl = orbit; orbit.adopt(view, to.focus); } else if (off) { ctl = office; const l = spots(world, off.id); office.adopt(view, null, l, l.findIndex(q => near3(q, view, .5))); } else { ctl = walk; walk.adopt(view, L); } } });
  }
  const inPoly = (Q, p) => { let r = false; for (let i = 0, j = Q.length - 1; i < Q.length; j = i++) if ((Q[i][1] > p.y) !== (Q[j][1] > p.y) && p.x < (Q[j][0] - Q[i][0]) * (p.y - Q[i][1]) / (Q[j][1] - Q[i][1]) + Q[i][0]) r = !r; return r; };
  /** load a storey for a visit: the way back is noted and the camera stays put meanwhile */
  async function prepare(id) { if (mode === 'orbit' && !player.on) remember(); const my = ++seq; hold++; try { const L = await world.level(id); return my === seq || det ? L : null; } finally { hold--; recentre = 0; } }
  const remember = () => { if (!inside()) saved = { view: { ...view, focus: orbit.target }, lens: rig.lensNow, cut: cut() }; };
  /** distance from `c` at which all points are in the free part of the picture, whatever the lens does there */
  function fit(c, az, el, fov, pts, pad = 1.06) { const n = dirOf({ az, el }), far = D => { const v = { x: c[0] - n[0] * D, y: c[1] - n[1] * D, z: c[2] - n[2] * D, az, el, fov }, q = rig.preview(v, v.z - world.ground(v.x, v.y)); let m = 0; for (const p of pts) m = Math.max(m, q(p)); return m * pad; }; let a = 20, b = 460; if (far(a) <= 1) return a; for (let k = 0; k < 22; k++) { const m = (a + b) / 2; if (far(m) > 1) a = m; else b = m; } return b; }
  /** the standard view of a storey whose upper floors are hidden */
  function floorView(id) { const d = world.byId[id], c = [world.home[0], world.home[1], d.ffl + offset(id) + .5], az = 74 * D2R, el = -46 * D2R, fov = 36, D = fit(c, az, el, fov, world.hull.flatMap(p => [[...p, c[2] - .5], [...p, c[2] - .5 + world.ceil]])), f = dirOf({ az, el }); return { x: c[0] - f[0] * D, y: c[1] - f[1] * D, z: c[2] - f[2] * D, az, el, fov, focus: c }; }
  /** gently turn to what is open now: one floor, the exploded building, or all of it */
  function gather() {
    release(); const c = orbit.focus(), S = orbit.s; if (exploded() > .02) { const el = Math.min(S.el.g, -13 * D2R), D = fit(c, S.az.g, el, S.fov.g, world.hull.flatMap(p => [[...p, 0], [...p, world.top + offset(top)]])); orbit.recentre(c, { tilt: el, fit: [D, Math.max(D, 300)] }); }
    else if (cut()) orbit.recentre(c, { tilt: -34 * D2R, fit: [38, 120] }); else orbit.recentre(c);
  }
  /** the whole model in the picture, from the same side */
  function whole() { const c = orbit.focus(), S = orbit.s; release(); if (exploded() > .02) { gather(); return; } const id = cut(), D = fit(c, S.az.g, S.el.g, S.fov.g, id ? world.hull.flatMap(p => [[...p, world.byId[id].ffl], [...p, world.byId[id].ffl + world.ceil]]) : world.hull.flatMap(p => [[...p, 0], [...p, world.top]])); orbit.recentre(c, { fit: [D, D * 1.35] }); }

  // --- offices ------------------------------------------------------------------------------------------------------------------------------
  async function toSpot(q, list, i, o = {}) {
    if (!q) return false; if (player.on) player.stop(); const above = cut() === q.level; if (cut() && !above) store.set({ cutaway: null }); setMode('office', { level: q.level, office: q.office });
    return travel({ x: q.x, y: q.y, z: q.z, az: q.az, el: q.el, fov: q.fov, focus: null }, { ...o, tick: above ? () => { if (view.z < world.byId[q.level].ffl + world.ceil - .2) store.set({ cutaway: null }); } : null, arrive: () => { if (above) store.set({ cutaway: null }); ctl = office; office.adopt(view, q, list, i); } }); // the ceiling closes as soon as the camera is below it
  }
  async function enterOffice(id, i = 0) { const o = world.office(id); if (!o || !await prepare(o.level)) return false; const l = spots(world, id), k = l.length ? ((i % l.length) + l.length) % l.length : -1; return k < 0 ? toSpot(centreSpot(o), [], -1) : toSpot(l[k], l, k); }
  const centreSpot = o => { const v = roomView(world, o.id), L = world.lv[o.level], c = v || (o.poly && { x: o.poly.reduce((s, p) => s + p[0], 0) / o.poly.length, y: o.poly.reduce((s, p) => s + p[1], 0) / o.poly.length, az: 0 }), p = c && L?.nearestFree(c.x, c.y, 8); return p && { x: p[0], y: p[1], z: L.ffl + 1.6, az: c.az, el: -.04, fov: 66, office: o.id, level: o.level }; };
  function nextView(d = 1) { if (mode !== 'office') return false; const l = office.list; if (!l.length) return false; let i = office.index; if (i < 0) i = d > 0 ? -1 : 0; i = (i + d + l.length) % l.length; if (l.length === 1 && near3(l[0], view, .4)) { office.face(l[0].az, l[0].el); return true; } return toSpot(l[i], l, i); }
  async function otherSide() { const d = inside(); if (!d || !world.lv[d.id]) return false; const q = opposite(world, d.id, { ...view, office: store.get('office') }); if (!q) return false; if (!q.office) return go({ ...q, focus: null }, AUTO); const l = spots(world, q.office); return toSpot(q, l, l.findIndex(s => s.id === q.id)); }
  /** back outside, to the view the visitor came from */
  function leave() { const d = inside() || world.byId[store.get('level')], b = saved; saved = null; if (b) { setMode('orbit', b.cut && d ? { cutaway: b.cut, level: b.cut, office: null } : {}); return travel({ ...b.view }, { lens: b.lens, arrive: () => { walk.doorsOff(); ctl = orbit; orbit.adopt(view, b.view.focus); } }); } if (cut()) return go(floorView(cut()), AUTO); if (start) { const q = preset(start); return go(q.view, q.lens); } return go(aside((d?.ffl || 0) + 4), AUTO); }
  /** the building from outside, across a corner of its front, for buildings without named views */
  function aside(z) { const [x0, y0] = house.extent.box, r = house.extent.r * 1.3, a = Math.atan2(y0 - world.home[1], x0 - world.home[0]), e = [world.home[0] + Math.cos(a) * (r + 25), world.home[1] + Math.sin(a) * (r + 25)], v = viewOf([...e, Math.max(z, world.ground(...e) + 2)], world.home, 50); v.focus = world.home; return v; }
  async function onLevel(v) { // the floor changes while standing in an office: same window, other storey
    const no = (store.get('office') || '').split('-').pop(), id = `${v}-${no}`, k = office.index; await world.level(v); if (world.office(id)) return enterOffice(id, Math.max(0, k)); let best = null, bd = Infinity; for (const o of world.officesOn(v)) spots(world, o.id).forEach((q, i) => { const c = Math.hypot(q.x - view.x, q.y - view.y) + Math.abs(wrap(q.az - view.az)) * 8; if (c < bd) { bd = c; best = [o.id, i]; } }); return best ? enterOffice(...best) : enterWalk(v);
  }

  // --- walking ------------------------------------------------------------------------------------------------------------------------------
  /** the direction with the longest view, preferably near a0 */
  function vista(L, p, a0 = 0, pull = 2) { let b = a0, m = -1; for (let i = 0; i < 24; i++) { const a = a0 + i / 24 * 2 * Math.PI, s = d => L.ray(...p, Math.cos(a + d), Math.sin(a + d), 30, ['wall', 'solid', 'glass'], true), v = s(0) + .5 * s(.3) + .5 * s(-.3) + Math.cos(a - a0) * pull; if (v > m) { m = v; b = a; } } return b; }
  /** where a walk starts on a storey */
  function door(L) {
    const at = (p, az) => { const q = L.nearestFree(...p, 10) || p; return { x: q[0], y: q[1], z: L.ffl + L.floorZ(...q, 0) + EYE, az, el: 0, fov: 66, focus: null }; }, open = (p, a0 = 0) => vista(L, p, a0);
    const hall = L.def.role === 'ground' && lobby(); if (hall) return at(...hall); if (L.def.role === 'roof') { const t = L.rooms.find(q => q.kind === 'terrace'), m = t && !pip(t.poly, ...world.home) ? innerPoint(t.poly) : world.home, p = L.nearestFree(...(t ? m : L.elevators[0]?.stand || m), 14) || m; return at(p, open(p, .4)); }
    const e = L.elevators[0]; if (e) return at(e.stand, open(L.nearestFree(...e.stand, 6) || e.stand, Math.atan2(e.n[1], e.n[0]))); const c = L.nearestFree(...world.floorCentre(L.id), 14) || world.floorCentre(L.id); return at(c, open(c));
  }
  /** in the lobby, a few steps behind the entrance, with the best view of it */
  const lobby = () => { const a = entrance(world); if (!a) return null; const { p, look } = lobbyView(world, a); return [p, Math.atan2(look[1] - p[1], look[0] - p[0])]; };
  async function enterWalk(level = null) {
    const d = inside(); if (!level && d) { await world.level(d.id); if (player.on) player.stop(); drop(); ctl = walk; walk.adopt(view, world.lv[d.id]); setMode('walk', { level: d.id }); return true; }
    const id = level && world.byId[level] ? level : house.ground?.id || world.defs[0].id, L = await prepare(id); if (!L) return false; if (cut()) store.set({ cutaway: null }); if (player.on) player.stop(); setMode('walk', { level: id, office: null }); return travel(door(L), { arrive: () => { ctl = walk; walk.adopt(view, L); } });
  }
  function onLift(e, L) { const levels = e ? world.defs.filter(d => !world.lv[d.id] || world.lv[d.id].fallback || world.lv[d.id].elevators.length) : [], d = { level: L?.id, id: e?.id || null, near: !!e, levels, handled: false }; emit('elevator', d); overlay.lift(e && !d.handled ? levels : null, L?.id, takeElevator); if (e) for (const q of levels) if (Math.abs(index[q.id] - index[L.id]) < 3) world.level(q.id); }
  async function takeElevator(id) {
    const W = walk.walker, A = W?.L, from = walk.lift || A?.elevators.find(e => Math.hypot(e.stand[0] - W.x, e.stand[1] - W.y) < 2.5 && !A.blocked(W.x, W.y, ...e.stand)) || null; if (ctl !== walk || riding || !A || !world.byId[id] || id === A.id) return false; riding = true; walk.stop(); const my = ++seq, near = (L, c) => [...L.elevators].sort((a, b) => Math.hypot(a.c[0] - c[0], a.c[1] - c[1]) - Math.hypot(b.c[0] - c[0], b.c[1] - c[1]))[0];
    overlay.lift(null); emit('elevator', { level: A.id, id: from?.id || null, near: true, ride: id, levels: [], handled: true }); if (from) { liftDoor(A, from, true); walk.face(Math.atan2(-from.n[1], -from.n[0])); } const [L] = await Promise.all([world.level(id), new Promise(r => setTimeout(r, still() || !from ? 0 : 750))]); await overlay.veil(true, 360); if (my !== seq || dead || !L) { riding = false; overlay.veil(false); return false; }
    const e = L.elevators.length ? near(L, from ? from.c : [W.x, W.y]) : null, q = e ? { x: e.stand[0], y: e.stand[1], z: L.ffl + EYE, az: vista(L, e.stand, Math.atan2(e.n[1], e.n[0]), 3), el: 0, fov: view.fov } : door(L); if (from) liftDoor(A, from, false); Object.assign(view, q); walk.adopt(view, L); setMode('walk', { level: id, office: null }); liftDoor(L, e, true); ctx.pipeline?.history?.reset?.(); await settled(1500); riding = false; overlay.veil(false, 520); setTimeout(() => liftDoor(L, e, false), 2200); return true;
  }

  // --- input --------------------------------------------------------------------------------------------------------------------------------
  const pickAt = (x, y) => { const r = rig.ray(x, y), d = inside(), foot = ctl === walk && !trip && walk.level; if (!d && !foot) return picker.outside(r); const L = d ? world.lv[d.id] : foot; return L ? picker.inside(r, L, L.ffl + (ctl === walk && walk.walker ? walk.walker.z : 0)) : null; };
  const zoomAt = (f, x, y, ease) => { const h = f < 1 ? picker.cast(rig.ray(x, y)) : null; orbit.zoom(f, h && world.sdHull(h.p[0], h.p[1], h.p[2]) < 45 ? h.p : null, ease); }, idle = () => !want && !trip && !player.on && !riding;
  const input = createInput(canvas, {
    role: p => (mode === 'walk' && p.type === 'touch' && stickId === null && p.x < innerWidth * .45 && p.y > innerHeight * .38 ? (stickId = p.id, overlay.stick(p.x, p.y), 'stick') : null),
    stick(dx, dy, p) { if (!p) { stickId = null; overlay.stick(null); walk.setStick(0, 0); return; } const l = Math.hypot(dx, dy), m = 50, k = l > m ? m / l : 1; overlay.stick(p.x0, p.y0, dx * k, dy * k); const v = l < 6 ? 0 : 1; walk.setStick(dx * k / m * v, dy * k / m * v); },
    down() { if (idle()) { if (ctl === orbit) orbit.grab(true); else walk.hold(true); overlay.ring(null); } },
    move(kind, dx, dy, p) { if (riding) return; if (!idle()) { if (p.far < 10 || !interrupt()) return; if (ctl === orbit) orbit.grab(true); } release(); if (ctl === orbit) kind === 'pan' ? orbit.pan(dx, dy, H()) : orbit.rotate(dx, dy, H()); else ctl?.look(dx, dy, H()); },
    up(kind, vx, vy) { walk.hold(false); if (!idle()) return; if (ctl === orbit) orbit.grab(false, vx, vy, H(), kind === 'pan'); else if (vx || vy) ctl?.fling(vx, vy, H()); },
    pinch(g) { if (riding || (!idle() && !interrupt())) return; release(); if (ctl === orbit) { orbit.pan(g.dx, g.dy, H()); orbit.twist(g.twist); zoomAt(1 / g.scale, g.x, g.y, .1); } else { ctl?.zoom(1 / g.scale); ctl?.look(g.dx, g.dy, H()); } },
    wheel(g) { if (riding || (!idle() && !interrupt())) return; release(); const f = Math.exp(g.dy * (g.pinch ? .011 : .0013)); if (ctl === orbit) { if (g.dy) zoomAt(f, g.x, g.y, .32); if (Math.abs(g.dx) > Math.abs(g.dy) * .6) orbit.rotate(-g.dx * .7, 0, H(), .22); } else ctl?.zoom(f ** .7); },
    click(x, y) {
      if (!idle()) return; if (ctl === orbit) { emit('select', pickAt(x, y) || { level: null, office: null, point: null }); return; } const q = pickAt(x, y), L = world.lv[q?.level]; if (!q || !L) return; if (q.kind === 'far' || q.dist > 40) return;
      if (ctl === walk) { const n = rig.ray(x, y).d, b = q.kind === 'floor' ? 0 : .55, l = Math.hypot(n[0], n[1]) || 1; walk.walkTo(q.point[0] - n[0] / l * b, q.point[1] - n[1] / l * b); } else if (q.kind === 'floor' && q.dist < 26) stepTo(L, q.point);
    },
    dbl(x, y) { if (!idle() || ctl !== orbit) return; const p = pickAt(x, y); if (p?.office) { const d = { ...p, handled: false }; emit('open', d); if (!d.handled) enterOffice(p.office); } else { release(); zoomAt(.5, x, y, .5); } },
    look(mx, my) { if (idle() && ctl !== orbit) { release(); ctl.head(mx, my); } },
    key(code) { if (code === 'Home') { if (idle() && ctl === orbit) whole(); return true; } if (mode === 'office' && idle()) { if (code === 'KeyO') { otherSide(); return true; } } if (code === 'KeyL' && ctl !== orbit) { lock(document.pointerLockElement !== canvas); return true; } return false; },
    keydown(code) { if (/^(Shift|Home)/.test(code)) return; if (!idle()) { if (!riding) interrupt(); return; } if (ctl === office && /^Key[WASD]$/.test(code)) enterWalk(); },
  });
  const lock = on => { try { if (on) canvas.requestPointerLock?.()?.catch?.(() => {}); else document.exitPointerLock?.(); } catch { /* not available: dragging still works */ } };
  /** office mode: glide to a clicked place on the floor */
  function stepTo(L, p) { const q = L.nearestFree(p[0], p[1], 1.2); if (!q || Math.hypot(q[0] - view.x, q[1] - view.y) < .25) return; const o = L.officeAt(...q); if (o && o.id !== store.get('office')) setMode('office', { office: o.id }); travel({ ...view, x: q[0], y: q[1], z: L.ffl + 1.6 }, { arrive: () => { if (o) office.adopt(view, null, spots(world, o.id), -1); else handover(); } }); }

  const player = createPlayer({ ctx, world, tours: toursOf(world, tourFile, shots), host: { view, travel, inside, handover, doors: passDoors, lift(open) { const L = world.lv[inside()?.id], e = L && open && L.elevators.map(e => ({ e, s: rig.project([...e.c, L.ffl + 1.1]) })).filter(q => q.s.on && q.s.depth > 1).sort((a, b) => a.s.depth - b.s.depth)[0]?.e; if (!e) return null; liftDoor(L, e, true); return () => liftDoor(L, e, false); }, begin() { if (mode === 'orbit') remember(); drop(); setMode('tour'); } } });

  // --- frame --------------------------------------------------------------------------------------------------------------------------------
  function apply(dt) {
    const d = inside(), L = d ? world.lv[d.id] : ctl === walk && !trip ? walk.level : null, g = d ? d.ffl : world.ground(view.x, view.y), h = Math.max(0, view.z - g); nearZ = d || L ? .35 * (L ? L.clearance(view.x, view.y, 1.2, view.z - (d || L).ffl) : .4) : .25 * Math.min(world.sdHull(view.x, view.y, view.z, env.top()) + .2, h + .2); if (lensS.x !== lensS.g && !trip) { spring(lensS, .4, dt); if (Math.abs(lensS.g - lensS.x) < 3e-4) { lensS.x = lensS.g; lensS.v = 0; } } rig.lens.s = lensS.x;
    rig.apply(view, { firstPerson: mode === 'walk', ground: h, near: Math.max(.05, nearZ) }, dt); const t = view.focus || (d ? null : world.home); (ctx.camera.userData.target ||= new ctx.THREE.Vector3()).set(...(t ? [t[0], t[2], -t[1]] : [view.x + Math.cos(view.az) * 4, view.z, -(view.y + Math.sin(view.az) * 4)]));
    if (dt > 0) for (const k in vel) { const v = (k === 'az' ? wrap(view.az - last.az) : view[k] - last[k]) / dt; vel[k] += (v - vel[k]) * .5; } Object.assign(last, view);
  }
  function hover() {
    const q = input.takeHover(); if (!q) return; const busy = q === 'out' || input.busy || !idle(), p = busy ? null : pickAt(...q); if (ctl === orbit) { overlay.ring(null); const k = p ? `${p.level}|${p.office}` : ''; if (k !== hovered) { hovered = k; canvas.style.cursor = p?.office ? 'pointer' : ''; emit('hover', p || { level: null, office: null, point: null }); } return; }
    if (hovered) { hovered = ''; emit('hover', { level: null, office: null, point: null }); } canvas.style.cursor = ''; const L = p && world.lv[p.level]; if (!p || p.kind !== 'floor' || p.dist > 26 || !L.nearestFree(p.point[0], p.point[1], .5)) { overlay.ring(null); return; } const R = []; for (let i = 0; i < 28; i++) { const a = i / 28 * 2 * Math.PI, s = rig.project([p.point[0] + Math.cos(a) * .27, p.point[1] + Math.sin(a) * .27, p.point[2] + .01]); if (s.depth < .2) { overlay.ring(null); return; } R.push(s); } overlay.ring(R);
  }
  function where() { const d = inside(), L = d && world.lv[d.id], o = L?.officeAt(view.x, view.y), r = L?.roomAt(view.x, view.y), k = d ? `${d.id}|${o?.id}|${r?.id}` : ''; if (k === placed) return; placed = k; emit('place', d ? { level: d.id, office: o?.id || null, room: r ? { id: r.id, kind: r.kind, name_he: r.name_he } : null } : { level: null, office: null, room: null }); if (ctl === walk && mode === 'walk' && d && store.get('level') !== d.id) setMode('walk', { level: d.id }); }
  let beat = 0;
  function update(dt) {
    if (dead || !ctl) return; if (det) { apply(0); return; } dt = Math.min(dt, .1); const ax = input.axes(), move = ax.ax || ax.ay || ax.wx || ax.wy || ax.q || ax.z; if (move && idle()) release(); if (want && !riding) depart();
    if (riding) { if (ctl === walk && !trip) walk.update(dt, { ax: 0, ay: 0, wx: 0, wy: 0, q: 0, z: 0, run: 0 }, view); } else if (trip) fly(dt); else if (player.on) { player.update(dt); passDoors(); }
    else if (ctl === orbit) { if (move) orbit.keys(ax, dt); if (recentre && !hold && !--recentre) gather(); orbit.spin(spinning && !still() && input.idle > 12 && !input.busy ? 3 * D2R : 0); orbit.update(dt, view); }
    else ctl.update(dt, ax, view); if (mode === 'walk' && ctl === walk && walk.walker && !trip) stairs(); apply(dt); hover(); if (!det && !trip && !player.on && !ctx.motion?.sudden && (mode === 'walk' || mode === 'office')) world.lv[ctl === walk ? walk.level?.id : inside()?.id]?.warm(1); if ((beat += dt) > .15) { beat = 0; where(); }
  }
  /** the storeys above and below are needed as soon as somebody steps on the stairs */
  function stairs() { const W = walk.walker, L = W.L; if (L.stairs.length && L.stairs.some(s => s.ok && Math.hypot(s.poly[0][0] - W.x, s.poly[0][1] - W.y) < 9)) { const i = index[L.id]; for (const k of [i - 1, i + 1]) if (world.defs[k] && !world.lv[world.defs[k].id]) world.level(world.defs[k].id); } }

  // --- app state ----------------------------------------------------------------------------------------------------------------------------
  const subs = [
    store.on('mode', v => { if (own || v === mode || v === 'photo') return; if (v === 'orbit') { if (player.on) player.stop(); if (mode !== 'orbit') leave(); } else if (v === 'walk') enterWalk(store.get('level')); else if (v === 'office') { const id = store.get('office') || (world.officesOn(store.get('level') || '')[0] || world.officesOn(world.defs[house.at.typical]?.id)[0])?.id; if (id) enterOffice(id); else setMode(mode); } }),
    store.on('level', v => { if (v) world.level(v); if (own || player.on) return; if (mode === 'office' && v && v !== inside()?.id && !want && !trip) onLevel(v); else if (mode === 'orbit') recentre = 3; }), store.on('cutaway', v => { if (v) world.level(v); if (!own && !player.on && mode === 'orbit') recentre = 3; }), store.on('office', v => { if (!own && !player.on && mode === 'orbit' && v && cut()) recentre = 3; }), store.on('explode', () => { if (!own && !player.on && mode === 'orbit') recentre = 3; }),
    store.on('layouts', (v, old) => { for (const id of new Set([...Object.keys(v || {}), ...Object.keys(old || {})])) if (v?.[id] !== old?.[id]) world.refit(id); const W = walk.walker; if (ctl === walk && W && !W.L.free(W.x, W.y)) { const p = W.L.nearestFree(W.x, W.y, 6); if (p) [W.x, W.y] = p; } }),
  ];

  // --- first view ---------------------------------------------------------------------------------------------------------------------------
  const cam = ctx.camera, dir = cam.getWorldDirection(new ctx.THREE.Vector3()), t0 = cam.userData.target, first = { x: cam.position.x, y: -cam.position.z, z: cam.position.y, az: Math.hypot(dir.x, dir.z) > 1e-6 ? Math.atan2(-dir.z, dir.x) : Math.PI / 2, el: clamp(Math.asin(clamp(dir.y, -1, 1)), -EL, EL), fov: params?.has('cam') ? rig.design(cam.fov) : cam.fov, focus: t0 ? [t0.x, -t0.z, t0.y] : null };
  const named = !params?.has('cam') && (shots[P('shot')] || start), q0 = named ? preset(named) : null, m0 = P('mode'), lv0 = store.get('level') || store.get('cutaway'); if (P('fov') && q0) q0.view.fov = +P('fov');
  Object.assign(view, q0 ? q0.view : first); setLens(q0 ? q0.lens : det ? RAW : AUTO); if (det) rig.aspectFov = !!params?.has('aspectfov') && params.get('aspectfov') !== '0' /* still pictures: the angle of the file, ?aspectfov the one that fits an upright picture */; ctl = orbit;
  const await0 = []; if (lv0) await0.push(world.level(lv0)); const d0 = inside(); if (d0) await0.push(world.level(d0.id)); await Promise.all(await0);
  if (P('tour') && det) { const p = await player.pose(P('tour'), +(P('t') || 0)); if (p) { Object.assign(view, p); setLens(AUTO); } } else if (!params?.has('cam') && !P('shot') && m0 === 'office' && world.office(store.get('office'))) { const id = store.get('office'); await world.level(world.office(id).level); const l = spots(world, id), k = Math.min(l.length - 1, Math.max(0, +(P('view') || 0))), q = l[k] || centreSpot(world.office(id)); if (q) { Object.assign(view, q, { focus: null }); setLens(AUTO); ctl = office; office.adopt(view, q, l, k); mode = 'office'; } }
  else if (!params?.has('cam') && !P('shot') && m0 === 'walk') { const L = await world.level(store.get('level') || house.ground?.id || world.defs[0].id); Object.assign(view, door(L)); setLens(AUTO); ctl = walk; walk.adopt(view, L); mode = 'walk'; } else if (!params?.has('cam') && !P('shot') && cut()) { Object.assign(view, floorView(cut())); setLens(AUTO); }
  if (ctl === orbit) { if (inside()) { if (det) mode = store.get('mode'); else handover(); } else { orbit.adopt(view); if (!det && ['walk', 'office', 'tour'].includes(store.get('mode'))) setMode('orbit'); } } apply(0);
  if (!det) { (async () => { await new Promise(r => { ctx.events?.addEventListener?.('ready', () => setTimeout(r, 1500), { once: true }); setTimeout(r, 9000); }); for (const [i, d] of world.defs.entries()) { if (dead) return; await (lean && d.role !== 'ground' && d.role !== 'roof' ? world.rim(d.id) : world.level(d.id)); /* phones: the storeys between ground and roof when somebody goes there, level() */ await new Promise(r => setTimeout(r, 250)); } })(); if (P('tour')) ctx.events?.addEventListener?.('ready', () => player.start(P('tour')), { once: true }); }

  const nav = {
    flyTo(o) { if (!o?.eye || !o.look) return Promise.resolve(false); const v = viewOf(o.eye, o.look, o.fov ? rig.design(+o.fov) : view.fov); v.focus = [...o.look]; return go(v, o.lens || AUTO, { dur: +o.dur || 0, cut: !!o.cut }); },
    goShot(name) { const s = shots[name]; if (!s?.eye) return Promise.resolve(false); const q = preset(s); return go(beside(q.view), q.lens); }, frameLevel(id) { return world.byId[id] ? go(floorView(id), AUTO) : Promise.resolve(false); },
    enterOffice, exitOffice: () => (mode === 'office' ? leave() : Promise.resolve(false)), nextView, prevView: () => nextView(-1), otherSide, enterWalk, exitWalk: () => (mode === 'walk' ? leave() : Promise.resolve(false)), walkTo: (x, y) => ctl === walk && walk.walkTo(x, y), takeElevator,
    tours: player.list, startTour: (id, step = 0) => player.start(id, step), stopTour() { if (player.on) { drop(); player.stop(); } }, pauseTour: on => player.pause(on), nextStep: () => player.next(), prevStep: () => player.prev(), get tour() { return player.now; },
    /** bearing of the middle of the picture */ get compass() { return house.toCompass(view.az * R2D); }, get fov() { return rig.fov; }, get mode() { return mode; }, get moving() { return !!(trip || want || riding || (player.on && player.now.playing) || lensS.x !== lensS.g || ctl?.busy); }, get place() { const [level, o] = placed.split('|'); return level ? { level, office: o === 'undefined' ? null : o } : null; }, get viewIndex() { return mode === 'office' ? office.index : -1; },
    pick: pickAt, project: p => rig.project(p), shift: rig.shift, setInsets: (o, now) => rig.setInsets(o, now),
    getPose() { const n = dirOf(view), k = view.focus ? Math.max(4, (view.focus[0] - view.x) * n[0] + (view.focus[1] - view.y) * n[1] + (view.focus[2] - view.z) * n[2]) : 10, l = rig.lensNow, o = { eye: [view.x, view.y, view.z], look: [view.x + n[0] * k, view.y + n[1] * k, view.z + n[2] * k], fov: rig.fov, mode, level: store.get('level'), office: store.get('office') }; if (l.w > .5) o.lens = { d: l.d, a: l.a, w: 1, roll: l.roll || 0 }; return o; },
    setPose(p, { fly: f = false } = {}) { return p?.eye && p.look ? nav.flyTo({ ...p, cut: !f }) : Promise.resolve(false); },
    /** outline of a storey (plan metres), a rough one until its plan is there */ outline: id => world.whole(id),
    get autoRotate() { return spinning; }, set autoRotate(on) { spinning = !!on; }, get reducedMotion() { return still(); }, set reducedMotion(v) { calm = v; }, pointerLock: lock, home() { if (ctl === orbit && idle()) whole(); },
    update, resize() { apply(1e-9); }, dispose() { dead = true; drop(); subs.forEach(f => f()); input.dispose(); overlay.dispose(); },
    /** for tests and debugging */ debug: { world, planner, picker, orbit, walk, office, player, view, rig, input, get trip() { return trip; }, get ctl() { return ctl; }, get riding() { return riding; },
      /** jump to a view (tour frames in tests) */ show(v) { Object.assign(view, v); setLens(AUTO); } },
  };
  return nav;
}
