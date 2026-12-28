// Automatic quality in the page: puts the ladder (ladder.js) to work. ctx.quality and ctx.ladder come from here; main.js asks once per frame how many pixels to draw, render/rtfx.js reads the density of its rays from ctx.ladder.rung.
// - More or fewer pixels and rays: at once, nobody sees it (the resolve has the size of the screen and keeps what it has gathered).
// - Another quality means other shadow maps, models, plants, perhaps another canvas: upwards only while the view rests, behind the picture of before, which then fades; a view that does not rest for a long time (the slow turn) gets it in motion, in the first minute after five seconds. Downwards at once, that picture stutters anyway.
// - Only `low` has other shaders than the rest (QN in render/materials.js). They are made in the background as soon as the border is near; until they are there nobody crosses it.
// - What has held is kept in localStorage (status.ladder) for this graphics card and this screen, one rung per kind of view: from outside, from above into a storey, in the rooms. The next visit begins there. If the page died on a rung that
//   had never held before, or lost its 3D view on the screen, the next visits stay one below. Phones: core/guard.js; once a visit has broken off there, nothing above the rung of the start any more.
// - A quality picked by hand keeps its models, shaders and shadows; rays and pixels still give way until 24 pictures a second hold.
// - Where not even the lowest rung of the full version makes 20 pictures a second for some seconds, the page starts once more as the fast version, with the same view, and that is kept for a month (version.js).
// For tests: ?ladder=0 off (pixels and rays each for themselves, as before) | cover=1 | 0 the picture of before | rung=N always this one, 1 = the lowest | fps=N as if the machine made N pictures a second on the first rung. ctx.deterministic: off
import { TIERS, guessTier, power, cardName, direct, lean, desk, lite, snug, webkit } from './quality.js'; import { SOFT, finished, key, version } from './version.js';
import { GROUPS, createLadder, find, first, rank, rungs } from './ladder.js';
import { createResolution } from './resolution.js';
import { change, dropGpu, ended } from './guard.js';

const KEY = key('ladder'), MADE = 6 /* to be raised when rungs or costs change */, DAY = 864e5, KEPT = 90 * DAY, FEW = 6 /* screens */, REST = 12 /* frames without movement before another quality comes in */, PATIENT = 5000 /* ms of fewer than 20 pictures a second, even on the lowest rung */, PATIENCE = 15e3 /* ms that a quality picked by hand waits for its shaders */, LONGING = 2e4 /* ms that a better quality waits for the view to rest */, HASTE = 5e3 /* … in the first minute, while the rooms are still filling up anyway */, SETTLED = 2000 /* ms after the last shader until slow pictures count against the version */, PAUSE = 500 /* ms after the start of a pause that src/wg makes so that Safari shows 60 pictures a second again */;
/** shaders of a quality: 0 the short ones, 1 the others */ const code = tier => (lite || tier !== 'low' ? 1 : 0);
const read = () => { try { const v = JSON.parse(localStorage.getItem(KEY)); return v?.v === MADE && v.at ? v : null; } catch { return null; } }, write = v => { try { localStorage.setItem(KEY, JSON.stringify(v)); } catch { /* storage is blocked */ } };

/** broke: how much core/guard.js leaves out on a phone, still: pictures with a fixed number of frames */
export function createClimb({ store, renderer, wg = null, broke = 0, params: Q, still = false }) {
  const gl = renderer.getContext(), canvas = renderer.domElement, guess = guessTier(gl), nameOf = t => (t in TIERS ? t : guess); let q = null;
  if (still || Q.get('ladder') === '0') return { on: false, get quality() { const n = nameOf(store.get('quality')); return q?.name === n ? q : (q = { name: n, key: n, ...TIERS[n] }); }, rung: null, list: [], fps: 0, join() {}, fit() {}, hold() {}, after() {} };

  const size = createResolution(), pretend = +Q.get('fps') || 0, fixed = +Q.get('rung') || 0, test = pretend > 0 || fixed > 0, card = cardName(gl), soft = SOFT.test(card), now = () => performance.now(), hand = () => (GROUPS.includes(store.get('quality')) ? store.get('quality') : null);
  /** a phone (or a computer that pretends to be one) */ const strict = lean && !desk;
  let since = now(); /* the last quality picked by hand, or the start */ let ctx = null, rayless = false, own = false, top = false, shown = false, next = -1, until = 0, rested = 0, seen = 0, veil = null, base = null, paths = false, live = null, level = NaN, asked = 0, longing = 0, born = Infinity, left = false;

  // ---------------------------------------------------------------- what this device remembers
  const note = (!test && read()) || { v: MADE, at: {} }, here = () => { const s = globalThis.screen || {}, k = `${card}${desk ? '|fast' : ''}|${Math.max(s.width, s.height)}x${Math.min(s.width, s.height)}@${+(devicePixelRatio || 1).toFixed(2)}`; return (note.at[k] ||= { t: Date.now(), held: {} }); }; // held: place -> [rung, cost]
  const save = () => { if (test) return; here().t = Date.now(); const l = Object.entries(note.at).filter(e => Date.now() - e[1].t < KEPT).sort((a, b) => b[1].t - a[1].t); note.at = Object.fromEntries(l.slice(0, FEW)); write(note); };
  /** phones: once a visit has broken off here (guard.js), nothing above the rung of the start for months, by hand neither */ if (lean && (broke || ended)) { note.hurt = Date.now(); save(); } const sound = !broke && !(Date.now() - note.hurt < KEPT);
  /** the last visit ended on a rung it could not hold: `trial` was never taken back, or the 3D view went away */ { const h = here(), bad = h.trial || h.lost; if (bad && Date.now() - bad.t < DAY) { h.most = { cost: bad.cost * .99, t: Date.now(), days: h.trial ? 3 : 1 }; } delete h.trial; delete h.lost; if (h.most && Date.now() - h.most.t > h.most.days * DAY) delete h.most; if (bad) save(); }

  // ---------------------------------------------------------------- rungs
  function make() {
    const d = devicePixelRatio || 1, h = hand(), l = rungs({ tiers: TIERS, screen: innerWidth * innerHeight * d * d / 1e6, ratio: d, rays: rayless ? 'off' : store.get('rays'), hand: h, lean, lite, desk, extras: sound, live: !!wg, direct }), most = here().most?.cost || Infinity;
    return l.filter((r, i) => !i || h || r.cost[1] <= most);
  }
  /** a rung that held for another window: not where it costs much more now */ const back = (l, [id, cost]) => { let i = find(l, id, cost); while (i > 0 && l[i].cost[1] > cost * 1.35) i--; return i; };
  const places = l => Object.fromEntries(Object.entries(here().held).map(([p, v]) => [p, l[back(l, v)].id])), top_ = l => l.length - 1;
  /** picked by hand: the best rung that should hold, at least the first one that is as the name says */
  function begin(l) {
    if (fixed) return Math.min(top_(l), fixed - 1); const h = hand(), held = here().held, s = ladder?.state; if (top) return top_(l);
    if (!h) { const p = s?.settled[s.place], i = p ? l.findIndex(r => r.id === p) : -1; return i >= 0 ? i : held.out && !s ? back(l, held.out) : s && !strict ? find(l, '', ladder.rung.cost[1]) : first(l, guess, power(gl, !!wg)); }
    let i = Math.max(0, l.findIndex(r => !r.id.includes('-'))); const u = s?.ms > 0 ? s.ms / ladder.rung.cost[1] : 28 / power(gl, !!wg); while (i < top_(l) && u * l[i + 1].cost[1] < (strict ? 31 : 37)) i++; return i;
  }
  let ladder = null, list = make(); ladder = createLadder(list, { at: begin(list), settled: test ? {} : places(list), place: 'out', ...(strict ? { hold: 28 /* Safari shows 60, 30 or 20: less than 30 is seen on a phone that is held in the hand */ } : {}) }); ladder.state.fixed = fixed > 0; let rung = base = ladder.rung;
  /** What the modules make only once at the start (sky, distance, cars, depth of the rooms) is made for the quality that suits the card, not for the rung of the first seconds */ const once = (n => ({ name: n, ...TIERS[n] }))(nameOf(hand() || guess));
  /** without another quality or canvas nobody notices a change */ const same = (a, b) => a.tier === b.tier && a.set.px === b.set.px && a.set.lod === b.set.lod && a.set.shadow === b.set.shadow;

  /** this rung is in use from now on */
  function use(i) {
    const was = rung; next = -1; asked = 0; rung = ladder.list[i]; if (rung === was) return; q = null; if (!same(rung, was)) { own = true; store.touch('quality'); own = false; } /* canvas, shaders and lists follow */ ctx?.emit('rung', { rung, was, n: i + 1, of: ladder.list.length }); }
  /** other rungs: picked by hand, rays switched off, another window. fresh: begin anew, otherwise as near as possible to where it is */
  function relist(fresh) {
    const l = make(), to = ladder.use(l, fresh || fixed ? begin(l) : -1); if (fresh) { ladder.state.changes = 0; since = now(); } for (const [p, id] of Object.entries(places(l))) ladder.state.settled[p] ??= id; if (same(l[to], rung)) use(to); else { next = to; until = now() + PATIENCE; if (!shown) use(to); } }
  store.on('quality', () => { if (!own) relist(true); }); store.on('rays', () => relist(false)); // the first who hear of it

  // ---------------------------------------------------------------- shaders of the other side of the border
  const jobs = { 0: { done: new WeakMap(), run: false, next: 0, all: false }, 1: { done: new WeakMap(), run: false, next: 0, all: false } }, QUALITY = [0, 2];
  const form = m => `${m.isInstancedMesh ? 1 : 0}${m.instanceColor ? 1 : 0}${m.isBatchedMesh ? 1 : 0}${m._colorsTexture ? 1 : 0}${Object.keys(m.geometry.attributes).sort()}`;
  /** materials of the scene whose program for the shaders `c` has not been made yet: [material, mesh] */
  function missing(c) {
    const l = [], { done } = jobs[c]; ctx.scene.traverse(o => { if (!o.isMesh || !o.geometry) return; let f = ''; for (const m of [o.material, o.userData.depthMaterial].flat()) if (m) for (const k of [m, ...Object.values(m.userData.glass || {})]) { if (!k.defines || !('QUALITY' in k.defines)) continue; f ||= form(o); let s = done.get(k); if (!s) done.set(k, s = new Set()); if (!s.has(f)) { s.add(f); l.push([k, o, f]); } } }); return l; }
  /** three.js keeps every program that a material has ever had. So each one is asked for with the other number, a few at a time, and gets its own back at once: the later switch finds everything there */
  async function compile(c, l) {
    const P = ctx.pipeline, D = renderer.state.buffers.depth, empty = new ctx.THREE.Scene(), lanes = P.gate ? 2 : 4, blind = !gl.getExtension('KHR_parallel_shader_compile'), busy = new Set(), nap = () => new Promise(f => setTimeout(f, 30));
    const ask = (m, o) => { const one = Object.create(o, { material: { value: m } }), run = () => renderer.compile({ traverse: f => f(one), traverseVisible() {} }, P.gfx.cam, empty), was = m.defines.QUALITY, rev = D.getReversed(), target = renderer.getRenderTarget(); let p = null; renderer.setRenderTarget(P.targets.hdr); if (P.gfx.reversed) D.setReversed(true); try { m.defines.QUALITY = QUALITY[c]; run(); p = renderer.properties.get(m).currentProgram; m.defines.QUALITY = was; run(); } finally { m.defines.QUALITY = was; D.setReversed(rev); renderer.setRenderTarget(target); } return p; };
    for (const [m, o] of l) { while (busy.size >= lanes) { await nap(); for (const p of busy) if (p.isReady()) busy.delete(p); } if (gl.isContextLost()) return; if (code(rung.tier) === c) return; const p = ask(m, o); if (p && blind) { await nap(); if (!gl.isContextLost()) gl.getProgramParameter(p.program, gl.LINK_STATUS); /* nobody tells when it is done: better one short wait after the other than all of them at the switch */ } else if (p) busy.add(p); } while (busy.size) { await nap(); for (const p of busy) if (gl.isContextLost() || p.isReady()) busy.delete(p); }
  }
  /** are the shaders there? If not they are made. Asked again and again: storeys that are opened bring more */
  function shaders(c) {
    const j = jobs[c]; if (c === code(rung.tier)) return true; const P = ctx?.pipeline; if (j.run || !P) return false; if (!P.gfx || !P.targets?.hdr) return !P.gfx; /* a stand-in of the tests has none */ if (now() < j.next) return j.all; const l = missing(c); j.next = now() + 1500; j.all = !l.length; if (j.all) return true;
    j.run = true; compile(c, l).catch(e => ctx.report?.('ladder', e)).then(() => { j.run = false; j.next = 0; }); return false;
  }

  // ---------------------------------------------------------------- behind the picture of before
  function cover() {
    try { const c = document.createElement('canvas'), r = canvas.getBoundingClientRect(); c.width = canvas.width; c.height = canvas.height; c.getContext('2d').drawImage(canvas, 0, 0); c.setAttribute('aria-hidden', 'true'); c.style.cssText = `position:fixed;left:${r.left}px;top:${r.top}px;width:${r.width}px;height:${r.height}px;pointer-events:none;opacity:1`; lift(0); canvas.after(c); veil = { c, n: 0, t: now() }; } catch { veil = null; } }
  const lift = ms => { if (!veil) return; const { c } = veil; veil = null; if (!ms) { c.remove(); return; } c.style.transition = `opacity ${ms}ms ease`; c.style.opacity = '0'; setTimeout(() => c.remove(), ms + 60); };

  /** is there a picture worth keeping? Never on phones and in Safari: once its canvas had been copied, one picture a second was all that came, and the next copy hung for 15 s, which costs the 3D view (Safari 27.2 on GitHub's Macs, 26 December
   *  2026, with and without the ladder). There the change comes at rest, too, but without a picture over it. ?cover=1 | 0 for tests */
  const may = Q.has('cover') ? Q.get('cover') !== '0' : !snug && !wg && (!lean || desk) && !webkit, covers = () => may && shown && size.state.calm >= REST && !document.hidden;
  /** can the rung that waits come in? One that was picked by hand has to wait for its shaders */ const ready = () => { const c = code(ladder.list[next].tier); if (c === code(rung.tier) || !until || now() > until || shaders(c)) return true; ladder.clear(300); return false; };

  /** The full version on a card that cannot do it, although its name sounded strong (version.js): the page starts once more, as the fast one. Only once, because that is noted; not when the visitor has picked the full one or a better quality */
  const heavy = () => { if (wg && lean && !desk && !left && !test && !Q.has('wg') && !document.hidden) left = dropGpu('slow'); /* phones with live rays: once more without them (guard.js) */ if (left || lean || !version.own || version.why === 'hand' || (test && !Q.has('card')) || (hand() || 'low') !== 'low' || document.hidden) return; left = true; trial(null); change(true, 'slow'); };

  /** Shaders are being built, or were a moment ago: then pictures wait for the compiler, on Windows for a minute on a first visit, and that says nothing about the card */
  let programs = 0, built = 0; const building = () => { if (lean) return now() - born < 3e4; /* and half a minute for the files */ const l = renderer.info?.programs || []; if (l.length !== programs || l.some(p => !p.isReady())) { programs = l.length; built = now(); } return now() - built < SETTLED; };

  /** What the pictures wait for apart from the rung: 2 = something has come in since the last frame (models, textures, shaders, targets, first draws), 1 = shadow maps still have to be drawn or things to appear, 0 = nothing */
  const had = []; const news = () => {
    const i = renderer.info, P = ctx?.pipeline, g = P?.gate?.stats, w = wg?.stats, l = [i?.memory?.geometries, i?.memory?.textures, i?.programs?.length, g?.first, ctx?.instancer?.version, w?.pipelines, w?.textures]; let n = g?.waiting > 0 || P?.shadows?.pending ? 1 : 0; for (let k = 0; k < l.length; k++) if (l[k] !== had[k]) { had[k] = l[k]; n = 2; } return n; };

  // ---------------------------------------------------------------- once per frame
  const where = () => { const m = store.get('mode'); return m !== 'orbit' ? (ctx.nav?.place || m === 'office' ? 'rooms' : 'out') : store.get('level') || store.get('cutaway') || store.get('explode') > .05 ? 'floor' : 'out'; };
  /** phones: after so many changes nothing goes up any more, only down, and then once in two minutes (with WebGPU not at all). Each makes the images anew, and Safari on iPhones gives the old ones back late or never (ladder.js) */ const ENOUGH = 4, enough = () => ladder.state.changes >= ENOUGH + (wg ? 0 : Math.floor((now() - since) / 12e4));
  function can(i) {
    const r = ladder.list[i]; if (strict && i > ladder.state.at && (enough() || r.set.px !== rung.set.px /* a larger canvas */)) return false; if (same(r, rung)) return true; const rests = !shown || (size.state.calm >= REST && now() - rested > 250), c = code(r.tier); if (c !== code(rung.tier) && (!shaders(c) || (ctx.pipeline?.gate && !rests) /* there things only appear a few at a time */)) return false; if (rests || i < ladder.state.at) return true; if (now() - asked > 1000) longing = now(); asked = now(); return now() - longing > (now() - born < 6e4 || rung.soft ? HASTE : LONGING); }
  /** path tracing at rest belongs to the best quality, unless somebody has decided otherwise (ui: status.paths) */
  function trace() {
    if (lean || test || !ctx.gpu?.state || ctx.gpu.state === 'none') return; let chosen = null; try { chosen = localStorage.getItem(key('paths')); } catch { /* blocked */ } if (chosen) { paths = false; return; }
    const s = ladder.state, want = rung.paths && s.settled[s.place] === rung.id; if (want && !paths && store.get('paths') === 'off') { paths = true; store.set({ paths: 'auto' }); } else if (paths && !rung.paths) { paths = false; store.set({ paths: 'off' }); } }
  let told = '';
  function remember() { // a rung has held for the first time, or for the first time here
    const s = ladder.state, id = s.settled[s.place], r = id && ladder.list.find(r => r.id === id); if (!r || hand() || r !== rung) return; const h = here(), k = s.place + id; if (k === told) return; told = k; h.held[s.place] = [id, +r.cost[1].toFixed(2)]; delete h.trial; save(); }
  /** the note of a rung that is only being tried: the page may die on it */ const trial = r => { const h = here(); if (lean || test || hand()) return; const best = Math.max(0, ...Object.values(h.held).map(v => v[1])); if (r && rank(r.group) > 1 && r.cost[1] > best * 1.05 && ladder.state.trial) h.trial = { t: Date.now(), cost: r.cost[1] }; else if (h.trial) delete h.trial; else return; save(); };
  const hush = () => { trial(null); ladder.clear(700); }; addEventListener('pagehide', hush); document.addEventListener('visibilitychange', hush);
  canvas.addEventListener('webglcontextlost', () => { if (lean || test || document.hidden) return; here().lost = { t: Date.now(), cost: rung.cost[1] }; save(); }, { capture: true }); // before core/guard.js, which stops the event

  const self = {
    on: true, /** ctx.quality: one object per rung, modules ask for it many times per frame. key: changes with everything that lists of models depend on */ get quality() { return (q ??= { name: rung.tier, ...TIERS[rung.tier], ...rung.set, ...(!hand() && !soft && rung.tier === 'low' && TIERS.medium ? { texSize: TIERS.medium.texSize, lmHi: TIERS.medium.lmHi } : {}) /* it may climb later, and textures come only once */, once, key: `${rung.tier}${rung.set.lod || ''}` }); },
    /** the rung in use (ladder.js) */ get rung() { return rung; }, /** its number from below, how many there are */ get n() { return ladder.list.indexOf(rung) + 1 || 1; }, get of() { return ladder.list.length; }, get list() { return ladder.list; }, /** pictures a second, 0 = not measured yet */ get fps() { return pretend ? 1000 / pretended() : ladder.fps; }, get state() { return ladder.state; }, size, get waiting() { return next >= 0; },
    join(c) { ctx = c; },
    /** the window has another size */ fit() { const l = make(); if (l.length === ladder.list.length && l.every((r, i) => r.id === ladder.list[i].id && Math.abs(r.cost[1] / ladder.list[i].cost[1] - 1) < .01)) return; relist(false); },
    /** on: no steps, only measure (performance test); best: with the dearest rung of the quality that is picked meanwhile */ hold(on, best = false) { ladder.state.fixed = on || fixed > 0; top = !!(on && best); ladder.clear(200); },
    /** before the frame → share of the canvas width that is drawn. dt: ms since the last one, js: ms of our own code in it */
    step({ dt, js, moving, loading }) {
      const s = size.state; if (moving || !rested) rested = now(); if (moving && veil) lift(120); if (now() - seen > dt * 2 + 500) ladder.clear(400); seen = now(); // somebody else had the screen: a photo, the path tracer
      if (!lean && !rayless && !(ctx.rtfx?.stats && ctx.rtfx.enabled !== false)) { rayless = true; relist(false); } // there are no rays here
      const paused = wg?.paused > 0 && now() - wg.paused < PAUSE, busy = pretend ? 0 : news(); if (next < 0 && !paused) { const r = ctx.rtfx, sleeps = !moving && rung.rays[1] >= 0 && r?.stats?.collected >= (r?.settings?.average?.[1] || 1024), m = { js, gpu: pretend ? 0 : wg ? wg.ms : r?.stats?.frame || 0, moving: s.calm < 8, loading: loading || ctx.gpu?.state === 'loading', done: sleeps, busy, bare: !!wg && rung.extra.rays >= 0 && !wg.rays?.passes?.ready, place: where(), can }, was = ladder.state.at; let to = was; for (let i = pretend ? 8 : 1; i > 0 && to === was; i--) to = ladder.step({ ...m, dt: pretend ? pretended() : dt }); if (to !== was) { if (same(ladder.list[to], rung)) use(to); else { next = to; until = 0; } trial(ladder.list[to]); } remember(); trace(); border(); if (ladder.state.poor > 0 && building()) ladder.state.poor = 0; else if (ladder.state.poor > PATIENT) heavy(); }
      if (next >= 0 && !covers() && ready()) { use(next); ladder.clear(400); } // in motion: now, so that this frame already fills the new canvas
      const w = wg?.rays, lv = rung.extra.rays ?? -1; if (w && !Q.has('rays') && (w !== live || lv !== level)) { live = w; level = lv; w.level = lv; /* -1 = none */ if (lv >= 0) w.budget = 1 + 7 * (w.levels?.[lv] || 1); /* ms */ } // phones with WebGPU: src/wg/rays
      return size.follow({ moving, move: rung.move, rest: rung.rest }); },
    /** right after a frame was drawn: while the view rests another quality comes in here, behind the picture that is still on the canvas */
    after() { if (!shown && globalThis.__READY) { shown = true; born = now(); if (!lean && !test) Promise.resolve(ctx?.materials?.ready).then(finished, () => {}); } if (veil && ++veil.n > 12 && (!(ctx.pipeline?.waiting > 0) || now() - veil.t > 3000)) lift(450); if (next >= 0 && covers() && ready()) { cover(); use(next); ladder.clear(400); } },
  };
  /** ms of a frame on a machine that is only pretended (?fps=) */ const pretended = () => { const r = size.state.calm < 8 ? 0 : 1; return Math.max(1000 / 60, 1000 / pretend * rung.cost[r] / base.cost[r]); };
  /** shaders of the other side ahead of time */ function border() { if (lite || !shown || hand()) return; const l = ladder.list, i = ladder.state.at, m = ladder.state.ms, low = l.findLastIndex(r => r.tier === 'low'); if (low < 0) return; if (rung.tier !== 'low' ? i - low < 4 && m > 34 : low - i < 2 && m > 0 && m < 24) shaders(rung.tier === 'low' ? 1 : 0); }
  return self;
}
